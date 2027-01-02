"""Double-entry accounting services. Call writes within one BEGIN IMMEDIATE transaction."""
import json
from datetime import date, timedelta

import studio_accounting as accounting
import studio_accounting_gl_sources as sources
import studio_accounting_gl_store as store
from studio_accounting_closing import CLOSE_CHECKS
from studio_accounting_validation import money, field
from studio_accounting_gl_review import reconciliation_control


def sync_one(c, key, old, wanted, current):
    if old and wanted and (old['origin_day'],old['lines'],old['memo']) == (
        wanted['origin_day'],store.dump(wanted['lines']),wanted['memo']):
        return
    if old:
        store.reverse(c,old,store.posting_day(c,old['day'],current),'Source correction',current)
        c.execute('DELETE FROM accounting_gl_sources WHERE source=?',(key,))
    if wanted:
        ident = store.post(c,key,wanted['origin_day'],store.posting_day(c,wanted['day'],current),
                           wanted['memo'],wanted['lines'],current)
        c.execute('INSERT INTO accounting_gl_sources VALUES(?,?)',(key,ident))


def sync(c, current):
    report = accounting.snapshot(c,'0001-01-01',current.date().isoformat(),current)
    desired, warnings = sources.desired(c,current,report)
    for name, count in accounting.control_exceptions(c,current).items():
        if count:
            warnings[name] = count
    controls,review_token,unresolved_days=reconciliation_control(c,report,current)
    warnings.update(controls)
    old = {r['source']:r for r in c.execute("""SELECT j.* FROM accounting_gl_sources s
        JOIN accounting_gl_journal j ON j.id=s.journal_id""")}
    before = store.revision(c)
    for key in sorted(set(old)|set(desired)):
        sync_one(c,key,old.get(key),desired.get(key),current)
    c.execute("INSERT OR REPLACE INTO accounting_gl_sync VALUES(1,?,?,?,?)",
              (current.timestamp(),store.dump(warnings),review_token,store.dump(unresolved_days)))
    return dict(posted=store.revision(c)-before, revision=store.revision(c))


def account_totals(c, start, end):
    rows = {code:dict(account=code,name=name,type=kind,opening=0,debit=0,credit=0)
            for code,(name,kind) in store.ACCOUNTS.items()}
    for item in c.execute("""SELECT json_extract(l.value,'$.account') code,
        sum(CASE WHEN j.day<? THEN json_extract(l.value,'$.debit')-json_extract(l.value,'$.credit') ELSE 0 END) opening,
        sum(CASE WHEN j.day>=? THEN json_extract(l.value,'$.debit') ELSE 0 END) debit,
        sum(CASE WHEN j.day>=? THEN json_extract(l.value,'$.credit') ELSE 0 END) credit
        FROM accounting_gl_journal j, json_each(j.lines) l WHERE j.day<=? GROUP BY code""",
        (start,start,start,end)):
        rows[item['code']].update(opening=item['opening'],debit=item['debit'],credit=item['credit'])
    for row in rows.values():
        row['closing'] = row['opening']+row['debit']-row['credit']
    return list(rows.values())


def statements(rows):
    result = dict(assets=0,liabilities=0,equity=0,revenue=0,expenses=0,profit=0,
                  cumulative_profit=0,period_debit=0,period_credit=0,trial_difference=0)
    for row in rows:
        balance = row['closing']
        movement = row['debit']-row['credit']
        kind = row['type']
        result['period_debit'] += row['debit']
        result['period_credit'] += row['credit']
        result['trial_difference'] += balance
        if kind in ('asset','liability','equity'):
            result[{'asset':'assets','liability':'liabilities','equity':'equity'}[kind]] += balance if kind=='asset' else -balance
        else:
            result['revenue' if kind=='revenue' else 'expenses'] += -movement if kind=='revenue' else movement
            result['cumulative_profit'] -= balance
    result['profit'] = result['revenue']-result['expenses']
    result['equity'] += result['cumulative_profit']
    return result


def sync_status(c):
    row = c.execute('SELECT created,warnings,review_token,unresolved_days FROM accounting_gl_sync WHERE id=1').fetchone()
    return dict(last_sync=row[0] if row else None,warnings=json.loads(row[1]) if row else {},review_token=row[2] if row else '',unresolved_days=json.loads(row[3]) if row else [])


def month_report(c, month, current, *, include_entries=True):
    start,end = accounting.period(month,'month',current.date())
    closed = c.execute('SELECT created,snapshot,revision FROM accounting_gl_closes WHERE month=?',(month,)).fetchone()
    through = store.closed_through(c)
    if closed:
        report = json.loads(closed['snapshot'])
        report.update(closed_at=closed['created'],revision=closed['revision'],status='closed')
    else:
        rows=account_totals(c,start,end)
        report=dict(month=month,start=start,end=end,accounts=rows,totals=statements(rows),**sync_status(c),
                    revision=store.revision(c),status='locked' if through and month<=through else 'open')
    report['closed_through']=through
    report['blockers']=closing_blockers(report) if report['status']=='open' else []
    earliest=c.execute('SELECT MIN(substr(day,1,7)) FROM accounting_gl_journal').fetchone()[0]
    next_close=next_month(through) if through else earliest
    report['next_close']=next_close
    report['can_close'] = bool(report['status']=='open' and month<current.strftime('%Y-%m') and (
        not next_close or month==next_close))
    if include_entries:
        report['entries'] = journal_entries(c,start,end)
    return report


def journal_entries(c,start,end):
    return [dict(id=r['id'],source=r['source'],day=r['day'],origin_day=r['origin_day'],
                 memo=r['memo'],lines=json.loads(r['lines']),reverse_of=r['reverse_of'],
                 reversed=bool(r['reversed']),created=r['created'])
            for r in c.execute("""SELECT j.*, EXISTS(SELECT 1 FROM accounting_gl_journal r
                WHERE r.reverse_of=j.id) reversed FROM accounting_gl_journal j
                WHERE j.day BETWEEN ? AND ? ORDER BY j.day,j.id""",(start,end))]


def closing_blockers(report):
    blockers=[row['name']+' must be reconciled to zero before closing' for row in report['accounts']
              if row['account'] in ('1190','9990') and row['closing']]
    if any(day<=report['end'] for day in report.get('unresolved_days',[])):
        blockers.append('Reconcile all imported payment evidence through this month before closing.')
    return blockers


def next_month(month):
    return (date.fromisoformat(month+'-01').replace(day=28)+timedelta(days=4)).strftime('%Y-%m')


def manual_lines(data):
    raw=data.get('lines')
    if not isinstance(raw,list) or not 2<=len(raw)<=100:
        raise ValueError('Enter 2–100 debit or credit lines.')
    lines=[]
    for row in raw:
        if not isinstance(row,dict) or row.get('account') not in store.ACCOUNTS:
            raise ValueError('Choose a valid account.')
        debit=money(row.get('debit',0),'debit')
        credit=money(row.get('credit',0),'credit')
        if bool(debit)==bool(credit):
            raise ValueError('Each line needs exactly one positive debit or credit.')
        lines.append(store.line(row['account'],debit,credit))
    if sum(r['debit']-r['credit'] for r in lines):
        raise ValueError('Debits and credits must be equal.')
    return lines


def manual(c,data,current):
    day=store.validate_day(field(data,'day',10,True),current)
    memo=field(data,'memo',500,True)
    key='manual:'+field(data,'key',100,True)
    if data.get('confirmed') is not True:
        raise ValueError('Confirm this journal does not duplicate an existing transaction.')
    lines=manual_lines(data)
    old=c.execute('SELECT * FROM accounting_gl_journal WHERE source=?',(key,)).fetchone()
    if old:
        if (old['day'],old['memo'],old['lines'])!=(day,memo,store.dump(lines)):
            raise ValueError('Journal request key was already used.')
        return old['id']
    return store.post(c,key,day,day,memo,lines,current)


def reverse_manual(c,data,current):
    day=store.validate_day(field(data,'day',10,True),current)
    reason=field(data,'reason',500,True)
    ident=data.get('id')
    if type(ident) is not int or ident<=0:
        raise ValueError('Invalid journal ID.')
    row=c.execute("SELECT * FROM accounting_gl_journal WHERE id=? AND source GLOB 'manual:*'",(ident,)).fetchone()
    if not row or day<row['day']:
        raise ValueError('Select a manual journal and a date no earlier than its posting.')
    if c.execute('SELECT 1 FROM accounting_gl_journal WHERE reverse_of=?',(ident,)).fetchone():
        raise ValueError('Journal already reversed.')
    return store.reverse(c,row,day,'Manual reversal: '+reason,current)


def require_review(data,report):
    if (report['last_sync'] is None or type(data.get('revision')) is not int
            or data['revision']!=report['revision'] or data.get('review_token')!=report['review_token']):
        raise ValueError('Synchronize and review the current journal before closing.')


def close(c,data,current):
    month=field(data,'month',7,True)
    report=month_report(c,month,current,include_entries=False)
    if not report['can_close']:
        raise ValueError('Close completed months sequentially; closed periods cannot be reopened.')
    checks=data.get('checks')
    if not isinstance(checks,dict) or set(checks)!=set(CLOSE_CHECKS) or any(checks[k] is not True for k in CLOSE_CHECKS):
        raise ValueError('Confirm every monthly control.')
    if data.get('confirmed') is not True:
        raise ValueError('Confirm the irreversible lock, including any earlier periods.')
    require_review(data,report)
    sync(c,current)
    fresh=month_report(c,month,current,include_entries=False)
    if any(fresh[k]!=report[k] for k in ('revision','warnings','review_token')):
        raise ValueError('Sources changed since review. Synchronize and review again.')
    if not fresh['can_close']:
        raise ValueError('An earlier month must be closed first.')
    if fresh['totals']['trial_difference'] or fresh['totals']['period_debit']!=fresh['totals']['period_credit']:
        raise ValueError('The trial balance is not balanced.')
    if fresh['blockers']:
        raise ValueError('; '.join(fresh['blockers']))
    reason=field(data,'reason',1000,bool(fresh['warnings']))
    fresh.update(checks=checks,review_note=reason)
    c.execute('INSERT INTO accounting_gl_closes VALUES(?,?,?,?)',
              (month,current.timestamp(),fresh['revision'],store.dump(fresh)))
    return month
