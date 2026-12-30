from datetime import datetime

from flask import jsonify, request

import studio_booking_slots as booking_slots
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
        return jsonify(records=[history_row(x,late_change=(x['id'],x['date']) in late) for x in c.execute("SELECT id,date,start,end,duration,amount,focus,status,pass_order,pass_allocations,lesson_mode,lesson_location,CASE WHEN status IN ('paid','demo') THEN meeting_url ELSE '' END AS meeting_url FROM bookings WHERE student_id=? ORDER BY date DESC,start DESC",(r['id'],))],events=events)


def history_row(row,**extra):
    item=dict(row,**extra)
    item['pass_units']=sum(used for _,used in pass_booking_allocations(item)) if item['pass_order'] else 0
    del item['pass_allocations']
    return item


def booking_events(c,owner):
    return [dict(r) for r in c.execute('SELECT * FROM booking_events WHERE student_id=? ORDER BY created DESC,id DESC',(owner,))]


def register_routes(app):
    app.get('/api/student/history')(student_history)

    @app.get('/api/admin/booking-history')
    @teacher_required('Admin login required.')
    def admin_booking_history():
        with context.db() as c: return jsonify(events=booking_events(c,request.args.get('student_id','')))

    @app.post('/api/admin/no-show')
    @teacher_required('Admin login required.')
    def mark_no_show():
        ident=body().get('id')
        if not isinstance(ident,str): return error('Invalid booking.')
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute('SELECT * FROM bookings WHERE id=?',(ident,)).fetchone()
            if not r or not r['student_id'] or r['status'] not in ('paid','demo') or datetime.fromisoformat(r['date']+'T'+r['end']).replace(tzinfo=settings.KST)>context.now(): return error('Only ended confirmed lessons can be marked No show.',409)
            c.execute("UPDATE bookings SET status='no_show' WHERE id=?",(ident,)); c.commit()
        return jsonify(ok=True)
