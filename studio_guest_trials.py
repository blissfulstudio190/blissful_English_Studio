from studio_support import contact_support
import hmac
from studio_contact_fields import valid_email_syntax
import math
import re
import secrets
import time

from flask import jsonify, session

import studio_member_phone as member_phone
import studio_paid_services as paid
import studio_request_context as context
import studio_settings as settings
import studio_sms_delivery as sms_delivery
from studio_request_context import auth, body, error, review_request, set_student
from studio_security import password_hash


def guest_trial_application_error(email,focus):
    if len(email)>200 or email.endswith('.invalid') or not valid_email_syntax(email): return '올바른 이메일 주소를 입력해 주세요.'
    if len(focus)>80: return '원하는 수업 내용을 80자 이내로 입력해 주세요.'
    return None


def register_routes(app):
    @app.post('/api/guest-trial/send')
    def guest_trial_send():
        if not settings.GUEST_TRIAL_ENABLED or review_request() or session.get('review_scope'): return error('휴대폰 인증 서비스 준비 중입니다.',503)
        if context.throttled('guest_sms'): return error('잠시 후 다시 시도해 주세요.',429)
        try:
            x=body(); phone=member_phone.trial_phone(x.get('phone','')); purpose=x.get('purpose','guest'); challenge=secrets.token_hex(24)
            # Signup proofs are browser-bound and do not authenticate or change the current account.
            if auth() and purpose!='signup': return error('먼저 로그아웃해 주세요.',403)
            with context.db() as c:
                account=context.student(c)
                if purpose=='signup':
                    if x.get('consent') is not True: return jsonify(error='개인정보 처리방침과 이용약관에 동의해 주세요.',field='consent'),403
                    if x.get('policy_version')!=settings.POLICY_VERSION: return jsonify(error='약관 버전이 변경되었습니다. 최신 약관에 다시 동의해 주세요.',field='policy_version'),409
                    if member_phone.registered_member_phone(c,phone):
                        return jsonify(error=member_phone.SIGNUP_PHONE_TAKEN,field='phone'),409
                if purpose=='guest' and session.get('student_id'): return error('먼저 로그아웃해 주세요.',403)
                if purpose=='member' and (not account or account['guest_trial']): return error('회원 로그인 후 이용해 주세요.',403)
                if purpose not in ('guest','signup','member'): return error('Invalid request.')
                binding=account['id'] if purpose=='member' else (challenge if purpose=='signup' else '')
            if x.get('consent') is not True: return jsonify(error='개인정보 처리방침과 이용약관에 동의해 주세요.',field='consent'),403
            if x.get('policy_version')!=settings.POLICY_VERSION: return jsonify(error='약관 버전이 변경되었습니다. 최신 약관에 다시 동의해 주세요.',field='policy_version'),409
            t=time.time(); code=f'{secrets.randbelow(1000000):06d}'
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE')
                c.execute('DELETE FROM trial_sms_attempts WHERE issued<?',(t-86400,))
                c.execute('DELETE FROM trial_sms_challenges WHERE expires<=?',(t,))
                attempts=c.execute('SELECT issued FROM trial_sms_attempts WHERE phone=? AND issued>? ORDER BY issued DESC',(phone,t-3600)).fetchall()
                retry_at=max(attempts[0]['issued']+60 if attempts else t, attempts[settings.SMS_HOURLY_LIMIT-1]['issued']+3600 if len(attempts)>=settings.SMS_HOURLY_LIMIT else t)
                if retry_at>t:
                    return jsonify(error='시간당 최대 10회 발송 가능합니다.' if len(attempts)>=settings.SMS_HOURLY_LIMIT else '인증번호 재발송 대기 중입니다.',retry_after=math.ceil(retry_at-t)),429
                next_retry_at=max(t+60, attempts[settings.SMS_HOURLY_LIMIT-2]['issued']+3600 if len(attempts)>=settings.SMS_HOURLY_LIMIT-1 else t)
                if c.execute('SELECT COUNT(*) FROM trial_sms_attempts').fetchone()[0]>=settings.SMS_DAILY_LIMIT: return error(contact_support('오늘의 인증 문자 발송 한도에 도달했습니다.'),429)
                day=context.now().date().isoformat()
                if not paid.allowed(c,'sms',day,paid.SMS_MESSAGE): return error(contact_support('이번 달 인증 문자 발송 한도에 도달했습니다.'),429)
                paid.charge(c,'sms',day,paid.SMS_MESSAGE)
                c.execute('INSERT INTO trial_sms_attempts VALUES(?,?)',(phone,t))
                c.execute('DELETE FROM trial_sms_challenges WHERE phone=?',(phone,))
                c.execute('INSERT INTO trial_sms_challenges(id,phone,digest,expires) VALUES(?,?,?,?)',(challenge,phone,member_phone.sms_digest(challenge,phone,code),t+300));c.commit()
            session.pop('trial_challenge',None)
            if not sms_delivery.send_solapi_sms(phone,code):
                with context.db() as c: c.execute('DELETE FROM trial_sms_challenges WHERE id=?',(challenge,))
                return jsonify(error='인증번호를 발송하지 못했습니다. 잠시 후 다시 시도해 주세요.',retry_after=max(0,math.ceil(next_retry_at-time.time())),challenge_invalidated=True),502
            with context.db() as c:
                c.execute('UPDATE trial_sms_challenges SET ready=1 WHERE id=?',(challenge,))
            session['trial_challenge']={'id':challenge,'version':settings.POLICY_VERSION,'purpose':purpose,'binding':binding}
            return jsonify(ok=True,expires_in=max(0,math.floor(t+300-time.time())),retry_after=max(0,math.ceil(next_retry_at-time.time())))
        except ValueError as e: return error(str(e))
        except Exception: return error('인증번호를 발송하지 못했습니다. 잠시 후 다시 시도해 주세요.',502)

    @app.post('/api/guest-trial/start')
    def guest_trial_start():
        if not settings.GUEST_TRIAL_NO_SMS_ENABLED or not context.is_live_member_environment():
            return error('현재 비회원 체험 신청을 이용할 수 없습니다.',503)
        if session.get('student_id') or auth(): return error('먼저 로그아웃해 주세요.',403)
        if context.throttled('guest_trial_start'): return error('잠시 후 다시 시도해 주세요.',429)
        x=body(); name=str(x.get('name','')).strip(); email=str(x.get('email','')).strip().lower(); focus=str(x.get('focus','')).strip()
        if not 1<=len(name)<=100: return error('이름을 입력해 주세요.')
        problem=guest_trial_application_error(email,focus)
        if problem: return error(problem)
        if x.get('consent') is not True or x.get('policy_version')!=settings.POLICY_VERSION: return error('최신 개인정보 처리방침과 이용약관에 동의해 주세요.',403)
        try: phone=member_phone.trial_phone(x.get('phone',''))
        except ValueError as e: return error(str(e))
        ident='trialguest_'+secrets.token_hex(16)
        # A new isolated session, not proof of ownership of the submitted phone or email.
        # Never look up, link or authenticate an existing account from unverified input.
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,consented_at,phone_verified,guest_contact_email,guest_focus) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)',
                      (ident,name,ident+'@guest.blissful.invalid',phone,password_hash(secrets.token_urlsafe(32)),time.time(),1,settings.POLICY_VERSION,time.time(),0,email,focus))
            c.commit()
        set_student(ident)
        with context.db() as c: return jsonify(student=dict(context.student(c)))

    @app.post('/api/guest-trial/verify')
    def guest_trial_verify():
        if not settings.GUEST_TRIAL_ENABLED or review_request(): return error('휴대폰 인증 서비스 준비 중입니다.',503)
        if session.get('student_id') or auth(): return error('먼저 로그아웃해 주세요.',403)
        if context.throttled('guest_verify'): return error('잠시 후 다시 시도해 주세요.',429)
        try:
            x=body(); ch=session.get('trial_challenge') or {}; phone=member_phone.trial_phone(x.get('phone','')); code=str(x.get('code','')).strip(); name=str(x.get('name','')).strip()
            if not ch.get('id') or ch.get('version')!=settings.POLICY_VERSION or ch.get('purpose','guest')!='guest': return error('인증번호를 다시 요청해 주세요.',403)
            if not re.fullmatch(r'[0-9]{6}',code) or not 1<=len(name)<=100 or x.get('consent') is not True or x.get('policy_version')!=settings.POLICY_VERSION: return error('이름, 6자리 인증번호, 동의 여부를 확인해 주세요.')
            application=x.get('application') is True
            email=str(x.get('email','')).strip().lower(); focus=str(x.get('focus','')).strip()
            if application:
                if not settings.PUBLIC or settings.STAGING or settings.REVIEW_MODE or session.get('review_scope'): return error('현재 비회원 체험 신청을 이용할 수 없습니다.',503)
                problem=guest_trial_application_error(email,focus)
                if problem: return error(problem)
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE')
                row=c.execute('SELECT * FROM trial_sms_challenges WHERE id=? AND phone=?',(ch['id'],phone)).fetchone()
                if not row or not row['ready'] or row['expires']<=time.time() or row['tries']>=5: return error('인증번호가 만료되었거나 입력 횟수를 초과했습니다. 다시 요청해 주세요.',403)
                if not hmac.compare_digest(row['digest'],member_phone.sms_digest(ch['id'],phone,code)):
                    c.execute('UPDATE trial_sms_challenges SET tries=tries+1 WHERE id=?',(ch['id'],));c.commit()
                    return error('인증번호가 올바르지 않습니다. 남은 입력 기회: '+str(4-row['tries'])+'회',403)
                # Consume atomically with the guest identity creation, preventing replay.
                c.execute('DELETE FROM trial_sms_challenges WHERE id=?',(ch['id'],))
                existing=c.execute('SELECT student_id FROM trial_guest_phones WHERE phone=?',(phone,)).fetchone()
                if existing:
                    ident=existing['student_id']
                    if not ident.startswith('trialguest_') or not c.execute('SELECT 1 FROM students WHERE id=?',(ident,)).fetchone():
                        c.commit();return error('이미 회원 계정에 연결된 번호입니다. 회원 로그인 후 이용해 주세요.',409)
                    c.execute('UPDATE students SET policy_version=?,consented_at=?,phone_verified=1 WHERE id=?',(settings.POLICY_VERSION,time.time(),ident))
                else:
                    if not application:
                        c.commit();return error('문자 인증으로 연결된 기존 체험 기록이 없습니다. 새 체험 신청 또는 고객센터를 이용해 주세요.',404)
                    ident='trialguest_'+secrets.token_hex(16)
                    # Internal owner record, not a registered member. No usable email or password.
                    c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,consented_at) VALUES(?,?,?,?,?,?,?,?,?)',(ident,name,ident+'@guest.blissful.invalid',phone,password_hash(secrets.token_urlsafe(32)),time.time(),1,settings.POLICY_VERSION,time.time()))
                    c.execute('INSERT INTO trial_guest_phones VALUES(?,?)',(phone,ident))
                    c.execute('UPDATE students SET phone_verified=1 WHERE id=?',(ident,))
                if application:
                    c.execute('UPDATE students SET guest_contact_email=?,guest_focus=? WHERE id=?',(email,focus,ident))
                version=c.execute('SELECT session_version FROM students WHERE id=?',(ident,)).fetchone()['session_version'];c.commit()
            set_student(ident,version)
            with context.db() as c: return jsonify(student=dict(context.student(c)))
        except ValueError as e: return error(str(e))
        except Exception: return error('인증을 완료하지 못했습니다. 다시 시도해 주세요.',502)
