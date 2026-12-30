"""Check the Payssam login while the invoice lane is idle, and warn before an order fails."""
from datetime import datetime, timedelta, timezone

import studio_invoice_queue as queue
import studio_payssam_attempt as attempts
import studio_payssam_browser as browser
import studio_request_context as context
from studio_invoice_timing import SESSION_CHECK_SECONDS, SESSION_RETRY_SECONDS
from studio_notification_state import invoice_notice_key, record_teacher_notice

_KST = timezone(timedelta(hours=9))
_next_check = 0


def _idle(c, now):
    return not (queue.delivery_busy(c) or queue.browser_busy(c, now) or c.execute(
        "SELECT 1 FROM card_invoice_jobs WHERE state='queued' LIMIT 1").fetchone())


_PREFIX = invoice_notice_key('session', '')


def _clear(c):
    c.execute("DELETE FROM teacher_notice_events WHERE substr(id,1,?)=?", (len(_PREFIX), _PREFIX))


def needs_login(c):
    """An open notice is the latest known answer; checking again would start a browser."""
    return bool(c.execute("SELECT 1 FROM teacher_notice_events WHERE substr(id,1,?)=? LIMIT 1",
                          (len(_PREFIX), _PREFIX)).fetchone())


def renewed(database):
    """The teacher just signed in and the business was confirmed: close the notice, then check again."""
    global _next_check
    with context.db(database) as c:
        c.execute('BEGIN IMMEDIATE')
        _clear(c)
        c.commit()
    _next_check = 0


def dispatch(database, clock, alerts, *, fallback_enabled=False):
    """At most one notice a day per cause while disconnected; reconnecting clears it."""
    global _next_check
    now = clock()
    if now < _next_check:
        return False
    with context.db(database) as c:
        if not _idle(c, now):
            return False
    reason = None
    try:
        attempts.check_session_isolated()
    except browser.DeliveryRetryable:
        # An outage says nothing about the login. Keep any existing notice.
        _next_check = clock() + SESSION_RETRY_SECONDS
        return True
    except browser.DeliveryBlocked as exc:
        reason = str(exc)
    now = clock()
    _next_check = now + SESSION_CHECK_SECONDS
    with context.db(database) as c:
        c.execute('BEGIN IMMEDIATE')
        if reason is None:
            _clear(c)
        else:
            key = invoice_notice_key('session', datetime.fromtimestamp(now, _KST).strftime('%Y%m%d'))
            detail = reason + (' 연결할 때까지 새 카드 청구서는 전용폰으로 발송합니다.' if fallback_enabled
                               else ' 연결할 때까지 카드 청구서가 자동 발송되지 않습니다.')
            # A different cause on the same day replaces the earlier notice.
            c.execute('DELETE FROM teacher_notice_events WHERE id=? AND detail!=?', (key, detail))
            if record_teacher_notice(c, key, 'system_error', '', detail, now):
                alerts.append(key)
        c.commit()
    return True
