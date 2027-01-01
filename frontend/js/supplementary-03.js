
(()=>{
let owner='',people=[],epoch=0,session=0,role='',dialogChat=null;
const d=$('#directDialog'),f=$('#directForm'),status=$('#directStatus'),messages=$('#directMessages'),students=$('#directStudents'),search=$('#directSearch'),back=$('#directBack'),heading=$('#directHeading'),recipient=$('#directRecipient'),teacherSend=f.querySelector('button'),teacherComposer=f.elements.text;
// GROUP is the draft/sending key while one message is written to every picked student.
const GROUP='*',picked=new Set(),pickAll=$('#directPickAll'),pickClear=$('#directPickClear'),pickWrite=$('#directPickWrite');
let batch={key:'',id:''};
const mobile=window.matchMedia('(max-width:760px)'),drafts=new Map(),sending=new Map();
const valid=()=>d.open&&role==='teacher'&&role===qaIdentity();
const req=(suffix='',data)=>api('studio/direct-messages'+suffix,data);
function syncDirectViewport(){
 if(!d.open)return;
 const viewport=window.visualViewport;
 if(mobile.matches&&viewport){d.style.setProperty('--direct-viewport-height',viewport.height+'px');d.style.setProperty('--direct-viewport-top',viewport.offsetTop+'px')}
 else{d.style.removeProperty('--direct-viewport-height');d.style.removeProperty('--direct-viewport-top')}
 const person=people.find(p=>p.id===owner);
 $('#directHeadingText').textContent=mobile.matches&&owner?(owner===GROUP?countLabel(picked.size):person?.name||''):'Private Messages';
}
mobile.addEventListener('change',()=>{syncDirectViewport();if(valid()&&!mobile.matches&&picked.size&&!owner)showGroup()});
const countLabel=n=>n+(n===1?' student':' students');
function resizeTeacherComposer(){
 teacherComposer.style.height='auto';
 teacherComposer.style.height=Math.max(44,Math.min(teacherComposer.scrollHeight+2,120))+'px';
}
teacherComposer.addEventListener('input',resizeTeacherComposer);
function syncTeacherSend(){
 const busy=sending.has(owner);
 teacherSend.disabled=busy;
 $('#directDirectory').inert=back.disabled=busy&&owner===GROUP;
 teacherComposer.readOnly=busy;
}
function saveDraft(){if(owner)drafts.set(owner,teacherComposer.value)}

// A heart or a like on a message from the other side. send saves it; the answer takes in what a later reading of the conversation shows.
const REACTIONS={heart:['❤️','하트'],like:['👍','좋아요']};
function messageReaction(m,item,bubble,mine,send){
 const host=make('div','direct-reactions'),pill=make('div','direct-react-pill');
 let open=false,busy=false,problem='',saved=0,hold=0,press=null;
 pill.setAttribute('role','group');pill.setAttribute('aria-label','반응');
 const add=make('button','direct-react-add');add.type='button';add.setAttribute('aria-label','반응 남기기');add.title='반응 남기기';
 add.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20s-7.5-4.6-7.5-10A4.3 4.3 0 0 1 12 7.2 4.3 4.3 0 0 1 19.5 10c0 5.4-7.5 10-7.5 10Z"/></svg>';
 const trigger=()=>host.querySelector('.direct-reaction')||add;
 const outside=e=>{if(!pill.contains(e.target)&&!trigger().contains(e.target))show(false)};
 // The choice floats over the conversation, above the bubble when there is room, so no message moves.
 function show(on,focus=false){
  if(open===on)return;
  open=on;problem='';paint();
  document[on?'addEventListener':'removeEventListener']('pointerdown',outside,true);
  if(on){
   const log=item.parentElement.getBoundingClientRect();
   pill.classList.toggle('below',bubble.getBoundingClientRect().top-log.top<pill.offsetHeight);
   pill.scrollIntoView({block:'nearest'});
  }
  if(focus)(on?pill.querySelector('button'):trigger()).focus({preventScroll:true});
 }
 const toggle=()=>show(!open,true);
 async function save(reaction){
  if(busy)return;
  const before=m.reaction||'',focused=item.contains(document.activeElement);
  busy=true;show(false);problem='';m.reaction=reaction;paint();if(focused)trigger().focus({preventScroll:true});
  try{await send(reaction)}
  catch(e){m.reaction=before;problem=e.message;paint()}
  finally{busy=false;saved=performance.now()}
 }
 async function copy(){
  let said='복사했어요.';
  try{await copyStudioText(m.text)}catch{said='복사하지 못했어요.'}
  show(false,true);problem=said;paint();setTimeout(()=>{if(problem===said){problem='';paint()}},2500);
 }
 function paint(){
  const shown=REACTIONS[m.reaction];host.replaceChildren();pill.replaceChildren();
  add.hidden=!!shown;add.setAttribute('aria-expanded',String(open));
  if(open){
   for(const [key,[mark,name]] of Object.entries(REACTIONS)){
    const b=make('button','direct-react-choice',mark),on=m.reaction===key;b.type='button';b.setAttribute('aria-label',name);b.title=name;
    b.setAttribute('aria-pressed',String(on));b.onclick=()=>save(on?'':key);pill.append(b);
   }
   const b=make('button','direct-react-copy','복사');b.type='button';b.onclick=copy;pill.append(b);
   bubble.append(pill);
  }else pill.remove();
  if(shown){
   const b=make(mine?'span':'button','direct-reaction',shown[0]);b.setAttribute(mine?'role':'type',mine?'img':'button');
   b.setAttribute('aria-label',mine?'받은 반응: '+shown[1]:'내 반응: '+shown[1]+', 바꾸기');if(!mine){b.setAttribute('aria-expanded',String(open));b.onclick=toggle}host.append(b);
  }
  if(problem){const note=make('span','tiny',problem);note.setAttribute('role','alert');host.append(note)}
 }
 if(!mine){
  add.onclick=toggle;bubble.append(add);
  // Two quick taps leave a heart, as on a picture in Greenhouses. A long press on a touch screen opens the choice.
  bubble.ondblclick=e=>{if(e.target.closest('button'))return;getSelection()?.removeAllRanges();if(m.reaction!=='heart')void save('heart')};
  const release=()=>{clearTimeout(hold);press=null};
  bubble.addEventListener('pointerdown',e=>{release();if(e.pointerType!=='touch'||e.target.closest('button'))return;press=[e.clientX,e.clientY];hold=setTimeout(()=>{press=null;show(true)},450)});
  bubble.addEventListener('pointermove',e=>{if(press&&Math.hypot(e.clientX-press[0],e.clientY-press[1])>10)release()});
  for(const kind of ['pointerup','pointercancel'])bubble.addEventListener(kind,release);
  bubble.addEventListener('contextmenu',e=>{if(press||open)e.preventDefault()});
  item.addEventListener('keydown',e=>{if(e.key==='Escape'&&open){e.preventDefault();e.stopPropagation();toggle()}});
 }
 paint();item.append(host);
 // A reading that began before the last save is out of date.
 return (reaction,asked)=>{if(!open&&!busy&&asked>=saved&&(m.reaction||'')!==(reaction||'')){m.reaction=reaction;paint()}};
}
// One conversation renderer. Dates are grouped in KST; no message text is interpolated as HTML.
function renderDirectConversation(target,rows,self){
 const timestamp=m=>{const n=Number(m.created);return Number.isFinite(n)&&n>0?studioTimestampMillis(n):0};
 let lastDay='',lastSender='',lastTime='';const lastMine=rows.reduce((last,m,i)=>m.sender===self?i:last,-1);
 rows.forEach((m,i)=>{
  const created=timestamp(m);
  const day=created?seoulConversationDay(m.created):'',time=created?seoulConversationTime(m.created):orderDate(m),mine=m.sender===self;
  if(day&&day!==lastDay){target.append(make('div','direct-date-separator',day));lastSender='';lastTime='';lastDay=day}
  const item=make('div','direct-message-row'+(mine?' mine':'')),bubble=make('div','direct-bubble'+(mine?' mine':''));if(m.id)item.dataset.message=m.id;
  const about=messageReferenceText(m);if(about)bubble.append(make('span','direct-lesson',about));
  bubble.append(make('p','',m.text));item.append(bubble);
  if(self==='student'&&m.change_open&&m.lesson.date>today()){
   const choose=button('다른 시간 고르기','secondary',()=>openRequestedChange(m.lesson.id));
   choose.dataset.changeDay=m.lesson.date;bubble.append(choose);
  }
  if(m.id)messageReaction(m,item,bubble,mine,reaction=>api('studio/direct-messages',{action:'react',id:m.id,reaction,...(self==='teacher'?{owner:m.owner}:{})}));
  const labels=[],next=rows[i+1];
  // In 내 정보 the time and receipt share the last bubble of each minute.
  const showTime=self==='student'
   ? !created||next?.sender!==m.sender||Math.floor(timestamp(next)/60000)!==Math.floor(created/60000)
   : lastSender!==m.sender||lastTime!==time;
  if(showTime)labels.push(time);
  if(mine&&i===lastMine)labels.push(m[self==='teacher'?'student_read':'teacher_read']?(self==='teacher'?'Read':'읽음'):(self==='teacher'?'Unread':'읽지 않음'));
  if(labels.length)item.append(make('span','tiny direct-message-meta',labels.join(' · ')));
  target.append(item);lastSender=m.sender;lastTime=time;
 });
}
// One 1:1 conversation on screen. It opens on the newest messages, adds older ones on request, and
// afterwards asks the server only whether those newest messages changed. Every screen that shows
// one keeps its own object, so a slow answer for another student never reaches this one.
function directConversation(self,ownerId='',about={}){
 let rows=[],more=false,version='',seen=null;
 const read=extra=>req('?'+new URLSearchParams({...(ownerId?{owner:ownerId}:{}),...about,limit:50,...extra}));
 const chat={
  get rows(){return rows},lesson:null,
  // Whether the messages differ from the last reading.
  async load(){
   const d=await read(version?{version}:{});if(d.unchanged)return false;
   const fresh=d.messages||[],state=JSON.stringify(fresh),first=fresh[0]?.id,at=first?rows.findIndex(m=>m.id===first):-1;
   if(at>0)rows=[...rows.slice(0,at),...fresh];
   else{rows=fresh;more=!!d.older}
   if(d.lesson)chat.lesson=d.lesson;
   version=d.version||'';
   const changed=state!==seen;seen=state;return changed;
  },
  async older(target){
   const first=rows[0]?.id,d=await read({before:first});
   if(rows[0]?.id!==first)return;
   rows=[...d.messages,...rows];more=d.older;
   const below=target.scrollHeight-target.scrollTop;
   chat.draw(target);target.scrollTop=target.scrollHeight-below;
   target.querySelector('.direct-older')?.focus({preventScroll:true});
  },
  draw(target){
   const held=target.contains(document.activeElement)&&document.activeElement.closest('.direct-message-row')?.dataset.message;
   target.replaceChildren();
   if(more){
    const b=button('이전 메시지','secondary direct-older',async()=>{
     b.disabled=true;
     try{if(b.isConnected)await chat.older(target)}catch(e){b.disabled=false;b.textContent='다시 시도';b.title=e.message}
    });target.append(b);
   }
   renderDirectConversation(target,rows,self);
   if(held)[...target.querySelectorAll('.direct-message-row')].find(r=>r.dataset.message===held)?.querySelector('button')?.focus({preventScroll:true});
  },
  // Draw what arrived without moving someone who is reading further up.
  update(target){
   const top=target.scrollTop,near=target.scrollHeight-top-target.clientHeight<60;
   chat.draw(target);target.scrollTop=near?target.scrollHeight:top;
  },
  unread(){return rows.filter(m=>m.sender!==self&&!m[self+'_read']).map(m=>m.id)},
  // An open choice or selected words would be lost if the messages were drawn again.
  held(target){const picked=getSelection();return !!target.querySelector('.direct-react-pill')||!!picked&&!picked.isCollapsed&&target.contains(picked.anchorNode)}
 };
 return chat;
}
// Keep an open conversation current. A failed check stays quiet: the next one follows soon.
function watchConversation(refresh){
 let busy=false;
 setInterval(async()=>{if(busy||document.hidden)return;busy=true;try{await refresh()}catch{}finally{busy=false}},5000);
}
async function openRequestedChange(id){
 const identity=qaIdentity(),note=$('#profileDirectStatus');note.textContent='';
 try{
  const {records}=await api('student/history');if(qaIdentity()!==identity)return;
  const r=records.find(x=>x.id===id);
  if(!r?.change_requested)return loadProfileMessages();
  startLessonChange(r);
 }catch(e){note.textContent=e.message}
}
function shownStudents(){
 const q=search.value.trim().toLowerCase();
 return people.filter(p=>(p.name+' '+p.username+' '+p.id).toLowerCase().includes(q));
}
function syncPicks(){
 const shown=shownStudents(),count=shown.filter(p=>picked.has(p.id)).length;
 for(const box of students.querySelectorAll('input'))box.checked=picked.has(box.value);
 pickAll.disabled=!shown.length;pickAll.checked=!!count&&count===shown.length;pickAll.indeterminate=!!count&&count<shown.length;
 $('#directPickText').textContent=picked.size?picked.size+' selected':'Select all';
 pickClear.hidden=!picked.size;pickWrite.hidden=!picked.size;pickWrite.textContent='Message '+countLabel(picked.size);
}
function pick(ids,on){
 if(!valid())return;
 for(const id of ids)on?picked.add(id):picked.delete(id);
 if(picked.size&&!mobile.matches)showGroup();
 else if(!picked.size&&owner===GROUP)clearConversation();
 syncPicks();
}
function showGroup(){
 if(!valid()||!picked.size)return;
 if(owner!==GROUP){
  saveDraft();owner=GROUP;epoch++;teacherComposer.value=drafts.get(GROUP)||'';status.textContent='';
  for(const row of students.querySelectorAll('[aria-current]'))row.removeAttribute('aria-current');
 }
 setConversation({name:'To '+countLabel(picked.size)+' · sent privately to each'});
 const names=make('ul','direct-group-names');
 for(const person of people)if(picked.has(person.id))names.append(make('li','',person.name));
 messages.replaceChildren(names);f.hidden=false;syncTeacherSend();resizeTeacherComposer();
}
function directory(){
 const q=search.value.trim();students.replaceChildren();
 for(const person of shownStudents()){
  const line=make('div','direct-student-line'),label=make('label','direct-pick'),box=make('input');
  box.type='checkbox';box.value=person.id;box.setAttribute('aria-label','Select '+person.name);
  box.onchange=()=>pick([person.id],box.checked);label.append(box);
  // While students are picked, the whole row toggles instead of discarding the selection.
  const b=button('', 'secondary direct-student-row',()=>picked.size?pick([person.id],!picked.has(person.id)):selectStudent(person.id));
  b.dataset.owner=person.id;if(person.id===owner)b.setAttribute('aria-current','true');
  const avatar=make('span','direct-student-avatar',String(person.name||'?').trim().charAt(0)||'?');avatar.setAttribute('aria-hidden','true');
  b.append(avatar,make('span','direct-student-name',person.name+(person.needs_reply?' · 답변 대기':'')));
  if(person.unread){const badge=make('span','direct-unread',String(person.unread));badge.setAttribute('aria-label',person.unread+' unread messages');b.append(badge)}
  const chevron=make('span','direct-chevron','›');chevron.setAttribute('aria-hidden','true');b.append(chevron);line.append(label,b);students.append(line);
 }
 if(!students.children.length)students.append(make('p','tiny direct-list-empty',q?'No matching students.':'No students.'));
 syncPicks();
}
function setConversation(person){
 d.dataset.conversation=String(!!person);recipient.hidden=!person;recipient.textContent=person?.name||'';
 syncDirectViewport();
}
function selectStudent(id){
 if(!valid())return;const person=people.find(p=>p.id===id);if(!person)return;
 saveDraft();picked.clear();owner=id;teacherComposer.value=drafts.get(id)||'';setConversation(person);directory();syncTeacherSend();
 if(mobile.matches)heading.focus({preventScroll:true});
 load();
}
function clearConversation(){
 saveDraft();owner='';epoch++;setConversation(null);f.hidden=true;teacherComposer.value='';status.textContent='';
 messages.replaceChildren(make('p','tiny direct-empty','Select a student.'));
}
function showDirectory(){
 if(!valid())return;const previous=owner;clearConversation();
 directory();const row=[...students.querySelectorAll('button')].find(b=>b.dataset.owner===previous);
 (row||(previous===GROUP?pickAll:search)).focus({preventScroll:true});
}
async function load(){
 const e=++epoch,selected=owner;
 if(!valid()||!selected||selected===GROUP)return;
 f.hidden=true;messages.replaceChildren();status.textContent='Loading…';
 try{
  const chat=directConversation('teacher',selected);await chat.load();if(!valid()||e!==epoch)return;
  dialogChat=chat;chat.draw(messages);
  if(!chat.rows.length)messages.append(make('p','tiny direct-empty','Start a conversation.'));
  f.hidden=false;syncTeacherSend();resizeTeacherComposer();messages.scrollTop=messages.scrollHeight;status.textContent='';
  await readDialog(selected,e);
 }catch(err){if(valid()&&e===epoch)status.textContent=err.message}
}
async function readDialog(selected,e){
 const ids=dialogChat.unread();if(!ids.length)return;
 await req('',{owner:selected,action:'read',ids});
 if(valid()&&e===epoch){const person=people.find(p=>p.id===selected);if(person)person.unread=0;directory();syncSiteNotices();}
}
watchConversation(async()=>{
 const selected=owner,e=epoch,chat=dialogChat;
 if(!valid()||!selected||selected===GROUP||!chat||f.hidden||sending.has(selected)||chat.held(messages))return;
 if(!await chat.load()||!valid()||e!==epoch)return;
 chat.update(messages);await readDialog(selected,e);
});
async function open(initialOwner=''){
 const identity=qaIdentity();if(!identity)return;
 if(identity.startsWith('student:')){if(d.open)d.close();openProfile();selectProfilePane('messages');return;}
 if(identity!=='teacher')return;
 if(d.open){if(initialOwner)selectStudent(initialOwner);return;}
 role=identity;const current=++session;epoch++;owner='';people=[];picked.clear();syncPicks();drafts.clear();sending.clear();
 f.reset();f.hidden=true;teacherComposer.style.height='';syncTeacherSend();
 search.value='';messages.replaceChildren(make('p','tiny direct-empty','Select a student.'));students.replaceChildren();status.textContent='';
 setConversation(null);d.showModal();syncDirectViewport();
 window.visualViewport?.addEventListener('resize',syncDirectViewport);
 window.visualViewport?.addEventListener('scroll',syncDirectViewport);
 if(local){status.textContent='Private messages require the live server.';return}
 status.textContent='Loading…';
 try{
  const data=await req();if(!valid()||current!==session)return;
  // Same A–Z order as the Students list.
  people=(data.students||[]).sort(compareStudentNames);status.textContent='';directory();
  if(typeof initialOwner==='string'&&people.some(p=>p.id===initialOwner))selectStudent(initialOwner);
 }catch(err){if(valid()&&current===session)status.textContent=err.message}
}
// The student conversation lives in 내 정보; the teacher directory remains a dialog.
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
 const otherControl=panel.closest('#profile')?.querySelector('#profilePhotoEditor:not([hidden])');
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
  const chat=profileState.chat??=directConversation('student');
  await chat.load();if(!profileValid(identity,generation))return;
  if(profileState.sending)profileState.follow=true;
  else rememberProfileScroll();
  chat.draw(list);
  if(!chat.rows.length)list.append(make('p','tiny profile-message-empty','아직 메시지가 없습니다.'));
  form.hidden=false;note.textContent='';
  if(!profileState.follow)list.scrollTop=profileState.top;
  scheduleProfileLayout();
  await readProfileMessages(chat,identity,generation);
 }catch(err){if(profileValid(identity,generation))note.textContent=err.message}
 finally{if(profileValid(identity,generation))refresh.disabled=profileState.sending}
}
async function readProfileMessages(chat,identity,generation){
 const ids=chat.unread();if(!ids.length)return;
 await req('',{action:'read',ids});if(profileValid(identity,generation))syncSiteNotices();
}
watchConversation(async()=>{
 const identity=profileIdentity(),generation=profileEpoch,state=profileState,chat=state?.chat;
 if(!chat||!profileValid(identity,generation)||form.hidden||!panel.getClientRects().length||state.sending||chat.held(list))return;
 if(!await chat.load()||!profileValid(identity,generation)||state.sending)return;
 chat.update(list);rememberProfileScroll();scheduleProfileLayout();
 await readProfileMessages(chat,identity,generation);
});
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
window.openDirectMessage=open;window.directConversation=directConversation;window.watchConversation=watchConversation;window.messageReaction=messageReaction;
watchConversation(()=>refreshTeacherChat());
$('#directTeacherOpen').onclick=()=>open();
$('#directClose').onclick=()=>d.close();
back.onclick=showDirectory;
pickAll.onchange=()=>pick(shownStudents().map(p=>p.id),pickAll.checked);
pickClear.onclick=()=>{pick([...picked],false);pickAll.focus({preventScroll:true})};
pickWrite.onclick=()=>{showGroup();heading.focus({preventScroll:true})};
search.oninput=directory;
d.addEventListener('close',()=>{
 if(d.open)return;
 globalThis.refreshTeacherInbox?.();
 session++;epoch++;role='';owner='';people=[];picked.clear();drafts.clear();sending.clear();f.reset();f.hidden=true;teacherComposer.style.height='';syncTeacherSend();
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
 const recipients=selected===GROUP?[...picked]:[selected];
 try{
  if(selected===GROUP){
   // Reuse the ID when the same send is retried, so nobody receives it twice.
   const key=JSON.stringify([recipients,value]);
   if(batch.key!==key)batch={key,id:Array.from(crypto.getRandomValues(new Uint8Array(16)),n=>n.toString(16).padStart(2,'0')).join('')};
   await req('',{owners:recipients,action:'send_many',text:value,request_id:batch.id});
   batch={key:'',id:''};
  }else await req('',{owner:selected,action:'send',text:value});
  if(!valid()||current!==session)return;
  for(const person of people)if(recipients.includes(person.id))person.needs_reply=false;
  notifyTeacherAttentionChanged();
  drafts.delete(selected);
  if(selected===GROUP){
   teacherComposer.value='';picked.clear();showDirectory();drafts.delete(GROUP);
   status.textContent='Sent to '+countLabel(recipients.length)+'.';return;
  }
  directory();
  if(owner===selected){teacherComposer.value='';await load()}
 }catch(err){
  if(valid()&&current===session&&owner===selected)status.textContent=err.message;
 }finally{
  if(valid()&&current===session){sending.delete(selected);syncTeacherSend()}
 }
};
})();
