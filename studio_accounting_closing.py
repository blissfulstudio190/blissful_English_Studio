"""Versioned append-only accounting close records, independent of report queries."""
import json
from datetime import date
from studio_accounting_validation import period

CLOSE_CHECKS=('payments','passes','refunds','receipts','expenses','evidence','report_reviewed')


def monthly_closes(c,month):
    return [dict(month=r[0],version=r[1],created=r[2],snapshot=json.loads(r[3])) for r in
        c.execute("SELECT month,version,created,snapshot FROM accounting_month_closes WHERE month=? ORDER BY version DESC",(month,))]


def save_month_close(c,month,current,checks,report_factory):
    # Caller holds BEGIN IMMEDIATE. Append only; no transaction edits or hard lock.
    selected=date.fromisoformat(month+'-01')
    if selected>=current.date().replace(day=1):
        raise ValueError('Only completed calendar months can be closed.')
    if not isinstance(checks,dict) or set(checks)!=set(CLOSE_CHECKS) or any(checks[k] is not True for k in CLOSE_CHECKS):
        raise ValueError('Confirm all closing review items.')
    start,end=period(month,'month',current.date())
    report=report_factory(c,start,end,current)
    version=c.execute("SELECT COALESCE(MAX(version),0)+1 FROM accounting_month_closes WHERE month=?",(month,)).fetchone()[0]
    # Keep aggregate metrics and attestations only, not receipt images or member identities.
    saved=dict(start=start,end=end,as_of=report['as_of'],totals=report['totals'],
               performance=report['performance'],attention=report['attention'],checks=checks)
    c.execute("INSERT INTO accounting_month_closes VALUES(?,?,?,?)",(month,version,current.timestamp(),json.dumps(saved,ensure_ascii=False)))
    return version
