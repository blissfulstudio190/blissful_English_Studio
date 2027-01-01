"""Verify phone possession and bind the challenge to the intended signup or member session."""
from studio_support import contact_support
import hashlib
import hmac
import math
import re
import sqlite3
import time

from flask import jsonify, session

import studio_request_context as context
import studio_settings as settings
from studio_request_context import body, error, review_request


def trial_phone(value):
    raw=re.sub(r'[\s-]','',str(value))
    if re.fullmatch(r'010[0-9]{8}',raw): return '+82'+raw[1:]
    if re.fullmatch(r'\+8210[0-9]{8}',raw): return raw
    raise ValueError('한국 휴대폰 번호(010)를 확인해 주세요.')


SIGNUP_PHONE_TAKEN = '이미 가입된 휴대폰 번호입니다. 로그인해 주세요.'


def registered_member_phone(c, phone):
    # Include legacy local-format numbers, but not trial guests or pending invitations.
    local='0'+phone[3:]
    return c.execute("""SELECT 1 FROM students
        WHERE verified=1 AND substr(id,1,11)!='trialguest_'
        AND email NOT LIKE '%@invite.blissful.invalid'
        AND REPLACE(REPLACE(phone,'-',''),' ','') IN (?,?)
        LIMIT 1""",(phone,local)).fetchone() is not None


def sms_digest(challenge, phone, code):
    # Keyed hash prevents offline guessing of six-digit codes from the database.
    return hmac.new(settings.SESSION_KEY.encode(), f'guest-sms:{challenge}:{phone}:{code}'.encode(), hashlib.sha256).hexdigest()


def verify_link_code(c, x, phone, purpose, binding):
    ch=session.get('trial_challenge') or {}; code=str(x.get('code','')).strip()
    if not settings.GUEST_TRIAL_ENABLED or review_request(): return '휴대폰 인증 서비스 준비 중입니다.'
    if ch.get('purpose')!=purpose or ch.get('binding')!=binding or ch.get('version')!=settings.POLICY_VERSION or not re.fullmatch(r'[0-9]{6}',code): return '휴대폰 인증번호를 요청해 주세요.'
    row=c.execute('SELECT * FROM trial_sms_challenges WHERE id=? AND phone=?',(ch.get('id'),phone)).fetchone()
    if not row or not row['ready'] or row['expires']<=time.time() or row['tries']>=5: return '인증번호가 만료되었거나 입력 횟수를 초과했습니다.'
    if not hmac.compare_digest(row['digest'],sms_digest(ch['id'],phone,code)):
        c.execute('UPDATE trial_sms_challenges SET tries=tries+1 WHERE id=?',(ch['id'],));c.commit()
        return '인증번호가 올바르지 않습니다.'
    return None


def claim_verified_phone(c, ident, phone, name, email):
    # Never merge two member accounts automatically; only a verified guest owner may be transferred.
    current=c.execute('SELECT phone,phone_verified FROM students WHERE id=?',(ident,)).fetchone()
    if current and current['phone_verified'] and current['phone']!=phone: raise ValueError(contact_support('인증된 번호 변경은'))
    link=c.execute('SELECT student_id FROM trial_guest_phones WHERE phone=?',(phone,)).fetchone()
    if link and link['student_id']!=ident:
        old=link['student_id']
        if not old.startswith('trialguest_') or not c.execute('SELECT 1 FROM students WHERE id=?',(old,)).fetchone(): raise ValueError(contact_support('이미 다른 회원 계정에 연결된 번호입니다.'))
        if c.execute("SELECT 1 FROM pass_orders WHERE student_id=? AND status IN ('processing','review')",(old,)).fetchone(): raise ValueError(contact_support('체험 결제가 처리 중입니다.'))
        c.execute('UPDATE pass_orders SET student_id=? WHERE student_id=?',(ident,old))
        c.execute('UPDATE manual_payment_receipts SET student_id=? WHERE student_id=?',(ident,old))
        c.execute('UPDATE accounting_entries SET student_id=? WHERE student_id=?',(ident,old))
        c.execute('UPDATE bookings SET student_id=?,name=?,email=?,phone=? WHERE student_id=?',(ident,name,email,phone,old))
        c.execute('UPDATE studio_items SET owner=? WHERE owner=?',(ident,old))
        c.execute('UPDATE pass_adjustments SET student_id=? WHERE student_id=?',(ident,old))
        c.execute('DELETE FROM account_tokens WHERE student_id=?',(old,))
        c.execute('DELETE FROM referral_codes WHERE student_id=?',(old,))
        c.execute('DELETE FROM lesson_note_drafts WHERE owner=?',(old,))
        c.execute('DELETE FROM student_calendar_subscriptions WHERE owner=?',(old,))
        c.execute('DELETE FROM students WHERE id=?',(old,))
        c.execute('UPDATE trial_guest_phones SET student_id=? WHERE phone=?',(ident,phone))
    elif not link:
        c.execute('INSERT INTO trial_guest_phones VALUES(?,?)',(phone,ident))
    c.execute('UPDATE students SET phone=?,phone_verified=1 WHERE id=?',(phone,ident))
    c.execute('DELETE FROM trial_sms_challenges WHERE id=?',((session.get('trial_challenge') or {}).get('id'),))


def signup_phone_status(c):
    # The signed anonymous browser session binds the challenge independently of email.
    ch=session.get('trial_challenge') or {}
    if not settings.GUEST_TRIAL_ENABLED or review_request() or session.get('review_scope'):
        return None
    if ch.get('purpose')!='signup' or not ch.get('id') or ch.get('binding')!=ch.get('id') or ch.get('version')!=settings.POLICY_VERSION or ch.get('verified') is not True:
        return None
    row=c.execute('SELECT phone,expires,ready,tries FROM trial_sms_challenges WHERE id=?',(ch['id'],)).fetchone()
    if not row or not row['ready'] or row['expires']<=time.time() or row['tries']>=5:
        return None
    return dict(phone=row['phone'],expires_in=max(0,math.floor(row['expires']-time.time())),version=settings.POLICY_VERSION)


def register_routes(app):
    @app.post('/api/student/signup-phone-verify')
    def signup_phone_verify():
        # Verify without consuming the challenge. Registration rechecks and consumes it
        # in the same transaction that creates the account and claims the verified phone.
        if review_request() or session.get('review_scope'):
            return error('회원가입 화면에서 이용해 주세요.',403)
        if context.throttled('signup_phone_verify'):
            return error('잠시 후 다시 시도해 주세요.',429)
        try:
            x=body(); phone=trial_phone(x.get('phone',''))
            if x.get('consent') is not True or x.get('policy_version')!=settings.POLICY_VERSION:
                return error('최신 개인정보 처리방침과 이용약관에 동의해 주세요.',403)
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE')
                ch=session.get('trial_challenge') or {}
                problem=verify_link_code(c,x,phone,'signup',ch.get('id'))
                if problem:
                    return error(problem,403)
                if registered_member_phone(c,phone):
                    c.execute('DELETE FROM trial_sms_challenges WHERE id=?',(ch['id'],))
                    c.commit()
                    session.pop('trial_challenge',None)
                    return jsonify(error=SIGNUP_PHONE_TAKEN,field='phone'),409
                row=c.execute('SELECT expires FROM trial_sms_challenges WHERE id=?',
                              ((session.get('trial_challenge') or {}).get('id'),)).fetchone()
                session['trial_challenge']={**ch,'verified':True}
                return jsonify(verified=True,expires_in=max(0,math.floor(row['expires']-time.time())))
        except (ValueError,TypeError):
            return error('한국 휴대폰 번호(010)를 확인해 주세요.')

    @app.post('/api/student/phone-verify')
    def member_phone_verify():
        if context.throttled('member_phone_verify'): return error('잠시 후 다시 시도해 주세요.',429)
        try:
            x=body();phone=trial_phone(x.get('phone',''))
            if x.get('consent') is not True: return jsonify(error='약관에 동의해 주세요.',field='consent'),403
            if x.get('policy_version')!=settings.POLICY_VERSION: return jsonify(error='약관 버전이 변경되었습니다. 최신 약관에 다시 동의해 주세요.',field='policy_version'),409
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE'); account=context.active_member(c)
                if not account: return error('회원 로그인 후 이용해 주세요.',403)
                problem=verify_link_code(c,x,phone,'member',account['id'])
                if problem: return error(problem,403)
                claim_verified_phone(c,account['id'],phone,account['name'],account['email']); c.commit()
            session.pop('trial_challenge',None)
            with context.db() as c: return jsonify(student=dict(context.student(c)))
        except (ValueError,sqlite3.IntegrityError) as e: return error(str(e) if isinstance(e,ValueError) else contact_support('번호 연결을 완료하지 못했습니다.'),409)
