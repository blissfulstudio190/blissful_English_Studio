"""Confirm a Toss payment once before entering the shared settlement transaction."""
import base64
import json
import re
import time
from urllib.request import Request, urlopen

from flask import redirect, request

import studio_checkout_policy as checkout_policy
import studio_request_context as context
import studio_settings as settings
from studio_paid_orders import complete_paid_order
from studio_request_context import review_request


def payment_success():
    ident = request.args.get('orderId', '')
    key = request.args.get('paymentKey', '')
    amount = request.args.get('amount', '')
    review = review_request()
    landing = ('/review' if review else ('/studio' if settings.REVIEW_MODE else '/')) + '?result='
    if (not checkout_policy.checkout_enabled() or not re.fullmatch(r'bundle_[0-9a-f]{32}', ident)
            or not key or len(key) > 300 or not re.fullmatch(r'[0-9]{1,12}', amount)):
        return redirect(landing + 'failed')
    amount = int(amount)
    with context.db() as c:
        c.execute('BEGIN IMMEDIATE')
        order = c.execute('SELECT * FROM pass_orders WHERE id=?', (ident,)).fetchone()
        account = context.student(c)
        if not order or not account or order['student_id'] != account['id'] or order['amount'] != amount:
            return redirect(landing + 'failed')
        if order['status'] == 'paid':
            return redirect(landing + 'paid&ref=' + ident)
        if order['status'] != 'pending':
            return redirect(landing + 'review&ref=' + ident)
        c.execute("UPDATE pass_orders SET status='processing',paymentKey=? WHERE id=?", (key, ident))
        c.commit()
    try:
        payload = json.dumps({'paymentKey': key, 'orderId': ident, 'amount': amount}).encode()
        secret = settings.REVIEW_SECRET if review else settings.SECRET
        token = base64.b64encode((secret + ':').encode()).decode()
        req = Request('https://api.tosspayments.com/v1/payments/confirm', data=payload, method='POST',
                      headers={'Authorization': 'Basic ' + token, 'Content-Type': 'application/json',
                               'Idempotency-Key': ident})
        with urlopen(req, timeout=15) as response:
            result = json.load(response)
        confirmed = (result.get('status') == 'DONE' and result.get('orderId') == ident
                     and result.get('totalAmount') == amount and result.get('paymentKey') == key)
    except Exception:
        confirmed = False

    live = (not review and not settings.STAGING and not settings.REVIEW_MODE
            and settings.CLIENT.startswith('live_') and settings.SECRET.startswith('live_'))
    with context.db() as c:
        c.execute('BEGIN IMMEDIATE')
        paid = confirmed and complete_paid_order(c, order, prior='processing', reference=key,
            paid_at=time.time(), method=str(result.get('method') or 'Unknown')[:60],
            live=live, notify_student=not review)
        if not paid:
            c.execute("""UPDATE pass_orders SET status='review',remaining=0
                WHERE id=? AND status='processing' AND paymentKey=?""", (ident, key))
        c.commit()
    response = redirect(landing + ('paid' if paid else 'review') + '&ref=' + ident)
    if not (paid and live and settings.PUBLIC and amount > 1):
        return response
    from studio_notification_dispatch import attach_committed_teacher_notices
    return attach_committed_teacher_notices(response, ('purchase:' + ident,))


def payment_fail():
    # A failed redirect does not grant passes.
    return redirect(('/review' if review_request() else ('/studio' if settings.REVIEW_MODE else '/'))+'?result=failed')


def register_routes(app):
    app.get('/payment/success')(payment_success)
    app.get('/payment/fail')(payment_fail)
