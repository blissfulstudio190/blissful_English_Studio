"""One durable invoice lane. Providers are never allowed to write payment state."""
import hmac
import secrets

import studio_request_context as context


# No attempt can come back from 'sending' to the pre-send lane.
_ACTIVE = "('offered','claimed','sending')"
ORDER_WINDOW = 30 * 60
_OFFER_SECONDS = 30
_FORM_SECONDS = 90
_SEND_SECONDS = 90
_AFTER_SENT = 5
_RETRY_SECONDS = (30, 60, 120, 300)


def can_cancel(state):
    return state in ('queued', 'offered', 'claimed', 'failed', 'stopped')


def student_checkout_fields(state, recipient_last4=None):
    """Students need payment instructions and controls, never device progress."""
    if not state:
        return {}
    return {'invoice_auto': True, 'can_cancel_card': can_cancel(state),
            **({'invoice_phone_last4': recipient_last4} if recipient_last4 else {}),
            'watch_payment': state in ('queued', 'offered', 'claimed', 'sending')}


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
    c.execute("""CREATE TABLE IF NOT EXISTS card_invoice_capacity(
        id INTEGER PRIMARY KEY CHECK(id=1), low INTEGER NOT NULL)""")


def enqueue(c, order_id, binding, created, recipient_phone, *, provider='macrodroid'):
    if provider not in ('macrodroid', 'playwright'):
        raise ValueError('Unknown invoice provider.')
    c.execute("INSERT INTO card_invoice_jobs(order_id,binding,created,recipient_phone,provider) VALUES(?,?,?,?,?)",
              (order_id, binding, created, recipient_phone, provider))


def _alert(c, job, category, message, now, alerts=None):
    order = c.execute('SELECT display_number FROM pass_orders WHERE id=?', (job['order_id'],)).fetchone()
    number = order and order['display_number']
    detail = f'{number} · {message}' if number else message
    key = f"system_error:invoice:{category}:{job['order_id']}"
    inserted = c.execute('INSERT OR IGNORE INTO teacher_notice_events VALUES(?,?,?,?,?)',
              (key, 'system_error', '', detail, now))
    if inserted.rowcount and alerts is not None:
        alerts.append(key)


def _delayed(c, job, now, alerts):
    _alert(c, job, 'retry', '청구서 자동 발송이 지연되고 있어요. 자동으로 다시 시도하니 수동 발송은 잠시 기다려 주세요.', now, alerts)


def _clear_delay(c, job):
    c.execute("DELETE FROM teacher_notice_events WHERE id=?", ('system_error:invoice:retry:'+job['order_id'],))


def _capacity(c, job, low, now, alerts=None):
    last = c.execute("SELECT low FROM card_invoice_capacity WHERE id=1").fetchone()
    if low and not (last and last['low']):
        _alert(c, job, 'points', '발송 가능 건수가 10건 이하입니다. 결제선생에서 쌤포인트를 확인해 주세요.', now, alerts)
    c.execute("INSERT OR REPLACE INTO card_invoice_capacity VALUES(1,?)", (int(low),))


def _finish(c, job, state, now, alerts=None, *, failure_message=None):
    _clear_delay(c, job)
    c.execute("UPDATE card_invoice_jobs SET state=?, deadline=0 WHERE order_id=?", (state, job['order_id']))
    if state == 'review':
        _alert(c, job, state, '청구서 발송 여부가 불확실합니다. 재발송 전에 결제선생 발송 내역을 확인해 주세요.', now, alerts)
    elif state == 'failed':
        _alert(c, job, state, failure_message or '청구서 자동 발송을 완료하지 못했습니다. 주문 및 발송 설정을 확인해 주세요.', now, alerts)


def _next(c, now, eligible, alerts=None, *, provider='macrodroid'):
    active = c.execute(f"SELECT * FROM card_invoice_jobs WHERE state IN {_ACTIVE}").fetchone()
    if active:
        if active['deadline'] > now:
            return
        if active['state'] == 'sending':
            _finish(c, active, 'review', now, alerts)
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
                             AND (provider=? OR created<=?)
                             ORDER BY created<=? DESC, max(created,deadline),rowid""", (now, provider, now-ORDER_WINDOW, now-ORDER_WINDOW)):
        state = eligible(c, job, now)
        if state != 'valid':
            _finish(c, job, state, now, alerts)
            continue
        if job['provider'] != provider:
            _finish(c, job, 'failed', now, alerts)
            continue
        # Rotate the opaque webhook value. Delayed alerts cannot claim the next attempt.
        delivery = secrets.token_hex(16)
        c.execute("""UPDATE card_invoice_jobs SET state='offered', attempts=attempts+1,
                     delivery=?, deadline=? WHERE order_id=?""", (delivery, min(now+_OFFER_SECONDS, job['created']+ORDER_WINDOW), job['order_id']))
        return delivery


def dispatch(database, now, eligible, notify, *, alerts=None, provider='macrodroid'):
    with context.db(database) as c:
        # Avoid taking a write lock on every idle tick.
        if not c.execute(f"""SELECT 1 FROM card_invoice_jobs WHERE deadline<=?
                          AND (state IN {_ACTIVE} OR (state='queued' AND (provider=? OR created<=?))) LIMIT 1""", (now, provider, now-ORDER_WINDOW)).fetchone():
            return
        c.execute('BEGIN IMMEDIATE')
        # All workers must respect the same gap, including a new order or restart
        # immediately after a confirmation. A duplicate receipt never moves sent_at.
        last = c.execute("SELECT MAX(sent_at) FROM card_invoice_jobs WHERE sent_at IS NOT NULL").fetchone()[0]
        if last is not None and last + _AFTER_SENT > now:
            return last + _AFTER_SENT - now
        delivery = _next(c, now, eligible, alerts, provider=provider)
        c.commit()
    if delivery:
        # HTTP failure may still mean delivered. Let the lease expire before retrying.
        if notify(delivery) is False:
            # A claim or cancellation may have won the race while the network call ran.
            with context.db(database) as c:
                c.execute('BEGIN IMMEDIATE')
                job = c.execute("SELECT * FROM card_invoice_jobs WHERE delivery=? AND state='offered'",
                                (delivery,)).fetchone()
                if job and eligible(c, job, now) == 'valid':
                    _delayed(c, job, now, alerts)
                c.commit()


def transition(c, event, delivery, claim, now, eligible, *, alerts=None, provider='macrodroid', failure_message=None):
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
        if state == 'sent':
            return True
        if state not in ('sending', 'review'):
            return
        _clear_delay(c, job)
        c.execute("UPDATE card_invoice_jobs SET state='sent',sent_at=?,deadline=0 WHERE order_id=?",
                  (now, job['order_id']))
        c.execute("DELETE FROM teacher_notice_events WHERE id=?", ('system_error:invoice:review:'+job['order_id'],))
        c.commit()
        return True
    # Server-side browser errors are terminal for this attempt. Once a final
    # click was authorized, only review or a verified success can follow.
    if event in ('failed', 'review'):
        expected = 'sending' if event == 'review' else 'claimed'
        if state != expected:
            return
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
        c.execute("UPDATE card_invoice_jobs SET state='claimed',claim=?,deadline=? WHERE order_id=?",
                  (claim, min(now+_FORM_SECONDS, job['created']+ORDER_WINDOW), job['order_id']))
    elif event == 'authorize':
        # Commit BEFORE replying. A lost response must never grant a second click.
        c.execute("UPDATE card_invoice_jobs SET state='sending',deadline=? WHERE order_id=?",
                  (now+_SEND_SECONDS, job['order_id']))
    elif event in ('low', 'sufficient'):
        _capacity(c, job, event == 'low', now, alerts)
    else:
        return
    c.commit()
    return claim if event == 'claim' else True
