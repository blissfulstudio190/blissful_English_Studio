"""Cross-engine visual geometry and anchor checks using real shared player code."""
import os
import re
import time
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


class ResponsiveStudyLayout(unittest.TestCase):

    def test_teacher_pages_follow_pass_width_and_preserve_note(self):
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
                        self.assertEqual(bounds[-1][1], 790)
                        return bounds

                    session.update(student=person, teacher=False)
                    page.goto('https://studio.test/?page=passes')
                    expect(page.locator('#passes')).to_be_visible()
                    reference = measure('#passes')
                    for private in ('teacherNotesPage', 'teacherLibraryPage'):
                        page.evaluate('id=>view(id)', private)
                        expect(page.locator('#'+private)).to_be_hidden()

                    session.update(student=None, teacher=True)
                    page.goto('https://studio.test/?page=teacher-lesson-notes')
                    expect(page.locator('.teacher-note-picker-lesson')).to_be_visible()
                    self.assertEqual(measure('#teacherNotesPage'), reference)
                    page.get_by_role('button', name='일지 작성', exact=True).click()
                    editor = page.locator('#inlineNoteForm .rich-editor')
                    editor.fill('Keep the draft')
                    self.assertNotIn(person['id'], page.url)
                    self.assertNotIn(record['id'], page.url)
                    page.get_by_role('button', name='Choose from Material Library').click()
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
                    self.assertEqual(measure('#teacherLibraryPage'), reference)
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
                    page.locator('#lessonNoteBody .lesson-homework summary').click()
                    answer = page.locator('.lesson-homework-form textarea')
                    answer.fill('I enjoyed the ending.')
                    page.once('dialog', lambda dialog: dialog.dismiss())
                    page.locator('#noteClose').click()
                    page.wait_for_function('activeStudentNote && !activeStudentNote.leaving')
                    expect(answer).to_have_value('I enjoyed the ending.')
                    self.assertEqual(writes[-1]['note_id'], note['id'])
                    reject = False
                    page.go_back()
                    expect(link).to_be_visible()
                    self.assertEqual(writes[-1]['text'], 'I enjoyed the ending.')
                    expect(page.locator('#lessonNoteBody')).to_be_empty()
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
                    page.wait_for_function('sessionReady')
                    page.evaluate("""async()=>{
                        const canvas=document.createElement('canvas');canvas.width=600;canvas.height=800;
                        const ctx=canvas.getContext('2d');ctx.font='24px sans-serif';
                        const item={id:'pdf',title:'Test',text:'',attachment:{name:'Sample.pdf',data:'YWJj'}};
                        learningApi=async path=>{
                          if(path.startsWith('materials?id='))return {item};
                          if(path.startsWith('materials?'))return {items:[item],page:1,pages:1};
                          const n=Number(new URL('https://studio.test/'+path).searchParams.get('page'));
                          ctx.fillStyle='white';ctx.fillRect(0,0,600,800);ctx.fillStyle='black';
                          ctx.fillText('Hello '+n,60,130);
                          return {page:n,count:9,width:600,height:800,image:canvas.toDataURL('image/jpeg').split(',')[1],
                            revision:'demo',source:'embedded',marks:[],notes:[],words:[{text:'Hello '+n,x:.1,y:.13,w:.2,h:.04}]};
                        };
                        window.spoken=[];
                        createSelectableSpeech=opts=>({
                          state:'idle',
                          start(text){spoken.push(text);this.state='playing';opts.onState(this.state);opts.onWord(0)},
                          stop(){this.state='idle';opts.onWord(null);opts.onState(this.state)}
                        });
                        await openMaterials('','pdf');
                    }""")
                    pdf = page.locator('.pdf-study')
                    scroller = pdf.locator('.pdf-study-continuous-scroll')
                    expect(scroller).to_be_visible()
                    expect(pdf.locator('.study-pdf-edit-tools')).to_be_hidden()
                    transcript = pdf.locator('.pdf-study-text')
                    body = transcript.locator('.material-reading-text')
                    expect(body).to_be_hidden()
                    expect(pdf.locator('.pdf-study-reading .reader-control-dock')).to_have_count(1)
                    for width, height in ((320,740), (390,844), (844,390), (768,1000), (1366,900)):
                        with self.subTest(engine=engine, width=width):
                            page.set_viewport_size(dict(width=width, height=height))
                            pdf.evaluate("el=>window.scrollBy(0,el.getBoundingClientRect().top-72)")
                            controls = pdf.locator('.pdf-study-toolbar button:visible,.pdf-study-reading button:visible,.reader-dock-settings>summary')
                            self.assertEqual(controls.evaluate_all("""nodes=>nodes.filter(el=>{
                              const r=el.getBoundingClientRect();
                              return r.width<39||r.height<39||r.left<0||r.right>innerWidth+1||
                                (el.scrollWidth>el.clientWidth+3 && !el.dataset.studyIcon)
                            }).map(el=>el.title||el.innerText)"""), [])
                            self.assertTrue(pdf.evaluate("el=>el.scrollWidth<=el.clientWidth+2"))
                            self.assertTrue(scroller.evaluate('el=>el.scrollWidth<=el.clientWidth+2'))
                    page.set_viewport_size(dict(width=390, height=844))
                    scroller.evaluate('el=>el.scrollTop=el.querySelector("figure").offsetHeight+25')
                    expect(pdf.locator('.pdf-study-toolbar')).to_contain_text('2 / 9')
                    expect(body).to_have_text('Hello 2')
                    expect(body).to_be_hidden()
                    self.assertEqual(page.evaluate('spoken'), [])
                    pdf.get_by_role('button', name='읽어주기', exact=True).click()
                    highlighted = scroller.locator('[data-page="2"] .speech-original-active')
                    expect(highlighted).to_be_visible()
                    transcript.locator('summary').click()
                    expect(body).to_be_visible()
                    transcript.locator('summary').click()
                    expect(body).to_be_hidden()
                    expect(highlighted).to_be_visible()
                    self.assertEqual(page.evaluate('spoken'), ['Hello 2'])
                    pdf.get_by_role('button', name='정지', exact=True).click()
                    expect(highlighted).to_have_count(0)
                    page.evaluate("""()=>{
                        window.mode='error';window.saves=0;
                        api=async path=>{
                            if(path!=='studio/action')return {items:[]};
                            saves++;if(mode==='error')throw Error('저장 실패');
                            return {already_saved:mode==='duplicate'};
                        };
                        openVocabularySaveDialog('A morning walk');
                    }""")
                    dialog = page.locator('.notebook-save-dialog')
                    notice = dialog.locator('[role=status]')
                    save = dialog.locator('button[type=submit]')
                    dialog.locator('textarea').fill('아침 산책')
                    save.click()
                    expect(notice).to_have_css('color', 'rgb(157, 63, 54)')
                    expect(dialog.locator('textarea')).to_have_value('아침 산책')
                    page.evaluate("mode='ok'")
                    save.click()
                    expect(notice).to_have_text('저장했습니다.')
                    expect(notice).to_have_css('color', 'rgb(30, 78, 146)')
                    expect(dialog.locator('.studio-visible-error')).to_be_hidden()
                    dialog.locator('form').evaluate('f=>f.requestSubmit()')
                    self.assertEqual(page.evaluate('saves'), 2)
                    for width, height in ((320,740),(844,390),(1366,900)):
                        page.set_viewport_size(dict(width=width, height=height))
                        self.assertTrue(dialog.evaluate("d=>d.scrollWidth<=d.clientWidth+2 && d.getBoundingClientRect().right<=innerWidth"))
                    dialog.get_by_role('button', name='계속 읽기').click()
                    page.evaluate("()=>{mode='duplicate';openScrapSaveDialog('A morning walk')}")
                    save.click()
                    expect(notice).to_have_text('이미 저장되어 있습니다.')
                    expect(notice).to_have_css('color', 'rgb(64, 75, 87)')
                    dialog.get_by_role('button', name='계속 읽기').click()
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
                    page.wait_for_function('sessionReady')
                    page.evaluate("view('studentJournalPage',false,{journalPane:'entry:example'})")
                    lesson = page.locator('.journal-lesson')
                    launch = page.locator('.journal-practice-toggle')
                    launch.click()
                    toolbar = lesson.locator(':scope > .journal-switch')
                    for width, height in ((1440, 900), (320, 740), (390, 844), (844, 390), (640, 450)):
                        page.set_viewport_size(dict(width=width, height=height))
                        toolbar.get_by_label('읽기 글자 크기').select_option('96' if width==320 else '22')
                        for mode in ('Reader','Shadowing'):
                            with self.subTest(engine=engine, width=width, mode=mode):
                                toolbar.locator(f'button[data-practice="{mode}"]').click()
                                focus = toolbar.locator('.journal-practice-focus')
                                if height < 500:
                                    focus.click()
                                else:
                                    lesson.evaluate("e=>window.scrollBy(0,e.getBoundingClientRect().top-90)")
                                dock = lesson.locator('.reader-control-dock:visible')
                                trigger = dock.locator('.reader-dock-settings>summary')
                                menu = dock.locator('.reader-settings-panel')
                                expect(menu).to_be_hidden()
                                before = trigger.evaluate(geometry)
                                self.assertEqual(before['problems'], [])
                                trigger.click()
                                expect(menu).to_be_visible()
                                expect(menu.get_by_label('영어 음성')).to_be_visible()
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
                                if width == 390:
                                    toolbar.locator('[aria-pressed=true][data-practice]').click()
                                else:
                                    trigger.click()
                                expect(menu).to_be_hidden()
                                if height < 500:
                                    expect(focus).to_have_attribute('aria-pressed','true')
                                    focus.click()
                    lesson.locator(':scope > summary').click()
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
                  <span class="reader-library-meta">최근 읽기 2026-12-19 · 구간 6</span></span>
                <span class="reader-library-open-label">이어서 읽기</span></button>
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
                                          '#materialCopy':20,'#communityCopy':18,'.reader-library-name':18,
                                          '.reader-library-meta':16,'.reader-library-open-label':16}.items():
                        self.assertGreaterEqual(page.locator(selector).evaluate('e=>parseFloat(getComputedStyle(e).fontSize)'),size,(width,selector))
                    self.assertEqual(page.locator('#authored').evaluate('e=>getComputedStyle(e).fontSize'),'12px')
                    self.assertGreaterEqual(page.locator('#formAction').bounding_box()['height'],44)
                    self.assertEqual(page.locator('#readerLibraryList').evaluate('e=>getComputedStyle(e).overflowY'),'visible')
                    for selector in ('#readerLibrary','.reader-library-row','.reader-library-document'):
                        self.assertTrue(page.locator(selector).evaluate('e=>e.scrollWidth<=e.clientWidth+1'),(width,selector))
                    page.close()
            finally:browser.close()

    def test_teacher_lesson_note_picker_date_and_student_views(self):
        shell=(ROOT/'static/index.html').read_text()
        styles=''.join((ROOT/path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',shell))
        source=(ROOT/'frontend/js/teacher-workspace.js').read_text()
        picker=source[source.index('function teacherLessonPickerRows('):
                      source.index('function syncTeacherWorkspaceNav(')]
        harness="""
        const local=false,admin=true,student=null;
        function qaIdentity(){return 'teacher'}
        function today(){return '2026-12-19'}
        function make(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e}
        function button(text,cls,fn){const b=make('button',cls,text);b.type='button';b.onclick=fn;return b}
        function matchesSearch(q,...values){return values.join(' ').toLowerCase().includes(q.toLowerCase())}
        function teacherStudentName(s){return s.name}
        const data={students:[{id:'a',name:'Student A'},{id:'b',name:'Student B'}],items:[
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
                page.add_script_tag(content=harness+picker)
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
        function make(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e}
        function button(text,cls,fn){const b=make('button',cls,text);b.type='button';b.onclick=fn;return b}
        function lessonPager(el){el.replaceChildren()}
        function renderRich(el,text){el.classList.add('rich-render');el.textContent=text||''}
        function attachButton(a){return button('Download '+a.name,'secondary',()=>{})}
        function materialReaderButton(a){return button('리더에서 열기','secondary',()=>{})}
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
                expect(detail.get_by_role('button',name='리더에서 열기')).to_be_visible()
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
        controller = (ROOT / 'frontend/js/lesson-management.js').read_text()
        layout = controller[controller.index('function setNoteWritingFocus('):controller.index('let noteContextSerial=')]
        list_controls = controller[controller.index('function setLearningListCollapsed('):controller.index('function collapseLearningListOnMobile(')]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            try:
                page = browser.new_page(viewport={'width': 1440, 'height': 900})
                page.set_content(styles + '<body class="teacher-compact-workspace"><header>Header</header>'
                                 '<aside id="teacherWorkspaceSideNav">Workspace</aside><main class="wrap" id="studioMain">'
                                 + markup.replace('class="hidden"', '') + '</main><footer>Footer</footer></body>')
                page.add_script_tag(content="""
                    const $=s=>document.querySelector(s);
                    function make(tag,cls='',text=''){const el=document.createElement(tag);el.className=cls;el.textContent=text;return el}
                    function button(label,cls,action){const b=make('button',cls,label);b.type='button';b.onclick=action;return b}
                    function studyIcon(){}
                    function wrapStudyEditingToolbar(){}
                    const page=$('#adminAllNotesPage'),toggle=button('Hide notes','secondary',()=>setLearningListCollapsed(page,!page.classList.contains('learning-list-collapsed')));
                    toggle.dataset.learningListToggle='1';toggle.dataset.expandLabel='Show notes';toggle.dataset.collapseLabel='Hide notes';page.querySelector('.teacher-page-heading').append(toggle);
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
                page.get_by_role('button',name='Show workspace').click()
                expect(page.locator('#teacherWorkspaceSideNav')).to_be_visible()
                page.get_by_role('button',name='Show notes').click()
                expect(page.locator('.teacher-list-pane')).to_be_visible()
                page.get_by_role('button',name='Focus mode',exact=True).click()
                expect(page.locator('header')).to_be_hidden()
                expect(page.locator('#teacherWorkspaceSideNav')).to_be_hidden()
                expect(page.locator('.teacher-list-pane')).to_be_hidden()
                ed=f.locator('.rich-editor')
                ed.fill('Large lesson text')
                ed.press('Control+a')
                f.get_by_label('글씨 크기',exact=True).select_option('144')
                self.assertIn('144px',page.evaluate("richValue(document.querySelector('#inlineNoteForm'))"))
                # Zoom changes the view, not the saved HTML.
                before=page.evaluate("richValue(document.querySelector('#inlineNoteForm'))")
                f.get_by_label('Editor zoom',exact=True).select_option('150')
                self.assertEqual(page.evaluate("richValue(document.querySelector('#inlineNoteForm'))"),before)
                self.assertEqual(ed.evaluate('el=>getComputedStyle(el).zoom'),'1.5')
                ed.press('End')
                f.get_by_label('글씨 크기',exact=True).select_option('72')
                ed.press('Space')
                ed.press('A')
                self.assertIn('72px',page.evaluate("richValue(document.querySelector('#inlineNoteForm'))"))
                f.get_by_label('Editor zoom',exact=True).select_option('100')
                page.get_by_role('button',name='Exit focus mode').click()
                expect(page.locator('header')).to_be_visible()
                expect(page.locator('#teacherWorkspaceSideNav')).to_be_visible()
                expect(page.locator('.teacher-list-pane')).to_be_visible()
                page.evaluate('resetNoteWritingLayout(true,false)')
                for width in (1440,390,320):
                    page.set_viewport_size({'width':width,'height':800})
                    page.evaluate('window.scrollTo(0,0)')
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width+1)
                    self.assertAlmostEqual(page.locator('#adminAllNotesPage').bounding_box()['width'],min(790,page.evaluate('document.documentElement.clientWidth')-24),delta=2)
                    self.assertGreater(ed.bounding_box()['width'],min(790,width)*.75)
                    self.assertGreater(ed.bounding_box()['height'],300)
                    self.assertEqual(f.locator('.note-writing-toolbar').evaluate('el=>getComputedStyle(el).position'),'sticky')
                    self.assertEqual(f.locator('.lesson-note-actions').evaluate('el=>getComputedStyle(el).position'),'sticky' if width>660 else 'static')
            finally:
                browser.close()

    def test_teacher_direct_messages_mobile_directory_and_conversation(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        dialog = re.search(r'<dialog id="directDialog".*?</dialog>', shell, re.S).group()
        controller = (ROOT / 'frontend/js/supplementary-03.js').read_text()
        fixtures = """
        <button id="directTeacherOpen">Open messages</button>
        <button id="studentLogout"></button><button id="teacherLogout"></button>
        <div id="profileDirectPanel" hidden><div id="profileDirectMessages"></div>
        <form id="profileDirectForm"><textarea name="text"></textarea><button>Send</button></form>
        <p id="profileDirectStatus"></p><button id="profileDirectRefresh"></button></div>
        """
        stub = """
        const $=selector=>document.querySelector(selector);
        const make=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e};
        const button=(text,cls,click)=>{const b=make('button',cls,text);b.type='button';b.onclick=click;return b};
        const qaIdentity=()=>window.testRole||'teacher',local=false,orderDate=()=>'',syncSiteNotices=()=>{};
        const currentStudioView='teacherMessagesPage',openProfile=()=>{},selectProfilePane=()=>{};
        const people=[{id:'a',name:'Sample A',username:'sample-a',unread:2},{id:'b',name:'Sample B',username:'sample-b',unread:0}];
        const rows={a:[{id:'incoming',sender:'student',text:'Hello teacher',created:1766100000,teacher_read:false},
                       {id:'outgoing',sender:'teacher',text:'Hello student',created:1766100010,student_read:false}],b:[]};
        window.requests=[];
        const api=async (path,data)=>{
          if(data){window.requests.push(data);
            if(data.action==='read'){rows[data.owner].forEach(m=>{if(data.ids.includes(m.id))m.teacher_read=true});return {ok:true}}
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
            finally:
                browser.close()

    def test_studio_introduction_has_a_wider_responsive_shell(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        introduction = (ROOT / 'frontend/pages/studio-introduction.html').read_text()
        controller = (ROOT / 'frontend/js/compact-navigation.js').read_text()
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

    def test_profile_menu_is_three_by_two_on_desktop_and_two_by_three_on_mobile(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        profile = (ROOT / 'frontend/pages/student-profile.html').read_text()
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page = browser.new_page(viewport={'width':1280,'height':900})
                page.set_content(styles + '<body class="studio-member-nav" data-studio-session-role="student">'
                                 + '<main class="wrap" id="studioMain">' + profile + '</main></body>')
                page.evaluate("""() => {
                    document.getElementById('profile').classList.remove('hidden');
                    document.getElementById('notificationJump').hidden=false;
                }""")
                menu=page.locator('#profileMainMenu')
                buttons=menu.locator(':scope > button:visible')
                for width,columns in ((1920,3),(1280,3),(820,3),(650,3),(649,2),(390,2)):
                    with self.subTest(width=width):
                        page.set_viewport_size({'width':width,'height':900})
                        expect(buttons).to_have_count(6)
                        self.assertEqual(menu.evaluate('e=>getComputedStyle(e).display'),'grid')
                        self.assertEqual(menu.evaluate('e=>getComputedStyle(e).gridTemplateColumns.split(" ").length'),columns)
                        ys=buttons.evaluate_all('es=>es.map(e=>Math.round(e.getBoundingClientRect().top))')
                        self.assertEqual([ys.count(y) for y in sorted(set(ys))],[columns]*(6//columns))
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
                    self.assertNotIn('Studio Georgia Latin', outside)
                    selected = page.locator('#teacherWorkspaceSideNav [aria-current=page]')
                    self.assertEqual(selected.evaluate('e=>getComputedStyle(e).backgroundColor'), 'rgb(233, 224, 242)')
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
                            const make=(tag,cls='',text='')=>{const el=document.createElement(tag);el.className=cls;el.textContent=text;return el};
                            const button=(label,cls,callback)=>{const el=make('button',cls,label);el.type='button';el.onclick=callback;return el};

                            const workspace=async()=>({students:[{id:'student',name:'Sample student'},{id:'other',name:'Another student'}]});
                            const matchesSearch=(q,s)=>s.toLowerCase().includes(q.toLowerCase()),teacherStudentName=s=>s.name,lessonPager=()=>{};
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

    def test_centered_sections_dashboard_cards_and_notification_menu(self):
        shell = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', shell))
        header = re.search(r'<header>.*?</header>', shell, re.S).group(0)
        pages = ''.join((ROOT / 'frontend/pages' / name).read_text() for name in
                        ('home.html','student-learning.html','student-booking.html',
                         'student-profile.html','checkout.html','teacher-reader.html'))
        controller = (ROOT / 'frontend/js/compact-navigation.js').read_text()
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
                # Public navigation is centered in one compact ivory row beneath the intact artwork.
                nav = page.locator('#studioHeaderNav')
                banner = page.locator('#homeNav')
                nb,bb=nav.bounding_box(),banner.bounding_box()
                self.assertAlmostEqual(nb['y'],bb['y']+bb['height'],delta=2)
                self.assertLessEqual(nb['height'],48)
                self.assertEqual(nav.evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(250, 245, 238)')
                self.assertEqual(nav.evaluate('e=>getComputedStyle(e).justifyContent'),'center')
                for selector in ('#aboutNav','#headerCommunity>summary','#headerStudentSignIn'):
                    self.assertEqual(page.locator(selector).evaluate('e=>getComputedStyle(e).backgroundColor'),'rgba(255, 255, 255, 0.94)')
                self.assertEqual(page.locator('#headerCommunity').evaluate('e=>getComputedStyle(e).backgroundColor'),'rgba(0, 0, 0, 0)')
                self.assertEqual(page.locator('#headerCommunity .header-community-menu').evaluate('e=>getComputedStyle(e).backgroundColor'),'rgba(255, 255, 255, 0.94)')
                self.assertNotEqual(page.locator('#homeNav .studio-banner-art').evaluate('e=>getComputedStyle(e).display'),'none')
                self.assertEqual(page.locator('#homeNav .studio-compact-wordmark').evaluate('e=>getComputedStyle(e).display'),'none')
                self.assertAlmostEqual(page.locator('#account').bounding_box()['width'],1280,delta=2)
                home_width=page.locator('#account .home-calendar').bounding_box()['width']
                welcome_width=page.locator('#account #guestAccessCard').bounding_box()['width']
                self.assertAlmostEqual(home_width/(home_width+welcome_width),.72,delta=.02)
                page.set_viewport_size({'width':1344,'height':900})
                account_box=page.locator('#account').bounding_box()
                self.assertAlmostEqual(account_box['width'],1344*.88,delta=2)
                self.assertAlmostEqual(account_box['x'],(1344-account_box['width'])/2,delta=2)
                page.set_viewport_size({'width':1920,'height':1000})
                page.evaluate("""() => {
                    document.body.dataset.studioSessionRole='student';
                    document.body.className='studio-member-nav';
                    for (const id of ['myLessonTabs','learningInboxOpen','studentReaderOpen','speakingSimulationTab']) {
                        const el=document.getElementById(id);el.hidden=false;el.classList.remove('hidden');
                    }
                    const journal=document.createElement('button');journal.id='todayBlessingOpen';journal.innerText='My Journal';
                    document.getElementById('journeyTab').after(journal);
                }""")
                page.add_script_tag(content=controller)
                page.add_script_tag(content="""
                    const $=s=>document.querySelector(s);
                    let student={id:'fictional',guest_trial:false},admin=false,local=false,
                        config={review:false,notificationsEnabled:false,pushEnabled:false};
                    function rememberNavigationChoice(){}
                    function placeReservationCard(){}
                """ + prefs + select_pane)
                page.add_script_tag(path=ROOT / "frontend/js/shared-notifications.js")
                page.evaluate("renderNotificationSettings()")
                def show(id):
                    page.evaluate("""id => {for (const s of document.querySelectorAll('main.wrap > section'))
                        s.classList.toggle('hidden',s.id!==id);}""", id)
                    page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                for id, limit in (('myLessons',790),('profile',790),('checkout',790)):
                    show(id)
                    box=page.locator('#'+id).bounding_box()
                    self.assertAlmostEqual(box['width'],limit,delta=2,msg=str((id,box)))
                    available=page.evaluate('document.documentElement.clientWidth')
                    self.assertAlmostEqual(box['x'],available-box['x']-box['width'],delta=2,msg=str((id,box,available)))
                    self.assertAlmostEqual(banner.bounding_box()['x'],box['x'],delta=2)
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
                self.assertAlmostEqual(banner.bounding_box()['x'],booking_box['x'],delta=2)
                page.set_viewport_size({'width':1920,'height':1000})
                box=page.locator('#student').bounding_box()
                self.assertGreater(box['width'],790)
                self.assertAlmostEqual(banner.bounding_box()['x'],box['x'],delta=2)
                self.assertEqual(page.locator('#homeNav .studio-banner-art').evaluate('e=>getComputedStyle(e).display'),'none')
                self.assertNotEqual(page.locator('#homeNav .studio-compact-wordmark').evaluate('e=>getComputedStyle(e).display'),'none')
                booking=page.locator('#student .booking-tab-menu')
                expect(booking.locator('button[data-booking-pane]')).to_have_count(2)
                expect(booking.locator('.studio-adaptive-trigger')).to_have_count(0)
                for pane in ('new','upcoming'):
                    page.evaluate("pane=>{const el=document.getElementById('student');el.dataset.bookingPane=pane;for(const b of el.querySelectorAll('.booking-tab-menu button'))b.setAttribute('aria-pressed',String(b.dataset.bookingPane===pane))}",pane)
                    self.assertEqual(booking.locator('button[data-booking-pane]:visible').count(),2)
                    expect(booking.locator(f'button[data-booking-pane={pane}]')).to_have_attribute('aria-pressed','true')
                page.evaluate("document.getElementById('student').dataset.bookingPane='new'")
                self.assertEqual(page.locator('#student .date-time-grid').evaluate('e=>getComputedStyle(e).gridTemplateColumns.split(" ").length'),2)
                show('myLessons')
                tiles=page.locator('#myLessonTabs > button:not(.studio-adaptive-trigger):visible')
                self.assertEqual(tiles.count(),6)
                tile_geometry=tiles.evaluate_all("""es=>es.map(e=>({id:e.id,direction:getComputedStyle(e).flexDirection,
                    height:e.getBoundingClientRect().height,border:parseFloat(getComputedStyle(e).borderTopWidth)}))""")
                self.assertTrue(all(t['direction']=='row' and t['height']>=48 and t['border']>0 for t in tile_geometry),tile_geometry)
                self.assertEqual(page.locator('#myLessonTabs').evaluate('e=>getComputedStyle(e).gridTemplateColumns.split(" ").length'),3)
                self.assertEqual(page.locator('#myLessons #progressPasses').count(),0)
                show('profile')
                page.evaluate("selectProfilePane('history',false)")
                self.assertEqual(page.locator('#profile .profile-menu').evaluate('e=>getComputedStyle(e).display'),'grid')
                self.assertEqual(page.locator('#profile .profile-menu').evaluate('e=>getComputedStyle(e).gridTemplateColumns.split(" ").length'),3)
                menu_buttons=page.locator('#profile .profile-menu > button:visible')
                expect(menu_buttons).to_have_count(6)
                menu_rows=menu_buttons.evaluate_all("es=>es.map(e=>Math.round(e.getBoundingClientRect().top))")
                self.assertEqual(len(set(menu_rows)),2)
                self.assertEqual([menu_rows.count(y) for y in sorted(set(menu_rows))],[3,3])
                # Real profile pass rendering: matching color palette and equal ticket geometry.
                learning = (ROOT / 'frontend/js/learning-tools.js').read_text()
                painter = learning[learning.index('const progressExpiryLabel='):learning.index('function paginateLessonNotes(')]
                page.add_script_tag(content="""
                    const passOrders=[{duration:100,status:'paid',amount:1,quantity:4,remaining:1.5,created:3,expires_at:1},
                      {duration:50,status:'paid',amount:1,quantity:4,remaining:4,created:2,expires_at:1},
                      {duration:25,status:'paid',amount:1,quantity:4,remaining:2,created:1,expires_at:1},
                      {duration:25,status:'paid',amount:1,quantity:4,remaining:0,created:0,expires_at:1}];
                    function make(tag,cls='',txt=''){const el=document.createElement(tag);el.className=cls;el.textContent=txt;return el}
                    function balance(n){return passOrders.find(r=>r.duration===n).remaining}
                    function activePass(){return true}
                    function expiryMillis(){return Date.now()+86400000}
                """ + painter)
                page.evaluate("renderProgressPasses()")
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
                page.locator('#notificationJump').click()
                expect(page.locator('#notificationJump')).to_have_attribute('aria-pressed','true')
                expect(page.locator('#notificationCard')).to_be_visible()
                notice_box=page.locator('#notificationCard').bounding_box()
                profile_box=page.locator('#profile').bounding_box()
                self.assertAlmostEqual(notice_box['width'],profile_box['width'],delta=2)
                page.set_viewport_size({'width':390,'height':844})
                page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                expect(page.locator('#notificationJump')).to_be_visible()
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
                self.assertEqual(page.locator('#profile .profile-menu').evaluate('e=>getComputedStyle(e).gridTemplateColumns.split(" ").length'),2)
                page.evaluate("selectProfilePane('messages'); document.getElementById('profileDirectPanel').hidden=false; document.getElementById('profileDirectForm').hidden=false")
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
                    self.assertAlmostEqual(panel['width'],min(700,profile_box['width']),delta=2)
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
                    self.assertGreaterEqual(page.locator('#profileDirectMessages').bounding_box()['height'],319)
                page.evaluate("student.guest_trial=true; renderNotificationSettings()")
                expect(page.locator('#notificationJump')).to_be_hidden()
                expect(page.locator('#notificationCard')).to_be_hidden()
                page.set_viewport_size({'width':1920,'height':1000})
                show('teacherReaderPage')
                self.assertGreater(page.locator('#teacherReaderPage').bounding_box()['width'],1440)
            finally:
                browser.close()

    def test_lesson_workspace_subtabs_preserve_routes_and_eligibility(self):
        markup=(ROOT/'frontend/pages/student-learning.html').read_text()
        workspace=(ROOT/'frontend/js/workspace-and-students.js').read_text()
        core=workspace[workspace.index('function canViewMyNotes()'):workspace.index("$('#reviewPerksOpen').onclick")]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page=browser.new_page()
                page.set_content('<main>'+markup+'</main><style>.hidden{display:none!important}</style>')
                page.add_script_tag(content="""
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
                page.evaluate("$('#myLessons').classList.remove('hidden');selectMyLessonTab('journey')")
                expect(page.locator('#lessonWorkspace')).to_be_hidden()
                page.locator('#lessonNotesOpen').click()
                expect(page.locator('#lessonNotesOpen')).to_have_attribute('aria-selected','true')
                expect(page.locator('#lessonNotesSubTab')).to_have_attribute('aria-selected','true')
                expect(page.locator('#lessonNotesTabPanel')).to_be_visible()
                page.locator('#learningInboxOpen').click()
                expect(page.locator('#lessonNotesOpen')).to_have_attribute('aria-selected','true')
                expect(page.locator('#learningInboxOpen')).to_have_attribute('aria-selected','true')
                expect(page.locator('#studentMaterialsPage')).to_be_visible()
                expect(page.locator('#lessonNotesTabPanel')).to_be_hidden()
                self.assertEqual(page.evaluate('materialOpens'),1)
                page.locator('#lessonNotesSubTab').click()
                expect(page.locator('#lessonNotesTabPanel')).to_be_visible()
                expect(page.locator('#studentMaterialsPage')).to_be_hidden()
                page.locator('#journeyTab').click()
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
        learning = (ROOT / 'frontend/js/learning-tools.js').read_text()
        recorder = learning[learning.index('function startRecordingClock('):
                            learning.index('function paintRecordButton(')]
        pronunciation_renderer = learning[learning.index('function pronunciationBand('):learning.index('function confirmPronunciationTransfer(')]
        data = '\n'.join((ROOT / 'frontend/js'/name).read_text() for name in ('speaking-question-bank.js','speaking-exam-data.js'))
        simulation = (ROOT / 'frontend/js/speaking-simulation.js').read_text()
        fixture = """
          let student={id:'fake-student'},admin=false,config={review:false},publicPage=false,
              currentStudioView='myLessons',stopped=0,sent=[],spoken=[],notices=[],allowSpeaking=true,allowPronunciation=false,failed=false;
          const exposureRequests=[];
          const recordings=new WeakMap();let recordingCount=0;
          async function api(path,data){
            if(!data)return {enabled:true};
            if(path==='studio/speaking-history'){
              exposureRequests.push(data);
              return {keys:[...new Set([...data.seed,...data.pending])]};
            }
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
          function make(tag,cls,text){const el=document.createElement(tag);if(cls)el.className=cls;if(text!==undefined)el.textContent=text;return el}
          function suspendInlineStudy(){}
          function activateMyLessonTab(tab,focus=false){
            const speaking=tab==='speaking';
            document.getElementById('speakingSimulationPanel').classList.toggle('hidden',!speaking);
            document.getElementById('journeyPanel').classList.toggle('hidden',speaking);
            for(const [id,selected] of [['speakingSimulationTab',speaking],['journeyTab',!speaking]]){
              const el=document.getElementById(id);el.setAttribute('aria-selected',String(selected));el.tabIndex=selected?0:-1;
              if(selected&&focus)el.focus();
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
                size_helper=runtime[runtime.index('function studyReadingSizeControl('):runtime.index('// Portrait width,')]
                page.add_script_tag(content=fixture+"const qaIdentity=()=> 'student:fixture';"+size_helper+recorder+pronunciation_renderer+data+simulation)
                self.assertEqual(page.locator('[data-speaking-mode]').evaluate_all('els=>els.map(el=>el.dataset.speakingMode)'), ['practice','exam'])
                page.locator('[data-speaking-exam=toss]').click()
                expect(page.locator('#speakingTossGoalRow')).to_be_visible()
                expect(page.locator('#speakingTossGoal option[value="150"]')).to_contain_text('IH')
                page.locator('#speakingTossGoal').select_option('150')
                page.locator('#speakingStart').click()
                expect(page.locator('#speakingOrientation')).to_be_visible()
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
                    expect(page.locator('#speakingAdvance')).to_be_hidden()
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
                        self.assertRegex(key, r'^toss:read:[0-9]+ does not transfer replies before review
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
                self.assertTrue(page.evaluate("spoken.every(x=>x.voice==='male'&&x.tone==='toss-instructions')"))
                self.assertEqual(page.evaluate("spoken.find(x=>x.text.includes('Could you tell me')).text.split('\\n').length"),2)
                self.assertEqual(page.evaluate("notices.slice(0,2)"),['listening','speaking'])
                expect(page.locator('#speakingSummary')).to_have_text('11 / 11문항 녹음 완료')
                self.assertEqual(page.locator('#speakingRecordings audio').count(),11)
                expect(page.get_by_role('button',name='발음 피드백',exact=True)).to_have_count(0)
                first = page.locator('#speakingRecordings details').first
                expect(page.locator('#speakingBatchStatus')).to_contain_text('0/11 완료')
                expect(first.locator('textarea')).to_have_value('I visit the cafe every Friday.')
                expect(first.get_by_text('Test interruption',exact=False)).to_be_visible()
                expect(first.get_by_role('button',name='AI 추천 답변',exact=True)).to_be_disabled()
                self.assertEqual(page.evaluate('sent.map(x=>x.audio)'),['1-1','1-2'])
                page.locator('#speakingTranscribeAll').click()
                expect(page.locator('#speakingBatchStatus')).to_have_text('11문항 음성 변환 완료')
                expect(first.locator('textarea')).to_have_value('I visit the cafe every Friday. It is relaxing.')
                self.assertEqual(page.evaluate("sent.filter(x=>x.audio==='1-1').length"),1)
                self.assertEqual(page.evaluate("sent.filter(x=>x.audio==='1-2').length"),2)
                first.get_by_role('button',name='AI 추천 답변',exact=True).click()
                expect(first.get_by_role('heading',name='AI 교정 답변',exact=True)).to_be_visible()
                expect(first.get_by_role('heading',name='AI 추천 답변 · 150점',exact=True)).to_be_visible()
                expect(first.locator('.speaking-corrected-answer')).to_contain_text('I visit a cafe')
                expect(first.locator('.speaking-suggested-answer')).to_contain_text('after work')
                size.select_option('32')
                expect(first.locator('.speaking-suggested-answer')).to_have_css('font-size','32px')
                size.select_option('22')
                self.assertEqual(first.locator('.speaking-ai-feedback li').count(),2)
                self.assertEqual(page.evaluate("sent.find(x=>x.action==='suggest').goal"),'150')
                expect(first.get_by_role('button',name='AI 추천 답변',exact=True)).to_be_disabled()
                first.locator('textarea').fill('Changed.')
                expect(first.locator('.speaking-suggested-answer')).to_have_count(0)
                first.locator('textarea').fill('I visit the cafe every Friday. It is relaxing.')
                expect(first.locator('.speaking-suggested-answer')).to_be_visible()
                expect(first.get_by_role('button',name='AI 추천 답변',exact=True)).to_be_disabled()
                page.locator('#speakingAnalyzeAll').click()
                expect(page.locator('#speakingBatchStatus')).to_have_text('11문항 AI 피드백 완료')
                self.assertEqual(page.locator('#speakingRecordings .speaking-suggested-answer').count(),11)
                for number,phrase in ((3,'whiteboard'),(4,'a café')):
                    reviewed=page.locator('#speakingRecordings details').nth(number-1)
                    expect(reviewed.locator('img.speaking-picture')).to_have_attribute('src',f'/static/toss-picture-{number:02}.webp')
                    expect(reviewed.locator('.speaking-picture-example')).to_be_hidden()
                    reviewed.get_by_role('button',name='예시 답변 보기').click()
                    expect(reviewed.locator('.speaking-picture-example')).to_contain_text(phrase)
                self.assertTrue(page.evaluate("sent.some(x=>x.action==='suggest'&&x.context.includes('four adults'))"))
                self.assertTrue(page.evaluate("sent.some(x=>x.action==='suggest'&&x.context.includes('five adults'))"))
                expect(page.locator('#speakingFocusSummary')).to_contain_text('문법 · 11문항')
                expect(page.locator('#speakingFocusSummary')).to_contain_text('구체적인 근거 · 11문항')
                expect(page.locator('#speakingFocusSummary')).to_contain_text('관사를 확인하세요.')
                self.assertEqual(page.evaluate('sent.length'),24)
                page.locator('#speakingToggleAll').click()
                self.assertEqual(page.locator('#speakingRecordings details[open]').count(),0)
                page.locator('#speakingToggleAll').click()
                self.assertEqual(page.locator('#speakingRecordings details[open]').count(),11)
                page.evaluate("student={id:'different-student'};window.studioSpeakingSimulation.sync()")
                expect(page.locator('#speakingSetup')).to_be_visible()
                self.assertEqual(page.locator('#speakingRecordings audio').count(),0)
                self.assertEqual(page.evaluate('stopped'),11)
                page.locator('[data-speaking-exam=opic]').click()
                page.locator('#speakingStart').click()
                expect(page.locator('#speakingSurveyCount')).to_have_text('1 / 7')
                for _ in range(7):
                    page.locator('#speakingSurveyOptions input').first.check()
                    page.locator('#speakingSurveyNext').click()
                expect(page.locator('#speakingAssessment')).to_be_visible()
                page.locator('#speakingAssessmentOptions input').nth(2).check()
                expect(page.locator('#speakingOpicGoal option[value="IH"]')).to_contain_text('예상 밖')
                page.locator('#speakingOpicGoal').select_option('IH')
                page.locator('#speakingAssessmentNext').click()
                expect(page.locator('#speakingOrientation')).to_be_visible()
                page.locator('#speakingBeginExam').click()
                expect(page.locator('#speakingQuestionNumber')).to_have_text('1 / 15')
                expect(page.locator('#speakingTimeLimits')).to_be_hidden()
                expect(page.locator('#speakingPrompt')).to_be_hidden()
                expect(page.locator('#speakingPrompt')).to_have_text('To begin, please introduce yourself.')
                self.assertEqual(page.evaluate("spoken.find(x=>x.text.includes('introduce yourself')).voice"),'jenny')
                self.assertEqual(page.evaluate("spoken.find(x=>x.text.includes('introduce yourself')).tone"),'opic-interview')
                expect(page.locator('#speakingListen')).to_contain_text('1/2')
                page.locator('#speakingListen').click()
                expect(page.locator('#speakingListen')).to_be_disabled()
                self.assertEqual(page.evaluate("spoken.filter(x=>x.text.includes('introduce yourself')).length"),1)
                page.locator('#speakingAdvance').click()
                expect(page.locator('#speakingPhase')).to_contain_text('답변 중')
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
                    expect(page.locator('#speakingSkip')).to_have_text('다음')
                    expect(page.locator('#speakingSimulationPanel')).to_have_class(re.compile('speaking-exam-active'))
                    expect(page.locator('#myLessonTabs')).to_be_hidden()
                    expect(page.locator('.speaking-interview')).to_be_visible()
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
                self.assertEqual(page.evaluate('stopped'),13)
                # Practice answers can be analyzed and retried immediately, without exposing
                # these controls during the real simulation or repeating existing AI feedback.
                page.evaluate("student={id:'fake-student'};currentStudioView='myLessons';window.studioSpeakingSimulation.sync()")
                page.locator('[data-speaking-mode=practice]').click()
                page.locator('[data-speaking-exam=toss]').click()
                page.locator('#speakingTossGoal').select_option('160')
                page.locator('#speakingStart').click()
                page.locator('#speakingBeginExam').click()
                practice_prompt=page.locator('#speakingPrompt').text_content()
                self.assertNotEqual(practice_prompt,first_mock_prompt)
                page.locator('#speakingAdvance').click()
                page.locator('#speakingAdvance').click()
                expect(page.locator('#speakingPhase')).to_have_text('답변 중')
                expect(page.locator('#speakingAdvance')).to_have_text('녹음 완료')
                expect(page.locator('#speakingSkip')).to_be_hidden()
                expect(page.locator('#speakingPracticeReview')).to_be_hidden()
                page.locator('#speakingAdvance').click()
                page.clock.run_for(100)
                expect(page.locator('#speakingPracticeReview')).to_be_visible()
                expect(page.locator('#speakingQuestionNumber')).to_have_text('1 / 11')
                expect(page.locator('#speakingPracticeNext')).to_have_text('다음 문항')
                practice=page.locator('#speakingPracticeContent')
                expect(practice.locator('textarea')).to_have_value('I visit the cafe every Friday.')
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
                practice.get_by_role('button',name='AI 추천 답변',exact=True).click()
                expect(practice.get_by_role('heading',name='AI 교정 답변',exact=True)).to_be_visible()
                expect(practice.get_by_role('heading',name='AI 추천 답변 · 160점',exact=True)).to_be_visible()
                expect(practice.locator('.speaking-suggested-answer')).to_contain_text('after work')
                page.locator('#speakingRetry').click()
                expect(page.locator('#speakingQuestionNumber')).to_have_text('1 / 11')
                self.assertEqual(practice.locator('audio').count(),0)
                expect(practice.get_by_role('button',name='발음 피드백',exact=True)).to_have_count(0)
                page.locator('#speakingAdvance').click()
                page.locator('#speakingAdvance').click()
                expect(page.locator('#speakingPhase')).to_have_text('답변 중')
                page.locator('#speakingAdvance').click()
                page.clock.run_for(100)
                expect(page.locator('#speakingPracticeReview')).to_be_visible()
                expect(practice.locator('textarea')).to_have_value('I visit the cafe every Friday.')
                practice.get_by_role('button',name='AI 추천 답변',exact=True).click()
                expect(practice.locator('.speaking-suggested-answer')).to_be_visible()
                page.locator('#speakingPracticeNext').click()
                for number in range(2,12):
                    if number in (3,4):
                        expected_photo='supermarket' if number==3 else 'library'
                        expect(page.locator('#speakingPicture')).to_have_attribute('src',f'/static/toss-pictures/{expected_photo}.webp')
                    page.locator('#speakingSkip').click()
                expect(page.locator('#speakingSummary')).to_have_text('1 / 11문항 녹음 완료')
                expect(page.locator('#speakingRecordings .speaking-suggested-answer')).to_have_count(1)
                expect(page.locator('#speakingAnalyzeAll')).to_be_disabled()
                expect(page.locator('#speakingRestart')).to_have_text('새 모의고사')
                expect(page.locator('#speakingFinish')).to_have_text('연습 끝내기')
                expect(page.locator('#speakingExit')).to_be_hidden()
                page.once('dialog', lambda dialog: dialog.dismiss())
                page.locator('#speakingFinish').click()
                expect(page.locator('#speakingReview')).to_be_visible()
                expect(page.locator('#speakingRecordings audio')).to_have_count(1)
                page.once('dialog', lambda dialog: dialog.accept())
                page.locator('#speakingFinish').click()
                expect(page.locator('#speakingSimulationPanel')).to_be_hidden()
                expect(page.locator('#journeyPanel')).to_be_visible()
                expect(page.locator('#journeyTab')).to_be_focused()
                expect(page.locator('#speakingRecordings audio')).to_have_count(0)
                page.evaluate("activateMyLessonTab('speaking')")
                expect(page.locator('#speakingSetup')).to_be_visible()
                # Declining automatic transfer must not prevent practice or send audio.
                page.evaluate("student={id:'consent-test'};allowSpeaking=false;window.studioSpeakingSimulation.sync()")
                page.locator('#speakingTossGoal').select_option('150')
                page.locator('#speakingStart').click()
                page.locator('#speakingBeginExam').click()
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
                for _ in range(10):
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
        notices = (ROOT / 'frontend/js/shared-notifications.js').read_text()
        calendar = (ROOT / 'frontend/js/workspace-ui.js').read_text().split('// Shared text + icon', 1)[0]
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
        source=(ROOT/'frontend/js/learning-tools.js').read_text()
        controller=source[source.index('function selectNotebookPane('):source.index('function openReadAloud(')]
        fixture="const $=s=>document.querySelector(s);let activeInlineStudy=null;function suspendInlineStudy(){};"
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            try:
                page=browser.new_page()
                page.set_content(styles+'<body><main class="wrap">'+learning+booking+'</main></body>')
                page.evaluate("""()=>{for(const id of ['myLessons','notesPanel','student'])document.getElementById(id).classList.remove('hidden')}""")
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
                    nav.locator('[data-notebook-pane="vocab"]').click()
                    self.assertTrue(nav.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                    self.assertEqual(page.locator('.booking-action-dock').evaluate('e=>getComputedStyle(e).position'),'static')
                    self.assertTrue(page.locator('.booking-action-dock').evaluate("""e=>e.getBoundingClientRect().top>=document.getElementById('weeklyBooking').getBoundingClientRect().bottom"""))
            finally:
                browser.close()

    def test_student_banner_has_one_readable_button_size(self):
        """Measure the signed-in home row, including the native Community summary."""
        from studio_page import load_studio_page
        from urllib.parse import urlsplit

        html = load_studio_page()
        session = dict(student=dict(id='demo', name='Sample', enrollment_status='active'), teacher=False)

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if path == '/static/top-banner.webp':
                return route.fulfill(path=ROOT / 'static/top-banner.webp')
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

                    for width, height, scale in [(1280,800,1),(987,700,1),(844,390,1),(790,640,1),
                                                 (390,844,1),(320,740,1),(390,844,2),(1280,800,1)]:
                        page.set_viewport_size(dict(width=width, height=height))
                        page.evaluate("s=>document.documentElement.style.fontSize=(16*s)+'px'", scale)
                        page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                        row = nav.evaluate("""nav => {
                            const controls = [...nav.querySelectorAll(
                                ':is(.nav-left,.nav-right,.header-student-session)>button.link,#headerCommunity>summary,#studioHeaderMenuToggle'
                            )].filter(e=>e.getClientRects().length);
                            return controls.map(el=>{
                                const b=el.getBoundingClientRect(), icon=el.querySelector('svg').getBoundingClientRect();
                                const label=el.hasAttribute('data-header-icon-only')?null:el.querySelector('.header-menu-label');
                                const r=label?.getBoundingClientRect();
                                return {id:el.id||'community',w:b.width,h:b.height,y:b.top,icon:icon.width,
                                    text:label?getComputedStyle(label).fontSize:null,
                                    fits:el.scrollWidth<=el.clientWidth+1 && (!r || (r.left>=icon.right && r.right<=b.right && r.top>=b.top && r.bottom<=b.bottom)),
                                    centered:Math.abs(icon.y+icon.height/2-b.y-b.height/2)<1};
                            });
                        }""")
                        with self.subTest(engine=engine, width=width, scale=scale):
                            if os.environ.get('STUDY_SCREENSHOTS') and width in (987,790,390):
                                path = Path(os.environ['STUDY_SCREENSHOTS']) / f'header-{engine}-{width}-{scale}.png'
                                nav.screenshot(path=str(path), animations='disabled')
                            check_display_labels(nav)
                            labels = [b for b in row if b['text']]
                            self.assertTrue(labels, row)
                            if width >= 987:
                                self.assertEqual(len(labels), 6, row)
                                self.assertEqual(row[-1]['id'], 'studentLogout', row)
                            self.assertEqual(len({round(b['w']) for b in labels}), 1, row)
                            self.assertEqual({b['text'] for b in labels}, {f'{16*scale}px'}, row)
                            self.assertEqual(len({(b['y'],b['h']) for b in row}), 1, row)
                            self.assertTrue(all(b['h']>=44 and b['icon']==18*scale and b['centered'] and
                                                b['fits'] and (b['text'] or b['w']==b['h']) for b in row), row)
                            self.assertTrue(nav.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                        if width == 987:
                            page.locator('#headerCommunity>summary').click()
                            expect(page.locator('#reviewNav')).to_be_visible()
                            check_display_labels(nav)
                            page.locator('#headerCommunity>summary').click()
                        if width == 390:
                            toggle = page.locator('#studioHeaderMenuToggle')
                            toggle.click()
                            menu = nav.locator('.studio-adaptive-menu')
                            menu.locator('summary').click()
                            expect(menu.locator('[data-overflow-source="headerCommunity"] .header-community-menu')).to_be_visible()
                            check_display_labels(menu)
                            self.assertTrue(menu.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                            page.keyboard.press('Escape')
                            expect(toggle).to_be_focused()
                finally:
                    browser.close()

    def test_compact_role_navigation_preserves_all_destinations(self):
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        header = re.search(r'<header>.*?</header>', source, re.S).group(0)
        self.assertNotIn('id="guestTrialNav"',header)
        learning = (ROOT / 'frontend/pages/student-learning.html').read_text()
        controller = (ROOT / 'frontend/js/compact-navigation.js').read_text()
        roles = (
            ('student', 'studio-member-nav',
             ('studentNav','bookNav','profileNav'),
             ('aboutNav','passNav','studentLogout')),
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
                                if (el.closest('#headerCommunity')) continue;
                                el.hidden=!ids.includes(el.id);
                                el.classList.toggle('hidden',el.hidden);
                            }
                            for (const id of ['myLessons','myLessonTabs','learningInboxOpen','studentReaderOpen']) {
                                const el=document.getElementById(id);
                                el.hidden=false;el.classList.remove('hidden');
                            }
                        }""", list(primary + secondary))
                        page.add_script_tag(content=controller)
                        toggle = page.locator('#studioHeaderMenuToggle')
                        active_view = {'student':'myLessons','teacher':'teacher','guest':'about'}[role]
                        secondary_view = {'student':'passes','teacher':'accountingPage','guest':'passes'}[role]
                        secondary_id = {'student':'passNav','teacher':'accountingNav','guest':'passNav'}[role]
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
                                const sources=[...el.querySelectorAll('.nav-left > button.link,.nav-right > button.link,.header-student-session > button.link,#headerCommunity')].filter(e=>!e.hidden&&!e.classList.contains('hidden'));
                                const shown=sources.filter(e=>e.getClientRects().length),over=sources.filter(e=>e.hasAttribute('data-adaptive-overflow'));
                                const tops=shown.map(e=>e.getBoundingClientRect().top);
                                return {shown:shown.length,over:over.map(e=>e.id),total:sources.length,oneLine:Math.max(...tops)-Math.min(...tops)<=5,fits:el.scrollWidth<=el.clientWidth+2};
                            }""")
                            counts.append(result['shown'])
                            tabs=page.locator('#myLessonTabs')
                            expect(tabs.locator('button[aria-selected=true]')).to_be_visible()
                            tab_counts.append(tabs.locator('button:not(.studio-adaptive-trigger):visible').count())
                            self.assertTrue(tabs.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                            self.assertEqual(tabs.evaluate('e=>getComputedStyle(e).gridTemplateColumns.split(" ").length'),3 if width>=650 else 2)
                            expect(tabs.locator('.studio-adaptive-trigger')).to_have_count(0)
                            self.assertTrue(result['fits'],(role,width,result))
                            self.assertTrue(result['oneLine'],(role,width,result))
                            if role!='guest' and width<=390:
                                self.assertLessEqual(result['shown'],1,(role,width,result))
                            if role=='student':
                                logo=page.locator('.global-banner').bounding_box()
                                menu=page.locator('#studioHeaderNav').bounding_box()
                                self.assertAlmostEqual(logo['y']+logo['height']/2,menu['y']+menu['height']/2,delta=3)
                                self.assertGreaterEqual(menu['x'],logo['x']+logo['width']-1)
                            heights=page.locator('#studioHeaderNav :is(.nav-left,.nav-right,.header-student-session)>button.link:visible,#headerCommunity:visible').evaluate_all('es=>es.map(e=>e.getBoundingClientRect().height)')
                            self.assertTrue(all(abs(h-44)<=2 for h in heights),(role,width,heights))
                            self.assertTrue(page.locator('#studioHeaderNav').evaluate("""nav=>[...nav.querySelectorAll('button.link:not([data-header-icon-only])')].filter(b=>b.getClientRects().length&&!b.closest('.studio-adaptive-menu,.header-community-menu')).every(b=>{
                                const label=b.querySelector('.header-menu-label');if(!label)return true;
                                const a=b.getBoundingClientRect(),r=label.getBoundingClientRect();
                                return r.left>=a.left-1&&r.right<=a.right+1&&r.top>=a.top-1&&r.bottom<=a.bottom+1
                            })"""),(role,width,'navigation label clipped'))
                            self.assertEqual(result['shown']+len(result['over']),result['total'])
                            if result['over']:
                                expect(toggle).to_be_visible()
                                toggle.click()
                                expect(toggle).to_have_attribute('aria-expanded','true')
                                self.assertEqual(page.locator('.studio-adaptive-menu > [data-overflow-source]').evaluate_all('els=>els.map(e=>e.dataset.overflowSource)'),result['over'])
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
                        expect(tabs.locator('button[aria-selected=true]')).to_be_visible()
                        expect(tabs.locator('button[data-adaptive-overflow]')).to_have_count(0)
                        chosen=tabs.locator('button[role=tab]:visible').last.get_attribute('id')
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
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        diary = (ROOT / 'frontend/js/student-diary.js').read_text()
        styles += ''.join('<style>'+m+'</style>' for m in re.findall(r"node\('style',`([\s\S]*?)`\)",diary))
        daily = (ROOT / 'frontend/pages/daily-beatitudes.html').read_text().replace(
            'class="hidden" id="dailyBeatitudes"', 'id="dailyBeatitudes"',1)
        daily = daily.replace('<h2>게시글</h2>',
            '<h2>게시글</h2><div id="dailyTopActions"><button>＋ 새 게시글 작성</button></div>',1)
        archive = """<section id="studentJournalPage" class="diary-compact-dialog">
          <div class="journal-heading journal-archive-heading"><h2>7 Days of Beatitudes</h2>
            <div class="journal-heading-actions">
              <select class="journal-month-filter"><option>전체 기간</option></select><button class="primary">새 일기</button>
            </div></div></section>"""
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                for width,height in ((320,740),(390,844),(844,360)):
                    page = browser.new_page(viewport={'width':width,'height':height})
                    page.set_content(styles+'<main class="wrap">'+daily+archive+'</main>')
                    for selector in ('.daily-filters','.journal-heading-actions','#dailyFeed > .month'):
                        self.assertTrue(page.locator(selector).evaluate('e=>e.scrollWidth<=e.clientWidth+2'),(width,selector))
                    search = page.locator('#dailySearch')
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
        styles=''.join((ROOT/'frontend/styles'/name).read_text() for name in
                       ('layers-09.html','readability.html'))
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
                  function make(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e}
                  function button(text,cls,click){const b=make('button',cls,text);b.type='button';b.onclick=click;return b}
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
                palette=page.locator('#readerHighlightColor button')
                expect(palette).to_have_count(4)
                colors=palette.evaluate_all('els=>els.map(e=>getComputedStyle(e).backgroundColor)')
                self.assertEqual(len(set(colors)),4)
                for width in (320,390,1280):
                    page.set_viewport_size({'width':width,'height':844})
                    self.assertTrue(page.locator('#readerHighlightColor').evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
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
                        # Rich-text Reader ranges use the same geometry.
                        self.assertTrue(page.evaluate("""()=>{const range=document.createRange();range.selectNodeContents(word);
                            return studyReadingTargetVisible(range,pane)}"""))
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
                        </style><header>Reader</header><div class="reader-control-dock"><button id="return" hidden>읽던 위치로 가기</button></div>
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
                        </style><div class="reader-control-dock"><button id="return">읽던 위치로 가기</button></div>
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

    def test_playback_landscape_and_focus(self):
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        runtime = (ROOT / 'frontend/js/study-runtime.js').read_text()
        runtime = 'let floatingReader=null;' + runtime.split('let floatingReader=null;', 1)[1]
        learning = (ROOT / 'frontend/js/learning-tools.js').read_text()
        playback = learning[learning.index('function speechControlIcon('):learning.index('let learningOverviewSequence=')]
        fixture = """const qaIdentity=()=> 'student:fixture';
        const inlineStudyPanels=new Map();let activeInlineStudy=null,activePractice=null;
        const make=(tag,cls='',txt='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=txt;return e};
        const button=(t,c,fn)=>{const e=make('button',c,t);e.onclick=fn;return e};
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
                        const play=speechControlIcon('play','재생',()=>toggleSpeechPlayback(player,()=>paint('playing')));
                        const stop=speechControlIcon('stop','정지',()=>paint('idle'));
                        function paint(next){state=next;paintSpeechPlaybackButton(play,next,{play:'재생'});stop.disabled=state==='idle'}
                        paint('idle');window.initialPlay=play;actions.append(play,stop);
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
                                y = dock.get_by_role('button',name='재생').bounding_box()['y']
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
        const make=(tag,cls='',txt='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=txt;return e};
        const button=(t,c,fn)=>{const e=make('button',c,t);e.onclick=fn;return e};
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
        tools = (ROOT / 'frontend/js/learning-tools.js').read_text()
        renderer = tools[tools.index('function paintLearningTasks('):tools.index('async function changeLearningTask(')]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page(viewport={'width': 390, 'height': 844})
                page.set_content(styles + '<main class="wrap">' + section + '</main>')
                page.add_script_tag(content="""
                    const $=selector=>document.querySelector(selector);
                    function make(tag,cls='',text=''){const el=document.createElement(tag);el.className=cls;el.textContent=text;return el}
                    function button(text,cls,click){const el=make('button',cls,text);el.type='button';el.onclick=click;return el}
                    let tasks=[{id:'one',text:'Practice English',urgent:true,important:true,done:false}];
                    async function changeLearningTask(data){
                        if(data.action==='delete')tasks=tasks.filter(t=>t.id!==data.id);
                        else Object.assign(tasks.find(t=>t.id===data.id),data);
                        paintLearningTasks(tasks);return true;
                    }
                    """ + renderer + "paintLearningTasks(tasks);")
                urgent = page.locator('button[data-task-priority="urgent"]')
                important = page.locator('button[data-task-priority="important"]')
                row=page.locator('.learning-task-row')
                expect(row).to_have_attribute('data-task-tone','urgent')
                expect(row.locator('details.learning-task-actions')).to_have_count(0)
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
                done=page.locator('.learning-task-label input')
                done.click()
                expect(page.locator('.learning-task-recent .learning-task-row')).to_have_count(1)
                expect(done).to_be_visible()
                expect(page.locator('.learning-task-completed')).to_have_count(0)
                expect(row).to_have_attribute('data-task-tone','complete')
                expect(row.locator('button[data-task-priority][aria-pressed=true]')).to_have_count(2)
                expect(page.locator('.learning-task-label span')).to_have_css('text-decoration-line','line-through')
                done.uncheck()
                expect(row).to_have_attribute('data-task-tone','urgent')
                for name in ('Urgent','Important'):
                    checkbox=page.locator('#learningTask'+name)
                    checkbox.check()
                    expect(checkbox).to_be_checked()
                    checkbox.uncheck()
                for width, height in ((320, 740), (390, 844), (844, 360), (1280, 800)):
                    page.set_viewport_size({'width': width, 'height': height})
                    self.assertTrue(page.locator('#learningTasks').evaluate(
                        'el=>el.scrollWidth<=el.clientWidth+2'))
                    if width != 1280:
                        for control in page.locator(
                            '#learningTaskText,#learningTaskForm>button,.learning-task-flag,'
                            '.learning-task-label,.learning-task-actions>button,#learningTaskDeadlineControl>summary'
                        ).all():
                            if not control.is_visible(): continue
                            box=control.bounding_box()
                            self.assertGreaterEqual(box['height'],44,(width,control.inner_text()))
                            self.assertGreaterEqual(box['width'],44,(width,control.inner_text()))
                page.once('dialog',lambda dialog: dialog.accept('Updated task'))
                page.get_by_role('button',name='수정',exact=True).click()
                expect(page.locator('.learning-task-label span')).to_have_text('Updated task')
                page.get_by_role('button',name='삭제',exact=True).click()
                expect(page.locator('.learning-task-row')).to_have_count(0)
                expect(page.locator('#learningTaskCount')).to_have_text('0 / 0 Completed')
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
                    function make(tag,cls='',text=''){const el=document.createElement(tag);el.className=cls;el.textContent=text;return el}
                    function button(text,cls,click){const el=make('button',cls,text);el.type='button';el.onclick=click;return el}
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
                page.add_script_tag(content=action_script)
                expect(page.locator('#save')).to_have_attribute('data-action-icon','save')
                expect(page.locator('#save')).to_have_text('저장')
                expect(page.locator('#pay')).not_to_have_attribute('data-action-icon','save')
                expect(page.locator('#old')).not_to_have_attribute('data-action-icon','save')
                page.evaluate("""()=>{const b=document.createElement('button');b.id='new';b.textContent='삭제';document.body.append(b)}""")
                expect(page.locator('#new')).to_have_attribute('data-action-icon','trash')
                page.locator('#new').evaluate("b=>b.textContent='수정'")
                expect(page.locator('#new')).to_have_attribute('data-action-icon','edit')
                page.set_content('<main><button id="booking">수업 예약하기</button><button id="search">통합 검색</button><button id="vocab">단어장 복습 · 0</button><button id="mistakes">오답노트 · 3</button><button id="urgent" aria-pressed="true">Urgent</button><button id="important">Important</button><button id="reader" data-study-icon="play">Reader</button><div contenteditable="true"><button id="authored">저장</button></div></main>')
                page.add_script_tag(content=action_script)
                for selector,icon,label in [
                    ('#booking','calendar','수업 예약하기'),('#search','search','통합 검색'),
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
        navigation=(ROOT/'frontend/js/compact-navigation.js').read_text()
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
    def test_vocab_writing_and_progress_periods(self):
        source = (ROOT / 'frontend/js/learning-tools.js').read_text()
        writing = source[source.index('function attachVocabWriting('):
                         source.index("let vocabularyReviewFilter='all'")]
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
                    <div id="studentProgress"><select id="myProgressPeriod"><option value="week">Last 7 Days</option>
                    <option value="months_1">Last 1 Month</option><option value="months_3">Last 3 Months</option>
                    <option value="months_6">Last 6 Months</option><option value="months_12">Last 1 Year</option>
                    <option value="all">All Time</option><option value="month" hidden disabled>This Month</option></select>
                    <div id="myProgressDetails" hidden></div><div id="myProgressList"></div></div></section></main>''')
                page.add_script_tag(path=ROOT / "frontend/js/shared-notifications.js")
                page.add_script_tag(content="""
                    const $=s=>document.querySelector(s);
                    const local=false, qaIdentity=()=> 'student';
                    function make(tag,cls='',txt=''){const el=document.createElement(tag);el.className=cls;el.textContent=txt;return el}
                    function button(text,cls,fn){const el=make('button',cls,text);el.onclick=fn;return el}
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
                    const requestStudyNotice=async()=>true,openPractice=(title,text)=>spoken=text;
                    const openMyMistakes=async()=>{};
                """ + writing + progress + """
                    attachVocabWriting($('#entry'),$('#actions'),{id:'test'},()=>true);
                    progressSnapshot={day:'2026-12-19',month:'2026-12',periods:{
                        week:{days:3,lessons:2,journals:1},months_1:{days:6,lessons:3,journals:2},months_3:{days:9,lessons:4,journals:3},months_6:{days:12,lessons:6,journals:4},months_12:{days:16,lessons:8,journals:6},all:{days:20,lessons:10,journals:8},month:{days:4,lessons:2,journals:1}}};
                    paintProgress();
                """)
                self.assertEqual(page.evaluate('calls.length'),0)
                page.get_by_role('button',name='오답노트',exact=True).click()
                expect(page.locator('.vocab-linked-mistakes')).to_contain_text('연결된 오답 없음')
                page.get_by_role('button',name='영작하기',exact=True).click()
                field=page.locator('.vocab-writing-panel textarea')
                expect(field).to_be_enabled()
                field.fill('I make progress.')
                page.get_by_role('button',name='AI Correction',exact=True).click()
                expect(page.locator('.vocab-writing-result')).to_contain_text('I made progress.')
                page.locator('.vocab-writing-result input[type=checkbox]').check()
                page.get_by_role('button',name='선택한 오답 저장').click()
                expect(page.locator('.vocab-linked-mistakes')).to_contain_text('연결된 오답 1개')
                page.locator('.vocab-writing-result').get_by_role('button',name='Shadowing').click()
                self.assertEqual(page.evaluate('spoken'),'I made progress.')
                expect(page.locator('#myProgressPeriod')).to_have_value('week')
                expect(page.locator('#myProgressList')).to_contain_text('3일')
                for period, days in [('months_1',6),('months_3',9),('months_6',12),('months_12',16),('all',20),('week',3)]:
                    page.locator('#myProgressPeriod').select_option(period)
                    expect(page.locator('#myProgressList')).to_contain_text(f'{days}일')
                page.evaluate("progressSnapshot={day:'2026-12-19',month:'2026-12',periods:{month:{days:3,lessons:2,journals:null}}};progressPeriod='all';paintProgress()")
                expect(page.locator('#myProgressList')).to_contain_text('비공개')
                expect(page.locator('#myProgressPeriod')).to_have_value('month')
                self.assertTrue(page.locator('#myProgressPeriod option[value=all]').is_disabled())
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
        hooks = (ROOT / 'frontend/js/workspace-and-students.js').read_text()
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
                page.add_script_tag(content="const $=s=>document.querySelector(s);" + callbacks)
                dialog = page.locator('#reviewPerksDialog')
                for width in (1280, 844, 390, 320):
                    with self.subTest(width=width):
                        page.set_viewport_size({'width': width, 'height': 800})
                        label = page.locator("#reviewPerksOpen span")
                        self.assertGreaterEqual(label.evaluate("e=>parseFloat(getComputedStyle(e).fontSize)"), 20)
                        self.assertTrue(page.locator("#reviewPerks").evaluate("e=>e.scrollWidth<=e.clientWidth+1"))
                        card = page.locator('#reviewPerks').bounding_box()
                        cup = page.locator('#reviewPerksOpen svg').bounding_box()
                        caption = label.bounding_box()
                        self.assertAlmostEqual(card['height'], 60, delta=1)
                        self.assertEqual(cup['width'], 40)
                        self.assertAlmostEqual(caption['x'] - cup['x'] - cup['width'], 8, delta=1)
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
)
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
                self.assertTrue(page.evaluate("spoken.every(x=>x.voice==='male'&&x.tone==='toss-instructions')"))
                self.assertEqual(page.evaluate("spoken.find(x=>x.text.includes('Could you tell me')).text.split('\\n').length"),2)
                self.assertEqual(page.evaluate("notices.slice(0,2)"),['listening','speaking'])
                expect(page.locator('#speakingSummary')).to_have_text('11 / 11문항 녹음 완료')
                self.assertEqual(page.locator('#speakingRecordings audio').count(),11)
                expect(page.get_by_role('button',name='발음 피드백',exact=True)).to_have_count(0)
                first = page.locator('#speakingRecordings details').first
                expect(page.locator('#speakingBatchStatus')).to_contain_text('0/11 완료')
                expect(first.locator('textarea')).to_have_value('I visit the cafe every Friday.')
                expect(first.get_by_text('Test interruption',exact=False)).to_be_visible()
                expect(first.get_by_role('button',name='AI 추천 답변',exact=True)).to_be_disabled()
                self.assertEqual(page.evaluate('sent.map(x=>x.audio)'),['1-1','1-2'])
                page.locator('#speakingTranscribeAll').click()
                expect(page.locator('#speakingBatchStatus')).to_have_text('11문항 음성 변환 완료')
                expect(first.locator('textarea')).to_have_value('I visit the cafe every Friday. It is relaxing.')
                self.assertEqual(page.evaluate("sent.filter(x=>x.audio==='1-1').length"),1)
                self.assertEqual(page.evaluate("sent.filter(x=>x.audio==='1-2').length"),2)
                first.get_by_role('button',name='AI 추천 답변',exact=True).click()
                expect(first.get_by_role('heading',name='AI 교정 답변',exact=True)).to_be_visible()
                expect(first.get_by_role('heading',name='AI 추천 답변 · 150점',exact=True)).to_be_visible()
                expect(first.locator('.speaking-corrected-answer')).to_contain_text('I visit a cafe')
                expect(first.locator('.speaking-suggested-answer')).to_contain_text('after work')
                size.select_option('32')
                expect(first.locator('.speaking-suggested-answer')).to_have_css('font-size','32px')
                size.select_option('22')
                self.assertEqual(first.locator('.speaking-ai-feedback li').count(),2)
                self.assertEqual(page.evaluate("sent.find(x=>x.action==='suggest').goal"),'150')
                expect(first.get_by_role('button',name='AI 추천 답변',exact=True)).to_be_disabled()
                first.locator('textarea').fill('Changed.')
                expect(first.locator('.speaking-suggested-answer')).to_have_count(0)
                first.locator('textarea').fill('I visit the cafe every Friday. It is relaxing.')
                expect(first.locator('.speaking-suggested-answer')).to_be_visible()
                expect(first.get_by_role('button',name='AI 추천 답변',exact=True)).to_be_disabled()
                page.locator('#speakingAnalyzeAll').click()
                expect(page.locator('#speakingBatchStatus')).to_have_text('11문항 AI 피드백 완료')
                self.assertEqual(page.locator('#speakingRecordings .speaking-suggested-answer').count(),11)
                for number,phrase in ((3,'whiteboard'),(4,'a café')):
                    reviewed=page.locator('#speakingRecordings details').nth(number-1)
                    expect(reviewed.locator('img.speaking-picture')).to_have_attribute('src',f'/static/toss-picture-{number:02}.webp')
                    expect(reviewed.locator('.speaking-picture-example')).to_be_hidden()
                    reviewed.get_by_role('button',name='예시 답변 보기').click()
                    expect(reviewed.locator('.speaking-picture-example')).to_contain_text(phrase)
                self.assertTrue(page.evaluate("sent.some(x=>x.action==='suggest'&&x.context.includes('four adults'))"))
                self.assertTrue(page.evaluate("sent.some(x=>x.action==='suggest'&&x.context.includes('five adults'))"))
                expect(page.locator('#speakingFocusSummary')).to_contain_text('문법 · 11문항')
                expect(page.locator('#speakingFocusSummary')).to_contain_text('구체적인 근거 · 11문항')
                expect(page.locator('#speakingFocusSummary')).to_contain_text('관사를 확인하세요.')
                self.assertEqual(page.evaluate('sent.length'),24)
                page.locator('#speakingToggleAll').click()
                self.assertEqual(page.locator('#speakingRecordings details[open]').count(),0)
                page.locator('#speakingToggleAll').click()
                self.assertEqual(page.locator('#speakingRecordings details[open]').count(),11)
                page.evaluate("student={id:'different-student'};window.studioSpeakingSimulation.sync()")
                expect(page.locator('#speakingSetup')).to_be_visible()
                self.assertEqual(page.locator('#speakingRecordings audio').count(),0)
                self.assertEqual(page.evaluate('stopped'),11)
                page.locator('[data-speaking-exam=opic]').click()
                page.locator('#speakingStart').click()
                expect(page.locator('#speakingSurveyCount')).to_have_text('1 / 7')
                for _ in range(7):
                    page.locator('#speakingSurveyOptions input').first.check()
                    page.locator('#speakingSurveyNext').click()
                expect(page.locator('#speakingAssessment')).to_be_visible()
                page.locator('#speakingAssessmentOptions input').nth(2).check()
                expect(page.locator('#speakingOpicGoal option[value="IH"]')).to_contain_text('예상 밖')
                page.locator('#speakingOpicGoal').select_option('IH')
                page.locator('#speakingAssessmentNext').click()
                expect(page.locator('#speakingOrientation')).to_be_visible()
                page.locator('#speakingBeginExam').click()
                expect(page.locator('#speakingQuestionNumber')).to_have_text('1 / 15')
                expect(page.locator('#speakingTimeLimits')).to_be_hidden()
                expect(page.locator('#speakingPrompt')).to_be_hidden()
                expect(page.locator('#speakingPrompt')).to_have_text('To begin, please introduce yourself.')
                self.assertEqual(page.evaluate("spoken.find(x=>x.text.includes('introduce yourself')).voice"),'jenny')
                self.assertEqual(page.evaluate("spoken.find(x=>x.text.includes('introduce yourself')).tone"),'opic-interview')
                expect(page.locator('#speakingListen')).to_contain_text('1/2')
                page.locator('#speakingListen').click()
                expect(page.locator('#speakingListen')).to_be_disabled()
                self.assertEqual(page.evaluate("spoken.filter(x=>x.text.includes('introduce yourself')).length"),1)
                page.locator('#speakingAdvance').click()
                expect(page.locator('#speakingPhase')).to_contain_text('답변 중')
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
                    expect(page.locator('#speakingSkip')).to_have_text('다음')
                    expect(page.locator('#speakingSimulationPanel')).to_have_class(re.compile('speaking-exam-active'))
                    expect(page.locator('#myLessonTabs')).to_be_hidden()
                    expect(page.locator('.speaking-interview')).to_be_visible()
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
                self.assertEqual(page.evaluate('stopped'),13)
                # Practice answers can be analyzed and retried immediately, without exposing
                # these controls during the real simulation or repeating existing AI feedback.
                page.evaluate("student={id:'fake-student'};currentStudioView='myLessons';window.studioSpeakingSimulation.sync()")
                page.locator('[data-speaking-mode=practice]').click()
                page.locator('[data-speaking-exam=toss]').click()
                page.locator('#speakingTossGoal').select_option('160')
                page.locator('#speakingStart').click()
                page.locator('#speakingBeginExam').click()
                practice_prompt=page.locator('#speakingPrompt').text_content()
                self.assertNotEqual(practice_prompt,first_mock_prompt)
                page.locator('#speakingAdvance').click()
                page.locator('#speakingAdvance').click()
                expect(page.locator('#speakingPhase')).to_have_text('답변 중')
                expect(page.locator('#speakingAdvance')).to_have_text('녹음 완료')
                expect(page.locator('#speakingSkip')).to_be_hidden()
                expect(page.locator('#speakingPracticeReview')).to_be_hidden()
                page.locator('#speakingAdvance').click()
                page.clock.run_for(100)
                expect(page.locator('#speakingPracticeReview')).to_be_visible()
                expect(page.locator('#speakingQuestionNumber')).to_have_text('1 / 11')
                expect(page.locator('#speakingPracticeNext')).to_have_text('다음 문항')
                practice=page.locator('#speakingPracticeContent')
                expect(practice.locator('textarea')).to_have_value('I visit the cafe every Friday.')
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
                practice.get_by_role('button',name='AI 추천 답변',exact=True).click()
                expect(practice.get_by_role('heading',name='AI 교정 답변',exact=True)).to_be_visible()
                expect(practice.get_by_role('heading',name='AI 추천 답변 · 160점',exact=True)).to_be_visible()
                expect(practice.locator('.speaking-suggested-answer')).to_contain_text('after work')
                page.locator('#speakingRetry').click()
                expect(page.locator('#speakingQuestionNumber')).to_have_text('1 / 11')
                self.assertEqual(practice.locator('audio').count(),0)
                expect(practice.get_by_role('button',name='발음 피드백',exact=True)).to_have_count(0)
                page.locator('#speakingAdvance').click()
                page.locator('#speakingAdvance').click()
                expect(page.locator('#speakingPhase')).to_have_text('답변 중')
                page.locator('#speakingAdvance').click()
                page.clock.run_for(100)
                expect(page.locator('#speakingPracticeReview')).to_be_visible()
                expect(practice.locator('textarea')).to_have_value('I visit the cafe every Friday.')
                practice.get_by_role('button',name='AI 추천 답변',exact=True).click()
                expect(practice.locator('.speaking-suggested-answer')).to_be_visible()
                page.locator('#speakingPracticeNext').click()
                for number in range(2,12):
                    if number in (3,4):
                        expected_photo='supermarket' if number==3 else 'library'
                        expect(page.locator('#speakingPicture')).to_have_attribute('src',f'/static/toss-pictures/{expected_photo}.webp')
                    page.locator('#speakingSkip').click()
                expect(page.locator('#speakingSummary')).to_have_text('1 / 11문항 녹음 완료')
                expect(page.locator('#speakingRecordings .speaking-suggested-answer')).to_have_count(1)
                expect(page.locator('#speakingAnalyzeAll')).to_be_disabled()
                expect(page.locator('#speakingRestart')).to_have_text('새 모의고사')
                expect(page.locator('#speakingFinish')).to_have_text('연습 끝내기')
                expect(page.locator('#speakingExit')).to_be_hidden()
                page.once('dialog', lambda dialog: dialog.dismiss())
                page.locator('#speakingFinish').click()
                expect(page.locator('#speakingReview')).to_be_visible()
                expect(page.locator('#speakingRecordings audio')).to_have_count(1)
                page.once('dialog', lambda dialog: dialog.accept())
                page.locator('#speakingFinish').click()
                expect(page.locator('#speakingSimulationPanel')).to_be_hidden()
                expect(page.locator('#journeyPanel')).to_be_visible()
                expect(page.locator('#journeyTab')).to_be_focused()
                expect(page.locator('#speakingRecordings audio')).to_have_count(0)
                page.evaluate("activateMyLessonTab('speaking')")
                expect(page.locator('#speakingSetup')).to_be_visible()
                # Declining automatic transfer must not prevent practice or send audio.
                page.evaluate("student={id:'consent-test'};allowSpeaking=false;window.studioSpeakingSimulation.sync()")
                page.locator('#speakingTossGoal').select_option('150')
                page.locator('#speakingStart').click()
                page.locator('#speakingBeginExam').click()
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
                for _ in range(10):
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
        notices = (ROOT / 'frontend/js/shared-notifications.js').read_text()
        calendar = (ROOT / 'frontend/js/workspace-ui.js').read_text().split('// Shared text + icon', 1)[0]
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
        source=(ROOT/'frontend/js/learning-tools.js').read_text()
        controller=source[source.index('function selectNotebookPane('):source.index('function openReadAloud(')]
        fixture="const $=s=>document.querySelector(s);let activeInlineStudy=null;function suspendInlineStudy(){};"
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            try:
                page=browser.new_page()
                page.set_content(styles+'<body><main class="wrap">'+learning+booking+'</main></body>')
                page.evaluate("""()=>{for(const id of ['myLessons','notesPanel','student'])document.getElementById(id).classList.remove('hidden')}""")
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
                    nav.locator('[data-notebook-pane="vocab"]').click()
                    self.assertTrue(nav.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                    self.assertEqual(page.locator('.booking-action-dock').evaluate('e=>getComputedStyle(e).position'),'static')
                    self.assertTrue(page.locator('.booking-action-dock').evaluate("""e=>e.getBoundingClientRect().top>=document.getElementById('weeklyBooking').getBoundingClientRect().bottom"""))
            finally:
                browser.close()

    def test_student_banner_has_one_readable_button_size(self):
        """Measure the signed-in home row, including the native Community summary."""
        from studio_page import load_studio_page
        from urllib.parse import urlsplit

        html = load_studio_page()
        session = dict(student=dict(id='demo', name='Sample', enrollment_status='active'), teacher=False)

        def serve(route):
            path = urlsplit(route.request.url).path
            if route.request.resource_type == 'document':
                return route.fulfill(content_type='text/html; charset=utf-8', body=html)
            if path == '/static/top-banner.webp':
                return route.fulfill(path=ROOT / 'static/top-banner.webp')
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

                    for width, height, scale in [(1280,800,1),(987,700,1),(844,390,1),(790,640,1),
                                                 (390,844,1),(320,740,1),(390,844,2),(1280,800,1)]:
                        page.set_viewport_size(dict(width=width, height=height))
                        page.evaluate("s=>document.documentElement.style.fontSize=(16*s)+'px'", scale)
                        page.evaluate("()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))")
                        row = nav.evaluate("""nav => {
                            const controls = [...nav.querySelectorAll(
                                ':is(.nav-left,.nav-right,.header-student-session)>button.link,#headerCommunity>summary,#studioHeaderMenuToggle'
                            )].filter(e=>e.getClientRects().length);
                            return controls.map(el=>{
                                const b=el.getBoundingClientRect(), icon=el.querySelector('svg').getBoundingClientRect();
                                const label=el.hasAttribute('data-header-icon-only')?null:el.querySelector('.header-menu-label');
                                const r=label?.getBoundingClientRect();
                                return {id:el.id||'community',w:b.width,h:b.height,y:b.top,icon:icon.width,
                                    text:label?getComputedStyle(label).fontSize:null,
                                    fits:el.scrollWidth<=el.clientWidth+1 && (!r || (r.left>=icon.right && r.right<=b.right && r.top>=b.top && r.bottom<=b.bottom)),
                                    centered:Math.abs(icon.y+icon.height/2-b.y-b.height/2)<1};
                            });
                        }""")
                        with self.subTest(engine=engine, width=width, scale=scale):
                            if os.environ.get('STUDY_SCREENSHOTS') and width in (987,790,390):
                                path = Path(os.environ['STUDY_SCREENSHOTS']) / f'header-{engine}-{width}-{scale}.png'
                                nav.screenshot(path=str(path), animations='disabled')
                            check_display_labels(nav)
                            labels = [b for b in row if b['text']]
                            self.assertTrue(labels, row)
                            if width >= 987:
                                self.assertEqual(len(labels), 6, row)
                                self.assertEqual(row[-1]['id'], 'studentLogout', row)
                            self.assertEqual(len({round(b['w']) for b in labels}), 1, row)
                            self.assertEqual({b['text'] for b in labels}, {f'{16*scale}px'}, row)
                            self.assertEqual(len({(b['y'],b['h']) for b in row}), 1, row)
                            self.assertTrue(all(b['h']>=44 and b['icon']==18*scale and b['centered'] and
                                                b['fits'] and (b['text'] or b['w']==b['h']) for b in row), row)
                            self.assertTrue(nav.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                        if width == 987:
                            page.locator('#headerCommunity>summary').click()
                            expect(page.locator('#reviewNav')).to_be_visible()
                            check_display_labels(nav)
                            page.locator('#headerCommunity>summary').click()
                        if width == 390:
                            toggle = page.locator('#studioHeaderMenuToggle')
                            toggle.click()
                            menu = nav.locator('.studio-adaptive-menu')
                            menu.locator('summary').click()
                            expect(menu.locator('[data-overflow-source="headerCommunity"] .header-community-menu')).to_be_visible()
                            check_display_labels(menu)
                            self.assertTrue(menu.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                            page.keyboard.press('Escape')
                            expect(toggle).to_be_focused()
                finally:
                    browser.close()

    def test_compact_role_navigation_preserves_all_destinations(self):
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        header = re.search(r'<header>.*?</header>', source, re.S).group(0)
        self.assertNotIn('id="guestTrialNav"',header)
        learning = (ROOT / 'frontend/pages/student-learning.html').read_text()
        controller = (ROOT / 'frontend/js/compact-navigation.js').read_text()
        roles = (
            ('student', 'studio-member-nav',
             ('studentNav','bookNav','profileNav'),
             ('aboutNav','passNav','studentLogout')),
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
                                if (el.closest('#headerCommunity')) continue;
                                el.hidden=!ids.includes(el.id);
                                el.classList.toggle('hidden',el.hidden);
                            }
                            for (const id of ['myLessons','myLessonTabs','learningInboxOpen','studentReaderOpen']) {
                                const el=document.getElementById(id);
                                el.hidden=false;el.classList.remove('hidden');
                            }
                        }""", list(primary + secondary))
                        page.add_script_tag(content=controller)
                        toggle = page.locator('#studioHeaderMenuToggle')
                        active_view = {'student':'myLessons','teacher':'teacher','guest':'about'}[role]
                        secondary_view = {'student':'passes','teacher':'accountingPage','guest':'passes'}[role]
                        secondary_id = {'student':'passNav','teacher':'accountingNav','guest':'passNav'}[role]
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
                                const sources=[...el.querySelectorAll('.nav-left > button.link,.nav-right > button.link,.header-student-session > button.link,#headerCommunity')].filter(e=>!e.hidden&&!e.classList.contains('hidden'));
                                const shown=sources.filter(e=>e.getClientRects().length),over=sources.filter(e=>e.hasAttribute('data-adaptive-overflow'));
                                const tops=shown.map(e=>e.getBoundingClientRect().top);
                                return {shown:shown.length,over:over.map(e=>e.id),total:sources.length,oneLine:Math.max(...tops)-Math.min(...tops)<=5,fits:el.scrollWidth<=el.clientWidth+2};
                            }""")
                            counts.append(result['shown'])
                            tabs=page.locator('#myLessonTabs')
                            expect(tabs.locator('button[aria-selected=true]')).to_be_visible()
                            tab_counts.append(tabs.locator('button:not(.studio-adaptive-trigger):visible').count())
                            self.assertTrue(tabs.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                            self.assertEqual(tabs.evaluate('e=>getComputedStyle(e).gridTemplateColumns.split(" ").length'),3 if width>=650 else 2)
                            expect(tabs.locator('.studio-adaptive-trigger')).to_have_count(0)
                            self.assertTrue(result['fits'],(role,width,result))
                            self.assertTrue(result['oneLine'],(role,width,result))
                            if role!='guest' and width<=390:
                                self.assertLessEqual(result['shown'],1,(role,width,result))
                            if role=='student':
                                logo=page.locator('.global-banner').bounding_box()
                                menu=page.locator('#studioHeaderNav').bounding_box()
                                self.assertAlmostEqual(logo['y']+logo['height']/2,menu['y']+menu['height']/2,delta=3)
                                self.assertGreaterEqual(menu['x'],logo['x']+logo['width']-1)
                            heights=page.locator('#studioHeaderNav :is(.nav-left,.nav-right,.header-student-session)>button.link:visible,#headerCommunity:visible').evaluate_all('es=>es.map(e=>e.getBoundingClientRect().height)')
                            self.assertTrue(all(abs(h-44)<=2 for h in heights),(role,width,heights))
                            self.assertTrue(page.locator('#studioHeaderNav').evaluate("""nav=>[...nav.querySelectorAll('button.link:not([data-header-icon-only])')].filter(b=>b.getClientRects().length&&!b.closest('.studio-adaptive-menu,.header-community-menu')).every(b=>{
                                const label=b.querySelector('.header-menu-label');if(!label)return true;
                                const a=b.getBoundingClientRect(),r=label.getBoundingClientRect();
                                return r.left>=a.left-1&&r.right<=a.right+1&&r.top>=a.top-1&&r.bottom<=a.bottom+1
                            })"""),(role,width,'navigation label clipped'))
                            self.assertEqual(result['shown']+len(result['over']),result['total'])
                            if result['over']:
                                expect(toggle).to_be_visible()
                                toggle.click()
                                expect(toggle).to_have_attribute('aria-expanded','true')
                                self.assertEqual(page.locator('.studio-adaptive-menu > [data-overflow-source]').evaluate_all('els=>els.map(e=>e.dataset.overflowSource)'),result['over'])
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
                        expect(tabs.locator('button[aria-selected=true]')).to_be_visible()
                        expect(tabs.locator('button[data-adaptive-overflow]')).to_have_count(0)
                        chosen=tabs.locator('button[role=tab]:visible').last.get_attribute('id')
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
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        diary = (ROOT / 'frontend/js/student-diary.js').read_text()
        styles += ''.join('<style>'+m+'</style>' for m in re.findall(r"node\('style',`([\s\S]*?)`\)",diary))
        daily = (ROOT / 'frontend/pages/daily-beatitudes.html').read_text().replace(
            'class="hidden" id="dailyBeatitudes"', 'id="dailyBeatitudes"',1)
        daily = daily.replace('<h2>게시글</h2>',
            '<h2>게시글</h2><div id="dailyTopActions"><button>＋ 새 게시글 작성</button></div>',1)
        archive = """<section id="studentJournalPage" class="diary-compact-dialog">
          <div class="journal-heading journal-archive-heading"><h2>7 Days of Beatitudes</h2>
            <div class="journal-heading-actions">
              <select class="journal-month-filter"><option>전체 기간</option></select><button class="primary">새 일기</button>
            </div></div></section>"""
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                for width,height in ((320,740),(390,844),(844,360)):
                    page = browser.new_page(viewport={'width':width,'height':height})
                    page.set_content(styles+'<main class="wrap">'+daily+archive+'</main>')
                    for selector in ('.daily-filters','.journal-heading-actions','#dailyFeed > .month'):
                        self.assertTrue(page.locator(selector).evaluate('e=>e.scrollWidth<=e.clientWidth+2'),(width,selector))
                    search = page.locator('#dailySearch')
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
        styles=''.join((ROOT/'frontend/styles'/name).read_text() for name in
                       ('layers-09.html','readability.html'))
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
                  function make(tag,cls,text){const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e}
                  function button(text,cls,click){const b=make('button',cls,text);b.type='button';b.onclick=click;return b}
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
                palette=page.locator('#readerHighlightColor button')
                expect(palette).to_have_count(4)
                colors=palette.evaluate_all('els=>els.map(e=>getComputedStyle(e).backgroundColor)')
                self.assertEqual(len(set(colors)),4)
                for width in (320,390,1280):
                    page.set_viewport_size({'width':width,'height':844})
                    self.assertTrue(page.locator('#readerHighlightColor').evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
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
                        # Rich-text Reader ranges use the same geometry.
                        self.assertTrue(page.evaluate("""()=>{const range=document.createRange();range.selectNodeContents(word);
                            return studyReadingTargetVisible(range,pane)}"""))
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
                        </style><header>Reader</header><div class="reader-control-dock"><button id="return" hidden>읽던 위치로 가기</button></div>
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
                        </style><div class="reader-control-dock"><button id="return">읽던 위치로 가기</button></div>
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

    def test_playback_landscape_and_focus(self):
        source = (ROOT / 'static/index.html').read_text()
        styles = ''.join((ROOT / path).read_text() for path in re.findall(
            r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source))
        runtime = (ROOT / 'frontend/js/study-runtime.js').read_text()
        runtime = 'let floatingReader=null;' + runtime.split('let floatingReader=null;', 1)[1]
        learning = (ROOT / 'frontend/js/learning-tools.js').read_text()
        playback = learning[learning.index('function speechControlIcon('):learning.index('let learningOverviewSequence=')]
        fixture = """const qaIdentity=()=> 'student:fixture';
        const inlineStudyPanels=new Map();let activeInlineStudy=null,activePractice=null;
        const make=(tag,cls='',txt='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=txt;return e};
        const button=(t,c,fn)=>{const e=make('button',c,t);e.onclick=fn;return e};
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
                        const play=speechControlIcon('play','재생',()=>toggleSpeechPlayback(player,()=>paint('playing')));
                        const stop=speechControlIcon('stop','정지',()=>paint('idle'));
                        function paint(next){state=next;paintSpeechPlaybackButton(play,next,{play:'재생'});stop.disabled=state==='idle'}
                        paint('idle');window.initialPlay=play;actions.append(play,stop);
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
                                y = dock.get_by_role('button',name='재생').bounding_box()['y']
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
        const make=(tag,cls='',txt='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=txt;return e};
        const button=(t,c,fn)=>{const e=make('button',c,t);e.onclick=fn;return e};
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
        tools = (ROOT / 'frontend/js/learning-tools.js').read_text()
        renderer = tools[tools.index('function paintLearningTasks('):tools.index('async function changeLearningTask(')]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            try:
                page = browser.new_page(viewport={'width': 390, 'height': 844})
                page.set_content(styles + '<main class="wrap">' + section + '</main>')
                page.add_script_tag(content="""
                    const $=selector=>document.querySelector(selector);
                    function make(tag,cls='',text=''){const el=document.createElement(tag);el.className=cls;el.textContent=text;return el}
                    function button(text,cls,click){const el=make('button',cls,text);el.type='button';el.onclick=click;return el}
                    let tasks=[{id:'one',text:'Practice English',urgent:true,important:true,done:false}];
                    async function changeLearningTask(data){
                        if(data.action==='delete')tasks=tasks.filter(t=>t.id!==data.id);
                        else Object.assign(tasks.find(t=>t.id===data.id),data);
                        paintLearningTasks(tasks);return true;
                    }
                    """ + renderer + "paintLearningTasks(tasks);")
                urgent = page.locator('button[data-task-priority="urgent"]')
                important = page.locator('button[data-task-priority="important"]')
                row=page.locator('.learning-task-row')
                expect(row).to_have_attribute('data-task-tone','urgent')
                expect(row.locator('details.learning-task-actions')).to_have_count(0)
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
                done=page.locator('.learning-task-label input')
                done.click()
                expect(page.locator('.learning-task-recent .learning-task-row')).to_have_count(1)
                expect(done).to_be_visible()
                expect(page.locator('.learning-task-completed')).to_have_count(0)
                expect(row).to_have_attribute('data-task-tone','complete')
                expect(row.locator('button[data-task-priority][aria-pressed=true]')).to_have_count(2)
                expect(page.locator('.learning-task-label span')).to_have_css('text-decoration-line','line-through')
                done.uncheck()
                expect(row).to_have_attribute('data-task-tone','urgent')
                for name in ('Urgent','Important'):
                    checkbox=page.locator('#learningTask'+name)
                    checkbox.check()
                    expect(checkbox).to_be_checked()
                    checkbox.uncheck()
                for width, height in ((320, 740), (390, 844), (844, 360), (1280, 800)):
                    page.set_viewport_size({'width': width, 'height': height})
                    self.assertTrue(page.locator('#learningTasks').evaluate(
                        'el=>el.scrollWidth<=el.clientWidth+2'))
                    if width != 1280:
                        for control in page.locator(
                            '#learningTaskText,#learningTaskForm>button,.learning-task-flag,'
                            '.learning-task-label,.learning-task-actions>button,#learningTaskDeadlineControl>summary'
                        ).all():
                            if not control.is_visible(): continue
                            box=control.bounding_box()
                            self.assertGreaterEqual(box['height'],44,(width,control.inner_text()))
                            self.assertGreaterEqual(box['width'],44,(width,control.inner_text()))
                page.once('dialog',lambda dialog: dialog.accept('Updated task'))
                page.get_by_role('button',name='수정',exact=True).click()
                expect(page.locator('.learning-task-label span')).to_have_text('Updated task')
                page.get_by_role('button',name='삭제',exact=True).click()
                expect(page.locator('.learning-task-row')).to_have_count(0)
                expect(page.locator('#learningTaskCount')).to_have_text('0 / 0 Completed')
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
                    function make(tag,cls='',text=''){const el=document.createElement(tag);el.className=cls;el.textContent=text;return el}
                    function button(text,cls,click){const el=make('button',cls,text);el.type='button';el.onclick=click;return el}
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
                page.add_script_tag(content=action_script)
                expect(page.locator('#save')).to_have_attribute('data-action-icon','save')
                expect(page.locator('#save')).to_have_text('저장')
                expect(page.locator('#pay')).not_to_have_attribute('data-action-icon','save')
                expect(page.locator('#old')).not_to_have_attribute('data-action-icon','save')
                page.evaluate("""()=>{const b=document.createElement('button');b.id='new';b.textContent='삭제';document.body.append(b)}""")
                expect(page.locator('#new')).to_have_attribute('data-action-icon','trash')
                page.locator('#new').evaluate("b=>b.textContent='수정'")
                expect(page.locator('#new')).to_have_attribute('data-action-icon','edit')
                page.set_content('<main><button id="booking">수업 예약하기</button><button id="search">통합 검색</button><button id="vocab">단어장 복습 · 0</button><button id="mistakes">오답노트 · 3</button><button id="urgent" aria-pressed="true">Urgent</button><button id="important">Important</button><button id="reader" data-study-icon="play">Reader</button><div contenteditable="true"><button id="authored">저장</button></div></main>')
                page.add_script_tag(content=action_script)
                for selector,icon,label in [
                    ('#booking','calendar','수업 예약하기'),('#search','search','통합 검색'),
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
        navigation=(ROOT/'frontend/js/compact-navigation.js').read_text()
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
    def test_vocab_writing_and_progress_periods(self):
        source = (ROOT / 'frontend/js/learning-tools.js').read_text()
        writing = source[source.index('function attachVocabWriting('):
                         source.index("let vocabularyReviewFilter='all'")]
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
                    <div id="studentProgress"><select id="myProgressPeriod"><option value="week">Last 7 Days</option>
                    <option value="months_1">Last 1 Month</option><option value="months_3">Last 3 Months</option>
                    <option value="months_6">Last 6 Months</option><option value="months_12">Last 1 Year</option>
                    <option value="all">All Time</option><option value="month" hidden disabled>This Month</option></select>
                    <div id="myProgressDetails" hidden></div><div id="myProgressList"></div></div></section></main>''')
                page.add_script_tag(path=ROOT / "frontend/js/shared-notifications.js")
                page.add_script_tag(content="""
                    const $=s=>document.querySelector(s);
                    const local=false, qaIdentity=()=> 'student';
                    function make(tag,cls='',txt=''){const el=document.createElement(tag);el.className=cls;el.textContent=txt;return el}
                    function button(text,cls,fn){const el=make('button',cls,text);el.onclick=fn;return el}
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
                    const requestStudyNotice=async()=>true,openPractice=(title,text)=>spoken=text;
                    const openMyMistakes=async()=>{};
                """ + writing + progress + """
                    attachVocabWriting($('#entry'),$('#actions'),{id:'test'},()=>true);
                    progressSnapshot={day:'2026-12-19',month:'2026-12',periods:{
                        week:{days:3,lessons:2,journals:1},months_1:{days:6,lessons:3,journals:2},months_3:{days:9,lessons:4,journals:3},months_6:{days:12,lessons:6,journals:4},months_12:{days:16,lessons:8,journals:6},all:{days:20,lessons:10,journals:8},month:{days:4,lessons:2,journals:1}}};
                    paintProgress();
                """)
                self.assertEqual(page.evaluate('calls.length'),0)
                page.get_by_role('button',name='오답노트',exact=True).click()
                expect(page.locator('.vocab-linked-mistakes')).to_contain_text('연결된 오답 없음')
                page.get_by_role('button',name='영작하기',exact=True).click()
                field=page.locator('.vocab-writing-panel textarea')
                expect(field).to_be_enabled()
                field.fill('I make progress.')
                page.get_by_role('button',name='AI Correction',exact=True).click()
                expect(page.locator('.vocab-writing-result')).to_contain_text('I made progress.')
                page.locator('.vocab-writing-result input[type=checkbox]').check()
                page.get_by_role('button',name='선택한 오답 저장').click()
                expect(page.locator('.vocab-linked-mistakes')).to_contain_text('연결된 오답 1개')
                page.locator('.vocab-writing-result').get_by_role('button',name='Shadowing').click()
                self.assertEqual(page.evaluate('spoken'),'I made progress.')
                expect(page.locator('#myProgressPeriod')).to_have_value('week')
                expect(page.locator('#myProgressList')).to_contain_text('3일')
                for period, days in [('months_1',6),('months_3',9),('months_6',12),('months_12',16),('all',20),('week',3)]:
                    page.locator('#myProgressPeriod').select_option(period)
                    expect(page.locator('#myProgressList')).to_contain_text(f'{days}일')
                page.evaluate("progressSnapshot={day:'2026-12-19',month:'2026-12',periods:{month:{days:3,lessons:2,journals:null}}};progressPeriod='all';paintProgress()")
                expect(page.locator('#myProgressList')).to_contain_text('비공개')
                expect(page.locator('#myProgressPeriod')).to_have_value('month')
                self.assertTrue(page.locator('#myProgressPeriod option[value=all]').is_disabled())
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
        hooks = (ROOT / 'frontend/js/workspace-and-students.js').read_text()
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
                page.add_script_tag(content="const $=s=>document.querySelector(s);" + callbacks)
                dialog = page.locator('#reviewPerksDialog')
                for width in (1280, 844, 390, 320):
                    with self.subTest(width=width):
                        page.set_viewport_size({'width': width, 'height': 800})
                        label = page.locator("#reviewPerksOpen span")
                        self.assertGreaterEqual(label.evaluate("e=>parseFloat(getComputedStyle(e).fontSize)"), 20)
                        self.assertTrue(page.locator("#reviewPerks").evaluate("e=>e.scrollWidth<=e.clientWidth+1"))
                        card = page.locator('#reviewPerks').bounding_box()
                        cup = page.locator('#reviewPerksOpen svg').bounding_box()
                        caption = label.bounding_box()
                        self.assertAlmostEqual(card['height'], 60, delta=1)
                        self.assertEqual(cup['width'], 40)
                        self.assertAlmostEqual(caption['x'] - cup['x'] - cup['width'], 8, delta=1)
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
