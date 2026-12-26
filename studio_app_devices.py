"""Connect the separate Favbread app to a member: one press in the app, one on the website, then one key per device.

The app opens the website with the hash of a secret it keeps. The member agrees there, and the code that goes back
works only together with that secret, so another app that catches it has nothing. Typing a code by hand stays for
a member whose website is open on another device.

The app never sees a password, so members who sign in with Kakao, Naver or Google connect the same way.
A key opens only the addresses in this file. It is not a website session and never fills one, so booking,
passes, payments, lessons and teacher pages stay closed to it. Off unless FAVBREAD_APP_LINK=1.
"""
from functools import wraps
import hashlib
import re
import secrets
import time

from flask import request

import studio_request_context as context
import studio_settings as settings
from studio_http import private_json

# No 0/O, 1/I/L: the code is read from one screen and typed on another.
ALPHABET = '23456789ABCDEFGHJKMNPQRSTUVWXYZ'
CODE_SECONDS = 600
IDLE_SECONDS = 180 * 86400
DEVICE_LIMIT = 5


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def available():
    return settings.FAVBREAD_APP_LINK and not settings.STAGING and not settings.REVIEW_MODE and not context.review_request()


def device_schema(c):
    c.execute("""CREATE TABLE IF NOT EXISTS app_link_codes(
        student_id TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL, version INTEGER NOT NULL, expires REAL NOT NULL,
        challenge TEXT NOT NULL DEFAULT '')""")
    c.execute("""CREATE TABLE IF NOT EXISTS app_devices(
        id TEXT PRIMARY KEY, digest TEXT UNIQUE NOT NULL, student_id TEXT NOT NULL, version INTEGER NOT NULL,
        name TEXT NOT NULL, created REAL NOT NULL, seen REAL NOT NULL)""")
    c.execute('CREATE INDEX IF NOT EXISTS app_device_owner ON app_devices(student_id)')
    c.execute("""CREATE TRIGGER IF NOT EXISTS remove_app_devices AFTER DELETE ON students BEGIN
        DELETE FROM app_link_codes WHERE student_id=OLD.id;
        DELETE FROM app_devices WHERE student_id=OLD.id;
    END""")


# A new password, a new email or "sign out everywhere" raises session_version, and every key from before stops working.
MEMBER = """s.verified=1 AND s.enrollment_status<>'withdrawn' AND substr(s.id,1,11)<>'trialguest_'
    AND s.email NOT LIKE '%@invite.blissful.invalid'"""


def device_member(c):
    """The member behind this request's key, or None. Cookies are never read."""
    kind, _, key = request.headers.get('Authorization', '').partition(' ')
    if kind != 'Bearer' or not re.fullmatch(r'[A-Za-z0-9_-]{43}', key):
        return None
    return c.execute(f"""SELECT d.id AS device,d.seen,s.id,s.nickname,s.avatar FROM app_devices d
        JOIN students s ON s.id=d.student_id AND s.session_version=d.version
        WHERE d.digest=? AND d.seen>? AND s.id<>? AND {MEMBER}""",
        (digest(key), time.time() - IDLE_SECONDS, settings.REVIEW_ID)).fetchone()


def app_route(view):
    """An address for a connected app. The view gets the connection and the member, and nothing from a cookie."""
    @wraps(view)
    def opened():
        if not available():
            return context.error('Not found.', 404)
        with context.db() as c:
            member = device_member(c)
            if not member:
                return context.error('앱 연결이 끊겼어요. 다시 연결해 주세요.', 401)
            if time.time() - member['seen'] > 3600:
                c.execute('UPDATE app_devices SET seen=? WHERE id=?', (time.time(), member['device']))
            return view(c, member)
    return opened


def member_route(view):
    """An address for the signed-in member on the website."""
    @wraps(view)
    def opened():
        if not available():
            return context.error('Not found.', 404)
        with context.db() as c:
            me = context.learning_member_id(c)
            if not me or me == settings.REVIEW_ID:
                return context.error('로그인 후 이용해 주세요.', 403)
            return view(c, me)
    return opened


def device_list(c, me):
    rows = c.execute("""SELECT d.id,d.name,d.created,d.seen FROM app_devices d JOIN students s ON s.id=d.student_id AND s.session_version=d.version
        WHERE d.student_id=? AND d.seen>? ORDER BY d.seen DESC""", (me, time.time() - IDLE_SECONDS))
    return [dict(row) for row in rows]


def public_member(c, ident, nickname, avatar):
    """What the app may show about its owner. No email, phone number, full name or enrollment detail."""
    from studio_friend_directory import member_names
    return dict(name=nickname or member_names(c).get(ident, 'Member'), avatar=avatar)


@member_route
def devices(c, me):
    return private_json(devices=device_list(c, me))


@member_route
def new_code(c, me):
    if context.throttled('app-code'):
        return context.error('잠시 후 다시 시도해 주세요.', 429)
    challenge = context.body().get('challenge', '')
    if not isinstance(challenge, str) or not re.fullmatch(r'(?:[a-f0-9]{64})?', challenge):
        return context.error('앱에서 다시 시작해 주세요.')
    code = ''.join(secrets.choice(ALPHABET) for _ in range(8))
    c.execute('BEGIN IMMEDIATE')
    c.execute('DELETE FROM app_link_codes WHERE expires<=?', (time.time(),))
    # One code at a time: asking again makes the earlier one useless.
    c.execute("""INSERT OR REPLACE INTO app_link_codes(student_id,digest,version,expires,challenge)
        SELECT id,?,session_version,?,? FROM students WHERE id=?""", (digest(code), time.time() + CODE_SECONDS, challenge, me))
    c.commit()
    return private_json(code=code[:4] + '-' + code[4:], seconds=CODE_SECONDS)


@member_route
def remove_device(c, me):
    c.execute('DELETE FROM app_devices WHERE id=? AND student_id=?', (str(context.body().get('id')), me))
    return private_json(devices=device_list(c, me))


def connect():
    """Exchange a code for this device's key. The code works once."""
    if not available():
        return context.error('Not found.', 404)
    if context.throttled('app-connect'):
        return context.error('잠시 후 다시 시도해 주세요.', 429)
    data = context.body()
    code = re.sub(r'[\s-]', '', data['code']).upper() if isinstance(data.get('code'), str) else ''
    # A code made for one app needs that app's secret. A typed code has none, and never passes as the other kind.
    verifier = data.get('verifier', '')
    challenge = digest(verifier) if isinstance(verifier, str) and verifier else ''
    name = ' '.join(data['device'].split())[:40] if isinstance(data.get('device'), str) else ''
    with context.db() as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute(f"""SELECT s.id,s.nickname,s.avatar,s.session_version FROM app_link_codes l
            JOIN students s ON s.id=l.student_id AND s.session_version=l.version
            WHERE l.digest=? AND l.challenge=? AND l.expires>? AND {MEMBER}""", (digest(code), challenge, time.time())).fetchone()
        if not row:
            return context.error('코드가 맞지 않거나 시간이 지났어요. 웹사이트에서 새 코드를 만들어 주세요.', 400)
        key, now = secrets.token_urlsafe(32), time.time()
        c.execute('DELETE FROM app_link_codes WHERE student_id=?', (row['id'],))
        c.execute('DELETE FROM app_devices WHERE student_id=? AND (version<>? OR seen<=?)', (row['id'], row['session_version'], now - IDLE_SECONDS))
        # The least recently used device makes room.
        c.execute("""DELETE FROM app_devices WHERE id IN (SELECT id FROM app_devices WHERE student_id=?
            ORDER BY seen DESC LIMIT -1 OFFSET ?)""", (row['id'], DEVICE_LIMIT - 1))
        c.execute('INSERT INTO app_devices VALUES(?,?,?,?,?,?,?)',
                  (secrets.token_hex(8), digest(key), row['id'], row['session_version'], name or 'Favbread', now, now))
        c.commit()
        return private_json(key=key, member=public_member(c, row['id'], row['nickname'], row['avatar']))


@app_route
def me(c, member):
    return private_json(member=public_member(c, member['id'], member['nickname'], member['avatar']))


@app_route
def disconnect(c, member):
    c.execute('DELETE FROM app_devices WHERE id=?', (member['device'],))
    return private_json(ok=True)


def register_routes(app):
    app.get('/api/student/app-devices', endpoint='app_devices')(devices)
    app.post('/api/student/app-code', endpoint='app_link_code')(new_code)
    app.post('/api/student/app-devices/remove', endpoint='app_device_remove')(remove_device)
    app.post('/api/app/v1/connect', endpoint='app_v1_connect')(connect)
    app.get('/api/app/v1/me', endpoint='app_v1_me')(me)
    app.post('/api/app/v1/disconnect', endpoint='app_v1_disconnect')(disconnect)
