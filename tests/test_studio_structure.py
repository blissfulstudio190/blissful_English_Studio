import re
from studio_sources import learning_tools_source, student_diary_source
"""Verify page composition and extracted helpers without production data."""
import unittest
from studio_page import ROOT, load_studio_page, INCLUDE
from studio_security import password_hash, password_matches, validate_username
from studio_learning_rules import default_lesson_note_title, garden_growth_state
from studio_markup import clean_rich
from studio_documents import teacher_reader_document

class StudioStructure(unittest.TestCase):
    def test_style_files_stay_small_and_are_all_loaded_once(self):
        """One file per screen or feature, so two changes rarely meet in the same file."""
        folder = ROOT / 'frontend/styles'
        listed = re.findall(r'STUDIO_INCLUDE:frontend/styles/([^ ]+)', (ROOT / 'static/index.html').read_text(encoding='utf-8'))
        self.assertEqual(len(listed), len(set(listed)))
        self.assertEqual(set(listed), {path.name for path in folder.iterdir()})
        for name in listed:
            self.assertLess((folder / name).stat().st_size, 80_000, name)

    def test_obvious_labels_are_said_once_in_one_language(self):
        """닫기, not 닫기 · Close (owner decision, December 30, 2026)."""
        pairs=(('닫기','Close'),('공유','Share'),('수정','Edit'),('수정','Save changes'),('수정 저장','Save'),
            ('저장','Save'),('삭제','Delete'),('취소','Cancel'),('등록','Publish post'),('글쓰기','Publish post'),
            ('보내기','Send'),('작성','Write'),('제목','Title'),('내용','Post'),('분류','Category'),
            ('내 노트','My Notes'),('학생 노트','Student Notes'),('수업 일지','Lesson notes'),
            ('비공개 메모','Private note'),('노쇼','Mark No show'),('읽어주기','Read Aloud'),('듣기','Listening'),
            ('굵게','Bold'),('기울임','Italic'),('밑줄','Underline'),('전체','All months'),('꽃말','Flower meaning'))
        root=ROOT
        files=[*root.glob('frontend/js/*.js'),*root.glob('frontend/pages/*.html'),root/'static/index.html']
        self.assertGreater(len(files),50)
        doubled=[]
        for ko,en in pairs:
            ko,en=re.escape(ko),re.escape(en)
            double=re.compile(rf'(?:{ko}\s*[·/(]\s*{en}\b|\b{en}\s*[·/(]\s*{ko})')
            doubled+=[(path.name,m[0]) for path in files for m in double.finditer(path.read_text(encoding='utf-8'))]
        self.assertEqual(doubled,[])

    def test_gelasio_is_served_by_the_studio_in_place_of_georgia(self):
        fonts = ROOT / 'static/fonts'
        for name in ('gelasio.woff2', 'gelasio-italic.woff2'):
            self.assertEqual((fonts / name).read_bytes()[:4], b'wOF2')
        self.assertTrue((fonts / 'gelasio-OFL.txt').is_file())
        # Saved journals keep the family name Georgia, so the page maps that name to Gelasio.
        for source in (load_studio_page(), (fonts / 'gelasio.css').read_text(encoding='utf-8')):
            faces = re.findall(r'@font-face\{font-family:Georgia;src:url\(/static/fonts/(gelasio(?:-italic)?)\.woff2\?v=\d+\)', source)
            self.assertEqual(sorted(faces), ['gelasio', 'gelasio-italic'])

    def test_typo_word_list_matches_its_content_hash_and_holds_everyday_english(self):
        from hashlib import sha256
        script = (ROOT / 'frontend/js/typo-marks.js').read_text(encoding='utf-8')
        name = re.search(r"'/static/spelling/(en-([0-9a-f]{12})\.txt)'", script)
        self.assertEqual([p.name for p in (ROOT / 'static/spelling').glob('en-*.txt')], [name[1]])
        body = (ROOT / 'static/spelling' / name[1]).read_bytes()
        self.assertEqual(sha256(body).hexdigest()[:12], name[2])
        words, previous = set(), ''
        for line in body.decode('utf-8').split('\n'):
            previous = previous[:int(line[0], 36)] + line[1:]
            words.add(previous)
        self.assertLessEqual({'persevere', 'perseverance', 'colour', 'color', "don't", 'studied', 'English', 'Monday'}, words)
        self.assertFalse({'preservere', 'preserverance', 'recieved', 'goed', 'english'} & words)
        self.assertTrue((ROOT / 'static/spelling/LICENSE.txt').is_file())

    def test_gowun_dodum_is_served_by_the_studio_with_every_character(self):
        fonts = ROOT / 'static/fonts'
        css = (fonts / 'gowun-dodum.css').read_text(encoding='utf-8')
        faces = re.findall(r'src:url\("/static/fonts/([\w.-]+)"\) format\("woff2"\);unicode-range:([^}]+)}', css)
        self.assertEqual(css.count('@font-face'), len(faces))
        self.assertEqual({name for name, _ in faces}, {path.name for path in fonts.glob('gowun-dodum-*.woff2')})
        covered = set()
        for name, ranges in faces:
            self.assertEqual((fonts / name).read_bytes()[:4], b'wOF2')
            for part in ranges.split(','):
                first, _, last = part[2:].partition('-')
                codes = set(range(int(first, 16), int(last or first, 16) + 1))
                self.assertFalse(covered & codes)
                covered |= codes
        self.assertLessEqual(set(range(0xAC00, 0xD7A4)) | set(range(0x20, 0x7F)), covered)
        self.assertTrue((fonts / 'gowun-dodum-OFL.txt').is_file())
        link = '<link rel="stylesheet" href="/static/fonts/gowun-dodum.css">'
        for path in ('static/index.html', 'static/service-worker.js', 'templates/instructor.html', 'studio_review_pages.py'):
            source = (ROOT / path).read_text(encoding='utf-8')
            self.assertEqual(source.count(link), 1, path)
            self.assertNotIn('family=Gowun+Dodum', source, path)

    def test_contextual_action_copy_keeps_distinct_controls_and_policy_details(self):
        pages=ROOT/'frontend/pages'
        booking=(pages/'student-booking.html').read_text(encoding='utf-8')
        logic=(ROOT/'frontend/js/booking-and-account.js').read_text(encoding='utf-8')
        self.assertIn('id="slotWatchTitle" data-action-icon="bell">빈자리 알림</h3>',booking)
        self.assertIn('id="slotWatchToggle" type="button" aria-pressed="false">알림신청</button>',booking)
        self.assertIn("slotWatchMode?'일반 예약':'알림신청'",logic)
        self.assertNotIn('예약이 찬 시간에 빈자리가 생기면 알려 드려요.',logic)
        self.assertIn('자동 예약되지 않아요.',booking)
        self.assertIn('id="slotWatchSave" type="button" disabled>저장</button>',booking)
        self.assertIn('id="slotWatchRemove" type="button" hidden>알림 취소</button>',booking)
        notebook=(pages/'student-learning.html').read_text(encoding='utf-8')
        self.assertIn('id="scrapAdd" aria-label="스크랩에 추가"',notebook)
        self.assertEqual(notebook.count('data-notebook-label="scrap">스크랩'),2)
        self.assertNotIn('data-action-icon="bookmark">스크랩',notebook)
        tools=learning_tools_source()
        reader=(ROOT/'frontend/js/teacher-reader.js').read_text(encoding='utf-8')
        controls=(ROOT/'frontend/js/ui-controls.js').read_text(encoding='utf-8')
        self.assertIn("function notebookGlyph(kind)",controls)
        self.assertIn("add('scrap',openScrapSaveDialog",tools)
        self.assertIn("notebookAction($('#scrapAdd'),'scrap','스크랩에 추가',true)",tools)
        self.assertIn("notebookAction(control,'scrap',saved?'스크랩 완료':'스크랩'",tools)
        self.assertIn("renderPostScrap(control,true)",tools)
        self.assertNotIn("studyIcon(control,'bookmark','스크랩 완료')",tools)
        self.assertIn("[bookmarkButton,'bookmark']",reader)
        reader_page=(pages/'teacher-reader.html').read_text(encoding='utf-8')
        self.assertIn('id="readerSelectionScrap" aria-label="스크랩에 추가"',reader_page)
        self.assertIn("saveScrap.onclick=()=>saveSelection(openScrapSaveDialog)",reader)
        self.assertNotIn("button('스크랩','secondary'",tools+reader)
        self.assertNotIn('>표현 저장하기</button>',notebook)
        checkout=(pages/'checkout.html').read_text(encoding='utf-8')
        for message in ('발행일 다음 날 오전 10시', '10만 원 이상은 미신청 시 자진발급',
                        '페이싱크 및 발급대행사 팝빌을 통해 국세청에 전송', '중복 입금하지 마세요',
                        '실제 결제금액 ÷ 구매 횟수 × 사용 횟수', '48시간', '25분 수강권 반환 없음',
                        '0.5회 반환', '관련 법령상 더 유리한 기준 우선 적용', '환불규정</a>에 동의합니다'):
            self.assertIn(message,checkout)
        profile=(pages/'student-profile.html').read_text(encoding='utf-8')
        for message in ('정산 및 법적 의무', '탈퇴는 되돌릴 수 없습니다',
                        '최대 1년간 보관합니다', '수업 담당자만 열람할 수 있습니다',
                        '사유 답변은 거부할 수 있습니다', '회원탈퇴에 동의합니다'):
            self.assertIn(message,profile)
        self.assertIn('id="withdrawSubmit"',profile)
        self.assertNotIn('name="withdraw_detail"',profile)
        privacy=(ROOT/'policies/privacy.txt').read_text(encoding='utf-8')
        self.assertIn('탈퇴 시 별도로 동의한 경우에만',privacy)
        self.assertIn('정원의 기본 설정은 ‘전체 공개’이며',privacy)
        self.assertIn('새 일기의 공개 범위는 ‘전체 공개’가 기본으로 선택되어 있으며',privacy)
        management=(pages/'student-management.html').read_text(encoding='utf-8')
        self.assertIn('보관에 동의한 이름만 최대 1년간 보관합니다.',management)

    def test_garden_paintings_leave_clear_edges_and_cover_their_joints(self):
        """Detect atlas bleed and detached flower heads before a repaint ships."""
        from PIL import Image
        folder = ROOT / 'static/garden'

        def check(name, columns, rows, joints):
            with Image.open(folder / (name + '.webp')) as sheet:
                size = sheet.width // columns
                self.assertEqual(sheet.size, (columns * size, rows * size), name)
                alpha = sheet.getchannel('A')
                for i, joint in enumerate(joints):
                    with self.subTest(sheet=name, cell=i):
                        x, y = i % columns * size, i // columns * size
                        box = alpha.crop((x, y, x + size, y + size)).getbbox()
                        self.assertIsNotNone(box)
                        left, top, right, bottom = box
                        self.assertGreaterEqual(min(left, top, size - right, size - bottom), 2)
                        if joint:
                            u, v = x + round(size * joint[0]), y + round(size * joint[1])
                            self.assertGreater(alpha.crop((u - 2, v - 2, u + 3, v + 3)).getextrema()[1], 100)

        leaf, bud, cup = (.122, .908), (.5, .89), (.5, .865)
        check('leaves', 6, 6, [leaf] * 36)
        check('buds', 6, 5, [bud] * 30)
        check('kernels', 6, 6, [None] * 31)
        check('fruit', 4, 3, [(.5, .07)] * 12)
        check('seeds', 6, 3, [(.5, .9)] * 18)
        faces = [(.5, .35 if i in (0, 10) else .71 if i == 9 else .76) for i in range(30)]
        check('flowers', 6, 5, faces)
        for i, face in enumerate(faces):
            check(f'species-{i}', 12, 1, [leaf] * 5 + [cup, face, cup, cup, cup, bud, None])

    def test_every_greenhouse_background_is_painted(self):
        import json
        art=ROOT/'static/garden'
        look=json.loads((ROOT/'frontend/shared/greenhouse-look.json').read_text(encoding='utf-8'));skies=look['sky']
        # The drawing code, the choices and the painted sheet name the same pots in the same order.
        from PIL import Image
        drawn=re.search(r"const potDesigns=\[(.*?)\]",(ROOT/'frontend/js/garden-art.js').read_text(encoding='utf-8'))[1]
        self.assertEqual([key for key,_ in look['pot']],re.findall(r"'(\w+)'",drawn))
        for name,part in (('greenhouse-pot-designs','pot'),('greenhouse-pick-sky','sky'),('greenhouse-pick-room','room')):
            with Image.open(art/(name+'.webp')) as sheet:self.assertEqual(sheet.width/len(look[part]),dict(pot=320,sky=240,room=240)[part])
        self.assertEqual((len({k for k,_ in skies}),len({name for _,name in skies})),(len(skies),len(skies)))
        self.assertTrue((art/'greenhouse-pick-sky.webp').is_file())
        # The usual sky comes first, and its one gradient is the same on the card and in the feed.
        self.assertEqual(skies[0],['soft','기본'])
        for part in ('js/greenhouse-scene.js','styles/member-settings.html'):
            self.assertEqual((ROOT/'frontend'/part).read_text(encoding='utf-8').count('linear-gradient(#bcd9ed,#e6f1f4 68%)'),1,part)
        for key,_ in skies:
            name={'dawn-1':'dawn','rain-1':'rain','rainbow-1':'rainbow'}.get(key,key)
            self.assertTrue(key in ('soft','auto','weather','writing') or (art/f'greenhouse-sky-{name}.webp').is_file(),name)

    def test_treedays_material_catalog_has_only_painted_frame_free_choices(self):
        import json
        from PIL import Image
        from studio_garden_care import LOOKS
        art=ROOT/'static/garden'
        look=json.loads((ROOT/'frontend/shared/greenhouse-look.json').read_text(encoding='utf-8'))
        self.assertNotIn('frame',LOOKS)
        self.assertEqual(look['bench'][0][0],'room')
        self.assertEqual(look['shelf'][0][0],'none')
        self.assertEqual(look['lamp'][0][0],'auto')
        for part,count in (('bench',38),('shelf',9),('lamp',18)):
            self.assertEqual(len(look[part]),count+1)
            with Image.open(art/f'greenhouse-pick-{part}.webp') as sheet:
                self.assertEqual(sheet.size,(96*count,64))
            for key,_ in look[part][1:]:
                if key=='none':continue
                name=part if key in ('oak' if part=='shelf' else 'green' if part=='lamp' else '',) else part+'-'+key
                self.assertTrue((art/f'greenhouse-{name}.webp').is_file(),name)
                if part=='bench':
                    self.assertTrue((art/f'greenhouse-{name}-wide.webp').is_file(),name)

    def test_pass_catalog_renders_the_checkout_and_every_public_offer(self):
        import json
        from studio_pass_catalog import BUNDLE_PRICES, BUNDLE_EXPIRY_WEEKS, GRANT_EXPIRY_WEEKS
        from studio_public_home import home_assets
        page=load_studio_page()
        data=json.loads(re.search(r'<script type="application/json" id="studioPassCatalog">(.*?)</script>',page,re.S)[1])
        self.assertEqual(data['trialPrice'], BUNDLE_PRICES[50,1])
        self.assertEqual({int(n):w for n,w in data['grantExpiryWeeks'].items()}, GRANT_EXPIRY_WEEKS)
        self.assertEqual(data['bundleExpiryWeeks'],{'1':3,'4':6,'8':10})
        for n in (25,50,100):
            for q,weeks in BUNDLE_EXPIRY_WEEKS.items():
                self.assertEqual(data['bundlePrices'][str(n)][str(q)],BUNDLE_PRICES[n,q])
                self.assertIn(f'{q}회권 {weeks}주',page)
            self.assertIn(f'<td>{n}분</td><td>{BUNDLE_PRICES[n,4]:,}원</td><td>{BUNDLE_PRICES[n,8]:,}원</td>',page)
        for n,q,total in ((25,1,30000),(25,3,90000),(25,4,100000),(25,7,175000),(25,8,192000),(25,9,217000),(50,1,50000),(50,3,150000),(50,4,190000),(50,5,238000),(50,7,334000),(50,8,370000),(50,9,418000),(50,12,562000),(100,1,95000),(100,4,360000),(100,5,450000),(100,8,700000),(100,9,790000)):
            self.assertEqual(data['singlePrices'][str(n)][str(q)],total)
        self.assertNotIn('13',data['singlePrices']['50'])
        self.assertIn('1~4회 6주, 5~8회 10주, 9~12회 14주',page)
        from studio_pass_catalog import SINGLE_PRICES, is_single_sale, is_trial
        analytics=(ROOT/'frontend/analytics/shared.js').read_text(encoding='utf-8')
        listed=json.loads(re.search(r'GA_SINGLE_PRICES=(\{.*?\});',analytics)[1].replace("'",'"'))
        self.assertEqual(listed,{f'{n}:{q}':won for (n,q),won in SINGLE_PRICES.items()})
        # Every current one-pass price is on the permanent list and never reads as a trial.
        for n in (25,50,100):
            self.assertTrue(is_single_sale(n,1,SINGLE_PRICES[n,1]))
        self.assertTrue(is_trial(50,1,BUNDLE_PRICES[50,1]))
        self.assertFalse(is_trial(50,1,SINGLE_PRICES[50,1]))
        self.assertIn('<td>50분</td><td>50,000원</td><td>+48,000원</td>',page)
        self.assertIn('정규 4회권은 6주, 8회권은 10주',page)
        self.assertIn('₩24,000',str(home_assets()))
        self.assertNotIn('{{pass:',str(home_assets()))

    def test_largest_purchase_fits_an_automatic_invoice(self):
        import studio_order_items as order_items
        from studio_card_invoices import _invoice_item
        from studio_pass_catalog import SINGLE_LIMIT
        from studio_payssam_browser import MAX_AMOUNT
        items=order_items.requested([dict(duration=n,quantity=SINGLE_LIMIT) for n in (25,50,100)])
        self.assertLessEqual(sum(i['amount'] for i in items),MAX_AMOUNT)
        self.assertLessEqual(len(_invoice_item(25,12,1,code='A'*12,items=items)),100)

    def test_browser_operations_have_one_implementation(self):
        page=load_studio_page()
        for token in ('navigator.clipboard.writeText(', 'function prepareAvatar(', 'function smsPhoneKey(',
                      'function downloadStudioBlob(', 'function bindStudioDropdown(',
                      'function seoulDayKey(', 'function studentDateLabel(', 'function seoulTimestamp(',
                      'function studioTimestampMillis(', 'function seoulDateTimeLabel(',
                      'function seoulLessonMillis(', 'function lessonHasEnded(', 'function isConfirmedLesson(',
                      'function isUpcomingLesson(', 'function isCompletedLesson(', 'function compareLessonStart(',
                      "api('admin/records')", 'function collectPostMedia(',
                      'function studioMonthGrid(', 'function renderBookingMonth(', 'function setStudioCalendarDay(',
                      'function newTabLink(', "target='_blank'", "rel='noopener noreferrer'",
                      "of '일월화수목금토'"):
            self.assertEqual(page.count(token),1,token)
        self.assertIn('bindStudioDropdown(settings,panel,{dock})',page)
        self.assertIn('copyBankValue(order.amount,copyStatus)',page)
        self.assertIn('prepareAvatar(f.elements.photo.files[0],{quality:.82})',page)
        self.assertEqual(page.count('StudioAutosave.createQueue('),4)
        for component in ('student-diary','student-notes','lesson-note-autosave','study-source'):
            js=(ROOT/'frontend/js'/f'{component}.js').read_text(encoding='utf-8')
            self.assertEqual(js.count('StudioAutosave.createQueue('),1,component)
        self.assertEqual(page.count('function openPdfSticky('),1)
        self.assertNotIn('function dockPdfNote(',page)

    def test_learning_material_empty_and_mistakes_navigation(self):
        page=(ROOT/'frontend/pages/student-learning.html').read_text()
        notes=page[page.index('id="notebookNavigation"'):page.index('id="scrapCard"')]
        self.assertEqual(page.count('id="myMistakesOpen"'),1)
        self.assertIn('id="myMistakesOpen"',notes)
        self.assertIn('aria-controls="vocabCard"',notes)
        self.assertIn('aria-controls="scrapCard"',notes)
        # Mistakes open on the page like the other three, not in a dialog.
        self.assertIn('aria-controls="mistakesCard"',notes)
        self.assertNotIn('aria-haspopup="dialog"',notes[:notes.index('notes-columns')])
        tools=learning_tools_source()
        self.assertNotIn('선택한 수업 자료가 없어요.',tools)
        self.assertNotIn('새 자료가 등록되면 이곳에서 확인할 수 있어요.',tools)
        self.assertIn("box.dataset.noticeState=kind==='error'?'error':'info'",tools)
        self.assertIn("if(!r){p.replaceChildren();return}",tools)
        tabs=page[page.index('id="myLessonTabs"'):page.index('id="learningGarden"')]
        self.assertIn('id="myLessonTabs"',page[page.index('id="todayLearning"'):page.index('</details>',page.index('id="todayLearning"'))])
        self.assertNotIn('id="todayLearningList"',page)
        self.assertNotIn('id="learningInsights"',page)
        for control in ('journeyTab','speakingSimulationTab'):
            self.assertIn(f'id="{control}" hidden',tabs)
        # My Journal is inserted right after Overview, so Reader stands directly to its right.
        order=['journeyTab','studentReaderOpen','vocabTab','speakingSimulationTab']
        self.assertEqual(sorted(order,key=lambda name:tabs.index('id="'+name+'"')),order)
        self.assertIn('<span data-ko="내 노트">My Notebook</span>',tabs)
        self.assertIn('aria-label="My Notebook"',tabs)
        self.assertIn('<span data-ko="한눈에 보기">Overview</span>',tabs)
        # Lesson notes and materials sit in My Notebook with the other four.
        notebook=page[page.index('id="notebookNavigation"'):page.index('id="notesPanel"')]
        self.assertEqual(re.findall(r'>([^<>]+)</button>',notebook),['노트','단어장','스크랩','오답노트','레슨노트'])
        self.assertIn('id="lessonNotesOpen"',notebook)
        self.assertNotIn('id="learningInboxOpen"',tabs)
        self.assertEqual(len(re.findall(r'<button id="[^"]+"',tabs[:tabs.index('id="speakingSimulationTab"')+40])),4)
        lesson_tabs=page[page.index('id="lessonWorkspaceTabs"'):page.index('id="lessonNotesTabPanel"')]
        self.assertIn('id="lessonNotesSubTab"',lesson_tabs)
        self.assertIn('id="learningInboxOpen"',lesson_tabs)
        journal=student_diary_source()
        self.assertIn("label.textContent=studioJournalLabels.learning",journal)
        self.assertIn('journeyTab.after(entry)',journal)


    def test_non_seo_copy_avoids_age_and_one_to_one_labels(self):
        for path in ('frontend/js/journal-card.js','frontend/js/workspace-and-students.js',
                     'studio_tts_routes.py','preview.html'):
            with self.subTest(path=path):
                content=(ROOT/path).read_text()
                self.assertNotRegex(content,r'성인|정사각형 1:1|1:1 문의|Book a lesson · 1:1')

    def test_homepage_heading_hierarchy_and_compact_guest_actions(self):
        from studio_page import ROOT
        home = (ROOT / 'frontend/pages/home.html').read_text()
        self.assertEqual(home.count('<h1'),1)
        self.assertIn('<h2>영어로 소통하는 즐거움</h2>',home)
        self.assertIn('<h3>50분 체험 수업</h3>',home)
        # Visitors see members' public Greenhouses, never example cards or the sample student.
        learning=home.split('id="homeLearning"',1)[1].split('</section>',1)[0]
        self.assertIn('id="homeGardenList"',learning)
        self.assertNotIn('<h2',learning)
        self.assertNotIn('/explore',home)
        # The real calendar comes before the introduction and its trial offer, with no popup in between.
        # They load later, so they stand below everything they could otherwise push down.
        self.assertLess(home.index('id="guestAccessCard"'),home.index('id="homeLearning"'))
        self.assertLess(home.index('id="homeCalendarTitle"'),home.index('id="guestAccessCard"'))
        self.assertNotIn('<dialog',home)
        self.assertIn('영등포구청역 · 온라인',home)
        self.assertNotIn('방배',home)
        self.assertIn('id="guestTrialOpen" type="button">체험 예약',home)
        self.assertIn('class="link" id="heroRegister"',home)
        for action in ('guestRecover','homePrices','homeFaq'):
            self.assertIn('id="'+action+'"',home)
        about=(ROOT/'frontend/pages/studio-introduction.html').read_text()
        self.assertNotIn('class="about-trial-offer"',about)
        self.assertIn('id="aboutTrialStart"',about)
        from studio_pass_catalog import render_pass_values
        trial=render_pass_values((ROOT/'frontend/pages/trial.html').read_text())
        self.assertIn('회원·비회원 모두 구매 가능',trial)
        self.assertIn('정규 수강권 충전 전 휴대폰 번호당 1회 구매',trial)
        self.assertIn('결제일로부터 3주간 유효',trial)
        shell = (ROOT / 'static/index.html').read_text()
        self.assertIn('<a class="studio-skip-link" href="#studioMain">',shell)
        self.assertIn('<main class="wrap" id="studioMain" tabindex="-1">',shell)

    def test_styles_do_not_grow(self):
        """The styles only get smaller (owner request, December 31, 2026). Over a limit, remove what the new rule
        replaces instead of raising the number; after a cleanup, lower it."""
        css=''.join(path.read_text(encoding='utf-8') for path in (ROOT/'frontend/styles').iterdir())
        self.assertLessEqual(len(css.encode('utf-8')),1_364_500)
        self.assertLessEqual(css.count('!important'),3_700)

    def test_no_style_asks_every_element_what_it_holds(self):
        """A bare :has() is checked on each of a long document's 20,000 words: one made Reader open a third slower."""
        for path in (ROOT/'frontend/styles').iterdir():
            self.assertIsNone(re.search(r'(?:^|[{}\s>+~])\*?:has\(',path.read_text(encoding='utf-8')),path.name)

    def test_booking_tabs_have_one_layout_owner(self):
        owners = [path.name for path in (ROOT/'frontend/styles').iterdir()
                  if re.search(r'\.booking-tab-menu[^{}]*\{[^{}]*(?:height:|grid-template-columns:|padding:)',
                               path.read_text(encoding='utf-8'))]
        self.assertEqual(owners, ['page-headings-and-notices.html'])
        self.assertNotIn('class="profile-menu booking-tab-menu"', (ROOT/'frontend/pages/student-booking.html').read_text())

    def test_post_action_rows_have_one_owner(self):
        """Size, gaps and alignment of the buttons under a post are set in one block, by tokens."""
        owners=[path.name for path in (ROOT/'frontend/styles').iterdir()
                if re.search(r'--post-action:|\.post-cut-quick>button[^{}]*\{[^}]*(?:height|font-size|padding)',path.read_text(encoding='utf-8'))]
        self.assertEqual(owners,['toofish.html'])

    def test_media_budget_rejects_excess_work_and_releases_after_error(self):
        from studio_media_budget import WorkBudget
        budget=WorkBudget(1)
        with self.assertRaises(ValueError):
            with budget.lease() as acquired:
                self.assertTrue(acquired)
                with budget.lease() as second:
                    self.assertFalse(second)
                raise ValueError('fixture')
        with budget.lease() as acquired:
            self.assertTrue(acquired)

    def test_reader_and_pending_booking_indexes_support_query_plans(self):
        import sqlite3
        from studio_schema_members import core_tables
        c=sqlite3.connect(':memory:')
        c.row_factory=sqlite3.Row
        try:
            core_tables(c)
            reader=c.execute("EXPLAIN QUERY PLAN SELECT id FROM reader_library WHERE owner=? ORDER BY favorite DESC,accessed DESC",('fixture',)).fetchall()
            self.assertIn('reader_library_owner_order',str([r[3] for r in reader]))
            expiry=c.execute("EXPLAIN QUERY PLAN SELECT id FROM bookings WHERE status='pending' AND expires<=?",(100,)).fetchall()
            self.assertIn('bookings_pending_expiry',str([r[3] for r in expiry]))
        finally:
            c.close()

    def test_rich_formatting_keeps_styles_and_bounds_image_decoding(self):
        import base64
        from io import BytesIO
        from unittest.mock import patch
        from PIL import Image
        from studio_markup import valid_image

        output = BytesIO()
        with Image.new('RGB',(1,1),'white') as pixel:
            pixel.save(output,format='PNG')
        image = '<img src="data:image/png;base64,'+base64.b64encode(output.getvalue()).decode()+'">'
        font = '<font face="Georgia" size="3" color="#abc" style="font-style:italic;margin:8px">A</font>'
        with patch('studio_markup.valid_image', wraps=valid_image) as verify:
            html = clean_rich(font + image * 16)
        self.assertEqual(verify.call_count,6)
        self.assertEqual(html.count('<img '),6)
        self.assertTrue(html.startswith('<font face="Georgia" size="3" color="#abc" style="font-style:italic">A</font>'))

    def test_lesson_note_large_font_sizes_are_sanitized(self):
        for size in (8, 16, 48, 60, 72, 96, 120, 144):
            self.assertIn(f'font-size:{size}px', clean_rich(f'<span style="font-size:{size}px">Lesson</span>'))
        for size in ('7px', '145px', '1000px', '10em', 'calc(100px)', '144px!important'):
            self.assertNotIn('font-size', clean_rich(f'<span style="font-size:{size}">Lesson</span>'))
        self.assertIn('size="7"', clean_rich('<font size="7">Legacy</font>'))

    def test_korean_notification_settings_keep_all_preference_keys(self):
        from collections import Counter
        from studio_notification_state import TEACHER_NOTICE_LABELS, NEW_NOTIFICATION_KINDS
        teacher_labels=TEACHER_NOTICE_LABELS
        channels=('email','push','web')
        expected={kind+'_'+channel for kind in teacher_labels for channel in channels}
        teacher=(ROOT/'frontend/pages/teacher-profile.html').read_text(encoding='utf-8').split('id="teacherQaPrefsForm"',1)[1].split('</form>',1)[0]
        self.assertEqual(Counter(re.findall(r'name="([^"]+)"',teacher)),Counter(expected))
        for label in teacher_labels.values():
            self.assertIn(label,teacher)
        self.assertEqual(teacher.count('class="notice-channel-label"'),30)
        self.assertNotIn('Save preferences',teacher)
        self.assertNotIn('Disconnect this device',teacher)
        student=(ROOT/'frontend/pages/student-profile.html').read_text(encoding='utf-8').split('id="notificationForm"',1)[1].split('</form>',1)[0]
        kinds=('booking_reminder','admin_change_reminder','renewal_reminder')+NEW_NOTIFICATION_KINDS
        self.assertEqual(Counter(re.findall(r'name="([^"]+)"',student)),Counter(kind+'_'+channel for kind in kinds for channel in channels))
        self.assertEqual(student.count('class="notice-channel-label"'),51)
        for channel in ('email','push','web'):
            self.assertIn(f'<input name="student_board_notice_{channel}" type="checkbox" hidden/>',student)
        self.assertIn('name="review_gift_select_notice_web"',student)
        self.assertIn('checked="" disabled="" name="review_gift_select_notice_web"',student)
        self.assertIn('id="notification-preference-matrix"',load_studio_page())

    def test_studio_directions_link_to_named_venue(self):
        about=(ROOT/'frontend/pages/studio-introduction.html').read_text(encoding='utf-8')
        self.assertIn('서울 영등포구 당산로32길 9 316호',about)
        self.assertIn('href="https://naver.me/56XsntXd" target="_blank" rel="noopener noreferrer"',about)
        self.assertNotIn('드림캐쳐스 영등포구청역 공유오피스 내',about)
        self.assertNotIn('방배',about)
        self.assertIn('Google Meet',about)

    def test_pass_domain_owns_validity_and_allocations(self):
        import ast
        import sqlite3
        from unittest.mock import patch
        import studio_passes as passes
        names={'expiry_at','issued_pass_validity','pass_booking_allocations','pass_lesson_start',
               'pass_linked_lessons','pass_window','refresh_pass_windows','lesson_end','usable_orders',
               'allocations_valid','debit_pass','refund_pass','active_pass_bookings'}
        sources = [ROOT/'app.py', *ROOT.glob('studio_*.py')]
        definitions = {}
        imported = set()
        for path in sources:
            for node in ast.walk(ast.parse(path.read_text())):
                if isinstance(node, ast.FunctionDef) and node.name in names:
                    definitions.setdefault(node.name, []).append(path.stem)
                if isinstance(node, ast.ImportFrom) and node.module == 'studio_passes':
                    imported.update(a.name for a in node.names)
        self.assertEqual(definitions, {name: ['studio_passes'] for name in names})
        self.assertTrue(names.issubset(imported))
        self.assertEqual(passes.issued_pass_validity(25,100000,4),(None,6))
        self.assertEqual(passes.issued_pass_validity(100,700000,8),(None,10))
        self.assertEqual(passes.issued_pass_validity(50,0,2),(None,6))
        self.assertEqual(passes.issued_pass_validity(50,24000,1,issued=1000),(1000+21*86400,None))
        conn=sqlite3.connect(':memory:')
        conn.row_factory=sqlite3.Row
        try:
            conn.executescript("""
                CREATE TABLE pass_orders(id TEXT PRIMARY KEY,student_id TEXT,duration INTEGER,
                    remaining REAL,quantity INTEGER,amount INTEGER,status TEXT,created REAL,
                    validity_weeks INTEGER,validity_start_at REAL,expires_at REAL,validity_deadline REAL);
                CREATE TABLE bookings(id TEXT,student_id TEXT,status TEXT,date TEXT,start TEXT,
                    duration INTEGER,pass_order TEXT,pass_allocations TEXT,end TEXT);
                INSERT INTO pass_orders VALUES('a','owner',25,0.5,4,100000,'paid',1,6,NULL,NULL,NULL);
                INSERT INTO pass_orders VALUES('b','owner',25,0.5,4,100000,'paid',2,6,NULL,NULL,NULL);
            """)
            start=passes.pass_lesson_start('2030-01-01','12:00')
            with patch.object(passes.time,'time',return_value=start-86400):
                conn.execute('BEGIN')
                allocation=passes.debit_pass(conn,'owner',25,'paid',start+1500)
                self.assertEqual(allocation,[['a',0.5],['b',0.5]])
                orders=list(conn.execute('SELECT * FROM pass_orders ORDER BY id'))
                self.assertTrue(all(r['remaining']==0 for r in orders))
                self.assertTrue(all(r['validity_start_at']==start for r in orders))
                self.assertTrue(all(r['expires_at']==start+42*86400 for r in orders))
                booking={'student_id':'owner','duration':25,'pass_order':'a','pass_allocations':'[["a",0.5],["b",0.5]]'}
                from datetime import datetime
                conn.execute("INSERT INTO bookings VALUES('lesson','owner','paid','2030-01-01','12:00',25,'a',?,'12:25')",
                             (booking['pass_allocations'],))
                for order in orders:
                    active=passes.active_pass_bookings(conn,order,datetime(2030,1,1,12,10))
                    self.assertEqual([r['id'] for r in active],['lesson'])
                    self.assertFalse(list(passes.active_pass_bookings(conn,order,datetime(2030,1,1,12,25))))
                passes.refund_pass(conn,booking,0.5)
                self.assertEqual(conn.execute("SELECT remaining FROM pass_orders WHERE id='a'").fetchone()[0],0.5)
                conn.rollback()
                self.assertEqual([r[0] for r in conn.execute('SELECT remaining FROM pass_orders ORDER BY id')],[0.5,0.5])
                self.assertTrue(all(r[0] is None for r in conn.execute('SELECT validity_start_at FROM pass_orders')))
        finally:
            conn.close()

    def test_study_runtime_inclusion_and_obsolete_reader_css(self):
        page=load_studio_page()
        self.assertEqual(page.count('function makeStudyMini('),1)
        self.assertEqual(page.count('function buildStudyDock('),1)
        self.assertLess(page.index('function makeStudyMini('),page.index('function inlineAssessment('))
        self.assertNotIn('#teacherReaderPage .reader-floating-controls',page)
        self.assertNotIn('#teacherReaderPage .reader-controls-minimized',page)

    def test_core_consolidation_preserves_identity_and_environment(self):
        import ast
        import hashlib
        import itertools
        import sqlite3
        from contextlib import contextmanager
        from types import SimpleNamespace
        nodes = [n for file in ('studio_request_context.py', 'studio_teacher_profile.py')
                 for n in ast.parse((ROOT/file).read_text()).body]
        names=('board_public_id','teacher_identity','in_review_scope','is_live_member_environment','db')
        defs={}
        for name in names:
            found=[n for n in nodes if isinstance(n,ast.FunctionDef) and n.name==name]
            self.assertEqual(len(found),1,name)
            defs[name]=found[0]
        self.assertLess(defs['board_public_id'].lineno,defs['db'].lineno)
        namespace={'hashlib':hashlib,'sqlite3':sqlite3,'contextmanager':contextmanager,
                   'english_display_name':lambda *args: '',
                   'has_request_context':lambda: False,'session':{},
                   'review_request':lambda: False,'settings':SimpleNamespace(DB=':memory:', REVIEW_DB=':memory:')}
        exec(compile(ast.Module(body=[defs[n] for n in names],type_ignores=[]),'app.py','exec'),namespace)
        identity=namespace['board_public_id']
        for value in (None,'',' ','student-123','한글'):
            expected='member-'+hashlib.sha256(('blissful-board-public:'+value).encode()).hexdigest()[:12] if value else 'teacher'
            self.assertEqual(identity(value),expected)
            with namespace['db']() as conn:
                self.assertEqual(conn.execute('SELECT board_public_id(?)',(value,)).fetchone()[0],expected)
        registrations=[n for n in ast.walk(defs['db']) if isinstance(n,ast.Call)
                       and isinstance(n.func,ast.Attribute) and n.func.attr=='create_function'
                       and n.args and isinstance(n.args[0],ast.Constant) and n.args[0].value=='board_public_id']
        self.assertEqual(len(registrations),1)
        self.assertEqual(registrations[0].args[2].id,'board_public_id')
        with namespace['db']() as conn:
            conn.execute('CREATE TABLE teacher_identity(id INTEGER PRIMARY KEY, username TEXT, avatar TEXT)')
            self.assertEqual(namespace['teacher_identity'](conn),{'username':'Blissful','avatar':None})
            conn.execute("INSERT INTO teacher_identity VALUES(1,'Teacher','avatar')")
            self.assertEqual(namespace['teacher_identity'](conn),{'username':'Teacher','avatar':'avatar'})
        for public,staging,review_mode,review,scope in itertools.product((False,True),repeat=5):
            namespace.update(settings=SimpleNamespace(PUBLIC=public, STAGING=staging, REVIEW_MODE=review_mode),
                             review_request=lambda: review,session={'review_scope':scope})
            self.assertEqual(namespace['is_live_member_environment'](),
                             public and not (staging or review_mode or review or scope))

    def test_shared_analytics_and_review_typography(self):
        import ast
        from pathlib import Path
        trees = [ast.parse((ROOT/file).read_text()) for file in ('studio_analytics.py','studio_review_pages.py')]
        names={'GA_SOURCE','GA_SHARED_JS','GA_CLIENT_JS','GA_FRAME_JS','REVIEW_TYPOGRAPHY'}
        assignments=[n for tree in trees for n in tree.body if isinstance(n,ast.Assign)
                     and len(n.targets)==1 and isinstance(n.targets[0],ast.Name) and n.targets[0].id in names]
        self.assertEqual({n.targets[0].id for n in assignments},names)
        namespace={'Path':Path,'__file__':str(ROOT/'studio_analytics.py')}
        exec(compile(ast.Module(body=assignments,type_ignores=[]),'app.py','exec'),namespace)
        for name in ('GA_CLIENT_JS','GA_FRAME_JS'):
            script=namespace[name]
            self.assertEqual(script.count(namespace['GA_SHARED_JS']),1)
            for symbol in ('const GA_VIEWS=','const GA_TOPICS=','function gaClean(','function gaChannel('):
                self.assertEqual(script.count(symbol),1)
        self.assertIn("window.parent!==window",namespace['GA_CLIENT_JS'])
        self.assertIn("blissful-ga-ready",namespace['GA_FRAME_JS'])
        # Exercise real client JS against a minimal offline browser harness; no GA requests.
        import subprocess, json
        result=subprocess.run(['node',str(ROOT/'tests/analytics-internal.test.mjs')],
                              input=json.dumps({'client':namespace['GA_CLIENT_JS'],'frame':namespace['GA_FRAME_JS']}),text=True,capture_output=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stdout+result.stderr)
        style=namespace['REVIEW_TYPOGRAPHY']
        self.assertIn('id="blissful-unified-typography"',style)
        self.assertNotIn('REVIEW_HTML', (ROOT/'studio_review_pages.py').read_text())
        policy=next(n for tree in trees for n in ast.walk(tree) if isinstance(n,ast.FunctionDef) and n.name=='review_policy')
        self.assertEqual(sum(isinstance(n,ast.Name) and n.id=='REVIEW_TYPOGRAPHY' for n in ast.walk(policy)),1)

    def test_navigation_buttons_do_not_submit_forms(self):
        from html.parser import HTMLParser
        ids={'boardNav','reviewNav','studentNav','profileNav','extraNav','adminCalendarNav'}
        class NavigationButtons(HTMLParser):
            def __init__(self):
                super().__init__()
                self.buttons={}
            def handle_starttag(self,tag,attrs):
                values=dict(attrs)
                if tag=='button' and values.get('id') in ids:
                    self.buttons[values['id']]=values
        parser=NavigationButtons()
        parser.feed(load_studio_page())
        self.assertEqual(set(parser.buttons),ids)
        for values in parser.buttons.values():
            self.assertEqual(values.get('type'),'button')
        self.assertIn('hidden',parser.buttons['studentNav'])
        self.assertIn('hidden',parser.buttons['studentNav'].get('class','').split())

    def test_shared_default_reading_voice_settings(self):
        page=load_studio_page()
        for prefix in ('profile','teacherProfile'):
            for suffix in ('SpeechSettings','SpeechVoice','VoicePreview','VoiceSave','VoiceAudio','VoiceStatus'):
                self.assertEqual(page.count(f'id="{prefix}{suffix}"'),1)
        self.assertIn("Google US English (preferred)",page)
        self.assertIn("Microsoft Natural English (preferred)",page)
        self.assertNotIn("if(defaultReadingVoice()==='device:microsoft')add",page)
        self.assertNotIn('UK English Female/i.test',page)
        self.assertIn("createProfileVoiceSettings('teacherProfile',true)",page)
        self.assertIn("createProfileVoiceSettings('profile',false)",page)
        self.assertIn("api('admin/speech-voice',{voice:choice})",page)
        self.assertIn("teacherSpeechVoice=admin?readingVoicePreference(me.teacher_speech_voice)",page)
        self.assertIn("renderTeacherProfileVoice();loadTeacherQaPrefs()",page)

    def test_emma_default_preserves_existing_reading_voice_preferences(self):
        import sqlite3
        from studio_schema_members import member_profile
        from studio_schema_events import teacher_notifications
        from studio_speech_config import DEFAULT_READING_VOICE, TTS_VOICES
        self.assertEqual(TTS_VOICES[DEFAULT_READING_VOICE], 'en-US-EmmaMultilingualNeural')
        with sqlite3.connect(':memory:') as c:
            c.row_factory=sqlite3.Row
            c.execute("CREATE TABLE students(id TEXT PRIMARY KEY, speech_voice TEXT NOT NULL DEFAULT 'device:google')")
            c.execute("INSERT INTO students VALUES('existing-google','device:google'),('existing-aria','aria'),('existing-emma','female2')")
            c.execute("CREATE TRIGGER students_google_voice_default AFTER INSERT ON students WHEN NEW.speech_voice='female2' BEGIN UPDATE students SET speech_voice='device:google' WHERE id=NEW.id; END")
            c.execute("CREATE TABLE teacher_identity(id INTEGER PRIMARY KEY, username TEXT, speech_voice TEXT NOT NULL DEFAULT 'device:google')")
            c.execute("INSERT INTO teacher_identity VALUES(1,'Blissful','device:google')")
            c.execute("ALTER TABLE students ADD COLUMN username TEXT")
            member_profile(c)
            teacher_notifications(c)
            self.assertEqual(c.execute("SELECT speech_voice FROM teacher_identity WHERE id=1").fetchone()[0], DEFAULT_READING_VOICE)
            c.execute("INSERT INTO students(id) VALUES('new-member')")
            self.assertEqual(c.execute("SELECT speech_voice FROM students WHERE id='new-member'").fetchone()[0], DEFAULT_READING_VOICE)
            c.execute("UPDATE students SET speech_voice='device:microsoft' WHERE id='new-member'")
            c.execute("UPDATE teacher_identity SET speech_voice='device:google' WHERE id=1")
            member_profile(c)
            teacher_notifications(c)
            self.assertEqual(dict(c.execute("SELECT id,speech_voice FROM students").fetchall()),
                             {'existing-google':'device:google','existing-aria':'aria','existing-emma':'female2','new-member':'device:microsoft'})
            self.assertEqual(c.execute("SELECT speech_voice FROM teacher_identity WHERE id=1").fetchone()[0], 'device:google')

    def test_page_fragments_keep_unique_navigation_targets(self):
        from html.parser import HTMLParser
        class SectionIds(HTMLParser):
            def __init__(self):
                super().__init__()
                self.ids=[]
            def handle_starttag(self,tag,attrs):
                ident=dict(attrs).get('id')
                if tag=='section' and ident:
                    self.ids.append(ident)
        template=(ROOT/'static/index.html').read_text(encoding='utf-8')
        paths=[path for path in INCLUDE.findall(template) if path.startswith('frontend/pages/')]
        self.assertGreaterEqual(len(paths),23)
        self.assertNotIn("frontend/pages/cart.html", paths)
        parser=SectionIds()
        parser.feed(load_studio_page())
        for path in paths:
            fragment=SectionIds()
            fragment.feed((ROOT/path).read_text(encoding='utf-8'))
            self.assertTrue(fragment.ids,path)
            self.assertEqual(parser.ids.count(fragment.ids[0]),1,path)

    def test_navigation_single_entry_points(self):
        page=load_studio_page()
        self.assertIn("view('myLessons',false,{learningTab:tab,focusTab:focus});return;",page)
        self.assertIn("view('extras',false,{studentOwner:owner})",page)
        self.assertIn("resetStudentDirectory(!options.studentOwner)",page)
        self.assertIn("selectProfilePane(explicit?tab:navigationPreferences().profile,false)",page)
        self.assertIn("if(owner!==navigationStudent)",page)
        self.assertIn("navigationChoices={learning:'journey',profile:'history'}",page)

    def test_responsive_header_navigation(self):
        page=load_studio_page()
        css=page.split('id="consolidated-compact-ux">',1)[1].split('</style>',1)[0]
        for basis in ('calc((100% - 36px) / 7)', 'calc((100% - 18px) / 4)', 'calc((100% - 12px) / 3)', 'calc((100% - 6px) / 2)'):
            self.assertIn('--studio-nav-item-basis:'+basis,css)
        self.assertIn('flex:1 1 var(--studio-nav-item-basis)!important',css)
        self.assertIn('gap:6px!important;padding:5px 8px!important',css)
        self.assertIn('body:is(.studio-member-nav,.studio-visitor-nav)>header>nav.header-nav',css)
        # Toofish, Favbread and Treedays are tabs of their own, without a 커뮤니티 button around them.
        self.assertNotIn('headerCommunity',page)

    def test_learning_card_alignment(self):
        page=load_studio_page()
        self.assertIn('id="learning-card-alignment"',page)
        self.assertIn('>나의 학습<',page)

    def test_launch_guest_spacing(self):
        page=load_studio_page()
        self.assertIn('id="launch-guest-spacing"',page)
        self.assertIn('id="heroRegister" type="button">회원가입</button>',page)
        self.assertNotIn('hero-login-ko',page.split('id="heroSignIn"',1)[1].split('</a>',1)[0])
        self.assertIn('title.textContent=dayLabel(d);',page)
        self.assertIn('placeholder="예: 일상 영어회화, 비즈니스 영어, 오픽 등"',page)
        self.assertNotIn('data-mobile="book"',page)
        self.assertNotIn('id="mobileNav"',page)
        self.assertIn('id="homeNav"',page)

    def test_toofish_matches_favbread_feed_structure(self):
        page=load_studio_page()
        daily=page.split('id="dailyBeatitudes">',1)[1].split('id="board">',1)[0]
        self.assertIn('<div class="hero"><div class="community-page-heading">',daily)
        self.assertLess(daily.index('Toofish</span>'),daily.index('id="dailyFeed"'))
        self.assertIn('<div class="month"><h2>게시글</h2>',daily)
        self.assertIn("$('#dailyFeed > .month').append(top)",page)
        self.assertIn('id="dailyCount" aria-live="polite" hidden',daily)
        self.assertIn("if(id==='dailyBeatitudes')loadDaily()",page)
        self.assertIn("if(id==='sevenBeatitudes')openCommunityFeed()",page)
        for button_id in ('dailyRefresh','adminBoardRefresh','dailyAdminRefresh','sevenBeatitudesRefresh',
                          'boardRefresh','studentRefresh','studentMaterialsRefresh','upcomingRefresh',
                          'refresh','extraRefresh','accountingRefresh'):
            self.assertNotIn(f'id="{button_id}"',page)
            self.assertNotIn(f"$('#{button_id}').onclick",page)

    def test_about_price_actions_grouped(self):
        page=load_studio_page()
        self.assertIn('id="about-price-action-spacing"',page)
        self.assertIn('<div class="about-price-actions"><button class="secondary" id="aboutTrialStart" type="button">체험 신청</button><button class="primary" id="aboutStart" type="button">회원가입</button></div>',page)

    def test_toofish_brand_uses_single_caption_and_brand_marks(self):
        page = load_studio_page()
        daily = page.split('id="dailyBeatitudes">', 1)[1].split('id="dailyFeed"', 1)[0]
        self.assertIn('<p class="community-intro">영어로 만나는 더 넓은 바다</p>', daily)
        self.assertEqual(page.count('영어로 만나는 더 넓은 바다'), 1)
        self.assertNotIn('일상에 스며드는 영어의 즐거움', page)
        # The three services carry their own brand marks in the menu, on their pages and in the bottom menu.
        self.assertIn('<h1><img class="community-title-icon" src="/static/toofish-logo.svg"', daily)
        for nav, name in (('dailyNav', 'toofish'), ('favbreadNav', 'favbread'), ('neighborsNav', 'treedays')):
            button = page.split(f'id="{nav}"', 1)[1].split('</button>', 1)[0]
            self.assertIn(f'src="/static/{name}-logo.svg"', button)
            self.assertNotIn('<svg', button)
            self.assertNotIn(f'{name}-wordmark', page)
        # The legacy bare marks are still valid assets; navigation now uses the complete logo tiles.
        for name in ('toofish', 'treedays', 'favbread'):
            logo, mark = ((ROOT / f'static/{name}-{kind}.svg').read_text() for kind in ('logo', 'mark'))
            tile = re.search(r'<rect [^>]*fill="(#\w+)"', logo).group(1)
            self.assertNotIn(tile, mark)
            drawing = [part for part in re.findall(r'<(?:path|circle|rect)[^>]*>', logo) if f'fill="{tile}"' not in part]
            self.assertEqual(re.findall(r'<(?:path|circle|rect)[^>]*>', mark), drawing)
        from studio_first_view import member_frame
        frame = member_frame('<header></header>', 'dailyBeatitudes', 'content')
        for name in ('toofish', 'treedays', 'favbread'):
            self.assertIn(f'/static/{name}-logo.svg', frame)
        self.assertNotIn('-mark.svg', frame)
        # All five loaves are orange, in a brown basket (owner request, December 30, 2026).
        basket = (ROOT / 'static/favbread-logo.svg').read_text()
        self.assertEqual((basket.count('stroke="#e08b5f"'), basket.count('stroke="#7a4a26"')), (5, 1))

    def test_community_brand_refresh(self):
        page=load_studio_page()
        for label in ('Toofish','Favbread','영어로 만나는 더 넓은 바다','배움을 나누고 성장을 기록하는 공간','함께한 시간, 마음에 남은 이야기'):
            self.assertIn(label,page)
        self.assertIn('id="community-brand-refresh"',page)
        # Favbread is each member's own page. The shared-journal board is only for the studio.
        self.assertIn('id="favbreadNav"',page)
        self.assertNotIn('id="sevenBeatitudesNav"',page)
        self.assertIn('id="boardNav" type="button" hidden',page)
        self.assertEqual(page.count('Daily Blessing'),1)
        self.assertIn("diary:'Daily Blessing',archive:'7 Days of Beatitudes',community:'Favbread'",page)
        self.assertIn('<span class="header-menu-label" data-studio-journal-label="diary"></span>',page)
        self.assertIn('<option value="journal" data-studio-journal-label="diary"></option>',page)
        self.assertNotIn('my ' + 'blessings',page.lower())
        self.assertIn("'영작 연습':studioJournalLabels.diary",page)
        self.assertIn("journal:studioJournalLabels.diary",page)
        self.assertIn("['journal',studioJournalLabels.diary]",page)
        self.assertIn("studioJournalLabels.diary,studioJournalLabels.learning",page)
        self.assertIn('syncStudioJournalLabels();',page)
        daily=page.split('function dailyPostCard(',1)[1].split('function openDailyPostPopup(',1)[0]
        self.assertNotIn('readAloudButton(',page)
        self.assertIn("if(open&&(p.content?.trim()||p.slides?.some(s=>s.text||s.words?.length)||cover&&p.pdf_cuts?.some(c=>c.text?.trim()))&&(canUseVocabulary()||qaIdentity()==='teacher'))",daily)
        self.assertIn("pdfWords?.addEventListener('pdfpagechange',()=>study.closePractice())", daily)
        self.assertIn('const study=passagePractice(p.title,[body],practice);card.append(study)',daily)
        self.assertIn("slides?.addEventListener('picturechange',()=>study.closePractice())",daily)
        board=page.split('function renderBoardPage(',1)[1].split("$('#boardNav').onclick",1)[0]
        self.assertIn('passagePractice(p.title,[content]',board)
        self.assertIn('reader?.closePractice()',board)
        self.assertIn('openReadAloud(p.title,p.content)',board)
        self.assertIn('studyPracticeControls(lesson,',page)
        self.assertIn('studyPracticeControls(tools,',page)
        self.assertEqual(page.count("function studyPracticeControls("),1)
        self.assertIn("const {launcher,close}=controls",page)
        self.assertNotIn('data-vocab-review=',page)

    def test_composed_page(self):
        source = (ROOT / 'static/index.html').read_text(encoding='utf-8')
        paths = INCLUDE.findall(source)
        self.assertGreater(len(paths), 20)
        self.assertEqual(len(paths), len(set(paths)))
        page = load_studio_page()
        self.assertNotIn('STUDIO_INCLUDE:', page)
        self.assertIn('id="studentForm"', page)
        self.assertIn("fetch('/api/'+path", page)
        self.assertIn("location.origin+'/payment/success'", page)
        self.assertGreater(len(page), len(source))
        from studio_pass_catalog import render_pass_values
        expected=source
        # Independent expansion checks nested reusable markup without substituting
        # the production composer for the test's reference implementation.
        for _ in range(8):
            if not INCLUDE.search(expected): break
            expected=INCLUDE.sub(lambda m: (ROOT / m.group(1)).read_text(encoding='utf-8'), expected)
        self.assertNotIn('STUDIO_INCLUDE:',expected)
        from studio_modules import module_manifest
        self.assertEqual(expected.count('<!-- STUDIO_MODULES -->'), 1)
        expected=expected.replace('<!-- STUDIO_MODULES -->', module_manifest())
        self.assertEqual(page, render_pass_values(expected))
        self.assertNotIn('{{pass:',page)

    def test_policies_have_no_merge_markers(self):
        for path in (ROOT/'policies').glob('*.txt'):
            with self.subTest(path=path.name):
                self.assertNotRegex(path.read_text(encoding='utf-8'), r'(?m)^(<{7}|={7}|>{7})')

    def test_public_growth_stages_match_garden_milestones(self):
        from studio_garden_care import PUBLIC_GROWTH_STAGES
        from studio_garden_routes import GARDEN_MILESTONE_TEXT
        from studio_learning_rules import GARDEN_PLANT_STEPS
        self.assertEqual(PUBLIC_GROWTH_STAGES[0], 0)
        self.assertEqual(tuple(GARDEN_MILESTONE_TEXT), PUBLIC_GROWTH_STAGES[1:] + (GARDEN_PLANT_STEPS,))

    def test_notices_call_the_board_by_its_present_name(self):
        from studio_garden_routes import GARDEN_MILESTONE_TEXT, garden_notice_text
        from studio_notice_feed import member_content_row
        reply = dict(kind='comment_reply_notice', object_id='r', event_key='k', created=1)
        self.assertEqual(member_content_row(reply, set(), None, 'daily:p')['detail'], 'Toofish에서 답글을 확인해 주세요.')
        self.assertEqual(member_content_row(reply, set(), None, 'p')['detail'], '게시판에서 답글을 확인해 주세요.')
        self.assertEqual(garden_notice_text(f'0-{next(iter(GARDEN_MILESTONE_TEXT))}')[1], 'My Learning에서 확인해 보세요.')
        from studio_notice_visibility import CONTENT_NOTIFICATION_TEXT
        self.assertEqual(CONTENT_NOTIFICATION_TEXT['beatitudes_notice'],
                         ('Toofish에 새 글이 등록되었어요', 'Toofish에서 확인해 주세요.'))
        for title, detail in CONTENT_NOTIFICATION_TEXT.values():
            self.assertNotRegex(title + detail, 'Beatitudes|Greenhouse')

    def test_student_message_composer_and_preview_label(self):
        page=load_studio_page()
        composer = page.split('id="profileDirectForm"',1)[1].split('</form>',1)[0]
        self.assertIn('placeholder="메시지 입력"',composer)
        self.assertIn('aria-label="개인 메시지 내역"',page)
        self.assertIn("directConversation('student')",page)
        self.assertIn('direct-date-separator',page)
        self.assertIn("member_only:'회원만 공개'",page)
        self.assertNotIn("Karen만",student_diary_source())
        self.assertIn('id="qaInputLabel">질문하기',page)
        self.assertNotIn('Karen',page)
        self.assertNotIn('선생님',page)
        self.assertNotIn('강사',page)
        for path in ('authentication','student-profile','student-learning','student-booking',
                     'pass-purchase','community-board','studio-introduction','teacher-accounting'):
            content=(ROOT/'frontend/pages'/(path+'.html')).read_text(encoding='utf-8')
            self.assertNotRegex(content,r'학생|\b(?:Teacher|Student)s?\b',path)
        self.assertIn('발급 기관 · Issuer',page)
        self.assertIn('회원 로그인',page)
        self.assertIn("'내 수정본'",page)
        self.assertNotIn('학생 수정본',page)
        self.assertIn("review?'Student Notes':'내 노트'",page)
        self.assertNotIn('teacher approval',page)
        self.assertIn('학생 관리 메뉴',page)
        for path in ('policies/privacy.txt','policies/terms.txt','static/account-deletion.html',
                     'studio_site_content.py','studio_search_pages.py','studio_notification_events.py',
                     'studio_notice_visibility.py','studio_certificates.py'):
            with self.subTest(path=path):
                self.assertNotRegex((ROOT/path).read_text(encoding='utf-8'),r'Karen|강사|선생님|학생')
        for path in ('student-profile.html','student-learning.html','pass-purchase.html'):
            self.assertNotIn('선생님',(ROOT/'frontend/pages'/path).read_text(encoding='utf-8'))
        from studio_notice_visibility import CONTENT_NOTIFICATION_TEXT
        expected = {'direct_message_notice':'새 개인 메시지가 도착했어요',
                    'lesson_reply_notice':'수업 일지 질문에 답변이 도착했어요'}
        for notice, title in expected.items():
            self.assertEqual(title, CONTENT_NOTIFICATION_TEXT[notice][0])
        feed = (ROOT/'studio_notice_feed.py').read_text(encoding='utf-8')
        for notice in expected:
            self.assertIn(f"notice_visibility.CONTENT_NOTIFICATION_TEXT['{notice}'][0]", feed)
        self.assertIn(expected['lesson_reply_notice'], page)
        self.assertNotIn('Karen도', page)
        self.assertNotIn('Karen만 볼 수 있습니다', page)
        self.assertNotIn('Karen이 추천 보상을 승인하면', page)
        self.assertNotIn('예: Karen P', page)
        self.assertNotIn('담당 강사 Karen만', page)
        self.assertNotIn('Karen의 답변이 도착했어요', page)
        self.assertNotIn('class="tiny notebook-privacy"', page)
        self.assertNotIn('학생 본인과 담당 강사만 볼 수 있습니다.', page)
        self.assertIn('<h3>비공개 질문과 답변</h3>', page)
        self.assertNotIn('내 프로필에 저장된 음성 사용', page)
        self.assertNotIn('저장한 표현과 메모는 담당 강사도 확인할 수 있습니다.', page)
        self.assertIn('이 녹음을 수업 담당자에게 공유할까요?', page)
        self.assertIn('공유한 녹음만 수업 담당자가 확인할 수 있습니다.', page)
        self.assertIn('name="retain_name_v1"', page)
        self.assertIn('수업 담당자만 열람할 수 있습니다.', page)
        self.assertIn('아직 메시지가 없습니다.',page)
        self.assertNotIn('form.hidden=!rows.length',page)
        self.assertIn('id="certificatePreview" disabled>미리보기</button>',page)
        self.assertNotIn('>서류 미리보기</button>',page)

    def test_certificate_form_has_no_redundant_explanations(self):
        page=load_studio_page()
        form=page.split('id="profileCertificates"',1)[1].split('</section>',1)[0]
        self.assertNotIn('회사 수강료 지원 신청에 필요한 증빙서류',form)
        self.assertNotIn('certificateHint',page)
        self.assertIn('id="certificateAttendance"',form)
        self.assertIn('id="certificateStatus" role="status"',form)
        self.assertIn('발급 가능한 수강권이 없습니다.',page)
        self.assertIn('본 서류는 출석 여부를 증명하지 않습니다.',page)

    def test_order_lookups_use_the_active_account(self):
        page = load_studio_page()
        self.assertEqual(page.count('function studentPassOrders('), 1)
        self.assertEqual(page.count('function studentOrderById('), 1)
        self.assertNotRegex(page, r'\bpassOrders\.(?:find|filter|some)\(')

    def test_customer_support_uses_one_catalog_and_desk(self):
        import json
        from studio_support import contact_support, CUSTOMER_SUPPORT
        catalog=json.loads((ROOT/'frontend/shared/customer-support.json').read_text())
        page=load_studio_page()
        self.assertEqual(contact_support('안내'), '안내 '+catalog['contact'])
        self.assertEqual(CUSTOMER_SUPPORT,catalog['english'])
        self.assertEqual(page.count('function contactDesk('),1)
        self.assertEqual(page.count('const studioSupport='),1)
        self.assertEqual(set(re.findall('data-support-topic="([^"]+)"',page)),{'history','refund','lesson'})
        self.assertTrue({'history','refund','lesson','payment','booking','invoice'} <= catalog['topics'].keys())
        self.assertNotIn('관리자에게 문의',page)
        self.assertNotIn('강사에게 연락',page)

    def test_bank_payment_confirmation_layout(self):
        page=load_studio_page()
        self.assertNotIn('id="cartBankGuide"',page)
        self.assertNotIn('id="cartNext"',page)
        self.assertNotIn('id="passCartLink"',page)
        self.assertNotIn('<section class="hidden" id="cart">',page)
        self.assertIn('id="checkoutExistingBankOrder" hidden',page)
        self.assertIn('function checkoutPendingBankOrder()',page)
        self.assertIn('passOrdersOwner===student.id?passOrders:[]',page)
        self.assertIn("studentPassOrders().find(o=>o.payment_method==='bank'&&o.status==='bank_pending')",page)
        self.assertNotIn("button('기존 주문 삭제'",page)
        self.assertIn("if(id==='purchaseHistory'){rememberNavigationChoice('profile','history');",page)
        self.assertIn("api('student/bank-order/delete',{id:order.id})",page)
        history=page.split('function renderOrders(',1)[1].split('async function openBankIssueOrder(',1)[0]
        for method in ('deletePendingBankOrder','deleteCardOrder'):
            self.assertIn("button('주문 취소','link',()=>"+method+"(r))",history)
            self.assertEqual(page.count(method+'('),2)  # definition plus one purchase-history action
        self.assertNotIn('기존 주문을 바로 삭제',page)
        self.assertIn('id="bank-received-readable-layout"',page)
        self.assertIn('id="buyBundle" data-action-icon="cart" type="button">구매하기</button>',page)
        self.assertIn('id="checkoutBack" type="button">수강권 변경</button>',page)
        self.assertIn("route==='cart'?'checkout'",page)
        self.assertIn("beginPassCheckout(item)",page)
        self.assertIn("beginPassCheckout({n,q:4,bankTest:true})",page)
        self.assertIn("$('#checkoutBack').onclick=changeCheckoutPass",page)
        self.assertIn('restoreCheckoutSelection(x)',page)
        self.assertIn("if(order?.payment_method==='card'){renderCardOrderReceived(section,card,order);return;}",page)
        self.assertIn("card?'주문하기':",page)
        self.assertNotIn("청구서 받기",page)
        self.assertIn("card_pending:'카드결제 대기'",page)
        self.assertNotIn('카드결제 청구서 대기',page)
        self.assertIn('bank-card-payment-guide',page)
        self.assertNotIn('blissful_English',page,'Public checkout must not expose a personal Kakao ID.')
        self.assertIn("manualContactLink(),' 또는 문자(010-7309-9010)로 주문하신 수강권을 알려 주세요.'",page)
        self.assertIn('청구서가 3~5분 이내에 도착하지 않으면',page)
        self.assertIn("link.dataset.supportTopic='invoice'",page)
        checkout=(ROOT/'frontend/pages/checkout.html').read_text(encoding='utf-8')
        self.assertIn('id="manualCardContact" href="/contact"',checkout)
        self.assertIn('문자 <b>010-7309-9010</b>',checkout)
        self.assertIn('카카오톡이나 문자로 받은 결제선생 청구서에서 결제해 주세요.',checkout)
        self.assertNotIn('계좌이체는 필요하지 않습니다.',checkout)
        self.assertIn('카카오톡이나 문자로 받으신 ',page)
        self.assertIn('if(teacher&&r.invoice_state)',history)
        received=page.split('function renderCardOrderReceived(',1)[1].split('async function deleteCardOrder(',1)[0]
        self.assertNotIn('이미 결제하셨다면 중복 결제하지 마세요.',received)
        self.assertNotIn('계좌이체는 필요하지 않습니다.',received)
        self.assertIn('청구서 발송중',page)
        self.assertNotIn('invoice_state',received)
        self.assertNotIn('invoiceLabel',received)
        self.assertIn('showCardInstructions(instructions)',received)
        self.assertNotIn('청구서 발송 준비 중',page)
        self.assertIn('bank-received-feedback',page)
        self.assertIn('setInterval(pollBankOrderPayment,2000)',page)
        self.assertIn("api('student/bank-order/status?id='+encodeURIComponent(ref.id))",page)
        self.assertIn('makeBankGrowthIndicator()',page)
        self.assertIn('bank-received-top-growth',page)
        self.assertIn("button('입금자명 수정','secondary bank-depositor-action'",page)
        self.assertNotIn("bank-cancel-request",page)
        self.assertIn('appendOrderNavigation(card,{paid})',page)
        self.assertIn("appendOrderNavigation(card,{reorder:cardReorderButton(order,'primary')});",received)
        self.assertIn("cardReorderButton(r,'secondary')",page)
        self.assertIn("api('student/bank-order/cancel-request'",page)
        self.assertNotIn('async function checkBankOrderPayment(order)',page)
        self.assertIn("if(bank&&r.bank_cancel_requested_at)pill.textContent='주문 취소 요청 중'",page)
        self.assertIn("if(bank&&!local&&!r.bank_cancel_requested_at)",page)
        self.assertNotIn('purchase-detail',page)
        self.assertNotIn("button('입금자명 수정','secondary',()=>{rememberBankOrder",page)
        self.assertNotIn('입금 상태 자동 확인 중',page)
        self.assertIn('@keyframes bank-growth-cycle',page)
        self.assertIn('prefers-reduced-motion:reduce',page)
        self.assertIn("await loadPasses();",page)

    def test_compact_student_management_navigation(self):
        page=load_studio_page()
        self.assertEqual(re.findall(r'data-student-tab="([^"]+)"',page),['overview','booking','lessons','payments','learning','other'])
        self.assertIn('id="studentManagementName"',page)
        self.assertIn('id="minimal-student-profile-menu-style"',page)
        self.assertIn("selectStudentManagementTab('manual')",page)
        self.assertIn('class="profile-menu-button" data-student-tab="booking"',page)
        self.assertIn('id="compact-student-management-style"',page)
        purchases=page.split('function renderCompactStudentPurchases(',1)[1].split('function resetStudentDirectory(',1)[0]
        self.assertIn('studioListPage(rows,page,5)',purchases)
        self.assertIn('for(const r of batch.items)',purchases)
        self.assertIn("studioPager(pager,batch,paint,'count')",purchases)
        self.assertIn('renderOrders(detail,[r],true)',page)
        self.assertIn('pageStudentCards(history);pageStudentCards(reservations)',page)
        self.assertIn('aria-expanded',page)
        self.assertIn('adminStudentToolsCard',page)
        self.assertIn('studentManagementOwner!==extraOwner',page)

    def test_paid_one_won_purchase_receipt(self):
        page=load_studio_page()
        renderer=page.split('function renderOrders(',1)[1].split('async function openBankIssueOrder(',1)[0]
        student=renderer.split('if(!teacher){',1)[1].split('return;',1)[0]
        self.assertIn('actions.append(...orderReceiptButtons(r))',student)
        policy=page.split('function orderReceiptButtons(',1)[1].split('let previewOrderId=',1)[0]
        self.assertIn("Number(order.amount)>0&&(['demo','paid'].includes(order.status)",policy)
        self.assertEqual(policy.count('viewOrderReceipt(order.id)'),1)
        self.assertIn("'1원 결제 테스트 수강권 ('+r.duration+'분 × '+r.quantity+'회 · 실제 수업 예약 불가)'",page)
        self.assertIn('id="bankTestDuration"',page)
        self.assertIn('<option value="50">50분 × 4회</option>',page)
        self.assertIn('<option value="100">100분 × 4회</option>',page)
        self.assertIn('실제 1원 결제 확인용',page)
        self.assertIn("if(paid)actions.prepend(...orderReceiptButtons(order))",page)

    def test_pending_cash_receipt_keeps_disabled_status_button(self):
        page=load_studio_page()
        self.assertIn("['queued','submitting','PENDING'].includes(cr.status)",page)
        self.assertIn("button('현금영수증 발급 처리 중','secondary'",page)
        self.assertIn('pending.disabled=true',page)
        self.assertIn("button('현금영수증 보기','secondary'",page)

    def test_cash_receipt_timing_guide(self):
        page=load_studio_page()
        self.assertIn('발행일 다음 날 오전 10시 이후 국세청 처리 결과',page)
        self.assertIn("make('p','tiny',cashReceiptTimingGuide)",page)
        self.assertIn("['waiting_payment','queued','submitting','PENDING'].includes(cr.status)",page)
        self.assertIn('처리 상황에 따라 지연될 수 있습니다.',page)

    def test_existing_paid_test_cash_receipt_dialog_available(self):
        page=load_studio_page()
        self.assertEqual(page.count('function requestTestCashReceipt(order)'),1)
        self.assertIn("()=>requestTestCashReceipt(r)",page)
        self.assertIn("api('student/test-cash-receipt'",page)
        self.assertIn("studioFormDialog('testCashReceiptDialog','testCashReceiptTitle')",page)
        self.assertNotIn('confirm_not_issued:check.checked',page)
        self.assertNotIn('이 결제 건의 현금영수증이 홈택스 또는 페이싱크에서 이미 발급되지 않았음을 확인했습니다.',page)

    def test_receipt_business_and_payment_details(self):
        page = load_studio_page()
        receipt = page.split('function buildOrderReceipt(',1)[1].split('let previewOrderId',1)[0]
        self.assertNotIn('현재 프로필',receipt)
        self.assertIn('config.business',receipt)
        issuer = page.split('function appendReceiptIssuer(',1)[1].split('function appendReceiptVat(',1)[0]
        self.assertIn('사업자등록번호',issuer)
        self.assertIn('appendReceiptIssuer(el,business)',receipt)
        self.assertIn('결제수단',receipt)
        self.assertIn('appendReceiptVat(el,sample?0:r.amount)',receipt)
        self.assertIn('부가세 (10%)',page)
        self.assertIn('위 금액을 정히 영수하였습니다.',receipt)
        self.assertIn('receiptDisplayNumber(r)',receipt)
        self.assertIn('Payment Receipt',receipt)
        shared = page.split('function initReceiptBody(',1)[1].split('function buildOrderReceipt(',1)[0]
        manual = page.split('function buildManualReceipt(',1)[1].split('async function downloadReceiptPDF(',1)[0]
        self.assertIn('initReceiptBody(el,',receipt)
        self.assertIn('initReceiptBody(el,',manual)
        self.assertIn('appendReceiptField(el,label,value)',receipt)
        self.assertIn('appendReceiptField(el,label,value)',manual)
        self.assertIn('/static/top-banner.webp',shared)
        self.assertIn('총 결제금액',shared)
        self.assertIn("'영어 수업 '+orderPasses(r)",receipt)
        self.assertIn('사업장 주소',issuer)
        for unnecessary in ('구매자 이메일','휴대폰 번호','회당 수강료','총 수업 시간','수강권 총액'):
            self.assertNotIn(unnecessary,receipt)
        self.assertIn('id="compact-purchase-receipt-style"',page)
        self.assertIn('compact-purchase-receipt .receipt-wordmark',page)
        self.assertIn("await el.querySelector('.receipt-wordmark').decode()",page)
        self.assertNotIn('id="receiptEvidenceHelp"',page)
        self.assertIn("r.payment_live===0",receipt)
        self.assertIn("현금영수증 발급 (홈택스)",page)
        self.assertIn("현금영수증 수동 발행",page)
        self.assertIn("()=>openAdminCashReceipt(r)",page)
        self.assertIn("홈택스 등 외부 발급 내역 등록",page)
        self.assertIn("https://www.hometax.go.kr/",page)
        self.assertIn("api('admin/cash-receipt'",page)
        self.assertIn("Number(r.payment_live)===1&&(!r.cash_receipt||r.cash_receipt.status==='skipped')",page)

    def test_pass_expiry_recovers_without_reason(self):
        page = load_studio_page()
        expiry = page.split('function openPassExpiry(',1)[1].split('let refundTarget',1)[0]
        self.assertNotIn('변경 사유',expiry)
        self.assertIn("api('admin/pass-expiry',{id:r.id,expires_on:target})",expiry)
        self.assertIn('showRecovery(true)',expiry)
        self.assertIn('me.teacher!==true||me.student',expiry)
        self.assertIn("me=await api('student/me')",expiry)
        self.assertIn('await saveExpiry(pendingDate,true)',expiry)
        self.assertIn('if(!retried)',expiry)
        self.assertIn('input.disabled=show||saving',expiry)

    def test_compact_admin_workspace(self):
        page = load_studio_page()
        self.assertIn('id="compact-admin-workspace"', page)
        # Toofish, Favbread and Reviews are in the teacher's menu, so their pages have no second row for them.
        self.assertNotIn('admin-community', page)
        self.assertIn('id="teacherIdentityCard"><summary data-action-icon="user">프로필</summary>', page)
        self.assertIn('id="teacherCalendarSyncCard"><summary data-action-icon="calendar">Google Calendar</summary>', page)
        self.assertIn('id="orderTotal"', page)
        self.assertNotIn('id="orderPrice"', page)
        self.assertNotIn('id="learningInboxNav"', page)
        self.assertIn('id="learningInboxOpen"', page)
        self.assertIn('id="databaseBackupForm"', page)

    def test_pure_helpers(self):
        hashed = password_hash('structure-test-password')
        self.assertTrue(password_matches('structure-test-password', hashed))
        self.assertFalse(password_matches('incorrect-password', hashed))
        for invalid in (None, '', 'unused', 'disabled', 'not-hex:abc', '00:abc', 42):
            self.assertFalse(password_matches('structure-test-password', invalid))
        self.assertFalse(password_matches('\ud800invalid-password', hashed))
        self.assertEqual(validate_username('  Sample_ID '), 'sample_id')
        self.assertEqual(default_lesson_note_title('Student','2026-12-14'), 'Student · December 14, 2026')
        self.assertEqual(garden_growth_state('A1', 40)['growth_points'], 40)
        self.assertNotIn('onclick=', clean_rich('<b onclick="bad()">Hello</b>'))
        self.assertEqual(teacher_reader_document(b'Hello', '.txt')[0]['text'], 'Hello')

    def test_other_peoples_photos_are_not_painted_over_with_my_own(self):
        # Scripts share one scope, so a second function of the same name replaces the first.
        page = load_studio_page()
        self.assertEqual(page.count('function paintAvatar('), 1)
        self.assertEqual(page.count('function paintMyAvatar('), 1)

    def test_session_continuity_source(self):
        page = load_studio_page()
        self.assertIn("credentials:'same-origin'", page)
        self.assertIn("['config','policies','student/me','student/passes'].includes(path)", page)
        route_source = page.split('const studioRoutes={',1)[1].split('};',1)[0]
        routes = dict(re.findall(r"(\w+):'([^']+)'", route_source))
        for view, route in {'myLessons':'my-lessons','profile':'profile','passes':'passes',
                            'studentJournalPage':'my-journal','favbreadPage':'following','sevenBeatitudes':'seven-days-beatitudes'}.items():
            self.assertEqual(routes.get(view), route)
        private_source = page.split('const studentPrivateViews=new Set([',1)[1].split(']);',1)[0]
        self.assertIn('studentJournalPage', re.findall(r"'([^']+)'", private_source))
        menu=page.split('id="profileMainMenu"',1)[1].split('</nav>',1)[0]
        self.assertEqual(re.findall(r'data-profile-pane="([^"]+)"',menu),['personal','history','certificates','reservations','messages','settings'])
        self.assertNotIn('aria-expanded',menu)
        for pane in ('bookingHistory','voice'):
            self.assertIn('data-profile-pane="'+pane+'"',page)
        self.assertIn('data-profile-submenu="reservations"',page)
        self.assertIn('data-profile-submenu="settings"',page)
        self.assertNotIn('id="notificationJump"',page)
        profile=(ROOT/'frontend/pages/student-profile.html').read_text(encoding='utf-8')
        settings=profile.split('data-profile-submenu="settings"',1)[1].split('</nav>',1)[0]
        self.assertEqual(re.findall(r'data-profile-pane="([^"]+)"',settings),
                         ['voice','learning','notifications','privacy'])
        self.assertIn('aria-controls="profileStudyNoticeSettings"',settings)
        self.assertIn('aria-controls="profileNotifications"',settings)
        notifications=profile.split('id="profileNotifications"',1)[1].split('id="withdrawDetails"',1)[0]
        self.assertIn('id="notificationCard"',notifications)
        self.assertIn('id="notificationForm"',notifications)
        self.assertIn("allowed=!!student&&!admin&&!student.guest_trial",page)
        self.assertIn('id="profilePhotoEdit"',page)
        self.assertIn("String(person?.english_first_name||person?.nickname||'').trim()",page)
        self.assertIn("fallbackAvatar(el,studentAvatarName(student))",page)
        self.assertIn("paintAvatar(avatar,s.avatar,label)",page)
        self.assertIn("selectProfilePane(explicit?tab:navigationPreferences().profile,false)",page)
        self.assertIn("navigationChoices={learning:'journey',profile:'history'}",page)
        self.assertIn("rememberNavigationChoice('profile',pane)",page)
        self.assertIn('<section class="hidden" id="profile">',page)
        back = page.split("window.addEventListener('popstate',()=>{if(bundleBusy)", 1)[1].split('function loadToss()', 1)[0]
        self.assertIn("const route=new URLSearchParams(location.search).get('page')", back)
        self.assertIn("if(!route&&student)view(studentHomeView(),true,{learningTab:'journey'})", back)
        self.assertIn("else view(viewForRoute(route)||'account',true)", back)
        self.assertIn("x.owner!==student.id", page)
        self.assertIn("$('#purchaseAccept').checked=false;$('#bankDepositor').value=student.name||''", page)
        self.assertIn("if(!restorePolicyCart())restoreStoredCart()", page)
        self.assertIn("if(!sessionReady){sessionStatus(", page)
        self.assertIn("로그인 세션이 만료되었습니다.", page)
        self.assertIn("stay.checked=localStorage.getItem('blissful.stay-signed-in.v1')!=='off'", page)
        self.assertLess(page.index('let me=boot.me;'), page.index('const initialQuery='))
        self.assertIn("document.getElementById('studioBootstrap')",page)
        self.assertIn("Promise.all([api('config'),api('student/me')])",page)
        self.assertIn('startup?5000:isRead?60000:120000',page)

    def test_login_navigation_does_not_wait_for_session(self):
        page=load_studio_page()
        self.assertIn('<a class="link" id="heroSignIn" href="/?page=login"',page)
        self.assertIn("if(local||publicPage){e.preventDefault();openStudentAuth(false);}",page)
        self.assertIn("if(!local&&['loginPage','signupPage'].includes(id))",page)
        self.assertIn("if(location.pathname!==u.pathname||location.search!==u.search)location.assign(u.href)",page)
        self.assertIn("$('#studentSubmit').disabled=!!window.studioAuthActionPending",page)
        self.assertIn("(!window.studioIndependentAuth||registerMode)&&!sessionReady",page)
        self.assertIn("event.stopImmediatePropagation()",page)
        self.assertIn("remember_login:rememberLogin",page)
        self.assertIn("if(!sessionReady){sessionStatus('로그인 상태를 확인하고 있습니다.');return;}",page)

    def test_hosted_auth_has_single_event_owner(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        standalone=(root/'frontend/js/auth-recovery.js').read_text(encoding='utf-8')
        fallback=(root/'frontend/js/sms-verification.js').read_text(encoding='utf-8')
        page=load_studio_page()
        self.assertIn('window.studioIndependentAuth = true;',standalone)
        self.assertIn("if(window.studioIndependentAuth&&!registerMode)return;",fallback)
        for control in ('studentLogout','teacherLogout'):
            assignment=f"$('#{control}').onclick="
            self.assertEqual(fallback.count(assignment),1)
            self.assertIn('if(!window.studioIndependentAuth)'+assignment,fallback)
        self.assertLess(page.index('window.studioIndependentAuth = true;'),page.index("if(window.studioIndependentAuth&&!registerMode)return;"))
        self.assertIn("location.pathname.startsWith('/review')",standalone)
        self.assertIn("location.pathname === '/studio'",standalone)
        self.assertIn("event.stopImmediatePropagation()",standalone)

    def test_full_page_navigation_does_not_scroll_to_auth_card(self):
        page = load_studio_page()
        self.assertIn("history.scrollRestoration='manual'", page)
        self.assertIn("window.scrollTo({top:0,left:0,behavior:'instant'})", page)
        self.assertIn("if(epoch===pageScrollEpoch&&pageScrolled){pageScrolled=false;top()}", page)
        self.assertIn("resetPageScroll()}\n// Localize native", page)
        self.assertNotIn("$('#studentAuthCard').scrollIntoView", page)
        self.assertIn("$('#boardSignIn').onclick=()=>openStudentAuth(false)", page)

    def schedule_db(self):
        import sqlite3
        from studio_schedule import init_schedule
        c = sqlite3.connect(':memory:', isolation_level=None)
        c.row_factory = sqlite3.Row
        self.addCleanup(c.close)
        init_schedule(c)
        return c

    def test_december_availability_and_holidays(self):
        import json
        import re
        from datetime import date, timedelta
        from studio_schedule import open_ranges, lesson_location, SCHEDULE
        c = self.schedule_db()
        start = date(2026,12,15)
        for offset in range(17):
            d = start + timedelta(days=offset)
            expected = [1200,1320] if d.day in (18,21,25,28) else [720,960] if d.weekday() in (1,2,3) else [1140,1320] if d.weekday()==5 else [990,1320]
            self.assertEqual(open_ranges(c,d), [expected])
            self.assertEqual(lesson_location(c,d,'in_person'),'yeongdeungpo')
            self.assertEqual(lesson_location(c,d,'online'),'online')
        self.assertEqual(open_ranges(c,date(2026,12,14)),[[720,1320]])
        self.assertEqual(open_ranges(c,date(2027,1,1)),[[840,1320]])
        self.assertEqual(lesson_location(c,date(2027,1,5),'in_person'),'yeongdeungpo')
        # 방배 is paused: no new lesson there, but one already booked may stay.
        self.assertEqual(SCHEDULE['pausedLocations'],['bangbae'])
        with self.assertRaisesRegex(ValueError,'현재 예약을 받지 않습니다'):
            lesson_location(c,date(2027,2,2),'in_person','bangbae')
        self.assertEqual(lesson_location(c,date(2027,2,2),'in_person','bangbae',kept='bangbae'),'bangbae')
        self.assertEqual(lesson_location(c,date(2027,2,2),'in_person'),'yeongdeungpo')
        c.execute("INSERT OR REPLACE INTO schedule_days VALUES('2027-02-03',NULL,'bangbae')")
        with self.assertRaisesRegex(ValueError,'현재 예약을 받지 않습니다'):
            lesson_location(c,date(2027,2,3),'in_person')
        self.assertEqual(lesson_location(c,date(2027,2,3),'online'),'online')
        with self.assertRaises(ValueError):
            lesson_location(c,date(2026,12,15),'in_person','bangbae')
        self.assertEqual(SCHEDULE['holidays']['2026-12-25'],'성탄절')
        self.assertIn('2027-02-09', SCHEDULE['holidays'])
        page = load_studio_page()
        embedded = re.search(r'<script type="application/json" id="studioSchedule">(.*?)</script>',page,re.S)
        self.assertEqual(json.loads(embedded.group(1)), SCHEDULE)
        self.assertIn('markHoliday(b,date)',page)
        self.assertNotIn('label.append(calendarAreaTag(date))',page)
        self.assertNotIn("b.classList.add('lesson-area-day')",page)
        self.assertIn('markHoliday(label,date)',page)

    def test_january_location(self):
        from datetime import date, timedelta
        from studio_schedule import lesson_location, restricted_location
        c=self.schedule_db()
        for offset in range(31):
            day=date(2027,1,1)+timedelta(days=offset)
            self.assertEqual(restricted_location(c,day),'yeongdeungpo')
            self.assertEqual(lesson_location(c,day,'in_person'),'yeongdeungpo')
            self.assertEqual(lesson_location(c,day,'online'),'online')
            with self.assertRaises(ValueError):
                lesson_location(c,day,'in_person','bangbae')
        self.assertIsNone(restricted_location(c,date(2027,2,1)))
        self.assertIn('only=restrictedLocation(d)',load_studio_page())

    def test_regular_hours_from_january(self):
        from datetime import date, timedelta
        from studio_schedule import open_ranges, SCHEDULE
        c=self.schedule_db()
        expected=((720,1320),(720,1320),(840,1320),(720,1320),(840,1320),(660,1320),(660,1320))
        for offset in range(62):
            day=date(2027,1,1)+timedelta(days=offset)
            self.assertEqual(open_ranges(c,day),[list(expected[day.weekday()])])
        # Closed time belongs in the database, where the teacher can see and open it.
        self.assertEqual(set(SCHEDULE),{'weekly','days','holidays','holidayYears','pausedLocations'})

    def test_minimal_business_footer_layout(self):
        page=load_studio_page()
        footer=page.split('<footer>',1)[1].split('</footer>',1)[0]
        self.assertIn('id="minimal-footer-actions"',page)
        self.assertIn('class="footer-install-icon"',footer)
        self.assertIn('class="footer-business-row"',footer)
        self.assertIn('class="footer-bottom-row"',footer)
        self.assertIn('aria-label="고객센터"',footer)
        self.assertIn('grid-template-columns:minmax(0,1.4fr) minmax(0,1fr) minmax(0,1fr)',page)
        self.assertNotIn('id="viewToggle"',footer)
        self.assertLess(footer.index('id="businessFooter"'),footer.index('class="policyLinks"'))
        self.assertLess(footer.index('class="policyLinks"'),footer.index('id="contactCenterOpen"'))
        contact=footer.split('id="contactCenterOpen"',1)[1].split('</button>',1)[0]
        self.assertIn('aria-label="고객센터"',contact)
        self.assertIn('<svg',contact)
        self.assertNotIn('>고객센터<',contact)
        self.assertIn('position:var(--support-placement,fixed)!important;z-index:45',page)
        self.assertIn('--support-placement:static;--support-row:auto',page)
        self.assertIn("trigger=button('Blissful Studio','business-name-admin',openBusinessAdminLogin)",page)
        self.assertIn("trigger.setAttribute('aria-label','Blissful Studio · 관리자 로그인')",page)
        self.assertIn("location.assign('/admin-login')",page)
        self.assertIn("adminLoginIntent=location.pathname==='/admin-login'",page)
        self.assertIn("function openBusinessAdminLogin(){if(admin||config.review||publicPage?.review)return;",page)
        self.assertIn('grid-row:2;display:flex!important;flex-flow:row nowrap;flex-wrap:nowrap!important',page)

    def test_mobile_business_details_and_text_only_install(self):
        page=load_studio_page()
        self.assertIn('grid-template-columns:7em minmax(0,1fr);column-gap:8px',page)
        self.assertIn('overflow-wrap:anywhere;word-break:normal;line-height:inherit',page)
        self.assertIn('color:#8fa68e!important;border:0!important;border-radius:0!important',page)
        self.assertIn('footer .footer-utility>button#installApp .footer-install-icon{display:none}',page)

    def test_signup_details_visible_before_email_verification(self):
        page=load_studio_page()
        sync=page.split('function syncSignupForm(){',1)[1].split('function setStudentError',1)[0]
        self.assertIn('details=registerMode',sync)
        self.assertIn("$('#'+id).classList.toggle('hidden',!details)",sync)
        self.assertIn('f.elements.birth_date.required=details',sync)
        self.assertIn('f.elements.nickname.required=details;f.elements.nickname.disabled=!details',sync)
        self.assertIn('f.elements.phone.required=phoneCheck',sync)
        self.assertIn('f.elements.password.required=true',sync)
        self.assertIn('registerMode&&(!signupVerifiedEmail||signupVerifiedEmail!==x.email)',page)
        self.assertIn('id="signupCompletionHint"',page)

    def test_guest_booking_menu_korean_label(self):
        page=load_studio_page()
        self.assertNotIn('Availability · 예약가능시간',page)
        self.assertIn("student?'수강권 충전':'예약 가능 시간'",page)
        self.assertIn('<span data-short="예약" class="header-menu-label">예약 가능 시간</span>',page)

    def test_editable_signup_email(self):
        page=load_studio_page()
        self.assertIn('id="studentEmail"',page)
        self.assertIn("signupBusy?'발송 중…':waiting?'재발송':'인증하기'",page)
        self.assertIn("f.elements.email.readOnly=signupBusy||signupLinkBusy||studentSubmitting;",page)
        self.assertNotIn('f.elements.email.readOnly=ready',page)
        self.assertNotIn('if(ready)f.elements.email.value=signupVerifiedEmail',page)
        self.assertIn("signupVerifiedEmail='';signupEmailEdited=true;",page)
        self.assertIn('(signupEmailEdited&&!email)',page)
        self.assertIn('email&&email===r.email',page)
        self.assertIn('await refreshSignupStatus(true)',page)
        self.assertIn('registerMode&&(!signupVerifiedEmail||signupVerifiedEmail!==x.email)',page)

    def test_mobile_footer_policies_in_single_row_below_business_details(self):
        page=load_studio_page()
        css=page.split('<style id="minimal-footer-actions">',1)[1].split('</style>',1)[0]
        mobile=css.split('@media(max-width:760px)',1)[1]
        self.assertIn('grid-template-columns:minmax(0,1fr);gap:2px',mobile)
        self.assertIn('.business-footer{grid-column:1;grid-row:1}',mobile)
        self.assertIn('.policyLinks{grid-column:1;grid-row:2;display:flex!important;flex-flow:row nowrap',mobile)
        self.assertIn('justify-content:flex-start!important',mobile)
        self.assertIn('flex-wrap:nowrap!important',mobile)
        self.assertIn('.policyLinks a:first-child{padding-left:0!important}',mobile)
        self.assertIn('.policyLinks a+a{border-left:1px solid var(--line)}',mobile)
        self.assertIn('overflow-wrap:anywhere;word-break:normal',mobile)
        self.assertIn('.business-footer.hidden) .policyLinks{grid-row:1}',mobile)

    def test_new_password_policy_preserves_legacy_login(self):
        from studio_security import new_password_error, password_hash, password_matches
        self.assertTrue(password_matches('oldpass8',password_hash('oldpass8')))
        for weak in ('Ab1!', 'Password123!', '123456789012345', 'aaaaaaaaaaaaaaa', 'abcabcabcabcabc', ' '*15, 'Blissfulstudio123!', 'Garden123', 'garden123!', 'GARDEN123!', 'Garden!!'):
            self.assertTrue(new_password_error(weak),weak)
        for good in ('Garden7!', 'Orange bicycle9!', 'River2#가나다', 'x'*125+'Y7!'):
            self.assertEqual(new_password_error(good),'')
        self.assertTrue(new_password_error('a'*129))
        self.assertTrue(new_password_error('Myaccountname123!',username='myaccountname'))
        page=load_studio_page()
        self.assertNotIn('signupPhonePaused',page)
        self.assertNotIn('다른 곳에서 사용 중인 비밀번호는 사용하지 마세요.',page)
        self.assertIn('8자 이상, 영문 대문자·소문자·숫자·특수문자를 각각 1개 이상 포함해 주세요.',page)

    def test_session_signout_controls(self):
        page=load_studio_page()
        self.assertIn('id="studentLogout" type="button" hidden',page)
        self.assertIn('id="teacherLogout" type="button" hidden',page)
        self.assertIn("['headerStudentSignIn',role==='guest'],['studentLogout',role==='student'],['teacherLogout',role==='teacher']",page)
        self.assertIn("control.hidden=!visible;control.classList.toggle('hidden',!visible)",page)
        self.assertIn("sessionReady=true;syncSessionActions();sessionStatus('')",page)
        self.assertIn("admin=false;syncSessionActions();resetEdit()",page)
        self.assertIn('id="session-actions-visibility"',page)

    def test_single_guest_header_sign_in(self):
        page=load_studio_page()
        from html.parser import HTMLParser
        class StudentNavigation(HTMLParser):
            def __init__(self):
                super().__init__()
                self.matches=[]
            def handle_starttag(self,tag,attrs):
                values=dict(attrs)
                if tag=='button' and values.get('id')=='studentNav':
                    self.matches.append(values)
        parser=StudentNavigation()
        parser.feed(page)
        self.assertEqual(len(parser.matches),1)
        attrs=parser.matches[0]
        self.assertIn('hidden',attrs)
        self.assertTrue({'link','hidden'}.issubset(attrs.get('class','').split()))
        self.assertEqual(attrs.get('type'),'button')
        self.assertNotIn('<span class="header-menu-label">Student login</span>',page)
        self.assertIn("$('#studentNav').hidden=!learningNavShown()",page)
        self.assertIn("$('#studentNav .header-menu-label').textContent='나의 학습'",page)
        self.assertIn("$('#headerStudentSignIn').onclick=()=>view('loginPage')",page)
        self.assertIn("$('#studentNav').onclick=()=>{if(student&&!admin)openLearningOverview();else if(",page)

    def test_install_hover(self):
        page=load_studio_page()
        self.assertIn('footer .footer-utility>button#installApp:not([hidden]):is(:hover,:focus-visible){background:transparent!important;color:#51346f!important',page)

    def test_signup_payload_explicit_consent_and_policy(self):
        page=load_studio_page()
        self.assertIn('function signupRegistrationPayload(form)',page)
        self.assertIn("consent:f.consent.checked?'on':''",page)
        self.assertIn('policy_version:config.policyVersion',page)
        self.assertIn("if(field==='policy_version')",page)
        self.assertIn('form.elements.consent.checked=false',page)
        self.assertIn("if(field==='email_verification')",page)

    def test_public_home_calendar_independent_of_account_initialization(self):
        page=load_studio_page()
        self.assertLess(page.index('// Public calendar has its own script scope'),page.index('const studioSchedule='))
        self.assertIn("timeZone:'Asia/Seoul'",page)
        self.assertIn('window.studioHomeCalendar={connect(options)',page)
        self.assertIn('window.studioHomeCalendar.reset()',page)
        self.assertIn("const home=byId('account');",page)
        self.assertIn("if(home&&!home.classList.contains('hidden')){",page)
        self.assertIn("requestAnimationFrame(()=>requestAnimationFrame(()=>{if(seq===0)reset()}))",page)
        self.assertIn("}else reset();",page)
        self.assertIn("heading.textContent=monthLabel(month)",page)
        self.assertIn("grid.replaceChildren(studioMonthGrid(first.getUTCFullYear(),first.getUTCMonth()",page)
        self.assertLess(page.index('function studioMonthGrid('),page.index('// Public calendar has its own script scope'))

    def test_guest_date_browsing_preserves_slot_preview_before_booking_choice(self):
        page=load_studio_page()
        # The cached first month and newly rendered months share the same day action.
        self.assertEqual(page.count('b.onclick=()=>selectDate(b,d)'),1)
        self.assertIn('for(const [b,d] of existing)paintDay(b,d)',page)
        self.assertIn("paintDay(button(String(day),'day'),d)",page)
        select=page.split('function selectDate(button,d){',1)[1].split('}',1)[0]
        self.assertIn('if(button.disabled)return;',select)
        self.assertIn('chosen=d;',select)
        self.assertIn('render();',select)
        self.assertNotIn('requestBooking()',select)
        self.assertIn("function reset(){chosen=today();month=monthStart(chosen);render(true)}",page)
        self.assertIn("&first_available=1",page)
        self.assertIn("const times=result?.slots",page)
        self.assertIn("if(!Array.isArray(times))throw Error('Invalid slot response')",page)

    def test_home_compact_footer_keeps_links_in_document_flow(self):
        page=load_studio_page()
        css=page.split('<style id="home-compact-footer-visibility">',1)[1].split('</style>',1)[0]
        self.assertIn('body:is([data-view~=account]>*,#_._) main.wrap{padding-top:clamp(12px,1.4vh,18px)!important;padding-bottom:2px!important}',css)
        self.assertIn('#account>.hero.home-availability-hero{margin-bottom:7px}',css)
        self.assertIn('#account>.hero.home-availability-hero #homeCalendarTitle{margin:1px 0 3px!important}',css)
        refined=page.split('<style id="homepage-refined-trial-typography">',1)[1].split('</style>',1)[0]
        tokens=page.split('<style id="studio-design-tokens">',1)[1].split('</style>',1)[0]
        self.assertIn('--studio-ui-control:44px;',tokens)
        self.assertIn('min-height:var(--studio-ui-control)',refined)
        self.assertIn('#account #guestIntro #guestTrialOpen:not(.hidden)',refined)
        self.assertIn('footer .footer-home-brand{margin:0 auto!important;min-height:0}',css)
        self.assertIn('height:clamp(28px,3.8vh,34px)!important',css)
        self.assertIn('footer .footer-business-row{margin-top:3px;padding-top:4px}',css)
        self.assertIn('padding-bottom:calc(12px + env(safe-area-inset-bottom,0px))',css)
        self.assertNotIn('overflow:hidden',css)
        self.assertNotIn('position:fixed',css)

    def test_topup_checkout_layout(self):
        page=load_studio_page()
        self.assertIn('id="compact-topup-checkout"',page)
        self.assertIn('class="journey-top-grid"',page)
        self.assertIn('range-no-credit',page)
        self.assertIn('function cashReceiptHelp()',page)
        self.assertIn('충전 내역',page)
        checkout=(ROOT/'frontend/pages/checkout.html').read_text(encoding='utf-8')
        self.assertIn('class="checkout-submit"',checkout)
        self.assertEqual(checkout.count('id="checkoutPay"'),1)
        self.assertEqual(checkout.count('id="orderTotal"'),1)
        self.assertLess(checkout.index('id="checkoutBack"'),checkout.index('id="orderItem"'))
        self.assertLess(checkout.index('id="purchaseAccept"'),checkout.index('id="orderTotal"'))
        self.assertLess(checkout.index('id="orderTotal"'),checkout.index('id="checkoutPay"'))
        self.assertLess(checkout.index('class="refund-summary checkout-disclosure"'),checkout.index('id="purchaseAccept"'))
        self.assertIn('<details class="refund-summary checkout-disclosure" id="checkoutPolicyDetails"><summary>서비스 이용기간 및 환불·교환 규정</summary>',checkout)
        self.assertLess(checkout.index('</details>'),checkout.index('id="purchaseAccept"'))
        self.assertIn("$('#checkoutPolicyDetails').open=false;",page)
        self.assertIn('<details id="cashReceiptFields" class="checkout-disclosure hidden"><summary>',checkout)
        self.assertIn('id="cashReceiptSelection">신청하지 않음',checkout)
        self.assertIn('<option value="card" selected>',checkout)
        self.assertIn("$('#paymentChoice').value=defaultCheckoutPaymentMethod();",page)
        self.assertNotIn('예약 가능 시간 미리보기 ·',page)

    def test_compact_booking_followup(self):
        page=load_studio_page()
        self.assertNotIn('id="progressNextCount"',page)
        self.assertLess(page.index('id="progressNext"'),page.index('id="learningGarden"'))
        self.assertLess(page.index('id="progressNext"'),page.index('id="myProgressOverview"'))
        self.assertLess(page.index('id="todayLearning"'),page.index('id="learningGarden"'))
        self.assertLess(page.index('id="learningGarden"'),page.index('id="myProgressOverview"'))
        self.assertLess(page.index('id="myProgressOverview"'),page.index('id="learningTasks"'))
        order=['id="todayLearning"','id="learningTasks"','id="reviewPathOverview"','id="learningSearchOpen"','id="learningReferences"']
        self.assertEqual(order,sorted(order,key=page.index))
        self.assertIn('id="todayLearning" open hidden',page)
        self.assertNotIn('id="progressMinutes"',page)
        self.assertNotIn('id="progressBookedMinutes"',page)
        self.assertNotIn("button('인쇄','secondary',()=>printOrder(r.id))",page)
        self.assertNotIn('id="receiptEvidenceHelp"',page)
        self.assertIn("pay.disabled=slotWatchMode||!student||!valid||busy||need||!start",page)
        self.assertIn("notifyMissingBookingPass(d,'',duration)",page)
        self.assertIn('id="bookingBuyPass"',page)
        self.assertIn('id="compact-booking-followup"',page)

    def test_purchase_notice_restored_without_hiding_availability(self):
        page=load_studio_page()
        self.assertIn("void notifyMissingBookingPass(d,t,len);return;",page)
        self.assertIn("void notifyMissingBookingPass(selected,'',duration)",page)
        self.assertIn('onMemberSlot:async(d,t)',page)
        self.assertIn('if(passOrdersOwner!==owner)',page)
        self.assertIn("const missing=t&&d?!slotCredit(d,t,n):lessonCredits(n)<1",page)
        self.assertIn("if(missing)purchasePassNotice()",page)
        self.assertIn('즐거운 영어의 시작, 수강권을 준비해 주세요.',page)
        self.assertIn('영어로 더 많은 이야기를 나눠요! 수강권을 충전해 주세요.',page)
        self.assertRegex(page,r'if\(guest\(\)\)requestBooking\(\);\s*else callbacks\.onMemberSlot\?\.\(slotDate,t\)')
        self.assertIn('if(!student){window.studioHomeCalendar.requestBooking();return}',page)
        self.assertIn('await openPassManager();if(student&&!admin&&!editing)purchasePassNotice()',page)

    def test_english_names_replace_signup_username_and_have_no_period(self):
        from studio_security import validate_english_name, english_display_name
        page=load_studio_page()
        self.assertNotIn('id="signupPublicUsername"',page)
        self.assertNotIn('id="signupUsernameCheck"',page)
        # Sign-up asks for a nickname and a name, in the order My Profile shows them.
        self.assertNotIn('name="english_last_name"',page)
        self.assertNotIn('name="english_first_name"',page)
        self.assertLess(page.index('id="signupNickname"'),page.index('id="newName"'))
        self.assertEqual(english_display_name('Karen','Park'),'Karen P')
        self.assertEqual(validate_english_name("Anne-Marie"),'Anne-Marie')
        with self.assertRaises(ValueError):
            validate_english_name('name@example.com')
        self.assertNotIn("api('student/english-name'",page)

    def test_all_views_compact_footer_gap_preserves_header_spacing(self):
        page=load_studio_page()
        css=page.split('<style id="all-views-compact-footer-gap">',1)[1].split('</style>',1)[0]
        self.assertIn('>main.wrap{padding-bottom:2px!important}',css)
        self.assertIn('#authPage .auth-page{margin-bottom:0}',css)
        self.assertIn('body>footer{padding-top:0!important;margin-top:0!important}',css)
        self.assertIn('body>footer .footer-home-brand{margin-top:0!important}',css)
        self.assertNotIn('>main.wrap{padding-top:',css)
        self.assertNotIn('>header{',css)
        self.assertNotIn('overflow:hidden',css)
        self.assertNotIn('#footerHomeNav img{',css)

    def test_conditional_middle_initial_has_no_punctuation(self):
        from studio_security import english_display_name, validate_middle_initial
        page=load_studio_page()
        self.assertEqual(english_display_name('Karen','Park','HJ'),'Karen HJ P')
        self.assertEqual(validate_middle_initial('hj'),'HJ')
        with self.assertRaises(ValueError):
            validate_middle_initial('H.J.')
        self.assertNotIn('id="signupMiddleField"',page)
        self.assertIn("'email','nickname','name','phone'",page)

