/* Student-owned, ephemeral mock speaking session; no scoring or upload API. */
(() => {
 const get=id=>document.getElementById('speaking'+id);
 const panel=get('SimulationPanel');
 if(!panel)return;
 const ui=Object.fromEntries(['Setup','OpicOptions','Topic','Level','Start','Exit','Question','QuestionNumber','QuestionType','Progress','Phase','Countdown','Prompt','Picture','Information','Listen','Advance','Skip','Review','Summary','Recordings','Restart','Status'].map(id=>[id,get(id)]));
 let exam='opic',questions=[],index=0,results=[],owner='',phase='setup',session=0,timer=null,recorder=null,speech=null;
 const active=()=>!!student?.id&&!student.guest_trial&&!admin&&!config.review&&!publicPage&&currentStudioView==='myLessons'&&!panel.classList.contains('hidden');
 const current=token=>token===session&&active()&&String(student.id)===owner;
 const question=()=>questions[index];
 function show(screen){for(const name of ['Setup','Question','Review'])ui[name].hidden=name.toLowerCase()!==screen;ui.Exit.hidden=screen==='setup';}
 function status(message=''){ui.Status.textContent=message;}
 function clearTimer(){if(timer!==null)clearInterval(timer);timer=null;}
 function stopSpeech(){if(speech?.state!=='idle')speech?.stop();speech=null;}
 function cleanup(){
  ++session;clearTimer();stopSpeech();recorder?.dispose();recorder=null;
  for(const result of results)if(result?.url)URL.revokeObjectURL(result.url);
  questions=[];results=[];index=0;owner='';phase='setup';ui.Recordings.replaceChildren();show('setup');status();
 }
 function sync(){if(phase!=='setup'&&(!active()||String(student?.id)!==owner))cleanup();}
 function choose(value){exam=value;for(const button of panel.querySelectorAll('[data-speaking-exam]'))button.setAttribute('aria-pressed',String(button.dataset.speakingExam===exam));ui.OpicOptions.hidden=exam!=='opic';}
 for(const button of panel.querySelectorAll('[data-speaking-exam]'))button.onclick=()=>choose(button.dataset.speakingExam);
 function renderInformation(showInfo){
  ui.Information.hidden=!showInfo;ui.Information.replaceChildren();
  if(!showInfo)return;
  const title=make('h3','','Staff development day');
  const table=make('table');const head=make('thead'),headers=make('tr');
  for(const label of ['Time','Session','Location'])headers.append(make('th','',label));
  head.append(headers);const body=make('tbody');
  for(const row of StudioSpeakingExam.information){const tr=make('tr');for(const value of row)tr.append(make('td','',value));body.append(tr);}
  table.append(head,body);ui.Information.append(title,table);
 }
 function renderQuestion(){
  const q=question();
  if(!q){review();return;}
  show('question');phase='ready';status();ui.QuestionNumber.textContent=(index+1)+' / '+questions.length;ui.QuestionType.textContent=q.type;
  ui.Progress.max=questions.length;ui.Progress.value=index;
  ui.Prompt.textContent=q.prompt;ui.Picture.hidden=!q.picture;ui.Picture.dataset.scene=q.picture||'';
  renderInformation(q.information);ui.Phase.textContent='문항 준비';ui.Countdown.textContent=StudioSpeakingExam.clock(q.reading||q.prep);
  ui.Listen.hidden=false;ui.Listen.disabled=!window.speechSynthesis||!window.SpeechSynthesisUtterance;
  ui.Advance.disabled=false;ui.Advance.textContent='준비 시작';ui.Skip.disabled=false;
 }
 function countdown(seconds,done){
  clearTimer();const deadline=performance.now()+seconds*1000,token=session;
  const tick=()=>{if(!current(token)){cleanup();return;}const left=Math.max(0,(deadline-performance.now())/1000);ui.Countdown.textContent=StudioSpeakingExam.clock(left);if(left===0){clearTimer();done();}};
  timer=setInterval(tick,100);tick();
 }
 function beginPreparation(){
  const q=question();phase='prepare';ui.Phase.textContent='준비 시간';ui.Advance.textContent='답변 시작';ui.Advance.disabled=false;
  countdown(q.prep,record);
 }
 function beginQuestion(){
  stopSpeech();ui.Listen.hidden=true;const q=question();
  if(q.reading){phase='reading';ui.Phase.textContent='자료 읽기';ui.Advance.textContent='준비 시작';countdown(q.reading,beginPreparation);}else beginPreparation();
 }
 function next(blob=null,elapsed=0){
  if(blob?.size){results[index]={url:URL.createObjectURL(blob),elapsed};}
  clearTimer();stopSpeech();recorder?.dispose();recorder=null;index++;
  renderQuestion();
 }
 function captureFailed(message){recorder?.dispose();recorder=null;clearTimer();phase='error';ui.Phase.textContent='녹음 대기';ui.Advance.disabled=false;ui.Advance.textContent='녹음 다시 시도';ui.Skip.disabled=false;status(message);}
 async function record(){
  clearTimer();stopSpeech();const q=question(),token=session;phase='permission';
  ui.Phase.textContent='마이크 준비 중';ui.Advance.disabled=true;ui.Skip.disabled=true;ui.Countdown.textContent=StudioSpeakingExam.clock(q.answer);
  recorder=createStudyRecorder(ui.Status,{durationMs:q.answer*1000,clockSeconds:q.answer,onError:()=>{if(current(token))captureFailed('녹음을 사용할 수 없습니다. 다시 시도해 주세요.');}});
  try{
   const started=await recorder.start(()=>current(token)&&phase==='permission'&&!document.hidden,()=>{},(blob,elapsed)=>{
    if(!current(token)||!['recording','finishing'].includes(phase))return;
    next(blob,elapsed);
   });
   if(!current(token))return;
   if(!started){captureFailed('마이크를 시작할 수 없습니다.');return;}
   phase='recording';ui.Phase.textContent='답변 중';ui.Advance.textContent='답변 완료';ui.Advance.disabled=false;
   countdown(q.answer,finishRecording);
  }catch{if(current(token))captureFailed('마이크 권한 또는 브라우저의 녹음 지원을 확인해 주세요.');}
 }
 function finishRecording(){
  if(phase!=='recording')return;phase='finishing';clearTimer();ui.Advance.disabled=true;
  ui.Phase.textContent='녹음 마무리 중';recorder?.stop();
 }
 function listen(){
  if(phase!=='ready'||!active()||!window.speechSynthesis)return;
  if(speech?.state==='playing'){stopSpeech();return;}
  suspendInlineStudy();const q=question(),text=q.listen||q.prompt;
  speech=createPracticeSpeech({synth:window.speechSynthesis,createUtterance:t=>new SpeechSynthesisUtterance(t),configure:u=>{u.lang='en-US';u.voice=preferredDeviceVoice('device:google','en-US')||null;u.rate=.95;},onState:s=>{ui.Listen.textContent=s==='playing'?'듣기 정지':'문제 듣기';},onError:()=>status('기기 음성을 재생할 수 없습니다. 화면의 문제를 읽어 주세요.')});
  speech.start(q.repeat===2?text+' '+text:text);
 }
 function review(){
  phase='review';show('review');status();ui.Recordings.replaceChildren();
  const completed=results.filter(Boolean).length;
  ui.Summary.textContent=completed+' / '+questions.length+'문항 녹음 완료';
  questions.forEach((q,i)=>{
   const item=make('details','speaking-review-item'),summary=make('summary','',(i+1)+'. '+q.type+(results[i]?' · 녹음 있음':' · 미응답'));
   item.append(summary,make('p','',q.prompt),make('p','tiny',q.hint));
   if(results[i]){const audio=make('audio');audio.controls=true;audio.preload='metadata';audio.src=results[i].url;audio.setAttribute('aria-label',(i+1)+'번 답변 녹음');audio.onplay=()=>{for(const other of ui.Recordings.querySelectorAll('audio'))if(other!==audio)other.pause();};item.append(audio);}
   ui.Recordings.append(item);
  });
 }
 ui.Start.onclick=()=>{
  if(!active())return;
  if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder){status('이 브라우저에서는 마이크 녹음을 지원하지 않습니다. HTTPS 및 마이크 설정을 확인해 주세요.');return;}
  cleanup();owner=String(student.id);questions=StudioSpeakingExam.build(exam,ui.Topic.value,ui.Level.value);suspendInlineStudy();renderQuestion();
 };
 ui.Advance.onclick=()=>{
  if(!active())return;
  if(phase==='ready')beginQuestion();else if(phase==='reading'){clearTimer();beginPreparation();}else if(phase==='prepare'||phase==='error')void record();else if(phase==='recording')finishRecording();
 };
 ui.Listen.onclick=listen;
 ui.Skip.onclick=()=>{if(active()&&['ready','reading','prepare','error'].includes(phase)){++session;next();}};
 ui.Exit.onclick=()=>{if(confirm('연습을 종료하면 현재 녹음이 삭제됩니다. 종료할까요?'))cleanup();};
 ui.Restart.onclick=()=>{if(confirm('현재 녹음을 삭제하고 새 연습을 시작할까요?'))cleanup();};
 window.addEventListener('pagehide',cleanup);
 document.addEventListener('visibilitychange',()=>{
  if(!document.hidden||['setup','review','permission'].includes(phase))return;
  ++session;clearTimer();stopSpeech();recorder?.dispose();recorder=null;
  renderQuestion();status('화면이 전환되어 현재 문항이 중단되었습니다. 다시 시작해 주세요.');
 });
 for(const id of ['studentLogout','teacherLogout'])document.getElementById(id)?.addEventListener('click',cleanup);
 window.studioSpeakingSimulation=Object.freeze({sync});
})();
