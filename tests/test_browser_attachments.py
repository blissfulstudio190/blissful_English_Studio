"""Several files in the real app: teacher forms, the student's view and the student's own title."""
import base64
import json
import os
import re
import tempfile
import threading
import time
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image
from playwright.sync_api import expect, sync_playwright

from pdf_fixture import STORY, scanned_pdf, text_pdf
from touch_swipe import swipe

SHOTS = os.environ.get('ATTACHMENT_SHOTS')
# WebKit is the engine of Safari on an iPhone.
ENGINE = os.environ.get('ATTACHMENT_ENGINE', 'chromium')


def file(name, text='Hello reader.'):
    return dict(name=name, mimeType='application/octet-stream', buffer=text.encode())


class AttachmentBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {
            'BOOKING_DB': str(Path(cls.temp.name) / 'files.sqlite3'), 'PUBLIC_DEPLOYMENT': '0', 'STAGING_MODE': '0',
            'RENDER': 'false', 'REVIEW_MODE': '0', 'TOSS_CLIENT_KEY': '', 'TOSS_SECRET_KEY': '',
            'ADMIN_KEY': 'local-regression-only-password', 'SESSION_SECRET': 'local-regression-only-session-secret-1234'})
        cls.env.start()
        import app as studio
        from werkzeug.serving import make_server
        cls.studio = studio
        with studio.db() as c:
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                      ('file_student', 'File Example', 'files@example.invalid', '', 'unused', time.time(), 1, studio.POLICY_VERSION))
        # The first request for the footer mark draws it, for several seconds; a page must not wait for that.
        studio.app.test_client().get('/blissful-footer-wordmark.webp')
        cls.server = make_server('127.0.0.1', 0, studio.app, threaded=True)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}/'
        cls.pw = sync_playwright().start()
        engine = getattr(cls.pw, ENGINE)
        channel = {} if ENGINE != 'chromium' or Path(engine.executable_path).exists() else dict(channel='chrome')
        cls.browser = engine.launch(headless=True, **channel)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.server.shutdown()
        cls.env.stop()
        cls.temp.cleanup()

    def open(self, width=1280, path='', *, touch=False, **identity):
        client = self.studio.app.test_client()
        with client.session_transaction() as session:
            session.update(identity or dict(visitor=True))
        cookie = client.get_cookie('session') or next(iter(client._cookies.values()))
        context = self.browser.new_context(viewport=dict(width=width, height=900), service_workers='block', reduced_motion='reduce', has_touch=touch, is_mobile=touch)
        self.addCleanup(context.close)
        context.add_cookies([dict(name=cookie.key, value=cookie.value, url=self.url)])
        page = context.new_page()
        page.set_default_timeout(8000)
        self.errors = []
        page.on('pageerror', lambda e: self.errors.append(str(e)))
        page.on('dialog', lambda d: d.accept())
        # The next line waits for the site itself. Fonts on another server may take longer than the limit.
        page.goto(self.url + path, wait_until='domcontentloaded')
        page.wait_for_function("typeof sessionReady!=='undefined'&&sessionReady" + ("&&(admin||!!student)" if identity else ''))
        return page

    def edit(self, card):
        card.get_by_role('button', name='게시글 더보기').click()
        card.page.locator('.post-slides-sheet').get_by_role('button', name='Edit', exact=True).click()

    def learning_menu(self, post, action):
        # The popup header is outside its article; the feed header is inside it.
        trigger = (post.page.locator('#dailyPostPopup .post-slides-more')
                   if post.evaluate("e=>!!e.closest('#dailyPostPopup')") else post.locator('.post-slides-more'))
        trigger.click()
        choice = post.page.locator(f'.post-slides-sheet [data-post-menu-action="{action}"]')
        expect(choice).to_be_visible()
        return choice

    def shot(self, page, name):
        if SHOTS:
            page.screenshot(path=f'{SHOTS}/{name}.png')

    def fits(self, page):
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 1)

    def test_material_reading_actions(self):
        page = self.open(360, student_id='file_student')
        item = dict(id='reading', title='Bookshop', text='I walk to the bookshop every Saturday.')
        page.route('**/api/studio/materials?*', lambda r: r.fulfill(json=dict(items=[item], item=item, page=1, pages=1)))
        page.evaluate("openMaterials()")
        bar = page.locator('#studentMaterialPreview .reading-actions')
        buttons = bar.locator('button:visible')
        expect(buttons).to_have_text(['스크랩', 'Shadowing', '공부하기', '글쓰기'])
        for width in (360, 768, 1280):
            page.set_viewport_size(dict(width=width, height=840))
            boxes = [b.bounding_box() for b in buttons.all()]
            self.assertLessEqual(max(b['y'] for b in boxes)-min(b['y'] for b in boxes), 1)
            for box in boxes:
                self.assertGreaterEqual(box['height'], 44)
                self.assertLessEqual(box['x'] + box['width'], width)
            self.fits(page)
        bar.get_by_role('button', name='글쓰기', exact=True).click()
        expect(page.locator('#studentNotesCard')).to_be_visible()
        self.assertEqual(self.errors, [])

    def test_material_with_several_files_from_teacher_to_student(self):
        teacher = self.open(teacher=True)
        teacher.evaluate("loadExtras().then(()=>openTeacherMaterials('file_student'))")
        teacher.locator('#adminNewMaterial').click()
        form = teacher.locator('#materialNoteForm')
        names = form.locator('.attachment-file-name')
        picker = form.locator('[name=attachment]')
        picker.set_input_files([file('Chapter 1.txt'), file('Chapter 2.txt', 'Second text.')])
        picker.set_input_files([file('Chapter 3.txt', 'Third text.'), file('song.mp3')])
        expect(names).to_have_text(['Chapter 1.txt', 'Chapter 2.txt', 'Chapter 3.txt'])
        expect(form.locator('.attachment-status')).to_have_text('song.mp3 · 지원하지 않는 파일이에요.')
        self.assertEqual(teacher.get_by_text('song.mp3 · 지원하지 않는 파일이에요.').count(), 1)
        self.shot(teacher, 'material-form')
        teacher.set_viewport_size(dict(width=360, height=800))
        self.fits(teacher)
        self.shot(teacher, 'material-form-phone')
        teacher.set_viewport_size(dict(width=1280, height=900))
        # An upload that fails keeps the form, and trying again sends only what is missing.
        sent = []
        def upload(route):
            sent.append(route.request.post_data_json['name'])
            return route.fulfill(status=503, json=dict(error='연결이 끊겼어요.')) if len(sent) == 2 else route.continue_()
        teacher.route('**/api/admin/attachment-file', upload)
        form.locator('#materialSave').click()
        expect(form.locator('#materialSaveStatus')).to_have_text('Chapter 2.txt · 연결이 끊겼어요.')
        expect(names).to_have_count(3)
        form.locator('#materialSave').click()
        preview = teacher.locator('#adminMaterialPreview')
        expect(preview.locator('.lesson-document-open')).to_have_text(['Chapter 1.txt', 'Chapter 2.txt', 'Chapter 3.txt'])
        self.assertEqual(sent, ['Chapter 1.txt', 'Chapter 2.txt', 'Chapter 2.txt', 'Chapter 3.txt'])
        self.shot(teacher, 'material-teacher')

        # Editing starts from the saved files. Removing one and leaving asks nothing extra of the others.
        teacher.get_by_role('button', name='Edit', exact=True).click()
        expect(names).to_have_count(3)
        self.assertFalse(teacher.evaluate('materialDraftDirty()'))
        form.get_by_role('button', name='Chapter 1.txt 삭제').click()
        self.assertTrue(teacher.evaluate('materialDraftDirty()'))
        form.locator('#materialSave').click()
        expect(preview.locator('.lesson-document-open')).to_have_text(['Chapter 2.txt', 'Chapter 3.txt'])
        self.assertEqual(self.errors, [])

        student = self.open(390, student_id='file_student', student_version=0)
        student.evaluate("openMaterials()")
        shown = student.locator('#studentMaterialPreview')
        expect(shown.locator('.lesson-document-open')).to_have_text(['Chapter 2.txt', 'Chapter 3.txt'])
        self.fits(student)
        self.shot(student, 'material-student')
        shown.get_by_role('button', name='이름 수정').click()
        field = shown.get_by_label('자료 이름')
        field.fill('내가 읽는 책')
        field.press('Enter')
        expect(shown.locator('h3.material-detail-title')).to_have_text('내가 읽는 책')
        expect(student.locator('#studentMaterialsList .material-list-title')).to_have_text('내가 읽는 책')
        expect(student.locator('#studentMaterialsList .material-file-type')).to_have_text('TXT · 파일 2개')
        with student.expect_download() as download:
            shown.get_by_role('button', name='Chapter 3.txt 다운로드').click()
        self.assertEqual(Path(download.value.path()).read_text(), 'Third text.')
        shown.get_by_role('button', name='Chapter 3.txt · Reader').click()
        expect(student.locator('#readerPaper')).to_contain_text('Third text.')
        self.assertEqual(self.errors, [])
        teacher.reload()
        teacher.wait_for_function("typeof sessionReady!=='undefined'&&sessionReady&&admin")
        teacher.evaluate("loadExtras().then(()=>openTeacherMaterials('file_student'))")
        expect(preview.locator('h3').first).to_have_text('Chapter 1.txt')

    def test_notes_library_posts_and_receipts_use_the_same_file_list(self):
        page = self.open(teacher=True)
        pair = [file('A.txt'), file('B.txt')]
        # Lesson note: save, stay in the editor, add one more and remove one.
        page.evaluate("openAllStudentNotes('file_student')")
        page.wait_for_function('!!allNotesData')
        page.evaluate('editInlineNote()')
        form = page.locator('#inlineNoteForm')
        form.locator('[data-note-details=materials]').evaluate('e=>e.open=true')
        form.locator('.rich-editor').fill('Lesson text')
        names = form.locator('.attachment-file-name')
        form.locator('[name=attachment]').set_input_files(pair)
        expect(names).to_have_count(2)
        self.shot(page, 'note-form')
        save = form.locator('button[type=submit]:not([value=exit])').first
        save.click()
        expect(page.locator('#studioToast.show')).to_contain_text('저장했어요')
        expect(names).to_have_text(['A.txt', 'B.txt'])
        form.locator('[name=attachment]').set_input_files(file('C.txt'))
        form.get_by_role('button', name='A.txt 삭제').click()
        save.click()
        page.wait_for_function("allNotesData.items.some(r=>r.kind==='note'&&r.attachment?.name==='B.txt'&&r.attachment.more?.[0].name==='C.txt')")
        expect(names).to_have_text(['B.txt', 'C.txt'])

        # Material library.
        page.evaluate("view('teacherLibraryPage')")
        page.get_by_role('button', name='New material').last.click()
        form = page.locator('#teacherLibraryNoteForm')
        form.locator('[name=title]').fill('Set')
        form.locator('[name=attachment]').set_input_files(pair)
        form.get_by_role('button', name='Save to library').click()
        expect(page.locator('.teacher-library .lesson-document-open')).to_have_text(['A.txt', 'B.txt'])

        # Community post.
        page.evaluate("view('dailyBeatitudes')")
        page.evaluate("$('#inlineDailyEditor').open=true")
        form = page.locator('#dailyAdminForm')
        form.locator('[name=source]').select_option('직접 작성')
        form.locator('[name=title]').fill('Post files')
        form.locator('.rich-editor').fill('Body')
        form.locator('[name=published]').check()
        self.assertFalse(page.evaluate("$('#dailyAdminForm').elements.attachment.files.length>0"))
        form.locator('[name=attachment]').set_input_files(pair)
        self.assertTrue(page.evaluate("postEditorDirty('inlineDailyEditor')"))
        form.locator('button[type=submit]').first.click()
        page.locator('#dailyPosts .daily-title-toggle', has_text='Post files').click()
        files = page.locator('.attachment-downloads button')
        expect(files).to_have_text(['Download A.txt', 'Download B.txt'])
        with page.expect_download() as download:
            files.nth(1).click()
        self.assertEqual(Path(download.value.path()).read_text(), 'Hello reader.')
        page.keyboard.press('Escape')

        # Accounting receipts.
        page.evaluate("view('accountingPage')")
        page.locator('#acctAdd').click()
        form = page.locator('#acctForm')
        form.locator('[name=kind]').select_option('expense')
        form.locator('[name=amount]').fill('1000')
        form.locator('[name=receipt]').set_input_files([file('r1.pdf', '%PDF-1'), file('r2.pdf', '%PDF-2'), file('no.txt')])
        expect(form.locator('.attachment-file-name')).to_have_text(['r1.pdf', 'r2.pdf'])
        self.shot(page, 'receipts')
        form.get_by_role('button', name='Save', exact=True).click()
        expect(page.locator('#acctDialog')).to_be_hidden()
        entry = page.evaluate("api('admin/accounting').then(r=>acctReceipts(r.entries[0]).map(f=>f.name))")
        self.assertEqual(entry, ['r1.pdf', 'r2.pdf'])
        self.assertEqual(self.errors, [])


    def pictures(self, count):
        folder = os.environ.get('SLIDE_PICTURES')
        real = sorted(Path(folder).glob('*.jpg')) if folder else []
        made = []
        for n in range(count):
            raw = real[n].read_bytes() if n < len(real) else None
            if raw is None:
                out = BytesIO()
                Image.new('RGB', (400, 500), (10 * n, 120, 200)).save(out, format='JPEG')
                raw = out.getvalue()
            made.append(dict(name=f'cut-{n + 1}.jpg', mimeType='image/jpeg', buffer=raw))
        return made

    def test_a_phone_turns_slides_in_the_feed_without_opening_the_post(self):
        from studio_attachment_files import init_attachment_files
        raw = self.pictures(1)[0]['buffer']
        with self.studio.db() as c:
            init_attachment_files(c)
            for post in range(4):
                slides = [dict(id=f'{post:02d}{n:02d}' * 8, name='cut.jpg') for n in range(20)]
                c.executemany('INSERT INTO attachment_files(id,name,data,created) VALUES(?,?,?,1)', [(s['id'], s['name'], raw) for s in slides])
                c.execute("INSERT INTO studio_items(id,kind,owner,payload,created) VALUES(?,'daily_marketing','public_marketing',?,?)",
                          (f'feed{post}', json.dumps(dict(source='직접 작성', category='Daily English', url='', title=f'Feed {post}', content='본문', expression='',
                                                          published=True, rich=None, attachment=None, slides=slides)), time.time() + 100 + post))

        def clean():
            with self.studio.db() as c:
                c.execute("DELETE FROM studio_items WHERE id LIKE 'feed%'")
        self.addCleanup(clean)
        page = self.open(390, touch=True, student_id='file_student')
        # Let the initial student route finish before opening the feed.
        page.wait_for_function("!document.body.hasAttribute('data-studio-starting') && !document.documentElement.hasAttribute('data-loading')")
        page.locator('#studioBottomMenu [data-place=toofish]').click()
        expect(page.locator('#dailyBeatitudes')).to_be_visible()
        expect(page.locator('#homeFeedKind')).to_be_hidden()
        card, last = (page.locator('#dailyPosts .daily-post', has_text=f'Feed {n}') for n in (3, 0))
        track, count = card.locator('.post-slides-track'), card.locator('.post-slides-count')
        loaded = lambda post: post.locator('.post-slides img[src]').count()
        track.evaluate("t=>t.scrollIntoView({block:'center'})")
        # The picture on screen and the next one. A post further down has only its first, which the browser fetches when near.
        page.wait_for_function("document.querySelectorAll('#dailyPosts .daily-post .post-slides')[0].querySelectorAll('img[src]').length===2")
        self.assertEqual(loaded(last), 1)
        track.click(trial=True)
        address = page.url
        swipe(page, track.bounding_box(), dx=200)
        expect(count).to_have_text('1 / 20')
        swipe(page, track.bounding_box(), dx=-220)
        expect(count).to_have_text('2 / 20')
        expect(card.locator('.post-slides-bar .is-current')).to_have_attribute('data-page', '2')
        dots=card.locator('.post-slides-bar .post-page-dot')
        expect(dots).to_have_count(7)
        self.assertTrue(all(w==h for w,h in dots.evaluate_all('es=>es.map(e=>[e.offsetWidth,e.offsetHeight])')))
        expect(card.locator('.post-slides-bar')).to_have_attribute('aria-valuetext','2 / 20')
        expect(card.locator('.post-slides-study')).to_have_count(0)
        self.assertEqual(loaded(card), 3)
        before = page.evaluate('scrollY')
        swipe(page, track.bounding_box(), dx=-20, dy=-200)
        self.assertGreater(page.evaluate('scrollY'), before + 100)
        expect(count).to_have_text('2 / 20')
        offset = card.evaluate('e=>e.getBoundingClientRect().top')
        page.evaluate('loadDaily()')
        expect(count).to_have_text('2 / 20')
        self.assertAlmostEqual(card.evaluate('e=>e.getBoundingClientRect().top'), offset, delta=1)
        track.evaluate("t=>{t.scrollTo({left:99999,behavior:'instant'});t.scrollIntoView({block:'center'})}")
        expect(count).to_have_text('20 / 20')
        swipe(page, track.bounding_box(), dx=-220)
        expect(count).to_have_text('20 / 20')
        swipe(page, track.bounding_box(), dx=200)
        expect(count).to_have_text('19 / 20')
        swipe(page, track.bounding_box(), dx=-220)
        expect(count).to_have_text('20 / 20')
        self.assertEqual(page.url, address)
        expect(page.locator('#dailyPostPopup')).to_be_hidden()
        card.locator('.daily-title-toggle').click()
        expect(page.locator('#dailyPostPopup .post-slides-count')).to_have_text('20 / 20')
        expect(page.locator('#dailyPostPopup .post-slides-bar .is-current')).to_have_attribute('data-page','20')
        self.assertEqual(self.errors, [])

    def test_toofish_adaptive_detail(self):
        # The reported Android screenshot had a portrait viewport wide enough to
        # enter the old desktop grid. A narrow desktop/zoomed window also needs one column.
        teacher = self.open(teacher=True)
        teacher.evaluate("view('dailyBeatitudes'); $('#inlineDailyEditor').open=true")
        form = teacher.locator('#dailyAdminForm')
        form.locator('[name=title]').fill('Adaptive detail sample')
        form.locator('.rich-editor').fill('Read the picture and then its caption.')
        form.locator('[name=published]').check()
        form.locator('[name=slides]').set_input_files(self.pictures(3))
        form.locator('.post-cut-notes summary').click()
        form.locator('[name=slide_notes]').fill('A picture | 그림 | read=읽다; picture=그림\nA caption | 설명 | caption=설명\n')
        teacher.evaluate("setPostMusic($('#dailyAdminForm'),{track:'signstonowhere',start:20,length:30})")
        form.locator('button[type=submit]').first.click()
        sample=teacher.locator('#dailyPosts .daily-post', has_text='Adaptive detail sample')
        sample.locator('.daily-title-toggle').click()
        detail=teacher.locator('#dailyPostPopup')
        expect(detail.locator('.picture-sample')).to_be_hidden()
        detail.locator('.post-slides-more').click()
        teacher.get_by_role('button', name='수강생 버튼 미리보기').click()
        expect(detail.locator('.picture-sample')).to_be_visible()
        expect(detail.locator('.picture-sample .post-cut-add')).to_be_disabled()
        detail.locator('#dailyPostPopupClose').click()
        for touch, widths in ((True, ((360, 740), (390, 844), (412, 915), (768, 1024), (844, 1600),
                                       (1080, 1700), (844, 390))),
                              (False, ((900, 1400), (1024, 900), (1100, 695), (1236, 838), (1280, 900), (1920, 1080)))):
            page = self.open(widths[0][0], student_id='file_student', touch=touch)
            page.evaluate("HTMLMediaElement.prototype.play=function(){return Promise.resolve()}")
            page.evaluate("view('dailyBeatitudes')")
            card = page.locator('#dailyPosts .daily-post', has_text='Adaptive detail sample')
            for width, height in widths:
                with self.subTest(width=width, height=height, touch=touch):
                    page.set_viewport_size(dict(width=width, height=height))
                    listed = card.locator('.post-slides-track').bounding_box()
                    card.locator('.daily-title-toggle').click()
                    popup = page.locator('#dailyPostPopup')
                    track = popup.locator('.post-slides-track')
                    expect(popup).to_be_visible()
                    expect(popup.locator('.post-music .journal-song')).to_be_visible()
                    page.wait_for_function("document.querySelector('#dailyPostPopup .post-slides img').naturalWidth>0")
                    measure = popup.evaluate('''d=>{
                        const $=s=>d.querySelector(s), rect=s=>{const r=$(s).getBoundingClientRect();
                          return {x:r.x,y:r.y,right:r.right,bottom:r.bottom,width:r.width,height:r.height}},
                          body=$('#dailyPostPopupBody'),img=$('.post-slides-track img'),
                          panes=['.daily-popup-media-pane','.daily-popup-text-pane','.daily-popup-comments'],
                          buttons=[...d.querySelectorAll('.picture-actions button:not(.post-cut-all)')].filter(e=>e.getClientRects().length);
                        return {body:rect('#dailyPostPopupBody'),media:rect(panes[0]),text:rect(panes[1]),comments:rect(panes[2]),
                          actions:rect('.picture-actions'),vocab:rect('.picture-vocabulary'),words:rect('.post-words-list'),
                          header:rect('.daily-popup-header'),song:rect('.post-music'),date:rect('.post-slides-info'),menu:rect('.post-slides-more'),
                          image:rect('.post-slides-track'),tile:rect('.popup-slides-tile'),
                          flow:getComputedStyle(body.firstElementChild).display,
                          scrolls:panes.map(s=>getComputedStyle($(s)).overflowY),
                          bodyScroll:getComputedStyle(body).overflowY,sideways:body.scrollWidth-body.clientWidth,
                          fit:getComputedStyle(img).objectFit,buttons:buttons.map(b=>({x:b.getBoundingClientRect().x,
                            right:b.getBoundingClientRect().right,center:b.getBoundingClientRect().top+b.getBoundingClientRect().height/2,
                            nowrap:getComputedStyle(b).whiteSpace==='nowrap'}))};
                    }''')
                    self.assertEqual(measure['fit'], 'contain')
                    self.assertAlmostEqual(measure['image']['width']/measure['image']['height'], .8, delta=.02)
                    self.assertLessEqual(measure['sideways'], 1)
                    stacked = width < 1024 or height <= 560 or touch and height > width
                    self.assertGreaterEqual(measure['image']['width'], listed['width'] - 1)
                    if stacked:
                        self.assertEqual(measure['flow'], 'flex')
                        self.assertEqual(measure['bodyScroll'], 'auto')
                        self.assertEqual(measure['scrolls'], ['visible']*3)
                        self.assertLessEqual(measure['media']['bottom'], measure['text']['y'] + 1)
                        self.assertLessEqual(measure['text']['bottom'], measure['comments']['y'] + 1)
                        self.assertLessEqual(abs(measure['image']['y']-measure['tile']['y']), 2)
                        if height > width:
                            self.assertGreaterEqual(measure['image']['width'], measure['body']['width'] - 16)
                        # The empty comments and input are adjacent, not stretched to the bottom of the screen.
                        comment = popup.locator('.cmt-field textarea')
                        empty = popup.locator('.cmt-none')
                        self.assertGreaterEqual(comment.bounding_box()['y'], empty.bounding_box()['y'])
                        self.assertLess(comment.bounding_box()['y']-empty.evaluate('e=>e.getBoundingClientRect().bottom'), 140)
                        comment.scroll_into_view_if_needed()
                        expect(comment).to_be_in_viewport()
                        if width == 360:
                            body = popup.locator('#dailyPostPopupBody')
                            offset = body.evaluate('e=>e.scrollTop')
                            self.assertGreater(offset, 0)
                            page.evaluate('refreshDailyPostPopup(dailyRows)')
                            self.assertAlmostEqual(body.evaluate('e=>e.scrollTop'), offset, delta=1)
                    else:
                        self.assertEqual(measure['flow'], 'grid')
                        self.assertGreaterEqual(measure['image']['width'], min(width * .58, (height - 60) * .8) - 1)
                        self.assertGreaterEqual(measure['header']['x'], measure['image']['right'])
                        self.assertGreaterEqual(measure['song']['x'], measure['image']['right'])
                        if width == 1236:
                            self.assertGreaterEqual(measure['image']['width'], 620)
                        self.assertLessEqual(measure['image']['bottom'], measure['media']['bottom'] + 1)
                        self.assertLessEqual(measure['media']['right'], measure['text']['x'] + 1)
                        self.assertLessEqual(measure['text']['bottom'], measure['comments']['y'] + 1)
                    self.assertGreaterEqual(measure['song']['x'], measure['date']['right']-1)
                    self.assertAlmostEqual(measure['song']['right'],measure['menu']['x'],delta=10)
                    self.assertLessEqual(measure['song']['y'],measure['date']['bottom'])
                    self.assertGreaterEqual(measure['song']['bottom'],measure['date']['y'])
                    expect(popup.locator('.post-slides-study')).to_have_text('공부하기')
                    for above, below in [('words', 'vocab'), ('vocab', 'actions')]:
                        gap = measure[below]['y'] - measure[above]['bottom']
                        self.assertGreaterEqual(gap, -1)
                        self.assertLessEqual(gap, 12)
                    expect(popup.locator('.picture-actions .study-shadow-toggle')).to_be_visible()
                    expect(popup.locator('.picture-actions .post-cut-scrap')).to_be_hidden()
                    expect(popup.locator('.picture-word-heading .post-cut-add')).to_be_hidden()
                    expect(popup.locator('.picture-actions .post-cut-add')).to_have_count(0)
                    expect(popup.locator('.flow-write')).to_be_visible()
                    for b in measure['buttons']:
                        self.assertTrue(b['nowrap'])
                        self.assertGreaterEqual(b['x'], measure['text']['x'] - 1)
                        self.assertLessEqual(b['right'], measure['text']['right'] + 1)
                    self.assertEqual(len(measure['buttons']), 2)
                    group = popup.locator('.picture-actions button:not(.post-cut-all):visible')
                    expect(group).to_have_text(['Shadowing', '글쓰기'])
                    exposed = self.learning_menu(popup, 'words')
                    expect(exposed).to_have_accessible_name('단어추가 · 이 그림의 단어 2개 추가')
                    sheet = page.locator('.post-slides-sheet')
                    expect(sheet.locator('[data-post-menu-action=study]')).to_be_visible()
                    expect(sheet.locator('[data-post-menu-action=scrap]')).to_be_visible()
                    self.assertLessEqual(sheet.bounding_box()['x'] + sheet.bounding_box()['width'], width)
                    page.keyboard.press('Escape')
                    expect(sheet).to_have_count(0)
                    for left, right in zip(measure['buttons'], measure['buttons'][1:]):
                        self.assertAlmostEqual(right['x'] - left['right'], 8, delta=1)
                    self.assertLessEqual(max(b['center'] for b in measure['buttons'])-min(b['center'] for b in measure['buttons']), 3)
                    # The CI artifact contains the changed, populated UI rather than an empty mockup.
                    if os.environ.get('STUDY_SCREENSHOTS') and width in (844, 1280) and height > width/2:
                        path = Path(os.environ['STUDY_SCREENSHOTS'])
                        path.mkdir(parents=True, exist_ok=True)
                        popup.locator('#dailyPostPopupBody').evaluate('e=>e.scrollTop=0')
                        page.screenshot(path=str(path/f'adaptive-detail-{width}-{height}.png'))
                    if width in (360, 1236):
                        picker = popup.locator('.emoji-row')
                        field = popup.locator('.cmt-field textarea')
                        expect(picker).to_be_hidden()
                        popup.get_by_role('button', name='이모지 열기').click()
                        expect(field).to_have_value('')
                        expect(picker.locator('button:visible')).to_have_count(10)
                        expect(picker.locator('button').first).to_have_text('❤️')
                        picker.get_by_role('button', name='불꽃').click()
                        expect(field).to_have_value('🔥')
                        expect(picker).to_be_hidden()
                        field.fill('')
                    # Check the next arrow on touch as well as keyboard navigation.
                    if touch:
                        popup.get_by_role('button', name='다음 이미지').tap()
                    else:
                        track.press('ArrowRight')
                    expect(popup.locator('.post-slides-count')).to_have_text('2 / 3')
                    expect(popup.locator('.picture-word-heading .post-cut-add')).to_be_hidden()
                    expect(self.learning_menu(popup,'words')).to_have_accessible_name('단어추가 · 이 그림의 단어 1개 추가')
                    page.keyboard.press('Escape')
                    if width == 1236:
                        popup.locator('.study-shadow-toggle').click()
                        passage=popup.locator('.source-study-player .learning-passage')
                        expect(passage).to_contain_text('A caption')
                        expect(passage).to_contain_text('Read the picture and then its caption.')
                        track.press('ArrowRight')
                        expect(passage).to_have_count(0)
                        expect(popup.locator('.flow-write')).to_be_visible()
                        study=popup.locator('.daily-popup-text-pane .post-slides-study')
                        expect(study).to_be_hidden()
                        extra=popup.locator('.picture-extras .post-cut-all')
                        expect(extra).to_have_text('3개 +')
                        expect(extra).to_be_hidden()
                        popup.locator('.post-words-fold').click()
                        all_words=self.learning_menu(popup,'all-words')
                        expect(all_words).to_have_accessible_name('단어추가 · 게시글 단어 3개 추가')
                        page.keyboard.press('Escape')
                        track.press('ArrowLeft')
                        expect(study).to_be_hidden()
                        expect(popup.locator('.flow-write')).to_be_visible()
                    popup.locator('#dailyPostPopupClose').click()
                    expect(popup).to_be_hidden()
                    expect(card.locator('.post-slides-count')).to_have_text('2 / 3')
                    card.locator('.post-slides-track').press('ArrowLeft')
                    expect(card.locator('.post-slides-count')).to_have_text('1 / 3')
                    # The same viewport policy applies to the reusable comment sheet on all feeds.
                    toggle = card.locator('.board-comment-toggle')
                    toggle.click()
                    sheet = page.locator('.comment-window')
                    expect(sheet.locator('.picture-emoji-more')).to_be_visible()
                    expect(sheet.locator('.emoji-row')).to_be_hidden()
                    sheet.get_by_role('button', name='이모지 열기').click()
                    expect(sheet.locator('.emoji-row button').first).to_have_text('❤️')
                    expect(sheet.locator('.emoji-row')).to_be_visible()
                    expect(sheet).to_be_visible()
                    side = sheet.evaluate("e=>getComputedStyle(e).getPropertyValue('--comment-side').trim()")
                    self.assertEqual(side == '1', not stacked)
                    bounds = sheet.bounding_box()
                    if stacked:
                        self.assertAlmostEqual(bounds['y'] + bounds['height'], height, delta=2)
                    else:
                        self.assertAlmostEqual(bounds['x'] + bounds['width'], page.evaluate('document.documentElement.getBoundingClientRect().width') - 16, delta=2)
                    sheet.get_by_role('button', name='댓글 닫기').click()
                    expect(sheet).to_be_hidden()
                    expect(toggle).to_be_focused()
                    self.assertEqual(self.errors, [])

            card.locator('.daily-title-toggle').click()
            popup.get_by_role('button', name='글쓰기', exact=True).click()
            expect(popup).to_be_hidden()
            expect(page.locator('#studentNotesCard')).to_be_visible()
            expect(page.locator('#studentNotesList')).to_be_visible()

            page.locator('#studentNotesCard').get_by_role('button', name='새 노트', exact=True).click()
            title = page.locator('#studentNoteForm [name=title]')
            title.fill('Keep this note')
            page.evaluate("view('dailyBeatitudes')")
            card.locator('.daily-title-toggle').click()
            popup.get_by_role('button', name='글쓰기', exact=True).click()
            expect(title).to_be_visible()
            expect(title).to_have_value('Keep this note')
            self.assertEqual(self.errors, [])

    def test_toofish_slides_are_swiped_and_shared_as_pictures(self):
        teacher = self.open(teacher=True)
        teacher.evaluate("view('dailyBeatitudes')")
        teacher.evaluate("$('#inlineDailyEditor').open=true")
        form = teacher.locator('#dailyAdminForm')
        form.locator('[name=title]').fill('Episode 1')
        form.locator('.rich-editor').fill('Swipe to read.')
        form.locator('[name=published]').check()
        cuts = self.pictures(19)
        # Numbered files follow their numbers whatever order the picker returns.
        form.locator('[name=slides]').set_input_files(cuts[::-1])
        photos = form.locator('.post-photo')
        expect(photos).to_have_count(19)
        self.assertEqual(teacher.evaluate("postSlidesField($('#dailyAdminForm')).snapshot().match(/cut-\\d+/g)"),
                         [cut['name'][:-4] for cut in cuts])
        form.locator('[name=slides]').set_input_files([dict(cuts[0], name=f'extra-{n}.jpg') for n in range(2)])
        expect(photos).to_have_count(20)
        expect(form.get_by_text('사진은 20장까지 첨부할 수 있어요. (1장 제외)')).to_be_visible()
        expect(form.get_by_role('button', name='사진 추가')).to_be_hidden()
        form.get_by_role('button', name='20번째 사진 삭제').click()
        self.shot(teacher, 'slides-form')
        form.locator('button[type=submit]').first.click()
        expect(teacher.locator('#dailyPosts .daily-post', has_text='Episode 1').locator('.post-slides img')).to_have_count(19)
        self.edit(teacher.locator('#dailyPosts .daily-post', has_text='Episode 1'))
        expect(photos).to_have_count(19)
        self.assertFalse(teacher.evaluate("postEditorDirty('inlineDailyEditor')"))
        self.assertEqual(self.errors, [])

        for width, height in ((360, 740), (844, 390), (1280, 900)):
            page = self.open(width, student_id='file_student')
            page.set_viewport_size(dict(width=width, height=height))
            page.evaluate("view('dailyBeatitudes')")
            card = page.locator('#dailyPosts .daily-post', has_text='Episode 1')
            slides = card.locator('.post-slides')
            expect(slides.locator('.post-slides-count')).to_have_text('1 / 19')
            page.wait_for_load_state('networkidle')
            slides.scroll_into_view_if_needed()
            self.fits(page)
            self.shot(page, f'slides-card-{width}')
            # The picture comes before its caption, and fills a phone from edge to edge.
            frame = slides.locator('.post-slides-track').bounding_box()
            self.assertLess(frame['y'], card.locator('.daily-title-toggle').bounding_box()['y'])
            if width == 360:
                self.assertAlmostEqual(frame['width'], page.locator('#studioMain').bounding_box()['width'], delta=2)
            card.locator('.daily-title-toggle').click()
            slides = page.locator('#dailyPostPopup .post-slides')
            count = slides.locator('.post-slides-count')
            expect(slides.get_by_role('button', name='이전 이미지')).to_be_hidden()
            slides.get_by_role('button', name='다음 이미지').click()
            expect(count).to_have_text('2 / 19')
            slides.locator('.post-slides-track').press('ArrowRight')
            expect(count).to_have_text('3 / 19')
            page.wait_for_function("[...document.querySelectorAll('#dailyPostPopup .post-slides img')].slice(0,4).every(i=>i.naturalWidth)")
            self.shot(page, f'slides-open-{width}')
            if width == 360:
                self.assertLess(slides.bounding_box()['y'], page.locator('#dailyPostPopup .daily-text').bounding_box()['y'])
            if width == 1280:
                spacing = page.evaluate('''()=>{
                    const box=s=>document.querySelector('#dailyPostPopup '+s).getBoundingClientRect(),pane=document.querySelector('#dailyPostPopup .daily-popup-media-pane');
                    const text=box('.daily-popup-text-pane'),talk=box('.daily-popup-comments'),track=box('.post-slides-track'),media=box('.daily-popup-media-pane'),shadow=box('.study-shadow-toggle'),write=box('.picture-actions .flow-write');
                    return {empty:talk.top-text.bottom,talk:talk.height,text:text.height,beside:media.width-track.width,scroll:pane.scrollHeight-pane.clientHeight,
                        edge:write.right-text.right,gap:write.left-shadow.right,close:document.querySelector('#dailyPostPopupClose').textContent};}''')
                # No empty band: the comments have the height the text leaves, and the window fits the picture.
                self.assertLessEqual(spacing['empty'], 24)
                self.assertGreater(spacing['talk'], spacing['text'])
                self.assertLessEqual(spacing['beside'], 72)
                self.assertLessEqual(spacing['scroll'], 1)
                self.assertAlmostEqual(spacing['edge'], -4, delta=1.5)
                self.assertAlmostEqual(spacing['gap'], 8, delta=1)
                self.assertNotIn('✕', spacing['close'])
            # One whole picture fills the frame, and turning the phone keeps it.
            page.set_viewport_size(dict(width=height, height=width))
            expect(count).to_have_text('3 / 19')
            box = slides.locator('.post-slides-track').evaluate('t=>Math.abs(t.scrollLeft-2*t.clientWidth)')
            self.assertLessEqual(box, 2)
            page.set_viewport_size(dict(width=width, height=height))
            # The resize puts the same picture back in place; swiping before that would be undone.
            page.evaluate('()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))')
            slides.locator('.post-slides-track').evaluate('t=>t.scrollTo({left:t.scrollWidth,behavior:"instant"})')
            expect(count).to_have_text('19 / 19')
            expect(slides.get_by_role('button', name='다음 이미지')).to_be_hidden()
            page.evaluate("""()=>{window.shared=[];Object.defineProperty(navigator,'canShare',{value:()=>true,configurable:true});
                Object.defineProperty(navigator,'share',{value:async d=>{if(d.files.length>10)throw new DOMException('Too many','NotAllowedError');window.shared.push(...d.files.map(f=>[f.name,f.type,f.size]));if('url' in d)throw Error('link')},configurable:true})}""")
            page.locator('#dailyPostPopup').get_by_role('button', name='게시글 더보기').click()
            sheet = page.locator('.post-slides-sheet')
            self.shot(page, f'slides-menu-{width}')
            box = sheet.bounding_box()
            self.assertLess(box['width'], 300)
            self.assertTrue(box['x'] >= 0 and box['y'] >= 0 and box['x'] + box['width'] <= width and box['y'] + box['height'] <= height)
            # Chrome refuses more than 10 files at once, so the rest go with the next tap.
            sheet.get_by_role('button', name='사진으로 공유').click()
            expect(sheet.locator('.post-slides-status')).to_have_text('1–10번째 이미지를 보냈어요. 다시 누르면 11–19번째 이미지를 보내요.')
            sheet.get_by_role('button', name='사진으로 공유').click()
            page.wait_for_function('window.shared.length===19')
            shared = page.evaluate('window.shared')
            self.assertEqual(shared[0], ['Toofish-01.jpg', 'image/jpeg', len(cuts[0]['buffer'])])
            self.assertEqual(shared[18][2], len(cuts[18]['buffer']))
            # The share window: Instagram first, and it sends pictures, not a link.
            sheet.get_by_role('button', name='공유', exact=True).click()
            dialog = page.locator('#socialStudioDialog')
            icons = dialog.locator('.social-share-grid>button')
            expect(icons).to_have_count(9)
            self.assertEqual(icons.first.get_attribute('aria-label'), 'Instagram · 사진으로 공유')
            self.assertEqual(dialog.locator('.social-share-grid svg').count(), 9)
            expect(dialog.locator('.social-share-status')).to_contain_text('10장씩')
            self.shot(page, f'share-dialog-{width}')
            boxes = [icons.nth(n).bounding_box() for n in range(9)]
            self.assertEqual(len({round(box['x']) for box in boxes}), 3 if width == 360 else 9)
            self.assertTrue(all(box['width'] >= 44 and box['height'] >= 44 for box in boxes))
            self.assertTrue(all(icons.evaluate_all('all=>all.map(b=>b.scrollWidth<=b.clientWidth+1)')))
            page.evaluate('window.shared=[]')
            icons.first.click()
            page.wait_for_function('window.shared.length===10')
            icons.first.click()
            page.wait_for_function('window.shared.length===19')
            self.assertEqual(page.evaluate('window.shared[18][0]'), 'Toofish-19.jpg')
            # A device that cannot share files still gets the link.
            dialog.get_by_role('button', name='닫기', exact=True).click()
            page.evaluate("()=>{Object.defineProperty(navigator,'canShare',{value:()=>false,configurable:true});window.copyStudioText=async t=>{window.copied=t}}")
            page.evaluate("openShareDialog(dailyRows.find(p=>p.title==='Episode 1'),'daily-beatitudes')")
            dialog.get_by_role('button', name='Instagram · 링크 복사').click()
            page.wait_for_function("window.copied?.includes('utm_source=instagram')")
            dialog.get_by_role('button', name='닫기', exact=True).click()
            page.locator('#dailyPostPopup').get_by_role('button', name='게시글 더보기').click()
            self.assertEqual(self.errors, [])
        downloads = []
        page.on('download', lambda d: downloads.append(d.suggested_filename))
        sheet.get_by_role('button', name='사진 저장').click()
        expect(sheet.locator('.post-slides-status')).to_have_text('이미지 19장을 저장했어요.', timeout=15000)
        self.assertEqual(sorted(downloads), [f'Toofish-{n:02d}.jpg' for n in range(1, 20)])

    def test_toofish_pictures_are_arranged_in_place_and_saved_at_once(self):
        """Order, removal and new pictures wait for the save; words, comments and scraps stay with their own picture."""
        teacher = self.open(teacher=True)
        teacher.evaluate("view('dailyBeatitudes')")
        teacher.evaluate("$('#inlineDailyEditor').open=true")
        form = teacher.locator('#dailyAdminForm')
        form.locator('[name=title]').fill('Arrange me')
        form.locator('.rich-editor').fill('The story text.')
        form.locator('[name=published]').check()
        form.locator('[name=slides]').set_input_files(self.pictures(5))
        form.locator('.post-cut-notes summary').click()
        notes = form.locator('[name=slide_notes]')
        lines = [f'Line {n}. | 줄 {n} | word{n}=단어{n}' for n in range(1, 6)]
        notes.fill('\n'.join(lines))
        question = lambda n: dict(cut=n - 1, kind='type', sentence=f'Line {n}.', answer=f'Line {n}', hint='뜻', wrong=[])
        teacher.evaluate("q=>{$('#dailyAdminForm').elements.quiz.value=JSON.stringify({easy:[],normal:q,hard:[]})}", [question(1), question(3)])
        form.locator('button[type=submit]').first.click()
        card = teacher.locator('#dailyPosts .daily-post', has_text='Arrange me')
        expect(card).to_be_visible()

        def stored():
            with self.studio.db() as c:
                row = c.execute("SELECT id,payload FROM studio_items WHERE kind='daily_marketing' AND json_extract(payload,'$.title')='Arrange me'").fetchone()
            return row['id'], json.loads(row['payload'])
        post, saved = stored()
        first = [s['id'] for s in saved['slides']]
        self.assertEqual([s['text'] for s in saved['slides']], [f'Line {n}.' for n in range(1, 6)])

        # A member keeps the second picture and its word, and comments on the post.
        with self.studio.db() as c:
            c.execute("DELETE FROM studio_items WHERE owner='file_student' AND kind IN ('vocab','scrap')")
        member = self.open(390, student_id='file_student')
        for path, data in (('studio/action', dict(action='slide_scrap_add', post_id=post, slide_id=first[1])),
                           ('studio/action', dict(action='vocab_add', expression='word2', meaning='단어2', source_sentence='Line 2.', source_kind='community'))):
            member.evaluate('([path,data])=>api(path,data)', [path, data])
        with self.studio.db() as c:
            c.execute('INSERT INTO board_comments(id,post_id,student_id,name,content,created) VALUES(?,?,?,?,?,?)',
                      ('arranged-comment', 'daily:' + post, 'file_student', 'File Example', 'A kept comment', time.time()))

        def kept():
            with self.studio.db() as c:
                return ([tuple(r) for r in c.execute("SELECT id,payload FROM studio_items WHERE owner='file_student' AND kind IN ('vocab','scrap') ORDER BY id")],
                        [tuple(r) for r in c.execute('SELECT id,post_id,content FROM board_comments WHERE post_id=?', ('daily:' + post,))])
        before = kept()
        self.assertEqual((len(before[0]), len(before[1])), (2, 1))

        photos = form.locator('.post-photo')
        order = lambda: teacher.evaluate("postSlidesField($('#dailyAdminForm')).ids()")
        shown = form.locator('.post-photo-stage .post-slides-count')
        def drag(source, target):
            photos.nth(source).evaluate("tile=>tile.scrollIntoView({block:'center',behavior:'instant'})")
            expect(photos.nth(source)).to_be_in_viewport()
            expect(photos.nth(target)).to_be_in_viewport()
            a, b = photos.nth(source).bounding_box(), photos.nth(target).bounding_box()
            teacher.mouse.move(a['x'] + 20, a['y'] + 40)
            teacher.mouse.down()
            teacher.mouse.move(a['x'] + 40, a['y'] + 40, steps=3)
            teacher.mouse.move(b['x'] + 20, b['y'] + 40, steps=6)

        # Real pictures, no names; a tap and a swipe show the same one.
        self.edit(card)
        expect(photos).to_have_count(5)
        expect(form.locator('.post-photo-count')).to_have_text('5/20')
        self.assertNotIn('cut-', form.inner_text())
        teacher.wait_for_function("[...document.querySelectorAll('.post-photo img')].every(i=>i.naturalWidth)")
        form.get_by_role('button', name='4번째 사진', exact=True).click()
        expect(shown).to_have_text('4 / 5')
        form.locator('.post-photo-stage .post-slides-track').press('ArrowLeft')
        expect(shown).to_have_text('3 / 5')
        expect(form.get_by_role('button', name='3번째 사진', exact=True)).to_have_attribute('aria-pressed', 'true')

        # Dragging and × change nothing until the save; cancelling brings everything back.
        photos.first.scroll_into_view_if_needed()
        drag(4, 0)
        self.shot(teacher, 'photos-drag')
        teacher.mouse.up()
        self.assertEqual(order(), [first[n] for n in (4, 0, 1, 2, 3)])
        expect(shown).to_have_text('1 / 5')
        expect(photos.locator('.post-photo-number')).to_have_text(['1', '2', '3', '4', '5'])
        self.assertEqual(notes.input_value().split('\n'), [lines[n] for n in (4, 0, 1, 2, 3)])
        form.get_by_role('button', name='2번째 사진 삭제').click()
        expect(photos).to_have_count(4)
        self.assertEqual(notes.input_value().split('\n'), [lines[n] for n in (4, 1, 2, 3)])
        self.assertTrue(teacher.evaluate("postEditorDirty('inlineDailyEditor')"))
        self.assertEqual(stored()[1], saved)
        teacher.locator('#dailyAdminCancel').click()
        self.edit(card)
        self.assertEqual(order(), first)
        self.assertEqual(notes.input_value().split('\n'), lines)
        self.assertFalse(teacher.evaluate("postEditorDirty('inlineDailyEditor')"))

        # An upload that breaks off, and then a save that does, leave the post as it was and keep the draft.
        drag(4, 0)
        teacher.mouse.up()
        self.assertEqual(order(), [first[n] for n in (4, 0, 1, 2, 3)])
        form.get_by_role('button', name='2번째 사진 삭제').click()
        fresh = [dict(p, name=f'new-{n}.jpg') for n, p in enumerate(self.pictures(3))]
        form.locator('[name=slides]').set_input_files(fresh)
        expect(photos).to_have_count(7)
        sent = []
        def upload(route):
            sent.append(1)
            return route.fulfill(status=503, json=dict(error='연결이 끊겼어요.')) if len(sent) == 2 else route.continue_()
        teacher.route('**/api/admin/attachment-file', upload)
        save, status = form.locator('button[type=submit]').first, teacher.locator('#dailyAdminStatus')
        save.click()
        expect(status).to_have_text('6번째 사진 · 연결이 끊겼어요.')
        self.assertEqual(stored()[1], saved)
        teacher.route('**/api/admin/daily-beatitudes/save', lambda route: route.fulfill(status=503, json=dict(error='저장하지 못했어요.')))
        save.click()
        expect(status).to_have_text('저장하지 못했어요.')
        self.assertEqual(stored()[1], saved)
        expect(photos).to_have_count(7)
        # The server failing inside its own transaction changes nothing either.
        teacher.unroute('**/api/admin/daily-beatitudes/save')
        import studio_daily_posts
        with patch.object(studio_daily_posts, 'studio_save', side_effect=ValueError('저장 중 오류')):
            save.click()
            expect(status).to_have_text('저장 중 오류')
        self.assertEqual(stored()[1], saved)

        # Trying again saves order, removal and additions together. Untouched words are left to the server.
        with teacher.expect_request('**/api/admin/daily-beatitudes/save') as request:
            save.click()
        self.assertNotIn('slide_notes', request.value.post_data_json)
        expect(card).to_be_visible()
        teacher.wait_for_function("!postEditors.inlineDailyEditor.saving")
        now = stored()[1]
        self.assertEqual([s['id'] for s in now['slides'][:4]], [first[n] for n in (4, 1, 2, 3)])
        self.assertEqual(len(now['slides']), 7)
        by_id = {s['id']: s for s in saved['slides']}
        self.assertEqual(now['slides'][:4], [by_id[s['id']] for s in now['slides'][:4]])
        # A question stays on its own picture; the removed picture takes its question along.
        self.assertEqual([(q['slide'], q['answer']) for q in saved['quiz']['normal']], [(first[0], 'Line 1'), (first[2], 'Line 3')])
        self.assertEqual(now['quiz'], dict(saved['quiz'], normal=saved['quiz']['normal'][1:]))
        self.assertEqual({k: v for k, v in now.items() if k not in ('slides', 'quiz')}, {k: v for k, v in saved.items() if k not in ('slides', 'quiz')})
        self.assertEqual(kept(), before)
        member.reload()
        member.wait_for_function('sessionReady&&!!student')
        member.evaluate("view('dailyBeatitudes')")
        member.wait_for_load_state('networkidle')
        row = member.evaluate("(({slides,scrapped_slides,comments})=>({at:slides.findIndex(s=>s.id===scrapped_slides[0]),text:slides[1].text,comments:comments.length}))(dailyRows.find(p=>p.title==='Arrange me'))")
        self.assertEqual(row, dict(at=1, text='Line 2.', comments=1))
        self.assertEqual(self.errors, [])

        # A finger holds and drags; without the hold the same movement only scrolls.
        context = self.browser.new_context(viewport=dict(width=390, height=844), has_touch=True, is_mobile=True, service_workers='block',
                                           reduced_motion='reduce', storage_state=teacher.context.storage_state())
        self.addCleanup(context.close)
        teacher = context.new_page()
        teacher.set_default_timeout(8000)
        teacher.goto(self.url)
        teacher.wait_for_function("typeof sessionReady!=='undefined'&&sessionReady&&admin")
        teacher.evaluate("view('dailyBeatitudes')")
        teacher.wait_for_load_state('networkidle')
        self.edit(teacher.locator('#dailyPosts .daily-post', has_text='Arrange me'))
        form = teacher.locator('#dailyAdminForm')
        photos = form.locator('.post-photo')
        expect(photos).to_have_count(7)
        photos.last.scroll_into_view_if_needed()
        ids, touch = order(), context.new_cdp_session(teacher)
        def finger(kind, x=0, y=0):
            touch.send('Input.dispatchTouchEvent', dict(type=kind, touchPoints=[] if kind == 'touchEnd' else [dict(x=x, y=y)]))
        for hold in (0, 500):
            a, b = photos.nth(1).bounding_box(), photos.nth(3).bounding_box()
            scrolled = teacher.evaluate('scrollY')
            finger('touchStart', a['x'] + 20, a['y'] + 40)
            teacher.wait_for_timeout(hold)
            for step in range(1, 9):
                finger('touchMove', a['x'] + 20 + (b['x'] - a['x']) * step / 8, a['y'] + 40)
            expect(form.locator('.post-photo-held')).to_have_count(1 if hold else 0)
            if hold:
                self.assertEqual(teacher.evaluate('scrollY'), scrolled)
                self.shot(teacher, 'photos-drag-phone')
            finger('touchEnd')
        expect(form.locator('.post-photo-held')).to_have_count(0)
        self.assertEqual(order(), [ids[n] for n in (0, 2, 3, 1, 4, 5, 6)])
        for width in (320, 390, 844, 1280):
            teacher.set_viewport_size(dict(width=width, height=390 if width == 844 else 844))
            self.fits(teacher)
            cross, tile = photos.first.locator('.post-photo-remove').bounding_box(), photos.first.bounding_box()
            self.assertGreaterEqual(cross['width'], 32)
            self.assertLess(cross['width'], tile['width'] * .6)

    def test_picture_posts_are_read_one_at_a_time(self):
        teacher = self.open(teacher=True)
        for title in ('Column one', 'Column two'):
            teacher.evaluate("view('dailyBeatitudes')")
            teacher.evaluate("$('#inlineDailyEditor').open=true")
            form = teacher.locator('#dailyAdminForm')
            form.locator('[name=title]').fill(title)
            form.locator('.rich-editor').fill('Read one at a time.')
            form.locator('[name=published]').check()
            form.locator('[name=slides]').set_input_files(self.pictures(4))
            expect(form.locator('.post-photo')).to_have_count(4)
            form.locator('button[type=submit]').first.click()
            expect(teacher.locator('#dailyPosts .daily-post', has_text=title)).to_be_visible()
        for width, height in ((360, 740), (768, 1024), (844, 390), (1280, 720), (1920, 1080)):
            page = self.open(width, student_id='file_student')
            page.set_viewport_size(dict(width=width, height=height))
            page.evaluate("view('dailyBeatitudes')")
            page.wait_for_load_state('networkidle')
            first, second = (page.locator('#dailyPosts .daily-post', has_text=t) for t in ('Column two', 'Column one'))
            a, b = sorted((first.bounding_box(), second.bounding_box()), key=lambda box: box['y'])
            self.assertAlmostEqual(a['x'], b['x'], delta=1)
            self.assertGreaterEqual(b['y'], a['y'] + a['height'])
            feed = page.locator('#dailyPosts').bounding_box()
            self.assertAlmostEqual(a['x'] + a['width'] / 2, feed['x'] + feed['width'] / 2, delta=2)
            picture = first.locator('.post-slides-track').bounding_box()
            title = first.locator('.daily-title-toggle')
            if width > 900:
                # Beside each other on a computer: the whole post fits one screen under the header.
                # The card is only as wide as its picture and text (owner decision, December 31, 2026).
                self.assertAlmostEqual(a['width'], picture['width'] + 446, delta=2)
                self.assertGreaterEqual(title.bounding_box()['x'], picture['x'] + picture['width'])
                # Close to the picture and easy to read across (owner request, December 30, 2026).
                self.assertTrue(360 <= first.locator('.daily-text').bounding_box()['width'] <= 401)
                self.assertLessEqual(first.bounding_box()['height'], height - page.locator('body>header').bounding_box()['height'])
                self.assertGreaterEqual(picture['width'], 400)
            elif width > 600:
                self.assertLessEqual(a['width'], 601)
                self.assertLessEqual(picture['height'], max(400, height * .75) + 1)
            expect(first.locator('.post-slides-info')).to_contain_text('년')
            # The same compact dots follow the active picture in every entry point.
            bar = first.locator('.post-slides-bar')
            expect(bar.locator('.post-page-dot')).to_have_count(4)
            expect(bar.locator('.is-current')).to_have_attribute('data-page', '1')
            first.locator('.post-slides-track').press('ArrowRight')
            expect(first.locator('.post-slides-count')).to_have_text('2 / 4')
            expect(bar.locator('.is-current')).to_have_attribute('data-page', '2')
            self.fits(page)
            first.scroll_into_view_if_needed()
            self.shot(page, f'slides-column-{width}')
            # The opened post goes on from the same picture, and the list from where the reader stopped.
            popup = page.locator('#dailyPostPopup')
            if width > 900:
                first.locator('.post-slides-track').click()
            else:
                first.locator('.post-slides-track').click()
                expect(popup).to_be_hidden()
                title.click()
            count = popup.locator('.post-slides-count')
            expect(count).to_have_text('2 / 4')
            seen = "t=>Math.round(t.scrollLeft/t.clientWidth)"
            self.assertEqual(popup.locator('.post-slides-track').evaluate(seen), 1)
            popup.locator('.post-slides-track').press('ArrowRight')
            expect(count).to_have_text('3 / 4')
            if width > 900:
                # The post on the left, its words and then the comments on the right.
                shown, words, comments = (popup.locator(s).bounding_box() for s in ('.daily-popup-media-pane', '.daily-popup-text-pane', '.daily-popup-comments'))
                self.assertLessEqual(shown['x'] + shown['width'], min(words['x'], comments['x']))
                self.assertLessEqual(words['y'] + words['height'], comments['y'] + 1)
                self.assertGreaterEqual(comments['height'], shown['height'] * .3)
            # A refresh of the opened post keeps the picture too.
            page.evaluate('refreshDailyPostPopup(dailyRows)')
            expect(count).to_have_text('3 / 4')
            close = popup.locator('#dailyPostPopupClose')
            # The writer is named once, in one row with the date, the menu and the close button.
            row = [popup.locator(s).bounding_box() for s in ('.post-slides-name', '.post-slides-more', '#dailyPostPopupClose')]
            self.assertEqual((popup.get_by_text('Blissful', exact=True).count(), popup.get_by_text('Toofish', exact=True).count()), (1, 0))
            self.assertEqual(popup.locator('#dailyPostPopupTitle').bounding_box()['width'], 1)
            # Desktop uses a white reading column. Mobile keeps the site header.
            header, color = popup.locator('.daily-popup-header'), "e=>getComputedStyle(e).backgroundColor"
            if width >= 1024 and height > 560:
                self.assertEqual(header.evaluate(color), 'rgb(255, 255, 255)')
                self.assertGreaterEqual(header.bounding_box()['x'], shown['x'] + shown['width'])
                self.assertLessEqual(header.bounding_box()['y'] + header.bounding_box()['height'], words['y'])
            else:
                self.assertEqual(header.evaluate(color), page.locator('body>header').evaluate(color))
                self.assertAlmostEqual(header.bounding_box()['width'], popup.bounding_box()['width'], delta=2)
            middles = [b['y'] + b['height'] / 2 for b in row]
            self.assertLess(max(middles) - min(middles), 3)
            for a, b in zip(row, row[1:]):
                self.assertLessEqual(a['x'] + a['width'], b['x'] + 1)
            self.assertEqual(close.inner_text().strip(), '닫기')
            box = close.bounding_box()
            self.assertLessEqual(box['x'] + box['width'], page.evaluate('document.documentElement.clientWidth'))
            close.click()
            expect(first.locator('.post-slides-count')).to_have_text('3 / 4')
            self.assertEqual(first.locator('.post-slides-track').evaluate(seen), 2)
            self.assertEqual(self.errors, [])
            if width == 360:
                # On a phone the header stays as it is and only the bottom menu marks the current page.
                header = page.locator('body>header').bounding_box()
                for place in ('treedays', 'learning', 'profile', 'toofish'):
                    page.locator(f'#studioBottomMenu [data-place={place}]').click()
                    expect(page.locator('#studioBottomMenu [aria-current=page]')).to_have_attribute('data-place', place)
                    expect(page.locator('#studioHeaderMenuToggle')).not_to_have_attribute('data-current-section', '')
                    self.assertEqual(page.locator('body>header').bounding_box(), header)

    def test_toofish_post_plays_background_music(self):
        teacher = self.open(teacher=True)
        teacher.evaluate("view('dailyBeatitudes')")
        teacher.evaluate("$('#inlineDailyEditor').open=true")
        form = teacher.locator('#dailyAdminForm')
        form.locator('[name=title]').fill('Music episode')
        form.locator('.rich-editor').fill('Listen and swipe.')
        form.locator('[name=published]').check()
        form.locator('[name=slides]').set_input_files(self.pictures(3))
        expect(form.locator('.post-photo')).to_have_count(3)
        expect(form.locator('.post-music-editor button').first).to_be_visible()
        track = teacher.evaluate("Object.entries(journalTracks).find(([,s])=>s.title==='Sneaky Snitch')[0]")
        teacher.evaluate("setPostMusic($('#dailyAdminForm'),{track:'%s',start:5,length:30})" % track)
        expect(form.locator('.post-music-editor')).to_contain_text('Sneaky Snitch')
        self.assertIn('image/svg+xml', form.locator('.journal-song-title').evaluate("el=>getComputedStyle(el,'::before').maskImage"))
        form.locator('.post-music-field').scroll_into_view_if_needed()
        self.shot(teacher, 'music-form')
        # The picker opens over the form without publishing it.
        form.locator('.journal-song-editor .journal-song-title').click()
        expect(form.locator('.music-sheet')).to_be_visible()
        self.shot(teacher, 'music-picker')
        teacher.keyboard.press('Escape')
        form.locator('button[type=submit]').first.click()
        card = teacher.locator('#dailyPosts .daily-post', has_text='Music episode')
        expect(card.locator('.post-music')).to_contain_text('Sneaky Snitch')
        self.assertIn('image/svg+xml', card.locator('.post-music .journal-song').evaluate("el=>getComputedStyle(el,'::before').maskImage"))
        self.edit(card)
        expect(form.locator('.post-music-editor')).to_contain_text('Sneaky Snitch')
        self.assertFalse(teacher.evaluate("postEditorDirty('inlineDailyEditor')"))
        self.assertEqual(self.errors, [])

        # A visitor who opened the post's own link hears it too.
        post = teacher.evaluate("dailyRows.find(p=>p.title==='Music episode').id")
        for width, height, path, identity in ((360, 740, f'public/beatitudes/{post}', {}), (360, 740, '', dict(student_id='file_student')),
                                              (844, 390, '', dict(student_id='file_student')), (1280, 900, f'public/beatitudes/{post}', {})):
            page = self.open(width, path, **identity)
            page.set_viewport_size(dict(width=width, height=height))
            page.evaluate("""()=>{window.live=new Set();
                HTMLMediaElement.prototype.play=function(){window.live.add(this);return Promise.resolve()};
                const pause=HTMLMediaElement.prototype.pause;
                HTMLMediaElement.prototype.pause=function(){window.live.delete(this);pause.call(this)}}""")
            page.evaluate("$('#dailyPostPopup').open&&$('#dailyPostPopup').close()")
            page.evaluate("view('dailyBeatitudes')")
            name = f'{width}-{"member" if identity else "visitor"}'
            card = page.locator('#dailyPosts .daily-post', has_text='Music episode')
            # Background polling can continue after the requested card is ready.
            expect(card.locator('.post-music .journal-song')).to_be_attached()
            card.locator('.post-slides').scroll_into_view_if_needed()
            listed = card.locator('.post-music .journal-song')
            expect(listed).to_have_attribute('aria-pressed', 'true')
            self.fits(page)
            self.shot(page, f'music-card-{name}')
            card.locator('.daily-title-toggle').click()
            popup = page.locator('#dailyPostPopup')
            song = popup.locator('.post-music .journal-song')
            expect(song).to_have_attribute('aria-pressed', 'true')
            # Opening the post hands the sound over; it never plays twice.
            page.wait_for_function('window.live.size===1')
            expect(listed).to_have_attribute('aria-pressed', 'false')
            popup.locator('.post-slides-track').press('ArrowRight')
            expect(popup.locator('.post-slides-count')).to_have_text('2 / 3')
            expect(song).to_have_attribute('aria-pressed', 'true')
            # The progress bar stays below the picture, clear of the subtitles.
            picture = popup.locator('.post-slides-track').bounding_box()
            expect(popup.locator('.post-slides-count')).to_be_visible()
            progress=popup.get_by_role('progressbar',name='그림 진행 상황')
            expect(progress).to_have_attribute('aria-valuetext','2 / 3')
            self.assertGreaterEqual(progress.bounding_box()['y'], picture['y'] + picture['height'] - 1)
            # The licence is named in ⋯, not on the post.
            expect(popup.locator('.post-music .music-credit')).to_be_hidden()
            popup.locator('.post-slides-more').click()
            sheet = page.locator('.post-slides-sheet')
            expect(sheet).to_contain_text('CC BY 4.0')
            expect(sheet).to_contain_text('© ')
            page.keyboard.press('Escape')
            expect(sheet).to_have_count(0)
            action = song.locator('span:last-child')
            expect(action).to_be_visible()
            self.assertEqual(action.evaluate("e=>getComputedStyle(e,'::after').content"), 'none')
            self.assertNotIn(action.evaluate("e=>getComputedStyle(e,'::before').backgroundImage"), ('none', '0px'))
            self.assertIn('일시정지', song.get_attribute('aria-label'))
            self.shot(page, f'music-open-{name}')
            song.click()
            expect(song).to_have_attribute('aria-pressed', 'false')
            page.wait_for_function('window.live.size===0')
            self.assertEqual(action.evaluate("e=>getComputedStyle(e,'::after').content"), 'none')
            self.assertNotIn(action.evaluate("e=>getComputedStyle(e,'::before').borderLeftWidth"), ('none', '0px'))
            self.assertIn('재생', song.get_attribute('aria-label'))
            song.click()
            page.wait_for_function('window.live.size===1')
            page.locator('#dailyPostPopupClose').click()
            expect(listed).to_have_attribute('aria-pressed', 'true')
            page.wait_for_function('window.live.size===1')
            page.evaluate("view('account')")
            page.wait_for_function('window.live.size===0')
            self.assertEqual(self.errors, [])

        # A song hosted here with its own credit line really plays, and the line stays in ⋯.
        teacher.evaluate("setPostMusic($('#dailyAdminForm'),{track:'signstonowhere',start:20,length:30})")
        form.locator('button[type=submit]').first.click()
        card = teacher.locator('#dailyPosts .daily-post', has_text='Music episode')
        expect(card.locator('.post-music')).to_contain_text('Signs To Nowhere')
        page = self.open(390, f'public/beatitudes/{post}')
        # The player is never added to the page, so keep each one that starts.
        page.evaluate('''()=>{window.started=new Set();const play=HTMLMediaElement.prototype.play;
            HTMLMediaElement.prototype.play=function(){window.started.add(this);return play.call(this)}}''')
        page.evaluate("$('#dailyPostPopup').open&&$('#dailyPostPopup').close()")
        page.evaluate("view('dailyBeatitudes')")
        page.locator('#dailyPosts .daily-post', has_text='Music episode').locator('.daily-title-toggle').click()
        popup = page.locator('#dailyPostPopup')
        song = popup.locator('.post-music .journal-song')
        if song.get_attribute('aria-pressed') != 'true':
            song.click()
        page.wait_for_function("()=>[...window.started].some(a=>!a.paused&&a.currentTime>20.1&&a.currentSrc.endsWith('/signstonowhere.mp3'))")
        expect(popup.locator('.post-music .music-credit')).to_be_hidden()
        expect(song).to_have_accessible_name('Signs To Nowhere · 일시정지')
        page.evaluate("()=>{window.clip=[...window.started].find(a=>!a.paused);window.clip.currentTime=25}")
        song.click()
        self.assertTrue(page.evaluate("window.clip.paused"))
        song.click()
        page.wait_for_function("()=>!window.clip.paused && window.clip.currentTime>=25",timeout=2000)
        self.shot(page, 'music-signs')
        popup.locator('.post-slides-more').click()
        sheet = page.locator('.post-slides-sheet')
        expect(sheet).to_contain_text('Music: Signs To Nowhere by Shane Ivers - https://www.silvermansound.com')
        expect(sheet).to_contain_text('CC BY 4.0')
        self.shot(page, 'music-signs-credit')
        self.assertEqual(self.errors, [])
        self.edit(card)

        # An Apple Music song stays folded until its title is tapped, then plays in Apple's own frame.
        teacher.route('https://embed.music.apple.com/**', lambda route: route.fulfill(content_type='text/html', body='<p>Player</p>'))
        teacher.route('**/api/diary/music?*', lambda route: route.fulfill(json=dict(items=[dict(track='apple:1234567', title='Example Song', artist='Example Artist')])))
        teacher.evaluate("setPostMusic($('#dailyAdminForm'),{track:'apple:1234567'})")
        # Captions nobody touched are left out of the save, so the server keeps its own.
        with teacher.expect_request('**/api/admin/daily-beatitudes/save') as saved:
            form.locator('button[type=submit]').first.click()
        self.assertNotIn('slide_notes', saved.value.post_data_json)
        apple = card.locator('.post-music .journal-apple-toggle')
        expect(apple).to_contain_text('Example Song')
        expect(card.locator('iframe')).to_have_count(0)
        apple.click()
        expect(card.locator('.post-music iframe')).to_be_visible()
        self.shot(teacher, 'music-apple')
        apple.click()
        self.edit(card)
        expect(form.locator('.post-music-editor')).to_contain_text('Example Song')
        teacher.evaluate("setPostMusic($('#dailyAdminForm'),null)")
        form.locator('button[type=submit]').first.click()
        expect(card.locator('.post-music')).to_be_hidden()

    def test_toofish_words_and_single_cuts_go_to_my_notes(self):
        teacher = self.open(teacher=True)
        teacher.evaluate("view('dailyBeatitudes')")
        teacher.evaluate("$('#inlineDailyEditor').open=true")
        form = teacher.locator('#dailyAdminForm')
        form.locator('[name=title]').fill('Cut words')
        form.locator('.rich-editor').fill('Learn from each cut.')
        form.locator('[name=published]').check()
        form.locator('[name=slides]').set_input_files(self.pictures(3))
        expect(form.locator('.post-photo')).to_have_count(3)
        form.locator('.post-cut-notes summary').click()
        notes = form.locator('[name=slide_notes]')
        lines = "\nHe can't afford lunch. / Sadly. | 점심 사 먹을 돈이 없어요. | can't afford=~을 살 형편이 안 되다; decent=괜찮은\n | | hesitate"
        notes.fill(lines)
        form.locator('button[type=submit]').first.click()
        expect(teacher.locator('#dailyAdminStatus')).to_contain_text('3번째 줄')
        notes.fill(lines + '=망설이다')
        self.shot(teacher, 'cuts-form')
        form.locator('button[type=submit]').first.click()
        card = teacher.locator('#dailyPosts .daily-post', has_text='Cut words')
        expect(card).to_be_visible()
        expect(card.locator('.post-cut-quick')).to_have_count(0)
        self.edit(card)
        expect(notes).to_have_value(lines + '=망설이다')
        self.assertFalse(teacher.evaluate("postEditorDirty('inlineDailyEditor')"))
        post = teacher.evaluate("dailyRows.find(p=>p.title==='Cut words').id")

        visitor = self.open(360, f'public/beatitudes/{post}')
        expect(visitor.locator('#dailyPostPopup .post-slides-count')).to_have_text('1 / 3')
        expect(visitor.locator('.post-cut-quick')).to_have_count(0)
        visitor.locator('#dailyPostPopup .picture-sample').get_by_role('button', name='스크랩').click()
        expect(visitor.locator('.picture-login')).to_contain_text('로그인')
        # A visitor reads the words. Only a member can keep them.
        expect(visitor.locator('#dailyPostPopup .post-word')).to_have_count(3)
        expect(visitor.locator('.post-word-add')).to_have_count(0)

        for width, height in ((360, 740), (844, 390), (1280, 900)):
            with self.studio.db() as c:
                c.execute("DELETE FROM studio_items WHERE owner='file_student' AND kind IN ('vocab','scrap')")
            page = self.open(width, student_id='file_student')
            page.set_viewport_size(dict(width=width, height=height))
            page.evaluate("view('dailyBeatitudes')")
            page.wait_for_load_state('networkidle')
            slides = page.locator('#dailyPosts .daily-post', has_text='Cut words')
            words = slides.locator('.post-cut-quick button', has_text=re.compile('^단어추가$'))
            every = slides.locator('.post-cut-quick button[aria-label="모든단어 단어장에 추가"]')
            expect(words).to_have_count(0)
            expect(every).to_have_text('+ 모든단어')
            slides.locator('.post-slides-more').scroll_into_view_if_needed()
            self.shot(page, f'cuts-cover-{width}')
            track = slides.locator('.post-slides-track')
            track.press('ArrowRight')
            expect(words).to_have_count(1)
            expect(every).to_have_count(0)
            slides.locator('.post-slides-more').scroll_into_view_if_needed()
            self.fits(page)
            self.shot(page, f'cuts-card-{width}')
            choice=self.learning_menu(slides,'words')
            self.assertGreaterEqual(choice.bounding_box()['height'], 44)
            choice.click()
            expect(words).to_have_count(0)
            self.learning_menu(slides,'scrap').click()
            expect(slides.locator('.post-cut-scrap')).to_have_text('공부하기')
            with self.studio.db() as c:
                saved = [dict(kind=r['kind'], **json.loads(r['payload'])) for r in
                         c.execute("SELECT kind,payload FROM studio_items WHERE owner='file_student' AND kind IN ('vocab','scrap') ORDER BY created")]
            vocab = [r for r in saved if r['kind'] == 'vocab']
            self.assertEqual([r['expression'] for r in vocab], ["can't afford", 'decent'])
            self.assertEqual(vocab[0]['source_sentence'], "He can't afford lunch. Sadly.")
            scrap = next(r for r in saved if r['kind'] == 'scrap')
            self.assertEqual((scrap['title'], scrap['source_type']), ('Cut words · 2 / 3', 'slide'))
            # A new visit still shows this cut as kept, and My Notes shows its picture.
            page.reload()
            page.wait_for_function('sessionReady&&!!student')
            page.evaluate("view('dailyBeatitudes')")
            page.wait_for_load_state('networkidle')
            slides.locator('.post-slides-track').press('ArrowRight')
            expect(slides.locator('.post-cut-scrap')).to_have_text('공부하기')
            # The last picture offers its own words and every word on one row; saved words are skipped.
            expect(slides.locator('.post-slides-count')).to_have_text('2 / 3')
            page.wait_for_timeout(500)
            track.press('ArrowRight')
            expect(slides.locator('.post-slides-count')).to_have_text('3 / 3')
            expect(words).to_have_count(1)
            row = slides.locator('.post-slides-actions button:visible')
            row.first.scroll_into_view_if_needed()
            boxes = [b.bounding_box() for b in row.all()]
            middles = [b['y'] + b['height'] / 2 for b in boxes]
            self.assertLess(max(middles) - min(middles), 3, width)
            expect(slides.locator('.post-cut-quick')).to_be_hidden()
            self.learning_menu(slides,'all-words')
            choices=page.locator('.post-slides-sheet [data-post-menu-action]')
            self.assertGreaterEqual(choices.count(), 3)
            self.assertTrue(all(b.bounding_box()['height']>=44 for b in choices.all()))
            page.keyboard.press('Escape')
            self.assertLessEqual(max(b['height'] for b in boxes), 44)
            frame = slides.bounding_box()
            self.assertLessEqual(boxes[-1]['x'] + boxes[-1]['width'], frame['x'] + frame['width'] + 1)
            self.fits(page)
            self.shot(page, f'cuts-last-{width}')
            self.learning_menu(slides,'all-words').click()
            expect(page.locator('#studioToast.show')).to_have_text('단어장에 추가되었습니다단어장 보기')
            expect(every).to_have_count(0)
            expect(words).to_have_count(0)
            with self.studio.db() as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM studio_items WHERE owner='file_student' AND kind='vocab'").fetchone()[0], 3)
            page.evaluate("view('myLessons')")
            page.evaluate("activateMyLessonTab('vocab')")
            page.evaluate("selectNotebookPane('scrap')")
            picture = page.locator('#scrapList .scrap-slide')
            expect(picture).to_be_visible()
            page.wait_for_function("document.querySelector('#scrapList .scrap-slide')?.naturalWidth>0")
            self.fits(page)
            self.shot(page, f'cuts-scrap-{width}')
            self.assertEqual(self.errors, [])

    def test_a_cover_without_words_leads_to_the_whole_post(self):
        from studio_attachment_files import init_attachment_files
        raw = self.pictures(1)[0]['buffer']
        notes = [dict(text='Nine Judges', meaning='아홉 명의 판사'),
                 dict(text='He followed the rule.', meaning='그는 규칙을 따랐어요.', words=[dict(expression='rule', meaning='규칙')]),
                 dict(text='The judge agreed.', meaning='판사가 동의했어요.', words=[dict(expression='judge', meaning='판사')])]
        slides = [dict(id=f'c{n}' * 16, name='cut.jpg', **note) for n, note in enumerate(notes)]

        def clean():
            with self.studio.db() as c:
                c.execute("DELETE FROM studio_items WHERE id='judges' OR owner='file_student' AND kind IN ('vocab','scrap')")

        def published(value):
            with self.studio.db() as c:
                c.execute("UPDATE studio_items SET payload=json_set(payload,'$.published',json(?)) WHERE id='judges'", (value,))
        self.addCleanup(clean)
        with self.studio.db() as c:
            init_attachment_files(c)
            c.executemany('INSERT OR REPLACE INTO attachment_files(id,name,data,created) VALUES(?,?,?,1)', [(s['id'], s['name'], raw) for s in slides])
        for width, height in ((320, 640), (390, 844), (1280, 800)):
            with self.subTest(width=width):
                clean()
                with self.studio.db() as c:
                    c.execute("INSERT INTO studio_items(id,kind,owner,payload,created) VALUES('judges','daily_marketing','public_marketing',?,?)",
                              (json.dumps(dict(source='직접 작성', category='Daily English', url='', title='Nine Judges', content='본문', expression='', published=True,
                                               rich=None, attachment=None, slides=slides)), time.time() + 500))
                page = self.open(width, student_id='file_student')
                page.set_viewport_size(dict(width=width, height=height))
                page.evaluate("view('dailyBeatitudes')")
                card = page.locator('#dailyPosts .daily-post', has_text='Nine Judges')
                toast, lesson = page.locator('#studioToast'), page.locator('#learningToolsDialog .scrap-lesson')
                count, levels = lesson.locator('.scrap-lesson-count'), lesson.locator('.scrap-lesson-levels')
                whole = lambda place: place.get_by_role('button', name='글 전체 공부하기')
                self.learning_menu(card,'scrap').click()
                expect(toast).to_contain_text('이 그림 1장을 스크랩했어요')
                expect(whole(toast)).to_be_visible()
                self.fits(page)
                self.shot(page, f'whole-toast-{width}')
                # The button of the kept cover starts the whole post too, not a lesson of one page.
                kept_button = card.locator('.post-cut-scrap')
                expect(kept_button).to_have_text('공부하기')
                self.learning_menu(card,'scrap').click()
                expect(count).to_have_text('Read & Understand 1 / 5')
                page.locator('#learningToolsClose').click()
                # The kept cover never opens a lesson of one page.
                page.evaluate("view('myLessons')")
                page.evaluate("activateMyLessonTab('vocab')")
                page.evaluate("selectNotebookPane('scrap')")
                page.wait_for_load_state('networkidle')
                kept = page.locator('#scrapList .scrap-card', has_text='1 / 3')
                expect(kept.locator('.scrap-card-state')).to_have_text('그림 1장')
                expect(kept.locator('.scrap-lesson-start')).to_have_count(1)
                self.fits(page)
                self.shot(page, f'whole-card-{width}')
                # At the limit the reason is shown and the button works again.
                refuse = lambda route: route.fulfill(status=400, json=dict(error='최대 300개까지 스크랩할 수 있습니다.'))
                page.route('**/api/studio/action', refuse)
                whole(kept).click()
                expect(page.get_by_text('최대 300개까지 스크랩할 수 있습니다.').first).to_be_visible()
                expect(whole(kept)).to_be_enabled()
                expect(page.locator('#learningToolsDialog')).to_be_hidden()
                page.unroute('**/api/studio/action', refuse)
                whole(kept).click()
                expect(count).to_have_text('Read & Understand 1 / 5')
                expect(levels).to_be_visible()
                page.locator('#learningToolsClose').click()
                page.wait_for_load_state('networkidle')
                # Kept once, however often it is pressed.
                whole(kept).click()
                expect(count).to_have_text('Read & Understand 1 / 5')
                page.locator('#learningToolsClose').click()
                with self.studio.db() as c:
                    self.assertEqual(c.execute("SELECT COUNT(*) FROM studio_items WHERE owner='file_student' AND kind='scrap'").fetchone()[0], 2)
                # A lesson that still opens on the cover offers the same way on, without idle level buttons.
                page.evaluate("openScrapLesson(scrapItems.find(r=>r.slide))")
                expect(count).to_have_text('Read & Understand 1 / 1')
                expect(levels).to_be_hidden()
                self.shot(page, f'whole-lesson-{width}')
                self.assertLessEqual(page.locator('#learningToolsDialog').evaluate('d=>d.scrollWidth-d.clientWidth'), 1)
                whole(lesson).click()
                expect(count).to_have_text('Read & Understand 1 / 5')
                page.locator('#learningToolsClose').click()
                # A hidden post is not offered. The kept picture can still be read.
                published('false')
                page.evaluate('loadVocabulary()')
                expect(whole(kept)).to_have_count(0)
                kept.get_by_role('button', name='공부하기').click()
                expect(count).to_have_text('Read & Understand 1 / 1')
                expect(levels).to_be_hidden()
                expect(whole(lesson)).to_have_count(0)
                self.assertEqual(self.errors, [])

    def test_the_last_picture_starts_the_lesson_of_its_post(self):
        from studio_attachment_files import init_attachment_files
        raw = self.pictures(1)[0]['buffer']
        word = dict(text='He followed the rule.', meaning='그는 규칙을 따랐어요.', words=[dict(expression='rule', meaning='규칙')])
        cut = lambda key, **note: dict(id=key * 16, name='cut.jpg', **note)
        posts = dict(rules=('Rules one', [cut('d0', text='Rules'), cut('d1', **word)], dict(series='Rules', episode=1)),
                     rules2=('Rules two', [cut('d2', text='Two'), cut('d3', **word)], dict(series='Rules', episode=2)),
                     plain=('No words', [cut('d4', text='One'), cut('d5', text='Two')], {}))

        def clean():
            with self.studio.db() as c:
                c.execute("DELETE FROM studio_items WHERE id IN ('rules','rules2','plain') OR owner='file_student' AND kind IN ('vocab','scrap')")
        self.addCleanup(clean)
        with self.studio.db() as c:
            init_attachment_files(c)
            c.executemany('INSERT OR REPLACE INTO attachment_files(id,name,data,created) VALUES(?,?,?,1)',
                          [(s['id'], s['name'], raw) for _, slides, _ in posts.values() for s in slides])
        clean()
        with self.studio.db() as c:
            for n, (ident, (title, slides, series)) in enumerate(posts.items()):
                c.execute("INSERT INTO studio_items(id,kind,owner,payload,created) VALUES(?,'daily_marketing','public_marketing',?,?)",
                          (ident, json.dumps(dict(source='직접 작성', category='Daily English', url='', title=title, content='본문', expression='', published=True,
                                                  rich=None, attachment=None, slides=slides, **series)), time.time() + 500 + n))
        for width, height, reader in ((320, 640, 'file_student'), (390, 844, 'file_student'), (844, 390, 'file_student'), (1280, 800, 'file_student'), (390, 844, None)):
            with self.subTest(width=width, reader=reader):
                page = self.open(width, **dict(student_id=reader)) if reader else self.open(width, '/?page=daily-beatitudes')
                page.set_viewport_size(dict(width=width, height=height))
                page.evaluate("view('dailyBeatitudes')")
                card = lambda title: page.locator('#dailyPosts .daily-post', has_text=title)
                first, lesson = card('Rules one'), page.locator('#learningToolsDialog .scrap-lesson-count')
                study = lambda place: place.locator('.post-slides-study')
                expect(first.locator('.post-slides-count')).to_have_text('1 / 2')
                expect(study(first)).to_have_count(1 if reader else 0)
                foot = first.locator('.post-slides-foot')
                before = foot.evaluate('e=>e.offsetHeight')
                for title in ('Rules one', 'Rules two', 'No words'):
                    card(title).locator('.post-slides-track').press('ArrowRight')
                    expect(card(title).locator('.post-slides-count')).to_have_text('2 / 2')
                # No words, no lesson; visitors read only. The next episode stays as it was.
                expect(study(card('No words'))).to_have_count(0)
                expect(first.locator('.post-slides-next', has_text='다음 화')).to_be_visible()
                if not reader:
                    expect(page.locator('.post-slides-study')).to_have_count(0)
                    continue
                expect(study(card('Rules two'))).to_be_hidden()
                # The row keeps its height and nothing in it overlaps.
                self.assertEqual(foot.evaluate('e=>e.offsetHeight'), before)
                spans = foot.evaluate("e=>[...e.children].filter(c=>c.offsetWidth).map(c=>c.getBoundingClientRect()).map(r=>[r.left,r.right]).sort((a,b)=>a[0]-b[0])")
                self.assertEqual(len(spans), 3)
                self.assertGreaterEqual(spans[0][0], 0)
                # The words keep their room inside each button.
                room = foot.evaluate('''e=>[...e.querySelectorAll('button')].filter(b=>b.offsetWidth).map(b=>{const r=document.createRange();r.selectNodeContents(b);
                    const t=r.getBoundingClientRect(),o=b.getBoundingClientRect();return Math.min(t.left-o.left,o.right-t.right)})''')
                self.assertGreaterEqual(min(room), 8, room)
                for (_, end), (start, _) in zip(spans, spans[1:]):
                    self.assertGreaterEqual(start, end, spans)
                self.fits(page)
                foot.scroll_into_view_if_needed()
                expect(study(first)).to_be_enabled()
                self.shot(page, f'study-post-{width}')
                self.learning_menu(first,'study').click()
                expect(lesson).to_contain_text('Read & Understand 1 / ')
                page.locator('#learningToolsClose').click()
                # The opened post has it too, and does not keep the post twice.
                page.evaluate("openDailyPostPopup(dailyRows.find(p=>p.id==='rules'))")
                popup = page.locator('#dailyPostPopup')
                expect(popup.locator('.post-slides-count')).to_have_text('2 / 2')
                self.fits(page)
                self.shot(page, f'study-popup-{width}')
                popup.locator('.post-slides-track').press('ArrowLeft')
                expect(popup.locator('.post-slides-count')).to_have_text('1 / 2')
                self.learning_menu(popup,'study').click()
                expect(lesson).to_contain_text('Read & Understand 1 / ')
                with self.studio.db() as c:
                    self.assertEqual(c.execute("SELECT COUNT(*) FROM studio_items WHERE owner='file_student' AND kind='scrap'").fetchone()[0], 1)
                page.locator('#learningToolsClose').click()
                expect(popup).to_be_visible()
                self.assertEqual(self.errors, [])

    def test_scrapped_cuts_open_as_practice_in_my_scraps(self):
        teacher = self.open(teacher=True)
        teacher.evaluate("view('dailyBeatitudes')")
        teacher.evaluate("$('#inlineDailyEditor').open=true")
        form = teacher.locator('#dailyAdminForm')
        form.locator('[name=title]').fill('Seven dollars')
        form.locator('.rich-editor').fill('A guard and his lunch.')
        form.locator('[name=published]').check()
        form.locator('[name=slides]').set_input_files(self.pictures(3))
        expect(form.locator('.post-photo')).to_have_count(3)
        form.locator('.post-cut-notes summary').click()
        form.locator('[name=slide_notes]').fill(
            "\nThis man is surrounded by cash. / He can’t afford a decent lunch. | 현금에 둘러싸인 남자. / 점심 한 끼 제대로 사 먹을 돈이 없어요."
            " | can't afford=~을 살 형편이 안 되다; decent=괜찮은, 제대로 된\nAnd no, he isn't a bank robber. | 아, 은행 강도는 아니에요. | bank robber=은행 강도; rob=털다")
        # Claude drafts only the picture that has no words yet; the written lines stay as they are.
        written = form.locator('[name=slide_notes]').input_value()
        draft = form.get_by_role('button', name='AI로 빈 컷 채우기')
        expect(draft).to_be_hidden()
        asked = []
        def answer(route):
            asked.append(route.request.post_data_json['slides'])
            route.fulfill(json=dict(notes=[dict(text='We need extra help.\nNow.', meaning='도움이 더 필요해요.', words=[dict(expression='extra', meaning='추가의')])]))
        teacher.route('**/api/admin/slide-notes', answer)
        teacher.evaluate("()=>{config.slideNotesAI=true;paintSlideNotesReady($('#dailyAdminForm'))}")
        draft.scroll_into_view_if_needed()
        self.shot(teacher, 'lesson-ai-before')
        draft.click()
        expect(form.locator('.post-cut-ready')).to_have_text('3컷 중 3컷 공부 가능 · AI가 쓴 내용을 확인해 주세요.')
        expect(draft).to_be_hidden()
        self.assertEqual([len(ids) for ids in asked], [1])
        self.assertEqual(form.locator('[name=slide_notes]').input_value(),
                         'We need extra help. / Now. | 도움이 더 필요해요. | extra=추가의' + written)
        self.shot(teacher, 'lesson-ai-after')
        form.locator('[name=slide_notes]').fill(written)
        expect(draft).to_be_visible()
        # The first picture has no words again, and the teacher can see that.
        expect(form.locator('.post-cut-ready')).to_have_text('3컷 중 2컷 공부 가능 · 설명 없는 컷 1번')
        form.locator('.post-cut-notes').scroll_into_view_if_needed()
        self.shot(teacher, 'lesson-teacher')
        form.locator('button[type=submit]').first.click()
        expect(teacher.locator('#dailyPosts .daily-post', has_text='Seven dollars')).to_be_visible()

        for width, height in ((360, 740), (844, 390), (1280, 800)):
            with self.studio.db() as c:
                c.execute("DELETE FROM studio_items WHERE owner='file_student' AND kind IN ('vocab','scrap')")
            page = self.open(width, student_id='file_student')
            page.set_viewport_size(dict(width=width, height=height))
            page.evaluate("view('dailyBeatitudes')")
            page.wait_for_load_state('networkidle')
            card = page.locator('#dailyPosts .daily-post', has_text='Seven dollars')
            card.locator('.post-slides-track').press('ArrowRight')
            expect(card.locator('.post-slides-count')).to_have_text('2 / 3')
            self.learning_menu(card,'scrap').click()
            expect(card.locator('.post-cut-scrap')).to_have_text('공부하기')
            # The notice that confirms a scrap opens its practice. Clear this one picture's notice,
            # so the next one can only be the whole post's, however long that takes to save.
            toast = page.locator('#studioToast')
            expect(toast).to_contain_text('이 그림 1장을 스크랩했어요')
            toast.evaluate("e=>{e.classList.remove('show');e.replaceChildren()}")
            card.get_by_role('button', name='게시글 더보기').click()
            page.locator('.post-slides-sheet').get_by_role('button', name='글 전체 스크랩').click()
            expect(toast).to_contain_text('스크랩에 추가되었습니다')
            page.wait_for_load_state('networkidle')
            self.shot(page, f'lesson-toast-{width}')
            toast.get_by_role('button', name='공부하기').click()
            expect(page.locator('#learningToolsDialog .scrap-lesson-count')).to_have_text('Read & Understand 1 / 5')
            page.locator('#learningToolsClose').click()
            page.evaluate("view('myLessons')")
            page.evaluate("activateMyLessonTab('vocab')")
            page.evaluate("selectNotebookPane('scrap')")
            # Opening the notebook reads it again and redraws the list. 'networkidle' is already reached on this page and
            # does not wait, so read it once more to the end: only the newest read draws.
            page.evaluate('loadVocabulary()')
            # The kept cut practises itself; the kept post practises every cut that has words.
            whole = page.get_by_role('button', name='Seven dollars 공부하기', exact=True)
            single = page.get_by_role('button', name='Seven dollars · 2 / 3 공부하기', exact=True)
            expect(single).to_be_visible()
            expect(whole).to_be_visible()
            page.wait_for_function("[...document.querySelectorAll('#scrapList .scrap-slide')].every(i=>i.naturalWidth)")
            entry = page.locator('#scrapList .scrap-card').filter(has=whole)
            state = entry.locator('.scrap-card-state')
            expect(state).to_have_text('단어 3개 · 공부 전')
            # Two kept pictures fit on one phone screen, and a row has no second player or open rights notice.
            # Measured in one step, because the list may redraw between two reads.
            # A locator finds the rows first and measures them afterwards, so the page does both itself.
            heights = page.wait_for_function('''()=>{
                const rows=[...document.querySelectorAll('#scrapList .scrap-card')].map(r=>r.getBoundingClientRect().height);
                return rows.length===2&&rows.every(Boolean)&&rows;
            }''').json_value()
            self.assertEqual(len(heights), 2)
            for height in heights:
                self.assertTrue(0 < height < 170, (width, heights))
            expect(page.locator('#scrapList .study-shadow-toggle')).to_have_count(0)
            expect(page.locator('#scrapList .studio-rights-notice:visible')).to_have_count(0)
            # The list may redraw here too, so the scroll must not fail on a row that was just replaced.
            entry.evaluate("e=>e.scrollIntoView({block:'center'})")
            self.fits(page)
            more = entry.locator('.vocab-management > summary')
            more.click()
            self.shot(page, f'lesson-menu-{width}')
            entry.get_by_role('button', name='메모 추가').click()
            entry.get_by_label('스크랩 메모').fill('Friday lunch')
            entry.get_by_role('button', name='저장', exact=True).click()
            expect(entry.locator('.scrap-memo-preview')).to_have_text('Friday lunch')
            page.wait_for_load_state('networkidle')
            more.click()
            entry.get_by_role('button', name='글 보기').click()
            expect(entry.locator('.scrap-card-detail')).to_contain_text('A guard and his lunch.')
            expect(entry.locator('.studio-rights-notice')).to_be_visible()
            self.fits(page)
            more.click()
            entry.get_by_role('button', name='글 접기').click()
            expect(entry.locator('.scrap-card-detail')).to_be_hidden()
            self.shot(page, f'lesson-list-{width}')
            whole.click()
            lesson = page.locator('#learningToolsDialog .scrap-lesson')
            count, picks = lesson.locator('.scrap-lesson-count'), lesson.locator('.scrap-lesson-pick')
            expect(count).to_have_text('Read & Understand 1 / 5')
            page.wait_for_function("document.querySelector('.scrap-lesson-picture img')?.naturalWidth>0")
            # A curly apostrophe in the picture still matches the straight one in the word list.
            self.assertEqual(picks.all_inner_texts(), ['can’t afford', 'decent'])
            korean = lesson.locator('.scrap-lesson-korean')
            expect(korean).to_be_hidden()
            self.shot(page, f'lesson-read-{width}')
            lesson.get_by_role('button', name='한국어 보기').click()
            expect(korean).to_be_visible()
            picks.nth(1).click()
            expect(lesson.locator('.scrap-lesson-word')).to_contain_text('괜찮은, 제대로 된')
            lesson.get_by_role('button', name='decent 단어 저장').click()
            expect(lesson.get_by_role('button', name='decent 저장됨')).to_be_disabled()
            box = page.locator('#learningToolsDialog').evaluate('d=>[d.scrollWidth-d.clientWidth,d.getBoundingClientRect().right-innerWidth]')
            self.assertLessEqual(max(box), 1, width)
            self.shot(page, f'lesson-word-{width}')
            # The shared shadowing player opens in place and leaves with its cut.
            expect(lesson.locator('.study-shadow-toggle')).to_have_count(0)
            lesson.locator('.scrap-lesson-nav .primary').click()
            expect(count).to_have_text('Listen & Shadow 1 / 5')
            lesson.locator('.study-shadow-toggle').click()
            expect(lesson.locator('.source-study-player')).not_to_be_empty()
            self.assertLessEqual(page.locator('#learningToolsDialog').evaluate('d=>d.scrollWidth-d.clientWidth'), 1, width)
            self.shot(page, f'lesson-shadow-{width}')
            def find_lesson_word():
                lesson.locator('.reader-dock-settings>summary').click()
                lesson.get_by_role('button', name='Reader', exact=True).click()
                lesson.locator('.reader-dock-settings>summary').press('Control+f')
                search = lesson.locator('.reader-search-tools')
                search.get_by_role('searchbox').fill('decent')
                expect(search.locator('output')).to_have_text('1 / 1')
                self.assertEqual(page.evaluate("String([...CSS.highlights.get('studio-reader-match')][0])"), 'decent')
                search.get_by_role('searchbox').press('Escape')

            find_lesson_word()
            forward = lesson.locator('.scrap-lesson-nav .primary')
            # The way on fills the lesson's column, unlike a form's button.
            self.assertLess(lesson.locator('.scrap-lesson-nav').evaluate(
                'n=>n.getBoundingClientRect().right-n.lastElementChild.getBoundingClientRect().right'), 2)
            # The same passage then asks for its words, with the lettered picture out of sight.
            expect(forward).to_have_text('다음 · Recall')
            forward.click()
            expect(count).to_have_text('Recall · 인출 1 / 5')
            expect(lesson).to_have_class('scrap-lesson is-quiz is-asking')
            field=lesson.get_by_label('빈칸에 들어갈 말')
            expect(lesson.locator('.scrap-lesson-picture')).to_be_hidden()
            expect(lesson.locator('.scrap-lesson-blank')).to_have_count(1)
            expect(lesson.locator('.scrap-lesson-korean')).to_be_hidden()
            lesson.get_by_role('button', name='힌트', exact=True).click()
            expect(lesson.locator('.scrap-lesson-korean')).to_have_text('~을 살 형편이 안 되다')
            field.fill('decent')
            field.press('Enter')
            expect(lesson.locator('.scrap-lesson-guided .scrap-lesson-status')).to_contain_text('다시 써 보세요.')
            self.shot(page, f'lesson-blanks-{width}')
            field.fill("can't afford")
            field.press('Enter')
            lesson.get_by_role('button', name='다음 표현').click()
            field.fill('decent')
            field.press('Enter')
            lesson.get_by_role('button', name='표현 연습 마치기').click()
            expect(lesson.locator('.scrap-lesson-guided .scrap-lesson-status')).to_contain_text('다 채웠어요!')
            expect(lesson).to_have_class('scrap-lesson is-quiz')
            expect(lesson.locator('.scrap-lesson-english')).to_contain_text('He can’t afford a decent lunch.')
            expect(lesson.locator('.study-shadow-toggle')).to_have_count(0)
            self.assertLessEqual(page.locator('#learningToolsDialog').evaluate('d=>d.scrollWidth-d.clientWidth'), 1, width)
            self.shot(page, f'lesson-filled-{width}')
            forward.click()
            expect(count).to_have_text('Read & Understand 2 / 5')
            expect(lesson.locator('.source-study-player')).to_have_count(0)
            # An unrelated dictionary entry must not be displayed or saved for this scene.
            self.assertEqual(picks.all_inner_texts(), ['bank robber'])
            expect(korean).to_be_hidden()
            # Closing keeps the place, on the server too.
            page.locator('#learningToolsClose').click()
            expect(state).to_have_text('단어 3개 · 2번째까지')
            page.wait_for_load_state('networkidle')
            whole.click()
            expect(count).to_have_text('Read & Understand 2 / 5')
            expect(lesson.locator('.scrap-lesson-resume')).to_be_visible()
            self.shot(page, f'lesson-resume-{width}')
            forward.click()
            expect(count).to_have_text('Listen & Shadow 2 / 5')
            forward.click()
            # "rob" is not in the passage; only the valid expression is tested.
            expect(lesson.locator('.scrap-lesson-blank')).to_have_count(1)
            lesson.get_by_role('button', name='이전', exact=True).click()
            expect(count).to_have_text('Listen & Shadow 2 / 5')
            forward.click()
            lesson.get_by_role('button', name='건너뛰기').click()
            expect(count).to_have_text('Apply · 활용하기')
            expect(lesson.get_by_label('나의 영어 표현')).to_be_visible()
            forward.click()
            for step, (word, sentence) in enumerate((("can't afford", 'He can’t afford a decent lunch.'), ('decent', 'He can’t afford a decent lunch.'),
                                                     ('bank robber', "And no, he isn't a bank robber.")), 3):
                expect(count).to_have_text(f'Review · 복습 {step} / 5')
                expect(forward).to_be_disabled()
                # The lettered picture would give the answer away.
                expect(lesson).to_have_class('scrap-lesson is-quiz is-asking')
                expect(lesson.locator('.scrap-lesson-picture')).to_be_hidden()
                field=lesson.get_by_label('빈칸에 들어갈 말')
                if step <= 5:
                    field.fill('wrong')
                    field.press('Enter')
                    expect(lesson.locator('.scrap-lesson-status')).to_contain_text('다시 써 보세요.')
                    expect(forward).to_be_disabled()
                    self.shot(page, f'lesson-quiz-{width}')
                field.fill(word)
                field.press('Enter')
                expect(lesson.locator('.scrap-lesson-english')).to_have_text(sentence)
                expect(lesson).to_have_class('scrap-lesson is-quiz')
                forward.click()
            expect(count).to_have_text('Review · 복습 완료')
            expect(lesson.get_by_role('heading', name='오늘의 학습 정리')).to_be_visible()
            expect(lesson.locator('.scrap-lesson-hint').first).to_contain_text('3개 표현')
            expect(lesson.locator('.scrap-lesson-word')).to_have_count(3)
            self.shot(page, f'lesson-missed-{width}')
            lesson.get_by_role('button', name='표현 모두 단어장에 저장').click()
            expect(lesson.get_by_role('button', name="can't afford 저장됨")).to_be_disabled()
            lesson.get_by_role('button', name='복습할 표현 다시 풀기').click()
            for step, word in enumerate(("can't afford", 'decent', 'bank robber'), 1):
                expect(count).to_have_text(f'다시 풀기 {step} / 3')
                field=lesson.get_by_label('빈칸에 들어갈 말')
                field.fill(word)
                field.press('Enter')
                forward.click()
            expect(lesson.get_by_role('heading', name='오늘의 학습 정리')).to_be_visible()
            expect(lesson.locator('.scrap-lesson-hint').first).to_contain_text('0개 표현')
            expect(lesson.locator('.scrap-lesson-word')).to_have_count(3)
            self.shot(page, f'lesson-done-{width}')
            page.locator('#learningToolsClose').click()
            expect(page.locator('#learningToolsDialog')).to_be_hidden()
            with self.studio.db() as c:
                rows = c.execute("SELECT payload FROM studio_items WHERE owner='file_student' AND kind='vocab'").fetchall()
            self.assertEqual(sorted(json.loads(r['payload'])['expression'] for r in rows), ['bank robber', "can't afford", 'decent'])
            expect(state).to_have_text('단어 3개 · 완료')
            page.wait_for_load_state('networkidle')
            self.shot(page, f'lesson-list-{width}')
            single.click()
            expect(count).to_have_text('Read & Understand 1 / 3')
            source = page.evaluate("document.querySelector('#scrapList .scrap-slide[src*=file]').getAttribute('src')")
            self.assertEqual(page.request.get(self.url + source[1:]).status, 200)
            self.assertEqual(page.request.get(self.url + source[1:-32] + 'f' * 32).status, 404)
            with self.studio.app.test_client() as stranger:
                self.assertIn(stranger.get(source).status_code, (401, 403, 404))
            self.assertEqual(self.errors, [])

    def test_scrapped_cuts_content_retrieval_hides_repeated_answers_and_supports_text_only(self):
        from studio_attachment_files import init_attachment_files
        ident='pedagogy-repeat'
        text_id='pedagogy-text'
        raw=self.pictures(1)[0]['buffer']
        slide=dict(id='ab'*16, name='cut.jpg', text='An ordinary city on an ordinary day.', meaning='평범한 도시의 평범한 하루.',
                   words=[dict(expression='ordinary', meaning='평범한')])
        def clean():
            with self.studio.db() as c:
                c.execute("DELETE FROM studio_items WHERE id IN (?,?) OR owner='file_student' AND kind IN ('vocab','scrap')",(ident,text_id))
        clean()
        self.addCleanup(clean)
        with self.studio.db() as c:
            init_attachment_files(c)
            c.execute('INSERT OR REPLACE INTO attachment_files(id,name,data,created) VALUES(?,?,?,1)', (slide['id'],slide['name'],raw))
            for key,title,content,slides in ((ident,'Ordinary day','A story.',[slide]),(text_id,'A quiet morning','A quiet morning began with tea. I read a book.',[])):
                self.studio.studio_save(c,'daily_marketing','public_marketing',dict(source='직접 작성',category='Daily English',url='',title=title,content=content,expression='',published=True,rich=None,attachment=None,slides=slides),key)
            # Seed a validated, synthetic Claude bank; the real authenticated read endpoint
            # serves it without a provider call in the browser tests.
            from studio_content_questions import schema as question_schema, source_key, clean_bank
            question_schema(c)
            source='A quiet morning began with tea. I read a book.'
            bank={level:dict(question='What did the narrator read?',answer='The narrator read a book.',
                evidence='I read a book.',discussion='How do you like to start a quiet morning?',
                blank='book',hint='책',speaking='Describe a quiet morning in your own words.',
                translation='조용한 아침은 차로 시작했다. 나는 책을 읽었다.', personal_prompt='마지막으로 책을 읽은 때는 언제인가요?',
                personal_question='When did you last read a book?', alternate_prompts=['어떤 종류의 책을 읽나요?','책은 보통 어디서 읽나요?'],alternate_questions=['What kind of books do you read?','Where do you usually read?'], writing_hints=['read a book'] if level=='normal' else ['book'],
                distractors=['The narrator read a letter.','The narrator read a newspaper.'] if level=='easy' else [],
                blank_distractors=['letter','newspaper'] if level=='easy' else []) for level in ('easy','normal','hard')}
            c.execute("""INSERT OR REPLACE INTO studio_content_questions
                (post_id,cut_id,source_key,data,state,revision) VALUES(?,?,?,?,'ready',1)""",
                (text_id,'text:0',source_key(source),json.dumps(clean_bank(bank,source))))
        teacher=self.open(1280,teacher=True)
        teacher.evaluate("id=>openContentQuestionEditor({id,published:true})",text_id)
        editor=teacher.locator('#contentQuestionDialog')
        expect(editor).to_be_visible()
        # The real editor stays protected when the provider is disabled; test the
        # bulk request contract with a synthetic response, never a paid call.
        bulk=editor.get_by_role('button',name='게시물 전체 학습 문제 재생성')
        expect(bulk).to_be_visible()
        calls=[]
        def mock_bulk_questions(route):
            if route.request.method=='POST':
                calls.append(route.request.post_data_json)
            route.fulfill(json=dict(enabled=True,items=[dict(id='text:0',source=source,
                revision=1,state='pending' if calls else 'ready',levels=bank)]))
        teacher.route('**/api/admin/content-questions*',mock_bulk_questions)
        editor.get_by_role('button',name='새로고침').click()
        expect(bulk).to_be_enabled()
        for width,height in ((320,700),(844,390),(1280,800)):
            teacher.set_viewport_size(dict(width=width,height=height))
            self.assertLessEqual(editor.evaluate('d=>d.scrollWidth-d.clientWidth'),1)
            self.shot(teacher,f'content-question-editor-{width}')
        bulk.click()
        expect(editor.get_by_text('재생성 요청 완료.',exact=False)).to_be_visible()
        self.assertEqual(calls,[dict(post_id=text_id,action='regenerate_post',
            passages=[dict(id='text:0',source=source,revision=1)])])
        teacher.unroute('**/api/admin/content-questions*',mock_bulk_questions)
        editor.get_by_role('button',name='새로고침').click()
        editor.get_by_label('난이도').select_option('normal')
        question=editor.get_by_label('독해 질문')
        expect(question).to_have_value('What did the narrator read?')
        question.fill('What did the narrator read that morning?')
        editor.get_by_role('button',name='저장',exact=True).click()
        expect(editor.get_by_text('저장했어요.')).to_be_visible()
        editor.get_by_role('button',name='닫기',exact=True).click()
        for width,height in ((320,700),(844,390),(1280,800)):
            with self.subTest(width=width):
                page=self.open(width,student_id='file_student')
                page.set_viewport_size(dict(width=width,height=height))
                page.evaluate("view('dailyBeatitudes')")
                page.evaluate("id=>studyWholePost(id,document.createElement('button'))",ident)
                lesson=page.locator('#learningToolsDialog .scrap-lesson')
                expect(lesson.locator('.scrap-lesson-picture')).to_be_visible()
                lesson.get_by_role('button',name='빠른 복습 · 최대 5개').click()
                expect(lesson.locator('.scrap-lesson-picture')).to_be_hidden()
                expect(lesson.locator('.scrap-lesson-english')).not_to_contain_text('ordinary')
                expect(lesson.locator('.scrap-lesson-blank')).to_have_count(2)
                expect(lesson.locator('.scrap-lesson-korean')).to_be_hidden()
                field=lesson.get_by_label('빈칸에 들어갈 말')
                expect(field).to_have_attribute('placeholder','영어 표현 입력')
                lesson.get_by_role('button',name='힌트',exact=True).click()
                expect(lesson.locator('.scrap-lesson-korean')).to_have_text('평범한')
                self.assertLessEqual(page.locator('#learningToolsDialog').evaluate('d=>d.scrollWidth-d.clientWidth'),1)
                self.shot(page,f'content-repeated-{width}')
                field.fill('ordinary')
                field.press('Enter')
                expect(lesson.locator('.scrap-lesson-english')).to_have_text('An ordinary city on an ordinary day.')
                lesson.locator('.scrap-lesson-nav .primary').click()
                expect(lesson.get_by_role('heading',name='오늘의 학습 정리')).to_be_visible()
                lesson.get_by_role('button',name='전체 공부 계속').click()
                expect(lesson.locator('.scrap-lesson-count')).to_have_text('Read & Understand 1 / 2')
                page.locator('#learningToolsClose').click()
                with self.studio.db() as c:
                    record=next(r for r in self.studio.studio_read(c,'scrap','file_student') if r.get('post_id')=='daily:'+ident)
                    self.assertFalse(record.get('lesson',{}).get('done',False))
                page.evaluate("openDailyPostPopup(dailyRows.find(p=>p.id==='pedagogy-text'))")
                popup=page.locator('#dailyPostPopup')
                popup.get_by_role('button',name='A quiet morning 글 전체 공부하기').click()
                expect(lesson.locator('.scrap-lesson-picture')).to_be_hidden()
                expect(lesson.locator('.scrap-lesson-english')).to_contain_text('I read a book.')
                forward=lesson.locator('.scrap-lesson-nav .primary')
                forward.click();forward.click()
                expect(lesson.get_by_label('원문 영작')).to_be_visible()
                expect(lesson.locator('.scrap-lesson-english')).to_be_hidden()
                lesson.get_by_label('원문 영작').fill('I read a book in the morning.')
                lesson.get_by_role('button',name='힌트',exact=True).click()
                expect(lesson.get_by_label('원문 영작')).to_have_value('I read a book in the morning.')
                lesson.get_by_role('button',name='다음 · 질문 만들기').click()
                lesson.get_by_label('나에 관한 영어 질문').fill('When did you last read a book?')
                lesson.get_by_role('button',name='다음 · 나의 답변').click()
                lesson.get_by_label('나의 경험 영어 답변').fill('I read a book yesterday.')
                lesson.get_by_role('button',name='내 질문과 답변 말하기').click()
                personal_speech=lesson.locator('.content-personal-speaking')
                expect(personal_speech.get_by_text('When did you last read a book?',exact=True)).to_be_visible()
                expect(personal_speech.get_by_text('I read a book yesterday.',exact=True)).to_be_visible()
                expect(personal_speech.locator('.source-study-tools')).to_be_visible()
                lesson.get_by_role('button',name='말하기 연습 닫기').click()
                lesson.get_by_role('button',name='다른 질문 만들어 보기').click()
                expect(lesson.get_by_text('어떤 종류의 책을 읽나요?',exact=True)).to_be_visible()
                lesson.get_by_label('나에 관한 영어 질문').fill('What kind of books do you read?')
                lesson.get_by_role('button',name='다른 질문 만들어 보기').click()
                expect(lesson.get_by_text('책은 보통 어디서 읽나요?',exact=True)).to_be_visible()
                lesson.get_by_role('button',name='다른 질문 만들어 보기').click()
                expect(lesson.get_by_label('나에 관한 영어 질문')).to_have_value('When did you last read a book?')
                lesson.get_by_role('button',name='다음 · 나의 답변').click()
                expect(lesson.get_by_label('나의 경험 영어 답변')).to_have_value('I read a book yesterday.')
                expect(lesson.get_by_role('button',name='내 질문 단어장 추가')).to_be_visible()
                expect(lesson.get_by_role('button',name='내 질문 스크랩')).to_be_visible()
                save_question=lesson.get_by_role('button',name='내 질문 단어장 추가')
                save_question.click()
                expect(lesson.locator('.content-question-save').first.get_by_role('button',name='저장됨')).to_be_visible()
                save_scrap=lesson.get_by_role('button',name='내 질문 스크랩')
                save_scrap.click()
                expect(lesson.locator('.content-question-save').first.get_by_role('button',name='저장됨')).to_have_count(2)
                checkpoint=lesson.locator('.scrap-lesson-checkpoint')
                expect(checkpoint.get_by_role('heading',name='Comprehension')).to_be_visible()
                expect(checkpoint.get_by_text('What did the narrator read that morning?',exact=True)).to_be_visible()
                expect(checkpoint.get_by_role('heading',name='Discussion')).to_be_visible()
                answer=checkpoint.get_by_label('내용 이해 영어 답변')
                check=checkpoint.get_by_role('button',name='답변 확인')
                expect(check).to_be_disabled()
                answer.fill('I read a book in the morning.')
                check.click()
                expect(checkpoint.get_by_text('원문 근거:',exact=False)).to_be_visible()
                checkpoint.get_by_label('Discussion 영어 답변').fill('I like quiet mornings because I can read.')
                self.assertLessEqual(page.locator('#learningToolsDialog').evaluate('d=>d.scrollWidth-d.clientWidth'),1)
                # Provider-free browser contract: the consent and UI are real; the response is synthetic.
                calls=[]
                def mock_content_feedback(route):
                    calls.append(route.request.post_data_json)
                    route.fulfill(json=dict(corrected='I read a book in the morning.',
                        feedback='문법을 확인했어요.',content_feedback='원문에 맞는 답변이에요.'))
                page.route('**/api/learning/content-writing',mock_content_feedback)
                correct=checkpoint.locator('.scrap-lesson-reflect').first.get_by_role('button',name='AI 교정')
                correct.click()
                consent=page.get_by_role('dialog',name='OpenAI · 콘텐츠 답변 교정')
                expect(consent).to_be_visible()
                consent.get_by_role('button',name='취소').click()
                self.assertEqual(calls,[])
                correct.click()
                consent.get_by_role('button',name='동의하고 교정하기').click()
                expect(checkpoint.get_by_text('원문에 맞는 답변이에요.')).to_be_visible()
                expect(answer).to_have_value('I read a book in the morning.')
                self.assertEqual(len(calls),1)
                self.assertEqual(calls[0]['kind'],'comprehension')
                self.assertTrue(calls[0]['consent'])
                page.unroute('**/api/learning/content-writing',mock_content_feedback)
                self.shot(page,f'content-questions-{width}')
                back=lesson.locator('.scrap-lesson-nav .secondary').first
                back.click();back.click()
                lesson.get_by_role('button',name='어려움',exact=True).click()
                forward=lesson.locator('.scrap-lesson-nav .primary')
                forward.click()
                expect(lesson.locator('.scrap-lesson-count')).to_contain_text('Listen & Shadow')
                forward.click()
                expect(lesson.locator('.scrap-lesson-english')).to_be_hidden()
                lesson.get_by_label('원문 영작').fill('I enjoyed a quiet start to my day.')
                lesson.get_by_role('button',name='원문과 비교').click()
                expect(lesson.locator('.scrap-lesson-english')).to_be_visible()
                expect(lesson.get_by_label('원문 영작')).to_have_value('I enjoyed a quiet start to my day.')
                self.shot(page,f'content-text-{width}')
                self.assertLessEqual(page.locator('#learningToolsDialog').evaluate('d=>d.scrollWidth-d.clientWidth'),1)
                self.assertEqual(self.errors,[])
                page.locator('#learningToolsClose').click()
                page.evaluate("dailyPostPopup.close()")

    def test_practice_has_three_levels_that_the_teacher_can_change(self):
        teacher = self.open(teacher=True)
        teacher.evaluate("view('dailyBeatitudes')")
        teacher.evaluate("$('#inlineDailyEditor').open=true")
        form = teacher.locator('#dailyAdminForm')
        form.locator('[name=title]').fill('Three levels')
        form.locator('.rich-editor').fill('Practice me.')
        form.locator('[name=published]').check()
        form.locator('[name=slides]').set_input_files(self.pictures(2))
        expect(form.locator('.post-photo')).to_have_count(2)
        form.locator('.post-cut-notes summary').click()
        form.locator('[name=slide_notes]').fill("He can’t afford a decent lunch. | 점심 사 먹을 돈이 없어요. | can't afford=~을 살 형편이 안 되다; decent=괜찮은"
                                                "\nHe isn't a bank robber. | 은행 강도는 아니에요. | bank robber=은행 강도")
        open_quiz = form.get_by_role('button', name='공부하기 문제 미리보기')
        open_quiz.click()
        dialog = teacher.locator('#quizEditorDialog')
        levels, numbers = dialog.locator('.quiz-editor-levels button'), dialog.locator('.quiz-editor-numbers button')
        expect(levels).to_have_text(['쉬움 3', '보통 3', '어려움 3'])
        options = dialog.locator('.scrap-lesson-options button')
        for index in range(3):
            levels.nth(index).click()
            if index==0:
                expect(dialog.locator('.scrap-lesson-options>button').first).to_be_visible()
                expect(dialog.locator('.scrap-lesson-korean')).to_be_visible()
            else:
                expect(dialog.locator('.scrap-lesson-write input')).to_be_visible()
                expect(dialog.locator('.scrap-lesson-korean')).to_be_hidden()
        # Looking changes nothing: the questions stay automatic.
        dialog.get_by_role('button', name='완료').click()
        expect(dialog).to_be_hidden()
        self.assertEqual(form.locator('[name=quiz]').input_value(), '')
        open_quiz.click()
        levels.nth(1).click()
        # Every change shows at once as a member will see it, and a broken question cannot be kept.
        dialog.get_by_label('문장', exact=True).fill('A decent job is hard to find.')
        expect(dialog.locator('.message')).to_contain_text('정답이 그대로')
        dialog.get_by_role('button', name='완료').click()
        expect(dialog).to_be_visible()
        dialog.get_by_label('정답', exact=True).fill('hard to find')
        dialog.get_by_label('뜻', exact=True).fill('찾기 어려운')
        dialog.get_by_label('푸는 방법').select_option('choice')
        dialog.get_by_label('틀린 보기 1').fill('easy to lose')
        dialog.get_by_label('틀린 보기 2').fill('')
        expect(dialog.locator('.message')).to_have_text('')
        expect(dialog.locator('.scrap-lesson-english')).to_have_text('A decent job is 빈칸.')
        expect(options).to_have_count(2)
        self.shot(teacher, 'quiz-editor-1280')
        teacher.set_viewport_size(dict(width=390, height=844))
        self.assertLessEqual(dialog.evaluate('d=>d.scrollWidth-d.clientWidth'), 1)
        self.shot(teacher, 'quiz-editor-390')
        teacher.set_viewport_size(dict(width=1280, height=900))
        numbers.nth(2).click()
        dialog.get_by_role('button', name='이 문제 삭제').click()
        expect(levels).to_have_text(['쉬움 3', '보통 2', '어려움 3'])
        dialog.get_by_role('button', name='완료').click()
        expect(dialog).to_be_hidden()
        self.assertTrue(teacher.evaluate("postEditorDirty('inlineDailyEditor')"))
        form.locator('button[type=submit]').first.click()
        card = teacher.locator('#dailyPosts .daily-post', has_text='Three levels')
        expect(card).to_be_visible()
        self.edit(card)
        self.assertFalse(teacher.evaluate("postEditorDirty('inlineDailyEditor')"))
        open_quiz.click()
        expect(levels).to_have_text(['쉬움 3', '보통 2', '어려움 3'])
        expect(dialog.get_by_label('정답', exact=True)).to_have_value('hard to find')
        dialog.get_by_role('button', name='완료').click()
        for width, height in ((390, 844), (1280, 800)):
            with self.studio.db() as c:
                c.execute("DELETE FROM studio_items WHERE owner='file_student' AND kind IN ('vocab','scrap')")
            page = self.open(width, student_id='file_student')
            page.set_viewport_size(dict(width=width, height=height))
            page.evaluate("view('dailyBeatitudes')")
            page.wait_for_load_state('networkidle')
            # A reader of the post never receives the answers the teacher wrote.
            self.assertFalse(page.evaluate("'quiz' in dailyRows.find(p=>p.title==='Three levels')"))
            post = page.locator('#dailyPosts .daily-post', has_text='Three levels')
            self.learning_menu(post,'scrap').click()
            page.locator('#studioToast').get_by_role('button', name='공부하기').click()
            lesson = page.locator('#learningToolsDialog .scrap-lesson')
            count, choose = lesson.locator('.scrap-lesson-count'), lesson.locator('.scrap-lesson-levels button')
            forward, answers = lesson.locator('.scrap-lesson-nav .primary'), lesson.locator('.scrap-lesson-options button')
            expect(lesson.locator('.scrap-lesson-levels [aria-pressed=true]')).to_have_text('보통문맥 · 입력')
            expect(count).to_have_text('Read & Understand 1 / 3')
            self.assertTrue(choose.nth(0).evaluate('b=>{const r=document.createRange();r.selectNodeContents(b.firstChild);return b.querySelector("small").getBoundingClientRect().top>=r.getBoundingClientRect().bottom-4}'))
            back=lesson.get_by_role('button',name='이전',exact=True)
            field=lesson.get_by_label('빈칸에 들어갈 말')
            # Difficulty changes the actual recall activity, not merely the label.
            choose.nth(0).click()
            forward.click()
            expect(count).to_have_text('Listen & Shadow 1 / 3')
            forward.click()
            expect(count).to_have_text('Recall · 인출 1 / 3')
            expect(lesson.locator('.scrap-lesson-options>button').first).to_be_visible()
            expect(lesson.locator('.scrap-lesson-korean')).to_be_visible()
            expect(field).to_have_count(0)
            expect(lesson.locator('.scrap-lesson-picture')).to_be_hidden()
            self.shot(page, f'quiz-easy-{width}')
            back.click()
            back.click()
            choose.nth(2).click()
            forward.click()
            forward.click()
            expect(lesson.get_by_label('기억한 영어 문장')).to_be_visible()
            expect(lesson.locator('.scrap-lesson-english')).to_have_count(0)
            expect(lesson.locator('.scrap-lesson-picture')).to_be_hidden()
            lesson.get_by_label('기억한 영어 문장').fill('He cannot buy lunch.')
            self.shot(page, f'blanks-hard-{width}')
            back.click()
            back.click()
            choose.nth(1).click()
            forward.click()
            forward.click()
            expect(field).to_be_visible()
            expect(lesson.locator('.scrap-lesson-korean')).to_be_hidden()
            field.fill('wrong')
            field.press('Enter')
            expect(lesson.locator('.scrap-lesson-status')).to_contain_text('다시 써 보세요.')
            for _ in range(2):
                lesson.get_by_role('button', name='정답 보기').click()
                lesson.locator('.scrap-lesson-guided>button').click()
            expect(lesson.locator('.scrap-lesson-status')).to_contain_text('다 채웠어요!')
            forward.click()
            expect(count).to_have_text('Apply · 활용하기')
            lesson.get_by_label('나의 영어 표현').fill('I cannot afford a new car.')
            forward.click()
            expect(count).to_have_text('Review · 복습 2 / 3')
            expect(answers).to_have_count(2)
            answers.filter(has_text='hard to find').click()
            expect(lesson.locator('.scrap-lesson-status')).to_have_text('맞았어요!')
            forward.click()
            expect(count).to_have_text('Review · 복습 3 / 3')
            self.assertLessEqual(page.locator('#learningToolsDialog').evaluate('d=>d.scrollWidth-d.clientWidth'), 1)
            # Closing reloads the notebook only after every queued save, so that reload marks the place as kept.
            # An idle page would not: 'networkidle' has already happened on this page and returns at once.
            with page.expect_response(lambda r: r.ok and '/api/studio/workspace' in r.url):
                page.locator('#learningToolsClose').click()
            page.evaluate("loadVocabulary().then(()=>openScrapLesson(scrapItems[0]))")
            expect(count).to_have_text('Review · 복습 3 / 3')
            self.assertEqual(self.errors, [])

    def test_a_pdf_post_shows_its_first_page_and_is_studied(self):
        cuts = [dict(id='1' * 32, page=2, text='He fell down on the floor at once.', meaning='그는 바로 바닥에 쓰러졌어요.',
                     words=[dict(expression='fell down', meaning='쓰러졌다'), dict(expression='at once', meaning='바로')]),
                dict(id='2' * 32, page=3, text="The Duke's only son has disappeared.", meaning='공작의 외아들이 사라졌어요.',
                     words=[dict(expression='disappeared', meaning='사라졌다')])]
        raw, post = text_pdf(*STORY), 'pdf' + '0' * 20
        payload = dict(source='직접 작성', category='Daily English', url='', title="Sherlock Holmes and the Duke's Son", content='함께 읽어 보세요.',
                       expression='', published=True, rich=None, slides=[], attachment=dict(name='Story.pdf', data=base64.b64encode(raw).decode()))
        from studio_pdf_study import pdf_key
        payload['pdf_study'] = dict(file=pdf_key(payload), cuts=cuts)
        with self.studio.db() as c:
            c.execute("INSERT INTO studio_items(id,kind,owner,payload,created) VALUES(?,'daily_marketing','public_marketing',?,?)",
                      (post, json.dumps(payload), time.time() + 60))
        self.addCleanup(self.forget_pdf_post, post)
        loaded = 'i=>i.complete&&i.naturalWidth>0'
        for width in (320, 390, 1280):
            with self.subTest(width=width):
                with self.studio.db() as c:
                    c.execute("DELETE FROM studio_items WHERE owner='file_student' AND kind IN ('vocab','scrap')")
                home = self.browser.new_page(viewport=dict(width=width, height=900))
                self.addCleanup(home.close)
                home.goto(self.url)
                picture = home.locator(f'#homePosts a[href$="{post}"] img')
                picture.scroll_into_view_if_needed()
                home.wait_for_function("i=>i.complete&&i.naturalWidth>0", arg=picture.element_handle())
                face = picture.evaluate("i=>{const a=i.getBoundingClientRect(),b=i.closest('.home-post-face').getBoundingClientRect();return [a.width-b.width,a.height-b.height]}")
                self.assertLessEqual(max(map(abs, face)), 2)
                self.shot(home, f'pdf-home-{width}')
                page = self.open(width, student_id='file_student')
                page.evaluate("view('dailyBeatitudes')")
                card = page.locator(f'#dailyPosts .daily-post[data-post-id="{post}"]')
                expect(card.locator('.daily-popup-button')).to_have_count(0)
                cover = card.locator('.post-pdf-cover')
                cover.scroll_into_view_if_needed()
                page.wait_for_function(loaded, arg=cover.element_handle())
                geometry = cover.evaluate('i=>[i.getBoundingClientRect().width,i.parentElement.clientWidth,i.getBoundingClientRect().height]')
                self.assertGreaterEqual(geometry[0], min(420, geometry[1]) - 2)
                self.assertGreater(geometry[2], 135)
                frame = card.locator('.post-pdf-media').bounding_box()
                intro = card.locator('.post-content-layout').bounding_box()
                self.assertAlmostEqual(frame['width'] / frame['height'], .8, places=2)
                self.assertLess(frame['x'], intro['x']) if width >= 901 else self.assertLess(frame['y'], intro['y'])
                self.fits(page)
                self.shot(page, f'pdf-board-{width}')
                card.locator('.daily-title-toggle').click()
                opened = page.locator('#dailyPostPopupBody .daily-post')
                words = opened.locator('.post-pdf-words')
                pdf_cover = opened.locator('.daily-popup-media-pane .post-pdf-cover')
                expect(pdf_cover).to_be_visible()
                media, body = (opened.locator(s).bounding_box() for s in ('.daily-popup-media-pane', '.daily-popup-text-pane'))
                if width < 1024:
                    self.assertLess(media['y'], body['y'])
                else:
                    self.assertLess(media['x'], body['x'])
                self.assertLess(opened.locator('.daily-actions').bounding_box()['y'], words.bounding_box()['y'])
                expect(opened.locator('.pdf-study-action')).to_be_visible()
                self.assertLess(opened.locator('.pdf-study-action').bounding_box()['y'], words.bounding_box()['y'])
                expect(words.locator('.post-word strong')).to_have_text(['fell down', 'at once'])
                words.get_by_role('combobox', name='학습 페이지').select_option('3')
                expect(words.locator('.post-word strong')).to_have_text(['disappeared'])
                words.get_by_role('combobox', name='학습 페이지').select_option('2')
                expect(words.locator('.post-word strong')).to_have_text(['fell down', 'at once'])
                self.assertLessEqual(page.locator('#dailyPostPopup').evaluate('d=>d.scrollWidth-d.clientWidth'), 1)
                words.scroll_into_view_if_needed()
                self.shot(page, f'pdf-open-{width}')
                words.get_by_role('button', name='fell down 단어장에 추가', exact=True).click()
                expect(words.get_by_role('button', name='fell down 단어장에 추가됨')).to_be_disabled()
                self.one_row(opened.locator('.daily-actions>button:visible'), ['모든단어', 'Shadowing', 'PDF', '공유'])
                mark, date = (page.locator('#dailyPostPopup .daily-popup-header').locator(s).bounding_box() for s in ('.notebook-bookmark', '.daily-meta>.tiny:last-of-type'))
                self.assertLess(mark['y'], date['y'] + date['height'])
                opened.get_by_role('button', name='모든단어 단어장에 추가').click()
                words.get_by_role('combobox', name='학습 페이지').select_option('3')
                expect(words.get_by_role('button', name='disappeared 단어장에 추가됨')).to_be_disabled()
                # The button does not vanish: it now leads to the words it kept, and so does the notice.
                self.one_row(opened.locator('.daily-actions>button:visible'), ['단어장', 'Shadowing', 'PDF', '공유'])
                expect(page.locator('#studioToast.show')).to_contain_text('단어장에 추가되었습니다')
                opened.locator('.study-shadow-toggle').click()
                expect(opened.locator('.source-study-player .learning-practice')).to_be_visible()
                opened.locator('.study-shadow-toggle').click()
                # Focused practice starts at the chosen source page and does not mark the whole book completed.
                words.get_by_role('button', name='이 페이지 공부하기').click()
                focused = page.locator('#learningToolsDialog .scrap-lesson')
                expect(focused.locator('.scrap-lesson-picture img')).to_have_attribute('src', re.compile(r'page=3'))
                page.locator('#learningToolsClose').click()
                if not page.locator('#dailyPostPopup').is_visible():
                    card.locator('.daily-title-toggle').click()
                with self.studio.db() as c:
                    kept = [json.loads(row[0]) for row in c.execute("SELECT payload FROM studio_items WHERE owner='file_student' AND kind='vocab'")]
                self.assertEqual({(w['expression'], w['source_sentence']) for w in kept},
                                 {(w['expression'], cut['text']) for cut in cuts for w in cut['words']})
                # Keeping the post leads straight to its practice, with the page beside each passage.
                opened.locator('.pdf-study-action').click()
                lesson = page.locator('#learningToolsDialog .scrap-lesson')
                expect(lesson.locator('.scrap-lesson-count')).to_have_text('Read & Understand 1 / 5')
                scan = lesson.locator('.scrap-lesson-picture img')
                self.assertIn('page=2', scan.get_attribute('src'))
                page.wait_for_function(loaded, arg=scan.element_handle())
                self.assertLessEqual(page.locator('#learningToolsDialog').evaluate('d=>d.scrollWidth-d.clientWidth'), 1)
                self.shot(page, f'pdf-lesson-{width}')
                # The margins are gone and the page is as wide as its column.
                self.assertIn('trim=1', scan.get_attribute('src'))
                self.assertLess(scan.evaluate('i=>i.naturalHeight/i.naturalWidth'), 1)
                self.assertGreaterEqual(scan.evaluate("i=>i.offsetWidth/i.parentElement.clientWidth"), .98)
                forward, skip = lesson.locator('.scrap-lesson-nav .primary'), lesson.get_by_role('button', name='건너뛰기')
                lesson.get_by_role('button', name='쉬움', exact=True).click()
                forward.click()
                forward.click()
                self.shot(page, f'pdf-blanks-{width}')
                expect(lesson.locator('.scrap-lesson-options>button').first).to_be_visible()
                skip.click()
                forward.click()
                forward.click()
                skip.click()
                expect(lesson.get_by_label('나의 영어 표현')).to_be_visible()
                forward.click()
                expect(lesson.locator('.scrap-lesson-options>button').first).to_be_visible()
                expect(lesson.locator('.scrap-lesson-english')).to_contain_text('빈칸')
                self.shot(page, f'pdf-quiz-{width}')
                page.locator('#learningToolsClose').click()
                page.evaluate("dailyPostPopup.open&&dailyPostPopup.close()")
                # Once kept, the thanks button joins the same row; the list has one row too.
                self.one_row(card.locator('.daily-actions>button:visible'), [re.compile('.*'), '공유', '♡'])
                card.locator('.daily-title-toggle').click()
                self.one_row(opened.locator('.daily-actions>button:visible'), ['단어장', 'Shadowing', 'PDF', '공유', '♡'])
                # The comments are named once, however often the post is opened.
                expect(page.locator('#dailyPostPopup .daily-popup-comments-title')).to_have_count(1)
                self.shot(page, f'pdf-kept-{width}')
                page.evaluate("dailyPostPopup.close()")
                page.evaluate("view('myLessons')")
                page.evaluate("activateMyLessonTab('vocab')")
                page.evaluate("selectNotebookPane('scrap')")
                kept = page.locator('#scrapList .scrap-card')
                expect(kept.locator('.scrap-card-state')).to_contain_text('단어 3개')
                page.wait_for_function(loaded, arg=kept.locator('.scrap-slide').element_handle())
                page.evaluate("view('dailyBeatitudes')")
                card.locator('.post-pdf-cover').click()
                expect(page.locator('#teacherReaderPage')).to_be_visible()
                expect(page.locator('#readerTitle')).to_contain_text('Story', timeout=30000)
                self.shot(page, f'pdf-reader-{width}')
                self.assertEqual(self.errors, [])
        # Guests can discover PDF practice; saving vocabulary still requires a member.
        guest = self.open(390, path='?page=daily-beatitudes&post=' + post)
        words = guest.locator('#dailyPostPopupBody .post-pdf-words')
        expect(words.locator('.post-word')).to_have_count(2)
        expect(words.locator('.post-word button:visible')).to_have_count(0)
        words.get_by_role('combobox', name='학습 페이지').select_option('3')
        expect(words.locator('.post-word')).to_have_count(1)
        guest_popup = guest.locator('#dailyPostPopupBody')
        expect(guest_popup.get_by_role('button', name='Shadowing', exact=True)).to_be_visible()
        expect(guest_popup.get_by_role('button', name='공부하기', exact=True)).to_be_visible()
        guest_popup.get_by_role('button', name='공부하기', exact=True).click()
        expect(guest.locator('#dailyPostPopup')).not_to_be_visible()
        expect(guest.locator('#authPage')).to_be_visible()
        # The teacher corrects a passage and its questions in the same editor as a picture post.
        teacher = self.open(teacher=True)
        teacher.evaluate("view('dailyBeatitudes')")
        teacher.locator(f'#dailyPosts .daily-post[data-post-id="{post}"]').get_by_role('button', name='Edit', exact=True).click()
        form = teacher.locator('#dailyAdminForm')
        expect(form.locator('.post-cut-ready')).to_have_text('PDF 공부 카드 2개')
        form.get_by_role('button', name='공부하기 문제 미리보기').click()
        dialog = teacher.locator('#quizEditorDialog')
        expect(dialog.locator('.quiz-editor-levels button')).to_have_text(['쉬움 3', '보통 3', '어려움 3'])
        dialog.get_by_label('푸는 방법').select_option('choice')
        dialog.get_by_label('틀린 보기 1').fill('stood up')
        dialog.get_by_role('button', name='완료').click()
        form.locator('button[type=submit]').first.click()
        expect(teacher.locator('#dailyAdminForm [name=id]')).to_have_value('')
        with self.studio.db() as c:
            saved = json.loads(c.execute('SELECT payload FROM studio_items WHERE id=?', (post,)).fetchone()[0])
        self.assertEqual((saved['pdf_study']['cuts'], saved['quiz']['normal'][0]['slide']), (cuts, '1' * 32))
        self.assertIn('stood up', saved['quiz']['normal'][0]['wrong'])
        self.assertEqual(self.errors, [])

    def test_the_teacher_builds_a_lesson_from_the_pages_of_a_pdf(self):
        teacher = self.open(teacher=True)
        teacher.evaluate("view('dailyBeatitudes')")
        teacher.evaluate("$('#inlineDailyEditor').open=true")
        form, start = teacher.locator('#dailyAdminForm'), teacher.locator('#dailyLessonOpen')
        form.locator('[name=title]').fill('My own lesson')
        form.locator('.rich-editor').fill('Read with me.')
        form.locator('[name=published]').check()
        expect(start).to_be_hidden()
        form.locator('[name=attachment]').set_input_files(dict(name='Story.pdf', mimeType='application/pdf', buffer=text_pdf(*STORY)))
        expect(start).to_be_visible()
        start.click()
        dialog = teacher.locator('#lessonBuilderDialog')
        numbers = dialog.locator('.lesson-builder-steps button:not(:last-child)')
        sentence = lambda text: dialog.locator('.lesson-builder-sentences button', has_text=text)
        word = lambda text: dialog.locator('.lesson-builder-words').get_by_role('button', name=text, exact=True)
        expect(dialog.locator('.lesson-builder-turn')).to_contain_text('/ 3쪽')
        dialog.get_by_role('button', name='다음 쪽').click()
        # Pressed out of order, the sentences keep the order of the page. The first press starts a passage.
        sentence('Holmes put a cushion').click()
        sentence('He fell down').click()
        text = dialog.get_by_label('영어 문단')
        expect(text).to_have_value('He fell down on the floor at once. Holmes put a cushion under his head.')
        sentence('Holmes put a cushion').click()
        expect(text).to_have_value('He fell down on the floor at once.')
        # A study word is not an action of the site, even when it is spelled like one.
        text.fill('He fell down on the floor at once. Close back')
        for name in ('Close', 'back'):
            self.assertEqual(word(name).evaluate('b=>[b.dataset.actionIcon,b.dataset.closeMark]'), [None, None])
        text.fill('He fell down on the floor at once.')
        # Two words in a row become one expression.
        word('fell').click()
        word('down').click()
        dialog.get_by_label('fell down 뜻').fill('쓰러졌다')
        word('floor').click()
        dialog.get_by_role('button', name='완료').click()
        expect(dialog.get_by_role('status').last).to_contain_text('1번 문단: 고른 단어의 뜻을 모두 적어 주세요.')
        word('floor').click()
        expect(dialog.locator('.lesson-builder-word')).to_have_count(1)
        dialog.get_by_label('한국어 해석').fill('그는 바로 바닥에 쓰러졌어요.')
        dialog.get_by_label('설명 (선택)').fill('fall의 과거형은 fell이에요.')
        # The preview is the member's own exercise.
        sample = dialog.locator('.lesson-builder-preview')
        sample.get_by_role('button', name='어려움').click()
        expect(sample.get_by_label('빈칸에 들어갈 말')).to_have_attribute('placeholder', '영어 표현 입력')
        dialog.get_by_role('button', name='다음 쪽').click()
        expect(sentence('only son has')).to_be_visible()
        dialog.get_by_role('button', name='문단 추가').click()
        sentence('only son has').click()
        dialog.get_by_label('활동').select_option('read')
        for width, height in ((1280, 900), (390, 844)):
            teacher.set_viewport_size(dict(width=width, height=height))
            self.assertLessEqual(dialog.evaluate('d=>d.scrollWidth-d.clientWidth'), 1)
            sizes = dialog.locator('button:visible').evaluate_all('all=>all.map(b=>b.getBoundingClientRect()).map(r=>Math.min(r.width,r.height))')
            self.assertGreaterEqual(min(sizes), 44)
            self.shot(teacher, f'builder-{width}')
        teacher.set_viewport_size(dict(width=1280, height=900))
        dialog.get_by_role('button', name='앞 순서로').click()
        expect(numbers.nth(0)).to_have_attribute('aria-pressed', 'true')
        dialog.get_by_role('button', name='완료').click()
        expect(form.locator('.post-cut-ready')).to_have_text('PDF 공부 카드 2개')
        form.locator('button[type=submit]').first.click()
        card = teacher.locator('#dailyPosts .daily-post', has_text='My own lesson')
        expect(card).to_be_visible()

        def stored():
            with self.studio.db() as c:
                row = c.execute("SELECT id,payload FROM studio_items WHERE json_extract(payload,'$.title')='My own lesson'").fetchone()
            return row[0], json.loads(row[1])
        post, saved = stored()
        self.addCleanup(self.forget_pdf_post, post)
        first, second = saved['pdf_study']['cuts']
        self.assertEqual((first['page'], first['activity'], first['text']), (3, 'read', 'The Duke’s only son has disappeared.'))
        self.assertEqual((second['page'], second['words'], second['tip'], 'activity' in second),
                         (2, [dict(expression='fell down', meaning='쓰러졌다')], 'fall의 과거형은 fell이에요.', False))
        # The member gets the teacher's order: a passage to read, then one to fill in with its explanation.
        page = self.open(390, student_id='file_student')
        page.evaluate("view('dailyBeatitudes')")
        page.wait_for_load_state('networkidle')
        page.evaluate("id=>studyWholePost(id,document.createElement('button'))", post)
        lesson = page.locator('#learningToolsDialog .scrap-lesson')
        forward = lesson.locator('.scrap-lesson-nav .primary')
        expect(lesson.locator('.scrap-lesson-count')).to_have_text('Read & Understand 1 / 3')
        expect(forward).to_have_text('다음 · Read & Understand')
        forward.click()
        expect(lesson.locator('.scrap-lesson-tip')).to_contain_text('fall의 과거형은 fell이에요.')
        expect(forward).to_have_text('다음 · Listen & Shadow')
        self.shot(page, 'builder-lesson-390')
        # Opened again, the lesson is as the teacher left it. A new order keeps each passage and its own question together.
        card.get_by_role('button', name='Edit', exact=True).click()
        self.assertFalse(teacher.evaluate("postEditorDirty('inlineDailyEditor')"))
        form.get_by_role('button', name='공부하기 문제 미리보기').click()
        teacher.locator('#quizEditorDialog').get_by_label('뜻', exact=True).fill('넘어졌다')
        teacher.locator('#quizEditorDialog').get_by_role('button', name='완료').click()
        start.click()
        expect(numbers).to_have_count(2)
        expect(dialog.get_by_label('활동')).to_have_value('read')
        dialog.get_by_role('button', name='뒤 순서로').click()
        dialog.get_by_role('button', name='완료').click()
        self.assertTrue(teacher.evaluate("postEditorDirty('inlineDailyEditor')"))
        form.locator('button[type=submit]').first.click()
        expect(form.locator('[name=id]')).to_have_value('')
        _, saved = stored()
        self.assertEqual(saved['pdf_study']['cuts'], [second, first])
        self.assertEqual((saved['quiz']['normal'][0]['slide'], saved['quiz']['normal'][0]['hint']), (second['id'], '넘어졌다'))
        self.assertEqual(self.errors, [])

    def test_lesson_ai_suggests_without_overwriting_teacher_content(self):
        teacher = self.open(390, teacher=True)
        teacher.evaluate("view('dailyBeatitudes')")
        teacher.evaluate("$('#inlineDailyEditor').open=true;config.slideNotesAI=true")
        form, start = teacher.locator('#dailyAdminForm'), teacher.locator('#dailyLessonOpen')
        form.locator('[name=title]').fill('AI recommendation example')
        form.locator('.rich-editor').fill('Read with me.')
        form.locator('[name=attachment]').set_input_files(dict(name='Story.pdf', mimeType='application/pdf', buffer=text_pdf(*STORY)))
        start.click()
        dialog = teacher.locator('#lessonBuilderDialog')
        dialog.get_by_role('button', name='다음 쪽').click()
        dialog.locator('.lesson-builder-sentences button', has_text='He fell down').click()
        text = dialog.get_by_label('영어 문단')
        dialog.locator('.lesson-builder-words').get_by_role('button', name='fell', exact=True).click()
        dialog.locator('.lesson-builder-words').get_by_role('button', name='down', exact=True).click()
        dialog.get_by_label('fell down 뜻').fill('선생님 뜻')
        dialog.get_by_label('한국어 해석').fill('선생님 해석')
        dialog.get_by_label('설명 (선택)').fill('선생님 설명')
        sent = []

        def answer(route):
            sent.append(route.request.post_data_json)
            if len(sent) == 1:
                return route.fulfill(status=502, json=dict(error='AI 일시 오류'))
            return route.fulfill(json=dict(suggestions=dict(meaning='AI 해석', tip='AI 설명', words=[
                dict(expression='fell down', meaning='AI 뜻'), dict(expression='at once', meaning='즉시'),
                dict(expression='down', meaning='겹침')])))

        teacher.route('**/api/admin/lesson-suggestions', answer)
        self.assertEqual(sent, [])
        dialog.get_by_role('button', name='AI 추천 받기', exact=True).click()
        expect(dialog.get_by_role('status').filter(has_text='AI 일시 오류')).to_be_visible()
        dialog.get_by_role('button', name='AI 추천 받기', exact=True).click()
        expect(dialog.get_by_role('button', name='at once 빈칸 추가')).to_be_visible()
        self.assertEqual(sent[-1], dict(text='He fell down on the floor at once.', words=['fell down']))
        expect(dialog.get_by_label('fell down 뜻', exact=True)).to_have_value('선생님 뜻')
        expect(dialog.get_by_label('한국어 해석', exact=True)).to_have_value('선생님 해석')
        expect(dialog.get_by_label('설명 (선택)', exact=True)).to_have_value('선생님 설명')
        expect(dialog.get_by_role('button', name='down 추가할 수 없음')).to_be_disabled()
        for width, height in ((390,844), (320,640), (1280,900), (844,390)):
            teacher.set_viewport_size(dict(width=width, height=height))
            self.assertLessEqual(dialog.evaluate('d=>d.scrollWidth-d.clientWidth'), 1)
            self.shot(teacher, f'builder-ai-{width}')
        dialog.get_by_role('button', name='at once 빈칸 추가').click()
        expect(dialog.get_by_label('at once 뜻', exact=True)).to_have_value('즉시')
        dialog.get_by_role('button', name='설명 교체').click()
        expect(dialog.get_by_label('설명 (선택)', exact=True)).to_have_value('AI 설명')
        expect(dialog.get_by_label('한국어 해석', exact=True)).to_have_value('선생님 해석')
        text.fill('He fell down at once.')
        expect(dialog.get_by_role('button', name='설명 교체')).to_have_count(0)
        expect(dialog.get_by_text('문단이 바뀌었어요.', exact=False)).to_be_visible()
        dialog.get_by_role('button', name='완료').click()
        rendered = json.loads(form.locator('[name=lesson]').input_value())
        self.assertEqual(rendered[0]['meaning'], '선생님 해석')
        self.assertEqual(rendered[0]['tip'], 'AI 설명')
        self.assertEqual(rendered[0]['words'], [dict(expression='fell down', meaning='선생님 뜻'),
                                                dict(expression='at once', meaning='즉시')])
        self.assertEqual(self.errors, [])

    def test_the_teacher_presses_the_sentences_of_a_scan(self):
        teacher = self.open(teacher=True)
        teacher.evaluate("view('dailyBeatitudes')")
        teacher.evaluate("$('#inlineDailyEditor').open=true")
        form = teacher.locator('#dailyAdminForm')
        form.locator('[name=attachment]').set_input_files(dict(name='Scan.pdf', mimeType='application/pdf', buffer=scanned_pdf(*STORY)))
        asked = []
        teacher.on('request', lambda request: asked.append(request) if request.url.endswith('/lesson-page') else None)
        teacher.locator('#dailyLessonOpen').click()
        dialog = teacher.locator('#lessonBuilderDialog')
        # Finish the first page before intercepting the first attempt at page two.
        expect(dialog.locator('.lesson-builder-turn')).to_contain_text('/ 3쪽', timeout=20000)
        # The free reader may be busy; the teacher can ask again.
        teacher.route('**/api/admin/lesson-page', lambda route: route.fulfill(json=dict(page=2, pages=3, text='', source='ocr_unavailable', image='')), times=1)
        dialog.get_by_role('button', name='다음 쪽').click()
        dialog.get_by_role('button', name='다시 읽기').click()
        sentence = dialog.locator('.lesson-builder-sentences button', has_text='He fell down on the floor at once.')
        expect(sentence).to_be_visible(timeout=20000)
        expect(dialog).to_contain_text('스캔한 쪽이라 글자를 읽어 왔어요.')
        sentence.click()
        expect(dialog.get_by_label('영어 문단')).to_have_value('He fell down on the floor at once.')
        self.shot(teacher, 'builder-scan-1280')
        # A page already read is not read again.
        self.assertEqual([req.post_data_json['page'] for req in asked], [1, 2, 2])
        count = len(asked)
        dialog.get_by_role('button', name='이전 쪽').click()
        dialog.get_by_role('button', name='다음 쪽').click()
        expect(sentence).to_be_visible()
        self.assertEqual(len(asked), count)
        self.assertEqual(self.errors, [])

    def one_row(self, buttons, names):
        expect(buttons).to_have_text(names)
        boxes = [button.bounding_box() for button in buttons.all()]
        self.assertLessEqual(max(b['y'] for b in boxes) - min(b['y'] for b in boxes), 1, boxes)
        self.assertLessEqual(max(b['height'] for b in boxes) - min(b['height'] for b in boxes), 1, boxes)
        self.assertGreaterEqual(min(min(b['width'], b['height']) for b in boxes), 44, boxes)
        self.assertLessEqual(max(b['width'] for b in boxes), 130, boxes)
        # A label is one line inside its button.
        self.assertEqual(buttons.evaluate_all('all=>all.filter(b=>b.scrollWidth>b.clientWidth+1||b.scrollHeight>b.clientHeight+1).map(b=>b.textContent)'), [])

    def forget_pdf_post(self, post):
        with self.studio.db() as c:
            c.execute('DELETE FROM studio_items WHERE id=?', (post,))

    def test_each_picture_shows_its_words_beside_it(self):
        teacher = self.open(teacher=True)
        teacher.evaluate("view('dailyBeatitudes')")
        teacher.evaluate("$('#inlineDailyEditor').open=true")
        form = teacher.locator('#dailyAdminForm')
        form.locator('[name=title]').fill('Shown words')
        form.locator('.rich-editor').fill('A long caption for the picture. ' * 12)
        form.locator('[name=published]').check()
        form.locator('[name=slides]').set_input_files(self.pictures(4))
        expect(form.locator('.post-photo')).to_have_count(4)
        form.locator('.post-cut-notes summary').click()
        many = '; '.join(f'word {n}=뜻 {n}' for n in range(1, 7))
        form.locator('[name=slide_notes]').fill('\nI will wait. | 기다릴게. | wait for=~를 기다리다; loud=시끄러운\n\nMany | | ' + many)
        form.locator('button[type=submit]').first.click()
        expect(teacher.locator('#dailyPosts .daily-post', has_text='Shown words')).to_be_visible()
        saved = "SELECT json_extract(payload,'$.expression') FROM studio_items WHERE owner='file_student' AND kind='vocab'"
        for width, height in ((1280, 720), (360, 740)):
            with self.studio.db() as c:
                c.execute("DELETE FROM studio_items WHERE owner='file_student' AND kind='vocab'")
            page = self.open(width, student_id='file_student')
            page.set_viewport_size(dict(width=width, height=height))
            page.evaluate("view('dailyBeatitudes')")
            page.wait_for_load_state('networkidle')
            card = page.locator('#dailyPosts .daily-post', has_text='Shown words')
            if width == 360:
                expect(card.locator('.post-words')).to_be_hidden()
                card.locator('.daily-title-toggle').click()
                card = page.locator('#dailyPostPopup .daily-post')
            words, track = card.locator('.post-words'), card.locator('.post-slides-track')
            rows, fold = words.locator('.post-word:visible'), words.locator('.post-words-fold')
            # The first picture has no words of its own. The opened post keeps every word behind one fold; the list has none.
            expect(rows).to_have_count(0)
            if width == 1280:
                expect(words).to_be_hidden()
            else:
                expect(fold).to_have_text('단어 전체보기')
                expect(fold).to_have_attribute('aria-expanded', 'false')
                fold.click()
                expect(rows).to_have_count(8)
                self.fits(page)
                fold.click()
                expect(rows).to_have_count(0)
            if width == 1280:
                # All of it still fits one screen under the header, without covering the picture.
                self.assertLessEqual(card.bounding_box()['height'], height - page.locator('body>header').bounding_box()['height'])
            track.press('ArrowRight')
            expect(rows).to_have_count(2)
            if width == 1280:
                self.assertGreaterEqual(words.bounding_box()['x'], track.bounding_box()['x'] + track.bounding_box()['width'])
            if width == 1280:
                expect(fold).to_be_hidden()
            else:
                expect(fold).to_be_visible()
            expect(rows.first).to_contain_text('wait for~를 기다리다')
            size = words.bounding_box()['height']
            add = rows.first.get_by_role('button')
            if width == 360:
                expect(add.locator('strong')).to_have_text('wait for')
                expect(add.locator('.post-word-text>span')).to_have_text('~를 기다리다')
            # Rows are close-set for a mouse (owner request, December 30, 2026).
            self.assertGreaterEqual(min(add.bounding_box()['width'], add.bounding_box()['height']), 32 if width == 1280 else 44)
            if width == 360:
                add.locator('.post-word-text>span').click()
            else:
                add.click()
            expect(words.get_by_role('button', name='wait for 단어장에 추가됨')).to_be_disabled()
            expect(words.get_by_role('button', name='loud 단어장에 추가')).to_be_enabled()
            with self.studio.db() as c:
                self.assertEqual([r[0] for r in c.execute(saved)], ['wait for'])
            words.scroll_into_view_if_needed()
            self.fits(page)
            self.shot(page, f'words-{width}')
            if width == 1280:
                # The opened post knows the word was added, and so does the list after it closes.
                track.click()
                popup = page.locator('#dailyPostPopup')
                expect(popup.get_by_role('button', name='wait for 단어장에 추가됨')).to_be_disabled()
                popup.get_by_role('button', name='loud 단어장에 추가').click()
                expect(popup.get_by_role('button', name='loud 단어장에 추가됨')).to_be_disabled()
                self.shot(page, 'words-open')
                popup.locator('#dailyPostPopupClose').click()
                expect(words.get_by_role('button', name='loud 단어장에 추가됨')).to_be_disabled()
            page.wait_for_timeout(300)
            track.press('ArrowRight')
            expect(words).to_contain_text('이 그림에는 새 단어가 없어요.')
            if width == 1280:
                self.assertAlmostEqual(words.bounding_box()['height'], size, delta=1)
            else:
                # In detail the buttons follow the visible words without a blank row.
                self.assertLessEqual(card.locator('.picture-vocabulary').bounding_box()['y'] -
                                     words.locator('.post-word-none').evaluate('e=>e.getBoundingClientRect().bottom'), 12)
            self.assertEqual(self.errors, [])

    def test_buttons_stand_below_the_words_and_no_empty_band_is_left(self):
        """On a computer the card is as wide as its picture and text, with the buttons at the foot of the text."""
        teacher = self.open(teacher=True)
        teacher.evaluate("view('dailyBeatitudes')")
        for title, published in (('Shown post', True), ('Draft post', False)):
            teacher.evaluate("$('#inlineDailyEditor').open=true")
            form = teacher.locator('#dailyAdminForm')
            form.locator('[name=title]').fill(title)
            form.locator('.rich-editor').fill('What is he up to?')
            form.locator('[name=published]').set_checked(published)
            form.locator('[name=slides]').set_input_files(self.pictures(2))
            expect(form.locator('.post-photo-pick')).to_have_count(2)
            form.locator('button[type=submit]').first.click()
            expect(teacher.locator('#dailyPosts .daily-post', has_text=title)).to_be_visible()
        # A draft has no buttons yet, so it keeps no empty row for them.
        expect(teacher.locator('#dailyPosts .daily-post', has_text='Draft post').locator('.post-slides-side')).to_be_hidden()
        for width, height in ((1524, 600), (1280, 720), (1920, 1080), (820, 1000), (390, 844)):
            with self.subTest(width=width):
                page = self.open(width, student_id='file_student')
                page.set_viewport_size(dict(width=width, height=height))
                page.evaluate("view('dailyBeatitudes')")
                page.wait_for_load_state('networkidle')
                card = page.locator('#dailyPosts .daily-post', has_text='Shown post')
                box = lambda s: card.locator(s).bounding_box()
                outer, picture, foot, side, text = card.bounding_box(), box('.post-slides-track'), box('.post-slides-foot'), box('.post-slides-side'), box('.daily-text')
                if width > 900:
                    self.assertGreaterEqual(side['x'], picture['x'] + picture['width'])
                    self.assertGreater(side['y'], text['y'] + text['height'])
                    self.assertAlmostEqual(side['y'] + side['height'], foot['y'] + foot['height'], delta=1)
                    self.assertLessEqual(picture['x'] - outer['x'], 16)
                    self.assertLessEqual(outer['x'] + outer['width'] - text['x'] - text['width'], 16)
                    self.assertLessEqual(outer['height'], height - page.locator('body>header').bounding_box()['height'])
                else:
                    # A phone and a tablet keep the buttons right under the picture, before the caption.
                    self.assertAlmostEqual(side['y'], foot['y'] + foot['height'], delta=1)
                    self.assertLess(side['y'], text['y'])
                self.fits(page)
                self.assertEqual(self.errors, [])

    def test_scrolling_stays_with_the_reader_and_the_editor(self):
        """A slanted touchpad move over a picture scrolls the page, and editing starts and ends at its own post."""
        teacher = self.open(teacher=True)
        teacher.evaluate("view('dailyBeatitudes')")
        for i in range(3):
            teacher.evaluate("$('#inlineDailyEditor').open=true")
            form = teacher.locator('#dailyAdminForm')
            form.locator('[name=title]').fill(f'Long post {i}')
            form.locator('.rich-editor').fill('What is he up to?')
            form.locator('[name=published]').check()
            form.locator('[name=slides]').set_input_files(self.pictures(8))
            expect(form.locator('.post-photo-pick')).to_have_count(8)
            form.locator('button[type=submit]').first.click()
            expect(teacher.locator('#dailyPosts .daily-post', has_text=f'Long post {i}')).to_be_visible()
        teacher.set_viewport_size(dict(width=1280, height=620))
        teacher.wait_for_load_state('networkidle')
        card = teacher.locator('#dailyPosts .daily-post', has_text='Long post 1')
        head = teacher.locator('body>header').bounding_box()['height']
        # Found and measured in one step: saving redraws the list, and a card found before that has no place.
        gap = lambda: teacher.wait_for_function('''head=>{
            const card=[...document.querySelectorAll('#dailyPosts .daily-post')].find(r=>r.textContent.includes('Long post 1')||[...r.querySelectorAll('[name=title]')].some(i=>i.value==='Long post 1'));
            const box=card?.getBoundingClientRect();return !!box?.height&&[box.top-head];
        }''', arg=head).json_value()[0]
        for finish in ('cancel', 'save'):
            card.locator('.post-slides-more').click()
            teacher.locator('.post-slides-sheet').get_by_role('button', name='Edit', exact=True).click()
            expect(card.locator('.post-edit-heading')).to_be_visible()
            self.assertTrue(-1 <= gap() <= 20, (finish, gap()))
            notes = card.locator('[name=slide_notes]')
            self.assertEqual(notes.evaluate('e=>getComputedStyle(e).overflowY'), 'hidden')
            done = card.locator('#dailyAdminCancel' if finish == 'cancel' else 'button[type=submit]').first
            done.scroll_into_view_if_needed()
            done.click()
            expect(card.locator('.post-slides')).to_be_visible()
            teacher.wait_for_load_state('networkidle')
            # The list is drawn again after a save, and the page settles a moment later.
            for _ in range(20):
                if -1 <= gap() <= 20:
                    break
                teacher.wait_for_timeout(100)
            placed = gap()
            self.assertTrue(-1 <= placed <= 20, (finish, placed))
        self.assertEqual(self.errors, [])
        page = self.open(1280, student_id='file_student')
        page.evaluate("view('dailyBeatitudes')")
        page.wait_for_load_state('networkidle')
        track = page.locator('#dailyPosts .post-slides-track').first
        box = track.bounding_box()
        page.mouse.move(box['x'] + box['width'] / 2, box['y'] + 200)
        for _ in range(4):
            page.mouse.wheel(12, 100)
        page.wait_for_function('scrollY>=390')
        self.assertEqual(track.evaluate('e=>e.scrollLeft'), 0)
        # Sideways still turns the picture and leaves the page alone.
        page.evaluate('scrollTo(0,0)')
        page.wait_for_timeout(300)
        page.mouse.wheel(box['width'], 20)
        expect(page.locator('#dailyPosts .post-slides-count').first).to_have_text('2 / 8')
        self.assertEqual(page.evaluate('scrollY'), 0)
        self.assertEqual(self.errors, [])

    def test_every_picture_offers_post_vocabulary(self):
        teacher = self.open(teacher=True)
        teacher.evaluate("view('dailyBeatitudes')")
        teacher.evaluate("$('#inlineDailyEditor').open=true")
        form = teacher.locator('#dailyAdminForm')
        form.locator('[name=title]').fill('Many words')
        form.locator('.rich-editor').fill('What is he up to?\n무슨 생각일까요?')
        form.locator('[name=published]').check()
        form.locator('[name=slides]').set_input_files(self.pictures(4))
        expect(form.locator('.post-photo-pick')).to_have_count(4)
        form.locator('.post-cut-notes summary').click()
        lines = [''] + ['Line | 줄 | ' + '; '.join(f'word {p}{n}=뜻 {p}{n}' for n in range(2)) for p in range(3)]
        form.locator('[name=slide_notes]').fill('\n'.join(lines))
        form.locator('button[type=submit]').first.click()
        expect(teacher.locator('#dailyPosts .daily-post', has_text='Many words')).to_be_visible()
        for width, height in ((1280, 720), (1440, 900), (390, 844)):
            page = self.open(width, student_id='file_student')
            page.set_viewport_size(dict(width=width, height=height))
            page.evaluate("view('dailyBeatitudes')")
            page.wait_for_load_state('networkidle')
            card = page.locator('#dailyPosts .daily-post', has_text='Many words')
            # The list repeats no 전체보기 on each post; the title and the picture open it.
            expect(card.locator('.post-words-fold:visible, .daily-popup-button')).to_have_count(0)
            card.locator('.daily-title-toggle').click()
            card = page.locator('#dailyPostPopup .daily-post')
            text = card.locator('.daily-text')
            self.assertEqual(text.evaluate('e=>getComputedStyle(e).fontSize'), '16px')
            self.assertEqual(text.locator('.daily-text-korean').inner_text().strip(), '무슨 생각일까요?')
            rows, fold = card.locator('.post-word:visible'), card.locator('.post-words-fold')
            count, track = card.locator('.post-slides-count'), card.locator('.post-slides-track')
            for at, own in enumerate((0, 2, 2, 2), 1):
                expect(count).to_have_text(f'{at} / 4')
                expect(rows).to_have_count(own)
                if at in (1, 4):
                    expect(fold).to_have_attribute('aria-expanded', 'false')
                    fold.click()
                    expect(rows).to_have_count(own + 6)
                    expect(page.locator('dialog[open]')).to_have_count(1)
                    if at == 1 and width > 900:
                        self.assertLessEqual(rows.nth(1).bounding_box()['y'] - rows.nth(0).bounding_box()['y'], 34)
                    self.fits(page)
                    self.shot(page, f'words-all-{width}-{at}')
                else:
                    expect(fold).to_be_visible()
                    if at == 2 and width == 1440:
                        self.learning_menu(card,'words').click()
                        expect(card.locator('.post-words-list .picture-word.is-kept')).to_have_count(2)
                        expect(card.locator('.picture-word-heading .post-cut-add')).to_have_count(0)
                        expect(self.learning_menu(card,'all-words')).to_have_accessible_name('단어추가 · 게시글 단어 4개 추가')
                        page.keyboard.press('Escape')
                        with self.studio.db() as c:
                            c.execute("DELETE FROM studio_items WHERE owner='file_student' AND kind='vocab' AND json_extract(payload,'$.expression') IN ('word 00','word 01')")
                    if at == 2 and width == 390:
                        self.learning_menu(card,'scrap').click()
                        expect(card.locator('.post-cut-scrap')).to_have_text('저장됨')
                        expect(card.locator('.picture-actions button:visible')).to_have_text(['Shadowing', '글쓰기'])
                        rows.first.locator('button strong').click()
                        expect(rows.first.locator('button')).to_be_disabled()
                        expect(self.learning_menu(card,'words')).to_have_accessible_name('단어추가 · 이 그림의 단어 1개 추가')
                        page.keyboard.press('Escape')
                        expect(fold).to_have_attribute('aria-expanded', 'false')
                        self.learning_menu(card,'all-words').click()
                        expect(card.locator('.post-words-all .post-word-add[aria-label$="추가됨"]')).to_have_count(6)
                        with self.studio.db() as c:
                            saved = c.execute("""SELECT json_extract(payload,'$.expression') FROM studio_items
                                WHERE owner='file_student' AND kind='vocab' AND json_extract(payload,'$.expression') LIKE 'word __'""")
                            self.assertCountEqual([r[0] for r in saved], [f'word {i}{j}' for i in range(3) for j in range(2)])
                if at < 4:
                    track.press('ArrowRight')
            self.assertEqual(self.errors, [])

    def test_the_last_picture_leads_to_the_right_next_episode(self):
        """Posts out of order, one episode in two parts and a second series: only the true next one is offered."""
        teacher = self.open(teacher=True)
        plan = (('Holmes one', 'Sherlock Holmes', 1), ('Anne one', 'Anne of Green Gables', 1), ('Holmes three', 'Sherlock Holmes', 3),
                ('Holmes two A', 'Sherlock Holmes', 2), ('Holmes two B', 'sherlock  holmes', 2), ('Alone', '', None))
        for title, series, episode in plan:
            teacher.evaluate("view('dailyBeatitudes')")
            teacher.evaluate("$('#inlineDailyEditor').open=true")
            form = teacher.locator('#dailyAdminForm')
            form.locator('[name=title]').fill(title)
            form.locator('.rich-editor').fill('Read on.')
            form.locator('[name=published]').check()
            form.locator('[name=slides]').set_input_files(self.pictures(2))
            expect(form.locator('.post-photo')).to_have_count(2)
            form.locator('[name=series]').fill(series)
            if series and title == 'Holmes one':
                form.locator('button[type=submit]').first.click()
                expect(teacher.locator('#dailyAdminStatus')).to_contain_text('몇 화인지')
            form.locator('[name=episode]').fill(str(episode or ''))
            if title == 'Alone':
                self.shot(teacher, 'series-form')
            form.locator('button[type=submit]').first.click()
            expect(teacher.locator('#dailyPosts .daily-post', has_text=title)).to_be_visible()
            with self.studio.db() as c:
                # Posting order must not depend on two posts sharing one second.
                c.execute("UPDATE studio_items SET created=created-1000+? WHERE kind='daily_marketing' AND json_extract(payload,'$.title')=?",
                          (len(title) if title != 'Holmes two B' else 100, title))
                c.commit()
        # Editing keeps the series, and the names already used are offered.
        teacher.evaluate("loadDaily().then(()=>{$('#dailySearch').value='Holmes three';renderDaily()})")
        self.edit(teacher.locator('#dailyPosts .daily-post', has_text='Holmes three'))
        expect(teacher.locator('#dailyAdminForm [name=series]')).to_have_value('Sherlock Holmes')
        expect(teacher.locator('#dailyAdminForm [name=episode]')).to_have_value('3')
        self.assertIn('Anne of Green Gables', teacher.locator('#dailySeries option').evaluate_all('all=>all.map(o=>o.value)'))
        for width, height in ((390, 844), (1280, 800)):
            page = self.open(width, student_id='file_student')
            page.set_viewport_size(dict(width=width, height=height))
            page.evaluate("view('dailyBeatitudes')")
            page.wait_for_load_state('networkidle')
            popup = page.locator('#dailyPostPopup')
            page.evaluate("openDailyPostPopup(dailyRows.find(p=>p.title==='Holmes one'))")
            for title, following in (('Holmes one', 'Holmes two A'), ('Holmes two A', 'Holmes two B'), ('Holmes two B', 'Holmes three'), ('Holmes three', None)):
                expect(popup.locator('.post-text-column')).to_contain_text(title)
                expect(popup.locator('.post-slides-count')).to_have_text('1 / 2')
                on = popup.locator('.post-slides-next')
                expect(on.filter(visible=True)).to_have_count(0)
                popup.locator('.post-slides-track').press('ArrowRight')
                expect(popup.locator('.post-slides-count')).to_have_text('2 / 2')
                expect(popup.locator('.post-slides-bar')).to_be_visible()
                expect(popup.locator('.post-slides-bar .is-current')).to_have_attribute('data-page', '2')
                if not following:
                    expect(on).to_have_count(0)
                    expect(popup.locator('.post-slides-bar')).to_be_visible()
                    break
                expect(on).to_have_accessible_name('다음 화: ' + following)
                self.fits(page)
                self.shot(page, f'series-next-{width}')
                on.click()
            page.locator('#dailyPostPopupClose').click()
            for title in ('Anne one', 'Alone'):
                self.assertIsNone(page.evaluate("t=>dailyRows.find(p=>p.title===t).next_episode", title))
            self.assertEqual(self.errors, [])

    def test_phone_bottom_menu_reaches_five_places_and_steps_aside(self):
        page = self.open(390, student_id='file_student')
        page.set_viewport_size(dict(width=390, height=844))
        bar = page.locator('#studioBottomMenu')
        expect(bar).to_be_visible()
        # Toofish has one full feed regardless of whether the legacy home has posts.
        content = 'dailyBeatitudes'
        for place, view in (('toofish', content), ('treedays', 'neighborsPage'), ('learning', 'myLessons'),
                            ('profile', 'profile'), ('favbread', 'sevenBeatitudes')):
            item = bar.locator(f'[data-place={place}]')
            item.click()
            page.wait_for_function('view=>currentStudioView===view', arg=view)
            expect(item).to_have_attribute('aria-current', 'page')
            expect(bar.locator('[aria-current]')).to_have_count(1)
            # The active destination has its own surface; each non-brand glyph has a persistent tinted tile.
            shades = bar.locator('button').evaluate_all('''els=>els.map(e=>[e.hasAttribute('aria-current'),
                getComputedStyle(e).backgroundColor!=='rgba(0, 0, 0, 0)',
                getComputedStyle(e.firstChild).backgroundColor!=='rgba(0, 0, 0, 0)'])''')
            self.assertTrue(all(shaded == current for current, shaded, tile in shades), shades)
            self.assertTrue(shades[0][2] and shades[-1][2], shades)
            self.assertEqual(bar.locator('img').evaluate_all("els=>els.map(e=>[e.getAttribute('src'),e.naturalWidth>0])"),
                             [[f'/static/{name}-logo.svg', True] for name in ('toofish', 'favbread', 'treedays')])
            self.fits(page)
            self.shot(page, f'feature-icons-member-{place}')
        # Every service keeps its own color in the new order.
        inks = bar.locator('[data-place]:not([data-place=profile])').evaluate_all("els=>els.map(e=>getComputedStyle(e).getPropertyValue('--brand-ink'))")
        self.assertEqual(inks, ['#563579', '#35518a', '#7a4a26', '#35694a'])
        # Booking is in ☰, right after the passes, and no place at the foot is marked while it is open.
        page.locator('#studioHeaderMenuToggle').click()
        menu = page.locator('#studioHeaderNav>.studio-adaptive-menu')
        self.assertEqual(menu.locator('[data-overflow-source]').evaluate_all('els=>els.slice(0,2).map(e=>e.dataset.overflowSource)'), ['passNav', 'bookNav'])
        booking_icon = menu.locator('[data-overflow-source=bookNav] svg')
        palette = lambda icon: icon.evaluate("e=>[getComputedStyle(e).backgroundColor,getComputedStyle(e).color]")
        colors = palette(booking_icon)
        self.assertEqual(colors, ['rgb(234, 243, 253)', 'rgb(71, 109, 151)'])
        self.assertGreaterEqual(booking_icon.bounding_box()['width'], 24)
        menu.locator('[data-overflow-source=bookNav]').click()
        page.wait_for_function("currentStudioView==='student'")
        self.assertEqual(palette(page.locator('.booking-page-title-icon')), colors)
        expect(bar.locator('[aria-current]')).to_have_count(0)
        # With other gardens off, Treedays leads to the member's own Greenhouse.
        page.evaluate('config.gardenBrowsing=false')
        bar.locator('[data-place=treedays]').click()
        page.wait_for_function("currentStudioView==='myLessons'")
        page.evaluate('config.gardenBrowsing=true')
        bar.locator('[data-place=favbread]').click()
        page.wait_for_function("currentStudioView==='sevenBeatitudes'")
        # Favbread opens on the journals. Its own menu sits at the top of the page, not under the bar.
        rail = page.locator('#sevenBeatitudes .journal-feed-rail')
        expect(rail).to_have_css('position', 'static')
        rail.locator('[data-feed-menu=new]').click()
        page.wait_for_function("currentStudioView==='studentJournalPage'")
        # Writing has the whole screen. The bar returns afterwards.
        editor = page.locator('#studentJournalPage [contenteditable=true]').first
        editor.click()
        expect(bar).to_be_hidden()
        editor.evaluate('e=>e.blur()')
        expect(bar).to_be_visible()
        page.evaluate("view('dailyBeatitudes')")
        # Posts may still be arriving, so scroll until the foot of the page is clear of the bar.
        page.wait_for_function('''()=>{scrollTo(0,document.documentElement.scrollHeight);
            return document.querySelector('footer').getBoundingClientRect().bottom<=document.querySelector('#studioBottomMenu').getBoundingClientRect().top+1}''')
        page.set_viewport_size(dict(width=844, height=390))
        expect(bar).to_be_hidden()
        # Learning is reached one way: the home's three buttons once it has posts, the top menu before that.
        expect(page.locator('#studentNav:visible, #homeSections [data-home-open=learning]:visible')).to_have_count(1)
        self.assertEqual(self.errors, [])
        teacher = self.open(390, teacher=True)
        expect(teacher.locator('#studioBottomMenu')).to_have_count(0)

    def test_teacher_menu_has_favbread_and_the_pages_no_second_row(self):
        page = self.open(390, teacher=True)
        # The teacher Calendar is the original tile reference. The heading and
        # both viewport sizes keep the same semantic tint as the header.
        for width in (390, 1440):
            page.set_viewport_size(dict(width=width, height=900))
            page.evaluate("view('teacher')")
            icon = page.locator('#adminCalendarNav svg')
            expect(icon).to_have_css('background-color', 'rgb(234, 243, 253)')
            expect(icon).to_have_css('color', 'rgb(71, 109, 151)')
            heading = page.locator('#weekHeading')
            expect(heading).to_be_visible()
            self.assertEqual(heading.evaluate("e=>getComputedStyle(e,'::after').backgroundColor"), 'rgb(234, 243, 253)')
            self.fits(page)
            self.shot(page, f'feature-icons-teacher-{width}')
        page.set_viewport_size(dict(width=390, height=900))
        # The open place stands in the header itself, so start from one that is only in ☰.
        page.evaluate("view('reviews')")
        page.locator('#studioHeaderMenuToggle').click()
        menu = page.locator('#studioHeaderNav>.studio-adaptive-menu')
        self.assertEqual(menu.locator('[data-overflow-source]').evaluate_all(
            "els=>els.map(e=>e.dataset.overflowSource).filter(id=>['dailyNav','neighborsNav','favbreadNav'].includes(id))"),
            ['dailyNav', 'favbreadNav', 'neighborsNav'])
        menu.get_by_role('button', name='Favbread', exact=True).click()
        page.wait_for_function("currentStudioView==='sevenBeatitudes'")
        favbread = page.locator('#favbreadNav')
        expect(favbread).to_be_visible()
        expect(favbread).to_have_attribute('aria-current', 'page')
        # The mark keeps its color. The current name is underlined on a clear surface.
        expect(favbread.locator(':scope > img')).to_be_visible()
        expect(favbread).to_have_css('background-color', 'rgba(0, 0, 0, 0)')
        expect(favbread.locator('.header-menu-label')).to_have_css('text-decoration-line', 'underline')
        for view in ('sevenBeatitudes', 'dailyBeatitudes', 'reviews'):
            page.evaluate('view=>window.view(view)', view)
            expect(page.locator(f'#{view} [aria-label="Community sections"]')).to_have_count(0)
            self.fits(page)
        self.assertEqual(self.errors, [])

    def test_gardens_are_one_way_into_the_journals(self):
        from studio_diary_schema import ensure_diary_schema
        self.enterContext(patch.object(self.studio.settings, 'GARDEN_BROWSING', True))
        day, line = self.studio.now().date().isoformat(), 'A stranger held the door for me today.'
        with self.studio.db() as c:
            ensure_diary_schema(c)
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                      ('neighbor', 'Neighbor Example', 'neighbor@example.invalid', '', 'unused', time.time(), 1, self.studio.POLICY_VERSION))
            c.execute('INSERT INTO private_diary(owner,day,original,updated,completed_at) VALUES(?,?,?,?,?)', ('neighbor', day, line, day, day))
            c.execute('INSERT INTO diary_sharing VALUES(?,?,?,?)', ('neighbor', day, 'public', day))
            c.execute('INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)', ('neighbor', day, 'read', '0' * 64, time.time()))
            c.commit()
        self.open(390, student_id='neighbor').evaluate("api('friends',{action:'list'})")
        page = self.open(390, student_id='file_student')
        page.locator('#studioBottomMenu [data-place=favbread]').click()
        # The bar holds five places. The gardens are Treedays in the site's menu.
        expect(page.locator('#sevenBeatitudes .journal-feed-menu')).to_have_count(5, timeout=15000)
        self.assertEqual(page.locator('#sevenBeatitudes .journal-feed-menu').evaluate_all('els=>els.map(e=>e.dataset.feedMenu)'), ['home', 'journal', 'new', 'messages', 'me'])
        page.locator('#studioBottomMenu [data-place=treedays]').click()
        page.wait_for_function("currentStudioView==='neighborsPage'")
        # Treedays has gardens only: everyone's, my own, and who watered mine.
        expect(page.locator('#neighborsPage .journal-feed-rail')).to_have_count(0)
        tabs = page.locator('#neighborsPage .treedays-tabs')
        self.assertEqual(tabs.locator('button').all_text_contents(), ['내 정원', '둘러보기'])
        page.set_viewport_size(dict(width=320, height=740))
        self.assertLessEqual(tabs.bounding_box()['height'], 46)
        page.set_viewport_size(dict(width=390, height=844))
        self.assertTrue(all(h >= 44 for h in tabs.locator('button').evaluate_all('els=>els.map(e=>e.offsetHeight)')))
        expect(page.locator('#neighborsPage .treedays-own')).to_be_visible()
        own = page.locator('#neighborsPage .treedays-own')
        expect(own.locator('.garden-scene')).to_have_count(1)
        # The current milestone uses the original painted five markers; care shortcuts
        # are intentionally removed, and decoration is closed until requested.
        expect(own.locator('.garden-tools>.garden-tool')).to_have_count(0)
        expect(own.locator('[data-garden-care]')).to_have_count(0)
        expect(own.locator('.garden-growth [data-garden-marker]')).to_have_count(5)
        expect(own.locator('.garden-growth-head [lang=en]')).to_be_visible()
        expect(own.locator('.garden-growth-head [lang=ko]')).to_be_visible()
        dress = own.locator('[data-garden-dress]')
        expect(dress).to_have_attribute('aria-expanded', 'false')
        expect(own.locator('.garden-looks')).to_be_hidden()
        dress.click()
        expect(dress).to_have_attribute('aria-expanded', 'true')
        expect(own.locator('.garden-looks')).to_be_visible()
        expect(own.locator('[data-garden-look=pot]')).to_be_visible()
        expect(own.locator('[data-garden-look=lamp]')).to_be_visible()
        dress.click()
        expect(own.locator('.garden-looks')).to_be_hidden()
        expect(page.locator('#neighborsBoard')).to_be_hidden()
        self.fits(page)
        received = own.locator('.garden-waterers-inline')
        count = own.get_by_role('button', name='받은 물 0, 누가 줬는지 보기', exact=True)
        expect(count).to_have_attribute('aria-expanded', 'false')
        count.click()
        expect(received).to_be_visible()
        expect(received).to_contain_text('아직 받은 물이 없어요.')
        count.click()
        expect(received).to_be_hidden()
        tabs.get_by_role('button', name='둘러보기').click()
        expect(own).to_be_hidden()
        bubble = page.locator('#neighborsPage .garden-line').first
        expect(bubble).to_contain_text('A stranger')
        bubble.click()
        expect(page.locator('#neighborsPage')).to_contain_text(line)
        self.fits(page)
        self.assertEqual(self.errors, [])

    def test_garden_names_by_account_and_after_switching(self):
        """Who sees which garden name in each engine, and nothing of one account after the next signs in."""
        from studio_security import password_hash
        self.enterContext(patch.object(self.studio.settings, 'GARDEN_BROWSING', True))
        password, owners = 'synthetic-Passw0rd-only', ('named', 'unnamed', 'pro')
        with self.studio.db() as c:
            for key, first, nickname, code in (('named', 'Zelda', 'sunny_day', 'a'), ('unnamed', 'Hazel', None, 'b'), ('pro', 'Opal', 'pro_leaf', 'c')):
                c.execute("""INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,
                    english_first_name,english_last_name,nickname,nickname_key) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                          (key, '비공개' + key, key + '@example.invalid', '', password_hash(password), time.time(), 1,
                           self.studio.POLICY_VERSION, first, 'Kimberley', nickname, nickname))
                # The Pro member's garden is for members, so a visitor never learns that name.
                c.execute('INSERT INTO friend_profiles(owner,code,audience) VALUES(?,?,?)', (key, code * 16, 'members' if key == 'pro' else 'public'))
            c.execute("INSERT INTO pro_codes(code,days,created,owner,redeemed) VALUES('direct:garden-names',NULL,?,'pro',?)", (time.time(), time.time()))
            c.commit()

        def forget():
            with self.studio.db() as c:
                c.execute("DELETE FROM pro_codes WHERE code='direct:garden-names'")
                for key in owners:
                    c.execute('DELETE FROM friend_profiles WHERE owner=?', (key,))
                    c.execute('DELETE FROM students WHERE id=?', (key,))
                c.commit()
        self.addCleanup(forget)
        private = ('비공개', 'Kimberley', '@example.invalid')

        def browse(page):
            """Open 둘러보기 and return the names on the cards, with the reply they came from."""
            expect(page.locator('#neighborsPage .treedays-tabs')).to_be_visible(timeout=15000)
            with page.expect_response(lambda r: r.url.endswith('/friends') and '"feed"' in (r.request.post_data or '')) as reply:
                page.locator('#neighborsPage .treedays-tabs').get_by_role('button', name='둘러보기', exact=True).click()
            sent = reply.value.text()
            expect(page.locator('#neighborsBoard .garden-post').first).to_be_visible(timeout=15000)
            for word in private:
                self.assertNotIn(word, sent)
                expect(page.locator('#neighborsPage')).not_to_contain_text(word)
            return set(page.locator('#neighborsBoard .garden-post-name').all_inner_texts())

        accounts = (
            ('visitor', {}, {'sunny_day'}),
            # A teaching login outside the studio's own account is a visitor here.
            ('instructor', dict(instructor='guide', instructor_version=1), {'sunny_day'}),
            ('member', dict(student_id='unnamed', student_version=0), {'sunny_day', 'Hazel', 'pro_leaf'}),
            ('pro', dict(student_id='pro', student_version=0), {'sunny_day', 'Hazel', 'pro_leaf'}),
            # The teacher browses public gardens only, by the names members see.
            ('teacher', dict(teacher=True), {'sunny_day', 'Hazel'}),
        )
        shared = self.browser
        for engine in os.environ.get('STUDY_ENGINES', ENGINE).split(','):
            browser = shared if engine == ENGINE else getattr(self.pw, engine).launch(headless=True)
            try:
                self.browser = browser
                for label, identity, names in accounts:
                    for width in (390, 1366):
                        with self.subTest(engine=engine, account=label, width=width):
                            page = self.open(width, '?page=neighbors', **({} if label == 'instructor' else identity))
                            if label == 'instructor':
                                client = self.studio.app.test_client()
                                with client.session_transaction() as session:
                                    session.update(identity)
                                cookie = client.get_cookie('session') or next(iter(client._cookies.values()))
                                page.context.add_cookies([dict(name=cookie.key, value=cookie.value, url=self.url)])
                                page.reload(wait_until='domcontentloaded')
                            self.assertEqual(browse(page), names)
                            self.fits(page)
                            head = page.locator('#neighborsBoard .garden-post-head', has_text='sunny_day')
                            self.assertTrue(head.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                            self.assertEqual(self.errors, [])
                            self.shot(page, f'garden-names-{engine}-{label}-{width}')
                            page.context.close()
                with self.subTest(engine=engine, account='switching'):
                    self.switch_garden_accounts(browse, password)
            finally:
                self.browser = shared
                if browser is not shared:
                    browser.close()

    def switch_garden_accounts(self, browse, password):
        """The real sign-out button and sign-in form, in one tab."""
        page = self.open(390, '?page=neighbors', student_id='pro', student_version=0)
        self.assertEqual(browse(page), {'sunny_day', 'Hazel', 'pro_leaf'})
        page.evaluate("document.getElementById('studentLogout').click()")
        page.wait_for_url(self.url, timeout=15000)
        page.goto(self.url + '?page=neighbors', wait_until='domcontentloaded')
        # A visitor in the same tab: no members-only garden, no fallback name, no member action.
        self.assertEqual(browse(page), {'sunny_day'})
        for name in ('pro_leaf', 'Opal', 'Hazel'):
            self.assertNotIn(name, page.content())
        expect(page.locator('#neighborsBoard .garden-post button')).to_have_count(0)
        # Back must not bring the signed-out member's screen to life again.
        page.go_back(wait_until='domcontentloaded')
        self.assertNotIn('pro_leaf', page.content())
        page.goto(self.url + '?page=login&returnPage=neighbors', wait_until='domcontentloaded')
        page.locator('#studentEmail').fill('unnamed@example.invalid')
        page.locator('#studentForm input[name=password]').fill(password)
        page.locator('#studentForm').evaluate('e=>e.requestSubmit()')
        page.wait_for_url(re.compile('page=neighbors'), timeout=15000)
        page.wait_for_function("typeof student!=='undefined'&&student?.id==='unnamed'")
        # The next member starts in their own garden.
        expect(page.locator('#neighborsPage .treedays-own .garden-post-name')).to_have_text('Hazel', timeout=15000)
        self.assertNotIn('pro_leaf', page.locator('#neighborsPage .treedays-own').inner_html())
        self.assertEqual(browse(page), {'sunny_day', 'Hazel', 'pro_leaf'})
        self.assertEqual(page.locator('#neighborsBoard .garden-post').first.locator('.garden-post-name').inner_text(), 'Hazel')
        self.assertEqual(self.errors, [])
        page.context.close()

    def test_toofish_post_engagement_only_in_admin_and_no_repeat_on_reopen(self):
        from studio_items import studio_save
        with self.studio.db() as c:
            post = studio_save(c, 'daily_marketing', 'public_marketing', dict(
                source='직접 작성', category='Daily English', title='Engagement browser fixture',
                content='A short reading.', published=True))
            c.execute("INSERT INTO toofish_post_stats(post_id,views,vocabulary_adds) VALUES(?,12,7)",(post,))
        def cleanup():
            with self.studio.db() as c:
                c.execute('DELETE FROM studio_items WHERE id=?',(post,))
        self.addCleanup(cleanup)
        for width in (320, 390, 844, 1280):
            page = self.open(width, '?page=daily-beatitudes', teacher=True)
            card = page.locator('#dailyPosts .daily-post', has_text='Engagement browser fixture')
            stats = card.locator('.daily-engagement')
            expect(stats).to_have_text('상세 조회 12회 · 스크랩 0명 · 단어 추가 7회')
            self.fits(page)
            card.get_by_role('button',name='Engagement browser fixture').click()
            expect(page.locator('#dailyPostPopupBody .daily-engagement')).to_be_visible()
            self.fits(page)
            page.locator('#dailyPostPopupClose').click()
            self.shot(page, f'toofish-engagement-admin-{width}')
        page = self.open(390, '?page=daily-beatitudes', student_id='file_student')
        card = page.locator('#dailyPosts .daily-post', has_text='Engagement browser fixture')
        expect(card).to_be_visible()
        expect(card.locator('.daily-engagement')).to_have_count(0)
        with page.expect_response(lambda response: response.url.endswith('/api/daily-beatitudes/view') and response.status==200):
            card.get_by_role('button',name='Engagement browser fixture').click()
        expect(page.locator('#dailyPostPopupBody .daily-engagement')).to_have_count(0)
        page.locator('#dailyPostPopupClose').click()
        card.get_by_role('button',name='Engagement browser fixture').click()
        expect(page.locator('#dailyPostPopupBody .daily-engagement')).to_have_count(0)
        page.locator('#dailyPostPopupClose').click()
        with self.studio.db() as c:
            self.assertEqual(c.execute('SELECT views FROM toofish_post_stats WHERE post_id=?',(post,)).fetchone()[0],13)

    def test_post_names_its_writer_and_search_opens_from_the_title(self):
        # Imported here: the test database must be set before studio modules load.
        import studio_attachment_files as attachment_files
        from studio_items import studio_save
        slide = self.pictures(1)[0]
        photo = 'data:image/jpeg;base64,' + base64.b64encode(slide['buffer']).decode()
        with self.studio.db() as c:
            before = tuple(c.execute('SELECT username,avatar FROM teacher_identity WHERE id=1').fetchone())
            c.execute("UPDATE teacher_identity SET username='Blissful',avatar=? WHERE id=1", (photo,))
            for title in ('Writer post', 'Another post'):
                stored = attachment_files.store_file(c, slide['name'], slide['buffer'])
                studio_save(c, 'daily_marketing', 'public_marketing', dict(
                    source='직접 작성', category='Daily English', title=title, content='Text.', published=True,
                    slides=[dict(id=stored, name=slide['name'])]))
            c.commit()
        def restore():
            with self.studio.db() as c:
                c.execute('UPDATE teacher_identity SET username=?,avatar=? WHERE id=1', before)
                c.commit()
        self.addCleanup(restore)
        for name, width, who in (('visitor', 390, {}), ('student', 320, dict(student_id='file_student')),
                                 ('student', 1280, dict(student_id='file_student')), ('teacher', 390, dict(teacher=True))):
            with self.subTest(who=name, width=width):
                page = self.open(width, '?page=daily-beatitudes', **who)
                page.evaluate("view('dailyBeatitudes')")
                card = page.locator('#dailyPosts .daily-post', has_text='Writer post')
                expect(card.locator('.post-slides-name>span')).to_have_text('Blissful')
                self.assertEqual(card.locator('.post-slides-face img').get_attribute('src'),
                                 photo if who else '/static/blissful-icon-192.png')
                expect(page.locator('#dailyBeatitudes h1')).to_have_text('Toofish')
                # A phone shows the studio's logo once, at the top.
                expect(page.locator('footer .footer-home-brand')).to_be_visible(visible=width > 600)
                toggle, box = page.get_by_role('button', name='게시글 검색'), page.locator('#dailySearch')
                expect(box).to_be_hidden()
                self.assertGreaterEqual(min(toggle.bounding_box()[k] for k in ('width', 'height')), 44)
                if name == 'student' and width == 320:
                    # A member's phone: the name stands between the studio's logo and the bell, and no title band.
                    brand = page.locator('#serviceHeaderBrand')
                    for phone in (320, 360, 375, 390, 412, 430, 480, 600):
                        page.set_viewport_size(dict(width=phone, height=800))
                        for target, service in (('myLessons', 'learning'), ('sevenBeatitudes', 'favbread'),
                                                ('neighborsPage', 'treedays'), ('dailyBeatitudes', 'toofish')):
                            page.evaluate('id=>view(id)', target)
                            expect(brand).to_have_attribute('data-service', service)
                            row = [page.locator(s).bounding_box() for s in ('#homeNav', '#serviceHeaderBrand', '#siteNoticeBell')]
                            self.assertGreaterEqual(row[1]['x'], row[0]['x'] + row[0]['width'], (phone, target))
                            self.assertLessEqual(row[1]['x'] + row[1]['width'], row[2]['x'] + 1, (phone, target))
                            # The mark and name fit together on a clear surface.
                            inside = brand.evaluate("e=>{const b=e.getBoundingClientRect();return [...e.children].filter(c=>c.tagName!=='SMALL'&&c.getClientRects().length).every(c=>{const r=c.getBoundingClientRect();return r.left>=b.left&&r.right<=b.right-4&&r.top>=b.top&&r.bottom<=b.bottom})}")
                            self.assertTrue(inside, (phone, target))
                            expect(brand).to_have_css('background-color', 'rgba(0, 0, 0, 0)')
                            if SHOTS:
                                page.screenshot(path=f'{SHOTS}/size-{phone}-{target}.png', clip=dict(x=0, y=0, width=phone, height=60))
                    page.set_viewport_size(dict(width=width, height=900))
                    # The header stays in reach while the list scrolls.
                    self.assertEqual(page.evaluate("getComputedStyle(document.querySelector('body>header')).position"), 'sticky')
                    # 나의 학습 is not written again under My Learning.
                    page.evaluate("view('myLessons')")
                    self.assertLessEqual(page.locator('#historyGreeting').bounding_box()['height'], 2)
                    page.evaluate("view('dailyBeatitudes')")
                    # One light row over the posts holds the caption and the search.
                    self.assertLessEqual(page.locator('#dailyBeatitudes h1').bounding_box()['height'], 2)
                    self.assertLessEqual(page.locator('#dailyBeatitudes>.hero').bounding_box()['height'], 48)
                    for target, label in (('myLessons', 'My Learning'), ('neighborsPage', 'Treedays'), ('sevenBeatitudes', 'Favbread'),
                                          ('student', None), ('dailyBeatitudes', 'Toofish')):
                        page.evaluate('id=>view(id)', target)
                        if label:
                            expect(brand.locator('span').first).to_have_text(label)
                            self.assertIn('Georgia', brand.locator('span').first.evaluate('e=>getComputedStyle(e).fontFamily'))
                            if label == 'My Learning':
                                expect(brand.locator('img')).to_be_hidden()
                            else:
                                expect(brand.locator('img')).to_have_attribute('src', f'/static/{label.lower()}-logo.svg')
                        else:
                            expect(brand).to_be_hidden()
                elif name == 'student':
                    # On a computer the menu itself names the open service, so no title band repeats it.
                    names = {'myLessons': '#studentNav', 'dailyBeatitudes': '#dailyNav', 'sevenBeatitudes': '#favbreadNav', 'neighborsPage': '#neighborsNav'}
                    for wide in (800, 900, 1280):
                        page.set_viewport_size(dict(width=wide, height=900))
                        for target, current in names.items():
                            page.evaluate('id=>view(id)', target)
                            page.wait_for_timeout(300)
                            row = [page.locator(s).bounding_box() for s in
                                   ('#homeNav', *names.values(), '#bookNav', '#siteNoticeBell', '#studioHeaderMenuToggle')]
                            for left, right in zip(row, row[1:]):
                                self.assertGreaterEqual(right['x'] + 1, left['x'] + left['width'], (wide, target))
                            self.assertGreaterEqual(min(b['width'] for b in row), 43, (wide, target))
                            for tab in names.values():
                                expect(page.locator(tab)).to_have_attribute('aria-current', 'page') if tab == current else \
                                    expect(page.locator(tab)).not_to_have_attribute('aria-current', 'page')
                                # Each service keeps its mark. Only the current name is underlined.
                                self.assertIn('Georgia', page.locator(tab + '>.header-menu-label').evaluate('e=>getComputedStyle(e).fontFamily'))
                                if tab != '#studentNav':
                                    expect(page.locator(tab + '>img')).to_be_visible()
                                expect(page.locator(tab)).to_have_css('background-color', 'rgba(0, 0, 0, 0)')
                                expect(page.locator(tab + '>.header-menu-label')).to_have_css(
                                    'text-decoration-line', 'underline' if tab == current else 'none')
                            if target == 'myLessons':
                                self.assertLessEqual(page.locator('#historyGreeting').bounding_box()['height'], 2)
                            expect(page.locator('#serviceHeaderBrand')).to_be_hidden()
                            self.fits(page)
                    # Between a phone and a computer the buttons show their marks only, so the title band returns.
                    page.set_viewport_size(dict(width=700, height=900))
                    page.evaluate("view('dailyBeatitudes')")
                    self.assertGreater(page.locator('#dailyBeatitudes h1').bounding_box()['height'], 20)
                    page.set_viewport_size(dict(width=1280, height=900))
                    self.assertLess(page.locator('#dailyBeatitudes h1').bounding_box()['height'], 3)
                elif not name.startswith('teacher') and width <= 600:
                    # A visitor's menu already names the open service, so the page does not name it again.
                    for target, tab, title in (('sevenBeatitudes', '#favbreadNav', '.community-page-heading'), ('dailyBeatitudes', '#dailyNav', 'h1')):
                        page.evaluate('id=>view(id)', target)
                        expect(page.locator(tab)).to_be_visible()
                        expect(page.locator(tab)).to_have_attribute('aria-current', 'page')
                        self.assertLessEqual(page.locator(f'#{target} {title}').first.bounding_box()['height'], 2)
                    # Members' gardens have no tab for a visitor, so that page keeps its own title.
                    page.evaluate("view('neighborsPage')")
                    self.assertGreater(page.locator('#neighborsPage h1').bounding_box()['height'], 20)
                    page.evaluate("view('dailyBeatitudes')")
                    self.assertLessEqual(page.locator('#dailyBeatitudes>.hero').bounding_box()['height'], 48)
                else:
                    # The name stays on one line and the search button at the right end of the title band.
                    self.assertLess(page.locator('#dailyBeatitudes h1>span').evaluate('e=>e.getClientRects().length'), 2)
                    ends = [page.locator(s).evaluate('e=>e.getBoundingClientRect().right') for s in ('#dailyBeatitudes>.hero', '#dailySearchToggle')]
                    self.assertLess(ends[0] - ends[1], 16)
                self.fits(page)
                self.shot(page, f'toofish-closed-{name}-{width}')
                if SHOTS:
                    page.evaluate('scrollTo(0,document.documentElement.scrollHeight)')
                    self.shot(page, f'toofish-foot-{name}-{width}')
                    page.evaluate('scrollTo(0,0)')
                toggle.click()
                expect(toggle).to_have_attribute('aria-expanded', 'true')
                expect(box).to_be_focused()
                box.fill('Another')
                expect(card).to_have_count(0)
                self.fits(page)
                self.shot(page, f'toofish-open-{name}-{width}')
                # A closed search never leaves the list quietly filtered.
                toggle.click()
                expect(box).to_be_hidden()
                expect(card).to_be_visible()
                self.assertEqual(self.errors, [])


if __name__ == '__main__':
    unittest.main()
