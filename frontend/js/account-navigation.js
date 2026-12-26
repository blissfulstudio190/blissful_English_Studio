// Local preview only: browser data is not a secure account database.
const teacherDigest='9e641b7866f3ad94a3f8738261fa94f7af6deb0f506aa9353750c6ace7c3f685';
async function digest(value){if(!globalThis.crypto?.subtle)throw Error('Open this preview in a modern browser, or run the shared server.');return [...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value)))].map(x=>x.toString(16).padStart(2,'0')).join('')}
function localStudents(){try{return JSON.parse(previewStore.getItem('blissful-students-preview-v1')||'[]')}catch{return []}}
function setLocalStudents(rows){previewStore.setItem('blissful-students-preview-v1',JSON.stringify(rows))}
function safeStudent(r){return {id:r.id,name:r.name,email:r.email,phone:r.phone,phone_verified:r.phone_verified||0,username:r.username||null,nickname:r.nickname||null,english_first_name:r.english_first_name||'',english_last_name:r.english_last_name||'',english_middle_initial:r.english_middle_initial||'',public_id:englishDisplayName(r.english_first_name,r.english_last_name,r.english_middle_initial)||r.public_id||r.username||null,avatar:r.avatar||null,booking_reminder:!!r.booking_reminder,renewal_reminder:!!r.renewal_reminder,email_notifications:r.email_notifications!==false&&r.email_notifications!==0,push_notifications:!!r.push_notifications,admin_change_reminder:!!r.admin_change_reminder,booking_reminder_email:notificationValue(r,'booking_reminder_email'),booking_reminder_push:notificationValue(r,'booking_reminder_push'),renewal_reminder_email:notificationValue(r,'renewal_reminder_email'),renewal_reminder_push:notificationValue(r,'renewal_reminder_push'),admin_change_reminder_email:notificationValue(r,'admin_change_reminder_email'),admin_change_reminder_push:notificationValue(r,'admin_change_reminder_push'),...Object.fromEntries(notificationKeys.map(k=>[k,notificationValue(r,k)])),watch_date:r.watch_date||'',watch_start:r.watch_start||'',watch_duration:r.watch_duration||'50'}}
function syncCustomFocus(){const custom=$('#lessonFocus').value==='기타 (직접입력)';$('#customFocusLabel').classList.toggle('hidden',!custom);$('#customFocus').disabled=!custom;$('#customFocus').required=custom;}$('#lessonFocus').onchange=syncCustomFocus;syncCustomFocus();

let certificateGeneration=0,certificateData=null,certificateOwner=null,certificateEligible=false;
function clearCertificatePreview(){
 certificateData=null;certificateOwner=null;$('#certificatePreviewBody').replaceChildren();
 if($('#certificateDialog').open)$('#certificateDialog').close();
}
function syncCertificateKind(){
 const custom=$('#certificateSubject').value==='other';
 for(const id of ['certificateStart','certificateEnd','certificateSubject','certificateAttendance'])$('#'+id).disabled=!certificateEligible;
 $('#certificateSubjectDetailLabel').classList.toggle('hidden',!custom);
 $('#certificateSubjectDetail').disabled=!custom||!certificateEligible;
 $('#certificatePreview').disabled=!certificateEligible||local||!!config.review||!student||admin||!$('#certificateStart').value||!$('#certificateEnd').value||$('#certificateStart').value>$('#certificateEnd').value||(custom&&!$('#certificateSubjectDetail').value.trim());
}
async function loadCertificates(){
 const generation=++certificateGeneration,owner=student?.id;certificateEligible=false;
 clearCertificatePreview();$('#certificateStart').value='';$('#certificateEnd').value='';$('#certificateAttendance').checked=false;$('#certificateSubject').value='english';$('#certificateSubjectDetail').value='';
 $('#certificateStatus').textContent='';syncCertificateKind();
 if(!owner||admin||student.guest_trial||local||config.review){$('#certificateStatus').textContent='정식 회원 계정에서 발급할 수 있습니다.';return;}
 try{
  const d=await api('student/certificates');
  if(generation!==certificateGeneration||student?.id!==owner||admin)return;
  const orders=d.orders||[];certificateEligible=orders.length>0;if(orders.length){const min=orders.map(r=>r.start).sort()[0],max=orders.map(r=>r.end).sort().at(-1);for(const id of ['certificateStart','certificateEnd']){const input=$('#'+id);input.min=min;input.max=max;}$('#certificateStart').value=min;$('#certificateEnd').value=d.today<max?d.today:max;}else $('#certificateStatus').textContent='발급 가능한 수강권이 없습니다.';
  syncCertificateKind();
 }catch(e){if(generation===certificateGeneration&&student?.id===owner)$('#certificateStatus').textContent=e.message;}
}
function renderCertificate(d,el){
 el.replaceChildren();el.classList.add('study-certificate');
 const include=d.include_attendance===true;
 const brand=make('div','certificate-brand');
 const logo=make('img','certificate-brand-logo');
 logo.alt='';logo.src='/blissful-footer-wordmark.png';logo.decoding='async';
 logo.addEventListener('error',()=>{logo.hidden=true;},{once:true});
 brand.append(logo,make('div','certificate-brand-name','Blissful English Studio'));
 el.append(brand,make('h1','',include?'수강 및 출석확인증':'수강확인증'),make('p','certificate-english',include?'Certificate of Enrollment and Attendance':'Certificate of Enrollment'));
 if(window.studioSampleSession)el.append(make('strong','receipt-notice','샘플 · 증빙 사용 불가'));
 const rows=[['성명',d.name],['수강과목',d.course]];
 if(d.subject_detail)rows.push(['세부 과목 (본인 지정)',d.subject_detail]);
 rows.push(['수강기간',d.start+' ~ '+d.end]);if(!d.period)rows.push(['등록 수강 횟수',d.duration+'분 × '+d.quantity+'회']);
 const enrollment=make('section','certificate-enrollment');
 enrollment.append(make('h2','certificate-section-title','수강 정보'));
 for(const [label,value] of rows){const row=make('div','receipt-line');row.append(make('span','',label),make('b','',String(value)));enrollment.append(row);}
 el.append(enrollment);
 if(include){
  const attendance=make('section','certificate-attendance');
  attendance.append(make('h2','certificate-section-title','출석 정보'));
  const stats=make('div','certificate-stats');
  for(const [label,value] of [['출석 횟수',d.attended+'회'],['결석 횟수',d.absent+'회'],['출석률',d.rate==null?'산정 전':d.rate+'%']]){
   const stat=make('div','certificate-stat');stat.append(make('span','',label),make('b','',value));stats.append(stat);
  }
  const total=make('div','certificate-total');
  total.append(make('span','','총 수강시간'),make('b','',d.minutes+'분'+(d.minutes>=60?' ('+Math.floor(d.minutes/60)+'시간'+(d.minutes%60?' '+d.minutes%60+'분':'')+')':'')));
  attendance.append(stats,total);el.append(attendance);
 }
 if(include&&d.scheduled>0){
  el.append(make('p','certificate-statement','위 사람의 수강 등록 및 출석 기록을 확인합니다.'));
  el.append(make('p','receipt-notice','출석률 = 출석 횟수 ÷ (출석 횟수 + 결석 횟수) × 100. 종료된 예약 기준이며 취소·예정 수업은 제외됩니다.'));
  if(d.split)el.append(make('p','receipt-notice','여러 수강권을 나누어 사용한 수업은 각 해당 확인증에 집계될 수 있습니다. 확인증 간 횟수·시간을 합산할 때 중복에 유의해 주세요.'));
 }else if(include) el.append(make('p','certificate-statement','위 사람이 상기 강좌에 등록하였음을 확인합니다. 발급일 현재 해당 수강권으로 종료된 수업 기록이 없어 출석률은 산정하지 않습니다.'));
 else el.append(make('p','certificate-statement','위 사람이 상기 강좌에 등록하였음을 확인합니다. 본 서류는 출석 여부를 증명하지 않습니다.'));
 el.append(make('p','certificate-issued','발급일: '+d.issued));
 const issuer=(d.issuer||[]).filter(item=>['상호명','사업자등록번호','사업장 주소'].includes(item.label));
 const studio=issuer.find(item=>item.label==='상호명')?.value||'Blissful English Studio';
 const signature=make('div','certificate-signature');
 signature.append(make('span','certificate-signature-label','발급 기관 · Issuer'),make('b','certificate-instructor',studio));
 el.append(signature);
 const footer=issuer.map(item=>item.label==='상호명'?item.value:item.label+' '+item.value);
 footer.push('Blissful English Studio 시스템에서 발급한 서류입니다.');
 el.append(make('p','certificate-footer-line',footer.join(' · ')));
}
$('#certificateStart').onchange=$('#certificateEnd').onchange=$('#certificateAttendance').onchange=$('#certificateSubject').onchange=$('#certificateSubjectDetail').oninput=()=>{certificateGeneration++;clearCertificatePreview();syncCertificateKind();};
$('#certificatePreview').onclick=async()=>{
 if(!student||admin||local||config.review)return;
 const owner=student.id,generation=++certificateGeneration,btn=$('#certificatePreview');
 const subject=$('#certificateSubject').value;
 const params=new URLSearchParams({start:$('#certificateStart').value,end:$('#certificateEnd').value,attendance:$('#certificateAttendance').checked?'1':'0',subject});
 if(subject==='other')params.set('subject_detail',$('#certificateSubjectDetail').value.trim());
 clearCertificatePreview();btn.disabled=true;$('#certificateStatus').textContent='';
 try{
  const d=await api('student/certificates?'+params.toString());
  if(generation!==certificateGeneration||student?.id!==owner||admin||$('#profile').dataset.activePane!=='certificates'||currentStudioView!=='profile')return;
  certificateData=d;certificateOwner=owner;$('#certificateDialogTitle').textContent=d.include_attendance?'수강 및 출석확인증':'수강확인증';renderCertificate(d,$('#certificatePreviewBody'));$('#certificateDialog').showModal();
 }catch(e){if(generation===certificateGeneration&&student?.id===owner)$('#certificateStatus').textContent=e.message;}
 finally{if(generation===certificateGeneration)syncCertificateKind();}
};
$('#certificateClose').onclick=clearCertificatePreview;
$('#certificateDialog').addEventListener('close',()=>{certificateData=null;certificateOwner=null;$('#certificatePreviewBody').replaceChildren();});
$('#certificatePrint').onclick=async()=>{
 if(window.studioSampleSession)return studioToast('샘플 확인증은 인쇄하거나 제출할 수 없어요.');
 if(!certificateData||!student||student.id!==certificateOwner||admin)return;
 const data=certificateData,owner=certificateOwner,btn=$('#certificatePrint'),el=$('#printReceipt');
 if(btn.disabled)return;
 btn.disabled=true;
 try{
  renderCertificate(data,el);
  const logo=el.querySelector('.certificate-brand-logo');
  if(logo){try{await logo.decode();}catch(e){logo.hidden=true;}}
  if(certificateData!==data||!student||student.id!==owner||admin||!$('#certificateDialog').open)return;
  $('#certificateDialog').close();
  document.body.classList.add('printing-receipt');
  window.print();
 }finally{btn.disabled=false;document.body.classList.remove('printing-receipt');el.replaceChildren();el.classList.remove('study-certificate');}
};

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
 const settingsTab=tabs.find(b=>b.dataset.profilePane===pane);
 if(!settingsTab&&!['history','certificates','messages','reservations','bookingHistory'].includes(pane))return;
 if(settingsTab?.hidden)pane='personal';
 // Keep a direct URL for Settings tabs. Never put student data in the address.
 const url=new URL(location.href);
 if(!window.studioStudentPreview&&url.searchParams.get('page')==='profile'){
  if(settingsTab)url.searchParams.set('tab',pane);else url.searchParams.delete('tab');
  if(location.href!==url.href)history.replaceState(history.state,'',url.href);
 }
 const previous=profile.dataset.activePane;
 rememberNavigationChoice('profile',pane);
 profile.dataset.activePane=pane;
 closeProfileMenu();
 placeReservationCard(pane==='reservations'?'profile':'booking');
 const group=['reservations','bookingHistory'].includes(pane)?'reservations':settingsTab?'settings':pane;
 for(const button of profile.querySelectorAll('[data-profile-pane]')){
  const selected=button.dataset.profileGroup?button.dataset.profileGroup===group:button.dataset.profilePane===pane;
  button.setAttribute('aria-pressed',String(selected));
 }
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
  syncProfileEmailPassword();studentSocial.profile();
 }
 if(previous==='voice'&&pane!=='voice')stopProfileVoice();
 if(pane==='learning')renderStudyNoticeSettings($('#profileStudyNoticeSettings'));
 if(previous==='messages'&&pane!=='messages')window.clearProfileDirectMessages?.();
 if(pane==='messages'&&student&&!admin&&!student.guest_trial)window.loadProfileDirectMessages?.();
 if(refreshHistory&&pane==='history'&&student&&!admin)loadPasses().catch(e=>{$('#passOrders').textContent=e.message});
}

// The same destinations stay mounted across desktop and compact layouts.
function bindStudentMenu(toggle){
 const more=document.getElementById(toggle.getAttribute('aria-controls')),root=toggle.parentElement;
 const expanded=()=>toggle.getAttribute('aria-expanded')==='true';
 const items=()=>Array.from(more.querySelectorAll('button:not(.hidden,[hidden],:disabled)'));
 function close(returnFocus=false){
  if(!expanded())return;
  toggle.setAttribute('aria-expanded','false');
  if(returnFocus)toggle.focus({preventScroll:true});
 }
 function dismiss(event){
  if(!toggle.contains(event.target)&&!more.contains(event.target))close();
 }
 toggle.addEventListener('click',()=>toggle.setAttribute('aria-expanded',String(!expanded())));
 toggle.addEventListener('keydown',event=>{
  if(event.key!=='ArrowDown'&&!(expanded()&&event.key==='Tab'&&!event.shiftKey))return;
  event.preventDefault();
  toggle.setAttribute('aria-expanded','true');
  items()[0]?.focus();
 });
 more.addEventListener('click',event=>{
  if(event.target.closest('button'))close(more.contains(document.activeElement));
 },true);
 more.addEventListener('keydown',event=>{
  if(!expanded())return;
  const list=items(),i=list.indexOf(event.target);
  if(event.key==='Tab'){
   const next=event.shiftKey?(list[i-1]||toggle):list[i+1];
   if(next){event.preventDefault();next.focus()}
   return;
  }
  if(!['ArrowDown','ArrowUp','Home','End'].includes(event.key))return;
  event.preventDefault();event.stopPropagation();
  const next=event.key==='Home'?0:event.key==='End'?list.length-1:i+(event.key==='ArrowDown'?1:-1);
  list[(next+list.length)%list.length]?.focus();
 });
 document.addEventListener('pointerdown',dismiss);
 document.addEventListener('focusin',dismiss);
 document.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&expanded()){event.preventDefault();close(true)}
 });
 // A breakpoint can hide the focused control before the resize event.
 root.addEventListener('focusout',event=>{
  if(event.relatedTarget||event.target.getClientRects().length||!root.getClientRects().length)return;
  if(event.target===toggle){
   const destination=more.querySelector('[aria-pressed=true],[aria-selected=true]')||items()[0];
   destination?.focus({preventScroll:true});
  }else if(more.contains(event.target))toggle.focus({preventScroll:true});
 });
 window.addEventListener('resize',()=>{if(!toggle.getClientRects().length)close()});
 return close;
}
const closeProfileMenu=bindStudentMenu($('#profileMenuToggle'));
if($('#learningMenuToggle'))bindStudentMenu($('#learningMenuToggle'));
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
 e.preventDefault();if(!student)return;const f=e.target,password=f.elements.password.value,withdraw_reason=f.elements.withdraw_reason.value||'prefer_not',withdraw_detail='',retain_name_v1=f.elements.retain_name_v1.checked,btn=$('#withdrawSubmit'),errBox=$('#withdrawError');if(btn.disabled)return;errBox.textContent='';if(!f.elements.confirm.checked){errBox.textContent='Please confirm account closure. / 탈퇴에 동의해 주세요.';return;}btn.disabled=true;
 try{
  if(window.studioSampleSession){
   f.reset();btn.disabled=false;
   errBox.textContent='탈퇴 절차를 체험했어요. 샘플 계정은 그대로 유지됩니다.';
   return;
  }
  if(local){const id=student.id,rows=localStudents(),r=rows.find(x=>x.id===id);if(!r||r.hash!==await digest(r.salt+':'+password))throw Error('현재 비밀번호가 올바르지 않습니다.');const orders=allOrders(),bookings=load();const isDemoOrder=o=>o.student_id===id&&o.status==='demo'&&!o.paymentKey;const isDemoBooking=b=>b.student_id===id&&b.status==='demo'&&!b.paymentKey&&(!b.pass_order||orders.some(o=>o.id===b.pass_order&&isDemoOrder(o)));const upcoming=b=>seoulLessonMillis(b.date,b.end)>Date.now();if(orders.some(x=>x.student_id===id&&['pending','processing','review'].includes(x.status))||bookings.some(x=>x.student_id===id&&['pending','processing','review'].includes(x.status)))throw Error('A payment is pending or under review. Contact the studio first.');if(bookings.some(x=>x.student_id===id&&isConfirmedLesson(x)&&upcoming(x)&&!isDemoBooking(x)))throw Error('예정된 수업을 먼저 정리해 주세요.');if(orders.some(x=>x.student_id===id&&['paid','demo'].includes(x.status)&&x.remaining>0&&!isDemoOrder(x)))throw Error('남은 수강권을 먼저 정리해 주세요.');saveOrders(orders.map(o=>isDemoOrder(o)?{...o,remaining:0}:o));save(bookings.map(x=>x.student_id===id?{...x,status:isDemoBooking(x)&&upcoming(x)?'cancelled':x.status,name:'Former student',email:'',phone:'',focus:'',reason:''}:x));saveComments(localComments().filter(x=>x.student_id!==id));extraSave(extraRows().filter(x=>x.owner!==id&&x.referrer!==id));StudioWithdrawals.saveLocal([...StudioWithdrawals.readLocal(),{id:crypto.randomUUID(),name:retain_name_v1?r.name:null,name_consent_at:retain_name_v1?Date.now()/1000:null,withdrawn_at:Date.now()/1000,reason:withdraw_reason}]);setLocalStudents(rows.filter(x=>x.id!==id));}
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
 // The workspace rail, or its dropdown, already lists these. syncNav restores them on
 // Reader, Community and other pages that do not show the workspace menu.
 if(document.body.classList.contains('teacher-compact-workspace')){
  for(const id of ['extraNav','adminCalendarNav','accountingNav','teacherMessagesNav','teacherReaderNav','teacherProfileNav'])$('#'+id).classList.add('hidden');
 }
 for(const nav of document.querySelectorAll('.admin-community-tabs'))nav.hidden=!teacher;
 window.StudioCompactNavigation?.sync(currentStudioView);
 // Teacher menus are in English. Members and visitors keep the labels in the markup.
 for(const [selector,english] of [['#aboutNav','About'],['#headerCommunity>summary','Community'],['#reviewNav','Reviews']]){
  const label=$(selector+' .header-menu-label');
  label.dataset.memberLabel??=label.textContent;
  label.textContent=teacher?english:label.dataset.memberLabel;
 }
 if(teacher)$('#headerCommunity>summary').setAttribute('aria-label','Community');
}
document.querySelectorAll('[data-admin-community]').forEach(b=>b.addEventListener('click',()=>{if(admin&&!student&&!config.review)view(b.dataset.adminCommunity)}));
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
 for(const [id,visible] of [['studentNav',member],['bookNav',member&&!guestTrial],['profileNav',member&&!guestTrial],['guestAccessCard',!signed],['guestIntro',!signed]]){
  const el=$('#'+id);if(el){el.hidden=!visible;el.classList.toggle('hidden',!visible);}
 }
}
function syncLearningPageTitle(){
 const learningTitle=$('#historyGreetingText');
 if(learningTitle)learningTitle.textContent='나의 학습';
}
let referralViewOwner=null;function syncNav(){navigationPreferences();syncSessionActions();window.studioSevenBeatitudes?.sync?.();if(!student||admin||student.id!==certificateOwner)clearCertificatePreview();document.body.classList.toggle('studio-member-nav',!!student&&!admin);document.body.classList.toggle('studio-visitor-nav',!student&&!admin);if(activeStudentNote&&(!canViewMyNotes()||activeStudentNote.owner!==student.id))clearStudentNote();for(const id of ['boardSearch','dailySearch']){const visible=!!student&&!admin&&!student.guest_trial&&!config.review;const label=$('#'+id+'ActivityLabel'),sel=$('#'+id+'Activity');label.hidden=!visible;if(!visible||sel.dataset.owner!==student?.id)sel.value='all';sel.dataset.owner=student?.id||'';}const referralOwner=student&&!student.guest_trial&&!admin?student.id:null;$('#profileReferralCard').classList.toggle('hidden',referralOwner===null);if(referralViewOwner!==referralOwner){referralViewOwner=referralOwner;$('#refCode').textContent='';$('#referralEntries').replaceChildren();$('#referralStatus').textContent='';$('#referralForm').reset();}document.body.classList.toggle('teacher-workspace',!!admin);if(typeof syncTeacherWorkspaceNav==='function')syncTeacherWorkspaceNav();let signed=!!student||admin;for(const b of document.querySelectorAll('[data-calendar-subscribe]'))b.hidden=!student||admin||student.guest_trial||local||config.review;if(!student||admin||calendarSubscriptionOwner&&calendarSubscriptionOwner!==student.id)clearCalendarSubscription();$('#dailyFooterCta').hidden=signed;$('#aboutTrialStart').classList.toggle('hidden',signed);$('#aboutStart').textContent=student?'수강권 충전':'회원가입';$('#aboutStart').toggleAttribute('data-web-purchase',!!student);$('#aboutNav').classList.remove('hidden');$('#aboutNav').hidden=false;$('#extraNav').classList.toggle('hidden',!admin);$('#extraNav .header-menu-label').textContent='Student management';const nameAdmin=document.querySelector('.business-name-admin');if(nameAdmin){nameAdmin.disabled=!!admin||!!config.review||!!publicPage?.review;if(nameAdmin.disabled)nameAdmin.removeAttribute('aria-label');else nameAdmin.setAttribute('aria-label',nameAdmin.textContent+' · 관리자 로그인');}$('#adminCalendarNav').classList.toggle('hidden',!admin);$('#accountingNav').classList.toggle('hidden',!admin||!!student||!!config.review);$('#accountingNav').hidden=!admin||!!student||!!config.review;for(const k of ['adminModeratorNav','adminDailyModeratorNav']){$('#'+k).classList.add('hidden');$('#'+k).hidden=true;}$('#studentNav').classList.toggle('hidden',!student||!!admin);$('#studentNav').hidden=!student||!!admin;$('#studentNav .header-menu-label').textContent='나의 학습';for(let key of ['bookNav','profileNav']){const navButton=$('#'+key);navButton.classList.toggle('hidden',!student);navButton.hidden=!student;}$('#profileNav .header-menu-label').textContent='내 정보';$('#passNav').classList.toggle('hidden',admin);$('#passNav').classList.remove('login-needed');$('#passNav .header-menu-label').textContent=student?'수강권 충전':'예약 가능 시간';if(student&&isStudioNativeApp())$('#passNav .header-menu-label').textContent='수강권';$('#guestIntro').classList.toggle('hidden',signed);$('#guestAccessCard').classList.toggle('hidden',signed);syncLearningPageTitle();$('#guestTrialOpen').classList.toggle('hidden',signed);for(const k of ['profileNav','reviewNav']){const el=$('#'+k);if(!el)continue;const hide=k==='profileNav'?(!student||!!student.guest_trial):false;el.classList.toggle('hidden',hide);el.hidden=hide;}if(student?.guest_trial){$('#passNav .header-menu-label').textContent='체험 수강권';$('#studentNav .header-menu-label').textContent='예약 내역';$('#bookNav').classList.toggle('hidden',!hasBookableTrial());$('#bookNav').hidden=!hasBookableTrial();}for(const sync of [syncLearningNav,syncTrialAvailability,syncMobileNav,syncInlineEditors,syncQuestionNav,syncAdminNavigation]){try{sync()}catch(e){console.error('Optional navigation update failed',e)}}if(!qaIdentity()&&$('#directDialog').open)$('#directDialog').close();window.StudioNativeBridge?.sync();}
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
function writeStudioRoute(id,replaceRoute,options,fromLearning,lookup){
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
 if(fromLearning)query.set('blessing','learning');else query.delete('blessing');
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
 $('#headerCommunity').open=false;if(currentStudioView==='extras'&&id!=='extras')detachNoteDraft($('#noteForm'));if(currentStudioView==='profile'&&id!=='profile')clearCalendarSubscription();if(!sessionReady){sessionStatus('로그인 상태를 확인하고 있습니다.');if(!local&&['loginPage','signupPage'].includes(id)){const u=new URL('/',location.origin);u.searchParams.set('page',studioRoutes[id]);if(location.pathname!==u.pathname||location.search!==u.search)location.assign(u.href);}return}if(currentStudioView==='teacherReaderPage'&&id!==currentStudioView)window.teacherReader?.stop();if(id==='teacherReaderPage'&&!qaIdentity())id=student?'myLessons':'account';if(id==='studentMaterialsPage'&&student&&(student.guest_trial||config.review))id='myLessons';if(['neighborsPage','sharedNotesPage'].includes(id)&&(config.review||local))id=student?'myLessons':'account';if(id==='studentJournalPage'&&((!admin&&!student)||student?.guest_trial||config.review||local))id=student?'myLessons':'account';if(currentStudioView==='studentMaterialsPage'&&id!==currentStudioView)clearStudentMaterials(qaIdentity()===studentMaterialListOwner);if(typeof inlineStudyPanels!=='undefined'&&currentStudioView!==id)suspendInlineStudy();if(id!=='profile'&&currentStudioView==='profile'){profilePhotos.close();stopProfileVoice();certificateGeneration++;clearCertificatePreview();}if(document.getElementById('learningToolsDialog')?.open&&learningMode==='readaloud'&&currentStudioView!==id)learningDialog.close();if(['teacherNotesPage','teacherLibraryPage','adminAllNotesPage','adminMaterialsPage','teacherProfile','teacherMessagesPage','accountingPage'].includes(id)&&(!admin||student||config.review))id='account';if(publicPage&&!publicInitializing){publicNavigate(id);return;}if(id==='dailyModerator')id='dailyBeatitudes';$('#guestLoginNotice').classList.add('hidden');if(student?.guest_trial&&['profile','extras','board','teacher','loginPage','signupPage'].includes(id)&&!(id==='teacher'&&adminLoginIntent))id='student';if(id==='purchaseHistory'){rememberNavigationChoice('profile','history');id=student?.guest_trial?'passes':'profile';}placePurchaseHistory();if(id==='extras'&&!admin)id=student?'myLessons':'account';if(['moderator','dailyModerator'].includes(id)&&(!admin||student||config.review))id='account';if(config.review&&id==='teacher')id='account';if(student&&id==='teacher'&&!adminLoginIntent)id='myLessons';if(id!=='teacher')adminLoginIntent=false;if(!student&&studentPrivateViews.has(id)&&id!=='neighborsPage'&&!(admin&&id==='studentJournalPage')){pendingStudentView=id;id='loginPage';}if((student||admin)&&['loginPage','signupPage'].includes(id))id=student?studentHomeView():'teacher';if(id==='checkout'&&!cartItem)id='passes';ensureBankOrderReceived();if(id!=='student'){slotWatchMode=false;slotWatchChoice=null;clearBookingSuccess();}if(currentStudioView!==id&&currentStudioView==='teacherMessagesPage')clearTeacherMessages();if(currentStudioView!==id&&['adminAllNotesPage','adminMaterialsPage','teacherNotesPage'].includes(currentStudioView))clearTeacherWorkspace(currentStudioView);if(id!=='profile')window.clearProfileDirectMessages?.();if(currentStudioView==='teacherProfile'&&id!=='teacherProfile'){stopTeacherProfileVoice();const backup=$('#databaseBackupPanel');backup.open=false;$('#databaseBackupForm').elements.password.value='';$('#systemStatusPanel').open=false;}if(currentStudioView==='studentJournalPage'&&id!==currentStudioView)window.studentJournal?.close();currentStudioView=id;
 const fromLearning=id==='sevenBeatitudes'&&(options.blessingFromLearning===true||params?.get('blessing')==='learning');
 window.studioSevenBeatitudes?.setLearningContext?.(fromLearning);
 $('#adminSwitchNotice').hidden=!(id==='teacher'&&student&&!admin);window.blissfulAnalytics?.view(id,{excluded:local||admin||!!config.review||!!config.demo||!!config.test||!!window.studioStudentPreview,signed:!!student,learningTab:id==='myLessons'&&canViewMyNotes()?(options.learningTab||preferredLearningTab()):'journey'});
 const auth=id==='loginPage'||id==='signupPage';
 writeStudioRoute(id,replaceRoute,options,fromLearning,id==='guestTrialPage'?lookup:'');
 if(auth){mode(id==='signupPage');if(registerMode)refreshSignupStatus()}
 if(id==='guestTrialPage')setGuestTrialMode(lookup);
 if(id==='checkout')renderCheckout();
 if(id==='orderReceived')renderBankOrderReceived();
 displayStudioSection(auth?'authPage':id);
 if(id==='account'){$('#guestCalendarMessage').classList.add('hidden');$('#guestPassMessage').classList.add('hidden');renderHomeCalendar()}syncNav();if(id==='reviews'){syncReviewForm();loadReviews().catch(e=>setStudioNotice($('#reviewStatus'),e.message,'error'))}if(id==='extras'){if(admin){resetStudentDirectory(!options.studentOwner);if(options.studentOwner){extraOwner=options.studentOwner;setStudentDirectoryMode();}}if(student||admin)loadExtras().catch(e=>setStudioNotice($('#extraStatus'),e.message,'error'))}if(id==='dailyBeatitudes')loadDaily();if(id==='sevenBeatitudes')openCommunityFeed();if(id==='dailyModerator'&&admin)loadDailyAdmin();
 if(id==='neighborsPage')void window.studioFriends?.openPage();
 if(id==='sharedNotesPage')window.studioNoteBoards?.openPage();
 if(studentNoteViews.has(id))void loadStudentNote(options.lesson,id==='studentHomeworkPage');
 if(id==='teacherNotesPage')void loadTeacherNotesPage();
 if(id==='teacherLibraryPage')mountTeacherLibrary($('#teacherLibraryPage'),options.library);
 if(id==='accountingPage'&&admin)loadAccounting().catch(e=>$('#accountingStatus').textContent=e.message);if(id==='teacher'&&admin)refresh().catch(e=>$('#adminError').textContent=e.message);if(id==='student'){placeReservationCard('booking');selectBookingPane(options.bookingPane==='upcoming'?'upcoming':'new');if(student?.guest_trial&&student.guest_focus&&!editing){const topic=$('#lessonFocus');const match=Array.from(topic.options).some(o=>o.value===student.guest_focus);topic.value=match?student.guest_focus:'기타 (직접입력)';$('#customFocus').value=match?'':student.guest_focus;syncCustomFocus()}$('#bookingCalendarMessage').classList.add('hidden');renderBalances($('#passBalances'));renderDur();renderSlots();summary();loadHistory().catch(e=>{$('#upcomingRecords').textContent=e.message;$('#bookingEventList').textContent='예약 기록을 불러오지 못했습니다. '+e.message;$('#bookingEventPager').replaceChildren()})}if(student)loadPasses().catch(e=>{$('#passError').textContent=e.message;$('#error').textContent=e.message});if(id==='studentMaterialsPage'){selectMyLessonTab('materials');if(replaceRoute)refreshStudentMaterials();}if(id==='myLessons'){refreshGarden();void refreshLearningOverview();const tab=['journey','vocab','lessons','speaking'].includes(options.learningTab)?options.learningTab:preferredLearningTab();selectMyLessonTab(tab,!!options.focusTab);loadHistory().catch(e=>$('#studentRecords').textContent=e.message).then(()=>{if(currentStudioView==='myLessons'&&canViewMyNotes())return loadVocabulary()}).catch(e=>setStudioNotice($('#vocabStatus'),e.message,'error'))}if(id==='profile'){
 const profile=$('#profile'),tab=options.settingsTab||params?.get('tab');
 profile.querySelector('[data-profile-pane=voice]').hidden=!canUseVocabulary();
 profile.querySelector('[data-profile-pane=learning]').hidden=!studyNoticeOwner();
 renderNotificationSettings();
 const explicit=[...profile.querySelectorAll('[data-profile-submenu=settings] button')].find(b=>b.dataset.profilePane===tab);
 selectProfilePane(explicit?.dataset.profilePane||navigationPreferences().profile,false);
 profilePhotos.close();if(student){renderAvatar();renderProfileVoice();const f=$('#profileForm');for(const n of ['name','email','phone'])f.elements[n].value=student[n]||'';f.elements.password.value='';syncProfileEmailPassword();}renderPublicId();}
 if(id==='teacherProfile'){window.selectTeacherSettingsTab?.(options.settingsTab||new URLSearchParams(location.search).get('tab')||'profile');renderTeacherProfileVoice();loadTeacherQaPrefs();StudioTeacherIdentity.load();void window.teacherReader?.loadPolicy();}if(id==='teacherReaderPage'){window.teacherReader?.open();if(options.resumeReader)void window.teacherReader?.resumeLatest();}if(id==='studentJournalPage')window.studentJournal?.open(options.journalPane);if(id==='passes'&&student&&!student.guest_trial&&!admin){loadStudentTools().catch(e=>$('#referralStatus').textContent=e.message);}resetPageScroll()}
// Localize native required-field prompts on the student account form.
$('#studentForm').addEventListener('invalid', event => {
 const field=event.target;
 if(field.validity.valueMissing) field.setCustomValidity('이 항목을 입력해 주세요.');
}, true);
for(const eventName of ['input','change','reset']) $('#studentForm').addEventListener(eventName,event=>{
 if(eventName==='reset'){for(const field of event.currentTarget.elements) if(field.setCustomValidity) field.setCustomValidity('');}
 else if(event.target.setCustomValidity) event.target.setCustomValidity('');
});
let signupVerifiedEmail='',signupWaitingEmail='',signupBusy=false,studentSubmitting=false,signupUsernameBusy=false,signupUsernameEpoch=0,signupLinkBusy=false,signupStatusEpoch=0,signupEmailEdited=false;
function englishDisplayName(first,last,middle=''){first=String(first||'').trim();last=String(last||'').trim();return first&&last?[first,String(middle||'').trim().toUpperCase(),Array.from(last)[0].toUpperCase()].filter(Boolean).join(' '):''}
function localMiddleInitial(first,last,value,owner=null,previous=''){const base=englishDisplayName(first,last).toLowerCase(),others=localStudents().filter(r=>r.id!==owner),occupied=new Set(others.map(r=>englishDisplayName(r.english_first_name,r.english_last_name,r.english_middle_initial).toLowerCase()));if(!previous&&!occupied.has(base)&&!others.some(r=>englishDisplayName(r.english_first_name,r.english_last_name).toLowerCase()===base))return '';const middle=String(value||'').trim().toUpperCase();let message='';if(!/^[A-Z]{1,5}$/.test(middle))message='같은 댓글 표시 이름이 있습니다. 한글 이름의 영문 이니셜을 입력해 주세요. 예: HJ';else if(occupied.has(englishDisplayName(first,last,middle).toLowerCase()))message='같은 이니셜까지 사용 중입니다. 한글 성을 포함한 이니셜을 입력해 보시거나 고객센터에 문의해 주세요.';if(message){const e=Error(message);e.response={field:'english_middle_initial'};throw e}return middle}
function validateEnglishName(value){const name=String(value||'').normalize('NFC').trim().replace(/\s+/g,' ');if(!name||Array.from(name).length>50||!name.split(/[ '’\-]/).every(part=>part&&Array.from(part).every(ch=>/\p{Script=Latin}/u.test(ch)&&/\p{L}/u.test(ch))))throw Error('영문 이름은 영문자, 공백, 하이픈 또는 아포스트로피로 입력해 주세요.');return name}
function setSignupMiddleVisible(visible){const input=$('#signupEnglishMiddle');$('#signupMiddleField').classList.toggle('hidden',!visible);input.disabled=!visible;input.required=visible;if(!visible)input.value='';}
function clearSignupUsernameCheck(){const name=englishDisplayName($('#signupEnglishFirst').value,$('#signupEnglishLast').value,$('#signupEnglishMiddle').disabled?'':$('#signupEnglishMiddle').value);$('#signupEnglishPreview').textContent=name?'댓글 표시 이름: '+name:'댓글에는 영문 이름과 성의 첫 글자만 표시됩니다. 예: Alex P'}
for(const id of ['signupEnglishFirst','signupEnglishLast'])$('#'+id).addEventListener('input',()=>{setSignupMiddleVisible(false);clearSignupUsernameCheck()});
$('#signupEnglishMiddle').addEventListener('input',e=>{e.target.value=e.target.value.toUpperCase();clearSignupUsernameCheck()});
function signupPhoneRequired(){return config.signupPhoneVerificationRequired===true}
let signupPhoneSent=null,signupPhoneConfirmed=null,signupExistingCodeOpen=false;
function signupPhoneIdentity(){let f=$('#studentForm').elements;return {phone:smsPhoneKey(f.phone.value),email:f.email.value.trim().toLowerCase()}}
function signupPhoneMatches(state){const current=signupPhoneIdentity();return !!state&&state.phone===current.phone&&state.expires>Date.now()&&state.version===config.policyVersion}
function restoreSignupPhone(proof){if(!proof||proof.version!==config.policyVersion||!Number.isFinite(proof.expires_in)||proof.expires_in<=0||!signupPhoneRequired())return;const f=$('#studentForm').elements,phone=smsPhoneKey(proof.phone);if(!/^010[0-9]{8}$/.test(phone)||f.phone.value&&signupPhoneIdentity().phone!==phone)return;if(!f.phone.value)f.phone.value=phone;signupPhoneSent=signupPhoneConfirmed={phone,version:proof.version,expires:Date.now()+1000*proof.expires_in};renderSignupPhone()}
function signupPhoneIsConfirmed(){return signupPhoneMatches(signupPhoneConfirmed)&&$('#studentForm').elements.consent.checked}
function resetSignupPhone(){signupPhoneSent=null;signupPhoneConfirmed=null;$('#signupPhoneCode').value='';$('#signupPhoneStatus').textContent='';}
function renderSignupPhone(){const enabled=registerMode&&signupPhoneRequired()&&!config.review,done=enabled&&signupPhoneIsConfirmed(),sent=enabled&&signupPhoneMatches(signupPhoneSent);$('#signupPhoneSend').classList.toggle('hidden',!enabled||done);$('#signupPhoneDone').classList.toggle('hidden',!done);$('#signupPhoneTools').classList.toggle('hidden',!enabled||done);$('#signupPhoneCodeTools').classList.toggle('hidden',!sent||done);$('#signupPhoneCode').readOnly=done;$('#signupPhoneCode').required=false;$('#signupPhoneCode').disabled=!enabled;$('#signupPhoneSend').textContent=sent?'재발송':'인증하기';if(enabled&&!sent&&signupPhoneSent){resetSignupPhone();$('#signupPhoneStatus').textContent='인증 유효시간이 지났습니다. 다시 인증해 주세요.';}}
$('#signupExistingCode').onclick=()=>{signupExistingCodeOpen=true;syncSignupForm();$('#signupEmailCode').focus()};
function setStudentPasswordVisible(button,visible){const input=document.getElementById(button.dataset.passwordTarget);input.type=visible?'text':'password';button.setAttribute('aria-pressed',String(visible));button.setAttribute('aria-label',visible?'비밀번호 숨기기':'비밀번호 표시');}
for(const button of document.querySelectorAll('#studentForm .password-eye,#loginForm .password-eye,#databaseBackupForm .password-eye'))button.addEventListener('click',()=>setStudentPasswordVisible(button,button.getAttribute('aria-pressed')!=='true'));
for(const id of ['loginForm','databaseBackupForm']){const form=document.getElementById(id);if(!form)continue;const hide=()=>{for(const button of form.querySelectorAll('.password-eye'))setStudentPasswordVisible(button,false)};form.addEventListener('submit',hide,true);form.addEventListener('reset',hide);if(id==='databaseBackupForm')document.getElementById('databaseBackupPanel')?.addEventListener('toggle',()=>{if(!document.getElementById('databaseBackupPanel').open)hide()});}
$('#studentForm').addEventListener('reset',()=>{for(const button of document.querySelectorAll('#studentForm .password-eye'))setStudentPasswordVisible(button,false);});
function syncSignupForm(){
const socialSignup=studentSocial.passwordless();
let f=$('#studentForm'),ready=registerMode&&!!signupVerifiedEmail&&f.elements.email.value.trim().toLowerCase()===signupVerifiedEmail,details=registerMode,phoneCheck=details&&signupPhoneRequired()&&!config.review;$('#signupEmailTools').classList.toggle('hidden',!registerMode);$('#signupSend').classList.toggle('hidden',!registerMode||ready);$('#signupEmailDone').classList.toggle('hidden',!ready);$('#signupSend').disabled=!sessionReady||signupBusy||signupLinkBusy||studentSubmitting||!!config.review;let waiting=!!signupWaitingEmail&&f.elements.email.value.trim().toLowerCase()===signupWaitingEmail;$('#signupCodeTools').classList.toggle('hidden',!registerMode||ready||!!config.review||local||(!waiting&&!signupExistingCodeOpen));$('#signupExistingCode').classList.toggle('hidden',!registerMode||ready||!!config.review||local||waiting||signupExistingCodeOpen);$('#signupContinue').disabled=ready||signupBusy||signupLinkBusy||studentSubmitting;$('#signupEmailCode').disabled=ready||signupBusy||signupLinkBusy||studentSubmitting;$('#signupSend').textContent=signupBusy?'발송 중…':waiting?'재발송':'인증하기';$('#signupHint').textContent=ready?'':signupLinkBusy?'이메일 인증을 확인하는 중입니다.':waiting?'인증메일의 6자리 인증번호를 입력하거나 이메일에 포함된 링크를 클릭해 주세요. 인증번호와 링크는 30분 동안 유효합니다. 인증메일은 60초 후부터 다시 보낼 수 있습니다.':local?'Preview only: no real email will be sent.':'';
if(socialSignup){
 f.elements.email.readOnly=true;
 f.elements.password.required=false;
 f.elements.password.value='';
}else{
 f.elements.email.readOnly=signupBusy||signupLinkBusy||studentSubmitting;
 f.elements.password.required=true;
}
for(let id of ['newEnglishNames','newName','newPhone','newBirthDate','registerConsent'])$('#'+id).classList.toggle('hidden',!details);$('#passwordHint').classList.toggle('hidden',!details||socialSignup);
$('#signupPasswordLabel').classList.toggle('hidden',socialSignup);
f.elements.password.disabled=socialSignup;
for(const key of ['english_first_name','english_last_name']){f.elements[key].required=details;f.elements[key].disabled=!details}if(details)clearSignupUsernameCheck();f.elements.name.required=details;f.elements.name.disabled=!details;f.elements.phone.required=details;f.elements.phone.disabled=!details;if(!details)f.elements.birth_date.setCustomValidity('');f.elements.birth_date.required=details;f.elements.birth_date.disabled=!details;f.elements.birth_date.max=today();f.elements.code.required=false;f.elements.code.disabled=!phoneCheck;f.elements.consent.required=details;f.elements.consent.disabled=!details;const confirmPassword=details&&!socialSignup;
$('#signupPasswordConfirmLabel').classList.toggle('hidden',!confirmPassword);
f.elements.password_confirmation.required=confirmPassword;
f.elements.password_confirmation.disabled=!confirmPassword;
if(!confirmPassword){f.elements.password_confirmation.value='';setStudentPasswordVisible($('#signupPasswordConfirmLabel .password-eye'),false)}f.elements.password.minLength=0;f.elements.password.setCustomValidity('');f.elements.password.autocomplete=registerMode?'new-password':'current-password';$('#studentSubmit').textContent=window.studioAuthActionPending&&!registerMode?'Signing in…':registerMode?'가입하기':'로그인';$('#studentSubmit').disabled=!!window.studioAuthActionPending||(!window.studioIndependentAuth||registerMode)&&!sessionReady||studentSubmitting||signupBusy||signupLinkBusy||(registerMode&&!!config.review);$('#signupCompletionHint').classList.toggle('hidden',!details||ready||!!config.review);if(registerMode&&config.review)$('#signupHint').textContent='심사용 회원가입 화면입니다. 실제 회원가입 및 인증메일 발송은 정식 운영 시 이용할 수 있습니다.';renderSignupPhone();studentSocial.render();
}
function newPasswordLengthError(password){const n=Array.from(password||'').length;return n<8||n>128?'비밀번호는 8자 이상 128자 이하로 입력해 주세요.':!(/[A-Z]/.test(password)&&/[a-z]/.test(password)&&/[0-9]/.test(password)&&/[!-/:-@\[-`{-~]/.test(password))?'영문 대문자, 소문자, 숫자, 특수문자를 각각 1개 이상 포함해 주세요.':''}
function setSignupCodeError(message){const el=$('#signupCodeError');el.textContent=message;el.hidden=!message;$('#signupEmailCode').setAttribute('aria-invalid',String(!!message));}
function setStudentError(message){$('#studentError').textContent=message;if(!message)setSignupCodeError('');}
$('#signupEmailCode').addEventListener('input',()=>setSignupCodeError(''));
const rememberedStudentEmailKey='blissful.student.remembered-email.v1';
function rememberedStudentEmail(){try{return localStorage.getItem(rememberedStudentEmailKey)||''}catch{return ''}}
function saveRememberedStudentEmail(email,enabled){try{if(enabled&&email)localStorage.setItem(rememberedStudentEmailKey,email);else localStorage.removeItem(rememberedStudentEmailKey)}catch{}}
function syncStudentLoginPreferences(create){
 const email=$('#studentEmail'),saved=rememberedStudentEmail(),remember=$('#rememberStudentEmail'),stay=$('#rememberStudentLogin');
 const hidden=create||!!config.review;
 $('#studentLoginPreferences').classList.toggle('hidden',hidden);
 remember.disabled=stay.disabled=hidden;
 if(hidden){if(create&&email.dataset.remembered==='1'&&email.value===saved)email.value='';delete email.dataset.remembered;remember.checked=stay.checked=false;return}
 remember.checked=!!saved;
 try{stay.checked=localStorage.getItem('blissful.stay-signed-in.v1')!=='off'}catch{stay.checked=true}
 if(saved&&!email.value){email.value=saved;email.dataset.remembered='1'}
}
$('#studentEmail').addEventListener('input',()=>{delete $('#studentEmail').dataset.remembered});
$('#rememberStudentEmail').addEventListener('change',e=>{if(!e.target.checked)saveRememberedStudentEmail('',false)});
$('#rememberStudentLogin').addEventListener('change',e=>{try{localStorage.setItem('blissful.stay-signed-in.v1',e.target.checked?'on':'off')}catch{}});
function mode(create){if(registerMode!==create){signupStatusEpoch++;if(!create){signupExistingCodeOpen=false;resetSignupPhone();$('#signupEnglishFirst').value='';$('#signupEnglishLast').value='';setSignupMiddleVisible(false);}clearSignupUsernameCheck();}registerMode=create;setStudentError('');$('#authHeading').textContent=create?'회원가입':'로그인';$('#authSubtitle').textContent=create?(signupPhoneRequired()?'이메일 및 휴대폰 인증':'이메일 인증'):'';$('#authSubtitle').hidden=!create;$('#signupToLogin').classList.toggle('hidden',!create);$('#loginToSignup').classList.toggle('hidden',create);$('#emailHelp').classList.toggle('hidden',create||!!config.review);$('#forgotPassword').classList.toggle('hidden',create);syncStudentLoginPreferences(create);syncSignupForm()}
async function refreshSignupStatus(duringSubmit=false){
 const input=$('#studentForm').elements.email,email=input.value.trim().toLowerCase();
 if(local||config.review)return !!signupVerifiedEmail&&signupVerifiedEmail===email;
 if(!registerMode||signupLinkBusy||signupBusy||(studentSubmitting&&!duringSubmit)||(signupEmailEdited&&!email))return false;
 const epoch=++signupStatusEpoch;
 try{
  const r=await api('student/signup-status');
  if(epoch!==signupStatusEpoch||!registerMode||signupLinkBusy||signupBusy||(studentSubmitting&&!duringSubmit)||input.value.trim().toLowerCase()!==email)return false;
  restoreSignupPhone(r.phone_verification);
  if(r.verified&&typeof r.email==='string'&&r.email&&((email&&email===r.email)||(!email&&!signupEmailEdited))){
   const changed=signupVerifiedEmail!==r.email;
   signupVerifiedEmail=r.email;signupEmailEdited=false;input.value=r.email;signupWaitingEmail='';
   if(changed){$('#signupEmailCode').value='';setSignupCodeError('');if(!duringSubmit){setStudentError('');showAccountMessage('이메일 인증이 완료되었습니다. 아래 정보를 입력하고 가입하기를 눌러 주세요.');}}
   syncSignupForm();return true;
  }
  if(signupVerifiedEmail){signupVerifiedEmail='';syncSignupForm();}
  return false;
 }catch(e){if(duringSubmit)throw e;return false;}
}
function applySignupVerification(result){
 if(!result?.verified||typeof result.email!=='string'||!result.email)throw Error('이메일 인증을 완료하지 못했습니다.');
 signupVerifiedEmail=result.email;signupEmailEdited=false;signupWaitingEmail='';
 $('#studentForm').elements.email.value=result.email;$('#signupEmailCode').value='';
 openSignupLinkPage();window.blissfulAnalytics?.send('signup_email_verified');restoreSignupPhone(result.phone_verification);syncSignupForm();showAccountMessage('이메일 인증이 완료되었습니다. 아래 정보를 입력하고 가입하기를 눌러 주세요.');
}
$('#signupContinue').onclick=async()=>{if(!registerMode||config.review||signupLinkBusy||signupBusy||studentSubmitting)return;let f=$('#studentForm'),input=$('#signupEmailCode');if(!f.elements.email.reportValidity())return;let email=f.elements.email.value.trim().toLowerCase(),code=input.value.trim();setStudentError('');if(!/^[0-9]{6}$/.test(code)){setSignupCodeError('6자리 이메일 인증번호를 입력해 주세요.');input.focus();return}signupStatusEpoch++;signupLinkBusy=true;syncSignupForm();try{let r=await api('student/signup-verify',{email,code});applySignupVerification(r);}catch(e){setSignupCodeError(e.message);input.focus();}finally{signupLinkBusy=false;syncSignupForm()}};
$('#signupEmailCode').addEventListener('input',e=>{e.target.value=e.target.value.replace(/[^0-9]/g,'').slice(0,6)});
$('#signupEmailCode').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();$('#signupContinue').click()}});

function memberPhoneFields(){return {phone:$('#memberPhone').value,code:$('#memberPhoneCode').value,consent:$('#memberPhoneConsent').checked,policy_version:config.policyVersion,purpose:'member'}}

for(const b of $('#headerCommunity').querySelectorAll('button'))b.addEventListener('click',()=>{$('#headerCommunity').open=false;});
document.addEventListener('click',e=>{if(!$('#headerCommunity').contains(e.target))$('#headerCommunity').open=false;});
