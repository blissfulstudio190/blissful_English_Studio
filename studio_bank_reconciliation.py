"""Match relay deposits and issue opted-in passes in the same SQLite transaction."""
import hmac
import os
import time
from studio_notification_state import record_order_notice
from collections import defaultdict

from flask import jsonify, request

import studio_cash_receipts as cash_receipts
import studio_checkout_policy as checkout_policy
import studio_notice_visibility as notice_visibility
from studio_order_receipts import issue_paid_receipt
import studio_request_context as context
import studio_settings as settings
from studio_bank_relay import bank_candidates, parse_deposits
from studio_passes import issued_pass_validity
from studio_request_context import auth, body, error, teacher_required


# Authenticated bank relay. Preview never issues passes; reconciliation requires explicit opt-in.
def reconcile_deposits(c, current, txs, token, op):
    # Include all bank orders in the time window, including manual/paid/rejected,
    # so a deposit plausibly belonging to another order is never reassigned.
    orders=c.execute("SELECT p.id,p.student_id,p.duration,p.quantity,p.amount,p.created,p.bank_depositor,p.bank_auto,p.status,p.bank_reference,a.paid_at,a.live AS paid_live FROM pass_orders p LEFT JOIN accounting_payments a ON a.order_id=p.id WHERE p.payment_method='bank' AND p.created>=?",(current-9*86400,)).fetchall()
    used={r[0].removeprefix('bankapi:') for r in c.execute("SELECT bank_reference FROM pass_orders WHERE bank_reference IS NOT NULL")}
    prior_names=defaultdict(set)
    for prior in c.execute('SELECT n.order_id,n.digest FROM bankapi_prior_names n JOIN pass_orders p ON p.id=n.order_id WHERE p.created>=?',(current-9*86400,)):
        prior_names[prior['order_id']].add(prior['digest'])
    candidates = issued = 0
    purchase_keys = []
    for row, ref, stamp in bank_candidates(orders, txs, token, used, prior_names):
        candidates += 1
        if op != 'reconcile' or row['bank_auto'] != 1 or ref in used:
            continue
        expiry,weeks=issued_pass_validity(row['duration'],row['amount'],row['quantity'],current)
        changed=c.execute("UPDATE pass_orders SET status='paid',remaining=quantity,expires_at=?,validity_weeks=?,bank_reference=? WHERE id=? AND status='bank_pending' AND bank_auto=1",(expiry,weeks,'bankapi:'+ref,row['id']))
        if changed.rowcount!=1: continue
        c.execute("INSERT INTO accounting_payments(order_id,paid_at,method,live) VALUES(?,?,?,1)",(row['id'],stamp,'Bank transfer'))
        notice_visibility.queue_content_notification(c,'payment_notice',row['id'],owner=row['student_id'])
        cash_receipts.queue(c,row['id'])
        if row['amount'] > 1:
            issue_paid_receipt(c, row['id'], row['student_id'])
            purchase_keys.append('purchase:' + row['id'])
        used.add(ref); issued+=1
    return candidates, issued, purchase_keys


def register_routes(app):
    @app.post('/api/internal/bankapi/preview')
    def bankapi_preview():
        token=os.environ.get('BANKAPI_RELAY_TOKEN','').strip()
        if not settings.BANK_ENABLED or not settings.PUBLIC or settings.STAGING or settings.REVIEW_MODE or len(token)<32 or not hmac.compare_digest(request.headers.get('Authorization','').encode(),('Bearer '+token).encode()):
            return error('Not available.',403)
        if request.content_length is None or request.content_length>200000:
            return error('Invalid batch.',400)
        try:
            x=body()
            op=x.get('operation')
            if op=='ping':
                return jsonify(ok=True,mode='read_only',issued=0,automatic_enabled=checkout_policy.bank_auto_enabled())
            if op not in ('preview','reconcile'): raise ValueError()
            if op=='reconcile' and not checkout_policy.bank_auto_enabled(): return error('Automatic issuance disabled.',409)
            current = time.time()
            txs = parse_deposits(x.get('deposits'), current)
        except (ValueError,TypeError):
            return error('Invalid batch.',400)
        with context.db(settings.DB) as c:
            c.execute('BEGIN IMMEDIATE')
            candidates, issued, purchase_keys = reconcile_deposits(c, current, txs, token, op)
            mode='automatic' if op=='reconcile' else 'read_only'
            c.execute("INSERT INTO bankapi_sync_state(id,checked,mode,received,candidates,issued) VALUES(1,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET checked=excluded.checked,mode=excluded.mode,received=excluded.received,candidates=excluded.candidates,issued=excluded.issued",(current,mode,len(txs),candidates,issued))
            c.commit()
        if op=='reconcile': checkout_policy.process_cash_receipt_queue()
        response = jsonify(ok=True,mode=mode,received=len(txs),candidate_orders=candidates,issued=issued)
        if not purchase_keys:
            return response
        from studio_notification_dispatch import attach_committed_teacher_notices
        return attach_committed_teacher_notices(response, purchase_keys)

    @app.get('/api/admin/bank-test-members')
    @teacher_required('관리자 로그인 후 이용해 주세요.')
    def admin_bank_test_members():
        with context.db(settings.DB) as c:
            return jsonify(members=[dict(r) for r in c.execute("SELECT s.id,s.name,s.email,COALESCE(t.enabled,0) AS enabled FROM students s LEFT JOIN bankapi_test_members t ON t.owner=s.id WHERE s.verified=1 AND s.id NOT LIKE 'trialguest_%' ORDER BY s.name,s.id")])

    @app.post('/api/admin/bank-test-members')
    def admin_bank_test_member_set():
        if not auth() or not settings.PUBLIC or settings.STAGING or settings.REVIEW_MODE: return error('관리자 로그인 후 이용해 주세요.',403)
        x=body(); owner=x.get('owner'); enabled=x.get('enabled')
        if type(enabled) is not bool or not isinstance(owner,str): return error('테스트 계정을 선택해 주세요.')
        with context.db(settings.DB) as c:
            c.execute('BEGIN IMMEDIATE')
            if not c.execute("SELECT 1 FROM students WHERE id=? AND verified=1 AND id NOT LIKE 'trialguest_%'",(owner,)).fetchone(): return error('회원 계정을 찾을 수 없습니다.',404)
            c.execute('INSERT INTO bankapi_test_members VALUES(?,?) ON CONFLICT(owner) DO UPDATE SET enabled=excluded.enabled',(owner,int(enabled)))
            c.commit()
        return jsonify(ok=True)

    @app.post('/api/admin/bank-transfer')
    def admin_bank_transfer():
        if not auth() or not settings.PUBLIC or settings.STAGING or settings.REVIEW_MODE: return error('관리자 로그인 후 이용해 주세요.',403)
        x=body(); ident=x.get('id')
        if x.get('action')!='reject' or x.get('verified') is not True:
            return error('입금 확인 및 수강권 지급은 자동으로 처리됩니다.',400)
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            r=c.execute("SELECT status,bank_cancel_requested_at FROM pass_orders WHERE id=? AND payment_method='bank'",(ident,)).fetchone()
            if not r or r['status']!='bank_pending': return error('이미 처리되었거나 없는 주문입니다.',409)
            c.execute("UPDATE pass_orders SET status='bank_rejected',remaining=0 WHERE id=?",(ident,))
            cash_receipts.reject(c,ident)
            keys = []
            if r['bank_cancel_requested_at'] is not None:
                keys.append(record_order_notice(c, ident, 'bank-cancelled', '계좌이체 주문 취소가 완료되었습니다.', time.time()))
            c.commit()
        from studio_notification_dispatch import attach_committed_teacher_notices
        return attach_committed_teacher_notices(jsonify(ok=True,status='bank_rejected'), keys)
