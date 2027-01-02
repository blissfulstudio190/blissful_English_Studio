"""A diary correction appears while the provider is still writing it. Synthetic data only."""
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

CORRECTED = 'I went to the park.\nIt was fun.'
TEXT = json.dumps({'corrected': CORRECTED, 'feedback': '[필수 교정] go → went\n지난 일은 went로 써요.'}, ensure_ascii=False)


class Provider:
    """An event stream that stops after the first words until the test lets it continue."""
    def __init__(self, broken=False):
        self.broken, self.more = broken, threading.Event()

    def __enter__(self): return self
    def __exit__(self, *_): return False

    def __iter__(self):
        def line(event): return b'data: ' + json.dumps(event).encode() + b'\n'
        for piece in (TEXT[:15], TEXT[15:24]):
            yield line({'type': 'response.output_text.delta', 'delta': piece})
        self.more.wait(20)
        if self.broken:
            return
        yield line({'type': 'response.output_text.delta', 'delta': TEXT[24:]})
        yield line({'type': 'response.completed', 'response': {'status': 'completed', 'output': [
            {'type': 'message', 'content': [{'type': 'output_text', 'text': TEXT}]}]}})


class BrowserLiveCorrection(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        env = patch.dict(os.environ, {
            'BOOKING_DB': str(Path(cls.temp.name) / 'test.sqlite3'), 'PUBLIC_DEPLOYMENT': '0', 'STAGING_MODE': '0',
            'RENDER': 'false', 'REVIEW_MODE': '0', 'TOSS_CLIENT_KEY': '', 'TOSS_SECRET_KEY': '',
            'ADMIN_KEY': 'local-regression-only-password', 'DIARY_AI_APPROVED': '1', 'OPENAI_API_KEY': 'fixture',
            'SESSION_SECRET': 'local-regression-only-session-secret-1234'})
        env.start()
        cls.addClassCleanup(env.stop)
        import app
        cls.studio = app
        with app.db() as c:
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                      ('live', 'Sam', 'live@example.invalid', '', 'unused', 1, 1, app.POLICY_VERSION))
        cls.server = make_server('127.0.0.1', 0, app.app, threaded=True)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.shutdown)

    def test_text_grows_then_the_finished_correction_replaces_it(self):
        origin = f'http://127.0.0.1:{self.server.server_port}'
        cookie = self.studio.app.session_interface.get_signing_serializer(self.studio.app).dumps(
            dict(student_id='live', student_version=0, review_scope=False))
        providers = [Provider(broken=True), Provider()]
        answers = iter(providers)
        with patch('studio_writing_correction.urlopen', side_effect=lambda req, timeout: next(answers)), \
                sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page(viewport=dict(width=390, height=844), service_workers='block')
            page.context.add_cookies([dict(name=self.studio.app.config['SESSION_COOKIE_NAME'], value=cookie, url=origin)])
            page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin + '/') else r.abort())
            errors = []
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto(origin + '/?page=my-journal')
            page.wait_for_function('!!window.studentJournal&&sessionReady')
            page.evaluate("view('studentJournalPage',false,{journalPane:'new'})")
            page.locator('.diary-rich-editor').first.fill('I go to the park. It was fun.')
            live, status = page.locator('.journal-live-correction'), page.locator('.diary-save-status')
            page.get_by_role('button', name='AI 다듬기', exact=True).click()
            page.get_by_role('button', name='동의하기', exact=True).click()
            # A broken stream removes the unfinished text and keeps the writing.
            expect(live.locator('div')).to_have_text('I went to')
            providers[0].more.set()
            expect(status).to_contain_text('사용 횟수는 차감되지 않았습니다')
            expect(live).to_have_count(0)
            expect(page.locator('.diary-rich-editor').first).to_have_text('I go to the park. It was fun.')
            page.get_by_role('button', name='AI 다듬기', exact=True).click()
            again = page.get_by_role('button', name='동의하기', exact=True)
            if again.count():
                again.click()
            expect(live.locator('div')).to_have_text('I went to')
            for width in (320, 390, 1366):
                page.set_viewport_size(dict(width=width, height=844))
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'), width)
            if os.environ.get('LIVE_SHOT'):
                page.set_viewport_size(dict(width=390, height=844))
                live.scroll_into_view_if_needed()
                page.screenshot(path=os.environ['LIVE_SHOT'])
            providers[1].more.set()
            expect(status).to_have_text('글을 다듬었어요.')
            expect(live).to_have_count(0)
            expect(page.locator('.journal-comparison')).to_be_visible()
            self.assertEqual(errors, [])
        with self.studio.db() as c:
            self.assertEqual(c.execute("SELECT corrected FROM private_diary WHERE owner='live'").fetchone()[0], CORRECTED)


if __name__ == '__main__':
    unittest.main()
