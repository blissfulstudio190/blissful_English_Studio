"""Reconciliation metadata for external receipts and manually granted passes.

The existing accounting ledger remains the only source of monetary totals.
Confirming a link never grants, revokes, charges or refunds a pass.
"""
from datetime import date, datetime
from hashlib import sha256
import re

from studio_accounting_validation import field, money, METHODS

SOURCES = ('payssam', 'bank', 'cash')
GRANT_STATES = ('unreviewed', 'pending', 'complimentary', 'adjustment')
MAX_IMPORT = 500


def init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS accounting_external_evidence(
        id TEXT PRIMARY KEY, source TEXT NOT NULL, day TEXT NOT NULL, kind TEXT NOT NULL,
        amount INTEGER NOT NULL, method TEXT NOT NULL, buyer TEXT NOT NULL,
        reference_hint TEXT NOT NULL, created REAL NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS accounting_payssam_native_refs(
        approval_id TEXT PRIMARY KEY, evidence_id TEXT NOT NULL UNIQUE)""")
    c.execute("""CREATE TABLE IF NOT EXISTS accounting_reconcile_events(
        id INTEGER PRIMARY KEY AUTOINCREMENT, scope TEXT NOT NULL, subject TEXT NOT NULL,
        target TEXT NOT NULL, action TEXT NOT NULL, amount INTEGER NOT NULL,
        reason TEXT NOT NULL, created REAL NOT NULL)""")
    c.execute("""CREATE INDEX IF NOT EXISTS accounting_reconcile_subject
        ON accounting_reconcile_events(scope,subject,target,id)""")
    c.execute("""CREATE TABLE IF NOT EXISTS accounting_grant_units(
        order_id TEXT PRIMARY KEY, units REAL NOT NULL CHECK(units>0))""")
    c.execute("""CREATE INDEX IF NOT EXISTS accounting_external_day
        ON accounting_external_evidence(day)""")


def external_id(source,reference):
    return sha256(f'{source}:{reference}'.encode()).hexdigest()


def normalize_evidence(raw, today):
    if not isinstance(raw, dict):
        raise ValueError('Invalid transaction.')
    source = raw.get('source')
    kind = raw.get('kind')
    method = raw.get('method')
    if source not in SOURCES or kind not in ('purchase', 'refund') or method not in METHODS:
        raise ValueError('Check source, transaction type and payment method.')
    if (source == 'payssam' and method not in ('Card', 'Debit card')
            or source == 'bank' and method != 'Bank transfer'
            or source == 'cash' and method != 'Cash'):
        raise ValueError('Payment method does not match source.')
    day = field(raw, 'day', 10, True)
    if day != date.fromisoformat(day).isoformat() or day > today.isoformat():
        raise ValueError('Choose a valid payment date up to today.')
    reference = field(raw, 'reference', 120, True)
    if not re.fullmatch(r'[A-Za-z0-9:_./-]+', reference):
        raise ValueError('Use an opaque transaction ID, not a card or account number.')
    if source=='payssam' and kind=='purchase' and re.fullmatch(r'(?i)(?:BES-|payssam:)[a-f0-9]{12}',reference):
        reference='payssam:'+reference.split('-' if '-' in reference else ':',1)[1].upper()
    ident = external_id(source,reference)
    return dict(id=ident, source=source, day=day, kind=kind,
                amount=money(raw.get('amount'), 'amount', 2), method=method,
                buyer=field(raw, 'buyer', 100), reference_hint=ident[:12])


def import_rows(c, rows, current, *, save=False):
    """Validate all rows first. A reused reference must have identical evidence."""
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_IMPORT:
        raise ValueError('Import 1–500 transactions at a time.')
    unique = {}
    for raw in rows:
        row = normalize_evidence(raw, current.date())
        previous = unique.get(row['id'])
        if previous is not None and previous != row:
            raise ValueError('Conflicting transaction ID in this file.')
        unique[row['id']] = row
    result = []
    for row in unique.values():
        previous = c.execute('SELECT * FROM accounting_external_evidence WHERE id=?', (row['id'],)).fetchone()
        if previous and any(previous[key] != value for key, value in row.items()):
            raise ValueError('A transaction ID already exists with different evidence. Review the original.')
        result.append(dict(row, recorded=bool(previous)))
    if save:
        c.executemany("""INSERT OR IGNORE INTO accounting_external_evidence
          (id,source,day,kind,amount,method,buyer,reference_hint,created)
          VALUES(:id,:source,:day,:kind,:amount,:method,:buyer,:reference_hint,:created)""",
                      [dict(row, created=current.timestamp()) for row in unique.values()])
    return result


def active_events(c, scope):
    """Read the latest append-only event per allocation or manual classification."""
    return [dict(r) for r in c.execute("""SELECT e.* FROM accounting_reconcile_events e
       JOIN (SELECT MAX(id) AS id FROM accounting_reconcile_events
             WHERE scope=? GROUP BY subject,target) latest ON e.id=latest.id
       WHERE e.action<>'unlink' ORDER BY e.id""", (scope,))]


def event(c, scope, subject, target, action, amount, reason, current):
    c.execute("""INSERT INTO accounting_reconcile_events
      (scope,subject,target,action,amount,reason,created) VALUES(?,?,?,?,?,?,?)""",
              (scope, subject, target, action, amount, reason, current.timestamp()))


def issued_units(c):
    return {r[0]:r[1] for r in c.execute('SELECT order_id,units FROM accounting_grant_units')}


def grant_orders(c):
    return {r['id']: dict(r) for r in c.execute("""SELECT p.id,p.student_id,p.duration,p.quantity,p.remaining,
        p.created,p.status,p.expires_at,u.units,COALESCE(s.name,'Former student') AS name
        FROM pass_orders p LEFT JOIN students s ON s.id=p.student_id
        LEFT JOIN accounting_grant_units u ON u.order_id=p.id
        WHERE p.id GLOB 'grant_*' AND p.amount=0 AND p.status IN ('paid','revoked')
        ORDER BY p.created DESC""")}


def manual_sales(c):
    return {r['id']: dict(r) for r in c.execute("""SELECT id,student_id,amount,day,method,description
        FROM accounting_entries WHERE kind='sale' AND voided IS NULL AND student_id<>'' AND amount>1""")}


def allocation_totals(events, *, excluding=None):
    result = {}
    for link in events:
        if (link['subject'], link['target']) != excluding:
            result[link['target']] = result.get(link['target'], 0) + link['amount']
    return result


def grant_funding(c):
    """Use only same-owner, active sale allocations. Invalidated links remain auditable."""
    links = active_events(c, 'grant')
    if not links:
        return {}
    grants, sales = grant_orders(c), manual_sales(c)
    totals = allocation_totals(links)
    funding = {}
    for link in links:
        grant, sale = grants.get(link['subject']), sales.get(link['target'])
        if (grant and sale and grant['student_id'] == sale['student_id']
                and totals[sale['id']] <= sale['amount']):
            key = grant['id']
            funding[key] = funding.get(key, 0) + link['amount']
    return funding


def link_grant(c, data, current):
    grant = grant_orders(c).get(field(data, 'subject', 200, True))
    target = field(data, 'target', 200, True)
    if not grant:
        raise ValueError('Manual pass not found.')
    existing = active_events(c, 'grant')
    reason = field(data, 'reason', 500, True)
    if data.get('action') == 'unlink':
        if not any(e['subject'] == grant['id'] and e['target'] == target for e in existing):
            raise ValueError('Allocation no longer exists.')
        event(c, 'grant', grant['id'], target, 'unlink', 0, reason, current)
        return
    sale = manual_sales(c).get(target)
    if not sale or grant['student_id'] != sale['student_id'] or grant['status'] != 'paid':
        raise ValueError('Select an active sale belonging to this student.')
    amount = money(data.get('amount'), 'allocation', 1)
    units = grant['units'] if grant['units'] is not None else data.get('units')
    if (type(units) not in (int,float) or not grant['quantity']-1 < units <= grant['quantity']
            or units < grant['remaining'] or units*2 != int(units*2)):
        raise ValueError('Confirm the original number of issued passes (including half passes).')
    used = allocation_totals(existing, excluding=(grant['id'], target)).get(target, 0)
    if used + amount > sale['amount']:
        raise ValueError('Allocation exceeds the unallocated receipt amount.')
    c.execute('INSERT OR IGNORE INTO accounting_grant_units VALUES(?,?)',(grant['id'],units))
    event(c, 'grant', grant['id'], target, 'link', amount, reason, current)
    event(c, 'classification', grant['id'], '', 'unreviewed', 0, reason, current)


def classify_grant(c, data, current):
    ident = field(data, 'subject', 200, True)
    state = data.get('state')
    if ident not in grant_orders(c) or state not in GRANT_STATES:
        raise ValueError('Invalid manual pass or classification.')
    if any(x['subject'] == ident for x in active_events(c, 'grant')):
        raise ValueError('Remove the payment allocations before classifying this pass.')
    event(c, 'classification', ident, '', state, 0, field(data, 'reason', 500, True), current)
