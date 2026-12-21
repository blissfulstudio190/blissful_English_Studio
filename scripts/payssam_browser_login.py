"""Operator-only manual login. Run on a trusted desktop; no credentials printed."""
import json
import os
import re
from pathlib import Path

ORIGIN = "https://manager.payssam.kr"
MERCHANT = "블리스풀 영어 스튜디오 (Blissful Studio)"


# The dashboard shortens the selected merchant name; its title or tooltip
# exposes the full, verified name. Never accept an abbreviated name alone.
_SHORT_MERCHANT = re.compile(r"^" + re.escape(MERCHANT.split(" (", 1)[0]) + r"\s*(?:\.{3}|…)$")


def verify_merchant(page):
    """Validate the dashboard and the complete merchant identity, not the ellipse."""
    if page.url.split("?", 1)[0].rstrip("/") != ORIGIN + "/dashboard":
        return False
    full = page.get_by_text(MERCHANT, exact=True).filter(visible=True)
    shortened = page.get_by_text(_SHORT_MERCHANT).filter(visible=True)
    full.or_(shortened).first.wait_for(state="visible")
    if full.count():
        return True
    if shortened.count() != 1:
        return False
    # Only the merchant label itself can supply the full native title.
    if shortened.get_attribute("title") == MERCHANT:
        return True
    shortened.hover()
    # A custom tooltip becomes visible on hover; a native title was checked above.
    full.first.wait_for(state="visible", timeout=2500)
    return bool(full.count())


def main():
    from playwright.sync_api import TimeoutError, sync_playwright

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
            except TimeoutError:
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
