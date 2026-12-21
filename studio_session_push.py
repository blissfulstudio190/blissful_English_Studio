"""Detach only this installation and browser when the signed-in identity changes."""
import sqlite3

from flask import current_app

import studio_request_context as context
from studio_native_push import detach_native_push
from studio_notification_state import TEACHER_PUSH_OWNER, push_endpoint_valid


def detach_session_push(owner, installation, endpoint, *, action):
    # Session and remember-token revocation belong to the caller. Failure in either
    # optional cleanup must leave the other channel and sign-out able to proceed.
    if not owner:
        return
    if installation:
        try:
            with context.db(timeout=0.5) as db:
                detach_native_push(db, owner, installation)
        except sqlite3.Error:
            current_app.logger.warning('%s: optional native push cleanup failed.', action)

    # Older teacher subscriptions accepted longer URLs.
    if owner == TEACHER_PUSH_OWNER:
        if not isinstance(endpoint, str) or not 0 < len(endpoint) <= 4096:
            return
        timeout = 1
    else:
        if not push_endpoint_valid(endpoint):
            return
        timeout = 0.5
    try:
        with context.db(timeout=timeout) as db:
            db.execute('DELETE FROM push_subscriptions WHERE student_id=? AND endpoint=?',
                       (owner, endpoint))
    except sqlite3.Error:
        current_app.logger.warning('%s: optional push subscription cleanup failed.', action)
