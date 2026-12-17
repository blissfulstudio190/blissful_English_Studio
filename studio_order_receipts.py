"""Issue and retrieve receipts against their original student and order."""
import json
import re
import secrets
import time
from datetime import date, datetime

from flask import jsonify, request, session

import studio_request_context as context
import studio_site_content as site_content
from studio_request_context import body, error, review_request, teacher_required


def manual_receipt_rows(c, owner, include_voided=False):
    sql="SELECT id,buyer,paid_on,item,amount,method,issued_at,issuer,voided_at,order_id,order_number FROM manual_payment_receipts WHERE student_id=?"
    if not include_voided: sql+=" AND order_id IS NULL"
    if not include_voided: sql+=" AND voided_at IS NULL"
    return [dict(r) for r in c.execute(sql+" ORDER BY issued_at DESC,id DESC",(owner,))]


def register_routes(app):
    @app.get('/api/admin/manual-receipts')
    @teacher_required('Teacher login required.')
    def admin_manual_receipts():
        owner=request.args.get('owner','')
        with context.db() as c:
            if 'search' in request.args:
                if review_request() or session.get('review_scope'): return error('Teacher access required.',403)
                query=request.args.get('search','').strip()[:100]
                rows=[] if not query else [dict(r) for r in c.execute("""SELECT r.id,r.student_id,r.buyer,r.paid_on,r.item,r.amount,r.order_number,r.voided_at,s.name AS student_name
                FROM manual_payment_receipts r JOIN students s ON s.id=r.student_id
                WHERE instr(lower(COALESCE(r.buyer,'')||' '||COALESCE(r.item,'')||' '||COALESCE(r.order_number,'')||' '||r.id||' '||s.name||' '||r.paid_on||' '||r.amount),lower(?))>0
                ORDER BY r.issued_at DESC LIMIT 25""",(query,))]
                response=jsonify(receipts=rows);response.headers['Cache-Control']='private, no-store';return response
            if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone(): return error('학생을 찾을 수 없습니다.',404)
            response=jsonify(receipts=manual_receipt_rows(c,owner,True))
            response.headers['Cache-Control']='private, no-store'
            return response

    @app.post('/api/admin/manual-receipts')
    @teacher_required('Teacher login required.')
    def admin_issue_manual_receipt():
        try:
            x=body(); action=x.get('action','issue'); owner=x.get('owner')
            if not isinstance(owner,str) or not owner or len(owner)>200: return error('학생을 확인해 주세요.')
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE')
                account=c.execute('SELECT name FROM students WHERE id=?',(owner,)).fetchone()
                if not account: return error('학생을 찾을 수 없습니다.',404)
                if action=='void':
                    ident=x.get('id')
                    if not isinstance(ident,str) or c.execute('UPDATE manual_payment_receipts SET voided_at=? WHERE id=? AND student_id=? AND order_id IS NULL AND voided_at IS NULL',(time.time(),ident,owner)).rowcount!=1:
                        return error('발행된 영수증을 찾을 수 없습니다.',404)
                    c.commit()
                    return jsonify(ok=True,receipts=manual_receipt_rows(c,owner,True))
                if action!='issue' or x.get('confirmed') is not True: return error('실제 수납 사실을 확인해 주세요.')
                buyer=x.get('buyer'); item=x.get('item'); paid=x.get('paid_on'); method=x.get('method'); amount=x.get('amount'); request_id=x.get('request_id')
                if not isinstance(buyer,str) or not 1<=len(buyer.strip())<=100 or not isinstance(item,str) or not 1<=len(item.strip())<=160 or type(amount) is not int or not 1<=amount<=100000000 or method not in ('계좌이체','카드결제','현금','기타') or not isinstance(paid,str) or len(paid)!=10 or not isinstance(request_id,str) or not re.fullmatch(r'[a-zA-Z0-9-]{16,100}',request_id):
                    return error('영수증 입력 내용을 확인해 주세요.')
                day=date.fromisoformat(paid)
                if day.isoformat()!=paid or day>context.now().date(): return error('결제일은 오늘 또는 이전 날짜여야 합니다.')
                prior=c.execute('SELECT * FROM manual_payment_receipts WHERE request_id=?',(request_id,)).fetchone()
                if prior:
                    if prior['student_id']!=owner or prior['buyer']!=buyer.strip() or prior['item']!=item.strip() or prior['paid_on']!=paid or prior['amount']!=amount or prior['method']!=method or prior['voided_at'] is not None:
                        return error('발행 요청을 다시 확인해 주세요.',409)
                    ident=prior['id']
                else:
                    ident='MR-'+context.now().strftime('%Y%m%d')+'-'+secrets.token_hex(6).upper()
                    issuer=json.dumps([r for r in site_content.public_business_details() if r['label'] in ('상호명','사업자등록번호','전화번호','사업장 주소','이메일')]+[{'label':'카카오톡','value':'blissful_English'},{'label':'인스타그램','value':'@blissful_studio_190'}],ensure_ascii=False)
                    c.execute('INSERT INTO manual_payment_receipts(id,student_id,buyer,paid_on,item,amount,method,issued_at,issuer,request_id) VALUES(?,?,?,?,?,?,?,?,?,?)',(ident,owner,buyer.strip(),paid,item.strip(),amount,method,time.time(),issuer,request_id))
                c.commit()
                return jsonify(ok=True,id=ident,receipts=manual_receipt_rows(c,owner,True))
        except (ValueError,TypeError,OverflowError): return error('영수증 입력 내용을 확인해 주세요.')

    @app.post('/api/student/order-receipts')
    def student_order_receipt():
        """Persist the first genuine payment receipt; previews and reprints reuse its data."""
        try:
            x=body(); ident=x.get('id')
            if not isinstance(ident,str) or not ident or len(ident)>150: return error('주문을 확인해 주세요.')
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE')
                account=context.student(c)
                if not account: return error('로그인해 주세요.',401)
                row=c.execute("SELECT * FROM manual_payment_receipts WHERE order_id=? AND student_id=?",(ident,account['id'])).fetchone()
                if not row:
                    order=c.execute("""SELECT p.*,a.paid_at,a.method AS payment_detail,a.live AS payment_live FROM pass_orders p
                    LEFT JOIN accounting_payments a ON a.order_id=p.id WHERE p.id=? AND p.student_id=?""",(ident,account['id'])).fetchone()
                    if not order or order['status']!='paid' or order['amount']<=0 or order['payment_live']==0:
                        return error('발행 가능한 영수증을 찾을 수 없습니다.',404)
                    if order['payment_live']!=1 and not (order['paymentKey'] or (order['payment_method']=='bank' and order['bank_reference'])):
                        return error('실제 결제 확인이 필요합니다.',409)
                    stamp=context.now()
                    day=datetime.fromtimestamp(order['paid_at'] or order['created'],stamp.tzinfo).date().isoformat()
                    raw_method='Bank transfer' if order['payment_method']=='bank' else order['payment_detail']
                    method={'Card':'카드결제','Bank transfer':'계좌이체','Cash':'현금','Other':'기타','Virtual account':'가상계좌','Mobile phone':'휴대폰결제','Easy pay':'간편결제','카드':'카드결제','휴대폰':'휴대폰결제','간편결제':'간편결제'}.get(raw_method,raw_method or '결제수단 기록 없음')
                    item=('1원 결제 테스트 수강권 · 실제 수업 예약 불가' if order['amount']==1 else '영어 수업')+' '+str(order['duration'])+'분 × '+str(order['quantity'])+'회'
                    rid='PR-'+stamp.strftime('%Y%m%d')+'-'+secrets.token_hex(6).upper()
                    display=order['display_number'] or ('BES-'+ident[-12:].upper() if re.fullmatch(r'(?:bank|bundle)_[a-fA-F0-9]{32}',ident) else ident)
                    issuer=json.dumps([r for r in site_content.public_business_details() if r['label'] in ('상호명','사업자등록번호','전화번호','사업장 주소','이메일')]+[{'label':'카카오톡','value':'blissful_English'},{'label':'인스타그램','value':'@blissful_studio_190'}],ensure_ascii=False)
                    c.execute("""INSERT INTO manual_payment_receipts(id,student_id,buyer,paid_on,item,amount,method,issued_at,issuer,request_id,order_id,order_number)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",(rid,account['id'],account['name'],day,item,order['amount'],method,stamp.timestamp(),issuer,'order-receipt:'+rid,ident,display))
                    row=c.execute('SELECT * FROM manual_payment_receipts WHERE id=?',(rid,)).fetchone()
                receipt={k:row[k] for k in ('id','buyer','paid_on','item','amount','method','issued_at','issuer','voided_at','order_id','order_number')}
                c.commit()
            response=jsonify(receipt=receipt)
            response.headers['Cache-Control']='private, no-store'
            return response
        except (ValueError,TypeError,OverflowError): return error('영수증 내용을 확인해 주세요.')
