// Teacher inbox: lesson-note questions and 1:1 messages in one list, newest first. Student Q&A stays in its dialog.
// A row's key is the note id, or DIRECT_KEY plus the student id for a 1:1 conversation.
const DIRECT_KEY='direct:';
const directOwner=key=>key.startsWith(DIRECT_KEY)?key.slice(DIRECT_KEY.length):'';
let teacherMsgRows=[],teacherMsgSelected='',teacherMsgPage=1,teacherMsgSending=false;
// An answer is used only while the number it was asked under is still current.
let teacherMsgEpoch=0,teacherMsgListEpoch=0;
let teacherMsgChat=null;

function teacherMessagesActive(){return qaIdentity()==='teacher'&&currentStudioView==='teacherMessagesPage'}
function unreadMessages(d){return (Number(d.unread)||0)+(Number(d.direct_unread)||0)}
function teacherMessageRows(d){
 return [...(d.threads||[]).map(r=>({...r,key:r.note_id})),...(d.direct||[]).map(r=>({...r,key:DIRECT_KEY+r.owner,title:''}))]
  .sort((a,b)=>b.latest-a.latest);
}
function teacherConversationAction(key,data){
 const owner=directOwner(key);
 return owner?api('studio/direct-messages',{...data,owner}):qaRequest('note-conversation',{...data,note_id:key});
}

// The written reply
const teacherReply=()=>$('#teacherMessageReply').elements.text;
function setTeacherReplyStatus(text,kind){setStudioNotice($('#teacherMessageReplyStatus'),text,kind)}
function countTeacherReply(){$('#teacherMessageCounter').textContent=teacherReply().value.length+' / 3000'}
function resetTeacherReply(){$('#teacherMessageReply').reset();countTeacherReply()}
function canLeaveTeacherReply(){
 if(!teacherMessagesActive())return true;
 if(teacherMsgSending){setTeacherReplyStatus('답변을 전송하고 있어요.','info');return false}
 return !teacherReply().value.trim()||confirm('작성 중인 답변을 지우고 이동할까요?');
}
window.addEventListener('beforeunload',e=>{
 if(teacherMessagesActive()&&(teacherMsgSending||teacherReply().value.trim())){e.preventDefault();e.returnValue=''}
});

// Emptying the page
function clearTeacherConversation(){
 for(const id of ['Student','Title'])$('#teacherMessage'+id).textContent='';
 for(const id of ['Conversation','Note','Attachment'])$('#teacherMessage'+id).replaceChildren();
}
function showTeacherDetail(on){
 $('#teacherMessageDetail').classList.toggle('hidden',!on);
 $('#teacherMessageEmpty').classList.toggle('hidden',on);
}
function clearTeacherMessages(){
 teacherMsgEpoch++;teacherMsgListEpoch++;
 teacherMsgRows=[];teacherMsgSelected='';teacherMsgPage=1;teacherMsgSending=false;teacherMsgChat=null;
 $('#teacherMessageThreads').replaceChildren();$('#teacherMessagePager').replaceChildren();
 $('#teacherMessageSearch').value='';$('#teacherMessageUnreadOnly').checked=false;
 $('#teacherMessageAll').setAttribute('aria-pressed','true');$('#teacherMessageUnread').setAttribute('aria-pressed','false');
 $('#teacherMessageCount').textContent='';
 setStudioNotice($('#teacherMessageStatus'));setTeacherReplyStatus();
 clearTeacherConversation();resetTeacherReply();
 teacherReply().readOnly=false;$('#teacherMessageSend').disabled=true;
 showTeacherDetail(false);
}

// The list of conversations
function teacherMessageRow(r){
 const active=r.key===teacherMsgSelected,direct=!!directOwner(r.key),who=make('span','teacher-msg-who');
 const b=button('','teacher-list-row'+(r.unread?' unread':'')+(active?' selected':''),()=>selectTeacherMessage(r.key));
 b.setAttribute('aria-pressed',String(active));
 who.append(make('span','teacher-msg-kind'+(direct?' direct':''),direct?'1:1':'수업일지'),
  make('span','',r.student_name+(r.needs_reply?' · 답변 대기':'')+(r.unread?' · 새 메시지 '+r.unread+'개':'')));
 b.append(who,...(r.title?[make('span','',r.title)]:[]),
  make('span','tiny teacher-msg-preview',(r.needs_reply===false?'나: ':'')+r.preview),make('span','tiny',qaTimestamp(r.latest)));
 return b;
}
function paintTeacherMessageThreads(){
 if(!teacherMessagesActive())return;
 const q=$('#teacherMessageSearch').value.trim().toLowerCase(),only=$('#teacherMessageUnreadOnly').checked;
 $('#teacherMessageAll').setAttribute('aria-pressed',String(!only));$('#teacherMessageUnread').setAttribute('aria-pressed',String(only));
 const rows=teacherMsgRows.filter(r=>(!only||r.unread)&&[r.student_name,r.title,r.preview].join(' ').toLowerCase().includes(q));
 const batch=studioListPage(rows,teacherMsgPage,8),unread=teacherMsgRows.reduce((sum,r)=>sum+(Number(r.unread)||0),0);
 teacherMsgPage=batch.page;
 $('#teacherMessageCount').textContent=rows.length+'개 대화 · 새 메시지 '+unread+'개';
 $('#teacherMessageThreads').replaceChildren(...(rows.length?batch.items.map(teacherMessageRow)
  :[make('p','tiny',teacherMsgRows.length?'검색 결과가 없습니다.':'아직 메시지가 없습니다.')]));
 studioPager($('#teacherMessagePager'),batch,p=>{teacherMsgPage=p;paintTeacherMessageThreads()});
}
async function loadTeacherMessageThreads(){
 if(!teacherMessagesActive())return;
 const epoch=++teacherMsgListEpoch,current=()=>teacherMessagesActive()&&epoch===teacherMsgListEpoch;
 try{
  const d=await qaRequest('note-inbox');if(!current())return;
  teacherMsgRows=teacherMessageRows(d);paintTeacherMessageThreads();
  setStudioNotice($('#teacherMessageStatus'));paintUnreadQuestions(unreadMessages(d));
 }catch(e){if(current())setStudioNotice($('#teacherMessageStatus'),e.message,'error')}
}
function setTeacherMessageFilter(only){$('#teacherMessageUnreadOnly').checked=only;teacherMsgPage=1;paintTeacherMessageThreads()}

// The open conversation
async function openTeacherMessages(id=''){
 if(qaIdentity()!=='teacher')return;
 if($('#noteQuestionDialog').open)$('#noteQuestionDialog').close();
 if(currentStudioView!=='teacherMessagesPage'){view('teacherMessagesPage');setStudioNotice($('#teacherMessageStatus'),'불러오는 중…')}
 const list=loadTeacherMessageThreads();if(id)await selectTeacherMessage(id);await list;
}
async function selectTeacherMessage(id){
 if(!teacherMessagesActive()||!id||teacherMsgSending)return;
 const same=id===teacherMsgSelected,owner=directOwner(id);
 if(!same&&!canLeaveTeacherReply())return;
 teacherMsgEpoch++;teacherMsgSelected=id;
 paintTeacherMessageThreads();showTeacherDetail(true);
 if(!same){resetTeacherReply();clearTeacherConversation();$('#teacherMessageLesson').open=false}
 if(!same||!teacherMsgChat)teacherMsgChat=owner?directConversation('teacher',owner):null;
 $('#teacherMessageLesson').hidden=!!owner;$('#teacherMessageSend').disabled=true;
 setTeacherReplyStatus('불러오는 중…','info');
 await showTeacherConversation(id);
}
function paintTeacherLesson(id,note){
 renderLessonBody($('#teacherMessageNote'),note);
 $('#teacherMessageAttachment').replaceChildren(...(note.attachment
  ?[lessonAttachmentActions(note.attachment,'lesson_note',{reference:{note_id:id},title:note.title})]:[]));
}
function lessonQuestionBubble(m,name){
 const teacher=m.sender==='teacher',box=make('div','teacher-msg-bubble'+(teacher?' teacher-message':'')),head=make('div','teacher-msg-head');
 head.append(make('span','',teacher?'스튜디오':name),make('span','tiny',qaTimestamp(m.created)));
 box.append(head,make('p','',m.text));return box;
}
// A quiet reading only adds what is new: the reply being written, the lesson and the place in the
// conversation stay as they are, and a failure waits for the next one.
async function showTeacherConversation(id,quiet=false){
 const epoch=teacherMsgEpoch,chat=teacherMsgChat,log=$('#teacherMessageConversation');
 const current=()=>teacherMessagesActive()&&epoch===teacherMsgEpoch;
 try{
  const d=chat?{changed:await chat.load()}:await qaRequest('note-conversation?note_id='+encodeURIComponent(id));
  if(!current()||quiet&&(teacherMsgSending||d.changed===false))return;
  const messages=chat?chat.rows:d.messages;
  if(!quiet){
   $('#teacherMessageStudent').textContent=chat?teacherMsgRows.find(r=>r.key===id)?.student_name||'':d.student_name;
   $('#teacherMessageTitle').textContent=chat?'1:1 메시지':d.note.title||'Lesson notes';
   if(!chat)paintTeacherLesson(id,d.note);
  }
  const top=log.scrollTop,follow=!quiet||log.scrollHeight-top-log.clientHeight<60;
  if(chat)chat.draw(log);
  else log.replaceChildren(...messages.map(m=>lessonQuestionBubble(m,d.student_name)));
  if(!messages.length)log.append(make('p','tiny','아직 학생의 질문이 없습니다.'));
  log.scrollTop=follow?log.scrollHeight:top;
  if(!quiet){$('#teacherMessageSend').disabled=!messages.length;setTeacherReplyStatus()}
  const ids=messages.filter(m=>m.sender==='student'&&!m.teacher_read).map(m=>m.id);
  if(ids.length)await teacherConversationAction(id,{action:'read',ids});
  if(current()){await loadTeacherMessageThreads();refreshSiteNotices()}
 }catch(e){if(!quiet&&current())setTeacherReplyStatus(e.message,'error')}
}
// A message written in the New message window belongs in this list, and in the conversation open beside it.
function refreshTeacherInbox(){
 if(!teacherMessagesActive())return;
 if(directOwner(teacherMsgSelected)&&!teacherMsgSending)void selectTeacherMessage(teacherMsgSelected);else void loadTeacherMessageThreads();
}
async function refreshTeacherChat(){
 if(!teacherMessagesActive()||!teacherMsgChat||teacherMsgSending||$('#directDialog').open||$('#teacherMessageSend').disabled)return;
 if(!teacherMsgChat.held($('#teacherMessageConversation')))await showTeacherConversation(teacherMsgSelected,true);
}
// The list is read every 30 seconds anyway, so an open lesson question is read again only when its row changed.
function refreshTeacherQuestion(before){
 const row=rows=>rows.find(r=>r.key===teacherMsgSelected);
 if(teacherMsgSelected&&!teacherMsgChat&&!teacherMsgSending&&row(before)?.latest!==row(teacherMsgRows)?.latest)void showTeacherConversation(teacherMsgSelected,true);
}
async function sendTeacherReply(){
 const id=teacherMsgSelected,epoch=teacherMsgEpoch,text=teacherReply().value.trim(),current=()=>teacherMessagesActive()&&epoch===teacherMsgEpoch;
 if(!teacherMessagesActive()||!id||!text||teacherMsgSending)return;
 teacherMsgSending=true;teacherReply().readOnly=true;$('#teacherMessageSend').disabled=true;
 try{
  await teacherConversationAction(id,{action:'send',text});
  notifyTeacherAttentionChanged();if(!current())return;
  resetTeacherReply();teacherReply().readOnly=false;teacherMsgSending=false;
  await selectTeacherMessage(id);
  if(teacherMessagesActive()&&teacherMsgSelected===id&&!$('#teacherMessageReplyStatus').textContent)
   setTeacherReplyStatus(directOwner(id)?'메시지를 보냈습니다.':'답변을 보냈습니다.','success');
 }catch(err){
  if(current()){setTeacherReplyStatus(err.message,'error');$('#teacherMessageSend').disabled=false}
 }finally{
  if(epoch===teacherMsgEpoch){teacherMsgSending=false;teacherReply().readOnly=false}
 }
}

$('#teacherMessageSearch').oninput=$('#teacherMessageUnreadOnly').onchange=()=>{teacherMsgPage=1;paintTeacherMessageThreads()};
$('#teacherMessageAll').onclick=()=>setTeacherMessageFilter(false);$('#teacherMessageUnread').onclick=()=>setTeacherMessageFilter(true);
$('#teacherMessageBack').onclick=()=>{
 if(!canLeaveTeacherReply())return;
 ++teacherMsgEpoch;teacherMsgSelected='';teacherMsgChat=null;
 $('#teacherMessageReply').reset();showTeacherDetail(false);
 paintTeacherMessageThreads();$('#teacherMessageSearch').focus();
};
$('#teacherMessagesRefresh').onclick=()=>{
 if(!teacherMessagesActive())return;
 if(teacherMsgSelected)selectTeacherMessage(teacherMsgSelected);else loadTeacherMessageThreads();
};
teacherReply().oninput=countTeacherReply;
$('#teacherMessageReply').onsubmit=e=>{e.preventDefault();void sendTeacherReply()};

