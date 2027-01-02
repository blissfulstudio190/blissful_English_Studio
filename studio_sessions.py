"""Opt-in student persistence without extending administrator or guest sessions."""
from datetime import datetime, timezone
import time
from flask import has_request_context, request
from flask.sessions import SecureCookieSessionInterface
from itsdangerous import BadSignature

REMEMBER_SECONDS=14*24*60*60
LEGACY_REMEMBER_SECONDS=30*24*60*60

class StudentRememberSessionInterface(SecureCookieSessionInterface):
    @staticmethod
    def review_path():
        return has_request_context() and (request.path == '/review' or request.path.startswith('/review/'))

    def get_cookie_name(self, app):
        name = super().get_cookie_name(app)
        return name + '_review' if self.review_path() else name

    def get_cookie_path(self, app):
        return '/review' if self.review_path() else super().get_cookie_path(app)

    @staticmethod
    def normalize_remember_deadline(data):
        # Older signed cookies carry a 30-day deadline. Derive the original
        # issue time rather than invalidating all existing sessions on deploy.
        deadline=data.get('remember_until')
        if type(deadline) is int and 'remember_token' in data and 'remember_duration' not in data:
            data['remember_until']=deadline-LEGACY_REMEMBER_SECONDS+REMEMBER_SECONDS
            data['remember_duration']=REMEMBER_SECONDS

    @staticmethod
    def remembered(data):
        ident=data.get('student_id')
        deadline=data.get('remember_until')
        return (isinstance(ident,str) and not ident.startswith('trialguest_')
                and not data.get('teacher') and not data.get('review_scope')
                and data.get('_permanent') is True
                and isinstance(data.get('remember_token'),str)
                and data.get('remember_duration') == REMEMBER_SECONDS
                and type(deadline) is int and time.time()<deadline<=time.time()+REMEMBER_SECONDS)

    def open_session(self,app,request):
        normal=super().open_session(app,request)
        if normal is None:
            return None
        if normal:
            if 'remember_token' in normal or 'remember_until' in normal:
                self.normalize_remember_deadline(normal)
                if not self.remembered(normal):
                    return self.session_class()
            return normal
        serializer=self.get_signing_serializer(app)
        value=request.cookies.get(self.get_cookie_name(app))
        if serializer and value:
            try:
                data=serializer.loads(value,max_age=REMEMBER_SECONDS)
                legacy='remember_duration' not in data
                self.normalize_remember_deadline(data)
                if self.remembered(data):
                    restored=self.session_class(data)
                    if legacy: restored.modified=True
                    return restored
            except BadSignature:
                pass
        return normal

    def should_set_cookie(self, app, session):
        # A remembered login expires at a fixed deadline. Reissuing its unchanged
        # cookie on a late response can overwrite a newer teacher login in the browser.
        # Public script responses may be reused by a shared cache.
        if has_request_context() and request.endpoint in ('studio_asset', 'studio_module'):
            return False
        if not session.modified and self.remembered(session):
            return False
        return super().should_set_cookie(app, session)

    def get_expiration_time(self,app,session):
        if self.remembered(session):
            return datetime.fromtimestamp(session['remember_until'],timezone.utc)
        return super().get_expiration_time(app,session)
