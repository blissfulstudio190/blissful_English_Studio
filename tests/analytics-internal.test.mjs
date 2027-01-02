import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const {client:source,frame:frameSource} = JSON.parse(readFileSync(0, 'utf8'));
const consentKey = 'blissful.analytics.consent.v1';
const exclusionKey = 'blissful.analytics.internal.v1';
const exclusionCookie = 'blissful_analytics_excluded';
function browser({ url='https://studio.example/', storage=new Map(), cookies=new Map(), webdriver=false, teacher=false, referrer='' }={}) {
  let now=100000, intervalId=0;const intervals=new Map();
  const frames=[], messages=[], handlers=new Map(), docHandlers=new Map();
  function element(tag) {
    return { tag, children:[], style:{}, hidden:false,
      append(...children) { this.children.push(...children); },
      setAttribute(){}, remove(){this.removed=true;},
    };
  }
  const body=element('body'), footer=element('footer');
  const document={
    body, referrer, hidden:false, currentScript:{dataset:{}}, documentElement:{scrollHeight:1000},
    querySelector(){return footer;},
    createElement(tag){
      const el=element(tag);
      if(tag==='iframe'){frames.push(el);el.contentWindow={postMessage(message){messages.push(message);}};}
      return el;
    },
    addEventListener(name,fn){const current=docHandlers.get(name)||[];current.push(fn);docHandlers.set(name,current);},
    get cookie(){return [...cookies].map(([key,value])=>key+'='+value).join('; ');},
    set cookie(value){
      const [pair,...attrs]=value.split(';');
      const [key,val]=pair.split('=');
      if(attrs.some(attr=>attr.trim()==='Max-Age=0'))cookies.delete(key);
      else cookies.set(key,val);
    }
  };
  const location=new URL(url);
  const window={addEventListener(name,fn){handlers.set(name,fn);}};
  window.parent=window;
  const env=vm.createContext({window,document,location,navigator:{webdriver},URL,URLSearchParams,
    localStorage:{getItem:key=>storage.get(key)??null,setItem:(key,value)=>storage.set(key,value),removeItem:key=>storage.delete(key)},
    setTimeout,clearTimeout,Date:{now:()=>now}, setInterval:fn=>{const id=++intervalId;intervals.set(id,fn);return id;},clearInterval:id=>intervals.delete(id),innerHeight:500,scrollY:0});
  vm.runInContext(source+(teacher?'\nwindow.blissfulAnalytics?.excludeTeacher();':''),env);
  const api=window.blissfulAnalytics;
  const activeFrames=()=>frames.filter(frame=>!frame.removed);
  const controls=()=>body.children.find(el=>el.tag==='div').children.filter(el=>el.tag==='button');
  const ready=()=>{const frame=activeFrames()[0];handlers.get('message')({origin:location.origin,source:frame.contentWindow,data:{type:'blissful-ga-ready'}});};
  return {api,frames,messages,activeFrames,controls,ready,handlers,storage,cookies,document,
    tick(ms){now+=ms;for(const fn of [...intervals.values()])fn();},
    advance(ms){now+=ms;},dispatch(name,event={}){for(const fn of docHandlers.get(name)||[])fn(event);},intervals};
}
test('ordinary consented visitors generate allowlisted events only',()=>{
  const b=browser({storage:new Map([[consentKey,'yes']])});
  b.api.view('account');assert.equal(b.activeFrames().length,1);
  b.ready();assert.equal(b.messages[0].name,'page_view');
  assert.equal(b.api.send('sign_up'),true);
  assert.equal(b.api.send('not_allowlisted'),false);
  b.api.view('studentJournalPage',{signed:true});
  assert.equal(b.messages.at(-1).view,'studentJournalPage');
  b.api.view('adminMaterialsPage',{signed:true,excluded:true});
  assert.equal(b.activeFrames().length,0);
});
test('test browser toggle persists across reload and can be reset without bypassing consent',()=>{
  const storage=new Map([[consentKey,'yes']]),cookies=new Map();
  const b=browser({storage,cookies});
  b.api.view('account');b.controls()[2].onclick();
  assert.equal(b.activeFrames().length,0);assert.equal(b.api.send('sign_up'),false);
  assert.equal(storage.get(exclusionKey),'1');assert.equal(cookies.get(exclusionCookie),'1');
  const reloaded=browser({storage,cookies});
  reloaded.api.view('account');assert.equal(reloaded.frames.length,0);
  reloaded.controls()[2].onclick();
  assert.equal(storage.has(exclusionKey),false);assert.equal(cookies.has(exclusionCookie),false);
  assert.equal(reloaded.activeFrames().length,1);
  const unconsented=browser({storage:new Map([[exclusionKey,'1']]),cookies:new Map([[exclusionCookie,'1']])});
  unconsented.api.view('account');unconsented.controls()[2].onclick();
  assert.equal(unconsented.frames.length,0);
});
test('teacher login stops queued tracking; stays excluded after logout and on public pages',()=>{
  const storage=new Map([[consentKey,'yes']]),cookies=new Map();
  const b=browser({storage,cookies});
  b.api.view('account');assert.equal(b.activeFrames().length,1);
  b.api.excludeTeacher();assert.equal(b.activeFrames().length,0);
  assert.equal(b.api.send('trial_interest'),false);
  b.api.view('teacher',{excluded:true});assert.equal(b.controls()[2].disabled,true);
  const publicPage=browser({url:'https://studio.example/public/about',storage,cookies});
  publicPage.api.view('about');assert.equal(publicPage.frames.length,0);
  const authenticated=browser({teacher:true,storage:new Map([[consentKey,'yes']])});
  authenticated.api.view('about');assert.equal(authenticated.frames.length,0);
  assert.equal(authenticated.storage.get(exclusionKey),'1');
});
test('first-load test URL, teacher cookie and automated browser never initialize analytics',()=>{
  for(const opts of [{url:'https://studio.example/?analytics=off'},{webdriver:true},{cookies:new Map([[exclusionCookie,'1']])}]){
    const b=browser({...opts,storage:new Map([[consentKey,'yes']])});
    b.api.view('account');assert.equal(b.frames.length,0);
    assert.equal(b.api.send('sign_up'),false);
  }
});
test('other open tabs stop collecting when the exclusion flag changes',()=>{
  const storage=new Map([[consentKey,'yes']]),cookies=new Map();
  const b=browser({storage,cookies});
  b.api.view('account');assert.equal(b.activeFrames().length,1);
  storage.set(exclusionKey,'1');cookies.set(exclusionCookie,'1');
  b.handlers.get('storage')({key:exclusionKey});
  assert.equal(b.activeFrames().length,0);assert.equal(b.api.send('sign_up'),false);
});

test('student test browser stays excluded through signed-in practice, logout and return',()=>{
  const storage=new Map([[consentKey,'yes']]),cookies=new Map();
  const optedOut=browser({url:'https://studio.example/?analytics=off',storage,cookies});
  optedOut.api.view('account');
  assert.equal(optedOut.frames.length,0);
  for(const [view,options] of [['studentJournalPage',{signed:true}],['account',{}],['about',{}]]){
    const next=browser({storage,cookies});
    next.api.view(view,options);
    assert.equal(next.frames.length,0);
    assert.equal(next.api.send('trial_interest'),false);
    assert.equal(next.messages.length,0);
  }
  assert.equal(cookies.get(exclusionCookie),'1');
  assert.equal(storage.get(exclusionKey),'1');
});

test('only signed-in students track fixed learning views, never private content',()=>{
 const b=browser({storage:new Map([[consentKey,'yes']])});
 b.api.view('studentJournalPage');assert.equal(b.frames.length,0);
 b.api.view('myLessons',{signed:true,learningTab:'lessons'});b.ready();
 assert.equal(b.messages[0].view,'learningNotes');
 b.api.learningTab('lessons');assert.equal(b.messages.length,1);
 b.api.learningTab('vocab');assert.equal(b.messages.at(-1).view,'learningVocabulary');
 b.api.learningTab('opic');assert.equal(b.messages.at(-1).view,'learningOPIc');
 b.api.learningTab('toeicSpeaking');assert.equal(b.messages.at(-1).view,'learningTOEIC');
 b.api.learningTab('speaking');assert.equal(b.messages.at(-1).view,'learningOPIc');
 b.dispatch('click',{isTrusted:true,target:{closest:sel=>sel.includes('data-speaking-exam')?{dataset:{speakingExam:'toss'}}:null}});
 assert.equal(b.messages.at(-1).view,'learningTOEIC');
 b.api.learningTab('secret-student-name');assert.equal(b.messages.at(-1).view,'learningTOEIC');
 b.api.view('studentJournalPage',{signed:true});assert.equal(b.messages.at(-1).view,'studentJournalPage');
 b.api.send('page_view',{private_text:'do not transmit'});assert.deepEqual(Object.keys(b.messages.at(-1).params),[]);
 b.api.view('teacherReaderPage',{signed:true});assert.equal(b.messages.at(-1).view,'teacherReaderPage');
 b.api.view('teacherReaderPage',{signed:true,excluded:true});assert.equal(b.activeFrames().length,0);
});
test('activity clock caps idle time, pauses while hidden and releases its timer',()=>{
 const b=browser({storage:new Map([[consentKey,'yes']])});b.api.view('account');b.ready();
 b.tick(30000);b.tick(30000);b.tick(90000);
 const time=()=>b.messages.filter(m=>m.name==='studio_engagement').map(m=>m.params.engagement_time_msec);
 assert.deepEqual(time(),[30000,30000]);
 b.dispatch('pointerdown',{isTrusted:true});b.tick(10000);assert.deepEqual(time(),[30000,30000,10000]);
 b.advance(5000);b.document.hidden=true;b.dispatch('visibilitychange');assert.equal(b.intervals.size,0);assert.equal(time().at(-1),5000);
 b.advance(120000);b.document.hidden=false;b.dispatch('visibilitychange');b.tick(10000);assert.equal(time().at(-1),10000);
 b.api.view('about');b.tick(30000);assert.equal(b.messages.at(-1).view,'about');
 b.api.excludeTestBrowser();assert.equal(b.intervals.size,0);assert.equal(b.activeFrames().length,0);
});
test('cross-tab consent withdrawal and queued test events fail closed',()=>{
 const storage=new Map([[consentKey,'yes']]);const b=browser({storage});b.api.view('account');
 storage.set(consentKey,'no');b.handlers.get('storage')({key:consentKey});
 assert.equal(b.activeFrames().length,0);assert.equal(b.intervals.size,0);assert.equal(b.messages.length,0);
 assert.equal(b.api.send('sign_up'),false);
});
test('attribution is canonical and funnel event payloads contain no arbitrary fields',()=>{
 const b=browser({url:'https://studio.example/?utm_source=karrot&utm_medium=qr&utm_campaign=private',referrer:'https://search.naver.com/private?q=personal',storage:new Map([[consentKey,'yes']])});
 b.api.view('account');b.ready();assert.equal(b.messages[0].source,'daangn');assert.equal(b.messages[0].medium,'qr');assert.equal(b.messages[0].ref,'https://www.naver.com/');
 for(const name of ['signup_email_verified','signup_phone_verified','cart_added','checkout_started','order_submitted']){assert.equal(b.api.send(name,{name:'private'}),true);assert.equal(Object.keys(b.messages.at(-1).params).length,0);}
 assert.equal(b.api.send('trial_interest'),true);assert.equal(b.api.send('trial_interest'),false);
 assert.equal(JSON.stringify(b.messages).includes('private'),false);
 const organic=browser({referrer:'https://www.google.co.kr/search?q=private',storage:new Map([[consentKey,'yes']])});organic.api.view('account');organic.ready();assert.equal(organic.messages[0].source,'google');assert.equal(organic.messages[0].medium,'organic');
});
function statsFrame({consented=true,excluded=false,failHistory=false}={}){
 const location=new URL('https://studio.example/analytics-frame');const parent={postMessage(){}};const handlers=new Map(),loaded=[],historyCalls=[];
 const window={parent,addEventListener(name,fn){handlers.set(name,fn);}};
 const document={title:'Blank',cookie:excluded?exclusionCookie+'=1':'',createElement(){return {};},head:{append(s){loaded.push(s);}}};
 const env=vm.createContext({window,location,document,URL,URLSearchParams,navigator:{webdriver:false},Date,localStorage:{getItem(key){return key===consentKey?(consented?'yes':'no'):null;}},history:{replaceState(a,b,url){if(failHistory)throw Error('blocked');historyCalls.push(url);location.href=url;}}});
 vm.runInContext(frameSource,env);
 function emit(view,name='page_view',params={},extra={}){handlers.get('message')({origin:location.origin,source:parent,data:{type:'blissful-ga-event',view,name,params,...extra}});}
 return {emit,window,loaded,historyCalls,document};
}
test('frame sanitizes its URL before loading GA and sets canonical context without more history events',()=>{
 const f=statsFrame();f.emit('not-allowlisted');assert.equal(f.loaded.length,0);
 f.emit('account','page_view',{user_name:'private'},{source:'naver',medium:'organic',ref:'https://www.naver.com/'});
 assert.equal(f.historyCalls.length,1);assert.equal(f.historyCalls[0],'https://studio.example/?utm_source=naver&utm_medium=organic');assert.equal(f.loaded.length,1);
 f.emit('learningNotes','studio_engagement',{engagement_time_msec:3000,raw:'secret'});
 assert.equal(f.historyCalls.length,1);const commands=f.window.dataLayer.map(a=>Array.from(a));
 const config=commands.find(c=>c[0]==='config');assert.equal(config[2].send_page_view,false);
 const events=commands.filter(c=>c[0]==='event');assert.equal(events.length,2);assert.equal(events[1][2].page_location,'https://studio.example/?page=learning&tab=lessons');assert.equal(events[1][2].engagement_time_msec,3000);
 assert.equal(JSON.stringify(commands).includes('analytics-frame'),false);assert.equal(JSON.stringify(commands).includes('secret'),false);assert.equal(JSON.stringify(commands).includes('private'),false);
});
test('frame fails closed without consent or on excluded browser or when safe URL masking fails',()=>{
 for(const opts of [{consented:false},{excluded:true},{failHistory:true}]){const f=statsFrame(opts);f.emit('account');assert.equal(f.loaded.length,0);assert.equal(f.window.dataLayer,undefined);}
});
test('a shared journal is counted by size and way only, and only with consent',()=>{
 for(const [stored,expected] of [[[[consentKey,'yes']],1],[[],0]]){
  const b=browser({storage:new Map(stored)});b.api.view('studentJournalPage',{signed:true});if(expected)b.ready();
  b.api.send('share',{method:'instagram',content_type:'journal_story',text:'private words',title:'private'});
  assert.equal(b.api.send('share',{method:'private words',content_type:'journal_post'}),false);
  const sent=b.messages.filter(m=>m.name==='share');
  assert.equal(sent.length,expected);
  for(const m of sent)assert.deepEqual({...m.params},{method:'instagram',content_type:'journal_story'});
  assert.equal(JSON.stringify(b.messages).includes('private'),false);
 }
});

test('support funnel keeps only method and allowlisted channel, subject and email never leave',()=>{
 for(const channel of ['kakao','instagram','google_maps']){
  const b=browser({url:'https://studio.example/?page=home&entry=contactCenterOpen&utm_source='+channel+'&utm_medium=referral&email=private',storage:new Map([[consentKey,'yes']])});
  b.api.view('account');b.ready();
  assert.equal(b.api.send('support_open',{email:'private',question:'private'}),true);
  assert.equal(b.api.send('support_started',{method:'ai',question:'private'}),true);
  assert.equal(b.api.send('support_started',{method:'agent',email:'private'}),true);
  assert.equal(b.api.send('support_started',{method:'private'}),false);
  assert.equal(b.messages.at(-1).source,channel);
  assert.deepEqual({...b.messages.at(-1).params},{method:'agent'});
  assert.equal(JSON.stringify(b.messages).includes('private'),false);
  const frame=statsFrame();
  frame.emit('account','support_open',{question:'private'},{source:channel,medium:'referral'});
  frame.emit('account','support_started',{method:'ai',email:'private'});
  frame.emit('account','support_started',{method:'private'});
  const events=frame.window.dataLayer.map(a=>Array.from(a)).filter(a=>a[0]==='event');
  assert.equal(events.length,2);
  assert.equal(events[1][2].method,'ai');
  assert.equal(JSON.stringify(events).includes('private'),false);
 }
 for(const opts of [{},{teacher:true,storage:new Map([[consentKey,'yes']])},{webdriver:true,storage:new Map([[consentKey,'yes']])}]){
  const b=browser(opts);b.api.view('account');
  assert.equal(b.api.send('support_open'),false);
  assert.equal(b.api.send('support_started',{method:'ai'}),false);
  assert.equal(b.messages.length,0);
 }
});

test('Kakao handoff is counted without personal data and only after consent',()=>{
 for(const consent of ['yes','no']){
  const b=browser({storage:new Map([[consentKey,consent]])});b.api.view('account');if(consent==='yes')b.ready();
  b.dispatch('click',{isTrusted:true,target:{closest:()=>({href:'https://studio.example/kakao'})}});
  const events=b.messages.filter(m=>m.name==='support_handoff');assert.equal(events.length,consent==='yes'?1:0);
  if(events.length)assert.deepEqual({...events[0].params},{});
 }
});
