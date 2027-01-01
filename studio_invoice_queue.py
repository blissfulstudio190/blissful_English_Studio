"""One durable invoice lane. Providers are never allowed to write payment state."""
import hmac
import secrets

import studio_request_context as context
import studio_invoice_cancel_notices as cancel_notices
import studio_payssam_browser as browser
from studio_invoice_timing import BROWSER_FORM_LEASE_SECONDS, BROWSER_RETRY_SECONDS
from studio_notification_state import invoice_notice_key, record_order_notice


# No attempt can come back from 'sending' to the pre-send lane.
_ACTIVE = "('offered','claimed','sending')"
ORDER_WINDOW = 30 * 60
# Leave room for every automatic attempt before the order window closes.
RESEND_MARGIN = 5 * 60
# A staff member must revalidate current unpaid status and the provider history.
MANUAL_WINDOW = 24 * 60 * 60
_OFFER_SECONDS = 30
_FORM_SECONDS = 90
_SEND_SECONDS = 90
_AFTER_SENT = 5
_RETRY_SECONDS = (30, 60, 120, 300)
_BROWSER_RETRY_SECONDS = BROWSER_RETRY_SECONDS
# Keep fallback jobs distinct from all historical Galaxy orders.
DEVICE_FALLBACK = 'macrodroid_fallback'

# The same phase policy drives checkout/history and both cancellation routes.
_PRE_SEND = frozenset(('queued', 'offered', 'claimed', 'failed', 'stopped'))
_AFTER_GRANT = frozenset(('sending', 'sent', 'review'))
_RESOLVABLE_CANCEL = _AFTER_GRANT - {'sending'}
_WATCH_PAYMENT = frozenset(('queued', 'offered', 'claimed', 'sending'))


def can_cancel(state):
    return state in _PRE_SEND


def can_cancel_without_request(state):
    """Manual or pre-send orders can be cancelled directly if unpaid."""
    return state is None or can_cancel(state)


def can_request_cancel(state):
    """An external invoice may exist. Verify its void before closing the order."""
    return state in _AFTER_GRANT


def can_resolve_cancel(state):
    """An in-flight final click cannot be resolved while its result is unknown."""
    return state in _RESOLVABLE_CANCEL


def stop_before_cancel(c, order_id, state):
    """Only a caller holding the order transaction can stop a pre-send job.

    A legacy or manual order has no job. The caller still checks unpaid status.
    """
    if state is None:
        return True
    if not can_cancel_without_request(state):
        return False
    result = c.execute("UPDATE card_invoice_jobs SET state='stopped',deadline=0 WHERE order_id=? AND state=?",
                       (order_id, state))
    return result.rowcount == 1


def student_checkout_fields(state, recipient_last4=None, *, unpaid=True, payment_state=None):
    """Return actions, not device progress; unpaid status also gates the UI."""
    fields = {'can_cancel_card': bool(unpaid and can_cancel_without_request(state)),
              'can_request_card_cancel': bool(unpaid and can_request_cancel(state))}
    if state:
        checking = (state == 'sent' and payment_state in ('watching', 'checking')
                    and browser.payment_requested())
        fields.update(invoice_auto=True,
                      watch_payment=bool(unpaid and (state in _WATCH_PAYMENT or checking)))
        if recipient_last4:
            fields['invoice_phone_last4'] = recipient_last4
    return fields


def install(c):
    c.execute("""CREATE TABLE IF NOT EXISTS card_invoice_jobs(
        order_id TEXT PRIMARY KEY, binding TEXT NOT NULL UNIQUE, created REAL NOT NULL,
        state TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
        delivery TEXT UNIQUE, claim TEXT, deadline REAL NOT NULL DEFAULT 0, sent_at REAL)""")
    columns = {row[1] for row in c.execute('PRAGMA table_info(card_invoice_jobs)')}
    if 'recipient_phone' not in columns:
        c.execute('ALTER TABLE card_invoice_jobs ADD COLUMN recipient_phone TEXT')
    if 'provider' not in columns:
        c.execute("ALTER TABLE card_invoice_jobs ADD COLUMN provider TEXT NOT NULL DEFAULT 'macrodroid'")
    if 'invoice_code' not in columns:
        c.execute('ALTER TABLE card_invoice_jobs ADD COLUMN invoice_code TEXT')
    if 'resends' not in columns:
        c.execute('ALTER TABLE card_invoice_jobs ADD COLUMN resends INTEGER NOT NULL DEFAULT 0')
    c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS card_invoice_code
                 ON card_invoice_jobs(invoice_code) WHERE invoice_code IS NOT NULL""")
    c.execute("""CREATE TABLE IF NOT EXISTS card_invoice_payments(
                 order_id TEXT PRIMARY KEY, state TEXT NOT NULL DEFAULT 'watching',
                 deadline REAL NOT NULL, claim TEXT, failures INTEGER NOT NULL DEFAULT 0,
                 proof TEXT UNIQUE)""")
    c.execute("CREATE INDEX IF NOT EXISTS invoice_payment_due ON card_invoice_payments(state,deadline)")
    c.execute("""CREATE TRIGGER IF NOT EXISTS stop_closed_invoice_payment AFTER UPDATE OF status ON pass_orders
                 WHEN OLD.status='card_pending' AND NEW.status!='card_pending'
                 BEGIN UPDATE card_invoice_payments SET state='stopped',claim=NULL,deadline=0
                     WHERE order_id=OLD.id AND state IN ('watching','checking'); END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS clear_deleted_invoice_payment AFTER DELETE ON card_invoice_jobs
                 BEGIN DELETE FROM card_invoice_payments WHERE order_id=OLD.order_id; END""")
    # Separate from delivery so a late delivery receipt cannot reset a void.
    c.execute("""CREATE TABLE IF NOT EXISTS card_invoice_voids(
                 request_id INTEGER PRIMARY KEY, order_id TEXT NOT NULL,
                 state TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
                 deadline REAL NOT NULL DEFAULT 0, claim TEXT)""")
    if 'automatic' not in {row[1] for row in c.execute('PRAGMA table_info(card_invoice_voids)')}:
        c.execute("ALTER TABLE card_invoice_voids ADD COLUMN automatic INTEGER NOT NULL DEFAULT 0")
    c.execute("CREATE INDEX IF NOT EXISTS invoice_void_order ON card_invoice_voids(order_id)")
    c.execute("CREATE INDEX IF NOT EXISTS invoice_void_due ON card_invoice_voids(state,deadline)")
    cancel_notices.install(c)
    c.execute("""CREATE TRIGGER IF NOT EXISTS clear_deleted_invoice_void AFTER DELETE ON card_invoice_jobs
                 BEGIN DELETE FROM card_invoice_voids WHERE order_id=OLD.order_id; END""")
    c.execute(f"""CREATE UNIQUE INDEX IF NOT EXISTS card_invoice_one_phone
                  ON card_invoice_jobs((1)) WHERE state IN {_ACTIVE}""")
    c.execute("CREATE INDEX IF NOT EXISTS card_invoice_sent ON card_invoice_jobs(sent_at) WHERE sent_at IS NOT NULL")
    c.execute("CREATE INDEX IF NOT EXISTS card_invoice_pending ON card_invoice_jobs(state,created)")
    c.execute("""CREATE TRIGGER IF NOT EXISTS clear_deleted_card_invoice AFTER DELETE ON pass_orders
                 BEGIN DELETE FROM card_invoice_jobs WHERE order_id=OLD.id; END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS clear_invoice_delay_on_close AFTER UPDATE OF status ON pass_orders
                 WHEN OLD.status='card_pending' AND NEW.status!='card_pending'
                 BEGIN DELETE FROM teacher_notice_events WHERE id='system_error:invoice:retry:'||OLD.id; END""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS clear_invoice_delay_on_delete AFTER DELETE ON card_invoice_jobs
                 BEGIN DELETE FROM teacher_notice_events WHERE id='system_error:invoice:retry:'||OLD.order_id; END""")
    # Commit cancellation notice with the order status, including when the
    # web process restarts before sending its response.
    c.execute("""CREATE TRIGGER IF NOT EXISTS card_order_cancel_notice
        AFTER UPDATE OF status ON pass_orders
        WHEN OLD.status='card_pending' AND NEW.status='card_cancelled'
        BEGIN
            INSERT OR IGNORE INTO teacher_notice_events(id,kind,owner,detail,created) VALUES(
                'system_error:invoice:cancelled:'||OLD.id, 'system_error', '',
                COALESCE(NEW.display_number||' · ', '')||'카드 주문이 취소되었습니다. 추가 발송하지 마세요.',
                (julianday('now') - 2440587.5) * 86400);
        END""")
    c.execute("""CREATE TABLE IF NOT EXISTS card_invoice_capacity(
        id INTEGER PRIMARY KEY CHECK(id=1), low INTEGER NOT NULL)""")


def enqueue(c, order_id, binding, created, recipient_phone, *, provider='macrodroid', invoice_code=None):
    if provider not in ('macrodroid', 'playwright', DEVICE_FALLBACK):
        raise ValueError('Unknown invoice provider.')
    c.execute("""INSERT INTO card_invoice_jobs(order_id,binding,created,recipient_phone,provider,invoice_code)
                 VALUES(?,?,?,?,?,?)""", (order_id, binding, created, recipient_phone, provider, invoice_code))


def void_busy(c, now):
    return c.execute("""SELECT 1 FROM card_invoice_voids WHERE state IN ('checking','voiding')
                        AND deadline>? LIMIT 1""", (now,)).fetchone() is not None


def browser_busy(c, now):
    return void_busy(c, now) or c.execute("""SELECT 1 FROM card_invoice_payments
        WHERE state='checking' AND deadline>? LIMIT 1""", (now,)).fetchone() is not None


def delivery_busy(c):
    return c.execute(f"SELECT 1 FROM card_invoice_jobs WHERE state IN {_ACTIVE}").fetchone() is not None


def close_cancelled_order(c, ident, request_id, now):
    """Caller holds the order lock and has verified the provider and unpaid order."""
    c.execute("UPDATE pass_orders SET status='card_cancelled',remaining=0 WHERE id=?", (ident,))
    c.execute("DELETE FROM teacher_notice_events WHERE id=?", (invoice_notice_key('review', ident),))
    c.execute("UPDATE pass_order_requests SET state='completed',resolved=? WHERE id=?", (now, request_id))


def _alert(c, job, category, message, now, alerts=None):
    return record_order_notice(c, job['order_id'], category, message, now, alerts=alerts)


def _delayed(c, job, now, alerts):
    _alert(c, job, 'retry', '청구서 자동 발송이 지연되고 있어요. 자동으로 다시 시도하니 수동 발송은 잠시 기다려 주세요.', now, alerts)


def record_configuration_failure(c, order_id, now, *, alerts=None):
    _alert(c, {'order_id': order_id}, 'configuration',
           '자동 청구서 설정 또는 수신 정보 오류로 수동 발송이 필요합니다.', now, alerts)


def recover_pending(database, now, *, alerts=None):
    """Report existing work on worker startup without stealing live leases."""
    with context.db(database) as c:
        c.execute('BEGIN IMMEDIATE')
        for job in c.execute(f"""SELECT * FROM card_invoice_jobs WHERE (provider='playwright'
                            AND (state='queued' OR state IN {_ACTIVE}))
                            OR (provider=? AND (state='queued' OR state IN {_ACTIVE}))
                            OR (provider='manual' AND state='sending')""", (DEVICE_FALLBACK,)).fetchall():
            message = ('서버 재시작 후 미처리 청구서를 확인했습니다. 최종 발송 승인 여부와 주문 상태를 확인하여 안전하게 복구합니다.'
                       if job['state'] != 'sending' else
                       '서버 재시작 후 발송 승인된 청구서를 확인했습니다. 결과가 불확실하면 자동 재발송하지 않습니다.')
            _alert(c, job, 'recovery', message, now, alerts)
        c.commit()


def _switch_to_device(c, job, now, alerts, reason):
    """Hand a job to the phone only while no final click was ever granted.

    The caller revalidated the unpaid order inside this write transaction. Never
    promote historical failures, granted work, or a job already on the phone.
    """
    if not (job['provider'] == 'playwright' and job['state'] in ('offered', 'claimed')
            and job['invoice_code'] and job['sent_at'] is None
            and now < job['created'] + ORDER_WINDOW):
        return False
    _clear_delay(c, job)
    c.execute("""UPDATE card_invoice_jobs SET provider=?,state='queued',attempts=0,
                 claim=NULL,delivery=NULL,deadline=? WHERE order_id=?""",
              (DEVICE_FALLBACK, now, job['order_id']))
    _alert(c, job, 'device-fallback',
           f'{reason} 전용폰 대체 발송을 시작합니다. 별도 발송하지 마세요.', now, alerts)
    return True


def _browser_retry(c, job, now, alerts, failure_message=None, *, fallback_enabled=False):
    """Only a pre-authorization lease may be released for a bounded retry."""
    attempt = job['attempts']
    if not 1 <= attempt <= len(_BROWSER_RETRY_SECONDS):
        if (fallback_enabled and attempt == len(_BROWSER_RETRY_SECONDS) + 1
                and _switch_to_device(c, job, now, alerts,
                                      'Playwright 최초 발송 및 재시도 3회 실패(최종 발송 승인 전).')):
            return
        _finish(c, job, 'failed', now, alerts,
                failure_message='청구서 최초 발송 및 재시도 3회 실패. ' +
                                (failure_message or '관리자 확인이 필요합니다.'))
        return
    delay = _BROWSER_RETRY_SECONDS[attempt - 1]
    due = now + delay
    if due >= job['created'] + ORDER_WINDOW:
        if fallback_enabled and _switch_to_device(c, job, now, alerts, '재시도 가능 시간이 부족합니다.'):
            return
        _finish(c, job, 'failed', now, alerts,
                failure_message='청구서 재시도 가능 시간이 만료되었습니다. 관리자 확인이 필요합니다.')
        return
    reason = failure_message or '일시적인 처리 오류'
    phase = '최초 발송 실패' if attempt == 1 else f'재시도 {attempt - 1}/3 실패'
    _alert(c, job, f'browser-retry-{attempt}',
           f'{phase} · {reason} · {delay}초 후 재시도 {attempt}/3 예정. 수동 발송은 잠시 기다려 주세요.',
           now, alerts)
    c.execute("""UPDATE card_invoice_jobs SET state='queued', claim=NULL, delivery=NULL,
                 deadline=? WHERE order_id=?""", (due, job['order_id']))


def _clear_delay(c, job):
    c.execute("DELETE FROM teacher_notice_events WHERE id=?", (invoice_notice_key('retry', job['order_id']),))


def _capacity(c, job, low, now, alerts=None):
    last = c.execute("SELECT low FROM card_invoice_capacity WHERE id=1").fetchone()
    if low and not (last and last['low']):
        _alert(c, job, 'points', '발송 가능 건수가 10건 이하입니다. 결제선생에서 쌤포인트를 확인해 주세요.', now, alerts)
    c.execute("INSERT OR REPLACE INTO card_invoice_capacity VALUES(1,?)", (int(low),))


def _finish(c, job, state, now, alerts=None, *, failure_message=None):
    if state == 'mismatch':
        state = 'failed'
        failure_message = '주문 금액·연락처 또는 회원 정보 불일치로 청구서 발송을 중단했습니다.'
    _clear_delay(c, job)
    c.execute("UPDATE card_invoice_jobs SET state=?, deadline=0 WHERE order_id=?", (state, job['order_id']))
    if state == 'review':
        _alert(c, job, state, '청구서 발송 여부가 불확실합니다. 재발송 전에 결제선생 발송 내역을 확인해 주세요.', now, alerts)
    elif state == 'failed':
        message = failure_message or '청구서 자동 발송을 완료하지 못했습니다. 주문 및 발송 설정을 확인해 주세요.'
        if job['provider'] == DEVICE_FALLBACK:
            message = '전용폰 대체 발송 실패 · ' + message
        _alert(c, job, state, message, now, alerts)


def _next(c, now, eligible, alerts=None, *, provider='macrodroid', fallback_enabled=False, selected=None):
    active = c.execute(f"SELECT * FROM card_invoice_jobs WHERE state IN {_ACTIVE}").fetchone()
    if active:
        if active['deadline'] > now:
            return
        if active['state'] == 'sending':
            _finish(c, active, 'review', now, alerts)
        elif active['provider'] == 'playwright':
            status = eligible(c, active, now)
            if status == 'valid':
                _browser_retry(c, active, now, alerts,
                               '이전 청구서 작업이 중단되어 복구했습니다.',
                               fallback_enabled=fallback_enabled and provider == 'playwright')
            else:
                _finish(c, active, status, now, alerts)
        elif active['provider'] == DEVICE_FALLBACK:
            # One Galaxy attempt. If it did not acquire a final grant, stop and
            # allow verified staff recovery; if it did, the sending branch above
            # owns uncertain-result handling. Never switch back to Playwright.
            status = eligible(c, active, now)
            _finish(c, active, 'failed' if status == 'valid' else status, now, alerts,
                    failure_message='전용폰 응답 시간이 만료되었습니다. 발송 내역을 확인해 주세요.')
        else:
            if now < active['created'] + ORDER_WINDOW and eligible(c, active, now) == 'valid':
                _delayed(c, active, now, alerts)
            # During backoff the phone is free. Revoke stale device credentials and
            # use the queued deadline as the next eligible time across restarts.
            interval = _RETRY_SECONDS[min(active['attempts'], len(_RETRY_SECONDS)) - 1]
            lease = _OFFER_SECONDS if active['state'] == 'offered' else _FORM_SECONDS
            due = min(active['deadline'] + max(0, interval - lease), active['created'] + ORDER_WINDOW)
            c.execute("""UPDATE card_invoice_jobs SET state='queued', claim=NULL, delivery=NULL,
                         deadline=? WHERE order_id=?""", (due, active['order_id']))
    # Retire expired jobs before offering the phone. Serve new orders already
    # waiting ahead of a retry that only just became due.
    for job in c.execute("""SELECT * FROM card_invoice_jobs WHERE state='queued' AND deadline<=?
                             AND (provider IN (?,?) OR created<=?)
                             ORDER BY created<=? DESC, max(created,deadline),rowid""",
                         (now, provider, DEVICE_FALLBACK, now-ORDER_WINDOW, now-ORDER_WINDOW)):
        state = eligible(c, job, now)
        if state != 'valid':
            _finish(c, job, state, now, alerts)
            continue
        if job['provider'] != provider and not (
                job['provider'] == DEVICE_FALLBACK and provider == 'playwright' and fallback_enabled):
            _finish(c, job, 'failed', now, alerts)
            continue
        # Rotate the opaque webhook value. Delayed alerts cannot claim the next attempt.
        delivery = secrets.token_hex(16)
        c.execute("""UPDATE card_invoice_jobs SET state='offered', attempts=attempts+1,
                     delivery=?, deadline=? WHERE order_id=?""", (delivery, min(now+_OFFER_SECONDS, job['created']+ORDER_WINDOW), job['order_id']))
        if selected is not None:
            selected.append(job['provider'])
        return delivery


def _remaining_cooldown(c, now):
    last = c.execute("SELECT MAX(sent_at) FROM card_invoice_jobs WHERE sent_at IS NOT NULL").fetchone()[0]
    return max(0, last + _AFTER_SENT - now) if last is not None else 0


def manual_fallback_job(c, order_id, now):
    """Only a terminal pre-grant Playwright/new fallback failure may recover."""
    return c.execute("""SELECT * FROM card_invoice_jobs
        WHERE order_id=? AND (provider='playwright' OR (provider=? AND invoice_code IS NOT NULL))
          AND state='failed' AND sent_at IS NULL AND created BETWEEN ? AND ?""",
        (order_id, DEVICE_FALLBACK, now - MANUAL_WINDOW, now)).fetchone()


def resendable_job(c, order_id, now):
    """One more automatic round after a failure that never reached the final click.

    'failed' is only entered before a grant. A sent, uncertain or staff-sent invoice
    is in another state or provider, so it can never be sent twice from here.
    """
    return c.execute("""SELECT * FROM card_invoice_jobs
        WHERE order_id=? AND state='failed' AND sent_at IS NULL AND resends=0
          AND invoice_code IS NOT NULL AND provider<>'manual' AND created BETWEEN ? AND ?""",
        (order_id, now - ORDER_WINDOW + RESEND_MARGIN, now)).fetchone()


def resend(c, order_id, now, eligible, provider):
    """The caller holds the write transaction and has checked the order's owner."""
    job = resendable_job(c, order_id, now)
    if not job or eligible(c, job, now) != 'valid':
        return False
    # A second failure must alert the administrator again.
    for category in ('failed', 'device-fallback', 'device-fallback-wait',
                     *(f'browser-retry-{n}' for n in range(1, len(_BROWSER_RETRY_SECONDS) + 1))):
        c.execute('DELETE FROM teacher_notice_events WHERE id=?', (invoice_notice_key(category, order_id),))
    c.execute("""UPDATE card_invoice_jobs SET state='queued',provider=?,attempts=0,resends=1,
                 claim=NULL,delivery=NULL,deadline=0 WHERE order_id=?""", (provider, order_id))
    _alert(c, job, 'student-resend', '학생 요청으로 청구서를 자동으로 다시 보냅니다. 별도 발송하지 마세요.', now)
    return True


def _grant(c, job, now):
    # All providers commit this irreversible phase before allowing a final click.
    c.execute("UPDATE card_invoice_jobs SET state='sending',deadline=? WHERE order_id=?",
              (now+_SEND_SECONDS, job['order_id']))


def grant_manual(c, order_id, binding, now, eligible, *, alerts=None):
    """One-shot, exclusive fallback. The caller has verified external non-delivery.

    Re-read the order and its preview binding inside the same write transaction.
    A lost grant response is an uncertain result, never another grant.
    """
    c.execute('BEGIN IMMEDIATE')
    job = manual_fallback_job(c, order_id, now)
    if (not job or not hmac.compare_digest(job['binding'], binding)
            or eligible(c, job, now) != 'valid'
            or delivery_busy(c) or browser_busy(c, now)
            or _remaining_cooldown(c, now)):
        c.rollback()
        return
    delivery, claim = secrets.token_hex(16), secrets.token_hex(16)
    c.execute("""UPDATE card_invoice_jobs SET provider='manual',delivery=?,claim=?
                 WHERE order_id=?""", (delivery, claim, order_id))
    _grant(c, job, now)
    _alert(c, job, 'manual-granted',
           '미발송 내역 확인 후 직접 발송을 시작했습니다. 다른 발송은 하지 마세요.', now, alerts)
    c.commit()
    return delivery, claim, now + _SEND_SECONDS


def dispatch(database, now, eligible, notify, *, alerts=None, provider='macrodroid', fallback_notify=None):
    selected = []
    with context.db(database) as c:
        # Avoid taking a write lock on every idle tick.
        if not c.execute(f"""SELECT 1 FROM card_invoice_jobs WHERE deadline<=?
                          AND (state IN {_ACTIVE} OR (state='queued' AND (provider IN (?,?) OR created<=?))) LIMIT 1""",
                         (now, provider, DEVICE_FALLBACK, now-ORDER_WINDOW)).fetchone():
            return
        c.execute('BEGIN IMMEDIATE')
        # All workers must respect the same gap, including a new order or restart
        # immediately after a confirmation. A duplicate receipt never moves sent_at.
        if browser_busy(c, now):
            return
        cooldown = _remaining_cooldown(c, now)
        if cooldown:
            return cooldown
        delivery = _next(c, now, eligible, alerts, provider=provider,
                         fallback_enabled=fallback_notify is not None, selected=selected)
        c.commit()
    if delivery:
        # HTTP failure may still mean delivered. Let the lease expire before retrying.
        sender = fallback_notify if selected == [DEVICE_FALLBACK] else notify
        if sender(delivery) is False:
            # A claim or cancellation may have won the race while the network call ran.
            with context.db(database) as c:
                c.execute('BEGIN IMMEDIATE')
                job = c.execute("SELECT * FROM card_invoice_jobs WHERE delivery=? AND state='offered'",
                                (delivery,)).fetchone()
                if job and eligible(c, job, now) == 'valid':
                    if job['provider'] == DEVICE_FALLBACK:
                        _alert(c, job, 'device-fallback-wait',
                               '전용폰 연결 응답을 확인할 수 없습니다. 기존 발송 승인 여부를 확인할 때까지 별도 발송하지 마세요.',
                               now, alerts)
                    else:
                        _delayed(c, job, now, alerts)
                c.commit()


def _record_sent(c, job, now, alerts):
    """Record a confirmed receipt once, independent of the delivery operator."""
    state = job['state']
    if state == 'sent':
        return True
    if state not in ('sending', 'review'):
        return
    _clear_delay(c, job)
    c.execute("UPDATE card_invoice_jobs SET state='sent',sent_at=?,deadline=0 WHERE order_id=?",
              (now, job['order_id']))
    if job['invoice_code'] and browser.payment_requested():
        c.execute("""INSERT INTO card_invoice_payments(order_id,deadline) VALUES(?,?)
                     ON CONFLICT(order_id) DO NOTHING""", (job['order_id'], now + 15))
    c.execute("DELETE FROM teacher_notice_events WHERE id=?", (invoice_notice_key('review', job['order_id']),))
    if job['provider'] == DEVICE_FALLBACK:
        started = c.execute("SELECT created FROM teacher_notice_events WHERE id=?",
                            (invoice_notice_key('device-fallback', job['order_id']),)).fetchone()
        elapsed = max(0, int(now - (started['created'] if started else job['created'])))
        _alert(c, job, 'device-fallback-success',
               f'전용폰 대체 청구서 발송 완료 · Playwright 최종 실패 후 {elapsed//60}분 {elapsed%60}초. 추가 발송하지 마세요.',
               now, alerts)
    if job['provider'] == 'manual':
        failure = c.execute("SELECT created FROM teacher_notice_events WHERE id=?",
                            (invoice_notice_key('failed', job['order_id']),)).fetchone()
        elapsed = max(0, int(now - (failure['created'] if failure else job['created'])))
        _alert(c, job, 'manual-success',
               f'미발송 확인 후 직접 청구서를 발송했습니다. {"최종 실패" if failure else "주문"} 후 {elapsed//60}분 {elapsed%60}초. 추가 발송하지 마세요.',
               now, alerts)
    if job['provider'] == 'playwright' and job['attempts'] > 1:
        _alert(c, job, 'retry-success', f"청구서 재시도 {job['attempts'] - 1}/3 성공. 추가 발송하지 마세요.", now, alerts)
    c.commit()
    return True


def transition(c, event, delivery, claim, now, eligible, *, alerts=None, provider='macrodroid',
               failure_message=None, fallback_enabled=False):
    """Reject duplicate claims and grants. A late success can resolve 'review'."""
    c.execute('BEGIN IMMEDIATE')
    job = c.execute("SELECT * FROM card_invoice_jobs WHERE delivery=?", (delivery,)).fetchone()
    if not job or job['provider'] != provider:
        return
    state = job['state']
    if event == 'claim':
        if state != 'offered' or job['deadline'] <= now:
            return
        claim = secrets.token_hex(16)
    elif not job['claim'] or not hmac.compare_digest(job['claim'].encode(), claim.encode()):
        return
    if event == 'sent':
        return _record_sent(c, job, now, alerts)
    # Only explicitly transient errors before the final grant may retry.
    # A stale claim may have been recovered by another worker; never reuse it.
    if event == 'retry':
        if job['provider'] != 'playwright' or state != 'claimed':
            return
        status = eligible(c, job, now)
        if status == 'valid':
            _browser_retry(c, job, now, alerts, failure_message, fallback_enabled=fallback_enabled)
        else:
            _finish(c, job, status, now, alerts)
        c.commit()
        return True
    # Terminal validation failures and uncertain results require operator review.
    if event in ('failed', 'review'):
        if event == 'review' and state == 'review' and provider == 'manual':
            c.commit()
            return True
        expected = 'sending' if event == 'review' else 'claimed'
        if state != expected:
            return
        # 'claimed' proves that no final click was granted. Everything the phone
        # could still deliver goes there; after a grant only staff may decide.
        if (event == 'failed' and fallback_enabled and failure_message != browser.NO_POINTS
                and eligible(c, job, now) == 'valid'
                and _switch_to_device(c, job, now, alerts,
                                      failure_message or '청구서 자동 발송을 완료하지 못했습니다.')):
            c.commit()
            return True
        _finish(c, job, event, now, alerts, failure_message=failure_message)
        c.commit()
        return True
    if event != 'claim' and (state != 'claimed' or job['deadline'] <= now):
        return
    status = eligible(c, job, now)
    if status != 'valid':
        _finish(c, job, status, now, alerts)
        c.commit()
        return
    if event == 'claim':
        lease = BROWSER_FORM_LEASE_SECONDS if provider == 'playwright' else _FORM_SECONDS
        c.execute("UPDATE card_invoice_jobs SET state='claimed',claim=?,deadline=? WHERE order_id=?",
                  (claim, min(now+lease, job['created']+ORDER_WINDOW), job['order_id']))
    elif event == 'authorize':
        # Commit BEFORE replying. A lost response must never grant a second click.
        _grant(c, job, now)
    elif event in ('low', 'sufficient'):
        _capacity(c, job, event == 'low', now, alerts)
    else:
        return
    c.commit()
    return claim if event == 'claim' else True
