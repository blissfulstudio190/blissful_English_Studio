
(()=>{
let owner='',people=[],epoch=0,session=0,role='';
const d=$('#directDialog'),f=$('#directForm'),status=$('#directStatus'),messages=$('#directMessages'),students=$('#directStudents'),search=$('#directSearch'),back=$('#directBack'),heading=$('#directHeading'),recipient=$('#directRecipient'),teacherSend=f.querySelector('button'),teacherComposer=f.elements.text;
const mobile=window.matchMedia('(max-width:760px)'),drafts=new Map(),sending=new Map();
const valid=()=>d.open&&role==='teacher'&&role===qaIdentity();
const req=(suffix='',data)=>api('studio/direct-messages'+suffix,data);
function syncDirectViewport(){
 if(!d.open)return;
 const viewport=window.visualViewport;
 if(mobile.matches&&viewport){d.style.setProperty('--direct-viewport-height',viewport.height+'px');d.style.setProperty('--direct-viewport-top',viewport.offsetTop+'px')}
 else{d.style.removeProperty('--direct-viewport-height');d.style.removeProperty('--direct-viewport-top')}
 const person=people.find(p=>p.id===owner);
 $('#directHeadingText').textContent=mobile.matches&&person?person.name:'Private Messages';
}
mobile.addEventListener('change',syncDirectViewport);
function resizeTeacherComposer(){
 teacherComposer.style.height='auto';
 teacherComposer.style.height=Math.max(44,Math.min(teacherComposer.scrollHeight+2,120))+'px';
}
teacherComposer.addEventListener('input',resizeTeacherComposer);
function syncTeacherSend(){
 const busy=sending.has(owner);
 teacherSend.disabled=busy;
 teacherComposer.readOnly=busy;
}
function saveDraft(){if(owner)drafts.set(owner,teacherComposer.value)}

// One conversation renderer. Dates are grouped in KST; no message text is interpolated as HTML.
function renderDirectConversation(target,rows,self){
 const dayFormat=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',year:'numeric',month:'long',day:'numeric'});
 const timeFormat=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',hour:'numeric',minute:'2-digit'});
 const timestamp=m=>{const n=Number(m.created);return Number.isFinite(n)&&n>0?studioTimestampMillis(n):0};
 let lastDay='',lastSender='',lastTime='';const lastMine=rows.reduce((last,m,i)=>m.sender===self?i:last,-1);
 rows.forEach((m,i)=>{
  const created=timestamp(m),stamp=created?new Date(created):null;
  const day=stamp?dayFormat.format(stamp):'',time=stamp?timeFormat.format(stamp):orderDate(m),mine=m.sender===self;
  if(day&&day!==lastDay){target.append(make('div','direct-date-separator',day));lastSender='';lastTime='';lastDay=day}
  const item=make('div','direct-message-row'+(mine?' mine':'')),bubble=make('div','direct-bubble'+(mine?' mine':''));
  bubble.append(make('p','',m.text));item.append(bubble);
  const labels=[],next=rows[i+1];
  // In My Profile the time and receipt share the last bubble of each minute.
  const showTime=self==='student'
   ? !created||next?.sender!==m.sender||Math.floor(timestamp(next)/60000)!==Math.floor(created/60000)
   : lastSender!==m.sender||lastTime!==time;
  if(showTime)labels.push(time);
  if(mine&&i===lastMine)labels.push(m[self==='teacher'?'student_read':'teacher_read']?(self==='teacher'?'Read':'읽음'):(self==='teacher'?'Unread':'읽지 않음'));
  if(labels.length)item.append(make('span','tiny direct-message-meta',labels.join(' · ')));
  target.append(item);lastSender=m.sender;lastTime=time;
 });
}
function directory(){
 const q=search.value.trim().toLowerCase();students.replaceChildren();
 for(const person of people.filter(p=>(p.name+' '+p.username+' '+p.id).toLowerCase().includes(q))){
  const b=button('', 'secondary direct-student-row',()=>selectStudent(person.id));
  b.dataset.owner=person.id;if(person.id===owner)b.setAttribute('aria-current','true');
  const avatar=make('span','direct-student-avatar',String(person.name||'?').trim().charAt(0)||'?');avatar.setAttribute('aria-hidden','true');
  b.append(avatar,make('span','direct-student-name',person.name));
  if(person.unread){const badge=make('span','direct-unread',String(person.unread));badge.setAttribute('aria-label',person.unread+' unread messages');b.append(badge)}
  const chevron=make('span','direct-chevron','›');chevron.setAttribute('aria-hidden','true');b.append(chevron);students.append(b);
 }
 if(!students.children.length)students.append(make('p','tiny direct-list-empty',q?'No matching students.':'No students.'));
}
function setConversation(person){
 d.dataset.conversation=String(!!person);recipient.hidden=!person;recipient.textContent=person?.name||'';
 syncDirectViewport();
}
function selectStudent(id){
 if(!valid())return;const person=people.find(p=>p.id===id);if(!person)return;
 saveDraft();owner=id;teacherComposer.value=drafts.get(id)||'';setConversation(person);directory();syncTeacherSend();
 if(mobile.matches)heading.focus({preventScroll:true});
 load();
}
function showDirectory(){
 if(!valid())return;const previous=owner;saveDraft();owner='';epoch++;setConversation(null);f.hidden=true;teacherComposer.value='';status.textContent='';
 messages.replaceChildren(make('p','tiny direct-empty','Select a student.'));
 directory();const row=[...students.querySelectorAll('button')].find(b=>b.dataset.owner===previous);
 (row||search).focus({preventScroll:true});
}
async function load(){
 const e=++epoch,selected=owner;
 if(!valid()||!selected)return;
 f.hidden=true;messages.replaceChildren();status.textContent='Loading…';
 try{
  const data=await req('?owner='+encodeURIComponent(selected));if(!valid()||e!==epoch)return;
  const rows=data.messages||[];renderDirectConversation(messages,rows,'teacher');
  if(!rows.length)messages.append(make('p','tiny direct-empty','Start a conversation.'));
  f.hidden=false;syncTeacherSend();resizeTeacherComposer();messages.scrollTop=messages.scrollHeight;status.textContent='';
  const ids=rows.filter(m=>m.sender==='student'&&!m.teacher_read).map(m=>m.id);
  if(ids.length){
   await req('',{owner:selected,action:'read',ids});
   if(valid()&&e===epoch){const person=people.find(p=>p.id===selected);if(person)person.unread=0;directory();syncSiteNotices();}
  }
 }catch(err){if(valid()&&e===epoch)status.textContent=err.message}
}
async function open(initialOwner=''){
 const identity=qaIdentity();if(!identity)return;
 if(identity.startsWith('student:')){if(d.open)d.close();openProfile();selectProfilePane('messages');return;}
 if(identity!=='teacher')return;
 if(d.open){if(initialOwner)selectStudent(initialOwner);return;}
 role=identity;const current=++session;epoch++;owner='';people=[];drafts.clear();sending.clear();
 f.reset();f.hidden=true;teacherComposer.style.height='';syncTeacherSend();
 search.value='';messages.replaceChildren(make('p','tiny direct-empty','Select a student.'));students.replaceChildren();status.textContent='';
 setConversation(null);d.showModal();syncDirectViewport();
 window.visualViewport?.addEventListener('resize',syncDirectViewport);
 window.visualViewport?.addEventListener('scroll',syncDirectViewport);
 if(local){status.textContent='Private messages require the live server.';return}
 status.textContent='Loading…';
 try{
  const data=await req();if(!valid()||current!==session)return;
  people=data.students||[];status.textContent='';directory();
  if(typeof initialOwner==='string'&&people.some(p=>p.id===initialOwner))selectStudent(initialOwner);
 }catch(err){if(valid()&&current===session)status.textContent=err.message}
}
// The student conversation lives in My Profile; the teacher directory remains a dialog.
const panel=$('#profileDirectPanel'),list=$('#profileDirectMessages'),form=$('#profileDirectForm'),note=$('#profileDirectStatus'),refresh=$('#profileDirectRefresh'),send=form.querySelector('button');
let profileEpoch=0,profileOwner='',profileState=null,layoutFrame=0;
const composer=form.elements.text;
const nativeSizing=window.CSS?.supports?.('field-sizing','content');
const profileIdentity=()=>{const identity=qaIdentity();return currentStudioView==='profile'&&identity.startsWith('student:')?identity:''};
const profileValid=(identity,epoch)=>!!identity&&profileIdentity()===identity&&profileOwner===identity&&profileEpoch===epoch;
function rememberProfileScroll(){
 if(!profileState||!list.clientHeight||!list.children.length)return;
 profileState.top=list.scrollTop;
 profileState.follow=list.scrollHeight-list.clientHeight-list.scrollTop<24;
}
list.addEventListener('scroll',rememberProfileScroll,{passive:true});
function fitProfileMessages(){
 layoutFrame=0;
 if(!profileOwner||panel.hidden||!panel.getClientRects().length)return;
 const viewport=window.visualViewport,height=viewport?.height||innerHeight;
 const editing=document.activeElement===composer;
 panel.style.setProperty('--chat-input-max',Math.floor(height*.28)+'px');
 // Some mobile browsers pan a smaller visual viewport without resizing the page.
 const inset=editing&&(!viewport||viewport.scale===1)?Math.max(0,innerHeight-height):0;
 panel.style.setProperty('--chat-keyboard-space',inset+'px');
 if(!nativeSizing&&!form.hidden){
  composer.style.height='auto';
  composer.style.height=Math.min(composer.scrollHeight+2,116)+'px';
 }
 const fixed=panel.offsetHeight-list.offsetHeight;
 const top=panel.getBoundingClientRect().top+window.scrollY;
 const available=height-top-fixed-12;
 const short=available<Math.min(170,height*.38);
 const space=Math.max(44,Math.floor(short?height-fixed-24:available));
 list.style.setProperty('--chat-log-space',space+'px');
 if(profileState.follow)list.scrollTop=list.scrollHeight;
 // Reveal the composer only when it is actually clipped. Never reset page scroll on a refresh.
 const overflow=panel.getBoundingClientRect().bottom-height-(viewport?.offsetTop||0);
 const otherControl=panel.closest('#profile')?.querySelector('#profilePhotoEditor:not([hidden]),#profileMenuToggle[aria-expanded=true]');
 if((editing||(short&&!otherControl))&&overflow>0)window.scrollBy({top:Math.ceil(overflow)+8,behavior:'instant'});
}
function scheduleProfileLayout(){
 if(profileOwner&&!layoutFrame)layoutFrame=requestAnimationFrame(fitProfileMessages);
}
const profileSize=window.ResizeObserver?new ResizeObserver(scheduleProfileLayout):null;
function watchProfileLayout(){
 profileSize?.observe(panel);
 if(panel.parentElement)profileSize?.observe(panel.parentElement);
 window.addEventListener('resize',scheduleProfileLayout);
 window.visualViewport?.addEventListener('resize',scheduleProfileLayout);
 window.visualViewport?.addEventListener('scroll',scheduleProfileLayout);
}
for(const event of ['input','focus','blur'])composer.addEventListener(event,scheduleProfileLayout);
function clearProfileMessages(keepDraft=false){
 // Only retain this signed-in student's draft and reading position in memory between tabs.
 if(!keepDraft||profileState?.owner!==qaIdentity())profileState=null;
 else if(profileOwner)profileState.draft=composer.value;
 profileSize?.disconnect();
 window.removeEventListener('resize',scheduleProfileLayout);
 window.visualViewport?.removeEventListener('resize',scheduleProfileLayout);
 window.visualViewport?.removeEventListener('scroll',scheduleProfileLayout);
 cancelAnimationFrame(layoutFrame);layoutFrame=0;
 profileEpoch++;profileOwner='';panel.hidden=true;form.hidden=true;form.reset();list.replaceChildren();note.textContent='';refresh.disabled=false;send.disabled=false;
}
async function loadProfileMessages(){
 const identity=profileIdentity();if(!identity){clearProfileMessages();return}
 if(profileOwner!==identity){
  clearProfileMessages(true);profileOwner=identity;
  profileState??={owner:identity,draft:'',follow:true,top:0,sending:false};
  composer.value=profileState.draft;send.disabled=profileState.sending;
  watchProfileLayout();
 }
 const generation=++profileEpoch;panel.hidden=false;refresh.disabled=true;
 if(form.hidden)note.textContent='불러오는 중…';
 if(local){form.hidden=true;note.textContent='실제 웹사이트에서 메시지를 이용할 수 있습니다.';refresh.disabled=false;return}
 try{
  const data=await req();if(!profileValid(identity,generation))return;
  const rows=data.messages||[];
  if(profileState.sending)profileState.follow=true;
  else rememberProfileScroll();
  list.replaceChildren();
  renderDirectConversation(list,rows,'student');
  if(!rows.length)list.append(make('p','tiny profile-message-empty','아직 메시지가 없습니다.'));
  form.hidden=false;note.textContent='';
  if(!profileState.follow)list.scrollTop=profileState.top;
  scheduleProfileLayout();
  const ids=rows.filter(m=>m.sender==='teacher'&&!m.student_read).map(m=>m.id);
  if(ids.length){await req('',{action:'read',ids});if(profileValid(identity,generation))syncSiteNotices();}
 }catch(err){if(profileValid(identity,generation))note.textContent=err.message}
 finally{if(profileValid(identity,generation))refresh.disabled=profileState.sending}
}
refresh.onclick=()=>{if(!profileState?.sending)loadProfileMessages()};
form.onsubmit=async e=>{
 e.preventDefault();const identity=profileIdentity(),generation=profileEpoch,state=profileState,original=composer.value,value=original.trim();
 if(!profileValid(identity,generation)||state.sending||!value||form.hidden)return;
 state.sending=true;send.disabled=true;refresh.disabled=true;
 try{
  await req('',{action:'send',text:value});
  if(profileState!==state)return;
  if(state.draft===original)state.draft='';
  if(profileOwner===identity&&profileIdentity()===identity){
   if(composer.value===original)form.reset();
   await loadProfileMessages();
  }
 }catch(err){if(profileValid(identity,generation))note.textContent=err.message}
 finally{
  state.sending=false;
  if(profileState===state&&profileOwner===identity){send.disabled=false;refresh.disabled=false}
 }
};
window.clearProfileDirectMessages=()=>clearProfileMessages(true);window.loadProfileDirectMessages=loadProfileMessages;
for(const id of ['studentLogout','teacherLogout'])$('#'+id).addEventListener('click',()=>clearProfileMessages());
window.openDirectMessage=open;
$('#directTeacherOpen').onclick=()=>open();
$('#directClose').onclick=()=>d.close();
back.onclick=showDirectory;
search.oninput=directory;
d.addEventListener('close',()=>{
 if(d.open)return;
 session++;epoch++;role='';owner='';people=[];drafts.clear();sending.clear();f.reset();f.hidden=true;teacherComposer.style.height='';syncTeacherSend();
 messages.replaceChildren();students.replaceChildren();status.textContent='';d.dataset.conversation='false';
 window.visualViewport?.removeEventListener('resize',syncDirectViewport);
 window.visualViewport?.removeEventListener('scroll',syncDirectViewport);
 d.style.removeProperty('--direct-viewport-height');d.style.removeProperty('--direct-viewport-top');
});
$('#teacherLogout').addEventListener('click',()=>{if(d.open)d.close()});
f.onsubmit=async e=>{
 e.preventDefault();const selected=owner,current=session,value=teacherComposer.value.trim();
 if(!valid()||!selected||f.hidden||!value||sending.has(selected))return;
 saveDraft();sending.set(selected,true);syncTeacherSend();status.textContent='';
 try{
  await req('',{owner:selected,action:'send',text:value});
  if(!valid()||current!==session)return;
  drafts.delete(selected);
  if(owner===selected){teacherComposer.value='';await load()}
 }catch(err){
  if(valid()&&current===session&&owner===selected)status.textContent=err.message;
 }finally{
  if(valid()&&current===session){sending.delete(selected);syncTeacherSend()}
 }
};
})();
