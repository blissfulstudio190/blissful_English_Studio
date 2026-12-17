"""Bookkeeping helpers for KRW management reports, not statutory tax returns."""
import base64
import binascii
import calendar
import json
from datetime import date, datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP

CATEGORIES=('Rent','Utilities','Hosting / software','Azure Speech','OpenAI','Marketing','Teaching materials','Equipment','Office supplies','Payment fees','Bank fees','Professional fees','Travel','Other')
METHODS=('Card','Bank transfer','Cash','Other')
KINDS=('expense','sale','settlement','refund')

def init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS accounting_entries(
      id TEXT PRIMARY KEY, kind TEXT NOT NULL, day TEXT NOT NULL, category TEXT NOT NULL,
      description TEXT NOT NULL, amount INTEGER NOT NULL, vat INTEGER,
      method TEXT NOT NULL, reference TEXT NOT NULL DEFAULT '', fees INTEGER NOT NULL DEFAULT 0,
      recurring INTEGER NOT NULL DEFAULT 0, template_id TEXT NOT NULL DEFAULT '',
      receipt_name TEXT NOT NULL DEFAULT '', receipt_type TEXT NOT NULL DEFAULT '', receipt BLOB,
      created REAL NOT NULL, voided REAL)""")
    if 'student_id' not in {r[1] for r in c.execute('PRAGMA table_info(accounting_entries)')}:
        c.execute("ALTER TABLE accounting_entries ADD COLUMN student_id TEXT NOT NULL DEFAULT ''")
    if 'void_reason' not in {r[1] for r in c.execute('PRAGMA table_info(accounting_entries)')}:
        c.execute("ALTER TABLE accounting_entries ADD COLUMN void_reason TEXT NOT NULL DEFAULT ''")
    c.execute("CREATE INDEX IF NOT EXISTS accounting_entries_student ON accounting_entries(student_id,day)")
    c.execute("CREATE INDEX IF NOT EXISTS accounting_entries_day ON accounting_entries(day,kind)")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS accounting_settlement_ref ON accounting_entries(reference) WHERE kind='settlement' AND voided IS NULL")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS accounting_recurring_month ON accounting_entries(template_id,substr(day,1,7)) WHERE template_id<>'' AND voided IS NULL")
    c.execute("""CREATE TABLE IF NOT EXISTS accounting_payments(order_id TEXT PRIMARY KEY, paid_at REAL NOT NULL, method TEXT NOT NULL, live INTEGER NOT NULL)""")

    c.execute("""CREATE TABLE IF NOT EXISTS accounting_payment_adjustments(
      id INTEGER PRIMARY KEY AUTOINCREMENT, payment_id TEXT NOT NULL, action TEXT NOT NULL,
      day TEXT NOT NULL, amount INTEGER NOT NULL, method TEXT NOT NULL, reason TEXT NOT NULL, created REAL NOT NULL)""")
    c.execute("CREATE INDEX IF NOT EXISTS accounting_payment_adjustments_key ON accounting_payment_adjustments(payment_id,id)")
    c.execute("""CREATE TABLE IF NOT EXISTS accounting_month_closes(
      month TEXT NOT NULL,version INTEGER NOT NULL,created REAL NOT NULL,
      snapshot TEXT NOT NULL,PRIMARY KEY(month,version))""")

CLOSE_CHECKS=('payments','passes','refunds','receipts','expenses','evidence','report_reviewed')

def monthly_closes(c,month):
    return [dict(month=r[0],version=r[1],created=r[2],snapshot=json.loads(r[3])) for r in
        c.execute("SELECT month,version,created,snapshot FROM accounting_month_closes WHERE month=? ORDER BY version DESC",(month,))]

def save_month_close(c,month,current,checks):
    # Caller holds BEGIN IMMEDIATE. Append only; no transaction edits or hard lock.
    selected=date.fromisoformat(month+'-01')
    if selected>=current.date().replace(day=1):
        raise ValueError('Only completed calendar months can be closed.')
    if not isinstance(checks,dict) or set(checks)!=set(CLOSE_CHECKS) or any(checks[k] is not True for k in CLOSE_CHECKS):
        raise ValueError('Confirm all closing review items.')
    start,end=period(month,'month',current.date())
    report=snapshot(c,start,end,current)
    version=c.execute("SELECT COALESCE(MAX(version),0)+1 FROM accounting_month_closes WHERE month=?",(month,)).fetchone()[0]
    # Keep aggregate metrics and attestations only, not receipt images or member identities.
    saved=dict(start=start,end=end,as_of=report['as_of'],totals=report['totals'],
               performance=report['performance'],attention=report['attention'],checks=checks)
    c.execute("INSERT INTO accounting_month_closes VALUES(?,?,?,?)",(month,version,current.timestamp(),json.dumps(saved,ensure_ascii=False)))
    return version

def money(x,name,minimum=0):
    if type(x) is not int or not minimum<=x<=1000000000: raise ValueError('Invalid '+name+'.')
    return x

def field(x,key,limit,required=False):
    v=x.get(key,'')
    if not isinstance(v,str) or len(v)>limit or (required and not v.strip()) or '\x00' in v: raise ValueError('Invalid '+key+'.')
    return v.strip()

def entry(x,today):
    kind=x.get('kind')
    if kind not in KINDS: raise ValueError('Invalid entry type.')
    day=field(x,'day',10) or today.isoformat()
    if date.fromisoformat(day).isoformat()!=day or day>today.isoformat(): raise ValueError('Choose a valid date up to today.')
    category=field(x,'category',60) or 'Other'
    if kind=='expense' and category not in CATEGORIES: raise ValueError('Choose an expense category.')
    if kind!='expense': category={'sale':'Manual revenue','refund':'Manual refund','settlement':'Bank settlement'}[kind]
    student_id=field(x,'student_id',200)
    if student_id and kind not in ('sale','refund'): raise ValueError('Only receipts and refunds can be linked to a student.')
    description=field(x,'description',200) or (category if kind=='expense' else {'sale':'Tuition payment','refund':'Tuition refund','settlement':'Bank settlement'}[kind])
    amount=money(x.get('amount'),'amount',0 if kind=='settlement' else 1)
    vat=x.get('vat')
    if vat is not None:
        vat=money(vat,'VAT')
        if vat>amount or kind=='settlement': raise ValueError('Invalid VAT amount.')
    method=x.get('method','Other')
    if method not in METHODS: raise ValueError('Invalid payment method.')
    reference=field(x,'reference',160,kind=='settlement')
    fees=money(x.get('fees',0),'fees')
    if kind!='settlement' and fees: raise ValueError('Fees are only for settlement records.')
    recurring=x.get('recurring',False)
    if type(recurring) is not bool or recurring and kind!='expense': raise ValueError('Invalid recurring expense.')
    name=''; mime=''; raw=None
    if x.get('receipt'):
        name=field(x,'receipt_name',120,True)
        name=name.replace('/','_').replace('\\','_').replace('\r','').replace('\n','')
        encoded=x['receipt']
        if not isinstance(encoded,str) or len(encoded)>1400000: raise ValueError('Receipt max. 1 MB.')
        try: raw=base64.b64decode(encoded,validate=True)
        except (ValueError,binascii.Error): raise ValueError('Invalid receipt.')
        if not raw or len(raw)>1000000: raise ValueError('Receipt max. 1 MB.')
        if raw.startswith(b'%PDF-'): mime='application/pdf'
        elif raw.startswith(b'\x89PNG\r\n\x1a\n'): mime='image/png'
        elif raw.startswith(b'\xff\xd8\xff'): mime='image/jpeg'
        else: raise ValueError('Receipt must be PDF, PNG or JPEG.')
    return dict(kind=kind,day=day,category=category,description=description,amount=amount,vat=vat,method=method,reference=reference,fees=fees,recurring=int(recurring),receipt_name=name,receipt_type=mime,receipt=raw,student_id=student_id)

def insert(c,ident,data,stamp,template_id=''):
    c.execute("""INSERT INTO accounting_entries(id,kind,day,category,description,amount,vat,method,reference,fees,recurring,template_id,receipt_name,receipt_type,receipt,created,student_id)
      VALUES(:id,:kind,:day,:category,:description,:amount,:vat,:method,:reference,:fees,:recurring,:template_id,:receipt_name,:receipt_type,:receipt,:created,:student_id)""",
      dict({'student_id':'',**data},id=ident,created=stamp,template_id=template_id))

ARCHIVABLE_ORDER_STATUSES=('bank_rejected','card_cancelled','cancelled','canceled')

def archive_unpaid_order(c,ident,current):
    """Archive a terminal unpaid order in the accounting view only. Caller holds write transaction."""
    r=c.execute("""SELECT p.id,p.status,p.created,p.amount,COALESCE(p.paymentKey,'') payment_key,
        COALESCE(p.bank_reference,'') bank_ref,a.order_id recorded FROM pass_orders p
        LEFT JOIN accounting_payments a ON a.order_id=p.id WHERE p.id=?""",(ident,)).fetchone()
    if not r or r['status'] not in ARCHIVABLE_ORDER_STATUSES or r['recorded'] or r['payment_key'] or r['bank_ref']:
        return False
    key='order:'+ident
    if c.execute("SELECT 1 FROM accounting_payment_adjustments WHERE payment_id=? AND action='exclude'",(key,)).fetchone():
        return False
    day=datetime.fromtimestamp(r['created'],current.tzinfo).date().isoformat()
    c.execute("INSERT INTO accounting_payment_adjustments(payment_id,action,day,amount,method,reason,created) VALUES(?,?,?,?,?,?,?)",
        (key,'exclude',day,r['amount'],'Other','Unpaid order archived from Accounting',current.timestamp()))
    return True

def student_manual_entries(c,owner,include_voided=False):
    sql="SELECT id,kind,day,description,amount,method,voided FROM accounting_entries WHERE student_id=? AND kind IN ('sale','refund')"
    if not include_voided: sql+=" AND voided IS NULL"
    return [dict(r) for r in c.execute(sql+" ORDER BY day DESC,created DESC",(owner,))]

def period(month,basis,today):
    if basis not in ('month','quarter','year','all'): raise ValueError('Invalid period.')
    if not isinstance(month,str) or len(month)!=7: raise ValueError('Choose a month.')
    d=date.fromisoformat(month+'-01')
    if d.strftime('%Y-%m')!=month: raise ValueError('Choose a month.')
    if basis=='all': return '0001-01-01','9999-12-31'
    m=1 if basis=='year' else ((d.month-1)//3)*3+1 if basis=='quarter' else d.month
    endm=m+(11 if basis=='year' else 2 if basis=='quarter' else 0)
    return date(d.year,m,1).isoformat(),date(d.year,endm,calendar.monthrange(d.year,endm)[1]).isoformat()

def won(value):
    return int(Decimal(str(value)).quantize(Decimal('1'),rounding=ROUND_HALF_UP))

def order_source(row):
    if row['live']==0 or row['refund_origin']=='demo' or row['status']=='demo' or row['amount']==1: return 'test'
    if row['status'] not in ('paid','refund_pending','refunded') or not row['has_payment'] or row['amount']<=0: return 'excluded'
    return 'live' if row['live']==1 else 'legacy'

def ledger_entries(c,start,end,owner=None):
    entries=[dict(r) for r in c.execute("""SELECT id,kind,day,category,description,amount,vat,method,reference,fees,recurring,template_id,receipt_name,voided,void_reason,student_id,(SELECT name FROM students WHERE id=accounting_entries.student_id) AS student_name
      FROM accounting_entries WHERE day BETWEEN ? AND ?""" +
      (" AND student_id=?" if owner is not None else "") + " ORDER BY day DESC,created DESC",
      (start,end,owner) if owner is not None else (start,end))]
    # Normalize historical provider-specific settlement labels without deleting evidence.
    for e in entries:
        if e['kind']=='settlement': e['category']='Bank settlement'
    return entries

def student_transactions(c,owner,current):
    """Reuse ledger projection without reading other students or lesson aggregates."""
    return snapshot(c,'0001-01-01','9999-12-31',current,student_owner=owner)

def monthly_cash_flow(payments, entries):
    """Report the signed cash balance and its four chart categories for the same months."""
    flow = {}
    net = {}
    def month_bucket(day):
        return flow.setdefault(day[:7], dict(receipts=0, refunds=0, expenses=0, fees=0))

    for payment in payments:
        month = payment['day'][:7]
        amount = payment['amount']
        net[month] = net.get(month, 0) + amount
        category = 'receipts' if payment['kind'] == 'purchase' else 'refunds'
        month_bucket(payment['day'])[category] += abs(amount)
    categories = {'sale':'receipts', 'refund':'refunds', 'expense':'expenses', 'settlement':'fees'}
    for entry in entries:
        month = entry['day'][:7]
        category = categories.get(entry['kind'])
        amount = entry['amount'] if category in ('receipts','refunds','expenses') else entry['fees']
        net[month] = net.get(month, 0) + (amount if category == 'receipts' else -amount)
        bucket = month_bucket(entry['day'])
        if category:
            bucket[category] += amount
    return net, flow


def snapshot(c,start,end,current,*,student_owner=None):
    """Management report; a scoped read returns only the student transaction fields."""
    # A single read transaction is held by the caller. Legacy dates are creation dates.
    def day(ts): return datetime.fromtimestamp(ts,current.tzinfo).date().isoformat()
    def in_period(s): return start<=s<=end
    def rounded(value): return won(value)
    orders=[dict(r) for r in c.execute("""SELECT p.id,p.student_id,p.duration,p.quantity,p.remaining,p.amount,p.status,p.created,p.expires_at,
      CASE WHEN COALESCE(p.paymentKey,'')<>'' OR (p.payment_method='bank' AND COALESCE(p.bank_reference,'')<>'') THEN 1 ELSE 0 END has_payment,
      a.paid_at,a.method,a.live,
      (SELECT prior_status FROM pass_refund_events f WHERE f.order_id=p.id AND f.action='hold' ORDER BY f.id DESC LIMIT 1) refund_origin,
      (SELECT COALESCE(SUM(amount),0) FROM pass_refund_events f WHERE f.order_id=p.id AND f.action='complete') refunded,
      (SELECT name FROM students s WHERE s.id=p.student_id) student_name
      FROM pass_orders p LEFT JOIN accounting_payments a ON a.order_id=p.id""" +
      (" WHERE p.student_id=?" if student_owner is not None else "") + " ORDER BY p.created DESC",
      (student_owner,) if student_owner is not None else ())]
    by_id={r['id']:r for r in orders}
    payments=[]; excluded_payments=[]; gross=refund=legacy_gross=legacy_refund=0
    adjustment_scope = ""
    adjustment_args = ()
    if student_owner is not None:
        adjustment_scope = """ WHERE payment_id IN (
          SELECT 'purchase:'||id FROM pass_orders WHERE student_id=?
          UNION ALL SELECT 'refund:'||f.id FROM pass_refund_events f
            JOIN pass_orders p ON p.id=f.order_id WHERE p.student_id=? AND f.action='complete')"""
        adjustment_args = (student_owner,student_owner)
    adjustments={r['payment_id']:dict(r) for r in c.execute(
        "SELECT a.* FROM accounting_payment_adjustments a JOIN (SELECT payment_id,MAX(id) id FROM accounting_payment_adjustments"
        + adjustment_scope + " GROUP BY payment_id) b ON a.id=b.id", adjustment_args)}
    def payment(key,kind,r,original_day,original_amount):
        change=adjustments.get(key)
        item=dict(id=key,day=original_day,kind=kind,amount=original_amount,order=r['id'],student_id=r['student_id'],method=r['method'] or 'Unknown',source=r['source'],name=r['student_name'] or 'Former student',adjusted=False)
        if change and change['action']!='restore':
            item.update(day=change['day'],amount=change['amount'] if kind=='purchase' else -change['amount'],method=change['method'],adjusted=True,original_day=original_day,original_amount=original_amount,reason=change['reason'])
            if change['action']=='exclude':
                if in_period(item['day']): excluded_payments.append(item)
                return None
        return item if in_period(item['day']) else None
    real_test_receipts=real_test_refunds=0
    pass_rows=[]; unused=reserved=expired=earned=noshow=minutes=0
    students=set(); buyers=set(); bundles={}; pending=0
    for r in orders:
        r['source']=order_source(r)
        if r['source']=='test' and r['live']==1 and r['amount']==1 and r['status'] in ('paid','refund_pending','refunded') and in_period(day(r['paid_at'] or r['created'])): real_test_receipts+=r['amount']
        if r['source'] not in ('live','legacy'): continue
        paid_day=day(r['paid_at'] or r['created'])
        p=payment('purchase:'+r['id'],'purchase',r,paid_day,r['amount'])
        if p:
            gross+=p['amount']; legacy_gross+=p['amount'] if r['source']=='legacy' else 0
            buyers.add(r['student_id'])
            payments.append(p)
            key=f"{r['duration']} min × {r['quantity']}"
            bundles[key]=bundles.get(key,0)+1
        if r['status']=='refund_pending': pending+=1
        if student_owner is not None or r['quantity']<=0: continue
        unit=Decimal(r['amount'])/Decimal(r['quantity'])
        r['unit']=unit; r['reserved']=Decimal(0); r['earned']=Decimal(0); r['noshow']=Decimal(0)
    refund_sql = "SELECT id,order_id,amount,created FROM pass_refund_events WHERE action='complete'"
    if student_owner is not None:
        refund_sql += " AND order_id IN (SELECT id FROM pass_orders WHERE student_id=?)"
    for f in c.execute(refund_sql+" ORDER BY created DESC", (student_owner,) if student_owner is not None else ()):
        r=by_id.get(f['order_id'])
        if r and r['source']=='test' and r['live']==1 and r['amount']==1 and in_period(day(f['created'])): real_test_refunds+=f['amount']
        if r and r['source'] in ('live','legacy'):
            p=payment('refund:'+str(f['id']),'refund',r,day(f['created']),-f['amount'])
            if p:
                refund-=p['amount']; legacy_refund-=p['amount'] if r['source']=='legacy' else 0
                payments.append(p)
    if student_owner is not None:
        return dict(payments=sorted(payments,key=lambda p:p['day'],reverse=True),
                    excluded_payments=excluded_payments,entries=ledger_entries(c,start,end,student_owner),
                    categories=CATEGORIES)
    current_minute = current.strftime('%Y-%m-%dT%H:%M')
    for b in c.execute("SELECT id,student_id,date,end,duration,status,pass_order,pass_allocations FROM bookings WHERE status IN ('paid','no_show') AND pass_order IS NOT NULL"):
        ended=b['date']+'T'+b['end']<=current_minute
        if not ended and b['status']=='no_show': continue
        try: alloc=json.loads(b['pass_allocations']) if b['pass_allocations'] else [[b['pass_order'],1]]
        except (TypeError,ValueError): continue
        booking_value=Decimal(0)
        for oid,fraction in alloc:
            r=by_id.get(oid)
            if not r or 'unit' not in r: continue
            value=r['unit']*Decimal(str(fraction))
            if ended:
                r['earned']+=value
                if b['status']=='no_show': r['noshow']+=value
                booking_value+=value
            elif r['status'] in ('paid','refund_pending'): r['reserved']+=value
        if ended and in_period(b['date']) and booking_value:
            earned+=booking_value
            if b['status']=='no_show': noshow+=booking_value
            else:
                minutes+=b['duration']
                if b['student_id']: students.add(b['student_id'])
    outstanding_minutes=Decimal(0); expiring_minutes=Decimal(0); expiring_value=Decimal(0)
    for r in orders:
        if 'unit' not in r: continue
        active=r['status'] in ('paid','refund_pending')
        remaining=r['unit']*Decimal(str(max(0,r['remaining']))) if active else Decimal(0)
        is_expired=bool(r['expires_at'] and r['expires_at']<current.timestamp())
        if is_expired: expired+=remaining
        else:
            unused+=remaining
            if active and r['quantity']>0:
                outstanding_minutes+=Decimal(str(max(0,r['remaining'])))*r['duration']
                if r['expires_at'] and r['expires_at']<=current.timestamp()+7*86400:
                    expiring_minutes+=Decimal(str(max(0,r['remaining'])))*r['duration']
                    expiring_value+=remaining
        if r['unit']>0: outstanding_minutes+=r['reserved']/r['unit']*r['duration']
        reserved+=r['reserved']
        gap=Decimal(r['amount']-r['refunded'])-remaining-r['reserved']-r['earned']
        pass_rows.append(dict(id=r['id'],name=r['student_name'] or 'Former student',duration=r['duration'],quantity=r['quantity'],remaining=r['remaining'],status=r['status'],source=r['source'],unbooked=rounded(remaining),reserved=rounded(r['reserved']),ended=rounded(r['earned']),expired=is_expired,expires_at=r['expires_at'],gap=rounded(gap)))
    entries=ledger_entries(c,start,end)
    active=[r for r in entries if r['voided'] is None]
    expenses=[r for r in active if r['kind']=='expense']; sales=[r for r in active if r['kind']=='sale']; settlements=[r for r in active if r['kind']=='settlement']
    manual_refunds=[r for r in active if r['kind']=='refund']
    refund+=sum(r['amount'] for r in manual_refunds)
    manual=sum(r['amount'] for r in sales); cost=sum(r['amount'] for r in expenses); fees=sum(r['fees'] for r in settlements)
    expense_categories={}
    for r in expenses: expense_categories[r['category']]=expense_categories.get(r['category'],0)+r['amount']
    monthly,flow = monthly_cash_flow(payments,active)
    templates=[dict(r) for r in c.execute("SELECT id,day,category,description,amount,vat,method FROM accounting_entries WHERE kind='expense' AND recurring=1 AND voided IS NULL ORDER BY day DESC")]
    # A management view only: cash surplus and delivered lesson value have different bases.
    teaching_value=earned-noshow
    outflows=cost+fees
    performance=dict(paying_students=len(buyers),
        average_pass_receipts_per_buyer=rounded(Decimal(gross)/len(buyers)) if buyers else None,
        delivered_value_per_hour=rounded(Decimal(teaching_value)*60/minutes) if minutes else None,
        delivered_less_recorded_cost_per_hour=rounded(Decimal(teaching_value-outflows)*60/minutes) if minutes else None,
        cash_surplus_ratio=round((gross-refund+manual-outflows)/(gross-refund+manual)*100,1) if gross-refund+manual>0 else None,
        outstanding_minutes=round(float(outstanding_minutes),2),
        expiring_minutes=round(float(expiring_minutes),2),expiring_value=rounded(expiring_value))
    attention=dict(pass_adjustments=sum(1 for p in pass_rows if abs(p['gap'])>1 and not p['expired']),
        missing_expense_evidence=sum(1 for e in expenses if not e['receipt_name']),
        legacy_payments=sum(1 for p in payments if p['source']=='legacy'),
        pending_refunds=pending)
    return dict(excluded_order_ids=[key[6:] for key,change in adjustments.items() if key.startswith('order:') and change['action']=='exclude'],performance=performance,attention=attention,flow=flow,start=start,end=end,as_of=current.date().isoformat(),payments=sorted(payments,key=lambda p:p['day'],reverse=True),excluded_payments=excluded_payments,entries=entries,passes=pass_rows,templates=templates,categories=CATEGORIES,methods=METHODS,
      totals=dict(real_test_receipts=real_test_receipts,real_test_refunds=real_test_refunds,gross=gross,refund=refund,legacy_gross=legacy_gross,legacy_refund=legacy_refund,manual_sales=manual,expenses=cost,fees=fees,net_receipts=gross-refund+manual,cash_surplus=gross-refund+manual-cost-fees,
        settlements=sum(r['amount'] for r in settlements),pending_refunds=pending,unused=rounded(unused),reserved=rounded(reserved),expired=rounded(expired),ended=rounded(earned),noshow=rounded(noshow),teaching_minutes=minutes,students=len(students),
        output_vat_recorded=sum(r['vat'] or 0 for r in sales)-sum(r['vat'] or 0 for r in manual_refunds),input_vat_recorded=sum(r['vat'] or 0 for r in expenses),unknown_vat=sum(r['vat'] is None for r in expenses+sales+manual_refunds)),
      bundles=bundles,expense_categories=expense_categories,monthly=monthly)


def control_exceptions(c, current):
    """All outstanding local exceptions, independent of selected accounting dates."""
    count=lambda sql,args=():c.execute(sql,args).fetchone()[0]
    return dict(
        pending_bank=count("SELECT COUNT(*) FROM pass_orders WHERE status='bank_pending'"),
        payment_review=count("SELECT COUNT(*) FROM pass_orders WHERE status IN ('processing','review')"),
        orphan_payments=count("SELECT COUNT(*) FROM accounting_payments a LEFT JOIN pass_orders p ON p.id=a.order_id WHERE p.id IS NULL"),
        missing_payment_ledger=count("""SELECT COUNT(*) FROM pass_orders p LEFT JOIN accounting_payments a ON a.order_id=p.id
            WHERE p.status IN ('paid','refund_pending','refunded') AND p.amount>0 AND a.order_id IS NULL
            AND (COALESCE(p.paymentKey,'')<>'' OR (p.payment_method='bank' AND COALESCE(p.bank_reference,'')<>''))"""),
        invalid_pass_balances=count("SELECT COUNT(*) FROM pass_orders WHERE remaining<0 OR remaining>quantity"),
        pending_receipts=count("SELECT COUNT(*) FROM bank_cash_receipts WHERE status IN ('queued','submitting','PENDING') OR cancel_status IN ('queued','submitting','PENDING')"),
        failed_receipts=count("SELECT COUNT(*) FROM bank_cash_receipts WHERE status IN ('FAILED','uncertain') OR cancel_status IN ('FAILED','uncertain')"))


def monthly_comparison(c, month, current, report):
    """Compare same elapsed days for current month; complete periods for prior months."""
    selected=date.fromisoformat(month+'-01')
    if selected>current.date().replace(day=1) or selected==date.min:
        return None
    prior=selected-timedelta(days=1)
    prior_start=prior.replace(day=1)
    partial=selected==current.date().replace(day=1)
    end=prior.replace(day=min(current.day,prior.day)) if partial else prior
    previous=snapshot(c,prior_start.isoformat(),end.isoformat(),current)
    keys=('net_receipts','cash_surplus','expenses','fees','ended','refund')
    return dict(start=previous['start'],end=previous['end'],partial=partial,totals={k:previous['totals'][k] for k in keys})
