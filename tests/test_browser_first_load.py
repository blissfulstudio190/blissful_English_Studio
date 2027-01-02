"""The first page opens before the Reader and journal code. Synthetic data only."""
import json
import os
from pathlib import Path
import tempfile
from threading import Thread
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server


# Every control on screen, frame by frame: what appears, moves or goes after the first one is seen.
WATCH = '''()=>{
 window.changes=[];window.shown=0;let before=new Map();
 const name=e=>(e.id||'')+' '+(e.getAttribute('aria-label')||e.textContent.trim()).slice(0,30);
 const look=()=>{
  const now=new Map();
  for(const e of document.querySelectorAll('button,a,select,summary')){
   const r=e.getBoundingClientRect();
   if(r.width>1&&r.height>1&&r.top<innerHeight&&r.bottom>0&&e.checkVisibility({opacityProperty:true,visibilityProperty:true}))now.set(name(e),[r.x,r.y].map(Math.round).join());
  }
  if(shown)for(const k of new Set([...before.keys(),...now.keys()]))if(before.get(k)!==now.get(k))changes.push([k,before.get(k)||'',now.get(k)||''].join(' | '));
  if(now.size)shown||=performance.now();
  before=now;next();
 };
 // After the frame is painted, so a layout finished in time does not count.
 const painted=new MessageChannel(),next=()=>requestAnimationFrame(()=>painted.port2.postMessage(0));
 painted.port1.onmessage=look;next();
}'''


# WebKit is the engine of Safari on an iPhone.
ENGINES = os.environ.get('STUDY_ENGINES', 'chromium').split(',')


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

    def open(self, browser, path, held, student=None, width=1460, role=None, watch=False):
        """Open a teacher page. Study-code requests wait in `held` until the test answers them."""
        client = self.studio.app.test_client()
        with client.session_transaction() as sess:
            if role != 'guest':
                sess.update(dict(student_id=student, student_version=0, review_scope=False) if student else dict(teacher=True))
        page = browser.new_page(viewport={'width': width, 'height': 1000}, service_workers='block')
        if watch:
            page.add_init_script(f'({WATCH})()')
        self.errors = []
        page.on('pageerror', lambda e: self.errors.append(str(e)))

        def serve(route):
            req, url = route.request, urlsplit(route.request.url)
            if url.hostname != 'studio.test':
                return route.abort()
            if url.path.startswith('/api/post-slide/'):
                return route.fulfill(content_type='image/svg+xml', body='<svg xmlns="http://www.w3.org/2000/svg" width="4" height="5"/>')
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

    def test_opening_a_page_reads_notifications_and_messages_once(self):
        with self.studio.db() as c:
            c.execute("""INSERT OR IGNORE INTO students(id,name,email,phone,password_hash,created,verified,policy_version)
                         VALUES('once','Once','once@example.invalid','','x',1,1,?)""", (self.studio.POLICY_VERSION,))
        reads = ('/api/studio/notification-center', '/api/studio/note-inbox')
        with sync_playwright() as p, p.chromium.launch() as browser:
            for role, student, expected in (('member', 'once', [1, 0]), ('teacher', None, [1, 1])):
                with self.subTest(role=role):
                    held, seen = [], []
                    page = self.open(browser, '/', held, student=student)
                    page.on('request', lambda request: seen.append(urlsplit(request.url).path))
                    # The study code arrives after the first view and syncs the menu again.
                    for _ in range(100):
                        if held and '/api/studio/notification-center' in seen:
                            break
                        page.wait_for_timeout(50)
                    self.assertTrue(held)
                    for route, answer in held:
                        route.fulfill(**answer)
                    page.wait_for_function('()=>!!window.studentJournal')
                    page.wait_for_timeout(400)
                    self.assertEqual([seen.count(path) for path in reads], expected)
                    # A later visit to another page still reads the current state.
                    page.wait_for_timeout(3000)
                    page.evaluate("view('about')")
                    page.wait_for_timeout(400)
                    self.assertEqual([seen.count(path) for path in reads], [2 * count for count in expected])
                    self.assertEqual(self.errors, [])
                    page.close()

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
            expect(page.locator('#studioMain')).to_be_visible(timeout=20000)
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

    def test_every_page_appears_once_and_nothing_moves(self):
        """Buttons used to appear, move and disappear while a page loaded (owner request, December 31, 2026)."""
        with self.studio.db() as c:
            c.execute('INSERT OR IGNORE INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                      ('steady', 'Sam', 'steady@example.invalid', '', 'unused', 1, 1, self.studio.POLICY_VERSION))
            # The visitor's homepage opens on its posts, as on the live site.
            c.execute("INSERT OR IGNORE INTO studio_items(id,kind,owner,payload,created) VALUES('steady-post','daily_marketing','public_marketing',?,?)",
                      (json.dumps(dict(source='직접 작성', category='Daily English', url='', title='Steady', content='Read me.', expression='',
                                       published=True, rich=None, slides=[], attachment=None)), 1))
        pages = dict(guest=('', 'daily-beatitudes', 'board', 'about', 'passes', 'login'),
                     member=('', 'booking', 'my-journal', 'profile', 'daily-beatitudes', 'following'),
                     teacher=('', 'students', 'accounting', 'my-journal', 'daily-beatitudes'))
        self.addCleanup(self.drop_steady_post)
        for engine in ENGINES:
            with self.subTest(engine=engine):
                self.check_steady_pages(engine, pages)

    def test_a_shared_post_shows_its_picture_first_and_stays_in_place(self):
        """A shared link sent the whole site again and the banner jumped while it loaded (owner report, December 31, 2026)."""
        slides = [dict(id=c * 32, name=c, text='Line ' + c, meaning='') for c in 'ab']
        with self.studio.db() as c:
            c.execute("INSERT OR IGNORE INTO studio_items(id,kind,owner,payload,created) VALUES('shared-post','daily_marketing','public_marketing',?,?)",
                      (json.dumps(dict(source='직접 작성', category='Daily English', url='', title='Shared <b>', content='Read me.', expression='',
                                       published=True, rich=None, slides=slides, attachment=None)), 1))
            c.execute("INSERT OR IGNORE INTO studio_items(id,kind,owner,payload,created) VALUES('hidden-post','daily_marketing','public_marketing',?,?)",
                      (json.dumps(dict(title='Secret', content='', published=False, slides=slides)), 1))
        self.addCleanup(self.drop_shared_posts)
        guest = self.studio.app.test_client()
        page = guest.get('/public/beatitudes/shared-post').get_data(as_text=True)
        self.assertLess(len(page.encode()), 400_000)
        self.assertLess(page.index('id="sharedPost"'), page.index('id="studioStyles"'))
        self.assertIn('/api/post-slide/shared-post/' + 'a' * 32, page)
        self.assertIn('/api/post-slide/shared-post/' + 'b' * 32 + '" alt="" fetchpriority', guest.get('/?page=daily-beatitudes&post=shared-post&slide=2').get_data(as_text=True))
        self.assertEqual(guest.get('/public/beatitudes/hidden-post').status_code, 404)
        self.assertNotIn('id="sharedPost"', guest.get('/?page=daily-beatitudes&post=hidden-post').get_data(as_text=True))
        for engine in ENGINES:
            with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
                for path in ('/public/beatitudes/shared-post', '/?page=daily-beatitudes&post=shared-post'):
                    for student, width in ((None, 360), (None, 390), (None, 1280), ('steady', 390)):
                        with self.subTest(engine=engine, path=path, student=student, width=width):
                            if student:
                                self.add_steady_member()
                            page = self.open(browser, path, None, student, width, 'member' if student else 'guest', watch=True)
                            place = "e=>{const b=e.getBoundingClientRect();return [b.x,b.y,b.width,b.height].map(Math.round)}"
                            first = page.locator('#sharedPost>img')
                            before = first.evaluate(place) if width < 600 else None
                            page.wait_for_function('window.shown&&performance.now()>shown+700')
                            expect(page.locator('#dailyPostPopup')).to_be_visible()
                            expect(first).to_be_hidden()
                            if before:
                                # The space for a computer's scroll bar is the only difference; a phone has none.
                                after = page.locator('#dailyPostPopup .post-slides-track').evaluate(place)
                                self.assertEqual(before[:2], after[:2])
                                self.assertAlmostEqual(before[2], after[2], delta=16)
                            self.assertEqual(page.evaluate('changes'), [])
                            self.assertEqual(self.errors, [])
                            page.close()

    def test_feed_previews_load_one_slide_ahead_and_open_originals(self):
        slides = [dict(id=c * 32, name=c, text='', meaning='') for c in 'abcde']
        with self.studio.db() as c:
            c.execute("INSERT INTO studio_items(id,kind,owner,payload,created) VALUES('bandwidth-fixture','daily_marketing','public_marketing',?,?)",
                      (json.dumps(dict(source='직접 작성', category='Daily English', url='', title='Bandwidth fixture',
                                       content='Read me.', expression='', published=True, rich=None, slides=slides, attachment=None)), 1))
        def cleanup():
            with self.studio.db() as c:
                c.execute("DELETE FROM studio_items WHERE id='bandwidth-fixture'")
        self.addCleanup(cleanup)
        for engine in ENGINES:
            with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
                for width in (390, 1280):
                    with self.subTest(engine=engine, width=width):
                        page = self.open(browser, '/?page=daily-beatitudes', None, width=width, role='guest')
                        card = page.locator('.daily-post[data-post-id="bandwidth-fixture"]')
                        track = card.locator('.post-slides-track')
                        track.scroll_into_view_if_needed()
                        images = track.locator('img')
                        expect(images).to_have_count(5)
                        expect(images.nth(1)).to_have_attribute('src', '/api/post-slide/bandwidth-fixture/' + 'b' * 32 + '?view=display')
                        self.assertEqual(track.locator('img[src]').count(), 2)
                        card.get_by_role('button', name='다음 이미지').click()
                        expect(images.nth(2)).to_have_attribute('src', '/api/post-slide/bandwidth-fixture/' + 'c' * 32 + '?view=display')
                        self.assertEqual(track.locator('img[src]').count(), 3)
                        card.locator('.daily-title-toggle').click()
                        popup = page.locator('#dailyPostPopup')
                        expect(popup).to_be_visible()
                        expect(popup.locator('.post-slides-track img').nth(1)).to_have_attribute('src', '/api/post-slide/bandwidth-fixture/' + 'b' * 32)
                        sources = page.evaluate("photoSources(dailyRows.find(p=>p.id==='bandwidth-fixture'))")
                        self.assertEqual(sources, ['/api/post-slide/bandwidth-fixture/' + c * 32 for c in 'abcde'])
                        self.assertEqual(self.errors, [])
                        page.close()

    def drop_shared_posts(self):
        with self.studio.db() as c:
            c.execute("DELETE FROM studio_items WHERE id IN ('shared-post','hidden-post')")

    def add_steady_member(self):
        with self.studio.db() as c:
            c.execute('INSERT OR IGNORE INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                      ('steady', 'Sam', 'steady@example.invalid', '', 'unused', 1, 1, self.studio.POLICY_VERSION))

    def drop_steady_post(self):
        """With a public post the member's first page is another one, so later tests start without it."""
        with self.studio.db() as c:
            c.execute("DELETE FROM studio_items WHERE id='steady-post'")

    def check_steady_pages(self, engine, pages):
        with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
            for role, paths in pages.items():
                for width in (390, 1280):
                    for path in paths:
                        with self.subTest(role=role, width=width, page=path):
                            page = self.open(browser, '/' + ('?page=' + path if path else ''), None,
                                             'steady' if role == 'member' else None, width, role, watch=True)
                            page.wait_for_function('window.shown&&performance.now()>shown+700')
                            self.assertEqual(page.evaluate('changes'), [])
                            self.assertFalse(page.evaluate("document.documentElement.hasAttribute('data-loading')"))
                            self.assertEqual(self.errors, [])
                            page.close()

    def test_another_page_in_the_app_appears_at_once(self):
        """The old page leaves, then the new one comes complete: nothing on it is drawn and moved in between."""
        for engine in ENGINES:
            with self.subTest(engine=engine):
                self.check_moves(engine)

    def check_moves(self, engine):
        with sync_playwright() as pw, getattr(pw, engine).launch() as browser:
            for width in (390, 1280):
                page = self.open(browser, '/', None, None, width, watch=True)
                page.wait_for_function('window.shown&&performance.now()>shown+700')
                for name in ('extras', 'accountingPage', 'dailyBeatitudes', 'teacherReaderPage'):
                    with self.subTest(width=width, page=name):
                        page.evaluate("v=>{changes.length=0;view(v)}", name)
                        page.wait_for_function("!document.documentElement.hasAttribute('data-switching')")
                        page.wait_for_timeout(60)
                        page.evaluate('changes.length=0')
                        page.wait_for_timeout(500)
                        self.assertEqual(page.evaluate('changes'), [])
                self.assertEqual(self.errors, [])
                page.close()

    def test_a_page_whose_code_fails_still_appears(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page(service_workers='block')
            page.clock.install()
            home = self.studio.app.test_client().get('/?page=about')
            page.route('**/*', lambda r: r.fulfill(status=200, body=home.data, content_type='text/html')
                       if r.request.resource_type == 'document' else r.abort())
            page.goto('https://studio.test/?page=about')
            covered = "document.documentElement.hasAttribute('data-loading')"
            self.assertTrue(page.evaluate(covered))
            page.clock.run_for(8100)
            self.assertFalse(page.evaluate(covered))
            page.close()
            # Without JavaScript nothing is covered at all.
            context = browser.new_context(java_script_enabled=False, service_workers='block')
            page = context.new_page()
            page.route('**/*', lambda r: r.fulfill(status=200, body=home.data, content_type='text/html')
                       if r.request.resource_type == 'document' else r.abort())
            page.goto('https://studio.test/?page=about')
            self.assertEqual(page.locator('html[data-loading]').count(), 0)
            context.close()


if __name__ == '__main__':
    unittest.main()
