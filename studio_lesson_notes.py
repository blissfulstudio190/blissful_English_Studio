"""Lesson-note validation and draft routes; no application-global dependencies."""
import json
import time
import secrets
from datetime import date
from flask import jsonify
from studio_items import studio_attachment, studio_save, studio_text
from studio_learning_rules import default_lesson_note_title
from studio_markup import clean_rich
from studio_schedule import mins


def lesson_note_materials(data, prior):
    """Preserve earlier clients' values when the optional field is not supplied."""
    if 'teaching_materials' in data:
        return studio_text(data,'teaching_materials',500,required=False)
    return (prior or {}).get('teaching_materials','')


def attach_note_metadata(db, notes):
    """Hydrate already-authorized notes without fetching booking or student contact details."""
    if not notes:
        return
    keys = [(note.get('owner'), note.get('booking')) for note in notes]
    rows = db.execute("""
        SELECT request.key, student.name, booking.date
        FROM json_each(?) AS request
        JOIN students AS student ON student.id=json_extract(request.value,'$[0]')
        LEFT JOIN bookings AS booking ON booking.id=json_extract(request.value,'$[1]')
                                      AND booking.student_id=student.id""", (json.dumps(keys),))
    for index, name, day in rows:
        note = notes[index]
        if day is not None:
            note.update(student_name=name, lesson_date=day)
        elif note.get('historical') is True:
            note['student_name'] = name


class LessonSourceMissing(ValueError):
    """The student's note or material is unavailable to this account."""


def annotation_marks(marks):
    if not isinstance(marks, list) or len(marks) > 200:
        raise ValueError('Invalid annotations.')
    clean = []
    for mark in marks:
        if not isinstance(mark, dict):
            raise ValueError('Invalid annotation.')
        start, end, style = mark.get('start'), mark.get('end'), mark.get('type')
        if type(start) is not int or type(end) is not int or not 0 <= start < end <= 100000:
            raise ValueError('Invalid annotation.')
        if style not in ('highlight', 'underline'):
            raise ValueError('Invalid annotation.')
        clean.append(dict(start=start, end=end, type=style))
    return clean


def save_student_note_changes(db, owner, action, data):
    note_id = studio_text(data, 'note_id', 100)
    row = db.execute("SELECT kind FROM studio_items WHERE id=? AND owner=? AND kind IN ('note','lesson_material')",
                     (note_id, owner)).fetchone()
    if action == 'student_lesson_note_edit':
        if not row or row['kind'] != 'note':
            raise LessonSourceMissing('Lesson note not found.')
        payload = dict(text=studio_text(data,'text',8000,required=False),
                       hw_previous=studio_text(data,'hw_previous',4000,required=False),
                       hw_today=studio_text(data,'hw_today',4000,required=False))
        if not any(payload.values()):
            raise ValueError('편집할 수업 내용 또는 숙제를 입력해 주세요.')
        payload['updated'] = time.time()
    elif action == 'lesson_annotation':
        if not row:
            raise LessonSourceMissing('Lesson note or material not found.')
        revision = studio_text(data, 'revision', 64)
        marks = annotation_marks(data.get('marks'))
        payload = dict(revision=revision, marks=marks) if marks else None
    else:
        raise ValueError('Invalid note action.')
    prior = db.execute("""SELECT id FROM studio_items WHERE kind=? AND owner=?
                          AND json_extract(payload,'$.note_id')=? ORDER BY created DESC LIMIT 1""",
                       (action, owner, note_id)).fetchone()
    if payload is not None:
        payload['note_id'] = note_id
        studio_save(db, action, owner, payload, prior['id'] if prior else None)
    elif prior:
        db.execute('DELETE FROM studio_items WHERE id=? AND owner=? AND kind=?', (prior['id'], owner, action))


def teacher_note_allowed(db, owner, booking):
    return db.execute("""
        SELECT 1 FROM bookings WHERE id=? AND student_id=? AND status IN ('paid','demo','no_show','cancelled')
        UNION ALL
        SELECT 1 FROM studio_items WHERE kind='note' AND owner=?
            AND json_type(payload,'$.historical')='true' AND json_extract(payload,'$.booking')=?
        LIMIT 1""", (booking, owner, owner, booking)).fetchone() is not None


def saved_note(db, owner, booking, *, historical=False):
    query = """SELECT id,payload FROM studio_items WHERE owner=? AND kind='note'
               AND json_extract(payload,'$.booking')=?"""
    if historical:
        query += " AND json_type(payload,'$.historical')='true'"
    row = db.execute(query + ' ORDER BY created DESC LIMIT 1', (owner, booking)).fetchone()
    return dict(json.loads(row['payload']), id=row['id']) if row else {}


def save_private_note(db, owner, booking, text):
    row = db.execute("""SELECT id FROM studio_items WHERE owner=? AND kind='teacher_lesson_note'
                        AND json_extract(payload,'$.booking')=? ORDER BY created DESC LIMIT 1""",
                     (owner, booking)).fetchone()
    if text:
        studio_save(db, 'teacher_lesson_note', owner, dict(booking=booking, text=text, updated=time.time()),
                    row['id'] if row else None)
    elif row:
        db.execute("DELETE FROM studio_items WHERE id=? AND owner=? AND kind='teacher_lesson_note'",
                   (row['id'], owner))


def note_payload(data, prior, booking, name, day, *, historical=False):
    title = studio_text(data, 'title', 160, required=False)
    if not title and not historical:
        title = prior.get('title')
    payload = dict(booking=booking, student_name=name, lesson_date=day, title=title or default_lesson_note_title(name, day),
                   text=studio_text(data, 'text', 8000, required=False), rich=clean_rich(data.get('rich')),
                   attachment=studio_attachment(data) or prior.get('attachment'),
                   teaching_materials=lesson_note_materials(data, prior))
    for field in ('hw_previous', 'hw_today'):
        payload[field] = (studio_text(data, field, 4000, required=False)
                          if historical or field in data else prior.get(field, ''))
    return payload


def save_historical_note(db, owner, name, data):
    if not isinstance(data.get('lesson_date'), str):
        raise ValueError('Choose a lesson date.')
    day = date.fromisoformat(data['lesson_date'])
    if day.isoformat() != data['lesson_date'] or day.year < 1900:
        raise ValueError('Choose a valid lesson date.')
    start = studio_text(data, 'lesson_start', 5, required=False)
    if start:
        mins(start)
    booking = studio_text(data, 'booking', 100, required=False)
    prior = {}
    if booking:
        prior = saved_note(db, owner, booking, historical=True)
        if not prior:
            raise ValueError('Historical lesson not found.')
    else:
        booking = 'historical_' + secrets.token_hex(16)
    payload = note_payload(data, prior, booking, name, day.isoformat(), historical=True)
    if not any(payload[key] for key in ('text','hw_previous','hw_today','teaching_materials','attachment')):
        raise ValueError('Enter lesson content or homework.')
    payload.update(historical=True, lesson_start=start)
    note_id = studio_save(db, 'note', owner, payload, prior.get('id'))
    if 'teacher_private' in data:
        save_private_note(db, owner, booking, studio_text(data, 'teacher_private', 8000, required=False))
    return note_id, booking


def save_booked_note(db, owner, name, data):
    booking = studio_text(data, 'booking', 100)
    row = db.execute('SELECT date,status FROM bookings WHERE id=? AND student_id=?', (booking, owner)).fetchone()
    prior = saved_note(db, owner, booking)
    if not row or (row['status'] not in ('paid','demo') and not prior):
        raise ValueError('Choose a valid lesson.')
    payload = note_payload(data, prior, booking, name, row['date'])
    note_id = studio_save(db, 'note', owner, payload, prior.get('id'))
    db.execute('DELETE FROM lesson_note_drafts WHERE owner=? AND booking=?', (owner, booking))
    return note_id, not prior


def lesson_question_rows(db, *, owner=None, sender=None, include_text=False):
    """Join each message to its owner's note, returning only fields used by the two inboxes."""
    text_field = ", json_extract(message.payload,'$.text') AS text" if include_text else ""
    sql = f"""
        SELECT message.id, message.owner, message.created, note.id AS note_id,
               json_extract(note.payload,'$.title') AS title,
               json_extract(message.payload,'$.sender') AS sender,
               json_extract(message.payload,'$.teacher_read') AS teacher_read,
               json_extract(message.payload,'$.student_read') AS student_read{text_field}
        FROM studio_items AS message
        JOIN studio_items AS note ON note.id=json_extract(message.payload,'$.note_id')
                                  AND note.owner=message.owner AND note.kind='note'
        WHERE message.kind='note_question'"""
    params = []
    if owner is not None:
        sql += ' AND message.owner=?'
        params.append(owner)
    if sender is not None:
        sql += " AND json_extract(message.payload,'$.sender')=?"
        params.append(sender)
    return db.execute(sql + ' ORDER BY message.created DESC', params)


def register_lesson_note_draft_routes(app, *, connect, auth, error, body):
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
                if not teacher_note_allowed(c, owner, booking):
                    return error('Lesson not found.',404)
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
                        data['teaching_materials']=lesson_note_materials(draft,prior)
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

