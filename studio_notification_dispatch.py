import hashlib
import hmac
import logging
import time
from email.message import EmailMessage

from flask import jsonify, request

import studio_account_mail as account_mail
import studio_checkout_policy as checkout_policy
import studio_health_routes as health_routes
import studio_notice_feed as notice_feed
import studio_notice_visibility as notice_visibility
import studio_notification_events as event_sources
import studio_push_delivery as push_delivery
import studio_request_context as context
import studio_settings as settings
from studio_items import studio_read
from studio_native_push import native_push_devices, native_push_ready, send_native_push
from studio_notification_state import (
    NOTIFICATION_KINDS, TEACHER_NOTICE_LABELS, teacher_event_title, TEACHER_PUSH_OWNER, teacher_notice_prefs,
    teacher_question_email, record_teacher_notice, teacher_notice_dispatchable,
)
from studio_request_context import error


def deliver_channels(c, tally, limit, stamp, key, owner, email, push, title, content, *,
                     teacher_path='', push_content='Blissful English Studio에서 자세한 내용을 확인해 주세요.'):
    """Claim before sending. An uncertain provider outcome must never trigger a replay."""
    channels = []
    if email:
        channels.append((key + ':email' if teacher_path else key, None))
    if push and push_delivery.push_ready():
        for sub in c.execute('SELECT * FROM push_subscriptions WHERE student_id=?', (owner,)):
            channels.append((key + ':push:' + hashlib.sha256(sub['endpoint'].encode()).hexdigest(), dict(sub)))
    if push and native_push_ready(push_delivery.notification_ready()):
        for device in native_push_devices(c,owner,stamp):
            channels.append((key + ':native:' + device['installation'], dict(device, native=True)))
    for event_key, sub in channels:
        if tally['claimed'] >= limit:
            break
        claim = c.execute("INSERT OR IGNORE INTO notification_log VALUES(?,?,'claimed')", (event_key, stamp))
        if claim.rowcount != 1:
            continue
        tally['claimed'] += 1
        try:
            if sub and sub.get('native'):
                ok = send_native_push(c,sub,ready=native_push_ready(push_delivery.notification_ready()))
            elif sub:
                ok = push_delivery.send_push(c, sub, title, push_content, teacher_path or '/')
            else:
                msg = EmailMessage()
                msg['From'], msg['To'] = settings.MAIL_FROM, email
                msg['Subject'] = 'Blissful English Studio · ' + title
                msg.set_content(content + '\n\n' + settings.BASE_URL + (teacher_path or '\nBlissful English Studio'))
                ok = account_mail.deliver_email(msg)
        except Exception:
            ok = False
        state = 'sent' if ok else 'failed_or_uncertain'
        c.execute('UPDATE notification_log SET state=? WHERE event_key=?', (state, event_key))
        tally[state] += 1


def dispatch_questions(c, tally, stamp, email):
    prefs = c.execute('SELECT email,push FROM teacher_question_preferences WHERE id=1').fetchone()
    if not (prefs['push'] or prefs['email'] and email):
        return
    for message in reversed(studio_read(c, 'note_question')):
        if tally['claimed'] >= 3:
            break
        if message.get('sender') != 'student' or message.get('teacher_read') or not 0 <= stamp-message['created'] <= 86400:
            continue
        if not c.execute("SELECT 1 FROM studio_items WHERE id=? AND kind='note' AND owner=?",
                         (message.get('note_id'), message['owner'])).fetchone():
            continue
        deliver_channels(c, tally, 3, stamp, 'teacher-question:' + message['id'], TEACHER_PUSH_OWNER,
                         email if prefs['email'] and message.get('notify_email') else None,
                         prefs['push'] and message.get('notify_push'), '새로운 수업 일지 질문',
                         '학생이 수업 일지에 질문을 남겼습니다. 관리자 로그인 후 개인 메시지에서 확인해 주세요.',
                         teacher_path='/?page=admin&messages=1', push_content='관리자 로그인 후 개인 메시지에서 확인해 주세요.')


def ensure_notification_log(c):
    c.execute('CREATE TABLE IF NOT EXISTS notification_log(event_key TEXT PRIMARY KEY,claimed REAL NOT NULL,state TEXT NOT NULL)')


def record_screen_off(stamp):
    """Persist before push. Scheduled delivery shares the same per-device claim keys."""
    prefix = 'system_error:galaxy-off:'
    key = prefix + str(int(stamp * 1000))
    detail = '청구서 자동 발송이 지연될 수 있어요. 전용폰 잠금을 풀고 홈 화면을 확인해 주세요.'
    with context.db(settings.DB) as c:
        c.execute('BEGIN IMMEDIATE')
        if c.execute("SELECT 1 FROM teacher_notice_events WHERE id GLOB ? AND created > ? LIMIT 1",
                     (prefix + '*', stamp - 30)).fetchone():
            return
        record_teacher_notice(c, key, 'system_error', '__system__', detail, stamp)
        c.execute("DELETE FROM teacher_notice_events WHERE id GLOB ? AND created < ?",
                  (prefix + '*', stamp - 30 * 86400))
        c.commit()
    push_committed_system_notices((key,), stamp, public_text=detail)


def push_committed_system_notices(keys, stamp=None, *, public_text=None):
    """Use persisted events and the same per-device claims as scheduled delivery.

    Invoke only after committing the originating transaction. Never expose order
    details in a lock-screen message; only the screen-off caller supplies safe text.
    """
    keys = tuple(dict.fromkeys(keys))
    if not keys:
        return
    try:
        stamp = time.time() if stamp is None else stamp
        with context.db(settings.DB) as c:
            if not push_delivery.notification_ready() or not teacher_notice_prefs(c).get('system_error_push'):
                return
            ensure_notification_log(c)
            tally = dict(sent=0, failed_or_uncertain=0, claimed=0)
            detail = public_text or '관리자 알림함에서 주문과 시스템 상태를 확인해 주세요.'
            for key in keys:
                row = c.execute("SELECT * FROM teacher_notice_events WHERE id=? AND kind='system_error'", (key,)).fetchone()
                if row and teacher_notice_dispatchable(c, row):
                    deliver_channels(c, tally, 20, stamp, 'teacher-event:' + key, TEACHER_PUSH_OWNER,
                                     None, True, teacher_event_title(row), detail,
                                     teacher_path='/?page=admin', push_content=detail)
    except Exception:
        logging.getLogger(__name__).warning('Immediate system notice push unavailable; scheduled dispatch retains the event.')


def attach_committed_system_notices(response, keys):
    keys = tuple(keys)
    if keys:
        response.call_on_close(lambda: push_committed_system_notices(keys))
    return response


def dispatch_teacher_events(c, tally, stamp, email):
    prefs = teacher_notice_prefs(c)
    content = '블리스풀 스튜디오에 로그인하여 알림을 확인해 주세요.'
    for event in c.execute('SELECT * FROM teacher_notice_events WHERE created>=? ORDER BY created,id', (stamp-86400,)):
        if tally['claimed'] >= 6:
            break
        if event['id'].startswith('purchase:bank-request:') or not teacher_notice_dispatchable(c, event):
            continue
        kind = event['kind']
        if kind not in TEACHER_NOTICE_LABELS:
            continue
        title = teacher_event_title(event)
        deliver_channels(c, tally, 6, stamp, 'teacher-event:' + event['id'], TEACHER_PUSH_OWNER,
                         email if prefs.get(kind + '_email') else None, prefs.get(kind + '_push'),
                         title, content, teacher_path='/?page=admin', push_content=content)


def dispatch_member_event(c, tally, stamp, key, email, subject, content):
    preference = notice_feed.notification_preference(key)
    if preference and preference not in NOTIFICATION_KINDS:
        return
    if preference in ('review_available_notice', 'review_gift_notice', 'review_gift_select_notice'):
        _, _, object_id, owner_id = key.split(':', 3)
        if not notice_visibility.content_notification_allowed(c, dict(kind=preference, object_id=object_id, student_id=owner_id)):
            return
    # Restrict the dynamic columns to the existing preference allowlist.
    columns = f', {preference}, {preference}_email, {preference}_push' if preference else ''
    account = c.execute('SELECT id' + columns + ' FROM students WHERE email=? AND verified=1', (email,)).fetchone()
    if not account or (preference and not account[preference]):
        return
    send_mail = not preference or account[preference + '_email']
    if send_mail and preference == 'contact_reply_notice':
        _, _, reply_id, owner_id = key.split(':', 3)
        send_mail = not contact_email_handled(c, owner_id, reply_id)
    deliver_channels(c, tally, 10, stamp, key, account['id'], email if send_mail else None,
                     preference and account[preference + '_push'], subject, content)


def contact_email_handled(c, owner, reply_id):
    return any(reply.get('id') == reply_id and 'email_state' in reply
               for item in studio_read(c, 'customer_enquiry', owner) for reply in item.get('replies', []))


def register_routes(app):
    @app.post('/api/notifications/dispatch')
    def dispatch_notifications():
        # Explicit live-only opt-in; no demo, staging, review or test-key email traffic.
        if not push_delivery.notification_ready(): return error('Not found.',404)
        supplied=request.headers.get('Authorization','')
        if not hmac.compare_digest(supplied.encode(),('Bearer '+push_delivery.NOTIFICATION_KEY).encode()): return error('Not permitted.',403)
        if context.throttled('notification_dispatch'): return error('Too many requests.',429)
        checkout_policy.process_cash_receipt_queue()
        current = context.now()
        tally = dict(sent=0, failed_or_uncertain=0, claimed=0)
        health_routes.refresh_operational_alerts(current)
        stamp = current.timestamp()
        with context.db(settings.DB) as c:
            ensure_notification_log(c)
            teacher_email = teacher_question_email()
            dispatch_questions(c, tally, stamp, teacher_email)
            dispatch_teacher_events(c, tally, stamp, teacher_email)
            candidates = event_sources.notification_events(c, current)
            # Persist the complete website inbox even when the external send budget is spent.
            c.executemany("""INSERT OR IGNORE INTO site_reminders
                         SELECT ?, id, ?, ?, ? FROM students WHERE email=? AND verified=1""",
                          ((key, subject, content, stamp, email) for key, email, subject, content in candidates
                           if not key.startswith('content:')))
            for candidate in candidates:
                if tally['claimed'] >= 10:
                    break
                dispatch_member_event(c, tally, stamp, *candidate)
        return jsonify(tally)
