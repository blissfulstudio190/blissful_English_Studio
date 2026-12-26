"""Shadowing voices are fetched ahead, and a dictionary entry appears while it is written. Synthetic data only."""
import json
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

from playwright.sync_api import expect, sync_playwright
from werkzeug.serving import make_server

ENTRY = json.dumps(dict(kind='word', context_meaning='강둑', context_note='강 옆에 앉았다는 문장이에요.', senses=[
    dict(expression='bank', pronunciation='/bæŋk/', part_of_speech='명사', meaning=meaning, example='We sat on the bank.',
         example_translation='우리는 강둑에 앉았다.', fits_context=not i) for i, meaning in enumerate(('강둑, 둑', '은행'))]), ensure_ascii=False)
CUT = ENTRY.index('}') + 1  # The first sense is finished here.


class Provider:
    def __init__(self): self.more = threading.Event()
    def __enter__(self): return self
    def __exit__(self, *_): return False

    def __iter__(self):
        def line(event): return b'data: ' + json.dumps(event).encode() + b'\n'
        yield line(dict(type='response.output_text.delta', delta=ENTRY[:CUT]))
        self.more.wait(20)
        yield line(dict(type='response.completed', response=dict(status='completed', output=[
            dict(type='message', content=[dict(type='output_text', text=ENTRY)])])))


class BrowserFasterLearning(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        env = patch.dict(os.environ, {
            'BOOKING_DB': str(Path(cls.temp.name) / 'test.sqlite3'), 'PUBLIC_DEPLOYMENT': '0', 'STAGING_MODE': '0',
            'RENDER': 'false', 'REVIEW_MODE': '0', 'TOSS_CLIENT_KEY': '', 'TOSS_SECRET_KEY': '',
            'ADMIN_KEY': 'local-regression-only-password', 'DICTIONARY_AI_APPROVED': '1', 'OPENAI_API_KEY': 'fixture',
            'SESSION_SECRET': 'local-regression-only-session-secret-1234'})
        env.start()
        cls.addClassCleanup(env.stop)
        import app
        cls.studio = app
        with app.db() as c:
            c.execute('INSERT OR IGNORE INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                      ('fast', 'Sam', 'fast@example.invalid', '', 'unused', 1, 1, app.POLICY_VERSION))
        cls.server = make_server('127.0.0.1', 0, app.app, threaded=True)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.addClassCleanup(cls.server.shutdown)

    def open(self, pw, width=390):
        origin = f'http://127.0.0.1:{self.server.server_port}'
        cookie = self.studio.app.session_interface.get_signing_serializer(self.studio.app).dumps(
            dict(student_id='fast', student_version=0, review_scope=False))
        browser = pw.chromium.launch(args=['--autoplay-policy=no-user-gesture-required'])
        page = browser.new_page(viewport=dict(width=width, height=844), service_workers='block')
        page.context.add_cookies([dict(name=self.studio.app.config['SESSION_COOKIE_NAME'], value=cookie, url=origin)])
        page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin + '/') else r.abort())
        self.errors = []
        page.on('pageerror', lambda e: self.errors.append(str(e)))
        page.goto(origin + '/')
        page.wait_for_function('sessionReady&&!!student')
        return browser, page

    def test_shadowing_voice_is_ready_before_listen_is_pressed(self):
        import base64, io, wave
        out = io.BytesIO()
        with wave.open(out, 'wb') as audio:
            audio.setparams((1, 2, 24000, 0, 'NONE', 'not compressed'))
            audio.writeframes(bytes(24000 * 2 * 3))
        sound, texts, checks = base64.b64encode(out.getvalue()).decode(), [], []

        def voice(route):
            if route.request.method == 'GET':
                checks.append(1)
                return route.fulfill(json=dict(enabled=True))
            texts.append(route.request.post_data_json['text'])
            route.fulfill(json=dict(audio=sound, words=[dict(time=0, offset=0)], mime='audio/wav'))
        with sync_playwright() as pw:
            browser, page = self.open(pw)
            page.route('**/api/studio/tts', voice)
            text = ' '.join(f'Sentence number {n} gives the student something new to say.' for n in ('one', 'two', 'three', 'four', 'five', 'six', 'seven', 'eight'))
            page.evaluate("text=>{window.practice=()=>openPractice('Sample',text)}", text)
            # Without a remembered consent nothing is sent.
            page.evaluate('practice()')
            page.wait_for_timeout(400)
            self.assertEqual(texts, [])
            page.evaluate("()=>{StudioStudyNotices.remember('listening',studyNoticeOwner());activePractice.dispose();practice()}")
            page.wait_for_timeout(400)
            self.assertEqual(len(texts), 1)
            listen = page.locator('.learning-practice [data-speech-action="play"]').last
            listen.click()
            expect(page.locator('.learning-practice')).to_contain_text('일시정지')
            page.wait_for_timeout(300)
            # The played segment was not requested again, and only the next one follows.
            self.assertEqual(len(texts), 2)
            self.assertEqual(len(set(texts)), 2)
            self.assertTrue(text.startswith(texts[0]) and text[len(texts[0]):].strip().startswith(texts[1]))
            self.assertEqual(len(checks), 1)
            self.assertEqual(self.errors, [])
            browser.close()

    def test_reader_starts_with_a_short_part_and_keeps_ahead(self):
        texts = []

        def voice(route):
            if route.request.method == 'GET':
                return route.fulfill(json=dict(enabled=True))
            texts.append(route.request.post_data_json['text'])
            route.fulfill(json=dict(audio='', words=[], mime='audio/wav'))
        with sync_playwright() as pw:
            browser, page = self.open(pw)
            page.route('**/api/studio/tts', voice)
            text = ' '.join(f'Sentence number {n} gives the student something new to hear today.' for n in range(60))
            page.evaluate("text=>{StudioStudyNotices.remember('listening',studyNoticeOwner());openReadAloud('Sample',text)}", text)
            page.wait_for_timeout(400)
            # The short beginning is ready before play, and the parts still make up the whole text.
            self.assertEqual(len(texts), 1)
            self.assertLessEqual(len(texts[0]), 200)
            self.assertTrue(text.startswith(texts[0]))
            sizes = page.evaluate("text=>naturalSpeechSlices(text,200).map(p=>p.text.length)", text)
            self.assertLessEqual(sizes[1], 500)
            self.assertEqual(page.evaluate("text=>naturalSpeechSlices(text,200).map(p=>p.text).join(' ')", text), text)
            self.assertEqual(self.errors, [])
            browser.close()

    def test_dictionary_shows_the_first_meaning_while_the_rest_is_written(self):
        for width in (390, 1366):
            provider = Provider()
            with self.subTest(width=width), sync_playwright() as pw, \
                    patch('studio_ai_dictionary.urlopen', return_value=provider):
                browser, page = self.open(pw, width)
                page.evaluate("""()=>{StudioStudyNotices.remember('dictionary',studyNoticeOwner());
                    openStudioDictionary('bank')}""")
                panel = page.locator('.studio-dictionary')
                expect(panel.locator('.dictionary-meaning').first).to_have_text('강둑, 둑')
                expect(panel.locator('.dictionary-save').first).to_be_disabled()
                self.assertEqual(panel.locator('.dictionary-sense').count(), 1)
                before = panel.bounding_box()
                if os.environ.get('FAST_SHOT'):
                    page.screenshot(path=f"{os.environ['FAST_SHOT']}-{width}-writing.png")
                provider.more.set()
                expect(panel.locator('.dictionary-save').first).to_be_enabled()
                after = panel.bounding_box()
                if os.environ.get('FAST_SHOT'):
                    page.screenshot(path=f"{os.environ['FAST_SHOT']}-{width}-done.png")
                self.assertAlmostEqual(before['x'], after['x'], delta=1)
                self.assertAlmostEqual(before['y'], after['y'], delta=1)
                self.assertEqual(self.errors, [])
                browser.close()


if __name__ == '__main__':
    unittest.main()
