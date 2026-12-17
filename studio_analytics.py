from flask import Response, abort, request

import studio_request_context as context
import studio_settings as settings
from studio_request_context import auth


# Optional, consent-gated analytics. The Google tag runs only inside a blank,
# same-site statistics frame, not on the account/learning/payment DOM.
# Both scripts retain their separate consent and frame boundaries.
GA_SHARED_JS = '// Analytics only receives allowlisted fields, never form values or raw URLs.\nconst GA_ID=\'G-YWMWYKKNP3\';\nconst GA_VIEWS={account:[\'/\',\'Home\'],about:[\'/public/about\',\'About Blissful Studio\'],board:[\'/public/student-board\',\'Student Board\'],dailyBeatitudes:[\'/public/beatitudes\',\'The Beatitudes\'],reviews:[\'/public/reviews\',\'Reviews\'],loginPage:[\'/?page=login\',\'Sign in\'],signupPage:[\'/?page=signup\',\'Create account\'],guestTrialPage:[\'/?page=trial\',\'Trial lesson\'],student:[\'/?page=booking\',\'Book a lesson\'],myLessons:[\'/?page=learning\',\'Learning\'],profile:[\'/?page=profile\',\'Account\'],passes:[\'/?page=passes\',\'Lesson passes\'],cart:[\'/?page=cart\',\'Cart\'],checkout:[\'/?page=order\',\'Checkout\']};\nconst GA_TOPICS={business_english:[\'business english\',\'business\',\'비즈니스 영어\',\'비지니스 영어\',\'비즈니스\',\'비지니스\',\'직장인 영어\',\'비즈니스 회화\'],opic:[\'opic\',\'o pic\',\'오픽\'],toeic_speaking:[\'toeic speaking\',\'toeic\',\'토익스피킹\',\'토익 스피킹\',\'토스\',\'토쓰\',\'toss\'],conversation:[\'english conversation\',\'conversation\',\'일상 회화\',\'영어회화\',\'일상 영어\',\'일상 영어회화\'],movie_english:[\'movie english\',\'movie\',\'film\',\'영화 영어\',\'영화\'],reading:[\'reading\',\'book recommendations\',\'책\',\'영어 원서\',\'원서 읽기\'],vocabulary:[\'vocabulary\',\'vocab\',\'단어\',\'어휘\'],pronunciation:[\'pronunciation\',\'shadowing\',\'쉐도잉\',\'발음\'],grammar:[\'grammar\',\'문법\'],listening:[\'listening\',\'듣기\'],speaking:[\'speaking\',\'말하기\']};\nconst GA_EXTENSIONS=[\'pdf\',\'png\',\'jpg\',\'jpeg\',\'txt\',\'docx\',\'xlsx\',\'pptx\',\'mp3\',\'wav\',\'m4a\',\'webm\',\'ogg\'];\nconst GA_AREAS=[\'beatitudes\',\'student_board\',\'lesson_material\',\'lesson_note\',\'other\'];\nconst GA_CHANNELS=[\'google\',\'naver\',\'daangn\',\'instagram\',\'facebook\',\'youtube\',\'kakao\',\'tiktok\',\'bing\',\'threads\',\'x\'];\nconst GA_MEDIA=[\'organic\',\'social\',\'referral\',\'cpc\',\'qr\',\'email\'];\nconst GA_REF_HOSTS={google:\'www.google.com\',naver:\'www.naver.com\',daangn:\'www.daangn.com\',instagram:\'www.instagram.com\',facebook:\'www.facebook.com\',youtube:\'www.youtube.com\',kakao:\'www.kakao.com\',tiktok:\'www.tiktok.com\',bing:\'www.bing.com\',threads:\'www.threads.com\',x:\'x.com\'};\nconst GA_PRICES={\'25:4\':100000,\'25:8\':192000,\'50:4\':190000,\'50:8\':370000,\'100:4\':360000,\'100:8\':700000,\'50:1\':24000};\nfunction gaTopic(value,exact=false){const text=String(value||\'\').normalize(\'NFKC\').toLowerCase().replace(/[_-]+/g,\' \').replace(/\\s+/g,\' \').trim();for(const [key,aliases] of Object.entries(GA_TOPICS))if(aliases.some(a=>exact?text===a:text.includes(a)))return key;return \'other\';}\nfunction gaNumber(v,min,max){return Number.isInteger(v)&&v>=min&&v<=max;}\nfunction gaClean(name,p={}){if(!p||typeof p!==\'object\')return null;switch(name){\n case \'page_view\':case \'trial_interest\':case \'generate_lead\':case \'sign_up\':case \'scroll\':return {};\n case \'view_search_results\':return [\'beatitudes\',\'student_board\'].includes(p.search_area)&&([...Object.keys(GA_TOPICS),\'other\'].includes(p.search_term))?{search_area:p.search_area,search_term:p.search_term}:null;\n case \'file_download\':return GA_EXTENSIONS.includes(p.file_extension)&&[...Object.keys(GA_TOPICS),\'other\'].includes(p.material_topic)&&GA_AREAS.includes(p.material_area)?{file_extension:p.file_extension,file_name:p.material_topic+\'.\'+p.file_extension,material_topic:p.material_topic,material_area:p.material_area}:null;\n case \'lesson_booked\':case \'trial_booked\':return [25,30,50,60,90,100,120].includes(p.duration)&&gaNumber(p.lesson_count,1,13)&&[\'online\',\'in_person\'].includes(p.lesson_mode)&&[\'online\',\'yeongdeungpo\',\'bangbae\',\'mixed\'].includes(p.lesson_location)?{duration:p.duration,lesson_count:p.lesson_count,lesson_mode:p.lesson_mode,lesson_location:p.lesson_location}:null;\n case \'purchase\':{const sku=p.duration+\':\'+p.quantity;return GA_PRICES[sku]===p.value&&/^[a-f0-9]{64}$/.test(p.transaction_id||\'\')?{transaction_id:p.transaction_id,currency:\'KRW\',value:p.value,items:[{item_id:\'pass_\'+sku.replace(\':\',\'_\'),item_name:p.quantity===1?\'50 min trial lesson\':p.duration+\' min lesson pass / \'+p.quantity+\' sessions\',price:p.value,quantity:1}]}:null;}\n case \'outbound_click\':return GA_CHANNELS.includes(p.provider)?{provider:p.provider}:null;\n case \'studio_engagement\':return gaNumber(p.engagement_time_msec,1000,1800000)?{engagement_time_msec:p.engagement_time_msec}:null;\n default:return null;\n}}\nfunction gaChannel(host){host=String(host||\'\').toLowerCase();const names={google:[\'google.com\',\'google.co.kr\'],naver:[\'naver.com\'],daangn:[\'daangn.com\',\'karrotmarket.com\',\'karrot.com\'],instagram:[\'instagram.com\'],facebook:[\'facebook.com\',\'fb.com\'],youtube:[\'youtube.com\',\'youtu.be\'],kakao:[\'kakao.com\',\'daum.net\'],tiktok:[\'tiktok.com\'],bing:[\'bing.com\'],threads:[\'threads.com\',\'threads.net\'],x:[\'x.com\',\'twitter.com\']};for(const [k,domains] of Object.entries(names))if(domains.some(d=>host===d||host.endsWith(\'.\'+d)))return k;return \'\';}\n\n'
GA_CLIENT_JS = "(function(){'use strict';\nif(location.protocol!=='https:'||location.pathname.startsWith('/review')||window.parent!==window)return;\n" + GA_SHARED_JS + r'''const storageKey='blissful.analytics.consent.v1';
const exclusionKey='blissful.analytics.internal.v1';
const exclusionCookie='blissful_analytics_excluded';
const automatedTest=navigator.webdriver===true;
let consent='',teacherSession=false,browserExcluded=false;
try{consent=localStorage.getItem(storageKey)||'';browserExcluded=localStorage.getItem(exclusionKey)==='1';}catch(_){}
let current='',excluded=true,signed=false,frame=null,ready=false,queue=[],panel=null,settings=null,internalButton=null,lastView='',searchTimers={},lastSearch={},viewStarted=0,scrolled=false;
let source='',medium='',ref='';try{const r=new URL(document.referrer);if(r.origin!==location.origin){const c=gaChannel(r.hostname);if(c)ref='https://'+GA_REF_HOSTS[c]+'/';}}catch(_){}try{const q=new URLSearchParams(location.search);const s=(q.get('utm_source')||'').toLowerCase(),m=(q.get('utm_medium')||'').toLowerCase();if(GA_CHANNELS.includes(s))source=s;if(GA_MEDIA.includes(m))medium=m;}catch(_){}
function stop(){if(frame)frame.remove();frame=null;ready=false;queue=[];lastView='';viewStarted=0;for(const id of Object.values(searchTimers))clearTimeout(id);searchTimers={};}
// Cookie and storage contain only a first-party boolean, never account identifiers.
// The cookie also lets the server refuse the analytics iframe after teacher login.
function cookieExcluded(){try{return document.cookie.split(';').some(c=>c.trim()===exclusionCookie+'=1');}catch(_){return false;}}
function internalTraffic(){return automatedTest||teacherSession||browserExcluded||cookieExcluded();}
function updateSettings(){
    if(settings)settings.textContent='방문 통계 설정 · '+(teacherSession?'선생님 접속 제외':automatedTest?'자동화 테스트 제외':internalTraffic()?'이 브라우저 제외':consent==='yes'?'허용':consent==='no'?'사용 안 함':'선택');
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
    if(e.key===exclusionKey||e.key===null){
        try{browserExcluded=localStorage.getItem(exclusionKey)==='1';}catch(_){}
        refreshExclusion();
    }
});
try{if(new URLSearchParams(location.search).get('analytics')==='off')setBrowserExcluded(true);}catch(_){}
function allowed(){return consent==='yes'&&!excluded&&!internalTraffic()&&Object.prototype.hasOwnProperty.call(GA_VIEWS,current);}
function ensureFrame(){if(frame||!allowed()||!document.body)return;frame=document.createElement('iframe');frame.src='/analytics-frame';frame.title='Optional website statistics';frame.setAttribute('aria-hidden','true');frame.tabIndex=-1;frame.referrerPolicy='no-referrer';frame.style.cssText='position:absolute;width:1px;height:1px;left:-10000px;top:0;border:0;pointer-events:none;';document.body.append(frame);}
window.addEventListener('message',e=>{if(e.origin!==location.origin||!frame||e.source!==frame.contentWindow||e.data?.type!=='blissful-ga-ready'||!allowed())return;ready=true;const pending=queue;queue=[];for(const message of pending)frame.contentWindow.postMessage(message,location.origin);});
function send(name,params={},view=current){if(!allowed()||!GA_VIEWS[view])return false;const safe=gaClean(name,params);if(!safe)return false;if(name==='purchase'){safe.duration=params.duration;safe.quantity=params.quantity;}const m={type:'blissful-ga-event',name,params:safe,view,source,medium,ref};ensureFrame();if(!frame)return false;if(ready)frame.contentWindow.postMessage(m,location.origin);else if(queue.length<50)queue.push(m);return true;}
function page(){if(allowed()&&lastView!==current){lastView=current;viewStarted=Date.now();scrolled=false;send('page_view');}}
function engagement(){if(allowed()&&viewStarted){const ms=Math.min(1800000,Date.now()-viewStarted);if(ms>=1000)send('studio_engagement',{engagement_time_msec:ms});viewStarted=0;}}
function setConsent(v){consent=v;try{localStorage.setItem(storageKey,v)}catch(_){}if(v!=='yes'){stop();for(const c of document.cookie.split(';')){const n=c.split('=')[0].trim();if(/^_ga(?:_[A-Za-z0-9]+)?$/.test(n))document.cookie=n+'=; Max-Age=0; Path=/; Secure; SameSite=Lax';}}else page();if(panel)panel.hidden=true;updateSettings();}
function mount(){if(!document.body||settings)return;const host=document.querySelector('footer')||document.body;settings=document.createElement('button');settings.type='button';settings.textContent='방문 통계 설정';settings.style.cssText='background:transparent;border:0;color:inherit;font:inherit;text-decoration:underline;cursor:pointer;padding:6px;';host.append(settings);panel=document.createElement('div');panel.hidden=true;panel.setAttribute('role','region');panel.setAttribute('aria-label','선택 방문 통계');panel.style.cssText='position:fixed;bottom:72px;left:50%;transform:translateX(-50%);z-index:9000;width:min(520px,calc(100% - 24px));padding:14px;background:#fff;color:#352b48;border:1px solid #e8dff2;border-radius:12px;box-shadow:0 4px 24px #352b4820;font:14px/1.55 Georgia,"Gowun Dodum",sans-serif;text-align:left;';const text=document.createElement('p');text.textContent='선택 방문 통계: Google Analytics로 방문 경로, 페이지 이용, 학습자료 유형 및 예약·구매 통계를 측정합니다. 허용하지 않아도 수업과 예약을 이용할 수 있어요.';const link=document.createElement('a');link.href='/policy/privacy';link.textContent='개인정보 처리방침';link.style.cssText='display:block;color:#795ca7;margin:5px 0;';panel.append(text,link);for(const [v,label] of [['yes','통계 허용'],['no','사용 안 함']]){const b=document.createElement('button');b.type='button';b.textContent=label;b.style.cssText='padding:8px 12px;margin:4px 6px 0 0;border:1px solid #e8dff2;border-radius:8px;background:'+(v==='yes'?'#795ca7':'#fff')+';color:'+(v==='yes'?'#fff':'#352b48')+';font:inherit;cursor:pointer;';b.onclick=()=>setConsent(v);panel.append(b);}const internalHelp=document.createElement('p');
internalHelp.textContent='선생님 및 개발 테스트는 방문 통계에서 제외됩니다. 테스트에 사용하는 브라우저도 직접 제외할 수 있어요. 로그아웃해도 이 브라우저의 제외 설정은 유지됩니다.';
internalButton=document.createElement('button');internalButton.type='button';
internalButton.style.cssText='padding:8px 12px;margin:4px 6px 0 0;border:1px solid #e8dff2;border-radius:8px;background:#fff;color:#352b48;font:inherit;cursor:pointer;';
internalButton.onclick=()=>{if(!teacherSession&&!automatedTest){setBrowserExcluded(!internalTraffic());panel.hidden=true;}};
panel.append(internalHelp,internalButton);
settings.onclick=()=>{panel.hidden=!panel.hidden;};document.body.append(panel);updateSettings();}
function view(id,options={}){
    const nextExcluded=!!options.excluded||!Object.prototype.hasOwnProperty.call(GA_VIEWS,id);
    if(current!==id)engagement();
    current=id;excluded=nextExcluded;signed=!!options.signed;
    if(excluded||internalTraffic())stop();
    if(!excluded||teacherSession)mount();
    if(settings)settings.hidden=excluded&&!teacherSession;
    if(panel&&(excluded||internalTraffic()))panel.hidden=true;
    else if(panel&&!consent&&!signed&&['account','about','board','dailyBeatitudes','reviews','guestTrialPage'].includes(id))panel.hidden=false;
    page();
}
function download(name,area){const ext=String(name||'').split('.').pop().toLowerCase();send('file_download',{file_extension:ext,material_topic:gaTopic(name),material_area:GA_AREAS.includes(area)?area:'other'});}
async function purchase(record){if(!allowed()||!record||record.status!=='paid'||!/^bundle_[0-9a-f]{32}$/.test(record.id||''))return;const value=Number(record.amount),duration=Number(record.duration),quantity=Number(record.quantity);if(GA_PRICES[duration+':'+quantity]!==value)return;try{const digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode('blissful-ga4-purchase-v1:'+record.id));const id=Array.from(new Uint8Array(digest),x=>x.toString(16).padStart(2,'0')).join('');const key='blissful.ga4.purchase.'+id;try{if(sessionStorage.getItem(key))return;}catch(_){}if(send('purchase',{transaction_id:id,value,duration,quantity}))try{sessionStorage.setItem(key,'1')}catch(_){} }catch(_){} }
document.addEventListener('input',e=>{const id=e.target?.id;if(!['dailySearch','boardSearch'].includes(id)||signed||!allowed())return;clearTimeout(searchTimers[id]);const value=e.target.value.trim();if(!value){lastSearch[id]='';return;}const area=id==='dailySearch'?'beatitudes':'student_board';const expected=id==='dailySearch'?'dailyBeatitudes':'board';const topic=gaTopic(value,true);searchTimers[id]=setTimeout(()=>{if(current!==expected||signed||!allowed()||lastSearch[id]===value)return;lastSearch[id]=value;send('view_search_results',{search_area:area,search_term:topic});},900);});
document.addEventListener('click',e=>{if(!allowed()||signed)return;const a=e.target.closest?.('a[href]');if(!a)return;try{const u=new URL(a.href);if(u.origin!==location.origin){const provider=gaChannel(u.hostname);if(provider)send('outbound_click',{provider});}}catch(_){}},true);
window.addEventListener('scroll',()=>{if(!allowed()||signed||scrolled)return;const h=document.documentElement.scrollHeight;if(h>innerHeight+100&&scrollY+innerHeight>=h*.9){scrolled=true;send('scroll');}},{passive:true});
document.addEventListener('visibilitychange',()=>{if(internalTraffic()){stop();updateSettings();}else if(document.hidden)engagement();else if(allowed())viewStarted=Date.now();});
window.blissfulAnalytics={view,send,download,purchase,excludeTeacher};
const script=document.currentScript;if(script?.dataset.landing==='1')document.addEventListener('DOMContentLoaded',()=>view('account'),{once:true});
})();
'''
GA_FRAME_JS = "(function(){'use strict';\n" + GA_SHARED_JS + "if(window.parent===window)return;\nlet started=false, first=true;\nfunction init(locationValue,title,referrer){if(started)return;started=true;window.dataLayer=window.dataLayer||[];window.gtag=function(){window.dataLayer.push(arguments);};gtag('consent','default',{analytics_storage:'granted',ad_storage:'denied',ad_user_data:'denied',ad_personalization:'denied'});gtag('js',new Date());gtag('config',GA_ID,{send_page_view:false,allow_google_signals:false,allow_ad_personalization_signals:false,page_location:locationValue,page_title:title,page_referrer:referrer,cookie_domain:location.hostname});const script=document.createElement('script');script.async=true;script.src='https://www.googletagmanager.com/gtag/js?id='+GA_ID;script.referrerPolicy='no-referrer';document.head.append(script);}\nwindow.addEventListener('message',e=>{if(e.origin!==location.origin||e.source!==window.parent||e.data?.type!=='blissful-ga-event')return;const m=e.data;if(!Object.prototype.hasOwnProperty.call(GA_VIEWS,m.view))return;let params=gaClean(m.name,m.params);if(!params)return;const [path,title]=GA_VIEWS[m.view];const u=new URL(path,location.origin);if(first){if(GA_CHANNELS.includes(m.source))u.searchParams.set('utm_source',m.source);if(GA_MEDIA.includes(m.medium))u.searchParams.set('utm_medium',m.medium);}const referrer=first&&Object.values(GA_REF_HOSTS).some(h=>m.ref==='https://'+h+'/')?m.ref:'';init(u.href,title,referrer);first=false;gtag('event',m.name,{...params,page_location:u.href,page_title:title,page_referrer:referrer,send_to:GA_ID});});\nwindow.parent.postMessage({type:'blissful-ga-ready'},location.origin);\n})();\n"


def analytics_enabled():
    return not settings.CORE_LAUNCH and context.is_live_member_environment()


def analytics_client():
    script = GA_CLIENT_JS if analytics_enabled() else ''
    if script and auth():
        script += '\nwindow.blissfulAnalytics?.excludeTeacher();'
    return Response(script,mimetype='application/javascript')


def analytics_frame():
    if not analytics_enabled() or auth() or request.cookies.get('blissful_analytics_excluded') == '1': abort(404)
    return Response('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="robots" content="noindex,nofollow"><meta name="referrer" content="no-referrer"><title>Blissful Studio statistics</title><script>'+GA_FRAME_JS+'</script></head><body></body></html>',mimetype='text/html')


def register_routes(app):
    app.get('/analytics-client.js')(analytics_client)

    app.get('/analytics-frame')(analytics_frame)
