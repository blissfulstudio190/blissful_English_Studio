"""Pass, payment, receipt and refund schema steps."""


import studio_order_items as order_items
import studio_order_requests as order_requests
import studio_invoice_queue as invoice_queue
from studio_passes import install_paid_pass_window


def pass_orders(c, new_order_display_number):
    """Migrate pass fields and preserve historical order references."""
    c.execute('CREATE TABLE IF NOT EXISTS purchase_consents(order_id TEXT PRIMARY KEY, policy_version TEXT NOT NULL, accepted_at REAL NOT NULL)')
    booking_columns = {row['name'] for row in c.execute('PRAGMA table_info(bookings)')}
    if 'pass_order' not in booking_columns:
        c.execute('ALTER TABLE bookings ADD COLUMN pass_order TEXT')
    c.execute("""CREATE TABLE IF NOT EXISTS pass_orders(id TEXT PRIMARY KEY,student_id TEXT NOT NULL,duration INTEGER NOT NULL,quantity INTEGER NOT NULL,remaining INTEGER NOT NULL DEFAULT 0,amount INTEGER NOT NULL,status TEXT NOT NULL,customerKey TEXT,paymentKey TEXT,created REAL NOT NULL)""")
    invoice_queue.install(c)
    order_requests.install(c)
    order_items.install(c)
    if 'pass_allocations' not in booking_columns:
        c.execute('ALTER TABLE bookings ADD COLUMN pass_allocations TEXT')
    # A single source-column scan is sufficient: every missing column is added
    # once, in the original migration order, using only static declarations.
    pass_columns = {row['name'] for row in c.execute('PRAGMA table_info(pass_orders)')}
    for name, kind in (
        ('expires_at', 'REAL'), ('validity_weeks', 'INTEGER'), ('validity_start_at', 'REAL'), ('validity_deadline', 'REAL'),
        ('bank_depositor', 'TEXT'), ('bank_reference', 'TEXT'), ('payment_method', 'TEXT'),
        ('display_number', 'TEXT'), ('bank_auto', 'INTEGER NOT NULL DEFAULT 0'),
        ('bank_cancel_requested_at', 'REAL'),
    ):
        if name not in pass_columns:
            c.execute('ALTER TABLE pass_orders ADD COLUMN '+name+' '+kind)
    install_paid_pass_window(c)
    c.execute('CREATE TABLE IF NOT EXISTS bankapi_sync_state(id INTEGER PRIMARY KEY CHECK(id=1),checked REAL NOT NULL,mode TEXT NOT NULL,received INTEGER NOT NULL,candidates INTEGER NOT NULL,issued INTEGER NOT NULL)')
    c.execute('CREATE TABLE IF NOT EXISTS bankapi_test_members(owner TEXT PRIMARY KEY, enabled INTEGER NOT NULL CHECK(enabled IN (0,1)))')
    c.execute('CREATE TABLE IF NOT EXISTS bankapi_prior_names(order_id TEXT NOT NULL,digest TEXT NOT NULL,PRIMARY KEY(order_id,digest))')
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS bank_reference_unique ON pass_orders(bank_reference) WHERE bank_reference IS NOT NULL")
    c.execute("CREATE UNIQUE INDEX IF NOT EXISTS pass_display_number_unique ON pass_orders(display_number) WHERE display_number IS NOT NULL")
    for r in c.execute("SELECT p.id,p.created,s.english_first_name,s.english_last_name FROM pass_orders p LEFT JOIN students s ON s.id=p.student_id WHERE p.amount>0 AND p.display_number IS NULL ORDER BY p.created,p.id").fetchall():
        c.execute('UPDATE pass_orders SET display_number=? WHERE id=?',(new_order_display_number(c,r['english_first_name'],r['english_last_name'],r['created']),r['id']))
    c.execute('CREATE INDEX IF NOT EXISTS pass_owner ON pass_orders(student_id,duration,status)')
    c.execute('''CREATE TABLE IF NOT EXISTS pass_refund_events(id INTEGER PRIMARY KEY AUTOINCREMENT,order_id TEXT NOT NULL,action TEXT NOT NULL,amount INTEGER NOT NULL DEFAULT 0,remaining REAL NOT NULL,reason TEXT NOT NULL,reference TEXT NOT NULL DEFAULT '',created REAL NOT NULL,prior_status TEXT NOT NULL)''')
    c.execute('CREATE TABLE IF NOT EXISTS pass_expiry_events(id INTEGER PRIMARY KEY AUTOINCREMENT,order_id TEXT NOT NULL,old_expiry REAL,new_expiry REAL NOT NULL,reason TEXT NOT NULL,created REAL NOT NULL)')
    c.execute('CREATE INDEX IF NOT EXISTS pass_expiry_order ON pass_expiry_events(order_id,id DESC)')

def payment_receipts(c):
    """Maintain archived receipts and payment/refund indexes."""
    c.execute("""CREATE TABLE IF NOT EXISTS manual_payment_receipts(id TEXT PRIMARY KEY,student_id TEXT NOT NULL,buyer TEXT NOT NULL,paid_on TEXT NOT NULL,item TEXT NOT NULL,amount INTEGER NOT NULL,method TEXT NOT NULL,issued_at REAL NOT NULL,issuer TEXT NOT NULL,request_id TEXT NOT NULL UNIQUE,voided_at REAL)""")
    receipt_columns={r['name'] for r in c.execute('PRAGMA table_info(manual_payment_receipts)')}
    for column in ('order_id','order_number'):
        if column not in receipt_columns:
            c.execute('ALTER TABLE manual_payment_receipts ADD COLUMN '+column+' TEXT')
    c.execute('CREATE UNIQUE INDEX IF NOT EXISTS archived_receipt_order ON manual_payment_receipts(order_id) WHERE order_id IS NOT NULL')
    c.execute('CREATE INDEX IF NOT EXISTS manual_receipts_owner ON manual_payment_receipts(student_id,issued_at DESC)')
    # A completed refund closes the order, even for a partial amount. Keep the
    # original payment snapshot intact and link a distinct proof of refund.
    c.execute("""CREATE TABLE IF NOT EXISTS refund_receipts(
        id TEXT PRIMARY KEY, original_receipt_id TEXT NOT NULL UNIQUE REFERENCES manual_payment_receipts(id),
        refund_event_id INTEGER NOT NULL UNIQUE REFERENCES pass_refund_events(id),
        amount INTEGER NOT NULL CHECK(amount>0), refunded_on TEXT NOT NULL,
        issued_at REAL NOT NULL, issuer TEXT NOT NULL)""")
    c.execute('CREATE INDEX IF NOT EXISTS pass_refund_order ON pass_refund_events(order_id,id DESC)')
    c.execute('CREATE INDEX IF NOT EXISTS pass_refund_created ON pass_refund_events(created,action)')
    c.execute('CREATE INDEX IF NOT EXISTS pass_order_created ON pass_orders(created,status)')
