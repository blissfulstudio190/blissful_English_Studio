import json
import secrets
import time
from datetime import timedelta

from flask import jsonify

import studio_booking_slots as booking_slots
import studio_checkout_policy as checkout_policy
from studio_order_policy import TRIAL_PASS
import studio_request_context as context
import studio_settings as settings
from studio_passes import debit_pass, lesson_end
from studio_request_context import body, error, parse_date, review_request, teacher_required
from studio_schedule import hm, lesson_location, mins


def book():
    try:
        x=body(); d=parse_date(x.get('date','')); n=int(x.get('duration',0)); s=x.get('start',''); t=mins(s); focus=str(x.get('focus','')).strip()
        mode=booking_slots.checked_lesson_mode(x.get('lesson_mode','in_person'))
        requested_location=x.get('lesson_location')
        count=x.get('repeat_count',1)
        if type(count) is not int or not 1<=count<=13: return error('예약 횟수를 확인해 주세요.')
        chosen=x.get('pass_order') or None
        if chosen and (not isinstance(chosen,str) or count!=1): return error('사용할 수강권을 확인해 주세요.')
        if n not in settings.VALID_DURATIONS or len(focus)>80: return error('Invalid lesson.')
        dates=[d+timedelta(weeks=i) for i in range(count)]
        if dates[-1]>context.now().date()+timedelta(days=90): return error('90일 이내의 날짜만 예약할 수 있습니다.')
        with context.db() as c:
            account=context.student(c)
            if not account: return error('Please sign in.',401)
            c.execute('BEGIN IMMEDIATE')
            account=context.student(c)
            if not account: c.rollback();return error('Please sign in.',401)
            if account['guest_trial'] and (n!=50 or count!=1): c.rollback();return error('비회원은 50분 체험 수업 1회만 예약할 수 있습니다.',403)
            context.expire(c)
            locations={day:lesson_location(c,day,mode,requested_location) for day in dates}
            for day in dates:
                if s not in context.slots(c,day,n):
                    c.rollback();return error(f'{day} {s} 예약이 불가능합니다. 예약은 진행되지 않았습니다.',409)
            status='paid' if review_request() or checkout_policy.real_pass_mode() else 'demo'; ids=[]; ts=context.now().timestamp(); trial_count=0
            try:
                for day in dates:
                    alloc=debit_pass(c,account['id'],n,status,lesson_end(day,s,n),chosen)
                    if n == 50 and all(c.execute(f'SELECT 1 FROM pass_orders p WHERE p.id=? AND {TRIAL_PASS}',
                                               (oid,)).fetchone() for oid, _ in alloc):
                        trial_count += 1
                    ident='lesson_'+secrets.token_hex(16)
                    c.execute('INSERT INTO bookings(id,date,start,end,duration,amount,name,email,phone,focus,status,created,student_id,pass_order,pass_allocations,lesson_mode,lesson_location) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)',(ident,str(day),s,hm(t+n),n,0,account['name'],account['guest_contact_email'] or account['email'],account['phone'],focus or (account['guest_focus'] or ''),status,ts,account['id'],alloc[0][0],json.dumps(alloc),mode,locations[day]))
                    ids.append(ident)
            except ValueError:
                c.rollback();return error('수강권이 부족하거나 수업일에 유효하지 않습니다. 예약은 진행되지 않았습니다.',409)
            c.commit()
        return jsonify(id=ids[0],ids=ids,count=len(ids),status=status,trial_count=trial_count)
    except (ValueError,TypeError) as e: return error(str(e))


def register_routes(app):
    @app.post('/api/admin/meeting-link')
    @teacher_required('Admin login required.')
    def admin_meeting_link():
        try:
            x=body(); ident=x.get('id'); url=booking_slots.checked_meet_url(x.get('url')) if x.get('url') else ''
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE')
                r=c.execute('SELECT * FROM bookings WHERE id=?',(ident,)).fetchone()
                if not booking_slots.admin_changeable(r) or r['lesson_mode']!='online': return error('예정된 온라인 수업만 수정할 수 있습니다.',409)
                c.execute('UPDATE bookings SET meeting_url=?,meeting_updated=CASE WHEN meeting_url<>? THEN ? ELSE meeting_updated END WHERE id=?',(url,url,time.time(),ident))
                c.commit()
            return jsonify(ok=True,meeting_url=url)
        except (ValueError,TypeError) as e: return error(str(e))

    app.post('/api/book')(book)
