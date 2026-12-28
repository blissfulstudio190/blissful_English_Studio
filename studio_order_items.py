"""One payment for passes of several lengths.

Until it is paid, a combined purchase is one pass_orders row that carries the
total, so invoices, deposits and cancellation see a single order. Settlement
splits it into one ordinary order per length, each with its own amount. Every
later rule (validity, booking, refund, receipt) then works on a normal pass.
The caller holds the transaction. SQL below uses pass_orders AS p.
"""
from studio_pass_catalog import SINGLE_PRICES, is_listed_price

# The items of an order that has not been split, or NULL for an ordinary order.
ITEMS = """(SELECT CASE WHEN SUM(amount)=p.amount AND COUNT(*)>1
        THEN group_concat(duration||'x'||quantity||'='||amount) END FROM (
    SELECT duration,quantity,amount FROM pass_order_items WHERE order_id=p.id ORDER BY position))"""


def install(c):
    c.execute("""CREATE TABLE IF NOT EXISTS pass_order_items(
        order_id TEXT NOT NULL, position INTEGER NOT NULL, duration INTEGER NOT NULL,
        quantity INTEGER NOT NULL, amount INTEGER NOT NULL, PRIMARY KEY(order_id,position))""")


def parse(text):
    """Read the ITEMS projection."""
    result = []
    for part in (text or '').split(','):
        if part:
            size, amount = part.split('=')
            duration, quantity = size.split('x')
            result.append(dict(duration=int(duration), quantity=int(quantity), amount=int(amount)))
    return result


def of(row):
    return parse(row['items']) if 'items' in row.keys() else []


def requested(value):
    """Validate the browser's list. None means that it is not a combined purchase."""
    if value is None:
        return None
    if not isinstance(value, list) or not 2 <= len(value) <= 3:
        raise ValueError('수강권을 선택해 주세요.')
    sizes = []
    for item in value:
        size = (item.get('duration'), item.get('quantity')) if isinstance(item, dict) else ()
        if any(type(number) is not int for number in size) or size not in SINGLE_PRICES:
            raise ValueError('수강권을 선택해 주세요.')
        sizes.append(size)
    if len({duration for duration, _ in sizes}) != len(sizes):
        raise ValueError('수강권을 선택해 주세요.')
    # One 50-minute pass looks like a trial to every rule that reads only the
    # order row, so it never leads. Another length always can.
    sizes.sort(key=lambda size: (size == (50, 1), size[0]))
    return [dict(duration=n, quantity=q, amount=SINGLE_PRICES[n, q]) for n, q in sizes]


def as_text(items):
    return ','.join(f"{i['duration']}x{i['quantity']}={i['amount']}" for i in items) or None


def label(items):
    return ' + '.join(f"{i['duration']}분 × {i['quantity']}회" for i in sorted(items, key=lambda i: i['duration']))


def price_ok(row):
    items = of(row)
    if not items:
        return is_listed_price(row['duration'], row['quantity'], row['amount'])
    return (sum(i['amount'] for i in items) == row['amount']
            and all(is_listed_price(i['duration'], i['quantity'], i['amount']) for i in items))


def remember(c, order_id, items):
    c.executemany('INSERT INTO pass_order_items VALUES(?,?,?,?,?)',
                  ((order_id, n, i['duration'], i['quantity'], i['amount']) for n, i in enumerate(items)))


def stored(c, order_id):
    row = c.execute(f'SELECT {ITEMS} AS items FROM pass_orders p WHERE p.id=?', (order_id,)).fetchone()
    return parse(row['items']) if row else []


def add_paid_parts(c, order_id, items, validity):
    """Create the paid orders for every item after the first. Returns their ids.

    References get a suffix: each stays traceable to the one real payment, and
    the unique bank reference still blocks a second use of the deposit.
    """
    lead = dict(c.execute('SELECT * FROM pass_orders WHERE id=?', (order_id,)).fetchone())
    ids = []
    for position, item in enumerate(items[1:], 2):
        expiry, weeks = validity(item)
        part = dict(lead, id=f'{order_id}_{position}', duration=item['duration'], quantity=item['quantity'],
                    remaining=item['quantity'], amount=item['amount'], expires_at=expiry, validity_weeks=weeks,
                    validity_start_at=None, validity_deadline=None)
        for key, mark in (('paymentKey', '#'), ('bank_reference', '#'), ('display_number', '-')):
            if part.get(key):
                part[key] = f'{part[key]}{mark}{position}'
        c.execute(f"INSERT INTO pass_orders({','.join(part)}) VALUES({','.join('?' * len(part))})", tuple(part.values()))
        c.execute("""INSERT INTO purchase_consents SELECT ?,policy_version,accepted_at
                     FROM purchase_consents WHERE order_id=?""", (part['id'], order_id))
        # One cash receipt per pass. They add up to the deposit, and a refund cancels only its own.
        c.execute("""INSERT INTO bank_cash_receipts(order_id,receipt_type,identifier,self_issued,status,updated)
                     SELECT ?,receipt_type,identifier,self_issued,'queued',updated FROM bank_cash_receipts
                     WHERE order_id=? AND status='waiting_payment'""", (part['id'], order_id))
        ids.append(part['id'])
    return ids
