// Member preferences and mobile/PWA controls. No private page or API is cached.
let currentStudioView='account';
const notificationKinds=["booking_reminder", "admin_change_reminder", "slot_notice", "lesson_note_notice", "lesson_reply_notice", "student_board_notice", "beatitudes_notice", "comment_reply_notice", "payment_notice", "refund_notice", "renewal_reminder", "review_available_notice", "review_gift_notice", "review_gift_select_notice", "promotion_notice", "garden_growth_notice", "material_notice", "contact_reply_notice", "direct_message_notice", "exam_comment_notice"];const notificationKeys=notificationKinds.flatMap(k=>[k+'_email',k+'_push',k+'_web']);const profileNoticeKeys=notificationKeys.filter(k=>!k.startsWith('slot_notice_'));function notificationValue(r,key){if(r[key]!=null)return !!r[key];if(key.endsWith('_web'))return !['slot_notice_web','promotion_notice_web'].includes(key);const kind=key.replace(/_(email|push|web)$/,'');return !!r[kind]&&(key.endsWith('_email')?r.email_notifications!==false&&r.email_notifications!==0:!!r.push_notifications)}
function renderNotificationSettings(){const card=$('#notificationCard'),allowed=!!student&&!admin&&!student.guest_trial;const panel=$('#profileNotifications'),tab=$('#profile [data-profile-pane=notifications]');
 card.hidden=panel.hidden=!allowed;
 if(tab)tab.hidden=!allowed;
 if(!allowed)return;
 const f=$('#notificationForm');for(const key of profileNoticeKeys){f.elements[key].checked=key==='review_gift_select_notice_web'||notificationValue(student,key);f.elements[key].disabled=!!config.review||key==='review_gift_select_notice_web';}$('#notificationSave').disabled=!!config.review;setStudioNotice($('#notificationStatus'));
 if(window.studioSampleSession){
  $('#notificationAvailability').textContent='샘플 화면에서만 저장되며 알림은 발송되지 않아요.';
  $('#pushConnect').disabled=false;
  $('#pushDeviceStatus').textContent=student.sampleDeviceConnected?'샘플 기기가 연결되었습니다.':'실제 기기를 연결하지 않고 체험할 수 있어요.';
  return;
 }
 $('#notificationAvailability').textContent=config.review?'결제 심사용 화면에서는 알림 설정을 확인할 수 있으며 실제 저장 및 발송은 정식 운영에서 가능합니다.':local?'데모: 설정만 저장되며 실제 알림은 발송되지 않습니다.':config.notificationsEnabled?'정기 발송 작업이 활성화되면 선택한 알림을 받아요.':'서버의 자동 알림 발송이 아직 활성화되지 않았습니다.';$('#pushConnect').disabled=!!config.review||(!local&&!config.pushEnabled);$('#pushDeviceStatus').textContent=config.review?'심사용 화면에서는 기기를 연결하지 않습니다.':local?'데모에서는 실제 기기에 연결하지 않습니다.':config.pushEnabled?'기기마다 알림을 허용하고 연결해 주세요.':'서버의 휴대폰 알림 설정이 필요합니다.';if(!local&&!config.review&&config.pushEnabled)updatePushDeviceStatus()}

// Presentation/capability marker only; server authorization never depends on user agent.
function isStudioNativeApp(){return /\bBlissfulStudioApp\//.test(navigator.userAgent||'')}
// Passes are sold on the website only. The app shows what a member holds and never
// links to a payment, so every purchase route has a view of the member's own records.
function studioAppView(id,lookup=''){
 if(!isStudioNativeApp())return id;
 if(id==='guestTrialPage'&&!lookup)return 'account';
 return {checkout:'passes',orderReceived:'purchaseHistory'}[id]||id;
}
if(isStudioNativeApp()){
 document.documentElement.classList.add('studio-app');
 $('#aboutTrialStart').toggleAttribute('data-web-purchase',true);
 for(const label of document.querySelectorAll('[data-app-label]'))label.textContent=label.dataset.appLabel;
}
// The browser capability check is shared by member and teacher push settings.
function pushBrowserIssue(settings=typeof config==='undefined'?{}:config){
 if(isStudioNativeApp())return settings.nativePushEnabled?'앱 설정에서 수업·숙제 알림을 연결해 주세요.':'앱 푸시 알림은 준비 중입니다. 웹사이트 알림 또는 이메일을 이용해 주세요.';
 if(!window.isSecureContext)return '보안 연결(HTTPS)에서 휴대폰 알림을 이용해 주세요.';
 if(!('serviceWorker' in navigator)||!('PushManager' in window)||!('Notification' in window))return '이 브라우저는 휴대폰 알림을 지원하지 않습니다. 아이폰은 홈 화면에 추가한 앱에서 이용해 주세요.';
 return '';
}
function vapidBytes(value){const raw=atob(value.replace(/-/g,'+').replace(/_/g,'/')+'='.repeat((4-value.length%4)%4));return Uint8Array.from(raw,c=>c.charCodeAt(0))}
// Browser registration is shared; account-specific authorization remains in callers.
async function connectBrowserPush(settings){
 if(!settings.pushEnabled)throw Error('서버의 휴대폰 알림 발송 설정이 아직 완료되지 않았습니다.');
 const issue=pushBrowserIssue(settings);if(issue)throw Error(issue);
 if(await Notification.requestPermission()!=='granted')throw Error('기기 또는 브라우저 설정에서 알림을 허용해 주세요.');
 const reg=await navigator.serviceWorker.register('/service-worker.js',{scope:'/'});
 await navigator.serviceWorker.ready;
 return await reg.pushManager.getSubscription()||await reg.pushManager.subscribe({userVisibleOnly:true,applicationServerKey:vapidBytes(settings.pushPublicKey)});
}
async function updatePushDeviceStatus(){const owner=student?.id;try{const issue=pushBrowserIssue();if(issue){if(student?.id===owner)$('#pushDeviceStatus').textContent=issue;return}const sub=await browserPushSubscription();if(student?.id===owner)$('#pushDeviceStatus').textContent=Notification.permission==='denied'?'기기 또는 브라우저 설정에서 알림을 허용해 주세요.':sub?'이 브라우저에 알림 구독 정보가 있습니다. 연결 버튼으로 현재 계정과 연결할 수 있어요.':'아직 연결되지 않았습니다.'}catch{}}
$('#pushConnect').onclick=async()=>{if(!student||admin||student.guest_trial||config.review)return;const owner=student.id,b=$('#pushConnect'),status=$('#pushDeviceStatus');
 if(window.studioSampleSession){
  await api('student/push-subscription',{sample:true});
  if(student?.id!==owner)return;
  student.sampleDeviceConnected=true;
  status.textContent='샘플 기기가 연결되었습니다.';
  return;
 }
 b.disabled=true;try{if(local){status.textContent='데모 연결 완료 · 원하는 알림별 수신 방식을 선택하고 저장해 주세요.';return}const sub=await connectBrowserPush(config);if(student?.id!==owner)throw Error('다시 로그인해 주세요.');await api('student/push-subscription',sub.toJSON());if(student?.id!==owner)return;status.textContent='이 기기에 연결되었습니다. 원하는 알림별 수신 방식을 선택하고 저장해 주세요.'}catch(e){if(student?.id===owner)status.textContent=e.message}finally{b.disabled=false}};
$('#notificationForm').onsubmit=async e=>{e.preventDefault();if(!student||admin||student.guest_trial||config.review)return;const owner=student.id,f=e.target,btn=$('#notificationSave'),status=$('#notificationStatus'),x=Object.fromEntries(profileNoticeKeys.map(key=>[key,f.elements[key].checked]));x.scope='profile';btn.disabled=true;setStudioNotice(status);try{if(!await persistMemberNotificationPreferences(owner,x))return;
 if(window.studioSampleSession){
  setStudioNotice(status,'샘플 알림 설정을 저장했습니다.','success');
  return;
 }
 if(!local){if(!notificationKinds.some(k=>notificationValue(student,k+'_push'))&&'serviceWorker' in navigator){try{const sub=await browserPushSubscription();if(sub)await sub.unsubscribe()}catch{}}}if(student?.id===owner)setStudioNotice(status,'알림 설정을 저장했습니다.'+(notificationKinds.some(k=>notificationValue(student,k+'_push'))&&!local?' 휴대폰 알림을 받으려면 이 기기를 연결해 주세요.':''),'success')}catch(err){if(student?.id===owner)setStudioNotice(status,err.message,'error')}finally{btn.disabled=false}};
async function logoutPushDevice(){try{if('serviceWorker' in navigator){const sub=await browserPushSubscription();if(sub){const endpoint=sub.endpoint;await sub.unsubscribe();return endpoint}}}catch{}return null}
function syncMobileNav(){
 // The banner provides Home for visitors. Keep header roles independent of app installation.
 document.body.classList.toggle('mobile-member',!config.review&&!!student&&!student.guest_trial&&!admin);
 document.body.classList.toggle('mobile-visitor',!config.review&&!student&&!admin);
 const installed=isStudioNativeApp()||window.matchMedia('(display-mode: standalone)').matches||navigator.standalone===true;
 $('#installApp').hidden=!!admin||!!config.review||!!publicPage?.review||installed||!!student?.guest_trial;
 if($('#installApp').hidden)$('#installHint').classList.add('hidden');
 window.StudioNativeBridge?.sync();
}
window.addEventListener('appinstalled',()=>{$('#installApp').hidden=true;$('#installHint').classList.add('hidden')});
$('#installApp').onclick=()=>{const hint=$('#installHint');hint.textContent=local?'실제 웹사이트를 브라우저에서 열어 주세요.':'휴대폰 브라우저의 메뉴(⋮) 또는 공유 버튼에서 ‘홈 화면에 추가’를 선택해 주세요.';hint.classList.toggle('hidden');};
window.addEventListener('pageshow',e=>{if(!local&&e.persisted)location.reload()});
function setupStudioPwa(){if(isStudioNativeApp()||window.studioStudentPreview||window.studioMockExam||publicPage?.review||local||config.review||location.pathname.startsWith('/review')||location.pathname==='/studio')return;if('serviceWorker' in navigator&&window.isSecureContext)navigator.serviceWorker.register('/service-worker.js',{scope:'/'}).catch(()=>{});}


