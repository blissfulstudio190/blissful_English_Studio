"""The first page opens before the Reader and journal code. Synthetic data only."""
import os
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server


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

    def open(self, browser, path, held, student=None):
        """Open a teacher page. Study-code requests wait in `held` until the test answers them."""
        client = self.studio.app.test_client()
        with client.session_transaction() as sess:
            sess.update(dict(student_id=student, student_version=0, review_scope=False) if student else dict(teacher=True))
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

    def test_a_server_that_is_down_shows_a_maintenance_page_and_returns(self):
        state = dict(page=None, health=None)

        def gateway(environ, start):
            # Stands in for the host: it answers for the studio while the studio is down.
            path = environ['PATH_INFO']
            status = state['health'] if path == '/healthz' else state['page']
            if status:
                start(f'{status} Down', [('Content-Type', 'text/html')])
                return [b'<p>host error</p>']
            return self.studio.app(environ, start)
        server = make_server('127.0.0.1', 0, gateway, threaded=True)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        origin = f'http://127.0.0.1:{server.server_port}'
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            context = browser.new_context(viewport=dict(width=360, height=740))
            context.route(lambda url: not url.startswith(origin), lambda route: route.abort())
            page = context.new_page()
            page.goto(origin + '/', wait_until='load')
            page.evaluate("""async()=>{await navigator.serviceWorker.register('/service-worker.js',{scope:'/'});
              if(!navigator.serviceWorker.controller)await new Promise(r=>navigator.serviceWorker.addEventListener('controllerchange',r,{once:true}))}""")
            notice = page.get_by_role('heading', name='잠시 점검 중이에요')
            for status in (502, 503, 504):
                state.update(page=status, health=status)
                self.assertEqual(page.goto(origin + '/?page=login').status, 503)
                expect(notice).to_be_visible()
                expect(page.get_by_text('host error')).to_have_count(0)
            for width, height in ((360, 740), (844, 390), (1280, 900)):
                page.set_viewport_size(dict(width=width, height=height))
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                if os.environ.get('FIRST_LOAD_SHOTS'):
                    page.screenshot(path=f"{os.environ['FIRST_LOAD_SHOTS']}/maintenance-{width}.png")
            # The studio is back: the same address opens without a tap.
            state.update(page=None, health=None)
            expect(notice).to_have_count(0, timeout=20000)
            self.assertTrue(page.url.endswith('/?page=login'))
            self.assertTrue(page.evaluate("!!document.querySelector('#studioMain,main')&&!document.body.textContent.includes('점검 중이에요')"))
            # A single page that fails while the studio works keeps its own answer.
            state.update(page=503)
            page.goto(origin + '/?page=login')
            expect(page.get_by_text('host error')).to_be_visible()
            # No connection at all keeps the connection message.
            state.update(page=None)
            context.set_offline(True)
            page.goto(origin + '/')
            expect(page.get_by_text('인터넷 연결을 확인해 주세요.')).to_be_visible()

    def test_gowun_dodum_needs_no_installed_font_or_google(self):
        # A real local server, so the font's own headers reach the sandboxed preview.
        server = make_server('127.0.0.1', 0, self.studio.app, threaded=True)
        Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        origin = f'http://127.0.0.1:{server.server_port}'
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            context = browser.new_context(service_workers='block')
            context.route(lambda url: not url.startswith(origin), lambda route: route.abort())
            page = context.new_page()
            # "\ubdc1" is a rare syllable outside the everyday set.
            for path in ('/', '/?page=login', '/policy/privacy'):
                page.goto(origin + path, wait_until='load')
                loaded = page.evaluate("""async()=>{
                  const faces=await Promise.all(['\uace0\uc6b4\ub3cb\uc6c0','\ubdc1','Aa1'].map(t=>document.fonts.load('400 16px "Gowun Dodum"',t)));
                  return faces.map(f=>f.length===1&&f[0].status==='loaded')}""")
                self.assertEqual(loaded, [True] * 3, path)
            font = next((Path(self.studio.app.static_folder) / 'fonts').glob('gowun-dodum-common-*.woff2'))
            reply = page.request.get(origin + '/static/fonts/' + font.name)
            self.assertEqual(reply.headers['access-control-allow-origin'], '*')
            self.assertIn('immutable', reply.headers['cache-control'])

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

    def test_learning_overview_opens_before_the_study_code(self):
        with self.studio.db() as c:
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                      ('first', 'Sam', 'first@example.invalid', '', 'unused', 1, 1, self.studio.POLICY_VERSION))
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            held = []
            page = self.open(browser, '/', held, 'first')
            expect(page.locator('#todayLearning')).to_be_visible()
            self.assertEqual(page.evaluate('[typeof window.studentJournal,currentStudioView]'), ['undefined', 'myLessons'])
            page.locator('#vocabTab').click()
            self.assertTrue(page.locator('#notesPanel').is_hidden())
            for route, answer in held:
                route.fulfill(**answer)
            held.clear()
            expect(page.locator('#notesPanel')).to_be_visible()
            self.assertEqual(self.errors, [])
            # A tab that needs the code still waits for it.
            page = self.open(browser, '/?page=my-lessons&tab=vocab', None, 'first')
            expect(page.locator('#notesPanel')).to_be_visible()
            page.wait_for_function("!!window.studioNotes&&currentStudioView==='myLessons'")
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
