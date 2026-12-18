"""Reader library API. Authentication, request parsing and connections are injected.

The caller owns the same connection factory; transaction and response behavior
are preserved. No application import or circular dependency.
"""
import base64
import json
import time
from collections import OrderedDict
from threading import Lock
from flask import jsonify, request, session
from studio_documents import (
    READER_FILE_MAX, reader_library_policy, reader_library_prune,
    reader_library_list, reader_library_limit, reader_library_expiring,
)
from studio_reader_edits import EDIT_ACTIONS, apply_reader_edit
from studio_reader_bookmarks import update_bookmarks
from studio_reader_library import organize_reader_document, change_reading_area
from studio_reader_edit import save_study_copy
from studio_documents import pdf_document_outline
from studio_pdf_layout import pdf_page_layout
from studio_docx import preview_blocks


def apply_library_action(c, owner, ident, x, stamp):
    """Mutate metadata without fetching the original document BLOB on every position update."""
    action = x.get('action')
    key = (ident, owner)
    if action in ('open','download'):
        metadata_only = action == 'open' and x.get('metadata_only') is True
        fields = 'name,filename,pages,position_page,position_offset,annotations,bookmarks,expires,folder,tags,page_notes,edit_rich,reading_areas'
        row = c.execute('SELECT '+fields+('' if metadata_only else ',raw')+' FROM reader_library WHERE id=? AND owner=?', key).fetchone()
        if not row:
            raise LookupError('Document not found.')
        if action == 'open':
            c.execute('UPDATE reader_library SET accessed=? WHERE id=? AND owner=?', (stamp, *key))
        result = dict(id=ident, name=row['name'], filename=row['filename'],
                    pages=json.loads(row['pages']),
                    position_page=row['position_page'], position_offset=row['position_offset'],
                    annotations=json.loads(row['annotations']), bookmarks=json.loads(row['bookmarks']), expires=row['expires'], folder=row['folder'], tags=json.loads(row['tags']),page_notes=json.loads(row['page_notes']),edit_rich=row['edit_rich'],reading_areas=json.loads(row['reading_areas']))
        if not metadata_only:
            result['data'] = base64.b64encode(row['raw']).decode('ascii')
        return result
    if action=='reading_area':
        row=c.execute('SELECT filename,pages,reading_areas FROM reader_library WHERE id=? AND owner=?',key).fetchone()
        if not row or not row['filename'].lower().endswith('.pdf'):
            raise LookupError('PDF not found.')
        areas=change_reading_area(row,x)
        c.execute('UPDATE reader_library SET reading_areas=? WHERE id=? AND owner=?',(json.dumps(areas),*key))
        return dict(reading_areas=areas)
    if action in EDIT_ACTIONS:
        return apply_reader_edit(c, key, x)
    if action=='save_edit':
        return save_study_copy(c,owner,ident,x,stamp)
    if action in ('bookmark','delete_bookmark'):
        row=c.execute('SELECT pages,bookmarks FROM reader_library WHERE id=? AND owner=?',key).fetchone()
        if not row: raise LookupError('Document not found.')
        bookmarks=update_bookmarks(row,action,x)
        c.execute('UPDATE reader_library SET bookmarks=? WHERE id=? AND owner=?',(json.dumps(bookmarks,ensure_ascii=False),*key))
        return dict(bookmarks=bookmarks)
    if not c.execute('SELECT 1 FROM reader_library WHERE id=? AND owner=?', key).fetchone():
        raise LookupError('Document not found.')
    update_library_metadata(c, key, action, x, stamp)
    return dict(ok=True)


def update_library_metadata(c, key, action, x, stamp):
    if action == 'delete':
        c.execute('DELETE FROM reader_library WHERE id=? AND owner=?', key)
    elif action == 'rename':
        name = x.get('name')
        if not isinstance(name, str) or not name.strip() or len(name) > 255:
            raise ValueError('Enter a document name.')
        c.execute('UPDATE reader_library SET name=? WHERE id=? AND owner=?', (name.strip(), *key))
    elif action == 'organize':
        organize_reader_document(c,key,x.get('folder',''),x.get('tags',[]))
    elif action == 'favorite':
        if type(x.get('favorite')) is not bool:
            raise ValueError('Invalid favorite.')
        c.execute('UPDATE reader_library SET favorite=? WHERE id=? AND owner=?', (int(x['favorite']), *key))
    elif action == 'position':
        page, offset = x.get('page'), x.get('offset')
        if type(page) is not int or type(offset) is not int or not 0 <= page <= 500 or not 0 <= offset <= 6000:
            raise ValueError('Invalid reading position.')
        c.execute('UPDATE reader_library SET position_page=?,position_offset=?,accessed=? WHERE id=? AND owner=?',
                  (page, offset, stamp, *key))
    else:
        raise ValueError('Invalid action.')


from studio_media_budget import reader_payload


def register_reader_library_routes(app, *, db, auth, review_request, body, error, reader_library_owner):
    @app.route('/api/admin/reader/policy',methods=['GET','POST'])
    def admin_reader_library_policy():
        if not auth() or review_request() or session.get('review_scope'): return error('Teacher access required.',403)
        with db() as c:
            if request.method=='POST':
                x=body(); student_limit=x.get('student_limit'); teacher_limit=x.get('teacher_limit')
                if type(student_limit) is not int or type(teacher_limit) is not int or not 1<=student_limit<=100 or not 1<=teacher_limit<=500:
                    return error('학생 1–100개, 선생님 1–500개 범위로 설정해 주세요.')
                c.execute('UPDATE reader_library_policy SET student_limit=?,teacher_limit=? WHERE id=1',(student_limit,teacher_limit)); c.commit()
            response=jsonify(**reader_library_policy(c));response.headers['Cache-Control']='private, no-store';return response

    busy=lambda: error('Document viewer busy. Retry shortly.',503)
    thumbnail_cache, thumbnail_lock = OrderedDict(), Lock()

    @app.route('/api/reader/library',methods=['GET','POST'])
    @reader_payload.limit(busy)
    def reader_library():
        owner=reader_library_owner()
        if not owner: return error('Sign in first.',403)
        try:
            with db() as c:
                c.execute('BEGIN IMMEDIATE')
                stamp=time.time(); reader_library_prune(c,stamp)
                if request.method=='GET':
                    rows=reader_library_list(c,owner)
                    limit=reader_library_limit(owner,c)
                    response=jsonify(items=rows,limit=limit,max_bytes=limit*READER_FILE_MAX,expiring=reader_library_expiring(c,owner,stamp))
                else:
                    x=body(); ident=x.get('id')
                    if not isinstance(ident,str) or len(ident)!=32: return error('Document not found.',404)
                    response=jsonify(**apply_library_action(c,owner,ident,x,stamp))
                c.commit()
                response.headers['Cache-Control']='private, no-store'
                return response
        except LookupError as exc: return error(str(exc),404)
        except (ValueError,TypeError) as exc: return error(str(exc),400)


    @app.get('/api/reader/library/<ident>/thumbnail')
    @reader_payload.limit(busy)
    def reader_document_thumbnail(ident):
        owner=reader_library_owner()
        if not owner: return error('Sign in first.',403)
        try:
            with db() as c:
                stamp=time.time()
                row=c.execute('SELECT filename,digest FROM reader_library WHERE owner=? AND id=? AND (expires IS NULL OR expires>?)',(owner,ident,stamp)).fetchone()
                if not row: return error('Document not found.',404)
                key=(owner,ident,row['digest'])
                with thumbnail_lock:
                    preview=thumbnail_cache.pop(key,None)
                    if preview is not None and preview[0]>stamp:
                        thumbnail_cache[key]=preview
                        response=jsonify(**preview[1])
                        response.headers['Cache-Control']='private, no-store'
                        return response
                field='raw' if row['filename'].lower().endswith('.pdf') else 'pages'
                content=c.execute('SELECT '+field+' FROM reader_library WHERE owner=? AND id=? AND digest=? AND (expires IS NULL OR expires>?)',(owner,ident,row['digest'],stamp)).fetchone()
                if not content: return error('Document not found.',404)
            if field=='raw':
                from studio_pdf_layout import pdf_first_page_thumbnail
                result=dict(image=pdf_first_page_thumbnail(content['raw']))
            else:
                pages=json.loads(content['pages'])
                result=dict(text=pages[0]['text'][:700] if pages else '')
            with thumbnail_lock:
                thumbnail_cache[key]=(stamp+900,result)
                while len(thumbnail_cache)>128:
                    thumbnail_cache.popitem(last=False)
            response=jsonify(**result)
            response.headers['Cache-Control']='private, no-store'
            return response
        except RuntimeError: return error('Document viewer busy. Retry shortly.',503)
        except (ValueError,TypeError): return error('Preview unavailable.',400)

    @app.get('/api/reader/library/<ident>/outline')
    @reader_payload.limit(busy)
    def reader_document_outline(ident):
        owner=reader_library_owner()
        if not owner: return error('Sign in first.',403)
        with db() as c:
            row=c.execute('SELECT raw,filename FROM reader_library WHERE owner=? AND id=? AND (expires IS NULL OR expires>?)',(owner,ident,time.time())).fetchone()
        if not row: return error('Document not found.',404)
        try:
            items=pdf_document_outline(row['raw']) if row['filename'].lower().endswith('.pdf') else []
        except RuntimeError: return error('Document viewer busy. Retry shortly.',503)
        except (ValueError,TypeError): return error('목차를 읽을 수 없습니다.',400)
        response=jsonify(items=items)
        response.headers['Cache-Control']='private, no-store'
        return response

    @app.get('/api/reader/library/<ident>/export')
    @reader_payload.limit(busy)
    def reader_document_export(ident):
        owner=reader_library_owner()
        if not owner: return error('Sign in first.',403)
        with db() as c:
            row=c.execute('SELECT raw,filename,pages,page_notes,annotations FROM reader_library WHERE owner=? AND id=? AND (expires IS NULL OR expires>?)',
                          (owner,ident,time.time())).fetchone()
            if not row or not row['filename'].lower().endswith('.pdf'): return error('PDF not found.',404)
        try:
            from studio_pdf_export import annotated_download
            result=annotated_download(row['filename'],row['raw'],json.loads(row['page_notes']),
                                      json.loads(row['annotations']),json.loads(row['pages']))
            response=jsonify(**result);response.headers['Cache-Control']='private, no-store';return response
        except RuntimeError: return error('Document viewer busy. Retry shortly.',503)
        except (ValueError,TypeError): return error('PDF 주석을 저장할 수 없습니다. 원본과 저장된 주석은 유지됩니다.',400)


    @app.get('/api/reader/library/<ident>/layout')
    @reader_payload.limit(busy)
    def reader_document_layout(ident):
        owner=reader_library_owner()
        if not owner: return error('Sign in first.',403)
        try:
            with db() as c:
                row=c.execute('SELECT raw,filename,pages FROM reader_library WHERE owner=? AND id=? AND (expires IS NULL OR expires>?)',(owner,ident,time.time())).fetchone()
                if not row: return error('Document not found.',404)
            if row['filename'].lower().endswith('.docx'):
                layout=dict(blocks=preview_blocks(row['raw']))
            elif row['filename'].lower().endswith('.pdf'):
                page=int(request.args.get('page','1'))
                source=next((p for p in json.loads(row['pages']) if p['page']==page),None)
                if not source: return error('Page not found.',404)
                layout=pdf_page_layout(row['raw'],page,ocr=source.get('source') not in ('scan','embedded'))
            else: return error('Original layout not available.',404)
            response=jsonify(**layout)
            response.headers['Cache-Control']='private, no-store'
            return response
        except (ValueError,TypeError,LookupError): return error('Invalid document page.',400)
        except RuntimeError: return error('Document viewer busy. Retry shortly.',503)
