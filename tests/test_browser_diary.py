"""Browser verification of the actual diary JS, with isolated simulated services."""
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]


class BrowserDiary(unittest.TestCase):
    def test_diary_flow_and_shadowing(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':390,'height':800})
                errors=[]
                page.on('pageerror',lambda e:errors.append(str(e)))
                page.set_content('<section id="myLessons"><button id="studentReaderOpen">Reader</button></section><style>.hidden{display:none}</style>')
                page.add_script_tag(content="""
                    let local=false, student={id:'alice'},config={review:false},currentStudioView='myLessons';
                    let owner='student:alice',items=[],practiceCalls=[],requests=[];
                    const qaIdentity=()=>owner;
                    const openPractice=(...args)=>{practiceCalls.push(args);args[5].append(document.createTextNode('Shadowing controls'))};
                    const openReadAloud=(title,text,parent)=>{parent.append(document.createTextNode('Reader controls'))};
                    const disposeInlineStudy=()=>{};
                    window.fetch=async(url,opts={})=>{
                      const d=opts.body?JSON.parse(opts.body):null;
                      requests.push(d);
                      if(url.includes('/api/student/diary/topic'))return {ok:true,json:async()=>({topic:{day:'2026-12-15',source:'teacher',topic:'What made you smile today?',hint:'오늘 미소 지은 일',example:'I met a friend today.'}})};
                      if(d?.action==='save')items=[{day:d.day,original:d.original,corrected:'',feedback:'',visibility:'private',updated:'v1'}];
                      if(d?.action==='publish'){items[0].visibility=d.visibility;return {ok:true,json:async()=>({ok:true})};}
                      if(d?.action==='correct'){items[0].corrected='I have a book.';items[0].feedback='have를 사용해요.';}
                      if(d?.action==='delete')items=[];
                      return {ok:true,json:async()=>({items,item:items[0],today:'2026-12-15',ai_enabled:true})};
                    };
                    window.confirm=()=>true;
                """)
                learning=(ROOT/'frontend/js/learning-tools.js').read_text()
                bands=learning[learning.index('function pronunciationBand('):learning.index('function groupedPronunciationTips(')]
                page.add_script_tag(content=bands)
                page.add_script_tag(content=(ROOT/'frontend/js/student-diary.js').read_text())
                page.get_by_role('button',name='My Diary',exact=True).click()
                editor=page.get_by_role('textbox',name='영어 일기')
                expect(editor).to_be_visible()
                expect(page.get_by_text('What made you smile today?',exact=True)).to_be_visible()
                expect(page.get_by_text('I met a friend today.',exact=True)).to_be_visible()
                editor.fill('I has a book.')
                expect(page.get_by_text('자동 저장됨',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('items[0].original'),'I has a book.')
                self.assertEqual(page.evaluate('items[0].visibility'),'private')
                expect(page.get_by_role('button',name='AI 교정')).to_be_enabled()
                page.get_by_role('button',name='AI 교정').click()
                expect(page.get_by_text('I have a book.',exact=True)).to_be_visible()
                expect(editor).to_have_value('I has a book.')
                expect(page.get_by_role('heading',name='Before Edit')).to_be_visible()
                expect(page.get_by_role('heading',name='After Edit')).to_be_visible()
                expect(page.get_by_role('button',name='Dictation',exact=True)).to_have_count(0)
                expect(page.locator('.diary-shadowing-section')).to_be_visible()
                self.assertEqual(page.evaluate('practiceCalls[0][1]'),'I have a book.')
                self.assertEqual(page.evaluate('practiceCalls[0][4]'),True)
                self.assertEqual(page.evaluate('practiceCalls[0][7]'),True)
                page.get_by_role('button',name='Publish',exact=True).click()
                page.get_by_role('button',name='Members only',exact=True).click()
                page.get_by_role('button',name='확인',exact=True).click()
                expect(page.locator('.diary-publish-row')).to_contain_text('Members only')
                page.evaluate("owner='';student=null;document.getElementById('studentReaderOpen').hidden=true")
                expect(page.get_by_role('button',name='My Diary',exact=True)).to_be_hidden()
                expect(editor).to_have_count(0)
                self.assertEqual(errors,[])
            finally:
                browser.close()
