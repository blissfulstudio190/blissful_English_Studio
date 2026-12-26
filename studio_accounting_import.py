"""Read the accounting Excel template and add its rows to the existing manual ledger.

Reading never writes. Saving validates every row with the ledger's own rules in one
transaction, and one upload can be taken back as a whole.
"""
import base64
import binascii
import re
from collections import Counter
from datetime import date, timedelta
from io import BytesIO
from posixpath import normpath
import secrets
from xml.etree import ElementTree
from zipfile import BadZipFile, ZipFile

import studio_accounting as accounting
import studio_accounting_fees as card_fees
from studio_upload_limits import UPLOAD_MAX_BYTES, UPLOAD_MAX_ENCODED

M = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
LINK = '{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id'
MAX_XML_BYTES = 8 * 1024 * 1024
MAX_ROWS = 1000
IMPORT_ID = re.compile(r'[0-9a-f]{32}')
HEADINGS = {'date': 'day', '날짜': 'day', 'withdrawal': 'withdrawal', '출금': 'withdrawal',
            'deposit': 'deposit', '입금': 'deposit', 'details': 'details', '내용': 'details',
            '결제수단': 'method', 'payment method': 'method', 'note': 'note', '메모': 'note'}
REQUIRED = {'day', 'withdrawal', 'deposit', 'details'}
METHOD_NAMES = {'카드': 'Card', '계좌이체': 'Bank transfer', '현금': 'Cash', '기타': 'Other',
                **{method: method for method in accounting.METHODS}}
REFUND_WORDS = ('환불', 'refund')
# A provider payout is money already counted as sales, not new income.
SETTLEMENT_WORDS = ('정산', '카드사', 'settlement', 'payout', '비씨카드', 'bc카드', '현대카드', '삼성카드', '신한카드',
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


def xml_part(archive, name):
    if archive.getinfo(name).file_size > MAX_XML_BYTES:
        raise ValueError('This Excel file is too large.')
    with archive.open(name) as part:
        xml = part.read(MAX_XML_BYTES + 1)
    if len(xml) > MAX_XML_BYTES or re.search(br'<!DOCTYPE|<!ENTITY', xml, re.IGNORECASE):
        raise ValueError('This Excel file cannot be read.')
    return ElementTree.fromstring(xml)


def cell_text(node):
    return ''.join(t.text or '' for t in node.iter(M+'t'))


def sheet_rows(archive):
    """Yield (Excel row number, {column letters: text or number}) from the first sheet."""
    book = xml_part(archive, 'xl/workbook.xml')
    sheet = book.find(f'{M}sheets/{M}sheet')
    if sheet is None:
        raise ValueError('This Excel file has no sheet.')
    target = next(r.get('Target') for r in xml_part(archive, 'xl/_rels/workbook.xml.rels')
                  if r.get('Id') == sheet.get(LINK))
    path = target.lstrip('/') if target.startswith('/') else normpath('xl/' + target)
    shared = ([cell_text(s) for s in xml_part(archive, 'xl/sharedStrings.xml').findall(M+'si')]
              if 'xl/sharedStrings.xml' in archive.namelist() else [])
    for number, row in enumerate(xml_part(archive, path).iter(M+'row'), 1):
        values = {}
        for cell in row.findall(M+'c'):
            value, kind = cell.findtext(M+'v'), cell.get('t', 'n')
            if kind == 'inlineStr':
                value = cell_text(cell)
            elif value and kind == 's':
                value = shared[int(value)]
            elif value and kind == 'n':
                value = float(value)
            if value not in (None, ''):
                values[re.sub(r'\d', '', cell.get('r', ''))] = value.strip() if isinstance(value, str) else value
        yield int(row.get('r', number)), values


def read_day(value):
    try:
        if isinstance(value, float):
            return (date(1899, 12, 30) + timedelta(days=int(value))).isoformat()
        parts = re.fullmatch(r'(\d{4})\s*[-./]\s*(\d{1,2})\s*[-./]\s*(\d{1,2})\.?', value or '')
        return date(*map(int, parts.groups())).isoformat() if parts else ''
    except (ValueError, OverflowError):
        return ''


def read_won(value):
    """Return whole won, or None for anything that should be checked by the teacher."""
    if isinstance(value, str):
        digits = re.sub(r'[,\s₩원]', '', value)
        value = float(digits) if re.fullmatch(r'\d{1,10}', digits) else None
    return int(value) if value is not None and value == int(value) and 0 <= value <= 1000000000 else None


def read_text(value, limit):
    if isinstance(value, float):
        value = str(int(value)) if value.is_integer() else str(value)
    return (value or '')[:limit]


def entry_kind(withdrawal, deposit, text):
    """Money out is an expense and money in is income unless the wording says otherwise."""
    if bool(withdrawal) == bool(deposit):
        return ''
    text = text.lower()
    if withdrawal:
        return 'refund' if any(word in text for word in REFUND_WORDS) else 'expense'
    payout = card_fees.is_fee_refund(text) or any(word in text for word in SETTLEMENT_WORDS)
    return 'settlement' if payout else 'sale'


def read_row(number, cells):
    details, note = read_text(cells.get('details'), 200), read_text(cells.get('note'), 200)
    description = ' · '.join(filter(None, (details, note)))[:200]
    day = read_day(cells.get('day'))
    sides = [cells.get(key) for key in ('withdrawal', 'deposit')]
    # An unreadable amount still shows which way the money went.
    filled = [side not in (None, '', 0) for side in sides]
    kind = entry_kind(*filled, description)
    return dict(row=number, kind=kind, day=day, merchant=details, description=description,
                amount=read_won(sides[filled.index(True)]) if kind else None,
                method=METHOD_NAMES.get(cells.get('method'), 'Other'), category='', student_id='',
                # The ledger needs a reference to recognize the same payout again.
                reference=f'{day} {details}'[:160] if kind == 'settlement' and day else '',
                fees=0, suggested=False, recorded='', possible='')


def read_template(data):
    encoded = data.get('file')
    if not isinstance(encoded, str) or not encoded or len(encoded) > UPLOAD_MAX_ENCODED:
        raise ValueError('Choose an Excel file up to 3 MB.')
    try:
        raw = base64.b64decode(encoded, validate=True)
        if len(raw) > UPLOAD_MAX_BYTES:
            raise ValueError('Choose an Excel file up to 3 MB.')
        with ZipFile(BytesIO(raw)) as archive:
            rows = [r for r in sheet_rows(archive) if r[1]]
    except (binascii.Error, BadZipFile, KeyError, IndexError, StopIteration, ElementTree.ParseError):
        raise ValueError('Upload the .xlsx template. Files with a password cannot be read.') from None
    columns = {letters: HEADINGS[v.lower()] for letters, v in (rows[0][1] if rows else {}).items()
               if str(v).lower() in HEADINGS}
    if not REQUIRED <= set(columns.values()):
        raise ValueError('The column titles do not match the template.')
    entries = []
    for number, values in rows[1:]:
        cells = {columns[k]: v for k, v in values.items() if k in columns}
        if cells:
            entries.append(read_row(number, cells))
    if not entries:
        raise ValueError('This file has no entries yet.')
    if len(entries) > MAX_ROWS:
        raise ValueError('Upload up to 1,000 entries at a time.')
    return entries


def plain(text):
    return re.sub(r'[\W_]+', '', text).lower()


def suggest_categories(c, rows):
    """Prefer what the teacher last chose for the same merchant, then plain merchant words."""
    learned = {}
    for old in c.execute("""SELECT description,category FROM accounting_entries
            WHERE kind='expense' AND voided IS NULL ORDER BY created"""):
        learned[plain(old['description'].split(' · ')[0])] = old['category']
    for row in rows:
        if row['kind'] != 'expense':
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
    report = accounting.snapshot(c, near(min(days), -3), near(max(days), 3), current)
    active = [e for e in report['entries'] if e['voided'] is None]
    same = Counter((e['kind'], e['day'], e['amount'], plain(e['description'])) for e in active)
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
        elif row['day'] and row['amount'] and row['kind'] in ('sale', 'refund'):
            match_payment(row, payments, near)


def fill_fees(c, rows, current):
    """Show the real fee of each card payout before anything is saved."""
    payouts = [r for r in rows if r['kind'] == 'settlement' and r['day'] and r['amount'] and not r['recorded']]
    if not payouts:
        return
    first = date.fromisoformat(min(r['day'] for r in payouts)) - timedelta(days=card_fees.PAYOUT_DAYS)
    payments = accounting.snapshot(c, first.isoformat(), max(r['day'] for r in payouts), current)['payments']
    table = card_fees.rates(c)
    for row in payouts:
        covered = card_fees.settle(row, payments, table)
        for payment in payments:
            payment['paid_out'] = payment['paid_out'] or payment['id'] in covered


def match_payment(row, payments, near):
    kind = 'purchase' if row['kind'] == 'sale' else 'refund'
    nearby = [p for p in payments if not p['used'] and p['kind'] == kind and abs(p['amount']) == row['amount']
              and near(row['day'], -3) <= p['day'] <= near(row['day'], 3)]
    text = plain(row['description'])
    named = next((p for p in nearby if plain(p['name']) and plain(p['name']) in text), None)
    if named:
        named['used'] = True
        row['recorded'] = f"Pass payment · {named['day']} · {named['name']}"
    elif nearby:
        row['possible'] = f"Pass payment · {nearby[0]['day']} · {nearby[0]['name']}"


def preview(c, data, current):
    rows = read_template(data)
    suggest_categories(c, rows)
    link_students(c, rows)
    mark_recorded(c, rows, current)
    fill_fees(c, rows, current)
    return dict(rows=rows, categories=accounting.CATEGORIES)


def import_ident(data):
    ident = data.get('import_id')
    if not isinstance(ident, str) or not IMPORT_ID.fullmatch(ident):
        raise ValueError('Invalid upload.')
    return ident


def save(c, data, current):
    """Add every reviewed row or none. Repeating a finished request changes nothing."""
    ident, rows = import_ident(data), data.get('entries')
    if c.execute('SELECT 1 FROM accounting_entries WHERE import_id=?', (ident,)).fetchone():
        return
    if not isinstance(rows, list) or not 0 < len(rows) <= MAX_ROWS or not all(isinstance(r, dict) for r in rows):
        raise ValueError('Choose at least one entry to save.')
    keys = ('kind', 'day', 'description', 'category', 'amount', 'method', 'reference', 'student_id')
    for row in rows:
        try:
            entry = accounting.entry({k: row[k] for k in keys if k in row}, current.date())
            if entry['student_id'] and not c.execute(
                    'SELECT 1 FROM students WHERE id=?', (entry['student_id'],)).fetchone():
                raise ValueError('Member not found.')
        except (ValueError, TypeError) as exc:
            raise ValueError(f"Row {row.get('row', '?')}: {exc}") from None
        key = 'acct_' + secrets.token_hex(16)
        accounting.record_entry(c, key, entry, current)
        c.execute('UPDATE accounting_entries SET import_id=? WHERE id=?', (ident, key))


def undo(c, data, current):
    return c.execute("""UPDATE accounting_entries SET voided=?,void_reason='deleted'
        WHERE import_id=? AND voided IS NULL""", (current.timestamp(), import_ident(data))).rowcount
