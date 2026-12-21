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


# The dashboard shortens the selected merchant name; its title or tooltip
# exposes the full, verified name. Never accept an abbreviated name alone.
_SHORT_MERCHANT = re.compile(r"^" + re.escape(MERCHANT.split(" (", 1)[0]) + r"\s*(?:\.{3}|…)$")


def _at(url, expected):
    """Compare the provider origin and exact path; ignore query/fragment."""
    parsed = urlsplit(url)
    target = urlsplit(expected)
    return (parsed.scheme, parsed.netloc, parsed.path.rstrip("/")) == (
        target.scheme, target.netloc, target.path.rstrip("/"))


def _select_verified_merchant(page):
    """Select the exact full merchant from the observed management screen."""
    if not _at(page.url, MERCHANTS):
        return False
    heading = page.get_by_text("관리 사업장", exact=True).filter(visible=True)
    full = page.get_by_text(MERCHANT, exact=True).filter(visible=True)
    heading.first.wait_for(state="visible", timeout=4000)
    if heading.count() != 1:
        return False
    full.first.wait_for(state="visible", timeout=4000)
    if full.count() != 1:
        return False
    # Recheck before the click; never select from an unexpected route.
    if not _at(page.url, MERCHANTS):
        return False
    full.click(timeout=4000)
    page.wait_for_url(lambda url: _at(url, DASHBOARD), timeout=6000)
    full = page.get_by_text(MERCHANT, exact=True).filter(visible=True)
    short = page.get_by_text(_SHORT_MERCHANT).filter(visible=True)
    full.or_(short).first.wait_for(state="visible", timeout=4000)
    # The abbreviated label only corroborates a just-completed exact selection.
    # A different/multiple visible business label never counts as confirmation.
    return _at(page.url, DASHBOARD) and (full.count() + short.count() == 1)


def verify_merchant(page):
    """Validate actual merchant identity before allowing an authenticated session."""
    from playwright.sync_api import TimeoutError

    if _at(page.url, MERCHANTS):
        return _select_verified_merchant(page)
    if not _at(page.url, DASHBOARD):
        return False

    full = page.get_by_text(MERCHANT, exact=True).filter(visible=True)
    shortened = page.get_by_text(_SHORT_MERCHANT).filter(visible=True)
    full.or_(shortened).first.wait_for(state="visible")
    if full.count() == 1 and shortened.count() == 0:
        return True
    if full.count() or shortened.count() != 1:
        return False

    # Match only the exact name attached to the shortened label itself.
    if any(shortened.get_attribute(attr) == MERCHANT for attr in ("title", "aria-label")):
        return True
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
    if not _at(page.url, DASHBOARD):
        return False
    page.goto(MERCHANTS, wait_until="domcontentloaded", timeout=6000)
    return _select_verified_merchant(page)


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
            input("결제선생에 직접 로그인하고 카카오톡 2차 인증을 완료한 뒤 Enter를 누르세요: ")
            try:
                matches = verify_merchant(page)
            except Error:
                # Preserve prior credentials and never print provider browser errors.
                matches = False
            if not matches:
                raise SystemExit("사업장 로그인 확인 실패. 이전 연결 정보를 교체하지 않습니다.")
            state = context.storage_state()
            # Save only authentication state belonging to the payment provider.
            state = {
                "cookies": [cookie for cookie in state["cookies"] if
                            cookie["domain"].lstrip(".") in ("payssam.kr", "manager.payssam.kr")],
                "origins": [origin for origin in state["origins"] if origin["origin"] == ORIGIN],
            }
            if not (state["cookies"] or state["origins"]):
                raise SystemExit("인증 상태를 저장할 수 없습니다. 기존 연결을 유지합니다.")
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

