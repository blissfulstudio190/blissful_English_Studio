"""Read the learner's own exam or the assigned lead instructor's copy on demand."""
from io import BytesIO
import json

from flask import request, send_file, session

from studio_http import private_response
from studio_request_context import active_member
import studio_instructors as accounts
import studio_mock_limits as mock_guests
import studio_speaking_report as report


def assigned_lead(db, context, owner):
    """The lead instructor's login while this student is assigned to them."""
    if (context.auth() or context.review_request() or session.get('review_scope')
            or not session.get('instructor') or not isinstance(owner, str)):
        return None
    # Validate the ticket, current role and current assignment for every
    # recording, including media range requests after the page was opened.
    login = accounts.principal(db)
    if login and accounts.lead(db) == login and db.execute(
            'SELECT 1 FROM instructor_roster WHERE login=? AND owner=?', (login, owner)).fetchone():
        return login
    return None


def permitted(db, context, owner, attempt):
    if context.review_request() or session.get('review_scope'):
        return False
    if context.auth():
        # Guests agree to this on the entry page. Members' answers stay private to their instructor.
        # Attempts moved into a new account keep the same agreement.
        return mock_guests.is_guest(owner) or bool(db.execute(
            '''SELECT 1 FROM speaking_results WHERE owner=? AND attempt=?
               AND json_extract(summary,'$.guest')=1''', (owner, attempt)).fetchone())
    if session.get('instructor'):
        return bool(assigned_lead(db, context, owner))
    student = active_member(db, member_lookup=context.student)
    return bool(student and str(student['id']) == owner)


def playback(db, key, position):
    table = 'speaking_first_takes' if request.args.get('before') == '1' else 'speaking_answers'
    row = db.execute(f"""SELECT mime, recording FROM {table}
                        WHERE owner=? AND attempt=? AND position=?""",
                     (*key, position)).fetchone()
    if not row or not row[1]:
        return None
    response = send_file(BytesIO(row[1]), mimetype=row[0], conditional=True, etag=False)
    private_response(response)
    response.headers['X-Content-Type-Options'] = 'nosniff'
    response.headers['Content-Security-Policy'] = "default-src 'none'; sandbox"
    return response


def comment(db, key):
    if not db.execute("SELECT 1 FROM sqlite_master WHERE name='speaking_comments'").fetchone():
        return ''
    row = db.execute('SELECT text FROM speaking_comments WHERE owner=? AND attempt=?', key).fetchone()
    return row[0] if row else ''


def register_review(app, context, reply):
    @app.get('/api/studio/speaking-answers')
    def read_answers():
        key = (request.args.get('owner'), request.args.get('attempt'))
        with context.db() as db, db:
            db.execute('BEGIN')
            if not permitted(db, context, *key):
                return context.error('조회 권한이 없습니다.', 403)
            # The caller already has the summary. Load only the selected attempt.
            if not db.execute("SELECT 1 FROM sqlite_master WHERE name='speaking_answers'").fetchone():
                return context.error('저장된 답변이 없습니다.', 404)
            if request.args.get('before') == '1' and not db.execute(
                    "SELECT 1 FROM sqlite_master WHERE name='speaking_first_takes'").fetchone():
                return context.error('이전 녹음이 없습니다.', 404)
            if 'audio' in request.args:
                response = playback(db, key, request.args.get('audio', type=int))
                return response or context.error('녹음이 없습니다.', 404)
            rows = db.execute("""SELECT details, mime FROM speaking_answers
                                 WHERE owner=? AND attempt=? ORDER BY position""", key)
            return reply(dict(answers=[dict(json.loads(raw), recorded=bool(mime)) for raw, mime in rows],
                              report=report.read(db, *key), comment=comment(db, key)))
