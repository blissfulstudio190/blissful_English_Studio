import json
import re
import unicodedata
from collections import defaultdict

from flask import jsonify

import studio_order_requests as order_requests
import studio_accounting as accounting
import studio_booking_slots as booking_slots
import studio_cash_receipts as cash_receipts
import studio_checkout_policy as checkout_policy
import studio_order_receipts as order_receipts
import studio_request_context as context
from studio_request_context import error, teacher_required


def student_passes():
    with context.db() as c:
        account=context.student(c)
        if not account: return error('로그인해 주세요.',401)
        orders=booking_slots.order_rows(c,account['id'])
        for order in orders:
            order['cash_receipt']=cash_receipts.summary(c,order['id'])
        return jsonify(orders=orders,manual_receipts=order_receipts.manual_receipt_rows(c,account['id']),manual_transactions=accounting.student_manual_entries(c,account['id']),bank_test_allowed=not account['guest_trial'] and checkout_policy.bank_test_allowed(c,account['id']))


def admin_student_display_names(c):
    rows=list(c.execute('SELECT id,name,birth_date FROM students'))
    def normalized(name): return ' '.join(unicodedata.normalize('NFKC',name or '').split()).lower()
    counts=defaultdict(int)
    for r in rows: counts[normalized(r['name'])]+=1
    result={}
    for r in rows:
        name=r['name'] or 'Student'; dob=r['birth_date'] or ''
        result[r['id']]=name+(' ('+(dob if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',dob) else 'DOB not provided')+')' if counts[normalized(r['name'])]>1 else '')
    return result


def pass_has_active_booking(c,order):
    # Check split allocations as well as the first order; include in-progress lessons.
    for r in c.execute("SELECT * FROM bookings WHERE student_id=? AND status IN ('paid','demo','pending','processing','review') AND (date || 'T' || end)>?",(order['student_id'],context.now().strftime('%Y-%m-%dT%H:%M'))):
        allocations=json.loads(r['pass_allocations']) if r['pass_allocations'] else [[r['pass_order'],1]]
        if any(oid==order['id'] for oid,_ in allocations): return True
    return False


def register_routes(app):
    order_requests.register_routes(app)
    app.get('/api/student/passes')(student_passes)

    @app.get('/api/admin/records')
    @teacher_required('Incorrect admin key.', status=401)
    def records():
        with context.db() as c:
            context.expire(c);names=admin_student_display_names(c);return jsonify(records=[dict(r,student_display_name=names.get(r['student_id'],r['name'])) for r in c.execute('SELECT id,date,start,end,duration,amount,name,email,phone,focus,reason,status,pass_order,student_id,lesson_mode,lesson_location,meeting_url FROM bookings ORDER BY date,start')])

    @app.get('/api/admin/passes')
    @teacher_required('Teacher login required.', status=401)
    def admin_passes():
        with context.db() as c:
            names=admin_student_display_names(c)
            return jsonify(orders=[dict(r,student_display_name=names.get(r['student_id'],r['name']),cash_receipt=cash_receipts.summary(c,r['id'])) for r in c.execute("SELECT pr.kind request_kind,pr.state request_state,pr.id request_id,j.state invoice_state,substr(j.recipient_phone,-4) invoice_phone_last4,j.sent_at invoice_sent_at,j.attempts invoice_attempts,p.id,p.display_number,p.student_id,p.duration,p.quantity,p.remaining,p.amount,p.status,p.created,p.expires_at,p.validity_weeks,p.validity_start_at,p.payment_method,p.bank_depositor,p.bank_reference,p.bank_auto,p.bank_cancel_requested_at,(SELECT live FROM accounting_payments a WHERE a.order_id=p.id) AS payment_live,(SELECT paid_at FROM accounting_payments a WHERE a.order_id=p.id) AS paid_at,(SELECT method FROM accounting_payments a WHERE a.order_id=p.id) AS payment_detail,s.name,COALESCE(s.guest_contact_email,s.email) AS email,s.username,(SELECT amount FROM pass_refund_events f WHERE f.order_id=p.id AND f.action='complete' ORDER BY f.id DESC LIMIT 1) AS refunded_amount,(SELECT created FROM pass_refund_events f WHERE f.order_id=p.id AND f.action='complete' ORDER BY f.id DESC LIMIT 1) AS refunded_at,(SELECT prior_status FROM pass_refund_events f WHERE f.order_id=p.id AND f.action='hold' ORDER BY f.id DESC LIMIT 1) AS refund_origin FROM pass_orders p JOIN students s ON p.student_id=s.id LEFT JOIN card_invoice_jobs j ON j.order_id=p.id LEFT JOIN pass_order_requests pr ON pr.id=(SELECT MAX(id) FROM pass_order_requests WHERE order_id=p.id) ORDER BY p.created DESC")])
