"""Opt-in Galaxy handoff for new card requests. No payment or invoice write access."""
import hmac
import http.client
import json
import logging
import os
import re
import time

from flask import jsonify, request

import studio_checkout_policy as checkout_policy
import studio_member_phone as member_phone
import studio_request_context as context
import studio_settings as settings


_HOST = 'trigger.macrodroid.com'
_WINDOW = 30 * 60
_LOG = logging.getLogger(__name__)


def _configuration():
    if not checkout_policy.card_request_enabled():
        return None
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


def _reference(order_id, student, duration, quantity, amount):
    # Bind the alias to this order and contact without storing another copy of either.
    fields = [order_id, student['id'], student['name'], student['phone'], duration, quantity, amount]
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
        finally:
            connection.close()
    except (OSError, http.client.HTTPException, ValueError):
        _LOG.warning('MacroDroid card alert failed. Check pending card orders manually.')


def schedule_alert(response, order_id, student, duration, quantity, amount):
    config = _configuration()
    if config:
        path, _ = config
        reference = _reference(order_id, student, duration, quantity, amount)
        response.call_on_close(lambda: _notify(path, reference))


def _pending_orders():
    now = time.time()
    with context.db() as c:
        return c.execute("""SELECT p.id AS order_id, p.duration, p.quantity, p.amount,
                                   s.id, s.name, s.phone
            FROM pass_orders p JOIN students s ON s.id=p.student_id
            WHERE p.created BETWEEN ? AND ? AND p.status='card_pending'
              AND p.payment_method='card' AND p.remaining=0 AND p.paymentKey IS NULL
              AND NOT EXISTS (SELECT 1 FROM accounting_payments a WHERE a.order_id=p.id)""",
                         (now - _WINDOW, now)).fetchall()


def _form(reference, name, phone, duration, quantity, amount, *, test=False):
    label = '체험 수강권' if quantity == 1 else '1:1 영어 수강권'
    prefix = '[테스트] ' if test else ''
    return jsonify(orderId=reference, name=name, phone=phone, amount=str(amount),
                   formattedAmount=f'{amount:,}',
                   item=f'{prefix}{label} {duration}분 × {quantity}회', test=test)


def _rehearsal(reference):
    # Keep the original rehearsal and allow each bundle to be checked on a phone
    # without a checkout, a DB read or a dialable number.
    for (duration, quantity), amount in settings.BUNDLE_PRICES.items():
        if reference == f'TEST{duration}x{quantity}' or (reference == 'TEST003' and (duration, quantity) == (50, 4)):
            return _form(reference, '테스트', '010', duration, quantity, amount, test=True)
    return context.error('Invalid test reference.', 400)


def invoice_details():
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
    if reference.startswith('TEST'):
        return _rehearsal(reference)
    if not re.fullmatch('[0-9a-f]{32}', reference):
        return context.error('Invalid order reference.', 400)
    orders = _pending_orders()
    # Legacy notification taps still use a single shared order variable.
    if webhook is None and len(orders) > 1:
        return context.error('주문이 여러 건입니다. 관리자 화면에서 개별 확인해 주세요.', 409)
    for row in orders:
        expected = _reference(row['order_id'], row, row['duration'], row['quantity'], row['amount'])
        if hmac.compare_digest(reference, expected):
            return _verified_form(reference, row)
    return context.error('Order unavailable.', 404)


def _verified_form(reference, row):
    duration, quantity, amount = row['duration'], row['quantity'], row['amount']
    if settings.BUNDLE_PRICES.get((duration, quantity)) != amount:
        return context.error('Order unavailable.', 404)
    name = row['name'].strip()
    try:
        phone = '0' + member_phone.trial_phone(row['phone'])[3:]
    except ValueError:
        return context.error('휴대폰 번호를 확인해 주세요.', 422)
    if not name or not name.isprintable():
        return context.error('이름을 확인해 주세요.', 422)
    return _form(reference, name, phone, duration, quantity, amount)
