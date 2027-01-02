"""ES modules in real browsers: loaded only on demand, once, also inside the sandboxed sample page."""
import logging
import os
import re
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright


class ModuleLoading(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from werkzeug.serving import make_server
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        environment = patch.dict(os.environ, {
            'BOOKING_DB': str(Path(folder.name) / 'test.sqlite3'), 'PUBLIC_DEPLOYMENT': '0', 'STAGING_MODE': '0',
            'RENDER': 'false', 'REVIEW_MODE': '0', 'TOSS_CLIENT_KEY': '', 'TOSS_SECRET_KEY': '',
            'ADMIN_KEY': 'local-regression-only-password', 'SESSION_SECRET': 'local-regression-only-session-secret-1234'})
        environment.start()
        cls.addClassCleanup(environment.stop)
        import app as studio
        cls.studio = studio
        logging.getLogger('werkzeug').setLevel(logging.ERROR)
        server = make_server('127.0.0.1', 0, studio.app, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        cls.addClassCleanup(server.shutdown)
        cls.base = f'http://127.0.0.1:{server.server_port}'

    def each_screen(self, check):
        """Run one check on a desktop and a phone page in every engine of this run."""
        for engine in os.environ.get('STUDY_ENGINES', 'chromium').split(','):
            with sync_playwright() as playwright:
                chosen = getattr(playwright, engine)
                browser = chosen.launch(executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None) if engine == 'chromium' else chosen.launch()
                for width, height in ((1280, 900), (390, 844)):
                    with self.subTest(engine=engine, width=width):
                        context = browser.new_context(viewport=dict(width=width, height=height))
                        context.route('**/*', lambda route: route.continue_()
                                      if route.request.url.startswith((self.base, 'data:', 'blob:')) else route.abort())
                        page, problems, modules = context.new_page(), [], []
                        page.on('pageerror', lambda error: problems.append(str(error)))
                        page.on('response', lambda reply: modules.append((reply.status, urlsplit(reply.url).path.split('/', 3)[3]))
                                if '/studio-modules/' in reply.url else None)
                        check(page, modules)
                        self.assertEqual(problems, [])
                        context.close()
                browser.close()

    def until(self, page, condition):
        # The sandbox forbids evaluating text, so wait_for_function cannot be used there.
        for _ in range(100):
            if page.evaluate(f'()=>!!({condition})'):
                return
            time.sleep(.1)
        self.fail('Timed out: ' + condition)

    def test_the_sample_page_loads_the_exam_when_its_tab_opens(self):
        def check(page, modules):
            page.goto(self.base + '/explore?page=my-lessons')
            self.until(page, 'sessionReady&&window.studentJournal')
            self.assertEqual(modules, [])
            page.evaluate("activateMyLessonTab('speaking')")
            self.until(page, 'window.studioSpeakingSimulation')
            expect(page.locator('#speakingSetup')).to_be_visible()
            page.locator('[data-speaking-exam=toss]').click()
            expect(page.locator('[data-speaking-exam=toss]')).to_have_attribute('aria-pressed', 'true')
            page.evaluate("activateMyLessonTab('journey');activateMyLessonTab('speaking')")
            self.assertEqual(sorted(modules), [(200, 'speaking/' + name + '.mjs') for name in
                                               ('exam-data', 'index', 'question-bank', 'report-data', 'simulation')])
        self.each_screen(check)

    def test_the_question_bank_page_runs_on_the_same_catalog(self):
        client = self.studio.app.test_client()
        with client.session_transaction() as session:
            session['teacher'] = True
        cookie = client.get_cookie(self.studio.app.config['SESSION_COOKIE_NAME'])
        def check(page, modules):
            page.context.add_cookies([dict(name=cookie.key, value=cookie.value, url=self.base)])
            page.goto(self.base + '/admin/question-bank')
            expect(page.locator('#count')).to_have_text(re.compile(r'^(\d{4}) / \1$'))
            page.locator('#search').fill('toss:read:0#0')
            expect(page.locator('#title')).to_contain_text('toss:read:0#0')
            self.assertEqual(sorted(name for _, name in modules),
                             ['speaking/exam-data.mjs', 'speaking/question-bank.mjs', 'speaking/question-editor.mjs'])
        self.each_screen(check)


if __name__ == '__main__':
    unittest.main()
