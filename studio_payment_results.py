import base64
import json
import re
import time
from urllib.request import Request, urlopen

from flask import redirect, request

import studio_checkout_policy as checkout_policy
import studio_notice_visibility as notice_visibility
from studio_order_receipts import issue_paid_receipt
import studio_request_context as context
import studio_settings as settings
from studio_passes import issued_pass_validity
from studio_request_context import review_request


def payment_success():
    ident=request.args.get('orderId','');key=request.args.get('paymentKey','');amount=request.args.get('amount','')
    if not checkout_policy.checkout_enabled() or not re.fullmatch(r'bundle_[0-9a-f]{32}',ident) or not key or len(key)>300 or not amount.isdigit(): return redirect(('/review' if review_request() else ('/studio' if settings.REVIEW_MODE else '/'))+'?result=failed')
    with context.db() as c:
        c.execute('BEGIN IMMEDIATE'); r=c.execute('SELECT * FROM pass_orders WHERE id=?',(ident,)).fetchone(); account=context.student(c)
        if not r or not account or r['student_id']!=account['id'] or r['amount']!=int(amount): c.rollback();return redirect(('/review' if review_request() else ('/studio' if settings.REVIEW_MODE else '/'))+'?result=failed')
        if r['status']=='paid': c.rollback();return redirect(('/review' if review_request() else ('/studio' if settings.REVIEW_MODE else '/'))+'?result=paid&ref='+ident)
        if r['status']!='pending': c.rollback();return redirect(('/review' if review_request() else ('/studio' if settings.REVIEW_MODE else '/'))+'?result=review&ref='+ident)
        c.execute("UPDATE pass_orders SET status='processing',paymentKey=? WHERE id=?",(key,ident));c.commit()
    try:
        payload=json.dumps({'paymentKey':key,'orderId':ident,'amount':int(amount)}).encode();token=base64.b64encode(((settings.REVIEW_SECRET if review_request() else settings.SECRET)+':').encode()).decode()
        req=Request('https://api.tosspayments.com/v1/payments/confirm',data=payload,headers={'Authorization':'Basic '+token,'Content-Type':'application/json','Idempotency-Key':ident},method='POST')
        with urlopen(req,timeout=15) as response: result=json.load(response)
        paid=result.get('status')=='DONE' and result.get('orderId')==ident and result.get('totalAmount')==int(amount) and result.get('paymentKey')==key
        status='paid' if paid else 'review'
    except Exception: status='review'
    notify_teacher = False
    with context.db() as c:
        c.execute('BEGIN IMMEDIATE')
        expiry,weeks=issued_pass_validity(r['duration'],r['amount'],r['quantity'])
        changed=c.execute("UPDATE pass_orders SET status=?,remaining=CASE WHEN ?='paid' THEN quantity ELSE 0 END,expires_at=CASE WHEN ?='paid' THEN ? ELSE expires_at END,validity_weeks=CASE WHEN ?='paid' THEN ? ELSE validity_weeks END WHERE id=? AND status='processing'",(status,status,status,expiry,status,weeks,ident))
        if changed.rowcount and status=='paid':
            live=not review_request() and not settings.STAGING and not settings.REVIEW_MODE and settings.CLIENT.startswith('live_') and settings.SECRET.startswith('live_')
            method=str(result.get('method') or 'Unknown')[:60]
            c.execute("INSERT OR IGNORE INTO accounting_payments(order_id,paid_at,method,live) VALUES(?,?,?,?)",(ident,time.time(),method,int(live)))
            if live and r['amount'] > 1:
                issue_paid_receipt(c, ident, r['student_id'])
            if not review_request(): notice_visibility.queue_content_notification(c,'payment_notice',ident,owner=r['student_id'])
            notify_teacher = live and settings.PUBLIC and r['amount'] > 1
        c.commit()
    response = redirect(('/review' if review_request() else ('/studio' if settings.REVIEW_MODE else '/'))+'?result='+status+'&ref='+ident)
    if not notify_teacher:
        return response
    from studio_notification_dispatch import attach_committed_teacher_notices
    return attach_committed_teacher_notices(response, ('purchase:' + ident,))


def payment_fail():
    # A failed redirect does not grant passes.
    return redirect(('/review' if review_request() else ('/studio' if settings.REVIEW_MODE else '/'))+'?result=failed')


def register_routes(app):
    app.get('/payment/success')(payment_success)

    app.get('/payment/fail')(payment_fail)
