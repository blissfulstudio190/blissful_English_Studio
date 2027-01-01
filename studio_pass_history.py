"""Pass history projections. Only the teacher query selects member or operational details."""
import time
import studio_invoice_queue as invoice_queue
from studio_cash_receipts import SUMMARY_FIELDS
from studio_order_policy import UNPAID_CARD
import studio_order_items as order_items

_VOID_WATCH_SECONDS = 600

_COLUMNS = f"""
    p.id, p.display_number, p.duration, p.quantity, p.remaining, p.amount, p.status,
    p.created, p.expires_at, p.validity_weeks, p.validity_start_at, p.payment_method,
    p.bank_depositor, p.bank_auto, p.bank_cancel_requested_at,
    pr.kind AS request_kind, pr.state AS request_state,
    j.state AS invoice_state, substr(j.recipient_phone, -4) AS invoice_phone_last4,
    monitor.state AS invoice_payment_state,
    ({UNPAID_CARD}) AS card_unpaid,
    a.paid_at, a.method AS payment_detail, a.live AS payment_live,
    refund.amount AS refunded_amount, {order_items.ITEMS} AS items"""

# Requests and refunds may have multiple events. Select only the latest applicable
# row so each order appears once, including when the same pass is ordered again.
_ORDERS = """
    FROM pass_orders p
    LEFT JOIN card_invoice_jobs j ON j.order_id = p.id
    LEFT JOIN card_invoice_payments monitor ON monitor.order_id = j.order_id
    LEFT JOIN accounting_payments a ON a.order_id = p.id
    LEFT JOIN pass_order_requests pr ON pr.id = (
        SELECT MAX(id) FROM pass_order_requests WHERE order_id = p.id)
    LEFT JOIN pass_refund_events refund ON refund.id = (
        SELECT MAX(id) FROM pass_refund_events WHERE order_id = p.id AND action = 'complete')"""

_RECEIPT_COLUMNS = ', '.join(f'b.{key} AS receipt_{key}' for key in SUMMARY_FIELDS)
_RECEIPT_COLUMNS += """, EXISTS(SELECT 1 FROM manual_payment_receipts m
    WHERE m.order_id=p.id AND m.student_id=p.student_id
    ) AS has_payment_receipt, CASE WHEN p.status='refunded' THEN EXISTS(
    SELECT 1 FROM manual_payment_receipts m
    JOIN refund_receipts rr ON rr.original_receipt_id=m.id
    WHERE m.order_id=p.id AND m.student_id=p.student_id AND rr.refund_event_id=refund.id
    ) ELSE 0 END AS has_refund_receipt"""
_RECEIPT_JOIN = 'LEFT JOIN bank_cash_receipts b ON b.order_id = p.id'


def _order(row):
    """Only an unpaid combined purchase lists its items."""
    order = dict(row)
    items = order_items.parse(order.pop('items'))
    if items:
        order['items'] = items
    return order


def _with_receipt(row):
    order = _order(row)
    receipt = {key: order.pop('receipt_' + key) for key in SUMMARY_FIELDS}
    # Receipt status is NOT NULL. A NULL from the outer join means no receipt.
    order['cash_receipt'] = receipt if receipt['status'] is not None else None
    return order


def order_rows(c, ident, *, include_receipts=False):
    """Owner-only history. Certificates and student previews omit cash receipts."""
    columns, source = _COLUMNS, _ORDERS
    columns += """, EXISTS(SELECT 1 FROM card_invoice_voids v WHERE v.request_id=pr.id
        AND v.state IN ('queued','checking','voiding') AND pr.state='pending'
        AND pr.kind='cancel' AND pr.created>=?) AS watch_void"""
    if include_receipts:
        columns += ', ' + _RECEIPT_COLUMNS
        source += ' ' + _RECEIPT_JOIN
    rows = c.execute(f"""SELECT {columns} {source}
        WHERE p.student_id = ? ORDER BY p.created DESC, p.rowid DESC""",
        (time.time()-_VOID_WATCH_SECONDS, ident))
    orders = []
    for row in rows:
        order = _with_receipt(row) if include_receipts else _order(row)
        state = order.pop('invoice_state')
        payment_state = order.pop('invoice_payment_state')
        last4 = order.pop('invoice_phone_last4')
        unpaid = bool(order.pop('card_unpaid'))
        watching = order.pop('watch_void')
        if order['status'] == 'card_pending':
            order.update(invoice_queue.student_checkout_fields(state, last4, unpaid=unpaid,
                                                                payment_state=payment_state))
            if order['request_kind'] == 'cancel' and order['request_state'] == 'pending':
                order['watch_payment'] = bool(watching)
        orders.append(order)
    return orders


def manual_invoice_block_reason(order, unpaid, now):
    """Explain failed-order fallback restrictions to admins without exposing credentials."""
    if order['invoice_state'] != 'failed':
        return None
    if not unpaid:
        return 'not_unpaid'
    if (order['invoice_provider'] not in ('playwright', 'macrodroid_fallback')
            or (order['invoice_provider'] == 'macrodroid_fallback' and not order.get('invoice_code'))):
        return 'previous_provider'
    if order['invoice_sent_at'] is not None:
        return 'sent_timestamp'
    if not now - invoice_queue.MANUAL_WINDOW <= order['created'] <= now:
        return 'outside_window'
    if order['request_state'] == 'pending' and order['request_kind'] == 'cancel':
        return 'cancel_request'
    return None


def admin_order_rows(c, owner=None):
    """Teacher history with the request identifiers and delivery state for staff actions."""
    where = 'WHERE p.student_id=?' if owner is not None else ''
    args = (time.time()-_VOID_WATCH_SECONDS, time.time())
    if owner is not None:
        args += (owner,)
    rows = c.execute(f"""SELECT {_COLUMNS}, {_RECEIPT_COLUMNS},
        p.student_id, p.bank_reference, pr.id AS request_id,
        j.sent_at AS invoice_sent_at, j.attempts AS invoice_attempts, j.provider AS invoice_provider,
        j.invoice_code, (SELECT v.state FROM card_invoice_voids v WHERE v.request_id=pr.id)
            AS invoice_void_state,
        EXISTS(SELECT 1 FROM card_invoice_voids v WHERE v.request_id=pr.id
            AND v.state IN ('queued','checking','voiding')
            AND (pr.created>=? OR v.deadline>?)) AS invoice_void_active,
        s.name, COALESCE(s.guest_contact_email, s.email) AS email, s.username,
        refund.created AS refunded_at,
        (SELECT prior_status FROM pass_refund_events WHERE order_id = p.id
            AND action = 'hold' ORDER BY id DESC LIMIT 1) AS refund_origin
        {_ORDERS}
        JOIN students s ON s.id = p.student_id
        {_RECEIPT_JOIN}
        {where} ORDER BY p.created DESC, p.rowid DESC""", args)
    orders = []
    for row in rows:
        order = _with_receipt(row)
        unpaid = bool(order.pop('card_unpaid'))
        order['can_resolve_card_cancel'] = bool(unpaid and
                                               invoice_queue.can_resolve_cancel(order['invoice_state']))
        reason = manual_invoice_block_reason(order, unpaid, time.time())
        order['manual_invoice_block_reason'] = reason
        order['can_manual_invoice'] = order['invoice_state'] == 'failed' and reason is None
        orders.append(order)
    return orders
