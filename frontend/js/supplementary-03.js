
(()=>{let owner='',people=[],epoch=0,role='';const d=$('#directDialog'),f=$('#directForm'),status=$('#directStatus');const valid=()=>d.open&&role===qaIdentity();const req=(suffix='',data)=>api('studio/direct-messages'+suffix,data);
// One conversation renderer. Dates are grouped in KST; no message text is interpolated as HTML.
function renderDirectConversation(target,rows,self){
 const dayFormat=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',year:'numeric',month:'long',day:'numeric'});
 const timeFormat=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',hour:'numeric',minute:'2-digit'});
 let lastDay='',lastSender='',lastTime='';const lastMine=rows.reduce((last,m,i)=>m.sender===self?i:last,-1);
 rows.forEach((m,i)=>{
  const numeric=Number(m.created),stamp=Number.isFinite(numeric)&&numeric>0?new Date(numeric<1e12?numeric*1000:numeric):null;
  const day=stamp?dayFormat.format(stamp):'',time=stamp?timeFormat.format(stamp):orderDate(m),mine=m.sender===self;
  if(day&&day!==lastDay){target.append(make('div','direct-date-separator',day));lastSender='';lastTime='';lastDay=day}
  const item=make('div','direct-message-row'+(mine?' mine':'')),bubble=make('div','direct-bubble'+(mine?' mine':''));
  bubble.append(make('p','',m.text));item.append(bubble);
  const labels=[];if(lastSender!==m.sender||lastTime!==time)labels.push(time);
  if(mine&&i===lastMine)labels.push(m[self==='teacher'?'student_read':'teacher_read']?(self==='teacher'?'Read':'읽음'):(self==='teacher'?'Unread':'읽지 않음'));
  if(labels.length)item.append(make('span','tiny direct-message-meta',labels.join(' · ')));
  target.append(item);lastSender=m.sender;lastTime=time;
 });
}
function directory(){const q=$('#directSearch').value.toLowerCase();$('#directStudents').replaceChildren();for(const p of people.filter(p=>(p.name+' '+p.username+' '+p.id).toLowerCase().includes(q))){const b=button(p.name+(p.unread?' ('+p.unread+')':''),'secondary',()=>{owner=p.id;f.reset();load()});$('#directStudents').append(b)}}
async function load(){const e=++epoch,selected=owner;f.hidden=true;$('#directMessages').replaceChildren();status.textContent='';try{const data=await req(role==='teacher'?'?owner='+encodeURIComponent(selected):'');if(!valid()||e!==epoch)return;const rows=data.messages||[];renderDirectConversation($('#directMessages'),rows,role==='teacher'?'teacher':'student');if(!rows.length)$('#directMessages').append(make('p','tiny',role==='teacher'?'Start a conversation.':'아직 메시지가 없습니다.'));f.hidden=false;$('#directMessages').scrollTop=$('#directMessages').scrollHeight;const field=role==='teacher'?'teacher_read':'student_read',ids=rows.filter(m=>!m[field]).map(m=>m.id);if(ids.length)await req('',{owner:selected,action:'read',ids});}catch(err){if(valid()&&e===epoch)status.textContent=err.message}}
async function open(initialOwner=''){role=qaIdentity();if(!role)return;if(role.startsWith('student:')){if(d.open)d.close();openProfile();selectProfilePane('messages');return;}owner='';people=[];f.reset();f.hidden=true;$('#directMessages').replaceChildren();$('#directStudents').replaceChildren();status.textContent='';$('#directDirectory').hidden=role!=='teacher';$('#directHeadingText').textContent=role==='teacher'?'Private Messages':'개인 메시지';$('#directClose').textContent=role==='teacher'?'Close':'닫기';f.elements.text.placeholder=role==='teacher'?'Message':'메시지를 입력하세요';f.querySelector('button').textContent=role==='teacher'?'Send':'보내기';d.showModal();if(local){status.textContent=role==='teacher'?'Private messages require the live server.':'실제 웹사이트에서 메시지를 이용할 수 있습니다.';return}if(role==='teacher'){try{const data=await req();if(valid()){people=data.students||[];directory();if(typeof initialOwner==='string'&&people.some(p=>p.id===initialOwner)){owner=initialOwner;await load()}else $('#directMessages').textContent='Select a student.'}}catch(err){if(valid())status.textContent=err.message}}else load()}
// The student conversation lives in My Profile; the teacher directory remains a dialog.
const panel=$('#profileDirectPanel'),list=$('#profileDirectMessages'),form=$('#profileDirectForm'),note=$('#profileDirectStatus'),refresh=$('#profileDirectRefresh'),send=form.querySelector('button');
let profileEpoch=0,profileOwner='',profileSending=false;
const composer=form.elements.text;
if(!window.CSS?.supports?.('field-sizing','content')){
 composer.addEventListener('input',()=>{composer.style.height='auto';composer.style.height=Math.min(composer.scrollHeight+2,144)+'px'});
 form.addEventListener('reset',()=>{composer.style.height=''});
}
const profileIdentity=()=>{const identity=qaIdentity();return currentStudioView==='profile'&&identity.startsWith('student:')?identity:''};
const profileValid=(identity,epoch)=>!!identity&&profileIdentity()===identity&&profileOwner===identity&&profileEpoch===epoch;
function clearProfileMessages(){profileEpoch++;profileOwner='';profileSending=false;panel.hidden=true;form.hidden=true;form.reset();list.replaceChildren();note.textContent='';refresh.disabled=false;send.disabled=false;}
async function loadProfileMessages(){
 const identity=profileIdentity();if(!identity){clearProfileMessages();return}
 if(profileOwner!==identity){clearProfileMessages();profileOwner=identity}
 const generation=++profileEpoch;panel.hidden=false;refresh.disabled=true;note.textContent='불러오는 중…';
 if(local){form.hidden=true;note.textContent='실제 웹사이트에서 메시지를 이용할 수 있습니다.';refresh.disabled=false;return}
 try{
  const data=await req();if(!profileValid(identity,generation))return;
  const rows=data.messages||[],follow=list.scrollHeight-list.scrollTop-list.clientHeight<50,previousTop=list.scrollTop;list.replaceChildren();
  renderDirectConversation(list,rows,'student');

  if(!rows.length)list.append(make('p','tiny profile-message-empty','아직 메시지가 없습니다.'));
  form.hidden=false;list.scrollTop=follow||profileSending?list.scrollHeight:previousTop;note.textContent='';
  const ids=rows.filter(m=>m.sender==='teacher'&&!m.student_read).map(m=>m.id);
  if(ids.length){await req('',{action:'read',ids});if(profileValid(identity,generation))syncSiteNotices();}
 }catch(err){if(profileValid(identity,generation))note.textContent=err.message}
 finally{if(profileValid(identity,generation))refresh.disabled=false}
}
refresh.onclick=()=>{if(!profileSending)loadProfileMessages()};
form.onsubmit=async e=>{
 e.preventDefault();const identity=profileIdentity(),generation=profileEpoch,value=form.elements.text.value.trim();if(!profileValid(identity,generation)||profileSending||!value||form.hidden)return;
 profileSending=true;send.disabled=true;refresh.disabled=true;
 try{await req('',{action:'send',text:value});if(profileValid(identity,generation)){form.reset();await loadProfileMessages()}}
 catch(err){if(profileValid(identity,generation))note.textContent=err.message}
 finally{if(profileOwner===identity&&profileIdentity()===identity){profileSending=false;send.disabled=false;refresh.disabled=false}}
};
window.clearProfileDirectMessages=clearProfileMessages;window.loadProfileDirectMessages=loadProfileMessages;
for(const id of ['studentLogout','teacherLogout'])$('#'+id).addEventListener('click',clearProfileMessages);
window.openDirectMessage=open;$('#directTeacherOpen').onclick=()=>open();$('#directClose').onclick=()=>d.close();$('#directSearch').oninput=directory;d.addEventListener('close',()=>{epoch++;role='';owner='';people=[];f.reset();$('#directMessages').replaceChildren();$('#directStudents').replaceChildren()});
f.onsubmit=async e=>{e.preventDefault();if(!valid())return;const selected=owner,identity=role,send=f.querySelector('button'),value=f.elements.text.value.trim();if(!value)return;send.disabled=true;try{await req('',{owner:selected,action:'send',text:value});if(valid()&&role===identity&&owner===selected){f.reset();await load()}}catch(err){if(valid())status.textContent=err.message}finally{send.disabled=false}};
})();
