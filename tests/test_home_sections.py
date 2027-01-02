"""Content, Learning and Booking on the guest homepage, with made-up posts only."""
import base64
from io import BytesIO
import json
import os
import re
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'tests')]

from touch_swipe import swipe


def picture(color, kind='PNG'):
    output = BytesIO()
    Image.new('RGB', (900, 1200), color).save(output, kind)
    return output.getvalue()


class HomeSectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        env = patch.dict(os.environ, {
            'BOOKING_DB': str(Path(cls.temp.name) / 'home.sqlite3'), 'PUBLIC_DEPLOYMENT': '0', 'STAGING_MODE': '0',
            'RENDER': 'false', 'REVIEW_MODE': '0', 'TOSS_CLIENT_KEY': '', 'TOSS_SECRET_KEY': '',
            'ADMIN_KEY': 'local-browser-only-password', 'SESSION_SECRET': 'local-browser-only-session-secret-1234'})
        env.start()
        cls.addClassCleanup(env.stop)
        import app
        import studio_request_context as context
        cls.app, cls.context = app.app, context
        cls.path = str(Path(cls.temp.name) / 'posts.sqlite3')
        app.init_schema(cls.path)
        app.workspace_schema.init_workspace(cls.path)

    def setUp(self):
        database = patch('studio_settings.DB', self.path)
        database.start()
        self.addCleanup(database.stop)
        with self.context.db() as c:
            c.execute("DELETE FROM studio_items WHERE kind='daily_marketing'")

    def post(self, ident, created=1, **values):
        payload = dict(source='직접 작성', category='Daily English', url='', title='제목 ' + ident, content='본문',
                       expression='', published=True, rich=None, attachment=None, slides=[])
        payload.update(values)
        with self.context.db() as c:
            c.execute("INSERT OR REPLACE INTO studio_items(id,kind,owner,payload,created) VALUES(?,'daily_marketing','public_marketing',?,?)",
                      (ident, json.dumps(payload), created))

    def slide(self, ident, raw):
        with self.context.db() as c:
            columns = {row['name'] for row in c.execute('PRAGMA table_info(attachment_files)')}
            values = {key: value for key, value in dict(id=ident, name='slide.png', data=raw, size=len(raw), created=1).items() if key in columns}
            c.execute(f"INSERT OR REPLACE INTO attachment_files({','.join(values)}) VALUES({','.join('?' * len(values))})", tuple(values.values()))
        return dict(id=ident, name='slide.png')

    def test_the_home_keeps_one_page_without_public_posts(self):
        self.post('draft', published=False, title='아직 비밀')
        page = self.app.test_client().get('/').get_data(as_text=True)
        for missing in ('id="homeSections"', 'id="homeFeed"', 'HOME_FEED', '아직 비밀'):
            self.assertNotIn(missing, page)
        self.assertIn('id="homeCalendar"', page)

    def test_newest_public_posts_come_first_and_are_escaped(self):
        for i in range(12):
            self.post(f'p{i}', created=i, title=f'<i>{i}</i>')
        self.post('draft', created=99, published=False, title='아직 비밀')
        page = self.app.test_client().get('/').get_data(as_text=True)
        feed = page.split('id="homeFeed"', 1)[1].split('</section>', 1)[0]
        self.assertEqual(feed.count('<li>'), 10)
        self.assertLess(feed.index('post=p11"'), feed.index('post=p10"'))
        self.assertIn('&lt;i&gt;11&lt;/i&gt;', feed)
        self.assertNotIn('<i>', feed)
        self.assertNotIn('비밀', page)
        self.assertLess(page.index('id="homeFeed"'), page.index('id="guestAccessCard"'))
        self.assertLess(len(page.encode()), 66_000)
        # Visitors see real things only: no example cards and no sample student.
        for example in ('/explore', 'I go home.', '화면 예시', '회원들의'):
            self.assertNotIn(example, page)

    def test_the_teacher_gets_no_sections(self):
        self.post('one')
        client = self.app.test_client()
        with patch('studio_home_routes.auth', return_value=True):
            page = client.get('/').get_data(as_text=True)
        self.assertNotIn('id="homeFeed"', page)
        self.assertNotIn('HOME_FEED', page)

    def test_a_new_picture_order_gets_a_new_cover_address(self):
        # The stored text keeps its length, so a browser would go on showing the old cover for an hour.
        slides = [self.slide(letter * 32, picture(color)) for letter, color in (('a', 'red'), ('b', 'blue'))]
        client, seen = self.app.test_client(), []
        for order in (slides, slides[::-1], slides):
            self.post('turned', slides=order)
            seen.append(client.get('/').get_data(as_text=True).split('/api/post-thumbnail/turned?v=')[1].split('"')[0])
        self.assertNotEqual(seen[0], seen[1])
        self.assertEqual(seen[0], seen[2])

    def test_small_pictures_follow_the_post_visibility(self):
        client = self.app.test_client()
        jpeg = base64.b64encode(picture('green', 'JPEG')).decode()
        self.post('slides', slides=[self.slide('a' * 32, picture('red'))])
        self.post('rich', rich='<p><img src="data:image/jpeg;base64,' + jpeg + '"></p>')
        self.post('file', attachment=dict(name='사진.JPG', data=jpeg))
        self.post('cards', cards=[dict(image=jpeg, text='카드')])
        page = client.get('/').get_data(as_text=True)
        for ident in ('slides', 'rich', 'file', 'cards'):
            with self.subTest(post=ident):
                self.assertIn('/api/post-thumbnail/' + ident + '?v=', page)
                response = client.get('/api/post-thumbnail/' + ident)
                self.assertEqual(response.status_code, 200)
                self.assertIn('private', response.headers['Cache-Control'])
                with Image.open(BytesIO(response.data)) as image:
                    self.assertEqual((image.format, image.size), ('WEBP', (480, 480)))
                # A phone gets the whole picture, uncropped.
                self.assertIn('/api/post-thumbnail/' + ident + '?v=', page.split('srcset="', 1)[1])
                with Image.open(BytesIO(client.get('/api/post-thumbnail/' + ident + '?large=1').data)) as image:
                    self.assertEqual((image.format, image.size), ('WEBP', (900, 1200)))
        self.assertNotIn(jpeg[:80], page)
        self.post('slides', published=False, slides=[self.slide('a' * 32, picture('red'))])
        self.post('words')
        self.post('broken', attachment=dict(name='x.png', data='AAAA'))
        for ident in ('slides', 'words', 'broken', 'missing'):
            self.assertEqual(client.get('/api/post-thumbnail/' + ident).status_code, 404, ident)

    def test_a_phone_turns_the_pictures_on_the_content_home(self):
        from playwright.sync_api import expect, sync_playwright
        from werkzeug.serving import make_server
        colors = ('red', 'green', 'blue')
        for number, ident in enumerate(('one', 'two')):
            self.post(ident, created=number + 1, title='Holmes ' + ident, series='Sherlock Holmes', episode=number + 1,
                      slides=[self.slide(f'{number}{n}' * 16, picture(color)) for n, color in enumerate(colors)])
        self.post('other', created=9, title='Another series', series='Anne', episode=2, slides=[self.slide('c' * 32, picture('red'))])
        client = self.app.test_client()
        # Any picture of a public post, whole; a number the post does not have is not found.
        for number, color in ((1, (255, 0, 0)), (3, (0, 0, 255))):
            with Image.open(BytesIO(client.get(f'/api/post-thumbnail/one?large=1&slide={number}').data)) as image:
                self.assertEqual(image.size, (900, 1200))
                self.assertLess(max(abs(a - b) for a, b in zip(image.convert('RGB').getpixel((400, 400)), color)), 12)
        for number in (0, 4, -1):
            self.assertEqual(client.get(f'/api/post-thumbnail/one?slide={number}').status_code, 404)
        page_html = client.get('/').get_data(as_text=True)
        self.assertEqual(page_html.count('data-next="two"'), 1)
        self.assertEqual(page_html.count('data-next='), 1)
        server = make_server('127.0.0.1', 0, self.app, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        origin = f'http://127.0.0.1:{server.server_port}'
        with sync_playwright() as p:
            browser = p.chromium.launch(args=['--no-sandbox'])
            page = browser.new_page(viewport=dict(width=390, height=844), service_workers='block', reduced_motion='reduce')
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin + '/') else r.abort())
            page.goto(origin + '/')
            item = page.locator('#homePosts li', has_text='Holmes one')
            item.scroll_into_view_if_needed()
            track, count = item.locator('.home-post-track'), item.locator('.home-post-count')
            expect(count).to_have_text('1 / 3')
            # The count is under the artwork, and only the pictures about to be seen are loaded.
            self.assertGreaterEqual(count.bounding_box()['y'], track.bounding_box()['y'] + track.bounding_box()['height'])
            expect(item.locator('.home-post-next')).to_be_hidden()
            turn = "(t,i)=>t.scrollTo({left:i*t.clientWidth,behavior:'instant'})"
            track.evaluate(turn, 1)
            expect(count).to_have_text('2 / 3')
            self.assertEqual(page.url, origin + '/')
            self.assertIn('slide=2', item.locator('a').first.get_attribute('href'))
            track.evaluate(turn, 2)
            expect(count).to_have_text('3 / 3')
            page.wait_for_function("[...document.querySelectorAll('#homePosts li')].find(l=>l.textContent.includes('Holmes one')).querySelector('.home-post-track').lastChild.naturalWidth>0")
            expect(item.locator('.home-post-bar .is-current')).to_have_attribute('data-page','3')
            following = item.locator('.home-post-next')
            expect(following).to_have_text('다음 화 · Holmes two')
            self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 1)
            shots = os.environ.get('HOME_SECTION_SCREENSHOTS')
            if shots:
                following.scroll_into_view_if_needed()
                page.screenshot(path=f'{shots}/home-swipe.png')
            # Opening the post goes on from the picture that was showing.
            item.locator('a').first.click()
            expect(page.locator('#dailyPostPopup .post-slides-count')).to_have_text('3 / 3')
            page.go_back()
            item.scroll_into_view_if_needed()
            expect(count).to_be_visible()
            track.evaluate(turn, 2)
            following.click()
            expect(page.locator('#dailyPostPopup .post-text-column')).to_contain_text('Holmes two')
            expect(page.locator('#dailyPostPopup .post-slides-count')).to_have_text('1 / 3')
            self.assertEqual(errors, [])
            browser.close()

    def test_a_rotated_phone_gets_the_plain_card_and_then_its_picture_back(self):
        from playwright.sync_api import expect, sync_playwright
        from werkzeug.serving import make_server
        for number, ident in enumerate(('one', 'two')):
            self.post(ident, created=number + 1, title='Holmes ' + ident, series='Sherlock Holmes', episode=number + 1,
                      slides=[self.slide(f'{number}{n}' * 16, picture(color)) for n, color in enumerate(('red', 'green', 'blue'))])
        server = make_server('127.0.0.1', 0, self.app, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        origin = f'http://127.0.0.1:{server.server_port}'
        with sync_playwright() as p:
            browser = p.chromium.launch(args=['--no-sandbox'])
            page = browser.new_page(viewport=dict(width=844, height=390), service_workers='block', reduced_motion='reduce')
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin + '/') else r.abort())
            page.goto(origin + '/')
            item = page.locator('#homePosts li', has_text='Holmes one')
            plain = item.locator('.home-post-face').inner_html()
            link = item.locator('a').first
            target = link.get_attribute('href')
            height = item.bounding_box()['height']
            for _ in range(2):
                page.set_viewport_size(dict(width=390, height=844))
                item.scroll_into_view_if_needed()
                track, count = item.locator('.home-post-track'), item.locator('.home-post-count')
                expect(track).to_have_count(1)
                track.evaluate("t=>t.scrollTo({left:t.clientWidth,behavior:'instant'})")
                expect(count).to_have_text('2 / 3')
                page.set_viewport_size(dict(width=844, height=390))
                expect(track).to_have_count(0)
                expect(item.locator('.home-post-foot, .home-post-next')).to_have_count(0)
                expect(item.locator('.home-post-face>small')).to_have_text('1/3')
                self.assertEqual(link.get_attribute('href'), target)
                self.assertAlmostEqual(item.bounding_box()['height'], height, delta=1)
            # Upright again, it goes on from the picture that was showing.
            page.set_viewport_size(dict(width=390, height=844))
            expect(item.locator('.home-post-count')).to_have_text('2 / 3')
            self.assertEqual(item.locator('.home-post-track').evaluate('t=>Math.round(t.scrollLeft/t.clientWidth)'), 1)
            self.assertIn('Holmes', item.inner_text())
            self.assertIn('<picture', plain)
            self.assertEqual(errors, [])
            browser.close()

    def test_a_finger_turns_pictures_or_scrolls_the_content_home(self):
        from playwright.sync_api import expect, sync_playwright
        from werkzeug.serving import make_server
        for number in range(4):
            self.post(f'p{number}', created=number, title=f'Post {number}',
                      slides=[self.slide(f'{number}{n}' * 16, picture('red')) for n in range(6)])
        server = make_server('127.0.0.1', 0, self.app, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        origin = f'http://127.0.0.1:{server.server_port}'
        with sync_playwright() as p:
            browser = p.chromium.launch(args=['--no-sandbox'])
            for name in ('iPhone 13', 'Pixel 7'):
                with self.subTest(phone=name):
                    phone = {key: value for key, value in p.devices[name].items() if key != 'default_browser_type'}
                    page = browser.new_context(**phone, service_workers='block').new_page()
                    page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin + '/') else r.abort())
                    page.goto(origin + '/')
                    item = page.locator('#homePosts li').first
                    track, count, done = (item.locator(name) for name in ('.home-post-track', '.home-post-count', '.home-post-bar .is-current'))
                    expect(count).to_have_text('1 / 6')
                    track.evaluate("t=>t.scrollIntoView({block:'center'})")
                    address, history = page.url, page.evaluate('history.length')
                    # Pushing past the first picture leaves the page where it is.
                    swipe(page, track.bounding_box(), dx=200)
                    expect(count).to_have_text('1 / 6')
                    swipe(page, track.bounding_box(), dx=-220)
                    expect(count).to_have_text('2 / 6')
                    expect(done).to_have_attribute('data-page','2')
                    self.assertEqual(track.locator('img[src*="slide="]').count(), 3)
                    before = page.evaluate('scrollY')
                    swipe(page, track.bounding_box(), dx=-20, dy=-200)
                    self.assertGreater(page.evaluate('scrollY'), before + 100)
                    expect(count).to_have_text('2 / 6')
                    track.evaluate("t=>{t.scrollTo({left:9999,behavior:'instant'});t.scrollIntoView({block:'center'})}")
                    expect(count).to_have_text('6 / 6')
                    swipe(page, track.bounding_box(), dx=-220)
                    expect(count).to_have_text('6 / 6')
                    self.assertEqual((page.url, page.evaluate('history.length')), (address, history))
                    # A tap still opens the post, at the picture that was showing.
                    track.tap()
                    expect(page.locator('#dailyPostPopup .post-slides-count')).to_have_text('6 / 6')
                    page.context.close()
            browser.close()

    def open_to_all(self):
        """Two made-up members: one with a public Greenhouse and diary, one who keeps both private."""
        client = self.member()
        with self.context.db() as c:
            c.execute('DELETE FROM friend_profiles')
            for ident, code, audience in (('ha', 'a' * 16, 'public'), ('no', 'b' * 16, 'private')):
                c.execute('INSERT INTO friend_profiles(owner,code,audience) VALUES(?,?,?)', (ident, code, audience))
            c.executemany('INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,1)',
                          [('ha', '2026-11-01', 'read', f'{n:064x}') for n in range(50)])
        day, saved = self.write(client, 'I went for a walk by the river.')
        saved = client.get('/api/student/diary').json['items'][0]
        shared = self.send(client, '/api/student/diary', dict(action='publish', day=day, entry_id=day + '~' + 'a' * 32, visibility='public',
            share_consent=True, search_policy='public-search-v1', manual_review=True, updated=saved['updated']))
        return shared

    def test_three_sections_are_separate_and_connected(self):
        from playwright.sync_api import expect, sync_playwright
        from werkzeug.serving import make_server
        shared = self.open_to_all()
        self.assertEqual(shared.status_code, 200, shared.json)
        self.post('blue', created=9, expression="Let's touch base.", title='다시 연락해요', category='Business English',
                  slides=[self.slide('b' * 32, picture('#7da0c4')), self.slide('c' * 32, picture('pink'))])
        self.post('broken', created=8, title='사진이 깨진 글', attachment=dict(name='x.png', data='AAAA'))
        for i in range(9):
            self.post(f'w{i}', created=i, expression='Get it off your chest.', title='속마음을 털어놓다, 영어로 어떻게 말할까요?')
        server = make_server('127.0.0.1', 0, self.app, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        origin = f'http://127.0.0.1:{server.server_port}'
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            for path in ('/', '/?page=home'):
                for width in (320, 390, 844, 1366):
                    with self.subTest(path=path, width=width):
                        page = browser.new_page(viewport=dict(width=width, height=844), service_workers='block')
                        errors = []
                        page.on('pageerror', lambda e: errors.append(str(e)))
                        page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin + '/') else r.abort())
                        page.goto(origin + path)
                        tabs = page.locator('#homeSections button')
                        content, learning, booking = (page.locator(s) for s in ('#homeFeed', '#homeGardenList .garden-scene', '#homeCalendar'))
                        expect(content).to_be_visible()
                        expect(learning).to_be_hidden()
                        expect(booking).to_be_hidden()
                        expect(page.locator('#guestAccessCard')).to_be_hidden()
                        for tab in tabs.all():
                            box = tab.bounding_box()
                            self.assertGreaterEqual(box['height'], 44)
                            self.assertTrue(tab.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                            # A button is as wide as its words need, not a share of a wide screen.
                            self.assertLessEqual(box['width'], 140 if width > 760 else width / 3)
                        # The first post is on the first screen.
                        self.assertLess(page.locator('#homePosts li').first.bounding_box()['y'], 600)
                        self.assertEqual(page.locator('#homePosts li:visible').count(), 10)
                        faces = page.locator('.home-post-face:visible').evaluate_all(
                            'es=>es.map(e=>{const r=e.getBoundingClientRect();return [r.width,r.height]})')
                        if width <= 600:
                            # One post per row on a phone, with its whole 4:5 picture.
                            self.assertGreater(min(w for w, h in faces), width * .8)
                            self.assertAlmostEqual(faces[0][0] / faces[0][1], .8, delta=.02)
                            image = page.locator('#homePosts img').first
                            self.assertIn('large=1', image.evaluate('e=>e.currentSrc'))
                            self.assertEqual(image.evaluate('e=>getComputedStyle(e).objectFit'), 'contain')
                        else:
                            self.assertLess(max(abs(w - h) for w, h in faces), 2)
                        tabs.nth(1).click()
                        # Real Greenhouses and diaries that members opened to everyone, and nobody's private one.
                        expect(learning).to_have_count(1)
                        expect(learning).to_be_visible()
                        expect(learning).not_to_have_class(re.compile('greenhouse-loading'))
                        expect(content).to_be_hidden()
                        expect(tabs.nth(1)).to_have_attribute('aria-current', 'true')
                        tabs.nth(2).click()
                        expect(booking).to_be_visible()
                        expect(page.locator('#guestTrialOpen')).to_be_visible()
                        expect(learning).to_be_hidden()
                        # The calendar is the first thing in booking, and the header does not repeat the switch.
                        self.assertLess(booking.bounding_box()['y'], page.locator('#guestAccessCard').bounding_box()['y'])
                        for repeated in ('#studentNav', '#passNav', '#guestBookingChoice'):
                            expect(page.locator(repeated)).to_be_hidden()
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 1)
                        tabs.first.click()
                        expect(content).to_be_visible()
                        # The dropdown is the title: Toofish is already open, and the others take its place.
                        kind = page.locator('#homeFeedKind')
                        # One way to the rest, after the last post and not above the first.
                        more = page.locator('#homeFeedMore')
                        expect(more).to_have_text('글 더보기')
                        last = page.locator('#homePosts').bounding_box()
                        self.assertGreaterEqual(more.bounding_box()['y'], last['y'] + last['height'])
                        self.assertGreaterEqual(more.bounding_box()['height'], 44)
                        self.assertEqual(page.locator('#homeFeed h2').count(), 0)
                        self.assertEqual(kind.input_value(), 'toofish')
                        kind.select_option('favbread', force=True)
                        expect(page.locator('#homeOther')).to_contain_text('walk by the river')
                        self.assertNotIn('Casey', page.locator('#homeOther').inner_text())
                        expect(page.locator('#homePosts')).to_be_hidden()
                        expect(page.locator('#homeFeedMore')).to_have_attribute('href', '/?page=board')
                        kind.select_option('treedays', force=True)
                        expect(page.locator('#homeOther .garden-scene')).to_have_count(1)
                        expect(page.locator('#homeFeedMore')).to_have_attribute('href', '/?page=neighbors')
                        expect(page.locator('#homeFeedMore')).to_be_visible()
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 1)
                        # The banner opens learning, and the logo in the footer opens Toofish.
                        page.locator('#homeNav').click()
                        expect(learning).to_be_visible()
                        expect(content).to_be_hidden()
                        expect(tabs.nth(1)).to_have_attribute('aria-current', 'true')
                        if width <= 600:
                            # A phone has no logo in the footer.
                            tabs.first.click()
                            kind.select_option('toofish', force=True)
                        else:
                            page.locator('#footerHomeNav').click()
                        self.assertEqual(kind.input_value(), 'toofish')
                        expect(page.locator('#homePosts')).to_be_visible()
                        expect(page.locator('#homeOther')).to_be_hidden()
                        # A picture that cannot load leaves its words.
                        page.locator('#homePosts li').nth(1).scroll_into_view_if_needed()
                        expect(page.locator('#homePosts li').nth(1).locator('img')).to_have_count(0)
                        self.assertEqual(errors, [])
                        page.close()
            page = browser.new_page(viewport=dict(width=390, height=844), service_workers='block')
            page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin + '/') else r.abort())
            page.goto(origin + '/')
            # The three services stand in a visitor's row (owner report, December 31, 2026).
            for width in (360, 390, 412):
                page.set_viewport_size(dict(width=width, height=844))
                for place, name in (('#dailyNav', 'Toofish'), ('#favbreadNav', 'Favbread'), ('#neighborsNav', 'Treedays'), ('#headerStudentSignIn', '로그인')):
                    expect(page.locator(place)).to_be_visible()
                    expect(page.locator(place)).to_have_accessible_name(name)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 1)
            page.set_viewport_size(dict(width=390, height=844))
            # A visitor sees 댓글 and 스크랩 under every post; they lead to sign-in.
            tools = page.locator('#homePosts li').first.locator('.home-post-tools button')
            expect(tools).to_have_text(['댓글', '스크랩'])
            page.locator('#favbreadNav').click()
            page.wait_for_url('**page=board**')
            page.go_back()
            tools.first.click()
            page.wait_for_url('**page=login**')
            page.goto(origin + '/')
            page.locator('#homePosts li a').first.click()
            expect(page.locator('#dailyPostPopup')).to_be_visible()
            expect(page.locator('#dailyPostPopup')).to_contain_text("Let's touch base.")
            # From another page the header leads to the real section.
            page.locator('#dailyPostPopupClose').click()
            # A visitor's phone names the three services and 로그인 under their icons. What does not fit is in ☰.
            for place in ('#dailyNav', '#favbreadNav', '#neighborsNav', '#headerStudentSignIn'):
                expect(page.locator(place)).to_be_visible()
                self.assertGreater(page.locator(place + '>.header-menu-label').evaluate("e=>parseFloat(getComputedStyle(e,'::after').fontSize)"), 11)
            page.locator('#studioHeaderMenuToggle').click()
            page.locator('.studio-adaptive-menu').get_by_role('button', name='나의 학습', exact=True).click()
            expect(page.locator('#homeGardenList .garden-scene')).to_have_count(1)
            # 글 더보기 below Treedays opens the gardens for a visitor too.
            page.goto(origin + '/')
            page.locator('#homeFeedKind').select_option('treedays', force=True)
            page.locator('#homeFeedMore').click()
            page.wait_for_url('**page=neighbors**')
            expect(page.locator('#neighborsPage .garden-scene').first).to_be_visible()
            # A time leads straight to the trial, without a popup.
            page.route('**/api/slots?*', lambda r: r.fulfill(json=dict(slots=['20:00'])))
            page.goto(origin + '/#booking')
            page.locator('#homeSlots button').first.click()
            page.wait_for_url('**page=trial**')
            browser.close()


    def member(self):
        import studio_diary_schema
        with self.context.db() as c:
            studio_diary_schema.ensure_diary_schema(c)
            for ident in ('ha', 'no'):
                c.execute("""INSERT OR IGNORE INTO students(id,name,email,password_hash,created,verified)
                             VALUES(?,'Casey Sample',?,'x',1,1)""", (ident, ident + '@example.invalid'))
            for table in ('learning_garden', 'garden_water', 'private_diary'):
                c.execute(f'DELETE FROM {table}')
        client = self.app.test_client()
        with client.session_transaction() as session:
            session.update(student_id='ha', student_version=0)
        return client

    @staticmethod
    def send(client, path, data):
        return client.post(path, json=data, headers={'X-Booking-Request': '1'})

    def write(self, client, text='I went for a walk.', entry='a' * 32):
        day = client.get('/api/student/diary').json['today']
        saved = self.send(client, '/api/student/diary', dict(action='save', day=day, entry_id=day + '~' + entry, title='Walk', original=text, visibility='private'))
        self.assertEqual(saved.status_code, 200, saved.json)
        return day, saved.json

    def test_reading_studying_and_writing_each_give_the_plant_something(self):
        client, path = self.member(), '/api/studio/garden'
        self.post('open')
        self.post('draft', published=False)
        self.assertEqual(client.get(path).json['gifts'], dict(sun=False, water=False, food=False))
        self.assertEqual(self.send(client, path, dict(post='draft')).status_code, 404)
        self.assertEqual(self.send(client, path, dict(post=['open'])).status_code, 404)
        read = self.send(client, path, dict(post='open')).json
        self.assertEqual((read['awarded'], read['gifts']), (True, dict(sun=False, water=False, food=True)))
        self.assertFalse(self.send(client, path, dict(post='open')).json['awarded'])
        # Eleven study activities fill the day; a diary still counts.
        for n in range(12):
            study = self.send(client, path, dict(activity='read', item_hash=f'{n:064x}')).json
        self.assertEqual((study['today'], study['gifts']), (12, dict(sun=False, water=False, food=True)))
        # An autosave is not a finished diary.
        day, saved = self.write(client)
        self.assertFalse(client.get(path).json['gifts']['sun'])
        for again in range(2):
            done = self.send(client, '/api/student/diary', dict(action='publish', day=day, entry_id=day + '~' + 'a' * 32, visibility='private', manual_review=True))
            self.assertEqual(done.status_code, 200, done.json)
        full = client.get(path).json
        self.assertEqual((full['gifts'], full['counts']['diary'], full['today']), (dict(sun=True, water=False, food=True), 1, 13))
        with self.context.db() as c:
            c.execute("INSERT INTO garden_water VALUES('ha',?,'no')", (day,))
            c.execute("INSERT INTO garden_water VALUES('ha',?,'ha')", (day,))
        self.assertEqual(client.get(path).json['visitors'], 1)

    def test_a_minute_in_reader_gives_fresh_soil_once_a_day(self):
        client, path = self.member(), '/api/studio/garden'
        self.send(client, '/api/learning/study-time', dict(area='reader', seconds=40))
        self.assertFalse(client.get(path).json['gifts']['food'])
        with self.context.db() as c:
            c.execute("UPDATE study_time SET seconds=70")
        for _ in range(2):
            self.send(client, '/api/learning/study-time', dict(area='reader', seconds=5))
        garden = client.get(path).json
        self.assertEqual((garden['gifts'], garden['counts']), (dict(sun=False, water=False, food=True), {'read': 1}))

    def test_a_diary_is_saved_even_when_the_garden_cannot_be(self):
        import sqlite3
        client = self.member()
        day, _ = self.write(client)
        with patch('studio_garden_routes.settle_plant', side_effect=sqlite3.OperationalError('locked')):
            done = self.send(client, '/api/student/diary', dict(action='publish', day=day, entry_id=day + '~' + 'a' * 32, visibility='private', manual_review=True))
        self.assertEqual(done.status_code, 200, done.json)
        self.assertFalse(client.get('/api/studio/garden').json['gifts']['sun'])
        with self.context.db() as c:
            self.assertEqual(c.execute('SELECT COUNT(*) FROM private_diary WHERE completed_at IS NOT NULL').fetchone()[0], 1)

    def test_a_visitor_practises_a_real_expression_without_sending_anything(self):
        from playwright.sync_api import expect, sync_playwright
        from werkzeug.serving import make_server
        self.post('korean', created=9, expression='속마음', content='한국어만 있는 글')
        self.post('two', created=8, expression="Let's touch base.", content='Let\'s touch base next week.\n다음 주에 다시 이야기해요.')
        self.post('one', created=7, expression='Get it off <b>your</b> chest.', content='속마음을 털어놓다')
        server = make_server('127.0.0.1', 0, self.app, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        origin = f'http://127.0.0.1:{server.server_port}'
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox', '--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'])
            for path in ('/', '/?page=home'):
                for width in (320, 390, 1366):
                    with self.subTest(path=path, width=width):
                        page = browser.new_page(viewport=dict(width=width, height=844), service_workers='block')
                        errors, sent = [], []
                        page.on('pageerror', lambda e: errors.append(str(e)))
                        page.on('request', lambda r: sent.append(r.url) if r.method == 'POST' else None)
                        page.route('**/*', lambda r: r.continue_() if r.request.url.startswith((origin + '/', 'blob:')) else r.abort())
                        page.add_init_script("""window.spoken=[];speechSynthesis.speak=line=>{spoken.push(line.text);setTimeout(()=>line.onend?.(),30)};
                            window.tracks=[];const ask=navigator.mediaDevices.getUserMedia.bind(navigator.mediaDevices);
                            navigator.mediaDevices.getUserMedia=async o=>{const s=await ask(o);tracks.push(...s.getTracks());return s}""")
                        page.goto(origin + path)
                        page.locator('#homeSections button').nth(1).click()
                        card = page.locator('#homePractice')
                        expect(card.locator('.home-practice-say')).to_have_text("Let's touch base.")
                        expect(card.locator('.home-practice-meaning')).to_be_hidden()
                        listen, say, mean = (card.locator(f'[data-step={step}]') for step in ('listen', 'say', 'mean'))
                        for step in (listen, say, mean):
                            self.assertGreaterEqual(step.bounding_box()['height'], 44)
                        young = card.locator('.home-practice-plant').inner_html()
                        before = len(sent)
                        listen.click()
                        expect(listen).to_have_class('given')
                        self.assertEqual(page.evaluate('spoken'), ["Let's touch base."])
                        say.click()
                        expect(say).to_have_text('그만 말하기')
                        page.wait_for_timeout(400)
                        say.click()
                        expect(say).to_have_class('given')
                        # The microphone is off again, and nothing left the device.
                        self.assertTrue(page.evaluate("tracks.length===1&&tracks.every(t=>t.readyState==='ended')"))
                        mean.click()
                        expect(card.locator('.home-practice-meaning')).to_have_text('다음 주에 다시 이야기해요.')
                        self.assertNotIn('friends', ' '.join(sent[before:]))
                        self.assertEqual(sent[before:], [])
                        self.assertNotEqual(card.locator('.home-practice-plant').inner_html(), young)
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 1)
                        if os.environ.get('HOME_SHOTS'):
                            page.wait_for_timeout(900)
                            page.screenshot(path=f"{os.environ['HOME_SHOTS']}/practice-{width}.png")
                        card.get_by_role('button', name='다음 표현').click()
                        expect(card.locator('.home-practice-say')).to_have_text('Get it off <b>your</b> chest.')
                        # Leaving the section ends a recording.
                        say.click()
                        expect(say).to_have_text('그만 말하기')
                        page.locator('#homeSections button').first.click()
                        page.wait_for_function("tracks.every(t=>t.readyState==='ended')")
                        self.assertEqual(errors, [])
                        page.close()
            browser.close()

    def assert_no_plant_strip(self, page, section):
        """No 햇빛, 물, 양분 row, and the page starts right under what stands above it (owner request, December 30, 2026)."""
        self.assertEqual(page.locator('#plantCare, [data-gift]').count(), 0)
        gap = page.evaluate('''id=>{const first=document.querySelector(id),seen=e=>e.getClientRects().length&&getComputedStyle(e).position!=='fixed';
            const above=[document.querySelector('body>header'),...first.parentElement.children].filter(e=>e!==first&&seen(e)&&!first.contains(e)
             &&(e.compareDocumentPosition(first)&Node.DOCUMENT_POSITION_FOLLOWING));
            return first.getBoundingClientRect().top-Math.max(...above.map(e=>e.getBoundingClientRect().bottom))}''', section)
        self.assertLessEqual(gap, 32, section)

    def test_a_member_keeps_words_and_pictures_on_the_content_home(self):
        from urllib.parse import urlsplit
        from playwright.sync_api import expect, sync_playwright
        words = [[dict(expression='scream', meaning='비명을 지르다')], [dict(expression='truck', meaning='트럭')], []]
        self.post('truck', created=5, title='Nine Judges', slides=[
            dict(self.slide(f'{n}e' * 16, picture(color)), text=f'Line {n}', meaning='뜻', words=words[n])
            for n, color in enumerate(('red', 'green', 'blue'))])
        self.post('plain', created=4, title='A plain post')
        self.post('scandal', created=3, title='A scandal', pdf_study=dict(file='f', cuts=[
            dict(id='c' * 32, page=1, text='He disappeared at once.', meaning='그는 곧 사라졌다.', words=[
                dict(expression='at once', meaning='곧'), dict(expression='disappeared', meaning='사라졌다')])]))
        self.post('draft', created=6, title='아직 비밀', published=False)
        self.assertEqual(self.app.test_client().get('/api/home-post-tools').status_code, 401)
        client = self.member()
        self.assertEqual([post['id'] for post in client.get('/api/home-post-tools').get_json()['posts']], ['truck', 'plain', 'scandal'])

        def serve(route):
            request, url = route.request, urlsplit(route.request.url)
            if url.hostname != 'studio.test':
                return route.abort()
            reply = client.open(url.path + ('?' + url.query if url.query else ''), method=request.method,
                                data=request.post_data_buffer, headers={
                                    k: v for k, v in request.headers.items() if k in ('content-type', 'x-booking-request')})
            route.fulfill(status=reply.status_code, body=reply.data, content_type=reply.content_type)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            page = browser.new_page(viewport=dict(width=390, height=844), service_workers='block', reduced_motion='reduce')
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.route('**/*', serve)
            page.goto('https://studio.test/?page=home')
            item = page.locator('#homePosts li', has_text='Nine Judges')
            tools = item.locator('.home-post-tools')
            expect(tools.get_by_role('button')).to_have_text(['댓글', '+ 모든단어', '단어추가', '스크랩'])
            # Every label is one line on the narrowest phones, on the home and in the opened post.
            for width in (320, 360, 390):
                page.set_viewport_size(dict(width=width, height=844))
                for row in ('#homePosts .home-post-tools:has(.post-cut-all)', '#dailyPostPopup .post-slides-actions'):
                    if row.startswith('#daily'):
                        page.evaluate("async()=>{await loadDaily();openDailyPostPopup(dailyRows.find(p=>p.id==='truck'))}")
                    boxes = page.locator(row + ' button:visible').evaluate_all('''es=>es.map(e=>{
                        const text=document.createRange();text.selectNodeContents(e.querySelector('span')||e);
                        return [e.textContent,text.getBoundingClientRect().height,e.getBoundingClientRect().right]})''')
                    self.assertGreaterEqual(len(boxes), 1 if row.startswith('#daily') else 3)
                    for name, height, right in boxes:
                        self.assertLess(height, 30, (width, row, name))
                        self.assertLessEqual(right, width - 4, (width, row, name))
                page.evaluate('dailyPostPopup.close()')
            title, box = item.locator('.home-post-category').bounding_box(), tools.bounding_box()
            self.assertGreaterEqual(box['y'], title['y'] + title['height'] - 1)
            self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 1)
            if os.environ.get('HOME_SHOTS'):
                item.scroll_into_view_if_needed()
                page.screenshot(path=os.environ['HOME_SHOTS'] + '/home-tools.png')
            # The buttons follow the picture: the second one has its own word and is kept by itself.
            item.locator('.home-post-track').evaluate('e=>e.scrollTo({left:e.clientWidth,behavior:"instant"})')
            expect(tools.get_by_role('button')).to_have_text(['댓글', '단어추가', '스크랩'])
            tools.get_by_role('button', name='단어추가').click()
            # Nothing vanishes or goes dead: what was added is one press away (owner report, December 31, 2026).
            expect(page.locator('#studioToast.show')).to_have_text('단어장에 추가되었습니다단어장 보기')
            # One line, like the notice of a scrap.
            self.assertLess(page.locator('#studioToast').bounding_box()['height'], 60)
            expect(tools.get_by_role('button')).to_have_text(['댓글', '단어장', '스크랩'])
            tools.get_by_role('button', name='스크랩').click()
            expect(tools.get_by_role('button')).to_have_text(['댓글', '단어장', '공부하기'])
            self.assertIn('/', page.url)
            expect(page.locator('#account')).to_be_visible()
            saved = client.get('/api/home-post-tools').get_json()['posts'][0]
            self.assertEqual(saved['scrapped_slides'], ['1e' * 16])
            with self.context.db() as c:
                kept = [json.loads(row[0])['expression'] for row in c.execute("SELECT payload FROM studio_items WHERE kind='vocab'")]
            self.assertEqual(kept, ['truck'])
            tools.get_by_role('button', name='공부하기').click()
            expect(page.locator('#learningToolsDialog .scrap-lesson-count')).to_have_text(re.compile('읽기 1 / '))
            page.locator('#learningToolsClose').click()
            # A post without slides offers the whole post, and then its place in the notebook.
            plain = page.locator('#homePosts li', has_text='A plain post').locator('.post-cut-quick button')
            expect(plain).to_have_text(['스크랩'])
            plain.click()
            expect(plain).to_have_text(['스크랩 보기'])
            # In line, close together, and never a button on a row of its own (owner request, December 31, 2026).
            for width in (320, 390):
                page.set_viewport_size(dict(width=width, height=844))
                title, first, second = (item.locator(s).bounding_box() for s in (
                    '.home-post-title', '.home-post-talk svg', '.post-cut-quick>button:last-child'))
                self.assertAlmostEqual(first['x'], title['x'], delta=1.5)
                self.assertLess(second['x'] - first['x'], 200)
                self.assertLessEqual(second['x'] + second['width'], title['x'] + title['width'] + 7)
                kind, only = (page.locator('#homePosts li', has_text='A plain post').locator(s).bounding_box() for s in (
                    '.home-post-category', '.post-cut-quick button'))
                self.assertAlmostEqual(kind['y'] + kind['height'] / 2, only['y'] + only['height'] / 2, delta=3)
                self.assertAlmostEqual(only['x'] + only['width'] - 6, title['x'] + title['width'], delta=1.5)
                page.evaluate('wordsKeptNotice(1)')
                notice = page.evaluate('''()=>{const t=document.querySelector('#studioToast'),b=t.querySelector('button').getBoundingClientRect(),
                    r=document.createRange();r.selectNodeContents(t.firstChild);const w=r.getBoundingClientRect();
                    return [b.left-w.right,Math.abs(b.top+b.height/2-w.top-w.height/2)]}''')
                self.assertGreaterEqual(notice[0], 0)
                self.assertLess(notice[1], 3)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 1)
            # A PDF post has its words and its practice here too.
            pdf = page.locator('#homePosts li', has_text='A scandal').locator('.post-cut-quick button')
            expect(pdf).to_have_text(['+ 모든단어', '스크랩'])
            pdf.first.click()
            expect(pdf).to_have_text(['단어장', '스크랩'])
            pdf.last.click()
            expect(pdf).to_have_text(['단어장', '공부하기'])
            pdf.last.click()
            expect(page.locator('#learningToolsDialog .scrap-lesson-count')).to_have_text(re.compile('읽기 1 / '))
            page.locator('#learningToolsClose').click()
            if os.environ.get('HOME_SHOTS'):
                pdf.first.scroll_into_view_if_needed()
                page.screenshot(path=os.environ['HOME_SHOTS'] + '/home-pdf.png')
            pdf.first.click()
            expect(page.locator('#vocabList')).to_be_visible()
            for word in ('truck', 'at once', 'disappeared'):
                expect(page.locator('#vocabList')).to_contain_text(word)
            # A new visit knows what is kept.
            page.goto('https://studio.test/?page=home')
            expect(pdf.last).to_have_text('공부하기')
            expect(plain).to_have_text(['스크랩 보기'])
            plain.click()
            expect(page.locator('#scrapList')).to_contain_text('A plain post')
            page.goto('https://studio.test/?page=home')
            expect(pdf).to_have_count(2)
            # 댓글 opens the post at its comments.
            item.locator('.home-post-talk').click()
            expect(page.locator('#dailyPostPopup .daily-popup-comments')).to_be_in_viewport()
            page.goto('https://studio.test/?page=home')
            page.set_viewport_size(dict(width=1366, height=900))
            expect(page.locator('#homePosts .home-post-tools').filter(visible=True)).to_have_count(0)
            self.assertEqual(errors, [])

    def test_more_posts_open_in_place(self):
        """글 더보기 reopened the same posts (owner report, December 31, 2026)."""
        import studio_home_feed as feed
        from werkzeug.serving import make_server
        from playwright.sync_api import expect, sync_playwright
        for number in range(10):
            self.post(f'p{number}', created=100 - number, title=f'Post {number}')
        read = lambda: self.app.test_client().get('/').get_data(as_text=True)
        self.assertRegex(read(), r'id="homeFeedMore"[^>]* hidden>')
        for number in range(10, 23):
            self.post(f'p{number}', created=100 - number, title=f'Post {number}')
        self.assertNotRegex(read(), r'id="homeFeedMore"[^>]* hidden>')
        with patch.object(feed, 'POSTS', 20):
            self.assertRegex(read(), r'id="homeFeedMore"[^>]* data-board>')
        for client in (self.app.test_client(), self.member()):
            html = client.get('/').get_data(as_text=True)
            self.assertEqual(html.count('<li hidden><a href="/?page=daily-beatitudes'), 13)
        server = make_server('127.0.0.1', 0, self.app, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        origin = f'http://127.0.0.1:{server.server_port}'
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            page = browser.new_page(viewport=dict(width=390, height=844), service_workers='block')
            page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin + '/') else r.abort())
            page.goto(origin + '/')
            shown, more = page.locator('#homePosts>li').filter(visible=True), page.locator('#homeFeedMore')
            expect(shown).to_have_count(10)
            page.evaluate('window.same=true')
            for count in (20, 23):
                more.click()
                expect(shown).to_have_count(count)
            expect(more).to_be_hidden()
            self.assertTrue(page.evaluate('window.same'))
            # Another service keeps its own link, and coming back does not bring the finished button.
            kind = page.locator('#homeFeedKind')
            kind.select_option('favbread', force=True)
            expect(more).to_have_attribute('href', '/?page=board')
            expect(more).to_be_visible()
            kind.select_option('toofish', force=True)
            expect(more).to_be_hidden()
            browser.close()

    def test_member_home_first_paint_does_not_depend_on_public_posts(self):
        client = self.member()
        for published in (False, True):
            with self.subTest(published=published):
                self.post('example', published=published)
                page = client.get('/').get_data(as_text=True)
                self.assertEqual('id="homeFeed"' in page, published)
                self.assertIn('data-view="myLessons"', page)
                self.assertIn('<section class="hidden" id="account">', page)
                self.assertIn('data-place="learning" aria-current="page"', page)

    def test_a_member_page_opens_with_the_member_header(self):
        """The visitors' banner, menu rows and page title no longer flash before the scripts know the member."""
        from urllib.parse import urlsplit
        from playwright.sync_api import expect, sync_playwright
        self.post('one', created=1)
        guest = self.app.test_client().get('/?page=daily-beatitudes').get_data(as_text=True)
        self.assertNotIn('<body data-studio-session-role="student"', guest)
        client, held = self.member(), []

        def serve(route):
            request, url = route.request, urlsplit(route.request.url)
            if url.hostname != 'studio.test':
                return route.abort()
            reply = client.open(url.path + ('?' + url.query if url.query else ''), method=request.method,
                                data=request.post_data_buffer, headers={
                                    k: v for k, v in request.headers.items() if k in ('content-type', 'x-booking-request')})
            done = lambda: route.fulfill(status=reply.status_code, body=reply.data, content_type=reply.content_type)
            if '/core-' in url.path and not held:
                return held.append(done)
            done()
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            page = browser.new_page(viewport=dict(width=384, height=844), service_workers='block', is_mobile=True, has_touch=True)
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.route('**/*', serve)
            page.goto('https://studio.test/?page=daily-beatitudes', wait_until='commit')
            page.wait_for_selector('#dailyFeed')
            # The scripts are still on their way.
            mark = page.locator('#homeNav .studio-compact-wordmark')
            expect(mark).to_be_visible()
            before = mark.bounding_box()
            for hidden in ('header>nav', '#dailyBeatitudes>.hero'):
                self.assertEqual(page.locator(hidden).first.evaluate('e=>getComputedStyle(e).opacity'), '0')
            expect(page.locator('#dailyFilters')).to_be_hidden()
            expect(page.locator('#homeNav .studio-banner-art')).to_be_hidden()
            # The page's name and the bottom menu came with it, marked and in their final place.
            brand, bar = page.locator('#serviceHeaderBrand'), page.locator('#studioBottomMenu')
            expect(brand.locator('span')).to_have_text('Toofish')
            expect(bar.locator('[aria-current=page]')).to_have_attribute('data-place', 'toofish')
            order = ['learning', 'toofish', 'favbread', 'treedays', 'profile']
            read_order = lambda: bar.locator('[data-place]').evaluate_all('els=>els.map(e=>e.dataset.place)')
            self.assertEqual(read_order(), order)
            frame = [brand.bounding_box(), bar.bounding_box()]
            while not held:
                page.wait_for_timeout(50)
            held[0]()
            expect(page.locator('body[data-studio-starting]')).to_have_count(0)
            expect(page.locator('#studioHeaderMenuToggle')).to_be_visible()
            for key in before:
                self.assertAlmostEqual(before[key], mark.bounding_box()[key], delta=1.5)
            for box, now in zip(frame, (brand.bounding_box(), bar.bounding_box())):
                for key in box:
                    self.assertAlmostEqual(box[key], now[key], delta=1.5)
            expect(page.locator('#studioBottomMenu')).to_have_count(1)
            self.assertEqual(read_order(), order)
            bar.locator('[data-place=learning]').click()
            page.wait_for_function("currentStudioView==='myLessons'")
            # Writing a journal and reloading showed Toofish first (owner report, December 31, 2026).
            page.add_init_script("""window.seen=new Set();const look=()=>{for(const e of document.querySelectorAll('main.wrap>section[id]'))
                if(e.offsetHeight>4)seen.add(e.id);requestAnimationFrame(look)};look()""")
            for route, view in (('my-journal', 'studentJournalPage'), ('lesson-note', 'myLessons'), ('profile', 'profile')):
                page.goto('https://studio.test/?page=' + route, wait_until='commit')
                page.wait_for_function('v=>typeof currentStudioView!=="undefined"&&currentStudioView===v', arg=view)
                expect(page.locator('body[data-studio-starting]')).to_have_count(0)
                self.assertEqual(page.evaluate('[...seen]'), [view])
            page.goto('https://studio.test/?page=daily-beatitudes')
            page.wait_for_function("currentStudioView==='dailyBeatitudes'")
            # The header holds the logo, the open service, the bell and the menu. What each place is for stands at the foot.
            for view in ('neighborsPage', 'sevenBeatitudes'):
                page.evaluate(f"view('{view}')")
                self.assertEqual(brand.evaluate('e=>[...e.children].map(c=>c.tagName)'), ['IMG', 'SPAN'])
            self.assertEqual(bar.locator('.bottom-menu-hint').all_text_contents(), ['공부', '콘텐츠', '일기', '정원', '프로필'])
            # The stories keep their row while the journals are on their way, so the menu under them stays put.
            waiting = []
            page.route('**/api/diary/community?*', lambda route: waiting.append(route))
            page.goto('https://studio.test/?page=seven-days-beatitudes', wait_until='commit')
            rail = page.locator('#sevenBeatitudes .journal-feed-rail')
            expect(rail).to_be_visible(timeout=15000)
            expect(page.locator('#sevenBeatitudes .story-own')).to_be_visible()
            while not waiting:
                page.wait_for_timeout(50)
            placed = rail.bounding_box()['y']
            for route in waiting:
                serve(route)
            expect(page.locator('#sevenBeatitudes')).not_to_contain_text('불러오는 중')
            self.assertAlmostEqual(rail.bounding_box()['y'], placed, delta=1)
            self.assertEqual(errors, [])

    def test_members_get_the_same_three_sections_without_a_plant_strip(self):
        from urllib.parse import urlsplit
        from playwright.sync_api import expect, sync_playwright
        client = self.member()
        for i in range(9):
            self.post(f'm{i}', created=i, expression='Take your time.', content='천천히 하셔도 괜찮아요.')

        def serve(route):
            request, url = route.request, urlsplit(route.request.url)
            if url.hostname != 'studio.test':
                return route.abort()
            reply = client.open(url.path + ('?' + url.query if url.query else ''), method=request.method,
                                data=request.post_data_buffer, headers={
                                    k: v for k, v in request.headers.items() if k in ('content-type', 'x-booking-request')})
            route.fulfill(status=reply.status_code, body=reply.data, content_type=reply.content_type)
        shots = os.environ.get('HOME_SHOTS')
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            for width, height in ((320, 700), (390, 844), (844, 390), (1366, 900)):
                with self.subTest(width=width):
                    self.member()
                    page = browser.new_page(viewport=dict(width=width, height=height), service_workers='block')
                    errors = []
                    page.on('pageerror', lambda e: errors.append(str(e)))
                    page.route('**/*', serve)
                    page.goto('https://studio.test/')
                    # A phone has its places in the bottom menu and a computer in the header, with no second set of buttons.
                    phone = width <= 600
                    bar = page.locator('#studioBottomMenu' if phone else '#studioHeaderNav')
                    expect(page.locator('#homeSections')).to_be_hidden()
                    expect(page.locator('#studioBottomMenu').filter(visible=True)).to_have_count(int(phone))
                    places = [bar.locator(f'[data-place={place}]') if phone else bar.locator('#'+name)
                              for place, name in (('toofish', 'dailyNav'), ('learning', 'studentNav'), ('booking', 'bookNav'))]
                    # A populated public feed must not displace a member's Overview.
                    expect(page.locator('#myLessons')).to_be_visible()
                    expect(page.locator('#journeyTab')).to_have_attribute('aria-selected', 'true')
                    expect(places[1]).to_have_attribute('aria-current', 'page')
                    expect(page.locator('#homeFeed')).to_be_hidden()
                    # A direct content-home link still opens Toofish.
                    page.goto('https://studio.test/?page=home')
                    expect(places[0]).to_have_attribute('aria-current', 'page')
                    expect(page.locator('#homeFeed')).to_be_visible()
                    expect(page.locator('#homeCalendar')).to_be_hidden()
                    edges = []
                    for at, section in enumerate(('#account' if phone else '#dailyBeatitudes', '#myLessons', '#student')):
                        # A phone keeps booking in ☰.
                        in_menu = phone and section == '#student'
                        if in_menu:
                            page.locator('#studioHeaderMenuToggle').click()
                            page.locator('.studio-adaptive-menu [data-overflow-source=bookNav]').click()
                        else:
                            places[at].click()
                        expect(page.locator(section)).to_be_visible()
                        if not in_menu:
                            expect(places[at]).to_have_attribute('aria-current', re.compile('true|page'))
                        self.assertEqual(bar.locator('[aria-current]').count(), 0 if in_menu else 1)
                        expect(page.locator('#homeNav .studio-compact-wordmark')).to_be_visible()
                        # The menu keeps every service and booking in place on each page.
                        for place in ('#dailyNav', '#studentNav', '#bookNav'):
                            expect(page.locator(place)).to_be_visible(visible=not phone)
                        expect(page.locator('#passNav')).to_be_hidden()
                        page.wait_for_timeout(600)
                        self.assert_no_plant_strip(page, section)
                        box = bar.bounding_box()
                        edges.append((round(box['x'] / 9), round(box['y']), round(box['width'] / 16)))
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 1)
                        if shots:
                            page.screenshot(path=f'{shots}/m{width}-{at}.png')
                    # The switch stays at one height, and moves sideways by a scrollbar at most.
                    self.assertLessEqual(max(edge[1] for edge in edges) - min(edge[1] for edge in edges), 2, edges)
                    self.assertLessEqual(max(edge[0] for edge in edges) - min(edge[0] for edge in edges), 1, edges)
                    # The banner opens My Learning. The logo in the footer, which a phone leaves out, leads to Toofish from another page,
                    # and from another choice in the dropdown.
                    page.locator('#homeNav').click()
                    expect(page.locator('#myLessons')).to_be_visible()
                    expect(places[1]).to_have_attribute('aria-current', re.compile('true|page'))
                    (places[0] if phone else page.locator('#footerHomeNav')).click()
                    expect(page.locator('#homePosts')).to_be_visible()
                    page.locator('#homeFeedKind').select_option('treedays', force=True)
                    expect(page.locator('#homePosts')).to_be_hidden()
                    if phone:
                        page.locator('#homeFeedKind').select_option('toofish', force=True)
                    else:
                        page.locator('#footerHomeNav').click()
                    expect(page.locator('#homePosts')).to_be_visible()
                    self.assertEqual(page.locator('#homeFeedKind').input_value(), 'toofish')
                    # Reading to the end gives fresh soil; nothing has to be pressed.
                    page.locator('#homePosts li a').first.click()
                    expect(page.locator('#dailyPostPopup')).to_be_visible()
                    with page.expect_response(lambda r: r.url.endswith('/api/studio/garden') and r.request.method == 'POST', timeout=12000) as read:
                        page.locator('.daily-reading-end').evaluate("e=>e.scrollIntoView()")
                    self.assertTrue(read.value.json()['gifts']['food'])
                    page.locator('#dailyPostPopupClose').click()
                    expect(places[0]).to_have_attribute('aria-current', re.compile('true|page'))
                    # Saving a diary feeds the plant too.
                    page.evaluate("view('studentJournalPage',false,{journalPane:'new'})")
                    expect(page.locator('#studentJournalPage .diary-publish-button')).to_be_visible()
                    page.wait_for_timeout(600)
                    self.assert_no_plant_strip(page, '#studentJournalPage')
                    page.evaluate("t=>{const e=document.querySelector('#studentJournalPage [contenteditable=true]');e.focus();document.execCommand('insertText',false,t)}", 'I went for a walk today.')
                    with page.expect_response(lambda r: '/api/student/diary' in r.url and '"publish"' in (r.request.post_data or '')) as saved:
                        page.locator('#studentJournalPage .diary-publish-button').click()
                    self.assertEqual(saved.value.status, 200)
                    self.assertEqual(client.get('/api/studio/garden').json['gifts'], dict(sun=True, water=False, food=True))
                    if shots:
                        page.wait_for_timeout(2000)
                        page.evaluate('scrollTo(0,0)')
                        page.screenshot(path=f'{shots}/m{width}-3.png')
                    # The plant itself stays on My Learning.
                    places[1].click()
                    # The plant as it was stands in until its garden is in view; only then does it grow.
                    expect(page.locator('#gardenArt svg:visible').first).to_be_attached()
                    page.locator('#gardenProgress').scroll_into_view_if_needed()
                    # A picture that is late may hold the garden back for ten seconds, most likely on the first page opened.
                    expect(page.locator('#learningGarden:not(.greenhouse-loading) #gardenArt .garden-illustration>svg')).to_be_visible(timeout=20000)
                    self.assertEqual(errors, [])
                    page.close()
            browser.close()


if __name__ == '__main__':
    unittest.main()
