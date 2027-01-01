function stopPractice(){suspendInlineStudy();if(activePractice){activePractice.dispose();activePractice=null;}if('speechSynthesis' in window)speechSynthesis.cancel()}
function learningOpen(title,mode,caption='',{compact=false,captionRequired=false}={}){
 stopPractice();learningEpoch++;learningMode=mode;
 learningDialog.classList.toggle('studio-compact-dialog',compact);
 learningDialog.dataset.mode=mode;
 learningDialog.scrollTop=0;
 const heading=$('#learningToolsTitle');
 heading.textContent=title;
 if(title==='오답노트')notebookLabel(heading,'mistake');
 // The same dialog is reused for contact, notebook and practice.
 const previous=heading.parentElement;
 if(previous.classList.contains('studio-heading-caption'))previous.replaceWith(heading);
 if(caption){
  const row=make('div','studio-heading-caption');
  heading.replaceWith(row);row.append(heading,captionRequired?make('p','tiny',caption):studioFeatureDescription(caption));
 }
 disposeInlineStudy(learningBody);learningBody.replaceChildren();if(!learningDialog.open)learningDialog.showModal();return learningEpoch;
}
$('#learningToolsClose').onclick=()=>learningDialog.close();learningDialog.addEventListener('close',()=>{if(learningDialog.open)return;learningEpoch++;stopPractice();disposeInlineStudy(learningBody);learningBody.replaceChildren()});
function learningField(form,label,name,tag,max){const l=make('label','',label),e=make(tag);e.name=name;e.required=true;e.maxLength=max;if(tag==='textarea')e.rows=5;l.append(e);form.append(l);return e}
function learningForm(parent,fields,submit,handler){const f=make('form','learning-form'),entries={};for(const [label,name,tag,max] of fields)entries[name]=learningField(f,label,name,tag,max);const b=submitButton(submit),status=make('p','message');f.append(b,status);parent.append(f);f.onsubmit=async e=>{e.preventDefault();b.disabled=true;setStudioNotice(status);try{await handler(Object.fromEntries(Object.entries(entries).map(([k,v])=>[k,v.value.trim()])),status,f)}catch(err){setStudioNotice(status,err.message,'error')}finally{b.disabled=false}};return f}
async function learningApi(path,data,options={}){if(local)throw Error('실제 서버에 로그인 후 이용해 주세요.');try{return await studioJsonRequest('studio/'+path,data,undefined,{noStore:true,...options})}catch(e){if(e.httpStatus===404)throw Error('서버에 최신 학습 기능이 배포되었는지 확인해 주세요 (HTTP 404).');throw e}}
async function decodeStudyRecording(blob,options){const C=window.AudioContext||window.webkitAudioContext;if(!C||!window.OfflineAudioContext)throw Error('이 브라우저에서는 음성 변환을 지원하지 않습니다.');const ctx=options?new C(options):new C();try{return await ctx.decodeAudioData(await blob.arrayBuffer())}finally{await ctx.close()}}
function studyWavBase64(buffer){const samples=buffer.getChannelData(0),out=new ArrayBuffer(44+samples.length*2),v=new DataView(out);function str(at,s){for(let i=0;i<s.length;i++)v.setUint8(at+i,s.charCodeAt(i))}str(0,'RIFF');v.setUint32(4,out.byteLength-8,true);str(8,'WAVE');str(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,16000,true);v.setUint32(28,32000,true);v.setUint16(32,2,true);v.setUint16(34,16,true);str(36,'data');v.setUint32(40,samples.length*2,true);for(let i=0;i<samples.length;i++){const n=Math.max(-1,Math.min(1,samples[i]));v.setInt16(44+i*2,n<0?n*32768:n*32767,true)}const bytes=new Uint8Array(out);let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(binary)}
async function renderRecordingWav(decoded,offset,frames,volume=1){const off=new OfflineAudioContext(1,frames,16000),src=off.createBufferSource();src.buffer=decoded;if(volume===1)src.connect(off.destination);else{const gain=off.createGain();gain.gain.value=volume;src.connect(gain).connect(off.destination);}src.start(0,offset/16000);return studyWavBase64(await off.startRendering())}
async function recordingWav(blob,maxSeconds=30){if(![30,120].includes(maxSeconds))throw Error('Unsupported audio duration.');const decoded=await decodeStudyRecording(blob);if(decoded.duration>maxSeconds+(maxSeconds===30?.05:.3))throw Error(maxSeconds+'초 이하로 녹음해 주세요.');return renderRecordingWav(decoded,0,Math.min(maxSeconds*16000,Math.round(decoded.duration*16000)))}
// Assess only the first bounded clip; do not transfer the rest of a long answer.
async function speakingPronunciationWav(blob){
 const decoded=await decodeStudyRecording(blob,{sampleRate:16000});
 const frames=Math.min(480000,Math.round(decoded.duration*16000));
 if(frames<1600)throw Error('녹음이 너무 짧습니다. 다시 녹음해 주세요.');
 return renderRecordingWav(decoded,0,frames);
}
// The provider accepts 30 seconds at a time. Cut long answers at the quietest moment before that.
async function* speakingPronunciationClips(blob,current=()=>true){
 const decoded=await decodeStudyRecording(blob,{sampleRate:16000}),samples=decoded.getChannelData(0);
 const frames=Math.round(decoded.duration*16000),limit=480000,span=3200;
 for(let offset=0;frames-offset>=1600&&current();){
  let size=frames-offset;
  if(size>limit){
   let quiet=Infinity;
   for(let at=offset+limit-80000;at+span<=offset+limit;at+=span/2){
    let energy=0;for(let i=at;i<at+span;i++)energy+=samples[i]*samples[i];
    if(energy<quiet){quiet=energy;size=at+span/2-offset;}
   }
  }
  const audio=await renderRecordingWav(decoded,offset,size);
  if(!current())return;
  yield {audio,start:offset/16000,seconds:size/16000,whole:size===frames};
  offset+=size;
 }
}
// The loudest tenth of a second and the highest sample, both from 0 to 1.
function recordingLevel(samples){
 let loudest=0,peak=0;
 for(let at=0;at<samples.length;at+=1600){
  const end=Math.min(at+1600,samples.length);let energy=0;
  for(let i=at;i<end;i++){const v=Math.abs(samples[i]);energy+=v*v;if(v>peak)peak=v;}
  loudest=Math.max(loudest,Math.sqrt(energy/(end-at)));
 }
 return {loudest,peak};
}
async function* speakingRecordingWavs(blob,current=()=>true){
 const decoded=await decodeStudyRecording(blob,{sampleRate:16000});
 if(decoded.duration>2400.5)throw Error('40분 이하의 녹음만 변환할 수 있습니다.');
 const frames=Math.round(decoded.duration*16000),total=Math.max(1,Math.ceil(frames/(120*16000))),size=Math.ceil(frames/total);
 // Nothing to transcribe: say so here instead of paying for an empty answer.
 const {loudest,peak}=recordingLevel(decoded.getChannelData(0));
 const silent=text=>Object.assign(Error(text),{httpStatus:422});
 if(frames<8000)throw silent('녹음이 너무 짧아요. 다시 녹음해 주세요.');
 if(loudest<.003)throw silent('녹음에 소리가 거의 없어요. 마이크를 확인하고 다시 녹음해 주세요.');
 // A quiet microphone is raised before sending. A normal one is left alone.
 const volume=peak<.4?Math.min(8,.8/peak):1;
 for(let offset=0,part=1;offset<frames&&current();offset+=size,part++){
  const audio=await renderRecordingWav(decoded,offset,Math.min(size,frames-offset),volume);
  if(!current())return;
  yield {audio,part,total};
 }
}
function createPracticeSpeech(options){return StudioSpeechEngine.createPracticeSpeech(options)}
const AZURE_ENGLISH_VOICES=[["female", "Ava · Female · US · Multilingual"], ["female2", "Emma · Female · US · Multilingual"], ["aria", "Aria · Female · US"], ["jenny", "Jenny · Female · US"], ["sara", "Sara · Female · US"], ["ana", "Ana · Girl / child · US"], ["male", "Andrew · Male · US · Multilingual"], ["male2", "Brian · Male · US · Multilingual"], ["guy", "Guy · Male · US"], ["davis", "Davis · Male · US"], ["tony", "Tony · Male · US"], ["sonia", "Sonia · Female · UK"], ["ryan", "Ryan · Male · UK"], ["clara", "Clara · Female · Canada"], ["liam", "Liam · Male · Canada"]];
const STUDENT_AZURE_VOICES=AZURE_ENGLISH_VOICES.filter(([key])=>key!=='ana');
function addAzureVoiceOptions(select){const group=make('optgroup');group.label='Azure English voices';for(const [v,label] of STUDENT_AZURE_VOICES){const o=make('option','',label);o.value='azure:'+v;group.append(o)}select.append(group)}
// Only expose modern, natural-sounding browser voices. A browser default remains an emergency fallback.
function naturalDeviceVoices(englishOnly=false){return (window.speechSynthesis?.getVoices()||[]).filter(v=>(englishOnly?/^en[-_]/i:/^(en|ko)([-_]|$)/i).test(v.lang)&&!(/child|kid|girl|boy|junior|ana\b|어린이|아동|เด็ก/i.test(v.name))&&(/\bGoogle\b/i.test(v.name)||/\bMicrosoft\b.*\bNatural\b/i.test(v.name)||/\b(?:Enhanced|Premium|Siri)\b/i.test(v.name)));}
function preferredDeviceVoice(choice='device:google',lang='en-US'){const all=window.studioStudentPreview?(window.speechSynthesis?.getVoices()||[]).filter(v=>v.localService):naturalDeviceVoices(false),same=all.filter(v=>v.lang.split(/[-_]/)[0].toLowerCase()===lang.split(/[-_]/)[0].toLowerCase());const exact=same.find(v=>v.voiceURI===choice);if(exact)return exact;const google=same.filter(v=>/\bGoogle\b/i.test(v.name)),natural=same.filter(v=>/\bMicrosoft\b.*\bNatural\b/i.test(v.name));const pick=group=>group.find(v=>v.lang.replace('_','-').toLowerCase()===lang.replace('_','-').toLowerCase())||group[0];return (choice==='device:microsoft'?pick(natural)||pick(google):pick(google)||pick(natural))||pick(same)||null;}
function fillStudyVoices(select,englishOnly=false,allowDeviceForMember=false){const previous=select.value;select.replaceChildren();const member=!!student&&!student.guest_trial&&!config.review;const teacher=!!admin&&!config.review;const add=(value,label,parent=select)=>{const o=make('option','',label);o.value=value;parent.append(o)};if(window.speechSynthesis){const group=make('optgroup');group.label='Browser · Natural voices';for(const [value,label] of READING_DEVICE_CHOICES)add(value,label,group);for(const v of naturalDeviceVoices(englishOnly))add(v.voiceURI,v.name+' ('+v.lang+')',group);select.append(group)}if(member||teacher)addAzureVoiceOptions(select);if([...select.options].some(o=>o.value===previous))select.value=previous;else if([...select.options].some(o=>o.value===defaultReadingVoice()))select.value=defaultReadingVoice();if(!select.options.length){add('','사용 가능한 음성이 없습니다.');select.options[0].disabled=true}}
const READING_DEVICE_CHOICES=[['device:google','Google US English (preferred)'],['device:microsoft','Microsoft Natural English (preferred)']];
const DEFAULT_READING_VOICE='female2';
let teacherSpeechVoice=DEFAULT_READING_VOICE;
function readingVoicePreference(value){return [...READING_DEVICE_CHOICES,...STUDENT_AZURE_VOICES].some(([key])=>key===value)?value:DEFAULT_READING_VOICE}
function defaultReadingVoice(){const v=readingVoicePreference(admin&&!student&&!config.review?teacherSpeechVoice:student?.speech_voice);return v.startsWith('device:')?v:'azure:'+v}
function createProfileVoiceSettings(prefix,teacherMode){
 const select=$('#'+prefix+'SpeechVoice'),preview=$('#'+prefix+'VoicePreview'),save=$('#'+prefix+'VoiceSave'),audio=$('#'+prefix+'VoiceAudio'),status=$('#'+prefix+'VoiceStatus'),section=$('#'+prefix+'SpeechSettings');
 let url=null,epoch=0;
 const setStatus=(message='',state='info')=>{status.dataset.noticeState=state;status.textContent=message};
 const allowed=()=>teacherMode?qaIdentity()==='teacher'&&!window.studioStudentPreview:canUseVocabulary();
 const active=()=>allowed()&&currentStudioView===(teacherMode?'teacherProfile':'profile');
 const value=()=>teacherMode?teacherSpeechVoice:student?.speech_voice;
 function stop(){epoch++;audio.pause();audio.removeAttribute('src');audio.hidden=true;if(url){URL.revokeObjectURL(url);url=null}window.speechSynthesis?.cancel()}
 function render(){section.hidden=!allowed();if(section.hidden)return;stop();select.replaceChildren();for(const [v,label] of [...READING_DEVICE_CHOICES,...STUDENT_AZURE_VOICES]){const o=make('option','',label);o.value=v;select.append(o)}select.value=readingVoicePreference(value());setStatus();if(teacherMode)renderStudyNoticeSettings(section)}
 select.onchange=()=>{stop();setStatus('저장 전 변경사항')};
 save.onclick=async()=>{if(!active())return;const owner=qaIdentity(),choice=select.value;save.disabled=true;try{if(teacherMode){if(!local)await api('admin/speech-voice',{voice:choice});if(owner!==qaIdentity())return;teacherSpeechVoice=choice;}else{if(local){const rows=localStudents(),row=rows.find(r=>r.id===student.id);if(row){row.speech_voice=choice;saveLocalStudents(rows)}}else await api('student/speech-voice',{voice:choice});if(owner!==qaIdentity())return;student.speech_voice=choice;}if(active())setStatus('저장되었습니다.','success')}catch(e){if(active()&&owner===qaIdentity())setStatus(e.message,'error')}finally{save.disabled=false}};
 preview.onclick=async()=>{if(!active())return;stop();const token=epoch,owner=qaIdentity(),v=select.value,sample='Hello! Welcome to Blissful English Studio. Let us learn English together.';const current=()=>token===epoch&&owner===qaIdentity()&&active();if(v.startsWith('device:')||window.studioSampleSession){if(window.studioSampleSession&&!preferredDeviceVoice(v))return setStatus('이 기기에 설치된 영어 음성이 없어요.','info');if(window.speechSynthesis){const u=new SpeechSynthesisUtterance(sample);u.voice=preferredDeviceVoice(v);u.lang=u.voice?.lang||'en-US';setStatus('미리 듣기 · '+(u.voice?.name||'기기 기본 음성'));speechSynthesis.speak(u)}else setStatus('기기 음성을 지원하지 않습니다.','error');return}if(!await azureReadingConsent()||!current())return;preview.disabled=true;try{const blob=await requestAzureAudio(sample,v);if(!current())return;url=URL.createObjectURL(blob);audio.src=url;audio.hidden=false;await audio.play();if(current())setStatus('미리 듣기')}catch(e){if(current())setStatus(e.message,'error')}finally{preview.disabled=false}};
 return {render,stop};
}
const studentVoiceSettings=createProfileVoiceSettings('profile',false),teacherVoiceSettings=createProfileVoiceSettings('teacherProfile',true);
function renderProfileVoice(){studentVoiceSettings.render()}
function stopProfileVoice(){studentVoiceSettings.stop()}
function renderTeacherProfileVoice(){teacherVoiceSettings.render()}
function stopTeacherProfileVoice(){teacherVoiceSettings.stop()}
const voiceUnavailable='음성을 불러오지 못했어요.';
async function requestAzureSpeech(text,voice,{age='adult',tone='natural',wordTiming=false,signal:cancelSignal}={}){
 if(globalThis.studioStudentPreview)throw Error('미리보기에서는 기기의 오프라인 음성을 사용합니다.');
 const payload={text,voice,age,tone,consent:true};if(wordTiming)payload.word_timing=true;
 const timeout=typeof AbortSignal!=='undefined'&&typeof AbortSignal.timeout==='function'?AbortSignal.timeout(30000):undefined;
 let signal=cancelSignal||timeout;
 if(cancelSignal&&timeout){
  if(typeof AbortSignal.any==='function')signal=AbortSignal.any([cancelSignal,timeout]);
  else{const combined=new AbortController(),abort=()=>{cancelSignal.removeEventListener('abort',abort);timeout.removeEventListener('abort',abort);combined.abort()};if(cancelSignal.aborted||timeout.aborted)abort();else{cancelSignal.addEventListener('abort',abort,{once:true});timeout.addEventListener('abort',abort,{once:true})}signal=combined.signal}
 }
 // The proxy answers without JSON, or not at all, while the server restarts. Wait
 // briefly and repeat. Answers from the studio itself, such as limits, are final.
 for(const delay of [1500,3000,5000,8000,0]){
  let response=null,message='',reason;
  try{response=await fetch('/api/studio/tts',{method:'POST',headers:{'Content-Type':'application/json','X-Booking-Request':'1'},body:JSON.stringify(payload),signal})}
  catch(error){if(signal?.aborted)throw cancelSignal?.aborted?error:Error(voiceUnavailable)}
  if(response?.ok)return response;
  if(response){try{({error:message,reason}=await response.json())}catch{}}
  if(message)throw Object.assign(Error(message),{reason});
  if(!delay||response&&![502,503,504].includes(response.status))throw Error(voiceUnavailable);
  await new Promise(resolve=>{
   const done=()=>{clearTimeout(timer);signal?.removeEventListener('abort',done);resolve()},timer=setTimeout(done,delay);
   signal?.addEventListener('abort',done,{once:true});
  });
  if(signal?.aborted)throw cancelSignal?.aborted?new DOMException('Cancelled','AbortError'):Error(voiceUnavailable);
 }
}
async function requestAzureAudio(text,voice,age='adult',tone='natural'){return (await requestAzureSpeech(text,voice,{age,tone})).blob()}
async function requestTimedAzureAudio(text,voice,signal){const r=await requestAzureSpeech(text,voice,{wordTiming:true,signal});const data=await r.json(),binary=atob(data.audio),bytes=new Uint8Array(binary.length);for(let i=0;i<binary.length;i++)bytes[i]=binary.charCodeAt(i);return {blob:new Blob([bytes],{type:data.mime==='audio/mpeg'?'audio/mpeg':'audio/wav'}),words:Array.isArray(data.words)?data.words.filter(w=>Number.isFinite(w.time)&&Number.isInteger(w.offset)&&w.offset>=0&&w.offset<text.length).sort((a,b)=>a.time-b.time):[]}}
function studyNoticeOwner(){
 const owner=qaIdentity();
 return !local&&!config.review&&!student?.guest_trial&&studioLearningInteractive()&&(owner==='teacher'||String(owner).startsWith('student:'))?owner:'';
}
function requestStudyNotice(kind,options={}){
 const identity=qaIdentity(),owner=studyNoticeOwner();
 return StudioStudyNotices.request(kind,{owner,current:()=>identity===qaIdentity(),region:config.speechProcessingLocation||'개인정보처리방침의 리전',...options});
}
// An inline consent choice for a page that already explains the transfer.
function studyNoticeChoice(kind){
 const owner=studyNoticeOwner();
 return {agreed:StudioStudyNotices.remembered(kind,owner),
  message:StudioStudyNotices.policies[kind].message(config.speechProcessingLocation||'개인정보처리방침의 리전')+' 자세한 내용은 개인정보처리방침을 확인해 주세요.',
  set(on){if(on)StudioStudyNotices.remember(kind,owner);else StudioStudyNotices.clear(kind,owner);}};
}
function azureReadingConsent(){return requestStudyNotice('listening')}
function resetAzureReadingConsent(){StudioStudyNotices.clear('listening',studyNoticeOwner());const status=$('#profileVoiceStatus');if(status){status.dataset.noticeState='info';status.textContent='음성 전송 안내를 다시 표시합니다.';}renderStudyNoticeSettings($('#profileStudyNoticeSettings'));}
function setStudioSummaryCaption(summary,text){
 let detail=summary.parentElement.querySelector(':scope > .studio-feature-description');
 if(!detail){detail=studioFeatureDescription(text);summary.after(detail)}
 detail.lastElementChild.textContent=text;
 detail.hidden=!text;
 if(!text)detail.open=false;
}
function reviewStudyNotices(items){
 const dialog=make('dialog','azure-reading-consent studio-compact-dialog');
 const title='학습 안내 전체 선택';
 dialog.setAttribute('aria-label',title);
 const list=make('div','study-notice-review');
 for(const {name,policy} of items){
  const detail=make('details');
  detail.append(make('summary','',name),make('strong','',policy.title),
   make('p','',policy.message(config.speechProcessingLocation||'개인정보처리방침의 리전')));
  list.append(detail);
 }
 const actions=make('div','board-actions');
 actions.append(button('취소','secondary',()=>dialog.close()),button('모두 동의하고 저장','primary',()=>dialog.close('agree')));
 dialog.append(make('h3','',title),make('p','','아래 항목을 펼쳐 외부 전송과 보관 내용을 확인하세요. 동의하면 이 브라우저에서 해당 안내를 다시 표시하지 않습니다.'),list,actions);
 return new Promise(resolve=>{
  dialog.addEventListener('close',()=>resolve(dialog.returnValue==='agree'),{once:true});
  showTemporaryDialog(dialog);
 });
}
function renderStudyNoticeSettings(section){
 if(!section)return;
 const teacher=section.id==='teacherProfileSpeechSettings';
 if(teacher)section=$('#teacherStudyNoticeSettings');
 if(!section)return;
 let root=section.querySelector('[data-study-notice-preferences]');
 if(!root){root=make('div','study-notice-preferences');root.dataset.studyNoticePreferences='';section.append(root)}
 const owner=studyNoticeOwner(),summary=teacher&&$('#teacherStudyNoticeCard > summary');
 const caption='최초 동의 필요 · 이 브라우저에 저장 · 체크 해제 시 다시 표시';
 if(summary)setStudioSummaryCaption(summary,owner?caption:'');
 root.hidden=!owner;root.replaceChildren();if(!owner)return;
 if(!summary){
  const row=make('div','studio-heading-caption');
  row.append(make('h4','','다음부터 표시하지 않을 안내'),studioFeatureDescription(caption));root.append(row);
 }
 const status=make('p','tiny');status.setAttribute('role','status');
 const items=[],all=make('input'),toggle=make('label','check study-notice-option');
 all.type='checkbox';toggle.append(all,make('span','','전체 선택'));root.append(toggle);
 const current=()=>studyNoticeOwner()===owner&&root.isConnected&&root.contains(all);
 function sync(){
  for(const {kind,check} of items)check.checked=StudioStudyNotices.remembered(kind,owner);
  const count=items.filter(item=>item.check.checked).length;
  all.checked=count===items.length;all.indeterminate=count>0&&!all.checked;
 }
 all.onchange=async()=>{
  if(!current())return;
  const enable=all.checked;
  sync();
  const changed=items.filter(item=>item.check.checked!==enable);
  if(enable&&!(await reviewStudyNotices(changed)))return;
  if(!current())return;
  for(const {kind} of changed){
   if(enable)StudioStudyNotices.remember(kind,owner);
   else StudioStudyNotices.clear(kind,owner);
  }
  sync();
  status.textContent=items.some(item=>item.check.checked!==enable)?'일부 설정을 저장하지 못했습니다.':enable?'이 브라우저에 저장했습니다.':'안내를 다시 표시합니다.';
 };
 for(const [kind,policy] of Object.entries(StudioStudyNotices.policies)){
  if(['speaking','speakingExam','noteAI'].includes(kind)&&!owner.startsWith('student:'))continue;
  const label=make('label','check study-notice-option'),check=make('input');check.type='checkbox';
  const name=kind==='correction'?(teacher?'일기 AI 다듬기 동의 기억하기':'일기 · AI 다듬기')
   :teacher?policy.label+' · 앞으로 표시하지 않기':policy.label;
  label.append(check,make('span','',name));
  items.push({kind,policy,name,check});
  check.onchange=async()=>{
   if(!current())return;
   const enable=check.checked;
   if(enable)await requestStudyNotice(kind,{preferRemember:true,settings:true,current});
   else StudioStudyNotices.clear(kind,owner);
   if(!current())return;
   sync();
   status.textContent=check.checked!==enable?'변경하지 않았습니다.':enable?'이 브라우저에 저장했습니다.':'안내를 다시 표시합니다.';
  };
  root.append(label);
 }
 sync();
 root.append(status);
}
// Account-scoped playback speed. Reuse the same preference for a fresh
// document, an existing inline Reader and the floating controls.
const studyPlaybackRateMemory=new Map(),studyPlaybackRatePrefix='blissful-reading-rate-v1:';
function normalizeStudyPlaybackRate(value){const rate=Number(value);return Number.isFinite(rate)&&rate>=.5&&rate<=2?Number((Math.round(rate*20)/20).toFixed(2)):null}
function studyPlaybackRate(owner=qaIdentity()){
 if(!owner)return 1;
 // Once selected, the current session is authoritative, even if storage
 // still contains an older value after a failed write.
 if(studyPlaybackRateMemory.has(owner))return studyPlaybackRateMemory.get(owner);
 const key=studyPlaybackRatePrefix+owner;
 let rate=null;
 try{rate=normalizeStudyPlaybackRate(sessionStorage.getItem(key))}catch{}
 if(rate===null)try{rate=normalizeStudyPlaybackRate(localStorage.getItem(key))}catch{}
 if(rate!==null)studyPlaybackRateMemory.set(owner,rate);
 return rate??1;
}
function restoreStudyPlaybackRate(control,owner=qaIdentity()){
 const value=String(studyPlaybackRate(owner));if(control.value===value)return false;
 if(control.tagName==='SELECT'&&![...control.options].some(option=>option.value===value)){
  const option=make('option','',value+'×');option.value=value;control.insertBefore(option,[...control.options].find(o=>Number(o.value)>Number(value))||null);
 }
 control.value=value;return true;
}
function saveStudyPlaybackRate(value,owner=qaIdentity()){
 const rate=normalizeStudyPlaybackRate(value);if(!owner||rate===null||rate===studyPlaybackRate(owner))return;
 studyPlaybackRateMemory.set(owner,rate);
 const key=studyPlaybackRatePrefix+owner;
 try{
  localStorage.setItem(key,String(rate));
  try{sessionStorage.removeItem(key)}catch{}
 }catch{
  // Keep the choice through a same-tab reload when persistent storage is
  // temporarily unwritable. If both stores fail, memory still preserves it.
  try{sessionStorage.setItem(key,String(rate))}catch{}
 }
 document.dispatchEvent(new Event('studio:reading-rate'));
}
// One listener updates the shared cache even when no Reader is mounted.
// A removed or invalid stored value must not reset a custom in-memory rate.
window.addEventListener?.('storage',event=>{
 if(!event.key?.startsWith(studyPlaybackRatePrefix))return;
 try{if(event.storageArea&&event.storageArea!==localStorage)return}catch{return}
 const owner=event.key.slice(studyPlaybackRatePrefix.length),rate=normalizeStudyPlaybackRate(event.newValue);
 if(!owner||rate===null)return;
 studyPlaybackRateMemory.set(owner,rate);
 try{sessionStorage.removeItem(event.key)}catch{}
 if(owner===qaIdentity())document.dispatchEvent(new Event('studio:reading-rate'));
});
function createStudyAudioSettings(){const speed=make('select'),volume=make('input'),voice=make('select');speed.setAttribute('aria-label','재생 속도');for(const rate of [.5,.75,.85,1,1.1,1.2,1.25,1.5,1.75,2]){const option=make('option','',rate+'×');option.value=String(rate);speed.append(option)}restoreStudyPlaybackRate(speed);volume.type='range';volume.min=0;volume.max=100;volume.value=80;volume.setAttribute('aria-label','음량');voice.setAttribute('aria-label','영어 음성');return {speed,volume,voice}}
function bindStudyVoiceOptions(voice,englishOnly){const refresh=()=>fillStudyVoices(voice,englishOnly);refresh();const preferred=defaultReadingVoice();if(preferred&&[...voice.options].some(o=>o.value===preferred))voice.value=preferred;window.speechSynthesis?.addEventListener('voiceschanged',refresh);return ()=>window.speechSynthesis?.removeEventListener('voiceschanged',refresh)}
function speechSkipControls(toolbar,getPlayer,{idleSeek=null,canIdleSeek=()=>false}={}){
 const active=p=>typeof p?.skip==='function'&&['playing','paused'].includes(p.state);
 const create=(label,description,seconds)=>{
  const b=button(label,'secondary speech-skip');b.setAttribute('aria-label',description);
  b.title=description+' · 음성 재생 시간이 없으면 예상 위치';
  b.onclick=()=>{const p=getPlayer();if(active(p))p.skip(seconds);else if(idleSeek&&canIdleSeek())idleSeek(seconds)};
  toolbar.append(b);return b
 };
 const back=create('−10s','10초 뒤로',-10),forward=create('+10s','10초 앞으로',10);
 return {update(){back.disabled=forward.disabled=!active(getPlayer())&&!(idleSeek&&canIdleSeek())}}
}
function diarySeekControl(toolbar,skipHost=null){
 const wrap=make('div','diary-seek'),range=make('input'),clock=make('span','','0:00 / 0:00');range.type='range';range.min=0;range.max=1;range.step=.05;range.value=0;range.disabled=true;range.setAttribute('aria-label','재생 위치');wrap.append(range,clock);toolbar.append(wrap);
 const time=n=>Math.floor(n/60)+':'+String(Math.floor(n%60)).padStart(2,'0');
 let player=null;const skips=speechSkipControls(skipHost||wrap,()=>player);range.oninput=()=>player?.seek(Number(range.value));
 return {bind(p){player=p;skips.update()},update(position,duration){skips.update();const valid=Number.isFinite(duration)&&duration>0;range.disabled=!valid;range.max=valid?duration:1;range.value=valid?Math.min(duration,Math.max(0,position||0)):0;const label=valid?time(position||0)+' / '+time(duration):'0:00 / 0:00';if(clock.textContent!==label)clock.textContent=label;if(range.getAttribute('aria-valuetext')!==label)range.setAttribute('aria-valuetext',label);range.title=valid?'원하는 재생 위치로 이동':'Azure 음성이 준비되면 이동할 수 있어요.'}};
}
// The answer rarely changes, so only the first play on a page waits for it.
let azureVoiceCheck=null;
function azureVoiceEnabled(){
 const owner=qaIdentity();
 if(azureVoiceCheck?.owner===owner)return azureVoiceCheck.result;
 const check=azureVoiceCheck={owner},forget=()=>{if(azureVoiceCheck===check)azureVoiceCheck=null};
 check.result=learningApi('tts').then(d=>{if(!d.enabled)forget();return !!d.enabled},()=>{forget();return false});
 return check.result;
}
function createSelectableSpeech(opts,voice,speed,volume,status){
 // One session cursor in original UTF-16 coordinates, independent of provider,
 // chunk, media element or the UI that owns this controller.
 let state='idle',mode='device',generation=0,owner='',sourceText='',cursor=0,selectedVoice='',deviceBase=0,deviceChoice='',deviceNotice='',deviceActive=false;
 let parts=[],index=0,media=null,url=null,raf=0,words=[],partStart=0,last=-1,seekOffset=null,endedWhilePaused=false;
 let foreground=null,prefetched=null,pagePrefetched=null,prepared=null;
 const createdFor=qaIdentity(),preferenceOwner=()=>opts.allowVoiceSelection?qaIdentity():createdFor;
 const playingIntent=()=>state==='loading'||state==='playing';
 const valid=token=>token===generation&&owner===qaIdentity();
 function setState(next){if(state===next)return;state=next;opts.onState(next)}
 function word(pos){if(pos!=null)cursor=pos;opts.onWord?.(pos)}
 const device=createPracticeSpeech({...opts,
  configure:u=>{opts.configure?.(u);const lang=(u.text.match(/[가-힣]/g)||[]).length>(u.text.match(/[A-Za-z]/g)||[]).length?'ko-KR':u.lang||'en-US';u.voice=preferredDeviceVoice(deviceChoice,lang)||(window.studioSampleSession?preferredDeviceVoice(deviceChoice):null);u.lang=u.voice?.lang||lang;status.textContent=(deviceNotice?deviceNotice+' · ':'')+'재생 음성: '+(u.voice?.name||'기기 기본 음성')},
  onNoBoundary:()=>{if(deviceActive&&!status.textContent.includes('예상 위치'))status.textContent+=' · 단어 위치는 예상 위치로 표시됩니다.'},
  onState:s=>{if(deviceActive&&owner===qaIdentity()&&s!=='idle')setState(s)},
  onWord:pos=>{if(deviceActive&&owner===qaIdentity()&&pos!=null)word(deviceBase+pos)},
  onBackwardBoundary:seconds=>opts.onBackwardBoundary?.(seconds,deviceBase),
  onComplete:()=>{if(deviceActive&&owner===qaIdentity())finish()},
  onError:()=>{if(deviceActive)recover(generation,'음성 재생에 실패했습니다.')}
 });
 function cancelFrame(){if(raf){cancelAnimationFrame(raf);raf=0}}
 function sync(){
  if(!media||!['playing','paused'].includes(state)||!words.length)return;
  const time=media.currentTime;let lo=0,hi=words.length;
  while(lo<hi){const mid=(lo+hi)>>1;if(words[mid].time<=time)lo=mid+1;else hi=mid}
  const pos=lo?partStart+words[lo-1].offset:-1;
  if(pos>=0&&pos!==last){last=pos;word(pos)}
 }
 function tick(){raf=0;if(state!=='playing'||!media||media.paused)return;sync();raf=requestAnimationFrame(tick)}
 function beginTick(){cancelFrame();if(state==='playing'&&media&&!media.paused){sync();raf=requestAnimationFrame(tick)}}
 function clearMedia(){
  endedWhilePaused=false;cancelFrame();
  if(media){const clip=media;media=null;clip.onended=clip.onerror=clip.onplay=clip.onplaying=clip.ontimeupdate=clip.onloadedmetadata=clip.onseeked=clip.onpause=null;if(clip.native)clip.onsleep=null;clip.pause();clip.removeAttribute('src');
   // Removing src alone keeps the decoded clip playable from system media controls.
   if(!clip.native)clip.load?.()}
  if(url){URL.revokeObjectURL(url);url=null}words=[];last=-1;opts.onProgress?.(0,0);
 }
 function cancelBuffer(buffer){if(buffer&&!buffer.settled)buffer.controller.abort()}
 function cancelPagePrefetch(){cancelBuffer(pagePrefetched);pagePrefetched=null}
 function cancelSpeculation(){cancelBuffer(prefetched);prefetched=null;cancelPagePrefetch()}
 function resetTransport(){
  generation++;cancelBuffer(foreground);foreground=null;cancelSpeculation();
  if(deviceActive){deviceActive=false;device.stop()}
  clearMedia();parts=[];index=0;seekOffset=null;
 }
 function stop(){resetTransport();owner='';sourceText='';cursor=0;word(null);setState('idle')}
 function startDevice(base,notice=''){
  mode='device';deviceBase=base;deviceChoice=selectedVoice.startsWith('azure:')?'device:google':selectedVoice;deviceNotice=notice;
  if(!window.speechSynthesis){recover(generation,'기기 음성을 지원하지 않습니다.');return}
  deviceActive=true;setState('playing');device.start(sourceText.slice(base));
 }
 function recover(token,message,useDevice=opts.allowDeviceFallback){
  if(!valid(token))return;
  sync();const fallback=mode==='azure'&&playingIntent()&&useDevice&&window.speechSynthesis;
  resetTransport();
  if(fallback){startDevice(cursor,message||voiceUnavailable);return}
  setState('paused');word(cursor);status.textContent=(message||voiceUnavailable)+' 재생을 누르면 읽던 곳부터 이어져요.';
 }
 function speechParts(text,quickStart=false,offset=0){
  const remaining=text.slice(offset);
  const chunks=naturalSpeechSlices(remaining,quickStart?200:1100);
  return chunks.map(part=>({...part,start:part.start+offset}));
 }
 function bufferAudio(part,token,nextIndex,page,choice=selectedVoice,account=owner){
  const controller=new AbortController(),buffer={token,index:nextIndex,page,text:part.text,voice:choice,owner:account,controller,ready:false,settled:false};
  buffer.result=requestTimedAzureAudio(part.text,choice.slice(6),controller.signal).then(data=>{buffer.ready=true;return {data}},error=>({error})).finally(()=>{buffer.settled=true});
  return buffer;
 }
 function matches(buffer,part){return !!(buffer&&part&&buffer.text===part.text&&buffer.voice===selectedVoice&&buffer.owner===owner&&!buffer.controller.signal.aborted)}
 // Sound starts after a short first part when the player fetches the following ones itself.
 function quickParts(){return !!opts.prefetchAzure}
 function dropPrepared(){cancelBuffer(prepared);prepared=null}
 // Fetch the first part of a text that is about to be played. It never asks for consent,
 // changes what is playing or shows an error. Playing the text later uses or repeats it.
 async function prepare(text){
  const account=qaIdentity(),choice=voice.value,part=String(text||'').trim()?speechParts(String(text),quickParts())[0]:null;
  const same=()=>prepared&&prepared.text===part?.text&&prepared.voice===choice&&prepared.owner===account;
  if(!part||same()||!choice.startsWith('azure:')||window.studioSampleSession)return;
  const consented=()=>!events.signal.aborted&&account===qaIdentity()&&StudioStudyNotices.remembered('listening',studyNoticeOwner());
  if(!consented()||!await azureVoiceEnabled()||!consented()||same()||voice.value!==choice)return;
  if(playingIntent()&&selectedVoice===choice&&parts[index]?.text===part.text)return;
  dropPrepared();
  prepared=bufferAudio(part,0,0,false,choice,account);
 }
 function prefetchNext(token,clip){
  if(!opts.prefetchAzure||!valid(token)||state!=='playing'||clip!==media)return;
  const remaining=(clip.duration-clip.currentTime)/(Number(clip.playbackRate)||1),nextIndex=index+1,following=parts[nextIndex];
  if(following&&!prefetched&&(!Number.isFinite(remaining)||remaining<=45))prefetched=bufferAudio(following,token,nextIndex,false);
  if(!pagePrefetched&&(!following||(nextIndex===parts.length-1&&prefetched?.ready&&Number.isFinite(remaining)&&remaining<=45))){
   const nextPage=opts.nextPageText?.(),first=nextPage?.trim()?speechParts(nextPage)[0]:null;
   if(first)pagePrefetched=bufferAudio(first,token,0,true);
  }
 }
 async function readAzurePart(part,token,prepareOnly=false){
  const buffered=prefetched;prefetched=null;
  const usable=matches(buffered,part)&&buffered.token===token&&buffered.index===index&&!buffered.page;
  if(!usable)cancelBuffer(buffered);
  const request=usable?buffered:bufferAudio(part,token,index,false);foreground=request;
  if(!request.ready)status.textContent='Azure 음성 생성 중…';
  let result=await request.result;
  if(!valid(token)||!(playingIntent()||prepareOnly&&state==='paused'))return null;
  if(usable&&!result.data){
   // Retry a failed speculative fetch only once, when actually needed.
   const retry=bufferAudio(part,token,index,false);foreground=retry;result=await retry.result;
  }
  if(!valid(token)||!(playingIntent()||prepareOnly&&state==='paused'))return null;
  foreground=null;
  if(!result.data)throw result.error||Error(voiceUnavailable);
  return result.data;
 }
 function finish(){
  const continuation=pagePrefetched;pagePrefetched=null;resetTransport();sourceText='';owner='';cursor=0;word(null);setState('idle');
  // Transfer the prefetched next-page lease only to an actual continuation.
  // The document callback may wait for layout before claiming it.
  try{Promise.resolve(opts.onComplete?.(continuation)).finally(()=>{if(!continuation?.claimed)cancelBuffer(continuation)}).catch(()=>{})}
  catch(e){cancelBuffer(continuation);throw e}
 }
 function attachAzureClip(data,part,token){
  media=opts.nativeReader?window.StudioNativeBridge?.createAudio(data.blob,owner,opts.nativeDeadline?.()||0):null;
  if(!media){url=URL.createObjectURL(data.blob);media=new Audio(url)}
  words=data.words;partStart=part.start;last=-1;
  media.playbackRate=Number(speed.value);media.volume=Number(volume.value)/100;const clip=media;
  const current=()=>clip===media&&valid(token);
  const progress=()=>{if(current())opts.onProgress?.(clip.currentTime,clip.duration)};
  media.onplaying=()=>{if(current()&&(playingIntent()||clip.native&&state==='paused')){setState('playing');beginTick();prefetchNext(token,clip)}};
  // Bluetooth disconnects and system media keys can start the element directly.
  // After an in-app pause, only the in-app play button may start it again.
  if(!clip.native)media.onplay=()=>{if(current()&&state==='paused')clip.pause()};
  if(clip.native){media.onpause=()=>{if(current()&&state==='playing'){sync();cancelFrame();cancelSpeculation();setState('paused')}};media.onsleep=()=>{if(current())opts.onSleep?.()}};
  media.onloadedmetadata=()=>{if(!current())return;if(seekOffset!==null){const target=seekOffset;seekOffset=null;moveAzure((target.fromEnd?clip.duration:0)+target.delta)}progress()};
  media.ontimeupdate=()=>{if(current()){sync();progress();prefetchNext(token,clip)}};
  media.onseeked=()=>{if(current()){sync();progress()}};
  media.onended=()=>{if(!current())return;if(state==='paused'){endedWhilePaused=true;return}if(playingIntent()){index++;void next(token)}};
  media.onerror=()=>recover(token,'음성을 재생할 수 없습니다.');
  status.textContent=words.length?'':'이 음성의 단어 위치를 받지 못했습니다. 음성만 재생합니다.';
  return clip;
 }
 async function playClip(clip,token){
  try{await clip.play();if(valid(token)&&clip===media&&playingIntent()){if(!clip.native)setState('playing');beginTick();prefetchNext(token,clip)}}
  catch(e){if(valid(token)&&clip===media&&playingIntent()){if(e.name==='NotAllowedError'){cancelSpeculation();setState('paused');clip.pause();status.textContent='재생 버튼을 눌러 계속 읽어 주세요.'}else recover(token,e.message)}}
 }
 async function next(token,prepareOnly=false){
  if(!valid(token)||!(playingIntent()||prepareOnly&&state==='paused'))return;
  if(index>=parts.length){finish();return}
  const part=parts[index];clearMedia();cursor=part.start;if(!prepareOnly)setState('loading');
  try{
   const data=await readAzurePart(part,token,prepareOnly);if(!data||!valid(token)||!(playingIntent()||prepareOnly&&state==='paused'))return;
   opts.onUsage?.();const clip=attachAzureClip(data,part,token);if(valid(token)&&clip===media&&playingIntent())await playClip(clip,token);
  }catch(e){if(valid(token)&&(playingIntent()||prepareOnly&&state==='paused')){opts.onUsage?.();if(e.reason==='free_voice_used'&&playingIntent())recover(token,'기기 음성으로 재생 중',true);else recover(token,e.message)}}
 }
 async function launch(continuation=null,quickStart=false){
  const token=generation;
  if(!selectedVoice){cancelBuffer(continuation);status.textContent='음성을 선택해 주세요.';setState('paused');return}
  if(window.studioSampleSession){
   cancelBuffer(continuation);
   if(!preferredDeviceVoice('device:google'))return recover(token,'이 기기에 설치된 영어 음성이 없어요.');
   startDevice(cursor,'샘플 · 기기 음성');return;
  }
  mode=selectedVoice.startsWith('azure:')?'azure':'device';
  const quick=quickStart||!continuation&&quickParts();
  if(mode==='device'){cancelBuffer(continuation);startDevice(cursor);return}
  setState('loading');status.textContent='음성 준비 중…';
  // Claim immediately so completion cleanup cannot cancel a continuation
  // during an asynchronous consent or availability check.
  if(continuation){continuation.claimed=true;foreground=continuation;}
  try{
   if(opts.allowDeviceFallback){
    const available=await azureVoiceEnabled();
    if(!valid(token)||!playingIntent())return;
    if(!available&&window.speechSynthesis){startDevice(cursor,'Azure 음성을 사용할 수 없습니다.');return}
    if(!available){recover(token,'Azure 음성을 사용할 수 없습니다.');return}
   }
   if(!await azureReadingConsent()){if(valid(token)&&playingIntent()){resetTransport();setState('paused');word(cursor);status.textContent='음성 전송 동의가 필요합니다.'}return}
   if(!valid(token)||!playingIntent())return;
   parts=speechParts(sourceText,quick,cursor);index=0;
   if(continuation?.page&&matches(continuation,parts[0])){prefetched=continuation;foreground=null;Object.assign(prefetched,{token,index:0,page:false});continuation=null}
   if(!prefetched&&matches(prepared,parts[0])){prefetched=Object.assign(prepared,{token,index:0});prepared=null}
   void next(token);
  }catch(e){if(valid(token)&&playingIntent())recover(token,e.message)}
  finally{if(foreground===continuation)foreground=null;cancelBuffer(continuation)}
 }
 function start(text,continuation=null,{quickStart=false,offset=0}={}){
  document.dispatchEvent(new Event('studio:study-playback'));stop();syncPlaybackRate();sourceText=String(text);owner=qaIdentity();
  if(student&&!student.guest_trial&&!config.review&&!opts.allowVoiceSelection&&!voice.value)voice.value=defaultReadingVoice();
  selectedVoice=voice.value;cursor=Number.isFinite(offset)?Math.max(0,Math.min(sourceText.length-1,Math.trunc(offset))):0;if(!sourceText.trim()){cancelBuffer(continuation);return Promise.resolve()}
  return launch(continuation,quickStart);
 }
 function pause(){
  if(!playingIntent())return;
  sync();if(state==='loading'){resetTransport();setState('paused');word(cursor);status.textContent='';return}
  cancelSpeculation();if(deviceActive)device.pause();else{setState('paused');media?.pause();cancelFrame()}
 }
 function resume(){
  if(state!=='paused'||owner!==qaIdentity())return;
  syncPlaybackRate();document.dispatchEvent(new Event('studio:study-playback'));
  if(deviceActive){setState('playing');device.resume();return}
  if(foreground&&!media){setState('loading');return}
  if(media){const token=generation;setState('loading');if(endedWhilePaused){index++;void next(token);return}void playClip(media,token);return}
  resetTransport();selectedVoice=voice.value;void launch(null,true);
 }
 function seekText(offset){
  if(mode!=='azure'||!media||!['playing','paused'].includes(state)||!Number.isFinite(media.duration))return false;
  const relative=offset-partStart,entry=words.find(w=>w.offset===relative);
  if(!entry||relative<0||entry.time<0||entry.time>=media.duration)return false;
  endedWhilePaused=false;media.currentTime=entry.time;last=-1;cursor=offset;sync();return true;
 }
 function moveAzure(seconds){
  if(!media||!Number.isFinite(media.duration))return;
  if(seconds<0&&index>0||seconds>media.duration&&index+1<parts.length){
   const forward=seconds>media.duration;index+=forward?1:-1;
   const prepareOnly=state==='paused';
   cancelPagePrefetch();cancelBuffer(foreground);foreground=null;generation++;
   if(!forward||prefetched?.index!==index){cancelBuffer(prefetched);prefetched=null}else prefetched.token=generation;
   seekOffset={fromEnd:!forward,delta:forward?seconds-media.duration:seconds};void next(generation,prepareOnly);return;
  }
  if(seconds<0&&index===0&&opts.onBackwardBoundary?.(seconds,partStart))return;
  if(seconds<media.duration)endedWhilePaused=false;
  media.currentTime=Math.min(media.duration,Math.max(0,seconds));opts.onProgress?.(media.currentTime,media.duration);last=-1;sync();
 }
 function changeVoice(){
  if(state==='idle'||!sourceText)return;
  sync();const continuePlaying=playingIntent();
  resetTransport();selectedVoice=voice.value;word(cursor);status.textContent='';
  if(continuePlaying)void launch(null,true);else setState('paused');
 }
 function changeSpeed(){
  if(media){sync();media.playbackRate=Number(speed.value)}
  else if(deviceActive&&state==='playing'){device.pause();device.resume()}
 }
 function syncPlaybackRate(){
  const account=preferenceOwner();if(account!==qaIdentity()||!restoreStudyPlaybackRate(speed,account))return;
  // A preference update is a change, not a synthetic user drag.
  // The same listener updates the clip and its visible multiplier.
  if(typeof speed.dispatchEvent==='function')speed.dispatchEvent(new Event('change',{bubbles:true}));
  else changeSpeed();
 }
 const events=new AbortController(),listener={signal:events.signal};
 voice.addEventListener('change',changeVoice,listener);
 speed.addEventListener('change',()=>{const account=preferenceOwner();if(account===qaIdentity())saveStudyPlaybackRate(speed.value,account);changeSpeed()},listener);
 document.addEventListener?.('studio:reading-rate',syncPlaybackRate,listener);
 syncPlaybackRate();
 volume.addEventListener('input',()=>{if(media)media.volume=Number(volume.value)/100},listener);
 return {start,pause,resume,stop,prepare,dispose(){events.abort();dropPrepared();stop()},cancelPagePrefetch,
  setDeadline(value){media?.setDeadline?.(value)},seekText,seek(seconds){if(mode==='azure'&&Number.isFinite(seconds))moveAzure(seconds)},
  skip(seconds){if(!Number.isFinite(seconds))return;if(deviceActive)return device.skip(seconds);if(media&&['playing','paused'].includes(state))moveAzure(media.currentTime+seconds)},
  get state(){return state},get position(){return cursor}};
}
function speechControlIcon(kind,label,action,showLabel=false){
 const b=button('','secondary speech-control-icon'+(showLabel?' speech-control-text':''),action),ns='http://www.w3.org/2000/svg';
 b.dataset.speechAction=kind;const svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('width','17');svg.setAttribute('height','17');svg.setAttribute('fill','currentColor');svg.setAttribute('aria-hidden','true');svg.setAttribute('focusable','false');
 const path=document.createElementNS(ns,'path');path.setAttribute('d',kind==='pause'?'M6 4h4v16H6zM14 4h4v16h-4z':kind==='stop'?'M5 5h14v14H5z':'M7 4.5 20 12 7 19.5z');svg.append(path);b.append(svg);
 if(showLabel){const caption=make('span','speech-control-label',label);b.append(caption)}b.setAttribute('aria-label',label);b.title=label;return b;
}
function speechPlaybackRunning(state){return state==='loading'||state==='playing'}
function toggleSpeechPlayback(player,start){
 if(!player)return;
 if(speechPlaybackRunning(player.state))player.pause();
 else if(player.state==='paused')player.resume();
 else start();
}
function paintSpeechPlaybackButton(control,state,{play='읽어주기',resume='이어 듣기',pause='일시정지'}={}){
 const action=speechPlaybackRunning(state)?'pause':'play',label=state==='loading'?'음성 준비 중 · 일시정지':state==='playing'?pause:state==='paused'?resume:play;
 control.dataset.speechAction=action;control.dataset.playbackState=state==='idle'?'stopped':state;
 control.setAttribute('aria-label',label);control.title=label;
 const path=control.querySelector('path');if(path)path.setAttribute('d',action==='pause'?'M6 4h4v16H6zM14 4h4v16h-4z':'M7 4.5 20 12 7 19.5z');
 const caption=control.querySelector('.speech-control-label');if(caption)caption.textContent=state==='loading'?'음성 준비 중':label;
}

// One stable, ordered transport for both Reader and Shadowing. Surfaces keep
// their own player/recording/seek actions; the shared pair owns its visual state.
function createStudyTransport(label,onPlay,onStop,{showLabel=false,resume,pause}={}){
 const play=speechControlIcon('play',label,onPlay,showLabel),stop=speechControlIcon('stop','정지',onStop);
 stop.disabled=true;
 return {play,stop,mount(host){host.append(play,stop)},paint(state,{playDisabled,stopEnabled=state!=='idle'}={}){
  paintSpeechPlaybackButton(play,state,{play:label,resume,pause});
  if(playDisabled!==undefined)play.disabled=playDisabled;
  stop.disabled=!stopEnabled;
 }};
}
