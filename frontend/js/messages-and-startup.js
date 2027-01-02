// The static note/post editors are teacher-only. Construct them once
// after role verification, not while every guest or student opens the site.
let teacherEditorsReady=false;
function initializeTeacherEditors(){
 if(teacherEditorsReady||!admin||student)return;
 for(const [id,name,spelling] of [
  ['noteForm','text',true],
  ['boardForm','content',true],['dailyAdminForm','content',true],
  ['inlineNoteForm','text',false],['materialNoteForm','text',false]
 ]){
  const form=$('#'+id);
  if(!form.querySelector('.rich-editor'))installRich(id,name);
  const editor=form.querySelector('.rich-editor');
  if(spelling&&!form.querySelector('.spelling-help'))editor.before(spellingHelp.cloneNode(true));
 }
 for(const [id,registry] of [['boardForm','inlineBoardEditor'],['dailyAdminForm','inlineDailyEditor']]){
  const form=$('#'+id);
  if(!regularVideoFields(form))installRegularPostControls(form);
  markPostEditorClean(registry);
 }
 const toolbar=$('#boardForm .rich-toolbar');
 if(toolbar)toolbar.before(studioFeatureDescription('YouTube, Instagram 또는 TikTok 공개 게시물 URL을 본문에 넣으면 목록에서 재생할 수 있습니다.'));
 teacherEditorsReady=true;
}

function initializePublicPage(){
 config={demo:false,checkoutEnabled:false,review:false,public:true,business:publicPage.business,guestTrialEnabled:publicPage.trialEnabled};
 student=null;admin=false;
 renderBusinessFooter(config.business);
 if(publicPage.review){$('#headerStudentSignIn').title='정식 오픈 전에는 인증된 테스트 사용자만 로그인할 수 있습니다.';}
 if(publicPage.post){sharedTarget.page=publicPage.section==='beatitudes'?'daily-beatitudes':'board';sharedTarget.post=publicPage.post;}
 publicInitializing=true;
 try{view(publicPage.view);}finally{publicInitializing=false;}
 $('#footerContact').textContent=Array.isArray(config.business)&&config.business.some(x=>x.label==='이메일'&&x.value===publicPage.contact)?'':(publicPage.contact||'');
 setupStudioPwa();
}
function initializeOptionalStudioUi(){
 for(const [label,init] of [
  ['PWA',()=>setupStudioPwa()],
  ['payment controls',()=>syncPaymentAvailability()],
  // Booking view already renders its own calendar via renderDur(). Do not
  // construct the hidden member calendar during guest or unrelated startup.
  ['demo notice',()=>{$('#demo').classList.toggle('hidden',!config.demo&&!config.test);if(config.test)$('#demo').textContent='Payment provider test mode · No real money is collected. Use sample details.';}]
 ]){try{init()}catch(e){console.error('Optional '+label+' initialization failed',e)}}
}
async function startStudio(){if(publicPage){initializePublicPage();return;}try{if(!local){const embedded=document.getElementById('studioBootstrap');let boot=null;if(embedded){try{boot=JSON.parse(embedded.textContent)}catch{}embedded.remove();}if(!boot||!boot.config||!boot.me||!Object.hasOwn(boot.me,'student')){sessionStatus('로그인 상태를 확인하고 있습니다.');const [settings,identity]=await Promise.all([api('config'),api('student/me')]);boot={config:settings,me:identity};}config=boot.config;let me=boot.me;if(!me||!Object.hasOwn(me,'student'))throw Error('로그인 상태를 확인할 수 없습니다.');student=me.student;admin=!!me.teacher&&!student;studentSocial.restore(me);teacherSpeechVoice=admin?readingVoicePreference(me.teacher_speech_voice):DEFAULT_READING_VOICE;sessionReady=true;syncSessionActions();sessionStatus('');await ensureStudioScripts(me,false,!opensLightView());try{renderBusinessFooter(config.business);$('#footerContact').textContent=Array.isArray(config.business)&&config.business.some(x=>x.label==='이메일'&&x.value===config.contact)?'':(config.contact||'');$('#emailHelp').textContent=config.emailEnabled?'가입하신 이메일로 인증 링크를 요청해 주세요.':'이메일 발송을 이용할 수 없습니다.';}catch(e){console.error('Optional footer initialization failed',e)}$('#authStartupStatus').hidden=true;if(admin){$('#login').classList.add('hidden');$('#dashboard').classList.remove('hidden');}}}catch(e){console.error('Studio account initialization failed',e);throw e}const signupIntent=!student&&!admin&&!config.review&&(new URLSearchParams(location.search).get('page')==='signup'||new URLSearchParams(location.hash.slice(1)).has('signup'));let dateParts=today().split('-').map(Number);year=dateParts[0];month=dateParts[1]-1;selected=today();window.addEventListener('hashchange',()=>{handleAccountLink().catch(e=>console.error('Account link failed',e))});if(signupIntent){if(new URLSearchParams(location.hash.slice(1)).has('signup'))await handleAccountLink();else{openSignupLinkPage();await refreshSignupStatus();}$('#authStartupStatus').hidden=true;}else $('#authStartupStatus').hidden=true;if(signupIntent){initializeOptionalStudioUi();return;}const initialQuery=new URLSearchParams(location.search),requestedView=viewForRoute(initialQuery.get('page')),returnView=viewForRoute(initialQuery.get('returnPage')),expired=!student&&!admin&&(sessionWasSigned()||initialQuery.get('expired')==='1');if(student){if(!restorePolicyCart())restoreStoredCart();markSessionSigned(true)}else if(admin)markSessionSigned(false);if(studentPrivateViews.has(returnView))pendingStudentView=returnView;if(initialPublicPage){sharedTarget.page=initialPublicPage.section==='beatitudes'?'daily-beatitudes':initialPublicPage.section==='student-board'?'board':'about';sharedTarget.post=initialPublicPage.post||'';publicInitializing=true;try{view(initialPublicPage.view)}finally{publicInitializing=false}}else {let target=adminLoginIntent&&!config.review?'teacher':requestedView||(admin?'teacher':student?studentHomeView():config.review?'loginPage':'account');if(student&&!cartItem&&target==='checkout')target='passes';if(expired&&target==='account'&&!requestedView)target='loginPage';if(window.studioMockExam)view('myLessons',true,{learningTab:'speaking'});else if(student&&takeClaimedMockResult())view('myLessons',true,{learningTab:'journey'});else view(target,true);if(!student&&!admin&&currentStudioView==='loginPage'&&(expired||studentPrivateViews.has(target)))showAccountMessage(expired?'로그인 세션이 만료되었습니다. 다시 로그인해 주세요.':'로그인 후 이용할 수 있습니다.');}loadStudyAfterFirstView();initializeOptionalStudioUi();if(trialIntent&&!admin&&!adminLoginIntent)setTrialIntent(true);summary();let q=new URLSearchParams(location.search);if(q.has('result')&&student&&!local){view('student');await openPassManager();let record=studentOrderById(q.get('ref'));if(q.get('result')==='paid'&&!config.review&&!config.test&&!config.demo&&record?.status==='paid')window.blissfulAnalytics?.purchase(record);$('#passReceipt').textContent=record?.status==='paid'?'결제가 확인되어 수강권이 지급되었습니다.':'Payment not confirmed. Check purchase history and contact '+studioSupport.english+' before paying again.';$('#passReceipt').classList.remove('hidden');if(student?.guest_trial&&record?.status==='paid'){view('student');$('#receipt').textContent='결제 완료! 체험 수업을 예약해 주세요.';$('#receipt').classList.remove('hidden')}}if(q.has('result')){clearStoredCart();const u=new URL(location.href);u.searchParams.delete('result');u.searchParams.delete('ref');history.replaceState({},'',u.href)}if(q.get('account')==='closed'&&!student&&!admin){history.replaceState({},'',location.pathname);mode(false);showAccountMessage('회원탈퇴가 완료되었습니다.')}await handleAccountLink();openTeacherMessageLink()}
function reportStudioStartupFailure(e){console.error('Studio startup failed',e);if(!sessionReady){sessionStatus('서버에 연결하지 못해 로그인 상태를 확인할 수 없습니다. 다시 연결해 주세요.',true);$('#studentSubmit').disabled=!(window.studioIndependentAuth&&$('#authHeading').textContent.trim()==='로그인')||!!window.studioAuthActionPending;$('#signupSend').disabled=true;$('#loginForm').querySelector('button[type=submit],button')?.setAttribute('disabled','');return}sessionStatus('일부 정보를 불러오지 못했습니다. 다시 연결해 주세요.',true);const directAuth=['signup','login'].includes(new URLSearchParams(location.search).get('page'))||new URLSearchParams(location.hash.slice(1)).has('signup');if(directAuth&&!student&&!admin&&!config.review){$('#account').classList.add('hidden');$('#authPage').classList.remove('hidden');const status=$('#authStartupStatus');status.hidden=false;status.textContent=window.studioIndependentAuth&&$('#authHeading').textContent.trim()==='로그인'?'일부 정보를 불러오지 못했습니다. 로그인은 계속할 수 있습니다.':'회원 정보를 불러오지 못했습니다. 새로고침 후 다시 시도해 주세요.';$('#studentSubmit').disabled=!(window.studioIndependentAuth&&$('#authHeading').textContent.trim()==='로그인')||!!window.studioAuthActionPending;$('#signupSend').disabled=true;return}if(adminLoginIntent){const status=$('#loginError');status.hidden=false;status.textContent='서버에 연결하지 못했습니다. 새로고침 후 다시 시도해 주세요.';return}const home=$('#account');const visible=[...studioSections()].some(el=>el!==home&&!el.classList.contains('hidden')&&!el.hidden&&el.getClientRects().length>0);
 if(!visible){home?.classList.remove('hidden');const status=$('#homeStartupStatus');if(status){status.hidden=false;status.textContent='일부 화면을 불러오지 못했습니다. 새로고침 후 다시 시도해 주세요.';}}}
// Replay only an allowlisted ordinary guest navigation after the full shell
// has initialized. No booking, payment, mutation or credential action is replayed.
const guestHomeEntry=new URLSearchParams(location.search).get('entry');
async function startStudioWithEntry(){
 try{await startStudio()}finally{
  delete document.querySelector('main.wrap').dataset.waiting;
  // Two frames later the header's buttons have found their places.
  requestAnimationFrame(()=>requestAnimationFrame(()=>{delete document.body.dataset.studioStarting}));
 }
 window.studioFriends?.link();
 if(sessionReady&&student&&!admin&&!publicPage&&!config.review&&guestHomeEntry==='contactCenterOpen'){
  const url=new URL(location.href);url.searchParams.delete('entry');history.replaceState(history.state,'',url);
  return studioSupport.open();
 }
 if(!sessionReady||student||admin||publicPage||config.review||currentStudioView!=='account')return;
 if(['reviewNav','guestTrialOpen','guestTrialNav','guestRecover','homePrices','homeFaq','contactCenterOpen'].includes(guestHomeEntry)){
  const url=new URL(location.href);url.searchParams.delete('entry');history.replaceState(history.state,'',url);
  document.getElementById(guestHomeEntry==='guestTrialNav'?'guestTrialOpen':guestHomeEntry)?.click();
 }
}
// Resolves once the lists of the page have arrived and nothing moves for a few frames, or after the limit.
async function studioPageSettled(limit,frames){
 const until=performance.now()+limit,main=document.getElementById('studioMain');let quiet=0,height=0;
 while(quiet<frames&&performance.now()<until){
  await new Promise(requestAnimationFrame);
  const now=main.offsetHeight;quiet=studioReadsRunning||now!==height||document.fonts?.status==='loading'?0:quiet+1;height=now;
 }
}
// The served page stays covered (LOADING in studio_assets.py) until its first view is complete.
// A slow list does not hold the rest of the page for long.
// A shared post already shows its first picture (studio_shared_post.py). The opened post takes over once it has drawn the same one.
async function sharedPictureReady(){
 const first=document.querySelector('#sharedPost>img'),same=first&&[...document.querySelectorAll('#dailyPostPopup[open] .post-slides img')].find(img=>img.src===first.src);
 if(same)await Promise.race([same.decode().catch(()=>{}),new Promise(done=>setTimeout(done,1500))]);
}
async function showStudioPage(){
 if(!window.studioShowPage)return;
 await studioPageSettled(2500,6);await sharedPictureReady();studioShowPage();
}
// Another page inside the app appears the same way: the menus stay, its content comes at once.
let studioPageTurn=0;
async function coverStudioPage(){
 const root=document.documentElement,turn=++studioPageTurn;
 if(!window.studioShowPage||root.hasAttribute('data-loading'))return;
 root.setAttribute('data-switching','');await studioPageSettled(700,3);
 if(turn===studioPageTurn)root.removeAttribute('data-switching');
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',()=>startStudioWithEntry().catch(reportStudioStartupFailure).finally(showStudioPage),{once:true});else void startStudioWithEntry().catch(reportStudioStartupFailure).finally(showStudioPage);

