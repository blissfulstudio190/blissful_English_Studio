const storageKey='blissful.analytics.consent.v1';
const exclusionKey='blissful.analytics.internal.v1';
const exclusionCookie='blissful_analytics_excluded';
const automatedTest=navigator.webdriver===true;
let consent='',teacherSession=false,browserExcluded=false;
try{consent=localStorage.getItem(storageKey)||'';browserExcluded=localStorage.getItem(exclusionKey)==='1';}catch(_){}
let current='',rootView='',excluded=true,signed=false,frame=null,ready=false,queue=[],panel=null,settings=null,internalButton=null,lastView='',searchTimers={},lastSearch={},scrolled=false;
const acquisition=gaAcquisition(new URL(location.href),document.referrer);
const IDLE_MS=60000, HEARTBEAT_MS=30000;
let clockRunning=false,sampledAt=0,lastActivity=0,activeMs=0,heartbeat=null,lastTrialInterest=-Infinity;
function resetClock(){clockRunning=false;sampledAt=0;lastActivity=0;activeMs=0;if(heartbeat!==null)clearInterval(heartbeat);heartbeat=null;}
function stop(){if(frame)frame.remove();frame=null;ready=false;queue=[];lastView='';lastTrialInterest=-Infinity;resetClock();for(const id of Object.values(searchTimers))clearTimeout(id);searchTimers={};lastSearch={};}
// Cookie and storage contain only a first-party boolean, never account identifiers.
// The cookie also lets the server refuse the analytics iframe after teacher login.
function cookieExcluded(){try{return document.cookie.split(';').some(c=>c.trim()===exclusionCookie+'=1');}catch(_){return false;}}
function internalTraffic(){return automatedTest||teacherSession||browserExcluded||cookieExcluded();}
function updateSettings(){
    if(settings)settings.textContent='방문 통계 설정 · '+(teacherSession?'관리자 접속 제외':automatedTest?'자동화 테스트 제외':internalTraffic()?'이 브라우저 제외':consent==='yes'?'허용':consent==='no'?'사용 안 함':'선택');
    if(internalButton){
        internalButton.textContent=internalTraffic()?'이 브라우저 통계 제외 해제':'이 브라우저 통계 제외 (테스트용)';
        internalButton.disabled=teacherSession||automatedTest;
    }
}
function refreshExclusion(){if(internalTraffic())stop();else page();updateSettings();}
function setBrowserExcluded(value){
    browserExcluded=value;
    try{if(value)localStorage.setItem(exclusionKey,'1');else localStorage.removeItem(exclusionKey);}catch(_){}
    try{document.cookie=exclusionCookie+'='+(value?'1':'')+'; Max-Age='+(value?31536000:0)+'; Path=/; Secure; SameSite=Lax';}catch(_){}
    refreshExclusion();
}
function excludeTeacher(){
    if(teacherSession)return;
    teacherSession=true;
    setBrowserExcluded(true);
}
window.addEventListener('storage',e=>{
    if(e.key===storageKey||e.key===null){try{consent=localStorage.getItem(storageKey)||'';}catch(_){consent='';}if(consent!=='yes')stop();}
    if(e.key===exclusionKey||e.key===null){try{browserExcluded=localStorage.getItem(exclusionKey)==='1';}catch(_){} }
    if([exclusionKey,storageKey,null].includes(e.key))refreshExclusion();
});
try{if(new URLSearchParams(location.search).get('analytics')==='off')setBrowserExcluded(true);}catch(_){}
function allowed(){return consent==='yes'&&!excluded&&!internalTraffic()&&Object.hasOwn(GA_VIEWS,current)&&(!GA_MEMBER_VIEWS.has(current)||signed);}
function ensureFrame(){if(frame||!allowed()||!document.body)return;frame=document.createElement('iframe');frame.src='/analytics-frame';frame.title='Optional website statistics';frame.setAttribute('aria-hidden','true');frame.tabIndex=-1;frame.referrerPolicy='no-referrer';frame.style.cssText='position:absolute;width:1px;height:1px;left:-10000px;top:0;border:0;pointer-events:none;';document.body.append(frame);}
window.addEventListener('message',e=>{if(e.origin!==location.origin||!frame||e.source!==frame.contentWindow||e.data?.type!=='blissful-ga-ready'||!allowed())return;ready=true;const pending=queue;queue=[];for(const message of pending)frame.contentWindow.postMessage(message,location.origin);});
function send(name,params={},view=current){
    if(!allowed()||view!==current)return false;
    const safe=gaClean(name,params);if(!safe)return false;
    if(name==='trial_interest'&&Date.now()-lastTrialInterest<1500)return false;
    if(name==='purchase'){safe.duration=params.duration;safe.quantity=params.quantity;}
    const m={type:'blissful-ga-event',name,params:safe,view,...acquisition};ensureFrame();if(!frame)return false;
    if(ready)frame.contentWindow.postMessage(m,location.origin);else if(queue.length<50)queue.push(m);else return false;
    if(name==='trial_interest')lastTrialInterest=Date.now();
    return true;
}
function visible(){return !document.hidden && (typeof document.hasFocus!=='function'||document.hasFocus());}
function sample(now=Date.now()){
    if(clockRunning)activeMs+=Math.max(0,Math.min(now,lastActivity+IDLE_MS)-sampledAt);
    sampledAt=now;
}
function engagement(){
    if(!allowed()){resetClock();return;}
    sample();
    const ms=Math.min(1800000,Math.floor(activeMs));
    if(ms>=1000&&send('studio_engagement',{engagement_time_msec:ms}))activeMs-=ms;
}
function resumeClock(){
    if(!allowed()||!visible()||clockRunning)return;
    sampledAt=lastActivity=Date.now();clockRunning=true;
    if(heartbeat===null)heartbeat=setInterval(engagement,HEARTBEAT_MS);
}
function pauseClock(){engagement();clockRunning=false;if(heartbeat!==null)clearInterval(heartbeat);heartbeat=null;}
function activity(event){
    const now=Date.now();
    if(event?.isTrusted===false||(clockRunning&&now-lastActivity<1000)||!allowed()||!visible())return;
    if(!clockRunning){resumeClock();return;}
    sample(now);lastActivity=now;
}
function page(){
    if(!allowed())return;
    if(lastView!==current){if(!send('page_view'))return;lastView=current;scrolled=false;}
    resumeClock();
}
function setConsent(v){consent=v;try{localStorage.setItem(storageKey,v)}catch(_){}if(v!=='yes'){stop();for(const c of document.cookie.split(';')){const n=c.split('=')[0].trim();if(/^_ga(?:_[A-Za-z0-9]+)?$/.test(n))document.cookie=n+'=; Max-Age=0; Path=/; Secure; SameSite=Lax';}}else page();if(panel)panel.hidden=true;updateSettings();}
// Consent is also served on standalone pages without the studio stylesheet.
const consentButtonStyle='box-sizing:border-box;min-height:var(--studio-ui-control,44px);max-width:100%;padding:6px 8px;margin:0;border:1px solid #d8cfe6;border-radius:var(--studio-control-radius,8px);font:inherit;font-size:var(--studio-ui-control-font,16px);line-height:1.35;cursor:pointer;';
function mount(){if(!document.body||settings)return;const host=document.querySelector('footer')||document.body;settings=document.createElement('button');settings.type='button';settings.textContent='방문 통계 설정';settings.style.cssText=consentButtonStyle+'background:transparent;border:0;color:inherit;text-decoration:underline;';host.append(settings);panel=document.createElement('div');panel.hidden=true;panel.setAttribute('role','region');panel.setAttribute('aria-label','선택 방문 통계');panel.style.cssText='position:fixed;bottom:72px;left:50%;transform:translateX(-50%);z-index:9000;box-sizing:border-box;width:min(520px,calc(100% - 24px));max-height:calc(100dvh - 84px);overflow:auto;padding:14px;background:#fff;color:#352b48;border:1px solid #e8dff2;border-radius:12px;box-shadow:0 4px 24px #352b4820;font:14px/1.55 Georgia,"Gowun Dodum",sans-serif;text-align:left;';const text=document.createElement('p');text.textContent='선택 방문 통계: Google Analytics로 방문 경로, 화면 유형, 활동 시간 및 상담·예약·구매 통계를 측정합니다. 상담 및 학습 내용은 전송하지 않습니다. 허용하지 않아도 수업과 예약을 이용할 수 있어요.';const link=document.createElement('a');link.href='/policy/privacy';link.textContent='개인정보 처리방침';link.style.cssText='display:block;color:#795ca7;margin:5px 0;';panel.append(text,link);for(const [v,label] of [['yes','통계 허용'],['no','사용 안 함']]){const b=document.createElement('button');b.type='button';b.textContent=label;b.style.cssText=consentButtonStyle+'min-width:min(100%,6rem);background:'+(v==='yes'?'#655087':'#fff')+';color:'+(v==='yes'?'#fff':'#352b48')+';'+(v==='yes'?'margin-inline-end:var(--studio-control-gap,8px);':'');b.onclick=()=>setConsent(v);panel.append(b);}const internalHelp=document.createElement('p');
internalHelp.textContent='관리자 및 개발 테스트는 방문 통계에서 제외됩니다. 테스트에 사용하는 브라우저도 직접 제외할 수 있어요. 로그아웃해도 이 브라우저의 제외 설정은 유지됩니다.';
internalButton=document.createElement('button');internalButton.type='button';
internalButton.style.cssText=consentButtonStyle+'background:#fff;color:#352b48;';
internalButton.onclick=()=>{if(!teacherSession&&!automatedTest){setBrowserExcluded(!internalTraffic());panel.hidden=true;}};
panel.append(internalHelp,internalButton);
settings.onclick=()=>{panel.hidden=!panel.hidden;};document.body.append(panel);updateSettings();}
function changeView(id,nextExcluded,nextSigned){
    if(id!==current||nextExcluded!==excluded||nextSigned!==signed){
        if(nextExcluded||internalTraffic())stop();else if(allowed())engagement();
        resetClock();
        current=id;excluded=nextExcluded;signed=nextSigned;
    }
    if(excluded||internalTraffic()||(GA_MEMBER_VIEWS.has(current)&&!signed))stop();
    if(!excluded||teacherSession)mount();
    if(settings)settings.hidden=excluded&&!teacherSession;
    if(panel&&(excluded||internalTraffic()))panel.hidden=true;
    else if(panel&&!consent&&!signed&&['account','about','board','dailyBeatitudes','sevenBeatitudes','reviews','guestTrialPage'].includes(id))panel.hidden=false;
    page();
}
function learningView(tab){
    // PR #338 adds this optional tab; older releases have no matching DOM.
    if(tab==='speaking')return document.querySelector('#speakingSimulationPanel [data-speaking-exam][aria-pressed="true"]')?.dataset?.speakingExam==='toss'?'learningTOEIC':'learningOPIc';
    return Object.hasOwn(GA_LEARNING_VIEWS,tab)?GA_LEARNING_VIEWS[tab]:null;
}
function view(id,options={}){
    rootView=id;
    const target=id==='myLessons'?(learningView(options.learningTab)||'myLessons'):id;
    changeView(target,!!options.excluded||!Object.hasOwn(GA_VIEWS,target),!!options.signed);
}
function learningTab(tab){
    const target=learningView(tab);
    if(rootView!=='myLessons'||excluded||!signed||!target)return;
    changeView(target,false,signed);
}
function excludeTestBrowser(){setBrowserExcluded(true);}
function download(name,area){const ext=String(name||'').split('.').pop().toLowerCase();send('file_download',{file_extension:ext,material_topic:gaTopic(name),material_area:GA_AREAS.includes(area)?area:'other'});}
async function purchase(record){if(!allowed()||!record||record.status!=='paid'||!/^bundle_[0-9a-f]{32}$/.test(record.id||''))return;const value=Number(record.amount),duration=Number(record.duration),quantity=Number(record.quantity);if(!gaPassPrice(duration+':'+quantity,value))return;try{const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode('blissful-ga4-purchase-v1:'+record.id));const id=Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,'0')).join('');const key='blissful.ga4.purchase.'+id;try{if(localStorage.getItem(key)||sessionStorage.getItem(key))return;}catch(_){}if(send('purchase',{transaction_id:id,value,duration,quantity}))try{localStorage.setItem(key,'1');sessionStorage.setItem(key,'1')}catch(_){} }catch(_){} }
document.addEventListener('input',e=>{const id=e.target?.id;if(!['dailySearch','boardSearch'].includes(id)||signed||!allowed())return;clearTimeout(searchTimers[id]);const value=e.target.value.trim();if(!value){lastSearch[id]='';return;}const area=id==='dailySearch'?'beatitudes':'student_board';const expected=id==='dailySearch'?'dailyBeatitudes':'board';const topic=gaTopic(value,true);searchTimers[id]=setTimeout(()=>{if(current!==expected||signed||!allowed()||lastSearch[id]===value)return;lastSearch[id]=value;send('view_search_results',{search_area:area,search_term:topic});},900);});
document.addEventListener('click',e=>{if(!allowed()||e.isTrusted===false)return;const a=e.target.closest?.('a[href]');if(!a)return;try{const u=new URL(a.href);if(u.origin===location.origin&&u.pathname==='/kakao'){send('support_handoff');return;}if(!signed&&u.origin!==location.origin){const provider=gaChannel(u.hostname);if(provider)send('outbound_click',{provider});}}catch(_){}},true);
// Optional speaking simulation only: distinguish the two fixed exam buttons.
// No question, response, goal, score, recording, or selected survey is read.
document.addEventListener('click',e=>{
    if(e.isTrusted===false||rootView!=='myLessons'||!['learningOPIc','learningTOEIC'].includes(current))return;
    const exam=e.target?.closest?.('#speakingSimulationPanel [data-speaking-exam]')?.dataset?.speakingExam;
    if(exam==='opic'||exam==='toss')learningTab(exam==='toss'?'toeicSpeaking':'opic');
});
window.addEventListener('scroll',e=>{activity(e);if(!allowed()||signed||scrolled)return;const h=document.documentElement.scrollHeight;if(h>innerHeight+100&&scrollY+innerHeight>=h*.9){scrolled=true;send('scroll');}},{passive:true});
for(const type of ['pointerdown','pointermove','keydown','touchstart','input'])document.addEventListener(type,activity,{passive:true});
document.addEventListener('visibilitychange',()=>{if(internalTraffic()){stop();updateSettings();}else if(document.hidden)pauseClock();else resumeClock();});
window.addEventListener('blur',pauseClock);
window.addEventListener('focus',resumeClock);
window.addEventListener('pagehide',pauseClock);
window.addEventListener('pageshow',()=>{
    try{consent=localStorage.getItem(storageKey)||'';browserExcluded=localStorage.getItem(exclusionKey)==='1';}catch(_){consent='';}
    if(!allowed())stop();else page();updateSettings();
});
window.blissfulAnalytics={view,learningTab,send,download,purchase,excludeTeacher,excludeTestBrowser};
const script=document.currentScript;if(script?.dataset.landing==='1')document.addEventListener('DOMContentLoaded',()=>view('account'),{once:true});
})();
