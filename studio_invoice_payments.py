"""Reconcile confirmed, tagged invoices. The browser has no authority to grant passes."""
import secrets

import studio_invoice_queue as queue
import studio_invoice_voids as voids
import studio_order_policy as policy
import studio_paid_orders as paid_orders
import studio_payssam_attempt as attempts
import studio_payssam_browser as browser
import studio_request_context as context
import studio_settings as settings
from studio_invoice_timing import BROWSER_FORM_LEASE_SECONDS, BROWSER_RETRY_SECONDS
from studio_notification_state import record_order_notice

# The default manager history includes today and the preceding 27 calendar days.
_WINDOW = 27 * 86400
UNPAID_EXPIRY_SECONDS = 7 * 86400
_DUE = f"""SELECT m.*,j.invoice_code,j.sent_at FROM card_invoice_payments m
    JOIN card_invoice_jobs j ON j.order_id=m.order_id
    JOIN pass_orders p ON p.id=m.order_id
    WHERE m.state IN ('watching','checking') AND m.deadline<=?
      AND {policy.UNPAID_CARD} AND NOT {policy.CANCEL_REQUESTED}
    ORDER BY m.deadline,m.order_id LIMIT 1"""


def _enabled():
    return settings.PUBLIC and not settings.STAGING and not settings.REVIEW_MODE and browser.payment_requested()


def _interval(age):
    if age < 600:
        return 30
    if age < 3600:
        return 120
    if age < 86400:
        return 600
    return 3600


def _finish(c, order_id, state, *, due=0, failures=0, proof=None):
    c.execute("""UPDATE card_invoice_payments SET state=?,deadline=?,failures=?,proof=?,claim=NULL
                 WHERE order_id=?""", (state, due, failures, proof, order_id))


def _review(c, order_id, now, alerts):
    _finish(c, order_id, 'review')
    record_order_notice(c, order_id, 'payment-review',
        '납부 내역을 자동으로 대조할 수 없어 지급을 보류했습니다. 결제선생의 청구서와 결제 정보, 기존 수강권 지급 내역을 확인해 주세요.',
        now, alerts=alerts)


def _retry(c, job, now, alerts):
    failures = job['failures']
    if failures >= len(BROWSER_RETRY_SECONDS):
        return _review(c, job['order_id'], now, alerts)
    delay = BROWSER_RETRY_SECONDS[failures]
    _finish(c, job['order_id'], 'watching', due=now+delay, failures=failures+1)
    record_order_notice(c, job['order_id'], 'payment-retry',
        f'납부 내역과 연결이 끊겼습니다. {delay}초 후 다시 확인합니다.',
        now, identity=f"{failures+1}:{job['order_id']}", alerts=alerts)


def _claim(database, now, details, alerts):
    with context.db(database) as c:
        # Idle workers only touch the queue index, not student or ledger tables.
        if not c.execute("""SELECT 1 FROM card_invoice_payments WHERE state IN ('watching','checking')
                            AND deadline<=? LIMIT 1""", (now,)).fetchone():
            return
        if not c.execute(_DUE, (now,)).fetchone():
            return
        c.execute('BEGIN IMMEDIATE')
        if queue.delivery_busy(c) or queue.browser_busy(c, now):
            return
        job = c.execute(_DUE, (now,)).fetchone()
        if not job:
            return
        ident = job['order_id']
        args = details(c, ident)
        if not args or not 0 <= now - job['sent_at'] < _WINDOW:
            _review(c, ident, now, alerts)
        elif job['state'] == 'checking':
            # A read-only process died. Revoke its lease before another lookup.
            _retry(c, job, now, alerts)
        else:
            claim = secrets.token_hex(16)
            c.execute("""UPDATE card_invoice_payments SET state='checking',claim=?,deadline=?
                         WHERE order_id=?""", (claim, now+BROWSER_FORM_LEASE_SECONDS, ident))
            c.commit()
            return job, claim, args
        c.commit()


def _record(c, job, result):
    """A single provider approval may fund only one order, even across reorders."""
    if (not attempts.valid_payment(result) or
            c.execute("SELECT 1 FROM card_invoice_payments WHERE proof=?", (result['proof'],)).fetchone()):
        return False
    if not paid_orders.settle_payssam(c, job['order_id'], result['paid_at'], 'payssam:'+job['invoice_code']):
        return False
    _finish(c, job['order_id'], 'matched', proof=result['proof'])
    return True


def dispatch(database, clock, details, alerts):
    if not _enabled():
        return False
    lease = _claim(database, clock(), details, alerts)
    if not lease:
        return False
    job, claim, args = lease
    ident = job['order_id']
    retry, result = False, False
    try:
        result = attempts.payment_isolated(*args)
    except browser.DeliveryRetryable:
        retry = True
    except Exception:
        # Never include a browser exception, approval or customer field in an alert.
        pass
    with context.db(database) as c:
        c.execute('BEGIN IMMEDIATE')
        now = clock()
        row = c.execute(f"""SELECT m.deadline,j.invoice_code,j.sent_at,({policy.CANCEL_REQUESTED}) cancelling
            FROM card_invoice_payments m JOIN pass_orders p ON p.id=m.order_id
            JOIN card_invoice_jobs j ON j.order_id=p.id
            WHERE m.order_id=? AND m.state='checking' AND m.claim=? AND {policy.UNPAID_CARD}""",
            (ident, claim)).fetchone()
        if not row:
            return True
        if row['cancelling'] or not _enabled():
            # Let the cancellation path re-read the invoice. Never credit it here.
            _finish(c, ident, 'watching', due=now)
        elif row['deadline'] <= now or retry:
            _retry(c, job, now, alerts)
        elif (row['invoice_code'] != job['invoice_code'] or row['sent_at'] != job['sent_at']
              or details(c, ident) != args):
            _review(c, ident, now, alerts)
        elif result is None:
            age = now - job['sent_at']
            # The clock starts at the confirmed send, never the checkout.
            # We re-read the provider at the deadline, not just trust local
            # pending state; the void worker independently verifies it again.
            due = now + _interval(age)
            expires = job['sent_at'] + UNPAID_EXPIRY_SECONDS
            if browser.void_requested():
                if now >= expires:
                    voids.enqueue_expired(c, ident, now, alerts)
                else:
                    due = min(due, expires)
            _finish(c, ident, 'watching', due=due)
        else:
            c.execute('SAVEPOINT payment')
            try:
                granted = _record(c, job, result)
            except Exception:
                # Never keep a grant without its ledger, receipt, notice and proof.
                granted = False
            if not granted:
                c.execute('ROLLBACK TO payment')
                _review(c, ident, now, alerts)
            c.execute('RELEASE payment')
            c.commit()
            if granted:
                alerts.append('purchase:' + ident)
            return True
        c.commit()
    return True
