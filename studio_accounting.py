"""Bookkeeping reports for KRW management, not statutory tax returns."""
from datetime import date, timedelta
from decimal import Decimal

import studio_accounting_fees as card_fees
from studio_accounting_reconcile import grant_funding, issued_units

from studio_accounting_closing import CLOSE_CHECKS, monthly_closes, save_month_close as persist_month_close
from studio_accounting_entries import (
    init, insert, archive_unpaid_order, student_manual_entries, ledger_entries,
)
from studio_accounting_validation import CATEGORIES, METHODS, KINDS, money, field, entry, period, won
from studio_accounting_sources import ledger_orders, latest_adjustments, cash_events
from studio_accounting_payments import (
    project_payments, payment_totals,
)
from studio_accounting_passes import prepare_passes, lesson_totals, pass_balances


def save_month_close(c, month, current, checks):
    return persist_month_close(c, month, current, checks, snapshot)


def record_entry(c, ident, entry, current, template_id=''):
    """Insert one manual entry; a card payout also takes its fee from the payments it covers."""
    covered = []
    if entry['kind'] == 'settlement':
        first = (date.fromisoformat(entry['day']) - timedelta(days=card_fees.PAYOUT_DAYS)).isoformat()
        covered = card_fees.settle(entry, snapshot(c, first, entry['day'], current)['payments'], card_fees.rates(c))
    insert(c, ident, entry, current.timestamp(), template_id)
    card_fees.link(c, ident, covered)


def student_transactions(c,owner,current):
    """Reuse ledger projection without reading other students or lesson aggregates."""
    return snapshot(c,'0001-01-01','9999-12-31',current,student_owner=owner)


def adjustable_payment(c, ident, current):
    """Project only the requested active ledger payment under the caller's write lock.

    Preserve exactly the same test/legacy/excluded filters and adjusted values as
    the full report, without scanning all students, bookings, expenses or passes.
    """
    kind, _, key = ident.partition(':')
    if kind == 'purchase' and key:
        order_id, refund = key, None
    elif kind == 'refund' and key.isascii() and key.isdecimal() and len(key) <= 19:
        refund = c.execute(
            "SELECT id,order_id,amount,created FROM pass_refund_events WHERE id=? AND action='complete'",
            (key,)).fetchone()
        if not refund or str(refund['id']) != key:
            return None
        order_id = refund['order_id']
    else:
        return None
    orders = ledger_orders(c, None, order_id=order_id)
    if not orders:
        return None
    order = orders[0]
    stamp, amount = (refund['created'], -refund['amount']) if refund is not None else (
        order['paid_at'] or order['created'], order['amount'])
    change = c.execute(
        "SELECT * FROM accounting_payment_adjustments WHERE payment_id=? ORDER BY id DESC LIMIT 1",
        (ident,)).fetchone()
    adjustments = {ident: dict(change)} if change else {}
    payments, _, _, _ = project_payments(
        [(ident, kind, order, stamp, amount)], adjustments,
        '0001-01-01', '9999-12-31', current, None)
    return payments[0] if payments else None


def monthly_cash_flow(payments, entries, estimates=None):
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
    for month, fee in (estimates or {}).items():
        net[month] = net.get(month, 0) - fee
        month_bucket(month)['fees'] += fee
    return net, flow


def operating_entries(entries):
    active = []
    by_kind = {kind: [] for kind in KINDS}
    for row in entries:
        if row['voided'] is not None:
            continue
        active.append(row)
        if row['kind'] in by_kind:
            by_kind[row['kind']].append(row)
    return active, by_kind['expense'], by_kind['sale'], by_kind['settlement'], by_kind['refund']


def snapshot(c, start, end, current, *, student_owner=None, compare_month=None):
    """Use one transaction and one scan of each source, including the optional prior period."""
    comparison = comparison_period(compare_month, current) if compare_month and student_owner is None else None
    orders = ledger_orders(c, student_owner)
    by_id = {order['id']: order for order in orders}
    adjustments = latest_adjustments(c, student_owner)
    events = cash_events(c, orders, by_id, student_owner)
    payments, excluded_payments, real_test_receipts, real_test_refunds = project_payments(
        events, adjustments, start, end, current, comparison)
    table, settled, linked = card_fees.rates(c), card_fees.paid_out(c), card_fees.linked_entries(c)
    card_fees.mark_payments(payments, table, settled)
    if student_owner is not None:
        entries = ledger_entries(c, start, end, student_owner)
        card_fees.mark_entries(entries, table)
        return dict(payments=payments, excluded_payments=excluded_payments, entries=entries, categories=CATEGORIES)
    entries = ledger_entries(c, min(start, comparison['start']) if comparison else start, end)
    card_fees.mark_entries(entries, table)
    pending = prepare_passes(orders, grant_funding(c), issued_units(c))
    earned, noshow, minutes, students = lesson_totals(c, by_id, current, start, end, comparison)
    if comparison:
        card_fees.mark_payments(comparison['payments'], table, settled)
        finish_comparison(comparison, entries, linked)
        entries = [entry for entry in entries if entry['day'] >= start]
    gross, refund, legacy_gross, legacy_refund, buyers, bundles = payment_totals(payments, by_id)
    pass_rows, unused, reserved, expired, outstanding_minutes, expiring_minutes, expiring_value = pass_balances(orders, current)
    active, expenses, sales, settlements, manual_refunds = operating_entries(entries)
    cash = operating_cash(expenses, sales, settlements, manual_refunds)
    refund += cash['refund']
    manual, cost, fees = cash['manual_sales'], cash['expenses'], cash['fees']
    estimates = card_fees.monthly_estimates(payments, active, linked)
    estimated_fees = sum(estimates.values())
    fees += estimated_fees
    expense_categories = expense_totals(expenses)
    monthly,flow = monthly_cash_flow(payments,active,estimates)
    templates=[dict(r) for r in c.execute("SELECT id,day,category,description,amount,vat,method FROM accounting_entries WHERE kind='expense' AND recurring=1 AND voided IS NULL ORDER BY day DESC")]
    performance = management_performance(gross,refund,manual,cost,fees,buyers,earned,noshow,minutes,
                                         outstanding_minutes,expiring_minutes,expiring_value)
    attention = review_flags(pass_rows, expenses, payments, pending)
    totals = dict(real_test_receipts=real_test_receipts, real_test_refunds=real_test_refunds,
                  gross=gross, refund=refund, legacy_gross=legacy_gross, legacy_refund=legacy_refund,
                  manual_sales=manual, expenses=cost, fees=fees, estimated_fees=estimated_fees,
                  net_receipts=gross-refund+manual,
                  cash_surplus=gross-refund+manual-cost-fees, settlements=cash['settlements'],
                  pending_refunds=pending, unused=won(unused), reserved=won(reserved), expired=won(expired),
                  ended=won(earned), noshow=won(noshow), teaching_minutes=minutes, students=len(students),
                  **vat_totals(expenses, sales, manual_refunds))
    excluded_orders = [key[6:] for key, change in adjustments.items()
                       if key.startswith('order:') and change['action'] == 'exclude']
    report = dict(excluded_order_ids=excluded_orders, performance=performance, attention=attention,
                  flow=flow, start=start, end=end, as_of=current.date().isoformat(), payments=payments,
                  excluded_payments=excluded_payments, entries=entries, passes=pass_rows, templates=templates,
                  categories=CATEGORIES, methods=METHODS, totals=totals, bundles=bundles,
                  expense_categories=expense_categories, monthly=monthly, card_rates=table)
    if compare_month:
        report['comparison'] = comparison
    return report


def expense_totals(expenses):
    totals = {}
    for row in expenses:
        category = row['category']
        totals[category] = totals.get(category, 0) + row['amount']
    return totals


def management_performance(gross, refund, manual, cost, fees, buyers, earned, noshow, minutes,
                           outstanding_minutes, expiring_minutes, expiring_value):
    # A management view only: cash surplus and delivered lesson value have different bases.
    teaching_value=earned-noshow
    outflows=cost+fees
    return dict(paying_students=len(buyers),
        average_pass_receipts_per_buyer=won(Decimal(gross)/len(buyers)) if buyers else None,
        delivered_value_per_hour=won(Decimal(teaching_value)*60/minutes) if minutes else None,
        delivered_less_recorded_cost_per_hour=won(Decimal(teaching_value-outflows)*60/minutes) if minutes else None,
        cash_surplus_ratio=round((gross-refund+manual-outflows)/(gross-refund+manual)*100,1) if gross-refund+manual>0 else None,
        outstanding_minutes=round(float(outstanding_minutes),2),
        expiring_minutes=round(float(expiring_minutes),2),expiring_value=won(expiring_value))

def review_flags(pass_rows, expenses, payments, pending):
    return dict(pass_adjustments=sum(1 for p in pass_rows if abs(p['gap'])>1 and not p['expired']),
        missing_expense_evidence=sum(1 for e in expenses if not e['receipt_name']),
        legacy_payments=sum(1 for p in payments if p['source']=='legacy'),
        pending_refunds=pending)


def vat_totals(expenses, sales, refunds):
    output = sum(r['vat'] or 0 for r in sales) - sum(r['vat'] or 0 for r in refunds)
    return dict(output_vat_recorded=output, input_vat_recorded=sum(r['vat'] or 0 for r in expenses),
                unknown_vat=sum(r['vat'] is None for r in expenses + sales + refunds))


def operating_cash(expenses, sales, settlements, refunds):
    return dict(expenses=sum(r['amount'] for r in expenses), manual_sales=sum(r['amount'] for r in sales),
                settlements=sum(r['amount'] for r in settlements), fees=sum(r['fees'] for r in settlements),
                refund=sum(r['amount'] for r in refunds))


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


def comparison_period(month, current):
    """Compare same elapsed days for current month; complete periods for prior months."""
    selected=date.fromisoformat(month+'-01')
    if selected>current.date().replace(day=1) or selected==date.min:
        return None
    prior=selected-timedelta(days=1)
    prior_start=prior.replace(day=1)
    partial=selected==current.date().replace(day=1)
    end=prior.replace(day=min(current.day,prior.day)) if partial else prior
    return dict(start=prior_start.isoformat(), end=end.isoformat(), partial=partial,
                payments=[], totals=dict(net_receipts=0, refund=0, ended=0))


def finish_comparison(comparison, entries, linked):
    period_entries = [row for row in entries if comparison['start'] <= row['day'] <= comparison['end']]
    estimates = card_fees.monthly_estimates(comparison.pop('payments'), period_entries, linked)
    _, expenses, sales, settlements, refunds = operating_entries(period_entries)
    totals = comparison['totals']
    cash = operating_cash(expenses, sales, settlements, refunds)
    totals['ended'] = won(totals['ended'])
    totals['refund'] += cash['refund']
    totals['net_receipts'] += cash['manual_sales'] - cash['refund']
    totals['expenses'] = cash['expenses']
    totals['fees'] = cash['fees'] + sum(estimates.values())
    totals['cash_surplus'] = totals['net_receipts'] - totals['expenses'] - totals['fees']


def monthly_comparison(c, month, current, report):
    """Compatibility for callers that already requested a standalone report."""
    comparison = comparison_period(month, current)
    if not comparison:
        return None
    comparison.pop('payments')
    previous = snapshot(c, comparison['start'], comparison['end'], current)
    keys = ('net_receipts', 'cash_surplus', 'expenses', 'fees', 'ended', 'refund')
    comparison['totals'] = {key: previous['totals'][key] for key in keys}
    return comparison
