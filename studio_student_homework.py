"""Owner-scoped homework responses attached to the teacher's existing lesson note."""
import hashlib

from flask import jsonify, request

import studio_request_context as context
from studio_garden_routes import award_garden_activity
from studio_items import studio_read, studio_save, studio_text


def homework_record(c, owner, note_id):
    rows = studio_read(c, 'student_homework', owner, limit=1,
                       payload_match=('$.note_id', note_id))
    return rows[0] if rows else None


def homework_status(record):
    record = record or {}
    if record.get('completed_at'):
        return 'completed'
    return 'in_progress' if record.get('text', '').strip() else 'not_started'


def public_response(record, *, teacher=False):
    record = record or {}
    submitted = record.get('submitted_text', record.get('text', '') if record.get('completed_at') else '')
    return dict(text=submitted if teacher else record.get('text', ''), completed=bool(record.get('completed_at')),
                status=homework_status(record), submitted_text=submitted,
                completed_at=record.get('completed_at'), updated=record.get('updated'))


def award_homework(c, owner, note_id, day):
    digest = hashlib.sha256(('homework:' + note_id).encode()).hexdigest()
    return award_garden_activity(c, owner, day, 'homework', digest, once=True)


def register_routes(app):
    @app.route('/api/learning/homework', methods=['GET', 'POST'])
    def lesson_homework():
        if context.review_request():
            return context.error('Member sign-in required.', 403)
        with context.db() as c:
            account = context.student(c)
            teacher = context.auth()
            if not teacher and (not account or account['guest_trial']):
                return context.error('Member sign-in required.', 403)
            if teacher and request.method == 'POST':
                return context.error('Student access required.', 403)
            try:
                data = context.body() if request.method == 'POST' else request.args
                note_id = studio_text(data, 'note_id', 160)
                if request.method == 'POST':
                    c.execute('BEGIN IMMEDIATE')
                note = c.execute("""SELECT owner,json_extract(payload,'$.hw_today') assignment
                                  FROM studio_items WHERE id=? AND kind='note'""", (note_id,)).fetchone()
                if not note or (not teacher and note['owner'] != account['id']):
                    return context.error('Lesson note not found.', 404)
                owner = note['owner']
                prior = homework_record(c, owner, note_id)
                # Teachers see only submitted work, never the student's draft.
                if request.method == 'GET':
                    result = public_response(prior if not teacher or (prior and prior.get('completed_at')) else None, teacher=teacher)
                else:
                    if not isinstance(note['assignment'], str) or not note['assignment'].strip():
                        return context.error('등록된 숙제가 없습니다.', 404)
                    action = data.get('action')
                    if action not in ('save', 'complete'):
                        raise ValueError('Invalid homework action.')
                    if 'expected_updated' in data and data['expected_updated'] != (prior or {}).get('updated'):
                        return context.error('다른 창에서 숙제가 수정되었습니다. 다시 열어 주세요.', 409)
                    completed_at = (prior or {}).get('completed_at')
                    text = studio_text(data, 'text', 12000, required=action == 'complete')
                    first_completion = action == 'complete' and not completed_at
                    now = context.now()
                    submitted = text if action == 'complete' else (prior or {}).get('submitted_text', (prior or {}).get('text', '') if completed_at else '')
                    payload = dict(note_id=note_id, text=text, submitted_text=submitted, updated=now.isoformat(),
                                   completed_at=now.isoformat() if first_completion else completed_at)
                    studio_save(c, 'student_homework', owner, payload, prior['id'] if prior else None)
                    awarded = award_homework(c, owner, note_id, now.date().isoformat()) if first_completion else False
                    c.commit()
                    result = dict(public_response(payload), awarded=awarded)
                response = jsonify(result)
                response.headers['Cache-Control'] = 'private, no-store'
                return response
            except ValueError as exc:
                return context.error(str(exc), 400)
