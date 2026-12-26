// Pro: the member's account status and code, and the teacher's code list.
const proUntil=seconds=>new Date(seconds*1000).toLocaleDateString('sv-SE',{timeZone:'Asia/Seoul'}).replaceAll('-','.')+'까지';
window.studioProAccount=(()=>{
 const panel=document.getElementById('profileProAccount');
 if(!panel)return;
 const form=panel.querySelector('form'),field=form.elements.code,summary=panel.querySelector('.pro-account-summary'),status=panel.querySelector('[role=status]');
 let version=0;
 const allowed=()=>!!student&&!admin&&!student.guest_trial&&!local&&!config.review&&!window.studioStudentPreview;
 function show(d){
  panel.dataset.pro=String(d.pro);
  summary.textContent=d.pro?'음성과 문서 무제한'+(d.source==='pass'?' · 수강권 포함':'')+(d.until?' · '+proUntil(d.until):' · 기간 제한 없음'):
   d.free_voice_remaining===null?'무료 · 지금은 음성을 제한 없이 이용할 수 있어요':
   d.free_voice_remaining>0?'무료 · 새 음성 '+d.free_voice_remaining.toLocaleString()+'자 남음':'무료 · 새 음성을 모두 사용했어요';
  form.hidden=d.pro&&d.source==='code'&&!d.until;
 }
 async function request(data){
  const v=++version,owner=student?.id,current=()=>v===version&&allowed()&&student.id===owner;
  if(!allowed())return;
  const submit=form.querySelector('button');submit.disabled=true;setStudioNotice(status);
  try{
   const d=await studioJsonRequest('student/pro',data,undefined,{noStore:true});
   if(!current())return;
   show(d);
   if(data){field.value='';studioToast('Pro 코드를 등록했어요.')}
  }catch(error){if(current())setStudioNotice(status,error.message,'error')}
  finally{submit.disabled=false}
 }
 form.onsubmit=event=>{event.preventDefault();void request({code:field.value})};
 function open(){
  panel.hidden=!allowed();
  summary.textContent='';field.value='';form.hidden=false;
  void request();
 }
 return {open};
})();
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
