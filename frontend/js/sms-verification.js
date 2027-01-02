// Server-authoritative verification / resend countdowns. No OTP is stored here.
const smsViews={memberPhone:()=>$('#memberPhone'),signupPhone:()=>$('#studentForm').elements.phone,guestSms:()=>$('#guestTrialForm').elements.phone};
const smsRetry=new Map(),smsBusy=new Set();let smsActive=null;
function smsPhoneKey(value){return String(value||'').replace(/[\s-]/g,'').replace(/^\+82(?=10[0-9]{8}$)/,'0')}
function smsRemaining(deadline){return Math.max(0,Math.ceil((deadline-Date.now())/1000))}
function smsClock(n){return String(Math.floor(n/60)).padStart(2,'0')+':'+String(n%60).padStart(2,'0')}
function renderSmsCountdowns(){for(const [id,getPhone] of Object.entries(smsViews)){const b=$('#'+id+'Send'),box=$('#'+id+'Countdown');if(!b||!box)continue;const phone=smsPhoneKey(getPhone()?.value),retry=smsRemaining(smsRetry.get(phone)||0),active=smsActive&&smsActive.id===id&&smsActive.phone===phone,remaining=active?smsRemaining(smsActive.expires):0;const validity=box.querySelector('.sms-validity'),resend=box.querySelector('.sms-retry');validity.textContent=active?(remaining?'인증번호 유효시간 '+smsClock(remaining):'인증번호가 만료되었습니다. 다시 요청해 주세요.') : '';validity.classList.toggle('sms-expired',!!active&&!remaining);resend.textContent=retry?'재발송까지 '+smsClock(retry):'';box.hidden=!active&&!retry;b.disabled=smsBusy.has(id)||retry>0;}}
function smsFinish(id){if(smsActive?.id===id)smsActive=null;renderSmsCountdowns()}
let memberPhonePolicyVersion=null;
async function freshMemberPhoneFields(){
 const consent=$('#memberPhoneConsent'),fields=memberPhoneFields();
 if(!fields.consent)throw Error('개인정보 처리방침 및 이용약관에 동의해 주세요.');
 const latest=await api('policies');
 if(typeof latest.version!=='string'||!latest.version.trim())throw Error('최신 약관 정보를 불러오지 못했습니다. 다시 시도해 주세요.');
 const previous=memberPhonePolicyVersion??fields.policy_version;
 memberPhonePolicyVersion=latest.version;
 if(previous&&previous!==latest.version){consent.checked=false;consent.focus();throw Error('약관이 업데이트되었습니다. 아래 동의란을 다시 선택해 주세요. 입력한 정보는 유지됩니다.');}
 if(!consent.checked)throw Error('개인정보 처리방침 및 이용약관에 동의해 주세요.');
 return {...memberPhoneFields(),policy_version:latest.version};
}
$('#memberPhoneConsent').addEventListener('change',()=>{$('#memberPhoneStatus').textContent='';});
async function sendSmsWithCountdown(id,fields,{preview=false,focus=null,onSent=null}={}){const st=$('#'+id+'Status'),phone=smsPhoneKey(fields.phone);if(smsBusy.has(id)||smsRemaining(smsRetry.get(phone)||0))return;smsBusy.add(id);renderSmsCountdowns();try{const result=preview?{expires_in:300,retry_after:60}:await api('guest-trial/send',id==='memberPhone'?await freshMemberPhoneFields():fields);smsActive={id,phone,expires:Date.now()+1000*(result.expires_in??300)};smsRetry.set(phone,Date.now()+1000*(result.retry_after??60));st.textContent=preview||window.studioSampleSession?'미리보기용 인증번호 123456':'인증번호를 발송했습니다. 5분 이내에 입력해 주세요.';if(onSent)onSent(result);if(focus&&!focus.disabled&&!focus.closest('.hidden'))focus.focus()}catch(e){if(Number.isFinite(e.response?.retry_after))smsRetry.set(phone,Date.now()+1000*e.response.retry_after);if(e.response?.challenge_invalidated)smsActive=null;st.textContent=e.message}finally{smsBusy.delete(id);renderSmsCountdowns()}}
for(const getPhone of Object.values(smsViews))getPhone()?.addEventListener('input',renderSmsCountdowns);
setInterval(renderSmsCountdowns,250);
$('#memberPhoneSend').onclick=()=>sendSmsWithCountdown('memberPhone',memberPhoneFields(),{preview:local,focus:$('#memberPhoneCode')});
$('#memberPhoneVerify').onclick=async()=>{let b=$('#memberPhoneVerify'),st=$('#memberPhoneStatus');b.disabled=true;try{if(local){if(!$('#memberPhoneConsent').checked||$('#memberPhoneCode').value!=='123456')throw Error('미리보기 인증번호와 동의 여부를 확인해 주세요.');student.phone_verified=1;student.phone=$('#memberPhone').value}else student=(await api('student/phone-verify',await freshMemberPhoneFields())).student;smsFinish('memberPhone');await loadPasses();st.textContent='인증이 완료되었습니다.';centerNotice('휴대폰 인증이 완료되었습니다.');$('#memberPhoneTools').classList.add('hidden');resumePhonePurchase()}catch(e){st.textContent=e.message}finally{b.disabled=false}};
let signupPhoneVerifying=false;
const signupPhoneForm=$('#studentForm');
signupPhoneForm.elements.phone.addEventListener('input',()=>{resetSignupPhone();smsFinish('signupPhone');renderSignupPhone()});
signupPhoneForm.elements.consent.addEventListener('change',()=>{if(!signupPhoneForm.elements.consent.checked){resetSignupPhone();smsFinish('signupPhone');renderSignupPhone()}else{renderSignupPhone();if(!signupPhoneSent)$('#signupPhoneStatus').textContent='인증하기를 눌러 인증번호를 받아 주세요.';}});
signupPhoneForm.addEventListener('reset',()=>{resetSignupPhone();smsFinish('signupPhone')});
$('#signupPhoneCode').addEventListener('input',e=>{e.target.value=e.target.value.replace(/[^0-9]/g,'').slice(0,6)});
$('#signupPhoneCode').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();$('#signupPhoneVerify').click()}});
$('#signupPhoneSend').onclick=async()=>{
 const f=signupPhoneForm,st=$('#signupPhoneStatus'),identity=signupPhoneIdentity();
 if(!registerMode||config.review||!signupPhoneRequired()||studentSubmitting||signupPhoneVerifying)return;
 if(!/^010[0-9]{8}$/.test(identity.phone)){st.textContent='휴대폰 번호(010)를 확인해 주세요.';f.elements.phone.focus();return}
 if(!f.elements.consent.checked){st.textContent='약관에 동의한 후 인증하기를 눌러 주세요.';f.elements.consent.focus();return}
 const version=config.policyVersion;
 signupPhoneConfirmed=null;signupPhoneSent=null;f.elements.code.value='';renderSignupPhone();
 await sendSmsWithCountdown('signupPhone',{phone:f.elements.phone.value,consent:true,policy_version:version,purpose:'signup'},{preview:local,focus:f.elements.code,onSent:result=>{
  const current=signupPhoneIdentity();
  if(current.phone!==identity.phone||!f.elements.consent.checked||!registerMode)return;
  signupPhoneSent={...identity,version,expires:Date.now()+1000*(result.expires_in??300)};renderSignupPhone();
 }});
};
$('#signupPhoneVerify').onclick=async()=>{
 const f=signupPhoneForm,st=$('#signupPhoneStatus'),b=$('#signupPhoneVerify'),sent=signupPhoneSent,code=f.elements.code.value;
 if(signupPhoneVerifying||smsBusy.has('signupPhone')||!signupPhoneMatches(sent)||!f.elements.consent.checked)return;
 if(!/^[0-9]{6}$/.test(code)){st.textContent='6자리 인증번호를 입력해 주세요.';f.elements.code.focus();return}
 signupPhoneVerifying=true;b.disabled=true;
 try{
  const r=local?(code==='123456'?{verified:true,expires_in:Math.floor((sent.expires-Date.now())/1000)}:null):await api('student/signup-phone-verify',{phone:sent.phone,code,consent:true,policy_version:sent.version});
  if(!r?.verified)throw Error('인증번호가 올바르지 않습니다.');
  if(signupPhoneSent!==sent||!signupPhoneMatches(sent)||f.elements.code.value!==code||!f.elements.consent.checked||!registerMode)return;
  signupPhoneConfirmed={...sent,expires:Math.min(sent.expires,Date.now()+1000*r.expires_in)};
  if(!local)window.blissfulAnalytics?.send('signup_phone_verified');
  st.textContent='';renderSignupPhone();
 }catch(e){if(e.response?.field==='phone'){resetSignupPhone();smsFinish('signupPhone');renderSignupPhone();}st.textContent=e.message;}finally{signupPhoneVerifying=false;b.disabled=false;}
};
setInterval(()=>{if(registerMode&&signupPhoneSent&&!signupPhoneMatches(signupPhoneSent)){resetSignupPhone();smsFinish('signupPhone');renderSignupPhone();$('#signupPhoneStatus').textContent='인증 유효시간이 지났습니다. 다시 인증해 주세요.';}},1000);

$('#signupSend').onclick=async()=>{if(!registerMode||config.review||signupBusy||signupLinkBusy||studentSubmitting)return;signupStatusEpoch++;let f=$('#studentForm');if(!f.elements.email.reportValidity())return;let email=f.elements.email.value.trim().toLowerCase();setStudentError('');signupBusy=true;syncSignupForm();try{if(local){if(localStudents().some(z=>String(z.email||'').trim().toLowerCase()===email))throw Error('이미 회원가입 하셨습니다. 로그인해주세요.');signupVerifiedEmail=email;signupEmailEdited=false;f.elements.email.value=email;signupWaitingEmail='';showAccountMessage('Preview only: email verification simulated. No email was sent.');}else{signupVerifiedEmail='';signupEmailEdited=true;const response=await api('student/signup-email',{email});signupWaitingEmail=email;$('#signupEmailCode').value='';if(response.message)setStudentError(response.message);} }catch(e){if(e.message==='이미 회원가입 하셨습니다. 로그인해주세요.'){signupWaitingEmail='';signupVerifiedEmail='';$('#accountMessage').classList.add('hidden');}setStudentError(e.message)}finally{signupBusy=false;syncSignupForm()}};
$('#studentForm').elements.email.addEventListener('input',()=>{if(!registerMode)return;const email=$('#studentForm').elements.email.value.trim().toLowerCase();signupStatusEpoch++;if(email!==signupVerifiedEmail){signupVerifiedEmail='';signupEmailEdited=true;$('#accountMessage').classList.add('hidden');}if(email!==signupWaitingEmail){signupExistingCodeOpen=false;signupWaitingEmail='';$('#signupEmailCode').value='';}setStudentError('');syncSignupForm()});
window.addEventListener('focus',()=>refreshSignupStatus());
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refreshSignupStatus();});
window.addEventListener('pageshow',()=>refreshSignupStatus());
$('#signInTab').onclick=()=>openStudentAuth(false);$('#registerTab').onclick=()=>openStudentAuth(true);mode(new URLSearchParams(location.search).get('page')==='signup'||new URLSearchParams(location.hash.slice(1)).has('signup'));
async function openStudentAuth(create){view(create?'signupPage':'loginPage');if(create&&registerMode)await refreshSignupStatus();}$('#heroRegister').onclick=()=>openStudentAuth(true);if($('#heroSignIn'))$('#heroSignIn').onclick=e=>{if(local||publicPage){e.preventDefault();openStudentAuth(false);}};$('#guestTrialRegister').onclick=()=>openStudentAuth(true);$('#guestTrialSignIn').onclick=()=>openStudentAuth(false);
$('#headerStudentSignIn').onclick=()=>view('loginPage');$('#studentNav').onclick=()=>{if(student&&!admin)openLearningOverview();else if(!student&&!admin&&!config.review){if(local||publicPage){location.assign('/#learning');return}view('account');window.studioHomeSections?.show('learning');$('#homeLearning').scrollIntoView();window.studioHomeGardens?.show()}};$('#bookNav').onclick=()=>{resetEdit();view('student')};async function openPassManager(){if(!student)return;view('passes');try{await loadPasses()}catch(e){$('#passError').textContent=e.message}}$('#passNav').onclick=()=>{if(student){openPassManager();return}if(admin)return;view('account');window.studioHomeSections?.show('booking');setTimeout(()=>{if(currentStudioView==='account')$('#homeCalendarTitle').scrollIntoView()},120)};
function signupRegistrationPayload(form){
 const f=form.elements;
 return {email:f.email.value.trim().toLowerCase(),nickname:f.nickname.value.trim(),name:f.name.value.trim(),phone:f.phone.value.trim(),birth_date:f.birth_date.value,...(studentSocial.passwordless()?{social_ticket:studentSocial.ticket()}:{password:f.password.value,password_confirmation:f.password_confirmation.value}),consent:f.consent.checked?'on':'',policy_version:config.policyVersion,code:f.code.disabled?'':f.code.value};
}
async function showSignupRegistrationError(err,form){
 const field=err.response?.field;
 if(field==='policy_version'){
  form.elements.consent.checked=false;
  try{const latest=await api('policies');if(typeof latest.version!=='string'||!latest.version)throw Error('missing policy version');config={...config,policyVersion:latest.version};}
  catch{setStudentError('최신 약관 정보를 불러오지 못했습니다. 새로고침 후 다시 시도해 주세요.');return}
 }
 if(field==='code'||field==='policy_version'||field==='phone'){resetSignupPhone();smsFinish('signupPhone');renderSignupPhone();if(field==='code'||field==='phone')$('#signupPhoneStatus').textContent=err.message;}
 if(field==='email_verification'){
  signupStatusEpoch++;signupVerifiedEmail='';signupWaitingEmail='';signupEmailEdited=true;syncSignupForm();
 }
 setStudentError(err.message);
 const focusField=field==='policy_version'?'consent':field==='email_verification'?'email':field;
 if(focusField&&['email','nickname','name','phone','birth_date','password','consent','code'].includes(focusField))form.elements[focusField]?.focus();
}
// The standalone authentication module owns normal hosted sign-in/sign-out.
 // This handler owns registration plus sign-in for preview and isolated review modes.
$('#studentForm').onsubmit=async e=>{if(window.studioIndependentAuth&&!registerMode)return;e.preventDefault();if(!sessionReady){sessionStatus('로그인 상태를 확인하고 있습니다.');return;}if(studentSubmitting||signupLinkBusy||signupBusy||(registerMode&&config.review))return;signupStatusEpoch++;let x=registerMode?signupRegistrationPayload(e.target):Object.fromEntries(new FormData(e.target));x.email=x.email.trim().toLowerCase();const rememberEmail=!registerMode&&!config.review&&$('#rememberStudentEmail').checked;if(!registerMode)x.remember_login=!config.review&&$('#rememberStudentLogin').checked;setStudentError('');if(registerMode&&!local){studentSubmitting=true;syncSignupForm();let verified=false;try{verified=await refreshSignupStatus(true);}catch(e){setStudentError('이메일 인증 상태를 확인하지 못했습니다. 잠시 후 다시 시도해 주세요.');return;}finally{studentSubmitting=false;syncSignupForm();}if(!registerMode||e.target.elements.email.value.trim().toLowerCase()!==x.email)return;if(!verified){setStudentError('가입을 완료하려면 이메일 인증을 해 주세요.');return;}x=signupRegistrationPayload(e.target);}if(registerMode&&(!signupVerifiedEmail||signupVerifiedEmail!==x.email)){ setStudentError('가입을 완료하려면 이메일 인증을 해 주세요.');return }if(registerMode){if(signupPhoneRequired()&&!signupPhoneIsConfirmed()){setStudentError('휴대폰 인증을 완료해 주세요.');$('#signupPhoneSend').focus();return}if(x.consent!=='on'){setStudentError('개인정보 처리방침과 이용약관을 확인하고 동의해 주세요.');e.target.elements.consent.focus();return}if(!x.social_ticket){const problem=newPasswordLengthError(x.password);if(problem){setStudentError(problem);return}if(x.password!==x.password_confirmation){setStudentError('비밀번호가 일치하지 않습니다.');e.target.elements.password_confirmation.focus();return}}}delete x.password_confirmation;studentSubmitting=true;syncSignupForm();try{if(local){let rows=localStudents(),r=rows.find(z=>z.email===x.email);if(registerMode){if(signupPhoneRequired()&&x.code!=='123456')throw Error('미리보기 인증번호 123456을 입력해 주세요.');if(r)throw Error('이미 회원가입 하셨습니다. 로그인해주세요.');if(!x.nickname)throw Error('닉네임을 입력해 주세요.');if(!x.birth_date)throw Error('생년월일은 필수 입력 항목입니다.');if(x.birth_date<'1900-01-01'||x.birth_date>today())throw Error('올바른 생년월일을 입력해 주세요.');if(!x.name.trim())throw Error('이름을 입력해 주세요.');let salt=crypto.randomUUID();r={id:crypto.randomUUID(),name:x.name.trim(),nickname:x.nickname,email:x.email,phone:x.phone,birth_date:x.birth_date,phone_verified:signupPhoneRequired()?1:0,salt,hash:await digest(salt+':'+x.password)};setLocalStudents([...rows,r])}else if(!r)throw Error('없는 아이디입니다. 회원가입 해주세요.');else if(r.hash!==await digest(r.salt+':'+x.password))throw Error('비밀번호가 올바르지 않습니다.');student=safeStudent(r)}else {if(registerMode){const latest=await api('policies');if(typeof latest.version!=='string'||!latest.version.trim())throw Error('최신 약관 정보를 불러오지 못했습니다. 입력 내용은 유지됩니다. 다시 시도해 주세요.');const previous=x.policy_version;config={...config,policyVersion:latest.version};if(previous&&previous!==latest.version){const err=Error('약관이 업데이트되었습니다. 동의 체크박스를 다시 선택한 뒤 가입하기를 눌러 주세요.');err.response={field:'policy_version'};throw err}x.policy_version=latest.version;}let response=await api('student/'+(registerMode?'register':'login'),x);if(response.verificationRequired){mode(false);showAccountMessage(response.delivery?'Check your inbox for a verification link, then sign in.':'Please select Create account first and verify your email before signing in.');return}student=response.student;await ensureStudioScripts(response);if(registerMode&&student&&!config.review)window.blissfulAnalytics?.send('sign_up');}if(!registerMode&&!config.review)saveRememberedStudentEmail(x.email,rememberEmail);smsFinish('signupPhone');studentSocial.reset();e.target.reset();signupVerifiedEmail='';signupWaitingEmail='';signupEmailEdited=false;mode(false);admin=false;syncSessionActions();$('#dashboard').classList.add('hidden');$('#login').classList.remove('hidden');setTrialIntent(false);resetEdit();markSessionSigned(true);restoreStoredCart();const target=studentPrivateViews.has(pendingStudentView)?pendingStudentView:studentHomeView();pendingStudentView=null;if(takeClaimedMockResult())view('myLessons',true,{learningTab:'journey'});else view(['cart','checkout'].includes(target)&&!cartItem?'passes':target,true);}catch(err){if(registerMode)await showSignupRegistrationError(err,e.target);else setStudentError(err.message)}finally{studentSubmitting=false;syncSignupForm()}};
if(!window.studioIndependentAuth)$('#studentLogout').onclick=async()=>{try{cartItem=null;if(activeWindow)await closePaymentWindow();if(!local){const endpoint=await logoutPushDevice();await api('student/logout',{push_endpoint:endpoint})}clearStoredCart();markSessionSigned(false);pendingStudentView=null;student=null;passOrders=[];admin=false;syncSessionActions();resetEdit();setTrialIntent(false);mode(false);view('account');syncNav();if(!local)location.replace(location.pathname)}catch(e){$('#studentRecords').textContent=e.message}};
function reservationActions(r){
 const actions=make('div','reservation-actions');
 const owner=student.id;
 let pending=false;
 const changeBtn=button('예약 변경','secondary',()=>{
  if(!canChangeTo(r,r.date)){loadHistory();return}
  startLessonChange(r);
 });
 const cancelBtn=button('예약 취소','danger',async()=>{
  if(pending||!canCancel(r)){update();return}
  pending=true;update();
  try{
   const quote=await cancellationQuote(r);
   if(student?.id!==owner||!actions.isConnected||!confirm(cancellationMessage(quote)))return;
   let returned;
   if(local){
    const rows=load(),orders=allOrders(),x=rows.find(x=>x.id===r.id&&x.student_id===owner);
    if(!x||!canCancel(x)||x.date!==quote.date||x.start!==quote.start||returnedPasses(x,cancellationFraction(x))!==quote.pass_returned)
     throw Error('예약 정보가 변경되었습니다. 다시 확인해 주세요.');
    returned=localRefund(orders,x,cancellationFraction(x));
    x.pass_returned=returned;x.status='cancelled';saveOrders(orders);save(rows);
   }else returned=(await api('student/change',{id:r.id,action:'cancel',quote})).pass_returned;
   if(student?.id!==owner)return;
   r.status='cancelled';
   if(editing?.id===r.id)resetEdit();
   showReceipt('예약이 취소되었습니다. '+(returned?'수강권 '+returned+'회가 반환되었습니다.':'수강권은 반환되지 않습니다.'));
   await Promise.all([loadPasses(),loadHistory()]);await renderSlots();summary();
  }catch(e){
   if(student?.id===owner){studioProblem(e.message);loadHistory().catch(()=>{})}
  }finally{pending=false;update()}
 });
 function update(){
  changeBtn.disabled=pending||!canChangeTo(r,r.date);
  cancelBtn.disabled=pending||!canCancel(r);
 }
 actions.addEventListener('bookingtimechange',update);
 update();actions.append(changeBtn,cancelBtn);
 if(!isConfirmedLesson(r))actions.append(make('p','tiny','결제가 확인된 뒤 변경할 수 있어요.'));
 if(!config.review)actions.append(studioSupport.bookingButton(r.duration));
 return actions;
}

// Schedule against Seoul time even on devices abroad. Resume suspended tabs immediately.
let bookingClockTimer,bookingClockDay=today();
function refreshBookingClock(){
 clearTimeout(bookingClockTimer);
 const now=Date.now(),day=seoulDayKey(now),rolled=day!==bookingClockDay;
 bookingClockDay=day;
 if(student){
  document.querySelectorAll('.reservation-actions').forEach(el=>el.dispatchEvent(new Event('bookingtimechange')));
  if(editing&&!canChangeTo(editing,editing.date)){
   resetEdit();renderCal();$('#error').textContent='예약 변경 가능 시간이 지났습니다.';
  }
  if(rolled){
   document.querySelectorAll('[data-change-day]').forEach(el=>{if(el.dataset.changeDay<=day)el.remove()});
   loadHistory().catch(()=>{});
  }
 }
 if(rolled&&admin&&weekView.lesson)paintWeek();
 const midnight=seoulLessonMillis(day,'00:00')+86400000;
 bookingClockTimer=setTimeout(refreshBookingClock,Math.min(midnight-now,60000-now%60000)+10);
}
window.addEventListener('pageshow',refreshBookingClock);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refreshBookingClock()});
refreshBookingClock();

async function loadHistory(){if(!student)return;let ident=student.id;if(bookingHistoryOwner!==ident){setStudentBookingEvents(ident,[]);$('#bookingEventList').textContent='예약 기록을 불러오는 중입니다.';}
 // Start both reads while this view is active. A reload can otherwise
 // start a second request from the outgoing document in WebKit.
 const [result,records]=await Promise.all([
  local?{records:load().filter(r=>r.student_id===ident),events:localBookingEvents(ident)}:api('student/history'),
  student.guest_trial?null:workspace().catch(()=>null)
 ]);
 if(student?.id!==ident)return;
 const rows=result.records,notesUnavailable=!student.guest_trial&&!records;
 const ownedItems=records?.items.filter(item=>item.owner===ident);
 const publicNotes=ownedItems?.filter(item=>item.kind==='note')||[];
 setStudentBookingEvents(ident,result.events||[]);syncLearningPageTitle();let past=$('#studentRecords'),upcoming=$('#upcomingRecords');past.replaceChildren();upcoming.replaceChildren();const completed=rows.filter(isCompletedLesson).sort(latestLessonFirst);
const future=rows.filter(isUpcomingLesson).sort(compareLessonStart);
renderStudentProgress(completed,future);const historical=historicalRows({items:publicNotes},ident),noteRows=[...completed,...historical].sort(latestLessonFirst);if(!noteRows.length)past.textContent='아직 완료된 수업이 없습니다. 첫 수업이 끝나면 이곳에서 수업 일지를 확인할 수 있습니다.';if(!future.length){const empty=make('div','studio-empty-state');empty.append(make('p','','예정된 수업이 없습니다.'));if($('#upcomingCard').parentElement===$('#profileReservationSlot'))empty.append(button('수업 예약하기','primary',()=>{resetEdit();view('student')}));upcoming.append(empty);}[...noteRows,...future].forEach(r=>{const done=r.historical||isCompletedLesson(r),el=done?past:upcoming;let row=document.createElement('div');row.className='admin-row';row.dataset.lessonDate=r.date;row.dataset.bookingId=r.id;let left=document.createElement('div'),title=document.createElement('b'),detail=document.createElement('div'),status=document.createElement('span');title.textContent=r.historical?studentDateLabel(r.date)+(r.recordedStart?' · '+r.recordedStart:''):studentDateLabel(r.date)+' · '+studentTimeRange(r.start,r.end)+lessonZoneHint(r.date,r.start,r.end);detail.className='tiny';detail.textContent=r.historical?'이전 수업 기록':r.duration+'분 · '+(r.focus||'영어 수업')+(r.pass_order?' · 수강권 1회':' · '+fmt(r.amount));status.className='pill';status.textContent=r.historical?'지난 수업':done?'수업 완료':({demo:'예시 예약',paid:'예약 확정',cancelled:'취소됨',pending:'결제 대기',processing:'처리 중',review:'결제 확인 중',failed:'결제 미확인'})[r.status]||r.status;left.append(title,detail);row.append(left,status);if(!r.historical){left.append(make('p','tiny',lessonModeLabel(r)));if(!done&&isConfirmedLesson(r)&&r.lesson_mode==='online')left.append(onlineMeetingStudent(r));}if(done&&!student?.guest_trial){const savedNote=publicNotes.find(n=>n.booking===r.id);if(savedNote?.title&&savedNote.title!==defaultNoteTitle(student?.name,r.date))left.append(make('p','lesson-record-topic',savedNote.title));row.append(lessonRecordBody(r,savedNote,{failed:notesUnavailable,canAnswer:!local&&canUseVocabulary()}));}if(!done){const actions=reservationActions(r);row.append(actions)}el.append(row)});paginateBookingRows();paginateLessonNotes();
 if(ownedItems)return {owner:ident,items:ownedItems};
}
$('#homeNav').onclick=()=>student&&!admin?openLearningOverview():view('account');$('#footerHomeNav').onclick=()=>{ view(student&&!admin&&!student.guest_trial?'dailyBeatitudes':'account'); window.scrollTo({top:0,behavior:'instant'}); };$('#boardSignIn').onclick=()=>openStudentAuth(false);
// Let the browser manage the single admin credential; never copy it into site storage.
function supportsAdminPasswordSaving(){
 return !local&&!config.review&&window.isSecureContext&&window.top===window&&typeof window.PasswordCredential==='function'&&typeof navigator.credentials?.store==='function';
}
$('#adminPasswordSaveOption').hidden=!supportsAdminPasswordSaving();
async function offerAdminPasswordSaving(password){
 if(!supportsAdminPasswordSaving())return;
 try{
  await navigator.credentials.store(new window.PasswordCredential({id:$('#adminPasswordAccount').value,password}));
 }catch{
  // A declined or unavailable browser password manager must not prevent sign-in.
 }
}
$('#loginForm').onsubmit=async e=>{
 e.preventDefault();const form=$('#loginForm'),submit=form.querySelector('button[type="submit"]');if(form.dataset.busy==='1')return;
 form.dataset.busy='1';if(submit)submit.disabled=true;$('#loginError').textContent='';
 try{
  const password=$('#adminKey').value, rememberPassword=$('#rememberAdminPassword').checked;
  if(local){if(await digest(password)!==teacherDigest)throw Error('관리자 비밀번호가 올바르지 않습니다.');}
  else{
   const subscription = await browserPushSubscription(700);
   const result=await api('admin/login',{password,switch_student:true,push_endpoint:subscription?.endpoint||null});
   if(result.ok!==true)throw Error('관리자 로그인을 확인하지 못했습니다.');
   window.blissfulAnalytics?.excludeTeacher();
   if(result.switched_student||student){clearStoredCart();markSessionSigned(false);if(subscription)Promise.resolve().then(()=>subscription.unsubscribe()).catch(()=>{});}
   if(rememberPassword)await offerAdminPasswordSaving(password);
   // Keep the form value until navigation so ordinary browser password managers
   // can recognize the successful sign-in, including browsers without the API.
   location.replace('/?page=admin');return;
  }
  student=null;admin=true;syncSessionActions();adminLoginIntent=false;await refresh();$('#login').classList.add('hidden');$('#dashboard').classList.remove('hidden');$('#adminKey').value='';syncNav();openTeacherMessageLink();
 }catch(err){$('#loginError').textContent=err.message}
 finally{delete form.dataset.busy;if(submit)submit.disabled=false;}
};
if(!window.studioIndependentAuth)$('#teacherLogout').onclick=async()=>{
 const btn=$('#teacherLogout');if(btn.disabled)return;btn.disabled=true;btn.setAttribute('aria-busy','true');const label=btn.querySelector('.header-menu-label');if(label)label.textContent='Signing out…';
 let timer;
 try{
  if(!local){
   const sub = await browserPushSubscription(1200);
   const controller=new AbortController();timer=setTimeout(()=>controller.abort(),12000);
   const response=await fetch('/api/admin/logout',{method:'POST',headers:{'Content-Type':'application/json','X-Booking-Request':'1'},body:JSON.stringify({push_endpoint:sub?.endpoint||null}),credentials:'same-origin',signal:controller.signal});
   const result=await response.json();if(!response.ok||result.ok!==true)throw Error(result.error||'Sign out failed.');
   clearTimeout(timer);admin=false;student=null;location.replace('/');return;
  }
  admin=false;student=null;clearAccounting();resetBoardEditor();$('#adminBoardPosts').replaceChildren();$('#dashboard').classList.add('hidden');$('#records').replaceChildren();$('#login').classList.remove('hidden');view('account');syncNav();
 }catch(e){studioProblem('로그아웃을 확인하지 못했습니다. 연결을 확인하고 다시 시도해 주세요. '+(e.name==='AbortError'?'Request timed out.':e.message));}
 finally{clearTimeout(timer);btn.disabled=false;btn.removeAttribute('aria-busy');if(label)label.textContent='Sign out';}
};
