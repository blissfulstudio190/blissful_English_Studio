"""Void one tagged, unpaid Payssam invoice. Never use the payment/refund controls."""
import re

import studio_payssam_browser as browser
from scripts.payssam_browser_login import DASHBOARD, ORIGIN, _at
from studio_payssam_browser import DeliveryBlocked

_BILLS = ORIGIN + '/bills'
_REASON = '수강생의 주문 취소 요청'
_UNCERTAIN = '청구서 파기 결과를 확인할 수 없습니다. 결제선생 발송내역을 확인해 주세요.'


def _exact(value):
    return re.compile(r'^\s*' + re.escape(value) + r'\s*$')


def _bill_row(page, item):
    # Even an identical reorder must carry a different tag. Refuse a reused tag
    # or a truncated/edited item instead of guessing by name or masked phone.
    tag = item.rsplit(' ', 1)[-1]
    row = page.locator('table#table_billing tbody tr:visible').filter(has_text=tag)
    row.wait_for(state='visible')
    target = row.locator('td p:visible').filter(has_text=_exact(item))
    if not _at(page.url, _BILLS) or target.count() != 1:
        raise DeliveryBlocked('주문과 일치하는 청구서 한 건을 확인할 수 없습니다.')
    return row, target


def _status(row):
    # Only the status column counts, never a name, note, or unrelated row.
    return row.locator(':scope > td:nth-child(2)').inner_text().strip()


def _details(page, row, status, name, phone, item, amount):
    drawer = page.locator('.sheet_wrapper.info:visible')
    summary = drawer.locator('.summary_wrap')
    if (not _at(page.url, _BILLS) or _status(row) != status
            or summary.inner_text().split()[:1] != [status]
            or (status == '미납' and not summary.locator('.state_info.not_pay_box').is_visible())):
        raise DeliveryBlocked('청구서 상태가 변경되었습니다. 파기를 중단했습니다.')

    def field(label):
        header = page.locator('th').filter(has_text=_exact(label))
        return drawer.locator('tr').filter(has=header).locator('td').inner_text().strip()

    if (field('청구 사유') != item or field('이름') != name
            or field('휴대전화번호').replace('-', '') not in (phone, '010****' + phone[-4:])
            or field('청구 금액').replace(' ', '') not in (f'{amount}원', f'{amount:,}원')):
        raise DeliveryBlocked('청구서 품목·이름·연락처 또는 금액이 일치하지 않습니다.')
    return drawer


def _confirmation(dialog):
    other = dialog.locator('label.radio_list').filter(has_text=_exact('기타'))
    final = dialog.locator('button.red_button').filter(has_text=_exact('청구서 파기'))
    if (not dialog.locator('h2').filter(has_text=_exact('청구서를 파기하시겠습니까?')).is_visible()
            or not other.locator('input[type=radio]').is_checked()
            or dialog.locator('textarea').input_value() != _REASON
            or not final.is_visible() or not final.is_enabled()):
        raise DeliveryBlocked('청구서 파기 사유와 최종 확인 화면을 확인할 수 없습니다.')
    return final


def _void(page, name, phone, item, amount, authorize):
    if (not _at(page.url, DASHBOARD) or not re.search(r' \[BES-[A-F0-9]{12}\]\Z', item)
            or not re.fullmatch(r'010[0-9]{8}', phone) or not name or amount <= 1):
        raise DeliveryBlocked('자동 파기할 수 있는 주문 식별 정보가 없습니다.')
    granted = False
    try:
        page.get_by_text('발송 수납내역', exact=True).click()
        page.wait_for_url(lambda url: _at(url, _BILLS))
        row, target = _bill_row(page, item)
        status = _status(row)
        if status not in ('미납', '파기'):
            raise DeliveryBlocked('미납 청구서가 아닙니다. 결제선생 수납 상태를 확인해 주세요.')
        target.click()
        # The sheet title renders before its data arrives.
        sheet = page.locator('.sheet_wrapper.info:visible')
        sheet.locator('h2').filter(has_text=_exact('청구서 상세')).wait_for()
        sheet.locator('.summary_wrap').filter(has_text=status).wait_for()
        sheet.locator('tr td').filter(has_text=_exact(item)).wait_for()
        drawer = _details(page, row, status, name, phone, item, amount)
        if status == '미납':
            drawer.locator('button').filter(has_text=_exact('청구서 파기')).click()
            dialog = page.locator('.destroy_bill_wrap:visible')
            dialog.locator('h2').filter(has_text=_exact('청구서를 파기하시겠습니까?')).wait_for()
            dialog.locator('label.radio_list').filter(has_text=_exact('기타')).click()
            dialog.locator('textarea').fill(_REASON)
            _confirmation(dialog)
            _details(page, row, status, name, phone, item, amount)
        if authorize() is not True:
            raise DeliveryBlocked('청구서 취소 요청 상태가 변경되었습니다.')
        granted = True
        if status == '미납':
            _details(page, row, status, name, phone, item, amount)
            _confirmation(dialog).click()
            dialog.wait_for(state='hidden')
        # A closed dialog does not prove the result. Reload even when the
        # operator already voided this exact invoice before this worker ran.
        page.reload(wait_until='domcontentloaded')
        fresh, _ = _bill_row(page, item)
        if _status(fresh) != '파기':
            raise DeliveryBlocked(_UNCERTAIN)
        return True
    except DeliveryBlocked:
        raise
    except Exception as exc:
        if granted:
            raise DeliveryBlocked(_UNCERTAIN) from None
        browser._blocked_or_disconnected(exc, '결제선생 발송내역과 청구서 상세를 확인해 주세요.')


def void_invoice(name, phone, item, amount, *, authorize):
    with browser.manager_page() as page:
        return _void(page, name, phone, item, amount, authorize)
