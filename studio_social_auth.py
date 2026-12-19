"""Browser-bound student sign-in, account linking and revocation.

There are two short-lived proofs. The first authorizes exactly one callback
from the browser that started the flow. The second can complete one signup
or identify an existing account after mailbox verification. Neither proof
is a Studio login. Only the normal student session establishes that role.
"""
import hmac
import re
import secrets
import sqlite3
import time
from email.message import EmailMessage
from http.client import HTTPException

from flask import jsonify, redirect, request, session

import studio_account_mail as mail
import studio_request_context as context
import studio_settings as settings
import studio_social_providers as providers
from studio_security import password_matches
from studio_social_providers import digest


RETURN_PAGES = ('booking', 'my-lessons', 'profile', 'passes', 'cart', 'order', 'order-received', 'materials')
FLOW_TTL = 600
GRANT_TTL = 1800


def pending(c):
    # The ticket visible in the form prevents tabs from submitting each
    # other's signup. The signed session proof is required independently.
    proof = session.get('social_proof')
    if not proof:
        return None
    row = c.execute('SELECT * FROM student_social_flows WHERE digest=? AND subject IS NOT NULL AND expires>?',
                    (digest(proof), time.time())).fetchone()
    return row if row and row['provider'] in providers.available() else None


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
    """Insert only. Both unique constraints are intentional.

    Another student cannot claim an existing subject. A second subject
    from this provider cannot silently replace an existing login method.
    """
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
    if provider not in providers.available():
        return context.error('현재 사용할 수 없는 로그인 방법입니다.', 404)
    if context.throttled('social-start'):
        return context.error('잠시 후 다시 시도해 주세요.', 429)
    data = context.body()
    target = data.get('target')
    if target not in RETURN_PAGES:
        target = 'booking'
    # State travels to the provider. The independent random proof stays in
    # the browser cookie, and only its digest is retained in the database.
    state, proof = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    url, verifier = providers.authorization(provider, state)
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
    return jsonify(url=url)


def finish(provider, sign_in):
    failed = '/?page=login&social=failed'
    saved = session.get('social_state')
    state = request.args.get('state', '')
    if (provider not in providers.available() or not saved or saved[1] != provider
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
    subject, email, verified = providers.identity(provider, code, state, saved[2])
    with context.db() as c:
        c.execute('BEGIN IMMEDIATE')
        linked = c.execute('''SELECT s.id,s.email,s.verified,s.session_version
            FROM student_social_accounts a JOIN students s ON s.id=a.student_id
            WHERE a.provider=? AND a.subject=?''', (provider, subject)).fetchone()
        # Look up the original subject first. Email changes at the provider
        # must never transfer an established login to a different student.
        if linked:
            login(c, linked, row, sign_in)
            c.commit()
            return redirect('/?page=' + row['target'])
        # No existing mapping. Rotate the proof so a replay of the original
        # browser cookie cannot be used to confirm or alter this identity.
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
    # Recheck the mailbox inside the same write transaction as the link and
    # session creation. Leave passes, bookings and learning rows untouched.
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


def verify_code(c, flow, email, code, now, sign_in):
    """Count failures against the same challenge, never the student login.

    Confirmation, link insertion and proof consumption share a transaction.
    Any exception restores the previous session and rolls back the write.
    """
    key = flow['digest']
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


def confirm_email(sign_in):
    if context.throttled('social-email'):
        return context.error('잠시 후 다시 시도해 주세요.', 429)
    data = context.body()
    email = providers.email_address(data.get('email'))
    if not email:
        return context.error('이메일 주소를 확인해 주세요.')
    now = time.time()
    with context.db() as c:
        c.execute('BEGIN IMMEDIATE')
        flow = pending(c)
        if not flow or flow['verified'] or flow['digest'] != data.get('ticket'):
            return context.error('간편 로그인을 다시 시작해 주세요.', 409)
        key = flow['digest']
        if 'code' in data:
            return verify_code(c, flow, email, data['code'], now, sign_in)
        if (flow['sent'] and flow['sent'] > now-60) or c.execute(
                'SELECT 1 FROM student_social_flows WHERE email=? AND sent>?', (email, now-60)).fetchone():
            return context.error('1분 후에 인증번호를 다시 요청해 주세요.', 429)
        code = f'{secrets.randbelow(1000000):06d}'
        c.execute("""UPDATE student_social_flows SET email=?, code_hash=?, sent=?, attempts=0
                     WHERE digest=?""", (email, mail.signup_code_digest(key, code), now, key))
        c.commit()
    # Keep mail delivery outside the SQLite write lock. An unsuccessful
    # delivery must not cancel a newer code requested in the meantime.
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

    # Account management is available even when a provider is temporarily
    # disabled. Students can always use email recovery to set a password.
    @app.get('/api/student/social/accounts')
    def social_accounts():
        with context.db() as c:
            member = context.student(c)
            if not member or not context.is_live_member_environment():
                return context.error('로그인이 필요합니다.', 401)
            linked = [r['provider'] for r in c.execute(
                'SELECT provider FROM student_social_accounts WHERE student_id=?', (member['id'],))]
            account = c.execute('SELECT password_hash FROM students WHERE id=?', (member['id'],)).fetchone()
            return jsonify(providers=linked, needsPassword=account['password_hash']=='social-only')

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
            # A removed login may have active sessions on other devices.
            # Invalidate ordinary and remembered cookies in one commit.
            c.execute('UPDATE students SET session_version=session_version+1 WHERE id=?', (ident,))
            c.execute('DELETE FROM student_remember_sessions WHERE student_id=?', (ident,))
            c.commit()
        session.clear()
        return jsonify(ok=True)
