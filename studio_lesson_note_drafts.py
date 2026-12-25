"""Versioned teacher-only lesson drafts, separate from published lesson notes."""
import json
import time

from studio_http import private_json
from studio_items import studio_text
from studio_lesson_notes import lesson_note_materials, teacher_note_allowed
from studio_lesson_note_options import homework_options, library_selection, draft_lesson_date
from studio_markup import clean_rich


def latest_draft(c, owner, booking):
    return c.execute(
        'SELECT id,payload,updated FROM lesson_note_drafts '
        'WHERE owner=? AND booking=? ORDER BY id DESC LIMIT 1', (owner, booking)
    ).fetchone()


def draft_payload(draft, latest):
    data = {key: studio_text(draft, key, size, required=False)
            for key, size in [('title',160), ('text',8000), ('hw_previous',4000), ('hw_today',4000)]}
    prior = json.loads(latest['payload']) if latest else {}
    if 'teaching_materials' in draft or 'teaching_materials' in prior:
        data['teaching_materials'] = lesson_note_materials(draft, prior)
    if any(key in draft or key in prior for key in ('hw_deadline', 'hw_goal')):
        data.update(homework_options(draft, prior))
    if 'library_material_id' in draft or 'library_material_id' in prior:
        data['library_material_id'] = library_selection(draft, prior)
    data.update(draft_lesson_date(draft, prior))
    # Present only while the teacher-only note has an unsaved change.
    if 'teacher_private' in draft:
        data['teacher_private'] = studio_text(draft, 'teacher_private', 8000, required=False)
    data['rich'] = clean_rich(draft.get('rich'))
    return json.dumps(data, ensure_ascii=False)


def save_draft(c, owner, booking, x, current, latest, error):
    if type(x.get('expected')) is not int or x['expected'] != current:
        return None, error('다른 창의 초안이 변경되었습니다. 수정 기록을 확인해 주세요.',409)
    draft = x.get('draft')
    if not isinstance(draft, dict):
        return None, error('Invalid draft.',400)
    payload = draft_payload(draft, latest)
    if not latest or payload != latest['payload']:
        current = c.execute(
            'INSERT INTO lesson_note_drafts(owner,booking,payload,updated) VALUES(?,?,?,?)',
            (owner, booking, payload, time.time())
        ).lastrowid
        c.execute(
            'DELETE FROM lesson_note_drafts WHERE owner=? AND booking=? '
            'AND id NOT IN (SELECT id FROM lesson_note_drafts WHERE owner=? AND booking=? ORDER BY id DESC LIMIT 5)',
            (owner, booking, owner, booking)
        )
    return c.execute('SELECT id,payload,updated FROM lesson_note_drafts WHERE id=?',(current,)).fetchone(), None


def draft_version(c, owner, booking, x, error):
    revision = x.get('version')
    if type(revision) is not int:
        return error('Invalid version.',400)
    row = c.execute(
        'SELECT id,payload,updated FROM lesson_note_drafts WHERE id=? AND owner=? AND booking=?',
        (revision,owner,booking)
    ).fetchone()
    if not row:
        return error('초안 기록이 없습니다.',404)
    c.commit()
    return private_json(version=row['id'],draft=json.loads(row['payload']),updated=row['updated'])


def draft_response(c, owner, booking, x, action, error):
    c.execute('DELETE FROM lesson_note_drafts WHERE updated<?',(time.time()-30*86400,))
    latest = latest_draft(c, owner, booking)
    current = latest['id'] if latest else 0
    if action == 'save':
        latest, failure = save_draft(c, owner, booking, x, current, latest, error)
        if failure is not None:
            return failure
        current = latest['id']
    elif action == 'version':
        return draft_version(c, owner, booking, x, error)
    history = [dict(row) for row in c.execute(
        'SELECT id,updated FROM lesson_note_drafts WHERE owner=? AND booking=? ORDER BY id DESC',
        (owner, booking)
    )]
    c.commit()
    return private_json(version=current, draft=json.loads(latest['payload']) if latest else None,
                            history=history)


def register_lesson_note_draft_routes(app, *, connect, auth, error, body):
    @app.post('/api/admin/lesson-note-draft')
    def admin_lesson_note_draft():
        if not auth():
            return error('관리자 로그인 후 이용해 주세요.',403)
        try:
            x=body()
            action=x.get('action','get')
            if action not in ('get','save','version'):
                return error('Invalid draft action.',400)
            owner=studio_text(x,'owner',100)
            booking=studio_text(x,'booking',100)
            with connect() as c:
                c.execute('BEGIN IMMEDIATE')
                if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone():
                    return error('Student not found.',404)
                if booking != 'new-date-note' and not teacher_note_allowed(c, owner, booking):
                    return error('Lesson not found.',404)
                return draft_response(c, owner, booking, x, action, error)
        except (ValueError,TypeError):
            return error('초안 내용을 확인해 주세요.',400)
