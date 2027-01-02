"""Site-wide layout, type and role rules against the real app, database and pages. Synthetic data only."""
import json
import os
import re
import tempfile
import time
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

STUDENT_VIEWS = [
    ('account', None), ('student', None), ('myLessons', 'journey'), ('myLessons', 'lessons'), ('myLessons', 'vocab'),
    ('myLessons', 'speaking'), ('studentMaterialsPage', None), ('studentJournalPage', None), ('profile', None),
    ('passes', None), ('dailyBeatitudes', None), ('sevenBeatitudes', None), ('neighborsPage', None), ('about', None),
    ('reviews', None), ('teacherReaderPage', None)]
TEACHER_VIEWS = [
    ('teacher', None), ('teacherNotesPage', None), ('teacherLibraryPage', None), ('extras', None), ('teacherProfile', None),
    ('teacherMessagesPage', None), ('accountingPage', None), ('teacherReaderPage', None), ('dailyBeatitudes', None),
    ('sevenBeatitudes', None), ('studentJournalPage', None), ('reviews', None), ('about', None)]

# Titles and buttons with a face or weight other than Georgia / Gowun Dodum at 400, controls outside the
# window, and a page title that leaves the column of its own section. The small names and dates of the
# teacher's week use the plain, bolder interface face so that they can be read on a phone.
AUDIT = r'''()=>{
 const shown=e=>e.checkVisibility({contentVisibilityAuto:true,visibilityProperty:true})&&e.getBoundingClientRect().width>1;
 const name=e=>(e.id?'#'+e.id:e.tagName.toLowerCase()+'.'+e.className)+' '+(e.textContent||'').trim().slice(0,24);
 const type=[],outside=[],width=document.documentElement.clientWidth;
 for(const e of document.querySelectorAll('button,[role=tab],summary,h1,h2,h3,h4')){
  if(!shown(e)||e.closest('.rich-editor,.rich-render,.diary-rich-editor,.rich-toolbar,.reader-paper,#weekGrid'))continue;
  const walk=document.createTreeWalker(e,NodeFilter.SHOW_TEXT);
  for(let n;n=walk.nextNode();){
   const host=n.parentElement;
   if(!/[A-Za-z\uac00-\ud7af]/.test(n.data)||!shown(host)||host!==e&&host.closest('.tiny,small,p,input,select,label'))continue;
   const css=getComputedStyle(host),faces=css.fontFamily.split(',').map(f=>f.replace(/"/g,'').trim());
   const latin=/Georgia/.test(faces[0]),hangul=faces.find(f=>!/Georgia/.test(f))==='Gowun Dodum';
   if(css.fontWeight!=='400'||/[A-Za-z]/.test(n.data)&&!latin||/[\uac00-\ud7af]/.test(n.data)&&!hangul){
    type.push([name(e),css.fontFamily.slice(0,40),css.fontWeight]);break}
  }
 }
 for(const e of document.querySelectorAll('main button,main input,main select,main h1,main h2')){
  const r=e.getBoundingClientRect();
  if(!shown(e)||r.left>=-1&&r.right<=width+1)continue;
  let clipped=false;for(let p=e.parentElement;p&&p!==document.body;p=p.parentElement)clipped||=/auto|scroll|hidden|clip/.test(getComputedStyle(p).overflowX);
  if(!clipped)outside.push([name(e),r.left,r.right]);
 }
 const section=[...document.querySelectorAll('main.wrap>section')].find(shown),blocks=[...section.children].filter(e=>shown(e)&&getComputedStyle(e).display!=='contents');
 const edges=blocks.map(e=>e.getBoundingClientRect()),left=Math.min(...edges.map(r=>r.left)),right=Math.max(...edges.map(r=>r.right));
 const heading=blocks.find(e=>e.matches('.hero,.teacher-page-heading,.journal-heading')),title=heading?.getBoundingClientRect();
 return {section:section.id,type,outside,sideways:document.documentElement.scrollWidth-width,
  heading:title?[Math.round(title.left-left),Math.round(right-title.right)]:[0,0]};
}'''


class LayoutConsistency(unittest.TestCase):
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
        cls.now = datetime(2026, 12, 26, 12, 0, tzinfo=app.KST)
        stamp = cls.now.timestamp()
        from studio_reader_library import reader_library_store
        with app.db() as c:
            for ident, person in (('ha', 'Casey Sample'), ('no', 'Robin Sample')):
                c.execute("""INSERT INTO students(id,name,email,password_hash,created,verified)
                             VALUES(?,?,?,'x',?,1)""", (ident, person, ident + '@example.invalid', stamp))
            for n, start in enumerate(('10:00', '11:00', '13:00', '15:00')):
                c.execute("""INSERT INTO bookings(id,date,start,end,duration,name,status,student_id,lesson_location,created)
                             VALUES(?,'2026-12-29',?,?,50,'Casey Sample','paid','ha','yeongdeungpo',?)""",
                          (f'lesson{n}', start, start[:2] + ':50', stamp))
            for title in ('A short story', '새 단어 추가'):
                reader_library_store(c, 'ha', title + '.txt', title.encode(), [dict(page=1, text='The river was quiet.')],
                                     time.time(), title=title)
            # The page's clock stands still, so the documents were added on its day. Expiry keeps the real clock.
            c.execute('UPDATE reader_library SET created=?,accessed=?', (stamp, stamp))
            c.execute("INSERT INTO studio_items(id,kind,owner,payload,created) VALUES('post','daily_marketing','public_marketing',?,?)", (
                json.dumps(dict(source='직접 작성', category='Daily English', url='', title='Make time for a walk',
                                expression='make time', content='A short reflection.', published=True, cta=False,
                                shareable=True, rich='', attachment=None)), stamp))
            c.commit()

    def client(self, **session):
        client = self.studio.app.test_client()
        with client.session_transaction() as sess:
            sess.update(session)
        return client

    def open(self, browser, client, width, height, query='', *, touch=False):
        def serve(route):
            request, url = route.request, urlsplit(route.request.url)
            if url.hostname != 'studio.test':
                return route.abort()
            reply = client.open(url.path + ('?' + url.query if url.query else ''), method=request.method,
                                data=request.post_data_buffer, headers={
                                    k: v for k, v in request.headers.items() if k in ('content-type', 'x-booking-request')})
            route.fulfill(status=reply.status_code, body=reply.data, content_type=reply.content_type)
        page = browser.new_page(viewport=dict(width=width, height=height), service_workers='block',
                                **(dict(is_mobile=True, has_touch=True, device_scale_factor=2) if touch else {}))
        page.clock.set_fixed_time(self.now)
        page.on('pageerror', lambda error: self.errors.append(str(error)))
        page.route('**/*', serve)
        page.goto('https://studio.test/' + query, wait_until='domcontentloaded')
        page.wait_for_function("typeof view==='function'&&typeof sessionReady!=='undefined'&&sessionReady")
        return page

    def browse(self):
        """The real clock would move bookings and the open month."""
        self.errors = []
        self.addCleanup(lambda: self.assertEqual(self.errors, []))
        fixed = patch('studio_request_context.now', return_value=self.now)
        fixed.start()
        self.addCleanup(fixed.stop)
        pw = sync_playwright().start()
        self.addCleanup(pw.stop)
        browser = pw.chromium.launch()
        self.addCleanup(browser.close)
        return browser

    def check_views(self, client, views):
        browser = self.browse()
        # 683 x 425 is a 1366 x 850 window at 200% zoom.
        for width, height in ((1366, 850), (390, 844), (320, 700), (844, 390), (683, 425)):
            page = self.open(browser, client, width, height)
            for view, tab in views:
                with self.subTest(view=view, tab=tab, width=width):
                    page.evaluate('([v,t])=>view(v,false,t?{learningTab:t}:{})', [view, tab])
                    page.wait_for_timeout(250)
                    result = page.evaluate(AUDIT)
                    # A tab row folds into its menu a moment after the page shows, later on a busy machine.
                    # Whatever still sticks out after three seconds fails.
                    for _ in range(12):
                        if not result['outside']:
                            break
                        page.wait_for_timeout(250)
                        result = page.evaluate(AUDIT)
                    self.assertEqual(result['type'], [])
                    self.assertEqual(result['outside'], [])
                    self.assertLessEqual(result['sideways'], 1)
                    self.assertTrue(all(-1 <= gap <= 2 for gap in result['heading']), result)
            page.close()

    def test_daily_shortcuts_and_speaking_menu_with_saved_work(self):
        """Saved work must not reveal recent document or diary details on the dashboard."""
        from studio_diary_schema import ensure_diary_schema
        from studio_reader_library import reader_library_store
        owner, entry = 'resume', '2026-12-25~' + '3' * 32
        with self.studio.db() as c:
            ensure_diary_schema(c)
            c.execute("INSERT INTO students(id,name,email,password_hash,created,verified) VALUES(?,?,?,'x',?,1)",
                      (owner, 'Casey', 'resume@example.invalid', time.time()))
            doc = reader_library_store(c, owner, 'A Winter Walk.txt', b'walk',
                                       [dict(page=1, text='A quiet morning.'), dict(page=2, text='We stopped at the lake.')], time.time())
            c.execute('UPDATE reader_library SET position_page=1, position_offset=3 WHERE id=?', (doc,))
            c.execute('INSERT INTO private_diary(owner,day,original,updated) VALUES(?,?,?,?)',
                      (owner, entry, 'I went for a winter walk.', '2026-12-25T15:00:00'))
            c.commit()
        browser = self.browse()
        client = self.client(student_id=owner, student_version=0)
        for width, height in ((1366, 850), (320, 740)):
            with self.subTest(width=width):
                page = self.open(browser, client, width, height, touch=width < 600)
                daily = page.locator('.learning-daily')
                shortcuts = daily.locator('#todayLearning button:visible')
                expect(shortcuts).to_have_text(['My Journal', 'Reader', 'My Notebook'], timeout=20000)
                expect(page.locator('#learningInsights, [data-resume], #myLessons > #myLessonTabs')).to_have_count(0)
                expect(daily).not_to_contain_text('A Winter Walk')
                expect(daily).not_to_contain_text('I went for a winter walk.')
                # Read a single layout frame so loading fonts or the next lesson cannot move the row between samples.
                page.evaluate('document.fonts.ready')
                boxes = shortcuts.evaluate_all("buttons => buttons.map(b => b.getBoundingClientRect().toJSON())")
                self.assertEqual(len(boxes), 3)
                self.assertEqual(len({box['y'] for box in boxes}), 1, boxes)
                for box in boxes:
                    self.assertGreaterEqual(box['height'], 43.5)
                    self.assertTrue(0 <= box['x'] <= width - box['width'] + 1)
                daily.locator('summary').first.click()
                expect(shortcuts).to_have_count(0)
                daily.locator('summary').first.click()
                expect(shortcuts).to_have_count(3)
                for index, target in enumerate(('#studentJournalPage', '#teacherReaderPage', '#notesPanel')):
                    shortcuts.nth(index).click()
                    expect(page.locator(target)).to_be_visible()
                    self.assertNotIn(doc, page.url)
                    self.assertNotIn(entry, page.url)
                    page.locator('#studentNav, #studioBottomMenu [data-place=learning]').filter(visible=True).first.click()
                    expect(daily).to_be_visible()
                page.locator('#studioHeaderMenuToggle').click()
                page.locator('[data-shortcut=speaking]').click()
                expect(page.locator('#speakingSimulationPanel')).to_be_visible()
                expect(page.locator('#myLessonTabs')).to_be_hidden()
                page.close()
        other = self.open(browser, self.client(student_id='no', student_version=0), 390, 844)
        expect(other.locator('#todayLearning')).to_be_visible()
        expect(other.locator('#todayLearning button:visible')).to_have_text(['My Journal', 'Reader', 'My Notebook'], timeout=20000)
        other.close()

    def test_student_pages_share_type_and_edges(self):
        self.check_views(self.client(student_id='ha', student_version=0), STUDENT_VIEWS)

    def test_teacher_pages_share_type_and_edges(self):
        self.check_views(self.client(teacher=True), TEACHER_VIEWS)

    def test_favbread_opens_shared_journals_for_every_account(self):
        """Members, trial guests, visitors and the studio all get the journal list. Gardens are on Treedays."""
        with self.studio.db() as c:
            c.execute("""INSERT OR IGNORE INTO students(id,name,email,password_hash,created,verified)
                         VALUES('trialguest_demo','Jamie Sample','trialguest_demo@guest.blissful.invalid','x',?,1)""", (self.now.timestamp(),))
            c.commit()
        browser = self.browse()
        accounts = dict(member=dict(student_id='ha', student_version=0), trial=dict(student_id='trialguest_demo', student_version=0),
                        visitor={}, studio=dict(teacher=True))
        for account, session in accounts.items():
            client = self.client(**session)
            for route in ('favbread', 'seven-days-beatitudes'):
                with self.subTest(account=account, route=route):
                    page = self.open(browser, client, 1366, 850, '?page=' + route)
                    expect(page.locator('#sevenBeatitudes')).to_be_visible()
                    expect(page.locator('#neighborsPage')).to_be_hidden()
                    page.close()
        page = self.open(browser, self.client(**accounts['member']), 1366, 850)
        # The three services stand in the menu themselves, in the phone's order. Nothing is behind 커뮤니티.
        places = [page.locator(s) for s in ('#studentNav', '#dailyNav', '#favbreadNav', '#neighborsNav', '#bookNav')]
        for place, label in zip(places, ('My Learning', 'Toofish', 'Favbread', 'Treedays', '수업 예약')):
            expect(place).to_be_visible()
            expect(place).to_have_text(label)
        lefts = [place.bounding_box()['x'] for place in places]
        self.assertEqual(lefts, sorted(lefts))
        # Tabbing between these services follows their visible order.
        places[0].focus()
        for place in places[1:]:
            page.keyboard.press('Tab')
            expect(place).to_be_focused()
        page.locator('#favbreadNav').click()
        expect(page.locator('#sevenBeatitudes')).to_be_visible()
        expect(page.locator('#favbreadNav')).to_have_attribute('aria-current', 'page')
        # After one day was chosen, the menu brings the whole list back.
        page.get_by_role('button', name='날짜 검색', exact=True).click()
        day = page.get_by_label('일기 날짜 검색')
        day.fill('2026-12-01')
        page.locator('#favbreadNav').click()
        expect(day).to_have_value('')
        # The class reviews are in ☰, beside passes and the member's own page.
        page.locator('#studioHeaderMenuToggle').click()
        menu = page.locator('#studioHeaderNav>.studio-adaptive-menu')
        for label in ('수강권 충전', '프로필', '수강 후기', '로그아웃'):
            expect(menu.get_by_role('button', name=label, exact=True)).to_be_visible()
        menu.get_by_role('button', name='수강 후기', exact=True).click()
        expect(page.locator('#reviews')).to_be_visible()
        page.locator('#neighborsNav').click()
        expect(page.locator('#neighborsPage')).to_be_visible()
        expect(page.locator('#neighborsNav')).to_have_attribute('aria-current', 'page')
        # My Learning stays at the top on every page.
        expect(page.locator('#studentNav')).to_have_text('My Learning')
        page.locator('#studentNav').click()
        expect(page.locator('#myLessons')).to_be_visible()
        # A visitor's entry keeps leading to the shared journals.
        page = self.open(browser, self.client(), 1366, 850, '?page=about')
        for place, name, target in (('#neighborsNav', 'Treedays', '#neighborsPage'), ('#favbreadNav', 'Favbread', '#sevenBeatitudes')):
            expect(page.locator(place)).to_have_text(name)
            page.locator(place).click()
            expect(page.locator(target)).to_be_visible()
        # A visitor's ☰ ends the row, after 로그인, and holds the class reviews.
        toggle = page.locator('#studioHeaderMenuToggle')
        self.assertGreater(toggle.bounding_box()['x'], page.locator('#headerStudentSignIn').bounding_box()['x'])
        expect(page.locator('#reviewNav')).to_be_hidden()
        toggle.click()
        page.locator('.studio-adaptive-menu').get_by_role('button', name='수강 후기', exact=True).click()
        expect(page.locator('#reviews')).to_be_visible()

    def test_shadowing_follows_the_column_of_the_opened_post(self):
        """Opening practice keeps the post's own size and face, and the player stays low in a narrow column."""
        browser = self.browse()
        measure = """()=>{const q=s=>document.querySelector('#dailyPostPopup '+s),c=getComputedStyle(q('.daily-text')),p=q('.practice-steps');
            const shown=[...p?.querySelectorAll('button,summary')||[]].filter(e=>e.checkVisibility()&&!e.closest('.reader-settings-panel'));
            const row=e=>Math.round((e.getBoundingClientRect().top+e.getBoundingClientRect().bottom)/2);
            return {type:c.fontSize+c.fontFamily+c.lineHeight,heights:shown.map(e=>Math.round(e.getBoundingClientRect().height)),
                rows:new Set(shown.map(row)).size,fits:shown.every(e=>e.scrollWidth<=e.clientWidth+1),
                inside:!p||shown.every(e=>e.getBoundingClientRect().right<=p.getBoundingClientRect().right)}}"""
        for width, height in ((1440, 900), (1280, 720), (768, 1024), (360, 740), (320, 640)):
            with self.subTest(width=width):
                page = self.open(browser, self.client(student_id='ha', student_version=0), width, height, '?page=daily-beatitudes')
                expect(page.locator('#dailyPosts .daily-post').first).to_be_visible()
                page.evaluate("openDailyPostPopup({...dailyRows[0],content:'I walk every evening.\\nIt clears my head.\\nI feel better at home.'})")
                before = page.evaluate(measure)
                toggle = page.locator('#dailyPostPopup .study-shadow-toggle')
                toggle.click()
                expect(page.locator('#dailyPostPopup .practice-steps')).to_be_visible()
                page.locator('#dailyPostPopup .practice-step-stop').evaluate('e=>{e.hidden=false}')
                after = page.evaluate(measure)
                self.assertEqual(after['type'], before['type'])
                self.assertEqual(set(after['heights']), {44})
                self.assertLessEqual(after['rows'], 2)
                self.assertTrue(after['fits'] and after['inside'], after)
                # A size counts only once the member picks it, and 기본 gives the post's own size back.
                size = page.locator('#dailyPostPopup .study-reading-size select')
                self.assertEqual(size.input_value(), '')
                size.evaluate("e=>{e.value='28';e.dispatchEvent(new Event('change'))}")
                expect(page.locator('#dailyPostPopup .daily-text')).to_have_css('font-size', '28px')
                self.assertEqual(page.evaluate("Object.keys(localStorage).filter(k=>k.startsWith('studio:reading-size')).length"), 1)
                size.evaluate("e=>{e.value='';e.dispatchEvent(new Event('change'))}")
                self.assertEqual(page.evaluate(measure)['type'], before['type'])
                self.assertEqual(page.evaluate("Object.keys(localStorage).filter(k=>k.startsWith('studio:reading-size')).length"), 0)
                page.close()

    def test_titles_and_row_actions_fit_their_card(self):
        browser = self.browse()
        for width, height in ((1920, 1080), (1366, 850), (390, 844)):
            with self.subTest(width=width):
                page = self.open(browser, self.client(student_id='ha', student_version=0), width, height)
                page.evaluate("view('student')")
                expect(page.locator('#student .booking-reserve-step h2')).to_have_css('font-size', '17px')
                expect(page.locator('#student .booking-picker .step h2').first).to_have_css('font-size', '17px')
                actions = page.evaluate("""()=>{view('myLessons',false,{learningTab:'lessons'});const box=make('div','lesson-record-actions');
                    box.append(button('수업 일지 보기','secondary'),button('숙제하기','primary'));$('#studentRecords').append(box);
                    return [...box.children].map(e=>e.getBoundingClientRect().width)}""")
                self.assertLessEqual(max(actions), 220.5)
                self.assertAlmostEqual(*actions, delta=1)
                # 저장 and 등록하기 stop at 320px in a wide form and fill a phone; buying keeps its own size.
                page.evaluate("async()=>{view('reviews');await loadReviews();document.querySelector('#reviewForm').classList.remove('hidden')}")
                form = page.locator('#reviewForm')
                submit = form.locator('button.primary').bounding_box()['width']
                if width < 600:
                    self.assertGreater(submit, 300)
                else:
                    self.assertAlmostEqual(submit, 320, delta=1)
                page.evaluate("document.querySelector('#acctDialog,#recoveryDialog').showModal()")
                wide = page.locator('dialog[open] button:is(.primary,.full):visible').evaluate_all('b=>b.map(e=>e.offsetWidth)')
                self.assertLessEqual(max(wide, default=0), 320)
                page.close()

    def test_booking_tabs_are_equal_and_keep_labels_on_one_row(self):
        """Both booking destinations stay adjacent and usable on the actual page."""
        browser = self.browse()
        for width, height in ((320, 700), (390, 844), (844, 390), (1366, 850)):
            with self.subTest(width=width):
                page = self.open(browser, self.client(student_id='ha', student_version=0), width, height, '?page=booking')
                page.evaluate("view('student')")
                tabs = page.locator('#student .booking-tab-menu>button')
                expect(tabs).to_have_count(2)
                expect(tabs.last).to_be_visible()
                page.evaluate('document.fonts.ready')
                measurements = tabs.evaluate_all("""els=>els.map(e=>{
                    const r=e.getBoundingClientRect(),label=e.querySelector('span'),range=document.createRange();
                    range.selectNodeContents(label);
                    return {x:r.left,y:r.top,w:r.width,h:r.height,right:r.right,
                            font:parseFloat(getComputedStyle(e).fontSize),
                            lines:range.getClientRects().length,overflow:e.scrollWidth-e.clientWidth}
                })""")
                a, b = measurements
                self.assertAlmostEqual(a['y'], b['y'], delta=1)
                self.assertAlmostEqual(a['w'], b['w'], delta=1)
                self.assertAlmostEqual(a['h'], b['h'], delta=1)
                self.assertAlmostEqual(b['x']-a['right'], 8, delta=1)
                self.assertTrue(all(m['h'] >= 44 and m['font'] >= 16 and m['lines'] == 1 and m['overflow'] <= 1
                                    for m in measurements), measurements)
                tabs.last.click()
                expect(tabs.last).to_have_attribute('aria-pressed', 'true')
                expect(page.locator('#upcomingCard')).to_be_visible()
                tabs.first.click()
                expect(tabs.first).to_have_attribute('aria-pressed', 'true')
                expect(page.locator('#bookingForm')).to_be_visible()
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 1)
                page.close()

    def test_compact_peer_tabs_and_pager_on_touch_viewports(self):
        """Measure actual role-gated controls, including the narrow touch layout."""
        browser = self.browse()
        for width,height,touch in ((320,700,True),(390,844,True),(844,390,True),(1366,850,False)):
            with self.subTest(width=width):
                page = self.open(browser, self.client(student_id='ha',student_version=0),
                                 width,height,'?page=my-lessons&tab=journey',touch=touch)
                page.evaluate('document.fonts.ready')
                tabs=page.locator('#myLessonTabs button:visible')
                expect(tabs.first).to_be_visible()
                # The bilingual secondary line is intentional. Each main label
                # may wrap at the space after My on narrow screens.
                labels=tabs.evaluate_all("""es=>es.map(e=>{
                    const s=e.querySelector('span[data-ko]'),r=e.getBoundingClientRect(),range=document.createRange();
                    range.selectNode(s.firstChild);
                    return {y:Math.round(r.top),h:r.height,lines:range.getClientRects().length,
                        overflow:e.scrollWidth-e.clientWidth}
                })""")
                self.assertTrue(all(1<=m['lines']<=2 and m['h']>=44 and m['overflow']<=1 for m in labels),labels)
                rows={m['y'] for m in labels}
                if len(labels)>1:
                    self.assertTrue(all(sum(m['y']==y for m in labels)>1 for y in rows),labels)

                def equal_pair(selector):
                    items=page.locator(selector+' >button:visible')
                    expect(items).to_have_count(2)
                    expect(items.last).to_be_visible()
                    boxes=items.evaluate_all("""es=>es.map(e=>{const r=e.getBoundingClientRect();
                        return {x:r.x,y:r.y,w:r.width,h:r.height,right:r.right,overflow:e.scrollWidth-e.clientWidth}})""")
                    a,b=boxes
                    for key in ('y','w','h'):
                        self.assertAlmostEqual(a[key],b[key],delta=1,msg=boxes)
                    self.assertTrue(all(m['h']>=44 and m['overflow']<=1 for m in boxes),boxes)
                    self.assertAlmostEqual(b['x']-a['right'],4,delta=1)
                page.evaluate("view('myLessons',false,{learningTab:'lessons'})")
                expect(page.locator('#lessonWorkspaceTabs')).to_be_visible()
                equal_pair('#lessonWorkspaceTabs')
                page.evaluate("view('profile');selectProfilePane('reservations')")
                equal_pair('#profile .profile-submenu[data-profile-submenu=reservations]')
                history=page.locator('#profile .profile-submenu[data-profile-submenu=reservations] >button').last
                history.click()
                expect(history).to_have_attribute('aria-pressed','true')
                page.evaluate("view('studentJournalPage',false,{journalPane:'new'})")
                expect(page.locator('#studentJournalPage')).to_be_visible()
                # The section appears before its async journal fetch replaces
                # the loading content. Wait for the actual editor's pager to
                # mount before appending our synthetic pagination fixture.
                expect(page.locator('#journalFixPager')).to_be_attached()
                # Use the shared production pager with a synthetic multi-page
                # correction result; the full diary suite tests real correction navigation.
                page.evaluate("""()=>{const nav=document.createElement('nav');nav.className='journal-fix-pager';
                    nav.id='auditFixPager';document.querySelector('#studentJournalPage').append(nav);
                    studioPager(nav,{page:5,total:23},n=>nav.dataset.chosen=n,'arrows')}""")
                pager=page.locator('#auditFixPager')
                expect(pager).to_be_visible()
                self.assertTrue(pager.locator('button').evaluate_all("""es=>{const r=es[0].getBoundingClientRect();
                    return es.every(e=>{const b=e.getBoundingClientRect();return Math.abs(b.top-r.top)<1&&b.width>=44&&b.height>=44})}"""))
                pager.get_by_role('button',name='다음 페이지').click()
                expect(pager).to_have_attribute('data-chosen','6')
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'),1)
                if os.environ.get('STUDIO_SHOTS'):
                    page.screenshot(path=os.environ['STUDIO_SHOTS']+f'/compact-peer-tabs-{width}.png')
                page.close()

    def test_teacher_material_form_matches_shared_control_size(self):
        browser=self.browse()
        for width,height in ((390,844),(1366,850)):
            with self.subTest(width=width):
                page=self.open(browser,self.client(teacher=True),width,height,touch=width<600)
                page.evaluate("openTeacherMaterials('ha')")
                expect(page.locator('#adminMaterialsPage')).to_be_visible()
                page.locator('#adminNewMaterial').click()
                form=page.locator('#materialNoteForm')
                expect(form).to_be_visible()
                for field in form.locator('label > :is(input[type=text],input:not([type]),select):visible').all():
                    self.assertGreaterEqual(field.bounding_box()['height'],44)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'),1)
                page.close()

    def test_support_chat_from_home_and_booking(self):
        browser=self.browse()
        shots=os.environ.get('SAME_DAY_PREVIEW')
        for width,height,member in [(390,844,False),(1366,850,False),(320,700,True),(844,390,True),(1366,850,True)]:
            with self.subTest(width=width,member=member):
                client=self.client(student_id='ha',student_version=0) if member else self.client()
                client.environ_base['REMOTE_ADDR']=f'192.0.2.{20+[(390,False),(1366,False),(320,True),(844,True),(1366,True)].index((width,member))}'
                page=self.open(browser,client,width,height,'?page=booking' if member else '?page=login')
                if not member:
                    page.goto('https://studio.test/')
                page.set_default_timeout(5000)
                if width==320:
                    page.add_style_tag(content='html{font-size:125%!important}')
                page.wait_for_function("!document.documentElement.matches('[data-loading],[data-switching]')")
                page.wait_for_timeout(400)
                if shots:
                    page.screenshot(path=f'{shots}/support-home-{width}-{int(member)}.png')
                launcher=page.locator('#supportFloat')
                expect(page.locator('#supportNav')).to_be_hidden()
                expect(page.locator('#contactCenterOpen')).to_be_hidden()
                def open_support():
                    if member:
                        expect(launcher).to_be_hidden()
                        page.locator('#studioHeaderMenuToggle').click()
                        panel=page.locator('#studioHeaderOptions')
                        support=panel.get_by_role('button',name='고객센터',exact=True)
                        expect(support).to_have_count(1)
                        support.scroll_into_view_if_needed()
                        if shots:
                            page.screenshot(path=f'{shots}/menu-support-{width}-{int(member)}.png')
                        support.click()
                        expect(panel).to_be_hidden()
                    else:
                        page.evaluate('window.scrollTo(0,0)')
                        geometry='el=>{const r=el.getBoundingClientRect();return [r.x,r.y,r.width,r.height]}'
                        x,y,w,h=launcher.evaluate(geometry)
                        self.assertGreaterEqual(w,44)
                        self.assertGreaterEqual(h,44)
                        self.assertLessEqual(x,20)
                        self.assertLessEqual(height-y-h,30)
                        self.assertEqual(launcher.evaluate("el=>getComputedStyle(el).backgroundColor"),'rgb(230, 220, 242)')
                        # It stays in one place and in sight, even above other controls.
                        for top in ('document.body.scrollHeight','document.body.scrollHeight/2','0'):
                            page.evaluate(f'window.scrollTo(0,{top})')
                            page.wait_for_timeout(100)
                            expect(launcher).to_be_visible()
                            self.assertEqual(launcher.evaluate(geometry),[x,y,w,h])
                        # At the end of the page every footer link is clear of it.
                        page.evaluate('window.scrollTo(0,document.body.scrollHeight)')
                        for link in page.locator('footer :is(a,button):visible').all():
                            self.assertTrue(link.evaluate('''el=>{const a=el.getBoundingClientRect(),b=document.querySelector('#supportFloat').getBoundingClientRect();
                             return a.right<=b.left||a.left>=b.right||a.bottom<=b.top||a.top>=b.bottom}'''),link.inner_text())
                        page.evaluate('window.scrollTo(0,0)')
                        launcher.click()
                desk=page.locator('#learningToolsDialog')
                open_support()
                expect(desk).to_be_visible()
                expect(launcher).to_be_hidden()
                page.keyboard.press('Escape')
                expect(desk).to_be_hidden()
                open_support()
                expect(desk).to_be_visible()
                expect(desk.locator('[name=title]')).to_have_count(0)
                faq=desk.locator('.support-faq')
                requests=[]
                page.on('request',lambda r: requests.append(r.url) if r.method=='POST' and '/studio/contact' in r.url else None)
                desk.locator('textarea').fill('작성 중인 문의')
                faq.get_by_text('자주 묻는 질문 (FAQ)',exact=True).click()
                expect(faq.locator('button[data-key]')).to_have_count(10)
                cancel=faq.locator('button[data-key=cancel]')
                cancel.click()
                expect(cancel).to_have_attribute('aria-expanded','true')
                expect(faq.locator('.support-guide')).to_contain_text('25분 수업은 수강권이 돌아오지 않고')
                expect(faq.locator('.support-guide')).to_contain_text('0.5회')
                self.assertTrue(desk.evaluate('d=>d.scrollWidth<=d.clientWidth+1'))
                if shots:
                    desk.screenshot(path=f'{shots}/faq-{width}-{int(member)}.png')
                desk.get_by_role('button',name='English',exact=True).click()
                expect(faq.locator('summary')).to_have_text('Frequently asked questions')
                expect(faq.locator('.support-guide')).to_contain_text('25-minute lesson returns no credit')
                faq.locator('button[data-key=trial]').click()
                expect(cancel).to_have_attribute('aria-expanded','false')
                expect(faq.locator('.support-guide')).to_contain_text('50-minute trial pass')
                faq.locator('summary').click()
                expect(desk.locator('textarea')).to_have_value('작성 중인 문의')
                self.assertEqual(requests,[])
                desk.get_by_role('button',name='한국어').click()
                desk.get_by_role('button',name='예약 변경',exact=True).click()
                expect(desk.locator('.support-guide')).to_contain_text('48시간')
                if shots:
                    desk.screenshot(path=f'{shots}/support-guide-{width}-{int(member)}.png')
                self.assertTrue(desk.evaluate('d=>d.scrollWidth<=d.clientWidth+1'))
                desk.get_by_role('button',name='English',exact=True).click()
                expect(desk.locator('.support-guide')).to_contain_text('48 hours')
                if member:
                    desk.get_by_role('button',name='My bookings').click()
                    expect(page.locator('#upcomingCard')).to_be_visible()
                elif width==390:
                    desk.get_by_role('button',name='한국어').click()
                    desk.locator('textarea').fill('예약 확인 요청')
                    desk.locator('[name=email]').fill('example@example.com')
                    desk.get_by_role('button',name='상담원에게 문의').click()
                    expect(desk.locator('.support-state').first).to_contain_text('상담원 확인 중')
                    page.reload()
                    page.wait_for_function("typeof sessionReady!=='undefined'&&sessionReady")
                    open_support()
                    expect(desk.locator('.support-log')).to_contain_text('예약 확인 요청')
                page.close()

    def test_signed_in_support_is_menu_only_across_views(self):
        browser=self.browse()
        for width,height in ((390,844),(1366,850),(844,390)):
            for teacher in (False,True):
                with self.subTest(width=width,teacher=teacher):
                    client=self.client(teacher=True) if teacher else self.client(student_id='ha',student_version=0)
                    client.environ_base['REMOTE_ADDR']=f'192.0.2.{30+[390,1366,844].index(width)*2+int(teacher)}'
                    page=self.open(browser,client,width,height)
                    for view_name in (('teacher','dailyBeatitudes','sevenBeatitudes') if teacher else ('student','dailyBeatitudes','sevenBeatitudes')):
                        page.evaluate('(name)=>view(name)',view_name)
                        expect(page.locator('#supportFloat')).to_be_hidden()
                        expect(page.locator('#supportNav')).to_be_hidden()
                        expect(page.locator('#contactCenterOpen')).to_be_hidden()
                        page.locator('#studioHeaderMenuToggle').click()
                        support=page.locator('#studioHeaderOptions').get_by_role('button',name='고객센터',exact=True)
                        expect(support).to_have_count(1)
                        support.click()
                        expect(page.locator('#learningToolsDialog')).to_be_visible()
                        page.locator('#learningToolsClose').click()
                    page.close()
    def test_short_contact_link_directly_opens_existing_support_for_guest_and_member(self):
        browser = self.browse()
        for member in (False, True):
            with self.subTest(member=member):
                client = self.client(student_id='ha', student_version=0) if member else self.client()
                # route.fulfill cannot follow a synthetic host's HTTP redirect.
                # Assert the real Flask redirect first, then load its exact target in the browser fixture.
                redirected = client.get('/contact?from=kakao')
                self.assertEqual(redirected.status_code, 302)
                page = self.open(browser, client, 390, 844, redirected.headers['Location'].lstrip('/'))
                desk = page.locator('#learningToolsDialog')
                expect(desk).to_be_visible()
                expect(desk.locator('textarea')).to_be_visible()
                expect(desk.locator('[name=email]')).to_have_count(0 if member else 1)
                page.locator('#learningToolsClose').click()
                expect(desk).to_be_hidden()
                if not member:
                    expect(page.locator('#account')).to_be_visible()
                page.close()

    def test_support_consent_history_and_agent_handoff(self):
        import studio_contact_agent as agent
        from test_contact_agent import provider
        client=self.client(student_id='ha',student_version=0)
        # Keep this session's history quota independent of the guest/booking matrix.
        client.environ_base['REMOTE_ADDR']='192.0.2.18'
        page=self.open(self.browse(),client,390,844,'?page=home&entry=contactCenterOpen')
        desk=page.locator('#learningToolsDialog')
        expect(desk).to_be_visible()
        page.locator('#learningToolsClose').click()
        page.evaluate('config.contactAI=true')
        page.locator('#studioHeaderMenuToggle').click()
        page.locator('#studioHeaderOptions').get_by_role('button',name='고객센터',exact=True).click()
        expect(desk.locator('[name=email]')).to_have_count(0)
        with patch.dict(os.environ,ANTHROPIC_API_KEY='mock',CONTACT_AI_APPROVED='1'),patch.object(agent,'urlopen',return_value=provider('answer','구매 내역에서 확인할 수 있어요.')) as call:
            desk.locator('textarea').fill('결제한 주문은 어디서 볼 수 있나요?')
            desk.locator('.support-privacy summary').click()
            call.assert_not_called()
            desk.get_by_role('button',name='동의하고 AI 상담 시작').click()
            expect(desk.locator('.support-state').first).to_contain_text('AI 답변 완료')
            expect(desk.locator('.support-answer').first).to_contain_text('구매 내역')
            expect(desk.get_by_role('button',name='AI 상담',exact=True)).to_be_visible()
            desk.get_by_role('button',name='상담원 연결',exact=True).first.click()
            expect(desk.locator('.support-state').first).to_contain_text('상담원 확인 중')
            call.assert_called_once()
        page.reload()
        expect(page.locator('body')).to_have_attribute('data-studio-session-role','student')
        page.locator('#studioHeaderMenuToggle').click()
        page.locator('#studioHeaderOptions').get_by_role('button',name='고객센터',exact=True).click()
        desk.locator('.support-log summary').first.click()
        expect(desk.locator('.support-answer').first).to_contain_text('구매 내역')
        page.close()

    def test_customer_support_from_guest_and_member_notices(self):
        browser=self.browse()
        for member in (False,True):
            with self.subTest(member=member):
                client=self.client(student_id='ha',student_version=0) if member else self.client()
                page=self.open(browser,client,390,844,'?page=passes' if member else '?page=login')
                page.evaluate("""()=>{
                    const notice=document.createElement('p');
                    notice.setAttribute('role','status');
                    notice.textContent='인증된 번호 변경은 고객센터로 문의해 주세요.';
                    document.body.prepend(notice);
                }""")
                link=page.locator('.studio-visible-error').get_by_role('button',name='고객센터 문의하기')
                expect(link).to_be_visible()
                link.click()
                desk=page.locator('#learningToolsDialog')
                expect(desk).to_be_visible()
                expect(desk.locator('textarea')).to_have_value('')
                expect(desk.locator('[name=email]')).to_have_count(0 if member else 1)
                page.close()

    def test_a_payment_question_is_asked_in_place(self):
        """The order stays on screen, and the studio learns it was about paying."""
        page = self.open(self.browse(), self.client(student_id='ha', student_version=0), 390, 844, '?page=passes')
        box = page.locator('#passes .payment-question')
        box.locator('summary').click()
        expect(box.get_by_label('제목')).to_have_count(0)
        box.get_by_label('문의 내용').fill('청구서가 아직 안 왔어요.')
        box.get_by_role('button', name='상담원에게 문의').click()
        expect(box.locator('[role=status], .message').filter(has_text='접수')).to_be_visible()
        expect(page.locator('dialog[open]')).to_have_count(0)
        with self.studio.db() as c:
            row = c.execute("SELECT payload FROM studio_items WHERE owner='ha' AND payload LIKE '%청구서가 아직%' OR payload LIKE '%\\ucccad\\uad6c\\uc11c%'").fetchone()
        self.assertEqual(json.loads(row[0])['title'], '결제 문의')

    def test_notifications_cover_at_most_half_a_phone(self):
        page = self.open(self.browse(), self.client(student_id='ha', student_version=0), 390, 844)
        # Measured at once: the page itself redraws the open list.
        height, scrolls, closable = page.evaluate("""()=>{const [panel,list,close]=['siteNoticeDialog','siteNoticeList','siteNoticeClose'].map(id=>document.getElementById(id));
            panel.showModal();list.replaceChildren(...Array.from({length:12},(_,i)=>{const p=document.createElement('p');p.textContent='알림 '+i;p.style.minHeight='90px';return p}));
            return [panel.offsetHeight,list.scrollHeight>list.clientHeight,close.getBoundingClientRect().top>=0]}""")
        self.assertLessEqual(height, 422)
        self.assertTrue(scrolls and closable)

    def test_form_fields_and_body_text_keep_the_interface_font(self):
        page = self.open(self.browse(), self.client(teacher=True), 1366, 850, '?page=teacher-lesson-materials')
        field = page.locator('#teacherLibraryPage input[type=search]').first
        expect(field).to_have_css('font-family', re.compile('^Arial'))
        self.assertRegex(page.evaluate('getComputedStyle(document.body).fontFamily'), '^Arial')

    def test_month_calendar_grows_instead_of_scrolling_inside_a_day(self):
        browser = self.browse()
        for width, height in ((1366, 850), (390, 844), (320, 700), (844, 390)):
            with self.subTest(width=width):
                page = self.open(browser, self.client(teacher=True), width, height, '?page=admin')
                page.locator('#calendarViews').get_by_role('button', name='Month', exact=True).click()
                day = page.locator('.admin-cal-day', has=page.locator('.admin-day-area', has_text=re.compile('^29$')))
                expect(day.locator('.admin-cal-event')).to_have_count(4)
                hidden = page.locator('#adminCalendarGrid .admin-cal-day').evaluate_all(
                    'days=>days.filter(d=>d.scrollHeight>d.clientHeight+1).length')
                self.assertEqual(hidden, 0)
                inside = day.evaluate('''d=>{const box=d.getBoundingClientRect();
                    return [...d.querySelectorAll('.admin-cal-event')].every(e=>e.getBoundingClientRect().bottom<=box.bottom+1)}''')
                self.assertTrue(inside)
                # Narrow cells leave out the place in view; the tooltip keeps the full details.
                from studio_request_context import board_public_id
                tooltip = day.locator('.admin-cal-event').first
                expect(tooltip).to_have_attribute('title', re.compile(re.escape(board_public_id('ha')) + ' · '))
                self.assertNotIn('Casey Sample', tooltip.get_attribute('title'))
                self.assertEqual(day.locator('.admin-cal-place').first.is_visible(), width > 760)
                # Coming lessons are listed once, and the list never scrolls inside the page.
                self.assertEqual(page.locator('#records').evaluate('e=>e.scrollHeight-e.clientHeight'), 0)
                self.assertEqual(page.locator('#teacher h2').get_by_text('ookings').count(), 1)
                page.close()

    def test_phone_note_list_and_new_material_form_fit_the_page(self):
        browser = self.browse()
        for width in (320, 390):
            with self.subTest(width=width):
                page = self.open(browser, self.client(teacher=True), width, 700, '?page=students')
                page.evaluate("openAllStudentNotes('ha')")
                notes = page.locator('#adminAllNotesList')
                expect(notes.locator('.teacher-list-row')).to_have_count(4)
                self.assertLessEqual(notes.evaluate('e=>e.scrollHeight-e.clientHeight'), 1)
                page.evaluate("view('teacherLibraryPage')")
                page.locator('#teacherLibraryPage .teacher-page-heading button.primary').click()
                expect(page.locator('#teacherLibraryNoteForm')).to_be_visible()
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                page.close()

    def test_phone_home_times_are_all_visible(self):
        browser = self.browse()
        times = [f'{hour}:{minute:02d}' for hour in range(12, 22) for minute in (0, 30)]
        for width, height in ((390, 844), (320, 700)):
            with self.subTest(width=width):
                # Members book in their own page, so the home calendar belongs to visitors.
                page = self.open(browser, self.client(), width, height, '?page=home')
                page.locator('#homeSections [data-home-open=booking]').click()
                slots = page.locator('#homeSlots')
                expect(slots.locator('button').first).to_be_visible()
                slots.evaluate("(e,times)=>e.replaceChildren(...times.map(t=>make('button','preview-time',t)))", times)
                self.assertLessEqual(slots.evaluate('e=>e.scrollHeight-e.clientHeight'), 1)
                page.close()

    def test_cards_forms_and_captions_line_up(self):
        browser = self.browse()
        edge = 'e=>e.getBoundingClientRect().left'
        for width, height in ((1366, 850), (390, 844), (320, 700)):
            with self.subTest(width=width):
                page = self.open(browser, self.client(student_id='ha', student_version=0), width, height, '?page=passes')
                prices = page.locator('#passPurchaseCard .pass-row-quick')
                expect(prices).to_have_count(3)
                for pair in prices.all():
                    tops = pair.locator('b').evaluate_all('els=>els.map(e=>e.getBoundingClientRect().top)')
                    self.assertAlmostEqual(*tops, delta=1)
                page.evaluate("view('profile')")
                history, menu = page.locator('#passHistoryCard .history-heading'), page.locator('#profile .profile-grid')
                expect(history).to_be_visible()
                self.assertAlmostEqual(history.evaluate(edge), menu.evaluate(edge), delta=1)
                page.evaluate("view('reviews')")
                page.locator('#reviewForm').evaluate("f=>f.classList.remove('hidden')")  # It waits for a finished lesson.
                gaps = page.locator('#reviewForm').evaluate("""f=>{const r=[...f.children].filter(e=>e.checkVisibility()).map(e=>e.getBoundingClientRect());
                    return r.slice(1).map((b,i)=>Math.round(b.top-r[i].bottom))}""")
                self.assertTrue(all(8 <= gap <= 16 for gap in gaps), gaps)
                page.close()
        for width in (320, 390):
            page = self.open(browser, self.client(teacher=True), width, 700, '?page=students')
            page.locator('#extras').get_by_role('button', name='Add student').click()
            caption = page.locator('dialog[open] .studio-heading-caption')
            expect(caption).to_be_visible()
            self.assertGreater(caption.locator('p').bounding_box()['width'], caption.bounding_box()['width'] * .6)
            page.close()

    def test_buying_and_booking_controls_are_easy_to_read_and_tap(self):
        browser = self.browse()
        size = 'e=>[parseFloat(getComputedStyle(e).fontSize),Math.round(e.getBoundingClientRect().height)]'
        for width, height in ((1366, 850), (390, 844), (320, 700), (844, 390)):
            with self.subTest(width=width):
                page = self.open(browser, self.client(student_id='ha', student_version=0), width, height, '?page=passes')
                buy = page.locator('#buyBundle')
                expect(buy).to_be_visible()
                self.assertEqual(buy.evaluate(size), [18, 52])
                lines = """e=>{const r=document.createRange();r.selectNodeContents(e);
                    return new Set([...r.getClientRects()].filter(q=>q.width>1&&q.height>12).map(q=>Math.round((q.top+q.bottom)/20))).size}"""
                self.assertEqual(buy.evaluate(lines), 1)
                page.evaluate("view('student')")
                form = page.locator('#bookingForm')
                expect(form).to_be_visible()
                for choice in form.locator('select:visible').all():
                    font, tall = choice.evaluate(size)
                    self.assertEqual(font, 16)
                    self.assertGreaterEqual(tall, 44)
                for label in form.locator(':scope>label:visible').all():
                    self.assertEqual(label.evaluate(size)[0], 16)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                page.close()

    def test_audit_notebook_and_checkout_direct_navigation(self):
        browser = self.browse()
        for width, height in ((320, 700), (390, 844), (844, 390), (1366, 850)):
            with self.subTest(width=width):
                page = self.open(browser, self.client(student_id='ha', student_version=0),
                                 width, height, '?page=homework')
                notes = page.locator('#notebookNavigation')
                expect(notes.locator('#lessonNotesOpen')).to_have_attribute('aria-pressed', 'true')
                page.wait_for_function("vocabOwner === student.id")
                expect(notes.locator('[aria-pressed=true]')).to_have_count(1)
                notes.locator('[data-notebook-pane=notes]').click()
                expect(notes.locator('[aria-pressed=true]')).to_have_count(1)
                expect(notes.locator('[data-notebook-pane=notes]')).to_have_attribute('aria-pressed', 'true')
                page.evaluate("()=>{cartItem={n:50,q:4};view('checkout')}")
                expect(page.locator('#checkoutPay')).to_be_visible()
                for font in ('100%', '200%'):
                    page.evaluate("font=>document.documentElement.style.fontSize=font", font)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                    self.assertLessEqual(page.locator('#checkout h1').evaluate(
                        'e=>e.getBoundingClientRect().right-innerWidth'), 0)
                if os.environ.get('STUDIO_SHOTS'):
                    page.screenshot(path=os.environ['STUDIO_SHOTS'] + f'/audit-checkout-{width}.png')
                page.close()

    def test_teacher_home_empty_calendar_is_information_not_error(self):
        browser = self.browse()
        page = self.open(browser, self.client(teacher=True), 390, 844)
        page.evaluate("()=>{view('account');studioHomeCalendar.connect({getSlots:async()=>({slots:[]})});studioHomeCalendar.reset()}")
        hint = page.locator('#homeSlotHint')
        expect(hint).to_contain_text('다른 날짜를 선택해 주세요')
        expect(hint).to_have_attribute('data-notice-state', 'info')
        page.wait_for_timeout(100)
        expect(page.locator('.studio-visible-error:visible')).to_have_count(0)
        page.evaluate("()=>{studioHomeCalendar.connect({getSlots:async()=>{throw Error('offline')}});studioHomeCalendar.reset()}")
        expect(hint).to_have_attribute('data-notice-state', 'error')
        expect(page.locator('.studio-visible-error:visible')).to_contain_text('불러오지 못했습니다')
        page.evaluate("()=>{studioHomeCalendar.connect({getSlots:async()=>({slots:[]})});studioHomeCalendar.reset()}")
        expect(hint).to_have_attribute('data-notice-state', 'info')
        expect(page.locator('.studio-visible-error:visible')).to_have_count(0)
        page.close()

    def test_returned_half_pass_books_and_cancels_a_25_minute_lesson(self):
        import studio_checkout_policy
        from datetime import timedelta
        s, browser = self.studio, self.browse()
        def left():
            with s.db() as c: return c.execute("SELECT remaining FROM pass_orders WHERE id='half-pass'").fetchone()[0]
        with s.db() as c:
            held = [tuple(r) for r in c.execute("SELECT id,remaining FROM pass_orders WHERE student_id='ha'")]
            c.execute("UPDATE pass_orders SET remaining=0 WHERE student_id='ha'")
            c.execute("INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created) VALUES('half-pass','ha',50,8,0.5,0,?,1)",
                      ('paid' if studio_checkout_policy.real_pass_mode() else 'demo',))
        try:
            for width, height in ((1366, 850), (390, 844), (320, 700)):
                with self.subTest(width=width):
                    page = self.open(browser, self.client(student_id='ha', student_version=0), width, height, '?page=passes')
                    page.evaluate("view('student')")
                    durations = page.locator('#durations button')
                    expect(durations).to_have_count(3)
                    expect(durations.nth(0)).not_to_have_class(re.compile('no-credit'))
                    expect(durations.nth(1)).to_have_class(re.compile('no-credit'))
                    durations.nth(0).click()
                    expect(page.locator('#sumPrice')).to_have_text('50분권 0.5회')
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                    if os.environ.get('STUDIO_SHOTS'):
                        page.screenshot(path=os.environ['STUDIO_SHOTS'] + f'/half-{width}.png', full_page=True)
                    day = (s.now().date() + timedelta(days=4)).isoformat()
                    result = page.evaluate("""async day=>{
                        const {slots}=await api('slots?date='+day+'&duration=25');
                        const credit=slotCredit(day,slots[0],25),long=slotCredit(day,slots[0],50);
                        const {id}=await api('book',{date:day,start:slots[0],duration:25,lesson_mode:'online'});
                        const row=(await api('student/history')).records.find(r=>r.id===id);
                        return {credit,long,id,units:row.pass_units,hidden:'pass_allocations' in row};
                    }""", day)
                    self.assertEqual((result['credit'], result['long'], result['units'], result['hidden']), (True, False, 0.5, False))
                    self.assertEqual(left(), 0)
                    back = page.evaluate("id=>api('student/change',{id,action:'cancel'})", result['id'])
                    self.assertEqual((back['pass_returned'], left()), (0.5, 0.5))
                    # With two usable passes the student picks one. The sooner to expire is chosen already.
                    now = s.now().timestamp()
                    with s.db() as c:
                        c.execute("UPDATE pass_orders SET expires_at=? WHERE id='half-pass'", (now + 20 * 86400,))
                        c.execute("INSERT INTO pass_orders(id,student_id,duration,quantity,remaining,amount,status,created,expires_at) SELECT 'short-pass',student_id,25,1,1,0,status,2,? FROM pass_orders WHERE id='half-pass'", (now + 40 * 86400,))
                    page.evaluate('async()=>{await loadPasses();summary()}')
                    choice = page.locator('#bookingPass')
                    expect(choice.locator('option')).to_have_count(2)
                    expect(choice.locator('option').first).to_contain_text('50분권 0.5회 · ')
                    expect(page.locator('#sumPrice')).to_be_hidden()
                    choice.select_option('short-pass')
                    page.locator('#weeklyRepeat').evaluate('e=>e.dispatchEvent(new Event("change"))')
                    expect(choice).to_have_value('short-pass')
                    self.assertGreaterEqual(choice.bounding_box()['height'], 43.5)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 0)
                    if os.environ.get('STUDIO_SHOTS'):
                        page.locator('.booking-summary').screenshot(path=os.environ['STUDIO_SHOTS'] + f'/choose-{width}.png')
                    page.evaluate("day=>{selected=day}", day)
                    page.evaluate("async day=>{start=(await api('slots?date='+day+'&duration=25')).slots[0];summary()}", day)
                    expect(choice).to_have_value('short-pass')
                    page.locator('#bookingForm').evaluate('f=>f.requestSubmit()')
                    page.wait_for_function('!busy')
                    with s.db() as c:
                        self.assertEqual([tuple(r) for r in c.execute("SELECT id,remaining FROM pass_orders WHERE id IN ('half-pass','short-pass') ORDER BY id")],
                                         [('half-pass', 0.5), ('short-pass', 0)])
                        c.execute("DELETE FROM bookings WHERE pass_order='short-pass'")
                        c.execute("DELETE FROM pass_orders WHERE id='short-pass'")
                        c.execute("UPDATE pass_orders SET expires_at=NULL WHERE id='half-pass'")
                    page.close()
        finally:
            with s.db() as c:
                c.execute("DELETE FROM pass_orders WHERE id='half-pass'")
                c.executemany('UPDATE pass_orders SET remaining=? WHERE id=?', [(n, i) for i, n in held])

    def test_a_saved_title_is_never_taken_for_an_action(self):
        browser = self.browse()
        for width, height in ((1366, 850), (390, 844), (320, 700)):
            with self.subTest(width=width):
                page = self.open(browser, self.client(student_id='ha', student_version=0), width, height, '?page=reader')
                rows = page.locator('.reader-library-document')
                expect(rows).to_have_count(2)
                expect(rows.first.locator('.reader-library-meta')).to_have_text('오늘 추가')
                for row in rows.all():
                    self.assertIsNone(row.get_attribute('data-action-icon'))
                    title = row.locator('.reader-library-name')
                    self.assertLess(title.evaluate('e=>e.getClientRects().length'), 2, 'the title fits on one line')
                    self.assertGreater(row.locator('.reader-library-copy').bounding_box()['width'], 100)
                # A real add button keeps its icon.
                page.evaluate("document.querySelector('#studioMain').append(button('새 단어 추가','secondary sample-add'))")
                expect(page.locator('.sample-add')).to_have_attribute('data-action-icon', 'plus')
                page.close()

    def test_post_actions_have_one_height(self):
        browser = self.browse()
        for client in (self.client(student_id='ha', student_version=0), self.client(teacher=True)):
            for width, height in ((1366, 850), (390, 844), (360, 740)):
                with self.subTest(width=width):
                    page = self.open(browser, client, width, height, '?page=daily-beatitudes')
                    actions = page.locator('#dailyPosts .daily-actions>button:visible, #dailyPosts .board-comment-toggle:visible')
                    expect(actions.first).to_be_visible()
                    sizes = actions.evaluate_all('els=>els.map(e=>[Math.round(e.getBoundingClientRect().height),getComputedStyle(e).fontSize])')
                    # A reader has comments and 공유; its window copies the link (owner request, December 31, 2026).
                    self.assertGreaterEqual(len(sizes), 2)
                    self.assertEqual({size[0] for size in sizes}, {44})
                    # No button stands on a row of its own, in the teacher's longer row either.
                    for row in page.locator('#dailyPosts .daily-actions:visible').all():
                        tops = row.locator(':scope>:is(button,.tiny):visible').evaluate_all(
                            'els=>els.map(e=>{const r=e.getBoundingClientRect();return Math.round(r.top+r.height/2)})')
                        self.assertLessEqual(max(tops) - min(tops), 2, tops)
                        self.assertLessEqual(row.evaluate('e=>e.scrollWidth-e.clientWidth'), 1)
                    page.close()

    def test_no_button_stands_on_a_row_of_its_own(self):
        """Buttons that belong together share one row on a phone (owner request, December 31, 2026)."""
        with self.studio.db() as c:
            c.execute("INSERT OR IGNORE INTO studio_items(id,kind,owner,payload,created) VALUES('kept','scrap','ha',?,?)", (json.dumps(dict(
                title='Kept', text='A short reflection.', post_id='daily:post', source_type='daily', category='Daily English')), self.now.timestamp()))
            c.commit()
            self.addCleanup(self.drop_kept_scrap)
        browser = self.browse()
        middle = '(e=>{const r=e.getBoundingClientRect();return Math.round(r.top+r.height/2)})'
        rows = [
            (dict(student_id='ha', student_version=0), "view('myLessons',false,{learningTab:'vocab'});setTimeout(()=>selectNotebookPane('scrap'),600)",
             '#scrapList .board-actions>:is(details,button)', 4),
            (dict(teacher=True), "view('extras')", '#adminStudentCount, .student-directory-heading button', 3),
            (dict(teacher=True), "view('dailyBeatitudes');$('#inlineDailyEditor').open=true",
             '#dailyAdminForm .rich-writing-heading>button, #dailyAdminForm .study-edit-disclosure>summary', 2),
        ]
        for width in (390, 360):
            for session, code, wanted, count in rows:
                with self.subTest(width=width, wanted=wanted):
                    page = self.open(browser, self.client(**session), width, 800)
                    page.evaluate('()=>{' + code + '}')
                    found = page.locator(wanted)
                    expect(found).to_have_count(count)
                    expect(found.last).to_be_visible()
                    page.wait_for_function("!document.documentElement.hasAttribute('data-switching')")
                    middles = found.evaluate_all('all=>all.map' + middle)
                    self.assertLessEqual(max(middles) - min(middles), 4, middles)
                    boxes = [box.bounding_box() for box in found.all()]
                    boxes.sort(key=lambda b: b['x'])
                    self.assertTrue(all(a['x'] + a['width'] <= b['x'] + 1 for a, b in zip(boxes, boxes[1:])), boxes)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 1)
                    page.close()
            page = self.open(browser, self.client(teacher=True), width, 800)
            page.get_by_role('button', name='Day', exact=True).click()
            days = page.locator('#weekStrip button')
            expect(days).to_have_count(7)
            self.assertEqual({round(day.bounding_box()['height']) for day in days.all()}, {44})
            page.close()

    def drop_kept_scrap(self):
        with self.studio.db() as c:
            c.execute("DELETE FROM studio_items WHERE id='kept'")
            c.commit()

    def test_controls_and_titles_fit_the_window(self):
        """Large type and controls shrink with the window's width and height, and stay 44px tall to the finger."""
        browser = self.browse()
        client = self.client(student_id='ha', student_version=0)
        size = 'e=>parseFloat(getComputedStyle(e).fontSize)'
        for width, height in ((844, 390), (768, 1024), (390, 844), (1366, 850)):
            short, phone = height < 540, width <= 700
            with self.subTest(width=width):
                page = self.open(browser, client, width, height)
                for name, menu, places in (('sevenBeatitudes', '.journal-feed-rail', 5), ('neighborsPage', '.treedays-tabs', 2)):
                    page.evaluate('v=>view(v)', name)
                    rail = page.locator(f'#{name} {menu}')
                    expect(rail).to_be_visible()
                    if menu == '.treedays-tabs':
                        expect(rail.locator('button:visible')).to_have_text(['내 정원','둘러보기'])
                    boxes = rail.locator('button:visible').evaluate_all(
                        'els=>els.map(e=>{const r=e.getBoundingClientRect();return [Math.round(r.top),Math.round(r.height)]})')
                    self.assertEqual(len(boxes), places)
                    self.assertTrue(all(tall >= 44 for _, tall in boxes), boxes)
                    if width < 1040:
                        self.assertEqual(len({top for top, _ in boxes}), 1, 'the menu keeps one row')
                    if short:
                        self.assertLessEqual(rail.bounding_box()['height'], 52)
                page.evaluate("view('profile')")
                title = page.locator('#profile .hero h1')
                self.assertEqual(title.evaluate(size), 22 if short else 24 if phone else 28)
                page.evaluate("view('reviews')")
                perks = page.locator('#reviewPerksOpen')
                self.assertEqual(perks.locator('span').evaluate(size), 17 if short or phone else 20)
                self.assertGreaterEqual(perks.bounding_box()['height'], 44)
                heading = page.locator('#reviews .reviews-heading h1')
                self.assertLess(heading.bounding_box()['height'], heading.evaluate(size) * 1.8, 'the title keeps one line')
                page.close()

    def test_each_role_reaches_only_its_own_routes(self):
        app = self.studio.app
        admin = self.client(teacher=True)
        headers = {'X-Booking-Request': '1'}
        login = dict(login='reader', password='Fictional!87Blue')
        self.assertEqual(admin.post('/api/admin/instructors', json=dict(login, action='create', owners=['ha']), headers=headers).status_code, 200)
        instructor = app.test_client()
        self.assertEqual(instructor.post('/api/instructor/login', json=login, headers=headers).status_code, 200)
        roles = dict(visitor=app.test_client(), student=self.client(student_id='ha', student_version=0), instructor=instructor)
        # Signing in and out are the only admin routes that anyone may call.
        shared = {'/api/admin/login', '/api/admin/logout', '/admin-login'}
        checked = 0
        for rule in app.url_map.iter_rules():
            if not re.match(r'/(api/admin|admin|instructor/manage|teacher)\b', rule.rule) or rule.rule in shared:
                continue
            path = re.sub(r'<[^>]+>', 'sample', rule.rule)
            for role, client in roles.items():
                for method in rule.methods & {'GET', 'POST'}:
                    with self.subTest(role=role, method=method, path=path):
                        reply = client.open(path, method=method, headers=headers, json={} if method == 'POST' else None)
                        self.assertIn(reply.status_code, (401, 403, 404))
                        checked += 1
        self.assertGreater(checked, 200)
        self.assertEqual(instructor.get('/api/instructor/classroom?owner=no').status_code, 403)
        for path in ('/api/studio/workspace', '/api/reader/library', '/api/student/diary', '/api/student/notes', '/api/learning/tasks'):
            self.assertIn(instructor.get(path).status_code, (401, 403), path)
        self.assertEqual(roles['student'].get('/api/instructor/classroom').status_code, 401)


if __name__ == '__main__':
    unittest.main()
