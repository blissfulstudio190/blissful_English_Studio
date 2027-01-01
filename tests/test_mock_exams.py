"""Name-only mock exam links: access limits, expiry, teacher results and the real guest screen.

Uses a disposable database and synthetic recordings; no provider is called."""
from array import array
import base64
from datetime import datetime, timedelta
import importlib.util
import io
import os
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
import wave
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
            for table in ('students', 'studio_items', 'teacher_notice_events', 'speaking_results', 'speaking_answers', 'speaking_ai_daily', 'tts_usage'):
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
        roster = self.signed(teacher=True).get('/api/studio/workspace', headers={
            'X-Studio-Scope':'profile', 'X-Studio-Owner':self.owner()}).json['students']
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
                     'learning/overview'):
            self.assertIn(client.get('/api/' + path).status_code, (401, 403), path)
        # Pronunciation is open to guests, for practice answers and for a whole exam.
        import studio_pronunciation_routes as speech
        clip = io.BytesIO()
        with wave.open(clip, 'wb') as out:
            out.setparams((1, 2, 16000, 0, 'NONE', 'NONE'))
            out.writeframes(bytes(6400))
        ask = dict(mode='speaking', consent=True, audio=base64.b64encode(clip.getvalue()).decode())
        ready = SimpleNamespace(SPEECH_READY=True, pronunciation_allowed=lambda: True)
        with patch.object(speech, 'speech_service', ready), \
                patch.object(speech, 'request_unscripted_assessment', lambda audio: dict(metrics={})):
            def check(**extra):
                return client.post('/api/studio/pronunciation', json=dict(ask, **extra), headers=HEADERS).status_code
            self.assertEqual((check(), check(exam='sample-take-1')), (200, 200))
            with patch.object(self.limits, 'DAILY_PRONUNCIATION_CHECKS', 2):
                self.assertEqual((check(), check(exam='sample-take-1')), (429, 429))
            # While both slots are taken the clip is neither sent nor counted.
            with patch.object(speech, 'EXAM_SLOTS', threading.BoundedSemaphore(1)) as slots:
                slots.acquire()
                self.assertEqual(check(exam='sample-take-1'), 409)
            with self.studio.db() as c:
                self.assertEqual(c.execute('SELECT uses FROM speaking_exam_checks').fetchone()[0], 1)
                c.execute('DELETE FROM speaking_exam_checks')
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
            c.execute('DELETE FROM speaking_ai_daily')
        with self.studio.db() as c, patch.dict(feedback.PERSONAL_DAILY_LIMITS, suggest=1):
            # A member's personal limit never applies to a guest, who stops at the guest limit.
            self.assertTrue(feedback.reserve_usage(c, 'member', '2026-12-26', 'suggest'))
            self.assertFalse(feedback.reserve_usage(c, 'member', '2026-12-26', 'suggest'))
            results = [feedback.reserve_usage(c, 'mockguest_a', '2026-12-26', 'suggest') for _ in range(101)]
            self.assertEqual(results, [True] * 100 + [False])
        # The monthly OpenAI limit covers guests as well as members.
        with self.studio.db() as c, patch.object(feedback, 'openai_allowed', lambda *_: False):
            for owner in ('mockguest_d', 'other'):
                self.assertFalse(feedback.reserve_usage(c, owner, '2026-12-26', 'transcribe'))
        with patch.object(self.limits, 'DAILY_SPEECH_CHARS', 100):
            self.studio.tts_reserve('mockguest_a', 90)
            with self.assertRaises(ValueError):
                self.studio.tts_reserve('mockguest_b', 20)
            self.studio.tts_reserve('member', 20)

    def claim(self, client):
        self.assertEqual(client.post('/api/mock/claim', json={}, headers=HEADERS).status_code, 200)
        with client.session_transaction() as current:
            current.update(student_id='member', student_version=0)

    def test_signing_up_moves_the_exam_and_teacher_records(self):
        import studio_speaking_report as report
        client, _ = self.start()
        old = self.owner()
        client.post('/api/studio/speaking-results', json=attempt(old), headers=HEADERS)
        with self.studio.db() as c:
            self.studio.studio_save(c, 'teacher_level_history', old, {'level': 'B1'}, 'guest-level')
            report.install(c)
            c.execute("INSERT INTO speaking_reports VALUES(?,'sample-take-1','{}')", (old,))
            # Today's pronunciation count must not block the move.
            c.execute('CREATE TABLE IF NOT EXISTS speaking_exam_checks(owner TEXT, day TEXT, exam TEXT, uses INTEGER, PRIMARY KEY(owner,day,exam))')
            c.execute("INSERT INTO speaking_exam_checks VALUES(?,'2026-12-26','sample-take-1',5)", (old,))
        self.claim(client)
        rows = client.get('/api/studio/speaking-results').json['rows']
        self.assertEqual([(r['attempt'], r['guest'], r['archived']) for r in rows], [('sample-take-1', 1, True)])
        self.assertEqual(client.get('/api/studio/speaking-answers?owner=member&attempt=sample-take-1&audio=0').status_code, 200)
        with self.studio.db() as c:
            self.assertIsNone(c.execute('SELECT 1 FROM students WHERE id=?', (old,)).fetchone())
            self.assertEqual([r[0] for r in c.execute('SELECT owner FROM speaking_reports')], ['member'])
            self.assertEqual(c.execute("SELECT owner FROM studio_items WHERE id='guest-level'").fetchone()[0], 'member')
            self.assertIsNone(c.execute('SELECT 1 FROM teacher_notice_events WHERE owner=?', (old,)).fetchone())
        # The administrator keeps these guest attempts, not the member's later private ones.
        client.post('/api/studio/speaking-results', json=attempt('member', 'member-take-2'), headers=HEADERS)
        teacher, query = self.signed(teacher=True), '/api/studio/speaking-answers?owner=member&attempt='
        self.assertEqual(teacher.get(query + 'sample-take-1').status_code, 200)
        self.assertEqual(teacher.get(query + 'member-take-2').status_code, 403)
        self.assertIsNone(client.get_cookie('studio_mock_claim'))
        self.assertIsNone(client.get_cookie(self.guests.COOKIE))

    def test_exam_moves_only_when_the_guest_asked(self):
        client, _ = self.start()
        old = self.owner()
        client.post('/api/studio/speaking-results', json=attempt(old), headers=HEADERS)
        with client.session_transaction() as current:
            current.update(student_id='member', student_version=0)
        self.assertEqual(client.get('/api/studio/speaking-results').json['rows'], [])
        self.assertEqual(self.studio.app.test_client().post('/api/mock/claim', json={}, headers=HEADERS).status_code, 403)

    def test_unknown_linked_records_leave_both_profiles_unchanged(self):
        client, _ = self.start()
        old = self.owner()
        client.post('/api/studio/speaking-results', json=attempt(old), headers=HEADERS)
        with self.studio.db() as c:
            c.execute('CREATE TABLE future_records(owner TEXT)')
            c.execute('INSERT INTO future_records VALUES(?)', (old,))
        self.addCleanup(self.drop_future_table)
        self.claim(client)
        self.assertEqual(client.get('/api/studio/speaking-results').json['rows'], [])
        rows = self.signed(teacher=True).get('/api/studio/speaking-results?owner=' + old).json['rows']
        self.assertEqual(len(rows), 1)

    def drop_future_table(self):
        with self.studio.db() as c:
            c.execute('DROP TABLE future_records')

    def test_guest_feedback_is_complete_and_signup_finishes_saved_answers(self):
        import studio_speaking_routes as speaking
        request = dict(consent=True, action='suggest', exam='toss', goal='150', answer_seconds=45, question='Read this.',
                       task='Read aloud', context='', transcript='My answer.')
        reply = dict(corrected_answer='My answer.', suggested_answer='A fuller answer.', feedback=['근거를 더하세요.'],
                     diagnostics=[dict(category='detail', before='', after='', note='근거를 더하세요.')])
        client, _ = self.start()
        owner = self.owner()
        client.post('/api/studio/speaking-results', json=attempt(owner), headers=HEADERS)
        with patch.multiple(speaking, enabled=lambda: True, suggest=lambda fields, day: reply):
            path = '/api/studio/speaking-feedback'
            codes = [client.post(path, json=request, headers=HEADERS).status_code for _ in range(11)]
            self.assertEqual(codes, [200] * 11)
            saved = '/api/studio/speaking-saved-feedback'
            data = dict(account='member', attempt='sample-take-1', position=0, consent=True)
            self.assertEqual(client.post(saved, json=dict(data, account=owner), headers=HEADERS).status_code, 403)
            self.claim(client)
            for bad in (dict(data, consent=False), dict(data, account='other')):
                self.assertEqual(client.post(saved, json=bad, headers=HEADERS).status_code, 403)
            for position in (9, '0', None, [0]):
                self.assertEqual(client.post(saved, json=dict(data, position=position), headers=HEADERS).status_code, 400)
            self.assertEqual(client.post(saved, json=data, headers=HEADERS).status_code, 200)
            # A finished answer is never billed twice.
            self.assertEqual(client.post(saved, json=data, headers=HEADERS).status_code, 400)
        answer = client.get('/api/studio/speaking-answers?owner=member&attempt=sample-take-1').json['answers'][0]
        self.assertEqual((answer['suggested'], answer['feedback']), ('A fuller answer.', '근거를 더하세요.'))
        task = client.get('/api/studio/speaking-results').json['rows'][0]['tasks'][0]
        self.assertEqual((task['assessed'], task['issues']), (True, ['detail']))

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
        import studio_pronunciation_routes as speech
        import studio_speaking_routes as speaking
        heard, loudness = [], []
        def transcribe(audio):
            samples = array('h', audio[44:])
            loudness.append(max(map(abs, samples)) / 32768)
            return dict(transcript='Synthetic answer.')
        def assess(audio):
            heard.append(len(audio))
            return dict(metrics=dict(accuracy=85, fluency=70, completeness=None), words=[], tips=[], sounds=[])
        ready = SimpleNamespace(SPEECH_READY=True, pronunciation_allowed=lambda: True, speech_processing_location=lambda: 'Test')
        with patch.multiple(speech, speech_service=ready, request_unscripted_assessment=assess,
                            request_assessment=lambda reference, audio, partial: dict(
                                metrics=dict(accuracy=85, fluency=70, completeness=None), words=[], tips=[], sounds=[])), \
                patch.multiple(speaking, enabled=lambda: True, transcribe=transcribe,
                            suggest=lambda fields, day: dict(
                                corrected_answer='Corrected.', suggested_answer='A model answer.', feedback=['근거를 더하세요.'],
                                diagnostics=[dict(category='detail', before='', after='', note='근거를 더하세요.')])), \
                patch.dict(self.guests.LINKS, links), sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None,
                args=['--use-fake-device-for-media-stream', '--use-fake-ui-for-media-stream'])
            try:
                context = browser.new_context(viewport=dict(width=390, height=844), permissions=['microphone'])
                context.route('**/*', lambda route: route.continue_() if route.request.url.startswith(base) else route.abort())
                page = context.new_page()
                page.add_init_script('''window.soundLog=[];
                  const play=HTMLMediaElement.prototype.play;
                  HTMLMediaElement.prototype.play=function(){
                    if(this.src.startsWith('data:audio/wav')&&this.src.length>5000){
                      soundLog.push('beep');this.addEventListener('ended',()=>soundLog.push('beep end'),{once:true,capture:true});
                    }
                    return play.call(this);
                  };
                  const start=MediaRecorder.prototype.start;
                  MediaRecorder.prototype.start=function(...a){soundLog.push('record');return start.apply(this,a);};''')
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
                start.click()
                expect(page.locator('#speakingAutoSaveRow')).to_be_hidden()
                # The row appears once the server says AI is ready. check() does not wait for it when the box is already ticked.
                expect(page.locator('#speakingAutoLabel')).to_be_visible()
                page.locator('#speakingAutoTranscribe').check()
                # The row stays inside the card when the voice choice above it is unavailable.
                self.assertTrue(page.locator('#speakingAutoLabel').evaluate(
                    'el=>{const r=el.getBoundingClientRect();return r.width>100&&r.right<=innerWidth}'))
                shot('toss-guide')
                page.locator('#speakingBeginExam').click()
                advance = page.locator('#speakingAdvance')
                expect(page.locator('#speakingQuestion').get_by_text('문항 오류 신고')).to_be_hidden()
                page.locator('#speakingQuestion').get_by_label('문항 메뉴').click()
                expect(page.locator('#speakingQuestion').get_by_text('문항 오류 신고')).to_be_visible()
                shot('toss-menu')
                page.locator('#speakingPrompt').click()
                expect(page.locator('#speakingQuestion').get_by_text('문항 오류 신고')).to_be_hidden()
                advance.click()
                expect(advance).to_have_text('답변 시작')
                page.wait_for_function("soundLog.includes('beep end')")
                advance.click()
                expect(advance).to_have_text('녹음 완료')
                page.wait_for_timeout(1200)
                # One beep starts the preparation and one ends just before the recording begins.
                self.assertEqual(page.evaluate('soundLog'), ['beep', 'beep end', 'beep', 'beep end', 'record'])
                shot('toss-question')
                # The main action keeps one place: the bottom right corner.
                corner = lambda name: page.locator('#speaking' + name).evaluate(
                    'el=>{const r=el.getBoundingClientRect();return [Math.round(r.right),Math.round(innerHeight-r.bottom)]}')
                asked = corner('Advance')
                advance.click()
                expect(page.locator('#speakingPracticeReview')).to_be_visible()
                # Read aloud: pronunciation only, no transcript or AI edits.
                expect(page.locator('#speakingPracticeContent textarea')).to_be_hidden()
                expect(page.locator('#speakingPracticeContent').get_by_role('button', name='AI 다듬기')).to_have_count(0)
                page.locator('#speakingPracticeContent').get_by_role('button', name='발음 피드백').click()
                page.get_by_role('button', name='동의하고 평가하기').click()
                expect(page.locator('.speaking-pronunciation-feedback')).to_contain_text('Very good!')
                shot('toss-feedback')
                moved = [abs(a - b) for a, b in zip(asked, corner('PracticeNext'))]
                self.assertLessEqual(max(moved), 16, moved)
                page.locator('#speakingPracticeNext').click()
                page.locator('#speakingSkip').click()
                expect(page.locator('#speakingQuestionNumber')).to_contain_text('3 /')
                advance.click()
                expect(advance).to_have_text('답변 시작', timeout=10000)
                advance.click()
                expect(advance).to_have_text('녹음 완료')
                page.wait_for_timeout(1200)
                advance.click()
                expect(page.locator('#speakingPracticeReview')).to_be_visible()
                page.locator('#speakingExit').click()
                expect(page.locator('.speaking-report')).to_contain_text('스튜디오에 결과를 전달했어요.')
                shot('toss-review')
                answer = page.locator('#speakingRecordings textarea').nth(1)
                expect(answer).to_have_value('Synthetic answer.')
                page.locator('#speakingRecordings > details > summary').nth(2).click()
                answer.fill('Edited by the guest.')
                # The same attempt is delivered again after the edit settles.
                for _ in range(40):
                    with self.studio.db() as c:
                        saved = [r[0] for r in c.execute('SELECT details FROM speaking_answers WHERE position=2')]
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
                page.locator('#speakingOpicGoal input[value="IM2"]').check()
                # On by default. Pressing the named start button is the agreement.
                expect(page.locator('#speakingAutoTranscribe')).to_be_checked()
                expect(page.locator('#speakingBeginExam')).to_have_text('동의하고 시작')
                expect(page.locator('#speakingAutoGuide')).to_contain_text('Azure')
                expect(page.locator('#speakingAutoInfo')).to_contain_text('관리자가 확인할 수 있습니다')
                page.locator('#speakingAutoTranscribe').check()
                shot('opic-guide')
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
                expect(page.locator('.speaking-report-heading')).to_contain_text('Mock Exam Report')
                expect(page.locator('#speakingReport')).to_contain_text('답변 1개를 처음부터 끝까지 확인했어요.')
                self.assertEqual(len(heard), 1)
                # The microphone stays open between answers. Later recordings must still carry sound.
                self.assertGreaterEqual(len(loudness), 2)
                self.assertGreater(min(loudness), .1, loudness)
                shot('opic-review')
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

                # Sign-up is offered after the result; signing in moves the exam and opens it.
                join = page.get_by_role('button', name='가입하고 저장')
                expect(join).to_be_enabled()
                join.scroll_into_view_if_needed()
                shot('join')
                expect(page.locator('#speakingAnalyzeAll')).to_be_enabled()
                # Returning by the same link starts over; only members can reopen a result.
                returned = context.new_page()
                returned.goto(base + '/mock/opic')
                expect(returned.locator('#speakingStart')).to_be_visible()
                expect(returned.locator('#speakingLibrary > *')).to_have_count(0)
                expect(returned.get_by_text('Synthetic answer.')).to_have_count(0)
                returned.close()
                join.click()
                page.wait_for_url('**/?page=signup*')
                expect(page.locator('#authHeading')).to_have_text('회원가입')
                shot('signup')
                member = self.studio.app.session_interface.get_signing_serializer(self.studio.app).dumps(
                    {'student_id': 'member', 'student_version': 0, 'review_scope': False})
                context.add_cookies([dict(name='session', value=member, url=base)])
                page.goto(base + '/?page=booking')
                more = page.get_by_role('button', name='나머지 피드백').first
                expect(more).to_be_visible()
                more.scroll_into_view_if_needed()
                shot('member-result')
                more.click()
                agree = page.get_by_role('button', name='동의하고 분석하기')
                if agree.count():
                    agree.click()
                expect(more).to_have_count(0)
                with self.studio.db() as c:
                    details = [r[0] for r in c.execute("SELECT details FROM speaking_answers WHERE owner='member'")]
                self.assertTrue(any('A model answer.' in item for item in details))
                shot('member-feedback')
            finally:
                browser.close()


if __name__ == '__main__':
    unittest.main()
