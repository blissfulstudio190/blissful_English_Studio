"""Take a whole mock exam in the real page, against the real routes and fake AI providers."""
import json
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright

SPOKEN = 'Last week I go there with my friend and I think three days is enough.'
# A real, playable 24-second recording. No microphone and no provider is used.
CAPTURE = """
(()=>{
 const rate=8000,n=rate*24,b=new ArrayBuffer(44+n),v=new DataView(b),s=(at,t)=>[...t].forEach((c,i)=>v.setUint8(at+i,c.charCodeAt(0)));
 s(0,'RIFF');v.setUint32(4,36+n,true);s(8,'WAVEfmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);
 v.setUint32(24,rate,true);v.setUint32(28,rate,true);v.setUint16(32,1,true);v.setUint16(34,8,true);s(36,'data');v.setUint32(40,n,true);
 for(let i=0;i<n;i++)v.setUint8(44+i,128+40*Math.sin(i/6));
 Object.defineProperty(navigator,'mediaDevices',{value:{getUserMedia:async()=>({getTracks:()=>[{stop(){}}]})}});
 window.MediaRecorder=class{constructor(){this.state='inactive';this.mimeType='audio/wav'}start(){this.state='recording'}
  stop(){this.state='inactive';this.ondataavailable({data:new Blob([b],{type:'audio/wav'})});setTimeout(()=>this.onstop(),0)}};
})();
"""


expect.set_options(timeout=30000)


class ExamReportFlow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.env = patch.dict(os.environ, {
            'BOOKING_DB': str(Path(cls.temp.name) / 'test.sqlite3'), 'PUBLIC_DEPLOYMENT': '0', 'STAGING_MODE': '0',
            'RENDER': 'false', 'REVIEW_MODE': '0', 'TOSS_CLIENT_KEY': '', 'TOSS_SECRET_KEY': '',
            'ADMIN_KEY': 'local-regression-only-password', 'SESSION_SECRET': 'local-regression-only-session-secret-1234',
            'SPEAKING_AI_APPROVED': '1', 'OPENAI_API_KEY': 'fake'})
        cls.env.start()
        import app as studio
        import studio_instructors as accounts
        from studio_schema_members import member_notifications
        cls.studio = studio
        studio.app.config.update(TESTING=True)
        with studio.db() as c:
            c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                      ('learner', 'Min', 'learner@example.test', '', 'unused', time.time(), 1, studio.POLICY_VERSION))
            accounts.install(c)
            c.execute("INSERT INTO instructors(login,credential,ticket) VALUES('lead','x','ticket')")
            c.execute("INSERT INTO instructor_roster VALUES('lead','learner')")
            accounts.designate(c, 'lead', True)
            c.commit()
            # The startup migration turns the new notice on for members who already exist.
            member_notifications(c)

    @classmethod
    def tearDownClass(cls):
        cls.env.stop()
        cls.temp.cleanup()

    def setUp(self):
        self.calls, self.offline = [], set()
        for target, fake in (('studio_speaking_routes.provider_request', self.openai),
                             ('studio_pronunciation_routes.request_unscripted_assessment', self.azure)):
            patcher = patch(target, side_effect=fake)
            patcher.start()
            self.addCleanup(patcher.stop)
        ready = patch.multiple('studio_speech_service', SPEECH_READY=True, SPEECH_REGION='koreacentral',
                               pronunciation_allowed=lambda: True)
        ready.start()
        self.addCleanup(ready.stop)

    def openai(self, url, content, kind):
        name = 'transcribe' if url.endswith('transcriptions') else 'estimate'
        self.calls.append(name)
        if name in self.offline:
            raise OSError('offline')
        if name == 'transcribe':
            return dict(text=SPOKEN)
        self.assertIn('question_number', json.loads(json.loads(content)['input'])['items'][0])
        text = json.dumps(dict(
            band='IM2–IM3', strength=dict(question=9, quote='three days is enough', note='의견을 분명하게 말했어요.'),
            fix=dict(question=4, before='I go there', after='I went there', title='지난 일은 과거형으로', note='last week와 함께 쓰면 과거형으로 말해요.')))
        return dict(output=[dict(type='message', content=[dict(type='output_text', text=text)])])

    def azure(self, audio):
        from flask import jsonify
        from studio_pronunciation import assessment_feedback
        self.calls.append('pronunciation')
        if 'pronunciation' in self.offline:
            return jsonify(error='offline'), 502
        return jsonify(assessment_feedback(dict(AccuracyScore=88, FluencyScore=64, Words=[
            dict(Word=word, Offset=ticks, AccuracyScore=60, Phonemes=[dict(Phoneme='θ', AccuracyScore=score)])
            for word, ticks, score in (('think', 110_000_000, 52), ('three', 214_000_000, 40))]), unscripted=True))

    def client(self, **identity):
        client = self.studio.app.test_client()
        with client.session_transaction() as current:
            current.update(identity)
        return client

    def open(self, browser, client, path='/', **options):
        page = browser.new_page(service_workers='block', **dict(dict(viewport=dict(width=390, height=844)), **options))
        def serve(route):
            url = urlsplit(route.request.url)
            if url.hostname != 'studio.test':
                return route.abort()
            keep = {k: v for k, v in route.request.headers.items() if k in ('content-type', 'x-booking-request', 'range')}
            response = client.open(url.path + ('?' + url.query if url.query else ''), method=route.request.method,
                                   headers=keep, data=route.request.post_data_buffer)
            return route.fulfill(status=response.status_code, headers=dict(response.headers), body=response.data)
        page.route('**/*', serve)
        self.errors = []
        page.on('pageerror', lambda error: self.errors.append(str(error)))
        page.set_default_timeout(20000)
        page.add_init_script(CAPTURE)
        page.goto('https://studio.test' + path)
        return page

    def sit_exam(self, page, consent=True, skip=()):
        """A 12-question OPIc exam through the actual survey, consent and recording screens."""
        page.wait_for_function('sessionReady&&(!(student||admin)||!!window.studentJournal)')
        page.evaluate("activateMyLessonTab('speaking')")
        ui = lambda name: page.locator('#speaking' + name)
        page.locator('[data-speaking-mode=exam]').click()
        expect(ui('Start')).to_be_enabled()
        ui('Start').click()
        if ui('Survey').is_visible():
            for _ in range(7):
                ui('SurveyOptions').locator('input').first.check()
                ui('SurveyNext').click()
        ui('AssessmentOptions').locator('input').nth(2).check()
        ui('OpicGoal').locator('input[value=IH]').check()
        # One inline consent covers the whole report. The optional exam voice stays off.
        expect(ui('AutoLabel')).to_have_text('시험 후 리포트 자동 만들기 및 저장')
        expect(ui('AutoRow')).to_be_visible()
        ui('AutoRow').locator('summary').click()
        for name in ('OpenAI', 'Azure Speech', 'My Progress에 저장', '삭제'):
            expect(ui('AutoRow')).to_contain_text(name)
        expect(ui('BeginExam')).to_have_text('동의하고 시작')
        ui('AutoTranscribe').set_checked(consent)
        self.shot(page, 'consent', ui('Orientation'))
        ui('BeginExam').click()
        expect(page.locator('dialog[open]')).to_have_count(0)
        for number in range(1, 13):
            expect(ui('QuestionNumber')).to_contain_text(f'{number} / ')
            if number in skip:
                ui('Skip').click()
            else:
                ui('Advance').click()
                expect(ui('Phase')).to_contain_text('답변 중')
                page.evaluate('()=>{const now=Date.now;const at=now()+20000;Date.now=()=>Math.max(now(),at);}')
                ui('Advance').click()
            if number == 7:
                page.locator('[data-speaking-adjustment="-1"]').click()
        expect(ui('Review')).to_be_visible()
        return page.locator('#speakingReport')

    def rows(self):
        return self.client(student_id='learner', student_version=0).get('/api/studio/speaking-results').json['rows']

    def clear(self):
        with self.studio.db() as c:
            for table in ('speaking_results', 'speaking_exam_checks', 'speaking_ai_daily', 'content_notification_events'):
                if c.execute('SELECT 1 FROM sqlite_master WHERE name=?', (table,)).fetchone():
                    c.execute('DELETE FROM ' + table)
            c.commit()

    def shot(self, page, name, target):
        folder = os.environ.get('EXAM_REPORT_SCREENSHOTS')
        if folder:
            Path(folder).mkdir(parents=True, exist_ok=True)
            (page if name.endswith('menu') else target).screenshot(path=str(Path(folder) / (name + '.png')), animations='disabled', style='header{opacity:0!important}')

    def assert_fits(self, page, report):
        page.wait_for_timeout(350)  # Measure settled colors, not a hover or press transition.
        problems = report.evaluate("""root=>[...root.querySelectorAll('*')].filter(e=>e.checkVisibility()&&e.tagName!=='AUDIO').flatMap(e=>{
          const r=e.getBoundingClientRect(),out=[];
          if(r.left<-1||r.right>innerWidth+1)out.push('outside '+e.className+' '+e.textContent.slice(0,20));
          if(e.matches('button,select')&&r.height<43.5)out.push('short '+e.textContent);
          if(e.matches('button')&&e.scrollWidth>e.clientWidth+1)out.push('clipped '+e.textContent);
          // Read the painted colors: a site-wide button rule once hid a white label.
          const text=[...e.childNodes].some(n=>n.nodeType===3&&n.data.trim());
          if(text&&!e.disabled){
           const parse=c=>(c.match(/[\\d.]+/g)||[]).map((n,i)=>c.startsWith('color(')&&i<3?n*255:Number(n)),solid=c=>{const v=parse(c);return v.length===3||v[3]===1?v:null;};
           const light=c=>{const [r,g,b]=c.map(n=>{n/=255;return n<=.04045?n/12.92:((n+.055)/1.055)**2.4;});return .2126*r+.7152*g+.0722*b;};
           let back=null;for(let n=e;n&&!back;n=n.parentElement)back=solid(getComputedStyle(n).backgroundColor);
           const [a,b]=[light(parse(getComputedStyle(e).color)),light(back||[255,255,255])].sort((x,y)=>y-x),ratio=(a+.05)/(b+.05);
           if(ratio<4.5)out.push('contrast '+ratio.toFixed(1)+' '+e.textContent.slice(0,20));
          }
          return out;})""")
        self.assertEqual(problems, [], page.viewport_size)

    def test_exam_report_comment_and_comparison(self):
        self.clear()
        student = self.client(student_id='learner', student_version=0)
        with sync_playwright() as pw, pw.chromium.launch(args=['--autoplay-policy=no-user-gesture-required']) as browser:
            page = self.open(browser, student)
            report = self.sit_exam(page)
            expect(report.get_by_role('button', name='저장 완료')).to_be_visible()
            expect(report.locator('.sk-band')).to_have_text('IM2–IM3')
            # The text report is ready and saved first. Every answer is then checked from start to end.
            expect(report).to_contain_text('답변 12개를 처음부터 끝까지 확인했어요.')
            expect(report.get_by_role('button', name='저장 완료')).to_be_visible()
            self.assertEqual(report.locator('h4').all_text_contents(),
                             ['Predicted range', 'Delivery', 'What you did well', 'Practise these two'])
            self.assertEqual({name: self.calls.count(name) for name in ('transcribe', 'estimate', 'pronunciation')},
                             dict(transcribe=12, estimate=1, pronunciation=12))
            expect(report.locator('.sk-delivery').first).to_contain_text('Clear')
            expect(report.locator('.sk-delivery').last).to_contain_text('Needs practice')
            self.assertNotRegex(report.locator('section').nth(1).inner_text(), r'88|64')
            expect(report).to_contain_text('three, think의 th 소리')
            first = self.rows()[0]
            self.assertEqual((first['band'], first['delivery']), ('IM2–IM3', dict(checked=12, accuracy=88, fluency=64, full=True)))
            # The pronunciation error plays from its own second, the language fix from the start.
            sound = report.get_by_role('button', name='0:21부터 듣기')
            sound.click()
            expect(sound).to_have_attribute('aria-pressed', 'true')
            page.wait_for_function("document.querySelector('#speakingReport .sk-report>audio').currentTime>=21")
            self.assertFalse(report.locator('.sk-report>audio').evaluate('a=>a.muted'))
            fix = report.get_by_role('button', name='4번 답변 처음부터 듣기')
            fix.click()
            expect(sound).to_have_attribute('aria-pressed', 'false')
            page.wait_for_function("(a=>!a.paused&&a.currentTime<10)(document.querySelector('#speakingReport .sk-report>audio'))")
            fix.click()
            self.assertTrue(report.locator('.sk-report>audio').evaluate('a=>a.paused'))
            for control in (fix, sound, report.get_by_role('button', name='4번 문항 다시 말하기')):
                control.hover()
                self.assert_fits(page, report)
            for name, size, zoom in (('phone', (390, 844), 1), ('small', (320, 740), 1), ('landscape', (844, 390), 1),
                                     ('zoom200', (780, 844), 2), ('desktop', (1280, 900), 1)):
                page.set_viewport_size(dict(width=size[0], height=size[1]))
                page.evaluate('zoom=>{document.documentElement.style.zoom=zoom}', zoom)
                self.assert_fits(page, report)
                self.shot(page, 'live-' + name, report)
            page.evaluate("document.documentElement.style.zoom=''")
            page.set_viewport_size(dict(width=390, height=844))
            report.get_by_role('button', name='12개 답변 모두 보기').click()
            expect(page.locator('#speakingRecordings > details[open]')).to_have_count(12)
            self.assertEqual(report.get_by_text('My Progress에 저장했습니다.', exact=True).get_attribute('class'), 'tiny')
            # Everything is saved, so practice opens without a loss warning.
            report.get_by_role('button', name='4번 문항 다시 말하기').click()
            expect(page.locator('#speakingQuestionNumber')).to_have_text('1 / 1')
            expect(page.locator('[data-speaking-mode=practice]')).to_have_attribute('aria-pressed', 'true')

            # The lead instructor reads the same report and adds one comment.
            lead = self.client(instructor='lead', instructor_ticket='ticket', instructor_until=time.time() + 3600)
            desk = self.open(browser, lead, '/instructor', viewport=dict(width=1024, height=900))
            desk.locator('#students').select_option('learner')
            desk.locator('summary', has_text='모의고사 결과').click()
            desk.get_by_role('button', name='리포트 펼치기').click()
            form = desk.locator('.sk-comment')
            expect(form.get_by_role('button', name='저장')).to_be_disabled()
            expect(desk.get_by_role('button', name='다시 말하기')).to_have_count(0)
            form.locator('textarea').fill('다음 수업에서 여행 이야기를 과거형으로 함께 연습해요.')
            form.get_by_role('button', name='저장').click()
            expect(form).to_contain_text('저장했습니다.')
            self.assert_fits(desk, desk.locator('.sr-answers'))
            self.assertEqual(self.errors, [])
            self.shot(desk, 'lead', desk.locator('.sr-answers'))

            # A second exam compares with the first. The day's exam check is already used.
            page = self.open(browser, student)
            notice = student.get('/api/studio/notification-center').json['items'][0]
            self.assertEqual((notice['target'], notice['note_id']), ('exam_report', first['attempt']))
            page.wait_for_function('sessionReady&&(!(student||admin)||!!window.studentJournal)')
            page.evaluate('row=>openSiteNotice(row)', notice)
            saved = page.locator('#myProgressReports .sk-report')
            expect(saved.locator('.sk-teacher')).to_contain_text('과거형으로 함께 연습해요')
            expect(saved.get_by_text('Since your last mock exam')).to_have_count(0)
            saved.get_by_role('button', name='0:21부터 듣기').click()
            page.wait_for_function("document.querySelector('#myProgressReports .sk-report>audio').currentTime>=21")
            for name, size, zoom in (('phone', (390, 844), 1), ('landscape', (844, 390), 1), ('zoom200', (780, 844), 2)):
                page.set_viewport_size(dict(width=size[0], height=size[1]))
                page.evaluate('zoom=>{document.documentElement.style.zoom=zoom}', zoom)
                self.assert_fits(page, saved)
                self.shot(page, 'saved-' + name, saved)
            page.evaluate("document.documentElement.style.zoom=''")
            with self.studio.db() as c:
                c.execute("UPDATE speaking_results SET created=created-2419200, summary=json_set(summary,'$.band','IM1–IM2','$.delivery.accuracy',60)")
                c.execute('DELETE FROM speaking_exam_checks')
                c.commit()
            page = self.open(browser, student)
            report = self.sit_exam(page)
            expect(report.get_by_role('button', name='저장 완료')).to_be_visible()
            change = report.locator('section', has=page.get_by_text('Since your last mock exam'))
            expect(change).to_contain_text('IM1–IM2 → IM2–IM3')
            expect(change).to_contain_text('Needs practice → Clear')
            expect(change).to_contain_text('Needs practice, 지난번과 같아요')
            # The site opens selects as its own menu. Choosing another type replaces both recordings.
            pick = change.get_by_label('비교할 문항 유형')
            pick.click()
            self.shot(page, 'compared-menu', page.locator('body'))
            page.keyboard.press('Escape')
            kind = pick.locator('option').last.inner_text()
            pick.select_option(kind)
            expect(change.get_by_role('button', name=f'이번 {kind} 답변 듣기')).to_be_visible()
            before = change.get_by_role('button', name='지난번', exact=False)
            before.click()
            page.wait_for_function("(a=>a.src.includes('/speaking-answers?')&&a.currentTime>0)(document.querySelector('#speakingReport .sk-report>audio'))")
            self.assert_fits(page, report)
            self.shot(page, 'compared-phone', report)
            page.once('dialog', lambda dialog: dialog.accept())
            report.get_by_role('button', name='저장한 결과 삭제').click()
            expect(report).to_contain_text('삭제했습니다')
            self.assertEqual([row['attempt'] for row in self.rows()], [first['attempt']])
            self.assertEqual(self.errors, [])

    def test_failures_limits_and_declined_consent(self):
        self.clear()
        student = self.client(student_id='learner', student_version=0)
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = self.open(browser, student)
            report = self.sit_exam(page, consent=False)
            start = report.get_by_role('button', name='리포트 만들기')
            expect(start).to_be_visible()
            page.wait_for_timeout(300)
            self.assertEqual((self.calls, self.rows()), ([], []))
            # Both providers fail. The report still opens, says why, and keeps the recordings.
            self.offline = {'estimate', 'pronunciation'}
            start.click()
            page.get_by_role('button', name='동의하고 시작하기').click()
            expect(report.get_by_role('button', name='저장 완료')).to_be_visible()
            expect(report).to_contain_text('분석을 마치지 못해 예상 범위를 표시하지 않았어요.')
            expect(report).to_contain_text('발음을 확인하지 못했어요.')
            expect(report.locator('.sk-band')).to_have_count(0)
            self.assertNotIn('delivery', self.rows()[0])
            self.offline = set()
            report.get_by_role('button', name='리포트 다시 확인').click()
            expect(report.locator('.sk-band')).to_have_text('IM2–IM3')
            self.assertEqual(self.calls.count('transcribe'), 12)
            # An edited answer invalidates the analysis until it is checked again.
            expect(report.get_by_role('button', name='저장 완료')).to_be_visible()
            report.get_by_role('button', name='12개 답변 모두 보기').click()
            field = page.locator('#speakingRecordings textarea').nth(3)
            field.fill('Something else entirely.')
            expect(report.locator('.sk-band')).to_have_count(0)
            expect(report).to_contain_text('답변을 수정했어요')
            field.fill(SPOKEN)
            expect(report.locator('.sk-band')).to_be_visible()
            self.assertEqual(self.errors, [])

            # A skipped question gives a reason instead of a range. The daily exam check is used up.
            page = self.open(browser, student)
            report = self.sit_exam(page, skip=(5,))
            expect(report.get_by_role('button', name='저장 완료')).to_be_visible()
            expect(report).to_contain_text('녹음하지 않았거나')
            expect(report).to_contain_text('오늘의 모의고사 발음 확인을 모두 사용했습니다.')
            self.assertEqual(self.calls.count('estimate'), 2)
            self.assertEqual(self.errors, [])


if __name__ == '__main__':
    unittest.main()
