"""My Notebook notes in the real app with a disposable database and synthetic data."""
import base64
import json
import os
import tempfile
import threading
import time
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

SHOTS = os.environ.get('NOTES_SHOTS')


class NotesBrowser(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {
            'BOOKING_DB': str(Path(cls.temp.name) / 'notes.sqlite3'), 'PUBLIC_DEPLOYMENT': '0', 'STAGING_MODE': '0',
            'RENDER': 'false', 'REVIEW_MODE': '0', 'TOSS_CLIENT_KEY': '', 'TOSS_SECRET_KEY': '',
            'ADMIN_KEY': 'local-regression-only-password', 'SESSION_SECRET': 'local-regression-only-session-secret-1234'})
        cls.env.start()
        import app as studio
        from werkzeug.serving import make_server
        cls.studio = studio
        with studio.db() as c:
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                      ('note_student', 'Note Example', 'note@example.invalid', '', studio.password_hash('Synthetic-notes-84!'), time.time(), 1, studio.POLICY_VERSION))
            studio.studio_save(c, 'note', 'note_student', dict(title='Travel English', text='Could you tell me how to get there?', hw_today='Write three questions.', lesson_date='2026-12-22'), 'note-lesson')
            studio.studio_save(c, 'lesson_material', 'note_student', dict(title='Phrasal Verbs', text='', attachment=dict(name='phrasal.pdf', data=base64.b64encode(b'%PDF-1.4').decode())), 'note-material')
        cls.server = make_server('127.0.0.1', 0, studio.app, threaded=True)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.url = f'http://127.0.0.1:{cls.server.server_port}/'
        cls.pw = sync_playwright().start()
        channel = {} if Path(cls.pw.chromium.executable_path).exists() else dict(channel='chrome')
        cls.browser = cls.pw.chromium.launch(headless=True, **channel)

    @classmethod
    def tearDownClass(cls):
        cls.browser.close()
        cls.pw.stop()
        cls.server.shutdown()
        cls.env.stop()
        cls.temp.cleanup()

    def setUp(self):
        with self.studio.db() as c:
            if c.execute("SELECT 1 FROM sqlite_master WHERE name='student_notes'").fetchone():
                c.execute('DELETE FROM student_notes')
                c.execute('DELETE FROM student_note_folders')
                c.execute('DELETE FROM student_note_setup')
                c.commit()

    def open(self, width=1280, height=900, **options):
        # One sign-in is reused, so the suite never reaches the login attempt limit.
        if not hasattr(type(self), 'state'):
            first = self.browser.new_context()
            login = first.request.post(self.url + 'api/student/login', data=dict(email='note@example.invalid', password='Synthetic-notes-84!'), headers={'X-Booking-Request': '1'})
            self.assertEqual(login.status, 200, login.text())
            type(self).state = first.storage_state()
            first.close()
        context = self.browser.new_context(viewport=dict(width=width, height=height), service_workers='block', reduced_motion='reduce', storage_state=self.state, **options)
        self.addCleanup(context.close)
        page = context.new_page()
        self.errors = []
        page.on('pageerror', lambda e: self.errors.append(str(e)))
        self.confirms = []
        page.on('dialog', lambda d: (self.confirms.append(d.message), d.accept()))
        page.goto(self.url + '?page=learning&tab=vocab')
        page.wait_for_function("typeof sessionReady!=='undefined'&&sessionReady&&!!student&&!!window.studentJournal")
        page.evaluate("view('myLessons',false,{learningTab:'vocab'})")
        expect(page.locator('#studentNotesCard')).to_be_visible()
        expect(page.locator('.student-note-folders button', has_text='문법')).to_be_visible()
        return page

    def shot(self, page, name):
        if SHOTS:
            page.screenshot(path=f'{SHOTS}/{name}.png', full_page=False)

    def stored(self):
        with self.studio.db() as c:
            return [dict(r) for r in c.execute('SELECT * FROM student_notes ORDER BY created')]

    def editor(self, page):
        return page.locator('#studentNoteForm .rich-editor')

    def fits(self, page):
        self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'))
        outside = page.locator('#studentNotesCard :is(button,select,input,a):visible').evaluate_all(
            """els=>els.filter(e=>!e.closest('.rich-tools-row,.student-note-folders')).map(e=>[e.textContent||e.placeholder,e.getBoundingClientRect()])
              .filter(([,r])=>r.left<-1||r.right>innerWidth+1||r.height<43.5).map(([t,r])=>[t,r.left,r.right,r.height])""")
        self.assertEqual(outside, [])

    def test_untitled_note_autosaves_and_survives_navigation(self):
        page = self.open()
        page.get_by_role('button', name='새 노트').click()
        self.editor(page).press_sequentially('It depends on the situation.')
        expect(page.locator('.student-note-status')).to_have_text('저장됨')
        self.assertEqual([n['text'] for n in self.stored()], ['It depends on the situation.'])
        # Leave before the delay ends. The words are still sent and the editor keeps them.
        self.editor(page).press_sequentially(' More')
        page.evaluate("view('student')")
        page.wait_for_function("!document.querySelector('#student').classList.contains('hidden')")
        for _ in range(40):
            if self.stored()[0]['text'].endswith('More'):
                break
            page.wait_for_timeout(100)
        self.assertTrue(self.stored()[0]['text'].endswith('More'))
        page.evaluate("view('myLessons',false,{learningTab:'vocab'})")
        expect(self.editor(page)).to_contain_text('More')
        page.reload()
        page.wait_for_function("typeof sessionReady!=='undefined'&&sessionReady&&!!student&&!!window.studentJournal")
        page.locator('.student-note-open').click()
        expect(self.editor(page)).to_contain_text('More')
        self.assertEqual((self.errors, self.confirms), ([], []))

    def test_formatting_list_table_and_photo_round_trip(self):
        page = self.open()
        page.get_by_role('button', name='새 노트').click()
        ed = self.editor(page)
        ed.press_sequentially('Bold ')
        page.locator('#studentNoteForm [aria-label="글머리표"]').click()
        # The caret stays after the existing words when a line becomes a list.
        page.keyboard.type('Read')
        expect(ed.locator('li').first).to_have_text('Bold Read')
        ed.press('Enter')
        ed.press_sequentially('Write')
        ed.press('Control+End')
        ed.press('Enter')
        ed.press('Enter')
        page.locator('#studentNoteForm [aria-label="표 넣기"]').click()
        expect(ed.locator('td')).to_have_count(9)
        ed.locator('td').first.click()
        page.keyboard.type('Word')
        page.keyboard.press('Tab')
        page.keyboard.type('뜻')
        page.locator('.student-note-table-tools').get_by_role('button', name='행 추가').click()
        expect(ed.locator('tr')).to_have_count(4)
        from PIL import Image
        photo = BytesIO()
        Image.effect_noise((2400, 1800), 90).convert('RGB').save(photo, format='JPEG', quality=95)
        self.assertGreater(len(photo.getvalue()), 650000)
        page.locator('#studentNoteForm input[type=file][accept="image/*"]').set_input_files(dict(name='p.jpg', mimeType='image/jpeg', buffer=photo.getvalue()))
        expect(ed.locator('img')).to_have_count(1)
        page.wait_for_timeout(400)
        expect(page.locator('.student-note-status')).to_have_text('저장됨', timeout=10000)
        page.get_by_role('button', name='노트 목록').click()
        page.locator('.student-note-open').click()
        for selector, count in (('td', 12), ('li', 2), ('img', 1)):
            expect(ed.locator(selector)).to_have_count(count)
        expect(ed.locator('td').nth(1)).to_have_text('뜻')
        # Opening an unchanged note does not write it again.
        revision = self.stored()[0]['revision']
        page.wait_for_timeout(1500)
        self.assertEqual(self.stored()[0]['revision'], revision)
        self.assertEqual(self.errors, [])

    def test_folders_search_favorite_import_files_and_sharing(self):
        page = self.open()
        page.locator('.student-note-folders button', has_text='문법').click()
        page.get_by_role('button', name='새 노트').click()
        page.get_by_label('노트 제목').fill('Grammar Notes')
        self.editor(page).press_sequentially('Present perfect vs. past simple')
        expect(page.locator('.student-note-status')).to_have_text('저장됨')
        page.get_by_role('button', name='자료 가져오기').click()
        page.locator('.student-note-source', has_text='Travel English').get_by_role('button').click()
        expect(self.editor(page)).to_contain_text('Write three questions.')
        page.locator('.student-note-kinds').get_by_role('button', name='수업 자료').click()
        page.locator('.student-note-source', has_text='Phrasal').get_by_role('button').click()
        expect(page.locator('.student-note-file')).to_contain_text('phrasal.pdf')
        page.locator('input[aria-label="문서 선택"]').set_input_files([dict(name=n, mimeType='text/plain', buffer=b'Hello') for n in ('handout.txt', 'extra.txt')])
        expect(page.locator('.student-note-file')).to_have_count(3)
        page.locator('.student-note-panel').get_by_role('button', name='닫기').click()
        page.locator('.student-note-head .student-note-star').click()
        expect(page.locator('.student-note-head .student-note-star')).to_have_attribute('aria-pressed', 'true')
        self.assertEqual(self.stored()[0]['visibility'], 'private')
        page.get_by_label('노트 공개 범위').select_option('teacher')
        expect(page.locator('.student-note-status')).to_have_text('스튜디오와 공유했어요.')
        expect(page.locator('.student-note-status')).to_be_visible()
        self.assertEqual(self.stored()[0]['visibility'], 'teacher')
        page.get_by_role('button', name='노트 목록').click()
        expect(page.locator('.student-note-meta')).to_contain_text('문법')
        page.locator('.student-note-folders button', has_text='즐겨찾기').click()
        expect(page.locator('.student-note-row')).to_have_count(1)
        page.locator('.student-note-folders button', has_text='전체').click()
        page.get_by_label('노트 검색').fill('nothing here')
        expect(page.locator('.student-note-list')).to_contain_text('검색 결과가 없어요.')
        page.get_by_label('노트 검색').fill('perfect')
        expect(page.locator('.student-note-row')).to_have_count(1)
        page.get_by_role('button', name='새 폴더').click()
        page.locator('.student-note-folder-form input').fill('여행')
        page.locator('.student-note-folder-form').get_by_role('button', name='저장').click()
        expect(page.locator('.student-note-folders button', has_text='여행')).to_have_attribute('aria-pressed', 'true')
        self.assertEqual(self.errors, [])
        # The teacher reads the shared copy from the student page.
        teacher = self.browser.new_context()
        self.addCleanup(teacher.close)
        teacher.request.post(self.url + 'api/admin/login', data=dict(password='local-regression-only-password'), headers={'X-Booking-Request': '1'})
        view = teacher.new_page()
        view.goto(self.url)
        view.wait_for_function("typeof studioSharedNotes==='function'&&typeof sessionReady!=='undefined'&&sessionReady&&!!admin")
        view.evaluate("document.querySelector('main').append(studioSharedNotes('note_student'))")
        view.locator('.student-shared-notes > summary').last.evaluate('e=>e.click()')
        view.locator('.student-shared-row .student-note-open').last.evaluate('e=>e.click()')
        expect(view.locator('.student-shared-note')).to_contain_text('Present perfect')

    def test_edited_lesson_opens_from_the_notebook_and_stays_one_record(self):
        def cleanup():
            with self.studio.db() as c:
                c.execute("DELETE FROM studio_items WHERE owner='note_student' AND kind='student_lesson_note_edit'")
                c.commit()
        self.addCleanup(cleanup)
        page = self.open(390, 844)
        folder = page.locator('.student-note-folders button', has_text='수업 필기')
        folder.click()
        expect(page.locator('.student-note-list')).to_contain_text('이 폴더에 노트가 없어요.')
        expect(page.get_by_role('button', name='폴더 삭제')).to_have_count(0)
        page.evaluate("showLessonNote('','',{noteId:'note-lesson'})")
        page.get_by_role('button', name='일지 수정하기').click()
        page.locator('.lesson-edit-form textarea[name=text]').fill('My own version')
        page.get_by_role('button', name='내 수정본 저장').click()
        expect(page.locator('.student-lesson-edit')).to_contain_text('내 수정본을 따로 저장했어요.')
        page.evaluate("view('myLessons',false,{learningTab:'vocab'})")
        row = page.locator('.student-note-row', has_text='My own version')
        expect(row).to_contain_text('Lesson Notes')
        self.shot(page, 'lessons-390')
        row.locator('.student-note-open').click()
        expect(page.locator('.student-lesson-edit')).to_be_in_viewport()
        page.get_by_role('button', name='이어서 수정하기').click()
        page.locator('.lesson-edit-form textarea[name=text]').fill('Changed in one place')
        page.get_by_role('button', name='내 수정본 저장').click()
        expect(page.locator('.lesson-edit-form')).to_have_count(0)
        self.shot(page, 'lesson-edit-390')
        page.locator('#noteClose').click()
        expect(page.locator('.student-note-row', has_text='Changed in one place')).to_be_visible()
        self.assertEqual((self.stored(), self.errors), ([], []))

    def test_conflict_keeps_both_versions(self):
        page = self.open()
        page.get_by_role('button', name='새 노트').click()
        self.editor(page).press_sequentially('Mine')
        expect(page.locator('.student-note-status')).to_have_text('저장됨')
        with self.studio.db() as c:
            c.execute("UPDATE student_notes SET text='Other tab',rich='Other tab',revision=revision+1")
            c.commit()
        self.editor(page).press_sequentially(' again')
        page.get_by_role('button', name='내 내용을 새 노트로 저장').click()
        expect(page.locator('.student-note-status')).to_have_text('저장됨')
        self.assertEqual(sorted(n['text'] for n in self.stored()), ['Mine again', 'Other tab'])

    def test_offline_edits_are_kept_and_retried(self):
        page = self.open()
        page.get_by_role('button', name='새 노트').click()
        self.editor(page).press_sequentially('Kept')
        # Automatic saving stays out of sight; a failure is still shown.
        status = page.locator('.student-note-status')
        expect(status).to_have_text('저장됨')
        expect(status).to_be_hidden()
        held = []
        page.route('**/api/student/notes', lambda r: held.append(r))
        self.editor(page).press_sequentially(' words')
        expect(status).to_have_text('저장 중…')
        expect(status).to_be_hidden()
        held[0].continue_()
        page.unroute('**/api/student/notes')
        expect(status).to_have_text('저장됨')
        page.route('**/api/student/notes', lambda r: r.abort())
        self.editor(page).press_sequentially(' safely')
        retry = page.get_by_role('button', name='다시 저장')
        expect(retry).to_be_visible(timeout=10000)
        expect(status).to_be_visible()
        page.unroute('**/api/student/notes')
        retry.click()
        expect(status).to_have_text('저장됨')
        expect(status).to_be_hidden()
        self.assertEqual(self.stored()[0]['text'], 'Kept words safely')

    def test_players_dictionary_fullscreen_and_print(self):
        page = self.open()
        page.get_by_role('button', name='새 노트').click()
        self.editor(page).press_sequentially('It depends on the situation.')
        expect(page.locator('.student-note-status')).to_have_text('저장됨')
        players = page.locator('.student-note-player')
        players.locator('.student-note-listen button').first.click()
        expect(players.locator('.reader-panel')).to_be_visible()
        self.shot(page, 'reader')
        players.locator('.study-shadow-toggle').click()
        expect(players.locator('.diary-record-icon')).to_be_visible()
        # Editing stops the player so it never reads old words.
        self.editor(page).press_sequentially(' Ok')
        expect(players.locator('.inline-study')).to_have_count(0)
        self.editor(page).evaluate("""e=>{const t=document.createTreeWalker(e,4).nextNode(),r=document.createRange();r.setStart(t,3);r.setEnd(t,10);const s=getSelection();s.removeAllRanges();s.addRange(r)}""")
        tools = page.locator('#studentNoteForm .notebook-selection-tools')
        expect(tools).to_be_visible()
        tools.get_by_role('button', name='단어장에 추가').click()
        dialog = page.locator('.notebook-save-dialog')
        expect(dialog.locator('input[name=expression]')).to_have_value('depends')
        dialog.get_by_role('button', name='저장', exact=True).click()
        with self.studio.db() as c:
            for _ in range(30):
                row = c.execute("SELECT payload FROM studio_items WHERE kind='vocab' AND owner='note_student'").fetchone()
                if row:
                    break
                page.wait_for_timeout(100)
        self.assertEqual(json.loads(row['payload'])['source_kind'], 'my_note')
        expect(dialog).to_have_count(0)
        full = page.locator('#studentNoteForm [data-rich-writing-focus]')
        full.click()
        self.assertTrue(page.evaluate("document.querySelector('#studentNoteForm').getBoundingClientRect().height>=innerHeight-1"))
        self.shot(page, 'fullscreen')
        page.keyboard.press('Escape')
        page.evaluate("window.print=()=>{window.printed=[document.title,document.querySelector('#printReceipt').innerText,document.body.className]}")
        page.get_by_role('button', name='노트 메뉴').click()
        page.get_by_role('button', name='PDF 저장').click()
        title, text, cls = page.evaluate('window.printed')
        self.assertIn('It depends', title)
        self.assertIn('It depends on the situation.', text)
        self.assertIn('printing-receipt', cls)
        self.assertEqual(self.errors, [])

    def test_shared_ai_dictionary_reads_the_note_sentence_and_saves_vocabulary(self):
        with patch.dict(os.environ, {'DICTIONARY_AI_APPROVED': '1', 'OPENAI_API_KEY': 'test-only'}):
            page = self.open()
            sent = []
            answer = dict(context_meaning='~에 달려 있다', context_note='', saved=[], senses=[dict(
                expression='depend', pronunciation='/dɪˈpɛnd/', part_of_speech='동사', meaning='~에 달려 있다',
                example='It depends on the weather.', example_translation='날씨에 따라 달라요.', fits_context=True)])

            def lookup(route):
                if route.request.method != 'POST':
                    return route.fulfill(json=dict(enabled=True, folders=[]))
                sent.append(route.request.post_data_json)
                return route.fulfill(json=answer)
            page.route('**/api/learning/dictionary', lookup)
            page.get_by_role('button', name='새 노트').click()
            self.editor(page).press_sequentially('Hello. It depends on you. Bye.')
            expect(page.locator('.student-note-status')).to_have_text('저장됨')
            self.editor(page).evaluate("""e=>{const t=document.createTreeWalker(e,4).nextNode(),r=document.createRange();r.setStart(t,10);r.setEnd(t,17);const s=getSelection();s.removeAllRanges();s.addRange(r)}""")
            page.locator('#studentNoteForm .notebook-selection-tools').get_by_role('button', name='사전', exact=True).click()
            page.get_by_role('button', name='동의하고 찾기').click()
            popup = page.locator('.studio-dictionary')
            expect(popup.locator('.dictionary-context')).to_contain_text('달려 있다')
            self.assertEqual((sent[0]['text'], sent[0]['sentence']), ('depends', 'It depends on you.'))
            self.shot(page, 'ai')
            popup.locator('.dictionary-save').click()
            expect(popup).to_have_count(0)
            expect(page.locator('#guestLoginNotice')).to_have_text('단어장에 추가되었습니다')
            with self.studio.db() as c:
                saved = json.loads(c.execute("""SELECT payload FROM studio_items WHERE kind='vocab' AND owner='note_student'
                    AND json_extract(payload,'$.expression')='depend'""").fetchone()['payload'])
            self.assertEqual((saved['source_kind'], saved['source_sentence']), ('my_note', 'It depends on you.'))
            self.assertEqual(self.errors, [])

    def test_layout_on_phone_tablet_and_desktop(self):
        for width, height in ((360, 740), (390, 844), (820, 1100), (844, 390), (1440, 900)):
            with self.subTest(width=width):
                self.setUp()
                page = self.open(width, height)
                samples = [('Useful English Expressions', 'It depends on the situation.\nThat makes sense.', '영어 표현'),
                           ('Grammar Notes', 'Present perfect vs. past simple', '문법'), ('', '오늘 배운 표현 정리', '수업 필기')]
                for title, text, folder in samples:
                    page.evaluate("""async([title,text,folder])=>{const d=await studioJsonRequest('student/notes');
                      const id=Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
                      await studioJsonRequest('student/notes',{action:'save',id,revision:0,title,text,rich:text,folder:d.folders.find(f=>f.name===folder).id})}""", [title, text, folder])
                page.evaluate('studioNotes.enter()')
                expect(page.locator('.student-note-row')).to_have_count(3)
                self.fits(page)
                page.locator('#notesPanel').scroll_into_view_if_needed()
                self.shot(page, f'list-{width}')
                page.locator('.student-note-open').first.click()
                ed = self.editor(page)
                ed.click()
                ed.press('Control+End')
                ed.press('Enter')
                page.keyboard.type('It depends on the situation.')
                page.keyboard.press('Enter')
                page.keyboard.type('Record my answer')
                expect(page.locator('.student-note-status')).to_have_text('저장됨')
                self.fits(page)
                labels = page.locator('.student-note-player .source-study-actions>button').evaluate_all('b=>b.map(e=>[e.offsetWidth>60,e.scrollWidth<=e.clientWidth+1])')
                self.assertEqual(labels, [[True, True]] * 2)
                small = width <= 600 or height <= 520
                expect(page.locator('#myLessonTabs')).to_be_visible(visible=not small)
                tools = page.locator('#studentNoteForm .rich-tools')
                everything = page.locator('#studentNoteForm [aria-label="표 넣기"]')
                self.shot(page, f'editor-{width}')
                if small:
                    # One row stays inside the screen; Aa opens the other tools without losing the caret.
                    box = tools.bounding_box()
                    self.assertLess(box['height'], 60)
                    self.assertLessEqual(box['y'] + box['height'], height + 1)
                    expect(everything).to_be_hidden()
                    expect(page.locator('#studentNoteForm [data-rich-color=foreColor]')).to_be_visible()
                    page.get_by_role('button', name='글자와 목록 도구').click()
                    expect(everything).to_be_visible()
                    page.keyboard.type('!')
                    expect(ed).to_contain_text('Record my answer!')
                    self.shot(page, f'tools-{width}')
                else:
                    expect(everything).to_be_visible()
                page.get_by_role('button', name='노트 메뉴').click()
                expect(page.get_by_role('button', name='노트 삭제')).to_be_visible()
                self.shot(page, f'menu-{width}')
                page.keyboard.press('Escape')
                page.get_by_role('button', name='노트 목록').click()
                expect(page.locator('#myLessonTabs')).to_be_visible()
                self.assertEqual(self.errors, [])


if __name__ == '__main__':
    unittest.main()
