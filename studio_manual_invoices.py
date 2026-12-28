"""Teacher-only, one-shot fallback after a conclusively unsent Playwright failure."""
import re
import time

from flask import jsonify, request

import studio_card_invoices as invoices
import studio_checkout_policy as checkout_policy
import studio_invoice_queue as queue
import studio_payssam_browser as payssam_browser
import studio_request_context as context
import studio_settings as settings


def _live():
    return settings.PUBLIC and not settings.STAGING and not settings.REVIEW_MODE


def available():
    return _live() and payssam_browser.requested() and checkout_policy.card_request_enabled()


def _eligible(c, job, now):
    return invoices._eligible(c, job, now, manual=True)


def _inspect(c, order_id, now):
    job = queue.manual_fallback_job(c, order_id, now)
    selected = []
    if not job or invoices._eligible(c, job, now, selected=selected, manual=True) != 'valid':
        return context.error('직접 발송할 수 있는 미발송 주문이 아닙니다.', 409)
    row, destination = selected[0]
    contact = invoices._contact(row, destination)
    return jsonify(binding=job['binding'], name=contact[0], phone=contact[1],
                   amount=row['amount'], item=invoices._invoice_item(row['duration'], row['quantity'], row['amount'],
                                                                    code=job['invoice_code']))


def _token(value):
    return isinstance(value, str) and bool(re.fullmatch('[0-9a-f]{32}', value))


def _grant(c, order_id, data, now, alerts):
    binding = data.get('binding')
    if data.get('verified') is not True or not _token(binding):
        return context.error('결제선생 발송 내역에서 미발송을 먼저 확인해 주세요.', 400)
    result = queue.grant_manual(c, order_id, binding, now, _eligible, alerts=alerts)
    if not result:
        return context.error('주문이 변경되었거나 다른 발송이 진행 중입니다. 발송하지 마세요.', 409)
    return jsonify(delivery=result[0], claim=result[1], deadline=result[2])


def _result(c, order_id, action, data, now, alerts):
    delivery, claim = data.get('delivery'), data.get('claim')
    if (not _token(delivery) or not _token(claim)
            or (action == 'sent' and data.get('verified') is not True)):
        return context.error('발송 결과 확인이 필요합니다.', 400)
    if not c.execute("SELECT 1 FROM card_invoice_jobs WHERE order_id=? AND delivery=?",
                     (order_id, delivery)).fetchone():
        return context.error('Invalid order.', 409)
    result = queue.transition(c, action, delivery, claim, now, _eligible,
                              provider='manual', alerts=alerts)
    if not result:
        return context.error('결과를 기록할 수 없습니다. 재발송하지 마세요.', 409)
    return jsonify(ok=True)


def handle(order_id, action):
    """Operator checks actual provider history; no provider API or settlement."""
    if not _live():
        return context.error('운영 관리자만 이용할 수 있습니다.', 403)
    if action not in ('inspect', 'grant', 'sent', 'review'):
        return context.error('Not found.', 404)
    if action in ('inspect', 'grant') and not available():
        return context.error('직접 발송 기능이 비활성 상태입니다.', 409)
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return context.error('Invalid request.', 400)
    now = time.time()
    alerts = []
    with context.db() as c:
        if action == 'inspect':
            return _inspect(c, order_id, now)
        response = (_grant(c, order_id, data, now, alerts) if action == 'grant'
                    else _result(c, order_id, action, data, now, alerts))
    invoices._send_alerts(alerts)
    invoices._wake.set()
    return response
