import re
from datetime import datetime, timedelta

from flask import jsonify, request

import studio_invoice_queue as invoice_queue
import studio_request_context as context
import studio_settings as settings
from studio_passes import allocations_valid
from studio_request_context import error, parse_date


# The frontend treats demo=true as a simulated booking, so test API keys must use checkout mode.
def get_slots():
    try:
        d=parse_date(request.args.get('date','')); n=int(request.args.get('duration','0'))
        if n not in settings.VALID_DURATIONS: raise ValueError('Invalid duration.')
        with context.db() as c:
            context.expire(c); exclude=request.args.get('reschedule','')
            if exclude:
                account=context.student(c); r=c.execute('SELECT * FROM bookings WHERE id=?',(exclude,)).fetchone()
                if not account or not r or r['student_id']!=account['id'] or r['duration']!=n or not changeable(r): return error('This booking cannot be changed.',403)
            times=context.slots(c,d,n,exclude)
            if exclude: times=[s for s in times if allocations_valid(c,r,d,s)]
            if not exclude and request.args.get('first_available')=='1':
                # Look only within the displayed month and the existing 90-day horizon.
                # Every candidate uses the same real booking/block/lead-time checks.
                first=d
                while not times:
                    candidate=first+timedelta(days=1)
                    if candidate.month!=d.month or candidate>context.now().date()+timedelta(days=90):
                        return jsonify(date=d.isoformat(),slots=[])
                    first=candidate
                    times=context.slots(c,first,n)
                return jsonify(date=first.isoformat(),slots=times)
            return jsonify(slots=times)
    except (ValueError,TypeError) as e: return error(str(e))


def changeable(r):
    return bool(r['pass_order'] and r['status'] in ('paid','demo') and datetime.fromisoformat(r['date']+'T'+r['start']).replace(tzinfo=settings.KST)-context.now()>=timedelta(hours=48))


def cancellable(r):
    return bool(r and r['pass_order'] and r['status'] in ('paid','demo') and datetime.fromisoformat(r['date']+'T'+r['start']).replace(tzinfo=settings.KST)>context.now())


def order_rows(c,ident):
    orders = [dict(r) for r in c.execute("SELECT pr.kind request_kind,pr.state request_state,j.state invoice_state,substr(j.recipient_phone,-4) recipient_last4,p.id,p.display_number,p.duration,p.quantity,p.remaining,p.amount,p.status,p.created,p.expires_at,p.validity_weeks,p.validity_start_at,p.payment_method,p.bank_depositor,p.bank_auto,p.bank_cancel_requested_at,(SELECT paid_at FROM accounting_payments a WHERE a.order_id=p.id) AS paid_at,(SELECT method FROM accounting_payments a WHERE a.order_id=p.id) AS payment_detail,(SELECT live FROM accounting_payments a WHERE a.order_id=p.id) AS payment_live,(SELECT amount FROM pass_refund_events f WHERE f.order_id=p.id AND f.action='complete' ORDER BY f.id DESC LIMIT 1) AS refunded_amount FROM pass_orders p LEFT JOIN card_invoice_jobs j ON j.order_id=p.id LEFT JOIN pass_order_requests pr ON pr.id=(SELECT MAX(id) FROM pass_order_requests WHERE order_id=p.id) WHERE p.student_id=? ORDER BY p.created DESC",(ident,))]
    for order in orders:
        state = order.pop('invoice_state')
        last4 = order.pop('recipient_last4')
        if order['status'] == 'card_pending':
            order.update(invoice_queue.student_checkout_fields(state, last4))
    return orders


def checked_lesson_mode(value):
    if value not in ('in_person','online'): raise ValueError('수업 방식을 선택해 주세요.')
    return value


def checked_meet_url(value):
    value=str(value or '').strip()
    if not re.fullmatch(r'https://meet\.google\.com/[a-z]{3}-[a-z]{4}-[a-z]{3}',value):
        raise ValueError('Google Meet 회의 링크를 입력해 주세요. (https://meet.google.com/xxx-xxxx-xxx)')
    return value


def admin_changeable(r):
    return bool(r and r['student_id'] and r['duration'] in settings.VALID_DURATIONS and r['status'] in ('paid','demo') and datetime.fromisoformat(r['date']+'T'+r['start']).replace(tzinfo=settings.KST)>context.now())


def register_routes(app):
    app.get('/api/slots')(get_slots)
