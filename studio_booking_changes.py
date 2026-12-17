import secrets

from flask import jsonify, request

import studio_booking_slots as booking_slots
import studio_request_context as context
from studio_passes import allocations_valid, pass_booking_allocations, refresh_pass_windows, refund_pass
from studio_request_context import body, error, parse_date, teacher_required
from studio_schedule import hm, lesson_location, mins, restricted_location


def change_booking():
    try:
        x=body(); action=x.get('action'); ident=x.get('id')
        if action not in ('cancel','reschedule'): return error('Invalid action.')
        with context.db() as c:
            account=context.student(c)
            if not account: return error('Please sign in.',401)
            c.execute('BEGIN IMMEDIATE');context.expire(c)
            r=c.execute('SELECT * FROM bookings WHERE id=? AND student_id=?',(ident,account['id'])).fetchone()
            if not r or not (booking_slots.cancellable(r) if action=='cancel' else booking_slots.changeable(r)): c.rollback();return error('Cancellation is allowed before the lesson starts; rescheduling requires at least 48 hours notice.',409)
            returned=0
            if action=='cancel':
                returned=1 if booking_slots.changeable(r) else (0 if r['duration']==25 else 0.5)
                if returned: refund_pass(c,r,returned)
                c.execute("UPDATE bookings SET status='cancelled' WHERE id=?",(ident,))
                if returned==1: refresh_pass_windows(c,r)
                else:
                    for oid,_ in pass_booking_allocations(r): c.execute('UPDATE pass_orders SET validity_weeks=NULL WHERE id=? AND validity_start_at IS NOT NULL',(oid,))
            else:
                d=parse_date(x.get('date',''));s=x.get('start','');n=r['duration'];t=mins(s)
                if s not in context.slots(c,d,n,ident): c.rollback();return error('That time is no longer available.',409)
                if not allocations_valid(c,r,d,s): return error('New lesson must end before the original pass expiry.',409)
                mode=booking_slots.checked_lesson_mode(x.get('lesson_mode',r['lesson_mode']))
                c.execute("UPDATE bookings SET date=?,start=?,end=?,lesson_mode=?,lesson_location=?,meeting_url=CASE WHEN lesson_mode=? AND date=? AND start=? THEN meeting_url ELSE '' END WHERE id=?",(str(d),s,hm(t+n),mode,lesson_location(d,mode,x.get('lesson_location')),mode,str(d),s,ident))
                refresh_pass_windows(c,r)
            c.commit()
        return jsonify(ok=True,pass_returned=returned)
    except (ValueError,TypeError) as e: return error(str(e))


def register_routes(app):
    app.post('/api/student/change')(change_booking)

    @app.get('/api/admin/booking-slots')
    @teacher_required('Admin login required.')
    def admin_booking_slots():
        try:
            d=parse_date(request.args.get('date',''))
            with context.db() as c:
                context.expire(c)
                r=c.execute('SELECT * FROM bookings WHERE id=?',(request.args.get('id',''),)).fetchone()
                if not booking_slots.admin_changeable(r): return error('Only confirmed, future lessons can be changed.',409)
                return jsonify(slots=[s for s in context.slots(c,d,r['duration'],r['id'],lead=0) if allocations_valid(c,r,d,s)])
        except (ValueError,TypeError) as e: return error(str(e))

    @app.post('/api/admin/booking-change')
    @teacher_required('Admin login required.')
    def admin_booking_change():
        try:
            x=body(); action=x.get('action'); ident=x.get('id')
            if action not in ('cancel','reschedule') or not isinstance(ident,str): return error('Invalid booking change.')
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE');context.expire(c)
                r=c.execute('SELECT * FROM bookings WHERE id=?',(ident,)).fetchone()
                if not booking_slots.admin_changeable(r): return error('Only confirmed, future lessons can be changed.',409)
                if action=='cancel':
                    if r['pass_order']:
                        refund_pass(c,r,1)
                    c.execute("UPDATE bookings SET status='cancelled' WHERE id=?",(ident,))
                    if r['pass_order']: refresh_pass_windows(c,r)
                else:
                    d=parse_date(x.get('date','')); start=x.get('start',''); n=r['duration']; t=mins(start)
                    if start not in context.slots(c,d,n,ident,lead=0): return error('That time is no longer available.',409)
                    if not allocations_valid(c,r,d,start): return error('New lesson must end before the original pass expiry.',409)
                    c.execute("UPDATE bookings SET date=?,start=?,end=?,lesson_location=?,meeting_url=CASE WHEN date=? AND start=? THEN meeting_url ELSE '' END WHERE id=?",(str(d),start,hm(t+n),lesson_location(d,r['lesson_mode'],None if restricted_location(d) else r['lesson_location'] if r['lesson_mode']=='in_person' else None),str(d),start,ident))
                    if r['pass_order']: refresh_pass_windows(c,r)
                c.commit()
            return jsonify(ok=True,pass_returned=action=='cancel' and bool(r['pass_order']))
        except (ValueError,TypeError) as e: return error(str(e))

    @app.post('/api/admin/block')
    @teacher_required('Incorrect admin key.', status=401)
    def block():
        try:
            x=body();d=parse_date(x.get('date',''));a=x.get('start','');b=x.get('end','');reason=str(x.get('reason',''))[:100]
            if mins(a)>=mins(b): raise ValueError('End time must follow start time.')
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE');context.expire(c)
                if context.overlaps(c,str(d),a,b): c.rollback();return error('This overlaps an existing booking or block.',409)
                c.execute('INSERT INTO bookings(id,date,start,end,reason,status,created) VALUES(?,?,?,?,?,?,?)',(secrets.token_hex(16),str(d),a,b,reason,'blocked',context.now().timestamp()));c.commit()
            return jsonify(ok=True)
        except (ValueError,TypeError) as e: return error(str(e))

    @app.post('/api/admin/remove')
    @teacher_required('Incorrect admin key.', status=401)
    def remove():
        try:
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE'); ident=str(body().get('id','')); existing=c.execute('SELECT * FROM bookings WHERE id=?',(ident,)).fetchone()
                if existing and existing['student_id'] and existing['status'] in ('paid','demo') and not booking_slots.admin_changeable(existing): return error('종료된 예약은 삭제하거나 취소할 수 없습니다.',409)
                if existing and existing['pass_order'] and existing['status'] in ('paid','demo'):
                    c.execute("UPDATE bookings SET status='cancelled' WHERE id=?",(ident,))
                    refund_pass(c,existing,1);refresh_pass_windows(c,existing);c.commit();return jsonify(ok=True)
                if existing and existing['student_id'] and existing['status']=='demo':
                    c.execute("UPDATE bookings SET status='cancelled' WHERE id=?",(ident,));c.commit();return jsonify(ok=True)
                r=c.execute("DELETE FROM bookings WHERE id=? AND status IN ('blocked','demo','pending','failed')",(ident,));c.commit()
                if not r.rowcount: return error('Paid or uncertain transactions must be reconciled in the payment provider console.',409)
            return jsonify(ok=True)
        except ValueError as e: return error(str(e))
