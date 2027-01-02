"""Cross-engine visual geometry and anchor checks using real shared player code."""
import json
import os
import re
import sys
import time
import unittest
from pathlib import Path
from studio_sources import journal_style_blocks, learning_tools_source, student_diary_source

from playwright.sync_api import sync_playwright, expect
from test_browser_diary import journal_dropdown_script, study_layout_helpers

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from studio_page import compose_studio_page


UI_CONTROLS = (ROOT / 'frontend/js/ui-controls.js').read_text()
STUDIO_DATES = (ROOT / 'frontend/js/studio-dates.js').read_text()


def follow_open_section(page):
    """Give a page built from parts the site's own <html data-view>, which its styles read."""
    source = (ROOT / 'frontend/js/account-navigation.js').read_text()
    start = source.index('function studioSections(){')
    sections = source[start:source.index('\n}', start) + 2]
    start = source.index('const studioViewModes=')
    sync = source[start:source.index('\n}', start) + 2]
    page.add_script_tag(content='{' + sections + '\n' + sync + '''
        syncStudioView();new MutationObserver(syncStudioView).observe(document.querySelector('main.wrap'),
            {subtree:true,childList:true,attributes:true,attributeFilter:['class','hidden']})}''')


def expect_shadowing_state(toggle, active):
    """Check the visible icon and inset, including after moving or switching players."""
    state = 'true' if active else 'false'
    expect(toggle).to_have_attribute('aria-expanded', state)
    expect(toggle).to_have_attribute('aria-pressed', state)
    expect(toggle).to_have_css('transition-duration', '0s')
    if active:
        expect(toggle).to_have_css('background-color', 'rgb(238, 232, 245)')
        expect(toggle).to_have_css('border-top-color', 'rgb(101, 80, 135)')
        expect(toggle).to_have_css('box-shadow', re.compile('inset'))
    else:
        expect(toggle).not_to_have_css('box-shadow', re.compile('inset'))
    ink = toggle.evaluate("b=>getComputedStyle(b,'::before').backgroundColor")
    expected = 'rgb(89, 69, 120)' if active else 'rgb(64, 64, 64)'
    if ink != expected:
        raise AssertionError(f'Expected Shadowing icon {expected}, got {ink}')


# A shared journal opens from its writer's page: this opens the newest one this person may read.
OPEN_SHARED_JOURNAL = """async()=>{
    const {items}=await studioJsonRequest('diary/community?page=1');
    if(!window.studioSevenBeatitudes)await ensureStudioScripts(null,true);
    studioSevenBeatitudes.openPost(items[0].post_key);
}"""


class ResponsiveStudyLayout(unittest.TestCase):

    def assert_floating_toggle(self, dock, *, caption=False):
        toggle = dock.locator('button[data-study-icon="float"]')
        expect(toggle).to_have_count(1)
        expect(toggle).to_be_visible()
        box = toggle.evaluate("""button => {
            const icon=getComputedStyle(button,'::before');
            return [button.offsetWidth,button.offsetHeight,icon.width,icon.height,
                    icon.maskImage.includes('svg'),parseFloat(getComputedStyle(button).fontSize)>0,
                    button.scrollWidth<=button.clientWidth+1];
        }""")
        self.assertEqual(box[1:], [44, '36px', '36px', True, caption, True], (dock, box))
        if caption:
            self.assertGreater(box[0], 44)
            expect(toggle).to_have_text('플로팅 켜기')
        else:
            self.assertEqual(box[0], 44)
        expect(toggle).to_have_attribute('aria-pressed', 'false')
        expect(toggle).to_have_accessible_name('플로팅 플레이어 켜기')
        expect(toggle).to_have_attribute('title', '플로팅 플레이어 켜기')
        return toggle

    def test_teacher_actions(self):
        from urllib.parse import urlsplit
        from studio_page import load_studio_page
        html = load_studio_page()
        person = dict(id='fixture', name='Example', enrollment_status='active')
        empty = dict(records=[], orders=[], events=[], students=[person], items=[], voices=[],
                     slots=[], threads=[], lessons=[], page=1, pages=1)
        report = dict(start='2026-01-01', end='2026-01-31', totals={}, payments=[], passes=[],
                      monthly={}, expense_categories={}, bundles={}, templates=[],
                      entries=[dict(id='fixture', description='Test expense', kind='expense',
                                    category='Other', day='2026-01-10', amount=5000)])
        responses = {
            '/api/student/me': dict(student=None, teacher=True),
            '/api/config': {},
            '/api/admin/accounting': report,
            '/api/admin/accounting/student': report,
        }

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if path.startswith('/api/'):
                return route.fulfill(json=responses.get(path, empty))
            return route.abort()

        def check_row(selector, count, *, same_line=False, equal_width=False):
            boxes = page.locator(selector).evaluate_all("""buttons => buttons.map(b=>{
                const r=b.getBoundingClientRect(), s=getComputedStyle(b), range=new Range();
                range.selectNodeContents(b);
                const lines=new Set([...range.getClientRects()].filter(t=>t.width && t.height)
                    .map(t=>Math.round(t.y)));
                return {label:b.textContent, w:r.width, h:r.height, x:r.left, right:r.right, top:r.top,
                        lines:lines.size, size:parseFloat(s.fontSize),
                        fits:r.left>=-1 && r.right<=innerWidth+1 && b.scrollWidth<=b.clientWidth+1};
            })""")
            self.assertEqual(len(boxes), count, selector)
            for box in boxes:
                self.assertTrue(box['fits'] and box['h'] >= 43.9, box)
                self.assertEqual(box['lines'], 1, box)
                self.assertEqual(box['size'], 16, box)
            for a, b in zip(boxes, boxes[1:]):
                if equal_width:
                    self.assertAlmostEqual(a['w'], b['w'], delta=1, msg=boxes)
                if same_line:
                    self.assertAlmostEqual(a['top'], b['top'], delta=1, msg=boxes)
                if abs(a['top'] - b['top']) < 1:
                    self.assertAlmostEqual(b['x'] - a['right'], 8, delta=1, msg=boxes)

        with sync_playwright() as pw, pw.chromium.launch(headless=True) as browser:
            page = browser.new_page(service_workers='block', reduced_motion='reduce')
            page.route('**/*', serve)
            page.goto('https://studio.test/')
            page.wait_for_selector('#teacher')
            page.evaluate("view('accountingPage')")
            page.wait_for_selector('#acctExpenses .acct-entry-actions', state='attached')
            widths = (320, 390, 412, 1440)
            for width in widths:
                with self.subTest(view='accounting', width=width):
                    page.set_viewport_size(dict(width=width, height=840))
                    for tab in ('transactions', 'reports'):
                        page.evaluate('tab=>acctSwitch(tab)', tab)
                        row = f'[data-acct-panel="{tab}"]>.acct-inline:first-child'
                        heading = page.locator(row + '>h3')
                        self.assertTrue(heading.evaluate("""h=>{
                            const r=new Range(); r.selectNodeContents(h);
                            return r.getClientRects().length===1 && h.scrollWidth<=h.clientWidth+1
                        }"""), tab)
                        check_row(row + ' button', 3)
                    page.evaluate("acctSwitch('expenses')")
                    check_row('#acctExpenses .acct-entry-actions button', 2, same_line=True,
                              equal_width=True)

            page.evaluate("view('extras', false, {studentOwner:'fixture'})")
            page.wait_for_selector('.student-detail-actions[data-student-pane=lessons]', state='attached')
            for tab, count in (('lessons', 3), ('learning', 2)):
                page.evaluate('tab=>selectStudentManagementTab(tab)', tab)
                for width in widths:
                    with self.subTest(view=tab, width=width):
                        page.set_viewport_size(dict(width=width, height=840))
                        row = f'.student-detail-actions[data-student-pane={tab}] button'
                        check_row(row, count)
                        check_row(row + ':nth-child(-n+2)', 2, same_line=True)
                        expect(page.locator(row).filter(has_text='Lesson Notes')).to_have_accessible_name('All Lesson Notes')

            page.evaluate("openTeacherMaterials('fixture')")
            page.locator('#adminNewMaterial').click()
            image = page.locator('#materialNoteForm button[data-study-icon=image]')
            for width in widths:
                with self.subTest(view='materials', width=width):
                    page.set_viewport_size(dict(width=width, height=840))
                    check_row('#adminMaterialsPage>.teacher-page-heading .studio-action-group button',
                              2, same_line=True)
                    self.assertTrue(image.evaluate("""b=>{
                        const r=b.getBoundingClientRect();
                        return r.width>=43.9 && r.height>=43.9 && b.scrollWidth<=b.clientWidth+1
                            && b.getAttribute('aria-label') && parseFloat(getComputedStyle(b).fontSize)===0
                    }"""))

            # Entering from Student Management gives this editor a different back button.
            page.evaluate("view('extras', false, {studentOwner:'fixture'})")
            page.evaluate("openAllStudentNotes('fixture', true)")
            page.wait_for_selector('#inlineNoteForm')
            for width in (320, 390):
                page.set_viewport_size(dict(width=width, height=840))
                back = page.locator('#inlineNoteCancel').bounding_box()
                more = page.locator('#adminAllNotesPage [data-note-more]').bounding_box()
                self.assertAlmostEqual(back['height'], 44, delta=1)
                self.assertAlmostEqual(more['height'], 44, delta=1)
                self.assertLessEqual(more['x'] + more['width'], width)
                expect(page.locator('#adminAllNotesClose')).to_be_hidden()

    def test_withdrawals_named_and_anonymous_rows_fit(self):
        from urllib.parse import urlsplit
        from studio_page import load_studio_page
        from studio_shortcut_icons import studio_footer_wordmark_webp
        html=load_studio_page()
        session=dict(student=None,teacher=True)
        records=[dict(id='demo-named',name='테스트 회원',withdrawn_at=time.time(),reason='schedule'),
                 dict(id='demo-anonymous',name=None,withdrawn_at=time.time(),reason='prefer_not')]
        def serve(route):
            path=urlsplit(route.request.url).path
            if route.request.resource_type=='document':
                return route.fulfill(content_type='text/html; charset=utf-8',body=html)
            if path=='/blissful-footer-wordmark.webp':
                return route.fulfill(content_type='image/webp',body=studio_footer_wordmark_webp())
            if path=='/api/student/me':
                return route.fulfill(json=session)
            if path=='/api/admin/withdrawn-students':
                return route.fulfill(json=dict(items=records,total=len(records),page=1,pages=1))
            if path=='/api/admin/withdrawn-students/anonymize':
                records[0]['name']=None
                return route.fulfill(json=dict(ok=True))
            if path.startswith('/api/'):
                return route.fulfill(json=dict(items=[],records=[],orders=[],students=[],events=[],slots=[],voices=[],threads=[]))
            return route.abort()
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            try:
                page=browser.new_page(service_workers='block',timezone_id='Asia/Seoul')
                page.route('**/*',serve)
                page.goto('https://studio.test/')
                expect(page.locator('#teacher')).to_be_visible()
                page.evaluate("view('extras')")
                page.locator('#withdrawnStudentsTab').click()
                rows=page.locator('#withdrawnStudentRows .withdraw-row')
                expect(rows).to_have_count(2)
                expect(rows.nth(0)).to_contain_text('테스트 회원')
                expect(rows.nth(1)).to_contain_text('이름 미보관')
                expect(rows.nth(1).get_by_role('button')).to_have_count(0)
                for width,height in ((320,740),(390,844),(844,390),(1440,900)):
                    for scale in (1,2):
                        page.set_viewport_size(dict(width=width,height=height))
                        page.evaluate('scale=>document.documentElement.style.fontSize=(scale*16)+"px"',scale)
                        expect(rows.nth(0).get_by_role('button',name='이름 삭제')).to_be_visible()
                        self.assertTrue(rows.evaluate_all("""rows=>rows.every(row=>{
                            const r=row.getBoundingClientRect();
                            return r.left>=0&&r.right<=innerWidth+1&&row.scrollWidth<=row.clientWidth+1;
                        })"""),(width,height,scale))
                if os.getenv('WITHDRAWAL_PREVIEW_PATH'):
                    page.set_viewport_size(dict(width=390,height=844))
                    page.evaluate("document.documentElement.style.fontSize=''")
                    page.screenshot(path=os.environ['WITHDRAWAL_PREVIEW_PATH'],full_page=True)
                page.once('dialog',lambda dialog:dialog.accept())
                rows.nth(0).get_by_role('button',name='이름 삭제').click()
                expect(rows.nth(0)).to_contain_text('이름 미보관')
                expect(rows.nth(0).get_by_role('button')).to_have_count(0)
                session.update(student=dict(id='fictional',name='Example'),teacher=False)
                page.goto('https://studio.test/')
                expect(page.locator('#myLessons')).to_be_visible()
                page.evaluate("openProfile()")
                page.evaluate("selectProfilePane('personal')")
                page.locator('#withdrawDetails summary').click(timeout=7000)
                consent=page.locator('[name=retain_name_v1]')
                expect(consent).to_be_visible()
                expect(consent).not_to_be_checked()
                self.assertFalse(consent.evaluate('el=>el.required'))
                consent.check()
                expect(page.locator('#withdrawForm [name=confirm]')).not_to_be_checked()
            finally:
                browser.close()

    def test_moderation_checkboxes_and_single_line_action_rows(self):
        from studio_page import load_studio_page
        source=load_studio_page()
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',source))
        section=re.search(r'<section class="hidden" id="dailyModerator">[\s\S]*?</section>',source).group(0)
        section=section.replace('class="hidden" id="dailyModerator"','id="dailyModerator"',1)
        with sync_playwright() as p, p.chromium.launch(headless=True) as browser:
            page=browser.new_page()
            page.set_content(styles+'<main class="wrap">'+section+
                '<div class="card"><div class="board-actions" id="audit-actions">'+
                ''.join('<button class="secondary">'+label+'</button>' for label in
                    ('영수증 보기','예약 확인','환불 요청','Save to library'))+'</div></div></main>')
            boxes=page.locator('#dailyAdminForm input:is([name=shareable],[name=promotion])')
            expect(boxes).to_have_count(2)
            expect(boxes.first).to_be_checked()
            expect(boxes.last).not_to_be_checked()
            for width,height in ((320,740),(390,844),(844,390),(1440,900)):
                with self.subTest(width=width):
                    page.set_viewport_size({'width':width,'height':height})
                    for control in boxes.all():
                        expect(control).to_have_attribute('type','checkbox')
                        self.assertAlmostEqual(control.bounding_box()['width'],18,delta=1)
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'))
                    details=page.locator('#audit-actions button').evaluate_all("""buttons=>buttons.map(b=>{
                      const r=b.getBoundingClientRect(),range=new Range();range.selectNodeContents(b);
                      const text=[...range.getClientRects()].filter(t=>t.width>0);
                      return {height:r.height,inside:r.right<=innerWidth+1&&
                          text.every(t=>t.left>=r.left-1&&t.right<=r.right+1),lines:text.length}
                    })""")
                    self.assertTrue(all(row['height']>=43.9 and row['inside'] and row['lines']==1 for row in details),details)
            boxes.first.uncheck()
            boxes.last.check()
            expect(boxes.first).not_to_be_checked()
            expect(boxes.last).to_be_checked()

    def test_sitewide_compact_action_groups(self):
        """Measure populated student and teacher actions at actual viewport sizes."""
        from urllib.parse import urlsplit
        from studio_page import load_studio_page
        from studio_shortcut_icons import studio_footer_wordmark_webp

        person = dict(id='fictional', name='Example', enrollment_status='active')
        html = load_studio_page()
        session = dict(student=person, teacher=False)

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if path == '/blissful-footer-wordmark.webp':
                return route.fulfill(content_type='image/webp', body=studio_footer_wordmark_webp())
            if path == '/api/student/me':
                return route.fulfill(json=session)
            if path.startswith('/api/'):
                return route.fulfill(json=dict(items=[], records=[], orders=[], students=[person],
                                               events=[], slots=[], voices=[], threads=[]))
            return route.abort()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page(service_workers='block', timezone_id='Asia/Seoul')
                page.route('**/*', serve)

                def measure(selector):
                    return page.locator(selector).evaluate_all("""buttons=>buttons.map(b=>{
                        const r=b.getBoundingClientRect(),s=getComputedStyle(b);
                        return {x:r.x,y:r.y,w:r.width,h:r.height,pad:parseFloat(s.paddingLeft),
                            fits:r.left>=0&&r.right<=innerWidth+1&&b.scrollWidth<=b.clientWidth+1};
                    })""")

                def same_row(selector, count):
                    actual=measure(selector)
                    self.assertEqual(len(actual),count,actual)
                    self.assertTrue(all(b['fits'] and b['h']>=43.9 for b in actual),actual)
                    self.assertLessEqual(max(b['y'] for b in actual)-min(b['y'] for b in actual),1,actual)
                    return actual

                for role, views in [('student', ('passes','myLessons')),
                                    ('teacher', ('extras','teacherMessagesPage','teacher'))]:
                    session.update(student=person if role=='student' else None,teacher=role=='teacher')
                    page.goto('https://studio.test/')
                    # Wait for the authenticated initial route before navigating away.
                    landing='teacher' if role=='teacher' else 'myLessons'
                    page.wait_for_function("""([role,landing]) => sessionReady && (!(student||admin)||!!window.studentJournal) &&
                        qaIdentity()===(role==='teacher'?'teacher':'student:fictional') &&
                        currentStudioView===landing""",arg=[role,landing])
                    expect(page.locator('#'+landing)).to_be_visible()
                    for view_id in views:
                        page.evaluate('id=>view(id)',view_id)
                        expect(page.locator('#'+view_id)).to_be_visible()
                        if view_id=='passes':
                            expect(page.locator('.pass-row')).to_have_count(4)
                        if view_id=='teacher':
                            expect(page.locator('#records')).to_be_visible()
                        if view_id=='extras':
                            account=page.locator('#activeStudentsTab')
                            withdrawals=page.locator('#withdrawnStudentsTab')
                            expect(account).to_have_accessible_name('Account')
                            expect(withdrawals).to_have_accessible_name('Withdrawals')
                            expect(account).to_have_attribute('data-action-icon','user')
                            expect(withdrawals).to_have_attribute('data-action-icon','user')
                            withdrawals.click()
                            expect(withdrawals).to_have_attribute('aria-pressed','true')
                            expect(page.locator('#withdrawnStudentsPane h2')).to_have_text('Withdrawals')
                            account.click()
                            expect(account).to_have_attribute('aria-pressed','true')
                        for width,height in ((320,740),(390,844),(844,390),(1440,900)):
                            with self.subTest(view=view_id,width=width):
                                page.set_viewport_size(dict(width=width,height=height))
                                page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                                if view_id=='passes':
                                    boxes=same_row('.pass-row[data-duration="50"] .pass-row-quick button',2)
                                    self.assertTrue(all(b['h']<=48 and b['pad']<=8 for b in boxes),boxes)
                                    page.locator('.pass-row-trial').click()
                                    expect(page.locator('.pass-row-trial')).to_have_attribute('aria-pressed','true')
                                    page.locator('.pass-row[data-duration="50"]').get_by_text('4회권').click()
                                    expect(page.locator('.pass-row-trial')).to_have_attribute('aria-pressed','false')
                                elif view_id=='myLessons':
                                    selector='#myLessonTabs button:visible'
                                    boxes=same_row(selector,3)
                                    self.assertTrue(all(44<=b['h']<=100 and b['fits'] for b in boxes),boxes)
                                    expect(page.locator('#todayBlessingOpen')).to_have_accessible_name('My Journal')
                                    expect(page.locator('#vocabTab')).to_have_accessible_name('My Notebook')
                                elif view_id in ('extras','teacherMessagesPage'):
                                    if view_id=='extras':
                                        same_row('#adminStudentDirectory .withdraw-tabs button:visible',2)
                                    selector=('#inviteStudentOpen,#addPrivateStudent' if view_id=='extras'
                                              else '#directTeacherOpen,#teacherMessagesRefresh')
                                    boxes=same_row(selector,2)
                                    self.assertTrue(all(b['w']<=160 for b in boxes),boxes)
                                else:
                                    # A day without lessons or notes to write adds no line above the calendar.
                                    expect(page.locator('#teacherTodaySummary')).to_be_hidden()
                                    same_row('.week-tools button',2)
                                self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'))
                                if os.environ.get('STUDY_SCREENSHOTS') and width==390:
                                    page.locator('#'+view_id).screenshot(path=str(Path(os.environ['STUDY_SCREENSHOTS'])/f'compact-{view_id}.png'),animations='disabled')
                        if view_id=='myLessons':
                            page.evaluate("()=>document.getElementById('speakingSimulationTab').click()")
                            expect(page.locator('#speakingSimulationPanel')).to_be_visible()
                            for width in (320,390,1440):
                                page.set_viewport_size(dict(width=width,height=900))
                                for selector in ('.speaking-choice button','.speaking-mode button'):
                                    boxes=same_row(selector,2)
                                    self.assertTrue(all(b['pad']<=8 for b in boxes))
                        # Enlarged text may need another row but must never overflow or clip.
                        page.set_viewport_size(dict(width=390,height=844))
                        page.evaluate("()=>document.documentElement.style.fontSize='32px'")
                        page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                        self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'))
                        page.evaluate("()=>document.documentElement.style.fontSize=''")
            finally:
                browser.close()

    def test_standard_filter_and_booking_action_rhythm(self):
        from studio_page import load_studio_page
        html=re.sub(r'<script\b[^>]*>[\s\S]*?</script>','',load_studio_page(),flags=re.I)
        with sync_playwright() as pw, pw.chromium.launch(headless=True) as browser:
            page=browser.new_page()
            page.route('**/*',lambda route:route.abort())
            page.set_content(html,wait_until='domcontentloaded')
            page.evaluate("""()=>{
                const slots=document.querySelector('#homeSlots');
                for(const time of ['8:00 PM','8:30 PM','9:00 PM']){
                    const action=document.createElement('button');action.className='preview-time';
                    action.textContent=time;slots.append(action);
                }
            }""")
            for width,height in ((320,740),(390,844),(844,390),(1366,900)):
                page.set_viewport_size(dict(width=width,height=height))
                for section,selector in (
                    ('account','#homePrev,#homeNext,#homeBook,#homeSlots button'),
                    ('about','.about-price-actions button'),
                    ('dailyBeatitudes','#dailyCategory,#dailyMonth,#dailySearch'),
                    ('accountingPage','.acct-toolbar select,.acct-toolbar input'),
                ):
                    page.evaluate("""id=>document.querySelectorAll('main.wrap>section').forEach(
                        section=>section.classList.toggle('hidden',section.id!==id))""",section)
                    bounds=page.locator(selector).evaluate_all("""elements=>elements.filter(e=>e.getClientRects().length).map(e=>{
                        const r=e.getBoundingClientRect();return {id:e.id,height:r.height,left:r.left,right:r.right}
                    })""")
                    self.assertTrue(bounds,(section,width))
                    self.assertTrue(all(b['height']>=43.9 and b['left']>=-1 and b['right']<=width+1 for b in bounds),(section,width,bounds))
                    self.assertLessEqual(max(b['height'] for b in bounds)-min(b['height'] for b in bounds),2,(section,width,bounds))
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),(section,width))

    def test_shared_native_controls_preserve_form_intent_and_modal_focus(self):
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page()
                page.set_content('<button id="launch">Edit</button><output id="result"></output>')
                page.add_script_tag(content=UI_CONTROLS)
                page.evaluate("""() => {
                    const result = document.getElementById('result');
                    const link = newTabLink('https://example.org/', '<em>Lesson</em>');
                    document.body.append(link);
                    document.getElementById('launch').onclick = () => {
                        const dialog = make('dialog'), form = make('form');
                        const input = make('input');
                        input.required = true;
                        const submit = submitButton('Save');
                        form.append(make('h2', '', '<em>Draft</em>'), input,
                            button('Preview', 'secondary', () => result.value = 'preview'), submit);
                        form.onsubmit = e => {
                            e.preventDefault();
                            result.value = e.submitter === submit ? input.value : 'wrong submitter';
                            dialog.close();
                        };
                        dialog.append(form);
                        showTemporaryDialog(dialog);
                    };
                }""")
                link=page.get_by_role('link',name='<em>Lesson</em>',exact=True)
                expect(link).to_have_attribute('href','https://example.org/')
                expect(link).to_have_attribute('target','_blank')
                expect(link).to_have_attribute('rel','noopener noreferrer')
                expect(link.locator('em')).to_have_count(0)
                launch = page.locator('#launch')
                launch.click()
                expect(page.locator('h2')).to_have_text('<em>Draft</em>')
                expect(page.locator('em')).to_have_count(0)
                page.get_by_role('button', name='Save').click()
                expect(page.locator('input')).to_be_focused()
                page.locator('input').fill('saved')
                page.get_by_role('button', name='Preview').click()
                expect(page.locator('#result')).to_have_text('preview')
                page.locator('input').press('Enter')
                expect(page.locator('#result')).to_have_text('saved')
                expect(page.locator('dialog')).to_have_count(0)
                expect(launch).to_be_focused()
                launch.click()
                page.keyboard.press('Escape')
                expect(page.locator('dialog')).to_have_count(0)
                expect(launch).to_be_focused()
            finally:
                browser.close()

    def test_essential_captions_stay_beside_headings_and_optional_help_starts_closed(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        pages = ''.join((ROOT / 'frontend/pages' / (name + '.html')).read_text() for name in (
            'home', 'trial', 'pass-purchase', 'community-board', 'teacher-accounting', 'teacher-profile'))
        pages = pages.replace('{{pass:price:50:1}}', '24,000').replace('{{pass:weeks:1}}', '3')
        selectors = ('#guestIntro h2', '#guestTrialTitle', '.guest-trial-offer-summary h2',
                     '.pass-page-title', '#board .community-page-heading h1', '.acct-ledger-section h3')
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page()
                page.set_content(styles + '<main class="wrap">' + pages + '</main>')
                page.locator('main>section, [data-acct-panel="transactions"]').evaluate_all(
                    "items=>items.forEach(item=>item.classList.remove('hidden'))")
                for card in ('#teacherQaPrefs', '#teacherCalendarSyncCard', '#databaseBackupPanel'):
                    expect(page.locator(card + ' details.studio-feature-description')).to_have_count(0)
                form = page.locator('#readerPolicyForm')
                help_panel = form.locator(':scope > details.studio-feature-description')
                hint = help_panel.locator('.tiny')
                expect(hint).to_be_hidden()
                form.locator('xpath=..').locator(':scope > summary').click()
                expect(help_panel.locator(':scope > summary')).to_be_visible()
                expect(hint).to_be_hidden()
                help_panel.locator(':scope > summary').click()
                expect(hint).to_be_visible()
                help_panel.locator(':scope > summary').click()
                expect(hint).to_be_hidden()
                for width, height in ((320, 740), (390, 844), (844, 390), (1280, 900)):
                    page.set_viewport_size({'width': width, 'height': height})
                    for selector in selectors:
                        if selector in ('#guestIntro h2', '#guestTrialTitle', '.guest-trial-offer-summary h2', '.acct-ledger-section h3') and width <= 480:
                            # On a phone these captions would be a thin column beside the title, so they go below it.
                            self.assertTrue(page.locator(selector).evaluate("""heading=>{
                                const caption=heading.nextElementSibling, text=document.createRange();text.selectNodeContents(heading);
                                const lines=new Set([...text.getClientRects()].map(r=>Math.round(r.top))).size;
                                return lines===1 && caption.getBoundingClientRect().top>=heading.getBoundingClientRect().bottom-1
                                    && [heading,caption].every(el=>el.scrollWidth<=el.clientWidth+1);
                            }"""), width)
                            continue
                        with self.subTest(width=width, selector=selector):
                            self.assertTrue(page.locator(selector).evaluate("""heading=>{
                                const caption=heading.nextElementSibling;
                                const a=heading.getBoundingClientRect(), b=caption.getBoundingClientRect();
                                return a.width>0 && b.width>0 && b.left>a.right && b.left-a.right<=12
                                    && b.top<a.bottom && a.top<b.bottom && a.left>=0 && b.right<=innerWidth+1
                                    && [heading,caption].every(el=>el.scrollWidth<=el.clientWidth+1);
                            }"""))
            finally:
                browser.close()

    def test_student_mobile_booking_and_pass_widths(self):
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        header = re.search(r'<header>.*?</header>', source, re.S).group(0)
        pages = ''.join((ROOT / 'frontend/pages' / name).read_text()
                        for name in ('student-booking.html', 'pass-purchase.html'))
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.set_content(styles + '<body class="studio-member-nav" data-studio-session-role="student">'
                                 + header + '<main class="wrap" id="studioMain">' + pages + '</main></body>')
                for width, height in [(320,740), (390,844), (430,932), (844,390), (932,430), (390,844)]:
                    page.set_viewport_size(dict(width=width, height=height))
                    with self.subTest(width=width, height=height):
                        bounds = page.evaluate("""() => ['student','passes','student'].map(id => {
                            for (const el of document.querySelectorAll('main.wrap > section'))
                                el.classList.toggle('hidden', el.id !== id);
                            const box = document.getElementById(id).getBoundingClientRect();
                            const header = document.querySelector('body > header').getBoundingClientRect();
                            return [box.x, box.width, header.x, header.width, document.body.offsetWidth];
                        })""")
                        self.assertGreater(bounds[0][1], 0)
                        self.assertEqual(bounds[0], bounds[1])
                        self.assertEqual(bounds[0], bounds[2])
            finally:
                browser.close()

    def test_teacher_pages_follow_availability_width_and_preserve_note(self):
        """Open the actual routes with synthetic data, including a nested material selection."""
        from datetime import datetime
        from urllib.parse import urlsplit
        from zoneinfo import ZoneInfo
        from studio_page import load_studio_page

        html = load_studio_page()
        day = datetime.now(ZoneInfo('Asia/Seoul')).date().isoformat()
        person = dict(id='example-owner', name='Example', enrollment_status='active')
        record = dict(id='example-booking', student_id=person['id'], name=person['name'],
                      start='13:00', end='13:50', date=day, duration=50, status='paid')
        session = dict(student=person)
        data = {
            '/api/student/me': session,
            '/api/config': {},
            '/api/studio/workspace': dict(students=[person], items=[]),
            '/api/admin/records': dict(records=[record]),
            '/api/admin/lesson-note-draft': dict(version=0, history=[]),
            '/api/admin/material-library': dict(items=[dict(id='sample', title='Travel')], page=1, pages=1)
        }

        def serve(route):
            request = route.request
            path = urlsplit(request.url).path
            if request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if path.startswith('/api/'):
                return route.fulfill(json=data.get(path, dict(items=[], records=[], voices=[], slots=[])))
            return route.abort()

        with sync_playwright() as p:
            for engine in os.environ.get('STUDY_ENGINES', 'chromium').split(','):
                browser = getattr(p, engine).launch(headless=True)
                try:
                    page = browser.new_page(timezone_id='Asia/Seoul', service_workers='block')
                    page.set_default_timeout(6000)
                    errors = []
                    page.on('pageerror', lambda exc: errors.append(str(exc)))
                    page.route('**/*', serve)

                    def measure(selector):
                        bounds = []
                        for width, height in ((320,740), (390,844), (768,1024), (844,390), (1440,900)):
                            page.set_viewport_size(dict(width=width, height=height))
                            box = page.locator(selector).bounding_box()
                            self.assertIsNotNone(box, (selector, width))
                            bounds.append((round(box['x']), round(box['width'])))
                            self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),
                                            (selector, width))
                        # Beside the right rail a page takes the availability width, up to the space left.
                        room = page.evaluate("""()=>{
                            const main=document.querySelector('#studioMain'),css=getComputedStyle(main);
                            const rail=document.querySelector('#teacherWorkspaceSideNav');
                            const edge=rail?.offsetWidth?rail.getBoundingClientRect().left:document.body.offsetWidth;
                            return edge-parseFloat(css.paddingLeft)-parseFloat(css.paddingRight);
                        }""")
                        self.assertAlmostEqual(bounds[-1][1], min(1440 * .88, room), delta=1)
                        return bounds

                    def follows(bounds):
                        # A page scrollbar may take up to 16px.
                        # The desktop width beside the rail is checked in measure().
                        for box, expected in zip(bounds[:-1], reference[:-1]):
                            self.assertAlmostEqual(box[1], expected[1], delta=16)

                    session.update(student=person, teacher=False)
                    page.goto('https://studio.test/?page=passes')
                    expect(page.locator('#passes')).to_be_visible()
                    for private in ('teacherNotesPage', 'teacherLibraryPage'):
                        page.evaluate('id=>view(id)', private)
                        expect(page.locator('#'+private)).to_be_hidden()

                    session.update(student=None, teacher=True)
                    # Lesson notes and materials follow 예약가능시간.
                    page.goto('https://studio.test/?page=home')
                    page.evaluate("view('account')")
                    expect(page.locator('#account')).to_be_visible()
                    reference = measure('#account')
                    page.goto('https://studio.test/?page=teacher-lesson-notes')
                    expect(page.locator('.teacher-note-picker-lesson')).to_be_visible()
                    follows(measure('#teacherNotesPage'))
                    page.get_by_role('button', name='일지 작성', exact=True).click()
                    editor = page.locator('#inlineNoteForm .rich-editor')
                    editor.fill('Keep the draft')
                    self.assertNotIn(person['id'], page.url)
                    self.assertNotIn(record['id'], page.url)
                    page.get_by_role('button', name='자료실에서 선택').click()
                    expect(page.locator('.teacher-library-row')).to_be_visible()
                    expect(page.locator('dialog[open]')).to_have_count(0)
                    expect(editor).to_be_hidden()
                    page.get_by_role('button', name='‹ Lesson Notes', exact=True).click()
                    expect(editor).to_be_visible()
                    expect(editor).to_have_text('Keep the draft')
                    page.go_back()
                    expect(page.locator('.teacher-note-picker-lesson')).to_be_visible()
                    page.locator('[data-nav-view="teacherLibraryPage"]').click()
                    expect(page.locator('.teacher-library-row')).to_be_visible()
                    self.assertIn('page=teacher-lesson-materials', page.url)
                    follows(measure('#teacherLibraryPage'))
                    expect(page.locator('dialog[open]')).to_have_count(0)
                    page.get_by_role('button', name='New material', exact=True).click()
                    title = page.locator('#teacherLibraryNoteForm [name=title]')
                    title.fill('Unsaved')
                    page.once('dialog', lambda dialog: dialog.dismiss())
                    page.evaluate("view('teacherNotesPage')")
                    expect(title).to_have_value('Unsaved')
                    page.evaluate("()=>{window.accountLoads=0;loadAccounting=async()=>{window.accountLoads++}}")
                    page.once('dialog', lambda dialog: dialog.accept())
                    page.evaluate("view('accountingPage')")
                    self.assertGreater(page.locator('#accountingPage').bounding_box()['width'], 790)
                    expect(page.locator('#accountingRefresh')).to_have_count(0)
                    self.assertEqual(page.evaluate('accountLoads'), 1)
                    page.locator('#acctPeriod').select_option('quarter')
                    page.locator('#accountingMonth').dispatch_event('change')
                    self.assertEqual(page.evaluate('accountLoads'), 3)
                    self.assertEqual(errors, [])
                finally:
                    browser.close()

    def test_student_note_detail_is_a_page_and_keeps_homework_on_save_failure(self):
        from urllib.parse import urlsplit
        from studio_page import load_studio_page
        html = load_studio_page()
        person = dict(id='learner', name='Example')
        lesson = dict(id='session-id', student_id=person['id'], date='2025-05-14',
                      start='11:00', end='11:50', duration=50, amount=47500, status='paid')
        note = dict(id='private-note-id', owner=person['id'], kind='note', booking=lesson['id'],
                    title='A reading lesson', text='A short passage.', lesson_date=lesson['date'],
                    hw_today='Describe a book.')
        responses = {
            '/api/student/me': dict(student=person),
            '/api/student/history': dict(records=[lesson], events=[]),
            '/api/studio/workspace': dict(items=[note], students=[]),
            '/api/learning/homework': dict(accepted=True, text='', completed=False, updated=1),
            '/api/config': {}
        }
        writes = []
        def serve(route):
            request = route.request
            path = urlsplit(request.url).path
            if request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if path == '/api/learning/homework' and request.method == 'POST':
                writes.append(request.post_data_json)
                if reject:
                    return route.fulfill(status=409, json={'error': 'Draft conflict'})
                return route.fulfill(json=dict(updated=2, completed=False))
            if path.startswith('/api/'):
                return route.fulfill(json=responses.get(path, dict(items=[], records=[], slots=[], voices=[])))
            return route.abort()

        with sync_playwright() as p:
            for engine in os.environ.get('STUDY_ENGINES', 'chromium').split(','):
                browser = getattr(p, engine).launch(headless=True)
                try:
                    reject = True
                    page = browser.new_page(viewport=dict(width=390, height=844), service_workers='block')
                    page.set_default_timeout(6000)
                    page.route('**/*', serve)
                    errors = []
                    page.on('pageerror', lambda exc: errors.append(str(exc)))
                    page.goto('https://studio.test/?page=my-lessons&tab=lessons')
                    link = page.locator('.lesson-note-link')
                    link.click()
                    expect(page.locator('#studentNotePage')).to_be_visible()
                    expect(page.locator('#lessonNoteBody .lesson-auto-heading')).to_have_count(1)
                    expect(page.locator('dialog[open]')).to_have_count(0)
                    self.assertNotIn(note['id'], page.url)
                    self.assertNotIn(lesson['id'], page.url)
                    # The note is only for reading. Homework opens on its own page, from the top or the end.
                    expect(page.locator('#lessonNoteBody textarea')).to_have_count(0)
                    expect(page.locator('.lesson-homework-open')).to_have_text(['숙제하기', '숙제하기'])
                    page.locator('.lesson-homework-open').last.click()
                    expect(page.locator('#studentHomeworkPage')).to_be_visible()
                    self.assertNotIn(note['id'], page.url)
                    self.assertNotIn(note['id'], page.evaluate('JSON.stringify(history.state)'))
                    answer = page.locator('.lesson-homework-form textarea')
                    answer.fill('I enjoyed the ending.')
                    page.once('dialog', lambda dialog: dialog.dismiss())
                    page.locator('#homeworkClose').click()
                    page.wait_for_function('activeStudentNote && !activeStudentNote.leaving')
                    expect(answer).to_have_value('I enjoyed the ending.')
                    self.assertEqual(writes[-1]['note_id'], note['id'])
                    reject = False
                    # Back returns to the same note, then to the list.
                    page.go_back()
                    expect(page.locator('#lessonNoteBody .lesson-note-main')).to_contain_text('A short passage.')
                    self.assertEqual(writes[-1]['text'], 'I enjoyed the ending.')
                    expect(page.locator('#studentHomeworkBody')).to_be_empty()
                    page.go_back()
                    expect(link).to_be_visible()
                    expect(page.locator('#lessonNoteBody')).to_be_empty()
                    # A reload forgets which note it was.
                    page.go_forward()
                    expect(page.locator('#lessonNoteBody .lesson-note-main')).to_be_visible()
                    page.reload()
                    expect(link).to_be_visible()
                    self.assertEqual(errors, [])
                finally:
                    browser.close()

    def test_lesson_list_leads_from_current_homework_to_the_existing_answer(self):
        from urllib.parse import urlsplit
        from studio_page import load_studio_page
        html = load_studio_page()
        person = dict(id='learner', name='Example')
        def lesson(ident, day):
            return dict(id=ident, student_id=person['id'], date=day, start='14:00', end='14:50', duration=50,
                        amount=47500, status='paid', focus='Daily conversation', pass_order='order')
        def note(ident, **fields):
            return dict(id='note-' + ident, owner=person['id'], kind='note', booking=ident, text='A short passage about the morning.\n\n' * 20, **fields)
        lessons = [lesson('new', '2025-05-16'), lesson('draft', '2025-05-15'), lesson('done', '2025-05-14'),
                   lesson('none', '2025-05-13'), lesson('missing', '2025-05-12')]
        notes = [note('new', title='Weekend plans', hw_previous='Read the passage aloud.', hw_today='Write about your day.',
                      homework_status='not_started'),
                 note('draft', title='', hw_today='Describe a book you enjoyed. ' * 6, homework_status='in_progress'),
                 note('done', title='', hw_today='Record a summary.', homework_status='completed'),
                 note('none', title='', hw_previous='Review the vocabulary.')]
        responses = {
            '/api/student/me': dict(student=person), '/api/config': {},
            '/api/student/history': dict(records=lessons, events=[]),
            '/api/studio/workspace': dict(items=notes, students=[]),
            '/api/learning/homework': dict(accepted=False, text='', completed=False, updated=None),
        }
        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if path == '/api/learning/homework' and route.request.method == 'POST':
                sent = route.request.post_data_json
                answer = responses[path]
                done = answer['completed'] or sent['action'] == 'complete'
                responses[path] = dict(answer, text=sent['text'], completed=done, updated='2026-12-25T03:29:00+00:00',
                                       submitted_text=sent['text'] if sent['action'] == 'complete' else answer.get('submitted_text', ''))
                return route.fulfill(json=dict(responses[path], awarded=False))
            if path.startswith('/api/'):
                return route.fulfill(json=responses.get(path, dict(items=[], records=[], slots=[], voices=[])))
            return route.abort()

        with sync_playwright() as p:
            for engine in os.environ.get('STUDY_ENGINES', 'chromium').split(','):
                # Each browser starts with unwritten homework.
                responses['/api/learning/homework'] = dict(accepted=False, text='', completed=False, updated=None)
                browser = getattr(p, engine).launch(headless=True)
                try:
                    page = browser.new_page(viewport=dict(width=390, height=844), service_workers='block')
                    page.set_default_timeout(6000)
                    page.route('**/*', serve)
                    errors = []
                    page.on('pageerror', lambda exc: errors.append(str(exc)))
                    page.goto('https://studio.test/?page=my-lessons&tab=lessons')
                    rows = page.locator('#studentRecords > .admin-row')
                    expect(rows).to_have_count(5)
                    expect(page.locator('#lessonNotesCount')).to_have_text('전체 5건')
                    expect(rows.nth(0).locator('.lesson-record-topic')).to_have_text('Weekend plans')
                    expect(rows.nth(0).locator('.pill')).to_have_text('수업 완료')
                    for index, labels in enumerate((['수업 일지 보기', '숙제하기'], ['수업 일지 보기', '이어 쓰기'],
                                                    ['수업 일지 보기', '숙제보기'], ['수업 일지 보기'], [])):
                        expect(rows.nth(index).locator('.lesson-record-actions > button')).to_have_text(labels)
                    expect(rows.nth(3)).to_contain_text('등록된 숙제가 없어요.')
                    expect(rows.nth(4)).to_contain_text('아직 등록된 수업 일지가 없어요.')
                    previous = rows.nth(0).locator('.lesson-hw-previous')
                    for width, height, zoom in ((320, 700, 100), (390, 844, 100), (844, 390, 100), (1280, 800, 100), (390, 844, 200)):
                        with self.subTest(engine=engine, width=width, zoom=zoom):
                            page.set_viewport_size(dict(width=width, height=height))
                            page.evaluate("z => document.documentElement.style.fontSize = z + '%'", zoom)
                            for opened in (False, True):
                                previous.evaluate('(e, open) => e.open = open', opened)
                                expect(previous.locator('.lesson-hw-text')).to_be_visible(visible=opened)
                                result = page.evaluate("""() => {
                                    const box = e => e.getBoundingClientRect(), one = s => box(document.querySelector(s));
                                    const row = document.querySelector('#studentRecords > .admin-row');
                                    const [note, answer] = [...row.querySelectorAll('.lesson-record-actions > button')].map(box);
                                    const homework = box(row.querySelector('.lesson-hw-side'));
                                    const year = one('#lessonNotesYear'), search = one('#lessonNoteSearch');
                                    return {
                                        equal: Math.abs(note.width - answer.width) < 1 && Math.abs(note.height - answer.height) < 1 && Math.abs(note.y - answer.y) < 1,
                                        ordered: box(row.firstElementChild).bottom <= homework.top && homework.bottom <= note.top,
                                        // The pair fills a narrow row and stops at 220px each in a wide one.
                                        edges: Math.abs(note.left - homework.left) < 1 && (Math.abs(answer.right - homework.right) < 1 || Math.abs(answer.width - 220) < 1),
                                        filters: Math.abs(year.y - search.y) < 1 && Math.abs(year.height - search.height) < 1 && search.width > 100,
                                        targets: [...document.querySelectorAll('#studentRecords button, #studentRecords summary, #lessonNotesYear')].every(e => box(e).height >= 44),
                                        fits: [...document.querySelectorAll('#studentRecords button')].every(e => e.scrollWidth <= e.clientWidth + 1)
                                            && document.documentElement.scrollWidth <= innerWidth + 1
                                    };
                                }""")
                                self.assertTrue(all(result.values()), result)
                    page.evaluate("document.documentElement.style.fontSize = ''")
                    page.locator('#lessonNoteSearch').fill('Weekend')
                    expect(rows.locator('visible=true').first).to_contain_text('Weekend plans')
                    expect(page.locator('#studentRecords > .admin-row:visible')).to_have_count(1)
                    page.locator('#lessonNoteSearch').fill('')
                    rows.nth(0).get_by_role('button', name='숙제하기').click()
                    expect(page.locator('#studentHomeworkPage')).to_be_visible()
                    answer = page.locator('.lesson-homework-form textarea')
                    expect(answer).to_be_focused()
                    expect(page.get_by_role('button', name='+ To-do List')).to_be_hidden()
                    expect(page.locator('.lesson-homework-actions > button')).to_have_text(['저장', '숙제 완료'])
                    answer.fill('We walked by the river.')
                    toggle, lesson_text = page.locator('#homeworkNoteToggle'), page.locator('#homeworkNote')
                    expect(lesson_text).to_be_hidden()
                    toggle.click()
                    expect(toggle).to_have_text('일지 닫기')
                    expect(lesson_text.locator('.lesson-note-main')).to_contain_text('A short passage about the morning.')
                    page.locator('#studentHomeworkBody').get_by_label('수업 일지 글자 크기').select_option('28')
                    for selector in ('.lesson-note-main', '.homework-task .lesson-hw-text', '.lesson-homework-form textarea'):
                        expect(page.locator('#studentHomeworkBody ' + selector)).to_have_css('font-size', '28px')
                    # 480px approximates a phone with its keyboard open.
                    for width, height in ((320, 700), (390, 844), (390, 480), (844, 390), (1100, 800), (1280, 800), (1440, 900), (1920, 1080)):
                        for opened in (True, False):
                            with self.subTest(engine=engine, workspace=width, height=height, note=opened):
                                page.set_viewport_size(dict(width=width, height=height))
                                if (toggle.get_attribute('aria-expanded') == 'true') != opened:
                                    toggle.click()
                                expect(lesson_text).to_be_visible(visible=opened)
                                page.evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
                                page.evaluate("document.querySelector('.homework-answer').scrollIntoView({block:'end',behavior:'instant'})")
                                page.evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
                                result = page.evaluate("""opened => {
                                    const box = s => document.querySelector(s).getBoundingClientRect();
                                    const task = box('.homework-task'), form = box('.homework-answer'), header = box('body > header'), note = box('#homeworkNote');
                                    const beside = innerWidth >= 1000, page = box('#studentHomeworkPage > .teacher-page-heading');
                                    return {
                                        // The task stays above the answer unless a short screen needs the room.
                                        pinned: innerHeight <= 520 || task.top >= Math.max(0, header.bottom) - 1 && task.bottom < innerHeight / 2,
                                        beside: !opened || !beside || note.left >= form.right && Math.abs(note.right - page.right) < 1,
                                        above: !opened || beside || note.bottom <= form.top && note.height <= innerHeight * .42,
                                        full: opened && beside || Math.abs(form.left - page.left) < 1 && Math.abs(form.right - page.right) < 1,
                                        fits: document.documentElement.scrollWidth <= innerWidth + 1,
                                        targets: [...document.querySelectorAll('#studentHomeworkPage button:not([hidden])')].filter(e => e.getClientRects().length)
                                            .every(e => box('#' + (e.id || (e.id = 'b' + Math.random().toString(36).slice(2)))).height >= 44 && e.scrollWidth <= e.clientWidth + 1),
                                        legible: [...document.querySelectorAll('.homework-task h3, .lesson-homework-form label, .lesson-homework-actions > button')]
                                            .every(e => parseFloat(getComputedStyle(e).fontSize) >= 18)
                                    };
                                }""", opened)
                                self.assertTrue(all(result.values()), result)
                    # Opening and closing the note never touched the answer.
                    expect(answer).to_have_value('We walked by the river.')
                    status = page.locator('.homework-save-status')
                    expect(status).to_have_text(re.compile(r'^저장됨 .*12:29$'))
                    done = page.get_by_role('button', name='숙제 완료', exact=True)
                    done.click()
                    expect(status).to_have_text('숙제를 완료했습니다.')
                    expect(page.locator('.homework-task .homework-state')).to_have_text('완료')
                    expect(done).to_be_hidden()
                    expect(page.get_by_role('button', name='저장', exact=True)).to_be_hidden()
                    answer.fill('We walked by the river together.')
                    page.get_by_role('button', name='수정 완료', exact=True).click()
                    expect(status).to_have_text('숙제를 완료했습니다.')
                    self.assertEqual(responses['/api/learning/homework']['submitted_text'], 'We walked by the river together.')
                    page.set_viewport_size(dict(width=390, height=844))
                    page.go_back()
                    rows.nth(0).get_by_role('button', name='수업 일지 보기').click()
                    expect(page.locator('#studentNotePage')).to_be_visible()
                    page.go_back()
                    page.set_viewport_size(dict(width=1440, height=900))
                    for index, label in ((0, '숙제하기'), (1, '이어 쓰기'), (2, '숙제보기')):
                        rows.nth(index).get_by_role('button', name='수업 일지 보기').click()
                        # The note always has the full width. Homework never opens by itself.
                        expect(page.locator('.lesson-homework-open')).to_have_text([label, label])
                        expect(page.locator('#studentNotePage textarea')).to_have_count(0)
                        self.assertAlmostEqual(page.locator('#lessonNoteBody .card').first.bounding_box()['width'], 1440*.88, delta=1)
                        page.go_back()
                    self.assertEqual(errors, [])
                finally:
                    browser.close()

    def test_continuous_material_reader_and_saved_notebook_feedback(self):
        """Use the production DOM, player mapping and full cascade, with no external services."""
        from studio_page import load_studio_page
        html = load_studio_page()
        self.assertNotRegex(html, r'(?:Karen도|해당 학생과 Karen만|저장한 표현과 메모는 담당 강사도)\s*(?:학습 지도를 위해 )?(?:확인할|볼) 수 있습니다')
        def serve(route):
            request = route.request
            if request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if request.url.endswith('/api/student/me'):
                return route.fulfill(json={'student': {'id': 'fixture', 'name': 'Test'}})
            if request.url.startswith('https://studio.test/api/'):
                return route.fulfill(json=dict(items=[], slots=[], voices=[], records=[]))
            return route.abort()

        with sync_playwright() as p:
            for engine in os.environ.get('STUDY_ENGINES', 'chromium').split(','):
                browser = getattr(p, engine).launch(headless=True)
                try:
                    page = browser.new_page(viewport=dict(width=390, height=844))
                    page.set_default_timeout(6000)
                    errors = []
                    page.on('pageerror', lambda exc: errors.append(str(exc)))
                    page.route('**/*', serve)
                    page.goto('https://studio.test/')
                    page.wait_for_function('sessionReady&&(!(student||admin)||!!window.studentJournal)')
                    page.evaluate("""async()=>{
                        const item={id:'pdf',title:'Sample',text:'',attachment:{name:'Sample.pdf',data:'YWJj'}};
                        const second={...item,id:'pdf2',attachment:{name:'Sample.pdf',data:'ZGVm'}};
                        learningApi=async path=>path.startsWith('materials?id=')?{item:path.endsWith('pdf2')?second:item}:{items:[item,second],page:1,pages:1};
                        window.opened=[];
                        window.teacherReader.importFile=async (file,scan,options)=>opened.push([file.name,options.targetPage]);
                        await openMaterials();
                    }""")
                    preview=page.locator('#studentMaterialPreview')
                    document=preview.get_by_role('button',name='Sample.pdf · Reader')
                    expect(document).to_be_visible()
                    expect(document).to_have_text('문서 열기')
                    expect(preview.locator('.material-detail-title')).to_be_hidden()
                    group=page.locator('#studentMaterialsList .material-title-group')
                    expect(group.locator('summary .material-list-title')).to_have_text('Sample')
                    expect(group.locator('button')).to_have_count(2)
                    if os.environ.get('LESSON_READER_PREVIEW'):
                        page.screenshot(path=os.environ['LESSON_READER_PREVIEW'],full_page=True)
                    self.assertEqual(page.evaluate('opened'), [])
                    expect(page.locator('.pdf-study,.material-docx-preview')).to_have_count(0)
                    for width,height in ((320,740),(390,844),(844,390),(768,1000),(1366,900)):
                        page.set_viewport_size(dict(width=width,height=height))
                        self.assertTrue(document.evaluate('e=>e.getBoundingClientRect().right<=innerWidth+1&&e.getBoundingClientRect().height>=44'))
                    page.set_viewport_size(dict(width=390,height=844))
                    group.locator('button').nth(1).click()
                    page.wait_for_function('opened.length===1')
                    self.assertEqual(page.evaluate('opened'), [['Sample.pdf',None]])
                    expect(page.locator('#teacherReaderPage')).to_be_visible()
                    self.assertEqual(page.evaluate("typeof renderPdfStudy"),'undefined')
                    page.evaluate("view('myLessons')")
                    page.evaluate("""()=>{
                        window.mode='error';window.saves=0;
                        api=async path=>{
                            if(path!=='studio/action')return {items:[]};
                            saves++;if(mode==='error')throw Error('저장 실패');
                            return {already_saved:mode==='duplicate'};
                        };
                        openVocabularySaveDialog('A morning walk');
                    }""")
                    # A form replaced by a new one stays in the page, closed, for a moment.
                    dialog = page.locator('.notebook-save-dialog[open]')
                    notice = dialog.locator('[role=status]')
                    save = dialog.locator('button[type=submit]')
                    dialog.locator('textarea').fill('아침 산책')
                    save.click()
                    expect(notice).to_have_css('color', 'rgb(157, 63, 54)')
                    expect(dialog.locator('textarea')).to_have_value('아침 산책')
                    page.evaluate("mode='ok'")
                    save.click()
                    # A successful save closes the form at once and confirms it with the favicon.
                    expect(dialog).to_have_count(0)
                    toast = page.locator('#guestLoginNotice.saved-notice')
                    expect(toast).to_have_text('단어장에 추가되었습니다')
                    expect(toast.locator('img')).to_have_attribute('src', '/blissful-bookmark-icon.png')
                    self.assertEqual(page.evaluate('saves'), 2)
                    page.evaluate("()=>{mode='duplicate';openScrapSaveDialog('A morning walk')}")
                    for width, height in ((320,740),(844,390),(1366,900)):
                        page.set_viewport_size(dict(width=width, height=height))
                        page.evaluate("()=>{mode='duplicate';openScrapSaveDialog('A morning walk')}")
                        self.assertTrue(dialog.evaluate("d=>d.scrollWidth<=d.clientWidth+2 && d.getBoundingClientRect().right<=innerWidth"))
                        save.click()
                        expect(dialog).to_have_count(0)
                        expect(toast).to_have_text('이미 스크랩에 있습니다')
                        self.assertTrue(toast.evaluate("e=>{const r=e.getBoundingClientRect();return r.left>=0&&r.right<=innerWidth&&r.top>=0}"))
                    # Profile speech formerly inherited purple at every severity.
                    # Exercise every named region under the composed style cascade.
                    for region in ('profileVoiceStatus','teacherProfileVoiceStatus','teacherIdentityStatus',
                                   'publicIdStatus','vocabStatus','reviewStatus','qaStatus','teacherMessageStatus',
                                   'teacherMessageReplyStatus','inlineNoteStatus',
                                   'slotWatchStatus','siteNoticeStatus','materialSaveStatus','dailyAdminStatus',
                                   'notificationStatus','boardStatus','calendarSubscriptionStatus'):
                        colors = page.evaluate("""id=>{
                            const el=document.getElementById(id);
                            return ['success','error','info'].map(state=>{
                              setStudioNotice(el,'Sample',state);return getComputedStyle(el).color
                            });
                        }""",region)
                        self.assertEqual(colors,['rgb(30, 78, 146)','rgb(157, 63, 54)','rgb(64, 75, 87)'],region)
                    self.assertEqual(errors, [])
                finally:
                    browser.close()

    def test_selected_song_row_has_even_spacing_and_icon_removal(self):
        """The highlight surrounds the whole row; removal is a labelled trash icon."""
        from urllib.parse import urlsplit
        from studio_page import load_studio_page
        songs = [dict(track=f'apple:{8234500+i}', title=title, artist='Example')
                 for i, title in enumerate(
                     ('First song', 'Second song', 'Last Christmas (Single Version)', *(f'Song {n}' for n in range(9))))]
        responses = {'/api/student/me': {'student': {'id': 'fixture', 'name': 'Test'}},
                     '/api/diary/music': dict(items=songs, dates=dict(kr='2026-12-19', billboard='2026-12-19')),
                     '/api/student/diary': dict(today='2026-12-19', items=[dict(
                         entry_id='example', day='2026-12-19', original='Hello.', visibility='private',
                         design=dict(track='apple:8234502'), free_topic=True)])}

        def serve(route):
            url = urlsplit(route.request.url)
            if url.hostname != 'studio.test':
                return route.abort()
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=load_studio_page())
            if url.path.startswith('/api/'):
                return route.fulfill(json=responses.get(url.path, dict(items=[], slots=[], voices=[], records=[])))
            return route.abort()

        with sync_playwright() as pw, pw.chromium.launch(headless=True, executable_path=os.getenv('STUDIO_CHROMIUM_PATH')) as browser:
            for width in (320, 430, 1280):
                page = browser.new_page(viewport=dict(width=width, height=800), service_workers='block')
                page.route('**/*', serve)
                page.goto('https://studio.test/?page=passes')
                page.wait_for_function('sessionReady&&(!(student||admin)||!!window.studentJournal)')
                page.evaluate("view('studentJournalPage',false,{journalPane:'entry:example'})")
                expect(page.locator('.journal-apple-toggle')).to_be_visible()
                page.locator('.journal-media-tools .journal-media-action').nth(2).click()
                sheet = page.locator('.music-sheet')
                row = sheet.locator('.music-row:has(>.music-pick[aria-pressed=true])')
                expect(row).to_have_count(1)
                geometry = row.evaluate("""el=>{
                    const r=el.getBoundingClientRect(),s=getComputedStyle(el,'::before'),list=el.closest('.music-results');
                    const icon=el.querySelector('.music-note').getBoundingClientRect();
                    const left=r.left+parseFloat(s.left),right=r.right-parseFloat(s.right),box=list.getBoundingClientRect();
                    return {color:s.backgroundColor,before:icon.left-left,after:right-el.querySelector('.music-pick').getBoundingClientRect().right,
                        clipped:left<box.left-1||right>box.right+1,overflow:list.scrollWidth>list.clientWidth+1};
                }""")
                self.assertEqual(geometry['color'], 'rgb(238, 230, 250)')
                self.assertAlmostEqual(geometry['before'], 8, delta=1)
                self.assertAlmostEqual(geometry['after'], 8, delta=1)
                self.assertFalse(geometry['clipped'] or geometry['overflow'], (width, geometry))
                remove = sheet.get_by_role('button', name='음악 제거', exact=True)
                expect(remove).to_have_text('')
                expect(remove).to_have_attribute('data-study-icon', 'trash')
                box = remove.bounding_box()
                self.assertAlmostEqual(box['width'], 44, delta=1)
                self.assertAlmostEqual(box['height'], 44, delta=1)
                self.assertTrue(remove.evaluate("e=>parseFloat(getComputedStyle(e,'::before').width)>=16"))
                remove.click()
                expect(sheet).to_be_hidden()
                expect(page.locator('.journal-apple-toggle')).to_have_count(0)
                page.close()

    def test_attached_song_does_not_squeeze_a_long_title(self):
        """A short title shares the row with the song; a long one keeps the full width."""
        from urllib.parse import urlsplit
        from studio_page import load_studio_page
        long = ('When unexpected chaos strikes your day, what is your reaction? It is reasonable to feel '
                'frustrated but it does not have to ruin your day. How do you choose gratefulness in times of hardship?')

        with sync_playwright() as pw, pw.chromium.launch(headless=True, executable_path=os.getenv('STUDIO_CHROMIUM_PATH')) as browser:
            # The title is optional here: the daily topic stays in its own reading, not in this field.
            for title, topic in ((long, ''), ('A walk', '')):
                item = dict(entry_id='example', day='2026-12-19', original='Hello.', visibility='private',
                            custom_title=title, topic_title=topic, design=dict(track='apple:8234500'), free_topic=not topic)
                responses = {'/api/student/me': {'student': {'id': 'fixture', 'name': 'Test'}},
                             '/api/diary/music': dict(items=[dict(track='apple:8234500', title='Love Options', artist='Example')]),
                             '/api/student/diary/topic': dict(topic=dict(day='2026-12-19', source='teacher', topic=topic, hint='', example='') if topic else None),
                             '/api/student/diary': dict(today='2026-12-19', items=[item])}

                def serve(route):
                    url = urlsplit(route.request.url)
                    if url.hostname != 'studio.test':
                        return route.abort()
                    if route.request.resource_type == 'document':
                        return route.fulfill(content_type='text/html; charset=utf-8', body=load_studio_page())
                    if url.path.startswith('/api/'):
                        return route.fulfill(json=responses.get(url.path, dict(items=[], slots=[], voices=[], records=[])))
                    return route.abort()

                page = browser.new_page(viewport=dict(width=430, height=800), service_workers='block')
                page.route('**/*', serve)
                page.goto('https://studio.test/?page=passes')
                page.wait_for_function('sessionReady&&(!(student||admin)||!!window.studentJournal)')
                page.evaluate("view('studentJournalPage',false,{journalPane:'entry:example'})")
                expect(page.locator('.journal-apple-toggle')).to_have_text('Love Options')
                expect(page.get_by_label('Title (Topic)')).to_have_attribute('placeholder','Title')
                for width in (320, 430, 667):
                    page.set_viewport_size(dict(width=width, height=800))
                    for expanded in (False, True):
                        toggle = page.locator('.journal-apple-toggle')
                        if toggle.get_attribute('aria-expanded') != str(expanded).lower():
                            toggle.click()
                        box = page.locator('.journal-practice-heading').evaluate("""row=>{
                            const box=e=>{const r=e.getBoundingClientRect();return {x:r.left,y:r.top,right:r.right,bottom:r.bottom,w:r.width}};
                            return {row:box(row),title:box(document.querySelector('#studentJournalPage>.diary-title-field textarea')),edit:box(row.querySelector('.journal-format>summary')),
                                song:box(row.querySelector('.journal-apple-toggle')),overflow:row.scrollWidth>row.clientWidth+1};
                        }""")
                        context = (bool(title), width, expanded, box)
                        self.assertFalse(box['overflow'], context)
                        # The title owns its row. The song shares the tool row where it fits,
                        # and otherwise starts a row of its own at the left edge.
                        self.assertAlmostEqual(box['title']['w'], box['row']['w'], delta=1, msg=context)
                        self.assertGreaterEqual(box['edit']['y'], box['title']['bottom'] - 1, context)
                        if width >= 600:
                            self.assertAlmostEqual(box['song']['y'], box['edit']['y'], delta=1, msg=context)
                            self.assertLessEqual(box['song']['right'], box['edit']['x'] + 1, context)
                        else:
                            self.assertGreaterEqual(box['song']['y'], box['edit']['bottom'] - 1, context)
                page.close()

    def test_journal_version_tabs_stay_in_place(self):
        """Switching versions must not move the tabs, whatever is above or below them."""
        from studio_page import load_studio_page
        diary = dict(today='2026-12-19', items=[dict(
            entry_id='example', day='2026-12-19', original='I will gove it to someone special.',
            corrected='I will give it to someone special.', feedback='[필수 교정] gove → give',
            visibility='private', free_topic=True,
            custom_title='Setbacks do not have to ruin your day. How do you choose gratefulness in times of hardship?')])
        responses = {'/api/student/me': {'student': {'id': 'fixture', 'name': 'Test'}},
                     '/api/student/diary': diary}

        def serve(route):
            request = route.request
            if request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=load_studio_page())
            if request.url.startswith('https://studio.test/api/'):
                path = request.url.removeprefix('https://studio.test').split('?')[0]
                return route.fulfill(json=responses.get(path, dict(items=[], slots=[], voices=[], records=[])))
            return route.abort()

        with sync_playwright() as pw, pw.chromium.launch(headless=True, executable_path=os.getenv('STUDIO_CHROMIUM_PATH')) as browser:
            for width, height in ((390, 670), (844, 390), (1280, 800)):
                for state in ('plain', 'formatting', 'practice', 'fullscreen'):
                    page = browser.new_page(viewport=dict(width=width, height=height), service_workers='block')
                    page.route('**/*', serve)
                    page.goto('https://studio.test/?page=passes')
                    page.wait_for_function('sessionReady&&(!(student||admin)||!!window.studentJournal)')
                    page.evaluate("view('studentJournalPage',false,{journalPane:'entry:example'})")
                    tabs = page.locator('.journal-switch>[data-version]')
                    expect(tabs).to_have_count(3)
                    # The letters' tools wait behind Aa.
                    tools, fold = page.locator('.diary-rich-toolbar'), page.locator('.journal-practice-heading .journal-format>summary')
                    expect(tools).to_be_hidden()
                    if tools.is_visible() != (state == 'formatting') and state in ('plain', 'formatting'):
                        fold.click()
                    if state in ('practice', 'fullscreen'):
                        page.locator('.journal-practice-toggle').click()
                        expect(page.locator('#journalPractice')).to_be_visible()
                        expect(tools).to_be_hidden()
                    if state == 'fullscreen':
                        page.locator('.journal-practice-focus').click()
                    # Scroll as far as the tabs stay clear of the sticky header and dock.
                    if state != 'fullscreen':
                        tabs.first.evaluate("e=>window.scrollBy({top:e.getBoundingClientRect().top-280,behavior:'instant'})")
                    top = lambda: tabs.first.evaluate('e=>e.getBoundingClientRect().top')
                    start = top()
                    for version in ('compare', 'corrected', 'original', 'corrected', 'compare', 'original'):
                        page.locator(f'.journal-switch>[data-version={version}]').evaluate('e=>e.click()')
                        page.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
                        self.assertAlmostEqual(top(), start, delta=1, msg=(width, state, version))
                        edit = page.locator('.journal-practice-heading>.journal-format>summary')
                        if state == 'plain':
                            (expect(edit).to_be_visible if version == 'original' else expect(edit).to_be_hidden)()
                        self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'))
                    page.close()

    def test_populated_journal_playback_menus(self):
        """Exercise both real docks in the composed page, including late diary CSS."""
        from studio_page import load_studio_page
        text = 'This morning I went for a walk. ' * 16
        diary = dict(today='2026-12-19', items=[dict(
            entry_id='example', day='2026-12-19', original=text, corrected=text,
            visibility='private', custom_title='A morning walk', free_topic=True)])
        responses = {'/api/student/me': {'student': {'id': 'fixture', 'name': 'Test'}},
                     '/api/student/diary': diary}

        def serve(route):
            request = route.request
            if request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=load_studio_page())
            if request.url.startswith('https://studio.test/api/'):
                path = request.url.removeprefix('https://studio.test').split('?')[0]
                return route.fulfill(json=responses.get(path, dict(items=[], slots=[], voices=[], records=[])))
            return route.abort()

        geometry = """el => {
          const dock = el.closest('.reader-control-dock'), trigger = el.getBoundingClientRect();
          const source = dock.nextElementSibling.getBoundingClientRect();
          const icon = getComputedStyle(el,'::before');
          const panel = el.parentElement.querySelector('.reader-settings-panel');
          const problems = [];
          if (trigger.width < 44 || trigger.height < 44 || parseFloat(icon.width) < 18 ||
              !el.contains(document.elementFromPoint(trigger.left+10,trigger.top+20))) problems.push('trigger');
          for (const node of dock.querySelectorAll('summary,button,.reader-settings-panel,.reader-dock-row,.diary-seek')) {
            const box=node.getBoundingClientRect();
            if (!box.width || !node.checkVisibility()) continue;
            if (node.scrollWidth>node.clientWidth+2 || box.left<0 || box.right>innerWidth+1)
              problems.push([node.className || node.tagName,node.scrollWidth,node.clientWidth]);
          }
          if (source.top-dock.getBoundingClientRect().bottom > 12) problems.push('excess gap');
          if (el.parentElement.open) {
            const box=panel.getBoundingClientRect();
            if (box.bottom>innerHeight+1 || box.top<0 ||
                (box.top<trigger.bottom && box.bottom>trigger.top)) problems.push('settings outside viewport or overlapping trigger');
          }
          return {problems, source:source.top, trigger:trigger.top, height:dock.getBoundingClientRect().height};
        }"""
        with sync_playwright() as p:
            for engine in os.environ.get('STUDY_ENGINES', 'chromium').split(','):
                browser = getattr(p, engine).launch(headless=True)
                try:
                    page = browser.new_page()
                    page.route('**/*', serve)
                    page.goto('https://studio.test/')
                    page.wait_for_function('sessionReady&&(!(student||admin)||!!window.studentJournal)')
                    page.evaluate("view('studentJournalPage',false,{journalPane:'entry:example'})")
                    lesson = page.locator('.journal-lesson')
                    launch = page.locator('.journal-practice-toggle')
                    expect(launch).to_have_accessible_name('Shadowing')
                    for width, height in ((1440,900),(320,740),(390,844),(844,390)):
                        page.set_viewport_size(dict(width=width, height=height))
                        expect(launch).to_have_count(1)
                        self.assertTrue(launch.evaluate('''b=>{
                            const icon=getComputedStyle(b,'::before');
                            return icon.maskImage.includes('svg') && icon.backgroundImage === 'none' &&
                                   icon.backgroundColor === 'rgb(64, 64, 64)' && parseFloat(icon.width)>=22 &&
                                   b.offsetHeight>=44 && b.offsetWidth>=44 && b.getBoundingClientRect().right<=innerWidth;
                        }'''))
                    launch.click()
                    toolbar = lesson.locator(':scope > .journal-switch')
                    expect(toolbar.locator('button[data-practice="Reader"]')).to_have_count(0)
                    shadow = toolbar.get_by_role('button',name='Shadowing',exact=True)
                    expect(shadow).to_have_attribute('aria-pressed','true')
                    for width, height in ((1440, 900), (320, 740), (390, 844), (844, 390), (640, 450)):
                        page.set_viewport_size(dict(width=width, height=height))
                        toolbar.get_by_label('읽기 글자 크기').select_option('96' if width==320 else '22')
                        for mode in ('Reader','Shadowing'):
                            with self.subTest(engine=engine, width=width, mode=mode):
                                active_section=lesson.locator('section[data-practice]:visible')
                                if active_section.get_attribute('data-practice')!=mode:
                                    active_section.locator('.reader-dock-settings>summary').click()
                                    active_section.get_by_role('button',name=mode,exact=True).click()
                                expect_shadowing_state(shadow, True)
                                expect(lesson.locator(f'section[data-practice="{mode}"] .journal-practice-source')).to_be_visible()
                                focus = toolbar.locator('.journal-practice-focus')
                                if height < 500:
                                    focus.click()
                                else:
                                    lesson.evaluate("e=>window.scrollBy(0,e.getBoundingClientRect().top-90)")
                                expect(focus).to_have_accessible_name('전체화면 종료' if height<500 else '전체화면')
                                expect(focus).to_have_css('font-size','0px')
                                self.assertTrue(toolbar.evaluate('''row=>{
                                    const shadow=row.querySelector('.study-shadow-toggle').getBoundingClientRect();
                                    const focus=row.querySelector('.journal-practice-focus').getBoundingClientRect();
                                    return Math.abs(shadow.right-row.getBoundingClientRect().right)<2 &&
                                      Math.abs(shadow.left-focus.right-6)<2 && Math.abs(shadow.y-focus.y)<2 &&
                                      [focus,shadow].every(b=>b.width===44&&b.height===44);
                                }'''))
                                dock = lesson.locator('.reader-control-dock:visible')
                                trigger = dock.locator('.reader-dock-settings>summary')
                                menu = dock.locator('.reader-settings-panel')
                                expect(menu).to_be_hidden()
                                before = trigger.evaluate(geometry)
                                self.assertEqual(before['problems'], [])
                                trigger.click()
                                expect(menu).to_be_visible()
                                expect(menu.get_by_label('영어 음성')).to_be_visible()
                                self.assert_floating_toggle(dock, caption=True)
                                page.wait_for_function("document.querySelector('.journal-playback .reader-dock-settings[open] .reader-settings-panel')?.style.getPropertyValue('--available-height')")
                                after = trigger.evaluate(geometry)
                                self.assertEqual(after['problems'], [])
                                for key in ('source','trigger','height'):
                                    self.assertAlmostEqual(before[key],after[key],delta=1)
                                self.assertTrue(lesson.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                                if width == 1440:
                                    self.assertLessEqual(after['height'], 60)
                                    menu.get_by_label('영어 음성').focus()
                                    page.keyboard.press('Escape')
                                else:
                                    trigger.press('Escape')
                                expect(menu).to_be_hidden()
                                expect(trigger).to_be_focused()
                                trigger.press('Enter')
                                expect(menu).to_be_visible()
                                trigger.click()
                                expect(menu).to_be_hidden()
                                if mode == 'Reader' and width in (320, 844):
                                    trigger.press('Control+f')
                                    bar = dock.locator('.reader-search-tools')
                                    field = bar.get_by_role('searchbox')
                                    field.fill('morning')
                                    expect(bar.locator('output')).to_have_text('1 / 16')
                                    field.press('Shift+Enter')
                                    expect(bar.locator('output')).to_have_text('16 / 16')
                                    self.assertEqual(page.evaluate("String([...CSS.highlights.get('studio-reader-match')][0])"), 'morning')
                                    self.assertTrue(bar.evaluate('el => el.scrollWidth <= el.clientWidth + 1'))
                                    field.press('Escape')
                                    expect(bar).to_be_hidden()
                                if height < 500:
                                    expect(focus).to_have_attribute('aria-pressed','true')
                                    focus.click()
                    launch.click()
                    expect(lesson).to_be_hidden()
                    expect(launch).to_be_visible()
                    expect(page.locator('.journal-practice-source .diary-rich-editor').first).to_have_text(text.strip())
                finally:
                    browser.close()

    def test_adult_readability_shared_baseline(self):
        shell=(ROOT/'static/index.html').read_text()
        styles=''.join((ROOT/path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',shell))
        # A representative cross-workspace fixture with real styling semantics:
        # personal and teacher forms, content, document list, and original text.
        markup="""<main class="wrap">
          <section id="account"><div class="card">
            <h2>로그인</h2><p id="normalCopy">영어로 소통하는 즐거움</p>
            <label id="formLabel">이메일<input id="normalInput" type="email"></label>
            <p id="helperCopy" class="tiny">입력한 이메일을 확인해 주세요.</p>
            <button id="formAction" class="primary">로그인</button>
          </div></section>
          <section id="myLessons"><div class="card">
            <h2>Lesson Materials</h2><div class="material-reading-text" id="materialCopy">Today is a beautiful day.</div>
            <p class="sub" id="studentInfo">오늘의 과제</p>
          </div></section>
          <section id="profile"><div class="card profile-details">
            <label id="profileLabel">전화번호<input type="tel"></label>
          </div></section>
          <section id="adminAllNotesPage"><div class="card">
            <h2>수업 노트</h2><p id="teacherInfo" class="tiny">최근 수업 2026-12-19</p><button class="secondary">저장</button>
          </div></section>
          <section id="sevenBeatitudes"><div class="card">
            <div class="diary-feed-body" id="communityCopy">A moment of gratitude.</div>
          </div></section>
          <section id="teacherReaderPage"><details id="readerLibrary" class="card" open>
            <summary>내 문서함</summary><div id="readerLibraryList"><div class="reader-library-row">
              <button class="reader-library-document"><span class="reader-library-thumbnail">PDF</span>
                <span class="reader-library-copy"><span class="reader-library-name">A long document name.pdf</span>
                  <span class="reader-library-meta">최근 읽기 2026-12-19 · 구간 6</span></span></button>
              <button class="secondary reader-library-star" aria-label="즐겨찾기">☆</button>
              <details class="reader-library-menu"><summary aria-label="문서 관리">⋯</summary></details>
            </div></div></details></section>
          <div class="rich-render"><span id="authored" style="font-size:12px">User formatted text</span></div>
        </main>"""
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            try:
                for width in (320,390,768,1440):
                    page=browser.new_page(viewport={'width':width,'height':900})
                    page.set_content(styles+markup)
                    for selector,size in {'#normalCopy':17,'#formLabel':16,'#normalInput':16,'#helperCopy':16,
                                          '#formAction':16,'#studentInfo':16,'#profileLabel':16,'#teacherInfo':16,
                                          '#materialCopy':22,'#communityCopy':18,'.reader-library-name':18,
                                          '.reader-library-meta':16}.items():
                        self.assertGreaterEqual(page.locator(selector).evaluate('e=>parseFloat(getComputedStyle(e).fontSize)'),size,(width,selector))
                    self.assertEqual(page.locator('#authored').evaluate('e=>getComputedStyle(e).fontSize'),'12px')
                    self.assertGreaterEqual(page.locator('#formAction').bounding_box()['height'],44)
                    self.assertEqual(page.locator('#readerLibraryList').evaluate('e=>getComputedStyle(e).overflowY'),'visible')
                    for selector in ('#readerLibrary','.reader-library-row','.reader-library-document'):
                        self.assertTrue(page.locator(selector).evaluate('e=>e.scrollWidth<=e.clientWidth+1'),(width,selector))
                    page.close()
            finally:browser.close()

    def open_reader_page(self, browser, items, on_api=None, **context):
        """Exercise the full student Reader route with synthetic documents only."""
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        data = {
            '/api/config': {},
            '/api/student/me': dict(student=dict(id='student-example', name='Example', enrollment_status='active')),
            '/api/reader/library': dict(items=items, limit=30, expiring=[]),
        }

        def serve(route):
            request = route.request
            path = urlsplit(request.url).path
            if request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=load_studio_page())
            if not path.startswith('/api/'):
                return route.abort()
            result = on_api(path, request) if on_api else None
            if result is None:
                result = data.get(path, dict(items=[], records=[], voices=[], slots=[]))
            status, result = result if isinstance(result, tuple) else (200, result)
            return route.fulfill(status=status, json=result)

        page = browser.new_page(service_workers='block', **context)
        page.set_default_timeout(6000)
        page.route('**/*', serve)
        page.goto('https://studio.test/?page=reader', timeout=30000 if context else 6000)
        expect(page.locator('#readerLibrary')).to_be_visible()
        return page

    def assert_notebook_icons(self, row, kinds, captions=False):
        icons = row.locator('button[data-notebook-action]:visible').evaluate_all("""buttons => buttons.map(b => {
            const kind=b.dataset.notebookAction,svg=b.querySelector('svg.notebook-glyph');
            const r=b.getBoundingClientRect(),g=svg.getBoundingClientRect(),zoom=r.width/44;
            const dx=(g.left+g.right-r.left-r.right)/(2*zoom),dy=(g.top+g.bottom-r.top-r.bottom)/(2*zoom);
            // The leading + and its gap move the W about six pixels right of the button center.
            const centered=kind==='vocab' ? getComputedStyle(b,'::before').content==='"+"' && dx>=4 && dx<=7 : Math.abs(dx)<=1;
            // A captioned button keeps its icon above the name.
            const caption=b.querySelector('.notebook-caption')?.getBoundingClientRect();
            const placed=caption ? g.bottom<=caption.top+1 && Math.abs(dx)<=6 : centered && Math.abs(dy)<=1;
            return [kind,svg.dataset.glyph,b.innerText.trim(),b.offsetWidth,b.offsetHeight,
                    g.width/zoom,g.height/zoom,placed];
        })""")
        expected = []
        for kind in kinds:
            size = 28 if kind == 'vocab' else 36
            if captions:
                name = dict(vocab='단어장', mistake='오답', dictionary='사전', scrap='스크랩')[kind]
                expected.append([kind, kind, name, 44, 54, 26 if kind == 'vocab' else 30, 30, True])
                continue
            expected.append([kind, kind, '', 44, 44, size, size, True])
        self.assertEqual(icons, expected)

    def assert_reader_selection_idle(self, bar):
        """Idle tools stay folded on every screen."""
        expect(bar.locator('button:enabled')).to_have_count(0)
        expect(bar).to_be_hidden()

    def open_reader_selection_menu(self, page):
        bar = page.locator('#readerSelectionActions')
        expect(bar).to_be_hidden()
        menu = page.locator('.reader-mobile-tools > summary')
        expect(menu).to_be_visible()
        menu.click()
        expect(bar).to_be_visible()
        expect(bar.locator('button:enabled:visible').first).to_be_visible()

    def assert_reader_selection_place(self, bar):
        """The action group fits inside the explicit existing document tools menu."""
        self.assertTrue(bar.evaluate('''el => {
            const r = el.getBoundingClientRect(), menu = el.closest('.reader-mobile-tool-fields').getBoundingClientRect();
            return el.closest('details').open && r.left >= menu.left && r.right <= menu.right + 1 &&
                r.left >= 0 && r.right <= innerWidth + 1 && r.top >= 0;
        }'''), bar.bounding_box())

    def test_reader_pdf_fills_available_viewport(self):
        """Long originals fill the remaining viewport, independent of toolbar height."""
        item = dict(id='viewport-pdf', name='Viewport.pdf', filename='Viewport.pdf',
                    size=200, accessed=int(time.time()))
        text = 'Read this example. ' * 100
        layout = dict(words=[], width=600, height=800)

        def on_api(path, request):
            if path == '/api/reader/library/viewport-pdf/layout':
                return layout
            if request.method == 'POST' and path == '/api/reader/library' and request.post_data_json['action'] == 'open':
                return dict(item, pages=[dict(page=n, source='embedded', text=text) for n in range(1, 88)])

        with sync_playwright() as p, p.chromium.launch(headless=True, executable_path=os.getenv('STUDIO_CHROMIUM_PATH') or None) as browser:
            for width, height in ((1366, 850), (820, 1180), (390, 844), (844, 390)):
                with self.subTest(width=width, height=height):
                    page = self.open_reader_page(browser, [item], on_api, viewport=dict(width=width, height=height))
                    layout['image'] = page.evaluate("""() => {
                        const c = document.createElement('canvas'); c.width=600; c.height=800;
                        return c.toDataURL('image/jpeg').split(',')[1];
                    }""")
                    page.locator('.reader-library-document').click()
                    pane = page.locator('#readerPdfPane')
                    expect(pane).to_be_visible()
                    page.evaluate('scrollTo(0, 0)')
                    fits = """() => {
                        const e = document.querySelector('#readerPdfPane'), r = e.getBoundingClientRect();
                        return r.height >= Math.min(190, innerHeight-r.top) &&
                               innerHeight-r.bottom <= 24 && r.bottom <= Math.max(innerHeight+2,r.top+205);
                    }"""
                    page.wait_for_function(fits)
                    expect(pane).to_have_css('overflow-y', 'auto')
                    page.set_viewport_size(dict(width=width, height=height+100))
                    page.wait_for_function(fits)
                    page.locator('#readerFocusToggle').click()
                    page.wait_for_function("document.querySelector('#teacherReaderPage').classList.contains('reader-focus-mode')")
                    page.wait_for_function("innerHeight - document.querySelector('#readerPdfPane').getBoundingClientRect().bottom <= 24")
                    page.locator('#readerFocusToggle').click()
                    page.evaluate('scrollTo(0, 0)')
                    page.wait_for_function(fits)
                    page.close()

    def test_reader_contextual_vocabulary(self):
        """Restoring a marker does not activate the toolbar until a real selection."""
        item = dict(id='sample', name='Sample.pdf', filename='Sample.pdf', size=200, accessed=int(time.time()))
        passage = 'Find alternatives today'
        saves = []

        def on_api(path, request):
            if path == '/api/reader/library/sample/layout':
                return layout
            if request.method != 'POST':
                return
            data = request.post_data_json
            if path == '/api/reader/library' and data['action'] == 'open':
                return dict(item, pages=[dict(page=1, source='embedded', text=passage)],
                            position_page=0, position_offset=passage.index('alternatives'))
            if path == '/api/studio/action' and data['action'] == 'vocab_add':
                saves.append(data)
            return dict(ok=True)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.getenv('STUDIO_CHROMIUM_PATH') or None)
            try:
                for width, height, touch in ((1366, 820, False), (360, 780, True)):
                    with self.subTest(width=width):
                        page = self.open_reader_page(browser, [item], on_api, has_touch=touch,
                                                     viewport=dict(width=width, height=height))
                        layout = page.evaluate("""text => {
                            const canvas = document.createElement('canvas');
                            canvas.width = 600; canvas.height = 800;
                            const ctx = canvas.getContext('2d');
                            ctx.fillStyle = 'white'; ctx.fillRect(0, 0, 600, 800);
                            ctx.fillStyle = 'black';
                            ctx.font = '24px sans-serif';
                            let x = 60;
                            const words = text.split(' ').map(text => {
                                const w = ctx.measureText(text).width;
                                ctx.fillText(text, x, 200);
                                const word = {text, x:x/600, y:176/800, w:w/600, h:30/800};
                                x += w + 12;
                                return word;
                            });
                            return {words, width:600, height:800, image:canvas.toDataURL('image/jpeg').split(',')[1]};
                        }""", passage)
                        page.locator('.reader-library-document').click()
                        words = page.locator('.reader-pdf-word')
                        word = words.nth(1)
                        bar = page.locator('#readerSelectionActions')
                        vocab = page.locator('#readerSelectionVocab')
                        expect(word).to_have_class(re.compile('speech-original-active'))
                        self.assert_reader_selection_idle(bar)
                        self.assertEqual(vocab.text_content().strip(), '단어장')
                        expect(page.locator('#readerBookmark')).to_have_attribute('data-study-icon', 'bookmark')
                        expect(bar.locator('[data-study-icon="bookmark"]')).to_have_count(0)
                        before = word.bounding_box()
                        select = word.tap if touch else word.click
                        select()
                        expect(bar).to_be_hidden()
                        self.assertEqual(word.bounding_box(), before)
                        self.open_reader_selection_menu(page)
                        expect(vocab).to_be_visible()
                        expect(vocab).to_be_enabled()
                        # The explicit menu must not accidentally trigger a save.
                        expect(vocab).to_have_accessible_name('단어장에 추가')
                        self.assertEqual(vocab.evaluate("b => getComputedStyle(b, '::before').content"), '"+"')
                        expect(vocab.locator('svg')).to_be_visible()
                        self.assert_notebook_icons(bar, ['vocab', 'dictionary'], captions=True)
                        self.assert_reader_selection_place(bar)
                        self.assertTrue(vocab.evaluate('''button => {
                            const r = button.getBoundingClientRect();
                            return button.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2));
                        }'''))
                        self.assertTrue(bar.evaluate("""bar => [...bar.querySelectorAll('button:not([hidden])')]
                            .every(b => b.offsetHeight >= 44 && b.offsetWidth >= 44 && b.scrollWidth <= b.clientWidth + 1)"""))
                        if not touch:
                            page.locator('#readerPdfPane').focus()
                            page.keyboard.press('Tab')
                            expect(vocab).to_be_focused()
                        page.keyboard.press('Escape')
                        self.assert_reader_selection_idle(bar)
                        if not touch:
                            expect(page.locator('#readerPdfPane')).to_be_focused()
                        select()
                        expect(bar).to_be_hidden()
                        expect(vocab).to_be_enabled()
                        page.locator('.reader-pdf-overlay').click(position=dict(x=8, y=160))
                        self.assert_reader_selection_idle(bar)
                        if touch:
                            select()
                            self.open_reader_selection_menu(page)
                            vocab.tap()
                        else:
                            # Several words are a passage, not a vocabulary entry.
                            word.drag_to(words.last)
                            self.open_reader_selection_menu(page)
                            expect(vocab).to_be_hidden()
                            expect(page.locator('#readerSelectionPractice')).to_be_visible()
                            page.keyboard.press('Escape')
                            select()
                            self.open_reader_selection_menu(page)
                            vocab.click()
                        expression = 'alternatives'
                        dialog = page.locator('dialog.notebook-save-dialog')
                        expect(dialog.locator('input')).to_have_value(expression)
                        dialog.get_by_role('button', name='저장', exact=True).click()
                        expect(dialog).to_have_count(0)
                        self.assertEqual(saves.pop(), dict(action='vocab_add', account='student-example', expression=expression, meaning='',
                                                           source_kind='reader', source_id='sample', source_page=1))
                        self.assertFalse(saves)
                        if not touch:
                            page.locator('#readerTextView').click()
                            page.locator('#readerPaper [data-offset]').nth(1).click()
                            self.open_reader_selection_menu(page)
                            expect(vocab).to_be_enabled()
                            vocab.click()
                            expect(dialog.locator('input')).to_have_value('alternatives')
                            dialog.get_by_role('button', name='취소').click()
                            self.assertFalse(saves)
                        if touch:
                            # Unfolding the toolbar does not bring back tools that cannot be used yet.
                            if page.locator('#readerMobileExpand').get_attribute('aria-expanded') == 'false':
                                page.locator('#readerMobileExpand').click()
                            self.assert_reader_selection_idle(bar)
                            page.locator('.reader-mobile-tools > summary').click()
                            for size, columns in ((dict(width=360, height=780), 4), (dict(width=320, height=640), 4),
                                                  (dict(width=740, height=360), 8)):
                                page.set_viewport_size(size)
                                tools = page.locator('.reader-mobile-tools')
                                if not tools.evaluate('el => el.open'):
                                    tools.locator(':scope > summary').click()
                                more = page.locator('#readerReadingMore')
                                group = [page.locator(q).bounding_box() for q in
                                         ('#readerZoomOut', '#readerZoomFit', '#readerZoomIn')]
                                for left, right in zip(group, group[1:]):
                                    self.assertAlmostEqual(left['y'], right['y'], delta=1, msg=(size, group))
                                    self.assertAlmostEqual(right['x'] - left['x'], 46, delta=1, msg=(size, group))
                                rows, count = tools.locator('.reader-view-actions').evaluate('''el => {
                                    const shown = [...el.querySelectorAll('button,summary')].filter(b => b.offsetWidth);
                                    return [new Set(shown.map(b => Math.round(b.getBoundingClientRect().y))).size, shown.length];
                                }''')
                                self.assertEqual(rows, -(-count // columns), (size, count))
                                expect(page.locator('#readerFind')).to_be_visible()
                                grid = tools.locator('.reader-view-actions').bounding_box()
                                menu = more.bounding_box()
                                self.assertAlmostEqual(menu['x'] + menu['width'], grid['x'] + grid['width'], delta=1, msg=size)
                                self.assertAlmostEqual(menu['y'], grid['y'], delta=1, msg=size)
                                more.click()
                                options = page.locator('#readerReadingOptions').bounding_box()
                                self.assertAlmostEqual(options['y'], group[2]['y'] + 46, delta=2)
                                more.click()
                        page.close()
            finally:
                browser.close()

    def test_reader_landscape_has_no_idle_rows_above_the_page(self):
        """A short landscape screen goes straight from the player to the page."""
        text = 'We came across a quiet garden. ' * 120
        item = dict(id='saved-example', name='A walk', filename='Story.txt', size=len(text), accessed=int(time.time()))

        def on_api(path, request):
            if request.method == 'POST' and path == '/api/reader/library' and request.post_data_json['action'] == 'open':
                return dict(item, pages=[dict(page=n, text=text, source='text') for n in (1, 2)])

        with sync_playwright() as p, p.chromium.launch(headless=True) as browser:
            page = self.open_reader_page(browser, [item], on_api, has_touch=True, viewport=dict(width=813, height=325))
            errors = []
            page.on('pageerror', lambda error: errors.append(str(error)))
            page.locator('.reader-library-document').click()
            bar, toggle, paper = (page.locator(q) for q in ('#readerSelectionActions', '.reader-page-toggle', '#readerPaper'))
            word = paper.locator('[data-offset]').nth(9)
            expect(word).to_be_visible()
            overflow = page.locator('.reader-overflow-tools')
            for width, height, focus in ((813, 325, False), (568, 320, False), (640, 360, False), (932, 430, False), (813, 325, True)):
                with self.subTest(width=width, focus=focus):
                    page.set_viewport_size(dict(width=width, height=height))
                    if focus:
                        page.locator('#readerFocusToggle').click()
                    expect(bar).to_be_hidden()
                    dock, sheet = page.locator('.document-reader-dock').bounding_box(), paper.bounding_box()
                    self.assertLess(dock['height'], 60)
                    self.assertLess(sheet['y'] - dock['y'] - dock['height'], 12)
                    self.assertAlmostEqual(sheet['width'], dock['width'], delta=12)
                    # Less frequent actions stay complete, usable and in order inside the document tools.
                    tools = page.locator('.reader-mobile-tools > summary')
                    tools.click()
                    self.assertEqual(overflow.locator('button').evaluate_all('els => els.map(e => e.title)')[:2], ['이전 문장', '다음 문장'])
                    expect(overflow.locator('button')).to_have_count(6)
                    toggle.click()
                    expect(page.locator('#readerPageSidebar')).to_be_visible()
                    if not toggle.is_visible():
                        tools.click()
                    toggle.click()
                    expect(page.locator('#readerPageSidebar')).to_be_hidden()
                    if toggle.is_visible():
                        tools.click()
                    # Selecting words never opens a menu or changes reading geometry.
                    for place in ('start', 'center'):
                        word.evaluate("(el, block) => { el.scrollIntoView({block}); scrollTo(0, 0) }", place)
                        before = word.bounding_box()
                        word.tap()
                        expect(bar).to_be_hidden()
                        self.assertEqual(word.bounding_box(), before)
                        self.open_reader_selection_menu(page)
                        self.assert_reader_selection_place(bar)
                        page.keyboard.press('Escape')
                        expect(bar).to_be_hidden()
                        self.assertEqual(word.bounding_box(), before)
                    if not focus:
                        # While the player is pinned to the screen, the tools stay below it.
                        word.tap()
                        self.open_reader_selection_menu(page)
                        page.evaluate("() => { const e = document.querySelector('#readerPaper'); e.scrollTop = 1500; scrollTo(0, 60) }")
                        expect(page.locator('#readerBackToReading')).to_be_enabled()
                        self.assert_reader_selection_place(bar)
                        page.keyboard.press('Escape')
                        page.evaluate('() => scrollTo(0, 0)')
            # Rotating back returns the same buttons to their places.
            page.locator('#readerFocusToggle').click()
            page.set_viewport_size(dict(width=1366, height=820))
            expect(overflow).to_have_count(0)
            self.assertTrue(toggle.evaluate("el => el.previousElementSibling.id === 'readerPageSidebar'"))
            self.assertEqual(page.locator('#readerTransport > button').evaluate_all('els => els.map(e => e.title)')[2::3], ['이전 문장', '다음 문장'])
            self.assertEqual(page.locator('.reader-file-actions button').evaluate_all('els => els.map(e => e.dataset.studyIcon)'),
                             ['bookmark', 'download', 'save'])
            self.assertFalse(errors)

    def test_reader_toolbar_is_even_and_keeps_the_return_target_beside_settings(self):
        """Equal buttons and gaps in every row; the target never moves its neighbours."""
        text = 'We came across a quiet garden. ' * 120
        item = dict(id='saved-example', name='A walk', filename='Story.txt', size=len(text), accessed=int(time.time()))

        def on_api(path, request):
            if request.method == 'POST' and path == '/api/reader/library' and request.post_data_json['action'] == 'open':
                return dict(item, pages=[dict(page=n, text=text, source='text') for n in range(1, 26)])

        rows = """() => {
            const items = [...document.querySelectorAll('.reader-hero :is(button,summary,input[type=range]),.document-reader-dock :is(button,summary,input[type=range]),.reader-paper-tools :is(button,summary),.reader-page-toggle,#readerPageText,#readerProgressText')]
                .filter(e => e.offsetWidth > 1 && !e.closest('.reader-mobile-tool-fields,.study-settings-dropdown'));
            const found = {};
            for (const e of new Set(items)) {
                const r = e.getBoundingClientRect();
                (found[Math.round((r.top + r.height / 2) / 4)] ??= []).push([e.id || e.title, r.left, r.right, /BUTTON|SUMMARY/.test(e.tagName)]);
            }
            return Object.values(found).map(row => row.sort((a, b) => a[1] - b[1]));
        }"""
        with sync_playwright() as p, p.chromium.launch(headless=True) as browser:
            for width, height, mode in ((320, 640, 'expanded'), (360, 740, 'expanded'), (413, 800, 'expanded'), (413, 800, 'collapsed'),
                                        (360, 740, 'collapsed'), (568, 320, 'landscape'), (640, 360, 'landscape'), (740, 360, 'landscape'),
                                        (813, 325, 'landscape'), (932, 430, 'landscape'), (1366, 820, 'desktop')):
                with self.subTest(width=width, mode=mode):
                    page = self.open_reader_page(browser, [item], on_api, has_touch=True, is_mobile=mode != 'desktop',
                                                 viewport=dict(width=width, height=height))
                    errors = []
                    page.on('pageerror', lambda error: errors.append(str(error)))
                    page.locator('.reader-library-document').click()
                    word, target = page.locator('#readerPaper [data-offset]').nth(3), page.locator('#readerBackToReading')
                    expect(word).to_be_visible()
                    if mode == 'expanded':
                        page.locator('#readerMobileExpand').click()
                    before = page.evaluate(rows)
                    if mode in ('expanded', 'landscape'):
                        sizes = {round(right - left) for row in before for _, left, right, control in row if control}
                        self.assertEqual(len(sizes), 1, before)
                        for row in before:
                            for a, b in zip(row, row[1:]):
                                self.assertAlmostEqual(b[1] - a[2], 4, delta=1, msg=row)
                    if mode != 'collapsed':
                        expect(target).to_be_visible()
                        expect(target).to_be_disabled()
                        row = next(row for row in before if any(e[0] == 'readerBackToReading' for e in row))
                        names = [e[0] for e in row]
                        self.assertEqual(names[names.index('readerBackToReading') + 1], '재생 설정')
                    if mode != 'desktop':
                        # Phones reach the page after one, two or three tight rows.
                        top = page.evaluate("document.querySelector('#readerPaper').getBoundingClientRect().top + scrollY")
                        limit = dict(collapsed=122, expanded=219).get(mode, 126)
                        self.assertLessEqual(top, limit)
                    library = next(row for row in before if any(e[0] == 'readerLibraryOpen' for e in row))
                    names = [e[0] for e in library]
                    self.assertEqual(names[names.index('readerLibraryOpen') + 1], 'readerFocusToggle')
                    page.evaluate("""() => { const e = document.querySelector('#readerPaper');
                        e.scrollTop = 1500; if (e.scrollTop < 100) scrollTo(0, 1500) }""")
                    expect(target).to_be_enabled()
                    def places(found):
                        return sorted((e[0], round(e[1])) for row in found for e in row if e[3] and e[0] != 'readerBackToReading')
                    self.assertEqual(places(page.evaluate(rows)), places(before))
                    self.assertTrue(target.evaluate("""b => { const r = b.getBoundingClientRect();
                        return r.bottom <= innerHeight && r.right <= innerWidth && b.contains(document.elementFromPoint(r.x + r.width/2, r.y + r.height/2)) }"""))
                    target.click()
                    expect(target).to_be_disabled()
                    expect(word).to_be_in_viewport()
                    self.assertFalse(errors)
                    page.close()

    def test_saved_material_opens_by_reference_and_returns_to_its_older_page(self):
        """Opening a stored file must not download it or send it back to the server."""
        calls, item = [], dict(id='m1', title='Sample', text='', attachment=dict(name='Sample.pdf', material_id='m1'))
        prior = dict(part='', fingerprint='')
        pages = [dict(page=n, text=f'Page {n} text.', source='embedded') for n in (1, 2, 3)]

        def on_api(path, request):
            if '/reader/' in path or 'attachment' in path or path == '/api/studio/materials':
                calls.append((path, request.method, request.headers.get('x-studio-attachments'), request.post_data or '', request.url))
            if path == '/api/studio/materials':
                return dict(item=item) if 'id=' in request.url else dict(items=[item], page=1, pages=1)
            if path == '/api/learning/position':
                return dict(position=prior)
            if path == '/api/studio/attachment':
                return dict(attachment=dict(name='Sample.pdf', data='YWJj'))
            if path == '/api/student/reader/document':
                return dict(id='saved-file', name='Sample.pdf', pages=pages,
                            layout=dict(page=1, width=600, height=800, image='', words=[]))
            if path.endswith('/layout'):
                return dict(width=600, height=800, image='', words=[])

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                for older_page in (None, 3):
                    page = self.open_reader_page(browser, [], on_api, viewport=dict(width=1366, height=850))
                    errors = []; page.on('pageerror', lambda exc: errors.append(str(exc)))
                    if older_page:
                        prior.update(part=f'pdf-view:{older_page}', fingerprint=page.evaluate("StudioReadingPosition.fingerprint('YWJj')"))
                    calls.clear()
                    page.evaluate("openMaterials('','m1')")
                    expect(page.locator('#teacherReaderPage')).to_be_visible()
                    expect(page.locator('#readerSourceLabel')).to_contain_text(str(older_page or 1))
                    detail = next(c for c in calls if c[0] == '/api/studio/materials' and c[2])
                    self.assertEqual(detail[2], 'deferred')
                    opened = [json.loads(c[3]) for c in calls if c[0] == '/api/student/reader/document']
                    self.assertEqual([(o['source'], 'data' in o) for o in opened], [({'material_id': 'm1'}, False)])
                    # Only a student with an older saved page needs the file, to confirm it is unchanged.
                    self.assertEqual(sum(c[0] == '/api/studio/attachment' for c in calls), int(bool(older_page)))
                    # The first page came with the document. Only a later page is asked for.
                    expect(page.locator('#readerPdfImages [data-page="1"] img')).to_have_count(1)
                    self.assertFalse([c for c in calls if c[0].endswith('/layout') and 'page=1' in c[4]])
                    self.assertFalse(errors)
                    page.close()
            finally:
                browser.close()

    def practice_server(self, owner='student-example'):
        """The real practice rules over a synthetic in-memory database."""
        import sqlite3
        from datetime import datetime, timedelta, timezone
        from studio_shadow_practice import practice_items, update_practice
        db = sqlite3.connect(':memory:', check_same_thread=False)
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        db.execute('CREATE TABLE studio_items(id TEXT PRIMARY KEY, kind TEXT, owner TEXT, payload TEXT, created REAL)')

        def source(_db, _owner, data, restricted):
            return {k: data[k] for k in ('source_kind', 'source_id', 'source_page') if k in data}

        def change(**data):
            return update_practice(db, owner, dict(dict(account='student:' + owner), **data),
                                   datetime.now(timezone(timedelta(hours=9))), source)
        return (lambda: practice_items(db, owner)), change

    # Counts live microphones and recording URLs, without a real microphone.
    PRACTICE_AUDIO = """(()=>{
      window.micTracks=0;const urls=new Set();window.liveUrls=()=>urls.size;
      const create=URL.createObjectURL.bind(URL),revoke=URL.revokeObjectURL.bind(URL);
      URL.createObjectURL=blob=>{const url=create(blob);if(blob.type==='audio/synthetic')urls.add(url);return url};
      URL.revokeObjectURL=url=>{urls.delete(url);revoke(url)};
      Object.defineProperty(navigator,'mediaDevices',{configurable:true,value:{addEventListener(){},enumerateDevices:async()=>[],
        getUserMedia:async()=>{micTracks++;let live=true;return {getTracks:()=>[{stop(){if(live){live=false;micTracks--}}}]}}}});
      window.MediaRecorder=class{constructor(){this.state='inactive';this.mimeType='audio/synthetic'}start(){this.state='recording'}
        stop(){this.state='inactive';queueMicrotask(()=>{this.ondataavailable?.({data:new Blob(['x'.repeat(200)],{type:'audio/synthetic'})});this.onstop?.()})}};
    })()"""

    def open_practice_reader(self, browser, text, server, calls=None, **context):
        items, change = server
        item = dict(id='saved-example', name='A walk', filename='Story.txt', size=len(text), accessed=int(time.time()))

        def on_api(path, request):
            if calls is not None and request.method == 'POST':
                calls.append(path)
            if path == '/api/reader/library' and request.method == 'POST' and request.post_data_json['action'] == 'open':
                return dict(item, pages=[dict(page=1, text=text, source='text')])
            if path == '/api/studio/shadow-practice':
                return dict(items=items()) if request.method == 'GET' else change(**request.post_data_json)

        class Practice:
            @staticmethod
            def new_page(**options):
                page = browser.new_page(**options)
                page.add_init_script(self.PRACTICE_AUDIO)
                return page
        return self.open_reader_page(Practice, [item], on_api, **context)

    def test_reader_word_and_sentence_tools_and_both_practice_choices(self):
        text = 'We came across a quiet garden. Another sentence.'
        for width, height in ((320, 700), (390, 844), (844, 390), (1366, 850)):
            server = items, change = self.practice_server()
            with self.subTest(width=width), sync_playwright() as p, p.chromium.launch(headless=True, executable_path=os.getenv('STUDIO_CHROMIUM_PATH') or None) as browser:
                page = self.open_practice_reader(browser, text, server, viewport=dict(width=width, height=height))
                errors = []
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.locator('.reader-library-document').click()
                expect(page.locator('#readerShadowPanel,#readerShadowToggle,#readerSelectionMistake')).to_have_count(0)
                bar = page.locator('#readerSelectionActions')
                words = page.locator('#readerPaper [data-offset]')
                names = lambda: bar.locator(':scope > button:visible').evaluate_all('all=>all.map(b=>b.innerText.trim())')

                def select_sentence():
                    words.nth(0).evaluate("""el=>{const words=el.closest('#readerPaper').querySelectorAll('[data-offset]');
                      const range=document.createRange();range.setStartBefore(words[0]);range.setEndAfter(words[5]);
                      getSelection().removeAllRanges();getSelection().addRange(range)}""")
                    # Selecting alone shows nothing. Only the document menu does.
                    page.wait_for_timeout(100)
                    self.open_reader_selection_menu(page)
                words.first.click()
                self.open_reader_selection_menu(page)
                self.assertEqual(names(), ['단어장', '사전'])
                page.keyboard.press('Escape')
                select_sentence()
                self.assertEqual(names(), ['스크랩', '일기', '연습장'])
                self.assert_reader_selection_place(bar)
                page.locator('#readerSelectionPractice').click()
                # The choice takes the buttons' own place, without a dialog.
                self.assertEqual(names(), [])
                expect(page.locator('dialog:modal')).to_have_count(0)
                choices = bar.locator('.practice-add-choice button')
                expect(choices).to_have_text(['추가만 하기', '추가하고 바로 연습'])
                self.assert_reader_selection_place(bar)
                self.assertTrue(all(h >= 44 for h in choices.evaluate_all('all=>all.map(b=>b.offsetHeight)')))
                choices.first.press('Escape')
                self.assertEqual(names(), ['스크랩', '일기', '연습장'])
                self.assertEqual(items(), [])
                page.locator('#readerSelectionPractice').click()
                choices.first.click()
                expect(bar).to_be_hidden()
                expect(page.locator('#teacherReaderPage')).to_be_visible()
                row, = items()
                self.assertEqual((row['text'], row['source_kind'], row['source_id'], row['source_title']),
                                 ('We came across a quiet garden', 'reader', 'saved-example', 'A walk'))
                select_sentence()
                page.locator('#readerSelectionPractice').click()
                choices.last.click()
                expect(page.locator('#practiceShadowPanel .practice-record')).to_be_visible()
                expect(page.locator('#teacherReaderPage')).to_be_hidden()
                self.assertEqual(len(items()), 1)
                page.locator('#practiceBack').click()
                expect(page.locator('#readerPaper')).to_contain_text('We came across')
                self.assertEqual(errors, [])

    def test_practice_notebook_search_filters_order_and_progress(self):
        long = 'I keep a short diary. It helps me remember new words. I read it again on Sunday.'
        for width, height in ((320, 700), (390, 844), (844, 390), (1366, 850)):
            server = items, change = self.practice_server()
            change(action='add', text='That makes sense.', source_kind='toofish', source_id='post', source_title='Everyday English')
            change(action='add', text=long, source_kind='journal')
            finished = change(action='add', text='Could you say that again?', source_kind='lesson_note', source_title='Lesson 12')['id']
            change(action='status', id=finished, status='done')
            calls = []
            with self.subTest(width=width), sync_playwright() as p, p.chromium.launch(headless=True, executable_path=os.getenv('STUDIO_CHROMIUM_PATH') or None) as browser:
                page = self.open_practice_reader(browser, long, server, calls, viewport=dict(width=width, height=height))
                errors = []
                page.on('pageerror', lambda e: errors.append(str(e)))
                page.evaluate('studioPracticeNotebook.open()')
                cards, box = page.locator('#practiceItems article'), page.get_by_role('searchbox', name='연습 문장 검색')
                expect(cards).to_have_count(3)
                expect(page.locator('.practice-group > h3')).to_have_count(3)
                box.fill('lesson 12')
                expect(cards).to_have_count(1)
                box.fill('MAKES sense')
                expect(cards).to_contain_text(['That makes sense.'])
                box.fill('')
                choose = lambda name: page.locator('#practiceFilter').get_by_role('button', name=name, exact=True).click()
                for name, count in (('미연습', 2), ('연습 중', 0), ('완료', 1), ('전체', 3)):
                    choose(name)
                    expect(cards).to_have_count(count)
                fits = "e=>e.scrollWidth<=e.clientWidth+1"
                self.assertTrue(page.locator('#shadowPracticePage').evaluate(fits))
                # Adding by hand, twice, keeps one copy.
                page.get_by_text('문장 추가', exact=True).click()
                for _ in range(2):
                    page.get_by_role('textbox', name='연습할 영어 문장').fill('See you next week.')
                    page.locator('#practiceAddForm [type=submit]').click()
                    expect(cards).to_have_count(4)
                    expect(page.get_by_role('textbox', name='연습할 영어 문장')).to_have_value('')
                page.get_by_text('문장 추가', exact=True).click()
                card = cards.filter(has_text='See you next week.')
                # Rename and delete stay inside the small menu.
                expect(page.get_by_role('button', name='이름 변경')).to_have_count(0)
                card.locator('.notebook-mistake-menu summary').click()
                page.get_by_role('button', name='이름 변경').click()
                card.get_by_role('textbox', name='이름').fill('Goodbye')
                card.get_by_role('button', name='저장').click()
                expect(card.locator('h4')).to_have_text('Goodbye')
                card.locator('.notebook-mistake-menu summary').click()
                page.get_by_role('button', name='삭제', exact=True).click()
                expect(cards).to_have_count(3)
                page.locator('#studioToast button').click()
                expect(cards).to_have_count(4)
                self.assertEqual(len(items()), 4)

                # Practise through one passage and on to the next. Nothing scrolls or moves by itself.
                page.get_by_role('button', name='이어서 연습').click()
                sentence, record = page.locator('.shadow-studio-sentence'), page.locator('.practice-record')
                expect(sentence).to_have_text('See you next week.')
                page.locator('#practiceDetailClose').click()
                cards.filter(has_text='I keep a short diary').get_by_role('button', name='연습하기').click()
                expect(sentence).to_have_text('I keep a short diary.')
                expect(record).to_be_in_viewport()
                where = "()=>[scrollY,...['.shadow-studio-sentence','.practice-record','.shadow-studio-next'].flatMap(s=>{const r=document.querySelector(s).getBoundingClientRect();return [r.x,r.y,r.width,r.height]})].map(Math.round)"
                before = page.evaluate(where)
                record.click()
                expect(record).to_have_text('녹음 종료')
                page.wait_for_timeout(2100)
                self.assertEqual(page.evaluate(where), before)
                record.click()
                expect(page.locator('.reader-shadow-recording-results')).to_be_visible()
                self.assertEqual(page.evaluate(where), before)
                expect(record).to_be_focused()
                self.assertTrue(page.locator('#practiceNotebookDetail').evaluate(fits))
                overlap = page.locator('#practiceShadowPanel button:visible').evaluate_all("""all=>all.some((a,i)=>all.slice(i+1).some(b=>{
                  const x=a.getBoundingClientRect(),y=b.getBoundingClientRect();
                  return x.left<y.right-1&&y.left<x.right-1&&x.top<y.bottom-1&&y.top<x.bottom-1}))""")
                self.assertFalse(overlap)
                # Recording alone never asks for an assessment.
                self.assertFalse([c for c in calls if 'pronunciation' in c])
                forward = page.locator('.shadow-studio-next')
                forward.click()
                expect(sentence).to_have_text('It helps me remember new words.')
                expect(forward).to_be_focused()
                page.wait_for_function('micTracks===0')
                row = next(r for r in items() if r['text'] == long)
                self.assertEqual((row['status'], row['offset']), ('active', long.index('It helps')))

                # A second device continues from the same sentence.
                other = self.open_practice_reader(browser, long, server, viewport=dict(width=width, height=height))
                other.evaluate('studioPracticeNotebook.open()')
                other.get_by_role('button', name='이어서 연습').click()
                expect(other.locator('.shadow-studio-sentence')).to_have_text('It helps me remember new words.')
                other.close()

                forward.click()
                forward.click()
                expect(sentence).to_have_text('That makes sense.')
                row = next(r for r in items() if r['text'] == long)
                self.assertEqual((row['status'], row['offset']), ('done', 0))
                expect(forward).to_have_text('마치기')
                forward.click()
                expect(cards).to_have_count(4)
                choose('완료')
                expect(cards).to_have_count(2)
                self.assertEqual(errors, [])

    def test_leaving_practice_releases_the_microphone_and_every_recording(self):
        server = items, change = self.practice_server()
        change(action='add', text='Read this sentence aloud.')
        with sync_playwright() as p, p.chromium.launch(headless=True, executable_path=os.getenv('STUDIO_CHROMIUM_PATH') or None) as browser:
            page = self.open_practice_reader(browser, 'Read this.', server, viewport=dict(width=390, height=844))
            page.evaluate('studioPracticeNotebook.open()')
            record = page.locator('.practice-record')
            start = lambda: page.locator('#practiceItems').get_by_role('button', name='연습하기').click()
            start()
            record.click()
            page.wait_for_function('micTracks===1')
            record.click()
            page.wait_for_function('micTracks===0&&liveUrls()===1')
            record.click()
            page.wait_for_function('micTracks===1')
            page.evaluate("view('myLessons')")
            page.wait_for_function('micTracks===0&&liveUrls()===0')
            expect(page.locator('#practiceShadowPanel audio')).to_have_count(0)
            # The takes of the last visit are gone.
            page.evaluate('studioPracticeNotebook.open()')
            start()
            expect(record).to_have_text('녹음')
            # Another account on the same page never sees the list.
            page.evaluate("student={...student,id:'someone-else'};syncNav()")
            expect(page.locator('#practiceItems article')).to_have_count(0)
            expect(page.locator('#practiceShadowPanel audio')).to_have_count(0)

    def test_reader_selection_saves_only_after_explicit_document_menu(self):
        """A saved text or original PDF should use the same actions, even on a collapsed phone."""
        text = 'We came across a quiet garden.'
        items = [dict(id='saved-example', name='A walk', filename='Story.txt', size=len(text), accessed=int(time.time()))]
        writes = []

        def on_api(path, request):
            if path == '/api/reader/library/lesson-file/layout':
                return dict(width=600, height=800, image='', words=[
                    dict(text=word, x=.08 + i*.14, y=.25, w=.11, h=.05) for i, word in enumerate(text.split())])
            if request.method != 'POST':
                return
            if path == '/api/reader/library' and request.post_data_json['action']=='open':
                return dict(items[0], pages=[dict(page=1, text=text, source='text')])
            if path == '/api/student/reader/document':
                return dict(id='lesson-file', name=request.post_data_json['name'],
                            pages=[dict(page=1, text=text, source='embedded')])
            if path in ('/api/studio/action', '/api/learning/mistakes'):
                writes.append(request.post_data_json)
                return dict(saved=1, id='new-mistake')

        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            try:
                page=self.open_reader_page(browser,items,on_api,has_touch=True,viewport=dict(width=1366,height=850))
                errors=[]; page.on('pageerror',lambda error:errors.append(str(error)))
                page.locator('.reader-library-document').click()
                word=page.locator('#readerPaper [data-offset]').filter(has_text='garden')
                tools=page.locator('#readerSelectionActions')
                dialog=page.locator('.notebook-save-dialog[open]')
                self.assert_reader_selection_idle(tools)
                word.click()
                self.open_reader_selection_menu(page)
                actions=tools.locator('button:visible')
                expect(actions).to_have_count(2)
                for index,name in enumerate(('단어장에 추가','사전')):
                    expect(actions.nth(index)).to_have_accessible_name(name)
                page.locator('.reader-mobile-tools > summary').click()
                expect(tools).to_be_hidden()
                self.open_reader_selection_menu(page)
                page.locator('.reader-mobile-tools > summary').click()
                expect(tools).to_be_hidden()
                for width,height,scale in ((320,740,1),(320,840,2),(360,780,1),(390,844,1),(844,390,1),(1366,850,1)):
                    page.set_viewport_size(dict(width=width,height=height))
                    page.evaluate('zoom=>document.body.style.zoom=zoom',scale)
                    word.tap() if width<=390 else word.click()
                    self.open_reader_selection_menu(page)
                    expect(tools.locator('button:visible:enabled')).to_have_count(2)
                    self.assert_notebook_icons(tools, ['vocab', 'dictionary'], captions=True)
                    self.assert_reader_selection_place(tools)
                    self.assertTrue(tools.evaluate("""el=>[...el.querySelectorAll('button:not([hidden])')].every(b=>{
                        const r=b.getBoundingClientRect();
                        const named=b.querySelector('.notebook-caption').getBoundingClientRect(),inside=named.left>=r.left&&named.right<=r.right&&named.bottom<=r.bottom;
                        return r.left>=0&&r.right<=innerWidth+1&&r.top>=0&&r.bottom<=innerHeight+1&&
                            inside&&b.offsetWidth>=44&&b.offsetHeight>=44&&b.scrollWidth<=b.clientWidth+1&&
                            b.contains(document.elementFromPoint(r.left+r.width/2,r.top+r.height/2));
                    })"""),width)
                    expect(tools.locator('#readerSelectionPractice')).to_be_hidden()
                    expect(tools.locator('#readerSelectionMistake')).to_have_count(0)
                    page.keyboard.press('Escape')
                    self.assert_reader_selection_idle(tools)

                def save(selector, field, expected, source, ident):
                    self.open_reader_selection_menu(page)
                    tools.locator(selector).click()
                    expect(dialog.locator(f'[name="{field}"]')).to_have_value(expected)
                    dialog.get_by_role('button',name='저장',exact=True).click()
                    expect(dialog).to_have_count(0)
                    expect(page.locator('#guestLoginNotice.saved-notice')).to_contain_text('에 추가되었습니다')
                    submitted=writes[-1]
                    self.assertEqual((submitted[field],submitted['source_kind'],submitted['source_id']),
                                     (expected,source,ident))

                word.click()
                page.locator('#readerPaper').click(position=dict(x=6,y=6))
                self.assert_reader_selection_idle(tools)
                word.click()
                save('#readerSelectionVocab','expression','garden','reader','saved-example')
                self.assertEqual(writes[-1]['source_page'],1)
                page.locator('#readerFocusToggle').click()
                word.click()
                self.open_reader_selection_menu(page)
                page.keyboard.press('Escape')
                self.assert_reader_selection_idle(tools)
                expect(page.locator('#readerFocusToggle')).to_have_attribute('aria-pressed','true')
                select_phrase=lambda:page.evaluate("""()=>{
                    const words=document.querySelectorAll('#readerPaper [data-offset]'), range=document.createRange();
                    range.setStartBefore(words[1]);range.setEndAfter(words[2]);
                    getSelection().removeAllRanges();getSelection().addRange(range);
                }""")
                select_phrase()
                save('#readerSelectionScrap','text','came across','reader','saved-example')
                page.locator('#readerFocusToggle').click()
                page.evaluate("""()=>teacherReader.importFile(new File(['example'],'Lesson.pdf'),null,{materialId:'lesson'})""")
                pdf_words=page.locator('#readerPdfImages .reader-pdf-word')
                expect(pdf_words.first).to_be_visible()
                self.assert_reader_selection_idle(tools)
                pdf_words.nth(1).tap()
                expect(tools.locator('#readerSelectionVocab')).to_be_enabled()
                save('#readerSelectionVocab','expression','came','material','lesson')
                pdf_words.nth(1).tap()
                self.open_reader_selection_menu(page)
                tools.locator('#readerSelectionDictionary').click()
                popup=page.locator('.studio-dictionary')
                expect(popup.get_by_role('searchbox')).to_have_value('came')
                expect(popup.get_by_role('link',name='영한사전')).to_be_visible()
                self.assertTrue(page.evaluate("""()=>{
                    const p=document.querySelector('.studio-dictionary').getBoundingClientRect();
                    return [...document.querySelectorAll('#readerPdfImages .reader-pdf-word')].slice(1,2).every(word=>{
                        const w=word.getBoundingClientRect();
                        return p.right<=w.left||p.left>=w.right||p.bottom<=w.top||p.top>=w.bottom});
                }"""))
                popup.get_by_role('button',name='사전 닫기').click()
                pdf_words.nth(1).hover();page.mouse.down();pdf_words.nth(2).hover();page.mouse.up()
                save('#readerSelectionScrap','text','came across','material','lesson')
                self.assertEqual(writes[-1]['source_page'],1)
                page.evaluate("""()=>teacherReader.importFile(new File(['example'],'Body.txt'),null,
                    {origin:notebookOrigin('lesson_note','note'),fromBody:true})""")
                expect(word).to_be_visible()
                select_phrase()
                save('button[aria-label="스크랩에 추가"]','text','came across','lesson_note','note')
                self.assertNotIn('source_page',writes[-1])
                self.assertEqual(errors,[])
            finally:
                browser.close()

    def test_ai_dictionary_popup_keeps_reading_and_saves_one_sense(self):
        """The popup leaves text, scrolling and playback alone, on every screen size."""
        folder = os.environ.get('DICTIONARY_SCREENSHOTS')
        paragraph = 'We walked along the river for a while. Then we sat on the bank and watched the boats. '
        text = '\n\n'.join([paragraph * 3] * 12)
        items = [dict(id='saved-example', name='A walk', filename='Story.txt', size=len(text), accessed=int(time.time()))]
        asked, writes, state = [], [], dict(fail=False)
        senses = [dict(expression='bank', pronunciation='/bæŋk/', part_of_speech='명사', meaning=meaning, example=example,
                       example_translation=translation, fits_context=fits) for meaning, example, translation, fits in (
            ('강둑, 둑', 'They had a picnic on the bank.', '그들은 강둑에서 소풍을 했다.', True),
            ('은행', 'The bank opens at nine.', '은행은 9시에 연다.', False))]

        def on_api(path, request):
            if path == '/api/learning/dictionary':
                if request.method != 'POST':
                    return dict(enabled=True, folders=['여행 영어'])
                asked.append(request.post_data_json)
                return dict(text='bank', direction='en-ko', kind='word', context_meaning='강가의 둑', context_note='강과 배가 함께 나와요.',
                            senses=senses, saved=[dict(expression='Bank', meaning='은행')])
            if request.method != 'POST':
                return
            if path == '/api/reader/library' and request.post_data_json['action'] == 'open':
                return dict(items[0], pages=[dict(page=1, text=text, source='text')])
            if path == '/api/studio/action':
                writes.append(request.post_data_json)
                return dict(ok=True)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.getenv('STUDIO_CHROMIUM_PATH') or None)
            try:
                for width, height, zoom in ((1366, 850, 1), (820, 1180, 1), (390, 844, 1), (320, 700, 1), (844, 390, 1), (1366, 850, 1.5)):
                    with self.subTest(width=width, zoom=zoom):
                        asked.clear(); writes.clear()
                        page = self.open_reader_page(browser, items, on_api, has_touch=True, viewport=dict(width=width, height=height))
                        errors = []; page.on('pageerror', lambda error: errors.append(str(error)))
                        page.evaluate('z=>document.body.style.zoom=z', zoom)
                        page.locator('.reader-library-document').click()
                        expect(page.locator('#readerPaper [data-offset]').filter(has_text='bank').nth(10)).to_be_attached()
                        spots = page.evaluate("""()=>{
                            const area={left:10,top:10,right:990,bottom:790},size={width:380,height:400};
                            const at=avoid=>{const s=StudioDictionary.chooseSpot(size,area,avoid);return [s.left,s.top,s.height,s.separate]};
                            const line=(top,right=900)=>({left:100,right,top,bottom:top+30});
                            return [at([]),at([line(100)]),at([line(700)]),at([line(700,500)]),at([line(420)])];
                        }""")
                        self.assertEqual(spots, [[610, 10, 400, False], [610, 390, 400, False], [610, 10, 400, False],
                                                 [610, 10, 400, False], [610, 10, 400, False]])
                        page.evaluate("""()=>{
                            const words=[...document.querySelectorAll('#readerPaper [data-offset]')].filter(w=>w.textContent==='bank');
                            const word=words[4],range=document.createRange();word.scrollIntoView({block:'end'});
                            range.selectNodeContents(word);getSelection().removeAllRanges();getSelection().addRange(range);
                            window.chosenWord=word;
                        }""")
                        lookup = page.locator('#readerSelectionDictionary')
                        self.open_reader_selection_menu(page)
                        expect(lookup).to_be_enabled()
                        page.wait_for_timeout(300)  # The selection toolbar settles before measuring.
                        before = page.evaluate("()=>[scrollY,document.querySelector('#readerPaper').scrollTop]")
                        # The words behind the popup keep their playback highlight.
                        page.evaluate("()=>{chosenWord.nextElementSibling.classList.add('speech-word-active');document.querySelector('#teacherReaderPage').classList.add('reader-playback-active')}")
                        lookup.dispatch_event('click')
                        popup = page.locator('.studio-dictionary')
                        page.get_by_role('button', name='동의하고 찾기').click()
                        expect(popup.locator('.dictionary-sense')).to_have_count(2)
                        expect(popup.locator('.dictionary-context')).to_contain_text('강가의 둑')
                        self.assertEqual(asked[0]['text'], 'bank')
                        self.assertEqual(asked[0]['sentence'], 'Then we sat on the bank and watched the boats.')
                        self.assertIn('walked along the river', asked[0]['paragraph'])
                        page.wait_for_timeout(450)
                        layout = page.evaluate("""()=>{
                            const p=document.querySelector('.studio-dictionary').getBoundingClientRect(),w=chosenWord.getBoundingClientRect();
                            return {inside:p.left>=0&&p.top>=0&&p.right<=innerWidth+1&&p.bottom<=innerHeight+1,
                                covers:!(p.right<=w.left||p.left>=w.right||p.bottom<=w.top||p.top>=w.bottom),height:p.height,
                                right:innerWidth-p.right,selected:String(getSelection()),reading:document.querySelectorAll('.speech-word-active').length,
                                scroll:[scrollY,document.querySelector('#readerPaper').scrollTop]};
                        }""")
                        if folder:
                            os.makedirs(folder, exist_ok=True)
                            page.screenshot(path=f'{folder}/dictionary-{width}-{zoom}.png')
                        self.assertTrue(layout['inside'], layout)
                        self.assertFalse(layout['covers'], layout)
                        self.assertGreater(layout['height'], 110, layout)
                        self.assertLess(layout['right'], 32, layout)
                        self.assertEqual((layout['selected'], layout['reading'], layout['scroll']), ('bank', 1, before))
                        saves = popup.locator('.dictionary-save')
                        more = popup.locator('.dictionary-more')
                        if width <= 760 or height <= 540:
                            # Phones start with the first sense. Everything else is one tap away.
                            expect(saves.nth(0)).to_be_visible()
                            expect(saves.nth(1)).to_be_hidden()
                            expect(more).to_have_text('다른 뜻 1개 · 더 보기')
                            more.click()
                            expect(popup.locator('select')).to_be_visible()
                        expect(more).to_have_count(0)
                        expect(saves.nth(0)).to_be_enabled()
                        expect(saves.nth(1)).to_be_disabled()  # This sense is already saved.
                        self.assertTrue(popup.evaluate("e=>e.scrollWidth<=e.clientWidth+1"))
                        # Drag by the header, then use the keyboard.
                        box = popup.bounding_box()
                        page.mouse.move(box['x'] + box['width'] / 2, box['y'] + 20)
                        page.mouse.down(); page.mouse.move(box['x'] + box['width'] / 2 - 60, 60, steps=4); page.mouse.up()
                        moved = popup.bounding_box()
                        self.assertTrue(moved['x'] < box['x'] or moved['y'] != box['y'] or box['x'] < 13, (box, moved))
                        popup.get_by_role('button', name='사전 위치 이동').press('ArrowDown')
                        self.assertGreaterEqual(popup.bounding_box()['y'], moved['y'])
                        # A failed save keeps the popup and can be repeated.
                        popup.locator('select').evaluate("s=>{s.value='f:여행 영어';s.dispatchEvent(new Event('change'))}")
                        page.evaluate("()=>{const real=api;window.realApi=api;api=async(path,...rest)=>{if(path==='studio/action')throw Error('저장 실패');return real(path,...rest)}}")
                        saves.nth(0).click()
                        expect(popup.locator('[role=status]').first).to_contain_text('저장 실패')
                        page.evaluate('()=>{api=realApi}')
                        saves.nth(0).click()
                        expect(popup).to_have_count(0)
                        toast = page.locator('#guestLoginNotice.saved-notice')
                        expect(toast).to_have_text('단어장에 추가되었습니다')
                        if folder:
                            page.screenshot(path=f'{folder}/toast-{width}-{zoom}.png')
                        self.assertEqual(len(writes), 1)
                        self.assertEqual({key: writes[0].get(key) for key in ('expression', 'meaning', 'pronunciation', 'part_of_speech',
                            'context_meaning', 'folder', 'source_kind', 'source_id', 'source_page', 'source_sentence')},
                            dict(expression='bank', meaning='강둑, 둑', pronunciation='/bæŋk/', part_of_speech='명사', context_meaning='강가의 둑',
                                 folder='여행 영어', source_kind='reader', source_id='saved-example', source_page=1,
                                 source_sentence='Then we sat on the bank and watched the boats.'))
                        self.assertEqual(page.evaluate("()=>[scrollY,document.querySelector('#readerPaper').scrollTop]"), before)
                        # Looking up a word does not lose a half-written note.
                        page.evaluate("openMistakeSaveDialog('bank')")
                        note = page.locator('.notebook-save-dialog')
                        note.locator('[name=explanation]').fill('강가의 둑')
                        page.evaluate("openStudioDictionary('bank')")
                        expect(popup.locator('.dictionary-sense')).to_have_count(2)
                        popup.get_by_role('button', name='사전 닫기').click()
                        expect(note.locator('[name=explanation]')).to_have_value('강가의 둑')
                        note.get_by_role('button', name='취소', exact=True).click()
                        expect(note).to_have_count(0)
                        # Escape closes only the popup, and the same lookup is not paid for twice.
                        page.evaluate("openStudioDictionary('bank')")
                        expect(popup.locator('.dictionary-sense')).to_have_count(2)
                        page.evaluate("openStudioDictionary('bank')")
                        expect(popup.locator('.dictionary-sense')).to_have_count(2)
                        self.assertEqual(len(asked), 2)
                        if zoom == 1:
                            # At rest it opens at the top right, below the player, on every screen.
                            page.evaluate('''()=>{
                                document.querySelector('#teacherReaderPage').classList.remove('reader-playback-active');
                                for(const e of document.querySelectorAll('.speech-word-active'))e.classList.remove('speech-word-active');
                                const words=[...document.querySelectorAll('#readerPaper [data-offset]')].filter(w=>{const r=w.getBoundingClientRect();return r.top>0&&r.bottom<innerHeight-4});
                                window.restWord=words.filter(w=>w.offsetLeft<80).at(-1);
                                openStudioDictionary('bank',{anchor:restWord});
                            }''')
                            expect(popup.locator('.dictionary-sense')).to_have_count(2)
                            page.wait_for_timeout(450)
                            place, player, word = popup.bounding_box(), page.locator('.document-reader-dock').bounding_box(), page.evaluate(
                                '()=>{const r=restWord.getBoundingClientRect();return {x:r.x,y:r.y,width:r.width,height:r.height}}')
                            if folder:
                                page.screenshot(path=f'{folder}/rest-{width}.png')
                            self.assertGreaterEqual(place['y'], player['y'] + player['height'])
                            self.assertLess(place['y'], height * .4)
                            self.assertGreaterEqual(place['height'], 190)
                            self.assertLess(width - place['x'] - place['width'], 32)
                            self.assertTrue(place['y'] + place['height'] <= word['y'] or place['x'] >= word['x'] + word['width'], (place, word))
                        page.keyboard.press('Escape')
                        expect(popup).to_have_count(0)
                        self.assertEqual(errors, [])
                        page.close()
            finally:
                browser.close()

    def test_ai_dictionary_switches_definitions_and_remembers_the_choice(self):
        folder = os.environ.get('DICTIONARY_SCREENSHOTS')
        item = dict(id='saved-example', name='A walk', filename='Story.txt', size=40, accessed=int(time.time()))
        asked, chosen, account = [], [], dict(mode='ko')

        def on_api(path, request):
            data = request.post_data_json if request.method == 'POST' else None
            if path == '/api/learning/dictionary/mode':
                chosen.append(data['mode'])
                account['mode'] = data['mode']
                return dict(mode=data['mode'])
            if path == '/api/learning/dictionary':
                if not data:
                    return dict(enabled=True, folders=[], mode=account['mode'])
                asked.append(data['mode'])
                english = data['mode'] == 'en'
                return dict(context_meaning='', context_note='', saved=[], senses=[dict(
                    expression='bank', pronunciation='/bæŋk/', part_of_speech='noun' if english else '명사', fits_context=False,
                    meaning='the land along the side of a river' if english else '강둑, 둑', example='They sat on the bank.',
                    example_translation='' if english else '그들은 강둑에 앉았다.')])

        with sync_playwright() as p, p.chromium.launch(headless=True, executable_path=os.getenv('STUDIO_CHROMIUM_PATH') or None) as browser:
            for width, height, zoom in ((1366, 850, 1), (820, 1180, 1), (390, 844, 1), (320, 700, 1), (844, 390, 1), (1366, 850, 1.5)):
                with self.subTest(width=width, zoom=zoom):
                    asked.clear(); chosen.clear(); account['mode'] = 'ko'
                    page = self.open_reader_page(browser, [item], on_api, has_touch=True, viewport=dict(width=width, height=height))
                    errors = []; page.on('pageerror', lambda error: errors.append(str(error)))
                    page.evaluate('z=>document.body.style.zoom=z', zoom)
                    popup = page.locator('.studio-dictionary')
                    korean = popup.get_by_role('button', name='영한사전')
                    english = popup.get_by_role('button', name='영영사전')
                    page.evaluate("openStudioDictionary('bank')")
                    page.get_by_role('button', name='동의하고 찾기').click()
                    expect(popup.locator('.dictionary-meaning')).to_have_text('강둑, 둑')
                    expect(korean).to_have_attribute('aria-pressed', 'true')
                    english.click()
                    expect(popup.locator('.dictionary-meaning')).to_have_text('the land along the side of a river')
                    expect(english).to_have_attribute('aria-pressed', 'true')
                    expect(korean).to_have_attribute('aria-pressed', 'false')
                    if folder:
                        os.makedirs(folder, exist_ok=True)
                        page.screenshot(path=f'{folder}/mode-{width}-{zoom}.png')
                    layout = popup.evaluate('''p=>{
                        const row=[...p.querySelectorAll('.dictionary-top>*,.dictionary-mode>button')].map(e=>e.getBoundingClientRect());
                        const box=p.getBoundingClientRect(),scale=p.currentCSSZoom||1,title=p.querySelector('.dictionary-top h3'),r=title.getBoundingClientRect();
                        const modes=[...p.querySelectorAll('.dictionary-mode>button')];
                        return {inside:row.every(b=>b.left>=box.left-1&&b.right<=box.right+1),
                            fits:[title,...modes].every(e=>e.scrollWidth<=e.clientWidth+1),
                            clear:r.right<=modes[0].getBoundingClientRect().left+1,
                            tall:modes.every(b=>b.getBoundingClientRect().height>=43*scale),
                            row:p.querySelector('.dictionary-top').getBoundingClientRect().height<=48*scale}}''')
                    self.assertEqual(layout, dict(inside=True, fits=True, clear=True, tall=True, row=True))
                    # Going back is not paid for twice.
                    korean.click()
                    expect(popup.locator('.dictionary-meaning')).to_have_text('강둑, 둑')
                    english.click()
                    expect(popup.locator('.dictionary-meaning')).to_have_text('the land along the side of a river')
                    self.assertEqual((asked, chosen), (['ko', 'en'], ['en', 'ko', 'en']))
                    page.evaluate("openStudioDictionary('bank')")
                    expect(english).to_have_attribute('aria-pressed', 'true')
                    expect(popup.locator('.dictionary-meaning')).to_have_text('the land along the side of a river')
                    self.assertEqual(errors, [])
                    page.close()
            # Another device starts with the account's choice.
            page = self.open_reader_page(browser, [item], on_api, viewport=dict(width=390, height=844))
            asked.clear(); chosen.clear()
            page.evaluate("openStudioDictionary('bank')")
            page.get_by_role('button', name='동의하고 찾기').click()
            expect(page.get_by_role('button', name='영영사전')).to_have_attribute('aria-pressed', 'true')
            expect(page.locator('.dictionary-meaning')).to_have_text('the land along the side of a river')
            self.assertEqual((asked, chosen), (['en'], []))

    def test_saving_forms_open_beside_the_text_and_protect_written_words(self):
        """The dictionary's place, no dimmed page, and no lost writing."""
        text = 'We came across a quiet garden. ' * 60
        item = dict(id='saved-example', name='A walk', filename='Story.txt', size=len(text), accessed=int(time.time()))
        writes = []

        def on_api(path, request):
            if request.method != 'POST':
                return
            if path == '/api/reader/library' and request.post_data_json['action'] == 'open':
                return dict(item, pages=[dict(page=1, text=text, source='text')])
            if path in ('/api/studio/action', '/api/learning/mistakes'):
                writes.append(request.post_data_json)
                return dict(saved=1, id='new', ok=True)

        with sync_playwright() as p, p.chromium.launch(headless=True, executable_path=os.getenv('STUDIO_CHROMIUM_PATH') or None) as browser:
            for width, height in ((1366, 850), (820, 1180), (390, 844), (320, 700), (844, 390)):
                with self.subTest(width=width):
                    writes.clear()
                    page = self.open_reader_page(browser, [item], on_api, has_touch=True, viewport=dict(width=width, height=height))
                    errors = []; page.on('pageerror', lambda error: errors.append(str(error)))
                    page.locator('.reader-library-document').click()
                    words = page.locator('#readerPaper [data-offset]').filter(has_text='came')
                    expect(words.first).to_be_visible()
                    words.first.click()
                    # One tap selects; only the explicit menu exposes the action.
                    self.open_reader_selection_menu(page)
                    page.locator('#readerSelectionVocab').click()
                    form = page.locator('.notebook-save-dialog')
                    expect(form.locator('[name=expression]')).to_have_value('came')
                    page.wait_for_timeout(100)
                    self.assertFalse(form.evaluate("d=>d.matches(':modal')"))
                    place, word, player = form.bounding_box(), words.first.bounding_box(), page.locator('.document-reader-dock').bounding_box()
                    self.assertTrue(place['x'] >= word['x'] + word['width'] or place['y'] >= word['y'] + word['height'], (place, word))
                    self.assertGreaterEqual(place['y'], player['y'] + player['height'])
                    self.assertLessEqual(place['y'] + place['height'], height + 1)
                    self.assertLess(width - place['x'] - place['width'], 32)
                    save = form.get_by_role('button', name='저장', exact=True)
                    self.assertTrue(save.evaluate("b=>{const r=b.getBoundingClientRect();return b.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))}"))
                    # Written words are never replaced by another form.
                    form.locator('[name=meaning]').fill('came upon')
                    page.evaluate("openMistakeSaveDialog('garden')")
                    expect(form).to_have_count(1)
                    expect(form.locator('[name=meaning]')).to_have_value('came upon')
                    save.click()
                    expect(form).to_have_count(0)
                    self.assertEqual((writes[-1]['expression'], writes[-1]['meaning']), ('came', 'came upon'))
                    # An untouched form gives way, and Escape closes only the form.
                    page.evaluate("openMistakeSaveDialog('quiet')")
                    page.evaluate("openVocabularySaveDialog('garden')")
                    expect(form).to_have_count(1)
                    expect(form.locator('[name=expression]')).to_have_value('garden')
                    page.keyboard.press('Escape')
                    expect(form).to_have_count(0)
                    expect(page.locator('#readerPaper')).to_be_visible()
                    self.assertEqual(errors, [])
                    page.close()

    def test_ai_dictionary_lookup_and_save_do_not_interrupt_playback(self):
        text = 'We walked along the river for a while. Then we sat on the bank and watched the boats. ' * 20
        item = dict(id='saved-example', name='A walk', filename='Story.txt', size=len(text), accessed=int(time.time()))
        # A timed device voice. No audio or provider is involved.
        voice = """(() => {
            window.speechCalls=[];
            window.SpeechSynthesisUtterance=class{constructor(text){this.text=text}};
            const synth={speaking:false,paused:false,pending:false,addEventListener(){},removeEventListener(){},
                getVoices:()=>[{name:'Google US English',lang:'en-US',voiceURI:'test',localService:true}],
                speak(u){speechCalls.push('speak');this.speaking=true;const words=[...u.text.matchAll(/\\S+/g)];
                    const next=()=>{const word=words.shift();if(!synth.speaking||!word)return;
                        u.onboundary?.({name:'word',charIndex:word.index,charLength:word[0].length});setTimeout(next,120)};
                    setTimeout(()=>{u.onstart?.({});next()},20)},
                cancel(){speechCalls.push('cancel');this.speaking=false},pause(){speechCalls.push('pause')},resume(){speechCalls.push('resume')}};
            Object.defineProperty(window,'speechSynthesis',{value:synth,configurable:true});
        })()"""

        def on_api(path, request):
            if path == '/api/learning/dictionary':
                if request.method != 'POST':
                    return dict(enabled=True, folders=[])
                return dict(context_meaning='강둑', context_note='', saved=[], senses=[dict(
                    expression='bank', pronunciation='', part_of_speech='명사', meaning='강둑', example='', example_translation='', fits_context=True)])
            if request.method == 'POST' and path == '/api/reader/library' and request.post_data_json['action'] == 'open':
                return dict(item, pages=[dict(page=1, text=text, source='text')])
            if path == '/api/studio/action':
                return dict(ok=True)

        class VoicedBrowser:
            def __init__(self, browser):
                self.browser = browser

            def new_page(self, **options):
                page = self.browser.new_page(**options)
                page.add_init_script(voice)
                return page

        with sync_playwright() as p, p.chromium.launch(headless=True, executable_path=os.getenv('STUDIO_CHROMIUM_PATH') or None) as browser:
            page = self.open_reader_page(VoicedBrowser(browser), [item], on_api, viewport=dict(width=1366, height=850))
            page.locator('.reader-library-document').click()
            expect(page.locator('#readerPaper [data-offset]').first).to_be_visible()
            page.evaluate("()=>{const v=document.querySelector('#readerVoice');v.value='device:google';v.dispatchEvent(new Event('change',{bubbles:true}))}")
            page.locator('.reader-play').click()
            position = "()=>Number(document.querySelector('#readerPaper .speech-word-active')?.dataset.offset||0)"
            page.wait_for_function('()=>('+position+')()>0')
            page.evaluate("""()=>{
                const word=[...document.querySelectorAll('#readerPaper [data-offset]')].filter(w=>w.textContent==='bank')[3],range=document.createRange();
                range.selectNodeContents(word);getSelection().removeAllRanges();getSelection().addRange(range);speechCalls.length=0;
            }""")
            lookup = page.locator('#readerSelectionDictionary')
            self.open_reader_selection_menu(page)
            expect(lookup).to_be_enabled()
            before = page.evaluate(position)
            lookup.click()
            page.get_by_role('button', name='동의하고 찾기').click()
            page.locator('.dictionary-save').click()
            expect(page.locator('.studio-dictionary')).to_have_count(0)
            expect(page.locator('#guestLoginNotice')).to_have_text('단어장에 추가되었습니다')
            page.wait_for_function('before=>('+position+')()>before', arg=before)
            expect(page.locator('.reader-play')).to_have_attribute('aria-label', '일시 정지')
            self.assertEqual(page.evaluate('speechCalls'), [])

    def test_reader_library_menu_preserves_rows(self):
        now = int(time.time())
        items = [dict(id=name, name=name, filename=name, size=42, accessed=now-i, expires=now+864000)
                 for i, name in enumerate(('Lesson.pdf', 'Story.txt'))]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                for width, height, zoom in ((1440, 900, 1), (320, 740, 1), (844, 390, 1), (1440, 1100, 2)):
                    with self.subTest(width=width, zoom=zoom):
                        page = self.open_reader_page(browser, items)
                        page.set_viewport_size(dict(width=width, height=height))
                        if zoom != 1:
                            page.evaluate("zoom => document.body.style.zoom = zoom", zoom)
                        triggers = page.locator('.reader-library-menu > summary')
                        expect(triggers).to_have_count(2)
                        for trigger in triggers.all():
                            expect(trigger).to_have_attribute('data-studio-more','')
                            expect(trigger.locator('svg.studio-more-icon circle')).to_have_count(3)
                            expected_rotation = 'matrix(0, 1, -1, 0, 0, 0)' if width <= 760 or height <= 540 else 'none'
                            expect(trigger.locator('svg.studio-more-icon')).to_have_css('transform',expected_rotation)
                        panel = page.locator('.reader-library-menu > .reader-library-menu-actions').first
                        controls = page.locator('.reader-library-row, .reader-library-document, .reader-library-menu > summary')
                        rects = 'els => els.map(el => el.getBoundingClientRect().toJSON())'
                        triggers.first.scroll_into_view_if_needed()
                        before = controls.evaluate_all(rects)
                        triggers.first.click()
                        expect(panel).to_be_visible()
                        self.assertEqual(controls.evaluate_all(rects), before)
                        expect(triggers.first).to_have_attribute('aria-expanded', 'true')
                        expect(panel).to_be_in_viewport(ratio=0.99)
                        expect(panel).to_have_css('padding', '1px')
                        expect(panel).to_have_css('row-gap', '0px')
                        expect(panel.get_by_role('button').first).to_have_css('padding-left', '5px')
                        expect(panel.locator('.reader-library-management-meta')).to_contain_text('만료일')
                        buttons = panel.get_by_role('button')
                        expect(buttons).to_have_count(6)
                        for button in buttons.all():
                            self.assertGreaterEqual(button.bounding_box()['height'], 44)
                            button.click(trial=True)
                        buttons.first.press('Escape')
                        expect(panel).to_be_hidden()
                        expect(triggers.first).to_be_focused()
                        expect(triggers.first).to_have_attribute('aria-expanded', 'false')
                        triggers.first.press('Enter')
                        expect(panel).to_be_visible()
                        triggers.last.press('Enter')
                        expect(panel).to_be_hidden()
                        expect(page.locator('.reader-library-menu[open]')).to_have_count(1)
                        page.locator('.reader-page-title').click()
                        expect(page.locator('.reader-library-menu[open]')).to_have_count(0)
                        page.close()
            finally:
                browser.close()

    def test_page_headings_share_their_content_edges(self):
        """Titles start and actions end at the content edges on every shared page shell."""
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        html = load_studio_page()
        person = dict(id='example', name='Example', enrollment_status='active')
        items = [dict(id=name, name=name, filename=name, size=50, accessed=10) for name in ('One.txt', 'Two.txt')]
        report = dict(start='2026-01-01', end='2026-01-31', totals={}, payments=[], passes=[], monthly={},
                      expense_categories={}, bundles={}, templates=[], entries=[])
        session = {}
        data = {
            '/api/student/me': session,
            '/api/config': {},
            '/api/reader/library': dict(items=items, limit=30, expiring=[]),
            '/api/admin/accounting': report,
            '/api/admin/material-library': dict(items=[], page=1, pages=1),
        }

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if path.startswith('/api/'):
                return route.fulfill(json=data.get(path, dict(
                    items=[], records=[], orders=[], events=[], students=[person], voices=[], slots=[],
                    threads=[], lessons=[], entries=[], options=[], reviews=[], page=1, pages=1)))
            return route.abort()

        # page, heading row, title, last action, content below the heading, desktop content width
        reader = ('teacherReaderPage', '.reader-hero', '.reader-page-title', '#readerAddToggle', '#readerLibrary', 1200)
        reviews = ('reviews', '.reviews-hero', 'h1', '#reviewPerks', ':scope > .card:not(.hidden,[hidden])', 790)
        pages = {
            'teacher': (
                reader, reviews,
                ('extras', '.hero', 'h1', None, '#extraTeacher', 1200),
                ('accountingPage', '.teacher-page-heading', 'h2', '#acctAdd', '.acct-panel', 1200),
                ('teacherLibraryPage', '.teacher-page-heading', 'h2', '.teacher-library-new', '.teacher-library-body', 1280),
                ('teacherMessagesPage', '.teacher-page-heading', 'h2', '.studio-action-group', '.teacher-split', 790),
            ),
            'student': (
                reader, reviews,
                ('myLessons', '.hero', 'h1', None, '#journeyPanel', 1280),
                ('profile', '.hero', 'h1', None, '.profile-grid', 790),
            ),
        }
        measure = """([id, row, title, action, body]) => {
            const root=document.getElementById(id), seen=e=>e && e.getClientRects().length;
            const one=s=>s && [...root.querySelectorAll(s)].find(seen).getBoundingClientRect().toJSON();
            return {row:one(row), title:one(title), action:one(action), body:one(body),
                    overflow:document.documentElement.scrollWidth-innerWidth};
        }"""
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                for role, targets in pages.items():
                    session.clear()
                    session.update(student=person if role == 'student' else None, teacher=role == 'teacher')
                    page = browser.new_page(service_workers='block')
                    page.set_default_timeout(6000)
                    page.route('**/*', serve)
                    page.goto('https://studio.test/')
                    expect(page.locator('body')).to_have_attribute('data-studio-session-role', role)
                    for target in targets:
                        page.evaluate('id=>{view(id)}', target[0])
                        expect(page.locator('#' + target[0])).to_be_visible()
                        for width, height in ((1917, 1000), (1280, 800), (768, 1024), (844, 390), (390, 844), (320, 740)):
                            with self.subTest(role=role, page=target[0], width=width):
                                page.set_viewport_size(dict(width=width, height=height))
                                box = page.evaluate(measure, list(target[:5]))
                                row, title, action, body = (box[key] for key in ('row', 'title', 'action', 'body'))
                                self.assertLessEqual(box['overflow'], 1)
                                self.assertAlmostEqual(row['left'], body['left'], delta=1)
                                self.assertAlmostEqual(row['right'], body['right'], delta=1)
                                self.assertAlmostEqual(title['left'], body['left'], delta=1)
                                # Phone titles may wrap beside a description, depending on the installed Korean font.
                                if width >= 768:
                                    self.assertLess(title['height'], 50, 'the title stays on one line')
                                if width == 1917:
                                    self.assertAlmostEqual(body['width'], target[5], delta=1)
                                if action:
                                    self.assertAlmostEqual(action['right'], body['right'], delta=1)
                                    # The review description stays beside its title, so its button wraps on phones.
                                    if width >= (768 if target[0] == 'reviews' else 390):
                                        self.assertLess(action['top'], title['bottom'])
                                        self.assertGreater(action['bottom'], title['top'])
                    page.close()
                # An open document returns to the full-width workspace, with files still droppable beside the list.
                page = self.open_reader_page(browser, items, viewport=dict(width=1917, height=1000))
                self.assertGreater(page.locator('#teacherReaderPage').bounding_box()['width'], 1800)
                page.locator('#readerAddToggle').click()
                page.locator('#readerEntryOpen').click()
                page.locator('#readerText').fill('A short passage to read.')
                page.locator('#readerLoadText').click()
                expect(page.locator('#readerLibrary')).to_be_hidden()
                for selector in ('.reader-hero', '.reader-workspace'):
                    self.assertGreater(page.locator(selector).bounding_box()['width'], 1800)
            finally:
                browser.close()

    def test_reader_library_toolbar_dropdowns_and_filter_reset(self):
        items = [dict(id=name, name=name, filename=name, size=50, accessed=100-i, favorite=i == 0)
                 for i, name in enumerate(('Zebra.pdf', 'Apple.txt'))]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = self.open_reader_page(browser, items)
                titles = page.locator('.reader-library-name')
                expect(titles).to_have_text(['Zebra.pdf', 'Apple.txt'])
                expect(page.locator('#readerLibraryOpen')).to_be_hidden()
                anchors = page.locator('.reader-hero,#readerLibrarySearch,#readerFolders,.reader-library-row')
                rects = 'els => els.map(el => el.getBoundingClientRect().toJSON())'
                for width, height in ((1440, 900), (320, 740), (844, 390)):
                    page.set_viewport_size(dict(width=width, height=height))
                    for key in ('Add', 'Filter', 'Info'):
                        with self.subTest(width=width, menu=key):
                            trigger = page.locator(f'#reader{key}Toggle')
                            panel = page.locator(f'#reader{key}Menu > .studio-dropdown-panel')
                            if key == 'Info':
                                # Wider fonts must wrap the text instead of pushing the panel off a phone.
                                page.locator('#readerLibraryPolicy').evaluate("e=>{e.textContent='마지막으로 연 날부터 90일간 비공개로 안전하게 보관'}")
                            trigger.scroll_into_view_if_needed()
                            before = anchors.evaluate_all(rects)
                            trigger.click()
                            expect(panel).to_be_in_viewport(ratio=0.99)
                            expect(trigger).to_have_attribute('aria-expanded', 'true')
                            self.assertEqual(anchors.evaluate_all(rects), before)
                            page.keyboard.press('Escape')
                            expect(trigger).to_be_focused()
                            expect(trigger).to_have_attribute('aria-expanded', 'false')
                            self.assertEqual(anchors.evaluate_all(rects), before)

                page.set_viewport_size(dict(width=390, height=844))
                toggle, reset = page.locator('#readerFilterToggle'), page.locator('#readerFilterReset')
                file_type = page.locator('#readerLibraryType')
                sort = page.locator('#readerLibrarySort')
                favorites = page.locator('#readerLibraryFavorites')
                toggle.press('Enter')
                expect(sort).to_be_visible()
                expect(reset).to_be_hidden()
                sort.select_option('name')
                expect(titles).to_have_text(['Apple.txt', 'Zebra.pdf'])
                expect(reset).to_be_visible()
                file_type.select_option('txt')
                expect(titles).to_have_text(['Apple.txt'])
                favorites.check()
                expect(titles).to_have_count(0)
                expect(reset).to_be_visible()
                favorites.press('Escape')
                expect(toggle).to_be_focused()
                expect(toggle).to_have_attribute('data-active', 'true')
                expect(toggle).to_have_accessible_name('필터 및 정렬 적용 중')
                toggle.click()
                expect(favorites).to_be_checked()
                reset.click()
                expect(titles).to_have_text(['Zebra.pdf', 'Apple.txt'])
                expect(file_type).to_have_value('')
                expect(file_type).to_be_focused()
                expect(sort).to_have_value('recent')
                expect(favorites).not_to_be_checked()
                expect(reset).to_be_hidden()
                expect(toggle).not_to_have_attribute('data-active', 'true')
            finally:
                browser.close()

    def test_reader_library_colors_only_selected_buttons_and_title_icons(self):
        items = [dict(id=name, name=name, filename=name, size=50, accessed=100-i, created=1, favorite=i == 0,
                      progress=.1, position_page=2, folder='') for i, name in enumerate(('Zebra.pdf', 'Apple.txt'))]
        items += [dict(items[0], id=f'Filed {folder}', name='Filed.pdf', folder=folder, accessed=90) for folder in ('Accounts for solicitors', 'BLP', '묵상')]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = self.open_reader_page(browser, items)
                for width in (1440, 390):
                    page.set_viewport_size(dict(width=width, height=844))
                    for selector in ('#readerAddToggle', '#readerFilterToggle', '#readerContinue',
                                     '.reader-library-star[aria-pressed=false]', '.reader-library-menu > summary'):
                        with self.subTest(width=width, selector=selector):
                            expect(page.locator(selector).first).to_have_css('background-color', 'rgb(255, 255, 255)')
                    resume = page.locator('#readerContinue')
                    # The library title is plain; only the books in its icon are colored.
                    title = page.locator('#readerLibrary > summary > .reader-library-title')
                    expect(title).to_have_css('background-color', 'rgba(0, 0, 0, 0)')
                    for icon, colored in ((title, 3), (resume, 2)):
                        fills = icon.locator('path').evaluate_all('els => els.map(el => getComputedStyle(el).fill)')
                        self.assertEqual(len(set(fills) - {'none'}), colored)
                    self.assertLessEqual(page.locator('#readerLibrarySearch').bounding_box()['width'], 300)
                    self.assertLess(resume.bounding_box()['width'], page.locator('#readerLibrary').bounding_box()['width'] * .75)
                expect(page.locator('#readerLibrarySearch')).to_have_css('background-color', 'rgb(255, 255, 255)')
                page.set_viewport_size(dict(width=1440, height=844))
                lavender = 'rgb(238, 232, 245)'
                for toggle in ('#readerAddToggle', '#readerFilterToggle', '#readerInfoToggle', '.reader-library-menu > summary'):
                    toggle = page.locator(toggle).first
                    toggle.click()
                    expect(toggle).to_have_css('background-color', lavender)
                    page.keyboard.press('Escape')
                    expect(toggle).to_have_css('background-color', 'rgb(255, 255, 255)')
                # With room: search, filter and 추가 on the page title row, 이어서 읽기 at the end of the library title row.
                box = lambda s: page.locator(s).bounding_box()
                row = [box(s) for s in ('#readerLibrarySearch', '#readerFilterToggle', '#readerAddToggle')]
                for before, after in zip(row, row[1:]):
                    self.assertAlmostEqual(before['y'], after['y'], delta=1)
                    self.assertAlmostEqual(after['x'] - before['x'] - before['width'], 8, delta=1)
                self.assertAlmostEqual(box('#readerLibrary > summary')['y'], box('#readerContinue')['y'], delta=1)
                # ← → beside the Reader title follow the folders just visited.
                back, forward = (page.get_by_role('button', name=n) for n in ('뒤로 가기', '앞으로 가기'))
                chosen, cards = page.locator('.reader-folder[aria-pressed=true]'), page.locator('.reader-folder')
                expect(back).to_be_disabled()
                expect(forward).to_be_disabled()
                arrow = box('#readerHistoryBack')
                self.assertEqual((arrow['width'], arrow['height']), (32, 32))
                self.assertAlmostEqual(arrow['y'] + 16, row[0]['y'] + row[0]['height'] / 2, delta=1)
                names = cards.evaluate_all('els => els.map(el => el.title)')
                cards.nth(0).click()
                cards.nth(1).click()
                self.assertAlmostEqual(box('#readerLibrarySearch')['x'], row[0]['x'], delta=1)
                back.click()
                expect(chosen).to_have_attribute('title', names[0])
                back.click()
                expect(chosen).to_have_count(0)
                expect(back).to_be_disabled()
                expect(forward).to_be_focused()
                # A press just outside the drawn button still counts.
                arrow = box('#readerHistoryForward')
                page.mouse.click(arrow['x'] + 16, arrow['y'] - 5)
                expect(chosen).to_have_attribute('title', names[0])
                cards.nth(2).click()
                expect(forward).to_be_disabled()
                # Inside a folder the title leads out; outside it folds the library.
                page.locator('#readerLibrary > summary').click()
                expect(chosen).to_have_count(0)
                expect(page.locator('#readerLibrarySearch')).to_be_visible()
                page.locator('#readerLibrarySearch').fill('zebra')
                page.set_viewport_size(dict(width=390, height=844))
                expect(page.locator('#readerLibrary #readerLibrarySearch')).to_have_value('zebra')
                expect(page.locator('#readerLibrarySearch')).to_be_focused()
                page.locator('#readerLibrarySearch').fill('')
                for width in (1440, 844, 390):
                    page.set_viewport_size(dict(width=width, height=844))
                    edge = lambda s, side: page.locator(s).first.evaluate('(el, side) => el.getBoundingClientRect()[side]', side)
                    for side, names in (('left', ('#readerLibrary > summary > .reader-library-title',
                                                  '.reader-folder' if width > 390 else '.reader-folder-cover', '.reader-library-row', '.reader-library-thumbnail')),
                                        ('right', ('#readerContinue' if width > 390 else '#readerInfoToggle', '.reader-library-menu > summary', '.reader-library-row'))):
                        with self.subTest(width=width, side=side):
                            edges = [edge(name, side) for name in names]
                            self.assertLessEqual(max(edges) - min(edges), 1, dict(zip(names, edges)))
                    # One 8px rhythm between the title, the way back in, the folders and the list.
                    if width > 390:
                        # Three folders keep the width of one column each; the other places stay empty.
                        cards = page.locator('.reader-folder').evaluate_all('els => els.map(el => el.getBoundingClientRect().width)')
                        self.assertEqual(len(cards), 3)
                        self.assertLessEqual(max(cards) - min(cards), 1)
                        columns = 5 if width == 1440 else 3
                        row = page.locator('.reader-library-row').first.bounding_box()['width']
                        label = page.locator('.reader-folder-label', has_text='Accounts for solicitors')
                        self.assertTrue(label.evaluate('el => el.scrollHeight <= el.clientHeight + 1'))
                        heights = page.locator('.reader-folder').evaluate_all('els => els.map(el => el.getBoundingClientRect().height)')
                        self.assertLessEqual(max(heights) - min(heights), 1)
                        self.assertAlmostEqual(cards[0], (row - 8 * (columns - 1)) / columns, delta=1)
                    stack = ['#readerInfoToggle', '#readerContinue', '#readerLibrarySearch'] if width == 390 else []
                    for above, below in zip(stack, stack[1:]):
                        self.assertAlmostEqual(edge(below, 'top') - edge(above, 'bottom'), 8, delta=1)
                    self.assertAlmostEqual(edge('#readerLibraryList', 'top') - edge('.reader-folder' if width > 390 else '.reader-folder-caption', 'bottom'), 8, delta=1)
                    self.assertAlmostEqual(edge('.reader-library-menu > summary', 'left') - edge('.reader-library-star', 'right'), 8, delta=1)
            finally:
                browser.close()

    def test_reader_title_before_save_in_sidebar_and_in_library(self):
        import base64
        items, writes = [], []
        text = 'Hello, everyone! Welcome to my class.'
        pages = [dict(page=1, source='text', text=text)]

        def on_api(path, request):
            if path == '/api/reader/library' and request.method == 'GET':
                return dict(items=items, folders=['Winter'], limit=30, expiring=[])
            if request.method != 'POST':
                return
            if path == '/api/student/reader/document':
                data = request.post_data_json
                writes.append(data)
                items.append(dict(id='example', name=data['title'], filename=data['name'], folder=data['folder'],
                                  accessed=int(time.time()), size=len(text)))
                return dict(items[0], pages=pages)
            if path == '/api/reader/library':
                data = request.post_data_json
                if data['action'] == 'rename':
                    writes.append(data)
                    items[0]['name'] = data['name']
                if data['action'] == 'open':
                    return dict(items[0], pages=pages)
                return dict(ok=True)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = self.open_reader_page(browser, items, on_api)
                folder = page.locator('.reader-folder-shelf button').first
                expect(folder).to_be_visible()
                before = folder.bounding_box()
                folder.click()
                expect(folder).to_have_attribute('aria-pressed', 'true')
                self.assertEqual(before, folder.bounding_box())
                page.set_viewport_size(dict(width=320, height=740))
                page.evaluate("document.body.style.zoom='2'")
                search_box = page.locator('#readerLibrarySearch').bounding_box()
                folder_box = page.locator('#readerFolders').bounding_box()
                self.assertGreaterEqual(search_box['width'], 180)
                self.assertAlmostEqual(search_box['width'], folder_box['width'], delta=1)
                self.assertTrue(page.locator('#readerFolders').evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                page.evaluate("document.body.style.zoom='1'")
                page.set_viewport_size(dict(width=1280, height=720))
                page.locator('#readerAddToggle').click()
                page.locator('#readerEntryOpen').click()
                expect(page.locator('#readerAddToggle')).to_have_attribute('aria-expanded', 'false')
                page.locator('#readerEntryTitle').fill('  My first lesson  ')
                page.locator('#readerText').fill(text)
                page.locator('#readerEntryClose').click()
                expect(page.locator('#readerEntryDialog')).to_be_hidden()
                expect(page.locator('#readerAddToggle')).to_be_focused()
                page.locator('#readerAddToggle').click()
                page.locator('#readerEntryOpen').click()
                expect(page.locator('#readerEntryTitle')).to_have_value('  My first lesson  ')
                expect(page.locator('#readerText')).to_have_value(text)
                expect(page.locator('#readerLoadText')).to_have_accessible_name('저장 없이 열기')
                page.locator('#readerLoadText').click()
                title = page.locator('#readerTitle')
                field = page.locator('#readerTitleInput')
                expect(title).to_have_text('My first lesson')
                expect(page.locator('#readerEntryTitle')).to_have_value('')
                paper = page.locator('#readerPaper')
                before = paper.bounding_box()
                expect(page.locator('#readerAddToggle')).to_be_hidden()
                expect(page.locator('#readerLibraryOpen')).to_be_visible()
                page.once('dialog', lambda dialog: dialog.dismiss())
                page.locator('#readerLibraryOpen').click()
                expect(paper).to_have_text(text)
                self.assertEqual(paper.bounding_box(), before)
                page.locator('#readerEditTitle').click()
                field.fill('   ')
                field.press('Enter')
                expect(page.locator('#readerTitleError')).to_be_visible()
                field.fill('수업 / Day 1')
                field.press('Enter')
                expect(title).to_have_text('수업 / Day 1')
                self.assertFalse(writes)
                page.get_by_role('button', name='Library에 저장', exact=True).click()
                expect(page.locator('#readerStatus')).to_contain_text('저장되었습니다')
                self.assertEqual(writes[0]['title'], '수업 / Day 1')
                self.assertEqual(writes[0]['folder'], 'Winter')
                self.assertEqual(base64.b64decode(writes[0]['data']).decode(), text)
                page.locator('#readerProgress').evaluate("""el => {
                    el.value = 500; el.dispatchEvent(new Event('input')); el.dispatchEvent(new Event('change'));
                }""")
                progress = page.locator('#readerProgress').input_value()
                self.assertNotEqual(progress, '0')
                page.locator('#readerEditTitle').click()
                field.fill('Review')
                field.press('Enter')
                expect(title).to_have_text('Review')
                expect(page.locator('#readerProgress')).to_have_value(progress)
                page.locator('#readerLibraryOpen').click()
                expect(page.locator('.reader-library-name')).to_have_text('Review')
                expect(folder).to_have_attribute('aria-pressed', 'true')
                page.set_viewport_size(dict(width=390, height=844))
                page.locator('.reader-library-menu summary').click()
                page.get_by_role('button', name='제목 변경', exact=True).click()
                field.fill('서울의 겨울')
                field.press('Enter')
                expect(page.locator('.reader-library-name')).to_have_text('서울의 겨울')
                page.locator('#readerLibrarySearch').fill('겨울')
                page.locator('.reader-library-document').click()
                expect(title).to_have_text('서울의 겨울')
                expect(page.locator('#readerPaper')).to_have_text(text)
                self.assertEqual([d['id'] for d in writes[1:]], ['example', 'example'])
            finally:
                browser.close()

    def test_reader_entry_save_retries_in_selected_folder(self):
        import base64
        writes = []
        title, text = 'Lesson: Week / One?', 'Today I learned 영어.'

        def library(path, request):
            if path == '/api/reader/library' and request.method == 'GET':
                return dict(items=[], folders=['Notes'], limit=30, expiring=[])

        def save_document(route):
            data = route.request.post_data_json
            writes.append(data)
            if len(writes) == 1:
                return route.fulfill(status=503, json=dict(error='잠시 후 다시 시도해 주세요.'))
            return route.fulfill(json=dict(id='saved', name=data['title'], filename=data['name'],
                                           folder=data['folder'], pages=[dict(page=1, source='text', text=text)]))

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = self.open_reader_page(browser, [], library)
                page.route('**/api/student/reader/document', save_document)
                page.set_viewport_size(dict(width=320, height=740))
                page.locator('.reader-folder-shelf').get_by_text('Notes', exact=True).click()
                add, entry = page.locator('#readerAddToggle'), page.locator('#readerEntryOpen')
                dialog, error = page.locator('dialog#readerEntryDialog'), page.locator('#readerEntryError')
                name, body = dialog.locator('#readerEntryTitle'), dialog.locator('#readerText')
                save = dialog.get_by_role('button', name='저장 후 열기', exact=True)
                add.click()
                expect(entry).to_be_in_viewport(ratio=0.99)
                entry.click()
                expect(body).to_be_focused()
                expect(dialog.locator('#readerEntryFolder')).to_contain_text('Notes')
                expect(dialog).to_be_in_viewport(ratio=0.99)
                self.assertTrue(dialog.evaluate('d => d.scrollWidth <= d.clientWidth + 1'))
                # In the page, an enlarged form scrolls like any other content.
                page.evaluate('document.body.style.zoom = "200%"')
                save.scroll_into_view_if_needed()
                expect(save).to_be_in_viewport(ratio=0.99)
                self.assertTrue(dialog.evaluate('d => d.scrollWidth <= d.clientWidth + 1'))
                page.evaluate('document.body.style.zoom = ""')
                name.press_sequentially(title)
                body.fill('  ')
                save.click()
                expect(error).to_be_visible()
                self.assertFalse(writes)
                # Use only fixture text for the real keyboard paste.
                body.fill('영어.')
                body.select_text()
                body.press('Control+x')
                body.press_sequentially('Today I learned ')
                body.press('Control+v')
                expect(body).to_have_value(text)
                body.press('Escape')
                expect(dialog).to_be_hidden()
                expect(add).to_be_focused()
                add.click()
                entry.click()
                expect(name).to_have_value(title)
                expect(body).to_have_value(text)
                save.click()
                expect(error).to_contain_text('다시 시도')
                expect(dialog).to_be_visible()
                expect(name).to_have_value(title)
                expect(body).to_have_value(text)
                expect(save).to_be_enabled()
                self.assertEqual(len(writes), 1)
                save.click()
                expect(dialog).to_be_hidden()
                expect(page.locator('#readerTitle')).to_have_text(title)
                expect(page.locator('#readerPaper')).to_have_text(text)
                self.assertEqual(len(writes), 2)
                for data in writes:
                    self.assertEqual((data['folder'], data['title'], data['save']), ('Notes', title, True))
                    self.assertEqual(base64.b64decode(data['data']).decode(), text)
                    self.assertRegex(data['name'], r'^Lesson.*Week.*One.*\.txt$')
                    self.assertNotRegex(data['name'], r'[\\/:*?"<>|]')
                page.locator('#readerMobileExpand').click()
                expect(add).to_be_hidden()
                page.locator('#readerLibraryOpen').click()
                page.evaluate('window.studioStudentPreview = true')
                add.click()
                entry.click()
                expect(dialog).to_be_visible()
                expect(dialog.locator('#readerEntrySave')).to_be_hidden()
            finally:
                browser.close()

    def test_reader_folder_lifecycle_keeps_documents(self):
        """Use the actual Reader endpoints with an isolated student and in-memory library."""
        import sqlite3
        from flask import Flask, request
        from studio_reader_library import reader_library_init, reader_library_store
        from studio_reader_routes import register_reader_library_routes

        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        owner = 'student-example'
        with db:
            db.execute('CREATE TABLE students(id TEXT PRIMARY KEY)')
            db.execute('INSERT INTO students VALUES(?)', (owner,))
            reader_library_init(db)
            for name, text in [('Lesson.txt', 'A quiet morning.'), ('Story.txt', 'On the road.')]:
                reader_library_store(db, owner, name, text.encode(), [dict(page=1, source='text', text=text)], time.time())
        app = Flask(__name__)
        app.testing = True
        register_reader_library_routes(app, db=lambda: db, reader_library_owner=lambda: owner,
                                       auth=lambda: False, review_request=lambda: False,
                                       body=lambda: request.get_json(), error=lambda msg, code: (dict(error=msg), code))
        client = app.test_client()

        def reader_api(path, req):
            if path.startswith('/api/reader/library'):
                response = client.open(path, method=req.method, json=req.post_data_json if req.method == 'POST' else None)
                self.assertEqual(response.status_code, 200, response.json)
                return response.json

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = self.open_reader_page(browser, [], reader_api)
                folders = page.locator('#readerFolders')
                dialog = page.locator('#readerFolderDialog')
                name = dialog.locator('#readerFolderName')
                rows = page.locator('.reader-library-row')
                lesson = rows.filter(has_text='Lesson.txt')
                expect(rows).to_have_count(2)
                page.locator('#readerAddToggle').click()
                page.locator('#readerFolderNew').click()
                expect(name).to_be_focused()
                name.fill('수업')
                dialog.get_by_role('button', name='만들기').click()
                expect(folders.locator('[aria-pressed=true] .reader-folder-label')).to_have_text('수업')
                expect(rows).to_have_count(0)
                page.get_by_role('button', name='뒤로 가기').click()
                expect(rows).to_have_count(2)
                expect(folders.locator('.reader-folder-menu > summary')).to_have_count(1)
                page.reload()
                expect(folders.get_by_text('수업', exact=True)).to_be_visible()
                expect(rows).to_have_count(2)
                page.set_viewport_size(dict(width=320, height=740))
                lesson.locator('.reader-library-menu > summary').click()
                lesson.get_by_role('button', name='폴더로 이동').click()
                dialog.locator('#readerDestination').select_option(label='수업')
                dialog.locator('#readerFolderTags').fill('reading')
                dialog.get_by_role('button', name='이동', exact=True).click()
                expect(page.locator('#studioToast.show')).to_contain_text('“수업” 폴더로 옮겼어요.')
                expect(rows).to_have_count(1)
                expect(lesson).to_have_count(0)
                folders.get_by_text('수업', exact=True).click()
                expect(rows).to_have_count(1)
                expect(lesson.locator('.reader-library-tags')).to_have_text('#reading')
                expect(folders.locator('.reader-folder-count')).to_have_text('1')
                expect(folders.locator('.reader-folder-sheet .reader-library-excerpt')).to_have_text('A quiet morning.')
                folders.locator('.reader-folder-menu > summary').click()
                folders.get_by_role('button', name='이름 변경').click()
                name.fill('복습')
                dialog.get_by_role('button', name='저장').click()
                expect(folders.locator('[aria-pressed=true] .reader-folder-label')).to_have_text('복습')
                expect(lesson).to_have_count(1)
                # Outside the folder its menu works too, and renaming does not open it.
                folders.locator('.reader-folder').click()
                expect(folders.locator('.reader-folder')).to_be_focused()
                expect(folders.locator('[aria-pressed=true]')).to_have_count(0)
                menu = folders.locator('.reader-folder-menu > summary')
                expect(menu).to_have_accessible_name('복습 폴더 관리')
                self.assertGreaterEqual(min(menu.bounding_box()['width'], menu.bounding_box()['height']), 44)
                menu.click()
                folders.get_by_role('button', name='이름 변경').click()
                name.fill('정리')
                dialog.get_by_role('button', name='저장').click()
                expect(folders.locator('.reader-folder-label')).to_have_text('정리')
                expect(folders.locator('[aria-pressed=true]')).to_have_count(0)
                remove = folders.get_by_role('button', name='폴더 삭제')
                menu.click()
                page.once('dialog', lambda confirm: confirm.dismiss())
                remove.click()
                expect(folders.locator('.reader-folder-label')).to_have_text('정리')
                menu.click()
                page.once('dialog', lambda confirm: confirm.accept())
                remove.click()
                expect(rows).to_have_count(2)
                expect(folders.get_by_text('정리', exact=True)).to_have_count(0)
                expect(lesson.locator('.reader-library-tags')).to_have_text('#reading')
                lesson.locator('.reader-library-document').click()
                expect(page.locator('#readerPaper')).to_have_text('A quiet morning.')
            finally:
                browser.close()

    def test_reader_text_document_body_is_edited_in_place(self):
        """Real Reader endpoints: only text documents offer it, and a failed or cancelled edit is not lost silently."""
        import sqlite3
        from flask import Flask, request
        from studio_reader_library import reader_library_init, reader_library_store
        from studio_reader_routes import register_reader_library_routes

        db = sqlite3.connect(':memory:')
        self.addCleanup(db.close)
        db.row_factory = sqlite3.Row
        owner, old, new = 'student-example', 'A quiet morning.\nWe walked home.', 'A bright morning.\nWe walked home.'
        with db:
            db.execute('CREATE TABLE students(id TEXT PRIMARY KEY)')
            db.execute('INSERT INTO students VALUES(?)', (owner,))
            reader_library_init(db)
            for name, text in [('1.txt', old), ('Story.docx', 'On the road.')]:
                reader_library_store(db, owner, name, text.encode(), [dict(page=1, source='text', text=text)], time.time())
        app = Flask(__name__)
        app.testing = True
        register_reader_library_routes(app, db=lambda: db, reader_library_owner=lambda: owner,
                                       auth=lambda: False, review_request=lambda: False,
                                       body=lambda: request.get_json(), error=lambda msg, code: (dict(error=msg), code))
        client = app.test_client()
        failing = []

        def reader_api(path, req):
            if path.startswith('/api/reader/library'):
                data = req.post_data_json if req.method == 'POST' else None
                if failing and data and data['action'] == 'edit_text':
                    return 503, dict(error=failing.pop())
                response = client.open(path, method=req.method, json=data)
                return response.status_code, response.json

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = self.open_reader_page(browser, [], reader_api)
                asked = []
                answers = []

                def answer(dialog):
                    asked.append(dialog.message)
                    dialog.accept() if answers.pop(0) else dialog.dismiss()
                page.on('dialog', answer)
                rows = page.locator('.reader-library-row')
                typed, word = rows.filter(has_text='1.txt'), rows.filter(has_text='Story.docx')
                form, body = page.locator('#readerBodyDialog'), page.locator('#readerBodyText')
                save, cancel = page.locator('#readerBodySave'), page.locator('#readerBodyCancel')
                more = typed.locator('.reader-library-menu > summary')

                def edit():
                    more.click()
                    typed.get_by_role('button', name='본문 수정', exact=True).click()
                    expect(form).to_be_visible()

                word.locator('.reader-library-menu > summary').click()
                expect(word.get_by_role('button', name='제목 변경')).to_be_visible()
                expect(word.get_by_role('button', name='본문 수정')).to_have_count(0)
                page.keyboard.press('Escape')
                edit()
                expect(body).to_be_focused()
                expect(body).to_have_value(old)
                expect(page.locator('#readerBodyName')).to_have_text('1.txt')
                for width, height, zoom in ((1440, 900, 1), (320, 740, 1), (844, 390, 1), (1440, 1100, 2)):
                    with self.subTest(width=width, zoom=zoom):
                        page.set_viewport_size(dict(width=width, height=height))
                        page.evaluate('zoom => document.body.style.zoom = zoom', zoom)
                        self.assertTrue(form.evaluate('d => d.scrollWidth <= d.clientWidth + 1'))
                        for control in (save, cancel):
                            control.scroll_into_view_if_needed()
                            expect(control).to_be_in_viewport(ratio=.99)
                            self.assertGreaterEqual(control.bounding_box()['height'], 43.5)
                        self.assertAlmostEqual(save.bounding_box()['y'], cancel.bounding_box()['y'], delta=1)
                page.evaluate("document.body.style.zoom = ''")
                page.set_viewport_size(dict(width=1280, height=800))
                # An unchanged form closes at once; a changed one asks first.
                body.press('Escape')
                expect(form).to_be_hidden()
                expect(more).to_be_focused()
                self.assertEqual(asked, [])
                edit()
                body.fill(new)
                answers.append(False)
                body.press('Escape')
                expect(form).to_be_visible()
                answers.append(False)
                typed.locator('.reader-library-document').click()
                # Searching repaints the list without touching the edit.
                page.locator('#readerLibrarySearch').fill('Story')
                expect(typed).to_have_count(0)
                expect(body).to_have_value(new)
                page.locator('#readerLibrarySearch').fill('')
                failing.append('잠시 후 다시 시도해 주세요.')
                save.click()
                expect(page.locator('#readerBodyError')).to_contain_text('다시 시도')
                expect(body).to_have_value(new)
                save.click()
                expect(form).to_be_hidden()
                expect(page.locator('#studioToast.show')).to_contain_text('본문을 저장했어요.')
                expect(typed.locator('.reader-library-excerpt')).to_contain_text('A bright morning.')
                expect(more).to_be_focused()
                self.assertEqual(len(asked), 2)
                expect(rows).to_have_count(2)
                typed.locator('.reader-library-document').click()
                expect(page.locator('#readerPaper')).to_contain_text('A bright morning.')
                # A highlight in a rewritten sentence is removed only after a yes.
                ident = db.execute("SELECT id FROM reader_library WHERE filename='1.txt'").fetchone()['id']
                client.post('/api/reader/library', json=dict(action='annotate', id=ident, page=1, start=2, end=8))
                page.locator('#readerLibraryOpen').click()
                expect(more).to_be_visible()
                edit()
                body.fill('We walked home.')
                answers.extend([False, True])
                save.click()
                expect(save).to_be_enabled()
                self.assertIn('1개', asked[-1])
                self.assertEqual(client.post('/api/reader/library', json=dict(action='download', id=ident)).json['pages'][0]['text'], new)
                save.click()
                expect(form).to_be_hidden()
                result = client.post('/api/reader/library', json=dict(action='download', id=ident)).json
                self.assertEqual((result['pages'][0]['text'], result['annotations']), ('We walked home.', []))
            finally:
                browser.close()

    def library_fixture(self, count=24):
        """A stateful synthetic library that records every move."""
        now = time.time()
        items = [dict(id=f'd{n}', name=f'Document {n:02}.txt', filename=f'Document {n:02}.txt', size=20,
                      accessed=now - n, created=now - 9e6, position_page=0, position_offset=0, progress=None,
                      folder='', tags=['reading'] if n == 0 else []) for n in range(count)]
        moves = []

        def api(path, req):
            if path.endswith('/thumbnail'):
                return dict(text='A quiet morning.')
            if path != '/api/reader/library':
                return None
            if req.method == 'POST':
                x = req.post_data_json
                self.assertEqual(x['action'], 'move_documents')
                for item in x['items']:
                    row = next(r for r in items if r['id'] == item['id'])
                    self.assertEqual(row['folder'], item['previous_folder'])
                    row['folder'] = item['folder']
                moves.append([(i['id'], i['folder']) for i in x['items']])
                return dict(ok=True)
            return dict(items=items, folders=['BLP', 'Novel'], limit=30, expiring=[])
        return items, moves, api

    def drag_document(self, page, source, target, drop=True):
        source.hover()
        page.mouse.down()
        box = source.bounding_box()
        page.mouse.move(box['x'] + 70, box['y'] + 30, steps=3)
        page.wait_for_timeout(80)
        target.hover()
        target.hover()
        expect(target).to_have_class(re.compile('reader-folder-target'))
        if drop:
            page.mouse.up()

    def test_reader_documents_drag_into_and_out_of_folders(self):
        """Real mouse drags move one document, keep its tags and can be undone."""
        items, moves, api = self.library_fixture()
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = self.open_reader_page(browser, [], api, viewport=dict(width=1100, height=760))
                folder = page.locator('.reader-folder', has_text='BLP')
                row = page.locator('[data-library-id=d0]')
                rows, count = page.locator('.reader-library-row'), folder.locator('.reader-folder-count')
                toast = page.locator('#studioToast')
                for part in ('.reader-library-thumbnail', '.reader-library-name'):
                    self.drag_document(page, row.locator(part), folder)
                    expect(row).to_have_count(0)
                    expect(count).to_have_text('1')
                    expect(page.locator('#readerLibrary')).to_be_visible()
                    expect(page.locator('.reader-folder-target,.reader-folders-pinned')).to_have_count(0)
                    expect(toast).to_have_css('color', 'rgb(255, 255, 255)')
                    toast.get_by_role('button', name='되돌리기').click()
                    expect(row.locator('.reader-library-tags')).to_have_text('#reading')
                    expect(count).to_have_text('0')
                self.assertEqual(moves, [[('d0', 'BLP')], [('d0', '')]] * 2)

                # The folders follow a long list, below the site header, without moving its rows.
                last = page.locator('[data-library-id=d23]')
                last.scroll_into_view_if_needed()
                before = last.bounding_box()['y']
                self.drag_document(page, last.locator('.reader-library-name'), folder, drop=False)
                self.assertAlmostEqual(last.bounding_box()['y'], before, delta=1)
                header = page.locator('header').first.bounding_box()
                self.assertGreaterEqual(folder.bounding_box()['y'], header['y'] + header['height'] - 1)
                page.mouse.up()
                expect(last).to_have_count(0)

                folder.click()
                expect(rows).to_have_count(1)
                self.drag_document(page, last.locator('.reader-library-name'), page.locator('.reader-folder-back'))
                expect(rows).to_have_count(0)
                self.assertEqual(moves[-2:], [[('d23', 'BLP')], [('d23', '')]])
            finally:
                browser.close()

    def test_reader_file_limit_for_picker_and_mixed_drop(self):
        with sync_playwright() as p, p.chromium.launch(headless=True) as browser:
            for pro, mb, width in ((False, 3, 1100), (True, 6, 320)):
                uploads = []

                def api(path, req):
                    if path == '/api/student/reader/usage':
                        return dict(pro=pro, introductory_unlimited=True)
                    if path == '/api/reader/library' and req.method == 'GET':
                        return dict(items=[], limit=100 if pro else 50, expiring=[], pro=pro)
                    if path == '/api/student/reader/document':
                        x = req.post_data_json
                        uploads.append((x['name'], len(x['data'])))
                        return dict(id=x['name'], pages=[dict(page=1, text='A short passage.', source='text')])

                page = self.open_reader_page(browser, [], api, viewport=dict(width=width, height=760))
                expect(page.locator('#readerLibraryUsage')).to_contain_text('0/')
                page.locator('#readerAddToggle').click()
                button = page.locator('#readerUploadOpen')
                expect(button).to_have_accessible_name('파일 열기')
                expect(button).to_have_text('파일 열기')
                expect(button).to_be_in_viewport(ratio=0.99)
                limit = mb * 1024 * 1024
                with page.expect_file_chooser() as chooser:
                    button.click()
                chooser.value.set_files(dict(name='Large.pdf', mimeType='application/pdf', buffer=bytes(limit + 1)))
                status = page.locator('#readerLibraryStatus')
                expect(status).to_contain_text(f'{mb}MB')
                expect(status).to_be_visible()
                self.assertEqual(uploads, [])

                page.evaluate("""limit => {
                    const data = new DataTransfer();
                    data.items.add(new File([new Uint8Array(limit + 1)], 'Over.pdf'));
                    data.items.add(new File([new Uint8Array(limit)], 'Fits.pdf'));
                    document.querySelector('#teacherReaderPage').dispatchEvent(
                        new DragEvent('drop', {bubbles:true, cancelable:true, dataTransfer:data}));
                }""", limit)
                toast = page.locator('#studioToast.show')
                expect(toast).to_contain_text('Over.pdf')
                expect(toast).to_contain_text(f'{mb}MB')
                toast.get_by_role('button', name='닫기').click()
                expect(page.locator('#readerLibrary')).to_be_visible()
                page.locator('#readerUpload').set_input_files(dict(name='Open.pdf', mimeType='application/pdf', buffer=bytes(limit)))
                expect(page.locator('#readerTitle')).to_have_text('Open.pdf')
                self.assertEqual(uploads, [('Fits.pdf', limit * 4 // 3), ('Open.pdf', limit * 4 // 3)])
                page.close()

    def test_reader_search_shortcuts_options_and_cleanup(self):
        item = dict(id='example', name='Accounts', filename='Accounts.txt', size=128, accessed=int(time.time()))

        def api(path, request):
            if path == '/api/reader/library' and request.method == 'POST' and request.post_data_json['action'] == 'open':
                return dict(item, pages=[dict(page=i, text='Business business businesses.', source='text') for i in (1, 2)])

        with sync_playwright() as p, p.chromium.launch(headless=True) as browser:
            page = self.open_reader_page(browser, [item], api, viewport=dict(width=1200, height=810))
            page.locator('.reader-library-document').click()
            toggle = page.locator('#readerFind')
            toggle.click()
            bar = page.locator('#readerFindBar')
            box = bar.get_by_role('searchbox')
            expect(box).to_be_focused()
            box.fill('business')
            count = bar.locator('output')
            expect(count).to_have_text('1 / 6')
            expect(page.locator('#readerPaper .reader-hit-current')).to_have_count(1)
            box.press('Shift+Enter')
            expect(count).to_have_text('6 / 6')
            box.press('Enter')
            expect(count).to_have_text('1 / 6')
            bar.get_by_role('button', name='단어 단위로 검색').click()
            expect(count).to_have_text('1 / 4')
            bar.get_by_role('button', name='대소문자 구분').click()
            expect(count).to_have_text('1 / 2')
            bar.get_by_text('목록', exact=True).click()
            expect(bar.locator('.reader-find-results button')).to_have_count(2)
            box.fill('absent')
            expect(count).to_have_text('결과 없음')
            expect(bar.get_by_text('여기부터 읽기')).to_be_disabled()
            box.press('Escape')
            expect(bar).to_be_hidden()
            expect(toggle).to_be_focused()
            page.keyboard.press('Control+f')
            expect(box).to_be_focused()
            expect(box).to_have_value('')
            page.evaluate("document.documentElement.style.fontSize='125%'")
            for width, height in ((390, 820), (844, 390), (320, 680)):
                page.set_viewport_size(dict(width=width, height=height))
                expect(bar).to_be_visible()
                self.assertTrue(bar.evaluate('el => el.scrollWidth <= el.clientWidth + 1'))
            page.close()

    def test_long_reader_uploads_show_one_section_and_search_the_entire_file(self):
        text = 'A walk home. ' * 9000 + 'Finaltoken'

        def api(path, req):
            if path == '/api/student/reader/usage':
                return dict(pro=True)
            if path == '/api/reader/library' and req.method == 'GET':
                return dict(items=[], limit=100, pro=True)
            if path == '/api/student/reader/document':
                return dict(id=req.post_data_json['name'], pages=[dict(page=1, source='text', text=text)])

        with sync_playwright() as p, p.chromium.launch(headless=True) as browser:
            page = self.open_reader_page(browser, [], api, viewport=dict(width=390, height=844))
            for name in ('Book.docx', 'Book.txt'):
                page.locator('#readerUpload').set_input_files(
                    dict(name=name, mimeType='application/octet-stream', buffer=text.encode()))
                expect(page.locator('#readerTitle')).to_have_text(name)
                paper = page.locator('#readerPaper')
                expect(paper).to_be_visible()
                expect(paper).to_contain_text('A walk home.')
                expect(paper).not_to_contain_text('Finaltoken')
                page.locator('.reader-search-tools input').evaluate("""el => {
                    el.value='Finaltoken';
                    el.dispatchEvent(new KeyboardEvent('keydown', {key:'Enter'}));
                }""")
                expect(paper.locator('.reader-selected')).to_have_text('Finaltoken')
                expect(page.locator('#readerProgressText')).to_have_text('100%')
                page.locator('#readerLibraryOpen').click()

    def test_reader_file_activity_until_upload_finishes(self):
        from contextlib import nullcontext

        endpoint = '**/api/student/reader/document'
        first = 'An introduction to English reading and writing 2027.pdf'
        second = 'Handbook.pdf'
        with sync_playwright() as p, p.chromium.launch(headless=True) as browser:
            for width in (320, 1100):
                items, _, library = self.library_fixture(2)
                page = self.open_reader_page(browser, items, library, viewport=dict(width=width, height=740))
                expect(page.locator('.reader-library-row')).to_have_count(2)
                held = []
                page.route(endpoint, lambda route: held.append(route))
                button, activity = page.locator('#readerUploadOpen'), page.locator('#readerFileActivity')

                def choose(*names):
                    page.locator('#readerAddToggle').click()
                    with page.expect_file_chooser() as picker:
                        button.click()
                    with page.expect_request(endpoint):
                        picker.value.set_files([dict(name=n, mimeType='application/pdf', buffer=b'%PDF-') for n in names])

                def pending(name, message):
                    expect(activity).to_have_attribute('role', 'status')
                    expect(activity).to_have_css('color', 'rgb(255, 255, 255)')
                    expect(activity).to_contain_text(message)
                    expect(activity).to_contain_text(name)
                    expect(activity).to_be_in_viewport(ratio=0.99)
                    expect(button).to_be_disabled()
                    self.assertEqual([r.request.post_data_json['name'] for r in held], [name])
                    return held.pop()

                choose(first, second)
                for index, name in enumerate((first, second), 1):
                    upload = pending(name, f'문서를 저장하는 중… {index}/2')
                    self.assertTrue(upload.request.post_data_json['save_only'])
                    items.append(dict(items[0], id=name, name=name, filename=name))
                    with page.expect_request(endpoint) if index == 1 else nullcontext():
                        upload.fulfill(json=dict(id=name, folder=''))
                expect(page.locator('.reader-library-row')).to_have_count(4)
                expect(activity).to_be_hidden()
                expect(button).to_be_enabled()

                # A failed open must release the picker, including for the very same file.
                choose('Lesson.pdf')
                pending('Lesson.pdf', '문서를 여는 중…').fulfill(status=400, json=dict(error='파일을 확인해 주세요.'))
                expect(page.locator('#readerLibraryStatus')).to_contain_text('파일을 확인해 주세요.')
                expect(activity).to_be_hidden()
                expect(button).to_be_enabled()
                choose('Lesson.pdf')
                layout = '**/api/reader/library/lesson/layout*'
                page.route(layout, lambda route: held.append(route))
                with page.expect_request(layout):
                    pending('Lesson.pdf', '문서를 여는 중…').fulfill(
                        json=dict(id='lesson', pages=[dict(page=1, source='embedded', text='A quiet morning.')]))
                expect(page.locator('#readerTitle')).to_have_text('Lesson.pdf')
                expect(activity).to_contain_text('원본 페이지를 준비하는 중')
                page.emulate_media(reduced_motion='reduce')
                self.assertEqual(activity.evaluate("el=>getComputedStyle(el,'::before').animationName"), 'none')
                image = page.evaluate("()=>document.createElement('canvas').toDataURL('image/jpeg').split(',')[1]")
                held.pop().fulfill(json=dict(width=300, height=150, image=image, words=[]))
                expect(page.locator('#readerPdfPane img')).to_be_visible()
                expect(activity).to_be_hidden()
                self.assertEqual(held, [])
                page.close()

    def test_reader_dropped_files_are_saved_together_without_opening(self):
        items, moves, library = self.library_fixture(2)
        uploads, opened = [], []

        def api(path, req):
            if path == '/api/student/reader/document':
                x = req.post_data_json
                uploads.append((x['name'], x['folder'], x['save']))
                if x['name'] == 'Long.txt':
                    return 400, dict(error='글자 수가 10만 자를 넘는 문서예요.')
                if x['name'] == 'Over.txt':
                    return 429, dict(error='오늘의 문서 읽기 한도에 도달했습니다.')
                items.append(dict(items[0], id='n%d' % len(uploads), name=x['name'], filename=x['name'], folder=x['folder'], tags=[]))
                return dict(id=items[-1]['id'], pages=[dict(page=1, text='New', source='text')])
            if path == '/api/reader/library' and req.method == 'POST' and req.post_data_json['action'] != 'move_documents':
                opened.append(req.post_data_json['action'])
                return dict(items[0], pages=[dict(page=1, text='A quiet morning.', source='text')], annotations=[], bookmarks=[])
            return library(path, req)

        drop = """names => {
            const data = new DataTransfer();
            for (const name of names) data.items.add(new File(['Text of ' + name], name));
            document.querySelector('#teacherReaderPage').dispatchEvent(
                new DragEvent('drop', {bubbles: true, cancelable: true, dataTransfer: data}));
        }"""
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                for width in (1100, 390):
                    page = self.open_reader_page(browser, [], api, viewport=dict(width=width, height=760))
                    toast, rows = page.locator('#studioToast.show'), page.locator('.reader-library-row')
                    before = len(items)
                    expect(rows).to_have_count(before)
                    page.evaluate(drop, ['One.txt', 'Two.pdf', 'Three.docx'])
                    expect(toast).to_have_text('문서 3개를 문서함에 저장했어요.')
                    expect(rows).to_have_count(before + 3)
                    expect(page.locator('#readerLibrary')).to_be_visible()
                    self.assertEqual(uploads, [(n, '', True) for n in ('One.txt', 'Two.pdf', 'Three.docx')])
                    uploads.clear()

                    # One bad file does not stop the rest. A usage limit does.
                    page.evaluate(drop, ['Photo.png', 'Long.txt', 'Four.txt', 'Over.txt', 'Five.txt'])
                    expect(toast).to_contain_text('문서 1개를 문서함에 저장했어요. 저장하지 못한 문서: Photo.png, Long.txt, Over.txt 외 1개')
                    expect(toast).to_contain_text('오늘의 문서 읽기 한도에 도달했습니다.')
                    self.assertEqual([u[0] for u in uploads], ['Long.txt', 'Four.txt', 'Over.txt'])
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 1)
                    toast.get_by_role('button', name='닫기').click()
                    uploads.clear()

                    # A drop while reading keeps the open document.
                    self.assertEqual(opened, [])
                    page.locator('[data-library-id=d0] .reader-library-document').click()
                    expect(page.locator('#readerPaper')).to_have_text('A quiet morning.')
                    page.evaluate(drop, ['Six.txt'])
                    expect(toast).to_have_text('문서를 문서함에 저장했어요.')
                    expect(page.locator('#readerPaper')).to_have_text('A quiet morning.')
                    expect(page.locator('#readerTitle')).to_have_text('Document 00.txt')
                    expect(page.locator('#readerLibrary')).to_be_hidden()
                    self.assertEqual(opened.count('open'), 1)
                    uploads.clear(); opened.clear()
                    page.close()
            finally:
                browser.close()

    def test_back_while_reading_shows_the_document_list(self):
        items, moves, library = self.library_fixture(3)
        positions = []

        def api(path, req):
            if path == '/api/reader/library' and req.method == 'POST':
                x = req.post_data_json
                if x['action'] == 'position':
                    positions.append(x['id'])
                    return dict(ok=True)
                return dict(items[0], pages=[dict(page=1, text='A quiet morning.', source='text')], annotations=[], bookmarks=[])
            return library(path, req)

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                for width in (1100, 390):
                    page = self.open_reader_page(browser, [], api, viewport=dict(width=width, height=760))
                    shelf, paper = page.locator('#readerLibrary'), page.locator('#readerPaper')
                    page.evaluate("view('myLessons');view('teacherReaderPage')")
                    document = page.locator('[data-library-id=d0] .reader-library-document')

                    def read():
                        document.click()
                        expect(paper).to_have_text('A quiet morning.')
                        expect(shelf).to_be_hidden()

                    # Back shows the list and only then leaves Reader. It works every time.
                    for _ in range(2):
                        read()
                        page.go_back()
                        expect(shelf).to_be_visible()
                        expect(page.locator('.reader-library-row')).to_have_count(3)
                        expect(page).to_have_url(re.compile('page=reader'))
                    # The in-page list button leaves no extra step behind.
                    read()
                    page.locator('#readerLibraryOpen').click()
                    expect(shelf).to_be_visible()
                    page.wait_for_function('!history.state?.readerDocument')
                    # An unsaved draft that the reader wants to keep also keeps the document.
                    read()
                    page.evaluate("document.querySelector('#readerText').value='Draft'")
                    page.once('dialog', lambda d: d.dismiss())
                    page.go_back()
                    page.wait_for_function('history.state?.readerDocument')
                    expect(paper).to_have_text('A quiet morning.')
                    page.evaluate("document.querySelector('#readerText').value=''")
                    # Visiting another page and coming back continues the document.
                    page.evaluate("view('myLessons')")
                    page.go_back()
                    expect(paper).to_have_text('A quiet morning.')
                    expect(shelf).to_be_hidden()
                    page.go_back()
                    expect(shelf).to_be_visible()
                    page.go_back()
                    page.wait_for_function("currentStudioView==='myLessons'")
                    page.close()
            finally:
                browser.close()

    def test_dragging_a_document_without_folders_does_not_open_it(self):
        items, moves, library = self.library_fixture(2)
        opened = []

        def api(path, req):
            if path == '/api/reader/library' and req.method == 'POST':
                opened.append(req.post_data_json['action'])
                return dict(items[0], pages=[dict(page=1, text='A quiet morning.', source='text')], annotations=[], bookmarks=[])
            result = library(path, req)
            return dict(result, folders=[]) if path == '/api/reader/library' else result

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = self.open_reader_page(browser, [], api, viewport=dict(width=1100, height=760))
                document = page.locator('[data-library-id=d0] .reader-library-document')
                box = document.bounding_box()
                page.mouse.move(box['x'] + 30, box['y'] + 20)
                page.mouse.down()
                page.mouse.move(box['x'] + 120, box['y'] + 25, steps=6)
                page.mouse.up()
                page.wait_for_timeout(200)
                self.assertEqual(opened, [])
                expect(page.locator('#readerLibrary')).to_be_visible()
                document.press('Enter')
                expect(page.locator('#readerPaper')).to_have_text('A quiet morning.')
            finally:
                browser.close()

    def test_reader_selects_several_documents_with_mouse_and_touch(self):
        items, moves, api = self.library_fixture(6)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = self.open_reader_page(browser, [], api, viewport=dict(width=1100, height=760))
                name = lambda n: page.locator(f'[data-library-id=d{n}] .reader-library-document')
                folder = page.locator('.reader-folder', has_text='BLP')
                bar, picked = page.locator('#readerSelectionBar'), page.locator('.reader-library-picked')
                name(0).click(modifiers=['Control'])
                name(2).click(modifiers=['Shift'])
                expect(bar).to_contain_text('3개 선택')
                name(1).click()
                expect(picked).to_have_count(2)
                name(1).press('Escape')
                expect(bar).to_be_hidden()
                expect(name(1)).not_to_have_attribute('aria-pressed', re.compile('.'))
                name(0).click(modifiers=['ControlOrMeta'])
                name(2).click(modifiers=['ControlOrMeta'])
                self.drag_document(page, name(2), folder)
                expect(folder.locator('.reader-folder-count')).to_have_text('2')
                expect(bar).to_be_hidden()
                page.locator('#studioToast').get_by_role('button', name='되돌리기').click()
                expect(page.locator('.reader-library-row')).to_have_count(6)
                self.assertEqual(moves, [[('d0', 'BLP'), ('d2', 'BLP')], [('d0', ''), ('d2', '')]])
                page.close()

                moves.clear()
                page = self.open_reader_page(browser, [], api, viewport=dict(width=390, height=740), has_touch=True, is_mobile=True)
                touch = page.context.new_cdp_session(page)

                def hold(el, scroll=0):
                    el.scroll_into_view_if_needed()
                    box = el.bounding_box()
                    point = dict(x=box['x'] + 90, y=box['y'] + 25)
                    touch.send('Input.dispatchTouchEvent', dict(type='touchStart', touchPoints=[point]))
                    if scroll:
                        point['y'] -= scroll
                        touch.send('Input.dispatchTouchEvent', dict(type='touchMove', touchPoints=[point]))
                    page.wait_for_timeout(700)
                    touch.send('Input.dispatchTouchEvent', dict(type='touchEnd', touchPoints=[]))

                bar, picked = page.locator('#readerSelectionBar'), page.locator('.reader-library-picked')
                hold(name(1), scroll=40)
                expect(picked).to_have_count(0)
                hold(name(0))
                expect(picked).to_have_count(1)
                name(3).tap()
                expect(bar).to_contain_text('2개 선택')
                expect(bar).to_be_in_viewport(ratio=0.99)
                bar.get_by_role('button', name='이동').tap()
                dialog = page.locator('#readerFolderDialog')
                expect(dialog.locator('h2')).to_have_text('문서 2개 이동')
                expect(dialog.locator('#readerFolderTags')).to_be_hidden()
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'), 1)
                dialog.locator('#readerDestination').select_option(label='Novel')
                dialog.get_by_role('button', name='이동', exact=True).tap()
                expect(page.locator('.reader-library-row')).to_have_count(4)
                expect(bar).to_be_hidden()
                self.assertEqual(moves, [[('d0', 'Novel'), ('d3', 'Novel')]])
            finally:
                browser.close()

    def test_reader_library_progress_dates_continue_and_filed_search(self):
        items, _, api = self.library_fixture(5)
        now = time.time()
        items[0].update(accessed=now)
        items[1].update(folder='BLP', accessed=now - 86400, position_page=3, progress=0.424)
        items[2].update(accessed=1735000000, position_offset=1, progress=0.001)
        items[3].update(accessed=now, created=now)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = self.open_reader_page(browser, [], api, viewport=dict(width=390, height=740))
                rows, resume = page.locator('.reader-library-row'), page.locator('#readerContinue')
                meta = lambda n: page.locator(f'[data-library-id=d{n}] .reader-library-meta')
                expect(rows).to_have_count(4)
                expect(meta(0)).to_contain_text('오늘 읽음')
                expect(meta(2)).to_have_text('2024년 12월 24일 읽음 · 1%')
                expect(meta(3)).to_have_text('오늘 추가')
                expect(resume).to_contain_text('Document 01.txt')
                expect(resume).to_contain_text('42%')
                self.assertGreaterEqual(resume.bounding_box()['height'], 44)
                self.assertLessEqual(resume.bounding_box()['height'], 50)
                search = page.locator('#readerLibrarySearch')
                search.fill('Document 01')
                expect(meta(1)).to_have_text('어제 읽음 · 42%BLP')
                expect(resume).to_be_hidden()
                search.fill('')
                expect(rows).to_have_count(4)
                page.locator('.reader-folder', has_text='BLP').click()
                expect(rows).to_have_count(1)
                expect(resume).to_be_hidden()
                expect(meta(1)).to_have_text('어제 읽음 · 42%')
            finally:
                browser.close()

    def test_teacher_lesson_note_picker_date_and_student_views(self):
        shell=(ROOT/'static/index.html').read_text()
        styles=''.join((ROOT/path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',shell))
        source=(ROOT/'frontend/js/teacher-workspace.js').read_text()
        workspace=(ROOT/'frontend/js/workspace-and-students.js').read_text()
        loaders=workspace[workspace.index('async function loadTeacherBookings('):workspace.index('async function workspace(')]
        eligible=source[source.index('function isTeacherPickerStudent('):source.index('function setNoteLibrarySelection(')]
        picker=eligible+source[source.index('function teacherLessonPickerRows('):
                               source.index('function syncTeacherWorkspaceNav(')]
        harness="""
        const local=false,admin=true,student=null;
        function qaIdentity(){return 'teacher'}
        function today(){return '2026-12-19'}
        """ + UI_CONTROLS + """
        function matchesSearch(q,...values){return values.join(' ').toLowerCase().includes(q.toLowerCase())}
        function teacherStudentName(s){return s.name}
        const classroomAlias=s=>s.nickname,byClassroomAlias=(a,b)=>a.nickname.localeCompare(b.nickname);
        function isDirectoryAccount(){return true}
        function enrollmentStatus(){return 'active'}
        function compareStudentNames(a,b){return a.name.localeCompare(b.name)}
        const data={students:[{id:'a',name:'Registered A',nickname:'Student A'},{id:'b',name:'Registered B',nickname:'Student B'},{id:'trialguest_1',name:'Guest'}],items:[
         {kind:'note',owner:'a',booking:'first',lesson_date:'2026-12-19',lesson_start:'10:00'},
         {kind:'note',owner:'b',booking:'historic',historical:true,lesson_date:'2026-12-18',lesson_start:'09:00'}]};
        const records=[
         {id:'second',student_id:'a',date:'2026-12-19',start:'12:00',end:'12:50',status:'paid'},
         {id:'first',student_id:'a',date:'2026-12-19',start:'10:00',end:'10:50',status:'paid'},
         {id:'cancelled',student_id:'b',date:'2026-12-19',start:'11:00',end:'11:50',status:'cancelled'},
         {id:'tomorrow',student_id:'b',date:'2026-12-20',start:'14:00',end:'14:50',status:'paid'}];
        async function workspace(){return data}
        async function api(){return {records}}
        const $=s=>document.querySelector(s);
        let allNotesOwner='',currentStudioView='teacherNotesPage',allNoteRows=[],selectedNoteKey='';
        window.opened=[];
        async function openCalendarNote(r){window.opened.push(['edit',r.id])}
        async function openAllStudentNotes(owner){$('#teacherNotesBody').replaceChildren();allNotesOwner=owner;currentStudioView='adminAllNotesPage';allNoteRows=data.items.filter(n=>n.owner===owner);window.opened.push(['student',owner])}
        function paintAllStudentNotes(){window.opened.push(['preview',selectedNoteKey])}
        function collapseLearningListOnMobile(){}
        """
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page=browser.new_page(viewport={'width':1024,'height':800})
                page.set_content(styles+'<body data-studio-session-role="teacher"><main class="wrap"><section id="teacherNotesPage"><div id="teacherNotesBody"></div></section></main></body>')
                page.add_script_tag(content=STUDIO_DATES+loaders+harness+picker)
                page.evaluate("()=>(currentStudioView='teacherNotesPage',loadTeacherNotesPage())")
                panel=page.locator('#teacherNotesPage')
                expect(page.locator('dialog[open]')).to_have_count(0)
                lessons=panel.locator('.teacher-note-picker-lesson')
                expect(panel.get_by_role('button',name='날짜별')).to_have_attribute('aria-pressed','true')
                expect(panel.locator('input[type=date]')).to_have_value('2026-12-19')
                expect(lessons).to_have_count(2)
                expect(lessons.nth(0)).to_contain_text('10:00–10:50')
                expect(lessons.nth(0)).to_contain_text('작성 완료')
                expect(lessons.nth(1)).to_contain_text('12:00–12:50')
                expect(lessons.nth(1)).to_contain_text('미작성')
                for width in (1024,390,320):
                    page.set_viewport_size({'width':width,'height':800})
                    self.assertTrue(panel.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                    for row in lessons.all():
                        self.assertTrue(row.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                panel.get_by_role('button',name='이전 날짜').click()
                expect(lessons).to_have_count(1)
                expect(lessons.first).to_contain_text('Student B')
                expect(lessons.first).to_contain_text('작성 완료')
                panel.get_by_role('button',name='오늘',exact=True).click()
                expect(lessons).to_have_count(2)
                panel.get_by_role('button',name='다음 날짜').click()
                expect(lessons).to_have_count(1)
                expect(lessons.first).to_contain_text('14:00–14:50')
                panel.get_by_role('button',name='학생별').click()
                expect(panel.locator('input[type=date]')).to_be_hidden()
                expect(panel.get_by_role('button',name='Student A')).to_be_visible()
                expect(panel.get_by_role('button',name='Student B')).to_be_visible()
                expect(panel.get_by_role('button',name='Guest')).to_have_count(0)
                panel.get_by_role('searchbox',name='Search students').fill('Student A')
                expect(panel.get_by_role('button',name='Student B')).to_have_count(0)
                panel.get_by_role('button',name='날짜별').click()
                panel.get_by_role('button',name='오늘',exact=True).click()
                expect(lessons).to_have_count(2)
                lessons.first.get_by_role('button',name='일지 보기').click()
                expect(lessons).to_have_count(0)
                self.assertEqual(page.evaluate('window.opened'),[['student','a'],['preview','first']])
                page.evaluate("()=>(currentStudioView='teacherNotesPage',loadTeacherNotesPage())")
                expect(lessons).to_have_count(2)
                lessons.nth(1).get_by_role('button',name='일지 작성').click()
                self.assertEqual(page.evaluate('window.opened.at(-1)'),['edit','second'])
            finally:
                browser.close()

    def test_teacher_material_library_rows_and_controls_fit_on_desktop_and_mobile(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        source = (ROOT / 'frontend/js/teacher-workspace.js').read_text()
        library = source[source.index('function mountTeacherLibrary('):
                         source.index('function setNoteLibrarySelection(')]
        harness = """
        let activeLibrary;const local=false,config={review:false};
        function qaIdentity(){return 'teacher'}
        """ + UI_CONTROLS + """
        function renderRich(el,text){el.classList.add('rich-render');el.textContent=text||''}
        function attachButton(a){return button('Download '+a.name,'secondary',()=>{})}
        function lessonAttachmentActions(a){const row=make('div','board-actions');row.append(button(a.name,'secondary',()=>{}),attachButton(a));return row}
        const fixtures=[
          {id:'material-1',title:'Inside Out Novel Ch 5',filename:'Inside Out Novel Ch 5.pdf',tags:'Reading',text:'Chapter five.',attachment:{name:'Inside Out Novel Ch 5.pdf'}},
          {id:'material-2',title:'Long filename and title — '+('SampleDocument'.repeat(8)),filename:'SampleDocument'.repeat(10)+'.pdf',tags:'Intermediate',text:'Synthetic material',attachment:{name:'SampleDocument'.repeat(10)+'.pdf'}}
        ];
        window.deleteCalls=[];
        async function api(path,data){
          if(data?.action==='delete'){
            window.deleteCalls.push(data.ids);
            for(const id of data.ids){const i=fixtures.findIndex(r=>r.id===id);if(i!==-1)fixtures.splice(i,1)}
            return {deleted:data.ids.length};
          }
          const q=new URLSearchParams(path.split('?')[1]||'');
          if(q.has('id'))return {item:fixtures.find(r=>r.id===q.get('id'))};
          return {page:1,pages:1,items:q.get('archived')==='1'?fixtures.slice(0,1):fixtures};
        }
        """
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport={'width':1440,'height':900})
                page.set_content(styles+'<body data-studio-session-role="teacher"><main class="wrap" id="studioMain"><section class="teacher-library" id="teacherLibraryPage"></section></main></body>')
                page.add_script_tag(content=harness+library)
                page.evaluate('()=>mountTeacherLibrary(document.querySelector(\'#teacherLibraryPage\'))')
                expect(page.locator('dialog[open]')).to_have_count(0)
                panel=page.locator('#teacherLibraryPage')
                rows=panel.locator('.teacher-library-rows')
                detail=panel.locator('.teacher-library-detail')
                expect(rows.locator('.teacher-library-row')).to_have_count(2)
                rows.locator('[data-material-id="material-1"]').click()
                expect(rows.locator('[data-material-id="material-1"]')).to_have_attribute('aria-current','true')
                expect(detail.locator('h3')).to_have_text('Inside Out Novel Ch 5')
                expect(detail.get_by_role('button',name='Inside Out Novel Ch 5.pdf',exact=True)).to_be_visible()
                expect(panel.get_by_role('button',name='Assign selected (0)')).to_have_count(0)
                expect(panel.get_by_role('button',name='Delete selected (0)')).to_have_count(0)
                rows.locator('input[type=checkbox]').first.check()
                expect(panel.get_by_role('button',name='Assign selected (1)')).to_be_enabled()
                expect(panel.get_by_role('button',name='Delete selected (1)')).to_be_enabled()
                for cards in (False,True):
                    if cards:
                        panel.get_by_role('button',name='Cards',exact=True).click()
                    for width in (1440,1024,760,390,320):
                        with self.subTest(cards=cards,width=width):
                            page.set_viewport_size({'width':width,'height':900})
                            page.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
                            self.assertTrue(panel.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                            self.assertTrue(rows.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                            self.assertTrue(detail.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                            for row in rows.locator('.teacher-library-row').all():
                                bounds=row.bounding_box()
                                checkbox=row.locator('input[type=checkbox]').bounding_box()
                                item=row.locator('button').bounding_box()
                                self.assertAlmostEqual(checkbox['width'],18,delta=1)
                                self.assertGreaterEqual(item['width'],max(100,bounds['width']-65))
                                self.assertGreaterEqual(item['x'],checkbox['x']+checkbox['width'])
                                self.assertLessEqual(item['x']+item['width'],bounds['x']+bounds['width']+1)
                            left=rows.bounding_box()
                            right=detail.bounding_box()
                            if width>660:
                                self.assertGreaterEqual(right['x'],left['x']+left['width']-1)
                            else:
                                self.assertGreaterEqual(right['y'],left['y']+left['height']-1)
                            for name in ('New material','Assign selected (1)','Delete selected (1)'):
                                box=panel.get_by_role('button',name=name,exact=True).bounding_box()
                                self.assertGreaterEqual(box['height'],44)
                                self.assertLess(box['width'],panel.bounding_box()['width']-30)
                panel.get_by_role('button',name='List',exact=True).click()
                panel.get_by_role('combobox',name='Material filter').select_option('archived')
                expect(rows.locator('.teacher-library-row')).to_have_count(1)
                expect(rows.locator('.teacher-library-select')).to_be_hidden()
                expect(panel.get_by_role('button',name='Assign selected (0)')).to_have_count(0)
                row=rows.locator('.teacher-library-row')
                self.assertAlmostEqual(row.locator('button').bounding_box()['width'],row.bounding_box()['width'],delta=2)
                panel.get_by_role('combobox',name='Material filter').select_option('all')
                expect(rows.locator('.teacher-library-row')).to_have_count(2)
                rows.get_by_role('checkbox',name='Select Inside Out Novel Ch 5',exact=True).check()
                delete=panel.get_by_role('button',name='Delete selected (1)',exact=True)
                page.once('dialog',lambda alert: alert.dismiss())
                delete.click()
                self.assertEqual(page.evaluate('window.deleteCalls'),[])
                expect(rows.locator('.teacher-library-row')).to_have_count(2)
                page.once('dialog',lambda alert: alert.accept())
                delete.click()
                expect(rows.locator('.teacher-library-row')).to_have_count(1)
                expect(panel.get_by_role('button',name='Delete selected (0)')).to_have_count(0)
                expect(panel.get_by_role('status')).to_have_text('1 material(s) deleted from library.')
                rows.locator('[data-material-id="material-2"]').click()
                page.once('dialog',lambda alert: alert.accept())
                detail.get_by_role('button',name='Delete',exact=True).click()
                expect(rows.locator('.teacher-library-row')).to_have_count(0)
                self.assertEqual(page.evaluate('window.deleteCalls'),[['material-1'],['material-2']])
            finally:
                browser.close()

    def test_lesson_note_writing_workspace_and_large_fonts(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        markup = (ROOT / 'frontend/pages/teacher-lesson-notes.html').read_text()
        rich = (ROOT / 'frontend/js/rich-text.js').read_text().split('// Static teacher forms')[0]
        # Load only the real editor and layout primitives, without authenticated APIs.
        rich = rich[:rich.index('function installRich(')] + rich[rich.index('function installRich('):rich.index('\n}', rich.index('function installRich('))+2]
        rich = journal_dropdown_script() + rich
        controller = (ROOT / 'frontend/js/lesson-management.js').read_text()
        layout = controller[controller.index('let noteWritingFocusController'):controller.index('let noteContextSerial=')]
        list_controls = controller[controller.index('function setLearningListCollapsed('):controller.index('function collapseLearningListOnMobile(')]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'], executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport={'width': 1440, 'height': 900})
                page.set_content(styles + '<body class="teacher-compact-workspace"><header>Header</header>'
                                 '<aside id="teacherWorkspaceSideNav">Workspace</aside><main class="wrap" id="studioMain">'
                                 + markup.replace('class="hidden"', '') + '</main><footer>Footer</footer></body>')
                follow_open_section(page)
                page.add_script_tag(path=ROOT/'frontend/js/studio-browser.js')
                page.add_script_tag(content="""
                    const $=s=>document.querySelector(s);
                    """ + UI_CONTROLS + """
                    """ + study_layout_helpers() + """
                    function wrapStudyEditingToolbar(){}
                    const allNotesData=null,allNotesOwner='';
                    const page=$('#adminAllNotesPage'),toggle=button('Notes','secondary',()=>setLearningListCollapsed(page,!page.classList.contains('learning-list-collapsed')));
                    toggle.dataset.learningListToggle='1';toggle.dataset.listLabel='Notes';page.querySelector('.teacher-page-heading').append(toggle);
                """ + list_controls + layout + rich + """
                    installRich('inlineNoteForm','text');
                    const form=$('#inlineNoteForm');form.elements.title.value='Sample lesson';form.elements.teaching_materials.value='Sample book';
                    resetNoteWritingLayout(true,false);
                """)
                f = page.locator('#inlineNoteForm')
                expect(page.locator('#teacherWorkspaceSideNav')).to_be_hidden()
                expect(page.locator('.teacher-list-pane')).to_be_hidden()
                self.assertFalse(f.locator('[data-note-details=materials]').evaluate('(el)=>el.open'))
                expect(f.locator('[data-note-summary=materials]')).to_have_text('Sample book')
                # Date and time share a row, and tapping anywhere on the heading row folds the section.
                section=f.locator('[data-note-details=lesson]')
                section.locator('summary').click()
                f.locator('[name=lesson_date]').fill('2026-12-22')
                f.locator('[name=lesson_start]').fill('17:00')
                for width in (320,390,560,844,1440):
                    with self.subTest(section_width=width):
                        page.set_viewport_size({'width':width,'height':900})
                        summary=section.locator('summary')
                        section.evaluate('e=>e.open=true')
                        date,clock,title=[f.locator('[name=%s]'%n).bounding_box() for n in ('lesson_date','lesson_start','title')]
                        if width>=360:
                            self.assertAlmostEqual(date['y'],clock['y'],delta=1)
                            self.assertGreaterEqual(clock['x'],date['x']+date['width'])
                        if width<=660:
                            self.assertGreater(title['y'],clock['y']+clock['height'])
                            self.assertLess(title['y']-clock['y']-clock['height'],40)
                            self.assertAlmostEqual(title['x']+title['width'],clock['x']+clock['width'],delta=1)
                        self.assertTrue(f.locator('[name=lesson_date]').evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                        self.assertEqual(summary.evaluate("e=>getComputedStyle(e,'::after').transform"),'matrix(-1, 0, 0, -1, 0, 0)')
                        row=summary.bounding_box()
                        self.assertGreaterEqual(row['height'],44)
                        summary.click(position={'x':row['width']-20,'y':row['height']/2})
                        expect(f.locator('[name=lesson_date]')).to_be_hidden()
                        self.assertEqual(summary.evaluate("e=>[getComputedStyle(e,'::after').transform,getComputedStyle(e,'::after').width]"),['none','18px'])
                        expect(f.locator('[data-note-summary=lesson]')).to_have_text('Sample lesson')
                        expect(page.locator('#noteWritingDate')).to_have_text('2026-12-22 · 17:00')
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width+1)
                        if os.environ.get('NOTE_SHOTS'):
                            page.screenshot(path='/tmp/note-%s-folded.png'%width)
                            section.evaluate('e=>e.open=true')
                            page.screenshot(path='/tmp/note-%s-open.png'%width)
                            section.evaluate('e=>e.open=false')
                page.set_viewport_size({'width':1440,'height':900})
                page.locator('[data-note-more]').click()
                page.get_by_role('button',name='Show workspace').click()
                expect(page.locator('#teacherWorkspaceSideNav')).to_be_visible()
                page.get_by_role('button',name='Full screen',exact=True).click()
                expect(page.locator('header')).to_be_hidden()
                expect(page.locator('#teacherWorkspaceSideNav')).to_be_hidden()
                expect(page.locator('.teacher-list-pane')).to_be_hidden()
                heading=page.locator('#adminAllNotesHeading')
                heading.evaluate("el=>el.textContent='Student name · All lesson notes'")
                for width in (320,390,1440):
                    page.set_viewport_size({'width':width,'height':900})
                    expect(heading).to_have_css('font-size','24px' if width<=700 else '28px')
                    self.assertTrue(heading.evaluate('el=>el.scrollWidth<=el.clientWidth+1 && el.scrollHeight<=el.clientHeight+1'))
                    height=heading.evaluate('el=>el.parentElement.offsetHeight')
                    expect(f.locator('.note-writing-toolbar')).to_have_css('top',str(height)+'px')
                ed=f.locator('.rich-editor')
                ed.fill('Large lesson text')
                ed.press('Control+a')
                f.get_by_label('글씨 크기',exact=True).select_option('144')
                self.assertIn('144px',page.evaluate("richValue(document.querySelector('#inlineNoteForm'))"))
                # Zoom changes the view, not the saved HTML.
                before=page.evaluate("richValue(document.querySelector('#inlineNoteForm'))")
                f.get_by_label('화면 확대',exact=True).select_option('150')
                self.assertEqual(page.evaluate("richValue(document.querySelector('#inlineNoteForm'))"),before)
                self.assertEqual(ed.evaluate('el=>getComputedStyle(el).zoom'),'1.6875')
                ed.press('End')
                f.get_by_label('글씨 크기',exact=True).select_option('72')
                ed.press('Space')
                ed.press('A')
                self.assertIn('72px',page.evaluate("richValue(document.querySelector('#inlineNoteForm'))"))
                f.get_by_label('화면 확대',exact=True).select_option('100')
                page.get_by_role('button',name='Exit full screen',exact=True).click()
                expect(page.locator('header')).to_be_visible()
                expect(page.locator('#teacherWorkspaceSideNav')).to_be_visible()
                expect(page.locator('.teacher-list-pane')).to_be_hidden()
                page.evaluate('resetNoteWritingLayout(true,false)')
                for width in (1440,390,320):
                    page.set_viewport_size({'width':width,'height':800})
                    page.evaluate('window.scrollTo(0,0)')
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width+1)
                    self.assertAlmostEqual(page.locator('#adminAllNotesPage').bounding_box()['width'],width*.88 if width>1100 else page.evaluate('document.documentElement.clientWidth')-24,delta=2)
                    self.assertGreater(ed.bounding_box()['width'],min(790,width)*.75)
                    self.assertGreater(ed.bounding_box()['height'],300)
                    self.assertEqual(f.locator('.note-writing-toolbar').evaluate('el=>getComputedStyle(el).position'),'sticky')
                    self.assertEqual(f.locator('.lesson-note-actions').evaluate('el=>getComputedStyle(el).position'),'sticky')
                    save,exit_button=f.locator('.lesson-note-actions button[type=submit]').all()
                    a,b=save.bounding_box(),exit_button.bounding_box()
                    self.assertAlmostEqual(a['y'],b['y'],delta=1)
                    self.assertAlmostEqual(a['width'],b['width'],delta=1)
                    self.assertAlmostEqual(a['height'],b['height'],delta=1)
                    self.assertGreaterEqual(a['height'],44)
                    self.assertAlmostEqual(b['x']-a['x']-a['width'],8,delta=1)
            finally:
                browser.close()

    def test_rich_photo_picker_shared_across_teacher_editors(self):
        from io import BytesIO
        from PIL import Image
        from studio_page import load_studio_page
        rich=(ROOT/'frontend/js/rich-text.js').read_text().split('// Static teacher forms')[0]
        rich=journal_dropdown_script()+rich
        buf=BytesIO();Image.new('RGB',(64,48),'teal').save(buf,'PNG')
        photo=dict(name='example.png',mimeType='image/png',buffer=buf.getvalue())
        forms=[('noteForm','text'),('boardForm','content'),('dailyAdminForm','content'),
               ('inlineNoteForm','text'),('materialNoteForm','text')]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page=browser.new_page(viewport={'width':390,'height':844})
                page.set_content('<main></main>')
                page.add_script_tag(path=ROOT/'frontend/js/studio-browser.js')
                popups=[]
                page.on('dialog',lambda d:(popups.append(d.message),d.dismiss()))
                page.add_script_tag(content="const $=s=>document.querySelector(s);"+UI_CONTROLS+
                    study_layout_helpers()+"function wrapStudyEditingToolbar(){};"+rich)
                page.add_script_tag(path=ROOT/'frontend/js/shared-notifications.js')
                # Use the real mounted form markup without starting authenticated APIs.
                page.evaluate("""({html,forms})=>{
                    const doc=new DOMParser().parseFromString(html,'text/html');
                    for(const [id,name] of forms){
                        const form=doc.getElementById(id);form.hidden=false;form.classList.remove('hidden');
                        document.querySelector('main').append(form);installRich(id,name);
                    }
                }""",dict(html=load_studio_page(),forms=forms))
                for i,(id,name) in enumerate(forms):
                    page.set_viewport_size({'width':390 if i%2==0 else 1366,'height':844})
                    form=page.locator('#'+id)
                    editor=form.locator('.rich-editor')
                    picker=form.locator('.rich-toolbar input[type=file]')
                    expect(picker).to_have_attribute('accept','image/*')
                    self.assertIsNone(picker.get_attribute('capture'))
                    editor.fill('Synthetic example')
                    editor.press('End')
                    for count in (1,2):
                        with page.expect_file_chooser() as chooser:
                            form.get_by_role('button',name='이미지 삽입',exact=True).click()
                        self.assertFalse(chooser.value.is_multiple())
                        chooser.value.set_files(photo)
                        expect(editor.locator('img')).to_have_count(count)
                        expect(picker).to_have_js_property('value','')
                    with page.expect_file_chooser() as chooser:
                        form.get_by_role('button',name='이미지 삽입',exact=True).click()
                    chooser.value.set_files(dict(name='bad.pdf',mimeType='application/pdf',buffer=b'not an image'))
                    page.wait_for_function("document.querySelector('#"+id+" .rich-toolbar input[type=file]').value === ''")
                    problem=page.locator('#studioToast.show')
                    expect(problem).to_contain_text('지원되는 이미지 형식')
                    problem.get_by_role('button',name='닫기').click()
                    expect(problem).to_have_count(0)
                    self.assertEqual(popups,[])
                    expect(editor.locator('img')).to_have_count(2)
                    self.assertIn('Synthetic example',editor.inner_text())
                    form.evaluate('el=>el.reset()')
                    expect(editor.locator('img')).to_have_count(0)
            finally:
                browser.close()

    def test_teacher_direct_messages_mobile_directory_and_conversation(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        dialog = re.search(r'<dialog id="directDialog".*?</dialog>', shell, re.S).group()
        names = re.search(r'^const studentNameCollator=.*?^function compareStudentNames.*?$',
                          (ROOT / 'frontend/js/student-directory.js').read_text(), re.M | re.S).group()
        controller = STUDIO_DATES + names + '\n' + (ROOT / 'frontend/js/supplementary-03.js').read_text()
        fixtures = """
        <button id="directTeacherOpen">Open messages</button>
        <button id="studentLogout"></button><button id="teacherLogout"></button>
        <div id="profileDirectPanel" hidden><div id="profileDirectMessages"></div>
        <form id="profileDirectForm"><textarea name="text"></textarea><button>Send</button></form>
        <p id="profileDirectStatus"></p><button id="profileDirectRefresh"></button></div>
        """
        stub = """
        const $=selector=>document.querySelector(selector);
        """ + UI_CONTROLS + """
        const qaIdentity=()=>window.testRole||'teacher',local=false,orderDate=()=>'',syncSiteNotices=()=>{};
        const currentStudioView='teacherMessagesPage',openProfile=()=>{},selectProfilePane=()=>{};
        // The server order is deliberately not alphabetical.
        const people=[{id:'b',name:'Sample B',username:'sample-b',unread:0},{id:'a',name:'Sample A',username:'sample-a',unread:2}];
        const rows={a:[{id:'incoming',sender:'student',text:'Hello teacher',created:1766100000,teacher_read:false},
                       {id:'outgoing',sender:'teacher',text:'Hello student',created:1766100010,student_read:false}],b:[]};
        window.requests=[];
        const api=async (path,data)=>{
          if(data){window.requests.push(data);
            if(data.action==='read'){rows[data.owner].forEach(m=>{if(data.ids.includes(m.id))m.teacher_read=true});return {ok:true}}
            if(data.action==='send_many'){if(window.failGroup){window.failGroup=false;throw Error('Connection lost')}return {ok:true}}
            if(data.action==='send'){rows[data.owner].push({id:'sent-'+rows[data.owner].length,sender:'teacher',text:data.text,created:1766100030});return {ok:true}}
          }
          if(!path.includes('?owner='))return {students:people};
          return {messages:rows[new URLSearchParams(path.split('?')[1]).get('owner')]||[]};
        };
        """
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport={'width':390, 'height':844}, is_mobile=True, has_touch=True)
                page.set_content('<meta name="viewport" content="width=device-width, initial-scale=1">' + styles + fixtures + dialog)
                page.add_script_tag(content=stub + '\n' + controller)
                page.locator('#directTeacherOpen').click()
                expect(page.locator('#directStudents .direct-student-row')).to_have_count(2)
                expect(page.locator('#directStudents .direct-student-name')).to_have_text(['Sample A', re.compile('^Sample B')])
                expect(page.locator('#directDirectory')).to_be_visible()
                expect(page.locator('#directDialog .direct-main')).not_to_be_visible()
                expect(page.locator('#directStudents .direct-unread')).to_have_text('2')
                page.locator('#directSearch').fill('sample-a')
                expect(page.locator('#directStudents .direct-student-row')).to_have_count(1)
                page.locator('#directStudents .direct-student-row').click()
                expect(page.locator('#directHeadingText')).to_have_text('Sample A')
                expect(page.locator('#directDirectory')).not_to_be_visible()
                expect(page.locator('#directForm')).to_be_visible()
                expect(page.locator('#directBack')).to_be_visible()
                expect(page.locator('#directMessages .direct-date-separator')).to_have_count(1)
                expect(page.locator('#directMessages .direct-message-row.mine')).to_have_count(1)
                for width,height in ((390,844),(320,640),(390,440)):
                    page.set_viewport_size({'width':width,'height':height})
                    page.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
                    bounds=page.locator('#directDialog').bounding_box()
                    form=page.locator('#directForm').bounding_box()
                    controls=page.locator('#directForm button').bounding_box()
                    self.assertAlmostEqual(bounds['width'],width,delta=2)
                    self.assertLessEqual(form['y']+form['height'],height+2)
                    self.assertGreaterEqual(controls['height'],44)
                    self.assertTrue(page.locator('#directMessages').evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                    self.assertGreater(page.locator('#directMessages').bounding_box()['height'],0)
                page.locator('#directForm textarea').fill('Draft for A')
                page.locator('#directBack').click()
                expect(page.locator('#directDirectory')).to_be_visible()
                expect(page.locator('#directStudents .direct-unread')).to_have_count(0)
                page.locator('#directSearch').fill('')
                page.locator('#directStudents [data-owner="b"]').click()
                expect(page.locator('#directForm textarea')).to_have_value('')
                page.locator('#directForm textarea').fill('Reply to B')
                page.locator('#directForm button').click()
                expect(page.locator('#directMessages .direct-bubble')).to_have_text('Reply to B')
                self.assertEqual(page.evaluate('requests.filter(r=>r.action==="send")'), [{'owner':'b','action':'send','text':'Reply to B'}])
                page.locator('#directBack').click()
                page.locator('#directStudents [data-owner="a"]').click()
                expect(page.locator('#directForm textarea')).to_have_value('Draft for A')
                page.set_viewport_size({'width':1280,'height':900})
                expect(page.locator('#directDirectory')).to_be_visible()
                expect(page.locator('#directRecipient')).to_have_text('Sample A')
                expect(page.locator('#directHeadingText')).to_have_text('Private Messages')
                expect(page.locator('#directBack')).not_to_be_visible()
                self.assertLessEqual(page.locator('#directDialog').bounding_box()['width'],840)
                expect(page.locator('#directForm')).to_be_visible()
                page.locator('#directClose').click()
                expect(page.locator('#directDialog')).not_to_be_visible()
                page.evaluate("()=>window.openDirectMessage('b')")
                expect(page.locator('#directRecipient')).to_have_text('Sample B')
                expect(page.locator('#directForm textarea')).to_have_value('')
                page.keyboard.press('Escape')
                expect(page.locator('#directDialog')).not_to_be_visible()

                # One private message for several students: tick, write, send.
                page.locator('#directTeacherOpen').click()
                page.locator('#directSearch').fill('sample-b')
                page.locator('#directPickAll').check()
                expect(page.locator('#directRecipient')).to_contain_text('To 1 student')
                page.locator('#directSearch').fill('')
                self.assertTrue(page.locator('#directPickAll').evaluate('e=>e.indeterminate'))
                page.locator('#directStudents [data-owner="a"]').click()
                expect(page.locator('#directStudents input:checked')).to_have_count(2)
                expect(page.locator('#directMessages .direct-group-names li')).to_have_text(['Sample A','Sample B'])
                expect(page.locator('#directPickWrite')).not_to_be_visible()
                page.locator('#directPickClear').click()
                expect(page.locator('#directForm')).not_to_be_visible()
                page.locator('#directPickAll').check()
                page.locator('#directForm textarea').fill('Hello all')
                page.evaluate('window.failGroup=true')
                page.locator('#directForm button').click()
                expect(page.locator('#directStatus')).to_have_text('Connection lost')
                expect(page.locator('#directForm textarea')).to_have_value('Hello all')
                expect(page.locator('#directStudents input:checked')).to_have_count(2)
                page.locator('#directForm button').click()
                expect(page.locator('#directStatus')).to_have_text('Sent to 2 students.')
                expect(page.locator('#directStudents input:checked')).to_have_count(0)
                group=page.evaluate('requests.filter(r=>r.action==="send_many")')
                self.assertEqual([r['owners'] for r in group],[['a','b']]*2)
                self.assertEqual(len({r['request_id'] for r in group}),1)
                for width in (390,320):
                    page.set_viewport_size({'width':width,'height':640})
                    page.locator('#directPickAll').check()
                    expect(page.locator('#directDirectory')).to_be_visible()
                    write=page.locator('#directPickWrite')
                    expect(write).to_have_text('Message 2 students')
                    self.assertLessEqual(write.bounding_box()['y']+write.bounding_box()['height'],640)
                    self.assertLessEqual(write.bounding_box()['x']+write.bounding_box()['width'],width-10)
                    self.assertGreaterEqual(page.locator('.direct-student-line .direct-pick').first.bounding_box()['width'],40)
                    write.click()
                    expect(page.locator('#directHeadingText')).to_have_text('2 students')
                    expect(page.locator('#directForm')).to_be_visible()
                    page.locator('#directBack').click()
                    expect(page.locator('#directStudents input:checked')).to_have_count(2)
                    page.locator('#directPickClear').click()
                    self.assertTrue(page.locator('#directDialog').evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
            finally:
                browser.close()

    def test_studio_introduction_justifies_all_mobile_tabs(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        about = (ROOT / 'frontend/pages/studio-introduction.html').read_text()
        about = re.sub(r'<!-- STUDIO_INCLUDE:(frontend/shared/[^ ]+) -->',
                       lambda match: (ROOT / match[1]).read_text(), about)
        learning = learning_tools_source()
        tab_actions = learning[learning.index('function selectAboutTab('):
                               learning.index('function showAboutPart(')]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport={'width':390,'height':844}, reduced_motion='reduce')
                page.set_content(styles + '<body data-studio-session-role="guest"><main class="wrap">'
                                 + about + '</main></body>')
                page.locator('#about').evaluate('e=>e.classList.remove("hidden")')
                page.add_script_tag(content=UI_CONTROLS + (ROOT / 'frontend/js/compact-navigation.js').read_text() + tab_actions)
                nav = page.locator('.about-tabbar')
                tabs = nav.locator('button[role=tab]')
                for width,height in ((390,844),(320,640),(430,932),(844,390),(200,640),(1440,900)):
                    with self.subTest(width=width,height=height):
                        page.set_viewport_size({'width':width,'height':height})
                        page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                        self.assertEqual(tabs.count(),4)
                        expect(nav.locator('.studio-adaptive-trigger')).to_be_hidden()
                        self.assertTrue(nav.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                        expected = (['수강권 안내','찾아오시는 길','자주 묻는 질문','수업 안내']
                                    if width==1440 else ['수강권','위치','질문','수업'])
                        self.assertEqual([tab.inner_text() for tab in tabs.all()],expected)
                        boxes = [tab.bounding_box() for tab in tabs.all()]
                        for tab,box in zip(tabs.all(),boxes):
                            self.assertIsNotNone(box)
                            self.assertAlmostEqual(box['width'],boxes[0]['width'],delta=1)
                            self.assertAlmostEqual(box['height'],boxes[0]['height'],delta=1)
                            self.assertGreaterEqual(box['height'],44)
                            expect(tab.locator('svg')).to_be_visible()
                            self.assertTrue(tab.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                        if width == 200:
                            self.assertAlmostEqual(boxes[0]['y'],boxes[1]['y'],delta=1)
                            self.assertGreater(boxes[2]['y'],boxes[0]['y'])
                        else:
                            for box in boxes:
                                self.assertAlmostEqual(box['y'],boxes[0]['y'],delta=1)
                        for tab in tabs.all():
                            tab.click()
                            expect(tab).to_have_attribute('aria-selected','true')
                            expect(page.locator('#'+tab.get_attribute('aria-controls'))).to_be_visible()
                        tabs.last.press('Home')
                        expect(tabs.first).to_be_focused()
                        expect(page.locator('#studioPrices')).to_be_visible()
            finally:
                browser.close()

    def test_studio_introduction_has_a_wider_responsive_shell(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        introduction = (ROOT / 'frontend/pages/studio-introduction.html').read_text()
        controller = UI_CONTROLS + (ROOT / 'frontend/js/compact-navigation.js').read_text()
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport={'width':1920,'height':1000})
                page.set_content(styles + '<body data-studio-session-role="student">'
                                 + '<main class="wrap">' + introduction
                                 + '<section id="profile" class="hidden"></section></main></body>')
                page.locator('#about').evaluate('e=>e.classList.remove("hidden")')
                page.add_script_tag(content=controller)
                about = page.locator('#about')
                tabbar = about.locator('.about-tabbar')
                for width in (1920,1440,1344,1100,1050,850,390,320):
                    with self.subTest(width=width):
                        page.set_viewport_size({'width':width,'height':900})
                        page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                        available = page.locator('main.wrap').evaluate(
                            'e=>e.clientWidth-parseFloat(getComputedStyle(e).paddingLeft)-parseFloat(getComputedStyle(e).paddingRight)')
                        bounds = about.bounding_box()
                        self.assertAlmostEqual(bounds['width'], min(1280,available), delta=2)
                        self.assertAlmostEqual(bounds['x'], (page.evaluate('document.documentElement.clientWidth')-bounds['width'])/2, delta=2)
                        intro = about.locator('.teacher-intro').bounding_box()
                        info = about.locator('#aboutInformation').bounding_box()
                        if width > 1050:
                            self.assertAlmostEqual(intro['width']/(intro['width']+info['width']), .55, delta=.01)
                            self.assertAlmostEqual(info['x']-intro['x']-intro['width'],24,delta=2)
                            self.assertAlmostEqual(intro['y'],info['y'],delta=2)
                        else:
                            self.assertGreaterEqual(info['y'],intro['y']+intro['height'])
                        self.assertTrue(tabbar.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                        self.assertTrue(about.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                        visible_tabs = tabbar.locator('button[role=tab]:visible')
                        if width >= 1344:
                            self.assertEqual(visible_tabs.count(),4)
                            self.assertEqual(tabbar.locator('.studio-adaptive-trigger:visible').count(),0)
                        if visible_tabs.count() == 4:
                            geometry = tabbar.evaluate("""e=>{
                                const bounds=e.getBoundingClientRect(),style=getComputedStyle(e);
                                const buttons=[...e.querySelectorAll(':scope > button[role=tab]')];
                                return {
                                    left:bounds.left+parseFloat(style.borderLeftWidth)+parseFloat(style.paddingLeft),
                                    right:bounds.right-parseFloat(style.borderRightWidth)-parseFloat(style.paddingRight),
                                    gap:parseFloat(style.columnGap),
                                    items:buttons.map(b=>{const r=b.getBoundingClientRect();return {left:r.left,right:r.right,width:r.width,height:r.height}})
                                };
                            }""")
                            items=geometry['items']
                            for item in items:
                                self.assertAlmostEqual(item['width'],items[0]['width'],delta=1)
                                self.assertAlmostEqual(item['height'],items[0]['height'],delta=1)
                            self.assertAlmostEqual(items[0]['left'],geometry['left'],delta=2)
                            self.assertAlmostEqual(items[-1]['right'],geometry['right'],delta=2)
                            for a,b in zip(items,items[1:]):
                                self.assertAlmostEqual(b['left']-a['right'],geometry['gap'],delta=1)
                page.set_viewport_size({'width':1920,'height':1000})
                page.evaluate("()=>{document.getElementById('about').classList.add('hidden');document.getElementById('profile').classList.remove('hidden')}")
                self.assertAlmostEqual(page.locator('#profile').bounding_box()['width'],790,delta=2)
            finally:
                browser.close()

    def test_profile_navigation_photo_alignment_and_open_phone_rows(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        profile = (ROOT / 'frontend/pages/student-profile.html').read_text()
        navigation = (ROOT / 'frontend/js/account-navigation.js').read_text()
        navigation = navigation[navigation.index('function selectProfilePane('):
                                navigation.index("let profileReturn=")]
        photos = (ROOT / 'frontend/js/profile-avatar.js').read_text()
        photos = photos[photos.index('function studentAvatarName('):]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport={'width':1280,'height':900})
                page.set_content(styles + '<body class="studio-member-nav" data-studio-session-role="student">'
                                 + '<main class="wrap" id="studioMain">' + profile + '</main></body>')
                page.add_script_tag(content="""
                    const $=s=>document.querySelector(s);
                    let student={id:'fixture'},admin=false;
                    async function loadHistory(){}
                    function rememberNavigationChoice(){} function placeReservationCard(){}
                    function stopProfileVoice(){} function syncProfileEmailPassword(){}
                    const studentSocial={profile(){}},studentApp={profile(){},consent(){}};function loadCertificates(){} function loadProfileLessonHistory(){}
                    let certificateGeneration=0;function clearCertificatePreview(){}
                    $('#profile').classList.remove('hidden');
                    $('#profileAvatar').textContent='A';
                """ + navigation + photos + "selectProfilePane('history',false);")
                menu=page.locator('#profileMainMenu')
                lavender='rgb(238, 232, 245)'
                accent='rgb(101, 80, 135)'
                expect(page.locator('#profilePhotoEdit')).to_be_hidden()
                buttons=menu.locator('button:visible')
                order=['personal','history','certificates','reservations','messages','settings']
                for width,height in ((1920,900),(820,900),(740,900),(390,844),(320,640),(844,390),(1280,900)):
                    with self.subTest(width=width,height=height):
                        page.set_viewport_size({'width':width,'height':height})
                        # Every destination stays visible on phones instead of behind a menu.
                        expect(buttons).to_have_count(6)
                        self.assertEqual(buttons.evaluate_all('es=>es.map(e=>e.dataset.profilePane)'),order)
                        self.assertEqual(buttons.all_inner_texts(),['프로필','구매내역','수강내역','예약','메시지','설정'])
                        nav=menu.bounding_box()
                        page_box=page.locator('#profile .profile-top-menu').bounding_box()
                        self.assertAlmostEqual(nav['width'],page_box['width'],delta=1)
                        boxes=[b.bounding_box() for b in buttons.all()]
                        rows=[boxes[:3],boxes[3:]] if width<=740 else [boxes]
                        for row in rows:
                            self.assertAlmostEqual(row[0]['x'],nav['x'],delta=1)
                            self.assertAlmostEqual(row[-1]['x']+row[-1]['width'],nav['x']+nav['width'],delta=1)
                            for box in row:
                                self.assertAlmostEqual(box['y'],row[0]['y'],delta=1)
                                self.assertAlmostEqual(box['width'],row[0]['width'],delta=1)
                                self.assertGreaterEqual(box['height'],44)
                            for left,right in zip(row,row[1:]):
                                self.assertAlmostEqual(right['x']-left['x']-left['width'],4,delta=1)
                        self.assertTrue(buttons.evaluate_all('es=>es.every(e=>e.scrollWidth<=e.clientWidth+1)'))
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                        messages=menu.locator('[data-profile-pane=messages]')
                        messages.focus()
                        expect(messages).to_have_css('outline-color',accent)
                        messages.click()
                        expect(messages).to_have_attribute('aria-pressed','true')
                        expect(messages).to_have_css('background-color',lavender)
                        page.evaluate("selectProfilePane('history',false)")
                # The photo belongs to 프로필 alone, and leads its details.
                for pane in ('history','certificates','reservations','messages','voice','notifications'):
                    page.evaluate('pane=>selectProfilePane(pane,false)',pane)
                    expect(page.locator('#profilePhotoEdit')).to_be_hidden()
                for width,height in ((320,640),(844,390)):
                    page.set_viewport_size({'width':width,'height':height})
                    page.evaluate('''() => {
                        selectProfilePane("personal");
                    }''')
                    photo=page.locator('#profilePhotoEdit')
                    details=page.locator('#profile .public-id-box')
                    before=details.bounding_box()
                    face=photo.bounding_box();nickname=page.locator('#profileNickname').bounding_box()
                    heading=details.get_by_role('heading',name='공개 프로필',exact=True).bounding_box()
                    # The heading leads, then the photo stands beside the nickname on one row.
                    self.assertLessEqual(heading['y']+heading['height'],face['y'])
                    self.assertLess(face['x']+face['width'],nickname['x'])
                    self.assertLess(nickname['y'],face['y']+face['height'])
                    self.assertGreater(nickname['y']+nickname['height'],face['y'])
                    self.assertAlmostEqual(face['x'],heading['x'],delta=1)
                    # A round photo stands centered beside the nickname, then the name.
                    label=page.locator('.profile-identity>label:has(#profileNickname)').bounding_box()
                    names=[page.locator(s).bounding_box() for s in ('#profileNickname','#profileName')]
                    second=names[1] if width<=740 else page.locator('#savePublicId').bounding_box()
                    self.assertAlmostEqual(face['y']+face['height']/2,(label['y']+second['y']+second['height'])/2,delta=2)
                    self.assertAlmostEqual(face['width'],face['height'],delta=1)
                    self.assertGreaterEqual(face['width'],110)
                    # Section dividers keep one rhythm, 회원탈퇴 included.
                    form,leave,phone_row=(page.locator(s).bounding_box() for s in ('#profileForm','.withdrawal-card','#profileSave'))
                    note=page.locator('#savePublicId').bounding_box()
                    self.assertAlmostEqual(form['y']-note['y']-note['height'],leave['y']-phone_row['y']-phone_row['height'],delta=3)
                    self.assertAlmostEqual(names[0]['width'],names[1]['width'],delta=1)
                    # Phones stack the two fields; wider pages keep them on one row.
                    self.assertEqual(round(names[0]['y'])==round(names[1]['y']),width>740)
                    self.assertAlmostEqual(names[1]['x']+names[1]['width'],before['x']+before['width'],delta=1)
                    expect(details.locator('input:visible')).to_have_count(2)
                    email,store=(page.locator(s).bounding_box() for s in ('#profileForm [name=phone]','#profileSave'))
                    self.assertAlmostEqual(email['y']+email['height'],store['y']+store['height'],delta=1)
                    self.assertAlmostEqual(store['x']+store['width'],before['x']+before['width'],delta=1)
                    expect(page.locator('#profilePhotoEdit > svg')).to_have_css('background-color',accent)
                    photo.click()
                    choose=page.locator('#avatarChoose')
                    expect(photo).to_have_attribute('aria-expanded','true')
                    expect(choose).to_be_focused()
                    expect(choose).to_be_in_viewport(ratio=1)
                    self.assertGreaterEqual(choose.bounding_box()['height'],44)
                    expect(choose).to_have_css('font-weight','400')
                    expect(choose).to_have_css('background-color',accent)
                    self.assertEqual(details.bounding_box(),before)
                    expect(page.locator('#avatarFile')).to_be_hidden()
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                    photo.click()
                    expect(choose).to_be_hidden()
            finally:
                browser.close()

    def test_profile_photo_preview_commit_and_confirmed_removal(self):
        from base64 import b64decode
        from io import BytesIO
        from urllib.parse import urlsplit
        from PIL import Image
        from studio_page import load_studio_page

        person = dict(id='photo-example', name='Alex')
        writes = []
        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=load_studio_page())
            if path == '/api/student/avatar':
                photo = route.request.post_data_json['avatar']
                writes.append(photo)
                if len(writes) == 1:
                    return route.fulfill(status=409, json={'error': '사진 저장 실패'})
                person['avatar'] = photo
                return route.fulfill(json=dict(student=person))
            if path == '/api/student/me':
                return route.fulfill(json=dict(student=person))
            if path.startswith('/api/'):
                return route.fulfill(json=dict(items=[], orders=[], records=[], events=[], slots=[], voices=[]))
            return route.abort()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport=dict(width=390,height=844), service_workers='block')
                page.route('**/*', serve)
                page.goto('https://studio.test/?page=profile&tab=personal')
                trigger = page.locator('#profilePhotoEdit')
                editor = page.locator('#profilePhotoEditor')
                picker = page.locator('#avatarFile')
                save = page.locator('#avatarSave')
                remove = page.locator('#avatarRemove')
                details = page.locator('#profile .public-id-box')
                expect(details).to_be_visible()
                before = details.bounding_box()
                trigger.click()
                expect(editor).to_be_visible()
                self.assertEqual(details.bounding_box(), before)
                self.assertNotIn('공개', editor.text_content())
                expect(picker).to_be_hidden()
                expect(picker).to_have_attribute('accept','image/*')
                self.assertIsNone(picker.get_attribute('capture'))
                expect(save).to_be_hidden()
                expect(remove).to_be_hidden()
                with page.expect_file_chooser() as chooser:
                    page.locator('#avatarChoose').click()
                self.assertFalse(chooser.value.is_multiple())
                chooser.value.set_files(dict(name='bad.png', mimeType='image/png', buffer=b'broken'))
                expect(page.locator('#avatarError')).to_contain_text('열 수 없어요')
                expect(save).to_be_hidden()
                buf = BytesIO()
                Image.new('RGB', (350, 200), 'teal').save(buf, 'PNG')
                photo = dict(name='example.png', mimeType='image/png', buffer=buf.getvalue())
                picker.set_input_files(photo)
                expect(save).to_be_focused()
                expect(page.locator('#avatarSample')).to_be_visible()
                expect(trigger.locator('img')).to_have_count(0)
                page.keyboard.press('Escape')
                expect(trigger).to_be_focused()
                expect(editor).to_be_hidden()
                self.assertIsNone(page.locator('#avatarSample').get_attribute('src'))
                trigger.click()
                picker.set_input_files(photo)
                expect(save).to_be_visible()
                self.assertEqual(writes, [])
                save.click()
                expect(page.locator('#avatarError')).to_contain_text('사진 저장 실패')
                expect(save).to_be_enabled()
                save.click()
                expect(editor).to_be_hidden()
                expect(trigger.locator('img')).to_be_visible()
                self.assertEqual(len(writes), 2)
                self.assertEqual(writes[0], writes[1])
                with Image.open(BytesIO(b64decode(writes[1].split(',',1)[1]))) as saved:
                    self.assertEqual((saved.format, saved.size), ('JPEG',(256,256)))
                trigger.click()
                remove.click()
                expect(page.locator('#avatarCancel')).to_be_focused()
                page.locator('#avatarCancel').click()
                self.assertEqual(len(writes), 2)
                remove.click()
                page.locator('#avatarDelete').click()
                expect(editor).to_be_hidden()
                self.assertEqual(writes[2:], [None])
                expect(trigger.locator('img')).to_have_count(0)
                trigger.click()
                expect(remove).to_be_hidden()
                page.locator('#profile h1').click()
                expect(editor).to_be_hidden()
                # Leaving by keyboard closes the editor too, so it never reopens by itself.
                trigger.click()
                page.locator('#studioHeaderMenuToggle').press('Enter')
                page.locator('.studio-adaptive-menu [data-shortcut=history]').press('Enter')
                expect(trigger).to_be_hidden()
                expect(page.locator('#profile .profile-page-title')).to_have_attribute('data-pane-name','구매내역')
                page.locator('#studioHeaderMenuToggle').press('Enter')
                page.locator('.studio-adaptive-menu [data-shortcut=personal]').press('Enter')
                expect(trigger).to_be_visible()
                expect(editor).to_be_hidden()
                expect(trigger).to_have_attribute('aria-expanded','false')
            finally:
                browser.close()

    def test_lesson_prep_opens_a_short_brief_for_unfinished_lessons(self):
        from datetime import datetime, timezone, timedelta
        from urllib.parse import urlsplit, parse_qs
        from studio_page import load_studio_page

        html = load_studio_page()
        people = [dict(id='one', name='Example One', enrollment_status='active'), dict(id='two', name='Example Two', enrollment_status='active')]
        def lesson(ident, owner, day, start, end, **extra):
            return dict(id=ident, student_id=owner, name='Registered '+owner, student_alias='nick_'+owner, date=day, start=start, end=end, duration=50, amount=1,
                        status='paid', focus='Daily conversation', **extra)
        lessons = [lesson('past', 'one', '2025-05-09', '14:00', '14:50'),
                   lesson('done', 'two', '2025-05-16', '09:00', '09:50', lesson_note_status='unwritten'),
                   lesson('soon', 'one', '2025-05-16', '18:00', '18:50', lesson_note_status='written')]
        brief = dict(booking='soon', start='Start with the finished homework. Ask which part was hard.', practice_days=4,
                     expressions=[dict(expression='run out of time', meaning='x', missed=True), dict(expression='<b>follow up</b>', meaning='x', missed=False)],
                     homework=dict(booking='past', date='2025-05-09', text='Write about a trip.', status='completed', answer='I went to the airport.'),
                     last_note=dict(booking='past', date='2025-05-09', title='Travel'))
        asked, fail = [], []

        def serve(route):
            url = urlsplit(route.request.url)
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if url.path == '/api/admin/lesson-prep':
                asked.append((route.request.method, parse_qs(url.query)['booking'][0]))
                return route.fulfill(status=500, json=dict(error='Try again.')) if fail else route.fulfill(json=brief)
            if url.path == '/api/student/me':
                return route.fulfill(json=dict(student=None, teacher=True))
            if url.path.startswith('/api/'):
                return route.fulfill(json=dict(items=[], students=people, records=lessons, bookings=lessons, slots=[], voices=[]))
            return route.abort()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport=dict(width=1440, height=900), service_workers='block')
                page.set_default_timeout(6000)
                errors = []
                page.on('pageerror', lambda exc: errors.append(str(exc)))
                page.clock.install(time=datetime(2025, 5, 16, 13, 45, tzinfo=timezone(timedelta(hours=9))))
                page.route('**/*', serve)
                page.goto('https://studio.test/?page=teacher')
                chips, opened = page.locator('.teacher-today-chip'), page.locator('#teacherTodayOpen')
                expect(chips).to_have_text(['09:00nick_two', '18:00nick_one'])
                # The finished lesson asks only for its note. Nothing loads until the teacher opens a lesson.
                expect(opened).to_be_hidden()
                chips.nth(0).click()
                expect(opened.get_by_role('button', name='Lesson Note')).to_be_visible()
                expect(opened.locator('.lesson-prep')).to_have_count(0)
                prep = opened.locator('.lesson-prep')
                self.assertEqual(asked, [])
                fail.append(1)
                chips.nth(1).click()
                expect(chips.nth(0)).to_have_attribute('aria-expanded', 'false')
                expect(prep).to_contain_text('Try again.')
                prep.locator('summary').click(); fail.clear(); prep.locator('summary').click()
                expect(prep.locator('.lesson-prep-start')).to_have_text(brief['start'])
                self.assertEqual(asked, [('GET', 'soon')] * 2)
                # A refresh underneath keeps the lesson open and asks for nothing again.
                page.evaluate('refresh()')
                expect(chips.nth(1)).to_have_attribute('aria-expanded', 'true')
                self.assertEqual(asked, [('GET', 'soon')] * 2)
                expect(prep).to_contain_text('Homework · Finished')
                expect(prep).to_contain_text('Practiced on 4 of the last 7 days · Last lesson 2025-05-09 · Travel')
                expect(prep.locator('li').nth(0)).to_contain_text('Missed at the last review')
                expect(prep.locator('li').nth(1)).to_contain_text('<b>follow up</b>')
                self.assertIsNone(re.search('[가-힣]', prep.inner_text()))
                for width in (320, 390, 768, 1440):
                    page.set_viewport_size(dict(width=width, height=900))
                    page.wait_for_function('() => document.documentElement.scrollWidth <= innerWidth + 1')
                    self.assertGreaterEqual(prep.locator('summary').bounding_box()['height'], 44)
                    note, name = opened.get_by_role('button', name='Review note').bounding_box(), opened.locator('.teacher-today-info strong').bounding_box()
                    self.assertLess(note['y'], prep.bounding_box()['y'])
                    self.assertGreaterEqual(note['height'], 44)
                    self.assertLessEqual(name['x'] + name['width'], note['x'])
                    self.assertAlmostEqual(prep.locator('summary').bounding_box()['x'], name['x'], delta=1)
                    if os.environ.get('NOTE_SHOTS'):
                        page.screenshot(path='/tmp/prep-%s.png' % width)
                expect(prep.get_by_role('button', name='View homework')).to_be_visible()
                prep.get_by_role('button', name='View homework').click()
                expect(page.locator('#adminAllNotesPage')).to_be_visible()
                self.assertEqual(errors, [])
            finally:
                browser.close()

    def test_teacher_menu_starts_the_current_lesson_note(self):
        from datetime import datetime, timezone, timedelta
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        html = load_studio_page()
        people = [dict(id='one', name='Example One', enrollment_status='active'), dict(id='two', name='Example Two', enrollment_status='active')]
        def lesson(ident, owner, day, start, end, **extra):
            return dict(id=ident, student_id=owner, name=owner, date=day, start=start, end=end, duration=50, amount=1,
                        status='paid', focus='Daily conversation', **extra)
        lessons = [lesson('past', 'one', '2025-05-09', '14:00', '14:50'),
                   lesson('now', 'one', '2025-05-16', '14:00', '14:50', lesson_mode='online', meeting_url='https://meet.google.com/abc-defg-hij'),
                   lesson('later', 'two', '2025-05-16', '15:20', '16:10')]
        items = [dict(id='n-past', kind='note', owner='one', booking='past', title='', text='x', hw_today='Read chapter 3.', lesson_date='2025-05-09')]

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if path == '/api/student/me':
                return route.fulfill(json=dict(student=None, teacher=True))
            if path == '/api/studio/workspace':
                return route.fulfill(json=dict(items=items, students=people))
            if path.startswith('/api/'):
                return route.fulfill(json=dict(items=[], students=people, records=lessons, bookings=lessons, slots=[], voices=[]))
            return route.abort()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport=dict(width=1440, height=900), service_workers='block')
                page.set_default_timeout(6000)
                errors = []
                page.on('pageerror', lambda exc: errors.append(str(exc)))
                page.clock.install(time=datetime(2025, 5, 16, 13, 45, tzinfo=timezone(timedelta(hours=9))))
                page.route('**/*', serve)
                page.goto('https://studio.test/?page=teacher')
                card = page.locator('#teacherLiveLesson')
                expect(page.locator('.teacher-today-chip')).to_have_count(2)
                expect(card).to_be_hidden()
                page.clock.run_for(6 * 60000)
                expect(card).to_contain_text('분 뒤 시작')
                expect(card).to_contain_text('지난 숙제 · Read chapter 3.')
                page.clock.run_for(12 * 60000)
                expect(card).to_contain_text('수업 중')
                expect(card.get_by_role('link', name='수업 입장')).to_have_attribute('href', 'https://meet.google.com/abc-defg-hij')
                start = card.get_by_role('button', name='일지 바로 쓰기')
                start.focus()
                page.clock.run_for(60000)
                expect(start).to_be_focused()
                for width in (320, 390, 560, 1440):
                    page.set_viewport_size(dict(width=width, height=900))
                    page.wait_for_function('() => document.documentElement.scrollWidth <= innerWidth + 1')
                    self.assertGreaterEqual(start.bounding_box()['height'], 48)
                    self.assertLess(start.bounding_box()['y'] + start.bounding_box()['height'], 900)
                    if os.environ.get('NOTE_SHOTS'):
                        page.screenshot(path='/tmp/live-%s.png' % width)
                start.click()
                form = page.locator('#inlineNoteForm')
                expect(form.locator('.rich-editor')).to_be_focused()
                expect(page.locator('#adminAllNotesPage')).to_have_class(re.compile('note-editor-focus'))
                self.assertEqual(form.locator('[name=hw_previous]').input_value(), 'Read chapter 3.')
                page.keyboard.type('Started right away')
                expect(form.locator('.rich-editor')).to_have_text('Started right away')
                self.assertTrue(form.locator('.rich-editor').evaluate("e => e.getBoundingClientRect().top < innerHeight / 2"))
                if os.environ.get('NOTE_SHOTS'):
                    page.screenshot(path='/tmp/live-note.png')
                # A lesson whose note is still missing stays available after it ends, then clears.
                result = page.evaluate("""rows => {
                    const at = t => seoulLessonMillis('2025-05-16', t);
                    const pick = (t, written) => { const x = teachingLesson(rows, new Set(written || []), at(t)); return x && [x.row.id, x.state]; };
                    return [pick('13:49'), pick('13:50'), pick('14:00'), pick('14:49'), pick('14:50'), pick('14:50', ['one:now']), pick('15:10'), pick('15:20'), pick('16:41')];
                }""", lessons)
                self.assertEqual(result, [None, ['now', 'soon'], ['now', 'live'], ['now', 'live'], ['now', 'ended'], None,
                                          ['later', 'soon'], ['later', 'live'], None])
                self.assertEqual(errors, [])
            finally:
                browser.close()

    def test_previous_homework_leads_the_note_and_fills_itself(self):
        from datetime import datetime, timezone, timedelta
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        html = load_studio_page()
        people = [dict(id='one', name='Example One', enrollment_status='active')]
        lessons = [dict(id=ident, student_id='one', name='one', date=day, start='14:00', end='14:50', duration=50,
                        amount=1, status='paid', focus='Daily conversation')
                   for ident, day in (('past', '2025-05-09'), ('next', '2025-05-16'))]
        homework = dict(id='n-past', kind='note', owner='one', booking='past', title='', text='x',
                        hw_today='Read chapter 3.', lesson_date='2025-05-09', created=2000)
        draft = dict(title='T', text='Warm up', hw_previous='', hw_today='', rich='')
        def saved(created):
            return dict(id='n-next', kind='note', owner='one', booking='next', title='T', text='Plan', hw_previous='',
                        hw_today='', lesson_date='2025-05-16', created=created)
        # name, clock, extra notes, draft save time, expected homework
        cases = [('new note', (16, 15, 0), [], None, 'Read chapter 3.'),
                 ('earlier lesson still running', (9, 14, 40), [], None, 'Read chapter 3.'),
                 ('draft saved before the homework', (16, 15, 0), [], 1000, 'Read chapter 3.'),
                 ('homework cleared in the draft', (16, 15, 0), [], 3000, ''),
                 ('note saved before the homework', (16, 15, 0), [saved(1000)], None, 'Read chapter 3.'),
                 ('homework cleared in the note', (16, 15, 0), [saved(3000)], None, '')]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                for name, now, extra, drafted, expected in cases:
                    with self.subTest(name):
                        def serve(route):
                            path = urlsplit(route.request.url).path
                            if route.request.resource_type == 'document':
                                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
                            if path == '/api/student/me':
                                return route.fulfill(json=dict(student=None, teacher=True))
                            if path == '/api/studio/workspace':
                                return route.fulfill(json=dict(items=[homework, *extra], students=people))
                            if path == '/api/admin/lesson-note-draft':
                                return route.fulfill(json=dict(version=1, draft=draft, history=[dict(id=1, updated=drafted)])
                                                     if drafted else dict(version=0, draft=None, history=[]))
                            if path.startswith('/api/'):
                                return route.fulfill(json=dict(items=[], students=people, records=lessons, bookings=lessons, slots=[], voices=[]))
                            return route.abort()

                        page = browser.new_page(viewport=dict(width=1440, height=900), service_workers='block')
                        page.clock.install(time=datetime(2025, 5, *now, tzinfo=timezone(timedelta(hours=9))))
                        page.route('**/*', serve)
                        page.goto('https://studio.test/?page=teacher')
                        page.wait_for_function("typeof openCalendarNote==='function' && admin")
                        page.evaluate('row => openCalendarNote(row)', lessons[1])
                        form = page.locator('#inlineNoteForm')
                        expect(form.locator('.note-draft-panel')).to_contain_text('복원됨' if drafted else '준비됨')
                        field, section = form.locator('[name=hw_previous]'), form.locator('[data-note-details=previous]')
                        expect(field).to_have_value(expected)
                        self.assertEqual(section.evaluate('e => e.open'), bool(expected))
                        for width in (320, 390, 1440):
                            page.set_viewport_size(dict(width=width, height=900))
                            box, writing = section.bounding_box(), form.locator('.note-main-writing').bounding_box()
                            self.assertLessEqual(box['y'] + box['height'], writing['y'])
                            if expected:  # One line of homework takes one line, not an empty box.
                                self.assertLess(field.bounding_box()['height'], 60)
                            page.wait_for_function('() => document.documentElement.scrollWidth <= innerWidth + 1', timeout=6000)
                        page.close()
            finally:
                browser.close()

    def test_lesson_note_first_view_holds_both_homework_fields(self):
        from datetime import datetime, timezone, timedelta
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        html = load_studio_page()
        people = [dict(id='one', name='Example One', enrollment_status='active')]
        lessons = [dict(id=ident, student_id='one', name='one', date=day, start='14:00', end='14:50', duration=50,
                        amount=1, status='paid', focus='Daily conversation')
                   for ident, day in (('past', '2025-05-09'), ('next', '2025-05-16'))]
        note = dict(id='n-past', kind='note', owner='one', booking='past', title='Food', text='We talked about food.',
                    hw_today='Read chapter 3.', lesson_date='2025-05-09', created=2000)

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if path == '/api/student/me':
                return route.fulfill(json=dict(student=None, teacher=True))
            if path == '/api/studio/workspace':
                return route.fulfill(json=dict(items=[note], students=people))
            if path == '/api/admin/lesson-note-draft':
                return route.fulfill(json=dict(version=1, draft=None, history=[]))
            if path.startswith('/api/'):
                return route.fulfill(json=dict(items=[], students=people, records=lessons, bookings=lessons, slots=[], voices=[]))
            return route.abort()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                for width, height in ((1440, 900), (390, 844), (320, 844)):
                    with self.subTest(width=width):
                        page = browser.new_page(viewport=dict(width=width, height=height), service_workers='block')
                        page.clock.install(time=datetime(2025, 5, 16, 15, 0, tzinfo=timezone(timedelta(hours=9))))
                        page.route('**/*', serve)
                        page.goto('https://studio.test/?page=teacher')
                        page.wait_for_function("typeof openCalendarNote==='function' && admin")
                        page.evaluate('row => openCalendarNote(row)', lessons[1])
                        form = page.locator('#inlineNoteForm')
                        actions, panel = form.locator('.lesson-note-actions'), form.locator('.lesson-note-actions .note-draft-panel')
                        expect(panel).to_contain_text('준비됨')
                        # Both homework fields and the writing area are in view without scrolling.
                        self.assertEqual(page.evaluate('scrollY'), 0)
                        if width >= 390:
                            today = form.locator('[name=hw_today]').bounding_box()
                            self.assertLessEqual(today['y'] + today['height'], actions.bounding_box()['y'] + 1)
                            self.assertLess(form.locator('[data-note-details=previous]').bounding_box()['height'], 115)
                        # The previous lesson opens from the heading row and does not fold the homework.
                        opener = form.locator('.previous-lesson-context>summary')
                        title = form.locator('[data-note-details=previous]>summary').bounding_box()
                        if width >= 390:
                            self.assertAlmostEqual(opener.bounding_box()['y'], title['y'], delta=2)
                            words = form.locator('[data-note-details=previous]>summary').evaluate(
                                'e => { const r = document.createRange(); r.selectNodeContents(e); return r.getBoundingClientRect().right; }')
                            self.assertLessEqual(words, opener.bounding_box()['x'])
                        else:
                            field = form.locator('[name=hw_previous]').bounding_box()
                            self.assertGreaterEqual(opener.bounding_box()['y'], field['y'] + field['height'])
                        self.assertGreaterEqual(opener.bounding_box()['height'], 44)
                        expect(opener).to_have_attribute('aria-label', 'Previous lesson · 2025-05-09')
                        opener.click()
                        expect(form.locator('.lesson-context-copy')).to_contain_text('We talked about food.')
                        expect(form.locator('[name=hw_previous]')).to_be_visible()
                        opener.click()
                        # Phones show one row of everyday tools; Aa opens the rest.
                        bar, more = form.locator('.note-writing-toolbar'), form.locator('.note-more-tools')
                        if width < 660:
                            self.assertLess(bar.bounding_box()['height'], 60)
                            expect(bar.get_by_label('글꼴')).to_be_hidden()
                            for label in ('Undo', '굵게', '형광펜 색상', 'Bulleted list'):
                                expect(bar.get_by_label(label, exact=True).first).to_be_visible()
                            more.click()
                        else:
                            expect(more).to_be_hidden()
                        for label in ('글꼴', '글씨 크기', '화면 확대', 'Redo'):
                            expect(bar.get_by_label(label, exact=True)).to_be_visible()
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width)
                        if width < 660:
                            more.click()
                            expect(bar.get_by_label('글꼴')).to_be_hidden()
                        # Save is the one filled button, and every file choice shares one section.
                        expect(form.locator('button.primary:visible')).to_have_count(1)
                        materials = form.locator('[data-note-details=materials]')
                        for name in ('새 자료 올리기', '자료실에서 선택'):
                            expect(materials.get_by_role('button', name=name)).to_be_visible()
                        expect(materials.locator('[name=attachment]')).to_be_visible()
                        # Writing grows the editor, and the draft saves by itself.
                        editor = form.locator('.rich-editor')
                        before = editor.bounding_box()['height']
                        editor.fill('\n'.join('Line %s' % n for n in range(20)))
                        self.assertGreater(editor.bounding_box()['height'], before + 100)
                        page.clock.run_for(2500)
                        expect(panel).to_contain_text('초안 저장됨 · 학생에게는 아직 안 보임')
                        # Automatic saving stays out of sight; a failure and its retry still show.
                        status = panel.locator(':scope > span')
                        expect(status).to_be_hidden()
                        if os.environ.get('NOTES_SHOTS'):
                            page.screenshot(path=os.environ['NOTES_SHOTS'] + '/lesson-%s.png' % width)
                        page.route('**/api/admin/lesson-note-draft', lambda r: r.fulfill(status=500, json=dict(error='test')))
                        editor.press_sequentially(' More')
                        expect(status).to_have_text('저장 중…')
                        expect(status).to_be_hidden()
                        page.clock.run_for(2500)
                        expect(status).to_contain_text('저장 실패')
                        expect(status).to_be_visible()
                        expect(panel.get_by_role('button', name='다시 저장')).to_be_visible()
                        page.close()
            finally:
                browser.close()

    def test_student_note_version_is_separate_marked_and_resizable(self):
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        html = load_studio_page()
        lesson = dict(id='lesson', student_id='learner', date='2025-05-16', start='14:00', end='14:50', duration=50,
                      amount=1, status='paid', focus='Daily conversation', pass_order='order')
        note = dict(id='note', owner='learner', kind='note', booking='lesson', title='', lesson_date='2025-05-16',
                    text='I goed to school yesterday.\nLarge words',
                    rich='<div>I goed to school yesterday.</div><div><font style="font-size: 32px">Large words</font></div>')
        writes, items = [], [note]

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if path == '/api/student/me':
                return route.fulfill(json=dict(student=dict(id='learner', name='Example')))
            if path == '/api/studio/workspace':
                return route.fulfill(json=dict(items=items, students=[]))
            if path == '/api/student/history':
                return route.fulfill(json=dict(records=[lesson], events=[]))
            if path == '/api/studio/action':
                writes.append(route.request.post_data_json)
                return route.fulfill(json=dict(ok=True))
            if path.startswith('/api/'):
                return route.fulfill(json=dict(items=[], records=[], slots=[], voices=[]))
            return route.abort()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport=dict(width=390, height=844), service_workers='block')
                page.set_default_timeout(6000)
                errors = []
                page.on('pageerror', lambda exc: errors.append(str(exc)))
                page.route('**/*', serve)
                def open_note():
                    page.goto('https://studio.test/?page=my-lessons&tab=lessons')
                    page.locator('.lesson-note-link').first.click()
                    expect(page.locator('#lessonNoteBody .lesson-note-main').first).to_be_visible()
                open_note()
                body = page.locator('#lessonNoteBody')
                original = body.locator('.extra-item > .extra-text .lesson-note-main')
                # The size control needs no homework or open player, and hand-sized words keep their proportion.
                size = body.get_by_label('수업 일지 글자 크기')
                expect(size).to_be_visible()
                expect(original).to_have_css('font-size', '18px')
                expect(original.locator('font')).to_have_css('font-size', '36px')
                size.select_option('32')
                expect(original).to_have_css('font-size', '32px')
                expect(original.locator('font')).to_have_css('font-size', '64px')
                size.select_option('16')
                expect(original.locator('font')).to_have_css('font-size', '32px')

                section = body.locator('.student-lesson-edit')
                section.get_by_role('button', name='일지 수정하기').click()
                field = section.locator('textarea[name=text]')
                expect(field).to_have_value(note['text'])
                field.fill('I went to school with friends yesterday.\nLarge words')
                section.get_by_role('button', name='내 수정본 저장').click()
                expect(section.locator('del')).to_have_text(['뺀 부분', 'goed'])
                expect(section.locator('ins')).to_have_text(['추가한 부분', 'went', ' with friends'])
                expect(original).to_contain_text('I goed to school yesterday.')
                self.assertEqual(writes[0]['action'], 'student_lesson_note_edit')
                self.assertNotIn('goed', writes[0]['text'])
                for width in (320, 390, 1280):
                    page.set_viewport_size(dict(width=width, height=844))
                    page.wait_for_function('() => document.documentElement.scrollWidth <= innerWidth + 1')
                    if os.environ.get('NOTE_SHOTS'):
                        page.screenshot(path='/tmp/ver-%s.png' % width, full_page=True)
                section.get_by_role('button', name='수정본만').click()
                expect(section.locator('ins, del')).to_have_count(0)
                expect(section.locator('.lesson-note-main')).to_contain_text('I went to school with friends yesterday.')

                # A later change to the original is announced, not shown as the student's own change.
                items[:] = [dict(note, text='Rewritten original.', rich=None),
                            dict(id='edit', kind='student_lesson_note_edit', owner='learner', note_id='note', text='I went to school yesterday.',
                                 hw_previous='', hw_today='', updated=1747375200, base=dict(text='I goed to school yesterday.', hw_previous='', hw_today=''))]
                open_note()
                expect(section).to_contain_text('원본이 바뀌었어요')
                expect(section.locator('del')).to_have_text(['뺀 부분', 'goed'])
                expect(section.locator('ins')).to_have_text(['추가한 부분', 'went'])
                self.assertEqual(errors, [])
            finally:
                browser.close()

    def test_teacher_note_typing_clipboard_and_material_upload(self):
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        html = load_studio_page()
        person = dict(id='learner', name='Example', enrollment_status='active')
        lesson = dict(id='lesson', student_id='learner', name='Example', date='2025-05-16', start='14:00', end='14:50',
                      duration=50, amount=47500, status='paid', focus='Daily conversation')
        note = dict(id='note', owner='learner', kind='note', booking='lesson', title='', text='Start', lesson_date='2025-05-16',
                    student_name='Example')
        writes, uploads, assign_status = [], [], [200]

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if path == '/api/student/me':
                return route.fulfill(json=dict(student=None, teacher=True))
            if path == '/api/studio/workspace':
                return route.fulfill(json=dict(items=[note], students=[person]))
            if path == '/api/admin/attachment-file':
                uploads.append(route.request.post_data_json['name'])
                return route.fulfill(json=dict(id='%032x' % len(uploads), name=uploads[-1]))
            if path == '/api/admin/material-library' and route.request.method == 'POST':
                data = route.request.post_data_json
                writes.append(data)
                if data['action'] == 'save':
                    return route.fulfill(json=dict(id='material-1'))
                return route.fulfill(status=assign_status[0], json=dict(assigned=1, error='Temporary failure'))
            if path.startswith('/api/'):
                return route.fulfill(json=dict(items=[], students=[person], records=[lesson], bookings=[lesson], slots=[], voices=[]))
            return route.abort()

        paste = """(e, [html, text, image]) => {
            const data = new DataTransfer();
            if (html) data.setData('text/html', html);
            if (text) data.setData('text/plain', text);
            if (image) data.items.add(new File([new Uint8Array(8)], 'copied.png', {type: 'image/png'}));
            e.replaceChildren(); e.focus();
            e.dispatchEvent(new ClipboardEvent('paste', {clipboardData: data, bubbles: true, cancelable: true}));
        }"""
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                context = browser.new_context(viewport=dict(width=1440, height=900), service_workers='block',
                                              permissions=['clipboard-read', 'clipboard-write'])
                page = context.new_page()
                page.set_default_timeout(6000)
                errors = []
                page.on('pageerror', lambda exc: errors.append(str(exc)))
                page.route('**/*', serve)
                page.goto('https://studio.test/?page=teacher-lesson-notes')
                expect(page.locator('#teacherNotesPage')).to_be_visible()
                page.evaluate("openAllStudentNotes('learner', false, 'lesson')")
                form = page.locator('#inlineNoteForm')
                editor = form.locator('.rich-editor')
                expect(editor).to_have_text('Start')

                # Every new line stays above the sticky save bar or the bottom of a short, keyboard-sized view.
                for width, height in ((1440, 900), (1024, 700), (560, 900), (390, 480)):
                    with self.subTest(width=width, height=height):
                        page.set_viewport_size(dict(width=width, height=height))
                        editor.evaluate('e => { e.replaceChildren(); e.focus(); }')
                        for _ in range(30):
                            page.keyboard.type('line')
                            page.keyboard.press('Enter')
                        page.keyboard.type('last')
                        page.evaluate("new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
                        caret, limit = page.evaluate("""() => {
                            const range = getSelection().getRangeAt(0), bar = document.querySelector('#inlineNoteForm .lesson-note-actions');
                            return [range.startContainer.parentElement.getBoundingClientRect().bottom,
                                    getComputedStyle(bar).position === 'sticky' ? bar.getBoundingClientRect().top : innerHeight];
                        }""")
                        self.assertLessEqual(caret, limit)

                page.set_viewport_size(dict(width=1440, height=900))
                for name, content, expected in (
                        ('office text with a picture', ['<p>Word text</p>', 'Word text', True], 'Word text'),
                        ('plain lines', [None, 'one\ntwo', False], 'one\ntwo'),
                        ('table cells', ['<table><tr><td>one</td><td>two</td></tr><tr><td>three</td><td>four</td></tr></table>', 'x', False], 'one\ttwo\nthree\tfour'),
                        ('source newlines', ['<html><body>\n<!--StartFragment--><div>one</div>\n\n<div>two</div>\n<!--EndFragment--></body></html>', 'x', False], 'one\ntwo'),
                        ('kept line breaks', ['<span style="white-space: pre-wrap">one\ntwo</span>', 'x', False], 'one\ntwo')):
                    with self.subTest(paste=name):
                        editor.evaluate(paste, content)
                        self.assertEqual(editor.inner_text().strip(), expected)
                        expect(editor.locator('img')).to_have_count(0)
                editor.evaluate(paste, [None, None, True])
                expect(editor.locator('img')).to_have_count(1)

                # Copy and paste use the keyboard or the device menu; the toolbar has no buttons for them.
                for name in ('복사', '붙여넣기'):
                    expect(form.get_by_role('button', name=name, exact=True)).to_have_count(0)
                editor.evaluate("e => { e.innerHTML = '<div><b>Bold</b> line</div><div>Second</div>'; e.focus(); getSelection().selectAllChildren(e); }")
                page.keyboard.press('ControlOrMeta+c')
                editor.evaluate("e => { e.replaceChildren(); e.focus(); }")
                page.keyboard.press('ControlOrMeta+v')
                expect(editor).to_contain_text('Second')
                self.assertEqual(editor.inner_text().strip(), 'Bold line\nSecond')
                self.assertTrue(editor.evaluate("""e => {
                    const text = document.createTreeWalker(e, NodeFilter.SHOW_TEXT).nextNode();
                    return text.data.startsWith('Bold') && Number(getComputedStyle(text.parentElement).fontWeight) >= 600;
                }"""))

                # Long plain text arrives in one step. One update per line took seconds.
                plain = """(e, [before, text]) => {
                    e.innerHTML = before; e.focus();
                    const node = e.querySelector('b')?.firstChild || e;
                    getSelection().collapse(node, node === e ? 0 : 2);
                    let updates = 0;
                    const count = () => updates++;
                    e.addEventListener('input', count);
                    const data = new DataTransfer(); data.setData('text/plain', text);
                    e.dispatchEvent(new ClipboardEvent('paste', {clipboardData: data, bubbles: true, cancelable: true}));
                    e.removeEventListener('input', count);
                    return updates;
                }"""
                blocks = lambda: editor.evaluate('e => [...e.children].map(line => line.textContent)')
                lines = [f'Line {n}  <b>& kept</b>' for n in range(150)]
                lines[3] = ''
                self.assertLessEqual(editor.evaluate(plain, ['', '\r\n'.join(lines)]), 2)
                self.assertEqual(blocks(), lines)
                expect(editor.locator('b')).to_have_count(0)
                editor.evaluate(plain, ['<div>x <b>bold</b> y</div>', 'one\n\n  two\nthree'])
                self.assertEqual(blocks(), ['x boone', '', '  two', 'threeld y'])
                self.assertEqual(''.join(editor.locator('b').all_inner_texts()).split(), ['boone', 'twothreeld'])
                page.keyboard.press('ControlOrMeta+z')
                self.assertEqual(editor.inner_text().strip(), 'x bold y')
                editor.fill('Second')

                materials = form.locator('[data-note-details=materials]')
                materials.evaluate('e => e.open = true')
                picker, share = materials.get_by_label('새 수업 자료 파일'), materials.get_by_role('checkbox')
                file = dict(name='Unit 57.pdf', mimeType='application/pdf', buffer=b'%PDF-1.4')
                expect(share).to_be_checked()
                picker.set_input_files(file)
                expect(materials.get_by_role('status').last).to_contain_text('학생의 수업 자료에서 바로')
                expect(materials.get_by_role('status').last).not_to_contain_text('이전 파일')
                if os.environ.get('NOTE_SHOTS'):
                    page.set_viewport_size(dict(width=560, height=1000))
                    materials.scroll_into_view_if_needed()
                    page.screenshot(path='/tmp/up-ok.png')
                    page.set_viewport_size(dict(width=1440, height=900))
                self.assertEqual([w['action'] for w in writes], ['save', 'assign'])
                self.assertEqual((writes[0]['title'], writes[0]['attachment_files'], uploads), ('Unit 57', ['%032x' % 1], ['Unit 57.pdf']))
                self.assertEqual((writes[1]['ids'], writes[1]['owners'], writes[1]['lesson_id']), (['material-1'], ['learner'], 'lesson'))
                self.assertEqual(form.locator('[name=library_material_id]').input_value(), 'material-1')
                self.assertEqual(form.locator('[name=teaching_materials]').input_value(), 'Unit 57')
                expect(editor).to_contain_text('Second')

                share.uncheck()
                picker.set_input_files([file, dict(file, name='Unit 58.pdf')])
                expect(materials.locator('[data-note-library-status]')).to_have_text('Selected: Unit 57.pdf 외 1개')
                expect(materials.get_by_role('status').last).to_contain_text('일지를 저장하면')
                self.assertEqual([(w['action'], w['title'], len(w['attachment_files'])) for w in writes[2:]], [('save', 'Unit 57 외 1개', 2)])
                share.check()
                assign_status[0] = 500
                picker.set_input_files(file)
                expect(materials.get_by_role('status').last).to_contain_text('학생에게 보내지 못했어요')
                for width in (320, 390, 560, 1440):
                    page.set_viewport_size(dict(width=width, height=900))
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'), width + 1)
                    if os.environ.get('NOTE_SHOTS'):
                        materials.scroll_into_view_if_needed()
                        page.screenshot(path='/tmp/up-%s.png' % width)
                self.assertEqual(errors, [])
            finally:
                browser.close()

    def test_teacher_workspace_dropdown_preserves_content_position_and_desktop_rail(self):
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        html = load_studio_page()

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if path == '/api/student/me':
                return route.fulfill(json=dict(student=None, teacher=True))
            if path == '/api/admin/workspace-attention':
                return route.fulfill(json=dict(notes=125, messages=105, topics=0))
            if path.startswith('/api/'):
                return route.fulfill(json=dict(items=[], students=[], records=[], slots=[], voices=[]))
            return route.abort()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport=dict(width=1440, height=900), service_workers='block')
                page.route('**/*', serve)
                page.goto('https://studio.test/?page=teacher-lesson-notes')
                trigger = page.locator('.teacher-workspace-nav-details > summary')
                panel = page.locator('.teacher-workspace-nav-items')
                expect(panel).to_be_visible()
                expect(panel.locator('button > [data-action-icon]')).to_have_count(9)
                expect(panel.locator('[data-nav-view=content]')).to_have_text('Content')
                expect(panel.locator('[data-nav-view=search]')).to_have_text('Search')
                expect(panel.locator('[data-nav-view=teacherNotesPage] .teacher-task-count')).to_have_text('99+')
                expect(page.locator('#teacherWorkspaceSideNav')).to_have_css('position', 'fixed')
                # Without room for the rail, the site menu holds the same places (test_browser_time_blocks.py).
                for width, height in ((1349, 900), (390, 844), (320, 740), (844, 390)):
                    page.set_viewport_size(dict(width=width, height=height))
                    expect(page.locator('#teacherWorkspaceSideNav')).to_be_hidden()
                    page.locator('#studioHeaderMenuToggle').click()
                    menu = page.locator('#studioHeaderNav > .studio-adaptive-menu')
                    expect(menu.locator('[data-workspace-item=teacherNotesPage] .teacher-task-count')).to_have_text('99+')
                    self.assertTrue(menu.evaluate('''e => e.scrollWidth <= e.clientWidth + 1
                        && [...e.querySelectorAll('button')].every(b => b.scrollWidth <= b.clientWidth + 1)'''), width)
                    page.keyboard.press('Escape')
                    expect(menu).to_be_hidden()
                page.set_viewport_size(dict(width=1350, height=900))
                expect(panel).to_be_visible()
                expect(panel).to_have_css('position', 'static')
                trigger.click()
                expect(panel).to_be_hidden()
            finally:
                browser.close()

    def test_teacher_pages_share_the_space_beside_the_right_rail(self):
        """Every teacher page centers beside the rail, whether it is open or folded."""
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        html = load_studio_page()
        notes = [dict(kind='note', id='n%d' % i, owner='test', booking='b%d' % i, historical=True,
                      title='Sample lesson %d' % i, text='Travel notes', lesson_date='2026-12-%02d' % (i + 1),
                      lesson_start='12:00') for i in range(12)]
        workspace = dict(students=[dict(id='test', name='김샘플', public_id='Sample', created=1700000000)],
                         adjustments=[], items=notes)

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if path == '/api/student/me':
                return route.fulfill(json=dict(student=None, teacher=True))
            if path == '/api/studio/workspace':
                return route.fulfill(json=workspace)
            if path.startswith('/api/'):
                return route.fulfill(json=dict(items=[], students=[], records=[], slots=[], voices=[], rows=[],
                                               orders=[], messages=[], threads=[], bookings=[]))
            return route.abort()

        openers = dict(adminAllNotesPage="openAllStudentNotes('test')", adminMaterialsPage="openTeacherMaterials('test')")
        geometry = """id => {
            const box = e => { const r = e.getBoundingClientRect(); return {left: r.left, right: r.right}; };
            const rail = document.querySelector('#teacherWorkspaceSideNav'), root = document.documentElement;
            const railBox = rail.getBoundingClientRect(), section = document.getElementById(id);
            const covered = [...section.querySelectorAll('*'), ...document.querySelectorAll('footer *')].filter(e => {
                const r = e.getBoundingClientRect();
                return r.width && r.height && e.offsetParent && r.right > railBox.left + 1 && r.bottom > railBox.top;
            }).map(e => e.id || e.className);
            return {rail: box(rail), section: box(section), covered, width: root.clientWidth, scroll: root.scrollWidth,
                    edge: document.body.getBoundingClientRect().right,
                    logo: box(document.querySelector('#homeNav')), menu: box(document.querySelector('#studioHeaderMenuToggle'))};
        }"""
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport=dict(width=1654, height=720), service_workers='block')
                page.route('**/*', serve)
                page.goto('https://studio.test/?page=teacher-lesson-notes')
                summary = page.locator('.teacher-workspace-nav-details > summary')
                expect(summary).to_be_visible()

                def settle():
                    # The header refits and the fold state is stored in the frames after a change.
                    page.evaluate("""async()=>{for(let i=0;i<4;i++)await new Promise(requestAnimationFrame);
                        await new Promise(r=>setTimeout(r));}""")

                for view in ('teacher', 'extras', 'teacherNotesPage', 'adminAllNotesPage', 'teacherLibraryPage',
                             'adminMaterialsPage', 'teacherMessagesPage', 'teacherProfile', 'accountingPage'):
                    page.set_viewport_size(dict(width=1654, height=720))
                    page.evaluate(openers.get(view, "view('%s')" % view))
                    expect(page.locator('#' + view)).to_be_visible()
                    for width in (1654, 1350):
                        page.set_viewport_size(dict(width=width, height=720))
                        settle()
                        rights = []
                        for opened in (True, False):
                            with self.subTest(view=view, width=width, opened=opened):
                                expect(page.locator('.teacher-workspace-nav-items')).to_be_visible(visible=opened)
                                box = page.evaluate(geometry, view)
                                rights.append(box['section']['right'])
                                self.assertEqual(box['covered'], [])
                                self.assertLessEqual(box['scroll'], box['width'])
                                self.assertAlmostEqual(box['rail']['right'], box['edge'] - 16, delta=1)
                                self.assertAlmostEqual(box['logo']['left'], 12, delta=1)
                                self.assertAlmostEqual(box['menu']['right'], box['rail']['right'], delta=1)
                                # Equal margins on both sides of the space left of the rail.
                                self.assertAlmostEqual(box['section']['left'],
                                                       box['rail']['left'] - box['section']['right'], delta=1)
                                self.assertGreaterEqual(summary.bounding_box()['height'], 44)
                            summary.click()
                            settle()
                        # Folding returns the rail's width to the page.
                        self.assertGreater(rights[1], rights[0])
                    for width in (1349, 768, 320):
                        with self.subTest(view=view, width=width):
                            page.set_viewport_size(dict(width=width, height=800))
                            settle()
                            box = page.evaluate(geometry, view)
                            self.assertLessEqual(box['scroll'], box['width'])
                            expect(page.locator('#teacherWorkspaceSideNav')).to_be_hidden()
                    if view == 'adminAllNotesPage':
                        for width in (1654, 1024, 390):
                            page.set_viewport_size(dict(width=width, height=720))
                            search = page.locator('#adminAllNotesSearch')
                            self.assertTrue(search.evaluate("""e => {
                                const style = getComputedStyle(e), ink = document.createElement('canvas').getContext('2d');
                                ink.font = style.font;
                                return ink.measureText(e.placeholder).width <=
                                    e.clientWidth - parseFloat(style.paddingLeft) - parseFloat(style.paddingRight);
                            }"""), width)
                        # The writer hides the rail, so the page takes the whole window again.
                        page.set_viewport_size(dict(width=1654, height=720))
                        page.evaluate("document.querySelector('#adminAllNotesPage').classList.add('note-writing-active','note-nav-collapsed')")
                        expect(page.locator('#teacherWorkspaceSideNav')).to_be_hidden()
                        self.assertEqual(page.locator('#studioMain').evaluate('e=>e.offsetWidth'),
                                         page.evaluate('document.body.offsetWidth'))
                        page.evaluate("document.querySelector('#adminAllNotesPage').classList.remove('note-writing-active','note-nav-collapsed')")
            finally:
                browser.close()

    def test_teacher_workspace_navigation_uses_brand_fonts(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        menu = ('<body class="teacher-workspace teacher-compact-workspace">'
                '<aside id="teacherWorkspaceSideNav" class="teacher-workspace-nav">'
                '<details class="teacher-workspace-nav-details" open><summary>Teacher Workspace</summary>'
                '<nav class="teacher-workspace-nav-items">'
                '<button class="secondary" aria-current="page">수강생</button>'
                '<button class="secondary">Lesson Notes</button>'
                '<button class="secondary">Lesson Materials</button>'
                '</nav></details></aside><main id="studioMain" class="wrap">'
                '<button id="outsideNav" class="secondary">Other action</button></main></body>')
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page()
                for width in (1440, 390):
                    page.set_viewport_size({'width': width, 'height': 900})
                    page.set_content(styles + menu)
                    for item in page.locator('#teacherWorkspaceSideNav :is(summary,button)').all():
                        fonts = item.evaluate('e=>getComputedStyle(e).fontFamily')
                        self.assertIn('Studio Georgia Latin', fonts)
                        self.assertIn('Gowun Dodum', fonts)
                        self.assertEqual(item.evaluate('e=>getComputedStyle(e).fontWeight'),'400')
                        self.assertEqual(item.evaluate('e=>getComputedStyle(e).fontSynthesis'),'none')
                    outside = page.locator('#outsideNav').evaluate('e=>getComputedStyle(e).fontFamily')
                    self.assertIn('Studio Georgia Latin', outside)  # Every button shares the menu's type.
                    selected = page.locator('#teacherWorkspaceSideNav [aria-current=page]')
                    self.assertEqual(selected.evaluate('e=>getComputedStyle(e).backgroundColor'), 'rgb(238, 232, 245)')
            finally:
                browser.close()

    def test_material_library_assignment_switches_screen_and_returns_after_success(self):
        shell=(ROOT/'static/index.html').read_text()
        styles=''.join((ROOT/path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',shell))
        source=(ROOT/'frontend/js/teacher-workspace.js').read_text()
        library=source[source.index('function mountTeacherLibrary('):source.index('function setNoteLibrarySelection(')]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                for width in (1100,390,320):
                    with self.subTest(width=width):
                        page=browser.new_page(viewport={'width':width,'height':840})
                        page.set_content(styles+'<main class="wrap" id="studioMain"><section class="teacher-library" id="teacherLibraryPage"></section></main>')
                        page.add_script_tag(content="""
                            let activeLibrary;const qaIdentity=()=> 'teacher',local=false,config={},materialPageOwner='different';
                            """ + UI_CONTROLS + """

                            const workspace=async()=>({students:[{id:'student',name:'Sample student'},{id:'other',name:'Another student'}]});
                            const matchesSearch=(q,s)=>s.toLowerCase().includes(q.toLowerCase()),classroomAlias=s=>s.name;
                            const isDirectoryAccount=()=>true,enrollmentStatus=()=>'active',compareStudentNames=()=>0;
                            let attempts=0;
                            async function api(path,data){if(data?.action==='assign'){attempts++;if(attempts===1)throw Error('Request failed');return {assigned:1}}return {page:1,pages:1,items:[{id:'material',title:'Sample material with a long title',filename:'sample.pdf'}]}}
                        """+library+"mountTeacherLibrary(document.querySelector(\'#teacherLibraryPage\'))")
                        expect(page.locator('.teacher-library-row')).to_be_visible()
                        expect(page.locator('.teacher-library-actions')).not_to_be_visible()
                        check=page.locator('.teacher-library-row input')
                        self.assertLessEqual(check.bounding_box()['width'],20)
                        self.assertGreater(page.locator('.teacher-library-row button').bounding_box()['width'],130)
                        check.check()
                        page.get_by_role('button',name='Assign selected (1)').click()
                        expect(page.locator('.teacher-library-layout')).not_to_be_visible()
                        expect(page.locator('.teacher-library-toolbar')).not_to_be_visible()
                        expect(page.locator('.teacher-library-assignment')).to_be_visible()
                        expect(page.locator('#teacherLibraryPage h2')).to_have_text('Assign materials')
                        page.get_by_label('Sample student',exact=True).check()
                        page.locator('.teacher-library-assignment input[type=search]').fill('Another')
                        expect(page.get_by_label('Sample student',exact=True)).to_be_visible()
                        expect(page.get_by_label('Sample student',exact=True)).to_be_checked()
                        expect(page.get_by_label('Another student',exact=True)).not_to_be_checked()
                        page.get_by_role('button',name='Assign to 1 student',exact=True).click()
                        expect(page.locator('#teacherLibraryPage .teacher-library-body>.message')).to_have_text('Request failed')
                        expect(page.get_by_label('Sample student',exact=True)).to_be_checked()
                        page.get_by_role('button',name='Assign to 1 student',exact=True).click()
                        expect(page.locator('.teacher-library-assignment')).not_to_be_visible()
                        expect(page.locator('.teacher-library-layout')).to_be_visible()
                        expect(page.locator('#teacherLibraryPage h2')).to_have_text('Lesson Materials')
                        expect(page.locator('#teacherLibraryPage .teacher-library-body>.message')).to_have_text('1 material assigned.')
                        expect(check).not_to_be_checked()
                        expect(page.locator('.teacher-library-actions')).not_to_be_visible()
                        self.assertTrue(page.locator('#teacherLibraryPage').evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                        page.close()
            finally:
                browser.close()

    def test_invoice_request_updates_open_teacher_bell_and_opens_member_payments(self):
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        html = load_studio_page()
        student = dict(id='member', name='Sample', enrollment_status='active')
        notices, reads = [], []

        def serve(route):
            url = urlsplit(route.request.url)
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if url.path == '/api/student/me':
                return route.fulfill(json=dict(student=None if teacher else student, teacher=teacher))
            if url.path == '/api/studio/notification-center':
                revision = str(len(notices))
                if route.request.method == 'GET':
                    reads.append(url.query)
                    if url.query == 'revision=1':
                        return route.fulfill(json=dict(revision=revision))
                else:
                    for notice in notices:
                        if notice['id'] in route.request.post_data_json['ids']:
                            notice['read'] = True
                return route.fulfill(json=dict(items=notices, unread=sum(not r['read'] for r in notices),
                                               revision=revision if teacher else None))
            if url.path == '/api/admin/accounting/student':
                return route.fulfill(json=dict(entries=[], payments=[], excluded_payments=[]))
            if url.path.startswith('/api/'):
                return route.fulfill(json=dict(items=[], records=[], slots=[], orders=[], voices=[], students=[student], adjustments=[], events=[]))
            return route.abort()

        with sync_playwright() as p, p.chromium.launch(headless=True) as browser:
            for teacher in (False, True):
                page = browser.new_page(service_workers='block')
                page.route('**/*', serve)
                page.clock.install(time='2026-12-21T04:00:00Z')
                page.clock.pause_at('2026-12-21T04:01:00Z')
                page.goto('https://studio.test/?page=' + ('admin' if teacher else 'passes'))
                bell = page.locator('#siteNoticeBell')
                expect(bell).to_have_attribute('aria-label', '알림 · 읽지 않은 알림 0개')
                reads.clear()
                if not teacher:
                    page.clock.fast_forward(10000)
                    page.close()
                    self.assertEqual(reads, [])
                    continue
                notices.append(dict(id='teacher:purchase:invoice-request:card_mock', title='수강권 청구서 신청',
                                    detail='Sample · 50분 × 4회', created=1797825660, read=False,
                                    target='teacher_students', order_owner=student['id']))
                page.clock.fast_forward(5000)
                expect(page.locator('#siteNoticeCount')).to_be_visible()
                expect(page.locator('#siteNoticeCount')).to_have_text('1')
                with page.expect_response('**/notification-center?revision=1'):
                    page.clock.fast_forward(5000)
                page.wait_for_function('!teacherNoticeChecking')
                self.assertEqual(reads, ['revision=1', '', 'revision=1'])
                bell.click()
                page.locator('.site-notice-row', has_text='수강권 청구서 신청').click()
                expect(page.locator('#extras')).to_be_visible()
                expect(page.locator('#studentManagementName')).to_have_text(student['name'])
                expect(page.locator('#manualForm')).to_have_attribute('data-owner',student['id'])
                expect(page.locator('#extras')).to_have_attribute('data-student-management', 'payments')

    def test_header_dropdown_spacing_preserves_notification_targets(self):
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        html = load_studio_page()
        student = {'id': 'demo', 'name': 'Sample', 'enrollment_status': 'active'}
        teacher = False
        notices = [dict(id=str(i), title='수업 시작 알림', detail='20:00–20:50, 50분\n예약 내역은 홈페이지에서 확인해 주세요.', read=True,
                        created=1797731000) for i in range(100)]

        dismissed = []

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if path == '/api/student/me':
                return route.fulfill(json=dict(student=None if teacher else student, teacher=teacher))
            if path == '/api/studio/notification-center':
                payload = route.request.post_data_json or {}
                if payload.get('action') == 'dismiss':
                    dismissed.extend(payload['ids'])
                return route.fulfill(json=dict(items=[r for r in notices if r['id'] not in dismissed], unread=0))
            if path.startswith('/api/'):
                return route.fulfill(json=dict(items=[], records=[], slots=[], orders=[], voices=[]))
            return route.abort()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(service_workers='block')
                page.route('**/*', serve)
                for teacher in (False, True):
                    dismissed.clear()
                    role = 'teacher' if teacher else 'student'
                    page.goto('https://studio.test/?page=' + ('admin' if teacher else 'passes'))
                    expect(page.locator('body')).to_have_attribute('data-studio-session-role', role)
                    for width, height in ((320, 844), (390, 844), (844, 390), (1440, 900)):
                        page.set_viewport_size({'width': width, 'height': height})
                        if teacher and width == 1440:
                            # The teacher's tabs keep the same distance as the students' tabs.
                            expect(page.locator('#studioHeaderNav')).to_have_css('column-gap', '12px')
                        if teacher:
                            bell = page.locator('#siteNoticeBell').bounding_box()
                            toggle = page.locator('#studioHeaderMenuToggle').bounding_box()
                            self.assertGreaterEqual(bell['height'], 44)
                            self.assertAlmostEqual(bell['width'], bell['height'], delta=1)
                            if toggle:
                                self.assertAlmostEqual(toggle['height'], bell['height'], delta=1)
                                self.assertAlmostEqual(toggle['y'], bell['y'], delta=1)
                                self.assertLessEqual(bell['x'] + bell['width'], toggle['x'])
                        panels = [('#siteNoticeBell', '#siteNoticeDialog')]
                        if not teacher and width in (320, 1440):
                            panels.append(('#studioHeaderMenuToggle', '#studioHeaderNav .studio-adaptive-menu'))
                        if not teacher and width == 1440:
                            # On a phone the community pages are inside ☰, under the bottom menu's rules.
                            panels.append(('#studioHeaderMenuToggle', '#studioHeaderNav .studio-adaptive-menu'))
                        for trigger, panel in panels:
                            with self.subTest(role=role, width=width, panel=panel):
                                page.locator(trigger).click()
                                menu = page.locator(panel)
                                expect(menu).to_be_visible()
                                notices_open = panel == '#siteNoticeDialog'
                                expect(menu).to_have_css('padding', '4px' if notices_open else '1px')
                                expect(menu).to_have_css('gap', '6px' if notices_open else '0px')
                                self.assertTrue(menu.evaluate("""menu => {
                                    const box = menu.getBoundingClientRect();
                                    const items = [...menu.querySelectorAll('button,summary,select')].filter(b => b.offsetHeight);
                                    return box.left >= 0 && box.right <= innerWidth && menu.scrollWidth <= menu.clientWidth + 1
                                        && items.length > 0 && items.every(b => b.offsetHeight >= 44 && b.offsetWidth >= 44);
                                }"""))
                                if notices_open:
                                    expect(menu.locator('.site-notice-item')).to_have_count(6)
                                    expect(menu.locator('#siteNoticeList')).to_have_css('gap', '6px')
                                    self.assertEqual(menu.locator('#siteNoticeFilter').is_visible(), teacher)
                                    self.assertTrue(menu.evaluate("""panel => {
                                        // Rows scrolled out of the list are not on screen.
                                        const list = panel.querySelector('#siteNoticeList'), seen = list.getBoundingClientRect();
                                        const buttons = [...panel.querySelectorAll('button,select')]
                                            .filter(b => { const r = b.getBoundingClientRect();
                                                return !list.contains(b) || (r.top >= seen.top && r.bottom <= seen.bottom); })
                                            .map(b => b.getBoundingClientRect()).filter(b => b.width);
                                        return panel.getBoundingClientRect().bottom <= innerHeight &&
                                            buttons.every((a, i) => buttons.slice(i + 1).every(b =>
                                                Math.max(b.left - a.right, a.left - b.right,
                                                         b.top - a.bottom, a.top - b.bottom) >= 5.9));
                                    }"""))
                                    row = menu.locator('.site-notice-item').first
                                    expect(menu.locator('#siteNoticeTitle')).to_be_focused()
                                    expect(row.locator('.site-notice-row')).to_have_css('row-gap', '5px')
                                    expect(row.locator('.notice-title')).to_have_css('font-weight', '400')
                                    expect(row.locator('.notice-detail')).to_have_css('white-space', 'pre-line')
                                    if width == 1440:
                                        # Hover should paint the entire card only once, including the area below X.
                                        row.locator('.site-notice-row').hover()
                                        expect(row).to_have_css('background-color', 'rgb(248, 246, 251)')
                                        expect(row.locator('.site-notice-row')).to_have_css('background-color', 'rgba(0, 0, 0, 0)')
                                    for selector, size, color in (
                                        ('.notice-title', '20px', 'rgb(57, 39, 85)'),
                                        ('.notice-detail', '17px', 'rgb(64, 75, 87)'),
                                        ('.notice-time', '15px', 'rgb(96, 102, 110)'),
                                    ):
                                        expect(row.locator(selector)).to_have_css('font-size', size)
                                        expect(row.locator(selector)).to_have_css('color', color)
                                    remove = row.get_by_role('button', name='수업 시작 알림 삭제', exact=True)
                                    expect(remove).to_have_text('')
                                    expect(remove.locator('[data-action-icon="close"]')).to_be_visible()
                                    expect(menu.get_by_role('button', name='전체 삭제')).to_have_text('')
                                    expect(row.locator('time')).to_have_text(re.compile(r'12[.]20 10:43$'))
                                    self.assertTrue(row.evaluate("""card => {
                                        const box = s => card.querySelector(s).getBoundingClientRect();
                                        const frame = card.getBoundingClientRect(), title = box('.notice-title');
                                        const time = box('time'), x = box('.site-notice-icon'), body = box('.notice-detail');
                                        return title.top < time.bottom && time.top < title.bottom && time.right + 5 < x.left
                                            && x.right <= frame.right && x.top >= frame.top && x.top < time.bottom
                                            && body.top >= time.bottom - 1 && Math.abs(body.left - title.left) < 1
                                            && parseFloat(getComputedStyle(card.querySelector('.notice-detail')).fontSize) >= 17;
                                    }"""))
                                    if width == 320:
                                        page.evaluate("document.documentElement.style.fontSize = '200%'")
                                        try:
                                            self.assertTrue(row.evaluate("""r => {
                                                const title = r.querySelector('.notice-title').getBoundingClientRect();
                                                const time = r.querySelector('time').getBoundingClientRect();
                                                return title.top >= time.bottom && [...r.querySelectorAll('*'),r].every(
                                                    e => !e.clientWidth || e.scrollWidth <= e.clientWidth + 1);
                                            }"""))
                                        finally:
                                            page.evaluate("document.documentElement.style.removeProperty('font-size')")
                                    if width == 390:
                                        expect(remove).to_be_enabled()
                                        remove.press('Enter')
                                        expect(menu.locator('#siteNoticeStatus')).to_have_text('알림을 삭제했습니다.')
                                        self.assertEqual(dismissed, ['0'])
                                        expect(row.locator('.site-notice-row')).to_be_focused()
                                    self.assertTrue(menu.evaluate("""panel=>{
                                        const list=panel.querySelector('#siteNoticeList'),pager=panel.querySelector('#siteNoticePager');
                                        const top=pager.getBoundingClientRect().top;
                                        list.scrollTop=list.scrollHeight;
                                        const ok=list.scrollTop>0 && pager.getBoundingClientRect().top===top;
                                        list.scrollTop=0;return ok;
                                    }"""))
                                    menu.get_by_role('button', name='다음 페이지').click()
                                    pager = menu.locator('#siteNoticePager')
                                    current = pager.locator('[aria-current=page]')
                                    expect(current).to_have_text('2')
                                    pager.get_by_role('button', name='목록 17 페이지').click()
                                    expect(current).to_have_text('17')
                                    expect(pager.get_by_role('button', name='다음 페이지')).to_be_disabled()
                                    pager.get_by_role('button', name='이전 페이지').click()
                                    expect(current).to_have_text('16')
                                    page.evaluate('siteNoticePage=8;paintSiteNotices()')
                                    expect(current).to_have_text('8')
                                    for scale in ('100%', '200%'):
                                        page.evaluate("(scale)=>document.documentElement.style.fontSize=scale", scale)
                                        self.assertTrue(pager.evaluate("""nav=>{
                                            const r=nav.getBoundingClientRect(), controls=[...nav.children].map(e=>e.getBoundingClientRect());
                                            return controls.length>=3 && nav.scrollWidth<=nav.clientWidth+1 &&
                                                [...nav.querySelectorAll('button')].every(b=>b.offsetHeight>=44&&b.offsetWidth>=44) &&
                                                controls.every(b=>b.left>=r.left-1 && b.right<=r.right+1 &&
                                                    Math.abs((b.top+b.bottom)-(controls[0].top+controls[0].bottom))<2);
                                        }"""))
                                    page.evaluate("document.documentElement.style.removeProperty('font-size')")
                                page.keyboard.press('Escape')
                                expect(menu).to_be_hidden()
            finally:
                browser.close()

    def test_centered_sections_dashboard_cards_and_notification_menu(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        header = re.search(r'<header>.*?</header>', shell, re.S).group(0)
        pages = ''.join((ROOT / 'frontend/pages' / name).read_text() for name in
                        ('home.html','student-learning.html','student-booking.html',
                         'student-profile.html','checkout.html','teacher-reader.html'))
        controller = UI_CONTROLS + (ROOT / 'frontend/js/compact-navigation.js').read_text()
        prefs = (ROOT / 'frontend/js/preferences-and-pwa.js').read_text()
        prefs = prefs[prefs.index('const notificationKinds='):prefs.index('// Presentation/capability')]
        navigation = (ROOT / 'frontend/js/account-navigation.js').read_text()
        select_pane = navigation[navigation.index('function selectProfilePane('):
                                 navigation.index("$('#profilePhotoEdit').onclick")]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport={'width':1920,'height':1000})
                page.set_content(styles + '<body class="studio-visitor-nav" data-studio-session-role="guest">'
                                 + header + '<main class="wrap" id="studioMain">' + pages + '</main></body>')
                follow_open_section(page)
                # Public desktop navigation starts at the left edge of the ivory row beneath the intact artwork.
                nav = page.locator('#studioHeaderNav')
                banner = page.locator('#homeNav')
                nb,bb=nav.bounding_box(),banner.bounding_box()
                self.assertEqual(bb['height'], 120)
                art = banner.locator('.studio-banner-art')
                self.assertIn('home-banner-1900x140.webp', art.evaluate('e=>getComputedStyle(e).content'))
                self.assertEqual(art.evaluate('e=>getComputedStyle(e).objectFit'), 'cover')
                self.assertAlmostEqual(nb['y'],bb['y']+bb['height'],delta=2)
                self.assertAlmostEqual(nb['height'],64,delta=1)
                first = page.locator('#aboutNav').bounding_box()
                community = page.locator('#dailyNav').bounding_box()
                self.assertAlmostEqual(first['x'],12,delta=1)
                self.assertAlmostEqual(first['y'] - nb['y'],10,delta=1)
                self.assertAlmostEqual(first['height'],44,delta=1)
                self.assertAlmostEqual(community['x'] - first['x'] - first['width'],12,delta=1)
                self.assertEqual(nav.evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(250, 245, 238)')
                self.assertIn(nav.evaluate('e=>getComputedStyle(e).justifyContent'), ('flex-start','flow-start','start'))
                self.assertAlmostEqual(nav.evaluate('e=>parseFloat(getComputedStyle(e).paddingLeft)'),12,delta=1)
                for selector in ('#aboutNav','#dailyNav','#headerStudentSignIn'):
                    self.assertEqual(page.locator(selector).evaluate('e=>getComputedStyle(e).backgroundColor'),'rgba(0, 0, 0, 0)')
                login = page.locator('#headerStudentSignIn').bounding_box()
                self.assertAlmostEqual(login['x'] + login['width'], nb['x'] + nb['width'] - 12, delta=1)
                self.assertNotEqual(page.locator('#homeNav .studio-banner-art').evaluate('e=>getComputedStyle(e).display'),'none')
                self.assertEqual(page.locator('#homeNav .studio-compact-wordmark').evaluate('e=>getComputedStyle(e).display'),'none')
                self.assertAlmostEqual(page.locator('#account').bounding_box()['width'],1280,delta=2)
                home_width=page.locator('#account .home-calendar').bounding_box()['width']
                welcome_width=page.locator('#account #guestAccessCard').bounding_box()['width']
                # The introduction sits above the calendar and shares both edges with it.
                self.assertAlmostEqual(home_width,welcome_width,delta=1)
                # Keep the original contact block at native scale and stop shrinking
                # the studio mark before the two sides can overlap it.
                for width, height in [(2560,120),(1520,112),(1280,104),(1160,104),(990,104),(844,104),(781,104)]:
                    page.set_viewport_size({'width':width,'height':850})
                    self.assertEqual(banner.bounding_box()['height'],height)
                    self.assertEqual(banner.bounding_box()['width'],width)
                    self.assertGreaterEqual(art.evaluate('e=>e.clientHeight'),112)
                    contact=banner.locator('.home-banner-edges').evaluate("""e=>{
                        const s=getComputedStyle(e,'::after');
                        return [parseFloat(s.width),s.height,parseFloat(s.borderImageWidth.split(' ')[1])];
                    }""")
                    self.assertGreaterEqual(contact[0],500)
                    self.assertEqual(contact[1:],['140px',500])
                    self.assertAlmostEqual(nav.bounding_box()['y'],banner.bounding_box()['y']+height,delta=1)
                # Rotate across both sides of the old 780px cutoff and back.
                for width, height, expected in [(390,844,85),(568,320,64),(667,375,65.625),
                                                (844,390,68.25),(932,430,72),(1100,540,72),(390,844,85)]:
                    page.set_viewport_size({'width':width,'height':height})
                    self.assertIn('blissful-footer-wordmark.webp', art.evaluate('e=>getComputedStyle(e).content'))
                    self.assertEqual(art.evaluate('e=>getComputedStyle(e).objectFit'), 'contain')
                    self.assertAlmostEqual(banner.bounding_box()['height'],expected,delta=.1)
                    self.assertAlmostEqual(art.bounding_box()['height'],expected,delta=.1)
                    self.assertAlmostEqual(nav.bounding_box()['y'],banner.bounding_box()['y']+expected,delta=1)
                    self.assertEqual(banner.locator('.home-banner-edges').evaluate('e=>getComputedStyle(e).display'),'none')
                page.set_viewport_size({'width':1344,'height':900})
                self.assertIn('home-banner-1900x140.webp', art.evaluate('e=>getComputedStyle(e).content'))
                self.assertEqual(banner.bounding_box()['height'],104)
                account_box=page.locator('#account').bounding_box()
                self.assertAlmostEqual(account_box['width'],1344*.88,delta=2)
                self.assertAlmostEqual(account_box['x'],(1344-account_box['width'])/2,delta=2)
                page.set_viewport_size({'width':1920,'height':1000})
                page.evaluate("""() => {
                    document.body.dataset.studioSessionRole='student';
                    document.body.className='studio-member-nav';
                    for (const id of ['myLessonTabs','learningInboxOpen','studentReaderOpen','todayLearning']) {
                        const el=document.getElementById(id);el.hidden=false;el.classList.remove('hidden');
                    }
                    const journal=document.createElement('button');journal.id='todayBlessingOpen';journal.innerText='My Journal';
                    document.getElementById('journeyTab').after(journal);
                }""")
                # The signed-in homepage keeps the bell beside navigation below the short logo row.
                page.set_viewport_size({'width':844,'height':390})
                notice = page.locator('#siteNoticeBar')
                notice.evaluate('e=>e.hidden=false')
                bell = page.locator('#siteNoticeBell').bounding_box()
                row = banner.bounding_box()
                self.assertAlmostEqual(row['height'],68.25,delta=.1)
                self.assertGreaterEqual(bell['y'],row['y']+row['height']-1)
                self.assertAlmostEqual(bell['y']+bell['height']/2,nav.bounding_box()['y']+nav.bounding_box()['height']/2,delta=1)
                self.assertGreater(bell['x'],row['x']+row['width']/2+100)
                notice.evaluate('e=>e.hidden=true')
                page.set_viewport_size({'width':1920,'height':1000})
                page.add_script_tag(content=controller)
                page.add_script_tag(content="""
                    const $=s=>document.querySelector(s);
                    let student={id:'fictional',guest_trial:false},admin=false,local=false,
                        config={review:false,notificationsEnabled:false,pushEnabled:false};
                    function rememberNavigationChoice(){}
                    function placeReservationCard(){} function syncProfileEmailPassword(){}
                    const studentSocial={profile(){}},studentApp={profile(){},consent(){}};
                """ + prefs + select_pane)
                page.add_script_tag(path=ROOT / "frontend/js/shared-notifications.js")
                page.evaluate("renderNotificationSettings()")
                def show(id):
                    page.evaluate("""id => {for (const s of document.querySelectorAll('main.wrap > section'))
                        s.classList.toggle('hidden',s.id!==id);}""", id)
                    page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                for id, limit in (('myLessons',1280),('profile',790),('checkout',790)):
                    show(id)
                    box=page.locator('#'+id).bounding_box()
                    self.assertAlmostEqual(box['width'],limit,delta=2,msg=str((id,box)))
                    available=page.evaluate('document.documentElement.clientWidth')
                    self.assertAlmostEqual(box['x'],available-box['x']-box['width'],delta=2,msg=str((id,box,available)))
                    self.assertAlmostEqual(banner.bounding_box()['x'],12,delta=1)
                show('student')
                box=page.locator('#student').bounding_box()
                page_width=page.locator('main.wrap').evaluate('e=>e.clientWidth-parseFloat(getComputedStyle(e).paddingLeft)-parseFloat(getComputedStyle(e).paddingRight)')
                self.assertAlmostEqual(box['width'],min(1280,page_width),delta=2)
                picker=page.locator('#student .booking-picker').bounding_box()['width']
                summary=page.locator('#student .booking-summary').bounding_box()['width']
                self.assertAlmostEqual(picker/(picker+summary),.60,delta=.02)
                self.assertEqual(page.locator('body > header').evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(250, 245, 238)')
                self.assertEqual(banner.evaluate('e=>getComputedStyle(e).backgroundColor'),'rgba(0, 0, 0, 0)')
                page.set_viewport_size({'width':1344,'height':900})
                booking_box=page.locator('#student').bounding_box()
                self.assertAlmostEqual(booking_box['width'],1344*.88,delta=2)
                self.assertAlmostEqual(booking_box['x'],(1344-booking_box['width'])/2,delta=2)
                self.assertAlmostEqual(banner.bounding_box()['x'],12,delta=1)
                page.set_viewport_size({'width':1920,'height':1000})
                box=page.locator('#student').bounding_box()
                self.assertGreater(box['width'],790)
                self.assertAlmostEqual(banner.bounding_box()['x'],12,delta=1)
                self.assertEqual(page.locator('#homeNav .studio-banner-art').evaluate('e=>getComputedStyle(e).display'),'none')
                self.assertNotEqual(page.locator('#homeNav .studio-compact-wordmark').evaluate('e=>getComputedStyle(e).display'),'none')
                booking=page.locator('#student .booking-tab-menu')
                expect(booking.locator('button[data-booking-pane]')).to_have_count(2)
                expect(booking.locator('.studio-adaptive-trigger')).to_have_count(0)
                for pane in ('new','upcoming'):
                    page.evaluate("pane=>{const el=document.getElementById('student');el.dataset.bookingPane=pane;for(const b of el.querySelectorAll('.booking-tab-menu button'))b.setAttribute('aria-pressed',String(b.dataset.bookingPane===pane))}",pane)
                    self.assertEqual(booking.locator('button[data-booking-pane]:visible').count(),2)
                    selected_pane=booking.locator(f'button[data-booking-pane={pane}]')
                    expect(selected_pane).to_have_attribute('aria-pressed','true')
                    expect(selected_pane).to_have_css('background-color','rgb(238, 232, 245)')
                page.evaluate("document.getElementById('student').dataset.bookingPane='new'")
                self.assertEqual(page.locator('#student .date-time-grid').evaluate('e=>getComputedStyle(e).gridTemplateColumns.split(" ").length'),2)
                show('myLessons')
                tiles=page.locator('#myLessonTabs button:visible')
                self.assertEqual(tiles.count(),3)
                expect(tiles.first).to_have_css('box-shadow', 'none')
                tile_geometry=tiles.evaluate_all("""es=>es.map(e=>({id:e.id,direction:getComputedStyle(e).flexDirection,
                    height:e.getBoundingClientRect().height,border:parseFloat(getComputedStyle(e).borderTopWidth)}))""")
                self.assertTrue(all(t['direction']=='row' and t['height']>=44 and t['border']>0 for t in tile_geometry),tile_geometry)
                self.assertEqual(page.locator('#myLessonTabs').evaluate('e=>getComputedStyle(e).gridTemplateColumns.split(" ").length'),3)
                self.assertEqual(page.locator('#myLessons #progressPasses').count(),0)
                show('profile')
                page.evaluate("selectProfilePane('history',false)")
                menu_buttons=page.locator('#profileMainMenu button[data-profile-pane]:visible')
                expect(menu_buttons).to_have_count(6)
                expect(page.locator('#profileMainMenu > button[aria-pressed="true"]')).to_have_css('box-shadow', 'none')
                menu_rows=menu_buttons.evaluate_all("es=>es.map(e=>Math.round(e.getBoundingClientRect().top))")
                self.assertEqual(len(set(menu_rows)),1)
                # Real profile pass rendering: matching color palette and equal ticket geometry.
                learning = learning_tools_source()
                booking = (ROOT / 'frontend/js/booking-and-account.js').read_text()
                painter = STUDIO_DATES + booking[booking.index('function studentPassOrders('):booking.index('function receivedOrderById(')]
                painter += learning[learning.index('const progressExpiryLabel='):learning.index('function paginateLessonNotes(')]
                # The shared controls were already registered by controller above.
                # Re-evaluating the module redeclares its shared feedback state.
                pass_script_errors=[]
                page.on('pageerror', lambda error: pass_script_errors.append(str(error)))
                page.add_script_tag(content="""
                    const passOrders=[{duration:100,status:'paid',amount:1,quantity:4,remaining:1.5,created:3,expires_at:1},
                      {duration:50,status:'paid',amount:1,quantity:4,remaining:4,created:2,expires_at:1},
                      {duration:25,status:'paid',amount:1,quantity:4,remaining:2,created:1,expires_at:1},
                      {duration:25,status:'paid',amount:1,quantity:4,remaining:0,created:0,expires_at:1}];
                    const passOrdersOwner=student.id;
                    function balance(n){return studentPassOrders().find(r=>r.duration===n)?.remaining||0}
                    function activePass(){return true}
                    function expiryMillis(){return Date.now()+86400000}
                """ + painter)
                page.evaluate("student.id='another';renderProgressPasses()")
                expect(page.locator('#progressPasses .journey-bundle')).to_have_count(0)
                page.evaluate("student.id=passOrdersOwner;renderProgressPasses()")
                self.assertEqual(pass_script_errors, [])
                pass_blocks=page.locator('#progressPasses .pass-block')
                self.assertEqual(pass_blocks.count(),12)
                expect(page.locator('#progressPasses .journey-bundle')).to_have_count(3)
                expect(page.locator('#progressPasses .journey-pager')).to_have_count(0)
                self.assertTrue(page.locator('#progressPasses').evaluate("""e=>{
                    const card=e.closest('.profile-pass-summary'),cs=getComputedStyle(card);
                    const width=card.clientWidth-parseFloat(cs.paddingLeft)-parseFloat(cs.paddingRight);
                    return Math.abs(e.getBoundingClientRect().width-width)<2;
                }"""))
                self.assertTrue(page.locator('.journey-pass-totals .journey-pass-cell').evaluate_all("""es=>{
                    const rects=es.map(e=>e.getBoundingClientRect());
                    return es.length===3 && rects.every(r=>Math.abs(r.top-rects[0].top)<1 && Math.abs(r.width-rects[0].width)<1);
                }"""))
                self.assertTrue(pass_blocks.evaluate_all("""es=>es.every(e=>Math.abs(e.getBoundingClientRect().width-es[0].getBoundingClientRect().width)<1 && e.getBoundingClientRect().height>=30)"""))
                self.assertEqual(page.locator('.pass-block--100:not(.partial):not(.unavailable)').evaluate("e=>getComputedStyle(e).backgroundColor"),'rgb(220, 234, 250)')
                self.assertIn('rgb(220, 234, 250)',page.locator('.pass-block--100.partial').evaluate("e=>getComputedStyle(e).backgroundImage"))
                self.assertEqual(page.locator('.pass-block--50').first.evaluate("e=>getComputedStyle(e).backgroundColor"),'rgb(220, 239, 232)')
                self.assertEqual(page.locator('.pass-block--25:not(.unavailable)').first.evaluate("e=>getComputedStyle(e).backgroundColor"),'rgb(255, 245, 223)')
                self.assertEqual(page.locator('.pass-block--25.unavailable').count(),2)
                show('myLessons')
                self.assertEqual(page.locator('#journeyPanel').evaluate("e=>getComputedStyle(e).animationName"),'studio-learning-section-enter')
                page.emulate_media(reduced_motion='reduce')
                self.assertEqual(page.locator('#journeyPanel').evaluate("e=>getComputedStyle(e).animationName"),'none')
                page.emulate_media(reduced_motion='no-preference')
                show('profile')
                settings=page.locator('#profileMainMenu [data-profile-pane=personal]')
                notifications=page.locator('#profileNotifications')
                settings.click()
                expect(settings).to_have_attribute('aria-pressed','true')
                for selector,rest in (('#profileNickname','rgb(240, 237, 244)'),
                                      ('#profileForm input[name=email]','rgb(234, 240, 235)')):
                    field=page.locator(selector)
                    expect(field).to_have_css('background-color',rest)
                    before=field.bounding_box()
                    field.focus()
                    expect(field).to_have_css('background-color','rgb(255, 255, 255)')
                    expect(field).to_have_css('outline-color','rgb(113, 85, 154)')
                    self.assertEqual(field.bounding_box()['height'],before['height'])
                    field.blur()
                    expect(field).to_have_css('background-color',rest)
                expect(notifications).to_be_hidden()
                expect(page.locator('#notificationCard')).to_be_hidden()
                for selector in ('#savePublicId','#profileSave'):
                    self.assertGreaterEqual(page.locator(selector).bounding_box()['height'],44)
                notice_tab=page.locator('#profile [data-profile-pane=notifications]')
                personal,settings=settings,page.locator('#profileMainMenu [data-profile-pane=settings]')
                settings.click()
                expect(personal).to_have_attribute('aria-pressed','false')
                notice_tab.click()
                expect(notice_tab).to_have_attribute('aria-pressed','true')
                expect(settings).to_have_attribute('aria-pressed','true')
                expect(page.locator('#notificationCard')).to_be_visible()
                notice_box=page.locator('#notificationCard').bounding_box()
                profile_box=page.locator('#profile').bounding_box()
                self.assertAlmostEqual(notice_box['width'],profile_box['width'],delta=2)
                page.set_viewport_size({'width':390,'height':844})
                page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                expect(notifications).to_be_visible()
                expect(page.locator('#notificationCard')).to_be_visible()
                expect(page.locator('#profileForm')).to_be_hidden()
                expect(page.locator('#withdrawDetails')).to_be_hidden()
                personal.click()
                expect(page.locator('#profile .profile-submenu:visible')).to_have_count(0)
                expect(page.locator('#profileForm')).to_be_visible()
                expect(page.locator('#withdrawDetails')).to_be_visible()
                expect(notifications).to_be_hidden()
                page.evaluate("selectProfilePane('notifications')")
                expect(page.locator('#profile')).to_have_attribute('data-active-pane','notifications')
                expect(page.locator('#notificationCard')).to_be_visible()
                for id in ('myLessons','student','profile','checkout'):
                    show(id)
                    box=page.locator('#'+id).bounding_box()
                    available=page.evaluate('document.documentElement.clientWidth')
                    self.assertLessEqual(box['x']+box['width'],available+1)
                    self.assertAlmostEqual(box['x'],available-box['x']-box['width'],delta=2,msg=str((id,box,available)))
                    if id=='student':
                        expect(page.locator('#student .booking-tab-menu .studio-adaptive-trigger')).to_have_count(0)
                        self.assertEqual(page.locator('#student .booking-tab-menu button[data-booking-pane]:visible').count(),2)
                show('profile')
                page.locator('#profileMainMenu [data-profile-pane=messages]').click()
                expect(page.locator('#profile')).to_have_attribute('data-active-pane','messages')
                page.evaluate("document.getElementById('profileDirectPanel').hidden=false; document.getElementById('profileDirectForm').hidden=false")
                for width in (390,1920):
                    page.set_viewport_size({'width':width,'height':900})
                    panel=page.locator('#profileDirectPanel').bounding_box()
                    editor=page.locator('#profileDirectForm textarea').bounding_box()
                    send=page.locator('#profileDirectForm button').bounding_box()
                    self.assertGreater(editor['width'],send['width'])
                    self.assertGreaterEqual(editor['width'],150)
                    self.assertGreaterEqual(send['height'],44)
                    self.assertLessEqual(send['x']+send['width'],panel['x']+panel['width'])
                    profile_box=page.locator('#profile').bounding_box()
                    self.assertAlmostEqual(panel['width'],profile_box['width'],delta=2)
                    self.assertAlmostEqual(panel['x']+panel['width']/2,profile_box['x']+profile_box['width']/2,delta=2)
                    page.locator('#profileDirectMessages').evaluate('''e=>{e.innerHTML='<div class="direct-message-row"><div class="direct-bubble"><p>Hello!</p></div><span class="direct-message-meta">9:00</span></div><div class="direct-message-row mine"><div class="direct-bubble mine"><p>A short reply.</p></div><span class="direct-message-meta">9:01 · 읽음</span></div>'}''')
                    for mine in (False,True):
                        row=page.locator('.direct-message-row.mine' if mine else '.direct-message-row:not(.mine)')
                        bubble=row.locator('.direct-bubble').bounding_box()
                        meta=row.locator('.direct-message-meta').bounding_box()
                        bounds=row.bounding_box()
                        self.assertLessEqual(bubble['width'],bounds['width']*.75+1)
                        self.assertGreaterEqual(meta['y'],bubble['y']+bubble['height']-1)
                        self.assertAlmostEqual(bubble['x']+bubble['width'] if mine else bubble['x'],bounds['x']+bounds['width'] if mine else bounds['x'],delta=2)
                    self.assertLess(page.locator('#profileDirectMessages').bounding_box()['height'],200)
                page.evaluate("selectProfilePane('notifications'); student.guest_trial=true; renderNotificationSettings()")
                expect(notifications).to_be_hidden()
                expect(page.locator('#notificationCard')).to_be_hidden()
                page.set_viewport_size({'width':1920,'height':1000})
                show('teacherReaderPage')
                self.assertGreater(page.locator('#teacherReaderPage').bounding_box()['width'],1440)
            finally:
                browser.close()

    def test_mobile_overflow_controls_share_vertical_icon_and_touch_target(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        markup = """<main class="wrap"><section id="about"><div class="about-tabbar" style="width:100px">
          <button aria-selected="true">Long A</button><button>Long destination B</button><button>Long destination C</button>
        </div></section><section id="teacherReaderPage"><div class="reader-library-row">
          <button class="reader-library-document">Example.pdf</button><button class="reader-library-star">☆</button>
          <details class="reader-library-menu"><summary id="libraryMore"></summary><button>Rename</button></details>
        </div><button id="readerReadingMore" class="secondary"></button></section></main>
        <dialog open id="learningToolsDialog"><div class="notebook-mistake-actions"><button>Practice</button>
          <details class="notebook-mistake-menu"><summary id="mistakeMore"></summary><button>Edit</button></details></div></dialog>
        <dialog open class="friend-sheet" id="studioFriendsDialog"><div class="person friend-line">
          <strong>Example</strong><button id="friendMore"></button></div></dialog>"""
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport={'width':390,'height':844}, reduced_motion='reduce')
                page.set_content(styles+markup)
                # Use the production helper for the populated native controls and
                # the actual adaptive-navigation controller for the secondary tabs.
                page.add_script_tag(content=UI_CONTROLS+"""
                  for(const id of ['libraryMore','readerReadingMore','mistakeMore','friendMore'])
                    studioMoreControl(document.getElementById(id),id+' options');
                  document.getElementById('friendMore').onclick=e=>e.currentTarget.dataset.clicked='yes';
                """+(ROOT/'frontend/js/compact-navigation.js').read_text())
                for width,height,compact in ((320,640,True),(390,844,True),(844,390,True),(1440,900,False)):
                    with self.subTest(width=width,height=height):
                        page.set_viewport_size({'width':width,'height':height})
                        page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                        controls = page.locator('[data-studio-more]:visible')
                        expect(controls).to_have_count(5)
                        for control in controls.all():
                            icon = control.locator('svg.studio-more-icon')
                            expect(icon).to_have_count(1)
                            expect(icon.locator('circle')).to_have_count(3)
                            expect(icon).to_have_attribute('aria-hidden','true')
                            self.assertTrue(control.get_attribute('aria-label'))
                            self.assertEqual(control.inner_text(),'')
                            self.assertEqual(icon.evaluate('e=>getComputedStyle(e).transform'),
                                             'matrix(0, 1, -1, 0, 0, 0)' if compact else 'none')
                            if compact:
                                size = control.bounding_box()
                                self.assertAlmostEqual(size['width'],44,delta=1)
                                self.assertAlmostEqual(size['height'],44,delta=1)
                                self.assertAlmostEqual(icon.bounding_box()['width'],15,delta=1)
                        for control_id in ('libraryMore','mistakeMore'):
                            control = page.locator('#'+control_id)
                            control.evaluate('e=>e.click()')
                            self.assertTrue(control.evaluate('e=>e.parentElement.open'))
                            control.evaluate('e=>e.click()')
                            self.assertFalse(control.evaluate('e=>e.parentElement.open'))
                        page.locator('#friendMore').evaluate('e=>e.click()')
                        expect(page.locator('#friendMore')).to_have_attribute('data-clicked','yes')
                        more = page.locator('.studio-adaptive-trigger')
                        more.evaluate('e=>e.click()')
                        expect(page.locator('.studio-adaptive-menu')).to_be_visible()
                        more.evaluate('e=>e.click()')
                        expect(page.locator('.studio-adaptive-menu')).to_be_hidden()
            finally:
                browser.close()

    def test_calendar_and_note_dialog_action_spacing(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        calendar = re.search(r'<dialog id="calendarSubscriptionDialog".*?</dialog>', shell, re.S).group()
        notes = (ROOT / 'frontend/js/lesson-management.js').read_text()
        controls = study_layout_helpers() + '\n'.join(re.search(r'function '+name+r'\(.*?\n\}', script, re.S).group()
                             for name, script in [('managementDialog', notes)])
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(reduced_motion='reduce')
                page.set_content('<!doctype html><html lang="ko">'+styles+calendar)
                page.add_script_tag(content=UI_CONTROLS+'\n'+controls+"""
                """)
                for width in (320, 390, 1440):
                    page.set_viewport_size(dict(width=width, height=810))
                    for command, selector in [
                        ("document.getElementById('calendarSubscriptionDialog').showModal()",
                         '#calendarSubscriptionDialog .board-actions:last-of-type button'),
                    ]:
                        page.evaluate(command)
                        boxes = page.locator(selector).evaluate_all(
                            "els=>els.map(el=>el.getBoundingClientRect().toJSON())")
                        self.assertGreaterEqual(len(boxes), 2, (selector, width))
                        for left, right in zip(boxes, boxes[1:]):
                            self.assertGreaterEqual(left['height'], 44)
                            self.assertAlmostEqual(left['height'], right['height'], delta=1)
                            self.assertAlmostEqual(left['y'], right['y'], delta=1)
                            self.assertAlmostEqual(right['x']-left['right'], 8, delta=1)
                        self.assertTrue(page.locator('dialog[open]').evaluate('d=>d.scrollWidth<=d.clientWidth+1'))
                        if selector.startswith('#calendarSubscriptionDialog'):
                            close = page.locator('#calendarSubscriptionClose').bounding_box()
                            caption = page.locator('#calendarSubscriptionDialog .studio-heading-caption p').bounding_box()
                            self.assertGreaterEqual(caption['y'] - close['y'] - close['height'], 7)
                            self.assertAlmostEqual(caption['x'] + caption['width'], close['x'] + close['width'], delta=1)
                        # A dialog dispatches close asynchronously. Wait for cleanup
                        # before reusing it, especially the fullscreen reset handler.
                        page.evaluate("""() => new Promise(resolve => {
                            const d = document.querySelector('dialog[open]');
                            d.addEventListener('close', () => resolve(), {once: true});
                            d.close();
                        })""")
            finally:
                browser.close()

    def test_friend_management_uses_real_shared_more_action(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport={'width':320,'height':640}, reduced_motion='reduce')
                page.set_content(styles+'<main class="wrap">'+'<section id="favbreadPage"><h1><span></span></h1><section id="favbreadBoard" class="neighbor-surface"></section></section>'+'</main>')
                page.add_script_tag(content=UI_CONTROLS+"""
                  const student={},local=false,config={},currentStudioView='favbreadPage';
                  const englishDisplayName=()=>'Example',renderAvatar=()=>{};
                  function qaIdentity(){return 'student:example'}
                  function setStudioNotice(node,text=''){node.textContent=text}
                  async function studioJsonRequest(){return {code:'example',audience:'private',people:[
                    {name:'Example Friend',code:'example-friend',state:'following',follower:'following',visit:true,message:true}
                  ]}}
                  const favbreadBar=()=>document.createElement('nav');
                """+(ROOT/'frontend/js/comment-window.js').read_text()+(ROOT/'frontend/js/friends.js').read_text())
                page.evaluate('studioFriends.openPane()')
                page.get_by_role('tab',name='Followers').click()
                row = page.locator('#favbreadPanel-followers .person')
                more = row.get_by_role('button',name='Example Friend 관리')
                expect(more).to_be_visible()
                expect(more.locator('svg.studio-more-icon')).to_have_css('transform','matrix(0, 1, -1, 0, 0, 0)')
                self.assertAlmostEqual(more.bounding_box()['width'],44,delta=1)
                self.assertAlmostEqual(more.bounding_box()['height'],44,delta=1)
                more.click()
                expect(more).to_have_count(0)
                expect(row.get_by_role('button',name='팔로워 삭제')).to_be_visible()
                expect(row.get_by_role('button',name='차단',exact=True)).to_be_visible()
                self.assertTrue(row.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
            finally:
                browser.close()

    def test_navigation_keeps_tab_selection_in_overflow(self):
        """A hidden tab keeps its visual and accessible state on the overflow button."""
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        about = (ROOT / 'frontend/pages/studio-introduction.html').read_text()
        tabs = re.search(r'<div [^>]*class="about-tabbar"[^>]*>.*?</div>', about, re.S).group()
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport={'width': 390, 'height': 800}, reduced_motion='reduce')
                page.set_content(styles + '<main class="wrap"><section id="about">' + tabs + '</section></main>')
                nav = page.locator('.about-tabbar')
                current = nav.locator('button[aria-selected=true]')
                expect(current).to_have_css('background-color', 'rgb(238, 232, 245)')
                expect(current).to_have_css('outline-offset', '-2px')
                # Leave enough room for the trigger alone.
                nav.evaluate("el => el.style.setProperty('width','60px','important')")
                page.add_script_tag(content=UI_CONTROLS + (ROOT / 'frontend/js/compact-navigation.js').read_text())
                more = nav.locator('.studio-adaptive-trigger')
                expect(more).to_have_attribute('data-current-section', '')
                expect(more).to_have_css('background-color', 'rgb(238, 232, 245)')
                more.click()
                selected = nav.locator('.studio-adaptive-menu button[aria-pressed=true]')
                expect(selected).to_have_text(current.inner_text())
                expect(selected).to_have_css('background-color', 'rgb(238, 232, 245)')
                expect(selected).not_to_have_attribute('aria-selected', 'true')
                selected.press('Escape')
                expect(more).to_be_focused()
                nav.evaluate("el => el.style.removeProperty('width')")
                expect(current).to_be_visible()
                expect(current).to_have_attribute('aria-selected', 'true')
            finally:
                browser.close()

    def test_learning_navigation_matches_profile_spacing(self):
        def rows_of(nav):
            tops=nav.locator('button:visible').evaluate_all('es=>es.map(e=>Math.round(e.getBoundingClientRect().top))')
            return [tops.count(top) for top in sorted(set(tops))]
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        pages = ''.join((ROOT / 'frontend/pages' / file).read_text() for file in
                        ('student-profile.html', 'student-learning.html'))
        pages = pages.replace('<!-- STUDIO_INCLUDE:frontend/shared/calendar-icon.html -->',
                              (ROOT / 'frontend/shared/calendar-icon.html').read_text())
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(reduced_motion='reduce')
                page.set_content(styles + '<body class="studio-member-nav" data-studio-session-role="student">'
                                 + '<main class="wrap" id="studioMain">' + pages + '</main></body>')
                page.evaluate("""() => {
                    const $ = s => document.querySelector(s);
                    $('#profile').dataset.activePane = 'bookingHistory';
                    $('.profile-submenu[data-profile-submenu="reservations"]').hidden = false;
                    for (const b of document.querySelectorAll('#profile [data-profile-pane]'))
                        b.setAttribute('aria-pressed', String(b.dataset.profileGroup === 'reservations' ||
                                                             b.dataset.profilePane === 'bookingHistory'));
                    $('#todayLearning').hidden=false;
                    const journal = $('#journeyTab').cloneNode(true);
                    journal.id = 'todayBlessingOpen';
                    journal.querySelector('span').textContent = 'My Journal';
                    $('#journeyTab').after(journal);
                    for (const el of document.querySelectorAll('#myLessonTabs button:not(#journeyTab,#speakingSimulationTab)')) {
                        el.hidden = false;
                        el.classList.remove('hidden');
                        el.setAttribute('aria-selected', String(el.id === 'vocabTab'));
                    }
                    for (const id of ['profile','myLessons','myLessonTabs','notebookNavigation','lessonWorkspace','learningInboxOpen'])
                        $('#'+id).classList.remove('hidden');
                    $('#lessonNotesOpen').setAttribute('aria-pressed', 'true');
                    $('#studentRecords').textContent = 'Weekend plans';
                    $('#studentMaterialsList').textContent = 'Listening practice';
                }""")
                page.add_script_tag(content=UI_CONTROLS+(ROOT / 'frontend/js/workspace-ui.js').read_text())
                for width, height in ((1366, 820), (320, 700), (390, 844), (844, 390), (768, 1024)):
                    page.set_viewport_size({'width': width, 'height': height})
                    phone=width<=740
                    tabs=page.locator('#myLessonTabs')
                    # Every destination, Reader included, is visible without opening a menu.
                    expect(tabs.locator('button:visible')).to_have_count(3)
                    self.assertEqual(rows_of(tabs),[3])
                    # The five notebooks and the practice page stay in one row.
                    self.assertEqual(rows_of(page.locator('#notebookNavigation')),[6],width)
                    self.assertEqual(rows_of(page.locator('#profileMainMenu')),[3,3] if phone else [6])
                    for nav in ('#profileMainMenu',):
                        selected = page.locator(nav + ' :is([aria-pressed=true],[aria-selected=true])')
                        expect(selected).to_have_css('background-color', 'rgb(238, 232, 245)')
                        expect(selected).to_have_css('border-top-color', 'rgb(101, 80, 135)')
                        expect(selected).to_have_css('color', 'rgb(89, 69, 120)')
                        expect(selected).to_have_css('font-weight', '400')
                        expect(selected.locator('span')).to_have_css('font-family', re.compile('Studio Georgia Latin.*Gowun Dodum'))
                        idle = page.locator(nav + ' button:is([aria-pressed=false],[aria-selected=false])').first
                        expect(idle).to_have_css('background-color', 'rgba(255, 255, 255, 0.72)')
                        expect(idle).to_have_css('color', 'rgb(63, 71, 65)')
                    for sub in ('.profile-submenu:not([hidden]) [aria-pressed=true]', '#lessonWorkspaceTabs [aria-selected=true]'):
                        expect(page.locator(sub)).to_have_css('border-bottom-color', 'rgb(101, 80, 135)')
                    for materials in (False, True):
                        with self.subTest(width=width, materials=materials):
                            result = page.evaluate("""materials => {
                                const $ = s => document.querySelector(s);
                                const box = s => $(s).getBoundingClientRect();
                                const gap = (a, b) => Math.round(box(b).top - box(a).bottom);
                                $('#lessonNotesTabPanel').classList.toggle('hidden', materials);
                                $('#studentMaterialsPage').classList.toggle('hidden', !materials);
                                $('#lessonNotesSubTab').setAttribute('aria-selected', String(!materials));
                                $('#learningInboxOpen').setAttribute('aria-selected', String(materials));
                                const first = materials ? '#studentMaterialsPage .teacher-page-heading' : '#lessonNotesCard .history-heading';
                                const sub = '.profile-submenu:not([hidden])';
                                const spacing = (hero, menu, top, tabs, content) => [
                                    gap(hero, menu), getComputedStyle($(top)).gap,
                                    menu === top ? gap(top, tabs) : parseFloat(getComputedStyle($(menu)).rowGap),
                                    getComputedStyle($(tabs)).gap, gap(tabs, content)
                                ];
                                const nav = box('#notebookNavigation'), row = box(first);
                                return {
                                    profile: spacing('#profile .hero','.profile-top-menu','#profileMainMenu',sub,'.booking-history-filters'),
                                    learning: [getComputedStyle($('#lessonWorkspaceTabs')).gap, gap('#lessonWorkspaceTabs', first)],
                                    notebook: gap('#notebookNavigation','#lessonWorkspaceTabs'),
                                    edges: Math.abs(nav.left-row.left)<1 && Math.abs(nav.right-row.right)<1,
                                    active: getComputedStyle($('#lessonNotesOpen')).backgroundColor ===
                                        getComputedStyle($('#profileMainMenu [aria-pressed=true]')).backgroundColor,
                                    fits: [...document.querySelectorAll('#myLessonTabs button,#notebookNavigation button,#lessonWorkspaceTabs>button')].filter(b=>b.getClientRects().length)
                                        .every(b => b.clientWidth && b.scrollWidth <= b.clientWidth+1 && b.offsetHeight >= 44),
                                    sameRow: materials || Math.abs(box('#lessonNoteSearch').y + box('#lessonNoteSearch').height/2
                                        - box('#lessonNotesYear').y - box('#lessonNotesYear').height/2) < 2
                                };
                            }""", materials)
                            self.assertEqual(result['profile'], [8, '4px', 6, '4px', 8])
                            self.assertEqual(result['learning'], ['4px', 8])
                            self.assertEqual(result['notebook'], 8)
                            self.assertTrue(result['edges'] and result['fits'] and result['sameRow'] and result['active'], result)
                page.set_viewport_size({'width': 320, 'height': 700})
                page.evaluate("""() => {
                    document.documentElement.style.fontSize = '200%';
                    document.querySelector('#studentMaterialsPage').classList.add('hidden');
                    document.querySelector('#lessonNotesTabPanel').classList.remove('hidden');
                }""")
                self.assertTrue(page.locator('#myLessons').evaluate('e => e.scrollWidth <= e.clientWidth + 1'))
                # Enlarged words stay whole; buttons move to another row instead.
                for nav in ('#myLessonTabs','#profileMainMenu'):
                    self.assertEqual(page.locator(nav+' button:visible').evaluate_all('''es=>es.filter(e=>{
                        const text=e.querySelector('span').firstChild,range=document.createRange();
                        return [...text.data.matchAll(/\\S+/g)].some(word=>{
                            range.setStart(text,word.index);range.setEnd(text,word.index+word[0].length);
                            return new Set([...range.getClientRects()].map(r=>Math.round(r.top))).size>1;
                        })||e.scrollWidth>e.clientWidth+1}).map(e=>e.textContent)'''),[],nav)
                page.evaluate("document.documentElement.style.fontSize=''")
                page.locator('#studentReaderOpen').evaluate('e=>{e.hidden=true}')
                self.assertEqual(rows_of(page.locator('#myLessonTabs')),[2])
                balanced=page.locator('#myLessonTabs button:visible').evaluate_all(
                    'es=>es.map(e=>[e.getBoundingClientRect().width,e.getBoundingClientRect().height])')
                self.assertLessEqual(max(x[0] for x in balanced)-min(x[0] for x in balanced),1)
                self.assertLessEqual(max(x[1] for x in balanced)-min(x[1] for x in balanced),1)
                self.assertTrue(page.locator('#myLessonTabs').evaluate('''e=>{
                    const last=[...e.querySelectorAll('button')].filter(b=>b.getClientRects().length).at(-1);
                    return Math.abs(last.getBoundingClientRect().right-e.getBoundingClientRect().right)<1}'''))
                # Distinct icon colors identify destinations, with readable artwork on each tint.
                for nav,count in (('#myLessonTabs',5),('#profileMainMenu',6)):
                    icons=page.locator(nav+' button svg').evaluate_all('''es=>{
                        const light=c=>{const v=c.match(/\\d+/g).slice(0,3).map(n=>{n/=255;return n<=.04045?n/12.92:((n+.055)/1.055)**2.4});
                            return .2126*v[0]+.7152*v[1]+.0722*v[2]};
                        return es.map(e=>{const s=getComputedStyle(e);
                            return [s.backgroundColor,(light(s.backgroundColor)+.05)/(light(s.color)+.05)]})}''')
                    self.assertEqual(len({tint for tint,_ in icons}),count,icons)
                    self.assertTrue(all(contrast>=4.5 for _,contrast in icons),icons)
            finally:
                browser.close()

    def test_lesson_workspace_subtabs_preserve_routes_and_eligibility(self):
        markup=(ROOT/'frontend/pages/student-learning.html').read_text()
        workspace=(ROOT/'frontend/js/learning-navigation.js').read_text()
        core=workspace[workspace.index('function canViewMyNotes()'):workspace.index("$('#reviewPerksOpen').onclick")]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page=browser.new_page()
                page.set_content('<main>'+markup+'</main><style>.hidden{display:none!important}</style>')
                page.add_script_tag(content=UI_CONTROLS+"""
                    const $=s=>document.querySelector(s);
                    let student={id:'sample',guest_trial:false},admin=false,config={review:false},
                        publicPage=false,local=true,currentStudioView='myLessons',materialOpens=0;
                    function suspendInlineStudy(){}
                    function rememberNavigationChoice(){}
                    function syncMobileNav(){}
                    function ensureSpeakingScripts(){}
                    async function loadHistory(){}
                    async function loadVocabulary(){}
                    async function openMaterials(){materialOpens++;currentStudioView='studentMaterialsPage';selectMyLessonTab('materials')}
                    function view(id,replace,options){currentStudioView=id;selectMyLessonTab(options.learningTab,options.focusTab)}
                """+core+"\n$('#lessonNotesOpen').onclick=()=>activateMyLessonTab('lessons');$('#learningInboxOpen').onclick=()=>activateMyLessonTab('materials');")
                page.evaluate("$('#myLessons').classList.remove('hidden');$('#todayLearning').hidden=false;selectMyLessonTab('journey')")
                expect(page.locator('#lessonWorkspace')).to_be_hidden()
                expect(page.locator('#notebookNavigation')).to_be_hidden()
                page.locator('#vocabTab').click()
                expect(page.locator('#notesPanel')).to_be_visible()
                expect(page.locator('#lessonNotesOpen')).to_have_attribute('aria-pressed','false')
                page.locator('#lessonNotesOpen').click()
                expect(page.locator('#notesPanel')).to_be_hidden()
                expect(page.locator('#notebookNavigation [aria-pressed=true]')).to_have_count(1)
                expect(page.locator('#lessonNotesOpen')).to_have_attribute('aria-pressed','true')
                expect(page.locator('#vocabTab')).to_be_hidden()
                expect(page.locator('#notebookNavigation')).to_be_visible()
                expect(page.locator('#lessonNotesSubTab')).to_have_attribute('aria-selected','true')
                expect(page.locator('#lessonNotesTabPanel')).to_be_visible()
                page.locator('#learningInboxOpen').click()
                expect(page.locator('#lessonNotesOpen')).to_have_attribute('aria-pressed','true')
                expect(page.locator('#learningInboxOpen')).to_have_attribute('aria-selected','true')
                expect(page.locator('#studentMaterialsPage')).to_be_visible()
                expect(page.locator('#lessonNotesTabPanel')).to_be_hidden()
                self.assertEqual(page.evaluate('materialOpens'),1)
                page.locator('#lessonNotesSubTab').click()
                expect(page.locator('#lessonNotesTabPanel')).to_be_visible()
                expect(page.locator('#studentMaterialsPage')).to_be_hidden()
                page.evaluate("selectMyLessonTab('journey')")
                expect(page.locator('#lessonWorkspace')).to_be_hidden()
                page.evaluate("config.review=true;selectMyLessonTab('lessons')")
                expect(page.locator('#lessonNotesTabPanel')).to_be_visible()
                expect(page.locator('#learningInboxOpen')).to_be_hidden()
                page.evaluate("student.guest_trial=true;selectMyLessonTab('lessons')")
                expect(page.locator('#myLessonTabs')).to_be_hidden()
                expect(page.locator('#lessonWorkspace')).to_be_hidden()
            finally:
                browser.close()

    def test_speaking_simulation_recordings_are_private_and_responsive(self):
        pages = ROOT / 'frontend/pages/student-learning.html'
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        learning = learning_tools_source()
        recorder = learning[learning.index('function startRecordingClock('):
                            learning.index('function paintRecordButton(')]
        pronunciation_renderer = learning[learning.index('function pronunciationBand('):learning.index('function confirmPronunciationTransfer(')]
        data = '\n'.join((ROOT / 'frontend/js'/name).read_text() for name in ('speaking-question-bank.js','speaking-exam-data.js','speaking-report-data.js'))
        simulation = (ROOT / 'frontend/js/speaking-simulation.js').read_text()
        practice_tools=learning[learning.index('let passagePlayerId='):learning.index('function notebookPractice(')]
        selection_tools=learning[learning.index('// Floating notebook selection'):learning.index('function showStudentMaterial(')]
        workspace=(ROOT / 'frontend/js/speaking-workspace.js').read_text()
        note_tools=workspace[workspace.index('function speakingNotebook('):workspace.index('async function openSpeakingNotebookSource(')]
        fixture = """
        // The practice notebook has its own tests. This page is built from the speaking scripts only.
        window.studioPractice={permitted:()=>false,fits:()=>false,close(){}};
        const canUseVocabulary=()=>true;
        function openVocabularySaveDialog(word,done,origin){window.vocab={word,...origin}}
        function openMistakeSaveDialog(before,done,origin,feedback){window.mistake={before,...origin,...feedback}}
        function openScrapSaveDialog(text){window.saved=text}
        function setStudioNotice(){}
        function notebookOrigin(source_kind){return {source_kind}}
        function openReadAloud(title,text,host){host.append(make('div','read-inline',text))}
          function openPractice(title,text,examples,parallel,shadow,host){host.textContent=text}
          function disposeInlineStudy(host){host.textContent=''}
          let student={id:'fake-student'},admin=false,config={review:false},publicPage=false,
              currentStudioView='myLessons',stopped=0,sent=[],spoken=[],notices=[],allowSpeaking=true,allowPronunciation=false,failed=false;
          const exposureRequests=[],saves=[],estimates=[];
          const recordings=new WeakMap();let recordingCount=0;
          async function api(path,data){
            if(!data)return {enabled:true};
            if(path==='studio/speaking-history'){
              exposureRequests.push(data);
              return {keys:[...new Set([...data.seed,...data.pending])]};
            }
            if(path==='studio/speaking-results'){saves.push(data);return {account:student.id,rows:[]};}
            if(data.action==='estimate'){estimates.push(data);return {band:'120–160',strength:null,fix:null};}
            sent.push(data);
            if(path==='studio/pronunciation')return {metrics:{accuracy:88,fluency:78,completeness:null},words:[],tips:['think — 연습할 소리 /θ/']};
            if(data.action==='transcribe'){
              if(data.audio==='1-2'&&!failed){failed=true;throw Error('Test interruption');}
              return {transcript:data.audio==='1-2'?'It is relaxing.':'I visit the cafe every Friday.'};
            }
            return {corrected_answer:'I visit a cafe every Friday.',suggested_answer:'I visit a cafe every Friday after work.',
              feedback:['시간을 구체적으로 말해 보세요.','이유를 추가하세요.'],
              diagnostics:[{category:'grammar',before:'the cafe',after:'a cafe',note:'관사를 확인하세요.'},{category:'detail',before:'',after:'',note:'이유를 추가하세요.'}]};
          }
          async function requestStudyNotice(kind){notices.push(kind);return ['speakingPronunciation','shadowing'].includes(kind)?allowPronunciation:kind!=='speaking'||allowSpeaking;}
          const studyNoticeChoice=kind=>({agreed:false,message:kind+' policy',set(on){if(on)notices.push(kind)}});
          async function speakingPronunciationWav(blob){return 'bounded-audio';}
          async function* speakingRecordingWavs(blob){
            if(!recordings.has(blob))recordings.set(blob,++recordingCount);
            const id=recordings.get(blob),total=id===1?2:1;
            for(let n=1;n<=total;n++)yield {audio:id+'-'+n,part:n,total};
          }
          async function requestAzureAudio(text,voice,age,tone){spoken.push({text,voice,age,tone});return new Blob(['speech']);}
          window.Audio=class {
            constructor(src){this.src=src;}
            play(){queueMicrotask(()=>this.onended?.());return Promise.resolve();}
            pause(){}
            removeAttribute(){}
          };
          """ + UI_CONTROLS + """
          function suspendInlineStudy(){}
          function activateMyLessonTab(tab,focus=false){
            const speaking=tab==='speaking';
            document.getElementById('speakingSimulationPanel').classList.toggle('hidden',!speaking);
            document.getElementById('journeyPanel').classList.toggle('hidden',speaking);
            for(const [id,selected] of [['speakingSimulationTab',speaking],['journeyTab',!speaking]]){
              const el=document.getElementById(id);el.setAttribute('aria-selected',String(selected));el.tabIndex=selected?0:-1;
              if(selected&&focus){
                const panel=document.getElementById(el.getAttribute('aria-controls'));
                panel.tabIndex=-1;panel.focus();
              }
            }
            window.studioSpeakingSimulation.sync();
          }
          Object.defineProperty(navigator,'mediaDevices',{value:{getUserMedia:async()=>({getTracks:()=>[{stop(){stopped++}}]})}});
          window.MediaRecorder=class {
            constructor(){this.state='inactive';this.mimeType='audio/webm'}
            start(){this.state='recording'}
            stop(){this.state='inactive';this.ondataavailable({data:new Blob(['sample'])});setTimeout(()=>this.onstop(),0)}
          };
        """
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport={'width':390,'height':844})
                page.clock.install()
                page.route('https://preview.invalid/static/toss-picture-*.webp', lambda route:
                    route.fulfill(path=str(ROOT / 'static' / route.request.url.rsplit('/', 1)[-1])))
                page.route('https://preview.invalid/static/speaking-interviewer/*.webp', lambda route:
                    route.fulfill(path=str(ROOT / 'static/speaking-interviewer' / route.request.url.rsplit('/', 1)[-1])))
                page.route('https://preview.invalid/static/toss-pictures/*.webp', lambda route:
                    route.fulfill(path=str(ROOT / 'static/toss-pictures' / route.request.url.rsplit('/', 1)[-1])))
                page.set_content('<base href="https://preview.invalid/">' + styles + '<main class="wrap">' + pages.read_text() + '</main>')
                page.evaluate("""() => {
                  for(const id of ['myLessons','myLessonTabs','speakingSimulationTab','speakingSimulationPanel'])
                    document.getElementById(id).classList.remove('hidden');
                  document.getElementById('journeyPanel').classList.add('hidden');
                }""")
                page.evaluate('Math.random=()=>0')
                runtime=(ROOT / 'frontend/js/study-runtime.js').read_text()
                size_helper=runtime[runtime.index('function bindStudySelection('):runtime.index('// Portrait width,')]
                size_helper+=runtime[runtime.index('function studyIcon('):runtime.index('function paintStudyFocusButton(')]
                icons=(ROOT/'frontend/js/workspace-ui.js').read_text()
                page.add_script_tag(content=fixture+"const qaIdentity=()=> 'student:fixture';"+size_helper+recorder+pronunciation_renderer+data+practice_tools+selection_tools+note_tools+simulation)
                page.add_script_tag(content=icons[icons.index('// Shared text + icon action vocabulary.'):])
                def check_action_sizes():
                    actions = page.locator('#speakingSimulationPanel button:visible:not([data-speaking-exam],[data-speaking-mode])')
                    metrics = actions.evaluate_all("""buttons => buttons.map(button => {
                        const style = getComputedStyle(button), rect = button.getBoundingClientRect();
                        const fits = rect.width >= 44 && rect.left >= 0 && rect.right <= innerWidth &&
                                     button.scrollWidth <= button.clientWidth + 1 && button.scrollHeight <= button.clientHeight + 1;
                        if (button.matches('.study-practice-toggle')) {
                            const label = getComputedStyle(button.querySelector('span')).display !== 'none';
                            return ['Practice',fits,rect.height,label && style.fontWeight==='400' && style.fontFamily.startsWith('Georgia')];
                        }
                        if (button.matches('[data-notebook-action]')) {
                            const kind=button.dataset.notebookAction,svg=button.querySelector('svg.notebook-glyph');
                            const size=kind==='vocab'?28:36,icon=svg?.getBoundingClientRect();
                            return [button.getAttribute('aria-label'),fits,rect.height,rect.width===44 &&
                                !button.innerText.trim() && svg?.dataset.glyph===kind && icon.width===size && icon.height===size &&
                                (!button.matches('.notebook-bookmark') || kind==='scrap')];
                        }
                        if (button.matches('[data-action-icon="practice"]')) {
                            const icon=getComputedStyle(button, '::before');
                            return [button.textContent, fits, rect.height, rect.width >= 44 && getComputedStyle(button,'::after').content.includes('쉐도잉') && parseFloat(icon.width) >= 20 && icon.maskImage !== 'none' && icon.backgroundColor === 'rgb(64, 64, 64)'];
                        }
                        if (button.matches('.studio-fold')) {
                            const icon=getComputedStyle(button, '::after');
                            return [button.textContent, fits, rect.height, icon.width==='18px' && icon.maskImage!=='none' && style.borderTopWidth==='0px'];
                        }
                        return [button.textContent, fits, rect.height, style.fontSize === '16px' &&
                                style.paddingLeft === '8px' && style.paddingRight === '8px'];
                    })""")
                    self.assertTrue(metrics)
                    for label, *size in metrics:
                        self.assertEqual(size, [True, 44, True], (label, page.viewport_size))

                check_action_sizes()
                self.assertEqual(page.locator('[data-speaking-mode]').evaluate_all('els=>els.map(el=>el.dataset.speakingMode)'), ['practice','exam'])
                page.locator('[data-speaking-exam=toss]').click()
                page.locator('#speakingStart').click()
                expect(page.locator('#speakingTossGoalGroup')).to_be_visible()
                expect(page.locator('#speakingTossTable')).to_be_visible()
                expect(page.locator('#speakingTossGoal label').filter(has_text='IH 150')).to_have_count(1)
                expect(page.locator('#speakingTossGoal input[value=""]')).to_be_checked()
                expect(page.locator('#speakingTossGoalNote li')).to_have_count(10)
                page.locator('#speakingTossGoal input[value="150"]').check()
                expect(page.locator('#speakingTossGoalNote li.selected')).to_contain_text('IH · 140–150점')
                for width,height in ((320,740),(390,844),(844,360),(1280,800)):
                    page.set_viewport_size({'width':width,'height':height})
                    check_action_sizes()
                    expect(page.locator('#speakingBeginExam')).to_be_in_viewport()
                page.set_viewport_size({'width':390,'height':844})
                expect(page.locator('#speakingOrientation')).to_be_visible()
                page.locator('#speakingVoiceChoice').check()
                page.locator('#speakingAutoTranscribe').check()
                page.locator('#speakingBeginExam').click()
                expect(page.locator('#speakingQuestionNumber')).to_have_text('1 / 11')
                first_mock_prompt=page.locator('#speakingPrompt').text_content()
                size=page.get_by_label('읽기 글자 크기',exact=True)
                expect(size).to_be_visible()
                size.select_option('32')
                expect(page.locator('#speakingPrompt')).to_have_css('font-size','32px')
                size.select_option('22')
                if os.environ.get('STUDENT_UX_SCREENSHOTS'):
                    dest=Path(os.environ['STUDENT_UX_SCREENSHOTS']);dest.mkdir(parents=True,exist_ok=True)
                    page.screenshot(path=str(dest/'exam-mobile.png'),animations='disabled')
                def timed_question(number, prep, answer, reading=0):
                    expect(page.locator('#speakingQuestion .notebook-quick-actions,#speakingQuestion .notebook-selection-tools')).to_have_count(0)
                    expect(page.locator('#speakingQuestionNumber')).to_have_text(f'{number} / 11')
                    expect(page.locator('#speakingTimeLimits')).to_be_visible()
                    expect(page.locator('#speakingPrepLimit')).to_have_text(f'{prep}초')
                    expect(page.locator('#speakingAnswerLimit')).to_have_text(f'{answer}초')
                    if number in (3,4):
                        expect(page.locator('#speakingPicture')).to_have_attribute('src',f'/static/toss-picture-{number:02}.webp')
                        expect(page.locator('#speakingPicture')).to_have_js_property('naturalWidth',1200)
                        expect(page.locator('.speaking-picture-example')).to_have_count(0)
                    if reading:
                        expect(page.locator('#speakingReadingLimitRow')).to_be_visible()
                        expect(page.locator('#speakingReadingLimit')).to_have_text(f'{reading}초')
                        expect(page.locator('#speakingPhase')).to_have_text('자료 읽기')
                        expect(page.locator('#speakingPrompt')).to_be_hidden()
                        page.clock.fast_forward(reading*1000+50)
                    else:
                        expect(page.locator('#speakingReadingLimitRow')).to_be_hidden()
                    expect(page.locator('#speakingPhase')).to_have_text('준비 시간')
                    # Questions 8 to 10 are heard only, and the timed exam offers no text button.
                    if number in (8,9,10):
                        expect(page.locator('#speakingPrompt')).to_be_hidden()
                        expect(page.locator('#speakingInformation')).to_be_visible()
                    else:
                        expect(page.locator('#speakingPrompt')).to_be_visible()
                    expect(page.locator('#speakingShowText')).to_be_hidden()
                    expect(page.locator('#speakingAdvance')).to_be_hidden()
                    expect(page.locator('#speakingListen')).to_be_hidden()
                    expect(page.locator('#speakingQuestion .speaking-more')).to_have_count(0)
                    expect(page.locator('#speakingSkip')).to_be_hidden()
                    page.clock.fast_forward(prep*1000+50)
                    expect(page.locator('#speakingPhase')).to_have_text('답변 중')
                    expect(page.locator('#speakingAdvance')).to_be_hidden()
                    expect(page.locator('#speakingSkip')).to_be_hidden()
                    expect(page.locator('#speakingPracticeReview')).to_be_hidden()
                    expect(page.locator('#speakingAnswerLimit')).to_have_text(f'{answer}초')
                    page.clock.fast_forward(answer*1000+50)
                    page.clock.run_for(100)
                timed_question(1,45,45)
                exposures = page.evaluate('exposureRequests')
                self.assertTrue(exposures)
                for entry in exposures:
                    self.assertEqual(set(entry), {'exam','account','seed','pending'})
                    self.assertEqual(entry['account'], 'fake-student')
                    self.assertEqual(entry['exam'], 'toss')
                    for key in entry['seed'] + entry['pending']:
                        self.assertRegex(key, r'^toss:read:[0-9]+$')
                self.assertEqual(page.evaluate('sent.length'),0)  # full exam does not transfer replies before review
                timed_question(2,45,45)
                expect(page.locator('#speakingPicture')).to_be_visible()
                for width,height in ((320,740),(844,360),(1280,800)):
                    page.set_viewport_size({'width':width,'height':height})
                    self.assertTrue(page.locator('#speakingSimulationPanel').evaluate(
                        'el=>el.scrollWidth<=el.clientWidth+2'))
                for number,prep,answer,reading in (
                        (3,45,30,0),(4,45,30,0),(5,3,15,0),(6,3,15,0),(7,3,30,0),
                        (8,3,15,45),(9,3,15,0),(10,3,30,0),(11,45,60,0)):
                    self.assertEqual(page.evaluate('sent.length'),0)
                    timed_question(number,prep,answer,reading)
                self.assertEqual(page.evaluate("spoken.find(x=>x.text.includes('Could you tell me')).text.split('Could you tell me').length"),3)
                # Each part is explained once, before its first question.
                guides=page.evaluate("[...new Set(spoken.map(x=>x.text).filter(x=>/^Questions? \\d/.test(x)).map(x=>x.split('.')[0]))]")
                self.assertEqual(guides,['Questions 1 and 2','Questions 3 and 4','Questions 5 to 7','Questions 8 to 10','Question 11'])
                self.assertTrue(page.evaluate("spoken.every(x=>x.voice==='male'&&x.tone==='toss-instructions')"))
                self.assertEqual(page.evaluate("spoken.find(x=>x.text.includes('Could you tell me')).text.split('\\n').length"),2)
                self.assertEqual(page.evaluate("notices.slice(0,2)"),['listening','speakingExam'])
                expect(page.locator('#speakingSummary')).to_have_text('11 / 11문항 녹음 완료')
                self.assertEqual(page.locator('#speakingRecordings audio').count(),11)
                # The report comes first, so a full exam opens with its answers folded.
                expect(page.locator('#speakingReport')).to_be_visible()
                self.assertEqual(page.locator('#speakingRecordings > details[open]').count(),0)
                page.locator('#speakingToggleAll').click()
                expect(page.get_by_role('button',name='발음 피드백',exact=True)).to_have_count(0)
                # The two read passages keep their recordings, without a transcript or AI edits.
                reading = page.locator('#speakingRecordings > details').first
                expect(reading.locator('audio')).to_be_visible()
                expect(reading.locator('textarea')).to_be_hidden()
                expect(reading.get_by_role('button',name='AI 다듬기',exact=True)).to_have_count(0)
                expect(reading.get_by_role('button',name='텍스트 변환',exact=False)).to_have_count(0)
                # Reports are behind ⋯, only after the timed exam.
                expect(reading.get_by_role('button',name='신고하기')).to_be_hidden()
                reading.get_by_label('문항 메뉴').click()
                expect(reading.get_by_role('button',name='신고하기')).to_be_visible()
                page.keyboard.press('Escape')
                expect(reading.get_by_role('button',name='신고하기')).to_be_hidden()
                first = page.locator('#speakingRecordings > details').nth(2)
                expect(page.locator('#speakingBatchStatus')).to_contain_text('0/9 완료')
                expect(page.locator('#speakingFocusSummary')).to_be_hidden()  # The report already leads.
                self.assertEqual(page.locator('#speakingRecordings > details[open]').count(),11)
                # Real exam tools are per question, only here at the end. A
                # failed transcription must not block saving a partial answer.
                expect(page.locator('#speakingRecordings .speaking-review-actions .notebook-quick-actions')).to_have_count(11)
                first.locator('.speaking-review-actions .notebook-quick-actions').get_by_role('button',name='오답노트에 추가',exact=True).click()
                failed_note=page.evaluate('mistake')
                self.assertEqual((failed_note['source_exam'],failed_note['source_mode'],failed_note['source_question']),
                                 ('toss','exam',3))
                self.assertEqual(failed_note['source_prompt'],first.locator('.speaking-review-prompt').text_content())
                self.assertEqual(failed_note['before'],'I visit the cafe every Friday.')
                self.assertFalse(failed_note['after'])
                expect(first.locator('textarea')).to_have_value('I visit the cafe every Friday.')
                expect(first.get_by_text('Test interruption',exact=False)).to_be_visible()
                expect(first.get_by_role('button',name='AI 다듬기',exact=True)).to_be_disabled()
                self.assertEqual(page.evaluate('sent.map(x=>x.audio)'),['1-1','1-2'])
                page.locator('#speakingTranscribeAll').click()
                expect(page.locator('#speakingBatchStatus')).to_have_text('9문항 음성 변환 완료')
                expect(first.locator('textarea')).to_have_value('I visit the cafe every Friday. It is relaxing.')
                # One consent covers one analysis and the saves. Later saves keep the stored audio.
                page.wait_for_function("saves.at(-1)?.band==='120–160'")
                self.assertEqual(page.evaluate('estimates.length'),1)
                self.assertTrue(page.evaluate("saves[0].answers.every(a=>a.audio)&&saves.slice(1).every(s=>s.keep&&s.answers.every(a=>!a.audio))"))
                self.assertEqual(page.evaluate("notices.filter(x=>x!=='listening')"),['speakingExam','speaking'])
                self.assertEqual(page.evaluate("sent.filter(x=>x.audio==='1-1').length"),1)
                self.assertEqual(page.evaluate("sent.filter(x=>x.audio==='1-2').length"),2)
                def expect_shadowing(review,text=None):
                    toggle=review.locator('.speaking-answer-practice button.study-shadow-toggle')
                    state='false' if text is None else 'true'
                    expect(toggle).to_have_attribute('aria-pressed',state)
                    expect(toggle).to_have_attribute('aria-expanded',state)
                    host=review.locator('.speaking-answer-practice .source-study-player')
                    if text is None:
                        expect(host).to_be_hidden()
                        expect(host).to_be_empty()
                    else:
                        expect(host).to_be_visible()
                        expect(host).to_have_text(text)
                def select_passage(passage,start,end):
                    passage.evaluate("""(el, offsets) => {
                        const node=el.firstChild;
                        window.getSelection().setBaseAndExtent(node,offsets[0],node,offsets[1]);
                    }""",[start,end])
                answer_review=page.locator('#speakingRecordings > details').nth(3)
                answer_toggle=answer_review.locator('.speaking-answer-practice .study-shadow-toggle')
                expect_shadowing(answer_review)
                answer_toggle.click()
                expect_shadowing(answer_review,'I visit the cafe every Friday.')
                answer_toggle.click()
                expect_shadowing(answer_review)
                first.get_by_role('button',name='AI 다듬기',exact=True).click()
                expect(first.get_by_role('heading',name='After Edit',exact=True)).to_be_visible()
                expect(first.get_by_role('heading',name='AI 추천 답변 · 150점',exact=True)).to_be_visible()
                expect(first.locator('.speaking-corrected-answer')).to_contain_text('I visit a cafe')
                pair_actions=first.locator('.speaking-ai-feedback li .notebook-quick-actions')
                pair_actions.get_by_role('button',name='단어장에 추가',exact=True).click()
                self.assertEqual(page.evaluate('vocab.word'),'a cafe')
                self.assertNotIn('source_prompt',page.evaluate('vocab'))
                pair_actions.get_by_role('button',name='오답노트에 추가',exact=True).click()
                self.assertEqual(page.evaluate('[mistake.before,mistake.after,mistake.reason]'),
                                 ['the cafe','a cafe','관사를 확인하세요.'])
                expect(first.locator('.speaking-suggested-answer')).to_contain_text('after work')
                size.select_option('32')
                expect(first.locator('.speaking-suggested-answer')).to_have_css('font-size','32px')
                size.select_option('22')
                self.assertEqual(first.locator('.speaking-ai-feedback li').count(),2)
                self.assertEqual(page.evaluate("sent.find(x=>x.action==='suggest').goal"),'150')
                expect(first.get_by_role('button',name='AI 다듬기',exact=True)).to_be_disabled()
                first.locator('textarea').fill('Changed.')
                expect(first.locator('.speaking-suggested-answer')).to_have_count(0)
                first.locator('.speaking-review-actions .notebook-quick-actions').get_by_role('button',name='오답노트에 추가',exact=True).click()
                self.assertEqual(page.evaluate('[mistake.before,mistake.after,mistake.reason]'),['Changed.','',''])
                first.locator('textarea').fill('I visit the cafe every Friday. It is relaxing.')
                expect(first.locator('.speaking-suggested-answer')).to_be_visible()
                expect(first.get_by_role('button',name='AI 다듬기',exact=True)).to_be_disabled()
                page.locator('#speakingAnalyzeAll').click()
                expect(page.locator('#speakingBatchStatus')).to_have_text('9문항 AI 피드백 완료')
                self.assertEqual(page.locator('#speakingRecordings .speaking-suggested-answer').count(),9)
                check_action_sizes()
                for number,phrase in ((3,'whiteboard'),(4,'a café')):
                    reviewed=page.locator('#speakingRecordings > details').nth(number-1)
                    expect(reviewed.locator('img.speaking-picture')).to_have_attribute('src',f'/static/toss-picture-{number:02}.webp')
                    expect(reviewed.locator('.speaking-picture-example')).to_be_hidden()
                    reviewed.get_by_role('button',name='예시 답변 펼치기').click()
                    expect(reviewed.locator('.speaking-picture-example')).to_contain_text(phrase)
                self.assertTrue(page.evaluate("sent.some(x=>x.action==='suggest'&&x.context.includes('four adults'))"))
                self.assertTrue(page.evaluate("sent.some(x=>x.action==='suggest'&&x.context.includes('five adults'))"))
                expect(page.locator('#speakingFocusSummary')).to_contain_text('문법 · 9문항')
                expect(page.locator('#speakingFocusSummary')).to_contain_text('구체적인 근거 · 9문항')
                expect(page.locator('#speakingFocusSummary')).to_contain_text('관사를 확인하세요.')
                self.assertEqual(page.evaluate('sent.length'),20)
                # A selection in another answer must not replace this answer's model text.
                select_passage(first.locator('.speaking-corrected-answer'),8,14)
                answer_toggle.click()
                expect_shadowing(answer_review,'I visit the cafe every Friday.')
                first.locator('textarea').evaluate('e=>{e.focus();e.setSelectionRange(8,16)}')
                first.locator('.speaking-answer-practice .study-shadow-toggle').click()
                expect_shadowing(first,'the cafe')
                expect_shadowing(answer_review)
                select_passage(answer_review.locator('.speaking-suggested-answer'),28,38)
                suggested=answer_review.locator('.speaking-ai-feedback .speaking-passage').last
                suggested.get_by_role('button',name='Shadowing',exact=True).click()
                expect(suggested.locator('.source-study-player')).to_have_text('after work')
                expect_shadowing(first)
                self.assertEqual(page.evaluate('sent.length'),20)
                page.locator('#speakingToggleAll').click()
                expect(suggested.locator('.source-study-player')).to_be_empty()
                expect_shadowing(answer_review)
                self.assertEqual(page.locator('#speakingRecordings > details[open]').count(),0)
                page.locator('#speakingToggleAll').click()
                self.assertEqual(page.locator('#speakingRecordings > details[open]').count(),11)
                page.evaluate("student={id:'different-student'};window.studioSpeakingSimulation.sync()")
                expect(page.locator('#speakingSetup')).to_be_visible()
                self.assertEqual(page.locator('#speakingRecordings audio').count(),0)
                self.assertEqual(page.evaluate('stopped'),1)  # One microphone for the check and all 11 answers.
                page.locator('[data-speaking-exam=opic]').click()
                page.locator('#speakingStart').click()
                expect(page.locator('#speakingSurveyCount')).to_have_text('1 / 7')
                for _ in range(7):
                    page.locator('#speakingSurveyOptions input').first.check()
                    page.locator('#speakingSurveyNext').click()
                page.locator('#speakingAssessmentOptions input').nth(2).check()
                page.locator('#speakingOpicGoal input[value=IH]').check()
                expect(page.locator('#speakingOpicGoalNote')).to_contain_text('예상 밖')
                expect(page.locator('#speakingOrientation')).to_be_visible()
                page.locator('#speakingVoiceChoice').check()
                page.locator('#speakingAutoTranscribe').check()
                page.locator('#speakingBeginExam').click()
                expect(page.locator('#speakingQuestionNumber')).to_have_text('1 / 15')
                expect(page.locator('#speakingQuestion .notebook-quick-actions,#speakingQuestion .notebook-selection-tools')).to_have_count(0)
                expect(page.locator('#speakingTimeLimits')).to_be_hidden()
                expect(page.locator('#speakingPrompt')).to_be_hidden()
                expect(page.locator('#speakingPrompt')).to_have_text('To begin, please introduce yourself.')
                self.assertEqual(page.evaluate("spoken.find(x=>x.text.includes('introduce yourself')).voice"),'jenny')
                self.assertEqual(page.evaluate("spoken.find(x=>x.text.includes('introduce yourself')).tone"),'opic-interview')
                original_viewport = page.viewport_size
                for width, height in ((320, 740), (390, 844), (844, 390), (1280, 800)):
                    page.set_viewport_size({'width':width, 'height':height})
                    check_action_sizes()
                page.set_viewport_size(original_viewport)
                expect(page.locator('#speakingListen')).to_contain_text('1/2')
                page.locator('#speakingListen').click()
                expect(page.locator('#speakingListen')).to_be_disabled()
                self.assertEqual(page.evaluate("spoken.filter(x=>x.text.includes('introduce yourself')).length"),1)
                # After the second listen the answer starts by itself.
                expect(page.locator('#speakingInterviewNote')).to_contain_text('뒤 녹음이 시작돼요')
                page.clock.run_for(1300)
                expect(page.locator('#speakingPhase')).to_contain_text('답변 중')
                expect(page.locator('#speakingInterviewNote')).to_contain_text('듣고 있어요')
                expect(page.locator('#speakingAdvance')).to_have_text('다음')
                expect(page.locator('#speakingAdvance')).to_be_enabled()
                expect(page.locator('#speakingSkip')).to_be_hidden()
                expect(page.locator('#speakingPracticeReview')).to_be_hidden()
                page.clock.fast_forward(130000)
                expect(page.locator('#speakingPhase')).to_contain_text('답변 중')
                page.locator('#speakingAdvance').click()
                page.clock.run_for(100)
                for number in range(2, 8):
                    expect(page.locator('#speakingQuestionNumber')).to_have_text(f'{number} / 15')
                    expect(page.locator('#speakingQuestionType')).to_have_text('1st Session')
                    expect(page.locator('#speakingAdjustment')).to_be_hidden()
                    expect(page.locator('#speakingSkip')).to_have_text('건너뛰기')
                    expect(page.locator('#speakingSimulationPanel')).to_have_class(re.compile('speaking-exam-active'))
                    expect(page.locator('#myLessonTabs')).to_be_hidden()
                    expect(page.locator('.speaking-interview')).to_be_visible()
                    if number==2:
                        # Without a replay, recording starts five seconds after the question.
                        expect(page.locator('#speakingInterviewNote')).to_contain_text('다시 들으려면')
                        page.clock.run_for(5300)
                        expect(page.locator('#speakingPhase')).to_contain_text('답변 중')
                        page.locator('#speakingAdvance').click()
                        page.clock.run_for(100)
                        continue
                    # The timed exam never offers the text of a question that can be heard.
                    expect(page.locator('#speakingShowText')).to_be_hidden()
                    page.locator('#speakingSkip').click()
                expect(page.locator('#speakingAdjustment')).to_be_visible()
                expect(page.locator('#speakingAdjustment')).to_contain_text('1차 7문항')
                page.locator('[data-speaking-adjustment="-1"]').click()
                expect(page.locator('#speakingQuestionNumber')).to_have_text('8 / 12')
                expect(page.locator('#speakingQuestionType')).to_have_text('2nd Session')
                page.locator('#speakingAdvance').click()
                expect(page.locator('#speakingPhase')).to_contain_text('답변 중')
                page.evaluate("currentStudioView='profile';window.studioSpeakingSimulation.sync()")
                expect(page.locator('#speakingSetup')).to_be_visible()
                self.assertEqual(page.evaluate('stopped'),2)
                # Practice answers can be analyzed and retried immediately, without exposing
                # these controls during the real simulation or repeating existing AI feedback.
                page.evaluate("student={id:'fake-student'};currentStudioView='myLessons';window.studioSpeakingSimulation.sync()")
                page.locator('[data-speaking-mode=practice]').click()
                page.locator('[data-speaking-exam=toss]').click()
                page.locator('#speakingStart').click()
                page.locator('#speakingTossGoal input[value=\"160\"]').check()
                page.locator('#speakingVoiceChoice').check()
                page.locator('#speakingAutoTranscribe').check()
                page.locator('#speakingBeginExam').click()
                practice_prompt=page.locator('#speakingPrompt').text_content()
                self.assertNotEqual(practice_prompt,first_mock_prompt)
                question_notes=page.locator('#speakingQuestion .notebook-quick-actions')
                self.assert_notebook_icons(question_notes, ['vocab', 'mistake'])
                self.assertTrue(question_notes.evaluate('''row=>{
                    const [a,b]=[...row.children].map(el=>el.getBoundingClientRect());
                    return a.height===44 && b.height===44 && a.width===44 && b.width===44 && b.left-a.right===8 &&
                        row.querySelector('[data-notebook-action=vocab] svg') && !!row.querySelector('[data-notebook-action=mistake] svg');
                }'''))
                question_notes.get_by_role('button',name='오답노트에 추가',exact=True).click()
                practice_note=page.evaluate('mistake')
                self.assertEqual((practice_note['source_mode'],practice_note['source_question'],practice_note['source_prompt']),
                                 ('practice',1,practice_prompt))
                self.assertEqual(practice_note['before'],'')
                page.locator('#speakingAdvance').click()
                expect(question_notes).to_have_count(0)
                page.locator('#speakingAdvance').click()
                expect(page.locator('#speakingPhase')).to_have_text('답변 중')
                check_action_sizes()
                expect(page.locator('#speakingAdvance')).to_have_text('녹음 완료')
                expect(page.locator('#speakingSkip')).to_be_hidden()
                expect(page.locator('#speakingPracticeReview')).to_be_hidden()
                page.locator('#speakingAdvance').click()
                page.clock.run_for(100)
                expect(page.locator('#speakingPracticeReview')).to_be_visible()
                expect(page.locator('#speakingQuestionNumber')).to_have_text('1 / 11')
                expect(page.locator('#speakingPracticeNext')).to_have_text('다음 문항')
                check_action_sizes()
                practice=page.locator('#speakingPracticeContent')
                # Read aloud is checked by sound only.
                expect(practice.locator('textarea')).to_be_hidden()
                for name in ('텍스트 변환','AI 다듬기'):
                    expect(practice.get_by_role('button',name=name,exact=True)).to_have_count(0)
                practice.locator('.notebook-quick-actions').get_by_role('button',name='오답노트에 추가',exact=True).click()
                self.assertEqual(page.evaluate('[mistake.source_id,mistake.before,mistake.after]'),
                                 [practice_note['source_id'],'',''])
                pronunciation = practice.get_by_role('button',name='발음 피드백',exact=True)
                expect(pronunciation).to_be_enabled()
                before_pronunciation=page.evaluate("sent.filter(x=>x.mode==='speaking-read-aloud').length")
                pronunciation.click()
                expect(pronunciation).to_be_enabled()
                self.assertEqual(page.evaluate("sent.filter(x=>x.mode==='speaking-read-aloud').length"),before_pronunciation)
                page.evaluate('allowPronunciation=true')
                pronunciation.click()
                expect(practice.locator('.speaking-pronunciation-feedback')).to_contain_text('발음 정확도')
                expect(practice.locator('.speaking-pronunciation-feedback')).to_contain_text('유창성')
                expect(practice.locator('.speaking-pronunciation-feedback')).to_contain_text('최대 30초')
                expect(practice.locator('.speaking-pronunciation-feedback')).not_to_contain_text('완성도')
                expect(pronunciation).to_be_disabled()
                self.assertEqual(page.evaluate("sent.filter(x=>x.mode==='speaking-read-aloud').at(-1)"),{'mode':'speaking-read-aloud','audio':'bounded-audio','consent':True,'reference':practice_prompt})
                self.assertIn('shadowing',page.evaluate('notices'))
                shadow=practice.locator('.speaking-answer-practice .study-shadow-toggle')
                shadow.click()
                expect_shadowing(practice,practice_prompt)
                shadow.click()
                page.locator('#speakingPracticeNext').click()
                for number in (2,3,4):
                    expect(question_notes).to_have_attribute('aria-label',f'{number}번 노트')
                    if number in (3,4):
                        expected_photo='supermarket' if number==3 else 'library'
                        expect(page.locator('#speakingPicture')).to_have_attribute('src',f'/static/toss-pictures/{expected_photo}.webp')
                    page.locator('#speakingSkip').click()
                expect(page.locator('#speakingQuestionNumber')).to_have_text('5 / 11')
                page.locator('#speakingAdvance').click()
                page.locator('#speakingAdvance').click()
                expect(page.locator('#speakingPhase')).to_have_text('답변 중')
                page.locator('#speakingAdvance').click()
                page.clock.run_for(100)
                expect(page.locator('#speakingPracticeReview')).to_be_visible()
                expect(practice.locator('textarea')).to_have_value('I visit the cafe every Friday.')
                practice_prompt=practice.locator('.speaking-review-prompt').text_content()
                practice.get_by_role('button',name='AI 다듬기',exact=True).click()
                expect(practice.get_by_role('heading',name='After Edit',exact=True)).to_be_visible()
                expect(practice.get_by_role('heading',name='AI 추천 답변 · 160점',exact=True)).to_be_visible()
                expect(practice.locator('.speaking-suggested-answer')).to_contain_text('after work')
                expect(shadow).to_have_attribute('data-action-icon','practice')
                expect(shadow).to_have_css('font-size','0px')
                self.assertGreater(shadow.bounding_box()['width'],44)  # Icon and written label.
                self.assertTrue(shadow.evaluate("el=>Math.abs(el.getBoundingClientRect().right-el.closest('.source-study-actions').getBoundingClientRect().right)<1"))
                expect(practice.get_by_label('My answer',exact=True)).to_be_editable()
                expect(practice.locator('textarea')).to_be_editable()
                expect(practice.locator('label').filter(has_text='My answer')).to_have_text('My answer')
                shadow.click()
                expect_shadowing(practice,'I visit the cafe every Friday.')
                shadow.click()
                expect_shadowing(practice)
                select_passage(practice.locator('.speaking-review-prompt'),0,12)
                shadow.click()
                expect_shadowing(practice,practice_prompt[:12].strip())
                first_take = practice.locator('audio').get_attribute('src')
                page.locator('#speakingRetry').click()
                expect(page.locator('.speaking-passage .source-study-player:visible')).to_have_count(0)
                expect(page.locator('#speakingQuestionNumber')).to_have_text('5 / 11')
                self.assertEqual(practice.locator('audio').count(),0)
                expect(practice.get_by_role('button',name='발음 피드백',exact=True)).to_have_count(0)
                page.locator('#speakingAdvance').click()
                page.locator('#speakingAdvance').click()
                expect(page.locator('#speakingPhase')).to_have_text('답변 중')
                page.locator('#speakingAdvance').click()
                page.clock.run_for(100)
                expect(page.locator('#speakingPracticeReview')).to_be_visible()
                expect(practice.locator('textarea')).to_have_value('I visit the cafe every Friday.')
                pair = practice.locator('.sk-pair')
                expect(pair.locator('audio[aria-label="Before"]')).to_have_attribute('src',first_take)
                expect(pair.locator('audio[aria-label="After"]')).not_to_have_attribute('src',first_take)
                expect(pair.get_by_label('My answer',exact=True)).to_be_editable()
                # Each model answer owns its target, including when another answer was selected.
                practice.get_by_role('button',name='AI 다듬기',exact=True).click()
                expect(practice.locator('.speaking-suggested-answer')).to_be_visible()
                models=practice.locator('.speaking-ai-feedback')
                listen=models.get_by_role('button',name='Shadowing',exact=True)
                expect(models.get_by_role('button',name='Practice',exact=True)).to_have_count(0)
                expect(models.get_by_role('button',name='스크랩',exact=True)).to_have_count(2)
                expect(models.get_by_role('button',name='Shadowing',exact=True)).to_have_count(2)
                shadow.click()
                expect_shadowing(practice,'I visit the cafe every Friday.')
                listen.first.click()
                expect_shadowing(practice)
                expect(models.locator('.source-study-player:visible')).to_have_text('I visit a cafe every Friday.')
                models.get_by_role('button',name='스크랩',exact=True).last.click()
                self.assertEqual(page.evaluate('window.saved'),'I visit a cafe every Friday after work.')
                shadow.click()
                expect(models.locator('.source-study-player:visible')).to_have_count(0)
                page.locator('#speakingPracticeNext').click()
                expect(page.locator('.speaking-passage .source-study-player:visible')).to_have_count(0)
                for number in range(6,12):
                    expect(question_notes).to_have_attribute('aria-label',f'{number}번 노트')
                    page.locator('#speakingSkip').click()
                expect(page.locator('#speakingSummary')).to_have_text('2 / 11문항 녹음 완료')
                expect(page.locator('#speakingRecordings .speaking-suggested-answer')).to_have_count(1)
                expect(page.locator('#speakingAnalyzeAll')).to_be_disabled()
                expect(page.locator('#speakingRestart')).to_have_text('새 모의고사')
                expect(page.locator('#speakingFinish')).to_have_text('연습 끝내기')
                expect(page.locator('#speakingExit')).to_be_hidden()
                page.once('dialog', lambda dialog: dialog.dismiss())
                page.locator('#speakingFinish').click()
                expect(page.locator('#speakingReview')).to_be_visible()
                expect(page.locator('#speakingRecordings audio')).to_have_count(2)
                page.once('dialog', lambda dialog: dialog.accept())
                page.locator('#speakingFinish').click()
                expect(page.locator('#speakingSimulationPanel')).to_be_hidden()
                expect(page.locator('#journeyPanel')).to_be_visible()
                expect(page.locator('#journeyPanel')).to_be_focused()
                expect(page.locator('#speakingRecordings audio')).to_have_count(0)
                page.evaluate("activateMyLessonTab('speaking')")
                expect(page.locator('#speakingSetup')).to_be_visible()
                # Declining automatic transfer must not prevent practice or send audio.
                page.evaluate("student={id:'consent-test'};allowSpeaking=false;window.studioSpeakingSimulation.sync()")
                page.locator('#speakingStart').click()
                page.locator('#speakingTossGoal input[value=\"150\"]').check()
                page.locator('#speakingAutoTranscribe').uncheck()
                page.locator('#speakingBeginExam').click()
                for number in range(1,5):
                    expect(page.locator('#speakingQuestionNumber')).to_have_text(f'{number} / 11')
                    page.locator('#speakingSkip').click()
                page.locator('#speakingAdvance').click()
                page.locator('#speakingAdvance').click()
                expect(page.locator('#speakingPhase')).to_have_text('답변 중')
                before=page.evaluate('sent.length')
                page.locator('#speakingAdvance').click()
                page.clock.run_for(100)
                expect(page.locator('#speakingPracticeReview')).to_be_visible()
                expect(practice.locator('textarea')).to_have_value('')
                expect(practice.get_by_role('button',name='텍스트 변환',exact=True)).to_be_enabled()
                self.assertEqual(page.evaluate('sent.length'),before)
                page.locator('#speakingPracticeNext').click()
                for _ in range(6):
                    page.locator('#speakingSkip').click()
                expect(page.locator('#speakingReview')).to_be_visible()
                page.once('dialog', lambda dialog: dialog.dismiss())
                page.locator('#speakingRestart').click()
                expect(page.locator('#speakingReview')).to_be_visible()
                expect(page.locator('#speakingRecordings audio')).to_have_count(1)
                page.once('dialog', lambda dialog: dialog.accept())
                page.locator('#speakingRestart').click()
                expect(page.locator('#speakingSetup')).to_be_visible()
                expect(page.locator('#speakingStart')).to_be_focused()
                expect(page.locator('#speakingRecordings audio')).to_have_count(0)
                expect(page.locator('#speakingSimulationPanel')).to_be_visible()
                # Practice plays the question first and offers its text behind a button.
                prompt,show=page.locator('#speakingPrompt'),page.locator('#speakingShowText')
                def begin(exam,mode):
                    page.evaluate("id=>{student={id};window.studioSpeakingSimulation.sync()}",exam+'-'+mode)
                    page.locator(f'[data-speaking-mode={mode}]').click()
                    page.locator(f'[data-speaking-exam={exam}]').click()
                    page.locator('#speakingStart').click()
                    for _ in range(7 if exam=='opic' else 0):
                        page.locator('#speakingSurveyOptions input').first.check()
                        page.locator('#speakingSurveyNext').click()
                    if exam=='opic':
                        page.locator('#speakingAssessmentOptions input').nth(2).check()
                    page.locator('#speakingVoiceChoice').check()
                    page.locator('#speakingBeginExam').click()
                begin('opic','practice')
                for _ in range(2):
                    expect(prompt).to_be_hidden()
                    expect(page.locator('.speaking-interview')).to_be_visible()
                    show.click()
                    expect(prompt).to_be_visible()
                    expect(show).to_be_hidden()
                    page.locator('#speakingSkip').click()
                begin('toss','practice')
                for number in range(1,8):
                    expect(page.locator('#speakingQuestionNumber')).to_have_text(f'{number} / 11')
                    expect(prompt).to_be_visible()
                    expect(show).to_be_hidden()
                    page.locator('#speakingSkip').click()
                expect(prompt).to_be_hidden()
                page.locator('#speakingAdvance').click()
                expect(page.locator('#speakingPhase')).to_have_text('자료 읽기')
                expect(prompt).to_be_hidden()
                page.locator('#speakingAdvance').click()
                expect(page.locator('#speakingPhase')).to_have_text('준비 시간')
                expect(prompt).to_be_hidden()
                show.click()
                expect(prompt).to_be_visible()
                # When the sound fails, the timed exam still shows the directions and the question.
                page.evaluate("()=>{requestAzureAudio=async()=>{throw Error('Test voice failure')}}")
                begin('toss','exam')
                expect(page.locator('#speakingPhase')).to_have_text('시험 안내')
                expect(prompt).to_contain_text('Read a text aloud')
                page.clock.run_for(5000)
                expect(page.locator('#speakingPhase')).to_have_text('시험 안내')
                page.clock.run_for(12000)
                expect(page.locator('#speakingPhase')).to_have_text('준비 시간')
                expect(prompt).to_be_visible()
                begin('opic','exam')
                expect(prompt).to_be_visible()
                expect(show).to_be_hidden()
            finally:
                browser.close()

    def test_profile_status_and_mobile_controls(self):
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        profile = (ROOT / 'frontend/pages/teacher-profile.html').read_text()
        profile = profile.replace('class="hidden" id="teacherProfile"', 'id="teacherProfile"', 1)
        nav = re.search(r'<nav aria-label="Main navigation".*?</nav>', source, re.S).group(0)
        footer = re.search(r'<footer.*?</footer>', source, re.S).group(0)
        notices = UI_CONTROLS + (ROOT / 'frontend/js/shared-notifications.js').read_text()
        calendar = STUDIO_DATES + (ROOT / 'frontend/js/workspace-ui.js').read_text().split('// Shared text + icon', 1)[0]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page(viewport={'width':390, 'height':844})
                page.set_content(styles + '<body class="teacher-workspace" data-studio-session-role="teacher">'
                                 + '<header>' + nav + '</header><main class="wrap">' + profile
                                 + '</main>' + footer + '</body>')
                page.evaluate("""() => {
                    for (const id of ['adminCalendarNav','extraNav','accountingNav','teacherMessagesNav',
                                      'teacherReaderNav','teacherProfileNav','teacherLogout']) {
                        const e=document.getElementById(id);
                        e.hidden=false;e.classList.remove('hidden');
                    }
                    document.getElementById('teacherCalendarSyncCard').open=true;
                }""")
                page.add_script_tag(content="""var admin=true,student=null,currentStudioView='teacherProfile';
                    var response={enabled:true,configured:true,pending:0,failed:0,last_synced:0,error:'',reason:''};
                    var api=async()=>response;
                    """ + notices + calendar)
                page.locator('#teacherCalendarCheck').click()
                status = page.locator('#teacherCalendarSyncStatus')
                expect(status).to_have_attribute('data-notice-state','info')
                expect(status).to_contain_text('오류 0건')
                expect(page.locator('.studio-visible-error')).to_be_hidden()
                page.evaluate("response={...response,pending:1,failed:1,error:'Google authorization failed HTTP 401'}")
                page.locator('#teacherCalendarCheck').click()
                expect(status).to_have_attribute('data-notice-state','error')
                expect(page.locator('.studio-visible-error')).to_contain_text('오류 1건')
                page.evaluate("response={...response,pending:0,failed:0,error:''}")
                page.locator('#teacherCalendarCheck').click()
                expect(status).to_have_attribute('data-notice-state','info')
                expect(page.locator('.studio-visible-error')).to_be_hidden()
                for width,height in ((320,740),(390,844),(844,360),(1280,800)):
                    page.set_viewport_size({'width':width,'height':height})
                    self.assertEqual(page.locator('#contactCenterOpen').evaluate(
                        'el=>getComputedStyle(el).position'),'static')
                    self.assertTrue(page.locator('nav.header-nav').evaluate(
                        'el=>el.scrollWidth<=el.clientWidth+2'))
                    expect(page.locator('#teacherProfileNav')).to_be_visible()
                    expect(page.locator('#teacherLogout')).to_be_visible()
            finally:
                browser.close()

    def test_notebook_navigation_and_booking_dock_are_responsive(self):
        shell=(ROOT/'static/index.html').read_text()
        styles=''.join((ROOT/path).read_text() for path in re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',shell))
        learning=(ROOT/'frontend/pages/student-learning.html').read_text()
        booking=(ROOT/'frontend/pages/student-booking.html').read_text()
        source=learning_tools_source()
        controller=source[source.index('function selectNotebookPane('):source.index('function openReadAloud(')]
        workspace=(ROOT/'frontend/js/learning-navigation.js').read_text()
        navigation=workspace[workspace.index('const inNotebook='):workspace.index('function paintLearningTabs(')]
        fixture=("const $=s=>document.querySelector(s);let activeInlineStudy=null;function suspendInlineStudy(){};"
                 "function activateMyLessonTab(){activeLearningTab='vocab'};function canViewMyNotes(){return true};"
                 +navigation+";activeLearningTab='vocab';")
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            try:
                page=browser.new_page()
                page.set_content(styles+'<body><main class="wrap">'+learning+booking+'</main></body>')
                page.evaluate("""()=>{for(const id of ['myLessons','notebookNavigation','notesPanel','student'])document.getElementById(id).classList.remove('hidden')}""")
                page.add_script_tag(content=fixture+controller)
                for width,height in ((320,740),(390,844),(844,360),(1280,800)):
                    page.set_viewport_size({'width':width,'height':height})
                    nav=page.locator('.notebook-navigation')
                    expect(nav.locator('[data-notebook-pane="vocab"]')).to_have_attribute('aria-pressed','true')
                    expect(page.locator('#vocabCard')).to_be_visible()
                    expect(page.locator('#scrapCard')).to_be_hidden()
                    nav.locator('[data-notebook-pane="scrap"]').click()
                    expect(page.locator('#scrapCard')).to_be_visible()
                    expect(page.locator('#vocabCard')).to_be_hidden()
                    expect(nav.locator('[data-notebook-pane="scrap"]')).to_have_attribute('aria-pressed','true')
                    expect(nav.locator('[data-notebook-pane="scrap"]')).to_have_css('background-color','rgb(238, 232, 245)')
                    nav.locator('[data-notebook-pane="vocab"]').click()
                    self.assertTrue(nav.evaluate('e=>e.scrollWidth<=e.clientWidth+1'),(width,nav.evaluate('e=>[e.scrollWidth,e.clientWidth,[...e.children].map(b=>b.offsetWidth)]')))
                    self.assertEqual(page.locator('.booking-action-dock').evaluate('e=>getComputedStyle(e).position'),'static')
                    self.assertTrue(page.locator('.booking-action-dock').evaluate("""e=>e.getBoundingClientRect().top>=document.getElementById('weeklyBooking').getBoundingClientRect().bottom"""))
            finally:
                browser.close()

    def test_student_banner_has_one_readable_button_size(self):
        """Measure the live home and internal header, with the three services and booking in one row."""
        from studio_shortcut_icons import studio_footer_wordmark_webp
        from studio_page import load_studio_page
        from urllib.parse import urlsplit

        html = load_studio_page()
        session = dict(student=dict(id='demo', name='Sample', enrollment_status='active'), teacher=False)

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            # Measure the same lettering as the deployed header, independent of installed system fonts.
            if path.startswith('/static/fonts/') and path.endswith(('.css', '.woff2')):
                return route.fulfill(path=ROOT / 'static/fonts' / Path(path).name)
            if path in ('/static/top-banner.webp', '/static/home-banner-1900x140.webp'):
                return route.fulfill(path=ROOT / path.lstrip('/'))
            if path.startswith('/static/') and path.endswith(('-logo.svg',)):
                return route.fulfill(path=ROOT / path.lstrip('/'), content_type='image/svg+xml')
            if path == '/blissful-footer-wordmark.webp':
                return route.fulfill(content_type='image/webp', body=studio_footer_wordmark_webp())
            if path == '/api/student/passes':
                return route.fulfill(json=dict(orders=[]))
            if path.startswith('/api/'):
                return route.fulfill(json=session if path == '/api/student/me' else {})
            return route.abort()

        with sync_playwright() as p:
            for engine in os.environ.get('STUDY_ENGINES', 'chromium').split(','):
                browser = getattr(p, engine).launch(headless=True)
                try:
                    page = browser.new_page(service_workers='block', viewport=dict(width=1280, height=800))
                    page.route('**/*', serve)
                    page.goto('https://studio.test/?page=home')
                    nav = page.locator('#studioHeaderNav')
                    expect(page.locator('#studentNav')).to_be_visible()
                    expect(page.locator('#account')).to_be_visible()
                    page.evaluate('document.fonts.ready')

                    def surface(control):
                        # Compact controls paint the button inside a full-height hit area.
                        return control.evaluate("""async el => {
                            await Promise.allSettled(el.getAnimations().filter(a=>a.transitionProperty).map(a=>a.finished));
                            const before = getComputedStyle(el, '::before');
                            const s = before.content === 'none' ? getComputedStyle(el) : before;
                            return {fill:s.backgroundColor, border:[s.borderTopColor,s.borderBottomStyle,s.borderBottomWidth]};
                        }""")

                    def check_colors(current):
                        # Each service has its own mark and 수업 예약 a readable tint. Underline the current page without filling the button.
                        page.mouse.move(2, page.viewport_size['height']-2)
                        selectors = ['#dailyNav','#favbreadNav','#studentNav','#bookNav']
                        fills = {}
                        for selector in selectors:
                            control = nav.locator(selector)
                            control.evaluate("e=>e.blur()")
                            fills[selector] = surface(control)['fill']
                        self.assertEqual(fills, {s: 'rgba(0, 0, 0, 0)' for s in selectors})
                        if current:
                            label = nav.locator('#'+current+' .header-menu-label')
                            expect(label).to_have_css('text-decoration-line','underline')
                            expect(label).to_have_css('color','rgb(63, 71, 65)')
                        marks = nav.evaluate('''(nav,selectors)=>selectors.map(s=>[...nav.querySelectorAll(s+'>:is(img,svg)')]
                            .filter(e=>getComputedStyle(e).display!=='none').map(e=>e.getAttribute('src')||'svg'))''', selectors)
                        own = [['/static/toofish-logo.svg'],['/static/favbread-logo.svg'],['svg'],['svg']]
                        self.assertEqual(marks, own)
                        self.assertEqual(nav.locator('#studentNav .header-menu-label').evaluate(
                            "e=>getComputedStyle(e,'::after').content"), 'none')
                        contrast = nav.evaluate('''nav=>{
                            const light=c=>{const v=c.match(/\\d+/g).slice(0,3).map(n=>{n/=255;return n<=.04045?n/12.92:((n+.055)/1.055)**2.4});
                                return .2126*v[0]+.7152*v[1]+.0722*v[2]};
                            const c=getComputedStyle(nav.querySelector('#bookNav>svg'));
                            return (light(c.backgroundColor)+.05)/(light(c.color)+.05)}''')
                        self.assertGreaterEqual(contrast, 4.5)

                    def from_menu(label, target=None):
                        target = target or page
                        target.locator('#studioHeaderMenuToggle').click()
                        target.locator('#studioHeaderNav>.studio-adaptive-menu').get_by_role('button', name=label, exact=True).click()

                    def check_display_labels(container):
                        styles = container.locator('.header-menu-label:visible').evaluate_all("""labels =>
                            labels.map(label => {
                                const style = getComputedStyle(label);
                                return [style.fontFamily, style.fontWeight, style.fontSynthesis];
                            })""")
                        self.assertTrue(styles)
                        for family, weight, synthesis in styles:
                            names = [name.strip().strip("'\"") for name in family.split(',')]
                            self.assertEqual(names[:2], ['Studio Georgia Latin', 'Gowun Dodum'])
                            self.assertEqual(weight, '400')
                            self.assertEqual(synthesis, 'none')

                    def check_student_row(width, height, *, home, scale=1):
                        # Use the visible, closed buttons rather than the dropdown contents or
                        # relative order in the DOM. The bell can move between header and nav.
                        metrics = page.locator('body > header').evaluate("""header => {
                            const box = el => el.getBoundingClientRect();
                            const logo = header.querySelector('#homeNav');
                            const controls = ['#studentNav','#dailyNav','#favbreadNav','#bookNav',
                                '#siteNoticeBell','#studioHeaderMenuToggle'];
                            return {
                                bottom:box(header).bottom, width:box(header).width, logo:box(logo).toJSON(),
                                wordmark:!!logo.querySelector('.studio-compact-wordmark').getClientRects().length,
                                row:controls.map((selector,i)=>{
                                    const el=header.querySelector(selector), b=box(el);
                                    const hit=x=>el.contains(document.elementFromPoint(x,b.y+b.height/2));
                                    const mark=[...el.querySelectorAll('img,svg')].find(e=>e.getClientRects().length), icon=mark?box(mark):null;
                                    const before=getComputedStyle(el,'::before');
                                    const surface=before.content==='none' ? getComputedStyle(el) : before;
                                    const label=el.querySelector('.header-menu-label');
                                    const clipped=!label || !label.getClientRects().length ||
                                        getComputedStyle(label).clipPath==='inset(50%)';
                                    const r=clipped?null:box(label);
                                    return {selector, x:b.left, right:b.right, y:b.top, w:b.width, h:b.height,
                                        icon:icon?icon.width:0, current:el.getAttribute('aria-current')==='page', clipped, text:r && (parseFloat(getComputedStyle(label).fontSize) ? getComputedStyle(label) : getComputedStyle(label,'::after')).fontSize,
                                        radius:surface.borderRadius, faceW:parseFloat(surface.width), faceH:parseFloat(surface.height),
                                        fits:(!icon || (icon.left>=b.left-1 && icon.right<=b.right+1 && icon.top>=b.top-1 &&
                                            icon.bottom<=b.bottom+1)) && (!r || (r.left>=(icon?icon.right:b.left)-1 && r.right<=b.right+1 &&
                                            r.top>=b.top-1 && r.bottom<=b.bottom+1)),
                                        expanded:hit(b.left-2) && (i===controls.length-1 || hit(b.right+2)),
                                        centered:!icon || Math.abs(icon.y+icon.height/2-b.y-b.height/2)<1 &&
                                            (!clipped || Math.abs(icon.x+icon.width/2-b.x-b.width/2)<1),
                                        hit:hit(b.x+b.width/2)};
                                })
                            };
                        }""")
                        row, logo = metrics['row'], metrics['logo']
                        labels = row[:4]  # The three services and booking. Passes and 내 정보 are in ☰.
                        if width <= 600:
                            # Phones: logo, bell and ☰ above. Five equal places, each a name over what it is for, at the foot.
                            bar = page.locator('#studioBottomMenu')
                            expect(bar).to_be_visible()
                            self.assertEqual([b['w'] for b in labels], [0]*4, row)
                            places = bar.locator('button').evaluate_all('''els=>els.map(e=>{const b=e.getBoundingClientRect();
                                return [e.innerText,b.width,b.height,b.bottom,[...e.children].every(c=>{const r=c.getBoundingClientRect();
                                    return r.left>=b.left-1&&r.right<=b.right+1&&r.top>=b.top&&r.bottom<=b.bottom})]})''')
                            self.assertEqual([re.sub(r'\s+', ' ', p[0]) for p in places], ['My Learning', 'Toofish 콘텐츠', 'Favbread 일기', 'Treedays 정원', 'My Profile'])
                            self.assertLessEqual(bar.bounding_box()['height'], 60)
                            self.assertTrue(all(w >= 44 and h >= 44 and bottom <= height and fits for _, w, h, bottom, fits in places), places)
                            self.assertLessEqual(max(p[1] for p in places)-min(p[1] for p in places), 1)
                            self.assertTrue(all(b['w'] == b['h'] == 44 and b['hit'] and b['right'] <= metrics['width']-11 for b in row[4:]), row)
                            self.assertGreater(row[4]['x'], logo['right'])
                            self.assertLessEqual(metrics['bottom'], 64)
                            self.assertTrue(nav.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                            return
                        expect(page.locator('#studioBottomMenu')).to_be_hidden()
                        self.assertEqual(len({b['clipped'] for b in labels}), 1, row)
                        icons_only = labels[0]['clipped']
                        mobile = width <= 760 or (width <= 960 and height <= 500)
                        self.assertEqual(metrics['wordmark'], mobile or not home)
                        if mobile or scale == 2:
                            self.assertTrue(icons_only)
                        elif home or width >= 1000:
                            self.assertFalse(icons_only)
                        if metrics['wordmark']:
                            desktop = width > 960
                            expected_width = 130 if desktop else min(116, max(70, width * .22))
                            self.assertAlmostEqual(logo['width'], expected_width, delta=.1)
                            self.assertEqual(logo['height'], 50 if desktop else 44)
                            self.assertAlmostEqual(metrics['bottom'],64,delta=1)
                            self.assertAlmostEqual(logo['x'],12,delta=1)
                            self.assertAlmostEqual(logo['y']+logo['height']/2,row[0]['y']+row[0]['h']/2,delta=1)
                            self.assertAlmostEqual(row[0]['x']-logo['right'],12,delta=1)
                        else:
                            self.assertAlmostEqual(row[0]['x'],12,delta=1)
                        self.assertAlmostEqual(row[0]['y']-(0 if metrics['wordmark'] else logo['bottom']),10,delta=1)
                        self.assertAlmostEqual(metrics['bottom']-row[-1]['y']-row[-1]['h'],10,delta=1)
                        action_gap = 8 if width <= 540 else 12
                        for left, right in zip(labels, labels[1:]):
                            self.assertAlmostEqual(right['x']-left['right'],action_gap,delta=1,msg=str(row))
                        self.assertGreaterEqual(row[-2]['x']-labels[-1]['right'],action_gap-1, row)
                        self.assertAlmostEqual(row[-1]['x']-row[-2]['right'],6,delta=1)
                        self.assertAlmostEqual(row[-1]['right'],metrics['width']-12,delta=1)
                        self.assertLessEqual(max(b['y'] for b in row)-min(b['y'] for b in row),1,row)
                        self.assertTrue(all(b['h']==44 and b['hit'] and b['fits'] and b['centered'] for b in row),row)
                        self.assertTrue(nav.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                        for button in row:
                            circular = button['selector'] in ('#siteNoticeBell','#studioHeaderMenuToggle')
                            self.assertEqual(button['radius'],'50%' if circular else '8px',button)
                            if icons_only or circular:
                                self.assertAlmostEqual(button['faceW'],button['faceH'],delta=1,msg=str(button))
                                self.assertAlmostEqual(button['faceW'],button['w'],delta=1,msg=str(button))
                        if icons_only:
                            available = metrics['width']-24-(logo['width']+12 if metrics['wordmark'] else 0)
                            target = min(44, (available - 5*action_gap - 6)/7)
                            for button in row:
                                self.assertAlmostEqual(button['w'],target,delta=.2,msg=str(button))
                            self.assertEqual({b['icon'] for b in labels},{26},row)
                            if width<=540:
                                # Each button extends into its own half of the adjacent gaps.
                                self.assertTrue(all(b['expanded'] for b in row),row)
                        else:
                            self.assertEqual({b['text'] for b in labels}, {f'{16*scale}px'}, row)
                            # Plain names; only the open place carries its mark.
                            self.assertEqual([b['icon'] for b in labels], [26*scale for b in labels], row)
                            self.assertTrue(all(44 <= b['w'] < 140 for b in labels),row)
                            for selector in ('#studentNav','#favbreadNav','#bookNav'):
                                control = nav.locator(selector)
                                expect(control).to_have_css('padding-left','5px')
                                expect(control).to_have_css('padding-right','5px')
                                expect(control).to_have_css('column-gap','4px')
                            check_display_labels(nav)

                    for width, height, scale in [(1280,800,1),(987,700,1),(932,430,1),(844,390,1),(790,640,1),
                                                 (761,800,1),(760,800,1),(390,844,1),(320,740,1),
                                                 (390,844,2),(1280,800,2),(1280,800,1)]:
                        page.set_viewport_size(dict(width=width, height=height))
                        page.evaluate("s=>document.documentElement.style.fontSize=(16*s)+'px'", scale)
                        page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                        with self.subTest(engine=engine, width=width, scale=scale):
                            if os.environ.get('STUDY_SCREENSHOTS') and width in (987,790,390):
                                path = Path(os.environ['STUDY_SCREENSHOTS']) / f'header-{engine}-{width}-{scale}.png'
                                nav.screenshot(path=str(path), animations='disabled')
                            check_student_row(width, height, home=True, scale=scale)
                            if width > 600:
                                for key, name in [('dailyNav','Toofish'),('studentNav','My Learning'),
                                                  ('favbreadNav','Favbread'),('bookNav','수업 예약')]:
                                    expect(nav.locator('#'+key)).to_have_accessible_name(name)
                        if width in (390,987):
                            toggle = page.locator('#studioHeaderMenuToggle')
                            toggle.click()
                            menu = nav.locator('.studio-adaptive-menu')
                            for dest in ('studentLogout',):
                                expect(menu.locator(f'[data-overflow-source="{dest}"]')).to_be_visible()
                            expect(menu).to_have_css('background-color','rgb(255, 255, 255)')
                            self.assertEqual(surface(toggle)['fill'], 'rgba(238, 232, 245, 0.92)')
                            expect(menu.locator('[data-shortcut]')).to_have_count(8 if width <= 600 else 5)
                            expect(menu.get_by_role('button',name='고객센터',exact=True)).to_be_visible()
                            if width<=760:
                                expect(menu.locator('[data-shortcut="messages"]')).to_be_visible()
                            expect(menu.locator('summary')).to_have_count(0)
                            for moved in ('studentNav', 'profileNav'):
                                expect(menu.locator(f'[data-overflow-source={moved}]')).to_have_count(0)
                            if scale == 1:
                                # A phone's ☰ also holds every seldom used button, and scrolls inside when it is longer than the screen.
                                self.assertLess(menu.bounding_box()['height'], height if width <= 600 else height / 2)
                            anchor = toggle.bounding_box()
                            panel = menu.bounding_box()
                            self.assertAlmostEqual(panel['x']+panel['width'],anchor['x']+anchor['width'],delta=2)
                            self.assertAlmostEqual(panel['y'],anchor['y']+anchor['height']+4,delta=2)
                            check_display_labels(menu)
                            self.assertTrue(menu.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                            page.keyboard.press('Escape')
                            expect(toggle).to_be_focused()
                            expect(toggle.locator('svg')).to_have_css('color', 'rgb(89, 69, 120)')
                    from_menu('프로필')
                    expect(page.locator('#profile')).to_be_visible()
                    from_menu('수강권 충전')
                    expect(page.locator('#passes')).to_be_visible()
                    for width,height in [(320,740),(390,844),(526,740),(761,390),(844,390),(844,800),
                                         (960,800),(961,800),(1000,800),(1280,800),(1920,1080)]:
                        page.set_viewport_size(dict(width=width,height=height))
                        page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                        with self.subTest(engine=engine, width=width, height=height, page='passes'):
                            check_student_row(width, height, home=False)
                        if width == 844:
                            booking = nav.locator('#bookNav')
                            booking.hover()
                            expect(booking.locator('.header-menu-label')).to_have_css('color', 'rgb(89, 69, 120)')
                        if width == 1280:
                            # The member's own photo marks 프로필 in ☰.
                            page.evaluate("""() => {
                                const canvas = document.createElement('canvas');
                                canvas.width = canvas.height = 48;
                                StudioCompactNavigation.setAvatar(canvas.toDataURL('image/jpeg'));
                            }""")
                            page.locator('#studioHeaderMenuToggle').click()
                            profile = nav.locator('.studio-adaptive-menu [data-shortcut=personal]')
                            expect(profile).to_have_accessible_name('프로필')
                            expect(profile.locator('svg')).to_have_count(0)
                            avatar, button = profile.locator('img').bounding_box(), profile.bounding_box()
                            self.assertAlmostEqual(avatar['width'],avatar['height'],delta=.2)
                            self.assertGreaterEqual(avatar['x'],button['x'])
                            self.assertLessEqual(avatar['x']+avatar['width'],button['x']+button['width'])
                            page.keyboard.press('Escape')
                            page.evaluate("StudioCompactNavigation.setAvatar(null)")
                        tabs = () if width <= 600 else ('#dailyNav','#favbreadNav','#studentNav','#bookNav')
                        for selector in ('#siteNoticeBell','#studioHeaderMenuToggle',*tabs):
                            control = page.locator(selector)
                            expect(control).to_have_css('box-shadow', 'none')
                            expect(control).to_have_css('opacity','1')
                            face = surface(control)
                            edge = 'rgba(0, 0, 0, 0)' if selector in tabs else 'rgba(101, 80, 135, 0.25)'
                            self.assertEqual(face['border'], [edge, 'solid', '1px'])
                        check_colors(None)
                    # 수강권 충전 is in ☰, which marks that the open page is one of its own.
                    expect(page.locator('#studioHeaderMenuToggle')).to_have_attribute('data-current-section','')
                    for place in ('studentNav', 'bookNav'):
                        nav.locator('#'+place).click()
                        expect(nav.locator('#'+place)).to_have_attribute('aria-current','page')
                        check_colors(place)
                    from_menu('수강권 충전')
                    for width, scale in ((844,2), (1280,2), (1280,1)):
                        page.set_viewport_size(dict(width=width,height=800))
                        page.evaluate("s=>document.documentElement.style.fontSize=(16*s)+'px'", scale)
                        page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                        expect(nav.locator('#studentNav')).to_have_accessible_name('My Learning')
                        check_student_row(width,800,home=False,scale=scale)
                    page.locator('#studioHeaderMenuToggle').click()
                    expect(nav.locator('[data-overflow-source="studentLogout"]')).to_be_visible()
                    nav.locator('#dailyNav').click()
                    expect(nav.locator('.studio-adaptive-menu')).to_be_hidden()
                    # Wide touch tablets keep the smaller wordmark in landscape.
                    tablet = browser.new_page(service_workers='block', has_touch=True,
                                              viewport=dict(width=1180, height=820))
                    tablet.route('**/*', serve)
                    tablet.goto('https://studio.test/?page=home')
                    from_menu('수강권 충전', tablet)
                    expect(tablet.locator('#passes')).to_be_visible()
                    expect(tablet.locator('#homeNav .studio-compact-wordmark')).to_have_css('width','116px')
                    expect(tablet.locator('#homeNav .studio-compact-wordmark')).to_have_css('height','44px')
                    tablet.close()
                finally:
                    browser.close()

    def test_compact_role_navigation_preserves_all_destinations(self):
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        header = re.search(r'<header>.*?</header>', source, re.S).group(0)
        self.assertNotIn('id="guestTrialNav"',header)
        learning = (ROOT / 'frontend/pages/student-learning.html').read_text()
        controller = UI_CONTROLS + (ROOT / 'frontend/js/compact-navigation.js').read_text()
        roles = (
            ('student', 'studio-member-nav',
             ('studentNav','dailyNav','favbreadNav','bookNav'),
             ('passNav','aboutNav','reviewNav','profileNav','studentLogout')),
            ('teacher', 'teacher-workspace',
             ('adminCalendarNav','extraNav','teacherReaderNav'),
             ('aboutNav','teacherJournalNav','accountingNav','teacherMessagesNav',
              'teacherProfileNav','teacherLogout')),
            ('guest', 'studio-visitor-nav',
             ('aboutNav','headerStudentSignIn'), ('passNav',)),
        )
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                for role, classes, primary, secondary in roles:
                    with self.subTest(role=role):
                        page = browser.new_page(viewport={'width':390,'height':844})
                        page.set_content(styles + f'<body class="{classes}" data-studio-session-role="{role}">'
                                         + header + '<main class="wrap">'
                                         + learning + '</main></body>')
                        page.evaluate("""ids => {
                            for (const el of document.querySelectorAll('nav.header-nav button.link')) {
                                el.hidden=!ids.includes(el.id);
                                el.classList.toggle('hidden',el.hidden);
                            }
                            for (const id of ['myLessons','myLessonTabs','learningInboxOpen','studentReaderOpen','todayLearning']) {
                                const el=document.getElementById(id);
                                el.hidden=false;el.classList.remove('hidden');
                            }
                        }""", list(primary + secondary))
                        page.add_script_tag(content="const config={},publicPage=false;function canViewMyNotes(){return true}"+controller)
                        toggle = page.locator('#studioHeaderMenuToggle')
                        active_view = {'student':'myLessons','teacher':'teacher','guest':'about'}[role]
                        secondary_view = {'student':'student','teacher':'accountingPage','guest':'passes'}[role]
                        secondary_id = {'student':'bookNav','teacher':'accountingNav','guest':'passNav'}[role]
                        counts=[]
                        tab_counts=[]
                        page.evaluate("view=>window.StudioCompactNavigation.sync(view)",secondary_view)
                        for width,height in ((320,740),(390,844),(844,360),(1024,768),(1280,800)):
                            page.set_viewport_size({'width':width,'height':height})
                            page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                            page.wait_for_function("()=>document.getElementById('studioHeaderNav').scrollWidth<=document.getElementById('studioHeaderNav').clientWidth+2")
                            expect(page.locator('#'+secondary_id)).to_have_attribute('aria-current','page')
                            expect(page.locator('#'+secondary_id)).to_be_visible()
                            result=page.locator('#studioHeaderNav').evaluate("""el=>{
                                const sources=[...el.querySelectorAll('.nav-left > button.link,.nav-right > button.link,.header-student-session > button.link')].filter(e=>!e.hidden&&!e.classList.contains('hidden'));
                                const shown=sources.filter(e=>e.getClientRects().length),over=sources.filter(e=>e.hasAttribute('data-adaptive-overflow'));
                                const tops=shown.map(e=>e.getBoundingClientRect().top);
                                return {shown:shown.length,over:over.map(e=>e.id),total:sources.length,oneLine:Math.max(...tops)-Math.min(...tops)<=5,fits:el.scrollWidth<=el.clientWidth+2};
                            }""")
                            counts.append(result['shown'])
                            tabs=page.locator('#myLessonTabs')
                            expect(tabs.locator('#vocabTab')).to_be_visible()
                            tab_counts.append(tabs.locator('button:not(.hidden,[hidden])').count())
                            self.assertTrue(tabs.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                            tops=tabs.locator('button:visible').evaluate_all('es=>es.map(e=>Math.round(e.getBoundingClientRect().top))')
                            self.assertLessEqual(max(tops.count(top) for top in tops),3 if width<=740 else 6)
                            expect(tabs.locator('.studio-adaptive-trigger')).to_have_count(0)
                            self.assertTrue(result['fits'],(role,width,result))
                            self.assertTrue(result['oneLine'],(role,width,result))
                            if role=='teacher' and width<=390:
                                self.assertLessEqual(result['shown'],1,(role,width,result))
                            if role=='teacher':
                                logo = page.locator('#homeNav').bounding_box()
                                self.assertEqual(logo['height'], 50 if width > 960 else 44)
                                self.assertAlmostEqual(logo['x'],12,delta=1)
                                if width > 960:
                                    self.assertGreaterEqual(logo['width'], 130)
                            if role=='student':
                                logo=page.locator('.global-banner').bounding_box()
                                menu=page.locator('#studioHeaderNav').bounding_box()
                                self.assertEqual(result['shown'],4)
                                # The services stand in the row in the bottom menu's order, with nothing behind 커뮤니티.
                                expect(toggle).to_have_attribute('aria-label','더보기')
                                places=[page.locator('#'+dest).bounding_box()['x'] for dest in primary]
                                self.assertEqual(places,sorted(places))
                                for dest in primary:
                                    expect(page.locator('#'+dest)).to_be_visible()
                                self.assertLessEqual({'studentLogout','passNav','reviewNav'},set(result['over']))
                                self.assertAlmostEqual(logo['x'],12,delta=1)
                                if width<=600:
                                    # Labelled tabs span the full row under the logo.
                                    self.assertAlmostEqual(menu['x'],logo['x'],delta=1)
                                    self.assertAlmostEqual(menu['width'],page.evaluate('document.documentElement.clientWidth')-24,delta=1)
                                    self.assertGreater(page.locator('#studentNav').bounding_box()['y'],logo['y']+logo['height']-7)
                                else:
                                    self.assertAlmostEqual(menu['x'],logo['x']+logo['width']+12,delta=1)
                                    self.assertAlmostEqual(menu['y']+menu['height']/2,logo['y']+logo['height']/2,delta=2)
                            heights=page.locator('#studioHeaderNav :is(.nav-left,.nav-right,.header-student-session)>button.link:visible').evaluate_all('es=>es.map(e=>e.getBoundingClientRect().height)')
                            self.assertTrue(min(heights)>=44 and max(heights)-min(heights)<=1,(role,width,heights))
                            self.assertTrue(page.locator('#studioHeaderNav').evaluate("""nav=>[...nav.querySelectorAll('button.link:not([data-header-icon-only])')].filter(b=>b.getClientRects().length&&!b.closest('.studio-adaptive-menu')).every(b=>{
                                const label=b.querySelector('.header-menu-label');if(!label)return true;
                                const a=b.getBoundingClientRect(),r=label.getBoundingClientRect();
                                return r.left>=a.left-1&&r.right<=a.right+1&&r.top>=a.top-1&&r.bottom<=a.bottom+1
                            })"""),(role,width,'navigation label clipped'))
                            self.assertEqual(result['shown']+len(result['over']),result['total'])
                            if result['over']:
                                expect(toggle).to_be_visible()
                                toggle.click()
                                expect(toggle).to_have_attribute('aria-expanded','true')
                                expected_order=['passNav','aboutNav','reviewNav','studentLogout'] if role=='student' else result['over']
                                self.assertEqual(page.locator('.studio-adaptive-menu > [data-overflow-source]').evaluate_all('els=>els.map(e=>e.dataset.overflowSource)'),expected_order)
                                menu = page.locator('#studioHeaderNav .studio-adaptive-menu')
                                expect(menu).to_have_css('width', f'{min(312,width-24)}px' if role=='student' else '220px')
                                expect(menu.locator(".header-menu-label:visible").first).to_have_css("font-size", "17px")
                                self.assertTrue(menu.evaluate("""m => {
                                    const box = m.getBoundingClientRect();
                                    return box.left >= 0 && box.right <= innerWidth && m.scrollWidth <= m.clientWidth &&
                                      [...m.querySelectorAll('button,summary')].filter(b => b.getClientRects().length).every(b =>
                                        b.offsetHeight >= 44 && getComputedStyle(b).borderTopWidth === '0px' &&
                                        b.scrollWidth <= b.clientWidth + 1);
                                }"""), (role, width))
                                if role == 'student':
                                    logout = menu.locator('[data-overflow-source="studentLogout"]')
                                    expect(logout).to_be_visible()
                                    self.assertEqual(logout.evaluate("b=>getComputedStyle(b,'::before').height"), '1px')
                                page.keyboard.press('Escape')
                                expect(toggle).to_be_focused()
                                expect(toggle).to_have_attribute('aria-expanded','false')
                            else:
                                expect(toggle).to_be_hidden()
                        self.assertGreaterEqual(counts[-1],counts[0])
                        self.assertGreaterEqual(counts[2],counts[0])
                        self.assertTrue(all(n==tab_counts[0] for n in tab_counts))
                        self.assertGreaterEqual(tab_counts[0],2)
                        page.set_viewport_size({'width':320,'height':740})
                        page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                        tabs=page.locator('#myLessonTabs')
                        self.assertEqual(tabs.evaluate('e=>getComputedStyle(e).display'),'grid')
                        self.assertTrue(tabs.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                        expect(tabs.locator('#vocabTab')).to_be_visible()
                        expect(tabs.locator('button[data-adaptive-overflow]')).to_have_count(0)
                        chosen=tabs.locator('button:visible').last.get_attribute('id')
                        page.evaluate("""id=>{const el=document.getElementById(id);el.onclick=()=>{
                          for(const item of document.querySelectorAll('#myLessonTabs > button[role=tab]'))item.setAttribute('aria-selected',String(item===el));
                          el.dataset.testActivated='true';
                        }}""",chosen)
                        page.locator('#'+chosen).click()
                        expect(page.locator('#'+chosen)).to_have_attribute('data-test-activated','true')
                        expect(page.locator('#'+chosen)).to_be_visible()
                        page.close()
            finally:
                browser.close()

    def test_mobile_community_and_journal_spacing(self):
        from studio_page import compose_studio_page
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        diary = student_diary_source()
        styles += journal_style_blocks()
        daily = compose_studio_page(ROOT, '<!-- STUDIO_INCLUDE:frontend/pages/daily-beatitudes.html -->').replace(
            'class="hidden" id="dailyBeatitudes"', 'id="dailyBeatitudes"',1)
        daily = daily.replace('<h2>게시글</h2>',
            '<h2>게시글</h2><div id="dailyTopActions"><button>＋ 새 게시글 작성</button></div>',1)
        archive = """<section id="studentJournalPage" class="diary-compact-dialog">
          <div class="journal-heading journal-archive-heading">
            <div class="community-page-heading"><h2>7 Days of Beatitudes</h2><span class="community-intro">일기 모음</span></div>
            <div class="journal-heading-actions">
              <button class="primary">새 일기</button>
            </div></div></section>"""
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                for width,height in ((320,740),(390,844),(844,360),(1280,800)):
                    page = browser.new_page(viewport={'width':width,'height':height})
                    page.set_content(styles+'<main class="wrap">'+daily+archive+'</main>')
                    caption = page.locator('#dailyBeatitudes .community-intro')
                    expect(caption).to_have_text('영어로 만나는 더 넓은 바다')
                    expect(caption).to_be_visible()
                    expect(page.locator('#dailyBeatitudes img.community-title-icon')).to_have_count(1)
                    self.assertTrue(caption.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                    if width >= 390:
                        # At ordinary text size the concise caption fits its available column.
                        self.assertLessEqual(caption.evaluate('e=>e.getBoundingClientRect().height'),
                            caption.evaluate('e=>parseFloat(getComputedStyle(e).lineHeight)')*2+2)
                    for font_size in (16, 32):
                        page.locator('html').evaluate('(e,size)=>e.style.fontSize=size+"px"',font_size)
                        self.assertTrue(caption.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                    page.locator('html').evaluate('e=>e.style.removeProperty("font-size")')
                    for selector in ('.daily-filters','.journal-heading-actions','#dailyFeed > .month'):
                        self.assertTrue(page.locator(selector).evaluate('e=>e.scrollWidth<=e.clientWidth+2'),(width,selector))
                    search = page.locator('#dailySearch')
                    if width <= 844:
                        self.assertGreaterEqual(search.bounding_box()['width'],page.locator('#dailyCategory').bounding_box()['width']*1.8)
                    for button in page.locator('.journal-heading-actions > button').all():
                        self.assertGreaterEqual(button.bounding_box()['height'],44)
                    ys=[element.bounding_box()['y'] for element in page.locator('.journal-heading-actions > *').all()]
                    self.assertLessEqual(max(ys)-min(ys),2,(width,ys))
                    page.close()
            finally:
                browser.close()

    def test_pdf_typewriter_edits_in_original_page_and_highlighter_buttons_are_distinct(self):
        source=(ROOT/'frontend/js/study-source.js').read_text()
        # Everything from the late shared layer on, in page order.
        shell=(ROOT/'static/index.html').read_text()
        names=re.findall(r'STUDIO_INCLUDE:frontend/styles/([^ ]+)',shell)
        start,end=names.index('page-headings-and-notices.html'),names.index('journal-tools.html')
        styles=''.join((ROOT/'frontend/styles'/name).read_text() for name in
                       ('design-tokens.html','layers-09.html',*names[start:end+1]))
        markup=(ROOT/'frontend/pages/teacher-reader.html').read_text()
        palette=re.search(r'<fieldset id="readerHighlightColor".*?</fieldset>',markup,re.S).group(0)
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page=browser.new_page(viewport={'width':390,'height':844})
                page.set_content(styles+"""<main id="teacherReaderPage"><div id="surface" class="reader-pdf-overlay"
                style="position:relative;width:320px;height:440px;border:1px solid #ddd"><span>Original document</span></div>
                <button id="outside">Outside</button>"""+palette+'</main>')
                page.add_script_tag(content="""
                  """ + UI_CONTROLS + """
                  const saved=[];const surface=document.querySelector('#surface');surface.pdfAspect=320/440;
                  function edit(note){openPdfAnnotationEditor({note,surface,words:()=>[],otherNotes:()=>[],isCurrent:()=>true,onSave:async n=>{saved.push(n);return true}})}
                """+source)
                page.evaluate("""()=>{const p=document.querySelector('#readerHighlightColor');p.disabled=false;
                p.querySelectorAll('button').forEach(b=>b.dataset.studyIcon='highlight');edit({kind:'type',x:.2,y:.3})}""")
                field=page.get_by_role('textbox',name='PDF에 직접 글자 입력')
                expect(field).to_be_focused()
                expect(page.locator('dialog.pdf-annotation-editor')).to_have_count(0)
                self.assertTrue(field.evaluate("e=>e.closest('#surface')!==null"))
                rect=page.locator('#surface').bounding_box();box=field.bounding_box()
                self.assertAlmostEqual(box['x']-rect['x'],rect['width']*.2,delta=3)
                self.assertAlmostEqual(box['y']-rect['y'],rect['height']*.3,delta=3)
                field.fill('Inline annotation')
                page.locator('#outside').click()
                expect(field).to_have_count(0)
                self.assertEqual(page.evaluate('saved[0].text'),'Inline annotation')
                page.evaluate('edit(saved[0])')
                expect(field).to_have_value('Inline annotation')
                field.fill('Not saved');field.press('Escape')
                expect(field).to_have_count(0);self.assertEqual(page.evaluate('saved.length'),1)
                # Either side sets the width; the other side and the text focus stay.
                page.evaluate("saved.length=0;edit({kind:'type',x:.2,y:.3})")
                field.fill('A note that is long enough to wrap onto several lines when narrow')
                surface=page.locator('#surface').bounding_box()
                def drag(name,dx):
                    b=page.get_by_role('separator',name=name).bounding_box();x,y=b['x']+b['width']/2,b['y']+b['height']/2
                    page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+dx,y,steps=4);page.mouse.up()
                before=field.bounding_box();drag('오른쪽 폭 조절',100);after=field.bounding_box()
                self.assertAlmostEqual(after['width'],before['width']+100,delta=2)
                self.assertAlmostEqual(after['x'],before['x'],delta=1)
                self.assertLess(after['height'],before['height'])
                expect(field).to_be_focused()
                drag('왼쪽 폭 조절',-40);wide=field.bounding_box()
                self.assertAlmostEqual(wide['x']+wide['width'],after['x']+after['width'],delta=2)
                page.get_by_role('separator',name='오른쪽 폭 조절').press('ArrowLeft')
                expect(field).to_be_visible()
                width=field.bounding_box()['width']/surface['width']
                field.press('Control+Enter')
                expect(field).to_have_count(0)
                self.assertAlmostEqual(page.evaluate('saved[0].width'),width,delta=.01)
                # Reopening keeps the width, also after more text. Only a width change is saved too.
                page.evaluate('edit(saved[0])')
                self.assertAlmostEqual(field.bounding_box()['width']/surface['width'],width,delta=.01)
                field.press('Control+Enter');self.assertEqual(page.evaluate('saved.length'),1)
                page.evaluate('edit(saved[0])');drag('오른쪽 폭 조절',-500)
                field.press('Control+Enter');expect(field).to_have_count(0)
                self.assertAlmostEqual(page.evaluate('saved[1].width'),.08,delta=.001)
                self.assertGreater(page.evaluate('saved[1].height'),page.evaluate('saved[0].height'))
                palette=page.locator('#readerHighlightColor button')
                expect(palette).to_have_count(4)
                colors=palette.evaluate_all('els=>els.map(e=>getComputedStyle(e).backgroundColor)')
                self.assertEqual(len(set(colors)),4)
                for width in (320,390,1280):
                    page.set_viewport_size({'width':width,'height':844})
                    self.assertTrue(page.locator('#readerHighlightColor').evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
            finally:browser.close()

    def test_selected_reader_buttons_share_lavender_and_the_idle_highlighter_is_white(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page=browser.new_page(viewport={'width':1280,'height':700})
                page.set_content(re.sub(r'<script\b.*?</script>','',compose_studio_page(ROOT),flags=re.S))
                page.evaluate("""()=>{const main=document.querySelector('#teacherReaderPage');
                  main.innerHTML=`<div class="reader-workspace"><button class="secondary" id="readerHighlightToggle" data-study-icon="highlight" data-color="yellow"></button>
                  <button class="secondary" id="peer" data-study-icon="type"></button>
                  <div class="reader-settings-panel"><button class="secondary" id="setting" data-study-icon="repeat"></button></div>
                  <button class="secondary" id="readerReadingMore" data-study-icon="tools"></button></div>`;
                  for(let e=main;e;e=e.parentElement){e.classList.remove('hidden');e.hidden=false}}""")
                paint="e=>{const s=getComputedStyle(e);return [s.backgroundColor,s.color,s.borderTopColor]}"
                pen=page.locator('#readerHighlightToggle');stripes=set()
                for color in ('yellow','green','pink','blue'):
                    pen.evaluate('(e,c)=>{e.dataset.color=c;e.ariaPressed=e.ariaExpanded="false"}',color)
                    self.assertEqual(pen.evaluate(paint)[0],page.locator('#peer').evaluate(paint)[0])
                    stripes.add(pen.evaluate("e=>getComputedStyle(e,'::before').backgroundImage"))
                    for state in ('aria-pressed','aria-expanded'):
                        pen.evaluate('(e,s)=>{e.removeAttribute("aria-pressed");e.removeAttribute("aria-expanded");e.setAttribute(s,"true")}',state)
                        self.assertEqual(pen.evaluate(paint),['rgb(238, 232, 245)','rgb(89, 69, 120)','rgb(101, 80, 135)'])
                self.assertEqual(len(stripes),4)
                for name,state in (('peer','aria-pressed'),('setting','aria-pressed'),('readerReadingMore','aria-expanded')):
                    page.locator('#'+name).evaluate('(e,s)=>e.setAttribute(s,"true")',state)
                    self.assertEqual(page.locator('#'+name).evaluate(paint),pen.evaluate(paint),name)
            finally:browser.close()

    def test_reader_public_labels_are_consistent(self):
        pages = ROOT / 'frontend/pages'
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.set_content((pages / 'teacher-reader.html').read_text() +
                                 (pages / 'student-learning.html').read_text())
                expect(page.locator('.reader-page-title')).to_have_text('Reader')
                expect(page.locator('#studentReaderOpen')).to_have_text('Reader')
            finally:
                browser.close()

    def test_clipped_pdf_highlight_return_and_manual_follow_resume(self):
        source = (ROOT / 'frontend/js/study-source.js').read_text()
        with sync_playwright() as p:
            for engine in os.environ.get('STUDY_ENGINES', 'chromium').split(','):
                with self.subTest(engine=engine):
                    browser = getattr(p, engine).launch(headless=True)
                    try:
                        page = browser.new_page(viewport={'width': 600, 'height': 400})
                        page.set_content("""<style>
                        #pane {width:400px;height:240px;overflow:auto;position:relative}
                        .sheet {height:600px;position:relative}
                        .overlay {position:absolute;inset:0;overflow:hidden}
                        .word {position:absolute;top:130px;left:30px;width:80px;height:18px;overflow:hidden}
                        </style><div id="pane"><div class="sheet"></div>
                        <div class="sheet"><div class="overlay"><span class="word">highlight</span></div></div>
                        <div class="sheet"></div></div>""")
                        page.add_script_tag(content=source+"""
                        window.pane=document.querySelector('#pane');
                        window.word=document.querySelector('.word');
                        window.follow=createStudyReadingFollow({target:()=>word,pane:()=>pane,enabled:()=>true});
                        bindStudyFollowGestures(pane,follow);
                        """)
                        self.assertFalse(page.evaluate('studyReadingTargetVisible(word,pane)'))
                        self.assertTrue(page.evaluate('studyScrollTarget(word,pane,{force:true})'))
                        page.wait_for_function('studyReadingTargetVisible(word,pane)')
                        scroll=page.evaluate('pane.scrollTop')
                        page.locator('#pane').dispatch_event('wheel',{'deltaY':-600})
                        page.evaluate('pane.scrollTop=0')
                        page.wait_for_timeout(220)
                        self.assertFalse(page.evaluate('follow.following'))
                        page.locator('#pane').dispatch_event('wheel',{'deltaY':600})
                        page.evaluate('(pos)=>pane.scrollTop=pos',scroll)
                        page.wait_for_function('follow.following')
                        # An inline rich-text highlight and its PDF equivalent must both
                        # stay at the top after a manual return, even in a zoomed view.
                        for zoom in (1,2):
                            result=page.evaluate("""zoom=>{
                                pane.style.zoom=zoom;
                                const range=document.createRange();range.selectNodeContents(word);
                                const top=studyReadingBounds(pane).top;
                                pane.scrollTop+=(word.getBoundingClientRect().top-top-5)/zoom;
                                const before=pane.scrollTop,gap=word.getBoundingClientRect().top-top;
                                const visible=studyReadingTargetVisible(range,pane);
                                studyFollowPlayback(range,'playing',follow,pane);
                                studyFollowPlayback(word,'playing',follow,pane);
                                return {visible,gap,before,after:pane.scrollTop};
                            }""",zoom)
                            self.assertTrue(result['visible'],result)
                            self.assertAlmostEqual(result['gap'],5,delta=1)
                            self.assertEqual(result['before'],result['after'])
                    finally:
                        browser.close()

    def test_landscape_original_pdf_uses_outer_scroll_and_returns_to_current_word(self):
        source = (ROOT / 'frontend/js/study-source.js').read_text()
        with sync_playwright() as p:
            for engine in os.environ.get('STUDY_ENGINES', 'chromium').split(','):
                with self.subTest(engine=engine):
                    browser = getattr(p, engine).launch(headless=True)
                    try:
                        page = browser.new_page(viewport={'width':844,'height':360},
                                                is_mobile=True, has_touch=True)
                        page.set_content("""<meta name="viewport" content="width=device-width,initial-scale=1">
                        <style>
                        body {margin:0} header {height:52px} .reader-control-dock {position:sticky;top:0;height:48px;background:white;z-index:4}
                        #pane {overflow:auto;max-height:220px;width:100%;position:relative}
                        @media (orientation:landscape) and (max-height:540px) {#pane {max-height:none}}
                        .sheet {height:620px;position:relative;margin:0}
                        .overlay {position:absolute;inset:0;overflow:hidden}
                        .word {position:absolute;top:180px;left:40px;height:18px;width:80px;overflow:hidden}
                        </style><header>Reader</header><div class="reader-control-dock"><button id="return" hidden>이어 읽기</button></div>
                        <div id="pane"><div class="sheet"><div class="overlay"><span class="word">first</span></div></div>
                        <div class="sheet"><div class="overlay"><span class="word">current</span></div></div>
                        <div class="sheet"><div class="overlay"><span class="word">next</span></div></div></div>""")
                        page.add_script_tag(content=source+"""
                        window.pane=document.querySelector('#pane');
                        const words=document.querySelectorAll('.word'),back=document.querySelector('#return');
                        window.word=words[1];
                        window.follow=createStudyReadingFollow({target:()=>word,pane:()=>pane,enabled:()=>true,onChange:()=>{back.hidden=follow.following}});
                        bindStudyFollowGestures(document,follow,{pane:()=>pane,capture:true});
                        back.onclick=()=>follow.returnToTarget();
                        window.advance=()=>{word=words[2];if(follow.check())studyScrollTarget(word,pane)};
                        """)
                        self.assertTrue(page.evaluate('pane.scrollHeight===pane.clientHeight'))
                        # In landscape only the actual document scroller can move.
                        self.assertTrue(page.evaluate('studyScrollTarget(word,pane)'))
                        page.wait_for_function('studyReadingTargetVisible(word,pane)')
                        self.assertGreater(page.evaluate('document.scrollingElement.scrollTop'),400)
                        self.assertEqual(page.evaluate('pane.scrollTop'),0)
                        returned=page.evaluate('document.scrollingElement.scrollTop')
                        page.locator('#pane').dispatch_event('touchmove')
                        page.evaluate('window.scrollTo(0,0)')
                        expect(page.locator('#return')).to_be_visible()
                        page.locator('#return').click()
                        expect(page.locator('#return')).to_be_hidden()
                        page.wait_for_function('studyReadingTargetVisible(word,pane)')
                        page.locator('#pane').dispatch_event('wheel',{'deltaY':-700})
                        page.evaluate('window.scrollTo(0,0)')
                        expect(page.locator('#return')).to_be_visible()
                        page.locator('#pane').dispatch_event('wheel',{'deltaY':700})
                        page.evaluate('(pos)=>window.scrollTo(0,pos)',returned)
                        page.wait_for_function('follow.following')
                        page.evaluate('advance()')
                        page.wait_for_function('studyReadingTargetVisible(word,pane)')
                        # When rotating back, the same logic uses the inner pane.
                        page.set_viewport_size({'width':390,'height':740})
                        page.evaluate('window.scrollTo(0,0);studyScrollTarget(word,pane,{force:true})')
                        page.wait_for_function('studyReadingTargetVisible(word,pane)')
                        self.assertGreater(page.evaluate('pane.scrollTop'),400)
                    finally:
                        browser.close()

    def test_return_to_live_highlight_across_nested_and_outer_scroll(self):
        source = (ROOT / 'frontend/js/study-source.js').read_text()
        with sync_playwright() as p:
            for engine in os.environ.get('STUDY_ENGINES', 'chromium').split(','):
                with self.subTest(engine=engine):
                    browser = getattr(p, engine).launch(headless=True)
                    try:
                        page = browser.new_page(viewport={'width':600,'height':400})
                        page.set_content("""<style>
                        html,#pane {scroll-behavior:smooth}
                        body {margin:0}
                        .reader-control-dock {position:sticky;top:0;height:48px;background:white;z-index:4}
                        #pane {height:600px;width:440px;overflow:auto;position:relative}
                        .spacer {height:1160px}
                        .reader-settings-panel {position:fixed;inset:0;background:white;z-index:5}
                        </style><div class="reader-control-dock"><button id="return">이어 읽기</button></div>
                        <div id="pane"><div class="spacer"></div><p id="word">Current highlighted word.</p></div>
                        <div style="height:600px"></div><div class="reader-settings-panel" hidden></div>""")
                        page.add_script_tag(content=source+"""
                        window.pane=document.querySelector('#pane');
                        const word=document.querySelector('#word'),back=document.querySelector('#return');
                        window.range=document.createRange();range.setStart(word.firstChild,8);range.setEnd(word.firstChild,19);
                        window.follow=createStudyReadingFollow({target:()=>range,pane:()=>pane,enabled:()=>true,onChange:()=>{back.hidden=follow.following}});
                        follow.detach();
                        back.onclick=()=>follow.returnToTarget();
                        """)
                        self.assertFalse(page.evaluate('studyReadingTargetVisible(range,pane)'))
                        # The word cannot enter the viewport through inner scrolling alone.
                        self.assertGreater(page.evaluate('range.getBoundingClientRect().bottom-(pane.scrollHeight-pane.clientHeight)'),400)
                        page.locator('#return').click()
                        # Smooth CSS is deliberately present; a return must still be immediate.
                        self.assertTrue(page.evaluate('studyReadingTargetVisible(range,pane)'))
                        self.assertGreater(page.evaluate('pane.scrollTop'),0)
                        self.assertGreater(page.evaluate('document.scrollingElement.scrollTop'),0)
                        expect(page.locator('#return')).to_be_hidden()
                        # When an obstructing panel prevents a successful return, keep the action available.
                        page.evaluate("""()=>{document.querySelector('.reader-settings-panel').hidden=false;follow.detach();
                            document.querySelector('#return').click()}""")
                        self.assertFalse(page.evaluate('follow.following'))
                        expect(page.locator('#return')).to_be_visible()
                        page.evaluate("""()=>{document.querySelector('.reader-settings-panel').hidden=true;
                            document.querySelector('#return').click()}""")
                        self.assertTrue(page.evaluate('follow.following&&studyReadingTargetVisible(range,pane)'))
                    finally:
                        browser.close()

    def test_reader_scrap_sources_and_material_notes(self):
        """Search the actual visible text even if the saved scrap only has a heading."""
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        material = dict(id='mat', title='Winter', text='A snowy winter.', created=1790000000)
        note = dict(id='mn', material_id='mat', expression='A season', meaning='Winter snow.', created=1790000000)
        scraps = [dict(owner='learner', id='heading', kind='scrap', expression='First snow', title='Winter', created=1790000000),
                  dict(owner='learner', id='body', kind='scrap', title='Autumn', text='Falling leaves.', created=1780000000)]

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=load_studio_page())
            if path == '/api/student/me':
                return route.fulfill(json=dict(student=None if teacher else dict(id='learner', name='Test'), teacher=teacher))
            if path.endswith('/materials'):
                return route.fulfill(json=dict(items=[material], item=material, page=1, pages=1, student_notes=[note], lessons=[]))
            if path == '/api/studio/workspace':
                return route.fulfill(json=dict(items=scraps, students=[]))
            if path.startswith('/api/'):
                return route.fulfill(json=dict(items=[], records=[], events=[], voices=[], slots=[], orders=[], students=[]))
            return route.abort()

        def find(root, word):
            toggle = root.locator('.study-shadow-toggle')
            toggle.click()
            root.locator('.reader-dock-settings>summary').click()
            root.get_by_role('button', name='Reader', exact=True).click()
            root.locator('.reader-dock-settings>summary').press('Control+f')
            search = root.locator('.reader-search-tools')
            search.get_by_role('searchbox').fill(word)
            expect(search.locator('output')).to_have_text('1 / 1')
            self.assertEqual(page.evaluate("String([...CSS.highlights.get('studio-reader-match')][0])"), word)
            toggle.click()
            self.assertFalse(page.evaluate("CSS.highlights.has('studio-reader-match')"))

        with sync_playwright() as pw, pw.chromium.launch() as browser:
            for teacher in (False, True):
                page = browser.new_page(service_workers='block')
                page.set_default_timeout(8000)
                page.route('**/*', serve)
                page.goto('https://studio.test/')
                page.wait_for_function('sessionReady')
                if teacher:
                    page.evaluate("openTeacherMaterials('learner','mat')")
                    find(page.locator('#adminMaterialPreview > .source-study-tools'), 'snowy')
                    find(page.locator('#adminMaterialPreview .material-student-note'), 'snow')
                else:
                    page.evaluate("openMaterials('','mat')")
                    find(page.locator('#studentMaterialPreview .material-student-note'), 'snow')
                    page.evaluate("view('myLessons',false,{learningTab:'vocab'});selectNotebookPane('scrap')")
                    for word in ('snow', 'leaves'):
                        find(page.locator('#scrapList .saved-post').filter(has_text=word), word)
                page.close()

    def test_speaking_history_reuses_passage_controls(self):
        """Use the real speaking modules and the same Practice controls as a journal entry."""
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=load_studio_page())
            if path in ('/static/speaking-review.js', '/static/speaking-review.css') or path.startswith('/static/speaking-kit/'):
                return route.fulfill(path=ROOT / path.lstrip('/'))
            if path == '/api/student/me':
                return route.fulfill(json=dict(student=dict(id='learner', name='Example')))
            if path == '/api/studio/speaking-results':
                return route.fulfill(json=dict(account='learner',rows=[dict(
                    exam='opic',attempt='saved-opic',mode='exam',goal='IH',archived=True,tasks=[dict(task='Introduction')])]))
            if path == '/api/studio/speaking-answers':
                return route.fulfill(json=dict(answers=[dict(question='Where did you go?',transcript='I visit the park.',
                                                           corrected='I visited the park.')]))
            if path.startswith('/api/'):
                return route.fulfill(json=dict(items=[], comments=[], slots=[], voices=[], records=[], events=[], orders=[]))
            return route.abort()

        with sync_playwright() as pw, pw.chromium.launch() as browser:
            page = browser.new_page(service_workers='block', viewport=dict(width=390, height=844))
            page.route('**/*', serve)
            page.goto('https://studio.test/')
            page.wait_for_function('sessionReady&&(!(student||admin)||!!window.studentJournal)')
            page.evaluate("""async()=>{
                const ui=await import('/static/speaking-kit/ui.js');
                const kit=await import('/static/speaking-kit/bridge.js');
                const ports=speakingStudentPorts(kit,student.id,()=>true);
                const host=document.createElement('div');host.id='past-answers';
                document.querySelector('main.wrap').prepend(host);
                for(const exam of ['opic','toss','teacher']){
                    const r={exam,attempt:'saved-'+exam,mode:'exam',goal:exam==='opic'?'IH':'160',tasks:[{task:exam}]};
                    const a={question:'Where did you go?',transcript:'I visit the park.',
                        corrected:'I visited the park.',suggested:'We went for a walk.',
                        feedback:'첫 번째 팁\\n두 번째 팁\\n세 번째 팁\\n네 번째 팁',
                        pronunciation:'정확도 88\\n유창성 78\\n완성도 90\\n첫 발음 팁\\n둘째 발음 팁\\n셋째 발음 팁\\n넷째 발음 팁'};
                    host.append(ui.reviewCard(r,0,a,exam==='teacher'?{teacher:true}:ports,true));
                }
            }""")
            cards = page.locator('#past-answers .sr-item')
            expect(cards).to_have_count(3)
            for i in (0, 1):
                expect(cards.nth(i).locator('.study-practice-toggle')).to_have_count(0)
                expect(cards.nth(i).locator('.study-shadow-toggle')).to_have_count(3)
                expect(cards.nth(i).locator('.notebook-quick-actions button')).to_have_count(2)
                expect(cards.nth(i).get_by_role('heading',name='After Edit',exact=True)).to_be_visible()
            expect(cards.last.locator('.source-study-tools,.notebook-bookmark,.notebook-quick-actions')).to_have_count(0)
            page.evaluate("""()=>openSpeakingNotebookSource({source_id:'saved-opic',source_exam:'opic',
                              source_mode:'exam',source_question:1})""")
            source=page.get_by_role('dialog',name='OPIc · 1번')
            expect(source).to_contain_text('I visited the park.')
            expect(source.locator('.notebook-quick-actions')).to_have_count(0)
            source.get_by_role('button',name='닫기').click()
            page.evaluate("""()=>openSpeakingNotebookSource({source_id:'missing-opic',source_exam:'opic',
                              source_mode:'practice',source_question:2,source_prompt:'Which park?'})""")
            missing=page.get_by_role('dialog',name='OPIc · 2번')
            expect(missing).to_contain_text('Which park?')
            expect(missing).to_contain_text('저장된 모의고사 결과가 없어요.')
            missing.get_by_role('button',name='닫기').click()
            for i in range(3):
                feedback = cards.nth(i).locator('.studio-feedback-list')
                expect(feedback).to_have_count(2)
                guidance=feedback.first.locator('.studio-learning-point')
                expect(guidance.locator('.studio-feedback-note')).to_have_count(4)
                expect(guidance.get_by_text('네 번째 팁')).to_be_visible()
                expect(guidance.locator('.studio-feedback-toggle')).to_have_count(0)
                preview=feedback.last.locator('studio-feedback-preview')
                expect(preview.locator('.studio-feedback-toggle')).to_be_visible()
                expect(preview.locator('.studio-feedback-toggle')).to_have_attribute('aria-expanded','false')
                preview.locator('.studio-feedback-toggle').click()
                expect(preview.locator('.studio-feedback-toggle')).to_have_attribute('aria-expanded','true')
                expect(guidance.get_by_text('네 번째 팁')).to_be_visible()
                preview.locator('.studio-feedback-toggle').click()
                expect(feedback.last.locator('.studio-feedback-scores')).to_have_text('정확도 88 · 유창성 78 · 완성도 90')
            # Each saved exam has separate transcript, correction and model Readers.
            for exam, card in zip(('OPIc', 'TOSS'), (cards.first, cards.nth(1))):
                for index, query in enumerate(('visit', 'visited', 'walk')):
                    with self.subTest(exam=exam, query=query):
                        tools = card.locator('.speaking-passage').nth(index)
                        toggle = tools.locator('.study-shadow-toggle')
                        toggle.click()
                        tools.locator('.reader-dock-settings>summary').click()
                        tools.get_by_role('button', name='Reader', exact=True).click()
                        tools.locator('.reader-dock-settings>summary').press('Control+f')
                        search = tools.locator('.reader-search-tools')
                        search.get_by_role('searchbox').fill(query)
                        expect(search.locator('output')).to_have_text('1 / 1')
                        self.assertEqual(page.evaluate("String([...CSS.highlights.get('studio-reader-match')][0])"), query)
                        toggle.click()
                        expect(tools.locator('.source-study-player')).to_be_empty()
                        self.assertFalse(page.evaluate("CSS.highlights.has('studio-reader-match')"))
            first = cards.first.locator('.source-study-tools').first
            second = cards.nth(1).locator('.source-study-tools').last
            opic = first.get_by_role('button',name='Shadowing',exact=True)
            toss = second.get_by_role('button',name='Shadowing',exact=True)
            opic.click()
            expect_shadowing_state(opic, True)
            actions=first.locator('.shadow-control-dock .learning-actions button:visible')
            expect(actions).to_have_count(4)
            expect(actions.nth(1)).to_have_accessible_name('정지')
            expect(actions.nth(1)).to_be_disabled()
            self.assertEqual([actions.nth(i).inner_text().strip() for i in (0,2,3)],['모범 예시 듣기','녹음','발음 피드백'])
            self.assertEqual(len({round(b.bounding_box()['height']) for b in actions.all()}),1)
            self.assertEqual(round(actions.first.bounding_box()['height']),44)
            first.locator('.reader-dock-settings>summary').click()
            first.get_by_role('button',name='Reader',exact=True).click()
            expect(first.locator('.read-inline')).to_be_visible()
            cards.nth(1).get_by_text('We went for a walk.',exact=True).evaluate('''p=>{
                const t=p.firstChild;getSelection().setBaseAndExtent(t,3,t,t.length-1);
            }''')
            toss.click()
            expect_shadowing_state(opic, False)
            expect_shadowing_state(toss, True)
            expect(first.locator('.source-study-player')).to_be_empty()
            expect(second.locator('.learning-passage')).to_have_text('went for a walk')
            cards.first.locator('summary').first.click()
            expect(second.locator('.shadow-inline')).to_be_visible()
            cards.nth(1).locator('summary').first.click()
            expect(second.locator('.source-study-player')).to_be_empty()

    def test_inline_playback_settings_preserve_the_toolbar(self):
        """The actual inline Reader and Shadowing controls must stay put when settings open."""
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        text = 'The first snow of the year fell last night.'
        lesson = dict(id='lesson', student_id='learner', date='2026-05-14',
                      start='11:00', end='11:50', duration=50, status='paid')
        note = dict(id='note', owner='learner', kind='note', booking='lesson', title='Snow',
                    text=text, lesson_date=lesson['date'])
        word = dict(id='word', owner='learner', kind='vocab', expression='snow', meaning='눈', created=1)
        item = dict(id='material', title='Snow', text=text, created=1)
        responses = {
            '/api/student/me': dict(student=dict(id='learner', name='Example')),
            '/api/student/history': dict(records=[lesson], events=[]),
            '/api/studio/workspace': dict(students=[], items=[note, word]),
            '/api/studio/materials': dict(items=[item], item=item, page=1, pages=1),
            '/api/diary/community': dict(items=[dict(post_key='post', day='2026-05-14',
                                                    display_name='Example', corrected=text)]),
        }

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=load_studio_page())
            if path.startswith('/api/'):
                return route.fulfill(json=responses.get(path, dict(items=[], comments=[], slots=[], voices=[])))
            return route.abort()

        with sync_playwright() as p, p.chromium.launch(headless=True) as browser:
            page = browser.new_page(service_workers='block')
            page.set_default_timeout(6000)
            page.route('**/*', serve)

            def check(selector, width, height):
                page.set_viewport_size(dict(width=width, height=height))
                dock = page.locator(selector)
                trigger = dock.locator('.reader-dock-settings > summary')
                panel = dock.locator('.reader-settings-panel')
                trigger.evaluate("e => e.scrollIntoView({block:'center', behavior:'instant'})")
                trigger.click(trial=True)
                before = dock.bounding_box(), trigger.bounding_box()
                trigger.click()
                expect(panel).to_be_in_viewport(ratio=0.99)
                self.assertEqual((dock.bounding_box(), trigger.bounding_box()), before, selector)
                if dock.evaluate("e=>e.matches('.practice-steps')"):
                    # Optional tools sit in settings, with a written label.
                    expect(panel.get_by_role('button', name='플로팅 플레이어 켜기', exact=True)).to_contain_text('플로팅')
                else:
                    self.assert_floating_toggle(dock)
                self.assertTrue(panel.evaluate('e => e.scrollWidth <= e.clientWidth + 1'))
                volume = panel.get_by_label('음량', exact=True)
                volume.press('ArrowLeft')
                expect(panel).to_be_visible()
                page.keyboard.press('Escape')
                expect(trigger).to_be_focused()
                expect(panel).to_be_hidden()

            def small_reader(selector, inset=(0, 0, '0px', '0px')):
                """The Reader beside a text keeps one even row and the full Reader's order."""
                for width, height in ((320, 640), (413, 800), (813, 325), (1280, 800)):
                    page.set_viewport_size(dict(width=width, height=height))
                    wide = page.locator(selector).evaluate('e => e.clientWidth >= 376')
                    skips = page.locator(selector + ' .learning-actions .speech-skip')
                    expect(skips).to_have_count(2 if wide else 0)
                    row = page.locator(selector).evaluate("""dock => [...dock.querySelectorAll(
                        '.learning-actions>button,.diary-seek input,.reader-follow-position,.reader-dock-settings>summary')].map(e => {
                        const r = e.getBoundingClientRect(); return [e.title || 'slider', r.left, r.right, r.top + r.height / 2, r.height, r.width]
                    }).sort((a, b) => a[1] - b[1])""")
                    self.assertEqual([e[0] for e in row][-3:], ['slider', '이어 읽기', '재생 설정'], (selector, width))
                    for a, b in zip(row, row[1:]):
                        self.assertAlmostEqual(a[3], b[3], delta=1, msg=row)
                        if 'slider' not in (a[0], b[0]):
                            self.assertAlmostEqual(b[1] - a[2], 4, delta=1, msg=row)
                    self.assertEqual({(round(e[5]), round(e[4])) for e in row if e[0] != 'slider'}, {(44, 44)}, row)
                page.set_viewport_size(dict(width=413, height=800))
                # The words start on the toolbar's own edge, without a second frame around them.
                # In the feed they stand on the entry's own paper.
                self.assertEqual(page.locator(selector).evaluate("""dock => {
                    const text = [...dock.closest('main').querySelectorAll('.material-reading-text,.lesson-note-main,.journal-shared-text')]
                        .find(e => e.offsetWidth), box = text.getBoundingClientRect(), edge = dock.getBoundingClientRect(), css = getComputedStyle(text);
                    return [Math.round(box.left - edge.left), Math.round(box.right - edge.right), css.borderLeftWidth, css.paddingLeft]
                }"""), list(inset), selector)
                target = page.locator(selector + ' .reader-follow-position')
                expect(target).to_be_disabled()
                page.locator(selector + ' .learning-actions button').first.click()
                page.evaluate("fake.onWord(4)")
                # The pause icon must stand out from its button while playing.
                pause = page.locator(selector + ' .learning-actions button').first
                expect(pause).to_have_css('background-color', 'rgb(36, 59, 83)')
                expect(pause.locator('svg')).to_have_css('color', 'rgb(255, 255, 255)')
                dock = page.locator(selector)
                dock.locator('.reader-dock-settings > summary').click()
                dock.get_by_role('button', name='문서 내 검색').click()
                bar = dock.locator('.reader-search-tools')
                field = bar.get_by_role('searchbox')
                expect(field).to_be_focused()
                field.fill('snow')
                expect(bar.locator('output')).to_have_text('1 / 1')
                self.assertEqual(page.evaluate("String([...CSS.highlights.get('studio-reader-match')][0])"), 'snow')
                self.assertTrue(bar.evaluate('el => el.scrollWidth <= el.clientWidth + 1'))
                expect(pause).to_have_css('background-color', 'rgb(36, 59, 83)')
                bar.get_by_role('button', name='여기부터 읽기').click()
                self.assertEqual(page.evaluate('window.readOffset'), text.index('snow'))
                field.press('Escape')
                expect(bar).to_be_hidden()
                self.assertFalse(page.evaluate("CSS.highlights.has('studio-reader-match')"))
                page.keyboard.press('Control+f')
                expect(field).to_be_focused()
                field.press('Escape')
                page.evaluate("fake.onWord(4); fake.onState('idle')")
                # Stopping keeps the last word as the reading position.
                filler = "document.body.append(Object.assign(document.createElement('div'), {id: 'filler', style: 'height:3000px'}))"
                page.evaluate(filler)
                page.evaluate('scrollTo(0, document.documentElement.scrollHeight)')
                expect(target).to_be_enabled()
                expect(target).to_be_in_viewport()
                target.click()
                expect(target).to_be_disabled()
                page.evaluate("document.querySelector('#filler').remove()")

            page.goto('https://studio.test/?page=my-lessons&tab=lessons')
            page.evaluate("""() => { window.createSelectableSpeech = options => {
                window.fake = options; let state = 'idle';
                const set = next => { state = next; options.onState(next) };
                return {get state() { return state }, start: (text, _, opts) => { window.readOffset = opts.offset; set('playing') }, pause: () => set('paused'), resume: () => set('playing'),
                        stop: () => set('idle'), seek() {}, skip() {}, dispose() {}};
            } }""")
            page.locator('.lesson-note-link').click()
            lesson_shadow=page.locator('#lessonNoteBody .lesson-note-speech .study-shadow-toggle')
            lesson_shadow.click()
            expect_shadowing_state(lesson_shadow, True)
            check('#lessonNoteBody .shadow-control-dock', 1440, 900)
            page.locator('#lessonNoteBody .reader-dock-settings>summary').click()
            page.locator('#lessonNoteBody .study-mode-switch').click()
            check('#lessonNoteBody .study-read-dock', 390, 844)
            small_reader('#lessonNoteBody .study-read-dock')
            lesson_shadow.click()
            expect_shadowing_state(lesson_shadow, False)
            expect(page.locator('#lessonNoteBody .source-study-player')).to_be_empty()
            page.evaluate("openMaterials('', 'material')")
            material_shadow = page.locator('#studentMaterialPreview .study-shadow-toggle')
            material_shadow.click()
            expect_shadowing_state(material_shadow, True)
            page.locator('#studentMaterialPreview .reader-dock-settings>summary').click()
            page.locator('#studentMaterialPreview .study-mode-switch').click()
            check('#studentMaterialPreview .study-read-dock', 320, 740)
            small_reader('#studentMaterialPreview .study-read-dock')
            page.evaluate("view('myLessons',false,{learningTab:'vocab'});selectNotebookPane('vocab')")
            page.locator('.notebook-vocab-entry').get_by_role('button', name='Shadowing', exact=True).click()
            check('#notesPanel .shadow-control-dock', 390, 844)
            page.evaluate(OPEN_SHARED_JOURNAL)
            row = page.locator('#sevenBeatitudesFeed .diary-feed-post')
            expect(row.get_by_role('button',name='Reader',exact=True)).to_have_count(0)
            feed_shadow = row.get_by_role('button',name='Shadowing',exact=True)
            row.get_by_role('button',name='게시글 더보기').click()
            feed_shadow.click()
            # The launcher stays in the closed ⋮ menu, so read its state directly.
            expect(row.locator('.study-shadow-toggle')).to_have_attribute('aria-pressed','true')
            check('#sevenBeatitudesFeed .shadow-control-dock', 844, 390)
            row.locator('.reader-dock-settings>summary').click()
            row.locator('.study-mode-switch').click()
            check('#sevenBeatitudesFeed .study-read-dock', 1440, 900)
            # A shared entry stands on its paper, so its words keep the paper's margin.
            small_reader('#sevenBeatitudesFeed .study-read-dock', (-4, 4, '0px', '16px'))

    def test_playback_landscape_and_focus(self):
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        runtime = (ROOT / 'frontend/js/study-runtime.js').read_text()
        runtime = 'let floatingReader=null;' + runtime.split('let floatingReader=null;', 1)[1]
        learning = learning_tools_source()
        playback = learning[learning.index('function speechControlIcon('):learning.index('let learningOverviewSequence=')]
        fixture = """const qaIdentity=()=> 'student:fixture';
        const inlineStudyPanels=new Map();let activeInlineStudy=null,activePractice=null;
        """ + UI_CONTROLS + """
        """
        artifacts = Path(os.environ.get('STUDY_SCREENSHOTS', '/tmp/study-screenshots'))
        artifacts.mkdir(parents=True, exist_ok=True)
        with sync_playwright() as p:
            for engine in os.environ.get('STUDY_ENGINES', 'chromium').split(','):
                with self.subTest(engine=engine):
                    browser = getattr(p, engine).launch(headless=True)
                    try:
                        page = browser.new_page(viewport={'width': 844, 'height': 360},
                                                is_mobile=True, has_touch=True)
                        started=time.perf_counter()
                        page.set_content(styles+'''<meta name="viewport" content="width=device-width,initial-scale=1">
                        <main class="wrap"><section id="studentJournalPage"><div id="surface" class="card">
                        <p class="diary-feed-body">A readable journal entry. Follow the text while you listen.</p>
                        </div></section></main>''')
                        page.add_script_tag(content=fixture+runtime+playback+'''
                        const actions=make('div','learning-actions');
                        let state='idle';
                        const player={get state(){return state},pause(){paint('paused')},resume(){paint('playing')}};
                        const transport=createStudyTransport('재생',()=>toggleSpeechPlayback(player,()=>paint('playing')),()=>paint('idle'));
                        function paint(next){state=next;transport.paint(next)}
                        paint('idle');window.initialPlay=transport.play;transport.mount(actions);
                        const label=make('label','','음성'),voice=make('select');voice.setAttribute('aria-label','음성');
                        voice.append(new Option('Ava · Female · US · Multilingual','ava'));label.append(voice);
                        const dock=buildStudyDock('Reader',actions,label,[]);
                        const seek=make('div','diary-seek'),range=make('input');range.type='range';range.setAttribute('aria-label','재생 위치');
                        seek.append(range,make('span','','0:00 / 20:00'),button('−10s','secondary speech-skip',()=>{}),button('+10s','secondary speech-skip',()=>{}));
                        dock.append(seek);document.querySelector('#surface').prepend(dock);offerStudyDock(dock);
                        window.sourceVoice=voice;
                        ''')
                        dock = page.locator('.reader-control-dock')
                        expect(dock).to_be_visible()
                        print(f'{engine} synthetic document + controls load: {(time.perf_counter()-started)*1000:.1f} ms',flush=True)
                        for width, height, focus in ((740,320,False),(844,360,False),(915,412,False),
                                                        (320,740,True),(390,844,True),(768,1024,True),
                                                        (1440,900,True),(1440,900,False),(320,740,False)):
                            with self.subTest(width=width, height=height):
                                page.set_viewport_size({'width':width,'height':height})
                                page.locator('#surface').evaluate('(e,v)=>e.classList.toggle("writing-focus",v)',focus)
                                expect(dock).to_have_class(re.compile('study-single-row'))
                                expect(dock.locator('.reader-dock-settings')).not_to_have_attribute('open','')
                                expect(dock.get_by_label('음성')).to_be_hidden()
                                expect(dock.get_by_role('button',name='재생')).to_be_visible()
                                self.assertTrue(dock.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                                self.assertNotEqual(dock.evaluate('e=>getComputedStyle(e).position'),'fixed')
                                self.assertLessEqual(dock.bounding_box()['y']+dock.bounding_box()['height'],page.locator('.diary-feed-body').bounding_box()['y']+2)
                                for selector in ('.reader-dock-row','.diary-seek'):
                                    self.assertTrue(dock.locator(selector).evaluate('e=>e.scrollWidth<=e.clientWidth+2'),selector)
                                buttons = dock.locator('.speech-skip')
                                self.assertGreaterEqual(buttons.first.bounding_box()['height'],44)
                                play_box = dock.get_by_role('button',name='재생').bounding_box()
                                stop_box = dock.get_by_role('button',name='정지',exact=True).bounding_box()
                                self.assertLessEqual(abs(play_box['y']-stop_box['y']),2)
                                self.assertLessEqual(abs(stop_box['x']-play_box['x']-play_box['width']),8)
                                expect(dock.get_by_role('button',name='정지',exact=True)).to_be_disabled()
                                y = play_box['y']
                                self.assertLess(abs(buttons.first.bounding_box()['y']-y),5)
                                self.assertGreaterEqual(dock.get_by_label('재생 위치').bounding_box()['width'],24)
                                page.screenshot(path=str(artifacts/f'{engine}-{width}x{height}.png'))
                                started=time.perf_counter()
                                dock.get_by_role('button',name='재생').click()
                                expect(dock.get_by_role('button',name='일시정지')).to_be_visible()
                                self.assertTrue(dock.get_by_role('button',name='일시정지').evaluate('el=>el===window.initialPlay'))
                                expect(dock.locator('[data-playback-state]')).to_have_count(1)
                                print(f'{engine} {width}x{height} playback UI response: {(time.perf_counter()-started)*1000:.1f} ms',flush=True)
                                dock.get_by_role('button',name='일시정지').click()
                                expect(dock.get_by_role('button',name='이어 듣기')).to_have_attribute('data-playback-state','paused')
                                dock.get_by_role('button',name='이어 듣기').click()
                                expect(dock.get_by_role('button',name='일시정지')).to_have_attribute('data-playback-state','playing')
                                dock.get_by_role('button',name='일시정지').click()
                                # Stop is essential transport; it must stay beside Play/Pause even in focus mode.
                                expect(dock.locator('.learning-actions').get_by_role('button',name='정지',exact=True)).to_be_visible()
                                dock.get_by_role('button',name='정지',exact=True).click()
                                expect(dock.get_by_role('button',name='재생',exact=True)).to_have_attribute('data-playback-state','stopped')
                                dock.locator('.reader-dock-settings summary').click()
                                expect(dock.get_by_label('음성')).to_be_visible()
                                expect(dock.locator('.reader-dock-settings [data-speech-action=stop]')).to_have_count(0)
                                self.assertTrue(dock.get_by_label('음성').evaluate('el=>el===window.sourceVoice'))
                                dock.locator('.reader-dock-settings summary').click()
                        page.locator('#surface').evaluate('e=>e.classList.remove("writing-focus")')
                        expect(dock.get_by_label('음성')).to_be_hidden()
                        dock.locator('.reader-dock-settings summary').click()
                        expect(dock.get_by_label('음성')).to_be_visible()
                    finally:
                        browser.close()

    def test_document_settings_use_compact_icon_disclosures(self):
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        runtime = (ROOT / 'frontend/js/study-runtime.js').read_text()
        runtime = 'let floatingReader=null;' + runtime.split('let floatingReader=null;', 1)[1]
        fixture = """const qaIdentity=()=> 'student:fixture';
        const inlineStudyPanels=new Map();let activeInlineStudy=null,activePractice=null;
        """ + UI_CONTROLS + """
        """
        with sync_playwright() as p:
            for engine in os.environ.get('STUDY_ENGINES', 'chromium').split(','):
                with self.subTest(engine=engine):
                    browser = getattr(p, engine).launch(headless=True)
                    try:
                        page = browser.new_page(viewport={'width':390,'height':844},
                                                is_mobile=True,has_touch=True)
                        page.set_content(styles+'''<meta name="viewport" content="width=device-width,initial-scale=1">
                        <header id="testSiteHeader">Site navigation</header><main class="wrap"><section id="teacherReaderPage" class="reader-focus-mode" style="--reader-sticky-top:220px">
                        <div class="reader-workspace"><div class="reader-inline-controls reader-control-dock document-reader-dock">
                        <div class="reader-toolbar"><div class="reader-transport">
                        <button class="speech-control-icon" data-speech-action="play">▶</button>
                        <button class="speech-skip">−10s</button><button class="speech-skip">+10s</button>
                        </div></div><div class="reader-progress"><span>42%</span><input type="range"></div>
                        </div><div class="reader-body reader-pages-hidden"><div class="reader-main"><div class="reader-paper-tools"></div>
                        <div class="reader-paper">Reading area</div></div></div></div></section></main>''')
                        follow_open_section(page)
                        page.add_script_tag(content=fixture+runtime+'''
                        const dock=document.querySelector('.document-reader-dock');
                        const settings=studyDockSettings(dock),panel=studySettingsHost(settings);
                        const sl=make('label','','속도'),speed=make('input');speed.type='range';
                        speed.setAttribute('aria-label','속도');speed.min='.5';speed.max='2';speed.step='.1';speed.value='1.6';sl.append(speed);
                        studySettingsField(panel,sl,'gauge','속도',()=>speed.value+'×');
                        const vl=make('label','','볼륨'),volume=make('input');volume.type='range';volume.value='80';volume.setAttribute('aria-label','볼륨');vl.append(volume);
                        studySettingsField(panel,vl,'volume','볼륨',()=>volume.value+'%');
                        const fl=make('label','','글자 크기'),font=make('select');font.setAttribute('aria-label','글자 크기');font.append(new Option('A'),new Option('A+'));fl.append(font);
                        studySettingsField(panel,fl,'text-size','글자 크기',()=>font.value);
                        const tl=make('label','','취침 타이머'),timer=make('select');timer.setAttribute('aria-label','취침 타이머');timer.append(new Option('끄기'),new Option('15분'));tl.append(timer);
                        studySettingsField(panel,tl,'timer','취침 타이머',()=>timer.value);
                        window.sourceSpeed=speed;offerStudyDock(dock);
                        ''')
                        dock=page.locator('.document-reader-dock')
                        expect(dock).to_have_class(re.compile('study-single-row'))
                        for width,height in [(320,740),(390,844),(1440,900),(1920,900),(844,360)]:
                            page.set_viewport_size({'width':width,'height':height})
                            expect(dock.locator('.reader-dock-settings')).not_to_have_attribute('open','')
                            if width == 390:
                                # Reopen after the 320px pass, before the queued toggle event.
                                # A nonempty inline left value can still be the previous width's.
                                right, edge = dock.evaluate("""async dock => {
                                    const trigger = dock.querySelector('.reader-dock-settings > summary');
                                    trigger.click();
                                    await Promise.resolve();
                                    const panel = dock.querySelector('.reader-settings-panel');
                                    const edges = [panel.getBoundingClientRect().right,
                                                   trigger.getBoundingClientRect().right];
                                    trigger.click();
                                    return edges;
                                }""")
                                self.assertGreaterEqual(right, edge - 2)
                            closed_height=dock.bounding_box()['height']
                            bar=dock.bounding_box()
                            pane=page.locator('.reader-paper').bounding_box()
                            self.assertGreaterEqual(bar['x'],-1)
                            self.assertLessEqual(bar['x']+bar['width'],width+1)
                            self.assertGreaterEqual(bar['y'],-1)
                            self.assertLessEqual(bar['y']+bar['height'],pane['y']+2)
                            self.assertLess(bar['y'],20)
                            self.assertLessEqual(pane['y']+pane['height'],height+2)
                            dock.locator('.reader-dock-settings > summary').click()
                            self.assertAlmostEqual(dock.bounding_box()['height'],closed_height,delta=2)
                            page.wait_for_function("document.querySelector('.reader-settings-panel').style.getPropertyValue('--study-panel-left')!==''")
                            trigger=dock.locator('.reader-dock-settings > summary').bounding_box()
                            panel=dock.locator('.reader-settings-panel').bounding_box()
                            self.assertLessEqual(panel['x'],trigger['x']+2)
                            self.assertGreaterEqual(panel['x']+panel['width'],trigger['x']+trigger['width']-2)
                            self.assertAlmostEqual(panel['y'],trigger['y']+trigger['height']+3,delta=3)

                            floating=self.assert_floating_toggle(dock)
                            if width == 390:
                                # Sample the painted edges at 4x to avoid rounding the three small glyphs.
                                self.assertTrue(floating.evaluate("""async button => {
                                    const img=new Image();
                                    img.src=getComputedStyle(button,'::before').maskImage.slice(5,-2);
                                    await img.decode();
                                    const ctx=document.createElement('canvas').getContext('2d');
                                    const size=46*4;
                                    ctx.canvas.width=ctx.canvas.height=size;
                                    ctx.drawImage(img,0,0,size,size);
                                    const pixels=ctx.getImageData(0,0,size,size).data;
                                    const ink=(x,y)=>pixels[(y*4*size+x*4)*4+3]>127;
                                    // Center all three at y=20. The mic needs room for its cradle and foot.
                                    const aligned=[[5.75,5],[21,4],[32.5,7]].every(([x,halfHeight])=>
                                        [-1,1].every(sign=>ink(x,20+sign*(halfHeight-.5))&&
                                            !ink(x,20+sign*(halfHeight+.5))));
                                    const play=ink(9,20)&&!ink(13,16);
                                    const stop=ink(18,17)&&ink(24,17)&&ink(18,23)&&ink(24,23);
                                    const capsule=ink(32.5,14)&&ink(32.5,20)&&!ink(32.5,21.75);
                                    const cradle=ink(27.75,18.5)&&ink(37.25,18.5)&&ink(32.5,23.5);
                                    const stand=ink(32.5,25)&&ink(31,26)&&ink(34,26);
                                    const gaps=[16,26,29,36].every(x=>!ink(x,18.5));
                                    const arrow=ink(39,30)&&ink(39,35)&&!ink(35,27.5)&&!ink(23,6);
                                    return aligned&&play&&stop&&capsule&&cradle&&stand&&gaps&&arrow;
                                }"""))
                            expect(dock.locator('[aria-label="속도"]:is(input)')).to_be_hidden()
                            dock.locator('summary[data-study-icon="gauge"]').click()
                            expect(dock.locator('input[aria-label="속도"]')).to_be_visible()
                            self.assertTrue(dock.locator('input[aria-label="속도"]').evaluate('el=>el===window.sourceSpeed'))
                            dock.locator('summary[data-study-icon="volume"]').click()
                            expect(dock.locator('input[aria-label="속도"]')).to_be_hidden()
                            expect(dock.locator('input[aria-label="볼륨"]')).to_be_visible()
                            # The dropdown intentionally may overhang the dock to stay
                            # aligned to its trigger. It must never overflow the viewport
                            # or enlarge the toolbar even with a nested setting open.
                            page.wait_for_function("""()=>{const p=document.querySelector('.reader-settings-panel').getBoundingClientRect(),t=document.querySelector('.reader-dock-settings>summary').getBoundingClientRect();return p.left>=7&&p.right<=document.documentElement.clientWidth-7&&Math.abs(p.top-t.bottom-3)<=3}""")
                            self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+2'))
                            self.assertAlmostEqual(dock.bounding_box()['height'],closed_height,delta=2)
                            dock.locator('.reader-dock-settings > summary').click()
                            self.assertTrue(dock.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                            # Real Reader closes its nested fields on parent close.
                            dock.locator('.reader-setting-field[open]').evaluate_all('nodes=>nodes.forEach(n=>n.open=false)')
                        page.evaluate('''()=>{const dock=document.querySelector('.document-reader-dock');const bar=document.querySelector('.reader-paper-tools');bar.append(document.createElement('button'));dock.append(bar);dock.classList.add('reader-landscape-toolbar')}''')
                        self.assertLess(abs(dock.locator('.reader-toolbar').bounding_box()['y']-dock.locator('.reader-paper-tools').bounding_box()['y']),12)
                        self.assertTrue(dock.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                        # Desktop normal mode restores the shared navigation automatically.
                        page.set_viewport_size({'width':1440,'height':900})
                        page.evaluate("""()=>{const root=document.querySelector('#teacherReaderPage'),dock=document.querySelector('.document-reader-dock');root.classList.remove('reader-focus-mode');dock.classList.remove('reader-landscape-toolbar');root.querySelector('.reader-main').prepend(dock.querySelector('.reader-paper-tools'))}""")
                        expect(dock).to_have_class(re.compile('study-single-row'))
                        expect(page.locator('#testSiteHeader')).to_be_visible()
                        self.assertLess(dock.bounding_box()['height'],80)
                        self.assertLessEqual(dock.bounding_box()['y']+dock.bounding_box()['height'],page.locator('.reader-paper').bounding_box()['y']+2)
                        page.locator('#teacherReaderPage').evaluate("e=>e.classList.add('reader-focus-mode')")
                        expect(page.locator('#testSiteHeader')).to_be_hidden()
                        page.locator('#teacherReaderPage').evaluate("e=>e.classList.remove('reader-focus-mode')")
                        expect(page.locator('#testSiteHeader')).to_be_visible()
                    finally:
                        browser.close()

    def test_learning_task_priority_colors_follow_independent_states(self):
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        learning = (ROOT / 'frontend/pages/student-learning.html').read_text()
        section = re.search(r'<section class="learning-overview-section" id="learningTasks" hidden>.*?</section>',
                            learning, re.S).group(0)
        tools = learning_tools_source()
        renderer = tools[tools.index('function paintLearningTasks('):tools.index('async function changeLearningTask(')]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page(viewport={'width': 390, 'height': 844})
                page.set_content(styles + '<main class="wrap">' + section + '</main>')
                page.add_script_tag(content="""
                    const $=selector=>document.querySelector(selector);
                    """ + UI_CONTROLS + """
                    let tasks=[{id:'one',text:'Practice English',urgent:true,important:true,done:false}];
                    async function changeLearningTask(data){
                        if(data.action==='delete')tasks=tasks.filter(t=>t.id!==data.id);
                        else Object.assign(tasks.find(t=>t.id===data.id),data);
                        paintLearningTasks(tasks);return true;
                    }
                    """ + renderer + "paintLearningTasks(tasks);")
                urgent = page.locator('button[data-task-priority="urgent"]')
                important = page.locator('button[data-task-priority="important"]')
                row=page.locator('.task-row')
                expect(row).to_have_attribute('data-task-tone','urgent')
                expect(row.locator('details.task-actions')).to_have_count(0)
                expect(urgent).to_be_visible()
                expect(important).to_be_visible()
                expect(row.locator('button[data-task-priority][aria-pressed=true]')).to_have_count(2)
                expect(urgent).to_have_attribute('aria-pressed','true')
                expect(important).to_have_attribute('aria-pressed','true')
                urgent.click()
                expect(row).to_have_attribute('data-task-tone','important')
                expect(row.locator('button[data-task-priority][aria-pressed=true]')).to_have_count(1)
                expect(urgent).to_have_attribute('aria-pressed','false')
                urgent.click()
                expect(row).to_have_attribute('data-task-tone','urgent')
                done=page.locator('.task-label input')
                done.click()
                completed=page.locator('details.task-completed')
                expect(completed.locator('summary')).to_have_text('Completed (1)')
                expect(completed.locator('.task-row')).to_have_count(1)
                expect(done).to_be_hidden()
                completed.locator('summary').click()
                expect(done).to_be_visible()
                expect(row).to_have_attribute('data-task-tone','complete')
                expect(row.locator('button[data-task-priority][aria-pressed=true]')).to_have_count(2)
                expect(page.locator('.task-label span')).to_have_css('text-decoration-line','line-through')
                done.uncheck()
                expect(completed).to_have_count(0)
                expect(done).to_be_visible()
                expect(row).to_have_attribute('data-task-tone','urgent')
                urgent.click()
                expect(row).to_have_css('background-color','rgb(255, 247, 227)')
                important.click()
                expect(row).to_have_attribute('data-task-tone','normal')
                expect(row.locator('[data-task-priority][aria-pressed=true]')).to_have_count(0)
                options=page.locator('#learningTaskDeadlineControl>summary')
                expect(page.locator('#learningTaskUrgent')).to_be_hidden()
                expect(page.locator('#learningTaskImportant')).to_be_hidden()
                options.click()
                for name in ('Urgent','Important'):
                    checkbox=page.locator('#learningTask'+name)
                    checkbox.check()
                    expect(checkbox).to_be_checked()
                    self.assertGreaterEqual(checkbox.locator('..').bounding_box()['height'],44)
                options.click()
                expect(options).to_have_css('border-top-color','rgb(154, 124, 201)')
                options.click()
                for name in ('Urgent','Important'):
                    checkbox=page.locator('#learningTask'+name)
                    expect(checkbox).to_be_checked()
                    checkbox.uncheck()
                options.click()
                for width, height in ((320, 740), (390, 844), (844, 360), (1280, 800)):
                    page.set_viewport_size({'width': width, 'height': height})
                    expect(row).to_have_css('background-color','rgb(242, 236, 250)')
                    expect(row).to_have_css('box-shadow',re.compile(r'rgb\(139, 107, 174\).*3px'))
                    self.assertTrue(page.locator('#learningTasks').evaluate(
                        'el=>el.scrollWidth<=el.clientWidth+2'))
                    if width != 1280:
                        for control in page.locator(
                            '#learningTaskText,#learningTaskForm>button,'
                            '.task-label,.task-actions>button,#learningTaskDeadlineControl>summary'
                        ).all():
                            if not control.is_visible(): continue
                            box=control.bounding_box()
                            self.assertGreaterEqual(box['height'],44,(width,control.inner_text()))
                            self.assertGreaterEqual(box['width'],44,(width,control.inner_text()))
                page.get_by_role('button',name='수정',exact=True).click()
                page.get_by_role('textbox',name='할 일 내용').fill('Updated task')
                page.keyboard.press('Enter')
                expect(page.locator('.task-label span')).to_have_text('Updated task')
                page.get_by_role('button',name='삭제',exact=True).click()
                expect(page.locator('.task-row')).to_have_count(0)
                expect(page.locator('.task-group-count')).to_have_text('0 / 0')
            finally:
                browser.close()

    def test_task_custom_groups_and_independent_colors(self):
        learning = (ROOT / 'frontend/pages/student-learning.html').read_text()
        section = re.search(r'<section class="learning-overview-section" id="learningTasks" hidden>.*?</section>', learning, re.S).group(0)
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        tools = learning_tools_source()
        painter = tools[tools.index('function paintLearningTasks('):tools.index('async function changeLearningTask(')]
        with sync_playwright() as p:
            for engine in (p.chromium, p.webkit):
                browser = engine.launch(headless=True)
                try:
                    for width, height in ((320, 740), (390, 844), (844, 360), (1280, 800)):
                        page = browser.new_page(viewport={'width': width, 'height': height})
                        page.set_content(styles + '<main class="wrap"><div id="studentProgress">'+section+'</div></main>')
                        page.add_script_tag(content="""
                            const $=s=>document.querySelector(s),today=()=> '2027-01-02';
                            """+UI_CONTROLS+"""
                            let groups=[{id:'eng',name:'English Study',color:'#a8bba3'},{id:'personal',name:'Personal',color:'#b9a6d8'}];
                            let items=[{id:'a',text:'Review notes',group_id:'eng',done:true},
                              {id:'b',text:'Practice speaking',group_id:'eng',color:'#ddcdee',deadline:today(),urgent:true,important:true},
                              {id:'c',text:'Go swimming',group_id:'personal'}, {id:'d',text:'Old task'}];
                            async function changeLearningTask(data){
                              if(data.action==='group_edit')Object.assign(groups.find(g=>g.id===data.id),data);
                              if(data.action==='check')Object.assign(items.find(t=>t.id===data.id),{done:data.done});
                              paintLearningTasks(items,groups);return true;
                            }
                            """+painter+"paintLearningTasks(items,groups);")
                        eng = page.locator('[data-group-id="eng"]')
                        ungrouped=page.locator('[data-group-id=""]')
                        expect(ungrouped.locator('.task-group-summary')).to_have_css('background-color','rgba(0, 0, 0, 0)')
                        expect(ungrouped.locator('.task-group-icon')).to_have_css('background-color','rgba(0, 0, 0, 0)')
                        expect(eng.locator('.task-group-icon')).to_have_css('background-color','rgb(168, 187, 163)')
                        expect(eng.locator('.task-group-count')).to_have_text('1 / 2')
                        expect(page.locator('#learningTaskDisclosure>summary')).to_have_text('To-do List')
                        expect(page.locator('#learningTaskCount')).to_have_count(0)
                        row = page.locator('[data-task-id="b"]')
                        expect(row).to_be_visible()
                        self.assertEqual(row.evaluate("e=>e.style.boxShadow.split('inset').length-1"),4)
                        self.assertTrue(row.evaluate("e=>getComputedStyle(e).backgroundColor!==''"))
                        for el in (eng,row,page.locator('#learningTasks')):
                            self.assertTrue(el.evaluate('e=>e.scrollWidth<=e.clientWidth+2'),width)
                        eng.locator('summary.task-group-summary').click()
                        expect(row).to_be_hidden()
                        expect(eng.locator('.task-group-count')).to_be_visible()
                        eng.locator('summary.task-group-summary').click()
                        row.locator('input[type=checkbox]').check()
                        expect(eng.locator('.task-group-count')).to_have_text('2 / 2')
                        expect(page.locator('[data-group-id="personal"] .task-group-count')).to_have_text('0 / 1')
                        page.close()
                finally:
                    browser.close()

    def test_task_settings_weekly_sort_and_drag(self):
        learning = (ROOT / 'frontend/pages/student-learning.html').read_text()
        section = re.search(r'<section class="learning-overview-section" id="learningTasks" hidden>.*?</section>',
                            learning, re.S).group(0)
        section = section.replace('<!-- STUDIO_INCLUDE:frontend/shared/task-repeat-options.html -->',
                                  (ROOT / 'frontend/shared/task-repeat-options.html').read_text())
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        tools = learning_tools_source()
        renderer = tools[tools.index('function paintLearningTasks('):tools.index('async function changeLearningTask(')]
        setup = tools[tools.index('function taskSortKey('):tools.index('async function refreshTaskSnapshot(')]
        with sync_playwright() as p:
            for engine in (p.chromium,p.webkit):
                browser = engine.launch(headless=True)
                try:
                    page=browser.new_page(viewport={'width':390,'height':844})
                    page.set_content(styles+'<main class="wrap">'+section+'</main>')
                    page.add_script_tag(content="""
                        const $=selector=>document.querySelector(selector),today=()=>new Date(Date.now()+9*3600000).toISOString().slice(0,10),qaIdentity=()=> 'synthetic';
                        let learningTaskBusy=false,taskRequestDraft=null,calls=[],tasks=[
                            {id:'first',text:'Manual first',position:0},{id:'due',text:'Due today',position:1,deadline:today()},
                            {id:'urgent',text:'Urgent task',position:2,urgent:true}];
                        async function changeLearningTask(data){
                            calls.push(data);
                            if(data.action==='reorder')data.ids.forEach((id,position)=>tasks.find(t=>t.id===id).position=position);
                            paintLearningTasks(tasks);return true;
                        }
                        """+UI_CONTROLS+renderer+setup+journal_dropdown_script()+"""
                        bindStudioDropdown($('#learningTaskDeadlineControl'),$('.task-deadline-picker'));
                        paintLearningTasks(tasks);
                    """)
                    expect(page.locator('#learningTaskCategory')).to_have_count(0)
                    page.locator('#learningTaskDeadlineControl>summary').click()
                    page.locator('#learningTaskTomorrow').click()
                    expect(page.locator('#learningTaskDeadline')).to_have_value(page.evaluate('new Date(Date.parse(today())+86400000).toISOString().slice(0,10)'))
                    page.locator('#learningTaskRepeat').select_option('weekly')
                    expect(page.locator('#learningTaskDeadline')).to_be_disabled()
                    expect(page.locator('#learningTaskDays')).to_be_visible()
                    expect(page.locator('#learningTaskDays input:checked')).to_have_count(1)
                    for width,height in ((320,740),(390,844),(844,390),(1280,800)):
                        page.set_viewport_size({'width':width,'height':height})
                        expect(page.locator('#learningTaskDays')).to_be_visible()
                        self.assertTrue(page.locator('#learningTaskDays').evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                    page.locator('#learningTaskDeadlineControl>summary').click()
                    page.locator('#learningTaskSort').click()
                    expect(page.locator('.task-row').first).to_have_attribute('data-task-id','due')
                    expect(page.locator('.task-moves')).to_have_count(0)
                    page.locator('#learningTaskSort').click()
                    expect(page.locator('.task-row').first).to_have_attribute('data-task-id','first')
                    # Dispatch a native drag with a DataTransfer; pointer/touch uses the same reorder action.
                    page.evaluate("""() => {
                        const source=document.querySelector('[data-task-id="first"] .task-moves');
                        const target=document.querySelector('[data-task-id="urgent"]');
                        const dataTransfer=new DataTransfer();
                        source.dispatchEvent(new DragEvent('dragstart',{dataTransfer,bubbles:true}));
                        target.dispatchEvent(new DragEvent('drop',{dataTransfer,bubbles:true,cancelable:true}));
                    }""")
                    expect(page.locator('.task-row').last).to_have_attribute('data-task-id','first')
                finally:
                    browser.close()

    def test_learning_task_text_is_edited_in_place(self):
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        learning = (ROOT / 'frontend/pages/student-learning.html').read_text()
        section = re.search(r'<section class="learning-overview-section" id="learningTasks" hidden>.*?</section>',
                            learning, re.S).group(0)
        tools = learning_tools_source()
        renderer = tools[tools.index('function paintLearningTasks('):tools.index('async function changeLearningTask(')]
        long_text = 'Read chapter six aloud and write three new expressions. ' * 4
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                for width in (320, 390, 1280):
                    page = browser.new_page(viewport={'width': width, 'height': 900})
                    popups = []
                    page.on('dialog', lambda d: (popups.append(d.message), d.dismiss()))
                    page.set_content(styles + '<main class="wrap">' + section + '<p id="elsewhere">Elsewhere</p></main>')
                    page.evaluate('text=>window.longText=text', long_text.strip())
                    page.add_script_tag(content="""
                        const $=selector=>document.querySelector(selector);
                        """ + UI_CONTROLS + """
                        let fail=false,calls=[],tasks=[{id:'one',text:longText,done:false},{id:'two',text:'새벽기도',done:false}];
                        async function changeLearningTask(data){
                            calls.push(data);if(fail)return false;
                            Object.assign(tasks.find(t=>t.id===data.id),data);paintLearningTasks(tasks);return true;
                        }
                        """ + renderer + "paintLearningTasks(tasks);")
                    rows = page.locator('.task-row')
                    first, second = rows.nth(0), rows.nth(1)
                    field = page.get_by_role('textbox', name='할 일 내용')
                    text = first.locator('.task-label>span')
                    # A long task is cut to two lines. Once opened, editing it moves nothing.
                    folded = text.bounding_box()['height']
                    if first.locator('.task-more').is_visible():
                        first.get_by_role('button', name='더 보기').click()
                        self.assertGreater(text.bounding_box()['height'], folded)
                    before = text.bounding_box()
                    first.get_by_role('button', name='수정', exact=True).click()
                    expect(field).to_be_focused()
                    expect(field).to_have_value(long_text.strip())
                    expect(field).to_have_css('background-color', 'rgb(255, 255, 255)')
                    after = field.bounding_box()
                    for key in ('x', 'y', 'width', 'height'):
                        self.assertAlmostEqual(before[key], after[key], delta=2, msg=(width, key))
                    expect(first.locator('.task-more')).to_be_hidden()
                    # Typing and clicking in the text never checks the task.
                    field.click()
                    page.keyboard.press('Space')
                    self.assertEqual(page.evaluate('calls'), [])
                    page.keyboard.press('Escape')
                    expect(text).to_have_text(long_text.strip())
                    expect(first.get_by_role('button', name='수정', exact=True)).to_be_focused()
                    self.assertEqual(page.evaluate('calls'), [])
                    # The same button saves.
                    first.get_by_role('button', name='수정', exact=True).click()
                    field.fill('Saved with the button')
                    first.get_by_role('button', name='저장', exact=True).click()
                    expect(text).to_have_text('Saved with the button')
                    # A tap elsewhere saves too, and so does opening another task.
                    first.get_by_role('button', name='수정', exact=True).click()
                    field.fill('Saved by leaving')
                    page.locator('#elsewhere').click()
                    expect(text).to_have_text('Saved by leaving')
                    first.get_by_role('button', name='수정', exact=True).click()
                    field.fill('Saved by moving on')
                    second.get_by_role('button', name='수정', exact=True).click()
                    expect(text).to_have_text('Saved by moving on')
                    expect(field).to_have_value('새벽기도')
                    # Another action on the list keeps the unsaved text.
                    field.fill('새벽기도 5:30')
                    first.get_by_role('button', name='Urgent', exact=True).click()
                    expect(first.get_by_role('button', name='Urgent', exact=True)).to_have_attribute('aria-pressed', 'true')
                    expect(field).to_have_value('새벽기도 5:30')
                    # A failed save keeps it too, and it can be sent again.
                    page.evaluate('fail=true')
                    field.press('Enter')
                    expect(field).to_have_value('새벽기도 5:30')
                    expect(field).to_be_editable()
                    page.evaluate('fail=false')
                    field.press('Enter')
                    expect(field).to_have_count(0)
                    expect(second.locator('.task-label>span')).to_have_text('새벽기도 5:30')
                    # An empty text is never sent.
                    sent = page.evaluate('calls.length')
                    second.get_by_role('button', name='수정', exact=True).click()
                    field.fill('  ')
                    field.press('Enter')
                    expect(second.locator('.task-label>span')).to_have_text('새벽기도 5:30')
                    self.assertEqual(page.evaluate('calls.length'), sent)
                    self.assertEqual(popups, [])
                    page.close()
            finally:
                browser.close()

    def test_inline_fields_and_problem_notice_replace_browser_popups(self):
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        workspace = (ROOT / 'frontend/js/teacher-booking-actions.js').read_text()
        meeting = workspace[workspace.index('function validMeetUrl('):workspace.index('function adminBookingLine(')]
        notices = (ROOT / 'frontend/js/shared-notifications.js').read_text()
        for script in (ROOT / 'frontend/js').glob('*.js'):
            code = script.read_text()
            self.assertIsNone(re.search(r'(?<![\w.])alert\(', code), script.name)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                for width in (320, 1280):
                    page = browser.new_page(viewport={'width': width, 'height': 800})
                    popups, errors = [], []
                    page.on('dialog', lambda d: (popups.append(d.message), d.dismiss()))
                    page.on('pageerror', lambda e: errors.append(str(e)))
                    page.set_content(styles + '<main class="wrap"><div id="host"></div></main>')
                    page.add_script_tag(content='const $=s=>document.querySelector(s);' + UI_CONTROLS + notices + """
                        let local=false,fail=false,calls=[];
                        async function api(path,data){calls.push(data);if(fail)throw Error('링크를 저장하지 못했습니다.');return {}}
                        """ + meeting + "$('#host').append(onlineMeetingAdmin({id:'r1',meeting_url:''}));")
                    register = page.get_by_role('button', name='회의 링크 등록')
                    register.click()
                    field = page.get_by_label('Google Meet 링크 (비우면 제거)')
                    expect(field).to_be_focused()
                    self.assertGreaterEqual(field.bounding_box()['height'], 44)
                    self.assertTrue(page.locator('#host').evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                    field.press('Escape')
                    expect(register).to_be_focused()
                    register.click()
                    field.fill('not a link')
                    field.press('Enter')
                    toast = page.locator('#studioToast.show')
                    expect(toast).to_contain_text('올바른 Google Meet 링크를 입력해 주세요.')
                    expect(field).to_have_value('not a link')
                    self.assertEqual(page.evaluate('calls'), [])
                    # The message waits to be closed and is not repeated in the error panel.
                    page.wait_for_timeout(4500)
                    expect(toast).to_be_visible()
                    expect(page.locator('.studio-visible-error:visible')).to_have_count(0)
                    box = toast.bounding_box()
                    self.assertGreaterEqual(box['x'], 0)
                    self.assertLessEqual(box['x'] + box['width'], width)
                    toast.get_by_role('button', name='닫기').click()
                    expect(toast).to_have_count(0)
                    field.fill('https://meet.google.com/abc-defg-hij')
                    page.get_by_role('button', name='저장', exact=True).click()
                    expect(page.get_by_role('link', name='수업 입장')).to_be_visible()
                    expect(field).to_have_count(0)
                    self.assertEqual(page.evaluate('calls'), [{'id': 'r1', 'url': 'https://meet.google.com/abc-defg-hij'}])
                    self.assertEqual((popups, errors), ([], []))
                    page.close()
            finally:
                browser.close()

    def test_daily_delete_failure_is_local_and_retryable(self):
        source = (ROOT / 'frontend/js/beatitudes.js').read_text()
        delete_action = source[source.index('function dailyDeleteButton('):source.index('function dailyPostCard(')]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.set_content('<article id="post"></article><article id="other"></article>'
                                 '<form id="dailyAdminForm"><input name="id"></form><dialog id="dailyPostPopup"></dialog>')
                page.add_script_tag(content="""
                    const $=selector=>document.querySelector(selector);
                    """ + UI_CONTROLS + """
                    let local=false,dailyPopupId=null,failed=true,requests=[],reloads=[];
                    const communityOwner=()=> 'teacher',canManagePosts=()=>true;
                    async function api(path,data){requests.push(data.id);if(failed)throw Error('삭제 요청 실패');return {ok:true}}
                    const loadDaily=async()=>reloads.push('feed'),loadDailyAdmin=async()=>reloads.push('admin');
                    """ + delete_action + """$('#post').append(dailyDeleteButton({id:'one'}));
                    $('#other').append(dailyDeleteButton({id:'two'},true));""")
                delete = page.locator('#post button')
                page.once('dialog', lambda dialog:dialog.accept())
                delete.click()
                expect(page.locator('#post [role=alert]')).to_have_text('삭제 요청 실패')
                expect(page.locator('#other [role=alert]')).to_have_text('')
                expect(delete).to_be_enabled()
                self.assertEqual(page.evaluate('reloads'),[])
                page.evaluate('failed=false')
                page.once('dialog', lambda dialog:dialog.accept())
                delete.click()
                expect(page.locator('#post [role=alert]')).to_have_text('')
                expect(delete).to_be_enabled()
                self.assertEqual(page.evaluate('requests'),['one','one'])
                self.assertEqual(page.evaluate('reloads'),['feed'])
                page.once('dialog', lambda dialog:dialog.accept())
                page.locator('#other button').click()
                self.assertEqual(page.evaluate('reloads'),['feed','admin'])
            finally:
                browser.close()

    def test_shared_action_icons_preserve_button_labels(self):
        source=(ROOT/'frontend/js/workspace-ui.js').read_text()
        action_script=source[source.index('// Shared text + icon action vocabulary.'):]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            try:
                page=browser.new_page()
                page.set_content('<button id="save">저장</button><button id="pay">결제하기</button><button id="old"><svg></svg>저장</button>')
                page.add_script_tag(content=UI_CONTROLS+action_script)
                expect(page.locator('#save')).to_have_attribute('data-action-icon','save')
                expect(page.locator('#save')).to_have_text('저장')
                expect(page.locator('#pay')).not_to_have_attribute('data-action-icon','save')
                expect(page.locator('#old')).not_to_have_attribute('data-action-icon','save')
                page.evaluate("""()=>{const b=document.createElement('button');b.id='new';b.textContent='삭제';document.body.append(b)}""")
                expect(page.locator('#new')).to_have_attribute('data-action-icon','trash')
                page.locator('#new').evaluate("b=>b.textContent='수정'")
                expect(page.locator('#new')).to_have_attribute('data-action-icon','edit')
                # Each fixture loads the shared controls once in its own JS context.
                page.close()
                page=browser.new_page()
                page.set_content('<main><button id="journal">Daily Blessing</button><button id="learningJournal">My Journal</button><button id="booking">수업 예약하기</button><button id="search">통합 검색</button><button id="vocab">단어장 복습 · 0</button><button id="mistakes">오답노트 · 3</button><button id="urgent" aria-pressed="true">Urgent</button><button id="important">Important</button><button id="reader" data-study-icon="play">Reader</button><div contenteditable="true"><button id="authored">저장</button></div></main>')
                page.add_script_tag(content=UI_CONTROLS+action_script)
                for selector,icon,label in [
                    ('#booking','calendar','수업 예약하기'),('#search','search','통합 검색'),
                    ('#journal','note','Daily Blessing'),('#learningJournal','note','My Journal'),
                    ('#vocab','repeat','단어장 복습 · 0'),('#mistakes','mistakes','오답노트 · 3'),
                    ('#urgent','urgent','Urgent'),('#important','star','Important'),
                ]:
                    expect(page.locator(selector)).to_have_attribute('data-action-icon',icon)
                    expect(page.locator(selector)).to_have_accessible_name(label)
                expect(page.locator('#urgent')).to_have_attribute('aria-pressed','true')
                expect(page.locator('#reader')).not_to_have_attribute('data-action-icon','book')
                expect(page.locator('#authored')).not_to_have_attribute('data-action-icon','save')
                page.locator('#mistakes').evaluate("b=>b.textContent='오답노트 · 12'")
                expect(page.locator('#mistakes')).to_have_attribute('data-action-icon','mistakes')
                expect(page.locator('#mistakes')).to_have_accessible_name('오답노트 · 12')
                # Late explicit study icons must supersede the shared icon and restore
                # the ordinary label icon when the specialized control is removed.
                search=page.locator('#search')
                search.evaluate("b=>b.dataset.studyIcon='search'")
                expect(search).not_to_have_attribute('data-action-icon','search')
                search.evaluate("b=>delete b.dataset.studyIcon")
                expect(search).to_have_attribute('data-action-icon','search')
                search.evaluate("b=>b.append(document.createElementNS('http://www.w3.org/2000/svg','svg'))")
                expect(search).not_to_have_attribute('data-action-icon','search')
                search.evaluate("b=>b.querySelector('svg').remove()")
                expect(search).to_have_attribute('data-action-icon','search')
                search.evaluate("b=>b.parentElement.setAttribute('contenteditable','plaintext-only')")
                expect(search).not_to_have_attribute('data-action-icon','search')
                search.evaluate("b=>b.parentElement.removeAttribute('contenteditable')")
                expect(search).to_have_attribute('data-action-icon','search')
                expect(search).to_have_accessible_name('통합 검색')
            finally:
                browser.close()

    def test_reader_progress_avoids_redundant_dom_mutation(self):
        reader = (ROOT/'frontend/js/teacher-reader.js').read_text()
        painter = reader[reader.index(' function paintPosition(){'):reader.index(' function seekDocument(')]
        bookmarks = reader[reader.index(' function bookmarkLocation(){'):reader.index(' function resetReaderNavigation(){')]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.set_content('<input id="p" type="range" min="0" max="1000"><span id="readerProgressText"></span><span id="readerSavedPosition"></span><button id="readerBookmark"></button>')
                page.add_script_tag(content="""const $r=id=>document.getElementById(id),
                progress=$r('p'),page=()=>({label:'1',page:1,sourceOffset:0,text:'x'.repeat(100000)}),
                bookmarkButton=$r('readerBookmark'),documentId='fixture',bookmarks=[{page:1,offset:5000}],bookmarkBusy=false,busy=false,
                studyIcon=(node,kind,label)=>{node.dataset.studyIcon=kind;node.title=label;node.setAttribute('aria-label',label)},
                progressBounds=[{start:0,end:1}],pdfSpeechPlans=new Map(),
                pageIndex=0,wordCounts=[{tail:0,words:10000}],speed={value:'1'},atPageStart=false;
                let position=0;
                """+bookmarks+painter)
                measured = page.evaluate("""()=>{
                    const observer=new MutationObserver(()=>{});
                    observer.observe(document.body,{subtree:true,attributes:true,childList:true});
                    const start=performance.now();
                    for(let i=0;i<10000;i++){position=i*5;paintPosition()}
                    const mutations=observer.takeRecords().length;observer.disconnect();
                    return {mutations,ms:performance.now()-start,value:progress.value,percent:$r('readerProgressText').textContent};
                }""")
                print(f'Reader progress 10k simulated callbacks: {measured}',flush=True)
                self.assertLess(measured['mutations'],300)
                self.assertEqual(measured['value'],'500')
                self.assertEqual(measured['percent'],'50%')
            finally:
                browser.close()

    def test_anchor_survives_mixed_page_zoom(self):
        runtime = (ROOT/'frontend/js/study-runtime.js').read_text()
        helpers = runtime[runtime.index('function captureStudyAnchor'):runtime.index('// One position manager')]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page()
                page.set_content('''<div id="pane" style="height:220px;width:300px;overflow:auto"><div id="pages">
                <div style="height:430px"></div><div style="height:660px"></div><div style="height:320px"></div>
                </div></div>''')
                page.add_script_tag(path=str(ROOT/'frontend/js/study-source.js'))
                page.add_script_tag(content=helpers)
                result = page.evaluate('''()=>{
                    const pane=document.querySelector('#pane'), items=document.querySelector('#pages').children;
                    pane.scrollTop=700;
                    const anchor=captureStudyAnchor(pane,items),before=anchor.y;
                    items[0].style.height='720px';items[1].style.height='1020px';
                    restoreStudyAnchor(pane,anchor,true);
                    const after=captureStudyAnchor(pane,items);
                    return {same:after.node===anchor.node,error:Math.abs(before-after.y)};
                }''')
                self.assertTrue(result['same'])
                self.assertLess(result['error'],.005)
            finally:
                browser.close()


    def test_teacher_student_detail_mobile_tabs_fit_and_survive_resize(self):
        shell=(ROOT/'static/index.html').read_text()
        styles=''.join((ROOT/path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',shell))
        markup=(ROOT/'frontend/pages/student-management.html').read_text()
        navigation=UI_CONTROLS+(ROOT/'frontend/js/compact-navigation.js').read_text()
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page=browser.new_page(viewport={'width':1024,'height':900})
                page.set_content(styles+'<body data-studio-session-role="teacher"><main class="wrap">'+markup+'</main></body>')
                page.evaluate("""()=>{
                    const root=document.getElementById('extras');
                    root.classList.remove('hidden');root.dataset.studentManagement='overview';
                    document.getElementById('adminStudentDirectory').classList.add('hidden');
                    document.getElementById('adminSelectedStudent').classList.remove('hidden');
                    document.getElementById('studentManagementName').textContent='Sample Student';
                    document.getElementById('studentManagementAvatar').textContent='S';
                    document.getElementById('adminStudentDetails').innerHTML='<div class="student-identity-grid"><div class="student-identity-info"><div class="admin-student-info"><p class="student-info-line">sample-student-long-test-id-12345678901234567890</p></div></div><div class="student-assessment-inline"><label class="student-level-inline">Level<select><option>A long assessment level label</option></select></label><label class="student-goal-inline">Goal<textarea>Sample goal</textarea></label></div></div><div class="admin-details-grid"><section class="card" data-student-pane="overview">Student information</section><section class="card" data-student-pane="learning">Learning activity</section></div>';
                    document.getElementById('extraTeacherForms').closest('.card').hidden=true;
                    for(const button of root.querySelectorAll('[data-student-tab]'))button.onclick=()=>{
                        root.dataset.studentManagement=button.dataset.studentTab;
                        for(const b of root.querySelectorAll('[data-student-tab]'))b.setAttribute('aria-pressed',String(b===button));
                    };
                }""")
                page.add_script_tag(content=navigation)
                tabs=page.locator('#extras .student-management-tabs')
                for width in (1024,320,360,390,430,640,760,1024,390):
                    with self.subTest(width=width):
                        page.set_viewport_size({'width':width,'height':900})
                        page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>requestAnimationFrame(r))))")
                        self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'))
                        self.assertTrue(tabs.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                        if width<=760:
                            expect(tabs.locator('[data-student-tab]:visible')).to_have_count(6)
                            expect(tabs.locator('[data-adaptive-overflow]')).to_have_count(0)
                            expect(tabs.locator('.studio-adaptive-trigger')).to_be_hidden()
                            self.assertEqual(tabs.evaluate('e=>getComputedStyle(e).display'),'grid')
                            boxes=[b.bounding_box() for b in tabs.locator('[data-student-tab]').all()]
                            self.assertEqual(len({round(b['y']) for b in boxes}),2)
                            for i,b in enumerate(boxes):
                                self.assertGreaterEqual(b['height'],44)
                                self.assertGreaterEqual(b['x'],0)
                                self.assertLessEqual(b['x']+b['width'],width+1)
                                if i%3:
                                    self.assertAlmostEqual(b['y'],boxes[i-1]['y'],delta=1)
                                    self.assertGreaterEqual(b['x'],boxes[i-1]['x']+boxes[i-1]['width']-1)
                            expect(page.locator('#adminStudentDetails select')).to_be_visible()
                            expect(page.locator('#adminStudentDetails textarea')).to_be_visible()
                            for control in page.locator('#adminStudentDetails :is(select,textarea)').all():
                                b=control.bounding_box()
                                self.assertGreaterEqual(b['x'],0)
                                self.assertLessEqual(b['x']+b['width'],width+1)
                            tabs.locator('[data-student-tab="learning"]').click()
                            expect(tabs.locator('[data-student-tab="learning"]')).to_have_attribute('aria-pressed','true')
                            expect(page.locator('[data-student-pane="learning"]')).to_be_visible()
                            tabs.locator('[data-student-tab="overview"]').click()
                        else:
                            self.assertEqual(tabs.evaluate('e=>getComputedStyle(e).display'),'flex')
                            expect(tabs.locator('[data-student-tab="overview"]')).to_be_visible()
            finally:
                browser.close()


class VocabularyPracticeLayout(unittest.TestCase):
    def test_compact_notebook_unified_player_and_view_only_recall(self):
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        student = dict(id='learner', name='Example', enrollment_status='active')
        word = dict(id='word-1', kind='vocab', owner=student['id'],
                    expression='Hello I am happy today -', meaning='오늘 행복해요', mastered=True, created=int(time.time()),
                    source_kind='journal', source_id='example-entry')
        data = {
            '/api/config': {},
            '/api/student/me': dict(student=student, teacher=False),
            '/api/studio/workspace': dict(students=[student], items=[word]),
            '/api/studio/pronunciation': dict(enabled=True),
        }

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=load_studio_page())
            if path.startswith('/api/'):
                return route.fulfill(json=data.get(path, dict(items=[], records=[], voices=[], slots=[], orders=[])))
            return route.abort()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport=dict(width=390, height=844), service_workers='block')
                page.set_default_timeout(6000)
                page.route('**/*', serve)
                page.goto('https://studio.test/?page=passes')
                expect(page.locator('#passes')).to_be_visible()
                page.evaluate("view('myLessons', false, {learningTab:'vocab'});selectNotebookPane('vocab')")
                card = page.locator('#vocabCard')
                entry = card.locator('.notebook-vocab-entry')
                expect(entry).to_be_visible()
                heading = entry.locator('.vocab-entry-heading')
                expect(card.get_by_text('Mastered',exact=True)).to_have_count(0)
                title = heading.locator('b')
                player = entry.locator('.vocab-pronunciation > .source-study-player')
                shadow = entry.locator('.vocab-pronunciation').get_by_role('button', name='Shadowing', exact=True)
                listen = entry.locator('.vocab-pronunciation').get_by_role('button', name='Practice', exact=True)
                expect(listen).to_have_count(0)
                expect(player).to_be_hidden()
                expect(title).to_have_css('font-size', '18px')
                expect(entry.get_by_role('button', name='원문 보기')).to_have_text('원문')
                for width, height in ((320,740),(390,844),(844,390),(1440,900)):
                    with self.subTest(width=width):
                        page.set_viewport_size(dict(width=width,height=height))
                        self.assertTrue(heading.evaluate("""e=>{
                            const t=e.querySelector('b'),icon=e.parentElement.querySelector('.study-shadow-toggle');
                            const a=t.getBoundingClientRect(),b=icon.getBoundingClientRect();
                            return b.height>=43 && b.width>=43 && a.right<=b.left+1
                                && a.top<b.bottom && b.top<a.bottom && b.right<=e.parentElement.getBoundingClientRect().right+1;
                        }"""))
                        self.assertTrue(card.locator('.list-filters').evaluate("""e=>{
                            const labels=[...e.querySelectorAll(':scope > label')].filter(n=>n.getClientRects().length).map(n=>n.getBoundingClientRect());
                            return labels.length===2 && Math.abs(labels[0].bottom-labels[1].bottom)<2;
                        }"""))
                        expect(shadow).to_have_attribute('aria-pressed','false')
                        shadow.click()
                        expect_shadowing_state(shadow, True)
                        expect(player.locator('.learning-practice')).to_have_css('border-top-width','0px')
                        expect(player.locator('.learning-practice')).to_have_css('padding-top','0px')
                        dock = player.locator('.reader-control-dock')
                        settings = dock.locator('.reader-dock-settings')
                        size = dock.get_by_label('읽기 글자 크기', exact=True)
                        expect(size).to_be_hidden()
                        self.assertTrue(dock.evaluate("e=>e.scrollWidth<=e.clientWidth+1"))
                        settings.locator('summary').click()
                        expect(size).to_be_visible()
                        size.select_option('32')
                        expect(title).to_have_css('font-size','32px')
                        if width==390:
                            size.select_option('96')
                            expect(title).to_have_css('font-size','96px')
                            self.assertTrue(heading.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                        size.select_option('22')
                        settings.locator('summary').click()
                        expect(size).to_be_hidden()
                        if os.environ.get('STUDENT_UX_SCREENSHOTS') and width in (390,1440):
                            dest=Path(os.environ['STUDENT_UX_SCREENSHOTS']);dest.mkdir(parents=True,exist_ok=True)
                            card.screenshot(path=str(dest/f'notebook-{width}.png'),animations='disabled')
                        shadow.click()
                        expect(player).to_be_hidden()
                        expect_shadowing_state(shadow, False)
                expect(card.locator('#vocabCount')).to_have_text('1개')
                page.locator('[data-vocab-recall=expression]').click()
                expect(title).to_be_hidden()
                expect(shadow).to_be_hidden()
                entry.get_by_role('button',name='영어 표현 보기').click()
                expect(title).to_be_visible()
                expect(shadow).to_be_visible()
                shadow.click()
                player.locator('.reader-dock-settings>summary').click()
                player.get_by_role('button',name='Reader',exact=True).click()
                expect(player.locator('.study-read-dock')).to_be_visible()
                player.locator('.reader-dock-settings>summary').press('Control+f')
                player.get_by_role('searchbox').fill('happy')
                expect(player.locator('.reader-search-tools output')).to_have_text('1 / 1')
                self.assertEqual(page.evaluate("String([...CSS.highlights.get('studio-reader-match')][0])"), 'happy')
                player.locator('.reader-dock-settings>summary').click()
                player.get_by_role('button',name='Shadowing',exact=True).click()
                self.assertFalse(page.evaluate("CSS.highlights.has('studio-reader-match')"))
                expect(player.locator('.shadow-control-dock')).to_be_visible()
                entry.get_by_role('button',name='다시 가리기').click()
                expect(player).to_be_hidden()
                self.assertTrue(page.evaluate('vocabItems[0].mastered'))
                page.close()
            finally:
                browser.close()

    def test_vocab_management_dropdown_preserves_row_and_draft(self):
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        student = dict(id='learner', name='Example', enrollment_status='active')
        word = dict(id='word-1', kind='vocab', owner=student['id'], expression='Learning',
                    meaning='학습', created=int(time.time()))
        data = {
            '/api/config': {},
            '/api/student/me': dict(student=student, teacher=False),
            '/api/studio/workspace': dict(students=[student], items=[word]),
            '/api/learning/vocab-practice': dict(practice=dict(original='', revision=0), ai_enabled=True),
        }

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=load_studio_page())
            if path.startswith('/api/'):
                return route.fulfill(json=data.get(path, dict(items=[], records=[], voices=[], slots=[], orders=[])))
            return route.abort()

        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                for width, height in ((1440, 900), (320, 740)):
                    with self.subTest(width=width):
                        page = browser.new_page(viewport=dict(width=width, height=height), service_workers='block')
                        page.set_default_timeout(6000)
                        page.route('**/*', serve)
                        page.goto('https://studio.test/?page=passes')
                        expect(page.locator('#passes')).to_be_visible()
                        page.evaluate("view('myLessons', false, {learningTab:'vocab'});selectNotebookPane('vocab')")
                        row = page.locator('.notebook-vocab-entry .vocab-pronunciation > .source-study-actions')
                        trigger = row.locator('.vocab-management > summary')
                        menu = row.locator('.vocab-management-actions')
                        trigger.evaluate("e => e.scrollIntoView({block:'center', behavior:'instant'})")
                        before = (row.bounding_box(), trigger.bounding_box())
                        trigger.click()
                        self.assertEqual((row.bounding_box(), trigger.bounding_box()), before)
                        expect(menu).to_have_css('padding', '1px')
                        expect(menu).to_have_css('row-gap', '0px')
                        expect(menu.get_by_role('button').first).to_have_css('padding-left', '5px')
                        expect(menu).to_be_in_viewport(ratio=0.99)
                        for label in ('오답노트', '표현 편집', '삭제'):
                            item = menu.get_by_text(label, exact=True)
                            item.click(trial=True)
                            self.assertNotEqual(item.evaluate('e=>getComputedStyle(e).color'),
                                                menu.evaluate('e=>getComputedStyle(e).backgroundColor'), label)
                        page.keyboard.press('Escape')
                        expect(menu).to_be_hidden()
                        expect(trigger).to_be_focused()
                        trigger.press('Enter')
                        expect(menu).to_be_visible()
                        page.mouse.click(3, height // 2)
                        expect(menu).to_be_hidden()
                        writing=page.locator('.notebook-vocab-entry .expression-writing-actions').get_by_role('button',name='영작하기',exact=True)
                        expect(writing).to_be_visible()
                        writing.click()
                        expect(menu).to_be_hidden()
                        expect(page.locator('.vocab-writing-panel').get_by_role('button',name='AI 다듬기',exact=True)).to_be_visible()
                        draft = page.locator('.vocab-writing-panel textarea')
                        draft.fill('Learning takes time.')
                        trigger.click()
                        if width == 320:
                            expect(page.locator('#supportFloat')).to_be_hidden()
                        menu.get_by_text('표현 편집', exact=True).click()
                        expect(menu).to_be_hidden()
                        expression = page.get_by_label('영어 표현 편집')
                        expect(expression).to_be_visible()
                        expect(expression).to_have_value(word['expression'])
                        expect(draft).to_have_value('Learning takes time.')
                        page.close()
            finally:
                browser.close()

    def test_vocab_writing_and_progress_periods(self):
        source = learning_tools_source()
        runtime = (ROOT / 'frontend/js/study-runtime.js').read_text()
        toggles = runtime[runtime.index('function bindStudySelection('):runtime.index('function studyReadingSizeControl(')]
        toggles+=source[source.index('let passagePlayerId='):source.index('function notebookPractice(')]
        writing = source[source.index('function attachExpressionWriting('):
                         source.index("let vocabularyRecall='off'")]
        progress = source[source.index('const progressPeriods='):
                          source.index('async function refreshLearningOverview()')]
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport={'width':900,'height':1000})
                page.set_content(styles + '''<main class="wrap"><section id="myLessons"><div id="notesPanel"><div id="entry" class="notebook-vocab-entry">
                    <div id="actions" class="notebook-entry-actions"></div></div></div>
                    <div id="studentProgress"><div id="myProgressPeriod" class="studio-segments"><button data-progress-period="today">Today</button>
                    <button data-progress-period="this_week">This Week</button><button data-progress-period="month">This Month</button>
                    <button data-progress-period="all">All Time</button></div><p id="myProgressSpan"></p><div id="myProgressEncouragement" hidden></div>
                    <div id="myProgressDetails" hidden></div><div id="myProgressList"></div><div id="myProgressMoreList"></div></div></section></main>''')
                page.add_script_tag(path=ROOT / "frontend/js/shared-notifications.js")
                page.add_script_tag(content="""
                    const $=s=>document.querySelector(s);
                    const local=false, qaIdentity=()=> 'student',canUseVocabulary=()=>allowed;
                    """ + UI_CONTROLS + """
                    let calls=[],practice={original:'',corrected:'',feedback:'',revision:0},candidates=[],mistakes=[],spoken='';
                    async function api(path,data){
                        calls.push(data?.action||'read');
                        if(data?.action==='correct'){
                            if(!data.consent)throw new Error('missing consent');
                            practice={original:data.original,corrected:'I made progress.',feedback:'Use past tense.',revision:1};
                            candidates=[{key:'a',before:'I make progress.',after:'I made progress.',saved:false}];
                        }
                        if(data?.action==='save_mistakes'){
                            candidates[0].saved=true;mistakes=[{before:'I make progress.',after:'I made progress.'}];
                        }
                        return structuredClone({practice,ai_enabled:true,candidates,mistakes,saved:mistakes.length});
                    }
                    let allowed=true,disposed=0;
                    const requestStudyNotice=async()=>true;
                    function openPractice(title,text,examples,parallel,shadow,host,share,inline,day,options){
                        if(!host?.isConnected||!shadow||!inline||!options.isCurrent())throw Error('Invalid inline practice');
                        spoken=text;host.append(make('div','learning-practice',text));
                    }
                    function disposeInlineStudy(host){if(host.querySelector('.learning-practice'))disposed++}
                    const openMyMistakes=async()=>{};
                """ + toggles + writing + progress + """
                    attachExpressionWriting($('#entry'),$('#actions'),{id:'test'},()=>allowed);
                    progressSnapshot={day:'2026-12-19',month:'2026-12',periods:{
                        today:{days:1,lessons:0,journals:1},this_week:{days:3,lessons:2,journals:1},month:{days:4,lessons:2,journals:1},all:{days:20,lessons:10,journals:8}}};
                    paintProgress();
                """)
                self.assertEqual(page.evaluate('calls.length'),0)
                page.get_by_role('button',name='오답노트',exact=True).click()
                expect(page.locator('.vocab-linked-mistakes')).to_contain_text('연결된 오답 없음')
                page.get_by_role('button',name='영작하기',exact=True).click()
                field=page.locator('.vocab-writing-panel textarea')
                expect(field).to_be_enabled()
                draft=page.locator('.vocab-writing-panel>.source-study-tools .study-shadow-toggle')
                expect(draft).to_be_disabled()
                field.fill('I make progress.')
                page.evaluate('allowed=false')
                draft.click()
                expect(draft).to_have_attribute('aria-pressed','false')
                self.assertEqual(page.evaluate('spoken'),'')
                page.evaluate('allowed=true')
                field.evaluate('e=>{e.focus();e.setSelectionRange(2,6)}')
                draft.click()
                expect(draft).to_have_attribute('aria-pressed','true')
                expect(page.locator('.vocab-writing-panel>.source-study-tools>.source-study-player')).to_have_text('make')
                field.fill('I make progress!')
                expect(draft).to_have_attribute('aria-expanded','false')
                expect(page.locator('#entry .learning-practice')).to_have_count(0)
                self.assertEqual(page.evaluate('disposed'),1)
                field.fill('I make progress.')
                page.get_by_role('button',name='AI 다듬기',exact=True).click()
                expect(page.locator('.vocab-writing-result')).to_contain_text('I made progress.')
                corrected=page.locator('.vocab-writing-result').get_by_role('button',name='Shadowing')
                page.locator('.vocab-corrected-text').evaluate('e=>getSelection().setBaseAndExtent(e.firstChild,2,e.firstChild,6)')
                corrected.click()
                expect(page.locator('.vocab-writing-result .source-study-player')).to_have_text('made')
                page.locator('.vocab-writing-result input[type=checkbox]').check()
                page.get_by_role('button',name='선택한 오답 저장').click()
                expect(page.locator('.vocab-linked-mistakes')).to_contain_text('연결된 오답 1개')
                self.assertEqual(page.evaluate('disposed'),2)
                corrected.click()
                self.assertEqual(page.evaluate('spoken'),'I made progress.')
                linked=page.locator('.vocab-linked-row .study-shadow-toggle')
                linked.click()
                expect_shadowing_state(corrected, False)
                expect_shadowing_state(linked, True)
                expect(page.locator('.vocab-linked-row .source-study-player')).to_have_text('I made progress.')
                page.get_by_role('button',name='오답노트',exact=True).click()
                expect(linked).to_have_attribute('aria-expanded','false')
                draft.click()
                expect(page.locator('.vocab-writing-panel>.source-study-tools>.source-study-player')).to_have_text('I make progress.')
                draft.click()
                expect(draft).to_have_attribute('aria-pressed','false')
                corrected.click()
                page.get_by_role('button',name='영작하기',exact=True).click()
                expect(page.locator('#entry .learning-practice')).to_have_count(0)
                self.assertEqual(page.evaluate('disposed'),6)
                self.assertEqual(page.evaluate('calls'),['read','read','correct','save_mistakes'])
                page.get_by_role('button',name='영작하기',exact=True).click()
                choice=lambda name:page.locator(f'#myProgressPeriod [data-progress-period={name}]')
                expect(choice('today')).to_have_attribute('aria-pressed','true')
                for period, days in [('this_week',3),('month',4),('all',20),('today',1)]:
                    choice(period).click()
                    expect(choice(period)).to_have_attribute('aria-pressed','true')
                    expect(page.locator('#myProgressList')).to_contain_text(f'{days}일')
                page.evaluate("progressSnapshot={day:'2026-12-19',month:'2026-12',periods:{month:{days:3,lessons:2,journals:null}}};progressPeriod='all';paintProgress()")
                expect(page.locator('#myProgressList')).to_contain_text('비공개')
                expect(choice('month')).to_have_attribute('aria-pressed','true')
                expect(choice('all')).to_be_hidden()
                for width in (900,375):
                    page.set_viewport_size({'width':width,'height':1000})
                    self.assertTrue(page.locator('#entry').evaluate(
                        'e=>e.scrollWidth<=e.clientWidth+2'))
            finally:
                browser.close()


    def test_review_perks_dialog_is_compact_and_keeps_selection_rules_at_selection(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        reviews = (ROOT / 'frontend/pages/reviews.html').read_text()
        hooks = (ROOT / 'frontend/js/learning-navigation.js').read_text()
        callbacks = '\n'.join(line for line in hooks.splitlines()
                              if line.startswith(("$('#reviewPerksOpen').onclick",
                                                  "$('#reviewPerksClose').onclick")))
        gift_choice = shell.split('<dialog id="giftChoiceDialog"', 1)[1].split('</dialog>', 1)[0]
        self.assertIn('기간 내 미선택 시 혜택이 소멸됩니다.', gift_choice)
        self.assertIn('선택 후 변경할 수 없습니다.', gift_choice)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page()
                page.set_content(styles + '<main class="wrap">' + reviews + '</main>')
                page.locator('#reviews').evaluate('e=>e.classList.remove("hidden")')
                page.add_script_tag(content=(ROOT/'frontend/js/ui-controls.js').read_text()+"\nconst $=s=>document.querySelector(s);" + callbacks)
                dialog = page.locator('#reviewPerksDialog')
                for width in (1280, 844, 390, 320):
                    with self.subTest(width=width):
                        page.set_viewport_size({'width': width, 'height': 800})
                        label = page.locator("#reviewPerksOpen span")
                        phone = width <= 700
                        self.assertEqual(label.evaluate("e=>parseFloat(getComputedStyle(e).fontSize)"), 17 if phone else 20)
                        self.assertTrue(page.locator("#reviewPerks").evaluate("e=>e.scrollWidth<=e.clientWidth+1"))
                        card = page.locator('#reviewPerks').bounding_box()
                        cup = page.locator('#reviewPerksOpen svg').bounding_box()
                        caption = label.bounding_box()
                        self.assertAlmostEqual(card['height'], 46 if phone else 60, delta=1)
                        self.assertEqual(cup['width'], 30 if phone else 40)
                        self.assertAlmostEqual(caption['x'] - cup['x'] - cup['width'], 6 if phone else 8, delta=1)
                        self.assertAlmostEqual(cup['x'] - card['x'],
                                               card['x'] + card['width'] - caption['x'] - caption['width'], delta=1)
                        for item in (cup, caption):
                            self.assertAlmostEqual(item['y'] + item['height']/2,
                                                   card['y'] + card['height']/2, delta=1)
                        page.locator('#reviewPerksOpen').click()
                        expect(dialog).to_be_visible()
                        for text in (label, dialog.locator('#reviewPerksTitle span')):
                            expect(text).to_have_css('font-family', 'Georgia, serif')
                            expect(text).to_have_css('font-weight', '400')
                        icon = dialog.locator('.review-perks-coffee-icon')
                        expect(icon).to_be_visible()
                        expect(icon.locator('use')).to_have_attribute('href', '#reviewCoffeeArtwork')
                        self.assertEqual(page.locator('#reviewPerksOpen #reviewCoffeeArtwork').count(), 1)
                        self.assertGreater(icon.evaluate('e=>e.getBBox().width'), 0)
                        expect(dialog).to_contain_text('네이버 플레이스 후기도 포함됩니다.')
                        expect(dialog).to_contain_text('후기 내용과 별점에 관계없이')
                        self.assertNotIn('기간 내 미선택', dialog.inner_text())
                        self.assertNotIn('7일', dialog.inner_text())
                        self.assertLessEqual(dialog.bounding_box()['width'], min(480, width - 24) + 1)
                        self.assertTrue(dialog.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                        expect(dialog.locator('dl > div')).to_have_count(2)
                        close = dialog.get_by_role('button', name='닫기')
                        self.assertGreaterEqual(close.bounding_box()['height'], 44)
                        close.click()
                        expect(dialog).not_to_be_visible()
                page.locator('#reviewPerksOpen').click()
                page.keyboard.press('Escape')
                expect(dialog).not_to_be_visible()
            finally:
                browser.close()


    def test_guest_home_card_and_korean_introduction_typography(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        pages = ''.join((ROOT / 'frontend/pages' / name).read_text()
                        for name in ('home.html', 'studio-introduction.html', 'trial.html'))
        from studio_pass_catalog import render_pass_values
        pages = render_pass_values(pages)
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page()
                page.set_content(styles + '<main class="wrap">' + pages + '</main>')
                card = page.locator('#guestAccessCard')
                for width in (1280, 390, 320):
                    with self.subTest(width=width):
                        page.set_viewport_size({'width': width, 'height': 900})
                        self.assertTrue(card.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                        for ident in ('guestTrialOpen','heroRegister','heroSignIn','guestRecover','homePrices','homeFaq'):
                            action=card.locator('#'+ident)
                            expect(action).to_be_visible()
                            self.assertGreaterEqual(action.bounding_box()['height'], 44)
                        for ident in ('heroRegister','heroSignIn'):
                            link=card.locator('#'+ident)
                            self.assertEqual(link.evaluate('e=>getComputedStyle(e).borderTopWidth'),'0px')
                            self.assertEqual(link.evaluate('e=>getComputedStyle(e).backgroundColor'),'rgba(0, 0, 0, 0)')
                        self.assertIn('Gowun Dodum', card.locator('h2').evaluate('e=>getComputedStyle(e).fontFamily'))
                        self.assertIn('Georgia', card.locator('.trial-price').evaluate('e=>getComputedStyle(e).fontFamily'))
                page.locator('#account').evaluate('e=>e.classList.add("hidden")')
                page.locator('#about').evaluate('e=>e.classList.remove("hidden")')
                expect(page.locator('#about .about-trial-offer')).to_have_count(0)
                expect(page.locator('#aboutTrialStart')).to_be_visible()
                for selector in ('#about .teacher-intro .hero h1', '#about .studio-about-copy p', '#studioLessons p'):
                    for item in page.locator(selector).all():
                        self.assertIn('Gowun Dodum', item.evaluate('e=>getComputedStyle(e).fontFamily'))
            finally:
                browser.close()

    def test_related_learning_actions_stay_in_one_row(self):
        """Exercise the real late journal styles, notebook disclosures and saved survey."""
        from urllib.parse import urlsplit
        from studio_page import load_studio_page

        learner = dict(id='fixture', name='Example', enrollment_status='active')
        day = '2026-12-19'
        responses = {
            '/api/student/me': dict(student=learner),
            '/api/studio/workspace': dict(students=[learner], items=[
                dict(id='word', owner='fixture', kind='vocab', expression='hello', meaning='안녕', created=int(time.time()))]),
            '/api/studio/opic-survey': dict(account='fixture', version=1, revision=1, answers=[[0],[0],[0],[0,2],[0],[0],[0]]),
            '/api/studio/speaking-results': dict(account='fixture', rows=[], library={}),
            '/api/student/diary': dict(today=day, items=[
                dict(entry_id='demo', day=day, original='I go.', corrected='I went.', visibility='private', free_topic=True)]),
            '/api/diary/community': dict(items=[
                dict(post_key='demo', day=day, display_name='Example', corrected='Hello.', music=dict(track='morning', start=0, length=5))]),
        }

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=load_studio_page())
            if path.startswith('/static/speaking-kit/') or path == '/static/speaking-review.css':
                return route.fulfill(path=ROOT / path.lstrip('/'))
            if path.startswith('/api/'):
                return route.fulfill(json=responses.get(path, dict(items=[], comments=[], slots=[], voices=[], records=[], orders=[])))
            return route.abort()

        with sync_playwright() as pw, pw.chromium.launch(headless=True, executable_path=os.getenv('STUDIO_CHROMIUM_PATH')) as browser:
            page = browser.new_page(service_workers='block')
            # The fixture has no external media. A playback rejection would
            # hide the volume slider before the geometry check on slower runs.
            page.add_init_script("HTMLMediaElement.prototype.play = async function() {}")
            page.route('**/*', serve)
            page.goto('https://studio.test/?page=passes')
            page.wait_for_function('sessionReady&&(!(student||admin)||!!window.studentJournal)')

            def check(selector, count, equal=False, compact=False):
                actions = page.locator(selector)
                expect(actions).to_have_count(count)
                for width in (320, 360, 390, 1440):
                    page.set_viewport_size(dict(width=width, height=900))
                    boxes = actions.evaluate_all('''buttons => buttons.map(button => {
                        const r = button.getBoundingClientRect();
                        return {x:r.left, y:r.top, right:r.right, h:r.height, w:r.width,
                                overflow:button.scrollWidth-button.clientWidth};
                    })''')
                    for i, box in enumerate(boxes):
                        context = (selector, width, boxes)
                        self.assertLessEqual(box['overflow'], 1, context)
                        self.assertLessEqual(box['right'], width + 1, context)
                        self.assertAlmostEqual(box['h'], 44, delta=1, msg=context)
                        self.assertAlmostEqual(box['y'], boxes[0]['y'], delta=1, msg=context)
                        if equal:
                            self.assertAlmostEqual(box['w'], boxes[0]['w'], delta=1, msg=context)
                        if i:
                            gap = box['x'] - boxes[i-1]['right']
                            # Borderless journal tools carry their spacing inside each 44px target.
                            if compact: self.assertTrue(-.5 <= gap <= 5, context)
                            else: self.assertAlmostEqual(gap, 8, delta=1, msg=context)

            page.evaluate("view('myLessons',false,{learningTab:'speaking'})")
            expect(page.locator('#speakingSurveyNew')).to_be_visible()
            expect(page.locator('#speakingLibrary .sk-nav button')).to_have_count(3)
            expect(page.locator('#speakingLibrary .sk-short-label').first).to_be_hidden()
            check('#speakingSetup>.speaking-actions button', 3)
            check('#speakingLibrary .sk-nav button', 3)
            page.evaluate("view('myLessons',false,{learningTab:'vocab'});selectNotebookPane('vocab')")
            check('.notebook-creation-actions>details', 2)
            check('#vocabRecallControls>button', 3)
            check('.vocab-pronunciation>.source-study-actions>button, .vocab-management>summary', 2)
            check('.vocab-meaning-row>.notebook-entry-actions>button', 1)
            page.evaluate("view('studentJournalPage',false,{journalPane:'entry:demo'})")
            check('.journal-media-tools .journal-media-action', 6, compact=True)
            check('.diary-writing-heading .journal-switch>button', 3)
            page.evaluate(OPEN_SHARED_JOURNAL)
            expect(page.locator('.feed-sound-toggle')).to_be_visible()
            # An entry opened by itself needs no date. The way back is in the menu.
            expect(page.locator('#sevenBeatitudesFilters').get_by_role('button',name='친구',exact=True)).to_have_count(0)
            expect(page.locator('#sevenBeatitudesFilters>:visible')).to_have_count(0)
            # Reproduce the wider fallback glyphs on Linux and keep the volume
            # control beside the toggle with a desktop-style scrollbar gutter.
            page.add_style_tag(content='html{scrollbar-gutter:stable} .feed-sound-toggle{letter-spacing:1px!important}')
            sound = page.locator('#sevenBeatitudes .journal-feed-tools .journal-sound')
            # First visits now start muted; explicitly enable the sound before
            # measuring the enabled desktop slider and the mobile exception.
            expect(sound.locator('button')).to_have_attribute('aria-pressed','false')
            expect(sound.locator('input[type=range]')).to_be_hidden()
            sound.locator('button').click()
            expect(sound.locator('button')).to_have_attribute('aria-pressed','true')
            # A phone has its own volume keys, so only a computer shows the slider.
            for width in (320, 541, 701):
                page.set_viewport_size(dict(width=width, height=900))
                expect(sound.locator('input[type=range]')).to_be_hidden()
                self.assertGreaterEqual(min(sound.locator('button').bounding_box()[side] for side in ('width','height')), 43.5)
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'), width)
            for width in (1100, 1440):
                page.set_viewport_size(dict(width=width, height=900))
                self.assertTrue(sound.evaluate('''el=>{
                    const a=el.querySelector('button').getBoundingClientRect();
                    const b=el.querySelector('input').getBoundingClientRect();
                    return a.height===44 && b.width>0 && Math.abs(b.left-a.right-8)<1 && b.right<=el.getBoundingClientRect().right+1
                        && Math.abs(a.top+a.height/2-b.top-b.height/2)<1 && el.scrollWidth<=el.clientWidth+1;
                }'''), width)
