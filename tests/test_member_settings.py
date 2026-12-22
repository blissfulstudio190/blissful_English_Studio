"""Exercise the signed-in profile with synthetic responses and the real script bundles."""
from datetime import date
from pathlib import Path
import os
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, expect

from studio_assets import public_scripts, startup_shell
from studio_shortcut_icons import studio_footer_wordmark_png, studio_footer_wordmark_webp


class MemberSettings(unittest.TestCase):
    def test_sibling_tabs_deep_links_populated_controls_and_reflow(self):
        shell = startup_shell(date(2026, 12, 22), (), 'student')
        assets = {f'/studio-assets/{key}-{digest}.js': body
                  for key, (digest, body, _) in public_scripts().items()}
        responses = {
            '/api/config': dict(business=[]),
            '/api/student/me': dict(teacher=False, student=dict(
                id='sample', name='Sample', email='sample@example.invalid', verified=True)),
            '/api/student/passes': dict(orders=[]),
        }
        def serve(route):
            url = urlsplit(route.request.url)
            if url.hostname != 'studio.test':
                return route.abort()
            if url.path == '/':
                return route.fulfill(body=shell,content_type='text/html; charset=utf-8')
            if url.path=='/blissful-footer-wordmark.webp':
                return route.fulfill(content_type='image/webp',body=studio_footer_wordmark_webp())
            if url.path=='/blissful-footer-wordmark.png':
                return route.fulfill(content_type='image/png',body=studio_footer_wordmark_png())
            if url.path in assets:
                return route.fulfill(body=assets[url.path],content_type='application/javascript')
            if url.path.startswith('/api/'):
                return route.fulfill(json=responses.get(url.path,dict(
                    items=[],records=[],orders=[],messages=[],notifications=[])))
            return route.fulfill(status=204)

        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page(service_workers='block')
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.route('**/*',serve)
            page.set_default_timeout(45000)
            page.goto('https://studio.test/?page=profile&tab=learning',wait_until='domcontentloaded')
            tabs = page.locator('#profile [data-profile-submenu=settings]')
            expect(tabs.locator('button:visible')).to_have_text(['개인정보','읽기 음성','학습 팝업','알림'])
            expect(page.locator('#profileStudyNoticeSettings')).to_be_visible()
            expect(page.locator('#profileSpeechSettings')).to_be_hidden()
            expect(page.locator('#profileSpeechSettings input[type=checkbox]')).to_have_count(0)
            expect(page.locator('#profileStudyNoticeSettings .study-notice-option')).to_have_count(7)
            expect(page.locator('#profileStudyNoticeSettings')).to_contain_text('OPIc / TOSS')
            check = page.locator('#profileStudyNoticeSettings input').first
            check.click()
            expect(page.locator('dialog.azure-reading-consent')).to_be_visible()
            page.get_by_role('button',name='취소',exact=True).click()
            expect(check).not_to_be_checked()
            tabs.get_by_text('개인정보').click()
            name = page.locator('#profileForm input[name=name]')
            name.fill('Pending name')
            tabs.get_by_text('알림').click()
            self.assertTrue(page.url.endswith('&tab=notifications'))
            expect(page.locator('#notificationCard')).to_be_visible()
            expect(page.locator('#withdrawDetails')).to_be_hidden()
            expect(name).to_be_hidden()
            for width,height in [(1366,850),(320,740),(390,844),(844,390),(640,420)]:
                page.set_viewport_size(dict(width=width,height=height))
                page.evaluate("()=>{document.documentElement.style.zoom=innerWidth===640?'2':''}")
                with self.subTest(width=width):
                    for pane in ['personal','voice','learning','notifications']:
                        metrics = page.evaluate("""key=>{
                            selectProfilePane(key);
                            const nav=document.querySelector('[data-profile-submenu=settings]');
                            const tabs=[...nav.querySelectorAll('button')];
                            const first=tabs[0].getBoundingClientRect();
                            const panel=document.querySelector('#profile');
                            return {
                              active: panel.dataset.activePane,
                              pressed: tabs.filter(t=>t.getAttribute('aria-pressed')==='true').map(t=>t.dataset.profilePane),
                              fits:panel.scrollWidth<=panel.clientWidth+1 && tabs.every(t=>{
                                const rect=t.getBoundingClientRect();
                                return rect.height>=44&&Math.abs(rect.width-first.width)<1&&
                                  Math.abs(rect.height-first.height)<1&&t.scrollWidth<=t.clientWidth+1&&
                                  Math.abs(rect.top-first.top)<1;
                              })
                            }
                        }""",pane)
                        self.assertEqual(metrics,dict(active=pane,pressed=[pane],fits=True),(width,pane,metrics))
                        if os.environ.get('STUDIO_MEMBER_PREVIEW') and width in (390,1366) and pane=='learning':
                            page.mouse.move(0,0)
                            page.screenshot(path=str(Path(os.environ['STUDIO_MEMBER_PREVIEW']) /
                                                     f'Member_settings_{width}.png'))
            page.evaluate("selectProfilePane('personal')")
            expect(name).to_have_value('Pending name')
            page.evaluate("view('profile',false,{settingsTab:'notifications'})")
            expect(page.locator('#profileNotifications')).to_be_visible()
            page.evaluate("student.id='another';navigationPreferences()")
            self.assertEqual(page.evaluate('navigationPreferences().profile'),'history')
            self.assertEqual(errors,[])
