"""Move a guest's mock exams into the account they create or sign in to next."""
import sqlite3

from flask import g, jsonify, request, session
from itsdangerous import BadSignature, URLSafeTimedSerializer

import studio_member_merge as member_merge
import studio_mock_guests as guests
import studio_request_context as context
import studio_settings as settings
from studio_speech_cache import SpeechCache

COOKIE = 'studio_mock_claim'
# Long enough for email verification, short enough for a shared device.
CLAIM_SECONDS = 7200


def serializer(app):
    return URLSafeTimedSerializer(app.secret_key, salt='studio-mock-claim')


def move_exam_records(c, old, new):
    """Move exam-only tables. The existing merge handles every other student record and fails closed."""
    tables = {row[0] for row in c.execute("SELECT name FROM sqlite_master WHERE type='table'")}
    if 'speaking_results' in tables:
        # The guest agreed that the administrator can open these attempts, and only these.
        c.execute("UPDATE speaking_results SET owner=?,summary=json_set(summary,'$.guest',1) WHERE owner=?", (new, old))
    for table in ('speaking_answers', 'speaking_first_takes', 'speaking_homework'):
        if table in tables:
            c.execute(f'UPDATE {table} SET owner=? WHERE owner=?', (new, old))
    # An existing member's own survey, rotation and reports take priority.
    for table, column in (('speaking_surveys', 'owner'), ('speaking_question_history', 'student_id'),
                          ('mock_reports', 'owner')):
        if table in tables:
            c.execute(f'UPDATE OR IGNORE {table} SET {column}=? WHERE {column}=?', (new, old))
            c.execute(f'DELETE FROM {table} WHERE {column}=?', (old,))
    if 'tts_usage' in tables:
        c.execute("""INSERT INTO tts_usage(owner,day,chars) SELECT ?,day,chars FROM tts_usage WHERE owner=?
                     ON CONFLICT(owner,day) DO UPDATE SET chars=chars+excluded.chars""", (new, old))
        c.execute('DELETE FROM tts_usage WHERE owner=?', (old,))
    if 'speaking_ai_daily' in tables:
        c.execute("""INSERT INTO speaking_ai_daily(owner,day,action,uses)
                     SELECT ?,day,action,uses FROM speaking_ai_daily WHERE owner=?
                     ON CONFLICT(owner,day,action) DO UPDATE SET uses=uses+excluded.uses""", (new, old))
        c.execute('DELETE FROM speaking_ai_daily WHERE owner=?', (old,))
    # Signing up creates its own notice for the same person.
    c.execute("DELETE FROM teacher_notice_events WHERE kind='signup' AND owner=?", (old,))


def transfer(c, old, new):
    c.execute('BEGIN IMMEDIATE')
    try:
        source = c.execute('SELECT * FROM students WHERE id=?', (old,)).fetchone()
        target = c.execute('SELECT * FROM students WHERE id=?', (new,)).fetchone()
        if not source or not target:
            c.rollback()
            return False
        move_exam_records(c, old, new)
        member_merge.merge_private_student_records(c, source, target)
        c.commit()
        return True
    except Exception:
        c.rollback()
        raise


def register_routes(app):
    @app.post('/api/mock/claim')
    def claim_mock_exam():
        owner = guests.cookie_guest()
        if not owner or session.get('student_id') or context.auth():
            return context.error('모의고사 기록을 찾을 수 없어요.', 403)
        response = jsonify(ok=True)
        response.set_cookie(COOKIE, serializer(app).dumps(owner), max_age=CLAIM_SECONDS, httponly=True,
                            samesite='Lax', secure=bool(settings.PUBLIC or settings.STAGING))
        return response

    @app.before_request
    def attach_claimed_exams():
        # Email, social and existing-account sign-in all arrive here on their next request.
        ticket = request.cookies.get(COOKIE)
        if not ticket or not session.get('student_id') or request.endpoint == 'static' or context.in_review_scope():
            return None
        try:
            owner = serializer(app).loads(ticket, max_age=CLAIM_SECONDS)
        except BadSignature:
            g.mock_claim_done = 'expired'
            return None
        with context.db() as c:
            member = context.active_member(c)
            if not member or guests.is_guest(member['id']) or not guests.is_guest(owner):
                return None
            try:
                moved = transfer(c, owner, member['id'])
                g.mock_claim_done = 'moved'
            except ValueError:
                # Conflicting teacher records keep both profiles unchanged for a manual review.
                app.logger.warning('Mock exam claim needs a manual merge.')
                g.mock_claim_done = 'conflict'
                return None
            except sqlite3.Error:
                app.logger.warning('Mock exam claim is temporarily unavailable.')
                return None
        if moved:
            try:
                SpeechCache(settings.DB, settings.SESSION_KEY or app.secret_key).delete_owner(owner)
            except OSError:
                app.logger.warning('Speech cache deletion unavailable.')
        return None

    @app.after_request
    def clear_claim(response):
        done = g.pop('mock_claim_done', None)
        if done:
            response.delete_cookie(COOKIE)
        if done == 'moved':
            response.delete_cookie(guests.COOKIE)
        return response
