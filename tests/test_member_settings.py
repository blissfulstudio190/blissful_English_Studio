"""Exercise the signed-in profile with synthetic responses and the real script bundles."""
from datetime import date
from pathlib import Path
import os
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import sync_playwright, expect

from studio_assets import public_scripts, public_styles, startup_shell
from studio_shortcut_icons import studio_footer_wordmark_png, studio_footer_wordmark_webp


class MemberSettings(unittest.TestCase):
    maxDiff = None

    def test_sibling_tabs_deep_links_populated_controls_and_reflow(self):
        shell = startup_shell(date(2026, 12, 22), (), 'student')
        assets = {f'/studio-assets/{key}-{digest}.js': body
                  for key, (digest, body, _) in public_scripts().items()}
        assets[f'/studio-assets/styles-{public_styles()[0]}.css'] = public_styles()[1]
        responses = {
            '/api/config': dict(business=[]),
            '/api/student/me': dict(teacher=False, student=dict(
                id='sample', name='Sample', email='sample@example.invalid', verified=True)),
            '/api/student/passes': dict(orders=[]),
        }
        garden = dict(audience='friends', fail=False, calls=[], state='none')
        def friends(route):
            data = route.request.post_data_json
            garden['calls'].append(data)
            if data['action'] == 'search' and data['query']=='Mina':
                return route.fulfill(json=dict(people=[dict(name='Mina',code='1'*16,state=garden['state'])]))
            if data['action'] == 'request':
                garden['state']='requested'
                return route.fulfill(json=dict(state='requested'))
            if data['action'] == 'scope':
                if garden['fail']:
                    return route.fulfill(status=503,json=dict(error='잠시 후 다시 시도해 주세요.'))
                garden['audience'] = data['audience']
            return route.fulfill(json=dict(code='0'*16,audience=garden['audience'],
                                           discoverable=False,people=[],count=0,pots=[],phase=0,seed="sample",growing_place=0))
        def serve(route):
            url = urlsplit(route.request.url)
            if url.hostname != 'studio.test':
                return route.abort()
            if url.path == '/':
                return route.fulfill(body=shell,content_type='text/html; charset=utf-8')
            if url.path=='/blissful-footer-wordmark.webp':
                return route.fulfill(content_type='image/webp',body=studio_footer_wordmark_webp())
            if url.path=='/blissful-footer-wordmark.png':
                return route.fulfill(content_type='image/png',body=studio_footer_wordmark_png())
            if url.path in assets:
                return route.fulfill(body=assets[url.path],
                                     content_type='text/css' if url.path.endswith('.css') else 'application/javascript')
            if url.path == '/api/friends':
                return friends(route)
            if url.path.startswith('/api/'):
                return route.fulfill(json=responses.get(url.path,dict(
                    items=[],records=[],orders=[],messages=[],notifications=[])))
            return route.fulfill(status=204)

        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page(service_workers='block')
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.route('**/*',serve)
            page.set_default_timeout(45000)
            page.goto('https://studio.test/?page=profile&tab=learning',wait_until='domcontentloaded')
            tabs = page.locator('#profile [data-profile-submenu=settings]')
            expect(tabs.locator('button:visible')).to_have_text(['읽기 음성','학습 팝업','알림','계정 공개'])
            expect(page.locator('#profileStudyNoticeSettings')).to_be_visible()
            expect(page.locator('#profileSpeechSettings')).to_be_hidden()
            expect(page.locator('#profileSpeechSettings input[type=checkbox]')).to_have_count(0)
            options = page.locator('#profileStudyNoticeSettings .study-notice-option input')
            expect(options).to_have_count(11)
            expect(page.locator('#profileStudyNoticeSettings')).to_contain_text('콘텐츠 · AI 답변 교정')
            master = options.first
            expect(master).to_have_accessible_name('전체 선택')
            expect(page.locator('#profileStudyNoticeSettings')).to_contain_text('OPIc / TOSS')
            check = options.nth(1)
            check.click()
            expect(page.locator('dialog.azure-reading-consent')).to_be_visible()
            page.get_by_role('button',name='취소',exact=True).click()
            expect(check).not_to_be_checked()
            master.click()
            expect(page.locator('.study-notice-review details')).to_have_count(10)
            page.keyboard.press('Escape')
            expect(master).not_to_be_checked()
            master.click()
            page.get_by_role('button',name='모두 동의하고 저장').click()
            expect(master).to_be_checked()
            check.click()
            expect(master).to_have_js_property('indeterminate',True)
            master.click()
            expect(page.locator('.study-notice-review details')).to_have_count(1)
            page.get_by_role('button',name='모두 동의하고 저장').click()
            expect(master).to_be_checked()
            master.click()
            expect(page.locator('#profileStudyNoticeSettings input:checked')).to_have_count(0)
            page.locator('#profileMainMenu').get_by_text('프로필').click()
            # Personal details stand alone, keep a direct address and hide the Settings choices.
            self.assertTrue(page.url.endswith('&tab=personal'))
            expect(tabs).to_be_hidden()
            name = page.locator('#profileName')
            name.fill('Pending name')
            # The Greenhouse audience is edited on the Greenhouse, never a second time here.
            expect(page.locator('#profileGarden')).to_have_count(0)
            page.evaluate("()=>window.studioFriends.mount({audience:'friends'})")
            audience = page.locator('#learningGarden .garden-heading select')
            expect(audience.locator('option')).to_have_text(['나만 보기','팔로워만','회원 전체','전체 공개 (비회원 포함)'])
            for scope in ['private','members','public','friends','private']:
                audience.select_option(scope,force=True)
                expect(audience).to_be_enabled()
                self.assertEqual(garden['audience'],scope)
            # A failed save must show the audience that is still in effect.
            garden['fail'] = True
            audience.select_option('public',force=True)
            expect(page.locator('#learningGarden .garden-audience-notice')).to_contain_text('다시 시도')
            expect(audience).to_have_value('private')
            garden['fail'] = False
            expect(name).to_have_value('Pending name')
            page.locator('#profileMainMenu').get_by_text('설정').click()
            expect(page.locator('#profileSpeechSettings')).to_be_visible()
            tabs.get_by_text('알림').click()
            self.assertTrue(page.url.endswith('&tab=notifications'))
            expect(page.locator('#notificationCard')).to_be_visible()
            expect(page.locator('#withdrawDetails')).to_be_hidden()
            expect(name).to_be_hidden()
            for width,height in [(1366,850),(320,740),(390,844),(844,390),(640,420)]:
                page.set_viewport_size(dict(width=width,height=height))
                page.evaluate("()=>{document.documentElement.style.zoom=innerWidth===640?'2':''}")
                with self.subTest(width=width):
                    for pane in ['voice','learning','notifications','privacy']:
                        metrics = page.evaluate("""key=>{
                            selectProfilePane(key);
                            const nav=document.querySelector('[data-profile-submenu=settings]');
                            const tabs=[...nav.querySelectorAll('button')];
                            const first=tabs[0].getBoundingClientRect();
                            const panel=document.querySelector('#profile');
                            return {
                              active: panel.dataset.activePane,
                              pressed: tabs.filter(t=>t.getAttribute('aria-pressed')==='true').map(t=>t.dataset.profilePane),
                              fits:panel.scrollWidth<=panel.clientWidth+1 && tabs.every(t=>{
                                const rect=t.getBoundingClientRect();
                                return rect.height>=44&&Math.abs(rect.width-first.width)<1&&
                                  Math.abs(rect.height-first.height)<1&&t.scrollWidth<=t.clientWidth+1&&
                                  Math.abs(rect.top-first.top)<1;
                              })
                            }
                        }""",pane)
                        self.assertEqual(metrics,dict(active=pane,pressed=[pane],fits=True),(width,pane,metrics))
                        if os.environ.get('STUDIO_MEMBER_PREVIEW') and width in (390,1366) and pane in ('voice','learning'):
                            page.mouse.move(0,0)
                            page.screenshot(path=str(Path(os.environ['STUDIO_MEMBER_PREVIEW']) /
                                                     f'Member_settings_{pane}_{width}.png'))
            page.evaluate("selectProfilePane('personal')")
            expect(name).to_have_value('Pending name')
            page.evaluate("view('profile',false,{settingsTab:'notifications'})")
            expect(page.locator('#profileNotifications')).to_be_visible()
            # An account without any Settings choice gets no empty 설정 button, and old links reach 프로필.
            choices = "[...document.querySelectorAll('[data-profile-submenu=settings] button')]"
            page.evaluate("()=>{for(const b of "+choices+")b.hidden=true;selectProfilePane('voice')}")
            expect(page.locator('#profileMainMenu [data-profile-pane=settings]')).to_be_hidden()
            expect(page.locator('#profile')).to_have_attribute('data-active-pane','personal')
            page.evaluate("()=>{"+choices+"[1].hidden=false;selectProfilePane('settings')}")
            expect(page.locator('#profileMainMenu [data-profile-pane=settings]')).to_be_visible()
            expect(page.locator('#profile')).to_have_attribute('data-active-pane','learning')
            page.evaluate("view('profile',false,{settingsTab:'notifications'})")
            # Favbread tabs match the My Profile destination buttons at rest, hover and selected.
            page.evaluate("()=>{document.documentElement.style.zoom=''}")
            look = '''e=>{const s=getComputedStyle(e);return Object.fromEntries(
                ['backgroundColor','color','borderTopColor','borderBottomColor','borderBottomWidth',
                 'borderTopLeftRadius','boxShadow','outlineStyle','outlineColor'].map(k=>[k,s[k]]))}'''
            def states(selected, idle):
                page.mouse.move(0,0)
                page.wait_for_timeout(300)  # Let color transitions finish.
                found = [selected.evaluate(look),idle.evaluate(look)]
                idle.hover()
                page.wait_for_timeout(300)
                return found+[idle.evaluate(look)]
            for width in (1366,390):
                page.set_viewport_size(dict(width=width,height=800))
                page.evaluate("view('profile');selectProfilePane('history')")
                menu = page.locator('#profileMainMenu')
                # On a phone those six are in ☰.
                expected = states(menu.locator('[data-profile-pane=history]'),menu.locator('[data-profile-pane=certificates]')) if width>600 else None
                page.evaluate("studioFriends.openTab('followers')")
                tabs = page.locator('.neighbor-tabs>button:visible')
                actual = states(tabs.filter(has_text='Followers'),tabs.filter(has_text='Following'))
                if expected:self.assertEqual(actual,expected,width)
                self.assertNotEqual(actual[1]['backgroundColor'],actual[2]['backgroundColor'])
                self.assertEqual(actual[0]['boxShadow'],'none')
                self.assertTrue(tabs.evaluate_all("es=>es.every(e=>e.offsetHeight>=44&&e.scrollWidth<=e.clientWidth+1)"))
                if os.environ.get('STUDIO_MEMBER_PREVIEW'):
                    page.screenshot(path=str(Path(os.environ['STUDIO_MEMBER_PREVIEW'])/f'Neighbors_{width}.png'))
            for width in (1277,390):
                page.set_viewport_size(dict(width=width,height=644))
                page.evaluate("view('passes')")
                ref=page.locator('#passes').bounding_box()
                page.evaluate("view('profile');selectProfilePane('personal')")
                box=page.locator('#profile .profile-grid').bounding_box()
                for axis in ('x','width'):
                    self.assertAlmostEqual(box[axis],ref[axis],delta=1)
                if os.environ.get('STUDIO_MEMBER_PREVIEW'):
                    page.screenshot(path=str(Path(os.environ['STUDIO_MEMBER_PREVIEW'])/f'Profile_{width}.png'))
                garden['state']='none'
                page.get_by_role('button',name='친구 추가').click()
                search=page.locator('.friend-search input:visible')
                expect(search).to_be_focused()
                search.fill('Sample')
                search.press('Enter')
                expect(page.locator('.friend-results:visible')).to_contain_text('검색 결과가 없어요')
                search.fill('Mina')
                search.press('Enter')
                page.get_by_role('button',name='Mina 팔로우',exact=True).click()
                expect(page.get_by_role('button',name='Mina 팔로우 요청 취소')).to_be_visible()
            page.evaluate("student.id='another';navigationPreferences();window.studioFriends.sync()")
            expect(page.locator('#profileGarden select')).to_have_count(0)
            self.assertEqual(page.evaluate('navigationPreferences().profile'),'history')
            self.assertEqual(errors,[])
