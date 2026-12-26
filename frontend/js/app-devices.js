// Connect the separate Favbread app from 내 정보. The code is shown once, here, and works for ten minutes.
const studentApp=(()=>{
 const box=$('#appSettings'),code=$('#appCode'),makeCode=$('#appCodeNew'),list=$('#appDevices'),feedback=$('#appSettingsStatus');
 let owner='',timer;
 function message(value='',error=false){feedback.setAttribute('role',error?'alert':'status');feedback.textContent=value;feedback.hidden=!value}
 function hideCode(){clearTimeout(timer);code.hidden=true;code.replaceChildren();makeCode.textContent='연결 코드 만들기'}
 const mine=id=>student?.id===id&&owner===id;
 const day=seconds=>new Date(seconds*1000).toLocaleDateString('ko-KR',{timeZone:'Asia/Seoul',month:'long',day:'numeric'});
 function paint(devices){
  list.replaceChildren(...devices.map(d=>{
   const row=make('div'),name=make('span','',d.name);name.append(make('small','','마지막 사용 '+day(d.seen)));
   const remove=button('연결 끊기','link',async()=>{
    const id=owner;remove.disabled=true;message();
    try{const r=await api('student/app-devices/remove',{id:d.id});if(mine(id)){paint(r.devices);message(d.name+' 연결을 끊었어요.')}}
    catch(e){if(mine(id)){remove.disabled=false;message(e.message,true)}}
   });
   remove.setAttribute('aria-label',d.name+' 연결 끊기');row.append(name,remove);return row
  }))
 }
 async function profile(){
  box.hidden=true;owner='';hideCode();message();list.replaceChildren();
  if(!config.favbreadApp||!student||student.guest_trial||admin||local||config.review||window.studioStudentPreview)return;
  const id=owner=student.id;
  try{const r=await api('student/app-devices',null,'GET',{noStore:true});if(!mine(id))return;paint(r.devices);box.hidden=false}
  catch{/* The rest of the profile stays usable during an outage. */}
 }
 makeCode.onclick=async()=>{
  const id=owner;makeCode.disabled=true;message();
  try{
   const r=await api('student/app-code',{});if(!mine(id))return;
   hideCode();code.append(make('strong','',r.code),'10분 안에 앱에 입력해 주세요. 다른 사람에게 알려주지 마세요.');code.hidden=false;makeCode.textContent='새 코드 만들기';
   timer=setTimeout(hideCode,r.seconds*1000)
  }catch(e){if(mine(id))message(e.message,true)}
  finally{makeCode.disabled=false}
 };
 // Coming back from the app shows the phone that has just connected.
 document.addEventListener('visibilitychange',async()=>{
  const id=owner;if(document.hidden||box.hidden||!mine(id))return;
  try{const r=await api('student/app-devices',null,'GET',{noStore:true});if(!mine(id))return;if(r.devices.length>list.childElementCount)hideCode();paint(r.devices)}catch{}
 });
 return {profile}
})();
