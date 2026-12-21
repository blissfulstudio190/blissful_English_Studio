"""Rehearse the manager UI with synthetic invoices and every request intercepted."""
import os
import unittest

from playwright.sync_api import sync_playwright

from studio_payssam_void import DASHBOARD, DeliveryBlocked, _BILLS, _void

ITEM = '영어 수강권 50분 × 4회 [BES-A1B2C3D4E5F6]'
OTHER = ITEM.replace('A1B2C3D4E5F6', 'A1B2C3D4E5F7')
ROW = f'''<tr><td></td><td>미납</td><td><p onclick="drawer.hidden=false">{ITEM}</p></td>
<td><button onclick="sessionStorage.wrong=1">재발송</button></td></tr>'''
HISTORY = f'''
<table id="table_billing"><tbody>
{ROW.replace(ITEM, OTHER).replace('drawer.hidden=false', 'sessionStorage.wrong=1')}
{ROW}
</tbody></table>
<div class="sheet_wrapper info" id="drawer" hidden>
 <h2>청구서 상세</h2>
 <div class="summary_wrap"><div class="state_info not_pay_box">미납 안읽음</div></div>
 <table>
  <tr><th>이름</th><td>테스트</td></tr>
  <tr><th>휴대전화번호</th><td>010-****-1234</td></tr>
  <tr><th>청구 금액</th><td>190,000원</td></tr>
  <tr><th>청구 사유</th><td><p>{ITEM}</p></td></tr>
 </table>
 <button onclick="confirmBox.hidden=false"><img alt="icon">청구서 파기</button>
 <button onclick="sessionStorage.wrong=1">수납처리</button>
 <button onclick="sessionStorage.wrong=1">결제취소</button>
</div>
<div class="destroy_bill_wrap" id="confirmBox" hidden>
 <h2>청구서를 파기하시겠습니까?</h2>
 <label class="radio_list"><input type="radio" name="reason">현장 납부</label>
 <label class="radio_list"><input type="radio" name="reason" onchange="why.disabled=false">기타</label>
 <textarea id="why" disabled></textarea>
 <button class="red_button" onclick="
    sessionStorage.count=Number(sessionStorage.count || 0)+1;
    sessionStorage.reason=why.value; confirmBox.hidden=true">청구서 파기</button>
</div>'''


class VoidTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runtime = sync_playwright().start()
        cls.browser = cls.runtime.chromium.launch(executable_path=os.getenv('TEST_CHROMIUM_PATH'))

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.runtime.stop()

    def setUp(self):
        self.page = self.browser.new_page()
        self.addCleanup(self.page.context.close)
        self.page.set_default_timeout(1200)
        self.history = HISTORY
        self.after = HISTORY.replace(ROW, ROW.replace('미납', '파기'))
        self.loads = 0
        self.grants = 0

        def respond(route):
            if route.request.url == DASHBOARD:
                html = '<a href="/bills">발송 수납내역</a>'
            elif route.request.url == _BILLS:
                self.loads += 1
                html = self.history if self.loads == 1 else self.after
            else:
                return route.abort()
            route.fulfill(content_type='text/html; charset=utf-8', body=html)

        self.page.route('**/*', respond)
        self.page.goto(DASHBOARD)

    def clicks(self):
        self.assertIsNone(self.page.evaluate('sessionStorage.wrong'))
        return self.page.evaluate('Number(sessionStorage.count || 0)')

    def run_void(self, *, grant=True, item=ITEM, change=None):
        def authorize():
            self.grants += 1
            self.assertEqual(self.clicks(), 0)
            if change:
                self.page.evaluate(change)
            return grant
        return _void(self.page, '테스트', '01000001234', item, 190000, authorize)

    def test_exact_reorder_one_click_and_fresh_confirmation(self):
        self.assertIs(self.run_void(), True)
        self.assertEqual((self.grants, self.clicks(), self.loads), (1, 1, 2))
        self.assertEqual(self.page.evaluate('sessionStorage.reason'), '수강생의 주문 취소 요청')

    def test_sheet_title_precedes_detail(self):
        self.history = HISTORY.replace('drawer.hidden=false', '''drawer.hidden=false;
            const snapshot = drawer.innerHTML;
            drawer.innerHTML='<h2>청구서 상세</h2><div class=summary_wrap></div>';
            setTimeout(() => drawer.innerHTML=snapshot, 220)''')
        self.assertIs(self.run_void(), True)
        self.assertEqual((self.grants, self.clicks(), self.loads), (1, 1, 2))

    def test_already_voided_never_clicked(self):
        self.history = HISTORY.replace('미납', '파기').replace('010-****-1234', '010-0000-1234')
        self.assertIs(self.run_void(), True)
        self.assertEqual((self.grants, self.clicks(), self.loads), (1, 0, 2))

    def test_blocked_before_authorization(self):
        for label, html in {
            'duplicate': HISTORY.replace(OTHER, ITEM),
            'paid': HISTORY.replace('미납', '납부'),
            'paid detail': HISTORY.replace('미납 안읽음', '납부'),
            'recipient': HISTORY.replace('테스트', '다른이름'),
            'phone': HISTORY.replace('****-1234', '****-1235'),
            'amount': HISTORY.replace('190,000원', '1190,000원'),
            'item': HISTORY.replace(f'<td><p>{ITEM}', f'<td><p>{OTHER}'),
            'changed modal': HISTORY.replace('청구서를 파기하시겠습니까?', '결제를 취소하시겠습니까?'),
        }.items():
            with self.subTest(label=label):
                self.loads = 0
                self.history = html
                self.page.goto(DASHBOARD)
                with self.assertRaises(DeliveryBlocked):
                    self.run_void()
                self.assertEqual((self.grants, self.clicks()), (0, 0))

    def test_legacy_without_reference_never_opens_bills(self):
        with self.assertRaises(DeliveryBlocked):
            self.run_void(item=ITEM.split(' [')[0])
        self.assertEqual((self.grants, self.loads), (0, 0))

    def test_denied_grant_no_click(self):
        with self.assertRaises(DeliveryBlocked):
            self.run_void(grant=False)
        self.assertEqual((self.grants, self.clicks()), (1, 0))

    def test_payment_during_authorization_blocks_click(self):
        with self.assertRaises(DeliveryBlocked):
            self.run_void(change="drawer.querySelector('.state_info').textContent='납부'")
        self.assertEqual((self.grants, self.clicks()), (1, 0))

    def test_dismissed_dialog_no_click(self):
        with self.assertRaises(DeliveryBlocked):
            self.run_void(change="confirmBox.hidden=true")
        self.assertEqual((self.grants, self.clicks()), (1, 0))

    def test_dialog_closed_but_only_another_bill_voided(self):
        self.after = HISTORY.replace('미납', '파기', 1)
        with self.assertRaisesRegex(DeliveryBlocked, '파기 결과'):
            self.run_void()
        self.assertEqual((self.grants, self.clicks(), self.loads), (1, 1, 2))
