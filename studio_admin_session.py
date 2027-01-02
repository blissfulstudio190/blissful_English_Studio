"""Sign the administrator in and out, and keep every administrator session revocable."""
import hashlib
import hmac
import secrets
import sqlite3
import time

from flask import current_app, jsonify, request, session

import studio_request_context as context
import studio_settings as settings
from studio_session_push import detach_session_push
from studio_notification_state import TEACHER_PUSH_OWNER
from studio_request_context import auth, body, error, review_request


# The cookie still ends after 12 idle hours; this ends a session that is never idle.
ADMIN_SESSION_SECONDS = 30 * 24 * 3600
TICKET = 'teacher_ticket'


def password_digest():
    return hashlib.sha256(settings.ADMIN.encode()).hexdigest() if settings.ADMIN else settings.PREVIEW_ADMIN_HASH


def ticket_digest(ticket):
    # Keyed with the current password, so changing it ends every session issued before.
    key = hashlib.sha256(str(current_app.secret_key).encode() + password_digest().encode()).digest()
    return hmac.new(key, str(ticket).encode(), hashlib.sha256).hexdigest()


def issue_ticket(c):
    ticket = secrets.token_urlsafe(32)
    c.execute('DELETE FROM admin_sessions WHERE expires<=?', (time.time(),))
    c.execute('INSERT INTO admin_sessions VALUES(?,?)', (ticket_digest(ticket), time.time() + ADMIN_SESSION_SECONDS))
    return ticket


def verify_admin_session():
    """Drop an administrator cookie that was signed out, outdated or never issued.

    Runs before every other hook and view, so auth() can keep reading the cookie.
    """
    if request.endpoint in ('static', 'studio_asset') or session.get('teacher') is not True:
        return None
    ticket = session.get(TICKET)
    if not ticket and not settings.PUBLIC:
        return None  # Local previews and tests have no public sign-in to revoke.
    try:
        with context.db(settings.DB, timeout=3) as c:
            live = ticket and c.execute('SELECT 1 FROM admin_sessions WHERE digest=? AND expires>?',
                                        (ticket_digest(ticket), time.time())).fetchone()
    except sqlite3.Error:
        current_app.logger.warning('Administrator session lookup unavailable.')
        return error('로그인 상태를 일시적으로 확인할 수 없습니다. 다시 시도해 주세요.', 503)
    if not live:
        session.pop('teacher', None)
        session.pop(TICKET, None)
    return None


def register_routes(app):
    @app.post('/api/admin/login')
    def admin_login():
        if review_request() or session.get('review_scope'): return error('Admin login unavailable in review mode.',403)
        x=body(); owner=session.get('student_id'); switching=bool(owner)
        if context.throttled('teacher'): return error('로그인 시도가 너무 많습니다. 5분 후 다시 시도해 주세요.',429)
        if context.throttled('teacher',settings.ACCOUNT_ATTEMPT_LIMIT,account='teacher'): return error('로그인 시도가 너무 많습니다. 5분 후 다시 시도해 주세요.',429)
        password=x.get('password','')
        if not isinstance(password,str) or len(password)>256: return error('관리자 비밀번호가 올바르지 않습니다.',401)
        expected=password_digest()
        if not hmac.compare_digest(hashlib.sha256(password.encode()).hexdigest(),expected): return error('관리자 비밀번호가 올바르지 않습니다.',401)
        # The server session, not a potentially stale client role, determines whether
        # this authenticated admin login switches accounts. Do not change the student
        # session before the password is verified and its remember token revoked.
        token=session.get('remember_token')
        try:
            with context.db(timeout=3) as c:
                if switching and token:
                    c.execute('DELETE FROM student_remember_sessions WHERE digest=? AND student_id=?',(hashlib.sha256(token.encode()).hexdigest(),owner))
                ticket=issue_ticket(c)
        except sqlite3.Error:
            app.logger.warning('Admin sign-in: session records unavailable.')
            return error('계정 전환을 확인하지 못했습니다. 다시 시도해 주세요.' if switching else '로그인을 확인하지 못했습니다. 다시 시도해 주세요.',503)
        native_installation=session.get('native_push_installation')
        session.clear()
        session['teacher']=True; session[TICKET]=ticket; session.permanent=True
        detach_session_push(owner, native_installation, x.get('push_endpoint'), action='Admin switch')
        response = jsonify(ok=True,switched_student=switching)
        # Keep this browser excluded even after signing out or testing as a student.
        response.set_cookie('blissful_analytics_excluded','1',max_age=31536000,secure=True,samesite='Lax')
        return response

    @app.post('/api/admin/logout')
    def admin_logout():
        # Revocation is mandatory, as for members; optional notification cleanup is not.
        was_teacher=auth()
        ticket=session.get(TICKET)
        if ticket:
            try:
                with context.db(timeout=3) as c:
                    c.execute('DELETE FROM admin_sessions WHERE digest=?',(ticket_digest(ticket),))
            except sqlite3.Error:
                app.logger.warning('Admin logout: session revocation unavailable.')
                return error('로그아웃을 확인하지 못했습니다. 다시 시도해 주세요.',503)
        session.pop(TICKET,None)
        native_installation=session.pop('native_push_installation',None)
        session.pop('teacher',None)
        if was_teacher:
            payload=request.get_json(silent=True)
            endpoint=payload.get('push_endpoint') if isinstance(payload,dict) else None
            detach_session_push(TEACHER_PUSH_OWNER, native_installation, endpoint, action='Admin logout')
        return jsonify(ok=True)
