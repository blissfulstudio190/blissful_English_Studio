"""Offline Payssam manager. Verify two consistent reads and zero monetary actions."""
from contextlib import nullcontext
from datetime import datetime
import hashlib
import os
import unittest
from unittest.mock import patch

from playwright.sync_api import sync_playwright

import studio_payssam_bills as bills
from studio_payssam_browser import DeliveryBlocked, DeliveryRetryable
from studio_payssam_void import _void, PAID_BEFORE_VOID

ITEM = '영어 수강권 50분 × 4회 [BES-1234ABCD5678]'
OTHER = ITEM.replace('5678', '5679')
ROW = f'''<tr><td></td><td><span class="state_box">수납</span></td>
<td></td><td></td><td></td><td><div>테스트</div><span>010-****-1234</span></td>
<td><p>190,000원</p><span class="sub_amount_text">190,000원</span></td>
<td><p class="txt_two_line_ellipsis" onclick="drawer.hidden=false">{ITEM}</p></td>
<td><p>메시지</p></td><td>0건</td><td><button>재발송</button></td></tr>'''


def detail(label, value):
    return f'''<div class="split_payment_detail_row">
    <span class="split_payment_detail_label">{label}</span>
    <span class="split_payment_detail_value">{value}</span></div>'''


PAYMENT = f'''<div class="split_payment_content">
 <div class="split_payment_item_header">
  <div class="split_payment_header_left"><strong class="split_payment_amount">190,000원</strong></div>
 </div>
 <div class="split_payment_detail_rows">
 {detail('결제일시', '2026-12-21 00:01:02')}
 {detail('승인번호', '12345678')}
 {detail('결제수단', '간편결제')}
 {detail('카드번호', '123456**********')}
 {detail('카드사명', '예시카드')}
 </div>
</div>'''
HISTORY = f'''<table id="table_billing"><tbody>
{ROW.replace(ITEM, OTHER).replace('drawer.hidden=false', 'sessionStorage.wrong=1')}
{ROW}
</tbody></table>
<div class="sheet_wrapper info" id="drawer" hidden>
 <h2>청구서 상세</h2>
 <div class="summary_wrap">
  <div class="state_info success_box"><p>수납</p></div>
 </div>
 <div class="summary_pay"><p>청구서 결제</p></div>
 <div class="summary_total_price">190,000<span>원</span></div>
 <table>
  <tr><th>이름</th><td>테스트</td></tr>
  <tr><th>휴대전화번호</th><td>010-****-1234</td></tr>
  <tr><th>청구 금액</th><td>190,000원</td></tr>
  <tr><th>청구 사유</th><td><p>{ITEM}</p></td></tr>
 </table>
 {PAYMENT}
 <button>영수증 인쇄</button><button>결제취소</button><button>청구서 파기</button><button>수납처리</button>
</div>
<script>document.querySelectorAll('button').forEach(b=>b.onclick=()=>sessionStorage.wrong=1)</script>'''
UNPAID = (HISTORY.replace('수납', '미납').replace('success_box', 'not_pay_box')
          .replace('sub_amount_text">190,000원', 'sub_amount_text">0원').replace(PAYMENT, ''))


class PaymentBrowser(unittest.TestCase):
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
        self.page.set_default_timeout(8_000)
        self.page.route('**/*', self.respond)

    def respond(self, route):
        if route.request.url == bills.DASHBOARD:
            html = '<a href="/bills">발송 수납내역</a>'
        elif route.request.url == bills._BILLS:
            self.loads += 1
            html = self.first if self.loads == 1 else self.second
        else:
            return route.abort()
        route.fulfill(content_type='text/html; charset=utf-8', body=html)

    def read(self, first=HISTORY, second=HISTORY, item=ITEM):
        self.loads = 0
        self.first, self.second = first, second
        self.page.goto(bills.DASHBOARD)
        with patch.object(bills.browser, 'manager_page', return_value=nullcontext(self.page)) as manager:
            try:
                return bills.check_payment('테스트', '01000001234', item, 190000)
            finally:
                self.assertIsNone(self.page.evaluate('sessionStorage.wrong'))
                manager.assert_called_once_with()

    def test_card_and_wallet_require_fresh_proof_and_store_no_card_details(self):
        stamp = int(datetime.fromisoformat('2026-12-21T00:01:02+09:00').timestamp())
        expected = {'paid_at': stamp, 'proof': hashlib.sha256(f'12345678:{stamp}'.encode()).hexdigest()}
        for method in ['간편결제', '신용/체크카드']:
            html = HISTORY.replace('간편결제', method)
            self.assertEqual(self.read(html, html), expected)
            self.assertEqual(self.loads, 2)

    def test_pending_is_no_evidence(self):
        self.assertIsNone(self.read(UNPAID))
        self.assertEqual(self.loads, 1)
        with self.assertRaises(DeliveryBlocked):
            self.read(UNPAID.replace('sub_amount_text">0원', 'sub_amount_text">10원'))

    def test_paid_before_expiry_void_cannot_request_grant(self):
        self.first, self.second = HISTORY, HISTORY
        self.loads = 0
        self.page.goto(bills.DASHBOARD)
        with self.assertRaises(DeliveryBlocked) as failure:
            _void(self.page, '테스트', '01000001234', ITEM, 190000,
                  lambda: self.fail('paid invoice must never get a void grant'))
        self.assertEqual(str(failure.exception), PAID_BEFORE_VOID)
        self.assertIsNone(self.page.evaluate('sessionStorage.wrong'))

    def test_partial_payment_blocks_both_credit_and_void(self):
        for html in (UNPAID.replace('sub_amount_text">0원', 'sub_amount_text">1원'),
                     UNPAID.replace('<button>영수증 인쇄', PAYMENT + '<button>영수증 인쇄')):
            with self.assertRaises(DeliveryBlocked):
                self.read(html)
            self.page.goto(bills.DASHBOARD)
            self.loads = 0
            with self.assertRaisesRegex(DeliveryBlocked, '단일 카드 결제'):
                _void(self.page, '테스트', '01000001234', ITEM, 190000, lambda: self.fail('void'))
            self.assertIsNone(self.page.evaluate('sessionStorage.wrong'))

    def test_one_matching_item_and_exact_owner_required(self):
        for label, html in {
            'reused tag': HISTORY.replace(OTHER, '다른 수업 [BES-1234ABCD5678]'),
            'matching note': HISTORY.replace(ROW, ROW.replace(ITEM, OTHER).replace('메시지', ITEM)),
            'different row name': HISTORY.replace('<div>테스트', '<div>다른회원'),
            'different row phone': HISTORY.replace('<span>010-****-1234', '<span>010-****-1235'),
            'different recipient': HISTORY.replace('<td>테스트', '<td>다른회원'),
            'different destination': HISTORY.replace('<td>010-****-1234', '<td>010-****-1235'),
            'different invoice': HISTORY.replace('<td>190,000원', '<td>290,000원'),
            'wrong row amount': HISTORY.replace('sub_amount_text">190,000원', 'sub_amount_text">90,000원'),
            'wrong summary': HISTORY.replace('summary_total_price">190', 'summary_total_price">180'),
            'changed amount during read': HISTORY.replace(ROW, ROW.replace('drawer.hidden=false',
                "drawer.hidden=false;this.closest('tr').querySelector('.sub_amount_text').textContent='0원'")),
            'wrong payment': HISTORY.replace('split_payment_amount">190', 'split_payment_amount">150'),
            'wrong state': HISTORY.replace('수납', '취소'),
        }.items():
            with self.subTest(label=label), self.assertRaises(DeliveryBlocked):
                self.read(html)

    def test_reject_manual_split_unsigned_or_ambiguous_payment(self):
        for label, html in {
            'cash': HISTORY.replace('간편결제', '현금'),
            'manual': HISTORY.replace('청구서 결제', '수납처리'),
            'missing card': HISTORY.replace('123456**********', '-'),
            'missing issuer': HISTORY.replace('예시카드', '-'),
            'zero approval': HISTORY.replace('12345678', '00000000'),
            'no approval': HISTORY.replace('승인번호', '기타'),
            'multiple approvals': HISTORY.replace(detail('승인번호', '12345678'), detail('승인번호', '12345678') * 2),
            'bad date': HISTORY.replace('2026-12-21', '2026-02-31'),
            'split payments': HISTORY.replace(PAYMENT, PAYMENT * 2),
        }.items():
            with self.subTest(label=label), self.assertRaises(DeliveryBlocked) as failure:
                self.read(html)
            self.assertNotIn('12345678', str(failure.exception))
            self.assertNotIn('1234', str(failure.exception))

    def test_changed_after_refresh(self):
        for second in (UNPAID, HISTORY.replace('00:01:02', '00:01:03'), HISTORY.replace('12345678', '87654321')):
            with self.assertRaises(DeliveryBlocked):
                self.read(second=second)
            self.assertEqual(self.loads, 2)

    def test_legacy_or_expired_session_does_not_open_history(self):
        with self.assertRaises(DeliveryBlocked):
            self.read(item=ITEM.split(' [')[0])
        self.assertEqual(self.loads, 0)
        for failure in (DeliveryBlocked('인증 만료'), DeliveryRetryable('일시적인 접속 장애')):
            with patch.object(bills.browser, 'manager_page', side_effect=failure), self.assertRaises(type(failure)):
                bills.check_payment('테스트', '01000001234', ITEM, 190000)
