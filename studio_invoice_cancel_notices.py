"""Transactional unpaid-invoice cancellation notices; never send an uncertain void.

One durable attempt per order. SOLAPI handles Kakao-to-SMS fallback on the
same registration; a lost HTTP response is not permission to send again.
"""
import hashlib
import hmac
import json
import os
import re
import secrets
from datetime import datetime, timezone
from urllib.request import Request, urlopen

import studio_paid_services as paid
import studio_request_context as context
import studio_settings as settings
from studio_notification_state import record_order_notice
from studio_sms_evidence import registration_evidence

MESSAGE = '[Blissful Studio] 미결제 수강권 주문이 취소됐어요.'
_DAY = 86400
_LEASE = 60
_MAX_DAILY = 20


def install(c):
    c.execute("""CREATE TABLE IF NOT EXISTS card_invoice_cancel_notices(
        order_id TEXT PRIMARY KEY, owner TEXT NOT NULL, request_id INTEGER NOT NULL,
        automatic INTEGER NOT NULL, created REAL NOT NULL,
        state TEXT NOT NULL DEFAULT 'queued', attempted REAL NOT NULL DEFAULT 0)""")
    c.execute("""CREATE INDEX IF NOT EXISTS invoice_cancel_notice_owner
                 ON card_invoice_cancel_notices(owner,created DESC)""")
    c.execute("""CREATE INDEX IF NOT EXISTS invoice_cancel_notice_state
                 ON card_invoice_cancel_notices(state,attempted)""")
    c.execute("""CREATE TRIGGER IF NOT EXISTS clear_deleted_invoice_cancel_notice
        AFTER DELETE ON pass_orders BEGIN
        DELETE FROM card_invoice_cancel_notices WHERE order_id=OLD.id; END""")


# Shared final-state predicate: no credit, payment, or unconfirmed request.
_CONFIRMED = """p.status='card_cancelled' AND p.payment_method IS 'card'
    AND p.remaining=0 AND p.amount>1 AND p.paymentKey IS NULL AND p.bank_reference IS NULL
    AND NOT EXISTS (SELECT 1 FROM accounting_payments a WHERE a.order_id=p.id)
    AND v.state='completed' AND r.state='completed' AND r.kind='cancel'
    AND j.state='sent' AND j.sent_at IS NOT NULL AND j.invoice_code IS NOT NULL"""


def enqueue(c, job, now):
    """Only called in the same transaction as confirmed provider cancellation."""
    c.execute(f"""INSERT OR IGNORE INTO card_invoice_cancel_notices
        (order_id,owner,request_id,automatic,created)
        SELECT p.id,p.student_id,v.request_id,v.automatic,?
        FROM pass_orders p JOIN card_invoice_voids v ON v.order_id=p.id
        JOIN pass_order_requests r ON r.id=v.request_id AND r.order_id=p.id
        JOIN card_invoice_jobs j ON j.order_id=p.id
        WHERE p.id=? AND v.request_id=? AND {_CONFIRMED}""",
        (now, job['order_id'], job['request_id']))


def rows(c, owner, reads):
    # Older isolated notice fixtures (without order schema) have no outbox.
    if not paid.exists(c, 'card_invoice_cancel_notices'):
        return []
    notices = []
    for n in c.execute(f"""SELECT n.*,p.display_number FROM card_invoice_cancel_notices n
        JOIN pass_orders p ON p.id=n.order_id AND p.student_id=n.owner
        JOIN card_invoice_voids v ON v.request_id=n.request_id AND v.order_id=p.id
        JOIN pass_order_requests r ON r.id=v.request_id AND r.order_id=p.id
        JOIN card_invoice_jobs j ON j.order_id=p.id
        WHERE n.owner=? AND {_CONFIRMED}
        ORDER BY n.created DESC LIMIT 100""", (owner,)):
        key = 'invoicecancel:' + n['order_id']
        reason = '7일간 결제되지 않아 주문이 자동 취소되었습니다.' if n['automatic'] else '미결제 수강권 주문이 취소되었습니다.'
        detail = ' · '.join(filter(None, (n['display_number'], reason, '구매 내역에서 확인해 주세요.')))
        notices.append(dict(id=key, title='수강권 주문 취소 완료', detail=detail,
                            created=n['created'], read=key in reads, target='profile', note_id=''))
    return notices


def _kakao_options():
    pf = os.environ.get('SOLAPI_KAKAO_PF_ID', '').strip()
    template = os.environ.get('SOLAPI_CANCEL_TEMPLATE_ID', '').strip()
    # Both identifiers must be configured after template approval.
    if pf and template:
        return {'pfId': pf, 'templateId': template, 'disableSms': False}
    return None


def _payload(phone, options):
    message = {'from': settings.SOLAPI_SENDER_NUMBER, 'to': phone, 'country': '82',
               'type': 'ATA' if options else 'SMS', 'text': MESSAGE}
    if options:
        message['kakaoOptions'] = options
    return {'messages': [message]}


def _send(phone, options):
    date = datetime.now(timezone.utc).isoformat(timespec='milliseconds').replace('+00:00', 'Z')
    salt = secrets.token_hex(16)
    signature = hmac.new(settings.SOLAPI_API_SECRET.encode(), (date+salt).encode(), hashlib.sha256).hexdigest()
    authorization = f'HMAC-SHA256 apiKey={settings.SOLAPI_API_KEY}, date={date}, salt={salt}, signature={signature}'
    req = Request('https://api.solapi.com/messages/v4/send-many/detail',
                  data=json.dumps(_payload(phone, options), ensure_ascii=False).encode(),
                  headers={'Authorization': authorization, 'Content-Type': 'application/json',
                           'Accept': 'application/json'}, method='POST')
    with urlopen(req, timeout=15) as response:
        result = json.loads(response.read(65536))
        return (200 <= response.status < 300 and isinstance(result, dict)
                and registration_evidence(result)[0])


def _review(c, ident, now, alerts, explanation):
    c.execute("UPDATE card_invoice_cancel_notices SET state='review' WHERE order_id=?", (ident,))
    record_order_notice(c, ident, 'cancel-message-review', explanation, now, alerts=alerts)


def _claim(database, now, options, destination, alerts):
    with context.db(database) as c:
        if not c.execute('''SELECT 1 FROM card_invoice_cancel_notices
            WHERE state='queued' OR (state='sending' AND attempted<=?) LIMIT 1''', (now-_LEASE,)).fetchone():
            return
        c.execute('BEGIN IMMEDIATE')
        for row in c.execute("""SELECT order_id FROM card_invoice_cancel_notices
                                WHERE state='sending' AND attempted<=?""", (now-_LEASE,)).fetchall():
            _review(c, row[0], now, alerts, '취소 안내 발송 결과를 확인할 수 없습니다. 중복 발송하지 말고 SOLAPI 내역을 확인해 주세요.')
        row = c.execute("""SELECT * FROM card_invoice_cancel_notices WHERE state='queued'
                           ORDER BY created LIMIT 1""").fetchone()
        if not row:
            c.commit()
            return
        ident = row['order_id']
        # Revalidate eligibility and the original bound recipient immediately before sending.
        target = c.execute(f"""SELECT p.id AS order_id,p.duration,p.quantity,p.amount,
                s.id,s.name,s.phone,j.binding,j.invoice_code,j.recipient_phone
            FROM card_invoice_cancel_notices n
            JOIN pass_orders p ON p.id=n.order_id AND p.student_id=n.owner
            JOIN students s ON s.id=p.student_id AND s.verified=1
            JOIN card_invoice_voids v ON v.request_id=n.request_id AND v.order_id=p.id
            JOIN pass_order_requests r ON r.id=v.request_id AND r.order_id=p.id
            JOIN card_invoice_jobs j ON j.order_id=p.id
            WHERE n.order_id=? AND s.id!=? AND s.id NOT LIKE 'trialguest_%' AND {_CONFIRMED}""",
            (ident, settings.REVIEW_ID)).fetchone()
        phone = destination(target) if target else None
        day = datetime.fromtimestamp(now, settings.KST).date().isoformat()
        # Reserve conservatively for both attempted channels, including ambiguous results.
        cost = paid.SMS_MESSAGE * (2 if options else 1)
        count = c.execute("SELECT COUNT(*) FROM card_invoice_cancel_notices WHERE attempted>?",
                          (now-_DAY,)).fetchone()[0]
        if target is None or not isinstance(phone, str) or not re.fullmatch(r'010[0-9]{8}', phone):
            _review(c, ident, now, alerts, '취소 안내 연락처 또는 주문 상태를 확인할 수 없습니다. 웹사이트 알림을 확인해 주세요.')
        elif now-row['created'] > _DAY or not settings.SOLAPI_READY:
            _review(c, ident, now, alerts, '취소 안내 발송 설정 또는 기간을 확인해 주세요. 웹사이트 알림은 별도로 표시됩니다.')
        elif count >= _MAX_DAILY or not paid.allowed(c, 'sms', day, cost):
            _review(c, ident, now, alerts, '취소 안내 발송 한도에 도달했습니다. 웹사이트 알림은 별도로 표시됩니다.')
        else:
            c.execute("UPDATE card_invoice_cancel_notices SET state='sending',attempted=? WHERE order_id=?",
                      (now, ident))
            paid.charge(c, 'sms', day, cost)
            c.commit()
            return ident, phone
        c.commit()


def dispatch(database, clock, destination, alerts):
    if not settings.PUBLIC or settings.STAGING or settings.REVIEW_MODE:
        return False
    options = _kakao_options()
    claim = _claim(database, clock(), options, destination, alerts)
    if not claim:
        return False
    ident, phone = claim
    try:
        accepted = _send(phone, options)
    except Exception:
        # Never include provider bodies, contact details or credentials in logs.
        accepted = False
    with context.db(database) as c:
        c.execute('BEGIN IMMEDIATE')
        row = c.execute('SELECT state FROM card_invoice_cancel_notices WHERE order_id=?', (ident,)).fetchone()
        if row and row['state'] == 'sending':
            if accepted:
                c.execute("UPDATE card_invoice_cancel_notices SET state='accepted' WHERE order_id=?", (ident,))
            else:
                _review(c, ident, clock(), alerts, '취소 안내 발송 결과를 확인할 수 없습니다. 중복 발송하지 말고 SOLAPI 내역을 확인해 주세요.')
        c.commit()
    return True
