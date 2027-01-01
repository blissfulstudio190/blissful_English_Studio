from flask import jsonify, request

import studio_booking_slots as booking_slots
import studio_request_context as context
from studio_booking_policy import SHORT_MINUTES, LATE_RETURN
from studio_passes import allocations_valid, pass_booking_allocations, refresh_pass_windows, refund_pass, refund_units
from studio_request_context import body, error, parse_date, teacher_required
from studio_schedule import hm, lesson_location, mins, restricted_location


def cancellation_fraction(c,r,teacher):
    if not r['pass_order']: return 0
    if teacher: return 1
    if r['date']==context.now().date().isoformat():
        if r['duration']==SHORT_MINUTES: return 0
        return 1 if refund_units(r,1)==LATE_RETURN else LATE_RETURN
    if booking_slots.changeable(c,r) or booking_slots.request_open(c,r): return 1
    return 0 if r['duration']==SHORT_MINUTES else LATE_RETURN


def cancel_booking(c,r,x,*,teacher=False):
    """Quote or settle under the caller's transaction, never trusting a client amount."""
    fraction=cancellation_fraction(c,r,teacher)
    amount=refund_units(r,fraction) if fraction else 0
    quote=dict(id=r['id'],date=r['date'],start=r['start'],duration=r['duration'],pass_returned=amount)
    if x.get('action')=='quote':
        c.rollback()
        return jsonify(ok=True,quote=quote)
    # Older clients omit the quote. Always recompute their return as well.
    if 'quote' in x and x['quote']!=quote:
        c.rollback()
        return error('수업 시간이나 반환 횟수가 변경되었습니다. 다시 확인해 주세요.',409)

    returned=refund_pass(c,r,fraction) if fraction else 0
    c.execute("UPDATE bookings SET status='cancelled' WHERE id=?",(r['id'],))
    # The booking trigger inserts the event in this same write transaction.
    recorded=c.execute("""UPDATE booking_events SET pass_returned=?
        WHERE id=(SELECT MAX(id) FROM booking_events WHERE booking_id=?)
        AND action='cancelled' AND pass_returned IS NULL""",(returned,r['id']))
    if recorded.rowcount!=1: raise ValueError('예약 취소 기록을 저장할 수 없습니다.')
    if fraction==1: refresh_pass_windows(c,r)
    elif r['pass_order']:
        for oid,_ in pass_booking_allocations(r):
            c.execute('UPDATE pass_orders SET validity_weeks=NULL WHERE id=? AND validity_start_at IS NOT NULL',(oid,))
    c.commit()
    if teacher:
        return jsonify(ok=True,pass_returned=bool(r['pass_order']),returned_units=returned)
    return jsonify(ok=True,pass_returned=returned)


def change_booking():
    try:
        x=body(); action=x.get('action'); ident=x.get('id')
        if action not in ('cancel','quote','reschedule'): return error('Invalid action.')
        with context.db() as c:
            account=context.student(c)
            if not account: return error('Please sign in.',401)
            c.execute('BEGIN' if action=='quote' else 'BEGIN IMMEDIATE')
            if action!='quote': context.expire(c)
            r=c.execute('SELECT * FROM bookings WHERE id=? AND student_id=?',(ident,account['id'])).fetchone()
            if action in ('cancel','quote'):
                if not booking_slots.cancellable(r): c.rollback();return error('수업 시작 전까지만 취소할 수 있습니다.',409)
                return cancel_booking(c,r,x)
            d=parse_date(x.get('date',''))
            if not r or not booking_slots.changeable_to(c,r,d): c.rollback();return error('수업 당일에는 취소만 가능합니다. 다른 날짜로 변경하려면 수업 시작 48시간 전에 신청해 주세요.',409)
            s=x.get('start','');n=r['duration'];t=mins(s)
            if s not in context.slots(c,d,n,ident): c.rollback();return error('That time is no longer available.',409)
            if not allocations_valid(c,r,d,s): return error('New lesson must end before the original pass expiry.',409)
            mode=booking_slots.checked_lesson_mode(x.get('lesson_mode',r['lesson_mode']))
            c.execute("UPDATE bookings SET date=?,start=?,end=?,lesson_mode=?,lesson_location=?,meeting_url=CASE WHEN lesson_mode=? AND date=? AND start=? THEN meeting_url ELSE '' END WHERE id=?",(str(d),s,hm(t+n),mode,lesson_location(c,d,mode,x.get('lesson_location'),kept=r['lesson_location']),mode,str(d),s,ident))
            refresh_pass_windows(c,r)
            c.commit()
        return jsonify(ok=True,pass_returned=0)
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
            if action not in ('cancel','quote','reschedule') or not isinstance(ident,str): return error('Invalid booking change.')
            with context.db() as c:
                c.execute('BEGIN' if action=='quote' else 'BEGIN IMMEDIATE')
                if action!='quote': context.expire(c)
                r=c.execute('SELECT * FROM bookings WHERE id=?',(ident,)).fetchone()
                if not booking_slots.admin_changeable(r): return error('Only confirmed, future lessons can be changed.',409)
                if action in ('cancel','quote'):
                    return cancel_booking(c,r,x,teacher=True)
                else:
                    d=parse_date(x.get('date','')); start=x.get('start',''); n=r['duration']; t=mins(start)
                    if start not in context.slots(c,d,n,ident,lead=0): return error('That time is no longer available.',409)
                    if not allocations_valid(c,r,d,start): return error('New lesson must end before the original pass expiry.',409)
                    c.execute("UPDATE bookings SET date=?,start=?,end=?,lesson_location=?,meeting_url=CASE WHEN date=? AND start=? THEN meeting_url ELSE '' END WHERE id=?",(str(d),start,hm(t+n),lesson_location(c,d,r['lesson_mode'],None if restricted_location(c,d) else r['lesson_location'] if r['lesson_mode']=='in_person' else None,kept=r['lesson_location']),str(d),start,ident))
                    if r['pass_order']: refresh_pass_windows(c,r)
                c.commit()
            return jsonify(ok=True,pass_returned=False)
        except (ValueError,TypeError) as e: return error(str(e))

    @app.post('/api/admin/remove')
    @teacher_required('Incorrect admin key.', status=401)
    def remove():
        try:
            with context.db() as c:
                x=body(); c.execute('BEGIN IMMEDIATE'); ident=str(x.get('id','')); existing=c.execute('SELECT * FROM bookings WHERE id=?',(ident,)).fetchone()
                if existing and existing['student_id'] and existing['status'] in ('paid','demo') and not booking_slots.admin_changeable(existing): return error('종료된 예약은 삭제하거나 취소할 수 없습니다.',409)
                if existing and existing['student_id'] and existing['status'] in ('paid','demo') and (existing['pass_order'] or existing['status']=='demo'):
                    return cancel_booking(c,existing,x,teacher=True)
                r=c.execute("DELETE FROM bookings WHERE id=? AND status IN ('blocked','demo','pending','failed')",(ident,));c.commit()
                if not r.rowcount: return error('Paid or uncertain transactions must be reconciled in the payment provider console.',409)
            return jsonify(ok=True)
        except ValueError as e: return error(str(e))
