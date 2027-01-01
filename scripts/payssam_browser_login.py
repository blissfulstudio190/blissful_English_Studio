"""Operator-only manual login. Run on a trusted desktop; no credentials printed."""
import json
import os
import re
from pathlib import Path
from urllib.parse import urlsplit

ORIGIN = "https://manager.payssam.kr"
MERCHANT = "블리스풀 영어 스튜디오 (Blissful Studio)"
DASHBOARD = ORIGIN + "/dashboard"
MERCHANTS = ORIGIN + "/myinfo/merchants"

# The manager can display this modal without immediately redirecting to login.
_SESSION_EXPIRED = "로그인 유효기간이 만료되었습니다. 다시 로그인 해주세요."


def expired_dialog(page):
    return page.get_by_text(_SESSION_EXPIRED, exact=True).filter(visible=True)


# The dashboard shortens the selected merchant name; its title or tooltip
# exposes the full, verified name. Never accept an abbreviated name alone.
_SHORT_MERCHANT = re.compile(r"^" + re.escape(MERCHANT.split(" (", 1)[0]) + r"\s*(?:\.{3}|…)$")


def _at(url, expected):
    """Compare the provider origin and exact path; ignore query/fragment."""
    parsed = urlsplit(url)
    target = urlsplit(expected)
    return (parsed.scheme, parsed.netloc, parsed.path.rstrip("/")) == (
        target.scheme, target.netloc, target.path.rstrip("/"))


def _same_origin(url):
    parsed, target = urlsplit(url), urlsplit(ORIGIN)
    return (parsed.scheme, parsed.netloc) == (target.scheme, target.netloc)


def _screen(url):
    """Name a provider screen without its query, fragment or identifiers."""
    if not _same_origin(url):
        return "외부 화면"
    parts = [part for part in urlsplit(url).path.split("/") if re.fullmatch(r"[A-Za-z-]{1,24}", part)]
    return "/" + "/".join(parts[:3])


def similar_labels(page):
    """Count near matches, to tell renamed text from a missing list. Never selects."""
    return tuple(page.get_by_text(text).filter(visible=True).count()
                 for text in ("관리 사업장", MERCHANT.split(" (", 1)[0]))


def _card_after_heading(headings, names):
    """Return the one exact business name listed below the management heading.

    A menu, header or profile area may repeat the heading or the selected name.
    Two names below the heading are two cards, so the choice stays ambiguous.
    """
    if not headings.count():
        return None
    title = headings.last.element_handle()
    below = [index for index in range(names.count()) if names.nth(index).evaluate(
        "(name, title) => !!(title.compareDocumentPosition(name) & Node.DOCUMENT_POSITION_FOLLOWING)", title)]
    return names.nth(below[0]) if len(below) == 1 else None


def provider_host(host):
    """The manager site and the provider's own subdomains, such as its data service."""
    host = (host or "").lstrip(".").lower()
    return host == "payssam.kr" or host.endswith(".payssam.kr")


def provider_state(state):
    """Keep only authentication state belonging to the payment provider."""
    return {
        "cookies": [cookie for cookie in state["cookies"] if provider_host(cookie["domain"])],
        "origins": [origin for origin in state["origins"] if origin["origin"] == ORIGIN],
    }


def _select_verified_merchant(page, report):
    """Select the exact full merchant from the observed management screen."""
    from playwright.sync_api import TimeoutError
    if not _at(page.url, MERCHANTS):
        return False
    heading = page.get_by_text("관리 사업장", exact=True).filter(visible=True)
    full = page.get_by_text(MERCHANT, exact=True).filter(visible=True)
    expired = expired_dialog(page)
    report("사업장 관리 화면 확인")
    try:
        # The page says no business is registered until its list arrives.
        heading.or_(expired).first.wait_for(state="visible", timeout=10_000)
    except TimeoutError:
        report("사업장 목록을 새로고침한 뒤 확인")
        page.reload(wait_until="domcontentloaded", timeout=8000)
        heading.or_(expired).first.wait_for(state="visible", timeout=6000)
    if expired.count():
        report("로그인 만료 팝업 확인")
        return False
    report(f"관리 사업장 제목 일치: {heading.count()}개")
    try:
        full.or_(expired).first.wait_for(state="visible", timeout=6000)
    finally:
        report(f"전체 사업장명 일치: {full.count()}개")
    if expired.count():
        report("로그인 만료 팝업 확인")
        return False
    card = _card_after_heading(heading, full)
    # Recheck before the click; never select from an unexpected route.
    if card is None or not _at(page.url, MERCHANTS):
        return False
    report("확인된 사업장 카드 선택")
    card.click(timeout=4000)
    page.wait_for_url(lambda url: _at(url, DASHBOARD), timeout=6000)
    full = page.get_by_text(MERCHANT, exact=True).filter(visible=True)
    short = page.get_by_text(_SHORT_MERCHANT).filter(visible=True)
    report("대시보드 이동 확인")
    try:
        full.or_(short).first.wait_for(state="visible", timeout=6000)
    finally:
        report(f"대시보드 전체명/축약명 일치: {full.count()}/{short.count()}개")
    # The abbreviated label only corroborates a just-completed exact selection.
    # The dashboard may repeat it; a different business label never counts.
    return not expired_dialog(page).count() and _at(page.url, DASHBOARD) and (full.count() + short.count() >= 1)


def _live_url(page):
    """Read the live address, once more if a redirect interrupted the first read."""
    from playwright.sync_api import Error
    try:
        return page.evaluate("window.location.href")
    except Error:
        page.wait_for_load_state("domcontentloaded", timeout=6000)
        return page.evaluate("window.location.href")


def verify_merchant(page, report=lambda _message: None):
    """Validate actual merchant identity before allowing an authenticated session."""
    from playwright.sync_api import TimeoutError

    current_url = _live_url(page)
    expired = expired_dialog(page)
    if expired.count():
        report("로그인 만료 팝업 확인")
        return False
    if _at(current_url, MERCHANTS):
        return _select_verified_merchant(page, report)
    if not _at(current_url, DASHBOARD):
        report("로그인된 대시보드 또는 사업장 관리 화면이 아닙니다.")
        return False

    full = page.get_by_text(MERCHANT, exact=True).filter(visible=True)
    shortened = page.get_by_text(_SHORT_MERCHANT).filter(visible=True)
    report("대시보드 확인")
    try:
        full.or_(shortened).or_(expired).first.wait_for(state="visible", timeout=2500)
    except TimeoutError:
        pass
    if expired.count():
        report("로그인 만료 팝업 확인")
        return False
    report(f"대시보드 전체명/축약명 일치: {full.count()}/{shortened.count()}개")
    # The page may have left for the business list while waiting. A name listed
    # there is not a selected business, so only a live dashboard counts.
    on_dashboard = _at(_live_url(page), DASHBOARD)
    if on_dashboard and full.count() >= 1 and shortened.count() == 0:
        return True

    if on_dashboard and full.count() == 0 and shortened.count() == 1:
        # Match only the exact name attached to the label. An explicitly
        # contradictory full merchant title must never authorize an invoice.
        attributes = [shortened.get_attribute(attr) for attr in ("title", "aria-label")]
        if MERCHANT in attributes:
            return True
        if any(value and value.startswith(MERCHANT.split(" (", 1)[0] + " (")
               and value != MERCHANT for value in attributes):
            report("사업장 전체명 불일치")
            return False
        try:
            shortened.hover(timeout=2500)
            full.first.wait_for(state="visible", timeout=2500)
            if full.count() == 1 and _at(page.url, DASHBOARD):
                return True
        except TimeoutError:
            pass

    # The real sidebar truncates the name even in its dropdown and may expose
    # no tooltip. The operator verified this exact same-origin management route
    # displays the full name, and choosing its card returns to the dashboard.
    # A session without a selected business may also leave the dashboard itself.
    current_url = _live_url(page)
    if _at(current_url, MERCHANTS):
        report("대시보드에서 사업장 관리 화면으로 이동됨")
        page.wait_for_url(lambda url: _at(url, MERCHANTS), timeout=6000)
        return _select_verified_merchant(page, report)
    if not _at(current_url, DASHBOARD):
        report("대시보드에서 다른 화면으로 이동됨: " + _screen(current_url))
        if _at(current_url, ORIGIN) or not _same_origin(current_url):
            return False
    report("정확한 전체 이름을 확인하기 위해 사업장 관리 화면으로 이동")
    page.goto(MERCHANTS, wait_until="domcontentloaded", timeout=8000)
    return _select_verified_merchant(page, report)


def _eligible_pages(context, report=lambda _message: None):
    """Refresh Playwright's event queue after the blocking operator input."""
    from playwright.sync_api import Error, TimeoutError

    # While Python input() blocks, the sync Playwright dispatcher does not
    # process navigation/new-tab events. Let it run before enumerating tabs.
    try:
        context.wait_for_event("page", timeout=300)
    except TimeoutError:
        pass
    candidates = list(context.pages)
    eligible = []
    statuses = []
    for candidate in candidates:
        try:
            # Read the LIVE URL instead of relying on the cached page.url.
            # Never print actual URLs (query strings can contain auth data).
            url = candidate.evaluate("window.location.href")
        except Error:
            statuses.append("읽기 실패")
            continue
        if _at(url, MERCHANTS):
            eligible.append(candidate)
            statuses.append("사업장 관리")
        elif _at(url, DASHBOARD):
            eligible.append(candidate)
            statuses.append("대시보드")
        elif urlsplit(url).netloc == urlsplit(ORIGIN).netloc:
            statuses.append("결제선생 기타 화면")
        else:
            statuses.append("기타 화면")
    report(f"자동화 브라우저 탭 {len(candidates)}개: " + ", ".join(statuses))
    return eligible


def _state_works(browser, state):
    """Open a clean browser with only the saved state, exactly as the server does."""
    from playwright.sync_api import Error
    context = browser.new_context(storage_state=state)
    try:
        page = context.new_page()
        page.goto(DASHBOARD, wait_until="domcontentloaded", timeout=20_000)
        return verify_merchant(page, report=lambda message: print("[저장본 확인] " + message))
    except Error as exc:
        print("[저장본 확인 실패] " + type(exc).__name__)
        return False
    finally:
        context.close()


def main():
    from playwright.sync_api import Error, sync_playwright

    directory = Path.home() / ".config" / "blissful-private"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    directory.chmod(0o700)
    destination = directory / "payssam-browser.json"
    with sync_playwright() as runtime:
        browser = runtime.chromium.launch(headless=False)
        try:
            context = browser.new_context()
            page = context.new_page()
            page.goto(ORIGIN)
            print("로그인과 카카오 인증을 마친 뒤 '내 관리 사업장' 화면을 열어 주세요.")
            print("주소: " + MERCHANTS)
            while True:
                answer = input("사업장 카드가 보이면 Enter (종료: q): ").strip().lower()
                if answer == "q":
                    raise SystemExit("인증 저장을 취소했습니다. 이전 연결을 유지합니다.")
                eligible = _eligible_pages(context, report=lambda message: print("[확인] " + message))
                if len(eligible) != 1:
                    print(f"인증된 사업장 화면: {len(eligible)}개. 스크립트가 새로 연 브라우저에서 올바른 화면 하나만 열어 주세요.")
                    continue
                page = eligible[0]
                try:
                    matches = verify_merchant(page, report=lambda message: print("[확인] " + message))
                except Error as exc:
                    # Print only the exception type, not raw browser errors or credentials.
                    print("[확인 실패] " + type(exc).__name__)
                    matches = False
                if matches:
                    break
                print("사업장 로그인 확인 실패. 이전 연결을 유지합니다. 브라우저는 열린 상태입니다.")
                print("내 관리 사업장 화면을 다시 열어 확인하거나 q로 종료하세요.")
            state = provider_state(context.storage_state())
            if not (state["cookies"] or state["origins"]):
                raise SystemExit("인증 상태를 저장할 수 없습니다. 기존 연결을 유지합니다.")
            if not _state_works(browser, state):
                raise SystemExit("저장본만으로는 사업장을 열 수 없습니다. 파일을 만들지 않았습니다. "
                                 "위의 [저장본 확인] 내용을 개발자에게 전달해 주세요.")
            temp = directory / "payssam-browser.tmp"
            fd = os.open(temp, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as output:
                    json.dump(state, output)
                os.replace(temp, destination)
            finally:
                if temp.exists():
                    temp.unlink()
        finally:
            browser.close()
    print("비공개 세션 파일 생성:", destination)
    print("Render Secret Files에서 payssam-browser.json으로 등록하세요. 파일 내용을 채팅, GitHub, 로그에 공유하지 마세요.")


if __name__ == "__main__":
    main()

