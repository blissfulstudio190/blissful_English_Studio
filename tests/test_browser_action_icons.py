"""Check shared icons against the assembled screen styles without a live account."""
import re
import unittest
from pathlib import Path

from playwright.sync_api import sync_playwright, expect

ROOT = Path(__file__).resolve().parents[1]


class ActionIcons(unittest.TestCase):
    def test_feedback_actions_and_old_notes(self):
        paths = re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', (ROOT / 'static/index.html').read_text())
        styles = ''.join((ROOT / path).read_text() for path in paths)
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            page.set_content('<!doctype html>' + styles + '<main class="wrap"><section id="studentJournalPage"><section class="journal-learning-points"><article class="journal-fix"><div class="journal-fix-copy"><div class="journal-fix-change">hello → Hello</div></div><div class="studio-feedback-actions"><button class="secondary">원문</button><button class="secondary"><span data-action-icon="plus" class="studio-feedback-label">오답노트</span></button></div></article></section></section></main>')
            page.add_script_tag(content=(ROOT / 'frontend/js/ui-controls.js').read_text())
            page.evaluate("""() => {
              const text='문장 첫 글자를 대문자로 써요. 문장 내에서는 필요한 곳에 쉼표를 넣어야 자연스럽고 정확한 문장이 됩니다. 또한 I는 영어에서 항상 대문자로 쓰는 것이 중요합니다. 예: I am ready.';
              document.querySelector('.journal-fix-copy').append(studioFeedbackNote(text,'journal-fix-reason'));
            }""")
            note=page.locator('.studio-feedback-note')
            full=note.locator('.studio-feedback-copy')
            toggle=note.locator('.studio-feedback-toggle')
            expect(full).to_contain_text('예: I am ready.')
            page.evaluate("""() => {
              const previous=document.querySelector('.journal-learning-points');
              const target=studioLearningPoint('Learning Points','h3');target.classList.add('journal-learning-points');
              previous.replaceWith(target);target.append(...previous.childNodes);
              target.append(studioFeedbackNote('Always visible learning point.','test-point',{learning:true}));
              target.append(studioFeedbackNote('Short note.','test-short'));
              target.append(studioFeedbackNote('A long sentence without punctuation '.repeat(30),'test-long'));
            }""")
            for width,height in [(320,800),(390,844),(844,390),(1440,900)]:
                page.set_viewport_size(dict(width=width,height=height))
                for scale in (100,200):
                    page.evaluate("scale=>document.querySelector('.journal-learning-points').style.zoom=scale/100",scale)
                    long_note=page.locator('.test-long')
                    action=long_note.locator('.studio-feedback-toggle')
                    text=long_note.locator('p')
                    expect(action).to_be_visible()
                    expect(action).to_have_attribute('aria-expanded','false')
                    self.assertTrue(text.evaluate("""e=>e.clientHeight<=parseFloat(getComputedStyle(e).lineHeight)*3+1 && e.scrollHeight>e.clientHeight"""))
                    expect(page.locator('.test-short .studio-feedback-toggle')).to_be_hidden()
                    expect(page.locator('.test-point')).to_be_visible()
                    action.click()
                    expect(action).to_have_attribute('aria-expanded','true')
                    self.assertTrue(text.evaluate("e=>e.clientHeight>=e.scrollHeight-1"))
                    expect(page.locator('.test-point')).to_be_visible()
                    action.click()
                    expect(action).to_have_attribute('aria-expanded','false')
                page.evaluate("document.querySelector('.journal-learning-points').style.zoom=1")
                self.assertTrue(page.locator('.studio-feedback-actions').evaluate("""el=>{
                  const [a,b]=[...el.children].map(e=>e.getBoundingClientRect());
                  return a.top===b.top && a.height>=44 && a.height===b.height && b.left-a.right>=8 && b.right<=el.getBoundingClientRect().right;
                }"""),width)
                self.assertTrue(page.locator('.studio-feedback-actions>button').evaluate_all("bs=>bs.every(b=>getComputedStyle(b).whiteSpace==='nowrap')"))
                self.assertEqual(page.locator('.studio-learning-point').evaluate("e=>getComputedStyle(e).backgroundColor"), 'rgb(240, 245, 251)')
            browser.close()

    def test_every_plain_close_button_is_one_mark(self):
        """닫기 and Close show only ✕ and keep their name (owner decision, December 30, 2026)."""
        paths = re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', (ROOT / 'static/index.html').read_text())
        styles = ''.join((ROOT / path).read_text() for path in paths)
        script = (ROOT / 'frontend/js/workspace-ui.js').read_text()
        script = script[script.index('// Shared text + icon action vocabulary.'):]
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            page.set_content('<!doctype html>' + styles + """
              <main class="wrap"><div class="board-actions"><button class="secondary" id="row">닫기</button><button class="secondary">저장</button></div>
              <button class="secondary" id="times">매주 닫기</button><button class="secondary" id="cancel">취소</button></main>
              <dialog id="plain"><div class="month"><h2>공유하기</h2><button class="secondary" id="top">닫기</button></div></dialog>
              <dialog id="teacher" class="studio-compact-dialog"><div class="month"><h2>Records</h2><button class="secondary" id="english">Close</button></div></dialog>
              <div id="studioToast" class="show">문제가 생겼어요<button id="toast" type="button">닫기</button></div>""")
            page.evaluate("window.studioJournalLabels={diary:'일기',learning:'학습'}")
            page.add_script_tag(content=script)
            page.evaluate("()=>{for(const d of document.querySelectorAll('dialog'))d.show()}")
            for width, height in ((320, 640), (390, 844), (844, 390), (1440, 900)):
                page.set_viewport_size(dict(width=width, height=height))
                for name in ('row', 'top', 'english', 'toast'):
                    mark = page.locator('#' + name)
                    expect(mark).to_have_accessible_name('Close' if name == 'english' else '닫기')
                    expect(mark).to_have_css('font-size', '0px')
                    box = mark.bounding_box()
                    self.assertEqual((round(box['width']), round(box['height'])), (44, 44), (width, name))
                    self.assertEqual(mark.evaluate("e=>getComputedStyle(e,'::before').width"), '22px')
            for name in ('times', 'cancel'):
                self.assertNotEqual(page.locator('#' + name).evaluate('e=>getComputedStyle(e).fontSize'), '0px')
            page.locator('#row').evaluate("e=>e.textContent='열기'")
            expect(page.locator('#row')).not_to_have_attribute('data-close-mark', '')
            page.locator('#row').evaluate("e=>e.textContent='닫기'")
            expect(page.locator('#row')).to_have_attribute('data-close-mark', '')
            browser.close()

    def test_reader_and_dynamic_actions(self):
        paths = re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', (ROOT / 'static/index.html').read_text())
        styles = ''.join((ROOT / path).read_text() for path in paths)
        script = (ROOT / 'frontend/js/workspace-ui.js').read_text()
        script = script[script.index('// Shared text + icon action vocabulary.'):]
        with sync_playwright() as pw:
            browser = pw.chromium.launch()
            page = browser.new_page()
            page.set_content('<!doctype html>' + styles + """
              <main class="wrap"><div id="teacherReaderPage">
                <div class="reader-document-actions">
                  <button class="secondary" data-study-icon="shadowing" aria-label="Practice">Shadowing</button>
                  <button class="secondary" data-study-icon="selection-mic">선택 구간 쉐도잉</button>
                  <button class="secondary" data-study-icon="library" aria-label="My Library">내 문서함</button>
                  <button data-study-icon="mic" aria-label="Record">녹음</button>
                </div>
              </div><button id="dynamic">Shadowing</button>
              <button class="secondary study-practice-toggle" aria-expanded="false"><span>Practice</span></button>
              <button type="submit" data-action-icon="practice">Shadowing</button></main>""")
            page.add_script_tag(content=(ROOT / "frontend/js/ui-controls.js").read_text()+script)
            for width, height in [(390, 844), (844, 390), (1440, 900)]:
                page.set_viewport_size(dict(width=width, height=height))
                for size in (36, 40, 44):
                    page.evaluate("""size => document.querySelector('#teacherReaderPage')
                        .style.setProperty('--reader-control-size', size+'px')""", size)
                    boxes = page.locator('[data-study-icon]').evaluate_all("""buttons => buttons.map(b => {
                      const s = getComputedStyle(b, '::before');
                      return [b.offsetWidth,b.offsetHeight,parseFloat(s.width),parseFloat(s.height)]
                    })""")
                    for w, h, x, y in boxes:
                        self.assertEqual((w, h), (size, size))
                        self.assertAlmostEqual(x, size*8/11, delta=.1)
                        self.assertEqual(x, y)
            dynamic = page.locator('#dynamic')
            self.assertEqual(dynamic.get_attribute('data-action-icon'), 'practice')
            shadowing = page.locator('[data-study-icon="shadowing"], [data-study-icon="selection-mic"], #dynamic, .study-practice-toggle, button[type=submit]')
            for pressed in ('false', 'true', 'false'):
                icons = shadowing.evaluate_all("""(buttons, pressed) => buttons.map(button => {
                    button.setAttribute('aria-pressed', pressed);
                    const icon = getComputedStyle(button, '::before');
                    return [icon.maskImage, icon.backgroundImage, icon.backgroundColor, button.dataset.studyIcon];
                })""", pressed)
                self.assertEqual(len(icons), 5)
                self.assertEqual(len({row[0] for row in icons}), 1, icons)
                for mask, image, ink, kind in icons:
                    self.assertIn('svg', mask)
                    self.assertEqual(image, 'none')
                    selected = kind == 'shadowing' and pressed == 'true'
                    self.assertEqual(ink, 'rgb(89, 69, 120)' if selected else 'rgb(64, 64, 64)')
            # At 32px the closed lips have a fine seam, without an open mouth.
            seam = dynamic.evaluate("""async button => {
                const icon = new Image();
                icon.src = getComputedStyle(button, '::before').maskImage.slice(5, -2);
                await icon.decode();
                const ctx = document.createElement('canvas').getContext('2d');
                ctx.drawImage(icon, 0, 0, 32, 32);
                const column = ctx.getImageData(16, 23, 1, 5).data;
                return [3, 7, 11, 15, 19].reduce((gap, i) => gap + 1 - column[i] / 255, 0);
            }""")
            self.assertGreater(seam, 0.4)
            self.assertLess(seam, 2)
            selection = page.locator('[data-study-icon="selection-mic"]')
            self.assertEqual(selection.evaluate("b => getComputedStyle(b,'::after').borderStyle"), 'dashed')
            page.emulate_media(forced_colors='active')
            reader_toggle = page.locator('[data-study-icon="shadowing"]')
            reader_toggle.evaluate("b => b.setAttribute('aria-pressed', 'true')")
            expect(reader_toggle).to_have_css('outline-style', 'solid')
            self.assertTrue(shadowing.evaluate_all("""buttons => buttons.every(button =>
                getComputedStyle(button, '::before').backgroundColor !== getComputedStyle(button).backgroundColor
            )"""))
            page.emulate_media(forced_colors='none')
            practice = page.locator('.study-practice-toggle')
            self.assertEqual(practice.evaluate("b => getComputedStyle(b,'::before').backgroundImage"), 'none')
            self.assertIn('svg', practice.evaluate("b => getComputedStyle(b,'::before').maskImage"))
            dynamic.evaluate("b => b.textContent = '내 문서함'")
            self.assertEqual(dynamic.get_attribute('data-action-icon'), 'library')
            mic = page.locator('[data-study-icon="mic"]')
            for active, color in [("false","rgb(32, 54, 87)"), ("true","rgb(190, 48, 69)"), ("false","rgb(32, 54, 87)")]:
                mic.evaluate("(el, state) => el.dataset.recording = state", active)
                expect(mic).to_have_css("color", color)
            dynamic.evaluate("el => {el.className = 'secondary'; el.textContent = '삭제'}")
            self.assertEqual(dynamic.evaluate("el => getComputedStyle(el, '::before').color"), "rgb(190, 48, 69)")
            page.set_content(styles + '<div class="reader-control-dock"><button class="practice-record diary-record-icon" aria-label="녹음" data-recording="false"><span class="practice-record-label">녹음</span></button></div>')
            record = page.get_by_role('button', name='녹음')
            expect(record.locator('.practice-record-label')).to_be_hidden()
            self.assertNotEqual(record.evaluate("b => getComputedStyle(b, '::before').maskImage"), 'none')
            record.evaluate("b => b.dataset.recording = 'true'")
            self.assertEqual(record.evaluate("b => getComputedStyle(b, '::before').maskImage"), 'none')
            browser.close()
