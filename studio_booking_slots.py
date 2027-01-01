import re
from datetime import datetime, timedelta

from flask import jsonify, request

import studio_request_context as context
import studio_settings as settings
from studio_booking_policy import DATE_HOURS, TIME_HOURS
from studio_passes import allocations_valid
from studio_request_context import error, parse_date


# The frontend treats demo=true as a simulated booking, so test API keys must use checkout mode.
def get_slots():
    try:
        d=parse_date(request.args.get('date','')); n=int(request.args.get('duration','0'))
        if n not in settings.VALID_DURATIONS: raise ValueError('Invalid duration.')
        with context.db() as c:
            context.expire(c); exclude=request.args.get('reschedule','')
            if exclude:
                account=context.student(c); r=c.execute('SELECT * FROM bookings WHERE id=?',(exclude,)).fetchone()
                if not account or not r or r['student_id']!=account['id'] or r['duration']!=n or not changeable_to(c,r,d): return error('This booking cannot be changed.',403)
            times=context.slots(c,d,n,exclude)
            if exclude: times=[s for s in times if allocations_valid(c,r,d,s)]
            if not exclude and request.args.get('first_available')=='1':
                # Look only within the displayed month and the existing 90-day horizon.
                # Every candidate uses the same real booking/block/lead-time checks.
                first=d
                while not times:
                    candidate=first+timedelta(days=1)
                    if candidate.month!=d.month or candidate>context.now().date()+timedelta(days=90):
                        return jsonify(date=d.isoformat(),slots=[])
                    first=candidate
                    times=context.slots(c,first,n)
                return jsonify(date=first.isoformat(),slots=times)
            return jsonify(slots=times)
    except (ValueError,TypeError) as e: return error(str(e))


def late_same_day_moves(events):
    # (booking, date) pairs a student moved within 48 hours of the original start, keeping the date.
    # Moving a lesson later must not restore the full return or a change of date.
    def late(e):
        start=datetime.fromisoformat(e['old_date']+'T'+e['old_start']).replace(tzinfo=settings.KST).timestamp()
        return start-e['created']<DATE_HOURS*3600
    return {(e['booking_id'],e['new_date']) for e in events
            if e['action']=='rescheduled' and e['actor']=='student' and e['old_date']==e['new_date'] and late(e)}


def changeable(c,r):
    if late_same_day_moves(c.execute('SELECT * FROM booking_events WHERE booking_id=?',(r['id'],))) & {(r['id'],r['date'])}: return False
    return bool(r['pass_order'] and r['status'] in ('paid','demo') and context.booking_start(r)-context.now()>=timedelta(hours=DATE_HOURS))


def reschedule_requested(c,r):
    """The teacher asked to move this lesson and it has not moved since."""
    return bool(c.execute("""SELECT 1 FROM studio_items WHERE kind='direct_message' AND owner=?
        AND json_extract(payload,'$.lesson.requested')=1 AND json_extract(payload,'$.lesson.id')=?
        AND json_extract(payload,'$.lesson.date')=? AND json_extract(payload,'$.lesson.start')=?""",
        (r['student_id'],r['id'],r['date'],r['start'])).fetchone())


def request_open(c,r):
    return bool(r and r['pass_order'] and r['status'] in ('paid','demo') and r['date']>context.now().date().isoformat() and reschedule_requested(c,r))


def changeable_to(c,r,day):
    if r['date']<=context.now().date().isoformat(): return False
    if request_open(c,r): return True
    # Before the lesson date, within 48 hours a lesson may still move to another open time on its own date.
    if changeable(c,r): return True
    return bool(r['pass_order'] and r['status'] in ('paid','demo') and str(day)==r['date'] and context.booking_start(r)-context.now()>=timedelta(hours=TIME_HOURS))


def cancellable(r):
    return bool(r and r['pass_order'] and r['status'] in ('paid','demo') and context.booking_start(r)>context.now())


def checked_lesson_mode(value):
    if value not in ('in_person','online'): raise ValueError('수업 방식을 선택해 주세요.')
    return value


def checked_meet_url(value):
    value=str(value or '').strip()
    if not re.fullmatch(r'https://meet\.google\.com/[a-z]{3}-[a-z]{4}-[a-z]{3}',value):
        raise ValueError('Google Meet 회의 링크를 입력해 주세요. (https://meet.google.com/xxx-xxxx-xxx)')
    return value


def admin_changeable(r):
    return bool(r and r['student_id'] and r['duration'] in settings.VALID_DURATIONS and r['status'] in ('paid','demo') and context.booking_start(r)>context.now())


def register_routes(app):
    app.get('/api/slots')(get_slots)
