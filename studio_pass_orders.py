from urllib.parse import unquote
import re
import unicodedata
from collections import defaultdict

from flask import jsonify, request

import studio_order_requests as order_requests
import studio_manual_invoices as manual_invoices
import studio_accounting as accounting
import studio_checkout_policy as checkout_policy
import studio_order_receipts as order_receipts
import studio_request_context as context
from studio_http import private_json
from studio_student_roster import ALIAS
from studio_lesson_note_store import teacher_booking_rows
from studio_pass_history import admin_order_rows, order_rows
from studio_request_context import error, teacher_required


def student_passes():
    with context.db() as c:
        account=context.student(c)
        if not account: return error('로그인해 주세요.',401)
        orders = order_rows(c, account['id'], include_receipts=True)
        return jsonify(orders=orders,manual_receipts=order_receipts.manual_receipt_rows(c,account['id']),manual_transactions=accounting.student_manual_entries(c,account['id']),bank_test_allowed=not account['guest_trial'] and checkout_policy.bank_test_allowed(c,account['id']))


def admin_student_display_names(c):
    rows=list(c.execute('SELECT id,name,birth_date FROM students'))
    def normalized(name): return ' '.join(unicodedata.normalize('NFKC',name or '').split()).lower()
    counts=defaultdict(int)
    for r in rows: counts[normalized(r['name'])]+=1
    result={}
    for r in rows:
        name=r['name'] or 'Member'; dob=r['birth_date'] or ''
        result[r['id']]=name+(' ('+(dob if re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}',dob) else 'DOB not provided')+')' if counts[normalized(r['name'])]>1 else '')
    return result


def _profile_owner():
    if request.headers.get('X-Studio-Scope') == 'profile':
        return unquote(request.headers.get('X-Studio-Owner', ''))
    return None


def register_routes(app):
    order_requests.register_routes(app)
    app.get('/api/student/passes')(student_passes)

    @app.post('/api/admin/card-invoice/<order_id>/<action>')
    @teacher_required('Admin login required.', status=401)
    def manual_card_invoice(order_id, action):
        return manual_invoices.handle(order_id, action)

    @app.get('/api/admin/records')
    @teacher_required('Incorrect admin key.', status=401)
    def records():
        with context.db() as c:
            context.expire(c)
            snapshot = context.now() if request.args.get('lesson_notes') == '1' else None
            profile = _profile_owner()
            aliases = (dict(c.execute(f"SELECT id,{ALIAS} FROM students WHERE id=?", (profile,)))
                       if profile is not None else dict(c.execute(f"SELECT id,{ALIAS} FROM students")))
            # Keep the billing projection compatible. The calendar needs neither
            # the registered identity nor the contact details of linked members.
            names = {} if snapshot or profile is not None else admin_student_display_names(c)
            records = []
            for row in teacher_booking_rows(c, include_notes_at=snapshot, owner=profile):
                owner = row['student_id']
                alias = aliases.get(owner) or (context.board_public_id(owner) if owner else '비회원')
                item = dict(row, student_alias=alias)
                if snapshot and owner:
                    item.update(name=alias, student_display_name=alias, email='', phone='')
                else:
                    item['student_display_name'] = names.get(owner, row['name'])
                records.append(item)
            return private_json(records=records)

    @app.get('/api/admin/passes')
    @teacher_required('Admin login required.', status=401)
    def admin_passes():
        with context.db() as c:
            if request.headers.get('X-Studio-Scope') == 'classroom':
                orders = c.execute('''SELECT id,student_id,duration,remaining,amount,status,
                                      expires_at,validity_start_at,validity_weeks
                                      FROM pass_orders WHERE remaining>0 AND status IN ('demo','paid')''')
                return private_json(orders=[dict(row) for row in orders])
            profile = _profile_owner()
            names = admin_student_display_names(c) if profile is None else {}
            orders = admin_order_rows(c, profile)
            enabled = manual_invoices.available()
            for order in orders:
                if not enabled and order['can_manual_invoice']:
                    order['manual_invoice_block_reason'] = 'disabled'
                    order['can_manual_invoice'] = False
                order['student_display_name'] = names.get(order['student_id'], order['name'])
            return private_json(orders=orders)
