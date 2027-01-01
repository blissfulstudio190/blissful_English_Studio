"""Identify name-only mock exam guests. No database, routes or member session changes."""
from studio_support import contact_support
from datetime import datetime, timedelta

from flask import current_app, has_request_context, request
from itsdangerous import BadSignature, URLSafeSerializer

import studio_mock_limits as limits
import studio_settings as settings
from studio_mock_limits import PREFIX, is_guest

COOKIE = 'studio_mock_guest'
# The links close at midnight in Korea when each date begins.
LINKS = {
    'toss': dict(label='TOEIC Speaking', expires=datetime(2026, 12, 28, tzinfo=settings.KST)),
    'opic': dict(label='OPIc', expires=datetime(2026, 12, 31, tzinfo=settings.KST)),
}
# Someone who began before the deadline can finish and save.
GRACE = timedelta(hours=3)
# A guest is only a student on these routes. Every other route sees a visitor.
API_PATHS = frozenset('/api/studio/' + name for name in (
    'opic-survey', 'speaking-history', 'speaking-results', 'speaking-report', 'speaking-feedback', 'pronunciation', 'tts'))


def is_open(exam, now):
    return now < LINKS[exam]['expires']


def serializer():
    return URLSafeSerializer(current_app.secret_key, salt='studio-mock-guest')


def cookie_guest():
    """Read the signed browser identity. It never replaces a member or teacher session."""
    try:
        owner = serializer().loads(request.cookies.get(COOKIE, ''))
    except BadSignature:
        return None
    return owner if isinstance(owner, str) and is_guest(owner) else None


def request_guest(now):
    if not has_request_context() or request.path not in API_PATHS:
        return None
    if now >= max(link['expires'] for link in LINKS.values()) + GRACE:
        return None
    return cookie_guest()


def storage_error(c, owner, attempt):
    """Bound public uploads. Called after the results tables are installed."""
    saved = c.execute('SELECT COUNT(*) FROM speaking_results WHERE owner=? AND attempt<>?',
                      (owner, str(attempt))).fetchone()[0]
    if saved >= limits.MAX_ATTEMPTS:
        return '저장할 수 있는 모의고사 횟수를 모두 사용했어요.'
    used = sum(c.execute(f"SELECT COALESCE(SUM(LENGTH(recording)),0) FROM {table} WHERE substr(owner,1,?)=?",
                         (len(PREFIX), PREFIX)).fetchone()[0]
               for table in ('speaking_answers', 'speaking_first_takes'))
    return contact_support('저장 공간이 가득 찼어요.') if used >= limits.MAX_MEDIA_BYTES else None
