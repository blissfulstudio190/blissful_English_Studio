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
function syncQuestionNav(){const teacher=qaIdentity()==='teacher',nav=$('#teacherMessagesNav');$('#teacherReaderNav').hidden=!teacher;$('#teacherReaderNav').classList.toggle('hidden',!teacher);window.teacherReader?.syncIdentity();$('#teacherProfileNav').hidden=!teacher;$('#teacherProfileNav').classList.toggle('hidden',!teacher);nav.hidden=!teacher;nav.classList.toggle('hidden',!teacher);if(qaRole!==qaIdentity()){clearTeacherMessages();qaRole=qaIdentity();qaEpoch++;qaNoteId=null;qaMode='';$('#qaMessages').replaceChildren();$('#qaNoteContent').replaceChildren();$('#qaAttachment').replaceChildren();$('#qaInboxList').replaceChildren();$('#qaForm').reset();if($('#noteQuestionDialog').open)$('#noteQuestionDialog').close()}if(teacher)refreshQuestionBadge();else $('#teacherMessageBadge').hidden=true;syncSiteNotices()}
function paintUnreadQuestions(unread){
 const count=Number(unread)||0,badge=$('#teacherMessageBadge'),today=$('#teacherTodayUnread');
 badge.textContent=String(count);badge.hidden=!count;
 if(today)today.textContent=String(count);
 $('#teacherMessagesNav').setAttribute('aria-label','Messages · '+count+' unread');
}
async function refreshQuestionBadge(){if(qaIdentity()!=='teacher'||qaPollBusy)return;qaPollBusy=true;const epoch=qaEpoch,listEpoch=teacherMsgListEpoch;try{const d=await qaRequest('note-inbox');if(qaIdentity()!=='teacher'||epoch!==qaEpoch||listEpoch!==teacherMsgListEpoch)return;paintUnreadQuestions(d.unread);if(teacherMessagesActive()){const rows=d.threads||[];if(JSON.stringify(rows)!==JSON.stringify(teacherMsgRows)){teacherMsgRows=rows;paintTeacherMessageThreads()}}if(qaMode==='inbox'&&$('#noteQuestionDialog').open&&epoch===qaEpoch){qaInboxRows=d.threads;paintQuestionInbox()}}catch{}finally{qaPollBusy=false}}
function paintQuestionInbox(){const el=$('#qaInboxList');el.replaceChildren();const batch=studioListPage(qaInboxRows,qaInboxPage,6);qaInboxPage=batch.page;if(!qaInboxRows.length)el.append(make('p','tiny','아직 학생의 질문이 없습니다.'));for(const r of batch.items){const b=button('','qa-thread'+(r.unread?' unread':''),()=>openQuestionConversation(r.note_id));const name=make('b','',r.student_name+(r.needs_reply?' · 답변 대기':'')+(r.unread?' · 새 질문 '+r.unread+'개':''));b.append(name,make('div','',r.title),make('div','tiny',r.preview),make('div','tiny',qaTimestamp(r.latest)));el.append(b)}studioPager($('#qaInboxPager'),batch,p=>{qaInboxPage=p;paintQuestionInbox()})}
async function openQuestionInbox(){return openTeacherMessages();}
async function openQuestionConversation(id,keepDraft=false){if(qaIdentity()==='teacher')return openTeacherMessages(id);if(!qaAllowed())return;const identity=qaIdentity(),teacher=identity==='teacher',epoch=++qaEpoch;qaMode='conversation';qaNoteId=id;$('#qaBack').hidden=!teacher;$('#qaInbox').hidden=true;$('#qaConversation').hidden=false;$('#qaConversation').style.display='';$('#qaConversation').classList.toggle('student-qa',false);$('#noteQuestionHeading').textContent=teacher?'Messages · 질문과 수업 일지':'질문하기';setStudioNotice($('#qaStatus'),'불러오는 중…','info');$('#qaNoteTitle').textContent='';$('#qaStudentName').textContent='';$('#qaMessages').replaceChildren();$('#qaNoteContent').replaceChildren();$('#qaAttachment').replaceChildren();if(!keepDraft)$('#qaForm').reset();$('#qaCounter').textContent=$('#qaForm').elements.text.value.length+' / 3000';$('#qaSend').disabled=true;$('#qaInputLabel').firstChild.textContent=teacher?'학생에게 답변하기':'질문하기';$('#qaForm').elements.text.placeholder=teacher?'학생의 질문에 답변해 주세요.':'수업 일지에 관한 질문을 남겨 주세요.';$('#qaSend').textContent='보내기';if(!$('#noteQuestionDialog').open)$('#noteQuestionDialog').showModal();try{const d=await qaRequest('note-conversation?note_id='+encodeURIComponent(id));if(epoch!==qaEpoch||identity!==qaIdentity())return;$('#qaNoteTitle').textContent=d.note.title||'수업 일지';$('#qaStudentName').textContent=d.student_name;renderLessonBody($('#qaNoteContent'),d.note);if(d.note.attachment)$('#qaAttachment').append(lessonAttachmentActions(d.note.attachment,'lesson_note',{title:d.note.title,origin:notebookOrigin('lesson_note',id)}));const el=$('#qaMessages');if(!d.messages.length)el.append(make('p','tiny','아직 질문이 없습니다.'));for(const m of d.messages){const card=make('div','qa-message'+(m.sender==='teacher'?' teacher-message':''));const head=make('div','qa-message-head');head.append(make('span','',m.sender==='teacher'?'스튜디오':d.student_name),make('span','tiny',qaTimestamp(m.created)));if(!teacher&&m.sender==='teacher'&&!m.student_read)head.append(make('span','qa-new-label','새 답변'));card.append(head,make('p','',m.text));el.append(card)}el.scrollTop=el.scrollHeight;$('#qaSend').disabled=teacher&&!d.messages.length;setStudioNotice($('#qaStatus'));{const field=teacher?'teacher_read':'student_read',ids=d.messages.filter(m=>m.sender===(teacher?'student':'teacher')&&!m[field]).map(m=>m.id);if(ids.length)await qaRequest('note-conversation',{action:'read',note_id:id,ids});if(teacher)refreshQuestionBadge();refreshSiteNotices()}}catch(e){if(epoch===qaEpoch)setStudioNotice($('#qaStatus'),e.message,'error')}}
function questionButton(note){return button('질문 및 답변','secondary note-question-button',()=>openQuestionConversation(note.id))}

// Private student annotations on the teacher's published text (never edit the teacher's note).
const lessonSelections=new WeakMap();
function lessonSelection(root){const sel=window.getSelection();if(!sel||sel.isCollapsed||!sel.rangeCount)return null;const range=sel.getRangeAt(0);if(!root.contains(range.startContainer)||!root.contains(range.endContainer))return null;const prefix=range.cloneRange();prefix.selectNodeContents(root);prefix.setEnd(range.startContainer,range.startOffset);const start=prefix.toString().length,end=start+range.toString().length;return end>start?{start,end,text:range.toString()}:null}
document.addEventListener('selectionchange',()=>{const sel=window.getSelection();const root=sel?.anchorNode?.parentElement?.closest('.student-annotatable');if(root){const r=lessonSelection(root);if(r)lessonSelections.set(root,r)}});
function lessonTextRevision(text){let h=2166136261;for(let i=0;i<text.length;i++)h=Math.imul(h^text.charCodeAt(i),16777619);return text.length+':'+(h>>>0).toString(16)}
function paintLessonAnnotations(root,original,marks){root.replaceChildren(...Array.from(original.childNodes).map(n=>n.cloneNode(true)));const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);let offset=0;const nodes=[];while(walker.nextNode()){const node=walker.currentNode;nodes.push({node,start:offset,end:offset+node.length});offset+=node.length}for(const {node,start,end} of nodes){const overlaps=marks.filter(m=>m.start<end&&m.end>start);if(!overlaps.length)continue;const cuts=[...new Set([start,end,...overlaps.flatMap(m=>[Math.max(start,m.start),Math.min(end,m.end)])])].sort((a,b)=>a-b),frag=document.createDocumentFragment();for(let i=0;i<cuts.length-1;i++){const l=cuts[i],r=cuts[i+1],text=node.data.slice(l-start,r-start),active=overlaps.filter(m=>m.start<=l&&m.end>=r);if(!active.length){frag.append(document.createTextNode(text));continue}const span=make('span','student-mark'+(active.some(m=>m.type==='highlight')?' student-highlight':'')+(active.some(m=>m.type==='underline')?' student-underline':''),text);frag.append(span)}node.replaceWith(frag)}}
function mountLessonAnnotation(card,root,n,saved){if(!root||!n.id)return;const owner=student.id,original=root.cloneNode(true),text=root.textContent,revision=lessonTextRevision(text);let marks=saved?.revision===revision&&Array.isArray(saved.marks)?saved.marks.filter(m=>m.start>=0&&m.end<=text.length):[];root.classList.add('student-annotatable');const toolbar=make('div','lesson-annotation-toolbar'),status=make('p','tiny lesson-annotation-status');status.setAttribute('role','status');let busy=false;
 const select=()=>lessonSelection(root)||lessonSelections.get(root);const clear=()=>{lessonSelections.delete(root);window.getSelection()?.removeAllRanges()};
 async function change(type){if(busy||student?.id!==owner||!canUseVocabulary())return;const r=select();if(!r){setStudioNotice(status,'먼저 문구를 선택해 주세요.','error');return}let next;if(type==='remove'){next=marks.flatMap(m=>m.end<=r.start||m.start>=r.end?[m]:[...(m.start<r.start?[{...m,end:r.start}]:[]),...(m.end>r.end?[{...m,start:r.end}]:[])])}else{next=[...marks.filter(m=>!(m.type===type&&m.start===r.start&&m.end===r.end)),{start:r.start,end:r.end,type}]};if(next.length>200){setStudioNotice(status,'표시는 최대 200개까지 저장할 수 있어요.','error');return}busy=true;try{if(local){const rows=extraRows(),old=rows.find(x=>x.kind==='lesson_annotation'&&x.owner===owner&&x.note_id===n.id);extraPut(rows,'lesson_annotation',owner,{note_id:n.id,revision,marks:next},old?.id)}else await api('studio/action',{action:'lesson_annotation',note_id:n.id,revision,marks:next});if(student?.id!==owner)return;marks=next;clear();paintLessonAnnotations(root,original,marks);setStudioNotice(status)}catch(e){setStudioNotice(status,e.message,'error')}finally{busy=false}}
 for(const [label,action,icon] of [['형광펜',()=>change('highlight'),'highlight'],['밑줄',()=>change('underline'),'type'],['표시 지우기',()=>change('remove'),'eraser']]){const b=studyIcon(button(label,'secondary',action),icon);b.addEventListener('pointerdown',e=>{const r=lessonSelection(root);if(r)lessonSelections.set(root,r);if(e.pointerType==='mouse')e.preventDefault()});toolbar.append(b)}root.before(toolbar);wrapStudyEditingToolbar(toolbar);root.after(status);paintLessonAnnotations(root,original,marks)
}

function mountLessonNoteSpeech(parent,n,label,body){
 const roots=[...body.querySelectorAll('[data-lesson-speech]')];
 const text=roots.map(root=>root.innerText||root.textContent).join('\n\n').trim();
 if(!text)return;
 const english=scrapEnglish(text);
 const tools=passagePractice(label,roots,{
  reader:{seek:true,externalReadingSize:true,settings:n.text?.trim()?()=>[studyTextReaderButton(n.title,n.text,notebookOrigin('lesson_note',n.id))]:null},
  shadowing:!!english,shadowText:english,seek:true,externalReadingSize:true
 });
 tools.classList.add('lesson-note-speech');
 parent.append(notebookSelectionTools(roots,notebookOrigin('lesson_note',n.id)),tools);
}
// The student's version is stored apart from the original. Marks are drawn from
// both texts and never saved: kept + added = after, kept + removed = before.
function lessonTextChanges(before,after){
    const tokens=text=>text.match(/\s+|[\p{L}\p{M}\p{N}'’]+|[^\s]/gu)||[],a=tokens(before),b=tokens(after),changes=[];
    const add=(type,text)=>{if(!text)return;const last=changes.at(-1);if(last?.type===type)last.text+=text;else changes.push({type,text})};
    let start=0,left=a.length,right=b.length;
    while(start<left&&start<right&&a[start]===b[start])start++;
    while(left>start&&right>start&&a[left-1]===b[right-1]){left--;right--}
    add('same',a.slice(0,start).join(''));
    const old=a.slice(start,left),next=b.slice(start,right);
    // Mark a very large rewrite as one passage instead of blocking the page.
    if(old.length*next.length>6000000){add('del',old.join(''));add('ins',next.join(''))}
    else{
        const rows=Array.from({length:old.length+1},()=>new Uint16Array(next.length+1));
        for(let i=old.length-1;i>=0;i--)for(let j=next.length-1;j>=0;j--)rows[i][j]=old[i]===next[j]?rows[i+1][j+1]+1:Math.max(rows[i+1][j],rows[i][j+1]);
        let i=0,j=0;
        while(i<old.length||j<next.length){
            if(i<old.length&&j<next.length&&old[i]===next[j]){add('same',old[i]);i++;j++}
            else if(j===next.length||(i<old.length&&rows[i+1][j]>=rows[i][j+1]))add('del',old[i++]);
            else add('ins',next[j++]);
        }
    }
    add('same',a.slice(left).join(''));
    return changes;
}
function lessonChangeBody(base,current){
    const body=make('div','lesson-change-body');
    for(const [key,label] of [['hw_previous','HW from previous class:'],['text',''],['hw_today',"HW from today's class:"]]){
        const before=(base[key]||'').replace(/\r\n?/g,'\n').trim(),after=(current[key]||'').replace(/\r\n?/g,'\n').trim();
        if(!before&&!after)continue;
        if(label)body.append(make('div','lesson-hw-label',label));
        const text=make('div','lesson-change-text');
        for(const change of lessonTextChanges(before,after))text.append(change.type==='same'?document.createTextNode(change.text):make(change.type,'',change.text));
        body.append(text);
    }
    return body;
}
function renderStudentLessonEdit(parent,n,saved,view='changes'){
    const section=make('section','card student-lesson-edit'),content=make('div'),status=make('p','message');
    status.setAttribute('role','status');
    section.append(make('h3','','내 수정본'),content,status);parent.append(section);
    let current=saved;
    const paint=()=>{
        disposeInlineStudy(content);content.replaceChildren();setStudioNotice(status);
        if(current){
            const base=current.base||n,bar=make('div','lesson-edit-views'),key=make('p','lesson-change-key');
            bar.setAttribute('role','group');bar.setAttribute('aria-label','수정본 보기');
            for(const [id,label] of [['changes','바꾼 부분'],['final','수정본만']]){
                const tab=button(label,'secondary',()=>{view=id;paint();content.querySelector('[data-edit-view="'+id+'"]').focus({preventScroll:true})});
                tab.dataset.editView=id;tab.setAttribute('aria-pressed',String(view===id));bar.append(tab);
            }
            if(current.updated)bar.append(make('span','lesson-edit-time','저장 · '+qaTimestamp(current.updated)));
            content.append(bar);
            if(current.base&&['text','hw_previous','hw_today'].some(field=>(current.base[field]||'').trim()!==(n[field]||'').trim()))
                content.append(make('p','lesson-edit-notice','이 수정본을 만든 뒤 원본이 바뀌었어요. 원본도 확인해 주세요.'));
            if(view==='changes'){
                const body=lessonChangeBody(base,current);
                key.append(make('ins','','추가한 부분'),make('del','','뺀 부분'));
                content.append(body.querySelector('ins,del')?key:make('p','tiny','원본과 다른 부분이 없어요.'),body);
            }else{
                const body=make('div','extra-text');renderLessonBody(body,current);content.append(body);
                mountLessonNoteSpeech(content,{...current,id:n.id},'My Edits',body);
            }
        }else content.append(make('p','tiny','일지를 내 방식대로 고쳐 보세요. 원본은 그대로 남고, 내 수정본은 따로 저장돼요.'));
        content.append(button(current?'이어서 수정하기':'일지 수정하기','secondary lesson-edit-open',edit));
    };
    function edit(){
        if(!canUseVocabulary())return;const owner=student.id;disposeInlineStudy(content);content.replaceChildren();
        const f=make('form','learning-form lesson-edit-form'),source=current||n;const fields={};
        for(const [key,label,max,rows] of [['hw_previous','HW from previous class:',4000,2],['text','Notes & feedback',8000,10],['hw_today',"HW from today's class:",4000,2]]){
            if(key!=='text'&&!source[key]&&!n[key])continue;
            const l=make('label','',label),t=make('textarea');t.name=key;t.maxLength=max;t.rows=rows;t.value=source[key]||'';l.append(t);f.append(l);fields[key]=t;
        }
        const save=submitButton('내 수정본 저장'),actions=make('div','board-actions');actions.append(save,button('취소','secondary',paint));
        f.append(make('p','tiny','원본은 바뀌지 않아요.'),actions);content.append(f);fields.text.focus();
        f.onsubmit=async e=>{e.preventDefault();if(!canUseVocabulary()||student.id!==owner)return;const values=Object.fromEntries(Object.entries(fields).map(([k,t])=>[k,t.value.trim()]));save.disabled=true;
            try{
                await api('studio/action',{action:'student_lesson_note_edit',note_id:n.id,...values});
                if(!section.isConnected||student?.id!==owner||!canUseVocabulary())return;
                const base=current?.base||(current?null:{text:n.text||'',hw_previous:n.hw_previous||'',hw_today:n.hw_today||''});
                current={...values,...(base?{base}:{}),updated:Date.now()/1000};view='changes';paint();setStudioNotice(status,'내 수정본을 따로 저장했어요.','success');
            }catch(err){if(section.isConnected)setStudioNotice(status,err.message,'error')}finally{save.disabled=false}};
    }
    paint();
}
// Text the teacher sized by hand follows the reader's size, keeping its proportion
// to the editor's 16px default. Oversized words stop growing before they overflow.
function scaleLessonText(root){
    const legacy=[10,13,16,18,24,32,48];
    for(const el of root?.querySelectorAll('[style*="font-size"],font[size]')||[]){
        const px=parseFloat(el.style.fontSize)||legacy[Number(el.getAttribute('size'))-1];
        if(!px||(el.style.fontSize&&!/px$/.test(el.style.fontSize)))continue;
        el.removeAttribute('size');
        el.style.fontSize='clamp(14px, calc(var(--study-reading-size, 22px) * '+px/16+'), '+Math.max(px,64)+'px)';
    }
}
// Keep the answer beside the note, or above it on a phone, and within the space left by the keyboard.
function fitLessonHomework(section){
    const viewport=window.visualViewport;
    const stop=()=>{window.removeEventListener('resize',fit);viewport?.removeEventListener('resize',fit)};
    function fit(){
        if(!section.isConnected){stop();return}
        const header=document.querySelector('body>header'),sticky=header&&['sticky','fixed'].includes(getComputedStyle(header).position);
        section.style.setProperty('--homework-top',(sticky?Math.round(header.getBoundingClientRect().height):0)+'px');
        section.style.setProperty('--homework-view',Math.round(viewport?.height||innerHeight)+'px');
    }
    window.addEventListener('resize',fit);viewport?.addEventListener('resize',fit);queueMicrotask(fit);
}
// The shared account preference sizes the note, both versions and the homework together.
function lessonTextSize(workspace){
    const size=studyReadingSizeControl(()=>[],{label:'수업 일지 글자 크기'}),select=size.element.querySelector('select');
    const apply=()=>workspace.style.setProperty('--study-reading-size',select.value+'px');
    select.addEventListener('change',apply);size.refresh();apply();
    return size.element;
}
// The response belongs to this exact lesson note; it never replaces the teacher's assignment.
function mountLessonHomework(parent,n,{teacher=false,homework=false,beside=false}={}){
    if(!n.id||!n.hw_today?.trim()||local||config.review||(!teacher&&!canUseVocabulary()))return;
    const identity=qaIdentity(),valid=()=>section.isConnected&&identity===qaIdentity();
    const section=make('details','lesson-homework'),summary=make('summary','','숙제하기');
    summary.dataset.actionIcon='edit'; section.append(summary);
    if(teacher){section.hidden=true;summary.textContent='학생 숙제';}
    const content=make('div','lesson-homework-content'),status=make('p','tiny');
    status.setAttribute('role','status');
    if(!teacher){
        const assignment=make('div','lesson-homework-assignment'),head=make('div','lesson-homework-assignment-head');
        head.append(make('span','','이번 숙제'));
        assignment.append(head,make('div','lesson-hw-text',n.hw_today));content.append(assignment);fitLessonHomework(section);
    }
    section.append(content,status);parent.append(section);
    let loaded=false,busy=false;
    const endpoint='learning/homework?note_id='+encodeURIComponent(n.id);
    async function load(){
        if(loaded||busy||!valid())return;busy=true;status.textContent='불러오는 중…';
        try{
            const data=await api(endpoint);
            if(!valid())return;
            loaded=true;status.textContent='';
            if(teacher){
                if(data.completed){const text=make('div','lesson-homework-answer',data.text);content.append(text);section.hidden=false;}
                return;
            }
            const form=make('form','lesson-homework-form'),label=make('label','','나의 숙제'),field=make('textarea');field.rows=5;field.maxLength=12000;field.value=data.text||'';field.placeholder='숙제를 작성하세요.';label.append(field);
            const controls=make('div','lesson-homework-actions'),save=button(data.completed?'수정 저장':'저장','secondary',()=>persist('save')),complete=button('숙제 완료','primary',()=>persist('complete'));
            save.dataset.actionIcon='save';complete.dataset.actionIcon='check';controls.append(save,complete);form.append(label,controls);form.onsubmit=e=>e.preventDefault();content.append(form,homeworkAcceptControl(n.id,data.accepted));
            let completed=data.completed,submitted=data.submitted_text||'',revision=data.updated??null,submitting=false;
            const note=activeStudentNote;
            const labels={not_started:'시작 전',in_progress:'작성 중',completed:'완료'};
            const paint=()=>{
                const state=completed?'completed':field.value.trim()?'in_progress':'not_started';
                summary.textContent='숙제 · '+labels[state];
                complete.hidden=completed&&field.value.trim()===submitted;complete.textContent=completed?'수정 제출':'숙제 완료';
                complete.disabled=!field.value.trim()||submitting||autosave.state().saving;
                save.disabled=submitting||autosave.state().saving||!autosave.dirty();
            };
            const send=async(action,value)=>{
                const result=await api('learning/homework',{action,note_id:n.id,text:value,expected_updated:revision});
                revision=result.updated;completed=result.completed;submitted=result.submitted_text||'';
                return result;
            };
            const autosave=StudioAutosave.create({initial:field.value,snapshot:()=>field.value,valid,write:value=>send('save',value),
                onState:state=>{if(!valid())return;status.textContent=state.error?'저장 실패 · '+state.error.message:state.failed?status.textContent:state.saving?'자동 저장 중…':state.dirty?'':'자동 저장됨';paint()}});
            async function persist(action){
                if(!valid()||submitting)return;
                if(action==='save'){await autosave.settle();return}
                if(!field.value.trim())return;
                submitting=true;field.readOnly=true;paint();status.textContent='';
                try{
                    if(!await autosave.settle()||!valid())return;
                    const value=field.value,result=await send('complete',value);
                    if(!valid())return;autosave.acknowledge(value);
                    status.textContent=result.awarded?'완료 · 정원 +1 pt':'숙제를 완료했습니다.';
                    void refreshGarden();void refreshLearningOverview();refreshSiteNotices();
                }catch(e){if(valid())status.textContent=e.message}
                finally{submitting=false;if(valid()){field.readOnly=false;paint()}}
            }
            field.addEventListener('input',()=>{autosave.schedule();paint()});
            const retryOnline=()=>{if(valid()&&autosave.dirty())void autosave.flush()};
            window.addEventListener('online',retryOnline);
            note.writer={
                pending:()=>submitting||autosave.dirty()||autosave.state().saving,
                busy:()=>submitting,settle:async()=>{if(autosave.state().saving&&!await autosave.flush())return false;return autosave.settle()},
                dispose(){window.removeEventListener('online',retryOnline);autosave.dispose()}
            };
            busy=false;paint();
            if(homework&&section.open){section.scrollIntoView({block:'nearest'});field.focus({preventScroll:true});}
        }catch(e){if(valid()){status.textContent=e.message;const retry=button('다시 시도','secondary',()=>{retry.remove();void load()});content.append(retry)}}
        finally{busy=false}
    }
    section.addEventListener('toggle',()=>{if(section.open)void load()});
    if(homework||beside||teacher){section.open=homework||beside;queueMicrotask(load)}
}
function noteWithQuestions(n,fallback,annotation,studentEdit,options={}){const workspace=make('div','lesson-homework-workspace');if(canUseVocabulary())mountLessonHomework(workspace,n,{...options,beside:n.homework_status!=='completed'&&matchMedia('(min-width:1240px)').matches});const card=make('div','card extra-item'),learner=canUseVocabulary();card.append(make('div','lesson-auto-heading',n.student_name&&n.lesson_date?defaultNoteTitle(n.student_name,n.lesson_date):fallback));if(n.title&&n.title!==card.firstChild.textContent)card.append(make('div','lesson-topic',n.title));const original=make('div','lesson-original-heading');original.append(make('h3','','원본'));if(learner)original.append(lessonTextSize(workspace.children.length?workspace:card));card.append(original);const body=make('div','extra-text');card.append(body);renderLessonBody(body,n);if(learner){scaleLessonText(body);mountLessonAnnotation(card,body.querySelector('.lesson-note-main'),n,annotation);mountLessonNoteSpeech(card,n,'Lesson Note',body);renderStudentLessonEdit(card,n,studentEdit,options.studentEdit&&studentEdit?'final':'changes')}if(n.attachment){
 const source={title:n.title,origin:notebookOrigin('lesson_note',n.id),targetPage:options.targetPage};
 card.append(lessonAttachmentActions(n.attachment,'lesson_note',source));
 if(Number.isInteger(options.targetPage)&&isReaderAttachment(n.attachment)&&canUseVocabulary())void openLessonAttachment(n.attachment,null,source);
}if(canUseVocabulary()){if(n.booking)card.append(button('수업 자료 보기','secondary',async()=>{if(!canUseVocabulary())return;if(await finishStudentHomework())await openMaterials('', '',null,n.booking)}))}if(qaAllowed())card.append(questionButton(n));if(!workspace.children.length)return card;workspace.append(card);return workspace}
$('#teacherMessagesNav').onclick=openQuestionInbox;$('#qaBack').onclick=openQuestionInbox;$('#qaClose').onclick=()=>$('#noteQuestionDialog').close();$('#qaRefresh').onclick=()=>qaMode==='inbox'?openQuestionInbox():qaNoteId&&openQuestionConversation(qaNoteId,true);$('#noteQuestionDialog').addEventListener('close',()=>{qaEpoch++;qaMode='';qaNoteId=null;$('#qaForm').reset();$('#qaMessages').replaceChildren();$('#qaNoteContent').replaceChildren();$('#qaAttachment').replaceChildren();$('#qaInboxList').replaceChildren();refreshQuestionBadge()});
$('#qaForm').onsubmit=async e=>{e.preventDefault();const id=qaNoteId,identity=qaIdentity(),epoch=qaEpoch,text=e.target.elements.text.value.trim();if(!id||!identity||!text)return;$('#qaSend').disabled=true;try{await qaRequest('note-conversation',{action:'send',note_id:id,text});notifyTeacherAttentionChanged();if(epoch!==qaEpoch||identity!==qaIdentity())return;e.target.reset();await openQuestionConversation(id);setStudioNotice($('#qaStatus'),identity==='teacher'?'답변을 보냈습니다.':'질문을 보냈습니다.','success')}catch(err){if(epoch===qaEpoch){setStudioNotice($('#qaStatus'),err.message,'error');$('#qaSend').disabled=false}}};

// Teacher inbox uses the existing authenticated Q&A API. Student Q&A stays in its dialog.
let teacherMsgRows=[],teacherMsgSelected='',teacherMsgPage=1,teacherMsgEpoch=0,teacherMsgListEpoch=0,teacherMsgSending=false;
function teacherMessagesActive(){return qaIdentity()==='teacher'&&currentStudioView==='teacherMessagesPage'}
function canLeaveTeacherReply(){if(!teacherMessagesActive())return true;if(teacherMsgSending){setStudioNotice($('#teacherMessageReplyStatus'),'답변을 전송하고 있어요.','info');return false}return !$('#teacherMessageReply').elements.text.value.trim()||confirm('작성 중인 답변을 지우고 이동할까요?')}
window.addEventListener('beforeunload',e=>{if(teacherMessagesActive()&&(teacherMsgSending||$('#teacherMessageReply').elements.text.value.trim())){e.preventDefault();e.returnValue=''}});
function clearTeacherMessages(){teacherMsgEpoch++;teacherMsgListEpoch++;teacherMsgRows=[];teacherMsgSelected='';teacherMsgPage=1;teacherMsgSending=false;$('#teacherMessageThreads').replaceChildren();$('#teacherMessagePager').replaceChildren();$('#teacherMessageSearch').value='';$('#teacherMessageUnreadOnly').checked=false;$('#teacherMessageAll').setAttribute('aria-pressed','true');$('#teacherMessageUnread').setAttribute('aria-pressed','false');$('#teacherMessageCount').textContent='';setStudioNotice($('#teacherMessageStatus'));setStudioNotice($('#teacherMessageReplyStatus'));$('#teacherMessageStudent').textContent='';$('#teacherMessageTitle').textContent='';$('#teacherMessageConversation').replaceChildren();$('#teacherMessageNote').replaceChildren();$('#teacherMessageAttachment').replaceChildren();$('#teacherMessageReply').reset();$('#teacherMessageReply').elements.text.readOnly=false;$('#teacherMessageCounter').textContent='0 / 3000';$('#teacherMessageSend').disabled=true;$('#teacherMessageDetail').classList.add('hidden');$('#teacherMessageEmpty').classList.remove('hidden')}
function paintTeacherMessageThreads(){if(!teacherMessagesActive())return;const q=$('#teacherMessageSearch').value.trim().toLowerCase(),only=$('#teacherMessageUnreadOnly').checked,list=$('#teacherMessageThreads');$('#teacherMessageAll').setAttribute('aria-pressed',String(!only));$('#teacherMessageUnread').setAttribute('aria-pressed',String(only));const rows=teacherMsgRows.filter(r=>(!only||r.unread)&&[r.student_name,r.title,r.preview].join(' ').toLowerCase().includes(q));const batch=studioListPage(rows,teacherMsgPage,8);teacherMsgPage=batch.page;list.replaceChildren();$('#teacherMessageCount').textContent=rows.length+'개 대화 · 새 질문 '+teacherMsgRows.reduce((sum,r)=>sum+(Number(r.unread)||0),0)+'개';if(!rows.length)list.append(make('p','tiny',teacherMsgRows.length?'검색 결과가 없습니다.':'아직 학생의 질문이 없습니다.'));for(const r of batch.items){const active=r.note_id===teacherMsgSelected,b=button('','teacher-list-row'+(r.unread?' unread':'')+(active?' selected':''),()=>selectTeacherMessage(r.note_id));b.setAttribute('aria-pressed',String(active));b.append(make('span','',r.student_name+(r.needs_reply?' · 답변 대기':'')+(r.unread?' · 새 질문 '+r.unread+'개':'')),make('span','',r.title),make('span','tiny',r.preview),make('span','tiny',qaTimestamp(r.latest)));list.append(b)}studioPager($('#teacherMessagePager'),batch,p=>{teacherMsgPage=p;paintTeacherMessageThreads()})}
async function loadTeacherMessageThreads(){if(!teacherMessagesActive())return;const epoch=++teacherMsgListEpoch;try{const d=await qaRequest('note-inbox');if(!teacherMessagesActive()||epoch!==teacherMsgListEpoch)return;teacherMsgRows=d.threads||[];paintTeacherMessageThreads();setStudioNotice($('#teacherMessageStatus'));paintUnreadQuestions(d.unread)}catch(e){if(teacherMessagesActive()&&epoch===teacherMsgListEpoch)setStudioNotice($('#teacherMessageStatus'),e.message,'error')}}
async function openTeacherMessages(id=''){if(qaIdentity()!=='teacher')return;if($('#noteQuestionDialog').open)$('#noteQuestionDialog').close();if(currentStudioView!=='teacherMessagesPage'){view('teacherMessagesPage');setStudioNotice($('#teacherMessageStatus'),'불러오는 중…')}const list=loadTeacherMessageThreads();if(id)await selectTeacherMessage(id);await list}
async function selectTeacherMessage(id,preserve=false){if(!teacherMessagesActive()||!id||teacherMsgSending)return;const f=$('#teacherMessageReply');if(id!==teacherMsgSelected&&!canLeaveTeacherReply())return;const keep=id===teacherMsgSelected;const epoch=++teacherMsgEpoch;teacherMsgSelected=id;paintTeacherMessageThreads();$('#teacherMessageEmpty').classList.add('hidden');$('#teacherMessageDetail').classList.remove('hidden');if(!keep){f.reset();$('#teacherMessageCounter').textContent='0 / 3000';$('#teacherMessageStudent').textContent='';$('#teacherMessageTitle').textContent='';$('#teacherMessageConversation').replaceChildren();$('#teacherMessageNote').replaceChildren();$('#teacherMessageAttachment').replaceChildren();$('#teacherMessageLesson').open=false}$('#teacherMessageSend').disabled=true;setStudioNotice($('#teacherMessageReplyStatus'),'불러오는 중…','info');try{const d=await qaRequest('note-conversation?note_id='+encodeURIComponent(id));if(!teacherMessagesActive()||epoch!==teacherMsgEpoch||id!==teacherMsgSelected)return;$('#teacherMessageStudent').textContent=d.student_name;$('#teacherMessageTitle').textContent=d.note.title||'Lesson notes · 수업일지';renderLessonBody($('#teacherMessageNote'),d.note);$('#teacherMessageAttachment').replaceChildren();if(d.note.attachment)$('#teacherMessageAttachment').append(lessonAttachmentActions(d.note.attachment,'lesson_note',{title:d.note.title}));const el=$('#teacherMessageConversation');el.replaceChildren();if(!d.messages.length)el.append(make('p','tiny','아직 학생의 질문이 없습니다.'));for(const m of d.messages){const box=make('div','teacher-msg-bubble'+(m.sender==='teacher'?' teacher-message':'')),head=make('div','teacher-msg-head');head.append(make('span','',m.sender==='teacher'?'스튜디오':d.student_name),make('span','tiny',qaTimestamp(m.created)));box.append(head,make('p','',m.text));el.append(box)}el.scrollTop=el.scrollHeight;$('#teacherMessageSend').disabled=!d.messages.length;setStudioNotice($('#teacherMessageReplyStatus'));const ids=d.messages.filter(m=>m.sender==='student'&&!m.teacher_read).map(m=>m.id);if(ids.length)await qaRequest('note-conversation',{action:'read',note_id:id,ids});if(teacherMessagesActive()&&epoch===teacherMsgEpoch){await loadTeacherMessageThreads();refreshSiteNotices()}}catch(e){if(teacherMessagesActive()&&epoch===teacherMsgEpoch)setStudioNotice($('#teacherMessageReplyStatus'),e.message,'error')}}
$('#teacherMessageSearch').oninput=$('#teacherMessageUnreadOnly').onchange=()=>{teacherMsgPage=1;paintTeacherMessageThreads()};
$('#teacherMessageAll').onclick=()=>setTeacherMessageFilter(false);$('#teacherMessageUnread').onclick=()=>setTeacherMessageFilter(true);
function setTeacherMessageFilter(only){$('#teacherMessageUnreadOnly').checked=only;teacherMsgPage=1;paintTeacherMessageThreads()}
$('#teacherMessageBack').onclick=()=>{if(!canLeaveTeacherReply())return;++teacherMsgEpoch;teacherMsgSelected='';$('#teacherMessageReply').reset();$('#teacherMessageDetail').classList.add('hidden');$('#teacherMessageEmpty').classList.remove('hidden');paintTeacherMessageThreads();$('#teacherMessageSearch').focus()};
$('#teacherMessagesRefresh').onclick=()=>{if(!teacherMessagesActive())return;if(teacherMsgSelected)selectTeacherMessage(teacherMsgSelected,true);else loadTeacherMessageThreads()};
$('#teacherMessageReply').elements.text.oninput=e=>$('#teacherMessageCounter').textContent=e.target.value.length+' / 3000';
$('#teacherMessageReply').onsubmit=async e=>{e.preventDefault();const id=teacherMsgSelected,epoch=teacherMsgEpoch,f=e.target,text=f.elements.text.value.trim();if(!teacherMessagesActive()||!id||!text||teacherMsgSending)return;teacherMsgSending=true;f.elements.text.readOnly=true;$('#teacherMessageSend').disabled=true;try{await qaRequest('note-conversation',{action:'send',note_id:id,text});notifyTeacherAttentionChanged();if(!teacherMessagesActive()||epoch!==teacherMsgEpoch)return;f.reset();f.elements.text.readOnly=false;$('#teacherMessageCounter').textContent='0 / 3000';teacherMsgSending=false;await selectTeacherMessage(id,true);if(teacherMessagesActive()&&teacherMsgSelected===id&&!$('#teacherMessageReplyStatus').textContent)setStudioNotice($('#teacherMessageReplyStatus'),'답변을 보냈습니다.','success')}catch(err){if(teacherMessagesActive()&&epoch===teacherMsgEpoch){setStudioNotice($('#teacherMessageReplyStatus'),err.message,'error');$('#teacherMessageSend').disabled=false}}finally{if(epoch===teacherMsgEpoch){teacherMsgSending=false;f.elements.text.readOnly=false}}};

// Lessons can end while the workspace stays open, without a notification arriving.
function refreshTeacherBadges(){
 if(qaIdentity()!=='teacher'||document.hidden)return;
 refreshQuestionBadge();
 teacherWorkspaceActions.refreshVisible();
}
setInterval(refreshTeacherBadges,30000);window.addEventListener('focus',refreshQuestionBadge);


let giftChoiceTarget=null;
let teacherNoticeRevision=null,teacherNoticeChecking=false;
let siteNoticeIdentity='',siteNoticeRows=[],siteNoticePage=1,siteNoticeBusy=false,siteNoticeGeneration=0,siteNoticeOpenPending=false,siteNoticeFilter='all',siteNoticeWrites=0,siteNoticeWriteVersion=0;
function localNoticeVisibility(identity,items,data){
 const key='blissful-dismissed-notices:'+identity;let dismissed=new Set();
 try{dismissed=new Set(JSON.parse(localStorage.getItem(key)||'[]'))}catch{}
 if(data?.action==='dismiss'||data?.action==='dismiss_all'){
  const wanted=new Set(data.ids||[]);
  for(const r of items)if(data.action==='dismiss_all'||wanted.has(r.id))dismissed.add(r.id);
  localStorage.setItem(key,JSON.stringify([...dismissed]));
 }
 const visible=items.filter(r=>!dismissed.has(r.id)).slice(0,100);
 return {items:visible,unread:visible.filter(r=>!r.read).length};
}
async function siteNoticeApi(data){if(!local)return api('studio/notification-center',data);const identity=qaIdentity(),teacher=identity==='teacher';if(!identity)throw Error('먼저 로그인해 주세요.');let rows=extraRows();const notes=rows.filter(r=>r.kind==='note');const field=teacher?'teacher_read':'student_read';const wanted=new Set(data?.ids||[]);if(data&&!data.action){rows=rows.map(m=>m.kind==='note_question'&&wanted.has('qa:'+m.id)&&m.sender===(teacher?'student':'teacher')&&notes.some(n=>n.id===m.note_id&&n.owner===m.owner&&(teacher||n.owner===student?.id))?{...m,[field]:teacher?data.read!==false:true}:m);extraSave(rows)}const items=rows.filter(m=>m.kind==='note_question'&&m.sender===(teacher?'student':'teacher')&&(teacher||m.owner===student?.id)&&notes.some(n=>n.id===m.note_id&&n.owner===m.owner)).map(m=>{const n=notes.find(n=>n.id===m.note_id);return {id:'qa:'+m.id,title:teacher?'새로운 수업 일지 질문':'수업 일지 질문에 답변이 도착했어요',detail:(teacher?(localStudents().find(u=>u.id===m.owner)?.name||'Member')+' · ':'')+(n.title||'Lesson notes'),created:m.created,read:!!m[field],target:'note',note_id:m.note_id}}).sort((a,b)=>b.created-a.created);return localNoticeVisibility(identity,items,data)}
function syncSiteNotices(){const identity=qaIdentity();$('#siteNoticeBar').hidden=!identity;if(siteNoticeIdentity!==identity){siteNoticeIdentity=identity;siteNoticeGeneration++;teacherNoticeRevision=null;siteNoticeOpenPending=false;siteNoticeRows=[];siteNoticePage=1;siteNoticeFilter='all';$('#siteNoticeCount').hidden=true;$('#siteNoticeList').replaceChildren();if($('#siteNoticeDialog').open)$('#siteNoticeDialog').close();if($('#giftChoiceDialog').open)$('#giftChoiceDialog').close();giftChoiceTarget=null}if(identity)refreshSiteNotices()}
function siteNoticeIcon(icon,label,action){
 const control=button('','site-notice-icon',action),glyph=make('span');
 control.setAttribute('aria-label',label);control.title=label;
 glyph.dataset.actionIcon=icon;glyph.setAttribute('aria-hidden','true');
 control.append(glyph);
 return control;
}
function siteNoticeTime(created){
 const date=new Date(Number(created)*1000),time=make('time','notice-time');
 if(!Number.isFinite(date.getTime()))return time;
 const {year,month,day,hour,minute}=seoulMinuteParts(date);
 const stamp=month+'.'+day+' '+hour+':'+minute;
 time.dateTime=date.toISOString();
 time.title=year+'.'+stamp;
 time.textContent=year===today().slice(0,4)?stamp:time.title;
 return time;
}
function paintSiteNotices(){
 const el=$('#siteNoticeList'),teacher=qaIdentity()==='teacher',unread=siteNoticeRows.filter(r=>!r.read).length;
 const filter=$('#siteNoticeFilter');filter.hidden=!teacher;filter.value=teacher?siteNoticeFilter:'all';
 $('#siteNoticeSummary').textContent='읽지 않은 알림 '+unread+'개';$('#siteNoticeReadAll').disabled=!unread||siteNoticeWrites>0||siteNoticeOpenPending;
 const deleteAll=$('#siteNoticeDeleteAll');deleteAll.hidden=false;deleteAll.disabled=!siteNoticeRows.length||siteNoticeWrites>0||siteNoticeOpenPending;
 const rows=teacher&&siteNoticeFilter==='unread'?siteNoticeRows.filter(r=>!r.read):siteNoticeRows;
 el.replaceChildren();const batch=studioListPage(rows,siteNoticePage,6);siteNoticePage=batch.page;
 if(!rows.length)el.append(make('p','tiny',teacher&&siteNoticeFilter==='unread'?'읽지 않은 알림이 없습니다.':'아직 알림이 없습니다.'));
 for(const r of batch.items){
  const row=make('div','site-notice-item'+(r.read?'':' unread'));
  const b=button('','site-notice-row',()=>openSiteNotice(r));
  const line=make('span','notice-line');
  line.append(siteNoticeTime(r.created),make('span','notice-title',r.title));
  b.append(line,make('span','notice-detail',r.detail));
  if(r.target==='gift_selection')b.append(make('span','tiny','선택 기한: '+giftDate(r.selection_expires)+' · 음료 선택하기 ›'));
  const disabled=siteNoticeWrites>0||siteNoticeOpenPending;
  const del=siteNoticeIcon('close',r.title+' 삭제',()=>dismissSiteNotices([r.id]));
  del.title='알림 삭제';
  del.disabled=disabled;
  const actions=make('div','site-notice-actions');
  actions.append(del);
  if(teacher){
   const label=r.read?'안 읽음 처리':'읽음 처리';
   const read=siteNoticeIcon(r.read?'mail':'check',r.title+' '+label,async()=>{if(qaIdentity()!=='teacher'||siteNoticeWrites||siteNoticeOpenPending)return;try{await markSiteNotices([r.id],!r.read);refreshQuestionBadge()}catch(e){setStudioNotice($('#siteNoticeStatus'),e.message,'error')}});
   read.disabled=disabled;actions.append(read);
  }
  row.append(b,actions);el.append(row);
 }
 studioPager($('#siteNoticePager'),batch,p=>{siteNoticePage=p;paintSiteNotices()});
}
function applySiteNotices(d){
 // Use the existing notice revision to invalidate counts without another polling timer.
 if(teacherNoticeRevision!=null&&d.revision!=null&&d.revision!==teacherNoticeRevision&&qaIdentity()==='teacher')
  notifyTeacherAttentionChanged();
 teacherNoticeRevision=d.revision??null;
 siteNoticeRows=d.items||[];
 noticePaymentApprovals(siteNoticeRows);
 const n=Number(d.unread)||0,b=$('#siteNoticeCount');
 b.textContent=n>99?'99+':String(n);
 b.hidden=!n;
 $('#siteNoticeBell').setAttribute('aria-label','알림 · 읽지 않은 알림 '+n+'개');
 if($('#siteNoticeDialog').open)paintSiteNotices();
}
async function checkTeacherNotices(){
 if(local||document.hidden||qaIdentity()!=='teacher'||teacherNoticeChecking||siteNoticeBusy||siteNoticeWrites||teacherNoticeRevision===null)return;
 const generation=siteNoticeGeneration;
 teacherNoticeChecking=true;
 try{
  const {revision}=await api('studio/notification-center?revision=1',null,'GET',{noStore:true});
  if(generation===siteNoticeGeneration&&qaIdentity()==='teacher'&&!document.hidden&&!siteNoticeWrites&&
     revision!=null&&revision!==teacherNoticeRevision)await refreshSiteNotices();
 }catch{
  // Keep the existing full refresh on focus and every 30 seconds as a fallback.
 }finally{teacherNoticeChecking=false}
}
async function refreshSiteNotices(){if(!qaIdentity()||siteNoticeBusy)return;siteNoticeBusy=true;const identity=qaIdentity(),gen=siteNoticeGeneration;const current=()=>identity===qaIdentity()&&gen===siteNoticeGeneration;try{const writesAtStart=siteNoticeWriteVersion;const d=await siteNoticeApi();if(!current()||siteNoticeWriteVersion!==writesAtStart||siteNoticeWrites>0)return;applySiteNotices(d);setStudioNotice($('#siteNoticeStatus'));if(siteNoticeOpenPending){siteNoticeOpenPending=false;const ids=(d.items||[]).filter(r=>!r.read).map(r=>r.id);if(ids.length){await markSiteNotices(ids);if(current())refreshQuestionBadge()}else if($('#siteNoticeDialog').open)paintSiteNotices()}}catch(e){if(current()){siteNoticeOpenPending=false;if($('#siteNoticeDialog').open){setStudioNotice($('#siteNoticeStatus'),e.message,'error');paintSiteNotices()}}}finally{siteNoticeBusy=false;if(qaIdentity()&&(!current()||siteNoticeOpenPending))refreshSiteNotices()}}
async function writeSiteNotices(data){const identity=qaIdentity();if(!identity||(!data.ids?.length&&data.action!=='dismiss_all'))return;const gen=siteNoticeGeneration;siteNoticeWrites++;siteNoticeWriteVersion++;if($('#siteNoticeDialog').open)paintSiteNotices();try{const d=await siteNoticeApi(data);if(identity===qaIdentity()&&gen===siteNoticeGeneration)applySiteNotices(d)}finally{siteNoticeWrites--;siteNoticeWriteVersion++;if($('#siteNoticeDialog').open)paintSiteNotices()}}
function markSiteNotices(ids,read=true){return writeSiteNotices({ids,read})}
async function dismissSiteNotices(ids,all=false){
 const identity=qaIdentity();if(!identity||siteNoticeWrites||siteNoticeOpenPending)return;
 if(all&&!confirm('모든 알림을 삭제할까요? 원본 기록은 유지됩니다.'))return;
 const dialog=$('#siteNoticeDialog'),list=$('#siteNoticeList');
 const index=[...list.children].indexOf(document.activeElement.closest('.site-notice-item'));
 try{await writeSiteNotices({ids,action:all?'dismiss_all':'dismiss'});if(identity===qaIdentity())setStudioNotice($('#siteNoticeStatus'),all?'모든 알림을 삭제했습니다.':'알림을 삭제했습니다.','success')}
 catch(e){if(identity===qaIdentity())setStudioNotice($('#siteNoticeStatus'),e.message,'error')}
 finally{
  // Repainting removes the focused button. Continue on a non-destructive target.
  if(dialog.open&&identity===qaIdentity()&&document.activeElement===document.body&&(all||index>=0)){
   const next=list.children[Math.min(index,list.children.length-1)];
   (next?.querySelector('.site-notice-row')||$('#siteNoticeClose')).focus();
  }
 }
}
const siteNoticeDeleteAll=siteNoticeIcon('trash','전체 삭제',()=>dismissSiteNotices([],true));siteNoticeDeleteAll.id='siteNoticeDeleteAll';siteNoticeDeleteAll.hidden=true;$('#siteNoticeReadAll').after(siteNoticeDeleteAll);
async function openSiteNotice(row) {
 const identity = qaIdentity(), target = row.target;
 try {
  if (target === 'gift_selection') {
   if (identity.startsWith('student:')) openGiftChoice(row);
   return;
  }
  if (target === 'note' && identity !== 'teacher') {
   $('#siteNoticeDialog').close();
   view('myLessons');
   selectMyLessonTab('vocab');
   await openQuestionConversation(row.note_id);
   if (!row.id.startsWith('qa:') && identity === qaIdentity()) await markSiteNotices([row.id]);
   return;
  }

  await markSiteNotices([row.id]);
  if (identity !== qaIdentity()) return;
  $('#siteNoticeDialog').close();
  if (['reader', 'garden'].includes(target) && $('#learningToolsDialog').open) $('#learningToolsDialog').close();
  switch (target) {
   case 'reader':
    view('teacherReaderPage');
    if (currentStudioView === 'teacherReaderPage' && !$('#readerLibrary').open) $('#readerLibraryOpen').click();
    return;
   case 'direct_message': await window.openDirectMessage(row.note_id || ''); return;
   case 'materials': await openMaterials('', row.note_id); return;
   case 'contact': await openContact(); return;
   case 'garden':
    view('myLessons');
    selectMyLessonTab('journey');
    await refreshGarden();
    return;
   case 'note': await openQuestionConversation(row.note_id); return;
   case 'exam_report':
    window.requestSavedExam?.(row.note_id);
    view('myLessons');
    selectMyLessonTab('journey');
    return;
  }
  if (identity === 'teacher' && target === 'teacher_health') {
   view('teacherProfile',false,{settingsTab:'system'});
   const panel = $('#systemStatusPanel');
   if (panel) {
    if (panel.open) $('#systemStatusRefresh').click();
    else panel.open = true;
    panel.scrollIntoView({block:'start'});
   }
   return;
  }
  if (identity === 'teacher' && ['teacher_calendar', 'teacher_students'].includes(target)) {
   if(target==='teacher_students'&&row.order_owner){
    openManagedStudent(row.order_owner,'payments');
   }else view(target === 'teacher_calendar' ? 'teacher' : 'extras');
   return;
  }
  if (row.post_id && ['board', 'daily'].includes(target)) {
   sharedTarget.page = target === 'daily' ? 'daily-beatitudes' : 'board';
   sharedTarget.post = row.post_id;
  }
  view(({board:'board', daily:'dailyBeatitudes', profile:'profile', booking:'student', reviews:'reviews'})[target] || 'profile');
 } catch (error) {
  if (identity === qaIdentity()) setStudioNotice($('#siteNoticeStatus'),error.message,'error');
 }
}
function openGiftChoice(r){if(!student||admin||local||Date.now()/1000>=r.selection_expires){setStudioNotice($('#siteNoticeStatus'),'음료 선택 기간이 종료되었습니다.','error');refreshSiteNotices();return}giftChoiceTarget={...r,identity:qaIdentity()};$('#giftChoiceForm').reset();$('#giftChoiceStatus').textContent='';$('#giftChoiceExpiry').textContent='선택 기한: '+giftDate(r.selection_expires);$('#siteNoticeDialog').close();$('#giftChoiceDialog').showModal()}
$('#giftChoiceClose').onclick=()=>$('#giftChoiceDialog').close();$('#giftChoiceDialog').addEventListener('close',()=>{giftChoiceTarget=null});
$('#giftChoiceForm').onsubmit=async e=>{e.preventDefault();const r=giftChoiceTarget,f=e.target,b=f.querySelector('button[type=submit]');if(!r||r.identity!==qaIdentity()||!f.elements.drink.value)return;if(!confirm('선택한 음료로 확정할까요? 이후 변경할 수 없습니다.'))return;b.disabled=true;try{await api('studio/gift-selection',{gift_id:r.gift_id,notification_id:r.id,drink:f.elements.drink.value});if(r.identity===qaIdentity()){ $('#giftChoiceDialog').close();await refreshSiteNotices();if(!$('#siteNoticeDialog').open)$('#siteNoticeDialog').showModal();paintSiteNotices();setStudioNotice($('#siteNoticeStatus'),'음료 선택이 완료되었습니다. 발송을 기다려 주세요.','success')}}catch(err){if(r.identity===qaIdentity())$('#giftChoiceStatus').textContent=err.message}finally{b.disabled=false}};
$('#siteNoticeBell').onclick=()=>{if(!qaIdentity())return;siteNoticePage=1;siteNoticeFilter='all';siteNoticeOpenPending=true;setStudioNotice($('#siteNoticeStatus'));$('#siteNoticeDialog').showModal();paintSiteNotices();refreshSiteNotices()};$('#siteNoticeFilter').onchange=()=>{siteNoticeFilter=$('#siteNoticeFilter').value;siteNoticePage=1;paintSiteNotices()};$('#siteNoticeClose').onclick=()=>$('#siteNoticeDialog').close();$('#siteNoticeReadAll').onclick=async()=>{try{await markSiteNotices(siteNoticeRows.filter(r=>!r.read).map(r=>r.id));refreshQuestionBadge()}catch(e){setStudioNotice($('#siteNoticeStatus'),e.message,'error')}};
$('#qaForm').elements.text.addEventListener('input',()=>{$('#qaCounter').textContent=$('#qaForm').elements.text.value.length+' / 3000'});
setInterval(checkTeacherNotices,5000);
setInterval(()=>{if(!document.hidden)refreshSiteNotices()},30000);window.addEventListener('focus',refreshSiteNotices);

function regularVideoUrl(p,page){return '/api/studio/'+(page==='board'?'board-video':'content-video')+'/'+encodeURIComponent(p.id)}
function regularPostPlayer(p,page){const v=make('video');v.controls=true;v.preload='none';v.playsInline=true;v.src=regularVideoUrl(p,page);v.style.cssText='width:100%;max-width:420px;display:block;margin:10px auto;border-radius:10px';return v}
function regularVideoFields(f){return f.querySelector('[data-regular-video]')}
function clearRegularVideoUrl(f){if(f.dataset.videoPreviewUrl){URL.revokeObjectURL(f.dataset.videoPreviewUrl);delete f.dataset.videoPreviewUrl}}
function resetRegularVideo(f){const box=regularVideoFields(f);if(!box)return;clearRegularVideoUrl(f);delete f.dataset.savedPostVideo;delete f.dataset.removePostVideo;box.querySelector('input').value='';box.querySelector('video').removeAttribute('src');box.querySelector('video').load();box.querySelector('video').hidden=true;box.querySelector('[data-video-remove]').hidden=true;box.querySelector('[data-video-status]').textContent='';syncRegularShare(f)}
function setRegularVideo(f,p,page){const box=regularVideoFields(f);if(!box||!p.studio_video||local)return;f.dataset.savedPostVideo='1';const v=box.querySelector('video');v.src=regularVideoUrl(p,page);v.hidden=false;box.querySelector('[data-video-remove]').hidden=false;box.querySelector('[data-video-status]').textContent='저장된 영상'}
function regularHasVideo(f,x){return Object.prototype.hasOwnProperty.call(x,'post_video')?!!x.post_video:!!f.dataset.savedPostVideo}
async function collectPostMedia(form,post){
 post.rich=richValue(form);
 post.attachment=await readAttachment(form.elements.attachment);
 await collectRegularVideo(form,post);
 return canManagePosts();
}
async function collectRegularVideo(f,x){const input=f.elements.post_video_file,file=input?.files?.[0];if(!file){if(f.dataset.removePostVideo==='1')x.post_video='';return}if(local)throw Error('영상 업로드는 운영 서버에서 사용할 수 있습니다.');if(file.size>20*1024*1024||!file.name.toLowerCase().endsWith('.mp4'))throw Error('20 MB 이하 MP4 영상을 선택하세요.');const h=new Uint8Array(await file.slice(0,16).arrayBuffer());if(h.length<16||String.fromCharCode(...h.slice(4,8))!=='ftyp')throw Error('올바른 MP4 영상 파일을 선택하세요.');x.post_video=await socialB64(file)}
function syncRegularShare(f){const btn=f.querySelector('[data-post-social]');if(!btn)return;const isPublic=f.id==='boardForm'?f.elements.visibility?.value==='public':!!f.elements.published?.checked;btn.disabled=local||!isPublic||!f.elements.shareable?.checked||!!f.querySelector('button[type=submit]:not([data-post-social])')?.disabled}
function installRegularPostControls(f){const box=make('div','regular-post-video');box.dataset.regularVideo='1';const label=make('label','','영상 첨부 · MP4 최대 20 MB'),input=make('input');input.type='file';input.name='post_video_file';input.accept='video/mp4,.mp4';label.append(input);const video=make('video');video.controls=true;video.preload='metadata';video.playsInline=true;video.hidden=true;video.style.cssText='width:100%;max-width:320px;border-radius:8px;margin:8px auto';const status=make('p','tiny','');status.dataset.videoStatus='1';const remove=button('영상 제거','secondary',()=>{clearRegularVideoUrl(f);input.value='';video.pause();video.removeAttribute('src');video.load();video.hidden=true;remove.hidden=true;f.dataset.removePostVideo='1';status.textContent='저장하면 영상이 제거됩니다.'});remove.dataset.videoRemove='1';remove.hidden=true;
input.onchange=()=>{const file=input.files?.[0];if(!file)return;if(file.size>20*1024*1024||!file.name.toLowerCase().endsWith('.mp4')){input.value='';status.textContent='20 MB 이하 MP4만 첨부할 수 있습니다.';return}delete f.dataset.removePostVideo;clearRegularVideoUrl(f);f.dataset.videoPreviewUrl=URL.createObjectURL(file);video.src=f.dataset.videoPreviewUrl;video.hidden=false;remove.hidden=false;status.textContent=file.name+' · '+(file.size/1024/1024).toFixed(1)+' MB'};
box.append(label,video,remove,status);f.elements.attachment.closest('label').after(box);const save=f.querySelector('button[type=submit]'),share=submitButton('Save & SNS · 저장 후 발행','secondary');share.dataset.postSocial='1';save.after(share);f.addEventListener('change',()=>syncRegularShare(f));syncRegularShare(f)}
async function openRegularSocial(p,page){if(!canManagePosts()||!socialShareable(p,page==='board'?'board':'daily-beatitudes'))return;const d=socialDialog('SNS 발행');const content=[p.title,p.expression,p.content].filter(Boolean).join('\n\n');const url=socialURL(p,page==='board'?'board':'daily-beatitudes');const caption=make('textarea');caption.rows=6;caption.maxLength=5000;caption.value=Array.from(content).slice(0,1400).join('')+(Array.from(content).length>1400?'…':'');const captionLabel=make('label','','게시글 설명');captionLabel.append(caption);const hint=make('p','tiny','채널을 선택하면 저장된 영상 또는 첫 번째 이미지를 함께 보냅니다. Google Business에는 영상 대신 이미지 또는 글을 보냅니다.');const grid=make('div','regular-social-channels'),message=make('p','tiny','Buffer 설정 확인 중…');message.setAttribute('role','status');const ai=make('input');ai.type='checkbox';ai.style.width='auto';const aiLabel=make('label','check');aiLabel.append(ai,make('span','','AI 생성 미디어 표시 (해당하는 경우)'));const send=button('Publish selected · 선택한 SNS 발행','primary',async()=>{const keys=Object.keys(rows).filter(k=>rows[k].check.checked&&!rows[k].check.disabled);if(!keys.length||!canManagePosts()||!d.open||sending)return;const value=caption.value.trim();if(!value||keys.some(k=>Array.from(value).length>limits[k])){message.textContent='게시글 설명을 입력하고 선택한 채널의 글자 수 제한을 확인하세요.';return}if(!confirm(keys.map(k=>names[k]).join(', ')+'에 발행할까요? 게시글과 첨부 미디어가 공개됩니다.'))return;sending=true;send.disabled=true;caption.disabled=true;ai.disabled=true;for(const k of keys)rows[k].check.disabled=true;const aiGenerated=ai.checked;let accepted=0;try{for(const k of keys){if(!d.open||!canManagePosts())break;rows[k].status.textContent='전송 중…';try{const r=await api('admin/post-social/publish',{id:p.id,page,channel:k,caption:value,ai_generated:aiGenerated});rows[k].status.textContent='Buffer 접수 · '+(r.status||'accepted');accepted++}catch(e){rows[k].status.textContent=e.message}rows[k].check.checked=false}message.textContent=accepted+' / '+keys.length+' 채널 Buffer 접수 완료. 실제 발행 결과는 Buffer에서 확인하세요.'}finally{sending=false;caption.disabled=false;ai.disabled=false;update()}});
const names={instagram:'Instagram',facebook:'Facebook',tiktok:'TikTok',youtube:'YouTube',googlebusiness:'Google Business'},limits={instagram:2200,facebook:5000,tiktok:2200,youtube:5000,googlebusiness:1500},rows={};let sending=false;function update(){send.disabled=sending||!Object.values(rows).some(r=>r.check.checked&&!r.check.disabled)}
for(const k of Object.keys(names)){const check=make('input');check.type='checkbox';check.disabled=true;check.style.width='auto';check.onchange=update;const label=make('label','check');label.append(check,make('span','',names[k]));const status=make('span','tiny','확인 중');const row=make('div','regular-social-row');row.append(label,status);grid.append(row);rows[k]={check,status}}
const manual=make('details','studio-option'),manualHeading=make('summary','','네이버 · 당근 (직접 발행)');
manual.append(manualHeading);
setStudioSummaryCaption(manualHeading,'두 플랫폼은 Buffer 자동 발행을 지원하지 않습니다. 글을 복사하고 각 서비스에서 직접 등록하세요.');
const manualActions=make('div','board-actions');manualActions.append(button('게시글 전체 복사','secondary',()=>socialCopy(content+'\n\n'+url)),button('네이버 블로그 열기 ↗','secondary',()=>socialOpen('https://blog.naver.com/openapi/share?url='+encodeURIComponent(url)+'&title='+encodeURIComponent(p.title))),button('당근 비즈니스 열기 ↗','secondary',()=>socialOpen('https://business.daangn.com/')));if(p.studio_video){const dl=make('a','secondary','MP4 다운로드');dl.href=regularVideoUrl(p,page);dl.download='blissful-post.mp4';manualActions.append(dl)}manual.append(manualActions);d.append(make('p','sub',p.title),captionLabel,hint,grid,aiLabel,send,message,manual);update();if(local){message.textContent='운영 서버에서 Buffer 발행을 이용할 수 있습니다.';return}
try{const cfg=await api('admin/post-social/options',{id:p.id,page});if(!d.open)return;for(const [k,row] of Object.entries(rows)){const info=cfg.channels[k];row.check.disabled=!cfg.publishing_allowed||!info?.configured||info.kind===null||!!info.submitted;row.status.textContent=info?.submitted?'이미 접수 / 확인 중':!info?.configured?'Buffer 미연결':info.kind===null?'필요한 미디어 없음':info.kind==='video'?'MP4 영상':info.kind==='image'?'이미지':'텍스트';}message.textContent=cfg.publishing_allowed?'발행할 채널을 선택하세요.':'발행 비활성화 · '+(cfg.publishing_blockers||[]).join(' / ');update()}catch(e){if(d.open)message.textContent=e.message}}
{for(const [label,init] of [
 ['board editor',()=>installInlineEditor('boardForm','boardPosts','inlineBoardEditor',['boardError','boardStatus'])],
 ['daily editor',()=>installInlineEditor('dailyAdminForm','dailyCount','inlineDailyEditor',['dailyAdminStatus'])]
 ]){try{init()}catch(e){console.error('Optional '+label+' initialization failed',e)}}
}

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
async function startStudio(){if(publicPage){initializePublicPage();return;}try{if(!local){const embedded=document.getElementById('studioBootstrap');let boot=null;if(embedded){try{boot=JSON.parse(embedded.textContent)}catch{}embedded.remove();}if(!boot||!boot.config||!boot.me||!Object.hasOwn(boot.me,'student')){sessionStatus('로그인 상태를 확인하고 있습니다.');const [settings,identity]=await Promise.all([api('config'),api('student/me')]);boot={config:settings,me:identity};}config=boot.config;let me=boot.me;if(!me||!Object.hasOwn(me,'student'))throw Error('로그인 상태를 확인할 수 없습니다.');student=me.student;admin=!!me.teacher&&!student;studentSocial.restore(me);teacherSpeechVoice=admin?readingVoicePreference(me.teacher_speech_voice):DEFAULT_READING_VOICE;sessionReady=true;syncSessionActions();sessionStatus('');await ensureStudioScripts(me,false,!opensLightView());try{renderBusinessFooter(config.business);$('#footerContact').textContent=Array.isArray(config.business)&&config.business.some(x=>x.label==='이메일'&&x.value===config.contact)?'':(config.contact||'');$('#emailHelp').textContent=config.emailEnabled?'가입하신 이메일로 인증 링크를 요청해 주세요.':'이메일 발송을 이용할 수 없습니다.';}catch(e){console.error('Optional footer initialization failed',e)}$('#authStartupStatus').hidden=true;if(admin){$('#login').classList.add('hidden');$('#dashboard').classList.remove('hidden');}}}catch(e){console.error('Studio account initialization failed',e);throw e}const signupIntent=!student&&!admin&&!config.review&&(new URLSearchParams(location.search).get('page')==='signup'||new URLSearchParams(location.hash.slice(1)).has('signup'));let dateParts=today().split('-').map(Number);year=dateParts[0];month=dateParts[1]-1;selected=today();window.addEventListener('hashchange',()=>{handleAccountLink().catch(e=>console.error('Account link failed',e))});if(signupIntent){if(new URLSearchParams(location.hash.slice(1)).has('signup'))await handleAccountLink();else{openSignupLinkPage();await refreshSignupStatus();}$('#authStartupStatus').hidden=true;}else $('#authStartupStatus').hidden=true;if(signupIntent){initializeOptionalStudioUi();return;}const initialQuery=new URLSearchParams(location.search),requestedView=viewForRoute(initialQuery.get('page')),returnView=viewForRoute(initialQuery.get('returnPage')),expired=!student&&!admin&&(sessionWasSigned()||initialQuery.get('expired')==='1');if(student){if(!restorePolicyCart())restoreStoredCart();markSessionSigned(true)}else if(admin)markSessionSigned(false);if(studentPrivateViews.has(returnView))pendingStudentView=returnView;if(initialPublicPage){sharedTarget.page=initialPublicPage.section==='beatitudes'?'daily-beatitudes':initialPublicPage.section==='student-board'?'board':'about';sharedTarget.post=initialPublicPage.post||'';publicInitializing=true;try{view(initialPublicPage.view)}finally{publicInitializing=false}}else {let target=adminLoginIntent&&!config.review?'teacher':requestedView||(admin?'teacher':student?'student':config.review?'loginPage':'account');if(student&&!cartItem&&target==='checkout')target='passes';if(expired&&target==='account'&&!requestedView)target='loginPage';if(window.studioMockExam)view('myLessons',true,{learningTab:'speaking'});else if(student&&takeClaimedMockResult())view('myLessons',true,{learningTab:'journey'});else view(target,true);if(!student&&!admin&&currentStudioView==='loginPage'&&(expired||studentPrivateViews.has(target)))showAccountMessage(expired?'로그인 세션이 만료되었습니다. 다시 로그인해 주세요.':'로그인 후 이용할 수 있습니다.');}loadStudyAfterFirstView();initializeOptionalStudioUi();if(trialIntent&&!admin&&!adminLoginIntent)setTrialIntent(true);summary();let q=new URLSearchParams(location.search);if(q.has('result')&&student&&!local){view('student');await openPassManager();let record=studentOrderById(q.get('ref'));if(q.get('result')==='paid'&&!config.review&&!config.test&&!config.demo&&record?.status==='paid')window.blissfulAnalytics?.purchase(record);$('#passReceipt').textContent=record?.status==='paid'?'결제가 확인되어 수강권이 지급되었습니다.':'Payment not confirmed. Check purchase history and contact the studio before paying again.';$('#passReceipt').classList.remove('hidden');if(student?.guest_trial&&record?.status==='paid'){view('student');$('#receipt').textContent='결제 완료! 체험 수업을 예약해 주세요.';$('#receipt').classList.remove('hidden')}}if(q.has('result')){clearStoredCart();const u=new URL(location.href);u.searchParams.delete('result');u.searchParams.delete('ref');history.replaceState({},'',u.href)}if(q.get('account')==='closed'&&!student&&!admin){history.replaceState({},'',location.pathname);mode(false);showAccountMessage('Your account has been closed. / 회원탈퇴가 완료되었습니다.')}await handleAccountLink();openTeacherMessageLink()}
function reportStudioStartupFailure(e){console.error('Studio startup failed',e);if(!sessionReady){sessionStatus('서버에 연결하지 못해 로그인 상태를 확인할 수 없습니다. 다시 연결해 주세요.',true);$('#studentSubmit').disabled=!(window.studioIndependentAuth&&$('#authHeading').textContent.trim()==='로그인')||!!window.studioAuthActionPending;$('#signupSend').disabled=true;$('#loginForm').querySelector('button[type=submit],button')?.setAttribute('disabled','');return}sessionStatus('일부 정보를 불러오지 못했습니다. 다시 연결해 주세요.',true);const directAuth=['signup','login'].includes(new URLSearchParams(location.search).get('page'))||new URLSearchParams(location.hash.slice(1)).has('signup');if(directAuth&&!student&&!admin&&!config.review){$('#account').classList.add('hidden');$('#authPage').classList.remove('hidden');const status=$('#authStartupStatus');status.hidden=false;status.textContent=window.studioIndependentAuth&&$('#authHeading').textContent.trim()==='로그인'?'일부 정보를 불러오지 못했습니다. 로그인은 계속할 수 있습니다.':'회원 정보를 불러오지 못했습니다. 새로고침 후 다시 시도해 주세요.';$('#studentSubmit').disabled=!(window.studioIndependentAuth&&$('#authHeading').textContent.trim()==='로그인')||!!window.studioAuthActionPending;$('#signupSend').disabled=true;return}if(adminLoginIntent){const status=$('#loginError');status.hidden=false;status.textContent='서버에 연결하지 못했습니다. 새로고침 후 다시 시도해 주세요.';return}const home=$('#account');const visible=[...studioSections()].some(el=>el!==home&&!el.classList.contains('hidden')&&!el.hidden&&el.getClientRects().length>0);
 if(!visible){home?.classList.remove('hidden');const status=$('#homeStartupStatus');if(status){status.hidden=false;status.textContent='일부 화면을 불러오지 못했습니다. 새로고침 후 다시 시도해 주세요.';}}}
// Replay only an allowlisted ordinary guest navigation after the full shell
// has initialized. No booking, payment, mutation or credential action is replayed.
const guestHomeEntry=new URLSearchParams(location.search).get('entry');
async function startStudioWithEntry(){
 await startStudio();
 window.studioFriends?.link();
 if(!sessionReady||student||admin||publicPage||config.review||currentStudioView!=='account')return;
 if(['reviewNav','guestTrialOpen','guestTrialNav','guestRecover','homePrices','homeFaq','contactCenterOpen'].includes(guestHomeEntry)){
  const url=new URL(location.href);url.searchParams.delete('entry');history.replaceState(history.state,'',url);
  document.getElementById(guestHomeEntry==='guestTrialNav'?'guestTrialOpen':guestHomeEntry)?.click();
 }
}
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',()=>startStudioWithEntry().catch(reportStudioStartupFailure),{once:true});else startStudioWithEntry().catch(reportStudioStartupFailure);

