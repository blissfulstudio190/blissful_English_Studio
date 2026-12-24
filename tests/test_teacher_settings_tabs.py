"""Real settings forms and full CSS, with synthetic read-only service responses."""
from pathlib import Path
import re
import unittest
from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


def source(path):
    return (ROOT / path).read_text(encoding='utf-8')


def settings_fixture(browser):
    styles = ''.join(source(path) for path in re.findall(
        r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source('static/index.html')))
    profile = source('frontend/pages/teacher-profile.html').replace(
        'class="hidden" id="teacherProfile"', 'id="teacherProfile"', 1)
    page = browser.new_page(service_workers='block')
    page.route('**/*', lambda route: route.fulfill(content_type='text/html',body='<html></html>')
               if route.request.resource_type == 'document' else route.abort())
    page.goto('https://studio.test/?page=teacher-profile&tab=integrations',wait_until='domcontentloaded')
    page.set_content('<!doctype html><html lang="ko"><head>' + styles +
                     '</head><body class="teacher-workspace"><button id="teacherLogout">Logout</button>'
                     '<main class="wrap">' + profile + '</main></body></html>',wait_until='domcontentloaded')
    page.add_script_tag(content=source('frontend/js/ui-controls.js'))
    page.add_script_tag(content="""
        const $=query=>document.querySelector(query),config={},calls=[],local=false;
        let admin=true,student=null,currentStudioView='teacherProfile',stops=0;
        function stopTeacherProfileVoice(){ stops++; }
        const usage={month:'2026-12',used_usd:74.5,limit_usd:90,history:[{month:'2026-11',used_usd:18.2}]};
        const api=async(path,data)=>{
          calls.push([path,data]);
          if(path==='admin/ai-usage'){if(data)usage.limit_usd=data.limit_cents/100;return structuredClone(usage);}
          if(data)throw Error('Unexpected update');
          if(path==='admin/calendar/status')return {enabled:true,configured:true,failed:0,pending:0};
          if(path==='config')return {cardRequestEnabled:true,cardInvoiceAuto:true,bankTransferEnabled:true,
            bankAutoEnabled:true,cashReceiptEnabled:false,clientKey:'never-render-this'};
          if(path==='admin/bank-test-members')return {members:[
            {id:'1',email:'a-very-long-synthetic-email-address@example.invalid',name:'테스트',enabled:false}]};
          if(path==='admin/system-status')return {checks:[],incidents:[],unresolved_payments:0};
          throw Error('Unexpected request');
        };
        const seoulTimestamp=()=> '2026-12-21';
        $('#teacherProfileSpeechVoice').add(new Option('Microsoft Natural English (preferred)','example'));
        $('#teacherQaDevice').textContent='이메일 발송 설정 완료';
    """)
    page.add_script_tag(content=source('frontend/js/workspace-ui.js').split('// Shared text + icon',1)[0])
    page.add_script_tag(content=source('frontend/js/system-status.js'))
    page.evaluate("selectTeacherSettingsTab(new URL(location.href).searchParams.get('tab'))")
    return page


class TeacherSettings(unittest.TestCase):
    def test_teacher_tabs_and_sensitive_state(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = settings_fixture(browser)
            tabs = page.get_by_role('tab')
            expect(tabs).to_have_text(['프로필', '학습', '알림', '연동', '시스템'])
            expect(page.get_by_role('tabpanel')).to_have_count(1)
            expect(page.locator('#teacherInvoiceMode')).to_have_text('자동 발송')
            expect(page.locator('#teacherCalendarSyncStatus')).to_contain_text('자동 연동 사용 중')
            expect(page.locator('#teacherBankMode')).to_have_text('자동 입금 확인')
            expect(page.locator('#teacherReceiptMode')).to_have_text('사용 안 함')
            expect(page.locator('#teacherPaymentServices')).not_to_contain_text('never-render-this')
            expect(page.locator('#teacherProfile a[href="/admin/question-bank"],#teacherPreviewCard')).to_have_count(0)
            expect(page.locator('#systemStatusPanel #bankTestMemberPanel')).to_have_count(0)
            page.locator('#bankTestMemberPanel > summary').click()
            expect(page.locator('#bankTestMembers')).to_contain_text('테스트 계정 지정')
            tabs.nth(3).press('ArrowRight')
            expect(tabs.nth(4)).to_be_focused()
            expect(page.locator('#databaseBackupPanel')).to_be_visible()
            page.locator('#databaseBackupPanel > summary').click()
            page.locator('#adminBackupPassword').fill('synthetic')
            tabs.nth(4).press('Home')
            expect(page.locator('#adminBackupPassword')).to_have_value('')
            expect(page.locator('#teacherIdentityForm')).to_be_visible()
            username = page.locator('#teacherIdentityForm input[name=username]')
            username.fill('draft_name')
            tabs.nth(1).click()
            expect(page.locator('#teacherProfileSpeechSettings')).to_be_visible()
            expect(page.locator('#teacherStudyNoticeCard')).to_be_visible()
            tabs.nth(2).click()
            expect(page.locator('#teacherQaPrefsForm')).to_be_visible()
            self.assertTrue(page.url.endswith('&tab=notifications'))
            self.assertEqual(page.evaluate('stops'), 1)
            tabs.first.click()
            expect(username).to_have_value('draft_name')
            self.assertTrue(page.url.endswith('?page=teacher-profile'))
            # Returning via the tab and then via a workspace deep link each refreshes once.
            tabs.nth(3).click()
            page.wait_for_function("calls.filter(([path])=>path==='admin/calendar/status').length===2")
            page.evaluate("selectTeacherSettingsTab('integrations')")
            self.assertFalse(page.evaluate("admin=false;selectTeacherSettingsTab('system')"))
            self.assertCountEqual(page.evaluate("calls.map(([path])=>path)"),
                                  ['config','admin/calendar/status'] * 3 + ['admin/bank-test-members','admin/ai-usage'])

    def test_ai_usage_is_visible_and_the_limit_saves_inline(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = settings_fixture(browser)
            page.evaluate("selectTeacherSettingsTab('system')")
            card = page.locator('#aiUsageCard')
            field, save = card.get_by_label('월 한도 (USD)'), card.get_by_role('button', name='저장')
            expect(card).to_contain_text('$74.50 / $90.00')
            expect(card).to_contain_text('$15.50 남음 · 82% 사용 · 1월 1일 초기화')
            expect(card.locator('progress')).to_have_attribute('data-level', 'high')
            expect(card.locator('#aiUsageHistory')).to_have_text('2026.11$18.20')
            expect(save).to_be_disabled()
            field.fill('150')
            # Leaving and returning keeps an unsaved amount and refreshes usage.
            page.evaluate("selectTeacherSettingsTab('profile');usage.used_usd=80;selectTeacherSettingsTab('system')")
            expect(card).to_contain_text('$80.00 / $90.00')
            expect(field).to_have_value('150')
            save.click()
            expect(card).to_contain_text('$80.00 / $150.00')
            expect(card).to_contain_text('저장했습니다.')
            expect(save).to_be_disabled()
            self.assertEqual(page.evaluate("calls.at(-1)"), ['admin/ai-usage', {'limit_cents': 15000}])
            field.fill('50')
            field.press('Enter')
            expect(card).to_contain_text('한도에 도달해 새 AI 요청이 중지됐어요')
            page.evaluate("document.getElementById('teacherLogout').click()")
            expect(card).not_to_contain_text('$80.00')

    def test_tabs_fit_populated_views(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = settings_fixture(browser)
            for width, height in [(1440, 900), (320, 740), (390, 844), (844, 390), (640, 420)]:
                page.set_viewport_size(dict(width=width,height=height))
                for key in ['profile','learning','notifications','integrations','system']:
                    with self.subTest(width=width,tab=key):
                        page.evaluate("""key=>{
                          selectTeacherSettingsTab(key);
                          for(const card of document.querySelectorAll('[role=tabpanel]:not([hidden]) details.card'))
                             card.open=true;
                        }""",key)
                        metrics = page.evaluate("""()=>{
                          const tabs=[...document.querySelectorAll('#teacherSettingsTabs>button')];
                          const b=tabs[0].getBoundingClientRect();
                          const issue=tabs.find(t=>{
                            const r=t.getBoundingClientRect();
                            return Math.abs(r.y-b.y)>1 || Math.abs(r.width-b.width)>1 || r.height<44 ||
                              r.width<44 || t.scrollWidth>t.clientWidth+1 || getComputedStyle(t).fontWeight!=='400';
                          });
                          const actions=document.querySelector('#teacherProfile>[role=tabpanel]:not([hidden]) :is(#teacherIdentityForm .board-actions,.compact-voice-row,#teacherCalendarSyncCard .board-actions)');
                          if(actions){
                            const [a,b]=[...actions.querySelectorAll('button')].map(el=>el.getBoundingClientRect());
                            if(Math.abs(a.width-b.width)>1||Math.abs(a.height-b.height)>1||a.height<44)
                              return ['Unequal action sizes',a.width,b.width,a.height,b.height];
                          }
                          const clipped=[...document.querySelectorAll('#teacherProfile *')].filter(
                            el=>el.getBoundingClientRect().right>document.documentElement.clientWidth+1 && el.getClientRects().length);
                          return [issue?.textContent||'',Math.max(0,document.documentElement.scrollWidth-document.documentElement.clientWidth),
                                  clipped.map(e=>e.id||e.className||e.localName).slice(0,6)];
                        }""")
                        self.assertEqual(metrics,['',0,[]])
