"""Authorize Reader document uploads, reuse cached scans, and charge daily usage."""
import base64
import hashlib
import json
import time
from pathlib import Path
from xml.etree import ElementTree as ET

from flask import request, session

from studio_upload_limits import UPLOAD_MAX_ENCODED
from studio_http import private_json
import studio_request_context as context
import studio_speech_service as speech_service
from studio_documents import (
    READER_FILE_MAX, reader_library_has_capacity, reader_library_prune, reader_library_store,
    teacher_reader_document,
)
from studio_items import StudioActionError
from studio_reader_library import check_reader_upload_folder, reader_document_title
from studio_reader_usage import ensure_document_usage
from studio_request_context import auth, body, error, review_request


def record_reader_document(owner):
    day=context.now().date().isoformat()
    with context.db() as c:
        ensure_document_usage(c)
        c.execute('BEGIN IMMEDIATE')
        c.execute('DELETE FROM reader_document_usage WHERE day<>?',(day,))
        c.execute('INSERT INTO reader_document_usage VALUES(?,?,1) ON CONFLICT(owner,day) DO UPDATE SET requests=requests+1',(owner,day))
        c.commit()


def reader_library_owner():
    if review_request() or session.get('review_scope'): return None
    return 'teacher' if auth() else context.learning_member_id()


def reader_upload_payload(x):
    name, data, scan_page = x.get('name'), x.get('data'), x.get('scan_page')
    if not isinstance(name,str) or len(name)>255 or not isinstance(data,str) or len(data)>UPLOAD_MAX_ENCODED:
        raise ValueError('Invalid document.')
    extension=Path(name).suffix.lower()
    if scan_page is not None and (type(scan_page) is not int or extension!='.pdf'):
        raise ValueError('Invalid scan page.')
    raw=base64.b64decode(data,validate=True)
    if not raw or len(raw)>READER_FILE_MAX or extension not in ('.pdf','.docx','.txt'):
        raise ValueError('Choose a PDF, DOCX or TXT file of at most 3 MB.')
    save = x.get('save') is True
    title = reader_document_title(x['title']) if save and extension == '.txt' and 'title' in x else None
    return name, raw, extension, scan_page, save, title, x.get('folder', '')


def cached_reader_upload(library_owner, digest, raw_size, scan_page, folder=''):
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
            selected=cached if scan_page is None else [p for p in cached if p['page']==scan_page and p['text'].strip()]
            if selected:
                return private_json(
                    pages=selected,id=saved['id'],name=saved['name'],folder=saved['folder'],position_page=saved['position_page'],
                    position_offset=saved['position_offset'],annotations=json.loads(saved['annotations']),
                    bookmarks=json.loads(saved['bookmarks']),expires=saved['expires'],
                    page_notes=json.loads(saved['page_notes']),edit_rich=saved['edit_rich'],reading_areas=json.loads(saved['reading_areas']))
        elif scan_page is None and not reader_library_has_capacity(c,library_owner,raw_size):
            return error('Saved documents limit reached. Delete an old document first.',409)
    return None


def update_reader_scan(c, library_owner, digest, scan_page, pages):
    existing=c.execute('SELECT id,pages FROM reader_library WHERE owner=? AND digest=?',(library_owner,digest)).fetchone()
    if not (existing and pages and pages[0]['text'].strip()):
        return None
    prior=json.loads(existing['pages'])
    updated=[pages[0] if p['page']==scan_page else p for p in prior]
    if sum(len(p['text']) for p in updated)>100000:
        return None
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


def reader_upload_owner(student_route):
    if student_route:
        return context.learning_member_id()
    return 'teacher' if auth() and not review_request() and not session.get('review_scope') else None


def register_routes(app):
    @app.get('/api/student/reader/usage')
    def student_reader_usage():
        owner=context.learning_member_id()
        if not owner: return error('Member sign-in required.',403)
        # Pages opened before limits were removed still read introductory_unlimited.
        return private_json(introductory_unlimited=True,document_remaining=None,
                            voice_enabled=bool(speech_service.SPEECH_READY and speech_service.tts_public_allowed()),document_enabled=True)

    @app.post('/api/admin/reader/document')
    @app.post('/api/student/reader/document')
    def teacher_reader_upload():
        student_route=request.path=='/api/student/reader/document'
        owner=reader_upload_owner(student_route)
        if not owner:
            return error('Sign in first.',403)
        try:
            name, raw, extension, scan_page, save, title, folder = reader_upload_payload(body())
            library_owner=owner
            digest=hashlib.sha256(raw).hexdigest()
            if save:
                cached=cached_reader_upload(library_owner,digest,len(raw),scan_page,folder)
                if cached is not None:
                    return cached
            if student_route:
                record_reader_document(owner)
            pages=teacher_reader_document(raw,extension,scan_page)
            saved=persist_reader_upload(library_owner,digest,name,raw,scan_page,pages,title,folder) if save else dict(id=None)
            return private_json(pages=pages,**saved)
        except StudioActionError as exc:
            return error(str(exc),exc.status)
        except (ValueError,TypeError,KeyError,UnicodeError,ET.ParseError) as exc:
            return error(str(exc) if isinstance(exc,ValueError) and not isinstance(exc,UnicodeError) else 'Unable to read this document.',400)
        except RuntimeError:
            return error('Document processing is busy or unavailable. Try again.',503)
        except Exception:
            app.logger.warning('Teacher Reader document extraction failed.')
            return error('Unable to open this document. Check the file or paste its text.',422)
