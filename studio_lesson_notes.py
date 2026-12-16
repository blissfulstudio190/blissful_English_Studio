"""Lesson-note validation and draft routes; no application-global dependencies."""
import json
import time
from flask import jsonify
from studio_markup import clean_rich


def lesson_note_materials(data, prior, validate_text):
    """Preserve earlier clients' values when the optional field is not supplied."""
    if 'teaching_materials' in data:
        return validate_text(data,'teaching_materials',500,required=False)
    return (prior or {}).get('teaching_materials','')


def register_lesson_note_draft_routes(app, *, connect, auth, error, body, studio_text, studio_read):
    @app.post('/api/admin/lesson-note-draft')
    def admin_lesson_note_draft():
        if not auth(): return error('관리자 로그인 후 이용해 주세요.',403)
        try:
            x=body(); action=x.get('action','get')
            if action not in ('get','save','version'): return error('Invalid draft action.',400)
            owner=studio_text(x,'owner',100); booking=studio_text(x,'booking',100)
            with connect() as c:
                c.execute('BEGIN IMMEDIATE')
                if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone(): return error('Student not found.',404)
                valid=c.execute("SELECT 1 FROM bookings WHERE id=? AND student_id=? AND status IN ('paid','demo','no_show','cancelled')",(booking,owner)).fetchone()
                if not valid and not any(n.get('historical') is True and n.get('booking')==booking for n in studio_read(c,'note',owner)): return error('Lesson not found.',404)
                c.execute('DELETE FROM lesson_note_drafts WHERE updated<?',(time.time()-30*86400,))
                latest=c.execute('SELECT id,payload,updated FROM lesson_note_drafts WHERE owner=? AND booking=? ORDER BY id DESC LIMIT 1',(owner,booking)).fetchone()
                current=latest['id'] if latest else 0
                if action=='save':
                    if type(x.get('expected')) is not int or x['expected']!=current: return error('다른 창의 초안이 변경되었습니다. 수정 기록을 확인해 주세요.',409)
                    draft=x.get('draft')
                    if not isinstance(draft,dict): return error('Invalid draft.',400)
                    data={k:studio_text(draft,k,n,required=False) for k,n in [('title',160),('text',8000),('hw_previous',4000),('hw_today',4000)]}
                    prior=json.loads(latest['payload']) if latest else {}
                    if 'teaching_materials' in draft or 'teaching_materials' in prior:
                        data['teaching_materials']=lesson_note_materials(draft,prior,studio_text)
                    data['rich']=clean_rich(draft.get('rich'))
                    payload=json.dumps(data,ensure_ascii=False)
                    if not latest or payload!=latest['payload']:
                        current=c.execute('INSERT INTO lesson_note_drafts(owner,booking,payload,updated) VALUES(?,?,?,?)',(owner,booking,payload,time.time())).lastrowid
                        c.execute('DELETE FROM lesson_note_drafts WHERE owner=? AND booking=? AND id NOT IN (SELECT id FROM lesson_note_drafts WHERE owner=? AND booking=? ORDER BY id DESC LIMIT 5)',(owner,booking,owner,booking))
                    latest=c.execute('SELECT id,payload,updated FROM lesson_note_drafts WHERE id=?',(current,)).fetchone()
                elif action=='version':
                    revision=x.get('version')
                    if type(revision) is not int: return error('Invalid version.',400)
                    row=c.execute('SELECT id,payload,updated FROM lesson_note_drafts WHERE id=? AND owner=? AND booking=?',(revision,owner,booking)).fetchone()
                    if not row: return error('초안 기록이 없습니다.',404)
                    c.commit()
                    response=jsonify(version=row['id'],draft=json.loads(row['payload']),updated=row['updated'])
                    response.headers['Cache-Control']='private, no-store'
                    return response
                history=[dict(z) for z in c.execute('SELECT id,updated FROM lesson_note_drafts WHERE owner=? AND booking=? ORDER BY id DESC',(owner,booking))]
                c.commit()
                response=jsonify(version=current,draft=json.loads(latest['payload']) if latest else None,history=history)
                response.headers['Cache-Control']='private, no-store'
                return response
        except (ValueError,TypeError): return error('초안 내용을 확인해 주세요.',400)

