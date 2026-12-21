"""Opt-in invoice delivery for new card requests. Receipts never change payment state."""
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
import studio_order_policy as order_policy
import studio_payssam_browser as payssam_browser
import studio_request_context as context
import studio_settings as settings


_HOST = 'trigger.macrodroid.com'
_LOG = logging.getLogger(__name__)


def _configuration():
    if payssam_browser.requested() or not checkout_policy.card_request_enabled():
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
    return payssam_browser.requested() or os.environ.get('MACRODROID_QUEUE_ENABLED') == '1'


def automatic():
    if payssam_browser.requested():
        return checkout_policy.card_request_enabled() and payssam_browser.configured()
    return _queue_enabled() and bool(_configuration())


def checkout_recipient(data, profile_phone):
    # Only the automatic card flow can promise delivery to an alternate number.
    phone = data.get('invoice_phone', profile_phone)
    if not isinstance(phone, str) or len(phone) > 32:
        raise ValueError('청구서 받을 휴대전화 번호를 확인해 주세요.')
    return _local_phone(phone)


def prepare_alert(c, order_id, student, duration, quantity, amount, created, recipient_phone):
    if payssam_browser.requested():
        if not automatic() or not recipient_phone:
            alerts = []
            queue.record_configuration_failure(c, order_id, created, alerts=alerts)
            return lambda: _send_alerts(alerts)
        provider = 'playwright'
    else:
        config = _configuration()
        if not config:
            return
        path, _ = config
        provider = 'macrodroid'
    reference = _reference(order_id, student, duration, quantity, amount, recipient_phone)
    if provider == 'playwright' or _queue_enabled():
        queue.enqueue(c, order_id, reference, created, recipient_phone, provider=provider)
        return _wake.set
    return lambda: _notify(path, reference)


def _send_alerts(keys):
    if not keys:
        return
    try:
        from studio_notification_dispatch import push_committed_system_notices
        push_committed_system_notices(keys, time.time())
    except Exception:
        _LOG.warning('Immediate invoice push unavailable. Scheduled dispatch will check stored notices.')


def _browser_deliver(delivery, alerts):
    selected = []
    claim = _transition_event('claim', delivery, '', alerts, provider='playwright', selected=selected)
    if not claim:
        return False
    row, destination = selected[0]
    def transition(event, failure_message=None):
        return _transition_event(event, delivery, claim, alerts, provider='playwright',
                                 failure_message=failure_message)

    contact = _contact(row, destination)
    if not contact:
        transition('failed', failure_message='청구서 연락처 또는 이름 검증에 실패하여 발송을 중단했습니다.')
        return False
    authorized = False

    def authorize():
        nonlocal authorized
        # Recheck provider selection so a stale browser never sends after a switch.
        if authorized or not payssam_browser.requested():
            return False
        authorized = bool(transition('authorize'))
        return authorized

    item = _invoice_item(row['duration'], row['quantity'])
    try:
        sent = payssam_browser.send_invoice(*contact, item, row['amount'], authorize=authorize,
                                           capacity=lambda low: transition('low' if low else 'sufficient'))
        if sent is True and authorized and transition('sent'):
            _wake.set()
            return True
        # A provider receipt that could not be recorded must not trigger another send.
        if authorized:
            transition('review')
        else:
            transition('failed')
    except payssam_browser.DeliveryRetryable as exc:
        transition('review' if authorized else 'retry', failure_message=str(exc))
    except payssam_browser.DeliveryBlocked as exc:
        transition('review' if authorized else 'failed', failure_message=str(exc))
    except Exception:
        # Provider errors can contain private fields. Only fixed messages reach logs/notices.
        _LOG.warning('Payssam browser delivery stopped; check administrator invoice status.')
        transition('review' if authorized else 'failed')
    return False


def _tick():
    if not (_queue_enabled() and settings.PUBLIC and not settings.STAGING and not settings.REVIEW_MODE):
        return
    browser_mode = payssam_browser.requested()
    config = None if browser_mode else _device()
    if browser_mode or config:
        alerts = []
        try:
            notify = (lambda delivery: _browser_deliver(delivery, alerts)) if browser_mode else (
                lambda delivery: _notify(config[0], delivery))
            return queue.dispatch(settings.DB, time.time(), _eligible, notify, alerts=alerts,
                                  provider='playwright' if browser_mode else 'macrodroid')
        finally:
            _send_alerts(alerts)


def _worker():
    # Keep retrying the startup scan if DB initialization was not ready.
    recovery_pending = payssam_browser.requested()
    while True:
        _wake.clear()
        pause = None
        try:
            if recovery_pending:
                alerts = []
                try:
                    queue.recover_pending(settings.DB, time.time(), alerts=alerts)
                    recovery_pending = False
                finally:
                    _send_alerts(alerts)
            pause = _tick()
        except Exception:
            _LOG.warning('Invoice dispatch deferred. Check the queue and database.')
        _wake.wait(min(5, pause) if pause else 5)


def start_worker():
    if (_queue_enabled() and settings.PUBLIC and not settings.STAGING and not settings.REVIEW_MODE
            and (payssam_browser.requested() or _device())):
        threading.Thread(target=_worker, name='card-invoices', daemon=True).start()


_INVOICE_ORDERS = f"""SELECT p.id AS order_id, p.duration, p.quantity, p.amount, p.created,
                              s.id, s.name, s.phone
    FROM pass_orders p JOIN students s ON s.id=p.student_id
    WHERE {order_policy.UNPAID_CARD} AND NOT {order_policy.CANCEL_REQUESTED}"""


def _can_invoice(c, row):
    # An earlier invoice can settle between checkout, dispatch, claim and authorization.
    return row['quantity'] != 1 or not order_policy.trial_purchase_blocker(c, row['id'])


def _order(c, order_id):
    row = c.execute(_INVOICE_ORDERS + ' AND p.id=?', (order_id,)).fetchone()
    if row and _can_invoice(c, row):
        return row


def _eligible(c, job, now, *, selected=None, manual=False):
    row = _order(c, job['order_id'])
    if not row:
        return 'stopped'
    window = queue.MANUAL_WINDOW if manual else queue.ORDER_WINDOW
    if not now - window < row['created'] <= now:
        return 'failed'
    destination = job['recipient_phone']
    expected = _reference(row['order_id'], row, row['duration'], row['quantity'], row['amount'], destination)
    if not hmac.compare_digest(expected, job['binding']) or not _contact(row, destination):
        return 'mismatch' if job['provider'] == 'playwright' else 'failed'
    if selected is not None:
        selected.append((row, destination))
    return 'valid'


def manual_available():
    return (payssam_browser.requested() and checkout_policy.card_request_enabled()
            and settings.PUBLIC and not settings.STAGING and not settings.REVIEW_MODE)


def manual_invoice(order_id, action):
    """Teacher-only route registered alongside the common pass history routes.

    The browser operator checks actual provider history. No provider API call,
    payment settlement or automatic resend is made here.
    """
    if not (settings.PUBLIC and not settings.STAGING and not settings.REVIEW_MODE):
        return context.error('운영 관리자만 이용할 수 있습니다.', 403)
    if action not in ('inspect', 'grant', 'sent', 'review'):
        return context.error('Not found.', 404)
    if action in ('inspect', 'grant') and not manual_available():
        return context.error('직접 발송 기능이 비활성 상태입니다.', 409)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return context.error('Invalid request.', 400)
    now = time.time()
    alerts = []
    with context.db() as c:
        if action == 'inspect':
            job = queue.manual_fallback_job(c, order_id, now)
            selected = []
            if not job or _eligible(c, job, now, selected=selected, manual=True) != 'valid':
                return context.error('직접 발송할 수 있는 미발송 주문이 아닙니다.', 409)
            row, destination = selected[0]
            contact = _contact(row, destination)
            return jsonify(binding=job['binding'], name=contact[0], phone=contact[1],
                           amount=row['amount'], item=_invoice_item(row['duration'], row['quantity']))
        if action == 'grant':
            binding = data.get('binding')
            if (data.get('verified') is not True or not isinstance(binding, str)
                    or not re.fullmatch('[0-9a-f]{32}', binding)):
                return context.error('결제선생 발송 내역에서 미발송을 먼저 확인해 주세요.', 400)
            result = queue.grant_manual(c, order_id, binding, now,
                lambda conn, job, stamp: _eligible(conn, job, stamp, manual=True), alerts=alerts)
            if not result:
                return context.error('주문이 변경되었거나 다른 발송이 진행 중입니다. 발송하지 마세요.', 409)
        else:
            delivery, claim = data.get('delivery'), data.get('claim')
            if (not isinstance(delivery, str) or not re.fullmatch('[0-9a-f]{32}', delivery)
                    or not isinstance(claim, str) or not re.fullmatch('[0-9a-f]{32}', claim)
                    or (action == 'sent' and data.get('verified') is not True)):
                return context.error('발송 결과 확인이 필요합니다.', 400)
            job = c.execute("SELECT 1 FROM card_invoice_jobs WHERE order_id=? AND delivery=?",
                            (order_id, delivery)).fetchone()
            if not job:
                return context.error('Invalid order.', 409)
            result = queue.transition(c, action, delivery, claim, now, _eligible,
                                      provider='manual', alerts=alerts)
            if not result:
                return context.error('결과를 기록할 수 없습니다. 재발송하지 마세요.', 409)
    _send_alerts(alerts)
    _wake.set()
    if action == 'grant':
        return jsonify(delivery=result[0], claim=result[1], deadline=result[2])
    return jsonify(ok=True)


def _pending_orders():
    now = time.time()
    with context.db() as c:
        rows = c.execute(_INVOICE_ORDERS + """
            AND p.created BETWEEN ? AND ?
            AND NOT EXISTS (SELECT 1 FROM card_invoice_jobs j WHERE j.order_id=p.id)""",
            (now - queue.ORDER_WINDOW, now))
        return [row for row in rows if _can_invoice(c, row)]


def _invoice_item(duration, quantity, *, test=False):
    label = '체험 수강권' if quantity == 1 else '영어 수강권'
    prefix = '[테스트] ' if test else ''
    return f'{prefix}{label} {duration}분 × {quantity}회'


def _form(reference, name, phone, duration, quantity, amount, *, test=False, claim=None):
    return jsonify(orderId=reference, name=name, phone=phone, amount=str(amount),
                   formattedAmount=f'{amount:,}',
                   item=_invoice_item(duration, quantity, test=test), test=test,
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
    if event not in ('claim', 'authorize', 'sent', 'low', 'sufficient'):
        return context.error('Not found.', 404)
    return _handle(event)


def _handle(event):
    if payssam_browser.requested():
        return context.error('Not found.', 404)
    config = _configuration()
    if not config:
        return context.error('Not found.', 404)
    auth = request.headers.get('Authorization', '')
    if not hmac.compare_digest(auth.encode(), ('Bearer ' + config[1]).encode()):
        return context.error('Unauthorized.', 401)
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


def _transition_event(event, delivery, claim, alerts, *, provider, selected=None, failure_message=None):
    # Both providers capture exactly the validated form under the same lock as
    # the single-use claim and use identical order revalidation for authorization.
    def validate(conn, job, now):
        return _eligible(conn, job, now, selected=selected if event == 'claim' else None)
    with context.db(settings.DB if provider == 'playwright' else None) as c:
        return queue.transition(c, event, delivery, claim, time.time(), validate,
                                alerts=alerts, provider=provider, failure_message=failure_message)


def _event(event, reference):
    claim = request.headers.get('X-Invoice-Claim', '')
    selected, alerts = [], []
    result = _transition_event(event, reference, claim, alerts, provider='macrodroid', selected=selected)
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
