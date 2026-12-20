import hashlib
import hmac
import sqlite3

from flask import jsonify, request, session

import studio_request_context as context
import studio_settings as settings
from studio_session_push import detach_session_push
from studio_notification_state import TEACHER_PUSH_OWNER
from studio_request_context import auth, body, error, review_request


def register_routes(app):
    @app.post('/api/admin/login')
    def admin_login():
        if review_request() or session.get('review_scope'): return error('Admin login unavailable in review mode.',403)
        x=body(); owner=session.get('student_id'); switching=bool(owner)
        if context.throttled('teacher'): return error('로그인 시도가 너무 많습니다. 5분 후 다시 시도해 주세요.',429)
        password=x.get('password','')
        if not isinstance(password,str) or len(password)>256: return error('관리자 비밀번호가 올바르지 않습니다.',401)
        expected=hashlib.sha256(settings.ADMIN.encode()).hexdigest() if settings.ADMIN else settings.PREVIEW_ADMIN_HASH
        if not hmac.compare_digest(hashlib.sha256(password.encode()).hexdigest(),expected): return error('관리자 비밀번호가 올바르지 않습니다.',401)
        # The server session, not a potentially stale client role, determines whether
        # this authenticated admin login switches accounts. Do not change the student
        # session before the password is verified and its remember token revoked.
        token=session.get('remember_token')
        if switching and token:
            try:
                with context.db(timeout=3) as c:
                    c.execute('DELETE FROM student_remember_sessions WHERE digest=? AND student_id=?',(hashlib.sha256(token.encode()).hexdigest(),owner))
            except sqlite3.Error:
                app.logger.warning('Admin switch: student remember-token revocation unavailable.')
                return error('계정 전환을 확인하지 못했습니다. 다시 시도해 주세요.',503)
        native_installation=session.get('native_push_installation')
        session.clear()
        session['teacher']=True; session.permanent=True
        detach_session_push(owner, native_installation, x.get('push_endpoint'), action='Admin switch')
        response = jsonify(ok=True,switched_student=switching)
        # Keep this browser excluded even after signing out or testing as a student.
        response.set_cookie('blissful_analytics_excluded','1',max_age=31536000,secure=True,samesite='Lax')
        return response

    @app.post('/api/admin/logout')
    def admin_logout():
        # Session revocation must not depend on optional notification cleanup.
        was_teacher=auth()
        native_installation=session.pop('native_push_installation',None)
        session.pop('teacher',None)
        if was_teacher:
            payload=request.get_json(silent=True)
            endpoint=payload.get('push_endpoint') if isinstance(payload,dict) else None
            detach_session_push(TEACHER_PUSH_OWNER, native_installation, endpoint, action='Admin logout')
        return jsonify(ok=True)
