import hashlib
import secrets
import sqlite3
import time

from flask import jsonify, request, session

import studio_public_config as public_config
import studio_request_context as context
import studio_settings as settings
import studio_site_content as site_content
import studio_social_links as social_links
from studio_native_push import detach_native_push
from studio_notification_state import push_endpoint_valid
from studio_page import select_initial_studio_view
from studio_reading_preferences import teacher_reading_voice
from studio_request_context import auth, body, error, review_request, set_student
from studio_security import password_matches
from studio_sessions import REMEMBER_SECONDS
from studio_web import app


def sign_in(c, account, remember):
    """Establish a student session for either verified credential.

    Both sign-in paths recheck the student in their transaction. The same
    version and fixed expiry must apply to password and provider sessions.
    On failure the caller rolls back and restores the previous Flask cookie.
    """
    ident, version = account['id'], account['session_version']
    token = deadline = None
    if remember:
        token = secrets.token_urlsafe(32)
        deadline = int(time.time()) + REMEMBER_SECONDS
        c.execute('DELETE FROM student_remember_sessions WHERE expires<=? OR (student_id=? AND version<>?)',
                  (time.time(), ident, version))
        c.execute('INSERT INTO student_remember_sessions VALUES(?,?,?,?)',
                  (hashlib.sha256(token.encode()).hexdigest(), ident, version, deadline))
    set_student(ident, version, permanent=remember, remember_token=token, remember_until=deadline)
    current = context.student(c)
    if not current:
        raise sqlite3.DatabaseError('Session snapshot unavailable')
    return current


def student_login():
    if context.throttled('student'): return error('Too many attempts. Try again in five minutes.',429)
    x=body();email=str(x.get('email','')).strip().lower();password=x.get('password')
    with context.db() as c:
        r=c.execute('SELECT * FROM students WHERE email=?',(email,)).fetchone()
        if not r or r['id'].startswith('trialguest_') or r['email'].endswith('@invite.blissful.invalid'): return error('없는 아이디입니다. 회원가입 해주세요.',401)
        if not password_matches(password,r['password_hash']): return error('비밀번호가 올바르지 않습니다.',401)
        if not r['verified']: return error('Please select Create account first and verify your email before signing in.',403)
        remember=x.get('remember_login') is True and not review_request() and not session.get('review_scope') and not settings.STAGING and not settings.REVIEW_MODE and r['id']!=settings.REVIEW_ID
        previous_session=dict(session)
        try:
            # Only remembered logins need a write transaction. Do not hold a
            # database write lock during password verification.
            c.execute('BEGIN IMMEDIATE' if remember else 'BEGIN')
            current=c.execute('SELECT password_hash,verified,session_version FROM students WHERE id=? AND email=?',(r['id'],email)).fetchone()
            if not current or not current['verified'] or current['password_hash']!=r['password_hash'] or current['session_version']!=r['session_version']:
                c.rollback()
                return error('계정 정보가 변경되었습니다. 다시 로그인해 주세요.',409)
            account=sign_in(c,r,remember)
            c.commit()
        except sqlite3.Error:
            c.rollback()
            session.clear();session.update(previous_session)
            app.logger.warning('Student login session transaction failed.')
            return error('로그인을 확인하지 못했습니다. 다시 시도해 주세요.',503)
        return jsonify(student=dict(account))


def student_logout():
    payload=request.get_json(silent=True)
    endpoint=payload.get('push_endpoint') if isinstance(payload,dict) else None
    owner=session.get('student_id') if bool(session.get('review_scope')) == bool(review_request()) else None
    token=session.get('remember_token')
    # Remember-token revocation is mandatory; optional push cleanup is not.
    if token:
        try:
            with context.db(timeout=3) as c:
                c.execute('DELETE FROM student_remember_sessions WHERE digest=?',(hashlib.sha256(token.encode()).hexdigest(),))
        except sqlite3.Error:
            app.logger.warning('Student logout: remember-token revocation unavailable.')
            return error('로그아웃을 확인하지 못했습니다. 다시 시도해 주세요.',503)
    native_installation=session.get('native_push_installation')
    session.clear()
    if owner and native_installation:
        try:
            with context.db(timeout=0.5) as c: detach_native_push(c,owner,native_installation)
        except sqlite3.Error:
            app.logger.warning('Student logout: optional native push cleanup failed.')
    if owner and push_endpoint_valid(endpoint):
        try:
            with context.db(timeout=0.5) as c:
                c.execute('DELETE FROM push_subscriptions WHERE student_id=? AND endpoint=?',(owner,endpoint))
        except sqlite3.Error:
            app.logger.warning('Student logout: optional push subscription cleanup failed.')
    return jsonify(ok=True)


def student_me():
    try:
        return jsonify(studio_session_snapshot())
    except (sqlite3.Error, OSError):
        app.logger.warning('Student session lookup temporarily unavailable.')
        return error('로그인 상태를 일시적으로 확인할 수 없습니다. 다시 시도해 주세요.',503)


def studio_session_snapshot():
    # Guests do not require a database lookup; teacher preferences are private.
    if not session.get('student_id'):
        if auth():
            with context.db(timeout=3) as c:
                return {'student':None,'teacher':True,'teacher_speech_voice':teacher_reading_voice(c)}
        pending = social_links.public_pending()
        if pending:
            return {'student':None,'teacher':False,'social':pending}
        return {'student':None,'teacher':False}
    with context.db(timeout=3) as c:
        r=context.student(c)
        return {'student':dict(r) if r else None,'teacher':auth() and not r}


def add_studio_bootstrap(page, *, initial_member_route=False):
    # The HTML is no-store. Serialize with the existing script-safe JSON
    # helper; never include credentials, raw cookies or remember tokens.
    try:
        payload={'config':public_config.config().get_json(),'me':studio_session_snapshot()}
    except (sqlite3.Error, OSError):
        app.logger.warning('Studio session bootstrap unavailable; client will retry.')
        return page
    if initial_member_route and payload['me']['student']:
        # Render the verified member's requested section before optional scripts run.
        # The normal API ownership checks still protect all private data.
        route=request.args.get('page')
        member_views={'booking':'student','my-lessons':'myLessons','passes':'passes'}
        if not payload['me']['student'].get('guest_trial'):
            member_views['profile']='profile'
        if route in member_views:
            page=select_initial_studio_view(page,member_views[route])
    return page.replace('</head>','<script type="application/json" id="studioBootstrap">'+site_content.seo_json(payload)+'</script></head>',1)


def register_routes(app):
    app.post('/api/student/login')(student_login)

    app.post('/api/student/logout')(student_logout)

    app.get('/api/student/me')(student_me)
