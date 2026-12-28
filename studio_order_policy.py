"""Order checks shared by checkout, invoice delivery and account changes.

The caller holds the transaction. SQL fragments below use pass_orders AS p.
"""
from studio_pass_catalog import ONE_PASS_SALES

# A grant (₩0) or verification order (₩1) is never a purchased trial.
# Historical purchases retain their identity when the catalog price changes.
# One pass bought on its own is a regular purchase, told apart by its price.
SINGLE_PASS = "(p.quantity=1 AND (p.duration,p.amount) IN (VALUES {}))".format(
    ','.join(f'({n},{won})' for n, won in ONE_PASS_SALES))
TRIAL_PASS = f"p.duration=50 AND p.quantity=1 AND p.amount>1 AND NOT {SINGLE_PASS}"
REGULAR_PASS = f"p.amount>1 AND (p.quantity>1 OR {SINGLE_PASS})"

UNPAID_CARD = """p.status='card_pending' AND p.payment_method IS 'card'
    AND p.remaining=0 AND p.paymentKey IS NULL AND p.bank_reference IS NULL
    AND NOT EXISTS (SELECT 1 FROM accounting_payments a WHERE a.order_id=p.id)"""

# This exception only releases checkout. Account changes still have to wait
# for staff to resolve the original order, even if a replacement was issued.
CANCEL_REQUESTED = """EXISTS (SELECT 1 FROM pass_order_requests r
    WHERE r.order_id=p.id AND r.state='pending' AND r.kind='cancel')"""
RELEASED_CARD = f"({UNPAID_CARD} AND {CANCEL_REQUESTED})"


def trial_purchase_blocker(c, owner):
    """Return the purchased pass kind, including payments awaiting review."""
    row = c.execute(f"""SELECT CASE WHEN {TRIAL_PASS} THEN 'trial' ELSE 'regular' END
        FROM pass_orders p WHERE p.student_id=? 
          AND (({REGULAR_PASS}) OR ({TRIAL_PASS}))
          AND (p.status IN ('processing','review','paid','demo','refund_pending','refunded')
               OR (p.status='card_pending' AND NOT ({UNPAID_CARD})))
        ORDER BY ({TRIAL_PASS}) DESC LIMIT 1""", (owner,)).fetchone()
    return row[0] if row else None


def has_nontrial_booking(c, owner):
    """Check again when an external trial invoice settles after checkout."""
    return c.execute(f"""SELECT 1 FROM bookings b WHERE b.student_id=? AND b.status IN ('paid','demo')
                         AND NOT EXISTS (SELECT 1 FROM pass_orders p WHERE p.student_id=b.student_id
                                         AND p.id=b.pass_order AND {TRIAL_PASS}) LIMIT 1""",
                     (owner,)).fetchone() is not None


def pending_trial_orders(c, owner):
    """Unresolved trial orders across methods, excluding released cancellations."""
    return c.execute(f"""SELECT p.id,p.status,p.amount,p.customerKey FROM pass_orders p
        WHERE p.student_id=? AND {TRIAL_PASS}
          AND p.status IN ('pending','bank_pending','card_pending')
          AND NOT {RELEASED_CARD}
        ORDER BY p.created DESC,p.rowid DESC""", (owner,)).fetchall()


def has_pending_payment(c, owner):
    return c.execute("""SELECT 1 FROM pass_orders WHERE student_id=?
        AND status IN ('pending','bank_pending','card_pending','processing','review','refund_pending')
        LIMIT 1""", (owner,)).fetchone() is not None


def has_pending_booking(c, owner):
    return c.execute("""SELECT 1 FROM bookings WHERE student_id=?
        AND status IN ('pending','processing','review') LIMIT 1""", (owner,)).fetchone() is not None
