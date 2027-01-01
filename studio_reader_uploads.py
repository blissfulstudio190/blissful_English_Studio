"""Authorize Reader document uploads, reuse cached scans, and charge daily usage."""
import base64
import hashlib
import json
import time
from datetime import date
from pathlib import Path
from xml.etree import ElementTree as ET

from flask import request, session
from werkzeug.exceptions import RequestEntityTooLarge

from studio_upload_limits import base64_size, check_reader_payload, check_reader_text
from studio_http import private_json
import studio_request_context as context
import studio_pro
import studio_speech_service as speech_service
from studio_ai_budget import INTRO_END, learning_intro_active
from studio_documents import (
    reader_library_has_capacity, reader_library_prune, reader_library_store,
    teacher_reader_document,
)
from studio_items import StudioActionError
from studio_attachment_sources import stored_attachment
from studio_reader_layouts import opening_layout
from studio_reader_library import check_reader_upload_folder, reader_document_title, reader_upload_limits
from studio_reader_usage import monthly_speech_usage, reader_document_count, reader_usage
from studio_request_context import auth, body, error, review_request


def reserve_reader_document(owner):
    day=context.now().date().isoformat()
    with context.db() as c:
        c.execute('BEGIN IMMEDIATE')
        own,total=reader_document_count(c,owner,day)
        c.execute('DELETE FROM reader_document_usage WHERE day<>?',(day,))
        if not learning_intro_active(date.fromisoformat(day)) and not studio_pro.pro_status(c,owner) and (own>=speech_service.READER_DAILY_DOCUMENTS or total>=speech_service.READER_DAILY_ALL_DOCUMENTS): return False
        c.execute('INSERT INTO reader_document_usage VALUES(?,?,1) ON CONFLICT(owner,day) DO UPDATE SET requests=requests+1',(owner,day))
        c.commit()
    return True


def reader_library_owner():
    if review_request() or session.get('review_scope'): return None
    return 'teacher' if auth() else context.learning_member_id()


def with_stored_file(x, owner):
    """Read a saved lesson file here instead of asking the browser to upload it again."""
    if 'source' not in x:
        return x
    with context.db() as c:
        attachment = stored_attachment(c, x['source'], teacher=owner=='teacher', member_id=owner)
    return dict(x, name=attachment['name'], data=attachment['data'])


def size_error(limit):
    return f'이 계정은 파일당 최대 {limit // 1048576}MB까지 올릴 수 있어요.'


def reader_upload_payload(x, limit):
    name, data, scan_page = x.get('name'), x.get('data'), x.get('scan_page')
    if not isinstance(name,str) or len(name)>255 or not isinstance(data,str):
        raise ValueError('Invalid document.')
    if len(data) > base64_size(limit):
        raise ValueError(size_error(limit))
    extension=Path(name).suffix.lower()
    if scan_page is not None and (type(scan_page) is not int or extension!='.pdf'):
        raise ValueError('Invalid scan page.')
    raw=base64.b64decode(data,validate=True)
    if len(raw) > limit:
        raise ValueError(size_error(limit))
    if not raw or extension not in ('.pdf','.docx','.txt'):
        raise ValueError('PDF, DOCX 또는 TXT 파일을 선택해 주세요.')
    save = x.get('save') is True
    title = reader_document_title(x['title']) if save and extension == '.txt' and 'title' in x else None
    return name, raw, extension, scan_page, save, title, x.get('folder', '')


def cached_reader_upload(library_owner, digest, raw_size, scan_page, char_limit, folder=''):
    with context.db() as c:
        c.execute('BEGIN IMMEDIATE')
        reader_library_prune(c,time.time())
        saved=c.execute('SELECT id,name,folder,pages,position_page,position_offset,annotations,bookmarks,expires,page_notes,edit_rich,reading_areas FROM reader_library WHERE owner=? AND digest=?',(library_owner,digest)).fetchone()
        if not saved and scan_page is None:
            # Reject bad destinations before charging quota. Storage rechecks after extraction.
            check_reader_upload_folder(c,library_owner,folder)
        c.commit()
        if saved:
            cached=json.loads(saved['pages'])
            if scan_page is None:
                check_reader_text(sum(len(p['text']) for p in cached), char_limit)
            selected=cached if scan_page is None else [p for p in cached if p['page']==scan_page and p['text'].strip()]
            if selected:
                return dict(
                    pages=selected,id=saved['id'],name=saved['name'],folder=saved['folder'],position_page=saved['position_page'],
                    position_offset=saved['position_offset'],annotations=json.loads(saved['annotations']),
                    bookmarks=json.loads(saved['bookmarks']),expires=saved['expires'],
                    page_notes=json.loads(saved['page_notes']),edit_rich=saved['edit_rich'],reading_areas=json.loads(saved['reading_areas']))
        elif scan_page is None and not reader_library_has_capacity(c,library_owner,raw_size):
            return error('문서함이 가득 찼어요. 필요 없는 문서를 삭제해 주세요.',409)
    return None


def update_reader_scan(c, library_owner, digest, scan_page, pages):
    existing=c.execute('SELECT id,pages FROM reader_library WHERE owner=? AND digest=?',(library_owner,digest)).fetchone()
    if not (existing and pages and pages[0]['text'].strip()):
        return None
    prior=json.loads(existing['pages'])
    updated=[pages[0] if p['page']==scan_page else p for p in prior]
    _, char_limit = reader_upload_limits(library_owner, studio_pro.pro_status(c, library_owner))
    check_reader_text(sum(len(p['text']) for p in updated), char_limit)
    check_reader_payload(sum(len(p['text'].encode('utf-8')) for p in updated))
    c.execute('UPDATE reader_library SET pages=? WHERE id=? AND owner=?',
              (json.dumps(updated,ensure_ascii=False),existing['id'],library_owner))
    return existing['id']


def persist_reader_upload(library_owner, digest, name, raw, scan_page, pages, title, folder=''):
    with context.db() as c:
        c.execute('BEGIN IMMEDIATE')
        if library_owner!='teacher' and not c.execute('SELECT 1 FROM students WHERE id=?',(library_owner,)).fetchone():
            raise StudioActionError('Sign in first.',403)
        reader_library_prune(c,time.time())
        if scan_page is None:
            # Pro can expire while PDFium is extracting a long textbook.
            _, char_limit = reader_upload_limits(library_owner, studio_pro.pro_status(c, library_owner))
            check_reader_text(sum(len(p['text']) for p in pages), char_limit)
            ident=reader_library_store(c,library_owner,Path(name).name,raw,pages,time.time(),title=title,folder=folder)
        else:
            ident=update_reader_scan(c,library_owner,digest,scan_page,pages)
        saved = dict(id=ident)
        if ident:
            # A concurrent save may own this content under a different title or folder.
            row = c.execute('SELECT name,folder FROM reader_library WHERE owner=? AND id=?',
                            (library_owner,ident)).fetchone()
            saved['folder'] = row['folder']
            if title is not None:
                saved['name'] = row['name']
        c.commit()
        return saved


def reader_upload_access(student_route):
    if student_route:
        with context.db() as c:
            owner = context.learning_member_id(c)
            if owner and owner != 'teacher':
                return owner, *reader_upload_limits(owner, studio_pro.pro_status(c, owner))
    elif auth():
        return 'teacher', *reader_upload_limits('teacher', False)
    return None, 0, 0


def register_routes(app):
    @app.get('/api/student/reader/usage')
    def student_reader_usage():
        owner=context.learning_member_id()
        if not owner: return error('Member sign-in required.',403)
        day=context.now().date().isoformat()
        with context.db() as c:
            own,total=reader_usage(c,owner,day)
            docs,all_docs=reader_document_count(c,owner,day)
            monthly = monthly_speech_usage(c, day)
            voice_total = speech_service.tts_monthly_total(c)
            account = studio_pro.member_overview(c, owner, day)
        introductory=learning_intro_active(date.fromisoformat(day))
        pro, free_left = account['pro'], account['free_voice_remaining']
        # Browsers that predate Pro read this field as "no daily limits".
        unlimited = introductory or pro
        voice_limit = voice_total if unlimited else account['free_voice_limit'] if free_left is not None else speech_service.TTS_DAILY_STUDENT
        if unlimited:
            voice_remaining = max(0, voice_total-monthly)
        else:
            voice_remaining = max(0, min(speech_service.TTS_DAILY_STUDENT-own if free_left is None else free_left,
                                         speech_service.TTS_DAILY_TOTAL-total, voice_total-monthly))
        return private_json(day=day,pro=pro,pro_until=account['until'],free_voice_remaining=free_left,introductory_unlimited=unlimited,introductory_until=INTRO_END.isoformat() if introductory else None,voice_limit=voice_limit,voice_remaining=voice_remaining,document_limit=None if unlimited else speech_service.READER_DAILY_DOCUMENTS,document_remaining=None if unlimited else max(0,min(speech_service.READER_DAILY_DOCUMENTS-docs,speech_service.READER_DAILY_ALL_DOCUMENTS-all_docs)),voice_enabled=bool(speech_service.SPEECH_READY and speech_service.tts_public_allowed()),document_enabled=True)

    @app.post('/api/admin/reader/document')
    @app.post('/api/student/reader/document')
    def teacher_reader_upload():
        student_route=request.path=='/api/student/reader/document'
        owner, limit, char_limit = reader_upload_access(student_route)
        if not owner:
            return error('Sign in first.',403)
        if context.throttled('student-reader-document' if student_route else 'teacher-reader-document'):
            return error('짧은 시간에 문서를 많이 올렸어요. 5분 뒤 다시 시도해 주세요.',429)
        # Allow room for the base64 file and JSON metadata on these two routes only.
        request.max_content_length = base64_size(limit) + 16 * 1024
        try:
            x=body()
            name, raw, extension, scan_page, save, title, folder = reader_upload_payload(with_stored_file(x,owner), limit)
            def opened(result):
                # Multi-file imports save to the shelf without opening a document.
                # Keep the full text in storage and return just the saved location.
                if save and scan_page is None and x.get('save_only') is True:
                    return private_json(id=result['id'], folder=result['folder'])
                if save and scan_page is None and 'layout_page' in x:
                    result['layout']=opening_layout(context.db,library_owner,result,x['layout_page'],time.time())
                return private_json(**result)
            library_owner=owner
            digest=hashlib.sha256(raw).hexdigest()
            if save:
                cached=cached_reader_upload(library_owner,digest,len(raw),scan_page,char_limit,folder)
                if cached is not None:
                    return opened(cached) if isinstance(cached,dict) else cached
            if student_route and not reserve_reader_document(owner):
                return error('오늘의 문서 읽기 한도에 도달했습니다. 내일 다시 이용해 주세요.',429)
            pages=teacher_reader_document(raw,extension,scan_page,char_limit)
            saved=persist_reader_upload(library_owner,digest,name,raw,scan_page,pages,title,folder) if save else dict(id=None)
            return opened(dict(pages=pages,**saved))
        except RequestEntityTooLarge:
            return error(size_error(limit), 413)
        except StudioActionError as exc:
            return error(str(exc),exc.status)
        except LookupError as exc:
            if isinstance(exc,KeyError): return error('Unable to read this document.',400)
            return error(str(exc),404)
        except (ValueError,TypeError,UnicodeError,ET.ParseError) as exc:
            return error(str(exc) if isinstance(exc,ValueError) and not isinstance(exc,UnicodeError) else 'Unable to read this document.',400)
        except RuntimeError:
            return error('Document processing is busy or unavailable. Try again.',503)
        except Exception:
            app.logger.warning('Teacher Reader document extraction failed.')
            return error('Unable to open this document. Check the file or paste its text.',422)
