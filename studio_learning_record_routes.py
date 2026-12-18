"""HTTP authorization and private responses for student learning records.

Keep stored content and domain validation independent of the web session. Homework
and reading locations are separate owner-scoped resources and share no data.
"""
from flask import jsonify, request

import studio_request_context as context
from studio_items import studio_text
from studio_homework_tasks import accepted_homework
from studio_student_homework import (
    assigned_note, homework_record, public_response, save_homework, HomeworkConflict,
)
from studio_learning_position import (
    position_source, source_exists, valid_part, read_position, save_position, public_position,
)


def private_json(data):
    response = jsonify(data)
    response.headers['Cache-Control'] = 'private, no-store'
    return response


def private_member(account):
    return bool(account and not account['guest_trial'])


def homework_response(c, account, teacher, data, writing):
    note_id = studio_text(data, 'note_id', 160)
    if writing:
        c.execute('BEGIN IMMEDIATE')
    note = assigned_note(c, note_id)
    if not note or (not teacher and note['owner'] != account['id']):
        return context.error('Lesson note not found.', 404)
    owner = note['owner']
    prior = homework_record(c, owner, note_id)
    if not writing:
        # A teacher sees only submitted answers, never an unfinished draft.
        visible = prior if not teacher or (prior and prior.get('completed_at')) else None
        response = public_response(visible, teacher=teacher)
        if not teacher:
            response["accepted"] = bool(accepted_homework(c, owner, note_id))
        return private_json(response)
    if not isinstance(note['assignment'], str) or not note['assignment'].strip():
        return context.error('등록된 숙제가 없습니다.', 404)
    result = save_homework(c, owner, note_id, prior, data, context.now())
    c.commit()
    return private_json(result)


def position_response(c, owner, data, writing):
    source = position_source(data)
    kind, ident, part = source
    if not source_exists(c, owner, kind, ident):
        return context.error('Reading source not found.', 404)
    if not valid_part(part):
        raise ValueError('Invalid reading part.')
    payload = save_position(c, owner, source, data, context.now()) if writing else read_position(c, owner, source)
    return private_json(dict(position=public_position(payload)))


def register_routes(app):
    @app.route('/api/learning/homework', methods=['GET', 'POST'])
    def lesson_homework():
        if context.review_request():
            return context.error('Member sign-in required.', 403)
        writing = request.method == 'POST'
        with context.db() as c:
            account = context.student(c)
            teacher = context.auth()
            if not teacher and not private_member(account):
                return context.error('Member sign-in required.', 403)
            if teacher and writing:
                return context.error('Student access required.', 403)
            try:
                return homework_response(c, account, teacher, context.body() if writing else request.args, writing)
            except HomeworkConflict as exc:
                return context.error(str(exc), 409)
            except ValueError as exc:
                return context.error(str(exc), 400)

    @app.route('/api/learning/position', methods=['GET', 'POST'])
    def reading_position():
        if context.review_request():
            return context.error('Member sign-in required.', 403)
        writing = request.method == 'POST'
        with context.db() as c:
            account = context.student(c)
            if not private_member(account) or context.auth():
                return context.error('Member sign-in required.', 403)
            try:
                return position_response(c, account['id'], context.body() if writing else request.args, writing)
            except ValueError as exc:
                return context.error(str(exc), 400)
