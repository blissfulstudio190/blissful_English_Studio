// Pro: the member's Reader plan, the teacher's switch on a student's page, and the code list.
const proUntil=seconds=>{
 const parts=stamp=>new Date(stamp).toLocaleDateString('sv-SE',{timeZone:'Asia/Seoul'}).split('-').map(Number);
 const [year,month,day]=parts(seconds*1000);
 return (year===parts(Date.now())[0]?'':year+'년 ')+month+'월 '+day+'일까지';
};
// Around 850 characters are read aloud in a minute at normal speed.
function voiceTimeLabel(characters){
 const exact=characters/850,minutes=Math.round(exact/(exact<20?5:10))*(exact<20?5:10);
 if(minutes<5)return '5분 미만';
 const hours=Math.floor(minutes/60),rest=minutes%60;
 return '약 '+[hours&&hours+'시간',rest&&rest+'분'].filter(Boolean).join(' ');
}
window.studioProAccount=(()=>{
 const panel=document.getElementById('profileProAccount');
 if(!panel)return;
 const form=panel.querySelector('form'),field=form.elements.code,code=panel.querySelector('details'),summary=panel.querySelector('.pro-account-summary'),status=panel.querySelector('[role=status]');
 let version=0;
 const allowed=()=>!!student&&!admin&&!student.guest_trial&&!local&&!config.review&&!window.studioStudentPreview;
 function describe(d){
  const until=d.until?' · '+proUntil(d.until):'';
  if(d.pro)return d.source==='pass'?'Pro · 기존 수강권 혜택'+until:'Pro'+until;
  if(d.free_voice_remaining===null)return '무료 · 지금은 음성 무제한';
  return '무료 · '+(d.free_voice_remaining>0?'음성 '+voiceTimeLabel(d.free_voice_remaining)+' 남음':'새 음성은 기기 음성으로 재생');
 }
 function show(d){
  summary.textContent=describe(d);
  // A purchase alone no longer hides code entry. Honor existing pass benefits.
  code.hidden=d.pro&&(d.source==='pass'||!d.until);
  panel.hidden=false;
 }
 async function request(data){
  const v=++version,owner=student?.id,current=()=>v===version&&allowed()&&student.id===owner;
  const submit=form.querySelector('button');submit.disabled=true;setStudioNotice(status);
  try{
   const d=await studioJsonRequest('student/pro',data,undefined,{noStore:true});
   if(!current())return;
   show(d);
   if(data){field.value='';code.open=false;studioToast('Pro 코드를 등록했어요.')}
  }catch(error){if(current()&&data)setStudioNotice(status,error.message,'error')}
  finally{submit.disabled=false}
 }
 form.onsubmit=event=>{event.preventDefault();if(allowed())void request({code:field.value})};
 function open(){
  // Nothing is shown until the plan is known, so another member's never stays on screen.
  panel.hidden=true;field.value='';code.open=false;
  if(allowed())void request();
 }
 return {open};
})();
function studentProSwitch(owner){
 const box=make('div','student-info-line student-pro-switch'),label=make('label'),toggle=make('input'),note=make('span','tiny');
 toggle.type='checkbox';toggle.setAttribute('role','switch');note.setAttribute('role','status');
 const paint=()=>{
  toggle.checked=!!owner.pro?.granted;
  note.textContent=[owner.pro?.until&&proUntil(owner.pro.until),owner.pro?.lesson&&'기존 수강권으로 이용 중'].filter(Boolean).join(' · ');
 };
 toggle.onchange=async()=>{
  const on=toggle.checked,current=()=>box.isConnected&&isManagedStudent(owner.id);
  if(!on&&owner.pro?.until&&!confirm(proUntil(owner.pro.until)+' 이용할 수 있는 Pro를 끌까요?')){paint();return}
  toggle.disabled=true;
  try{
   const {pro}=await studioJsonRequest('admin/student-pro',{student_id:owner.id,pro:on},undefined,{noStore:true});
   owner.pro=pro;if(current())paint();
  }catch(error){if(current()){paint();note.textContent=error.message}}
  finally{toggle.disabled=false}
 };
 label.append(toggle,'Pro');box.append(label,note);paint();
 return box;
}
window.studioProCodesAdmin=(()=>{
 const panel=document.getElementById('proCodesAdmin');
 if(!panel)return;
 const form=panel.querySelector('form'),status=panel.querySelector('[role=status]'),list=document.getElementById('proCodesList');
 let version=0;
 const allowed=()=>!!admin&&!student&&!config.review&&!local&&!window.studioStudentPreview;
 const length=days=>days===null?'기간 제한 없음':days===365?'1년':days+'일';
 function describe(row){
  if(row.state==='ready')return length(row.days)+' · 사용 전';
  if(row.state==='revoked')return (row.member?row.member+' · ':'')+'중지됨';
  return row.member+' · '+(row.until?proUntil(row.until):'기간 제한 없음')+(row.state==='ended'?' · 종료':' 사용 중');
 }
 function create(row){
  const line=make('div','pro-code-row'),copy=make('div','pro-code-copy'),actions=make('div','studio-action-group');
  copy.append(make('span','pro-code',row.code),make('span','tiny',describe(row)));
  if(row.state==='ready')actions.append(button('복사','secondary',async()=>{
   try{await copyStudioText(row.code);studioToast('코드를 복사했어요.')}
   catch{setStudioNotice(status,'복사하지 못했어요. 코드를 길게 눌러 복사해 주세요.','error')}
  }));
  if(row.state==='ready'||row.state==='active')actions.append(button('중지','secondary',()=>{
   if(row.state==='active'&&!confirm(row.member+'님의 Pro를 중지할까요?'))return;
   void request({action:'revoke',id:row.id},'코드를 중지했어요.');
  }));
  line.append(copy,actions);
  return line;
 }
 async function request(data,done){
  if(!allowed()||!panel.open)return;
  const v=++version,current=()=>v===version&&allowed();
  form.querySelector('button').disabled=true;setStudioNotice(status);
  try{
   const {codes}=await studioJsonRequest('admin/pro-codes',data,undefined,{noStore:true});
   if(!current())return;
   list.replaceChildren(...codes.map(create));
   if(done)studioToast(done);
  }catch(error){if(current())setStudioNotice(status,error.message,'error')}
  finally{if(v===version)form.querySelector('button').disabled=false}
 }
 form.onsubmit=event=>{event.preventDefault();const days=form.elements.days.value;void request({action:'create',days:days?Number(days):null},'코드를 만들었어요.')};
 panel.addEventListener('toggle',()=>{if(panel.open)void request()});
 function sync(){
  panel.hidden=!allowed();
  if(panel.hidden){version++;panel.open=false;list.replaceChildren();setStudioNotice(status)}
 }
 return {sync};
})();
