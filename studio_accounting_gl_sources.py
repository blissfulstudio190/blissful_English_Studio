"""Deterministic payment, grant, expense and earned-tuition journal projection."""
from collections import defaultdict
from decimal import Decimal

from studio_accounting_gl_store import compact, line, pair
from studio_accounting_validation import won
from studio_accounting_sources import ledger_orders
from studio_accounting_reconcile import active_events, allocation_totals, grant_orders, issued_units
from studio_passes import pass_booking_allocations


def money_account(method):
    method = (method or '').lower()
    if 'card' in method or 'toss' in method:
        return '1100'
    if 'bank' in method or 'transfer' in method:
        return '1010'
    if method == 'cash':
        return '1000'
    return '1190'


def expense_account(method):
    return '2110' if money_account(method) == '1100' else money_account(method)


def put(result, key, day, memo, lines, *, origin_day=None):
    lines = compact(lines)
    if lines:
        result[key] = dict(day=day, origin_day=origin_day or day, memo=memo, lines=lines)


def manual_entry(row, warnings):
    amount, vat = row['amount'], row['vat'] or 0
    method, kind = money_account(row['method']), row['kind']
    if row['vat'] is None and kind != 'settlement':
        warnings['VAT not recorded'] += 1
    if kind == 'sale':
        deposit = row['deposit']
        if deposit is not None and method == '1100':
            return [line('1010', debit=deposit), line('5100', debit=amount-deposit),
                    line('2000', credit=amount-vat), line('2200', credit=vat)]
        return [line(method, debit=amount), line('2000', credit=amount-vat), line('2200', credit=vat)]
    if kind == 'refund':
        warnings['Manual refund needs liability/revenue allocation'] += 1
        if row['deposit'] is not None and method=='1100':
            return [line('9990',debit=amount-vat),line('2200',debit=vat),
                    line('1010',credit=row['deposit']),line('5100',credit=amount-row['deposit'])]
        return [line('9990', debit=amount-vat), line('2200', debit=vat), line(method, credit=amount)]
    if kind == 'expense':
        return [line('5000', debit=amount-vat), line('1300', debit=vat),
                line(expense_account(row['method']), credit=amount)]
    fee = row['fees']
    if fee < 0:
        return [line('1010', debit=amount), line('5100', credit=-fee), line('1100', credit=amount+fee)]
    return [line('1010', debit=amount), line('5100', debit=fee), line('1100', credit=amount+fee)]


def manual_funding(c, sales):
    links = active_events(c, 'grant')
    grants = grant_orders(c)
    totals = allocation_totals(links)
    net = defaultdict(Decimal)
    days = {}
    allocated=defaultdict(int)
    for link in links:
        sale = sales.get(link['target'])
        grant = link['subject']
        if (grant in grants and sale and sale['amount'] and totals[sale['id']] <= sale['amount']
                and grants[grant]['student_id']==sale['student_id']):
            gross=Decimal(sale['amount']); rate=(gross-(sale['vat'] or 0))/gross
            prior=allocated[sale['id']]
            allocated[sale['id']]+=link['amount']
            net[grant] += won(allocated[sale['id']]*rate)-won(prior*rate)
            days[grant] = max(days.get(grant, ''), sale['day'])
    return {key: (won(value), days[key]) for key, value in net.items()}


def lesson_events(c, current, warnings):
    events = defaultdict(list)
    for row in c.execute("""SELECT id,date,end,status,pass_order,pass_allocations FROM bookings
        WHERE status IN ('paid','no_show') AND pass_order IS NOT NULL ORDER BY date,end,id"""):
        if row['date']+'T'+row['end'] > current.strftime('%Y-%m-%dT%H:%M'):
            continue
        try:
            allocation=defaultdict(Decimal)
            for key, fraction in pass_booking_allocations(row):
                value=Decimal(str(fraction))
                if not value.is_finite() or value<=0:
                    raise ValueError('Invalid allocation')
                allocation[key]+=value
            for key,value in allocation.items():
                events[key].append((row['date'],1,str(row['id']),value))
        except (ValueError, TypeError, ArithmeticError):
            warnings['Invalid lesson allocation'] += 1
    return events


def order_projection(result, events, key, funded, units, warnings):
    """Chronological cumulative rounding; refunds reduce deferral before earned revenue."""
    paid, earned, refunded, delivered = 0, 0, 0, Decimal(0)
    for day, kind, ident, item in sorted(events):
        if kind == 0:
            paid += item['amount']
            put(result, ident, day, 'Pass receipt', pair(money_account(item['method']), '2000', item['amount']))
        elif kind == 1:
            available = max(0, paid-refunded-earned)
            delivered += item
            entitlement = won(Decimal(funded)*delivered/units) if units > 0 else 0
            value = min(available, max(0, entitlement-earned))
            earned += value
            if value:
                put(result, 'lesson:'+key+':'+ident, day, 'Delivered lesson', pair('2000','4000',value))
            if entitlement > earned:
                warnings['Lesson exceeds remaining funded tuition'] += 1
        else:
            amount = -item['amount']
            deferred = min(amount, max(0, paid-refunded-earned))
            refunded += amount
            put(result, ident, day, 'Pass refund', [
                line('2000', debit=deferred), line('4090', debit=amount-deferred),
                line(money_account(item['method']),credit=amount)])


def payment_events(report,warnings):
    by_order = defaultdict(list)
    amounts = {}
    for payment in report['payments']:
        key = payment['order']
        kind = 0 if payment['kind'] == 'purchase' else 2
        if kind == 0:
            amounts[key] = payment['amount']
        by_order[key].append((payment['day'],kind,payment['id'],payment))
        if payment['source'] == 'legacy':
            warnings['Legacy payment requires evidence'] += 1
        if money_account(payment['method']) == '1190':
            warnings['Unknown payment method'] += 1
        if kind == 0:
            warnings['Website payment VAT not established'] += 1
    return by_order, amounts


def desired(c,current,report):
    result={}
    warnings=defaultdict(int)
    by_order,amounts=payment_events(report,warnings)
    active = [row for row in report['entries'] if row['voided'] is None]
    evidence_days={row['id']:row['day'] for row in c.execute('SELECT id,day FROM accounting_external_evidence')}
    for row in active:
        origin=evidence_days.get(row['id'].removeprefix('external_')) if row['id'].startswith('external_') else None
        put(result, 'entry:'+row['id'], row['day'], row['kind']+' · '+row['category'], manual_entry(row,warnings),origin_day=origin)
    grants = manual_funding(c, {row['id']:row for row in active if row['kind']=='sale'})
    units = issued_units(c)
    lessons = lesson_events(c,current,warnings)
    for order in ledger_orders(c,None):
        project_order(result,order,by_order,amounts,grants,units,lessons,warnings)
    for key, events in by_order.items():
        order_projection(result,events,key,amounts.get(key,0),Decimal(0),warnings)
    return result, dict(warnings)



def project_order(result,order,by_order,amounts,grants,units,lessons,warnings):
    key = order['id']
    amount = amounts.get(key, 0)
    events = by_order.pop(key, [])
    if key in grants and not amount:
        amount, funding_day = grants[key]
        # Receipt already exists as a manual sale; synthetic funding is not posted again.
        events = [(max(day,funding_day),kind,ident,item) for day,kind,ident,item in lessons.get(key,[])]
        recognized_grant(result,key,amount,units.get(key,order['quantity']),events,warnings)
        return
    if not events:
        return
    receipt_day=next((day for day,kind,_,_ in events if kind==0),'')
    events.extend((max(day,receipt_day),kind,ident,item) for day,kind,ident,item in lessons.get(key,[]))
    order_projection(result,events,key,amount,Decimal(str(order['quantity'])),warnings)

def recognized_grant(result,key,amount,units,events,warnings):
    delivered, earned = Decimal(0), 0
    for day, _, ident, fraction in sorted(events):
        delivered += fraction
        value = min(amount, won(Decimal(amount)*delivered/Decimal(str(units))))-earned if units else 0
        if value > 0:
            put(result,'lesson:'+key+':'+ident,day,'Delivered manual-pass lesson',pair('2000','4000',value))
            earned += value
        if not units or delivered > Decimal(str(units)):
            warnings['Manual pass usage exceeds funding'] += 1
