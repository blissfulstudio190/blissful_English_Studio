"""Project signed purchases, refunds and adjustments without extra SQL."""
from datetime import datetime


def is_real_test_payment(order, kind, stamp, current, start, end):
    if order['live'] != 1 or order['amount'] != 1:
        return False
    if kind != 'refund' and order['status'] not in ('paid', 'refund_pending', 'refunded'):
        return False
    return start <= datetime.fromtimestamp(stamp, current.tzinfo).date().isoformat() <= end


def project_payments(events, adjustments, start, end, current, comparison):
    payments, excluded = [], []
    test_receipts = test_refunds = 0
    for key, kind, order, stamp, amount in events:
        if order['source'] == 'excluded':
            continue
        if order['source'] == 'test':
            if is_real_test_payment(order, kind, stamp, current, start, end):
                if kind == 'refund':
                    test_refunds -= amount
                else:
                    test_receipts += amount
            continue
        day = datetime.fromtimestamp(stamp, current.tzinfo).date().isoformat()
        change = adjustments.get(key)
        item = payment_item(key, kind, order, day, amount, change)
        hidden = change and change['action'] == 'exclude'
        if start <= item['day'] <= end:
            (excluded if hidden else payments).append(item)
        if comparison and not hidden and comparison['start'] <= item['day'] <= comparison['end']:
            comparison['payments'].append(item)
            comparison['totals']['net_receipts'] += item['amount']
            if kind == 'refund':
                comparison['totals']['refund'] -= item['amount']
    payments.sort(key=lambda p: p['day'], reverse=True)
    return payments, excluded, test_receipts, test_refunds


def payment_item(key, kind, r, original_day, original_amount, change):
    item = dict(id=key, day=original_day, kind=kind, amount=original_amount, order=r['id'],
                student_id=r['student_id'], method=r['method'] or 'Unknown', source=r['source'],
                name=r['student_name'] or 'Former student', adjusted=False,
                paid_out=False, fee_estimate=0)
    if change and change['action'] != 'restore':
        item.update(day=change['day'], amount=change['amount'] if kind=='purchase' else -change['amount'],
                    method=change['method'], adjusted=True, original_day=original_day,
                    original_amount=original_amount, reason=change['reason'])
    return item


def payment_totals(payments, by_id):
    gross = refund = legacy_gross = legacy_refund = 0
    buyers, bundles = set(), {}
    for payment in payments:
        amount = payment['amount']
        if payment['kind'] == 'refund':
            refund -= amount
            if payment['source'] == 'legacy':
                legacy_refund -= amount
            continue
        gross += amount
        if payment['source'] == 'legacy':
            legacy_gross += amount
        buyers.add(payment['student_id'])
        order = by_id[payment['order']]
        key = f"{order['duration']} min × {order['quantity']}"
        bundles[key] = bundles.get(key, 0) + 1
    return gross, refund, legacy_gross, legacy_refund, buyers, bundles
