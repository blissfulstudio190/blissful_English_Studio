"""Name-only mock exam links: access limits, expiry, teacher results and the real guest screen.

Uses a disposable database and synthetic recordings; no provider is called."""
import base64
from datetime import datetime, timedelta
import importlib.util
import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

HEADERS = {'X-Booking-Request': '1'}
AUDIO = base64.b64encode(b'\x1aE\xdf\xa3' + b'0' * 40).decode()


def attempt(owner, key='sample-take-1'):
    task = dict(id='toss:read:0#0', task='Read aloud', recorded=True, assessed=False, issues=[], grammar=[], level=0)
    return dict(action='save', account=owner, attempt=key, exam='toss', mode='practice', goal='150', tasks=[task],
                band='', seconds=20, samples=0, words=0, distinct=0, fillers=0, wpm=0, pauses=0, audioSamples=0,
                archive=True, answers=[dict(id=task['id'], question='Read this.', transcript='My answer.',
                                            audio=AUDIO, mime='audio/webm')])


class MockExams(unittest.TestCase):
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
        import app as studio
        import studio_mock_guests as guests
        import studio_mock_limits as limits
        cls.studio, cls.guests, cls.limits = studio, guests, limits
        studio.app.config.update(TESTING=True)

    def setUp(self):
        self.studio.settings.ATTEMPTS.clear()
        self.at(datetime(2026, 12, 26, 12, tzinfo=self.studio.KST))
        with self.studio.db() as c:
            for table in ('students', 'speaking_results', 'speaking_answers', 'speaking_ai_daily', 'tts_usage'):
                if c.execute('SELECT 1 FROM sqlite_master WHERE name=?', (table,)).fetchone():
                    c.execute('DELETE FROM ' + table)
            c.execute("INSERT INTO students(id,name,email,password_hash,created,verified) VALUES('member','Member','m@example.invalid','x',1,1)")

    def at(self, moment):
        if hasattr(self, 'clock'):
            self.clock.stop()
        self.clock = patch.object(self.studio.context, 'now', lambda: moment)
        self.clock.start()
        self.addCleanup(self.clock.stop)

    def start(self, exam='toss', name='홍길동', consent=True, client=None):
        client = client or self.studio.app.test_client()
        response = client.post(f'/api/mock/{exam}/start', json=dict(name=name, consent=consent), headers=HEADERS)
        return client, response

    def owner(self):
        with self.studio.db() as c:
            return c.execute("SELECT id FROM students WHERE id LIKE 'mockguest_%' ORDER BY created DESC").fetchone()[0]

    def signed(self, **session):
        client = self.studio.app.test_client()
        with client.session_transaction() as current:
            current.update(session)
        return client

    def test_a_name_creates_one_student_for_both_links(self):
        client, response = self.start(name='  홍  길동 ')
        self.assertEqual(response.status_code, 200)
        for exam in ('toss', 'opic'):
            page = client.get('/mock/' + exam)
            self.assertEqual(page.status_code, 200)
            self.assertIn('window.studioMockExam=', page.text)
            self.assertIn('no-store', page.headers['Cache-Control'])
            self.assertIn('noindex', page.headers['X-Robots-Tag'])
        roster = self.signed(teacher=True).get('/api/studio/workspace').json['students']
        guest = next(s for s in roster if s['id'] == self.owner())
        self.assertEqual((guest['name'], guest['email']), ('홍 길동', ''))
        self.assertEqual(sum(s['id'].startswith('mockguest_') for s in roster), 1)
        with self.studio.db() as c:
            self.assertTrue(c.execute("SELECT 1 FROM teacher_notice_events"
                                      " WHERE kind='signup' AND owner=?",
                                      (guest['id'],)).fetchone())

    def test_name_and_consent_are_required(self):
        self.assertEqual(self.start(name='  ')[1].status_code, 400)
        self.assertEqual(self.start(name='가' * 41)[1].status_code, 400)
        self.assertEqual(self.start(consent=False)[1].status_code, 403)
        self.assertEqual(self.start(name='<b>Lee</b>')[1].status_code, 200)

    def test_displayed_name_is_escaped(self):
        client, _ = self.start(name='<img src=x>')
        page = client.get('/mock/toss').text
        self.assertNotIn('<img src=x>', page)
        self.assertIn('&lt;img src=x&gt;', page)

    def test_links_close_at_korean_midnight_with_time_to_finish(self):
        client, _ = self.start()
        for exam, day in (('toss', 28), ('opic', 31)):
            deadline = datetime(2026, 12, day, tzinfo=self.studio.KST)
            self.at(deadline - timedelta(seconds=1))
            self.assertEqual(client.get('/mock/' + exam).status_code, 200)
            self.at(deadline)
            self.assertEqual(client.get('/mock/' + exam).status_code, 410)
            self.assertEqual(self.start(exam)[1].status_code, 410)
        self.at(deadline + timedelta(hours=2))
        self.assertEqual(client.get('/api/studio/speaking-results').status_code, 200)
        self.at(deadline + timedelta(hours=3))
        self.assertEqual(client.get('/api/studio/speaking-results').status_code, 403)

    def test_guest_is_only_a_student_on_exam_routes(self):
        client, _ = self.start()
        self.assertEqual(client.get('/api/studio/speaking-results').json['account'], self.owner())
        self.assertEqual(client.get('/api/studio/tts').status_code, 200)
        self.assertIsNone(client.get('/api/student/me').json['student'])
        for path in ('student/passes', 'student/history', 'studio/workspace', 'studio/materials',
                     'studio/pronunciation', 'learning/overview'):
            self.assertIn(client.get('/api/' + path).status_code, (401, 403), path)
        forged = self.studio.app.test_client()
        forged.set_cookie(self.guests.COOKIE, '"member".forged')
        self.assertEqual(forged.get('/api/studio/speaking-results').status_code, 403)

    def test_teacher_opens_guest_answers_and_other_people_cannot(self):
        client, _ = self.start()
        owner = self.owner()
        saved = client.post('/api/studio/speaking-results', json=attempt(owner), headers=HEADERS)
        self.assertEqual(saved.status_code, 200, saved.text)
        query = f'?owner={owner}&attempt=sample-take-1'
        teacher = self.signed(teacher=True)
        self.assertTrue(teacher.get('/api/studio/speaking-results?owner=' + owner).json['rows'][0]['archived'])
        answers = teacher.get('/api/studio/speaking-answers' + query)
        self.assertEqual(answers.json['answers'][0]['transcript'], 'My answer.')
        audio = teacher.get('/api/studio/speaking-answers' + query + '&audio=0')
        self.assertEqual((audio.status_code, audio.mimetype), (200, 'audio/webm'))
        for other in (self.start(name='다른 사람')[0], self.signed(student_id='member', student_version=0),
                      self.studio.app.test_client()):
            self.assertEqual(other.get('/api/studio/speaking-answers' + query).status_code, 403)
        # Members never agreed to this, so the teacher account still sees summaries only.
        self.assertEqual(teacher.get('/api/studio/speaking-answers?owner=member&attempt=sample-take-1').status_code, 403)

    def test_signed_in_people_keep_their_own_account(self):
        for client in (self.signed(teacher=True), self.signed(student_id='member', student_version=0)):
            self.assertNotIn('window.studioMockExam=', client.get('/mock/toss').text)
            self.assertEqual(self.start(client=client)[1].status_code, 409)
        client, _ = self.start()
        with client.session_transaction() as current:
            current.update(student_id='member', student_version=0)
        self.assertEqual(client.get('/api/studio/speaking-results').json['account'], 'member')

    def test_public_use_is_bounded_and_leaves_capacity_for_members(self):
        import studio_speaking_feedback as feedback
        client, _ = self.start()
        owner = self.owner()
        with patch.object(self.limits, 'MAX_ATTEMPTS', 1):
            self.assertEqual(client.post('/api/studio/speaking-results', json=attempt(owner), headers=HEADERS).status_code, 200)
            self.assertEqual(client.post('/api/studio/speaking-results', json=attempt(owner), headers=HEADERS).status_code, 200)
            self.assertEqual(client.post('/api/studio/speaking-results', json=attempt(owner, 'sample-take-2'), headers=HEADERS).status_code, 429)
        with patch.object(self.limits, 'MAX_MEDIA_BYTES', 10):
            self.assertEqual(client.post('/api/studio/speaking-results', json=attempt(owner, 'sample-take-2'), headers=HEADERS).status_code, 429)
        with patch.object(self.limits, 'MAX_GUESTS', 1):
            self.assertEqual(self.start()[1].status_code, 429)
        with self.studio.db() as c, patch.object(self.limits, 'DAILY_AI_REQUESTS', 2):
            self.assertTrue(feedback.reserve_usage(c, 'mockguest_a', '2026-12-26', 'transcribe'))
            self.assertTrue(feedback.reserve_usage(c, 'mockguest_b', '2026-12-26', 'transcribe'))
            self.assertFalse(feedback.reserve_usage(c, 'mockguest_c', '2026-12-26', 'transcribe'))
            self.assertTrue(feedback.reserve_usage(c, 'member', '2026-12-26', 'transcribe'))
        with patch.object(self.limits, 'DAILY_SPEECH_CHARS', 100):
            self.studio.tts_reserve('mockguest_a', 90)
            with self.assertRaises(ValueError):
                self.studio.tts_reserve('mockguest_b', 20)
            self.studio.tts_reserve('member', 20)

    @unittest.skipUnless(importlib.util.find_spec('playwright'), 'Playwright is not installed')
    def test_guest_exam_reaches_the_teacher(self):
        # Finish real exams with a synthetic microphone and open the saved result as the teacher.
        from playwright.sync_api import expect, sync_playwright
        from werkzeug.serving import make_server
        future = datetime.now(self.studio.KST) + timedelta(days=2)
        links = {key: dict(link, expires=future) for key, link in self.guests.LINKS.items()}
        shots = os.environ.get('MOCK_EXAM_SHOTS')
        server = make_server('127.0.0.1', 0, self.studio.app, threaded=True)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.shutdown)
        base = f'http://127.0.0.1:{server.server_port}'
        import studio_speaking_routes as speaking
        with patch.multiple(speaking, enabled=lambda: True, transcribe=lambda audio: dict(transcript='Synthetic answer.')), \
                patch.dict(self.guests.LINKS, links), sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None,
                args=['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'])
            try:
                context = browser.new_context(viewport=dict(width=390, height=844), permissions=['microphone'])
                context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
                page = context.new_page()
                page.set_default_timeout(15000)
                problems = []
                page.on('pageerror', lambda e: problems.append(str(e)))
                page.on('response', lambda r: problems.append(r.url) if '/api/' in r.url and r.status >= 400 else None)
                page.on('dialog', lambda d: d.accept())

                def shot(name, target=page):
                    if shots:
                        target.screenshot(path=f'{shots}/{name}.png')
                page.goto(base + '/mock/toss')
                shot('entry')
                page.get_by_label('이름', exact=True).fill('홍길동')
                page.get_by_role('checkbox').check()
                page.get_by_role('button', name='시작하기').click()
                start = page.locator('#speakingStart')
                expect(start).to_have_text('모의고사 시작')
                for hidden in ('header', 'footer', '#myLessonTabs', '[data-speaking-exam=opic]', '#speakingLibrary > *'):
                    expect(page.locator(hidden).first).to_be_hidden()
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), 390)
                shot('toss-setup')
                page.locator('[data-speaking-mode=practice]').click()
                page.locator('#speakingTossGoal').select_option('150', force=True)
                start.click()
                shot('toss-guide')
                page.locator('#speakingBeginExam').click()
                page.get_by_role('button', name='동의하고 분석하기').click()
                advance = page.locator('#speakingAdvance')
                advance.click()
                expect(advance).to_have_text('답변 시작')
                advance.click()
                expect(advance).to_have_text('녹음 완료')
                page.wait_for_timeout(1200)
                shot('toss-question')
                advance.click()
                expect(page.locator('#speakingPracticeReview')).to_be_visible()
                shot('toss-feedback')
                page.locator('#speakingExit').click()
                expect(page.locator('.speaking-report')).to_contain_text('스튜디오에 결과를 전달했어요.')
                shot('toss-review')
                answer = page.locator('#speakingRecordings textarea').first
                expect(answer).to_have_value('Synthetic answer.')
                answer.fill('Edited by the guest.')
                # The same attempt is delivered again after the edit settles.
                for _ in range(40):
                    with self.studio.db() as c:
                        saved = [r[0] for r in c.execute('SELECT details FROM speaking_answers WHERE position=0')]
                    if 'Edited by the guest.' in saved[0]:
                        break
                    page.wait_for_timeout(250)
                self.assertEqual(len(saved), 1)
                self.assertIn('Edited by the guest.', saved[0])
                self.assertEqual(page.evaluate('location.pathname'), '/mock/toss')

                page.goto(base + '/mock/opic')
                expect(start).to_have_text('설문조사 시작')
                shot('opic-setup')
                start.click()
                for _ in range(7):
                    page.locator('#speakingSurveyOptions input').first.check()
                    page.locator('#speakingSurveyNext').click()
                page.locator('#speakingAssessmentOptions input').nth(2).check()
                page.locator('#speakingOpicGoal').select_option('IM2', force=True)
                page.locator('#speakingAssessmentNext').click()
                page.locator('#speakingBeginExam').click()
                expect(advance).to_have_text('답변 시작')
                advance.click()
                expect(advance).to_have_text('다음')
                page.wait_for_timeout(1200)
                shot('opic-question')
                advance.click()
                expect(page.locator('#speakingQuestionNumber')).to_contain_text('2 /')
                page.locator('#speakingExit').click()
                expect(page.locator('.speaking-report')).to_contain_text('스튜디오에 결과를 전달했어요.')
                self.assertEqual(problems, [])

                teacher = browser.new_context(viewport=dict(width=1100, height=900))
                teacher.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
                cookie = self.studio.app.session_interface.get_signing_serializer(self.studio.app).dumps({'teacher': True})
                teacher.add_cookies([dict(name='session', value=cookie, url=base)])
                desk = teacher.new_page()
                desk.set_default_timeout(15000)
                desk.goto(base + '/?page=students')
                desk.wait_for_function("typeof openManagedStudent==='function'&&admin")
                desk.evaluate("view('extras')")
                desk.wait_for_function('localStudents !== undefined')
                desk.wait_for_timeout(1500)
                shot('teacher-roster', desk)
                desk.evaluate('id=>openManagedStudent(id)', self.owner())
                results = desk.locator('#adminSpeakingSummary')
                results.locator('> summary').click()
                expect(results).to_contain_text('TOEIC Speaking')
                expect(results).to_contain_text('OPIc')
                attempt_row = results.locator('details', has_text='연습').last
                attempt_row.locator('> summary').click()
                attempt_row.locator('.studio-fold').click()
                expect(attempt_row.locator('.sr-answers audio').first).to_be_visible()
                attempt_row.scroll_into_view_if_needed()
                shot('teacher-results', desk)
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
