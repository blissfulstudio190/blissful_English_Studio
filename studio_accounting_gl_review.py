"""Compact reconciliation controls and reviewed-evidence fingerprint for monthly closing."""
from collections import defaultdict
import hashlib

from studio_accounting_gl_store import dump
from studio_accounting_reconcile import active_events, allocation_totals, grant_funding, grant_orders
from studio_accounting_reconcile_report import compatible, ledger_targets


def reconciliation_control(c,report,current):
    targets=ledger_targets(report)
    links=active_events(c,'evidence')
    used=allocation_totals(links)
    by_evidence=defaultdict(list)
    for item in links:
        by_evidence[item['subject']].append(item)
    evidence=[dict(r) for r in c.execute("""SELECT id,day,amount,kind,method FROM accounting_external_evidence
        WHERE day<=? ORDER BY id""",(current.date().isoformat(),))]
    unresolved_days=[row['day'] for row in evidence if not fully_matched(row,by_evidence[row['id']],used,targets)]
    unresolved=len(unresolved_days)
    funding=grant_funding(c)
    states={e['subject']:e['action'] for e in active_events(c,'classification')}
    grants=grant_orders(c)
    unreviewed=sum(not funding.get(key) and states.get(key,'unreviewed') in ('unreviewed','pending')
                   for key in grants)
    warnings={name:value for name,value in [('Unreconciled external evidence',unresolved),
              ('Unfunded / unclassified manual passes',unreviewed)] if value}
    # Every reconciliation change invalidates a reviewed close, even if exception counts stay equal.
    event_id=c.execute('SELECT COALESCE(MAX(id),0) FROM accounting_reconcile_events').fetchone()[0]
    token=hashlib.sha256(dump(dict(evidence=evidence,event_id=event_id)).encode()).hexdigest()
    return warnings,token,unresolved_days


def fully_matched(row,links,used,targets):
    return row['amount']==sum(link['amount'] for link in links
        if compatible(row,targets.get(link['target'])) and used[link['target']]<=targets[link['target']]['amount'])
