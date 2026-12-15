"""Browser verification of the actual diary JS, with isolated simulated services."""
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]


class BrowserDiary(unittest.TestCase):
    def test_unavailable_azure_uses_device_without_sending_diary(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<select id="voice"><option value="azure:female2">Azure</option></select><input id="speed" value="1"><input id="volume" value="80"><p id="status"></p>')
                learning=(ROOT/'frontend/js/learning-tools.js').read_text()
                code=learning[learning.index('function createSelectableSpeech('):learning.index('function speechControlIcon(')]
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
                      if(d?.action==='save')items=[{day:d.day,original:d.original,custom_title:d.title||'',topic_title:d.title||'What made you smile today?',corrected:'',feedback:'',visibility:'private',updated:'v1'}];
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
                page.get_by_role('button',name='My Journal',exact=True).click()
                editor=page.get_by_role('textbox',name='영어 일기')
                expect(editor).to_be_visible()
                expect(page.get_by_role('heading',name='Learning Points')).not_to_be_visible()
                self.assertGreater(editor.bounding_box()['width'],280)
                expect(page.get_by_text('What made you smile today?',exact=True)).to_be_visible()
                expect(page.get_by_text('I met a friend today.',exact=True)).to_be_visible()
                expect(page.locator('.diary-reading-section')).to_be_visible()
                expect(page.locator('.diary-shadowing-section')).to_be_visible()
                page.get_by_role('textbox',name='Title (Topic)').fill('A happy moment')
                editor.fill('I has a book.')
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[1]'),'I has a book.')
                expect(page.get_by_text('자동 저장됨',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('items[0].original'),'I has a book.')
                self.assertEqual(page.evaluate('items[0].custom_title'),'A happy moment')
                self.assertEqual(page.evaluate('items[0].visibility'),'private')
                expect(page.get_by_role('button',name='AI 교정')).to_be_enabled()
                page.get_by_role('button',name='AI 교정').click()
                expect(page.get_by_text('I have a book.',exact=True)).to_be_visible()
                expect(editor).to_have_value('I has a book.')
                expect(page.get_by_role('heading',name='Before Edit')).to_be_visible()
                expect(page.get_by_role('heading',name='After Edit')).to_be_visible()
                expect(page.get_by_role('button',name='Dictation',exact=True)).to_have_count(0)
                expect(page.locator('.diary-shadowing-section')).to_be_visible()
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[1]'),'I have a book.')
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[4]'),True)
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[7]'),True)
                page.get_by_role('button',name='Publish',exact=True).click()
                page.get_by_role('button',name='Members only',exact=True).click()
                page.get_by_role('button',name='확인',exact=True).click()
                expect(page.locator('.diary-publish-row')).to_contain_text('Members only')
                page.get_by_role('button',name='Counting My Blessings...',exact=False).click()
                expect(page.get_by_text('일기 기록',exact=True)).to_be_visible()
                expect(page.get_by_text('2026-12-15 - A happy moment',exact=True)).to_be_visible()
                page.get_by_role('button',name='Search journal',exact=True).first.click()
                page.get_by_role('searchbox',name='일기 검색 (상단)').fill('not found')
                expect(page.get_by_text('검색 결과가 없어요.',exact=True)).to_be_visible()
                page.get_by_role('button',name='Search journal',exact=True).last.click()
                expect(page.get_by_role('searchbox',name='일기 검색 (하단)')).to_have_value('not found')
                page.get_by_role('searchbox',name='일기 검색 (하단)').fill('happy')
                expect(page.get_by_text('2026-12-15 - A happy moment',exact=True)).to_be_visible()
                page.evaluate("owner='';student=null;document.getElementById('studentReaderOpen').hidden=true")
                expect(page.get_by_role('button',name='My Journal',exact=True)).to_be_hidden()
                expect(editor).to_have_count(0)
                self.assertEqual(errors,[])
            finally:
                browser.close()
