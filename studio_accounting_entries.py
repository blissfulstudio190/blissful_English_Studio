"""Persist accounting entries and source evidence; validation is independent."""
from datetime import datetime

import studio_accounting_fees as card_fees
import studio_accounting_gl_store as gl_store
import studio_accounting_reconcile as reconcile

ARCHIVABLE_ORDER_STATUSES=('bank_rejected','card_cancelled','cancelled','canceled')

def init(c):
    c.execute("""CREATE TABLE IF NOT EXISTS accounting_entries(
      id TEXT PRIMARY KEY, kind TEXT NOT NULL, day TEXT NOT NULL, category TEXT NOT NULL,
      description TEXT NOT NULL, amount INTEGER NOT NULL, vat INTEGER,
      method TEXT NOT NULL, reference TEXT NOT NULL DEFAULT '', fees INTEGER NOT NULL DEFAULT 0,
      recurring INTEGER NOT NULL DEFAULT 0, template_id TEXT NOT NULL DEFAULT '',
      receipt_name TEXT NOT NULL DEFAULT '', receipt_type TEXT NOT NULL DEFAULT '', receipt BLOB,
      created REAL NOT NULL, voided REAL)""")
    columns = {row[1] for row in c.execute('PRAGMA table_info(accounting_entries)')}
    for name in ('student_id', 'void_reason', 'import_id', 'receipt_more'):
        if name not in columns:
            c.execute("ALTER TABLE accounting_entries ADD COLUMN " + name + " TEXT NOT NULL DEFAULT ''")
    if 'deposit' not in columns:
        c.execute('ALTER TABLE accounting_entries ADD COLUMN deposit INTEGER')
    c.execute("CREATE INDEX IF NOT EXISTS accounting_entries_student ON accounting_entries(student_id,day)")
    c.execute("CREATE INDEX IF NOT EXISTS accounting_entries_import ON accounting_entries(import_id) WHERE import_id<>''")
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
    card_fees.init(c)
    reconcile.init(c)
    gl_store.init(c)


def insert(c,ident,data,stamp,template_id=''):
    gl_store.assert_open(c,data['day'])
    c.execute("""INSERT INTO accounting_entries(id,kind,day,category,description,amount,vat,method,reference,fees,recurring,template_id,receipt_name,receipt_type,receipt,created,student_id,receipt_more)
      VALUES(:id,:kind,:day,:category,:description,:amount,:vat,:method,:reference,:fees,:recurring,:template_id,:receipt_name,:receipt_type,:receipt,:created,:student_id,:receipt_more)""",
      dict({'student_id':'','receipt_more':'',**data},id=ident,created=stamp,template_id=template_id))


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


def ledger_entries(c,start,end,owner=None):
    entries=[dict(r) for r in c.execute("""SELECT id,kind,day,category,description,amount,deposit,vat,method,reference,fees,recurring,template_id,receipt_name,receipt_more,voided,void_reason,student_id,(SELECT name FROM students WHERE id=accounting_entries.student_id) AS student_name
      FROM accounting_entries WHERE day BETWEEN ? AND ?""" +
      (" AND student_id=?" if owner is not None else "") + " ORDER BY day DESC,created DESC",
      (start,end,owner) if owner is not None else (start,end))]
    # Normalize historical provider-specific settlement labels without deleting evidence.
    for e in entries:
        if e['kind']=='settlement': e['category']='Bank settlement'
    return entries
