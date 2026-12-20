"""Populated OPIc setup and replay using real scripts and a synthetic member."""
import os
import re
import unittest
from pathlib import Path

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
            '<main class="wrap"><section id="myLessons">' + panel.replace('class="hidden"', '', 1) + '</main>')


def scripts():
    return '\n;'.join((ROOT / 'frontend/js' / name).read_text() for name in
                      ('ui-controls.js', 'speaking-question-bank.js', 'speaking-exam-data.js', 'speaking-simulation.js'))


FIXTURE = """
let student={id:'a'}, admin=false, config={}, publicPage=false, currentStudioView='myLessons';
const speakingPassages=()=>({stop(){}}), suspendInlineStudy=()=>{};
Object.defineProperty(navigator,'mediaDevices',{value:{getUserMedia(){throw Error('unexpected capture')}}});
window.MediaRecorder=class {};
const saved={}, transfers=[];
let fail=false;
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


class OpicFlow(unittest.TestCase):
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
                page.add_script_tag(content=FIXTURE+scripts())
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
                expect(ui('Assessment')).to_be_visible()
                self.assertEqual(page.evaluate('saved.a.answers[3]'), [0, 2])
                exit_session()
                expect(ui('Start')).to_have_text('이전 설문 사용')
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
                    expect(ui('Assessment')).to_be_visible()
                    ui('AssessmentOptions').locator('input').nth(2).check()
                    ui('OpicGoal').select_option('IH')
                    ui('AssessmentNext').click()
                    ui('BeginExam').click()
                    expect(ui('Prompt')).to_have_text('To begin, please introduce yourself.')
                    for _ in range(7):
                        ui('Skip').click()
                    page.locator(f'[data-speaking-adjustment="{adjustment}"]').click()
                    for n in range(8,length+1):
                        expect(ui('QuestionNumber')).to_have_text(f'{n} / {length}')
                        ui('Skip').click()
                    expect(ui('Review')).to_be_visible()
                    expect(ui('Recordings').locator('summary').nth(10)).to_contain_text('Role-play: ask questions')
                    expect(ui('Recordings').locator('summary').nth(11)).to_contain_text('Role-play: solve a problem')
                    ui('Restart').click()
                    expect(ui('Start')).to_have_text('이전 설문 사용')
                self.assertEqual(page.evaluate('saved.a.revision'),2)
                self.assertFalse(page.evaluate("JSON.stringify(transfers).includes('answers')"))
                start('exam')
                ui('AssessmentBack').click()
                ui('SurveyOptions').locator('input').last.check()
                page.evaluate('fail=true')
                ui('SurveyNext').click()
                expect(ui('Assessment')).to_be_visible()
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
