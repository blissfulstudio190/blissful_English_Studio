"""Create the shared Flask application and configure its signed, revocable member sessions."""
import os
import secrets
from datetime import timedelta

from flask import Flask

import studio_settings as settings
from studio_upload_limits import REQUEST_MAX_BYTES
from studio_sessions import StudentRememberSessionInterface


os.umask(0o077)
app=Flask('app',static_folder='static')
app.config['MAX_CONTENT_LENGTH']=REQUEST_MAX_BYTES
app.secret_key=settings.SESSION_KEY or secrets.token_hex(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE='Lax',SESSION_COOKIE_SECURE=(settings.PUBLIC or settings.STAGING),PERMANENT_SESSION_LIFETIME=timedelta(hours=12))
app.session_interface=StudentRememberSessionInterface()
