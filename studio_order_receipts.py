"""Issue and retrieve receipts against their original student and order."""
import json
import re
import secrets
import time
from datetime import date, datetime

from flask import jsonify, request, session

from studio_http import private_json
import studio_request_context as context
import studio_site_content as site_content
import studio_contact_channels as contact_channels
from studio_request_context import body, error, review_request, teacher_required


def receipt_issuer_json():
    """Snapshot the same public issuer for each newly issued receipt."""
    return json.dumps([r for r in site_content.public_business_details() if r['label'] in ('상호명','사업자등록번호','전화번호','사업장 주소','이메일')]+[contact_channels.receipt_contact(),{'label':'인스타그램','value':'@blissful_studio_190'}],ensure_ascii=False)


_PAYMENT_FIELDS = 'id,buyer,paid_on,item,amount,method,issued_at,issuer,voided_at,order_id,order_number'
_REFUNDS = """SELECT 'refund' AS kind, rr.id, m.buyer, m.paid_on, m.item, rr.amount,
    m.amount AS original_amount, m.id AS original_receipt_id, rr.refunded_on, m.method,
    rr.issued_at, rr.issuer, NULL AS voided_at, m.order_id, m.order_number
    FROM manual_payment_receipts m JOIN refund_receipts rr ON rr.original_receipt_id=m.id"""
_METHODS = {'Card': '카드결제', 'Debit card': '체크카드결제', 'Bank transfer': '계좌이체', 'Cash': '현금', 'Other': '기타',
            'Virtual account': '가상계좌', 'Mobile phone': '휴대폰결제', 'Easy pay': '간편결제',
            '카드': '카드결제', '휴대폰': '휴대폰결제', '간편결제': '간편결제'}


def _receipt_number(prefix, stamp):
    return f'{prefix}-{stamp:%Y%m%d}-' + secrets.token_hex(6).upper()


def _order(c, ident, owner):
    return c.execute("""SELECT p.*,s.name AS buyer,a.paid_at,a.method AS payment_detail,a.live AS payment_live
        FROM pass_orders p JOIN students s ON s.id=p.student_id
        LEFT JOIN accounting_payments a ON a.order_id=p.id
        WHERE p.id=? AND p.student_id=?""", (ident, owner)).fetchone()


def _has_payment(order):
    # Older verified orders predate accounting_payments. Never let a stored
    # provider reference override an explicitly non-live payment.
    if order['payment_live'] is not None:
        return order['payment_live'] == 1
    return bool(order['paymentKey'] or (order['payment_method']=='bank' and order['bank_reference']))


def _original(c, ident, owner):
    return c.execute(f"""SELECT {_PAYMENT_FIELDS} FROM manual_payment_receipts
        WHERE order_id=? AND student_id=?""", (ident, owner)).fetchone()


def _archive_payment(c, order):
    """All callers hold the order write lock and have checked proof of payment."""
    ident, owner = order['id'], order['student_id']
    stamp = context.now()
    day = datetime.fromtimestamp(order['paid_at'] or order['created'], stamp.tzinfo).date().isoformat()
    raw = 'Bank transfer' if order['payment_method']=='bank' else order['payment_detail']
    method = _METHODS.get(raw, raw or '결제수단 기록 없음')
    label = '1원 결제 테스트 수강권 · 실제 수업 예약 불가' if order['amount']==1 else '영어 수업'
    item = f"{label} {order['duration']}분 × {order['quantity']}회"
    rid = _receipt_number('PR', stamp)
    display = order['display_number'] or ('BES-'+ident[-12:].upper()
        if re.fullmatch(r'(?:bank|bundle|card)_[a-fA-F0-9]{32}', ident) else ident)
    c.execute("""INSERT INTO manual_payment_receipts(
        id,student_id,buyer,paid_on,item,amount,method,issued_at,issuer,request_id,order_id,order_number)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
        (rid, owner, order['buyer'], day, item, order['amount'], method, stamp.timestamp(),
         receipt_issuer_json(), 'order-receipt:'+rid, ident, display))
    return _original(c, ident, owner)


def issue_paid_receipt(c, ident, owner):
    """Archive once inside the transaction that recorded a live, non-test payment."""
    order = _order(c, ident, owner)
    if not order or order['status']!='paid' or order['amount']<=1 or order['payment_live']!=1:
        return None
    return _original(c, ident, owner) or _archive_payment(c, order)


def _refund(c, ident, owner):
    return c.execute(_REFUNDS + ' WHERE m.order_id=? AND m.student_id=?', (ident, owner)).fetchone()


def issue_refund_receipt(c, ident, owner, event_id):
    """Archive only a verified completion. Never expose internal notes or transaction references."""
    order = _order(c, ident, owner)
    if not order or order['status']!='refunded' or order['amount']<=1 or not _has_payment(order):
        return None
    event = c.execute("""SELECT amount,created FROM pass_refund_events
        WHERE id=? AND order_id=? AND action='complete' AND prior_status='refund_pending'
        AND amount BETWEEN 1 AND ? AND trim(reference)<>''
        AND (SELECT prior_status FROM pass_refund_events WHERE order_id=? AND action='hold'
             AND id<? ORDER BY id DESC LIMIT 1)='paid'""",
        (event_id, ident, order['amount'], ident, event_id)).fetchone()
    if not event:
        return None
    # A pre-existing purchase may never have been opened by its owner.
    original = _original(c, ident, owner) or _archive_payment(c, order)
    stamp = context.now()
    day = datetime.fromtimestamp(event['created'], stamp.tzinfo).date().isoformat()
    c.execute("""INSERT INTO refund_receipts(
        id,original_receipt_id,refund_event_id,amount,refunded_on,issued_at,issuer)
        VALUES(?,?,?,?,?,?,?) ON CONFLICT(refund_event_id) DO NOTHING""",
        (_receipt_number('RR', stamp), original['id'], event_id, event['amount'], day,
         stamp.timestamp(), receipt_issuer_json()))
    return _refund(c, ident, owner)


def manual_receipt_rows(c, owner, include_voided=False):
    sql = f"SELECT {_PAYMENT_FIELDS} FROM manual_payment_receipts WHERE student_id=?"
    if not include_voided:
        sql += " AND order_id IS NULL AND voided_at IS NULL"
    rows = [dict(r) for r in c.execute(sql+" ORDER BY issued_at DESC,id DESC", (owner,))]
    if include_voided:  # Admin archive. Student order receipts stay in purchase history.
        rows.extend(dict(r) for r in c.execute(_REFUNDS + ' WHERE m.student_id=?', (owner,)))
        rows.sort(key=lambda r: (r['issued_at'], r['id']), reverse=True)
    return rows


def search_receipts(c, query):
    if not query:
        return []
    rows = c.execute("""WITH archive AS (
        SELECT id,student_id,buyer,paid_on,item,amount,order_number,voided_at,issued_at,'payment' AS kind
        FROM manual_payment_receipts
        UNION ALL
        SELECT rr.id,m.student_id,m.buyer,rr.refunded_on,m.item,rr.amount,m.order_number,NULL,rr.issued_at,'refund'
        FROM manual_payment_receipts m JOIN refund_receipts rr ON rr.original_receipt_id=m.id)
        SELECT r.id,r.student_id,r.buyer,r.paid_on,r.item,r.amount,r.order_number,r.voided_at,
            s.name AS student_name,r.kind
        FROM archive r JOIN students s ON s.id=r.student_id
        WHERE instr(lower(COALESCE(r.buyer,'')||' '||COALESCE(r.item,'')||' '||COALESCE(r.order_number,'')||' '||r.id||' '||r.paid_on||' '||r.amount),lower(?))>0
        ORDER BY r.issued_at DESC LIMIT 25""", (query,))
    return [dict(r) for r in rows]


def register_routes(app):
    @app.get('/api/admin/manual-receipts')
    @teacher_required('Admin login required.')
    def admin_manual_receipts():
        owner=request.args.get('owner','')
        with context.db() as c:
            if 'search' in request.args:
                if review_request() or session.get('review_scope'): return error('Admin access required.',403)
                query=request.args.get('search','').strip()[:100]
                return private_json(receipts=search_receipts(c,query))
            if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone(): return error('회원을 찾을 수 없습니다.',404)
            return private_json(receipts=manual_receipt_rows(c,owner,True))

    @app.post('/api/admin/manual-receipts')
    @teacher_required('Admin login required.')
    def admin_issue_manual_receipt():
        try:
            x=body(); action=x.get('action','issue'); owner=x.get('owner')
            if not isinstance(owner,str) or not owner or len(owner)>200: return error('회원을 확인해 주세요.')
            with context.db() as c:
                c.execute('BEGIN IMMEDIATE')
                account=c.execute('SELECT name FROM students WHERE id=?',(owner,)).fetchone()
                if not account: return error('회원을 찾을 수 없습니다.',404)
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
                    issuer=receipt_issuer_json()
                    c.execute('INSERT INTO manual_payment_receipts(id,student_id,buyer,paid_on,item,amount,method,issued_at,issuer,request_id) VALUES(?,?,?,?,?,?,?,?,?,?)',(ident,owner,buyer.strip(),paid,item.strip(),amount,method,time.time(),issuer,request_id))
                c.commit()
                return jsonify(ok=True,id=ident,receipts=manual_receipt_rows(c,owner,True))
        except (ValueError,TypeError,OverflowError): return error('영수증 입력 내용을 확인해 주세요.')

    @app.post('/api/student/order-receipts')
    def student_order_receipt():
        """Refunds are read-only. Older payments can still be archived on first view."""
        try:
            data = body()
            ident, kind = data.get('id'), data.get('kind', 'payment')
            if not isinstance(ident, str) or not 1<=len(ident)<=150 or kind not in ('payment','refund'):
                return error('주문을 확인해 주세요.')
            with context.db() as c:
                c.execute('BEGIN' if kind=='refund' else 'BEGIN IMMEDIATE')
                account = context.student(c)
                if not account:
                    return error('로그인해 주세요.', 401)
                owner = account['id']
                row = _refund(c, ident, owner) if kind=='refund' else _original(c, ident, owner)
                if not row and kind=='payment':
                    order = _order(c, ident, owner)
                    if order and order['status']=='paid' and order['amount']>0 and order['payment_live']!=0:
                        if not _has_payment(order):
                            return error('실제 결제 확인이 필요합니다.', 409)
                        row = _archive_payment(c, order)
                if not row:
                    return error('발행 가능한 영수증을 찾을 수 없습니다.', 404)
                c.commit()
            return private_json(receipt=dict(row))
        except (ValueError,TypeError,OverflowError):
            return error('영수증 내용을 확인해 주세요.')
