"""Build and validate reconciliation against the current, existing ledger."""
from datetime import date, datetime

import studio_accounting as accounting
from studio_accounting_gl_store import closed_through
import studio_accounting_reconcile as store
from studio_accounting_validation import field, money


def ledger_targets(report):
    items = {}
    for p in report['payments']:
        if p['source'] not in ('live','legacy'):
            continue
        key = p['id']
        items[key] = dict(id=key, name=p['name'], student_id=p['student_id'],
                          day=p['day'], amount=abs(p['amount']), method=p['method'],
                          kind=p['kind'], label='Website payment' if p['source']=='live' else 'Legacy payment · verify')
    for entry in report['entries']:
        if entry['voided'] is not None or entry['kind'] not in ('sale', 'refund'):
            continue
        key = 'entry:' + entry['id']
        items[key] = dict(id=key, name=entry['student_name'] or entry['description'],
                          student_id=entry['student_id'], day=entry['day'], amount=entry['amount'],
                          method=entry['method'], kind='purchase' if entry['kind']=='sale' else 'refund',
                          label='Manual accounting record')
    return items


def compatible(evidence, target):
    if not target or evidence['kind'] != target['kind'] or evidence['method'] != target['method']:
        return False
    # A deterministically identified, verified late-entry receipt is posted in the open period.
    if target.get('id')=='entry:external_'+str(evidence['id']):
        return evidence['amount']==target['amount']
    # Nearby days are suggestions only, not authority to write or credit a payment.
    return abs((date.fromisoformat(evidence['day']) - date.fromisoformat(target['day'])).days) <= 3


def ledger_for(c, day, current):
    selected = date.fromisoformat(day)
    return ledger_targets(accounting.snapshot(c, date.fromordinal(max(1,selected.toordinal()-3)).isoformat(),
                                              date.fromordinal(min(date.max.toordinal(),selected.toordinal()+3)).isoformat(), current))


def link_evidence(c, data, current):
    ident = field(data, 'subject', 64, True)
    target = field(data, 'target', 200, True)
    evidence = c.execute('SELECT * FROM accounting_external_evidence WHERE id=?', (ident,)).fetchone()
    if not evidence:
        raise ValueError('External evidence not found.')
    links = store.active_events(c, 'evidence')
    reason = field(data, 'reason', 500, True)
    if data.get('action') == 'unlink':
        if not any(x['subject']==ident and x['target']==target for x in links):
            raise ValueError('Link no longer exists.')
        store.event(c, 'evidence', ident, target, 'unlink', 0, reason, current)
        return
    item = ledger_for(c, evidence['day'], current).get(target)
    if not item and target=='entry:external_'+ident:
        item=recorded_external_target(c,ident)
    if not compatible(evidence, item):
        raise ValueError('Transaction type, method or date does not match.')
    amount = money(data.get('amount'), 'allocation', 1)
    other = [x for x in links if (x['subject'], x['target']) != (ident, target)]
    if (sum(x['amount'] for x in other if x['subject']==ident)+amount > evidence['amount']
            or sum(x['amount'] for x in other if x['target']==target)+amount > item['amount']):
        raise ValueError('Allocation exceeds the remaining transaction amount.')
    store.event(c, 'evidence', ident, target, 'link', amount, reason, current)


def recorded_external_target(c,ident):
    row=c.execute("SELECT id,day,kind,method,amount,student_id,description,reference FROM accounting_entries WHERE id=? AND voided IS NULL",('external_'+ident,)).fetchone()
    if not row or row['reference']!='recon:'+ident:
        return None
    return dict(id='entry:'+row['id'],day=row['day'],kind='purchase' if row['kind']=='sale' else 'refund',
                method=row['method'],amount=row['amount'],student_id=row['student_id'],name=row['description'])


def evidence_view(c, targets, start, end):
    links = store.active_events(c, 'evidence')
    used = store.allocation_totals(links)
    result = []
    for row in c.execute("""SELECT * FROM accounting_external_evidence WHERE day BETWEEN ? AND ?
                             ORDER BY day DESC,id""", (start,end)):
        entry = dict(row)
        matched = []
        for link in links:
            if link['subject'] != entry['id']:
                continue
            target = targets.get(link['target'])
            if not target and link['target']=='entry:external_'+entry['id']:
                target=recorded_external_target(c,entry['id'])
            valid = compatible(entry, target) and used[link['target']] <= target['amount']
            matched.append(dict(link, valid=bool(valid), label=target['name'] if target else 'Archived or missing entry'))
        allocated = sum(x['amount'] for x in matched if x['valid'])
        candidates = [dict(t, available=t['amount']-used.get(t['id'],0)) for t in targets.values()
                      if compatible(entry,t) and t['amount']>used.get(t['id'],0)]
        candidates.sort(key=lambda t: (t['name']!=entry['buyer'], t['amount']!=entry['amount'], t['day']))
        result.append(dict(entry, allocated=allocated, links=matched,
                           candidates=candidates[:30]))
    return result


def grants_view(c, current, start, end):
    links = store.active_events(c, 'grant')
    states = {e['subject']:e['action'] for e in store.active_events(c, 'classification')}
    funding = store.grant_funding(c)
    used = store.allocation_totals(links)
    sales = store.manual_sales(c)
    result = []
    for grant in store.grant_orders(c).values():
        day = datetime.fromtimestamp(grant['created'], current.tzinfo).date().isoformat()
        if not start <= day <= end:
            continue
        matched = [dict(e, label=sales.get(e['target'],{}).get('description','Archived or missing sale'))
                   for e in links if e['subject']==grant['id']]
        candidates = [dict(s, available=s['amount']-used.get(s['id'],0)) for s in sales.values()
                      if s['student_id']==grant['student_id'] and s['amount']>used.get(s['id'],0)]
        result.append(dict(grant, day=day, funded=funding.get(grant['id'],0), links=matched,
                           state=states.get(grant['id'],'unreviewed'), candidates=candidates[:50]))
    return result


def report(c, start, end, current):
    # Include the three-day candidate margin even at the boundary of a period.
    margin_start = max(date.min.toordinal(), date.fromisoformat(start).toordinal()-3)
    margin_end = min(date.max.toordinal(), date.fromisoformat(end).toordinal()+3)
    targets = ledger_targets(accounting.snapshot(c,date.fromordinal(margin_start).isoformat(),
                                                 date.fromordinal(margin_end).isoformat(),current))
    students=[dict(r) for r in c.execute('SELECT id,name FROM students ORDER BY name')]
    return dict(evidence=evidence_view(c,targets,start,end), grants=grants_view(c,current,start,end), students=students)


def record_missing(c, data, current):
    """After an explicit review, record only genuinely missing external money.

    A matching existing transaction or an outstanding website order must instead
    go through the existing review workflow; never silently credit a new order.
    """
    ident=field(data,'subject',64,True)
    owner=field(data,'student_id',200,True)
    evidence=c.execute('SELECT * FROM accounting_external_evidence WHERE id=?',(ident,)).fetchone()
    if not evidence or not c.execute('SELECT 1 FROM students WHERE id=?',(owner,)).fetchone():
        raise ValueError('Choose actual evidence and an existing student.')
    if any(x['subject']==ident for x in store.active_events(c,'evidence')):
        raise ValueError('This transaction already has accounting links.')
    reason=field(data,'reason',500,True)
    targets=ledger_for(c,evidence['day'],current)
    for target in targets.values():
        if (compatible(evidence,target) and target['amount']==evidence['amount']
                and (target['student_id']==owner or not target['student_id'])):
            raise ValueError('A possible existing record must be reviewed and linked first.')
    if evidence['kind']=='purchase' and c.execute("""SELECT 1 FROM pass_orders
        WHERE student_id=? AND status IN ('processing','review','card_pending','bank_pending')
        AND amount>0 LIMIT 1""",(owner,)).fetchone():
        raise ValueError('An outstanding website order needs review before recording another payment.')
    key='external_'+ident
    if c.execute('SELECT 1 FROM accounting_entries WHERE id=?',(key,)).fetchone():
        raise ValueError('This evidence was recorded earlier. Review the original audit record.')
    day=current.date().isoformat() if evidence['day'][:7]<=closed_through(c) else evidence['day']
    entry=accounting.entry(dict(kind='sale' if evidence['kind']=='purchase' else 'refund',
        day=day,amount=evidence['amount'],student_id=owner,method=evidence['method'],
        description='Verified external tuition '+evidence['kind'],
        reference='recon:'+ident),current.date())
    accounting.record_entry(c,key,entry,current)
    store.event(c,'evidence',ident,'entry:'+key,'link',evidence['amount'],reason,current)


def verified_tagged_groups(c):
    """Only the already verified provider worker's tagged payments are eligible."""
    groups={}
    for row in c.execute("""SELECT p.id,p.paymentKey,p.amount,a.paid_at,a.method
        FROM card_invoice_payments m JOIN pass_orders lead ON lead.id=m.order_id
        JOIN pass_orders p ON p.id IN (lead.id,lead.id||'_2',lead.id||'_3')
        JOIN accounting_payments a ON a.order_id=p.id AND a.live=1
        WHERE m.state='matched' AND m.proof IS NOT NULL AND lead.paymentKey GLOB 'payssam:*'
        AND p.paymentKey IN (lead.paymentKey,lead.paymentKey||'#2',lead.paymentKey||'#3')"""):
        reference=row['paymentKey'].split('#')[0]
        groups.setdefault(store.external_id('payssam',reference),[]).append(dict(row))
    return groups


def automatically_match_tagged(c, rows, current):
    """Exact existing invoice proof can reconcile evidence without any new sale.

    Generic amounts, names, historical direct invoices and mismatches remain
    human-reviewed. This does not invoke the provider or settle an order.
    """
    groups=verified_tagged_groups(c)
    links=store.active_events(c,'evidence')
    used=store.allocation_totals(links)
    already={link['subject'] for link in links}
    for row in rows:
        group=groups.get(row['id'])
        if not group or row['kind']!='purchase' or row['id'] in already:
            continue
        targets=ledger_for(c,row['day'],current)
        if not exact_tagged_match(row,group,targets,used,current):
            continue
        for payment in group:
            key='purchase:'+payment['id']
            store.event(c,'evidence',row['id'],key,'link',payment['amount'],
                        'Verified existing tagged provider invoice',current)
            used[key]=payment['amount']


def exact_tagged_match(row, group, targets, used, current):
    if sum(x['amount'] for x in group)!=row['amount']:
        return False
    for payment in group:
        key='purchase:'+payment['id']
        target=targets.get(key)
        paid_day=datetime.fromtimestamp(payment['paid_at'],current.tzinfo).date().isoformat()
        if (not target or target['day']!=row['day'] or paid_day!=row['day']
                or target['amount']!=payment['amount'] or target['method']!=row['method']
                or payment['method']!=row['method'] or used.get(key,0)):
            return False
    return True
