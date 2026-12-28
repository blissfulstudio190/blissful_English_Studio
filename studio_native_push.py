"""Native push delivery reuses the existing notification dispatch and opt-ins.

No provider call occurs unless both the live notification gate and explicit
native push configuration are enabled. Device identity is an installation
secret, never a password or a user-provided recipient ID.
"""
import hashlib
import os
import re
import time

from flask import jsonify, request, session

_TOKEN = re.compile(r'(?:ExponentPushToken|ExpoPushToken)\[[A-Za-z0-9_-]{10,256}\]\Z')
_KEY = re.compile(r'[a-f0-9]{64}\Z')
_MAX_AGE = 30 * 86400
_PROVIDER = 'https://exp.host/--/api/v2/push/send'


def native_push_init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS native_push_devices(
        installation TEXT PRIMARY KEY, owner TEXT NOT NULL, token TEXT UNIQUE NOT NULL,
        refreshed REAL NOT NULL)""")
    c.execute('CREATE INDEX IF NOT EXISTS native_push_owner ON native_push_devices(owner)')
    c.execute("""CREATE TRIGGER IF NOT EXISTS native_push_student_deleted
        AFTER DELETE ON students BEGIN DELETE FROM native_push_devices WHERE owner=OLD.id; END""")


def native_push_ready(live_ready):
    return bool(live_ready and os.environ.get('EXPO_PUSH_ENABLED') == '1'
                and os.environ.get('EXPO_PUSH_ACCESS_TOKEN', '').strip())


def installation_digest(key):
    if not isinstance(key, str) or not _KEY.fullmatch(key):
        raise ValueError('기기 연결 정보가 올바르지 않습니다.')
    return hashlib.sha256(key.encode('ascii')).hexdigest()


def detach_native_push(c, owner, digest):
    if owner and isinstance(digest, str) and _KEY.fullmatch(digest):
        c.execute('DELETE FROM native_push_devices WHERE owner=? AND installation=?', (owner, digest))


def attach_native_push(c, owner, key, token, stamp):
    digest = installation_digest(key)
    if not isinstance(token, str) or not _TOKEN.fullmatch(token):
        raise ValueError('유효한 앱 알림 연결 정보가 필요합니다.')
    c.execute('DELETE FROM native_push_devices WHERE refreshed<=?', (stamp-_MAX_AGE,))
    existing = c.execute('SELECT installation FROM native_push_devices WHERE token=?', (token,)).fetchone()
    if existing and existing[0] != digest:
        raise ValueError('이미 다른 기기 연결에서 사용 중입니다.')
    count = c.execute('SELECT COUNT(*) FROM native_push_devices WHERE owner=? AND installation<>?', (owner, digest)).fetchone()[0]
    if count >= 5:
        raise ValueError('연결할 수 있는 앱 기기 수를 초과했습니다.')
    c.execute("""INSERT INTO native_push_devices VALUES(?,?,?,?)
        ON CONFLICT(installation) DO UPDATE SET owner=excluded.owner,
        token=excluded.token,refreshed=excluded.refreshed""", (digest, owner, token, stamp))
    return digest


def native_push_devices(c, owner, stamp):
    return [dict(row) for row in c.execute(
        'SELECT installation,owner,token FROM native_push_devices WHERE owner=? AND refreshed>?', (owner,stamp-_MAX_AGE))]


def send_native_push(c, device, *, ready, transport=None):
    if not ready or not _TOKEN.fullmatch(device.get('token','')):
        return False
    # Do not send student identities, lesson content, document text or URLs.
    if transport is None:
        import requests
        transport = requests.post
    try:
        response = transport(_PROVIDER, json={
            'to':device['token'], 'title':'Blissful Studio',
            'body':'새 알림이 있습니다. 앱에서 확인해 주세요.',
            'data':{'kind':'studio-notice'}, 'ttl':3600,
        }, headers={'Authorization':'Bearer '+os.environ.get('EXPO_PUSH_ACCESS_TOKEN','').strip()},
            timeout=8, allow_redirects=False)
        if response.status_code != 200:
            return False
        data = response.json().get('data', {})
        if data.get('details', {}).get('error') == 'DeviceNotRegistered':
            c.execute('DELETE FROM native_push_devices WHERE installation=? AND token=?',
                      (device['installation'],device['token']))
            return None  # Already unregistered and now removed; not a failure.
        # Accepted provider ticket, not proof of eventual delivery to a phone.
        return data.get('status') == 'ok'
    except Exception:
        return False


def register_native_push_routes(app, *, db, auth, student, review_request, ready, error, throttled, teacher_owner):
    @app.post('/api/studio/native-push')
    def studio_native_push():
        value=request.get_json(silent=True)
        if not isinstance(value,dict) or review_request() or session.get('review_scope'):
            return error('앱 알림 연결을 확인해 주세요.',403)
        if throttled('native-push'):
            return error('잠시 후 다시 시도해 주세요.',429)
        try:
            digest=installation_digest(value.get('installation'))
            with db() as c:
                if value.get('action')=='disconnect':
                    # The 256-bit installation secret authorizes deletion only.
                    c.execute('DELETE FROM native_push_devices WHERE installation=?',(digest,))
                    if session.get('native_push_installation')==digest:
                        session.pop('native_push_installation',None)
                    return jsonify(ok=True)
                if value.get('action')!='register':
                    return error('지원되지 않는 요청입니다.',400)
                a=student(c)
                owner=teacher_owner if auth() and not a else a['id'] if a and not a['guest_trial'] and not auth() else None
                if not owner:
                    return error('로그인 후 이용해 주세요.',403)
                if not ready():
                    return error('앱 푸시 서버 설정이 필요합니다.',503)
                c.execute('BEGIN IMMEDIATE')
                digest=attach_native_push(c,owner,value['installation'],value.get('token'),time.time())
                c.commit()
                session['native_push_installation']=digest
                return jsonify(ok=True)
        except ValueError as exc:
            return error(str(exc),400)
