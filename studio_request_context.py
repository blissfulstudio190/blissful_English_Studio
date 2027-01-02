"""Request identity, SQLite connection lifetime, and common booking request checks."""
import hashlib
import sqlite3
import time
from contextlib import contextmanager
from functools import wraps
from datetime import date, datetime, timedelta
from ipaddress import ip_address, ip_network

from flask import has_request_context, jsonify, request, session

import studio_mock_guests as mock_guests
import studio_settings as settings
from studio_notification_state import NOTIFICATION_KINDS
from studio_schedule import available_slots, occupied_intervals
from studio_security import english_display_name, rate_limited
from studio_sessions import REMEMBER_SECONDS


def review_request():
    return settings.REVIEW_ENABLED and has_request_context() and (request.path=='/review' or request.path.startswith('/review/'))


def in_review_scope():
    # Both the URL and the stored session matter when switching views.
    return bool(review_request() or session.get('review_scope'))


def client_network():
    """Identify the visitor for request limits, not the hosting proxy everyone shares.

    Render's edge overwrites CF-Connecting-IP, so a visitor cannot choose it there.
    X-Forwarded-For keeps what the visitor sent and is never trusted.
    """
    peer = request.remote_addr
    if not settings.BEHIND_RENDER: return peer
    try: address = ip_address(request.headers.get('CF-Connecting-IP','').strip())
    except ValueError: return peer
    # One IPv6 customer owns a whole /64 and could use a new address per attempt.
    return str(ip_network((address,64),strict=False)) if address.version == 6 else str(address)


def throttled(kind,limit=12,*,account=None):
    """Limit one network, or one account across every network when it is named."""
    return rate_limited(settings.ATTEMPTS, (kind, client_network() if account is None else ('account',account)), limit, clock=time.monotonic)


def board_public_id(ident):
    return 'member-'+hashlib.sha256(('blissful-board-public:'+ident).encode()).hexdigest()[:12] if ident else 'teacher'


def is_live_member_environment():
    """Shared production-mode gate; callers retain their own authorization and errors."""
    return bool(settings.PUBLIC and not settings.STAGING and not settings.REVIEW_MODE and not in_review_scope())


@contextmanager
def db(database=None,timeout=15):
    c=sqlite3.connect(database or (settings.REVIEW_DB if review_request() else settings.DB),timeout=timeout,isolation_level=None); c.row_factory=sqlite3.Row; c.execute('PRAGMA busy_timeout='+str(max(0,int(timeout*1000)))); c.create_function('board_public_id',1,board_public_id); c.create_function('english_display_name',2,english_display_name); c.create_function('english_display_name',3,english_display_name); c.create_function('audit_actor',0,lambda: ('admin' if session.get('teacher') is True else 'student' if session.get('student_id') else 'system') if has_request_context() else 'system')
    try: yield c
    finally: c.close()


def error(message,status=400): return jsonify(error=message),status


def now(): return datetime.now(settings.KST)


def expire(c): c.execute("UPDATE bookings SET status='failed' WHERE status='pending' AND expires<=?",(now().timestamp(),))


def parse_date(s):
    d=date.fromisoformat(s)
    if d.isoformat()!=s or not now().date()<=d<=now().date()+timedelta(days=90): raise ValueError('Choose a date within the next 90 days.')
    return d


def booking_start(r):
    return datetime.fromisoformat(r['date']+'T'+r['start']).replace(tzinfo=settings.KST)


def lesson_location_text(r):
    if r['lesson_mode']=='online': return '온라인 · Google Meet'
    return '서초 대면 수업' if r['lesson_location']=='bangbae' else '영등포 대면 수업'


def overlaps(c,d,a,b,exclude=""):
    return occupied_intervals(c, d, a, b, exclude).fetchone() is not None


def slots(c,d,n,exclude="",lead=5):
    return available_slots(c, d, n, exclude, now() + timedelta(hours=lead))


def optional_post_object():
    """Return an object for JSON POSTs and an empty object for read requests."""
    data = request.get_json(silent=True) if request.method == 'POST' else {}
    return data if isinstance(data, dict) else None


class InvalidRequestBody(ValueError):
    """The client did not send a JSON object."""


def body():
    x=request.get_json(silent=True)
    if not isinstance(x,dict): raise InvalidRequestBody('Invalid request.')
    return x


def auth(): return not review_request() and not session.get('review_scope') and not session.get('student_id') and session.get('teacher') is True


def teacher_required(message, status=403):
    """Check the existing teacher session before a view reads a body or opens a transaction."""
    def decorate(view):
        @wraps(view)
        def authorized(*args, **kwargs):
            if not auth():
                return error(message, status)
            return view(*args, **kwargs)
        return authorized
    return decorate


def student(c):
    if bool(session.get('review_scope')) != bool(review_request()): return None
    # A signed mock exam guest exists only on the exam routes, never on booking or profile routes.
    return student_row(c, session.get('student_id') or mock_guests.request_guest(now()))


def student_row(c, ident):
    r=c.execute('SELECT id,name,email,phone,guest_contact_email,guest_focus,verified,session_version,policy_version,avatar,phone_verified,username,nickname,english_last_name,english_first_name,english_middle_initial,speech_voice,booking_reminder,renewal_reminder,email_notifications,push_notifications,admin_change_reminder,booking_reminder_email,booking_reminder_push,renewal_reminder_email,renewal_reminder_push,admin_change_reminder_email,admin_change_reminder_push,student_board_notice,student_board_notice_email,student_board_notice_push,beatitudes_notice,beatitudes_notice_email,beatitudes_notice_push,lesson_note_notice,lesson_note_notice_email,lesson_note_notice_push,lesson_reply_notice,lesson_reply_notice_email,lesson_reply_notice_push,slot_notice,slot_notice_email,slot_notice_push,comment_reply_notice,comment_reply_notice_email,comment_reply_notice_push,promotion_notice,promotion_notice_email,promotion_notice_push,payment_notice,payment_notice_email,payment_notice_push,refund_notice,refund_notice_email,refund_notice_push,review_available_notice,review_available_notice_email,review_available_notice_push,review_gift_notice,review_gift_notice_email,review_gift_notice_push,review_gift_select_notice,review_gift_select_notice_email,review_gift_select_notice_push,garden_growth_notice,garden_growth_notice_email,garden_growth_notice_push,watch_date,watch_start,watch_duration,watch_token, '+','.join([k+'_web' for k in NOTIFICATION_KINDS]+[k for kind in ('material_notice','contact_reply_notice','direct_message_notice','exam_comment_notice') for k in (kind,kind+'_email',kind+'_push')])+', COALESCE(english_display_name(english_first_name,english_last_name,english_middle_initial),username,board_public_id(id)) AS public_id, (substr(id,1,11)="trialguest_") AS guest_trial FROM students WHERE id=?',(ident,)).fetchone()
    return _validated_student(c, r)


def active_member(c, *, member_lookup=None):
    """Keep session validation in student(), excluding trial guests for member-only operations."""
    account = (member_lookup or student)(c)
    return account if account and not account['guest_trial'] else None


def teacher_or_member(c, *, auth_check=None, member_lookup=None):
    """Resolve a teacher or active non-guest member; callers enforce resource permissions."""
    teacher = (auth_check or auth)()
    return teacher, None if teacher else active_member(c, member_lookup=member_lookup)


def learning_resource(view):
    """Open one private resource request. The view checks ownership and write access."""
    @wraps(view)
    def authorized(*args, **params):
        if in_review_scope():
            return error('Unavailable in review mode.', 403)
        with db() as connection:
            teacher, member = teacher_or_member(connection)
            if not teacher and not member:
                return error('Sign in first.', 403)
            return view(connection, teacher, member, *args, **params)
    return authorized


def learning_member_id(c=None):
    """Resolve an active member without loading a booking or billing profile."""
    if auth() or in_review_scope() or not session.get('student_id'):
        return None
    if c is None:
        with db() as connection:
            return learning_member_id(connection)
    row = c.execute("""SELECT id,email,session_version,verified FROM students
        WHERE id=? AND substr(id,1,11)<>'trialguest_'""", (session['student_id'],)).fetchone()
    member = _validated_student(c, row)
    return member['id'] if member else None


def _validated_student(c, r):
    if not r or r['email'].endswith('@invite.blissful.invalid') or r['session_version']!=session.get('student_version',0) or (settings.PUBLIC and not r['verified']): return None
    if session.get('remember_token'):
        digest=hashlib.sha256(session['remember_token'].encode()).hexdigest()
        if not c.execute('SELECT 1 FROM student_remember_sessions WHERE digest=? AND student_id=? AND version=? AND expires>?',(digest,r['id'],r['session_version'],time.time())).fetchone(): return None
    return r


def set_student(ident,version=0,*,permanent=True,remember_token=None,remember_until=None):
    session.clear()
    session.update(student_id=ident,student_version=version,review_scope=bool(review_request()))
    session.permanent=bool(permanent)
    if remember_token is not None:
        session.update(remember_token=remember_token,remember_until=remember_until,remember_duration=REMEMBER_SECONDS)
