from studio_support import contact_support
from studio_contact_fields import valid_email_syntax, member_contact
import secrets
import sqlite3
import time
from datetime import date

from flask import jsonify, session

import studio_member_names as member_names
import studio_member_phone as member_phone
import studio_request_context as context
import studio_settings as settings
import studio_signup_email as email_verification
import studio_social_links as social_links
from studio_nicknames import set_nickname
from studio_notification_state import NOTIFICATION_KINDS, record_teacher_notice
from studio_request_context import body, error, review_request, set_student
from studio_security import new_password_error, password_hash, validate_english_name


def birth_date_error(birthday):
    """Keep the same required, canonical date for email and social signups."""
    if birthday is None or birthday == '':
        return '생년월일은 필수 입력 항목입니다.'
    try:
        born = date.fromisoformat(birthday)
        if born.isoformat() == birthday and born.year >= 1900 and born <= context.now().date():
            return ''
    except (ValueError, TypeError):
        pass
    return '올바른 생년월일을 입력해 주세요.'


def register_routes(app):
    @app.post('/api/student/register')
    def register():
        if context.throttled('registration'): return error('가입 요청이 너무 많습니다. 5분 후 다시 시도해 주세요.',429)
        def invalid(field,message,status=400):
            # Record only the rejected field, never signup values or credentials.
            app.logger.info('Signup validation rejected field=%s',field)
            return jsonify(error=message,field=field),status
        x=body(); name,email,phone=member_contact(x); password=x.get('password')
        if email.endswith(('@guest.blissful.invalid','@invite.blissful.invalid')) or len(email)>200 or not valid_email_syntax(email):
            return invalid('email','올바른 이메일 주소를 입력해 주세요.')
        if x.get('consent')!='on':
            return invalid('consent','개인정보 처리방침과 이용약관을 확인하고 동의해 주세요.')
        if x.get('policy_version')!=settings.POLICY_VERSION:
            return invalid('policy_version','약관 정보가 최신 버전과 일치하지 않습니다. 최신 약관을 확인하고 다시 동의해 주세요.',409)
        if not name or len(name)>100:
            return invalid('name','이름을 1자 이상 100자 이하로 입력해 주세요.')
        if len(phone)>40:
            return invalid('phone','휴대폰 번호를 확인해 주세요.')
        # A ticket selects the signup path, never an authenticated identity.
        # Check its browser proof and mailbox in the same transaction as the
        # insert or invitation claim. A mismatch rolls back all three writes.
        social = 'social_ticket' in x
        if not social:
            problem=new_password_error(password,email=email,username=str(x.get('nickname') or x.get('english_first_name') or ''))
            if problem: return invalid('password',problem)
        birthday=x.get('birth_date')
        problem=birth_date_error(birthday)
        if problem: return invalid('birth_date',problem)
        # Optional: checkout and trial passes ask for a number when they need one.
        try:
            if phone or settings.SIGNUP_PHONE_VERIFICATION_REQUIRED: phone=member_phone.trial_phone(phone)
        except (ValueError,TypeError): return invalid('phone','한국 휴대폰 번호(010)를 확인해 주세요.')
        nickname=x.get('nickname')
        # Signup pages opened before this field existed still send an English name instead.
        english_first=english_last=None
        legacy=bool(x.get('english_first_name') or x.get('english_last_name'))
        if not legacy and (not isinstance(nickname,str) or not nickname.strip()):
            return invalid('nickname','닉네임을 입력해 주세요.')
        try: english_last=validate_english_name(x.get('english_last_name')) if legacy else None
        except ValueError: return invalid('english_last_name','영문 성(Last name)을 올바르게 입력해 주세요.')
        try: english_first=validate_english_name(x.get('english_first_name')) if legacy else None
        except ValueError: return invalid('english_first_name','영문 이름(First name)을 올바르게 입력해 주세요.')
        ident=secrets.token_hex(16)
        # Not a password hash. The existing reset-by-email flow can set one later.
        hashed=social_links.PASSWORD_UNSET if social else password_hash(password)
        previous_session=dict(session)
        try:
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE')
                if c.execute('SELECT 1 FROM students WHERE email=? COLLATE NOCASE',(email,)).fetchone():
                    c.rollback();return invalid('email','이미 회원가입 하셨습니다. 로그인해주세요.',409)
                grant=email_verification.signup_grant(c)
                if not grant or grant['email']!=email:
                    c.rollback();return invalid('email_verification','이메일 인증이 만료되었거나 일치하지 않습니다. 다시 인증해 주세요.',403)
                if phone and member_phone.registered_member_phone(c,phone):
                    return invalid('phone',member_phone.SIGNUP_PHONE_TAKEN,409)
                try: middle=member_names.choose_student_middle_initial(c,english_first,english_last,x.get('english_middle_initial')) if legacy else None
                except ValueError as e: return invalid('english_middle_initial',str(e),409)
                if settings.SIGNUP_PHONE_VERIFICATION_REQUIRED:
                    verified_phone=member_phone.signup_phone_status(c)
                    if not verified_phone or verified_phone['phone']!=phone:
                        return invalid('code','휴대폰 인증을 완료해 주세요.',403)
                invite=c.execute("SELECT i.student_id FROM student_invitations i JOIN students s ON s.id=i.student_id WHERE i.email=? AND i.activated_at IS NULL AND s.verified=0 AND s.email LIKE '%@invite.blissful.invalid'",(email,)).fetchone() if not review_request() else None
                if invite:
                    ident=invite['student_id']
                    c.execute("UPDATE students SET name=?,email=?,phone=COALESCE(NULLIF(?,''),phone),password_hash=?,created=?,verified=1,policy_version=?,consented_at=?,english_last_name=?,english_first_name=?,english_middle_initial=?,birth_date=? WHERE id=?",(name,email,phone,hashed,context.now().timestamp(),settings.POLICY_VERSION,time.time(),english_last,english_first,middle,birthday,ident))
                    c.execute('UPDATE student_invitations SET activated_at=? WHERE student_id=?',(time.time(),ident))
                    c.execute("UPDATE bookings SET name=?,email=?,phone=COALESCE(NULLIF(?,''),phone) WHERE student_id=?",(name,email,phone,ident))
                    record_teacher_notice(c,'signup:'+ident,'signup',ident,'',time.time())
                else:
                    c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,consented_at,english_last_name,english_first_name,english_middle_initial,birth_date) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)',(ident,name,email,phone,hashed,context.now().timestamp(),1,settings.POLICY_VERSION,time.time(),english_last,english_first,middle,birthday))
                if nickname:
                    try: set_nickname(c,ident,nickname)
                    except ValueError as e:
                        c.rollback();return invalid('nickname',str(e),409)
                if social:
                    social_links.attach(c, ident, email, x['social_ticket'])
                # Transactional payment/issuance and upcoming lesson reminders are on by default for new members.
                # Do not overwrite existing members' saved notification choices.
                c.execute("UPDATE students SET booking_reminder_email=1,payment_notice_email=1,email_notifications=1 WHERE id=?",(ident,))
                c.execute('UPDATE students SET '+','.join(k+'=CASE WHEN '+k+'_email=1 OR '+k+'_push=1 OR '+k+'_web=1 THEN 1 ELSE 0 END' for k in NOTIFICATION_KINDS)+' WHERE id=?',(ident,))
                if settings.SIGNUP_PHONE_VERIFICATION_REQUIRED:
                    member_phone.claim_verified_phone(c,ident,phone,name,email)
                else:
                    c.execute('UPDATE students SET phone_verified=0 WHERE id=?',(ident,))
                c.execute('DELETE FROM signup_tokens WHERE email=?',(email,))
                set_student(ident)
                account=context.student(c)
                if not account:
                    c.rollback()
                    session.clear();session.update(previous_session)
                    return error('회원가입을 확인하지 못했습니다. 입력 내용을 유지한 채 다시 시도해 주세요.',503)
                c.commit()
        except ValueError as e:
            session.clear();session.update(previous_session)
            return error(str(e),409)
        except sqlite3.IntegrityError:
            session.clear();session.update(previous_session)
            return error(contact_support('회원가입을 완료하지 못했습니다. 이미 가입한 계정인지 확인하거나'),409)
        except sqlite3.Error:
            session.clear();session.update(previous_session)
            app.logger.warning('Registration transaction failed.')
            return error('회원가입을 확인하지 못했습니다. 다시 시도해 주세요.',503)
        return jsonify(student=dict(account))
