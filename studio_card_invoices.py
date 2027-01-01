"""Deliver, void and reconcile tagged card invoices through the existing worker."""
import hmac
import http.client
import json
import logging
import os
from pathlib import Path
import re
import secrets
import time
import threading

from flask import jsonify, request

import studio_checkout_policy as checkout_policy
import studio_invoice_queue as queue
import studio_invoice_device_http as device_http
import studio_invoice_voids as voids
import studio_invoice_cancel_notices as cancel_notices
import studio_invoice_payments as payments
import studio_member_phone as member_phone
import studio_order_policy as order_policy
import studio_payssam_browser as payssam_browser
import studio_payssam_attempt as payssam_attempt
import studio_payssam_session as payssam_session
from studio_invoice_timing import WORKER_POLL_SECONDS
import studio_request_context as context
import studio_settings as settings
import studio_order_items as order_items
from studio_pass_catalog import is_trial


_HOST = 'trigger.macrodroid.com'
_LOG = logging.getLogger(__name__)


def _configuration():
    if payssam_browser.requested() or not checkout_policy.card_request_enabled():
        return None
    return _device()


def _fallback_configuration():
    # Opt-in only, and only with the queue-capable device. The old notification
    # and unbound legacy GET routes stay disabled while Playwright is primary.
    if (not payssam_browser.requested()
            or os.environ.get('PAYSSAM_MACRODROID_FALLBACK_ENABLED') != '1'
            or os.environ.get('MACRODROID_QUEUE_ENABLED') != '1'
            or not settings.PUBLIC or settings.STAGING or settings.REVIEW_MODE):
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


def _reference(order_id, student, duration, quantity, amount, recipient_phone=None, invoice_code=None):
    # Keep the existing profile integrity check as well as the delivery destination.
    # Older jobs and the notification-only flow retain their original binding.
    fields = [order_id, student['id'], student['name'], student['phone'], duration, quantity, amount]
    if recipient_phone is not None:
        fields.append(recipient_phone)
    if invoice_code is not None:
        fields.append(invoice_code)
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
        return checkout_policy.card_request_enabled() and (
            payssam_browser.configured() or bool(_fallback_configuration()))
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
        # Without a usable browser login the phone takes the order from the start.
        provider = 'playwright' if payssam_browser.configured() else queue.DEVICE_FALLBACK
    else:
        config = _configuration()
        if not config:
            return
        path, _ = config
        provider = 'macrodroid'
    if provider != 'macrodroid' or _queue_enabled():
        # Public, order-specific tag. Never disclose a job binding, claim, or webhook token.
        code = secrets.token_hex(6).upper()
        reference = _reference(order_id, student, duration, quantity, amount, recipient_phone, code)
        queue.enqueue(c, order_id, reference, created, recipient_phone, provider=provider, invoice_code=code)
        return _wake.set
    reference = _reference(order_id, student, duration, quantity, amount, recipient_phone)
    return lambda: _notify(path, reference)


def _send_alerts(keys):
    if not keys:
        return
    try:
        from studio_notification_dispatch import push_committed_teacher_notices
        push_committed_teacher_notices(keys, time.time())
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

    item = _row_item(row)
    try:
        sent = payssam_attempt.send_isolated(*contact, item, row['amount'], authorize=authorize,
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
    fallback = _fallback_configuration() if browser_mode else None
    if browser_mode or config:
        alerts = []
        try:
            if voids.dispatch(settings.DB, time.time, _void_details, alerts):
                _wake.set()
                return
            notify = (lambda delivery: _browser_deliver(delivery, alerts)) if browser_mode else (
                lambda delivery: _notify(config[0], delivery))
            pause = queue.dispatch(settings.DB, time.time(), _eligible, notify, alerts=alerts,
                                   provider='playwright' if browser_mode else 'macrodroid',
                                   fallback_notify=(lambda delivery: _notify(fallback[0], delivery))
                                   if fallback else None)
            if not pause and payssam_browser.payment_requested():
                if payments.dispatch(settings.DB, time.time, _sent_details, alerts):
                    return pause
            if not pause and cancel_notices.dispatch(settings.DB, time.time, _cancel_notice_destination, alerts):
                return pause
            if not pause and payssam_browser.configured():
                payssam_session.dispatch(settings.DB, time.time, alerts, fallback_enabled=bool(fallback))
            return pause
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
        _wake.wait(min(WORKER_POLL_SECONDS, pause) if pause else WORKER_POLL_SECONDS)


def start_worker():
    if (_queue_enabled() and settings.PUBLIC and not settings.STAGING and not settings.REVIEW_MODE
            and (payssam_browser.requested() or _device())):
        # Renewed login state lives beside the private database, never in the repository.
        os.environ.setdefault('PAYSSAM_SESSION_FILE',
                              str(Path(settings.DB).resolve().with_name('payssam-session.json')))
        threading.Thread(target=_worker, name='card-invoices', daemon=True).start()


_INVOICE_ORDERS = f"""SELECT p.id AS order_id, p.duration, p.quantity, p.amount, p.created,
                              {order_items.ITEMS} AS items,
                              (SELECT invoice_code FROM card_invoice_jobs WHERE order_id=p.id) AS invoice_code,
                              s.id, s.name, s.phone
    FROM pass_orders p JOIN students s ON s.id=p.student_id
    WHERE {order_policy.UNPAID_CARD} AND NOT {order_policy.CANCEL_REQUESTED}"""


def _can_invoice(c, row):
    # An earlier invoice can settle between checkout, dispatch, claim and authorization.
    return order_items.of(row) or not is_trial(row['duration'], row['quantity'], row['amount']) or not order_policy.trial_purchase_blocker(c, row['id'])


def _order(c, order_id):
    row = c.execute(_INVOICE_ORDERS + ' AND p.id=?', (order_id,)).fetchone()
    if row and _can_invoice(c, row):
        return row


def _void_details(c, request_id):
    """Rebuild the exact original item only while its own request and payment are eligible."""
    request = c.execute("""SELECT r.order_id FROM pass_order_requests r
        JOIN card_invoice_voids v ON v.request_id=r.id AND v.order_id=r.order_id
        WHERE r.id=? AND r.kind='cancel' AND r.state='pending'""", (request_id,)).fetchone()
    if request:
        return _sent_details(c, request['order_id'])


def _sent_details(c, order_id):
    """Payment and cancellation must match the same bound, delivered invoice."""
    row = c.execute(f"""SELECT p.id AS order_id, p.duration, p.quantity, p.amount, s.id, s.name, s.phone,
                           {order_items.ITEMS} AS items,
                           j.binding, j.invoice_code, j.recipient_phone
        FROM pass_orders p
        JOIN students s ON s.id=p.student_id JOIN card_invoice_jobs j ON j.order_id=p.id
        WHERE p.id=? AND {order_policy.UNPAID_CARD}
          AND j.state='sent' AND j.sent_at IS NOT NULL AND j.invoice_code IS NOT NULL
          AND j.recipient_phone IS NOT NULL AND p.amount>1""", (order_id,)).fetchone()
    if row and _matches_binding(row, row):
        contact = _contact(row, row['recipient_phone'])
        if contact:
            return (*contact, _row_item(row),
                    row['amount'])


def _cancel_notice_destination(row):
    if _matches_binding(row, row):
        try:
            return _local_phone(row['recipient_phone'])
        except (ValueError, TypeError):
            pass


def _matches_binding(row, job):
    expected = _reference(row['order_id'], row, row['duration'], row['quantity'], row['amount'],
                          job['recipient_phone'], job['invoice_code'])
    return hmac.compare_digest(expected, job['binding'])


def _eligible(c, job, now, *, selected=None, manual=False):
    row = _order(c, job['order_id'])
    if not row:
        return 'stopped'
    window = queue.MANUAL_WINDOW if manual else queue.ORDER_WINDOW
    if not now - window < row['created'] <= now:
        return 'failed'
    destination = job['recipient_phone']
    if not _matches_binding(row, job) or not _contact(row, destination):
        return 'mismatch' if job['provider'] in ('playwright', queue.DEVICE_FALLBACK) else 'failed'
    if selected is not None:
        selected.append((row, destination))
    return 'valid'


def _pending_orders():
    now = time.time()
    with context.db() as c:
        rows = c.execute(_INVOICE_ORDERS + """
            AND p.created BETWEEN ? AND ?
            AND NOT EXISTS (SELECT 1 FROM card_invoice_jobs j WHERE j.order_id=p.id)""",
            (now - queue.ORDER_WINDOW, now))
        return [row for row in rows if _can_invoice(c, row)]


def _row_item(row):
    return _invoice_item(row['duration'], row['quantity'], row['amount'], code=row['invoice_code'],
                         items=order_items.of(row))


def _invoice_item(duration, quantity, amount, *, test=False, code=None, items=()):
    label = '체험 수강권' if not items and is_trial(duration, quantity, amount) else '영어 수강권'
    prefix = '[테스트] ' if test else ''
    suffix = f' [BES-{code}]' if code and not test else ''
    size = order_items.label(items or [dict(duration=duration, quantity=quantity)])
    return f'{prefix}{label} {size}{suffix}'


def _form(reference, name, phone, duration, quantity, amount, *, test=False, claim=None, code=None, items=()):
    return jsonify(orderId=reference, name=name, phone=phone, amount=str(amount),
                   formattedAmount=f'{amount:,}',
                   item=_invoice_item(duration, quantity, amount, test=test, code=code, items=items), test=test,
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
    return device_http.handle(event, primary_config=_configuration,
                              fallback_config=_fallback_configuration, device_config=_device,
                              queue_enabled=_queue_enabled, event_handler=_event,
                              rehearsal=_rehearsal, legacy_lookup=_legacy_lookup)


def _legacy_lookup(reference, webhook):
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
                                alerts=alerts, provider=provider, failure_message=failure_message,
                                fallback_enabled=(provider == 'playwright' and bool(_fallback_configuration())))


def _event(event, reference, *, provider='macrodroid'):
    claim = request.headers.get('X-Invoice-Claim', '')
    selected, alerts = [], []
    if provider == queue.DEVICE_FALLBACK and event != 'sent' and not _fallback_configuration():
        return context.error('Invoice unavailable.', 409)
    result = _transition_event(event, reference, claim, alerts, provider=provider, selected=selected)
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
    if not order_items.price_ok(row):
        return
    name = row['name'].strip()
    try:
        phone = _local_phone(row['phone'] if recipient_phone is None else recipient_phone)
    except ValueError:
        return
    if name and name.isprintable():
        return name, phone


def _verified_form(reference, row, claim=None, recipient_phone=None):
    if not order_items.price_ok(row):
        return context.error('Order unavailable.', 404)
    contact = _contact(row, recipient_phone)
    if not contact:
        return context.error('이름과 휴대폰 번호를 확인해 주세요.', 422)
    return _form(reference, *contact, row['duration'], row['quantity'], row['amount'], claim=claim,
                 code=row['invoice_code'], items=order_items.of(row))
