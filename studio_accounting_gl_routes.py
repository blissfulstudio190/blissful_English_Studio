"""Admin-only general ledger and accounting period controls."""
import sqlite3
from flask import jsonify, request
from studio_http import private_json
import studio_accounting_gl as gl


def register(app, *, connect, auth, error, body, now):
    @app.get('/api/admin/accounting/journal')
    def admin_accounting_journal():
        if not auth():
            return error('Admin login required.',403)
        try:
            current=now()
            with connect() as c:
                c.execute('BEGIN')
                return private_json(gl.month_report(c,request.args.get('month',current.strftime('%Y-%m')),current))
        except (ValueError,TypeError) as exc:
            return error(str(exc),400)

    @app.post('/api/admin/accounting/journal/<action>')
    def admin_accounting_journal_action(action):
        if not auth():
            return error('Admin login required.',403)
        try:
            current=now()
            data=body()
            with connect() as c:
                c.execute('BEGIN IMMEDIATE')
                if action=='sync':
                    result=gl.sync(c,current)
                elif action=='manual':
                    result=dict(id=gl.manual(c,data,current))
                elif action=='reverse':
                    result=dict(id=gl.reverse_manual(c,data,current))
                elif action=='close':
                    result=dict(month=gl.close(c,data,current))
                else:
                    return error('Invalid journal action.',400)
                c.commit()
            return jsonify(ok=True,**result)
        except (ValueError,TypeError,sqlite3.IntegrityError) as exc:
            return error(str(exc),400)
