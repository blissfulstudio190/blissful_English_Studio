"""Student-only OAuth code flow. Keep access/refresh tokens out of storage and URLs."""
import base64
import hashlib
import hmac
import json
import os
import re
import secrets
import sqlite3
import time
from email.message import EmailMessage
from http.client import HTTPException
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

from flask import jsonify, redirect, request, session

import studio_request_context as context
import studio_settings as settings
import studio_account_mail as mail
from studio_security import password_matches


# The browser chooses an enum, never an endpoint, scope or callback URL.
PROVIDERS = {
    'kakao': ('https://kauth.kakao.com/oauth/authorize', 'https://kauth.kakao.com/oauth/token',
              'https://kapi.kakao.com/v2/user/me'),
    'naver': ('https://nid.naver.com/oauth2.0/authorize', 'https://nid.naver.com/oauth2.0/token',
              'https://openapi.naver.com/v1/nid/me'),
    'google': ('https://accounts.google.com/o/oauth2/v2/auth', 'https://oauth2.googleapis.com/token',
               'https://openidconnect.googleapis.com/v1/userinfo'),
}
RETURN_PAGES = ('booking', 'my-lessons', 'profile', 'passes', 'cart', 'order', 'order-received', 'materials')
FLOW_TTL = 600
GRANT_TTL = 1800


def credentials(provider):
    prefix = provider.upper() + '_LOGIN_CLIENT_'
    return tuple(os.environ.get(prefix + field, '').strip() for field in ('ID', 'SECRET'))


def available():
    if (not context.is_live_member_environment() or session.get('teacher') or session.get('student_id')
            or 'BlissfulStudioApp/' in request.user_agent.string):
        return []
    origin = urlsplit(settings.BASE_URL)
    if origin.scheme != 'https' or origin.netloc.lower() != request.host.lower():
        return []
    return [key for key in PROVIDERS if all(credentials(key))]


def callback_url(provider):
    return settings.BASE_URL + '/api/student/social/' + provider + '/callback'


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None


def read_json(url, *, data=None, bearer=None):
    headers = {'Accept': 'application/json'}
    if bearer:
        headers['Authorization'] = 'Bearer ' + bearer
    payload = urlencode(data).encode() if data else None
    req = Request(url, data=payload, headers=headers)
    with build_opener(NoRedirect).open(req, timeout=7) as response:
        raw = response.read(65537)
        if response.status != 200 or len(raw) > 65536:
            raise ValueError('Provider response rejected')
        result = json.loads(raw)
        if not isinstance(result, dict) or 'error' in result:
            raise ValueError('Provider request failed')
        return result


def identity(provider, code, state, verifier):
    _, token_url, user_url = PROVIDERS[provider]
    client, secret = credentials(provider)
    fields = dict(grant_type='authorization_code', client_id=client, client_secret=secret,
                  redirect_uri=callback_url(provider), code=code)
    if provider == 'google':
        fields['code_verifier'] = verifier
    if provider == 'naver':
        fields['state'] = state
    token = read_json(token_url, data=fields).get('access_token')
    if not isinstance(token, str) or not token or len(token) > 8192:
        raise ValueError('Missing access token')
    # Only a server-exchanged token is accepted. Read the stable subject directly
    # from the issuer over TLS. Never decode or trust a client-supplied ID token.
    profile = read_json(user_url, bearer=token)
    if provider == 'naver':
        if profile.get('resultcode') != '00' or not isinstance(profile.get('response'), dict):
            raise ValueError('Invalid profile')
        profile = profile['response']
        subject = profile.get('id')
        verified = False  # Naver does not return a mailbox verification flag.
    elif provider == 'kakao':
        ident = profile.get('id')
        if type(ident) is not int or ident <= 0:
            raise ValueError('Invalid Kakao id')
        subject = str(ident)
        profile = profile.get('kakao_account', {})
        if not isinstance(profile, dict):
            raise ValueError('Invalid profile')
        verified = profile.get('is_email_valid') is True and profile.get('is_email_verified') is True
    else:
        subject = profile.get('sub')
        verified = profile.get('email_verified') is True
    if not isinstance(subject, str) or not subject.strip() or len(subject) > 255:
        raise ValueError('Missing provider subject')
    email = profile.get('email')
    email = email.strip().lower() if isinstance(email, str) else ''
    if len(email) > 200 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email) or email.endswith('.invalid'):
        email = ''
    if provider == 'google':
        domain = email.partition('@')[2]
        verified = verified and (domain == 'gmail.com' or bool(domain and domain == profile.get('hd')))
    if provider == 'kakao':
        # A verified external address can change hands after initial verification.
        verified = verified and email.partition('@')[2] in ('kakao.com', 'daum.net', 'hanmail.net')
    return digest(provider + '\0' + client + '\0' + subject), email, bool(email and verified)


def pending(c):
    proof = session.get('social_proof')
    if not proof:
        return None
    row = c.execute('SELECT * FROM student_social_flows WHERE digest=? AND subject IS NOT NULL AND expires>?',
                    (digest(proof), time.time())).fetchone()
    return row if row and row['provider'] in available() else None


def public_pending():
    if not session.get('social_proof'):
        return None
    with context.db() as c:
        row = pending(c)
        if row:
            return dict(provider=row['provider'], email=row['email'], ticket=row['digest'],
                        target=row['target'], verified=bool(row['verified']), sent=bool(row['sent']))
    return None


def attach(c, student_id, email, ticket):
    """Consume a browser-bound proof only inside a verified signup transaction."""
    row = pending(c)
    if not row or row['digest'] != ticket or not row['verified'] or row['email'] != email:
        raise ValueError('간편 로그인 인증이 만료되었어요. 다시 시도해 주세요.')
    link(c, row['provider'], row['subject'], student_id)
    c.execute('DELETE FROM student_social_flows WHERE digest=?', (row['digest'],))


def link(c, provider, subject, student_id):
    try:
        c.execute('INSERT INTO student_social_accounts(provider,subject,student_id) VALUES(?,?,?)',
                  (provider, subject, student_id))
    except sqlite3.IntegrityError:
        raise ValueError('이미 연결된 계정이 있어요. 기존 로그인 방법을 이용해 주세요.') from None


def clear_flow(c):
    proof = session.pop('social_proof', None)
    if proof:
        c.execute('DELETE FROM student_social_flows WHERE digest=?', (digest(proof),))
    session.pop('social_state', None)


def start(provider):
    if provider not in available():
        return context.error('현재 사용할 수 없는 로그인 방법입니다.', 404)
    if context.throttled('social-start'):
        return context.error('잠시 후 다시 시도해 주세요.', 429)
    data = context.body()
    target = data.get('target')
    if target not in RETURN_PAGES:
        target = 'booking'
    state, proof = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    params = dict(client_id=credentials(provider)[0], response_type='code',
                  redirect_uri=callback_url(provider), state=state)
    verifier = ''
    if provider == 'google':
        verifier = secrets.token_urlsafe(48)
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b'=')
        params.update(scope='openid email', code_challenge=challenge.decode(), code_challenge_method='S256')
    with context.db() as c:
        c.execute('BEGIN IMMEDIATE')
        clear_flow(c)
        old = session.pop('signup_proof', None)
        if old:
            c.execute('DELETE FROM signup_tokens WHERE digest=?', (mail.signup_digest(old),))
        session.pop('signup_link_digest', None)
        c.execute('DELETE FROM student_social_flows WHERE expires<=?', (time.time(),))
        c.execute('''INSERT INTO student_social_flows(digest,provider,expires,target,remember)
                     VALUES(?,?,?,?,?)''', (digest(proof), provider, time.time()+FLOW_TTL, target,
                                            int(data.get('remember_login') is True)))
        c.commit()
    session.update(social_proof=proof, social_state=[state, provider, verifier])
    return jsonify(url=PROVIDERS[provider][0] + '?' + urlencode(params))


def finish(provider, sign_in):
    failed = '/?page=login&social=failed'
    saved = session.get('social_state')
    state = request.args.get('state', '')
    if (provider not in available() or not saved or saved[1] != provider
            or not hmac.compare_digest(saved[0].encode(), state.encode())):
        return redirect(failed)
    session.pop('social_state')
    proof = session.pop('social_proof', '')
    # Consume before any provider I/O, even on denial or concurrent callback.
    with context.db() as c:
        row = c.execute('''DELETE FROM student_social_flows WHERE digest=? AND provider=?
                           AND subject IS NULL AND expires>? RETURNING target,remember''',
                        (digest(proof), provider, time.time())).fetchone()
    if not row:
        return redirect(failed)
    if request.args.get('error') == 'access_denied':
        return redirect('/?page=login&social=cancelled')
    code = request.args.get('code', '')
    if 'error' in request.args or not code or len(code) > 4096 or context.throttled('social-callback'):
        return redirect(failed)
    subject, email, verified = identity(provider, code, state, saved[2])
    with context.db() as c:
        c.execute('BEGIN IMMEDIATE')
        linked = c.execute('''SELECT s.id,s.email,s.verified,s.session_version
            FROM student_social_accounts a JOIN students s ON s.id=a.student_id
            WHERE a.provider=? AND a.subject=?''', (provider, subject)).fetchone()
        if linked:
            login(c, linked, row, sign_in)
            c.commit()
            return redirect('/?page=' + row['target'])
        grant = secrets.token_urlsafe(32)
        c.execute("""INSERT INTO student_social_flows(digest,provider,expires,target,remember,subject,email)
                     VALUES(?,?,?,?,?,?,?)""", (digest(grant), provider, time.time()+GRANT_TTL,
                                                 row['target'], row['remember'], subject, email))
        session['social_proof'] = grant
        if verified and complete(c, pending(c), email, sign_in):
            c.commit()
            return redirect('/?page=' + row['target'])
        c.commit()
    return redirect('/?page=signup&social=continue')


def login(c, member, flow, sign_in):
    if (not member['verified'] or member['id'] == settings.REVIEW_ID or member['id'].startswith('trialguest_')
            or member['email'].endswith(('@invite.blissful.invalid', '@guest.blissful.invalid'))):
        raise ValueError('로그인할 수 없는 계정입니다.')
    sign_in(c, member, bool(flow['remember']))


def complete(c, flow, email, sign_in):
    """Called only after issuer-hosted email verification or a fresh Studio mailbox code."""
    matches = c.execute("""SELECT id,email,verified,session_version FROM students
                           WHERE email=? COLLATE NOCASE LIMIT 2""", (email,)).fetchall()
    if len(matches) > 1:
        raise ValueError('계정 확인을 위해 스튜디오에 문의해 주세요.')
    if matches:
        member = matches[0]
        link(c, flow['provider'], flow['subject'], member['id'])
        c.execute('DELETE FROM student_social_flows WHERE digest=?', (flow['digest'],))
        login(c, member, flow, sign_in)
        return True
    # Reuse signup's existing verified-email grant. No student record until
    # profile, current consent, phone policy and any invitation all pass.
    signup = secrets.token_urlsafe(32)
    c.execute("""UPDATE student_social_flows SET email=?, verified=1, code_hash=NULL, sent=NULL
                 WHERE digest=?""", (email, flow['digest']))
    c.execute('INSERT INTO signup_tokens(digest,email,expires,issued,verified) VALUES(?,?,?,?,1)',
              (mail.signup_digest(signup), email, flow['expires'], time.time()))
    session['signup_proof'] = signup
    session.pop('signup_link_digest', None)
    return False


def confirm_email(sign_in):
    if context.throttled('social-email'):
        return context.error('잠시 후 다시 시도해 주세요.', 429)
    data = context.body()
    email = str(data.get('email', '')).strip().lower()
    if len(email) > 200 or not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+', email) or email.endswith('.invalid'):
        return context.error('이메일 주소를 확인해 주세요.')
    now = time.time()
    with context.db() as c:
        c.execute('BEGIN IMMEDIATE')
        flow = pending(c)
        if not flow or flow['verified'] or flow['digest'] != data.get('ticket'):
            return context.error('간편 로그인을 다시 시작해 주세요.', 409)
        key = flow['digest']
        if 'code' in data:
            code = data['code']
            if (not flow['code_hash'] or email != flow['email'] or flow['sent'] < now-600
                    or flow['attempts'] >= 5 or not isinstance(code, str) or not re.fullmatch('[0-9]{6}', code)):
                return context.error('인증번호를 다시 요청해 주세요.')
            if not hmac.compare_digest(flow['code_hash'], mail.signup_code_digest(key, code)):
                c.execute('UPDATE student_social_flows SET attempts=attempts+1 WHERE digest=?', (key,))
                c.commit()
                return context.error('인증번호가 올바르지 않습니다.')
            logged_in = complete(c, flow, email, sign_in)
            c.commit()
            return jsonify(verified=True, email=email, target=flow['target'] if logged_in else None)
        if (flow['sent'] and flow['sent'] > now-60) or c.execute(
                'SELECT 1 FROM student_social_flows WHERE email=? AND sent>?', (email, now-60)).fetchone():
            return context.error('1분 후에 인증번호를 다시 요청해 주세요.', 429)
        code = f'{secrets.randbelow(1000000):06d}'
        c.execute("""UPDATE student_social_flows SET email=?, code_hash=?, sent=?, attempts=0
                     WHERE digest=?""", (email, mail.signup_code_digest(key, code), now, key))
        c.commit()
    msg = EmailMessage()
    msg['From'], msg['To'] = settings.MAIL_FROM, email
    msg['Subject'] = '[Blissful English Studio] 간편 로그인 이메일 확인'
    msg.set_content(f'간편 로그인 인증번호는 {code}입니다. 10분 안에 입력해 주세요. 같은 이메일로 가입한 계정이 있으면 연결됩니다. 본인이 요청하지 않았다면 인증번호를 공유하지 마세요.')
    if not mail.deliver_email(msg):
        with context.db() as c:
            c.execute('UPDATE student_social_flows SET code_hash=NULL,sent=NULL WHERE digest=? AND sent=?', (key, now))
        return context.error('인증번호를 보내지 못했어요. 잠시 후 다시 시도해 주세요.', 503)
    return jsonify(ok=True)


def register_routes(app, sign_in):
    app.post('/api/student/social/<provider>/start')(start)

    @app.get('/api/student/social/<provider>/callback')
    def social_callback(provider):
        previous = dict(session)
        try:
            return finish(provider, sign_in)
        except (OSError, HTTPException, ValueError, sqlite3.Error, RecursionError):
            session.clear()
            session.update(previous)
            session.pop('social_state', None)
            session.pop('social_proof', None)
            app.logger.warning('Student social sign-in could not be completed.')
            return redirect('/?page=login&social=failed')

    @app.post('/api/student/social/cancel')
    def social_cancel():
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            row = pending(c)
            if row and row['verified']:
                old = session.pop('signup_proof', None)
                if old:
                    c.execute('DELETE FROM signup_tokens WHERE digest=?', (mail.signup_digest(old),))
            clear_flow(c)
            c.commit()
        return jsonify(ok=True)

    @app.post('/api/student/social/email')
    def social_email():
        previous = dict(session)
        try:
            return confirm_email(sign_in)
        except (sqlite3.Error, ValueError):
            session.clear()
            session.update(previous)
            return context.error('계정을 연결하지 못했어요. 기존 로그인 방법을 이용해 주세요.', 409)

    @app.get('/api/student/social/accounts')
    def social_accounts():
        with context.db() as c:
            member = context.student(c)
            if not member or not context.is_live_member_environment():
                return context.error('로그인이 필요합니다.', 401)
            providers = [r['provider'] for r in c.execute(
                'SELECT provider FROM student_social_accounts WHERE student_id=?', (member['id'],))]
            account = c.execute('SELECT password_hash FROM students WHERE id=?', (member['id'],)).fetchone()
            return jsonify(providers=providers, needsPassword=account['password_hash']=='social-only')

    @app.post('/api/student/social/unlink')
    def social_unlink():
        if context.throttled('social-unlink'):
            return context.error('잠시 후 다시 시도해 주세요.', 429)
        data = context.body()
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            member = context.student(c)
            if not member or not context.is_live_member_environment():
                return context.error('로그인이 필요합니다.', 401)
            ident = member['id']
            row = c.execute('SELECT password_hash FROM students WHERE id=?', (ident,)).fetchone()
            if not password_matches(data.get('password'), row['password_hash']):
                return context.error('현재 비밀번호를 확인해 주세요.', 403)
            if not c.execute('DELETE FROM student_social_accounts WHERE student_id=? AND provider=?',
                             (ident, str(data.get('provider')))).rowcount:
                return context.error('연결된 계정을 찾을 수 없습니다.', 404)
            c.execute('UPDATE students SET session_version=session_version+1 WHERE id=?', (ident,))
            c.execute('DELETE FROM student_remember_sessions WHERE student_id=?', (ident,))
            c.commit()
        session.clear()
        return jsonify(ok=True)
