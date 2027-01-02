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
        const usage={month:'2026-12',services:[
          {id:'openai',label:'OpenAI',currency:'USD',maximum:100000,limit:9000,used:7450,previous:1820},
          {id:'azure_voice',label:'Azure 음성 생성',currency:'USD',maximum:100000,limit:3600,used:812,previous:0},
          {id:'azure_pronunciation',label:'Azure 발음 확인',currency:'USD',maximum:100000,limit:null,used:135,previous:0},
          {id:'sms',label:'인증 문자',currency:'KRW',maximum:1000000,limit:null,used:1260,previous:0}],
          counts:[{label:'카드 청구서',count:12},{label:'현금영수증',count:8}]};
        const api=async(path,data)=>{
          calls.push([path,data]);
          if(path==='admin/paid-services'){if(data)usage.services.find(r=>r.id===data.service).limit=data.limit;return structuredClone(usage);}
          if(data&&path==='admin/bank-test-members'&&window.testMembers){window.testMembers.find(m=>m.id===data.owner).enabled=data.enabled;return {ok:true};}
          if(data)throw Error('Unexpected update');
          if(path==='admin/calendar/status')return {enabled:true,configured:true,failed:0,pending:0};
          if(path==='config')return {cardRequestEnabled:true,cardInvoiceAuto:true,bankTransferEnabled:!window.bankStatus,
            bankAutoEnabled:!window.bankStatus,cashReceiptEnabled:false,clientKey:'never-render-this'};
          if(path==='admin/bank-test-members')return {members:window.testMembers||[
            {id:'1',email:'a-very-long-synthetic-email-address@example.invalid',name:'테스트',enabled:true}]};
          if(path==='admin/storage')return window.storage||{total_bytes:1073741824,free_bytes:880803840,used_percent:18,
            warning:'normal',database_bytes:41943040,backup_bytes:125829120,manage_url:'https://dashboard.render.com/web/srv-example'};
          if(path==='admin/system-status')return window.bankStatus||{checks:[],incidents:[],unresolved_payments:0};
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
    def test_bank_test_list_shows_only_designated_members(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = settings_fixture(browser)
            page.set_viewport_size({'width':390,'height':844})
            page.evaluate("""()=>{window.testMembers=[['가나','a',true],['다라','b',true],['마바','c',false],['사아','d',false]]
              .map(([name,id,enabled])=>({id,name,email:id+'@example.invalid',enabled}));}""")
            page.locator('#bankTestMemberPanel > summary').click()
            rows, search = page.locator('#bankTestMembers .admin-row'), page.locator('#bankTestMemberSearch')
            expect(rows).to_have_count(2)
            expect(page.locator('#bankTestMembers')).not_to_contain_text('마바')
            search.fill('마바')
            expect(rows).to_have_count(3)
            rows.filter(has_text='마바').get_by_role('button').click()
            expect(search).to_have_value('')
            expect(rows).to_have_count(3)
            rows.filter(has_text='마바').get_by_role('button').click()
            expect(rows).to_have_count(2)
            search.fill('없는 이름')
            expect(page.locator('#bankTestMemberStatus')).to_have_text('추가할 회원이 없습니다.')
            search.fill('')
            self.assertFalse(page.evaluate('document.documentElement.scrollWidth>innerWidth'))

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
            expect(page.locator('#bankTestMembers')).to_contain_text('테스트 권한 해제')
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
                                  ['config','admin/calendar/status'] * 3 + ['admin/bank-test-members','admin/paid-services','admin/storage'])

    def test_payssam_card_is_open_only_while_a_sign_in_is_needed(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = settings_fixture(browser)
            page.evaluate("""()=>{
              window.payssam={available:true,needed:true};window.qaIdentity=()=>'teacher';window.refreshSiteNotices=()=>{};
              window.setStudioNotice=(node,text)=>{node.textContent=text};
              const other=api;window.payssamApi=async(path,data)=>path!=='admin/payssam-connect'?other(path,data):
                !data?structuredClone(payssam):data.action==='start'?{step:'login',notice:'',token:'t'}:{step:'connected',notice:''};
            }""")
            page.add_script_tag(content=source('frontend/js/payssam-connect.js').replace('api(', 'payssamApi('))
            card, state = page.locator('#payssamConnectCard'), page.locator('#payssamConnectState')
            enter = "selectTeacherSettingsTab('profile');selectTeacherSettingsTab('integrations')"
            page.evaluate(enter)
            expect(state).to_have_text('다시 연결 필요')
            expect(card).to_have_attribute('open', '')
            # Coming back to the tab must not close a sign-in that has begun.
            page.locator('#payssamConnectStart').click()
            page.locator('#payssamConnectLogin [name=name]').fill('teacher')
            page.evaluate('payssam.needed=false')
            page.evaluate(enter)
            expect(state).to_have_text('연결됨')
            expect(page.locator('#payssamConnectLogin')).to_be_visible()
            page.locator('#payssamConnectLogin [name=password]').fill('synthetic')
            page.locator('#payssamConnectLogin').get_by_role('button', name='로그인').click()
            expect(card).not_to_have_attribute('open', '')
            expect(card.locator('summary')).to_be_focused()
            # Connected: folded on entry, and it stays open when the teacher opens it.
            page.evaluate(enter)
            expect(card).not_to_have_attribute('open', '')
            card.locator('summary').click()
            page.wait_for_timeout(200)
            expect(card).to_have_attribute('open', '')
            expect(page.locator('#payssamConnectStart')).to_have_text('연결됨')
            expect(page.locator('#payssamConnectStart')).to_be_disabled()
            page.evaluate('payssam.needed=true')
            page.evaluate(enter)
            expect(page.locator('#payssamConnectStart')).to_have_text('다시 연결')
            expect(page.locator('#payssamConnectStart')).to_be_enabled()
            page.evaluate('payssam.needed=false')
            page.evaluate(enter)
            expect(card).not_to_have_attribute('open', '')

    def test_stopped_deposit_checks_are_not_shown_as_switched_off(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = settings_fixture(browser)
            expect(page.locator('#teacherBankMode')).to_have_text('자동 입금 확인')
            sync = {'mode': 'automatic', 'checked': 1797605766}
            for status, text in (
                    ({'bankapi_auto_enabled': True, 'bankapi_sync': sync}, '입금 확인 끊김 · 마지막 2026-12-21'),
                    ({'bankapi_auto_enabled': True, 'bankapi_sync': None}, '입금 확인 기록 없음'),
                    ({'bankapi_auto_enabled': False, 'bankapi_sync': sync}, '사용 안 함'),
                    ({}, '확인 불가')):
                with self.subTest(text=text):
                    page.evaluate('status=>{window.bankStatus=status}', status)
                    page.set_viewport_size({'width': 320, 'height': 800})
                    page.evaluate("selectTeacherSettingsTab('integrations')")
                    expect(page.locator('#teacherBankMode')).to_have_text(text)
                    self.assertTrue(page.evaluate(
                        "document.querySelector('#teacherPaymentServices').scrollWidth<=document.querySelector('#teacherPaymentServices').clientWidth"))

    def test_paid_services_are_visible_and_limits_save_inline(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = settings_fixture(browser)
            page.evaluate("selectTeacherSettingsTab('system')")
            card = page.locator('#paidServicesCard')
            rows = card.locator('#paidServices .paid-service')
            expect(rows).to_have_count(4)
            openai, sms = rows.nth(0), rows.nth(3)
            field, save = openai.get_by_label('OpenAI 월 한도 ($)'), openai.locator('button')
            expect(openai).to_contain_text('$74.50 / $90.00')
            expect(openai).to_contain_text('$15.50 남음 · 82% 사용 · 지난달 $18.20')
            expect(openai.locator('progress')).to_have_attribute('data-level', 'high')
            expect(sms).to_contain_text('1,260원')
            expect(sms.locator('progress')).to_be_hidden()
            expect(card).to_contain_text('1월 1일 초기화')
            expect(card).to_contain_text('카드 청구서 12건 · 현금영수증 8건')
            expect(save).to_be_disabled()
            field.fill('150')
            sms.get_by_label('인증 문자 월 한도 (원)').fill('5000')
            # Leaving the tab, or saving another service, keeps an unsaved amount.
            page.evaluate("selectTeacherSettingsTab('profile');usage.services[0].used=8000;selectTeacherSettingsTab('system')")
            expect(openai).to_contain_text('$80.00 / $90.00')
            sms.locator('button').click()
            expect(sms).to_contain_text('1,260원 / 5,000원')
            expect(card).to_contain_text('인증 문자 한도를 저장했습니다.')
            expect(field).to_have_value('150')
            field.press('Enter')
            expect(openai).to_contain_text('$80.00 / $150.00')
            self.assertEqual(page.evaluate("calls.at(-1)"), ['admin/paid-services', {'service': 'openai', 'limit': 15000}])
            field.fill('50')
            save.click()
            expect(openai).to_contain_text('한도 도달 · 사용 중지됨')
            field.fill('')
            expect(save).to_have_text('한도 없이 저장')
            save.click()
            expect(openai).to_contain_text('한도 없음')
            page.evaluate("document.getElementById('teacherLogout').click()")
            expect(rows).to_have_count(0)

    def test_storage_sits_with_paid_services_and_warns_when_low(self):
        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = settings_fixture(browser)
            page.evaluate("selectTeacherSettingsTab('system')")
            storage = page.locator('#paidServicesCard #storageUsage')
            expect(storage).to_contain_text('184MB / 1GB')
            expect(storage).to_contain_text('840MB 남음 · 17% 사용')
            expect(storage).to_contain_text('글·사진·문서 40MB · 백업 120MB')
            expect(storage.locator('progress')).to_have_attribute('data-level', 'ok')
            expect(storage.get_by_role('link', name='Render에서 늘리기')).to_have_attribute('rel', 'noopener noreferrer')
            page.evaluate("""window.storage={total_bytes:1073741824,free_bytes:118111600,used_percent:89,warning:'high',
                database_bytes:83886080,backup_bytes:838860800,manage_url:null};selectTeacherSettingsTab('system')""")
            expect(storage).to_contain_text('80% 경고: 저장 공간 점검')
            expect(storage.locator('progress')).to_have_attribute('data-level', 'full')
            page.evaluate("""Object.assign(window.storage,{free_bytes:53687091,used_percent:95,warning:'critical'});
                selectTeacherSettingsTab('system')""")
            expect(storage).to_contain_text('90% 긴급: 즉시 저장 공간 점검')
            expect(storage.locator('progress')).to_have_attribute('data-level', 'full')
            expect(storage.get_by_role('link')).to_have_count(0)
            page.evaluate("document.getElementById('teacherLogout').click()")
            expect(storage).to_be_hidden()
            expect(storage).to_be_empty()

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
