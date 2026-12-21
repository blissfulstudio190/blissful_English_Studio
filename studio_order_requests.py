"""Student requests are separate from externally verified cancellations and refunds."""
import time

from flask import jsonify

from studio_order_policy import UNPAID_CARD
import studio_invoice_queue as invoice_queue
import studio_invoice_voids as invoice_voids
from studio_notification_state import invoice_notice_key, record_order_notice
import studio_request_context as context
from studio_request_context import body, error, teacher_required


def install(c):
    c.execute("""CREATE TABLE IF NOT EXISTS pass_order_requests(
        id INTEGER PRIMARY KEY AUTOINCREMENT, order_id TEXT NOT NULL,
        kind TEXT NOT NULL CHECK(kind IN ('cancel','refund')),
        state TEXT NOT NULL DEFAULT 'pending' CHECK(state IN ('pending','completed','declined')),
        created REAL NOT NULL, resolved REAL)""")
    c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS pass_order_pending_request
                 ON pass_order_requests(order_id) WHERE state='pending'""")
    c.execute("""CREATE INDEX IF NOT EXISTS pass_order_request_history
                 ON pass_order_requests(order_id,id DESC)""")


def append_open_notices(c, rows, names, reads):
    # The authenticated teacher web inbox is the single visible request record.
    for r in c.execute("""SELECT r.*,p.student_id,p.display_number,p.duration,p.quantity
            FROM pass_order_requests r JOIN pass_orders p ON p.id=r.order_id
            WHERE r.state='pending' AND ((r.kind='cancel' AND p.status='card_pending')
                OR (r.kind='refund' AND p.status='paid')) ORDER BY r.id DESC LIMIT 300"""):
        cancel = r['kind']=='cancel'
        key = 'teacher:{}:order-request:{}'.format('purchase' if cancel else 'refund', r['id'])
        detail = ' · '.join(v for v in (names.get(r['student_id']),r['display_number'],
                                         f"{r['duration']}분 × {r['quantity']}회") if v)
        rows.append(dict(id=key, title='주문 취소 요청' if cancel else '환불 요청', detail=detail,
                         created=r['created'], read=key in reads, target='teacher_students',
                         order_owner=r['student_id'], note_id=''))


def finish_refund(c, ident, action):
    if action in ('complete', 'release'):
        c.execute("""UPDATE pass_order_requests SET state=?,resolved=?
                     WHERE order_id=? AND kind='refund' AND state='pending'""",
                  ('completed' if action=='complete' else 'declined', time.time(), ident))


def register_routes(app):
    @app.post('/api/student/order-request')
    def student_order_request():
        if not context.is_live_member_environment():
            return error('정식 주문에서만 요청할 수 있습니다.',403)
        data=body()
        ident,kind=data.get('id'),data.get('kind')
        if not isinstance(ident,str) or not 1<=len(ident)<=100 or kind not in ('cancel','refund'):
            return error('주문과 요청 내용을 확인해 주세요.')
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            account=context.student(c)
            if not account: return error('로그인해 주세요.',401)
            row=c.execute(f"""SELECT p.status,p.amount,({UNPAID_CARD}) AS unpaid,j.state,a.live
                           FROM pass_orders p LEFT JOIN card_invoice_jobs j ON j.order_id=p.id
                           LEFT JOIN accounting_payments a ON a.order_id=p.id
                           WHERE p.id=? AND p.student_id=?""",(ident,account['id'])).fetchone()
            if not row: return error('주문을 찾을 수 없습니다.',404)
            if kind=='cancel':
                allowed = row['unpaid'] and invoice_queue.can_request_cancel(row['state'])
            else:
                allowed=row['status']=='paid' and row['amount']>1 and row['live']==1
            if not allowed:
                return error('주문 상태가 바뀌었어요. 구매 내역을 확인해 주세요.',409)
            if kind=='refund':
                c.execute("""UPDATE pass_order_requests SET state='declined',resolved=?
                             WHERE order_id=? AND kind='cancel' AND state='pending'""", (time.time(),ident))
            # A double tap, concurrent browser or network retry returns the same request.
            inserted = c.execute("""INSERT INTO pass_order_requests(order_id,kind,created) VALUES(?,?,?)
                         ON CONFLICT(order_id) WHERE state='pending' DO NOTHING""",(ident,kind,time.time()))
            active=c.execute("SELECT * FROM pass_order_requests WHERE order_id=? AND state='pending'",
                             (ident,)).fetchone()
            if active['kind']!=kind: return error('이미 다른 요청이 접수됐어요.',409)
            keys = []
            queued = False
            if kind == 'cancel':
                queued = inserted.rowcount == 1 and invoice_voids.enqueue(c, ident, active['id'])
                message = ('미납 청구서 자동 파기를 요청했습니다.' if queued else
                           '결제선생에서 미납 여부와 청구서 파기를 직접 확인해 주세요.')
                key = record_order_notice(c, ident, 'cancel-request',
                    '카드 주문 취소 요청이 접수되었습니다. ' + message, time.time(), identity=active['id'])
                keys.append(key)
            c.commit()
            if queued:
                from studio_card_invoices import _wake
                _wake.set()
            from studio_notification_dispatch import attach_committed_teacher_notices
            return attach_committed_teacher_notices(jsonify(ok=True, request_id=active['id']), keys)

    @app.post('/api/admin/order-request')
    @teacher_required('Admin login required.')
    def resolve_order_request():
        if not context.is_live_member_environment():
            return error('정식 주문에서만 처리할 수 있습니다.',403)
        data=body()
        ident,number,action=data.get('id'),data.get('request_id'),data.get('action')
        if (not isinstance(ident,str) or not 1<=len(ident)<=100 or type(number) is not int or not 0<number<2**63
                or action not in ('cancel','decline')):
            return error('요청을 확인해 주세요.')
        with context.db() as c:
            c.execute('BEGIN IMMEDIATE')
            row=c.execute(f"""SELECT r.kind,r.state,p.status,({UNPAID_CARD}) AS unpaid,j.state invoice_state
                             FROM pass_order_requests r JOIN pass_orders p ON p.id=r.order_id
                             LEFT JOIN card_invoice_jobs j ON j.order_id=p.id
                             WHERE r.id=? AND r.order_id=?""",(number,ident)).fetchone()
            if not row: return error('요청을 찾을 수 없습니다.',404)
            if row['state']!='pending': return error('이미 처리된 요청입니다.',409)
            if c.execute("""SELECT 1 FROM card_invoice_voids WHERE request_id=?
                            AND state='voiding' AND deadline>?""", (number,time.time())).fetchone():
                return error('결제선생에서 청구서 파기 결과를 확인 중입니다.',409)
            if action=='cancel':
                if data.get('verified') is not True:
                    return error('미결제 상태와 결제선생 청구서 취소를 확인해 주세요.',409)
                if row['kind']!='cancel' or not row['unpaid'] or not invoice_queue.can_resolve_cancel(row['invoice_state']):
                    return error('결제와 청구서 상태를 먼저 확인해 주세요.',409)
                # Retain order and device history. Never issue a refund, delete or resend.
                invoice_queue.close_cancelled_order(c, ident, number, time.time())
            elif row['status']=='refund_pending':
                return error('진행 중인 환불을 먼저 확인해 주세요.',409)
            else:
                c.execute("UPDATE pass_order_requests SET state='declined',resolved=? WHERE id=?",
                          (time.time(),number))
            c.execute("""UPDATE card_invoice_voids SET state='stopped',claim=NULL,deadline=0
                         WHERE request_id=? AND state IN ('queued','checking')""", (number,))
            c.commit()
        from studio_notification_dispatch import attach_committed_teacher_notices
        return attach_committed_teacher_notices(jsonify(ok=True),
                   (invoice_notice_key('cancelled', ident),) if action == 'cancel' else ())
