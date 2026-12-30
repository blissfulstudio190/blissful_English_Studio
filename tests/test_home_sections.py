"""Content, Learning and Booking on the guest homepage, with made-up posts only."""
import base64
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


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

    def test_the_teacher_gets_no_sections(self):
        self.post('one')
        client = self.app.test_client()
        with patch('studio_home_routes.auth', return_value=True):
            page = client.get('/').get_data(as_text=True)
        self.assertNotIn('id="homeFeed"', page)
        self.assertNotIn('HOME_FEED', page)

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
        self.assertNotIn(jpeg[:80], page)
        self.post('slides', published=False, slides=[self.slide('a' * 32, picture('red'))])
        self.post('words')
        self.post('broken', attachment=dict(name='x.png', data='AAAA'))
        for ident in ('slides', 'words', 'broken', 'missing'):
            self.assertEqual(client.get('/api/post-thumbnail/' + ident).status_code, 404, ident)

    def test_three_sections_are_separate_and_connected(self):
        from playwright.sync_api import expect, sync_playwright
        from werkzeug.serving import make_server
        self.post('blue', created=9, expression="Let's touch base.", title='다시 연락해요', category='Business English',
                  slides=[self.slide('b' * 32, picture('#7da0c4')), self.slide('c' * 32, picture('pink'))])
        self.post('broken', created=8, title='사진이 깨진 글', attachment=dict(name='x.png', data='AAAA'))
        for i in range(7):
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
                        content, learning, booking = (page.locator(s) for s in ('#homeFeed', '#homeLearning', '#homeCalendar'))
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
                        self.assertLess(page.locator('#homeFeed li').first.bounding_box()['y'], 600)
                        self.assertEqual(page.locator('#homeFeed li:visible').count(), 9)
                        faces = page.locator('.home-post-face:visible').evaluate_all(
                            'es=>es.map(e=>{const r=e.getBoundingClientRect();return Math.abs(r.width-r.height)})')
                        self.assertLess(max(faces), 2)
                        tabs.nth(1).click()
                        expect(learning).to_be_visible()
                        expect(content).to_be_hidden()
                        expect(tabs.nth(1)).to_have_attribute('aria-current', 'true')
                        tabs.nth(2).click()
                        expect(booking).to_be_visible()
                        expect(page.locator('#guestTrialOpen')).to_be_visible()
                        expect(learning).to_be_hidden()
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 1)
                        tabs.first.click()
                        expect(content).to_be_visible()
                        # A picture that cannot load leaves its words.
                        page.locator('#homeFeed li').nth(1).scroll_into_view_if_needed()
                        expect(page.locator('#homeFeed li').nth(1).locator('img')).to_have_count(0)
                        self.assertEqual(errors, [])
                        page.close()
            page = browser.new_page(viewport=dict(width=390, height=844), service_workers='block')
            page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin + '/') else r.abort())
            page.goto(origin + '/')
            page.locator('#homeFeed li a').first.click()
            expect(page.locator('#dailyPostPopup')).to_be_visible()
            expect(page.locator('#dailyPostPopup')).to_contain_text("Let's touch base.")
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
        self.assertEqual((read['awarded'], read['gifts']), (True, dict(sun=True, water=False, food=False)))
        self.assertFalse(self.send(client, path, dict(post='open')).json['awarded'])
        # Eleven study activities fill the day; a diary still counts.
        for n in range(12):
            study = self.send(client, path, dict(activity='read', item_hash=f'{n:064x}')).json
        self.assertEqual((study['today'], study['gifts']), (12, dict(sun=True, water=True, food=False)))
        # An autosave is not a finished diary.
        day, saved = self.write(client)
        self.assertFalse(client.get(path).json['gifts']['food'])
        for again in range(2):
            done = self.send(client, '/api/student/diary', dict(action='publish', day=day, entry_id=day + '~' + 'a' * 32, visibility='private', manual_review=True))
            self.assertEqual(done.status_code, 200, done.json)
        full = client.get(path).json
        self.assertEqual((full['gifts'], full['counts']['diary'], full['today']), (dict(sun=True, water=True, food=True), 1, 13))
        with self.context.db() as c:
            c.execute("INSERT INTO garden_water VALUES('ha',?,'no')", (day,))
            c.execute("INSERT INTO garden_water VALUES('ha',?,'ha')", (day,))
        self.assertEqual(client.get(path).json['visitors'], 1)

    def test_members_get_the_same_three_sections_and_their_plant(self):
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
                    bar, tabs, plant = page.locator('#homeSections'), page.locator('#homeSections button'), page.locator('#plantCare')
                    expect(page.locator('#homeFeed')).to_be_visible()
                    expect(page.locator('#homeCalendar')).to_be_hidden()
                    expect(plant).to_be_visible()
                    expect(page.locator('#plantCarePlant>svg')).to_be_visible()
                    edges = []
                    for at, section in enumerate(('#account', '#myLessons', '#student')):
                        tabs.nth(at).click()
                        expect(page.locator(section)).to_be_visible()
                        expect(tabs.nth(at)).to_have_attribute('aria-current', 'true')
                        self.assertEqual(page.locator('#homeSections [aria-current]').count(), 1)
                        expect(page.locator('#homeNav .studio-compact-wordmark')).to_be_visible()
                        expect(plant).to_be_visible(visible=section != '#student')
                        page.wait_for_timeout(600)
                        box = bar.bounding_box()
                        edges.append((round(box['x'] / 9), round(box['y']), round(box['width'] / 16)))
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 1)
                        if shots:
                            page.screenshot(path=f'{shots}/m{width}-{at}.png')
                    # The switch stays at one height, and moves sideways by a scrollbar at most.
                    self.assertLessEqual(max(edge[1] for edge in edges) - min(edge[1] for edge in edges), 2, edges)
                    self.assertLessEqual(max(edge[0] for edge in edges) - min(edge[0] for edge in edges), 1, edges)
                    for mark in page.locator('.plant-care-gifts button').all():
                        self.assertTrue(mark.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                    tabs.first.click()
                    # Reading to the end gives sunlight; nothing has to be pressed.
                    page.locator('#homeFeed li a').first.click()
                    expect(page.locator('#dailyPostPopup')).to_be_visible()
                    page.locator('.daily-reading-end').evaluate("e=>e.scrollIntoView()")
                    expect(page.locator('[data-gift=sun]')).to_have_class('given', timeout=12000)
                    page.locator('#dailyPostPopupClose').click()
                    expect(tabs.first).to_have_attribute('aria-current', 'true')
                    expect(page.locator('#plantCareState')).to_have_text('햇빛을 받았어요')
                    # The food mark opens a new diary, and saving it feeds the plant where it stands.
                    page.locator('[data-gift=food]').click()
                    expect(page.locator('#studentJournalPage .diary-publish-button')).to_be_visible()
                    expect(plant).to_be_visible()
                    page.evaluate("t=>{const e=document.querySelector('#studentJournalPage [contenteditable=true]');e.focus();document.execCommand('insertText',false,t)}", 'I went for a walk today.')
                    page.locator('#studentJournalPage .diary-publish-button').click()
                    expect(page.locator('[data-gift=food]')).to_have_class('given')
                    expect(page.locator('#plantCareState')).to_have_text('햇빛과 양분을 받았어요')
                    if shots:
                        page.wait_for_timeout(2000)
                        page.evaluate('scrollTo(0,0)')
                        page.screenshot(path=f'{shots}/m{width}-3.png')
                    page.locator('#plantCarePlant').click()
                    expect(page.locator('#myLessons')).to_be_visible()
                    self.assertEqual(errors, [])
                    page.close()
            browser.close()


if __name__ == '__main__':
    unittest.main()
