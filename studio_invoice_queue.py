"""One durable Galaxy lane. The device is never allowed to write payment state."""
import hmac
import secrets

import studio_request_context as context


# No attempt can come back from 'sending' to the pre-send lane.
_ACTIVE = "('offered','claimed','sending')"
_MAX_ATTEMPTS = 3


def can_cancel(state):
    return state in ('queued', 'offered', 'claimed', 'failed', 'stopped')


def student_checkout_fields(state):
    """Students need payment instructions and controls, never device progress."""
    if not state:
        return {}
    return {'invoice_auto': True, 'can_cancel_card': can_cancel(state),
            'watch_payment': state in ('queued', 'offered', 'claimed', 'sending')}


def install(c):
    c.execute("""CREATE TABLE IF NOT EXISTS card_invoice_jobs(
        order_id TEXT PRIMARY KEY, binding TEXT NOT NULL UNIQUE, created REAL NOT NULL,
        state TEXT NOT NULL DEFAULT 'queued', attempts INTEGER NOT NULL DEFAULT 0,
        delivery TEXT UNIQUE, claim TEXT, deadline REAL NOT NULL DEFAULT 0, sent_at REAL)""")
    c.execute(f"""CREATE UNIQUE INDEX IF NOT EXISTS card_invoice_one_phone
                  ON card_invoice_jobs((1)) WHERE state IN {_ACTIVE}""")
    c.execute("CREATE INDEX IF NOT EXISTS card_invoice_pending ON card_invoice_jobs(state,created)")
    c.execute("""CREATE TRIGGER IF NOT EXISTS clear_deleted_card_invoice AFTER DELETE ON pass_orders
                 BEGIN DELETE FROM card_invoice_jobs WHERE order_id=OLD.id; END""")
    c.execute("""CREATE TABLE IF NOT EXISTS card_invoice_capacity(
        id INTEGER PRIMARY KEY CHECK(id=1), low INTEGER NOT NULL)""")


def enqueue(c, order_id, binding, created):
    c.execute("INSERT INTO card_invoice_jobs(order_id,binding,created) VALUES(?,?,?)",
              (order_id, binding, created))


def _alert(c, job, category, message, now):
    order = c.execute('SELECT display_number FROM pass_orders WHERE id=?', (job['order_id'],)).fetchone()
    number = order and order['display_number']
    detail = f'{number} · {message}' if number else message
    key = f"system_error:invoice:{category}:{job['order_id']}"
    c.execute('INSERT OR IGNORE INTO teacher_notice_events VALUES(?,?,?,?,?)',
              (key, 'system_error', '', detail, now))


def _capacity(c, job, low, now):
    last = c.execute("SELECT low FROM card_invoice_capacity WHERE id=1").fetchone()
    if low and not (last and last['low']):
        _alert(c, job, 'points', '발송 가능 건수가 10건 이하입니다. 결제선생에서 쌤포인트를 확인해 주세요.', now)
    c.execute("INSERT OR REPLACE INTO card_invoice_capacity VALUES(1,?)", (int(low),))


def _finish(c, job, state, now):
    c.execute("UPDATE card_invoice_jobs SET state=?, deadline=0 WHERE order_id=?", (state, job['order_id']))
    if state == 'review':
        _alert(c, job, state, '청구서 발송 여부가 불확실합니다. 재발송 전에 결제선생 발송 내역을 확인해 주세요.', now)
    elif state == 'failed':
        _alert(c, job, state, '청구서 자동 발송을 완료하지 못했습니다. 주문과 갤럭시를 확인해 주세요.', now)


def _next(c, now, eligible):
    active = c.execute(f"SELECT * FROM card_invoice_jobs WHERE state IN {_ACTIVE}").fetchone()
    if active:
        if active['deadline'] > now:
            return
        if active['state'] == 'sending':
            _finish(c, active, 'review', now)
        elif active['attempts'] >= _MAX_ATTEMPTS:
            _finish(c, active, 'stopped' if eligible(c, active, now) == 'stopped' else 'failed', now)
        else:
            c.execute("UPDATE card_invoice_jobs SET state='queued', claim=NULL, delivery=NULL WHERE order_id=?",
                      (active['order_id'],))
    for job in c.execute("SELECT * FROM card_invoice_jobs WHERE state='queued' ORDER BY created,rowid"):
        state = eligible(c, job, now)
        if state != 'valid':
            _finish(c, job, state, now)
            continue
        # Rotate the opaque webhook value. Delayed alerts cannot claim the next attempt.
        delivery = secrets.token_hex(16)
        c.execute("""UPDATE card_invoice_jobs SET state='offered', attempts=attempts+1,
                     delivery=?, deadline=? WHERE order_id=?""", (delivery, now+30, job['order_id']))
        return delivery


def dispatch(database, now, eligible, notify):
    with context.db(database) as c:
        # Avoid taking a write lock on every idle tick.
        if not c.execute(f"""SELECT 1 FROM card_invoice_jobs WHERE state='queued'
                          OR (state IN {_ACTIVE} AND deadline<=?) LIMIT 1""", (now,)).fetchone():
            return
        c.execute('BEGIN IMMEDIATE')
        delivery = _next(c, now, eligible)
        c.commit()
    if delivery:
        # HTTP failure may still mean delivered. Let the lease expire before retrying.
        notify(delivery)


def transition(c, event, delivery, claim, now, eligible):
    """Reject duplicate claims and grants. A late success can resolve 'review'."""
    c.execute('BEGIN IMMEDIATE')
    job = c.execute("SELECT * FROM card_invoice_jobs WHERE delivery=?", (delivery,)).fetchone()
    if not job:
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
        c.execute("UPDATE card_invoice_jobs SET state='sent',sent_at=?,deadline=0 WHERE order_id=?",
                  (now, job['order_id']))
        c.execute("DELETE FROM teacher_notice_events WHERE id=?", ('system_error:invoice:review:'+job['order_id'],))
        c.commit()
        return True
    if event != 'claim' and (state != 'claimed' or job['deadline'] <= now):
        return
    status = eligible(c, job, now)
    if status != 'valid':
        _finish(c, job, status, now)
        c.commit()
        return
    if event == 'claim':
        c.execute("UPDATE card_invoice_jobs SET state='claimed',claim=?,deadline=? WHERE order_id=?",
                  (claim, now+90, job['order_id']))
    elif event == 'authorize':
        # Commit BEFORE replying. A lost response must never grant a second click.
        c.execute("UPDATE card_invoice_jobs SET state='sending',deadline=? WHERE order_id=?",
                  (now+90, job['order_id']))
    elif event in ('low', 'sufficient'):
        _capacity(c, job, event == 'low', now)
    else:
        return
    c.commit()
    return claim if event == 'claim' else True
