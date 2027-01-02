// Separate private, per-note conversations; no public board comments are used.
let qaNoteId=null,qaMode='',qaEpoch=0,qaInboxPage=1,qaInboxRows=[],qaRole='',qaPollBusy=false;
function qaIdentity(){return admin&&!student&&!config.review?'teacher':student&&!student.guest_trial&&!config.review?'student:'+student.id:''}
function qaAllowed(){return !!qaIdentity()}
async function qaRequest(path,data){
 if(!local)return api('studio/'+path,data);
 const identity=qaIdentity(),teacher=identity==='teacher';if(!identity)throw Error('먼저 로그인해 주세요.');
 const rows=extraRows(),notes=rows.filter(r=>r.kind==='note'),messages=rows.filter(r=>r.kind==='note_question');
 if(path==='note-inbox'){if(!teacher)throw Error('관리자 로그인 후 이용해 주세요.');const groups=new Map();for(const m of messages.sort((a,b)=>b.created-a.created)){const n=notes.find(r=>r.id===m.note_id&&r.owner===m.owner),owner=localStudents().find(r=>r.id===m.owner);if(!n||!owner)continue;let g=groups.get(n.id);if(!g){g={note_id:n.id,title:n.title||'Lesson notes',student_name:teacherStudentName(owner,localStudents()),latest:m.created,preview:m.text.slice(0,160),unread:0};groups.set(n.id,g)}if(m.sender==='student'&&!m.teacher_read)g.unread++}const threads=[...groups.values()];return {threads,unread:threads.reduce((s,g)=>s+g.unread,0)}}
 const id=data?.note_id||new URLSearchParams(path.split('?')[1]).get('note_id'),note=notes.find(r=>r.id===id&&(teacher||r.owner===student?.id));if(!note)throw Error('수업 일지를 찾을 수 없습니다.');const owner=localStudents().find(r=>r.id===note.owner);if(!owner)throw Error('Account not found.');const thread=messages.filter(r=>r.note_id===id&&r.owner===note.owner).sort((a,b)=>a.created-b.created);
 if(data){if(data.action==='read'){const field=teacher?'teacher_read':'student_read';extraSave(rows.map(r=>r.kind==='note_question'&&r.note_id===id&&r.owner===note.owner&&r.sender===(teacher?'student':'teacher')&&data.ids.includes(r.id)?{...r,[field]:true}:r))}else if(data.action==='send'){const text=String(data.text||'').trim();if(!text||text.length>3000||thread.length>=500||(teacher&&!thread.length))throw Error('메시지를 확인해 주세요.');extraSave([{id:demoUuid(),kind:'note_question',owner:note.owner,note_id:id,text,sender:teacher?'teacher':'student',teacher_read:teacher,student_read:!teacher,created:Date.now()/1000},...rows])}else throw Error('Invalid action.');return {ok:true}}
 return {note,student_name:teacher?teacherStudentName(owner,localStudents()):owner.name,messages:thread};
}
const teacherNoticeKinds=["signup", "booking", "purchase", "refund", "cancellation", "question", "contact", "review", "direct_message", "system_error"];const teacherNoticeKeys=teacherNoticeKinds.flatMap(k=>['email','push','web'].map(c=>k+'_'+c));const teacherQaDemoKey='blissful-teacher-question-preferences';let teacherQaDemo={email:false,push:false,devices:0,emailConfigured:true,emailReady:true,pushReady:true};
function teacherSessionRefused(error) {
 return error.httpStatus === 403 && (error.response?.code === 'teacher_session_required' ||
  ['Teacher sign-in required.', 'Admin sign-in required.', '관리자 로그인 후 이용해 주세요.'].includes(error.message));
}
async function teacherQaApi(path, data) {
 if (qaIdentity() !== 'teacher') throw Error('관리자 로그인 후 이용해 주세요.');
 if (local) {
  try { Object.assign(teacherQaDemo, JSON.parse(localStorage.getItem(teacherQaDemoKey) || '{}')); } catch {}
  if (path === 'question-notifications' && data) Object.assign(teacherQaDemo, data);
  if (path === 'question-push') teacherQaDemo.devices = data.disconnect ? 0 : 1;
  try { localStorage.setItem(teacherQaDemoKey, JSON.stringify(teacherQaDemo)); } catch {}
  return {...teacherQaDemo};
 }
 const id = teacherQaRequest;
 const endpoint = 'admin/' + path;
 try {
  return await api(endpoint, data);
 } catch (error) {
  if (!teacherSessionRefused(error) || !currentTeacherQaRequest(id)) throw error;
 }
 const me = await api('student/me');
 if (!currentTeacherQaRequest(id)) return;
 if (me?.teacher === false && Object.hasOwn(me, 'student')) {
  throw Object.assign(Error('이 브라우저에서 다시 로그인한 뒤 알림 설정을 열어 주세요.'), {teacherSessionMissing:true});
 }
 if (me?.teacher !== true || me.student !== null) throw Error('로그인 상태를 확인하지 못했습니다. 다시 시도해 주세요.');
 // Both endpoints reject a missing teacher session before reading or changing any settings.
 try {
  return await api(endpoint, data);
 } catch (error) {
  if (teacherSessionRefused(error)) throw Error('관리자 로그인은 확인했습니다. 알림 설정을 잠시 후 다시 시도해 주세요.');
  throw error;
 }
}
// Keep delivery readiness independent from saved channel preferences.
function paintTeacherQaAvailability(d){
 const count=Number(d.devices)||0;
 if(local){$('#teacherQaDevice').textContent='데모: 실제 알림은 발송되지 않습니다. · 연결된 기기 '+count+'개';return;}
 const email=!d.emailConfigured?'이메일 수신 주소가 설정되지 않았습니다.':d.emailReady?'이메일 발송 설정 완료':'이메일 발송 설정이 필요합니다.';
 const push=!d.pushReady?'휴대폰 알림 발송 설정이 필요합니다.':pushBrowserIssue()||(Notification.permission==='denied'?'이 기기의 알림 권한을 허용해 주세요.':'휴대폰 알림 발송 설정 완료');
 $('#teacherQaDevice').textContent=email+'\n'+push+'\n전체 연결된 기기 '+count+'개';
}
function paintTeacherQaPrefs(d){
 const f=$('#teacherQaPrefsForm');
 for(const key of teacherNoticeKeys)f.elements[key].checked=d.preferences?.[key]??(key==='question_email'?!!d.email:key==='question_push'?!!d.push:key.endsWith('_web'));
 paintTeacherQaAvailability(d);
}
let teacherQaRequest = 0;
function resetTeacherQaPanel() {
 ++teacherQaRequest;
 $('#teacherQaPrefsForm').reset();
 $('#teacherQaRetry').hidden = true;
 $('#teacherQaControls').disabled = true;
 $('#teacherQaLogin').hidden = true;
 $('#teacherQaDevice').textContent = '';
 $('#teacherQaStatus').textContent = '';
}
function currentTeacherQaRequest(id) {
 return id === teacherQaRequest && qaIdentity() === 'teacher';
}
async function runTeacherQaRequest(action, reading = false) {
 const controls = $('#teacherQaControls');
 if (qaIdentity() !== 'teacher' || (!reading && controls.disabled)) return;
 const id = ++teacherQaRequest;
 const current = () => currentTeacherQaRequest(id);
 controls.disabled = true;
 $('#teacherQaLogin').hidden = true;
 $('#teacherQaRetry').hidden = true;
 $('#teacherQaStatus').textContent = '';
 try {
  const message = await action(current);
  if (!current()) return;
  controls.disabled = false;
  $('#teacherQaStatus').textContent = message;
 } catch (error) {
  if (!current()) return;
  const loginRequired = error.teacherSessionMissing === true;
  controls.disabled = reading || loginRequired;
  if (controls.disabled) $('#teacherQaDevice').textContent = '';
  $('#teacherQaLogin').hidden = !loginRequired;
  $('#teacherQaRetry').hidden = !reading || loginRequired;
  $('#teacherQaStatus').textContent = error.message;
 }
}
function loadTeacherQaPrefs() {
 return runTeacherQaRequest(async current => {
  const data = await teacherQaApi('question-notifications');
  if (current()) paintTeacherQaPrefs(data);
  return '';
 }, true);
}
$('#teacherQaRetry').onclick = loadTeacherQaPrefs;
$('#teacherQaPrefsForm').onsubmit = event => {
 event.preventDefault();
 return runTeacherQaRequest(async current => {
  const preferences = Object.fromEntries(teacherNoticeKeys.map(key => [key, event.target.elements[key].checked]));
  const data = await teacherQaApi('question-notifications', {preferences});
  if (current()) paintTeacherQaPrefs(data);
  return '알림 설정을 저장했습니다.';
 });
};
function changeTeacherPush(connect) {
 return runTeacherQaRequest(async current => {
  let payload = connect ? {} : {disconnect:true};
  if (!local) {
   const sub = connect ? await connectBrowserPush(config) : await browserPushSubscription();
   if (!current()) return;
   if (!sub) throw Error('이 브라우저에 연결된 휴대폰 알림이 없습니다.');
   payload = connect ? sub.toJSON() : {disconnect:true, endpoint:sub.endpoint};
  }
  const device = await teacherQaApi('question-push', payload);
  if (!current()) return;
  // Older servers return only ok during rollout.
  const delivery = device?.devices == null ? await teacherQaApi('question-notifications') : device;
  if (current()) paintTeacherQaAvailability(delivery);
  if (!connect) return '이 기기의 관리자 알림 연결을 해제했습니다.';
  return local ? '데모 연결 완료. 실제 알림은 발송되지 않습니다.' : '기기 연결 완료. 원하는 휴대폰 알림을 선택하고 저장해 주세요.';
 });
}
$('#teacherQaConnect').onclick = () => changeTeacherPush(true);
$('#teacherQaDisconnect').onclick = () => changeTeacherPush(false);
function openTeacherMessageLink(){if(qaIdentity()==='teacher'&&new URLSearchParams(location.search).get('messages')==='1'){history.replaceState({},'',location.pathname);openQuestionInbox()}}
function qaTimestamp(t){return new Date(Number(t)*1000).toLocaleString('en-US',{month:'short',day:'numeric',year:'numeric',hour:'numeric',minute:'2-digit',timeZone:'Asia/Seoul'})}
let qaReadAt=-Infinity;
function syncQuestionNav(){const teacher=qaIdentity()==='teacher',nav=$('#teacherMessagesNav');$('#teacherReaderNav').hidden=!teacher;$('#teacherReaderNav').classList.toggle('hidden',!teacher);window.teacherReader?.syncIdentity();$('#teacherProfileNav').hidden=!teacher;$('#teacherProfileNav').classList.toggle('hidden',!teacher);nav.hidden=!teacher;nav.classList.toggle('hidden',!teacher);if(qaRole!==qaIdentity()){clearTeacherMessages();qaRole=qaIdentity();qaReadAt=-NAV_READ_GAP;qaEpoch++;qaNoteId=null;qaMode='';$('#qaMessages').replaceChildren();$('#qaNoteContent').replaceChildren();$('#qaAttachment').replaceChildren();$('#qaInboxList').replaceChildren();$('#qaForm').reset();if($('#noteQuestionDialog').open)$('#noteQuestionDialog').close()}if(!teacher)$('#teacherMessageBadge').hidden=true;else if(performance.now()-qaReadAt>=NAV_READ_GAP)refreshQuestionBadge();syncSiteNotices()}
function paintUnreadQuestions(unread){
 const count=Number(unread)||0,badge=$('#teacherMessageBadge');
 badge.textContent=String(count);badge.hidden=!count;
 $('#teacherMessagesNav').setAttribute('aria-label','Messages · '+count+' unread');
}
async function refreshQuestionBadge(){if(qaIdentity()!=='teacher'||qaPollBusy)return;qaPollBusy=true;qaReadAt=performance.now();const epoch=qaEpoch,listEpoch=teacherMsgListEpoch;try{const d=await qaRequest('note-inbox');if(qaIdentity()!=='teacher'||epoch!==qaEpoch||listEpoch!==teacherMsgListEpoch)return;paintUnreadQuestions(unreadMessages(d));if(teacherMessagesActive()){const rows=teacherMessageRows(d);if(JSON.stringify(rows)!==JSON.stringify(teacherMsgRows)){const before=teacherMsgRows;teacherMsgRows=rows;paintTeacherMessageThreads();refreshTeacherQuestion(before)}}if(qaMode==='inbox'&&$('#noteQuestionDialog').open&&epoch===qaEpoch){qaInboxRows=d.threads;paintQuestionInbox()}}catch{}finally{qaPollBusy=false}}
function paintQuestionInbox(){const el=$('#qaInboxList');el.replaceChildren();const batch=studioListPage(qaInboxRows,qaInboxPage,6);qaInboxPage=batch.page;if(!qaInboxRows.length)el.append(make('p','tiny','아직 학생의 질문이 없습니다.'));for(const r of batch.items){const b=button('','qa-thread'+(r.unread?' unread':''),()=>openQuestionConversation(r.note_id));const name=make('b','',r.student_name+(r.needs_reply?' · 답변 대기':'')+(r.unread?' · 새 질문 '+r.unread+'개':''));b.append(name,make('div','',r.title),make('div','tiny',r.preview),make('div','tiny',qaTimestamp(r.latest)));el.append(b)}studioPager($('#qaInboxPager'),batch,p=>{qaInboxPage=p;paintQuestionInbox()})}
async function openQuestionInbox(){return openTeacherMessages();}
async function openQuestionConversation(id,keepDraft=false){if(qaIdentity()==='teacher')return openTeacherMessages(id);if(!qaAllowed())return;const identity=qaIdentity(),teacher=identity==='teacher',epoch=++qaEpoch;qaMode='conversation';qaNoteId=id;$('#qaBack').hidden=!teacher;$('#qaInbox').hidden=true;$('#qaConversation').hidden=false;$('#qaConversation').style.display='';$('#qaConversation').classList.toggle('student-qa',false);$('#noteQuestionHeading').textContent=teacher?'Messages':'질문하기';setStudioNotice($('#qaStatus'),'불러오는 중…','info');$('#qaNoteTitle').textContent='';$('#qaStudentName').textContent='';$('#qaMessages').replaceChildren();$('#qaNoteContent').replaceChildren();$('#qaAttachment').replaceChildren();if(!keepDraft)$('#qaForm').reset();$('#qaCounter').textContent=$('#qaForm').elements.text.value.length+' / 3000';$('#qaSend').disabled=true;$('#qaInputLabel').firstChild.textContent=teacher?'학생에게 답변하기':'질문하기';$('#qaForm').elements.text.placeholder=teacher?'학생의 질문에 답변해 주세요.':'수업 일지에 관한 질문을 남겨 주세요.';$('#qaSend').textContent='보내기';if(!$('#noteQuestionDialog').open)$('#noteQuestionDialog').showModal();try{const d=await qaRequest('note-conversation?note_id='+encodeURIComponent(id));if(epoch!==qaEpoch||identity!==qaIdentity())return;$('#qaNoteTitle').textContent=d.note.title||'수업 일지';$('#qaStudentName').textContent=d.student_name;renderLessonBody($('#qaNoteContent'),d.note);if(d.note.attachment)$('#qaAttachment').append(lessonAttachmentActions(d.note.attachment,'lesson_note',{reference:{note_id:id},title:d.note.title,origin:notebookOrigin('lesson_note',id)}));const el=$('#qaMessages');if(!d.messages.length)el.append(make('p','tiny','아직 질문이 없습니다.'));for(const m of d.messages){const card=make('div','qa-message'+(m.sender==='teacher'?' teacher-message':''));const head=make('div','qa-message-head');head.append(make('span','',m.sender==='teacher'?'스튜디오':d.student_name),make('span','tiny',qaTimestamp(m.created)));if(!teacher&&m.sender==='teacher'&&!m.student_read)head.append(make('span','qa-new-label','새 답변'));card.append(head,make('p','',m.text));el.append(card)}el.scrollTop=el.scrollHeight;$('#qaSend').disabled=teacher&&!d.messages.length;setStudioNotice($('#qaStatus'));{const field=teacher?'teacher_read':'student_read',ids=d.messages.filter(m=>m.sender===(teacher?'student':'teacher')&&!m[field]).map(m=>m.id);if(ids.length)await qaRequest('note-conversation',{action:'read',note_id:id,ids});if(teacher)refreshQuestionBadge();refreshSiteNotices()}}catch(e){if(epoch===qaEpoch)setStudioNotice($('#qaStatus'),e.message,'error')}}
function questionButton(note){return button('질문 및 답변','secondary note-question-button',()=>openQuestionConversation(note.id))}

