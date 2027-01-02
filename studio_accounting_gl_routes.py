"""Admin-only general ledger and accounting period controls."""
import sqlite3
from flask import jsonify, request
from studio_http import private_json
import studio_accounting_gl as gl
import studio_accounting_gl_store as store


def sync_if_due(c,current):
    last=gl.sync_status(c)['last_sync']
    if last is None or current.timestamp()-last<300:
        return dict(posted=0,revision=store.revision(c),skipped=True)
    return gl.sync(c,current)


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
                if action in ('sync','auto-sync'):
                    result=sync_if_due(c,current) if action=='auto-sync' else gl.sync(c,current)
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
