"""Opt-in Galaxy handoff for new card requests. Delivery receipts never change payment state."""
import hmac
import http.client
import json
import logging
import os
import re
import time
import threading

from flask import jsonify, request

import studio_checkout_policy as checkout_policy
import studio_invoice_queue as queue
import studio_member_phone as member_phone
import studio_request_context as context
import studio_settings as settings


_HOST = 'trigger.macrodroid.com'
_LOG = logging.getLogger(__name__)


def _configuration():
    if not checkout_policy.card_request_enabled():
        return None
    return _device()


def _device():
    url = os.environ.get('MACRODROID_WEBHOOK_URL', '').strip()
    token = os.environ.get('MACRODROID_INVOICE_TOKEN', '').strip()
    if not url or not token:
        return None
    # Never send to arbitrary hosts, follow redirects, or retain a test query string.
    path = re.fullmatch(r'https://trigger\.macrodroid\.com(/[A-Za-z0-9_-]{8,128}/blissfulorder)', url)
    if not path or not re.fullmatch(r'[!-~]{32,128}', token) or token.startswith(('http:', 'https:')):
        _LOG.warning('Invalid MacroDroid invoice configuration. Check the webhook and device token.')
        return None
    return path[1], token


def _reference(order_id, student, duration, quantity, amount, recipient_phone=None):
    # Keep the existing profile integrity check as well as the delivery destination.
    # Older jobs and the notification-only flow retain their original binding.
    fields = [order_id, student['id'], student['name'], student['phone'], duration, quantity, amount]
    if recipient_phone is not None:
        fields.append(recipient_phone)
    message = b'macrodroid-card-v1\0' + json.dumps(fields).encode()
    return hmac.digest(settings.SESSION_KEY.encode(), message, 'sha256').hex()[:32]


def _notify(path, reference):
    # This runs outside the request and DB transaction. Never log exception details
    # or the request URL, which includes the private device identifier.
    try:
        connection = http.client.HTTPSConnection(_HOST, timeout=3)
        try:
            connection.request('GET', path + '?orderId=' + reference)
            with connection.getresponse() as response:
                if not 200 <= response.status < 300:
                    _LOG.warning('MacroDroid rejected a card alert (HTTP %s).', response.status)
                    return False
                return True
        finally:
            connection.close()
    except (OSError, http.client.HTTPException, ValueError):
        _LOG.warning('MacroDroid card alert failed. Check pending card orders manually.')
        return False


_wake = threading.Event()


def _queue_enabled():
    return os.environ.get('MACRODROID_QUEUE_ENABLED') == '1'


def automatic():
    return _queue_enabled() and bool(_configuration())


def checkout_recipient(data, profile_phone):
    # Only the automatic card flow can promise delivery to an alternate number.
    phone = data.get('invoice_phone', profile_phone)
    if not isinstance(phone, str) or len(phone) > 32:
        raise ValueError('청구서 받을 휴대전화 번호를 확인해 주세요.')
    return _local_phone(phone)


def prepare_alert(c, order_id, student, duration, quantity, amount, created, recipient_phone):
    config = _configuration()
    if not config:
        return
    path, _ = config
    reference = _reference(order_id, student, duration, quantity, amount, recipient_phone)
    if _queue_enabled():
        queue.enqueue(c, order_id, reference, created, recipient_phone)
        return _wake.set
    return lambda: _notify(path, reference)


def _send_alerts(keys):
    if not keys:
        return
    try:
        from studio_notification_dispatch import push_invoice_alerts
        push_invoice_alerts(keys, time.time())
    except Exception:
        _LOG.warning('Immediate invoice push unavailable. Scheduled dispatch will check stored notices.')


def _tick():
    if not (_queue_enabled() and settings.PUBLIC and not settings.STAGING and not settings.REVIEW_MODE):
        return
    config = _device()
    if config:
        alerts = []
        try:
            return queue.dispatch(settings.DB, time.time(), _eligible,
                                  lambda delivery: _notify(config[0], delivery), alerts=alerts)
        finally:
            _send_alerts(alerts)


def _worker():
    while True:
        _wake.clear()
        pause = None
        try:
            pause = _tick()
        except Exception:
            _LOG.warning('Invoice dispatch deferred. Check the queue and database.')
        _wake.wait(min(5, pause) if pause else 5)


def start_worker():
    if (_queue_enabled() and settings.PUBLIC and not settings.STAGING and not settings.REVIEW_MODE
            and _device()):
        threading.Thread(target=_worker, name='card-invoices', daemon=True).start()


def _order(c, order_id):
    return c.execute("""SELECT p.id AS order_id, p.duration, p.quantity, p.amount, p.created,
                               s.id, s.name, s.phone
        FROM pass_orders p JOIN students s ON s.id=p.student_id
        WHERE p.id=? AND p.status='card_pending' AND p.payment_method='card'
          AND p.remaining=0 AND p.paymentKey IS NULL
          AND NOT EXISTS (SELECT 1 FROM accounting_payments a WHERE a.order_id=p.id)""",
                     (order_id,)).fetchone()


def _eligible(c, job, now):
    row = _order(c, job['order_id'])
    if not row:
        return 'stopped'
    if not now - queue.ORDER_WINDOW < row['created'] <= now:
        return 'failed'
    destination = job['recipient_phone']
    expected = _reference(row['order_id'], row, row['duration'], row['quantity'], row['amount'], destination)
    if not hmac.compare_digest(expected, job['binding']) or not _contact(row, destination):
        return 'failed'
    return 'valid'


def _pending_orders():
    now = time.time()
    with context.db() as c:
        return c.execute("""SELECT p.id AS order_id, p.duration, p.quantity, p.amount,
                                   s.id, s.name, s.phone
            FROM pass_orders p JOIN students s ON s.id=p.student_id
            WHERE p.created BETWEEN ? AND ? AND p.status='card_pending'
              AND p.payment_method='card' AND p.remaining=0 AND p.paymentKey IS NULL
              AND NOT EXISTS (SELECT 1 FROM accounting_payments a WHERE a.order_id=p.id)
              AND NOT EXISTS (SELECT 1 FROM card_invoice_jobs j WHERE j.order_id=p.id)""",
                         (now - queue.ORDER_WINDOW, now)).fetchall()


def _form(reference, name, phone, duration, quantity, amount, *, test=False, claim=None):
    label = '체험 수강권' if quantity == 1 else '영어 수강권'
    prefix = '[테스트] ' if test else ''
    return jsonify(orderId=reference, name=name, phone=phone, amount=str(amount),
                   formattedAmount=f'{amount:,}',
                   item=f'{prefix}{label} {duration}분 × {quantity}회', test=test,
                   **({'claim':claim} if claim else {}))


def _local_phone(value):
    return '0' + member_phone.trial_phone(value)[3:]


def _rehearsal(reference, *, device_claim):
    # Only the authenticated input-test macro needs a dialable number. Never
    # accept an override from the request or grant a lease for a rehearsal.
    for (duration, quantity), amount in settings.BUNDLE_PRICES.items():
        if reference == f'TEST{duration}x{quantity}' or (reference == 'TEST003' and (duration, quantity) == (50, 4)):
            phone = '010'  # Legacy GET remains a non-dialable data sample.
            if device_claim:
                try:
                    phone = _local_phone(os.environ.get('MACRODROID_TEST_PHONE', ''))
                except ValueError:
                    return context.error('테스트 전용 휴대전화 번호를 확인해 주세요.', 503)
            return _form(reference, '테스트', phone, duration, quantity, amount, test=True)
    return context.error('Invalid test reference.', 400)


def invoice_details():
    return _handle(None)


def device_event(event):
    if event not in ('claim', 'authorize', 'sent', 'low', 'sufficient', 'screen-off'):
        return context.error('Not found.', 404)
    return _handle(event)


def _handle(event):
    config = _device() if event == 'screen-off' else _configuration()
    if not config:
        return context.error('Not found.', 404)
    auth = request.headers.get('Authorization', '')
    if not hmac.compare_digest(auth.encode(), ('Bearer ' + config[1]).encode()):
        return context.error('Unauthorized.', 401)
    if event == 'screen-off':
        if (settings.STAGING or settings.REVIEW_MODE or context.review_request()
                or not settings.PUBLIC or not _queue_enabled()):
            return context.error('Not found.', 404)
        if (request.args or request.content_length is None or request.content_length > 64
                or request.get_json(silent=True) != {} or any(name in request.headers for name in
                    ('X-Order-Id', 'X-Webhook-Order-Id', 'X-Invoice-Claim'))):
            return context.error('Invalid device event.', 400)
        from studio_notification_dispatch import record_screen_off
        record_screen_off(time.time())
        return '', 204
    reference = request.headers.get('X-Order-Id', '')
    # The direct macro sends both the trigger value and its local snapshot.
    # Never silently substitute another order if they differ.
    webhook = request.headers.get('X-Webhook-Order-Id')
    if webhook is not None and webhook != reference:
        return context.error('주문번호가 일치하지 않습니다.', 409)
    if event and webhook is None:
        return context.error('Missing webhook reference.', 400)
    if reference.startswith('TEST') and event in (None, 'claim'):
        return _rehearsal(reference, device_claim=event == 'claim')
    if not re.fullmatch('[0-9a-f]{32}', reference):
        return context.error('Invalid order reference.', 400)
    if event:
        if not _queue_enabled():
            return context.error('Queue inactive.', 409)
        return _event(event, reference)
    if _queue_enabled():
        return context.error('Use the queue client.', 409)
    orders = _pending_orders()
    # Legacy notification taps still use a single shared order variable.
    if webhook is None and len(orders) > 1:
        return context.error('주문이 여러 건입니다. 관리자 화면에서 개별 확인해 주세요.', 409)
    for row in orders:
        expected = _reference(row['order_id'], row, row['duration'], row['quantity'], row['amount'])
        if hmac.compare_digest(reference, expected):
            return _verified_form(reference, row)
    return context.error('Order unavailable.', 404)


def _event(event, reference):
    claim = request.headers.get('X-Invoice-Claim', '')
    with context.db() as c:
        # Capture the exact validated form under the same lock as the single-use claim.
        selected = []
        def validate(conn, job, now):
            state = _eligible(conn, job, now)
            if state == 'valid' and event == 'claim':
                selected.append((_order(conn, job['order_id']), job['recipient_phone']))
            return state
        alerts = []
        result = queue.transition(c, event, reference, claim, time.time(), validate, alerts=alerts)
    _send_alerts(alerts)
    if not result:
        return context.error('Invoice unavailable.', 409)
    if event == 'claim':
        row, destination = selected[0]
        return _verified_form(reference, row, claim=result, recipient_phone=destination)
    if event == 'authorize':
        # Exact one-time challenge echo. An old HTTP 200 alone never enables a tap.
        return reference, 200, {'Content-Type':'text/plain'}
    if event == 'sent':
        _wake.set()
        return 'recorded', 200, {'Content-Type':'text/plain'}
    return jsonify(ok=True)


def _contact(row, recipient_phone=None):
    if settings.BUNDLE_PRICES.get((row['duration'], row['quantity'])) != row['amount']:
        return
    name = row['name'].strip()
    try:
        phone = _local_phone(row['phone'] if recipient_phone is None else recipient_phone)
    except ValueError:
        return
    if name and name.isprintable():
        return name, phone


def _verified_form(reference, row, claim=None, recipient_phone=None):
    if settings.BUNDLE_PRICES.get((row['duration'], row['quantity'])) != row['amount']:
        return context.error('Order unavailable.', 404)
    contact = _contact(row, recipient_phone)
    if not contact:
        return context.error('이름과 휴대폰 번호를 확인해 주세요.', 422)
    return _form(reference, *contact, row['duration'], row['quantity'], row['amount'], claim=claim)
