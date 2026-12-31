// Connect the separate Favbread app. The app opens this page and the member agrees with one press.
// A code to type is for a phone other than the one showing the website.
const studentApp=(()=>{
 const box=$('#appSettings'),code=$('#appCode'),makeCode=$('#appCodeNew'),list=$('#appDevices'),feedback=$('#appSettingsStatus');
 const ask=$('#appConsent'),yes=$('#appConsentYes'),back=$('#appConsentBack'),said=$('#appConsentStatus');
 let owner='',timer;
 // The request waits here through a sign-in, which can leave the site and come back. It names nobody and opens nothing alone.
 const waiting='favbread-link';
 const allowed=()=>config.favbreadApp&&student&&!student.guest_trial&&!admin&&!local&&!config.review&&!window.studioStudentPreview;
 function pending(value){try{if(value===undefined)return sessionStorage.getItem(waiting)||'';value?sessionStorage.setItem(waiting,value):sessionStorage.removeItem(waiting)}catch{}return ''}
 {
  const url=new URL(location.href),challenge=url.searchParams.get('app');
  if(challenge!==null){url.searchParams.delete('app');history.replaceState(history.state,'',url.href);if(/^[a-f0-9]{64}$/.test(challenge))pending(challenge)}
 }
 // While the question is asked, the profile shows nothing else.
 const setAsking=on=>{ask.hidden=!on;$('#profile').toggleAttribute('data-app-consent',on)};
 function consent(){
  const show=!!pending()&&!!allowed();
  if(show&&ask.hidden){yes.hidden=false;yes.disabled=false;back.hidden=true;said.hidden=true;$('#appConsentNo').textContent='취소'}
  setAsking(show);
 }
 const tell=(value,error=false)=>{said.setAttribute('role',error?'alert':'status');said.textContent=value;said.hidden=false};
 $('#appConsentNo').onclick=()=>{pending('');setAsking(false);back.removeAttribute('href');if($('#profile').dataset.activePane==='personal')void profile()};
 yes.onclick=async()=>{
  const id=student?.id,challenge=pending();if(!id||!challenge)return;
  yes.disabled=true;said.hidden=true;
  try{
   const r=await api('student/app-code',{challenge});if(student?.id!==id)return;
   // Some browsers open an app only from a press, so the same way back stays on the page.
   back.href='favbread://link?code='+encodeURIComponent(r.code);back.hidden=false;yes.hidden=true;
   $('#appConsentNo').textContent='닫기';tell('앱이 열리지 않으면 앱으로 돌아가기를 눌러 주세요.');back.focus();
   location.href=back.href
  }catch(e){if(student?.id===id){yes.disabled=false;tell(e.message,true)}}
 };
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
  if(!allowed())return;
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
 return {profile,consent}
})();
