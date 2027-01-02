"""Populated OPIc setup and replay using real scripts and a synthetic member."""
import os
import re
import unittest
from pathlib import Path
from studio_sources import learning_tools_source, module_tag, speaking_exam_script

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def speaking_page():
    shell = (ROOT / 'static/index.html').read_text()
    styles = ''.join((ROOT / path).read_text() for path in re.findall(
        r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
    page = (ROOT / 'frontend/pages/student-learning.html').read_text()
    panel = page[page.index('<div id="speakingSimulationPanel"'):page.index('<section id="studentNotePage"')]
    return ('<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" '
            'content="width=device-width, initial-scale=1">' + styles +
            '<main class="wrap"><section id="myLessons">' + panel.replace('class="hidden"', '', 1) + '</main>' + module_tag('speaking'))


def scripts():
    return (ROOT / 'frontend/js/ui-controls.js').read_text() + '\n;' + speaking_exam_script()


def start_exam(page, script):
    page.add_script_tag(content=script)
    page.evaluate('async()=>{await loadSpeakingExam()}')


FIXTURE = """
let student={id:'a'}, admin=false, config={}, publicPage=false, currentStudioView='myLessons';
const speakingPassages=()=>({stop(){},mount(){return make('div')}}), suspendInlineStudy=()=>{};
Object.defineProperty(navigator,'mediaDevices',{value:{async getUserMedia(){if(denied)throw Error('denied');return {getTracks:()=>[{stop(){}}]}}}});
window.MediaRecorder=class {};
const saved={}, transfers=[];
let fail=false,denied=false;
const agreed={};
const studyNoticeChoice=kind=>({agreed:!!agreed[kind],message:kind+' policy',set(on){agreed[kind]=on}});
async function api(path,body){
 if(path==='studio/opic-survey'){
  if(fail)throw Error('offline');
  const key=student.id;
  if(body){
   if(body.account!==key)throw Error('wrong account');
   saved[key]={...body,revision:body.revision+1};
  }
  return structuredClone(saved[key]??{account:key,version:1,revision:0,answers:null});
 }
 transfers.push([path,body]);
 if(path==='studio/speaking-history')return {keys:body.seed.concat(body.pending)};
 if(path==='studio/speaking-results?practice=1')return {account:student.id,rows:[],library:{}};
 return {enabled:false};
}
"""


RECORDING = """
async function requestAzureAudio(){return new Promise(()=>{})}
function startRecordingClock(status){status.textContent='녹음 중 · 00:00';return 0}
"""


class OpicFlow(unittest.TestCase):
    def test_slow_voice_leave_guard_and_auto_save(self):
        """A stalled voice service can be skipped; recordings survive navigation and can save themselves."""
        learning = learning_tools_source()
        recorder = learning[learning.index('function createStudyRecorder('):learning.index('function paintRecordButton(')]
        fixture = FIXTURE.replace("return {enabled:false};", '''
 if(path==='studio/tts')return {enabled:true};
 if(path==='studio/speaking-results')return {account:body.account,rows:[]};
 return {enabled:false};''').replace(
            'window.MediaRecorder=class {};', '''window.MediaRecorder=class {
  constructor(){this.state='inactive';this.mimeType='audio/webm'}
  start(){this.state='recording'}
  stop(){this.state='inactive';this.ondataavailable({data:new Blob(['voice'])});setTimeout(()=>this.onstop(),0)}
};''') + RECORDING + '''
const activateMyLessonTab=()=>{};
'''
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport=dict(width=390, height=844))
                page.set_default_timeout(4000)
                errors, prompts = [], []
                page.on('pageerror', lambda err: errors.append(str(err)))
                page.set_content(speaking_page())
                start_exam(page, fixture+recorder+scripts())
                def ui(name):
                    return page.locator('#speaking'+name)
                page.locator('[data-speaking-exam=toss]').click()
                page.locator('[data-speaking-mode=practice]').click()
                ui('Start').click()
                expect(ui('AutoSave')).not_to_be_checked()
                ui('AutoSave').check()
                ui('TossGoal').locator('input[value="150"]').check()
                # On by default, but only the named start button agrees to it.
                expect(ui('VoiceChoice')).to_be_checked()
                expect(ui('AutoRow')).to_be_hidden()
                expect(ui('BeginExam')).to_have_text('동의하고 시작')
                self.assertFalse(page.evaluate('!!agreed.listening'))
                ui('VoiceChoice').uncheck()
                expect(ui('BeginExam')).to_have_text('시험 시작')
                ui('VoiceChoice').check()
                self.assertFalse(page.evaluate('!!agreed.listening'))
                ui('BeginExam').click()
                expect(page.locator('dialog[open]')).to_have_count(0)
                page.wait_for_function('agreed.listening')
                expect(ui('Status')).to_have_text('첫 질문을 준비하고 있어요…')
                ui('TextStart').click()
                expect(ui('Question')).to_be_visible()
                expect(ui('Prompt')).to_be_visible()
                expect(page.locator('html')).to_have_class(re.compile('speaking-focus'))
                self.assertTrue(page.evaluate('studioSpeakingSimulation.canLeave()'))
                ui('Advance').click()
                ui('Advance').click()
                expect(ui('RecordTime')).to_have_text('녹음 중 · 00:00')
                ui('Advance').click()
                expect(ui('PracticeReview')).to_be_visible()
                def refuse(dialog):
                    prompts.append(dialog.message)
                    dialog.dismiss()
                page.once('dialog', refuse)
                self.assertFalse(page.evaluate('studioSpeakingSimulation.canLeave()'))
                self.assertIn('저장하지 않은 녹음', prompts[0])
                self.assertTrue(page.evaluate("(()=>{const e=new Event('beforeunload',{cancelable:true});window.dispatchEvent(e);return e.defaultPrevented})()"))
                ui('PracticeNext').click()
                for _ in range(10):
                    ui('Skip').click()
                expect(ui('Review')).to_be_visible()
                expect(page.locator('html')).not_to_have_class(re.compile('speaking-focus'))
                expect(page.locator('.speaking-report [role=status]')).to_have_text('My Progress에 저장했습니다.')
                saves = page.evaluate("transfers.filter(([path])=>path==='studio/speaking-results').map(([,body])=>body.answers.filter(a=>a.audio).length)")
                self.assertEqual(saves, [1])
                # Saved work no longer needs a warning.
                self.assertTrue(page.evaluate('studioSpeakingSimulation.canLeave()'))
                expect(ui('Recordings').locator('details[open]')).to_have_count(0)
                ui('Restart').click()
                ui('Start').click()
                expect(ui('AutoSave')).to_be_checked()
                expect(ui('TossGoal').locator('input[value="150"]')).to_be_checked()
                ui('OrientationBack').click()
                # The timed OPIc is heard only, with no text button. The text appears by itself
                # when the sound does not start.
                page.locator('[data-speaking-exam=opic]').click()
                page.locator('[data-speaking-mode=exam]').click()
                ui('Start').click()
                for _ in range(7):
                    ui('SurveyOptions').locator('input').first.check()
                    ui('SurveyNext').click()
                ui('AssessmentOptions').locator('input').nth(2).check()
                ui('BeginExam').click()
                expect(ui('Question')).to_be_visible(timeout=9000)
                expect(ui('Prompt')).to_be_hidden()
                expect(ui('ShowText')).to_be_hidden()
                expect(ui('Advance')).to_be_enabled(timeout=12000)
                expect(ui('Prompt')).to_be_visible()
                ui('Skip').click()
                expect(ui('Prompt')).to_be_hidden()
                expect(ui('Prompt')).to_be_visible(timeout=12000)
                self.assertEqual(errors, [])
            finally:
                browser.close()

    def test_reuse_edit_restart_and_isolation(self):
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page()
                page.set_default_timeout(4000)
                errors = []
                page.on('pageerror', lambda err: errors.append(str(err)))
                page.on('dialog', lambda dialog: dialog.accept())
                page.set_content(speaking_page())
                start_exam(page, FIXTURE+scripts())
                page.evaluate('Math.random=()=>0')
                def ui(name):
                    return page.locator('#speaking'+name)
                def start(mode):
                    page.locator(f'[data-speaking-mode="{mode}"]').click()
                    ui('Start').click()
                def exit_session():
                    ui('Exit').click()
                    expect(ui('Setup')).to_be_visible()

                start('practice')
                for n in range(7):
                    expect(ui('SurveyCount')).to_have_text(f'{n+1} / 7')
                    expect(ui('SurveyNext')).to_be_disabled()
                    ui('SurveyOptions').locator('input').first.check()
                    if n == 3:
                        ui('SurveyOptions').locator('input').nth(2).check()
                    if n == 6:
                        expect(ui('SurveySave')).to_be_checked()
                    ui('SurveyNext').click()
                expect(ui('Orientation')).to_be_visible()
                self.assertEqual(page.evaluate('saved.a.answers[3]'), [0, 2])
                exit_session()
                expect(ui('Start')).to_have_text('이전 설문 사용')
                expect(ui('SurveySummary')).to_contain_text('영화나 드라마 보기, 쇼핑하기')
                for w,h in ((320,740), (390,844), (844,390), (1280,800)):
                    page.set_viewport_size(dict(width=w,height=h))
                    actions = page.locator('#speakingSetup .speaking-actions button:visible')
                    expect(actions).to_have_count(3)
                    expect(ui('Start')).to_have_css('font-weight', '400')
                    expect(ui('Title')).to_have_css('font-weight', '400')
                    self.assertIn('Gowun Dodum',ui('Start').evaluate('el=>getComputedStyle(el).fontFamily'))
                    self.assertTrue(actions.evaluate_all("""buttons=>buttons.every((b,i)=>{
                      const r=b.getBoundingClientRect(),prev=i&&buttons[i-1].getBoundingClientRect();
                      return r.left>=0&&r.right<=innerWidth+1&&r.height>=44&&b.scrollWidth<=b.clientWidth+1&&
                       (!i||r.left>=prev.right+6||r.top>=prev.bottom+6);
                    })"""))
                ui('SurveyEdit').click()
                expect(ui('SurveyOptions').locator('input').first).to_be_checked()
                ui('SurveyOptions').locator('input').nth(1).check()
                for _ in range(7):
                    ui('SurveyNext').click()
                self.assertEqual(page.evaluate('saved.a.answers[0]'), [1])
                self.assertEqual(page.evaluate('saved.a.answers[3]'), [0,2])
                exit_session()
                ui('SurveyNew').click()
                expect(ui('SurveyNext')).to_be_disabled()
                ui('SurveyBack').click()
                expect(ui('SurveyEdit')).to_be_visible()
                for mode, adjustment, length in [('exam', -1, 12), ('practice', 1, 15)]:
                    start(mode)
                    expect(ui('Orientation')).to_be_visible()
                    if mode == 'exam':
                        # Missing choices are named beside the start button, never a dead grey button.
                        ui('BeginExam').click()
                        expect(ui('StartBar').locator('#speakingStatus')).to_have_text('내 말하기 수준을 선택해 주세요.')
                        ui('AssessmentOptions').locator('input').nth(2).check()
                        # The goal is optional. Every level is explained below the choices.
                        expect(ui('OpicGoal').get_by_label('정하지 않음')).to_be_checked()
                        expect(ui('OpicGoalNote').locator('li')).to_have_count(9)
                        ui('OpicGoal').locator('input[value=IH]').check()
                        expect(ui('OpicGoalNote').locator('.selected')).to_contain_text('예상 밖')
                        page.evaluate('denied=true')
                        ui('BeginExam').click()
                        expect(ui('Status')).to_contain_text('마이크를 사용할 수 없어요')
                        expect(ui('Orientation')).to_be_visible()
                        page.evaluate('denied=false')
                        ui('SampleMic').click()
                        expect(ui('SampleMic')).to_have_text('✓ 마이크 준비됨')
                    else:
                        # A second session starts from the previous choices.
                        expect(ui('AssessmentOptions').locator('input').nth(2)).to_be_checked()
                        expect(ui('OpicGoal').locator('input[value=IH]')).to_be_checked()
                    ui('BeginExam').click()
                    expect(ui('Prompt')).to_have_text('To begin, please introduce yourself.')
                    for _ in range(7):
                        ui('Skip').click()
                    page.locator(f'[data-speaking-adjustment="{adjustment}"]').click()
                    for n in range(8,length+1):
                        expect(ui('QuestionNumber')).to_have_text(f'{n} / {length}')
                        ui('Skip').click()
                    expect(ui('Review')).to_be_visible()
                    expect(ui('Recordings').locator(':scope > details > summary').nth(10)).to_contain_text('Role-play: ask questions')
                    expect(ui('Recordings').locator(':scope > details > summary').nth(11)).to_contain_text('Role-play: solve a problem')
                    ui('Restart').click()
                    expect(ui('Start')).to_have_text('이전 설문 사용')
                self.assertEqual(page.evaluate('saved.a.revision'),2)
                self.assertFalse(page.evaluate("JSON.stringify(transfers).includes('answers')"))
                start('exam')
                ui('OrientationBack').click()
                ui('SurveyOptions').locator('input').last.check()
                page.evaluate('fail=true')
                ui('SurveyNext').click()
                expect(ui('Orientation')).to_be_visible()
                expect(ui('Status')).to_contain_text('저장을 확인하지 못했어요')
                self.assertEqual(page.evaluate('saved.a.revision'),2)
                page.evaluate("fail=false;student={id:'b'};studioSpeakingSimulation.sync()")
                expect(ui('SurveyEdit')).to_be_hidden()
                start('practice')
                expect(ui('SurveyNext')).to_be_disabled()
                ui('SurveyBack').click()
                page.evaluate("student={id:'a'};studioSpeakingSimulation.sync()")
                expect(ui('SurveyEdit')).to_be_visible()
                page.locator('[data-speaking-exam=toss]').click()
                expect(ui('SurveyEdit')).to_be_hidden()
                expect(ui('SurveyNew')).to_be_hidden()
                self.assertEqual(errors,[])
            finally:
                browser.close()
