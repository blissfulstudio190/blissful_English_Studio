"""Accounting HTTP endpoints, sharing the existing ledger services and application guards."""
from datetime import date
import secrets
import sqlite3
from urllib.parse import quote

from flask import Response, jsonify, request
import studio_accounting as accounting


def register_accounting_routes(app, *, connect, auth, error, body, now):
    """Register the same URLs and endpoint names; inject the live app dependencies."""
    @app.get('/api/admin/accounting')
    def admin_accounting():
        if not auth(): return error('Admin login required.',403)
        try:
            current=now(); start,end=accounting.period(request.args.get('month',current.strftime('%Y-%m')),request.args.get('basis','month'),current.date())
            with connect() as c:
                c.execute('BEGIN')
                report=accounting.snapshot(c,start,end,current)
                report['exceptions']=accounting.control_exceptions(c,current)
                report['monthly_closes']=accounting.monthly_closes(c,start[:7]) if request.args.get('basis','month')=='month' else []
                report['comparison']=accounting.monthly_comparison(c,request.args.get('month',current.strftime('%Y-%m')),current,report) if request.args.get('basis','month')=='month' else None
            response=jsonify(report)
            response.headers['Cache-Control']='private, no-store'
            return response
        except (ValueError,TypeError): return error('Invalid accounting period.',400)

    @app.post('/api/admin/accounting/close-month')
    def admin_accounting_close_month():
        if not auth(): return error('Admin login required.',403)
        try:
            x=body(); month=accounting.field(x,'month',7,True)
            with connect() as c:
                c.execute('BEGIN IMMEDIATE')
                version=accounting.save_month_close(c,month,now(),x.get('checks'))
                c.commit()
            return jsonify(ok=True,version=version)
        except (ValueError,TypeError) as exc: return error(str(exc),400)

    @app.get('/api/admin/accounting/student')
    def admin_student_accounting():
        if not auth(): return error('Admin login required.',403)
        owner=request.args.get('owner','')
        with connect() as c:
            if not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone(): return error('Student not found.',404)
            c.execute('BEGIN')
            return jsonify(accounting.student_transactions(c,owner,now()))

    @app.post('/api/admin/accounting/entry')
    def admin_accounting_entry():
        if not auth(): return error('Admin login required.',403)
        try:
            x=body(); current=now(); action=x.get('action','add')
            with connect() as c:
                c.execute('BEGIN IMMEDIATE')
                if action=='void':
                    ident=accounting.field(x,'id',100,True)
                    if c.execute('UPDATE accounting_entries SET voided=?,void_reason=\'deleted\' WHERE id=? AND voided IS NULL',(current.timestamp(),ident)).rowcount!=1: return error('Entry not found.',404)
                elif action in ('restore_entry','restore_payment'):
                    return error('Deleted transactions cannot be restored.',409)
                elif action=='exclude_order':
                    ident=accounting.field(x,'id',100,True)
                    if not accounting.archive_unpaid_order(c,ident,current): return error('Only unpaid rejected or cancelled orders can be archived once.',409)
                elif action in ('adjust_payment','exclude_payment'):
                    ident=accounting.field(x,'id',150,True)
                    report=accounting.snapshot(c,'0001-01-01','9999-12-31',current)
                    p=next((p for p in report['payments'] if p['id']==ident),None)
                    if not p: return error('Payment entry not found.',404)
                    reason=accounting.field(x,'reason',500,False) or 'Teacher accounting adjustment'
                    if action=='adjust_payment':
                        day=accounting.field(x,'day',10,True)
                        if date.fromisoformat(day).isoformat()!=day or day>current.date().isoformat(): raise ValueError('Choose a valid date up to today.')
                        amount=accounting.money(x.get('amount'),'amount',0)
                        method=accounting.field(x,'method',40,True)
                        if method not in accounting.METHODS: raise ValueError('Invalid payment method.')
                    else:
                        day=p['day']; amount=abs(p['amount']); method=p['method']
                    c.execute("INSERT INTO accounting_payment_adjustments(payment_id,action,day,amount,method,reason,created) VALUES(?,?,?,?,?,?,?)",(ident,{'adjust_payment':'edit','exclude_payment':'exclude'}[action],day,amount,method,reason,current.timestamp()))
                elif action in ('edit_refund','edit_entry'):
                    ident=accounting.field(x,'id',100,True)
                    prior=c.execute("SELECT * FROM accounting_entries WHERE id=? AND voided IS NULL",(ident,)).fetchone()
                    if not prior or (action=='edit_refund' and prior['kind']!='refund'): return error('Entry not found.',404)
                    data=accounting.entry(dict(x,kind=prior['kind'],student_id=x.get('student_id',prior['student_id'])),current.date())
                    if data['student_id'] and not c.execute('SELECT 1 FROM students WHERE id=?',(data['student_id'],)).fetchone(): return error('Student not found.',404)
                    if not data['receipt'] and prior['receipt']:
                        for k in ('receipt','receipt_name','receipt_type'): data[k]=prior[k]
                    c.execute("UPDATE accounting_entries SET voided=?,void_reason='superseded' WHERE id=?",(current.timestamp(),ident))
                    accounting.insert(c,'acct_'+secrets.token_hex(16),data,current.timestamp(),prior['template_id'])
                elif action=='repeat':
                    ident=accounting.field(x,'id',100,True)
                    r=c.execute("SELECT * FROM accounting_entries WHERE id=? AND kind='expense' AND recurring=1 AND voided IS NULL",(ident,)).fetchone()
                    if not r: return error('Recurring expense not found.',404)
                    if r['day'][:7]>=current.strftime('%Y-%m'): return error('Repeat an earlier month only.',409)
                    data=accounting.entry(dict(kind='expense',day=x.get('day'),category=r['category'],description=r['description'],amount=r['amount'],vat=r['vat'],method=r['method']),current.date())
                    if data['day'][:7]!=current.strftime('%Y-%m'): return error('Choose a date this month.',400)
                    accounting.insert(c,'acct_'+secrets.token_hex(16),data,current.timestamp(),ident)
                elif action=='add':
                    data=accounting.entry(x,current.date())
                    if data['student_id'] and not c.execute('SELECT 1 FROM students WHERE id=?',(data['student_id'],)).fetchone(): return error('Student not found.',404)
                    accounting.insert(c,'acct_'+secrets.token_hex(16),data,current.timestamp())
                else: return error('Invalid action.',400)
                c.commit()
            return jsonify(ok=True)
        except sqlite3.IntegrityError: return error('This settlement reference or monthly repeat already exists.',409)
        except (ValueError,TypeError) as exc: return error(str(exc),400)

    @app.get('/api/admin/accounting/receipt/<ident>')
    def admin_accounting_receipt(ident):
        if not auth(): return error('Admin login required.',403)
        with connect() as c:
            r=c.execute('SELECT receipt,receipt_name,receipt_type FROM accounting_entries WHERE id=?',(ident,)).fetchone()
        if not r or not r['receipt']: return error('Receipt not found.',404)
        return Response(r['receipt'],mimetype=r['receipt_type'],headers={'Content-Disposition':"attachment; filename*=UTF-8''"+quote(r['receipt_name'],safe=''),'Cache-Control':'no-store','X-Content-Type-Options':'nosniff'})
