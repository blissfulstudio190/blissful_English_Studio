"""Identify name-only mock exam guests. No database, routes or member session changes."""
from datetime import datetime, timedelta

from flask import current_app, has_request_context, request
from itsdangerous import BadSignature, URLSafeSerializer

import studio_settings as settings

PREFIX = 'mockguest_'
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
    'opic-survey', 'speaking-history', 'speaking-results', 'speaking-report', 'speaking-feedback', 'tts'))
MAX_GUESTS = 300
MAX_ATTEMPTS = 20
MAX_MEDIA_BYTES = 2 * 1024 ** 3
# Part of the shared daily AI allowance, so visitors cannot use up the members' share.
DAILY_AI_REQUESTS = 50
DAILY_SPEECH_CHARS = 60000


def is_guest(owner):
    return str(owner or '').startswith(PREFIX)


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
    if saved >= MAX_ATTEMPTS:
        return '저장할 수 있는 모의고사 횟수를 모두 사용했어요.'
    used = sum(c.execute(f"SELECT COALESCE(SUM(LENGTH(recording)),0) FROM {table} WHERE substr(owner,1,?)=?",
                         (len(PREFIX), PREFIX)).fetchone()[0]
               for table in ('speaking_answers', 'speaking_first_takes'))
    return '저장 공간이 가득 찼어요. 스튜디오에 알려 주세요.' if used >= MAX_MEDIA_BYTES else None
