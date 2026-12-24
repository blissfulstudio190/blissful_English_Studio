"""HTTP access to private student notes and the notes shared with the teacher."""
from io import BytesIO

from flask import request, send_file

import studio_note_ai as note_ai
from studio_http import private_response
from studio_items import StudioActionError
from studio_note_sources import note_sources
from studio_notes import (
    ensure_notes_schema, folders, lesson_list, note_detail, note_files, note_id, note_list, owned, start_folders,
    text_field, update_notes,
)


def file_response(c, owner, ident, *, shared=False):
    row = c.execute("""SELECT f.name,f.data FROM student_note_files f JOIN student_notes n
        ON n.id=f.note AND n.owner=f.owner WHERE f.id=? AND f.owner=?"""
                    + (" AND n.visibility='teacher'" if shared else ''), (ident, owner)).fetchone()
    if not row:
        raise StudioActionError('파일을 찾을 수 없어요.', 404)
    response = send_file(BytesIO(row['data']), mimetype='application/octet-stream', as_attachment=True,
                         download_name=row['name'], etag=False)
    private_response(response)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    return response


def register_notes(app, db, member_id, now, reply, teacher_allowed, diary_schema,
                   reserve_correction, provider_request, request_correction, correction_failure):
    def guarded(handler):
        try:
            return handler()
        except StudioActionError as exc:
            return reply(exc.status, error=str(exc))
        except ValueError as exc:
            return reply(400, error=str(exc))

    @app.route('/api/student/notes', methods=['GET', 'POST'])
    def student_notes():
        owner = member_id()
        if not owner:
            return reply(403, error='회원 로그인 후 이용해 주세요.')

        def handle():
            stamp = now().isoformat()
            with db() as c:
                ensure_notes_schema(c)
                if request.method == 'GET':
                    if request.args.get('id'):
                        return reply(item=note_detail(c, owned(c, owner, note_id(request.args))))
                    start_folders(c, owner, stamp)
                    query = request.args.get('q', '')[:100]
                    items = note_list(c, owner, query) + lesson_list(c, owner, query)
                    return reply(items=items, folders=folders(c, owner), ai_enabled=note_ai.enabled())
                data = request.get_json(silent=True)
                if not isinstance(data, dict):
                    raise ValueError('잘못된 요청입니다.')
                c.execute('BEGIN IMMEDIATE')
                if not c.execute('SELECT 1 FROM students WHERE id=?', (owner,)).fetchone():
                    return reply(403, error='회원 로그인 후 이용해 주세요.')
                result = update_notes(c, owner, data.get('action'), data, stamp)
                c.commit()
                return reply(**result)
        return guarded(handle)

    @app.get('/api/student/notes/file')
    def student_note_file():
        owner = member_id()
        if not owner:
            return reply(403, error='회원 로그인 후 이용해 주세요.')

        def handle():
            with db() as c:
                ensure_notes_schema(c)
                return file_response(c, owner, request.args.get('id', ''))
        return guarded(handle)

    @app.get('/api/student/notes/sources')
    def student_note_sources():
        owner = member_id()
        if not owner:
            return reply(403, error='회원 로그인 후 이용해 주세요.')

        def handle():
            args = request.args
            with db() as c:
                found = note_sources(c, owner, args.get('kind'), args.get('id', '')[:160], args.get('q', '')[:100])
            return reply(item=found) if args.get('id') else reply(items=found)
        return guarded(handle)

    def run_ai(owner, kind, phrase, sentence, today):
        """Reserve, call the provider outside any transaction, then keep the answer."""
        key, stamp = note_ai.lookup_key(kind, phrase, sentence), now().isoformat()
        reservation = 'note:' + key
        with db() as c:
            diary_schema(c)
            ensure_notes_schema(c)
            c.execute('BEGIN IMMEDIATE')
            saved = note_ai.saved_lookup(c, owner, key)
            if saved:
                return reply(**saved)
            token, failure = reserve_correction(c, owner, reservation, today)
            if failure is not None:
                return failure
        try:
            if kind == 'correct':
                corrected, feedback = request_correction(phrase, today)
                result = dict(corrected=corrected, feedback=feedback)
            else:
                result = note_ai.parse_meaning(provider_request(
                    lambda model: note_ai.meaning_payload(phrase, sentence, model), today))
        except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
            return correction_failure(owner, reservation, today, token, exc)
        with db() as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('DELETE FROM diary_correction_requests WHERE owner=? AND day=? AND token=?',
                      (owner, reservation, token))
            if c.execute('SELECT 1 FROM students WHERE id=?', (owner,)).fetchone():
                note_ai.remember_lookup(c, owner, key, result, stamp)
            c.commit()
        return reply(**result)

    @app.post('/api/student/notes/ai')
    def student_note_ai():
        owner = member_id()
        if not owner:
            return reply(403, error='회원 로그인 후 이용해 주세요.')

        def handle():
            data = request.get_json(silent=True)
            if not isinstance(data, dict) or data.get('kind') not in ('meaning', 'correct'):
                raise ValueError('잘못된 요청입니다.')
            if not note_ai.enabled():
                return reply(503, error='현재 AI 기능을 이용할 수 없어요.')
            if data.get('consent') is not True:
                return reply(403, error='AI 전송에 동의해 주세요.')
            kind = data['kind']
            phrase = text_field(data, 'text', 120 if kind == 'meaning' else 2000).strip()
            if not phrase:
                raise ValueError('본문에서 단어나 문장을 선택해 주세요.')
            sentence = text_field(data, 'sentence', 600).strip() if kind == 'meaning' else ''
            return run_ai(owner, kind, phrase, sentence, now().date().isoformat())
        return guarded(handle)

    @app.get('/api/admin/student-notes')
    def shared_student_notes():
        """Teacher view: only notes the student currently shares, never a private count."""
        if not teacher_allowed():
            return reply(403, error='관리자 로그인 후 이용해 주세요.')

        def handle():
            owner = request.args.get('owner', '')
            with db() as c:
                ensure_notes_schema(c)
                if request.args.get('file'):
                    return file_response(c, owner, request.args['file'], shared=True)
                if not request.args.get('id'):
                    names = {row['id']: row['name'] for row in folders(c, owner)}
                    return reply(items=[dict(id=item['id'], title=item['title'], preview=item['preview'],
                                             folder=names.get(item['folder'], ''), updated=item['updated'])
                                        for item in note_list(c, owner, shared=True)])
                row = owned(c, owner, note_id(request.args))
                if row['visibility'] != 'teacher':
                    raise StudioActionError('노트를 찾을 수 없어요.', 404)
                return reply(item=dict(id=row['id'], title=row['title'], text=row['text'], rich=row['rich'],
                                       updated=row['updated'], files=note_files(c, owner, row['id'])))
        return guarded(handle)
