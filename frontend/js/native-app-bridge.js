// Hybrid shell transport. Web sessions and all permission checks remain on the server.
(function(){
 const transport=window.ReactNativeWebView;
 if(!isStudioNativeApp()||!transport||typeof transport.postMessage!=='function')return;
 const routeTabs={account:'home',myLessons:'learning',studentJournalPage:'favbread',studentMaterialsPage:'learning',studentNotePage:'learning',studentHomeworkPage:'learning',neighborsPage:'favbread',sevenBeatitudes:'favbread',favbreadPage:'favbread',sharedNotesPage:'favbread',teacherReaderPage:'learning',shadowPracticePage:'learning',student:'booking',sevenBeatitudes:'favbread',profile:'profile'};
 const excluded=new Set(['cart','passes','checkout','orderReceived','loginPage','signupPage','guestTrialPage']);
 let capability='',background=false,last='',media=null,signedOut=false;
 const send=x=>{if(capability)transport.postMessage(JSON.stringify({v:1,capability,...x}))};
 function role(){
  if(signedOut)return 'guest';
  if(config.review||local||window.studioStudentPreview||publicPage?.review)return 'review';
  if(!sessionReady||publicPage)return 'pending';
  if(admin&&!student)return 'teacher';
  return student?(student.guest_trial?'trial':'member'):'guest';
 }
 function sync(){
  const r=role();if(r==='pending')return;
  const state={type:'state',role:r,owner:['member','teacher'].includes(r)?qaIdentity():'',tab:routeTabs[currentStudioView]||null,hideTabs:excluded.has(currentStudioView)||!!document.querySelector('dialog[open],.reader-focus-mode:not(.hidden)')};
  state.reader=currentStudioView==='teacherReaderPage';
  state.pushEnabled=!!config.nativePushEnabled;
  const serialized=JSON.stringify(state);
  if(!capability||serialized===last)return;
  last=serialized;send(state);
 }
 function route(tab){
  if(document.querySelector('dialog[open]')||excluded.has(currentStudioView))return;
  const r=role();
  if(tab==='reader'&&['member','teacher'].includes(r)){view('teacherReaderPage',false,{resumeReader:true});return}
  if(tab==='notifications'&&['member','teacher'].includes(r)){$('#siteNoticeBell')?.click();return}
  if(r!=='member')return;
  switch(tab){
   case 'home':view('account');break;
   case 'learning':view('myLessons');break;
   case 'booking':$('#bookNav').click();break;
   case 'favbread':view('sevenBeatitudes');break;
   case 'profile':openProfile();break;
  }
 }
 function createAudio(blob,owner,deadline=0){
  if(!background||!capability||currentStudioView!=='teacherReaderPage'||owner!==qaIdentity())return null;
  const id='clip_'+crypto.getRandomValues(new Uint32Array(4)).join('_');
  let disposed=false,loaded=false,requested=false,playing=false,finished=false,time=0,duration=NaN,rate=1,volume=1,readyResolve,readyReject;
  const ready=new Promise((resolve,reject)=>{readyResolve=resolve;readyReject=reject});
  // A paused clip may be disposed before it is ever played.
  ready.catch(()=>{});
  let timeout;
  const command=(name,value)=>{if(!disposed)send({type:'audio-command',id,command:name,value})};
  const clip={
   id,native:true,get currentTime(){return time},set currentTime(v){if(Number.isFinite(v)){time=Math.max(0,v);command('seek',time)}},
   get duration(){return duration},get paused(){return !playing},
   get playbackRate(){return rate},set playbackRate(v){rate=v;command('rate',v)},
   get volume(){return volume},set volume(v){volume=v;command('volume',v)},
   setDeadline(v){deadline=v;command('deadline',v)},
   async play(){requested=true;await ready;if(!disposed&&requested)command('play')},
   pause(){requested=false;command('pause')},
   removeAttribute(name){if(name==='src')this.dispose()},
   dispose(){if(disposed)return;command('dispose');disposed=true;clearTimeout(timeout);readyReject(Error('재생이 중지되었습니다.'));if(media===clip)media=null},
   status(x){
    if(disposed)return;
    if(x.sleep){clip.onsleep?.();return}
    if(x.error){clearTimeout(timeout);readyReject(Error(x.error));clip.onerror?.();return}
    const wasPlaying=playing;playing=!!x.playing;
    if(Number.isFinite(x.time))time=x.time;if(x.duration>0)duration=x.duration;
    if(x.loaded&&!loaded){loaded=true;clearTimeout(timeout);readyResolve();clip.onloadedmetadata?.()}
    if(playing&&!wasPlaying)clip.onplaying?.();
    if(!playing&&wasPlaying&&!x.finished&&!x.buffering){requested=false;clip.onpause?.()}
    clip.ontimeupdate?.();
    if(x.finished&&!finished){finished=true;clip.onended?.()}
   },
  };
  media?.dispose();media=clip;
  timeout=setTimeout(()=>{if(!disposed&&!loaded){readyReject(Error('네이티브 재생 연결이 지연되고 있습니다.'));clip.onerror?.()}},15000);
  const reader=new FileReader();
  reader.onerror=()=>clip.status({error:'음성을 준비할 수 없습니다.'});
  reader.onload=()=>{if(!disposed){const value=String(reader.result||'');const mime=blob.type==='audio/wav'?'audio/wav':'audio/mpeg';send({type:'audio-load',id,owner,mime,data:value.split(',')[1]||'',rate,volume,deadline})}};
  reader.readAsDataURL(blob);
  return clip;
 }
 let postShare=false,storyShare=false,pendingShare=null;
 function sharePost(images){
  if(!postShare||pendingShare||!['sevenBeatitudes','studentJournalPage'].includes(currentStudioView)||!capability)return Promise.resolve('failed');
  sync();
  const owner=['member','teacher'].includes(role())?qaIdentity():'';
  const id='post_'+crypto.getRandomValues(new Uint32Array(4)).join('_');
  return new Promise(resolve=>{
   const timer=setTimeout(()=>finish('failed'),120000);
   function finish(result){clearTimeout(timer);pendingShare=null;resolve(result)}
   pendingShare={id,finish};
   try{send({type:'share-post',owner,id,images})}catch{finish('failed')}
  });
 }
 // An app that says so opens the phone's photo picker at once. Older apps keep the page's own file field.
 let photoPicker=false,pendingPick=null;
 function pickPhotos(limit){
  if(!photoPicker||pendingPick||!capability||currentStudioView!=='studentJournalPage'||!['member','teacher','trial'].includes(role()))return Promise.resolve({result:'failed',files:[]});
  sync();
  const owner=['member','teacher'].includes(role())?qaIdentity():'',id='pick_'+crypto.getRandomValues(new Uint32Array(4)).join('_'),files=[];
  return new Promise(resolve=>{
   function finish(result){pendingPick=null;resolve({result,files:result==='picked'?files:[]})}
   pendingPick={id,limit,files,finish};
   try{send({type:'pick-photos',owner,id,limit})}catch{finish('failed')}
  });
 }
 function takePhoto(x){
  if(pendingPick.files.length>=pendingPick.limit||!['image/jpeg','image/png','image/webp'].includes(x.mime)||typeof x.data!=='string')return;
  try{
   const text=atob(x.data),bytes=new Uint8Array(text.length);for(let i=0;i<text.length;i++)bytes[i]=text.charCodeAt(i);
   pendingPick.files.push(new File([bytes],'photo-'+(pendingPick.files.length+1),{type:x.mime}));
  }catch{}
 }
 function receive(x){
  if(!x||typeof x!=='object')return;
  if(x.type==='init'&&typeof x.capability==='string'&&/^[a-f0-9]{64}$/.test(x.capability)){
   if(capability!==x.capability){pendingShare?.finish('cancelled');pendingPick?.finish('cancelled');media?.dispose();capability=x.capability;last=''}
   postShare=x.postShare===true;storyShare=postShare&&x.storyShare===true;photoPicker=x.photoPicker===true;
   background=x.background===true;sync();document.dispatchEvent(new Event('studio-native-ready'));return;
  }
  if(!capability||x.capability!==capability)return;
  if(x.type==='post-share-result'&&pendingShare&&pendingShare.id===x.id)pendingShare.finish(x.result);
  if(x.type==='picked-photo'&&pendingPick?.id===x.id)takePhoto(x);
  if(x.type==='pick-photos-result'&&pendingPick?.id===x.id)pendingPick.finish(x.result);
  if(x.type==='route')route(x.tab);
  if(x.type==='push-request'&&typeof x.id==='string'&&['register','disconnect'].includes(x.action)&&/^[a-f0-9]{64}$/.test(x.installation||'')){
   const r=role();
   if(x.action==='register'&&(!['member','teacher'].includes(r)||!config.nativePushEnabled)){send({type:'push-result',id:x.id,ok:false});return}
   api('studio/native-push',{action:x.action,installation:x.installation,token:x.token}).then(()=>send({type:'push-result',id:x.id,ok:true}),()=>send({type:'push-result',id:x.id,ok:false}));
  }
  if(x.type==='request-state'){last='';sync()}
  if(x.type==='preferences'){background=x.background===true;if(!background&&media)media.status({error:'백그라운드 재생이 꺼졌습니다.'});document.dispatchEvent(new Event('studio-native-ready'))}
  if(x.type==='audio-status'&&media?.id===x.id)media.status(x);
  if(x.type==='offline-result')document.dispatchEvent(new CustomEvent('studio-offline-result',{detail:{ok:x.ok===true}}));
 }
 window.StudioNativeBridge={receive,sync,createAudio,canSharePost:()=>postShare&&!!capability,canShareStory:()=>storyShare&&!!capability,sharePost,canPickPhotos:()=>photoPicker&&!!capability,pickPhotos,signedOut(){pendingShare?.finish('cancelled');pendingPick?.finish('cancelled');signedOut=true;media?.dispose();last='';sync()},available:()=>!!capability,saveOffline(document){
  const r=role();if(!capability||!['member','teacher'].includes(r)||currentStudioView!=='teacherReaderPage')return false;
  send({type:'offline-save',owner:qaIdentity(),document});return true;
 },removeOffline(id){if(capability&&['member','teacher'].includes(role()))send({type:'offline-remove',owner:qaIdentity(),id})}};
 // Dialog visibility and focus mode change without navigating.
 const observer=new MutationObserver(records=>{if(records.some(r=>r.target.tagName==='DIALOG'||r.target.id==='teacherReaderPage'))sync()});
 observer.observe(document.body,{subtree:true,attributes:true,attributeFilter:['open','class']});
})();
