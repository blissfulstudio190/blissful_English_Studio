"""Browser verification of the actual diary JS, with isolated simulated services."""
import unittest
from pathlib import Path
from playwright.sync_api import sync_playwright, expect

ROOT=Path(__file__).resolve().parents[1]


class BrowserDiary(unittest.TestCase):
    def test_floating_study_docks_switch_and_unpin(self):
        import re
        source=(ROOT/'static/index.html').read_text(encoding='utf-8')
        styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source))
        learning=(ROOT/'frontend/js/learning-tools.js').read_text(encoding='utf-8')
        helpers=learning[learning.index('let floatingReader=null;'):learning.index('function inlineAssessment(')]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page(viewport={'width':390,'height':800})
                page.set_content(styles+'<main class="wrap"><section id="study"></section></main>')
                page.add_script_tag(content="""const qaIdentity=()=> 'student:a';
                const make=(tag,cls='',txt='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=txt;return e};
                const button=(t,c,fn)=>{const e=make('button',c,t);e.onclick=fn;return e};
                """+helpers+"""
                for(const title of ['Reader','Shadowing']){
                    const actions=make('div','learning-actions');actions.append(button('Play','secondary',()=>{window.playCount=(window.playCount||0)+1}));const dock=buildStudyDock(title,actions,null,[]);
                    document.querySelector('#study').append(dock);offerStudyDock(dock);
                }
                """)
                active=page.locator('.reader-dock-active')
                expect(active).to_have_count(0)
                original=page.locator('#study .reader-control-dock').first
                original.get_by_role('button',name='Play').click()
                expect(active).to_have_count(1)
                expect(active.locator('.reader-dock-title')).to_have_text('Reader')
                expect(original.get_by_role('button',name='Play')).to_be_visible()
                self.assertNotEqual(original.evaluate('e=>getComputedStyle(e).position'),'fixed')
                active.get_by_role('button',name='Play').click()
                self.assertEqual(page.evaluate('window.playCount'),2)
                active.get_by_label('Choose Reader or Shadowing controls').select_option('1')
                expect(active).to_have_count(1)
                expect(active.locator('.reader-dock-title')).to_have_text('Shadowing')
                active.get_by_label('재생 컨트롤 이동').press('ArrowUp')
                expect(active).to_have_attribute('data-moved','1')
                active.get_by_label('재생 컨트롤 고정 해제').click()
                page.evaluate("document.querySelector('#study').append(document.createElement('span'))")
                page.evaluate("new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(resolve)))")
                expect(active).to_have_count(0)
                page.evaluate("dockReader(document.querySelector('.reader-control-dock'))")
                expect(active).to_have_count(1)
            finally:
                browser.close()

    def test_shadow_record_button_label_never_wraps_in_compact_dock(self):
        import re
        source=(ROOT/'static/index.html').read_text(encoding='utf-8')
        styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source))
        learning=(ROOT/'frontend/js/learning-tools.js').read_text(encoding='utf-8')
        helper=re.search(r'^function paintRecordButton\\(.*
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
                    page.add_script_tag(content="""const $=s=>document.querySelector(s);
                    const make=(tag,cls='',txt='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=txt;return e};
                    const button=(t,c,fn)=>{const e=make('button',c,t);e.onclick=fn;return e};
                    const qaIdentity=()=> 'teacher'; const qaTimestamp=()=> 'Now';
                    let materialPageOwner='student-a',materialPageSelected='material-a',materialEditing=false,materialPageNotes=[];
                    const disposeInlineStudy=()=>{}; const renderRich=(e,t)=>{e.textContent=t||''};
                    const attachButton=()=>make('button','secondary','Download');
                    const paintMaterialStudentNotes=()=>{};
                    const openReadAloud=(title,text,parent)=>parent.append(make('div','read-inline','Reader: '+text));
                    const openPractice=(title,text,ex,paragraph,shadow,parent)=>{if(shadow)parent.append(make('div','shadow-inline','Shadowing: '+text))};
                    const api=async(path,payload)=>({pages:[{page:1,text:'Practice this transcript.',source:'text'}]});""")
                    page.add_script_tag(content=helpers)
                    page.evaluate("""showTeacherMaterial({id:'material-a',title:'Transcript',text:'',attachment:{name:'sample.txt',data:'dGVzdA=='}})""")
                    expect(page.get_by_text('Reader: Practice this transcript.')).to_be_visible()
                    expect(page.get_by_text('Shadowing: Practice this transcript.')).to_be_visible()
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
        self.assertEqual(layers[-1],'frontend/styles/readability.html')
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
                    self.assertEqual(prop('.diary-reading-section','backgroundColor'),'rgb(243, 246, 240)')
                    self.assertEqual(prop('.diary-shadowing-section','backgroundColor'),'rgb(246, 243, 250)')
                    for selector in ('.diary-reading-section','.diary-shadowing-section','.read-inline','.shadow-inline','.list-filters'):
                        self.assertEqual(prop(selector,'borderTopStyle'),'solid')
                    self.assertEqual(prop('.learning-feedback','backgroundColor'),'rgb(243, 244, 246)')
                    self.assertEqual(prop('.list-filters','backgroundColor'),'rgb(246, 243, 250)')
                    page.close()
            finally:
                browser.close()

    def test_shared_error_notification_visible_deduplicated_and_dismissible(self):
        import re
        source=(ROOT/'static/index.html').read_text(encoding='utf-8')
        layers=re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source)
        styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in layers)
        script=(ROOT/'frontend/js/shared-notifications.js').read_text(encoding='utf-8')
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

    def test_beatitudes_filter_controls_align(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width in (1000,390):
                    page=browser.new_page(viewport={'width':width,'height':800})
                    import re
                    source=(ROOT/'static/index.html').read_text(encoding='utf-8')
                    layers=re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source)
                    styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in layers)
                    page.set_content(styles+"""<main class="wrap"><section id="myLessons"><button id="studentReaderOpen">Reader</button></section>
                    <button id="sevenBeatitudesNav">Community</button><section id="sevenBeatitudes">
                    <div class="hero"><div class="community-page-heading"><h1>7 Days of Beatitudes</h1><p class="community-intro">일상 속 감사와 축복을 영어로 나누는 공간</p></div></div>
                    <div class="card" id="sevenBeatitudesBoard"><div class="month"><h2>게시글</h2><button id="sevenBeatitudesRefresh" class="secondary">새로고침</button></div><div id="sevenBeatitudesFilters" class="board-actions"></div><div id="sevenBeatitudesTopic" hidden></div>
                    <p id="sevenBeatitudesStatus"></p><div id="sevenBeatitudesFeed"></div><button id="sevenBeatitudesMore" hidden>더 보기</button></div></section><section id="profile"><div class="booking-history-filters"><label>검색<input type="search"></label><label>날짜<input type="date"></label></div></section></main>""")
                    page.add_script_tag(content="""let local=false,student={id:'alice'},config={review:false},currentStudioView='sevenBeatitudes';
                    const qaIdentity=()=> 'student:alice'; window.blessingRoutes=[]; const view=(id,replace,options)=>window.blessingRoutes.push({id,options});
                    window.fetch=async()=>({ok:true,json:async()=>({items:[],has_more:false})});""")
                    transport=(ROOT/'frontend/js/booking-and-account.js').read_text()
                    page.add_script_tag(content=transport[transport.index('async function studioJsonRequest('):transport.index('function button(')])
                    page.add_script_tag(content=(ROOT/'frontend/js/student-diary.js').read_text())
                    nav=page.locator('#sevenBeatitudes .blessing-community-navigation')
                    expect(nav).to_be_hidden()
                    page.evaluate("window.sevenBeatitudes.setLearningContext(true)")
                    expect(nav).to_be_visible()
                    expect(nav.locator('.blessing-subnav > button')).to_have_count(3)
                    expect(nav.get_by_role('button',name='7 Days of Beatitudes 공개 게시판')).to_have_attribute('aria-current','page')
                    nav.get_by_role('button',name='Counting My Blessings... 일기 기록').click()
                    self.assertEqual(page.evaluate("window.blessingRoutes.at(-1)"),{'id':'studentJournalPage','options':{'journalPane':'archive'}})
                    nav.get_by_role('button',name='My Journal',exact=True).click()
                    self.assertEqual(page.evaluate("window.blessingRoutes.at(-1)"),{'id':'studentJournalPage','options':{'journalPane':'diary'}})
                    page.evaluate("window.sevenBeatitudes.setLearningContext(false)")
                    expect(nav).to_be_hidden()
                    toolbar=page.locator('.beatitudes-filter-toolbar')
                    expect(toolbar).to_have_count(1)
                    date=toolbar.get_by_label('일기 날짜 검색')
                    reset=toolbar.get_by_role('button',name='전체 보기')
                    refresh=page.locator('#sevenBeatitudesBoard > .month').get_by_role('button',name='새로고침')
                    expect(refresh).to_be_visible()
                    expect(toolbar.get_by_role('button',name='새로고침')).to_have_count(0)
                    for control in (date,reset):
                        self.assertAlmostEqual(control.bounding_box()['height'],38,delta=1)
                    for control in page.locator('.booking-history-filters input').all():
                        self.assertAlmostEqual(control.bounding_box()['height'],38,delta=1)
                    if width==1000:
                        self.assertAlmostEqual(date.bounding_box()['y'],reset.bounding_box()['y'],delta=1)
                    date.fill('2026-12-01')
                    reset.click()
                    expect(date).to_have_value('')
                    expect(page.get_by_text('아직 공유된 일기가 없어요.')).to_be_visible()
                    page.close()
            finally:
                browser.close()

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

    def test_reader_provider_failure_falls_back_without_losing_text(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<select id="voice"><option value="azure:female2">Azure</option></select><input id="speed" value="1"><input id="volume" value="80"><p id="status"></p>')
                learning=(ROOT/'frontend/js/learning-tools.js').read_text()
                code=learning[learning.index('function createSelectableSpeech('):learning.index('function speechControlIcon(')]
                page.add_script_tag(content="""
                  let student={id:'alice'},config={},heard=[],requests=[],positions=[];
                  function qaIdentity(){return 'student:alice'}
                  function defaultReadingVoice(){return 'azure:female2'}
                  function createPracticeSpeech(opts){let state='idle';return {start(t){heard.push(t);state='playing';opts.onWord(0)},stop(){state='idle'},pause(){state='paused'},get state(){return state}}}
                  async function learningApi(){return {enabled:true}}
                  async function azureReadingConsent(){return true}
                  function speechSlices(t){return [{text:'First',start:0},{text:'Second',start:8}]}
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
                learning=(ROOT/'frontend/js/learning-tools.js').read_text()
                code=learning[learning.index('const AZURE_ENGLISH_VOICES='):learning.index('function renderProfileVoice(')]
                page.add_script_tag(content="""
                    let student={speech_voice:'device:google'},admin=false,config={};
                    function make(tag,cls='',text=''){const e=document.createElement(tag);e.textContent=text;return e}
                    Object.defineProperty(window.speechSynthesis,'getVoices',{value:()=>[
                        {name:'Microsoft David Desktop',lang:'en-US',voiceURI:'david'},
                        {name:'Microsoft Zira Desktop',lang:'en-US',voiceURI:'zira'},
                        {name:'Microsoft Jenny Online (Natural)',lang:'en-US',voiceURI:'jenny'},
                        {name:'Google UK English Female',lang:'en-GB',voiceURI:'google-uk'}
                    ]});
                """+code)
                result=page.evaluate("""()=>{const el=document.querySelector('#voice');fillStudyVoices(el);return {choice:el.value,actual:preferredDeviceVoice(el.value).voiceURI,values:[...el.options].map(o=>o.value),microsoft:preferredDeviceVoice('device:microsoft').voiceURI}}""")
                self.assertEqual(result['choice'],'device:google')
                self.assertEqual(result['actual'],'google-uk')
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
                learning=(ROOT/'frontend/js/learning-tools.js').read_text()
                code=learning[learning.index('function speechSlices('):learning.index('function speechHighlighter(')]+learning[learning.index('function createPracticeSpeech('):learning.index('const AZURE_ENGLISH_VOICES=')]
                page.add_script_tag(content=code)
                page.evaluate("""()=>{window.positions=[];window.utterance=null;window.player=createPracticeSpeech({synth:{cancel(){},speak(u){window.utterance=u;u.onstart()}},createUtterance:text=>({text,rate:2}),configure(){},onState(){},onError(){},onWord:p=>positions.push(p)});player.start('One two three')}""")
                page.wait_for_function("positions.includes(4)")
                page.evaluate("player.stop()")
                self.assertIsNone(page.evaluate('positions.at(-1)'))
                page.wait_for_timeout(500)
                self.assertIsNone(page.evaluate('positions.at(-1)'))
            finally:
                browser.close()

    def test_diary_seek_control(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<div id="toolbar"></div>')
                learning=(ROOT/'frontend/js/learning-tools.js').read_text()
                page.add_script_tag(content="""const make=(tag,cls='',txt='')=>{const el=document.createElement(tag);el.className=cls;el.textContent=txt;return el};let sought=null;""")
                page.add_script_tag(content=learning[learning.index('function diarySeekControl('):learning.index('function createSelectableSpeech(')])
                page.evaluate("window.seekControl=diarySeekControl(document.querySelector('#toolbar'));seekControl.bind({seek(n){sought=n}})")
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
                    let owner='student:alice',items=[],practiceCalls=[],requests=[],aiConsentPrompts=0;
                    const consentStorage=new Map();
                    Object.defineProperty(window,'localStorage',{configurable:true,value:{getItem:key=>consentStorage.get(key)??null,setItem:(key,value)=>consentStorage.set(key,value),removeItem:key=>consentStorage.delete(key)}});
                    function view(id){if(currentStudioView==='studentJournalPage'&&id!==currentStudioView&&window.studentJournal?.beforeLeave(()=>view(id)))return;if(currentStudioView==='studentJournalPage'&&id!==currentStudioView)window.studentJournal?.close();currentStudioView=id;document.getElementById('myLessons').classList.toggle('hidden',id!=='myLessons');const journal=document.getElementById('studentJournalPage');journal?.classList.toggle('hidden',id!=='studentJournalPage');if(id==='studentJournalPage')window.studentJournal?.open()}
                    const qaIdentity=()=>owner;
                    const openPractice=(...args)=>{practiceCalls.push(args);args[5].append(document.createTextNode('Shadowing controls'))};
                    const openReadAloud=(title,text,parent)=>{parent.append(document.createTextNode('Reader controls'))};
                    const disposeInlineStudy=()=>{};
                    window.fetch=async(url,opts={})=>{
                      const d=opts.body?JSON.parse(opts.body):null;
                      requests.push(d);
                      if(url.includes('/api/student/diary/recordings'))return {ok:true,json:async()=>({items:[]})};
                      if(url.includes('/api/student/diary/topic'))return {ok:true,json:async()=>({topic:{day:'2026-12-15',source:'teacher',topic:'What made you smile today?',hint:'오늘 미소 지은 일',example:'I met a friend today.'}})};
                      if(d?.action==='save')items=[{day:d.day,original:d.original,rich:d.rich,custom_title:d.title||'',topic_title:d.title||'What made you smile today?',corrected:'',feedback:'',visibility:'private',updated:'v1'}];
                      if(d?.action==='publish'){items[0].visibility=d.visibility;return {ok:true,json:async()=>({ok:true})};}
                      if(d?.action==='correct'){items[0].corrected='I have a book.';items[0].feedback='have를 사용해요.';}
                      if(d?.action==='delete')items=[];
                      return {ok:true,json:async()=>({items,item:items[0],today:'2026-12-15',ai_enabled:true})};
                    };
                    window.confirm=message=>{if(message.includes('OpenAI'))aiConsentPrompts++;return true};
                """)
                learning=(ROOT/'frontend/js/learning-tools.js').read_text()
                bands=learning[learning.index('function pronunciationBand('):learning.index('function groupedPronunciationTips(')]
                page.add_script_tag(content=bands)
                rich=(ROOT/'frontend/js/rich-text.js').read_text()
                page.add_script_tag(content=rich[rich.index('const richFonts='):rich.index('function renderRich(')])
                page.add_script_tag(content=rich[rich.index('const richSizes='):rich.index('function richValue(')])
                transport=(ROOT/'frontend/js/booking-and-account.js').read_text()
                page.add_script_tag(content=transport[transport.index('async function studioJsonRequest('):transport.index('function button(')])
                page.add_script_tag(content=(ROOT/'frontend/js/student-diary.js').read_text())
                page.get_by_role('button',name='My Journal',exact=True).click()
                expect(page.locator('section#studentJournalPage')).to_be_visible()
                expect(page.locator('#myLessons')).to_be_hidden()
                self.assertEqual(page.locator('dialog[aria-label="My Journal"]').count(),0)
                editor=page.get_by_role('textbox',name='영어 일기')
                expect(editor).to_be_visible()
                expect(page.locator('.diary-shadowing-section .diary-saved-recordings')).to_be_visible()
                expect(page.get_by_text('지난 녹음 (0)',exact=True)).to_be_visible()
                expect(page.get_by_role('button',name='저장된 녹음 목록')).to_be_disabled()
                expect(page.get_by_role('heading',name='Learning Points')).not_to_be_visible()
                self.assertGreater(editor.bounding_box()['width'],280)
                self.assertEqual(page.get_by_label('글꼴',exact=True).input_value(),'Arial')
                self.assertTrue(editor.evaluate("e=>getComputedStyle(e).fontFamily.startsWith('Arial')"))
                self.assertEqual(editor.evaluate('e=>getComputedStyle(e).fontSize'),'18px')
                self.assertEqual(page.get_by_label('글자 크기',exact=True).input_value(),'4')
                self.assertGreaterEqual(editor.bounding_box()['height'],150)
                self.assertEqual(editor.evaluate('e=>getComputedStyle(e).color'),'rgb(31, 41, 55)')
                self.assertEqual(page.locator('.diary-title-field').evaluate('e=>getComputedStyle(e).display'),'grid')
                self.assertEqual(page.locator('.diary-reading-section').evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(243, 246, 240)')
                self.assertEqual(editor.evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(255, 255, 255)')
                self.assertEqual(page.locator('.diary-topic-box').evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(243, 244, 246)')
                self.assertEqual(page.locator('.diary-rich-toolbar').evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(248, 249, 250)')
                self.assertTrue(page.locator('.diary-rich-toolbar').evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                page.evaluate("""()=>document.querySelector('.diary-saved-recordings').dispatchEvent(new CustomEvent('diary-recordings-changed',{detail:{day:'2026-12-15',items:[{id:'sample',reference:'Hello',created:'2026-12-15T12:00:00'}]}}))""")
                expect(page.get_by_text('지난 녹음 (1)',exact=True)).to_be_visible()
                expect(page.get_by_role('button',name='저장된 녹음 목록')).to_be_enabled()
                page.get_by_role('button',name='저장된 녹음 목록').click()
                expect(page.locator('.diary-recording-item audio')).to_be_visible()
                page.locator('.diary-recording-item').get_by_role('button',name='삭제').click()
                expect(page.get_by_text('지난 녹음 (0)',exact=True)).to_be_visible()
                expect(page.get_by_text('What made you smile today?',exact=True)).to_be_visible()
                expect(page.get_by_text('I met a friend today.',exact=True)).to_be_visible()
                expect(page.locator('.diary-reading-section')).to_be_visible()
                expect(page.locator('.diary-shadowing-section')).to_be_visible()
                reader_card=page.locator('.diary-reading-section')
                shadow_card=page.locator('.diary-shadowing-section')
                for card in (reader_card,shadow_card):
                    self.assertEqual(card.evaluate("e=>getComputedStyle(e).borderTopStyle"),'solid')
                    self.assertEqual(card.evaluate("e=>getComputedStyle(e).borderRadius"),'10px')
                self.assertNotEqual(reader_card.evaluate("e=>getComputedStyle(e).backgroundColor"),
                                    shadow_card.evaluate("e=>getComputedStyle(e).backgroundColor"))
                self.assertGreaterEqual(shadow_card.bounding_box()['y'],
                                        reader_card.bounding_box()['y']+reader_card.bounding_box()['height']+7)
                page.get_by_role('textbox',name='Title (Topic)').fill('A happy moment')
                editor.fill('I has a book.')
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[1]'),'I has a book.')
                expect(page.get_by_text('자동 저장됨',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('items[0].original'),'I has a book.')
                editor.click()
                page.evaluate("""() => {const e=document.querySelector('.diary-rich-editor');const r=document.createRange();r.selectNodeContents(e);const s=getSelection();s.removeAllRanges();s.addRange(r)}""")
                page.get_by_role('button',name='굵게',exact=True).click()
                expect(editor.locator('b,strong,[style*="font-weight"]')).to_have_count(1)
                expect(page.get_by_text('자동 저장됨',exact=True)).to_be_visible()
                page.wait_for_function("items[0]?.rich?.[0]?.includes('<b>') || items[0]?.rich?.[0]?.includes('<strong>') || items[0]?.rich?.[0]?.includes('font-weight')")
                self.assertIn('I has a book.',page.evaluate('items[0].rich[0]'))
                for label in ['글꼴','글자 크기','기울임','글자색','형광펜']:
                    expect(page.get_by_label(label,exact=True)).to_be_visible()

                self.assertEqual(page.evaluate('items[0].custom_title'),'A happy moment')
                self.assertEqual(page.evaluate('items[0].visibility'),'private')
                page.get_by_role('button',name='저장',exact=True).click()
                page.get_by_role('button',name='전체 공개',exact=True).click()
                expect(page.get_by_role('button',name='확인',exact=True)).to_be_enabled()
                self.assertEqual(page.locator('.diary-publish-panel').evaluate("e=>getComputedStyle(e).borderTopWidth"),'0px')
                expect(page.locator('.diary-publish-panel')).not_to_contain_text('먼저 AI 교정')
                page.get_by_role('button',name='취소',exact=True).click()
                expect(page.get_by_role('button',name='AI 교정')).to_be_enabled()
                page.get_by_role('button',name='AI 교정').click()
                expect(page.get_by_text('I have a book.',exact=True)).to_be_visible()
                expect(editor).to_have_text('I has a book.')
                expect(page.get_by_role('heading',name='Before Edit')).to_be_visible()
                expect(page.get_by_role('heading',name='After Edit')).to_be_visible()
                expect(page.get_by_role('button',name='Dictation',exact=True)).to_have_count(0)
                expect(page.locator('.diary-shadowing-section')).to_be_visible()
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[1]'),'I have a book.')
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[4]'),True)
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[7]'),True)
                self.assertEqual(page.evaluate('aiConsentPrompts'),1)
                self.assertEqual(page.evaluate("consentStorage.get('ai_journal_openai_consent_v1:student%3Aalice')"),'true')
                editor.fill('I has another book.')
                expect(page.get_by_text('자동 저장됨',exact=True)).to_be_visible()
                page.get_by_role('button',name='AI 교정').click()
                expect(page.get_by_text('I have a book.',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('aiConsentPrompts'),1)
                page.get_by_role('button',name='AI 전송 동의 철회').click()
                self.assertIsNone(page.evaluate("consentStorage.get('ai_journal_openai_consent_v1:student%3Aalice')??null"))
                page.get_by_role('button',name='저장',exact=True).click()
                page.get_by_role('button',name='선생님만',exact=True).click()
                page.get_by_role('button',name='확인',exact=True).click()
                expect(page.locator('.journal-list')).to_contain_text('선생님만')
                expect(editor).to_have_count(0)
                expect(page.get_by_text('일기 기록',exact=True)).to_be_visible()
                expect(page.get_by_text('2026-12-15 - A happy moment',exact=True)).to_be_visible()
                page.get_by_role('button',name='일기 검색',exact=True).first.click()
                page.get_by_role('searchbox',name='일기 검색 (상단)').fill('not found')
                expect(page.get_by_text('검색 결과가 없어요.',exact=True)).to_be_visible()
                page.get_by_role('button',name='일기 검색',exact=True).last.click()
                expect(page.get_by_role('searchbox',name='일기 검색 (하단)')).to_have_value('not found')
                page.get_by_role('searchbox',name='일기 검색 (하단)').fill('happy')
                expect(page.get_by_text('2026-12-15 - A happy moment',exact=True)).to_be_visible()
                page.evaluate("owner='';student=null;document.getElementById('studentReaderOpen').hidden=true")
                expect(page.get_by_role('button',name='My Journal',exact=True)).to_be_hidden()
                expect(editor).to_have_count(0)
                self.assertEqual(errors,[])
            finally:
                browser.close()

    def test_feedback_available_when_readiness_check_fails(self):
        learning=(ROOT/'frontend/js/learning-tools.js').read_text()
        practice=learning[learning.index('function openPractice('):learning.index('\nlet studentMaterialEpoch')]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<main id="study"></main>')
                page.add_script_tag(content="""
                    const student={id:'alice'}, config={review:false}, learningEpoch=1;
                    const qaIdentity=()=> 'student:alice', canUseVocabulary=()=>true;
                    const make=(tag,cls='',txt='')=>{const el=document.createElement(tag);el.className=cls;el.textContent=txt;return el};
                    const button=(txt,cls,fn)=>{const b=make('button',cls,txt);b.onclick=fn;return b};
                    const speechControlIcon=(icon,label,fn)=>{const b=button(label,'speech-control-icon',fn);b.setAttribute('aria-label',label);return b};
                    const practiceUnits=t=>[{text:t,label:t}],speechSegments=t=>[t];
                    const speechHighlighter=()=>({clear(){},show(){}});
                    const speechWordMode=panel=>{const i=make('input');i.type='checkbox';panel.append(i);return i};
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
                page.add_script_tag(content=learning[learning.index('function diarySeekControl('):learning.index('function createSelectableSpeech(')])
                page.add_script_tag(content=learning[learning.index('let floatingReader=null;'):learning.index('function inlineAssessment(')])
                page.add_script_tag(content=practice)
                page.evaluate("openPractice('My Journal','Hello world.',[],false,true,document.querySelector('#study'),null,true,'2026-12-15')")
                feedback=page.get_by_role('button',name='발음 피드백',exact=True)
                shadow=page.get_by_role('checkbox',name='음성을 들으며 동시에 따라 말하기 (이어폰 권장)')
                expect(shadow).not_to_be_checked()
                expect(feedback).to_be_disabled()
                page.get_by_role('button',name='녹음',exact=True).click()
                expect(page.get_by_role('button',name='녹음 종료',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('speechStarts'),0)
                page.get_by_role('button',name='녹음 종료',exact=True).click()
                expect(feedback).to_be_enabled()
                feedback.click()
                expect(page.get_by_text('Temporary assessment error',exact=True)).to_be_visible()
                expect(feedback).to_be_enabled()
                feedback.click()
                expect(page.get_by_text('Practice your pronunciation',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('attempts'),2)
                page.get_by_role('button',name='듣기',exact=True).click()
                self.assertEqual(page.evaluate('speechStarts'),1)
                shadow.check()
                page.get_by_role('button',name='녹음',exact=True).click()
                expect(page.get_by_role('button',name='녹음 종료',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('speechStarts'),2)
                page.get_by_role('button',name='녹음 종료',exact=True).click()
            finally:
                browser.close()
,learning,re.M).group(0)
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
                    page.add_script_tag(content="""const $=s=>document.querySelector(s);
                    const make=(tag,cls='',txt='')=>{const e=document.createElement(tag);e.className=cls;e.textContent=txt;return e};
                    const button=(t,c,fn)=>{const e=make('button',c,t);e.onclick=fn;return e};
                    const qaIdentity=()=> 'teacher'; const qaTimestamp=()=> 'Now';
                    let materialPageOwner='student-a',materialPageSelected='material-a',materialEditing=false,materialPageNotes=[];
                    const disposeInlineStudy=()=>{}; const renderRich=(e,t)=>{e.textContent=t||''};
                    const attachButton=()=>make('button','secondary','Download');
                    const paintMaterialStudentNotes=()=>{};
                    const openReadAloud=(title,text,parent)=>parent.append(make('div','read-inline','Reader: '+text));
                    const openPractice=(title,text,ex,paragraph,shadow,parent)=>{if(shadow)parent.append(make('div','shadow-inline','Shadowing: '+text))};
                    const api=async(path,payload)=>({pages:[{page:1,text:'Practice this transcript.',source:'text'}]});""")
                    page.add_script_tag(content=helpers)
                    page.evaluate("""showTeacherMaterial({id:'material-a',title:'Transcript',text:'',attachment:{name:'sample.txt',data:'dGVzdA=='}})""")
                    expect(page.get_by_text('Reader: Practice this transcript.')).to_be_visible()
                    expect(page.get_by_text('Shadowing: Practice this transcript.')).to_be_visible()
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
        self.assertEqual(layers[-1],'frontend/styles/readability.html')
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
                    self.assertEqual(prop('.diary-reading-section','backgroundColor'),'rgb(243, 246, 240)')
                    self.assertEqual(prop('.diary-shadowing-section','backgroundColor'),'rgb(246, 243, 250)')
                    for selector in ('.diary-reading-section','.diary-shadowing-section','.read-inline','.shadow-inline','.list-filters'):
                        self.assertEqual(prop(selector,'borderTopStyle'),'solid')
                    self.assertEqual(prop('.learning-feedback','backgroundColor'),'rgb(243, 244, 246)')
                    self.assertEqual(prop('.list-filters','backgroundColor'),'rgb(246, 243, 250)')
                    page.close()
            finally:
                browser.close()

    def test_shared_error_notification_visible_deduplicated_and_dismissible(self):
        import re
        source=(ROOT/'static/index.html').read_text(encoding='utf-8')
        layers=re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source)
        styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in layers)
        script=(ROOT/'frontend/js/shared-notifications.js').read_text(encoding='utf-8')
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

    def test_beatitudes_filter_controls_align(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                for width in (1000,390):
                    page=browser.new_page(viewport={'width':width,'height':800})
                    import re
                    source=(ROOT/'static/index.html').read_text(encoding='utf-8')
                    layers=re.findall(r'STUDIO_INCLUDE:(frontend/styles/[^ ]+)',source)
                    styles=''.join((ROOT/path).read_text(encoding='utf-8') for path in layers)
                    page.set_content(styles+"""<main class="wrap"><section id="myLessons"><button id="studentReaderOpen">Reader</button></section>
                    <button id="sevenBeatitudesNav">Community</button><section id="sevenBeatitudes">
                    <div class="hero"><div class="community-page-heading"><h1>7 Days of Beatitudes</h1><p class="community-intro">일상 속 감사와 축복을 영어로 나누는 공간</p></div></div>
                    <div class="card" id="sevenBeatitudesBoard"><div class="month"><h2>게시글</h2><button id="sevenBeatitudesRefresh" class="secondary">새로고침</button></div><div id="sevenBeatitudesFilters" class="board-actions"></div><div id="sevenBeatitudesTopic" hidden></div>
                    <p id="sevenBeatitudesStatus"></p><div id="sevenBeatitudesFeed"></div><button id="sevenBeatitudesMore" hidden>더 보기</button></div></section><section id="profile"><div class="booking-history-filters"><label>검색<input type="search"></label><label>날짜<input type="date"></label></div></section></main>""")
                    page.add_script_tag(content="""let local=false,student={id:'alice'},config={review:false},currentStudioView='sevenBeatitudes';
                    const qaIdentity=()=> 'student:alice'; window.blessingRoutes=[]; const view=(id,replace,options)=>window.blessingRoutes.push({id,options});
                    window.fetch=async()=>({ok:true,json:async()=>({items:[],has_more:false})});""")
                    transport=(ROOT/'frontend/js/booking-and-account.js').read_text()
                    page.add_script_tag(content=transport[transport.index('async function studioJsonRequest('):transport.index('function button(')])
                    page.add_script_tag(content=(ROOT/'frontend/js/student-diary.js').read_text())
                    nav=page.locator('#sevenBeatitudes .blessing-community-navigation')
                    expect(nav).to_be_hidden()
                    page.evaluate("window.sevenBeatitudes.setLearningContext(true)")
                    expect(nav).to_be_visible()
                    expect(nav.locator('.blessing-subnav > button')).to_have_count(3)
                    expect(nav.get_by_role('button',name='7 Days of Beatitudes 공개 게시판')).to_have_attribute('aria-current','page')
                    nav.get_by_role('button',name='Counting My Blessings... 일기 기록').click()
                    self.assertEqual(page.evaluate("window.blessingRoutes.at(-1)"),{'id':'studentJournalPage','options':{'journalPane':'archive'}})
                    nav.get_by_role('button',name='My Journal',exact=True).click()
                    self.assertEqual(page.evaluate("window.blessingRoutes.at(-1)"),{'id':'studentJournalPage','options':{'journalPane':'diary'}})
                    page.evaluate("window.sevenBeatitudes.setLearningContext(false)")
                    expect(nav).to_be_hidden()
                    toolbar=page.locator('.beatitudes-filter-toolbar')
                    expect(toolbar).to_have_count(1)
                    date=toolbar.get_by_label('일기 날짜 검색')
                    reset=toolbar.get_by_role('button',name='전체 보기')
                    refresh=page.locator('#sevenBeatitudesBoard > .month').get_by_role('button',name='새로고침')
                    expect(refresh).to_be_visible()
                    expect(toolbar.get_by_role('button',name='새로고침')).to_have_count(0)
                    for control in (date,reset):
                        self.assertAlmostEqual(control.bounding_box()['height'],38,delta=1)
                    for control in page.locator('.booking-history-filters input').all():
                        self.assertAlmostEqual(control.bounding_box()['height'],38,delta=1)
                    if width==1000:
                        self.assertAlmostEqual(date.bounding_box()['y'],reset.bounding_box()['y'],delta=1)
                    date.fill('2026-12-01')
                    reset.click()
                    expect(date).to_have_value('')
                    expect(page.get_by_text('아직 공유된 일기가 없어요.')).to_be_visible()
                    page.close()
            finally:
                browser.close()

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

    def test_reader_provider_failure_falls_back_without_losing_text(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<select id="voice"><option value="azure:female2">Azure</option></select><input id="speed" value="1"><input id="volume" value="80"><p id="status"></p>')
                learning=(ROOT/'frontend/js/learning-tools.js').read_text()
                code=learning[learning.index('function createSelectableSpeech('):learning.index('function speechControlIcon(')]
                page.add_script_tag(content="""
                  let student={id:'alice'},config={},heard=[],requests=[],positions=[];
                  function qaIdentity(){return 'student:alice'}
                  function defaultReadingVoice(){return 'azure:female2'}
                  function createPracticeSpeech(opts){let state='idle';return {start(t){heard.push(t);state='playing';opts.onWord(0)},stop(){state='idle'},pause(){state='paused'},get state(){return state}}}
                  async function learningApi(){return {enabled:true}}
                  async function azureReadingConsent(){return true}
                  function speechSlices(t){return [{text:'First',start:0},{text:'Second',start:8}]}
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
                learning=(ROOT/'frontend/js/learning-tools.js').read_text()
                code=learning[learning.index('const AZURE_ENGLISH_VOICES='):learning.index('function renderProfileVoice(')]
                page.add_script_tag(content="""
                    let student={speech_voice:'device:google'},admin=false,config={};
                    function make(tag,cls='',text=''){const e=document.createElement(tag);e.textContent=text;return e}
                    Object.defineProperty(window.speechSynthesis,'getVoices',{value:()=>[
                        {name:'Microsoft David Desktop',lang:'en-US',voiceURI:'david'},
                        {name:'Microsoft Zira Desktop',lang:'en-US',voiceURI:'zira'},
                        {name:'Microsoft Jenny Online (Natural)',lang:'en-US',voiceURI:'jenny'},
                        {name:'Google UK English Female',lang:'en-GB',voiceURI:'google-uk'}
                    ]});
                """+code)
                result=page.evaluate("""()=>{const el=document.querySelector('#voice');fillStudyVoices(el);return {choice:el.value,actual:preferredDeviceVoice(el.value).voiceURI,values:[...el.options].map(o=>o.value),microsoft:preferredDeviceVoice('device:microsoft').voiceURI}}""")
                self.assertEqual(result['choice'],'device:google')
                self.assertEqual(result['actual'],'google-uk')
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
                learning=(ROOT/'frontend/js/learning-tools.js').read_text()
                code=learning[learning.index('function speechSlices('):learning.index('function speechHighlighter(')]+learning[learning.index('function createPracticeSpeech('):learning.index('const AZURE_ENGLISH_VOICES=')]
                page.add_script_tag(content=code)
                page.evaluate("""()=>{window.positions=[];window.utterance=null;window.player=createPracticeSpeech({synth:{cancel(){},speak(u){window.utterance=u;u.onstart()}},createUtterance:text=>({text,rate:2}),configure(){},onState(){},onError(){},onWord:p=>positions.push(p)});player.start('One two three')}""")
                page.wait_for_function("positions.includes(4)")
                page.evaluate("player.stop()")
                self.assertIsNone(page.evaluate('positions.at(-1)'))
                page.wait_for_timeout(500)
                self.assertIsNone(page.evaluate('positions.at(-1)'))
            finally:
                browser.close()

    def test_diary_seek_control(self):
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<div id="toolbar"></div>')
                learning=(ROOT/'frontend/js/learning-tools.js').read_text()
                page.add_script_tag(content="""const make=(tag,cls='',txt='')=>{const el=document.createElement(tag);el.className=cls;el.textContent=txt;return el};let sought=null;""")
                page.add_script_tag(content=learning[learning.index('function diarySeekControl('):learning.index('function createSelectableSpeech(')])
                page.evaluate("window.seekControl=diarySeekControl(document.querySelector('#toolbar'));seekControl.bind({seek(n){sought=n}})")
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
                    let owner='student:alice',items=[],practiceCalls=[],requests=[],aiConsentPrompts=0;
                    const consentStorage=new Map();
                    Object.defineProperty(window,'localStorage',{configurable:true,value:{getItem:key=>consentStorage.get(key)??null,setItem:(key,value)=>consentStorage.set(key,value),removeItem:key=>consentStorage.delete(key)}});
                    function view(id){if(currentStudioView==='studentJournalPage'&&id!==currentStudioView&&window.studentJournal?.beforeLeave(()=>view(id)))return;if(currentStudioView==='studentJournalPage'&&id!==currentStudioView)window.studentJournal?.close();currentStudioView=id;document.getElementById('myLessons').classList.toggle('hidden',id!=='myLessons');const journal=document.getElementById('studentJournalPage');journal?.classList.toggle('hidden',id!=='studentJournalPage');if(id==='studentJournalPage')window.studentJournal?.open()}
                    const qaIdentity=()=>owner;
                    const openPractice=(...args)=>{practiceCalls.push(args);args[5].append(document.createTextNode('Shadowing controls'))};
                    const openReadAloud=(title,text,parent)=>{parent.append(document.createTextNode('Reader controls'))};
                    const disposeInlineStudy=()=>{};
                    window.fetch=async(url,opts={})=>{
                      const d=opts.body?JSON.parse(opts.body):null;
                      requests.push(d);
                      if(url.includes('/api/student/diary/recordings'))return {ok:true,json:async()=>({items:[]})};
                      if(url.includes('/api/student/diary/topic'))return {ok:true,json:async()=>({topic:{day:'2026-12-15',source:'teacher',topic:'What made you smile today?',hint:'오늘 미소 지은 일',example:'I met a friend today.'}})};
                      if(d?.action==='save')items=[{day:d.day,original:d.original,rich:d.rich,custom_title:d.title||'',topic_title:d.title||'What made you smile today?',corrected:'',feedback:'',visibility:'private',updated:'v1'}];
                      if(d?.action==='publish'){items[0].visibility=d.visibility;return {ok:true,json:async()=>({ok:true})};}
                      if(d?.action==='correct'){items[0].corrected='I have a book.';items[0].feedback='have를 사용해요.';}
                      if(d?.action==='delete')items=[];
                      return {ok:true,json:async()=>({items,item:items[0],today:'2026-12-15',ai_enabled:true})};
                    };
                    window.confirm=message=>{if(message.includes('OpenAI'))aiConsentPrompts++;return true};
                """)
                learning=(ROOT/'frontend/js/learning-tools.js').read_text()
                bands=learning[learning.index('function pronunciationBand('):learning.index('function groupedPronunciationTips(')]
                page.add_script_tag(content=bands)
                rich=(ROOT/'frontend/js/rich-text.js').read_text()
                page.add_script_tag(content=rich[rich.index('const richFonts='):rich.index('function renderRich(')])
                page.add_script_tag(content=rich[rich.index('const richSizes='):rich.index('function richValue(')])
                transport=(ROOT/'frontend/js/booking-and-account.js').read_text()
                page.add_script_tag(content=transport[transport.index('async function studioJsonRequest('):transport.index('function button(')])
                page.add_script_tag(content=(ROOT/'frontend/js/student-diary.js').read_text())
                page.get_by_role('button',name='My Journal',exact=True).click()
                expect(page.locator('section#studentJournalPage')).to_be_visible()
                expect(page.locator('#myLessons')).to_be_hidden()
                self.assertEqual(page.locator('dialog[aria-label="My Journal"]').count(),0)
                editor=page.get_by_role('textbox',name='영어 일기')
                expect(editor).to_be_visible()
                expect(page.locator('.diary-shadowing-section .diary-saved-recordings')).to_be_visible()
                expect(page.get_by_text('지난 녹음 (0)',exact=True)).to_be_visible()
                expect(page.get_by_role('button',name='저장된 녹음 목록')).to_be_disabled()
                expect(page.get_by_role('heading',name='Learning Points')).not_to_be_visible()
                self.assertGreater(editor.bounding_box()['width'],280)
                self.assertEqual(page.get_by_label('글꼴',exact=True).input_value(),'Arial')
                self.assertTrue(editor.evaluate("e=>getComputedStyle(e).fontFamily.startsWith('Arial')"))
                self.assertEqual(editor.evaluate('e=>getComputedStyle(e).fontSize'),'18px')
                self.assertEqual(page.get_by_label('글자 크기',exact=True).input_value(),'4')
                self.assertGreaterEqual(editor.bounding_box()['height'],150)
                self.assertEqual(editor.evaluate('e=>getComputedStyle(e).color'),'rgb(31, 41, 55)')
                self.assertEqual(page.locator('.diary-title-field').evaluate('e=>getComputedStyle(e).display'),'grid')
                self.assertEqual(page.locator('.diary-reading-section').evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(243, 246, 240)')
                self.assertEqual(editor.evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(255, 255, 255)')
                self.assertEqual(page.locator('.diary-topic-box').evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(243, 244, 246)')
                self.assertEqual(page.locator('.diary-rich-toolbar').evaluate('e=>getComputedStyle(e).backgroundColor'),'rgb(248, 249, 250)')
                self.assertTrue(page.locator('.diary-rich-toolbar').evaluate('e=>e.scrollWidth<=e.clientWidth+1'))
                page.evaluate("""()=>document.querySelector('.diary-saved-recordings').dispatchEvent(new CustomEvent('diary-recordings-changed',{detail:{day:'2026-12-15',items:[{id:'sample',reference:'Hello',created:'2026-12-15T12:00:00'}]}}))""")
                expect(page.get_by_text('지난 녹음 (1)',exact=True)).to_be_visible()
                expect(page.get_by_role('button',name='저장된 녹음 목록')).to_be_enabled()
                page.get_by_role('button',name='저장된 녹음 목록').click()
                expect(page.locator('.diary-recording-item audio')).to_be_visible()
                page.locator('.diary-recording-item').get_by_role('button',name='삭제').click()
                expect(page.get_by_text('지난 녹음 (0)',exact=True)).to_be_visible()
                expect(page.get_by_text('What made you smile today?',exact=True)).to_be_visible()
                expect(page.get_by_text('I met a friend today.',exact=True)).to_be_visible()
                expect(page.locator('.diary-reading-section')).to_be_visible()
                expect(page.locator('.diary-shadowing-section')).to_be_visible()
                reader_card=page.locator('.diary-reading-section')
                shadow_card=page.locator('.diary-shadowing-section')
                for card in (reader_card,shadow_card):
                    self.assertEqual(card.evaluate("e=>getComputedStyle(e).borderTopStyle"),'solid')
                    self.assertEqual(card.evaluate("e=>getComputedStyle(e).borderRadius"),'10px')
                self.assertNotEqual(reader_card.evaluate("e=>getComputedStyle(e).backgroundColor"),
                                    shadow_card.evaluate("e=>getComputedStyle(e).backgroundColor"))
                self.assertGreaterEqual(shadow_card.bounding_box()['y'],
                                        reader_card.bounding_box()['y']+reader_card.bounding_box()['height']+7)
                page.get_by_role('textbox',name='Title (Topic)').fill('A happy moment')
                editor.fill('I has a book.')
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[1]'),'I has a book.')
                expect(page.get_by_text('자동 저장됨',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('items[0].original'),'I has a book.')
                editor.click()
                page.evaluate("""() => {const e=document.querySelector('.diary-rich-editor');const r=document.createRange();r.selectNodeContents(e);const s=getSelection();s.removeAllRanges();s.addRange(r)}""")
                page.get_by_role('button',name='굵게',exact=True).click()
                expect(editor.locator('b,strong,[style*="font-weight"]')).to_have_count(1)
                expect(page.get_by_text('자동 저장됨',exact=True)).to_be_visible()
                page.wait_for_function("items[0]?.rich?.[0]?.includes('<b>') || items[0]?.rich?.[0]?.includes('<strong>') || items[0]?.rich?.[0]?.includes('font-weight')")
                self.assertIn('I has a book.',page.evaluate('items[0].rich[0]'))
                for label in ['글꼴','글자 크기','기울임','글자색','형광펜']:
                    expect(page.get_by_label(label,exact=True)).to_be_visible()

                self.assertEqual(page.evaluate('items[0].custom_title'),'A happy moment')
                self.assertEqual(page.evaluate('items[0].visibility'),'private')
                page.get_by_role('button',name='저장',exact=True).click()
                page.get_by_role('button',name='전체 공개',exact=True).click()
                expect(page.get_by_role('button',name='확인',exact=True)).to_be_enabled()
                self.assertEqual(page.locator('.diary-publish-panel').evaluate("e=>getComputedStyle(e).borderTopWidth"),'0px')
                expect(page.locator('.diary-publish-panel')).not_to_contain_text('먼저 AI 교정')
                page.get_by_role('button',name='취소',exact=True).click()
                expect(page.get_by_role('button',name='AI 교정')).to_be_enabled()
                page.get_by_role('button',name='AI 교정').click()
                expect(page.get_by_text('I have a book.',exact=True)).to_be_visible()
                expect(editor).to_have_text('I has a book.')
                expect(page.get_by_role('heading',name='Before Edit')).to_be_visible()
                expect(page.get_by_role('heading',name='After Edit')).to_be_visible()
                expect(page.get_by_role('button',name='Dictation',exact=True)).to_have_count(0)
                expect(page.locator('.diary-shadowing-section')).to_be_visible()
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[1]'),'I have a book.')
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[4]'),True)
                self.assertEqual(page.evaluate('practiceCalls.at(-1)[7]'),True)
                self.assertEqual(page.evaluate('aiConsentPrompts'),1)
                self.assertEqual(page.evaluate("consentStorage.get('ai_journal_openai_consent_v1:student%3Aalice')"),'true')
                editor.fill('I has another book.')
                expect(page.get_by_text('자동 저장됨',exact=True)).to_be_visible()
                page.get_by_role('button',name='AI 교정').click()
                expect(page.get_by_text('I have a book.',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('aiConsentPrompts'),1)
                page.get_by_role('button',name='AI 전송 동의 철회').click()
                self.assertIsNone(page.evaluate("consentStorage.get('ai_journal_openai_consent_v1:student%3Aalice')??null"))
                page.get_by_role('button',name='저장',exact=True).click()
                page.get_by_role('button',name='선생님만',exact=True).click()
                page.get_by_role('button',name='확인',exact=True).click()
                expect(page.locator('.journal-list')).to_contain_text('선생님만')
                expect(editor).to_have_count(0)
                expect(page.get_by_text('일기 기록',exact=True)).to_be_visible()
                expect(page.get_by_text('2026-12-15 - A happy moment',exact=True)).to_be_visible()
                page.get_by_role('button',name='일기 검색',exact=True).first.click()
                page.get_by_role('searchbox',name='일기 검색 (상단)').fill('not found')
                expect(page.get_by_text('검색 결과가 없어요.',exact=True)).to_be_visible()
                page.get_by_role('button',name='일기 검색',exact=True).last.click()
                expect(page.get_by_role('searchbox',name='일기 검색 (하단)')).to_have_value('not found')
                page.get_by_role('searchbox',name='일기 검색 (하단)').fill('happy')
                expect(page.get_by_text('2026-12-15 - A happy moment',exact=True)).to_be_visible()
                page.evaluate("owner='';student=null;document.getElementById('studentReaderOpen').hidden=true")
                expect(page.get_by_role('button',name='My Journal',exact=True)).to_be_hidden()
                expect(editor).to_have_count(0)
                self.assertEqual(errors,[])
            finally:
                browser.close()

    def test_feedback_available_when_readiness_check_fails(self):
        learning=(ROOT/'frontend/js/learning-tools.js').read_text()
        practice=learning[learning.index('function openPractice('):learning.index('\nlet studentMaterialEpoch')]
        with sync_playwright() as p:
            browser=p.chromium.launch(headless=True,args=['--no-sandbox'])
            try:
                page=browser.new_page()
                page.set_content('<main id="study"></main>')
                page.add_script_tag(content="""
                    const student={id:'alice'}, config={review:false}, learningEpoch=1;
                    const qaIdentity=()=> 'student:alice', canUseVocabulary=()=>true;
                    const make=(tag,cls='',txt='')=>{const el=document.createElement(tag);el.className=cls;el.textContent=txt;return el};
                    const button=(txt,cls,fn)=>{const b=make('button',cls,txt);b.onclick=fn;return b};
                    const speechControlIcon=(icon,label,fn)=>{const b=button(label,'speech-control-icon',fn);b.setAttribute('aria-label',label);return b};
                    const practiceUnits=t=>[{text:t,label:t}],speechSegments=t=>[t];
                    const speechHighlighter=()=>({clear(){},show(){}});
                    const speechWordMode=panel=>{const i=make('input');i.type='checkbox';panel.append(i);return i};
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
                page.add_script_tag(content=learning[learning.index('function diarySeekControl('):learning.index('function createSelectableSpeech(')])
                page.add_script_tag(content=learning[learning.index('let floatingReader=null;'):learning.index('function inlineAssessment(')])
                page.add_script_tag(content=practice)
                page.evaluate("openPractice('My Journal','Hello world.',[],false,true,document.querySelector('#study'),null,true,'2026-12-15')")
                feedback=page.get_by_role('button',name='발음 피드백',exact=True)
                shadow=page.get_by_role('checkbox',name='음성을 들으며 동시에 따라 말하기 (이어폰 권장)')
                expect(shadow).not_to_be_checked()
                expect(feedback).to_be_disabled()
                page.get_by_role('button',name='녹음',exact=True).click()
                expect(page.get_by_role('button',name='녹음 종료',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('speechStarts'),0)
                page.get_by_role('button',name='녹음 종료',exact=True).click()
                expect(feedback).to_be_enabled()
                feedback.click()
                expect(page.get_by_text('Temporary assessment error',exact=True)).to_be_visible()
                expect(feedback).to_be_enabled()
                feedback.click()
                expect(page.get_by_text('Practice your pronunciation',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('attempts'),2)
                page.get_by_role('button',name='듣기',exact=True).click()
                self.assertEqual(page.evaluate('speechStarts'),1)
                shadow.check()
                page.get_by_role('button',name='녹음',exact=True).click()
                expect(page.get_by_role('button',name='녹음 종료',exact=True)).to_be_visible()
                self.assertEqual(page.evaluate('speechStarts'),2)
                page.get_by_role('button',name='녹음 종료',exact=True).click()
            finally:
                browser.close()
