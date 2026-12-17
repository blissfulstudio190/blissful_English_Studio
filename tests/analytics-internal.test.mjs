import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import vm from 'node:vm';

const source = readFileSync(0, 'utf8');
const consentKey = 'blissful.analytics.consent.v1';
const exclusionKey = 'blissful.analytics.internal.v1';
const exclusionCookie = 'blissful_analytics_excluded';
function browser({ url='https://studio.example/', storage=new Map(), cookies=new Map(), webdriver=false, teacher=false }={}) {
  const frames=[], messages=[], handlers=new Map(), docHandlers=new Map();
  function element(tag) {
    return { tag, children:[], style:{}, hidden:false,
      append(...children) { this.children.push(...children); },
      setAttribute(){}, remove(){this.removed=true;},
    };
  }
  const body=element('body'), footer=element('footer');
  const document={
    body, referrer:'', currentScript:{dataset:{}},
    querySelector(){return footer;},
    createElement(tag){
      const el=element(tag);
      if(tag==='iframe'){frames.push(el);el.contentWindow={postMessage(message){messages.push(message);}};}
      return el;
    },
    addEventListener(name,fn){docHandlers.set(name,fn);},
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
    setTimeout,clearTimeout,Date});
  vm.runInContext(source+(teacher?'\nwindow.blissfulAnalytics?.excludeTeacher();':''),env);
  const api=window.blissfulAnalytics;
  const activeFrames=()=>frames.filter(frame=>!frame.removed);
  const controls=()=>body.children.find(el=>el.tag==='div').children.filter(el=>el.tag==='button');
  const ready=()=>{const frame=activeFrames()[0];handlers.get('message')({origin:location.origin,source:frame.contentWindow,data:{type:'blissful-ga-ready'}});};
  return {api,frames,messages,activeFrames,controls,ready,handlers,storage,cookies};
}
test('ordinary consented visitors generate allowlisted events only',()=>{
  const b=browser({storage:new Map([[consentKey,'yes']])});
  b.api.view('account');assert.equal(b.activeFrames().length,1);
  b.ready();assert.equal(b.messages[0].name,'page_view');
  assert.equal(b.api.send('sign_up'),true);
  assert.equal(b.api.send('not_allowlisted'),false);
  b.api.view('studentJournalPage',{signed:true});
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
