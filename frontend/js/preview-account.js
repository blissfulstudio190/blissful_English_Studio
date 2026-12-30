// Loaded only in the synthetic student frame. No browser storage or external delivery.
function studioSampleAccount(state){
 const {me,ts,completed,notes,unavailable}=state,account=me.student;
 const notices=[],messages=[],threads=new Map(),contacts=[],reviews=[];
 let sequence=0,revision=0,verification=null;
 const providers=new Set(['google','kakao','naver']);
 const id=()=> 'sample-account-'+(++sequence);
 const now=()=>Math.floor(Date.now()/1000);
 state.notify=row=>{
  notices.unshift({...row,id:id(),created:now(),read:false});
  revision++;
 };
 const direct={id:id(),sender:'teacher',text:'How did your reading go today?',created:ts-300,student_read:false};
 messages.push(direct);
 state.notify({target:'direct_message',title:'새 메시지',detail:direct.text,message_id:direct.id});
 function noticeList(){
  return {items:notices,unread:notices.filter(r=>!r.read).length,revision};
 }
 function noticeAction(data){
  for(let i=notices.length-1;i>=0;i--){
   const r=notices[i];
   if(data.action!=='dismiss_all'&&!data.ids?.includes(r.id))continue;
   if(data.action==='dismiss'||data.action==='dismiss_all')notices.splice(i,1);
   else r.read=data.read!==false;
  }
  revision++;
 }
 function conversation(rows,data){
  if(data?.action==='send'&&data.text?.trim()){
   rows.push({id:id(),sender:'student',text:data.text.trim(),created:now(),teacher_read:false});
  }else if(data?.action==='read'&&Array.isArray(data.ids)){
   for(const row of rows)if(row.sender==='teacher'&&data.ids.includes(row.id))row.student_read=true;
   noticeAction({ids:notices.filter(r=>r.message_id&&data.ids.includes(r.message_id)).map(r=>r.id)});
  }else if(data?.action==='react'){
   const row=rows.find(r=>r.id===data.id&&r.sender==='teacher');
   if(!row)return unavailable();
   row.reaction=data.reaction;
  }else if(data)return unavailable();
  return {ok:true,messages:rows};
 }
 function lessonReviews(data){
  if(data){
   if(reviews.length||data.booking!==completed.id||!data.text?.trim()||![1,2,3,4,5].includes(data.rating))return unavailable();
   const gift_id=id();
   reviews.push({id:id(),created:now(),booking:completed.id,text:data.text.trim(),rating:data.rating,
    valid:true,state:'샘플 후기',reward_units:1,gift_id,gift_status:'approved'});
   state.notify({gift_id,target:'gift_selection',selection_expires:now()+604800,
    title:'음료 선택 미리보기',detail:'실제 기프티콘은 발송되지 않아요.'});
  }
  return {options:reviews.length?[]:[{...completed,reward_units:1}],reviews,pending:reviews.length,paid:0};
 }
 if(typeof document!=='undefined')document.addEventListener('DOMContentLoaded',()=>{
  // A preview must never ask for a real account password.
  for(const field of document.querySelectorAll('input[type=password]')){
   field.disabled=true;
   field.autocomplete='off';
   field.placeholder='샘플 화면에서는 비밀번호를 입력하지 않아요.';
  }
  for(const field of document.querySelectorAll('#profileForm input,#memberPhone'))field.autocomplete='off';
 },{once:true});
 return (key,q,data,write)=>{
  switch(key){
   case 'student/social/accounts':
    if(write)return unavailable();
    return {providers:[...providers],needsPassword:false};
   case 'student/social/unlink':
    if(!write||!providers.delete(data?.provider))return unavailable();
    return {ok:true};
   case 'student/profile':
    if(!write||!data.name?.trim()||!data.email?.trim())return unavailable();
    if(account.phone!==data.phone){account.phone_verified=0;verification=null}
    Object.assign(account,{name:data.name.trim(),email:data.email.trim(),phone:data.phone||''});
    return {student:account};
   case 'student/english-name':
    if(!write)return unavailable();
    for(const field of ['english_first_name','english_middle_initial','english_last_name'])account[field]=String(data[field]||'').trim();
    account.public_id=[account.english_first_name,account.english_last_name.slice(0,1)].filter(Boolean).join(' ');
    return {student:account};
   case 'student/nickname':
    if(!write)return unavailable();
    account.nickname=String(data.nickname||'').trim()||null;
    return {student:account};
   case 'student/avatar':
    if(!write||data.avatar&&!/^data:image\/(?:jpeg|png|webp);base64,/.test(data.avatar))return unavailable();
    account.avatar=data.avatar||null;
    return {student:account};
   case 'student/speech-voice':
    if(write)account.speech_voice=String(data.voice||'');
    return {voice:account.speech_voice||''};
   case 'student/push-subscription':
    if(!write||data?.sample!==true)return unavailable();
    account.sampleDeviceConnected=true;
    return {connected:true};
   case 'student/notification-preferences':
    if(data?.scope!=='profile')return;
    for(const [key,value] of Object.entries(data)){
     if(/^[a-z_]+_(email|push|web)$/.test(key)&&typeof value==='boolean')account[key]=value;
    }
    account.review_gift_select_notice_web=true;
    return {preferences:account};
   case 'policies':return {version:account.policy_version};
   case 'guest-trial/send':
    if(data?.purpose!=='member')return;
    if(!data.phone||!data.consent||data.policy_version!==account.policy_version)return unavailable();
    verification={phone:data.phone,expires:now()+300};
    return {expires_in:300,retry_after:60};
   case 'student/phone-verify':
    if(!verification||verification.expires<now()||data.phone!==verification.phone||data.code!=='123456'||
       !data.consent||data.policy_version!==account.policy_version)throw Error('샘플 인증번호 123456을 확인해 주세요.');
    verification=null;account.phone=data.phone;account.phone_verified=1;
    return {student:account};
   case 'studio/notification-center':
    if(write)noticeAction(data);
    return noticeList();
   case 'studio/direct-messages':return conversation(messages,write?data:null);
   case 'studio/note-conversation':{
    const note=notes.find(n=>n.kind==='note'&&n.id===(write?data.note_id:q.get('note_id')));
    if(!note)return unavailable();
    if(!threads.has(note.id))threads.set(note.id,[]);
    return {note,student_name:account.name,...conversation(threads.get(note.id),write?data:null)};
   }
   case 'studio/contact':
    if(write){
     if(data.action!=='new'||!data.title?.trim()||!data.text?.trim())return unavailable();
     contacts.unshift({id:id(),created:now(),title:data.title.trim(),text:data.text.trim(),replies:[]});
    }
    return {items:contacts};
   case 'studio/reviews':return {items:[{rating:5,text:'I can finally talk about my day in English.'}]};
   case 'studio/lesson-reviews':return lessonReviews(write?data:null);
   case 'studio/gift-selection':{
    const choice=notices.find(n=>n.id===data?.notification_id&&n.target==='gift_selection'&&n.gift_id===data.gift_id);
    const review=reviews.find(r=>r.gift_id===choice?.gift_id);
    if(!choice||!review||choice.selection_expires<=now()||!['hotcoffee','icedcoffee','hottea','icedtea'].includes(data.drink))return unavailable();
    review.gift_status='selected';review.drink=data.drink;
    noticeAction({action:'dismiss',ids:[choice.id]});
    return {ok:true};
   }
  }
 };
}
