"""Reader library API. Authentication, request parsing and connections are injected.

The caller owns the same connection factory; transaction and response behavior
are preserved. No application import or circular dependency.
"""
import base64
import json
import time
from flask import jsonify, request, session
from studio_documents import (
    READER_FILE_MAX, reader_library_policy, reader_library_prune,
    reader_library_list, reader_library_limit, reader_library_expiring,
)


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

    @app.route('/api/reader/library',methods=['GET','POST'])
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
                    x=body(); ident=x.get('id'); action=x.get('action')
                    if not isinstance(ident,str) or len(ident)!=32: return error('Document not found.',404)
                    row=c.execute('SELECT * FROM reader_library WHERE owner=? AND id=?',(owner,ident)).fetchone()
                    if not row: return error('Document not found.',404)
                    if action=='open':
                        c.execute('UPDATE reader_library SET accessed=? WHERE id=? AND owner=?',(stamp,ident,owner))
                        response=jsonify(id=ident,name=row['name'],filename=row['filename'],data=base64.b64encode(row['raw']).decode('ascii'),pages=json.loads(row['pages']),position_page=row['position_page'],position_offset=row['position_offset'])
                    elif action=='delete':
                        c.execute('DELETE FROM reader_library WHERE id=? AND owner=?',(ident,owner)); response=jsonify(ok=True)
                    elif action=='rename':
                        name=x.get('name')
                        if not isinstance(name,str) or not name.strip() or len(name)>255: raise ValueError('Enter a document name.')
                        c.execute('UPDATE reader_library SET name=? WHERE id=? AND owner=?',(name.strip(),ident,owner)); response=jsonify(ok=True)
                    elif action=='favorite':
                        if type(x.get('favorite')) is not bool: raise ValueError('Invalid favorite.')
                        c.execute('UPDATE reader_library SET favorite=? WHERE id=? AND owner=?',(int(x['favorite']),ident,owner)); response=jsonify(ok=True)
                    elif action=='position':
                        page,offset=x.get('page'),x.get('offset')
                        if type(page) is not int or type(offset) is not int or not 0<=page<=500 or not 0<=offset<=6000: raise ValueError('Invalid reading position.')
                        c.execute('UPDATE reader_library SET position_page=?,position_offset=?,accessed=? WHERE id=? AND owner=?',(page,offset,stamp,ident,owner)); response=jsonify(ok=True)
                    else: raise ValueError('Invalid action.')
                c.commit()
                response.headers['Cache-Control']='private, no-store'
                return response
        except (ValueError,TypeError) as exc: return error(str(exc),400)

