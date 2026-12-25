/* Student-owned mock speaking session. Original responses persist only on explicit save after the exam report consent, or with the learner's opt-in auto-save; question identifiers sync per student, category counts stay local. AI transfers are opt-in. */
(() => {
 const get=id=>document.getElementById('speaking'+id),panel=get('SimulationPanel');
 if(!panel)return;
 // Fail closed in read-only snapshots and incomplete sandbox initialization.
 const sampleSession=window.studioStudentPreview&&window.studioSelectedStudentPreview===false&&window.studioSampleSession;
 if(window.studioStudentPreview&&!sampleSession)return;
 const names=['Title','Setup','TossGoal','Start','Exit','SurveyEdit','SurveyNew','SurveySummary','SurveySaveRow','SurveySave','Survey','SurveyCount','SurveyProgress','SurveyTitle','SurveyOptions','SurveyBack','SurveyNext','InterviewNote','ShowText','QuestionMore','PracticeMore','LevelGroup','AssessmentOptions','OpicGoalGroup','OpicGoal','OpicGoalNote','TossGoalGroup','TossGoalNote','TossTable','Orientation','OrientationMeta','OrientationGuide','ConsentGroup','VoiceRow','VoiceChoice','VoiceInfo','AutoRow','AutoTranscribe','AutoLabel','AutoGuide','AutoInfo','AutoSaveRow','AutoSave','StartBar','TextStart','OrientationBack','SampleListen','SampleMic','BeginExam','Adjustment','AdjustmentTime','Question','QuestionNumber','QuestionType','Progress','Phase','Countdown','RecordBar','RecordTime','Meter','TimeLimits','ReadingLimitRow','ReadingLimit','PrepLimit','AnswerLimit','Prompt','Picture','Information','Listen','Advance','Skip','PracticeReview','PracticeTitle','PracticeAIStatus','PracticeContent','Retry','PracticeNext','Review','Report','Summary','ReviewGoal','AIStatus','AnalyzeAll','TranscribeAll','ToggleAll','BatchStatus','FocusSummary','Recordings','Restart','Finish','Status'];
 const ui=Object.fromEntries(names.map(id=>[id,get(id)])),data=StudioSpeakingExam;
 const sample=sampleSession?studioSampleSpeakingScreen(ui,data):null;
 const readingSize=typeof studyReadingSizeControl==='function'?studyReadingSizeControl(()=>[ui.Prompt,...panel.querySelectorAll('.speaking-model-answer,.speaking-review-prompt')].filter(Boolean)):null;
 if(readingSize){readingSize.element.classList.add('speaking-reading-size');readingSize.element.hidden=true;panel.querySelector('.speaking-heading')?.insertBefore(readingSize.element,ui.Exit)}
 // A public link opens one exam and delivers every finished attempt to the teacher.
 const mock=window.studioMockExam||null;
 const OPIC_TOTAL=40*60,OPIC_SUGGESTED_SECONDS=120,OPIC_FIRST_SESSION=7;
 let directed=new Set(),exam='opic',mode='exam',questions=[],index=0,results=[],owner='',phase='setup',session=0,timer=null,overallTimer=null,deadline=0,expired=false,recorder=null,speech=null,surveyIndex=0,answers=[],level=0,goal='',plan=null,adjusted=false,listens=[],speechTimeout=null;
 let autoTranscribe=false,voiceApproved=null,voiceCache=new Map(),speechRun=0,speechUrl=null,speechButton=null,speechLabel='',pronunciationCapability=null;
 const active=()=>!!student?.id&&!student.guest_trial&&!admin&&!config.review&&!publicPage&&currentStudioView==='myLessons'&&!panel.classList.contains('hidden');
 const ownsSession=()=>active()&&String(student.id)===owner;
 const current=token=>token===session&&ownsSession();
 const question=()=>questions[index];
 const library=get('Library');
 let requestPlan=null,firstTakes=[],librarySeq=0;
 // Optional services must not keep a student from starting. Older browsers lack timeout().
 let replyTimer=null;
 const REPLAY_WAIT=5000,SOUND_WAIT=10000,START_WAIT=6000,startSignal=()=>({signal:AbortSignal.timeout?.(START_WAIT)});
 const surveyEndpoint='studio/opic-survey',surveyVersion=1;
 let savedSurvey=null;
 function showSurveyActions(snapshot=null){
  savedSurvey=snapshot;
  const reuse=!!snapshot?.answers;
  ui.SurveyEdit.hidden=ui.SurveyNew.hidden=ui.SurveySummary.hidden=!reuse;
  ui.SurveySummary.replaceChildren(...(reuse?data.survey.flatMap((group,i)=>[make('dt','',data.surveyLabels[i]),
   make('dd','',snapshot.answers[i].map(n=>group.options[n].label).join(', '))]):[]));
  ui.Start.textContent=exam==='toss'?'모의고사 시작':reuse?'이전 설문 사용':'설문조사 시작';
  ui.Start.disabled=false;
 }
 async function loadSurvey(identity,valid){
  ui.Start.disabled=true;
  try{
   const snapshot=await api(surveyEndpoint,null,'GET',{signal:AbortSignal.timeout(6000)});
   if(!valid())return;
   if(snapshot.account!==identity||snapshot.version!==surveyVersion||!Number.isInteger(snapshot.revision)||
      (snapshot.answers!==null&&!data.validSurvey(snapshot.answers)))throw Error('invalid survey');
   showSurveyActions(snapshot);
  }catch{
   if(!valid())return;
   showSurveyActions();
   status('이전 설문을 불러오지 못했어요. 새 설문으로 연습할 수 있어요.');
  }
 }
 function setupLibrary(){
  const seq=++librarySeq;
  library?.replaceChildren();
  showSurveyActions();
  if(!active()||phase!=='setup')return;
  const identity=String(student.id);
  const valid=()=>seq===librarySeq&&active()&&String(student.id)===identity&&phase==='setup';
  if(exam==='opic')void loadSurvey(identity,valid);
  if(mock||!library||typeof speakingStudentPorts!=='function')return;
  studioSpeakingKit().then(kit=>{
   if(valid())kit.hub(library,exam,speakingStudentPorts(kit,identity,valid));
  }).catch(()=>{if(valid())library.textContent='저장 기록을 불러올 수 없습니다.';});
 }
 function launch(options){
  if(!active()||phase!=='setup')return;
  cleanup(false);choose(options.exam);mode='practice';
  for(const b of panel.querySelectorAll('[data-speaking-mode]'))b.setAttribute('aria-pressed',String(b.dataset.speakingMode===mode));
  const r=options.r;
  if(!r){
   requestPlan=options;
   status(options.task+' · 연습을 시작하세요.');return;
  }
  requestPlan=options;owner=String(student.id);goal=r.goal;level=r.tasks[options.i??0]?.level||3;
  renderOrientation();ui.Orientation.scrollIntoView({block:'start'});
 }
 function planQuestions(options){
  if(!options.a){
   const matches=questions.filter(q=>q.type===options.task);
   if(options.task==='Introduction')return matches;
   return data.quickPractice(questions,options.minutes,[options.task]);
  }
  const {r,i,a}=options;
  const recalled=data.recall([r.tasks[i].id],level);
  const q=recalled.find(item=>item.itemId===r.tasks[i].id);
  if(!q||q.prompt!==a.question)return [];
  if(a.recorded)firstTakes[0]={url:a.url,transcript:a.transcript,comparison:a.pronunciation};
  return [q];
 }
 const spokenMetrics=r=>{
  const values=r?.pronunciation?.metrics||{};
  return r?.comparison||[['accuracy','정확도'],['fluency','유창성'],['completeness','완성도']]
   .filter(([k])=>Number.isFinite(values[k])).map(([k,title])=>title+' '+values[k]).join(' · ');
 };
 // Account/browser-scoped metadata only. No audio, survey answers, transcripts, or provider results.
 const privateHistory=new Map();let shownKeys=new Set(),trendSession='';
 function readLocal(key,fallback=[]){if(sample)return privateHistory.get(key)||fallback;try{const raw=localStorage.getItem(key);if(raw!==null)return JSON.parse(raw)}catch{}return privateHistory.get(key)||fallback}
 function writeLocal(key,value){
  const serialized=JSON.stringify(value);if(JSON.stringify(privateHistory.get(key))===serialized)return;
  privateHistory.set(key,value);if(sample)return;try{localStorage.setItem(key,serialized)}catch{}
 }
 const questionHistoryKey=()=> 'studio-speaking-question-keys:v1:'+owner+':'+exam;
 const trendKey=()=> 'studio-speaking-trends:v1:'+owner+':'+exam;
 // Serialize writes so an old response cannot undo a newer exposure.
 let syncQueue=Promise.resolve();
 function syncHistory(){
  const key=questionHistoryKey(),account=owner,kind=exam;
  const pendingKey=key+':pending';
  syncQueue=syncQueue.then(async()=>{
   if(!ownsSession()||account!==owner||kind!==exam)return;
   const pending=data.recentKeys(readLocal(pendingKey));
   const seed=data.recentKeys(readLocal(key));
   const result=await api('studio/speaking-history',{exam:kind,account,seed,pending},'POST',startSignal());
   if(account===owner&&kind===exam)edition=result.edition;
   if(!Array.isArray(result.keys))throw new Error('history unavailable');
   const remaining=data.recentKeys(readLocal(pendingKey)).filter(value=>!pending.includes(value));
   writeLocal(pendingKey,remaining);
   writeLocal(key,data.recentKeys([...result.keys.filter(value=>!remaining.includes(value)),...remaining]));
  }).catch(()=>{if(ownsSession()&&account===owner&&kind===exam)status('이 기기에 저장했어요. 다음 시험에서 출제 기록을 다시 동기화합니다.');});
  return syncQueue;
 }
 function rememberQuestion(q){
  if(!ownsSession()||!q.bankKey||shownKeys.has(q.bankKey))return;
  shownKeys.add(q.bankKey);
  for(const key of [questionHistoryKey(),questionHistoryKey()+':pending']){
   const history=data.recentKeys(readLocal(key));
   writeLocal(key,[...history.filter(value=>value!==q.bankKey),q.bankKey].slice(-1024));
  }
  void syncHistory();
 }
 function tossQuestions(){
  const history=data.recentKeys(readLocal(questionHistoryKey()));
  const pictures=history.filter(k=>k.startsWith('toss:picture:')).map(k=>k.slice('toss:picture:'.length));
  return data.buildToss(pictures,Math.random,history,!goal?2:Number(goal)<=90?1:Number(goal)<=150?2:3).questions;
 }
 function persistTrend(){
  if(!ownsSession()||!trendSession)return [];
  const key=trendKey(),raw=readLocal(key),sessions=Array.isArray(raw)?raw.filter(s=>s?.id!==trendSession).slice(-9):[];
  const items=results.flatMap((r,i)=>r?.suggestion&&r.suggestionTranscript===String(r.transcript||'').trim()&&questions[i]?[{type:questions[i].type,categories:[...new Set(r.suggestion.diagnostics.map(p=>p.category).filter(key=>Object.hasOwn(data.categoryLabels,key)))]}]:[]);
  if(items.length)sessions.push({id:trendSession,items});
  writeLocal(key,sessions);return data.weakTaskTrends(sessions);
 }
 const isPractice=()=>mode==='practice';
 const questionNotes=make('div');
 ui.Prompt.parentElement.after(questionNotes);
 function show(screen){
  questionNotes.replaceChildren();
  for(const name of ['Setup','Survey','Orientation','Adjustment','Question','PracticeReview','Review'])ui[name].hidden=name.toLowerCase()!==screen;
  const answering=['question','adjustment'].includes(screen),focused=!isPractice()&&answering;
  document.documentElement.classList.toggle('speaking-focus',answering);
  keepAwake(answering||screen==='practicereview');
  const entering=screen==='question'?phase==='orientation':['orientation','review'].includes(screen);
  // On the prep screen, keep messages beside the start button that is always in view.
  if(screen==='orientation')ui.StartBar.prepend(ui.Status);else panel.querySelector('.speaking-simulation').append(ui.Status);
  panel.classList.toggle('speaking-exam-active',focused);panel.dataset.exam=exam;
  ui.Title.textContent=focused?(exam==='opic'?'OPIc':'TOEIC Speaking')+' · 실전 모의고사':'Speaking Simulation';
  ui.Exit.textContent=isPractice()?'연습 종료':'시험 종료';ui.Exit.hidden=['setup','review'].includes(screen);phase=screen;if(readingSize){readingSize.element.hidden=!['question','review','practicereview'].includes(screen);if(!readingSize.element.hidden)readingSize.refresh();else readingSize.clear()}
  if(entering)panel.scrollIntoView({block:'start'});
 }
 // Screens may lock mid-answer. Unsupported browsers keep the existing resume behavior.
 let wakeWanted=false,wakeLock=null;
 function keepAwake(wanted){
  wakeWanted=wanted&&!sample;
  if(!wakeWanted){void wakeLock?.release().catch(()=>{});wakeLock=null;return;}
  if(wakeLock||!navigator.wakeLock||document.hidden)return;
  const pending=wakeLock={release:async()=>{}};
  navigator.wakeLock.request('screen').then(lock=>{
   if(wakeLock!==pending){void lock.release();return;}
   wakeLock=lock;lock.addEventListener?.('release',()=>{if(wakeLock===lock)wakeLock=null;});
  }).catch(()=>{if(wakeLock===pending)wakeLock=null;});
 }
 const unsaved=()=>!sample&&phase!=='setup'&&(['recording','finishing'].includes(phase)||results.some(r=>r?.blob)&&hasUnsaved());
 const discard=message=>!unsaved()||confirm(message);
 function canLeave(){return discard('저장하지 않은 녹음이 있어요. 나가면 모두 삭제돼요. 나갈까요?');}
 window.addEventListener('beforeunload',event=>{if(unsaved()){event.preventDefault();event.returnValue='';}});
 // Level only. The samples never leave this function.
 let stopMeter=()=>{};
 function watchLevel(stream){
  stopMeter();ui.Meter.hidden=true;
  let context;
  try{
   context=new AudioContext();
   const analyser=context.createAnalyser(),source=context.createMediaStreamSource(stream);
   analyser.fftSize=512;source.connect(analyser);
   const samples=new Uint8Array(analyser.fftSize);
   ui.Meter.hidden=false;
   const clock=setInterval(()=>{
    analyser.getByteTimeDomainData(samples);
    let sum=0;for(const v of samples)sum+=(v-128)**2;
    ui.Meter.style.setProperty('--level',Math.min(1,Math.sqrt(sum/samples.length)/32).toFixed(2));
   },100);
   stopMeter=()=>{clearInterval(clock);source.disconnect();void context.close().catch(()=>{});ui.Meter.style.setProperty('--level',0);stopMeter=()=>{};};
  }catch{void context?.close?.().catch(()=>{});}
 }
 function status(message=''){ui.Status.textContent=message;}
 function clearTimer(){if(timer!==null)clearInterval(timer);timer=null;clearInterval(replyTimer);replyTimer=null;}
 function clearOverallTimer(){if(overallTimer!==null)clearInterval(overallTimer);overallTimer=null;}
 function stopSpeech(){
  ++speechRun;ui.Question.removeAttribute('data-speaking');
  if(speechTimeout!==null)clearTimeout(speechTimeout);speechTimeout=null;
  if(speech){speech.onended=speech.onerror=null;speech.pause();speech.removeAttribute('src');speech=null;}
  clearTimeout(slowTimer);
  if(speechUrl){URL.revokeObjectURL(speechUrl);speechUrl=null;}
  if(speechButton)speechButton.textContent=speechLabel;speechButton=null;
 }
 function releaseCapture(){stopMeter();ui.RecordBar.hidden=true;ui.Question.removeAttribute('data-recording');clearTimer();stopSpeech();recorder?.dispose();recorder=null;}
 // Keep review practice separate from the timed exam recorder and its answers.
 const reviewTools=speakingPassages(()=>ownsSession()&&['review','practicereview'].includes(phase));
 function cleanup(reopen=true){
  ++librarySeq;showSurveyActions();
  ui.SurveySave.checked=true;ui.SurveySave.disabled=ui.SurveyBack.disabled=false;
  reviewTools.stop();
  reportPanel?.remove();reportPanel=null;hasUnsaved=()=>true;ui.Report.replaceChildren();ui.Report.hidden=true;
  for(const first of firstTakes)if(first?.blob)URL.revokeObjectURL(first.url);
  firstTakes=[];requestPlan=null;
  ++session;clearOverallTimer();releaseCapture();closeMic();
  libraryRequest=null;focusSelect?.remove();focusSelect=null;
  for(const result of results)if(result?.url)URL.revokeObjectURL(result.url);
  questions=[];results=[];index=0;owner='';shownKeys=new Set();trendSession='';answers=[];level=0;goal='';autoSave=false;skipVoice=null;ui.TextStart.hidden=true;surveyIndex=0;deadline=0;expired=false;plan=null;adjusted=false;listens=[];autoTranscribe=false;voiceApproved=null;voicePending=null;voiceCache=new Map();pronunciationCapability=null;
  ui.VoiceChoice.checked=ui.AutoTranscribe.checked=false;ui.BeginExam.disabled=false;ui.SampleListen.disabled=false;ui.SampleMic.disabled=false;ui.OrientationBack.disabled=false;
  ui.Recordings.replaceChildren();ui.PracticeContent.replaceChildren();ui.BatchStatus.textContent='';ui.AnalyzeAll.onclick=ui.TranscribeAll.onclick=ui.ToggleAll.onclick=null;ui.FocusSummary.replaceChildren();ui.FocusSummary.hidden=true;ui.SurveyOptions.replaceChildren();ui.AIStatus.textContent='';show('setup');status();if(reopen===true)setupLibrary();
 }
 function sync(){if(phase!=='setup'&&!ownsSession())cleanup();else if(phase==='setup')setupLibrary();}
 const goalControls={opic:[ui.OpicGoal,ui.OpicGoalNote],toss:[ui.TossGoal,ui.TossGoalNote]};
 function paintChoices(){
  for(const input of ui.AssessmentOptions.querySelectorAll('input'))input.checked=Number(input.value)===level;
  for(const [kind,[host,note]] of Object.entries(goalControls)){
   for(const input of host.querySelectorAll('input'))input.checked=kind===exam&&input.value===goal;
   for(const row of note.querySelectorAll('[data-values]'))row.classList.toggle('selected',kind===exam&&!!goal&&row.dataset.values.split(' ').includes(goal));
  }
 }
 data.levelLabels.forEach((text,i)=>{
  const label=make('label','speaking-option'),input=make('input'),copy=make('span','',(i+1)+'. '+text);
  input.type='radio';input.name='speakingSelfAssessment';input.value=String(i+1);
  input.onchange=()=>{level=i+1;status();};
  copy.append(make('small','',data.assessment[i]));label.append(input,copy);ui.AssessmentOptions.append(label);
 });
 for(const [kind,[,note]] of Object.entries(goalControls)){
  const list=make('ul');
  for(const {name,range,text,values} of data.goalGuide(kind)){
   const row=make('li');row.dataset.values=values.join(' ');
   row.append(make('strong','',name+(range?' · '+range:'')),make('span','',text));list.append(row);
  }
  note.append(make('p','tiny','N은 초급, I는 중급, A는 고급이에요. 뒤의 L·M·H는 그 안에서 하·중·상이에요.'),list);
 }
 for(const [kind,[host]] of Object.entries(goalControls))for(const value of ['',...data.goalChoices[kind]]){
  const label=make('label'),input=make('input');
  input.type='radio';input.name='speakingGoal-'+kind;input.value=value;
  input.onchange=()=>{goal=value;paintChoices();status();};
  label.append(input,make('span','',data.goalLabel(kind,value)));host.append(label);
 }
 function choose(value){requestPlan=null;exam=value;setupLibrary();for(const button of panel.querySelectorAll('[data-speaking-exam]'))button.setAttribute('aria-pressed',String(button.dataset.speakingExam===exam));status();}
 for(const button of panel.querySelectorAll('[data-speaking-exam]'))button.onclick=()=>choose(button.dataset.speakingExam);
 for(const button of panel.querySelectorAll('[data-speaking-mode]'))button.onclick=()=>{
  requestPlan=null;mode=button.dataset.speakingMode;
  for(const item of panel.querySelectorAll('[data-speaking-mode]'))item.setAttribute('aria-pressed',String(item.dataset.speakingMode===mode));
  status();
 };
 function renderSurvey(){
  show('survey');status();const group=data.survey[surveyIndex],selected=answers[surveyIndex]||[];
  ui.SurveyCount.textContent=(surveyIndex+1)+' / '+data.survey.length;ui.SurveyProgress.max=data.survey.length;ui.SurveyProgress.value=surveyIndex+1;
  ui.SurveyTitle.textContent=group.title+(group.multiple?' (복수 선택 가능)':'');
  ui.SurveyOptions.replaceChildren();
  group.options.forEach((option,i)=>{
   const label=make('label','speaking-option'),input=make('input');input.type=group.multiple?'checkbox':'radio';input.name='speakingSurveyResponse';input.checked=selected.includes(i);input.value=String(i);
   input.onchange=()=>{
    let list=answers[surveyIndex]||[];
    if(!group.multiple)list=[i];
    else if(input.checked)list=option.topic===null?[i]:[...list.filter(j=>group.options[j].topic!==null&&j!==i),i];
    else list=list.filter(j=>j!==i);
    answers[surveyIndex]=list;
    for(const el of ui.SurveyOptions.querySelectorAll('input'))el.checked=list.includes(Number(el.value));
    ui.SurveyNext.disabled=!list.length;
   };
   label.append(input,make('span','',option.label));ui.SurveyOptions.append(label);
  });
  ui.SurveySaveRow.hidden=surveyIndex!==data.survey.length-1;
  ui.SurveyNext.disabled=!selected.length;ui.SurveyNext.textContent=surveyIndex===data.survey.length-1?'시험 준비':'다음';
 }
 function sampleText(){return exam==='opic'?'What do you like to do in your free time?':'This is a sample announcement. The library will open at nine tomorrow morning.';}
 const practiceGroups={
  opic:['Introduction','Description','Routine','Past experience','Role-play: ask questions','Role-play: solve a problem','Related experience','Comparison','Opinion'],
  toss:['Read aloud','Describe a picture','Respond to questions','Use provided information','Express an opinion']
 };
 let focusSelect=null,libraryRequest,edition=null,lastLibrary={};
 async function fetchLibrary(token){
  try{
   const result=await api('studio/speaking-results?practice=1',null,'GET',startSignal());
   if(!current(token)||result.account!==owner)return [];
   if(result.library){lastLibrary=result.library;edition=result.library.edition;}
   const latest=new Map();
   for(const r of result.rows.filter(r=>r.exam===exam)){
    for(const t of r.tasks)if(t.id&&!latest.has(t.id))latest.set(t.id,t);
   }
   const priority=t=>!t.recorded?3:t.issues.some(k=>['task','transcript_match'].includes(k))?2:t.issues.length;
   return [...latest.values()].filter(priority).sort((a,b)=>priority(b)-priority(a));
  }catch{return [];}
 }
 function prepareFocus(){
  focusSelect?.remove();focusSelect=null;
  if(!isPractice())return;
  const select=document.createElement('select');
  select.setAttribute('aria-label','연습 유형');
  select.style.cssText='max-width:100%;min-height:44px;font:inherit';
  select.add(new Option('전체 유형',''));
  const weak=data.weakTaskTrends(readLocal(trendKey())).map(row=>row.type).filter(type=>practiceGroups[exam].includes(type));
  if(weak.length)select.add(new Option('취약 유형 집중 연습','weak'));
  for(const minutes of [5,10,15])select.add(new Option('Quick Practice · 약 '+minutes+'분','quick'+minutes));
  select.weakTypes=weak;
  for(const type of practiceGroups[exam]){
   select.add(new Option((weak.includes(type)?'집중 추천 · ':'')+type,type));
  }
  const meta=ui.OrientationMeta,summary=meta.textContent;
  select.onchange=()=>{meta.textContent=select.value?'선택 유형 연습':summary;};
  meta.after(select);focusSelect=select;
  libraryRequest.then(rows=>{
   if(select!==focusSelect||phase!=='orientation'||!ownsSession()||!rows.length)return;
   select.retries=rows;
   select.add(new Option('Try Again · 이전에 어려웠던 문항','retry'));
   if(!weak.length){
    const scores=new Map();
    for(const t of rows)scores.set(t.task,(scores.get(t.task)||0)+1);
    weak.push(...[...scores].sort((a,b)=>b[1]-a[1]).slice(0,3).map(([task])=>task));
   }
   if(!select.querySelector('[value="weak"]'))select.add(new Option('취약 유형 집중 연습','weak'));
  });
 }
 // Account/browser-scoped convenience only. Archived retries keep their own target.
 const prepKey=()=>'studio-speaking-prep:v1:'+owner+':'+exam;
 let autoSave=false,skipVoice=null,micReady=false;
 function restoreChoices(){
  const saved=readLocal(prepKey(),{})||{},opic=exam==='opic',fixed=!!requestPlan?.a;
  if(!goal&&data.goalChoices[exam].includes(saved.goal))goal=saved.goal;
  if(opic&&!level&&Number.isInteger(saved.level)&&saved.level>=1&&saved.level<=6)level=saved.level;
  ui.AutoSave.checked=saved.autoSave===true;optedOut=Array.isArray(saved.optedOut)?saved.optedOut:[];
  ui.LevelGroup.hidden=!opic||fixed;ui.OpicGoalGroup.hidden=!opic||fixed;ui.TossGoalGroup.hidden=opic||fixed;ui.TossTable.hidden=opic||isPractice();
  paintChoices();
 }
 function paintMic(){ui.SampleMic.textContent=micReady?'✓ 마이크 준비됨':'마이크 확인';}
 // Browsers inside apps ask for the microphone every time it opens. Open it once per exam and
 // mute it between answers. An iPhone plays quietly while the microphone is open and does not
 // ask again, so it still closes there.
 const keepMic=!/iP(hone|ad|od)/.test(navigator.userAgent)&&!(navigator.platform==='MacIntel'&&navigator.maxTouchPoints>1);
 let micStream=null;
 async function openMic(){
  if(!micStream?.getTracks().every(track=>track.readyState!=='ended'))micStream=await navigator.mediaDevices.getUserMedia({audio:true});
  for(const track of micStream.getTracks())track.enabled=true;
  return micStream;
 }
 function closeMic(stream=micStream){
  stream?.getTracks().forEach(track=>track.stop());
  if(stream===micStream)micStream=null;
 }
 function restMic(stream){
  if(!keepMic||stream!==micStream||['setup','review'].includes(phase))closeMic(stream);
  else for(const track of stream.getTracks())track.enabled=false;
 }
 async function checkMicrophone(valid){
  if(sample||micReady)return true;
  status('마이크 권한 확인 중…');
  try{
   restMic(await openMic());
   if(!valid())closeMic();
   micReady=true;paintMic();if(valid())status();return true;
  }catch{if(valid())status('마이크를 사용할 수 없어요. 브라우저 설정에서 마이크를 허용한 뒤 다시 눌러 주세요.');return false;}
 }
 function renderOrientation(){
  show('orientation');status();ui.SampleListen.textContent='소리 확인';restoreChoices();paintMic();void prepareConsent();
  ui.OrientationMeta.textContent=exam==='opic'?(isPractice()?'12–15문항 · 전체 시간 제한 없음':'12–15문항 · 전체 40분 · 문항별 시간 제한 없음'):'11문항 · 유형별 준비 및 답변 타이머';
  ui.OrientationGuide.textContent=isPractice()?'문항마다 녹음을 다시 듣고, AI 피드백을 확인하거나 다시 답변할 수 있습니다.':exam==='opic'?'음성을 켜면 질문은 소리로만 나오고 최대 두 번 들을 수 있어요. 질문이 끝나면 5초 뒤 자동으로 녹음돼요. 1차 7문항 후 난이도를 다시 선택합니다.':'시험을 시작하면 안내 음성, 준비 시간, 답변 녹음이 순서대로 자동 진행됩니다. 음성을 켜면 8–10번 질문은 소리로만 나와요.';
  sample?.orientation();
  libraryRequest=fetchLibrary(session);prepareFocus();
  if(requestPlan){
   if(focusSelect)focusSelect.hidden=true;
   ui.OrientationMeta.textContent=requestPlan.a?'Try Again · '+requestPlan.r.tasks[requestPlan.i].task:
    requestPlan.task+' · 약 '+requestPlan.minutes+'분';
  }
 }
 // Consent lives on the prep screen beside the start button, never in a popup. A ticked box is
 // the stored consent; unticking withdraws it.
 let services=null,optedOut=[],agreeToChoices=()=>{};
 async function prepareConsent(){
  const token=session,valid=()=>current(token)&&phase==='orientation',off={enabled:false};
  agreeToChoices=()=>{};ui.BeginExam.textContent='시험 시작';ui.VoiceRow.hidden=ui.AutoRow.hidden=true;ui.AutoSaveRow.hidden=!!sample||!!mock||!isPractice();
  if(sample)return;
  const check=path=>api(path,null,'GET',startSignal()).catch(()=>off);
  const loading=services=Promise.all([check('studio/tts'),check('studio/speaking-feedback')]).then(([voice,ai])=>({voice:voice.enabled===true,ai:ai.enabled===true}));
  ui.AutoLabel.textContent=isPractice()?'답변을 텍스트로 자동 변환':mock?'시험 후 AI 리포트 받기':'시험 후 리포트 자동 만들기 및 저장';
  ui.AutoGuide.textContent=isPractice()?'답변 녹음을 OpenAI로 보내요.':mock?'녹음과 답변을 OpenAI와 Azure로 보내 비공식 예상 등급, 발음, 연습할 점을 알려 드려요.':'녹음과 답변을 OpenAI와 Azure로 보내 리포트를 만들고 My Progress에 저장해요. 언제든 삭제할 수 있어요.';
  const rows=[[ui.VoiceRow,ui.VoiceChoice,ui.VoiceInfo,'listening','voice'],[ui.AutoRow,ui.AutoTranscribe,ui.AutoInfo,isPractice()?'speaking':'speakingExam','ai']];
  for(const [,box,info,kind] of rows){
   const choice=studyNoticeChoice(kind);
   // On by default. Pressing the start button is the agreement, so nothing is stored or sent before it.
   box.checked=choice.agreed||!optedOut.includes(kind);info.textContent=choice.message;
   box.onchange=()=>{
    optedOut=optedOut.filter(k=>k!==kind);
    if(!box.checked){optedOut.push(kind);choice.set(false);}
    status();paintConsent();
   };
  }
  const paintConsent=()=>{ui.BeginExam.textContent=rows.some(([row,box])=>!row.hidden&&box.checked)?'동의하고 시작':'시험 시작';};
  agreeToChoices=()=>{for(const [row,box,,kind] of rows)if(!row.hidden&&box.checked)studyNoticeChoice(kind).set(true);};
  paintConsent();
  const ready=await loading;if(!valid()||services!==loading)return;
  for(const [row,,,,service] of rows)row.hidden=!ready[service];
  paintConsent();
 }
 // The sound check needs the same consent as the exam voice.
 async function prepareVoice(valid){
  if(sample||!(await services)?.voice||!valid())return false;
  if(!ui.VoiceChoice.checked){status('먼저 ‘문제를 음성으로 듣기’를 선택해 주세요.');ui.VoiceChoice.focus();return false;}
  return voiceApproved=true;
 }
 const voiceText=q=>{const text=q.listen||q.prompt;return q.repeat===2?text+'\n'+text:text;};
 function voiceAudio(text){
  const cache=voiceCache,profile=data.voiceProfiles[exam],key=profile.voice+'|'+text;
  if(!cache.has(key))cache.set(key,requestAzureAudio(text,profile.voice,'adult',profile.tone));
  return cache.get(key);
 }
 function prefetchNextVoice(){
  const guide=directions(index+1);
  if(!voiceApproved||!questions[index+1]||exam==='opic'&&index===OPIC_FIRST_SESSION-1&&!adjusted)return;
  // Only the next prompt, never personal survey answers or recorded audio.
  void voiceAudio(guide?guide[1]:voiceText(questions[index+1])).catch(()=>{});
 }
 async function beginExam(){
  if(!ownsSession()||phase!=='orientation'||ui.BeginExam.disabled)return;
  const token=session,valid=()=>current(token)&&phase==='orientation';
  if(!ui.LevelGroup.hidden&&!level){status('내 말하기 수준을 선택해 주세요.');ui.AssessmentOptions.querySelector('input').focus();return;}
  const offered=!ui.VoiceRow.hidden||!ui.AutoRow.hidden;
  const controls=[ui.BeginExam,ui.SampleListen,ui.SampleMic,ui.OrientationBack,...ui.Orientation.querySelectorAll('fieldset')];
  for(const control of controls)control.disabled=true;
  stopSpeech();
  // The learner can stop waiting for voice at any time and read the questions instead.
  let textOnly=false;
  const skipped=new Promise(resolve=>{skipVoice=()=>{textOnly=true;ui.TextStart.hidden=true;resolve();};});
  const orSkip=work=>Promise.race([work,skipped]);
  const waiting=(message,skippable=true)=>{status(message);ui.TextStart.hidden=!!sample||!skippable||textOnly;};
  try{
   if(!await checkMicrophone(valid)||!valid())return;
   const history=syncHistory();
   if(!sample){
    waiting('시험을 준비하고 있어요…');
    const ready=await orSkip(services);if(!valid())return;
    // The choices appeared after the button was pressed. Show them before anything is agreed.
    if(!offered&&!textOnly&&(ready?.voice||ready?.ai)){
     ui.ConsentGroup.scrollIntoView({block:'center'});
     status('자동 기능을 확인한 뒤 한 번 더 눌러 주세요.');return;
    }
    if(offered)agreeToChoices();
    voiceApproved=offered&&!textOnly&&!!ready?.voice&&ui.VoiceChoice.checked;
    autoTranscribe=offered&&!!ready?.ai&&ui.AutoTranscribe.checked;
   }
   if(!requestPlan?.a)writeLocal(prepKey(),{level,goal,autoSave:ui.AutoSave.checked,optedOut});
   autoSave=!sample&&isPractice()&&ui.AutoSave.checked;
   await orSkip(Promise.all([history,libraryRequest]));if(!valid())return;
   data.configure({...lastLibrary,edition:edition??lastLibrary.edition});
   shownKeys=new Set();trendSession=Date.now().toString(36)+'-'+Math.random().toString(36).slice(2);
   if(exam==='opic'){plan=data.opicPlan(answers,level,Math.random,data.recentKeys(readLocal(questionHistoryKey())));questions=[...data.opicFirst(plan),...data.opicSecond(plan)];adjusted=false;}
   else questions=tossQuestions();
   if(!data.validateMock(exam,questions,level)){status('문항 구성을 확인하지 못했습니다. 다시 시작해 주세요.');return}
   if(isPractice()&&exam==='opic'&&(requestPlan||focusSelect?.value)){
    questions=data.practicePool(plan,questions,data.recentKeys(readLocal(questionHistoryKey())));
   }
   if(isPractice()&&requestPlan){
    questions=planQuestions(requestPlan);adjusted=true;
   }else if(isPractice()&&focusSelect?.value){
    const focus=focusSelect.value;
    if(focus==='retry'){
     const rows=focusSelect.retries||[];
     questions=data.recall(rows.map(t=>t.id),rows[0]?.level||level);
    }else if(focus.startsWith('quick')){
     questions=data.quickPractice(questions,Number(focus.slice(5)),focusSelect.weakTypes);
    }else{
     questions=questions.filter(item=>focus==='weak'?focusSelect.weakTypes.includes(item.type):item.type===focus).slice(0,15);
    }
    adjusted=true;
   }
   if(!questions.length){status('문항이 변경되었거나 현재 출제할 수 없습니다. 연습을 종료하고 다른 문항을 선택하세요.');return;}
   index=0;listens=[];directed=new Set();suspendInlineStudy();
   if(voiceApproved){
    waiting('첫 질문을 준비하고 있어요…');
    // The question screen keeps waiting for the same audio and has its own text fallback.
    try{await orSkip(Promise.race([voiceAudio(directions(0)?.[1]||voiceText(questions[0])),new Promise(resolve=>setTimeout(resolve,START_WAIT))]));}catch{}
    if(!valid())return;
   }
   if(textOnly)voiceApproved=false;
   if(!sample&&exam==='opic'&&!isPractice()){deadline=performance.now()+OPIC_TOTAL*1000;startOverallTimer();}
   renderQuestion();
  }catch{if(valid())status('문항을 준비하지 못했습니다. 다시 시도해 주세요.');}
  finally{
   for(const control of controls)control.disabled=false;
   if(current(token)){ui.TextStart.hidden=true;skipVoice=null;}
  }
 }
 function renderAdjustment(){
  show('adjustment');status();ui.AdjustmentTime.hidden=isPractice();ui.AdjustmentTime.textContent=data.clock(remaining());
  for(const button of panel.querySelectorAll('[data-speaking-adjustment]'))button.disabled=level+Number(button.dataset.speakingAdjustment)<1||level+Number(button.dataset.speakingAdjustment)>6;
 }
 function adjustDifficulty(value){
  if(!ownsSession()||phase!=='adjustment'||expired)return;
  const next=[...questions.slice(0,OPIC_FIRST_SESSION),...data.opicSecond(plan,value)];if(!data.validateMock(exam,next,level+value)){status('문항 구성을 확인하지 못했습니다. 다시 선택해 주세요.');return}questions=next;level=Math.max(1,Math.min(6,level+value));adjusted=true;renderQuestion();
 }
 function remaining(){return isPractice()?OPIC_TOTAL:Math.max(0,Math.ceil((deadline-performance.now())/1000));}
 function startOverallTimer(){
  clearOverallTimer();overallTimer=setInterval(()=>{
   if(!ownsSession()){cleanup();return;}
   ui.Countdown.textContent=data.clock(remaining());ui.AdjustmentTime.textContent=data.clock(remaining());
   if(!remaining()){
    expired=true;clearOverallTimer();
    if(phase==='recording'){finishRecording();return;}
    if(phase==='finishing')return;
    ++session;releaseCapture();review();
   }
  },200);
 }
 function renderInformation(question){
  ui.Information.hidden=!question.information;ui.Information.replaceChildren();if(!question.information)return;
  const info=question.informationSet;
  const title=make('h3','',info?.title||'Staff development day'),table=make('table'),head=make('thead'),headers=make('tr');
  for(const label of ['Time','Session','Location'])headers.append(make('th','',label));
  head.append(headers);const body=make('tbody');
  for(const row of info?.rows||data.information){const tr=make('tr');for(const value of row)tr.append(make('td','',value));body.append(tr);}
  table.append(head,body);ui.Information.append(title,table);
 }
 function renderTimeLimits(q){
  ui.TimeLimits.hidden=exam!=='toss';
  if(ui.TimeLimits.hidden)return;
  ui.ReadingLimitRow.hidden=!q.reading;
  ui.ReadingLimit.textContent=q.reading?q.reading+'초':'';
  ui.PrepLimit.textContent=q.prep+'초';ui.AnswerLimit.textContent=q.answer+'초';
 }
 function renderPicture(q){
  const picture=data.pictureDetails(q);
  ui.Picture.hidden=!picture;
  ui.Picture.onload=ui.Picture.onerror=null;
  if(picture){
   const token=session;
   const ready=()=>!sample&&current(token)&&question()===q&&phase==='ready';
   ui.Picture.onload=()=>{
    if(!ready())return;
    rememberQuestion(q);ui.Advance.disabled=false;status();
    if(!isPractice())beginTossQuestion();
   };
   ui.Picture.onerror=()=>{
    if(!ready())return;
    phase='error';status('사진을 불러오지 못했습니다. 다시 시도하거나 건너뛰세요.');
    ui.Skip.hidden=false;ui.Advance.hidden=false;ui.Advance.disabled=false;ui.Advance.textContent='사진 다시 받기';
    ui.Advance.onclick=()=>{if(current(token)&&question()===q){ui.Advance.onclick=advanceDefault;renderQuestion();}};
   };
   ui.Picture.src=picture.src;
  }else ui.Picture.removeAttribute('src');
 }
 // Reporting a question stays out of the way behind ⋯. The timed exam offers it after the exam only.
 function questionMenu(q){
  const menu=make('details','speaking-more'),content=make('div','speaking-more-menu'),reason=make('select'),send=button('신고하기','secondary'),note=make('span');
  menu.append(studioMoreControl(make('summary'),'문항 메뉴'),content);
  reason.setAttribute('aria-label','신고 이유');note.setAttribute('role','status');
  for(const [key,label] of Object.entries({wording:'어색한 표현',facts:'잘못된 정보',duplicate:'비슷한 문항',image:'사진 오류',level:'난이도'}))reason.add(new Option(label,key));
  const token=session;
  send.onclick=async()=>{
   if(!current(token)||!menu.isConnected)return;
   send.disabled=true;
   try{await api('studio/speaking-report',{account:owner,id:q.itemId,reason:reason.value});note.textContent=sample?'샘플 신고 완료 · 실제로 전송되지 않았어요.':'접수 완료';reason.disabled=true;}
   catch{send.disabled=false;note.textContent='신고를 접수하지 못했습니다.';}
  };
  content.append(make('strong','','문항 오류 신고'),reason,send,note);
  return menu;
 }
 // The native menu does not close by itself.
 document.addEventListener('pointerdown',event=>{
  for(const menu of panel.querySelectorAll('.speaking-more[open]'))if(!menu.contains(event.target)&&!event.target.closest?.('[popover]'))menu.open=false;
 });
 panel.addEventListener('keydown',event=>{
  const menu=event.key==='Escape'&&event.target.closest?.('.speaking-more[open]');
  if(menu){menu.open=false;menu.querySelector('summary').focus();}
 });
 function appendPictureReview(item,q){
  item.append(make('div','board-actions speaking-review-actions'));
  const picture=data.pictureDetails(q);if(!picture)return;
  const photo=make('img','speaking-picture');photo.src=picture.src;photo.alt='사진 묘사 연습 이미지';photo.loading='lazy';
  const example=make('p','speaking-picture-example',picture.example);example.lang='en';example.hidden=true;
  const toggle=studioFoldControl(button('',''),false,'예시 답변');
  toggle.onclick=()=>{example.hidden=!example.hidden;studioFoldControl(toggle,!example.hidden,'예시 답변')};
  item.append(photo,toggle,example);
 }
 function questionNotebook(q,i,valid){
  return window.speakingNotebook?.({exam,mode,attempt:trendSession},i,q.prompt,valid);
 }
 // Practice has an untimed question screen. Remove note actions before the
 // timer/microphone starts and never mount them during a full simulation.
 function practiceNotes(){
  questionNotes.replaceChildren();
  if(!isPractice())return;
  const q=question(),token=session;
  const notes=questionNotebook(q,index,()=>current(token)&&question()===q&&['ready','error'].includes(phase));
  if(notes)questionNotes.append(notes.selection([ui.Prompt,ui.Information]),notes.actions());
 }
 function reviewNotes(item,q,i,valid,transcript){
  const notes=questionNotebook(q,i,valid);
  if(!notes)return;
  const prompt=item.querySelector('.speaking-review-prompt');
  const roots=[prompt,transcript,item.querySelector('.speaking-picture-example')].filter(Boolean);
  item.querySelector('.speaking-review-actions').prepend(notes.selection(roots),notes.actions(()=>{
   const before=transcript?.value.trim()||'',result=results[i];
   const ai=result?.suggestionTranscript===before?result.suggestion:null;
   return {before,after:ai?.corrected_answer,reason:ai?.diagnostics.map(p=>p.note).join('\n')};
  }));
  return notes;
 }
 // As in the real tests, OPIc questions and TOEIC 8–10 are heard, not read. Practice adds a
 // button for the text. Without voice, or when the sound fails, the text is always shown.
 const heardOnly=q=>!sample&&speechAvailable()&&(exam==='opic'||!!q.information);
 const showPrompt=visible=>{ui.Prompt.hidden=!visible;ui.ShowText.hidden=visible||!isPractice();};
 const directions=at=>exam==='toss'&&!isPractice()&&!sample&&!directed.has(at)?data.tossDirections[at]:null;
 function renderDirections([title,text]){
  const at=index;
  ui.QuestionMore.replaceChildren();questionNotes.replaceChildren();
  show('question');clearTimer();phase='directions';status();
  ui.QuestionType.textContent=title;ui.QuestionNumber.textContent='Directions';
  ui.Progress.max=questions.length;ui.Progress.value=index;
  ui.Prompt.textContent=text;showPrompt(true);
  ui.TimeLimits.hidden=ui.Picture.hidden=ui.Information.hidden=true;
  ui.Listen.hidden=ui.Advance.hidden=ui.Skip.hidden=true;
  ui.Phase.textContent='시험 안내';ui.Countdown.textContent='—';
  const begin=()=>{directed.add(at);renderQuestion();};
  // Without sound, leave enough time to read the directions.
  const read=()=>{phase='directions';countdown(Math.ceil(text.split(/\s+/).length/2.5),begin);};
  if(!speechAvailable()){read();return;}
  void voiceAudio(voiceText(question())).catch(()=>{});
  speak(text,ui.Listen,failed=>{if(failed)read();else begin();});
 }
 function renderQuestion(){
  const q=question();if(!q||expired){review();return;}
  const guide=directions(index);if(guide){renderDirections(guide);return;}
  ui.QuestionMore.replaceChildren(...(isPractice()?[questionMenu(q)]:[]));
  if(!q.picture)rememberQuestion(q);show('question');phase='ready';status();ui.QuestionNumber.textContent=(index+1)+' / '+questions.length;ui.QuestionType.textContent=exam==='opic'&&!(isPractice()&&adjusted)?(index<OPIC_FIRST_SESSION?'1st Session':'2nd Session'):q.type;
  ui.Progress.max=questions.length;ui.Progress.value=index;ui.Prompt.textContent=q.prompt;showPrompt(!heardOnly(q));ui.InterviewNote.textContent='질문을 듣고 답변하세요.';renderPicture(q);renderTimeLimits(q);
  renderInformation(q);ui.Phase.textContent=exam==='opic'?(isPractice()?'문항 연습':'전체 남은 시간 · 문제 듣기'):'문항 준비';ui.Countdown.textContent=exam==='opic'&&isPractice()?'—':data.clock(exam==='opic'?remaining():q.reading||q.prep);
  ui.Listen.hidden=exam==='toss'&&!isPractice();ui.Listen.textContent=isPractice()?'문제 듣기':'문제 듣기 ('+(listens[index]||0)+'/2)';ui.Listen.disabled=!speechAvailable()||!isPractice()&&(listens[index]||0)>=2;
  ui.Advance.hidden=exam==='toss'&&!isPractice();ui.Advance.disabled=false;ui.Advance.textContent=exam==='toss'?'준비 시작':'답변 시작';ui.Skip.hidden=exam==='toss'&&!isPractice();ui.Skip.disabled=false;
  if(sample){
   const token=session;
   phase='sample';
   sample.question(q,isPractice(),firstTakes[index],(text,finish)=>{
    if(!current(token)||phase!=='sample'||question()!==q)return;
    if(text)results[index]={transcript:text,transcriptReady:true};
    if(finish)review();
    else if(text&&isPractice())showPracticeFeedback();
    else advanceQuestion();
   });
   return;
  }
  ui.Advance.onclick=advanceDefault;practiceNotes();
  if(q.picture){ui.Advance.disabled=true;status('사진 준비 중…');return;}
  if(isPractice()&&exam==='opic'&&speechAvailable())speak(voiceText(q),ui.Listen);
  if(!isPractice()){if(exam==='toss')beginTossQuestion();else if(!(listens[index]||0)&&speechAvailable())listenOpic();else if(!speechAvailable())status('시험 음성을 사용할 수 없어 화면의 문제를 표시합니다.');}
 }
 function countdown(seconds,done){
  clearTimer();const until=performance.now()+seconds*1000,token=session;
  const tick=()=>{if(!current(token)){cleanup();return;}const left=Math.max(0,(until-performance.now())/1000);ui.Countdown.textContent=data.clock(left);if(left===0){clearTimer();done();}};
  timer=setInterval(tick,100);tick();
 }
 function beginPreparation(){const q=question();phase='prepare';void beep();ui.Skip.hidden=true;ui.Phase.textContent='준비 시간';ui.Advance.hidden=!isPractice();ui.Advance.disabled=false;ui.Advance.textContent='답변 시작';countdown(q.prep,record);}
 function playTossPrompt(){
  const q=question();clearTimer();phase='listening';ui.Skip.hidden=true;if(!heardOnly(q))showPrompt(true);ui.Phase.textContent='문제 듣기';ui.Countdown.textContent=data.clock(q.prep);ui.Advance.disabled=true;ui.Listen.hidden=true;
  speak(voiceText(q),ui.Listen,()=>beginPreparation());
 }
 function beginTossQuestion(){
  questionNotes.replaceChildren();
  const q=question();
  if(q.reading){phase='reading';ui.Skip.hidden=true;if(!isPractice())showPrompt(false);ui.Phase.textContent='자료 읽기';ui.Advance.textContent='준비 시작';countdown(q.reading,playTossPrompt);}else playTossPrompt();
 }
 function listenOpic(){
  if(phase!=='ready'||!speechAvailable()||(listens[index]||0)>=2)return;
  clearTimer();listens[index]=(listens[index]||0)+1;phase='listening';ui.InterviewNote.textContent='질문을 듣고 답변하세요.';ui.Listen.disabled=true;ui.Advance.disabled=true;ui.Skip.disabled=true;
  speak(question().prompt,ui.Listen,failed=>{phase='ready';ui.Listen.textContent='문제 듣기 ('+listens[index]+'/2)';ui.Listen.disabled=listens[index]>=2;ui.Advance.disabled=false;ui.Skip.disabled=false;if(!failed&&ui.Prompt.hidden)replyCountdown();});
 }
 // As in the real OPIc, the answer starts by itself unless the question is played again.
 // When the sound fails, the text appears and the answer starts with the button.
 function replyCountdown(){
  const token=session,until=performance.now()+(listens[index]<2?REPLAY_WAIT:1000);
  const tick=()=>{
   if(!current(token)||phase!=='ready'||expired){clearInterval(replyTimer);replyTimer=null;return;}
   if(document.hidden)return;
   const left=Math.ceil((until-performance.now())/1000);
   ui.InterviewNote.textContent=Math.max(1,left)+'초 뒤 녹음이 시작돼요.'+(listens[index]<2?' 다시 들으려면 문제 듣기를 누르세요.':'');
   if(left<=0){clearInterval(replyTimer);replyTimer=null;void record();}
  };
  clearInterval(replyTimer);replyTimer=setInterval(tick,200);tick();
 }
 function next(blob=null,elapsed=0){
  if(blob?.size)results[index]={blob,url:URL.createObjectURL(blob),elapsed};
  releaseCapture();
  if(isPractice()&&blob?.size){showPracticeFeedback();return;}
  advanceQuestion();
 }
 function advanceQuestion(){
  index++;
  if(exam==='opic'&&index===OPIC_FIRST_SESSION&&!adjusted&&!expired){renderAdjustment();return;}
  renderQuestion();
 }
 function captureFailed(message){releaseCapture();if(expired){review();return;}phase='error';practiceNotes();ui.Phase.textContent='녹음 대기';ui.Advance.hidden=false;ui.Advance.disabled=false;ui.Advance.textContent='녹음 다시 시도';ui.Skip.hidden=false;ui.Skip.disabled=false;status(message);}
 async function record(){
  questionNotes.replaceChildren();
  if(sample)return;
  clearTimer();stopSpeech();const q=question(),token=session;
  const limit=exam==='opic'?remaining():q.answer;
  if(limit<=0){expired=true;review();return;}
  phase='permission';ui.Phase.textContent='마이크 준비 중';ui.Listen.hidden=true;ui.Advance.hidden=exam==='toss'&&!isPractice();ui.Advance.disabled=true;ui.Skip.hidden=true;ui.Skip.disabled=true;
  if(exam==='toss')ui.Countdown.textContent=data.clock(limit);
  // The recording and its timer start after the beep, so the beep is not part of the answer.
  if(exam==='toss'||!isPractice()){await beep();if(!current(token)||phase!=='permission')return;}
  recorder=createStudyRecorder(ui.RecordTime,{durationMs:limit*1000,clockSeconds:exam==='opic'?0:limit,onStream:watchLevel,openStream:openMic,closeStream:restMic,onError:()=>{if(current(token))captureFailed('녹음을 사용할 수 없습니다. 다시 시도해 주세요.');}});
  try{
   const started=await recorder.start(()=>current(token)&&phase==='permission'&&!document.hidden&&!expired,()=>{},(blob,elapsed)=>{
    if(current(token)&&['recording','finishing'].includes(phase))next(blob,elapsed);
   });
   if(!current(token)||expired)return;
   if(!started){captureFailed('마이크를 시작할 수 없습니다.');return;}
   phase='recording';status();ui.InterviewNote.textContent='듣고 있어요. 답변이 끝나면 '+(isPractice()?'녹음 완료를':'다음을')+' 누르세요.';ui.RecordBar.hidden=false;ui.Question.dataset.recording='true';ui.Phase.textContent=exam==='opic'&&!isPractice()?'전체 남은 시간 · 답변 중':'답변 중';ui.Advance.textContent=exam==='opic'&&!isPractice()?'다음':'녹음 완료';ui.Advance.disabled=exam==='toss'&&!isPractice();
   if(exam==='toss')countdown(limit,finishRecording);prefetchNextVoice();
  }catch{if(current(token))captureFailed('마이크 권한 또는 브라우저의 녹음 지원을 확인해 주세요.');}
 }
 function finishRecording(){if(phase!=='recording')return;phase='finishing';stopMeter();ui.RecordBar.hidden=true;ui.Question.removeAttribute('data-recording');clearTimer();ui.Advance.disabled=true;ui.Phase.textContent='녹음 마무리 중';recorder?.stop();}
 const speechAvailable=()=>voiceApproved===true;
 // Phones allow sound only from a tap, and a question often arrives seconds later.
 // One player is started by the tap and reused for every question.
 let player=null,slowTimer=null;
 const SILENCE='data:audio/wav;base64,UklGRiYAAABXQVZFZm10IBAAAAABAAEAQB8AAIA+AAACABAAZGF0YQIAAAAAAA==';
 let beepSound='';
 function beep(){
  if(!player||sample)return Promise.resolve();
  stopSpeech();
  return new Promise(resolve=>{
   const sound=speech=player;
   const done=()=>{clearTimeout(limit);sound.onended=sound.onerror=null;resolve();};
   // A blocked or missing sound must never hold up the answer.
   const limit=setTimeout(done,900);
   try{
    if(!beepSound){
     const samples=new Float32Array(4800);
     for(let i=0;i<samples.length;i++)samples[i]=.5*Math.sin(2*Math.PI*880*i/16000)*Math.min(1,i/160,(samples.length-i)/480);
     beepSound='data:audio/wav;base64,'+studyWavBase64({getChannelData:()=>samples});
    }
    sound.onended=sound.onerror=done;sound.volume=1;sound.src=beepSound;
    Promise.resolve(sound.play()).catch(done);
   }catch{done();}
  });
 }
 function unlockSound(){
  if(player||sample)return;
  player=new Audio(SILENCE);
  try{Promise.resolve(player.play()).catch(()=>{});}catch{}
 }
 function speak(text,button,done){
  if(!active())return;
  stopSpeech();const token=session,run=speechRun,phaseAtStart=phase;
  speechButton=button;speechLabel=button.textContent;
  const valid=()=>current(token)&&run===speechRun&&phase===phaseAtStart;
  const finish=(failed=false)=>{
   if(!valid())return;
   stopSpeech();
   if(failed){if(['listening','ready'].includes(phase))showPrompt(true);status('시험 음성을 사용할 수 없어 화면의 문제를 표시합니다.');}
   if(done)done(failed);
  };
  if(!speechAvailable()){finish(true);return;}
  suspendInlineStudy();button.textContent='음성 준비 중…';
  // Never leave a question silent and unreadable. Late audio is kept for the listen button.
  slowTimer=setTimeout(()=>finish(true),SOUND_WAIT);
  speechTimeout=setTimeout(()=>finish(true),Math.max(45000,Math.ceil(text.split(/\s+/).length/1.6)*1000+35000));
  void (async()=>{
   try{
    const blob=await voiceAudio(text);if(!valid())return;
    speechUrl=URL.createObjectURL(blob);speech=player||new Audio();speech.src=speechUrl;speech.preload='auto';
    speech.onended=()=>finish();speech.onerror=()=>finish(true);button.textContent='듣는 중…';
    await speech.play();
    if(valid()){clearTimeout(slowTimer);ui.Question.dataset.speaking='true';}
   }catch{finish(true);}
  })();
 }
 function goalLabel(){return !goal?'정하지 않음':exam==='opic'?goal:goal+'점';}
 function pronunciationAvailable(){
  if(!pronunciationCapability)pronunciationCapability=api('studio/pronunciation').then(r=>r.enabled===true).catch(()=>false);
  return pronunciationCapability;
 }
 function addAnalysis(item,q,i,result,token,enabled,{screen='review',locked=()=>false,changed=()=>{}}={}){
  const audio=make('audio');audio.controls=true;audio.preload='metadata';audio.src=result.url;audio.setAttribute('aria-label',(i+1)+'번 답변 녹음');audio.onplay=event=>{
   reviewTools.stop();
   for(const other of panel.querySelectorAll('audio'))if(other!==event.currentTarget)other.pause();
  };
  const actions=make('div','board-actions speaking-actions'),transcribe=button('텍스트 변환','secondary'),suggest=button('AI 다듬기','primary'),transcriptLabel=make('label','','My answer');
  const transcript=make('textarea');transcript.rows=4;transcript.maxLength=12000;transcript.value=result.transcript||'';transcript.placeholder='음성을 변환하거나 본인의 답변을 입력하세요.';transcript.id='speaking-answer-'+screen+'-'+i;
  transcriptLabel.htmlFor=transcript.id;
  const feedback=make('div','speaking-ai-feedback'),message=make('p','tiny');message.setAttribute('role','status');let busy=false;
  const pronunciation=isPractice()?button('발음 피드백',data.readAloud(q)?'primary':'secondary'):null,pronunciationFeedback=make('div','speaking-pronunciation-feedback'),pronunciationMessage=make('p','tiny');
  pronunciationMessage.setAttribute('role','status');let pronunciationEnabled=false;
  const still=()=>current(token)&&phase===screen&&item.isConnected;
  const readPrompt=data.readAloud(q);
  const notes=reviewNotes(item,q,i,still,transcript);
  const complete=()=>readPrompt||result.suggestion&&result.suggestionTranscript===transcript.value.trim();
  const prompt=item.querySelector('.speaking-review-prompt');
  // A read passage is checked by sound only: no transcription and no AI edits.
  transcriptLabel.hidden=transcript.hidden=readPrompt;
  const practiceText=()=>readPrompt?q.prompt:transcript.value.trim();
  const closePractice=()=>reviewTools.stop(item);
  item.addEventListener('toggle',event=>{if(event.target===item&&!item.open)closePractice()});
  function renderFeedback(){
   reviewTools.stop(feedback);feedback.replaceChildren();if(readPrompt||!complete())return;
   const response=result.suggestion;
   feedback.append(make('h4','','After Edit'),make('p','speaking-model-answer speaking-corrected-answer',response.corrected_answer),
    make('h4','','AI 추천 답변'+(goal?' · '+goalLabel():'')),make('p','speaking-model-answer speaking-suggested-answer',response.suggested_answer));
   const guidance=studioLearningPoint('Learning Points');
   const list=make('ul');
   for(const point of response.diagnostics){
    const li=make('li');if(point.before&&point.after)li.append(make('span','speaking-evidence',point.before+' → '+point.after));
    li.append(studioFeedbackNote(point.note,'',{learning:true}));list.append(li);
    if(notes&&point.before&&point.after){
     li.append(notes.selection([li.querySelector('.speaking-evidence')]),notes.actions(()=>({
      before:point.before,after:point.after,reason:point.note,word:point.after.length<=200?point.after:''
     })));
    }
   }
   if(list.children.length){guidance.append(list);feedback.append(guidance)}
   for(const answer of feedback.querySelectorAll('.speaking-model-answer')){
    reviewTools.mount(answer.previousElementSibling,answer,{origin:notes?.origin});
   }
   readingSize?.refresh();
  }
  const needsAuto=()=>!readPrompt&&autoTranscribe&&!result.transcriptReady&&!result.transcribeAttempted&&!result.autoSkipped;
  const paint=()=>{
   const blocked=busy||locked();
   transcribe.hidden=readPrompt||!!result.transcriptReady||busy||needsAuto();suggest.hidden=readPrompt;
   transcribe.disabled=blocked||!enabled();
   transcribe.textContent=result.parts?.length?'텍스트 변환 계속':result.transcribeAttempted||result.autoSkipped?'텍스트 변환 다시 시도':'텍스트 변환';
   suggest.disabled=blocked||!enabled()||!transcript.value.trim()||!result.transcriptReady||!!complete();
   if(pronunciation)pronunciation.disabled=blocked||!pronunciationEnabled||!!result.pronunciation;
   mainPractice.hidden=!practiceText();
   for(const tools of item.querySelectorAll('.speaking-passage'))tools.setDisabled(blocked);
   transcript.disabled=blocked;changed();
  };
  transcript.oninput=()=>{
   closePractice();
   result.transcript=transcript.value;result.transcriptReady=!!transcript.value.trim();
   // Editing a partial transcript explicitly replaces it with a student-provided answer.
   if(!result.transcriptReady)result.parts=[];
   if(result.parts?.length&&!complete())message.textContent=result.transcriptReady?'수정한 답변으로 분석합니다.':'음성을 다시 변환하거나 답변을 입력하세요.';
   renderFeedback();persistTrend();paint();
  };
  async function transcribeAnswer(){
   const parts=result.parts??=[];result.transcribeAttempted=true;result.transcriptReady=false;renderFeedback();
   message.textContent='음성을 텍스트로 변환 중…';
   for await(const chunk of speakingRecordingWavs(result.blob,still)){
    if(!still())return false;
    if(chunk.part<=parts.length)continue; // Already received: do not send again.
    message.textContent='음성을 텍스트로 변환 중… '+chunk.part+'/'+chunk.total;
    let response;
    try{response=await api('studio/speaking-feedback',{action:'transcribe',consent:true,audio:chunk.audio});}
    catch(error){
     // A pause of two minutes inside a long answer is not a failed answer.
     if(error.httpStatus!==422||chunk.total<2||!still())throw error;
     parts.push('');continue;
    }
    if(!still())return false;
    if(typeof response.transcript!=='string'||!response.transcript.trim())throw Error('변환된 음성이 없습니다. 답변을 직접 입력해 주세요.');
    parts.push(response.transcript);result.transcript=transcript.value=parts.filter(Boolean).join(' ').slice(0,12000);
   }
   if(!still())return false;
   if(!parts.length||!transcript.value.trim())throw Error('변환된 음성이 없습니다. 답변을 직접 입력해 주세요.');
   result.transcriptReady=true;message.textContent='변환된 답변을 확인하고 필요한 부분을 수정하세요.';return true;
  }
  async function suggestAnswer(){
   const submitted=transcript.value.trim();
   message.textContent=(goal?'목표에 맞춰 ':'')+'답변 분석 중…';
   const response=await api('studio/speaking-feedback',{action:'suggest',consent:true,exam,goal,question:q.prompt,task:q.type,context:data.taskContext(q),transcript:submitted,answer_seconds:exam==='opic'?OPIC_SUGGESTED_SECONDS:q.answer});
   if(!still())return false;
   if(typeof response.corrected_answer!=='string'||typeof response.suggested_answer!=='string'||!Array.isArray(response.diagnostics))throw Error('답변 분석 결과를 확인할 수 없습니다.');
   result.suggestion=response;result.suggestionTranscript=submitted;result.transcriptReady=true;renderFeedback();persistTrend();message.textContent='';return true;
  }
  async function run(action,approved=false){
   if(!still()||busy||!enabled()||locked()&&!approved)return false;
   if(readPrompt||action==='transcribe'&&result.transcriptReady||action==='suggest'&&complete())return true;
   if(action==='suggest'&&(!result.transcriptReady||!transcript.value.trim()))return false;
   closePractice();busy=true;paint();
   try{
    if((!approved&&!await requestStudyNotice('speaking',{preferRemember:true,current:still}))||!still())return false;
    return action==='transcribe'?await transcribeAnswer():await suggestAnswer();
   }catch(error){result.silent=action==='transcribe'&&error.httpStatus===422;if(still())message.textContent=(error.message||'분석을 완료하지 못했습니다. 다시 시도해 주세요.')+(action==='transcribe'&&result.parts?.length?' · 완료된 음성 구간은 다시 전송하지 않습니다.':'');return false;}
   finally{busy=false;if(still())paint();}
  }
  function renderPronunciation(){
   if(!result.pronunciation)return;
   renderPronunciationFeedback(pronunciationFeedback,result.pronunciation);
   const context=data.readAloud(q)?'낭독 원문 기준 · 전체 지문은 평가하지 않습니다.':'자유 답변 기준 · 인식된 구간의 발음과 유창성을 평가합니다.';
   pronunciationFeedback.append(make('p','tiny','녹음 앞부분 최대 30초 · '+context+' 공식 시험 등급이 아닙니다.'));
  }
  async function assessPronunciation(){
   if(!still()||busy||locked()||!pronunciationEnabled||result.pronunciation)return;
   busy=true;paint();
   try{
    if(!await requestStudyNotice(data.readAloud(q)?'shadowing':'speakingPronunciation',{preferRemember:true,current:still})||!still())return;
    pronunciationMessage.textContent='발음 분석 중…';
    const audio=await speakingPronunciationWav(result.blob);
    if(!still())return;
    const response=await api('studio/pronunciation',data.pronunciationRequest(q,audio));
    if(!still())return;
    if(typeof response.metrics?.accuracy!=='number'||!Number.isFinite(response.metrics.accuracy)||!Array.isArray(response.tips))throw Error('발음 평가 결과를 확인할 수 없습니다.');
    result.pronunciation=response;renderPronunciation();pronunciationMessage.textContent='';
   }catch(error){if(still())pronunciationMessage.textContent=error.message||'발음 평가를 완료하지 못했습니다.';}
   finally{busy=false;if(still())paint();}
  }
  transcribe.onclick=()=>void run('transcribe');suggest.onclick=()=>void run('suggest');
  actions.classList.add('speaking-answer-actions');
  actions.append(transcribe,suggest);
  const first=firstTakes[i];
  if(first&&screen==='practicereview'){
   const before=make('div'),after=make('div'),grid=make('div','sk-pair'),original=make('audio');
   original.controls=true;original.preload='none';original.src=first.url;original.setAttribute('aria-label','Before');
   original.onplay=audio.onplay;audio.setAttribute('aria-label','After');
   before.append(make('h5','','Before'),original,make('p','',first.transcript||''),make('p','tiny',spokenMetrics(first)));
   after.append(make('h5','','After'),audio,transcriptLabel,transcript);grid.append(before,after);item.append(grid);
  }else item.append(audio,transcriptLabel,transcript);
  const mainPractice=reviewTools.mount(transcriptLabel,readPrompt&&prompt?prompt:transcript,{
   title:q.type,save:false,text:practiceText,selectionRoots:()=>[transcript,prompt]
  });
  mainPractice.classList.add('speaking-answer-practice');
  // Keep the controls full width below the before/after comparison.
  item.append(mainPractice,actions,message,feedback);
  if(pronunciation){
   actions.append(pronunciation);item.append(pronunciationMessage,pronunciationFeedback);
   pronunciation.title=data.readAloud(q)?'낭독 원문 기준 발음 평가 · 최대 30초':'자유 답변 발음 평가 · 최대 30초';pronunciation.onclick=()=>void assessPronunciation();
   renderPronunciation();
   pronunciationAvailable().then(available=>{if(!still())return;pronunciationEnabled=available;if(!available&&!result.pronunciation)pronunciationMessage.textContent='발음 평가 서비스가 아직 활성화되지 않았습니다.';paint();});
  }
  renderFeedback();paint();
  function skipAuto(){
   if(needsAuto()){result.autoSkipped=true;message.textContent='자동 변환이 중단되었습니다. 필요하면 다시 시도하세요.';paint();}
  }
  return {paint,run,needsAuto,skipAuto,get busy(){return busy},get complete(){return !!complete()},reading:readPrompt,get silent(){return !!result.silent},get transcriptReady(){return readPrompt||!!result.transcriptReady},
   get diagnostics(){return !readPrompt&&complete()?result.suggestion.diagnostics:[]}};
 }
 function checkAI(statusElement,valid,update){
  statusElement.textContent='AI 이용 가능 여부 확인 중…';
  api('studio/speaking-feedback').then(response=>{
   if(!valid())return;const enabled=response.enabled===true;
   statusElement.textContent=enabled?'':'AI 분석 서비스가 아직 활성화되지 않았습니다.';update(enabled);
  }).catch(()=>{if(valid()){statusElement.textContent='AI 서비스 연결을 확인할 수 없습니다.';update(false);}});
 }
 function showPracticeFeedback(){
  show('practicereview');status();ui.PracticeContent.replaceChildren();
  const q=question(),token=session,result=results[index],item=make('div','speaking-review-item');
  ui.PracticeTitle.textContent=(index+1)+'번 · '+q.type;
  ui.PracticeMore.replaceChildren('연습 모드',questionMenu(q));
  ui.PracticeNext.textContent=index===questions.length-1?'전체 결과 보기':'다음 문항';
  item.append(make('p','speaking-review-prompt',q.prompt),make('p','tiny',q.hint));appendPictureReview(item,q);ui.PracticeContent.append(item);readingSize?.refresh();
  if(sample){
   ui.PracticeAIStatus.textContent='';ui.Retry.disabled=ui.PracticeNext.disabled=false;
   sample.feedback(item,q,result,firstTakes[index]);return;
  }
  let enabled=false,controller=null,checked=false;
  const valid=()=>current(token)&&phase==='practicereview'&&item.isConnected;
  const update=()=>{ui.Retry.disabled=ui.PracticeNext.disabled=!!controller?.busy||autoTranscribe&&!checked;};
  controller=addAnalysis(item,q,index,result,token,()=>enabled,{screen:'practicereview',changed:update});
  if(controller.reading){checked=true;ui.PracticeAIStatus.textContent='';}
  else checkAI(ui.PracticeAIStatus,valid,value=>{
   enabled=value;checked=true;
   if(!enabled)controller.skipAuto();
   controller.paint();
   if(enabled&&controller.needsAuto())void controller.run('transcribe',true);
  });update();
 }
 // Audio stays in memory. Count interior quiet stretches only, excluding lead-in and trailing silence.
 async function pauseCounts(items,valid){
  const metrics={pauses:0,audioSamples:0};
  if(!window.AudioContext)return metrics;
  let ctx;
  try{
   ctx=new AudioContext({sampleRate:16000});
   for(const r of items){
    if(!valid())break;
    if(!r?.blob)continue;
    try{
     const decoded=await ctx.decodeAudioData(await r.blob.arrayBuffer());
     const signal=decoded.getChannelData(0),frame=Math.round(decoded.sampleRate/10);
     let voiced=false,quiet=0;
     for(let start=0;start+frame<=signal.length;start+=frame){
      let energy=0;
      for(let j=start;j<start+frame;j++)energy+=signal[j]*signal[j];
      if(energy/frame<0.0001){quiet++;continue;}
      if(voiced&&quiet>=20)metrics.pauses++;
      quiet=0;voiced=true;
     }
     if(voiced)metrics.audioSamples++;
    }catch{ /* Unsupported recording format. Omit this sample. */ }
   }
  }catch{}finally{if(ctx)await ctx.close().catch(()=>{});}
  return metrics;
 }
 function grammarTags(points){
  const notes=points.filter(p=>p.category==='grammar').map(p=>p.note).join(' ');
  const matches={article:/관사|articles?/i,tense:/시제|과거형|현재형|tense/i,agreement:/주어.{0,10}일치|agreement/i,preposition:/전치사|preposition/i,plural:/복수|단수|plural/i};
  return Object.keys(matches).filter(k=>matches[k].test(notes));
 }
 function reportData(band){
  const words=[];let time=0,seconds=0,samples=0;
  const tasks=questions.map((q,i)=>{
   const r=results[i],text=r?.transcript?.trim()||'',duration=(r?.elapsed||0)/1000;
   seconds+=duration;
   if(text&&duration>=1&&q.type!=='Read aloud'){
    words.push(...(text.toLowerCase().match(/[a-z]+(?:'[a-z]+)?/g)||[]));
    time+=duration;samples++;
   }
   const assessed=!!r?.suggestion&&r.suggestionTranscript===text;
   return {id:q.itemId,accuracy:Number.isFinite(r?.pronunciation?.metrics?.accuracy)?Math.round(r.pronunciation.metrics.accuracy):null,level:exam==='opic'?Number(level):0,grammar:assessed?grammarTags(r.suggestion.diagnostics):[],task:q.type,recorded:!!r,assessed,issues:assessed?[...new Set(r.suggestion.diagnostics.map(d=>d.category))]:[]};
  });
  return {action:'save',account:owner,attempt:trendSession,exam,mode,goal:String(goal),tasks,band,
   seconds:Math.round(seconds),samples,words:words.length,distinct:new Set(words).size,
   fillers:words.filter(word=>/^(um+|uh+|erm+|hmm+)$/.test(word)).length,
   wpm:time?Math.min(2000,Math.round(60*words.length/time)):0};
 }
 function answerSnapshot(){
  return questions.map((q,i)=>{
   const r=results[i],transcript=r?.transcript?.trim()||'';
   const ai=r?.suggestionTranscript===transcript?r.suggestion:null;
   const pronunciation=r?.pronunciation;
   const metrics=pronunciation?.metrics||{};
   const scores=[['accuracy','정확도'],['fluency','유창성'],['completeness','완성도']]
    .filter(([key])=>Number.isFinite(metrics[key])).map(([key,label])=>label+' '+metrics[key]);
   const original=firstTakes[i];
   const before=r&&original?.blob?{transcript:original.transcript||'',pronunciation:spokenMetrics(original)}:undefined;
   return {id:q.itemId,before,question:q.prompt,context:data.taskContext(q),picture:data.pictureDetails(q)?.src||'',
    transcript,corrected:ai?.corrected_answer||'',suggested:ai?.suggested_answer||'',
    feedback:(ai?.diagnostics||[]).map(d=>(d.before?d.before+' → '+d.after+' · ':'')+d.note).join('\n'),
    pronunciation:[...scores,...(pronunciation?.tips||[]).filter(x=>typeof x==='string')].join('\n')};
  });
 }
 async function attachAudio(answers,recordings,valid){
  if(recordings.reduce((n,blob)=>n+(blob?.size||0),0)>48*1024*1024)throw Error('녹음이 48MB를 넘어 저장할 수 없습니다.');
  for(const [i,blob] of recordings.entries()){
   if(!valid())return;
   if(!blob)continue;
   const reader=new FileReader();
   answers[i].audio=await new Promise((resolve,reject)=>{
    reader.onerror=()=>reject(Error('녹음을 읽지 못했습니다.'));
    reader.onload=()=>resolve(reader.result.split(',')[1]);reader.readAsDataURL(blob);
   });
   answers[i].mime=blob.type;
  }
 }
 let reportPanel,hasUnsaved=()=>true;
 // Red is for failures only. Progress and success stay neutral.
 const tell=(node,text,failed=false)=>{node.className=failed?'message':'tiny';node.textContent=text;};
 // Saving is manual in practice. A full exam saves itself once the student has agreed.
 function reportTools(valid,exam=null,settling=()=>false){
  reportPanel?.remove();
  reportPanel=make('section','speaking-report');
  const actions=make('div','board-actions'),info=make('p','tiny'),notice=make('p','tiny');
  const save=button('결과 저장',exam?'secondary':'primary'),remove=button('저장한 결과 삭제','secondary');
  notice.setAttribute('role','status');
  info.textContent='저장한 녹음, 답변 원문과 피드백은 본인과 원본 열람 권한이 있는 수업 담당자만 볼 수 있습니다. 관리자와 다른 수업 담당자는 요약만 봅니다. 최근 60개를 보관하며 My Progress에서 삭제할 수 있습니다.';
  if(sample)info.textContent='미리보기 결과는 이 창의 My Progress에서만 확인할 수 있어요.';
  // Sign-up comes after the result, never before the exam. The server moves this exam to the new account.
  const join=mock?button('회원가입하고 결과 저장','primary'):null;
  let joining=false,delivery=null,undelivered='';
  if(join)join.onclick=async()=>{
   if(!valid()||join.disabled)return;
   joining=true;update();
   try{
    await api('mock/claim',{});
    try{localStorage.setItem('studio-mock-claim',String(Date.now()))}catch{}
    location.assign('/?page=signup');
   }catch(error){joining=false;if(valid()){tell(notice,error.message,true);update();}}
  };
  if(mock)info.textContent='녹음과 답변은 스튜디오에 자동으로 전달돼요.';
  let saving=false,saved='',metrics=null,queue=Promise.resolve(false);
  const payload=()=>({...reportData(exam?.band()||''),...exam?.fields()});
  const snapshot=()=>JSON.stringify([payload(),answerSnapshot()]);
  hasUnsaved=()=>saving||!!exam?.busy()||saved!==snapshot();
  function update(){
   exam?.refresh();
   const state=snapshot(),same=saved===state,busy=saving||!!exam?.busy();
   if(mock&&!same&&!busy&&state!==undelivered&&!(saved&&settling())){
    // Deliver the recordings first, then once more after transcription or edits settle.
    clearTimeout(delivery);delivery=setTimeout(()=>{if(valid())void store();},saved?2500:0);
   }
   if(join){
    // Signing up does not wait for the pronunciation check.
    const waiting=!same||saving||exam&&!exam.settled()||settling();
    join.disabled=joining||waiting&&!undelivered;join.textContent=waiting&&!undelivered?'답변 정리 중…':'회원가입하고 결과 저장';
   }
   save.disabled=busy||same;remove.hidden=!!sample||!!mock||!saved;remove.disabled=busy;
   save.textContent=saving?'저장 중…':same?'저장 완료':saved?'다시 저장':'결과 저장';
  }
  async function write(){
   if(!valid()||saved===snapshot())return false;
   saving=true;update();notice.textContent='';
   const data=payload(),answers=answerSnapshot(),sent=JSON.stringify([data,answers]);
   const recordings=questions.map((_,i)=>results[i]?.blob);
   const originals=questions.map((_,i)=>answers[i].before?firstTakes[i]?.blob:null);
   try{
    metrics??=sample?{pauses:0,audioSamples:0}:await pauseCounts(results,valid);
    if(!valid())return false;
    // The recordings of a finished exam cannot change. Upload them once.
    const keep=!!exam&&!!saved;
    if(!keep)await attachAudio([...answers,...answers.map(a=>a.before)],[...recordings,...originals],valid);
    if(!valid())return false;
    const response=await api('studio/speaking-results',{...data,...metrics,archive:true,answers,...(keep?{keep}:{})});
    if(!valid()||response.account!==owner)return false;
    saved=sent;undelivered='';exam?.history(response.rows);
    tell(notice,sample?'미리보기의 My Progress에 저장했어요.':mock?'스튜디오에 결과를 전달했어요.':'My Progress에 저장했습니다.');
    return true;
   }catch(e){
    // Deleted on another device: the next attempt uploads the recordings again.
    if(e.httpStatus===400)saved='';
    undelivered=sent;
    if(valid())tell(notice,e.message||'결과를 저장하지 못했습니다.',true);return false;
   }
   finally{saving=false;if(valid())update();}
  }
  // One upload at a time, so an earlier save never overwrites a later one.
  const store=()=>{clearTimeout(delivery);return queue=queue.then(write);};
  save.onclick=()=>{if(valid()&&!save.disabled)void store();};
  remove.onclick=async()=>{
   if(!valid()||remove.disabled||!confirm('저장한 녹음, 답변과 리포트를 삭제할까요?'))return;
   saving=true;update();notice.textContent='';
   try{
    await api('studio/speaking-results',{action:'delete',attempt:trendSession,account:owner});
    if(!valid())return;
    saved='';exam?.history([]);tell(notice,'저장한 결과를 삭제했습니다.');
   }catch(e){if(valid())tell(notice,e.message||'결과를 삭제하지 못했습니다.',true);}
   finally{saving=false;if(valid())update();}
  };
  actions.append(save,remove);
  reportPanel.append(info,actions,notice);
  if(join){
   const offer=make('div','speaking-join');
   offer.append(make('h4','','이 결과를 계속 보려면'),make('p','','이 화면을 닫으면 결과를 다시 볼 수 없어요. 가입하면 녹음, 답변, 피드백이 내 계정에 저장돼요.'),join);
   reportPanel.append(offer);
  }
  if(exam)ui.Report.append(reportPanel);else ui.FocusSummary.after(reportPanel);
  update();
  return {update,store};
 }
 // The report above the answers. Text and audio checks run once per exam, and each
 // can fail without hiding the other or the recordings.
 function examReport(valid,transcribeAll,retry){
  const heading=make('div','speaking-report-heading'),progress=make('p','tiny'),start=button('리포트 만들기','primary'),stage=make('div');
  progress.setAttribute('role','status');
  heading.append(make('h3','','Mock Exam Report'),make('p','',(exam==='opic'?'OPIc':'TOEIC Speaking')+' · '+new Date().toLocaleDateString('ko-KR',{timeZone:'Asia/Seoul',month:'long',day:'numeric'})+' · '+questions.length+'문항'));
  ui.Report.replaceChildren(heading,progress,start,stage);ui.Report.hidden=false;
  let kit=null,ports=null,busy=false,available=false,estimate=null,ratedText='',failed=false,delivery=null,sound=null,deliveryNote='',checked=false,analyzed=false,listening=null,rows=[],painted='',tools=null;
  const edited='답변을 수정했어요. 리포트를 다시 확인해 주세요.';
  const loading=typeof studioSpeakingKit==='function'?studioSpeakingKit().then(module=>{
   kit=module;if(typeof speakingStudentPorts==='function')ports=speakingStudentPorts(module,owner,valid);
  }).catch(()=>{}):Promise.resolve();
  void loading.then(()=>{if(valid())refresh();});
  const evidence=()=>questions.map((q,i)=>({task:q.type,question:q.prompt,context:data.taskContext(q),transcript:results[i]?.transcript?.trim()||''}));
  const complete=()=>evidence().every((entry,i)=>results[i]?.blob&&(data.readAloud(questions[i])||entry.transcript&&results[i].transcriptReady));
  // An edited answer no longer matches the analysis. Restoring the text restores it.
  const current=()=>estimate&&ratedText===JSON.stringify(evidence())?estimate:null;
  const band=()=>{const value=current()?.band;return value&&value!=='insufficient'?value:'';};
  const reason=()=>band()?'':current()?'insufficient':!failed?'':complete()?'unavailable':'incomplete';
  const evidenceFields=()=>({reason:reason(),strength:current()?.strength||null,fix:current()?.fix||null,sound});
  function refresh(){
   if(!busy&&estimate&&!current())tell(progress,edited);
   else if(progress.textContent===edited)progress.textContent='';
   const report=evidenceFields(),row={...reportData(band()),created:Date.now()/1000,archived:false,...(delivery?{delivery}:{})};
   start.hidden=busy||!available||!!current()&&checked||failed&&!complete()&&checked;
   start.textContent=estimate||failed?'리포트 다시 확인':'리포트 만들기';
   if(!kit?.examReport)return;
   const saved=rows.find(item=>item.attempt===trendSession),previous=saved?kit.previousExam(rows,saved):null;
   const signature=JSON.stringify([report,delivery,deliveryNote,band(),previous?.attempt]);
   if(signature===painted)return;painted=signature;
   const view=kit.examReport({r:row,report,deliveryNote,comment:'',previous,
    audio:i=>results[i]?.url||'',before:(r,i)=>ports?.audio(r,i)||'',retry});
   stage.replaceChildren();if(!view)return;
   const all=button(questions.length+'개 답변 모두 보기','secondary',()=>{
    for(const item of ui.Recordings.children)item.open=true;
    ui.Recordings.scrollIntoView({block:'start'});
   });
   stage.append(view,all);
  }
  async function analyze(){
   if(current())return;
   failed=true;if(!complete())return;
   const items=evidence(),text=JSON.stringify(items);
   const response=await api('studio/speaking-feedback',{action:'estimate',exam,items,consent:true});
   if(!valid()||typeof response.band!=='string')return;
   estimate=response;ratedText=text;failed=false;
  }
  // Another exam may hold the server's slots. Wait for a turn instead of dropping the clip.
  async function sendClip(body){
   for(let tries=0;;tries++){
    try{return await api('studio/pronunciation',body);}
    catch(error){
     if(!valid()||error.httpStatus!==409||tries>=100)throw error;
     await new Promise(resolve=>setTimeout(resolve,3000));
    }
   }
  }
  // Every recorded answer, from start to end.
  async function listen(){
   if(checked||!kit)return;
   checked=true;
   if(!await pronunciationAvailable()){deliveryNote='발음 확인 서비스를 지금 사용할 수 없어요.';return;}
   const picks=questions.flatMap((_,i)=>results[i]?.blob?[i]:[]),checks=[];
   let next=0,done=0,limit='',missed=false;
   const announce=()=>{if(valid()&&analyzed)tell(progress,'발음을 확인하고 있어요… '+done+'/'+picks.length+' · 이 화면을 닫지 마세요.');};
   listening=announce;
   async function check(i){
    let heard=false;
    for await(const clip of speakingPronunciationClips(results[i].blob,valid)){
     if(limit)return;
     // A partial passage cannot be compared with the whole text.
     const body=clip.whole?data.pronunciationRequest(questions[i],clip.audio):{mode:'speaking',audio:clip.audio,consent:true};
     try{
      const response=await sendClip({...body,exam:trendSession});
      if(!valid())return;
      if(!Number.isFinite(response.metrics?.accuracy))throw Error();
      heard=true;
      checks.push({...response,question:i+1,seconds:clip.seconds,
       sounds:(response.sounds||[]).map(hit=>Number.isFinite(hit.start)?{...hit,start:hit.start+clip.start}:hit)});
     }catch(error){
      if(!valid())return;
      if(error.httpStatus===429){limit=error.message;return;}
      if(error.httpStatus!==422)missed=true; // 422 is a clip without speech.
     }
    }
    if(!heard)missed=true;
   }
   async function work(){
    while(next<picks.length&&!limit&&valid()){
     const i=picks[next++];
     try{await check(i);}catch{missed=true;}
     done++;announce();
    }
   }
   await Promise.all([work(),work()]);
   listening=null;
   if(!valid())return;
   ({delivery,sound}=kit.combineChecks(checks));
   if(limit||missed)deliveryNote='일부 답변의 발음은 확인하지 못했어요.';
   if(!delivery)deliveryNote=limit||'발음을 확인하지 못했어요.';
  }
  async function generate(approved=false){
   if(!valid()||busy||!available)return;
   if(!approved&&(!await requestStudyNotice('speakingExam',{preferRemember:true,current:valid})||!valid()))return;
   busy=true;tools.update();
   let message='';
   try{
    await loading;
    if(!complete()){tell(progress,'답변을 텍스트로 바꾸고 있어요…');await transcribeAll(approved);}
    if(!valid())return;
    tell(progress,'리포트를 만들고 있어요…');
    analyzed=false;
    await Promise.all([analyze().catch(error=>{message=error.message||'분석을 마치지 못했어요.';}).then(()=>{
     analyzed=true;if(!valid()||!listening)return;
     // Show and save the report now. The pronunciation check takes minutes and is added afterwards.
     listening();tools.update();void tools.store();
    }),listen()]);
   }finally{
    busy=false;
    if(valid()){tell(progress,message,!!message);tools.update();void tools.store();}
   }
  }
  start.onclick=()=>void generate();
  return {refresh,band,busy:()=>busy,settled:()=>!busy||analyzed&&!!listening,generate,attach(value){tools=value;},
   enable(value){available=value;if(!value)progress.textContent='';refresh();},
   history(value){rows=mock?[]:value;},
   fields:()=>({...(delivery?{delivery}:{}),report:evidenceFields()})};
 }
 function review(){
  releaseCapture();closeMic();clearOverallTimer();show('review');status();ui.PracticeContent.replaceChildren();ui.Recordings.replaceChildren();ui.BatchStatus.textContent='';
  const completed=results.filter(Boolean).length,token=session,controllers=[],controllerFor=new Map();let enabled=false,batch=false;
  const valid=()=>current(token)&&phase==='review';
  const report=completed&&!sample&&!isPractice()?examReport(valid,first=>runBatch('transcribe',first&&autoTranscribe,true),i=>retryQuestion(i)):null;
  const tools=completed?reportTools(valid,report,()=>batch||controllers.some(c=>c.busy)):{update(){}};
  report?.attach(tools);
  // Consent covers a full exam. Practice saves itself only when the learner opted in.
  // A public link always delivers, as agreed on its entry page.
  const savesItself=!!mock||(report?autoTranscribe:autoSave);
  const items=()=>Array.from(ui.Recordings.querySelectorAll(':scope > details.speaking-review-item'));
  const updateToggle=()=>studioFoldControl(ui.ToggleAll,items().every(item=>item.open),'전체');
  function retryQuestion(i){
   if(!valid()||batch||controllers.some(c=>c.busy))return;
   if(!discard('저장하지 않은 결과와 녹음이 사라집니다. 선택한 문항을 다시 연습할까요?'))return;
   const identity=owner,oldGoal=goal,oldLevel=level,approved=voiceApproved,prior=results[i],q=questions[i];
   cleanup(false);owner=identity;goal=oldGoal;level=oldLevel;voiceApproved=approved;
   if(sample&&prior)firstTakes[0]=prior;
   if(prior?.blob)firstTakes[0]={...prior,url:URL.createObjectURL(prior.blob)};
   mode='practice';adjusted=true;questions=[q];trendSession=Date.now().toString(36)+'-'+Math.random().toString(36).slice(2);
   for(const b of panel.querySelectorAll('[data-speaking-mode]'))b.setAttribute('aria-pressed',String(b.dataset.speakingMode===mode));
   renderQuestion();
  }
  let lastSummary='';
  // Lead with one strength, two fixes and one question to retry, from analyzed answers only.
  function resultHighlights(){
   const analyzed=questions.map((q,i)=>({q,i,c:controllerFor.get(i)})).filter(row=>row.c?.complete&&!row.c.reading),n=analyzed.length;
   if(!n){
    const missed=questions.findIndex((_,i)=>!results[i]);
    return {n,strength:completed===questions.length?completed+'문항에 모두 답변했어요.':completed?completed+'문항에 답변했어요.':'',weak:missed};
   }
   const issue=key=>analyzed.filter(row=>row.c.diagnostics.some(p=>p.category===key)).length;
   const best=['task','grammar','vocabulary','organization','detail'].map(key=>({key,clear:n-issue(key)})).sort((a,b)=>b.clear-a.clear)[0];
   const weight=row=>row.c.diagnostics.reduce((sum,p)=>sum+(['task','transcript_match'].includes(p.category)?3:1),0);
   const worst=analyzed.reduce((a,b)=>weight(b)>weight(a)?b:a);
   return {n,strength:best.clear*2>=n?data.categoryLabels[best.key]+' · 분석한 '+n+'문항 중 '+best.clear+'문항에서 고칠 점이 없었어요.':completed+'문항에 답변했어요.',
    weak:weight(worst)?worst.i:-1};
  }
  function updateSummary(){
   // A full exam already has its own report above. Keep only the per-answer feedback totals here.
   const top=report?{n:0,strength:'',weak:-1}:resultHighlights(),summary=data.summarizeFeedback(controllers.map(c=>c.diagnostics)).slice(0,2),trends=persistTrend(),signature=JSON.stringify([top,summary,trends]);
   if(signature===lastSummary)return;lastSummary=signature;
   ui.FocusSummary.replaceChildren();ui.FocusSummary.hidden=!!report&&!summary.length&&!trends.length;
   if(top.strength)ui.FocusSummary.append(make('h4','','잘한 점'),make('p','',top.strength));
   if(summary.length){
    const focus=studioLearningPoint('먼저 고칠 점');
    const list=make('ul','speaking-focus-list');for(const {category,count,note} of summary){const item=make('li','speaking-focus-item');item.append(make('strong','speaking-focus-category',data.categoryLabels[category]+' · '+count+'문항'));if(note)item.append(studioFeedbackNote(note,'speaking-focus-note',{learning:true}));list.append(item);}focus.append(list);ui.FocusSummary.append(focus);
   }else if(completed&&!top.n&&!sample&&!report)ui.FocusSummary.append(make('p','tiny','전체 AI 피드백을 받으면 먼저 고칠 점을 보여 드려요.'));
   if(top.weak>=0){
    const again=button('다시 연습하기 · '+(top.weak+1)+'번','secondary',()=>retryQuestion(top.weak));
    ui.FocusSummary.append(again);
   }
   if(trends.length){
    const heading=make('div','studio-heading-caption');
    heading.append(make('h4','','반복 취약 유형'),studioFeatureDescription('최근 이 브라우저에서 분석한 모의고사 기준 · 공식 등급 아님'));
    ui.FocusSummary.append(heading);
    const list=make('ul');for(const row of trends)list.append(make('li','',row.type+' · '+row.issues+'/'+row.assessed+' 분석 문항에서 개선점 확인'));ui.FocusSummary.append(list);
   }
  }
  function updateBatch(){
   tools.update();
   const locked=!enabled||batch||controllers.some(c=>c.busy);
   ui.AnalyzeAll.disabled=locked||controllers.every(c=>c.complete);
   ui.TranscribeAll.hidden=controllers.every(c=>c.transcriptReady);
   ui.TranscribeAll.disabled=locked;ui.TranscribeAll.textContent=controllers.some(c=>c.transcriptReady)?'음성 변환 계속':'전체 음성 변환';updateSummary();
  }
  ui.Summary.textContent=completed+' / '+questions.length+(sample?'문항 답변 · 미리보기':'문항 녹음 완료');ui.ReviewGoal.textContent='목표 · '+goalLabel();ui.AIStatus.textContent='';
  questions.forEach((q,i)=>{
   const item=make('details','speaking-review-item'),summary=make('summary','',(i+1)+'. '+q.type+(results[i]?(sample?' · 답변 있음':' · 녹음 있음'):' · 미응답'));
   item.ontoggle=()=>{if(valid())updateToggle();};
   const head=make('div','speaking-review-head');head.append(make('p','speaking-review-prompt',q.prompt),questionMenu(q));
   item.append(summary,head,make('p','tiny',q.hint));appendPictureReview(item,q);ui.Recordings.append(item);
   const retry=button('이 문항 다시 연습','secondary');
   retry.onclick=()=>retryQuestion(i);
   item.querySelector('.speaking-review-actions').prepend(retry);
   if(sample&&results[i])sample.feedback(item,q,results[i],firstTakes[i]);
   else if(results[i]){const c=addAnalysis(item,q,i,results[i],token,()=>enabled,{locked:()=>batch,changed:updateBatch});controllers.push(c);controllerFor.set(i,c);}
   else reviewNotes(item,q,i,valid);
  });
  readingSize?.refresh();
  ui.ToggleAll.onclick=()=>{const open=!items().every(item=>item.open);for(const item of items())item.open=open;updateToggle();};
  ui.AnalyzeAll.hidden=!!sample||!completed||controllers.every(c=>c.reading);updateToggle();updateBatch();
  if(sample)return;
  async function runBatch(action,automatic=false,approved=automatic){
   if(!valid()||!enabled||batch||controllers.some(c=>c.busy))return;
   const analyze=action==='suggest',done=c=>analyze?c.complete:c.transcriptReady,texts=controllers.filter(c=>!c.reading);
   if(controllers.every(done))return;
   batch=true;controllers.forEach(c=>c.paint());updateToggle();
   try{
    if((!approved&&!await requestStudyNotice('speaking',{preferRemember:true,current:valid}))||!valid())return;
    const label=analyze?'전체 AI 피드백':automatic?'자동 텍스트 변환':'전체 음성 변환';
    for(const c of controllers){
     if(!valid())return;
     if(done(c)||automatic&&!c.needsAuto())continue;
     ui.BatchStatus.textContent=label+' · '+texts.filter(done).length+'/'+texts.length+' 완료';
     const text=c.transcriptReady||await c.run('transcribe',true);if(!valid())break;
     // One answer without speech must not hold back the others.
     if(!text){if(c.silent)continue;break;}
     if(analyze&&(!await c.run('suggest',true)||!valid()))break;
    }
    if(valid()){
     if(automatic)controllers.forEach(c=>c.skipAuto());
     const count=texts.filter(done).length;
     ui.BatchStatus.textContent=count===texts.length?count+'문항 '+(analyze?'AI 피드백':automatic?'자동 텍스트 변환':'음성 변환')+' 완료':count+'/'+texts.length+' 완료 · 중단된 문항부터 계속할 수 있습니다.';
    }
   }finally{
    batch=false;
    if(valid()){
     controllers.forEach(c=>c.paint());
     // Recordings were saved first; add the finished text and feedback to the same result.
     if(savesItself&&!report?.busy())void tools.store();
    }
   }
  }
  ui.AnalyzeAll.onclick=()=>void runBatch('suggest');
  ui.TranscribeAll.onclick=async()=>{
   await runBatch('transcribe');
   // The exam consent already covers the report that an interrupted conversion held back.
   if(report&&autoTranscribe&&valid()&&controllers.every(c=>c.transcriptReady))void report.generate(true);
  };
  if(savesItself&&completed)void tools.store();
  if(completed)checkAI(ui.AIStatus,valid,value=>{enabled=value;controllers.forEach(c=>c.paint());updateBatch();if(!value)controllers.forEach(c=>c.skipAuto());report?.enable(value);if(!value||!autoTranscribe)return;if(report)void report.generate(true);else if(controllers.some(c=>c.needsAuto()))void runBatch('transcribe',true);});
 }
 function startSession(action){
  if(!active()||phase!=='setup'||ui.Start.disabled)return;
  if(mock&&Date.now()>=mock.expires){location.reload();return;}
  if(!sample&&(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)){status('이 브라우저에서는 마이크 녹음을 지원하지 않습니다. HTTPS 및 마이크 설정을 확인해 주세요.');return;}
  const requested=requestPlan,snapshot=savedSurvey;
  if(snapshot&&snapshot.account!==String(student.id)){cleanup();return;}
  cleanup(false);requestPlan=requested;owner=String(student.id);
  if(exam==='toss'){renderOrientation();return;}
  savedSurvey=snapshot;
  if(action!=='new'&&snapshot?.answers)answers=snapshot.answers.map(row=>row.slice());
  if(action==='reuse'&&answers.length)renderOrientation();
  else renderSurvey();
 }
 async function finishSurvey(){
  if(!data.validSurvey(answers))return;
  if(!ui.SurveySave.checked||JSON.stringify(savedSurvey?.answers)===JSON.stringify(answers)){
   renderOrientation();return;
  }
  const token=session,valid=()=>current(token)&&phase==='survey';
  ui.SurveyNext.disabled=ui.SurveyBack.disabled=ui.SurveySave.disabled=true;
  for(const input of ui.SurveyOptions.querySelectorAll('input'))input.disabled=true;
  status('설문 저장 중…');
  let notice='';
  try{
   const snapshot=await api(surveyEndpoint,{account:owner,version:surveyVersion,revision:savedSurvey?.revision??0,answers},
    'POST',{signal:AbortSignal.timeout(6000)});
   if(!valid())return;
   if(snapshot.account!==owner||snapshot.version!==surveyVersion||!data.validSurvey(snapshot.answers))throw Error('survey unavailable');
   savedSurvey=snapshot;
  }catch(error){
   notice=error.httpStatus===409?'다른 창에서 저장한 설문을 유지했어요. 이번 시험에는 방금 선택한 응답을 사용해요.':
    '설문 저장을 확인하지 못했어요. 이번 시험에는 방금 선택한 응답을 사용해요.';
  }finally{
   if(valid()){
    ui.SurveySave.disabled=ui.SurveyBack.disabled=false;
    renderOrientation();status(notice);
   }
  }
 }
 ui.Start.onclick=()=>startSession('reuse');
 ui.SurveyEdit.onclick=()=>startSession('edit');
 ui.SurveyNew.onclick=()=>startSession('new');
 ui.SurveyBack.onclick=()=>{
  if(!ownsSession()||phase!=='survey')return;
  if(surveyIndex===0){cleanup();return;}
  surveyIndex--;renderSurvey();
 };
 ui.SurveyNext.onclick=()=>{
  if(!ownsSession()||phase!=='survey'||ui.SurveyNext.disabled||!answers[surveyIndex]?.length)return;
  if(surveyIndex===data.survey.length-1)void finishSurvey();
  else{surveyIndex++;renderSurvey();}
 };
 ui.OrientationBack.onclick=()=>{
  if(!ownsSession()||phase!=='orientation')return;
  stopSpeech();
  if(exam==='opic'&&answers.length){surveyIndex=data.survey.length-1;renderSurvey();}
  else cleanup();
 };
 ui.TextStart.onclick=()=>skipVoice?.();
 ui.SampleListen.onclick=async()=>{
  if(!ownsSession()||phase!=='orientation')return;
  unlockSound();
  const token=session,valid=()=>current(token)&&phase==='orientation';
  ui.SampleListen.disabled=true;
  try{await prepareVoice(valid);if(valid())speak(sampleText(),ui.SampleListen);}
  finally{if(valid()&&!ui.BeginExam.disabled)ui.SampleListen.disabled=false;}
 };
 ui.SampleMic.onclick=async()=>{
  if(!ownsSession()||phase!=='orientation')return;
  if(sample)return;
  const token=session;ui.SampleMic.disabled=true;micReady=false;
  try{if(await checkMicrophone(()=>current(token)&&phase==='orientation'))paintMic();}
  finally{if(!ui.BeginExam.disabled)ui.SampleMic.disabled=false;}
 };
 ui.BeginExam.onclick=()=>{unlockSound();void beginExam();};
 for(const button of panel.querySelectorAll('[data-speaking-adjustment]'))button.onclick=()=>adjustDifficulty(Number(button.dataset.speakingAdjustment));
 ui.Advance.onclick=()=>{if(!ownsSession())return;if(phase==='ready'){if(exam==='opic')void record();else if(isPractice())beginTossQuestion();}
  else if(phase==='reading'&&isPractice())playTossPrompt();
  else if(phase==='error'||phase==='prepare'&&isPractice())void record();
  else if(phase==='recording'&&(exam==='opic'||isPractice()))finishRecording();};
 ui.ShowText.onclick=()=>{if(isPractice())showPrompt(true);};
 ui.Listen.onclick=()=>{
  unlockSound();
  if(!ownsSession()||phase!=='ready')return;
  if(isPractice()){const q=question();speak(q.listen||q.prompt,ui.Listen);}else if(exam==='opic')listenOpic();
 };
 ui.Skip.onclick=()=>{if(ownsSession()&&(phase==='ready'&&(exam==='opic'||isPractice())||phase==='error')){++session;next();}};
 ui.Retry.onclick=()=>{
  if(!ownsSession()||phase!=='practicereview')return;
  reviewTools.stop();++session;const result=results[index];
  if(!firstTakes[index])firstTakes[index]=result;
  else if(result?.url)URL.revokeObjectURL(result.url);
  delete results[index];ui.PracticeContent.replaceChildren();renderQuestion();
 };
 ui.PracticeNext.onclick=()=>{
  if(!ownsSession()||phase!=='practicereview')return;
  reviewTools.stop();++session;ui.PracticeContent.replaceChildren();advanceQuestion();
 };
 ui.Exit.onclick=()=>{
  // Leaving early still delivers the answers recorded so far.
  if(mock&&results.some(result=>result?.blob)){
   if(confirm('지금까지의 답변을 스튜디오에 보내고 마칠까요?')&&ownsSession()){
    reviewTools.stop();++session;
    // Leaving during a transcription cancels it. Let the review finish it once.
    for(const result of results)if(result&&!result.transcriptReady)result.transcribeAttempted=false;
    review();
   }
   return;
  }
  if(discard('연습을 종료하면 현재 녹음과 결과가 삭제됩니다. 종료할까요?'))cleanup();
 };
 const advanceDefault=ui.Advance.onclick;
 ui.Restart.onclick=()=>{if(ownsSession()&&phase==='review'&&discard('저장하지 않은 녹음과 결과를 삭제하고 새 모의고사를 시작할까요?')){cleanup();ui.Start.focus();}};
 ui.Finish.onclick=()=>{if(ownsSession()&&phase==='review'&&discard('저장하지 않은 녹음과 결과를 삭제하고 연습을 끝낼까요?')){cleanup();activateMyLessonTab('journey',true);}};
 window.addEventListener('pagehide',cleanup);
 document.addEventListener('visibilitychange',()=>{
  if(!document.hidden){keepAwake(wakeWanted);if(phase==='interrupted'&&ownsSession())renderQuestion();return;}
  if(!['directions','ready','reading','listening','prepare','permission','recording','finishing','error'].includes(phase))return;
  ++session;releaseCapture();phase='interrupted';ui.Advance.disabled=true;ui.Listen.disabled=true;ui.Skip.disabled=true;status('화면이 전환되어 현재 문항이 중단되었습니다. 돌아오면 다시 시작합니다.');
 });
 for(const id of ['studentLogout','teacherLogout'])document.getElementById(id)?.addEventListener('click',cleanup);
 if(mock){
  choose(mock.exam);ui.Finish.hidden=true;
  ui.Setup.querySelector('p.tiny').textContent='자체 제작 연습 문제이며 공식 시험 및 점수가 아닙니다. 녹음과 답변은 시험이 끝나면 스튜디오에 전달돼요.';
  ui.SurveySaveRow.lastChild.textContent='다음에도 쓸 수 있게 설문 응답 저장';
 }
 window.studioSpeakingSimulation=Object.freeze({sync,launch,canLeave});setupLibrary();
})();
