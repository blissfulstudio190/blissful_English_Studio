"""The first page opens before the Reader and journal code. Synthetic data only."""
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


class BrowserFirstLoad(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        env = patch.dict(os.environ, {
            'BOOKING_DB': str(Path(cls.temp.name) / 'test.sqlite3'), 'PUBLIC_DEPLOYMENT': '0', 'STAGING_MODE': '0',
            'RENDER': 'false', 'REVIEW_MODE': '0', 'TOSS_CLIENT_KEY': '', 'TOSS_SECRET_KEY': '',
            'ADMIN_KEY': 'local-regression-only-password',
            'SESSION_SECRET': 'local-regression-only-session-secret-1234'})
        env.start()
        cls.addClassCleanup(env.stop)
        import app
        cls.studio = app
        app.app.config.update(TESTING=True)

    def open(self, browser, path, held):
        """Open a teacher page. Study-code requests wait in `held` until the test answers them."""
        client = self.studio.app.test_client()
        with client.session_transaction() as sess:
            sess['teacher'] = True
        page = browser.new_page(viewport={'width': 1460, 'height': 1000}, service_workers='block')
        self.errors = []
        page.on('pageerror', lambda e: self.errors.append(str(e)))

        def serve(route):
            req, url = route.request, urlsplit(route.request.url)
            if url.hostname != 'studio.test':
                return route.abort()
            reply = client.open(url.path + ('?' + url.query if url.query else ''), method=req.method,
                                data=req.post_data_buffer, headers={
                                    k: v for k, v in req.headers.items() if k in ('content-type', 'x-booking-request')})
            answer = dict(status=reply.status_code, body=reply.data, content_type=reply.content_type)
            if held is not None and '/studio-assets/study-' in url.path:
                return held.append((route, answer))
            route.fulfill(**answer)
        page.route('**/*', serve)
        page.goto('https://studio.test' + path, wait_until='commit')
        return page

    def test_early_press_waits_for_the_code_and_runs_once(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            held = []
            page = self.open(browser, '/', held)
            page.wait_for_function("typeof currentStudioView==='string'&&currentStudioView==='teacher'")
            expect(page.locator('#weekCard')).to_be_visible()
            self.assertEqual(page.evaluate('typeof window.studentJournal'), 'undefined')
            page.locator('#teacherWorkspaceSideNav [data-nav-view=teacherReaderPage]').click()
            self.assertEqual(page.evaluate('currentStudioView'), 'teacher')
            for route, answer in held:
                route.fulfill(**answer)
            held.clear()
            page.wait_for_function("window.teacherReader&&currentStudioView==='teacherReaderPage'")
            expect(page.locator('#teacherReaderPage')).to_be_visible()
            self.assertEqual(page.locator('script[src^="/studio-assets/study-"]').count(), 1)
            self.assertEqual(self.errors, [])

    def test_failed_download_can_be_tried_again(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            held = []
            page = self.open(browser, '/', held)
            page.wait_for_function("typeof currentStudioView==='string'&&currentStudioView==='teacher'")
            expect(page.locator('#weekCard')).to_be_visible()
            nav = page.locator('#teacherWorkspaceSideNav [data-nav-view=teacherReaderPage]')
            nav.click()
            # Refuse every request until the page reports the failure.
            for _ in range(50):
                while held:
                    held.pop()[0].abort()
                if page.locator('#studioSessionStatus').is_visible():
                    break
                page.wait_for_timeout(100)
            expect(page.locator('#studioSessionStatus')).to_be_visible()
            self.assertEqual(page.evaluate('currentStudioView'), 'teacher')
            nav.click()
            for _ in range(50):
                while held:
                    route, answer = held.pop()
                    route.fulfill(**answer)
                if page.evaluate('currentStudioView') == 'teacherReaderPage':
                    break
                page.wait_for_timeout(100)
            expect(page.locator('#teacherReaderPage')).to_be_visible()
            expect(page.locator('#studioSessionStatus')).to_be_hidden()

    def test_back_to_a_page_that_needs_the_code_draws_it_once_loaded(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            held = []
            page = self.open(browser, '/', held)
            page.wait_for_function("typeof currentStudioView==='string'&&currentStudioView==='teacher'")
            page.evaluate("history.replaceState({},'','/?page=reader');dispatchEvent(new PopStateEvent('popstate'))")
            page.wait_for_timeout(300)
            for route, answer in held:
                route.fulfill(**answer)
            held.clear()
            page.wait_for_function('!!window.teacherReader')
            expect(page.locator('#teacherReaderPage')).to_be_visible()
            self.assertEqual(self.errors, [])

    def test_page_that_needs_the_code_still_waits_for_it(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = self.open(browser, '/?page=reader', None)
            expect(page.locator('#teacherReaderPage')).to_be_visible()
            self.assertTrue(page.evaluate('!!window.teacherReader&&!!window.studentJournal'))
            self.assertEqual(self.errors, [])


if __name__ == '__main__':
    unittest.main()
