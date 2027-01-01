from studio_support import CUSTOMER_SUPPORT, contact_support
from studio_profile_photo import normalize_profile_photo
from studio_contact_fields import valid_email_syntax, member_contact
import secrets
import sqlite3
import time

from flask import jsonify, request, session

import studio_account_mail as account_mail
import studio_member_phone as member_phone
import studio_order_policy as order_policy
import studio_request_context as context
import studio_settings as settings
from studio_items import studio_read
from studio_request_context import auth, body, error, review_request
from studio_security import password_matches
from studio_speech_cache import SpeechCache


WITHDRAW_REASONS={'schedule','price','goals','lesson','personal','other','prefer_not'}
WITHDRAW_RETENTION_SECONDS=365*86400


def prune_withdrawn(c):
    c.execute('DELETE FROM withdrawn_students WHERE withdrawn_at<?',(time.time()-WITHDRAW_RETENTION_SECONDS,))
    # Never expose names from rows predating explicit consent.
    c.execute("UPDATE withdrawn_students SET name='Former student', name_consent_at=NULL WHERE name_consent_at IS NULL AND name!='Former student'")
    c.execute("UPDATE withdrawn_students SET detail='' WHERE detail!=''")


def register_routes(app):
    @app.post('/api/student/profile')
    def update_profile():
        x=body(); name,email,phone=member_contact(x)
        if not name or len(name)>100 or len(email)>200 or not valid_email_syntax(email) or len(phone)>40: return error('Check your contact details.')
        try:
            with context.db() as c:
                account=context.student(c)
                if not account: return error('Please sign in.',401)
                c.execute('BEGIN IMMEDIATE')
                if not context.student(c): return error('Please sign in.',401)
                r=c.execute('SELECT * FROM students WHERE id=?',(account['id'],)).fetchone()
                if r['phone_verified']:
                    try: phone=member_phone.trial_phone(phone)
                    except ValueError as e: return error(str(e))
                    if phone!=r['phone']: return error(contact_support('인증된 번호 변경은'),403)
                if email!=r['email']:
                    if context.throttled('profile-email'): c.rollback();return error('Too many attempts. Try again in five minutes.',429)
                    if not password_matches(x.get('password'),r['password_hash']): c.rollback();return error('Enter your current password to change your email.',403)
                changed=email!=r['email'] and settings.MAIL_READY
                c.execute('UPDATE students SET name=?,email=?,phone=?,verified=CASE WHEN ? THEN 0 ELSE verified END,session_version=session_version+? WHERE id=?',(name,email,phone,int(changed),int(changed),r['id']))
                if changed: c.execute('DELETE FROM account_tokens WHERE student_id=?',(r['id'],))
                c.commit()
                if changed:
                    session.clear();sent=account_mail.send_token(r['id'],email,'verify');return jsonify(verificationRequired=True,delivery=sent)
                return jsonify(student=dict(context.student(c)))
        except sqlite3.IntegrityError: return error('That email is unavailable.',409)

    @app.get('/api/admin/withdrawn-students')
    def admin_withdrawn_students():
        if not auth() or session.get('student_id') or review_request(): return error('Admin access required.',403)
        try: page=max(1,min(100000,int(request.args.get('page','1'))))
        except (ValueError,TypeError): return error('Invalid page.')
        with context.db() as c:
            prune_withdrawn(c)
            total=c.execute('SELECT COUNT(*) FROM withdrawn_students').fetchone()[0]
            page=min(page,max(1,(total+19)//20))
            rows=[dict(r) for r in c.execute('SELECT id,CASE WHEN name_consent_at IS NOT NULL THEN name ELSE NULL END AS name,withdrawn_at,reason FROM withdrawn_students ORDER BY withdrawn_at DESC,id DESC LIMIT 20 OFFSET ?',(20*(page-1),))]
        response=jsonify(items=rows,total=total,page=page,pages=max(1,(total+19)//20))
        response.headers['Cache-Control']='no-store, private'
        return response

    @app.post('/api/admin/withdrawn-students/anonymize')
    @context.teacher_required('Admin access required.')
    def anonymize_withdrawn_student():
        ident=body().get('id')
        if not isinstance(ident,str) or not ident or len(ident)>64:
            return error('Invalid withdrawal record.')
        with context.db() as c:
            prune_withdrawn(c)
            c.execute("UPDATE withdrawn_students SET name='Former student', name_consent_at=NULL WHERE id=?",(ident,))
        return jsonify(ok=True)

    @app.post('/api/student/withdraw')
    def student_withdraw():
        if context.throttled('account-withdraw'): return error('Too many attempts. Try again in five minutes.',429)
        x=body()
        if x.get('confirm') is not True: return error('Confirm that you wish to permanently close your account.')
        # Only an explicit boolean from the separate optional consent permits retaining the name.
        retain_name=x.get('retain_name_v1') is True
        reason=x.get('withdraw_reason') or 'prefer_not'; detail=x.get('withdraw_detail','')
        if not isinstance(reason,str) or reason not in WITHDRAW_REASONS or not isinstance(detail,str) or len(detail)>500:
            return error('탈퇴 사유를 확인해 주세요. (최대 500자)')
        detail=detail.strip() if reason!='prefer_not' else ''
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            account=context.student(c)
            if not account: return error('Please sign in.',401)
            ident=account['id']
            r=c.execute('SELECT password_hash FROM students WHERE id=?',(ident,)).fetchone()
            if not password_matches(x.get('password'),r['password_hash']): return error('Incorrect current password.',403)
            context.expire(c)
            # Only discard unpaid demo credits in the isolated staging database.
            # These updates roll back if any real payment/booking guard below fails.
            if settings.STAGING and settings.DEMO:
                c.execute("UPDATE bookings SET status='cancelled' WHERE student_id=? AND status='demo' AND COALESCE(paymentKey,'')='' AND (date || 'T' || end)>? AND (pass_order IS NULL OR pass_order IN (SELECT id FROM pass_orders WHERE student_id=? AND status='demo' AND COALESCE(paymentKey,'')=''))",(ident,context.now().strftime('%Y-%m-%dT%H:%M'),ident))
                c.execute("UPDATE pass_orders SET remaining=0 WHERE student_id=? AND status='demo' AND COALESCE(paymentKey,'')=''",(ident,))
            if order_policy.has_pending_payment(c, ident):
                return error(f'A payment is pending or under review. Contact {CUSTOMER_SUPPORT} before closing your account.',409)
            if order_policy.has_pending_booking(c, ident):
                return error(f'A reservation is awaiting payment review. Contact {CUSTOMER_SUPPORT} first.',409)
            if c.execute("SELECT 1 FROM bookings WHERE student_id=? AND status IN ('paid','demo') AND (date || 'T' || end)>?",(ident,context.now().strftime('%Y-%m-%dT%H:%M'))).fetchone():
                return error(f'You have upcoming or ongoing lessons. Please contact {CUSTOMER_SUPPORT} to settle your reservations first.',409)
            if c.execute("SELECT 1 FROM pass_orders WHERE student_id=? AND remaining>0 AND status IN ('paid','demo') AND (expires_at IS NULL OR expires_at>=?)",(ident,time.time())).fetchone():
                return error(f'You have unused passes. Please contact {CUSTOMER_SUPPORT} to settle them before closing your account.',409)
            if c.execute("SELECT 1 FROM bank_cash_receipts b JOIN pass_orders p ON p.id=b.order_id WHERE p.student_id=? AND b.status IN ('queued','submitting','uncertain')",(ident,)).fetchone():
                return error(contact_support('현금영수증 발급을 확인한 후 탈퇴할 수 있습니다.'),409)
            # Log only the disclosed minimal exit feedback, after all withdrawal guards succeed.
            # The entry and account deletion are committed atomically.
            prune_withdrawn(c)
            withdrawn_at=time.time()
            c.execute('INSERT INTO withdrawn_students(id,name,withdrawn_at,reason,detail,name_consent_at) VALUES(?,?,?,?,?,?)',
                      (secrets.token_hex(16),account['name'] if retain_name else 'Former student',
                       withdrawn_at,reason,'',withdrawn_at if retain_name else None))
            # Keep minimal pseudonymous transaction records for accounting/reconciliation.
            # Delete account credentials, contact details and personal workspace content.
            c.execute("UPDATE bookings SET name='Former student',email='',phone='',focus='',reason='' WHERE student_id=?",(ident,))
            c.execute("UPDATE manual_payment_receipts SET buyer='Former student' WHERE student_id=?",(ident,))
            c.execute('DELETE FROM account_tokens WHERE student_id=?',(ident,))
            c.execute('DELETE FROM student_remember_sessions WHERE student_id=?',(ident,))
            c.execute('DELETE FROM student_social_accounts WHERE student_id=?',(ident,))
            c.execute('DELETE FROM app_devices WHERE student_id=?',(ident,))
            c.execute('DELETE FROM student_social_flows WHERE email=? COLLATE NOCASE',(account['email'],))
            c.execute('DELETE FROM signup_tokens WHERE email=?',(account['email'],))
            c.execute('DELETE FROM board_comments WHERE student_id=?',(ident,))
            c.execute('DELETE FROM board_scrap_events WHERE student_id=?',(ident,))
            c.execute('DELETE FROM studio_items WHERE owner=?',(ident,))
            c.execute('CREATE TABLE IF NOT EXISTS speech_daily(owner TEXT, day TEXT, uses INTEGER NOT NULL, PRIMARY KEY(owner,day))')
            c.execute('DELETE FROM speech_daily WHERE owner=?',(ident,))
            if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='speaking_ai_daily'").fetchone():
                c.execute('DELETE FROM speaking_ai_daily WHERE owner=?',(ident,))
            if c.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='speaking_exam_checks'").fetchone():
                c.execute('DELETE FROM speaking_exam_checks WHERE owner=?',(ident,))
            c.execute('DELETE FROM learning_garden WHERE owner=?',(ident,))
            c.execute('DELETE FROM learning_garden_cycles WHERE owner=?',(ident,))
            c.execute('DELETE FROM garden_seed_choices WHERE owner=?',(ident,))
            c.execute('DELETE FROM garden_layouts WHERE owner=?',(ident,))
            c.execute('DELETE FROM garden_looks WHERE owner=?',(ident,))
            c.execute('DELETE FROM garden_lines WHERE owner=?',(ident,))
            for item in studio_read(c,'referral'):
                if item.get('referrer')==ident: c.execute('DELETE FROM studio_items WHERE id=?',(item['id'],))
            c.execute("UPDATE pass_adjustments SET reason='Account closed' WHERE student_id=?",(ident,))
            c.execute('DELETE FROM referral_codes WHERE student_id=?',(ident,))
            c.execute('DELETE FROM push_subscriptions WHERE student_id=?',(ident,))
            c.execute('DELETE FROM lesson_note_drafts WHERE owner=?',(ident,))
            c.execute('DELETE FROM student_calendar_subscriptions WHERE owner=?',(ident,))
            c.execute('DELETE FROM site_notification_dismissals WHERE owner=?',(ident,))
            c.execute('UPDATE pro_codes SET revoked=? WHERE owner=? AND revoked IS NULL',(withdrawn_at,ident))
            c.execute('DELETE FROM students WHERE id=?',(ident,))
            c.commit()
        try: SpeechCache(settings.DB,settings.SESSION_KEY or app.secret_key).delete_owner(ident)
        except OSError: app.logger.warning('Speech cache deletion unavailable.')
        session.clear()
        return jsonify(ok=True,loggedOut=True)

    @app.post('/api/student/avatar')
    def update_avatar():
        photo=body().get('avatar')
        with context.db() as c:
            account=context.student(c)
            if not account: return error('Please sign in.',401)
            if photo is not None:
                try:
                    photo=normalize_profile_photo(photo)
                except Exception: return error('Invalid profile photo.')
            c.execute('UPDATE students SET avatar=? WHERE id=?',(photo,account['id']))
            return jsonify(student=dict(context.student(c)))
