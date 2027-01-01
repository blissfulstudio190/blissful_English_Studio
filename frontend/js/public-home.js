// Lightweight guest landing. The existing application retains ownership of
// forms, consent, booking, payments and account operations.
(()=>{
 'use strict';
 const $=id=>document.getElementById(id);
 // Account links are fragments (not visible to the server). Forward to the
 // complete shell without transmitting the token in the query string.
 if(location.hash&&!['#studioMain','#learning','#booking'].includes(location.hash)){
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
 const route=(page,options={})=>{
  const url=new URL('/',location.origin);
  url.search=new URLSearchParams({page,...options});
  location.assign(url);
 };
 const top=()=>window.scrollTo({top:0,behavior:'instant'});
 for(const id of ['homeNav','footerHomeNav'])assign(id,top);
 assign('passNav',()=>{window.studioHomeSections.show('booking');$('homeCalendarTitle').scrollIntoView();});
 for(const id of ['heroRegister'])assign(id,()=>route('signup'));
 assign('headerStudentSignIn',()=>route('login'));
 // The switch below already offers learning and booking.
 const covered=window.studioHomeSections?.covers('account');
 for(const id of ['studentNav','passNav']){const item=$(id);item.hidden=!!covered;item.classList.toggle('hidden',!!covered);}
 assign('studentNav',()=>$('homeLearning').scrollIntoView());
 assign('aboutNav',()=>route('about'));
 assign('dailyNav',()=>route('daily-beatitudes'));
 // The page arrives with both hidden, for the full application to decide.
 for(const [id,page,on] of [['favbreadNav','board',true],['neighborsNav','neighbors',!!config.gardenBrowsing]]){
  const item=$(id);item.hidden=!on;item.classList.toggle('hidden',!on);assign(id,()=>route(page));
 }
 for(const id of ['supportNav','supportFloat'])assign(id,()=>route('home',{entry:'contactCenterOpen'}));
 assign('reviewNav',()=>route('reviews'));
 assign('guestRecover',()=>route('trial',{lookup:'booking'}));
 for(const id of ['guestTrialOpen','homePrices','homeFaq','contactCenterOpen'])
  assign(id,()=>route('home',{entry:id}));
 assign('installApp',()=>{const hint=$('installHint');hint.textContent='휴대폰 브라우저의 메뉴(⋮) 또는 공유 버튼에서 ‘홈 화면에 추가’를 선택해 주세요.';hint.classList.remove('hidden');});
 if($('footerContact'))$('footerContact').textContent=Array.isArray(config.business)&&config.business.some(x=>x.label==='이메일'&&x.value===config.contact)?'':(config.contact||'');
 // Register only after the public page is available; the worker remains
 // responsible for its existing network-only session rules.
 window.addEventListener('load',()=>{if('serviceWorker' in navigator&&window.isSecureContext)navigator.serviceWorker.register('/service-worker.js',{scope:'/'}).catch(()=>{});},{once:true});
})();
