import json
import time
from datetime import date, datetime

from flask import jsonify

import studio_order_requests as order_requests
import studio_cash_receipts as cash_receipts
import studio_checkout_policy as checkout_policy
import studio_notice_visibility as notice_visibility
import studio_pass_orders as pass_orders
import studio_request_context as context
import studio_settings as settings
from studio_passes import lesson_end
from studio_request_context import body, error, teacher_required


def register_routes(app):
    @app.post('/api/admin/pass-expiry')
    @teacher_required('Teacher login required.')
    def admin_pass_expiry():
        try:
            x=body(); ident=x.get('id'); value=x.get('expires_on'); reason='Teacher manual expiry update'
            if not isinstance(ident,str) or not ident or len(ident)>200 or not isinstance(value,str) or len(value)!=10:
                return error('만료일과 수강권 정보를 확인해 주세요.')
            day=date.fromisoformat(value)
            if day.isoformat()!=value: return error('만료일 형식을 확인해 주세요.')
            new_expiry=datetime(day.year,day.month,day.day,23,59,59,tzinfo=settings.KST).timestamp()
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE')
                order=c.execute('SELECT * FROM pass_orders WHERE id=?',(ident,)).fetchone()
                if not order: return error('수강권을 찾을 수 없습니다.',404)
                if order['status'] not in ('paid','demo') or order['amount']==1:
                    return error('결제가 완료된 일반 수강권만 변경할 수 있습니다.',409)
                paid=c.execute('SELECT paid_at FROM accounting_payments WHERE order_id=?',(ident,)).fetchone()
                if new_expiry<(paid['paid_at'] if paid and paid['paid_at'] is not None else order['created']):
                    return error('결제일 또는 지급일 이전으로 변경할 수 없습니다.',409)
                for booking in c.execute("SELECT * FROM bookings WHERE student_id=? AND status IN ('paid','demo','pending','processing','review') AND (date || 'T' || end)>?",(order['student_id'],context.now().strftime('%Y-%m-%dT%H:%M'))):
                    allocations=json.loads(booking['pass_allocations']) if booking['pass_allocations'] else [[booking['pass_order'],1]]
                    if any(oid==ident for oid,_ in allocations) and lesson_end(booking['date'],booking['start'],booking['duration'])>new_expiry:
                        return error('이 수강권에 연결된 예정·진행 중 수업보다 이전으로 변경할 수 없습니다.',409)
                if order['expires_at']!=new_expiry:
                    c.execute('UPDATE pass_orders SET expires_at=?,validity_weeks=NULL WHERE id=?',(new_expiry,ident))
                    c.execute('INSERT INTO pass_expiry_events(order_id,old_expiry,new_expiry,reason,created) VALUES(?,?,?,?,?)',(ident,order['expires_at'],new_expiry,reason,time.time()))
                c.commit()
            return jsonify(ok=True,expires_at=new_expiry)
        except (ValueError,TypeError,OverflowError,OSError): return error('만료일 또는 수강권 정보를 확인해 주세요.')

    @app.post('/api/admin/pass-refund')
    @teacher_required('Teacher login required.')
    def admin_pass_refund():
        try:
            x=body(); ident=x.get('id'); action=x.get('action'); reason=str(x.get('reason','')).strip()
            if action not in ('hold','complete','release','revoke') or not isinstance(ident,str) or len(reason)>200: return error('처리 정보를 확인해 주세요.')
            reason=reason or 'Teacher '+action
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE')
                r=c.execute('SELECT * FROM pass_orders WHERE id=?',(ident,)).fetchone()
                if not r: return error('수강권을 찾을 수 없습니다.',404)
                amount=0; reference=''; prior=r['status']; remaining=r['remaining']
                if action in ('hold','revoke'):
                    if prior not in ('paid','demo'): return error('이미 처리되었거나 결제 상태가 확정되지 않은 수강권입니다.',409)
                    if pass_orders.pass_has_active_booking(c,r): return error('이 수강권에 연결된 예정·진행 중 예약을 먼저 정리해 주세요.',409)
                    if action=='hold':
                        if r['amount']<=0: return error('결제금액이 기록되지 않은 수강권은 회수 기능을 사용해 주세요. 실제 수납 금액의 환불은 별도로 처리해 주세요.',409)
                        if prior=='paid' and not r['paymentKey'] and not (r['payment_method']=='bank' and r['bank_reference']): return error('원 결제 정보를 먼저 확인해 주세요.',409)
                        status='refund_pending'
                    else:
                        if r['amount']!=0 or remaining<=0: return error('결제금액이 기록되지 않은 미사용 수강권만 이 기능으로 회수할 수 있습니다.',409)
                        status='revoked'
                else:
                    if prior!='refund_pending': return error('환불 처리 중인 주문만 처리할 수 있습니다.',409)
                    h=c.execute("SELECT * FROM pass_refund_events WHERE order_id=? AND action='hold' ORDER BY id DESC LIMIT 1",(ident,)).fetchone()
                    if not h: return error('환불 보류 기록을 확인해 주세요.',409)
                    if action=='complete':
                        amount=x.get('amount'); reference=str(x.get('reference','')).strip()
                        if type(amount) is not int or not 0<amount<=r['amount'] or not 1<=len(reference)<=200 or x.get('verified') is not True: return error('확인된 실제 환불 금액과 환불 거래 참조번호를 입력해 주세요.')
                        status='refunded'
                    else:
                        if x.get('verified') is not True: return error('실제 환불이 진행되지 않았음을 먼저 확인해 주세요.')
                        status=h['prior_status']
                c.execute('UPDATE pass_orders SET status=?,remaining=? WHERE id=?',(status,0 if action in ('complete','revoke') else remaining,ident))
                c.execute('INSERT INTO pass_refund_events(order_id,action,amount,remaining,reason,reference,created,prior_status) VALUES(?,?,?,?,?,?,?,?)',(ident,action,amount,remaining,reason,reference,time.time(),prior))
                order_requests.finish_refund(c,ident,action)
                if action=='complete' and h['prior_status']=='paid':
                    notice_visibility.queue_content_notification(c,'refund_notice',ident,owner=r['student_id'])
                    if r['payment_method']=='bank': cash_receipts.refund(c,ident,amount)
                c.commit()
            if action=='complete': checkout_policy.process_cash_receipt_queue()
            return jsonify(ok=True,status=status)
        except (ValueError,TypeError) as e: return error(str(e))
