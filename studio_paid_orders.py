"""Settle verified purchases under the caller's order write transaction."""
import re
import time

import studio_notice_visibility as notice_visibility
import studio_order_policy as policy
import studio_settings as settings
import studio_order_items as order_items
from studio_pass_catalog import is_trial
from studio_order_receipts import issue_paid_receipt
from studio_passes import issued_pass_validity


def complete_paid_order(c, order, *, prior, reference, paid_at, method, live=True,
                        notify_student=True, issued_at=None):
    """Grant once and record the payment, receipt and notices in the same commit.

    Each caller has authenticated its source. Only Toss stores its key before
    confirmation. A matching key, amount and owner must survive that round trip.
    """
    if not c.in_transaction or prior not in ('processing', 'bank_pending', 'card_pending') or not reference:
        raise ValueError('Expected a verified payment under the order lock.')
    ident, owner = order['id'], order['student_id']
    items = order_items.stored(c, ident)
    amount = items[0]['amount'] if items else order['amount']

    def validity(item):
        return issued_pass_validity(item['duration'], item['amount'], item['quantity'],
                                    paid_at if issued_at is None else issued_at)
    expiry, weeks = validity(dict(duration=order['duration'], amount=amount, quantity=order['quantity']))
    bank = prior == 'bank_pending'
    changed = c.execute("""UPDATE pass_orders SET status='paid',remaining=quantity,amount=?,
                expires_at=?,validity_weeks=?,bank_reference=?,paymentKey=?
            WHERE id=? AND student_id=? AND duration=? AND quantity=? AND amount=?
              AND status=? AND remaining=0 AND bank_reference IS NULL AND paymentKey IS ?
              AND (status!='bank_pending' OR bank_auto=1)""",
        (amount, expiry, weeks, reference if bank else None, None if bank else reference,
         ident, owner, order['duration'], order['quantity'], order['amount'], prior,
         reference if prior == 'processing' else None))
    if changed.rowcount != 1:
        return False
    # The payment insertion sets the regular pass window from paid_at. A
    # ledger conflict must abort the transaction, never grant another pass.
    parts = order_items.add_paid_parts(c, ident, items, validity) if items else []
    for part in (ident, *parts):
        c.execute("INSERT INTO accounting_payments(order_id,paid_at,method,live) VALUES(?,?,?,?)",
                  (part, paid_at, method, int(live)))
        if live and order['amount'] > 1 and issue_paid_receipt(c, part, owner) is None:
            raise ValueError('The payment receipt could not be archived.')
    if notify_student:
        notice_visibility.queue_content_notification(c, 'payment_notice', ident, owner=owner)
    return True


def _manual_match(c, order):
    """Do not double-count manual work done while this invoice was outstanding."""
    return c.execute("""SELECT 1 FROM accounting_entries WHERE student_id=:student_id
            AND kind='sale' AND voided IS NULL AND amount=:amount AND created>=:created
        UNION ALL SELECT 1 FROM manual_payment_receipts WHERE student_id=:student_id
            AND order_id IS NULL AND voided_at IS NULL AND amount=:amount AND issued_at>=:created
        UNION ALL SELECT 1 FROM pass_orders WHERE student_id=:student_id AND id GLOB 'grant_*'
            AND amount=0 AND status='paid' AND duration=:duration AND quantity=:quantity
            AND created>=:created LIMIT 1""", dict(order)).fetchone() is not None


def settle_payssam(c, order_id, paid_at, reference):
    """Recheck eligibility after the worker has matched the exact paid invoice.

    The worker revalidates the signed customer and invoice binding under this
    same lock. No browser, notification transport or other network I/O here.
    """
    now = time.time()
    if (not c.in_transaction or not settings.PUBLIC or settings.STAGING or settings.REVIEW_MODE
            or type(paid_at) not in (int, float) or not 0 < paid_at <= now + 5
            or not isinstance(reference, str) or not re.fullmatch(r'payssam:[A-F0-9]{12}', reference)):
        return False
    order = c.execute(f"""SELECT p.id,p.student_id,p.created,p.duration,p.quantity,p.amount,j.sent_at,{order_items.ITEMS} AS items
        FROM pass_orders p JOIN card_invoice_jobs j ON j.order_id=p.id
        JOIN students s ON s.id=p.student_id
        WHERE p.id=? AND s.id<>? AND {policy.UNPAID_CARD} AND p.amount>1
          AND j.state='sent' AND j.sent_at BETWEEN p.created AND ? AND j.invoice_code=?
          AND NOT EXISTS (SELECT 1 FROM pass_order_requests WHERE order_id=p.id AND state='pending')
          AND NOT EXISTS (SELECT 1 FROM pass_orders WHERE paymentKey=?)
          AND NOT EXISTS (SELECT 1 FROM manual_payment_receipts WHERE order_id=p.id)""",
        (order_id, settings.REVIEW_ID, now + 5, reference.removeprefix('payssam:'), reference)).fetchone()
    # A quick payment can precede the worker's delivery confirmation. Never
    # accept a provider timestamp from before the order's creation second.
    if (not order or paid_at < int(order['created']) or paid_at < order['sent_at'] - 60
            or not order_items.price_ok(order)
            or _manual_match(c, order)):
        return False
    owner = order['student_id']
    if not order_items.of(order) and is_trial(order['duration'], order['quantity'], order['amount']):
        if (policy.trial_purchase_blocker(c, owner) or policy.has_nontrial_booking(c, owner)
                or any(r['id'] != order_id for r in policy.pending_trial_orders(c, owner))):
            return False
    return complete_paid_order(c, order, prior='card_pending', reference=reference,
                               paid_at=paid_at, method='Card')
