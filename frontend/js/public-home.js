// Lightweight guest landing. The existing application retains ownership of
// forms, consent, booking, payments and account operations.
(()=>{
 'use strict';
 const $=id=>document.getElementById(id);
 // Account links are fragments (not visible to the server). Forward to the
 // complete shell without transmitting the token in the query string.
 if(location.hash&&location.hash!=='#studioMain'){
  const url=new URL(location.href);url.searchParams.set('page','home');location.replace(url);return;
 }
 try{if(sessionStorage.getItem('blissful.signed.v1.studio')==='1'){location.replace('/?page=login&expired=1');return;}}catch{}
 const boot=($('studioBootstrap'));
 let config={},verified=false;
 try{const snapshot=JSON.parse(boot?.textContent||'{}');config=snapshot.config||{};verified=!!snapshot.config&&snapshot.me?.student===null&&!snapshot.me?.teacher;}catch{}
 boot?.remove();
 window.blissfulAnalytics?.view('account',{excluded:!verified||!!config.review||!!config.demo||!!config.test,signed:false});
 // Returning from a different tab must not leave a newly signed-in user on
 // guest-only navigation. Never fetch private identity on initial render.
 let identityPending=false;
 async function checkIdentity(){
  if(identityPending||document.hidden)return;
  identityPending=true;
  try{const response=await fetch('/api/student/me',{cache:'no-store',credentials:'same-origin'});if(response.ok){const me=await response.json();if(me.student||me.teacher)location.reload();}}
  catch{}finally{identityPending=false;}
 }
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)void checkIdentity()});
 window.addEventListener('pageshow',event=>{if(event.persisted)void checkIdentity()});
 const assign=(id,fn)=>{const el=$(id);if(el)el.onclick=fn;};
 const route=page=>{const url=new URL('/',location.origin);url.searchParams.set('page',page);location.assign(url);};
 const entry=id=>{const url=new URL('/',location.origin);url.searchParams.set('page','home');url.searchParams.set('entry',id);location.assign(url);};
 const top=()=>window.scrollTo({top:0,behavior:'instant'});
 const notice=()=>{const el=$('guestPassMessage');el.textContent='로그인 후 이용할 수 있어요.';el.classList.remove('hidden');};
 for(const id of ['homeNav','footerHomeNav','passNav'])assign(id,top);
 for(const id of ['heroRegister'])assign(id,()=>route('signup'));
 assign('headerStudentSignIn',()=>route('login'));
 assign('aboutNav',()=>route('about'));
 assign('dailyNav',()=>route('daily-beatitudes'));
 assign('sevenBeatitudesNav',()=>route('seven-days-beatitudes'));
 assign('reviewNav',()=>route('reviews'));
 for(const id of ['guestTrialOpen','guestTrialNav','mobileTrialShortcut','guestRecover','homePrices','homeFaq','contactCenterOpen'])
  assign(id,()=>entry(id));
 assign('homeBook',notice);
 assign('installApp',()=>{const hint=$('installHint');hint.textContent='휴대폰 브라우저의 메뉴(⋮) 또는 공유 버튼에서 ‘홈 화면에 추가’를 선택해 주세요.';hint.classList.remove('hidden');});
 if($('footerContact'))$('footerContact').textContent=Array.isArray(config.business)&&config.business.some(x=>x.label==='이메일'&&x.value===config.contact)?'':(config.contact||'');
 // Register only after the public page is available; the worker remains
 // responsible for its existing network-only session rules.
 window.addEventListener('load',()=>{if('serviceWorker' in navigator&&window.isSecureContext)navigator.serviceWorker.register('/service-worker.js',{scope:'/'}).catch(()=>{});},{once:true});
})();
