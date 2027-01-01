"""Opt-in, single-invoice browser delivery via the official Payssam manager UI.

No password or verification-code handling. An operator signs in directly to
Payssam and supplies a private Playwright storage-state secret. Never log DOM,
screenshots, storage state, contact details, or exceptions from the browser.
"""
from contextlib import contextmanager
import hashlib
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.parse import urlsplit

from scripts.payssam_browser_login import (
    DASHBOARD, MERCHANT, MERCHANTS, ORIGIN, _at, _same_origin, _screen, expired_dialog, provider_host, similar_labels, verify_merchant)

STATE_FILE = Path("/etc/secrets/payssam-browser.json")
_CONFIRM = re.compile(r"^1건의 청구서를\s*발송하시겠습니까\?$")
_TOTAL = re.compile(r"^내 관리 사업장\s*([0-9]{1,3})$")
_SUCCESS = re.compile(r"^청구서를\s*발송했습니다\.$")
# The 512MB service shares its memory with this browser. Skip what an invoice never
# needs: images, the chat and tracking widgets, and a process per embedded site.
_LIGHT_BROWSER = [
    "--blink-settings=imagesEnabled=false", "--renderer-process-limit=1",
    "--disable-site-isolation-trials", "--disable-gpu", "--disable-dev-shm-usage",
    "--host-resolver-rules=" + ", ".join(f"MAP {host} ~NOTFOUND" for host in (
        "channel.io", "*.channel.io", "*.google-analytics.com", "*.googletagmanager.com",
        "*.doubleclick.net", "*.facebook.net")),
]
LOGIN_REQUIRED = "결제선생 로그인이 만료되었습니다. 결제선생 로그인을 다시 연결해 주세요."
MERCHANT_UNCONFIRMED = "결제선생 사업장 확인 화면이 예상과 다릅니다."
# The phone sends from the same prepaid balance, so it cannot recover this one.
NO_POINTS = "결제선생 발송 가능 건수가 부족합니다."
_LAYOUT_CHANGED = "결제선생 화면 구성이 달라 발송을 중단했습니다."

# Covers the largest purchase: twelve passes of every length in one order.
MAX_AMOUNT = 2_000_000


class DeliveryBlocked(Exception):
    """A safe-to-display fixed reason; never use raw provider errors."""


class DeliveryRetryable(Exception):
    """A known temporary pre-send problem, safe to retry only before authorization."""


class MerchantStalled(DeliveryRetryable):
    """The business check stopped midway. The message names the fixed-text step.

    The provider shows an empty business list until its data arrives, so every
    worker may retry before authorization. The idle login check reports it.
    """
    missing = False


def _transport_error(exc):
    from playwright.sync_api import Error
    return isinstance(exc, Error) and any(code in str(exc) for code in (
        'net::ERR_CONNECTION_RESET', 'net::ERR_CONNECTION_CLOSED',
        'net::ERR_CONNECTION_TIMED_OUT', 'net::ERR_TIMED_OUT',
        'net::ERR_NETWORK_CHANGED', 'net::ERR_INTERNET_DISCONNECTED',
        'net::ERR_NAME_NOT_RESOLVED', 'net::ERR_CONNECTION_REFUSED',
        'Target page, context or browser has been closed', 'Browser closed',
        'Connection closed while reading from driver'))


def transient_browser_error(exc):
    from playwright.sync_api import TimeoutError
    return isinstance(exc, TimeoutError) or _transport_error(exc)


def _blocked_or_disconnected(exc, reason):
    # A missing merchant/confirmation screen is a terminal validation error.
    # A known crashed driver is instead a recoverable pre-grant failure.
    if _transport_error(exc):
        raise DeliveryRetryable('결제선생 브라우저 연결이 끊겼습니다.') from None
    raise DeliveryBlocked(reason) from None


def requested():
    return os.environ.get("PAYSSAM_PLAYWRIGHT_ENABLED") == "1"


def void_requested():
    # Allow a Galaxy sender to use the same server browser for cancellations.
    return os.environ.get('PAYSSAM_VOID_ENABLED', '1' if requested() else '0') == '1'


def payment_requested():
    """A Galaxy sender can also opt into the server's read-only payment checks."""
    return os.environ.get('PAYSSAM_PAYMENT_ENABLED', '1' if requested() else '0') == '1'


def _session_file():
    """Private, disposable copy of the latest session; unset outside the worker."""
    value = os.environ.get("PAYSSAM_SESSION_FILE")
    return Path(value) if value else None


def _seed():
    """Identify the operator's secret, so replacing it retires any saved copy."""
    return hashlib.sha256(STATE_FILE.read_bytes()).hexdigest()


def _saved_state():
    path = _session_file()
    if not path:
        return None
    try:
        saved = json.loads(path.read_text(encoding="utf-8"))
        return _clean(saved["state"]) if saved["seed"] == _seed() else None
    except (OSError, ValueError, TypeError, KeyError):
        return None


def _remember_session(page):
    """Keep provider-renewed cookies. Best effort: never affects a delivery."""
    try:
        if _session_file():
            save_session(page.context.storage_state())
    except Exception:
        pass  # Never log browser or session details.


def save_session(data):
    """Replace the private copy with provider state only, readable by this account."""
    path, temp, state = _session_file(), None, _clean(data)
    if not (path and state):
        raise ValueError("No session to keep.")
    try:
        # mkstemp creates the file readable by this account only.
        fd, temp = tempfile.mkstemp(prefix=path.name, dir=path.parent)
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            json.dump({"seed": _seed(), "state": state}, output)
        os.replace(temp, path)
        temp = None
    finally:
        if temp:
            Path(temp).unlink(missing_ok=True)


def _forget_session(expired):
    # The teacher may have signed in again while this browser was still failing.
    path = _session_file()
    if path and _saved_state() == expired:
        path.unlink(missing_ok=True)


def memory_available():
    """On the shared service, refuse a launch when headroom is insufficient."""
    try:
        maximum = Path("/sys/fs/cgroup/memory.max").read_text().strip()
        current = int(Path("/sys/fs/cgroup/memory.current").read_text())
        return maximum == "max" or int(maximum) - current >= 300 * 1024 * 1024
    except (OSError, ValueError):
        return True


def _state():
    # A missing/invalid state is a configuration failure, not a login attempt.
    try:
        raw = STATE_FILE.read_text(encoding="utf-8")
        return _clean(json.loads(raw)) if len(raw) <= 1_000_000 else None
    except (OSError, ValueError):
        return None


def _clean(data):
    try:
        if not isinstance(data, dict):
            return None
        if not isinstance(data.get("cookies"), list) or not isinstance(data.get("origins"), list):
            return None
        # Retain only manager-site session data, never unrelated browser sessions.
        cookies = [x for x in data["cookies"] if isinstance(x, dict) and
                   provider_host(x.get("domain"))]
        origins = [x for x in data["origins"] if isinstance(x, dict) and x.get("origin") == ORIGIN]
        if not (cookies or origins):
            return None
        return {"cookies": cookies, "origins": origins}
    except (TypeError, AttributeError):
        return None


def configured():
    if not requested() or not _state():
        return False
    try:
        import importlib.util
        return importlib.util.find_spec("playwright") is not None
    except (ValueError, ImportError):
        return False


def _digits(value):
    return re.sub(r"[^0-9]", "", value)


def _layout_reason(page, step, count=None):
    # The notification identifies a fixed stage, never rendered customer data.
    suffix = f" · 일치 {count}개" if count is not None else ""
    return f"{_LAYOUT_CHANGED} (단계: {step} · 화면 {_screen(page.url)}{suffix})"


def _require_active(page):
    if _signed_out(page):
        raise DeliveryBlocked(LOGIN_REQUIRED)
    if not _same_origin(page.url):
        raise DeliveryBlocked("결제선생 외부 화면으로 이동해 발송을 중단했습니다.")


def _unique_visible(locator, step, *, timeout=4000):
    """Wait for a rendered control, then reject ambiguity instead of guessing."""
    page = locator.page
    visible = locator.filter(visible=True)
    try:
        _require_active(page)
        visible.or_(expired_dialog(page)).first.wait_for(state="visible", timeout=timeout)
        _require_active(page)
        count = visible.count()
    except DeliveryBlocked:
        raise
    except Exception as exc:
        if _signed_out(page):
            raise DeliveryBlocked(LOGIN_REQUIRED) from None
        from playwright.sync_api import TimeoutError
        _blocked_or_disconnected(exc, _layout_reason(page, step, 0 if isinstance(exc, TimeoutError) else None))
    if count != 1:
        raise DeliveryBlocked(_layout_reason(page, step, count))
    return visible


def _signed_out(page):
    # An expired session may stay on a manager screen until the operator
    # acknowledges its modal. Do not classify that as a layout mismatch.
    from playwright.sync_api import Error
    try:
        url = page.evaluate("window.location.href")
        return _at(url, ORIGIN) or (_same_origin(url) and bool(expired_dialog(page).count()))
    except Error:
        return _at(page.url, ORIGIN)


def _compose_control(page):
    """Prefer the one exact actionable navigation control to decorative text."""
    # A dashboard heading and the navigation button can share the same label.
    # The observed original UI also used plain text, so retain unique legacy
    # markup. Multiple actual controls are ambiguous and never clicked.
    text = page.get_by_text("청구서 발송", exact=True).filter(visible=True)
    # A heading can appear before the actionable control. Never rely on a
    # heading or its child span as the unique legacy text match.
    headings = "h1,h2,h3,h4,h5,h6,[role=heading]"
    legacy = text.and_(page.locator(":not(" + headings + ",:is(" + headings + ") *)"))
    actions = page.get_by_role("button", name="청구서 발송", exact=True).or_(
        page.get_by_role("link", name="청구서 발송", exact=True)).filter(visible=True)
    try:
        legacy.or_(actions).or_(expired_dialog(page)).first.wait_for(state="visible", timeout=12_000)
    except Exception as exc:
        if _signed_out(page):
            raise DeliveryBlocked(LOGIN_REQUIRED) from None
        _blocked_or_disconnected(exc, _layout_reason(page, "청구서 발송 진입"))
    _require_active(page)
    return _unique_visible(actions if actions.count() else legacy, "청구서 발송 진입")


class _DataProblems:
    """Refused or failed provider data requests, as host labels and codes only."""

    def __init__(self, page):
        self.page, self.found, self.refused = page, [], False

    def _add(self, request, outcome):
        host = urlsplit(request.url).hostname
        if request.resource_type in ('xhr', 'fetch') and provider_host(host):
            label = f"{host.split('.')[0][:20]} {outcome}"
            self.refused = self.refused or outcome in (401, 403)
            if label not in self.found and len(self.found) < 3:
                self.found.append(label)

    def _response(self, response):
        if response.status >= 400:
            self._add(response.request, response.status)

    def _failed(self, request):
        # Leaving a page cancels its requests; that is not a provider failure.
        if 'ERR_ABORTED' not in (request.failure or ''):
            self._add(request, '연결 실패')

    def __enter__(self):
        self.page.on('response', self._response)
        self.page.on('requestfailed', self._failed)
        return self

    def __exit__(self, *_exc):
        self.page.remove_listener('response', self._response)
        self.page.remove_listener('requestfailed', self._failed)

    def __str__(self):
        return ', '.join(self.found) or '오류 없음'


def _stalled_step(page, stages, exc, problems):
    """Fixed text, a screen path and match counts only; never page content."""
    from playwright.sync_api import Error, TimeoutError
    kind = '시간 초과' if isinstance(exc, TimeoutError) else '화면 이동 또는 조작 오류'
    message = f"{MERCHANT_UNCONFIRMED} (멈춘 단계: {stages[-1] if stages else '시작'} · {kind}"
    try:
        titles, names = similar_labels(page)
        message += f" · 화면 {_screen(page.url)} · 비슷한 제목/사업장명 {titles}/{names}개"
        total = page.get_by_text(_TOTAL).filter(visible=True)
        if total.count():
            message += f" · 표시된 사업장 수 {_TOTAL.match(total.first.inner_text().strip()).group(1)}"
    except (Error, AttributeError):
        pass  # The page may still be moving. The step alone remains useful.
    return f"{message} · 데이터 요청 {problems}"[:198] + ')'


def _merchant(page):
    if _signed_out(page) or not (_at(page.url, DASHBOARD) or _at(page.url, MERCHANTS)):
        raise DeliveryBlocked(LOGIN_REQUIRED)
    stages, problems = [], _DataProblems(page)
    try:
        with problems:
            verified = verify_merchant(page, report=stages.append)
    except Exception as exc:
        if not _transport_error(exc) and _signed_out(page):
            raise DeliveryBlocked(LOGIN_REQUIRED) from None
        if _transport_error(exc):
            raise
        if problems.refused:
            # The page opens but its data does not: only a new login can help.
            raise DeliveryBlocked(f"{LOGIN_REQUIRED} (데이터 요청 {problems})") from None
        stalled = MerchantStalled(_stalled_step(page, stages, exc, problems))
        stalled.missing = bool(stages) and stages[-1] == "전체 사업장명 일치: 0개"
        raise stalled from None
    if _signed_out(page):
        raise DeliveryBlocked(LOGIN_REQUIRED)
    if not verified:
        # Stages are fixed text and match counts, never page content.
        raise DeliveryBlocked(f"{MERCHANT_UNCONFIRMED} (마지막 단계: {stages[-1]})" if stages
                              else MERCHANT_UNCONFIRMED)
    # Saved before any final click, so it can never delay a delivery result.
    _remember_session(page)


def _check_form(page, name, phone, item, amount):
    fields = {"#name": (name, "이름"), "#phone": (phone, "연락처"),
              "#reason": (item, "품목"), "#amount": (str(amount), "금액")}
    for selector, (expected, label) in fields.items():
        value = _unique_visible(page.locator(selector), f"{label} 재확인").input_value()
        if selector in ("#phone", "#amount"):
            value = _digits(value)
        if value != expected:
            raise DeliveryBlocked({
                "#phone": "청구서 연락처 불일치로 발송을 중단했습니다.",
                "#amount": "청구서 금액 불일치로 발송을 중단했습니다.",
                "#name": "청구서 이름 불일치로 발송을 중단했습니다.",
                "#reason": "청구서 품목 불일치로 발송을 중단했습니다.",
            }[selector])
    rows = page.get_by_role("table").get_by_role("row")
    # The real preview labels its rows with <th>, which is a row header, not a cell.
    def labelled(text):
        return rows.filter(has=page.locator("th, td").filter(has_text=re.compile(rf"^\s*{text}\s*$")))
    item_row, amount_row = labelled("품목"), labelled("금액")
    if not _unique_visible(item_row, "미리보기 품목 행").get_by_role("cell", name=item, exact=True).is_visible():
        raise DeliveryBlocked("청구서 미리보기 품목이 일치하지 않습니다.")
    if _digits(_unique_visible(amount_row, "미리보기 금액 행").inner_text()) != str(amount):
        raise DeliveryBlocked("청구서 미리보기 금액이 일치하지 않습니다.")


def _fill_and_confirm(page, name, phone, item, amount, capacity, authorize):
    """Use only the observed UI. The final click is behind the durable grant."""
    try:
        _merchant(page)
    except DeliveryBlocked:
        raise
    except MerchantStalled as exc:
        if exc.missing:
            # A loaded list without this business will not change on a retry.
            raise DeliveryBlocked(str(exc)) from None
        raise
    except Exception as exc:
        _blocked_or_disconnected(exc, "결제선생 로그인 또는 사업장 연결 확인이 필요합니다.")
    if not (isinstance(name, str) and 1 <= len(name) <= 15 and name.isprintable()
            and isinstance(phone, str) and re.fullmatch(r"010[0-9]{8}", phone)
            and isinstance(item, str) and 1 <= len(item) <= 100 and item.isprintable()
            and isinstance(amount, int) and 0 < amount <= MAX_AMOUNT):
        raise DeliveryBlocked("청구서 정보가 올바르지 않습니다.")

    # Fill only the verified provider's known fields, allowing delayed rendering.
    _compose_control(page).click()
    for selector, value, label in (("#name", name, "이름"), ("#phone", phone, "연락처"),
                                  ("#reason", item, "품목"), ("#amount", str(amount), "금액")):
        _unique_visible(page.locator(selector), f"{label} 입력").fill(value)
    # Trigger blur and re-read the actual rendered fields and preview.
    _unique_visible(page.locator("#reason"), "품목 입력").focus()
    _check_form(page, name, phone, item, amount)
    # The provider exposes the number of invoices supported by its balance.
    available = _unique_visible(page.get_by_text("발송 가능 건수", exact=True), "발송 가능 건수").locator("..")
    match = re.search(r"([0-9,]+)\s*건", available.inner_text())
    if not match:
        raise DeliveryBlocked("결제선생 발송 가능 건수를 확인할 수 없습니다.")
    count = int(match.group(1).replace(",", ""))
    if not capacity(count <= 10):
        raise DeliveryBlocked("청구서 주문 상태가 변경되었습니다.")
    if count < 1:
        raise DeliveryBlocked(NO_POINTS)
    # The live manager has an image with alt="icon" inside this button:
    # its accessible name is "icon 발송하기", while its exact rendered text is
    # "발송하기". Match the button's visible text, not a partial accessible
    # name (which might also match "예약 발송하기" or another action).
    send_button = page.get_by_role("button").filter(has_text=re.compile(r"^\s*발송하기\s*$"))
    button = _unique_visible(send_button, "발송하기 버튼")
    if not button.is_enabled():
        raise DeliveryBlocked("청구서 발송 버튼이 비활성 상태입니다.")
    button.click()
    try:
        _unique_visible(page.get_by_role("heading", name=_CONFIRM), "청구서 최종 확인 제목")
    except DeliveryRetryable:
        raise
    except DeliveryBlocked as exc:
        if str(exc) == LOGIN_REQUIRED:
            raise
        raise DeliveryBlocked("청구서 1건 최종 확인 화면을 확인할 수 없습니다. " + str(exc)) from None
    final = _unique_visible(page.get_by_role("button", name="발송", exact=True), "최종 발송 버튼")
    if not final.is_enabled():
        raise DeliveryBlocked("청구서 최종 확인 화면을 확인할 수 없습니다.")
    # The source-of-truth database transaction revalidates the order, owner,
    # amount, phone and cancellation, then records 'sending' before this click.
    _require_active(page)
    if not authorize():
        raise DeliveryBlocked("청구서 주문 상태가 변경되었습니다.")
    final.click()
    try:
        page.get_by_role("heading", name=_SUCCESS).wait_for(state="visible")
    except Exception:
        raise DeliveryBlocked("청구서 발송 결과를 확인할 수 없습니다.") from None
    # A closed modal, an HTTP success or an unknown message is NOT a receipt.
    receipt = _unique_visible(page.get_by_text("발송한 청구서", exact=True), "발송 완료 건수").locator("..")
    spent = _unique_visible(page.get_by_text("소진된 쌤포인트", exact=True), "소진된 쌤포인트").locator("..")
    if not re.fullmatch(r"발송한 청구서\s*1\s*건", receipt.inner_text().strip()) or not re.search(
            r"소진된 쌤포인트\s*[0-9,]+\s*P", spent.inner_text()):
        raise DeliveryBlocked("청구서 발송 결과를 확인할 수 없습니다.")
    return True


def send_invoice(name, phone, item, amount, *, authorize, capacity):
    with manager_page(verify=False) as page:
        # _fill_and_confirm performs its own verification before entering data.
        return _fill_and_confirm(page, name, phone, item, amount, capacity, authorize)


@contextmanager
def manager_page(*, verify=True):
    seed = _state()
    if not seed:
        raise DeliveryBlocked("결제선생 로그인 연결이 필요합니다.")
    saved = _saved_state()
    state = saved or seed
    if not memory_available():
        raise DeliveryRetryable("서버 메모리 여유가 부족합니다.")
    from playwright.sync_api import sync_playwright
    # Only start a browser while a queue job is leased; always release it.
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(headless=True, timeout=15_000, args=_LIGHT_BROWSER)
        try:
            context = browser.new_context(storage_state=state, viewport={"width": 1366, "height": 900},
                                          accept_downloads=False)
            try:
                page = context.new_page()
                page.set_default_timeout(8_000)
                try:
                    page.goto(DASHBOARD, wait_until="domcontentloaded", timeout=20_000)
                except Exception as exc:
                    if transient_browser_error(exc):
                        raise DeliveryRetryable("결제선생 접속에 일시적인 오류가 발생했습니다.") from None
                    raise
                try:
                    if verify:
                        _merchant(page)
                    yield page
                except DeliveryBlocked as exc:
                    # Login is only checked before a final grant. Retry once from
                    # the operator's own secret if the renewed copy has expired.
                    if saved and str(exc).startswith(LOGIN_REQUIRED):
                        _forget_session(saved)
                        raise DeliveryRetryable(LOGIN_REQUIRED) from None
                    raise
            finally:
                context.close()
        finally:
            browser.close()


def check_session():
    """Open the dashboard, verify the merchant and renew the session. Sends nothing."""
    try:
        with manager_page():
            return True
    except MerchantStalled as exc:
        # An order would stop at this same step, so this is not an outage.
        raise DeliveryBlocked(str(exc)) from None
