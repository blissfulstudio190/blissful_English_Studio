"""Estimate card fees until the real payout is recorded, then use the payout's own fee.

Rates are in hundredths of a percent (230 = 2.30%) and apply from their start date.
"""
from datetime import date, timedelta
from decimal import Decimal

from studio_accounting_validation import field, won

# The regular new-merchant rates from the card companies' joining notices.
# BC: credit 2.28%, debit 1.35 to 1.52%. Hana: credit 2.30%, debit 1.51%.
FIRST_RATE = ('2026-12-14', 230, 151)
CARD_METHODS = ('Card', 'Debit card')
MAX_RATE = 1000
# Card payouts arrive within a few business days; holidays can stretch that.
PAYOUT_DAYS = 14
GROUP_DAYS = 4
MAX_FEE = Decimal('0.05')


def init(c):
    fresh = not c.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name='accounting_card_rates'").fetchone()
    c.execute("""CREATE TABLE IF NOT EXISTS accounting_card_rates(
      start TEXT PRIMARY KEY, rate INTEGER NOT NULL)""")
    c.execute("""CREATE TABLE IF NOT EXISTS accounting_payout_payments(
      payment_id TEXT NOT NULL, entry_id TEXT NOT NULL, PRIMARY KEY(payment_id,entry_id))""")
    if 'debit' not in {row[1] for row in c.execute('PRAGMA table_info(accounting_card_rates)')}:
        c.execute('ALTER TABLE accounting_card_rates ADD COLUMN debit INTEGER')
        c.execute('UPDATE accounting_card_rates SET debit=? WHERE start=? AND rate=?', (FIRST_RATE[2], *FIRST_RATE[:2]))
    if fresh:
        c.execute('INSERT INTO accounting_card_rates(start,rate,debit) VALUES(?,?,?)', FIRST_RATE)


def rates(c):
    return [dict(r) for r in c.execute('SELECT start,rate,debit FROM accounting_card_rates ORDER BY start DESC')]


def change_rate(c, data):
    start = field(data, 'start', 10, True)
    if date.fromisoformat(start).isoformat() != start:
        raise ValueError('Choose a start date.')
    if data.get('remove') is True:
        c.execute('DELETE FROM accounting_card_rates WHERE start=?', (start,))
        return
    rate, debit = data.get('rate'), data.get('debit')
    for value in (rate, rate if debit is None else debit):
        if type(value) is not int or not 0 <= value <= MAX_RATE:
            raise ValueError('Enter a rate from 0 to 10%.')
    c.execute("""INSERT INTO accounting_card_rates(start,rate,debit) VALUES(?,?,?)
        ON CONFLICT(start) DO UPDATE SET rate=excluded.rate,debit=excluded.debit""", (start, rate, debit))


def paid_out(c):
    """Payments covered by an active payout. Deleting the payout brings the estimate back."""
    return {r[0] for r in c.execute("""SELECT p.payment_id FROM accounting_payout_payments p
        JOIN accounting_entries e ON e.id=p.entry_id WHERE e.voided IS NULL""")}


def rate_on(day, table, method='Card'):
    """No fee without a card or before the first rate. A blank debit rate follows the credit rate."""
    current = next((r for r in table if r['start'] <= day), None)
    if current is None or method not in CARD_METHODS:
        return None
    return current['debit'] if method == 'Debit card' and current['debit'] is not None else current['rate']


def fee_at(amount, rate):
    return won(Decimal(amount) * rate / 10000)


def before_fee(deposit, rate):
    """Return the card sale whose amount less its fee is exactly this deposit."""
    amount = won(Decimal(deposit) * 10000 / (10000 - rate))
    while amount - fee_at(amount, rate) < deposit:
        amount += 1
    while amount - fee_at(amount, rate) > deposit:
        amount -= 1
    return amount


def mark_payments(payments, table, settled):
    """Give each card payment its estimate, or note that its payout is recorded."""
    for payment in payments:
        payment['paid_out'] = 'purchase:' + payment['order'] in settled
        rate = rate_on(payment['day'], table, payment['method'])
        payment['fee_estimate'] = (fee_at(payment['amount'], rate)
                                   if rate is not None and not payment['paid_out'] else 0)


def mark_entries(entries, table):
    """Manual income by card costs the same fee as a pass bought by card; a refund returns it."""
    for entry in entries:
        rate = rate_on(entry['day'], table, entry['method'])
        fee = fee_at(entry['amount'], rate) if rate is not None else 0
        # An uploaded deposit is what the bank received, so a later rate change must not move it.
        if entry['deposit'] is not None and entry['method'] in CARD_METHODS:
            fee = entry['amount'] - entry['deposit']
        entry['fee_estimate'] = {'sale': fee, 'refund': -fee}.get(entry['kind'], 0)


def monthly_estimates(payments, entries, linked):
    """A fee typed without a matching payment replaces the same amount of estimate."""
    months = {}
    for payment in payments:
        month = payment['day'][:7]
        months[month] = months.get(month, 0) + payment['fee_estimate']
    for entry in entries:
        if entry['voided'] is None:
            month = entry['day'][:7]
            months[month] = months.get(month, 0) + entry['fee_estimate']
    for entry in entries:
        month = entry['day'][:7]
        if (entry['kind'] == 'settlement' and entry['voided'] is None and entry['fees'] > 0
                and entry['id'] not in linked and months.get(month, 0) > 0):
            months[month] = max(0, months[month] - entry['fees'])
    return {month: amount for month, amount in months.items() if amount}


def linked_entries(c):
    return {r[0] for r in c.execute('SELECT DISTINCT entry_id FROM accounting_payout_payments')}


def is_fee_refund(text):
    return '수수료' in text and '환급' in text


def find_payout(amount, day, payments, table, *, fees=0):
    """Return (payment ids, fee) for the payments one card deposit most likely covers.

    Card companies pay one payment or a few neighbouring ones together, less a fee.
    """
    if not amount or not day:
        return [], 0
    first = (date.fromisoformat(day) - timedelta(days=PAYOUT_DAYS)).isoformat()
    open_payments = sorted((p for p in payments if p['kind'] == 'purchase' and p['method'] in CARD_METHODS
                            and not p['paid_out'] and first <= p['day'] <= day), key=lambda p: (p['day'], p['id']))
    best = None
    for begin in range(len(open_payments)):
        gross, expected, limit = 0, 0, date.fromisoformat(open_payments[begin]['day']) + timedelta(days=GROUP_DAYS)
        for end in range(begin, len(open_payments)):
            if date.fromisoformat(open_payments[end]['day']) > limit:
                break
            gross += open_payments[end]['amount']
            expected += fee_at(open_payments[end]['amount'],
                               rate_on(open_payments[end]['day'], table, open_payments[end]['method']) or 0)
            fee = gross - amount
            if fee < 0 or fee > gross * MAX_FEE or (fees and fee != fees):
                continue
            score = (abs(fee - expected), end - begin, begin)
            if best is None or score < best[0]:
                best = (score, [p['id'] for p in open_payments[begin:end + 1]], fee)
    return (best[1], best[2]) if best else ([], 0)


def settle(entry, payments, table):
    """Fill the real fee of a payout in place and return the payments it covers."""
    if entry['kind'] != 'settlement':
        return []
    if is_fee_refund(entry['description']) and not entry['fees']:
        # Money back from the card company lowers this month's fees; it is not income.
        entry['fees'] = -entry['amount']
        return []
    covered, fee = find_payout(entry['amount'], entry['day'], payments, table, fees=entry['fees'])
    if covered:
        entry['fees'] = fee
    return covered


def link(c, entry_id, covered):
    c.executemany('INSERT INTO accounting_payout_payments VALUES(?,?)', ((p, entry_id) for p in covered))
