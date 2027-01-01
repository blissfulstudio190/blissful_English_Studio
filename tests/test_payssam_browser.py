"""Offline browser rehearsals; no provider network, credentials or invoices."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import MagicMock, Mock, patch

from playwright.sync_api import sync_playwright

import studio_payssam_attempt as attempt
import studio_payssam_browser as provider
from scripts.payssam_browser_login import (
    MERCHANTS, _eligible_pages, _state_works, provider_state, verify_merchant)

HTML = """
<!doctype html>
<meta charset="utf-8">
<p>블리스풀 영어 스튜디오 (Blissful Studio)</p>
<button onclick="document.querySelector('#editor').hidden=false">청구서 발송</button>
<section id="editor" hidden>
  <table><tr><th>품목</th><td id="preview_item"></td></tr>
  <tr><th>금액</th><td id="preview_amount"></td></tr></table>
  <input id="name" maxlength="15"><input id="phone"><input id="reason" oninput="preview_item.textContent=this.value">
  <input id="amount" oninput="preview_amount.textContent=this.value+' 원'">
  <div><span>발송 가능 건수</span><span id="remaining">49 건</span></div>
  <button onclick="confirm_box.hidden=false">발송하기</button>
  <section id="confirm_box" hidden>
    <h2>1건의 청구서를 발송하시겠습니까?</h2>
    <button onclick="window.clicks++; confirm_box.hidden=true; result.hidden=false">발송</button>
  </section>
  <section id="result" hidden>
    <h1>청구서를 발송했습니다.</h1>
    <div><span>발송한 청구서</span><span>1 건</span></div>
    <div><span>소진된 쌤포인트</span><span>55P</span></div>
  </section>
</section>
<script>window.clicks=0;</script>
"""


class BrowserTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runtime = sync_playwright().start()
        kwargs = {"headless": True}
        if os.environ.get("TEST_CHROMIUM_PATH"):
            kwargs["executable_path"] = os.environ["TEST_CHROMIUM_PATH"]
        cls.browser = cls.runtime.chromium.launch(**kwargs)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.runtime.stop()

    def setUp(self):
        self.context = self.browser.new_context()
        self.page = self.context.new_page()
        self.page.route("**/*", lambda route: route.fulfill(
            status=200, content_type="text/html; charset=utf-8", body=HTML) if
            route.request.url == provider.ORIGIN + "/dashboard" else route.abort())
        self.page.goto(provider.ORIGIN + "/dashboard")
        self.page.set_default_timeout(1200)
        # Fail explicitly if the Korean fixture itself cannot load. A false
        # positive from an earlier blocking error must never count as a pass.
        self.assertEqual(self.page.evaluate("document.characterSet"), "UTF-8")
        self.assertTrue(self.page.get_by_text(provider.MERCHANT, exact=True).is_visible())
        self.grants = []
        self.capacity = []

    def tearDown(self):
        self.context.close()

    def run_invoice(self, *, grant=True, name="Test", phone="01000000000"):
        def authorize():
            self.grants.append(True)
            self.assertEqual(self.page.evaluate("window.clicks"), 0)
            return grant
        return provider._fill_and_confirm(self.page, name, phone, "영어 수강권 50분 × 8회",
                                          370000, lambda low: self.capacity.append(low) or True, authorize)

    def test_success_single_send(self):
        self.assertTrue(self.run_invoice(name="테스트"))
        self.assertEqual(self.page.locator("#name").input_value(), "테스트")
        self.assertEqual(self.page.evaluate("window.clicks"), 1)
        self.assertEqual(self.grants, [True])
        self.assertEqual(self.capacity, [False])

    def test_compose_heading_and_one_action_are_not_ambiguous(self):
        self.page.get_by_role("button", name="청구서 발송", exact=True).evaluate(
            "(el) => el.insertAdjacentHTML('beforebegin', '<h2>청구서 발송</h2>')")
        self.assertTrue(self.run_invoice())
        self.assertEqual(self.grants, [True])
        self.assertEqual(self.page.evaluate("window.clicks"), 1)

    def test_heading_can_render_before_compose_action(self):
        self.page.get_by_role("button", name="청구서 발송", exact=True).evaluate(
            """(el) => {el.insertAdjacentHTML('beforebegin', '<h2><span>청구서 발송</span></h2>');
                el.hidden = true; setTimeout(() => el.hidden = false, 700)}""")
        self.assertTrue(self.run_invoice())
        self.assertEqual(self.grants, [True])
        self.assertEqual(self.page.evaluate("window.clicks"), 1)

    def test_two_compose_actions_still_block_with_stage_and_count(self):
        self.page.get_by_role("button", name="청구서 발송", exact=True).evaluate(
            "(el) => el.insertAdjacentHTML('beforebegin', '<button>청구서 발송</button>')")
        with self.assertRaisesRegex(provider.DeliveryBlocked, "청구서 발송 진입.*일치 2개"):
            self.run_invoice()
        self.assertFalse(self.grants)
        self.assertEqual(self.page.evaluate("window.clicks"), 0)

    def test_hidden_duplicate_field_and_delayed_input(self):
        self.page.locator("#name").evaluate(
            "(el) => {el.insertAdjacentHTML('beforebegin', '<input id=name hidden>'); "
            "el.style.display='none'; setTimeout(() => el.style.display='', 700)}")
        self.assertTrue(self.run_invoice())
        self.assertEqual(self.grants, [True])
        self.assertEqual(self.page.evaluate("window.clicks"), 1)

    def test_missing_or_duplicate_field_names_step_without_customer_data(self):
        self.page.locator("#phone").evaluate(
            "(el) => el.insertAdjacentHTML('beforebegin', '<input id=phone value=SECRET_TEXT>')")
        with self.assertRaises(provider.DeliveryBlocked) as failure:
            self.run_invoice()
        self.assertIn("연락처 입력", str(failure.exception))
        self.assertIn("일치 2개", str(failure.exception))
        self.assertNotIn("SECRET_TEXT", str(failure.exception))
        self.assertFalse(self.grants)
        self.assertEqual(self.page.evaluate("window.clicks"), 0)

    def test_expired_dialog_before_form_is_login_failure(self):
        self.page.get_by_role("button", name="청구서 발송", exact=True).evaluate(
            """(el) => el.onclick = () => document.body.insertAdjacentHTML(
                'beforeend', '<div role=dialog>로그인 유효기간이 만료되었습니다. 다시 로그인 해주세요.</div>')""")
        with self.assertRaises(provider.DeliveryBlocked) as failure:
            self.run_invoice()
        self.assertEqual(str(failure.exception), provider.LOGIN_REQUIRED)
        self.assertFalse(self.grants)
        self.assertEqual(self.page.evaluate("window.clicks"), 0)

    def test_expired_dialog_on_dashboard_with_merchant_is_not_valid_session(self):
        self.page.locator("body").evaluate(
            """(el) => el.insertAdjacentHTML(
                'beforeend', '<div role=dialog>로그인 유효기간이 만료되었습니다. 다시 로그인 해주세요.</div>')""")
        self.assertFalse(verify_merchant(self.page))
        with self.assertRaisesRegex(provider.DeliveryBlocked, provider.LOGIN_REQUIRED):
            self.run_invoice()
        self.assertFalse(self.grants)

    def test_expired_dialog_after_business_list_starts_loading(self):
        expiry = '<div role=dialog>로그인 유효기간이 만료되었습니다. 다시 로그인 해주세요.</div>'
        self._management_routes('<script>setTimeout(() => document.body.insertAdjacentHTML("beforeend", '
                                + json.dumps(expiry) + '), 200)</script>')
        self.page.goto(MERCHANTS)
        with self.assertRaises(provider.DeliveryBlocked) as failure:
            self.run_invoice()
        self.assertEqual(str(failure.exception), provider.LOGIN_REQUIRED)
        self.assertFalse(self.grants)

    def test_expired_dialog_on_final_confirmation_never_grants(self):
        self.page.get_by_role("button", name="발송하기", exact=True, include_hidden=True).evaluate(
            """(el) => el.addEventListener('click', () => document.body.insertAdjacentHTML(
                'beforeend', '<div role=dialog>로그인 유효기간이 만료되었습니다. 다시 로그인 해주세요.</div>'))""")
        with self.assertRaisesRegex(provider.DeliveryBlocked, provider.LOGIN_REQUIRED):
            self.run_invoice()
        self.assertFalse(self.grants)
        self.assertEqual(self.page.evaluate("window.clicks"), 0)

    def test_live_send_button_icon_does_not_change_exact_text_selection(self):
        # Actual manager markup observed on 2027-01-01: image alt="icon"
        # prepends the accessible name, but the button text is still exact.
        self.page.get_by_role("button", name="발송하기", exact=True, include_hidden=True).evaluate(
            """el => {
                el.innerHTML = '<span><img alt="icon"></span> 발송하기 ';
                el.insertAdjacentHTML('afterend',
                    '<button onclick="window.decoy = true">예약 발송하기</button>');
            }""")
        self.assertTrue(self.run_invoice())
        self.assertEqual(self.page.evaluate("window.clicks"), 1)
        self.assertFalse(self.page.evaluate("!!window.decoy"))
        self.assertEqual(self.grants, [True])

    def test_duplicate_exact_send_text_never_grants(self):
        self.page.get_by_role("button", name="발송하기", exact=True, include_hidden=True).evaluate(
            """el => el.insertAdjacentHTML('afterend',
                '<button><img alt="icon"> 발송하기 </button>')""")
        with self.assertRaisesRegex(provider.DeliveryBlocked, "발송하기 버튼.*일치 2개"):
            self.run_invoice()
        self.assertFalse(self.grants)
        self.assertEqual(self.page.evaluate("window.clicks"), 0)

    def test_denied_grant_no_send(self):
        with self.assertRaises(provider.DeliveryBlocked):
            self.run_invoice(grant=False)
        self.assertEqual(self.page.evaluate("window.clicks"), 0)

    def test_invalid_phone_no_send(self):
        with self.assertRaises(provider.DeliveryBlocked):
            self.run_invoice(phone="010")
        self.assertFalse(self.grants)

    def test_no_points_not_authorized(self):
        self.page.locator("#remaining").evaluate("(el) => el.textContent = '0 건'")
        with self.assertRaises(provider.DeliveryBlocked):
            self.run_invoice()
        self.assertEqual(self.capacity, [True])
        self.assertFalse(self.grants)

    def test_confirmation_wrong_count_never_authorized(self):
        self.page.locator("#confirm_box h2").evaluate("(el) => el.textContent = '2건의 청구서를 발송하시겠습니까?'")
        with self.assertRaisesRegex(provider.DeliveryBlocked, "1건 최종 확인"):
            self.run_invoice()
        self.assertFalse(self.grants)
        self.assertEqual(self.page.evaluate("window.clicks"), 0)

    def test_ambiguous_result_never_returns_success(self):
        self.page.locator("#result h1").evaluate("(el) => el.textContent = '처리 중'")
        with self.assertRaisesRegex(provider.DeliveryBlocked, "발송 결과"):
            self.run_invoice()
        self.assertEqual(self.grants, [True])
        self.assertEqual(self.page.evaluate("window.clicks"), 1)

    def test_full_merchant_native_title_with_short_label(self):
        self.page.get_by_text(provider.MERCHANT, exact=True).evaluate(
            "(el, name) => {el.textContent = '블리스풀 영어 스튜디오...'; el.title = name}", provider.MERCHANT)
        self.assertTrue(self.run_invoice())
        self.assertEqual(len(self.grants), 1)

    def test_full_merchant_hover_tooltip_with_short_label(self):
        self.page.get_by_text(provider.MERCHANT, exact=True).evaluate(
            """(el, name) => {
                el.textContent = '블리스풀 영어 스튜디오...';
                const tooltip = document.createElement('span');
                tooltip.textContent = name;
                tooltip.hidden = true;
                el.after(tooltip);
                el.addEventListener('mouseenter', () => {tooltip.hidden = false});
                el.addEventListener('mouseleave', () => {tooltip.hidden = true});
            }""", provider.MERCHANT)
        self.assertTrue(self.run_invoice())
        self.assertEqual(len(self.grants), 1)

    def test_short_label_alone_or_wrong_full_title_is_blocked(self):
        self.page.get_by_text(provider.MERCHANT, exact=True).evaluate(
            "(el) => {el.textContent = '블리스풀 영어 스튜디오...'; el.title = '블리스풀 영어 스튜디오 (Other)'}")
        with self.assertRaises(provider.DeliveryBlocked):
            self.run_invoice()
        self.assertFalse(self.grants)
        self.assertEqual(self.page.evaluate("window.clicks"), 0)

    def test_unrelated_title_does_not_validate_merchant(self):
        self._management_routes(
            '<a href="/dashboard">다른 스튜디오</a>',
            returned_label="다른 스튜디오")
        self.page.get_by_role("button", name="청구서 발송", exact=True).evaluate(
            "(el, title) => el.title = title", provider.MERCHANT)
        with self.assertRaises(provider.DeliveryBlocked):
            self.run_invoice()
        self.assertFalse(self.grants)
        self.assertEqual(self.page.url, MERCHANTS)
        self.assertEqual(self.visited.count(provider.ORIGIN + "/dashboard"), 1)

    def _management_routes(self, cards, *, returned_label="블리스풀 영어 스튜디오...", before=""):
        self.page.unroute("**/*")
        self.visited = []
        dashboard = HTML.replace(provider.MERCHANT, returned_label)
        management = '<meta charset="utf-8">' + before + '<h2>내 관리 사업장 1</h2><h3>관리 사업장</h3>' + cards

        def route_page(route):
            url = route.request.url
            self.visited.append(url)
            if url == MERCHANTS:
                body = management
            elif url == provider.ORIGIN + "/dashboard":
                body = dashboard
            else:
                return route.abort()
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body)
        self.page.route("**/*", route_page)
        self.page.goto(provider.ORIGIN + "/dashboard")

    def test_truncated_dashboard_selects_exact_full_merchant(self):
        self._management_routes(
            f'<a href="/dashboard">{provider.MERCHANT}</a>')
        self.assertTrue(self.run_invoice())
        self.assertEqual(self.visited.count(MERCHANTS), 1)
        self.assertEqual(self.grants, [True])
        self.assertEqual(self.page.evaluate("window.clicks"), 1)

    def test_unrecognized_short_label_still_requires_exact_card(self):
        self._management_routes(
            f'<a href="/dashboard">{provider.MERCHANT}</a>',
            returned_label="블리스풀 영어 스튜디오...")
        self.page.get_by_text("블리스풀 영어 스튜디오...", exact=True).evaluate(
            "(el) => el.textContent = '블리스풀 영어 스…'")
        self.assertTrue(self.run_invoice())
        self.assertEqual(self.visited.count(MERCHANTS), 1)
        self.assertEqual(self.grants, [True])
        self.assertEqual(self.page.evaluate("window.clicks"), 1)

    def test_operator_can_start_on_verified_management_screen(self):
        self._management_routes(
            f'<a href="/dashboard">{provider.MERCHANT}</a>')
        self.page.goto(MERCHANTS)
        self.assertTrue(verify_merchant(self.page))
        self.assertEqual(self.page.url, provider.ORIGIN + "/dashboard")
        self.assertEqual(self.page.evaluate("window.clicks"), 0)

    def test_wrong_or_ambiguous_full_merchant_never_selected(self):
        for cards in (
            '<a href="/dashboard">블리스풀 영어 스튜디오 (Other)</a>',
            f'<a href="/dashboard">{provider.MERCHANT}</a>' * 2,
        ):
            with self.subTest(cards=cards):
                self._management_routes(cards)
                with self.assertRaises(provider.DeliveryBlocked):
                    self.run_invoice()
                self.assertEqual(self.visited.count(provider.ORIGIN + "/dashboard"), 1)
                self.assertFalse(self.grants)

    def test_repeated_labels_of_the_right_merchant_are_accepted(self):
        full, short = provider.MERCHANT, "블리스풀 영어 스튜디오..."
        card = f'<a href="/dashboard">{full}</a>'
        for label, dashboard, before in (
                ("full name twice", f"{full}</p><p>{full}", ""),
                ("short name twice", f"{short}</p><p>{short}", ""),
                ("short and full name", f"{short}</p><p>{full}", ""),
                ("name and heading in the menu", short, f"<nav><p>관리 사업장</p><p>{full}</p></nav>")):
            with self.subTest(label):
                self.grants.clear()
                self._management_routes(card, returned_label=dashboard, before=before)
                self.assertTrue(self.run_invoice())
                self.assertEqual(self.grants, [True])
                self.assertEqual(self.page.evaluate("window.clicks"), 1)

    def _redirecting_dashboard(self, path, cards):
        """Without a selected business, the dashboard moves elsewhere in the browser."""
        self._management_routes(cards)
        self.page.unroute("**/*")
        self.selected = False
        shell = ('<!doctype html><meta charset="utf-8"><script>setTimeout(() => '
                 f'location.replace("{path}"), 100)</script>')
        management = ('<!doctype html><meta charset="utf-8"><h3>관리 사업장</h3>' + cards)

        def route_page(route):
            url = route.request.url
            if url == MERCHANTS:
                self.selected, body = True, management
            elif url == provider.ORIGIN + "/dashboard":
                body = HTML.replace(provider.MERCHANT, "블리스풀 영어 스튜디오...") if self.selected else shell
            else:
                body = '<!doctype html><meta charset="utf-8"><p>안내</p>'
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body)
        self.page.route("**/*", route_page)
        self.page.goto(provider.ORIGIN + "/dashboard", wait_until="commit")

    def test_dashboard_redirect_still_selects_the_exact_merchant(self):
        for path in ("/myinfo/merchants", "/notice/123?token=SENSITIVE_TEST"):
            with self.subTest(path):
                self.grants.clear()
                self._redirecting_dashboard(path, f'<a href="/dashboard">{provider.MERCHANT}</a>')
                self.assertTrue(self.run_invoice())
                self.assertTrue(self.selected)
                self.assertEqual(self.grants, [True])
                self.assertEqual(self.page.evaluate("window.clicks"), 1)

    def test_dashboard_redirect_with_slow_business_list(self):
        # The list arrives after the dashboard check: the live alert's 0/0 case.
        card = f'<a href="/dashboard">{provider.MERCHANT}</a>'
        self._redirecting_dashboard("/myinfo/merchants", (
            "<div id=list></div><script>setTimeout(() => {list.innerHTML = '" + card + "'}, 3500)</script>"))
        self.assertTrue(self.run_invoice())
        self.assertTrue(self.selected)
        self.assertEqual(self.grants, [True])

    def test_dashboard_redirect_never_selects_another_merchant(self):
        self._redirecting_dashboard(
            "/myinfo/merchants", '<a href="/dashboard">블리스풀 영어 스튜디오 (Other)</a>')
        with self.assertRaises(provider.DeliveryBlocked):
            self.run_invoice()
        self.assertFalse(self.grants)

    def test_unexpected_screen_report_has_no_query_or_identifier(self):
        self._redirecting_dashboard("/notice/123?token=SENSITIVE_TEST", "")
        reports = []
        from playwright.sync_api import TimeoutError
        with self.assertRaises(TimeoutError):
            verify_merchant(self.page, report=reports.append)
        self.assertTrue(any("/notice" in line for line in reports))
        self.assertFalse(any("SENSITIVE_TEST" in line or "123" in line for line in reports))

    def test_menu_name_never_replaces_a_missing_card(self):
        self._management_routes(
            '<a href="/dashboard">블리스풀 영어 스튜디오 (Other)</a>',
            before=f"<nav><p>{provider.MERCHANT}</p></nav>")
        with self.assertRaises(provider.DeliveryBlocked) as failure:
            self.run_invoice()
        self.assertIn(provider.MERCHANT_UNCONFIRMED, str(failure.exception))
        self.assertIn("전체 사업장명 일치: 1개", str(failure.exception))
        self.assertLessEqual(len(str(failure.exception)), 200)
        self.assertFalse(self.grants)

    def test_wrong_selected_dashboard_after_exact_card_is_blocked(self):
        self._management_routes(
            f'<a href="/dashboard">{provider.MERCHANT}</a>',
            returned_label="다른 스튜디오")
        self.page.goto(MERCHANTS)
        from playwright.sync_api import TimeoutError
        with self.assertRaises(TimeoutError):
            verify_merchant(self.page)
        self.assertEqual(self.page.evaluate("window.clicks"), 0)
        self.assertFalse(self.grants)

    def test_untrusted_management_origin_is_not_verified(self):
        self.page.unroute("**/*")
        self.page.route("**/*", lambda route: route.fulfill(
            status=200, content_type="text/html; charset=utf-8",
            body=f'<h3>관리 사업장</h3><a href="/dashboard">{provider.MERCHANT}</a>'))
        self.page.goto("https://example.test/myinfo/merchants")
        self.assertFalse(verify_merchant(self.page))

    def test_merchant_check_disconnect_retryable_before_grant(self):
        from playwright.sync_api import Error
        closed = Error("Target page, context or browser has been closed")
        with patch.object(provider, "verify_merchant", side_effect=closed):
            with self.assertRaises(provider.DeliveryRetryable):
                self.run_invoice()
        self.assertFalse(self.grants)
        self.assertEqual(self.page.evaluate("window.clicks"), 0)

    def test_wrong_merchant_never_authorized(self):
        self._management_routes(
            '<a href="/dashboard">다른 스튜디오</a>',
            returned_label="다른 스튜디오")
        with self.assertRaisesRegex(provider.DeliveryBlocked, "전체 사업장명 일치: 0개"):
            self.run_invoice()
        self.assertFalse(self.grants)
        self.assertEqual(self.page.url, MERCHANTS)
        self.assertEqual(self.visited.count(provider.ORIGIN + "/dashboard"), 1)
        self.assertEqual(self.page.get_by_role("button", name="발송", exact=True).count(), 0)

    def _expired_session_routes(self, *, dashboard=None):
        """The manager site serves its shell, then redirects to login in the browser."""
        redirect = ('<!doctype html><meta charset="utf-8"><script>setTimeout(() => location.replace('
                    '"/?returnUrl=" + encodeURIComponent(location.pathname)), 100)</script>')
        login = '<!doctype html><meta charset="utf-8"><h1>매니저 로그인</h1>'
        self.page.unroute("**/*")

        def route_page(route):
            url = route.request.url
            if url.startswith(provider.ORIGIN + "/?returnUrl="):
                body = login
            elif url == provider.ORIGIN + "/dashboard":
                body = dashboard or redirect
            elif url == MERCHANTS:
                body = redirect
            else:
                return route.abort()
            route.fulfill(status=200, content_type="text/html; charset=utf-8", body=body)
        self.page.route("**/*", route_page)
        self.page.goto(provider.ORIGIN + "/dashboard", wait_until="commit")

    def test_expired_login_is_not_reported_as_wrong_merchant(self):
        for label, dashboard in (
                ("dashboard", None),
                ("management", HTML.replace(provider.MERCHANT, "블리스풀 영어 스튜디오..."))):
            with self.subTest(redirected_from=label):
                self._expired_session_routes(dashboard=dashboard)
                with self.assertRaises(provider.DeliveryBlocked) as failure:
                    self.run_invoice()
                self.assertEqual(str(failure.exception), provider.LOGIN_REQUIRED)
                self.assertFalse(self.grants)

    def test_stalled_merchant_check_names_the_step_without_page_content(self):
        full = provider.MERCHANT
        cases = (
            ("renamed title", f"<h1>내 관리 사업장</h1><p>{full} SECRET_TEXT</p>",
             "사업장 목록을 새로고침한 뒤 확인", "1/1개"),
            ("empty list", "<h2>내 관리 사업장 0</h2><p>SECRET_TEXT</p>", "표시된 사업장 수 0", "1/0개"),
            ("missing name", "<h1>관리 사업장</h1><p>SECRET_TEXT</p>", "전체 사업장명 일치: 0개", "1/0개"),
            ("inert card", f"<h1>관리 사업장</h1><p>{full}</p><p>SECRET_TEXT</p>",
             "확인된 사업장 카드 선택", "1/1개"),
        )
        for label, body, step, counts in cases:
            with self.subTest(label):
                self.page.unroute("**/*")
                self.page.route("**/*", lambda route, _request, body=body: route.fulfill(
                    content_type="text/html; charset=utf-8", body='<meta charset="utf-8">' + body))
                self.page.goto(MERCHANTS)
                with self.assertRaises(
                        provider.DeliveryBlocked if label == "missing name" else provider.MerchantStalled) as failure:
                    self.run_invoice()
                message = str(failure.exception)
                for part in (step, counts, "시간 초과", "/myinfo/merchants"):
                    self.assertIn(part, message)
                self.assertNotIn("SECRET_TEXT", message)
                self.assertLessEqual(len(message), 200)
                self.assertFalse(self.grants)
                # Payment lookups and voids keep their bounded retries.
                with patch.object(provider, "verify_merchant", side_effect=RuntimeError("SECRET_TEXT")), \
                        self.assertRaises(provider.DeliveryRetryable) as stalled:
                    provider._merchant(self.page)
                self.assertNotIn("SECRET_TEXT", str(stalled.exception))

    def _list_routes(self, answer):
        """A redirecting dashboard and a list drawn only from the provider's data."""
        calls, chosen = [], []
        listing = """<!doctype html><meta charset="utf-8"><h2>내 관리 사업장</h2><div id="list"></div><script>
            fetch('https://api.payssam.kr/list?token=SECRET_TEXT').then(r=>r.ok?r.text():'').then(t=>list.innerHTML=t)
            </script>"""
        card = f'<h3>관리 사업장</h3><a href="/dashboard?chosen">{provider.MERCHANT}</a>'

        def serve(route):
            url = route.request.url
            if "api.payssam.kr" in url:
                calls.append(url)
                status = answer(len(calls))
                return route.abort() if not status else route.fulfill(
                    status=status, headers={"access-control-allow-origin": "*"}, body=card)
            if "chosen" in url:
                chosen.append(url)
            redirect = "/dashboard" in url and not chosen
            body = ('<script>location.replace("/myinfo/merchants")</script>' if redirect
                    else HTML if "/dashboard" in url else listing)
            return route.fulfill(content_type="text/html; charset=utf-8", body=body)

        self.page.unroute("**/*")
        self.page.route("**/*", serve)
        self.page.goto(provider.ORIGIN + "/dashboard", wait_until="commit")
        return calls

    def test_business_list_that_loads_on_reload_still_sends_once(self):
        calls = self._list_routes(lambda count: 500 if count == 1 else 200)
        self.assertTrue(self.run_invoice())
        self.assertEqual(len(calls), 2)
        self.assertEqual(self.grants, [True])
        self.assertEqual(self.page.evaluate("window.clicks"), 1)

    def test_refused_or_failed_business_data_is_named_without_addresses(self):
        for status, expected in ((401, "api 401"), (500, "api 500"), (0, "api 연결 실패")):
            with self.subTest(status=status):
                self._list_routes(lambda _count, status=status: status)
                with self.assertRaises(provider.DeliveryBlocked if status == 401 else provider.MerchantStalled) as failure:
                    self.run_invoice()
                message = str(failure.exception)
                self.assertIn(expected, message)
                self.assertNotIn("SECRET_TEXT", message)
                self.assertLessEqual(len(message), 200)
                self.assertEqual(message.startswith(provider.LOGIN_REQUIRED), status == 401)
                self.assertFalse(self.grants)

    def test_login_file_keeps_only_provider_state_and_is_tried_before_saving(self):
        kept = provider_state({"cookies": [{"domain": name} for name in (
            ".payssam.kr", "manager.payssam.kr", "api.payssam.kr", "evilpayssam.kr", "payssam.kr.test")],
            "origins": [{"origin": provider.ORIGIN}, {"origin": "https://example.test"}]})
        self.assertEqual([cookie["domain"] for cookie in kept["cookies"]],
                         [".payssam.kr", "manager.payssam.kr", "api.payssam.kr"])
        self.assertEqual(kept["origins"], [{"origin": provider.ORIGIN}])
        browser = MagicMock()
        with patch("scripts.payssam_browser_login.verify_merchant", return_value=False):
            self.assertFalse(_state_works(browser, kept))
        browser.new_context.assert_called_once_with(storage_state=kept)
        browser.new_context.return_value.close.assert_called_once_with()

    def test_low_memory_stops_the_browser_only_before_authorization(self):
        reader, writer = os.pipe()
        with os.fdopen(reader, "rb", buffering=0) as output, os.fdopen(writer, "wb", buffering=0) as child, \
                patch.object(attempt, "_memory_low", return_value=True):
            channel = attempt._Channel(MagicMock(stdout=output))
            with self.assertRaisesRegex(provider.DeliveryRetryable, "메모리"):
                channel.receive(time.monotonic() + 5, guard=True)
            # After the final grant a stop could hide a sent invoice, so it waits.
            child.write(b'{"event":"result","status":"sent"}\n')
            self.assertEqual(channel.receive(time.monotonic() + 5)["status"], "sent")

    def test_memory_reading_ignores_reclaimable_cache(self):
        mib = 1024 * 1024
        for used, cache, low in ((500, 200, False), (500, 10, True)):
            files = {"memory.max": str(512 * mib), "memory.current": str(used * mib),
                     "memory.stat": f"anon 1\ninactive_file {cache * mib}\n"}
            with self.subTest(cache=cache), patch.object(
                    attempt.Path, "read_text", autospec=True, side_effect=lambda path: files[path.name]):
                self.assertEqual(attempt._memory_low(), low)

    def test_light_browser_options_keep_the_whole_invoice_flow(self):
        kwargs = {"executable_path": os.environ["TEST_CHROMIUM_PATH"]} if os.environ.get("TEST_CHROMIUM_PATH") else {}
        light = self.runtime.chromium.launch(headless=True, args=provider._LIGHT_BROWSER, **kwargs)
        self.addCleanup(light.close)
        self.page = light.new_page()
        self.page.route("**/*", lambda route: route.fulfill(content_type="text/html; charset=utf-8", body=HTML))
        self.page.goto(provider.ORIGIN + "/dashboard")
        self.assertTrue(self.run_invoice())
        self.assertEqual(self.grants, [True])

    def test_login_check_reports_a_stalled_step(self):
        with patch.object(provider, "manager_page", side_effect=provider.MerchantStalled("fixture step")):
            with self.assertRaisesRegex(provider.DeliveryBlocked, "fixture step"):
                provider.check_session()

    def test_wrong_receipt_count_never_returns_success(self):
        self.page.get_by_text("1 건", exact=True).evaluate("(el) => el.textContent = '2 건'")
        with self.assertRaisesRegex(provider.DeliveryBlocked, "발송 결과"):
            self.run_invoice()
        self.assertEqual(self.grants, [True])
        self.assertEqual(self.page.evaluate("window.clicks"), 1)

    def test_mismatched_contact_never_authorized(self):
        self.page.locator("#amount").evaluate("(el) => el.addEventListener('input', () => {phone.value = '01011111111'})")
        with self.assertRaisesRegex(provider.DeliveryBlocked, "연락처 불일치"):
            self.run_invoice()
        self.assertFalse(self.grants)
        self.assertEqual(self.page.evaluate("window.clicks"), 0)

    def test_mismatched_amount_never_authorized(self):
        self.page.locator("#amount").evaluate("(el) => el.addEventListener('input', () => {el.value = '1'})")
        with self.assertRaisesRegex(provider.DeliveryBlocked, "금액 불일치"):
            self.run_invoice()
        self.assertFalse(self.grants)
        self.assertEqual(self.page.evaluate("window.clicks"), 0)

    def test_mismatched_preview_never_authorized(self):
        self.page.locator("#amount").evaluate("(el) => el.oninput = () => {preview_amount.textContent = '1 원'}")
        with self.assertRaises(provider.DeliveryBlocked):
            self.run_invoice()
        self.assertFalse(self.grants)
        self.assertEqual(self.page.evaluate("window.clicks"), 0)


class InteractiveTabTest(unittest.TestCase):
    def test_operator_input_refreshes_navigation_and_reads_live_url(self):
        from playwright.sync_api import TimeoutError
        context = Mock()
        page = Mock()
        page.url = provider.ORIGIN + "/login"  # Cached before operator input.
        page.evaluate.return_value = MERCHANTS
        context.wait_for_event.side_effect = TimeoutError("no new page")
        context.pages = [page]
        report = Mock()
        self.assertEqual(_eligible_pages(context, report), [page])
        context.wait_for_event.assert_called_once()
        page.evaluate.assert_called_once_with("window.location.href")
        self.assertIn("사업장 관리", report.call_args.args[0])

    def test_operator_detection_ignores_untrusted_urls_and_does_not_log_tokens(self):
        context = Mock()
        page = Mock()
        page.evaluate.return_value = "https://example.test/dashboard?token=SENSITIVE_TEST"
        context.pages = [page]
        report = Mock()
        self.assertEqual(_eligible_pages(context, report), [])
        self.assertNotIn("SENSITIVE_TEST", report.call_args.args[0])


class RenewedSessionTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.seed = Path(folder.name) / "seed.json"
        self.saved = Path(folder.name) / "session.json"
        self.seed.write_text(json.dumps(self.state("seed")))
        for item in (patch.object(provider, "STATE_FILE", self.seed),
                     patch.dict(os.environ, PAYSSAM_SESSION_FILE=str(self.saved))):
            item.start()
            self.addCleanup(item.stop)

    def state(self, value, domain="manager.payssam.kr"):
        return {"cookies": [{"name": "s", "value": value, "domain": domain}], "origins": []}

    def remember(self, state):
        page = Mock()
        page.context.storage_state.return_value = state
        provider._remember_session(page)

    def test_renewed_session_is_private_provider_only_and_retired_by_new_secret(self):
        state = self.state("renewed")
        state["cookies"].append({"name": "x", "value": "OTHER", "domain": "example.test"})
        self.remember(state)
        self.assertEqual(self.saved.stat().st_mode & 0o077, 0)
        self.assertNotIn("OTHER", self.saved.read_text())
        self.assertEqual(provider._saved_state(), self.state("renewed"))
        self.seed.write_text(json.dumps(self.state("new secret")))
        self.assertIsNone(provider._saved_state())

    def test_save_failure_and_corrupt_copy_are_ignored(self):
        page = Mock()
        page.context.storage_state.side_effect = RuntimeError("closed")
        provider._remember_session(page)
        self.assertFalse(self.saved.exists())
        for text in ("{", "[]", '{"seed": 1}'):
            self.saved.write_text(text)
            self.assertIsNone(provider._saved_state())

    def test_expired_renewed_copy_retries_with_secret_but_expired_secret_blocks(self):
        self.remember(self.state("renewed"))
        used = []
        playwright = MagicMock()
        browser = playwright.return_value.__enter__.return_value.chromium.launch.return_value
        browser.new_context.side_effect = lambda **kw: used.append(
            kw["storage_state"]["cookies"][0]["value"]) or MagicMock()
        expired = provider.DeliveryBlocked(provider.LOGIN_REQUIRED)
        with patch("playwright.sync_api.sync_playwright", playwright), \
                patch.object(provider, "_merchant", side_effect=expired):
            with self.assertRaises(provider.DeliveryRetryable):
                provider.check_session()
            with self.assertRaises(provider.DeliveryBlocked):
                provider.check_session()
        self.assertEqual(used, ["renewed", "seed"])


class ConfigTest(unittest.TestCase):
    def test_transport_loss_recovers_but_unknown_screen_stays_blocked(self):
        from playwright.sync_api import Error, TimeoutError
        with self.assertRaises(provider.DeliveryRetryable):
            provider._blocked_or_disconnected(Error("Target page, context or browser has been closed"), "fixture")
        with self.assertRaisesRegex(provider.DeliveryBlocked, "fixture"):
            provider._blocked_or_disconnected(TimeoutError("missing merchant"), "fixture")

    def test_missing_session_stops(self):
        with patch.dict(os.environ, {"PAYSSAM_PLAYWRIGHT_ENABLED":"1"}), patch.object(
                provider, "STATE_FILE", Path("/nonexistent/payssam-session-test")):
            self.assertFalse(provider.configured())


if __name__ == "__main__":
    unittest.main()

