"""Admin-only reconciliation endpoints. No provider calls or pass mutations."""
from flask import request

import studio_accounting as accounting
import studio_accounting_reconcile as store
from studio_accounting_payssam_export import read_export, validate_native_refs
import studio_accounting_reconcile_report as reports
from studio_http import private_json


def register(app, *, connect, auth, error, body, now):
    @app.get('/api/admin/accounting/reconcile')
    def admin_accounting_reconciliation():
        if not auth():
            return error('Admin login required.',403)
        try:
            current=now()
            start,end=accounting.period(request.args.get('month', current.strftime('%Y-%m')),
                                        request.args.get('basis','month'), current.date())
            with connect() as c:
                c.execute('BEGIN')
                result=reports.report(c,start,end,current)
            return private_json(result)
        except (ValueError,TypeError) as exc:
            return error(str(exc),400)

    @app.post('/api/admin/accounting/reconcile/<action>')
    def admin_accounting_reconcile_action(action):
        if not auth():
            return error('Admin login required.',403)
        operations={'link-evidence':reports.link_evidence,
                    'link-grant':store.link_grant,'classify-grant':store.classify_grant,
                    'record-missing':reports.record_missing}
        if action not in (*operations,'preview','import'):
            return error('Invalid reconciliation action.',404)
        try:
            data=body()
            current=now()
            if action in ('preview','import'):
                if 'payssam_file' in data:
                    if 'rows' in data:
                        raise ValueError('Choose either the original Excel export or normalized CSV.')
                    if action=='import' and data.get('verified') is not True:
                        raise ValueError('Confirm the actual evidence first.')
                    raw=read_export(data['payssam_file'])
                else:
                    raw=data.get('rows')
            with connect() as c:
                c.execute('BEGIN' if action=='preview' else 'BEGIN IMMEDIATE')
                if action in ('preview','import'):
                    if 'payssam_file' in data:
                        validate_native_refs(c,raw,current,save=action=='import')
                    rows=store.import_rows(c,raw,current,save=action=='import')
                    if action=='import':
                        reports.automatically_match_tagged(c,rows,current)
                    result=dict(rows=rows)
                else:
                    if data.get('verified') is not True:
                        return error('Confirm the actual evidence first.',400)
                    operations[action](c,data,current)
                    result=dict(ok=True)
                c.commit()
            return private_json(result)
        except (ValueError,TypeError) as exc:
            return error(str(exc),400)
