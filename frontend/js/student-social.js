// One hosted OAuth flow for both sign-in and registration. All account decisions
// are made by the server. No OAuth code, token or password in browser storage.
const studentSocial = (() => {
 const names = {kakao:'카카오', naver:'네이버', google:'Google'};
 const choices = $('#socialChoices'), verify = $('#socialVerify'), code = $('#socialCode');
 const buttons = [...choices.querySelectorAll('[data-social]')];
 const email = $('#socialEmail'), status = $('#socialStatus');
 let pending = null, busy = false;
 const active = () => registerMode && pending && !student && !admin;
 const passwordless = () => Boolean(active() && pending.verified);
 function message(el, value='', error=false){
  el.setAttribute('role',error?'alert':'status');
  el.textContent=value;
  el.hidden=!value;
 }
 function removeFlag(){
  const url=new URL(location.href);
  if(url.searchParams.has('social')){
   url.searchParams.delete('social');
   history.replaceState(history.state,'',url.href);
  }
 }
 function setCode(sent){
  $('#socialCodeRow').hidden=!sent;
  code.disabled=!sent;
  code.required=sent;
  code.value='';
  $('#socialSubmit').textContent=sent?'확인하고 계속하기':'인증번호 받기';
 }
 function restore(me){
  if(student||admin||config.review||local)return;
  const query=new URLSearchParams(location.search), result=query.get('social');
  if(!result)return;
  if(result==='continue' && query.get('page')==='signup' && me.social && config.socialProviders?.includes(me.social.provider)){
   pending=me.social;
   email.value=pending.email;
   setCode(pending.sent);
   if(pending.verified){
    signupVerifiedEmail=pending.email;
    $('#studentEmail').value=pending.email;
   }
   const target=viewForRoute(pending.target);
   if(studentPrivateViews.has(target))pendingStudentView=target;
   return;
  }
  removeFlag();
  if(result==='cancelled')message(status,'간편 로그인을 취소했어요.');
  else message(status,'간편 로그인을 완료하지 못했어요. 다시 시도하거나 이메일로 로그인해 주세요.',true);
 }
 function render(){
  const providers=!student&&!admin&&!local&&!config.review&&sessionReady ? config.socialProviders||[] : [];
  const continuing=!!active(), checking=continuing&&!pending.verified;
  // Providers open in the phone's browser, so their sign-in cannot return to the store app's own session.
  const inApp=isStudioNativeApp();
  choices.hidden=inApp||continuing||!providers.length;
  $('#socialAppNote').hidden=!inApp||continuing||!providers.length||registerMode;
  for(const button of buttons){
   const provider=button.dataset.social;
   button.hidden=!providers.includes(provider);
   button.disabled=busy||signupBusy||signupLinkBusy||studentSubmitting;
   const label=provider==='google'?'Google로':names[provider]+(registerMode?'로':'');
   button.setAttribute('aria-label',label+(registerMode?' 가입하기':' 로그인'));
  }
  $('#socialPending').hidden=!continuing;
  $('#socialLabel').textContent=continuing?names[pending.provider]+' 계정으로 계속하기':'';
  $('#socialCancel').disabled=busy||studentSubmitting;
  verify.hidden=!checking;
  $('#studentForm').hidden=checking;
  const fixedEmail=continuing&&pending.verified;
  $('#socialVerifiedEmail').hidden=!fixedEmail;
  $('#socialVerifiedEmail').textContent=fixedEmail?pending.email:'';
  $('#studentEmail').hidden=!!fixedEmail;
  $('#studentEmail').closest('div.full').classList.toggle('social-email-verified',!!fixedEmail);
  $('#authSwitch').hidden=continuing;
  if(checking)$('#authHeading').textContent='이메일 확인';
  else if(continuing)$('#authHeading').textContent='회원가입';
 }
 function reset(){
  pending=null;
  email.value='';
  setCode(false);
  message(status);
  removeFlag();
 }
 choices.addEventListener('click',async event=>{
  const provider=event.target.closest('[data-social]')?.dataset.social;
  if(!provider||busy||window.studioAuthActionPending)return;
  const target=studioRoutes[pendingStudentView]||new URLSearchParams(location.search).get('returnPage');
  busy=true;
  message(status);
  render();
  try{
   const result=await api('student/social/'+provider+'/start',{
    target, remember_login:!registerMode&&$('#rememberStudentLogin').checked
   });
   location.assign(result.url);
  }catch(err){message(status,err.message,true);}
  finally{busy=false;render();}
 });
 $('#socialCancel').onclick=async()=>{
  if(busy)return;
  busy=true;
  render();
  try{
   await api('student/social/cancel',{});
   reset();
   signupVerifiedEmail=signupWaitingEmail='';
   $('#studentEmail').value='';
   mode(true);
  }catch(err){message(status,err.message,true);}
  finally{busy=false;render();}
 };
 email.addEventListener('input',()=>{setCode(false);message(status);});
 code.addEventListener('input',()=>{code.value=code.value.replace(/\D/g,'').slice(0,6);});
 async function confirmEmail(send){
  if(!pending||busy||!email.reportValidity())return;
  const payload={ticket:pending.ticket,email:email.value.trim()};
  if(!send)payload.code=code.value;
  busy=true;
  message(status);
  email.readOnly=true;
  $('#socialSubmit').disabled=$('#socialResend').disabled=true;
  render();
  try{
   const result=await api('student/social/email',payload);
   if(send){
    setCode(true);
    message(status,'이메일로 보낸 인증번호를 10분 안에 입력해 주세요.');
    code.focus();
   }else if(result.target){
    location.replace('/?page='+encodeURIComponent(result.target));
   }else{
    pending.verified=true;
    pending.email=result.email;
    applySignupVerification(result);
    $('#studentForm').elements.name.focus();
   }
  }catch(err){message(status,err.message,true);}
  finally{
   email.readOnly=false;
   $('#socialSubmit').disabled=$('#socialResend').disabled=false;
   busy=false;
   render();
  }
 }
 verify.onsubmit=event=>{event.preventDefault();confirmEmail(code.disabled);};
 $('#socialResend').onclick=()=>confirmEmail(true);
 window.addEventListener('pageshow',event=>{
  if(event.persisted){busy=false;render();}
 });

 const settings=$('#socialSettings'), unlink=$('#socialUnlink'), feedback=$('#socialSettingsStatus');
 const closeUnlink=()=>{unlink.reset();unlink.hidden=true;delete unlink.dataset.provider;};
 unlink.querySelector('[type=button]').onclick=closeUnlink;
 async function profile(){
  settings.hidden=true;
  closeUnlink();
  message(feedback);
  if(!student||student.guest_trial||admin||local||config.review||!config.public||
     (window.studioStudentPreview&&!window.studioSampleSession))return;
  const owner=student.id;
  try{
   const info=await api('student/social/accounts',null,'GET',{noStore:true});
   if(student?.id!==owner||(!info.providers.length&&!window.studioSampleSession))return;
   const list=$('#socialLinked');
   list.replaceChildren();
   if(window.studioSampleSession){
    unlink.querySelector('label').hidden=true;
    unlink.querySelector('.tiny').textContent='샘플 연결만 해제돼요. 실제 계정은 그대로 유지돼요.';
    if(!info.providers.length)list.append(make('p','tiny','연결된 샘플 계정이 없어요.'));
   }
   for(const id of info.providers){
    const row=make('div','',names[id]);
    if(!info.needsPassword){
     const disconnect=button('연결 해제','link',()=>{
      closeUnlink();
      unlink.hidden=false;
      unlink.dataset.provider=id;
      unlink.querySelector('[type=submit]').textContent=names[id]+' 연결 해제';
      unlink.querySelector(window.studioSampleSession?'[type=submit]':'input').focus();
     });
     disconnect.setAttribute('aria-label',names[id]+' 연결 해제');
     row.append(disconnect);
    }
    list.append(row);
   }
   $('#socialSetPassword').hidden=!info.needsPassword;
   settings.hidden=false;
  }catch{ /* Keep the existing profile controls usable during an outage. */ }
 }
 $('#socialSetPassword').onclick=()=>{
  openRecovery('reset');
  $('#recoveryTitle').textContent='비밀번호 설정';
  $('#recoveryForm').elements.email.value=student.email;
 };
 unlink.onsubmit=async event=>{
  event.preventDefault();
  const submit=unlink.querySelector('[type=submit]');
  submit.disabled=true;
  try{
   if(window.studioSampleSession){
    const provider=unlink.dataset.provider;
    await api('student/social/unlink',{provider});
    await profile();
    message(feedback,names[provider]+' 샘플 연결을 해제했어요.');
    return;
   }
   await api('student/social/unlink',{provider:unlink.dataset.provider,password:unlink.querySelector('input').value});
   markSessionSigned(false);
   location.replace('/?page=login');
  }catch(err){message(feedback,err.message,true);}
  finally{unlink.reset();submit.disabled=false;}
 };
 return {restore,render,reset,passwordless,profile,ticket:()=>pending?.ticket};
})();
