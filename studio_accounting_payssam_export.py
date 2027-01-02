"""Read the verified PaySsam PC manager 거래내역 Excel export as evidence only.

Approval records are not sales or settlements. Unverified cancellation rows,
non-card channels and ambiguous references must be reviewed, never discarded.
"""
from datetime import datetime
from hashlib import sha256
import re

from studio_accounting_reconcile import MAX_IMPORT, normalize_evidence
from studio_accounting_xlsx import open_rows, read_won

HEAD = ('결제상태', '거래일시', '수납유형', '이름', '휴대전화번호', '품목', '승인번호',
        '금액(원)', '결제수단', '매입사명', '할부개월', '취소일시', '취소번호')
COLUMNS = 'ABCDEFGHIJKLM'
# The actual merchant export was verified for these two card-processor channels.
CARD_CHANNELS = ('간편결제', '일반결제(키인)')
TAG = re.compile(r'(?<![A-Za-z0-9])BES-([a-fA-F0-9]{12})(?![A-Za-z0-9])')


def native_reference(stamp, approval, product):
    if not isinstance(approval, str) or not re.fullmatch(r'[0-9A-Za-z-]{1,64}', approval):
        raise ValueError('Missing or ambiguous approval number. Review the provider record.')
    tags = set(x.upper() for x in TAG.findall(product or '')) if isinstance(product, str) else set()
    if len(tags) > 1:
        raise ValueError('Multiple invoice tags. Review the provider record.')
    # The merchant is implicit (single studio). Never persist the approval code,
    # mobile number, product or payer as a transaction identifier.
    fingerprint = sha256(f'{stamp}\0{approval.upper()}'.encode()).hexdigest()
    reference = 'BES-' + tags.pop() if tags else 'native:approval:' + fingerprint
    return reference, fingerprint


def approval_row(row):
    if row.get('A') != '승인' or row.get('L') or row.get('M'):
        raise ValueError('Cancellation or unverified status: reconcile the original approval and actual refund using reviewed evidence; no rows saved.')
    if (row.get('C') != '청구서' or row.get('I') not in CARD_CHANNELS
            or not isinstance(row.get('J'), str) or '카드' not in row['J']):
        raise ValueError('Unverified payment channel or receipt type. Use reviewed normalized evidence; no rows saved.')
    stamp = row.get('B')
    if not isinstance(stamp, str):
        raise ValueError('Invalid transaction timestamp.')
    try:
        dt = datetime.strptime(stamp, '%Y-%m-%d %H:%M:%S')
    except ValueError:
        raise ValueError('Invalid transaction timestamp.') from None
    if stamp != dt.strftime('%Y-%m-%d %H:%M:%S'):
        raise ValueError('Invalid transaction timestamp.')
    raw_amount = row.get('H')
    if not isinstance(raw_amount, str) or not re.fullmatch(r'(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)', raw_amount):
        raise ValueError('Invalid signed amount. Review the original transaction.')
    amount = read_won(raw_amount)
    if amount is None or amount < 2:
        raise ValueError('Invalid signed amount. Review the original transaction.')
    name = row.get('D', '')
    if not isinstance(name, str) or len(name) > 100:
        raise ValueError('Invalid payer name. Review the original transaction.')
    reference, fingerprint = native_reference(stamp, row.get('G'), row.get('F'))
    return dict(source='payssam', reference=reference, native_approval=fingerprint,
                day=dt.date().isoformat(), kind='purchase', amount=amount, method='Card', buyer=name)


def read_export(encoded):
    rows = open_rows(encoded)
    if (not rows or tuple(rows[0][1].get(col) for col in COLUMNS) != HEAD
            or set(rows[0][1]) != set(COLUMNS)):
        raise ValueError('Choose the original 결제선생 거래내역 Excel export, not the summary report.')
    if not 1 <= len(rows)-1 <= MAX_IMPORT:
        raise ValueError('Export 1–500 transactions at a time.')
    result = []
    for number, row in rows[1:]:
        try:
            if set(row)-set(COLUMNS):
                raise ValueError('Unexpected columns.')
            result.append(approval_row(row))
        except ValueError as exc:
            raise ValueError(f'Excel row {number}: {exc}') from None
    return result


def validate_native_refs(c, rows, current, *, save=False):
    """Never let distinct actual approvals silently collapse to the same invoice tag.

    Check aliases before saving evidence, and write aliases in the same transaction.
    Legacy normalized tag evidence may acquire a native approval alias only on an
    exact evidence match, checked by the caller's regular import validation.
    """
    by_approval, by_evidence = {}, {}
    for raw in rows:
        item = normalize_evidence(raw, current.date())
        approval, evidence = raw['native_approval'], item['id']
        existing = c.execute('SELECT evidence_id FROM accounting_payssam_native_refs WHERE approval_id=?', (approval,)).fetchone()
        reverse = c.execute('SELECT approval_id FROM accounting_payssam_native_refs WHERE evidence_id=?', (evidence,)).fetchone()
        if (by_approval.get(approval, evidence) != evidence or by_evidence.get(evidence, approval) != approval
                or (existing and existing[0] != evidence) or (reverse and reverse[0] != approval)):
            raise ValueError('Conflicting native approval or invoice tag. Review both original transactions before importing.')
        by_approval[approval], by_evidence[evidence] = evidence, approval
    if save:
        c.executemany('INSERT OR IGNORE INTO accounting_payssam_native_refs VALUES (?,?)', by_approval.items())
