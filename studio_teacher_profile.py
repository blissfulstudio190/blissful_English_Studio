import base64
import json
import time
from io import BytesIO

from PIL import Image
from flask import jsonify, request, session

import studio_garden_routes as garden_routes
import studio_request_context as context
from studio_items import studio_read, studio_save, studio_text
from studio_request_context import auth, body, error, review_request
from studio_security import validate_username


def teacher_identity(c):
    r=c.execute('SELECT username,avatar FROM teacher_identity WHERE id=1').fetchone()
    return dict(r) if r else {'username':'Blissful','avatar':None}


def set_student_level(c, owner, data):
    level = studio_text(data, 'level', 20)
    if level not in ('unassessed','A0','A1','A2','B1','B2','C1','C2'):
        raise ValueError('Invalid level.')
    note = studio_text(data, 'text', 4000, required=False)
    previous = next(iter(studio_read(c,'teacher_level_history',owner,limit=1)), {})
    old = previous.get('level','unassessed')
    if level == old and not note:
        raise ValueError('Choose a different level or enter an assessment note.')
    before = garden_routes.garden_level_progress(c,owner) if not review_request() else None
    studio_save(c, 'teacher_level_history', owner, dict(level=level,previous_level=old,text=note))
    if before is not None:
        garden_routes.queue_garden_growth(c,owner,before,garden_routes.garden_level_progress(c,owner))


def update_teacher_profile_item(c, owner, action, data):
    profile_note = action in ('profile_note_add','profile_note_delete')
    kind = 'teacher_profile_note' if profile_note else 'learning_goal'
    if action in ('profile_note_delete','learning_goal_delete'):
        ident = studio_text(data, 'id', 100)
        c.execute('DELETE FROM studio_items WHERE id=? AND owner=? AND kind=?', (ident,owner,kind))
        return
    if action == 'learning_goal_edit':
        ident = studio_text(data, 'id', 100)
        text = studio_text(data, 'text', 4000)
        row = c.execute("SELECT payload FROM studio_items WHERE id=? AND kind='learning_goal' AND owner=?",
                        (ident,owner)).fetchone()
        if not row:
            raise ValueError('Learning goal not found.')
        payload = json.loads(row['payload'])
        payload.update(text=text, updated=time.time())
        studio_save(c, kind, owner, payload, ident)
    else:
        studio_save(c, kind, owner, dict(text=studio_text(data, 'text', 8000 if profile_note else 4000)))


def register_routes(app):
    @app.route('/api/admin/note-template',methods=['GET','POST'])
    def admin_note_template():
        if not auth() or review_request() or session.get('review_scope'): return error('Teacher access required.',403)
        with context.db() as c:
            if request.method=='POST':
                value=body().get('text')
                if not isinstance(value,str) or len(value)>4000: return error('Template is too long.')
                c.execute("UPDATE teacher_identity SET note_template=? WHERE id=1",(value,))
            row=c.execute("SELECT note_template FROM teacher_identity WHERE id=1").fetchone()
            response=jsonify(text=row['note_template'] if row else '');response.headers['Cache-Control']='private, no-store';return response

    @app.route('/api/admin/teacher-profile',methods=['GET','POST'])
    def teacher_profile_identity():
        if not auth() or session.get('student_id'): return error('Teacher access required.',403)
        with context.db() as c:
            if request.method=='GET': return jsonify(teacher_identity(c))
            if context.throttled('teacher-identity'): return error('잠시 후 다시 시도해 주세요.',429)
            x=request.get_json(silent=True)
            if not isinstance(x,dict): return error('Invalid request.')
            c.execute('BEGIN IMMEDIATE')
            old=teacher_identity(c); username=old['username']; photo=old['avatar']
            if 'username' in x:
                try:
                    username='Blissful' if isinstance(x['username'],str) and x['username'].strip().casefold()=='blissful' else validate_username(x['username'])
                except ValueError as e: return error(str(e))
                if c.execute('SELECT 1 FROM students WHERE username=? COLLATE NOCASE',(username,)).fetchone(): return error('이미 사용 중인 아이디입니다.',409)
            if 'avatar' in x:
                photo=x['avatar']
                if photo is not None:
                    try:
                        prefix='data:image/jpeg;base64,'
                        if not isinstance(photo,str) or not photo.startswith(prefix) or len(photo)>150000: raise ValueError()
                        raw=base64.b64decode(photo[len(prefix):],validate=True)
                        with Image.open(BytesIO(raw)) as im:
                            if im.format!='JPEG' or im.size!=(256,256): raise ValueError()
                            dest=BytesIO(); im.convert('RGB').save(dest,format='JPEG',quality=85)
                        photo=prefix+base64.b64encode(dest.getvalue()).decode('ascii')
                    except Exception: return error('Invalid profile photo.')
            c.execute('UPDATE teacher_identity SET username=?,avatar=? WHERE id=1',(username,photo)); c.commit()
            return jsonify(teacher_identity(c))
