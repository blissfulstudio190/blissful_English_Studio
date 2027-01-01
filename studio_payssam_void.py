"""Void one tagged, unpaid Payssam invoice. Never use the payment/refund controls."""

import studio_payssam_browser as browser
from studio_payssam_bills import DASHBOARD, _BILLS, _bill_row, _details, _exact, _open_details, _open_history, _status
from studio_payssam_browser import DeliveryBlocked

_REASON = '미결제 수강권 주문 취소'
PAID_BEFORE_VOID = '청구서가 수납 상태입니다. 파기를 중단합니다.'
_UNCERTAIN = '청구서 파기 결과를 확인할 수 없습니다. 결제선생 발송내역을 확인해 주세요.'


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
    granted = False
    try:
        _open_history(page, name, phone, item, amount)
        row, target = _bill_row(page, item)
        status = _status(row)
        if status == '수납':
            _open_details(page, row, target, status, name, phone, item, amount)
            raise DeliveryBlocked(PAID_BEFORE_VOID)
        if status not in ('미납', '파기'):
            raise DeliveryBlocked('미납 청구서가 아닙니다. 결제선생 수납 상태를 확인해 주세요.')
        drawer = _open_details(page, row, target, status, name, phone, item, amount)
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
