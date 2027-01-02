"""Accounting HTTP endpoints, sharing the existing ledger services and application guards."""
from datetime import date
import json
import secrets
import sqlite3
from urllib.parse import quote

from flask import Response, jsonify, request
from studio_http import private_json
from studio_accounting_validation import receipt_type
from studio_attachment_files import CURRENT, file_choice, more_files, stored_file
from studio_notification_state import MANUAL_PAYMENT_PREFIX, record_teacher_notice
import studio_accounting as accounting
import studio_accounting_fees as card_fees
import studio_accounting_import as accounting_import
import studio_accounting_reconcile_routes as reconciliation
import studio_accounting_gl_routes as journal
import studio_accounting_gl_store as gl_store
import studio_accounting_gl as gl


def record_payment_adjustment(c, data, action, current):
    ident = accounting.field(data, 'id', 150, True)
    payment = accounting.adjustable_payment(c, ident, current)
    if payment is None:
        return False
    gl_store.assert_open(c,payment['day'])
    gl_store.assert_open(c,payment.get('original_day',payment['day']))
    reason = accounting.field(data, 'reason', 500, False) or 'Manual accounting adjustment'
    if action == 'adjust_payment':
        day = accounting.field(data, 'day', 10, True)
        if date.fromisoformat(day).isoformat() != day or day > current.date().isoformat():
            raise ValueError('Choose a valid date up to today.')
        amount = accounting.money(data.get('amount'), 'amount', 0)
        method = accounting.field(data, 'method', 40, True)
        if method not in accounting.METHODS:
            raise ValueError('Invalid payment method.')
    else:
        day, amount, method = payment['day'], abs(payment['amount']), payment['method']
    gl_store.assert_open(c,day)
    c.execute("""INSERT INTO accounting_payment_adjustments
                 (payment_id,action,day,amount,method,reason,created) VALUES(?,?,?,?,?,?,?)""",
              (ident, {'adjust_payment':'edit','exclude_payment':'exclude'}[action],
               day, amount, method, reason, current.timestamp()))
    return True


class LedgerActionError(Exception):
    def __init__(self, message, status):
        super().__init__(message)
        self.status = status


RECEIPT_FIELDS = ('receipt', 'receipt_name', 'receipt_type', 'receipt_more')


def apply_receipts(c, data, entry, prior=None):
    """Use the editor's whole receipt list. Earlier pages send one receipt, or none to keep them."""
    chosen = file_choice(data)
    if chosen is None:
        if prior and prior['receipt']:
            for key in RECEIPT_FIELDS if not entry['receipt'] else ('receipt_more',):
                entry[key] = prior[key]
        return
    files = []
    for ident in chosen:
        if ident == CURRENT:
            if not prior or not prior['receipt']:
                raise ValueError('Receipt not found. Choose the file again.')
            files.append((ident, prior['receipt_name'], prior['receipt'], prior['receipt_type']))
        else:
            row = stored_file(c, ident)
            files.append((ident, row['name'], row['data'], receipt_type(row['data'])))
    entry.update(receipt=None, receipt_name='', receipt_type='', receipt_more='')
    if files:
        _, entry['receipt_name'], entry['receipt'], entry['receipt_type'] = files[0]
        if files[1:]:
            entry['receipt_more'] = json.dumps([dict(id=f[0], name=f[1]) for f in files[1:]], ensure_ascii=False)


def validated_entry(c, data, current):
    entry = accounting.entry(data, current.date())
    if entry['student_id'] and not c.execute(
            'SELECT 1 FROM students WHERE id=?', (entry['student_id'],)).fetchone():
        raise LedgerActionError('Member not found.', 404)
    return entry


def insert_manual_entry(c, data, current):
    entry = validated_entry(c, data, current)
    apply_receipts(c, data, entry)
    ident = 'acct_' + secrets.token_hex(16)
    accounting.record_entry(c, ident, entry, current)
    if entry['kind'] == 'sale' and entry['student_id'] and entry['amount'] > 1:
        key = MANUAL_PAYMENT_PREFIX + ident
        record_teacher_notice(c, key, 'purchase', entry['student_id'],
                              f"{entry['day']} · {entry['amount']:,}원", current.timestamp())
        return key


def replace_manual_entry(c, data, action, current):
    ident = accounting.field(data, 'id', 100, True)
    prior = c.execute("SELECT * FROM accounting_entries WHERE id=? AND voided IS NULL", (ident,)).fetchone()
    if not prior or (action == 'edit_refund' and prior['kind'] != 'refund'):
        raise LedgerActionError('Entry not found.', 404)
    gl_store.assert_open(c,prior['day'])
    entry = validated_entry(c, dict(data,kind=prior['kind'],
                                   student_id=data.get('student_id',prior['student_id'])),current)
    apply_receipts(c, data, entry, prior)
    c.execute("UPDATE accounting_entries SET voided=?,void_reason='superseded' WHERE id=?",
              (current.timestamp(), ident))
    accounting.record_entry(c,'acct_'+secrets.token_hex(16),entry,current,prior['template_id'])


def repeat_manual_expense(c, data, current):
    ident = accounting.field(data, 'id', 100, True)
    prior = c.execute(
        "SELECT * FROM accounting_entries WHERE id=? AND kind='expense' AND recurring=1 AND voided IS NULL",
        (ident,)).fetchone()
    if not prior:
        raise LedgerActionError('Recurring expense not found.', 404)
    if prior['day'][:7] >= current.strftime('%Y-%m'):
        raise LedgerActionError('Repeat an earlier month only.', 409)
    entry = accounting.entry(dict(kind='expense', day=data.get('day'),category=prior['category'],
                                  description=prior['description'],amount=prior['amount'],vat=prior['vat'],
                                  method=prior['method']),current.date())
    if entry['day'][:7] != current.strftime('%Y-%m'):
        raise LedgerActionError('Choose a date this month.', 400)
    accounting.insert(c,'acct_'+secrets.token_hex(16),entry,current.timestamp(),ident)


def register_accounting_routes(app, *, connect, auth, error, body, now):
    """Register the same URLs and endpoint names; inject the live app dependencies."""
    reconciliation.register(app, connect=connect, auth=auth, error=error, body=body, now=now)
    journal.register(app, connect=connect, auth=auth, error=error, body=body, now=now)
    @app.get('/api/admin/accounting')
    def admin_accounting():
        if not auth(): return error('Admin login required.',403)
        try:
            current=now(); start,end=accounting.period(request.args.get('month',current.strftime('%Y-%m')),request.args.get('basis','month'),current.date())
            with connect() as c:
                c.execute('BEGIN')
                monthly = request.args.get('basis', 'month') == 'month'
                report = accounting.snapshot(c, start, end, current, compare_month=start[:7] if monthly else None)
                report['exceptions']=accounting.control_exceptions(c,current)
                report['monthly_closes'] = accounting.monthly_closes(c, start[:7]) if monthly else []
                report.setdefault('comparison', None)
                gl_store.mark_period_locks(c,report)
            return private_json(report)
        except (ValueError,TypeError): return error('Invalid accounting period.',400)

    @app.post('/api/admin/accounting/close-month')
    def admin_accounting_close_month():
        if not auth(): return error('Admin login required.',403)
        try:
            x=body(); month=accounting.field(x,'month',7,True)
            with connect() as c:
                c.execute('BEGIN IMMEDIATE')
                gl.close(c,dict(x,month=month),now())
                c.commit()
            return jsonify(ok=True,month=month)
        except (ValueError,TypeError) as exc: return error(str(exc),400)

    @app.get('/api/admin/accounting/student')
    def admin_student_accounting():
        if not auth(): return error('Admin login required.',403)
        owner=request.args.get('owner','')
        with connect() as c:
            if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone(): return error('Member not found.',404)
            c.execute('BEGIN')
            return jsonify(gl_store.mark_period_locks(c,accounting.student_transactions(c,owner,now())))

    @app.post('/api/admin/accounting/entry')
    def admin_accounting_entry():
        if not auth(): return error('Admin login required.',403)
        try:
            x=body(); current=now(); action=x.get('action','add')
            notice_key = None
            with connect() as c:
                c.execute('BEGIN IMMEDIATE')
                if action=='void':
                    ident=accounting.field(x,'id',100,True)
                    prior=c.execute('SELECT day FROM accounting_entries WHERE id=? AND voided IS NULL',(ident,)).fetchone()
                    if prior: gl_store.assert_open(c,prior['day'])
                    if c.execute('UPDATE accounting_entries SET voided=?,void_reason=\'deleted\' WHERE id=? AND voided IS NULL',(current.timestamp(),ident)).rowcount!=1: return error('Entry not found.',404)
                elif action in ('restore_entry','restore_payment'):
                    return error('Deleted transactions cannot be restored.',409)
                elif action=='exclude_order':
                    ident=accounting.field(x,'id',100,True)
                    if not accounting.archive_unpaid_order(c,ident,current): return error('Only unpaid rejected or cancelled orders can be archived once.',409)
                elif action in ('adjust_payment','exclude_payment'):
                    if not record_payment_adjustment(c,x,action,current):
                        return error('Payment entry not found.',404)
                elif action in ('edit_refund','edit_entry'):
                    replace_manual_entry(c,x,action,current)
                elif action=='repeat':
                    repeat_manual_expense(c,x,current)
                elif action=='add':
                    notice_key = insert_manual_entry(c,x,current)
                else: return error('Invalid action.',400)
                c.commit()
            if notice_key:
                from studio_notification_dispatch import attach_committed_teacher_notices
                return attach_committed_teacher_notices(jsonify(ok=True), (notice_key,))
            return jsonify(ok=True)
        except LedgerActionError as exc: return error(str(exc),exc.status)
        except sqlite3.IntegrityError: return error('This settlement reference or monthly repeat already exists.',409)
        except (ValueError,TypeError) as exc: return error(str(exc),400)

    @app.post('/api/admin/accounting/card-rate')
    def admin_accounting_card_rate():
        if not auth(): return error('Admin login required.',403)
        try:
            with connect() as c:
                c.execute('BEGIN IMMEDIATE')
                card_fees.change_rate(c,body())
                c.commit()
            return jsonify(ok=True)
        except (ValueError,TypeError) as exc: return error(str(exc),400)

    @app.post('/api/admin/accounting/import/<action>')
    def admin_accounting_import(action):
        if not auth(): return error('Admin login required.',403)
        steps={'preview':accounting_import.preview,'save':accounting_import.save,'undo':accounting_import.undo}
        if action not in steps: return error('Invalid action.',404)
        try:
            with connect() as c:
                c.execute('BEGIN' if action=='preview' else 'BEGIN IMMEDIATE')
                result=steps[action](c,body(),now())
                c.commit()
            return private_json(result if action=='preview' else dict(ok=True))
        except sqlite3.IntegrityError: return error('A settlement reference in this file already exists.',409)
        except (ValueError,TypeError) as exc: return error(str(exc),400)

    @app.get('/api/admin/accounting/receipt/<ident>')
    def admin_accounting_receipt(ident):
        if not auth(): return error('Admin login required.',403)
        with connect() as c:
            r=c.execute('SELECT receipt,receipt_name,receipt_type,receipt_more FROM accounting_entries WHERE id=?',(ident,)).fetchone()
            extra=request.args.get('file','')
            if r and extra:
                known=more_files(dict(more=json.loads(r['receipt_more'] or '[]')))
                file=stored_file(c,extra) if any(f['id']==extra for f in known) else None
                r=file and dict(receipt=file['data'],receipt_name=file['name'],receipt_type=receipt_type(file['data']))
        if not r or not r['receipt']: return error('Receipt not found.',404)
        return Response(r['receipt'],mimetype=r['receipt_type'],headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(r['receipt_name'],safe=''),'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
