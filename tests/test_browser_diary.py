"""Browser verification of the actual diary JS, with isolated simulated services."""
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]


class BrowserDiary(unittest.TestCase):
    def test_diary_flow_and_dictation(self):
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
                    const openPractice=(...args)=>practiceCalls.push(args);
                    window.fetch=async(url,opts={})=>{
                      const d=opts.body?JSON.parse(opts.body):null;
                      requests.push(d);
                      if(d?.action==='save')items=[{day:d.day,original:d.original,corrected:'',feedback:''}];
                      if(d?.action==='correct'){items[0].corrected='I have a book.';items[0].feedback='have를 사용해요.';}
                      if(d?.action==='delete')items=[];
                      return {ok:true,json:async()=>({items,today:'2026-12-15',ai_enabled:true})};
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
                editor.fill('I has a book.')
                page.get_by_role('button',name='저장',exact=True).click()
                expect(page.get_by_role('button',name='AI 교정')).to_be_enabled()
                page.get_by_role('button',name='AI 교정').click()
                expect(page.get_by_text('I have a book.',exact=True)).to_be_visible()
                expect(editor).to_have_value('I has a book.')
                page.get_by_role('button',name='Dictation',exact=True).click()
                expect(page.get_by_text('I have a book.',exact=True)).to_have_count(0)
                page.get_by_role('textbox',name='받아쓰기 답안').fill('I HAVE a book!')
                page.get_by_role('button',name='피드백 보기').click()
                expect(page.get_by_role('heading',name='Excellent!',exact=True)).to_be_visible()
                expect(page.get_by_text('잘 들으셨어요! 들은 단어를 모두 옮겨 적었어요.',exact=True)).to_be_visible()
                page.get_by_role('button',name='다시 연습').click()
                page.get_by_role('textbox',name='받아쓰기 답안').fill('I have book')
                page.get_by_role('button',name='피드백 보기').click()
                expect(page.get_by_role('heading',name='Good effort!',exact=True)).to_be_visible()
                expect(page.get_by_text('놓친 단어: a',exact=True)).to_be_visible()
                expect(page.get_by_text('단어 기준 정확도',exact=False)).to_have_count(0)
                page.get_by_role('button',name='다시 연습').click()
                page.get_by_role('textbox',name='받아쓰기 답안').fill('I has a book today')
                page.get_by_role('button',name='피드백 보기').click()
                expect(page.get_by_role('heading',name='Needs more practice',exact=True)).to_be_visible()
                expect(page.get_by_text('다시 들어볼 표현: has → have',exact=True)).to_be_visible()
                expect(page.get_by_text('원문에 없는 단어: today',exact=True)).to_be_visible()
                page.get_by_role('button',name='돌아가기').click()
                page.get_by_role('button',name='듣기 · 녹음 · 피드백').click()
                self.assertEqual(page.evaluate('practiceCalls[0][1]'),'I have a book.')
                page.get_by_role('button',name='My Diary',exact=True).click()
                expect(editor).to_be_visible()
                page.evaluate("owner='';student=null;document.getElementById('studentReaderOpen').hidden=true")
                expect(page.get_by_role('button',name='My Diary',exact=True)).to_be_hidden()
                expect(editor).to_have_count(0)
                self.assertEqual(errors,[])
            finally:
                browser.close()
