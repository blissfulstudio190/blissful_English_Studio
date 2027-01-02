function placeReservationCard(target){const slot=$(target==='profile'?'#profileReservationSlot':'#bookingUpcomingSlot'),card=$('#upcomingCard');if(slot&&card&&card.parentElement!==slot)slot.append(card);}
function selectBookingPane(pane='new'){const el=$('#student');el.dataset.bookingPane=pane;for(const b of el.querySelectorAll('[data-booking-pane]'))b.setAttribute('aria-pressed',String(b.dataset.bookingPane===pane));if(pane==='upcoming')paginateBookingRows();}
for(const b of document.querySelectorAll('[data-booking-pane]'))b.addEventListener('click',()=>selectBookingPane(b.dataset.bookingPane));
// Navigation preferences are deliberately in-memory and scoped to the current student.
let navigationStudent='',navigationChoices={learning:'journey',profile:'history'};
function navigationPreferences(){
 const owner=student&&!admin&&!student.guest_trial&&!config.review?String(student.id||''):'';
 if(owner!==navigationStudent){window.clearProfileLessonHistory?.();navigationStudent=owner;navigationChoices={learning:'journey',profile:'history'}}
 return navigationChoices;
}
function rememberNavigationChoice(key,value){const state=navigationPreferences();if(navigationStudent)state[key]=value;}
function preferredLearningTab(){
 const explicit=new URLSearchParams(location.search).get('tab');
 if(['journey','vocab','lessons','speaking'].includes(explicit))return explicit;
 return navigationPreferences().learning;
}
function selectProfilePane(pane,refreshHistory=true){
 const profile=$('#profile');
 const tabs=[...profile.querySelectorAll('[data-profile-submenu=settings] button')];
 // 설정 opens its first available choice. A choice this account lacks falls back to 프로필.
 if(pane==='settings')pane=tabs.find(b=>!b.hidden)?.dataset.profilePane||'personal';
 let settingsTab=tabs.find(b=>b.dataset.profilePane===pane);
 if(!settingsTab&&!['personal','history','certificates','messages','reservations','bookingHistory'].includes(pane))return;
 if(settingsTab?.hidden){pane='personal';settingsTab=null}
 // Keep a direct URL for 프로필 and Settings tabs. Never put student data in the address.
 const url=new URL(location.href);
 if(!window.studioStudentPreview&&url.searchParams.get('page')==='profile'){
  if(settingsTab||pane==='personal')url.searchParams.set('tab',pane);else url.searchParams.delete('tab');
  if(location.href!==url.href)history.replaceState(history.state,'',url.href);
 }
 const previous=profile.dataset.activePane;
 rememberNavigationChoice('profile',pane);
 profile.dataset.activePane=pane;
 studentApp.consent();
 placeReservationCard(pane==='reservations'?'profile':'booking');
 const group=['reservations','bookingHistory'].includes(pane)?'reservations':settingsTab?'settings':pane;
 for(const button of profile.querySelectorAll('[data-profile-pane]')){
  const selected=button.dataset.profileGroup?button.dataset.profileGroup===group:button.dataset.profilePane===pane;
  button.setAttribute('aria-pressed',String(selected));
 }
 const open=profile.querySelector('#profileMainMenu>[aria-pressed=true]');
 if(open)profile.querySelector('.profile-page-title')?.setAttribute('data-pane-name',open.textContent.trim());
 for(const submenu of profile.querySelectorAll('[data-profile-submenu]'))submenu.hidden=submenu.dataset.profileSubmenu!==group;
 if(group==='reservations'&&student&&!admin){
  loadHistory().catch(e=>{$('#bookingEventList').textContent=e.message;$('#upcomingRecords').textContent=e.message;});
 }
 if(previous==='certificates'&&pane!=='certificates'){
  certificateGeneration++;clearCertificatePreview();window.clearProfileLessonHistory?.();
 }
 if(pane==='certificates'){
  loadCertificates();
  if(student&&!admin)loadProfileLessonHistory();
 }
 if(pane==='personal'){
  syncProfileEmailPassword();studentSocial.profile();studentApp.profile();
 }
 if(previous==='voice'&&pane!=='voice')stopProfileVoice();
 if(pane==='history')window.studioProAccount?.open();
 if(pane==='learning')renderStudyNoticeSettings($('#profileStudyNoticeSettings'));
 if(pane==='privacy')void window.studioFriends?.openAccount();
 if(previous==='messages'&&pane!=='messages')window.clearProfileDirectMessages?.();
 if(pane==='messages'&&student&&!admin&&!student.guest_trial)window.loadProfileDirectMessages?.();
 if(refreshHistory&&pane==='history'&&student&&!admin)loadPasses().catch(e=>{$('#passOrders').textContent=e.message});
}

// The same destinations stay mounted across desktop and compact layouts.
for(const button of document.querySelectorAll('#profile [data-profile-pane]')){
 button.addEventListener('click',()=>{
  selectProfilePane(button.dataset.profilePane);
 });
}
$('#profilePhotoEdit').onclick=()=>profilePhotos.toggle();
let profileReturn='myLessons';
function openProfile(from='myLessons'){if(!student)return;$('#withdrawForm').reset();$('#withdrawDetails').open=false;$('#withdrawError').textContent='';profileReturn=from;$('#profileError').textContent='';$('#profileSuccess').classList.add('hidden');view('profile');}
$('#profileNav').onclick=()=>openProfile();

$('#withdrawForm').onsubmit=async e=>{
 e.preventDefault();if(!student)return;const f=e.target,password=f.elements.password.value,withdraw_reason=f.elements.withdraw_reason.value||'prefer_not',withdraw_detail='',retain_name_v1=f.elements.retain_name_v1.checked,btn=$('#withdrawSubmit'),errBox=$('#withdrawError');if(btn.disabled)return;errBox.textContent='';if(!f.elements.confirm.checked){errBox.textContent='탈퇴에 동의해 주세요.';return;}btn.disabled=true;
 try{
  if(window.studioSampleSession){
   f.reset();btn.disabled=false;
   errBox.textContent='탈퇴 절차를 체험했어요. 샘플 계정은 그대로 유지됩니다.';
   return;
  }
  if(local){const id=student.id,rows=localStudents(),r=rows.find(x=>x.id===id);if(!r||r.hash!==await digest(r.salt+':'+password))throw Error('현재 비밀번호가 올바르지 않습니다.');const orders=allOrders(),bookings=load();const isDemoOrder=o=>o.student_id===id&&o.status==='demo'&&!o.paymentKey;const isDemoBooking=b=>b.student_id===id&&b.status==='demo'&&!b.paymentKey&&(!b.pass_order||orders.some(o=>o.id===b.pass_order&&isDemoOrder(o)));const upcoming=b=>seoulLessonMillis(b.date,b.end)>Date.now();if(orders.some(x=>x.student_id===id&&['pending','processing','review'].includes(x.status))||bookings.some(x=>x.student_id===id&&['pending','processing','review'].includes(x.status)))throw Error('A payment is pending or under review. Contact '+studioSupport.english+' first.');if(bookings.some(x=>x.student_id===id&&isConfirmedLesson(x)&&upcoming(x)&&!isDemoBooking(x)))throw Error('예정된 수업을 먼저 정리해 주세요.');if(orders.some(x=>x.student_id===id&&['paid','demo'].includes(x.status)&&x.remaining>0&&!isDemoOrder(x)))throw Error('남은 수강권을 먼저 정리해 주세요.');saveOrders(orders.map(o=>isDemoOrder(o)?{...o,remaining:0}:o));save(bookings.map(x=>x.student_id===id?{...x,status:isDemoBooking(x)&&upcoming(x)?'cancelled':x.status,name:'Former student',email:'',phone:'',focus:'',reason:''}:x));saveComments(localComments().filter(x=>x.student_id!==id));extraSave(extraRows().filter(x=>x.owner!==id&&x.referrer!==id));StudioWithdrawals.saveLocal([...StudioWithdrawals.readLocal(),{id:crypto.randomUUID(),name:retain_name_v1?r.name:null,name_consent_at:retain_name_v1?Date.now()/1000:null,withdrawn_at:Date.now()/1000,reason:withdraw_reason}]);setLocalStudents(rows.filter(x=>x.id!==id));}
  else {const result=await api('student/withdraw',{password,confirm:true,withdraw_reason,withdraw_detail,retain_name_v1});if(!result.ok)throw Error('회원탈퇴를 확인할 수 없습니다.');}
 }catch(err){errBox.textContent=err.message;btn.disabled=false;return;}
 // Account deletion has committed. Do not let a later UI error prevent logout.
 student=null;admin=false;passOrders=[];passOrdersOwner=null;signupStatusEpoch++;signupVerifiedEmail='';signupWaitingEmail='';signupEmailEdited=false;
 try{sessionStorage.removeItem('blissful-trial-intent');}catch{}
 if(!local){location.replace(location.pathname+'?account=closed');return;}
 f.reset();$('#withdrawDetails').open=false;$('#studentForm').reset();setTrialIntent(false);resetEdit();mode(false);view('account');showAccountMessage('회원탈퇴가 완료되었습니다.');btn.disabled=false;
};

function syncProfileEmailPassword(){const f=$('#profileForm'),changed=!!student&&f.elements.email.value.trim().toLowerCase()!==String(student.email||'').toLowerCase();$('#profileEmailPassword').hidden=!changed||!!window.studioSampleSession;if(!changed)f.elements.password.value='';}
$('#profileForm').elements.email.addEventListener('input',syncProfileEmailPassword);
$('#profileForm').onsubmit=async e=>{e.preventDefault();if(!student)return;let f=e.target,x=Object.fromEntries(new FormData(f));x.name=x.name.trim();x.email=x.email.trim().toLowerCase();x.phone=x.phone.trim();$('#profileError').textContent='';$('#profileSuccess').classList.add('hidden');$('#profileSave').disabled=true;try{if(!x.name||x.name.length>100||!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(x.email)||x.email.length>200||x.phone.length>40)throw Error('연락처를 확인해 주세요.');if(local){let rows=localStudents(),r=rows.find(r=>r.id===student.id);if(!r)throw Error('다시 로그인해 주세요.');if(x.email!==r.email){if(!x.password||r.hash!==await digest(r.salt+':'+x.password))throw Error('이메일을 변경하려면 현재 비밀번호를 입력해 주세요.');if(rows.some(o=>o.id!==r.id&&o.email===x.email))throw Error('사용할 수 없는 이메일입니다.');}Object.assign(r,{name:x.name,email:x.email,phone:x.phone});setLocalStudents(rows);student=safeStudent(r)}else {let response=await api('student/profile',x);if(response.verificationRequired){student=null;passOrders=[];view('account');mode(false);showAccountMessage(response.delivery?'새 이메일 인증 후 다시 로그인해 주세요.':'이메일이 변경되었습니다. 인증메일을 재발송해 새 주소를 인증해 주세요.');return}student=response.student;}f.elements.password.value='';syncProfileEmailPassword();$('#profileSuccess').classList.remove('hidden')}catch(err){$('#profileError').textContent=err.message}finally{$('#profileSave').disabled=false}};
function syncAdminNavigation(){
 const teacher=!!admin&&!student&&!config.review;
 document.body.classList.toggle('compact-admin-nav',teacher);
 $('#extraNav .header-menu-label').textContent=teacher?'Students':'Student management';
 // The legacy board link duplicates Toofish. Preserve the hidden compatibility target, not a fourth menu item.
 $('#boardNav').classList.add('hidden');$('#boardNav').hidden=true;
 // The workspace rail already lists these. syncNav restores them on Reader, Community and
 // other pages, and on every screen too narrow for the rail.
 if(document.body.classList.contains('teacher-compact-workspace')&&matchMedia('(min-width:1350px)').matches){
  for(const id of ['extraNav','accountingNav','teacherMessagesNav','teacherReaderNav'])$('#'+id).classList.add('hidden');
 }
 window.StudioCompactNavigation?.sync(currentStudioView);
 // Teacher menus are in English. Members and visitors keep the labels in the markup.
 for(const [selector,english] of [['#aboutNav','About'],['#reviewNav','Reviews']]){
  const label=$(selector+' .header-menu-label');
  label.dataset.memberLabel??=label.textContent;
  label.textContent=teacher?english:label.dataset.memberLabel;
 }
}
// Members open their own learning page; visitors see members' public Greenhouses and diaries.
// The three section buttons already lead to learning and booking on the pages that show them.
// A member's menu always shows the three services and booking, as the phone's bottom menu does.
function menuCovered(){return !admin&&!student&&!!window.studioHomeSections?.covers(currentStudioView)}
function learningNavShown(){return !menuCovered()&&!admin&&(!!student||!config.review&&!publicPage)}
function syncSessionActions(){
 // Label role-gated destinations before making them visible, even while the study bundle loads.
 syncStudioJournalLabels();
 syncPaymentNoticeOwner();
 if(bookingSuccessOwner&&student?.id!==bookingSuccessOwner)clearBookingSuccess();
 if(passOrdersOwner!==student?.id||admin){manualPaymentReceipts=[];studentManualTransactions=[];$('#studentManualTransactions')?.replaceChildren();$('#studentManualReceipts')?.replaceChildren();const manual=$('#manualReceiptDialog');if(manual?.open&&!admin)manual.close();const viewReceipt=$('#manualReceiptViewDialog');if(viewReceipt?.open)viewReceipt.close();}
 const role=student?'student':admin?'teacher':'guest';
 if(role==='teacher'){window.blissfulAnalytics?.excludeTeacher();initializeTeacherEditors();}
 for(const [id,visible] of [['headerStudentSignIn',role==='guest'],['studentLogout',role==='student'],['teacherLogout',role==='teacher'],['teacherJournalNav',role==='teacher'&&!config.review]]){
  const control=$('#'+id);control.hidden=!visible;control.classList.toggle('hidden',!visible);
 }
 document.body.dataset.studioSessionRole=role;
 // Account identity and essential menu state must not depend on optional widgets.
 const signed=role!=='guest',member=role==='student',guestTrial=!!student?.guest_trial;
 if(signed)$('#guestLoginNotice')?.classList.add('hidden');
 const covered=menuCovered();
 for(const [id,visible] of [['studentNav',learningNavShown()],['bookNav',member&&!guestTrial&&!covered],...(role==='guest'||role==='student'?[['passNav',!(covered&&role==='guest')]]:[]),['profileNav',member&&!guestTrial],['guestAccessCard',!signed],['guestIntro',!signed]]){
  const el=$('#'+id);if(el){el.hidden=!visible;el.classList.toggle('hidden',!visible);}
 }
}
function syncLearningPageTitle(){
 const learningTitle=$('#historyGreetingText');
 if(learningTitle)learningTitle.textContent='나의 학습';
}
let referralViewOwner=null;function syncNav(){window.studioPracticeNotebook?.sync();navigationPreferences();syncSessionActions();window.studioSevenBeatitudes?.sync?.();if(!student||admin||student.id!==certificateOwner)clearCertificatePreview();document.body.classList.toggle('studio-member-nav',!!student&&!admin);document.body.classList.toggle('studio-visitor-nav',!student&&!admin);if(activeStudentNote&&(!canViewMyNotes()||activeStudentNote.owner!==student.id))clearStudentNote();for(const id of ['boardSearch','dailySearch']){const visible=!!student&&!admin&&!student.guest_trial&&!config.review;const label=$('#'+id+'ActivityLabel'),sel=$('#'+id+'Activity');label.hidden=!visible;if(!visible||sel.dataset.owner!==student?.id)sel.value='all';sel.dataset.owner=student?.id||'';}const referralOwner=student&&!student.guest_trial&&!admin?student.id:null;$('#profileReferralCard').classList.toggle('hidden',referralOwner===null);if(referralViewOwner!==referralOwner){referralViewOwner=referralOwner;$('#refCode').textContent='';$('#referralEntries').replaceChildren();$('#referralStatus').textContent='';$('#referralForm').reset();}document.body.classList.toggle('teacher-workspace',!!admin);if(typeof syncTeacherWorkspaceNav==='function')syncTeacherWorkspaceNav();let signed=!!student||admin;for(const b of document.querySelectorAll('[data-calendar-subscribe]'))b.hidden=!student||admin||student.guest_trial||local||config.review;if(!student||admin||calendarSubscriptionOwner&&calendarSubscriptionOwner!==student.id)clearCalendarSubscription();$('#dailyFooterCta').hidden=signed;$('#aboutTrialStart').classList.toggle('hidden',signed);$('#aboutStart').textContent=student?'수강권 충전':'회원가입';$('#aboutStart').toggleAttribute('data-web-purchase',!!student);$('#aboutNav').classList.toggle('hidden',signed);$('#aboutNav').hidden=signed;$('#extraNav').classList.toggle('hidden',!admin);$('#extraNav .header-menu-label').textContent='Student management';const nameAdmin=document.querySelector('.business-name-admin');if(nameAdmin){nameAdmin.disabled=!!admin||!!config.review||!!publicPage?.review;if(nameAdmin.disabled)nameAdmin.removeAttribute('aria-label');else nameAdmin.setAttribute('aria-label',nameAdmin.textContent+' · 관리자 로그인');}$('#adminCalendarNav').classList.toggle('hidden',!admin);$('#accountingNav').classList.toggle('hidden',!admin||!!student||!!config.review);$('#accountingNav').hidden=!admin||!!student||!!config.review;for(const k of ['adminModeratorNav','adminDailyModeratorNav']){$('#'+k).classList.add('hidden');$('#'+k).hidden=true;}$('#studentNav').classList.toggle('hidden',!learningNavShown());$('#studentNav').hidden=!learningNavShown();$('#studentNav .header-menu-label').textContent='나의 학습';for(let key of ['bookNav','profileNav']){const navButton=$('#'+key),off=!student||key==='bookNav'&&menuCovered();navButton.classList.toggle('hidden',off);navButton.hidden=off;}$('#passNav').classList.toggle('hidden',admin||!student&&menuCovered());$('#passNav').hidden=!student&&menuCovered();$('#passNav').classList.remove('login-needed');$('#passNav .header-menu-label').textContent=student?'수강권 충전':'예약 가능 시간';if(student&&isStudioNativeApp())$('#passNav .header-menu-label').textContent='수강권';$('#guestIntro').classList.toggle('hidden',signed);$('#guestAccessCard').classList.toggle('hidden',signed);syncLearningPageTitle();$('#guestTrialOpen').classList.toggle('hidden',signed);for(const k of ['profileNav','reviewNav']){const el=$('#'+k);if(!el)continue;const hide=k==='profileNav'?(!student||!!student.guest_trial):false;el.classList.toggle('hidden',hide);el.hidden=hide;}if(student?.guest_trial){$('#passNav .header-menu-label').textContent='체험 수강권';$('#studentNav .header-menu-label').textContent='예약 내역';$('#bookNav').classList.toggle('hidden',menuCovered()||!hasBookableTrial());$('#bookNav').hidden=menuCovered()||!hasBookableTrial();}for(const sync of [syncLearningNav,syncTrialAvailability,syncMobileNav,syncInlineEditors,syncQuestionNav,syncAdminNavigation]){try{sync()}catch(e){console.error('Optional navigation update failed',e)}}if(!qaIdentity()&&$('#directDialog').open)$('#directDialog').close();window.StudioNativeBridge?.sync();}
// All full-page navigation starts at the document top, not at the old view's offset.
let pageScrollEpoch=0,pageScrolled=true;
document.addEventListener('scroll',()=>{pageScrolled=true},{passive:true});
if('scrollRestoration' in history)history.scrollRestoration='manual';
function resetPageScroll(){
 const epoch=++pageScrollEpoch;
 const top=()=>{window.scrollTo({top:0,left:0,behavior:'instant'});const root=document.scrollingElement;if(root){root.scrollTop=0;root.scrollLeft=0}};
 // The frame callback runs before the new page is painted. Scrolling here as well
 // would only force an extra style and layout pass on every page change.
 // Scroll events are delivered before this callback, so an untouched page is at the top.
 requestAnimationFrame(()=>{if(epoch===pageScrollEpoch&&pageScrolled){pageScrolled=false;top()}});
}
// Discover late-mounted pages (journal and order confirmation) on each navigation.
// Materials are the only routed section nested inside another page.
function studioSections(){
 return document.querySelectorAll('main.wrap > section[id], #studentMaterialsPage');
}
// Forms shared by several routes live outside the individual sections.
// Tie each opening to its initiating view, leaving global overlays alone.
function showStudioViewDialog(dialog){
 if(dialog.open)return;
 dialog.dataset.ownerView=currentStudioView;
 dialog.showModal();
}
function displayStudioSection(display){
 for(const dialog of document.querySelectorAll('dialog[open][data-owner-view]')){
  if(dialog.dataset.ownerView!==display)dialog.close();
 }
 for(const section of studioSections()){
  const visible=section.id===display||(display==='studentMaterialsPage'&&section.id==='myLessons');
  if(visible&&section.classList.contains('hidden'))resetStudioFeatureDescriptions(section);
  setStudioPanelVisible(section,visible);
 }
 syncStudioView();
}
// The styles read the open section and its full-screen modes from <html>. A page-wide
// body:has(#section:not(.hidden)) made every small change recalculate the whole page.
const studioViewModes=['reader-focus-mode','writing-focus','practice-focus','note-editor-focus','note-writing-active','note-nav-collapsed'];
function syncStudioView(){
 const open=[...studioSections()].filter(section=>!section.hidden&&!section.classList.contains('hidden')),root=document.documentElement;
 const names=open.map(section=>section.id).join(' '),modes=studioViewModes.filter(mode=>open.some(section=>section.classList.contains(mode))).join(' ');
 if(root.dataset.view!==names)root.dataset.view=names;
 if((root.dataset.viewMode||'')!==modes)root.dataset.viewMode=modes;
}
{
 // Runs before the next paint, whichever code opened a section or its full-screen mode.
 const watch=new MutationObserver(syncStudioView),seen=new WeakSet();
 const add=()=>{for(const section of studioSections())if(!seen.has(section)){seen.add(section);watch.observe(section,{attributes:true,attributeFilter:['class','hidden']})}};
 new MutationObserver(()=>{add();syncStudioView()}).observe(document.querySelector('main.wrap'),{childList:true});
 add();syncStudioView();
}
function restoreCurrentRoute(){
 const url=new URL(location.href);
 url.searchParams.set('page',studioRoutes[currentStudioView]);
 history.replaceState({},'',url.href);
}
// History may remember the writing choice, never a date, entry ID or journal contents.
function dailyJournalMode(id,mode){
 return id==='studentJournalPage'&&student?.id&&!admin&&(mode==='topic'||mode==='free')?mode:null;
}
function writeStudioRoute(id,replaceRoute,options,lookup){
 if(window.studioStudentPreview||window.studioMockExam||local||publicPage||publicInitializing)return;
 const route=studioRoutes[id],url=new URL(location.href);
 if(url.pathname.startsWith('/public/')||url.pathname==='/admin-login'){url.pathname='/';url.search=''}
 const query=url.searchParams;
 if(route)query.set('page',route);else query.delete('page');
 if(route!==sharedTarget.page)query.delete('post');
 if(id!=='loginPage'&&id!=='signupPage')pendingStudentView=null;
 if(id==='loginPage'&&studentPrivateViews.has(pendingStudentView))query.set('returnPage',studioRoutes[pendingStudentView]);
 else query.delete('returnPage');
 if(id!=='loginPage')query.delete('expired');
 query.delete('blessing');
 if(lookup)query.set('lookup',lookup);else query.delete('lookup');
 if(id==='teacherProfile'||id==='profile'){
  if(options.settingsTab)query.set('tab',options.settingsTab);
  else if(!replaceRoute)query.delete('tab');
 }
 else if(id!=='myLessons')query.delete('tab');
 else if(['journey','vocab','lessons','speaking'].includes(options.learningTab))query.set('tab',options.learningTab);
 else if(!replaceRoute&&!['journey','vocab','lessons','speaking'].includes(query.get('tab')))query.set('tab',navigationPreferences().learning);
 const lessonState=studentNoteViews.has(id)&&options.lesson?rememberLesson(options.lesson):null;
 if(url.href!==location.href){
  const journalMode=dailyJournalMode(id,options.journalPane?.mode);
  history[replaceRoute||!route?'replaceState':'pushState'](journalMode?{journalMode}:lessonState||{},'',url.href);
 }else if(lessonState&&!replaceRoute)history.replaceState(lessonState,'',url.href);
}
function view(id,replaceRoute=false,options={}){
 // Generic routes never include a student's name, query, note or material.
 if(replaceRoute&&studentNoteViews.has(id)&&!options.lesson)options={...options,lesson:recallLesson()};
 if(studentNoteViews.has(id)&&(!options.lesson||!canViewMyNotes())){
  id='myLessons';options={learningTab:'lessons'};
 }
 if(studentNoteViews.has(currentStudioView)&&activeStudentNote){
  const note=activeStudentNote;
  if(canViewMyNotes()&&note.owner===student.id&&note.writer?.pending()){
   void finishStudentHomework().then(ok=>{
    if(note!==activeStudentNote)return;
    if(ok)view(id,replaceRoute,options);
    else if(replaceRoute&&location.href!==note.url)history.pushState(note.state,'',note.url);
   });
   return false;
  }
  clearStudentNote();
 }
 if(id==='adminAllNotesPage'&&!options.studentOwner)id='teacherNotesPage';
 if(id==='adminMaterialsPage'&&!options.studentOwner)id='teacherLibraryPage';
 if(typeof leaveTeacherLibrary==='function'&&!leaveTeacherLibrary(id,replaceRoute))return false;
 if(id==='cart')id='checkout';
 if(id==='board'||id==='moderator')id='sevenBeatitudes';
 // The website is for journals. Gardens are visited in the app, so only the teacher's reports still open here.
 if(id==='neighborsPage'&&!config.gardenBrowsing&&!admin)id='sevenBeatitudes';
 const params=replaceRoute?new URLSearchParams(location.search):null;
 if(id==='studentJournalPage'&&params?.get('page')===studioRoutes.studentJournalPage&&!options.journalPane&&!window.studioStudentPreview){
  const mode=dailyJournalMode(id,history.state?.journalMode);
  if(mode)options={...options,journalPane:{mode}};
 }
 const requestedLookup=options.lookup??params?.get('lookup');
 const lookup=id==='guestTrialPage'&&['booking','passes'].includes(requestedLookup)?requestedLookup:'';
 id=studioAppView(id,lookup);
 if(id==='guestTrialPage'&&(student||admin)){
  id=admin?'teacher':lookup==='passes'?'passes':'student';
  if(lookup==='booking')options={...options,bookingPane:'upcoming'};
 }
 // Browser Back can also move between My Learning tabs without changing the page.
 if(currentStudioView==='myLessons'&&(id!=='myLessons'||(options.learningTab||preferredLearningTab())!=='speaking')&&
    window.studioSpeakingSimulation?.canLeave()===false){
  if(replaceRoute){
   const url=new URL(location.href);url.searchParams.set('tab','speaking');history.replaceState({},'',url.href);restoreCurrentRoute();
  }
  return false;
 }
 if(id!==currentStudioView){
  if(currentStudioView==='adminMaterialsPage'&&!leaveMaterialEditor()){
   if(replaceRoute&&materialEditorURL)history.replaceState({},'',materialEditorURL);
   return false;
  }
  if((['board','dailyBeatitudes','moderator','dailyModerator'].includes(currentStudioView)&&!allowCommunityNavigation())||
     (currentStudioView==='teacherMessagesPage'&&!canLeaveTeacherReply())){
   if(replaceRoute)restoreCurrentRoute();
   return false;
  }
  if(currentStudioView==='studentJournalPage'&&window.studentJournal?.beforeLeave(
    ()=>view(id,replaceRoute,options),()=>{if(replaceRoute)restoreCurrentRoute()}))return;
 }
 if(currentStudioView==='extras'&&id!=='extras')detachNoteDraft($('#noteForm'));if(currentStudioView==='profile'&&id!=='profile')clearCalendarSubscription();if(!sessionReady){sessionStatus('로그인 상태를 확인하고 있습니다.');if(!local&&['loginPage','signupPage'].includes(id)){const u=new URL('/',location.origin);u.searchParams.set('page',studioRoutes[id]);if(location.pathname!==u.pathname||location.search!==u.search)location.assign(u.href);}return}if(currentStudioView==='shadowPracticePage'&&id!==currentStudioView)window.studioPracticeNotebook?.leave();if(id==='shadowPracticePage'&&!window.studioPracticeNotebook?.permitted())id=student?'myLessons':'account';if(currentStudioView==='teacherReaderPage'&&id!==currentStudioView)window.teacherReader?.stop();if(id==='teacherReaderPage'&&!qaIdentity())id=student?'myLessons':'account';if(id==='studentMaterialsPage'&&student&&(student.guest_trial||config.review))id='myLessons';if(id==='favbreadPage'&&(!student||admin||student.guest_trial))id=config.gardenBrowsing?'neighborsPage':'sevenBeatitudes';if(['neighborsPage','sharedNotesPage','favbreadPage'].includes(id)&&(config.review||local))id=student?'myLessons':'account';if(id==='studentJournalPage'&&((!admin&&!student)||student?.guest_trial||config.review||local))id=student?'myLessons':'account';if(currentStudioView==='studentMaterialsPage'&&id!==currentStudioView)clearStudentMaterials(qaIdentity()===studentMaterialListOwner);if(typeof inlineStudyPanels!=='undefined'&&currentStudioView!==id)suspendInlineStudy();if(id!=='profile'&&currentStudioView==='profile'){profilePhotos.close();stopProfileVoice();certificateGeneration++;clearCertificatePreview();}if(document.getElementById('learningToolsDialog')?.open&&learningMode==='readaloud'&&currentStudioView!==id)learningDialog.close();if(['teacherNotesPage','teacherLibraryPage','adminAllNotesPage','adminMaterialsPage','teacherProfile','teacherMessagesPage','accountingPage'].includes(id)&&(!admin||student||config.review))id='account';if(publicPage&&!publicInitializing){publicNavigate(id);return;}if(id==='dailyModerator')id='dailyBeatitudes';$('#guestLoginNotice').classList.add('hidden');if(student?.guest_trial&&['profile','extras','board','teacher','loginPage','signupPage'].includes(id)&&!(id==='teacher'&&adminLoginIntent))id='student';if(id==='purchaseHistory'){rememberNavigationChoice('profile','history');id=student?.guest_trial?'passes':'profile';}placePurchaseHistory();if(id==='extras'&&!admin)id=student?'myLessons':'account';if(['moderator','dailyModerator'].includes(id)&&(!admin||student||config.review))id='account';if(config.review&&id==='teacher')id='account';if(student&&id==='teacher'&&!adminLoginIntent)id='myLessons';if(id!=='teacher')adminLoginIntent=false;if(!student&&studentPrivateViews.has(id)&&id!=='neighborsPage'&&!(admin&&id==='studentJournalPage')){pendingStudentView=id;id='loginPage';}if((student||admin)&&['loginPage','signupPage'].includes(id))id=student?studentHomeView():'teacher';if(id==='checkout'&&!cartItem)id='passes';ensureBankOrderReceived();if(id!=='student'){slotWatchMode=false;slotWatchChoice=null;clearBookingSuccess();}if(currentStudioView!==id&&currentStudioView==='teacherMessagesPage')clearTeacherMessages();if(currentStudioView!==id&&['adminAllNotesPage','adminMaterialsPage','teacherNotesPage'].includes(currentStudioView))clearTeacherWorkspace(currentStudioView);if(id!=='profile')window.clearProfileDirectMessages?.();if(currentStudioView==='teacherProfile'&&id!=='teacherProfile'){stopTeacherProfileVoice();const backup=$('#databaseBackupPanel');backup.open=false;$('#databaseBackupForm').elements.password.value='';$('#systemStatusPanel').open=false;}if(currentStudioView==='studentJournalPage'&&id!==currentStudioView)window.studentJournal?.close();if(id!==currentStudioView)void coverStudioPage();currentStudioView=id;
 $('#adminSwitchNotice').hidden=!(id==='teacher'&&student&&!admin);window.blissfulAnalytics?.view(id,{excluded:local||admin||!!config.review||!!config.demo||!!config.test||!!window.studioStudentPreview,signed:!!student,learningTab:id==='myLessons'&&canViewMyNotes()?(options.learningTab||preferredLearningTab()):'journey'});
 const auth=id==='loginPage'||id==='signupPage';
 writeStudioRoute(id,replaceRoute,options,id==='guestTrialPage'?lookup:'');
 if(auth){mode(id==='signupPage');if(registerMode)refreshSignupStatus()}
 if(id==='guestTrialPage')setGuestTrialMode(lookup);
 if(id==='checkout')renderCheckout();
 if(id==='orderReceived')renderBankOrderReceived();
 if(id!=='account')window.studioHomePractice?.stop();
 window.studioHomeSections?.follow(id,student?'student':admin?'teacher':'guest');
 displayStudioSection(auth?'authPage':id);
 if(id==='account')void window.studioHomeTools?.show();else if(!student)window.studioHomeTools?.clear();
 if(id==='account'){$('#guestCalendarMessage').classList.add('hidden');$('#guestPassMessage').classList.add('hidden');renderHomeCalendar()}syncNav();if(id==='reviews'){syncReviewForm();loadReviews().catch(e=>setStudioNotice($('#reviewStatus'),e.message,'error'))}if(id==='extras'){if(admin){resetStudentDirectory(!options.studentOwner);if(options.studentOwner){extraOwner=options.studentOwner;setStudentDirectoryMode();}}if(student||admin)loadExtras().catch(e=>setStudioNotice($('#extraStatus'),e.message,'error'))}if(id==='dailyBeatitudes')loadDaily();if(id==='sevenBeatitudes')openCommunityFeed();if(id==='dailyModerator'&&admin)loadDailyAdmin();
 if(id==='neighborsPage')void window.studioFriends?.openPage(options.gardenBrowse===true);
 if(id==='favbreadPage')void window.studioFriends?.openPane();
 if(id==='sharedNotesPage')window.studioNoteBoards?.openPage();
 if(studentNoteViews.has(id))void loadStudentNote(options.lesson,id==='studentHomeworkPage');
 if(id==='teacherNotesPage')void loadTeacherNotesPage();
 if(id==='teacherLibraryPage')mountTeacherLibrary($('#teacherLibraryPage'),options.library);
 if(id==='accountingPage'&&admin)loadAccounting().catch(e=>$('#accountingStatus').textContent=e.message);if(id==='teacher'&&admin)refresh().catch(e=>$('#adminError').textContent=e.message);if(id==='student'){placeReservationCard('booking');selectBookingPane(options.bookingPane==='upcoming'?'upcoming':'new');if(student?.guest_trial&&student.guest_focus&&!editing){const topic=$('#lessonFocus');const match=Array.from(topic.options).some(o=>o.value===student.guest_focus);topic.value=match?student.guest_focus:'기타 (직접입력)';$('#customFocus').value=match?'':student.guest_focus;syncCustomFocus()}$('#bookingCalendarMessage').classList.add('hidden');renderBalances($('#passBalances'));renderDur();renderSlots();summary();loadHistory().catch(e=>{$('#upcomingRecords').textContent=e.message;$('#bookingEventList').textContent='예약 기록을 불러오지 못했습니다. '+e.message;$('#bookingEventPager').replaceChildren()})}if(student)loadPasses().catch(e=>{$('#passError').textContent=e.message;$('#error').textContent=e.message});if(id==='studentMaterialsPage'){selectMyLessonTab('materials');if(replaceRoute)refreshStudentMaterials();}if(id==='myLessons'){refreshGarden();void refreshLearningOverview();const tab=['journey','vocab','lessons','speaking'].includes(options.learningTab)?options.learningTab:preferredLearningTab();selectMyLessonTab(tab,!!options.focusTab);loadHistory().catch(e=>{$('#studentRecords').textContent=e.message}).then(records=>{
  if(currentStudioView==='myLessons'&&canViewMyNotes())return loadVocabulary(records);
 }).catch(e=>setStudioNotice($('#vocabStatus'),e.message,'error'))}if(id==='profile'){
 const profile=$('#profile'),tab=options.settingsTab||params?.get('tab');
 profile.querySelector('[data-profile-pane=voice]').hidden=!canUseVocabulary();
 profile.querySelector('[data-profile-pane=learning]').hidden=!studyNoticeOwner();
 profile.querySelector('[data-profile-pane=privacy]').hidden=!student||admin||!!student.guest_trial||local||!!config.review;
 renderNotificationSettings();
 const settingsTabs=[...profile.querySelectorAll('[data-profile-submenu=settings] button')];
 const explicit=tab==='personal'||settingsTabs.some(b=>b.dataset.profilePane===tab);
 selectProfilePane(explicit?tab:navigationPreferences().profile,false);
 profilePhotos.close();if(student){renderAvatar();renderProfileVoice();const f=$('#profileForm');for(const n of ['name','email','phone'])f.elements[n].value=student[n]||'';f.elements.password.value='';syncProfileEmailPassword();}renderPublicId();}
 if(id==='teacherProfile'){window.selectTeacherSettingsTab?.(options.settingsTab||new URLSearchParams(location.search).get('tab')||'profile');renderTeacherProfileVoice();loadTeacherQaPrefs();StudioTeacherIdentity.load();void window.teacherReader?.loadPolicy();}if(id==='teacherReaderPage')window.teacherReader?.open(options.resumeReader);if(id==='shadowPracticePage')void window.studioPracticeNotebook?.enter(options);if(id==='studentJournalPage')window.studentJournal?.open(options.journalPane);if(id==='passes'&&student&&!student.guest_trial&&!admin){loadStudentTools().catch(e=>$('#referralStatus').textContent=e.message);}resetPageScroll()}
