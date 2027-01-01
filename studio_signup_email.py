from studio_support import CUSTOMER_SUPPORT, contact_support
import hashlib
from studio_contact_fields import valid_email_syntax
import hmac
import re
import secrets
import time
from email.message import EmailMessage

from flask import jsonify, session

import studio_account_mail as account_mail
import studio_member_phone as member_phone
import studio_request_context as context
import studio_settings as settings
from studio_request_context import body, error
from studio_security import new_password_error, password_hash


def signup_grant(c):
    proof=session.get('signup_proof')
    if not isinstance(proof,str): return None
    return c.execute('SELECT t.* FROM signup_tokens t WHERE t.digest=? AND t.verified=1 AND t.expires>? AND NOT EXISTS (SELECT 1 FROM students s WHERE s.email=t.email COLLATE NOCASE)',(account_mail.signup_digest(proof),time.time())).fetchone()


def register_routes(app):
    @app.post('/api/student/signup-email')
    def signup_email():
        if context.throttled('signup-mail'): return error('Too many attempts. Try again in five minutes.',429)
        email=str(body().get('email','')).strip().lower()
        if len(email)>200 or not valid_email_syntax(email): return error('Enter a valid email address.')
        token=secrets.token_urlsafe(32); digest=account_mail.signup_digest(token); t=time.time()
        code=f'{secrets.randbelow(1000000):06d}'
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('DELETE FROM signup_tokens WHERE expires<=?',(t,))
            existing=c.execute('SELECT 1 FROM students WHERE email=? COLLATE NOCASE',(email,)).fetchone()
            if existing:
                c.rollback()
                app.logger.info('Signup email skipped: existing account')
                return error('이미 회원가입 하셨습니다. 로그인해주세요.',409)
            if not settings.MAIL_READY:
                c.rollback()
                app.logger.warning('Signup email not sent: missing authenticated mail configuration')
                return error(f'Email verification is not available yet. Contact {CUSTOMER_SUPPORT}.',503)
            # A new verification request replaces any prior proof in this browser.
            # Registration must always match the newly verified email exactly.
            old_proof=session.get('signup_proof')
            if isinstance(old_proof,str):
                c.execute('DELETE FROM signup_tokens WHERE digest=? AND verified=1',(account_mail.signup_digest(old_proof),))
            if c.execute('SELECT 1 FROM signup_tokens WHERE email=? AND verified=0 AND issued>?',(email,t-60)).fetchone():
                c.commit();session.pop('signup_proof',None);session.pop('signup_link_digest',None)
                app.logger.info('Signup email skipped: resend cooldown');return jsonify(ok=True)
            c.execute('DELETE FROM signup_tokens WHERE email=? AND verified=0',(email,))
            c.execute('INSERT INTO signup_tokens(digest,email,expires,issued,verified,code_digest,code_attempts) VALUES(?,?,?,?,0,?,0)',(digest,email,t+1800,t,account_mail.signup_code_digest(digest,code)));c.commit()
        session.pop('signup_proof',None)
        session.pop('signup_link_digest',None)
        msg=EmailMessage();msg['From']=settings.MAIL_FROM;msg['To']=email;msg['Subject']='[Blissful English Studio] 회원가입 이메일 인증 안내'
        msg.set_content('안녕하세요, 블리스풀 영어 스튜디오입니다.\n\n회원가입을 신청해 주셔서 감사합니다.\n\n이메일 인증번호: '+code+'\n\n회원가입 화면에 위 6자리 인증번호를 입력하거나 아래 링크를 클릭해 주세요.\n\n'+account_mail.account_email_link('signup',token)+'\n\n인증번호와 링크는 발송 후 30분 동안 유효하며 둘 중 하나만 사용하면 됩니다. 인증번호를 5회 잘못 입력한 경우 새 인증메일을 요청하거나 인증 링크를 이용해 주세요.\n본인이 요청하지 않은 경우 이 메일을 무시해 주세요. 인증번호와 링크를 다른 사람에게 공유하지 마세요.\n\n감사합니다.\nBlissful English Studio')
        if not account_mail.deliver_email(msg):
            with context.db() as c: c.execute('DELETE FROM signup_tokens WHERE digest=?',(digest,))
            return error(f'Unable to send the verification email. Please try again or contact {CUSTOMER_SUPPORT}.',503)
        return jsonify(ok=True)

    @app.post('/api/student/signup-verify')
    def signup_verify():
        if context.throttled('signup-verify'): return error('인증 시도가 너무 많습니다. 5분 후 다시 시도해 주세요.',429)
        x=body(); token=x.get('token'); code=x.get('code'); email=str(x.get('email','')).strip().lower()
        by_code=token is None
        if by_code:
            if not isinstance(code,str) or not re.fullmatch(r'[0-9]{6}',code) or len(email)>200 or not valid_email_syntax(email):
                return error('이메일과 6자리 인증번호를 확인해 주세요.')
        elif not isinstance(token,str) or not 30<=len(token)<=100 or code is not None:
            return error('유효하지 않은 인증 링크입니다.')
        proof=secrets.token_urlsafe(32);t=time.time()
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            if by_code:
                r=c.execute('SELECT * FROM signup_tokens WHERE email=? AND verified=0 AND expires>? ORDER BY issued DESC LIMIT 1',(email,t)).fetchone()
                if not r or not r['code_digest']:
                    c.rollback();return error('인증번호가 만료되었거나 이미 사용되었습니다. 인증메일을 다시 요청해 주세요.')
                if r['code_attempts']>=5:
                    c.rollback();return error('인증번호 입력 횟수를 초과했습니다. 새 인증메일을 요청하거나 인증 링크를 이용해 주세요.',429)
                if not hmac.compare_digest(r['code_digest'],account_mail.signup_code_digest(r['digest'],code)):
                    c.execute('UPDATE signup_tokens SET code_attempts=code_attempts+1 WHERE digest=?',(r['digest'],));c.commit()
                    return error('인증번호가 올바르지 않습니다. 다시 확인해 주세요.')
            else:
                r=c.execute('SELECT * FROM signup_tokens WHERE digest=? AND verified=0 AND expires>?',(account_mail.signup_digest(token),t)).fetchone()
                if not r:
                    # A consumed link may only resume its own existing browser proof.
                    # Never issue a new proof or extend its lifetime for a replay.
                    grant=signup_grant(c)
                    source=session.get('signup_link_digest')
                    if grant and isinstance(source,str) and hmac.compare_digest(source,account_mail.signup_digest(token)):
                        phone_status=member_phone.signup_phone_status(c)
                        c.rollback()
                        return jsonify(email=grant['email'],verified=True,phone_verification=phone_status)
                    c.rollback();return error('인증 링크가 만료되었거나 이미 사용되었습니다. 인증메일을 다시 요청해 주세요.')
            if c.execute('SELECT 1 FROM students WHERE email=? COLLATE NOCASE',(r['email'],)).fetchone():
                c.rollback();return error('이미 회원가입 하셨습니다. 로그인해주세요.',409)
            c.execute('DELETE FROM signup_tokens WHERE digest=?',(r['digest'],))
            c.execute('INSERT INTO signup_tokens(digest,email,expires,issued,verified) VALUES(?,?,?,?,1)',(account_mail.signup_digest(proof),r['email'],t+1800,t));c.commit()
        session['signup_proof']=proof
        if by_code: session.pop('signup_link_digest',None)
        else: session['signup_link_digest']=r['digest']
        with context.db() as c: phone_status=member_phone.signup_phone_status(c)
        return jsonify(email=r['email'],verified=True,phone_verification=phone_status)

    @app.get('/api/student/signup-status')
    def signup_status():
        with context.db() as c:
            r=signup_grant(c)
            return jsonify(verified=bool(r),email=r['email'] if r else '',phone_verification=member_phone.signup_phone_status(c))

    @app.post('/api/student/signup-clear')
    def signup_clear():
        proof=session.pop('signup_proof',None)
        session.pop('signup_link_digest',None)
        if isinstance(proof,str):
            with context.db() as c: c.execute('DELETE FROM signup_tokens WHERE digest=?',(account_mail.signup_digest(proof),))
        return jsonify(ok=True)

    @app.post('/api/student/request-link')
    def request_link():
        if context.throttled('account-mail'): return error('Too many attempts. Try again in five minutes.',429)
        x=body(); email=str(x.get('email','')).strip().lower(); purpose=x.get('purpose')
        if purpose not in ('verify','reset'): return error('Invalid request.')
        if not settings.MAIL_READY: return error(contact_support('현재 이메일 발송을 이용할 수 없습니다.'),503)
        with context.db() as c: r=c.execute('SELECT id,email,verified FROM students WHERE email=?',(email,)).fetchone()
        if r and ((purpose=='verify' and not r['verified']) or (purpose=='reset' and r['verified'])): account_mail.send_token(r['id'],r['email'],purpose)
        return jsonify(ok=True)

    @app.post('/api/student/consume-link')
    def consume_link():
        if context.throttled('account-token'): return error('Too many attempts. Try again in five minutes.',429)
        x=body();token=x.get('token');purpose=x.get('purpose');password=x.get('password')
        if not isinstance(token,str) or not 30<=len(token)<=100 or purpose not in ('verify','reset'): return error('유효하지 않은 링크입니다.')
        if purpose=='reset':
            problem=new_password_error(password)
            if problem: return error(problem)
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE');r=c.execute('SELECT t.*,s.verified,s.username FROM account_tokens t JOIN students s ON s.id=t.student_id AND s.email=t.email WHERE digest=? AND purpose=? AND expires>?',(hashlib.sha256(token.encode()).hexdigest(),purpose,time.time())).fetchone()
            if not r or (purpose=='reset' and not r['verified']): c.rollback();return error('This link has expired or is invalid. Request a new link.')
            if purpose=='reset':
                problem=new_password_error(password,email=r['email'],username=r['username'] or '')
                if problem: c.rollback();return error(problem)
            if purpose=='verify' and r['verified']:
                c.rollback();return error('이미 회원가입 하셨습니다. 로그인해주세요.',409)
            if purpose=='verify': c.execute('UPDATE students SET verified=1 WHERE id=?',(r['student_id'],))
            else: c.execute('UPDATE students SET password_hash=?,session_version=session_version+1 WHERE id=?',(password_hash(password),r['student_id']))
            c.execute('DELETE FROM account_tokens WHERE student_id=? AND purpose=?',(r['student_id'],purpose));c.commit()
        session.clear();return jsonify(ok=True)
