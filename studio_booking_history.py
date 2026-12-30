from datetime import datetime

from flask import jsonify, request

import studio_booking_slots as booking_slots
import studio_checkout_policy as checkout_policy
import studio_request_context as context
import studio_settings as settings
from studio_passes import pass_booking_allocations
from studio_request_context import body, error, teacher_required


def student_history():
    with context.db() as c:
        r=context.student(c)
        if not r: return error('Please sign in.',401)
        context.expire(c)
        events=booking_events(c,r['id']);late=booking_slots.late_same_day_moves(events)
        return jsonify(records=[history_row(x,late_change=(x['id'],x['date']) in late,change_requested=booking_slots.request_open(c,x)) for x in c.execute("SELECT id,student_id,date,start,end,duration,amount,focus,status,pass_order,pass_allocations,lesson_mode,lesson_location,CASE WHEN status IN ('paid','demo') THEN meeting_url ELSE '' END AS meeting_url FROM bookings WHERE student_id=? ORDER BY date DESC,start DESC",(r['id'],))],events=events)


def history_row(row,**extra):
    item=dict(row,**extra)
    item['pass_units']=sum(used for _,used in pass_booking_allocations(item)) if item['pass_order'] else 0
    del item['pass_allocations'],item['student_id']
    return item


def booking_events(c,owner):
    return [dict(r) for r in c.execute('SELECT * FROM booking_events WHERE student_id=? ORDER BY created DESC,id DESC',(owner,))]


def mark_attendance(c,r,mark):
    """Record present, absent or no_show on an ended lesson. The pass stays used for all three."""
    # Absent and no_show share one status, so passes, accounting and reviews treat them alike.
    status=r['status']; missed=mark!='present'
    if missed: status='no_show'
    elif status=='no_show':
        order=c.execute('SELECT status FROM pass_orders WHERE id=?',(r['pass_order'],)).fetchone()
        demo=order['status']=='demo' if order else not checkout_policy.real_pass_mode()
        status='demo' if demo else 'paid'
    before=c.execute('SELECT COALESCE(MAX(id),0) FROM booking_events WHERE booking_id=?',(r['id'],)).fetchone()[0]
    c.execute('UPDATE bookings SET status=?,attendance=? WHERE id=?',(status,mark,r['id']))
    if status==r['status'] and not (missed and (r['attendance'] or 'no_show')!=mark): return
    # The audit trigger only knows booked and no_show, and is silent between two missed marks.
    if not c.execute('UPDATE booking_events SET action=? WHERE booking_id=? AND id>?',(mark,r['id'],before)).rowcount:
        c.execute('''INSERT INTO booking_events(booking_id,student_id,action,actor,created,new_date,new_start,new_end,duration)
                     VALUES(?,?,?,'admin',?,?,?,?,?)''',(r['id'],r['student_id'],mark,context.now().timestamp(),r['date'],r['start'],r['end'],r['duration']))


def register_routes(app):
    app.get('/api/student/history')(student_history)

    @app.get('/api/admin/booking-history')
    @teacher_required('Admin login required.')
    def admin_booking_history():
        with context.db() as c: return jsonify(events=booking_events(c,request.args.get('student_id','')))

    @app.post('/api/admin/no-show')
    @teacher_required('Admin login required.')
    def mark_no_show():
        x=body(); ident=x.get('id')
        mark=x.get('mark','no_show')
        if not isinstance(ident,str): return error('Invalid booking.')
        if mark not in ('present','absent','no_show'): return error('Invalid attendance.')
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('SELECT * FROM bookings WHERE id=?',(ident,)).fetchone()
            if not r or not r['student_id'] or r['status'] not in ('paid','demo','no_show') or datetime.fromisoformat(r['date']+'T'+r['end']).replace(tzinfo=settings.KST)>context.now(): return error('Only ended confirmed lessons can be marked.',409)
            mark_attendance(c,r,mark); c.commit()
        return jsonify(ok=True)
