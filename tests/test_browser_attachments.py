"""Several files in the real app: teacher forms, the student's view and the student's own title."""
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright

SHOTS = os.environ.get('ATTACHMENT_SHOTS')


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

    def open(self, width=1280, **identity):
        client = self.studio.app.test_client()
        with client.session_transaction() as session:
            session.update(identity)
        cookie = client.get_cookie('session') or next(iter(client._cookies.values()))
        context = self.browser.new_context(viewport=dict(width=width, height=900), service_workers='block', reduced_motion='reduce')
        self.addCleanup(context.close)
        context.add_cookies([dict(name=cookie.key, value=cookie.value, url=self.url)])
        page = context.new_page()
        page.set_default_timeout(8000)
        self.errors = []
        page.on('pageerror', lambda e: self.errors.append(str(e)))
        page.on('dialog', lambda d: d.accept())
        page.goto(self.url)
        page.wait_for_function("typeof sessionReady!=='undefined'&&sessionReady&&(admin||!!student)")
        return page

    def shot(self, page, name):
        if SHOTS:
            page.screenshot(path=f'{SHOTS}/{name}.png')

    def fits(self, page):
        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 1)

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
        teacher.get_by_role('button', name='Edit · 수정').click()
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


if __name__ == '__main__':
    unittest.main()
