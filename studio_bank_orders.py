import os
import time
import unicodedata

from flask import jsonify, request

import studio_cash_receipts as cash_receipts
import studio_checkout_policy as checkout_policy
from studio_order_policy import UNPAID_CARD
import studio_pass_checkout as pass_checkout
import studio_invoice_queue as invoice_queue
import studio_request_context as context
import studio_settings as settings
from studio_bank_matching import bank_display_name, bank_match_name, bank_name_keys
from studio_request_context import body, error


def register_routes(app):
    @app.get('/api/student/bank-order/status')
    def student_bank_order_status():
        ident=request.args.get('id','')
        if not ident or len(ident)>100: return error('주문을 확인해 주세요.')
        with context.db() as c:
            account=context.student(c)
            if not account: return error('로그인해 주세요.',401)
            order=c.execute("SELECT id,status,bank_auto,bank_depositor,created,amount,duration,quantity,bank_cancel_requested_at FROM pass_orders WHERE id=? AND student_id=? AND payment_method='bank'",(ident,account['id'])).fetchone()
            if not order: return error('주문을 찾을 수 없습니다.',404)
            response=jsonify(order=dict(order))
            response.headers['Cache-Control']='no-store'
            return response

    @app.post('/api/student/bank-order/cancel-request')
    def student_bank_order_cancel_request():
        if not context.is_live_member_environment():
            return error('정식 운영 주문에서만 취소를 요청할 수 있습니다.',403)
        x=body(); ident=x.get('id')
        if not isinstance(ident,str) or not ident or len(ident)>100 or x.get('not_transferred') is not True:
            return error('입금하지 않은 주문인지 확인해 주세요.')
        with context.db(settings.DB) as c:
            c.execute('BEGIN IMMEDIATE')
            account=context.student(c)
            if not account: return error('로그인해 주세요.',401)
            order=c.execute("SELECT status,bank_cancel_requested_at FROM pass_orders WHERE id=? AND student_id=? AND payment_method='bank'",(ident,account['id'])).fetchone()
            if not order: return error('주문을 찾을 수 없습니다.',404)
            if order['status']!='bank_pending': return error('이미 처리된 주문입니다. 충전 내역을 확인해 주세요.',409)
            # A transfer can be in flight even if the student reports no deposit.
            # Keep the order matchable until staff verify the bank ledger.
            c.execute("UPDATE pass_orders SET bank_cancel_requested_at=COALESCE(bank_cancel_requested_at,?) WHERE id=? AND status='bank_pending'",(time.time(),ident))
            c.commit()
        return jsonify(ok=True)

    @app.post('/api/student/bank-order/delete')
    def student_bank_order_delete():
        # Immediate soft-cancel: retain order history and reconciliation ambiguity.
        if not context.is_live_member_environment():
            return error('정식 운영 주문에서만 삭제할 수 있습니다.',403)
        x=body(); ident=x.get('id')
        if not isinstance(ident,str) or not ident or len(ident)>100:
            return error('주문을 확인해 주세요.')
        with context.db(settings.DB) as c:
            c.execute('BEGIN IMMEDIATE')
            account=context.student(c)
            if not account: return error('로그인해 주세요.',401)
            order=c.execute("SELECT status,bank_reference FROM pass_orders WHERE id=? AND student_id=? AND payment_method='bank'",(ident,account['id'])).fetchone()
            if not order: return error('주문을 찾을 수 없습니다.',404)
            if order['status']=='bank_rejected': return jsonify(ok=True,status='bank_rejected')
            if order['status']!='bank_pending' or order['bank_reference'] or c.execute("SELECT 1 FROM accounting_payments WHERE order_id=?",(ident,)).fetchone():
                return error('이미 결제되었거나 처리된 주문은 삭제할 수 없습니다.',409)
            c.execute("UPDATE pass_orders SET status='bank_rejected',remaining=0,bank_cancel_requested_at=COALESCE(bank_cancel_requested_at,?) WHERE id=? AND status='bank_pending'",(time.time(),ident))
            cash_receipts.reject(c,ident)
            c.commit()
        return jsonify(ok=True,status='bank_rejected')

    @app.post('/api/student/card-order/delete')
    def student_card_order_delete():
        if not checkout_policy.card_request_enabled(): return error('정식 운영 주문에서만 삭제할 수 있습니다.',403)
        ident=body().get('id')
        if not isinstance(ident,str) or not ident: return error('주문을 확인해 주세요.')
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            account=context.student(c)
            if not account: return error('로그인해 주세요.',401)
            row=c.execute(f"""SELECT p.status,({UNPAID_CARD}) AS unpaid,j.state AS invoice_state
                              FROM pass_orders p LEFT JOIN card_invoice_jobs j ON j.order_id=p.id
                              WHERE p.id=? AND p.student_id=? AND p.payment_method='card'""",
                          (ident,account['id'])).fetchone()
            if not row: return error('주문을 찾을 수 없습니다.',404)
            if row['status']=='card_cancelled': return jsonify(ok=True,status='card_cancelled')
            if not row['unpaid']:
                return error('이미 결제되었거나 처리된 주문입니다.',409)
            # This transaction and the device's one-shot send grant serialize on SQLite.
            if row['invoice_state'] is not None:
                if not invoice_queue.can_cancel(row['invoice_state']):
                    return error('지금은 주문을 취소할 수 없습니다. 변경은 스튜디오에 문의해 주세요.',409)
                c.execute("UPDATE card_invoice_jobs SET state='stopped',deadline=0 WHERE order_id=?",(ident,))
            c.execute("UPDATE pass_orders SET status='card_cancelled',remaining=0 WHERE id=?",(ident,))
            c.commit()
        return jsonify(ok=True,status='card_cancelled')

    @app.post('/api/student/bank-order/depositor')
    def student_bank_order_depositor():
        if not context.is_live_member_environment():
            return error('정식 운영 주문에서만 수정할 수 있습니다.',403)
        x=body(); ident=x.get('id'); raw=x.get('depositor')
        if not isinstance(ident,str) or not isinstance(raw,str): return error('입금자명을 입력해 주세요.')
        name=bank_display_name(raw)
        if not 1<=len(name)<=60 or any(unicodedata.category(ch).startswith('C') for ch in name):
            return error('입금자명을 확인해 주세요.')
        token=os.environ.get('BANKAPI_RELAY_TOKEN','').strip()
        if len(token)<32: return error('현재 입금 확인 설정을 점검 중입니다.',503)
        with context.db(settings.DB) as c:
            c.execute('BEGIN IMMEDIATE')
            account=context.student(c)
            if not account: return error('로그인해 주세요.',401)
            order=c.execute("SELECT * FROM pass_orders WHERE id=? AND student_id=? AND payment_method='bank'",(ident,account['id'])).fetchone()
            if not order: return error('주문을 찾을 수 없습니다.',404)
            if order['status']!='bank_pending' or order['bank_auto']!=1 or time.time()>order['created']+86400:
                return error('입금 확인 대기 중인 24시간 이내 주문만 수정할 수 있습니다.',409)
            old=bank_display_name(order['bank_depositor'])
            if old==name: return jsonify(ok=True,depositor=name)
            if bank_match_name(old)==bank_match_name(name):
                c.execute("UPDATE pass_orders SET bank_depositor=? WHERE id=? AND status='bank_pending'",(name,ident))
                c.commit()
                return jsonify(ok=True,depositor=name)
            if pass_checkout.bank_name_conflict(c, account['id'], order['amount'], name, order['created'], ident):
                return error('입금 확인이 겹칠 수 있는 다른 주문이 있습니다. 고객센터에 문의해 주세요.',409)
            if old:
                c.execute('INSERT OR IGNORE INTO bankapi_prior_names VALUES(?,?)',(ident,bank_name_keys(old,token)[0]))
            c.execute('UPDATE pass_orders SET bank_depositor=? WHERE id=? AND status=?',(name,ident,'bank_pending'))
            c.commit()
        return jsonify(ok=True,depositor=name)
