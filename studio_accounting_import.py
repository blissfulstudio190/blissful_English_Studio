"""Read the accounting Excel template and add its rows to the existing manual ledger.

Reading never writes. Saving validates every row with the ledger's own rules in one
transaction, and one upload can be taken back as a whole.
"""
import re
from collections import Counter
from datetime import date, timedelta
import secrets

import studio_accounting as accounting
import studio_accounting_fees as card_fees
from studio_accounting_xlsx import open_rows, read_day, read_text, read_won

MAX_ROWS = 1000
IMPORT_ID = re.compile(r'[0-9a-f]{32}')
HEADINGS = {'date': 'day', 'bank date': 'stamp', '날짜': 'day', 'withdrawal': 'withdrawal', '출금': 'withdrawal',
            'deposit': 'deposit', '입금': 'deposit', 'details': 'details', '내용': 'details',
            '결제수단': 'method', 'payment method': 'method', 'note': 'note', '메모': 'note'}
TOTAL_ROWS = {'subtotal', 'total', '소계', '합계'}
REQUIRED = {'day', 'withdrawal', 'deposit', 'details'}
METHOD_NAMES = {'카드': 'Card', '신용카드': 'Card', 'credit card': 'Card', '체크카드': 'Debit card',
                '직불카드': 'Debit card', 'check card': 'Debit card', 'cheque card': 'Debit card', '계좌이체': 'Bank transfer', '현금': 'Cash', '기타': 'Other',
                **{method.lower(): method for method in accounting.METHODS}}
REFUND_WORDS = ('환불', 'refund')
# These deposits may pay out card sales the studio already counted. The rest are plain income.
SETTLEMENT_WORDS = ('정산', 'settlement', 'payout', '카드사', '비씨카드', 'bc카드', '현대카드', '삼성카드', '신한카드',
                    '국민카드', 'kb카드', '롯데카드', '하나카드', '우리카드', '농협카드', 'nh카드')
# Only plain merchant words. An unknown merchant is left for the teacher to choose.
CATEGORY_WORDS = (
    ('OpenAI', ('openai', 'chatgpt')), ('Azure Speech', ('azure',)),
    ('Hosting / software', ('render', 'github', 'google workspace', '도메인', '호스팅', 'adobe', 'canva', 'zoom')),
    ('Rent', ('월세', '임대료')), ('Utilities', ('한국전력', '한전', '전기요금', '도시가스', '수도요금', '인터넷요금')),
    ('Marketing', ('광고', '홍보')), ('Teaching materials', ('교보문고', '알라딘', '예스24', 'yes24', '영풍문고', '교재')),
    ('Office supplies', ('다이소', '문구', '오피스디포')), ('Bank fees', ('이체수수료', '송금수수료')),
    ('Payment fees', ('결제수수료', '카드수수료')), ('Professional fees', ('세무', '회계사')),
    ('Travel', ('택시', '코레일', '주차')),
)


def entry_kind(withdrawal, deposit, text, card=False):
    """Money out is an expense and money in is income unless the wording says otherwise."""
    if bool(withdrawal) == bool(deposit):
        return ''
    text = text.lower()
    if withdrawal:
        return 'refund' if any(word in text for word in REFUND_WORDS) else 'expense'
    payout = card or card_fees.is_fee_refund(text) or any(word in text for word in SETTLEMENT_WORDS)
    return 'settlement' if payout else 'sale'


def card_method(text, method):
    """The owner's rule: 체크 is a debit card; 카드 or 가맹점, as in 현대카드, is a credit card."""
    if '체크' in text:
        return 'Debit card'
    if any(word in text for word in ('카드', '가맹점')):
        return 'Card'
    return method


def read_row(number, cells):
    details, note = read_text(cells.get('details'), 200), read_text(cells.get('note'), 200)
    description = ' · '.join(filter(None, (details, note)))[:200]
    # The Date column only shows the pasted bank date without its time.
    day = read_day(cells.get('day')) or read_day(cells.get('stamp'))
    sides = [cells.get(key) for key in ('withdrawal', 'deposit')]
    # An unreadable amount still shows which way the money went.
    filled = [side not in (None, '', 0) for side in sides]
    typed = read_text(cells.get('method'), 40)
    method = METHOD_NAMES.get(typed.lower(), 'Other')
    # A chosen method stands. Blank, 기타 or a bare 카드 leaves it to the words in the file.
    if method == 'Other' or typed == '카드':
        method = card_method(f'{typed} {description}', method)
    # The note is the category, unless the bank only repeated the details there.
    category = note[:60].strip() if plain(note) != plain(details) else ''
    kind = entry_kind(*filled, description, method in card_fees.CARD_METHODS)
    return dict(row=number, kind=kind, day=day, merchant=details, description=description,
                amount=read_won(sides[filled.index(True)]) if kind else None,
                method=method, category=category if kind == 'expense' else '', student_id='',
                # The ledger needs a reference to recognize the same payout again.
                reference=f'{day} {details}'[:160] if kind == 'settlement' and day else '',
                fees=0, covers='', suggested=False, recorded='', possible='')


def read_template(data):
    rows = open_rows(data.get('file'))
    columns = {letters: HEADINGS[v.lower()] for letters, v in (rows[0][1] if rows else {}).items()
               if str(v).lower() in HEADINGS}
    if not REQUIRED <= set(columns.values()):
        raise ValueError('The column titles do not match the template.')
    entries = []
    for number, values in rows[1:]:
        cells = {columns[k]: v for k, v in values.items() if k in columns}
        if cells and str(cells.get('day', '')).lower() not in TOTAL_ROWS:
            entries.append(read_row(number, cells))
    if not entries:
        raise ValueError('This file has no entries yet.')
    if len(entries) > MAX_ROWS:
        raise ValueError('Upload up to 1,000 entries at a time.')
    return entries


def plain(text):
    return re.sub(r'[\W_]+', '', text).lower()


def suggest_categories(c, rows):
    """Without a note, prefer what the teacher last chose for the same merchant, then plain merchant words.

    A blank category is saved as Other, so Other is not a choice to repeat.
    """
    learned = {}
    for old in c.execute("""SELECT description,category FROM accounting_entries
            WHERE kind='expense' AND category<>'Other' AND voided IS NULL ORDER BY created"""):
        learned[plain(old['description'].split(' · ')[0])] = old['category']
    for row in rows:
        if row['kind'] != 'expense' or row['category']:
            continue
        name = plain(row['merchant'])
        row['category'] = learned.get(name) or next(
            (category for category, words in CATEGORY_WORDS if any(plain(w) in name for w in words)), '')
        row['suggested'] = bool(row['category'])


def link_students(c, rows):
    """Link a receipt or refund only when exactly one member's name is in its details."""
    owners = [(plain(s['name']), s['id']) for s in c.execute('SELECT id,name FROM students')]
    for row in rows:
        if row['kind'] in ('sale', 'refund'):
            text = plain(row['description'])
            found = [ident for name, ident in owners if len(name) > 1 and name in text]
            row['student_id'] = found[0] if len(found) == 1 else ''


def mark_recorded(c, rows, current):
    """Point out rows the ledger already has, so one receipt is never counted twice."""
    days = [r['day'] for r in rows if r['day']]
    if not days:
        return
    near = lambda day, gap: (date.fromisoformat(day) + timedelta(days=gap)).isoformat()
    report = accounting.snapshot(c, near(min(days), -card_fees.PAYOUT_DAYS), near(max(days), 3), current)
    active = [e for e in report['entries'] if e['voided'] is None]
    same = Counter((e['kind'], e['day'], e['amount'] if e['deposit'] is None else e['deposit'], plain(e['description'])) for e in active)
    references = {r[0] for r in c.execute(
        "SELECT reference FROM accounting_entries WHERE kind='settlement' AND voided IS NULL")}
    payments = [dict(p, used=False) for p in report['payments']]
    for row in rows:
        key = (row['kind'], row['day'], row['amount'], plain(row['description']))
        if same[key]:
            same[key] -= 1
            row['recorded'] = 'Same entry in Accounting'
        elif row['kind'] == 'settlement' and row['reference'] in references:
            row['recorded'] = 'Same reference in Accounting'
        elif row['kind'] == 'settlement' and same[('sale', *key[1:])]:
            same[('sale', *key[1:])] -= 1
            row['recorded'] = 'Same entry in Accounting'
    settle_payouts(rows, payments, card_fees.rates(c), near)
    for row in rows:
        if row['recorded'] or row['possible']:
            continue
        if row['day'] and row['amount'] and row['kind'] in ('sale', 'refund'):
            match_payment(row, payments, near)


def settle_payouts(rows, payments, table, near):
    """Keep a deposit apart only when it pays out card sales already counted; otherwise it is income."""
    for row in rows:
        if row['kind'] != 'settlement' or row['recorded']:
            continue
        if card_fees.is_fee_refund(row['description']):
            row['fees'] = -(row['amount'] or 0)
            continue
        covered, fee = card_fees.find_payout(row['amount'], row['day'], payments, table)
        # A deposit of the full price is the sale itself, not a payout less its fee.
        if fee:
            row['fees'] = fee
            for payment in payments:
                if payment['id'] in covered:
                    payment['paid_out'] = payment['used'] = True
                    row['covers'] = row['covers'] or f"Pass payment · {payment['day']} · {payment['name']}"
            continue
        row['kind'], row['reference'] = 'sale', ''
        waiting = next((p for p in payments if row['day'] and row['amount'] and p['kind'] == 'purchase'
                        and p['method'] in card_fees.CARD_METHODS and not p['paid_out'] and row['amount'] != p['amount']
                        and near(row['day'], -card_fees.PAYOUT_DAYS) <= p['day'] <= row['day']), None)
        if waiting:
            row['possible'] = f"Pass payment · {waiting['day']} · {waiting['name']}"


def combined_payment(row, payments, near):
    """One deposit for passes of several lengths, recorded as orders <id>, <id>_2 and <id>_3."""
    groups = {}
    for p in payments:
        if (row['kind'] == 'sale' and p['kind'] == 'purchase' and not p['used']
                and near(row['day'], -3) <= p['day'] <= near(row['day'], 3)):
            groups.setdefault(re.sub(r'_[23]$', '', p['id']), []).append(p)
    return next((g for g in groups.values() if len(g) > 1 and sum(p['amount'] for p in g) == row['amount']), None)


def match_payment(row, payments, near):
    kind = 'purchase' if row['kind'] == 'sale' else 'refund'
    nearby = [p for p in payments if not p['used'] and p['kind'] == kind and abs(p['amount']) == row['amount']
              and near(row['day'], -3) <= p['day'] <= near(row['day'], 3)]
    text = plain(row['description'])
    named = next((p for p in nearby if plain(p['name']) and plain(p['name']) in text), None)
    if named:
        named['used'] = True
        row['recorded'] = f"Pass payment · {named['day']} · {named['name']}"
    elif group := combined_payment(row, payments, near):
        for payment in group:
            payment['used'] = True
        row['recorded'] = f"Pass payment · {group[0]['day']} · {group[0]['name']}"
    elif nearby:
        row['possible'] = f"Pass payment · {nearby[0]['day']} · {nearby[0]['name']}"


def preview(c, data, current):
    rows = read_template(data)
    suggest_categories(c, rows)
    mark_recorded(c, rows, current)
    link_students(c, rows)
    return dict(rows=rows, categories=accounting.CATEGORIES, card_rates=card_fees.rates(c))


def import_ident(data):
    ident = data.get('import_id')
    if not isinstance(ident, str) or not IMPORT_ID.fullmatch(ident):
        raise ValueError('Invalid upload.')
    return ident


def included_vat(total):
    """The owner's file lists VAT-inclusive amounts. Split them as the lesson receipts do."""
    return total - (total * 20 + 11) // 22


def save(c, data, current):
    """Add every reviewed row or none. Repeating a finished request changes nothing."""
    ident, rows = import_ident(data), data.get('entries')
    if c.execute('SELECT 1 FROM accounting_entries WHERE import_id=?', (ident,)).fetchone():
        return
    if not isinstance(rows, list) or not 0 < len(rows) <= MAX_ROWS or not all(isinstance(r, dict) for r in rows):
        raise ValueError('Choose at least one entry to save.')
    table = card_fees.rates(c)
    keys = ('kind', 'day', 'description', 'category', 'amount', 'method', 'reference', 'student_id')
    for row in rows:
        try:
            entry = accounting.entry({k: row[k] for k in keys if k in row}, current.date())
            deposit, rate = None, card_fees.rate_on(entry['day'], table, entry['method'])
            if entry['kind'] in ('sale', 'refund') and rate:
                # The file lists what the bank received after the card company took its fee.
                deposit = entry['amount']
                entry['amount'] = card_fees.before_fee(deposit, rate)
            if entry['kind'] != 'settlement':
                entry['vat'] = included_vat(entry['amount'])
            if entry['student_id'] and not c.execute(
                    'SELECT 1 FROM students WHERE id=?', (entry['student_id'],)).fetchone():
                raise ValueError('Member not found.')
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Row {row.get('row', '?')}: {exc}") from None
        key = 'acct_' + secrets.token_hex(16)
        accounting.record_entry(c, key, entry, current)
        c.execute('UPDATE accounting_entries SET import_id=?,deposit=? WHERE id=?', (ident, deposit, key))


def undo(c, data, current):
    from studio_accounting_gl_store import assert_open
    for row in c.execute("SELECT day FROM accounting_entries WHERE import_id=? AND voided IS NULL",(import_ident(data),)):
        assert_open(c,row[0])
    return c.execute("""UPDATE accounting_entries SET voided=?,void_reason='deleted'
        WHERE import_id=? AND voided IS NULL""", (current.timestamp(), import_ident(data))).rowcount
