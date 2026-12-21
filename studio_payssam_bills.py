"""Read a single tagged manager invoice. Never expose card or approval details."""
from datetime import datetime, timedelta, timezone
import hashlib
import re

import studio_payssam_browser as browser
from scripts.payssam_browser_login import DASHBOARD, ORIGIN, _at
from studio_payssam_browser import DeliveryBlocked, DeliveryRetryable

_BILLS = ORIGIN + '/bills'
_KST = timezone(timedelta(hours=9))
_MISMATCH = '청구서 품목·이름·연락처 또는 금액이 일치하지 않습니다.'
_PAYMENT_ERROR = '결제선생에서 단일 카드 결제의 수납 내역과 승인 정보를 확인해 주세요.'
_CARD_METHODS = {'신용/체크카드', '카드', '신용카드', '체크카드', '카드결제', '간편결제'}


def _exact(value):
    return re.compile(r'^\s*' + re.escape(value) + r'\s*$')


def _open_history(page, name, phone, item, amount):
    if (not _at(page.url, DASHBOARD) or not re.search(r' \[BES-[A-F0-9]{12}\]\Z', item)
            or not re.fullmatch(r'010[0-9]{8}', phone) or not name or type(amount) is not int or amount <= 1):
        raise DeliveryBlocked('자동 확인할 수 있는 주문 식별 정보가 없습니다.')
    page.get_by_text('발송 수납내역', exact=True).click()
    page.wait_for_url(lambda url: _at(url, _BILLS))


def _bill_row(page, item):
    # A reordered bundle can have the same buyer, phone and price. Match the
    # full item and require a unique tag even if a second row has a different title.
    tag = item.rsplit(' ', 1)[-1]
    row = page.locator('table#table_billing tbody tr:visible').filter(has_text=tag)
    row.wait_for(state='visible')
    target = row.locator('td p:visible').filter(has_text=_exact(item))
    if not _at(page.url, _BILLS) or target.count() != 1:
        raise DeliveryBlocked('주문과 일치하는 청구서 한 건을 확인할 수 없습니다.')
    return row, target


def _status(row):
    return row.locator(':scope > td:nth-child(2)').inner_text().strip()


def _amount_matches(value, amount):
    return value.strip().replace(' ', '') in (f'{amount}원', f'{amount:,}원')


def _phone_matches(value, phone):
    return value.strip().replace('-', '') in (phone, '010****' + phone[-4:])


def _details(page, row, status, name, phone, item, amount):
    drawer = page.locator('.sheet_wrapper.info:visible')
    summary = drawer.locator('.summary_wrap')
    if (not _at(page.url, _BILLS) or _status(row) != status
            or summary.inner_text().split()[:1] != [status]
            or (status == '미납' and not summary.locator('.state_info.not_pay_box').is_visible())):
        raise DeliveryBlocked('청구서 상태가 변경되었습니다. 결제선생에서 확인해 주세요.')
    if status == '미납':
        # Do not treat a partial payment as unpaid, even during a void grant.
        collected = row.locator('span.sub_amount_text:visible')
        if (drawer.locator('.split_payment_content:visible').count()
                or collected.count() and not _amount_matches(collected.inner_text(), 0)):
            raise DeliveryBlocked(_PAYMENT_ERROR)

    def field(label):
        header = page.locator('th').filter(has_text=_exact(label))
        return drawer.locator('tr:visible').filter(has=header).locator('td:visible').inner_text().strip()

    if (field('청구 사유') != item or field('이름') != name
            or not _phone_matches(field('휴대전화번호'), phone)
            or not _amount_matches(field('청구 금액'), amount)):
        raise DeliveryBlocked(_MISMATCH)
    return drawer


def _open_details(page, row, target, status, name, phone, item, amount):
    target.click()
    # The sheet title renders before its data arrives.
    sheet = page.locator('.sheet_wrapper.info:visible')
    sheet.locator('h2').filter(has_text=_exact('청구서 상세')).wait_for()
    sheet.locator('.summary_wrap').filter(has_text=status).wait_for()
    sheet.locator('tr td').filter(has_text=_exact(item)).wait_for()
    return _details(page, row, status, name, phone, item, amount)


def _card_proof(drawer, amount):
    part = drawer.locator('.split_payment_content')
    part.first.wait_for(state='visible')
    if (drawer.locator('.state_info.success_box > p:visible').inner_text().strip() != '수납'
            or drawer.locator('.summary_pay > p:visible').inner_text().strip() != '청구서 결제'
            or not _amount_matches(drawer.locator('.summary_total_price:visible').inner_text(), amount)
            or part.count() != 1 or drawer.locator('strong.split_payment_amount').count() != 1
            or not _amount_matches(part.locator('.split_payment_item_header strong.split_payment_amount:visible')
                                   .inner_text(), amount)):
        raise DeliveryBlocked(_PAYMENT_ERROR)

    def field(label):
        key = part.page.locator('.split_payment_detail_label:visible').filter(has_text=_exact(label))
        target = drawer.locator('.split_payment_detail_rows .split_payment_detail_row:visible').filter(has=key)
        value = target.locator('.split_payment_detail_value:visible')
        if value.count() != 1:
            raise DeliveryBlocked(_PAYMENT_ERROR)
        return value

    # Manual cash collection can also display 수납. Require card-specific fields
    # even for wallet payments. Never copy card numbers into the worker result.
    if (field('결제수단').inner_text().strip() not in _CARD_METHODS
            or field('카드번호').filter(has_text=re.compile(r'^[0-9]{4,8}\*{4,15}[0-9]{0,4}$')).count() != 1
            or field('카드사명').filter(has_text=re.compile(r'[가-힣A-Za-z]')).count() != 1):
        raise DeliveryBlocked(_PAYMENT_ERROR)
    stamp = field('결제일시').inner_text().strip()
    approval = field('승인번호').inner_text().strip()
    if (not re.fullmatch(r'[0-9]{8}', approval) or approval == '00000000'
            or not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2} [0-9]{2}:[0-9]{2}:[0-9]{2}', stamp)):
        raise DeliveryBlocked(_PAYMENT_ERROR)
    try:
        paid_at = int(datetime.fromisoformat(stamp).replace(tzinfo=_KST).timestamp())
    except (ValueError, OverflowError):
        raise DeliveryBlocked(_PAYMENT_ERROR) from None
    # Independent of the order tag so a reused approval can never credit two orders.
    proof = hashlib.sha256(f'{approval}:{paid_at}'.encode('ascii')).hexdigest()
    return {'paid_at': paid_at, 'proof': proof}


def _check_row(row, status, name, phone, item, amount):
    buyer = row.locator(':scope > td:nth-child(6)')
    amounts = row.locator(':scope > td:nth-child(7)')
    if (status not in ('수납', '미납') or _status(row) != status
            or buyer.locator(':scope > div:visible').inner_text().strip() != name
            or not _phone_matches(buyer.locator(':scope > span:visible').inner_text(), phone)
            or row.locator(':scope > td:nth-child(8) > p:visible').filter(has_text=_exact(item)).count() != 1
            or not _amount_matches(amounts.locator('p:visible').inner_text(), amount)
            or not _amount_matches(amounts.locator('span.sub_amount_text:visible').inner_text(),
                                   amount if status == '수납' else 0)):
        raise DeliveryBlocked(_PAYMENT_ERROR)


def _read_payment(page, name, phone, item, amount):
    row, target = _bill_row(page, item)
    status = _status(row)
    _check_row(row, status, name, phone, item, amount)
    drawer = _open_details(page, row, target, status, name, phone, item, amount)
    if status == '미납':
        return None
    proof = _card_proof(drawer, amount)
    _check_row(row, status, name, phone, item, amount)
    _details(page, row, status, name, phone, item, amount)
    return proof


def check_payment(name, phone, item, amount):
    """Only read the manager UI. A paid invoice must independently match twice."""
    try:
        with browser.manager_page() as page:
            _open_history(page, name, phone, item, amount)
            evidence = _read_payment(page, name, phone, item, amount)
            if evidence is not None:
                page.reload(wait_until='domcontentloaded')
                if _read_payment(page, name, phone, item, amount) != evidence:
                    raise DeliveryBlocked('다시 확인한 수납 내역이 일치하지 않습니다.')
            return evidence
    except (DeliveryBlocked, DeliveryRetryable):
        raise
    except Exception as exc:
        browser._blocked_or_disconnected(exc, _PAYMENT_ERROR)
