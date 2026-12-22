"""Teacher planner against the real topic routes and an isolated, in-memory database."""
import os
import re
import sqlite3
import unittest
from datetime import datetime
from pathlib import Path
from unittest.mock import patch
from urllib.parse import urlsplit

from flask import Flask
from playwright.sync_api import expect, sync_playwright

from studio_diary import register_diary
from studio_page import compose_studio_page

ROOT = Path(__file__).resolve().parents[1]


class WeeklyTopicsUI(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(':memory:', isolation_level=None)
        self.addCleanup(self.db.close)
        self.db.row_factory = sqlite3.Row
        self.db.execute('CREATE TABLE students(id TEXT PRIMARY KEY, english_first_name TEXT, english_last_name TEXT, english_middle_initial TEXT)')
        app = Flask(__name__)
        app.testing = True
        register_diary(app, lambda: self.db, lambda: None, lambda: datetime(2026, 12, 22, 9),
                       teacher_allowed=lambda: True)
        self.client = app.test_client()
        self.client.get('/api/admin/diary/topics')
        for day, title, draft in [(20, 'An earlier walk', False), (21, 'Last night', False),
                                  (22, 'A kind word', False), (22, 'A second thought', True),
                                  (23, 'What did you notice?', True), (24, 'The sky', False)]:
            table = 'diary_topic_drafts' if draft else 'diary_topics'
            self.db.execute(f'INSERT INTO {table} VALUES(?,?,?,?,?)',
                            (f'2026-12-{day}', title, '예시 설명', 'I saw a tree.', '2026-12-21T12:00:00'))
        pw = self.enterContext(sync_playwright())
        browser = pw.chromium.launch(headless=True, executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
        self.addCleanup(browser.close)
        page = self.page = browser.new_page(viewport=dict(width=1366, height=820))
        self.errors = []
        page.on('pageerror', lambda error: self.errors.append(str(error)))
        page.route('**/*', self.serve)
        page.goto('https://studio.test/')
        page.evaluate("window.studioSevenBeatitudes.sync()")
        self.dialog = page.locator('#diaryTopicManager')

    def serve(self, route):
        req = route.request
        url = urlsplit(req.url)
        if url.hostname != 'studio.test':
            return route.abort()
        if url.path == '/':
            source = (ROOT / 'static/index.html').read_text()
            css = ''.join(re.findall('<!-- STUDIO_INCLUDE:frontend/styles/[^ ]+ -->', source))
            shell = compose_studio_page(ROOT, css + """<main class="wrap">
              <section id="myLessons"><button id="studentReaderOpen">Reader</button></section>
              <section id="teacher"><div id="dashboard"></div></section>
              <button id="sevenBeatitudesNav">Community</button>
              <!-- STUDIO_INCLUDE:frontend/pages/seven-beatitudes.html --></main>""")
            js = ROOT / 'frontend/js'
            transport = (js/'booking-and-account.js').read_text()
            parts = ["""let admin=true,student=null,local=false,config={review:false},currentStudioView='sevenBeatitudes';
                      const qaIdentity=()=>admin?'teacher':'student:a';
                      document.getElementById('sevenBeatitudes').classList.remove('hidden');
                      const view=()=>{};""",
                     transport[transport.index('async function studioJsonRequest('):transport.index('function renderDur(')]]
            parts.extend((js / (name+'.js')).read_text() for name in
                         ['ui-controls', 'studio-dates', 'studio-browser', 'studio-autosave', 'study-notices',
                          'journal-tools', 'journal-audio', 'journal-music', 'workspace-ui', 'diary-topics', 'student-diary'])
            return route.fulfill(content_type='text/html; charset=utf-8',
                                 body=shell+'<script>'+'\n;\n'.join(parts)+'</script>')
        if url.path.startswith('/api/'):
            response = self.client.open(url.path, query_string=url.query, method=req.method,
                                        data=req.post_data_buffer, content_type='application/json')
            return route.fulfill(status=response.status_code, body=response.data, content_type=response.content_type)
        return route.fulfill(status=204)

    def fits(self):
        for w, h in ((1366, 820), (320, 768), (390, 840), (740, 360)):
            self.page.set_viewport_size(dict(width=w, height=h))
            problem = self.dialog.evaluate("""d=>{
                const boxes=[d,...d.querySelectorAll('button, .topic-row, .topic-review, .topic-actions, .topic-mode, .topic-options>summary, .topic-field textarea')];
                const nav=d.querySelector('.topic-navigation');
                if(nav&&new Set([...nav.children].map(e=>e.offsetTop)).size!==1)return ['stacked calendar controls'];
                if(getComputedStyle(d.querySelector('h2')).fontWeight!=='400')return ['heading weight'];
                return boxes.filter(e=>e.getClientRects().length && (e.scrollWidth>e.clientWidth+2 ||
                  (e.matches('button,.topic-mode,.topic-options>summary')&&Math.min(e.offsetHeight,e.offsetWidth)<44))).map(e=>[e.className,e.scrollWidth,e.clientWidth,e.offsetHeight]);
            }""")
            self.assertEqual(problem, [], w)
        self.page.set_viewport_size(dict(width=1366, height=820))

    def test_week_review_move_reuse_and_hidden_on_account_change(self):
        page, dialog = self.page, self.dialog
        self.assertEqual(self.errors, [])
        expect(page.locator('#dashboard button')).to_have_count(0)
        page.evaluate('window.openDiaryTopics()')
        # The month opens first. The week keeps AI drafts, dragging and batch approval.
        expect(dialog.locator('.topic-date')).to_have_count(31)
        expect(dialog.get_by_label('2026-12-23 영어 주제', exact=True)).to_have_value('What did you notice?')
        self.fits()
        dialog.get_by_role('button', name='주간 · AI 추천').click()
        expect(dialog.locator('.topic-row')).to_have_count(7)
        expect(dialog).to_contain_text('게시 예약')
        expect(dialog).to_contain_text('게시 중 · 초안')
        self.fits()
        page.once('dialog', lambda d: d.accept())
        dialog.locator('[data-day="2026-12-23"] .topic-open').drag_to(dialog.locator('[data-day="2026-12-25"]'))
        expect(dialog.locator('[data-day="2026-12-25"]')).to_contain_text('What did you notice?')
        page.set_viewport_size(dict(width=320, height=720))
        dialog.get_by_role('button', name='2026-12-25 초안 날짜 이동').click()
        dialog.get_by_label('이동할 날짜').fill('2026-12-26')
        page.once('dialog', lambda d: d.accept())
        dialog.get_by_role('button', name='날짜 이동', exact=True).click()
        expect(dialog.locator('[data-day="2026-12-26"]')).to_contain_text('What did you notice?')
        dialog.get_by_role('button', name='전체 선택').click()
        dialog.get_by_role('button', name='선택 검토 (2)').click()
        expect(dialog.locator('.topic-review')).to_have_count(2)
        expect(dialog).to_contain_text('공유일기에서 비회원도 볼 수 있어요.')
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM diary_topic_drafts').fetchone()[0], 2)
        self.fits()
        dialog.get_by_role('button', name='2개 승인 · 게시').click()
        expect(dialog.locator('.topic-row')).to_have_count(7)
        self.assertEqual(self.db.execute('SELECT COUNT(*) FROM diary_topic_drafts').fetchone()[0], 0)
        dialog.locator('[data-day="2026-12-27"] .topic-open').click()
        dialog.get_by_label('이전 주제 불러오기').select_option('2026-12-20')
        expect(dialog.get_by_label('영어 일기 주제')).to_have_value('An earlier walk')
        expect(dialog.locator('.topic-duplicate')).to_contain_text('2026-12-20')
        self.fits()
        page.once('dialog', lambda d: d.dismiss())
        page.keyboard.press('Escape')
        expect(dialog.get_by_label('영어 일기 주제')).to_have_value('An earlier walk')
        dialog.get_by_role('button', name='미리보기').click()
        expect(dialog.locator('.topic-review')).to_contain_text('I saw a tree.')
        dialog.get_by_role('button', name='돌아가기').click()
        dialog.get_by_role('button', name='초안 저장').click()
        expect(dialog.locator('[data-day="2026-12-27"]')).to_contain_text('초안')
        page.evaluate("admin=false;student={id:'a'};window.studioSevenBeatitudes.sync();window.openDiaryTopics()")
        expect(dialog).to_be_hidden()
        expect(dialog.locator('.topic-row')).to_have_count(0)
        expect(page.locator('#sevenBeatitudesFilters [data-study-icon=edit]')).to_be_hidden()
        self.assertEqual(self.errors, [])

    def test_favbread_edit_and_ai_without_external_calls(self):
        page, dialog = self.page, self.dialog
        page.locator('#sevenBeatitudesFilters input[type=date]').fill('2026-12-22')
        page.locator('#sevenBeatitudesFilters [data-study-icon=edit]').click()
        expect(dialog.get_by_label('주제 날짜')).to_have_value('2026-12-22')
        dialog.get_by_label('영어 일기 주제').fill('A new day')
        dialog.get_by_role('button', name='미리보기').click()
        dialog.get_by_role('button', name='승인 · 게시').click()
        expect(dialog.locator('[data-day="2026-12-22"] .topic-open')).to_contain_text('A new day')
        expect(page.locator('#sevenBeatitudesTopic')).to_contain_text('A new day')
        dialog.get_by_role('button', name='다음 주').click()
        expect(dialog.locator('.topic-range')).to_contain_text('2026-12-28')
        dialog.get_by_role('button', name='AI 주제 7개 추천').click()
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'test-only'}), patch(
                'studio_diary_topics.recommend_topics',
                return_value=[(f'Sample {i}', '힌트', 'An example.') for i in range(7)]):
            dialog.get_by_role('button', name='7일치 생성').click()
            expect(dialog.locator('.topic-move')).to_have_count(7)
        expect(dialog).to_contain_text('Sample 6')
        self.assertEqual(self.errors, [])

    def test_reflection_template_draft_review_and_reuse(self):
        page, dialog = self.page, self.dialog
        page.locator('#sevenBeatitudesFilters input[type=date]').fill('2026-12-22')
        expect(page.locator('#sevenBeatitudesTopic')).to_contain_text('A kind word')
        page.evaluate("window.openDiaryTopics('2026-12-22')")
        mode = dialog.get_by_role('checkbox', name='묵상형')
        template = dialog.get_by_role('button', name='A Letter of Joy 불러오기')
        question = dialog.get_by_label('영어 일기 주제')
        expect(template).to_be_hidden()
        mode.check()
        dialog.get_by_role('button', name='초안 저장').click()
        expect(dialog.get_by_label('묵상 제목')).to_be_focused()
        page.once('dialog', lambda d: d.dismiss())
        template.click()
        expect(question).to_have_value('A second thought')
        page.once('dialog', lambda d: d.accept())
        template.click()
        expect(question).to_have_value('If you wrote a letter about today, what feeling would come through?')
        expect(dialog.get_by_label('출처', exact=True)).to_have_value('Philippians 4:4 · NLT')
        dialog.locator('.topic-options').get_by_text('한국어 번역').click()
        expect(dialog.get_by_text('첫 문장 힌트', exact=True)).to_have_count(0)
        dialog.get_by_label('추가 질문', exact=True).fill('Which moment do you remember?')
        self.fits()
        dialog.get_by_role('button', name='초안 저장').click()
        today = dialog.locator('[data-day="2026-12-22"] .topic-open')
        expect(today).to_contain_text('A Letter of Joy')
        expect(page.locator('#sevenBeatitudesTopic')).to_contain_text('A kind word')
        today.click()
        expect(mode).to_be_checked()
        expect(dialog.get_by_label('추가 질문', exact=True)).to_have_value('Which moment do you remember?')
        dialog.get_by_role('button', name='미리보기').click()
        expect(dialog.locator('.topic-review')).to_contain_text('A Letter of Joy')
        expect(dialog.locator('.topic-scope')).to_contain_text('로그인한 회원')
        dialog.get_by_role('button', name='한국어').click()
        dialog.get_by_text('One More Thought', exact=True).click()
        expect(dialog.locator('.topic-review')).not_to_contain_text('첫 문장 힌트')
        expect(dialog.get_by_text('오늘 하루 중 어떤 순간을 하나님께 들려드리고 싶나요?')).to_be_visible()
        expect(dialog.get_by_text('Which moment do you remember?')).to_be_visible()
        practice = dialog.get_by_label('영어 일기 미리보기')
        practice.fill('My reflection sample')
        dialog.locator('.today-journal-free').click()
        expect(practice).to_have_value('')
        expect(dialog.locator('.diary-topic-box')).to_have_js_property('open',False)
        practice.fill('Private test writing')
        dialog.locator('.today-journal-topic').click()
        expect(practice).to_have_value('My reflection sample')
        expect(dialog.locator('.diary-topic-box')).to_have_js_property('open',True)
        self.fits()
        dialog.get_by_role('button', name='승인 · 게시').click()
        expect(dialog.locator('[data-day="2026-12-22"]')).to_contain_text('게시 중')
        expect(page.locator('#sevenBeatitudesTopic')).not_to_contain_text('A Letter of Joy')
        expect(page.locator('#sevenBeatitudesFeed')).not_to_contain_text('Paul was in chains')
        dialog.locator('[data-day="2026-12-27"] .topic-open').click()
        dialog.get_by_label('이전 주제 불러오기').select_option('2026-12-22')
        expect(mode).to_be_checked()
        expect(dialog.get_by_label('묵상 제목')).to_have_value('A Letter of Joy')
        expect(dialog.get_by_label('추가 질문', exact=True)).to_have_value('Which moment do you remember?')
        page.once('dialog', lambda d: d.accept())
        mode.uncheck()
        dialog.get_by_role('button', name='초안 저장').click()
        dialog.locator('[data-day="2026-12-27"] .topic-open').click()
        expect(mode).not_to_be_checked()
        expect(question).to_have_value('If you wrote a letter about today, what feeling would come through?')
        self.assertEqual(self.errors, [])
