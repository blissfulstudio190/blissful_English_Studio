from flask import jsonify

import studio_cash_receipts as cash_receipts
import studio_checkout_policy as checkout_policy
import studio_request_context as context
import studio_settings as settings
from studio_request_context import body, error, review_request, teacher_required


def register_routes(app):
    @app.post('/api/student/test-cash-receipt')
    def student_test_cash_receipt():
        # Explicitly requested receipt for an already settled, authorized 1-won test.
        # Never bulk backfill or retry a provider mutation that might have succeeded.
        if not checkout_policy.cash_receipts_enabled(): return error('현금영수증 발급을 이용할 수 없습니다.',503)
        x=body(); ident=x.get('id')
        if not isinstance(ident,str) or not ident: return error('주문을 확인해 주세요.')
        try: selected=cash_receipts.choice(x,1)
        except ValueError as e: return error(str(e))
        if selected is None: return error('현금영수증 발급 유형과 번호를 입력해 주세요.')
        with context.db(settings.DB) as c:
            c.execute('BEGIN IMMEDIATE')
            account=context.student(c)
            if not account: return error('로그인해 주세요.',401)
            if not checkout_policy.bank_test_allowed(c,account['id']): return error('테스트 계정에서만 이용할 수 있습니다.',403)
            order=c.execute("""SELECT p.id FROM pass_orders p JOIN accounting_payments a ON a.order_id=p.id AND a.live=1
            WHERE p.id=? AND p.student_id=? AND p.amount=1 AND p.status='paid' AND p.payment_method='bank'
            AND p.bank_reference LIKE 'bankapi:%'""",(ident,account['id'])).fetchone()
            if not order: return error('결제 완료된 테스트 주문을 찾을 수 없습니다.',404)
            if cash_receipts.summary(c,ident): return error('이미 발급 요청한 주문입니다. 발급 상태를 확인해 주세요.',409)
            cash_receipts.remember(c,ident,selected)
            cash_receipts.queue(c,ident)
            c.commit()
        checkout_policy.process_cash_receipt_queue()
        with context.db(settings.DB) as c: return jsonify(ok=True,cash_receipt=cash_receipts.summary(c,ident))

    @app.post('/api/admin/cash-receipt')
    @teacher_required('관리자 로그인 후 이용해 주세요.')
    def admin_cash_receipt():
        if settings.STAGING or settings.REVIEW_MODE or review_request(): return error('정식 운영에서만 발급할 수 있습니다.',403)
        x=body(); ident=x.get('id'); action=x.get('action')
        if not isinstance(ident,str) or not ident or len(ident)>200 or action not in ('issue','record_external') or x.get('verified') is not True:
            return error('실제 결제 및 현금영수증 발급 정보를 확인해 주세요.')
        if action=='issue' and not checkout_policy.cash_receipts_enabled():
            return error('페이싱크 발급 연동을 이용할 수 없습니다. 홈택스 발급 후 기록은 가능합니다.',503)
        try:
            with context.db(settings.DB) as c:
                c.execute('BEGIN IMMEDIATE')
                order=c.execute("""SELECT p.* FROM pass_orders p JOIN accounting_payments a ON a.order_id=p.id AND a.live=1
                WHERE p.id=? AND p.amount>0 AND p.status='paid' AND p.payment_method='bank'""",(ident,)).fetchone()
                if not order: return error('실제 결제가 확인된 계좌이체 주문만 처리할 수 있습니다.',409)
                kind=x.get('cash_receipt_type')
                if kind not in ('personal','corporate','self'): return error('발급 유형을 선택해 주세요.')
                if action=='issue':
                    if not order['bank_reference']: return error('입금 확인 기록이 필요합니다.',409)
                    selected=('PERSONAL','',1) if kind=='self' else cash_receipts.choice(x,order['amount'])
                    cash_receipts.manual_request(c,ident,selected)
                else:
                    approval=x.get('approval')
                    if not isinstance(approval,str): return error('실제 국세청 승인번호를 입력해 주세요.')
                    cash_receipts.record_external(c,ident,'CORPORATE' if kind=='corporate' else 'PERSONAL',approval.strip(),kind=='self')
                c.commit()
            if action=='issue': checkout_policy.process_cash_receipt_queue()
            with context.db(settings.DB) as c: return jsonify(ok=True,cash_receipt=cash_receipts.summary(c,ident))
        except (ValueError,TypeError) as e: return error(str(e),409)

    @app.get('/api/student/cash-receipt/<ident>')
    def student_cash_receipt(ident):
        if not checkout_policy.cash_receipts_enabled(): return error('현금영수증을 확인할 수 없습니다.',403)
        with context.db(settings.DB) as c:
            account=context.student(c)
            if not account: return error('로그인해 주세요.',401)
            if not c.execute('SELECT 1 FROM pass_orders WHERE id=? AND student_id=?',(ident,account['id'])).fetchone(): return error('현금영수증을 찾을 수 없습니다.',404)
            try: url=cash_receipts.document(c,ident)
            except Exception: url=None
            if not url: return error('현금영수증 발급 상태를 확인해 주세요.',409)
            response=jsonify(url=url);response.headers['Cache-Control']='private, no-store';return response
