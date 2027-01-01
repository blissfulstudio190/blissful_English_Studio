"""Durable, single-click cancellation of a confirmed, unpaid invoice.

Runs in the existing delivery worker. Never hold a SQLite transaction during
browser I/O. A lost result after authorization always requires reconciliation.
"""
import secrets

import studio_invoice_queue as queue
import studio_invoice_cancel_notices as cancel_notices
import studio_payssam_attempt as attempts
import studio_payssam_browser as browser
from studio_payssam_void import PAID_BEFORE_VOID
import studio_request_context as context
from studio_invoice_timing import BROWSER_FORM_LEASE_SECONDS, BROWSER_RESULT_SECONDS, BROWSER_RETRY_SECONDS
from studio_notification_state import invoice_notice_key, record_order_notice


def enqueue(c, order_id, request_id, *, automatic=False):
    # Only new requests are enrolled, never pending requests from before rollout.
    # A request made mid-send waits for a positive receipt from the sender.
    if not browser.void_requested():
        return False
    return c.execute("""INSERT INTO card_invoice_voids(request_id,order_id,automatic)
        SELECT ?,order_id,? FROM card_invoice_jobs
        WHERE order_id=? AND state IN ('sending','sent') AND invoice_code IS NOT NULL
          AND NOT EXISTS (SELECT 1 FROM card_invoice_voids WHERE order_id=?
                          AND state IN ('voiding','uncertain'))""", (request_id, int(automatic), order_id, order_id)).rowcount == 1


def enqueue_expired(c, order_id, now, alerts):
    """Only a fresh, positively unpaid provider lookup may call this.

    Enrollment and its notice share the payment monitor's transaction. An
    administrator's explicitly resolved automatic request is not recreated.
    """
    if not browser.void_requested() or c.execute("""SELECT 1 FROM card_invoice_voids
            WHERE order_id=? AND automatic=1""", (order_id,)).fetchone():
        return False
    c.execute('SAVEPOINT auto_void')
    inserted = c.execute("""INSERT INTO pass_order_requests(order_id,kind,created)
        VALUES(?,'cancel',?) ON CONFLICT(order_id) WHERE state='pending' DO NOTHING""",
        (order_id, now))
    if not inserted.rowcount or not enqueue(c, order_id, inserted.lastrowid, automatic=True):
        c.execute('ROLLBACK TO auto_void')
        c.execute('RELEASE auto_void')
        return False
    c.execute('RELEASE auto_void')
    record_order_notice(c, order_id, 'auto-expiry',
                        '발송 후 7일간 미납으로 확인되어 청구서 자동 파기를 요청했습니다.',
                        now, alerts=alerts)
    return True


def _state(c, job, state, deadline=0):
    c.execute("""UPDATE card_invoice_voids SET state=?,deadline=?,claim=NULL WHERE request_id=?""",
              (state, deadline, job['request_id']))


def _failed(c, job, now, alerts, *, retry=False, reason=''):
    number = job['request_id']
    if job['state'] == 'voiding':
        state = 'uncertain'
        message = '청구서 파기 결과가 불확실합니다. 다시 파기하지 말고 결제선생에서 주문과 수납 내역을 확인해 주세요.'
    elif job['automatic'] and reason == PAID_BEFORE_VOID:
        # Payment arrived after the expiry lookup but before the void grant.
        # Release only our own request; the normal payment worker must verify
        # the approval independently before granting any passes.
        _state(c, job, 'stopped')
        c.execute("""UPDATE pass_order_requests SET state='declined',resolved=?
                     WHERE id=? AND state='pending'""", (now, number))
        c.execute("""UPDATE card_invoice_payments SET state='watching',deadline=?,claim=NULL
                     WHERE order_id=? AND state IN ('watching','checking')""",
                  (now, job['order_id']))
        record_order_notice(c, job['order_id'], 'auto-expiry-paid',
                            '자동 파기 전에 수납 상태가 확인되어 파기를 중단했습니다. 납부 내역을 다시 확인합니다.',
                            now, identity=number, alerts=alerts)
        return
    elif retry and job['attempts'] <= len(BROWSER_RETRY_SECONDS):
        delay = BROWSER_RETRY_SECONDS[job['attempts'] - 1]
        _state(c, job, 'queued', now + delay)
        record_order_notice(c, job['order_id'], 'void-retry',
                            f'청구서 파기 전 연결이 중단되었습니다. {delay}초 후 재시도합니다.',
                            now, identity=f"{number}-{job['attempts']}", alerts=alerts)
        return
    else:
        state = 'review'
        message = (reason or '청구서 또는 취소 요청 정보를 확인할 수 없습니다.') + ' 결제선생에서 미납·파기 여부를 확인해 주세요.'
    _state(c, job, state)
    record_order_notice(c, job['order_id'], 'void-review', message, now, identity=number, alerts=alerts)


def _claim(database, now, details, alerts):
    with context.db(database) as c:
        if not c.execute("""SELECT 1 FROM card_invoice_voids WHERE deadline<=?
                            AND state IN ('queued','checking','voiding') LIMIT 1""", (now,)).fetchone():
            return
        c.execute('BEGIN IMMEDIATE')
        for job in c.execute("""SELECT * FROM card_invoice_voids WHERE state IN ('checking','voiding')
                               AND deadline<=?""", (now,)).fetchall():
            _failed(c, job, now, alerts, retry=True)
        if queue.delivery_busy(c) or queue.browser_busy(c, now):
            c.commit()
            return
        job = c.execute("""SELECT * FROM card_invoice_voids WHERE state='queued' AND deadline<=?
                           ORDER BY request_id LIMIT 1""", (now,)).fetchone()
        if not job:
            c.commit()
            return
        args = details(c, job['request_id'])
        if not args or not browser.void_requested():
            _failed(c, job, now, alerts)
            c.commit()
            return
        claim = secrets.token_hex(16)
        c.execute("""UPDATE card_invoice_voids SET state='checking',claim=?,attempts=attempts+1,
                     deadline=? WHERE request_id=?""",
                  (claim, now+BROWSER_FORM_LEASE_SECONDS, job['request_id']))
        c.commit()
        return claim, job['request_id'], args


def dispatch(database, clock, details, alerts):
    lease = _claim(database, clock(), details, alerts)
    if not lease:
        return False
    claim, number, args = lease

    def authorize():
        with context.db(database) as c:
            c.execute('BEGIN IMMEDIATE')
            if not browser.void_requested() or details(c, number) != args:
                return False
            now = clock()
            ok = c.execute("""UPDATE card_invoice_voids SET state='voiding',deadline=?
                              WHERE request_id=? AND claim=? AND state='checking' AND deadline>?""",
                           (now+BROWSER_RESULT_SECONDS+10, number, claim, now)).rowcount == 1
            c.commit()
            return ok

    success, retry, reason = False, False, ''
    try:
        success = attempts.void_isolated(*args, authorize=authorize) is True
    except browser.DeliveryRetryable:
        retry = True
    except browser.DeliveryBlocked as exc:
        reason = str(exc)
    except Exception:
        # Never copy raw browser failures (may include customer details).
        pass
    with context.db(database) as c:
        c.execute('BEGIN IMMEDIATE')
        job = c.execute("""SELECT * FROM card_invoice_voids WHERE request_id=? AND claim=?
                           AND state IN ('checking','voiding')""", (number, claim)).fetchone()
        if job:
            now = clock()
            if success and job['state'] == 'voiding' and details(c, number) == args:
                queue.close_cancelled_order(c, job['order_id'], number, now)
                _state(c, job, 'completed')
                cancel_notices.enqueue(c, job, now)
                alerts.append(invoice_notice_key('cancelled', job['order_id']))
            else:
                _failed(c, job, now, alerts, retry=retry, reason=reason)
        c.commit()
    return True
