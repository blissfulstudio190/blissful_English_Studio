"""Browser verification of the actual diary JS, with isolated simulated services."""
import unittest
import json
import os
import re
from contextlib import contextmanager
from unittest.mock import patch
from pathlib import Path
from studio_sources import journal_style_blocks, learning_tools_source, student_diary_source
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]
# Optional folder for review pictures of the disposable studio.
SCREENSHOTS = os.environ.get('STUDIO_SCREENSHOTS')
UI_CONTROLS = (ROOT / 'frontend/js/ui-controls.js').read_text()
INLINE_FORMS = UI_CONTROLS[UI_CONTROLS.index('const inlineFormHomes='):UI_CONTROLS.index('function topModalDialog(')]

STUDIO_DATES = (ROOT/'frontend/js/studio-dates.js').read_text()


def study_source_from(marker):
    source=(ROOT/'frontend/js/study-source.js').read_text(encoding='utf-8')
    start=source.index(marker)
    geometry=source[source.index('function studyWordAt('):source.index('function speechHighlighter(')]
    return (geometry if start>=source.index('function speechHighlighter(') else '')+source[start:]


def study_layout_helpers():
    source=(ROOT/'frontend/js/study-runtime.js').read_text(encoding='utf-8')
    return source[source.index('// Shared responsive study layout:'):source.index('// One position manager')]


def journal_dropdown_script():
    script=(ROOT/'frontend/js/compact-navigation.js').read_text()
    return script[script.index('let activeStudioDropdown='):script.index('// Static menus use the same positioning')]


# A shared journal opens from its writer's page: this opens the newest one this person may read.
OPEN_SHARED_JOURNAL = """async()=>{
    const {items}=await studioJsonRequest('diary/community?page=1');
    if(!window.studioSevenBeatitudes)await ensureStudioScripts(null,true);
    studioSevenBeatitudes.openPost(items[0].post_key);
}"""


class BrowserDiary(unittest.TestCase):
    def assert_sticky_note_layout(self, popup):
        expect(popup).to_be_visible()
        collapse=popup.locator('.pdf-note-close')
        expect(collapse).to_be_visible()
        expect(collapse).to_have_attribute('aria-label','노트 접기')
        expect(collapse).to_have_attribute('data-study-icon','minus')
        expect(popup.locator('.pdf-note-bar .pdf-note-delete')).to_have_count(0)
        corners=['nw','ne','sw','se']
        touch=popup.evaluate("()=>matchMedia('(pointer: coarse)').matches")
        handles=popup.locator('.pdf-note-resize:visible').evaluate_all('els=>els.map(el=>el.dataset.edge)')
        self.assertCountEqual(handles,corners if touch else corners+['n','s','e','w'])
        expect(popup.get_by_text('내 노트',exact=True)).to_have_count(0)
        for label in ('수정','저장'):
            expect(popup.get_by_role('button',name=label,exact=True)).to_have_count(0)
        self.assertTrue(popup.evaluate("""el=>{
            const r=el.getBoundingClientRect(),view=window.visualViewport;
            return r.left>=view.offsetLeft-1 && r.top>=view.offsetTop-1 &&
                r.right<=view.offsetLeft+view.width+1 && r.bottom<=view.offsetTop+view.height+1 &&
                el.scrollWidth<=el.clientWidth+1 &&
                [...el.querySelectorAll('button,select')].filter(b=>b.getClientRects().length)
                    .every(b=>Math.min(b.offsetWidth,b.offsetHeight)>=44);
        }"""),popup.bounding_box())

    def assert_sticky_marker_move(self,page,mark,overlay,touch):
        # Move within the blank top margin. The actual Reader must send one
        # normalized edit to the fixture and must not turn the drop into a click.
        before,edits=page.evaluate('[pageNoteFixture[0],editTokens.size]')
        box,area=mark.bounding_box(),overlay.bounding_box()
        x,y=box['x']+box['width']/2,box['y']+box['height']/2
        dx,dy=70,20
        if touch:
            import re
            cdp=page.context.new_cdp_session(page)
            def swipe(hold):
                cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':x,'y':y}]})
                if hold:
                    expect(mark).to_have_class(re.compile(r'\bpdf-note-moving\b'),timeout=2000)
                # Swipe horizontally first so a native scroll cannot move the next touch target.
                cdp.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':x+dx,'y':y+dy if hold else y}]})
                cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
            swipe(False)
            self.assertEqual(page.evaluate('[pageNoteFixture,editTokens.size]'),[[before],edits])
            expect(page.locator('.pdf-annotation-editor')).to_have_count(0)
            swipe(True)
            cdp.detach()
        else:
            page.mouse.move(x,y)
            page.mouse.down()
            page.mouse.move(x+dx,y+dy,steps=5)
            page.mouse.up()
            page.mouse.move(1,1)
        page.wait_for_function('n=>editTokens.size>n',arg=edits,timeout=5000)
        [saved],count=page.evaluate('[pageNoteFixture,editTokens.size]')
        self.assertEqual(count,edits+1)
        self.assertEqual(saved,{**before,'x':saved['x'],'y':saved['y']})
        for axis,extent,delta in [('x','width',dx),('y','height',dy)]:
            self.assertAlmostEqual((saved[axis]-before[axis])*area[extent],delta,delta=2)
            self.assertAlmostEqual(mark.bounding_box()[axis]-box[axis],delta,delta=2)
        expect(page.locator('.pdf-annotation-editor')).to_have_count(0)

    def assert_scrap_icon(self,button):
        expect(button).to_be_visible()
        expect(button).to_have_attribute('data-notebook-action','scrap')
        expect(button.locator('svg.notebook-glyph[data-glyph="scrap"]')).to_be_visible()
        self.assertTrue(button.evaluate("""b=>{
            const r=b.getBoundingClientRect(),g=b.querySelector('svg').getBoundingClientRect(),zoom=r.width/44;
            const caption=b.querySelector('.notebook-caption'),size=caption?30:36;
            return b.innerText.trim()===(caption?'스크랩':'') && !b.matches('[data-action-icon="bookmark"],[data-study-icon="bookmark"]') &&
                b.offsetWidth===44 && b.offsetHeight===(caption?54:44) && g.width===size*zoom && g.height===size*zoom &&
                Math.abs(g.left+g.right-r.left-r.right)<=2*zoom &&
                (caption?g.bottom<=caption.getBoundingClientRect().top+1:Math.abs(g.top+g.bottom-r.top-r.bottom)<=2*zoom);
        }"""),str(button))

    def assert_shadow_alignment(self,toggle,beside=0):
        """Measure the visible control against the full row, not a shrink-wrapped actions group."""
        expect(toggle).to_be_visible()
        layout=toggle.evaluate("""button=>{
            const row=button.closest('.source-study-actions,.journal-switch');
            if(!row||!button.matches('button.study-shadow-toggle'))return null;
            const box=button.getBoundingClientRect(),bounds=row.getBoundingClientRect(),style=getComputedStyle(row);
            const right=bounds.left+row.clientLeft+row.clientWidth-parseFloat(style.paddingRight);
            return {viewport:innerWidth,row:row.className,offset:right-box.right,
                width:box.width,height:box.height,left:box.left,right:box.right,
                overflow:row.scrollWidth-row.clientWidth};
        }""")
        self.assertIsNotNone(layout,str(toggle))
        self.assertAlmostEqual(layout['offset'],beside,delta=2,msg=layout)
        self.assertGreaterEqual(min(layout['width'],layout['height']),44,layout)
        self.assertGreaterEqual(layout['left'],-1,layout)
        self.assertLessEqual(layout['right'],layout['viewport']+1,layout)
        self.assertLessEqual(layout['overflow'],2,layout)

    def test_inline_journal_sticker_photo_and_template(self):
        """Run the real rich editor with synthetic writing, no account or provider calls."""
        import base64
        import re
        diary=student_diary_source()
        rich=(ROOT/'frontend/js/rich-text.js').read_text()
        card=(ROOT/'frontend/js/journal-card.js').read_text()
        style=journal_style_blocks()
        editor=diary[diary.index(' function appendPicture('):diary.index(' function renderIllustrated(')]+diary[diary.index(' function pictureField('):diary.index(' return Object.freeze({appendPicture,')]
        picture_png=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAACgAAAAeCAIAAADRv8uKAAAALUlEQVR4nO3NIQEAMAgAsPPmeBKRjgo4zFZgUZ3vwj9ZxWKxWCwWi8VisVi8MulXAgPqgkL0AAAAAElFTkSuQmCC')
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'],executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page=browser.new_page(viewport={'width':390,'height':800})
                errors=[];page.on('pageerror',lambda err:errors.append(str(err)))
                page.set_content('<!doctype html>'+style+'<main id="studentJournalPage" class="diary-compact-dialog"></main>')
                page.add_script_tag(path=ROOT/'frontend/js/studio-browser.js')
                page.add_script_tag(content=(ROOT/'frontend/js/journal-placement.js').read_text())
                page.add_script_tag(content=rich[rich.index('const richFonts='):rich.index('function renderRich(')]+rich[rich.index('const richSizes='):rich.index('function richValue(')])
                page.add_script_tag(content=journal_dropdown_script())
                page.add_script_tag(content=card)
                page.add_script_tag(content=(ROOT/'frontend/js/journal-tools.js').read_text())
                page.add_script_tag(content="""const node=(tag,text='',cls='')=>{const el=document.createElement(tag);el.textContent=text;if(cls)el.className=cls;return el};
                  const b=(text,fn,cls='secondary')=>{const el=node('button',text,cls);el.type='button';el.onclick=fn;return el};
                  const studyEditingDisclosure=()=>{};let updates=0;"""+editor+"""
                  const pic=diaryRichPicture(node('textarea'),{original:'A lovely morning in the garden.'},()=>updates++,()=>true);
                  const host=document.querySelector('main');host.append(pic.choose,pic.picker.menu,pic.heading,pic.root,pic.media,pic.message);
                  pic.root.dataset.journalLayout='sunset';""")
                self.assertEqual(errors,[])
                editor_box=page.get_by_role('textbox',name='영어 일기')
                editor_box.click()
                page.evaluate("""()=>{const e=document.querySelector('.diary-rich-editor'),r=document.createRange();r.setStart(e.firstChild,9);r.collapse(true);getSelection().removeAllRanges();getSelection().addRange(r);e.dispatchEvent(new Event('keyup'))}""")
                # The formatting tools are open from the start.
                page.get_by_role('button',name='스티커',exact=True).click()
                page.get_by_role('button',name='움직임',exact=True).click()
                page.get_by_role('button',name='폴짝 토끼',exact=True).click()
                expect(editor_box.locator('[data-journal-sticker=bounce]')).to_have_count(1)
                self.assertEqual(page.evaluate('pic.text'),'A lovely morning in the garden.')
                self.assertIn('data-journal-sticker="bounce"',page.evaluate('pic.rich[0]'))
                self.assertNotEqual(page.evaluate("getComputedStyle(document.querySelector('.diary-rich-editor [data-journal-sticker]'),'::before').animationName"),'none')
                page.emulate_media(reduced_motion='reduce')
                self.assertEqual(page.evaluate("getComputedStyle(document.querySelector('.diary-rich-editor [data-journal-sticker]'),'::before').animationName"),'none')
                sticker=editor_box.locator('[data-journal-sticker=bounce]')
                # An inline sticker is one letter tall in any font size and never opens up the line.
                menu=page.get_by_role('button',name='장식 메뉴',exact=True)
                expect(menu).to_be_visible()
                expect(page.get_by_role('button',name='선택 항목 삭제')).to_be_visible()
                handle=sticker.locator('.journal-sticker-resize')
                # A new sticker starts large beside the writing and resizes there.
                self.assertGreaterEqual(sticker.bounding_box()['width'],87)
                expect(handle).to_be_visible()
                started=sticker.bounding_box()['width']
                sticker.focus()
                sticker.press('+')
                self.assertAlmostEqual(sticker.bounding_box()['width'],started+12,delta=1)
                self.assertIsNone(sticker.get_attribute('data-journal-placement'))
                self.assertRegex(page.evaluate('pic.rich[0]'),r'data-journal-wrap="[0-9]{3}"')
                menu.click()
                page.get_by_role('button',name='본문 배치',exact=True).click()
                self.assertIsNone(sticker.get_attribute('data-journal-wrap'))
                expect(handle).to_have_count(0)
                sticker.focus()
                sticker.press('+')
                self.assertIsNone(sticker.get_attribute('data-journal-size'))
                self.assertIsNone(sticker.get_attribute('data-journal-placement'))
                for font in (10,18,48):
                    measured=page.evaluate('''font=>{
                        const box=node('div','','diary-rich-editor'),height=html=>{box.replaceChildren(richFragment(html,true));return box.getBoundingClientRect().height};
                        document.querySelector('main').append(box);box.style.cssText='min-height:0;width:240px';
                        const words='One two three four five six seven eight nine ten';
                        const wrap=text=>'<span style="font-size:'+font+'px">'+text+'</span>';
                        const results=['bounce','cake','memo-yellow'].map(id=>{
                            // A size saved before this rule must not enlarge the line either.
                            const mark='<span data-journal-sticker="'+id+'" data-journal-size="120"></span>';
                            const plain=height(wrap('One line')),line=height(wrap('One '+mark+' line'));
                            const size=box.querySelector('[data-journal-sticker]').getBoundingClientRect();
                            return {plain,line,alone:height(wrap(mark)),width:size.width,height:size.height};
                        });
                        box.remove();return results;
                    }''',font)
                    for row in measured:
                        self.assertAlmostEqual(row['line'],row['plain'],delta=.6,msg=(font,row))
                        self.assertAlmostEqual(row['alone'],row['plain'],delta=.6,msg=(font,row))
                        self.assertAlmostEqual(row['width'],font,delta=.6)
                        self.assertAlmostEqual(row['height'],font,delta=.6)
                self.assertEqual(page.evaluate('pic.text'),'A lovely morning in the garden.')
                def drag_corner(offset):
                    handle.hover()
                    corner=handle.bounding_box()
                    box=sticker.bounding_box()
                    x=corner['x']+corner['width']/2
                    y=corner['y']+corner['height']/2
                    page.mouse.down()
                    page.mouse.move(x+(offset if x>box['x']+box['width']/2 else -offset),
                                    y+(offset if y>box['y']+box['height']/2 else -offset),steps=6)
                    page.mouse.up()
                # Lifted out of the text, it floats at a size that can be held and resized.
                box=editor_box.bounding_box()
                sticker.hover()
                page.mouse.down()
                page.mouse.move(box['x']+box['width']*.78,box['y']+box['height']*.65,steps=8)
                page.mouse.up()
                self.assertGreaterEqual(sticker.bounding_box()['width'],87)
                expect(handle).to_be_visible()
                # A canceled touch resize restores the previous size without an autosave.
                cdp=page.context.new_cdp_session(page)
                updates=page.evaluate('updates')
                floating=sticker.get_attribute('data-journal-placement')
                corner=handle.bounding_box()
                x,y=corner['x']+22,corner['y']+22
                cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':x,'y':y}]})
                cdp.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':x+18,'y':y+18}]})
                expect(sticker).not_to_have_attribute('data-journal-placement',floating)
                cdp.send('Input.dispatchTouchEvent',{'type':'touchCancel','touchPoints':[]})
                cdp.detach()
                expect(sticker).to_have_attribute('data-journal-placement',floating)
                self.assertEqual(page.evaluate('updates'),updates)
                self.assertNotIn('journal-sticker-resize',page.evaluate('pic.rich[0]'))
                sticker.press('+')
                menu.click()
                expect(page.get_by_role('button',name='맨 앞으로',exact=True)).to_be_hidden()
                page.get_by_role('button',name='오른쪽으로 회전',exact=True).click()
                page.keyboard.press('Escape')
                rotated=sticker.get_attribute('data-journal-placement').split(',')
                drag_corner(10)
                placement=sticker.get_attribute('data-journal-placement')
                after=placement.split(',')
                self.assertEqual(rotated[:2]+rotated[3:],after[:2]+after[3:])
                self.assertGreater(int(after[2]),int(rotated[2]))
                self.assertRegex(placement,r'^7[0-9]{2},[0-9]+,[0-9]+,15,1000,1$')
                self.assertEqual(page.evaluate('pic.text'),'A lovely morning in the garden.')
                from studio_diary_rich import clean_diary_rich
                saved=clean_diary_rich(page.evaluate('pic.rich'))
                self.assertIn(placement,saved[0])
                self.assertNotIn('style=',saved[0])
                self.assertNotIn('data-journal-placement',clean_diary_rich([saved[0].replace(placement,'1001,0,240,15,1000,1'),''])[0])
                for width,height in ((320,800),(390,800),(667,375),(1366,850)):
                    page.set_viewport_size({'width':width,'height':height})
                    if width==320: sticker.click()
                    self.assertTrue(page.locator('.journal-media-overlay').evaluate('''o=>{
                        const visible=[...o.querySelectorAll('.journal-media-remove,.journal-media-more>summary')].map(e=>e.getBoundingClientRect());
                        const handle=document.querySelector('[data-journal-selected] .journal-sticker-resize').getBoundingClientRect();
                        const mid=r=>[r.left+r.width/2,r.top+r.height/2],far=(a,b)=>Math.hypot(mid(a)[0]-mid(b)[0],mid(a)[1]-mid(b)[1])>=30;
                        return visible.length===2&&visible.every(r=>r.width>=40&&far(r,handle))&&far(...visible);
                    }'''),width)
                    self.assertTrue(sticker.evaluate("""s=>{
                        const a=s.getBoundingClientRect(),b=s.closest('.diary-rich-editor').getBoundingClientRect();
                        return a.left>=b.left&&a.right<=b.right&&a.top>=b.top&&a.bottom<=b.bottom
                            &&document.documentElement.scrollWidth<=innerWidth+1
                    }"""))
                page.set_viewport_size({'width':390,'height':800})
                with page.expect_file_chooser() as chooser:
                    page.get_by_role('button',name='사진',exact=True).click()
                self.assertEqual(chooser.value.element.get_attribute('accept'),'image/*')
                self.assertIsNone(chooser.value.element.get_attribute('capture'))
                self.assertTrue(chooser.value.is_multiple())
                chooser.value.set_files({'name':'garden.png','mimeType':'image/png','buffer':picture_png})
                image=editor_box.locator('[data-journal-photo]')
                expect(image).to_have_count(1)
                image.click()
                menu.click()
                page.get_by_role('button',name='왼쪽',exact=True).click()
                expect(image).to_have_attribute('data-journal-photo','left')
                self.assertIn('data-journal-photo="left"',page.evaluate('pic.rich[0]'))
                image.hover()
                page.mouse.down()
                box=editor_box.bounding_box()
                page.mouse.move(box['x']+box['width']*.3,box['y']+box['height']*.6,steps=8)
                page.mouse.up()
                expect(image).to_have_attribute('data-journal-placement',re.compile(r'^[0-9]+,[0-9]+,[0-9]+,0,[0-9]+,1$'))
                # Ordering appears only where decorations overlap.
                page.locator('.journal-media-group',has_text='맨 앞으로').evaluate('e=>e.querySelector("button").click()')
                photo_place=image.get_attribute('data-journal-placement')
                self.assertTrue(photo_place.endswith(',2'))
                valid=clean_diary_rich(page.evaluate('pic.rich'))
                self.assertIn(photo_place,valid[0])
                self.assertNotIn('data-journal-placement',clean_diary_rich([valid[0].replace(photo_place,'1001,0,400,0,1333,2'),''])[0].split('<img',1)[1])
                page.evaluate('pic.setReadingMode(true)')
                expect(image).to_be_hidden()
                expect(sticker).to_be_hidden()
                self.assertEqual(page.evaluate('pic.text'),'A lovely morning in the garden.')
                page.evaluate('pic.setReadingMode(false)')
                expect(image).to_be_visible()
                image.click(force=True)
                for w,h in ((320,800),(390,800),(667,375),(1366,850)):
                    page.keyboard.press('Escape')
                    page.set_viewport_size({'width':w,'height':h})
                    page.get_by_role('button',name='스티커',exact=True).click()
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),w)
                    self.assertTrue(page.locator('.journal-sticker-grid button').evaluate_all('els=>els.every(e=>e.clientWidth>=44&&e.clientHeight>=44)'))
                page.keyboard.press('Escape')
                page.set_viewport_size({'width':390,'height':800})
                image.scroll_into_view_if_needed()
                point=image.bounding_box(); area=editor_box.bounding_box()
                cdp=page.context.new_cdp_session(page)
                x=point['x']+point['width']/2; y=point['y']+point['height']/2
                for kind,points in [('touchStart',[{'x':x,'y':y}]),('touchMove',[{'x':area['x']+area['width']*.67,'y':area['y']+area['height']*.72}]),('touchEnd',[])]:
                    cdp.send('Input.dispatchTouchEvent',{'type':kind,'touchPoints':points})
                # A quick swipe leaves the picture alone; a long press picks it up.
                self.assertEqual(image.get_attribute('data-journal-placement'),photo_place)
                image.scroll_into_view_if_needed()
                point=image.bounding_box(); area=editor_box.bounding_box()
                x=point['x']+point['width']/2; y=point['y']+point['height']/2
                cdp.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':x,'y':y}]})
                expect(image).to_have_attribute('data-journal-dragging','')
                cdp.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':area['x']+area['width']*.67,'y':area['y']+area['height']*.72}]})
                cdp.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]})
                cdp.detach()
                moved=image.get_attribute('data-journal-placement')
                self.assertNotEqual(moved,photo_place)
                # A selected mark follows the finger at once. An unselected one leaves the swipe to the page.
                def swipe():
                    at=image.bounding_box();x,y=at['x']+at['width']/2,at['y']+at['height']/2;touch=page.context.new_cdp_session(page)
                    touch.send('Input.dispatchTouchEvent',{'type':'touchStart','touchPoints':[{'x':x,'y':y}]})
                    for step in (12,24,36):touch.send('Input.dispatchTouchEvent',{'type':'touchMove','touchPoints':[{'x':x-step,'y':y-step}]})
                    touch.send('Input.dispatchTouchEvent',{'type':'touchEnd','touchPoints':[]});touch.detach()
                self.assertEqual(image.evaluate('e=>getComputedStyle(e).touchAction'),'none')
                swipe()
                self.assertNotEqual(image.get_attribute('data-journal-placement'),moved)
                page.get_by_role('button',name='실행 취소',exact=True).click()
                self.assertEqual(image.get_attribute('data-journal-placement'),moved)
                page.mouse.click(1,1)
                expect(image).not_to_have_attribute('data-journal-selected','true')
                self.assertEqual(image.evaluate('e=>getComputedStyle(e).touchAction'),'manipulation')
                swipe()
                self.assertEqual(image.get_attribute('data-journal-placement'),moved)
                # The shared undo and redo buttons include decoration edits.
                undo=page.get_by_role('button',name='실행 취소',exact=True)
                undo.click()
                self.assertEqual(image.get_attribute('data-journal-placement'),photo_place)
                page.get_by_role('button',name='다시 실행',exact=True).click()
                self.assertEqual(image.get_attribute('data-journal-placement'),moved)
                # Pressing elsewhere clears every editing handle.
                image.click()
                expect(page.locator('.journal-photo-resize')).to_be_visible()
                page.locator('body').click(position={'x':2,'y':2})
                expect(page.locator('.journal-media-overlay')).to_be_hidden()
                expect(page.locator('[data-journal-selected]')).to_have_count(0)
                image.click()
                menu.click()
                page.get_by_role('button',name='본문 배치',exact=True).click()
                self.assertIsNone(image.get_attribute('data-journal-placement'))
                page.get_by_role('button',name='선택 항목 삭제').click()
                expect(image).to_have_count(0)
                self.assertEqual(page.evaluate('pic.text'),'A lovely morning in the garden.')
                # The phone gallery can select more than one picture, including
                # a full-size original over the previous 2 MiB input limit.
                from io import BytesIO
                from random import Random
                from PIL import Image
                original=BytesIO()
                Image.frombytes('RGB',(1500,1500),Random(42).randbytes(1500*1500*3)).save(original,'PNG')
                self.assertGreater(len(original.getvalue()),2*1024*1024)
                with page.expect_file_chooser() as chooser:
                    page.get_by_role('button',name='사진',exact=True).click()
                chooser.value.set_files([
                    {'name':'phone.png','mimeType':'image/png','buffer':original.getvalue()},
                    {'name':'garden.png','mimeType':'image/png','buffer':picture_png}])
                expect(image).to_have_count(2,timeout=15000)
                self.assertTrue(image.evaluate_all("imgs=>imgs.every(i=>i.src.startsWith('data:image/jpeg;')&&i.src.length<=145000)"))
                self.assertEqual(page.evaluate('pic.text'),'A lovely morning in the garden.')
                self.assertEqual(len(clean_diary_rich(page.evaluate('pic.rich'))[0].split('data-journal-photo='))-1,2)
                # Desktop uses the same native file chooser, retaining the
                # existing three-photo storage cap.
                page.set_viewport_size({'width':1366,'height':850})
                with page.expect_file_chooser() as chooser:
                    page.get_by_role('button',name='사진',exact=True).click()
                chooser.value.set_files([{'name':'a.png','mimeType':'image/png','buffer':picture_png},
                                         {'name':'b.png','mimeType':'image/png','buffer':picture_png}])
                expect(image).to_have_count(3)
                expect(page.get_by_text('본문 최대 3장',exact=False)).to_be_visible()
                self.assertEqual(page.evaluate('pic.text'),'A lovely morning in the garden.')
                page.evaluate("""rich=>{const copy=diaryRichPicture(node('textarea'),{original:pic.text,rich},()=>{},()=>true);document.querySelector('main').append(copy.root)}""",clean_diary_rich(page.evaluate('pic.rich')))
                restored=page.get_by_role('textbox',name='영어 일기').last.locator('[data-journal-sticker=bounce]')
                expect(restored).to_have_count(1)
                expect(restored).to_have_attribute('data-journal-placement',placement)
                expect(restored).to_have_css('position','absolute')
                # Topic/example pictures use the same native picker but the
                # existing single-photo/2 MiB storage policy.
                page.evaluate("""()=>{
                  const text=node('textarea');text.value='Topic example';text.maxLength=2000;
                  const field=pictureField(text,'',-1,()=>{},()=>true);
                  field.root.id='topic-photo-fixture';document.querySelector('main').append(field.root)
                }""")
                topic=page.locator('#topic-photo-fixture')
                with page.expect_file_chooser() as chooser:
                    topic.get_by_role('button',name='사진 삽입').click()
                self.assertFalse(chooser.value.is_multiple())
                self.assertEqual(chooser.value.element.get_attribute('accept'),'image/*')
                chooser.value.set_files(dict(name='topic.png',mimeType='image/png',buffer=picture_png))
                expect(topic.locator('img')).to_be_visible()
                topic.get_by_role('button',name='사진 삭제').click()
                expect(topic.locator('img')).to_have_count(0)
                self.assertEqual(errors,[])
            finally:
                browser.close()

    def test_journal_editor_controls_align_without_overflow(self):
        import re
        source=(ROOT/'static/index.html').read_text(encoding='utf-8')
        styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source))
        diary=student_diary_source()
        styles+=journal_style_blocks()
        markup="""<main class="wrap"><section id="studentJournalPage" class="diary-compact-dialog">
            <div class="journal-heading month diary-editor-heading"><div class="community-page-heading"><h2>Daily Blessing</h2><span class="community-intro">일상과 생각을 영어로</span></div><div class="journal-heading-actions diary-date-row"><span class="journal-date-picker"><input type="date" value="2026-12-18"><span>2026-12-18</span></span><button class="primary">새 일기</button></div><button class="secondary journal-writing-focus" data-study-icon="maximize" aria-pressed="false" aria-label="집중 모드">⛶</button></div>
            <div class="journal-media-tools"><label class="check"><input type="checkbox"><span>자유 주제</span></label><details class="journal-picker journal-mood"><summary class="journal-media-action">🙂 Mood</summary></details><button class="secondary">사진</button><button class="secondary">다꾸</button></div>
            <div class="journal-practice-heading"><div class="diary-title-field"><textarea rows="1" aria-label="Title (Topic)"></textarea></div>
            <div class="journal-music"><div class="journal-song-editor journal-music-player"><button class="journal-song" aria-pressed="false" aria-label="Last Tram 미리 듣기"><span aria-hidden="true"></span></button><button class="journal-song-title" aria-haspopup="dialog">Last Tram</button></div></div></div>
            <div class="journal-practice-workspace"><div class="journal-practice-source"><div class="diary-writing-heading">
            <div class="journal-switch"><button data-version="original">원문</button><button data-version="corrected">교정문</button><button data-version="compare">비교</button></div><h3 hidden>Writing</h3>
            <details class="journal-format study-edit-disclosure"><summary data-study-icon="tools" aria-label="편집 도구">편집</summary><div class="diary-rich-toolbar"><button>B</button><button>I</button><select aria-label="글꼴"><option>Georgia</option></select></div></details>
            </div><div class="diary-rich-wrap"><div class="diary-rich-editor" contenteditable="true" aria-label="영어 일기"></div></div></div></div>
            <div class="board-actions diary-study-actions"><div class="journal-editor-meta"><div class="journal-correction-actions">
            <button class="secondary diary-ai-correction">AI 다듬기</button>
            <button class="secondary journal-practice-toggle study-practice-toggle" aria-label="Practice"><span>Practice</span></button></div></div></div>
            <div class="journal-music"><dialog class="music-sheet"><div class="music-heading"><button class="music-cancel">취소</button><h3>음악 선택</h3><button class="music-confirm" hidden>완료</button></div><input type="search" placeholder="Search songs or artists"><div class="music-filters"></div></dialog></div></section></main>"""
        # Strip the retired control independently of the attached music fixture;
        # music and journal editor changes can be merged in either order.
        markup=markup.replace('<label class="check"><input type="checkbox"><span>자유 주제</span></label>','')
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width,height in ((320,800),(390,800),(667,375),(768,800),(844,390),(1024,768),(1440,800),(1920,1080)):
                    page=browser.new_page(viewport={'width':width,'height':height})
                    page.set_content(styles+markup)
                    entry_title=page.get_by_role('textbox',name='Title (Topic)')
                    entry_title.fill('A quiet morning')
                    expect(entry_title).to_have_css('font-size','23px')
                    expect(entry_title).to_have_css('font-weight','400')
                    self.assertTrue(entry_title.evaluate("""el=>{
                        const row=el.closest('.journal-practice-heading'), a=el.getBoundingClientRect(),
                              b=row.querySelector('.journal-music-player').getBoundingClientRect();
                        const whole=row.getBoundingClientRect();
                        return b.top>=a.bottom && b.height>=44 &&
                            Math.abs(a.width-whole.width)<=1 &&
                            (innerWidth<600?Math.abs(b.left+10-whole.left)<=1:b.right<=whole.right+1) &&
                            el.scrollHeight<=el.clientHeight+1 && el.scrollWidth<=el.clientWidth+1;
                    }"""),width)
                    expect(page.locator('.diary-rich-editor')).to_have_css('font-size','18px')
                    result=page.evaluate("""width=>{
                        const errors=[],box=e=>e.getBoundingClientRect(),mid=r=>(r.top+r.bottom)/2;
                        if(document.querySelector('.journal-media-tools input[type=checkbox]'))errors.push('retired free topic checkbox');
                        for(const row of document.querySelectorAll('.diary-editor-heading,.diary-date-row,.journal-media-tools,.diary-writing-heading')){
                            const outer=box(row),children=[...row.children].filter(e=>e.getClientRects().length);
                            if(row.scrollWidth>row.clientWidth+2)errors.push('row overflow: '+row.className+' '+row.scrollWidth+'/'+row.clientWidth);
                            for(const child of children){
                                const r=box(child);
                                if(r.left<outer.left-1||r.right>outer.right+1)errors.push('child overflow');
                                if(width>=1024&&Math.abs(mid(r)-mid(outer))>2)errors.push('desktop vertical misalignment');
                            }
                        }
                        if(width>=768&&box(document.querySelector('.journal-media-tools button')).width>180)errors.push('stretched media button');
                        if(width>=1024&&Math.abs(mid(box(document.querySelector('.diary-editor-heading h2')))-mid(box(document.querySelector('.diary-date-row'))))>2)errors.push('date not aligned with title');
                        if(width<=760&&box(document.querySelector('.diary-date-row')).top<box(document.querySelector('.diary-editor-heading h2')).bottom-1)errors.push('mobile date overlaps title');

                        return errors;
                    }""",width)
                    self.assertEqual(result,[],f'Viewport {width}: {result}')
                    page.locator('.journal-format>summary').click()
                    self.assertTrue(page.locator('.diary-rich-toolbar').evaluate("e=>e.scrollWidth<=e.clientWidth+1"),f'Opened editor toolbar at {width}px')
                    page.locator('.journal-format>summary').click()
                    music_errors=page.evaluate("""width=>{
                        const sheet=document.querySelector('.music-sheet'),filters=sheet.querySelector('.music-filters');
                        for(const label of ['All','K-Pop','Pop','Studio','Favorites','Recent','Jazz','Bossa Nova','Lo-fi','Classical','Happy','Calm','Rainy','Acoustic','Worship']){
                            const button=document.createElement('button');button.className='music-length';button.textContent=label;filters.append(button);
                        }
                        sheet.showModal();
                        const box=e=>e.getBoundingClientRect(),outer=box(filters),errors=[];
                        const chips=[...filters.children];
                        if(filters.scrollWidth>filters.clientWidth+2)errors.push('horizontal music overflow');
                        if(getComputedStyle(filters).display!=='grid')errors.push('music filter grid missing');
                        if(new Set(chips.map(c=>Math.round(box(c).top))).size<2)errors.push('no music filter wrapping');
                        for(const chip of chips){
                            const r=box(chip);
                            if(r.left<outer.left-1||r.right>outer.right+1||chip.scrollWidth>chip.clientWidth+1)errors.push('music chip outside row or clipped');
                            if(width<=760&&r.height<43)errors.push('small music chip touch target');
                        }
                        if(getComputedStyle(sheet.querySelector('.music-cancel')).whiteSpace!=='nowrap')errors.push('cancel label wraps');
                        if(box(sheet).height>innerHeight+1)errors.push('dialog exceeds viewport height');
                        return errors;
                    }""",width)
                    self.assertEqual(music_errors,[],f'Music viewport {width}x{height}: {music_errors}')
                    page.close()
            finally:
                browser.close()

    def test_journal_practice_fullscreen_fills_viewport_and_controls_wrap(self):
        import re
        shell=(ROOT/'static/index.html').read_text(encoding='utf-8')
        styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',shell))
        diary=student_diary_source()
        styles+=journal_style_blocks()
        markup="""<main class="wrap"><section id="studentJournalPage" class="diary-compact-dialog">
        <div class="diary-editor-heading">Daily Blessing</div>
        <div class="journal-practice-workspace"><section class="journal-lesson">
        <div class="journal-switch">
        <label class="study-reading-size">Aa<select aria-label="읽기 글자 크기"><option>22px</option><option>96px</option></select></label>
        <button class="secondary journal-practice-focus" data-study-icon="maximize" aria-label="전체화면">전체화면</button>
        <button class="secondary study-shadow-toggle" data-action-icon="practice" data-practice="Shadowing" aria-pressed="false">Shadowing</button>
        </div><div class="diary-study-flow"><div class="diary-shadowing-section"><div class="diary-playback-toolbar reader-control-dock shadow-control-dock study-single-row">
        <div class="reader-dock-row"><span>1 / 2</span><div class="learning-actions"><button class="diary-record-icon">●</button><button class="speech-control-icon">■</button><button class="speech-control-icon">▶</button></div>
        <details class="reader-dock-settings"><summary data-study-icon="settings" aria-label="쉐도잉 재생 설정">재생 설정</summary></details></div>
        <div class="diary-seek"><input type="range"><span>0:00 / 0:00</span><button class="speech-skip">−10s</button><button class="speech-skip">+10s</button></div></div>
        <div class="journal-practice-source"><p>Hello!</p></div></div></div>
        </section></div></section></main>"""
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width,height in ((320,740),(390,844),(1440,900)):
                    with self.subTest(width=width):
                        page=browser.new_page(viewport={'width':width,'height':height})
                        page.set_content(styles+markup)
                        row=page.locator('.journal-lesson>.journal-switch')
                        button=row.get_by_role('button',name='전체화면',exact=True)
                        expect(button).to_be_visible()
                        for active in (False,True):
                            if active:
                                page.locator('#studentJournalPage').evaluate("e=>e.classList.add('practice-focus','writing-focus')")
                                button.evaluate("e=>{e.textContent='전체화면 종료';e.setAttribute('aria-label','전체화면 종료');e.dataset.studyIcon='minimize'}")
                                bounds=page.locator('#studentJournalPage').bounding_box()
                                for key,value in (('x',0),('y',0),('width',width),('height',height)):
                                    self.assertAlmostEqual(bounds[key],value,delta=2)
                                expect(page.locator('.diary-editor-heading')).to_be_hidden()
                            self.assertTrue(row.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                            self.assertTrue(row.evaluate("""e=>{const r=e.getBoundingClientRect();return [...e.children].every(c=>{const b=c.getBoundingClientRect();return b.left>=r.left-1&&b.right<=r.right+1})}"""))
                            self.assert_shadow_alignment(row.locator('.study-shadow-toggle'))
                            dock=page.locator('.diary-playback-toolbar')
                            self.assertTrue(dock.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                            settings=dock.get_by_label('쉐도잉 재생 설정')
                            expect(settings).to_have_css('font-size','0px')
                            self.assertTrue(settings.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                            target=row.locator('.journal-practice-focus')
                            expect(row.get_by_role('button',name='전체화면 종료' if active else '전체화면',exact=True)).to_be_visible()
                            self.assertAlmostEqual(target.bounding_box()['width'],44,delta=1)
                            self.assertGreaterEqual(target.bounding_box()['height'],44)
                            self.assertTrue(target.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                        page.close()
            finally:
                browser.close()

    def test_pdf_shared_pointer_coordinates_and_toolbar_overflow(self):
        source=(ROOT/'frontend/js/study-source.js').read_text(encoding='utf-8')
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':390,'height':844})
                page.set_content('<div id="surface" style="width:200px;height:400px"></div><div id="quick" style="width:90px;display:flex"></div><div id="menu"><button id="a">A</button><button id="b">B</button><button id="c">C</button></div>')
                page.add_script_tag(content=source)
                page.evaluate("""()=>{window.points=[];const surface=document.querySelector('#surface');surface.addEventListener('pointerdown',e=>points.push([e.pointerType,pdfNormalizedPoint(surface,e)]));for(const pointerType of ['mouse','touch','pen']){const r=surface.getBoundingClientRect();surface.dispatchEvent(new PointerEvent('pointerdown',{pointerType,clientX:r.left+50,clientY:r.top+200}))}
                window.overflow=createStudyToolOverflow({host:document.querySelector('#quick'),items:[...document.querySelectorAll('#menu button')].map(node=>({node,width:44})),enabled:()=>true});window.overflow.refresh();}""")
                self.assertEqual(page.evaluate('points'),[[kind,{'x':.25,'y':.5}] for kind in ('mouse','touch','pen')])
                page.wait_for_function("document.querySelector('#quick').children.length===1")
                page.evaluate("document.querySelector('#quick').style.width='150px'")
                page.wait_for_function("document.querySelector('#quick').children.length===3")
                page.evaluate("document.querySelector('#quick').style.width='40px'")
                page.wait_for_function("document.querySelector('#menu').children.length===3")
                self.assertEqual(page.locator('#menu button').evaluate_all('els=>els.map(e=>e.id)'),['a','b','c'])
                page.evaluate("""()=>{document.body.insertAdjacentHTML('beforeend','<div id="quick2" style="width:150px;display:flex"></div><div id="menu2"><button id="wide">Wide</button><button id="small">Small</button></div>'); const nodes=[...document.querySelectorAll('#menu2 button')];window.secondOverflow=createStudyToolOverflow({host:document.querySelector('#quick2'),items:nodes.map((node,i)=>({node,width:i?44:198})),enabled:()=>true});window.secondOverflow.refresh();}""")
                page.evaluate("()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))")
                self.assertEqual(page.locator('#quick2 > button').count(),0)
                self.assertEqual(page.locator('#menu2 button').evaluate_all('els=>els.map(e=>e.id)'),['wide','small'])
            finally:
                browser.close()

    def test_reader_speed_labels_do_not_wrap(self):
        import re
        source=(ROOT/'static/index.html').read_text(encoding='utf-8')
        styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source))
        markup=(ROOT/'frontend/pages/teacher-reader.html').read_text(encoding='utf-8')
        markup=markup.replace('class="hidden" id="teacherReaderPage"', 'id="teacherReaderPage"',1)
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width in (320,390,768,1024,1440):
                    page=browser.new_page(viewport={'width':width,'height':800})
                    page.set_content(styles+'<main class="wrap">'+markup+'</main>')
                    page.evaluate("""() => {
                        const root=document.querySelector('#teacherReaderPage');
                        const toolbar=root.querySelector('.reader-toolbar');
                        const dock=document.createElement('div');
                        dock.className='reader-inline-controls reader-control-dock document-reader-dock';
                        toolbar.before(dock);dock.append(toolbar,root.querySelector('.reader-progress'));
                        root.querySelector('#readerVoice').add(new Option('Ava · Female · US · Multilingual','azure:ava'));
                        root.querySelector('#readerTransport').innerHTML='<button>Play/Pause</button><button>Stop</button>';
                        dock.insertAdjacentHTML('afterend','<div class="reader-control-dock study-mini-dock reader-dock-active"><div class="mini-settings"><label>속도<input type="range"></label><label>음성<select><option>Ava · Female · US · Multilingual</option></select></label></div></div>');
                    }""")
                    result=page.evaluate("""() => {
                        const toolbar=document.querySelector('.reader-toolbar');
                        const fields=[...toolbar.querySelectorAll('.reader-field')];
                        const bounds=e=>e.getBoundingClientRect();
                        const overlap=(a,b)=>Math.min(a.right,b.right)-Math.max(a.left,b.left)>1 && Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>1;
                        const inside=(a,b)=>a.left>=b.left-1 && a.right<=b.right+1 && a.top>=b.top-1 && a.bottom<=b.bottom+1;
                        const errors=[];
                        for(const field of fields){
                            const outer=bounds(field);
                            if(getComputedStyle(field).display!=='grid')errors.push('not grid: '+field.textContent);
                            const children=[...field.children];
                            for(const child of children){
                                if(!inside(bounds(child),outer))errors.push('outside field: '+child.id);
                            }
                            for(let i=0;i<children.length;i++)for(let j=i+1;j<children.length;j++){
                                if(overlap(bounds(children[i]),bounds(children[j])))errors.push('overlapping field children: '+field.textContent);
                            }
                        }
                        const controls=[...toolbar.children];
                        for(let i=0;i<controls.length;i++)for(let j=i+1;j<controls.length;j++){
                            if(overlap(bounds(controls[i]),bounds(controls[j])))errors.push('overlapping toolbar controls');
                        }
                        const slider=document.querySelector('.mini-settings input');
                        const label=slider.closest('label');
                        if(!inside(bounds(slider),bounds(label)))errors.push('floating slider outside label');
                        if(getComputedStyle(label).whiteSpace!=='nowrap')errors.push('floating label wraps');
                        const text=document.createRange();text.selectNode(label.firstChild);
                        if(overlap(text.getBoundingClientRect(),bounds(slider)))errors.push('floating label overlaps slider');
                        return errors;
                    }""")
                    self.assertEqual(result,[],f'Viewport {width}: {result}')
                    for role in ('studio-member-nav','teacher-workspace'):
                        page.evaluate("""role => {
                            document.body.className=role;
                            document.querySelector('#studentReaderBack').hidden=role==='teacher-workspace';
                        }""",role)
                        header_errors=page.evaluate("""width => {
                            const hero=document.querySelector('.reader-hero');
                            const bounds=e=>e.getBoundingClientRect();
                            const visible=e=>!!e.getClientRects().length;
                            const heading=hero.querySelector('h1');
                            const buttons=[...hero.querySelectorAll('.reader-document-actions > button,#readerAddToggle')].filter(visible);
                            const inside=(a,b)=>a.left>=b.left-1 && a.right<=b.right+1 && a.top>=b.top-1 && a.bottom<=b.bottom+1;
                            const middle=r=>(r.top+r.bottom)/2;
                            const outer=bounds(hero), title=bounds(heading);
                            const errors=[];
                            // Portrait phones give the title row to the open document.
                            if(title.width>1&&!inside(bounds(heading.querySelector('svg')),title))errors.push('title icon clipped');
                            for(const b of buttons){
                                const box=bounds(b);
                                if(!inside(box,outer))errors.push('header overflow: '+b.id);
                                if(width>=1024 && Math.abs(middle(box)-middle(title))>2)errors.push('header not on one row: '+b.id);
                                if(width<=620 && box.height<43)errors.push('small touch target: '+b.id);
                            }
                            if(width>=1024 && bounds(document.querySelector('#readerAddToggle')).width>outer.width*.35)errors.push('stretched add menu');
                            const highlight=document.querySelector('.reader-highlight-tools');
                            const hb=bounds(highlight.querySelector('button')), palette=bounds(highlight.querySelector('fieldset'));
                            if(!inside(hb,bounds(highlight))||!inside(palette,bounds(highlight)))errors.push('highlight group overflow');
                            if(width>=390 && Math.abs(middle(hb)-middle(palette))>2)errors.push('highlight and color palette separated');
                            return errors;
                        }""",width)
                        self.assertEqual(header_errors,[],f'Viewport {width}, {role}: {header_errors}')
                    page.close()
            finally:
                browser.close()

    def test_shared_reading_highlight_clears_floating_player(self):
        # Same viewport routine serves plain passages, original rich source ranges
        # and the document Reader; the player remains stationary while text scrolls.
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True)
            try:
                page=browser.new_page(viewport={'width':390,'height':420})
                page.set_content("""<style>body{margin:0}.pane{height:240px;width:340px;overflow:auto}
                p{height:28px;margin:0}.study-mini-dock{position:fixed;top:90px;left:0;width:340px;height:60px;background:white;z-index:10}
                .speech-word-active{background:yellow}</style>
                <div class="pane" id="pane"><div id="source"></div></div>
                <div class="reader-control-dock study-mini-dock" id="overlay">Player</div>""")
                page.add_script_tag(content=(ROOT/'frontend/js/study-source.js').read_text(encoding='utf-8'))
                page.evaluate("""()=>{
                    const source=document.querySelector('#source');
                    source.innerHTML=Array.from({length:30},(_,i)=>'<p>Word '+i+'</p>').join('');
                    const text=[...source.children].map(p=>p.textContent).join(' ');
                    const highlighter=visibleSpeechHighlighter([source],text);
                    highlighter.show(text.indexOf('Word 4'));
                }""")
                result=page.evaluate("""()=>{
                    const range=Array.from(CSS.highlights.get('studio-reading-active'))[0], r=range.getBoundingClientRect(), o=document.querySelector('#overlay').getBoundingClientRect();
                    return {scroll:document.querySelector('#pane').scrollTop,visible:r.bottom<=o.top||r.top>=o.bottom,onscreen:r.top>=0&&r.bottom<=240};
                }""")
                self.assertGreater(result['scroll'],0)
                self.assertTrue(result['visible'])
                self.assertTrue(result['onscreen'])
            finally:
                browser.close()

    def test_shared_playback_controls_have_clear_roles_and_fit(self):
        import re
        source=(ROOT/'static/index.html').read_text(encoding='utf-8')
        styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source))
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width in (320,390,1024):
                    page=browser.new_page(viewport={'width':width,'height':800})
                    page.set_content(styles+"""<main class="wrap"><div class="reader-control-dock shadow-control-dock">
                    <div class="reader-dock-row"><div class="learning-actions">
                    <button class="secondary speech-control-icon" data-speech-action="play" data-playback-state="stopped">▶</button>
                    <button class="secondary speech-control-icon" data-speech-action="stop" disabled>■</button>
                    <button class="secondary practice-record diary-record-icon" aria-label="녹음"></button>
                    </div><label>속도<select><option>1×</option></select></label>
                    <label>음성<select aria-label="영어 음성"><option>Google US English (preferred)</option></select></label>
                    <details class="reader-dock-settings"><summary>설정</summary><label>음량<input type="range"></label>
                    </details><button class="secondary study-dock-toggle" data-study-icon="float" aria-pressed="false">플로팅 플레이어 켜기</button></div>
                    <div class="diary-seek"><input type="range"><span>0:00 / 0:00</span>
                    <button class="secondary speech-skip">−10s</button><button class="secondary speech-skip">+10s</button></div>
                    </div></main>""")
                    result=page.evaluate("""()=>{
                        const dock=document.querySelector('.reader-control-dock'),play=dock.querySelector('[data-speech-action=play]'),stop=dock.querySelector('[data-speech-action=stop]'),record=dock.querySelector('.practice-record');
                        const css=e=>getComputedStyle(e);
                        const colors=[play,stop,record].map(e=>css(e).backgroundColor);
                        return {different:new Set(colors).size===3,playInk:css(play).color,disabledOpacity:css(stop).opacity,
                          skip:[...dock.querySelectorAll('.speech-skip')].every(e=>css(e).whiteSpace==='nowrap'&&e.scrollWidth<=e.clientWidth+1),
                          fits:dock.scrollWidth<=dock.clientWidth+1};
                    }""")
                    self.assertTrue(result['different'],(width,result))
                    self.assertEqual(result['playInk'],'rgb(52, 64, 84)')
                    play=page.locator('[data-playback-state="stopped"]')
                    expect(play).to_have_css('background-color','rgb(255, 255, 255)')
                    play.evaluate("e=>{e.dataset.speechAction='pause';e.dataset.playbackState='playing'}")
                    playing=page.locator('[data-playback-state="playing"]')
                    expect(playing).to_have_css('background-color','rgb(54, 91, 64)')
                    expect(playing).to_have_css('color','rgb(255, 255, 255)')
                    playing.evaluate("e=>{e.dataset.speechAction='play';e.dataset.playbackState='paused'}")
                    expect(page.locator('[data-playback-state="paused"]')).to_have_css('background-color','rgb(255, 255, 255)')
                    self.assertEqual(result['disabledOpacity'],'1')
                    self.assertTrue(result['skip'],(width,result))
                    self.assertTrue(result['fits'],(width,result))
                    expect(page.locator('.study-dock-toggle')).to_be_visible()
                    page.locator('.reader-dock-settings summary').click()
                    expect(page.locator('.study-dock-toggle')).to_be_visible()
                    page.close()
            finally:
                browser.close()

    def test_study_disclosure_restores_mode_specific_state(self):
        # The same state machine manages document tools, playback settings and rich editors.
        # Focus must collapse even if landscape has already entered compact mode.
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':1024,'height':800})
                page.set_content('<section id="surface"><details open id="tools"><summary>Edit</summary><input value="draft"></details></section>')
                page.add_script_tag(content=study_layout_helpers())
                def sync():
                    return page.evaluate("""()=> {
                        const d=document.getElementById('tools');
                        const mode=studyLayoutMode(d,shallowStudyMedia);
                        syncStudyDisclosureMode(d,mode);
                        return [mode,d.open,d.querySelector('input').value];
                    }""")
                self.assertEqual(sync(),['normal',True,'draft'])
                page.set_viewport_size({'width':844,'height':360})
                self.assertEqual(sync(),['compact',False,'draft'])
                page.locator('#tools summary').click()
                self.assertEqual(sync(),['compact',True,'draft'])
                page.locator('#surface').evaluate("e=>e.classList.add('note-fullscreen')")
                self.assertEqual(sync(),['focus',False,'draft'])
                page.locator('#surface').evaluate("e=>e.classList.remove('note-fullscreen')")
                self.assertEqual(sync(),['compact',True,'draft'])
                page.set_viewport_size({'width':1024,'height':800})
                self.assertEqual(sync(),['normal',True,'draft'])
                # Rotate during focus. A previously open normal toolbar is restored
                # only when the normal mode is reached again.
                page.locator('#surface').evaluate("e=>e.classList.add('writing-focus')")
                self.assertEqual(sync(),['focus',False,'draft'])
                page.set_viewport_size({'width':844,'height':360})
                self.assertEqual(sync(),['focus',False,'draft'])
                page.locator('#surface').evaluate("e=>e.classList.remove('writing-focus')")
                self.assertEqual(sync(),['compact',False,'draft'])
                page.set_viewport_size({'width':1024,'height':800})
                self.assertEqual(sync(),['normal',True,'draft'])
            finally:
                browser.close()

    def test_accessible_journal_practice_source_is_compact_and_scalable(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        runtime=(ROOT/'frontend/js/study-runtime.js').read_text()
        helper=runtime[runtime.index('function studyReadingSizeControl('):runtime.index('// Portrait width,')]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width,height in ((320,800),(390,844),(768,1024),(1366,900)):
                    page=browser.new_page(viewport={'width':width,'height':height})
                    page.set_content(styles+"""<main class="wrap"><section id="studentJournalPage" class="diary-compact-dialog">
                    <div class="journal-heading month diary-editor-heading"><div class="community-page-heading">
                      <h2>Daily Blessing</h2><span class="community-intro">일상과 생각을 영어로</span>
                    </div></div>
                    <div class="journal-practice-workspace"><section class="journal-lesson">
                    <div class="journal-switch">
                    <button class="secondary journal-practice-focus" data-study-icon="maximize" aria-label="전체화면">전체화면</button>
                    <button class="secondary study-shadow-toggle" data-action-icon="practice" data-practice="Shadowing" aria-pressed="false">Shadowing</button></div>
                    <div class="diary-study-flow"><section class="diary-reading-section">
                    <div class="learning-practice diary-speech-compact"><div class="reader-control-dock"><div class="reader-dock-row"><div class="learning-actions"><button class="speech-control-icon">▶</button></div></div></div>
                    <div class="journal-practice-source"><div class="diary-rich-editor">Hello.</div></div></div></section></div></section></div></section></main>""")
                    page.add_script_tag(content="""const qaIdentity=()=>'student:fixture';const storage=new Map();Object.defineProperty(window,'localStorage',{configurable:true,value:{getItem:k=>storage.get(k),setItem:(k,v)=>storage.set(k,v),removeItem:k=>storage.delete(k)}});"""+helper+"""const root=document.querySelector('.diary-rich-editor');const size=studyReadingSizeControl(()=>[root]);document.querySelector('.journal-switch').prepend(size.element);size.refresh();""")
                    title=page.locator('.diary-editor-heading h2')
                    self.assertEqual(title.evaluate("e=>getComputedStyle(e).fontWeight"),'400')
                    expect(title).to_have_css('font-size','24px' if width<=700 else '28px')
                    editor=page.locator('.diary-rich-editor')
                    self.assertEqual(editor.evaluate("e=>getComputedStyle(e).fontSize"),'18px')
                    self.assertLess(editor.bounding_box()['height'],100)
                    dock=page.locator('.reader-control-dock').bounding_box()
                    self.assertGreaterEqual(editor.bounding_box()['y'],dock['y']+dock['height']-1)
                    self.assertLessEqual(editor.bounding_box()['y']-dock['y']-dock['height'],12)
                    self.assertGreaterEqual(page.locator('.speech-control-icon').bounding_box()['height'],44)
                    page.get_by_label('읽기 글자 크기').select_option('96')
                    self.assertEqual(editor.evaluate("e=>getComputedStyle(e).fontSize"),'96px')
                    self.assert_shadow_alignment(page.locator('.journal-switch .study-shadow-toggle'))
                    page.evaluate("size.refresh()")
                    self.assertEqual(page.get_by_label('읽기 글자 크기').input_value(),'96')
                    self.assertTrue(page.evaluate("document.documentElement.scrollWidth<=innerWidth+2"))
                    page.close()
            finally:
                browser.close()

    def test_journal_correction_marks_keep_the_passage_typeface(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        with sync_playwright() as p, p.chromium.launch(headless=True) as browser:
            page=browser.new_page(viewport={'width':390,'height':844})
            page.set_content(styles+"""<main class="wrap"><section id="studentJournalPage">
                <div class="journal-comparison">
                    <section class="journal-compare-original"><h3><span class="journal-compare-word">Before</span></h3><span class="journal-diff studio-readable-source"><del>h</del>ello</span></section>
                    <section class="journal-compare-changes"><h3><span class="journal-compare-word">After</span></h3><span class="journal-diff studio-readable-source"><ins>H</ins>ello</span></section>
                </div>
                <section class="journal-learning-points"><h3>Learning Points</h3>
                    <div class="journal-fix-change"><span><del>h</del>ello</span><span>→</span><span><ins>H</ins>ello</span></div>
                </section></section></main>""")
            for heading in page.locator('#studentJournalPage :is(h3,h4)').all():
                expect(heading).to_have_css('font-weight','400')
                expect(heading).to_have_css('font-family',re.compile('Georgia'))
            # The titles share the colors of the removed/added marks.
            for word,background,color in (
                ('Before','rgb(255, 229, 229)','rgb(137, 54, 56)'),
                ('After','rgb(219, 232, 251)','rgb(27, 69, 132)'),
            ):
                heading=page.get_by_role('heading',name=word,exact=True)
                label=heading.locator('.journal-compare-word')
                expect(label).to_have_text(word)
                expect(label).to_have_css('background-color',background)
                expect(label).to_have_css('color',color)
                for prop in ('font-family','font-size','font-weight'):
                    expect(label).to_have_css(prop,heading.evaluate('(el,prop)=>getComputedStyle(el).getPropertyValue(prop)',prop))
                expect(heading).to_have_css('background-color','rgba(0, 0, 0, 0)')
            for mark in page.locator('#studentJournalPage :is(ins,del)').all():
                family=mark.evaluate('el=>getComputedStyle(el.parentElement).fontFamily')
                self.assertIn('Georgia',family)
                expect(mark).to_have_css('font-family',family)

    def test_landscape_mobile_shared_reading_surfaces(self):
        import re
        source=(ROOT/'static/index.html').read_text(encoding='utf-8')
        styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source))
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width,height in ((740,320),(844,360),(915,412)):
                    page=browser.new_page(viewport={'width':width,'height':height})
                    page.set_content(styles+"""<main class="wrap">
                    <section id="studentMaterialsPage" class="learning-list-collapsed"><div class="student-material-grid"><aside class="student-material-list">List</aside><div id="studentMaterialPreview"><p class="material-reading-text">Readable lesson material.</p></div></div></section>
                    <section id="adminAllNotesPage" class="learning-list-collapsed"><div class="teacher-split"><aside class="teacher-list-pane">Notes</aside><div id="adminNotePreview"><p class="lesson-note-main">Readable lesson note.</p></div></div></section>
                    <section id="studentJournalPage"><div class="diary-rich-editor" contenteditable="true">My journal</div></section>
                    <section id="sevenBeatitudes"><article class="diary-feed-post"><p class="diary-feed-body">Shared journal.</p></article></section>
                    <section id="dailyBeatitudes"><article class="daily-post"><p class="daily-text">Shared post.</p></article></section>
                    </main>""")
                    for selector in ('.student-material-list','.teacher-list-pane'):
                        expect(page.locator(selector)).to_be_hidden()
                    for selector in ('.material-reading-text','.lesson-note-main','.diary-rich-editor','.diary-feed-body','.daily-text'):
                        element=page.locator(selector)
                        expect(element).to_be_visible()
                        self.assertGreaterEqual(element.evaluate("e=>parseFloat(getComputedStyle(e).fontSize)"),16,(width,selector))
                        self.assertTrue(element.evaluate("e=>e.scrollWidth<=e.clientWidth+2"),(width,selector))
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),width)
                    page.close()
            finally:
                browser.close()

    def test_learning_task_compact_actions_wrap_on_mobile(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        markup=(ROOT/'frontend/pages/student-learning.html').read_text()
        start=markup.index('<section class="learning-overview-section" id="learningTasks"')
        tasks=markup[start:markup.index('</section>',start)+10].replace(' hidden>','>',1)
        code=learning_tools_source()
        painter=INLINE_FORMS+code[code.index('function paintLearningTasks('):code.index('async function changeLearningTask(')]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width in (320,390,768,1366):
                    page=browser.new_page(viewport={'width':width,'height':820})
                    page.set_content(styles+'<main class="wrap">'+tasks+'</main>')
                    page.add_script_tag(content="""
                        const $=s=>document.querySelector(s);
                        function make(t,c='',text=''){const e=document.createElement(t);e.className=c;e.textContent=text;return e}
                        function button(t,c,fn){const e=make('button',c,t);e.onclick=fn;return e}
                    """+painter)
                    page.evaluate("""()=>paintLearningTasks([{id:'1',text:'An exceptionally long task '+ 'word'.repeat(35),done:false,urgent:true,important:true},{id:'2',text:'Read one page',done:true}])""")
                    result=page.evaluate("""()=>{
                        const form=document.querySelector('#learningTaskForm'),row=document.querySelector('.learning-task-row'),label=row.querySelector('label'),actions=row.querySelector('.learning-task-actions'),input=form.querySelector('input'),add=form.querySelector('button');
                        return {fits:form.scrollWidth<=form.clientWidth+1&&row.scrollWidth<=row.clientWidth+1,grouped:label.getBoundingClientRect().bottom<=actions.getBoundingClientRect().top+1||label.getBoundingClientRect().right<=actions.getBoundingClientRect().left+1,addCompact:add.getBoundingClientRect().width<input.getBoundingClientRect().width,checkbox:label.querySelector('input').getBoundingClientRect().width}
                    }""")
                    self.assertTrue(result['fits'],(width,result))
                    self.assertTrue(result['grouped'],(width,result))
                    self.assertTrue(result['addCompact'],(width,result))
                    self.assertGreaterEqual(result['checkbox'],16)
                    expect(page.locator('button[data-task-priority][aria-pressed=true]')).to_have_count(2)
                    expect(page.locator('#learningTaskForm').get_by_label('Urgent',exact=True)).to_be_visible()
                    expect(page.locator('#learningTaskForm').get_by_label('Important',exact=True)).to_be_visible()
                    # Native disclosure keeps the completion count visible when collapsed.
                    heading=page.locator('#learningTaskDisclosure>summary')
                    height=page.locator('#learningTasks').bounding_box()['height']
                    heading.click()
                    expect(page.locator('#learningTaskForm')).not_to_be_visible()
                    expect(page.locator('#learningTaskCount')).to_have_text('1 / 2 Completed')
                    self.assertLess(page.locator('#learningTasks').bounding_box()['height'],height)
                    heading.click()
                    expect(page.locator('#learningTaskForm')).to_be_visible()
                    # Finished tasks can go out of sight altogether, and come back, without folding the list.
                    toggle=page.locator('#learningTaskDoneToggle')
                    toggle.click()
                    expect(page.locator('.learning-task-row.done')).to_have_count(0)
                    expect(page.locator('.learning-task-recent,.learning-task-completed')).to_have_count(0)
                    expect(page.locator('#learningTaskCount')).to_have_text('1 / 2 Completed')
                    expect(page.locator('#learningTaskForm')).to_be_visible()
                    expect(toggle).to_have_attribute('aria-pressed','true')
                    toggle.click()
                    expect(toggle).to_have_attribute('aria-pressed','false')
                    # Recent completed rows remain visible without opening the archive.
                    expect(page.locator('.learning-task-row:visible')).to_have_count(2)
                    expect(page.locator('.learning-task-recent .learning-task-row')).to_have_count(1)
                    expect(page.locator('.learning-task-completed')).to_have_count(0)
                    self.assertLessEqual(page.locator('.learning-task-row').last.bounding_box()['height'],120 if width<420 else 100)
                    self.assertGreaterEqual(page.locator('.learning-task-label span').first.evaluate("e=>parseFloat(getComputedStyle(e).fontSize)"),17)
                    self.assertGreaterEqual(page.locator('.learning-task-icon').first.bounding_box()['height'],44)
                    expect(page.get_by_role('button',name='수정',exact=True).first).to_be_visible()
                    expect(page.locator('details.learning-task-actions')).to_have_count(0)
                    for name in ('Urgent','Important','수정','마감일 설정','삭제'):
                        expect(page.locator('.learning-task-row').first.get_by_role('button',name=name,exact=True)).to_be_visible()
                    page.close()
            finally:
                browser.close()

    def test_garden_plant_waits_for_its_images_instead_of_showing_a_bare_stem(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        art=(ROOT/'frontend/js/garden-art.js').read_text()
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for points in (3,10,25,38,55,85):
                    page=browser.new_page(viewport={'width':390,'height':844})
                    held=[]
                    page.route('https://garden.test/static/garden/*',lambda route:held.append(route))
                    def serve(route):
                        route.fulfill(path=ROOT/'static/garden'/route.request.url.split('/')[-1].split('?')[0],content_type='image/webp')
                    page.set_content('<base href="https://garden.test/">'+styles+'<main id="plants"></main>')
                    page.add_script_tag(content=art+""";
                        const plants=document.querySelector('#plants');
                        function draw(n){
                            const g=StudioGardenArt.growth('',n,0,null,'garden-catalog');
                            plants.innerHTML=StudioGardenArt.plant(g.stage,g.n,g.cycle,'garden-catalog','x',0,undefined,true)+StudioGardenArt.meter(g);
                        }
                        draw(%d);"""%points)
                    drawings=page.locator('#plants>svg')
                    page.wait_for_timeout(200)
                    self.assertTrue(held)
                    # Every sheet but one of the plant's own has arrived: the stem still may not stand alone.
                    late=page.locator('#plants>.garden-watercolor .garden-crown image').last.get_attribute('href')
                    self.assertEqual(sum(route.request.url.endswith(late) for route in held),1)
                    for route in held:
                        if not route.request.url.endswith(late):serve(route)
                    page.wait_for_timeout(400)
                    self.assertEqual(drawings.first.evaluate('e=>getComputedStyle(e).opacity'),'0',points)
                    self.assertGreater(drawings.first.bounding_box()['height'],0,'The space is kept while loading.')
                    serve(next(route for route in held if route.request.url.endswith(late)))
                    expect(page.locator('.garden-waiting')).to_have_count(0)
                    expect(drawings.first).to_have_css('opacity','1')
                    # Ready artwork is drawn at once when progress refreshes.
                    self.assertEqual(page.evaluate("n=>{draw(n);return plants.querySelectorAll('.garden-waiting').length}",points),0)
                    page.close()
                # A missing image must not hide the plant for good.
                page=browser.new_page()
                page.route('https://garden.test/static/garden/*',lambda r:r.abort())
                page.set_content('<base href="https://garden.test/">'+styles+'<main id="plants"></main>')
                page.add_script_tag(content=art+";document.querySelector('#plants').innerHTML=StudioGardenArt.plant(2,25,0,'garden-catalog');")
                expect(page.locator('#plants>svg')).to_have_css('opacity','1')
            finally:
                browser.close()

    def test_greenhouse_appears_in_one_step_when_every_painting_is_ready(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        body=(ROOT/'frontend/pages/student-learning.html').read_text()
        body=body[body.index('<div id="journeyPanel"'):body.index('<div id="notesPanel"')]
        look=(ROOT/'frontend/shared/greenhouse-look.json').read_text()
        body=body.replace('<!-- STUDIO_INCLUDE:frontend/shared/greenhouse-look.json -->',look)
        tools=learning_tools_source()
        art=(ROOT/'frontend/js/garden-art.js').read_text()+(ROOT/'frontend/js/greenhouse-scene.js').read_text()
        controls=tools[tools.index('let gardenOwner='):tools.index('async function gardenCredit(')]+tools[tools.index('function practiceMetrics('):tools.index('function progressMetric(')]
        def serve(route):
            route.fulfill(path=ROOT/'static/garden'/route.request.url.split('/')[-1].split('?')[0],content_type='image/webp')
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width,sky,late in ((390,'soft','greenhouse-room-stone-wide'),(1366,'soft','greenhouse-room-stone'),(1366,'night-1','greenhouse-lamp'),
                                       (390,'weather','greenhouse-sky-rainbow'),(390,'soft',None),(390,'soft','offline')):
                    with self.subTest(width=width,sky=sky,late=late):
                        page=browser.new_page(viewport={'width':width,'height':900})
                        page.clock.install(time='2026-12-26T12:00:00+09:00')
                        held,asked=[],[]
                        def paint(route):
                            asked.append(route.request.url)
                            if late=='offline':route.abort()
                            elif late and '/'+late+'.webp' in route.request.url:held.append(route)
                            else:serve(route)
                        page.route('https://garden.test/static/garden/*',paint)
                        page.set_content('<base href="https://garden.test/">'+styles+'<main class="wrap"><section id="studentProgress"><section id="myLessons">'+body+'</section></section></main>')
                        page.add_script_tag(content="""
                            const $=s=>document.querySelector(s),local=false;
                            let qaIdentity=()=>'student:example26',answer;
                            """+UI_CONTROLS+"""
                            const sample={points:800,growth_points:55,master_count:4,level:'',counts:{},look:{sky:'%s'}};
                            let learningApi=path=>path==='sky'?Promise.resolve({weather:'rainbow'}):new Promise(done=>answer=()=>done(sample));
                            """%sky+art+controls+';void refreshGarden();')
                        card=page.locator('#learningGarden')
                        # Nothing at all while the data is on its way.
                        expect(card).to_have_css('opacity','0')
                        # The shared paintings do not wait for the member's data.
                        self.assertEqual({name for name in ('leaves','growth') if any('/'+name+'.webp' in url for url in asked)},{'leaves','growth'})
                        page.evaluate('answer()')
                        if late and late!='offline':
                            for _ in range(50):
                                if held:break
                                page.wait_for_timeout(50)
                            self.assertTrue(held,late)
                            page.wait_for_timeout(500)
                            self.assertEqual(card.evaluate('e=>getComputedStyle(e).opacity'),'0','Nothing may appear while one painting is missing.')
                            card.scroll_into_view_if_needed()
                            self.assertFalse(card.evaluate("e=>{const r=e.getBoundingClientRect();return e.contains(document.elementFromPoint(r.x+r.width/2,Math.min(innerHeight-5,r.y+r.height*.7)))}"),'An unseen pot takes no taps.')
                            self.assertGreater(card.bounding_box()['height'],200,'The space is kept while loading.')
                            for route in held:serve(route)
                        # A missing image never hides the Greenhouse for good.
                        page.wait_for_function("!document.querySelector('#learningGarden').classList.contains('greenhouse-loading')")
                        self.assertEqual(page.locator('#learningGarden .garden-waiting').count(),0)
                        page.clock.run_for(400)
                        expect(card).to_have_css('opacity','1')
                        expect(page.locator('#gardenArt')).to_be_visible()
                        expect(page.locator('.greenhouse-plant')).to_have_count(4)
                        page.close()
                # An image that never answers gives way after ten seconds, and a failed load shows its message at once.
                page=browser.new_page(viewport={'width':390,'height':900})
                page.clock.install()
                page.route('https://garden.test/static/garden/*',lambda route:None)
                page.set_content('<base href="https://garden.test/">'+styles+'<main class="wrap"><section id="studentProgress"><section id="myLessons">'+body+'</section></section></main>')
                page.add_script_tag(content="""
                    const $=s=>document.querySelector(s),local=false;
                    let qaIdentity=()=>'student:example26',learningApi=async()=>{throw Error()};
                    """+UI_CONTROLS+art+controls+';void refreshGarden();')
                expect(page.locator('#gardenRetry')).to_be_visible()
                expect(page.locator('#learningGarden')).to_have_css('opacity','1')
                page.evaluate("learningApi=async()=>({points:800,growth_points:55,master_count:4,level:'',counts:{}})")
                page.locator('#gardenRetry').click()
                expect(page.locator('.greenhouse-plant')).to_have_count(4)
                expect(page.locator('#learningGarden')).to_have_class(re.compile('greenhouse-loading'))
                page.clock.run_for(10500)
                expect(page.locator('#learningGarden')).not_to_have_class(re.compile('greenhouse-loading'))
            finally:
                browser.close()

    def test_garden_hover_plain_pot_meanings_and_collection(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        body=(ROOT/'frontend/pages/student-learning.html').read_text()
        body=body[body.index('<div id="journeyPanel"'):body.index('<div id="notesPanel"')]
        tools=learning_tools_source()
        art=(ROOT/'frontend/js/garden-art.js').read_text()+(ROOT/'frontend/js/greenhouse-scene.js').read_text()
        controls=tools[tools.index('let gardenOwner='):tools.index('async function gardenCredit(')]+tools[tools.index('function practiceMetrics('):tools.index('function progressMetric(')]
        teacher=(ROOT/'frontend/js/teacher-workspace.js').read_text()
        teacher=teacher[teacher.index('async function renderTeacherGarden('):teacher.index('async function openStudentLearning(')]
        workspace=(ROOT/'frontend/js/workspace-and-students.js').read_text()
        selection=workspace[workspace.index('function rosterStudent('):workspace.index('function openManagedStudent(')]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':1366,'height':900})
                page.route('https://garden.test/static/garden/*',lambda r:r.fulfill(
                    path=ROOT/'static/garden'/r.request.url.split('/')[-1].split('?')[0],content_type='image/webp'))
                page.set_content('<base href="https://garden.test/">'+styles+
                                 '<main class="wrap"><section id="myLessons">'+body+'</section></main>')
                page.add_script_tag(content="""
                    const $=s=>document.querySelector(s);
                    let owner='student:example26',qaIdentity=()=>owner;
                    """+UI_CONTROLS+"""
                    let sample={points:1555,growth_points:55,master_count:15,today:3,level:'C2',counts:{read:1555}};
                    let learningApi=async()=>sample;
                """+art+controls+';refreshGarden();')
                expect(page.locator('#gardenBloom .garden-name')).to_have_text('Dandelion')
                expect(page.locator('#learningGarden .garden-heading')).to_have_text('')
                expect(page.locator('#learningGarden')).not_to_contain_text('Today ·')
                expect(page.locator('#gardenProgress .garden-leaves>svg')).to_have_count(6)
                meter=page.locator('#gardenProgress .garden-leaves')
                expect(meter).to_have_attribute('aria-label','Full bloom · 4 of 5 buds filled')
                expect(meter.locator('.garden-leaf-wash')).to_have_count(1)
                expect(page.locator('#gardenStage')).to_have_text('Until it blooms')
                page.evaluate("Object.assign(sample,{growth_points:35});refreshGarden()")
                expect(page.locator('#gardenStage')).to_have_text('Until it blooms')
                expect(meter.locator('[data-garden-marker=bloom]')).to_have_count(5)
                page.evaluate("Object.assign(sample,{growth_points:90});refreshGarden()")
                expect(page.locator('#gardenStage')).to_have_text('Until a seed is buried')
                expect(page.locator('#gardenArt .garden-watering-pot')).to_have_count(1)
                expect(page.locator('#gardenArt button')).to_have_attribute('title','Dandelion · Until a seed is buried · 꽃말')
                expect(page.locator('#gardenArt .garden-crown')).to_have_count(0)
                expect(meter.locator('[data-garden-target=buried] image').first).to_have_attribute('href',re.compile(r'^/static/garden/watering-pot\.webp\?v=\d+$'))
                page.evaluate("Object.assign(sample,{growth_points:55});refreshGarden()")
                expect(page.locator('#gardenStage')).to_have_text('Until it blooms')
                page.evaluate("""()=>{
                    const cycle=Array.from({length:14},(_,i)=>16+i).find(i=>StudioGardenArt.variety(owner,i).fruit);
                    Object.assign(sample,{growth_points:65,master_count:cycle});refreshGarden()
                }""")
                expect(page.locator('#gardenStage')).to_have_text('Until it fruits')
                expect(meter.locator('[data-garden-marker=fruit-forming]')).to_have_count(5)
                expect(meter.locator('[data-garden-step="1"] image').first).to_have_attribute('href',re.compile(r'^/static/garden/flowers\.webp\?v=\d+$'))
                expect(meter.locator('[data-garden-step="5"] image').first).to_have_attribute('href',re.compile(r'^/static/garden/fruit\.webp\?v=\d+$'))
                page.evaluate("Object.assign(sample,{growth_points:85});refreshGarden()")
                expect(page.locator('#gardenStage')).to_have_text('Until it seeds')
                expect(meter.locator('[data-garden-marker=fruit-ripening]')).to_have_count(5)
                expect(meter).to_have_attribute('aria-label','Ripening fruit · 2 of 5 fruit ripening stages filled')
                page.evaluate("Object.assign(sample,{growth_points:75,master_count:15});refreshGarden()")
                expect(page.locator('#gardenStage')).to_have_text('Until it seeds')
                expect(page.locator('#gardenBloom .garden-name')).to_have_text('Dandelion')
                expect(meter.locator('[data-garden-marker=pod]')).to_have_count(5)
                self.assertEqual(meter.evaluate("e=>[...new Set([...e.querySelectorAll('image')].map(i=>i.getAttribute('href').split('?')[0]))].sort()"),['/static/garden/kernels.webp','/static/garden/seeds.webp'])
                page.evaluate("Object.assign(sample,{growth_points:55});refreshGarden()")
                expect(page.locator('#gardenStage')).to_have_text('Until it blooms')
                expect(page.locator('#gardenCurrentMeaning')).to_be_hidden()
                button=page.locator('#gardenArt button')
                expect(page.locator('.garden-mark,.garden-favicon,[href*="blissful-bookmark"]')).to_have_count(0)
                pot=page.locator('#gardenArt .garden-pot')
                crown=page.locator('#gardenArt .garden-crown')
                bounds=pot.bounding_box()
                moving=page.locator('#gardenArt :is(.garden-blade,.garden-blossom)')
                button.hover()
                self.assertEqual(moving.first.evaluate('e=>getComputedStyle(e).animationName'),'garden-breeze')
                moving.evaluate_all('all=>all.forEach(e=>{const a=e.getAnimations()[0];a.pause();a.currentTime=700})')
                turns=moving.evaluate_all('all=>all.map(e=>getComputedStyle(e).transform)')
                # Leaves and flowers each turn by their own amount while the stem stands still.
                self.assertGreater(len(set(turns)),3)
                self.assertEqual(crown.evaluate('e=>getComputedStyle(e).transform'),'none')
                self.assertEqual(bounds,pot.bounding_box())
                page.locator('#gardenBloom .garden-name').click()
                expect(page.locator('#gardenCurrentMeaning')).to_be_visible()
                expect(page.locator('#gardenCurrentMeaning span')).to_have_text(['A dandelion carries a wish.','민들레는 소원을 담고 있어요.'])
                page.evaluate("refreshGarden()")
                expect(button).to_have_attribute('aria-expanded','true')
                button.press('Enter')
                expect(page.locator('#gardenCurrentMeaning')).to_be_hidden()
                page.mouse.move(0,0)
                button.evaluate('b=>b.blur()')
                button.dispatch_event('pointerup',{'pointerType':'touch'})
                self.assertEqual(moving.first.evaluate('e=>getComputedStyle(e).animationName'),'garden-breeze')
                # A queued cancellation from keyboard focus must not end the new touch motion.
                moving.first.evaluate('''e=>e.dispatchEvent(new AnimationEvent('animationcancel',
                    {bubbles:true,animationName:'garden-breeze'}))''')
                expect(moving.first).to_have_css('animation-name','garden-breeze')
                button.evaluate("e=>e.getAnimations({subtree:true}).filter(a=>a.animationName==='garden-breeze').forEach(a=>a.finish())")
                expect(moving.first).to_have_css('animation-name','none')
                page.emulate_media(reduced_motion='reduce')
                button.dispatch_event('pointerup',{'pointerType':'touch'})
                button.hover()
                self.assertEqual(moving.first.evaluate('e=>getComputedStyle(e).animationName'),'none')
                page.locator('#gardenToggle').click()
                controls=page.locator('#gardenList .garden-specimen').first.locator('button')
                expect(controls).to_have_count(2)
                self.assertNotEqual(controls.first.get_attribute('id'),controls.last.get_attribute('id'))
                page.locator('#gardenList .garden-name').first.click()
                expect(controls.last).to_have_attribute('aria-expanded','true')
                expect(page.locator('#gardenList .garden-meaning:visible')).to_have_count(1)
                for width,height,size in ((1366,900,16),(320,800,16),(390,844,16),(844,390,16),(390,844,32)):
                    page.set_viewport_size({'width':width,'height':height})
                    page.evaluate("size=>document.documentElement.style.setProperty('font-size',size+'px','important')",size)
                    self.assertTrue(meter.evaluate("""e=>{
                        const icons=[...e.children].map(node=>node.getBoundingClientRect());
                        return icons.every((b,i)=>b.width>0 && b.height>0 &&
                            (i===0 || (b.left>=icons[i-1].right && b.top<icons[i-1].bottom)));
                    }"""),(width,size))
                    for part in ('#learningGarden','#gardenCollection'):
                        self.assertTrue(page.locator(part).evaluate("""e=>e.scrollWidth<=e.clientWidth+1 &&
                            [...e.querySelectorAll('button.garden-illustration')].every(b=>{
                                const {width,height}=b.getBoundingClientRect();return width>=44 && height>=44;
                            })"""),(part,width,size))
                controls.last.click()
                expect(page.locator('#gardenList .garden-meaning:visible')).to_have_count(0)
                for count in (12,15):
                    page.locator('#gardenMore').click()
                    expect(page.locator('#gardenList .garden-specimen')).to_have_count(count)
                expect(page.locator('#gardenMore')).to_be_hidden()
                page.evaluate("Object.assign(sample,{points:1600,growth_points:0,master_count:16});refreshGarden()")
                expect(page.locator('#gardenSource')).to_contain_text('Dandelion')
                expect(page.locator('#gardenList .garden-name').first).to_have_text('Dandelion')
                expect(page.locator('#gardenBloom')).to_be_empty()
                expect(page.locator('#gardenArt button')).to_have_count(0)
                expect(meter.locator('.garden-leaf-wash')).to_have_count(5)
                expect(page.locator('#gardenStage')).to_have_text('Until it sprouts')
                expect(meter.locator('[data-garden-target=sprout]')).to_have_count(1)
                expect(meter.locator('[data-garden-marker=sprouting]')).to_have_count(5)
                expect(meter).to_have_attribute('aria-label','New seed · 0 of 5 sprouting stages filled')
                frames=set()
                for step in range(5):
                    page.evaluate('n=>{sample.growth_points=n;return refreshGarden()}',step)
                    frames.add(page.locator('#gardenArt .garden-crown').inner_html())
                    expect(meter.locator('.garden-leaf-wash')).to_have_count(5-step*5//4)
                self.assertEqual(len(frames),5)
                page.evaluate('sample.growth_points=5;refreshGarden()')
                expect(page.locator('#gardenStage')).to_have_text('Until it grows')
                expect(meter.locator('[data-garden-marker=leaf]')).to_have_count(5)
                page.evaluate("window.pending=undefined;learningApi=()=>new Promise(r=>window.pending=r);void refreshGarden()")
                page.evaluate("owner='student:other';learningApi=async()=>{throw Error()};refreshGarden()")
                page.evaluate("window.pending(sample)")
                expect(page.locator('#gardenList')).to_be_empty()
                expect(page.locator('#gardenRetry')).to_be_visible()
                page.evaluate("learningApi=async()=>({...sample,points:0,master_count:0})")
                page.locator('#gardenRetry').click()
                expect(page.locator('#gardenLoadStatus')).to_be_hidden()
                expect(page.locator('#gardenToggle')).to_be_hidden()

                # The same real garden meter and disclosure in the student directory.
                page.add_script_tag(content=selection+teacher+"""
                    const currentStudioView='extras',extraOwner='example26',studentDirectoryEpoch=1;
                    const extraData={students:[{id:extraOwner}]};
                    const teacherStudentLearning=async()=>({garden:sample});
                    qaIdentity=()=>'teacher';
                    Object.assign(sample,{growth_points:18,master_count:0});
                    const directory=make('section');
                    $('main.wrap').append(directory);
                    renderTeacherGarden(directory,extraOwner,studentDirectoryEpoch);
                """)
                card=page.locator('.teacher-garden-card')
                expect(card.locator('.garden-leaves')).to_have_attribute('aria-label','Leaves · 0 of 5 petals filled')
                expect(card.locator('.garden-leaf-wash')).to_have_count(5)
                expect(card.locator('button.garden-illustration')).to_have_count(0)
                page.evaluate("""async()=>{
                    directory.replaceChildren();
                    Object.assign(sample,{growth_points:55,master_count:15});
                    await renderTeacherGarden(directory,extraOwner,studentDirectoryEpoch);
                }""")
                card.locator('button.garden-illustration').click()
                expect(card.locator('.garden-meaning span')).to_have_text(['A dandelion carries a wish.','민들레는 소원을 담고 있어요.'])
                page.evaluate("""async()=>{
                    directory.replaceChildren();
                    const pending=renderTeacherGarden(directory,extraOwner,studentDirectoryEpoch);
                    extraData.students=[{id:'another-student'}];
                    await pending;
                }""")
                expect(card.locator('.garden-leaves')).to_have_count(0)
                page.evaluate('directory.remove()')

                # The same illustration in the compact note editor needs enough width
                # for the name and both sentences, even on phones.
                page.set_viewport_size({'width':390,'height':844})
                page.evaluate("""()=>{
                    document.documentElement.style.setProperty('font-size','16px','important');
                    $('#myLessons').hidden=true;
                    const form=make('form'),row=make('div','note-student-context-body');
                    form.id='inlineNoteForm';
                    const box=make('div','note-context-plant'),image=make('div');
                    const {show}=gardenView(sample,'student:example26','noteGarden1');
                    const label=show(image,'noteGardenMeaning1');
                    box.append(image,label);
                    row.append(make('div','note-student-meta','Test profile'),box);
                    form.append(row);$('main.wrap').append(form);
                }""")
                page.locator('.note-context-plant button').click()
                name=page.locator('.note-context-plant .garden-name')
                self.assertTrue(name.evaluate("e=>e.clientHeight<=Math.ceil(parseFloat(getComputedStyle(e).lineHeight))+1"))
                lines=page.locator('.note-context-plant .garden-meaning span')
                expect(lines).to_have_text(['A dandelion carries a wish.','민들레는 소원을 담고 있어요.'])
                for line in lines.all():
                    expect(line).to_be_visible()
                    self.assertTrue(line.evaluate('e=>e.scrollHeight<=e.clientHeight+1 && e.scrollWidth<=e.clientWidth+1'))
            finally:
                browser.close()


    def test_learning_dashboard_width_and_responsive_columns(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        markup=(ROOT/'frontend/pages/student-learning.html').read_text()
        start=markup.index('<div id="journeyPanel"')
        end=markup.index('<div id="notesPanel"',start)
        tools=learning_tools_source()
        painter=tools[tools.index('function paintLearningTasks('):tools.index('async function changeLearningTask(')]
        insights=(ROOT/'frontend/js/learning-insights.js').read_text()
        progress=tools[tools.index('const progressPeriods='):tools.index('async function refreshLearningOverview()')]
        icons=(ROOT/'frontend/js/workspace-ui.js').read_text().split('// Shared text + icon action vocabulary.',1)[1]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width,height in ((320,820),(390,844),(757,720),(844,390),(1024,768),(1366,900),(1920,1080)):
                    page=browser.new_page(viewport={'width':width,'height':height},has_touch=width==844)
                    page.set_content(styles+'<main class="wrap"><section id="myLessons">'+markup[start:end]+'</section></main>')
                    page.add_script_tag(content="""
                        const $=s=>document.querySelector(s),canUseVocabulary=()=>true,qaIdentity=()=>'student:fixture';
                        const currentStudioView='myLessons',config={};
                        function make(t,c='',text=''){const e=document.createElement(t);e.className=c;e.textContent=text;return e}
                        function button(t,c,fn){const e=make('button',c,t);e.type='button';e.onclick=fn;return e}
                    """+UI_CONTROLS+painter+insights+progress+'// Shared text + icon action vocabulary.'+icons+"""
                        paintLearningTasks([{id:'one',text:'Read chapter 6',urgent:true},{id:'two',text:'Long task '+ 'word'.repeat(45),important:true},{id:'three',text:'Review vocabulary',done:true}]);
                        StudioLearningInsights.paint({latest_document:{id:'sample'},recent_journal:{id:'entry'},insights:{goals:{read:1,listen:1,write:1},today_counts:{read:0,listen:0,write:1},vocab_due:2,week:{total:{minutes:50,read:1,listen:1,shadow:0},days:[]}}});
                        paintTodayLearning({topic:'What made you smile today?',journal_done:true,insights:{vocab_due:2},recent_note:{booking:'b',title:'Recent class notes',date:'2026-12-01'},expiring_count:2});
                        progressPeriod='this_week';progressSnapshot={day:'2026-12-22',starts:{this_week:'2026-12-21'},periods:{today:{days:0,lessons:0,journals:0},month:{days:1,lessons:1,journals:1},this_week:{days:1,lessons:1,journals:1,read:0,listen:7,shadow:11,study_minutes:125,study_areas:{journal:5,reader:120}},all:{days:8,lessons:5,journals:6,read:3,listen:17,shadow:22}}};
                        $('#myProgressOverview').hidden=false;paintProgress();
                    """)
                    result=page.evaluate("""()=>{
                        const r=s=>document.querySelector(s).getBoundingClientRect();
                        const card=r('#studentProgress'),tasks=r('#learningTasks'),side=r('.learning-dashboard-side'),daily=r('.learning-daily');
                        return {card:card.width,shell:r('#myLessons').width,tasks:tasks.width,side:side.width,sideX:side.left,taskRight:tasks.right,sideBottom:side.bottom,taskY:tasks.top,taskBottom:tasks.bottom,taskX:tasks.left,dailyX:daily.left,dailyRight:daily.right,dailyY:daily.top,dailyBottom:daily.bottom,
                            fits:document.documentElement.scrollWidth<=innerWidth+1&&document.querySelector('#learningTaskList').scrollWidth<=document.querySelector('#learningTaskList').clientWidth+1};
                    }""")
                    self.assertTrue(result['fits'],(width,result))
                    self.assertAlmostEqual(result['card'],result['shell'],delta=2)
                    # 오늘의 10분 stands in the dashboard's cards, before the private checklist, at every viewport size.
                    self.assertAlmostEqual(result['tasks'],result['side'],delta=2)
                    self.assertAlmostEqual(result['taskX'],result['sideX'],delta=2)
                    self.assertAlmostEqual(result['taskRight'],result['sideX']+result['side'],delta=2)
                    self.assertGreaterEqual(result['taskY'],result['sideBottom']-1,(width,result))
                    self.assertLessEqual(result['dailyBottom'],result['sideBottom']+1,(width,result))
                    self.assertGreaterEqual(result['taskY'],result['dailyBottom']-1,(width,result))
                    self.assertAlmostEqual(result['dailyX'],result['sideX'],delta=2)
                    expect(page.locator('.journey-top-grid #progressPasses')).to_have_count(0)
                    expect(page.locator('#studentProgress .journey-time-stack')).to_have_count(0)
                    expect(page.locator('#studentProgress .journey-next-head')).to_have_count(1)
                    expect(page.locator('#learningInsights .insight-next')).to_have_count(0)
                    expect(page.locator('.insight-goals')).to_have_count(0)
                    expect(page.locator('.insight-week-report')).to_be_hidden()
                    expect(page.locator('#todayLearning')).to_have_attribute('open','')
                    daily_buttons=page.locator('#todayLearningList>.today-learning-action').all()
                    self.assertEqual([b.inner_text() for b in daily_buttons],['일기','복습','Homework'])
                    self.assertEqual([b.get_attribute('aria-label') for b in daily_buttons],['일기 · 완료','복습 · 복습할 표현 2개',None])
                    expect(page.locator('#todayLearningList')).not_to_contain_text('Recent class notes')
                    expect(page.locator('#learningReferenceList')).to_contain_text('Recent class notes')
                    def one_row(state):
                        # Three equal buttons in one row, from edge to edge, with nothing cut off.
                        boxes=[b.bounding_box() for b in daily_buttons];area=page.locator('#todayLearningList').bounding_box()
                        for part in ('y','width','height'):self.assertLessEqual(max(b[part] for b in boxes)-min(b[part] for b in boxes),1,(state,width,boxes))
                        self.assertTrue(all(b['height']>=44 for b in boxes),(state,width,boxes))
                        self.assertAlmostEqual(boxes[0]['x'],area['x'],delta=1);self.assertAlmostEqual(boxes[-1]['x']+boxes[-1]['width'],area['x']+area['width'],delta=1)
                        self.assertTrue(all(b.evaluate('e=>e.scrollWidth<=e.clientWidth+1') for b in daily_buttons),(state,width))
                    one_row('no garden')
                    expect(page.locator('#myProgressTitle')).to_have_text('My Progress')
                    self.assertEqual(page.locator('#myProgressList').evaluate('e=>getComputedStyle(e).display'),'grid')
                    tiles=page.locator('#myProgressList .monthly-progress-metric').all()
                    self.assertEqual([t.text_content() for t in tiles],['총 학습 시간2시간 5분','학습일1일','완료 수업1회','작성 일기1편'])
                    more=page.locator('#myProgressMoreList .monthly-progress-metric')
                    expect(more.first).to_be_hidden()
                    page.locator('#myProgressMore>summary').click()
                    # Four figures share one row. A very narrow phone uses two by two.
                    for row in ((tiles,) if width>=390 else (tiles[:2],tiles[2:]))+(more.all()[:3],):
                        tile_boxes=[tile.bounding_box() for tile in row]
                        self.assertLess(max(b['y'] for b in tile_boxes)-min(b['y'] for b in tile_boxes),2)
                    self.assertEqual([t.text_content() for t in more.all()[:4]],['Reading0회','Listening7회','Shadowing11회','내 일기5분'])
                    expect(page.locator('#learningGarden')).not_to_contain_text('Reading')
                    title_box=page.locator('#myProgressTitle').bounding_box()
                    period_box=page.locator('#myProgressMenu').bounding_box()
                    # A narrow card moves the whole control below the title.
                    self.assertTrue(period_box['x']>=title_box['x']+title_box['width']-1 or period_box['y']>=title_box['y']+title_box['height']-1)
                    expect(page.locator('.insight-week-report')).not_to_have_attribute('open','')
                    page.locator('.insight-week-report>summary').click()
                    expect(page.locator('.insight-week-report')).to_have_attribute('open','')
                    page.locator('.insight-week-report>summary').click()
                    page.locator('#myProgressMenu>summary').click()
                    page.locator('[data-progress-period=all]').click()
                    expect(page.locator('.insight-week-report')).not_to_be_visible()
                    expect(page.locator('#myProgressList')).to_contain_text('8일')
                    expect(page.locator('#myProgressMoreList')).to_contain_text('Shadowing22회')
                    page.locator('#myProgressMenu>summary').click()
                    page.locator('[data-progress-period=this_week]').click()
                    expect(page.locator('.insight-week-report')).to_be_visible()
                    report=page.locator('#myProgressMore .insight-week-report>summary')
                    expect(report).to_have_text('최근 7일 학습 기록')
                    self.assertAlmostEqual(report.bounding_box()['height'],44,delta=1)
                    page.locator('#myProgressMore>summary').click()
                    tasks=page.locator('#learningTasks').bounding_box()
                    reports=page.locator('#myProgressReports')
                    self.assertGreaterEqual(reports.bounding_box()['y'],tasks['y']+tasks['height']-1)
                    self.assertEqual(reports.evaluate("e=>[...e.children].filter(x=>!x.hidden).map(x=>x.id)"),['learningSearchOpen','learningReferences'])
                    expect(page.locator('#learningReferenceList')).to_contain_text('Recent class notes')
                    page.locator('#learningGarden').evaluate("e=>{e.classList.remove('hidden');e.style.minHeight='240px'}")
                    page.locator('#progressNext').evaluate('''e=>{
                        const lesson=button('','journey-next-feature');
                        lesson.append(make('strong','journey-next-when','12월 25일 (금) · 15:00–15:50'),
                          make('span','journey-next-meta','영등포구청역 · 예약 확정'),make('span','journey-next-tag','D-3'));
                        e.replaceChildren(lesson);
                    }''')
                    garden=page.locator('#learningGarden').bounding_box()
                    lesson=page.locator('.journey-top-grid .progress-next').bounding_box()
                    details=page.locator('#progressNext .journey-next-feature').bounding_box()
                    calendar=page.locator('.journey-next-head .journey-calendar-icon').bounding_box()
                    self.assertGreaterEqual(min(details['height'],calendar['height'],calendar['width']),44)
                    self.assertLessEqual(lesson['y']+lesson['height']-details['y']-details['height'],10,(width,lesson,details))
                    self.assertTrue(details['x']+details['width']<=calendar['x']+1 or
                                    details['y']>=calendar['y']+calendar['height']-1,(width,details,calendar))
                    reports=page.locator('.learning-study-grid').bounding_box()
                    one_row('garden')
                    if width>=650:
                        self.assertAlmostEqual(garden['y'],lesson['y'],delta=2)
                        # 오늘의 10분 sits directly under the lesson and My Progress under it, beside the taller garden.
                        ten=page.locator('.learning-daily').bounding_box()
                        for above,below in ((lesson,ten),(ten,reports)):
                            self.assertGreaterEqual(below['y'],above['y']+above['height']-1)
                            self.assertLessEqual(below['y'],above['y']+above['height']+16)
                        self.assertAlmostEqual(ten['width'],lesson['width'],delta=2)
                        self.assertAlmostEqual(reports['width'],lesson['width'],delta=2)
                        self.assertGreaterEqual(garden['x'],reports['x']+reports['width']-1)
                        # Both columns end together, with no empty area under the garden.
                        self.assertAlmostEqual(garden['y']+garden['height'],reports['y']+reports['height'],delta=1)
                    else:
                        # Phones: the garden follows today's task, before My Progress.
                        self.assertGreaterEqual(garden['y'],lesson['y']+lesson['height']-1)
                        self.assertGreaterEqual(reports['y'],garden['y']+garden['height']-1)
                    collection=page.locator('#gardenCollection')
                    collection.evaluate("e=>{e.hidden=false;e.style.minHeight='80px'}")
                    opened=collection.bounding_box()
                    if width>=650:
                        below=page.locator('.learning-study-grid').bounding_box()
                        self.assertGreaterEqual(opened['y'],below['y']+below['height']-1)
                    else:
                        self.assertGreaterEqual(opened['y'],garden['y']+garden['height']-1)
                        self.assertLessEqual(opened['y'],garden['y']+garden['height']+16)
                    collection.evaluate("e=>{e.hidden=true;e.style.minHeight=''}")

                    expect(page.locator('.learning-daily button')).to_have_count(3)
                    task_box=page.locator('#learningTasks').bounding_box()
                    daily_box=page.locator('.learning-daily').bounding_box()
                    self.assertGreaterEqual(task_box['y'],daily_box['y']+daily_box['height']-1)
                    self.assertAlmostEqual(daily_box['width'],page.locator('.journey-top-grid .progress-next').bounding_box()['width'],delta=2)
                    page.locator('#learningTaskDisclosure>summary').click()
                    expect(page.locator('#learningTaskCount')).to_have_text('1 / 3 Completed')
                    expect(page.locator('#learningTaskForm')).to_be_hidden()
                    self.assertAlmostEqual(page.locator('#learningTasks').bounding_box()['width'],task_box['width'],delta=2)
                    expect(page.locator('.insight-goals')).to_have_count(0)
                    # Account types without private tasks keep the same dashboard width.
                    page.locator('#learningTasks').evaluate('e=>e.hidden=true')
                    self.assertTrue(page.evaluate("""()=>Math.abs(document.querySelector('.learning-dashboard-grid').getBoundingClientRect().width-document.querySelector('.learning-dashboard-side').getBoundingClientRect().width)<2"""))
                    # Verify no diary, draft resume, and confirmed completion at every width.
                    page.evaluate("""()=>{
                        window.view=(page,flag,options)=>window.testJournalPane=options.journalPane;
                        paintTodayLearning({journal_status:'',journal_done:false,insights:{vocab_due:2}});
                    }""")
                    journal=page.locator('#todayLearningList [data-learning-tone=journal]')
                    expect(journal).to_have_text('일기');self.assertIsNone(journal.get_attribute('aria-label'))
                    page.evaluate("""()=>paintTodayLearning({journal_status:'in_progress',journal_done:false,
                       journal_draft_id:'2026-12-21~draft',insights:{vocab_due:2}})""")
                    expect(journal).to_have_attribute('aria-label','일기 · 작성 중')
                    journal.click()
                    self.assertEqual(page.evaluate('window.testJournalPane'),'entry:2026-12-21~draft')
                    daily_buttons=page.locator('#todayLearningList>.today-learning-action').all()
                    if width in (390,757):
                        page.evaluate("document.documentElement.style.setProperty('font-size','200%','important')")
                        one_row('large text')
                        page.evaluate("document.documentElement.style.removeProperty('font-size')")
                    page.close()
            finally:
                browser.close()

    def test_learning_empty_prompts_in_shared_lesson_and_notebook_views(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        source=learning_tools_source()
        state=source[source.index('function learningContentState('):source.index('async function refreshStudentMaterials(')]
        lessons=(ROOT/'frontend/js/lesson-management.js').read_text()
        homework=lessons[lessons.index('function hasLessonHomework('):lessons.index("\nfunction managementDialog(",lessons.index('function hasLessonHomework('))]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width,height in ((320,820),(390,844),(844,390),(1366,900)):
                    page=browser.new_page(viewport={'width':width,'height':height})
                    page.set_content(styles+'<main class="wrap"><section id="lessonNotesPanel"><div id="lessonNoteBody"></div></section><section id="notesPanel"><div id="vocabList"></div></section></main>')
                    page.add_script_tag(content=UI_CONTROLS+state+homework+"""
                      const qaIdentity=()=> 'student:fixture',renderRich=(host,text)=>host.textContent=text||'';
                      const note=document.querySelector('#lessonNoteBody'),vocab=document.querySelector('#vocabList');
                      renderLessonBody(note,{text:'Today’s lesson',hw_today:''});
                      vocab.append(learningContentState('empty',studioLearningPrompts.review));
                    """)
                    prompt=page.locator('#lessonNoteBody .lesson-hw-block').last.locator('.lesson-hw-text')
                    review=page.locator('#vocabList .studio-state-title')
                    expect(prompt).to_have_text('오늘은 어떤 글을 읽어볼까요?')
                    expect(review).to_have_text('어떤 표현을 기억하고 싶나요?')
                    for element in (prompt,review):
                        self.assertTrue(element.evaluate("e=>{const r=document.createRange();r.selectNodeContents(e);return r.getClientRects().length===1&&e.scrollWidth<=e.clientWidth+1}"),(width,element.text_content()))
                    page.evaluate("renderLessonBody(note,{text:'Today’s lesson',hw_today:'Read chapter 2'})")
                    expect(prompt).to_have_text('Read chapter 2')
                    expect(prompt).to_have_attribute('data-lesson-speech','')
                    page.evaluate("renderLessonBody(note,{},{learner:false})")
                    expect(prompt).to_have_text('미등록')
                    page.close()
            finally:
                browser.close()

    def test_learning_tasks_fold_after_five_and_keep_priority_order(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        markup=(ROOT/'frontend/pages/student-learning.html').read_text()
        start=markup.index('<section class="learning-overview-section" id="learningTasks"')
        tasks=markup[start:markup.index('</section>',start)+10]
        code=learning_tools_source()
        painter=INLINE_FORMS+code[code.index('function paintLearningTasks('):code.index('async function changeLearningTask(')]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width in (390,1366):
                    page=browser.new_page(viewport={'width':width,'height':844})
                    page.set_content(styles+'<main class="wrap">'+tasks+'</main>')
                    page.add_script_tag(content="""
                        const $=s=>document.querySelector(s);
                        function make(t,c='',text=''){const e=document.createElement(t);e.className=c;e.textContent=text;return e}
                        function button(t,c,fn){const e=make('button',c,t);e.type='button';e.onclick=fn;return e}
                        let items=[{id:'1',text:'Done task',done:true},{id:'2',text:'Other task'},{id:'3',text:'Other task 2'},{id:'4',text:'Other task 3'},
                            {id:'5',text:'Other task 4'},{id:'6',text:'Important task',important:true},{id:'7',text:'Urgent task',urgent:true},{id:'8',text:'Other task 5'}];
                        async function changeLearningTask(data){const item=items.find(t=>t.id===data.id);Object.assign(item,data);if(data.action==='reopen'){item.done=false;item.expired=false}paintLearningTasks(items);return true}
                    """+painter+"paintLearningTasks(items);")
                    expect(page.locator('#learningTaskList>.learning-task-row')).to_have_count(5)
                    expect(page.locator('.learning-task-row:visible')).to_have_count(6)
                    expect(page.locator('.learning-task-row:visible').first).to_contain_text('Urgent task')
                    expect(page.locator('.learning-task-row:visible').nth(1)).to_contain_text('Important task')
                    expect(page.locator('#learningTaskCount')).to_have_text('1 / 8 Completed')
                    more=page.locator('.learning-task-overflow>summary')
                    expect(more).to_have_text('나머지 2개')
                    more.click()
                    expect(page.locator('.learning-task-row:visible')).to_have_count(8)
                    expect(page.locator('.learning-task-recent .learning-task-row')).to_have_count(1)
                    page.locator('.learning-task-overflow .learning-task-label input').first.click()
                    expect(page.locator('.learning-task-overflow')).to_have_attribute('open','')
                    expect(page.locator('#learningTaskCount')).to_have_text('2 / 8 Completed')
                    expect(page.locator('.learning-task-recent .learning-task-row')).to_have_count(2)
                    more.click()
                    expect(page.locator('.learning-task-row:visible')).to_have_count(7)
                    page.evaluate('paintLearningTasks(items.filter(t=>!t.done).slice(0,5))')
                    expect(page.locator('.learning-task-overflow')).to_have_count(0)
                    expect(page.locator('.learning-task-row:visible')).to_have_count(5)
                    page.evaluate("paintLearningTasks([1,4,2,5,3].map(i=>({id:String(i),text:'Completed '+i,done:true,completed_at:'2026-12-19T09:0'+i+':00+09:00'})))")
                    expect(page.locator('.learning-task-recent .learning-task-label span')).to_have_text(['Completed 5','Completed 4'])
                    expect(page.locator('.learning-task-completed .learning-task-row')).to_have_count(3)
                    expect(page.locator('.learning-task-completed .learning-task-row').first).to_be_hidden()
                    page.locator('.learning-task-completed>summary').click()
                    expect(page.locator('.learning-task-row:visible')).to_have_count(5)
                    # A long task shows two lines until 더 보기. Reading on does not tick it off.
                    page.evaluate("paintLearningTasks([{id:'1',text:'Prepare every document for the meeting. '.repeat(7)},{id:'2',text:'Short task'}])")
                    long=page.locator('.learning-task-row').first;words=long.locator('.learning-task-label>span')
                    self.assertLessEqual(words.bounding_box()['height'],56)
                    long.get_by_role('button',name='더 보기').click()
                    self.assertTrue(words.evaluate('e=>e.scrollHeight<=e.clientHeight+2'))
                    if width==390:self.assertGreater(words.bounding_box()['height'],80)
                    expect(long.locator('input[type=checkbox]')).not_to_be_checked()
                    long.get_by_role('button',name='접기').click()
                    self.assertLessEqual(words.bounding_box()['height'],56)
                    expect(page.locator('.learning-task-more:visible')).to_have_count(1)
                    # Nothing is finished here, so there is nothing to hide.
                    expect(page.locator('#learningTaskDoneToggle')).to_be_hidden()
                    page.close()
            finally:
                browser.close()

    def test_learning_tasks_move_up_and_down(self):
        import re
        from studio_page import load_studio_page
        page_html=load_studio_page()
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',page_html))
        self.assertNotIn('learningTaskAuto',page_html)
        markup=(ROOT/'frontend/pages/student-learning.html').read_text()
        start=markup.index('<section class="learning-overview-section" id="learningTasks"')
        tasks=markup[start:markup.index('</section>',start)+10]
        code=learning_tools_source()
        painter=INLINE_FORMS+code[code.index('function paintLearningTasks('):code.index('async function changeLearningTask(')]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width in (320,390,1366):
                    page=browser.new_page(viewport={'width':width,'height':844})
                    page.set_content(styles+'<main class="wrap"><section id="myLessons"><div id="studentProgress">'+tasks+'</div></section></main>')
                    page.add_script_tag(content="""
                        const $=s=>document.querySelector(s),calls=[];
                        function make(t,c='',text=''){const e=document.createElement(t);e.className=c;e.textContent=text;return e}
                        function button(t,c,fn){const e=make('button',c,t);e.type='button';e.onclick=fn;return e}
                        let items=[{id:'0',text:'Done',done:true},{id:'1',text:'Urgent',urgent:true},...[2,3,4,5,6].map(i=>({id:String(i),text:'Task '+i}))];
                        async function changeLearningTask(data){calls.push(data);data.ids.forEach((id,i)=>{items.find(t=>t.id===id).position=i});paintLearningTasks(items);return true}
                    """+painter+"paintLearningTasks(items);")
                    names=lambda: page.locator('.learning-task-row:not(.done) .learning-task-label>span').all_text_contents()
                    row=lambda text: page.locator('.learning-task-row').filter(has_text=text)
                    up=lambda text: row(text).get_by_role('button',name='위로 이동',exact=True)
                    down=lambda text: row(text).get_by_role('button',name='아래로 이동',exact=True)
                    expect(up('Urgent')).to_be_disabled()
                    expect(row('Done').locator('[data-task-move]')).to_have_count(0)
                    down('Urgent').click()
                    self.assertEqual(names()[:3],['Task 2','Urgent','Task 3'])
                    expect(down('Urgent')).to_be_focused()
                    up('Urgent').click()
                    self.assertEqual(names()[:2],['Urgent','Task 2'])
                    expect(down('Urgent')).to_be_focused()
                    # Moving below the fifth row opens the rest so the task stays in view.
                    down('Task 5').click()
                    expect(page.locator('.learning-task-overflow')).to_have_attribute('open','')
                    expect(row('Task 5')).to_be_visible()
                    expect(up('Task 5')).to_be_focused()
                    expect(down('Task 5')).to_be_disabled()
                    self.assertEqual(page.evaluate('calls.at(-1)'),{'action':'reorder','ids':['1','2','3','4','6','5']})
                    # A new task appears first until it is moved.
                    page.evaluate("items.push({id:'7',text:'New task'});paintLearningTasks(items)")
                    self.assertEqual(names()[0],'New task')
                    if width<900: self.assertGreaterEqual(up('Task 5').bounding_box()['height'],44)
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),width)
                    page.close()
            finally:
                browser.close()

    def test_task_deadline_dialog_and_row_colors(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        markup=(ROOT/'frontend/pages/student-learning.html').read_text()
        start=markup.index('<section class="learning-overview-section" id="learningTasks"')
        tasks=markup[start:markup.index('</section>',start)+10]
        code=learning_tools_source()
        painter=INLINE_FORMS+code[code.index('function paintLearningTasks('):code.index('async function changeLearningTask(')]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':390,'height':844})
                page.set_content(styles+'<main id="studioMain" class="wrap">'+tasks+'</main>')
                navigation=UI_CONTROLS+(ROOT/'frontend/js/compact-navigation.js').read_text()
                page.add_script_tag(content=navigation.split('// STUDIO_WORKSPACE_TABS')[1].split('// End shared disclosure helper')[0])
                page.add_script_tag(content="""
                    const $=s=>document.querySelector(s),today=()=> '2026-12-18';
                    function make(t,c='',text=''){const e=document.createElement(t);e.className=c;e.textContent=text;return e}
                    function button(t,c,fn){const e=make('button',c,t);e.type='button';e.onclick=fn;return e}
                    let items=[{id:'1',text:'Urgent task',urgent:true,deadline:'2026-12-17'},
                        {id:'2',text:'Important task',important:true,deadline:'2026-12-19'},
                        {id:'3',text:'Manual task',done:true},{id:'4',text:'Expired task',done:false,expired:true,deadline:'2026-12-16'}];
                    async function changeLearningTask(data){const item=items.find(t=>t.id===data.id);Object.assign(item,data);if(data.action==='reopen'){item.done=false;item.expired=false}paintLearningTasks(items);return true}
                """+painter+"paintLearningTasks(items);")
                expect(page.locator('.learning-task-row:visible')).to_have_count(3)
                expect(page.locator('#learningTaskCount')).to_have_text('1 / 3 Completed · 1 Expired')
                page.locator('.learning-task-completed>summary').click()
                for tone,color in [('urgent','rgb(255, 243, 242)'),('important','rgb(255, 247, 227)'),('complete','rgb(237, 244, 255)'),('expired','rgb(240, 241, 243)')]:
                    expect(page.locator('[data-task-tone="'+tone+'"]')).to_have_css('background-color',color)
                expect(page.locator('[data-task-tone="urgent"] .learning-task-deadline')).to_contain_text('Overdue')
                expect(page.locator('[data-task-tone="expired"] .learning-task-deadline')).to_contain_text('Expired')
                archived=page.locator('[data-task-tone="expired"]')
                expect(archived.locator('input[type=checkbox]')).not_to_be_checked()
                expect(archived.locator('.learning-task-label span')).to_have_css('text-decoration-line','none')
                expect(page.locator('[data-task-tone="complete"] input[type=checkbox]')).to_be_checked()
                archived.get_by_role('button',name='Reopen').click()
                expect(page.locator('[data-task-tone="expired"]')).to_have_count(0)
                expect(page.locator('#learningTaskCount')).to_have_text('1 / 4 Completed')

                trigger=page.locator('#learningTaskDeadlineControl>summary')
                picker=page.locator('.learning-task-deadline-picker')
                for width,height in ((320,740),(667,375),(390,844)):
                    page.set_viewport_size(dict(width=width,height=height))
                    trigger.click()
                    expect(picker).to_be_in_viewport(ratio=0.99)
                    expect(picker).to_have_css('row-gap','0px')
                    expect(picker.locator('label.check').first).to_have_css('margin-top','0px')
                    expect(page.locator('#learningTaskCategory')).to_have_css('padding-left','5px')
                    expect(page.locator('#learningTaskDeadline')).to_be_visible()
                    page.locator('#learningTaskDeadline').fill('2026-12-22')
                    page.keyboard.press('Escape')
                    expect(picker).to_be_hidden()
                    expect(trigger).to_be_focused()
                expect(page.locator('#learningTaskDeadline')).to_have_value('2026-12-22')
                row=page.locator('[data-task-tone="urgent"]')
                row.get_by_role('button',name='마감일 변경').click()
                expect(page.locator('#learningTaskDeadlineDialog')).to_be_visible()
                expect(page.locator('#learningTaskDeadlineEdit')).to_have_value('2026-12-17')
                page.locator('#learningTaskDeadlineEdit').fill('2026-12-20')
                page.locator('#learningTaskDeadlineDialog').get_by_role('button',name='저장').click()
                expect(row.locator('.learning-task-deadline')).to_have_text('2026-12-20')
                row.get_by_role('button',name='마감일 변경').click()
                page.get_by_role('button',name='마감일 없음').click()
                expect(row.locator('.learning-task-deadline')).to_have_count(0)
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'))
            finally:
                browser.close()

    def test_document_reader_shadowing_reuses_source_and_releases_microphone(self):
        import re
        source=(ROOT/'static/index.html').read_text(encoding='utf-8')
        styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source))
        markup=(ROOT/'frontend/pages/teacher-reader.html').read_text(encoding='utf-8').replace('class="hidden" id="teacherReaderPage"','id="teacherReaderPage"',1)
        learning=learning_tools_source()
        fragments=[
            learning[learning.index('// Floating notebook selection'):learning.index('// Route selection changes')],
            learning[:learning.index('let gardenOwner=')],
            learning[learning.index('const studyPlaybackRateMemory='):learning.index('function createSelectableSpeech(')],
            learning[learning.index('function speechControlIcon('):learning.index('let learningOverviewSequence=')],
            learning[learning.index('function startRecordingClock('):learning.index('function confirmPronunciationTransfer(')],
            learning[learning.index('function openPractice('):learning.index('let studentMaterialOpenRequested=')],
        ]
        # Synthetic media, identity, speech player and consent; actual Reader, inline practice,
        # lifecycle, dock, segmentation and DOM highlighting. Never access a real microphone or provider.
        harness="""
        const $=s=>document.querySelector(s);
        """ + UI_CONTROLS + """
        let owner='teacher',student=null,admin=true,local=true,config={},currentStudioView='teacherReaderPage';
        const qaIdentity=()=>owner, canUseVocabulary=()=>owner.startsWith('student:');
        function view(id){currentStudioView=id}
        function defaultReadingVoice(){return 'device:google'}
        function fillStudyVoices(select){select.replaceChildren(new Option('Google US English','device:google'))}
        const calls=[],heard=[];let tracks=0;
        let annotationFixture=[],pageNoteFixture=[],readerOptions=null,readingAreaFixture={},failedEditOnce=false,editTokens=new Map(),nextEditId=0,seekableOffset=null,readerResumes=0;
        const pdfPages=[{page:1,text:'Alpha Beta Gamma.',source:'embedded'},{page:2,text:'First sentence.\\n1. Second item.',source:'embedded'},{page:3,text:'(5) (a) (b)\\nClosing section.\\nTop paragraph.\\nFirst body.\\nSecond body.',source:'embedded'}];
        const savedDocs=[
          {id:'pdf-fixture',name:'Reading.pdf',filename:'Reading.pdf',created:100,accessed:300,expires:null,size:100,position_page:1,position_offset:pdfPages[1].text.indexOf('Second'),favorite:false},
          {id:'doc-fixture',name:'Favorite.docx',filename:'Favorite.docx',created:110,accessed:200,expires:null,size:100,position_page:0,position_offset:0,favorite:true}
        ];
        const positionCalls=[],exportCalls=[],outlineCalls=[];let bookmarkFixture=[],outlineFixture=[{title:'Chapter 1',page:1,level:0},{title:'Chapter 2',page:2,level:0}];
        function pdfLayout(n){
          const canvas=document.createElement('canvas');canvas.width=600;canvas.height=800;
          const ctx=canvas.getContext('2d');ctx.fillStyle='white';ctx.fillRect(0,0,600,800);ctx.fillStyle='black';ctx.font='20px Arial';
          const words=[];
          function word(text,x,y){const w=ctx.measureText(text).width;ctx.fillText(text,x,y);words.push({text,x:x/600,y:(y-20)/800,w:w/600,h:24/800});return w}
          if(n===3){
            // Simulate a PDF content stream that emits list labels and a later heading first.
            word('(5)',60,315);word('(a)',80,225);word('(b)',80,270);
            word('Closing',110,315);word('section.',220,315);
            word('Top',135,180);word('paragraph.',275,180);
            word('First',135,225);word('body.',275,225);
            word('Second',135,270);word('body.',275,270);
          }else for(const [row,line] of pdfPages[n-1].text.split('\\n').entries()){let x=60;for(const text of line.split(' '))x+=word(text,x,180+row*32)+24}

          return {width:600,height:800,image:canvas.toDataURL('image/jpeg').split(',')[1],words};
        }
        let delayPdfLayout=false,heldLayout=null,releaseNoteSave=null;
        async function api(path,data,method,options={}){
          if((path==='admin/reader/document'||path==='student/reader/document')&&data.name.endsWith('.pdf')){annotationFixture=[];pageNoteFixture=[];readingAreaFixture={'1':{bounds:null,skips:[{x:.85,y:.9,w:.1,h:.05}]}};editTokens.clear();return {id:'pdf-fixture',name:data.name,pages:pdfPages,position_page:0,position_offset:0,annotations:[],reading_areas:structuredClone(readingAreaFixture)}};
          if(path==='reader/library/pdf-fixture/outline'){outlineCalls.push(path);return {items:structuredClone(outlineFixture)}}
          if(path==='reader/library'&&data?.action==='bookmark'){const item={id:'bookmark-'+bookmarkFixture.length,page:data.page,offset:data.offset,title:'Saved word'};bookmarkFixture.push(item);return {bookmarks:structuredClone(bookmarkFixture)}}
          if(path==='reader/library'&&data?.action==='delete_bookmark'){bookmarkFixture=bookmarkFixture.filter(b=>b.id!==data.bookmark_id);return {bookmarks:structuredClone(bookmarkFixture)}}
          if(path.startsWith('reader/library/pdf-fixture/layout')){
            const n=Number(path.split('=').at(-1));
            if(delayPdfLayout){delayPdfLayout=false;return new Promise(resolve=>{heldLayout={signal:options.signal,resolve:()=>resolve(pdfLayout(n))}})}
            return pdfLayout(n);
          }
          if(path==='admin/reader/document'||path==='student/reader/document'){annotationFixture=[{id:'legacy',page:1,start:6,end:10,quote:'Beta',color:'yellow',note:'Private note',note_color:'purple'}];return {id:'doc-fixture',name:'Fixture.docx',pages:[{page:1,text:'Alpha Beta Gamma.',source:'embedded'}],position_page:0,position_offset:0,annotations:structuredClone(annotationFixture)}};
          if(path.startsWith('reader/library/doc-fixture/layout'))return {blocks:[{kind:'paragraph',text:'Alpha Beta Gamma.'}]};
          if(path==='reader/library'&&!data)return {items:savedDocs.map(r=>({...r})),limit:30,expiring:[]};
          if(path==='reader/library'&&data?.action==='open'){
            const row=savedDocs.find(r=>r.id===data.id);
            return {...row,data:btoa('synthetic'),pages:row.id==='pdf-fixture'?pdfPages:[{page:1,text:'Alpha Beta Gamma.',source:'text'}],annotations:[]};
          }
          if(path==='reader/library/pdf-fixture/export'){exportCalls.push(path);return {data:btoa('%PDF-synthetic'),filename:'Reading-annotated.pdf'}};
          if(path==='reader/library'&&data?.action==='position'){
            positionCalls.push({...data});const row=savedDocs.find(r=>r.id===data.id);
            if(row){row.position_page=data.page;row.position_offset=data.offset}
            return {ok:true};
          }
          if(path==='reader/library'&&data?.action==='reading_area'){
            const key=data.scope==='all'?'all':String(data.page);readingAreaFixture[key]=structuredClone(data.area);return {reading_areas:structuredClone(readingAreaFixture)};
          }
          if(path==='reader/library'&&['annotate','annotate_ranges','edit_annotation','delete_annotation','page_note','delete_page_note','restore_edit'].includes(data?.action)){
            const action=data.action,group=action==='restore_edit'?data.group:action.includes('page_note')?'page_notes':'annotations',items=group==='annotations'?annotationFixture:pageNoteFixture;
            const clean=a=>a?Object.fromEntries(Object.entries(a).filter(([key])=>key!=='quote')):null;
            if(editTokens.has(data.mutation_id))return structuredClone(editTokens.get(data.mutation_id));
            const before=structuredClone(items);
            function add(span,color){
              const prior=items.find(a=>a.page===span.page&&a.start===span.start&&a.end===span.end);
              if(prior){prior.color=color;return}
              items.push({id:String(++nextEditId),page:span.page,start:span.start,end:span.end,color,note:'',note_color:'black',quote:(data.id==='pdf-fixture'?pdfPages[span.page-1].text:'Alpha Beta Gamma.').slice(span.start,span.end)})
            }
            if(action==='annotate')add(data,data.color);
            else if(action==='annotate_ranges'){for(const span of data.ranges)add(span,data.color)}
            else if(action==='page_note'){
              const keys=['page','kind','text','x','y','width','height','font_family','font_color','font_size'],note=Object.fromEntries(keys.filter(key=>data[key]!==undefined).map(key=>[key,data[key]]));
              const old=items.find(n=>n.id===data.note_id);
              if(old)Object.assign(old,note);
              else items.push({...note,id:'note-'+(++nextEditId),...(note.kind==='note'?{created:1700000000}:{})});
            }else if(action==='delete_page_note'||action==='delete_annotation'){const at=items.findIndex(n=>n.id===(data.note_id||data.annotation_id));if(at>=0)items.splice(at,1)}
            else if(action==='edit_annotation')Object.assign(items.find(a=>a.id===data.annotation_id),{note:data.note,note_color:data.note_color});
            else if(action==='restore_edit'){
              for(const {before,after} of data.changes){
                const at=items.findIndex(a=>a.id===(before||after).id);
                if(at>=0)items.splice(at,1);
                if(after)items.push({...after,...(group==='annotations'?{quote:(data.id==='pdf-fixture'?pdfPages[after.page-1].text:'Alpha Beta Gamma.').slice(after.start,after.end)}:{})});
              }
            }
            const old=new Map(before.map(a=>[a.id,clean(a)])),now=new Map(items.map(a=>[a.id,clean(a)]));
            const changes=[...new Set([...old.keys(),...now.keys()])].map(id=>({before:old.get(id)||null,after:now.get(id)||null})).filter(d=>JSON.stringify(d.before)!==JSON.stringify(d.after));
            const reply=structuredClone({[group]:items,group,changes});editTokens.set(data.mutation_id,reply);
            if(action==='page_note'&&data.text==='First draft')await new Promise(resolve=>{releaseNoteSave=resolve});
            if(failedEditOnce){failedEditOnce=false;throw Error('Synthetic connection interrupted after saving')}
            return reply;
          }
          throw Error('Unexpected real API: '+path)
        }
        async function learningApi(path,data){calls.push({path,data});if(path!=='pronunciation')throw Error('Unexpected provider');return data?{metrics:{accuracy:90,fluency:72,completeness:50},words:[{word:'Read',issue:'Omission'},{word:'extra',issue:'Insertion'},{word:'this',issue:'Mispronunciation'}],tips:['Read — 빠진 단어로 감지됐습니다.','extra — 원문에 없는 단어로 감지됐습니다.','this — 발음 연습이 필요합니다.']}:{enabled:true}}
        const confirmPronunciationTransfer=async()=>true,recordingWav=async()=> 'fake-wav';
        const gardenCredit=()=>{};
        function createSelectableSpeech(opts){if(opts.nativeReader)readerOptions=opts;let state='idle';return {
            start(t){heard.push(t);state='playing';opts.onState(state);opts.onWord?.(0);return Promise.resolve()},
            stop(){state='idle';opts.onState(state);opts.onWord?.(null)},
            pause(){state='paused';opts.onState(state)},resume(){if(opts.nativeReader)readerResumes++;state='playing';opts.onState(state)},
            seekText(offset){if(opts.nativeReader&&offset===seekableOffset){opts.onWord?.(offset);return true}return false},
            skip(seconds){if(seconds<0&&opts.nativeReader)opts.onBackwardBoundary?.(seconds,0)},seek(){},get state(){return state}
        }}
        Object.defineProperty(navigator,'mediaDevices',{configurable:true,value:{getUserMedia:async()=>{
          tracks++;let stopped=false;return {getTracks:()=>[{stop(){if(!stopped){stopped=true;tracks--}}}]}
        }}});
        window.MediaRecorder=class{constructor(){this.state='inactive';this.mimeType='audio/webm'}start(){this.state='recording'}stop(){this.state='inactive';queueMicrotask(()=>{this.ondataavailable?.({data:new Blob(['synthetic-voice'])});this.onstop?.()})}};
        """
        extra='<button id="studentReaderOpen"></button><form id="readerPolicyForm"><button></button></form><span id="readerPolicyStatus"></span><dialog id="learningToolsDialog"><div id="learningToolsBody"></div></dialog>'
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for role,width in [('teacher',1000),('student:fixture',390)]:
                    page=browser.new_page(viewport={'width':width,'height':820})
                    page.set_content(styles+'<main class="wrap">'+markup+extra+'</main>')
                    dropdown=(ROOT/'frontend/js/compact-navigation.js').read_text(encoding='utf-8').split('// STUDIO_WORKSPACE_TABS')[1].split('// End shared disclosure helper')[0]
                    # The harness already includes UI_CONTROLS. Loading it twice redeclares shared state.
                    errors=[];page.on('pageerror',lambda err:errors.append(str(err)))
                    page.add_script_tag(path=ROOT/'frontend/js/studio-browser.js')
                    page.add_script_tag(path=ROOT/'frontend/js/studio-dates.js')
                    page.add_script_tag(path=ROOT/'frontend/js/studio-autosave.js')
                    page.add_script_tag(content=harness+dropdown+(ROOT/'frontend/js/speech-engine.js').read_text(encoding='utf-8')+(ROOT/'frontend/js/study-source.js').read_text(encoding='utf-8')+(ROOT/'frontend/js/study-runtime.js').read_text(encoding='utf-8')+'\n'.join(fragments)+(ROOT/'frontend/js/teacher-reader.js').read_text(encoding='utf-8'))
                    self.assertEqual(errors,[])
                    page.evaluate("""role=>{owner=role;student=role==='teacher'?null:{id:'fixture'};admin=!student;window.teacherReader.open()}""",role)
                    toggle=page.locator('#readerShadowToggle')
                    expect(toggle).to_be_disabled()
                    expect(page.locator('#teacherReaderPage')).to_have_class(re.compile('reader-empty'))
                    expect(page.locator('#readerLibrary')).to_be_visible()
                    expect(page.locator('.document-reader-dock')).to_be_hidden()
                    expect(page.locator('#readerPaper')).to_be_hidden()
                    if width<=760:
                        hero=page.locator('.reader-hero')
                        expect(page.locator('.reader-mobile-menu')).to_have_count(0)
                        expect(page.locator('.reader-sidebar')).to_be_hidden()
                        expect(page.locator('.reader-paper-tools')).to_be_hidden()
                        expect(page.locator('#readerProgress')).to_be_hidden()
                        self.assertLessEqual(hero.bounding_box()['height'],100)
                        for selector in ('.reader-hero','.reader-document-actions','#readerLibrary'):
                            self.assertTrue(page.locator(selector).evaluate('el=>el.scrollWidth<=el.clientWidth+2'),selector)
                    add_toggle=page.locator('#readerAddToggle')
                    upload_button=page.locator('#readerUploadOpen')
                    expect(page.locator('#readerLibraryOpen')).to_be_hidden()
                    expect(page.locator('.reader-information')).to_have_count(0)
                    expect(page.locator('#readerBookmark')).to_be_hidden()
                    expect(add_toggle).to_have_css('background-color','rgb(255, 255, 255)')
                    expect(add_toggle).to_have_css('color','rgb(31, 41, 55)')
                    add_toggle.click()
                    expect(page.locator('#readerFolderNew')).to_be_hidden()
                    expect(upload_button).to_be_visible()
                    expect(upload_button).to_have_accessible_name('파일 열기')
                    expect(upload_button.locator('svg')).to_be_visible()
                    expect(page.locator('#readerEntryOpen')).to_have_accessible_name('새 글 작성')
                    upload_button.press('Escape')
                    expect(add_toggle).to_be_focused()
                    expect(upload_button).to_be_hidden()
                    # A drop never opens a document. This signed-out fixture has no library to store it in.
                    page.evaluate("""()=>{
                        const data=new DataTransfer();data.items.add(new File(['%PDF-synthetic'],'Dropped.pdf',{type:'application/pdf'}));
                        window.readerDropFixture=data;
                        const root=document.querySelector('#teacherReaderPage');
                        root.dispatchEvent(new DragEvent('dragenter',{bubbles:true,cancelable:true,dataTransfer:data}));
                        root.dispatchEvent(new DragEvent('dragover',{bubbles:true,cancelable:true,dataTransfer:data}));
                    }""")
                    expect(page.locator('#teacherReaderPage')).to_have_class(re.compile('reader-file-drop-active'))
                    page.evaluate("""()=>document.querySelector('#teacherReaderPage').dispatchEvent(new DragEvent('drop',{bubbles:true,cancelable:true,dataTransfer:readerDropFixture}))""")
                    expect(page.locator('#teacherReaderPage')).not_to_have_class(re.compile('reader-file-drop-active'))
                    expect(page.locator('#teacherReaderPage')).to_have_class(re.compile('reader-empty'))
                    page.evaluate("teacherReader.importFile(readerDropFixture.files[0]||new File(['%PDF-synthetic'],'Dropped.pdf',{type:'application/pdf'}))")
                    expect(page.locator('#readerTitle')).to_have_text('Dropped.pdf')
                    expect(upload_button).to_be_enabled()
                    if width<=760:
                        expand=page.locator('#readerMobileExpand')
                        expect(expand).to_be_visible()
                        expect(expand).to_have_attribute('aria-expanded','false')
                        expect(page.locator('.reader-hero > #readerShadowToggle')).to_be_visible()
                        expect(page.locator('.reader-paper-tools')).to_be_hidden()
                        expect(page.locator('#readerProgress')).to_be_visible()
                        expect(page.locator('#readerLibraryOpen')).to_be_visible()
                        expect(page.locator('#readerTransport > button:visible')).to_have_count(2)
                        self.assertTrue(page.locator('.document-reader-dock').evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                        expand.click()
                        expect(expand).to_have_attribute('aria-expanded','true')
                    expect(add_toggle).to_be_hidden()
                    pager=page.locator('#teacherReaderPage .reader-page-stepper')
                    expect(pager).to_be_visible()
                    host='.reader-progress' if width<=390 else '.reader-paper-tools'
                    self.assertTrue(pager.evaluate('(e, host)=>e.parentElement.matches(host)',host))
                    self.assertLessEqual(pager.bounding_box()['x']+pager.bounding_box()['width'],width)
                    prev_page=pager.get_by_role('button',name='이전 페이지',exact=True)
                    next_page=pager.get_by_role('button',name='다음 페이지',exact=True)
                    expect(prev_page).to_have_attribute('data-study-icon','page-previous')
                    expect(next_page).to_have_attribute('data-study-icon','page-next')
                    expect(prev_page).to_be_disabled()
                    expect(pager.locator('#readerPageText')).to_have_text('1 / 3')
                    next_page.click()
                    expect(pager.locator('#readerPageText')).to_have_text('2 / 3')
                    next_page.click()
                    expect(next_page).to_be_disabled()
                    prev_page.click()
                    prev_page.click()
                    expect(prev_page).to_be_disabled()
                    if width<=390:
                        # Exercise a long page counter with larger system text on a small phone.
                        page.set_viewport_size({'width':320,'height':740})
                        page.evaluate("""()=>{document.documentElement.style.fontSize='20px';document.querySelector('#readerPageText').textContent='100 / 350'}""")
                        page.evaluate('()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))')
                        slider=page.locator('#readerProgress').bounding_box()
                        self.assertGreaterEqual(slider['width'],48)
                        self.assertLessEqual(slider['x']+slider['width'],page.locator('#readerBackToReading').bounding_box()['x'])
                        page.evaluate("""()=>{document.documentElement.style.fontSize='';document.querySelector('#readerPageText').textContent='1 / 3'}""")
                        page.set_viewport_size({'width':width,'height':820})
                    # A saved PDF exposes its actual outline above personal bookmarks;
                    # the bookmark is a direct, location-specific toggle.
                    outline=page.locator('#readerOutline')
                    bookmarks=page.locator('#readerBookmarks')
                    bookmark=page.locator('#readerBookmark')
                    expect(outline).to_have_attribute('open','')
                    expect(outline).not_to_have_attribute('hidden','')
                    expect(outline.locator('button').first).to_have_text('Chapter 1 · 1쪽')
                    expect(bookmarks).not_to_have_attribute('open','')
                    self.assertTrue(outline.evaluate("el=>el.nextElementSibling.id==='readerBookmarks'&&el.nextElementSibling.nextElementSibling.id==='readerPageNavigation'"))
                    expect(bookmark).to_be_visible()
                    self.assertTrue(bookmark.evaluate("e=>decodeURIComponent(getComputedStyle(e,'::before').backgroundImage).includes('#f3df91')"))
                    self.assertEqual(page.locator('.reader-file-actions button').evaluate_all('els=>els.map(e=>e.dataset.studyIcon)'),['shadowing','bookmark','download','save'])
                    for w,h in [(1440,900),(761,900),(390,820),(320,820),(667,350),(844,360),(width,820)]:
                        page.set_viewport_size(dict(width=w,height=h))
                        page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))")
                        expand=page.locator('#readerMobileExpand')
                        if expand.is_visible() and expand.get_attribute('aria-expanded')=='false': expand.click()
                        bar=page.locator('.reader-paper-tools')
                        expect(bar).to_be_visible()
                        boxes=bar.locator('.reader-file-actions button, .reader-mobile-tools > summary').evaluate_all(
                            'els=>els.map(e=>e.getBoundingClientRect().toJSON())')
                        # Portrait phones shrink every toolbar button by the same amount.
                        self.assertEqual({round(b['height']) for b in boxes},{44},w)
                        self.assertLessEqual(max(b['width'] for b in boxes)-min(b['width'] for b in boxes),.1,w)
                        self.assertGreaterEqual(boxes[0]['width'],44 if w>700 or 390<w<500 else 32,w)
                        self.assertEqual(len({round(b['top']) for b in boxes}),1,w)
                        # The desktop header ends in the same columns as the document tools below it.
                        if w>760 and not page.locator('.reader-landscape-toolbar').count():
                            end=page.locator('.reader-grouped-dock').locator('#readerLibraryOpen, #readerFocusToggle, #readerBackToReading, .reader-dock-settings > summary')
                            positions=end.evaluate_all('els=>els.filter(e=>e.offsetWidth).map(e=>e.getBoundingClientRect().left).sort((a,b)=>a-b)')
                            self.assertEqual(len(positions),4,w)
                            for x,box in zip(positions,boxes[-4:]):
                                self.assertAlmostEqual(x,box['left'],delta=1,msg=w)
                        self.assertEqual([round(b['x']-a['right']) for a,b in zip(boxes,boxes[1:])],[4]*(1 if page.locator('.reader-one-row').count() else 4),w)
                        skips=page.locator('#readerTransport button.speech-skip:visible')
                        self.assertEqual(skips.count(),2,w)
                        self.assertTrue(skips.evaluate_all('els=>els.every(el=>el.scrollWidth<=el.clientWidth)'),w)
                        self.assertLessEqual(boxes[-1]['right'],w)
                        self.assertTrue(bar.evaluate('e=>e.scrollWidth<=e.clientWidth+1'),w)
                    expect(bookmark).to_have_attribute('aria-pressed','false')
                    bookmark.click()
                    expect(bookmark).to_have_attribute('aria-pressed','true')
                    expect(bookmark).to_have_attribute('title','책갈피 해제')
                    expect(bookmarks).to_contain_text('Saved word')
                    bookmark.click()
                    expect(bookmark).to_have_attribute('aria-pressed','false')
                    expect(bookmark).to_have_attribute('title','책갈피 추가')
                    expect(bookmarks).to_contain_text('저장된 책갈피가 없습니다.')
                    self.assertEqual(page.evaluate('outlineCalls.length'),1)
                    page.locator('#readerLibraryOpen').click()
                    page.evaluate('outlineFixture=[]')
                    expect(page.locator('#teacherReaderPage')).to_have_class(re.compile('reader-empty'))
                    expect(page.locator('#readerLibrary')).to_be_visible()
                    expect(page.locator('.document-reader-dock')).to_be_hidden()
                    add_toggle.click()
                    page.locator('#readerEntryOpen').click()
                    expect(page.locator('dialog#readerEntryDialog')).to_be_visible()
                    expect(page.locator('#readerEntrySave')).to_be_hidden()
                    expect(page.locator('#readerText')).to_be_focused()
                    passage='Read this. Read this. Another sentence.'
                    page.locator('#readerText').fill(passage)
                    page.locator('#readerLoadText').click()
                    expect(toggle).to_be_enabled()
                    expect(page.locator('#readerLibrary')).to_be_hidden()
                    expect(add_toggle).to_be_hidden()
                    expect(page.locator('.reader-page-stepper')).to_be_hidden()
                    transport=page.locator('#readerTransport')
                    # The loaded dock retains its order in the header at every normal width;
                    # only explicit focus moves it into the workspace.
                    page.evaluate("window.originalReaderDock=document.querySelector('.document-reader-dock')")
                    page.set_viewport_size({'width':1440,'height':900})
                    expect(page.locator('.reader-hero > .document-reader-dock')).to_have_count(1)
                    self.assertTrue(page.locator('.reader-hero').evaluate('el=>el.scrollWidth<=el.clientWidth+2'))
                    boxes=[page.locator(s).bounding_box() for s in ('.reader-page-title','#readerTransport .reader-play','#readerLibraryOpen')]
                    self.assertLessEqual(max(b['y']+b['height']/2 for b in boxes)-min(b['y']+b['height']/2 for b in boxes),5)
                    self.assertGreaterEqual(page.locator('#readerProgress').bounding_box()['width'],100)
                    # Sentence navigation is never hidden in playback settings.
                    sentence_nav=transport
                    expected_icons=['play','stop','skip-back','10초 뒤로','10초 앞으로','skip-forward']
                    for layout_width in (1440,1024,761,760,390,320):
                        page.set_viewport_size({'width':layout_width,'height':900})
                        page.evaluate("()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))")
                        if layout_width<=760:
                            expand=page.locator('#readerMobileExpand')
                            expect(expand).to_be_visible()
                            if expand.get_attribute('aria-expanded')=='false':
                                expect(transport.locator(':scope > button:visible')).to_have_count(2)
                                expect(page.locator('.reader-paper-tools')).to_be_hidden()
                                expand.click()
                        self.assertEqual(transport.locator(':scope > button:visible').evaluate_all("els=>els.map(e=>e.dataset.speechAction||e.dataset.studyIcon||e.getAttribute('aria-label'))"),expected_icons)
                        self.assertEqual(transport.locator('.reader-transport-group-start').evaluate_all("els=>els.map(e=>e.dataset.studyIcon||e.getAttribute('aria-label'))"),['skip-back'])
                        controls=transport.locator(':scope > button:visible').evaluate_all("els=>els.map(e=>e.getBoundingClientRect().toJSON())")
                        # Every transport gap is the same.
                        self.assertAlmostEqual(controls[2]['x']-controls[1]['right'],controls[3]['x']-controls[2]['right'],delta=.5)
                        self.assertAlmostEqual(controls[4]['x']-controls[3]['right'],controls[5]['x']-controls[4]['right'],delta=1)
                        settings_button=page.locator('.document-reader-dock .reader-dock-settings>summary')
                        gear=settings_button.bounding_box()
                        # Portrait phones put the settings at the end of the row below playback.
                        row=48 if layout_width<=760 else 0
                        self.assertGreaterEqual(gear['x'],controls[4 if row else 5]['right']-1)
                        self.assertAlmostEqual(gear['y']+gear['height']/2-row,controls[5]['y']+controls[5]['height']/2,delta=3,msg=f'width={layout_width}')
                        self.assertTrue(page.locator('.document-reader-dock').evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                    page.set_viewport_size({'width':1440,'height':900})
                    expect(sentence_nav.get_by_role('button',name='이전 문장',exact=True)).to_be_visible()
                    expect(sentence_nav.get_by_role('button',name='다음 문장',exact=True)).to_be_visible()
                    page.set_viewport_size({'width':320,'height':900})
                    expand=page.locator('#readerMobileExpand')
                    expand.click()
                    expect(page.locator('#readerFocusToggle')).to_be_visible()
                    expect(expand).to_have_attribute('aria-expanded','false')
                    expect(page.locator('.reader-paper-tools')).to_be_hidden()
                    expect(transport.locator(':scope > button:visible')).to_have_count(2)
                    self.assertTrue(page.locator('.document-reader-dock').evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                    expand.click()
                    page.set_viewport_size({'width':1440,'height':900})
                    # Header/sidebar placement is synchronized by media listeners and
                    # ResizeObserver. Sample the settled desktop geometry, not a
                    # transient frame from the preceding 320px viewport.
                    expect(page.locator('#teacherReaderPage')).to_have_class(re.compile('reader-wide-header'))
                    expect(page.locator('#readerMobileExpand')).to_be_hidden()
                    page.evaluate("()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))")
                    settings=page.locator('.document-reader-dock .reader-dock-settings')
                    trigger=settings.locator(':scope > summary')
                    panel=settings.locator('.reader-settings-panel')
                    # A desktop dropdown is anchored under the gear, not the left
                    # edge of the header grid. Opening it must not resize the paper.
                    paper=page.locator('#readerPaper')
                    paper_before=paper.bounding_box()
                    trigger_before=trigger.bounding_box()
                    dock_before=page.locator('.document-reader-dock').bounding_box()
                    reader_geometry="""()=>({scrollY,viewport:innerWidth,root:document.querySelector('#teacherReaderPage').className,rects:Object.fromEntries(['.reader-hero','.document-reader-dock','.reader-toolbar','.reader-dock-settings','.reader-dock-settings>summary','.reader-settings-panel','.reader-workspace','.reader-paper-tools','#readerPaper'].map(selector=>{const el=document.querySelector(selector),r=el.getBoundingClientRect(),s=getComputedStyle(el);return [selector,{x:r.x,y:r.y,w:r.width,h:r.height,display:s.display,position:s.position}]}))})"""
                    def check_settings_edge():
                        gear=trigger.bounding_box()
                        slider=page.locator('#readerProgress').bounding_box()
                        self.assertGreaterEqual(gear['x'],slider['x']+slider['width']-1)
                        self.assertAlmostEqual(gear['y']+gear['height']/2,slider['y']+slider['height']/2,delta=3)
                        dock=page.locator('.document-reader-dock').bounding_box()
                        focus_rect=page.locator('#readerFocusToggle').bounding_box()
                        self.assertAlmostEqual(gear['y']+gear['height']/2,focus_rect['y']+focus_rect['height']/2,delta=3)
                        # Full screen follows the library; in focus mode its exit closes the player row.
                        library=page.locator('#readerLibraryOpen').bounding_box()
                        if library:
                            self.assertAlmostEqual(focus_rect['x'],library['x']+library['width']+4,delta=1)
                        first,last=(focus_rect,gear) if library else (gear,focus_rect)
                        self.assertGreaterEqual(last['x'],first['x']+first['width']-1)
                        self.assertLessEqual(dock['x']+dock['width']-last['x']-last['width'],6)
                    check_settings_edge()
                    geometry_before=page.evaluate(reader_geometry)
                    trigger.click()
                    expect(panel).to_be_visible()
                    page.wait_for_function("""()=>{const p=document.querySelector('.reader-settings-panel').getBoundingClientRect(),t=document.querySelector('.reader-dock-settings>summary').getBoundingClientRect();return Math.abs(p.left-Math.min(t.left,document.documentElement.clientWidth-8-p.width))<=2&&Math.abs(p.top-t.bottom-3)<=2}""")
                    self.assertLessEqual(panel.bounding_box()['width'],500)
                    geometry_after=page.evaluate(reader_geometry)
                    diagnostic=f"Reader settings geometry: before={geometry_before}, after={geometry_after}"
                    self.assertAlmostEqual(paper.bounding_box()['y'],paper_before['y'],delta=2,msg=diagnostic)
                    self.assertAlmostEqual(trigger.bounding_box()['x'],trigger_before['x'],delta=2,msg=diagnostic)
                    self.assertAlmostEqual(page.locator('.document-reader-dock').bounding_box()['height'],dock_before['height'],delta=2,msg=diagnostic)
                    a=panel.get_by_role('button',name='반복 시작점 지정',exact=True)
                    b=panel.get_by_role('button',name='반복 종료점 지정',exact=True)
                    expect(a).to_have_attribute('title','A · 구간 반복 시작점 지정')
                    expect(b).to_have_attribute('title','B · 구간 반복 종료점 지정 (A 이후)')
                    expect(a).to_have_attribute('aria-pressed','false')
                    expect(b).to_be_disabled()
                    expect(b).to_have_css('background-color','rgb(255, 255, 255)')
                    expect(panel.locator('.reader-sentence-controls').get_by_role('button',name='문장 반복',exact=True)).to_be_visible()
                    self.assertAlmostEqual(a.bounding_box()['y'],panel.locator('#readerPreviousPosition').bounding_box()['y'],delta=5)
                    sleep=panel.locator('.reader-sleep-field')
                    expect(sleep.locator('.reader-setting-value')).to_be_hidden()
                    expect(sleep.locator('summary')).to_have_accessible_name('취침 타이머 · 꺼짐')
                    restore=panel.locator('#readerPreviousPosition')
                    expect(restore).to_have_text('')
                    expect(restore).to_have_accessible_name('이전 읽기 위치로 돌아가기')
                    expect(restore).to_have_attribute('data-study-icon','history-position')
                    self.assertEqual(restore.bounding_box()['width'],44)
                    self.assertLessEqual(panel.bounding_box()['width'],240)
                    self.assertLessEqual(panel.bounding_box()['height'],98)
                    expect(panel.locator('.reader-page-stepper')).to_have_count(0)
                    sleep.locator(':scope > summary').click()
                    self.assertLessEqual(sleep.locator('select').bounding_box()['width'],140)
                    sleep.locator('select').select_option('15')
                    expect(sleep.locator('.reader-setting-value')).to_have_text('15분')
                    expect(sleep.locator('.reader-setting-value')).to_be_visible()
                    expect(sleep.locator('summary')).to_have_accessible_name('취침 타이머 · 15분 남음')
                    sleep.locator('select').select_option('0')
                    expect(sleep.locator('.reader-setting-value')).to_be_hidden()
                    sleep.locator(':scope > summary').click()
                    trigger.click()
                    page.set_viewport_size({'width':320,'height':820})
                    expect(page.locator('.reader-hero > .document-reader-dock')).to_have_count(1)
                    expect(page.locator('#readerMobileExpand')).to_be_visible()
                    expect(page.locator('#teacherReaderPage')).not_to_have_class(re.compile('reader-wide-header'))
                    page.evaluate("()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))")
                    paper_before=paper.bounding_box()
                    trigger_before=trigger.bounding_box()
                    trigger.click()
                    expect(panel).to_be_visible()
                    page.wait_for_function("""()=>{const p=document.querySelector('.reader-settings-panel').getBoundingClientRect(),t=document.querySelector('.reader-dock-settings>summary').getBoundingClientRect();return p.left>=7&&p.right<=document.documentElement.clientWidth-7&&Math.abs(p.top-t.bottom-3)<=2}""")
                    self.assertAlmostEqual(paper.bounding_box()['y'],paper_before['y'],delta=2)
                    self.assertAlmostEqual(trigger.bounding_box()['x'],trigger_before['x'],delta=2)
                    trigger.click()
                    page.set_viewport_size({'width':1440,'height':900})
                    expect(page.locator('.reader-hero > .document-reader-dock')).to_have_count(1)
                    page.get_by_role('button',name='집중 모드',exact=True).click()
                    expect(page.locator('.reader-workspace > .document-reader-dock')).to_have_count(1)
                    expect(page.locator('.reader-hero')).to_be_hidden()
                    check_settings_edge()
                    page.get_by_role('button',name='집중 모드 종료',exact=True).click()
                    expect(page.locator('.reader-hero > .document-reader-dock')).to_have_count(1)
                    page.set_viewport_size({'width':width,'height':820})
                    expect(page.locator('.reader-hero > .document-reader-dock')).to_have_count(1)
                    self.assertTrue(page.evaluate("originalReaderDock===document.querySelector('.document-reader-dock')"))
                    for action in ('play','stop'):
                        control=transport.locator(f'[data-speech-action="{action}"]')
                        self.assertTrue(control.evaluate("""button=>{const b=button.getBoundingClientRect(),s=button.querySelector('svg').getBoundingClientRect();return Math.abs((b.left+b.right)-(s.left+s.right))<=2&&Math.abs((b.top+b.bottom)-(s.top+s.bottom))<=2}"""))
                    page.mouse.move(0,0)
                    expect(transport.locator('.reader-play')).to_have_css('background-color','rgb(255, 255, 255)')
                    for label in ('재생','10초 뒤로','10초 앞으로','이전 문장','다음 문장'):
                        expect(transport.get_by_role('button',name=label,exact=True)).to_have_css('color','rgb(36, 59, 83)')
                    expect(page.locator('.document-reader-dock .reader-dock-settings>summary')).to_have_css('color','rgb(32, 54, 87)')
                    expect(page.locator('#readerProgress')).to_have_css('accent-color','rgb(36, 59, 83)')
                    expect(page.locator('#readerProgress')).to_be_visible()
                    expect(page.locator('#readerLibraryOpen')).to_have_css('color','rgb(32, 54, 87)')
                    # Stopped transport navigates without triggering speech.
                    length=page.evaluate('heard.length')
                    start=page.locator('#readerProgress').input_value()
                    page.get_by_role('button',name='10초 앞으로').click()
                    self.assertGreater(int(page.locator('#readerProgress').input_value()),int(start))
                    page.get_by_role('button',name='10초 뒤로').click()
                    self.assertEqual(page.locator('#readerProgress').input_value(),start)
                    self.assertEqual(page.evaluate('heard.length'),length)
                    sentence_nav.get_by_role('button',name='다음 문장',exact=True).click()
                    self.assertGreater(int(page.locator('#readerProgress').input_value()),int(start))
                    sentence_nav.get_by_role('button',name='이전 문장',exact=True).click()
                    self.assertEqual(page.locator('#readerProgress').input_value(),start)
                    self.assertEqual(page.evaluate('heard.length'),length)
                    # Sentence jumps intentionally set the previous-position action.
                    # Consume it and return silently to the beginning before the independent undo scenario.
                    settings.locator(':scope > summary').click()
                    previous_location=page.locator('#readerPreviousPosition')
                    expect(previous_location).to_be_enabled()
                    previous_location.click()
                    expect(previous_location).to_be_disabled()
                    settings.locator(':scope > summary').click()
                    page.get_by_role('button',name='10초 뒤로',exact=True).click()
                    self.assertEqual(page.locator('#readerProgress').input_value(),start)
                    self.assertEqual(page.evaluate('heard.length'),length)
                    # Keep the single sidebar control beside the sidebar, never in playback settings.
                    sidebar=page.locator('#readerPageSidebar')
                    panel_toggle=page.locator('.reader-page-toggle')
                    expect(panel_toggle).to_have_attribute('aria-controls','readerPageSidebar')
                    self.assertTrue(panel_toggle.evaluate("e=>e.previousElementSibling.id==='readerPageSidebar'"))
                    if not sidebar.is_visible():
                        panel_toggle.click()
                    expect(sidebar).to_be_visible()
                    self.assertAlmostEqual(sidebar.bounding_box()['x']+sidebar.bounding_box()['width'],panel_toggle.bounding_box()['x'],delta=12)
                    panel_toggle.click()
                    expect(sidebar).to_be_hidden()
                    expect(panel_toggle).to_be_visible()
                    panel_toggle.click()
                    expect(sidebar).to_be_visible()
                    if width<=760:
                        panel_toggle.click()
                    document_tools=page.locator('.reader-mobile-tools')
                    if width<=760:
                        expect(document_tools).to_be_visible()
                        expect(document_tools).not_to_have_attribute('open','')
                        expect(page.locator('#readerVoice')).to_be_hidden()
                        expect(page.locator('#readerSpeed')).to_be_hidden()
                        expect(page.locator('#readerShadowToggle')).to_be_visible()
                        self.assertLess(page.locator('.reader-inline-controls').bounding_box()['height'],180)
                        document_tools.locator(':scope > summary').click()
                    if width<=760:
                        document_tools.evaluate("e=>e.open=false")
                        page.set_viewport_size({'width':320,'height':740})
                        expect(page.locator('.document-reader-dock')).to_have_class(re.compile('study-single-row'))
                        expect(page.locator('#readerProgress')).to_be_visible()
                        expect(page.locator('.reader-page-toggle')).to_be_visible()
                        # Two compact rows preserve 44px navigation targets at 320px.
                        self.assertLessEqual(page.locator('.document-reader-dock').bounding_box()['height'],115)
                        expect(sentence_nav.get_by_role('button',name='이전 문장',exact=True)).to_be_visible()
                        expect(sentence_nav.get_by_role('button',name='다음 문장',exact=True)).to_be_visible()
                        for selector in ('.reader-hero','.reader-document-actions','.document-reader-dock','.reader-toolbar'):
                            self.assertTrue(page.locator(selector).evaluate('el=>el.scrollWidth<=el.clientWidth+2'),selector)
                        page.set_viewport_size({'width':width,'height':820})
                    # A landscape phone can be wider than the portrait breakpoint.
                    document_tools.evaluate("e=>e.open=false")
                    page.set_viewport_size({'width':844,'height':360})
                    expect(document_tools).to_be_visible()
                    expect(document_tools).not_to_have_attribute('open','')
                    expect(page.locator('#readerVoice')).to_be_hidden()
                    expect(page.locator('#readerSpeed')).to_be_hidden()
                    expect(page.locator('.reader-inline-controls')).to_have_class(re.compile('study-single-row'))
                    focus=page.get_by_role('button',name='집중 모드',exact=True)
                    focus.click()
                    expect(page.locator('#teacherReaderPage')).to_have_class(re.compile('reader-focus-mode'))
                    expect(document_tools).not_to_have_attribute('open','')
                    self.assertLess(page.locator('.reader-inline-controls').bounding_box()['height'],80)
                    bar=page.locator('.reader-inline-controls').bounding_box()
                    area=page.locator('#readerPaper').bounding_box()
                    self.assertLessEqual(bar['y']+bar['height'],area['y']+2)
                    self.assertGreaterEqual(bar['x'],-1)
                    self.assertLessEqual(bar['x']+bar['width'],844+1)
                    check_settings_edge()
                    # Essential transport and progress must fit without inner horizontal scrolling.
                    for selector in ('.reader-inline-controls','.reader-toolbar','#readerTransport'):
                        self.assertTrue(page.locator(selector).evaluate('el=>el.scrollWidth<=el.clientWidth+2'),selector)
                    expect(page.locator('#readerTransport [data-speech-action="play"]')).to_be_visible()
                    expect(page.locator('#readerTransport .reader-play')).to_have_count(1)
                    expect(page.locator('#readerTransport [data-speech-action=stop]')).to_be_visible()
                    expect(page.locator('#readerTransport [data-playback-state]')).to_have_count(1)
                    expect(page.get_by_label('10초 뒤로',exact=True)).to_be_visible()
                    expect(page.get_by_label('10초 앞으로',exact=True)).to_be_visible()
                    expect(page.locator('#readerProgress')).to_be_visible()
                    expect(page.locator('.document-reader-dock .study-dock-toggle')).to_be_hidden()

                    self.assertGreater(page.locator('#readerPaper').bounding_box()['height'],180)
                    expect(page.get_by_role('button',name='집중 모드 종료',exact=True)).to_be_visible()
                    expect(page.locator('body > header')).to_be_hidden()
                    expect(page.locator('#teacherReaderPage .reader-focus-brand')).to_have_count(0)
                    document_tools.locator('summary').first.click()
                    expect(toggle).to_be_visible()
                    page.get_by_role('button',name='집중 모드 종료',exact=True).click()
                    # Opening tools before focus must restore them even on an already compact phone.
                    document_tools.locator(':scope > summary').click()
                    playback_settings=page.locator('.document-reader-dock .reader-dock-settings')
                    playback_settings.locator(':scope > summary').click()
                    expect(document_tools).to_have_attribute('open','')
                    expect(playback_settings).to_have_attribute('open','')
                    focus.click()
                    expect(document_tools).not_to_have_attribute('open','')
                    expect(playback_settings).not_to_have_attribute('open','')
                    page.get_by_role('button',name='집중 모드 종료',exact=True).click()
                    expect(document_tools).to_have_attribute('open','')
                    expect(playback_settings).to_have_attribute('open','')
                    playback_settings.locator(':scope > summary').click()
                    document_tools.locator(':scope > summary').click()
                    page.set_viewport_size({'width':width,'height':820})
                    if width<=760:
                        document_tools.locator('summary').first.click()
                    before=page.locator('#readerPaper').inner_html()
                    toggle.click()
                    panel=page.locator('#readerShadowPanel')
                    expect(panel).to_be_visible()
                    shadow_settings=panel.locator('.reader-dock-settings')
                    expect(panel.get_by_label('영어 음성')).to_be_hidden()
                    expect(panel.get_by_label('재생 속도')).to_be_hidden()
                    expect(panel.locator('.reader-shadow-recording-notice')).to_be_hidden()
                    expect(panel.get_by_role('button',name='발음 피드백',exact=True)).to_be_hidden()
                    expect(panel.locator('.shadow-segment-navigation')).to_contain_text('1 /')
                    shadow_settings.locator('summary').click()
                    expect(panel.get_by_label('영어 음성')).to_be_visible()
                    expect(panel.get_by_label('재생 속도')).to_be_visible()
                    expect(panel.locator('.reader-shadow-mode-hint')).to_have_count(0)
                    expect(panel.get_by_role('checkbox',name='동시 쉐도잉',include_hidden=True)).to_have_count(0)
                    page.wait_for_function("""()=>{const p=document.querySelector('.reader-shadow-settings-panel').getBoundingClientRect(),t=document.querySelector('.reader-shadow-dock .reader-dock-settings>summary').getBoundingClientRect();return p.left>=7&&p.right<=document.documentElement.clientWidth-7&&Math.abs(p.top-t.bottom-3)<=3}""")
                    shadow_settings.locator('summary').click()
                    self.assertTrue(panel.locator('.reader-shadow-dock').evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                    expect(panel.locator('.diary-seek>span')).to_be_visible()
                    expect(panel.locator('.learning-passage')).to_have_count(0)
                    expect(page.locator('#learningToolsDialog')).not_to_be_visible()
                    panel.get_by_role('button',name='다음 연습 구간').click()
                    # Second repeated sentence, not the first occurrence.
                    self.assertEqual(page.evaluate("Array.from(CSS.highlights.get('studio-reading-active'))[0].startContainer.parentElement.dataset.offset"),'11')
                    self.assertEqual(page.locator('#readerPaper').inner_html(),before)
                    panel.get_by_role('button',name='녹음',exact=True).click()
                    expect(panel.get_by_role('button',name='정지',exact=True)).to_be_enabled()
                    page.wait_for_function('tracks===1')
                    panel.get_by_role('button',name='정지',exact=True).click()
                    page.wait_for_function('tracks===0')
                    expect(panel.locator('audio')).to_be_visible()
                    expect(panel.locator('.reader-shadow-recording-notice')).to_have_text('임시 녹음 · 구간 이동 또는 닫기 시 삭제')
                    expect(panel.locator('.reader-shadow-recording-notice')).to_be_visible()
                    panel.get_by_role('button',name='발음 피드백',exact=True).click()
                    drawer=page.locator('#readerPronunciationDrawer')
                    expect(drawer).to_be_visible()
                    expect(drawer).not_to_have_attribute('open','')
                    expect(page.locator('.reader-pronunciation-guidance .studio-learning-point')).to_be_visible()
                    # Explicit result disclosure on compact layouts, outside the recording controls.
                    expect(panel.locator('.pronunciation-results')).to_have_count(0)
                    # Check the transition where the player used to strand the result button.
                    original_viewport=page.viewport_size
                    for screen_width in (320,390,480,520,540,560,761,768):
                        page.set_viewport_size(dict(width=screen_width,height=820))
                        results=panel.locator('.reader-shadow-recording-results')
                        first,second=results.locator('button:visible').all()
                        a,b=first.bounding_box(),second.bounding_box()
                        self.assertAlmostEqual(a['y'],b['y'],delta=1)
                        self.assertAlmostEqual(a['height'],b['height'],delta=1)
                        self.assertGreaterEqual(a['height'],44)
                        self.assertAlmostEqual(b['x']-a['x']-a['width'],8,delta=1)
                        self.assertTrue(results.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                    page.set_viewport_size(original_viewport)
                    panel.get_by_role('button',name='결과 보기',exact=True).click()
                    expect(drawer).to_have_attribute('open','')
                    expect(drawer.locator('.pronunciation-kind').first).to_have_text('누락된 단어')
                    expect(drawer.get_by_text('추가된 단어')).to_be_visible()
                    self.assertEqual(page.evaluate("calls.filter(x=>x.data).at(-1).data.reference"),'Read this.')
                    # The exact recorded occurrence is marked; an insertion never highlights source text.
                    self.assertEqual(page.evaluate("Array.from(CSS.highlights.get('studio-pronunciation-omitted'))[0].startContainer.dataset.offset"),'11')
                    drawer.get_by_role('button',name='Read',exact=True).click()
                    self.assertEqual(page.evaluate("Array.from(CSS.highlights.get('studio-pronunciation-current'))[0].startContainer.dataset.offset"),'11')
                    drawer.get_by_role('button',name='extra',exact=True).click()
                    self.assertFalse(page.evaluate("CSS.highlights.has('studio-pronunciation-current')"))
                    save_word=drawer.locator('button[data-notebook-action="vocab"]')
                    if role=='teacher':
                        expect(save_word).to_have_count(0)
                    else:
                        expect(save_word).to_have_accessible_name('단어장에 추가')
                        expect(save_word.locator('svg')).to_be_visible()
                        self.assertEqual(save_word.evaluate("b=>getComputedStyle(b,'::before').content"),'"+"')
                    drawer.get_by_role('button',name='선택 단어 듣기').click()
                    self.assertEqual(page.evaluate("heard.at(-1)"),'extra')
                    panel.get_by_role('button',name='정지',exact=True).click()
                    self.assertEqual(page.locator('#readerPaper').inner_html(),before)
                    if width>760:
                        page.set_viewport_size({'width':1440,'height':820})
                        expect(drawer).to_have_attribute('open','')
                        paper_box=page.locator('#readerPaper').bounding_box()
                        feedback_box=drawer.bounding_box()
                        self.assertAlmostEqual(paper_box['y'],feedback_box['y'],delta=3)
                        self.assertGreaterEqual(feedback_box['x'],paper_box['x']+paper_box['width']-2)
                        self.assertGreater(paper_box['width'],500)
                        focus.click()
                        expect(drawer).not_to_have_attribute('open','')
                        page.get_by_role('button',name='집중 모드 종료',exact=True).click()
                        expect(drawer).to_have_attribute('open','')
                        page.set_viewport_size({'width':width,'height':820})
                    if width<=760:
                        page_toggle=page.locator('.reader-page-toggle')
                        self.assertLessEqual(page_toggle.bounding_box()['x']+page_toggle.bounding_box()['width'],width+2)
                    overflow=page.evaluate("""()=>({viewport:innerWidth,scroll:document.documentElement.scrollWidth,offenders:[...document.querySelectorAll('#teacherReaderPage *')].filter(e=>{const b=e.getBoundingClientRect();return b.width>0&&b.right>innerWidth+2&&getComputedStyle(e).visibility!=='hidden'}).slice(0,12).map(e=>[e.id,String(e.className),Math.round(e.getBoundingClientRect().right)])})""")
                    self.assertLessEqual(overflow['scroll'],overflow['viewport']+2,overflow)
                    panel.get_by_role('button',name='다음 연습 구간').click()
                    expect(drawer).to_be_hidden()
                    self.assertFalse(page.evaluate("CSS.highlights.has('studio-pronunciation-omitted')"))
                    expect(panel.locator('audio')).to_be_hidden()
                    expect(panel.locator('.reader-shadow-recording-notice')).to_be_hidden()
                    expect(panel.get_by_role('button',name='발음 피드백',exact=True)).to_be_hidden()
                    if width<=760:
                        expect(document_tools).not_to_have_attribute('open','')
                        document_tools.locator(':scope > summary').click()
                    toggle.click()
                    expect(panel).to_be_hidden()
                    if width<=760:
                        document_tools.locator(':scope > summary').click()
                    # One undo restores the exact pre-jump position without playing.
                    restore=page.locator('#readerPreviousPosition')
                    expect(restore).to_be_disabled()
                    count=page.evaluate('heard.length')
                    page.locator('#readerPaper span[data-offset="11"]').click()
                    expect(restore).to_be_enabled()
                    self.assertEqual(page.evaluate('heard.length'),count)
                    expect(page.locator('#readerPaper .reader-selected')).to_have_text('Read')
                    settings=page.locator('.document-reader-dock .reader-dock-settings')
                    expect(restore).to_be_hidden()
                    settings.locator(':scope > summary').click()
                    restore.click()
                    settings.locator(':scope > summary').click()
                    expect(restore).to_be_disabled()
                    self.assertEqual(page.evaluate('heard.length'),count)
                    expect(page.locator('#readerProgressText')).to_have_text('0%')
                    # Multiple input events from one scrub gesture retain the starting position.
                    page.locator('#readerProgress').evaluate("el=>{for(const v of [350,800]){el.value=v;el.dispatchEvent(new Event('input',{bubbles:true}))}el.dispatchEvent(new Event('change',{bubbles:true}))}")
                    expect(restore).to_be_enabled()
                    expect(restore).to_be_hidden()
                    settings.locator(':scope > summary').click()
                    restore.click()
                    settings.locator(':scope > summary').click()
                    expect(page.locator('#readerProgressText')).to_have_text('0%')
                    # The floating player is off until explicitly enabled; compact mode keeps its toggle in settings.
                    page.locator('#readerTransport [data-speech-action=play]').click()
                    page.mouse.move(0,0)
                    expect(page.locator('#readerTransport .reader-play')).to_have_css('background-color','rgb(36, 59, 83)')
                    expect(page.locator('.study-mini-dock')).to_have_count(0)
                    settings=page.locator('.document-reader-dock .reader-dock-settings')
                    expect(settings.locator('#readerVolume')).to_be_hidden()
                    float_toggle=page.locator('.document-reader-dock .study-dock-toggle')
                    expect(float_toggle).to_be_hidden()
                    settings.locator(':scope > summary').click()
                    expect(float_toggle).to_be_visible()
                    settings.locator('summary[data-study-icon="volume"]').click()
                    expect(settings.locator('#readerVolume')).to_be_visible()
                    voice_button=settings.locator('summary[data-study-icon="voice-select"]')
                    expect(voice_button).to_have_attribute('title','읽기 음성 선택')
                    expect(voice_button).to_have_attribute('aria-label','읽기 음성 선택')
                    expect(settings.locator('summary[data-study-icon="voice"]')).to_have_count(0)
                    voice_button.click()
                    expect(settings.locator('#readerVoice')).to_be_visible()
                    expect(settings.locator('#readerVoice')).to_have_attribute('aria-label','읽기 음성')
                    expect(settings.locator('#readerVolume')).to_be_hidden()
                    settings.locator('summary[data-study-icon="gauge"]').click()
                    expect(settings.locator('#readerSpeed')).to_be_visible()
                    self.assertTrue(restore.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                    float_toggle.scroll_into_view_if_needed()
                    self.assertTrue(float_toggle.evaluate('e=>{const r=e.getBoundingClientRect();return e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))}'))
                    float_toggle.click()
                    mini=page.locator('.study-mini-dock')
                    expect(mini).to_be_visible()
                    expect(mini.locator('.mini-settings')).to_be_hidden()
                    if width<=760:
                        self.assertLess(mini.bounding_box()['height'],150)
                    mini.get_by_label('플로팅 플레이어 설정').click()
                    expect(mini.locator('.mini-settings select')).to_be_visible()
                    expect(mini.locator('.mini-settings select')).to_have_attribute('aria-label','읽기 음성')
                    mini.get_by_label('플로팅 플레이어 설정').click()
                    # Closing stops playback and suppression survives inline play.
                    page.locator('.study-mini-dock .reader-unpin').click()
                    expect(page.locator('.study-mini-dock')).to_have_count(0)
                    expect(page.locator('#readerTransport [data-speech-action=play]')).to_be_enabled()
                    page.locator('#readerTransport [data-speech-action=play]').click()
                    page.wait_for_timeout(250)
                    expect(page.locator('.study-mini-dock')).to_have_count(0)
                    reopen=page.locator('.document-reader-dock .study-dock-toggle')
                    self.assertLess(reopen.bounding_box()['width'],page.locator('.document-reader-dock').bounding_box()['width']*.8)
                    reopen.click()
                    expect(page.locator('.study-mini-dock')).to_be_visible()
                    settings.locator(':scope > summary').click()
                    # Explicit selection uses the same panel with the correct offset.
                    page.evaluate("""()=>{const words=document.querySelectorAll('#readerPaper span[data-offset]'),r=document.createRange();r.setStart(words[2].firstChild,0);r.setEnd(words[3].firstChild,4);getSelection().removeAllRanges();getSelection().addRange(r);document.dispatchEvent(new Event('selectionchange'))}""")
                    page.locator('#readerSelectionShadow').click()
                    expect(panel).to_be_visible()
                    self.assertEqual(page.evaluate("Array.from(CSS.highlights.get('studio-reading-active'))[0].startContainer.parentElement.dataset.offset"),'11')
                    panel.get_by_role('button',name='녹음',exact=True).click()
                    page.wait_for_function('tracks===1')
                    page.locator('.study-mini-dock .reader-switch-mode').select_option('0')
                    page.wait_for_function('tracks===0')
                    expect(panel.locator('audio')).to_be_visible()
                    panel.get_by_role('button',name='다시 녹음',exact=True).click()
                    page.wait_for_function('tracks===1')
                    page.evaluate("window.teacherReader.stop();currentStudioView='account'")
                    page.wait_for_function('tracks===0')
                    expect(panel).to_be_hidden()
                    self.assertEqual(panel.locator('audio').count(),0)
                    page.evaluate("currentStudioView='teacherReaderPage';window.teacherReader.open()")
                    page.once('dialog',lambda d:d.accept())
                    page.locator('#readerLibraryOpen').click()
                    add_toggle.click()
                    page.locator('#readerEntryOpen').click()
                    page.locator('#readerText').fill('Reading line.\n'*150)
                    page.locator('#readerLoadText').click()
                    if width<=760 and document_tools.evaluate('el=>el.open'):
                        document_tools.locator(':scope > summary').click()
                    page.get_by_role('button',name='집중 모드').click()
                    expect(page.locator('#readerPageSidebar')).to_be_hidden()
                    area=page.locator('#readerPaper').bounding_box()
                    self.assertGreater(area['height'],500 if width<=760 else 300)
                    self.assertLessEqual(area['y']+area['height'],821)
                    page.locator('#readerTransport [data-speech-action=play]').click()
                    page.locator('#readerPaper').dispatch_event('wheel',{'deltaY':600})
                    page.evaluate("document.querySelector('#readerPaper').scrollTop=700")
                    expect(page.locator('#readerBackToReading')).to_be_enabled()
                    self.assertGreater(page.locator('#readerPaper').evaluate('el=>el.scrollTop'),100)
                    anchor=page.evaluate('''()=>{const pane=document.querySelector('#readerPaper');const a=captureStudyAnchor(pane,pane.querySelectorAll('[data-offset]'));window.rotationAnchor=a.node;return document.querySelector('#readerProgress').value}''')
                    page.wait_for_timeout(75)
                    page.set_viewport_size({'width':844,'height':360})
                    page.wait_for_function('''()=>{const pane=document.querySelector('#readerPaper'),word=window.rotationAnchor.getBoundingClientRect(),view=pane.getBoundingClientRect();return word.bottom>=view.top-35&&word.top<=view.top+35}''')
                    self.assertEqual(page.locator('#readerProgress').input_value(),anchor)
                    page.set_viewport_size({'width':width,'height':820})

                    page.locator('#readerBackToReading').click()
                    expect(page.locator('#readerBackToReading')).to_be_disabled()
                    page.wait_for_function("studyReadingTargetVisible(document.querySelector('#readerPaper .speech-word-active'),document.querySelector('#readerPaper'))")
                    self.assertLess(page.locator('#readerPaper').evaluate('el=>el.scrollTop'),100)
                    # Manual return to the actual highlighted word resumes follow without a click.
                    paper=page.locator('#readerPaper')
                    # Wait for the toolbar reflow after rotation, then perform one wheel gesture
                    # and its scroll together so the follow timer cannot fire between test calls.
                    page.evaluate("()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))")
                    paper.evaluate("el=>{el.dispatchEvent(new WheelEvent('wheel',{deltaY:700,bubbles:true}));el.scrollTop=700}")
                    expect(page.locator('#readerBackToReading')).to_be_enabled()
                    page.wait_for_function("!studyReadingTargetVisible(document.querySelector('#readerPaper .speech-word-active'),document.querySelector('#readerPaper'))")
                    paper.dispatch_event('wheel',{'deltaY':-700})
                    paper.evaluate('el=>el.scrollTop=0')
                    expect(page.locator('#readerBackToReading')).to_be_disabled()
                    page.evaluate('readerOptions.onWord(1000)')
                    page.wait_for_function("studyReadingTargetVisible(document.querySelector('#readerPaper .speech-word-active'),document.querySelector('#readerPaper'))")
                    def assert_stable_top_line(pane, next_offset, next_word):
                        # Manually leave the highlighted line just below the top of the reading area.
                        active=pane.locator('.speech-word-active,.speech-original-active')
                        top=active.evaluate("""word=>{
                            const pane=studyFollowPane(word);
                            pane.dispatchEvent(new WheelEvent('wheel',{deltaY:100,bubbles:true}));
                            pane.scrollTop+=word.getBoundingClientRect().top-studyReadingBounds(pane).top-5;
                            return pane.scrollTop;
                        }""")
                        expect(page.locator('#readerBackToReading')).to_be_disabled()
                        self.assertTrue(active.evaluate("""word=>{
                            const pane=studyFollowPane(word),gap=word.getBoundingClientRect().top-studyReadingBounds(pane).top;
                            return gap>=0&&gap<12&&studyReadingTargetVisible(word,pane);
                        }"""))
                        page.evaluate('pos=>readerOptions.onWord(pos)',next_offset)
                        expect(active).to_have_text(next_word)
                        self.assertEqual(pane.evaluate('el=>el.scrollTop'),top)
                        return top
                    top=assert_stable_top_line(paper,1002,'line')
                    # A delayed media event after pause must not scroll to an offscreen word.
                    page.evaluate("()=>{readerOptions.onState('paused');readerOptions.onWord(0)}")
                    expect(paper.locator('.speech-word-active')).to_have_attribute('data-offset','0')
                    self.assertEqual(paper.evaluate('el=>el.scrollTop'),top)
                    page.evaluate("readerOptions.onState('playing')")
                    page.get_by_role('button',name='집중 모드 종료').click()
                    if width<=760:
                        expect(page.locator('#readerPageSidebar')).to_be_hidden()
                        page.get_by_role('button',name='페이지 목록 펼치기').click()
                        expect(page.locator('#readerPageSidebar')).to_be_visible()
                        page.get_by_role('button',name='페이지 목록 접기').click()
                        expect(page.locator('#readerPageSidebar')).to_be_hidden()
                    else:
                        expect(page.locator('#readerPageSidebar')).to_be_visible()
                    def set_tools(opened):
                        if document_tools.is_visible() and document_tools.evaluate('el=>el.open')!=opened:
                            document_tools.locator(':scope > summary').click()
                    def stop_reader():
                        control=page.locator('#readerTransport [data-speech-action=stop]')
                        expect(control).to_be_visible()
                        control.click()
                    def pick_page(index):
                        sidebar=page.locator('#readerPageSidebar')
                        opened=not sidebar.is_visible()
                        if opened:
                            page.locator('.reader-page-toggle').click()
                        page.evaluate("window.firstPageButton=document.querySelector('#readerPages button')")
                        page.locator('#readerPages button').nth(index).click()
                        self.assertTrue(page.evaluate("firstPageButton===document.querySelector('#readerPages button')"))
                        if opened:
                            page.locator('.reader-page-toggle').click()
                    # Clicking a word during active playback continues from that offset;
                    # opening a different original document resets playback.
                    page.locator('#readerPaper span[data-offset="8"]').first.click()
                    self.assertTrue(page.evaluate("heard.at(-1).startsWith('line.')"))
                    page.locator('#readerUpload').set_input_files({'name':'Fixture.docx','mimeType':'application/vnd.openxmlformats-officedocument.wordprocessingml.document','buffer':b'synthetic'})
                    original=page.locator('#readerPdfImages .reader-original-word').filter(has_text='Beta')
                    expect(original).to_be_visible()
                    expect(page.locator('#readerHighlightColor button[data-color=green]')).to_be_enabled()
                    expect(page.locator('#readerSelectionHighlight')).to_have_count(0)
                    expect(page.locator('#readerSelectionNote')).to_have_count(0)
                    self.assertEqual(page.locator('#readerPdfToggle').get_attribute('data-study-icon'),'document')
                    self.assertEqual(page.locator('#readerSavedAnnotations').get_attribute('data-study-icon'),'notes-highlights')
                    self.assertEqual(page.locator('#readerShadowToggle').get_attribute('data-study-icon'),'shadowing')
                    count=page.evaluate('heard.length')
                    original.click()
                    self.assertEqual(page.evaluate('heard.length'),count)
                    expect(original).to_have_class(re.compile('speech-original-active'))
                    page.locator('#readerTransport [data-speech-action=play]').click()
                    self.assertEqual(page.evaluate('heard.at(-1)'),'Beta Gamma.')
                    # Paused selection outside a loaded clip stays silent until Play.
                    expect(page.locator('#readerTransport .reader-play')).to_have_attribute('data-playback-state','playing')
                    page.locator('#readerTransport [data-speech-action=pause]').click()
                    expect(page.locator('#readerTransport .reader-play')).to_have_attribute('data-playback-state','paused')
                    page.mouse.move(0,0)
                    expect(page.locator('#readerTransport .reader-play')).to_have_css('background-color','rgb(255, 255, 255)')
                    count=page.evaluate('heard.length')
                    page.locator('#readerPdfImages .reader-original-word').filter(has_text='Alpha').click()
                    self.assertEqual(page.evaluate('heard.length'),count)
                    page.locator('#readerTransport [data-speech-action=play]').click()
                    self.assertEqual(page.evaluate('heard.at(-1)'),'Alpha Beta Gamma.')
                    # A paused seek within the loaded clip must not call resume.
                    page.evaluate('seekableOffset=6')
                    page.locator('#readerTransport [data-speech-action=pause]').click()
                    original.click()
                    self.assertEqual(page.evaluate('readerResumes'),0)
                    self.assertEqual(page.evaluate('heard.length'),count+1)
                    expect(page.locator('#readerTransport [data-speech-action=play]')).to_have_attribute('aria-label','이어서 재생')
                    page.locator('#readerTransport [data-speech-action=play]').click()
                    self.assertEqual(page.evaluate('readerResumes'),1)
                    page.evaluate('seekableOffset=null')
                    set_tools(True)
                    def choose_highlight(color):
                        palette=page.locator('#readerHighlightColor')
                        expect(palette).to_be_hidden()
                        page.locator('#readerHighlightToggle').click()
                        expect(palette).to_be_visible()
                        color.click()
                        expect(palette).to_be_hidden()
                    green=page.locator('#readerHighlightColor button[data-color=green]')
                    # Highlight while already reading: no stop, restart or cursor seek.
                    reading_progress=page.locator('#readerProgress').input_value()
                    choose_highlight(green)
                    expect(green).to_have_attribute('aria-pressed','true')
                    self.assertFalse(document_tools.evaluate('el=>el.open'))
                    expect(page.locator('#readerTransport [data-speech-action=pause]')).to_be_enabled()
                    count=page.evaluate('heard.length')
                    original.click()
                    expect(original).to_have_class(re.compile('reader-original-mark'))
                    expect(original).to_have_attribute('data-color','green')
                    self.assertEqual(page.evaluate('heard.length'),count)
                    self.assertEqual(page.locator('#readerProgress').input_value(),reading_progress)
                    expect(page.locator('#readerTransport [data-speech-action=pause]')).to_be_enabled()
                    # Transport remains available even if the mark mode is still active.
                    page.locator('#readerTransport [data-speech-action=pause]').click()
                    expect(page.locator('#readerTransport [data-speech-action=play]')).to_be_enabled()
                    page.locator('#readerTransport [data-speech-action=play]').click()
                    expect(page.locator('#readerTransport [data-speech-action=pause]')).to_be_enabled()
                    self.assertEqual(page.evaluate('heard.length'),count)
                    set_tools(True)
                    choose_highlight(green)
                    expect(green).to_have_attribute('aria-pressed','false')
                    set_tools(False)
                    self.assertEqual(page.evaluate('annotationFixture.at(-1).start'),6)
                    self.assertEqual(page.evaluate('annotationFixture[0].color'),'green')
                    set_tools(True)
                    page.get_by_role('button',name='실행 취소',exact=True).click()
                    expect(original).to_have_attribute('data-color','yellow')
                    set_tools(True)
                    page.get_by_role('button',name='다시 실행',exact=True).click()
                    expect(original).to_have_attribute('data-color','green')
                    set_tools(False)
                    marker=page.locator('#readerPdfImages .reader-note-marker').first
                    expect(marker).to_be_visible()
                    marker.hover()
                    expect(page.locator('.reader-note-popover')).to_contain_text('Private note')
                    expect(page.locator('.reader-note-popover .reader-note-text')).to_have_attribute('data-note-color','purple')
                    count=page.evaluate('heard.length')
                    marker.click()
                    expect(page.get_by_role('textbox',name='개인 메모')).to_have_value('Private note')
                    self.assertEqual(page.evaluate('heard.length'),count)
                    page.get_by_role('button',name='닫기',exact=True).click()
                    expect(page.locator('#readerAnnotations')).to_be_hidden()
                    set_tools(True)
                    annotation_button=page.locator('#readerSavedAnnotations')
                    self.assertTrue(annotation_button.evaluate("e=>decodeURIComponent(getComputedStyle(e,'::before').backgroundImage).includes('#ffe43b')"))
                    closed_color=annotation_button.evaluate('el=>getComputedStyle(el).backgroundColor')
                    annotation_button.click()
                    expect(page.locator('#readerAnnotations')).to_be_visible()
                    expect(page.locator('#readerPaper')).to_be_hidden()
                    expect(page.locator('#readerPdfPane')).to_be_hidden()
                    self.assertEqual(page.locator('#readerAnnotations').evaluate('e=>getComputedStyle(e).overflowY'),'visible')
                    expect(annotation_button).to_have_attribute('aria-expanded','true')
                    page.wait_for_function("color=>getComputedStyle(document.getElementById('readerSavedAnnotations')).backgroundColor!==color",arg=closed_color,timeout=1000)
                    self.assertNotEqual(annotation_button.evaluate('el=>getComputedStyle(el).backgroundColor'),closed_color)
                    expect(page.locator('#readerAnnotationList')).to_contain_text('Private note')
                    expect(page.locator('#readerSavedAnnotations')).to_have_attribute('aria-expanded','true')
                    expect(page.locator('#readerSavedAnnotations')).to_have_attribute('title','Notes & Highlights')
                    entry=page.locator('.reader-annotation-row').first
                    expect(entry.get_by_role('button',name='삭제',exact=True)).to_be_visible()
                    self.assertTrue(entry.evaluate("e=>{const content=e.querySelector('.reader-annotation-content').getBoundingClientRect(),actions=e.querySelector('.reader-annotation-actions').getBoundingClientRect();return actions.left>=content.right-1&&Math.abs(actions.top-content.top)<=2}"))
                    page.locator('#readerSavedAnnotations').click()
                    expect(page.locator('#readerAnnotations')).to_be_hidden()
                    expect(page.locator('#readerSavedAnnotations')).to_have_attribute('aria-expanded','false')
                    expect(page.locator('#readerPdfPane')).to_be_visible()
                    set_tools(False)
                    # PDF original: real image geometry and a stale selection must
                    # not require an extra click, nor lose the intended offset.
                    page.locator('#readerLibraryOpen').click()
                    add_toggle.click()
                    expect(page.locator('#readerFolderNew')).to_be_hidden()
                    expect(upload_button).to_be_enabled()
                    with page.expect_file_chooser() as chooser:
                        upload_button.click()
                    chooser.value.set_files({'name':'Fixture.pdf','mimeType':'application/pdf','buffer':b'%PDF-synthetic'})
                    beta=page.locator('#readerPdfImages [data-page="1"] .reader-pdf-word').filter(has_text='Beta')
                    expect(beta).to_be_visible()
                    expect(page.locator('#readerOutline')).to_be_hidden()
                    # Shadowing temporarily uses extracted text but must restore the original view.
                    original_pane=page.locator('#readerPdfPane')
                    source_toggle=page.locator('#readerPdfToggle')
                    text_toggle=page.locator('#readerTextView')
                    view_modes=page.locator('#readerViewModes')
                    expect(view_modes.locator('button')).to_have_count(2)
                    expect(text_toggle).to_have_attribute('data-study-icon','text-view')
                    def assert_original_mode(active):
                        self.assertEqual(page.locator('#readerFont').evaluate('e=>e.closest("details").hidden'),active)
                        self.assertEqual(source_toggle.evaluate('e=>e.hidden'),active)
                        self.assertEqual(text_toggle.evaluate('e=>e.hidden'),not active)
                        expect(source_toggle).to_have_attribute('aria-label','원본 보기')
                        expect(source_toggle).to_have_attribute('title','원본 보기')
                        expect(source_toggle).to_have_text('원본 보기')
                        expect(source_toggle).to_have_attribute('aria-pressed',str(active).lower())
                        expect(text_toggle).to_have_attribute('aria-label','텍스트 보기')
                        expect(text_toggle).to_have_attribute('title','텍스트 보기')
                        expect(text_toggle).to_have_text('텍스트 보기')
                        expect(text_toggle).to_have_attribute('aria-pressed',str(not active).lower())
                        expect(view_modes.locator('button[aria-pressed=true]')).to_have_count(1)
                    assert_original_mode(True)
                    def shadow_round_trip(was_original):
                        set_tools(True)
                        toggle.click()
                        expect(panel).to_be_visible()
                        expect(toggle).to_have_attribute('aria-pressed','true')
                        expect(toggle).to_have_attribute('aria-expanded','true')
                        expect(toggle).to_have_accessible_name('쉐도잉 닫기')
                        expect(toggle).to_have_css('box-shadow',re.compile('inset'))
                        expect(toggle).to_have_css('background-color','rgb(238, 232, 245)')
                        expect(toggle).to_have_css('border-top-color','rgb(101, 80, 135)')
                        self.assertEqual(toggle.evaluate("b=>getComputedStyle(b,'::before').backgroundColor"),'rgb(89, 69, 120)')
                        expect(panel.locator('input[type=checkbox]:visible')).to_have_count(0)
                        expect(original_pane).to_be_hidden()
                        assert_original_mode(False)
                        set_tools(True)
                        toggle.click()
                        expect(panel).to_be_hidden()
                        expect(toggle).to_have_attribute('aria-pressed','false')
                        expect(toggle).to_have_attribute('aria-expanded','false')
                        expect(toggle).to_have_accessible_name('쉐도잉')
                        expect(toggle).not_to_have_css('box-shadow',re.compile('inset'))
                        self.assertEqual(toggle.evaluate("b=>getComputedStyle(b,'::before').backgroundColor"),'rgb(64, 64, 64)')
                        assert_original_mode(was_original)
                        if was_original:
                            expect(original_pane).to_be_visible()
                            expect(beta).to_be_visible()
                        else:
                            expect(original_pane).to_be_hidden()
                            expect(page.locator('#readerPaper')).to_be_visible()
                        set_tools(False)
                    shadow_round_trip(True)
                    set_tools(True)
                    expect(source_toggle).to_be_hidden()
                    assert_original_mode(True)
                    expect(text_toggle).to_be_visible()
                    text_toggle.press('Enter')
                    assert_original_mode(False)
                    set_tools(True)
                    expect(text_toggle).to_be_hidden()
                    expect(source_toggle).to_be_visible()
                    settings=document_tools.locator('.reader-reading-settings')
                    more=document_tools.get_by_role('button',name='읽기 설정',exact=True)
                    expect(more).to_have_attribute('aria-expanded','false')
                    expect(settings).to_be_hidden()
                    expect(settings.locator('#readerAuto')).to_be_hidden()
                    more.click()
                    expect(more).to_have_attribute('aria-expanded','true')
                    expect(settings).to_be_visible()
                    search=document_tools.locator('.reader-search-tools')
                    expect(search.get_by_role('searchbox',name='문서 내 검색')).to_be_visible()
                    search_box,settings_box=search.bounding_box(),settings.bounding_box()
                    self.assertAlmostEqual(search_box['x'],settings_box['x'],delta=1)
                    self.assertAlmostEqual(search_box['width'],settings_box['width'],delta=1)
                    self.assertLess(search_box['y'],settings_box['y'])
                    def assert_compact_tools(row_count):
                        tools=document_tools.locator('.reader-view-actions :is(button,summary):visible')
                        boxes=tools.evaluate_all('els=>els.map(el=>{const r=el.getBoundingClientRect();return [r.x,r.y,r.width,r.height].map(Math.round)})')
                        search_box=search.bounding_box()
                        x,y=round(search_box['x']),round(search_box['y']+search_box['height'])+2
                        # Four 44px controls with the same 2px gap on both axes.
                        expected=[[x+46*c,y+46*r,44,44] for r in range(row_count) for c in range(4)][:-1]
                        self.assertCountEqual(boxes,expected)
                        self.assertAlmostEqual(search_box['width'],4*44+3*2,delta=1)
                        expect(document_tools.locator('#readerShadowToggle')).to_have_count(0)
                        expect(page.locator('.reader-file-actions > #readerShadowToggle + #readerBookmark')).to_be_visible()
                        self.assertLess(y+46*(row_count-1),settings.bounding_box()['y'])
                    if width<=760:
                        assert_compact_tools(2)
                        first,second=[settings.locator('.reader-text-layout-fields select').nth(i).bounding_box() for i in (0,1)]
                        self.assertAlmostEqual(second['x']-first['x']-first['width'],2,delta=1)
                        self.assertAlmostEqual(second['x']+second['width'],settings_box['x']+settings_box['width'],delta=1)
                    expect(settings.locator('.reader-text-layout-fields select')).to_have_count(6)
                    expect(settings.locator('.reader-area-tools')).to_be_hidden()
                    layout_size=settings.get_by_label('글자 크기',exact=True)
                    layout_size.select_option('20')
                    expect(page.locator('#readerFont')).to_have_value('20')
                    expect(settings.locator('select').first).to_be_visible()
                    auto_next=settings.locator('#readerAuto')
                    expect(auto_next).to_be_checked()
                    auto_next.uncheck()
                    more.click()
                    expect(auto_next).to_be_hidden()
                    more.click()
                    expect(auto_next).not_to_be_checked()
                    auto_next.check()
                    more.press('Escape')
                    expect(settings).to_be_hidden()
                    expect(more).to_be_focused()
                    size_button=view_modes.locator('summary[data-study-icon="text-size"]')
                    expect(size_button).to_be_visible()
                    left,right=source_toggle.bounding_box(),size_button.bounding_box()
                    self.assertAlmostEqual(left['y']+left['height']/2,right['y']+right['height']/2,delta=2)
                    if width<=760:
                        # The menu button holds the last slot of the first row, so this pair starts one slot later.
                        self.assertAlmostEqual(right['x'],search_box['x']+92,delta=1)
                        self.assertAlmostEqual(right['x']-left['x'],46,delta=1)
                    else:
                        self.assertAlmostEqual(right['x']-left['x']-left['width'],6,delta=1)
                    choices=view_modes.locator('.reader-size-choices')
                    expect(choices).to_be_hidden()
                    size_button.click()
                    expect(choices).to_be_in_viewport(ratio=0.94)
                    self.assertGreaterEqual(choices.bounding_box()['y'],size_button.bounding_box()['y']+right['height']-1)
                    expect(choices.locator('input:checked')).to_have_value('20')
                    choices.get_by_text('24px',exact=True).click()
                    expect(choices).to_be_hidden()
                    expect(page.locator('#readerFont')).to_have_value('24')
                    expect(layout_size).to_have_value('24')
                    size_button.click()
                    choices.get_by_text('22px',exact=True).click()
                    size_button.click()
                    size_button.click()
                    expect(choices).to_be_hidden()
                    shadow_round_trip(False)
                    set_tools(True)
                    source_toggle.click()
                    assert_original_mode(True)
                    set_tools(False)
                    expect(beta).to_be_visible()
                    count=page.evaluate('heard.length')
                    set_tools(True)
                    overlay=page.locator('#readerPdfImages [data-page="1"] .reader-pdf-overlay')
                    expect(overlay.locator('.reader-area-skip')).to_have_count(0)
                    expect(more).to_have_attribute('aria-expanded','false')
                    expect(settings).to_be_hidden()
                    more.click()
                    area_settings=settings.locator('.reader-area-tools')
                    expect(area_settings).to_be_visible()
                    if width<=760:
                        assert_compact_tools(3)
                    expect(area_settings.locator('summary')).to_have_count(0)
                    expect(document_tools.locator('details.study-advanced-tools')).to_have_count(0)
                    expect(document_tools.locator('.reader-text-layout-fields')).to_be_hidden()
                    expect(area_settings.locator('select')).to_be_visible()
                    self.assertTrue(area_settings.evaluate('el=>el.scrollWidth<=el.clientWidth+1'))
                    preview_button=page.get_by_role('button',name='제외 영역 보기',exact=True)
                    preview_button.click()
                    expect(preview_button).to_have_attribute('aria-pressed','true')
                    expect(overlay.locator('.reader-area-skip')).to_have_count(1)
                    preview_button.click()
                    expect(preview_button).to_have_attribute('aria-pressed','false')
                    expect(overlay.locator('.reader-area-skip')).to_have_count(0)
                    # Reading Area remains accessible before, during and after a real drag.
                    bounds_button=area_settings.get_by_role('button',name='읽을 영역 지정',exact=True)
                    bounds_button.click()
                    expect(document_tools).to_have_attribute('open','')
                    expect(bounds_button).to_have_attribute('aria-pressed','true')
                    bounds_button.click()
                    skip_button=area_settings.get_by_role('button',name='제외 영역 추가',exact=True)
                    skip_button.click()
                    expect(document_tools).to_have_attribute('open','')
                    expect(skip_button).to_have_attribute('aria-pressed','true')
                    # Pick an exposed blank margin so the open panel never intercepts the drag.
                    drag=overlay.evaluate("""el=>{
                        const r=el.getBoundingClientRect(),width=r.width*.045,height=r.height*.035;
                        const x=r.left+r.width*.02;
                        for(let fraction=.03;fraction<.92;fraction+=.035){
                            const y=r.top+r.height*fraction;
                            const points=[[x,y],[x+width,y],[x,y+height],[x+width,y+height]];
                            if(points.every(([a,b])=>document.elementFromPoint(a,b)?.closest('.reader-pdf-overlay')===el))return [x,y,x+width,y+height];
                        }
                        return null;
                    }""")
                    self.assertIsNotNone(drag,'Open Reading Area settings must leave a drawable PDF margin')
                    page.mouse.move(drag[0],drag[1])
                    page.mouse.down()
                    page.mouse.move(drag[2],drag[3],steps=4)
                    expect(document_tools).to_have_attribute('open','')
                    page.mouse.up()
                    expect(overlay.locator('.reader-area-skip')).to_have_count(2)
                    expect(skip_button).to_be_enabled()
                    expect(skip_button).to_have_attribute('aria-pressed','false')
                    expect(document_tools).to_have_attribute('open','')
                    preview_button.click()
                    expect(overlay.locator('.reader-area-skip')).to_have_count(0)
                    sticky=page.locator('#teacherReaderPage button[data-study-icon="sticky-note"]')
                    expect(sticky).to_be_visible()
                    expect(sticky).to_have_attribute('data-study-icon','sticky-note')
                    self.assertTrue(sticky.evaluate("""e=>{const css=getComputedStyle(e,'::before');return css.maskImage==='none'&&decodeURIComponent(css.backgroundImage).includes('#ffe43b')&&decodeURIComponent(css.backgroundImage).includes('#6b520b')}"""))
                    sticky.click()
                    expect(sticky).to_have_attribute('aria-pressed','true')
                    expect(page.locator('#readerStatus')).to_have_text('메모를 놓을 위치를 선택하세요.')
                    expect(document_tools).not_to_have_attribute('open','')
                    overlay.click(position={'x':20,'y':20},force=True)
                    note_form=page.locator('.pdf-annotation-editor')
                    note_body=note_form.locator('.pdf-note-body')
                    note_close=note_form.locator('.pdf-note-close')
                    field=note_form.get_by_role('textbox',name='Sticky Note 내용')
                    expect(field).to_be_focused()
                    expect(note_form).to_have_attribute('data-mode','edit')
                    self.assert_sticky_note_layout(note_form)
                    expect(page.locator('dialog:modal')).to_have_count(0)
                    expect(page.locator('.study-mini-dock:visible')).to_have_count(0)
                    expect(page.locator('#readerHighlightToggle')).to_have_js_property('inert',True)
                    # Close with a later change while the first autosave response is
                    # outstanding. It must update that exact note, not append another.
                    field.fill('First draft')
                    page.wait_for_function("!!releaseNoteSave")
                    original_id=page.evaluate('pageNoteFixture[0].id')
                    expect(field).to_be_editable()
                    self.assertTrue(original_pane.evaluate('''el=>{
                        const r=el.getBoundingClientRect();
                        return [.1,.5,.9].some(x=>[.1,.5,.9].some(y=>el.contains(
                            document.elementFromPoint(r.left+r.width*x,r.top+r.height*y))));
                    }'''))
                    top=original_pane.evaluate('el=>el.scrollTop')
                    pane_top=original_pane.bounding_box()['y']
                    original_pane.evaluate('el=>el.scrollTop+=150')
                    page.wait_for_function('top=>document.querySelector("#readerPdfPane").scrollTop>=top+140',arg=top)
                    expect(field).to_have_value('First draft')
                    field.fill('Page memo')
                    note_close.click()
                    expect(note_form).to_be_visible()
                    page.evaluate("releaseNoteSave()")
                    expect(note_form).to_have_count(0)
                    expect(page.locator('#readerHighlightToggle')).to_have_js_property('inert',False)
                    self.assertEqual(page.evaluate('pageNoteFixture.map(n=>[n.id,n.page,n.text,n.created])'),
                                     [[original_id,1,'Page memo',1700000000]])
                    self.assertAlmostEqual(original_pane.evaluate('el=>el.scrollTop'),top+150,delta=3)
                    self.assertAlmostEqual(original_pane.bounding_box()['y'],pane_top,delta=3)
                    original_pane.evaluate('(el,y)=>el.scrollTop=y',top)
                    mark=overlay.locator('.pdf-annotation-sticky')
                    expect(mark).to_be_visible()
                    self.assertFalse(mark.get_attribute('title'))
                    self.assertEqual(page.evaluate('heard.length'),count)
                    mark.scroll_into_view_if_needed()
                    anchor=mark.bounding_box()
                    mark.hover()
                    expect(note_form).to_have_attribute('data-mode','preview')
                    self.assert_sticky_note_layout(note_form)
                    expect(note_body).to_have_text('Page memo')
                    expect(field).to_be_hidden()
                    expect(page.locator('#readerHighlightToggle')).to_have_js_property('inert',False)
                    self.assertTrue(note_body.evaluate("""el=>{
                        const s=getComputedStyle(el),size=parseFloat(s.fontSize);
                        return size>=18 && parseFloat(s.lineHeight)>=size*1.5;
                    }"""))
                    stamp=note_form.locator('time')
                    expect(stamp).to_be_visible()
                    self.assertEqual(stamp.evaluate('el=>Date.parse(el.dateTime)'),1700000000000)
                    expect(stamp).to_contain_text('07:13')
                    note_body.hover()
                    page.wait_for_timeout(450)  # Wait beyond the hover bridge's grace period.
                    expect(note_form).to_have_attribute('data-mode','preview')
                    page.mouse.move(1,1)
                    expect(note_form).to_have_count(0)
                    self.assertEqual(mark.bounding_box(),anchor)
                    self.assert_sticky_marker_move(page,mark,overlay,touch=width<=760)
                    mark.click()
                    expect(note_form).to_have_attribute('data-mode','read')
                    delete=note_form.locator('.pdf-note-footer .pdf-note-delete')
                    expect(delete).to_be_hidden()
                    note_body.click()
                    expect(field).to_be_hidden()
                    note_body.dblclick()
                    expect(delete).to_be_visible()
                    self.assertTrue(note_form.evaluate('''el=>{
                        const handles=[...el.querySelectorAll('.pdf-note-resize')].map(h=>h.getBoundingClientRect());
                        return [...el.querySelectorAll('button,select')].every(control=>{
                            const r=control.getBoundingClientRect();
                            return handles.every(h=>h.right<=r.left||h.left>=r.right||h.bottom<=r.top||h.top>=r.bottom);
                        });
                    }'''))
                    expect(field).to_be_focused()
                    expect(field).to_have_value('Page memo')
                    field.fill('Revised memo')
                    field.press('Escape')
                    expect(note_form).to_have_count(0)
                    set_tools(True)
                    page.locator('#readerSavedAnnotations').click()
                    saved_entry=page.locator('#readerAnnotationList .reader-annotation-entry').filter(has_text='Revised memo')
                    expect(saved_entry.locator('time')).to_contain_text('07:13')
                    self.assertIsNone(saved_entry.get_attribute('title'))
                    saved_entry.click()
                    expect(note_form).to_have_attribute('data-mode','read')
                    expect(note_body).to_have_text('Revised memo')
                    self.assertEqual(stamp.evaluate('el=>Date.parse(el.dateTime)'),1700000000000)
                    note_body.dblclick()
                    expect(field).to_have_value('Revised memo')
                    note_form.get_by_role('button',name='삭제',exact=True).click()
                    expect(mark).to_have_count(0)
                    set_tools(True)
                    page.get_by_role('button',name='Typewriter').click()
                    overlay.click(position={'x':20,'y':20},force=True)
                    editor=page.locator('.pdf-typewriter-editor')
                    expect(editor.locator('textarea')).to_be_visible()
                    self.assertTrue(editor.evaluate("e=>!!e.closest('.reader-pdf-overlay')&&!e.closest('dialog')"))
                    editor.get_by_role('textbox',name='PDF에 직접 글자 입력').fill('My typed text')
                    editor.get_by_role('combobox',name='글꼴').select_option('serif')
                    editor.get_by_role('combobox',name='글자 크기').select_option('18')
                    editor.get_by_role('combobox',name='글자 색상').select_option('red')
                    expect(page.locator('#readerTransport [data-speech-action=play]')).to_be_disabled()
                    page.evaluate('failedEditOnce=true')
                    editor.get_by_role('button',name='저장',exact=True).click()
                    typed_marker=page.get_by_role('button',name='입력한 글자: My typed text')
                    expect(typed_marker).to_be_visible()
                    self.assertEqual(typed_marker.evaluate('e=>getComputedStyle(e).backgroundColor'),'rgba(0, 0, 0, 0)')
                    self.assertEqual(typed_marker.evaluate('e=>getComputedStyle(e).color'),'rgb(146, 47, 57)')
                    self.assertEqual(page.evaluate('pageNoteFixture.length'),1)
                    set_tools(True)
                    page.get_by_role('button',name='실행 취소',exact=True).click()
                    expect(typed_marker).to_have_count(0)
                    set_tools(True)
                    page.get_by_role('button',name='다시 실행',exact=True).click()
                    expect(typed_marker).to_be_visible()
                    if width>760:
                        # Drawing a box with the mouse sets the typewriter width.
                        set_tools(True)
                        page.get_by_role('button',name='Typewriter').click()
                        sheet=overlay.bounding_box();x,y=sheet['x']+sheet['width']*.1,sheet['y']+sheet['height']*.5
                        page.mouse.move(x,y);page.mouse.down();page.mouse.move(x+sheet['width']*.7,y+60,steps=5)
                        expect(page.locator('.reader-type-draft')).to_be_visible()
                        page.mouse.up()
                        expect(page.locator('.reader-type-draft')).to_have_count(0)
                        expect(editor).to_have_count(1)
                        self.assertAlmostEqual(editor.bounding_box()['width']/sheet['width'],.7,delta=.01)
                        self.assertAlmostEqual(editor.bounding_box()['x'],x,delta=3)
                        editor.get_by_role('textbox',name='PDF에 직접 글자 입력').fill('Wide box')
                        editor.get_by_role('button',name='저장',exact=True).click()
                        wide_marker=page.get_by_role('button',name='입력한 글자: Wide box')
                        expect(wide_marker).to_be_visible()
                        self.assertAlmostEqual(wide_marker.bounding_box()['width']/sheet['width'],.7,delta=.01)
                        wide_marker.click()
                        editor.get_by_role('button',name='삭제',exact=True).click()
                        expect(wide_marker).to_have_count(0)
                    set_tools(False)
                    page.evaluate("""()=>{const words=document.querySelectorAll('#readerPdfImages [data-page="1"] .reader-pdf-word'),r=document.createRange();r.setStart(words[0].firstChild,0);r.setEnd(words[2].firstChild,3);getSelection().removeAllRanges();getSelection().addRange(r)}""")
                    before_count=page.evaluate('heard.length')
                    beta.click()
                    self.assertEqual(page.evaluate('heard.length'),before_count)
                    expect(beta).to_have_class(re.compile('speech-original-active'))
                    page.locator('#readerTransport [data-speech-action=play]').click()
                    self.assertEqual(page.evaluate('heard.length'),before_count+1)
                    self.assertEqual(page.evaluate('heard.at(-1)'),'Beta Gamma.')
                    alpha=page.locator('#readerPdfImages [data-page="1"] .reader-pdf-word').filter(has_text='Alpha')
                    alpha.scroll_into_view_if_needed()
                    beta.scroll_into_view_if_needed()
                    a,b=alpha.bounding_box(),beta.bounding_box()
                    self.assertTrue(alpha.evaluate("e=>{const r=e.getBoundingClientRect();return document.elementFromPoint(r.x+2,r.y+r.height/2)===e}"))
                    page.mouse.move(a['x']+2,a['y']+a['height']/2)
                    page.mouse.down()
                    page.mouse.move(b['x']+b['width']-1,b['y']+b['height']/2,steps=8)
                    page.mouse.up()
                    self.assertEqual(page.evaluate('heard.length'),before_count+1)
                    # The live drag uses connected bands as well as saved annotations.
                    preview=page.locator('#readerPdfImages [data-page="1"] .reader-pdf-selection-band')
                    expect(preview).to_have_count(1)
                    expect(preview).to_be_visible()
                    page.wait_for_function("""()=>{const band=document.querySelector('#readerPdfImages [data-page="1"] .reader-pdf-selection-band'),word=[...document.querySelectorAll('#readerPdfImages [data-page="1"] .reader-pdf-word')].find(w=>w.textContent==='Beta');return band&&word&&band.getBoundingClientRect().width>word.getBoundingClientRect().width}""")
                    # Select a whole line and save a single continuous colored PDF band.
                    page.evaluate("""()=>{const words=document.querySelectorAll('#readerPdfImages [data-page="1"] .reader-pdf-word'),r=document.createRange();r.setStart(words[0].firstChild,0);r.setEnd(words[2].firstChild,words[2].textContent.length);getSelection().removeAllRanges();getSelection().addRange(r)}""")
                    page.locator('#readerPdfImages [data-page="1"]').evaluate("el=>{el.dispatchEvent(new PointerEvent('pointerdown',{pointerId:1,isPrimary:true,button:0,bubbles:true,clientX:0,clientY:0}));el.dispatchEvent(new PointerEvent('pointerup',{pointerId:1,isPrimary:true,button:0,bubbles:true,clientX:20,clientY:20}))}")
                    set_tools(True)
                    color_button=page.locator('#readerHighlightColor button[data-color="pink"]')
                    choose_highlight(color_button)
                    expect(color_button).to_have_attribute('aria-pressed','true')
                    band=page.locator('#readerPdfImages [data-page="1"] .reader-pdf-mark-band')
                    expect(band).to_have_count(1)
                    expect(band).to_have_attribute('data-color','pink')
                    self.assertGreater(band.bounding_box()['width'],beta.bounding_box()['width']*2)
                    # A normal selection and saving it must preserve the active playback;
                    # reaching the end while Highlight is on still advances to the next page.
                    expect(page.locator('#readerTransport [data-speech-action=pause]')).to_be_enabled()
                    self.assertEqual(page.evaluate('heard.length'),before_count+1)
                    page.evaluate("readerOptions.onState('idle');readerOptions.onComplete()")
                    expect(page.locator('#readerPageText')).to_have_text('2 / 3')
                    expect(page.locator('#readerProgressText')).to_have_text('33%')
                    self.assertEqual(page.evaluate('heard.at(-1)'),'First sentence.\n1. Second item.')
                    expect(page.locator('#readerTransport [data-speech-action=pause]')).to_be_enabled()
                    set_tools(True)
                    choose_highlight(color_button)
                    expect(color_button).to_have_attribute('aria-pressed','false')
                    set_tools(False)
                    # The middle page leaves enough document below the word even on a tall phone.
                    assert_stable_top_line(page.locator('#readerPdfPane'),6,'sentence.')
                    stop_reader()
                    second=page.locator('#readerPdfImages [data-page="2"]')
                    expect(second.locator('.reader-pdf-word').first).to_be_visible()
                    second.evaluate("""el=>{const words=el.querySelectorAll('.reader-pdf-word'),r=document.createRange();r.setStart(words[0].firstChild,0);r.setEnd(words[words.length-1].firstChild,words[words.length-1].textContent.length);getSelection().removeAllRanges();getSelection().addRange(r);el.dispatchEvent(new PointerEvent('pointerdown',{pointerId:1,isPrimary:true,button:0,bubbles:true}));el.dispatchEvent(new PointerEvent('pointerup',{pointerId:1,isPrimary:true,button:0,bubbles:true,clientX:20}))}""")
                    set_tools(True)
                    color_button=page.locator('#readerHighlightColor button[data-color="blue"]')
                    choose_highlight(color_button)
                    expect(color_button).to_have_attribute('aria-pressed','true')
                    set_tools(True)
                    choose_highlight(color_button)
                    expect(color_button).to_have_attribute('aria-pressed','false')
                    set_tools(False)
                    expect(second.locator('.reader-pdf-mark-band[data-color="blue"]')).to_have_count(2)
                    page.locator('#readerPdfImages').evaluate("""el=>{const a=el.querySelectorAll('[data-page="1"] .reader-pdf-word'),b=el.querySelectorAll('[data-page="2"] .reader-pdf-word'),r=document.createRange();r.setStart(a[a.length-1].firstChild,0);r.setEnd(b[0].firstChild,b[0].textContent.length);getSelection().removeAllRanges();getSelection().addRange(r);el.dispatchEvent(new PointerEvent('pointerdown',{pointerId:1,isPrimary:true,button:0,bubbles:true}));el.dispatchEvent(new PointerEvent('pointerup',{pointerId:1,isPrimary:true,button:0,bubbles:true,clientX:20}))}""")
                    set_tools(True)
                    color_button=page.locator('#readerHighlightColor button[data-color="green"]')
                    choose_highlight(color_button)
                    expect(color_button).to_have_attribute('aria-pressed','true')
                    set_tools(True)
                    choose_highlight(color_button)
                    expect(color_button).to_have_attribute('aria-pressed','false')
                    set_tools(False)
                    page.wait_for_function("annotationFixture.some(a=>a.page===1&&a.color==='green')&&annotationFixture.some(a=>a.page===2&&a.color==='green')")
                    # Whole-document seeking should change physical page, not
                    # the position in page two alone.
                    page.locator('#readerProgress').evaluate("el=>{el.value=667;el.dispatchEvent(new Event('input'));el.dispatchEvent(new Event('change'))}")
                    expect(page.locator('#readerPageText')).to_have_text('3 / 3')
                    expect(page.locator('#readerProgressText')).to_have_text('67%')
                    # The top visual paragraph plays first even when the text stream
                    # starts with a later heading and all list labels.
                    third=page.locator('#readerPdfImages [data-page="3"]')
                    expect(third.locator('.reader-pdf-word').first).to_have_text('Top')
                    pick_page(2)
                    page.locator('#readerTransport [data-speech-action=play]').click()
                    page.wait_for_function("heard.at(-1)==='Top paragraph.\\n(a) First body.\\n(b) Second body.\\n(5) Closing section.'")
                    expect(third.locator('.speech-original-active')).to_have_text('Top')
                    page.evaluate("readerOptions.onWord(heard.at(-1).indexOf('First'))")
                    expect(third.locator('.speech-original-active')).to_have_text('First')
                    # PDF words/overlays are overflow:hidden; they must not clip
                    # the destination viewport or stop a return from another page.
                    pdf=page.locator('#readerPdfPane')
                    current_word="document.querySelector('#readerPdfImages .speech-original-active')"
                    page.wait_for_function(f"studyReadingTargetVisible({current_word},document.querySelector('#readerPdfPane'))")
                    offset=page.locator('#readerProgress').input_value()
                    spoken_count=page.evaluate('heard.length')
                    pdf.evaluate("el=>{el.dispatchEvent(new WheelEvent('wheel',{deltaY:-1800,bubbles:true}));el.scrollTop=0}")
                    expect(page.locator('#readerBackToReading')).to_be_enabled()
                    self.assertFalse(page.evaluate(f"studyReadingTargetVisible({current_word},document.querySelector('#readerPdfPane'))"))
                    page.locator('#readerBackToReading').click()
                    expect(page.locator('#readerBackToReading')).to_be_disabled()
                    page.wait_for_function(f"studyReadingTargetVisible({current_word},document.querySelector('#readerPdfPane'))")
                    self.assertEqual(page.locator('#readerProgress').input_value(),offset)
                    self.assertEqual(page.evaluate('heard.length'),spoken_count)
                    # Let the toolbar's post-restore resize observer settle before another gesture.
                    page.evaluate('()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))')
                    return_scroll=pdf.evaluate('el=>el.scrollTop')
                    pdf.evaluate("el=>{el.dispatchEvent(new WheelEvent('wheel',{deltaY:-1800,bubbles:true}));el.scrollTop=0}")
                    expect(page.locator('#readerBackToReading')).to_be_enabled()
                    pdf.dispatch_event('wheel',{'deltaY':1800})
                    pdf.evaluate('(el,pos)=>el.scrollTop=pos',return_scroll)
                    expect(page.locator('#readerBackToReading')).to_be_disabled()
                    self.assertTrue(page.evaluate(f"studyReadingTargetVisible({current_word},document.querySelector('#readerPdfPane'))"))
                    # Playback is still on the same offset and automatic word follow resumes.
                    self.assertEqual(page.locator('#readerProgress').input_value(),offset)
                    page.evaluate("readerOptions.onWord(heard.at(-1).indexOf('Second'))")
                    expect(third.locator('.speech-original-active')).to_have_text('Second')
                    page.wait_for_function(f"studyReadingTargetVisible({current_word},document.querySelector('#readerPdfPane'))")
                    stop_reader()
                    # Drag across relocated original elements. The saved highlight
                    # must not cover the other unselected labels in extraction order.
                    third.evaluate("""el=>{const words=el.querySelectorAll('.reader-pdf-word'),r=document.createRange();r.setStart(words[0].firstChild,0);r.setEnd(words[4].firstChild,words[4].textContent.length);getSelection().removeAllRanges();getSelection().addRange(r);el.dispatchEvent(new PointerEvent('pointerdown',{pointerId:1,isPrimary:true,button:0,bubbles:true}));el.dispatchEvent(new PointerEvent('pointerup',{pointerId:1,isPrimary:true,button:0,bubbles:true,clientX:20}))}""")
                    expect(third.locator('.reader-pdf-selection-band')).to_have_count(2)
                    set_tools(True)
                    color_button=page.locator('#readerHighlightColor button[data-color="yellow"]')
                    choose_highlight(color_button)
                    expect(color_button).to_have_attribute('aria-pressed','true')
                    set_tools(True)
                    choose_highlight(color_button)
                    expect(color_button).to_have_attribute('aria-pressed','false')
                    set_tools(False)
                    expect(third.locator('.reader-pdf-mark-band[data-color="yellow"]')).to_have_count(2)
                    self.assertFalse(page.evaluate("annotationFixture.some(a=>a.page===3&&a.quote.includes('(5)'))"))
                    pick_page(0)
                    expect(beta).to_be_visible()
                    page.get_by_role('button',name='집중 모드').click()
                    document_tools.locator(':scope > summary').click()
                    sheet=page.locator('#readerPdfImages [data-page="1"]')
                    fit_width=sheet.bounding_box()['width']
                    page.locator('#readerZoomIn').click()
                    expect(page.locator('#readerZoomFit')).to_have_text('125%')
                    self.assertGreater(sheet.bounding_box()['width'],fit_width*1.2)
                    self.assertTrue(page.locator('#readerPdfPane').evaluate('el=>el.scrollWidth>el.clientWidth'))
                    page.locator('#readerZoomFit').click()
                    page.locator('#readerZoomOut').click()
                    self.assertLess(sheet.bounding_box()['width'],fit_width*.8)
                    page.locator('#readerZoomFit').click()
                    set_tools(False)
                    expect(beta).to_be_visible()
                    count=page.evaluate('heard.length')
                    beta.click()
                    self.assertEqual(page.evaluate('heard.length'),count)
                    page.locator('#readerTransport [data-speech-action=play]').click()
                    self.assertEqual(page.evaluate('heard.at(-1)'),'Beta Gamma.')
                    for test_width in [320,390,768,1024,1440]:
                        page.set_viewport_size({'width':test_width,'height':820})
                        self.assertTrue(page.locator('.reader-paper-tools').evaluate('el=>el.scrollWidth<=el.clientWidth+1'),test_width)
                        self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),test_width)
                    # Server-backed document library: newest, search, favorites, and
                    # restore the selected original word without auto-playing.
                    page.set_viewport_size({'width':width,'height':820})
                    page.get_by_role('button',name='집중 모드 종료').click()
                    # Inline player remains in the viewport on outer-page scroll;
                    # floating player suppression does not affect it.
                    page.evaluate("""()=>{const extra=document.createElement('div');extra.style.height='700px';document.body.append(extra);const el=document.querySelector('.reader-inline-controls');window.scrollTo(0,el.getBoundingClientRect().top+scrollY+90)}""")
                    page.wait_for_function("document.querySelector('#readerTransport').getBoundingClientRect().top>=-1&&document.querySelector('#readerTransport').getBoundingClientRect().bottom<=innerHeight")
                    self.assertEqual(page.locator('.reader-hero').evaluate('el=>getComputedStyle(el).position'),'sticky')
                    page.evaluate("window.scrollTo(0,0);window.teacherReader.stop();window.teacherReader.clear();local=false;positionCalls.length=0")
                    page.locator('#readerLibraryOpen').click()
                    expect(page.locator('.reader-library-row')).to_have_count(2)
                    page.locator('#readerInfoToggle').click()
                    expect(page.locator('#readerLibraryPolicy')).to_be_visible()
                    expect(page.locator('#readerLibraryPolicy')).to_contain_text('비공개')
                    expect(page.locator('#readerLibraryPolicy')).to_contain_text('마지막으로 연 날부터 90일간' if role.startswith('student:') else '기간 제한 없이')
                    expect(page.locator('#readerLibraryPolicy')).not_to_contain_text('닫아도')
                    expect(page.locator('#readerLibraryUsage')).to_be_visible()
                    page.keyboard.press('Escape')
                    expect(page.locator('#readerInfoToggle')).to_be_focused()
                    expect(page.locator('.reader-library-name').first).to_contain_text('Reading.pdf')
                    expect(page.locator('.reader-library-open-label')).to_have_count(0)
                    self.assertIn('마지막 위치에서 열기', page.locator('.reader-library-document').first.get_attribute('aria-label'))
                    self.assertIn('문서 열기', page.locator('.reader-library-document').last.get_attribute('aria-label'))
                    self.assertGreaterEqual(page.locator('.reader-library-name').first.evaluate('e=>parseFloat(getComputedStyle(e).fontSize)'),18)
                    self.assertGreaterEqual(page.locator('.reader-library-meta').first.evaluate('e=>parseFloat(getComputedStyle(e).fontSize)'),16)
                    self.assertEqual(page.locator('#readerLibraryList').evaluate('e=>getComputedStyle(e).overflowY'),'visible')
                    self.assertEqual(page.locator('#readerLibraryList').evaluate('e=>getComputedStyle(e).maxHeight'),'none')
                    self.assertTrue(page.locator('#readerLibraryList').evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                    self.assertGreaterEqual(page.locator('.reader-library-star').first.bounding_box()['height'],44)

                    pdf_badge=page.locator('.reader-library-type[data-file-type="pdf"]')
                    doc_badge=page.locator('.reader-library-type[data-file-type="docx"]')
                    expect(pdf_badge).to_have_text('PDF')
                    expect(doc_badge).to_have_text('DOCX')
                    self.assertNotEqual(pdf_badge.evaluate('el=>getComputedStyle(el).backgroundColor'),doc_badge.evaluate('el=>getComputedStyle(el).backgroundColor'))
                    page.locator('#readerFilterToggle').click()
                    page.locator('#readerLibraryFavorites').check()
                    expect(page.locator('.reader-library-row')).to_have_count(1)
                    expect(page.locator('.reader-library-name')).to_contain_text('Favorite.docx')
                    page.locator('#readerLibraryFavorites').uncheck()
                    page.keyboard.press('Escape')
                    page.locator('#readerLibrarySearch').fill('reading')
                    expect(page.locator('.reader-library-row')).to_have_count(1)
                    self.assertTrue(page.locator('#readerLibrary').evaluate('el=>el.scrollWidth<=el.clientWidth+1'))
                    before_count=page.evaluate('heard.length')
                    page.locator('.reader-library-document').click()
                    expect(page.locator('#readerLibrary')).to_be_hidden()
                    expect(page.locator('#readerPageText')).to_have_text('2 / 3')
                    expect(page.locator('#readerPdfImages .speech-original-active')).to_have_text('Second')
                    expect(page.locator('#readerStatus')).to_have_text('')
                    self.assertEqual(page.evaluate('heard.length'),before_count)
                    # Save keeps the existing private Library item; only Download exports a file.
                    save=page.locator('#teacherReaderPage button[data-study-icon="save"]')
                    download=page.locator('#teacherReaderPage button[data-study-icon="download"]')
                    expect(save).to_have_count(1)
                    expect(download).to_have_count(1)
                    expect(save).to_be_enabled()
                    expect(save).to_have_css('color','rgb(8, 120, 110)')
                    save.evaluate('el=>el.click()')
                    expect(page.locator('#readerStatus')).to_have_text('Library에 저장되었습니다.')
                    self.assertEqual(page.evaluate('exportCalls.length'),0)
                    page.evaluate("()=>{window.downloads=[];window.originalLinkClick=HTMLAnchorElement.prototype.click;HTMLAnchorElement.prototype.click=function(){downloads.push(this.download)}}")
                    download.evaluate('el=>el.click()')
                    page.wait_for_function("downloads.includes('Reading-annotated.pdf')")
                    self.assertEqual(page.evaluate('exportCalls.length'),1)
                    page.evaluate('()=>{HTMLAnchorElement.prototype.click=window.originalLinkClick}')
                    page.locator('#readerTransport [data-speech-action=play]').click()
                    self.assertEqual(page.evaluate('heard.at(-1)'),'Second item.')
                    # Time advances without stopping; periodic checkpoints save
                    # the last word so another session can restore it.
                    page.evaluate("window.realNow=Date.now;Date.now=()=>realNow()+6000;readerOptions.onWord(7)")
                    page.wait_for_function("positionCalls.some(p=>p.page===1&&p.offset===pdfPages[1].text.indexOf('item.'))")
                    page.evaluate("Date.now=realNow;window.teacherReader.stop();window.teacherReader.clear()")
                    page.locator('#readerLibraryOpen').click()
                    expect(page.locator('.reader-library-document')).to_have_count(1)
                    page.locator('.reader-library-document').click()
                    expect(page.locator('#readerPdfImages .speech-original-active')).to_have_text('item.')
                    page.locator('#readerTransport [data-speech-action=play]').click()
                    self.assertEqual(page.evaluate('heard.at(-1)'),'item.')
                    # The stored position is not the backward limit of playback.
                    page.locator('#readerTransport').get_by_role('button',name='10초 뒤로',exact=True).click()
                    expect(page.locator('#readerPageText')).to_have_text('1 / 3')
                    page.wait_for_function("heard.at(-1)==='Alpha Beta Gamma.'")
                    expect(page.locator('#readerPdfImages .speech-original-active')).to_have_text('Alpha')
                    before_count=page.evaluate('heard.length')
                    page.locator('#readerTransport').get_by_role('button',name='10초 뒤로',exact=True).click()
                    self.assertEqual(page.evaluate('heard.length'),before_count)
                    # A paused boundary seek also moves earlier, but never starts audio.
                    pick_page(1)
                    page.locator('#readerTransport [data-speech-action=play]').click()
                    page.wait_for_function("heard.at(-1).startsWith('First sentence.')")
                    page.locator('#readerTransport [data-speech-action=pause]').click()
                    expect(page.locator('#readerTransport .reader-play')).to_have_attribute('data-playback-state','paused')
                    before_count=page.evaluate('heard.length')
                    page.locator('#readerTransport').get_by_role('button',name='10초 뒤로',exact=True).click()
                    expect(page.locator('#readerPageText')).to_have_text('1 / 3')
                    self.assertEqual(page.evaluate('heard.length'),before_count)
                    # A delayed layout request must not block a new document or paint stale PDF words.
                    page.evaluate("window.teacherReader.clear();delayPdfLayout=true")
                    page.evaluate("window.teacherReader.importFile(new File(['fixture'],'Slow.pdf',{type:'application/pdf'}))")
                    page.wait_for_function('heldLayout!==null')
                    page.evaluate("window.teacherReader.importFile(new File(['fixture'],'Fresh.docx',{type:'application/vnd.openxmlformats-officedocument.wordprocessingml.document'}))")
                    expect(page.locator('#readerPdfImages .reader-original-word').filter(has_text='Beta')).to_be_visible()
                    self.assertTrue(page.evaluate('heldLayout.signal.aborted'))
                    page.evaluate('heldLayout.resolve()')
                    page.wait_for_function("document.querySelector('#readerPdfImages .reader-original-word')!==null")
                    expect(page.locator('#readerPdfImages .reader-pdf-word')).to_have_count(0)
                    # One utterance can cross an original PDF page without
                    # losing source offsets, or repeating the consumed prefix.
                    page.evaluate("""() => {
                      window.teacherReader.clear();
                      pdfPages.splice(0,pdfPages.length,
                        {page:1,source:'embedded',text:'The different kinds of\\nshares are shown'},
                        {page:2,source:'embedded',text:'separately on the page. Another sentence.'});
                      document.querySelector('#readerAuto').checked=true;
                    }""")
                    page.evaluate("window.teacherReader.importFile(new File(['fixture'],'Bridge.pdf',{type:'application/pdf'}))")
                    page_one=page.locator('#readerPdfImages [data-page="1"]')
                    page_two=page.locator('#readerPdfImages [data-page="2"]')
                    expect(page_one.locator('.reader-pdf-word').first).to_be_visible()
                    page_two.scroll_into_view_if_needed()
                    expect(page_two.locator('.reader-pdf-word').first).to_be_visible()
                    page_one.scroll_into_view_if_needed()
                    page.locator('#readerTransport [data-speech-action=play]').click()
                    page.wait_for_function("heard.at(-1)==='The different kinds of shares are shown separately on the page.'")
                    page.evaluate("readerOptions.onWord(heard.at(-1).indexOf('separately'))")
                    expect(page.locator('#readerPageText')).to_have_text('2 / 2')
                    expect(page_two.locator('.speech-original-active')).to_have_text('separately')
                    page.evaluate("readerOptions.onState('idle');readerOptions.onComplete()")
                    page.wait_for_function("heard.at(-1)==='Another sentence.'")
                    stop_reader()
                    page.close()
            finally:
                browser.close()

    def test_shadowing_navigation_preserves_original_text(self):
        learning=learning_tools_source()
        helper=study_source_from('function shadowSegmentNavigation(')
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<div id="original" contenteditable="true">First <b>sentence.</b> Second sentence.</div><div id="controls"></div>')
                page.add_script_tag(content="""const make=(tag,cls='',txt='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=txt;return e};
                const button=(t,c,fn)=>{const e=make('button',c,t);e.onclick=fn;return e};
                """+helper+"""
                const original=document.querySelector('#original'),before=original.innerHTML;
                const parts=['First sentence.','Second sentence.'];
                window.nav=shadowSegmentNavigation('연습 구간',parts.length);
                nav.onchange=()=>markShadowSource([original],parts[Number(nav.value)]);
                document.querySelector('#controls').append(nav);
                """)
                expect(page.locator('#controls select')).to_have_count(0)
                expect(page.get_by_role('button',name='‹ 이전')).to_be_disabled()
                page.get_by_role('button',name='다음 ›').click()
                self.assertEqual(page.evaluate('nav.value'),'1')
                self.assertEqual(page.evaluate("Array.from(CSS.highlights.get('studio-reading-active'))[0].toString()"),'Second sentence.')
                self.assertTrue(page.evaluate('original.innerHTML===before'))
                expect(page.get_by_role('button',name='다음 ›')).to_be_disabled()
                page.evaluate('nav.disabled=true')
                expect(page.get_by_role('button',name='‹ 이전')).to_be_disabled()
                page.evaluate('nav.disabled=false')
                page.get_by_role('button',name='‹ 이전').click()
                self.assertEqual(page.evaluate("Array.from(CSS.highlights.get('studio-reading-active'))[0].toString()"),'First sentence.')
                self.assertTrue(page.evaluate('original.innerHTML===before'))
                page.evaluate('nav.setCount(1)')
                expect(page.locator('#controls .shadow-segment-navigation')).to_be_hidden()
            finally:
                browser.close()

    def test_floating_study_docks_switch_and_unpin(self):
        import re
        source=(ROOT/'static/index.html').read_text(encoding='utf-8')
        styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source))
        learning=learning_tools_source()
        helpers='let floatingReader=null;'+(ROOT/'frontend/js/study-runtime.js').read_text(encoding='utf-8').split('let floatingReader=null;',1)[1]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':390,'height':800})
                page.set_content(styles+'<main class="wrap"><section id="study"></section></main>')
                page.add_script_tag(content="""const qaIdentity=()=> 'student:a';
                const inlineStudyPanels=new Map();let activeInlineStudy=null,activePractice={suspend(){window.stopCount=(window.stopCount||0)+1}};
                const make=(tag,cls='',txt='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=txt;return e};
                const button=(t,c,fn)=>{const e=make('button',c,t);e.onclick=fn;return e};
                """+helpers+"""
                for(const title of ['Reader','Shadowing']){
                    const actions=make('div','learning-actions');actions.append(button('Play','secondary',()=>{window.playCount=(window.playCount||0)+1}));
                    const speedLabel=make('label','','속도'),speed=make('select');speed.setAttribute('aria-label','재생 속도');speed.append(new Option('1×','1'),new Option('1.25×','1.25'));speedLabel.append(speed);
                    const voiceLabel=make('label','','음성'),voice=make('select');voice.setAttribute('aria-label','영어 음성');voice.append(new Option('Google US English','google'),new Option('Ava · Female · US · Multilingual','ava'));voiceLabel.append(voice);
                    const volumeLabel=make('label','','음량'),volume=make('input');volume.type='range';volume.setAttribute('aria-label','음량');volumeLabel.append(volume);
                    const dock=buildStudyDock(title,actions,speedLabel,[volumeLabel]);dock.querySelector('.reader-dock-settings').before(voiceLabel);
                    document.querySelector('#study').append(dock);offerStudyDock(dock);
                }
                """)
                active=page.locator('.reader-dock-active')
                expect(active).to_have_count(0)
                original=page.locator('#study .reader-control-dock').first
                reader_toggle=original.locator('.study-dock-toggle')
                shadow_toggle=page.locator('#study .reader-control-dock').last.locator('.study-dock-toggle')
                expect(reader_toggle).to_have_count(1)
                reader_toggle.evaluate('el=>window.firstFloatButton=el')
                original.get_by_role('button',name='Play').click()
                expect(active).to_have_count(0)
                expect(original.get_by_label('영어 음성')).to_be_hidden()
                expect(original.get_by_label('재생 속도')).to_be_hidden()
                original.locator('.reader-dock-settings summary').click()
                voice=original.get_by_label('영어 음성')
                expect(voice).to_be_visible()
                expect(original.get_by_label('재생 속도')).to_be_visible()
                voice.select_option('ava')
                page.evaluate("window.originalVoiceNode=document.querySelector('#study select[aria-label=\"영어 음성\"]')")
                original.locator('.reader-dock-settings summary').click()
                page.set_viewport_size({'width':1024,'height':800})
                expect(voice).to_be_hidden()
                original.locator('.reader-dock-settings summary').click()
                expect(voice).to_be_visible()
                self.assertTrue(voice.evaluate('el=>el===window.originalVoiceNode'))
                self.assertEqual(voice.input_value(),'ava')
                original.locator('.reader-dock-settings summary').click()
                page.set_viewport_size({'width':320,'height':800})
                expect(voice).to_be_hidden()
                self.assertTrue(original.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                if not original.get_by_role('button',name='플로팅 플레이어 켜기').is_visible():
                    original.locator('.reader-dock-settings summary').click()
                original.get_by_role('button',name='플로팅 플레이어 켜기').click()
                expect(active).to_have_count(1)
                expect(active.locator('.reader-dock-title')).to_have_text('Reader')
                expect(reader_toggle).to_have_attribute('aria-pressed','true')
                expect(reader_toggle).to_have_attribute('title','플로팅 플레이어 끄기')
                expect(shadow_toggle).to_have_attribute('aria-pressed','false')
                for scheme in ('light','dark'):
                    page.emulate_media(forced_colors='active',color_scheme=scheme)
                    expect(reader_toggle).to_have_css('outline-style','solid')
                    self.assertTrue(reader_toggle.evaluate("""button =>
                        getComputedStyle(button,'::before').backgroundColor !== getComputedStyle(button).backgroundColor
                    """),scheme)
                page.emulate_media(forced_colors='none',color_scheme='light')
                self.assertLessEqual(active.bounding_box()['width'],286)
                expect(active.get_by_label('영어 음성')).to_be_hidden()
                active.get_by_label('플로팅 플레이어 설정').click()
                expect(active.get_by_label('영어 음성')).to_be_visible()
                self.assertEqual(active.get_by_label('영어 음성').input_value(),'ava')
                active.get_by_label('영어 음성').select_option('google')
                self.assertEqual(voice.input_value(),'google')
                active.get_by_label('플로팅 플레이어 설정').click()
                expect(original.get_by_role('button',name='Play')).to_be_visible()
                self.assertNotEqual(original.evaluate('e=>getComputedStyle(e).position'),'fixed')
                active.get_by_role('button',name='Play').click()
                self.assertEqual(page.evaluate('window.playCount'),2)
                active.get_by_label('Choose Reader or Shadowing controls').select_option('1')
                expect(active).to_have_count(1)
                expect(active.locator('.reader-dock-title')).to_have_text('Shadowing')
                expect(reader_toggle).to_have_attribute('aria-pressed','false')
                expect(shadow_toggle).to_have_attribute('aria-pressed','true')
                expect(shadow_toggle).to_have_attribute('aria-label','플로팅 플레이어 끄기')
                active.get_by_label('재생 컨트롤 이동').press('ArrowUp')
                expect(active).to_have_attribute('data-moved','1')
                active.get_by_label('재생 컨트롤 고정 해제').click()
                page.evaluate("document.querySelector('#study').append(document.createElement('span'))")
                page.evaluate("new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))")
                expect(active).to_have_count(0)
                self.assertEqual(page.evaluate('window.stopCount'),1)
                original.get_by_role('button',name='Play').click()
                page.evaluate("new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))")
                expect(active).to_have_count(0)
                if not original.get_by_role('button',name='플로팅 플레이어 켜기').is_visible():
                    original.locator('.reader-dock-settings summary').click()
                original.get_by_role('button',name='플로팅 플레이어 켜기').click()
                expect(active).to_have_count(1)
                expect(reader_toggle).to_have_attribute('aria-pressed','true')
                # Suspending playback can remove just the mini. No other layout mutation is guaranteed.
                self.assertEqual(reader_toggle.evaluate("""el=>{
                    undockReader();
                    return [el===window.firstFloatButton,el.getAttribute('aria-pressed'),
                            el.getAttribute('aria-label'),el.title,el.textContent];
                }"""),[True,'false','플로팅 플레이어 켜기','플로팅 플레이어 켜기','플로팅 켜기'])
                expect(active).to_have_count(0)
            finally:
                browser.close()

    def test_live_journal_highlight_preserves_rich_text_and_ignores_hidden_tail(self):
        learning=learning_tools_source()
        helper=study_source_from('function visibleSpeechHighlighter(')
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<div id="front" contenteditable="true">Hello <b>world</b>.</div><div id="tail" hidden>Next line.</div>')
                page.add_script_tag(content=helper)
                result=page.evaluate("""() => {
                    const front=document.querySelector('#front'),tail=document.querySelector('#tail');
                    const before=front.innerHTML;
                    const first=visibleSpeechHighlighter([front,tail],'Hello world.');
                    first.show(6);
                    const word=[...CSS.highlights.get('studio-reading-active')][0].toString();
                    const intact=before===front.innerHTML;
                    first.clear();
                    const cleared=!CSS.highlights.has('studio-reading-active');
                    tail.hidden=false;
                    const second=visibleSpeechHighlighter([front,tail],'Hello world.\\nNext line.');
                    second.show(0,'Next line.');
                    const tailWord=[...CSS.highlights.get('studio-reading-active')][0].toString();
                    second.clear();
                    return {word,intact,cleared,tailWord};
                }""")
                self.assertEqual(result,{'word':'world.','intact':True,'cleared':True,'tailWord':'Next'})
            finally:
                browser.close()

    def test_live_highlight_reuses_index_and_invalidates_on_edits(self):
        helper=study_source_from('function visibleSpeechHighlighter(')
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<div id="front">😀 Hello <b>world</b>. Hello world.</div><div id="tail" hidden>Tail.</div>')
                page.add_script_tag(content=helper)
                result=page.evaluate('''() => {
                    const front=document.querySelector('#front'),tail=document.querySelector('#tail'),text=front.textContent;
                    let scans=0,scrolls=0;
                    const walker=document.createTreeWalker.bind(document);
                    document.createTreeWalker=(...args)=>{scans++;return walker(...args)};
                    const reader=visibleSpeechHighlighter([front,tail],text,()=>scrolls++);
                    const first=reader.show(0).toString();
                    const secondOffset=text.lastIndexOf('Hello');
                    const repeated=reader.show(0,'Hello world.',secondOffset);
                    const correctOccurrence=repeated.startContainer===front.lastChild;
                    const oldScrolls=scrolls;
                    for(let i=0;i<1000;i++)reader.show(0,'Hello world.',secondOffset);
                    const stable={scans,duplicateScrolls:scrolls-oldScrolls};
                    front.querySelector('b').textContent='changed';
                    const editRejected=reader.show(0)===null;
                    front.querySelector('b').textContent='world';
                    const restored=reader.show(9)?.toString();
                    tail.hidden=false;
                    const hiddenChanged=reader.show(0)===null;
                    tail.hidden=true;
                    const visibleAgain=reader.show(0)?.toString();
                    const other=visibleSpeechHighlighter([front],text,()=>{});
                    other.show(3);reader.clear();
                    const otherPreserved=CSS.highlights.has('studio-reading-active');
                    other.clear();
                    return {first,correctOccurrence,stable,editRejected,restored,hiddenChanged,visibleAgain,otherPreserved,cleared:!CSS.highlights.has('studio-reading-active')};
                }''')
                self.assertEqual(result,{'first':'😀','correctOccurrence':True,'stable':{'scans':1,'duplicateScrolls':0},
                    'editRejected':True,'restored':'world.','hiddenChanged':True,'visibleAgain':'😀','otherPreserved':True,'cleared':True})
            finally:
                browser.close()

    def test_manual_reading_position_tracks_gesture_and_restores_without_playback(self):
        # Real wheel events, both a nested scroll surface and the outer document.
        script=(ROOT/'frontend/js/study-source.js').read_text()+'\n'+(ROOT/'frontend/js/studio-reading-position.js').read_text()
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for nested in (True,False):
                    page=browser.new_page(viewport={'width':390,'height':620})
                    style='height:250px;overflow:auto' if nested else ''
                    page.set_content('<!doctype html><style>body{margin:0}p{margin:0;padding:8px;line-height:30px}</style><div id="pane" style="'+style+'"><article></article></div>')
                    page.add_script_tag(content=script)
                    page.evaluate("""() => {
                        const root=document.querySelector('article');
                        for(let i=0;i<60;i++){const el=document.createElement('p');el.textContent='Passage '+i+' 😀 repeated phrase';root.append(el)}
                        window.writes=[];window.playbacks=0;
                        const text=root.innerText.trim(),source={kind:'journal',id:'fixture',part:'original'};
                        window.mount=(saved=null)=>{
                            const anchors=StudioReadingPosition.textAnchor(text,[root]);
                            const position=StudioReadingPosition.create({text,source,read:async()=>saved,
                                write:async value=>writes.push(value),valid:()=>true,onRestore:anchors.restore});
                            const tracking=StudioReadingPosition.trackManual({roots:()=>[root],active:()=>true,
                                locate:anchors.locate,save:position.update,onGesture:position.ignoreRestore,flush:position.flush});
                            window.reader={position,anchors,tracking};
                        };
                        mount();
                    }""")
                    scroller='#pane' if nested else 'html'
                    page.evaluate("(selector)=>document.querySelector(selector).scrollTop=100",scroller)
                    page.wait_for_timeout(220)
                    self.assertEqual(page.evaluate('writes.length'),0)
                    page.mouse.move(150,150)
                    page.mouse.wheel(0,720)
                    page.wait_for_function('writes.length>0 && writes.at(-1).offset>0')
                    saved=page.evaluate('writes.at(-1)')
                    page.evaluate("""selector=>{
                        reader.tracking.dispose();reader.anchors.dispose();
                        document.querySelector(selector).scrollTop=0;
                    }""",scroller)
                    write_count=page.evaluate('writes.length')
                    page.evaluate('saved=>mount(saved)',saved)
                    page.wait_for_function('reader.position.offset>0')
                    page.wait_for_function(f"document.querySelector('{scroller}').scrollTop>300")
                    page.wait_for_timeout(220)
                    self.assertEqual(page.evaluate('playbacks'),0)
                    self.assertEqual(page.evaluate('writes.length'),write_count)
                    page.close()
            finally:
                browser.close()

    def test_pdf_manual_viewport_survives_reopening_scan_without_audio(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':390,'height':820})
                page.set_content('<!doctype html>'+styles+'<main class="wrap"><div id="material"></div></main>')
                page.add_script_tag(content="""
                    const make=(t,c='',txt='')=>{const e=document.createElement(t);e.className=c;e.textContent=txt;return e};
                    const button=(t,c,fn)=>{const e=make('button',c,t);e.type='button';e.onclick=fn;return e};
                    const qaIdentity=()=> 'student:fixture',disposeInlineStudy=()=>{};
                    const openReadAloud=()=>{throw Error('Scan-only PDF must not need audio')};
                    const local=false,config={review:false};let saved=null,writes=0;
                    const canvas=document.createElement('canvas');canvas.width=600;canvas.height=800;
                    canvas.getContext('2d').fillRect(0,0,600,800);
                    const image=canvas.toDataURL('image/jpeg').split(',')[1];
                    async function learningApi(path){const n=Number(new URL('https://example.test/'+path).searchParams.get('page'));
                        return {page:n,count:3,width:600,height:800,image,revision:'fixture',source:'scan',words:[],marks:[],notes:[]}}
                    async function api(path,payload){if(payload){saved=payload;writes++;return {position:saved}}return {position:saved}}
                    const material={id:'pdf',title:'Scan practice',attachment:{data:'synthetic-scan-fixture'}};
                """)
                for script in ('study-source.js','studio-autosave.js','studio-reading-position.js'):
                    page.add_script_tag(content=(ROOT/'frontend/js'/script).read_text())
                page.add_script_tag(content=study_layout_helpers())
                page.add_script_tag(content=(ROOT/'tests/fixtures/legacy-material-pdf-view.js').read_text())
                page.evaluate("renderPdfStudy(material,document.querySelector('#material'),new Uint8Array())")
                # A scan is readable immediately with no mode switch or OCR call.
                scroller=page.locator('.pdf-study-continuous-scroll')
                expect(scroller).to_be_visible()
                scroller.hover()
                page.mouse.wheel(0,560)
                page.wait_for_function("saved && saved.part.startsWith('pdf-view:') && saved.part!=='pdf-view:1'")
                saved=page.evaluate('saved')
                self.assertGreaterEqual(saved['offset'],0)
                self.assertLessEqual(saved['offset'],10000)
                page.evaluate("""async()=>{document.querySelector('#material').replaceChildren();
                    await renderPdfStudy(material,document.querySelector('#material'),new Uint8Array())}""")
                expect(page.locator('.pdf-study-toolbar')).to_contain_text(saved['part'].split(':')[-1]+' / 3')
                self.assertEqual(page.evaluate('saved.part'),saved['part'])
            finally:
                browser.close()

    def test_shadow_record_button_label_never_wraps_in_compact_dock(self):
        import re
        source=(ROOT/'static/index.html').read_text(encoding='utf-8')
        styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source))
        learning=learning_tools_source()
        helper=next(line for line in learning.splitlines() if line.startswith('function paintRecordButton('))
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':320,'height':640})
                page.set_content(styles+'<div class="reader-control-dock shadow-control-dock reader-dock-active"><div class="learning-actions"><button id="compact" class="diary-record-icon"></button><button id="full"></button></div></div>')
                page.add_script_tag(content="""const make=(tag,cls='',txt='')=>{const el=document.createElement(tag);el.className=cls;el.textContent=txt;return el};"""+helper)
                for recording,again,label in [(False,False,'녹음'),(False,True,'다시 녹음'),(True,False,'녹음 종료')]:
                    page.evaluate("([recording,again])=>document.querySelectorAll('#compact,#full').forEach(b=>paintRecordButton(b,recording,again))",[recording,again])
                    expect(page.locator('#compact')).to_have_attribute('aria-label',label)
                    expect(page.locator('#compact .practice-record-label')).to_be_hidden()
                    expect(page.locator('#full .practice-record-label')).to_have_text(label)
                    self.assertEqual(page.locator('#full .practice-record-label').evaluate("e=>getComputedStyle(e).whiteSpace"),'nowrap')
                    self.assertAlmostEqual(page.locator('#compact').bounding_box()['width'],40,delta=1)
            finally:
                browser.close()

    def test_material_pdf_note_editor_reuses_page_and_saves_without_render_request(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        viewer=(ROOT/'tests/fixtures/legacy-material-pdf-view.js').read_text()
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':390,'height':820},has_touch=True)
                page.set_content(styles+'<main class="wrap"><div id="material"></div></main>')
                page.add_script_tag(path=ROOT/'frontend/js/studio-dates.js')
                page.add_script_tag(path=ROOT/'frontend/js/studio-autosave.js')
                page.add_script_tag(content=UI_CONTROLS + """
                const qaIdentity=()=> 'student:fixture';const disposeInlineStudy=()=>{};const openReadAloud=()=>{};let playbackSuspensions=0;const suspendInlineStudy=()=>{playbackSuspensions++};
                const canvas=document.createElement('canvas');canvas.width=600;canvas.height=800;
                const c=canvas.getContext('2d');c.fillStyle='white';c.fillRect(0,0,600,800);c.fillStyle='black';c.font='20px Arial';c.fillText('Text',60,130);
                const image=canvas.toDataURL('image/jpeg').split(',')[1];let renders=0,saves=0;const state={};
                async function learningApi(path,payload){const n=Number(new URL('https://example.test/'+path).searchParams.get('page'));if(payload){state[n]=payload;saves++;return {ok:true}}
                renders++;return {page:n,count:2,width:600,height:800,image,revision:'fixture',source:'embedded',words:[{text:'Text',x:.1,y:.14,w:.1,h:.03}],marks:state[n]?.marks||[],notes:state[n]?.notes||[]}}
                """)
                page.add_script_tag(content=(ROOT/'frontend/js/study-source.js').read_text())
                page.add_script_tag(content=study_layout_helpers())
                page.add_script_tag(content="const local=true; const config={review:false};\n"+viewer)
                page.evaluate("renderPdfStudy({id:'pdf',title:'Practice'},document.querySelector('#material'),new Uint8Array())")
                expect(page.locator('.pdf-study-continuous [data-page="1"] .pdf-word')).to_be_visible()
                # The second visible page is prefetched once. Editing reuses both snapshots.
                expect(page.locator('.pdf-study-continuous [data-page="2"] img')).to_be_visible()
                self.assertEqual(page.evaluate('({renders,saves})'),{'renders':2,'saves':0})
                page.get_by_role('button',name='현재 페이지 편집',exact=True).click()
                sheet=page.locator('.pdf-study-scroll > .pdf-study-page')
                expect(sheet.locator('.pdf-word')).to_be_visible()
                page.get_by_role('button',name='Typewriter').click()
                self.assertEqual(page.evaluate('playbackSuspensions'),1)
                sheet.click(position={'x':10,'y':12})
                editor=page.locator('.pdf-typewriter-editor')
                expect(editor).to_be_visible()
                self.assertTrue(editor.evaluate("e=>!!e.closest('.pdf-study-page')&&!e.closest('dialog')"))
                editor.get_by_role('textbox',name='PDF에 직접 글자 입력').fill('Margin note')
                editor.get_by_role('button',name='저장',exact=True).click()
                marker=page.get_by_role('button',name='입력한 글자: Margin note')
                expect(marker).to_be_visible()
                self.assertEqual(page.evaluate('({renders,saves})'),{'renders':2,'saves':1})
                self.assertEqual(marker.evaluate('e=>getComputedStyle(e).backgroundColor'),'rgba(0, 0, 0, 0)')
                page.get_by_role('button',name='다음 페이지',exact=True).click()
                expect(page.locator('.pdf-study-toolbar')).to_contain_text('2 / 2')
                expect(marker).to_have_count(0)
                page.get_by_role('button',name='이전 페이지',exact=True).click()
                expect(marker).to_be_visible()
                self.assertEqual(page.evaluate('renders'),2)
                marker.click()
                editor.get_by_role('button',name='삭제',exact=True).click()
                expect(marker).to_have_count(0)
                self.assertEqual(page.evaluate('({renders,saves})'),{'renders':2,'saves':2})
                # A single continuous view uses the already cached original
                # pages, restores page selection when returning to editing,
                # and never writes annotations while just reading.
                page.get_by_role('button',name='연속 보기',exact=True).click()
                continuous=page.locator('.pdf-study-continuous')
                expect(continuous).to_be_visible()
                expect(continuous.locator('.pdf-study-continuous-page')).to_have_count(2)
                expect(continuous.locator('img').first).to_be_visible()
                page.get_by_role('button',name='다음 페이지',exact=True).click()
                expect(continuous.locator('[data-page="2"] img')).to_be_visible()
                expect(page.locator('.pdf-study-toolbar')).to_contain_text('2 / 2')
                self.assertTrue(continuous.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                page.get_by_role('button',name='현재 페이지 편집',exact=True).click()
                expect(continuous).to_be_hidden()
                expect(page.locator('.pdf-study-toolbar')).to_contain_text('2 / 2')
                self.assertEqual(page.evaluate('({renders,saves})'),{'renders':2,'saves':2})
                suspensions=page.evaluate('playbackSuspensions')
                page.get_by_role('button',name='Highlight',exact=True).click()
                page.locator('.pdf-study-page .pdf-word').click()
                page.wait_for_function('saves===3')
                self.assertEqual(page.evaluate('playbackSuspensions'),suspensions)
                page.get_by_role('button',name='Sticky Note',exact=True).click()
                sheet.click(position={'x':22,'y':65})
                form=page.locator('.pdf-annotation-editor')
                field=form.get_by_role('textbox',name='Sticky Note 내용')
                expect(field).to_be_focused()
                expect(page.locator('dialog:modal')).to_have_count(0)
                # Use the already loaded page. Rotating during editing must keep
                # the note in the visual viewport without changing PDF geometry.
                # A pending timer must not flush a partially composed Korean syllable.
                field.evaluate('''el=>{
                    el.value='ㅎ';
                    el.dispatchEvent(new Event('input'));
                    el.dispatchEvent(new CompositionEvent('compositionstart'));
                    el.value='하';
                    el.dispatchEvent(new InputEvent('input',{isComposing:true}));
                }''')
                page.wait_for_timeout(850)
                self.assertEqual(page.evaluate('state[2].notes.length'),0)
                field.evaluate('''el=>{
                    el.value='한글 노트';
                    el.dispatchEvent(new CompositionEvent('compositionend'));
                }''')
                page.wait_for_function("state[2].notes[0]?.text==='한글 노트'")
                for width,height in ((320,680),(844,390),(768,1024),(1280,800),(390,820)):
                    page.set_viewport_size({'width':width,'height':height})
                    page.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
                    self.assert_sticky_note_layout(form)
                    self.assertGreater(page.locator('.pdf-study-scroll').bounding_box()['height'],70)
                    expect(field).to_have_value('한글 노트')
                # Successive keyboard/viewport notifications with unchanged text
                # cannot use the previous box height to inflate the next one.
                heights=form.evaluate("""async el=>{
                    const heights=[el.offsetHeight];
                    for(let i=0;i<3;i++){
                        visualViewport.dispatchEvent(new Event('resize'));
                        await new Promise(requestAnimationFrame);
                        heights.push(el.offsetHeight);
                    }
                    return heights;
                }""")
                self.assertLessEqual(max(heights)-min(heights),1,heights)
                expect(page.get_by_role('button',name='이전 페이지',exact=True)).to_be_disabled()
                page.evaluate('''()=>{const send=learningApi;learningApi=async (...args)=>{
                    learningApi=send;throw Object.assign(Error('메모 저장 실패'),{httpStatus:409})
                }}''')
                field.fill('Second page')
                form.locator('.pdf-note-close').tap()
                expect(form.locator('.pdf-note-status')).to_contain_text('메모 저장 실패')
                expect(field).to_have_value('Second page')
                expect(field).to_be_editable()
                form.locator('.pdf-note-close').tap()
                expect(form).to_have_count(0)
                saved=sheet.locator('.pdf-annotation-sticky')
                expect(saved).to_be_visible()
                expect(page.get_by_role('button',name='이전 페이지',exact=True)).to_be_enabled()
                saved.tap()
                expect(form).to_have_attribute('data-mode','read')
                expect(field).to_be_hidden()
                body=form.locator('.pdf-note-body')
                expect(body).to_have_text('Second page')
                body.tap()
                expect(field).to_be_focused()
                expect(field).to_have_value('Second page')
                field.fill('Edited')
                field.press('Control+Enter')
                expect(form).to_have_count(0)
                saved.tap()
                expect(body).to_have_text('Edited')
                form.locator('.pdf-note-close').tap()
                self.assertEqual(page.evaluate('({renders,saves,notes:state[2].notes.length})'),{'renders':2,'saves':6,'notes':1})

                page.close()
            finally:
                browser.close()

    def test_lesson_writers_share_full_viewport_focus(self):
        """The original editable fields and attachments survive focus and exit."""
        import re
        source=(ROOT/'static/index.html').read_text()
        styles=''.join((ROOT/path).read_text() for path in re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source))
        rich=(ROOT/'frontend/js/rich-text.js').read_text()
        helpers=rich[:rich.index('// Static teacher forms')]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'],executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                for ident in ('noteForm','materialNoteForm','teacherLibraryNoteForm','boardForm','dailyAdminForm'):
                    for width,height in ((320,720),(844,360),(1280,800)):
                        page=browser.new_page(viewport={'width':width,'height':height})
                        field='content' if ident in ('boardForm','dailyAdminForm') else 'text'
                        page.set_content(styles+f"""<header id="outside"><button>Navigation</button></header>
                        <main class="wrap" id="studioMain"><section><article class="card teacher-detail-pane">
                        <form id="{ident}"><label>Title<input name="title"></label>
                        <label>Content<textarea name="{field}"></textarea></label>
                        <input name="attachment" type="file"><button type="submit">Save</button></form>
                        </article></section></main>""")
                        page.add_script_tag(content=UI_CONTROLS+'\nconst $=s=>document.querySelector(s);')
                        page.add_script_tag(path=ROOT/'frontend/js/studio-browser.js')
                        page.add_script_tag(content=journal_dropdown_script())
                        page.add_script_tag(content=study_layout_helpers())
                        page.add_script_tag(content=helpers)
                        page.evaluate("id=>installRich(id,['boardForm','dailyAdminForm'].includes(id)?'content':'text')",ident)
                        form=page.locator('#'+ident)
                        editor=form.locator('.rich-editor')
                        editor.fill('Keep the draft')
                        form.locator('[name="title"]').fill('Example')
                        form.locator('[name="attachment"]').set_input_files({'name':'sample.txt','mimeType':'text/plain','buffer':b'sample'})
                        toggle=form.locator('[data-rich-writing-focus]')
                        toggle.click()
                        expect(toggle).to_have_attribute('aria-pressed','true')
                        box=form.bounding_box()
                        self.assertAlmostEqual(box['x'],0,delta=1)
                        self.assertAlmostEqual(box['y'],0,delta=1)
                        self.assertAlmostEqual(box['width'],width,delta=1)
                        self.assertAlmostEqual(box['height'],height,delta=1)
                        self.assertTrue(page.locator('#outside').evaluate('e=>e.inert'))
                        expect(form.locator('[name="title"]')).to_have_value('Example')
                        expect(editor).to_have_text('Keep the draft')
                        self.assertEqual(form.locator('[name="attachment"]').evaluate('e=>e.files[0].name'),'sample.txt')
                        page.keyboard.press('Escape')
                        expect(toggle).to_have_attribute('aria-pressed','false')
                        self.assertFalse(page.locator('#outside').evaluate('e=>e.inert'))
                        expect(editor).to_have_text('Keep the draft')
                        toggle.click()
                        form.evaluate("e=>e.classList.add('hidden')")
                        expect(form).not_to_have_class(re.compile('studio-writing-fullscreen'))
                        self.assertFalse(page.locator('#outside').evaluate('e=>e.inert'))
                        page.close()
            finally:
                browser.close()

    def test_note_formatting_and_private_note_from_editor_to_student(self):
        """Authored formatting matches in preview, saved note and student page; the private note never reaches the student."""
        import time
        look="""root=>[...root.querySelectorAll('*')].filter(e=>[...e.childNodes].some(n=>n.nodeType===3&&n.data.trim())).map(e=>{
            const s=getComputedStyle(e),lines=[];for(let n=e;n&&n!==root;n=n.parentElement)lines.push(getComputedStyle(n).textDecorationLine);
            let bg='';for(let n=e;n&&n!==root&&!bg;n=n.parentElement){const b=getComputedStyle(n).backgroundColor;if(b!=='rgba(0, 0, 0, 0)')bg=b}
            return {text:e.textContent.trim(),ratio:Math.round(parseFloat(s.fontSize)/parseFloat(getComputedStyle(root).fontSize)*100)/100,
                    bold:Number(s.fontWeight)>=600,under:lines.includes('underline'),color:s.color,bg}})"""
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('format-user','Sample','format@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
            def cookie(**session):
                client=studio.app.test_client()
                with client.session_transaction() as data:
                    data.update(session)
                value=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
                return dict(name=value.key,value=value.value,url=origin)
            def local_only(route):
                route.continue_() if route.request.url.startswith(origin+'/') else route.abort()
            with pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None) as browser:
                for index,(width,height) in enumerate(((1440,900),(820,1180),(390,844))):
                    with self.subTest(width=width):
                        teacher=browser.new_context(viewport=dict(width=width,height=height),service_workers='block')
                        teacher.add_cookies([cookie(teacher=True,review_scope=False)])
                        page=teacher.new_page()
                        page.route('**/*',local_only)
                        page.goto(origin+'/',wait_until='domcontentloaded')
                        page.wait_for_function("window.teacherReader && typeof openAllStudentNotes==='function' && admin")
                        page.evaluate("openAllStudentNotes('format-user',true)")
                        f=page.locator('#inlineNoteForm')
                        expect(f).to_be_visible()
                        title,secret=f'Format {width}',f'Teacher only {width}'
                        f.locator('[name=lesson_date]').fill(f'2026-12-1{index}')
                        f.locator('[name=title]').fill(title)
                        editor,size=f.locator('.rich-editor'),f.get_by_label('글씨 크기',exact=True)
                        editor.click()
                        page.keyboard.type('Body')
                        page.keyboard.press('Enter')
                        if width<660:  # Phones open the full set of tools with Aa, keeping the caret.
                            f.locator('.note-more-tools').click()
                        # Several choices made before typing must all survive, even after tapping the editor again.
                        size.select_option('32')
                        f.get_by_role('button',name='굵게').click()
                        f.get_by_role('button',name='밑줄').click()
                        f.locator('[data-rich-color=foreColor]').click()
                        f.get_by_role('button',name='글자 색상 빨강').click()
                        f.locator('[data-rich-color=hiliteColor]').click()
                        f.get_by_role('button',name='형광펜 색상 노랑').click()
                        page.keyboard.type('Styled')
                        expect(page.get_by_role('button',name='Student preview')).to_have_count(0)
                        shown="e=>{const root=e.closest('.rich-editor,.lesson-note-main');return Math.round(parseFloat(getComputedStyle(e).fontSize)*(Number(getComputedStyle(root).zoom)||1))}"
                        styled=dict(text='Styled',ratio=2,bold=True,under=True,color='rgb(161, 61, 69)',bg='rgb(255, 241, 168)')
                        self.assertEqual(editor.evaluate(look)[-1],styled)
                        # The writing appears at the same size as on the student's page.
                        self.assertEqual(editor.locator('font').last.evaluate(shown),36)
                        editor.click()
                        page.keyboard.press('Control+End')
                        page.keyboard.press('Shift+Home')
                        size.select_option('24')
                        styled['ratio']=1.5
                        self.assertEqual(editor.evaluate(look)[-1],styled)
                        self.assertEqual(editor.evaluate(shown),18)
                        private=f.get_by_label('Private note',exact=True)
                        expect(page.get_by_role('button',name='Open private note')).to_have_count(0)
                        expect(private).to_be_hidden()
                        fold=f.locator('[data-note-details=private]>summary')
                        fold.click()
                        expect(private).to_be_focused()
                        page.keyboard.type(secret)
                        self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width+1)
                        f.get_by_role('button',name='Save',exact=True).click()
                        expect(page.locator('#studioToast.show')).to_have_text('저장했어요')
                        expect(private).to_have_value(secret)
                        # Editing it again is saved by Save & Exit, and reopening shows it in place.
                        private.fill(secret+' edited')
                        f.get_by_role('button',name='Save & Exit').click()
                        saved=page.locator('#adminNotePreview')
                        expect(saved).to_contain_text(secret+' edited')
                        self.assertEqual(saved.locator('.lesson-note-main').evaluate(look)[-1],styled)
                        saved.get_by_role('button',name='Edit',exact=True).click()
                        expect(private).to_be_hidden()
                        expect(fold).to_contain_text('작성됨')
                        self.assertNotIn(secret,fold.inner_text())
                        expect(private).to_have_value(secret+' edited')
                        self.assertEqual(editor.evaluate(look)[-1],styled)
                        teacher.close()
                        member=browser.new_context(viewport=dict(width=width,height=height),service_workers='block')
                        member.add_cookies([cookie(student_id='format-user',student_version=0,review_scope=False)])
                        page=member.new_page()
                        page.route('**/*',local_only)
                        bodies=[]
                        page.on('response',lambda r:bodies.append(r) if '/api/' in r.url else None)
                        page.goto(origin+'/',wait_until='domcontentloaded')
                        page.wait_for_function("typeof student!=='undefined' && student")
                        page.wait_for_load_state('networkidle')
                        booking=page.evaluate("async title=>(await workspace()).items.find(n=>n.kind==='note'&&n.title===title).booking",title)
                        page.evaluate("id=>showLessonNote(id,'')",booking)
                        body=page.locator('#lessonNoteBody .lesson-note-main').first
                        expect(body).to_contain_text('Styled')
                        self.assertEqual([r for r in body.evaluate(look) if r['text']=='Styled'],[styled])
                        self.assertEqual(body.evaluate(shown),18)
                        self.assertFalse([r.url for r in bodies if secret in r.text()])
                        self.assertNotIn(secret,page.content())
                        member.close()

    def test_teacher_records_and_note_page_need_no_popups(self):
        """Private memos, goals and invitations open in place, and writing starts on the first screen."""
        import time
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('inline-user','Sample','inline@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                studio.studio_save(c,'note','inline-user',dict(booking='historical_inline',historical=True,student_name='Sample',lesson_date='2026-12-20',
                                   lesson_start='10:00',title='Inline',text='Body',hw_previous='',hw_today=''),'inline-note')
                studio.studio_save(c,'teacher_profile_note','inline-user',dict(text='Earlier memo'),'inline-memo')
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(teacher=True,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None) as browser:
                for width,height in ((1440,900),(390,844)):
                    page=browser.new_page(viewport=dict(width=width,height=height),service_workers='block')
                    page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                    page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
                    page.goto(origin+'/',wait_until='domcontentloaded')
                    page.wait_for_function("window.teacherReader && typeof openAllStudentNotes==='function' && admin")
                    page.evaluate("openAllStudentNotes('inline-user',false,'historical_inline')")
                    f=page.locator('#inlineNoteForm')
                    expect(f.locator('.rich-editor')).to_have_text('Body')
                    page.evaluate('scrollTo(0,0)')
                    self.assertLess(f.locator('.rich-editor').bounding_box()['y'],height*.7)
                    expect(f.get_by_role('button',name='Save',exact=True)).to_be_in_viewport(ratio=.99)
                    expect(page.locator('#noteWritingDate')).to_have_text('2026-12-20 · 10:00')
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                    # One heading row, one status row, and no tool cut off at the edge.
                    tops=page.locator('#inlineNoteCancel,[data-note-more],#adminAllNotesPage [data-inline-focus]').evaluate_all('els=>els.map(e=>Math.round(e.getBoundingClientRect().top))')
                    self.assertLessEqual(max(tops)-min(tops),1)
                    edge=f.locator('.note-writing-toolbar').bounding_box()
                    for tool in f.locator('.note-writing-toolbar :is(button,select,summary):visible').all():
                        box=tool.bounding_box()
                        self.assertLessEqual(box['x']+box['width'],edge['x']+edge['width']+1)
                    self.assertTrue(f.locator('.note-writing-section>summary').evaluate_all('els=>els.every(e=>e.getBoundingClientRect().height<=46)'))
                    page.locator('#inlineNoteCancel').click()
                    expect(f).to_be_hidden()
                    page.evaluate("openManagedStudent('inline-user')")
                    memos=page.locator('.student-assessment-inline>.teacher-records')
                    expect(memos.locator('textarea')).to_be_hidden()
                    memos.locator(':scope>summary').click()
                    expect(memos).to_contain_text('Earlier memo')
                    text=f'Memo {width}'
                    memos.locator('textarea').fill(text)
                    memos.get_by_role('button',name='Add').click()
                    expect(memos.locator('.goal-text').first).to_have_text(text)
                    expect(memos.locator('textarea')).to_have_value('')
                    goals=page.locator('.student-goal-block .teacher-records')
                    goals.locator(':scope>summary').click()
                    goals.locator('textarea').fill(f'Goal {width}')
                    goals.get_by_role('button',name='Add').click()
                    expect(page.locator('.student-goal-inline textarea')).to_have_value(f'Goal {width}')
                    goals.get_by_role('button',name='수정',exact=True).first.click()
                    goals.locator('.learning-goal-entry textarea').fill(f'Edited {width}')
                    goals.get_by_role('button',name='Save',exact=True).click()
                    expect(goals.locator('.goal-text').first).to_have_text(f'Edited {width}')
                    page.evaluate('resetStudentDirectory()')
                    page.evaluate("view('extras')")
                    page.locator('#inviteStudentOpen').click()
                    invite=page.locator('#inviteStudentDialog')
                    expect(invite.get_by_label('Email')).to_be_visible()
                    self.assertEqual(page.evaluate("document.querySelectorAll('dialog:modal').length"),0)
                    invite.get_by_label('Email').press('Escape')
                    expect(invite).to_be_hidden()
                    page.close()

    def test_save_panel_and_undoable_notebook_delete(self):
        """The save form never covers the chosen word, and a saved word can be put back."""
        import time
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('panel-user','Sample','panel@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                studio.studio_save(c,'note','panel-user',dict(booking='historical_panel',historical=True,student_name='Sample',lesson_date='2026-12-20',
                                   lesson_start='10:00',title='Panel',text='Every stranger tells a story. '*20,hw_previous='',hw_today=''),'panel-note')
                for index in range(2):
                    studio.studio_save(c,'vocab','panel-user',dict(expression=f'word {index}',meaning='뜻'),f'panel-word-{index}')
            def stored():
                with studio.db() as c:
                    return c.execute("SELECT count(*) FROM studio_items WHERE owner='panel-user' AND kind='vocab'").fetchone()[0]
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='panel-user',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            select="""([from,to])=>{const n=document.querySelector('#lessonNoteBody .lesson-note-main'),t=document.createTreeWalker(n,4).nextNode(),r=document.createRange();
                r.setStart(t,from);r.setEnd(t,to);getSelection().removeAllRanges();getSelection().addRange(r)}"""
            with pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None) as browser:
                for width,height in ((1440,900),(1024,768),(390,844)):
                    page=browser.new_page(viewport=dict(width=width,height=height),service_workers='block')
                    page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                    page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
                    page.goto(origin+'/',wait_until='domcontentloaded')
                    page.wait_for_function("typeof student!=='undefined' && student")
                    page.wait_for_load_state('networkidle')
                    page.evaluate("showLessonNote('historical_panel','')")
                    note=page.locator('#lessonNoteBody .lesson-note-main').first
                    expect(note).to_contain_text('stranger')
                    page.evaluate(select,[6,14])
                    page.evaluate('openVocabularySaveDialog(getSelection().toString())')
                    panel=page.locator('.notebook-save-dialog')
                    word=panel.locator('[name=expression]')
                    expect(word).to_have_value('stranger')
                    expect(page.locator('dialog:modal')).to_have_count(0)
                    box=panel.bounding_box()
                    self.assertLess(width-box['x']-box['width'],32)
                    self.assertGreaterEqual(box['y'],0)
                    self.assertLessEqual(box['y']+box['height'],height+1)
                    chosen=page.evaluate("""()=>{const t=document.createTreeWalker(document.querySelector('#lessonNoteBody .lesson-note-main'),4).nextNode(),r=document.createRange();
                        r.setStart(t,6);r.setEnd(t,14);const b=r.getBoundingClientRect();return [b.left,b.top,b.right,b.bottom]}""")
                    self.assertTrue(box['x']>=chosen[2] or box['y']>=chosen[3] or box['y']+box['height']<=chosen[1],(box,chosen))
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                    word.press('Escape')
                    expect(panel).to_have_count(0)
                    page.evaluate("view('myLessons',false,{learningTab:'vocab'})")
                    page.evaluate("loadVocabulary()")
                    count=page.locator('#vocabCount')
                    before=stored()
                    expect(count).to_have_text(f'{before}개')
                    remove="deleteNotebookItem('panel-user',vocabItems[0],'vocab',document.querySelector('#vocabStatus'))"
                    page.evaluate(remove)
                    expect(count).to_have_text(f'{before-1}개')
                    self.assertEqual(stored(),before)
                    page.get_by_role('button',name='되돌리기').click()
                    expect(count).to_have_text(f'{before}개')
                    self.assertEqual(stored(),before)
                    if width==390:
                        page.evaluate(remove)
                        expect(page.locator('#studioToast.show')).to_have_count(0,timeout=9000)
                        expect(count).to_have_text(f'{before-1}개')
                        self.assertEqual(stored(),before-1)
                    page.close()

    def test_private_note_can_be_saved_before_lesson_content(self):
        import time
        with self.studio_server() as (studio,origin):
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('private-user','Sample','private@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(teacher=True,review_scope=False)
            post=lambda path,data:client.post(path,json=data,headers={'X-Booking-Request':'1'})
            note=dict(action='historical_note',owner='private-user',lesson_date='2026-12-01',title='T',text='Body')
            booking=post('/api/studio/action',note).get_json()['booking']
            read=lambda:[r['text'] for r in client.get('/api/studio/workspace').get_json()['items'] if r['kind']=='teacher_lesson_note']
            draft=dict(title='T',text='Body',hw_previous='',hw_today='',rich='',teacher_private='Draft only')
            saved=post('/api/admin/lesson-note-draft',dict(action='save',owner='private-user',booking=booking,expected=0,draft=draft)).get_json()
            self.assertEqual(saved['draft']['teacher_private'],'Draft only')
            self.assertEqual(read(),[])
            draft.pop('teacher_private')
            saved=post('/api/admin/lesson-note-draft',dict(action='save',owner='private-user',booking=booking,expected=saved['version'],draft=draft)).get_json()
            self.assertNotIn('teacher_private',saved['draft'])
            post('/api/studio/action',dict(note,booking=booking,teacher_private='Kept'))
            self.assertEqual(read(),['Kept'])
            post('/api/studio/action',dict(note,booking=booking,text='Changed'))
            self.assertEqual(read(),['Kept'])
            member=studio.app.test_client()
            with member.session_transaction() as session:
                session.update(student_id='private-user',student_version=0,review_scope=False)
            self.assertNotIn('Kept',member.get('/api/studio/workspace').get_data(as_text=True))
            self.assertEqual(member.post('/api/admin/lesson-note-draft',json=dict(owner='private-user',booking=booking),headers={'X-Booking-Request':'1'}).status_code,403)

    def test_teacher_can_save_only_a_private_note(self):
        """A memo needs no lesson content, and the student never sees that it exists."""
        import time
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('memo-user','Sample','memo@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                c.execute("INSERT INTO bookings(id,date,start,end,duration,amount,name,email,phone,focus,reason,status,student_id,created) "
                          "VALUES('memo-lesson','2026-12-05','10:00','10:50',50,0,'Sample','','','','','paid','memo-user',?)",(time.time(),))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(teacher=True,review_scope=False)
            member=studio.app.test_client()
            with member.session_transaction() as session:
                session.update(student_id='memo-user',student_version=0,review_scope=False)
            post=lambda data:client.post('/api/studio/action',json=data,headers={'X-Booking-Request':'1'})
            items=lambda who=client:[r for r in who.get('/api/studio/workspace').get_json()['items'] if r['kind'] in ('note','teacher_lesson_note','teacher_private_lesson')]
            # An earlier lesson's homework is carried into each new note on its own.
            self.assertEqual(post(dict(action='historical_note',owner='memo-user',lesson_date='2026-12-01',title='Earlier',text='Body',hw_today='Read page 3')).status_code,200)
            self.assertEqual(post(dict(action='historical_note',owner='memo-user',lesson_date='2026-12-02',private_only=True)).status_code,400)
            shared=items(member)
            self.assertEqual(len(shared),1)
            memos=lambda:sorted(r['text'] for r in items() if r['kind']=='teacher_lesson_note')
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None) as browser:
                for width,height in ((1440,900),(390,844)):
                    page=browser.new_page(viewport=dict(width=width,height=height),service_workers='block')
                    page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                    page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
                    errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
                    page.goto(origin+'/?page=admin',wait_until='domcontentloaded')
                    page.wait_for_function('sessionReady&&teacherEditorsReady')
                    f=page.locator('#inlineNoteForm');memo=f.locator('[name=teacher_private]')
                    save=lambda name='Save':f.get_by_role('button',name=name,exact=True).click()
                    toast=page.locator('#studioToast')
                    def write(text):
                        if not memo.is_visible():f.locator('[data-note-details=private]>summary').click()
                        memo.fill(text)
                    # A lesson with a booking.
                    page.evaluate("openAllStudentNotes('memo-user',false,'memo-lesson')")
                    expect(f.locator('[name=hw_previous]')).to_have_value('Read page 3')
                    write(f'Booked {width}');save();expect(toast).to_contain_text('Private note를 저장했어요')
                    self.assertIn(f'Booked {width}',memos())
                    # Saving again without a change is not an error.
                    save('Save & Exit');expect(f).to_be_hidden()
                    self.assertEqual(items(member),shared)
                    # A date note without a booking.
                    page.evaluate("openAllStudentNotes('memo-user',true)")
                    expect(f).to_be_visible()
                    f.locator('[data-note-details=lesson]').evaluate('e=>e.open=true')
                    f.locator('[name=lesson_date]').fill('2026-12-10')
                    write(f'Dated {width}');save()
                    row=page.locator('#adminAllNotesList .teacher-list-row',has_text='비공개 메모만')
                    expect(row).to_have_count(1)
                    self.assertIn(f'Dated {width}',memos())
                    write(f'Dated again {width}');save('Save & Exit');expect(f).to_be_hidden()
                    self.assertIn(f'Dated again {width}',memos())
                    self.assertEqual(items(member),shared)
                    expect(page.locator('#adminNotePreview')).to_contain_text(f'Dated again {width}')
                    expect(page.locator('#adminNotePreview').get_by_role('button',name='Send email')).to_have_count(0)
                    self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth'),width)
                    page.locator('#adminNotePreview').get_by_role('button',name='Edit').click()
                    if width==1440:
                        # Emptying the memo removes the record that held only it.
                        write('');save();expect(f).to_be_hidden();expect(row).to_have_count(0)
                        self.assertEqual(memos(),[f'Booked {width}'])
                    else:
                        # Content turns the same record into a shared note; the memo stays private.
                        f.locator('.rich-editor').fill('Shared text');save('Save & Exit');expect(f).to_be_hidden()
                        expect(row).to_have_count(0)
                        seen=items(member)
                        self.assertEqual(sorted(r['text'] for r in seen),['Body','Shared text'])
                        self.assertNotIn('Dated again',member.get('/api/studio/workspace').get_data(as_text=True))
                        self.assertIn(f'Dated again {width}',memos())
                    self.assertEqual(errors,[])
                    page.close()

    def test_lesson_note_draft_conflict_is_resolved_in_the_editor(self):
        import time
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('draft-user','Sample','draft@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(teacher=True,review_scope=False)
            post=lambda path,data:client.post(path,json=data,headers={'X-Booking-Request':'1'}).get_json()
            booking=post('/api/studio/action',dict(action='historical_note',owner='draft-user',lesson_date='2026-12-01',title='T',text='Body'))['booking']
            draft=lambda action='get',**x:post('/api/admin/lesson-note-draft',dict(action=action,owner='draft-user',booking=booking,**x))
            def published():
                return next(r['text'] for r in client.get('/api/studio/workspace').get_json()['items'] if r['kind']=='note' and r['booking']==booking)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None) as browser:
                context=browser.new_context(service_workers='block')
                context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                context.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                errors=[]
                def window(width=1440,height=900):
                    page=context.new_page();page.set_viewport_size(dict(width=width,height=height))
                    page.on('pageerror',lambda e:errors.append(str(e)))
                    page.on('dialog',lambda d:d.accept())
                    page.goto(origin+'/?page=admin',wait_until='domcontentloaded')
                    page.wait_for_function('sessionReady&&teacherEditorsReady')
                    page.evaluate("openAllStudentNotes('draft-user')")
                    page.locator('#adminNotePreview').get_by_role('button',name='Edit').click()
                    expect(page.locator('.note-draft-panel')).to_contain_text(re.compile('준비됨|복원됨'))
                    return page
                text=lambda page:page.locator('#inlineNoteForm .rich-editor')
                panel=lambda page:page.locator('#inlineNoteForm .note-draft-panel')
                choice=lambda page,name:panel(page).get_by_role('button',name=name,exact=True)
                def write(page,value):
                    text(page).fill(value)
                    expect(panel(page)).to_contain_text('초안 저장됨')
                reach=lambda page:page.locator('#inlineNoteForm').get_by_role('button',name='Save',exact=True).click()

                # One window: a save reached the server but its answer was lost.
                one=window()
                def lose(route):
                    route.fetch();route.abort()
                one.route('**/api/admin/lesson-note-draft',lose,times=1)
                text(one).fill('First')
                expect(panel(one)).to_contain_text('저장 실패')
                self.assertEqual(draft()['draft']['text'],'First')
                write(one,'First and second')
                expect(choice(one,'이 창 내용 사용')).to_be_hidden()
                self.assertEqual(draft()['draft']['text'],'First and second')
                # The same for the Save button, followed by more writing.
                one.route('**/api/studio/action',lose,times=1)
                reach(one)
                expect(one.locator('#inlineNoteStatus')).not_to_be_empty()
                self.assertEqual(published(),'First and second')
                write(one,'Third')
                reach(one)
                expect(one.locator('#studioToast.show')).to_contain_text('저장했어요')
                self.assertEqual(published(),'Third')
                one.close()

                for width,height in ((1440,900),(390,844),(844,390)):
                    for name in ('이 창 내용 사용','다른 창 내용 사용'):
                        mine,theirs=f'Here {width} {name}',f'There {width} {name}'
                        kept,other=(mine,theirs) if name.startswith('이') else (theirs,mine)
                        with self.subTest(width=width,choice=name):
                            here,there=window(width,height),window()
                            write(there,theirs)
                            text(here).fill(mine)
                            expect(choice(here,name)).to_be_visible()
                            # Save publishes nothing until a version is chosen.
                            before=published();reach(here)
                            expect(panel(here)).to_contain_text('남길 내용을 골라')
                            expect(here.locator('#inlineNoteForm')).not_to_have_attribute('inert','')
                            expect(here.locator('#inlineNoteStatus')).to_be_empty()
                            self.assertEqual(published(),before)
                            self.assertEqual(draft()['draft']['text'],theirs)
                            expect(choice(here,name)).to_be_in_viewport()
                            self.assertTrue(here.evaluate('document.documentElement.scrollWidth<=innerWidth+1'))
                            boxes=[choice(here,n).bounding_box() for n in ('이 창 내용 사용','다른 창 내용 사용')]
                            self.assertAlmostEqual(boxes[0]['y'],boxes[1]['y'],delta=1)
                            self.assertAlmostEqual(boxes[0]['height'],boxes[1]['height'],delta=1)
                            # Leaving and reopening keeps this window's text and the choice.
                            here.evaluate("openAllStudentNotes('draft-user')")
                            here.locator('#adminNotePreview').get_by_role('button',name='Edit').click()
                            expect(choice(here,name)).to_be_visible()
                            expect(text(here)).to_have_text(mine)
                            choice(here,name).click()
                            expect(panel(here)).to_contain_text('초안 저장됨')
                            expect(choice(here,name)).to_be_hidden()
                            expect(here.locator('#inlineNoteStatus')).to_be_empty()
                            expect(text(here)).to_have_text(kept)
                            state=draft()
                            self.assertEqual(state['draft']['text'],kept)
                            versions=[draft('version',version=v['id'])['draft']['text'] for v in state['history']]
                            self.assertIn(other,versions)
                            reach(here)
                            expect(here.locator('#studioToast.show')).to_contain_text('저장했어요')
                            self.assertEqual(published(),kept)
                            here.close();there.close()
                self.assertEqual(errors,[])

    def test_real_teacher_writers_enter_and_leave_full_screen(self):
        """Every teacher writer in the composed app, with its real page and style cascade."""
        import time
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('writer-user','Sample','writer@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(teacher=True,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            opened=lambda selector:f"document.querySelector('{selector}')?.getClientRects().length>0"
            with pw.chromium.launch(headless=True,args=['--no-sandbox'],executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None) as browser:
                for width,height in ((1440,900),(390,844),(844,390)):
                    page=browser.new_page(viewport=dict(width=width,height=height),service_workers='block')
                    page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                    page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                    errors=[]
                    page.on('pageerror',lambda e:errors.append(str(e)))
                    page.on('dialog',lambda d:d.accept())
                    page.goto(origin+'/?page=admin',wait_until='domcontentloaded')
                    page.wait_for_function('sessionReady&&teacherEditorsReady&&!!window.studentJournal')
                    self.assertEqual(page.locator('#teacherNoteTemplate').count(),0)

                    def check(toggle,surface,writer):
                        with self.subTest(writer=writer,width=width):
                            toggle=page.locator(toggle)
                            field=page.locator(surface).locator('.rich-editor:visible,textarea:visible').first
                            field.fill('Keep the draft')
                            expect(toggle).to_have_attribute('aria-label','Full screen')
                            toggle.click()
                            expect(toggle).to_have_attribute('aria-pressed','true')
                            expect(toggle).to_have_attribute('aria-label','Exit full screen')
                            target=toggle.bounding_box()
                            self.assertGreaterEqual(target['width'],44)
                            self.assertGreaterEqual(target['height'],44)
                            self.assertTrue(toggle.evaluate("""e=>{const r=e.getBoundingClientRect();
                                return e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))}"""))
                            box=page.locator(surface).bounding_box()
                            if writer!='lesson note':
                                self.assertAlmostEqual(box['x'],0,delta=1)
                                self.assertAlmostEqual(box['y'],0,delta=1)
                                self.assertAlmostEqual(box['width'],width,delta=1)
                                self.assertAlmostEqual(box['height'],height,delta=1)
                            else:
                                expect(page.locator('body>header')).to_be_hidden()
                                expect(page.locator('#adminAllNotesPage .teacher-list-pane')).to_be_hidden()
                            self.assertTrue(page.locator(surface).evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                            page.keyboard.press('Escape')
                            expect(toggle).to_have_attribute('aria-pressed','false')
                            self.assertEqual(page.locator('[inert]').count(),0)
                            self.assertIn('Keep the draft',field.evaluate("e=>e.value??e.innerText"))
                            self.assertTrue(page.locator(surface).is_visible())

                    page.evaluate("openAllStudentNotes('writer-user')")
                    page.locator('#adminAddPast').click()
                    page.wait_for_function(opened('#inlineNoteForm'))
                    if width==1440:
                        # No saved template fills a new note; later sizes restore this autosaved draft.
                        self.assertEqual(page.locator('#inlineNoteForm .rich-editor').inner_text().strip(),'')
                    check('#adminAllNotesPage [data-inline-focus]','#adminAllNotesPage','lesson note')
                    page.evaluate("openTeacherMaterials('writer-user')")
                    page.locator('#adminNewMaterial').click()
                    check('#materialNoteForm [data-rich-writing-focus]','#materialNoteForm','lesson material')
                    page.evaluate("view('teacherLibraryPage')")
                    page.locator('#teacherLibraryPage').get_by_role('button',name='New material',exact=True).click()
                    check('#teacherLibraryNoteForm [data-rich-writing-focus]','#teacherLibraryNoteForm','library material')
                    page.evaluate("view('dailyBeatitudes')")
                    page.evaluate("()=>{const e=document.querySelector('#inlineDailyEditor');e.hidden=false;e.open=true}")
                    check('#dailyAdminForm [data-rich-writing-focus]','#dailyAdminForm','community post')
                    self.assertEqual(errors,[])
                    page.close()

    def test_shared_page_and_dialog_writing_focus_escape(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'],executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page=browser.new_page()
                page.set_content('<section id="writer"><button type="button" id="focus">Focus</button><textarea>draft</textarea></section><dialog id="note"><button type="button" id="expand">Expand</button><textarea>private draft</textarea></dialog>')
                page.add_script_tag(content=study_layout_helpers())
                page.evaluate("""()=>{bindStudioWritingFocus(document.querySelector('#writer'),document.querySelector('#focus'),'note-editor-focus');bindStudioWritingFocus(document.querySelector('#note'),document.querySelector('#expand'),'note-fullscreen')}""")
                focus=page.locator('#focus');focus.click()
                expect(focus).to_have_attribute('aria-pressed','true')
                page.keyboard.press('Escape')
                expect(focus).to_have_attribute('aria-pressed','false')
                expect(page.locator('#writer textarea')).to_have_value('draft')
                page.locator('#note').evaluate('e=>e.showModal()')
                toggle=page.locator('#expand');toggle.click()
                expect(toggle).to_have_attribute('aria-pressed','true')
                page.keyboard.press('Escape')
                expect(toggle).to_have_attribute('aria-pressed','false')
                expect(page.locator('#note')).to_have_attribute('open','')
                expect(page.locator('#note textarea')).to_have_value('private draft')
                page.keyboard.press('Escape')
                expect(page.locator('#note')).not_to_be_visible()
            finally:
                browser.close()

    def test_teacher_material_sidebar_and_attachment_study(self):
        import re
        source = (ROOT / 'static/index.html').read_text(encoding='utf-8')
        layers = re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)', source)
        styles = ''.join((ROOT / path).read_text(encoding='utf-8') for path in layers)
        markup = """<main class="wrap"><section id="adminMaterialsPage">
        <div class="teacher-split"><aside class="card teacher-list-pane">
        <input id="adminMaterialsSearch"><div id="adminMaterialsList">
        <button class="teacher-list-row">Transcript</button></div></aside>
        <article class="card teacher-detail-pane"><div id="adminMaterialPreview"></div>
        <form id="materialNoteForm" class="hidden"></form></article></div></section></main>"""
        js = (ROOT / 'frontend/js/teacher-workspace.js').read_text(encoding='utf-8')
        helpers = js[js.index('function mountTeacherMaterialStudy('):js.index('function editTeacherMaterial(')]
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True, args=['--no-sandbox'])
            try:
                for width in (1280, 390):
                    page = browser.new_page(viewport={'width': width, 'height': 800})
                    page.set_content(styles + markup)
                    page.add_script_tag(content=UI_CONTROLS+"""const $=s=>document.querySelector(s);
                    const qaIdentity=()=> 'teacher'; const qaTimestamp=()=> 'Now';
                    let currentStudioView='adminMaterialsPage', importedName=''; const view=id=>{currentStudioView=id};window.teacherReader={importFile:async f=>{importedName=f.name}};
                    let materialPageOwner='student-a',materialPageSelected='material-a',materialEditing=false,materialPageNotes=[];
                    const disposeInlineStudy=()=>{}; const renderRich=(e,t)=>{e.textContent=t||''};
                    const attachButton=()=>make('button','secondary','Download');
                    const paintMaterialStudentNotes=()=>{};
                    const openReadAloud=(title,text,parent)=>parent.append(make('div','read-inline','Reader: '+text));
                    const openPractice=(title,text,ex,paragraph,shadow,parent)=>{if(shadow)parent.append(make('div','shadow-inline','Shadowing: '+text))};
                    const api=async(path,payload)=>({pages:[{page:1,text:'Practice this transcript.',source:'text'}]});""")
                    reader=learning_tools_source()
                    page.add_script_tag(content=reader[reader.index('function isReaderAttachment('):reader.index('function showStudentMaterial(')])
                    page.add_script_tag(content=study_layout_helpers()+reader[reader.index('let passagePlayerId='):reader.index('function notebookPractice(')])
                    page.add_script_tag(content=helpers)
                    for extension in ('txt','pdf','docx'):
                        page.evaluate("""extension=>{
                          currentStudioView='adminMaterialsPage';
                          showTeacherMaterial({id:'material-a',title:'sample',text:'',attachment:{name:'sample.'+extension,data:'dGVzdA=='}});
                        }""",extension)
                        expect(page.locator('.teacher-attachment-study,.source-study-player,.material-docx-preview')).to_have_count(0)
                        document=page.get_by_role('button',name='sample.'+extension+' · Reader')
                        expect(document).to_have_text('문서 열기')
                        document.click()
                        page.wait_for_function('expected=>importedName===expected',arg='sample.'+extension)
                    expect(page.locator('#materialNoteForm')).to_be_hidden()
                    sidebar = page.locator('.teacher-list-pane').bounding_box()
                    detail = page.locator('.teacher-detail-pane').bounding_box()
                    if width == 1280:
                        self.assertLessEqual(sidebar['width'], 301)
                        self.assertGreater(detail['width'], sidebar['width'] * 2)
                    else:
                        self.assertAlmostEqual(sidebar['width'], detail['width'], delta=2)
                        self.assertGreater(detail['y'], sidebar['y'])
                    page.close()
            finally:
                browser.close()

    def test_shared_surface_system_desktop_and_mobile(self):
        # Load the same style layers as the real page, without needing any production data.
        import re
        source=(ROOT/'static/index.html').read_text(encoding='utf-8')
        layers=re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source)
        self.assertEqual(layers[-9:],['frontend/styles/'+name+'.html' for name in ('journal-tools','disclosure','journal-cards','student-notes','practice-steps','scrap-lesson','first-visit','bottom-menu','brand-identity')])
        self.assertIn('frontend/styles/layers-09.html',layers)
        styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in layers)
        markup="""<main class="wrap">
          <section id="studentJournalPage">
            <div class="diary-study-flow">
              <section class="diary-reading-section">Reader</section>
              <section class="diary-shadowing-section">Shadowing</section>
            </div>
          </section>
          <section id="myLessons">
            <div class="notes-layout">
              <div class="card" id="vocabCard">Vocabulary</div>
              <div class="card" id="scrapCard">Scrap</div>
            </div>
            <div class="learning-practice read-inline">Read Aloud</div>
            <div class="learning-practice shadow-inline">Shadowing</div>
            <div class="learning-feedback">Feedback</div>
            <div class="list-filters">Filters</div>
          </section>
          <section id="student" class="hidden">Hidden page</section>
        </main>"""
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width,gap in ((1280,'12px'),(390,'10px')):
                    page=browser.new_page(viewport={'width':width,'height':800})
                    page.set_content(styles+markup)
                    def prop(selector,name):
                        return page.locator(selector).evaluate('(e,n)=>getComputedStyle(e)[n]',name)
                    expect(page.locator('#student')).to_be_hidden()
                    self.assertEqual(prop('.diary-study-flow','gap'),gap)
                    self.assertEqual(prop('.diary-reading-section','backgroundColor'),'rgb(255, 255, 255)')
                    self.assertEqual(prop('.diary-shadowing-section','backgroundColor'),'rgb(255, 255, 255)')
                    for selector in ('.diary-reading-section','.diary-shadowing-section','.read-inline','.shadow-inline','.list-filters'):
                        self.assertEqual(prop(selector,'borderTopStyle'),'solid')
                    self.assertEqual(prop('.learning-feedback','backgroundColor'),'rgb(243, 244, 246)')
                    # Sage separates filters from white reading panels.
                    self.assertEqual(prop('.list-filters','backgroundColor'),'rgb(233, 240, 235)')
                    page.close()
            finally:
                browser.close()

    def test_shared_error_notification_visible_deduplicated_and_dismissible(self):
        import re
        source=(ROOT/'static/index.html').read_text(encoding='utf-8')
        layers=re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source)
        styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in layers)
        script=UI_CONTROLS+(ROOT/'frontend/js/shared-notifications.js').read_text(encoding='utf-8')
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':390,'height':740})
                page.set_content(styles+"""<main class="wrap">
                  <section style="height:1800px"></section>
                  <p id="testError" role="alert"></p>
                  <p id="secondError" class="message"></p>
                  <p id="hiddenError" role="alert" hidden>Hidden private error</p>
                </main>""")
                page.add_script_tag(content=script)
                content=learning_tools_source()
                helper=content[content.index('function learningContentState('):content.index('async function refreshStudentMaterials(')]
                page.add_script_tag(content="""function make(tag,cls='',txt=''){const el=document.createElement(tag);el.className=cls;el.textContent=txt;return el}"""+helper)
                page.evaluate("""()=>document.querySelector('main').prepend(learningContentState('empty','자료 없음','자료를 선택해 주세요.'))""")
                expect(page.locator('.studio-content-state')).to_have_attribute('data-notice-state','info')
                expect(page.locator('.studio-visible-error:visible')).to_have_count(0)
                page.evaluate("""()=>{document.querySelector('#testError').textContent='저장 실패';document.querySelector('#secondError').textContent='저장 실패'}""")
                toast=page.locator('.studio-visible-error')
                expect(toast).to_be_visible()
                expect(toast.locator('.studio-error-text')).to_have_count(1)
                expect(toast).not_to_contain_text('Hidden private error')
                self.assertLess(toast.bounding_box()['y'],100)
                toast.get_by_role('button',name='오류 알림 닫기').click()
                expect(toast).to_be_hidden()
                page.evaluate("document.querySelector('#testError').textContent='연결 실패'")
                expect(toast).to_contain_text('연결 실패')
                page.evaluate("document.querySelector('#testError').textContent=''")
                expect(toast).to_be_hidden()
            finally:
                browser.close()

    def test_feed_moves_one_player_between_posts_and_remembers_mute(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':390,'height':700})
                page.set_content('<style>article{height:700px}</style><main></main>')
                page.add_script_tag(content=UI_CONTROLS+(ROOT/'frontend/js/journal-audio.js').read_text()+'\n'+(ROOT/'frontend/js/journal-music.js').read_text())
                page.evaluate("""()=>{
                  const feed=document.querySelector('main');
                  const b=(text,fn,cls='')=>{const el=document.createElement('button');el.className=cls;el.textContent=text;el.onclick=fn;return el};
                  const players=[];
                  window.Audio=class {
                    constructor(){this.dataset={};this.paused=true;players.push(this)}
                    play(){
                      if(window.blockAutoplay)return Promise.reject(new DOMException('Tap to play','NotAllowedError'));
                      this.paused=false;return Promise.resolve()
                    }
                    pause(){this.paused=true}
                    load(){}
                    removeAttribute(){}
                  };
                  window.state=()=>players.map(a=>[a.dataset.track,a.currentTime,a.paused]);
                  window.emitTimeUpdate=()=>players[0].ontimeupdate();
                  window.soundPrefs={volume:40};
                  window.player=journalFeedMusic(feed,b,()=>true,{
                    get:(key,fallback)=>soundPrefs[key]??fallback,set:(key,value)=>{soundPrefs[key]=value}
                  });
                  player.restore();
                  for(const clip of [{track:'rain',start:3,length:5},null,{track:'spring',start:9,length:10}]){
                    const card=document.createElement('article');feed.append(card);player.add(card,clip);
                  }
                }""")
                # First visit, no prior sound setting and no tap.
                page.wait_for_function("state()[0][0]==='rain'&&!state()[0][2]")
                self.assertIsNone(page.evaluate('soundPrefs.enabled'))
                self.assertEqual(page.evaluate('state()'),[['rain',3,False]])
                page.evaluate('scrollTo(0,700)')
                page.wait_for_function('state()[0][2]')
                page.evaluate('scrollTo(0,1400)')
                page.wait_for_function("state()[0][0]==='spring'&&!state()[0][2]")
                self.assertEqual(page.evaluate('state()'),[['spring',9,False]])
                page.locator('button').last.click()
                self.assertFalse(page.evaluate('soundPrefs.enabled'))
                page.evaluate('player.restore()')
                page.evaluate('scrollTo(0,0)')
                page.wait_for_function('scrollY===0')
                self.assertTrue(page.evaluate('state()[0][2]'))
                # A denied autoplay must leave a direct song action and no saved mute.
                page.evaluate("delete soundPrefs.enabled; window.blockAutoplay=true; player.restore()")
                page.wait_for_function("player.toggle.getAttribute('aria-pressed')==='false'")
                self.assertIsNone(page.evaluate('soundPrefs.enabled'))
                self.assertTrue(page.evaluate('state()[0][2]'))
                page.evaluate('window.blockAutoplay=false')
                clip_button=page.locator('button').first
                expect(clip_button).to_have_accessible_name('Window Rain · 재생')
                clip_button.click()
                expect(clip_button).to_have_accessible_name('Window Rain · 소리 끄기')
                self.assertEqual(page.evaluate('state()'),[['rain',3,False]])
                page.evaluate('player.clear()')
                # Changing the date discards the post before the browser sends its final timeupdate.
                page.evaluate('emitTimeUpdate()')
                self.assertIsNone(page.evaluate('state()[0][0]'))
                self.assertTrue(page.evaluate('state()[0][2]'))
                # Visible Apple posts stay closed until explicitly expanded.
                page.route('https://embed.music.apple.com/**',lambda route:route.fulfill(
                    content_type='text/html',body='<button onclick="this.textContent=\'Pause\'">Play</button>'))
                page.evaluate("""()=>{
                    const [song,silent]=document.querySelectorAll('article');
                    song.style.height='230px';
                    song.replaceChildren();silent.replaceChildren();
                    player.restore();scrollTo(0,0);
                    player.add(song,{track:'apple:12345678'});
                    player.add(silent,null);
                }""")
                disclosure=page.locator('article').first.locator('.journal-apple-toggle')
                expect(disclosure).to_have_attribute('aria-expanded','false')
                expect(page.locator('iframe')).to_have_count(0)
                disclosure.click()
                expect(disclosure).to_have_attribute('aria-expanded','true')
                expect(page.locator('iframe')).to_be_visible()
                self.assertTrue(page.evaluate('state()[0][2]'))
                page.evaluate('player.clear()')
                expect(page.locator('iframe')).to_have_count(0)
                # The native player also works when Studio audio is muted.
                page.evaluate("""()=>{
                    const [song,next]=document.querySelectorAll('article');
                    song.style.height='1200px';song.replaceChildren();next.replaceChildren();
                    soundPrefs.enabled=false;player.restore();
                    player.add(song,{track:'apple:12345678'});
                    player.add(next,{track:'rain'});scrollTo(0,0);
                }""")
                page.wait_for_function('player.toggle.hidden && player.volume.hidden')
                expect(disclosure).to_have_attribute('aria-expanded','false')
                expect(page.locator('iframe')).to_have_count(0)
                disclosure.click()
                expect(page.locator('iframe')).to_have_count(1)
                frame=page.frame_locator('iframe')
                play=frame.get_by_role('button',name='Play')
                pause=frame.get_by_role('button',name='Pause')
                play.click()
                page.evaluate("dispatchEvent(new Event('resize'))")
                expect(pause).to_be_visible()
                # The frame stays with the whole post and unloads when it scrolls away.
                page.evaluate('scrollTo(0,1000)')
                page.wait_for_function('scrollY===1000')
                page.evaluate('new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))')
                expect(pause).to_be_visible()
                page.evaluate('scrollTo(0,1210)')
                expect(page.locator('iframe')).to_have_count(0)
                self.assertFalse(page.evaluate('soundPrefs.enabled'))
                self.assertTrue(page.evaluate('state()[0][2]'))
                page.evaluate('scrollTo(0,0)')
                page.wait_for_function('player.toggle.hidden && scrollY===0')
                expect(disclosure).to_have_attribute('aria-expanded','false')
                expect(page.locator('iframe')).to_have_count(0)
                disclosure.click()
                play.click()
                expect(pause).to_be_visible()
                page.evaluate("document.dispatchEvent(new Event('studio:study-playback'))")
                expect(page.locator('iframe')).to_have_count(0)
                expect(disclosure).to_have_attribute('aria-expanded','false')
                page.evaluate('player.clear()')
                expect(page.locator('iframe')).to_have_count(0)
                # An unsupported ID must not create a player or displace the Studio clip.
                page.evaluate("""()=>{
                    const song=document.querySelector('article');
                    song.style.height='700px';
                    const count=song.childElementCount;
                    player.add(song,{track:'open:12345678-1234-4321-8765-123456789abc',start:12,length:10});
                    if(song.childElementCount!==count)throw Error('Unexpected music control');
                    player.add(song,{track:'usuan1100772',start:12,length:10});
                    document.body.prepend(player.toggle);
                    scrollTo(0,0);
                }""")
                page.get_by_role('button',name='음악 켜기',exact=True).click()
                page.wait_for_function("state()[0][0]==='usuan1100772'&&!state()[0][2]")
                self.assertEqual(page.evaluate('state()[0][1]'),12)
                credit=page.locator('.music-credit').last
                expect(credit).to_contain_text('CC BY 4.0')
                expect(credit).not_to_contain_text('Sneaky Snitch')
                expect(credit.get_by_role('link',name='Kevin MacLeod')).to_have_attribute(
                    'href','https://incompetech.com/music/royalty-free/mp3-royaltyfree/Sneaky%20Snitch.mp3')
                credit_link=credit.get_by_role('link',name='Kevin MacLeod').element_handle()
                page.evaluate("document.dispatchEvent(new Event('studio:study-playback'))")
                self.assertTrue(page.evaluate('state()[0][2]'))
                self.assertTrue(credit_link.evaluate('link=>link.isConnected'))
                expect(page.get_by_role('button',name='음악 켜기',exact=True)).to_be_visible()
                # An interruption silences playback without deleting the user's preference.
                page.evaluate("player.volume.value=75;player.volume.onchange();player.restore()")
                page.wait_for_function("!state()[0][2]")
                self.assertTrue(credit_link.evaluate('link=>link.isConnected'))
                self.assertEqual(page.evaluate('soundPrefs.volume'),75)
                page.get_by_role('button',name='음악 끄기',exact=True).click()
                page.evaluate('player.restore()')
                self.assertTrue(page.evaluate('state()[0][2]'))
                self.assertFalse(page.evaluate('soundPrefs.enabled'))
            finally:
                browser.close()

    def test_board_descriptions_stay_beside_page_titles(self):
        import re
        from studio_page import load_studio_page
        styles=''.join(re.findall(r'<style(?:\s[^>]*)?>[\s\S]*?</style>',load_studio_page()))
        boards=('daily-beatitudes','reviews','community-board')
        pages=''.join((ROOT/'frontend/pages'/f'{name}.html').read_text().replace('class="hidden"','',1) for name in boards)
        with sync_playwright() as pw, pw.chromium.launch(headless=True) as browser:
            page=browser.new_page()
            page.set_content(styles+'<main class="wrap">'+pages+'</main>')
            headings=page.locator('.community-page-heading')
            expect(headings).to_have_count(len(boards))
            for width in (320,390,844,1366):
                page.set_viewport_size(dict(width=width,height=800))
                for scale in ('100%','200%'):
                    page.evaluate("size=>document.documentElement.style.setProperty('font-size',size,'important')",scale)
                    errors=headings.evaluate_all("""rows=>rows.filter(row=>{
                        const title=row.querySelector('h1'),caption=row.querySelector('.community-intro');
                        const a=title.getBoundingClientRect(),b=caption.getBoundingClientRect();
                        return !a.width || !b.width || b.left<a.right+7 || a.top>=b.bottom || b.top>=a.bottom ||
                            [row,title,caption].some(e=>e.scrollWidth>e.clientWidth+1 || e.scrollHeight>e.clientHeight+1);
                    }).map(row=>row.textContent)""")
                    self.assertEqual(errors,[],(width,scale))

    def test_beatitudes_filter_controls_align(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width in (1000,768,390,375,320):
                    page=browser.new_page(viewport={'width':width,'height':800})
                    import re
                    source=(ROOT/'static/index.html').read_text(encoding='utf-8')
                    layers=re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source)
                    styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in layers)
                    feed=(ROOT/'frontend/pages/seven-beatitudes.html').read_text().replace('class="hidden" id="sevenBeatitudes"','id="sevenBeatitudes"',1)
                    page.set_content(styles+"""<main class="wrap"><section id="myLessons"><button id="studentReaderOpen">Reader</button></section>
                    """+feed+"""<section id="profile"><div class="booking-history-filters"><label>검색<input type="search"></label><label>날짜<input type="date"></label></div></section></main>""")
                    page.add_script_tag(content="""let local=false,student={id:'alice'},config={review:false},currentStudioView='sevenBeatitudes';
                    window.qaWho='teacher';const qaIdentity=()=>window.qaWho; window.blessingRoutes=[]; const view=(id,replace,options)=>window.blessingRoutes.push({id,options});
                    window.fetch=async()=>({ok:true,json:async()=>({items:[],has_more:false})});""")
                    transport=(ROOT/'frontend/js/booking-and-account.js').read_text()
                    page.add_script_tag(content=UI_CONTROLS + transport[transport.index('async function studioJsonRequest('):transport.index('function renderDur(')])
                    page.add_script_tag(content=(ROOT/'frontend/js/study-notices.js').read_text())
                    page.add_script_tag(content=(ROOT/'frontend/js/journal-tools.js').read_text())
                    page.add_script_tag(content=(ROOT/'frontend/js/journal-card.js').read_text())
                    page.add_script_tag(content=(ROOT/'frontend/js/journal-audio.js').read_text()+'\n'+(ROOT/'frontend/js/journal-music.js').read_text())
                    page.add_script_tag(content=study_layout_helpers())
                    page.add_script_tag(content=(ROOT/'frontend/js/compact-navigation.js').read_text())
                    page.add_script_tag(path=ROOT/'frontend/js/studio-browser.js')
                    page.add_script_tag(content=STUDIO_DATES+(ROOT/'frontend/js/studio-autosave.js').read_text()+'\n'+(ROOT/'frontend/js/shared-notifications.js').read_text()+'\n'+student_diary_source())
                    toolbar=page.locator('.beatitudes-filter-toolbar')
                    expect(toolbar).to_have_count(1)
                    date=toolbar.get_by_label('일기 날짜 검색')
                    reset=toolbar.get_by_role('button',name='전체 보기')
                    expect(page.locator('#sevenBeatitudesBoard').get_by_role('button',name='새로고침')).to_have_count(0)
                    expect(reset).to_be_hidden()
                    date.fill('2026-12-01')
                    expect(reset).to_be_visible()
                    for control in (date,reset):
                        self.assertAlmostEqual(control.bounding_box()['height'],44,delta=1)
                    for control in page.locator('.booking-history-filters input').all():
                        self.assertAlmostEqual(control.bounding_box()['height'],44,delta=1)
                    if width==1000:
                        self.assertAlmostEqual(date.bounding_box()['y'],reset.bounding_box()['y'],delta=1)
                    reset.click()
                    expect(reset).to_be_hidden()
                    expect(date).to_have_value('')
                    expect(page.get_by_text('아직 공유된 일기가 없어요.')).to_be_visible()
                    expect(toolbar.get_by_role('button',name='음악 켜기')).to_have_count(0)
                    page.evaluate("window.fetch=async()=>({ok:false,status:503,json:async()=>({error:'목록을 불러오지 못했습니다.'})})")
                    page.evaluate('window.studioSevenBeatitudes.load()')
                    expect(page.locator('#sevenBeatitudesStatus')).not_to_be_empty()
                    expect(page.get_by_role('button',name='다시 시도')).to_have_count(0)
                    # Members read the same board. An entry opened by itself hides the filters.
                    page.evaluate("()=>{window.paintAvatar=()=>{};window.englishDisplayName=window.studentAvatarName=()=>'Alice';window.student={};window.boardDate=String;qaWho='student:alice';return studioSevenBeatitudes.load()}")
                    # A member opens the date beside 목록 and 갤러리.
                    expect(date).to_be_hidden();page.get_by_role('button',name='날짜 검색',exact=True).click();expect(date).to_be_visible()
                    page.evaluate("studioSevenBeatitudes.openPost('mine')")
                    expect(page.get_by_role('button',name='전체 일기')).to_be_visible()
                    expect(date).to_be_hidden()
                    expect(reset).to_be_hidden()
                    # Real feed rendering exposes delete on the author's card only.
                    page.evaluate("""() => {
                        window.communityRows=[
                            {post_key:'mine',day:'2026-12-15',likes:2,liked:false,comments:0,card_design:{layout:'lined',mood:'happy'},corrected:'My public text',display_name:'Alice',can_delete:true,edit_entry_id:'2026-12-15~aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'},
                            {post_key:'theirs',day:'2026-12-15',corrected:'Other public text',display_name:'Bob',can_delete:false}
                        ];
                        window.communityDeletes=[];window.failCommunityDelete=true;
                        window.fetch=async (url,options)=>{
                            if(url.includes('/community/delete')){
                                const body=JSON.parse(options.body);
                                window.communityDeletes.push(body.post);
                                if(window.failCommunityDelete)return {ok:false,status:500,json:async()=>({error:'삭제 요청 실패'})};
                                window.communityRows=window.communityRows.filter(row=>row.post_key!==body.post);
                                return {ok:true,json:async()=>({ok:true})};
                            }
                            if(url.includes('/community/like')){
                                const {liked}=JSON.parse(options.body);
                                return {ok:true,json:async()=>({liked,likes:liked?3:2})};
                            }
                            if(url.includes('/comments')){
                                const data=options?.body?JSON.parse(options.body):null;
                                const comments=data?.action==='add'?[{id:'c1',display_name:'Alice',text:data.text,created:'2026-12-15T09:00:00+09:00'}]:[];
                                return {ok:true,json:async()=>({comments})};
                            }
                            return {ok:true,json:async()=>({items:window.communityRows,has_more:false})};
                        };
                    }""")
                    page.evaluate("window.studioSevenBeatitudes.load()")
                    cards=page.locator('#sevenBeatitudesFeed .diary-feed-post')
                    expect(cards).to_have_count(2)
                    mine=cards.filter(has_text='My public text')
                    other=cards.filter(has_text='Other public text')
                    menu=mine.get_by_role('button',name='게시글 더보기')
                    edit=mine.get_by_role('button',name='게시글 수정')
                    delete=mine.get_by_role('button',name='게시글 삭제')
                    expect(mine.locator('.journal-shared-text')).to_be_visible()
                    # One name per card, on the date's line, after the photo or its initial.
                    expect(mine.locator('.diary-feed-written')).to_have_text('Alice2026-12-15')
                    expect(mine.locator('.diary-feed-identity strong')).to_have_css('font-size','15px')
                    expect(mine.locator('.diary-feed-date')).to_have_css('font-size','13px')
                    # The mood has no box and sits on the name's line, just left of ⋮.
                    self.assertTrue(mine.evaluate('''e=>{
                        const mood=e.querySelector('.journal-mood-badge'),css=getComputedStyle(mood),mid=r=>(r.top+r.bottom)/2;
                        const [m,d,o]=[mood,e.querySelector('.diary-feed-date'),e.querySelector('.post-more')].map(x=>x.getBoundingClientRect());
                        return m.width>0&&css.backgroundColor==='rgba(0, 0, 0, 0)'&&css.borderTopWidth==='0px'&&
                            (innerWidth<=320||Math.abs(mid(m)-mid(d))<=2)&&m.right<=o.left+14;
                    }'''),width)
                    self.assertEqual(mine.evaluate('e=>[getComputedStyle(e).borderTopWidth,getComputedStyle(e).borderTopStyle,getComputedStyle(e).boxShadow]'),['0px','none','none'])
                    heading=mine.locator('.diary-feed-heading')
                    # One entry reads as a photo post: no box, and the title under the hearts.
                    expect(heading).to_have_css('background-color','rgba(0, 0, 0, 0)')
                    expect(mine.locator('.diary-feed-caption h3')).to_have_css('color','rgb(53, 88, 46)')
                    like=mine.get_by_role('button',name='좋아요 · 2',exact=True)
                    like.click()
                    liked=mine.get_by_role('button',name='좋아요 취소 · 3',exact=True)
                    expect(liked).to_have_attribute('aria-pressed','true')
                    liked.click()
                    expect(like).to_have_attribute('aria-pressed','false')
                    comments=page.get_by_role('dialog',name='댓글')
                    field=comments.get_by_role('textbox',name='댓글 남기기')
                    send=comments.get_by_role('button',name='등록',exact=True)
                    expect(comments).to_be_hidden()
                    mine.get_by_role('button',name='댓글',exact=True).click()
                    expect(field).to_be_visible()
                    field.fill('A lovely morning!')
                    send.click()
                    expect(comments.locator('.cmt-text')).to_have_text('A lovely morning!')
                    expect(field).to_have_value('')
                    comments.get_by_role('button',name='댓글 닫기').click()
                    expect(mine.get_by_role('button',name='댓글 1개',exact=True)).to_have_attribute('aria-expanded','false')
                    expect(menu).to_have_attribute('aria-expanded','false')
                    # Another member's entry offers a report, never editing or deletion.
                    expect(other.locator('.diary-feed-edit,.diary-feed-delete')).to_have_count(0)
                    expect(other.locator('.post-options-item')).to_have_text(['신고'])
                    expect(edit).to_be_hidden()
                    expect(delete).to_be_hidden()
                    self.assertGreaterEqual(menu.bounding_box()['width'],44)
                    self.assertGreaterEqual(menu.bounding_box()['height'],44)
                    title_y=mine.locator('h3').evaluate('el=>el.offsetTop')
                    menu.press('Enter')
                    expect(menu).to_have_attribute('aria-expanded','true')
                    expect(edit).to_be_focused()
                    expect(delete).to_be_visible()
                    self.assertGreaterEqual(edit.bounding_box()['height'],44)
                    self.assertGreaterEqual(delete.bounding_box()['height'],44)
                    self.assertEqual(mine.locator('h3').evaluate('el=>el.offsetTop'),title_y)
                    edit.press('ArrowDown')
                    expect(delete).to_be_focused()
                    delete.press('Escape')
                    expect(menu).to_be_focused()
                    expect(edit).to_be_hidden()
                    menu.click()
                    mine.locator('.diary-feed-date').click()
                    expect(menu).to_have_attribute('aria-expanded','false')
                    menu.click()
                    edit.click()
                    self.assertEqual(page.evaluate("window.blessingRoutes.at(-1)"),{'id':'studentJournalPage','options':{'journalPane':'community-entry:2026-12-15~aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa'}})
                    self.assertTrue(mine.evaluate("el=>el.scrollWidth<=el.clientWidth+1"))
                    expect(menu).to_have_attribute('aria-expanded','false')
                    menu.click()
                    page.once('dialog',lambda dialog:dialog.dismiss())
                    delete.click()
                    self.assertEqual(page.evaluate('window.communityDeletes'),[])
                    expect(menu).to_be_focused()
                    menu.click()
                    page.once('dialog',lambda dialog:dialog.accept())
                    delete.click()
                    expect(mine.locator('.community-delete-error')).to_have_text('삭제 요청 실패')
                    expect(mine.locator('.community-delete-error')).to_be_visible()
                    expect(cards.filter(has_text='Other public text').locator('.community-delete-error')).to_have_text('')
                    expect(cards).to_have_count(2)
                    menu.click()
                    expect(delete).to_be_enabled()
                    page.evaluate('window.failCommunityDelete=false')
                    page.once('dialog',lambda dialog:dialog.accept())
                    delete.click()
                    expect(cards).to_have_count(1)
                    expect(cards.first).to_contain_text('Other public text')
                    self.assertEqual(page.evaluate('window.communityDeletes'),['mine','mine'])
                    # Full-public images are shared from the post itself. Test doubles
                    # record files locally, without opening a real share destination.
                    page.evaluate("""async()=>{
                        const track='apple:12345678';
                        window.shareCalls=[];
                        Object.defineProperties(navigator,{
                          canShare:{configurable:true,value:({files})=>files.every(f=>f.type==='image/jpeg')},
                          share:{configurable:true,value:async data=>{shareCalls.push(data)}}
                        });
                        window.communityRows=[{...communityRows[0],visibility:'public',can_delete:true,edit_entry_id:'entry',
                            topic_title:'A quiet morning',corrected:'The first morning of winter. '.repeat(40),
                            original:'PRIVATE ENTRY',music:{track},card_design:{layout:'lined',font:'serif'},
                            image_url:'data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw=='}];
                        await studioSevenBeatitudes.load();
                    }""")
                    options=cards.get_by_role('button',name='게시글 더보기')
                    options.click()
                    share=cards.locator('.diary-feed-share')
                    preview=page.locator('dialog.journal-share')
                    send=preview.get_by_role('button',name='Instagram에 공유')
                    expect(share).to_be_visible()
                    self.assertEqual(cards.locator('.post-options button').all_text_contents(),['수정','Instagram에 공유','삭제'])
                    if width==375:
                        share.click()
                        # Nothing leaves before the writer has seen the pictures.
                        expect(send).to_be_focused()
                        self.assertEqual(page.evaluate('shareCalls.length'),0)
                        send.click()
                        page.wait_for_function('shareCalls.length===1')
                        expect(preview).to_have_count(0)
                        self.assertTrue(page.evaluate("""async()=>{
                            const message=shareCalls[0];
                            if(Object.keys(message).join()!=='files'||message.files.length<2)return false;
                            for(const file of message.files){
                                const image=await createImageBitmap(file);
                                const valid=image.width===1080&&image.height===1350&&file.type==='image/jpeg';
                                image.close();if(!valid)return false;
                            }
                            return true;
                        }"""))
                        expect(options).to_have_attribute('aria-expanded','false')
                        page.evaluate("""()=>window.StudioNativeBridge={canSharePost:()=>true,
                            sharePost:async images=>{window.nativeImages=images;return 'opened'}}""")
                        options.click()
                        share.click()
                        send.click()
                        page.wait_for_function('window.nativeImages')
                        self.assertTrue(page.evaluate("nativeImages.length===shareCalls[0].files.length&&nativeImages.every(s=>s.startsWith('/9j/'))"))
                        self.assertEqual(page.evaluate('shareCalls.length'),1)
                        page.evaluate('delete window.StudioNativeBridge')
                    else:
                        page.keyboard.press('Escape')
                    page.evaluate("""async()=>{
                        Object.assign(communityRows[0],{can_delete:false,edit_entry_id:null});
                        await studioSevenBeatitudes.load();
                    }""")
                    options.click()
                    expect(share).to_be_visible()
                    expect(cards.locator('.diary-feed-delete,.diary-feed-edit')).to_have_count(0)
                    page.evaluate("""async()=>{
                        window.communityRows=[{post_key:'member',visibility:'member_only',day:'2026-12-15',
                            corrected:'Members only',display_name:'Jamie',can_delete:true,edit_entry_id:'entry'}];
                        await studioSevenBeatitudes.load();
                    }""")
                    expect(cards.locator('.diary-feed-share')).to_have_count(0)
                    # The order of a photo feed: the writer and date, the page from edge to edge, then
                    # hearts, comments and the song in one row, and the title under them.
                    def check_music_position(button):
                        shape=button.evaluate("""el=>{
                            const post=el.closest('article'),box=s=>post.querySelector(s)?.getBoundingClientRect();
                            const card=post.getBoundingClientRect(),head=box('.diary-feed-heading'),body=box('.diary-feed-body');
                            const options=box('.post-more'),glyph=box('.post-more .studio-more-icon'),text=box('.journal-shared-text');
                            const music=el.getBoundingClientRect(),reactions=box('.diary-feed-reactions'),title=box('.diary-feed-caption h3');
                            return {head:Math.abs(head.bottom-body.top)<=1,page:Math.abs(text.left-card.left)<=1&&Math.abs(text.width-card.width)<=1,
                                options:!options||glyph.width===18&&options.width>=44&&options.height>=44&&options.right<=card.right,
                                size:music.height>=44&&music.width>=44,row:reactions.top>=text.bottom-1&&music.top>=reactions.top-1&&music.bottom<=reactions.bottom+1,
                                title:title.top>=reactions.bottom-1&&title.bottom<=card.bottom+1,inside:music.left>=card.left&&music.right<=card.right+1,
                                text:post.querySelector('.journal-shared-text').textContent===communityRows[0].corrected,
                                fits:el.scrollWidth<=el.clientWidth+1&&post.scrollWidth<=post.clientWidth+1};
                        }""")
                        self.assertTrue(all(shape.values()),(width,shape))
                    page.route('https://embed.music.apple.com/**',lambda route:route.fulfill(
                        content_type='text/html',body='<button>Play</button>'))
                    page.evaluate("""async()=>{
                        const track='apple:12345678';
                        window.communityRows=[{...communityRows[0],visibility:'member_only',can_delete:true,edit_entry_id:'entry',
                            music:{track},topic_title:'A quiet morning',corrected:'A peaceful morning. I am grateful for the little things in life, and hope to make today a good day.'}];
                        window.fetch=async url=>({ok:true,json:async()=>({comments:[],has_more:false,
                            items:url.includes('/music?')?[{track,title:'Misty',artist:'Ella Fitzgerald'}]:communityRows})});
                        await studioSevenBeatitudes.load();
                    }""")
                    row=cards.locator('.feed-music')
                    frame=cards.locator('.journal-apple-player iframe')
                    actions=cards.locator('.diary-feed-actions')
                    disclosure=cards.locator('.journal-apple-toggle')
                    def check_apple_position():
                        expect(disclosure).to_have_attribute('aria-expanded','false')
                        expect(frame).to_have_count(0)
                        check_music_position(disclosure)
                        disclosure.click()
                        expect(disclosure).to_have_attribute('aria-expanded','true')
                        expect(frame).to_have_count(1)
                        expect(frame).to_be_visible()
                        expect(row).to_have_count(0)
                        expect(cards.locator('[popover]')).to_have_count(0)
                        expect(cards.frame_locator('iframe').get_by_role('button',name='Play')).to_be_visible()
                        self.assertEqual(frame.get_attribute('height'),'175')
                        # Below the hearts the player keeps its full size at every width.
                        self.assertAlmostEqual(frame.bounding_box()['width'],152,delta=1)
                        self.assertAlmostEqual(frame.bounding_box()['height'],83,delta=1)
                        check_music_position(disclosure)
                        self.assertLessEqual(frame.bounding_box()['x']+frame.bounding_box()['width'], cards.locator('.diary-feed-body').bounding_box()['x']+cards.locator('.diary-feed-body').bounding_box()['width']+1)
                    expect(actions).to_be_visible()
                    expect(disclosure).to_have_text('Misty')
                    preview=os.environ.get('STUDIO_SCREENSHOTS')
                    if width==390 and preview:
                        Path(preview).mkdir(parents=True,exist_ok=True)
                        cards.screenshot(path=str(Path(preview)/'favbread-closed.png'),animations='disabled')
                    check_apple_position()
                    if width==390 and preview:
                        cards.screenshot(path=str(Path(preview)/'favbread-expanded.png'),animations='disabled')
                    expect(frame).to_have_attribute('title','Apple Music · Misty · Ella Fitzgerald')
                    # The menu is still clickable beside a cross-origin embed.
                    options.click()
                    expect(cards.locator('.diary-feed-edit')).to_be_focused()
                    expect(cards.locator('.post-options')).to_be_in_viewport()
                    page.keyboard.press('Escape')
                    expect(options).to_be_focused()
                    expect(frame).to_be_visible()
                    self.assertTrue(cards.locator('h3').evaluate("""el=>{
                        const text=document.createRange();text.selectNodeContents(el);
                        const lines=text.getClientRects();
                        return lines.length===1 || (el.clientWidth<330 && lines.length===2);
                    }"""),width)
                    if width==320:
                        # An enlarged post title wraps without covering the Apple player.
                        page.evaluate("""async()=>{
                            document.documentElement.style.setProperty('font-size','200%','important');
                            const track='apple:87654321';
                            communityRows[0].music={track};
                            communityRows[0].topic_title='A quiet morning with a long title';
                            window.fetch=async url=>({ok:true,json:async()=>({comments:[],has_more:false,
                                items:url.includes('/music?')?[{track,title:'A Very Long Song Title '.repeat(5),
                                artist:'Example Orchestra'}]:communityRows})});
                            await studioSevenBeatitudes.load();
                        }""")
                        expect(disclosure).to_have_text(re.compile('A Very Long Song Title '))
                        check_apple_position()
                        expect(frame).to_have_attribute('title',re.compile('A Very Long Song Title .*Example Orchestra'))
                    # On another member's entry only the report remains, and the disclosure stays aligned.
                    page.evaluate("""async()=>{
                        document.documentElement.style.removeProperty('font-size');
                        communityRows[0].can_delete=false;
                        await studioSevenBeatitudes.load();
                    }""")
                    expect(cards.locator('.post-options-item')).to_have_text(['신고'])
                    check_apple_position()
                    page.mouse.click(2,2)
                    expect(frame).to_be_visible()
                    disclosure.click()
                    expect(cards.locator('.journal-apple-mini iframe')).to_have_count(1)
                    # Keep the journal title separate from the playback action and the owner's controls.
                    page.evaluate("""async()=>{
                        document.documentElement.style.removeProperty('font-size');
                        HTMLMediaElement.prototype.play=()=>Promise.reject(new DOMException('Blocked','NotAllowedError'));
                        communityRows[0].visibility='public';communityRows[0].can_delete=true;communityRows[0].topic_title='Morning';
                        communityRows[0].music={track:'lasttram'};
                        communityRows[0].search_path='/public/journal/'+'a'.repeat(64);
                        await studioSevenBeatitudes.load();
                    }""")
                    expect(row).to_have_accessible_name('Last Tram · 재생')
                    title=cards.get_by_role('heading',name='Morning',exact=True)
                    expect(title.get_by_role('link')).to_have_count(1)
                    expect(title).to_have_css('font-size','18px')
                    expect(title.get_by_role('link')).to_have_css('font-size','18px')
                    expect(title.get_by_role('link')).to_have_css('color','rgb(53, 88, 46)')
                    self.assertIn('none',title.get_by_role('link').evaluate('e=>getComputedStyle(e).textDecoration'))
                    expect(title.get_by_role('link')).to_have_css('font-weight','400')
                    self.assertGreaterEqual(cards.locator('.journal-shared-text p').first.evaluate('e=>parseFloat(getComputedStyle(e).fontSize)'),18)
                    expect(row.locator('span').first).to_have_css('font-size','14px')
                    expect(row).to_have_css('font-weight','400')
                    self.assertTrue(row.evaluate("""button=>{
                        const box=button.getBoundingClientRect(),mid=r=>r.top+r.height/2;
                        const [name,icon]=Array.from(button.children,item=>item.getBoundingClientRect());
                        const triangle=getComputedStyle(button.lastElementChild,'::before');
                        return icon.right<=name.left && Math.abs(mid(name)-mid(icon))<1 && icon.width===10 && icon.height===10 &&
                            triangle.borderInlineStartWidth==='8px' && triangle.borderBlockStartWidth==='5px' &&
                            triangle.borderBlockEndWidth==='5px' && box.height>=44 && box.height<=48 && box.width>=44 &&
                            getComputedStyle(button).backgroundColor==='rgba(0, 0, 0, 0)' &&
                            triangle.content!=='none' && button.scrollWidth<=button.clientWidth+1;
                    }"""),width)
                    check_music_position(row)
                    if width==375:
                        page.evaluate("""async()=>{
                            communityRows[0].topic_title='A quiet walk on the last morning of winter, just before the first train arrived';
                            communityRows[0].corrected='I woke up before my alarm today. For once, I had time to sit by the window. '.repeat(24);
                            await studioSevenBeatitudes.load();
                        }""")
                        check_music_position(row)
                        folded=cards.locator('.journal-pages')
                        leaf=lambda:20*cards.locator('.journal-pages-track').evaluate('e=>parseFloat(getComputedStyle(e).lineHeight)')
                        # Folding follows the first layout, a frame after the entry arrives.
                        expect(cards.locator('.journal-folded')).to_have_count(1)
                        self.assertAlmostEqual(folded.bounding_box()['height'],leaf(),delta=2)
                        # A long title wraps instead of being cut off.
                        self.assertTrue(cards.locator('.diary-feed-caption h3').evaluate('''e=>{
                            const css=getComputedStyle(e);
                            return css.whiteSpace==='normal'&&e.scrollWidth<=e.clientWidth+1&&e.clientHeight>parseFloat(css.lineHeight)+1;
                        }'''))

                        toggle=cards.locator('.journal-unfold')
                        expect(toggle).to_have_text('')
                        expect(toggle).to_have_attribute('aria-label','펼치기')
                        self.assertEqual(toggle.evaluate("e=>{const s=getComputedStyle(e),i=getComputedStyle(e,'::after');return [s.borderTopWidth,s.boxShadow,s.textDecorationLine,i.width,i.height]}"),['0px','none','none','18px','18px'])
                        toggle.click()
                        expect(toggle).to_have_attribute('aria-label','접기')
                        self.assertGreater(folded.bounding_box()['height'],leaf()*1.05)
                        toggle.click()
                        # A long entry folds the same way in both views.
                        modes=page.locator('#sevenBeatitudes .journal-feed-tools .journal-modes')
                        # Folding follows the first layout, a frame after the entry arrives.
                        expect(cards.locator('.journal-folded')).to_have_count(1)
                        self.assertAlmostEqual(folded.bounding_box()['height'],leaf(),delta=2)
                        page.evaluate("()=>{qaWho='student:alice';studioSevenBeatitudes.openPost('mine')}")
                        expect(modes).to_be_hidden()
                        expect(folded).to_be_visible()
                        check_music_position(row)
                        # A photo at the fold is never cut.
                        page.evaluate("""async()=>{
                            const canvas=document.createElement('canvas');canvas.width=400;canvas.height=300;
                            communityRows[0].image_url=canvas.toDataURL();communityRows[0].image_position=0;
                            await studioSevenBeatitudes.load();
                        }""")
                        expect(toggle).to_be_visible()
                        self.assertTrue(cards.locator('.journal-shared-text img').evaluate("e=>e.getBoundingClientRect().bottom<=e.closest('.journal-pages').getBoundingClientRect().bottom+1"))
                        page.evaluate("communityRows[0].corrected='Members only';delete communityRows[0].image_url")
                    # Enlarged linked titles wrap below the author without overlapping.
                    page.evaluate("""async()=>{
                        document.documentElement.style.setProperty('font-size','200%','important');
                        communityRows[0].topic_title='A quiet morning by the window on the last day of winter';
                        communityRows[0].music={track:'starlit'};
                        await studioSevenBeatitudes.load();
                    }""")
                    expect(row).to_have_text('Starlit Courtyard')
                    expect(cards.locator('.diary-feed-caption h3')).to_have_css('font-size','36px')
                    self.assertGreaterEqual(cards.locator('.journal-shared-text p').first.evaluate('e=>parseFloat(getComputedStyle(e).fontSize)'),36)
                    expect(row).to_have_accessible_name('Starlit Courtyard · 재생')
                    check_music_position(row)
                    self.assertTrue(cards.locator('h3').evaluate("el=>el.scrollWidth<=el.clientWidth+1"),width)
                    self.assertTrue(cards.evaluate("el=>el.scrollWidth<=el.clientWidth+1"),width)
                    page.evaluate("()=>{HTMLMediaElement.prototype.play=()=>Promise.reject(new DOMException('Bad file','NotSupportedError'))}")
                    row.press('Enter')
                    expect(row).to_have_accessible_name('Starlit Courtyard · 재생 실패')
                    expect(row.locator('span').last).to_have_text('재생 실패')
                    # Studio credits stay below the song control, separate from the play action.
                    page.evaluate("""async()=>{
                        document.documentElement.style.removeProperty('font-size');
                        HTMLMediaElement.prototype.play=()=>Promise.resolve();
                        const track='usuan1100772';
                        communityRows[0]={...communityRows[0],topic_title:'Morning',search_path:null,
                            visibility:'member_only',can_delete:false,music:{track}};
                        window.fetch=async url=>({ok:true,json:async()=>({comments:[],has_more:false,
                            items:communityRows})});
                        await studioSevenBeatitudes.load();
                    }""")
                    expect(row).to_have_text('Sneaky Snitch')
                    expect(title).to_have_css('font-size','18px')
                    credit=cards.locator('.music-credit')
                    expect(credit.get_by_role('link',name='Kevin MacLeod')).to_be_visible()
                    box=row.bounding_box()
                    check_music_position(row)
                    self.assertGreaterEqual(credit.bounding_box()['y'],box['y']+box['height']-1)
                    self.assertTrue(cards.evaluate("el=>el.scrollWidth<=el.clientWidth+1"),width)
                    # Showing the volume slider must not move the song out from under the pointer.
                    if row.get_attribute('aria-pressed')=='true':
                        row.click()
                    # The speaker and the volume stand beside the feed's name. Phones have their own volume keys.
                    tools=page.locator('#sevenBeatitudes .journal-feed-tools')
                    slider=tools.get_by_role('slider',name='게시판 음악 음량')
                    expect(slider).to_be_hidden()
                    row.scroll_into_view_if_needed()
                    y=row.bounding_box()['y']
                    height=tools.bounding_box()['height']
                    row.click()
                    expect(row).to_have_attribute('aria-pressed','true')
                    if width<1040:expect(slider).to_be_hidden()
                    else:self.assertGreaterEqual(slider.bounding_box()['width'],60,width)
                    self.assertAlmostEqual(tools.bounding_box()['height'],height,delta=1,msg=width)
                    self.assertAlmostEqual(row.bounding_box()['y'],y,delta=1,msg=width)
                    row.click()
                    expect(slider).to_be_hidden()
                    self.assertAlmostEqual(row.bounding_box()['y'],y,delta=1,msg=width)
                    page.close()
            finally:
                browser.close()

    def test_unavailable_azure_uses_device_without_sending_diary(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<select id="voice"><option value="azure:female2">Azure</option></select><input id="speed" value="1"><input id="volume" value="80"><p id="status"></p>')
                learning=learning_tools_source()
                code=learning[learning.index('const studyPlaybackRateMemory='):learning.index('function speechControlIcon(')]
                page.add_script_tag(content="""
                  let student={id:'alice'},config={},heard=[],requests=[];
                  function qaIdentity(){return 'student:alice'}
                  function defaultReadingVoice(){return 'azure:female2'}
                  function createPracticeSpeech(){return {start(t){heard.push(t)},stop(){},state:'idle'}}
                  async function learningApi(path){requests.push(path);return {enabled:false}}
                  function azureReadingConsent(){throw Error('Should not ask for Azure consent')}
                  function requestTimedAzureAudio(){throw Error('Should not send text')}
                """+code)
                result=page.evaluate("""async()=>{const player=createSelectableSpeech({allowDeviceFallback:true,onState(){},onWord(){}},document.querySelector('#voice'),document.querySelector('#speed'),document.querySelector('#volume'),document.querySelector('#status'));await player.start('Private diary');return {heard,requests,voice:document.querySelector('#voice').value}}""")
                self.assertEqual(result,{'heard':['Private diary'],'requests':['tts'],'voice':'azure:female2'})
            finally:
                browser.close()

    def test_azure_reader_prefetches_next_page_without_reissuing_request(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<select id="voice"><option value="azure:ava">Azure</option></select><input id="speed" value="1"><input id="volume" value="80"><p id="status"></p>')
                learning=learning_tools_source()
                code=learning[learning.index('const studyPlaybackRateMemory='):learning.index('function speechControlIcon(')]
                page.add_script_tag(content=(ROOT/'frontend/js/speech-engine.js').read_text()+"""
                  let student={id:'alice'},config={},requests=[],clips=[],plays=[],owner='student:alice',following='Second page.';
                  function qaIdentity(){return owner}
                  function createPracticeSpeech(){return {stop(){},get state(){return 'idle'}}}
                  async function azureReadingConsent(){return true}
                  function naturalSpeechSlices(t,...limits){return t==='First page. Tail.'?[{text:'First page.',start:0},{text:'Tail.',start:12}]:StudioSpeechEngine.naturalSpeechSlices(t,...limits)}
                  async function requestTimedAzureAudio(t,v){requests.push([t,v]);return new Promise(resolve=>setTimeout(()=>resolve({blob:new Blob([t]),words:[{offset:0,time:0},{offset:6,time:3}]}),100))}
                  window.Audio=class{constructor(){this.duration=60;this.currentTime=0;this.paused=true;clips.push(this)}play(){this.paused=false;plays.push(clips.indexOf(this));return Promise.resolve()}pause(){this.paused=true}removeAttribute(){}}
                """+code)
                page.evaluate("""async()=>{window.player=createSelectableSpeech({prefetchAzure:true,nextPageText:()=>following,onState(){},onWord(){},onComplete:buffer=>{const text=following;following='';player.start(text,buffer)}},document.querySelector('#voice'),document.querySelector('#speed'),document.querySelector('#volume'),document.querySelector('#status'));await player.start('First page. Tail.')}""")
                page.wait_for_function('plays.length===1')
                self.assertTrue(page.evaluate('player.seekText(6)'))
                self.assertEqual(page.evaluate('clips[0].currentTime'),3)
                self.assertFalse(page.evaluate('player.seekText(7)'))
                self.assertEqual(page.evaluate('requests.length'),1)
                page.evaluate("clips[0].currentTime=10;clips[0].ontimeupdate();")
                self.assertEqual(page.evaluate('requests.length'),1)
                page.evaluate("clips[0].currentTime=28;clips[0].ontimeupdate();clips[0].ontimeupdate()")
                page.wait_for_function('requests.length===2')
                self.assertEqual(page.evaluate('requests.at(-1)'),['Tail.','ava'])
                page.wait_for_timeout(150)
                page.evaluate("clips[0].currentTime=40;clips[0].ontimeupdate();clips[0].ontimeupdate()")
                page.wait_for_function('requests.length===3')
                page.wait_for_timeout(180)
                page.evaluate("clips[0].onended()")
                page.wait_for_function('plays.length===2')
                self.assertEqual(page.evaluate('clips[1].currentTime'),0)
                page.evaluate("clips[1].onended()")
                page.wait_for_function('plays.length===3')
                self.assertEqual(page.evaluate('clips[2].currentTime'),0)
                self.assertEqual(page.evaluate('requests'),[['First page.','ava'],['Tail.','ava'],['Second page.','ava']])
                self.assertEqual(page.evaluate('player.state'),'playing')
                page.evaluate('player.stop()')
                self.assertEqual(page.evaluate('player.state'),'idle')
                page.evaluate("requests=[];player.start('Word '.repeat(150),null,{quickStart:true})")
                page.wait_for_function('requests.length===1')
                self.assertLessEqual(page.evaluate('requests[0][0].length'),320)
                self.assertGreater(page.evaluate('requests[0][0].length'),0)
                page.evaluate('player.stop()')
            finally:
                browser.close()

    def test_reader_provider_failure_falls_back_without_losing_text(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<select id="voice"><option value="azure:female2">Azure</option></select><input id="speed" value="1"><input id="volume" value="80"><p id="status"></p>')
                learning=learning_tools_source()
                code=learning[learning.index('const studyPlaybackRateMemory='):learning.index('function speechControlIcon(')]
                page.add_script_tag(content="""
                  let student={id:'alice'},config={},heard=[],requests=[],positions=[];
                  function qaIdentity(){return 'student:alice'}
                  function defaultReadingVoice(){return 'azure:female2'}
                  function createPracticeSpeech(opts){let state='idle';return {start(t){heard.push(t);state='playing';opts.onWord(0)},stop(){state='idle'},pause(){state='paused'},get state(){return state}}}
                  async function learningApi(){return {enabled:true}}
                  async function azureReadingConsent(){return true}
                  function naturalSpeechSlices(t){return [{text:'First',start:0},{text:'Second',start:8}]}
                  async function requestTimedAzureAudio(t){requests.push(t);if(t==='Second')throw Error('provider failure');return {blob:new Blob(['audio']),words:[]}}
                  window.Audio=class{play(){queueMicrotask(()=>this.onended?.());return Promise.resolve()}pause(){}removeAttribute(){}get paused(){return true}}
                """+code)
                page.evaluate("""async()=>{window.player=createSelectableSpeech({allowDeviceFallback:true,onState(){},onWord(p){positions.push(p)}},document.querySelector('#voice'),document.querySelector('#speed'),document.querySelector('#volume'),document.querySelector('#status'));await player.start('First   Second')}""")
                page.wait_for_function("heard.length===1")
                self.assertEqual(page.evaluate('heard'),['Second'])
                self.assertEqual(page.evaluate('requests'),['First','Second'])
                self.assertEqual(page.evaluate('positions.at(-1)'),8)
                self.assertEqual(page.evaluate('player.state'),'playing')
            finally:
                browser.close()

    def test_natural_browser_voice_filter_and_google_preference(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<select id="voice"></select>')
                learning=learning_tools_source()
                code=learning[learning.index('const AZURE_ENGLISH_VOICES='):learning.index('function createProfileVoiceSettings(')]
                page.add_script_tag(content="""
                    let student={speech_voice:'device:google'},admin=false,config={};
                    function make(tag,cls='',text=''){const e=document.createElement(tag);e.textContent=text;return e}
                    const testVoices=[
                        {name:'Microsoft David Desktop',lang:'en-US',voiceURI:'david'},
                        {name:'Microsoft Zira Desktop',lang:'en-US',voiceURI:'zira'},
                        {name:'Microsoft Jenny Online (Natural)',lang:'en-US',voiceURI:'jenny'},
                        {name:'Google UK English Female',lang:'en-GB',voiceURI:'google-uk'},
                        {name:'Google US English',lang:'en-US',voiceURI:'google-us'}
                    ];
                    Object.defineProperty(window.speechSynthesis,'getVoices',{value:()=>testVoices});
                """+code)
                result=page.evaluate("""()=>{const el=document.querySelector('#voice');fillStudyVoices(el);return {choice:el.value,actual:preferredDeviceVoice(el.value).voiceURI,values:[...el.options].map(o=>o.value),microsoft:preferredDeviceVoice('device:microsoft').voiceURI}}""")
                self.assertEqual(result['choice'],'device:google')
                self.assertEqual(result['actual'],'google-us')
                self.assertIn('device:microsoft',result['values'])
                self.assertEqual(page.evaluate("()=>{testVoices.pop();return preferredDeviceVoice('device:google').voiceURI}"),'google-uk')
                self.assertEqual(page.evaluate("()=>{admin=true;student=null;teacherSpeechVoice='device:microsoft';return defaultReadingVoice()}"),'device:microsoft')
                self.assertEqual(page.evaluate("()=>{teacherSpeechVoice='';return defaultReadingVoice()}"),'azure:female2')
                self.assertEqual(page.evaluate("()=>{admin=false;student={};return defaultReadingVoice()}"),'azure:female2')
                self.assertEqual(page.evaluate("()=>{student.speech_voice='device:google';return defaultReadingVoice()}"),'device:google')
                self.assertEqual(result['microsoft'],'jenny')
                self.assertIn('jenny',result['values'])
                self.assertNotIn('david',result['values'])
                self.assertNotIn('zira',result['values'])
            finally:
                browser.close()

    def test_browser_voice_without_boundaries_highlights_and_stops(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                code=(ROOT/'frontend/js/speech-engine.js').read_text(encoding='utf-8')
                page.add_script_tag(content=code)
                page.evaluate("""()=>{window.positions=[];window.utterance=null;window.player=StudioSpeechEngine.createPracticeSpeech({synth:{cancel(){},speak(u){window.utterance=u;u.onstart()}},createUtterance:text=>({text,rate:2}),configure(){},onState(){},onError(){},onWord:p=>positions.push(p)});player.start('One two three')}""")
                page.wait_for_function("positions.includes(4)")
                page.evaluate("player.stop()")
                self.assertIsNone(page.evaluate('positions.at(-1)'))
                page.wait_for_timeout(500)
                self.assertIsNone(page.evaluate('positions.at(-1)'))
            finally:
                browser.close()

    def test_shared_azure_request_contract_and_timed_audio(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                learning=learning_tools_source()
                code=learning[learning.index('const voiceUnavailable='):learning.index('function azureReadingConsent(')]
                page.add_script_tag(content="""
                    window.requests=[];
                    window.fetch=async (url,options)=>{
                        const body=JSON.parse(options.body);
                        requests.push({url,headers:options.headers,body});
                        if(body.text==='error')return {ok:false,json:async()=>({error:'Provider unavailable'})};
                        return {ok:true,blob:async()=>new Blob(['test']),json:async()=>({audio:btoa('test'),mime:'audio/wav',words:[{time:1,offset:2},{time:0,offset:0},{time:3,offset:999}]})};
                    };
                """+code)
                result=page.evaluate("""async ()=>{
                    const audio=await requestAzureAudio('Hello','jenny');
                    const timed=await requestTimedAzureAudio('Hello','jenny');
                    let error='';try{await requestAzureAudio('error','jenny')}catch(e){error=e.message}
                    return {size:audio.size,words:timed.words,requests,error};
                }""")
                self.assertEqual(result['size'],4)
                self.assertEqual([word['offset'] for word in result['words']],[0,2])
                self.assertEqual(result['requests'][0]['url'],'/api/studio/tts')
                self.assertEqual(result['requests'][0]['headers']['X-Booking-Request'],'1')
                self.assertTrue(result['requests'][0]['body']['consent'])
                self.assertNotIn('word_timing',result['requests'][0]['body'])
                self.assertTrue(result['requests'][1]['body']['word_timing'])
                self.assertEqual(result['error'],'Provider unavailable')
            finally:
                browser.close()

    def test_diary_seek_control(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<div id="toolbar"></div>')
                learning=learning_tools_source()
                page.add_script_tag(content=UI_CONTROLS + "let sought=null;")
                page.add_script_tag(content=learning[learning.index('const studyPlaybackRateMemory='):learning.index('function createSelectableSpeech(')])
                page.evaluate("window.seekControl=diarySeekControl(document.querySelector('#toolbar'));window.skips=[];seekControl.bind({state:'playing',seek(n){sought=n},skip(n){skips.push(n)}})")
                page.get_by_role('button',name='10초 뒤로').click()
                page.get_by_role('button',name='10초 앞으로').click()
                self.assertEqual(page.evaluate('skips'),[-10,10])
                slider=page.get_by_role('slider',name='재생 위치')
                expect(slider).to_be_disabled()
                page.evaluate("seekControl.update(3,20)")
                expect(slider).to_be_enabled()
                expect(page.get_by_text('0:03 / 0:20')).to_be_visible()
                slider.evaluate("(el)=>{el.value=12;el.dispatchEvent(new Event('input'))}")
                self.assertEqual(page.evaluate('sought'),12)
                page.evaluate("seekControl.update(0,0)")
                expect(slider).to_be_disabled()
            finally:
                browser.close()

    def test_journal_preserves_old_design_fields_and_can_clear_legacy_mood(self):
        with sync_playwright() as pw, pw.chromium.launch(headless=True) as browser:
            page=browser.new_page(viewport={'width':320,'height':700})
            page.set_content('<main id="studentJournalPage"></main>')
            for name in ('ui-controls','journal-tools','journal-audio','journal-music','journal-card'):
                page.add_script_tag(content=(ROOT/('frontend/js/'+name+'.js')).read_text())
            page.add_script_tag(content=journal_dropdown_script())
            page.evaluate("""() => {
              const node=(tag,text='',cls='')=>{const el=document.createElement(tag);el.textContent=text;el.className=cls;return el};
              const b=(text,fn,cls='secondary')=>{const button=node('button',text,cls);button.onclick=fn;return button};
              const picker=journalDecorationPicker(node,()=>{});
              const initial={layout:'lined',ratio:'portrait',font:'monospace',photo:'fill',align:'right',x:0,y:70,zoom:105,mood:'rainy'};
              window.decor=journalDecorations({node,b,picker,initial,readText:()=>'',changed:()=>decor.refresh(),active:()=>true});
              document.querySelector('main').append(decor.mood,decor.toggle);
            }""")
            self.assertFalse(page.evaluate('decor.dirty'))
            page.get_by_role('button',name='Mood · Rainy').click()
            page.get_by_role('button',name='Rainy',exact=True).click()
            self.assertTrue(page.evaluate('decor.dirty'))
            page.get_by_role('button',name='다꾸').click()
            page.get_by_role('button',name='들꽃').click()
            self.assertEqual(page.evaluate('decor.design()'),dict(layout='wildflower',ratio='portrait',font='monospace',photo='fill',align='right',x=0,y=70,zoom=105))

    def test_gallery_uses_original_rich_fragments_and_stored_photo_order(self):
        with sync_playwright() as pw, pw.chromium.launch(headless=True) as browser:
            page=browser.new_page()
            rich=(ROOT/'frontend/js/rich-text.js').read_text()
            page.add_script_tag(content=(ROOT/'frontend/js/journal-placement.js').read_text())
            page.add_script_tag(content=rich[rich.index('const richFonts='):rich.index('function renderRich(')])
            page.add_script_tag(content=(ROOT/'frontend/js/journal-tools.js').read_text())
            page.evaluate(r"""()=>{
                const node=(tag,text='',cls='')=>{
                    const el=document.createElement(tag);el.className=cls;el.textContent=text;return el;
                };
                const photo='data:image/gif;base64,R0lGODlhAQABAIAAAAAAAP///ywAAAAAAQABAAACAUwAOw==';
                const add=data=>document.body.append(journalOriginal(node,{corrected:'Edited',...data}));
                add({original:'Hello\nWorld',image_url:photo,image_position:1,
                    rich:['<b>Hello</b><script>0</script>','<span style="color:rgb(20, 30, 40)"><i>World</i></span>']});
                add({original:'Morning',image_url:photo,image_position:0,rich:['','<u>Morning</u>']});
                add({original:'Plain <b>text</b>'});
            }""")
            rows=page.locator('.journal-original')
            expect(rows).to_have_count(3)
            expect(rows.first.locator('b')).to_have_text('Hello')
            expect(rows.first.locator('i')).to_have_css('color','rgb(20, 30, 40)')
            expect(rows.first.locator('script,canvas')).to_have_count(0)
            expect(rows.first.locator('.journal-original-part + img + .journal-original-part')).to_have_text('World')
            expect(rows.nth(1).locator('img + .journal-original-part u')).to_have_text('Morning')
            expect(rows.last).to_have_text('Plain <b>text</b>')
            expect(rows.last.locator('b')).to_have_count(0)
            expect(page.get_by_text('Edited',exact=True)).to_have_count(0)

    def test_diary_flow_and_shadowing(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'],executable_path=os.environ.get('STUDIO_CHROMIUM_PATH') or None)
            try:
                page=browser.new_page(viewport={'width':390,'height':800})
                errors=[]
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.set_content('<section id="myLessons"><button id="studentReaderOpen">Reader</button></section><style>.hidden{display:none}</style>')
                page.add_script_tag(content="""
                    let local=false, student={id:'alice'},config={review:false},currentStudioView='myLessons';
                    let owner='student:alice',items=[],practiceCalls=[],requests=[],musicQueries=[],errorsForMusic=[],aiConsentPrompts=0,aiAvailable=true,failCorrection=false;
                    const issueSaves=[];
                    const consentStorage=new Map();
                    Object.defineProperty(window,'localStorage',{configurable:true,value:{getItem:key=>consentStorage.get(key)??null,setItem:(key,value)=>consentStorage.set(key,value),removeItem:key=>consentStorage.delete(key)}});
                    function view(id){if(currentStudioView==='studentJournalPage'&&id!==currentStudioView&&window.studentJournal?.beforeLeave(()=>view(id)))return;if(currentStudioView==='studentJournalPage'&&id!==currentStudioView)window.studentJournal?.close();currentStudioView=id;document.getElementById('myLessons').classList.toggle('hidden',id!=='myLessons');const journal=document.getElementById('studentJournalPage');journal?.classList.toggle('hidden',id!=='studentJournalPage');if(id==='studentJournalPage')window.studentJournal?.open()}
                    const qaIdentity=()=>owner;
                    const openPractice=(...args)=>{practiceCalls.push(args);args[5].append(document.createTextNode('Shadowing controls'))};
                    const openReadAloud=(title,text,parent)=>{parent.append(document.createTextNode('Reader controls'))};
                    const disposeInlineStudy=()=>{};
                    window.fetch=async(url,opts={})=>{
                      const d=opts.body?JSON.parse(opts.body):null;
                      if(url.includes('/api/learning/mistakes')){
                        if(d)issueSaves.push(d);
                        return {ok:true,json:async()=>({candidates:[{key:'subject-verb',before:'has',after:'have',saved:!!issueSaves.length}]})};
                      }
                      requests.push(d);
                      if(url.includes('/api/diary/open-music')){errorsForMusic.push(url);throw Error('Unexpected catalog request')}
                      if(url.includes('/api/diary/music?chart=trending'))return {ok:true,json:async()=>({
                        dates:{kr:'2026-12-20',billboard:'2026-12-19'},
                        items:Array.from({length:20},(_,i)=>({track:'apple:'+(8234500+i),
                          title:(i%2?'Hot ':'KR ')+(1+Math.floor(i/2)),artist:'Example'}))
                      })};
                      if(url.includes('/api/diary/music?')){musicQueries.push(url);return {ok:true,json:async()=>({items:url.includes('Vivaldi')?[]:[{title:'Pop Test',artist:'Demo',track:'apple:12345678'}]})}};
                      if(url.includes('/api/student/diary/recordings'))return {ok:true,json:async()=>({items:[]})};
                      if(url.includes('/api/student/diary/topic'))return {ok:true,json:async()=>({topic:{day:'2026-12-15',source:'teacher',topic:'What made you smile today?',hint:'오늘 미소 지은 일',example:'I met a friend today.'}})};
                      let item=d&&items.find(x=>x.entry_id===(d.entry_id||d.day));
                      if(d?.action==='save'){item={design:d.design??item?.design,free_topic:d.free_topic,day:d.day,entry_id:d.entry_id||d.day,original:d.original,rich:d.rich,custom_title:d.title||'',topic_title:d.title||'What made you smile today?',corrected:'',feedback:'',visibility:'private',updated:String(requests.length).padStart(6,'0')};items=[item,...items.filter(x=>x.entry_id!==item.entry_id)]}
                      if(d?.action==='design'){item.design=d.design;return {ok:true,json:async()=>({design:d.design})}}
                      if(d?.action==='preview')return {ok:true,json:async()=>({display_name:'Alice'})};
                      if(d?.action==='publish'){item.visibility=d.visibility;return {ok:true,json:async()=>({ok:true})};}
                      if(d?.action==='correct'){
                         if(!aiAvailable)return {ok:false,status:503,json:async()=>({error:'AI 다듬기 서비스 준비 중입니다.'})};
                         if(failCorrection)return {ok:false,status:503,json:async()=>({error:'잠시 후 다시 시도해 주세요.'})};
                         if(!d.consent||d.updated!==item.updated)return {ok:false,status:409,json:async()=>({error:'일기가 변경되었습니다.'})};
                         item.corrected='I have a book.';item.feedback='[필수 교정] has → have\\nI와 함께 have를 써요.\\nExample: I have a pen.';
                         return {ok:true,json:async()=>({corrected:item.corrected,feedback:item.feedback})};
                       }
                      if(d?.action==='delete')items=items.filter(x=>x!==item);
                      return {ok:true,json:async()=>({items,item,today:'2026-12-15',ai_enabled:aiAvailable})};
                    };
                    window.confirm=message=>{if(message.includes('OpenAI'))aiConsentPrompts++;return true};
                """)
                learning=learning_tools_source()
                bands=learning[learning.index('function pronunciationBand('):learning.index('function groupedPronunciationTips(')]
                page.add_script_tag(content=bands)
                rich=(ROOT/'frontend/js/rich-text.js').read_text()
                page.add_script_tag(content=(ROOT/'frontend/js/journal-placement.js').read_text())
                page.add_script_tag(content=rich[rich.index('const richFonts='):rich.index('function renderRich(')])
                page.add_script_tag(content=rich[rich.index('const richSizes='):rich.index('function richValue(')])
                transport=(ROOT/'frontend/js/booking-and-account.js').read_text()
                page.add_script_tag(content=UI_CONTROLS + transport[transport.index('async function studioJsonRequest('):transport.index('function renderDur(')])
                page.add_script_tag(content=(ROOT/'frontend/js/study-notices.js').read_text())
                page.add_script_tag(content=(ROOT/'frontend/js/journal-tools.js').read_text())
                page.add_script_tag(content=(ROOT/'frontend/js/journal-audio.js').read_text()+'\n'+(ROOT/'frontend/js/journal-music.js').read_text())
                page.add_script_tag(content=journal_dropdown_script())
                page.add_script_tag(content=(ROOT/'frontend/js/journal-card.js').read_text())
                page.add_script_tag(content=study_layout_helpers())
                page.add_script_tag(path=ROOT/'frontend/js/studio-browser.js')
                page.add_script_tag(content=STUDIO_DATES+(ROOT/'frontend/js/studio-autosave.js').read_text()+'\n'+(ROOT/'frontend/js/shared-notifications.js').read_text()+'\n'+student_diary_source())
                scoped=(ROOT/'frontend/styles/journal-review.html').read_text().split('<style id="journal-inline-review-workspace">',1)[1].split('</style>',1)[0]
                page.add_style_tag(content=(ROOT/'frontend/styles/journal-music.html').read_text().split('>',1)[1].split('</style>',1)[0])
                page.add_style_tag(content=scoped)
                page.add_style_tag(content=(ROOT/'frontend/styles/journal-tools.html').read_text().split('<style id="studio-rich-toolbar">',1)[1].split('</style>',1)[0])
                page.get_by_role('button',name='My Journal',exact=True).click()
                expect(page.locator('section#studentJournalPage')).to_be_visible()
                expect(page.locator('#myLessons')).to_be_hidden()
                self.assertEqual(page.locator('dialog[aria-label="My Journal"]').count(),0)
                editor=page.get_by_role('textbox',name='영어 일기')
                expect(editor).to_be_visible()
                expect(page.locator('#studentJournalPage').get_by_role('heading',name='Daily Blessing',exact=True)).to_be_visible()
                expect(page.locator('.diary-rich-toolbar')).to_be_visible()
                heading=page.locator('.journal-practice-heading')
                expect(page.locator('.diary-writing-heading').get_by_role('heading',name='Writing')).to_have_count(0)
                expect(heading.locator('.journal-format>summary')).to_be_visible()
                self.assertTrue(heading.evaluate('''el=>{
                    const h=el.querySelector('.diary-title-field textarea').getBoundingClientRect(),
                          t=el.querySelector('.journal-format>summary').getBoundingClientRect();
                    return h.bottom<=t.top && Math.abs(el.getBoundingClientRect().width-h.width)<2;
                }'''))
                expect(heading.locator('.journal-practice-toggle')).to_have_count(0)
                expect(page.locator('.journal-correction-actions .journal-practice-toggle')).to_be_visible()
                expect(page.locator('#studentJournalPage .journal-practice-heading > .journal-media-tools')).to_be_visible()
                expect(page.locator('.diary-editor-heading .diary-date-row input[type=date]')).to_be_visible()
                expect(page.locator('.journal-media-tools').get_by_label('자유 주제')).to_have_count(0)
                self.assertEqual(page.locator('.blessing-subnav>button>.journal-button-icon').evaluate_all("els=>els.map(e=>e.dataset.actionIcon)"),['edit','book'])
                page.locator('.journal-format>summary').click()
                expect(page.locator('.diary-rich-toolbar')).to_be_hidden()
                page.locator('.journal-format>summary').click()
                expect(page.locator('.diary-rich-toolbar')).to_be_visible()
                modes=page.locator('.journal-lesson>.journal-switch')
                expect(modes).to_be_hidden()
                page.locator('.journal-practice-toggle').click()
                expect(modes).to_be_visible()
                expect(page.locator('.diary-reading-section')).to_be_hidden()
                # Move the existing source, not a duplicated copy of the journal.
                expect(page.locator('.diary-shadowing-section .journal-practice-source .diary-rich-editor').first).to_be_visible()
                read_size=page.get_by_label('읽기 글자 크기',exact=True)
                self.assertEqual(read_size.input_value(),'')  # Practice keeps the page's own size.
                expect(editor).to_have_css('font-size','18px')
                read_size.select_option('96')
                self.assertEqual(editor.evaluate("e=>e.style.getPropertyValue('--study-reading-size')"),'96px')
                read_size.select_option('22')
                page.locator('.journal-practice-toggle').click()
                expect(heading.locator('.journal-format>summary')).to_be_visible()
                expect(page.locator('.journal-practice-workspace>.journal-practice-source .diary-rich-editor').first).to_be_visible()
                self.assertFalse(editor.evaluate("e=>e.classList.contains('studio-readable-source')"))
                expect(editor).to_have_css('font-size','18px')
                expect(page.get_by_label('글자 크기',exact=True).locator('option:checked')).to_have_text('기본 18px')
                page.locator('.journal-practice-toggle').click()
                expect(modes).to_be_visible()
                expect(page.locator('.diary-shadowing-section .diary-saved-recordings')).to_be_visible()
                expect(page.locator('.diary-shadowing-section .journal-practice-source .diary-rich-editor').first).to_be_visible()
                page.get_by_role('button',name='전체화면',exact=True).click()
                self.assertTrue(page.locator('#studentJournalPage').evaluate("e=>e.classList.contains('practice-focus')"))
                expect(page.locator('.diary-shadowing-section .journal-practice-source .diary-rich-editor').first).to_be_visible()
                page.get_by_role('button',name='전체화면 종료',exact=True).click()
                self.assertFalse(page.locator('#studentJournalPage').evaluate("e=>e.classList.contains('practice-focus')"))
                page.get_by_role('button',name='전체화면',exact=True).click()
                page.keyboard.press('Escape')
                self.assertFalse(page.locator('#studentJournalPage').evaluate("e=>e.classList.contains('practice-focus')"))
                expect(page.get_by_text('지난 녹음 (0)',exact=True)).to_be_hidden()
                expect(page.get_by_role('button',name='저장된 녹음 목록')).to_be_hidden()
                expect(page.get_by_role('heading',name='Learning Points')).not_to_be_visible()
                self.assertGreater(editor.bounding_box()['width'],280)
                self.assertEqual(page.get_by_label('글꼴',exact=True).input_value(),'Georgia')
                self.assertTrue(editor.evaluate("e=>getComputedStyle(e).fontFamily.startsWith('Georgia')"))
                self.assertEqual(editor.evaluate('e=>getComputedStyle(e).fontSize'),'22px')
                self.assertEqual(page.get_by_label('글자 크기',exact=True).input_value(),'default')
                self.assertGreaterEqual(editor.bounding_box()['height'],150)
                self.assertEqual(editor.evaluate('e=>getComputedStyle(e).color'),'rgb(31, 41, 55)')
                self.assertEqual(page.locator('.diary-title-field').evaluate('e=>getComputedStyle(e).display'),'grid')
                self.assertEqual(page.locator('.diary-reading-section').evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(255, 255, 255)')
                self.assertEqual(editor.evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(255, 255, 255)')
                self.assertEqual(page.locator('.diary-topic-box').evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(243, 246, 240)')
                self.assertEqual(page.locator('.diary-rich-toolbar').evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(248, 249, 250)')
                self.assertTrue(page.locator('.diary-rich-toolbar').evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                page.evaluate("""()=>document.querySelector('.diary-saved-recordings').dispatchEvent(new CustomEvent('diary-recordings-changed',{detail:{day:'2026-12-15',entry_id:document.querySelector('.diary-saved-recordings').dataset.entryId,items:[{id:'sample',reference:'Hello',created:'2026-12-15T12:00:00'}]}}))""")
                expect(page.get_by_text('지난 녹음 (1)',exact=True)).to_be_visible()
                expect(page.get_by_role('button',name='저장된 녹음 목록')).to_be_enabled()
                page.get_by_role('button',name='저장된 녹음 목록').click()
                expect(page.locator('.diary-recording-item audio')).to_be_visible()
                page.locator('.diary-recording-item').get_by_role('button',name='삭제').click()
                expect(page.get_by_text('지난 녹음 (0)',exact=True)).to_be_hidden()
                # A free entry leaves the topic out until the writer chooses it.
                topic=page.locator('.diary-topic-box')
                expect(topic).to_be_hidden()
                page.locator('.journal-writing-modes').get_by_role('button',name='오늘의 주제',exact=True).click()
                expect(page.get_by_text('What made you smile today?',exact=True)).to_be_visible()
                example=topic.get_by_text('I met a friend today.',exact=True)
                expect(topic).to_have_js_property('open',False)
                expect(example).to_be_hidden()
                topic.locator('summary').click()
                expect(example).to_be_visible()
                expect(topic.get_by_text('오늘 미소 지은 일',exact=True)).to_be_visible()
                topic.locator('summary').press('Enter')
                expect(example).to_be_hidden()
                page.locator('.journal-writing-modes').get_by_role('button',name='자유 주제',exact=True).click()
                expect(page.locator('.diary-reading-section')).to_be_hidden()
                expect(page.locator('.diary-shadowing-section')).to_be_visible()
                reader_card=page.locator('.diary-reading-section')
                shadow_card=page.locator('.diary-shadowing-section')
                for card in (reader_card,shadow_card):
                    self.assertEqual(card.evaluate("e=>getComputedStyle(e).borderTopStyle"),'solid')
                    self.assertEqual(card.evaluate("e=>getComputedStyle(e).borderRadius"),'10px')
                self.assertEqual(reader_card.evaluate("e=>getComputedStyle(e).backgroundColor"),
                                 shadow_card.evaluate("e=>getComputedStyle(e).backgroundColor"))
                shadow_toggle=modes.get_by_role('button',name='Shadowing',exact=True)
                expect(modes.get_by_role('button',name='Reader',exact=True)).to_have_count(0)
                expect(shadow_toggle).to_have_attribute('aria-pressed','true')
                shadow_toggle.click()
                expect(page.locator('.journal-practice-toggle')).to_have_attribute('aria-pressed','false')
                expect(modes).to_be_hidden()
                expect(shadow_card).to_be_hidden()
                page.locator('.journal-practice-toggle').click()
                expect(shadow_card).to_be_visible()
                page.get_by_role('textbox',name='Title (Topic)').fill('A happy moment')
                editor.fill('I has a book.')
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[1]'),'I has a book.')
                self.assertTrue(page.evaluate("practiceCalls.at(-1)[9].liveSource[0] === document.querySelector('.diary-rich-editor')"))
                expect(page.get_by_text('자동 저장됨',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('items[0].original'),'I has a book.')
                # Practice hides the writing tools. Leaving it brings them back open.
                expect(page.locator('.diary-rich-toolbar')).to_be_hidden()
                page.locator('.journal-practice-toggle').click()
                expect(page.locator('.diary-rich-toolbar')).to_be_visible()
                editor.click()
                page.evaluate("""() => {const e=document.querySelector('.diary-rich-editor');const r=document.createRange();r.selectNodeContents(e);const s=getSelection();s.removeAllRanges();s.addRange(r)}""")
                page.get_by_role('button',name='굵게',exact=True).click()
                expect(editor.locator('b,strong,[style*="font-weight"]')).to_have_count(1)
                expect(page.get_by_text('자동 저장됨',exact=True)).to_be_visible()
                page.wait_for_function("items[0]?.rich?.[0]?.includes('<b>') || items[0]?.rich?.[0]?.includes('<strong>') || items[0]?.rich?.[0]?.includes('font-weight')")
                self.assertIn('I has a book.',page.evaluate('items[0].rich[0]'))
                for label in ['글꼴','글자 크기','기울임','글자색','형광펜']:
                    expect(page.get_by_label(label,exact=True)).to_be_visible()
                page.locator('.journal-practice-toggle').click()
                expect(shadow_card).to_be_visible()
                self.assertEqual(page.evaluate('items[0].custom_title'),'A happy moment')
                self.assertEqual(page.evaluate('items[0].visibility'),'private')
                confirmations="requests.filter(x=>x?.action==='publish').map(x=>[x.visibility,x.share_consent])"
                self.assertEqual(page.evaluate(confirmations),[])
                # A new entry starts as 전체 공개 in the menu. Autosave alone never shares it.
                scope=page.get_by_label('공개 범위',exact=True)
                expect(scope).to_have_value('public')
                scope.select_option('private')
                page.get_by_role('button',name='저장',exact=True).click()
                # A private save ends at the list too, and a finished entry opens with its own audience.
                expect(page.locator('.journal-published>p')).to_have_text('저장되었습니다.')
                expect(page.locator('.journal-list')).to_be_visible()
                self.assertEqual(page.evaluate('items[0].visibility'),'private')
                self.assertEqual(page.evaluate(confirmations),[['private',False]])
                page.locator('.journal-card-heading').first.click()
                expect(scope).to_have_value('private')
                page.locator('.journal-practice-toggle').click()
                scope.select_option('public')
                expect(page.locator('.diary-publish-panel')).to_contain_text('비회원도')
                expect(page.get_by_role('button',name='게시하기',exact=True)).to_be_enabled()
                expect(page.locator('.diary-publish-panel')).not_to_contain_text('먼저 AI 다듬기')
                self.assertEqual(page.evaluate(confirmations),[['private',False]])
                self.assertEqual(page.evaluate('items[0].visibility'),'private')
                scope.select_option('private')
                expect(page.get_by_role('button',name='AI 다듬기',exact=True)).to_be_enabled()
                expect(page.get_by_role('button',name='AI 전송 동의 철회')).to_have_count(0)
                expect(editor).to_have_text('I has a book.')
                expect(page.get_by_role('heading',name='Writing')).to_have_count(0)
                expect(page.get_by_role('heading',name='After Edit')).to_be_hidden()
                expect(page.get_by_role('button',name='Dictation',exact=True)).to_have_count(0)
                expect(page.locator('.diary-shadowing-section')).to_be_visible()
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[1]'),'I has a book.')
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[4]'),True)
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[7]'),True)
                self.assertEqual(page.evaluate('aiConsentPrompts'),0)
                correct=page.get_by_role('button',name='AI 다듬기',exact=True)
                consent_dialog=page.locator('dialog.azure-reading-consent')
                self.assertEqual(page.evaluate("requests.filter(x=>x?.action==='correct').length"),0)
                correct.click()
                expect(consent_dialog).to_be_visible()
                consent_dialog.get_by_role('button',name='취소',exact=True).click()
                expect(consent_dialog).to_have_count(0)
                self.assertEqual(page.evaluate("requests.filter(x=>x?.action==='correct').length"),0)
                # Failed provider calls keep the draft and allow another explicit request.
                page.evaluate("failCorrection=true")
                correct.click()
                consent_dialog.get_by_role('button',name='동의하기',exact=True).click()
                expect(page.locator('.diary-save-status')).to_have_text('잠시 후 다시 시도해 주세요.')
                expect(editor).to_have_text('I has a book.')
                expect(correct).to_be_enabled()
                page.evaluate("failCorrection=false")
                correct.click()
                consent_dialog.get_by_label('앞으로 표시하지 않기 (이 브라우저)').check()
                consent_dialog.get_by_role('button',name='동의하기',exact=True).click()
                expect(page.locator('.diary-save-status')).to_have_text('글을 다듬었어요.')
                expect(page.locator('.diary-corrected-card')).to_contain_text('I have a book.')
                # The result opens where its explanations are.
                expect(page.locator('[data-version=compare]')).to_have_attribute('aria-pressed','true')
                expect(editor).to_be_hidden()
                expect(page.locator('.journal-fix-change')).to_have_text('has→have')
                expect(page.locator('.journal-fix-change del')).to_have_css('text-decoration-line','none')
                expect(page.locator('.journal-fix-change del')).to_have_css('background-color','rgb(255, 229, 229)')
                expect(page.locator('.journal-learning-points')).to_be_visible()
                save_issue=page.locator('.journal-issue-save')
                expect(save_issue).to_have_accessible_name('오답노트 추가')
                expect(save_issue.locator('svg')).to_have_count(1)
                self.assertEqual(save_issue.inner_text().strip(),'')
                save_issue.click()
                expect(save_issue).to_have_accessible_name('오답노트 저장됨')
                expect(save_issue).to_be_disabled()
                self.assertEqual(page.evaluate('issueSaves'),[dict(action='save',keys=['subject-verb'],
                    day=page.evaluate('items[0].day'),entry_id=page.evaluate('items[0].entry_id'))])
                expect(correct).to_be_hidden()
                page.get_by_role('button',name='다듬은 글',exact=True).click()
                expect(page.locator('.diary-corrected-card')).to_be_visible()
                expect(consent_dialog).to_have_count(0)
                self.assertEqual(page.evaluate("requests.filter(x=>x?.action==='correct').length"),2)
                correction=page.evaluate("requests.filter(x=>x?.action==='correct').at(-1)")
                self.assertEqual(correction['entry_id'],page.evaluate('items[0].entry_id'))
                self.assertTrue(correction['consent'])
                self.assertEqual(correction['updated'],page.evaluate('items[0].updated'))
                self.assertEqual(page.evaluate('items[0].original'),'I has a book.')
                self.assertEqual(page.evaluate('items[0].visibility'),'private')
                page.get_by_role('button',name='내가 쓴 글',exact=True).click()
                expect(editor).to_have_text('I has a book.')
                expect(page.locator('.journal-learning-points')).to_have_count(1)
                expect(page.locator('.journal-learning-points')).to_be_hidden()
                editor.fill('I have another book.')
                expect(correct).to_be_enabled()
                expect(page.get_by_text('자동 저장됨',exact=True)).to_be_visible()
                # Explanations stay with the comparison and follow the edit.
                page.get_by_role('button',name='달라진 부분',exact=True).click()
                expect(page.locator('.journal-fix-result')).to_have_text('적용했어요')
                page.get_by_role('button',name='내가 쓴 글',exact=True).click()
                editor.fill('I has another book.')
                expect(page.get_by_text('자동 저장됨',exact=True)).to_be_visible()
                plain_save=page.evaluate("requests.filter(x=>x?.action==='save').at(-1)")
                self.assertNotIn('image',plain_save)
                self.assertNotIn('design',plain_save)
                page.get_by_role('button',name='저장',exact=True).click()
                expect(page.locator('.journal-published>p')).to_have_text('저장되었습니다.')
                self.assertEqual(page.evaluate('items[0].original'),'I has another book.')
                page.locator('.journal-card-heading').first.click()
                self.assertTrue(page.evaluate("StudioStudyNotices.remembered('correction',qaIdentity())"))
                editor.fill('I has another book. ')
                page.evaluate("StudioStudyNotices.clear('correction',qaIdentity())")
                self.assertFalse(page.evaluate("StudioStudyNotices.remembered('correction',qaIdentity())"))
                self.assertEqual(scope.locator('option').all_text_contents(),['나만 보기','회원만 공개','전체 공개'])
                scope.select_option('member_only')
                expect(page.locator('.diary-publish-panel')).to_contain_text('로그인한 회원만')
                page.get_by_role('button',name='게시하기',exact=True).click()
                expect(page.locator('.journal-list')).to_contain_text('회원만 공개')
                self.assertTrue(page.evaluate("requests.some(x=>x?.visibility==='member_only'&&x.share_consent&&!x.search_policy)"))
                expect(editor).to_have_count(0)
                expect(page.get_by_text('내 일기장',exact=True).and_(page.locator(':not(.journal-feed-menu>span)'))).to_be_visible()
                expect(page.locator('#studentJournalPage').get_by_role('heading',name='7 Days of Beatitudes',exact=True)).to_be_visible()
                expect(page.locator('.journal-row').filter(has_text='A happy moment').locator('.journal-entry-date')).to_have_text('2026-12-15')
                expect(page.locator('.journal-row').get_by_text('A happy moment',exact=True)).to_be_visible()
                expect(page.get_by_role('searchbox',name='일기 검색')).to_be_visible()
                page.get_by_role('searchbox',name='일기 검색').fill('not found')
                expect(page.get_by_text('검색 결과가 없어요.',exact=True)).to_be_visible()
                expect(page.get_by_role('button',name='일기 검색',exact=True)).to_have_count(0)
                expect(page.get_by_role('searchbox',name='일기 검색')).to_have_count(1)
                page.get_by_role('searchbox',name='일기 검색').fill('happy')
                expect(page.locator('.journal-row').filter(has_text='A happy moment').locator('.journal-entry-date')).to_have_text('2026-12-15')
                expect(page.locator('.journal-row').get_by_text('A happy moment',exact=True)).to_be_visible()
                # Ignore retired references from device preferences but keep valid favorites.
                page.evaluate("""()=>{
                    const prefs=journalPreferences(),old='open:12345678-1234-4321-8765-123456789abc';
                    prefs.set('favorites',[old]);prefs.set('recent',[old,'rain']);
                }""")
                page.get_by_role('button',name='새 일기',exact=True).first.click()
                expect(editor).to_have_text('')
                expect(topic).to_have_js_property('open',False)
                page.get_by_role('textbox',name='Title (Topic)').fill('Evening journal')
                expect(topic).to_be_hidden()
                expect(topic).to_have_js_property('open',False)
                expect(page.get_by_label('디자인',exact=True)).to_be_hidden()
                self.assertTrue(page.locator('.journal-media-tools').evaluate("el=>el.getBoundingClientRect().bottom<=document.querySelector('.diary-rich-editor').getBoundingClientRect().top"))
                page.get_by_role('button',name='음악').click()
                expect(page.locator('.journal-music audio')).to_have_js_property('paused',True)
                sheet=page.get_by_role('dialog',name='음악 선택')
                expect(sheet).to_be_visible()
                expect(sheet.locator('input[type=file]')).to_have_count(0)
                page.route('https://embed.music.apple.com/**',lambda route:route.fulfill(body='<p>Player</p>',content_type='text/html'))
                trends=sheet.locator('.music-trending')
                expect(trends.locator('.journal-track:visible')).to_have_count(4)
                expect(trends.locator('.music-copy strong:visible')).to_have_text([
                    'KR 1','Hot 1','KR 2','Hot 2'])
                expect(sheet.locator('.music-expand,.studio-feature-description')).to_have_count(0)
                sheet.get_by_role('button',name='Trending Now',exact=True).click()
                expect(trends.locator('.journal-track:visible')).to_have_count(20)
                # The full chart scrolls inside the picker, down to its last song and sources.
                results=sheet.locator('.music-results')
                self.assertTrue(results.evaluate('el=>el.scrollHeight>el.clientHeight'))
                self.assertTrue(results.evaluate("""el=>{
                    el.scrollTop=el.scrollHeight;
                    const view=el.getBoundingClientRect(),last=[...el.querySelectorAll('.music-trending .journal-track')].at(-1).getBoundingClientRect();
                    return last.top>=view.top-1&&last.bottom<=view.bottom+1;
                }"""))
                expect(trends).to_contain_text('Apple Music KR · 2026-12-20 / Billboard Hot 100 · 2026-12-19')
                # A song from the chart goes in with one press, and can be taken off again.
                trends.get_by_role('button',name='Hot 10 선택',exact=True).click()
                expect(sheet).to_be_hidden()
                page.get_by_role('button',name='음악',exact=True).click()
                sheet.locator('.music-remove').click()
                page.get_by_role('button',name='음악',exact=True).click()
                sheet.get_by_role('button',name='Trending Now',exact=True).click()
                sheet.get_by_role('button',name='All',exact=True).click()
                expect(trends.locator('.journal-track:visible')).to_have_count(4)
                apple_tab=sheet.get_by_role('button',name='Apple Music',exact=True)
                apple_tab.click()
                expect(sheet.locator('.journal-track .music-play')).to_have_count(0)
                sheet.get_by_role('button',name='Piano',exact=True).click()
                page.wait_for_function("musicQueries.at(-1)?.includes('q=Piano')")
                expect(sheet.get_by_role('button',name='Pop Test 선택')).to_be_visible()
                expect(sheet.locator('.journal-track')).to_have_count(1)
                sheet.get_by_label('음악 가수').select_option(label='Taylor Swift')
                page.wait_for_function("musicQueries.at(-1)?.includes('q=Taylor+Swift')")
                sheet.get_by_role('searchbox').fill('Morning Light')
                page.wait_for_function("musicQueries.at(-1)?.includes('q=Morning+Light')")
                expect(apple_tab).to_have_attribute('aria-pressed','true')
                expect(sheet.get_by_role('button',name='Morning Light 선택')).to_have_count(0)
                expect(sheet.get_by_role('button',name='Pop Test 선택')).to_be_visible()
                sheet.get_by_role('button',name='All',exact=True).click()
                for label, query in (('K-Pop','chart=kr'),('Pop','chart=us'),('Jazz','q=Jazz'),('Bossa Nova','q=Bossa+Nova'),('Lo-fi','q=Lo-fi')):
                    genre=sheet.get_by_label('음악 장르')
                    genre.select_option(label=label)
                    page.wait_for_function('q=>musicQueries.at(-1)?.includes(q)',arg=query)
                    expect(genre.locator('option:checked')).to_have_text(label)
                    expect(sheet.get_by_role('button',name='Pop Test 선택')).to_be_visible()
                # One press adds the song. There is nothing to confirm.
                sheet.get_by_role('button',name='Pop Test 선택').click()
                apple=page.locator('.journal-practice-heading .journal-apple-attachment iframe')
                disclosure=heading.locator('.journal-apple-toggle')
                expect(sheet).to_be_hidden()
                # Native dialog close events clear the temporary player asynchronously.
                expect(sheet.locator('iframe')).to_have_count(0)
                expect(apple).to_have_count(0)
                expect(disclosure).to_have_text('Pop Test')
                expect(disclosure).to_have_attribute('aria-expanded','false')
                disclosure.click()
                expect(disclosure).to_have_attribute('aria-expanded','true')
                expect(apple).to_be_visible()
                expect(apple).to_have_attribute('src','https://embed.music.apple.com/us/song/12345678')
                expect(apple).to_have_attribute('title','Apple Music · Pop Test · Demo')
                # Folding keeps the same frame: playback and position are untouched.
                apple.evaluate('e=>e.kept=true')
                page.frame_locator('.journal-practice-heading .journal-apple-attachment iframe').locator('body').evaluate("b=>b.dataset.playing='yes'")
                disclosure.click()
                expect(disclosure).to_have_attribute('aria-expanded','false')
                expect(page.locator('.journal-practice-heading .journal-apple-mini')).to_be_visible()
                disclosure.click()
                expect(apple).to_be_visible()
                self.assertTrue(apple.evaluate('e=>e.kept'))
                self.assertEqual(page.frame_locator('.journal-practice-heading .journal-apple-attachment iframe').locator('body').get_attribute('data-playing'),'yes')
                expect(heading.locator('.journal-song')).to_have_count(0)
                expect(page.get_by_text('음악 변경',exact=True)).to_have_count(0)
                page.get_by_role('button',name='음악',exact=True).click()
                expect(apple).to_have_count(0)
                sheet.locator('.music-current-choice').click()
                expect(sheet.locator('iframe')).to_have_attribute('src','https://embed.music.apple.com/us/song/12345678')
                expect(sheet.get_by_label('음악 시작 지점')).to_be_hidden()
                sheet.get_by_role('button',name='‹ 곡 목록').click()
                expect(sheet.locator('iframe')).to_have_count(0)
                sheet.get_by_role('searchbox').fill('Vivaldi')
                expect(sheet.locator('.journal-track:visible')).to_have_count(2)
                def pick(title):
                    # The song is in the entry at once. Its passage opens from the song itself.
                    sheet.get_by_role('button',name=title+' 선택').click()
                    expect(sheet).to_be_hidden()
                    heading.get_by_role('button',name=title,exact=True).click()
                pick('Winter · Largo')
                sheet.get_by_role('searchbox').fill('Vivaldi')
                sheet.get_by_role('button',name='Winter · Largo 선택').click()
                expect(sheet.get_by_role('searchbox')).to_be_hidden()
                sheet.get_by_role('button',name='‹ 곡 목록').click()
                expect(sheet.get_by_role('searchbox')).to_have_value('Vivaldi')
                sheet.get_by_role('button',name='Studio',exact=True).click()
                expect(sheet.locator('.journal-track')).to_have_count(30)
                expect(sheet.locator('.journal-track').first).to_contain_text('Sneaky Snitch')
                sheet.get_by_role('searchbox').fill('Morning Light')
                expect(sheet.locator('.journal-track')).to_have_count(1)
                sheet.get_by_role('searchbox').clear()
                load_more=sheet.get_by_role('button',name='곡 더 보기')
                for count in range(60,301,30):
                    load_more.click()
                    expect(sheet.locator('.journal-track')).to_have_count(count)
                load_more.click()
                expect(sheet.locator('.journal-track')).to_have_count(301)
                expect(load_more).to_be_hidden()
                self.assertEqual(sheet.locator('.journal-track .music-pick').evaluate_all(
                    'items=>new Set(items.map(item=>item.getAttribute("aria-label"))).size'),301)
                sheet.get_by_role('searchbox').fill('Monkeys Spinning Monkeys')
                expect(sheet.locator('.journal-track')).to_have_count(1)
                pick('Monkeys Spinning Monkeys')
                sheet.locator('.music-current-choice').click()
                expect(sheet.locator('.music-credit')).to_contain_text('CC BY 4.0')
                expect(sheet.locator('.music-credit')).to_contain_text('Kevin MacLeod')
                start=sheet.get_by_label('시작(초)',exact=True)
                end=sheet.get_by_label('종료(초)',exact=True)
                end.fill('118')
                start.fill('64')
                expect(sheet.locator('.music-timeline output')).to_have_text('1:04 – 1:58')
                end.fill('60')
                expect(sheet.get_by_role('button',name='완료')).to_be_disabled()
                end.fill('118')
                expect(sheet.get_by_role('button',name='완료')).to_be_enabled()
                for width,height in [(320,640),(844,390),(1366,768),(390,800)]:
                    page.set_viewport_size(dict(width=width,height=height))
                    self.assertTrue(sheet.evaluate('el=>el.scrollWidth<=el.clientWidth+1'))
                    self.assertTrue(start.evaluate('el=>el.getBoundingClientRect().height>=44'))
                sheet.get_by_role('button',name='전체',exact=True).click()
                expect(sheet.get_by_label('음악 시작 지점')).to_be_disabled()
                expect(end).to_have_value('125')
                sheet.get_by_role('button',name='‹ 곡 목록').click()
                sheet.get_by_role('searchbox').clear()
                genre.select_option(label='Jazz')
                expect(sheet.locator('.journal-track')).to_have_count(30)
                pick('Last Tram')
                sheet.locator('.music-current-choice').click()
                expect(sheet.locator('.music-bars i')).to_have_count(76)
                current=sheet.locator('.music-current')
                self.assertTrue(current.evaluate('''el=>{
                    const [cover,copy,play]=Array.from(el.children,n=>n.getBoundingClientRect());
                    return cover.width<=54 && play.height>=44 && cover.right<=copy.left &&
                        copy.right<=play.left && Math.abs(cover.y-play.y)<5;
                }'''))
                sheet.get_by_role('button',name='15초',exact=True).click()
                expect(sheet.get_by_label('음악 시작 지점')).to_have_attribute('max','5')
                sheet.get_by_role('button',name='‹ 곡 목록').click()
                sheet.get_by_role('button',name='Studio',exact=True).click()
                old_queries=page.evaluate('musicQueries.length')
                sheet.get_by_role('searchbox').fill('보사노바')
                expect(sheet.locator('.journal-track')).to_have_count(5)
                sheet.get_by_role('searchbox').clear()
                self.assertEqual(page.evaluate('musicQueries.length'),old_queries)
                sheet.get_by_role('searchbox').fill('Morning Light')
                sheet.get_by_role('button',name='Morning Light 즐겨찾기').click()
                sheet.get_by_role('button',name='Favorites',exact=True).click()
                expect(sheet.locator('.journal-track:visible')).to_have_count(1)
                sheet.get_by_role('button',name='All',exact=True).click()
                sheet.get_by_role('searchbox').fill('아침')
                expect(sheet.locator('.journal-track:visible')).to_have_count(1)
                pick('Morning Light')
                sheet.locator('.music-current-choice').click()
                sheet.get_by_role('button',name='5초',exact=True).click()
                sheet.get_by_label('음악 시작 지점').press('ArrowRight')
                expect(sheet.locator('output')).to_have_text(['0:01 – 0:06','40%'])
                # Drag inside the selection instead of jumping to a native range thumb.
                waveform=sheet.locator('.music-wave').bounding_box()
                start=waveform['x']+waveform['width']*3/15
                middle=waveform['y']+waveform['height']/2
                page.mouse.move(start,middle)
                page.mouse.down()
                page.mouse.move(start+waveform['width']*3/15,middle,steps=5)
                page.mouse.up()
                expect(sheet.get_by_label('음악 시작 지점')).to_have_value('4')
                expect(sheet.locator('output').first).to_have_text('0:04 – 0:09')
                sheet.get_by_role('button',name='완료').click()
                song_title=heading.get_by_role('button',name='Morning Light',exact=True)
                expect(song_title).to_be_focused()
                expect(song_title).to_have_attribute('aria-haspopup','dialog')
                expect(page.get_by_role('button',name='음악',exact=True)).to_have_count(0)
                song_title.press('Enter')
                # Leaving the passage unconfirmed keeps the one already chosen.
                sheet.locator('.music-current-choice').click()
                sheet.get_by_role('button',name='15초',exact=True).click()
                sheet.get_by_role('button',name='취소').click()
                song_title.click()
                expect(sheet.locator('.music-filters button')).to_have_text(['All','Trending Now','Apple Music','Studio','Favorites','Recent'])
                expect(sheet.get_by_text('Studio 음원 보기',exact=True)).to_have_count(0)
                sheet.get_by_role('button',name='Recent',exact=True).click()
                expect(sheet.locator('.journal-track')).to_have_count(6)
                expect(sheet.get_by_role('button',name='Last Tram 선택')).to_be_visible()
                expect(sheet.get_by_role('button',name='Morning Light 선택')).to_be_visible()
                expect(sheet.get_by_role('button',name='Pop Test 선택')).to_be_visible()
                self.assertEqual(page.evaluate('errorsForMusic'),[])
                sheet.get_by_role('button',name='취소').click()
                attached=page.locator('.journal-practice-heading .journal-song')
                expect(song_title).to_have_text('Morning Light')
                expect(song_title).to_be_focused()
                expect(attached).to_have_accessible_name('Morning Light 미리 듣기')
                expect(heading.locator('.journal-apple-player')).to_have_count(0)
                expect(heading.locator('.journal-music-player')).to_have_count(1)
                expect(page.locator('.journal-music > .music-row')).to_have_count(0)
                expect(page.locator('.journal-music audio')).to_have_js_property('paused',True)
                page.get_by_role('button',name='다꾸',exact=True).click()
                expect(page.locator('.journal-decor-panel .journal-sticker-panel')).to_have_count(0)
                expect(page.locator('.journal-border-option')).to_have_count(18)
                expect(page.get_by_text('★ 현재 디자인 저장')).to_have_count(0)
                expect(page.locator('.journal-card-panel, .journal-export-fields')).to_have_count(0)
                page.get_by_role('button',name='들꽃',exact=True).click()
                expect(page.locator('.journal-decor-panel')).to_be_hidden()
                expect(page.locator('.diary-rich-wrap')).to_have_attribute('data-journal-layout','wildflower')
                expect(page.get_by_text('이미지 내보내기',exact=True)).to_have_count(0)
                page.get_by_role('button',name='Mood',exact=True).click()
                options=page.locator('.journal-mood-options button:visible')
                expect(options).to_have_count(18)
                expect(options.locator('svg.journal-mood-icon[aria-hidden="true"]')).to_have_count(18)
                self.assertEqual(len(set(options.evaluate_all("bs=>bs.map(b=>b.querySelector('svg').innerHTML)"))),18)
                page.get_by_role('button',name='Happy',exact=True).click()
                expect(page.get_by_role('button',name='Mood · Happy')).to_be_focused()
                editor.fill('My second journal today.')
                expect(page.get_by_text('자동 저장됨',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('items.length'),2)
                self.assertTrue(page.evaluate('items[0].free_topic'))
                self.assertEqual(page.evaluate('items[0].design.track'),'morning')
                self.assertEqual(page.evaluate('items[0].design.layout'),'wildflower')
                self.assertEqual(page.evaluate('items[0].design.mood'),'happy')
                expect(page.locator('#studentJournalPage canvas')).to_have_count(0)
                expect(page.get_by_role('button',name='PNG 저장')).to_have_count(0)
                page.get_by_role('button',name='다꾸',exact=True).click()
                page.get_by_role('button',name='편지지',exact=True).click()
                page.wait_for_function("items[0].design.layout==='airmail'")
                self.assertEqual(page.evaluate("requests.filter(x=>x?.action==='design').at(-1).original===undefined"),True)
                # Inserting a photo above the text must not split the active rich editor.
                photo=page.screenshot()
                page.locator('.diary-rich-wrap input[type=file]').set_input_files([
                    {'name':'journal-a.png','mimeType':'image/png','buffer':photo},
                    {'name':'journal-b.png','mimeType':'image/png','buffer':photo}])
                expect(page.locator('.journal-photo-thumbnails button')).to_have_count(2)
                expect(page.locator('.journal-photo-gallery')).to_be_visible()
                page.locator('.journal-photo-thumbnails button').nth(1).click()
                expect(page.locator('.journal-photo-gallery')).to_be_hidden()
                expect(page.locator('.journal-photo img')).to_be_visible()
                self.assertLess(page.locator('.journal-photo').bounding_box()['y'],editor.bounding_box()['y'])
                page.wait_for_function("requests.some(x=>x?.image&&x.image_position===0)")
                expect(editor).to_have_text('My second journal today.')
                self.assertEqual(page.evaluate('items[0].rich[0]'),'')
                self.assertEqual(page.evaluate("items[0].design.track"),"morning")
                page.get_by_role('button',name='사진 삭제',exact=True).click()
                expect(page.locator('.journal-photo')).to_be_hidden()
                expect(editor).to_have_text('My second journal today.')
                self.assertEqual(page.evaluate('[items[0].design.start,items[0].design.length]'),[4,5])
                scope.select_option('public')
                # Music in the entry is shared with it. The note says so, and nothing asks.
                note=page.locator('#journalVisibilityNote')
                expect(note).to_contain_text('음악과 표시 이름은')
                expect(page.locator('.diary-publish-panel input[type=checkbox]')).to_have_count(0)
                scope.select_option('private')
                song_title.click()
                sheet.get_by_role('button',name='음악 제거').click()
                expect(attached).to_be_hidden()
                page.wait_for_function("!items[0].design.track")
                self.assertEqual(page.evaluate('new Set(items.map(x=>x.entry_id)).size'),2)
                page.get_by_role('button',name='저장',exact=True).click()
                page.get_by_text('내 일기장',exact=True).and_(page.locator(':not(.journal-feed-menu>span)')).click()
                expect(page.locator('.journal-row')).to_have_count(2)
                page.get_by_role('button',name='갤러리').click()
                expect(page.locator('.journal-gallery .journal-original')).to_have_count(2)
                badge=page.locator('.journal-gallery .journal-mood-badge')
                expect(badge).to_have_text('Happy')
                expect(badge).to_have_css('background-color','rgba(0, 0, 0, 0)')
                expect(badge).to_have_css('box-shadow','none')
                expect(badge.locator('svg')).to_have_css('opacity','1')
                expect(page.locator('.journal-gallery canvas,.journal-gallery img')).to_have_count(0)
                expect(page.locator('.journal-gallery')).to_contain_text('My second journal today.')
                expect(page.locator('.journal-gallery')).to_contain_text('I has another book.')
                search=page.get_by_label('일기 검색')
                expect(search).to_be_visible()
                search.fill('기쁨 2026-12-15')
                expect(page.locator('.journal-row')).to_have_count(1)
                search.fill('2026-12-15')
                expect(page.locator('.journal-row')).to_have_count(2)
                month=page.get_by_label('일기 작성 연월',exact=True)
                month.select_option('2026-12')
                page.locator('.journal-modes [data-mode="list"]').click()
                expect(month).to_have_value('2026-12')
                expect(search).to_have_value('2026-12-15')
                expect(page.locator('.journal-row')).to_have_count(2)
                month.select_option('')
                search.fill('')
                page.evaluate("Object.assign(items.find(i=>i.custom_title==='A happy moment'),{corrected:'I have another book.',feedback:'Use have.'})")
                # Reload the mock server response, just as when returning after a correction.
                page.evaluate("studentJournal.close(); view('studentJournalPage')")
                page.get_by_text('내 일기장',exact=True).and_(page.locator(':not(.journal-feed-menu>span)')).click()
                page.locator('.journal-row').get_by_text('A happy moment',exact=True).click()
                expect(editor).to_have_text('I has another book. ')
                page.locator('.journal-practice-toggle').click()
                page.get_by_role('button',name='달라진 부분',exact=True).click()
                expect(page.locator('.journal-diff del').first).to_have_text('has')
                expect(page.locator('.journal-diff del').first).to_have_css('text-decoration-line','none')
                expect(page.locator('.journal-diff del').first).to_have_css('background-color','rgb(255, 229, 229)')
                expect(page.locator('.journal-compare-changes')).not_to_contain_text('취소선')
                expect(page.locator('.journal-diff ins').first).to_have_text('have')
                self.assertEqual(page.evaluate("practiceCalls.at(-1)[1]"),'I have another book.')
                expect(page.get_by_role('heading',name='Learning Points')).to_be_visible()
                expect(page.get_by_text('Use have.',exact=True)).to_be_visible()
                page.get_by_role('button',name='다듬은 글',exact=True).click()
                expect(editor).to_be_hidden()
                page.get_by_role('button',name='집중 모드',exact=True).click()
                expect(editor).to_have_text('I has another book. ')
                page.get_by_role('button',name='집중 모드 끝내기',exact=True).click()
                self.assertEqual(page.evaluate("items.find(i=>i.custom_title==='A happy moment').feedback"),'Use have.')
                # A provider may quote a full sentence for just a few changed letters.
                before='hello i am fine thank you'
                after='Hello, I am fine, thank you.'
                page.evaluate("""([original,corrected])=>{
                    items=[{day:'2026-12-15',original,corrected,visibility:'private',
                        feedback:'[필수 교정] '+original+' → '+corrected}];
                    studentJournal.close();view('studentJournalPage')
                }""",[before,after])
                self.assertEqual(page.evaluate("Array.from(CSS.highlights.get('journal-correction'),r=>r.toString())"),['h','i'])
                expect(editor).to_have_text(before)
                expect(editor.locator('del,ins')).to_have_count(0)
                page.locator('.journal-practice-toggle').click()
                page.get_by_role('button',name='달라진 부분',exact=True).click()
                expect(page.locator('.journal-compare-original h3')).to_have_text('Before')
                expect(page.locator('.journal-compare-changes h3')).to_have_text('After')
                expect(page.locator('.journal-compare-original .journal-diff')).to_have_text(before)
                expect(page.locator('.journal-compare-changes .journal-diff')).to_have_text(after)
                expect(page.locator('.journal-diff del')).to_have_text(['h','i'])
                # While practising, the explanations stay readable and the choices step aside.
                expect(page.locator('.journal-fix-change')).to_have_text(['hello→Hello,','i→I','fine+,','you+.'])
                expect(page.locator('.journal-fix-apply').first).to_be_hidden()
                expect(page.locator('.journal-diff ins')).to_have_text(['H',',','I',',','.'])
                self.assertEqual(page.evaluate('practiceCalls.at(-1).at(-1).liveSource.map(el=>el.textContent)'),[after])
                # The shared Shadowing control accepts selections across edits in After Edit only.
                shadow=page.locator('.journal-practice-toggle')
                shadow.click()
                page.locator('.journal-compare-changes .journal-diff').evaluate("""line=>{
                    const [capital,comma]=line.querySelectorAll('ins');
                    getSelection().setBaseAndExtent(capital.firstChild,0,comma.firstChild,1);
                }""")
                shadow.click()
                self.assertEqual(page.evaluate('practiceCalls.at(-1).at(-1).selectedText'),'Hello,')
                shadow.click()
                page.locator('.journal-compare-original .journal-diff').evaluate('line=>getSelection().selectAllChildren(line)')
                shadow.click()
                self.assertEqual(page.evaluate('practiceCalls.at(-1).at(-1).selectedText'),'')
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[1]'),after)
                # Only the second occurrence is wrong, even if feedback quotes one word.
                page.evaluate("""()=>{
                    items=[{day:'2026-12-15',original:'She has a book. I has a pen.',
                        corrected:'She has a book. I have a pen.',feedback:'[필수 교정] has → have',visibility:'private'}];
                    studentJournal.close();view('studentJournalPage')
                }""")
                self.assertEqual(page.evaluate("Array.from(CSS.highlights.get('journal-correction'),r=>r.startOffset)"),[18])
                # A disabled backend must never trigger a provider call or consent prompt.
                page.evaluate("aiAvailable=false;studentJournal.close();view('studentJournalPage')")
                expect(editor).to_be_visible()
                expect(page.locator('.diary-ai-correction').first).to_be_disabled()
                page.get_by_role('button',name='새 일기',exact=True).first.click()
                editor.fill('A fresh private entry.')
                expect(correct).to_be_disabled()
                page.evaluate('aiAvailable=true')
                page.get_by_role('button',name='AI 다듬기 상태 다시 확인').click()
                expect(correct).to_be_enabled()
                expect(editor).to_have_text('A fresh private entry.')
                expect(consent_dialog).to_have_count(0)
                self.assertEqual(page.evaluate("requests.filter(x=>x?.action==='correct').length"),2)
                page.evaluate("owner='';student=null;document.getElementById('studentReaderOpen').hidden=true")
                expect(page.get_by_role('button',name='My Journal',exact=True)).to_be_hidden()
                expect(editor).to_have_count(0)
                self.assertEqual(errors,[])
            finally:
                browser.close()

    @contextmanager
    def studio_server(self,gardens=False):
        import os
        import tempfile
        import threading
        from werkzeug.serving import make_server
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
            'PLAYWRIGHT_BROWSERS_PATH': os.environ.get('PLAYWRIGHT_BROWSERS_PATH',''),
            'BOOKING_DB': str(Path(tmp)/'browser.sqlite3'),
            'PUBLIC_DEPLOYMENT':'0','STAGING_MODE':'0','REVIEW_MODE':'0','RENDER':'false',
            'ADMIN_KEY':'local-browser-only-password',
            'SESSION_SECRET':'local-browser-only-session-secret-1234',
        }, clear=True):
            import app as studio

            # app can already be imported by a different browser case.
            database=os.environ['BOOKING_DB']
            self.enterContext(patch.object(studio.settings,'DB',database))
            # Visiting other members' gardens is off on the website unless the studio turns it on.
            self.enterContext(patch.object(studio.settings,'GARDEN_BROWSING',gardens))
            studio.init_schema(database)
            studio.init_workspace(database)
            studio.install_teacher_notice_triggers(database)
            server=make_server('127.0.0.1',0,studio.app,threaded=True)
            thread=threading.Thread(target=server.serve_forever,daemon=True)
            thread.start()
            origin=f'http://127.0.0.1:{server.server_port}'

            try:
                yield studio,origin
            finally:
                server.shutdown()
                thread.join(timeout=5)
                server.server_close()

    def test_today_reflection_opens_above_editor_and_resumes_separate_drafts(self):
        import time
        from studio_diary_schema import ensure_diary_schema
        from studio_diary_topics import save_topic
        with self.studio_server() as (studio, origin), sync_playwright() as pw:
            day = studio.now().date().isoformat()
            prompt = dict(topic='If you wrote a letter about today, what feeling would come through?',
                          hint='오늘의 마음은 어땠나요?', example='Paul wrote about joy.',
                          reflection=dict(title='A Letter of Joy', quote='Rejoice!', reference='Philippians 4:4',
                                          thought='What would you say?'))
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('reflect', 'Student', 'reflect@example.org', '', 'unused', time.time(), 1, studio.POLICY_VERSION))
                ensure_diary_schema(c)
                save_topic(c, day, prompt, 'approve', studio.now, 2000)
                c.commit()
            client = studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='reflect', student_version=0, review_scope=False)
            cookie = client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True) as browser:
                page = browser.new_page(service_workers='block')
                page.context.add_cookies([dict(name=cookie.key, value=cookie.value, url=origin)])
                page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin + '/') else r.abort())
                page.goto(origin+'/?page=my-lessons', wait_until='domcontentloaded', timeout=60000)
                today = page.locator('#todayLearningList')
                card = guided = today.locator('[data-learning-tone=journal]')
                journal = page.locator('#studentJournalPage')
                panel = journal.locator('.diary-topic-box')
                content = journal.locator('.diary-rich-editor').first
                expect(guided).to_be_visible(timeout=20000)
                expect(guided).to_have_text('일기')
                # The topic appears in the editor, not on the dashboard card.
                expect(card).not_to_contain_text('A Letter of Joy')
                expect(today.locator('.journal-reflection')).to_have_count(0)
                sizes = [(1366,900,100),(844,390,100),(320,700,100),(390,844,200),(390,844,100)]

                def resize(width,height,scale):
                    page.set_viewport_size(dict(width=width,height=height))
                    page.evaluate("n=>document.documentElement.style.setProperty('font-size',n+'%','important')",scale)

                free = object()
                def open_editor(button,expanded):
                    # Free drafts keep working from My Journal and browser history.
                    if button is free: page.evaluate("day=>view('studentJournalPage',false,{journalPane:{mode:'free',day}})",day)
                    else: button.click()
                    expect(journal).to_be_visible(timeout=15000)
                    expect(today).to_be_hidden()
                    expect(page.locator('dialog #studentJournalPage,#todayJournalDialog[open]')).to_have_count(0)
                    # The reading belongs to topic writing only.
                    if button is free:expect(journal.locator('.journal-writing-modes [aria-pressed=true]')).to_have_text('자유 주제',timeout=15000)
                    expect(panel.locator(':scope > summary')).to_be_visible(visible=button is not free,timeout=15000)
                    expect(panel).to_have_js_property('open',expanded)
                    expect(panel).to_contain_text('A Letter of Joy')
                    expect(content).to_be_visible()

                def return_to_dashboard():
                    page.evaluate("view('myLessons',false,{learningTab:'journey'})")
                    expect(journal).to_be_hidden(timeout=15000)
                    expect(guided).to_be_visible(timeout=15000)

                for width,height,scale in sizes:
                    resize(width,height,scale)
                    self.assertTrue(today.evaluate("""e=>[e,...e.querySelectorAll('button')].every(
                        el=>!el.clientWidth||el.scrollWidth<=el.clientWidth+1)"""),(width,scale))
                    b = guided.bounding_box()
                    self.assertGreaterEqual(b['height'],44,(width,scale,b))
                    # Every action has one height.
                    looks=today.locator('.today-learning-action').evaluate_all('''items=>items.filter(e=>e.offsetWidth).map(e=>{
                        const s=getComputedStyle(e);return [e.offsetHeight,s.borderTopColor,s.color].join()})''')
                    self.assertGreaterEqual(len(looks),3)
                    self.assertEqual(len(set(looks)),1,(width,scale,looks))

                open_editor(guided,False)
                expect(journal.locator('.journal-writing-modes [aria-pressed=true]')).to_have_text('오늘의 주제')
                panel.locator(':scope > summary').click()
                expect(panel.locator('.reflection-quote')).to_contain_text('Philippians 4:4')
                expect(panel.locator('.reflection-reading')).to_contain_text(prompt['example'])
                expect(panel.locator('.reflection-question')).to_have_text(prompt['topic'])
                expect(content).to_have_text('')
                expect(journal.get_by_label('공개 범위',exact=True)).to_have_value('public')
                title_input=journal.get_by_label('Title (Topic)',exact=True)
                expect(title_input).to_have_value(prompt['topic'])
                expect(title_input).to_have_attribute('placeholder','Title')
                # Switching to a free topic restores the writer's own (empty) title, and back.
                modes=journal.locator('.journal-writing-modes')
                modes.get_by_role('button',name='자유 주제',exact=True).click()
                expect(title_input).to_have_value('')
                modes.get_by_role('button',name='오늘의 주제',exact=True).click()
                expect(title_input).to_have_value(prompt['topic'])
                # Free writing closed the topic, so open the reading again.
                expect(panel).to_have_js_property('open',False)
                panel.locator(':scope > summary').click()
                # Writing a title in this editor must not dismiss the reading.
                journal.get_by_label('Title (Topic)',exact=True).fill('A moment of joy')
                expect(panel).to_have_js_property('open',True)
                expect(panel.locator('.reflection-translation')).to_be_hidden()
                panel.get_by_role('button',name='한국어').click()
                expect(panel.locator('.reflection-translation')).to_be_visible()
                panel.locator('.reflection-thought summary').click()
                expect(panel.get_by_text('What would you say?',exact=True)).to_be_visible()
                expect(panel).not_to_contain_text('첫 문장 힌트')
                for width,height,scale in sizes:
                    resize(width,height,scale)
                    self.assertTrue(journal.evaluate("""e=>[e,...e.querySelectorAll(
                        '.diary-topic-box,.journal-reflection,.journal-reflection :is(button,summary,p),.diary-rich-editor'
                    )].every(el=>!el.clientWidth||el.scrollWidth<=el.clientWidth+1)"""),(width,scale))
                    box,paper = panel.bounding_box(),content.bounding_box()
                    if width >= 1040:
                        self.assertGreaterEqual(box['x'],paper['x']+paper['width']+20,(width,scale))
                    else:
                        self.assertGreaterEqual(paper['y'],box['y']+box['height']-1,(width,scale))
                self.assertFalse(client.get('/api/learning/overview').json['journal_status'])
                content.fill('I felt calm.')
                expect(journal.locator('.diary-save-status')).to_contain_text('자동 저장됨',timeout=15000)
                return_to_dashboard()
                expect(card).to_have_attribute('aria-label','일기 · 작성 중',timeout=15000)

                # Continuing today's topic must not turn a renamed reflection into a free draft.
                open_editor(guided,False)
                expect(content).to_have_text('I felt calm.')
                journal.get_by_label('Title (Topic)',exact=True).fill('A quiet moment of joy')
                expect(journal.locator('.diary-save-status')).to_contain_text('자동 저장됨',timeout=15000)
                return_to_dashboard()

                # The free draft stays independent and never shows today's reading.
                open_editor(free,False)
                expect(content).to_have_text('')
                expect(title_input).to_have_value('')
                expect(title_input).to_have_attribute('placeholder','Title')
                content.fill('A different day.')
                expect(panel).to_be_hidden()
                expect(journal.locator('.diary-save-status')).to_contain_text('자동 저장됨',timeout=15000)
                saved = client.get('/api/student/diary').json['items']
                self.assertCountEqual([(bool(row.get('free_topic')),row['original'].strip(),row['visibility']) for row in saved],
                                      [(False,'I felt calm.','private'),(True,'A different day.','private')])
                return_to_dashboard()
                open_editor(guided,False)
                expect(content).to_have_text('I felt calm.')
                # History carries the writing mode only, even with two drafts on the same day.
                self.assertEqual(page.evaluate("history.state"),{'journalMode':'topic'})
                page.go_back()
                expect(guided).to_be_visible(timeout=15000)
                page.go_forward()
                expect(panel).to_have_js_property('open',False,timeout=15000)
                expect(content).to_have_text('I felt calm.')
                expect(journal.get_by_label('Title (Topic)',exact=True)).to_have_value('A quiet moment of joy')
                journal.get_by_label('공개 범위',exact=True).select_option('private')
                journal.locator('.diary-publish-button').click()
                expect(journal.locator('.journal-published')).to_contain_text('저장되었습니다',timeout=15000)
                return_to_dashboard()
                expect(card).to_have_attribute('aria-label','일기 · 완료',timeout=15000)
                open_editor(guided,False)
                expect(content).to_have_text('')
                return_to_dashboard()
                open_editor(free,False)
                expect(content).to_have_text('A different day.',timeout=15000)

    def test_study_time_next_lesson_deadline_and_exam_results_in_the_real_dashboard(self):
        import json
        import time
        from datetime import timedelta
        with self.studio_server() as (studio, origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            due = (studio.now().date()+timedelta(days=3)).isoformat()
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('timer', 'Student', 'timer@example.org', '', 'unused', time.time(), 1, studio.POLICY_VERSION))
                row = dict(id='next', student_id='timer', date=due, start='15:00', end='15:50', duration=50, status='paid', created=time.time())
                for info in c.execute('PRAGMA table_info(bookings)'):
                    if info[3] and info[4] is None and info[1] not in row:
                        row[info[1]] = 0 if info[2] in ('INTEGER', 'REAL') else ''
                c.execute(f"INSERT INTO bookings({','.join(row)}) VALUES({','.join('?'*len(row))})", tuple(row.values()))
                c.commit()
            client = studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='timer', student_version=0, review_scope=False)
            cookie = client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            page = browser.new_page(service_workers='block')
            page.context.add_cookies([dict(name=cookie.key, value=cookie.value, url=origin)])
            page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
            page.goto(origin+'/?page=my-lessons&tab=journey', wait_until='domcontentloaded', timeout=60000)
            page.locator('#todayLearningList [data-learning-tone=homework]').click(timeout=30000)
            expect(page.locator('#learningTaskText')).to_be_focused()
            expect(page.locator('#learningTaskDeadline')).to_have_value(due)
            page.locator('#learningTaskText').fill('Bring one question')
            # No result section before the first saved mock exam. It appears without a reload.
            results = page.locator('#myProgressReports summary').filter(has_text='모의고사 결과')
            expect(results).to_have_count(0)
            with studio.db() as c:
                c.execute('INSERT INTO speaking_results VALUES(?,?,?,?)', ('timer', 'attempt-1', int(time.time()), json.dumps({})))
                c.commit()
            page.evaluate("activateMyLessonTab('vocab')")
            page.wait_for_timeout(6500)
            page.evaluate("activateMyLessonTab('journey')")
            expect(results).to_have_count(1)
            expect(page.locator('#learningTaskText')).to_have_value('Bring one question')
            page.locator('#learningTaskText').press('Enter')
            expect(page.locator('#learningTaskList')).to_contain_text(due)
            expect(page.locator('#learningTaskText')).to_have_value('')
            expect(page.locator('#learningTaskText')).to_be_focused()
            expect(page.locator('.learning-task-row')).to_have_count(1)
            with studio.db() as c:
                saved = dict(c.execute("SELECT area,seconds FROM study_time WHERE owner='timer'").fetchall())
            self.assertEqual(set(saved), {'notebook'})
            self.assertTrue(3 <= saved['notebook'] <= 9, saved)

    def test_clicking_an_empty_deadline_fills_today_in_the_real_dashboard(self):
        import time
        from datetime import timedelta
        with self.studio_server() as (studio, origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('today', 'Student', 'today@example.org', '', 'unused', time.time(), 1, studio.POLICY_VERSION))
                c.commit()
            client = studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='today', student_version=0, review_scope=False)
            cookie = client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            page = browser.new_page(service_workers='block')
            page.context.add_cookies([dict(name=cookie.key, value=cookie.value, url=origin)])
            page.route('**/*', lambda r: r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
            page.add_init_script("window.pickers=0;HTMLInputElement.prototype.showPicker=function(){window.pickers++}")
            page.goto(origin+'/?page=my-lessons&tab=journey', wait_until='domcontentloaded', timeout=60000)
            today = studio.now().date().isoformat()
            other = (studio.now().date()+timedelta(days=5)).isoformat()
            control, field, clear = (page.locator('#learningTaskDeadline'+part) for part in ('Control', '', 'Clear'))
            edit, edit_clear = page.locator('#learningTaskDeadlineEdit'), page.locator('#learningTaskDeadlineClearEdit')
            page.locator('#learningTaskText').fill('Read one page', timeout=30000)
            control.locator('summary').click()
            # Opening the settings alone never sets a date.
            expect(field).to_have_value('')
            expect(clear).to_be_hidden()
            field.click()
            expect(field).to_have_value(today)
            expect(control).to_have_class(re.compile('has-date'))
            self.assertEqual(page.evaluate('pickers'), 1)
            clear.click()
            expect(field).to_have_value('')
            expect(clear).to_be_hidden()
            expect(control).not_to_have_class(re.compile('has-date'))
            # A chosen date stays, and daily recurrence still removes it.
            field.fill(other)
            field.click()
            expect(field).to_have_value(other)
            page.locator('#learningTaskRepeat').check()
            expect(field).to_have_value('')
            expect(clear).to_be_hidden()
            page.locator('#learningTaskRepeat').uncheck()
            field.click()
            page.locator('#learningTaskText').press('Enter')
            row = page.locator('.learning-task-row')
            expect(row).to_contain_text(today)
            expect(field).to_have_value('')
            expect(clear).to_be_hidden()
            for width, height in ((320, 740), (390, 844), (667, 375), (1280, 800)):
                page.set_viewport_size(dict(width=width, height=height))
                row.get_by_role('button', name='마감일 변경').click()
                expect(edit).to_have_value(today)
                for date, button in ((edit, edit_clear), (field, clear)):
                    if date is field:
                        page.locator('#learningTaskDeadlineCancel').click()
                        control.locator('summary').click()
                        field.click()
                    a, b = date.bounding_box(), button.bounding_box()
                    self.assertLessEqual(a['x']+a['width'], b['x'])
                    self.assertLessEqual(abs(a['y']+a['height']/2-b['y']-b['height']/2), 1)
                    # The whole date stays readable beside the clear button.
                    self.assertGreaterEqual(a['width'], 140)
                    self.assertLessEqual(b['x']+b['width'], width)
                clear.click()
                control.locator('summary').click()
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'))
            row.get_by_role('button', name='마감일 변경').click()
            edit_clear.click()
            expect(edit).to_have_value('')
            page.locator('#learningTaskDeadlineDialog').get_by_role('button', name='저장').click()
            expect(row).not_to_contain_text(today)
            row.get_by_role('button', name='마감일 설정').click()
            edit.click()
            expect(edit).to_have_value(today)
            page.locator('#learningTaskDeadlineDialog').get_by_role('button', name='저장').click()
            expect(row).to_contain_text(today)

    def test_teacher_sample_preview_keeps_journals_and_reading_shortcuts_in_sandbox(self):
        """Run the actual teacher iframe, never substitute the preview's mock API or session."""
        import time
        with self.studio_server() as (studio,origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('reader','Sample Reader','reader@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                c.commit()
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(teacher=True,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            page=browser.new_page()
            page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
            preview_requests=[]

            def local_only(route):
                request=route.request
                if not request.url.startswith(origin+'/'):
                    return route.abort()
                if request.url.startswith(origin+'/api/') and request.frame!=page.main_frame:
                    preview_requests.append(request.url)
                    return route.abort()
                return route.continue_()

            page.route('**/*',local_only)
            page.goto(origin+'/?page=students',wait_until='domcontentloaded',timeout=60000)
            page.locator('#teacherSamplePreview').click()
            dialog=page.locator('#teacherStudentPreviewDialog')
            expect(dialog.locator('iframe')).to_have_attribute('sandbox','allow-scripts')
            preview=dialog.frame_locator('iframe')
            daily=preview.locator('#todayLearningList')
            guided=daily.locator('[data-learning-tone=journal]')
            editor=preview.locator('#studentJournalPage')
            content=editor.locator('.diary-rich-editor').first
            panel=editor.locator('.diary-topic-box')
            expect(guided).to_have_text('일기',timeout=25000)
            expect(daily.get_by_role('button')).to_have_count(3)
            reports=preview.locator('#myProgressReports')
            expect(reports.locator('summary')).to_have_text(['최근 자료','모의고사 결과'])
            homework=daily.locator('[data-learning-tone=homework]')
            review=daily.locator('[data-learning-tone=review]')
            expect(homework).to_have_attribute('aria-label','Homework · 시작 전')
            for width in (320,390,844,1366):
                page.set_viewport_size({'width':width,'height':900})
                boxes=[button.bounding_box() for button in (guided,review,homework)]
                for part in ('y','width','height'):self.assertLessEqual(max(b[part] for b in boxes)-min(b[part] for b in boxes),1,(width,boxes))
                self.assertGreaterEqual(boxes[0]['height'],44)
                # The recent seven-day record belongs to the weekly overview.
                preview.locator('#myProgressMenu>summary').click()
                preview.locator('[data-progress-period=this_week]').click()
                self.assertTrue(daily.evaluate('''el=>{
                    const boxes=['#todayLearning','#myProgressOverview','#learningTasks','#mistakeProgress','#myProgressReports'].map(s=>el.ownerDocument.querySelector(s).getBoundingClientRect());
                    return boxes.every((box,i)=>box.width>0&&(!i||box.top>=boxes[i-1].bottom-1));
                }'''),width)
                summaries=[item.bounding_box() for item in reports.locator('summary').all()]
                self.assertTrue(all(44<=item['height']<=45 for item in summaries),summaries)
                self.assertAlmostEqual(summaries[1]['y']-summaries[0]['y']-summaries[0]['height'],1,delta=1)
            self.assertEqual(daily.evaluate('()=>[self.origin,qaIdentity()]'),['null','student:preview-student'])

            def dashboard():
                daily.evaluate("()=>view('myLessons',false,{learningTab:'journey'})")
                expect(guided).to_be_visible(timeout=15000)

            write_topic=guided.click
            write_free=lambda: daily.evaluate("()=>view('studentJournalPage',false,{journalPane:{mode:'free',day:today()}})")
            drafts=[(write_topic,True,'Joy in a letter.'),(write_free,False,'My own story.')]
            for resume in (False,True):
                for write,from_topic,text in drafts:
                    write()
                    expect(editor).to_be_visible(timeout=15000)
                    # The reading belongs to topic writing only.
                    expect(panel).to_be_visible(visible=from_topic)
                    expect(panel).to_have_js_property('open',False)
                    title_input=editor.get_by_label('Title (Topic)',exact=True)
                    expect(title_input).to_have_value(panel.locator('.reflection-question').text_content() if from_topic else '')
                    expect(title_input).to_have_attribute('placeholder','Title')
                    expect(content).to_have_text(text if resume else '')
                    if not resume:
                        content.fill(text)
                        expect(editor.locator('.diary-save-status')).to_contain_text('자동 저장됨',timeout=15000)
                    dashboard()

            preview.locator('#favbreadNav').click()
            expect(preview.locator('#sevenBeatitudesFeed .diary-feed-post').first).to_be_visible()
            preview.owner.element_handle().content_frame().evaluate(OPEN_SHARED_JOURNAL)
            shared=preview.locator('#sevenBeatitudesFeed .diary-feed-post').filter(has_text='A little joy on the bus')
            expect(shared).to_be_visible()
            expect(shared.locator('.journal-shared-text')).to_contain_text('That small kindness stayed with me all day.')
            dashboard()
            daily.evaluate("()=>view('dailyBeatitudes')")
            expression=preview.locator('#dailyPosts .daily-post').filter(has_text='look forward to')
            expect(expression).to_be_visible()
            expression.locator('.daily-title-toggle').click()
            expect(preview.locator('#dailyPostPopup')).to_contain_text('I look forward to our next lesson.')
            preview.locator('#dailyPostPopupClose').click()
            dashboard()

            tools=preview.locator('#learningToolsDialog')
            review.click()
            expect(tools.locator('.vocab-review-item h3')).to_have_text('look forward to')
            tools.get_by_role('button',name='뜻 확인',exact=True).click()
            expect(tools.locator('.insight-answer')).to_have_text('기대하다')
            tools.get_by_role('button',name='기억했어요',exact=True).click()
            expect(tools).to_contain_text('오늘의 복습을 완료했습니다.')
            preview.locator('#learningToolsClose').click()
            reports.get_by_role('button',name='학습 검색',exact=True).click()
            field=tools.get_by_role('searchbox',name='학습 검색어')
            field.fill('my own story')
            field.press('Enter')
            result=tools.locator('.insight-search-row')
            expect(result).to_contain_text('My own story.')
            result.click()
            expect(content).to_have_text('My own story.')
            preview.locator('#studioHeaderMenuToggle').click()
            preview.locator('.studio-adaptive-menu').get_by_role('button',name='프로필',exact=True).click()
            preview.locator('[data-profile-group="personal"]').click()
            preview.get_by_role('button',name='Google 연결 해제',exact=True).click()
            expect(preview.locator('#socialUnlink input')).to_be_hidden()
            preview.locator('#socialUnlink [type=submit]').click()
            expect(preview.locator('#socialSettingsStatus')).to_contain_text('Google 샘플 연결을 해제했어요.')
            expect(preview.locator('#socialLinked')).not_to_contain_text('Google')
            dialog.get_by_role('button',name='닫기',exact=True).click()
            expect(dialog).to_have_count(0)

            # A selected account gets the read-only projection, never the sample editor or drafts.
            page.locator('.directory-name-link').filter(has_text='Sample Reader').click()
            page.get_by_role('button',name='학생 화면 보기',exact=True).click()
            expect(preview.locator('.student-preview-banner')).to_contain_text('읽기 전용',timeout=25000)
            expect(daily.locator('[data-learning-tone=journal]')).to_be_visible(timeout=15000)
            expect(daily.locator('[data-learning-tone=journal]')).to_be_disabled()
            self.assertTrue(daily.evaluate("""async()=>{
                const data=await studioPreviewRequest('student/diary');
                if(!window.studioSelectedStudentPreview||data.items.length)return false;
                try{await studioPreviewRequest('student/diary',{action:'save',original:'Disabled'},'POST')}
                catch(error){return error.message.includes('미리보기')}
                return false;
            }"""))
            self.assertEqual(preview_requests,[])
            self.assertEqual(page.evaluate('qaIdentity()'),'teacher')

    def test_learning_search_is_compact_and_reuses_dialog_safely(self):
        """Use the real dashboard and search route. No production data or providers."""
        import time
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('search-user','Sample','search@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                for i in range(8):
                    studio.studio_save(c,'vocab','search-user',dict(expression=f'Take a moment {i}',meaning='잠시 시간을 내다'),f'v-{i}')
                studio.studio_save(c,'scrap','search-user',dict(title='Take a walk',text='Take a walk by the river.'),'sample-scrap')
                studio.studio_save(c,'lesson_material','search-user',dict(title='Take '+('x'*155),text='Example'),'sample-material')
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='search-user',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True) as browser:
                page=browser.new_page(viewport=dict(width=1518,height=594),service_workers='block')
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.goto(origin+'/?page=my-lessons',wait_until='domcontentloaded')
                launch=page.get_by_role('button',name='학습 검색',exact=True)
                dialog=page.get_by_role('dialog',name='나의 학습 검색')
                field=dialog.get_by_role('searchbox',name='학습 검색어')
                submit=dialog.get_by_role('button',name='검색',exact=True)
                close=dialog.get_by_role('button',name='닫기',exact=True)
                rows=dialog.locator('.insight-search-row')
                launch.click()
                expect(field).to_be_focused()
                expect(dialog.locator('h2')).to_have_css('font-size','20px')
                expect(dialog.locator('h2')).to_have_css('font-weight','400')
                expect(field).to_have_css('font-size','16px')
                self.assertEqual(dialog.bounding_box()['width'],560)
                self.assertLessEqual(dialog.bounding_box()['height'],134)
                before=field.bounding_box()
                field.fill('take')
                field.press('Enter')
                expect(rows).to_have_count(10)
                self.assertEqual(before,field.bounding_box())
                for width,height in ((1920,950),(320,640),(390,844),(844,390),(640,360),(280,580)):
                    page.set_viewport_size(dict(width=width,height=height))
                    box=dialog.bounding_box()
                    self.assertLessEqual(box['width'],min(560,width-32))
                    self.assertGreaterEqual(box['x'],15)
                    self.assertLessEqual(box['y']+box['height'],height-15)
                    a,b=field.bounding_box(),submit.bounding_box()
                    self.assertEqual(a['y'],b['y'])
                    self.assertAlmostEqual(b['x']-a['x']-a['width'],8,delta=1)
                    self.assertEqual(a['height'],44)
                    for control in (submit,close):
                        self.assertEqual(control.bounding_box()['width'],44)
                        self.assertEqual(control.bounding_box()['height'],44)
                        self.assertTrue(control.evaluate("e=>getComputedStyle(e,'::before').maskImage!=='none'"))
                    self.assertTrue(dialog.evaluate("""e=>{
                        const list=e.querySelector('.insight-search-results');
                        return e.scrollWidth<=e.clientWidth+1 && e.scrollHeight<=e.clientHeight+1 &&
                          list.scrollWidth<=list.clientWidth+1 && list.clientHeight>0;
                    }"""),(width,height))
                page.set_viewport_size(dict(width=1280,height=850))
                page.evaluate("document.body.style.zoom='2'")
                box=dialog.bounding_box()
                self.assertLessEqual(box['y']+box['height'],850-31)
                rows.last.scroll_into_view_if_needed()
                expect(close).to_be_in_viewport()
                expect(rows.last).to_be_in_viewport()
                page.evaluate("document.body.style.zoom=''")
                page.set_viewport_size(dict(width=390,height=844))
                rows.last.scroll_into_view_if_needed()
                expect(close).to_be_in_viewport()
                field.fill('absent')
                submit.click()
                expect(dialog.get_by_role('status')).to_have_text('검색 결과가 없습니다.')
                field.fill('')
                field.press('Escape')
                expect(launch).to_be_focused()
                launch.click()
                expect(field).to_have_value('')
                expect(rows).to_have_count(0)
                field.fill('take')
                submit.click()
                rows.filter(has_text='Take a walk').click()
                expect(dialog).to_be_hidden()
                expect(page.locator('#scrapList')).to_be_visible()
                expect(page.locator('#scrapSearch')).to_have_value('Take a walk')
                expect(page.locator('#scrapList')).to_contain_text('Take a walk')
                page.set_viewport_size(dict(width=1366,height=768))
                page.evaluate("openMyMistakes()")
                expect(page.locator('#learningToolsDialog')).to_have_css('width','1180px')
                page.locator('#learningToolsClose').click()

    def test_progress_periods_and_owner_written_encouragement(self):
        import os, time
        from unittest.mock import patch
        from datetime import datetime
        preview=os.environ.get('STUDENT_UX_SCREENSHOTS')
        clock=[datetime.fromisoformat('2026-12-22T09:00:00+09:00')]
        with self.studio_server() as (studio,origin), sync_playwright() as pw, pw.chromium.launch() as browser, \
             patch('studio_request_context.now',side_effect=lambda:clock[0]):
            stamp=lambda day:datetime.fromisoformat(day+'T12:00:00+09:00').timestamp()
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('periods','Sample Learner','periods@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                for ident,day in (('today','2026-12-22'),('week','2026-12-21'),('month','2026-12-05'),('old','2026-10-05')):
                    studio.studio_save(c,'vocab','periods',dict(expression=ident+' word',meaning='Sample'),'period-'+ident)
                    c.execute('UPDATE studio_items SET created=? WHERE id=?',(stamp(day),'period-'+ident))
                c.executemany('INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)',
                              [('periods',day,'read',format(i,'064x'),stamp(day)) for i,day in enumerate(('2026-12-21','2026-12-05','2026-10-05'))])
            def new_page(**session):
                client=studio.app.test_client()
                with client.session_transaction() as data:data.update(review_scope=False,**session)
                cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
                page=browser.new_page(viewport=dict(width=1366,height=900),service_workers='block')
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.goto(origin,wait_until='domcontentloaded')
                page.wait_for_function('()=>!!window.studentJournal && !!qaIdentity()')
                return page
            member=new_page(student_id='periods',student_version=0)
            def overview():
                member.evaluate("view('myLessons',false,{learningTab:'journey'})")
                member.evaluate('refreshLearningOverview()')
                expect(member.locator('#myProgressOverview')).to_be_visible()
            current=member.locator('#myProgressCurrent')
            def pick(name):
                member.locator('#myProgressMenu>summary').click()
                member.locator('#myProgressPeriod').get_by_role('button',name=name,exact=True).click()
                expect(member.locator('#myProgressPeriod')).to_be_hidden()
                expect(current).to_have_text(name)
            span,note=member.locator('#myProgressSpan'),member.locator('#myProgressEncouragement')
            counts=member.locator('#mistakeProgress .review-stage-count')
            overview()
            expect(span).to_have_text('Daily Statistics · 12월 22일 (화)')
            expect(note).to_be_hidden()
            for name,label,saved in (('This Week','Weekly Overview · 12월 21일 – 12월 22일 (화)','2'),
                                     ('This Month','Monthly Overview · 12월 1일 – 12월 22일 (화)','3'),('All Time','All Records','4')):
                pick(name)
                expect(current).to_have_text(name)
                expect(span).to_have_text(label)
                expect(counts.first).to_have_text(saved)
                expect(note).to_be_hidden()
            # Past months with a record follow All Time, and Review Path uses the same month.
            member.locator('#myProgressMenu>summary').click()
            expect(member.locator('#myProgressPeriod button')).to_have_text(['Today','This Week','This Month','All Time','2026년 10월'])
            member.keyboard.press('Escape')
            pick('2026년 10월')
            expect(span).to_have_text('Monthly Overview · 2026년 10월')
            expect(member.locator('#myProgressList')).to_contain_text('학습일1일')
            expect(counts.first).to_have_text('1')
            # The opened review list contains the same items as the selected count.
            pick('This Week')
            member.locator('#mistakeProgress .review-stage-button').first.click()
            dialog=member.locator('#learningToolsDialog')
            expect(dialog.get_by_label('학습 기간')).to_have_value('this_week')
            expect(dialog.locator('.vocab-review-item')).to_have_count(2)
            member.locator('#learningToolsClose').click()
            admin=new_page(teacher=True)
            admin.evaluate("view('teacherProfile')")
            admin.locator('[data-teacher-settings-tab=learning]').click()
            card=admin.locator('#encouragementAdmin')
            card.locator('summary').click()
            areas=card.locator('textarea')
            expect(areas).to_have_count(12)
            self.assertEqual(areas.evaluate_all('items=>items.map(e=>e.value).join("")'),'')
            lines={'Today · 학습 기록이 없을 때':('A small start is enough.','작은 시작이면 충분해요.'),
                   'This Week · 학습 기록이 있을 때':('Your week is taking root.','이번 주의 배움이 뿌리내리고 있어요.')}
            for slot,(en,ko) in lines.items():
                card.get_by_label(slot+' · English').fill(en)
                card.get_by_label(slot+' · 한국어').fill(ko)
            expect(card.locator('.progress-encouragement').nth(1)).to_contain_text('작은 시작이면 충분해요.')
            card.get_by_role('button',name='저장',exact=True).click()
            expect(card.locator('[role=status]')).to_have_text('격려 문구를 저장했어요.')
            for w,h,zoom in ((1366,900,1),(320,740,1),(390,844,1),(844,390,1),(780,800,2)):
                admin.set_viewport_size(dict(width=w,height=h))
                admin.evaluate('zoom=>document.documentElement.style.zoom=zoom',zoom)
                self.assertTrue(card.evaluate('e=>e.scrollWidth<=e.clientWidth+1'),w)
                if preview and zoom==1:card.screenshot(path=str(Path(preview)/f'encouragement-admin-{w}.png'),animations='disabled')
            overview()
            # The choice made today is kept after a refresh.
            expect(current).to_have_text('This Week')
            expect(note.locator('p')).to_have_text(list(lines['This Week · 학습 기록이 있을 때']))
            pick('Today')
            expect(note.locator('p')).to_have_text(list(lines['Today · 학습 기록이 없을 때']))
            pick('This Month')
            expect(note).to_be_hidden()
            pick('This Week')
            tracker,grid=member.locator('#mistakeProgress'),member.locator('#mistakeProgress .review-stage-grid')
            for w,h,zoom in ((1920,1080,1),(1366,900,1),(320,740,1),(390,844,1),(844,390,1),(780,800,2)):
                member.set_viewport_size(dict(width=w,height=h))
                member.evaluate('zoom=>document.documentElement.style.zoom=zoom',zoom)
                self.assertTrue(member.locator('#myProgressOverview').evaluate('''e=>e.scrollWidth<=e.clientWidth+1 &&
                    [...e.querySelectorAll('button,select')].every(b=>!b.offsetWidth||(b.offsetHeight>=44&&
                     (b.matches('.review-stage-button')||b.scrollWidth<=b.clientWidth+2)))'''),(w,zoom))
                if zoom==1:
                    self.assertAlmostEqual(grid.bounding_box()['width'],tracker.bounding_box()['width'],delta=2)
                if preview and zoom==1:member.locator('#myProgressOverview').screenshot(path=str(Path(preview)/f'progress-{w}.png'),animations='disabled')
            member.evaluate("document.documentElement.style.zoom=''")
            for day,name in (('2026-12-27','This Week'),('2026-12-31','This Month'),('2027-01-04','Today')):
                clock[0]=datetime.fromisoformat(day+'T09:00:00+09:00')
                overview()
                expect(current).to_have_text(name)
            # The sample student shows the same saved lines.
            sample=new_page(teacher=True)
            sample.goto(origin+'/teacher/student-preview',wait_until='domcontentloaded')
            sample.wait_for_function('()=>!!window.studentJournal && !!qaIdentity()')
            sample.evaluate("view('myLessons',false,{learningTab:'journey'})")
            sample.locator('#myProgressMenu>summary').click()
            sample.locator('[data-progress-period=this_week]').click()
            expect(sample.locator('#myProgressEncouragement')).to_contain_text('Your week is taking root.')

    def test_five_r_tracker_layout_and_stage_selection(self):
        from datetime import datetime
        import os, time
        preview=os.environ.get('STUDENT_UX_SCREENSHOTS')
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('reviewer','Sample Learner','reviewer@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                today=studio.now().date().isoformat()
                for stage,count in enumerate((12,8,5,3,24)):
                    for n in range(count):
                        studio.studio_save(c,'mistake','reviewer',dict(before='I go yesterday.',after=f'I went yesterday {stage}-{n}.',explanation='Past tense',source_day=today,review_stage=stage,review_cycle=5,mastered=stage==4,next_review=today if stage<2 else '2099-01-01',archived=stage>0),f'review-{stage}-{n}')
                for stage in range(6):
                    ident=f'word-{stage}'
                    studio.studio_save(c,'vocab','reviewer',dict(expression=f'Expression {stage}',meaning='Sample meaning'),ident)
                    c.execute('INSERT INTO vocab_review_schedule VALUES(?,?,?,?)',(ident,stage,today if stage<2 else '2099-01-01',today))
                    created=datetime.fromisoformat(('2026-11-30' if stage in (0,1,3) else '2026-12-01')+'T12:00:00+09:00').timestamp()
                    c.execute('UPDATE studio_items SET created=? WHERE id=?',(created,ident))
            client=studio.app.test_client()
            with client.session_transaction() as session:session.update(student_id='reviewer',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True) as browser:
                page=browser.new_page(viewport={'width':1366,'height':900},service_workers='block')
                page.context.add_cookies([{'name':cookie.key,'value':cookie.value,'url':origin}])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.goto(origin,wait_until='domcontentloaded')
                page.wait_for_function("!!window.studentJournal && student?.id==='reviewer'")
                page.evaluate("view('myLessons',false,{learningTab:'journey'})")
                progress=page.locator('#mistakeProgress')
                stages=progress.locator('.review-stage-button')
                # Every sample word was reviewed today, so the current period and all records match.
                expect(stages.locator('.review-stage-count')).to_have_text(['1','1','1','2','1'])
                month=progress.get_by_label('저장한 달 선택')
                month.select_option('2026-11')
                clear=progress.locator('.review-month-clear')
                expect(clear).to_contain_text('×')
                expect(stages.locator('.review-stage-count')).to_have_text(['1','1','0','1','0'])
                for width,height in ((390,844),(1366,900)):
                    page.set_viewport_size(dict(width=width,height=height))
                    if preview:progress.screenshot(path=str(Path(preview)/f'5r-month-{width}.png'))
                stages.nth(3).click()
                dialog=page.locator('#learningToolsDialog')
                expect(dialog.get_by_label('학습 기간')).to_have_value('2026-11')
                expect(dialog.locator('.vocab-review-item h3')).to_have_text('Expression 3')
                dialog.get_by_label('학습 기간').select_option('2026-12')
                expect(dialog.locator('.review-stage-count')).to_have_text(['0','0','1','1','1'])
                expect(dialog.locator('.vocab-review-item h3')).to_have_text('Expression 4')
                page.locator('#learningToolsClose').click()
                clear.click()
                expect(clear).to_be_hidden()
                expect(month).to_be_focused()
                progress.get_by_role('button',name='오답노트',exact=True).click()
                expect(stages.locator('.review-stage-count')).to_have_text(['12','8','5','3','24'])
                # Five equal boxes with two-digit counts no longer fit one row on a phone held sideways.
                for width,height,columns in [(320,740,None),(390,844,2),(844,390,3),(1366,900,5)]:
                    page.set_viewport_size(dict(width=width,height=height))
                    info=stages.evaluate_all("""items=>items.map(e=>{
                        const b=e.getBoundingClientRect(),l=e.querySelector('.review-stage-label').getBoundingClientRect(),
                            k=e.querySelector('.review-stage-description').getBoundingClientRect(),
                            num=e.querySelector('.review-stage-number').getBoundingClientRect(),n=e.querySelector('.review-stage-count').getBoundingClientRect();
                        return {x:b.x,y:b.y,w:b.width,h:b.height,right:b.right,gap:n.left-Math.max(l.right,k.right),
                            countEdge:b.right-n.right,arrow:getComputedStyle(e,'::after').content,rowGap:parseFloat(getComputedStyle(e.parentElement).rowGap),
                            aligned:Math.abs(l.left-k.left)<=1,labelInside:num.left>=b.left&&num.right<=l.left&&k.top>=l.bottom-1&&k.bottom<=b.bottom&&n.right<=b.right}
                    })""")
                    self.assertTrue(all(r['gap']>=7.5 and r['h']>=44 and r['aligned'] and r['labelInside'] and r['right']<=width+1 for r in info),(width,info))
                    self.assertLess(max(r['w'] for r in info)-min(r['w'] for r in info),1)
                    self.assertLess(max(r['h'] for r in info)-min(r['h'] for r in info),1)
                    self.assertLess(max(r['countEdge'] for r in info)-min(r['countEdge'] for r in info),1)
                    self.assertTrue(all(abs(r['rowGap']-14)<=0.5 for r in info),(width,info))
                    # Derive the row stride from the actual bilingual control height.
                    # Do not assume the former single-line, 44px-tall buttons.
                    stride=info[0]['h']+info[0]['rowGap']
                    if columns==2:
                        for r,row in zip(info,[0,0,1,1,2]):
                            self.assertAlmostEqual(r['y']-info[0]['y'],row*stride,delta=1)
                        self.assertLess(info[0]['x'],info[1]['x'])
                        self.assertAlmostEqual(info[3]['x'],info[0]['x'],delta=1)
                        self.assertAlmostEqual(info[2]['x'],info[1]['x'],delta=1)
                        self.assertAlmostEqual(info[4]['x'],info[0]['x'],delta=1)
                        self.assertEqual([r['arrow'] for r in info[:4]],['"→"','"↓"','"←"','"↓"'])
                    elif columns==3:
                        for r,row in zip(info,[0,0,0,1,1]):
                            self.assertAlmostEqual(r['y']-info[0]['y'],row*stride,delta=1)
                        self.assertLess(info[0]['x'],info[1]['x'])
                        self.assertLess(info[1]['x'],info[2]['x'])
                        self.assertAlmostEqual(info[3]['x'],info[2]['x'],delta=1)
                        self.assertAlmostEqual(info[4]['x'],info[1]['x'],delta=1)
                        self.assertEqual([r['arrow'] for r in info[:4]],['"→"','"→"','"↓"','"←"'])
                    elif columns==5:
                        self.assertLess(max(r['y'] for r in info)-min(r['y'] for r in info),1)
                        self.assertEqual([r['x'] for r in info],sorted(r['x'] for r in info))
                        self.assertEqual([r['arrow'] for r in info[:4]],['"→"']*4)
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+2'))
                    if preview and width in (390,1366):progress.screenshot(path=str(Path(preview)/f'5r-{width}.png'))
                page.set_viewport_size(dict(width=390,height=844))
                page.evaluate("document.documentElement.style.fontSize='200%'")
                self.assertTrue(progress.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                page.evaluate("document.documentElement.style.removeProperty('font-size')")
                stages.nth(3).click()
                expect(page.locator('.mistake-stage-tracker .review-stage-button').nth(3)).to_have_attribute('aria-pressed','true')
                expect(page.locator('.notebook-mistake-row')).to_have_count(3)
                expect(page.get_by_role('button',name='기억했어요',exact=True)).to_have_count(0)
                page.locator('#learningToolsClose').click()
                page.locator('#todayLearning [data-learning-tone=review]').click()
                expect(page.locator('#learningToolsDialog .review-stage-count')).to_have_text(['1','1','1','2','1'])
                page.locator('#learningToolsDialog .review-stage-button').nth(4).click()
                expect(page.locator('.vocab-review-item h3')).to_have_text('Expression 5')
                expect(page.get_by_role('button',name='기억했어요',exact=True)).to_have_count(0)

    def test_save_selected_expression_and_complete_mistake_later(self):
        """Real lesson views and notebook API, isolated owner, no AI or microphone."""
        folder=os.environ.get('STUDENT_UX_SCREENSHOTS')
        import json
        import time
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('notes','Learner','notes@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                for kind,key,title in [('lesson_material','material-a','A walk by the river'),('note','note-a','A quiet afternoon')]:
                    studio.studio_save(c,kind,'notes',dict(title=title,lesson_date='2026-12-20',
                        text='I went to home after a long walk. The sun was setting over the river.',updated=time.time()),key)
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='notes',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True) as browser:
                page=browser.new_page(viewport=dict(width=390,height=844),has_touch=True,service_workers='block')
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
                errors=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto(origin,wait_until='domcontentloaded')
                page.wait_for_function("!!window.studentJournal && student?.id==='notes'")
                def capture(name):
                    if folder:
                        Path(folder).mkdir(parents=True,exist_ok=True)
                        page.screenshot(path=str(Path(folder)/(name+'.png')),animations='disabled')
                def select(passage):
                    passage.scroll_into_view_if_needed()
                    passage.evaluate("""el=>{
                     const node=document.createTreeWalker(el,NodeFilter.SHOW_TEXT).nextNode();
                     getSelection().setBaseAndExtent(node,0,node,14);
                    }""")
                    expect(tools).to_be_visible()
                tools=page.locator('.notebook-floating:visible')
                dialog=page.locator('.notebook-save-dialog[open]')
                submit=dialog.get_by_role('button',name='저장',exact=True)
                page.evaluate("openMaterials('','material-a')")
                paragraph=page.locator('#studentMaterialPreview .material-reading-text')
                expect(paragraph).to_be_visible()
                for width,height,zoom in [(320,720,1),(844,390,1),(1366,900,1),(1366,900,2),(390,844,1)]:
                    page.set_viewport_size(dict(width=width,height=height))
                    page.evaluate("z=>document.documentElement.style.zoom=z",zoom)
                    select(paragraph)
                    controls=tools.locator('button')
                    expect(controls).to_have_count(4)
                    for i,label in enumerate(('단어장에 추가','오답노트에 추가','사전','스크랩에 추가')):
                        expect(controls.nth(i)).to_have_accessible_name(label)
                    vocab=tools.get_by_role('button',name='단어장에 추가',exact=True)
                    self.assertEqual(vocab.evaluate("b=>getComputedStyle(b,'::before').content"),'"+"')
                    self.assertEqual(controls.all_inner_texts(),['단어장','오답','사전','스크랩'])
                    self.assertEqual(controls.evaluate_all("bs=>bs.map(b=>b.dataset.notebookAction)"),
                                     ['vocab','mistake','dictionary','scrap'])
                    expect(vocab.locator('svg')).to_have_css('width','26px')
                    expect(vocab.locator('svg')).to_have_css('height','30px')
                    self.assert_scrap_icon(controls.nth(3))
                    rects=controls.evaluate_all("buttons=>buttons.map(b=>b.getBoundingClientRect().toJSON())")
                    self.assertTrue(all(r['x']>=-1 and r['right']<=width+1 and r['height']>=43 and r['bottom']<=height+1 for r in rects),rects)
                    self.assertTrue(all(abs(r['height']-54*zoom)<=1 for r in rects),rects)
                    self.assertTrue(all(abs(r['width']-44*zoom)<=1 for r in rects),rects)
                    if zoom==1:capture('material-selection-'+str(width))
                    page.keyboard.press('Escape')
                    expect(tools).to_have_count(0)
                    page.evaluate("getSelection().removeAllRanges()")
                manual=page.locator('#studentMaterialPreview .material-manual-search')
                manual.locator('summary').click()
                manual.get_by_role('textbox',name='사전 검색어').fill('a long walk')
                manual.get_by_role('button',name='단어장에 추가',exact=True).tap()
                expect(dialog.locator('[name=expression]')).to_have_value('a long walk')
                dialog.get_by_role('button',name='취소',exact=True).click()
                manual.locator('summary').click()
                select(paragraph)
                tools.get_by_role('button',name='사전',exact=True).tap()
                lookup=page.locator('.studio-dictionary')
                expect(lookup.get_by_role('searchbox',name='사전 검색어')).to_have_value('I went to home')
                # Without operational approval, the outside dictionaries still work.
                expect(lookup.get_by_role('link',name='영한사전')).to_be_visible()
                lookup.get_by_role('button',name='사전 닫기').click()
                expect(lookup).to_have_count(0)
                select(paragraph)
                tools.get_by_role('button',name='오답노트에 추가',exact=True).tap()
                expect(dialog.locator('[name=before]')).to_have_value('I went to home')
                expect(dialog.locator('[name=after]')).to_have_value('')
                capture('mistake-new')
                submit.click()
                expect(dialog).to_have_count(0)
                expect(page.locator('#guestLoginNotice')).to_have_text('오답노트에 추가되었습니다')
                page.evaluate("openMyMistakes()")
                row=page.locator('.notebook-mistake-row')
                expect(row.locator('.mistake-before')).to_contain_text('I went to home')
                expect(row.locator('.mistake-after,.notebook-practice')).to_have_count(0)
                expect(row.locator('.notebook-source-line')).to_contain_text('수업 자료')
                schedule=row.locator('.notebook-practice-heading').inner_text()
                row.get_by_role('button',name='다듬기',exact=True).click()
                expect(dialog).to_have_accessible_name('다듬기')
                dialog.locator('[name=after]').fill('I went home')
                dialog.locator('[name=explanation]').fill('home 앞에는 to를 쓰지 않아요.')
                capture('mistake-edit')
                submit.click()
                expect(row.locator('.mistake-after')).to_contain_text('I went home')
                expect(row.locator('.mistake-learning-point')).to_contain_text('home 앞에는')
                expect(row.locator('.notebook-practice-heading')).to_have_text(schedule)
                expect(row).to_have_count(1)
                row.scroll_into_view_if_needed()
                capture('mistake-complete')
                row.get_by_role('button',name='원문 보기').click()
                expect(paragraph).to_be_visible()
                page.evaluate("showLessonNote('', '',{noteId:'note-a'})")
                note=page.locator('#lessonNoteBody .lesson-note-main').first
                expect(note).to_be_visible()
                fields={'vocab':('단어장에 추가','expression'),'scrap':('스크랩에 추가','text'),'mistake':('오답노트에 추가','before')}
                for name,field in fields.values():
                    select(note)
                    tools.get_by_role('button',name=name,exact=True).tap()
                    expect(dialog.locator(f'[name="{field}"]')).to_have_value('I went to home')
                    submit.click()
                    expect(dialog).to_have_count(0)
                with studio.db() as c:
                    for kind,(_,field) in fields.items():
                        item=c.execute("SELECT payload FROM studio_items WHERE owner='notes' AND kind=? AND json_extract(payload,'$.source_kind')='lesson_note'",(kind,)).fetchone()
                        self.assertIsNotNone(item,kind)
                        payload=json.loads(item[0])
                        self.assertEqual((payload['source_id'],payload[field]),('note-a','I went to home'))
                self.assertEqual(errors,[])

    def test_student_source_first_workspace(self):
        """Composed app, disposable account, real DOM and no external providers."""
        import os
        import re
        import time
        engine=os.environ.get('STUDENT_UX_ENGINE','chromium')
        screenshots=os.environ.get('STUDENT_UX_SCREENSHOTS')
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('learner','Sample Learner','sample@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                for i in range(12):
                    studio.studio_save(c,'vocab','learner',dict(expression=f'Take a moment {i+1}',meaning='잠시 시간을 내다 · Take a moment to appreciate the day.'),f'vocab-{i}')
                for i,day in enumerate(('2026-12-19','2026-12-19','2026-12-12')):
                    studio.studio_save(c,'lesson_material','learner',dict(title=('Everyday English: Travel','Everyday English: Work','Everyday English: Weather')[i],text='Today is a good day to learn something new.\n\nTake a moment to appreciate what you have. Practice these expressions in your own words.',lesson_date=day,lesson_start='10:00',updated=time.time()),f'material-{i}')
                studio.studio_save(c,'mistake','learner',dict(before='I make a decision yesterday.',after='I made a decision yesterday.',explanation='과거형을 사용합니다.',source_day='2020-12-18',next_review='2020-12-19',mastered=False,review_stage=0,source_kind='vocab'),'sample-mistake')
                for i in range(5):
                    studio.studio_save(c,'learning_task','learner',dict(text=f'Completed vocabulary review {i+1}',done=True,completed_at=f'2026-12-19T10:0{i}:00+09:00'),f'task-{i}')
                studio.studio_save(c,'learning_task','learner',dict(text='Practice speaking for ten minutes',done=False,urgent=True,deadline='2026-12-18'),'sample-task')
                studio.studio_save(c,'scrap','learner',dict(title='A moment of gratitude',text='A moment of gratitude. '*35,source_kind='manual',source_type='excerpt'),'sample-scrap')
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='learner',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with getattr(pw,engine).launch(headless=True) as browser:
                page=browser.new_page(viewport={'width':1366,'height':900},service_workers='block')
                page.context.add_cookies([{'name':cookie.key,'value':cookie.value,'url':origin}])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                errors=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto(origin,wait_until='domcontentloaded')
                page.wait_for_function("!!window.studentJournal && student?.id==='learner'")
                def capture(name,selector):
                    if not screenshots:return
                    dest=Path(screenshots);dest.mkdir(parents=True,exist_ok=True)
                    page.evaluate('window.scrollTo(0,0)')
                    # Screenshot the real page, including navigation.
                    page.screenshot(path=str(dest/(name+'.png')),full_page=False,animations='disabled')
                def geometry(selector,shadow=None,beside=0):
                    for width,height in ((320,740),(390,844),(844,390),(768,1000),(1366,900)):
                        page.set_viewport_size({'width':width,'height':height})
                        if shadow is not None:
                            page.evaluate('()=>new Promise(done=>requestAnimationFrame(()=>requestAnimationFrame(done)))')
                            self.assert_shadow_alignment(shadow,beside)
                        overflow=page.locator(selector).evaluate('''e=>{const b=e.getBoundingClientRect();return {width:e.clientWidth,scroll:e.scrollWidth,overflowing:[...e.querySelectorAll('*')].filter(x=>x.clientWidth&&x.scrollWidth>x.clientWidth+2&&x.getClientRects().length).slice(0,16).map(x=>[x.tagName,x.className?.baseVal||x.className,x.clientWidth,x.scrollWidth]),outside:[...e.querySelectorAll('*')].filter(x=>x.getClientRects().length&&x.getBoundingClientRect().right>b.right+2).slice(0,20).map(x=>[x.tagName,x.id,x.className?.baseVal||x.className,x.type,x.getAttribute('aria-label'),x.parentElement.className,Math.round(x.getBoundingClientRect().right),Math.round(b.right)])}}''')
                        if overflow['scroll']>overflow['width']+2:capture(f'overflow-{width}',selector)
                        self.assertLessEqual(overflow['scroll'],overflow['width']+2,(width,selector,overflow))
                        self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+2'),(width,selector))
                    page.set_viewport_size({'width':1366,'height':900})
                page.evaluate("view('myLessons',false,{learningTab:'vocab'});selectNotebookPane('vocab')")
                expect(page.locator('.notebook-vocab-entry')).to_have_count(10)
                capture('notebook-desktop','#notesPanel')
                expect(page.locator('.notebook-privacy')).to_have_count(0)
                page.evaluate("openNotebookSaveDialog('vocab','Take a moment to appreciate the day',()=>{},notebookOrigin('manual'))")
                dialog=page.locator('.notebook-save-dialog')
                expect(dialog).to_be_visible()
                expect(dialog.get_by_text('저장한 표현과 메모는 담당 강사도 확인할 수 있습니다.',exact=True)).to_have_count(0)
                expect(dialog.get_by_text('Karen',exact=False)).to_have_count(0)
                geometry('.notebook-save-dialog')
                capture('notebook-save-desktop','.notebook-save-dialog')
                page.set_viewport_size({'width':390,'height':844})
                capture('notebook-save-mobile','.notebook-save-dialog')
                page.evaluate("document.documentElement.style.fontSize='125%'")
                self.assertTrue(dialog.evaluate('e=>e.scrollWidth<=e.clientWidth+2'))
                page.evaluate("document.documentElement.style.removeProperty('font-size')")
                dialog.get_by_role('button',name='취소',exact=True).click()
                expect(dialog).to_be_hidden()
                page.set_viewport_size({'width':1366,'height':900})
                page.get_by_role('button',name='뜻 가리기',exact=True).click()
                first=page.locator('.notebook-vocab-entry').first
                expect(first.locator('.extra-text')).to_be_hidden()
                first.get_by_role('button',name='뜻 보기',exact=True).click()
                expect(first.locator('.extra-text')).to_be_visible()
                page.get_by_role('button',name='영어 가리기',exact=True).click()
                expect(first.locator('.vocab-entry-heading>b')).to_be_hidden()
                first.get_by_role('button',name='영어 표현 보기',exact=True).click()
                expect(first.locator('.vocab-entry-heading>b')).to_be_visible()
                expect(first.locator('.vocab-entry-heading>b')).to_have_css('font-size','18px')
                expect(first.get_by_role('button',name='Reader',exact=True)).to_have_count(0)
                def check_practice(scope,beside=0):
                    bar=scope.locator('.source-study-actions').first
                    shadow=bar.get_by_role('button',name='Shadowing',exact=True)
                    player=scope.locator('#'+shadow.get_attribute('aria-controls'))
                    expect(player).to_have_count(1)
                    expect(bar.get_by_role('button',name='Practice',exact=True)).to_have_count(0)
                    expect(shadow).to_have_attribute('aria-expanded','false')
                    self.assert_shadow_alignment(shadow,beside)
                    shadow.click()
                    expect(shadow).to_have_attribute('aria-expanded','true')
                    expect(player.locator('.shadow-inline')).to_have_count(1)
                    player.locator('.reader-dock-settings>summary').click()
                    player.locator('.study-mode-switch').click()
                    expect(player.locator('.read-inline')).to_have_count(1)
                    shadow.click()
                    expect(player).to_be_empty()
                # A saved word keeps its 44px manage menu at the edge, 8px after Shadowing.
                check_practice(first,beside=52)
                def select_words(target, words):
                    target.evaluate('''(root,words)=>{
                        const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
                        while(walker.nextNode()){
                            const node=walker.currentNode, start=node.data.indexOf(words);
                            if(start===-1)continue;
                            getSelection().setBaseAndExtent(node,start,node,start+words.length);return;
                        }
                        throw Error('Selection missing: '+words);
                    }''',words)
                vocab_shadow=first.get_by_role('button',name='Shadowing',exact=True)
                expect(vocab_shadow).to_have_attribute('aria-pressed','false')
                first.locator('.vocab-entry-heading>b').click()
                consent=page.locator('dialog.azure-reading-consent[open]')
                expect(consent.get_by_role('button',name='동의하고 듣기')).to_be_visible()
                consent.get_by_role('button',name='취소',exact=True).click()
                expect(consent).to_have_count(0)
                expect(first.locator('.shadow-inline')).to_be_visible()
                expect(first.locator('.read-inline')).to_have_count(0)
                geometry("#notesPanel",vocab_shadow,52)
                capture('vocab-shadowing-desktop','#notesPanel')
                page.set_viewport_size({'width':390,'height':844})
                if screenshots:first.screenshot(path=str(Path(screenshots)/'vocab-shadowing-mobile.png'),animations='disabled')
                expect(vocab_shadow).to_have_attribute('aria-pressed','true')
                first.get_by_role('button',name='Shadowing',exact=True).click()
                expect(vocab_shadow).to_have_attribute('aria-pressed','false')
                expect(first.locator('.notebook-practice .source-study-player')).to_be_empty()
                page.set_viewport_size({'width':1366,'height':900})
                geometry("#notesPanel",vocab_shadow,52)
                page.set_viewport_size({'width':390,'height':844});capture('notebook-mobile','#notesPanel')
                page.locator('[data-notebook-pane=scrap]').click()
                self.assert_scrap_icon(page.locator('#scrapAdd'))
                expect(page.locator('#scrapAdd')).to_have_accessible_name('스크랩에 추가')
                scrap=page.locator('#scrapList .saved-post').first
                expect(scrap.locator('.community-text-preview')).to_have_count(1)
                scrap.get_by_role('button',name='펼치기',exact=True).click()
                expect(scrap.locator('.community-text-preview')).to_have_count(0)
                check_practice(scrap)
                select_words(scrap.locator('.board-content'), 'moment of gratitude')
                scrap_shadow=scrap.get_by_role('button',name='Shadowing',exact=True)
                scrap_shadow.click()
                expect(scrap_shadow).to_have_attribute('aria-pressed','true')
                expect(scrap.locator('.shadow-inline .learning-passage')).to_have_text('moment of gratitude')
                expect(scrap.get_by_role('button',name='연습 문장 편집')).to_be_visible()
                geometry('#scrapList',scrap_shadow)
                scrap_shadow.click()
                expect(scrap_shadow).to_have_attribute('aria-pressed','false')
                expect(scrap.locator('.shadow-inline')).to_have_count(0)
                page.evaluate('getSelection().removeAllRanges()')
                scrap_shadow.click()
                expect(scrap.locator('.shadow-inline')).to_be_visible()
                scrap.get_by_role('button',name='접기',exact=True).click()
                expect(scrap.locator('.community-text-preview')).to_have_count(1)
                expect(scrap_shadow).to_have_attribute('aria-pressed','false')
                expect(scrap.locator('.shadow-inline')).to_have_count(0)
                capture('scraps-mobile','#scrapList')
                page.evaluate("openMyMistakes()")
                mistake=page.locator('.notebook-mistake-row').first
                expect(mistake.locator('.mistake-after .mistake-expression')).to_have_css('font-size','18px')
                expect(mistake.get_by_role('button',name='Reader',exact=True)).to_have_count(0)
                writing=mistake.get_by_role('button',name='영작하기',exact=True)
                expect(mistake.locator('.vocab-writing-panel')).to_be_hidden()
                writing.click()
                field=mistake.locator('.vocab-writing-panel textarea')
                expect(field).to_be_enabled()
                field.fill('I made a decision today.')
                mistake.get_by_role('button',name='문장 저장',exact=True).click()
                expect(mistake.locator('.vocab-writing-panel [role=status]')).to_contain_text('문장을 저장했어요.')
                for vw,vh in [(320,740),(390,844),(844,390),(1366,900)]:
                    page.set_viewport_size(dict(width=vw,height=vh))
                    for selector in ('.expression-writing-actions','.expression-writing-controls','.notebook-mistake-actions'):
                        self.assertTrue(mistake.locator(selector).evaluate('e=>{const b=[...e.children].filter(x=>x.getClientRects().length).map(x=>x.getBoundingClientRect());return e.scrollWidth<=e.clientWidth+1 && b.every(x=>Math.abs(x.top-b[0].top)<=2)}'),(vw,selector))
                writing.click()
                expect(mistake.locator('.vocab-writing-panel')).to_be_hidden()
                writing.click()
                expect(field).to_have_value('I made a decision today.')
                writing.click()
                check_practice(mistake)
                mistake.locator('.mistake-after .mistake-expression').press('Enter')
                consent=page.locator('dialog.azure-reading-consent[open]')
                expect(consent.get_by_role('button',name='동의하고 듣기')).to_be_visible()
                consent.get_by_role('button',name='취소',exact=True).click()
                expect(consent).to_have_count(0)
                expect(mistake.locator('.shadow-inline')).to_be_visible()
                mistake_shadow=mistake.get_by_role('button',name='Shadowing',exact=True)
                expect(mistake_shadow).to_have_attribute('aria-pressed','true')
                size=mistake.get_by_label('읽기 글자 크기',exact=True)
                settings=mistake.locator('.reader-dock-settings>summary')
                settings.click()
                size.select_option('56')
                expect(mistake.locator('.mistake-after .mistake-expression')).to_have_css('font-size','56px')
                settings.click()
                geometry('#learningToolsDialog',mistake_shadow)
                settings.click()
                size.select_option('22')
                settings.click()
                expect(mistake.get_by_text('I made a decision yesterday.',exact=True)).to_be_visible()
                geometry('#learningToolsDialog',mistake_shadow)
                capture('mistake-desktop','#learningToolsDialog')
                page.set_viewport_size({'width':390,'height':844})
                capture('mistake-mobile','#learningToolsDialog')
                mistake.get_by_role('button',name='Shadowing',exact=True).click()
                mistake.get_by_role('button',name='Shadowing',exact=True).click()
                expect(mistake.locator('.shadow-inline')).to_be_visible()
                expect(mistake.locator('.read-inline')).to_have_count(0)
                mistake.get_by_role('button',name='Shadowing',exact=True).click()
                expect(mistake.locator('.notebook-practice>.source-study-player')).to_be_empty()
                actions=mistake.locator('.notebook-mistake-actions')
                more=actions.locator('details.notebook-mistake-menu > summary')
                options=actions.locator('.notebook-mistake-options')
                remove=options.get_by_role('button',name='삭제',exact=True)
                for label in ('다시 연습','기억했어요'):
                    expect(actions.get_by_role('button',name=label,exact=True)).to_be_visible()
                expect(more).to_have_attribute('aria-label','오답노트 더보기')
                expect(options).to_be_hidden()
                expect(actions.locator('button:visible')).to_have_count(2)
                more.click()
                expect(options).to_be_in_viewport(ratio=.99)
                expect(options.get_by_role('button',name='표현 저장',exact=True)).to_be_visible()
                expect(remove).to_be_visible()
                page.keyboard.press('Escape')
                expect(options).to_be_hidden()
                expect(more).to_be_focused()
                # Archive includes untouched items as well as remembered ones.
                tabs=page.locator('.mistake-review-tabs')
                archive=tabs.get_by_role('button',name='Archive 1',exact=True)
                expect(archive).to_have_attribute('aria-pressed','false')
                archive.click()
                # The row and labels are identical before and after the asynchronous
                # request. Wait for the committed view, not an old tracker's text.
                expect(archive).to_have_attribute('aria-pressed','true')
                expect(mistake.locator('.mistake-after')).to_contain_text('I made a decision yesterday.')
                stages=page.locator('.mistake-stage-tracker .review-stage-button')
                expect(stages.locator('.review-stage-number')).to_have_text(['①','②','③','④','⑤'])
                expect(stages.locator('.review-stage-label')).to_have_text(['Review','Reiterate','Retain','Reconsolidate','Remembered'])
                expect(stages.locator('.review-stage-description')).to_have_text(['첫 복습','반복 복습','기억 유지','기억 확립','기억 완성'])
                heights=stages.evaluate_all('items=>items.map(e=>e.getBoundingClientRect().height)')
                self.assertEqual(len(heights),5)
                self.assertTrue(all(h>=44 for h in heights),heights)
                expect(mistake.locator('.notebook-practice-heading')).to_contain_text('① Review')
                stages.nth(0).click()
                expect(stages.nth(0)).to_have_attribute('aria-pressed','true')
                expect(mistake).to_be_visible()
                stages.nth(1).click()
                expect(stages.nth(1)).to_have_attribute('aria-pressed','true')
                expect(mistake).to_have_count(0)
                review=tabs.get_by_role('button',name='복습 1',exact=True)
                review.click()
                expect(review).to_have_attribute('aria-pressed','true')
                expect(page.locator('.mistake-stage-tracker .review-stage-button[aria-pressed=true]')).to_have_count(0)
                expect(actions.get_by_role('button',name='기억했어요',exact=True)).to_be_visible()
                # A remembered item leaves the active list, with its source and schedule intact.
                await_review=tabs.get_by_role('button',name='복습 0',exact=True)
                actions.get_by_role('button',name='기억했어요',exact=True).click()
                expect(await_review).to_have_attribute('aria-pressed','true')
                expect(mistake).to_have_count(0)
                archive.click()
                expect(archive).to_have_attribute('aria-pressed','true')
                expect(mistake.locator('.mistake-after')).to_contain_text('I made a decision yesterday.')
                expect(mistake.locator('.notebook-practice-heading')).to_contain_text('② Reiterate · 다음 복습')
                expect(actions.get_by_role('button',name='기억했어요',exact=True)).to_have_count(0)
                # The isolated test database contains only the synthetic learner's sample row.
                writes=[]
                def observe_mistakes(request):
                    if request.method=='POST' and request.url==origin+'/api/learning/mistakes':
                        writes.append(request.post_data_json)
                page.on('request',observe_mistakes)
                prompts=[]
                page.on('dialog',lambda dialog:(prompts.append(dialog.type),dialog.dismiss()))
                more.click()
                remove.click()
                expect(mistake).to_have_count(0)
                page.get_by_role('button',name='되돌리기').click()
                expect(mistake.locator('.mistake-after')).to_contain_text('I made a decision yesterday.')
                self.assertEqual(writes,[])
                more.click()
                remove.click()
                expect(mistake).to_have_count(0)
                expect(page.locator('#studioToast.show')).to_have_count(0,timeout=9000)
                self.assertEqual(prompts,[])
                self.assertEqual([(item['action'],item['id']) for item in writes],[('delete','sample-mistake')])
                page.locator('#learningToolsClose').click()
                # A returning card belongs to both lists, but to just one progress category.
                today=studio.now().date().isoformat()
                with studio.db() as c:
                    for stage,next_review in ((1,today),(2,'2099-01-01'),(3,'')):
                        for index in range(stage):
                            studio.studio_save(c,'mistake','learner',dict(
                                before=f'I was late {stage}-{index}.',after=f'I arrived late {stage}-{index}.',
                                explanation='시제를 확인하세요.',source_day='2020-12-18',source_kind='vocab',
                                next_review=next_review,review_stage=stage,archived=True,mastered=stage==3),
                                f'archived-{stage}-{index}')
                page.evaluate("view('myLessons',false,{learningTab:'journey'})")
                progress=page.locator('#reviewPathOverview #mistakeProgress')
                metrics=progress.locator('.review-stage-button')
                expect(progress).to_be_visible()
                progress.get_by_role('button',name='오답노트',exact=True).click()
                expect(metrics.locator('.review-stage-number')).to_have_text(['①','②','③','④','⑤'])
                expect(metrics.locator('.review-stage-label')).to_have_text(['Review','Reiterate','Retain','Reconsolidate','Remembered'])
                expect(metrics.locator('.review-stage-description')).to_have_text(['첫 복습','반복 복습','기억 유지','기억 확립','기억 완성'])
                expect(progress.get_by_role('heading',name='Review Path')).to_be_visible()
                expect(metrics.locator('.review-stage-count')).to_have_text(['0','1','2','0','3'])
                for width,height in [(320,740),(390,844),(844,390),(1366,900)]:
                    page.set_viewport_size(dict(width=width,height=height))
                    geometry_info=metrics.evaluate_all("""items=>items.map(e=>{const b=e.getBoundingClientRect(),l=e.querySelector('.review-stage-label').getBoundingClientRect(),k=e.querySelector('.review-stage-description').getBoundingClientRect(),n=e.lastElementChild.getBoundingClientRect();return {w:b.width,h:b.height,gap:n.left-l.right,right:b.right,nright:n.right,left:b.left,aligned:Math.abs(l.left-k.left)<=1,wrap:l.left<b.left||n.right>b.right||l.right>n.left}})""")
                    self.assertTrue(all(not x['wrap'] and x['aligned'] and x['gap']>=7.5 and x['h']>=44 and x['right']<=width+1 and x['left']>=-1 for x in geometry_info),geometry_info)
                    self.assertLess(max(x['w'] for x in geometry_info)-min(x['w'] for x in geometry_info),1)
                # The box is white; the number and the count carry the stage's color.
                self.assertEqual(metrics.nth(4).evaluate("e=>[e,e.querySelector('.review-stage-number'),e.querySelector('.review-stage-count')].map(x=>getComputedStyle(x).backgroundColor)"),
                                 ['rgb(255, 255, 255)']+['rgb(223, 234, 248)']*2)
                for period in ('today','this_week','all','month'):
                    page.locator('#myProgressMenu>summary').click()
                    page.locator(f'[data-progress-period={period}]').click()
                    expect(metrics.locator('.review-stage-count')).to_have_text(['0','1','2','0','3'])
                page.evaluate('openMyMistakes()')
                review=tabs.get_by_role('button',name='복습 1',exact=True)
                saved=tabs.get_by_role('button',name='Archive 6',exact=True)
                returning=page.locator('.notebook-mistake-row').filter(has_text='I arrived late 1-0.')
                expect(review).to_have_attribute('aria-pressed','true')
                expect(page.locator('.notebook-mistake-row')).to_have_count(1)
                expect(returning).to_be_visible()
                stages.nth(2).click()
                expect(page.locator('.notebook-mistake-row')).to_have_count(2)
                expect(page.locator('.notebook-mistake-row').first.locator('.notebook-practice-heading')).to_contain_text('③ Retain')
                saved.click()
                expect(saved).to_have_attribute('aria-pressed','true')
                expect(page.locator('.mistake-stage-tracker .review-stage-button[aria-pressed=true]')).to_have_count(0)
                expect(returning).to_be_visible()
                stages.nth(4).click()
                expect(page.locator('.notebook-mistake-row')).to_have_count(3)
                for row in page.locator('.notebook-mistake-row').all():
                    expect(row.locator('.notebook-practice-heading')).to_contain_text('⑤ Remembered')
                review.click()
                expect(review).to_have_attribute('aria-pressed','true')
                expect(returning).to_be_visible()
                self.assertEqual(len(writes),1)
                page.remove_listener('request',observe_mistakes)
                page.locator('#learningToolsClose').click()
                expect(page.locator('.learning-task-recent .learning-task-row')).to_have_count(2)
                expect(page.locator('.learning-task-completed .learning-task-row')).to_have_count(3)
                geometry('#learningTasks')
                page.locator('#learningTasks').scroll_into_view_if_needed()
                if screenshots:page.locator('#learningTasks').screenshot(path=str(Path(screenshots)/'todo-desktop.png'),animations='disabled')
                page.set_viewport_size({'width':390,'height':844})
                page.locator('#learningTasks').scroll_into_view_if_needed()
                if screenshots:page.locator('#learningTasks').screenshot(path=str(Path(screenshots)/'todo-mobile.png'),animations='disabled')
                page.set_viewport_size({'width':1366,'height':900})
                page.evaluate("openMaterials()")
                expect(page.locator('#studentMaterialsList .material-month-heading')).to_have_count(2)
                expect(page.locator('#studentMaterialPreview .material-reading-text')).to_be_visible()
                self.assertTrue(page.locator('#studentMaterialPreview').evaluate("e=>e.querySelector('.source-study-material').compareDocumentPosition(e.querySelector('.material-reading-text'))&Node.DOCUMENT_POSITION_PRECEDING"))
                material=page.locator('#studentMaterialPreview')
                expect(material.get_by_role('button',name='Reader',exact=True)).to_have_count(0)
                expect(material.locator('.source-study-player')).to_be_empty()
                shadow=material.get_by_role('button',name='Shadowing',exact=True)
                shadow.click()
                material.locator('.reader-dock-settings>summary').click()
                material.locator('.study-mode-switch').click()
                expect(material.locator('.read-inline')).to_be_visible()
                shadow.click()
                select_words(material.locator('.material-reading-text'), 'a good day')
                shadow.click()
                expect(shadow).to_have_attribute('aria-pressed','true')
                expect(material.locator('.shadow-inline .learning-passage')).to_have_text('a good day')
                geometry('#studentMaterialsPage',shadow)
                shadow.click()
                expect(shadow).to_have_attribute('aria-pressed','false')
                expect(material.locator('.source-study-player')).to_be_empty()
                page.locator('#studentMaterialsSearch').fill('Work')
                expect(page.locator('#studentMaterialsList .teacher-list-row')).to_have_count(1)
                expect(page.locator('#studentMaterialPreview h3').first).to_have_text('Everyday English: Work')
                page.evaluate("view('myLessons',false,{learningTab:'vocab'});selectNotebookPane('vocab')")
                page.evaluate("openMaterials()")
                expect(page.locator('#studentMaterialsSearch')).to_have_value('Work')
                expect(page.locator('#studentMaterialPreview h3').first).to_have_text('Everyday English: Work')
                page.locator('#studentMaterialsSearch').fill('')
                expect(page.locator('#studentMaterialsList .teacher-list-row')).to_have_count(3)
                geometry('#studentMaterialsPage',shadow)
                capture('materials-desktop','#studentMaterialsPage')
                page.set_viewport_size({'width':390,'height':844})
                page.locator('#studentMaterialsList .teacher-list-row').first.click()
                expect(page.locator('#studentMaterialsPage')).to_have_class(re.compile(r'learning-list-collapsed'))
                # The list collapses before its detail request finishes. Let the selected
                # material render before replacing it with the attachment fixtures below.
                expect(material.locator('.material-reading-text')).to_contain_text('a good day')
                capture('materials-mobile','#studentMaterialsPage')
                # Real authenticated import: mixed material retains authored practice;
                # file-only material opens the same Reader immediately. Use valid
                # TXT/DOCX bytes, not a fake document-preview response.
                import base64
                from io import BytesIO
                from zipfile import ZipFile
                output=BytesIO()
                with ZipFile(output,'w') as archive:
                    archive.writestr('word/document.xml',
                        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Try a quiet afternoon.</w:t></w:r></w:p></w:body></w:document>')
                fixtures=(('txt','Start with a quiet morning.',b'Start with a quiet morning.','Lesson introduction.'),
                          ('docx','Try a quiet afternoon.',output.getvalue(),''))
                with studio.db() as c:
                    for ext,expected,raw,body in fixtures:
                        studio.studio_save(c,'lesson_material','learner',dict(
                            title='Sample '+ext.upper(),text=body,lesson_date='2026-12-20',
                            lesson_start='10:00',updated=time.time(),
                            attachment=dict(name='Sample.'+ext,data=base64.b64encode(raw).decode())), 'sample-'+ext)
                for ext,expected,raw,body in fixtures:
                    page.evaluate("openMaterials()")
                    page.evaluate("setLearningListCollapsed(document.querySelector('#studentMaterialsPage'),false)")
                    row=page.locator('#studentMaterialsList .teacher-list-row').filter(has_text='Sample '+ext.upper())
                    expect(row).to_be_visible()
                    row.click()
                    if body:
                        expect(material.locator('.material-reading-text')).to_have_text(body)
                        expect(material.locator('.source-study-material')).to_have_count(1)
                        check_practice(material.locator('.source-study-material'))
                        expect(material.locator('.material-reading-text')).to_have_count(1)
                        expect(material.locator('.pdf-study,.material-docx-preview,.teacher-attachment-study')).to_have_count(0)
                        material.get_by_role('button',name='Sample.'+ext+' · Reader').click()
                    expect(page.locator('#teacherReaderPage')).to_be_visible()
                    expect(page.locator('#readerPaper')).to_contain_text(expected)
                    expect(page.locator('#readerStatus')).to_contain_text('비공개로 저장되었습니다')
                    expect(material.locator('.pdf-study,.material-docx-preview')).to_have_count(0)
                page.evaluate("openMaterials()")
                expect(material.locator('.lesson-document-open')).to_be_visible()
                page.set_viewport_size({'width':1366,'height':900})
                page.evaluate('''()=>{
                    const host=document.createElement('article'),body=document.createElement('div');
                    host.id='lesson-test';document.querySelector('#studentMaterialPreview').append(host);
                    host.append(body);body.innerHTML='<p data-lesson-speech>Listen to the first sentence. Try the second one.</p>';
                    mountLessonNoteSpeech(host,{},'Lesson Notes',body);
                }''')
                note=page.locator('#lesson-test')
                toggle=note.get_by_role('button',name='Shadowing',exact=True)
                toggle.click()
                note.locator('.reader-dock-settings>summary').click()
                note.locator('.study-mode-switch').click()
                expect(note.locator('.read-inline')).to_be_visible()
                expect(note.locator('.shadow-inline')).to_have_count(0)
                toggle.click()
                select_words(note.locator('[data-lesson-speech]'), 'Try the second one.')
                toggle.click()
                expect(note.locator('.shadow-inline .learning-passage')).to_have_text('Try the second one.')
                geometry('#lesson-test',toggle)
                toggle.click()
                expect(toggle).to_be_visible()
                expect(toggle).to_have_attribute('aria-pressed','false')
                expect(note.locator('.source-study-player')).to_be_empty()
                page.evaluate('''()=>{
                    const target=document.createElement('div');
                    target.id='my-notes-test';document.querySelector('#lesson-test').after(target);
                    paintMaterialStudentNotes(target,[{created:1,expression:'My Notes',meaning:'This is my note.'}]);
                }''')
                check_practice(page.locator('#my-notes-test'))
                page.evaluate("view('studentJournalPage')")
                editor=page.get_by_role('textbox',name='영어 일기',exact=True)
                expect(editor).to_be_visible()
                editor.fill('Today, I took a moment to appreciate the small things in life. '*30)
                page.get_by_label('공개 범위',exact=True).select_option('private')
                page.get_by_role('button',name='저장',exact=True).click()
                # Navigation is guarded while the manual save is still in flight.
                expect(page.locator('#studentJournalPage .journal-published>p')).to_have_text('저장되었습니다.')
                page.locator('#studentJournalPage .journal-card-heading').first.click()
                expect(editor).to_be_visible()
                capture('journal-desktop','#studentJournalPage')
                # Cursor bookmark restoration is session-local and never saves text separately.
                editor.evaluate("""e=>{e.focus();const r=document.createRange();r.setStart(e.firstChild,10);r.collapse(true);const s=getSelection();s.removeAllRanges();s.addRange(r);e.dispatchEvent(new KeyboardEvent('keyup'))}""")
                page.evaluate("view('myLessons')")
                page.wait_for_function("currentStudioView==='myLessons'")
                page.evaluate("view('studentJournalPage',false,{journalPane:'resume'})")
                expect(editor).to_be_visible()
                page.wait_for_function("getSelection()?.anchorOffset===10 && getSelection()?.anchorNode?.parentElement?.closest('.diary-rich-editor')")
                journal_launch=page.locator('#studentJournalPage .journal-practice-toggle')
                journal_shadow=page.locator('#studentJournalPage .journal-lesson>.journal-switch .study-shadow-toggle')
                journal_launch.click()
                geometry('#studentJournalPage .journal-lesson',journal_shadow)
                journal_launch.click()
                expect(journal_shadow).to_be_hidden()
                page.set_viewport_size({'width':390,'height':844});capture('journal-mobile','#studentJournalPage')
                page.get_by_label('공개 범위',exact=True).select_option('public')
                page.get_by_role('button',name='게시하기',exact=True).click()
                expect(page.locator('.journal-published')).to_contain_text('전체 공개')
                page.evaluate(OPEN_SHARED_JOURNAL)
                post=page.locator('#sevenBeatitudesFeed .diary-feed-post').first
                expect(post).to_be_visible()
                expect(post.locator('.journal-folded')).to_have_count(1)
                expect(post.get_by_role('button',name='Reader',exact=True)).to_have_count(0)
                expect(post.locator('.notebook-selection-tools')).to_be_hidden()
                expect(post.locator('.notebook-bookmark')).to_be_hidden()
                post.get_by_role('button',name='게시글 더보기').click()
                expect(post.locator('.post-options .notebook-bookmark')).to_have_text('스크랩')
                expect(post.locator('.journal-unfold')).to_have_css('border-top-width','0px')
                post.get_by_role('button',name='Shadowing',exact=True).click()
                expect(post.locator('.journal-folded')).to_have_count(0)
                expect(post.locator('.source-study-player .shadow-inline')).to_be_visible()
                expect(post.locator('.post-options')).to_be_hidden()
                post.get_by_role('button',name='게시글 더보기').click()
                post.get_by_role('button',name='Shadowing',exact=True).click()
                expect(post.locator('.source-study-player')).to_be_empty()
                select_words(post.locator('.journal-shared-text'),'Today')
                add_word=post.get_by_role('button',name='단어장에 추가',exact=True)
                expect(add_word.locator('svg')).to_be_visible()
                self.assertEqual(add_word.evaluate("b=>getComputedStyle(b,'::before').content"),'"+"')
                add_word.click()
                expect(page.locator('.notebook-save-dialog input')).to_have_value('Today')
                page.locator('.notebook-save-dialog').get_by_role('button',name='취소').click()
                page.evaluate('getSelection().removeAllRanges()')
                expect(post.locator('.notebook-selection-tools')).to_be_hidden()
                capture('board-mobile','#sevenBeatitudesFeed')
                page.set_viewport_size({'width':1366,'height':900});capture('board-desktop','#sevenBeatitudesFeed')
                page.evaluate("view('teacherReaderPage')")
                # Returning to Reader resumes the imported lesson document. The add
                # menu belongs to the library, not to the reading workspace.
                expect(page.locator('#readerPaper')).to_contain_text('Try a quiet afternoon.')
                page.locator('#readerLibraryOpen').click()
                expect(page.locator('#readerLibrary')).to_be_visible()
                page.locator('#readerAddToggle').click()
                expect(page.locator('#readerEntryOpen')).to_be_visible()
                page.locator('#readerEntryOpen').click()
                expect(page.locator('#readerEntrySave')).to_be_visible()
                page.locator('#readerText').fill('Take a moment to read carefully.\n\nPractice at your own pace. '*10)
                page.locator('#readerLoadText').click()
                expect(page.locator('#readerPaper')).to_be_visible()
                capture('reader-desktop','#teacherReaderPage')
                page.set_viewport_size({'width':390,'height':844});capture('reader-mobile','#teacherReaderPage')
                self.assertEqual(errors,[])

    def test_journal_borders_and_stickers_autosave_in_the_document(self):
        """Real editor, account-scoped API and document restoration, with synthetic content."""
        import time
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('decor','Writer','decor@example.org','','unused',time.time(),1,studio.POLICY_VERSION))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='decor',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True) as browser:
                page=browser.new_page(service_workers='block')
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                errors=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                def open_editor():
                    page.goto(origin,wait_until='domcontentloaded')
                    page.wait_for_function("!!window.studentJournal && qaIdentity()==='student:decor'")
                    page.evaluate("view('studentJournalPage')")
                    expect(editor).to_be_visible()
                def button(label):
                    return page.get_by_role('button',name=label,exact=True)
                editor=page.get_by_role('textbox',name='영어 일기')
                paper=page.locator('.diary-rich-wrap')
                open_editor()
                expect(page.locator('.diary-rich-toolbar')).to_be_visible()
                expect(page.locator('.journal-attachments .journal-media-action')).to_have_text(['사진','음악','다꾸','사전'])
                for w,h,size in [(320,720,100),(390,844,100),(667,375,100),(768,1024,125),(1366,900,200),(1366,900,100)]:
                    page.set_viewport_size(dict(width=w,height=h))
                    page.evaluate("size=>{document.documentElement.style.fontSize=size+'%';scrollTo(0,0)}",size)
                    if not page.locator('.diary-rich-toolbar').is_visible():
                        page.locator('.journal-format>summary').click()
                    for trigger,selector in [('다꾸','.journal-decor-panel'),('스티커','.journal-sticker-panel'),('Mood','.journal-mood-panel')]:
                        action=button(trigger)
                        action.scroll_into_view_if_needed()
                        before=editor.bounding_box()['y']
                        action.click()
                        panel=page.locator(selector)
                        expect(panel).to_be_visible()
                        if trigger=='다꾸':
                            # Drawing, eighteen papers and nine sets, without opening anything.
                            expect(panel.locator('button:visible')).to_have_count(28)
                        elif trigger=='스티커':
                            for pack in ('수채화','빈티지','테이프','메모지','글자','스탬프','소품','일상','자연','카페','운동','구기','수영장','바다','여행','축하','캐릭터','움직임'):
                                button(pack).click()
                                expect(panel.locator('.journal-sticker-choice:visible')).to_have_count(6)
                        else:
                            expect(panel.locator('button:visible')).to_have_count(18)
                        self.assertAlmostEqual(editor.bounding_box()['y'],before,delta=1)
                        self.assertTrue(panel.evaluate("""p=>{
                            const rect=p.getBoundingClientRect();
                            return rect.left>=0 && rect.right<=innerWidth+1 && rect.bottom<=innerHeight+1
                                && p.scrollWidth<=p.clientWidth+1 && getComputedStyle(p).padding==='1px'
                                && document.documentElement.scrollWidth<=innerWidth+1
                                && [...p.querySelectorAll('button:not([hidden])')].filter(b=>b.getClientRects().length).every(b=>b.offsetHeight>=44 && b.scrollWidth<=b.clientWidth+1)
                        }"""),(w,trigger))
                        page.keyboard.press('Escape')
                        expect(action).to_be_focused()
                        expect(panel).to_be_hidden()
                button('다꾸').click()
                button('들꽃').click()
                button('Mood').click()
                button('Reflective').click()
                expect(button('Mood · Reflective')).to_be_visible()
                # Draw by hand, frame the picture, then remove it again.
                button('다꾸').click()
                button('직접 그리기').click()
                sketch=page.locator('.journal-sketch')
                expect(button('일기에 붙이기')).to_be_disabled()
                box=sketch.locator('canvas').bounding_box()
                page.mouse.move(box['x']+40,box['y']+40);page.mouse.down()
                page.mouse.move(box['x']+160,box['y']+110,steps=6);page.mouse.up()
                self.assertTrue(sketch.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                button('일기에 붙이기').click()
                expect(sketch).to_be_hidden()
                drawing=editor.locator('img[data-journal-photo]')
                expect(drawing).to_have_count(1)
                self.assertTrue(drawing.get_attribute('src').startswith('data:image/png;base64,'))
                button('장식 메뉴').click()
                button('폴라로이드').click()
                expect(drawing).to_have_attribute('data-journal-frame','polaroid')
                from studio_diary_rich import clean_diary_rich
                self.assertIn('data-journal-frame="polaroid"',clean_diary_rich([editor.evaluate('e=>e.innerHTML'),''])[0])
                button('선택 항목 삭제').click()
                expect(drawing).to_have_count(0)
                for paper_name in ('줄 노트','모눈 노트','도트 노트','링 노트','편지지','잎사귀','노을','밤하늘','신문지','크래프트','들꽃'):
                    button('다꾸').click()
                    button(paper_name).click()
                    self.assertNotEqual(page.evaluate("[document.querySelector('.diary-rich-wrap'),document.querySelector('.diary-rich-editor')].map(e=>getComputedStyle(e).backgroundImage+getComputedStyle(e).backgroundColor).join()"),'')
                if not page.locator('.diary-rich-toolbar').is_visible():
                    page.locator('.journal-format>summary').click()
                button('스티커').click()
                button('테이프').click()
                button('도트 테이프').click()
                button('장식 메뉴').click()
                button('복제').click()
                expect(editor.locator('[data-journal-sticker=tape-lavender]')).to_have_count(2)
                button('선택 항목 삭제').click()
                editor.locator('[data-journal-sticker=tape-lavender]').click()
                button('선택 항목 삭제').click()
                expect(editor.locator('[data-journal-sticker=tape-lavender]')).to_have_count(0)
                button('스티커').click()
                button('움직임').click()
                button('폴짝 토끼').click()
                sticker=editor.locator('[data-journal-sticker=bounce]')
                expect(sticker).to_have_count(1)
                self.assertTrue(87<=sticker.bounding_box()['width']<=121)
                expect(paper).to_have_attribute('data-journal-layout','wildflower')
                expect(page.locator('.diary-save-status')).to_contain_text('본문을 입력하면')
                self.assertEqual(client.get('/api/student/diary').json['items'],[])
                editor.press('End')
                page.keyboard.insert_text('After the rain, the whole street smelled like pine.')
                editor.press('Enter')
                page.keyboard.insert_text('I took the long way home. '*38)
                expect(page.locator('.diary-save-status')).to_have_text('자동 저장됨')
                expect(page.locator('.journal-media-overlay')).to_be_hidden()
                # Exercise wider fallback text as well as the regular Korean font.
                for width,spacing in ((320,0),(320,2),(390,0),(667,0),(844,0),(1366,0)):
                    page.set_viewport_size(dict(width=width,height=850))
                    page.locator('.diary-date-row button.primary').evaluate(
                        "(b,n)=>b.style.setProperty('letter-spacing',n?n+'px':'','important')",spacing)
                    geometry=page.locator('.diary-editor-heading').evaluate("""row=>{
                        const bounds=e=>e.getBoundingClientRect();
                        const focus=bounds(row.querySelector('.journal-writing-focus'));
                        const date=bounds(row.querySelector('.journal-date-picker'));
                        const add=bounds(row.querySelector('button.primary'));
                        return {right:bounds(row).right,focus,date,add};
                    }""")
                    focus,date,add=map(geometry.get,('focus','date','add'))
                    self.assertLess(abs(focus['right']-geometry['right']),1,(width,geometry))
                    self.assertGreaterEqual(focus['left'],add['right'],(width,geometry))
                    self.assertGreaterEqual(add['left'],date['right'],(width,geometry))
                    for field in (focus,date):
                        self.assertLess(abs(field['top']-add['top']),1,(width,geometry))
                    self.assertTrue(page.locator('.journal-correction-actions').evaluate("""row=>{
                        const ai=row.querySelector('.diary-ai-correction:not([hidden])').getBoundingClientRect();
                        const practice=row.querySelector('.journal-practice-toggle').getBoundingClientRect();
                        const speak=row.querySelector('.journal-pronunciation').getBoundingClientRect();
                        return speak.left-ai.right>=5 && speak.left-ai.right<=9 && practice.left-speak.right>=5 && Math.abs(practice.top-ai.top)<1 && Math.abs(speak.top-ai.top)<1
                            && Math.min(practice.width,practice.height,ai.height)>=44
                            && practice.right<=innerWidth && row.scrollWidth<=row.clientWidth+1;
                    }"""),width)
                    self.assertTrue(page.locator('.diary-study-actions').evaluate("""row=>{
                        const boxes=[...row.querySelectorAll('.journal-save-controls :is(button,select)')].map(e=>e.getBoundingClientRect());
                        return boxes.every(r=>r.height>=44&&Math.abs(r.top-boxes[0].top)<1)
                            && [...row.querySelectorAll('button')].filter(b=>b.offsetWidth).every(b=>b.scrollWidth<=b.clientWidth+1)
                            && row.scrollWidth<=row.clientWidth+1 && document.documentElement.scrollWidth<=innerWidth+1;
                    }"""),width)
                button('다꾸').click()
                button('편지지').click()
                expect(page.locator('.diary-save-status')).to_have_text('자동 저장됨')
                saved=client.get('/api/student/diary').json['items'][0]
                self.assertEqual(saved['design']['layout'],'airmail')
                self.assertEqual(saved['design']['mood'],'thoughtful')
                self.assertIn('data-journal-sticker="bounce"',saved['rich'][0])
                self.assertNotIn('data-journal-size',saved['rich'][0])
                self.assertEqual(saved['visibility'],'private')
                open_editor()
                expect(paper).to_have_attribute('data-journal-layout','airmail')
                expect(paper).to_have_css('border-top-style','solid')
                expect(button('Mood · Reflective')).to_be_visible()
                button('Mood · Reflective').click()
                button('Reflective').click()
                expect(button('Mood')).to_be_visible()
                expect(page.locator('.diary-save-status')).to_have_text('자동 저장됨')
                self.assertNotIn('mood',client.get('/api/student/diary').json['items'][0]['design'])
                expect(sticker).to_have_count(1)
                self.assertTrue(87<=sticker.bounding_box()['width']<=121)
                expect(editor).to_contain_text('I took the long way home.')
                self.assertTrue(editor.evaluate("e=>e.clientHeight>=e.scrollHeight-1"))
                # Practice moves the same decorated document. Writing focus must restore it.
                page.set_viewport_size(dict(width=390,height=720))
                practice=page.locator('.journal-practice-toggle')
                practice.click()
                expect(practice).to_have_attribute('aria-expanded','true')
                expect(page.locator('.journal-lesson>.journal-switch')).to_be_in_viewport(ratio=1)
                self.assertTrue(paper.evaluate("e=>e.classList.contains('journal-reading-mode')"))
                expect(page.locator('.diary-shadowing-section .diary-rich-wrap')).to_be_visible()
                button('집중 모드').click()
                expect(page.locator('.journal-lesson')).to_be_hidden()
                expect(page.locator('.diary-title-field textarea')).to_be_visible()
                self.assertFalse(paper.evaluate("e=>e.classList.contains('journal-reading-mode')"))
                expect(sticker).to_be_visible()
                button('집중 모드 끝내기').click()
                expect(practice).to_have_attribute('aria-expanded','false')
                page.set_viewport_size(dict(width=1366,height=850))
                expect(paper).to_have_attribute('data-journal-layout','airmail')
                button('다꾸').click()
                expect(button('편지지')).to_have_attribute('aria-pressed','true')
                page.keyboard.press('Escape')
                page.locator('.blessing-subnav button').nth(1).click()
                button('갤러리').click()
                expect(page.locator('.journal-original')).to_have_attribute('data-journal-layout','airmail')
                expect(page.locator('.journal-original [data-journal-sticker=bounce]')).to_have_count(1)
                shown=page.locator('.journal-original [data-journal-sticker=bounce]')
                self.assertTrue(87<=shown.bounding_box()['width']<=121)
                expect(page.locator('.journal-original .journal-sticker-resize')).to_have_count(0)
                self.assertEqual(errors,[])

    def test_journal_sets_tapes_and_memos_never_cover_the_writing(self):
        """Real page and API: one-tap sets, stretching tape, memo writing and the saved gallery."""
        import time
        words='Today I walked by the river after class. '*9
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('sets','Writer','sets@example.org','','unused',time.time(),1,studio.POLICY_VERSION))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='sets',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True) as browser:
                page=browser.new_page(service_workers='block',viewport=dict(width=390,height=844))
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                errors=[]
                page.on('pageerror',lambda error:errors.append(str(error)))
                page.goto(origin,wait_until='domcontentloaded')
                page.wait_for_function("!!window.studentJournal && qaIdentity()==='student:sets'")
                page.evaluate("view('studentJournalPage')")
                button=lambda label:page.get_by_role('button',name=label,exact=True)
                editor=page.get_by_role('textbox',name='영어 일기')
                paper=page.locator('.diary-rich-wrap')
                editor.click()
                page.keyboard.insert_text(words)
                clear="""ed=>{
                    const lines=[...ed.childNodes].filter(n=>n.nodeType===3).flatMap(n=>{
                        const range=document.createRange();range.selectNode(n);return [...range.getClientRects()];
                    }).filter(r=>r.width>1),page=ed.getBoundingClientRect();
                    // No line may be squeezed into a strip of single letters.
                    if(lines.filter(r=>r.width<40&&r.width>6).length>2)return false;
                    return [...ed.querySelectorAll('[data-journal-sticker]')].every(mark=>{
                        const r=mark.getBoundingClientRect();
                        return r.left>=page.left-1&&r.right<=page.right+1&&r.bottom<=page.bottom+1&&
                            lines.every(l=>r.top>=l.bottom-3||r.bottom<=l.top+3||r.left>=l.right-1||r.right<=l.left+1);
                    });
                }"""
                sets=(('들꽃 산책','wildflower'),('숲속 티켓','eucalyptus'),('노을 편지','sunset'),('콜라주','news'),('수영하는 날','pool'),('바다 산책','sea'),('운동 일기','track'),('별밤','night'),('공부 노트','ringnote'))
                for name,layout in sets:
                    button('다꾸').click();button(name).click()
                    expect(paper).to_have_attribute('data-journal-layout',layout)
                    # Another set replaces the previous one.
                    expect(editor.locator('[data-journal-sticker]')).to_have_count(4)
                    for width in (320,390,844,1366):
                        page.set_viewport_size(dict(width=width,height=844))
                        self.assertTrue(editor.evaluate(clear),(name,width))
                        self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'),(name,width))
                    page.set_viewport_size(dict(width=390,height=844))
                self.assertEqual(editor.evaluate('e=>e.textContent'),words)
                if not page.locator('.diary-rich-toolbar').is_visible():
                    page.locator('.journal-format>summary').click()
                button('실행 취소').click()
                expect(editor.locator('[data-journal-sticker=wc-moon]')).to_have_count(1)
                button('다시 실행').click()
                expect(editor.locator('[data-journal-sticker=pencil]')).to_have_count(1)
                # A memo sits beside the text and takes writing of its own.
                editor.press('ControlOrMeta+Home')
                button('스티커').click();button('메모지').click();button('떡메모지').click()
                field=page.get_by_role('textbox',name='메모에 쓰기')
                expect(field).to_be_visible()
                memo=editor.locator('[data-journal-sticker=memo-yellow]')
                field.fill('Buy "flowers"')
                expect(memo).to_have_attribute('data-journal-note','Buy "flowers"')
                expect(memo).to_have_accessible_name('떡메모지: Buy "flowers"')
                self.assertGreaterEqual(memo.evaluate("e=>parseFloat(getComputedStyle(e,'::after').fontSize)"),12)
                for width in (320,390,1366):
                    page.set_viewport_size(dict(width=width,height=844))
                    self.assertTrue(editor.evaluate(clear),width)
                page.set_viewport_size(dict(width=1366,height=900))
                self.assertEqual(editor.evaluate('e=>e.textContent'),words)
                # An ordinary sticker starts large, and the writing flows around it.
                editor.press('ControlOrMeta+Home')
                button('스티커').click();button('캐릭터').click();button('곰').click()
                bear=editor.locator('[data-journal-sticker=bear]')
                for width in (320,390,1366):
                    page.set_viewport_size(dict(width=width,height=844))
                    self.assertTrue(87<=bear.bounding_box()['width']<=121,width)
                    self.assertTrue(editor.evaluate(clear),width)
                self.assertEqual(editor.evaluate('e=>e.textContent'),words)
                # A tape grows along its length and keeps its height.
                editor.press('ControlOrMeta+End')
                button('스티커').click();button('테이프').click();button('체크 테이프').click()
                tape=editor.locator('[data-journal-stretch]').last
                before=tape.bounding_box()
                self.assertGreater(before['width'],before['height']*4)
                grip=tape.locator('.journal-sticker-resize')
                grip.scroll_into_view_if_needed()
                before,corner=tape.bounding_box(),grip.bounding_box()
                x,y=corner['x']+corner['width']/2,corner['y']+corner['height']/2
                page.mouse.move(x,y);page.mouse.down()
                page.mouse.move(x+(60 if x>before['x']+before['width']/2 else -60),y,steps=6);page.mouse.up()
                after=tape.bounding_box()
                self.assertAlmostEqual(after['width'],before['width']+120,delta=8)
                self.assertAlmostEqual(after['height'],before['height'],delta=2)
                expect(page.locator('.diary-save-status')).to_have_text('자동 저장됨')
                page.wait_for_function("()=>fetch('/api/student/diary').then(r=>r.json()).then(d=>/tape-peach/.test(d.items[0].rich[0]))")
                saved=client.get('/api/student/diary').json['items'][0]
                self.assertEqual(saved['original'].strip(),words.strip())
                self.assertIn('data-journal-note="Buy &quot;flowers&quot;"',saved['rich'][0])
                self.assertEqual(saved['design']['layout'],'ringnote')
                page.locator('.blessing-subnav button').nth(1).click()
                button('갤러리').click()
                shown=page.locator('.journal-original')
                expect(shown).to_have_attribute('data-journal-layout','ringnote')
                self.assertNotEqual(shown.evaluate('e=>getComputedStyle(e).backgroundImage'),'none')
                self.assertGreater(shown.evaluate('e=>parseFloat(getComputedStyle(e).borderLeftWidth)'),20)
                expect(shown.locator('[data-journal-sticker=memo-yellow]')).to_have_attribute('data-journal-note','Buy "flowers"')
                expect(shown.locator('[data-journal-stretch]')).to_have_count(1)
                # Pictures made for sharing draw every paper.
                pictures=page.evaluate("""async()=>{
                    const seen=[];
                    for(const layout of Object.keys(journalPapers)){
                        await loadJournalPaper(layout);
                        const canvas=document.createElement('canvas');
                        const pages=drawJournalCard(canvas,{text:'Hello',day:'2026-12-25',style:{layout,font:'serif',ratio:'post'}},0,.2);
                        seen.push([layout,pages,canvas.toDataURL().length]);
                    }
                    return seen;
                }""")
                self.assertEqual([pages for _,pages,_ in pictures],[1]*18)
                sizes={name:size for name,_,size in pictures}
                for name in ('wildflower','eucalyptus','sunset','night','news','craft','airmail','ringnote','pool','sea','aurora','snow','cherry','track'):
                    self.assertGreater(sizes[name],sizes['plain']*1.5,sizes)
                # Every painted sticker and paper has its file, and none is missing.
                self.assertEqual(page.evaluate("""async()=>{
                    const names=[...journalPaintedStickers,...Object.values(journalPaperArt),'wildflower-foot','eucalyptus-foot'];
                    const bad=await Promise.all(names.map(async n=>(await fetch(journalArtUrl(n))).ok?'':n));
                    return bad.filter(Boolean);
                }"""),[])
                # Small labels keep their words on the label itself.
                self.assertTrue(page.evaluate("""()=>Object.keys(journalMemos).every(id=>{
                    const box=document.createElement('div');box.className='journal-rich-fragment';box.style.width='600px';document.body.append(box);
                    const mark=journalSticker(id);journalMemoText(mark,'2026. 12. 25');box.append(mark);
                    const css=getComputedStyle(mark,'::after'),r=mark.getBoundingClientRect();
                    const fits=getComputedStyle(mark,'::before').backgroundSize.startsWith('100%')&&parseFloat(css.height)<=r.height*1.05+1&&parseFloat(css.fontSize)>=11;
                    box.remove();return fits;
                })"""))
                self.assertEqual(errors,[])

    def test_comparison_edits_the_original_and_applies_corrections(self):
        """Before and After stay separate. Stickers, formatting, undo and autosave survive both edits."""
        import time
        original='I want to improve in my work.\nIt is part of thd plan.'
        corrected='I want to improve my work.\nIt is part of the plan.'
        rich=('<div>I want to <b>improve</b> in my <span data-journal-sticker="cake" data-journal-size="120"></span>work.</div>'
              '<div>It is part of <span style="color: rgb(161, 61, 69);">thd</span> <span data-journal-sticker="bounce"></span>plan.</div>')
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('compare','Writer','compare@example.org','','unused',time.time(),1,studio.POLICY_VERSION))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='compare',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            day=client.get('/api/student/diary').json['today']
            headers={'X-Booking-Request':'1'}
            response=client.post('/api/student/diary',json=dict(action='save',day=day,original=original,rich=[rich,'']),headers=headers)
            self.assertEqual(response.status_code,200,response.json)
            with studio.db() as c:
                c.execute('UPDATE private_diary SET corrected=?,feedback=? WHERE owner=?',(corrected,'[필수 교정] thd → the\n철자예요.','compare'))
            stored=lambda:client.get('/api/student/diary').json['items'][0]
            with pw.chromium.launch(headless=True) as browser:
                for width,height in ((390,844),(820,1180),(1366,900)):
                    with self.subTest(width=width):
                        page=browser.new_page(viewport=dict(width=width,height=height),service_workers='block')
                        page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                        page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
                        page.goto(origin,wait_until='domcontentloaded')
                        page.wait_for_function("!!window.studentJournal && qaIdentity()==='student:compare'")
                        page.evaluate("view('studentJournalPage')")
                        button=lambda label:page.get_by_role('button',name=label,exact=True)
                        status=page.locator('.diary-save-status')
                        editor=page.get_by_role('textbox',name='영어 일기')
                        before,after=page.locator('.journal-compare-original'),page.locator('.journal-compare-changes')
                        red,green=before.locator('del'),after.locator('.journal-diff ins')
                        expect(page.locator('[data-version]')).to_have_text(['내가 쓴 글','달라진 부분','다듬은 글'])
                        # Tabs, correction views and 새 일기 each carry one tinted icon on a single line.
                        expect(page.locator('.blessing-subnav>button')).to_have_count(3)
                        self.assertTrue(page.evaluate('''()=>[...document.querySelectorAll('.blessing-subnav>button,[data-version],.diary-date-row>button.primary')].every(e=>{
                            const tile=e.querySelectorAll('.journal-button-icon');
                            return tile.length===1&&getComputedStyle(tile[0]).backgroundColor!=='rgba(0, 0, 0, 0)'&&e.offsetHeight<=46&&e.scrollWidth<=e.clientWidth+1;
                        })'''),width)
                        button('달라진 부분').click()
                        expect(red).to_have_text(['in','d'])
                        expect(green).to_have_text(['e'])
                        expect(red.first).to_have_css('background-color','rgb(255, 229, 229)')
                        expect(green.first).to_have_css('background-color','rgb(219, 232, 251)')
                        self.assertEqual(stored()['original'],original)
                        self.assertTrue(page.evaluate('''()=>{
                            const box=s=>document.querySelector(s).getBoundingClientRect();
                            const pane=box('.journal-compare-original'),edit=box('.journal-compare-edit'),title=box('.journal-compare-original .journal-compare-word');
                            const other=box('.journal-compare-changes'),apply=box('.journal-compare-apply');
                            return edit.width>=44&&edit.height>=44&&edit.right<=pane.right&&edit.right>=pane.right-12&&edit.top>=pane.top&&edit.left>title.right
                                &&apply.height>=44&&apply.right<=other.right&&apply.right>=other.right-20&&other.bottom-apply.bottom<=20
                                &&(pane.right<=other.left||pane.bottom<=other.top)&&document.documentElement.scrollWidth<=innerWidth+1;
                        }'''),width)
                        # Practice reads the corrected text, so both edits step aside.
                        page.locator('.journal-practice-toggle').click()
                        expect(button('원문 수정')).to_be_hidden()
                        expect(button('모두 적용하기')).to_be_hidden()
                        expect(page.locator('.journal-fix-apply').first).to_be_hidden()
                        expect(page.locator('.journal-fixes')).to_contain_text('철자예요.')
                        page.locator('.journal-practice-toggle').click()
                        # Edit the original in place. The marks follow the typing.
                        button('원문 수정').click()
                        expect(editor).to_be_focused()
                        expect(before.locator('[data-journal-sticker]')).to_have_count(2)
                        marks="Array.from(CSS.highlights.get('journal-correction')||[],r=>r.toString())"
                        self.assertEqual(page.evaluate(marks),['in','d'])
                        page.evaluate('''()=>{
                            const text=document.querySelector('.journal-compare-original .diary-rich-editor span[style*=color]').firstChild;
                            getSelection().setBaseAndExtent(text,2,text,3);
                        }''')
                        page.keyboard.insert_text('e')
                        self.assertEqual(page.evaluate(marks),['in'])
                        expect(green).to_have_count(0)
                        expect(status).to_have_text('자동 저장됨')
                        self.assertEqual(stored()['original'],original.replace('thd','the'))
                        # The saved entry has no stored correction now, but the comparison stays open.
                        expect(editor).to_be_focused()
                        expect(after.locator('.journal-diff')).to_contain_text('It is part of the plan.')
                        button('원문 수정 완료').click()
                        expect(red).to_have_text(['in'])
                        expect(editor).to_be_hidden()
                        # Leaving and coming back keeps the comparison, including what is left to do.
                        page.reload(wait_until='domcontentloaded')
                        page.wait_for_function("!!window.studentJournal && qaIdentity()==='student:compare'")
                        page.evaluate("view('studentJournalPage')")
                        button('달라진 부분').click()
                        expect(red).to_have_text(['in'])
                        rows=page.locator('.journal-fix')
                        left=page.locator('.journal-fix-status')
                        expect(rows).to_have_count(2)
                        expect(rows.nth(0).locator('.journal-fix-change')).to_have_text('in→빼기')
                        expect(rows.nth(1).locator('.journal-fix-change')).to_have_text('thd→the')
                        expect(rows.nth(1)).to_contain_text('철자예요.')
                        expect(rows.nth(1)).to_contain_text('적용했어요')
                        expect(left).to_have_text('1개 남음')
                        # One Learning Points box, below After and nowhere else.
                        expect(page.get_by_role('heading',name='Learning Points')).to_have_count(1)
                        expect(after.locator('.journal-learning-points')).to_have_count(0)
                        expect(page.locator('.journal-learning-points')).to_be_visible()
                        self.assertTrue(page.evaluate('''()=>{
                            const box=e=>e.getBoundingClientRect(),find=s=>document.querySelector(s);
                            const after=box(find('.journal-compare-changes')),points=find('.journal-learning-points');
                            const cards=[...points.querySelectorAll('.journal-fix')],paint=e=>getComputedStyle(e).backgroundColor;
                            return box(points).top>=after.bottom&&Math.abs(box(points).right-after.right)<=1
                                &&cards.every(card=>paint(card)!==paint(points))&&Math.abs(box(cards[1]).top-box(cards[0]).bottom)<=1;
                        }'''),width)
                        for tab in ('내가 쓴 글','다듬은 글'):
                            button(tab).click()
                            expect(page.locator('.journal-learning-points')).to_be_hidden()
                        button('달라진 부분').click()
                        # Taking one correction back leaves the other alone.
                        button('실행 취소: thd → the').click()
                        expect(red).to_have_text(['in','d'])
                        expect(left).to_have_text('2개 남음')
                        button('그대로 두기: in → 빼기').click()
                        expect(rows.nth(0)).to_contain_text('그대로 뒀어요')
                        expect(red).to_have_text(['d'])
                        expect(left).to_have_text('1개 남음')
                        expect(status).to_have_text('자동 저장됨')
                        self.assertEqual(stored()['comparison']['kept'],['4:4:in'])
                        # Accepting everything respects the choice to keep one.
                        self.assertTrue(page.evaluate('''()=>[...document.querySelectorAll('.journal-fixes button,.journal-compare-actions button')]
                            .filter(b=>b.offsetWidth).every(b=>b.offsetHeight>=44&&b.scrollWidth<=b.clientWidth+1)
                            &&document.documentElement.scrollWidth<=innerWidth+1'''),width)
                        button('모두 적용하기').click()
                        expect(left).to_have_text('모두 확인했어요')
                        expect(status).to_have_text('자동 저장됨')
                        self.assertEqual(stored()['original'],original.replace('thd','the'))
                        button('모두 실행 취소').click()
                        expect(left).to_have_text('1개 남음')
                        button('실행 취소: in → 빼기').click()
                        expect(left).to_have_text('2개 남음')
                        button('적용: in → 빼기').click()
                        expect(red).to_have_text(['d'])
                        # A sentence written later is never treated as something to remove.
                        button('원문 수정').click()
                        editor.press('Control+End')
                        page.keyboard.insert_text(' See you soon.')
                        button('원문 수정 완료').click()
                        expect(left).to_have_text('1개 남음')
                        button('적용: thd → the').click()
                        expect(left).to_have_text('모두 확인했어요')
                        expect(status).to_have_text('자동 저장됨')
                        saved=stored()
                        self.assertEqual(saved['original'],corrected+' See you soon.')
                        self.assertEqual(saved['corrected'],'')
                        # Its explanation can still be saved after the correction was accepted.
                        note=rows.nth(1).locator('.journal-issue-save')
                        expect(note).to_have_count(1)
                        if width==390:
                            note.click()
                        expect(note).to_have_accessible_name('오답노트 저장됨')
                        for part in ('<b>improve</b>','data-journal-sticker="cake"','data-journal-sticker="bounce"','rgb(161, 61, 69)'):
                            self.assertIn(part,saved['rich'][0])
                        # The ordinary undo button also takes back the last accepted correction.
                        button('내가 쓴 글').click()
                        if not page.locator('.diary-rich-toolbar').is_visible():
                            page.locator('.journal-format>summary').click()
                        button('실행 취소').click()
                        expect(editor).to_contain_text('It is part of thd plan. See you soon.')
                        expect(status).to_have_text('자동 저장됨')
                        # Replacing the whole entry retires the comparison.
                        editor.fill('Something completely different today.')
                        expect(button('달라진 부분')).to_be_hidden()
                        expect(status).to_have_text('자동 저장됨')
                        self.assertNotIn('comparison',stored())
                        self.assertEqual(errors,[])
                        page.close()
                        client.post('/api/student/diary',json=dict(action='save',day=day,entry_id=stored()['entry_id'],original=original,rich=[rich,'']),headers=headers)
                        self.assertEqual(stored()['corrected'],corrected)

    def test_the_original_stays_visible_beside_many_corrections(self):
        """A long list of corrections used to push Before off the screen."""
        import time
        wrong='She have a old book about history of the city number %d.'
        right='She has an old book about the history of the city number %d.'
        original='\n'.join(wrong%i for i in range(1,13));corrected='\n'.join(right%i for i in range(1,13))
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('many','Writer','many@example.org','','unused',time.time(),1,studio.POLICY_VERSION))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='many',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            day=client.get('/api/student/diary').json['today']
            headers={'X-Booking-Request':'1'}
            visible='''()=>{
                const pane=document.querySelector('.journal-compare-original'),line=pane.querySelector('.journal-diff');
                const box=pane.getBoundingClientRect(),text=line.getBoundingClientRect(),top=document.querySelector('body>header').getBoundingClientRect().bottom;
                const mark=['word','gap'].flatMap(n=>[...CSS.highlights.get('journal-current-'+n)||[]]).find(r=>r.startContainer.parentElement.closest('.journal-compare-original'))?.getBoundingClientRect();
                return box.top>=Math.max(0,top)-1&&box.bottom<=innerHeight+1&&text.height>=80
                    &&!!mark&&mark.top>=text.top-1&&mark.bottom<=text.bottom+1&&document.documentElement.scrollWidth<=innerWidth+1;
            }'''
            with pw.chromium.launch(headless=True) as browser:
                for width,height,touch in ((390,844,True),(844,390,True),(820,1180,False),(1366,900,False)):
                    with self.subTest(width=width):
                        entry=client.get('/api/student/diary').json['items']
                        body=dict(action='save',day=day,original=original)
                        if entry:body['entry_id']=entry[0]['entry_id']
                        self.assertEqual(client.post('/api/student/diary',json=body,headers=headers).status_code,200)
                        with studio.db() as c:
                            c.execute('UPDATE private_diary SET corrected=?,feedback=? WHERE owner=?',(corrected,'','many'))
                        context=browser.new_context(viewport=dict(width=width,height=height),service_workers='block',has_touch=touch,is_mobile=touch)
                        context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                        page=context.new_page()
                        page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                        errors=[];page.on('pageerror',lambda error:errors.append(str(error)))
                        page.route('**/api/student/diary/topic?*',lambda r:r.fulfill(json=dict(topic=dict(day=day,topic='What do you love about your city?',example='',korean=''))))
                        page.goto(origin,wait_until='domcontentloaded')
                        page.wait_for_function("!!window.studentJournal && qaIdentity()==='student:many'")
                        page.evaluate("view('studentJournalPage')")
                        expect(page.locator('.diary-topic-box')).to_be_visible()
                        page.get_by_role('button',name='달라진 부분',exact=True).click()
                        expect(page.locator('.journal-writing-modes')).to_be_hidden()
                        expect(page.locator('.diary-topic-box')).to_be_hidden()
                        # No blank title line between the page heading and the tools.
                        self.assertLessEqual(page.evaluate("()=>document.querySelector('.journal-media-tools').getBoundingClientRect().top-document.querySelector('.diary-editor-heading').getBoundingClientRect().bottom"),20)
                        if width>=761:self.assertTrue(page.evaluate("()=>document.querySelector('.journal-compare-original').offsetWidth>document.querySelector('.journal-learning-points').offsetWidth"))
                        for line in page.locator('.journal-comparison .journal-diff').all():expect(line).to_have_css('font-size','18px' if width<761 else '20px')
                        rows=page.locator('.journal-fix');count=rows.count()
                        self.assertGreater(count,30)
                        # One tidy list: no gaps between rows, and no row taller than its buttons need.
                        self.assertTrue(page.evaluate('''()=>{const rows=[...document.querySelectorAll('.journal-fix:not([hidden])')].map(e=>e.getBoundingClientRect());
                            return rows.every((r,i)=>!i||Math.abs(r.top-rows[i-1].bottom)<=1)&&rows.filter(r=>r.height<=60).length>=rows.length*.8
                                &&(innerWidth<761||Math.abs(document.querySelector('.journal-learning-points').getBoundingClientRect().top-document.querySelector('.journal-compare-original').getBoundingClientRect().top)<=1)}'''),width)
                        next_page=page.get_by_role('button',name='다음 페이지',exact=True)
                        expect(page.get_by_role('button',name='이전 페이지',exact=True)).to_be_disabled()
                        next_page.click()
                        expect(rows.nth(7)).to_be_hidden()
                        expect(rows.nth(8)).to_be_visible()
                        for index in (count//3,count//2):
                            page.get_by_role('button',name=f'고칠 부분 {index//8+1} 페이지',exact=True).click()
                            expect(page.locator('.journal-fix:visible')).to_have_count(8)
                            expect(page.locator('.journal-fix-pager [aria-current]')).to_have_text(str(index//8+1))
                            row=rows.nth(index)
                            row.evaluate("(e,y)=>scrollBy({top:e.getBoundingClientRect().top+e.offsetHeight/2-innerHeight*y,behavior:'instant'})",.605)
                            if not touch:row.hover()
                            page.wait_for_function(visible)
                            apply=row.locator('.journal-fix-apply')
                            apply.click()
                            expect(row.locator('.journal-fix-result')).to_have_text('적용했어요')
                            self.assertTrue(page.evaluate(visible),(width,index))
                        # A red word opens its own correction beside it, and a blue word covers missing ones.
                        for selector in ('.journal-compare-original del','.journal-compare-changes ins'):
                            marks=page.locator(selector);mark=marks.nth(marks.count()//3)
                            word=mark.inner_text()
                            (mark.tap if touch else mark.click)()
                            current=page.locator('.journal-fix-current')
                            expect(current).to_have_count(1)
                            expect(current.locator('.journal-fix-change')).to_contain_text(word)
                            expect(current.locator('.journal-fix-apply')).to_be_focused()
                            page.wait_for_timeout(150)
                            self.assertTrue(page.evaluate('''()=>{
                                const row=document.querySelector('.journal-fix-current').getBoundingClientRect(),button=document.activeElement.getBoundingClientRect();
                                const hit=document.elementFromPoint(button.left+button.width/2,button.top+button.height/2);
                                const spot=['word','gap'].flatMap(n=>[...CSS.highlights.get('journal-current-'+n)||[]]).find(r=>r.startContainer.parentElement.closest('.journal-compare-original')).getBoundingClientRect(),pane=document.querySelector('.journal-compare-original').getBoundingClientRect();
                                const near=innerWidth<761?row.top>=pane.bottom&&row.top<=pane.bottom+40:!document.activeElement.closest('.journal-many-fixes')||spot.top>=pane.top;
                                return near&&row.top>=0&&row.bottom<=innerHeight&&document.activeElement.contains(hit);
                            }'''),(width,selector))
                        # Delete keeps the far left. Every other button sits together at the right, in one row where it fits.
                        self.assertTrue(page.evaluate('''()=>{
                            const box=s=>document.querySelector('.diary-study-actions '+s).getBoundingClientRect(),mid=r=>(r.top+r.bottom)/2;
                            const del=box('.journal-delete-action'),talk=box('.journal-pronunciation'),shadow=box('.journal-practice-toggle'),scope=box('select'),save=box('.diary-publish-button');
                            const near=(a,b)=>b.left-a.right>=0&&b.left-a.right<=14&&Math.abs(mid(a)-mid(b))<=1;
                            return del.right<talk.left&&Math.abs(mid(del)-mid(talk))<=1&&near(talk,shadow)&&near(scope,save)&&(innerWidth<900||near(shadow,scope));
                        }'''),width)
                        page.get_by_role('button',name='내가 쓴 글',exact=True).click()
                        expect(page.locator('.diary-topic-box')).to_be_visible()
                        page.get_by_role('button',name='달라진 부분',exact=True).click()
                        # Typing in Before needs the whole pane, so it is no longer pinned.
                        page.get_by_role('button',name='원문 수정',exact=True).click()
                        self.assertFalse(page.evaluate("()=>['.journal-compare-original','.journal-compare-texts'].some(s=>getComputedStyle(document.querySelector(s)).position==='sticky')"))
                        self.assertEqual(errors,[])
                        context.close()

    @contextmanager
    def garden_member(self,points=3,level=None,**context):
        """Open My Learning as a synthetic member with this many garden points."""
        import time
        with self.studio_server() as (studio,origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('sprout','Sam','sprout@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                if level:studio.studio_save(c,'teacher_level_history','sprout',{'level':level})
            def earn(start,end):
                with studio.db() as c:
                    c.executemany('INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)',
                                  [('sprout','2025-01-%02d'%(i//12+1),'read',format(i,'064x'),time.time()) for i in range(start,end)])
            earn(0,points)
            client=studio.app.test_client()
            with client.session_transaction() as data:
                data.update(review_scope=False,student_id='sprout',student_version=0)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            page=browser.new_page(service_workers='block',**context)
            page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
            page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
            # Count every live meter, including one that has already settled.
            page.add_init_script("""window.liveMeters=0;new MutationObserver(list=>{
                for(const {addedNodes} of list)for(const node of addedNodes)
                    if(node.querySelector?.('.garden-fill')||node.matches?.('.garden-leaves:has(.garden-fill)'))window.liveMeters++;
            }).observe(document,{childList:true,subtree:true})""")
            def visit():
                page.goto(origin,wait_until='domcontentloaded')
                page.wait_for_function('()=>!!window.studentJournal && !!qaIdentity()')
                page.evaluate("view('myLessons',false,{learningTab:'journey'})")
                expect(page.locator('#gardenProgress .garden-leaves')).to_be_visible()
            visit()
            yield page,earn,visit

    def test_garden_gain_plays_once_from_the_previous_amount(self):
        with self.garden_member(3,viewport={'width':390,'height':844}) as (page,earn,visit):
            errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            goal,meter=page.locator('#gardenStage'),page.locator('#gardenProgress .garden-leaves')
            live=lambda:page.evaluate('window.liveMeters')
            def settled(text,label):
                # First steps for a new member sit above the garden, and growth waits until it is seen.
                page.locator('#learningGarden').scroll_into_view_if_needed()
                expect(goal).to_have_text(text)
                expect(meter).to_have_attribute('aria-label',label)
                expect(page.locator('.garden-before,.garden-fill')).to_have_count(0)
                expect(page.locator('#gardenArt')).to_have_class('garden-picture')
            settled('Until it sprouts','Seed · 3 of 5 sprouting stages filled')
            self.assertEqual(live(),0,'The first visit shows the saved amount without motion.')

            # An open dialog holds the gain at its previous amount.
            cover="document.body.append(Object.assign(document.createElement('dialog'),{id:'cover'}));"
            page.evaluate(cover+"cover.showModal()")
            earn(3,7)
            page.evaluate('refreshGarden()')
            expect(page.locator('.garden-fill')).to_have_count(5)
            page.wait_for_timeout(300)
            expect(goal).to_have_text('Until it sprouts')
            fills=lambda:page.locator('.garden-fill').evaluate_all('all=>all.map(e=>Number(e.getAttribute("width")))')
            self.assertEqual([round(x,1) for x in fills()],[30,30,30,22.5,0])
            expect(page.locator('#gardenArt .garden-before')).to_have_count(1)
            # Record the motion itself, rather than depending on when the test looks.
            page.evaluate("""()=>{window.seen=[];(function look(){
                const all=[...document.querySelectorAll('.garden-fill')].map(e=>Number(e.getAttribute('width')));
                if(!all.length)return;
                seen.push([gardenStage.textContent,all.reduce((a,b)=>a+b,0),!!document.querySelector('.garden-goal-met'),
                    document.querySelectorAll('.garden-step-filled').length]);
                requestAnimationFrame(look);
            })();cover.close()}""")
            settled('Until it grows','Sprout · 1 of 5 leaves filled')
            seen=page.evaluate('seen')
            for text,start in (('Until it sprouts',112.5),('Until it grows',0)):
                amounts=[row[1] for row in seen if row[0]==text]
                self.assertEqual(amounts,sorted(amounts))
                self.assertAlmostEqual(amounts[0],start,delta=25)
                self.assertGreater(len(set(amounts)),3,text)
            self.assertTrue(any(row[2] for row in seen))
            self.assertTrue(any(row[3] for row in seen))
            played=live()
            self.assertGreater(played,0)

            # Refreshing, returning and reloading do not repeat it.
            page.evaluate('refreshGarden()')
            page.evaluate("view('booking');view('myLessons',false,{learningTab:'journey'})")
            page.wait_for_timeout(400)
            self.assertEqual(live(),played)
            visit()
            settled('Until it grows','Sprout · 1 of 5 leaves filled')
            page.wait_for_timeout(400)
            self.assertEqual(live(),0)

            # A gain earned while the page was closed plays once on the next visit.
            earn(7,9)
            visit()
            settled('Until it grows','Sprout · 2 of 5 leaves filled')
            self.assertGreater(live(),0)

            # More progress during the motion follows it instead of restarting it.
            page.evaluate("""async()=>{const d=await learningApi('garden');
                paintGarden({...d,growth_points:11});setTimeout(()=>paintGarden({...d,growth_points:13}),250)}""")
            settled('Until it grows','Sprout · 4 of 5 leaves filled')

            # A new plant follows the finished one without covering the garden heading.
            page.evaluate(cover)
            page.evaluate("""async()=>{const d=await learningApi('garden');gardenMotion.reset();
                Object.keys(localStorage).filter(k=>k.startsWith('blissful-garden-shown:')).forEach(k=>localStorage.removeItem(k));
                paintGarden({...d,growth_points:98});cover.showModal();paintGarden({...d,growth_points:2,master_count:1})}""")
            self.assertTrue(page.evaluate("""()=>document.querySelector('.garden-before').getBoundingClientRect().top>=
                document.querySelector('#learningGarden .garden-heading').getBoundingClientRect().bottom-1"""))
            page.evaluate("""()=>{window.lowest=Infinity;(function look(){
                const layers=[...document.querySelectorAll('.garden-before')];
                if(!layers.length)return;
                const heading=document.querySelector('#learningGarden .garden-heading').getBoundingClientRect().bottom;
                lowest=Math.min(lowest,...layers.map(e=>e.getBoundingClientRect().top-heading));
                requestAnimationFrame(look);
            })();cover.close()}""")
            settled('Until it sprouts','New seed · 2 of 5 sprouting stages filled')
            self.assertGreaterEqual(page.evaluate('lowest'),-1,'A fading plant must stay below the heading.')
            self.assertEqual(page.locator('#gardenArt').evaluate('e=>e.style.paddingTop'),'')

            # Reduced motion shows the final state at once.
            page.emulate_media(reduced_motion='reduce')
            before=live()
            state=page.evaluate("""async()=>{const d=await learningApi('garden');paintGarden({...d,growth_points:17,master_count:1});
                return [gardenStage.textContent,document.querySelectorAll('.garden-fill,.garden-before').length]}""")
            self.assertEqual(state,['Until it buds',0])
            self.assertEqual(live(),before)
            page.emulate_media(reduced_motion='no-preference')
            page.evaluate("(async()=>paintGarden({...await learningApi('garden'),growth_points:17,master_count:1}))()")
            self.assertEqual(live(),before)
            self.assertEqual(errors,[])

    def test_ripe_garden_offers_three_seeds_to_plant_next(self):
        with self.garden_member(92,level='C2',reduced_motion='reduce') as (page,_,visit):
            visit()
            choices=page.locator('#gardenSeeds .garden-seed-choices button')
            expect(choices).to_have_count(3)
            expect(page.locator('#gardenProgress [data-garden-marker=water]')).to_have_count(5)
            expect(page.locator('#gardenSeeds [aria-pressed=true]')).to_have_count(0)
            seeds=choices.evaluate_all('all=>all.map(e=>e.innerHTML)')
            self.assertEqual(len(set(seeds)),3)
            # The species is a surprise: no name, only a dark silhouette.
            self.assertEqual(choices.all_inner_texts(),['']*3)
            self.assertEqual(choices.evaluate_all("all=>all.map(e=>e.getAttribute('aria-label')+e.title)"),['Mystery seed 1','Mystery seed 2','Mystery seed 3'])
            self.assertIn('brightness(0)',choices.first.locator('svg').first.evaluate('e=>getComputedStyle(e).filter'))
            for pick in (1,2):
                choices.nth(pick).click()
                expect(choices.nth(pick)).to_have_attribute('aria-pressed','true')
                expect(page.locator('#gardenSeeds [aria-pressed=true]')).to_have_count(1)
            visit()
            expect(choices.nth(2)).to_have_attribute('aria-pressed','true')
            self.assertEqual(choices.evaluate_all('all=>all.map(e=>e.innerHTML)'),seeds)
            for width,height,root in ((320,640,16),(390,844,16),(844,390,16),(1366,900,16),(390,844,32)):
                page.set_viewport_size(dict(width=width,height=height))
                page.evaluate("size=>document.documentElement.style.setProperty('font-size',size+'px','important')",root)
                boxes=choices.evaluate_all("""all=>{const card=document.querySelector('#learningGarden').getBoundingClientRect();
                    return all.map(e=>{const r=e.getBoundingClientRect();return [r.left>=card.left&&r.right<=card.right,r.height>=44,e.scrollWidth<=e.clientWidth+1]})}""")
                self.assertEqual(boxes,[[True,True,True]]*3,(width,root))

    def test_watering_popup_picture_and_words_fit_every_screen(self):
        messages=json.loads((ROOT/'frontend/shared/garden-water-messages.json').read_text())
        long=['Every small sentence you read today is water for a bigger dream, so keep going gently and watch the garden you planted grow taller with each morning.',
              '오늘 읽은 작은 문장 하나하나가 더 큰 꿈을 키우는 물이 되어 주니, 서두르지 말고 천천히 이어 가며 매일 아침 조금씩 자라는 나만의 정원을 지켜봐 주세요.']
        with self.garden_member(3,reduced_motion='reduce') as (page,_,_visit):
            popup=page.locator('.garden-water-popup')
            # width, height, root text size, smallest plant, smallest English and Korean text
            screens=((320,640,16,155,25,20),(390,844,16,200,25,20),(844,390,16,220,30,24),(667,375,16,170,28,22),
                     (1366,900,16,240,25,20),(320,640,32,120,40,32),(390,844,32,160,46,37),(844,390,32,140,44,35),
                     (195,422,16,50,19,15),(422,195,16,65,19,15))
            for width,height,root,plant,english,korean in screens:
                page.set_viewport_size(dict(width=width,height=height))
                page.evaluate("size=>document.documentElement.style.setProperty('font-size',size+'px','important')",root)
                for pair in messages+([long] if width>=320 and height>=300 else []):
                    result=page.evaluate("""pair=>{
                        const box=document.createElement('div');
                        box.innerHTML=StudioGardenArt.plant(3,57,2,'popup','test',0,undefined,true);
                        studioFriends.presentWaterMessage(box.firstElementChild,pair);
                        const d=document.querySelector('.garden-water-popup'),q=s=>d.querySelector(s);
                        const outer=d.getBoundingClientRect(),words=q('.garden-water-text').getBoundingClientRect();
                        const scene=q('.garden-water-scene').getBoundingClientRect();
                        const inside=r=>r.left>=outer.left&&r.right<=outer.right&&r.top>=outer.top&&r.bottom<=outer.bottom;
                        // A word split across lines has more than one rectangle.
                        const split=[...d.querySelectorAll('[lang]')].some(e=>[...e.textContent.matchAll(/\\S+/g)].some(m=>{
                            const range=document.createRange();range.setStart(e.firstChild,m.index);range.setEnd(e.firstChild,m.index+m[0].length);
                            return new Set([...range.getClientRects()].map(r=>Math.round(r.top))).size>1}));
                        const size=s=>parseFloat(getComputedStyle(q(s)).fontSize);
                        const value={scroll:d.scrollHeight>d.clientHeight||d.scrollWidth>d.clientWidth,split,
                            inside:inside(words)&&inside(scene)&&outer.top>=0&&outer.bottom<=innerHeight,
                            clear:[...d.querySelectorAll('[lang]')].every(e=>{const range=document.createRange();range.selectNodeContents(e);
                                const x=q('.garden-water-close').getBoundingClientRect();
                                return [...range.getClientRects()].every(r=>r.right<=x.left||r.left>=x.right||r.top>=x.bottom||r.bottom<=x.top)}),
                            apart:words.top>=scene.bottom||words.left>=scene.right,
                            plant:q('.garden-watercolor').getBoundingClientRect().width,
                            en:size('.garden-water-en'),ko:size('.garden-water-ko')};
                        d.close();
                        return value;
                    }""",pair)
                    where=(width,height,root,pair[0],result)
                    self.assertFalse(result['scroll'] or result['split'],where)
                    self.assertTrue(result['inside'] and result['apart'] and result['clear'],where)
                    self.assertGreaterEqual(result['en'],19 if pair is not long else 16,where)
                    if pair is not long:
                        self.assertGreaterEqual(result['plant'],plant,where)
                        self.assertGreaterEqual(result['en'],english,where)
                        self.assertGreaterEqual(result['ko'],korean,where)
            # Turning the phone fits the open popup again.
            page.evaluate("document.documentElement.style.removeProperty('font-size')")
            page.set_viewport_size(dict(width=390,height=844))
            page.evaluate("""pair=>{const box=document.createElement('div');box.innerHTML=StudioGardenArt.plant(3,57,2,'popup','test',0,undefined,true);
                studioFriends.presentWaterMessage(box.firstElementChild,pair)}""",long)
            for width,height in ((667,375),(390,844)):
                page.set_viewport_size(dict(width=width,height=height))
                page.wait_for_function("()=>{const d=document.querySelector('.garden-water-popup');return d.scrollHeight<=d.clientHeight&&d.scrollWidth<=d.clientWidth}")
            popup.press('Escape')
            expect(popup).to_have_count(0)

    def test_pro_code_from_teacher_to_member(self):
        import os, time
        preview=os.environ.get('STUDENT_UX_SCREENSHOTS')
        with self.studio_server() as (studio,origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('pro-member','Sample Learner','pro@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
            def new_page(**session):
                client=studio.app.test_client()
                with client.session_transaction() as data:data.update(review_scope=False,**session)
                cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
                page=browser.new_page(viewport=dict(width=1366,height=900),service_workers='block')
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.goto(origin,wait_until='domcontentloaded')
                page.wait_for_function('()=>!!window.studentJournal && !!qaIdentity()')
                return page
            def check(page,card,name):
                for w,h,zoom in ((1366,900,1),(320,740,1),(390,844,1),(844,390,1),(780,800,2)):
                    page.set_viewport_size(dict(width=w,height=h))
                    page.evaluate('zoom=>document.documentElement.style.zoom=zoom',zoom)
                    self.assertTrue(card.evaluate('e=>e.scrollWidth<=e.clientWidth+1'),(name,w))
                    for control in card.locator('button:visible,input:visible,select:visible').all():
                        self.assertGreaterEqual(control.bounding_box()['height'],43,(name,w))
                    if preview and zoom==1:card.screenshot(path=str(Path(preview)/f'{name}-{w}.png'),animations='disabled')
                page.evaluate('document.documentElement.style.zoom=1')
                page.set_viewport_size(dict(width=1366,height=900))
            admin=new_page(teacher=True)
            admin.evaluate("view('teacherProfile')")
            admin.locator('[data-teacher-settings-tab=learning]').click()
            codes=admin.locator('#proCodesAdmin')
            codes.locator('summary').click()
            rows=codes.locator('.pro-code-row')
            codes.get_by_role('button',name='코드 만들기').click()
            expect(rows).to_have_count(1)
            codes.get_by_label('기간').select_option('')
            codes.get_by_role('button',name='코드 만들기').click()
            expect(rows).to_have_count(2)
            expect(rows.first).to_contain_text('기간 제한 없음 · 사용 전')
            member=new_page(student_id='pro-member',student_version=0)
            member.evaluate("view('profile')")
            member.evaluate("selectProfilePane('history')")
            card=member.locator('#profileProAccount')
            expect(card.locator('.pro-account-summary')).to_have_text('무료 · 지금은 음성 무제한')
            field=card.get_by_label('Pro 코드')
            expect(field).to_be_hidden()
            card.get_by_text('코드가 있어요').click()
            field.fill('AAAA-AAAA-AAAA')
            card.get_by_role('button',name='등록').click()
            expect(card.locator('[role=status]')).to_contain_text('사용할 수 없는 코드예요')
            check(member,card,'pro-member-free')
            field.fill(rows.last.locator('.pro-code').inner_text())
            card.get_by_role('button',name='등록').click()
            expect(card.locator('.pro-account-summary')).to_contain_text('일까지')
            expect(field).to_be_hidden()
            check(member,card,'pro-member-pro')
            card.get_by_text('코드가 있어요').click()
            field.fill(rows.first.locator('.pro-code').inner_text())
            card.get_by_role('button',name='등록').click()
            expect(card.locator('.pro-account-summary')).to_have_text('Pro')
            expect(card.locator('details')).to_be_hidden()
            member.evaluate("selectProfilePane('personal')")
            expect(card).to_be_hidden()
            self.assertEqual(member.evaluate("[100000,60000,20000,9000,3000,900].map(voiceTimeLabel)"),
                             ['약 2시간','약 1시간 10분','약 20분','약 10분','약 5분','5분 미만'])
            codes.locator('summary').click();codes.locator('summary').click()
            expect(rows.first).to_contain_text('Sample Learner · 기간 제한 없음 사용 중')
            check(admin,codes,'pro-codes-admin')
            admin.set_viewport_size(dict(width=320,height=740))
            self.assertLessEqual(rows.first.get_by_role('button',name='중지').bounding_box()['height'],46)
            admin.set_viewport_size(dict(width=1366,height=900))
            admin.once('dialog',lambda d:d.accept())
            rows.first.get_by_role('button',name='중지').click()
            expect(rows.first).to_contain_text('중지됨')
            for left,shown in ((0,'새 음성은 기기 음성으로 재생해요'),(12000,'무료 음성 약 15분 남음'),(90000,'')):
                member.route('**/api/student/reader/usage',lambda r,*,left=left:r.fulfill(json=dict(pro=False,free_voice_remaining=left,voice_limit=100000,
                    voice_remaining=left,voice_enabled=True,document_enabled=True,document_limit=5,document_remaining=5,introductory_unlimited=False)))
                member.evaluate("view('teacherReaderPage')")
                member.evaluate("window.dispatchEvent(new Event('focus'))")
                member.wait_for_timeout(300)
                self.assertIn(shown,member.locator('body').evaluate("()=>[...document.querySelectorAll('#teacherReaderPage *')].filter(e=>!e.children.length&&e.textContent.includes('무료 음성')).map(e=>e.textContent).join('')"))
            # Reading goes on with the device voice from the same place. Other failures still stop.
            for reason,expected in (('free_voice_used','기기 음성으로 재생 중'),(None,'재생을 누르면 읽던 곳부터 이어져요')):
                member.route('**/api/studio/tts',lambda r,*,reason=reason:r.fulfill(status=429,json=dict(error='무료 음성을 모두 사용했습니다.',**(dict(reason=reason) if reason else {}))))
                shown=member.evaluate("""async()=>{
                    window.azureReadingConsent=async()=>true;
                    const spoken=[],voice=document.createElement('select'),status=document.createElement('p');voice.add(new Option('Azure','azure:jenny'));
                    const input=value=>Object.assign(document.createElement('input'),{value});
                    const player=createSelectableSpeech({synth:{cancel(){},speak(u){spoken.push(u.text)},getVoices:()=>[],pause(){},resume(){}},createUtterance:text=>({text}),
                        configure(){},onState(){},onWord(){},onComplete(){},onError(){},allowVoiceSelection:true,allowDeviceFallback:false},voice,input('1'),input('100'),status);
                    await player.start('Hello from the garden.');
                    await new Promise(done=>setTimeout(done,600));
                    return {spoken:spoken.join(' '),status:status.textContent};
                }""")
                self.assertIn(expected,shown['status'],shown)
                self.assertEqual('Hello from the garden.' in shown['spoken'],bool(reason),shown)
            # The student's page has the same switch. It ends and restarts Pro in one tap.
            admin.evaluate("openManagedStudent('pro-member')")
            toggle=admin.locator('.student-pro-switch input')
            expect(toggle).to_be_checked()
            admin.once('dialog',lambda d:d.accept())
            toggle.click()
            expect(toggle).not_to_be_checked()
            member.evaluate("view('profile')")
            member.evaluate("selectProfilePane('history')")
            expect(card.locator('.pro-account-summary')).to_contain_text('무료')
            toggle.click()
            expect(toggle).to_be_checked()
            if preview:admin.locator('.student-identity-info').screenshot(path=str(Path(preview)/'pro-switch.png'),animations='disabled')
            member.evaluate("selectProfilePane('history')")
            expect(card.locator('.pro-account-summary')).to_have_text('Pro')

    def test_garden_admin_atlas_meanings_and_water_messages(self):
        import time
        with self.studio_server() as (studio,origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            def new_page(**session):
                client=studio.app.test_client()
                with client.session_transaction() as data:
                    data.update(review_scope=False,**session)
                cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
                page=browser.new_page(service_workers='block')
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.goto(origin,wait_until='domcontentloaded')
                page.wait_for_function('()=>!!window.studentJournal && !!qaIdentity()')
                return page
            p=new_page(teacher=True)
            p.evaluate("view('teacherProfile')")
            p.locator('[data-teacher-settings-tab=learning]').click()
            panel=p.locator('#gardenAdmin')
            panel.locator(':scope>summary').click()
            atlas=panel.locator('#gardenAtlas')
            expect(atlas.locator('button.garden-admin-tile')).to_have_count(30)
            expect(atlas.locator('.garden-watercolor')).to_have_count(60)
            atlas.get_by_role('button',name='꽃말 펼치기').click()
            expect(atlas.locator('.garden-meaning [lang=en]:visible')).to_have_count(30)
            expect(atlas.locator('.garden-meaning [lang=ko]:visible')).to_have_count(30)
            self.assertTrue(atlas.evaluate("""e=>[...e.querySelectorAll('.garden-meaning span')].every(
                el=>el.textContent.trim().length>9 && /[.!”]$/.test(el.textContent) && el.scrollWidth<=el.clientWidth+1)"""))
            atlas.locator('button.garden-admin-tile').filter(has_text='벚꽃').click()
            expect(panel.locator('#gardenStageMeaning span[lang=en]')).to_have_text('Cherry blossoms symbolize inner beauty.')
            expect(panel.locator('#gardenStageMeaning span[lang=ko]')).to_have_text('벚꽃은 마음의 아름다움을 상징해요.')
            expect(panel.locator('#gardenStageMeter [data-garden-marker=sprouting]')).to_have_count(5)
            expect(panel.locator('#gardenStages [data-point]')).to_have_count(15)
            panel.locator('[data-point="51"]').click()
            panel.locator('#gardenWilt').select_option('2')
            self.assertIn('rotate(12)',panel.locator('#gardenStageArt .garden-crown>g').get_attribute('transform'))
            panel.locator('[data-point="90"]').click()
            expect(panel.locator('#gardenWilt')).to_be_disabled()
            expect(panel.locator('#gardenStageGoal')).to_have_text('Until a seed is buried')
            panel.locator('#gardenPreviewWater').click()
            popup=p.locator('.garden-water-popup')
            expect(popup.locator('.garden-watering-pot')).to_have_count(1)
            expect(popup.locator('.garden-water-can')).to_have_count(0)
            popup.press('Escape')
            panel.locator('[aria-controls=gardenWaterEditor]').click()
            form=panel.locator('#gardenWaterEditor form')
            english,korean='Your garden is waking up.','정원이 깨어나고 있어요.'
            form.locator('[name=en]').fill(english)
            form.locator('[name=ko]').fill(korean)
            form.get_by_role('button',name='미리보기').click()
            expect(popup.locator('.garden-water-en')).to_have_text(english)
            expect(popup.locator('.garden-water-ko')).to_have_text(korean)
            self.assertTrue(popup.locator('.garden-water-ko').evaluate("e=>getComputedStyle(e).fontFamily.replaceAll('\"','').startsWith('Gowun Dodum')"))
            popup.click()
            with studio.db() as c:
                for table in ('garden_water','learning_garden'):
                    self.assertEqual(c.execute('SELECT COUNT(*) FROM '+table).fetchone()[0],0)
                self.assertEqual([row[0] for row in c.execute('SELECT visitor FROM garden_water_turns')],['admin:preview'])
                self.assertEqual(c.execute('SELECT COUNT(*) FROM garden_water_messages').fetchone()[0],17)
            form.get_by_role('button',name='추가').click()
            rows=panel.locator('#gardenWaterList .water-message-row')
            expect(rows).to_have_count(18)
            row=rows.last
            expect(row).to_contain_text(english)
            expect(row).to_be_in_viewport()
            row.get_by_role('button',name='수정').click()
            english='Your garden is growing.'
            form.locator('[name=en]').fill(english)
            form.locator('[name=ko]').fill('정원이 자라고 있어요.')
            form.get_by_role('button',name='수정 저장').click()
            expect(row).to_contain_text(english)
            # Original messages have the same controls as added ones.
            editor=panel.locator('#gardenWaterEditor')
            notice=editor.locator('#gardenWaterStatus')
            rows.first.get_by_role('button',name='수정').click()
            form.locator('[name=ko]').fill('물이 흐르면 배움도 자라요.')
            form.get_by_role('button',name='수정 저장').click()
            expect(rows.first).to_contain_text('물이 흐르면 배움도 자라요.')
            p.once('dialog',lambda dialog:dialog.accept())
            rows.nth(1).get_by_role('button',name='삭제').click()
            expect(rows).to_have_count(17)
            # Every message appears once before a repeat, including after a reload.
            following=editor.get_by_role('button',name='다음 문구 미리보기')
            with studio.db() as c:
                c.execute('DELETE FROM garden_water_turns')
            seen=[]
            for index in range(17):
                if index==8:
                    p.reload(wait_until='domcontentloaded')
                    p.wait_for_function('()=>!!window.studentJournal && !!qaIdentity()')
                    p.evaluate("view('teacherProfile')")
                    p.locator('[data-teacher-settings-tab=learning]').click()
                    panel.locator(':scope>summary').click()
                    panel.locator('[aria-controls=gardenWaterEditor]').click()
                following.click()
                seen.append(popup.locator('.garden-water-en').inner_text())
                popup.click()
                expect(popup).to_have_count(0)
            self.assertEqual(len(set(seen)),17)
            expect(rows.first.get_by_role('button',name='위로 옮기기')).to_have_count(0)
            editor.get_by_label('표시 순서').select_option('sequence')
            expect(rows.first.get_by_role('button',name='위로 옮기기')).to_be_disabled()
            up=row.get_by_role('button',name='위로 옮기기')
            up.focus()
            up.press('Enter')
            expect(rows.nth(15)).to_contain_text(english)
            expect(rows.nth(15).get_by_role('button',name='위로 옮기기')).to_be_focused()
            rows.nth(15).get_by_role('button',name='아래로 옮기기').click()
            expect(row).to_contain_text(english)
            row.get_by_label('빈도').select_option('3')
            expect(notice).to_have_text('표시 빈도를 저장했어요.')
            for index in range(16):
                rows.nth(index).get_by_label('표시').click()
                expect(notice).to_have_text('표시 여부를 저장했어요.')
                expect(rows.nth(index).get_by_label('표시')).not_to_be_checked()
            expect(editor.locator('h4')).to_have_text('문구 17개 · 표시 1개')
            row.get_by_label('표시').click()
            expect(notice).to_have_text('물주기에 나올 문구를 하나 이상 켜 두세요.')
            expect(row.get_by_label('표시')).to_be_checked()
            with studio.db() as c:
                self.assertEqual(tuple(c.execute('SELECT enabled,frequency FROM garden_water_messages WHERE en=?',(english,)).fetchone()),(1,3))
            for w,h,zoom in ((1366,900,1),(320,740,1),(390,844,1),(844,390,1),(780,800,2)):
                p.set_viewport_size(dict(width=w,height=h))
                p.evaluate('zoom=>document.documentElement.style.zoom=zoom',zoom)
                for part in ('gardenAtlas','gardenStages','gardenWaterEditor'):
                    panel.locator('[aria-controls='+part+']').click()
                    self.assertTrue(panel.evaluate("""e=>e.scrollWidth<=e.clientWidth+1 &&
                        [...e.querySelectorAll('button,select,textarea')].every(b=>!b.offsetWidth ||
                        (b.offsetHeight>=44 && b.scrollWidth<=b.clientWidth+2))"""),(w,part))
            p.evaluate("document.documentElement.style.zoom=''")
            # Exercise the real member flow, where only the edited custom pair is enabled.
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('sprout','Sam','sprout@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
            member=new_page(student_id='sprout',student_version=0)
            member.evaluate("view('myLessons',false,{learningTab:'journey'})")
            expect(member.locator('#gardenAdmin')).to_be_hidden()
            # The popup links to 오늘의 10분 only when that card is on the page, and it loads by its own request.
            expect(member.locator('#todayLearning')).to_be_visible()
            member.locator('#learningGarden').get_by_role('button',name='물주기',exact=True).click()
            expect(member.locator('.garden-water-en')).to_have_text(english)
            expect(member.locator('.garden-water-ko')).to_have_text('정원이 자라고 있어요.')
            # The popup always shows a way out, and it holds a finger's width at the corner.
            shut=member.locator('.garden-water-popup').get_by_role('button',name='닫기',exact=True)
            expect(shut).to_be_visible()
            self.assertGreaterEqual(shut.bounding_box()['width'],44)
            # One quiet link leads to today's learning. The message waits, and can simply be closed.
            invite=member.locator('.garden-water-popup').get_by_role('button',name='물주러 가기',exact=True)
            expect(invite).to_be_visible()
            for w,h in ((320,568),(844,390),(390,844)):
                member.set_viewport_size(dict(width=w,height=h))
                member.evaluate('()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(r)))')
                self.assertTrue(member.locator('.garden-water-popup').evaluate("""e=>{
                    const p=e.getBoundingClientRect(),b=e.querySelector('.garden-water-invite').getBoundingClientRect();
                    return e.scrollHeight<=e.clientHeight+1&&e.scrollWidth<=e.clientWidth+1&&b.height>=44&&b.bottom<=p.bottom&&b.right<=p.right
                }"""),(w,h))
            member.wait_for_timeout(4700)
            expect(invite).to_be_visible()
            invite.focus()
            invite.press('Enter')
            expect(member.locator('.garden-water-popup')).to_have_count(0)
            expect(member.locator('#todayLearning')).to_have_attribute('open','')
            expect(member.locator('#todayLearning > summary')).to_be_focused()
            expect(member.locator('#todayLearning > summary')).to_be_in_viewport()
            rows.first.get_by_label('표시').click()
            expect(rows.first.get_by_label('표시')).to_be_checked()
            p.once('dialog',lambda dialog:dialog.accept())
            row.get_by_role('button',name='삭제').click()
            expect(rows).to_have_count(16)
            with studio.db() as c:
                self.assertEqual(c.execute('SELECT COUNT(*) FROM garden_water').fetchone()[0],1)

    def test_ten_minutes_card_stands_beside_the_garden(self):
        """오늘의 10분 holds today's learning under the next lesson; the question of the day is gone."""
        import time
        preview=os.environ.get('TEN_MINUTE_PREVIEW')
        with self.studio_server() as (studio,origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('walker','Sam','walker@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                studio.studio_save(c,'vocab','walker',dict(expression='look forward to',meaning='기대하고 있다'),'w1')
            client=studio.app.test_client()
            with client.session_transaction() as sess:sess.update(student_id='walker',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            page=browser.new_page(viewport=dict(width=390,height=844),service_workers='block',reduced_motion='reduce')
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
            page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
            page.goto(origin+'/?page=my-lessons',wait_until='domcontentloaded')
            expect(page.locator('#todayLearning>summary')).to_have_text('오늘의 10분')
            expect(page.locator('#gardenArt .garden-watercolor')).to_be_visible()
            expect(page.locator('#dailyQuestion,#tenMinutes')).to_have_count(0)
            expect(page.locator('#studentProgress')).not_to_contain_text('오늘의 질문')
            expect(page.locator('#todayLearningList>button')).to_have_text(['일기','복습','Homework'])
            expect(page.locator('.learning-daily button')).to_have_count(3)
            # Reader keeps its own place in the tabs.
            expect(page.locator('#studentReaderOpen')).to_be_visible()
            measure="""()=>{const b=s=>{const r=document.querySelector('#studentProgress '+s).getBoundingClientRect();return [r.left,r.top,r.right,r.bottom]};
                return {next:b('.progress-next'),daily:b('.learning-daily'),garden:b('#learningGarden'),progress:b('.learning-study-grid'),tasks:b('#learningTasks'),
                 rows:[...document.querySelectorAll('#todayLearningList>button')].map(e=>{const r=e.getBoundingClientRect(),t=e.firstChild.getBoundingClientRect();return [r.top,r.bottom,r.width,t.top,t.bottom,t.left+t.width/2-r.left-r.width/2]}),
                 fits:document.documentElement.scrollWidth<=document.documentElement.clientWidth+1}}"""
            for width,height in ((320,640),(390,844),(700,900),(844,390),(1366,900)):
                page.set_viewport_size(dict(width=width,height=height));page.wait_for_timeout(100)
                r=page.evaluate(measure);message=(width,r)
                self.assertTrue(r['fits'],message)
                # One left and right edge, one gap, and nothing empty between the cards.
                for card in ('daily','progress'):
                    self.assertAlmostEqual(r[card][0],r['next'][0],delta=1,msg=message)
                    self.assertAlmostEqual(r[card][2],r['next'][2],delta=1,msg=message)
                gap=r['daily'][1]-r['next'][3]
                self.assertTrue(8<=gap<=14,message)
                if width>=650:
                    self.assertAlmostEqual(r['progress'][1]-r['daily'][3],gap,delta=1,msg=message)
                    self.assertAlmostEqual(r['garden'][3],r['progress'][3],delta=2,msg=message)
                    self.assertAlmostEqual(r['garden'][1]-44,r['next'][1],delta=2,msg=message)
                else:self.assertGreaterEqual(r['garden'][1],r['daily'][3],message)
                self.assertGreaterEqual(r['tasks'][1],r['progress'][3],message)
                # Three equal buttons in one row, with icons and words at one height and centered.
                rows=r['rows']
                for part in range(5):self.assertLessEqual(max(x[part] for x in rows)-min(x[part] for x in rows),1,message)
                self.assertTrue(all(abs(x[5])<=1 for x in rows),message)
                if preview:page.screenshot(path=f'{preview}/ten-{width}.png',full_page=True)
            # One arrow folds the list, not two side by side.
            arrows=page.locator('#learningTaskDisclosure>summary').evaluate('''e=>[e,...e.querySelectorAll('*')].flatMap(x=>['::before','::after'].map(p=>getComputedStyle(x,p)))
                .filter(c=>c.content!=='none'&&c.display!=='none'&&c.transform!=='none').length+e.querySelectorAll('.learning-task-chevron').length''')
            self.assertLessEqual(arrows,1)
            # Card titles have plain icons without color or highlight, and icons and words stay in line.
            titles=page.locator('#studentProgress .card-title-icon')
            expect(titles).to_have_text(['다음 수업','오늘의 10분','My Progress','To-do List','Review Path'])
            looks=titles.evaluate_all('''es=>es.map(e=>{const r=document.createRange();r.selectNodeContents(e);
                return [e.getBoundingClientRect().left,r.getBoundingClientRect().left,getComputedStyle(e).backgroundColor,getComputedStyle(e,'::after').backgroundColor]})''')
            for part in (0,1):self.assertLessEqual(max(x[part] for x in looks)-min(x[part] for x in looks),1,looks)
            self.assertEqual({(x[2],x[3]) for x in looks},{('rgba(0, 0, 0, 0)','rgba(0, 0, 0, 0)')})
            # The watering message leads here.
            page.set_viewport_size(dict(width=390,height=844))
            page.locator('#learningGarden').get_by_role('button',name='물주기',exact=True).click()
            page.locator('.garden-water-popup').get_by_role('button',name='물주러 가기',exact=True).click()
            expect(page.locator('dialog[open]')).to_have_count(0)
            expect(page.locator('#todayLearning>summary')).to_be_in_viewport()
            self.assertEqual(errors,[])

    def test_nickname_form_and_teacher_names(self):
        import time
        preview=os.environ.get('NICKNAME_PREVIEW')
        with self.studio_server() as (studio,origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            with studio.db() as c:
                for key,name,first,last in (('mina','한미나','Mina','Han'),('jiyoung','이지영','Jiyoung','Lee')):
                    c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,english_first_name,english_last_name) VALUES(?,?,?,?,?,?,?,?,?,?)',
                              (key,name,key+'@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION,first,last))
                c.execute("INSERT INTO board_posts(id,title,content,category,created,updated,visibility) VALUES('p','Notice','Text','notice',?,?,'members')",(time.time(),time.time()))
                c.execute("INSERT INTO board_comments(id,post_id,student_id,name,content,created) VALUES('c','p','mina','x','Hello',?)",(time.time(),))
            errors=[]
            def signed(path,**values):
                client=studio.app.test_client()
                with client.session_transaction() as sess:sess.update(review_scope=False,**values)
                cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
                page=browser.new_context(viewport=dict(width=1366,height=900),service_workers='block',reduced_motion='reduce').new_page()
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.goto(origin+path,wait_until='domcontentloaded');return page
            page=signed('/?page=profile',student_id='mina',student_version=0)
            field,save,status,hint=(page.locator(s) for s in ('#profileNickname','#savePublicId','#publicIdStatus','#publicIdHint'))
            page.locator('[data-profile-pane=personal]').click()
            expect(field).to_be_visible();expect(field).to_have_value('')
            expect(hint).to_contain_text('표시 이름: Mina H')
            field.fill('Jiyoung');save.click()
            expect(status).to_contain_text('이미 사용 중인 이름이에요');expect(field).to_be_focused();expect(field).to_have_value('Jiyoung')
            # A refused nickname saves nothing, the name included.
            page.locator('#profileName').fill('다른이름');field.fill('12345');save.click()
            expect(status).to_contain_text('닉네임은 한글이나 영문으로')
            with studio.db() as c:self.assertEqual(tuple(c.execute("SELECT name,nickname FROM students WHERE id='mina'").fetchone()),('한미나',None))
            page.locator('#profileName').fill('한미나');field.fill('햇살 미나');save.click()
            expect(status).to_have_text('프로필이 저장되었습니다.');expect(hint).to_have_text('표시 이름: 햇살_미나 · 이름은 비공개')
            # A typed space becomes an underscore, as on Instagram.
            expect(field).to_have_value('햇살_미나')
            # The registered name saves with the same button and keeps the contact details.
            page.locator('#profileName').fill('한미나나')
            with page.expect_response('**/api/student/profile'):save.click()
            expect(status).to_have_text('프로필이 저장되었습니다.')
            with studio.db() as c:self.assertEqual(tuple(c.execute("SELECT name,email FROM students WHERE id='mina'").fetchone()),('한미나나','mina@example.invalid'))
            page.locator('#profileName').fill('');save.click();expect(status).to_have_text('이름을 입력해 주세요.')
            page.locator('#profileName').fill('한미나')
            with page.expect_response('**/api/student/profile'):save.click()
            expect(status).to_have_text('프로필이 저장되었습니다.')
            for width in (1366,390,320):
                page.set_viewport_size(dict(width=width,height=844))
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'))
                box=page.locator('.public-id-box').bounding_box();nick=field.bounding_box();name=page.locator('#profileName').bounding_box()
                face=page.locator('#profilePhotoEdit').bounding_box()
                self.assertLess(face['x']+face['width'],nick['x']);self.assertAlmostEqual(name['x']+name['width'],box['x']+box['width'],delta=1)
                self.assertEqual(round(nick['y'])==round(name['y']),width>740)
                self.assertGreaterEqual(nick['height'],43.5);self.assertLessEqual(nick['x']+nick['width'],box['x']+box['width']+1)
                if preview:page.locator('.public-id-box').scroll_into_view_if_needed();page.screenshot(path=f'{preview}/profile-{width}.png')
            page.reload(wait_until='domcontentloaded')
            expect(field).to_have_value('햇살_미나')
            # The teacher finds the student by nickname and sees both names together.
            teacher=signed('/',teacher=True,student_id=None)
            teacher.wait_for_function('typeof openTeacherStudents==="function"||typeof view==="function"')
            teacher.evaluate("view('extras')")
            teacher.locator('#adminStudentSearch').fill('햇살')
            row=teacher.locator('.student-directory-row')
            expect(row).to_have_count(1);expect(row).to_contain_text('한미나');expect(row.locator('.directory-nickname')).to_have_text('@햇살_미나')
            if preview:teacher.screenshot(path=preview+'/teacher.png')
            row.locator('.directory-name-link').click()
            line=teacher.locator('.student-nickname-line');remove=line.get_by_role('button',name='Remove nickname 햇살_미나')
            expect(line).to_contain_text('Nickname: 햇살_미나')
            self.assertGreaterEqual(remove.bounding_box()['height'],43.5)
            if preview:line.scroll_into_view_if_needed();teacher.screenshot(path=preview+'/remove.png')
            teacher.once('dialog',lambda d:d.dismiss());remove.click();expect(line).to_be_visible()
            asked=[];teacher.once('dialog',lambda d:(asked.append(d.message),d.accept()));remove.click()
            expect(line).to_have_count(0);self.assertIn('햇살_미나',asked[0])
            with studio.db() as c:self.assertIsNone(c.execute("SELECT nickname FROM students WHERE id='mina'").fetchone()[0])
            # The student sees the English name again, and the same nickname is refused.
            page.reload(wait_until='domcontentloaded')
            expect(field).to_have_value('');expect(hint).to_contain_text('표시 이름: Mina H')
            field.fill('햇살미나');save.click();expect(status).to_contain_text('스튜디오에서 사용할 수 없게 한 닉네임이에요')
            self.assertEqual(errors,[])

    def test_my_progress_opens_over_the_cards_below(self):
        import time
        preview=os.environ.get('PROGRESS_PREVIEW')
        with self.studio_server() as (studio,origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('viewer','Sam','viewer@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                studio.studio_save(c,'vocab','viewer',dict(expression='follow up',meaning='후속 조치를 하다'),'v1')
            client=studio.app.test_client()
            with client.session_transaction() as sess:sess.update(student_id='viewer',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            page=browser.new_page(viewport=dict(width=1366,height=1000),service_workers='block',reduced_motion='reduce')
            errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
            page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
            page.goto(origin+'/?page=my-lessons',wait_until='domcontentloaded')
            expect(page.locator('#todayLearning')).to_be_visible()
            expect(page.locator('#gardenArt .garden-watercolor')).to_be_visible()
            more,fold,panel=page.locator('#myProgressMore'),page.locator('#myProgressMore>summary'),page.locator('#myProgressPanel')
            around=('.learning-daily','#learningGarden','#gardenArt','.learning-study-grid','#learningTasks')
            boxes=lambda:[page.evaluate('s=>{const r=document.querySelector(s).getBoundingClientRect();return [r.x,r.y+scrollY,r.width,r.height]}',s) for s in around]
            for width,height in ((1366,1000),(844,390),(700,900)):
                page.set_viewport_size(dict(width=width,height=height));page.wait_for_timeout(100)
                expect(more).not_to_have_attribute('open','')
                expect(fold).to_have_css('background-color','rgba(0, 0, 0, 0)')
                before=boxes();fold.click();expect(panel).to_be_visible()
                # The arrow is shaded while open and keeps its full touch size.
                expect(fold).to_have_css('background-color','rgb(220, 216, 228)')
                self.assertGreaterEqual(min(fold.bounding_box()['width'],fold.bounding_box()['height']),43.5)
                for a,b in zip(before,boxes()):
                    for x,y in zip(a,b):self.assertAlmostEqual(x,y,delta=1)
                card,below=page.locator('.learning-study-grid').bounding_box(),panel.bounding_box()
                self.assertAlmostEqual(card['x'],below['x'],delta=1);self.assertAlmostEqual(card['width'],below['width'],delta=1)
                self.assertGreater(below['y']+below['height'],card['y']+card['height'])
                # Every figure is on top of the covered cards and can be read.
                self.assertTrue(panel.evaluate("""e=>[...e.querySelectorAll('.monthly-progress-metric')].every(t=>{t.scrollIntoView({block:'center'});
                    const r=t.getBoundingClientRect();return e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))})"""))
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'))
                if preview:
                    page.evaluate('scrollTo(0,150)');page.screenshot(path=f'{preview}/open-{width}.png')
                # The period menu still works on top of the open figures.
                page.locator('#myProgressMenu>summary').click();page.locator('[data-progress-period=all]').click()
                expect(more).to_have_attribute('open','')
                fold.focus();page.keyboard.press('Escape');expect(more).not_to_have_attribute('open','');expect(fold).to_be_focused()
                fold.click();page.locator('#gardenStage').click();expect(more).not_to_have_attribute('open','')
                fold.click();page.locator('#learningTaskText').focus();expect(more).not_to_have_attribute('open','')
            # A phone has nothing beside the card, so the figures push the page down and stay open.
            page.set_viewport_size(dict(width=390,height=844));page.wait_for_timeout(100)
            before=page.locator('.learning-study-grid').bounding_box()['height'];fold.click()
            self.assertGreater(page.locator('.learning-study-grid').bounding_box()['height'],before+100)
            if preview:page.screenshot(path=preview+'/open-390.png')
            page.locator('#myProgressTitle').click();page.locator('#learningTaskText').focus()
            expect(more).to_have_attribute('open','')
            self.assertEqual(errors,[])

    def test_typos_get_a_red_line_in_topics_and_notes_without_changing_text(self):
        import os
        import time
        shots=os.environ.get('TYPO_SHOTS')
        with self.studio_server() as (studio,origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,english_first_name,english_last_name) VALUES(?,?,?,?,?,?,?,?,?,?)',
                          ('typo-user','Sample','typo@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION,'Mina','Lee'))
            errors=[]
            def visit(session,width=1366,height=900):
                client=studio.app.test_client()
                with client.session_transaction() as sess:sess.update(session)
                if session.get('teacher'):
                    client.post('/api/studio/action',json=dict(action='historical_note',owner='typo-user',lesson_date='2026-12-01',title='Lesson',text='She goed home.'),headers={'X-Booking-Request':'1'})
                cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
                page=browser.new_page(service_workers='block',viewport=dict(width=width,height=height))
                page.on('pageerror',lambda e:errors.append(str(e)));page.on('dialog',lambda d:d.accept())
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.goto(origin+('/?page=admin' if session.get('teacher') else '/'),wait_until='domcontentloaded')
                page.wait_for_function('sessionReady&&!!window.studentJournal')
                return page
            def marked(page,expected):
                page.wait_for_function("want=>[...(CSS.highlights.get('studio-typo')||[])].map(String).sort().join()===want",arg=','.join(sorted(expected)),timeout=9000)
            teacher=visit(dict(teacher=True,review_scope=False))
            teacher.evaluate('window.openDiaryTopics()')
            fields=teacher.locator('#diaryTopicManager .topic-date textarea:visible')
            fields.first.fill('What motivates you to preservere? Karen met Jiyoung. See www.exampel.com/abcd')
            fields.nth(1).fill("It isn't easy after deep preserverance.\n오늘 english 수업, colour and color, OPIc IH")
            marked(teacher,['preservere','preserverance','english'])
            # The line lies exactly under the word in the field, also after the page changes size.
            for width in (1366,390):
                teacher.set_viewport_size(dict(width=width,height=844))
                teacher.wait_for_timeout(300)
                for field in (fields.first,fields.nth(1)):
                    self.assertEqual(field.evaluate("""e=>{const c=e.nextElementSibling,a=e.getBoundingClientRect(),b=c.getBoundingClientRect();
                        return [c.className,Math.max(...['left','top','width','height'].map(k=>Math.abs(a[k]-b[k])))<1,c.scrollHeight<=c.clientHeight+1,getComputedStyle(c).pointerEvents]}"""),
                        ['typo-copy',True,True,'none'])
                if shots:teacher.screenshot(path=f'{shots}/topics-{width}.png')
            # The word being typed is left alone until a pause, and a corrected word loses its line.
            fields.first.fill('')
            fields.first.press_sequentially('Do you persevere now')
            marked(teacher,['preserverance','english'])
            teacher.close()
            teacher=visit(dict(teacher=True,review_scope=False))
            teacher.evaluate("openAllStudentNotes('typo-user')")
            teacher.locator('#adminNotePreview').get_by_role('button',name='Edit').click()
            editor=teacher.locator('#inlineNoteForm .rich-editor')
            # A saved note shows its typos as soon as it opens.
            marked(teacher,['goed'])
            before=editor.evaluate('e=>e.innerHTML')
            editor.evaluate("e=>{e.innerHTML='<p>He <b>per</b>severe and pre<i>serve</i>re.</p><p>She goed home.</p>'}")
            marked(teacher,['preservere','goed'])
            self.assertEqual(editor.evaluate('e=>e.innerHTML'),'<p>He <b>per</b>severe and pre<i>serve</i>re.</p><p>She goed home.</p>')
            self.assertNotIn('typo',before)
            teacher.locator('#inlineNoteForm [name=hw_today]').fill('Read chaptor 2')
            marked(teacher,['preservere','goed','chaptor'])
            for width,height in ((1366,900),(390,844)):
                teacher.set_viewport_size(dict(width=width,height=height));teacher.wait_for_timeout(300)
                self.assertTrue(teacher.evaluate('document.documentElement.scrollWidth<=innerWidth+1'))
                if shots:teacher.screenshot(path=f'{shots}/note-{width}.png')
            teacher.close()
            student=visit(dict(student_id='typo-user',student_version=0,review_scope=False))
            student.evaluate("view('myLessons',false,{learningTab:'vocab'})")
            student.get_by_role('button',name='새 노트').click()
            student.locator('#studentNoteForm .rich-editor').press_sequentially('I recieved a letter. ')
            marked(student,['recieved'])
            if shots:student.screenshot(path=f'{shots}/student.png')
            self.assertEqual(errors,[])

    def test_friend_garden_and_conversation(self):
        import os
        import re
        import time
        preview_path,account_preview=(os.environ.get(key) for key in ('FRIEND_DISCOVERY_PREVIEW','ACCOUNT_PREVIEW'))
        with self.studio_server(gardens=True) as (studio,origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            def member(key):
                with studio.db() as c:
                    c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,english_first_name,english_last_name) VALUES(?,?,?,?,?,?,?,?,?,?)',
                              (key,key,key+'@example.org','','unused',time.time(),1,studio.POLICY_VERSION,key,'Brown' if key=='May' else 'Green'))
                client=studio.app.test_client()
                with client.session_transaction() as sess:
                    sess.update(student_id=key,student_version=0,review_scope=False)
                cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
                page=browser.new_page(service_workers='block')
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.goto(origin,wait_until='domcontentloaded')
                page.wait_for_function("id=>!!window.studentJournal && qaIdentity()===id",arg='student:'+key)
                page.evaluate("view('myLessons',false,{learningTab:'journey'})")
                page.locator('#learningGarden').get_by_role('button',name='Greenhouse 메뉴').click(timeout=7000)
                page.get_by_role('button',name='Greenhouse 설정').click()
                return page
            a=member('Alice')
            b=member('May')
            # The card itself always shows who can see the Greenhouse. New ones start as 전체 공개, and it changes in place.
            b.locator('#gardenSettings').get_by_role('button',name='닫기').click();expect(b.locator('#gardenSettings')).to_be_hidden()
            shown=b.locator('#learningGarden .garden-heading select')
            expect(shown).to_have_value('public');expect(shown).to_have_attribute('aria-label','내 Greenhouse 공개 범위')
            for width,height in ((320,740),(390,844),(844,390),(1366,900)):
                b.set_viewport_size(dict(width=width,height=height));shown.evaluate("e=>e.scrollIntoView({block:'center'})")
                self.assertTrue(b.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'))
                seen,water,menu=(b.locator('#learningGarden '+s).bounding_box() for s in ('.garden-heading select','.garden-water-icon','.garden-settings'))
                self.assertGreaterEqual(seen['height'],43.5)
                self.assertLessEqual(seen['y']+seen['height'],water['y']+1);self.assertLess(abs(seen['y']+seen['height']/2-menu['y']-menu['height']/2),1.5)
                self.assertTrue(shown.evaluate('e=>{const r=e.getBoundingClientRect();return e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))}'))
                if preview_path:b.screenshot(path=os.path.join(preview_path,f'audience-{width}.png'))
            shown.select_option('private')
            expect(b.locator('#studioToast')).to_have_text('공개 범위를 저장했어요.')
            expect(b.locator('.garden-audience-notice')).to_be_empty()
            expect(shown).to_be_enabled();shown.select_option('friends');expect(shown).to_be_enabled()
            expect(shown).to_have_value('friends')
            with studio.db() as c:self.assertEqual(c.execute("SELECT audience FROM friend_profiles WHERE owner='May'").fetchone()[0],'friends')
            b.locator('#learningGarden').get_by_role('button',name='Greenhouse 메뉴').click()
            b.get_by_role('button',name='Greenhouse 설정').click()
            a.evaluate("async()=>studioJsonRequest('friends',{action:'scope',audience:'friends'})")
            # The open dialog, or the Neighbors page behind it.
            surface='.friend-sheet[open], body:not(:has(.friend-sheet[open])) #favbreadBoard'
            def btn(page,name):
                # The feed menu under the page has its own 메시지.
                return page.locator(surface).get_by_role('button',name=name,exact=True).and_(page.locator(':not(.journal-feed-menu)'))
            def tab(page,name):
                page.locator('#favbreadBoard').get_by_role('tab',name=name).click()
            def follows(page):
                page.evaluate("view('favbreadPage')")
                tab(page,'Followers')
            def water_and_dismiss(button, plant):
                popup=a.locator('.garden-water-popup')
                expect(popup).to_have_count(0)
                button.click()
                expect(popup).to_be_visible()
                message=popup.locator('.garden-water-en').inner_text()
                self.assertRegex(message,'[A-Za-z]')
                self.assertRegex(popup.locator('.garden-water-ko').inner_text(),'[가-힣]')
                self.assertTrue(popup.evaluate("""(el, selector) =>
                    el.querySelector('.garden-watercolor').isEqualNode(document.querySelector(selector))
                """,plant))
                expect(popup.locator('image[href*="watering-pot.webp"]')).to_have_count(1)
                self.assertTrue(popup.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                popup.click()
                expect(popup).to_have_count(0)
                return message
            code=b.evaluate("async()=> (await studioJsonRequest('friends',{action:'list'})).code")
            expect(a.locator('#learningGarden').get_by_label('내 Greenhouse 공개 범위')).to_have_value('public')
            expect(a.locator('.friend-sheet select')).to_have_count(0)
            expect(a.get_by_placeholder('이름 (예: Jiyoung)',exact=True)).to_have_count(0)
            a.locator('#gardenSettings').get_by_role('button',name='닫기').click()
            # Followers have one entry, in Favbread. The Greenhouses page is for browsing only.
            expect(a.locator('#learningGarden')).to_be_visible(timeout=7000)
            expect(a.locator('#learningGarden').get_by_role('button',name=re.compile('친구|이웃'))).to_have_count(0)
            follows(a)
            expect(a.locator('#favbreadBoard [role=tab]')).to_have_text(['내 정원','Followers','Following','Messages'])
            expect(a.locator('#favbreadBoard')).to_contain_text('아직 팔로워가 없어요.')
            self.assertIn('page=following',a.url)
            expect(a.locator('.neighbor-count')).to_have_count(0)
            tab(a,'Followers')
            a.keyboard.press('ArrowRight')
            expect(a.get_by_role('tab',name='Following')).to_be_focused()
            # My own garden comes first: the way to the flower, the plant, what cares for it and what decorates it.
            tab(a,'내 정원')
            expect(a.locator('#favbreadBoard .garden-post')).to_have_count(1)
            expect(a.get_by_role('progressbar',name='꽃 필 때까지')).to_be_visible()
            expect(a.locator('#favbreadBoard .garden-tool')).to_have_text(['햇빛받기Journal','물주기Review','흙갈아주기Reading','화분','공간','배경'])
            a.locator('[data-garden-look=room]').click()
            rooms=a.locator('#favbreadBoard #gardenDecorate .garden-choice:visible');expect(rooms).to_have_count(3)
            rooms.nth(2).click();expect(a.locator('#favbreadBoard .garden-scene')).to_have_attribute('data-room','walnut')
            # Who may see it is behind the card's own menu.
            audience=a.locator('#favbreadBoard .garden-scope-items').get_by_role('button',name='회원 전체',exact=True)
            expect(audience).to_be_hidden();a.locator('#favbreadBoard').get_by_role('button',name='내 정원 메뉴').click();expect(audience).to_be_visible();a.keyboard.press('Escape')
            # My Learning takes the choices back, all of them.
            tab(a,'Followers');a.evaluate("view('myLessons',false,{learningTab:'journey'})");a.evaluate('gardenDecorate.open(true)');expect(a.locator('#learningGarden #gardenDecorate, #studentProgress #gardenDecorate').first).to_be_visible();expect(a.locator('#gardenDecorate .garden-choice:visible[data-part=pot]').first).to_be_visible();a.evaluate('gardenDecorate.open(false)')
            follows(a);tab(a,'Following')
            field=a.get_by_placeholder('이름 (예: Jiyoung)',exact=True)
            # No separate garden name anywhere: members appear under their own names. Settings open in place, without a dialog.
            expect(b.locator('dialog[open]')).to_have_count(0)
            expect(b.locator('#gardenSettings input')).to_have_count(0)
            expect(b.locator('#learningGarden .garden-heading')).not_to_contain_text(re.compile('May|Garden|Greenhouse'))
            field.fill('May')
            btn(a,'찾기').click()
            expect(a.locator('.friend-results')).to_contain_text('검색 결과가 없어요')
            disclosure=b.get_by_role('switch',name='이름 검색 허용')
            expect(disclosure).to_have_attribute('aria-checked','false');expect(disclosure).to_be_enabled()
            # A failed save puts the switch back where the server still has it.
            b.route('**/api/friends',lambda r:r.abort())
            disclosure.click()
            expect(b.locator('#gardenSettingsStatus')).not_to_be_empty();expect(disclosure).to_have_attribute('aria-checked','false')
            b.unroute('**/api/friends')
            disclosure.click()
            expect(disclosure).to_be_enabled();expect(disclosure).to_have_attribute('aria-checked','true')
            expect(b.locator('#gardenSettingsStatus')).to_be_empty()
            for width,height in [(320,740),(390,844),(844,390),(1366,900)]:
                b.set_viewport_size(dict(width=width,height=height))
                expect(disclosure).to_be_visible()
                self.assertTrue(b.locator('#gardenSettings').evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                self.assertGreaterEqual(disclosure.bounding_box()['height'],43.5)
                if preview_path and width in (390,1366):
                    label='Settings_Mobile' if width==390 else 'Settings_PC'
                    b.screenshot(path=str(Path(preview_path).with_name('Blissful_Garden_Name_'+label+'.png')))
            field.fill('  mAY ')
            field.press('Enter')
            expect(a.locator('.friend-results .person')).to_contain_text('May')
            for width,height in [(320,740),(390,844),(844,390),(1366,900)]:
                a.set_viewport_size(dict(width=width,height=height))
                expect(btn(a,'May 팔로우')).to_be_visible()
                for row in a.locator('#favbreadBoard .friend-search,#favbreadBoard .friend-results .person').all():
                    self.assertTrue(row.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                self.assertGreaterEqual(btn(a,'찾기').bounding_box()['height'],44)
            if preview_path:
                a.set_viewport_size(dict(width=390,height=844))
                a.locator('#favbreadBoard').screenshot(path=preview_path)
            field.fill(code)
            btn(a,'찾기').click()
            expect(a.locator('.friend-results')).to_contain_text('검색 결과가 없어요')
            field.fill('May')
            btn(a,'찾기').click()
            # 내 정보 → 설정: May closes her account, so the follow waits for her answer.
            b.set_viewport_size(dict(width=390,height=844))
            b.evaluate("view('profile',false,{settingsTab:'privacy'})")
            closed=b.get_by_role('switch',name='비공개 계정')
            expect(closed).to_be_enabled();expect(closed).to_have_attribute('aria-checked','false')
            closed.click();expect(b.locator('#studioToast')).to_have_text('비공개 계정으로 바꿨어요.')
            expect(closed).to_have_attribute('aria-checked','true')
            if account_preview:b.wait_for_timeout(400);b.screenshot(path=account_preview)
            b.evaluate("view('myLessons',false,{learningTab:'journey'})")
            btn(a,'May 팔로우').click()
            expect(btn(a,'May 팔로우 요청 취소')).to_be_visible()
            expect(b.locator('#learningGarden')).to_be_visible(timeout=7000)
            follows(b)
            expect(b.locator('#favbreadNav .neighbor-count, #studioBottomMenu .neighbor-count').filter(visible=True)).to_have_text('1',timeout=7000)
            # One received request is announced on the menu and its tab until it is answered.
            expect(b.locator('#favbreadPanel-followers')).to_contain_text('받은 요청')
            btn(b,'수락').click()
            expect(b.locator('.neighbor-count')).to_have_count(0)
            expect(b.locator('#favbreadPanel-followers .person')).to_have_count(1)
            # Following back is a separate choice, and an open audience needs no answer.
            expect(btn(b,'Alice 팔로우')).to_have_text('Follow back')
            btn(b,'메시지').click()
            b.locator('.friend-sheet input').fill('Hi Alice!')
            btn(b,'보내기').click()
            expect(b.locator('.friend-sheet .bubble')).to_contain_text('Hi Alice!')
            btn(b,'닫기').click()
            expect(btn(b,'메시지')).to_be_visible()
            b.evaluate("view('myLessons',false,{learningTab:'journey'})")
            # A private account is asked before its garden opens wider. Saying no changes nothing.
            wide=b.locator('#learningGarden').get_by_label('내 Greenhouse 공개 범위')
            expect(wide).to_have_value('friends');asked=[]
            b.once('dialog',lambda d:(asked.append(d.message),d.dismiss()));wide.select_option('public')
            expect(wide).to_be_enabled();expect(wide).to_have_value('friends');self.assertIn('기다리던 팔로우 요청도 모두 수락돼요',asked[0])
            expect(b.locator('.garden-audience-notice')).to_be_empty()
            # A failure is explained, and the answer stays when the garden behind it is drawn again.
            b.evaluate("window.keep=studioJsonFetch;studioJsonFetch=async(p,d,...r)=>{if(d?.action==='scope')throw Error('잠시 후 다시 시도해 주세요.');return keep(p,d,...r)};0")
            wide.select_option('private');expect(b.locator('.garden-audience-notice')).to_contain_text('다시 시도');expect(wide).to_have_value('friends')
            b.evaluate('studioJsonFetch=keep;refreshGarden()');b.wait_for_timeout(500);expect(b.locator('.garden-audience-notice')).to_contain_text('다시 시도')
            # The same choice in the menu of the member's own garden in Treedays opens the account and the garden together.
            b.evaluate("config.gardenBrowsing=true;view('neighborsPage')")
            scope=b.get_by_role('button',name='내 정원 메뉴');scope.click()
            b.once('dialog',lambda d:(asked.append(d.message),d.accept()));b.get_by_role('button',name='회원 전체',exact=True).click()
            expect(b.locator('#studioToast')).to_have_text('공개 범위를 저장했어요.');self.assertIn('‘회원 전체’',asked[1])
            now=b.evaluate("async()=>{const d=await studioJsonRequest('friends',{action:'list'});return [d.private,d.audience]}");self.assertEqual(now,[False,'members'])
            scope.click();expect(b.get_by_role('button',name='회원 전체',exact=True)).to_have_attribute('aria-pressed','true');b.keyboard.press('Escape')
            b.evaluate("view('profile',false,{settingsTab:'privacy'})")
            expect(closed).to_be_enabled();expect(closed).to_have_attribute('aria-checked','false')
            closed.click();expect(closed).to_have_attribute('aria-checked','true');expect(closed).to_be_enabled()
            closed.click();expect(b.locator('#studioToast')).to_have_text('공개 계정으로 바꿨어요.')
            b.evaluate("view('myLessons',false,{learningTab:'journey'})")
            wide.select_option('public')
            expect(b.locator('#studioToast')).to_contain_text('공개 범위를 저장했어요.')
            share=b.get_by_role('button',name='링크 복사',exact=True);garden_menu=b.locator('#learningGarden').get_by_role('button',name='메시지 · 공유')
            garden_menu.click()
            expect(share).to_be_visible()
            b.evaluate('''Object.defineProperty(navigator, 'clipboard', {value:{
                writeText:async value=>{window.copied=value}
            }})''')
            share.click()
            expect(b.locator('#studioToast')).to_have_text('링크를 복사했어요.')
            self.assertEqual(b.evaluate('window.copied'),origin+'/?page=home#garden='+code)
            b.evaluate("()=>{navigator.clipboard.writeText=async()=>{throw Error('denied')};document.execCommand=()=>false}")
            for _ in range(2):
                garden_menu.click();share.click()
                fallback=b.locator('#gardenSettings input[readonly]')
                expect(fallback).to_have_count(1)
                expect(fallback).to_have_value(origin+'/?page=home#garden='+code)
            self.assertTrue(fallback.evaluate('e=>e.selectionStart===0 && e.selectionEnd===e.value.length'))
            # A private Greenhouse has no address to share.
            own=b.locator('#learningGarden').get_by_label('내 Greenhouse 공개 범위')
            own.select_option('private');expect(own).to_be_enabled()
            garden_menu.click();expect(b.locator('.garden-strip-send').get_by_role('button',name='메시지',exact=True)).to_be_visible();expect(share).to_be_hidden()
            b.keyboard.press('Escape');own.select_option('public');expect(own).to_be_enabled()
            # A second tab already watered this garden. Reconcile the stale button quietly.
            b.locator('#gardenSettings').get_by_role('button',name='닫기').click()
            b.evaluate("code=>studioJsonRequest('friends',{action:'water',code})",code)
            b.locator('#learningGarden').get_by_role('button',name='물주기',exact=True).click()
            expect(b.locator('#learningGarden').get_by_role('button',name='물주기 완료',exact=True)).to_be_disabled()
            expect(b.locator('.garden-water-popup')).to_have_count(0)
            a.evaluate("view('myLessons',false,{learningTab:'journey'})")
            dashboard=a.locator('#learningGarden')
            first_message=water_and_dismiss(dashboard.get_by_role('button',name='물주기',exact=True),'#gardenArt .garden-watercolor')
            expect(dashboard.get_by_role('button',name='물주기 완료',exact=True)).to_be_disabled()
            # Links to the community board open the shared journals; the member's own page is one step away.
            a.evaluate("view('sevenBeatitudes')")
            expect(a.locator('#sevenBeatitudes')).to_be_visible(timeout=7000)
            a.evaluate("view('favbreadPage')")
            expect(a.locator('#favbreadPage')).to_be_visible(timeout=7000)
            # The page repeats the last search as it opens. Clearing the name then brings the whole list back.
            expect(a.locator('#favbreadBoard .friend-results .person')).to_have_count(1)
            a.wait_for_load_state('networkidle')
            expect(field).to_be_editable()
            field.fill('')
            expect(a.locator('#favbreadBoard .friend-results .person')).to_have_count(0)
            follows(a);tab(a,'Following')
            # Reading the unread message clears it from the list and the menu.
            expect(a.locator('#favbreadNav .neighbor-count, #studioBottomMenu .neighbor-count').filter(visible=True)).to_have_text('1')
            btn(a,'메시지 1').click()
            expect(a.locator('.friend-sheet .bubble')).to_contain_text('Hi Alice!')
            btn(a,'닫기').click()
            expect(btn(a,'메시지')).to_be_visible()
            expect(a.locator('.neighbor-count')).to_have_count(0)
            for width,height in [(320,740),(390,844),(844,390),(1366,900)]:
                a.set_viewport_size(dict(width=width,height=height))
                expect(btn(a,'May의 Greenhouse')).to_be_visible()
                board=a.locator('#favbreadBoard')
                self.assertTrue(board.evaluate('e=>e.scrollWidth<=e.clientWidth+1 && document.documentElement.scrollWidth<=innerWidth'))
                self.assertLessEqual(board.bounding_box()['width'],a.locator('main.wrap').bounding_box()['width'])
                for item in board.locator('[role=tab]:visible').all():
                    self.assertGreaterEqual(item.bounding_box()['height'],44)
                    self.assertTrue(item.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                row=board.locator('.person:visible')
                self.assertTrue(row.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                self.assertLess(row.bounding_box()['height'],80)
                # Other systems draw these letters wider. The row must still hold.
                row.evaluate("e=>e.style.letterSpacing='.6px'")
                self.assertLess(row.bounding_box()['height'],80)
                self.assertTrue(row.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                row.evaluate("e=>e.style.letterSpacing=''")
            a.set_viewport_size(dict(width=780,height=800))
            a.evaluate("document.documentElement.style.zoom='2'")
            self.assertTrue(a.locator('#favbreadBoard').evaluate(
                'e=>e.getBoundingClientRect().right<=innerWidth && e.scrollWidth<=e.clientWidth+1'))
            a.evaluate("document.documentElement.style.zoom=''")
            a.set_viewport_size(dict(width=320,height=740))
            # May has a leafy plant. The visitor's own garden still has a seed.
            with studio.db() as c:
                c.executemany('INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)',
                              [('May','2025-01-%02d'%(i//12+1),'read',format(i,'064x'),time.time()) for i in range(19)])
            btn(a,'May의 Greenhouse').click()
            expect(a.locator('.garden-visit .garden-foliage')).to_be_visible()
            self.assertNotEqual(first_message,water_and_dismiss(btn(a,'물주기'),'.garden-visit>.garden-watercolor'))
            expect(btn(a,'오늘 물주기 완료')).to_be_disabled()
            for width,height in [(320,740),(390,844),(844,390),(1366,900)]:
                a.set_viewport_size(dict(width=width,height=height))
                self.assertTrue(a.locator('.friend-sheet').evaluate("e=>e.scrollWidth<=e.clientWidth+1"))
            guest=browser.new_page(service_workers='block')
            guest.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
            guest.goto(origin+'/?page=home#garden='+code,wait_until='domcontentloaded')
            expect(guest.locator('.friend-sheet .garden-visit>svg.garden-watercolor')).to_be_visible(timeout=9000)
            expect(btn(guest,'물주기')).to_have_count(0)
            # Signing out clears the lists before anyone else uses this browser.
            btn(a,'닫기').click()
            expect(btn(a,'메시지')).to_be_visible()
            a.evaluate("()=>{student=null;syncLearningNav()}")
            expect(a.locator('#favbreadBoard :is(.person,.talk-row,.garden-post)')).to_have_count(0)
            # A visitor keeps Favbread itself, without the member's unread count.
            expect(a.locator('#favbreadNav')).not_to_have_attribute('hidden', '')
            expect(a.locator('#favbreadNav .neighbor-count').filter(visible=True)).to_have_count(0)

    def test_stories_and_member_pages(self):
        import io
        import os
        import time
        from PIL import Image
        from studio_items import studio_save
        preview=os.environ.get('STORIES_PREVIEW')
        with self.studio_server(gardens=True) as (studio,origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            with studio.db() as c:
                for key,name in (('me','Mina'),('rose','Rose')):
                    c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,english_first_name,english_last_name) VALUES(?,?,?,?,?,?,?,?,?,?)',
                              (key,key,key+'@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION,name,'Kim'))
                    c.execute('INSERT INTO friend_profiles(owner,code,audience) VALUES(?,?,?)',(key,('a' if key=='me' else 'b')*16,'public'))
                    c.executemany('INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)',
                                  [(key,'2026-01-01','read',format(i,'064x'),time.time()) for i in range(157)])
                c.execute("INSERT INTO member_follows(follower,followed,state,created) VALUES('rose','me','following',0),('me','rose','following',0)")
                studio_save(c,'vocab','me',dict(expression='bloom',meaning='꽃이 피다'))
                studio_save(c,'vocab','rose',dict(expression='gentle',meaning='다정한'))
                c.execute("INSERT INTO shared_notes VALUES('rose','vocab','members')")
            errors=[]
            def visit(key,path='/?page=my-lessons',width=390,height=844):
                page=browser.new_page(service_workers='block',viewport=dict(width=width,height=height),reduced_motion='reduce')
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.on('dialog',lambda d:d.accept())
                client=studio.app.test_client()
                with client.session_transaction() as sess:sess.update({'teacher':True} if key=='teacher' else dict(student_id=key,student_version=0,review_scope=False))
                cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.goto(origin+path,wait_until='domcontentloaded')
                return page
            def shot(page,name):
                if preview:page.wait_for_timeout(500);page.screenshot(path=f'{preview}/{name}.png')
            def fits(page,selector):
                for width,height in ((320,640),(390,844),(844,390),(1366,900)):
                    page.set_viewport_size(dict(width=width,height=height));page.wait_for_timeout(60)
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'),(selector,width))
                    box=page.locator(selector)
                    self.assertTrue(box.evaluate('e=>e.scrollWidth<=e.clientWidth+1'),(selector,width))
                    for b in box.locator('button:visible,summary:visible,select:visible').all():
                        self.assertGreaterEqual(b.bounding_box()['height'],43.5,(selector,width,b.inner_text()))
                    if preview:page.screenshot(path=f"{preview}/{selector.strip('#.').split('.')[-1]}-{width}.png")
            me,rose=visit('me'),visit('rose')
            for page in (me,rose):expect(page.locator('#todayLearning')).to_be_visible(timeout=15000)
            # Stories: Greenhouses opens with the row. The studio has no circle of its own.
            me.evaluate("view('neighborsPage')")
            bar=me.locator('.story-bar')
            expect(bar.locator('.story-circle')).to_have_count(1)
            expect(bar).not_to_contain_text('스튜디오')
            viewer=me.locator('.story-viewer')
            add=bar.get_by_role('button',name='스토리 올리기')
            composer=me.locator('.story-composer');send=composer.locator('.story-foot .primary')
            # First a card is picked by its look, with nothing to post yet. Then it is filled at full size.
            add.click()
            expect(composer.get_by_role('heading',name='오늘은 어떤 이야기를 남길까요?')).to_be_visible()
            expect(send).to_have_count(0)
            fits(me,'.story-composer');me.set_viewport_size(dict(width=390,height=844));shot(me,'composer-pick')
            composer.get_by_role('button',name='오늘의 빈칸').click()
            expect(send).to_be_disabled();expect(send).to_have_text('먼저 채워 주세요')
            composer.get_by_label('이어서 쓰기').fill('a quiet morning walk with my dog')
            expect(send).to_be_enabled()
            fits(me,'.story-composer');me.set_viewport_size(dict(width=390,height=844));shot(me,'composer-blank')
            # Words survive a look at the other cards, and closing.
            composer.get_by_role('button',name='다른 스토리 고르기').click()
            composer.get_by_role('button',name='닫기').click()
            expect(composer).to_have_count(0);expect(add).to_be_focused()
            add.click();composer.get_by_role('button',name='오늘의 빈칸').click()
            expect(composer.get_by_label('이어서 쓰기')).to_have_value('a quiet morning walk with my dog')
            composer.get_by_role('button',name='다른 스토리 고르기').click()
            composer.get_by_role('button',name='단어 하나').click()
            composer.get_by_role('button',name='bloom').click()
            expect(composer.locator('.story-card')).to_contain_text('꽃이 피다')
            fits(me,'.story-composer');me.set_viewport_size(dict(width=390,height=844));shot(me,'composer-word')
            composer.get_by_role('button',name='스토리에 올리기').click()
            expect(composer).to_be_hidden()
            # One circle is mine: it opens my story, and its plus writes another.
            expect(bar.locator('.story-circle')).to_have_count(1)
            expect(bar.get_by_role('button',name='내 스토리 보기')).to_be_visible()
            for name,option in (('내 Greenhouse',None),('기분 날씨','I feel better now.'),('둘 중 하나','Coffee')):
                add.click()
                composer.get_by_role('button',name=name).click()
                if name=='기분 날씨':expect(send).to_be_disabled()
                if option:composer.get_by_role('button',name=option).click()
                fits(me,'.story-composer');me.set_viewport_size(dict(width=390,height=844));shot(me,'composer-'+('choice' if option=='Coffee' else 'weather' if option else 'garden'))
                composer.get_by_role('button',name='스토리에 올리기').click()
                expect(composer).to_be_hidden()
            add.click()
            composer.get_by_role('button',name='사진과 단어').click()
            picture=io.BytesIO();Image.new('RGB',(900,1200),'#9fc3b0').save(picture,'PNG')
            composer.get_by_label('사진 고르기').set_input_files(dict(name='walk.png',mimeType='image/png',buffer=picture.getvalue()))
            expect(composer.locator('.story-shot')).to_be_visible()
            expect(send).to_be_disabled()
            composer.get_by_label('영어 단어 하나 (예: peaceful)').fill('peaceful')
            fits(me,'.story-composer');me.set_viewport_size(dict(width=390,height=844));shot(me,'composer-photo')
            composer.get_by_role('button',name='스토리에 올리기').click()
            expect(composer).to_be_hidden()
            # The neighbor pauses the cards, votes, and sends one emoji.
            rose.evaluate("view('neighborsPage')")
            rose.locator('.story-bar').get_by_role('button',name='Mina 스토리 보기').click()
            seen=rose.locator('.story-viewer')
            seen.get_by_role('button',name='잠시 멈추기').click()
            expect(seen.locator('.story-card[data-kind=word]')).to_contain_text('bloom')
            for n,kind in enumerate(('word','garden','weather','choice','photo')):
                expect(seen.locator('.story-card[data-kind='+kind+']')).to_be_visible()
                if kind=='garden':expect(seen.locator('.garden-scene-pot.growing>svg')).to_be_visible()
                if kind=='choice':
                    seen.get_by_role('button',name='Tea').click()
                    expect(seen.locator('.story-vote .mine')).to_contain_text('1')
                    edge=seen.get_by_role('button',name='다음 스토리').bounding_box()['x']
                    self.assertLessEqual(max(b['x']+b['width'] for b in (e.bounding_box() for e in seen.locator('.story-vote button').all())),edge+1)
                for width,height in ((320,568),(844,390),(1366,900),(390,844)):
                    rose.set_viewport_size(dict(width=width,height=height));rose.wait_for_timeout(50)
                    self.assertTrue(seen.evaluate('e=>e.scrollWidth<=e.clientWidth+1'),(kind,width))
                    self.assertTrue(seen.locator('.story-card').evaluate('e=>e.scrollWidth<=e.clientWidth+1&&(e.dataset.kind==="photo"||e.scrollHeight<=e.clientHeight+1)'),(kind,width))
                shot(rose,'story-'+kind)
                if n<4:seen.get_by_role('button',name='다음 스토리').click()
            seen.get_by_role('button',name='👏').click()
            expect(seen).to_contain_text('마음을 전했어요.')
            seen.get_by_role('button',name='닫기').click()
            me.evaluate('refreshSiteNotices()')
            me.locator('#siteNoticeBell').click()
            me.locator('.site-notice-row').filter(has_text='내 스토리에 반응했어요').click()
            expect(viewer).to_be_visible()
            for _ in range(4):
                if viewer.locator('.story-card[data-kind=photo]').count():break
                viewer.get_by_role('button',name='다음 스토리').click()
            viewer.get_by_role('button',name='본 사람 1').click()
            expect(viewer.locator('.story-viewers li')).to_have_text('Rose👏')
            fits(me,'.story-viewer');me.set_viewport_size(dict(width=390,height=844))
            shot(me,'mine')
            viewer.get_by_role('button',name='삭제').click()
            expect(viewer.locator('.story-card[data-kind=photo]')).to_have_count(0)
            viewer.get_by_role('button',name='닫기').click()
            # A neighbor's card leads to the same question, ready to answer.
            with studio.db() as c:
                c.execute("INSERT INTO stories VALUES('blankone','me','blank',?,'friends',?,?)",('{"text":"I’m looking forward to spring"}',time.time()-9,time.time()+600))
            rose.reload(wait_until='domcontentloaded');rose.wait_for_function('()=>!!window.studioStories&&qaIdentity()==="student:rose"')
            rose.evaluate("view('neighborsPage')")
            rose.locator('.story-bar').get_by_role('button',name='Mina 스토리 보기').click()
            seen.get_by_role('button',name='나도 채우기').click()
            expect(seen).to_have_count(0)
            expect(rose.locator('.story-composer .story-card')).to_contain_text('I’m looking forward to')
            rose.locator('.story-composer').get_by_label('이어서 쓰기').fill('summer')
            rose.locator('.story-composer').get_by_role('button',name='스토리에 올리기').click()
            expect(rose.locator('.story-composer')).to_have_count(0)
            with studio.db() as c:
                self.assertIn('I’m looking forward to summer',c.execute("SELECT payload FROM stories WHERE owner='rose'").fetchone()[0])
                c.execute("DELETE FROM stories WHERE owner='rose' OR id='blankone'")
            # Left alone, the cards move on by themselves and the last one closes the viewer.
            rose.reload(wait_until='domcontentloaded');rose.wait_for_function('()=>!!window.studioStories&&qaIdentity()==="student:rose"')
            rose.evaluate("view('neighborsPage')")
            finish="()=>document.querySelector('.story-dots b').getAnimations()[0].finish()"
            state="()=>document.querySelector('.story-dots b').getAnimations()[0].playState"
            rose.locator('.story-bar').get_by_role('button',name='Mina 스토리 보기').click()
            first=seen.locator('.story-card').get_attribute('data-kind')
            rose.wait_for_function('('+state+")()==='running'")
            # A finger on the card and an open report form both hold it.
            card=seen.locator('.story-card').bounding_box()
            rose.mouse.move(card['x']+card['width']/2,card['y']+20);rose.mouse.down()
            self.assertEqual(rose.evaluate(state),'paused')
            rose.mouse.up();self.assertEqual(rose.evaluate(state),'running')
            seen.get_by_role('button',name='신고').click();self.assertEqual(rose.evaluate(state),'paused')
            seen.get_by_role('button',name='취소').click();self.assertEqual(rose.evaluate(state),'running')
            rose.evaluate(finish)
            expect(seen.locator('.story-card[data-kind='+first+']')).to_have_count(0)
            for _ in range(8):
                if not seen.count():break
                rose.evaluate(finish);rose.wait_for_timeout(150)
            expect(seen).to_have_count(0)
            # A circle leaves an open page when its day is over, without a reload.
            with studio.db() as c:c.execute("UPDATE stories SET expires=?",(time.time()+6,))
            rose.reload(wait_until='domcontentloaded');rose.wait_for_function('()=>!!window.studioStories&&qaIdentity()==="student:rose"')
            rose.evaluate("view('neighborsPage')")
            expect(rose.locator('.story-bar').get_by_role('button',name='Mina 스토리 보기')).to_have_count(0,timeout=12000)
            expect(rose.locator('.story-circle')).to_have_count(1)
            # A name opens that member's page: the Greenhouse and what they share.
            me.get_by_role('article',name='Rose의').get_by_role('button',name='Rose',exact=True).click()
            sheet=me.locator('.friend-sheet')
            sheet.locator('summary',has_text='단어장 1').click()
            expect(sheet.locator('.profile-shelf')).to_contain_text('gentle 다정한')
            sheet.get_by_label('댓글 남기기').fill('So pretty!')
            sheet.get_by_role('button',name='등록',exact=True).click()
            sheet.get_by_role('button',name='Mina 댓글 좋아요 0').click()
            expect(sheet.get_by_role('button',name='Mina 댓글 좋아요 1')).to_have_attribute('aria-pressed','true')
            shot(me,'profile')
            sheet.get_by_role('button',name='닫기').click()
            self.assertEqual(errors,[])

    def test_shared_notebooks_board_and_audience(self):
        import os
        import time
        from studio_items import studio_save
        preview=os.environ.get('SHARED_NOTES_PREVIEW')
        with self.studio_server() as (studio,origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            with studio.db() as c:
                for key,name in (('me','Mina'),('rose','Rose')):
                    c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,english_first_name,english_last_name) VALUES(?,?,?,?,?,?,?,?,?,?)',
                              (key,key,key+'@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION,name,'Kim'))
                studio_save(c,'mistake','rose',dict(before='She go to school.',after='She goes to school.',explanation='3인칭 단수에는 -s를 붙여요.'))
                studio_save(c,'vocab','rose',dict(expression='bloom',meaning='꽃이 피다',example='The roses bloom in May.',example_translation='장미는 5월에 핀다.'))
                studio_save(c,'vocab','me',dict(expression='greenhouse',meaning='온실'))
                c.execute("INSERT INTO shared_notes VALUES('rose','mistake','public')")
                c.execute("INSERT INTO shared_notes VALUES('rose','vocab','members')")
            errors=[]
            def visit(key=None):
                page=browser.new_page(service_workers='block',viewport=dict(width=390,height=844))
                page.on('pageerror',lambda e:errors.append(str(e)))
                if key:
                    client=studio.app.test_client()
                    with client.session_transaction() as sess:sess.update(student_id=key,student_version=0,review_scope=False)
                    cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
                    page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.goto(origin+'/?page=shared-notes',wait_until='domcontentloaded')
                return page
            guest=visit()
            expect(guest.locator('.shared-note')).to_contain_text('She goes to school.',timeout=15000)
            expect(guest.locator('#sharedNotesBoard')).not_to_contain_text('Rose')
            expect(guest.locator('.shared-note button, #sharedNotesBoard select')).to_have_count(0)
            guest.get_by_role('tab',name='단어장').click()
            expect(guest.locator('#sharedNotesBoard')).to_contain_text('아직 공유된 단어장이 없어요.')
            me=visit('me')
            expect(me.locator('.shared-note')).to_contain_text('Rose',timeout=15000)
            if preview:me.wait_for_timeout(400);me.screenshot(path=preview+'/mistakes.png')
            me.get_by_role('tab',name='단어장').click()
            expect(me.locator('.shared-note')).to_have_count(1)
            me.locator('.shared-note').get_by_role('button',name='담기').click()
            me.wait_for_timeout(500)
            with studio.db() as c:self.assertEqual(c.execute("SELECT COUNT(*) FROM studio_items WHERE owner='me' AND kind='vocab'").fetchone()[0],2)
            scope=me.get_by_label('내 단어장 공개 범위')
            expect(scope).to_be_enabled();expect(scope).to_have_value('private')
            scope.select_option('members')
            expect(me.locator('.shared-note')).to_have_count(3)
            mine=me.locator('.shared-note').filter(has_text='greenhouse')
            mine.get_by_role('button',name='숨기기').click()
            expect(mine.get_by_role('button',name='다시 보이기')).to_be_visible()
            for width,height in ((320,740),(390,844),(844,390),(1366,900)):
                me.set_viewport_size(dict(width=width,height=height))
                self.assertTrue(me.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'),width)
                for item in me.locator('#sharedNotesBoard button:visible').all():self.assertGreaterEqual(item.bounding_box()['height'],43.5)
                if preview:me.wait_for_timeout(300);me.screenshot(path=f'{preview}/vocab-{width}.png')
            # The same choice sits in the notebook itself.
            me.evaluate("view('myLessons',false,{learningTab:'vocab'})")
            own=me.locator('#vocabScope select')
            expect(own).to_be_enabled(timeout=15000);expect(own).to_have_value('members')
            if preview:me.wait_for_timeout(400);me.screenshot(path=preview+'/notebook.png')
            # The five notebooks are in one place, and the menu's button leads there.
            me.set_viewport_size(dict(width=390,height=844))
            row=me.locator('#notebookNavigation')
            for name,panel in (('노트','#studentNotesCard'),('레슨노트','#lessonNotesTabPanel'),('스크랩','#scrapCard'),('오답노트','#mistakesCard'),('레슨노트','#lessonNotesTabPanel'),('단어장','#vocabCard')):
                row.get_by_role('button',name=name,exact=True).click()
                expect(me.locator(panel)).to_be_visible()
                expect(row.locator('[aria-pressed=true]')).to_have_text(name)
                self.assertTrue(me.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'),name)
                if preview:me.wait_for_timeout(400);me.screenshot(path=f'{preview}/space-{name}.png')
            me.set_viewport_size(dict(width=320,height=740))
            self.assertEqual(row.locator('button').evaluate_all('es=>new Set(es.map(e=>e.offsetTop)).size'),1)
            self.assertTrue(row.evaluate('e=>[...e.children].every(b=>b.scrollWidth<=b.clientWidth+1)'))
            if preview:me.wait_for_timeout(400);me.screenshot(path=preview+'/space-320.png')
            me.get_by_role('button',name='다른 회원 단어장').click()
            expect(me.locator('#sharedNotesTab-vocab')).to_have_attribute('aria-selected','true')
            me.locator('#studioHeaderMenuToggle').click()
            me.locator('.studio-adaptive-menu').get_by_role('button',name='내 노트',exact=True).click()
            expect(me.locator('#vocabCard')).to_be_visible()
            me.set_viewport_size(dict(width=1366,height=900))
            me.evaluate('openMyMistakes()')
            expect(me.locator('#learningToolsDialog').get_by_label('내 오답노트 공개 범위')).to_have_value('private')
            rose=visit('rose')
            rose.get_by_role('tab',name='단어장').click(timeout=15000)
            expect(rose.locator('.shared-note')).to_have_count(2)
            expect(rose.locator('#sharedNotesList')).not_to_contain_text('greenhouse')
            self.assertEqual(errors,[])

    def test_every_pot_stands_on_the_bench(self):
        """No pot floats before the window, whatever else the card holds and however tall it is."""
        import time
        with self.studio_server() as (studio,origin),sync_playwright() as p,p.chromium.launch() as browser:
            # A sprout, a grown plant with finished ones, seeds to choose, and the note after a new seed.
            stages=dict(sprout=3,bloom=255,choosing=192,planted=201)
            with studio.db() as c:
                for key,points in stages.items():
                    c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,english_first_name,english_last_name) VALUES(?,?,?,?,?,?,?,?,?,?)',(key,key,key+'@example.invalid','','x',time.time(),1,studio.POLICY_VERSION,'Mina','Kim'))
                    c.executemany('INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)',[(key,'2026-12-25','read',format(i,'064x'),time.time()) for i in range(points)])
            for key in stages:
                page=browser.new_page(service_workers='block',viewport=dict(width=390,height=844));client=studio.app.test_client()
                with client.session_transaction() as state:state.update(student_id=key,student_version=0,review_scope=False)
                cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME']);page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.goto(origin,wait_until='domcontentloaded')
                page.wait_for_function("id=>!!window.studentJournal&&qaIdentity()===id",arg='student:'+key)
                page.evaluate("view('myLessons',false,{learningTab:'journey'})")
                expect(page.locator('#learningGarden:not(.greenhouse-loading) #gardenArt svg.garden-watercolor')).to_be_visible(timeout=20000)
                for width,height in ((320,740),(390,844),(844,390),(1366,900)):
                    page.set_viewport_size(dict(width=width,height=height));page.wait_for_timeout(200)
                    # The wood starts at row 640 of 800 in the phone painting and row 622 of 750 in the wide-screen one.
                    seen=page.evaluate("""()=>{const card=document.querySelector('#learningGarden'),r=card.getBoundingClientRect(),[w,h,top]=innerWidth<1040?[1040,800,640]:[1200,750,622];
                     const foot=svg=>{const m=svg.getScreenCTM();return r.top+card.clientTop+card.clientHeight-286*m.d-m.f};
                     return {bench:(h-top)*Math.max(card.clientWidth/w,card.clientHeight/h),
                      feet:[...card.querySelectorAll('#gardenArt svg.garden-watercolor,.greenhouse-plant:is([data-place="0"],[data-place="1"],[data-place="2"],[data-place="3"],[data-place="4"]) svg.garden-watercolor')].map(foot)}}""")
                    self.assertTrue(seen['feet'],(key,width))
                    for foot in seen['feet']:self.assertTrue(8<foot<seen['bench']-6,(key,width,seen))
                page.close()

    def test_own_greenhouse_has_an_action_row_like_a_photo(self):
        import os
        import time
        preview=os.environ.get('GARDEN_FEED_PREVIEW')
        with self.studio_server() as (studio,origin),sync_playwright() as p,p.chromium.launch() as browser:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,english_first_name,english_last_name) VALUES(?,?,?,?,?,?,?,?,?,?)',('me','me','me@example.invalid','','x',time.time(),1,studio.POLICY_VERSION,'Mina','Kim'))
                c.executemany('INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)',[('me','2026-12-01','read',format(i,'064x'),time.time()) for i in range(255)])
                c.executemany("INSERT INTO garden_water VALUES('me',?,'other')",[('2025-%02d-%02d'%(m,d),) for m in range(1,6) for d in range(1,26)])
            page=browser.new_page(service_workers='block',viewport=dict(width=390,height=844));client=studio.app.test_client();errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            page.add_init_script("navigator.share=async d=>{window.shared=d}")
            with client.session_transaction() as state:state.update(student_id='me',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME']);page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
            page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
            page.goto(origin,wait_until='domcontentloaded')
            page.wait_for_function("()=>!!window.studentJournal&&qaIdentity()==='student:me'")
            page.evaluate("view('myLessons',false,{learningTab:'journey'})")
            card=page.locator('#learningGarden');expect(page.locator('#learningGarden:not(.greenhouse-loading) #gardenArt svg.garden-watercolor')).to_be_visible(timeout=20000)
            drop=card.locator('.garden-water-icon');talk=card.get_by_role('button',name='댓글',exact=True);plane=card.get_by_role('button',name='메시지 · 공유')
            paint=lambda:drop.locator('span').evaluate("e=>getComputedStyle(e,'::before').maskImage+getComputedStyle(e,'::before').webkitMaskImage")
            def fits(state):
                for width,height in ((320,740),(390,844),(844,390),(1366,900)):
                    page.set_viewport_size(dict(width=width,height=height));page.wait_for_timeout(200);card.evaluate("e=>e.scrollIntoView({block:'end'})")
                    if preview:
                        at=card.bounding_box();page.screenshot(path=f'{preview}/row-{state}-{width}.png',full_page=False,clip=dict(x=max(0,at['x']-8),y=max(0,at['y']-52),width=at['width']+16,height=at['height']+60))
                    edge=card.bounding_box();row=[x.bounding_box() for x in (drop,card.locator('.garden-received'),talk,plane,card.locator('#gardenToggle'))]
                    # The row stands on white, below the picture; the menu shares the line of the audience, at its right end.
                    self.assertGreaterEqual(row[0]['y'],edge['y']+card.evaluate('e=>e.clientHeight')-.5)
                    dots,seen=(card.locator('.garden-heading '+x).bounding_box() for x in ('.garden-settings','select'))
                    self.assertLess(abs(dots['y']+dots['height']/2-seen['y']-seen['height']/2),1.5);self.assertLessEqual(dots['y']+dots['height'],edge['y']+.5)
                    self.assertLess(abs(dots['x']+dots['width']-edge['x']-edge['width']),2.5);self.assertLessEqual(seen['x']+seen['width'],dots['x']+.5)
                    # Lower left, in one line, in this order, with nothing on top of anything else.
                    self.assertLess(row[0]['x']-edge['x'],16,(state,width));self.assertLess(edge['y']+edge['height']-row[0]['y']-row[0]['height'],16)
                    for a,b in zip(row,row[1:]):self.assertLessEqual(a['x']+a['width'],b['x']+.5,(state,width,row))
                    self.assertLessEqual(row[-1]['x']+row[-1]['width'],edge['x']+edge['width'])
                    for x in (talk,plane,card.locator('#gardenToggle'),card.locator('.garden-settings')):
                        self.assertTrue(x.evaluate("e=>{e.scrollIntoView({block:'center'});const r=e.getBoundingClientRect();return e.contains(document.elementFromPoint(r.x+r.width/2,r.y+r.height/2))}"),(state,width))
                    for x in (drop,talk,plane):self.assertGreaterEqual(min(x.bounding_box()['width'],x.bounding_box()['height']),43.5)
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'))
                page.set_viewport_size(dict(width=390,height=844))
            self.assertIn("fill='none'",paint().replace('%27',"'"));fits('before')
            drop.click();expect(page.locator('.garden-water-popup')).to_be_visible()
            page.locator('.garden-water-popup').get_by_role('button',name='닫기',exact=True).click()
            expect(drop).to_have_attribute('aria-label','물주기 완료');expect(drop).to_be_disabled()
            expect(card.locator('.garden-received')).to_have_text('126')
            self.assertNotIn("fill='none'",paint().replace('%27',"'"));fits('watered')
            page.evaluate("()=>{const c=document.querySelector('#learningGarden');c.dataset.sky='night'}");fits('night');self.assertEqual(card.evaluate('e=>getComputedStyle(e).borderBottomColor'),'rgb(255, 255, 255)')
            # Comments open in the site's own window: from below on a phone, at the right on a computer.
            talk.click();window=page.get_by_role('dialog',name='댓글');expect(window).to_be_visible();expect(window).to_contain_text('아직 댓글이 없어요.')
            field=window.get_by_label('댓글 남기기');send=window.get_by_role('button',name='등록',exact=True)
            expect(send).to_be_hidden();field.fill('Growing well!');send.click()
            expect(window.locator('.cmt-entry')).to_contain_text('Growing well!');expect(field).to_have_value('')
            window.get_by_role('button',name='Mina에게 답글').click();expect(field).to_have_value('@Mina ')
            field.press_sequentially('Thank you!');send.click()
            # A reply hangs under its comment, open once it is written, and folds again.
            expect(window.locator('.cmt-reply')).to_contain_text('Thank you!');expect(window).to_contain_text('작성자')
            window.get_by_role('button',name='답글 숨기기').click();expect(window.locator('.cmt-reply')).to_have_count(0)
            window.get_by_role('button',name='답글 1개 보기').click();expect(window.locator('.cmt-reply')).to_have_count(1)
            heart=window.get_by_role('button',name='Mina 댓글 좋아요 0').first;heart.click()
            expect(window.get_by_role('button',name='Mina 댓글 좋아요 1')).to_have_attribute('aria-pressed','true')
            for width,height in ((320,740),(390,844),(844,390),(1366,900)):
                page.set_viewport_size(dict(width=width,height=height));page.wait_for_timeout(350)
                box=window.bounding_box()
                if width<900:self.assertAlmostEqual(box['y']+box['height'],height,delta=1)
                else:self.assertAlmostEqual(box['x']+box['width'],width-24,delta=9)
                expect(field).to_be_in_viewport(ratio=1)
                self.assertTrue(window.evaluate('e=>[e,...e.querySelectorAll(".cmt-list,.cmt-dock")].every(x=>x.scrollWidth<=x.clientWidth+1)'),width)
                self.assertTrue(window.locator('.cmt-field').evaluate('e=>parseFloat(getComputedStyle(e).borderTopLeftRadius)*2>=e.offsetHeight-3'))
                if preview:page.screenshot(path=f'{preview}/window-{width}.png')
            page.set_viewport_size(dict(width=390,height=844));page.wait_for_timeout(300)
            field.fill('A draft');page.mouse.click(200,40);expect(window).to_be_hidden()
            opened=card.get_by_role('button',name='댓글 2개',exact=True);expect(opened).to_be_focused();opened.click();expect(field).to_have_value('A draft')
            page.keyboard.press('Escape');expect(window).to_be_hidden()
            self.assertEqual(plane.locator('span').evaluate('e=>{const m=new DOMMatrix(getComputedStyle(e).transform);return Math.round(Math.atan2(m.b,m.a)*180/Math.PI)}'),-45)
            menu=card.locator('.garden-strip-send .garden-menu-items')
            plane.click();expect(menu.get_by_role('button')).to_have_text(['메시지','공유하기','링크 복사'])
            box=menu.bounding_box();self.assertGreaterEqual(box['x'],0);self.assertLessEqual(box['x']+box['width'],390)
            if preview:page.screenshot(path=preview+'/row-menu.png')
            menu.get_by_role('button',name='공유하기').click();page.wait_for_function('()=>window.shared')
            self.assertRegex(page.evaluate('window.shared.url'),r'/\?page=home#garden=[a-f0-9]{16}$')
            plane.click();menu.get_by_role('button',name='메시지',exact=True).click()
            expect(page.locator('#favbreadPage')).to_be_visible();expect(page.locator('#favbreadPanel-messages')).to_be_visible()
            self.assertEqual(errors,[])

    def test_favbread_is_laid_out_like_a_photo_app_and_replies_work(self):
        import time
        with self.studio_server() as (studio,origin),sync_playwright() as p,p.chromium.launch() as browser:
            day=studio.now().date().isoformat()
            with studio.db() as c:
                for key,name in (('me','Mina'),('karen','Karen')):
                    c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,english_first_name,english_last_name) VALUES(?,?,?,?,?,?,?,?,?,?)',(key,key,key+'@example.invalid','','x',time.time(),1,studio.POLICY_VERSION,name,'Kim'))
            client=studio.app.test_client()
            with client.session_transaction() as state:state.update(student_id='me',student_version=0,review_scope=False)
            client.get('/api/diary/community')
            with studio.db() as c:
                for key in ('me','karen'):
                    c.execute('INSERT INTO private_diary(owner,day,original,updated,completed_at) VALUES(?,?,?,?,?)',(key,day,'A short day of '+key,day,day))
                    c.execute('INSERT INTO diary_sharing VALUES(?,?,?,?)',(key,day,'public',day))
            page=browser.new_page(service_workers='block',viewport=dict(width=390,height=844));errors=[]
            page.on('pageerror',lambda e:errors.append(str(e)))
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME']);page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
            page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
            page.goto(origin+'/?page=favbread',wait_until='domcontentloaded')
            feed=page.locator('#sevenBeatitudesFeed .diary-feed-post');expect(feed).to_have_count(2,timeout=20000)
            bar=page.locator('#sevenBeatitudes .journal-feed-rail');expect(page.locator('#sevenBeatitudes .story-bar')).to_be_visible()
            self.assertEqual(bar.get_by_role('button').evaluate_all("els=>els.map(e=>e.getAttribute('aria-label'))"),['전체 일기','내 일기장','새 일기','메시지','내 프로필'])
            for width,height in ((320,740),(390,844),(844,390),(1366,850)):
                page.set_viewport_size(dict(width=width,height=height));page.evaluate('scrollTo(0,0)');page.wait_for_timeout(250)
                title,modes,stories,first=(page.locator('#sevenBeatitudes '+x).first.bounding_box() for x in ('h1','.journal-modes','.story-bar','.diary-feed-post'))
                # One column looks the same either way, so a phone has no view switch. Elsewhere it stands beside the name, and the feed starts right under the stories.
                if width<=600 or width>960:
                    # The header names the service, so the view switch has the row to itself. A phone on its side
                    # shows only marks up there, so its page keeps the title.
                    expect(page.locator('#serviceHeaderBrand>span')).to_have_text('Favbread')
                    if width<=600:self.assertIsNone(modes);self.assertLess(stories['y']-page.locator('main.wrap').bounding_box()['y'],160)
                    else:self.assertAlmostEqual(modes['x']+modes['width'],page.locator('#sevenBeatitudes').bounding_box()['x']+page.locator('#sevenBeatitudes').bounding_box()['width'],delta=2)
                else:
                    self.assertLess(abs(title['y']+title['height']/2-modes['y']-modes['height']/2),4,width);self.assertGreater(modes['x'],title['x'])
                # On a phone Favbread's own menu sits between the stories and the first journal.
                self.assertLess(first['y']-stories['y']-stories['height'],24+(bar.bounding_box()['height'] if width<=600 else 0),width)
                box=bar.bounding_box()
                if width<=600:self.assertLessEqual(box['y']+box['height'],first['y']+1)
                elif width<1040:self.assertAlmostEqual(box['y']+box['height'],height-(6 if height<=540 and width>height else 12),delta=1)
                else:self.assertLess(box['x']+box['width'],first['x'])
                for item in bar.get_by_role('button').all():self.assertGreaterEqual(min(item.bounding_box()[x] for x in ('width','height')),43.5)
                self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'),width)
            page.set_viewport_size(dict(width=390,height=844))
            post=feed.filter(has_text='of karen');post.get_by_role('button',name='댓글',exact=True).click()
            talk=page.get_by_role('dialog',name='댓글');field=talk.get_by_label('댓글 남기기')
            field.fill('Well done!');talk.get_by_role('button',name='등록',exact=True).click();expect(talk.locator('.cmt-entry')).to_have_count(1)
            talk.get_by_role('button',name='Mina에게 답글').click();field.press_sequentially('Again!');talk.get_by_role('button',name='등록',exact=True).click()
            expect(talk.locator('.cmt-reply')).to_contain_text('Again!')
            page.once('dialog',lambda d:d.accept());talk.get_by_role('button',name='Mina 댓글 삭제').first.click()
            # The reply stays when the comment above it goes.
            expect(talk.locator('.cmt-entry')).to_have_count(1);expect(talk.locator('.cmt-entry')).to_contain_text('Again!')
            talk.get_by_role('button',name='댓글 닫기').click()
            page.locator('#studioHeaderMenuToggle').click();page.locator('#studioHeaderNav>.studio-adaptive-menu').get_by_role('button',name='날짜 검색').click();expect(page.get_by_label('일기 날짜 검색')).to_be_in_viewport()
            page.locator('#studioHeaderMenuToggle').click();page.locator('#studioHeaderNav>.studio-adaptive-menu').get_by_role('button',name='날짜 검색').click();expect(page.get_by_label('일기 날짜 검색')).to_be_hidden()
            bar.get_by_role('button',name='내 프로필').click()
            mine=page.locator('#favbreadPage .journal-feed-rail');expect(mine.get_by_role('button',name='내 프로필')).to_have_attribute('aria-current','page')
            mine.get_by_role('button',name='메시지').click();expect(mine.get_by_role('button',name='메시지')).to_have_attribute('aria-current','page')
            mine.get_by_role('button',name='내 일기장').click();expect(page.locator('#studentJournalPage .journal-feed-rail').get_by_role('button',name='내 일기장')).to_have_attribute('aria-current','page')
            # 내 일기장 has no totals of people. They are in 내 프로필, by name.
            expect(page.locator('.journal-profile')).to_be_visible();expect(page.locator('.journal-profile').get_by_role('button')).to_have_count(0)
            page.locator('#studentJournalPage .journal-feed-rail').get_by_role('button',name='내 프로필').click()
            expect(page.locator('#favbreadBoard [role=tab]:visible')).to_have_text(['Followers','Following'])
            self.assertEqual(errors,[])

    def test_phone_menu_holds_the_seldom_used_buttons_and_finds_things(self):
        with self.shared_journal_people() as (studio,visit):
            page=visit('reader');errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.evaluate("config.gardenBrowsing=true")
            menu=page.locator('#studioHeaderNav>.studio-adaptive-menu');toggle=page.locator('#studioHeaderMenuToggle')
            def choose(name):toggle.click();menu.get_by_role('button',name=name,exact=True).click();expect(menu).to_be_hidden()
            page.evaluate("studioSevenBeatitudes.openPost('')");expect(page.locator('#sevenBeatitudesFeed .diary-feed-post')).to_have_count(1)
            expect(page.locator('#sevenBeatitudes .journal-find')).to_be_hidden()
            choose('날짜 검색');expect(page.get_by_label('일기 날짜 검색')).to_be_in_viewport()
            choose('날짜 검색');expect(page.get_by_label('일기 날짜 검색')).to_be_hidden()
            # 내 정보's six are in ☰, and its title says which one is open.
            page.locator('#studioBottomMenu [data-place=profile]').click();expect(page.locator('#profileMainMenu')).to_be_hidden()
            toggle.click();expect(menu.locator('[data-shortcut]')).to_have_text(['프로필','구매내역','수강내역','예약','메시지','설정','고객센터','홈 화면에 추가'])
            menu.locator('[data-shortcut=certificates]').click()
            expect(page.locator('#profile .profile-page-title')).to_have_attribute('data-pane-name','수강내역')
            expect(page.locator('footer #contactCenterOpen')).to_be_hidden()
            # The search knows Korean and English words, and passes anything longer to the learning search.
            toggle.click();ask=page.get_by_role('searchbox',name='메뉴와 내 학습 검색')
            expect(menu.locator('[aria-current=page]')).to_have_text('수강내역')
            ask.fill('영수증');expect(menu.locator('[data-shortcut]').first).to_be_hidden()
            menu.locator('.menu-found').get_by_role('button',name='구매내역',exact=True).click()
            expect(page.locator('#profile .profile-page-title')).to_have_attribute('data-pane-name','구매내역')
            toggle.click();ask.fill('river');menu.locator('.menu-found').get_by_role('button').last.click()
            expect(page.get_by_label('학습 검색어')).to_have_value('river');page.keyboard.press('Escape')
            # On a short phone ☰ stays inside the screen.
            page.set_viewport_size(dict(width=320,height=568));toggle.click();box=menu.bounding_box()
            self.assertGreaterEqual(box['x'],0);self.assertLessEqual(box['y']+box['height'],568)
            out=menu.get_by_role('button',name='로그아웃',exact=True);out.scroll_into_view_if_needed();expect(out).to_be_in_viewport(ratio=1)
            page.keyboard.press('Escape');page.set_viewport_size(dict(width=390,height=844))
            # What cares for the plant leads to where it is done.
            care=lambda key:(page.evaluate("studioFriends.openProfile()"),page.locator('#favbreadBoard [data-garden-care='+key+']').click())
            care('food');expect(page.locator('#teacherReaderPage')).to_be_visible()
            care('water');expect(page.locator('#reviewPathOverview')).to_be_in_viewport(timeout=9000)
            care('sun');expect(page.locator('#studentJournalPage [contenteditable=true]').first).to_be_visible()
            self.assertEqual(errors,[])

    def test_member_connects_the_app_from_the_profile(self):
        import os
        import time
        preview=os.environ.get('GARDEN_FEED_PREVIEW')
        with self.studio_server() as (studio,origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            self.enterContext(patch.object(studio.settings,'FAVBREAD_APP_LINK',True))
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,nickname,nickname_key) VALUES(?,?,?,?,?,?,?,?,?,?)',
                          ('linker','Kim Mina','linker@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION,'minabread','minabread'))
            client=studio.app.test_client()
            with client.session_transaction() as sess:sess.update(student_id='linker',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            page=browser.new_page(service_workers='block',viewport=dict(width=390,height=844));errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
            page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
            page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
            page.goto(origin+'/?page=profile&tab=personal',wait_until='domcontentloaded')
            card=page.locator('#appSettings');expect(card).to_be_visible(timeout=15000);expect(page.locator('#appConsent')).to_be_hidden()
            # The app opened the site: one press agrees, and the way back carries a code only that app can use.
            import hashlib
            secret='v'*43;challenge=hashlib.sha256(secret.encode()).hexdigest()
            page.goto(origin+'/?page=profile&app='+challenge,wait_until='domcontentloaded')
            ask=page.locator('#appConsent');expect(ask).to_be_visible(timeout=15000);expect(page.locator('#passHistoryCard')).to_be_hidden();expect(page.locator('#profileMainMenu')).to_be_hidden();self.assertNotIn(challenge,page.url)
            for width,height in [(320,740),(390,844),(844,390),(1366,900)]:
                page.set_viewport_size(dict(width=width,height=height));self.assertTrue(ask.evaluate('e=>e.scrollWidth<=e.clientWidth+1'),width)
                if preview:page.screenshot(path=f'{preview}/ask-{width}.png')
            ask.get_by_role('button',name='연동하기').click()
            back=ask.get_by_role('link',name='앱으로 돌아가기');expect(back).to_have_attribute('href',re.compile('^favbread://link'))
            if preview:page.set_viewport_size(dict(width=390,height=844));page.screenshot(path=preview+'/asked.png')
            code=back.get_attribute('href').split('code=')[1]
            made=studio.app.test_client().post('/api/app/v1/connect',json=dict(code=code,verifier=secret,device='Galaxy S26'),headers={'X-Booking-Request':'1'})
            self.assertEqual(made.status_code,200)
            ask.get_by_role('button',name='닫기').click();expect(ask).to_be_hidden();expect(page.locator('#profileMainMenu')).to_be_visible()
            page.goto(origin+'/?page=profile&tab=personal',wait_until='domcontentloaded');expect(card).to_contain_text('Galaxy S26',timeout=15000);expect(ask).to_be_hidden()
            card.get_by_role('button',name='Galaxy S26 연결 끊기').click();expect(card.locator('#appDevices button')).to_have_count(0)
            card.get_by_role('button',name='연결 코드 만들기').click()
            code=card.locator('#appCode strong');expect(code).to_have_text(re.compile(r'^[2-9A-Z]{4}-[2-9A-Z]{4}$'))
            made=studio.app.test_client().post('/api/app/v1/connect',json=dict(code=code.inner_text(),device='Galaxy S26'),headers={'X-Booking-Request':'1'})
            self.assertEqual(made.json['member']['name'],'minabread')
            page.evaluate("document.dispatchEvent(new Event('visibilitychange'))")
            expect(card.locator('#appDevices')).to_contain_text('Galaxy S26')
            for width,height in [(320,740),(390,844),(844,390),(1366,900)]:
                page.set_viewport_size(dict(width=width,height=height))
                self.assertTrue(card.evaluate('e=>e.scrollWidth<=e.clientWidth+1'),width)
                for item in card.locator('button:visible').all():self.assertGreaterEqual(item.bounding_box()['height'],43.5)
                if preview:card.scroll_into_view_if_needed();card.screenshot(path=f'{preview}/app-{width}.png')
            card.get_by_role('button',name='Galaxy S26 연결 끊기').click()
            expect(card).to_contain_text('Galaxy S26 연결을 끊었어요.');expect(card.locator('#appDevices button')).to_have_count(0)
            self.assertEqual(studio.app.test_client().get('/api/app/v1/me',headers={'Authorization':'Bearer '+made.json['key']}).status_code,401)
            self.assertEqual(errors,[])

    def test_garden_feed_is_open_and_each_member_chooses_who_sees_it(self):
        import os
        import time
        preview=os.environ.get('GARDEN_FEED_PREVIEW')
        day='2026-12-20'
        with self.studio_server(gardens=True) as (studio,origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            names=['Rose','Haneul','Minty','Tina','Dalbit','Slowan','Peach','Chloe','Lemon','Bomnal','Sunny','Bluebell','Nora','Olive','Plum','Quinn']
            with studio.db() as c:
                people=[('me','Mina'),*((f'grower{i}',name) for i,name in enumerate(names))]
                for key,name in people:
                    c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version,english_first_name,english_last_name) VALUES(?,?,?,?,?,?,?,?,?,?)',
                              (key,key,key+'@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION,name,'Kim'))
                    c.execute('INSERT INTO friend_profiles(owner,code,audience) VALUES(?,?,?)',
                              (key,format(people.index((key,name))+1,'016x'),'friends' if key=='me' else 'public'))
                    n=0 if key=='me' else [57,22,66,40,86,12,48,75][int(key[6:])%8]
                    c.executemany('INSERT INTO learning_garden(owner,day,activity,item_hash,created) VALUES(?,?,?,?,?)',
                                  [(key,day,'read',format(i,'064x'),time.time()) for i in range(n+({3:300,1:100,6:900}.get(int(key[6:])%8,0) if key!='me' else 200))])
                for key,_ in people:studio.studio_save(c,'teacher_level_history',key,{'level':'C2'})
                import json
                for key,look in (('grower0',dict(sky='sunset-5')),('grower1',dict(sky='rainbow-1')),('grower2',dict(sky='day-4')),('grower6',dict(sky='dawn-2'))):
                    c.execute('INSERT INTO garden_looks VALUES(?,?)',(key,json.dumps(look)))
                c.execute("UPDATE friend_profiles SET audience='members' WHERE owner='grower15'")
                from studio_diary_schema import ensure_diary_schema;ensure_diary_schema(c)
                day=studio.now().date().isoformat();writer='grower'+str(names.index('Minty'))
                for when,text,shared in ((day,'I watered my plants and read a poem.','public'),('2026-01-01','An older day.','public'),('2026-01-02','Only mine.',None)):
                    c.execute('INSERT INTO private_diary(owner,day,original,updated,completed_at) VALUES(?,?,?,?,?)',(writer,when,text,when,when))
                    if shared:c.execute('INSERT INTO diary_sharing VALUES(?,?,?,?)',(writer,when,shared,when))
            errors=[]
            def visit(key=None,teacher=False):
                page=browser.new_page(service_workers='block',viewport=dict(width=1366,height=900))
                page.on('pageerror',lambda e:errors.append(str(e)))
                if key or teacher:
                    client=studio.app.test_client()
                    with client.session_transaction() as sess:sess.update({'teacher':True} if teacher else dict(student_id=key,student_version=0,review_scope=False))
                    cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
                    page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.goto(origin+'/?page=neighbors',wait_until='domcontentloaded')
                expect(page.locator('.garden-post').first).to_be_visible(timeout=15000)
                return page
            def everything(page,count,named=True):
                for _ in range(8):
                    page.mouse.wheel(0,3000);page.wait_for_timeout(150)
                expect(page.locator('.garden-post')).to_have_count(count)
                expect(page.locator('.garden-feed-more')).to_be_hidden()
                self.assertEqual(len(set(page.locator('.garden-post-name').all_inner_texts())),count if named else 0)
            # A visitor without an account browses every public garden and nothing else.
            guest=visit()
            expect(guest.locator('#neighborsPage')).to_be_visible()
            if preview:guest.wait_for_timeout(800);guest.screenshot(path=preview+'/guest-1366.png')
            everything(guest,15,named=False)
            for name in ('Mina',*names):
                expect(guest.locator('#neighborsBoard')).not_to_contain_text(name)
            expect(guest.locator('.garden-post button')).to_have_count(0)
            expect(guest.locator('.garden-feed')).not_to_contain_text('받은 물')
            guest.locator('.garden-feed-own').get_by_role('button',name='로그인').click()
            expect(guest.locator('#authPage')).to_be_visible()
            self.assertIn('returnPage=neighbors',guest.url)
            # A member also sees gardens open to members, waters them and follows in place.
            me=visit('me')
            # Who sees the garden is in the menu of the member's own card, not on a line of its own.
            scope=me.locator('.garden-post').first.get_by_role('button',name='내 정원 메뉴')
            scope.click();expect(me.get_by_role('button',name='팔로워만',exact=True)).to_have_attribute('aria-pressed','true')
            if preview:me.wait_for_timeout(300);me.screenshot(path=preview+'/scope-menu.png')
            me.keyboard.press('Escape');expect(me.get_by_role('button',name='팔로워만',exact=True)).to_be_hidden()
            expect(me.locator('#neighborsBoard select')).to_have_count(0)
            for width,height in [(320,740),(390,844),(844,390),(1366,900)]:
                me.set_viewport_size(dict(width=width,height=height))
                self.assertTrue(me.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'))
                for item in me.locator('.garden-post,.garden-feed-own').all():
                    self.assertTrue(item.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                for item in me.locator('.garden-post').first.locator('button:visible').all():
                    self.assertGreaterEqual(item.bounding_box()['height'],43.5)
                centre=lambda e:(lambda b:(b['x']+b['width']/2,b['y']+b['height']/2))(e.bounding_box())
                # Every card appears whole once its own paintings are ready.
                expect(me.locator('.garden-scene.greenhouse-loading')).to_have_count(0)
                expect(me.locator('.garden-scene .garden-waiting')).to_have_count(0)
                for picture in me.locator('.garden-scene').all():
                    size=picture.bounding_box();self.assertAlmostEqual(size['width']/size['height'],1 if picture.locator('xpath=..').locator('.garden-line').count() else 1.3,delta=.02)
                columns=me.locator('.garden-post').evaluate_all('es=>new Set(es.map(e=>Math.round(e.getBoundingClientRect().left))).size')
                self.assertEqual(columns,1 if width<=560 else 2)
                self.assertAlmostEqual(centre(me.locator('.garden-post-name').first)[1],centre(scope)[1],delta=3)
                post=me.locator('.garden-post').nth(1);edges=post.bounding_box()
                self.assertLess(post.get_by_role('button',name='물주기',exact=True).bounding_box()['x']-edges['x'],10)
                manage=me.locator('.garden-post').nth(1).locator('[data-studio-more]')
                self.assertAlmostEqual(centre(manage)[0],centre(manage.locator('svg'))[0],delta=1)
                if preview:me.wait_for_timeout(500);me.screenshot(path=f'{preview}/member-{width}.png')
            everything(me,17)
            # The member's own garden leads the feed, without the actions meant for other people.
            first=me.locator('.garden-post').first
            expect(first).not_to_contain_text('내 Greenhouse');expect(first.locator('.garden-post-name')).to_contain_text('Mina')
            expect(first.locator('.garden-post-neighbor,.garden-post-send')).to_have_count(0)
            expect(first.get_by_role('button',name='물주기',exact=True)).to_be_enabled()
            if preview:me.screenshot(path=preview+'/feed-full.png',full_page=True)
            self.assertIn('sky-sunset-5',me.get_by_role('article',name='Rose의').locator('.garden-scene').evaluate('e=>getComputedStyle(e).backgroundImage'))
            expect(me.locator('.garden-feed')).to_contain_text('Quinn')
            box=me.get_by_role('article',name='Minty')
            box.get_by_role('button',name='물주기',exact=True).click()
            expect(me.locator('.garden-water-popup')).to_be_visible()
            if preview:me.wait_for_timeout(600);me.screenshot(path=preview+'/popup.png')
            me.locator('.garden-water-popup').get_by_role('button',name='닫기',exact=True).click()
            expect(me.locator('.garden-water-popup')).to_have_count(0)
            expect(box.get_by_role('button',name='물주기 완료')).to_be_disabled()
            expect(box.get_by_role('img',name='받은 물 1',exact=True)).to_have_text('1')
            expect(me.locator('#neighborsBoard [role=tab]')).to_have_count(0)
            # Comments open in the site's comments window.
            talk=me.get_by_role('dialog',name='댓글')
            box.get_by_role('button',name='댓글',exact=True).click()
            expect(talk).to_contain_text('아직 댓글이 없어요.')
            talk.get_by_label('댓글 남기기').fill('What a lovely Greenhouse! 정말 예뻐요.')
            talk.get_by_role('button',name='등록',exact=True).click()
            expect(talk.locator('.cmt-entry')).to_contain_text('정말 예뻐요.')
            expect(talk.get_by_label('댓글 남기기')).to_have_value('')
            talk.get_by_role('button',name='댓글 닫기').click()
            expect(box.get_by_role('button',name='댓글 1개')).to_have_attribute('aria-expanded','false')
            for width,height in [(320,740),(390,844),(844,390),(1366,900)]:
                me.set_viewport_size(dict(width=width,height=height))
                self.assertTrue(box.evaluate('e=>e.scrollWidth<=e.clientWidth+1'),width)
                for item in box.locator('button').all():self.assertGreaterEqual(item.bounding_box()['height'],43.5)
                if preview:box.scroll_into_view_if_needed();me.wait_for_timeout(400);me.screenshot(path=f'{preview}/comments-{width}.png')
            # The newest shared entry is one press away, and the way back is the reader's own page.
            # The garden comes first: one line up to its verb, and the rest only after a tap.
            expect(me.locator('.garden-line')).to_have_count(1)
            line=box.locator('.garden-line');expect(line).to_have_text('I watered my plants and read…')
            expect(box).not_to_contain_text('a poem');expect(me.locator('.garden-journal-link')).to_have_count(0)
            for width,height in [(320,740),(390,844),(844,390),(1366,900)]:
                me.set_viewport_size(dict(width=width,height=height))
                self.assertTrue(line.evaluate('e=>{const a=e.getBoundingClientRect(),b=e.parentNode.getBoundingClientRect();return a.left>=b.left&&a.right<=b.right&&a.bottom<e.parentNode.querySelector(".growing svg").getBoundingClientRect().top+b.height*.2}'),width)
                if preview:line.scroll_into_view_if_needed();me.wait_for_timeout(300);me.screenshot(path=f'{preview}/line-{width}.png')
            with studio.db() as c:c.execute('INSERT INTO diary_designs(owner,day,published_card) VALUES(?,?,?)',(writer,day,json.dumps(dict(layout='wildflower',font='serif',ratio='square',photo='fit'))))
            line.click()
            # The page opens as its writer decorated it, exactly as on Favbread.
            look="e=>{const s=getComputedStyle(e);return [s.backgroundImage,s.backgroundColor,s.fontFamily,s.fontSize,s.lineHeight,s.textAlign,s.color]}"
            written=box.locator('.garden-writing .journal-shared-text');words='.journal-pages-track>*'
            expect(line).to_have_attribute('aria-expanded','true');expect(written).to_have_text('I watered my plants and read a poem.')
            expect(written).to_have_attribute('data-journal-layout','wildflower');me.set_viewport_size(dict(width=390,height=844));decorated=[written.evaluate(look),written.locator(words).evaluate(look)];me.set_viewport_size(dict(width=1366,height=900));self.assertIn('url(',decorated[0][0])
            expect(box.locator('.garden-lines')).to_have_count(0)
            if preview:me.set_viewport_size(dict(width=390,height=844));box.scroll_into_view_if_needed();me.wait_for_timeout(300);me.screenshot(path=preview+'/open-390.png');me.set_viewport_size(dict(width=1366,height=900))
            box.get_by_role('button',name='Minty의 최근 일기 읽기').click()
            posts=me.locator('#sevenBeatitudesFeed .diary-feed-post')
            expect(posts).to_have_count(1)
            expect(posts).to_contain_text('I watered my plants and read a poem.')
            me.set_viewport_size(dict(width=390,height=844));self.assertEqual([posts.locator('.journal-shared-text').evaluate(look),posts.locator('.journal-shared-text '+words).evaluate(look)],decorated)
            if preview:me.wait_for_timeout(400);me.screenshot(path=preview+'/board-page.png')
            me.set_viewport_size(dict(width=1366,height=900))
            expect(me.get_by_role('button',name='전체 보기',exact=True)).to_be_hidden()
            me.get_by_role('button',name='전체 일기',exact=True).click()
            me.get_by_role('button',name='날짜 검색',exact=True).click();expect(me.get_by_label('일기 날짜 검색')).to_be_visible()
            me.evaluate("view('neighborsPage')")
            expect(box).to_be_visible()
            # A follow request, message and comment arrive in the bell panel and lead to their place.
            with studio.db() as c:
                ident=c.execute('SELECT id FROM garden_comments').fetchone()[0]
                now=time.time()
                c.execute("INSERT INTO member_follows VALUES('grower4','me','requested',?,0)",(now,))
                c.execute("INSERT INTO friend_pairs VALUES('grower5','me','grower5','inactive','thread-5',?)",(now-1,))
                c.execute("INSERT INTO member_follows VALUES('grower5','me','following',?,0)",(now-1,))
                c.execute("INSERT INTO friend_messages(thread,sender,body,created) VALUES('thread-5','grower5','Hello, Mina!',?)",(now-1,))
                c.execute("INSERT INTO garden_comments VALUES('reply','me','grower4','Your plants are growing so well.',?)",(now-2,))
                c.execute("INSERT INTO garden_water VALUES('me','2026-01-01','grower5')")
                c.execute("INSERT INTO garden_water VALUES('me','2026-01-02','grower6')")
            def notice(title):
                me.evaluate('refreshSiteNotices()')
                me.locator('#siteNoticeBell').click()
                row=me.locator('.site-notice-row').filter(has_text=title)
                expect(row).to_be_visible()
                if preview and title=='새 팔로우 요청':me.wait_for_timeout(300);me.screenshot(path=preview+'/notices.png')
                row.click()
            notice('새 팔로우 요청')
            expect(me.get_by_role('tab',name='Followers')).to_have_attribute('aria-selected','true')
            expect(me.locator('#favbreadPanel-followers')).to_contain_text('받은 요청')
            for width,height in [(320,740),(390,844),(844,390),(1366,900)]:
                me.set_viewport_size(dict(width=width,height=height))
                self.assertTrue(me.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'))
                for item in me.locator('#favbreadBoard button:visible').all():
                    self.assertGreaterEqual(item.bounding_box()['height'],43.5)
                if preview:me.wait_for_timeout(300);me.screenshot(path=f'{preview}/followers-{width}.png')
            notice('새 메시지')
            expect(me.locator('.friend-sheet .thread')).to_contain_text('Hello, Mina!')
            me.locator('.friend-sheet').get_by_role('button',name='닫기').click()
            # Emoji go in with one press, and one alone is large. The inbox keeps every conversation.
            me.evaluate("studioFriends.openChat('0000000000000007')")
            sheet=me.locator('.friend-sheet')
            sheet.locator('input').focus();sheet.get_by_role('button',name='하트',exact=True).click()
            expect(sheet.locator('input')).to_have_value('❤️')
            sheet.get_by_role('button',name='보내기').click()
            expect(sheet.locator('.bubble.emoji')).to_contain_text('❤️')
            if preview:me.wait_for_timeout(300);me.screenshot(path=preview+'/chat.png')
            sheet.get_by_role('button',name='닫기').click()
            me.get_by_role('tab',name='Messages').click()
            expect(me.locator('.talk-row')).to_contain_text('나: ❤️')
            if preview:me.screenshot(path=preview+'/inbox.png')
            # @ offers names, and the picked one becomes a link.
            me.evaluate("view('neighborsPage')")
            box.get_by_role('button',name='댓글 1개').click()
            field=talk.get_by_label('댓글 남기기')
            field.press_sequentially('Look, ')
            talk.get_by_role('button',name='회원 태그').click()
            field.press_sequentially('Dal')
            talk.get_by_role('button',name='@Dalbit').click()
            expect(field).to_have_value('Look, @Dalbit ')
            talk.get_by_role('button',name='등록',exact=True).click()
            expect(talk.locator('.cmt-entry .garden-tag')).to_have_text('@Dalbit')
            if preview:me.screenshot(path=preview+'/tag.png')
            talk.get_by_role('button',name='댓글 닫기').click()
            notice('내 Greenhouse에 새 댓글')
            expect(me.locator('.friend-sheet .cmt-entry')).to_contain_text('growing so well')
            total=me.locator('.friend-sheet').get_by_role('button',name='받은 물 2, 누가 줬는지 보기',exact=True)
            expect(total).to_have_text('2');expect(total.locator('.water-drop-filled')).to_be_visible()
            if preview:me.wait_for_timeout(400);me.screenshot(path=preview+'/visit.png')
            sheet.get_by_role('button',name='Dalbit 댓글 신고').click()
            sheet.get_by_label('신고 이유').select_option('abuse')
            if preview:me.wait_for_timeout(300);me.screenshot(path=preview+'/report.png')
            sheet.get_by_role('button',name='신고하기').click()
            expect(sheet).to_contain_text('신고가 접수되었어요.')
            me.locator('.friend-sheet').get_by_role('button',name='닫기').click()
            box.get_by_role('button',name='Minty 팔로우',exact=True).click()
            expect(box.get_by_role('button',name='Minty 팔로우 취소')).to_have_text('Following')
            # Nobody's follower count is on a Greenhouse.
            expect(me.locator('#neighborsBoard')).not_to_contain_text(re.compile('Followers|팔로워 \\d'))
            # The owner closing a garden while it is on screen stops the next action.
            with studio.db() as c:c.execute("UPDATE friend_profiles SET audience='private' WHERE owner='grower3'")
            closed=me.get_by_role('article',name='Tina')
            closed.get_by_role('button',name='물주기',exact=True).click()
            expect(closed.get_by_role('status')).to_contain_text('이 Greenhouse는 볼 수 없어요.')
            me.on('dialog',lambda d:d.accept())
            blocked=me.get_by_role('article',name='Slowan')
            blocked.get_by_role('button',name='Slowan 관리').click()
            blocked.get_by_role('button',name='차단').click()
            expect(blocked).to_have_count(0)
            # Opening one's own garden to everyone is one choice in the card's menu, and it takes effect at once.
            scope.click();me.get_by_role('button',name='전체 공개 (비회원 포함)',exact=True).click()
            expect(me.locator('#studioToast')).to_contain_text('공개 범위를 저장했어요.')
            # The member's own card: the audience as one icon, and decorating under it.
            me.evaluate("view('myLessons',false,{learningTab:'journey'})")
            card=me.locator('#learningGarden')
            expect(card.get_by_role('button',name='받은 물 2, 누가 줬는지 보기',exact=True)).to_have_text('2')
            expect(card.get_by_role('button',name='댓글 1개',exact=True)).to_be_visible()
            card.get_by_role('button',name='받은 물 2, 누가 줬는지 보기',exact=True).click()
            # Slowan was blocked above, so only the other name shows.
            expect(me.locator('.friend-sheet .person')).to_contain_text('Peach')
            expect(me.locator('.friend-sheet .person')).to_have_count(1)
            if preview:me.wait_for_timeout(300);me.screenshot(path=preview+'/waterers.png')
            me.locator('.friend-sheet').get_by_role('button',name='닫기').click()
            for width,height in [(320,740),(390,844),(1366,900)]:
                me.set_viewport_size(dict(width=width,height=height))
                edges=card.bounding_box()
                for part in card.locator('.garden-heading>*,.friend-strip>*').all():
                    if part.is_visible():
                        spot=part.bounding_box()
                        self.assertGreaterEqual(spot['x'],edges['x'],width)
                        self.assertLessEqual(spot['x']+spot['width'],edges['x']+edges['width'],width)
                if preview:me.wait_for_timeout(300);card.screenshot(path=f'{preview}/own-{width}.png')
            garden=me.locator('#learningGarden');card=garden.get_by_label('내 Greenhouse 공개 범위')
            expect(card).to_have_value('public',timeout=7000)
            dots=garden.get_by_role('button',name='Greenhouse 메뉴');panel=me.locator('#gardenDecorate')
            decorate=me.get_by_role('button',name='배경 · 화분',exact=True)
            # 배경 · 화분 is a line of the three-dot menu, not a button on the card.
            expect(decorate).to_be_hidden()
            for width,height in [(390,844),(320,740),(844,390),(1366,900)]:
                me.set_viewport_size(dict(width=width,height=height));dots.scroll_into_view_if_needed();dots.click();expect(decorate).to_be_visible()
                box=me.locator('.garden-heading .garden-menu-items').bounding_box()
                self.assertGreaterEqual(box['x'],0);self.assertLessEqual(box['x']+box['width'],width);self.assertGreaterEqual(decorate.bounding_box()['height'],43.5)
                if preview:me.screenshot(path=f'{preview}/menu-{width}.png')
                me.keyboard.press('Escape');expect(decorate).to_be_hidden()
            expect(panel).to_be_hidden();dots.click();decorate.click();expect(panel).to_be_visible();expect(decorate).to_be_hidden()
            panel.get_by_role('button',name='닫기').click();expect(panel).to_be_hidden()
            dots.click();decorate.click();expect(panel).to_be_visible()
            expect(panel.get_by_role('button',name='배경 내 글 따라',exact=True)).to_have_attribute('aria-pressed','true')
            art=lambda:garden.evaluate('e=>getComputedStyle(e).backgroundImage')
            # The card names neither the level nor a collection; the arrow alone opens every finished plant.
            expect(garden).not_to_contain_text('C2');expect(garden).not_to_contain_text('collection')
            every=garden.get_by_role('button',name='키운 식물 모두 보기');every.click()
            expect(me.locator('#gardenList .garden-specimen').first).to_be_visible()
            self.assertGreaterEqual(every.bounding_box()['height'],43.5);every.click()
            # Until a member chooses or shares a journal, the sky is the first soft gradient at any hour, on the card and in the feed.
            expect(garden).to_have_attribute('data-sky','soft')
            self.assertIn('rgb(188, 217, 237)',art());self.assertNotIn('greenhouse-sky',art())
            self.assertEqual(me.evaluate("[7,13,23].map(h=>greenhouseBackground(undefined,new Date(2026,5,21,h)).sky)"),['soft']*3)
            if preview:
                for width in (390,1366):
                    me.set_viewport_size(dict(width=width,height=900));me.wait_for_timeout(400);garden.screenshot(path=f'{preview}/default-{width}.png')
            by_day=panel.get_by_role('button',name='배경 낮 1',exact=True);by_day.click()
            expect(by_day).to_have_attribute('aria-pressed','true');self.assertIn('sky-day-1',art())
            choice=panel.get_by_role('button',name='배경 노을 5',exact=True);choice.click()
            expect(choice).to_have_attribute('aria-pressed','true')
            # One room, one background and one pot are chosen. Skies that change by themselves stand apart from single paintings.
            expect(panel.locator('[aria-pressed=true]')).to_have_count(3)
            self.assertEqual(panel.get_by_role('group',name='배경 · 자동').get_by_role('button').all_inner_texts(),['시간에 따라','오늘 날씨','내 글 따라'])
            self.assertEqual(panel.get_by_role('group',name='배경 · 직접 고르기').get_by_role('button').count(),21)
            expect(panel.get_by_role('link',name='MET Norway')).to_be_visible()
            # The stone room is the usual one; light oak is the other, saved like the rest and shown at once.
            rooms=panel.get_by_role('group',name='공간');self.assertEqual(rooms.get_by_role('button').all_inner_texts(),['밝은 돌','밝은 오크','짙은 오크'])
            self.assertIn('greenhouse-room-stone',garden.evaluate('e=>getComputedStyle(e).backgroundImage'))
            with me.expect_response('**/api/studio/garden'):rooms.get_by_role('button',name='공간 밝은 오크').click()
            self.assertIn('greenhouse-room-oak',garden.evaluate('e=>getComputedStyle(e).backgroundImage'))
            with me.expect_response('**/api/studio/garden'):rooms.get_by_role('button',name='공간 밝은 돌').click()
            # Another pot changes the growing plant alone, at once and without redrawing it.
            pots=panel.get_by_role('group',name='화분');self.assertEqual(pots.get_by_role('button').count(),12)
            expect(pots.get_by_role('button',name='화분 화이트')).to_have_attribute('aria-pressed','true')
            finished=me.locator('#greenhousePlants').inner_html()
            me.evaluate("()=>{window.crown=document.querySelector('#gardenArt .garden-crown,#gardenArt .garden-watering-pot')}")
            with me.expect_response('**/api/studio/garden'):pots.get_by_role('button',name='화분 도트').click()
            pot=lambda:me.locator('#gardenArt .garden-pot').first.inner_html()
            self.assertIn('greenhouse-pot-designs',pot());self.assertTrue(me.evaluate('window.crown.isConnected'))
            self.assertEqual(me.locator('#greenhousePlants').inner_html(),finished)
            expect(pots.get_by_role('button',name='화분 도트')).to_have_attribute('aria-pressed','true')
            self.assertIn('sky-sunset-5',art())
            for width,height in [(320,740),(390,844),(844,390),(1366,900)]:
                me.set_viewport_size(dict(width=width,height=height))
                self.assertTrue(me.evaluate('document.documentElement.scrollWidth<=document.documentElement.clientWidth+1'))
                # The menu's finger area reaches past its row on purpose; the controls themselves stay inside the card.
                self.assertTrue(garden.evaluate('''e=>{const r=e.getBoundingClientRect();return [...e.querySelectorAll('.garden-heading :is(button,summary,select)')].filter(b=>b.getClientRects().length)
                    .every(b=>{const q=b.getBoundingClientRect();return q.left>=r.left&&q.right<=r.right})}'''))
                for part in (garden.locator('.friend-strip'),panel):
                    self.assertTrue(part.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                sizes=panel.locator('button').evaluate_all('es=>es.map(e=>{const r=e.getBoundingClientRect();return Math.min(r.width,r.height)})')
                self.assertGreaterEqual(min(sizes),43.5)
                names=panel.locator('.garden-choice-name').evaluate_all('es=>es.every(e=>e.scrollWidth<=e.clientWidth+1)');self.assertTrue(names,width)
                if height>=700 and width<1040:
                    # The real Greenhouse stays in view beside the last choice.
                    panel.locator('.garden-choice').last.scroll_into_view_if_needed();me.wait_for_timeout(120)
                    pin=garden.locator('#gardenArt').bounding_box()
                    self.assertGreaterEqual(pin['y'],0,width);self.assertLessEqual(pin['y']+pin['height'],height)
                    if preview:me.screenshot(path=f'{preview}/pinned-{width}.png')
                if preview:me.wait_for_timeout(400);panel.screenshot(path=f'{preview}/pick-{width}.png')
                if preview:garden.screenshot(path=f'{preview}/card-{width}.png')
            # On a phone the first choice, a pot, starts right under the pinned card.
            me.set_viewport_size(dict(width=390,height=844));panel.get_by_role('button',name='닫기').evaluate('e=>e.click()')
            self.assertGreaterEqual(garden.bounding_box()['y'],0)
            dots.click();decorate.click();me.wait_for_timeout(150)
            card_box,first=garden.bounding_box(),pots.get_by_role('button').first.bounding_box()
            # The pot keeps its place on the bench while choices are open.
            foot=me.locator('#gardenArt .garden-pot').bounding_box();self.assertLess(foot['y']+foot['height'],card_box['y']+card_box['height']-8)
            self.assertGreaterEqual(first['y'],card_box['y']+card_box['height']);self.assertLess(first['y']+first['height'],844)
            # A failed save returns to the look that is still in effect.
            me.route('**/api/studio/garden',lambda route:route.abort())
            panel.get_by_role('button',name='배경 비',exact=True).click()
            expect(panel.get_by_role('button',name='배경 노을 5')).to_have_attribute('aria-pressed','true')
            pots.get_by_role('button',name='화분 세이지').evaluate('e=>e.click()')
            expect(pots.get_by_role('button',name='화분 도트')).to_have_attribute('aria-pressed','true')
            me.unroute('**/api/studio/garden')
            me.reload(wait_until='domcontentloaded')
            expect(garden).to_have_attribute('data-sky','sunset',timeout=9000)
            self.assertIn('sky-sunset-5',art())
            self.assertIn('greenhouse-pot-designs',pot())
            # 시간에 따라 is morning, afternoon or night by the clock, whatever the weather.
            # 오늘 날씨 is Seoul's sky on Seoul's date, on a device set to any other place too.
            abroad=browser.new_context(service_workers='block',timezone_id='America/New_York');there=abroad.new_page();abroad.add_cookies(me.context.cookies())
            there.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
            there.goto(origin,wait_until='domcontentloaded');there.wait_for_function("()=>!!window.studentJournal&&typeof greenhouseBackground==='function'")
            seoul="['2026-06-21T00:00:00Z','2026-06-21T14:00:00Z'].map(t=>greenhouseBackground('weather',new Date(t)))"
            self.assertEqual(there.evaluate(seoul),me.evaluate(seoul));self.assertEqual([v['sky'] for v in there.evaluate(seoul)],['day','night'])
            abroad.close()
            self.assertEqual(me.evaluate("[7,11,13,17,23].map(h=>greenhouseBackground('auto',new Date(2026,5,21,h)).sky)"),['dawn','dawn','day','day','night'])
            card.select_option('members');expect(me.locator('#studioToast')).to_contain_text('공개 범위를 저장했어요.')
            expect(card).to_have_value('members')
            card.select_option('public');expect(card).to_be_enabled()
            # Browsing others starts from the community menu; the picture itself carries no button for it.
            expect(garden.get_by_role('button',name='둘러보기')).to_have_count(0)
            select=garden.get_by_label('내 Greenhouse 공개 범위').bounding_box();self.assertLessEqual(select['y']+select['height'],garden.bounding_box()['y']+3)
            me.evaluate("view('neighborsPage')")
            expect(me.locator('.garden-post').first).to_be_visible()
            again=visit()
            # Fifteen again: Mina's garden joined as Tina's closed, and neither name reaches a visitor.
            everything(again,15,named=False)
            # The teacher browses the same public feed, without member actions.
            teacher=visit(teacher=True)
            expect(teacher.locator('.garden-feed-own')).to_be_empty()
            expect(teacher.locator('.garden-post button:not(.garden-post-comment,.garden-line):visible')).to_have_count(0)
            reported=teacher.locator('.garden-reports')
            expect(reported).to_contain_text('Your plants are growing so well.')
            if preview:teacher.wait_for_timeout(300);teacher.screenshot(path=preview+'/reports.png')
            reported.get_by_role('button',name='유지').click()
            expect(reported).to_be_hidden()
            everything(teacher,15,named=False)
            # Reading comments and removing one is all the teacher can do here.
            minty=teacher.get_by_role('article').filter(has=teacher.get_by_role('button',name='댓글 2개'))
            minty.get_by_role('button',name='댓글 2개').click()
            talk=teacher.get_by_role('dialog',name='댓글');expect(talk.locator('.cmt-entry')).to_have_count(2)
            expect(talk.get_by_label('댓글 남기기')).to_have_count(0)
            teacher.once('dialog',lambda d:d.accept())
            talk.get_by_role('button',name='Mina 댓글 삭제').first.click()
            expect(talk.locator('.cmt-entry')).to_have_count(1)
            if preview:teacher.wait_for_timeout(500);teacher.screenshot(path=preview+'/teacher.png')
            # The writer picks which line shows, and it is what everyone sees from then on.
            with studio.db() as c:
                c.execute('INSERT INTO private_diary(owner,day,original,updated,completed_at) VALUES(?,?,?,?,?)',('me',day,'I walked alone at night. I turned my phone off for the first time. Nobody knew where I was.',day,day))
                c.execute('INSERT INTO diary_sharing VALUES(?,?,?,?)',('me',day,'public',day))
            writer=visit('me');writer.set_viewport_size(dict(width=390,height=844));mine=writer.locator('.garden-post').first;line=mine.locator('.garden-line')
            expect(line).to_have_text('I turned my phone…');line.click()
            mine.get_by_text('보여줄 문장 고르기').click();mine.get_by_role('button',name='Nobody knew where I…').click()
            expect(line).to_have_text('Nobody knew where I…');expect(mine.locator('.garden-line-choice[aria-pressed=true]')).to_have_text('Nobody knew where I…')
            expect(mine.locator('.garden-lines')).to_have_attribute('open','')
            for width,height in [(320,740),(390,844)]:
                writer.set_viewport_size(dict(width=width,height=height))
                self.assertTrue(mine.evaluate('e=>e.scrollWidth<=e.clientWidth+1'),width)
                for item in mine.locator('button:visible').all():self.assertGreaterEqual(item.bounding_box()['height'],43.5)
            if preview:mine.screenshot(path=preview+'/choose-390.png')
            # A failed page keeps the gardens on screen and offers a retry.
            me.evaluate("rpc=>{window.realFetch=fetch;window.fetch=(...a)=>String(a[0]?.url||a[0]).includes('friends')?Promise.reject(new TypeError('offline')):realFetch(...a)}")
            me.locator('#neighborsNav').evaluate('e=>e.click()')
            retry=me.locator('.garden-feed-more')
            expect(retry).to_be_visible()
            me.evaluate('()=>{window.fetch=realFetch}')
            retry.click()
            expect(me.locator('.garden-post').first).to_be_visible()
            self.assertEqual(errors,[])

    def assert_editor_music_aligned(self,page):
        heading=page.locator('#studentJournalPage .journal-practice-heading')
        player=heading.locator('.journal-music > .journal-music-player')
        expect(player).to_have_count(1)
        if not player.locator('.journal-apple-toggle').count(): expect(player).to_be_visible()
        expect(page.get_by_text('음악 변경',exact=True)).to_have_count(0)
        if player.locator('.journal-apple-toggle').count():
            toggle=player.locator('.journal-apple-toggle')
            expect(toggle).to_be_visible()
            self.assertGreaterEqual(toggle.bounding_box()['height'],44)
            self.assertTrue(toggle.evaluate('el=>el.scrollWidth<=el.clientWidth+1 && el.scrollHeight<=el.clientHeight+1'))
            frame=player.locator('iframe')
            if toggle.get_attribute('aria-expanded')=='true':
                expect(frame).to_be_visible()
                row=heading.bounding_box()
                self.assertAlmostEqual(frame.bounding_box()['width'],row['width'],delta=2)
                self.assertLessEqual(frame.bounding_box()['height'],97)
                self.assertGreaterEqual(frame.bounding_box()['y'],toggle.bounding_box()['y']+44)
            elif frame.count():
                self.assertEqual(player.locator('.journal-apple-mini').evaluate('e=>[e.offsetWidth,e.offsetHeight].join()'),'44,44')
                self.assertAlmostEqual(player.locator('.journal-apple-mini').bounding_box()['y'],toggle.bounding_box()['y'],delta=2)
        else:
            expect(page.get_by_role('button',name='음악',exact=True)).to_have_count(0)
            play=player.locator('.journal-song').bounding_box()
            name=player.locator('.journal-song-title')
            self.assertTrue(name.evaluate("el=>getComputedStyle(el).textOverflow==='ellipsis' && getComputedStyle(el).whiteSpace==='nowrap' && el.scrollHeight<=el.clientHeight+1"))
            title=name.bounding_box()
            self.assertGreaterEqual(min(play['height'],play['width'],title['height']),44)
            self.assertLessEqual(play['x']+play['width'],title['x']+1)
        self.assertTrue(player.evaluate("""music=>{
            const row=music.closest('.journal-practice-heading'), box=(music.querySelector('.journal-apple-toggle')||music).getBoundingClientRect();
            const controls=row.querySelectorAll('textarea,.journal-format>summary,.journal-practice-toggle');
            const field=row.querySelector('textarea').getBoundingClientRect();
            const tools=row.querySelector('.journal-format>summary')?.getBoundingClientRect();
            if(field.width&&Math.abs(field.width-row.getBoundingClientRect().width)>1)return false;
            // The title owns its row. With room, tools, song and formatting share one line.
            // On a phone the song has its own line and starts at the left edge of the page.
            const whole=row.getBoundingClientRect(),strip=row.querySelector('.journal-media-tools').getBoundingClientRect(),wide=innerWidth>=600;
            const lead=music.querySelector('.journal-apple-mini')?.getBoundingClientRect()||box;
            if(tools?.width&&tools.top<field.bottom)return false;
            if(tools?.width&&strip.width&&(wide?Math.abs(box.top-tools.top)>1||box.right>tools.left+1||lead.left<strip.right-1||Math.abs(tools.right-whole.right)>1:box.top<tools.bottom))return false;
            const inset=!wide&&strip.width&&music.querySelector('.journal-song')?10:0;
            return (wide||(strip.width?Math.abs(lead.left+inset-whole.left)<=1:Math.abs(box.right-whole.right)<=1&&Math.abs(box.top-tools.top)<=1)) && box.left>=0 && box.left+inset>=whole.left-1 && box.right<=whole.right+1 &&
                box.height>=44 && row.scrollWidth<=row.clientWidth+1 &&
                [...controls].every(el=>{
                    const r=el.getBoundingClientRect();
                    return !r.width || r.right<=box.left+1 || r.left>=box.right-1 || r.bottom<=box.top;
                });
        }"""),page.viewport_size)

    def test_phone_footer_keeps_the_studio_name_on_one_line(self):
        shots=os.environ.get('FOOTER_SCREENSHOTS')
        labels=dict(상호명='블리스풀 스튜디오 (Blissful Studio)',사업자등록번호='000-00-00000',전화번호='010-0000-0000',대표자명='Sample Name',이메일='sample@example.org')
        labels['사업장 주소']='서울특별시 예시구 예시로 100, 예시빌딩 1층 101호'
        with self.studio_server() as (_,origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            for path in ('/','/?page=passes'):
                for width in (320,360,412,480,768,1280):
                    with self.subTest(path=path,width=width):
                        page=browser.new_page(viewport=dict(width=width,height=780),service_workers='block')
                        page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                        page.goto(origin+path,wait_until='load')
                        page.wait_for_timeout(300)
                        page.evaluate("""labels=>{const list=document.querySelector('#businessDetails');document.querySelector('#businessFooter').classList.remove('hidden');list.replaceChildren();
                            for(const [k,v] of Object.entries(labels)){const row=document.createElement('div'),a=document.createElement('dt'),b=document.createElement('dd');row.dataset.field=k;a.textContent=k;b.textContent=v;row.append(a,b);list.append(row)}}""",labels)
                        row=page.locator('#businessDetails [data-field="상호명"]')
                        self.assertLess(row.evaluate('e=>e.offsetHeight/parseFloat(getComputedStyle(e).lineHeight)'),1.5)
                        self.assertTrue(page.locator('#businessDetails').evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                        if shots:
                            page.locator('#businessFooter').scroll_into_view_if_needed()
                            Path(shots).mkdir(exist_ok=True)
                            page.locator('#businessFooter').screenshot(path=str(Path(shots)/f'{len(path)}-{width}.png'))
                        page.close()

    def test_compact_select_menu_replaces_the_device_picker(self):
        import time
        shots=os.environ.get('SELECT_MENU_SCREENSHOTS')
        inside="""e=>{const r=e.getBoundingClientRect();return r.left>=0&&r.top>=0&&r.right<=innerWidth+1&&r.bottom<=innerHeight+1&&e.scrollWidth<=e.clientWidth+1}"""
        with self.studio_server() as (studio,origin), sync_playwright() as pw, pw.chromium.launch() as browser:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('writer','Student','writer@example.org','','unused',time.time(),1,studio.POLICY_VERSION))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='writer',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            for name,width,height,touch,zoom in (('phone',360,772,True,''),('landscape',740,360,True,''),('large-text',360,772,True,'200%'),('desktop',1280,800,False,'')):
                with self.subTest(name), browser.new_context(service_workers='block',has_touch=touch,is_mobile=touch,viewport=dict(width=width,height=height)) as context:
                    context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                    page=context.new_page()
                    errors=[]
                    page.on('pageerror',lambda e:errors.append(str(e)))
                    page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                    page.goto(origin,wait_until='domcontentloaded')
                    page.wait_for_function("()=>!!window.studentJournal && qaIdentity()==='student:writer'")
                    published=[]
                    def diary(route):
                        body=route.request.post_data_json if route.request.method=='POST' else {}
                        if body.get('action')=='publish':
                            published.append(body)
                        route.fulfill(json=dict(today='2026-12-18',ai_enabled=False,display_name='Student',items=[dict(
                            day='2026-12-18',original='I will give it to someone special.',topic_title='Morning',visibility='private',corrected='')]))
                    page.route('**/api/student/diary',diary)
                    page.locator('#studentNav, #studioBottomMenu [data-place=learning]').filter(visible=True).first.click()
                    page.locator('#todayBlessingOpen').click()
                    scope=page.locator('select[aria-label="공개 범위"]')
                    expect(scope).to_be_visible()
                    # The page is uncovered once its lists stand still.
                    page.wait_for_function("!document.documentElement.matches('[data-loading],[data-switching]')")
                    if zoom:
                        page.evaluate("z=>document.documentElement.style.setProperty('font-size',z,'important')",zoom)
                    scope.evaluate("e=>{e.scrollIntoView({block:'center'});window.changes=[];e.addEventListener('change',()=>changes.push(e.value))}")
                    press=lambda target: target.tap() if touch else target.click()
                    menu=page.locator('#studioSelectMenu')
                    before=scope.bounding_box()
                    press(scope)
                    expect(menu).to_be_visible()
                    options=menu.get_by_role('option')
                    expect(options).to_have_text(['나만 보기','회원만 공개','전체 공개'])
                    expect(menu.get_by_role('option',selected=True)).to_have_text('나만 보기')
                    expect(options.first).to_have_css('background-color','rgb(238, 232, 245)')
                    expect(options.first.locator('.select-menu-check')).to_be_visible()
                    expect(options.nth(1).locator('.select-menu-check')).to_be_hidden()
                    self.assertTrue(menu.evaluate(inside))
                    self.assertEqual(scope.bounding_box(),before)
                    box=menu.bounding_box()
                    self.assertTrue(all(h>=44 for h in options.evaluate_all('els=>els.map(e=>e.offsetHeight)')))
                    if name in ('phone','desktop'):
                        self.assertLessEqual(box['y']+box['height'],before['y'])
                        self.assertLess(box['width'],260)
                    if shots:
                        Path(shots).mkdir(exist_ok=True,parents=True)
                        page.screenshot(path=str(Path(shots)/(name+'.png')))
                    press(options.nth(1))
                    expect(menu).to_have_count(0)
                    expect(scope).to_have_value('member_only')
                    self.assertEqual(page.evaluate('changes'),['member_only'])
                    # Choosing an audience must not publish by itself.
                    expect(page.get_by_role('button',name='게시하기',exact=True)).to_be_visible()
                    self.assertEqual(published,[])
                    # Tapping again, tapping outside and Escape all keep the value.
                    scope.evaluate("e=>e.scrollIntoView({block:'center'})")
                    press(scope);expect(menu).to_be_visible()
                    press(scope);expect(menu).to_have_count(0)
                    press(scope);expect(menu).to_be_visible()
                    page.evaluate("document.body.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true}))")
                    expect(menu).to_have_count(0)
                    scope.focus()
                    page.keyboard.press('Space');expect(menu).to_be_visible()
                    page.keyboard.press('ArrowDown')
                    page.keyboard.press('Escape');expect(menu).to_have_count(0)
                    expect(scope).to_be_focused()
                    expect(scope).to_have_value('member_only')
                    page.keyboard.press('ArrowDown');expect(menu).to_be_visible()
                    page.keyboard.press('ArrowDown');page.keyboard.press('Enter')
                    expect(scope).to_have_value('public')
                    self.assertEqual(page.evaluate('changes'),['member_only','public'])
                    self.assertEqual(published,[])
                    # The font menu must keep the text selected in the editor.
                    tools=page.locator('.journal-format')
                    if not tools.evaluate('e=>e.open'):
                        press(tools.locator(':scope>summary'))
                    font=page.locator('.diary-rich-toolbar select[aria-label="글꼴"]')
                    expect(font).to_be_visible()
                    page.locator('.diary-rich-editor').first.evaluate("e=>{e.focus();const r=document.createRange();r.selectNodeContents(e);const s=getSelection();s.removeAllRanges();s.addRange(r)}")
                    font.evaluate("e=>e.scrollIntoView({block:'center'})")
                    press(font);expect(menu).to_be_visible()
                    self.assertTrue(tools.evaluate('e=>e.open'))
                    self.assertTrue(menu.evaluate(inside))
                    press(menu.get_by_role('option',name='Arial',exact=True))
                    expect(page.locator('.diary-rich-editor').first.locator('[face="Arial"],[style*="Arial"]')).not_to_have_count(0)
                    # Long, grouped and disabled choices inside a modal dialog.
                    page.evaluate("""()=>{const d=document.createElement('dialog');d.id='menuDialog';d.innerHTML='<label>수강권<select id="menuLong"><option disabled>선택</option><optgroup label="50분"></optgroup></select></label>';
                        const g=d.querySelector('optgroup');for(let i=1;i<=40;i++)g.append(new Option('수강권 '+i,i));document.body.append(d);d.showModal();d.querySelector('select').value='30'}""")
                    long=page.locator('#menuLong')
                    press(long);expect(menu).to_be_visible()
                    self.assertTrue(menu.evaluate(inside))
                    expect(menu.get_by_role('option',selected=True)).to_be_in_viewport()
                    expect(menu.get_by_role('option',name='선택',exact=True)).to_have_attribute('aria-disabled','true')
                    if shots:
                        page.screenshot(path=str(Path(shots)/(name+'-long.png')))
                    press(menu.get_by_role('option',name='수강권 31',exact=True))
                    expect(long).to_have_value('31')
                    press(long);expect(menu).to_be_visible()
                    page.keyboard.press('Escape');expect(menu).to_have_count(0)
                    self.assertTrue(page.locator('#menuDialog').evaluate('e=>e.open'))
                    # A replaced list or a removed control closes its menu.
                    press(long);expect(menu).to_be_visible()
                    long.evaluate("e=>e.replaceChildren(new Option('새 목록','x'))")
                    expect(menu).to_have_count(0)
                    self.assertEqual(errors,[])

    def test_journal_title_keeps_full_width_with_topic_and_long_music(self):
        import time
        topic='When unexpected chaos strikes your day, what is your reaction? It is reasonable to feel frustrated but it does not have to ruin your day. How do you choose gratefulness in times of hardship?'
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('writer','Student','writer@example.org','','unused',time.time(),1,studio.POLICY_VERSION))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='writer',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True) as browser:
                page=browser.new_page(service_workers='block',viewport=dict(width=390,height=844))
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.route('**/api/student/diary',lambda r:r.fulfill(json=dict(
                    today='2026-12-18',ai_enabled=False,items=[dict(day='2026-12-18',original='I will give it to someone special.',
                    corrected='I will give it to someone special.',design=dict(track='usuan1600054'),visibility='private')])))
                page.route('**/api/student/diary/topic?*',lambda r:r.fulfill(json=dict(topic=dict(topic=topic,hint='뜻밖의 일이 생긴 날',example='I took a deep breath.',image_url='/blissful-bookmark-icon.png',image_position=0))))
                page.goto(origin,wait_until='domcontentloaded')
                page.wait_for_function("()=>!!window.studentJournal && qaIdentity()==='student:writer'")
                page.locator('#studentNav, #studioBottomMenu [data-place=learning]').filter(visible=True).first.click()
                page.locator('#todayBlessingOpen').click()
                title=page.get_by_role('textbox',name='Title (Topic)')
                prompt=page.locator('.journal-prompt')
                expect(prompt).to_be_visible()
                expect(title).to_have_value('')
                expect(title).to_have_attribute('placeholder','Title')
                for music in ('Last Christmas','A very long song title that cannot fit beside the formatting control '*3):
                    if not page.locator('.diary-rich-toolbar').is_visible():
                        page.locator('.journal-format>summary').click()
                    page.locator('.journal-song-title').evaluate('(e,t)=>e.textContent=t',music)
                    for scale in ('100%','200%'):
                        page.evaluate("s=>document.documentElement.style.setProperty('font-size',s,'important')",scale)
                        for w,h in ((320,740),(360,780),(390,844),(844,390),(1366,900)):
                            page.set_viewport_size(dict(width=w,height=h))
                            self.assert_editor_music_aligned(page)
                            problems=page.evaluate("""()=>{
                                const root=document.querySelector('#studentJournalPage'),box=e=>e.getBoundingClientRect(),bad=[];
                                const row=box(root.querySelector('.journal-practice-heading'));
                                const editor=box(root.querySelector('.diary-rich-wrap'));
                                if(Math.abs(editor.width-row.width)>1)bad.push('editor '+editor.width+'/'+row.width);
                                const p=root.querySelector('.journal-prompt'),lines=box(p).height/parseFloat(getComputedStyle(p).lineHeight);
                                if(lines>3.05)bad.push('topic lines '+lines);
                                const tabs=[...root.querySelectorAll('.diary-writing-heading>.journal-switch>button')].map(box);
                                if(tabs.length!==3||!tabs[0].width)bad.push('tabs missing');
                                const rows=[...root.querySelectorAll('.rich-tools-row')],bar=root.querySelector('.rich-tools');
                                if(rows.length!==2||box(bar).height>116)bad.push('toolbar height '+box(bar).height);
                                if(innerWidth>=390&&innerWidth<1000&&getComputedStyle(document.documentElement).fontSize==='16px'&&rows.some(row=>row.scrollWidth>row.clientWidth+1))bad.push('toolbar hidden off screen');
                                if(innerWidth>1000&&getComputedStyle(document.documentElement).fontSize==='16px'&&Math.abs(box(rows[0]).top-box(rows[1]).top)>1)bad.push('desktop toolbar rows');
                                // Short landscape screens fold the tools away until they are opened.
                                if(box(bar).height)for(const el of bar.querySelectorAll('.rich-tools-row>:is(button,select),.rich-tools-row>details>summary')){
                                  const r=box(el);
                                  if(r.width<43.5||r.height<43.5||parseFloat(getComputedStyle(el).borderTopWidth))bad.push('tool '+(el.ariaLabel||el.tagName)+' '+r.width+'x'+r.height);
                                }
                                const icon=getComputedStyle(bar.querySelector('[data-study-icon=undo]'),'::before');
                                if(box(bar).height&&(parseFloat(icon.width)>20.5||parseFloat(icon.height)>20.5))bad.push('undo icon '+icon.width+'x'+icon.height);
                                const tools=[...root.querySelectorAll('.journal-media-tools .journal-media-action,.journal-practice-heading>.journal-format>summary')].filter(e=>e.getClientRects().length).map(box);
                                if(tools.length<5||tools.some(t=>Math.abs(t.top-tools[0].top)>1||Math.abs(t.height-44)>1))bad.push('journal tool row '+tools.map(t=>t.top+':'+t.height));
                                const strip=root.querySelector('.journal-media-tools');
                                if(innerWidth>=360&&getComputedStyle(document.documentElement).fontSize==='16px'&&strip.scrollWidth>strip.clientWidth+1)bad.push('journal tools cut '+strip.scrollWidth+'/'+strip.clientWidth);
                                const topicCard=box(root.querySelector('.diary-topic-box'));
                                // Wide screens keep the topic beside the paper. Narrow ones put it first.
                                if(topicCard.top<box(root.querySelector('.diary-date-row')).bottom||(innerWidth>=1040?topicCard.left<row.right+20:topicCard.bottom>tools[0].top))bad.push('topic order');
                                const shadowing=root.querySelector('.journal-practice-toggle');
                                if(innerWidth<=480&&shadowing.getClientRects().length&&Math.abs(box(shadowing).right-box(root.querySelector('.diary-rich-wrap')).right)>2)bad.push('shadowing edge '+box(shadowing).right);
                                if(tabs.some(t=>Math.abs(t.width-tabs[0].width)>1||Math.abs(t.height-tabs[0].height)>1||Math.abs(t.top-tabs[0].top)>1))bad.push('tab sizes');
                                if(Math.abs((tabs[1].left-tabs[0].right)-(tabs[2].left-tabs[1].right))>1)bad.push('tab gaps');
                                if([...root.querySelectorAll('.diary-writing-heading>.journal-switch>button')].some(e=>e.scrollWidth>e.clientWidth+1))bad.push('tab clipped');
                                for(const part of root.querySelectorAll('.diary-topic-box,.journal-practice-heading,.journal-practice-workspace'))if(part.scrollWidth>part.clientWidth+1)bad.push('overflow '+part.className);
                                return bad;
                            }""")
                            self.assertEqual(problems,[],(music[:12],scale,w))
                page.evaluate("document.documentElement.style.removeProperty('font-size')")
                page.locator('.diary-topic-box summary').click()
                self.assertTrue(prompt.evaluate('e=>e.scrollHeight<=e.clientHeight+1'))
                self.assertTrue(page.locator('.journal-topic-heading img').evaluate("e=>e.complete&&e.naturalWidth>0&&new URL(e.src).pathname==='/blissful-bookmark-icon.png'&&e.offsetWidth===26"))
                photo=page.locator('.journal-topic-detail img')
                self.assertTrue(photo.evaluate("""e=>{const a=e.getBoundingClientRect(),b=e.parentElement.getBoundingClientRect();
                    return Math.abs(a.right-b.right)<=1 && parseFloat(getComputedStyle(e).borderRadius)>=12}"""))
                editor=page.get_by_role('textbox',name='영어 일기')
                editor.press('ControlOrMeta+A')
                # The dictionary starts with the selected words and follows the language typed.
                page.locator('.journal-media-tools').get_by_role('button',name='사전',exact=True).click()
                lookup=page.get_by_role('searchbox',name='사전 검색어')
                expect(lookup).to_have_value('I will give it to someone special.')
                popup=page.locator('.studio-dictionary')
                expect(popup.get_by_role('link',name='영한사전')).to_be_visible()
                lookup.fill('감사')
                popup.get_by_role('button',name='찾기',exact=True).click()
                expect(popup.get_by_role('link',name='한영사전')).to_have_attribute(
                    'href','https://en.dict.naver.com/#/search?query=%EA%B0%90%EC%82%AC')
                popup.get_by_role('button',name='사전 닫기',exact=True).click()
                expect(popup).to_have_count(0)
                editor.press('ControlOrMeta+A')
                # Stay in one column, so the button does not move out of view with the topic.
                page.set_viewport_size(dict(width=390,height=844))
                page.get_by_role('button',name='글자색',exact=True).click()
                page.set_viewport_size(dict(width=320,height=740))
                self.assertTrue(page.locator('.rich-color-panel:popover-open').evaluate('e=>{const r=e.getBoundingClientRect();return r.left>=0&&r.right<=document.documentElement.clientWidth+1}'))
                page.get_by_role('button',name='글자색 파랑',exact=True).click()
                self.assertIn('#33559b',editor.evaluate('e=>e.innerHTML').replace('rgb(51, 85, 155)','#33559b'))
                page.get_by_role('button',name='스티커',exact=True).click()
                page.get_by_role('button',name='글자',exact=True).click()
                page.get_by_role('button',name='Good day',exact=True).click()
                sticker=editor.locator('[data-journal-sticker=word-goodday]')
                expect(sticker).to_be_visible()
                self.assertIn('data:image/svg+xml',sticker.evaluate("e=>getComputedStyle(e,'::before').backgroundImage"))
                expect(page.locator('.journal-media-overlay')).to_be_visible()
                page.get_by_role('button',name='선택 항목 삭제',exact=True).click()
                editor.fill('')
                self.assertIn('Write your thoughts here',editor.evaluate("e=>getComputedStyle(e,'::before').content"))

    def test_journal_papers_fill_the_card(self):
        import time
        papers=['wildflower','eucalyptus','sunset','night','ringnote','airmail','news','craft','lined','grid','dotted','pool','sea','aurora','snow','cherry','track']
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('writer','Student','writer@example.org','','unused',time.time(),1,studio.POLICY_VERSION))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='writer',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True) as browser:
                page=browser.new_page(service_workers='block',viewport=dict(width=1366,height=900))
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                items=[]
                # Formatted writing with stickers placed down the page, some across a page edge.
                text=lambda i:'I walked by the river. '*(80 if i%2 else 2)
                rich=lambda i:'<div><b>I walked</b>'+text(i)[8:]+'</div>'+(''.join('<span data-journal-sticker="bear" data-journal-placement="800,%d,160,0,1000,1"></span>'%y for y in range(0,1001,100)) if i%2 else '')
                page.route('**/api/student/diary',lambda r:r.fulfill(json=dict(today='2026-12-18',ai_enabled=False,items=items)))
                page.route('**/api/student/diary/topic?*',lambda r:r.fulfill(json=dict(topic=None)))
                for start in (0,6,12):
                    items[:]=[dict(day='2026-12-%02d'%(18-i),original=text(i),corrected='',topic_title=name,rich=[rich(i),''],
                                   design=dict(layout=name),visibility='private') for i,name in enumerate(papers[start:start+6])]
                    page.goto(origin,wait_until='domcontentloaded')
                    page.wait_for_function("()=>!!window.studentJournal && qaIdentity()==='student:writer'")
                    page.evaluate("view('studentJournalPage')")
                    page.get_by_role('button',name='내 일기장').first.click()
                    expect(page.locator('.journal-row')).to_have_count(len(items))
                    # Cards open first. Turning the pages reaches the whole entry, so no card has a full-screen button.
                    expect(page.locator('#studentJournalPage .journal-modes [data-mode=gallery]')).to_have_attribute('aria-pressed','true')
                    expect(page.locator('.journal-row').get_by_role('button',name='전체보기')).to_have_count(0)
                    for gallery in (False,True):
                        page.set_viewport_size(dict(width=1366,height=900))
                        page.locator('#studentJournalPage .journal-modes [data-mode=%s]'%('gallery' if gallery else 'list')).evaluate('e=>e.click()')
                        for width in (320,390,1366):
                            page.set_viewport_size(dict(width=width,height=900))
                            page.wait_for_timeout(100)
                            found=page.locator('.journal-row').evaluate_all("""rows=>rows.map(row=>{
                                const paper=row.querySelector('.journal-original'),box=paper.getBoundingClientRect(),css=getComputedStyle(paper),range=document.createRange();
                                const words=document.createTreeWalker(paper,NodeFilter.SHOW_TEXT);range.selectNodeContents(words.nextNode());const text=range.getClientRects()[0],line=parseFloat(css.lineHeight);
                                const view=paper.querySelector('.journal-pages'),frame=paper.dataset.journalLayout,long=row.innerText.length>400;
                                const line2=parseFloat(getComputedStyle(view.firstElementChild).lineHeight),tall=view.firstElementChild.scrollHeight>line2*30+2;
                                return [frame,Math.abs(box.width-row.clientWidth)<=3,text.left-box.left>=14,
                                    paper.classList.contains('journal-folded')===tall&&(long||!tall)&&(tall||view.clientHeight>=view.firstElementChild.scrollHeight-1)]})""")
                            self.assertEqual(found,[[x['design']['layout'],True,True,True] for x in items],width)
                            self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'),0)

    def test_journal_lists_shared_prompt_and_folded_apple_player(self):
        import re, time
        topic='When an unexpected chaos strikes your day, what is your reaction? How do you choose gratefulness in times of hardship?'
        long_text='Woke up late this morning. Lately I have been feeling more tired than usual. '*40
        apple="""<body style="margin:0;background:#f5f5f8;height:175px"><button onclick="this.textContent=this.textContent==='Pause'?'Play':'Pause'"
            style="position:absolute;left:14px;top:123px;width:136px;height:34px;text-align:left">Play</button></body>"""
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('writer','Student','writer@example.org','','unused',time.time(),1,studio.POLICY_VERSION))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='writer',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True) as browser:
                page=browser.new_page(service_workers='block',viewport=dict(width=390,height=844))
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.route('https://embed.music.apple.com/**',lambda r:r.fulfill(content_type='text/html',body=apple))
                items=[dict(day='2026-12-18',original=long_text,corrected='',topic_title=topic,design=dict(track='apple:12345678'),visibility='private'),
                       dict(day='2026-12-17',original='Short.',corrected='',design={},visibility='private')]
                page.route('**/api/student/diary',lambda r:r.fulfill(json=dict(today='2026-12-18',ai_enabled=False,items=items)))
                page.route('**/api/student/diary/topic?*',lambda r:r.fulfill(json=dict(topic=None)))
                shared=(lambda r:r.fulfill(json=dict(
                    topic=dict(topic=topic,hint='행복은 만들어 내는 거라는 말에 동의하시나요?',example='My best way to stay grateful is reminding myself.',image_url='',image_position=-1),
                    items=[dict(post_key=str(i),display_name='Student',day='2026-12-18',topic_title=t,original=x,corrected=x,shared_text=x,
                                visibility='member_only',can_delete=False,comments=[],uses_topic=t==topic,**(dict(journal_rich=['<b>'+x[:40]+'</b>'+x[40:],'']) if rich else {}))
                           for i,(t,x,rich) in enumerate([(topic,long_text,False),('Short','Hello.',False),(topic,long_text,True)])],has_more=False)))
                page.route('**/api/diary/community?*',shared)
                page.goto(origin,wait_until='domcontentloaded')
                page.wait_for_function("()=>!!window.studentJournal && qaIdentity()==='student:writer'")
                page.locator('#studentNav, #studioBottomMenu [data-place=learning]').filter(visible=True).first.click()
                page.locator('#todayBlessingOpen').evaluate('e=>e.click()')
                page.set_viewport_size(dict(width=360,height=780))
                toggle=page.locator('.journal-apple-toggle')
                frame=page.locator('.journal-practice-heading iframe')
                inside=page.frame_locator('.journal-practice-heading iframe')
                expect(toggle).to_have_attribute('aria-expanded','false')
                expect(frame).to_have_count(0)
                toggle.click()
                expect(inside.get_by_role('button',name='Play')).to_be_attached()
                frame.scroll_into_view_if_needed()
                area=frame.bounding_box()
                page.mouse.click(area['x']+30*area['height']/175,area['y']+140*area['height']/175)
                expect(inside.get_by_role('button',name='Pause')).to_be_attached()
                toggle.click()
                expect(toggle).to_have_attribute('aria-expanded','false')
                # Folded, Apple's own button still answers and nothing is reloaded.
                mini=page.locator('.journal-apple-mini')
                expect(mini).to_be_visible()
                box=mini.bounding_box()
                page.mouse.click(box['x']+box['width']/2,box['y']+box['height']/2)
                expect(inside.get_by_role('button',name='Play')).to_have_count(1)
                page.mouse.click(box['x']+box['width']/2,box['y']+box['height']/2)
                toggle.click()
                expect(inside.get_by_role('button',name='Pause')).to_be_attached()
                toggle.click()
                # Leaving this journal removes the frame, so the song stops.
                page.locator('.blessing-subnav button').nth(1).evaluate('e=>e.click()')
                expect(page.locator('#studentJournalPage iframe')).to_have_count(0)
                row=page.locator('.journal-row').first
                expect(row).to_be_visible()
                titles="n=>n.map(e=>[getComputedStyle(e).color,getComputedStyle(e,'::before').backgroundImage.includes('/blissful-bookmark-icon.png')])"
                topic_title,own_title=['rgb(53, 88, 46)',True],['rgb(53, 88, 46)',False]
                self.assertEqual(page.locator('.journal-row .journal-entry-topic').evaluate_all(titles),[topic_title,own_title])
                measure="""root=>{const title=root.querySelector('.journal-entry-topic,.diary-feed-caption h3'),text=root.querySelector('.journal-preview,.journal-shared-text');
                    const lines=e=>Math.round(e.clientHeight/parseFloat(getComputedStyle(e).lineHeight));return [lines(title),lines(text)]}"""
                lines="e=>{const t=e.querySelector('.journal-pages');return Math.floor(t.clientHeight/parseFloat(getComputedStyle(t).lineHeight)+.1)}"
                for w in (320,360,1366):
                    page.set_viewport_size(dict(width=w,height=780))
                    page.wait_for_timeout(100)
                    self.assertEqual(row.evaluate(lines),20,w)
                page.set_viewport_size(dict(width=360,height=780))
                # Longer writing unfolds in place in both views; only the heading opens the entry.
                short=page.locator('.journal-row').nth(1)
                expect(short.locator('.journal-unfold')).to_be_hidden()
                self.assertIn('더 보기',row.locator('.journal-unfold').evaluate("e=>getComputedStyle(e,'::before').content"))
                row.locator('.journal-pages').click()
                self.assertGreater(row.evaluate(lines),30)
                row.get_by_role('button',name='접기',exact=True).click()
                self.assertEqual(row.evaluate(lines),20)
                row.get_by_role('button',name='펼치기',exact=True).click()
                self.assertGreater(row.evaluate(lines),30)
                expect(page.get_by_role('textbox',name='영어 일기')).to_have_count(0)
                row.locator('.journal-card-heading').click()
                expect(page.get_by_role('textbox',name='영어 일기')).to_contain_text(long_text.strip()[-40:])
                toggle.click()
                expect(frame).to_have_count(1)
                page.evaluate(OPEN_SHARED_JOURNAL)
                expect(page.locator('#studentJournalPage iframe')).to_have_count(0)
                post=page.locator('.diary-feed-post').first
                expect(post).to_be_visible()
                for w in (320,360,1366):
                    page.set_viewport_size(dict(width=w,height=780))
                    page.wait_for_timeout(100)
                    self.assertEqual(post.evaluate(lines),20,w)
                page.set_viewport_size(dict(width=360,height=780))
                # The studio still reads the whole board, with the topic of the day above it.
                staff=studio.app.test_client()
                with staff.session_transaction() as session:session.update(teacher=True,review_scope=False)
                cookie=staff.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
                board=browser.new_page(service_workers='block',viewport=dict(width=360,height=780))
                board.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                board.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                board.route('**/api/diary/community?*',shared)
                board.goto(origin+'/?page=seven-days-beatitudes',wait_until='domcontentloaded')
                expect(board.locator('.diary-feed-post')).to_have_count(3)
                prompt=board.locator('#sevenBeatitudesTopic')
                expect(prompt).not_to_contain_text("Today's Blessing")
                self.assertTrue(prompt.evaluate("""e=>{const title=e.querySelector('h3'),css=getComputedStyle(title);
                    return css.fontFamily.startsWith('Georgia')&&css.fontWeight==='400'&&css.fontSize==='18px'&&getComputedStyle(e).backgroundColor==='rgb(243, 237, 251)'}"""))
                # The English question shows alone. A sample answer never appears on the board.
                expect(prompt.locator('h3')).to_have_text(topic)
                expect(prompt.locator('.community-topic-example')).to_have_count(0)
                # Every card looks the same. Only the topic of the day is lavender.
                self.assertEqual([x[0] for x in board.locator('.diary-feed-caption h3').evaluate_all(titles)],[own_title[0]]*3)
                strips=board.locator('.diary-feed-heading').evaluate_all('n=>n.map(e=>getComputedStyle(e).backgroundColor)')
                self.assertEqual(len(set(strips)),1)
                self.assertEqual(len(set(board.locator('.diary-feed-post').evaluate_all('n=>n.map(e=>getComputedStyle(e).backgroundColor+getComputedStyle(e).borderColor)'))),1)
                expect(board.locator('.diary-feed-post').nth(1).locator('.journal-unfold')).to_be_hidden()
                self.assertEqual(board.locator('.diary-feed-post').nth(2).evaluate(lines),20)
                post.locator('.journal-shared-text').click()
                self.assertGreater(post.evaluate(lines),30)
                post.get_by_role('button',name='접기',exact=True).click()
                self.assertEqual(post.evaluate(lines),20)
                # Without a song the row also holds 음악, and still fits a 360px phone.
                page.evaluate("view('studentJournalPage')")
                page.locator('.journal-row').nth(1).locator('.journal-card-heading').click() if page.locator('.journal-row').count() else page.get_by_label('일기 날짜',exact=True).fill('2026-12-17')
                strip=page.locator('.journal-media-tools')
                expect(strip.get_by_role('button',name='음악',exact=True)).to_be_visible()
                self.assertTrue(strip.evaluate('e=>e.scrollWidth<=e.clientWidth+1'),strip.evaluate('e=>[e.scrollWidth,e.clientWidth]'))

    def test_shadowing_offers_pronunciation_feedback_before_and_after_recording(self):
        """Real site, synthetic member and microphone. The assessment provider is never called."""
        import re, time
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('speaker','Sample','speaker@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                studio.studio_save(c,'vocab','speaker',dict(expression='Take a moment',meaning='잠시 시간을 내다'),'v1')
                studio.studio_save(c,'scrap','speaker',dict(title='Take a walk',text='Take a walk by the river.'),'s1')
                studio.studio_save(c,'mistake','speaker',dict(before='I go yesterday.',after='I went yesterday.',explanation='Past',source_day='2026-12-20',review_stage=0),'m1')
            client=studio.app.test_client()
            with client.session_transaction() as session:session.update(student_id='speaker',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True,args=['--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream']) as browser:
                page=browser.new_page(viewport=dict(width=360,height=780),service_workers='block')
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.route('**/api/studio/pronunciation',lambda r:r.fulfill(json=dict(enabled=True)))

                def record(name,scope,action=None):
                    with self.subTest(place=name):
                        feedback=action or scope.locator('.speech-feedback-action')
                        expect(feedback).to_be_visible()
                        expect(feedback).to_be_disabled()
                        expect(feedback).to_have_text(re.compile('발음 피드백|Feedback'))
                        mic=scope.locator('.diary-record-icon')
                        mic.click()
                        page.wait_for_timeout(600)
                        mic.click()
                        expect(feedback).to_be_enabled()

                page.goto(origin+'/?page=my-journal',wait_until='domcontentloaded')
                editor=page.locator('.diary-rich-editor').first
                editor.click()
                page.keyboard.type('Today I felt grateful for my family. We ate dinner together.')
                # One button beside AI 다듬기. Before a take it opens the practice.
                beside=page.locator('.journal-correction-actions .journal-pronunciation')
                expect(beside.locator('button:visible')).to_have_text('발음 피드백')
                expect(page.locator('#studentJournalPage')).to_contain_text('자동 저장됨')
                for width in (320,360,1280):
                    page.set_viewport_size(dict(width=width,height=780))
                    order=page.locator('.journal-correction-actions').evaluate("e=>[...e.querySelectorAll('button')].filter(b=>b.checkVisibility()).map(b=>[b.textContent.trim()||b.getAttribute('aria-label'),b.getBoundingClientRect()]).map(([t,r])=>({t,x:r.x,r:r.right,y:Math.round(r.y+r.height/2)}))")
                    self.assertEqual([x['t'] for x in order][:3],['삭제','AI 다듬기','발음 피드백'],width)
                    self.assertTrue(all(a['r']<b['x'] and abs(a['y']-b['y'])<=1 for a,b in zip(order,order[1:])),(width,order))
                    page.locator('.journal-correction-actions').scroll_into_view_if_needed()
                page.set_viewport_size(dict(width=360,height=780))
                beside.locator('button:visible').click()
                dock=page.locator('#studentJournalPage .shadow-control-dock')
                record('journal',dock,beside.locator('.speech-feedback-action'))
                expect(beside.locator('button:visible')).to_have_count(1)
                page.locator('.journal-practice-focus').click()
                expect(beside.locator('.speech-feedback-action')).to_be_visible()
                expect(page.locator('.journal-correction-actions .diary-ai-correction').first).to_be_hidden()
                page.locator('.journal-practice-focus').click()
                for width in (320,360,390,640,768,1280):
                    page.set_viewport_size(dict(width=width,height=780))
                    boxes=dock.evaluate("""e=>{const limit=e.parentElement.getBoundingClientRect();
                        return [...e.querySelectorAll('.learning-actions>button,.shadow-segment-navigation>button,.diary-seek>button,.reader-dock-settings>summary')]
                          .map(b=>b.getBoundingClientRect()).map(r=>({x:r.x,y:r.y,r:r.right,b:r.bottom,h:r.height,inside:r.x>=limit.x-1&&r.right<=limit.right+1}))}""")
                    self.assertTrue(all(b['inside'] and abs(b['h']-44)<1 for b in boxes),(width,boxes))
                    for i,a in enumerate(boxes):
                        for b in boxes[i+1:]:
                            self.assertFalse(a['x']<b['r']-1 and b['x']<a['r']-1 and a['y']<b['b']-1 and b['y']<a['b']-1,(width,a,b))
                    self.assertTrue(page.locator('.journal-editor-meta').evaluate('e=>e.scrollWidth<=e.clientWidth+1'),width)
                page.set_viewport_size(dict(width=360,height=780))
                page.locator('.journal-practice-toggle').click()
                expect(beside.locator('button:visible')).to_have_count(1)
                expect(beside.locator('.journal-pronunciation-open')).to_be_visible()
                self.assertEqual(page.evaluate("""async()=>{const e=(await studioJsonRequest('student/diary')).items[0];
                    return (await studioJsonRequest('student/diary',{action:'publish',day:e.day,entry_id:e.entry_id||e.day,visibility:'public',share_consent:true,updated:e.updated})).visibility}"""),'public')

                page.goto(origin+'/?page=my-lessons',wait_until='domcontentloaded')
                page.wait_for_function("()=>!!student&&!!window.studentJournal&&!!document.querySelector('#vocabTab')")
                page.locator('#vocabTab').evaluate('e=>e.click()')
                page.evaluate("selectNotebookPane('vocab')")
                page.locator('#vocabList .study-shadow-toggle').first.click()
                record('vocabulary',page.locator('#vocabList'))
                page.get_by_role('button',name='스크랩').first.click()
                page.locator('#scrapList .study-shadow-toggle').first.click()
                record('scrapbook',page.locator('#scrapList'))
                page.evaluate('openMyMistakes()')
                mistakes=page.locator('#learningToolsDialog')
                mistakes.locator('.study-shadow-toggle').first.click()
                record('mistakes',mistakes)
                page.goto(origin+'/?page=following',wait_until='domcontentloaded')
                page.wait_for_function("()=>typeof sessionReady!=='undefined'&&sessionReady")
                page.evaluate(OPEN_SHARED_JOURNAL)
                post=page.locator('.diary-feed-post').first
                post.get_by_role('button',name='게시글 더보기').click()
                post.locator('.study-shadow-toggle').click()
                record('Favbread',post)

    def test_notebook_refresh_keeps_open_practice(self):
        """A slow notebook refresh must not close a recording, a draft or a memo already in use."""
        import time
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('speaker','Sample','speaker@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                for key,expression in (('v1','Take a moment'),('v2','Make a plan'),('v3','Keep in touch')):
                    studio.studio_save(c,'vocab','speaker',dict(expression=expression,meaning='뜻'),key)
                studio.studio_save(c,'scrap','speaker',dict(title='Take a walk',text='Take a walk by the river.'),'s1')
            client=studio.app.test_client()
            with client.session_transaction() as session:session.update(student_id='speaker',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True,args=['--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream']) as browser:
                page=browser.new_page(viewport=dict(width=360,height=780),service_workers='block')
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.route('**/api/studio/pronunciation',lambda r:r.fulfill(json=dict(enabled=True)))
                page.goto(origin+'/?page=my-lessons&tab=vocab',wait_until='domcontentloaded')
                page.wait_for_function("()=>!!student&&vocabItems.length===3")
                page.evaluate("selectNotebookPane('vocab')")
                row=lambda text:page.locator('#vocabList .notebook-vocab-entry').filter(has_text=text)
                expect(row('Take a moment')).to_be_visible()

                # Hold the server answer so the student always acts before it arrives.
                page.evaluate("""()=>{const load=workspace;
                    workspace=async()=>{const data=await load();await new Promise(done=>window.releaseNotebook=done);return data};
                    window.refreshNotebook=()=>{window.releaseNotebook=null;window.notebookRefresh=loadVocabulary()}}""")
                def refresh(act):
                    page.evaluate('refreshNotebook()')
                    page.wait_for_function('()=>!!window.releaseNotebook')
                    act()
                    page.evaluate('async()=>{releaseNotebook();await notebookRefresh}')

                word=row('Take a moment')
                mic=word.locator('.diary-record-icon')
                def start():
                    word.locator('.study-shadow-toggle').first.click()
                    mic.click()
                    expect(mic).to_have_attribute('data-recording','true')
                refresh(start)
                expect(mic).to_have_attribute('data-recording','true')
                page.wait_for_timeout(600)
                mic.click()
                expect(word.locator('.speech-feedback-action')).to_be_enabled()
                # The finished take also survives, while other rows show the new data in order.
                def change():
                    with studio.db() as c:
                        studio.studio_save(c,'vocab','speaker',dict(expression='Call it a day',meaning='마치다'),'v4')
                        c.execute("DELETE FROM studio_items WHERE id='v2'")
                change()
                refresh(lambda:None)
                expect(word.locator('.speech-feedback-action')).to_be_enabled()
                expect(row('Make a plan')).to_have_count(0)
                expect(row('Call it a day')).to_have_count(1)
                self.assertEqual(page.evaluate("[...document.querySelectorAll('#vocabList .notebook-pronounce')].map(e=>e.textContent)"),
                                 page.evaluate('vocabItems.map(r=>r.expression)'))

                editing=row('Keep in touch')
                def edit():
                    editing.locator('.vocab-management > summary').click()
                    page.get_by_role('button',name='표현 편집',exact=True).locator('visible=true').click()
                    editing.get_by_label('뜻 또는 예문',exact=True).fill('연락하고 지내다')
                refresh(edit)
                field=editing.get_by_label('뜻 또는 예문',exact=True)
                expect(field).to_have_value('연락하고 지내다')
                page.evaluate('window.releaseNotebook=null')
                editing.locator('.vocab-expression-editor').get_by_role('button',name='저장',exact=True).click()
                page.wait_for_function('()=>!!window.releaseNotebook')
                page.evaluate('releaseNotebook()')
                expect(row('연락하고 지내다')).to_have_count(1)
                expect(editing.locator('.vocab-expression-editor')).to_be_hidden()

                page.evaluate("selectNotebookPane('scrap')")
                scrap=page.locator('#scrapList .saved-post')
                def note():
                    scrap.locator('.study-shadow-toggle').click()
                    scrap.locator('.scrap-memo > summary').click()
                    scrap.get_by_label('스크랩 메모',exact=True).fill('River words')
                refresh(note)
                expect(scrap.locator('.shadow-control-dock')).to_be_visible()
                expect(scrap.get_by_label('스크랩 메모',exact=True)).to_have_value('River words')

                # A record changed elsewhere is always shown, even while its row is open.
                with studio.db() as c:
                    studio.studio_save(c,'vocab','speaker',dict(expression='Take a break',meaning='쉬다'),'v1')
                page.evaluate("selectNotebookPane('vocab')")
                refresh(lambda:None)
                expect(row('Take a break')).to_have_count(1)
                expect(row('Take a moment')).to_have_count(0)

    def test_notebook_keeps_words_near_the_top_and_steps_readable(self):
        import time
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('speaker','Sample','speaker@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                studio.studio_save(c,'vocab','speaker',dict(expression='Call it a day',meaning='하루를 마치다'),'v1')
            client=studio.app.test_client()
            with client.session_transaction() as session:session.update(student_id='speaker',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True,args=['--use-fake-ui-for-media-stream','--use-fake-device-for-media-stream']) as browser:
                page=browser.new_page(viewport=dict(width=390,height=844),service_workers='block')
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.route('**/api/studio/pronunciation',lambda r:r.fulfill(json=dict(enabled=True)))
                page.goto(origin+'/?page=my-lessons&tab=vocab',wait_until='domcontentloaded')
                page.wait_for_function("()=>!!student&&vocabItems.length===1")
                page.evaluate("selectNotebookPane('vocab')")
                entry=page.locator('.notebook-vocab-entry')
                for width in (320,390,1280):
                    page.set_viewport_size(dict(width=width,height=844))
                    self.assertLessEqual(entry.evaluate("e=>e.getBoundingClientRect().top-document.querySelector('#notesPanel').getBoundingClientRect().top"),250,width)
                    self.assertEqual(page.locator('.notebook-navigation>button').evaluate_all("b=>new Set(b.map(x=>x.offsetTop)).size"),1,width)
                    entry.locator('.vocab-pronunciation .study-shadow-toggle').click()
                    steps=entry.locator('.practice-steps .learning-actions>button')
                    self.assertEqual([t.replace('\n',' ') for t in steps.all_inner_texts()],['모범 예시 듣기','녹음','발음 피드백'])
                    self.assertTrue(steps.evaluate_all("b=>new Set(b.map(x=>x.offsetTop)).size===1&&b.every(x=>x.scrollWidth<=x.clientWidth+1)"),width)
                    # The meaning stays between the word and its player.
                    self.assertTrue(entry.evaluate("""e=>{const y=s=>e.querySelector(s).getBoundingClientRect();
                        return y('.vocab-entry-heading').bottom<=y('.extra-text').bottom&&y('.extra-text').bottom<=y('.practice-steps').top+1}"""),width)
                    expect(entry.locator('.practice-step-stop')).to_be_hidden()
                    # The manage menu is one centred 44px icon, without the browser's own disclosure arrow.
                    self.assertEqual(entry.locator('.vocab-management>summary').evaluate("e=>{const s=getComputedStyle(e),r=e.getBoundingClientRect();return [/flex|grid/.test(s.display),r.width,r.height,e.scrollHeight<=e.clientHeight+1]}"),[True,44,44,True],width)
                    entry.locator('.vocab-pronunciation .study-shadow-toggle').click()
                entry.locator('.vocab-pronunciation .study-shadow-toggle').click()
                mic=entry.locator('.diary-record-icon');mic.click()
                status=entry.locator('.practice-steps .message')
                expect(status).to_have_attribute('data-recording','true')
                expect(status).to_contain_text('녹음 중')
                expect(status).to_have_css('font-size','17px')
                page.wait_for_timeout(1200);mic.click()
                expect(status).not_to_have_attribute('data-recording','true')
                expect(entry.locator('.practice-take-label')).to_have_text('내 녹음')
                expect(entry.locator('.practice-take-label')).to_be_visible()

    def test_teacher_plans_topics_by_month(self):
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(teacher=True,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True) as browser:
                page=browser.new_page(service_workers='block',viewport=dict(width=390,height=844))
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.goto(origin,wait_until='domcontentloaded')
                page.wait_for_function("()=>!!window.studentJournal && qaIdentity()==='teacher'")
                page.evaluate("view('teacher')")
                page.evaluate('void window.openDiaryTopics()')
                month=page.get_by_label('주제 월',exact=True)
                expect(page.locator('.topic-date').first).to_be_visible()
                month.fill('2028-02')
                expect(page.locator('.topic-date')).to_have_count(29)
                page.get_by_label('2028-02-29 제목',exact=True).fill('What made this leap day special?')
                page.get_by_text('여러 날짜 한 번에 붙여넣기',exact=True).click()
                page.get_by_label('여러 날짜 붙여넣기',exact=True).fill('2028-02-01=What are you grateful for?\n2028-03-01=What did you learn?')
                page.get_by_role('button',name='목록에 넣기',exact=True).click()
                expect(page.get_by_label('2028-02-01 제목',exact=True)).to_have_value('What are you grateful for?')
                page.get_by_role('button',name='3개 저장',exact=True).click()
                expect(page.get_by_text('3개 날짜를 저장했어요.')).to_be_visible()
                page.get_by_role('button',name='다음 달',exact=True).click()
                expect(page.get_by_label('2028-03-01 제목',exact=True)).to_have_value('What did you learn?')
                for w in (320,390,1366):
                    page.set_viewport_size(dict(width=w,height=844))
                    self.assertTrue(page.locator('#diaryTopicManager').evaluate('e=>e.scrollWidth<=e.clientWidth+1'),w)
                expect(page.get_by_label('2028-03-01 본문',exact=True)).to_be_visible()
                page.get_by_label('2028-03-01 제목',exact=True).fill('')
                page.get_by_role('button',name='1개 삭제',exact=True).click()
                expect(page.locator('[data-day="2028-03-01"] .topic-date-key .tiny')).to_have_text('')
                # A long prompt fits the fields, then folds on Favbread.
                long=('When something unexpected happens, how do you choose gratitude? '*16).strip()[:1000]
                field=page.get_by_label('2028-03-01 제목',exact=True)
                field.fill(long)
                page.get_by_label('2028-03-01 한글',exact=True).fill('뜻밖의 일이 생겼을 때 어떻게 감사를 선택하나요? '*20)
                self.assertTrue(field.evaluate('e=>e.value.length>900&&e.scrollHeight<=e.clientHeight+2'))
                page.get_by_role('button',name='1개 저장',exact=True).click()
                expect(page.get_by_text('1개 날짜를 저장했어요.')).to_be_visible()
                with studio.db() as c:
                    self.assertEqual(c.execute("SELECT topic FROM diary_topics WHERE day='2028-03-01'").fetchone()[0],long)
                    c.execute("UPDATE diary_topics SET day=? WHERE day='2028-03-01'",(studio.now().date().isoformat(),))
                for w in (320,390,1366):
                    page.set_viewport_size(dict(width=w,height=844))
                    page.goto(origin+'/?page=seven-days-beatitudes',wait_until='domcontentloaded')
                    prompt=page.locator('#sevenBeatitudesTopic')
                    more=prompt.locator('.studio-fold')
                    expect(more).to_have_attribute('aria-label','펼치기')
                    folded=prompt.bounding_box()['height']
                    self.assertLess(folded,270)
                    more.click()
                    expect(more).to_have_attribute('aria-label','접기')
                    self.assertTrue(prompt.locator('h3').evaluate('e=>e.scrollHeight<=e.clientHeight+1'))
                    self.assertGreater(prompt.bounding_box()['height'],folded)
                    self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+1'))
                with studio.db() as c:
                    c.execute("DELETE FROM diary_topics WHERE day=?",(studio.now().date().isoformat(),))
                with studio.db() as c:
                    self.assertEqual([x[0] for x in c.execute('SELECT day FROM diary_topics ORDER BY day')],['2028-02-01','2028-02-29'])

    def test_own_entries_share_to_instagram_as_pictures(self):
        """Every finished entry in 내 일기장 goes to the device share sheet as pictures, private or not, and nothing is published."""
        import time
        photo=("<svg xmlns='http://www.w3.org/2000/svg' width='%d' height='%d'>"
               "<rect width='100%%' height='100%%' fill='%s'/></svg>")
        # Each photo has its own color, so a page shows which one it carries.
        colors=dict(first='#ff0000',second='#0000ff')
        with self.studio_server() as (studio,origin),sync_playwright() as p:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('writer','Student','writer@example.org','','unused',time.time(),1,studio.POLICY_VERSION))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='writer',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            browser=p.chromium.launch(headless=True)
            try:
                page=browser.new_page(viewport=dict(width=390,height=844),service_workers='block')
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                errors,writes=[],[]
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.on('request',lambda r:writes.append(r.url) if r.method=='POST' and '/diary' in r.url else None)
                page.route('**/sample-photo/*',lambda r:r.fulfill(content_type='image/svg+xml',body=photo%(400,300,colors[r.request.url.rsplit('/',1)[1]])))
                page.goto(origin,wait_until='domcontentloaded')
                page.wait_for_function("()=>!!window.studentJournal && qaIdentity()==='student:writer'")
                page.route('**/api/student/diary',lambda r:r.fulfill(json=dict(today='2026-12-18',ai_enabled=False,items=[
                    dict(day='2026-12-18',entry_id='long',original='A calm morning by the sea. '*50,topic_title='Sea',visibility='private',corrected='EDITED',design=dict(layout='lined')),
                    dict(day='2026-12-17',entry_id='photos',original='Two photos.',topic_title='Photos',visibility='member_only',corrected='',post_key='a'*64,likes=2,comments=1,rich=['Two photos.']),
                    dict(day='2026-12-16',entry_id='draft',original='Not finished',topic_title='Draft',visibility='private',corrected='',completed=False)])))
                page.evaluate("""()=>{
                    window.shared=[];window.shareFails='';
                    Object.defineProperties(navigator,{
                      canShare:{configurable:true,value:({files})=>files.every(f=>f.type==='image/jpeg')},
                      share:{configurable:true,value:async data=>{if(shareFails)throw new DOMException('x',shareFails);shared.push(data)}}
                    });
                    view('studentJournalPage',false,{journalPane:'archive'});
                }""")
                rows=page.locator('#studentJournalPage .journal-row')
                expect(rows).to_have_count(3)
                long,photos,draft=(rows.filter(has_text=text) for text in ('Sea','Two photos.','Not finished'))
                button=lambda row:row.get_by_role('button',name='Instagram에 공유')
                expect(button(draft)).to_have_count(0)
                # The button stays inside its card and beside the title in both views, at every width.
                for mode in ('갤러리','목록'):
                    page.set_viewport_size(dict(width=1366,height=900))
                    page.get_by_role('group',name='일기 보기 방식').get_by_role('button',name=mode).click()
                    for width,height,size in ((390,844,'100%'),(320,740,'200%'),(844,390,'100%'),(1366,900,'100%')):
                        page.set_viewport_size(dict(width=width,height=height))
                        page.evaluate("size=>document.documentElement.style.setProperty('font-size',size,'important')",size)
                        for row in (long,photos):
                            shape=button(row).evaluate("""el=>{
                                const card=el.closest('.journal-row'),c=card.getBoundingClientRect(),b=el.getBoundingClientRect();
                                const range=document.createRange();range.selectNodeContents(card.querySelector('.journal-card-caption .journal-entry-topic'));
                                const t=range.getBoundingClientRect(),body=card.querySelector('.journal-card-body').getBoundingClientRect();
                                el.scrollIntoView({block:'center'});const now=el.getBoundingClientRect();
                                return {size:b.width>=44&&b.height>=44,inside:b.right<=c.right&&b.bottom<=c.bottom,title:t.right<=b.left+1,
                                    body:b.top>=body.bottom-2,hit:el.contains(document.elementFromPoint(now.x+now.width/2,now.y+now.height/2))};
                            }""")
                            self.assertTrue(all(shape.values()),(mode,width,shape))
                page.evaluate("document.documentElement.style.removeProperty('font-size')")
                page.set_viewport_size(dict(width=390,height=844))
                preview=page.locator('dialog.journal-share')
                send=preview.get_by_role('button',name='Instagram에 공유')
                save=preview.get_by_role('button',name='사진 저장')
                button(long).click()
                # The pictures come first; nothing leaves before the second tap.
                expect(send).to_be_focused()
                expect(preview).to_contain_text('나만 보는 일기예요')
                self.assertGreater(preview.locator('img').count(),1)
                # Large enough to read, and the button keeps one line on a phone.
                self.assertGreater(preview.locator('img').first.bounding_box()['height'],380)
                self.assertLessEqual(send.bounding_box()['height'],50)
                self.assertEqual(page.evaluate("""()=>{const c=document.createElement('canvas').getContext('2d');c.font='46px serif';
                    return journalLines(c,'The story moved slowly. '.repeat(30).trim(),920).filter(l=>l!==l.trimStart()).length}"""),0)
                expect(preview.locator('.journal-share-place')).to_have_text('1 / '+str(preview.locator('img').count()))
                preview.locator('.journal-share-pages').evaluate("el=>el.scrollTo({left:el.scrollWidth,behavior:'instant'})")
                expect(preview.locator('.journal-share-place')).to_have_text(' / '.join([str(preview.locator('img').count())]*2))
                self.assertEqual(page.evaluate('shared.length'),0)
                for width,height,size in ((320,740,'200%'),(844,390,'100%'),(1366,900,'100%'),(390,844,'100%')):
                    page.set_viewport_size(dict(width=width,height=height))
                    page.evaluate("size=>document.documentElement.style.setProperty('font-size',size,'important')",size)
                    self.assertTrue(preview.evaluate("d=>d.scrollWidth<=d.clientWidth+1&&d.getBoundingClientRect().right<=innerWidth"),width)
                    for control in (send,save,preview.get_by_role('button',name='공유 닫기')):
                        control.scroll_into_view_if_needed()
                        expect(control).to_be_in_viewport(ratio=.99)
                        self.assertGreaterEqual(control.bounding_box()['height'],43.5)
                page.evaluate("document.documentElement.style.removeProperty('font-size')")
                send.click()
                page.wait_for_function('shared.length===1')
                expect(preview).to_have_count(0)
                expect(button(long)).to_be_focused()
                self.assertTrue(page.evaluate("""async()=>{
                    const [message]=shared;
                    if(Object.keys(message).join()!=='files'||message.files.length<2)return false;
                    for(const file of message.files){
                        const image=await createImageBitmap(file),valid=image.width===1080&&image.height===1350&&file.type==='image/jpeg';
                        image.close();if(!valid)return false;
                    }
                    return true;
                }"""))
                # Both photos of an entry go out: the first with the writing, the next on a page of its own.
                photos.evaluate("""el=>{for(const name of ['first','second']){
                    const img=document.createElement('img');img.loading='lazy';img.src='/sample-photo/'+name;el.querySelector('.journal-pages-track').append(img)}}""")
                button(photos).click()
                expect(preview).to_contain_text('회원만 보는 일기예요')
                send.click()
                page.wait_for_function('shared.length===2')
                self.assertEqual(page.evaluate("""async()=>{
                    const seen=[];
                    for(const file of shared[1].files){
                        const image=await createImageBitmap(file),canvas=document.createElement('canvas');canvas.width=1080;canvas.height=1350;
                        const ctx=canvas.getContext('2d');ctx.drawImage(image,0,0);
                        const data=ctx.getImageData(0,0,1080,1350).data;let red=0,blue=0;
                        for(let i=0;i<data.length;i+=4){if(data[i]>220&&data[i+2]<60)red++;if(data[i+2]>220&&data[i]<60)blue++}
                        seen.push([red>10000,blue>10000]);
                    }
                    return seen;
                }"""),[[True,False],[False,True]])
                # A cancelled share says nothing and keeps the preview; a refused one can be tried again.
                status=preview.locator('.journal-share-status')
                page.evaluate("shareFails='AbortError'")
                button(long).click()
                send.click()
                expect(preview).to_be_visible()
                expect(status).to_have_text('')
                page.evaluate("shareFails='NotAllowedError'")
                send.click()
                expect(status).to_contain_text('다시 누르거나 사진 저장')
                page.keyboard.press('Escape')
                # Without a share window the pictures can still be saved.
                page.evaluate("Object.defineProperty(navigator,'canShare',{configurable:true,value:undefined})")
                button(photos).click()
                expect(save).to_be_focused()
                expect(send).to_be_hidden()
                expect(status).to_contain_text('사진을 저장한 뒤')
                with page.expect_download() as saved:
                    save.click()
                self.assertEqual(saved.value.suggested_filename,'Favbread-01.jpg')
                expect(status).to_have_text('그림 2장을 저장했어요.')
                page.keyboard.press('Escape')
                # Too large for one share: lighter pictures, not a refusal.
                self.assertEqual(page.evaluate("""async()=>{
                    const make=HTMLCanvasElement.prototype.toDataURL,used=[];
                    HTMLCanvasElement.prototype.toDataURL=function(type,quality){used.push(quality);return 'data:image/jpeg;base64,/9j/'+'A'.repeat(quality>.9?6000000:400)};
                    try{return [(await journalPictures({text:'Hi',day:'2026-12-18',name:'J'})).length,used]}
                    finally{HTMLCanvasElement.prototype.toDataURL=make}
                }"""),[1,[.92,.8]])
                # The app takes the same pictures, and only once no window is open over the page.
                page.evaluate("()=>{window.StudioNativeBridge={...window.StudioNativeBridge,canSharePost:()=>true,sharePost:async images=>{window.openWindows=document.querySelectorAll('dialog[open]').length;window.nativeImages=images;return 'opened'}}}")
                button(long).click()
                send.click()
                page.wait_for_function('window.nativeImages')
                self.assertEqual(page.evaluate('openWindows'),0)
                self.assertTrue(page.evaluate("nativeImages.length===shared[0].files.length&&nativeImages.every(s=>s.startsWith('/9j/'))"))
                self.assertEqual(page.evaluate('shared.length'),2)
                self.assertEqual([url for url in writes if '/api/student/diary' in url],[])
                self.assertEqual(errors,[])
            finally:
                browser.close()

    def test_shared_pictures_carry_stickers_in_both_sizes(self):
        """Stickers never cover a word, a story keeps clear of Instagram's own controls, and a finished entry offers sharing in place."""
        import time
        def sticker(id,place='',extra=''):
            return '<span data-journal-sticker="%s"%s %s></span>'%(id,' data-journal-placement="%s"'%place if place else '',extra)
        words='The sea was quiet today. '
        many=''.join(sticker('bear','%d,%d,330,0,1000,%d'%(100+i%5*200,i*33,i+1)) for i in range(30))
        with self.studio_server() as (studio,origin),sync_playwright() as p:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('writer','Student','writer@example.org','','unused',time.time(),1,studio.POLICY_VERSION))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='writer',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            browser=p.chromium.launch(headless=True)
            try:
                page=browser.new_page(viewport=dict(width=390,height=844),service_workers='block')
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                errors=[]
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.goto(origin,wait_until='domcontentloaded')
                page.wait_for_function("()=>!!window.studentJournal && qaIdentity()==='student:writer'")
                items=[dict(day='2026-12-18',entry_id='short',original='Sunset.',topic_title='Short',visibility='private',corrected='',
                            rich=['Sunset.'+sticker('memo-yellow','500,500,500,0,1000,1','data-journal-note="Buy flowers"')+sticker('tape-floral','500,100,600,0,9000,2')+sticker('star')]),
                       dict(day='2026-12-17',entry_id='full',original=words*26,topic_title='Full',visibility='private',corrected='',design=dict(layout='lined'),rich=[words*26+many])]
                page.route('**/api/student/diary',lambda r:r.fulfill(json=dict(today='2026-12-18',ai_enabled=False,items=items)) if r.request.method=='GET' else r.continue_())
                page.evaluate("""()=>{
                    window.shared=[];window.counted=[];window.plans=[];
                    window.blissfulAnalytics={...window.blissfulAnalytics,view(){},learningTab(){},send:(name,params)=>counted.push([name,params])};
                    Object.defineProperties(navigator,{canShare:{configurable:true,value:()=>true},share:{configurable:true,value:async data=>{shared.push(data)}}});
                    const pages=journalCardPages;journalCardPages=(...args)=>{const made=pages(...args);plans.push(made);return made};
                    view('studentJournalPage',false,{journalPane:'archive'});
                }""")
                rows=page.locator('#studentJournalPage .journal-row')
                expect(rows).to_have_count(2)
                preview=page.locator('dialog.journal-share')
                send=preview.get_by_role('button',name='Instagram에 공유')
                post,story=(preview.get_by_role('button',name=name,exact=True) for name in ('게시물','스토리'))
                for title,expected in (('Short',3),('Full',30)):
                    page.evaluate('plans.length=0')
                    rows.filter(has_text=title).get_by_role('button',name='Instagram에 공유').click()
                    expect(send).to_be_focused()
                    expect(post).to_have_attribute('aria-pressed','true')
                    expect(preview.locator('img').first).to_have_attribute('height','1350')
                    story.click()
                    expect(story).to_have_attribute('aria-pressed','true')
                    expect(preview.locator('img').first).to_have_attribute('height','1920')
                    for button in (post,story):
                        self.assertGreaterEqual(button.bounding_box()['height'],43.5)
                    self.assertTrue(preview.evaluate("async d=>{for(const i of d.querySelectorAll('img')){await i.decode();if(i.naturalWidth!==1080||i.naturalHeight!==1920)return false}return true}"))
                    plans=page.evaluate("""()=>plans.map((pages,story)=>({
                        stickers:pages.flatMap(p=>p.stickers).length,pages:pages.length,
                        covered:pages.flatMap(p=>p.taken.filter(a=>p.words.some(b=>a[0]<b[2]&&a[2]>b[0]&&a[1]<b[3]&&a[3]>b[1]))).length,
                        outside:pages.flatMap(p=>[...p.taken,...p.words]).filter(b=>b[1]<(story?200:0)||b[3]>(story?1710:1350)).length}))""")
                    self.assertEqual(len(plans),2)
                    for plan in plans:
                        self.assertEqual((plan['stickers'],plan['covered'],plan['outside']),(expected,0,0),plan)
                    if title=='Short':
                        self.assertIn('떡메모지 Buy flowers',preview.locator('img').first.get_attribute('alt'))
                        send.click()
                        page.wait_for_function('shared.length===1')
                    else:
                        page.keyboard.press('Escape')
                self.assertEqual(page.evaluate('shared[0].files[0].name'),'Favbread-story-01.jpg')
                self.assertEqual(page.evaluate('counted.filter(x=>x[0]==="share")'),[['share',dict(method='instagram',content_type='journal_story')]])
                # An installed app that takes only posts is not offered a story.
                page.evaluate("()=>{window.ownBridge=window.StudioNativeBridge;window.StudioNativeBridge={...ownBridge,canSharePost:()=>true,canShareStory:()=>false}}")
                rows.first.get_by_role('button',name='Instagram에 공유').click()
                expect(send).to_be_focused()
                expect(story).to_be_hidden()
                page.keyboard.press('Escape')
                page.evaluate("()=>{window.StudioNativeBridge=ownBridge}")
                # A finished entry offers sharing beside its notice. An autosave does not.
                page.unroute('**/api/student/diary')
                page.evaluate("view('account')")
                page.evaluate("view('studentJournalPage')")
                editor=page.get_by_role('textbox',name='영어 일기',exact=True)
                editor.fill('A new day by the sea.')
                page.get_by_role('button',name='스티커',exact=True).click()
                page.locator('.journal-sticker-choice').first.click()
                expect(page.get_by_text('자동 저장됨',exact=True)).to_be_visible()
                offer=page.locator('.journal-finished-share').get_by_role('button',name='Instagram에 공유')
                expect(offer).to_have_count(0)
                page.get_by_label('공개 범위',exact=True).select_option('private')
                page.get_by_role('button',name='저장',exact=True).click()
                expect(offer).to_be_visible()
                for width,height,size in ((320,740,'200%'),(844,390,'100%'),(1366,900,'100%'),(390,844,'100%')):
                    page.set_viewport_size(dict(width=width,height=height))
                    page.evaluate("size=>document.documentElement.style.setProperty('font-size',size,'important')",size)
                    box=offer.bounding_box()
                    self.assertTrue(box['height']>=43.5 and box['x']>=0 and box['x']+box['width']<=width,(width,box))
                page.evaluate("document.documentElement.style.removeProperty('font-size')")
                offer.click()
                expect(send).to_be_focused()
                expect(preview).to_contain_text('나만 보는 일기예요')
                alt=preview.locator('img').first.get_attribute('alt').replace('\n',' ')
                self.assertIn('A new day by the sea.',alt)
                self.assertIn('스티커: ',alt)
                # The same typeface as the entry's card in 내 일기장.
                self.assertIn('Georgia',page.locator('.journal-finished-share .journal-original').evaluate('el=>getComputedStyle(el).fontFamily'))
                page.keyboard.press('Escape')
                expect(offer).to_be_focused()
                # The save ends at the list, and the offer goes with its notice when the writer leaves it.
                page.evaluate("view('account')");page.evaluate("view('studentJournalPage')")
                expect(offer).to_have_count(0)
                self.assertEqual(errors,[])
            finally:
                browser.close()

    def test_journal_tabs_and_titles_match_in_the_running_app(self):
        import time
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('writer','Student','writer@example.org','','unused',time.time(),1,studio.POLICY_VERSION))
            with pw.chromium.launch(headless=True) as browser:
                for teacher in (False,True):
                    client=studio.app.test_client()
                    with client.session_transaction() as session:
                        if teacher:
                            session.update(teacher=True,review_scope=False)
                        else:
                            session.update(student_id='writer',student_version=0,review_scope=False)
                    cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
                    page=browser.new_page(service_workers='block')
                    page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                    page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                    page.goto(origin,wait_until='domcontentloaded')
                    page.wait_for_function("id=>!!window.studentJournal && qaIdentity()===id",arg='teacher' if teacher else 'student:writer')
                    page.route('**/api/student/diary',lambda r:r.fulfill(json=dict(
                        today='2026-12-18',ai_enabled=False,items=[dict(day='2026-12-18',original='A calm morning.',
                        design=dict(track='usuan1600054'),
                        topic_title='Morning',visibility='private',corrected='')])))
                    page.route('**/api/diary/community/comments?*',lambda r:r.fulfill(json=dict(comments=[])))
                    page.route('**/api/diary/community?*',lambda r:r.fulfill(json=dict(
                        items=[dict(post_key='sample',day='2026-12-18',display_name='Student',
                                    corrected='A calm morning.',music=dict(track='morning',start=0,length=5))],has_more=False)))
                    expect(page.locator('#teacherJournalNav .header-menu-label')).to_have_text('Daily Blessing')
                    expect(page.locator('#scrapSource option[value="journal"]')).to_have_text('Daily Blessing')
                    if teacher:
                        journal_link=page.locator('#teacherJournalNav')
                        if journal_link.is_hidden():
                            page.locator('#studioHeaderMenuToggle').click()
                            journal_link=page.locator('[data-overflow-source="teacherJournalNav"]')
                        expect(journal_link).to_have_accessible_name('Daily Blessing')
                    else:
                        page.locator('#studentNav').click()
                        journal_link=page.locator('#todayBlessingOpen')
                        expect(journal_link).to_have_accessible_name('My Journal')
                    journal_link.click()
                    tabs=page.locator('.blessing-subnav:visible')
                    measurements={}
                    geometry={}
                    for i,selector in enumerate(('.diary-editor-heading h2','.journal-archive-heading h2')):
                        if i:
                            tabs.locator('button').nth(i).click()
                        title=page.locator(selector)
                        expect(title).to_be_visible()
                        # Under 1040px the member's own page has Favbread's floating bar in place of the three tabs.
                        bar=page.locator('#studentJournalPage .journal-feed-rail')
                        if i and page.viewport_size['width']<1040:
                            expect(tabs).to_have_count(0)
                            expect(bar.get_by_role('button',name='내 일기장')).to_have_attribute('aria-current','page')
                        else:
                            expect(tabs.locator('button')).to_have_count(3)
                            expect(tabs.locator('button').nth(i)).to_have_attribute('aria-current','page')
                        expect(page.locator('.journal-back-button,.journal-menu,.journal-search-toggle')).to_have_count(0)
                        if i==0:
                            expect(title).to_have_text('Daily Blessing')
                            expect(page.locator('.diary-editor-heading .community-intro')).to_have_text('일상과 생각을 영어로')
                            scope=page.get_by_label('공개 범위',exact=True)
                            self.assertEqual(scope.locator('option').all_text_contents(),['나만 보기','회원만 공개','전체 공개'])
                            expect(scope).to_have_value('private')
                        if i==1:
                            expect(page.locator('.journal-archive-heading .community-intro')).to_have_text('일기 모음')
                            page.set_viewport_size(dict(width=320,height=740))
                            # A member's phone has neither the view switch nor the search on the page.
                            for part in [] if teacher else page.locator('#studentJournalPage .journal-archive-tools .journal-modes, #studentJournalPage .journal-search').all():expect(part).to_be_hidden()
                            page.set_viewport_size(dict(width=700,height=740))
                            modes=page.get_by_role('group',name='일기 보기 방식',exact=True)
                            expect(modes.get_by_role('button')).to_have_text(['목록','갤러리'])
                            expect(page.locator('#studentJournalPage :is(.journal-calendar,[data-mode="calendar"])')).to_have_count(0)
                            for mode in ('gallery','list'):
                                toggle=modes.locator('[data-mode="'+mode+'"]')
                                toggle.click()
                                expect(toggle).to_have_attribute('aria-pressed','true')
                                topic=page.locator('.journal-entry-topic')
                                expect(topic).to_have_text('Morning')
                                expect(topic).to_have_css('font-size','18px')
                                expect(topic).to_have_css('font-weight','400')
                                if mode=='gallery':expect(page.locator('.journal-preview')).to_have_css('font-size','18px')
                                # A post of the photo feed, as in Favbread: who and when, the page, then the title.
                                self.assertTrue(page.locator('.journal-row').evaluate("e=>{const [a,b,c]=['.journal-card-heading','.journal-original','.journal-card-caption'].map(s=>e.querySelector(s).getBoundingClientRect());return a.bottom<=b.top+1&&b.bottom<=c.top+1}"))
                                expect(page.locator('.journal-card-byline')).to_be_visible(visible=mode=='list')
                                expect(page.locator('.journal-profile .journal-member-photo')).to_be_visible()
                                self.assertEqual(page.locator('.journal-row').evaluate("e=>[getComputedStyle(e.querySelector('.journal-card-heading')).backgroundColor,getComputedStyle(e).backgroundColor]"),['rgb(255, 255, 255)']*2 if mode=='gallery' else ['rgba(0, 0, 0, 0)']*2)
                                if mode=='gallery':
                                    page.evaluate("document.documentElement.style.setProperty('font-size','200%','important')")
                                    expect(topic).to_have_css('font-size','36px')
                                    gallery=page.locator('#studentJournalPage .journal-gallery')
                                    self.assertTrue(gallery.evaluate("e=>e.querySelector('.journal-row').offsetWidth>=e.clientWidth-1"))
                                    page.evaluate("document.documentElement.style.removeProperty('font-size')")
                        for w,h in ((1366,900),(768,1024),(844,390),(667,375),(390,844),(320,740)):
                            page.set_viewport_size(dict(width=w,height=h))
                            floating=i and w<1040;row=bar if floating else tabs;key=('bar',w) if floating else w
                            widths=row.locator('button').evaluate_all("buttons=>buttons.map(b=>b.getBoundingClientRect().width)")
                            self.assertLessEqual(max(widths)-min(widths),1)
                            self.assertTrue(row.evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                            style=title.evaluate("""e=>{
                                const cs=getComputedStyle(e.querySelector('span')||e);
                                return [cs.fontFamily,cs.fontSize,cs.fontWeight,cs.lineHeight];
                            }""")
                            self.assertEqual(style[2],'400')
                            self.assertEqual((style,widths),measurements.setdefault(key,(style,widths)),(teacher,i,w))
                            self.assertEqual(style[1],'22px' if h<=540 and w>h else '24px' if w<=700 else '28px')
                            self.assertTrue(title.evaluate('''el=>{
                                const caption=el.parentElement.querySelector('.community-intro');
                                const a=el.getBoundingClientRect(),b=caption.getBoundingClientRect();
                                return b.left>=a.right+7 && b.top<a.bottom && a.top<b.bottom &&
                                    caption.scrollWidth<=caption.clientWidth+1;
                            }'''),(teacher,i,w))
                            layout=title.evaluate("""el=>{
                              const root=el.closest('section'),box=e=>e.getBoundingClientRect();
                              const heading=box(el.closest('.journal-heading')),tabs=root.querySelector('.blessing-subnav');
                              const nav=tabs.getClientRects().length?box(tabs):{left:heading.left,right:heading.right,bottom:heading.top};
                              const tools=box(root.querySelector('.journal-practice-heading,.journal-archive-tools,.beatitudes-filter-toolbar'));
                              const fields=[...root.querySelectorAll(':is(.journal-heading,.journal-archive-tools,.beatitudes-filter-toolbar) :is(button,select,input:not([type=range]))')].filter(e=>e.getClientRects().length);
                              return {edges:[heading.left-nav.left,heading.right-nav.right,tools.left-nav.left,tools.right-nav.right,box(el).left-nav.left],
                                      start:heading.top-nav.bottom,first:Math.min(...fields.map(e=>box(e).top))-nav.bottom,
                                      tools:tools.top-nav.bottom,heights:fields.map(e=>box(e).height),
                                      content:root.querySelector('.journal-list,.diary-feed-post')?.getBoundingClientRect().top-nav.bottom,
                                      overflow:root.scrollWidth>root.clientWidth+1||fields.some(e=>e.scrollWidth>e.clientWidth+2)};
                            }""")
                            self.assertFalse(layout['overflow'],(teacher,i,w,layout))
                            self.assertTrue(all(abs(x)<=1 for x in layout['edges']),(teacher,i,w,layout))
                            self.assertTrue(all(abs(x-44)<=1 for x in layout['heights']),(teacher,i,w,layout))
                            # Narrow layouts have actions below the heading, desktop has one common tools row.
                            position=(layout['start'],layout['tools' if w>760 else 'first'])
                            self.assertEqual(position,geometry.setdefault(key,position),(teacher,i,w,layout))
                            if i and w>760:
                                self.assertAlmostEqual(layout['content'],geometry.setdefault(('body',w),layout['content']),delta=1)
                            if i==0:
                                self.assert_editor_music_aligned(page)
                                credit=page.locator('.journal-song-credit')
                                expect(credit).to_contain_text('Kevin MacLeod')
                                expect(credit).to_have_css('text-align','start' if page.viewport_size['width']<600 else 'end')
                                if w in (1366,390):
                                    song=page.locator('.journal-practice-heading .journal-song')
                                    before=song.bounding_box()
                                    tools=page.locator('.journal-practice-heading .journal-format > summary')
                                    # Open from the start; folding and reopening leaves the song in place.
                                    tools.click()
                                    expect(page.locator('.diary-rich-toolbar')).to_be_hidden()
                                    self.assertAlmostEqual(song.bounding_box()['y'],before['y'],delta=1)
                                    tools.click()
                                    self.assert_editor_music_aligned(page)
                                    self.assertAlmostEqual(song.bounding_box()['y'],before['y'],delta=1)
                                    self.assertLess(credit.bounding_box()['y'],page.locator('.diary-rich-toolbar').bounding_box()['y'])
                            if i==0 and w in (1366,844,390):
                                focus=page.locator('.diary-editor-heading button[aria-pressed]')
                                focus.click()
                                expect(page.locator('body>header')).to_be_hidden()
                                expect(title).to_be_hidden()
                                self.assert_editor_music_aligned(page)
                                expect(page.locator('.diary-editor-heading .community-intro')).to_be_hidden()
                                editor=page.locator('#studentJournalPage .diary-rich-editor').first
                                self.assertGreaterEqual(editor.bounding_box()['height'],max(260,h*.6)-1)
                                focus.click()
                                expect(page.locator('body>header')).to_be_visible()
                                expect(title).to_be_visible()
                                expect(page.locator('.diary-editor-heading .community-intro')).to_be_visible()
                        # At 320px, larger type must wrap without hiding tab labels or splitting the ISO date.
                        page.evaluate("document.documentElement.style.setProperty('font-size','200%','important')")
                        overflow=(bar if i else tabs).evaluate("""nav=>{
                            const root=nav.closest('section');
                            return [root,nav,...nav.querySelectorAll('button'),...root.querySelectorAll('.journal-date-picker input')]
                              .filter(e=>e.scrollWidth>e.clientWidth+2||e.scrollHeight>e.clientHeight+2).map(e=>e.tagName);
                        }""")
                        self.assertEqual(overflow,[],(teacher,i,overflow))
                        if i==0:
                            self.assert_editor_music_aligned(page)
                            self.assertTrue(page.locator('.journal-date-picker>span:visible').evaluate("""e=>{
                                const text=document.createRange();text.selectNodeContents(e);
                                return text.getClientRects().length===1;
                            }"""))
                        page.evaluate("document.documentElement.style.removeProperty('font-size')")
                        if i==1 and not teacher:
                            page.evaluate(OPEN_SHARED_JOURNAL)
                            expect(page.locator('.feed-sound-toggle')).to_be_visible()
                            expect(page.locator('.diary-feed-post')).to_have_count(1)
                            expect(page.locator('.diary-feed-identity')).to_contain_text('2026-12-18')
                            card=page.locator('.diary-feed-post')
                            scrap=card.get_by_role('button',name='스크랩',exact=True)
                            expect(scrap).to_have_count(0)
                            for value in ('A calm morning.','calm'):
                                if value=='calm':
                                    card.locator('.journal-shared-text p').evaluate("""p=>{
                                        const range=document.createRange();range.setStart(p.firstChild,2);range.setEnd(p.firstChild,6);
                                        const s=getSelection();s.removeAllRanges();s.addRange(range);
                                    }""")
                                card.get_by_role('button',name='게시글 더보기').click()
                                scrap.click()
                                modal=page.locator('.notebook-save-dialog')
                                expect(modal.get_by_label('저장할 문장')).to_have_value(value)
                                modal.get_by_role('button',name='취소').click()
                    page.close()

    def test_music_genre_order_preview_and_source_recovery(self):
        """Exercise real audio decoding and clicks without contacting any providers."""
        with sync_playwright() as pw, pw.chromium.launch(headless=True,args=['--no-sandbox']) as browser:
            page=browser.new_page()
            page.set_content('<main></main>')
            for file in ('ui-controls','journal-tools','journal-card','journal-audio','journal-music'):
                page.add_script_tag(path=ROOT/'frontend/js'/(file+'.js'))
            requests=[]
            def media(route):
                requests.append(route.request.url)
                if 'wikimedia.org' in route.request.url:
                    return route.fulfill(status=503,body='unavailable')
                route.fulfill(path=ROOT/'static/journal/lasttram.mp3',content_type='audio/mpeg')
            page.route('**/*.mp3',media)
            page.route('https://embed.music.apple.com/**',lambda route:route.fulfill(
                content_type='text/html',body='<button>Play</button>'))
            page.evaluate("""()=>{
                const node=(tag,text='',cls='')=>Object.assign(document.createElement(tag),{textContent:text,className:cls});
                const b=(t,f,c)=>Object.assign(node('button',t,c),{onclick:f});
                window.studioJsonRequest=async url=>{
                    if(url.includes('trending'))return {items:[]};
                    if(url.includes('genre=piano'))return new Promise(done=>window.late=done);
                    if(url.includes('genre=classical'))throw Error('offline');
                    return {ranked:true,items:['Z','A'].map((title,i)=>({title,artist:'Test',track:'apple:'+(8100+i)}))};
                };
                const prefs={recent:['blueink','usuan1600054']};
                window.picker=journalMusic(node,b,{track:'apple:8100'},()=>{},()=>true,()=>'jazz',
                    {get:(key,fallback)=>prefs[key]??fallback,set:(key,value)=>prefs[key]=value});
                document.querySelector('main').append(picker.toggle,picker.panel);
                picker.toggle.click();
            }""")
            sheet=page.locator('.music-sheet')
            sheet.get_by_role('button',name='Trending Now',exact=True).click()
            expect(sheet.get_by_role('status')).to_contain_text('현재 순위를 확인할 수 없어요')
            sheet.get_by_role('button',name='All',exact=True).click()
            genre=sheet.get_by_label('음악 장르')
            genre.select_option('piano')
            page.wait_for_function('!!window.late')
            genre.select_option('jazz')
            titles=sheet.locator('.music-list .music-copy strong')
            expect(titles.first).to_have_text('Z')
            page.evaluate('late({items:[]})')
            self.assertEqual(titles.all_text_contents()[:4],['Z','A','Local Forecast - Elevator','Lobby Time'])
            note=sheet.locator('.music-note').first
            note.click()
            expect(sheet.locator('iframe')).to_have_attribute('src','https://embed.music.apple.com/us/song/8100')
            expect(note).to_have_attribute('aria-expanded','true')
            first=sheet.locator('.music-list .music-play').first
            first.click()
            expect(sheet.locator('iframe')).to_have_count(0)
            expect(first).to_have_attribute('aria-pressed','true')
            page.wait_for_function("()=>{const a=document.querySelector('audio');return a.currentTime>0.1&&a.volume>0}")
            self.assertEqual(len(requests),2)
            self.assertIn('Local_Forecast_-_Elevator_%28ISRC_USUAN1300012%29.mp3',requests[0])
            self.assertIn('Local%20Forecast%20-%20Elevator.mp3',requests[1])
            first.click()
            expect(page.locator('audio')).to_have_js_property('paused',True)
            genre.select_option('classical')
            expect(titles.first).to_be_visible()
            expect(sheet.get_by_role('status')).to_have_text('offline')
            sheet.get_by_role('button',name='Studio',exact=True).click()
            genre.select_option('jazz')
            expect(titles.first).to_have_text('Local Forecast - Elevator')
            sheet.get_by_role('button',name='Recent',exact=True).click()
            expect(titles).to_have_text(['Blue Ink','Lobby Time'])
            self.assertEqual(page.evaluate('picker.selection'),{'track':'apple:8100'})
            # Replacing an Apple attachment must leave exactly one control. Reopening
            # and canceling the picker must preserve the existing credit and button.
            sheet.get_by_role('button',name='Lobby Time 선택',exact=True).click()
            expect(sheet).to_be_hidden()
            player=page.locator('.journal-music > .journal-music-player')
            credit=page.locator('.journal-song-credit a').first
            expect(player).to_have_count(1)
            expect(player).to_have_text('Lobby Time')
            expect(page.locator('iframe')).to_have_count(0)
            expect(credit).to_have_text('Kevin MacLeod')
            play=player.get_by_role('button',name='Lobby Time 미리 듣기',exact=True)
            play.click()
            expect(player.locator('.journal-song')).to_have_attribute('aria-pressed','true')
            expect(sheet).to_be_hidden()
            player.get_by_role('button',name='Lobby Time 일시정지',exact=True).click()
            expect(page.locator('audio')).to_have_js_property('paused',True)
            nodes=[player.element_handle(),credit.element_handle()]
            change=page.get_by_role('button',name='Lobby Time',exact=True)
            change.click()
            sheet.locator('.music-cancel').click()
            expect(sheet).to_be_hidden()
            self.assertTrue(all(el.evaluate('e=>e.isConnected') for el in nodes))
            change.click()
            sheet.locator('.music-remove').click()
            expect(player).to_have_count(0)
            expect(credit).to_have_count(0)
            expect(page.get_by_role('button',name='음악',exact=True)).to_be_focused()
            self.assertEqual(page.evaluate('picker.selection'),{})

    @contextmanager
    def shared_journal_people(self, app_marker=False):
        """Two members and the teacher on a disposable studio with one shared entry."""
        import time
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            studio.app.test_client().get('/api/diary/community?page=1')
            day=studio.now().date().isoformat()
            with studio.db() as c:
                for ident,name in (('writer','Mina'),('reader','June')):
                    c.execute('INSERT INTO students(id,name,english_first_name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?,?)',
                              (ident,name,name,ident+'@example.invalid','','unused',time.time(),1,studio.POLICY_VERSION))
                c.execute("INSERT INTO private_diary(owner,day,original,updated,completed_at) VALUES('writer',?,'A stranger held the door for me today.',?,?)",(day,day,day))
                c.execute("INSERT INTO diary_sharing VALUES('writer',?,'member_only',?)",(day,day))
                c.execute("INSERT INTO diary_member_publications VALUES('writer',?)",(day,))
                c.execute("INSERT INTO diary_comments VALUES('c1','writer',?,'writer','Thank you for reading!',?)",(day,day))
            with pw.chromium.launch(headless=True,args=['--no-sandbox']) as browser:
                def visit(person,path='/?page=seven-days-beatitudes',width=390):
                    client=studio.app.test_client()
                    extra={'user_agent':'Mozilla/5.0 (Linux; Android 16) BlissfulStudioApp/1.0'} if app_marker else {}
                    context=browser.new_context(service_workers='block',viewport=dict(width=width,height=844),**extra)
                    if person:
                        with client.session_transaction() as session:
                            session.update(dict(teacher=True,review_scope=False) if person=='teacher' else dict(student_id=person,student_version=0,review_scope=False))
                        cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
                        context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                    page=context.new_page()
                    page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                    page.goto(origin+path,wait_until='domcontentloaded')
                    page.wait_for_function("()=>typeof sessionReady!=='undefined'&&sessionReady")
                    if person!='teacher' and 'seven-days' in path:page.evaluate(OPEN_SHARED_JOURNAL)
                    return page
                yield studio,visit

    def test_a_card_is_the_page_as_it_was_written(self):
        """Paper and stickers stand on the card where they stood in the editor, and never on the words."""
        text="Today is New Year's Eve.\nThis year feels like it has passed so fast.\nLooking back I don't know how it went by like a blink of an eye.\nI hope 2027 is also full of love and blessing.\nI hope to grow as a more loving, more forgiving and more generous person."
        shape="""e=>{const o=e.getBoundingClientRect(),f=e.querySelector('.diary-rich-editor,.journal-rich-fragment'),w=document.createTreeWalker(f,4),r=document.createRange();let words=[];
            for(let n;n=w.nextNode();)if(!n.parentElement.closest('[data-journal-sticker]')){r.selectNodeContents(n);words.push(...r.getClientRects())}
            const marks=[...f.querySelectorAll('[data-journal-placement]')].map(m=>m.getBoundingClientRect());
            return {width:f.getBoundingClientRect().width,words:[words[0].left-o.left,words[0].top-o.top],marks:marks.map(m=>[m.left+m.width/2-o.left,m.top+m.height/2-o.top]),
                over:marks.filter(m=>words.some(t=>t.left<m.right-2&&t.right>m.left+2&&t.top<m.bottom-2&&t.bottom>m.top+2)).length}}"""
        with self.shared_journal_people() as (studio,visit):
            page=visit('reader');page.evaluate("view('studentJournalPage')")
            editor=page.locator('#studentJournalPage .diary-rich-editor').first;expect(editor).to_be_visible()
            page.evaluate("Element.prototype.setPointerCapture=()=>{}")
            editor.evaluate("(e,t)=>{e.innerHTML=t.split('\\n').map(x=>'<div>'+x+'</div>').join('');e.dispatchEvent(new InputEvent('input',{bubbles:true}))}",text)
            page.get_by_role('button',name='다꾸',exact=True).click()
            page.locator('.journal-set-option').filter(has_text='공부 노트').click()
            expect(editor.locator('[data-journal-placement]').first).to_be_visible();page.keyboard.press('Escape')
            pencil=editor.locator('[data-journal-sticker=pencil]');pencil.evaluate("e=>e.scrollIntoView({block:'center'})")
            # A sticker follows the finger from its first touch, and the page stays where it is.
            touch=page.context.new_cdp_session(page);touch.send('Emulation.setTouchEmulationEnabled',dict(enabled=True))
            old,at=pencil.bounding_box(),page.evaluate('scrollY');x,y=old['x']+old['width']/2,old['y']+old['height']/2
            touch.send('Input.dispatchTouchEvent',dict(type='touchStart',touchPoints=[dict(x=x,y=y)]))
            for n in range(1,7):touch.send('Input.dispatchTouchEvent',dict(type='touchMove',touchPoints=[dict(x=x-5*n,y=y)]))
            touch.send('Input.dispatchTouchEvent',dict(type='touchEnd',touchPoints=[]))
            self.assertAlmostEqual(pencil.bounding_box()['x'],old['x']-30,delta=4);self.assertEqual(page.evaluate('scrollY'),at)
            for width in (320,384,412):
                page.set_viewport_size(dict(width=width,height=844));page.wait_for_timeout(200)
                written=page.locator('#studentJournalPage .diary-rich-wrap').first.evaluate(shape)
                rich=editor.evaluate("e=>{const c=e.cloneNode(true);c.querySelectorAll('.journal-sticker-resize').forEach(x=>x.remove());return c.innerHTML}")
                layout=editor.evaluate("e=>e.closest('[data-journal-layout]')?.dataset.journalLayout||'ringnote'")
                other=visit('reader',width=width)
                other.route('**/api/diary/community?*',lambda r:r.fulfill(json=dict(has_more=False,items=[dict(post_key='a'*64,day='2026-12-23',topic='Eve',text=text,corrected=text,
                    display_name='Mina',author_name='Mina',likes=0,comments=0,journal_rich=[rich,''],card_design=dict(layout=layout))])))
                other.evaluate('studioSevenBeatitudes.load()')
                card=other.locator('#sevenBeatitudesFeed .journal-shared-text').first;expect(card.locator('[data-journal-placement]').first).to_be_attached()
                other.wait_for_timeout(300);shown=card.evaluate(shape)
                self.assertEqual(len(shown['marks']),len(written['marks']));self.assertEqual(shown['over'],0,(width,shown))
                # The same room for words, so every line turns at the same place.
                self.assertAlmostEqual(shown['width'],written['width'],delta=.1)
                for a,b in zip([written['words'],*written['marks']],[shown['words'],*shown['marks']]):
                    for p,q in zip(a,b):self.assertAlmostEqual(p,q,delta=4,msg=(width,written,shown))
                other.close()

    def test_an_android_phone_asks_where_to_look_for_a_photo(self):
        """With only image/* Android opens one photo app; a wider list shows the gallery, camera and files too."""
        for app in (False,True):
            with self.shared_journal_people(app_marker=app) as (studio,visit):
                page=visit('reader');page.evaluate("view('studentJournalPage')")
                with page.expect_file_chooser() as chooser:page.locator('#studentJournalPage').get_by_role('button',name='사진',exact=True).first.click()
                self.assertEqual(chooser.value.element.get_attribute('accept'),'image/*,application/octet-stream' if app else 'image/*')

    def test_comment_box_stays_above_the_phone_keyboard(self):
        with self.shared_journal_people() as (studio,visit):
            page=visit('reader')
            self.assertIn('interactive-widget=resizes-content',page.locator('meta[name=viewport]').get_attribute('content'))
            page.locator('#sevenBeatitudesFeed button[aria-label^="댓글"]').first.click()
            box=page.locator('.comment-window textarea')
            expect(box).to_be_visible()
            page.evaluate("Promise.all(document.querySelector('.comment-window').getAnimations().map(a=>a.finished))")
            self.assertAlmostEqual(page.locator('.comment-window').evaluate('e=>e.getBoundingClientRect().bottom'),844,delta=1)
            box.click()
            # A keyboard that covers the page instead of resizing it. The browser bar has come
            # back, so the page is measured 56px shorter than the space the sheet is placed in.
            for seen,offset in ((380,0),(380,40),(250,0)):
                page.evaluate('''([height,offsetTop])=>{
                    Object.defineProperties(visualViewport,{height:{configurable:true,value:height},offsetTop:{configurable:true,value:offsetTop}});
                    Object.defineProperty(window,'innerHeight',{configurable:true,value:788});
                    visualViewport.dispatchEvent(new Event('resize'))}''',[seen,offset])
                sheet,field=page.evaluate("['.comment-window','.comment-window textarea'].map(s=>{const r=document.querySelector(s).getBoundingClientRect();return [r.top,r.bottom]})")
                self.assertAlmostEqual(sheet[1],seen+offset,delta=1)
                self.assertGreaterEqual(sheet[0],offset)
                self.assertLessEqual(field[1],seen+offset)
                self.assertGreater(field[0],offset)
            # A keyboard that resizes the page.
            page.reload();page.wait_for_function("()=>typeof sessionReady!=='undefined'&&sessionReady")
            page.evaluate(OPEN_SHARED_JOURNAL)
            page.locator('#sevenBeatitudesFeed button[aria-label^="댓글"]').first.click()
            box.click();page.set_viewport_size(dict(width=390,height=400))
            page.wait_for_function("document.querySelector('.comment-window').getBoundingClientRect().bottom<=401")
            expect(box).to_be_focused()
            self.assertLessEqual(box.evaluate('e=>e.getBoundingClientRect().bottom'),400)

    def capture(self,page,name):
        if SCREENSHOTS:
            page.screenshot(path=str(Path(SCREENSHOTS)/(name+'.png')))

    def test_visitors_read_every_public_entry_and_try_member_screens_with_samples(self):
        from datetime import timedelta
        with self.shared_journal_people() as (studio,visit):
            with studio.db() as c:
                for back in range(1,24):
                    day=(studio.now().date()-timedelta(days=back)).isoformat()
                    c.execute('INSERT INTO private_diary(owner,day,original,updated,completed_at) VALUES(?,?,?,?,?)',('writer',day,f'Public entry {back}.',day,day))
                    c.execute("INSERT INTO diary_sharing VALUES('writer',?,'public',?)",(day,day))
                    c.execute("INSERT INTO diary_member_publications VALUES('writer',?)",(day,))
                c.execute("INSERT INTO shared_notes VALUES('writer','mistake','public'),('writer','vocab','members')")
                for kind,payload in (('mistake',dict(before='I go home yesterday.',after='I went home yesterday.')),('vocab',dict(expression='members only word',meaning='x'))):
                    c.execute('INSERT INTO studio_items(id,owner,kind,created,payload) VALUES(?,?,?,?,?)',('note-'+kind,'writer',kind,1,json.dumps(payload)))
            page=visit('','/?page=home')
            page.evaluate("view('sevenBeatitudes')")
            posts=page.locator('#sevenBeatitudesFeed .diary-feed-post')
            expect(posts).to_have_count(20)
            page.locator('#sevenBeatitudesMore').click()
            expect(posts).to_have_count(23)
            # Each entry keeps the audience its writer chose, and a visitor gets no control over it.
            self.assertNotIn('A stranger held the door',page.locator('#sevenBeatitudesFeed').inner_text())
            self.assertEqual(page.locator('.diary-feed-edit').count(),0)
            page.evaluate("view('sharedNotesPage')")
            notes=page.locator('#sharedNotesPage')
            expect(notes).to_contain_text('I went home yesterday.')
            notes.get_by_role('tab',name='단어장').click()
            expect(notes).to_contain_text('아직 공유된')
            self.assertNotIn('members only word',notes.inner_text())
            for width in (320,390,1366):
                page=visit('','/?page=home',width)
                # A phone's row holds the services and 로그인, and 나의 학습 moves into ☰ where there is no room.
                for control in ('#dailyNav','#favbreadNav','#headerStudentSignIn'):
                    expect(page.locator(control)).to_be_visible()
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'),0)
                if not page.locator('#studentNav').is_visible():
                    page.locator('#studioHeaderMenuToggle').click()
                    page.locator('.studio-adaptive-menu').get_by_role('button',name='나의 학습',exact=True).click()
                else:page.locator('#studentNav').click()
                # The learning item stays on the real homepage instead of opening a sample student.
                expect(page.locator('#account')).to_be_visible()
                self.assertNotIn('/explore',page.url)
                self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'),0)
                page=visit('','/explore',width)
                bar=page.locator('.visitor-sample-bar')
                expect(bar).to_be_visible()
                self.capture(page,'explore-'+str(width))
            for control,view in (('#bookNav','student'),('수강권 충전','passes'),('프로필','profile'),('#studentNav','myLessons')):
                if control.startswith('#'):page.locator(control).click()
                else:
                    # Passes and the member's own page are in ☰.
                    page.locator('#studioHeaderMenuToggle').click()
                    page.locator('.studio-adaptive-menu').get_by_role('button',name=control,exact=True).click()
                page.wait_for_function('id=>currentStudioView===id',arg=view)
            for private in ('writer@example.invalid','Public entry','A stranger held the door'):
                self.assertNotIn(private,page.content())
            bar.get_by_role('link',name='가입하기').click()
            page.wait_for_url('**page=signup**')

    def test_the_number_beside_the_heart_lists_who_liked_an_entry(self):
        with self.shared_journal_people() as (studio,visit):
            page=visit('reader')
            post=page.locator('.diary-feed-post')
            count=post.locator('.diary-feed-like-count')
            expect(count).to_be_disabled()
            post.get_by_role('button',name='좋아요 · 0',exact=True).click()
            expect(count).to_have_text('1')
            rows=post.locator('.diary-liker')
            expect(rows).to_have_count(0)
            count.click()
            expect(rows).to_have_text(['June (나)'])
            expect(count).to_have_attribute('aria-expanded','true')
            # Taking the like back empties and closes the list.
            post.get_by_role('button',name='좋아요 취소 · 1',exact=True).click()
            expect(count).to_be_disabled()
            expect(post.locator('.diary-likers')).to_be_hidden()
            post.get_by_role('button',name='좋아요 · 0',exact=True).click()
            expect(count).to_have_text('1')
            own=visit('writer')
            post=own.locator('.diary-feed-post')
            count=post.locator('.diary-feed-like-count')
            count.click()
            row=post.locator('.diary-liker')
            expect(row.locator('strong')).to_have_text('June')
            for width in (320,390,1366):
                own.set_viewport_size(dict(width=width,height=844))
                self.assertTrue(post.evaluate('''e=>{
                    const box=s=>e.querySelector(s).getBoundingClientRect(),card=e.getBoundingClientRect();
                    const heart=box('.diary-feed-reaction svg'),number=box('.diary-feed-like-count'),list=box('.diary-likers'),talk=box('.diary-feed-reaction[aria-expanded]');
                    return number.height>=44&&number.left>=heart.right&&number.right<=talk.left+1&&list.top>=number.bottom-1&&
                        list.left>=card.left&&list.right<=card.right+1&&e.scrollWidth<=e.clientWidth+1&&
                        e.querySelector('.diary-liker').offsetHeight<=48;
                }'''),width)
                row.evaluate("e=>e.scrollIntoView({block:'center'})")
                self.capture(own,'likers-'+str(width))
            row.get_by_role('button',name='June 팔로우',exact=True).click()
            # June has never opened a garden, so it is not open to others yet and the follow waits. Opening it lets the request in.
            expect(row.get_by_role('button')).to_have_attribute('data-follow','requested')
            page.evaluate("studioJsonRequest('friends',{action:'scope',audience:'public'})")
            self.assertEqual(own.evaluate("async()=>(await studioJsonRequest('friends',{action:'list'})).people[0].state"),'following')
            count.click()
            expect(post.locator('.diary-likers')).to_be_hidden()
            # A visitor never gets the names.
            self.assertEqual(studio.app.test_client().post('/api/friends',json=dict(action='likers',post='0'*64),headers={'X-Booking-Request':'1'}).status_code,403)

    def test_members_report_in_place_and_the_teacher_decides(self):
        with self.shared_journal_people() as (studio,visit):
            page=visit('reader')
            post=page.locator('.diary-feed-post')
            post.get_by_role('button',name='게시글 더보기').click()
            self.capture(page,'report-menu')
            post.get_by_role('button',name='게시글 신고').click()
            form=post.locator('.diary-report-form')
            expect(form.get_by_label('신고 이유')).to_be_focused()
            for width in (320,390,1366):
                page.set_viewport_size(dict(width=width,height=844))
                self.assertTrue(form.evaluate("""f=>{
                    const r=f.getBoundingClientRect(),p=f.closest('article').getBoundingClientRect();
                    return r.left>=p.left&&r.right<=p.right+1&&f.scrollWidth<=f.clientWidth+1&&
                        [...f.querySelectorAll('button')].every(b=>b.offsetHeight>=44&&b.scrollWidth<=b.clientWidth+1);
                }"""),width)
            page.set_viewport_size(dict(width=390,height=844))
            form.locator('select').evaluate("s=>{s.value='abuse';s.dispatchEvent(new Event('change',{bubbles:true}))}")
            self.capture(page,'report-form')
            form.get_by_role('button',name='신고하기').click()
            expect(form).to_have_text('신고가 접수되었어요. 확인 후 처리할게요.')
            post.locator('.diary-feed-reaction').nth(1).click()
            window=page.get_by_role('dialog',name='댓글');window.get_by_role('button',name='Mina 댓글 신고').click()
            comment=window.locator('.diary-report-form')
            comment.locator('select').evaluate("s=>{s.value='spam';s.dispatchEvent(new Event('change',{bubbles:true}))}")
            comment.get_by_role('button',name='신고하기').click()
            expect(comment).to_have_text('신고가 접수되었어요. 확인 후 처리할게요.')
            self.capture(page,'report-done')
            # The writer sees no report control on their own entry and no report list.
            own=visit('writer')
            expect(own.locator('.diary-feed-post')).to_be_visible()
            own.get_by_role('button',name='게시글 더보기').click()
            expect(own.get_by_role('button',name='게시글 신고')).to_have_count(0)
            expect(own.locator('.diary-reports')).to_be_hidden()
            for width in (390,1366):
                teacher=visit('teacher',width=width)
                reports=teacher.locator('.diary-reports')
                expect(reports.locator('.diary-report-row')).to_have_count(2)
                self.assertTrue(reports.evaluate("e=>e.scrollWidth<=e.clientWidth+1&&[...e.querySelectorAll('button')].every(b=>b.offsetHeight>=44)"))
                self.capture(teacher,'report-teacher-'+str(width))
            teacher.on('dialog',lambda d:d.accept())
            reports.get_by_role('button',name='유지').last.click()
            expect(reports.locator('.diary-report-row')).to_have_count(1)
            reports.locator('.diary-report-remove').click()
            expect(reports).to_be_hidden()
            with studio.db() as c:
                self.assertEqual(c.execute('SELECT COUNT(*) FROM diary_reports WHERE resolved_at IS NULL').fetchone()[0],0)

    def test_store_app_has_no_purchase_path_and_the_website_keeps_it(self):
        with self.shared_journal_people(app_marker=True) as (studio,visit):
            page=visit('reader','/?page=passes')
            expect(page.locator('#passes')).to_be_visible()
            expect(page.locator('#passes .pass-page-title')).to_have_text('수강권')
            expect(page.locator('[data-web-purchase]:visible')).to_have_count(0)
            expect(page.locator('#buyBundle')).to_be_hidden()
            self.capture(page,'app-passes')
            page.evaluate("beginPassCheckout({n:50,q:4})")
            self.assertEqual(page.evaluate('currentStudioView'),'passes')
            page.evaluate("view('orderReceived')")
            self.assertEqual(page.evaluate('currentStudioView'),'profile')
            page.evaluate("view('student')")
            expect(page.locator('#bookingBuyPass')).to_be_hidden()
            expect(page.locator('#pay')).to_be_disabled()
            self.assertNotIn('충전',page.locator('#student').inner_text())
            self.capture(page,'app-booking')
            guest=visit('','/')
            expect(guest.locator('#guestIntro')).to_be_visible()
            expect(guest.locator('#guestTrialOpen')).to_be_hidden()
            guest.evaluate('openGuestTrial()')
            self.assertEqual(guest.evaluate('currentStudioView'),'account')
            guest.evaluate("openGuestTrial('booking')")
            expect(guest.locator('#guestTrialPage')).to_be_visible()
            expect(guest.locator('#guestHistoryOpen')).to_be_hidden()
            self.capture(guest,'app-guest')
        with self.shared_journal_people() as (studio,visit):
            page=visit('reader','/?page=passes')
            expect(page.locator('#passes .pass-page-title')).to_have_text('수강권 충전')
            expect(page.locator('#buyBundle')).to_be_visible()
            page.evaluate("view('student')")
            expect(page.locator('#bookingBuyPass')).to_be_visible()

    def test_store_app_shows_every_learning_screen_the_website_has(self):
        """The app may leave out purchases only. Learning screens keep every control."""
        def controls(page):
            return page.evaluate("""()=>[...document.querySelectorAll(':is(main.wrap,#serviceHeaderBrand) :is(button,summary,select,input,textarea,[role=tab])')]
                .filter(e=>e.checkVisibility({visibilityProperty:true})).map(e=>e.tagName+'|'+(e.id||e.getAttribute('aria-label')||e.innerText.trim()))""")
        def settled(page):
            # A busy machine can take longer than any fixed pause: wait until the controls stop changing.
            last,same=controls(page),0
            for _ in range(40):
                page.wait_for_timeout(200)
                now=controls(page)
                same=same+1 if now==last else 0
                last=now
                if same==3: break
            return last
        views=('studentJournalPage','teacherReaderPage','studentMaterialsPage','sevenBeatitudes',
               'favbreadPage','dailyBeatitudes')
        seen={}
        for app in (False,True):
            with self.shared_journal_people(app_marker=app) as (studio,visit):
                page=visit('reader','/?page=my-lessons')
                errors=[]
                page.on('pageerror',lambda e:errors.append(str(e)))
                expect(page.locator('#gardenArt')).to_be_visible()
                # These two appear only after the member's diary and Reader access are known.
                for ready in ('#todayBlessingOpen','#studentReaderOpen'):
                    expect(page.locator(ready)).to_be_visible(timeout=20000)
                screens=seen[app]={}
                for tab in ('#journeyTab','#vocabTab','[data-notebook-pane=notes]','[data-notebook-pane=vocab]',
                            '[data-notebook-pane=scrap]','#myMistakesOpen','#lessonNotesOpen','#speakingSimulationTab'):
                    page.evaluate("view('myLessons')")
                    if tab.startswith('[') or tab in ('#myMistakesOpen','#lessonNotesOpen'):
                        page.locator('#vocabTab').dispatch_event('click')
                    page.locator(tab).dispatch_event('click')
                    screens[tab]=settled(page)
                    page.evaluate("document.querySelectorAll('dialog[open]').forEach(d=>d.close())")
                self.capture(page,'app-learning' if app else 'web-learning')
                for name in views:
                    page.evaluate("id=>view(id)",name)
                    self.assertEqual(page.evaluate('currentStudioView'),'sevenBeatitudes' if name=='neighborsPage' else name)
                    screens[name]=settled(page)
                    self.assertTrue(screens[name],name)
                    self.capture(page,('app-' if app else 'web-')+name)
                self.assertFalse(errors)
        for name,web in seen[False].items():
            with self.subTest(screen=name):
                self.assertEqual(seen[True][name],web)

    def test_store_app_points_social_members_to_an_app_password(self):
        with self.shared_journal_people(app_marker=True) as (studio,visit):
            page=visit('','/?page=login')
            page.evaluate("config.socialProviders=['google','kakao','naver'];studentSocial.render()")
            expect(page.locator('#socialChoices')).to_be_hidden()
            expect(page.locator('#socialAppNote')).to_be_visible()
            expect(page.get_by_role('button',name='비밀번호 찾기')).to_be_visible()
            self.assertLessEqual(page.evaluate('document.documentElement.scrollWidth-innerWidth'),0)
            self.capture(page,'app-login')
        with self.shared_journal_people() as (studio,visit):
            page=visit('','/?page=login')
            page.evaluate("config.socialProviders=['google','kakao','naver'];studentSocial.render()")
            expect(page.locator('#socialChoices')).to_be_visible()
            expect(page.locator('#socialAppNote')).to_be_hidden()

    def test_community_topic_translation_uses_the_full_width_below_the_question(self):
        from datetime import datetime, timedelta
        topic='When an unexpected chaos strikes your day, what is your reaction? How do you choose gratefulness in times of hardship?'
        hint='행복은 일어나는 게 아니라 만들어 내는 거라는 말에 동의하시나요?'
        example='My best way to stay grateful is reminding myself how everything in the world can be flip sides of a coin.'
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            studio.app.test_client().get('/api/diary/community?page=1') # Creates the diary tables.
            with studio.db() as c:
                # Cover both sides of midnight in either server time zone.
                for offset in (-1,0,1):
                    c.execute('INSERT OR REPLACE INTO diary_topics(day,topic,hint,example,updated) VALUES(?,?,?,?,?)',
                              ((datetime.now()+timedelta(days=offset)).strftime('%Y-%m-%d'),topic,hint,example,'1'))
            with pw.chromium.launch(headless=True,args=['--no-sandbox']) as browser:
                page=browser.new_page(service_workers='block')
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                # Only the studio still reads the board.
                client=studio.app.test_client()
                with client.session_transaction() as session:session.update(teacher=True,review_scope=False)
                cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.goto(origin+'/?page=seven-days-beatitudes')
                card=page.locator('#sevenBeatitudesTopic')
                expect(card.get_by_role('heading',name=topic)).to_be_visible()
                for width,height,font in ((320,640,'125%'),(360,772,''),(844,390,''),(1366,850,'')):
                    page.set_viewport_size(dict(width=width,height=height))
                    page.evaluate('f=>document.documentElement.style.fontSize=f',font)
                    # English only at first. The sample answer never appears, even when unfolded.
                    fold=card.locator('.studio-fold')
                    expect(fold).to_have_attribute('aria-expanded','false')
                    expect(card.get_by_text(hint)).to_be_hidden()
                    fold.click()
                    expect(card.get_by_text(hint)).to_be_visible()
                    expect(card).not_to_contain_text(example)
                    self.assertTrue(card.evaluate("""el=>{
                        const [title,hint]=['h3','.community-topic-hint'].map(s=>el.querySelector(s).getBoundingClientRect());
                        return hint.top>=title.bottom&&Math.abs(hint.left-title.left)<=1&&el.scrollWidth<=el.clientWidth+1;
                    }"""),width)
                    fold.click()

    def test_topic_and_free_journals_name_themselves_and_open_at_the_top(self):
        import re, time
        from studio_diary_schema import ensure_diary_schema
        topic='What are you grateful for today?'
        with self.studio_server() as (studio,origin), sync_playwright() as pw:
            today=studio.now().date()
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('titles','Student','titles@example.org','','unused',time.time(),1,studio.POLICY_VERSION))
                ensure_diary_schema(c)
                c.execute('INSERT INTO diary_topics VALUES(?,?,?,?,?)',(today.isoformat(),topic,'감사한 일은?','My family.','1'))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='titles',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True) as browser:
                page=browser.new_page(service_workers='block',viewport=dict(width=390,height=700))
                page.context.add_cookies([dict(name=cookie.key,value=cookie.value,url=origin)])
                page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                page.goto(origin+'/?page=seven-days-beatitudes',wait_until='domcontentloaded')
                title=page.get_by_label('Title (Topic)',exact=True)
                editor=page.get_by_role('textbox',name='영어 일기')
                modes=page.locator('.journal-writing-modes')
                def write(text):
                    editor.fill(text)
                    page.get_by_label('공개 범위',exact=True).select_option('private')
                    page.locator('.diary-publish-button').click()
                    expect(page.locator('.journal-published')).to_contain_text('저장되었습니다')
                # Favbread is every shared journal; its topic opens the editor.
                expect(page.locator('#sevenBeatitudes')).to_be_visible()
                page.evaluate("view('studentJournalPage',false,{journalPane:{mode:'topic',day:today()}})")
                # The teacher's example sentence starts the title. The writing stays empty.
                expect(title).to_have_value('My family.')
                expect(editor).to_have_text('')
                modes.get_by_role('button',name='자유 주제',exact=True).click()
                expect(title).to_have_value('')
                # Free writing has no use for the topic. Choosing the topic brings the card back.
                card=page.locator('.diary-topic-box')
                question=card.locator('.journal-prompt')
                expect(card).to_be_hidden()
                modes.get_by_role('button',name='오늘의 주제',exact=True).click()
                expect(question).to_be_visible()
                card.locator(':scope>summary').click()
                expect(card.locator('.journal-topic-example')).to_be_visible()
                modes.get_by_role('button',name='자유 주제',exact=True).click()
                expect(card).to_have_js_property('open',False)
                expect(card).to_be_hidden()
                page.set_viewport_size(dict(width=1280,height=700))
                modes.get_by_role('button',name='오늘의 주제',exact=True).click()
                expect(question).to_be_visible()
                expect(title).to_have_value('My family.')
                for width in (320,390,768,1024,1280,1900):
                    page.set_viewport_size(dict(width=width,height=700))
                    boxes=modes.locator('button').evaluate_all('''items=>items.map(e=>{const r=e.getBoundingClientRect(),t=document.createRange();
                        t.selectNodeContents(e);return [r.top,r.right,r.left,r.height,e.scrollWidth-e.clientWidth,t.getClientRects().length]})''')
                    a,b=boxes
                    self.assertTrue(abs(a[0]-b[0])<=1 and a[1]<=b[2]+1 and a[3]==b[3],(width,boxes))
                    self.assertTrue(all(x[4]<=1 and x[5]==1 for x in boxes),(width,boxes))
                page.set_viewport_size(dict(width=390,height=700))
                title.fill(topic+' My garden.')
                write('My garden is green. '*60)
                page.get_by_role('button',name='새 일기',exact=True).first.click()
                expect(title).to_have_value('')
                modes.get_by_role('button',name='자유 주제',exact=True).click()
                write('A quiet evening.')
                # Every save ends at the list, whose own menu starts the next entry.
                page.locator('.journal-card-heading').first.click()
                page.wait_for_function("()=>document.querySelector('.diary-title-field textarea')?.value.includes('Reflection')")
                named=f'{today:%B} {today.day}, {today.year} Reflection'
                expect(title).to_have_value(named)
                rows=client.get('/api/student/diary').json['items']
                self.assertCountEqual([(r['custom_title'],bool(r.get('free_topic'))) for r in rows],[(topic+' My garden.',False),(named,True)])
                # A day without a topic has nothing to choose, so the paper takes the full width.
                page.get_by_label('일기 날짜',exact=True).fill('2026-01-05')
                expect(modes).to_be_hidden()
                write('An old memory.')
                page.locator('.journal-row').filter(has_text='An old memory.').locator('.journal-card-heading').click()
                expect(title).to_have_value('January 5, 2026 Reflection')
                # Reopening keeps the saved title, hides the choice and starts at the top.
                page.get_by_role('button',name=re.compile('내 일기장')).first.click()
                last=page.locator('.journal-row').filter(has_text='My garden.')
                # Gallery cards in one row share the heading's height, the writing's start and the bottom edge.
                page.set_viewport_size(dict(width=1280,height=700))
                page.locator('.journal-archive-tools').get_by_role('button',name='갤러리',exact=True).click()
                self.assertTrue(page.locator('.journal-row').evaluate_all('''rows=>{
                    const cards=rows.map(row=>[row,row.querySelector('.journal-card-heading'),row.querySelector('.journal-card-body')].map(e=>e.getBoundingClientRect()));
                    const [a,b]=cards,same=(x,y)=>Math.abs(x-y)<=1;
                    return same(a[0].top,b[0].top)&&same(a[0].bottom,b[0].bottom)&&same(a[1].bottom,b[1].bottom)&&same(a[2].top,b[2].top)&&
                        cards.every(([card,head])=>same(head.width,card.width-2));
                }'''))
                page.locator('.journal-archive-tools').get_by_role('button',name='목록',exact=True).click()
                page.set_viewport_size(dict(width=390,height=700))
                page.evaluate("document.querySelector('.journal-list').style.paddingTop='1200px'")
                last.scroll_into_view_if_needed()
                self.assertGreater(page.evaluate('scrollY'),300)
                last.locator('.journal-card-heading').click()
                expect(title).to_have_value(topic+' My garden.')
                expect(modes).to_be_hidden()
                page.wait_for_function('scrollY===0')

    def test_public_journal_with_apple_music_and_card(self):
        import time
        song=dict(track='apple:12345678',title='Fly Me to the Moon',artist='Frank Sinatra',art='')
        with self.studio_server() as (studio,origin), patch('studio_journal_music._catalog',return_value=[song]), sync_playwright() as pw:
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('journalist','Student','author@example.org','','unused',time.time(),1,studio.POLICY_VERSION))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session.update(student_id='journalist',student_version=0,review_scope=False)
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            with pw.chromium.launch(headless=True,args=['--no-sandbox']) as browser:
                def open_page(author=False):
                    page=browser.new_page(viewport={'width':390,'height':850},service_workers='block')
                    if author:
                        page.context.add_cookies([{'name':cookie.key,'value':cookie.value,'url':origin}])
                    page.route('**/*',lambda r:r.continue_() if r.request.url.startswith(origin+'/') else r.abort())
                    page.goto(origin,wait_until='domcontentloaded')
                    page.wait_for_function("!!window.studentJournal && student?.id==='journalist'" if author else "!!window.studioHomeCalendar")
                    return page

                page=open_page(author=True)
                page.evaluate("view('studentJournalPage')")
                button=lambda label:page.get_by_role('button',name=label,exact=True)
                page.get_by_role('textbox',name='영어 일기').fill('A walk in the garden. '*25)
                button('다꾸').click()
                button('들꽃').click()
                button('음악').click()
                sheet=page.locator('.music-sheet')
                expect(sheet.locator('.music-trending .journal-track:visible')).to_have_count(4)
                tabs=sheet.locator('.music-filters button')
                expect(tabs).to_have_text(['All','Trending Now','Apple Music','Studio','Favorites','Recent'])
                for width,height in ((320,640),(390,844),(844,390),(1366,850)):
                    page.set_viewport_size(dict(width=width,height=height))
                    self.assertTrue(tabs.evaluate_all("""buttons=>{
                        const boxes=buttons.map(b=>b.getBoundingClientRect());
                        const rows=[...new Set(boxes.map(b=>b.top))];
                        return rows.length>=2&&rows.length<=3&&
                            Math.max(...boxes.map(b=>b.width))-Math.min(...boxes.map(b=>b.width))<=1&&
                            buttons.every((b,i)=>boxes[i].height>=44 && boxes[i].width>=44 &&
                            b.scrollWidth<=b.clientWidth+1 && (!i || boxes[i-1].top<boxes[i].top ||
                            boxes[i-1].right<=boxes[i].left));
                    }"""),width)
                    self.assertTrue(sheet.evaluate('el=>el.scrollWidth<=el.clientWidth+1'),width)
                page.set_viewport_size(dict(width=320,height=640))
                page.evaluate("document.documentElement.style.fontSize='125%'")
                self.assertTrue(tabs.evaluate_all("""buttons=>{
                    const boxes=buttons.map(b=>b.getBoundingClientRect());
                    const rows=[...new Set(boxes.map(b=>b.top))];
                    return rows.length>=3&&boxes.every(b=>b.height>=44&&b.width>=44)&&
                        Math.max(...boxes.map(b=>b.width))-Math.min(...boxes.map(b=>b.width))<=1&&
                        buttons.every(b=>b.scrollWidth<=b.clientWidth+1);
                }"""))
                page.evaluate("document.documentElement.style.removeProperty('font-size')")
                page.set_viewport_size(dict(width=390,height=850))
                # Integrated path: discover a song through the new genre filter,
                # then publish the selected card and song from the same editor.
                with page.expect_response(lambda r:'/api/diary/music?' in r.url and 'q=Jazz' in r.url and r.ok):
                    sheet.get_by_label('음악 장르').select_option(label='Jazz')
                expect(sheet.get_by_label('음악 장르')).to_have_value('jazz')
                expect(sheet.locator('.journal-track').first).to_contain_text(song['title'])
                for width,height in ((320,640),(844,390),(1366,850)):
                    page.set_viewport_size({'width':width,'height':height})
                    self.assertTrue(sheet.locator('.journal-track').first.evaluate("""row=>{
                        const box=selector=>row.querySelector(selector).getBoundingClientRect();
                        const note=box('.music-note'),star=box('.music-star'),text=box('.music-copy'),pick=box('.music-pick-action');
                        return [note,star].every(b=>b.width>=44 && b.height>=44) &&
                            note.right<=text.left && text.right<=star.left && star.right<=pick.left &&
                            Math.abs(star.top+star.height/2-note.top-note.height/2)<1 &&
                            row.scrollWidth<=row.clientWidth+1;
                    }"""),width)
                page.set_viewport_size({'width':390,'height':850})
                sheet.get_by_role('button',name=song['title']+' 선택',exact=True).click()
                expect(sheet).to_be_hidden()
                button('음악').click()
                sheet.locator('.music-current-choice').click()
                for width in (320,460,1366):
                    page.set_viewport_size({'width':width,'height':850})
                    self.assertTrue(sheet.locator('.music-heading button:visible').evaluate_all("""buttons=>
                        buttons.length===2&&buttons.every(b=>{
                            const r=document.createRange();r.selectNodeContents(b);
                            return b.scrollWidth<=b.clientWidth+1 && r.getClientRects().length===1;
                        })"""),width)
                sheet.locator('.music-confirm').click()
                disclosure=page.locator('.journal-apple-toggle')
                expect(disclosure).to_have_text(song['title'])
                expect(disclosure).to_have_attribute('aria-expanded','false')
                for width,height in ((320,640),(390,850),(844,390),(1366,850)):
                    page.set_viewport_size(dict(width=width,height=height))
                    self.assert_editor_music_aligned(page)
                    disclosure.click()
                    expect(disclosure).to_have_attribute('aria-expanded','true')
                    self.assert_editor_music_aligned(page)
                    disclosure.click()
                    expect(disclosure).to_have_attribute('aria-expanded','false')
                    self.assert_editor_music_aligned(page)
                page.set_viewport_size(dict(width=390,height=850))
                page.evaluate("document.documentElement.style.setProperty('font-size','200%','important')")
                self.assert_editor_music_aligned(page)
                disclosure.focus()
                disclosure.press('Space')
                expect(disclosure).to_have_attribute('aria-expanded','true')
                self.assert_editor_music_aligned(page)
                disclosure.press('Space')
                expect(disclosure).to_have_attribute('aria-expanded','false')
                page.evaluate("document.documentElement.style.removeProperty('font-size')")
                page.set_viewport_size(dict(width=1366,height=850))
                button('Mood').click()
                button('Cozy').click()
                scope=page.get_by_label('공개 범위',exact=True)
                scope.select_option('public')
                panel=page.locator('.diary-publish-panel')
                preview=panel.locator('.journal-audience')
                expect(preview).not_to_have_attribute('open','')
                expect(panel.locator('canvas')).to_have_count(0)
                expect(button('게시하기')).to_be_visible()
                preview.locator('summary').first.click()
                expect(preview.locator('.journal-shared-text')).to_be_visible()
                expect(preview.locator('.journal-card-disclosure, canvas')).to_have_count(0)
                expect(preview.locator('.journal-preview-heading .journal-mood-badge')).to_have_text('Cozy')
                expect(panel.locator('#journalVisibilityNote')).to_contain_text('기분')
                article=preview.locator('.journal-shared-text')
                expect(article).to_have_attribute('data-journal-layout','wildflower')
                expect(article).to_have_css('border-top-style','solid')
                self.assertLessEqual(panel.bounding_box()['width'],900)
                box=page.locator('#studentJournalPage').bounding_box()
                # The journal uses the booking page width; the publish panel stays in the paper's column.
                self.assertAlmostEqual(box['width'],1366*.88,delta=2)
                self.assertAlmostEqual(box['x']+box['width']/2,683,delta=12)
                self.assertEqual(article.inner_text().strip(),('A walk in the garden. '*25).strip())
                page.set_viewport_size({'width':320,'height':850})
                self.assertTrue(panel.evaluate("p=>p.scrollWidth<=p.clientWidth && p.getBoundingClientRect().right<=innerWidth"))
                expect(panel.get_by_role('checkbox')).to_have_count(0)
                expect(panel.locator('#journalVisibilityNote')).to_contain_text('음악과 표시 이름은')
                button('게시하기').click()
                expect(page.locator('.journal-published')).to_contain_text('음악과 함께 게시했어요.')
                public=studio.app.test_client().get('/api/diary/community').json['items'][0]
                self.assertEqual(public['music']['track'],song['track'])
                self.assertEqual(public['card_design']['layout'],'wildflower')
                self.assertEqual(public['card_design']['mood'],'acoustic')
                page.locator('.journal-row .journal-card-heading').click()
                expect(scope).to_have_value('public')
                expect(disclosure).to_have_text(song['title'])
                expect(disclosure).to_have_attribute('aria-expanded','false')
                expect(page.locator('.journal-apple-attachment iframe')).to_have_count(0)
                button('게시하기').click()
                expect(page.locator('.journal-published')).to_contain_text('음악과 함께 게시했어요.')
                button('Favbread에서 보기').click()
                expect(page.locator('#sevenBeatitudes')).to_be_visible()
                title='Apple Music · '+song['title']+' · '+song['artist']
                published=page.locator('#sevenBeatitudesFeed .journal-apple-toggle')
                expect(published).to_have_attribute('aria-expanded','false')
                expect(page.locator('#sevenBeatitudesFeed .journal-apple-player iframe')).to_have_count(0)
                published.click()
                expect(page.locator('#sevenBeatitudesFeed .journal-apple-player iframe')).to_have_attribute('title',title)

                guest=open_page()
                guest.goto(origin+'/?page=neighbors',wait_until='domcontentloaded')
                guest.wait_for_function("()=>typeof sessionReady!=='undefined'&&sessionReady&&typeof studioJsonRequest==='function'&&typeof ensureStudioScripts==='function'")
                guest.evaluate(OPEN_SHARED_JOURNAL)
                post=guest.locator('.diary-feed-post')
                expect(post.locator('.journal-shared-text')).to_be_visible()
                expect(post.locator('canvas')).to_have_count(0)
                expect(post.locator('.journal-card-disclosure')).to_have_count(0)
                expect(post.locator('.journal-shared-text')).to_have_attribute('data-journal-layout','wildflower')
                badge=post.locator('.diary-feed-heading .journal-mood-badge')
                expect(badge).to_have_text('Cozy')
                expect(badge).to_have_css('background-color','rgba(0, 0, 0, 0)')
                expect(post.locator('.journal-shared-text .journal-mood-badge, h3 a .journal-mood-badge')).to_have_count(0)
                guest.set_viewport_size({'width':1366,'height':900})
                self.assertLessEqual(post.bounding_box()['width'],1280)
                self.assertLess(post.locator('.journal-shared-text').bounding_box()['width'],900)
                bounds=post.locator('.journal-shared-text').bounding_box()
                self.assertGreater(bounds['width'],0)
                self.assertLessEqual(bounds['x']+bounds['width'],post.bounding_box()['x']+post.bounding_box()['width']+1)
                # The only Play action is inside Apple's inline player.
                expect(guest.locator('.journal-sound')).to_be_hidden()
                expect(post.locator('.feed-music')).to_have_count(0)
                frame=post.locator('.diary-feed-tools .journal-apple-player iframe')
                guest_disclosure=post.locator('.journal-apple-toggle')
                expect(guest_disclosure).to_have_attribute('aria-expanded','false')
                expect(frame).to_have_count(0)
                guest_disclosure.click()
                expect(frame).to_be_visible()
                expect(frame).to_have_attribute('title',title)
                expect(frame).to_have_attribute('src','https://embed.music.apple.com/us/song/12345678')
                expect(frame).to_have_attribute('referrerpolicy','no-referrer')
                guest.keyboard.press('Escape')
                expect(frame).to_have_count(1)

                # Real owner opens exactly the published journal from its card.
                owner_post=page.locator('.diary-feed-post')
                owner_post.get_by_role('button',name='게시글 더보기').click()
                owner_post.get_by_role('button',name='게시글 수정').click()
                expect(page.get_by_role('textbox',name='영어 일기')).to_contain_text('A walk in the garden.')
                expect(disclosure).to_have_text(song['title'])
                expect(disclosure).to_have_attribute('aria-expanded','false')
                expect(page.locator('.journal-apple-attachment iframe')).to_have_count(0)
                disclosure.click()
                expect(page.locator('.journal-apple-attachment iframe')).to_be_visible()
                disclosure.click()
                expect(page.locator('.journal-apple-mini iframe')).to_have_count(1)
                page.get_by_role('textbox',name='Title (Topic)').fill('Updated garden journal')
                # Both save and publish stay above Reader rather than requiring a jump
                # across the study widgets. Exercise publishing a dirty title directly.
                publish=button('게시하기')
                expect(publish).to_be_visible()
                self.assertTrue(publish.evaluate("el=>el.closest('.diary-study-actions')!==null"))
                expect(scope).to_have_value('public')
                publish.click()
                expect(page.locator('#sevenBeatitudes')).to_be_visible()
                expect(page.locator('.diary-feed-post')).to_contain_text('Updated garden journal')
                self.assertEqual(len(client.get('/api/student/diary').json['items']),1)
                owner_post.get_by_role('button',name='게시글 더보기').click()
                expect(owner_post.get_by_role('button',name='게시글 삭제')).to_be_visible()

    def test_teacher_future_lesson_note_save_and_exit(self):
        # Real server and 390px viewport: the editor's focus must not move the
        # save button away during the initial click, and repeat saves update it.
        import time
        from datetime import timedelta
        with self.studio_server() as (studio,origin):
            with studio.db() as c:
                c.execute('INSERT INTO students(id,name,email,phone,password_hash,created,verified,policy_version) VALUES(?,?,?,?,?,?,?,?)',
                          ('note-fixture','Fixture Student','fixture@example.org','','unused',time.time(),1,studio.POLICY_VERSION))
                c.execute('UPDATE students SET lesson_note_notice=1 WHERE id=?',('note-fixture',))
            client=studio.app.test_client()
            with client.session_transaction() as session:
                session['teacher']=True
            cookie=client.get_cookie(studio.app.config['SESSION_COOKIE_NAME'])
            day=(studio.now().date()+timedelta(days=30)).isoformat()
            later=(studio.now().date()+timedelta(days=33)).isoformat()
            with patch('studio_account_mail.deliver_email', return_value=True) as delivery, patch('studio_settings.MAIL_FROM', 'studio@example.org'), sync_playwright() as p:
                browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
                try:
                    page=browser.new_page(viewport={'width':390,'height':850})
                    page.context.add_cookies([{'name':cookie.key,'value':cookie.value,'url':origin}])
                    page.route('**/*',lambda route:route.continue_() if route.request.url.startswith(origin+'/') else route.abort())
                    page.goto(origin+'/',wait_until='domcontentloaded')
                    page.wait_for_function("window.teacherReader && typeof openAllStudentNotes==='function' && admin")
                    # Grouped overview keeps future/past historical notes and booking status
                    # behavior while excluding other students and expired pending bookings.
                    grouping=page.evaluate("""([future,past])=>{
                        const data={students:[{id:'note-fixture',name:'Fixture Student'}],items:[
                            {kind:'note',owner:'note-fixture',booking:'hf',historical:true,lesson_date:future},
                            {kind:'note',owner:'note-fixture',booking:'hp',historical:true,lesson_date:past},
                            {kind:'note',owner:'other',booking:'private',historical:true,lesson_date:future}
                        ]};
                        const booking=(id,date,status,owner='note-fixture')=>({id,date,start:'09:00',end:'10:00',status,student_id:owner});
                        const rows=lessonOverviewRows(data,[
                            booking('paid-future',future,'paid'),booking('past-demo',past,'demo'),
                            booking('expired-pending',past,'pending'),booking('future-cancelled',future,'cancelled'),
                            booking('other-future',future,'paid','other')
                        ],'note-fixture');
                        return Object.fromEntries(Object.entries(rows).map(([key,value])=>[key,value.map(r=>r.id)]));
                    }""",[day,(studio.now().date()-timedelta(days=30)).isoformat()])
                    self.assertEqual(grouping,{'upcoming':['hf','paid-future'],'completed':['future-cancelled','past-demo','hp']})
                    page.evaluate("openAllStudentNotes('note-fixture',true)")
                    f=page.locator('#inlineNoteForm')
                    expect(f).to_be_visible()
                    f.locator('[name=lesson_date]').fill(day)
                    f.locator('[name=title]').fill('Future note')
                    f.locator('.rich-editor').fill('Original lesson.')
                    f.locator('textarea[name=hw_today]').fill('Practice the passage')
                    f.locator('.homework-note-options > summary').click()
                    f.locator('[name=hw_goal]').select_option('shadow')
                    f.get_by_role('button',name='Save',exact=True).click()
                    expect(page.locator('#studioToast.show')).to_have_text('저장했어요')
                    expect(f).to_be_visible()
                    expect(page.locator('#adminAllNotesList')).to_contain_text('Future note')
                    f.locator('[name=lesson_date]').fill(later)
                    f.locator('.rich-editor').fill('Edited lesson.')
                    f.get_by_role('button',name='Save',exact=True).click()
                    expect(page.locator('#adminAllNotesList')).to_contain_text(later)
                    page.locator('[data-note-more]').click()
                    page.locator('[form=inlineNoteForm][data-note-email]').click()
                    expect(page.locator('#adminAllNotesPage [data-email-status]')).to_contain_text('Email accepted')
                    self.assertEqual(delivery.call_count,1)
                    f.get_by_role('button',name='Save & Exit',exact=True).click()
                    expect(f).to_be_hidden()
                    expect(page.locator('#adminNotePreview')).to_contain_text('Edited lesson.')
                    with studio.db() as c:
                        rows=studio.studio_read(c,'note','note-fixture')
                        self.assertEqual(len(rows),1)
                        self.assertEqual((rows[0]['text'],rows[0]['lesson_date']),('Edited lesson.',later))
                finally:
                    browser.close()

    def test_shared_note_fields_preserve_legacy_drafts_and_scope_materials(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content("""<form id="note"><input name="title"><textarea name="text"></textarea><textarea name="hw_previous"></textarea><textarea name="hw_today"></textarea><input name="teaching_materials"></form>""")
                page.add_script_tag(content=(ROOT/'frontend/js/lesson-note-fields.js').read_text(encoding='utf-8'))
                result=page.evaluate("""()=>{
                    const f=document.getElementById('note'),fields=StudioLessonNoteFields;
                    const data={items:[{kind:'note',owner:'a',teaching_materials:'Book A'},{kind:'note',owner:'a',teaching_materials:'Book A'},{kind:'note',owner:'b',teaching_materials:'Private B'}]};
                    fields.fillMaterials(f,{teaching_materials:'Current book'},data,'a');
                    fields.applyDraft(f,{title:'Old draft'});
                    const legacy=fields.snapshot(f,[]);
                    const suggestions=[...f.querySelectorAll('datalist option')].map(o=>o.value);
                    const valid=fields.hasContent(legacy);
                    fields.applyDraft(f,{teaching_materials:''});
                    return {legacy,suggestions,valid,cleared:fields.snapshot(f,[]).teaching_materials};
                }""")
                self.assertEqual(result['legacy']['teaching_materials'],'Current book')
                self.assertEqual(result['suggestions'],['Book A'])
                self.assertTrue(result['valid'])
                self.assertEqual(result['cleared'],'')
            finally:
                browser.close()

    def test_static_feature_descriptions_are_closed_and_expand_without_overflow(self):
        import re
        from studio_page import compose_studio_page
        markup=compose_studio_page(ROOT)
        layers=re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',(ROOT/'static/index.html').read_text())
        styles=''.join((ROOT/path).read_text() for path in layers)
        # Run the production markup and full cascade, without live account data.
        calendar=(ROOT/'frontend/pages/teacher-calendar.html').read_text()
        calendar_heading=re.search(r'<div class="week-toolbar">.*?</div></div>',calendar).group(0)
        acct=(ROOT/'frontend/pages/teacher-accounting.html').read_text()
        accounting_headings=re.findall(r'<div class="studio-heading-caption"><h3>(?:Needs attention|Teaching commitments)</h3>.*?</div>',acct)
        with sync_playwright() as p, p.chromium.launch(headless=True) as browser:
            page=browser.new_page()
            page.set_content(styles+'<main class="wrap"><section id="teacher"><div class="card calendar-main">'+calendar_heading+'</div></section><section id="accountingPage"><div class="acct-control-grid">'+''.join('<section>'+part+'</section>' for part in accounting_headings)+'</div></section></main>')
            # Every explicitly designated optional feature description is native,
            # lacks an open attribute, and is not nested in an interactive summary.
            self.assertGreaterEqual(len(re.findall(r'<details class="studio-feature-description">',markup)),9)
            self.assertNotRegex(markup,r'<details[^>]*studio-feature-description[^>]*\bopen(?:\s|=|>)')
            self.assertFalse(page.locator('summary details.studio-feature-description').count())
            for width,height in ((320,760),(390,800),(667,375),(1440,900)):
                page.set_viewport_size(dict(width=width,height=height))
                title=page.get_by_role('heading',name='Teaching commitments')
                self.assertTrue(title.evaluate("""e=>e.getBoundingClientRect().height<=
                    parseFloat(getComputedStyle(e).lineHeight)*1.15"""),width)
                for item in page.locator('details.studio-feature-description').all():
                    trigger=item.locator('summary')
                    expect(item.locator('p')).to_be_hidden()
                    trigger.click()
                    expect(item.locator('p')).to_be_visible()
                    self.assertTrue(item.evaluate("""e=>e.scrollWidth<=e.clientWidth+1
                        &&e.getBoundingClientRect().right<=innerWidth+1"""),width)
                    trigger.click()
                    expect(item.locator('p')).to_be_hidden()

    def test_dynamic_captions_collapse_and_reset_on_shared_dialog_reuse(self):
        import re
        shell=(ROOT/'static/index.html').read_text()
        styles=''.join((ROOT/path).read_text() for path in re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',shell))
        tools=learning_tools_source()
        dialog=tools[tools.index('function learningOpen('):tools.index('function learningField(')]
        notices=tools[tools.index('function setStudioSummaryCaption('):tools.index('// Account-scoped playback speed.')]
        with sync_playwright() as p, p.chromium.launch(headless=True) as browser:
            page=browser.new_page()
            page.set_content(styles+"""
                <main class="wrap"><section id="teacherProfile"><div class="teacher-settings-group">
                  <details id="teacherStudyNoticeCard"><summary>학습 팝업 설정</summary><div id="teacherStudyNoticeSettings"></div></details>
                  <div id="teacherProfileSpeechSettings"></div>
                </div></section></main>
                <dialog id="learningToolsDialog" aria-labelledby="learningToolsTitle"><div class="month">
                  <h2 id="learningToolsTitle"></h2><button id="learningToolsClose">닫기</button></div><div id="learningToolsBody"></div></dialog>""")
            page.add_script_tag(content=UI_CONTROLS+"""
                const $=s=>document.querySelector(s),learningDialog=$('#learningToolsDialog'),learningBody=$('#learningToolsBody');
                let learningEpoch=0,learningMode='',owner='teacher';
                const studyNoticeOwner=()=>owner,StudioStudyNotices={policies:{}};
                function stopPractice(){} function disposeInlineStudy(){}
            """+dialog+notices)
            def verify_disclosure(detail):
                expect(detail.locator('summary')).to_be_visible()
                expect(detail.locator('p')).to_be_hidden()
                for width,height in ((320,760),(390,800),(667,375),(1440,900)):
                    page.set_viewport_size(dict(width=width,height=height))
                    trigger=detail.locator('summary')
                    self.assertGreaterEqual(trigger.bounding_box()['height'],44)
                    trigger.focus()
                    trigger.press('Enter')
                    expect(detail.locator('p')).to_be_visible()
                    self.assertTrue(detail.evaluate("""e=>e.scrollWidth<=e.clientWidth+1
                        &&e.getBoundingClientRect().right<=innerWidth+1"""),width)
                    trigger.press('Enter')
                    expect(detail.locator('p')).to_be_hidden()
            page.evaluate("for(let i=0;i<2;i++)renderStudyNoticeSettings($('#teacherProfileSpeechSettings'))")
            setting=page.locator('#teacherStudyNoticeCard')
            expect(setting.locator('summary .studio-feature-description')).to_have_count(0)
            detail=setting.locator(':scope > .studio-feature-description')
            expect(detail).to_have_count(1)
            expect(detail).to_be_hidden()
            setting.locator(':scope > summary').click()
            verify_disclosure(detail)
            detail.locator('summary').click()
            page.evaluate("resetStudioFeatureDescriptions($('#teacherProfile'))")
            expect(detail.locator('p')).to_be_hidden()
            page.evaluate("owner='';renderStudyNoticeSettings($('#teacherProfileSpeechSettings'))")
            expect(detail).to_be_hidden()
            page.evaluate("learningOpen('고객센터','contact','등록된 이메일로 답변을 보내드리며, 이곳에서도 확인하실 수 있습니다.')")
            verify_disclosure(page.locator('#learningToolsDialog .studio-feature-description'))
            page.evaluate("learningOpen('오답노트','practice')")
            expect(page.get_by_role('dialog',name='오답노트',exact=True)).to_be_visible()
            expect(page.locator('#learningToolsDialog .studio-feature-description')).to_have_count(0)
            page.evaluate("learningOpen('고객센터','contact','민감한 개인정보는 작성하지 마세요.',{captionRequired:true})")
            expect(page.get_by_text('민감한 개인정보는 작성하지 마세요.')).to_be_visible()

    def test_learning_notices_are_optional_and_account_scoped(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<main></main>')
                page.add_script_tag(content="""
                    const consentStorage=new Map();
                    Object.defineProperty(window,'localStorage',{configurable:true,value:{getItem:key=>consentStorage.get(key)??null,setItem:(key,value)=>consentStorage.set(key,value),removeItem:key=>consentStorage.delete(key)}});
                """)
                page.add_script_tag(content=UI_CONTROLS+(ROOT/'frontend/js/study-notices.js').read_text(encoding='utf-8'))
                for kind in ('listening','shadowing','correction','speaking','speakingPronunciation'):
                    page.evaluate("(kind)=>{window.result=StudioStudyNotices.request(kind,{owner:'student:alice',settings:true})}",kind)
                    expect(page.locator('dialog')).to_be_visible()
                    page.get_by_role('button',name='취소').click()
                    self.assertFalse(page.evaluate('async()=>await result'))
                    self.assertFalse(page.evaluate("(kind)=>StudioStudyNotices.remembered(kind,'student:alice')",kind))
                    page.evaluate("(kind)=>{window.result=StudioStudyNotices.request(kind,{owner:'student:alice',settings:true})}",kind)
                    page.get_by_role('checkbox',name='앞으로 표시하지 않기 (이 브라우저)').check()
                    page.get_by_role('button',name='동의하기').click()
                    self.assertTrue(page.evaluate('async()=>await result'))
                    self.assertTrue(page.evaluate("(kind)=>StudioStudyNotices.request(kind,{owner:'student:alice'})",kind))
                    self.assertFalse(page.evaluate("(kind)=>StudioStudyNotices.remembered(kind,'student:bob')",kind))
                    self.assertTrue(page.evaluate("(kind)=>StudioStudyNotices.clear(kind,'student:alice')",kind))
                    self.assertFalse(page.evaluate("(kind)=>StudioStudyNotices.remembered(kind,'student:alice')",kind))
            finally:
                browser.close()

    def test_feedback_available_when_readiness_check_fails(self):
        learning=learning_tools_source()
        practice=learning[learning.index('function createStudyRecorder('):learning.index('function paintRecordButton(')] + learning[learning.index('function openPractice('):learning.index('\nlet studentMaterialOpenRequested=')]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<main id="study"></main>')
                page.add_script_tag(content=UI_CONTROLS+"""
                    const student={id:'alice'}, config={review:false}, learningEpoch=1;
                    const qaIdentity=()=> 'student:alice', canUseVocabulary=()=>true;
                    const speechControlIcon=(icon,label,fn)=>{const b=button(label,'speech-control-icon',fn);b.setAttribute('aria-label',label);return b};
                    const practiceUnits=t=>[{text:t,label:t}],speechSegments=t=>[t];
                    const speechHighlighter=()=>({clear(){},show(){}});
                    const fillStudyVoices=()=>{},defaultReadingVoice=()=>null;
                    let speechStarts=0;
                    const createSelectableSpeech=()=>({state:'idle',start(){speechStarts++},stop(){},pause(){},resume(){}});
                    let activeInlineStudy=null;const activateInlineStudy=panel=>{activeInlineStudy=panel;return true},registerInlineStudy=()=>{},gardenCredit=()=>{};
                    const paintRecordButton=(b,recording)=>{b.textContent=recording?'녹음 종료':'녹음'};
                    const startRecordingClock=()=>setInterval(()=>{},1000);
                    const recordingWav=async()=> 'sample',renderPronunciationFeedback=(el,data)=>{el.textContent=data.tips[0]};
                    let attempts=0;
                    const inlineAssessment=()=>Promise.reject(Error('Network unavailable'));
                    const learningApi=async(path,data)=>{if(!data)throw Error('Network unavailable');attempts++;if(attempts===1)throw Error('Temporary assessment error');return {tips:['Practice your pronunciation'],metrics:{accuracy:90}}};
                    window.confirm=()=>true;
                    Object.defineProperty(navigator,'mediaDevices',{configurable:true,value:{getUserMedia:async()=>({getTracks:()=>[{stop(){}}]})}});
                    window.MediaRecorder=class{constructor(){this.state='inactive';this.mimeType='audio/webm'}start(){this.state='recording'}stop(){this.state='inactive';this.ondataavailable({data:new Blob(['sample audio'])});this.onstop()}};
                """)
                page.add_script_tag(content=learning[learning.index('const studyPlaybackRateMemory='):learning.index('function createSelectableSpeech(')])
                page.add_script_tag(content='let floatingReader=null;'+(ROOT/'frontend/js/study-runtime.js').read_text(encoding='utf-8').split('let floatingReader=null;',1)[1])
                page.add_script_tag(content="async function confirmPronunciationTransfer(){return true}")
                page.add_script_tag(content=study_source_from('function visibleSpeechHighlighter('))
                page.add_script_tag(content=learning[learning.index('function speechPlaybackRunning('):learning.index('let learningOverviewSequence=')]+practice)
                page.evaluate("openPractice('My Journal','Hello world.',[],false,true,document.querySelector('#study'),null,true,'2026-12-15')")
                feedback=page.get_by_role('button',name='발음 피드백',exact=True,include_hidden=True)
                shadow=page.get_by_role('checkbox',name='동시 쉐도잉',exact=True,include_hidden=True)
                expect(shadow).to_have_count(0)
                expect(feedback).to_be_disabled()
                expect(page.locator('.journal-practice-results')).not_to_have_attribute('open','')
                page.locator('#study').get_by_role('button',name='녹음',exact=True).click()
                expect(page.locator('#study').get_by_role('button',name='녹음 종료',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('speechStarts'),0)
                page.locator('#study').get_by_role('button',name='녹음 종료',exact=True).click()
                expect(feedback).to_be_enabled()
                feedback.click()
                expect(page.get_by_text('Temporary assessment error',exact=True)).to_be_visible()
                expect(feedback).to_be_enabled()
                feedback.click()
                expect(page.get_by_text('Practice your pronunciation',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('attempts'),2)
                page.locator('#study').get_by_role('button',name='듣기',exact=True).click()
                self.assertEqual(page.evaluate('speechStarts'),1)
                page.locator('.shadow-control-dock .reader-dock-settings>summary').click()
                expect(page.get_by_text('정확한 발음 평가를 위해 이어폰을 사용해 주세요.',exact=True)).to_be_hidden()
                page.locator('.shadow-control-dock .reader-dock-settings>summary').click()
                page.locator('#study').get_by_role('button',name='녹음',exact=True).click()
                expect(page.locator('#study').get_by_role('button',name='녹음 종료',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('speechStarts'),1)
                page.locator('#study').get_by_role('button',name='녹음 종료',exact=True).click()
            finally:
                browser.close()

    def test_mobile_learning_and_community_readability(self):
        from studio_page import compose_studio_page
        import re
        source=(ROOT/'static/index.html').read_text(encoding='utf-8')
        styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source))
        diary=student_diary_source()
        dynamic_styles=journal_style_blocks()
        materials=(ROOT/'frontend/pages/student-learning.html').read_text().replace('class="hidden" id="myLessons"','id="myLessons"',1).replace('id="lessonWorkspace" class="hidden"','id="lessonWorkspace"',1).replace('class="hidden" id="studentMaterialsPage"','id="studentMaterialsPage"',1)
        notes=(ROOT/'frontend/pages/teacher-lesson-notes.html').read_text().replace('class="hidden" id="adminAllNotesPage"','id="adminAllNotesPage"',1)
        teacher_materials=(ROOT/'frontend/pages/teacher-materials.html').read_text().replace('class="hidden" id="adminMaterialsPage"','id="adminMaterialsPage"',1)
        daily=compose_studio_page(ROOT, '<!-- STUDIO_INCLUDE:frontend/pages/daily-beatitudes.html -->').replace('class="hidden" id="dailyBeatitudes"','id="dailyBeatitudes"',1)
        seven=(ROOT/'frontend/pages/seven-beatitudes.html').read_text().replace('class="hidden" id="sevenBeatitudes"','id="sevenBeatitudes"',1)
        journal='<section id="studentJournalPage" class="diary-compact-dialog"><div class="diary-rich-toolbar"><button>B</button><button>I</button><select aria-label="글꼴"><option>Arial</option></select><label><input type="color"></label></div><div class="diary-rich-editor" contenteditable="true">My journal</div><div class="diary-study-actions"><button>저장</button><button>삭제</button></div></section>'
        popup='<dialog id="dailyPostPopup"><div class="daily-popup-header">Post</div><div id="dailyPostPopupBody"><article class="daily-post popup-has-comments"><div class="daily-popup-text-pane"><p class="daily-text">'+('Long post. '*800)+'</p></div><div class="daily-popup-comments"><textarea aria-label="Comment"></textarea><button>댓글 등록</button></div></article></div></dialog>'
        toggle_code=(ROOT/'frontend/js/lesson-management.js').read_text().split('// After an explicit document selection, free the mobile reading viewport.')[1]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width in (320,390,768,1024):
                    page=browser.new_page(viewport={'width':width,'height':820})
                    page.set_content(styles+dynamic_styles+'<main class="wrap">'+materials+notes+teacher_materials+daily+seven+journal+'</main>'+popup)
                    page.add_script_tag(content=study_layout_helpers()+UI_CONTROLS[UI_CONTROLS.index('function studioFoldControl('):UI_CONTROLS.index('// Optional explanatory copy only.')]+"const button=(label,cls,fn)=>{const b=document.createElement('button');b.className=cls;b.textContent=label;b.onclick=fn;return b};"+toggle_code)
                    page.evaluate("""()=> {
                        document.querySelector('#journeyPanel').classList.add('hidden');
                        document.querySelector('#studentMaterialPreview').innerHTML='<p class="material-reading-text">A lesson with readable text.</p>';
                        document.querySelector('#dailyPosts').innerHTML='<article class="daily-post"><p class="daily-text">A community post.</p><div class="daily-actions"><button>댓글</button></div></article>';
                        document.querySelector('#sevenBeatitudesFeed').innerHTML='<article class="diary-feed-post"><p class="diary-feed-body">A shared journal.</p></article>';
                    }""")
                    for root,list_class in (('studentMaterialsPage','student-material-list'),('adminMaterialsPage','teacher-list-pane'),('adminAllNotesPage','teacher-list-pane')):
                        selector='#'+root
                        toggle=page.locator(selector+' [data-learning-list-toggle]')
                        pane=page.locator(selector+' .'+list_class)
                        page.evaluate('id=>collapseLearningListOnMobile(id)',root)
                        if width<=760:
                            expect(pane).to_be_hidden()
                            expect(toggle).to_have_attribute('aria-expanded','false')
                            expect(toggle).to_be_focused()
                            page.evaluate('id=>collapseLearningListOnMobile(id)',root)
                            expect(pane).to_be_hidden()
                        else:
                            expect(pane).to_be_visible()
                            expect(toggle).to_have_attribute('aria-expanded','true')
                            toggle.click()
                            expect(pane).to_be_hidden()
                        toggle.click()
                        expect(pane).to_be_visible()
                        expect(toggle).to_have_attribute('aria-expanded','true')
                        self.assertEqual(toggle.get_attribute('aria-controls'),pane.get_attribute('id'))
                    if width<=760:
                        for selector in ('#studentJournalPage .diary-rich-toolbar button','#studentJournalPage .diary-study-actions button','#dailyCategory','#dailySearch','#studentMaterialsSearch'):
                            for rect in page.locator(selector).evaluate_all('els=>els.map(e=>e.getBoundingClientRect().height)'):
                                self.assertGreaterEqual(rect,43,(width,selector,rect))
                        self.assertGreaterEqual(page.locator('#dailyPosts .daily-text').evaluate("e=>parseFloat(getComputedStyle(e).fontSize)"),16)
                        self.assertGreaterEqual(page.locator('#sevenBeatitudesFeed .diary-feed-body').evaluate("e=>parseFloat(getComputedStyle(e).fontSize)"),16)
                        for selector in ('#studentMaterialPreview','#adminNotePreview','#studentJournalPage .diary-rich-toolbar','#dailyBeatitudes .daily-filters'):
                            self.assertTrue(page.locator(selector).evaluate('e=>e.scrollWidth<=e.clientWidth+2'),(width,selector))
                    page.evaluate("document.querySelector('#dailyPostPopup').showModal()")
                    if width<=800:
                        text_pane=page.locator('.daily-popup-text-pane').bounding_box()
                        comments=page.locator('.daily-popup-comments').bounding_box()
                        self.assertGreaterEqual(comments['y'],text_pane['y']+text_pane['height']-1)
                        self.assertAlmostEqual(comments['width'],text_pane['width'],delta=2)
                        scroll=page.locator('#dailyPostPopupBody')
                        self.assertTrue(scroll.evaluate('e=>e.scrollHeight>e.clientHeight'),width)
                        scroll.evaluate('e=>{e.scrollTop=e.scrollHeight}')
                        self.assertGreater(scroll.evaluate('e=>e.scrollTop'),0)
                        viewport=scroll.bounding_box()
                        comment_input=page.locator('.daily-popup-comments textarea').bounding_box()
                        self.assertGreaterEqual(comment_input['y'],viewport['y']-1)
                        self.assertLessEqual(comment_input['y']+comment_input['height'],viewport['y']+viewport['height']+1)
                    else:
                        self.assertGreater(page.locator('.daily-popup-comments').bounding_box()['x'],page.locator('.daily-popup-text-pane').bounding_box()['x'])
                    # Media must use that same one-column scrolling model on mobile.
                    page.evaluate("""()=> {
                        const post=document.querySelector('#dailyPostPopupBody>.daily-post');
                        post.classList.add('popup-has-media');
                        post.querySelector('.daily-popup-comments').insertAdjacentHTML('beforebegin','<div class="daily-popup-media-pane"><div class="daily-popup-media-tile" style="height:100px">Media preview</div></div>');
                    }""")
                    media=page.locator('.daily-popup-media-pane').bounding_box()
                    text_pane=page.locator('.daily-popup-text-pane').bounding_box()
                    comments=page.locator('.daily-popup-comments').bounding_box()
                    if width<=800:
                        self.assertAlmostEqual(media['x'],text_pane['x'],delta=2)
                        self.assertAlmostEqual(media['width'],text_pane['width'],delta=2)
                        self.assertGreaterEqual(media['y'],text_pane['y']+text_pane['height']-1)
                        self.assertGreaterEqual(comments['y'],media['y']+media['height']-1)
                        self.assertEqual(page.locator('#dailyPostPopupBody>.daily-post').evaluate("e=>getComputedStyle(e).overflowY"),'visible')
                    else:
                        # The post is on the left, its words and comments on the right.
                        self.assertLess(media['x'],text_pane['x'])
                        self.assertAlmostEqual(comments['x'],text_pane['x'],delta=2)
                    page.close()
            finally:
                browser.close()
