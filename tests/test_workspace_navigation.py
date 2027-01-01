"""Integrated teacher navigation using the site's composed assets and synthetic data."""
import os
from datetime import date, timedelta
import unittest
from urllib.parse import urlsplit

from playwright.sync_api import expect, sync_playwright
from studio_assets import public_scripts, public_styles, startup_shell


class WorkspaceNavigation(unittest.TestCase):
    def test_navigation_search_attention_and_role_change(self):
        monday = date(2026, 12, 21)
        days = [dict(day=(monday+timedelta(days=i)).isoformat(), draft=None, topic=None,
                     version=str(i)) for i in range(7)]
        days[1]['draft'] = dict(topic='What made you smile?', hint='오늘의 기쁨', example='I walked to school.')
        week = dict(day=days[0]['day'], today=days[1]['day'], items=days, history=[], pending_count=1)
        attention = dict(notes=2, messages=5, direct=3, questions=2, topics=1, next_pending=days[1]['day'])
        data = {
            '/api/student/me': dict(teacher=True, student=None),
            '/api/config': dict(demo=True, business=[]),
            '/api/admin/workspace-attention': attention, '/api/admin/diary/topics': week,
            '/api/admin/diary/topics/month': dict(month='2026-12', today=days[1]['day'], items=[]),
            '/api/studio/workspace': dict(students=[dict(id='test', name='Casey', nickname='Sunny', public_id='ClassMate',
                                                         created=1700000000)], adjustments=[], items=[
                dict(kind='note', id='old', owner='test', booking='old', historical=True, title='Old lesson',
                     text='Winter diary', lesson_date='2026-12-08', lesson_start='12:00'),
                dict(kind='note', id='new', owner='test', booking='new', historical=True, title='Latest lesson',
                     text='Other notes', lesson_date='2026-12-21', lesson_start='13:00'),
            ]),
            '/api/reader/library': dict(items=[dict(id='book', name='Casey Reader')])
        }
        page_html = startup_shell(monday, (), 'teacher')
        assets = {f'/studio-assets/{key}-{h}.js': body for key, (h, body, _) in public_scripts().items()}
        assets[f'/studio-assets/styles-{public_styles()[0]}.css'] = public_styles()[1]
        errors, writes = [], []

        def serve(route):
            url = urlsplit(route.request.url)
            if url.hostname != 'studio.test':
                return route.abort()
            if url.path == '/':
                return route.fulfill(content_type='text/html; charset=utf-8', body=page_html)
            if url.path in assets:
                return route.fulfill(
                                     content_type='text/css' if url.path.endswith('.css') else 'application/javascript', body=assets[url.path])
            if url.path.startswith('/api/'):
                if route.request.method != 'GET' and url.path.startswith('/api/admin/'):
                    writes.append(url.path)
                return route.fulfill(json=data.get(url.path, dict(items=[], rows=[], students=[], orders=[],
                                        messages=[], slots=[], notifications=[], records=[], bookings=[], threads=[])))
            return route.fulfill(status=204)

        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page(viewport={'width': 1460, 'height': 900}, service_workers='block')
            page.route('**/*', serve)
            page.on('pageerror', lambda e: errors.append(str(e)))
            page.goto('https://studio.test/?page=students', wait_until='domcontentloaded')
            rail = page.locator('#teacherWorkspaceSideNav')
            def nav(key):
                return rail.locator('[data-nav-view="'+key+'"]')
            nav('content').locator('.teacher-task-count').wait_for()
            # Only the teacher's own press is remembered across a passing narrow window.
            for press in (False, True):
                details = rail.locator('details')
                if press:
                    details.locator(':scope > summary').click()
                page.set_viewport_size({'width': 1300, 'height': 900})
                page.set_viewport_size({'width': 1460, 'height': 900})
                expect(details).to_have_js_property('open', not press)
            details.locator(':scope > summary').click()
            expect(details).to_have_js_property('open', True)
            self.assertEqual(rail.locator('button').first.get_attribute('data-nav-view'), 'search')
            for label, actions in {
                'Lessons': ['extras', 'teacherNotesPage', 'teacherLibraryPage'],
                'Learning': ['content', 'teacherReaderPage'],
                'Connect': ['teacherMessagesPage', 'sevenBeatitudes'],
                'Admin': ['accountingPage'],
            }.items():
                group = rail.get_by_role('group', name=label, exact=True)
                expect(group.get_by_text(label, exact=True)).to_be_visible()
                self.assertEqual(group.locator('button').evaluate_all(
                    'buttons=>buttons.map(b=>b.dataset.navView)'), actions)
            expect(nav('extras')).to_have_css('background-color', 'rgb(238, 232, 245)')
            expect(nav('extras')).to_have_css('color', 'rgb(89, 69, 120)')
            expect(nav('teacher')).to_have_count(0)
            expect(nav('teacherProfile')).to_have_count(0)
            expect(nav('content').locator('.teacher-task-count')).to_have_text('1')
            expect(nav('teacherNotesPage').locator('.teacher-task-count')).to_have_text('2')
            expect(nav('teacherMessagesPage').locator('.teacher-task-count')).to_have_text('5')
            expect(page.locator('#dashboard').get_by_role('button',name='일기 주제 관리')).to_have_count(0)
            expect(page.locator('#teacherProfile a[href="/admin/question-bank"]')).to_have_count(0)
            # The rail owns these destinations, so the header does not repeat them beside it.
            header = page.locator('#studioHeaderNav')
            duplicates = ['extraNav', 'accountingNav', 'teacherMessagesNav', 'teacherReaderNav']
            for key in duplicates:
                expect(header.locator('#'+key)).to_be_hidden()
            expect(header.locator('#aboutNav')).to_be_hidden()
            expect(page.locator('#footerAbout')).to_be_visible()
            expect(header.locator('#adminCalendarNav')).to_be_visible()
            expect(header.locator('#teacherProfileNav')).to_have_accessible_name('My Profile')
            self.assertLess(header.locator('#adminCalendarNav').bounding_box()['x'],header.locator('#dailyNav').bounding_box()['x'])
            # The studio's menu names the services too, each with its own mark.
            for tab, name in (('#dailyNav', 'Toofish'), ('#neighborsNav', 'Treedays')):
                expect(header.locator(tab)).to_have_accessible_name(name)
                expect(header.locator(tab+'>img')).to_have_attribute('src', '/static/'+name.lower()+'-logo.svg')
            # A page without the rail keeps every destination in the header.
            page.evaluate("view('teacherReaderPage')")
            expect(rail).to_be_hidden()
            for key in duplicates:
                self.assertFalse(header.locator('#'+key).evaluate("e=>e.hidden||e.classList.contains('hidden')"), key)
            # The header and the workspace menu give one meaning one tint, and one lavender current page.
            tint = "e=>getComputedStyle(e.querySelector(':scope>svg,:scope>[data-action-icon]')).backgroundColor"
            for tab, key in (('#adminCalendarNav', 'teacher'), ('#extraNav', 'extras'), ('#accountingNav', 'accountingPage'),
                             ('#teacherMessagesNav', 'teacherMessagesPage'), ('#teacherReaderNav', 'teacherReaderPage'),
                             ('#teacherProfileNav', 'teacherProfile')):
                if key not in ('teacher','teacherProfile'):
                    self.assertEqual(header.locator(tab).evaluate(tint), nav(key).evaluate(tint), key)
                self.assertNotEqual(header.locator(tab).evaluate(tint), 'rgba(0, 0, 0, 0)', key)
            # Related destinations have related colors, never the same one.
            shades = [header.locator('#adminCalendarNav').evaluate(tint),header.locator('#teacherProfileNav').evaluate(tint)] + [nav(key).evaluate(tint) for key in ('search', 'extras', 'teacherNotesPage', 'teacherLibraryPage',
                      'content', 'teacherReaderPage', 'teacherMessagesPage', 'sevenBeatitudes', 'accountingPage')]
            self.assertEqual(len(set(shades)), len(shades), shades)
            expect(header.locator('#teacherReaderNav')).to_have_css('background-color', 'rgba(0, 0, 0, 0)')
            expect(header.locator('#teacherReaderNav .header-menu-label')).to_have_css('text-decoration-line','underline')
            expect(header.locator('#extraNav')).to_have_css('background-color', 'rgba(0, 0, 0, 0)')
            # Opening Students from the menu always starts at Nickname (A–Z).
            page.evaluate("document.querySelector('#adminStudentSort').value='new'")
            page.evaluate("view('extras')")
            expect(page.locator('#adminStudentSort')).to_have_value('name')
            expect(rail).to_be_visible()
            # A short laptop window shows every destination without scrolling the rail.
            page.set_viewport_size(dict(width=1460, height=720))
            self.assertTrue(rail.evaluate('e=>e.scrollHeight<=e.clientHeight+1'))
            page.set_viewport_size(dict(width=1460, height=900))
            # Folding is remembered after a reload, and so is opening it again.
            for opened in (False, True):
                rail.locator('summary').click()
                expect(nav('search')).to_be_visible(visible=opened)
                page.wait_for_function("v=>localStorage.getItem('studio-workspace-rail')===v",
                                       arg='open' if opened else 'folded')
                page.reload(wait_until='domcontentloaded')
                expect(rail).to_be_visible()
                expect(nav('search')).to_be_visible(visible=opened)
            nav('content').locator('.teacher-task-count').wait_for()
            rail_box = rail.bounding_box()
            for link in page.locator('footer .policyLinks a').all():
                box = link.bounding_box()
                self.assertLessEqual(box['x']+box['width'],rail_box['x'])
            if os.environ.get('WORKSPACE_UI_PREVIEW'):
                page.screenshot(path=os.environ['WORKSPACE_UI_PREVIEW']+'/navigation.png')
            # A completed lesson can add a missing note while no notice revision changes.
            attention.update(notes=3)
            page.evaluate("""()=>{
                const now=Date.now;
                try{Date.now=()=>now()+31000;refreshTeacherBadges()}
                finally{Date.now=now}
            }""")
            expect(nav('teacherNotesPage').locator('.teacher-task-count')).to_have_text('3')
            nav('content').click()
            tools = page.locator('#teacherLearningContent')
            if os.environ.get('WORKSPACE_UI_PREVIEW'):
                page.screenshot(path=os.environ['WORKSPACE_UI_PREVIEW']+'/content.png')
            expect(tools.locator('a')).to_have_attribute('href', '/admin/question-bank')
            self.assertTrue(tools.evaluate('''root=>[...root.querySelectorAll("h2,button,a")].every(el=>{
                const css=getComputedStyle(el);
                return css.fontWeight==='400'&&css.fontFamily.includes('Gowun Dodum');
            })'''))
            tools.locator('[data-workspace-action=topics]').click()
            planner = page.locator('#diaryTopicManager')
            expect(planner.locator('.topic-date')).to_have_count(31)
            planner.get_by_role('button', name='주간 · AI 추천').click()
            expect(planner.locator('.topic-row')).to_have_count(7)
            if os.environ.get('WORKSPACE_UI_PREVIEW'):
                page.screenshot(path=os.environ['WORKSPACE_UI_PREVIEW']+'/weekly.png')
            page.keyboard.press('Escape')
            nav('content').click()
            page.locator('#teacherNextPending').click()
            expect(planner.get_by_label('영어 일기 주제',exact=True)).to_have_value('What made you smile?')
            page.keyboard.press('Escape')
            attention.update(topics=0, next_pending=None)
            page.evaluate("window.dispatchEvent(new CustomEvent('studio-topics-changed'))")
            expect(nav('content').locator('.teacher-task-count')).to_have_count(0)
            nav('search').click()
            panel = page.locator('#teacherGlobalSearch')
            expect(panel.get_by_text('Recent', exact=True)).to_be_visible()
            expect(panel.locator('[data-workspace-action=topics]')).to_have_count(1)
            q = panel.locator('input')
            q.fill('소통')
            expect(panel.locator('[data-workspace-action=teacherMessagesPage]')).to_be_visible()
            expect(panel.locator('[data-workspace-action=sevenBeatitudes]')).to_be_visible()
            q.fill('Casey')
            expect(panel.get_by_text('Casey Reader')).to_be_visible()
            expect(panel.locator('button').filter(has_text='Student').get_by_text('Sunny', exact=True)).to_be_visible()
            q.fill('classmate')
            expect(panel.get_by_text('Sunny', exact=True)).to_be_visible()
            q.fill('Winter diary')
            panel.get_by_text('Old lesson',exact=True).click()
            expect(page.locator('#adminNotePreview h3').first).to_have_text('Old lesson')
            expect(page.locator('#adminAllNotesList .selected')).to_contain_text('Old lesson')
            nav('search').click()
            expect(panel.locator('#teacherGlobalResults [data-workspace-action]')).to_have_count(4)
            q.fill('오픽')
            expect(panel.locator('a')).to_have_attribute('href','/admin/question-bank')
            q.fill('일기주제')
            expect(panel.locator('[data-workspace-action=topics]')).to_have_count(1)
            q.fill('백업')
            panel.locator('[data-workspace-action=setting-system]').click()
            expect(page.locator('#databaseBackupPanel')).to_be_visible()

            # The calendar and its nav badge must follow the same saved note status.
            attention.update(notes=0)
            page.evaluate("notifyTeacherAttentionChanged()")
            missing = nav('teacherNotesPage').locator('.teacher-task-count')
            expect(missing).to_have_count(0)
            header.locator('#adminCalendarNav').click()
            summary = page.locator('#teacherUnwrittenTitle')
            expect(summary).to_be_hidden()
            lesson = dict(id='ended', student_id='test', name='Casey', student_alias='Sunny', status='paid',
                          start='12:00', end='12:50', date='2026-12-10', duration=50,
                          lesson_note_status='unwritten')
            data['/api/admin/records'] = dict(records=[lesson])
            attention.update(notes=1)
            page.evaluate("notifyTeacherAttentionChanged()")
            expect(missing).to_have_text('1')
            expect(summary).to_contain_text('1건')
            # One count on the calendar page. The menu shows it again on every other page.
            expect(missing).to_be_hidden()
            nav('extras').click()
            expect(missing).to_be_visible()
            header.locator('#adminCalendarNav').click()
            expect(missing).to_be_hidden()
            expect(summary).to_contain_text('1건')
            expect(page.locator('#teacherUnwrittenNotes')).to_be_hidden()
            summary.click()
            expect(summary).to_have_attribute('aria-expanded', 'true')
            search = page.locator('#teacherUnwrittenSearch')
            search.fill('Sunny')
            expect(page.locator('#teacherUnwrittenList')).to_contain_text('Sunny')
            lesson.update(lesson_note_status='written')
            attention.update(notes=0)
            page.evaluate("notifyTeacherAttentionChanged()")
            expect(missing).to_have_count(0)
            # The open list stays, with the button that closes it.
            expect(summary).to_contain_text('0건')
            expect(summary).to_be_visible()
            expect(search).to_be_visible()
            expect(search).to_have_value('Sunny')
            page.set_viewport_size(dict(width=320,height=640))
            expect(rail).to_be_hidden()
            page.locator('#studioHeaderMenuToggle').click()
            page.locator('[data-workspace-item=content]').click()
            expect(tools).to_be_visible()
            self.assertTrue(tools.evaluate('d=>d.scrollWidth<=d.clientWidth+1'))
            page.evaluate('admin=false;syncTeacherWorkspaceNav()')
            expect(rail).to_be_hidden()
            expect(tools).to_have_count(0)
            self.assertEqual(writes, [])
            self.assertEqual(errors, [])
