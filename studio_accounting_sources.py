"""Read source payment evidence and owner-scoped accounting adjustments once."""


def order_source(row):
    if row['live']==0 or row['refund_origin']=='demo' or row['status']=='demo' or row['amount']==1: return 'test'
    if row['status'] not in ('paid','refund_pending','refunded') or not row['has_payment'] or row['amount']<=0: return 'excluded'
    return 'live' if row['live']==1 else 'legacy'


def ledger_orders(c, student_owner, *, order_id=None):
    """Read the order evidence once for both pass balances and signed cash events."""
    filters, args = [], []
    if student_owner is not None:
        filters.append("p.student_id=?")
        args.append(student_owner)
    if order_id is not None:
        filters.append("p.id=?")
        args.append(order_id)
    where = " WHERE " + " AND ".join(filters) if filters else ""
    orders=[dict(r) for r in c.execute("""SELECT p.id,p.student_id,p.duration,p.quantity,p.remaining,p.amount,p.status,p.created,p.expires_at,
      CASE WHEN COALESCE(p.paymentKey,'')<>'' OR (p.payment_method='bank' AND COALESCE(p.bank_reference,'')<>'') THEN 1 ELSE 0 END has_payment,
      a.paid_at,a.method,a.live,
      (SELECT prior_status FROM pass_refund_events f WHERE f.order_id=p.id AND f.action='hold' ORDER BY f.id DESC LIMIT 1) refund_origin,
      (SELECT COALESCE(SUM(amount),0) FROM pass_refund_events f WHERE f.order_id=p.id AND f.action='complete') refunded,
      (SELECT name FROM students s WHERE s.id=p.student_id) student_name
      FROM pass_orders p LEFT JOIN accounting_payments a ON a.order_id=p.id""" +
      where + " ORDER BY p.created DESC", args)]
    for order in orders:
        order['source'] = order_source(order)
    return orders


def latest_adjustments(c, student_owner):
    adjustment_scope = ""
    adjustment_args = ()
    if student_owner is not None:
        adjustment_scope = """ WHERE payment_id IN (
          SELECT 'purchase:'||id FROM pass_orders WHERE student_id=?
          UNION ALL SELECT 'refund:'||f.id FROM pass_refund_events f
            JOIN pass_orders p ON p.id=f.order_id WHERE p.student_id=? AND f.action='complete')"""
        adjustment_args = (student_owner,student_owner)
    return {r['payment_id']:dict(r) for r in c.execute(
        "SELECT a.* FROM accounting_payment_adjustments a JOIN (SELECT payment_id,MAX(id) id FROM accounting_payment_adjustments"
        + adjustment_scope + " GROUP BY payment_id) b ON a.id=b.id", adjustment_args)}


def cash_events(c, orders, by_id, student_owner):
    for order in orders:
        yield 'purchase:' + order['id'], 'purchase', order, order['paid_at'] or order['created'], order['amount']
    refund_sql = "SELECT id,order_id,amount,created FROM pass_refund_events WHERE action='complete'"
    if student_owner is not None:
        refund_sql += " AND order_id IN (SELECT id FROM pass_orders WHERE student_id=?)"
    for f in c.execute(refund_sql+" ORDER BY created DESC", (student_owner,) if student_owner is not None else ()):
        r=by_id.get(f['order_id'])
        if r:
            yield 'refund:' + str(f['id']), 'refund', r, f['created'], -f['amount']
