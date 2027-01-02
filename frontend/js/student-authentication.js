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
// Spaces and capitals are saved as studio_nicknames.py saves them, so the hint shows the final name.
function renderSignupNickname(){
 const name=$('#signupNickname').value.normalize('NFKC').trim().replace(/\s+/g,'_').toLowerCase();
 $('#signupNicknameHint').textContent=name?'표시 이름: '+name+' · 이름은 비공개':'닉네임만 공개되고 이름은 비공개예요';
}
$('#signupNickname').addEventListener('input',renderSignupNickname);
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
for(let id of ['newNickname','newName','signupNicknameHint','newPhone','newBirthDate','registerConsent'])$('#'+id).classList.toggle('hidden',!details);$('#authPage').toggleAttribute('data-signup',details);$('#passwordHint').classList.toggle('hidden',!details||socialSignup);
$('#signupPasswordLabel').classList.toggle('hidden',socialSignup);
f.elements.password.disabled=socialSignup;
f.elements.nickname.required=details;f.elements.nickname.disabled=!details;if(details)renderSignupNickname();f.elements.name.required=details;f.elements.name.disabled=!details;f.elements.phone.required=phoneCheck;$('#signupPhoneOptional').hidden=phoneCheck;f.elements.phone.disabled=!details;if(!details)f.elements.birth_date.setCustomValidity('');f.elements.birth_date.required=details;f.elements.birth_date.disabled=!details;f.elements.birth_date.max=today();f.elements.code.required=false;f.elements.code.disabled=!phoneCheck;f.elements.consent.required=details;f.elements.consent.disabled=!details;const confirmPassword=details&&!socialSignup;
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
function mode(create){if(registerMode!==create){signupStatusEpoch++;if(!create){signupExistingCodeOpen=false;resetSignupPhone();$('#signupNickname').value='';}}registerMode=create;setStudentError('');$('#authHeading').textContent=create?'회원가입':'로그인';$('#authSubtitle').textContent=create?(signupPhoneRequired()?'이메일 및 휴대폰 인증':'이메일 인증'):'';$('#authSubtitle').hidden=!create;$('#signupToLogin').classList.toggle('hidden',!create);$('#loginToSignup').classList.toggle('hidden',create);$('#emailHelp').classList.toggle('hidden',create||!!config.review);$('#forgotPassword').classList.toggle('hidden',create);syncStudentLoginPreferences(create);syncSignupForm()}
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

