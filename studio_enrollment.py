"""Manage teacher-created student records, invitations, and enrollment history."""
from studio_contact_fields import valid_email_syntax
import hashlib
import hmac
import secrets
import sqlite3
import time
from datetime import date
from email.message import EmailMessage
from urllib.parse import urlsplit

from flask import jsonify, session

from studio_http import private_json
from studio_ai_budget import openai_limit_changes
import studio_account_mail as account_mail
import studio_member_merge as member_merge
import studio_member_phone as member_phone
import studio_pass_orders as pass_orders
import studio_request_context as context
import studio_settings as settings
from studio_items import studio_read, studio_save, studio_text
from studio_request_context import auth, body, error, review_request, teacher_required
from studio_security import password_hash


def register_routes(app):
    @app.post('/api/admin/private-student')
    def admin_private_student():
        """Teacher-only placeholder; verified signup claims the same student ID."""
        if not auth(): return error('Admin access required.',403)
        if review_request() or settings.STAGING or settings.REVIEW_MODE: return error('Private profiles require the live admin workspace.',403)
        action='create'
        try:
            x=body(); action=x.get('action','create')
            email=studio_text(x,'email',200,required=False).lower()
            if email and (not valid_email_syntax(email) or email.endswith('.invalid')):
                return error('올바른 이메일 주소를 입력해 주세요.')
            if email and x.get('confirmed') is not True:
                return error('학생 본인의 이메일인지 확인해 주세요.')
            if action not in ('create','link','merge'): return error('Invalid action.')
            if action=='merge' and (not email or x.get('confirmed') is not True): return error('병합할 회원 이메일을 확인해 주세요.')
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE')
                if action=='create':
                    name=studio_text(x,'name',100)
                    phone=studio_text(x,'phone',40,required=False)
                    if phone: phone=member_phone.trial_phone(phone)
                    ident=secrets.token_hex(16)
                else:
                    ident=studio_text(x,'student_id',100)
                    row=c.execute("SELECT i.student_id FROM student_invitations i JOIN students s ON s.id=i.student_id WHERE i.student_id=? AND i.activated_at IS NULL AND i.delivery_state='private' AND s.verified=0 AND s.email LIKE '%@invite.blissful.invalid'",(ident,)).fetchone()
                    if not row: return error('가입 전 비공개 프로필만 연결할 수 있습니다.',409)
                placeholder=ident+'@invite.blissful.invalid'
                if email:
                    member=c.execute('SELECT * FROM students WHERE email=? COLLATE NOCASE',(email,)).fetchone()
                    if member:
                        if action=='create' or not member['verified'] or member['id'].startswith('trialguest_') or member['id']=='toss_review_student_v1':
                            return error('인증된 기존 회원 계정만 연결할 수 있습니다.',409)
                        if action=='link':
                            return jsonify(ok=True,merge_required=True,target={'id':member['id'],'name':member['name'],'email':member['email'],'phone':member['phone'] or ''})
                        if x.get('target_id')!=member['id'] or x.get('merge_confirmed') is not True:
                            return error('병합할 회원을 다시 확인해 주세요.',409)
                        source=c.execute('SELECT * FROM students WHERE id=?',(ident,)).fetchone()
                        member_merge.merge_private_student_records(c,source,member)
                        c.commit()
                        return jsonify(ok=True,merged=True,student_id=member['id'])
                    if action=='merge': return error('기존 회원 정보가 변경되었습니다. 다시 확인해 주세요.',409)
                    if c.execute('SELECT 1 FROM student_invitations WHERE email=? COLLATE NOCASE AND student_id<>?',(email,ident)).fetchone():
                        return error('다른 학생 프로필에 연결된 이메일입니다.',409)
                if action=='create':
                    t=time.time()
                    c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified) VALUES(?,?,?,?,?,?,0)',(ident,name,placeholder,phone,password_hash(secrets.token_urlsafe(48)),t))
                    c.execute("INSERT INTO student_invitations(student_id,email,created,delivery_state) VALUES(?,?,?,'private')",(ident,email or placeholder,t))
                else:
                    c.execute('UPDATE student_invitations SET email=? WHERE student_id=?',(email or placeholder,ident))
                c.commit()
            return jsonify(ok=True,student_id=ident)
        except ValueError as exc:
            return error(str(exc) if action=='merge' else '학생 이름, 이메일 또는 휴대폰 번호를 확인해 주세요.',409 if action=='merge' else 400)
        except TypeError: return error('학생 이름, 이메일 또는 휴대폰 번호를 확인해 주세요.')
        except sqlite3.IntegrityError: return error('중복되거나 충돌하는 기록이 있어 연결하지 않았습니다. 기존 기록은 유지됩니다.',409)

    @app.post('/api/admin/account-invitation')
    def admin_account_invitation():
        if not auth() or session.get('student_id'): return error('Admin access required.',403)
        if review_request() or settings.STAGING or settings.REVIEW_MODE or not settings.MAIL_READY: return error('Invitation email requires a public website and configured email delivery.',503)
        if context.throttled('account-invite'): return error('Too many invitations. Please try again later.',429)
        try:
            x=body(); email=studio_text(x,'email',200).lower()
            if x.get('confirmed') is not True or not valid_email_syntax(email) or email.endswith('.invalid'):
                return error('Confirm a valid recipient email.')
            name=studio_text(x,'name',100,False)
            if any(ch in name for ch in ('\r','\n')): return error('Enter a valid name.')
            origin=urlsplit(settings.BASE_URL)
            if origin.scheme!='https' or not origin.netloc or origin.username or origin.password or origin.path or origin.query or origin.fragment: return error('Configure the public website URL.',503)
            link=origin.scheme+'://'+origin.netloc+'/?page=signup'
            recipient_hash=hmac.new(settings.SESSION_KEY.encode(),email.encode(),hashlib.sha256).hexdigest()
            t=time.time()
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE')
                if c.execute('SELECT 1 FROM students WHERE email=?',(email,)).fetchone(): return error('This email already has an account.',409)
                c.execute('DELETE FROM account_invite_attempts WHERE created<?',(t-86400,))
                if c.execute('SELECT 1 FROM account_invite_attempts WHERE recipient_hash=? AND created>?',(recipient_hash,t-3600)).fetchone(): return error('An invitation was recently attempted. Try again in one hour.',429)
                if c.execute('SELECT COUNT(*) FROM account_invite_attempts').fetchone()[0]>=30: return error('Daily invitation limit reached.',429)
                invite=c.execute("SELECT student_id,activated_at FROM student_invitations WHERE email=?",(email,)).fetchone()
                if invite and invite['activated_at'] is not None: return error('This email already has an account.',409)
                if invite:
                    ident=invite['student_id']
                    c.execute("UPDATE student_invitations SET delivery_state='sending' WHERE student_id=?",(ident,))
                else:
                    ident=secrets.token_hex(16)
                    # The real invitation email is stored only in the teacher-only invitation table.
                    # No password is issued; the placeholder cannot authenticate.
                    c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified) VALUES(?,?,?,?,?,?,0)',(ident,name or 'Invited student',ident+'@invite.blissful.invalid','',password_hash(secrets.token_urlsafe(48)),t))
                    c.execute("INSERT INTO student_invitations(student_id,email,created,delivery_state) VALUES(?,?,?,'sending')",(ident,email,t))
                c.execute('INSERT INTO account_invite_attempts VALUES(?,?)',(recipient_hash,t));c.commit()
            msg=EmailMessage();msg['From']=settings.MAIL_FROM;msg['To']=email;msg['Subject']='[Blissful English Studio] 회원가입 초대'
            greeting=(name+'님, 안녕하세요!') if name else '안녕하세요!'
            msg.set_content(greeting+'\n\n블리스풀 영어 스튜디오에 초대합니다.\n아래 링크에서 직접 이메일 인증을 완료하고 회원가입해 주세요.\n\n'+link+'\n\n가입을 원하지 않으시면 이 메일을 무시하셔도 됩니다.\n감사합니다.\nBlissful English Studio')
            delivered=account_mail.deliver_email(msg)
            with context.db() as c:
                c.execute("UPDATE student_invitations SET delivery_state=?,sent_at=CASE WHEN ? THEN ? ELSE sent_at END WHERE student_id=?",('sent' if delivered else 'unconfirmed',int(bool(delivered)),time.time(),ident))
            if not delivered: return error('Email delivery could not be confirmed. Check the mail service before retrying.',502)
            return jsonify(ok=True,student_id=ident)
        except (ValueError,TypeError): return error('Check the recipient name and email.')

    @app.post('/api/admin/student-enrollment-status')
    def admin_student_enrollment_status():
        """Reversible teacher-side enrollment classification, not account deletion."""
        if not auth(): return error('Admin access required.',403)
        x=body()
        ident=x.get('student_id'); status=x.get('enrollment_status')
        if not isinstance(ident,str) or not ident or not isinstance(status,str) or status not in ('active','inactive','withdrawn'):
            return error('Invalid student or enrollment status.')
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute('SELECT enrollment_status FROM students WHERE id=?',(ident,)).fetchone()
            if not row: return error('Student not found.',404)
            old=row['enrollment_status'] or 'active'
            if 'expected_status' in x and x['expected_status']!=old: return error('Student status changed. Refresh first.',409)
            if old!=status:
                c.execute('UPDATE students SET enrollment_status=? WHERE id=?',(status,ident))
                studio_save(c,'teacher_enrollment_history',ident,dict(previous=old,current=status))
            c.commit()
        return jsonify(ok=True,enrollment_status=status,previous_status=old)

    @app.get('/api/admin/activity-log')
    def admin_activity_log():
        if not auth() or review_request() or session.get('review_scope'): return error('Admin access required.',403)
        with context.db() as c:
            names=pass_orders.admin_student_display_names(c)
            rows=[dict(created=r['created'],student=names.get(r['student_id'],'Former student'),action='Booking · '+r['action'],detail=(r['new_date'] or r['old_date'] or '')+' '+(r['new_start'] or r['old_start'] or '')) for r in c.execute("SELECT * FROM booking_events WHERE actor='admin' ORDER BY created DESC LIMIT 100")]
            rows += [dict(created=r['created'],student=names.get(r['owner'],'Former student'),action='Enrollment status',detail=r['previous']+' → '+r['current']) for r in studio_read(c,'teacher_enrollment_history',limit=100)]
            rows += [dict(created=r['updated'],student=names.get(r['owner'],'Former student'),action='Lesson note draft',detail='Saved revision') for r in c.execute("SELECT owner,updated FROM lesson_note_drafts ORDER BY updated DESC LIMIT 100")]
            rows += [dict(created=created,student='OpenAI',action='AI limit',detail=f'${old/100:,.2f} → ${new/100:,.2f}') for old,new,created in openai_limit_changes(c)]
            return private_json(items=sorted(rows,key=lambda r:r['created'],reverse=True)[:100])

    @app.post('/api/admin/student-birth-date')
    @teacher_required('Admin access required.')
    def admin_student_birth_date():
        try:
            x=body(); ident=x.get('student_id'); value=x.get('birth_date')
            if not isinstance(ident,str) or not isinstance(value,str): raise ValueError('Invalid student or date.')
            if value:
                d=date.fromisoformat(value)
                if d.isoformat()!=value or d>context.now().date() or d.year<1900: raise ValueError('Enter a valid birth date.')
            with context.db() as c:
                r=c.execute('UPDATE students SET birth_date=? WHERE id=?',(value or None,ident))
                if not r.rowcount: return error('Student not found.',404)
            return jsonify(ok=True)
        except (ValueError,TypeError): return error('Enter a valid birth date.')
