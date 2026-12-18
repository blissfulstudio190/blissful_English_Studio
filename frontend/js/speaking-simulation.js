/* Student-owned mock speaking session. Results are ephemeral; AI transfers are opt-in. */
(() => {
 const get=id=>document.getElementById('speaking'+id),panel=get('SimulationPanel');
 if(!panel)return;
 const names=['Setup','TossGoalRow','TossGoal','Start','Exit','Survey','SurveyCount','SurveyProgress','SurveyTitle','SurveyOptions','SurveyBack','SurveyNext','Assessment','AssessmentOptions','AssessmentBack','AssessmentNext','OpicGoal','Orientation','OrientationMeta','OrientationBack','SampleListen','SampleMic','BeginExam','Question','QuestionNumber','QuestionType','Progress','Phase','Countdown','Prompt','Picture','Information','Listen','Advance','Skip','Review','Summary','ReviewGoal','AIStatus','Recordings','Restart','Status'];
 const ui=Object.fromEntries(names.map(id=>[id,get(id)])),data=StudioSpeakingExam;
 const OPIC_TOTAL=40*60,OPIC_RECORDING_LIMIT=120;
 let exam='opic',questions=[],index=0,results=[],owner='',phase='setup',session=0,timer=null,overallTimer=null,deadline=0,expired=false,recorder=null,speech=null,surveyIndex=0,answers=[],level=0,goal='';
 const active=()=>!!student?.id&&!student.guest_trial&&!admin&&!config.review&&!publicPage&&currentStudioView==='myLessons'&&!panel.classList.contains('hidden');
 const ownsSession=()=>active()&&String(student.id)===owner;
 const current=token=>token===session&&ownsSession();
 const question=()=>questions[index];
 function show(screen){for(const name of ['Setup','Survey','Assessment','Orientation','Question','Review'])ui[name].hidden=name.toLowerCase()!==screen;ui.Exit.hidden=screen==='setup';phase=screen;}
 function status(message=''){ui.Status.textContent=message;}
 function clearTimer(){if(timer!==null)clearInterval(timer);timer=null;}
 function clearOverallTimer(){if(overallTimer!==null)clearInterval(overallTimer);overallTimer=null;}
 function stopSpeech(){if(speech?.state==='playing')speech.stop();speech=null;}
 function releaseCapture(){clearTimer();stopSpeech();recorder?.dispose();recorder=null;}
 function cleanup(){
  ++session;clearOverallTimer();releaseCapture();
  for(const result of results)if(result?.url)URL.revokeObjectURL(result.url);
  questions=[];results=[];index=0;owner='';answers=[];level=0;goal='';surveyIndex=0;deadline=0;expired=false;
  ui.OpicGoal.value='';ui.TossGoal.value='';ui.Recordings.replaceChildren();ui.SurveyOptions.replaceChildren();ui.AssessmentOptions.replaceChildren();ui.AIStatus.textContent='';show('setup');status();
 }
 function sync(){if(phase!=='setup'&&!ownsSession())cleanup();}
 function fillGoals(select,values,score=false){const placeholder=make('option','','선택하세요');placeholder.value='';select.append(placeholder);for(const value of values){const option=make('option','',value+(score?'점':''));option.value=value;select.append(option);}}
 fillGoals(ui.OpicGoal,data.goals.opic);fillGoals(ui.TossGoal,data.goals.toss,true);
 function choose(value){exam=value;for(const button of panel.querySelectorAll('[data-speaking-exam]'))button.setAttribute('aria-pressed',String(button.dataset.speakingExam===exam));ui.TossGoalRow.hidden=exam!=='toss';ui.Start.textContent=exam==='opic'?'설문조사 시작':'모의고사 시작';status();}
 for(const button of panel.querySelectorAll('[data-speaking-exam]'))button.onclick=()=>choose(button.dataset.speakingExam);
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
  ui.SurveyNext.disabled=!selected.length;ui.SurveyNext.textContent=surveyIndex===data.survey.length-1?'자기평가':'다음';
 }
 function renderAssessment(){
  show('assessment');status();ui.AssessmentOptions.replaceChildren();
  data.assessment.forEach((description,i)=>{
   const label=make('label','speaking-option'),input=make('input');input.type='radio';input.name='speakingSelfAssessment';input.value=String(i+1);input.checked=level===i+1;
   input.onchange=()=>{level=i+1;ui.AssessmentNext.disabled=!ui.OpicGoal.value;};
   label.append(input,make('span','',(i+1)+'. '+description));ui.AssessmentOptions.append(label);
  });
  ui.AssessmentNext.disabled=!level||!ui.OpicGoal.value;
 }
 function renderOrientation(){show('orientation');status();ui.OrientationMeta.textContent=(level<=2?12:15)+'문항 · 전체 연습 시간 40분 · 답변당 녹음 최대 120초';}
 function beginExam(){
  questions=data.build(exam,answers,level);index=0;suspendInlineStudy();
  if(exam==='opic'){deadline=performance.now()+OPIC_TOTAL*1000;startOverallTimer();}
  renderQuestion();
 }
 function remaining(){return Math.max(0,Math.ceil((deadline-performance.now())/1000));}
 function startOverallTimer(){
  clearOverallTimer();overallTimer=setInterval(()=>{
   if(!ownsSession()){cleanup();return;}
   ui.Countdown.textContent=data.clock(remaining());
   if(!remaining()){
    expired=true;clearOverallTimer();
    if(phase==='recording'){finishRecording();return;}
    if(phase==='finishing')return;
    ++session;releaseCapture();review();
   }
  },200);
 }
 function renderInformation(showInfo){
  ui.Information.hidden=!showInfo;ui.Information.replaceChildren();if(!showInfo)return;
  const title=make('h3','','Staff development day'),table=make('table'),head=make('thead'),headers=make('tr');
  for(const label of ['Time','Session','Location'])headers.append(make('th','',label));
  head.append(headers);const body=make('tbody');
  for(const row of data.information){const tr=make('tr');for(const value of row)tr.append(make('td','',value));body.append(tr);}
  table.append(head,body);ui.Information.append(title,table);
 }
 function renderQuestion(){
  const q=question();if(!q||expired){review();return;}
  show('question');phase='ready';status();ui.QuestionNumber.textContent=(index+1)+' / '+questions.length;ui.QuestionType.textContent=q.type;
  ui.Progress.max=questions.length;ui.Progress.value=index;ui.Prompt.textContent=q.prompt;ui.Picture.hidden=!q.picture;ui.Picture.dataset.scene=q.picture||'';
  renderInformation(q.information);ui.Phase.textContent=exam==='opic'?'전체 남은 시간 · 문제 듣기':'문항 준비';ui.Countdown.textContent=data.clock(exam==='opic'?remaining():q.reading||q.prep);
  ui.Listen.hidden=false;ui.Listen.textContent='문제 듣기';ui.Listen.disabled=!window.speechSynthesis||!window.SpeechSynthesisUtterance;
  ui.Advance.disabled=false;ui.Advance.textContent=exam==='opic'?'답변 시작':'준비 시작';ui.Skip.disabled=false;
 }
 function countdown(seconds,done){
  clearTimer();const until=performance.now()+seconds*1000,token=session;
  const tick=()=>{if(!current(token)){cleanup();return;}const left=Math.max(0,(until-performance.now())/1000);ui.Countdown.textContent=data.clock(left);if(left===0){clearTimer();done();}};
  timer=setInterval(tick,100);tick();
 }
 function beginPreparation(){const q=question();phase='prepare';ui.Phase.textContent='준비 시간';ui.Advance.textContent='답변 시작';ui.Advance.disabled=false;countdown(q.prep,record);}
 function beginQuestion(){stopSpeech();ui.Listen.hidden=true;const q=question();
  if(exam==='opic'){void record();return;}
  if(q.reading){phase='reading';ui.Phase.textContent='자료 읽기';ui.Advance.textContent='준비 시작';countdown(q.reading,beginPreparation);}else beginPreparation();
 }
 function next(blob=null,elapsed=0){
  if(blob?.size)results[index]={blob,url:URL.createObjectURL(blob),elapsed};
  releaseCapture();index++;renderQuestion();
 }
 function captureFailed(message){releaseCapture();if(expired){review();return;}phase='error';ui.Phase.textContent='녹음 대기';ui.Advance.disabled=false;ui.Advance.textContent='녹음 다시 시도';ui.Skip.disabled=false;status(message);}
 async function record(){
  clearTimer();stopSpeech();const q=question(),token=session;
  const limit=exam==='opic'?Math.min(OPIC_RECORDING_LIMIT,remaining()):q.answer;
  if(limit<=0){expired=true;review();return;}
  phase='permission';ui.Phase.textContent='마이크 준비 중';ui.Advance.disabled=true;ui.Skip.disabled=true;
  if(exam==='toss')ui.Countdown.textContent=data.clock(limit);
  recorder=createStudyRecorder(ui.Status,{durationMs:limit*1000,clockSeconds:limit,onError:()=>{if(current(token))captureFailed('녹음을 사용할 수 없습니다. 다시 시도해 주세요.');}});
  try{
   const started=await recorder.start(()=>current(token)&&phase==='permission'&&!document.hidden&&!expired,()=>{},(blob,elapsed)=>{
    if(current(token)&&['recording','finishing'].includes(phase))next(blob,elapsed);
   });
   if(!current(token)||expired)return;
   if(!started){captureFailed('마이크를 시작할 수 없습니다.');return;}
   phase='recording';ui.Phase.textContent=exam==='opic'?'전체 남은 시간 · 답변 중':'답변 중';ui.Advance.textContent='답변 완료';ui.Advance.disabled=false;
   if(exam==='toss')countdown(limit,finishRecording);
  }catch{if(current(token))captureFailed('마이크 권한 또는 브라우저의 녹음 지원을 확인해 주세요.');}
 }
 function finishRecording(){if(phase!=='recording')return;phase='finishing';clearTimer();ui.Advance.disabled=true;ui.Phase.textContent='녹음 마무리 중';recorder?.stop();}
 function speak(text,button){
  if(!active()||!window.speechSynthesis||!window.SpeechSynthesisUtterance){status('기기 음성을 지원하지 않습니다. 화면의 문제를 읽어 주세요.');return;}
  if(speech?.state==='playing'){stopSpeech();return;}
  suspendInlineStudy();const label=button.textContent;
  speech=createPracticeSpeech({synth:window.speechSynthesis,createUtterance:t=>new SpeechSynthesisUtterance(t),configure:u=>{u.lang='en-US';u.voice=preferredDeviceVoice('device:google','en-US')||null;u.rate=.95;},onState:s=>{button.textContent=s==='playing'?'듣기 정지':label;},onError:()=>status('기기 음성을 재생할 수 없습니다. 화면의 문제를 읽어 주세요.')});
  speech.start(text);
 }
 function goalLabel(){return exam==='opic'?goal:goal+'점';}
 function addAnalysis(item,q,i,result,token,enabled){
  const audio=make('audio');audio.controls=true;audio.preload='metadata';audio.src=result.url;audio.setAttribute('aria-label',(i+1)+'번 답변 녹음');audio.onplay=()=>{for(const other of ui.Recordings.querySelectorAll('audio'))if(other!==audio)other.pause();};
  const actions=make('div','board-actions speaking-actions'),transcribe=make('button','secondary','Transcribe'),suggest=make('button','primary','AI Suggested Answer'),transcriptLabel=make('label','','Transcribed Answer (수정 가능)');
  transcribe.type=suggest.type='button';const transcript=make('textarea');transcript.rows=4;transcript.maxLength=12000;transcript.placeholder='음성을 변환하거나 본인의 답변을 입력하세요.';transcriptLabel.append(transcript);
  const feedback=make('div','speaking-ai-feedback'),message=make('p','tiny');message.setAttribute('role','status');let busy=false;
  const still=()=>current(token)&&phase==='review'&&item.isConnected;
  const paint=()=>{transcribe.disabled=busy||!enabled();suggest.disabled=busy||!enabled()||!transcript.value.trim();};
  transcript.oninput=()=>{feedback.replaceChildren();paint();};
  async function run(action){
   if(!still()||busy||!enabled())return;
   const text=transcript.value.trim();if(action==='suggest'&&!text)return;
   busy=true;paint();
   try{
    if(!await requestStudyNotice('speaking',{preferRemember:true,current:still})||!still())return;
    if(action==='transcribe'){
     message.textContent='음성을 텍스트로 변환 중…';
     const encoded=await recordingWav(result.blob,OPIC_RECORDING_LIMIT);
     if(!still())return;
     const response=await api('studio/speaking-feedback',{action,consent:true,audio:encoded});
     if(!still())return;
     transcript.value=response.transcript;feedback.replaceChildren();message.textContent='변환된 답변을 확인하고 필요한 부분을 수정하세요.';
    }else{
     message.textContent='목표 점수에 맞춘 답변 분석 중…';
     const response=await api('studio/speaking-feedback',{action,consent:true,exam,goal,question:q.prompt,task:q.type,context:data.taskContext(q),transcript:text,answer_seconds:exam==='opic'?OPIC_RECORDING_LIMIT:q.answer});
     if(!still())return;
     feedback.replaceChildren(make('h4','','AI Suggested Answer · '+goalLabel()),make('p','speaking-model-answer',response.suggested_answer),make('h4','','핵심 피드백'));
     const list=make('ul');for(const point of response.feedback.slice(0,3))list.append(make('li','',point));feedback.append(list);message.textContent='';
    }
   }catch(error){if(still())message.textContent=error.message||'분석을 완료하지 못했습니다. 다시 시도해 주세요.';}
   finally{busy=false;if(still())paint();}
  }
  transcribe.onclick=()=>void run('transcribe');suggest.onclick=()=>void run('suggest');
  actions.append(transcribe,suggest);item.append(audio,transcriptLabel,actions,message,feedback);paint();return paint;
 }
 function review(){
  releaseCapture();clearOverallTimer();show('review');status();ui.Recordings.replaceChildren();
  const completed=results.filter(Boolean).length,token=session;let enabled=false;const paints=[];
  ui.Summary.textContent=completed+' / '+questions.length+'문항 녹음 완료';ui.ReviewGoal.textContent='목표 · '+goalLabel();ui.AIStatus.textContent=completed?'AI 이용 가능 여부 확인 중…':'';
  questions.forEach((q,i)=>{
   const item=make('details','speaking-review-item'),summary=make('summary','',(i+1)+'. '+q.type+(results[i]?' · 녹음 있음':' · 미응답'));
   item.append(summary,make('p','',q.prompt),make('p','tiny',q.hint));
   if(results[i])paints.push(addAnalysis(item,q,i,results[i],token,()=>enabled));
   ui.Recordings.append(item);
  });
  if(completed)api('studio/speaking-feedback').then(response=>{if(!current(token)||phase!=='review')return;enabled=response.enabled===true;ui.AIStatus.textContent=enabled?'':'AI 분석 서비스가 아직 활성화되지 않았습니다.';paints.forEach(paint=>paint());}).catch(()=>{if(current(token))ui.AIStatus.textContent='AI 서비스 연결을 확인할 수 없습니다.';});
 }
 ui.Start.onclick=()=>{
  if(!active())return;
  if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder){status('이 브라우저에서는 마이크 녹음을 지원하지 않습니다. HTTPS 및 마이크 설정을 확인해 주세요.');return;}
  if(exam==='toss'&&!ui.TossGoal.value){status('목표 점수를 선택해 주세요.');return;}
  const selectedGoal=ui.TossGoal.value;cleanup();owner=String(student.id);
  if(exam==='opic')renderSurvey();else{goal=selectedGoal;beginExam();}
 };
 ui.SurveyBack.onclick=()=>{if(surveyIndex===0){cleanup();return;}surveyIndex--;renderSurvey();};
 ui.SurveyNext.onclick=()=>{if(!(answers[surveyIndex]||[]).length)return;if(surveyIndex===data.survey.length-1)renderAssessment();else{surveyIndex++;renderSurvey();}};
 ui.AssessmentBack.onclick=()=>{surveyIndex=data.survey.length-1;renderSurvey();};
 ui.OpicGoal.onchange=()=>{ui.AssessmentNext.disabled=!level||!ui.OpicGoal.value;};
 ui.AssessmentNext.onclick=()=>{if(!level||!ui.OpicGoal.value)return;goal=ui.OpicGoal.value;renderOrientation();};
 ui.OrientationBack.onclick=()=>{stopSpeech();renderAssessment();};
 ui.SampleListen.onclick=()=>speak('What do you like to do in your free time?',ui.SampleListen);
 ui.SampleMic.onclick=async()=>{
  if(!ownsSession()||phase!=='orientation')return;
  const token=session;ui.SampleMic.disabled=true;status('마이크 권한 확인 중…');
  try{const stream=await navigator.mediaDevices.getUserMedia({audio:true});stream.getTracks().forEach(track=>track.stop());if(current(token)&&phase==='orientation')status('마이크를 사용할 수 있습니다.');}
  catch{if(current(token)&&phase==='orientation')status('마이크 권한을 확인해 주세요.');}
  finally{ui.SampleMic.disabled=false;}
 };
 ui.BeginExam.onclick=()=>{if(!ownsSession())return;stopSpeech();beginExam();};
 ui.Advance.onclick=()=>{if(!ownsSession())return;if(phase==='ready')beginQuestion();else if(phase==='reading'){clearTimer();beginPreparation();}else if(phase==='prepare'||phase==='error')void record();else if(phase==='recording')finishRecording();};
 ui.Listen.onclick=()=>{if(phase==='ready'){const q=question(),text=q.listen||q.prompt;speak(q.repeat===2?text+' '+text:text,ui.Listen);}};
 ui.Skip.onclick=()=>{if(ownsSession()&&['ready','reading','prepare','error'].includes(phase)){++session;next();}};
 ui.Exit.onclick=()=>{if(confirm('연습을 종료하면 현재 녹음과 결과가 삭제됩니다. 종료할까요?'))cleanup();};
 ui.Restart.onclick=()=>{if(confirm('현재 녹음과 결과를 삭제하고 새 연습을 시작할까요?'))cleanup();};
 window.addEventListener('pagehide',cleanup);
 document.addEventListener('visibilitychange',()=>{
  if(!document.hidden||!['ready','reading','prepare','recording','finishing','error'].includes(phase))return;
  ++session;releaseCapture();renderQuestion();status('화면이 전환되어 현재 문항이 중단되었습니다. 다시 시작해 주세요.');
 });
 for(const id of ['studentLogout','teacherLogout'])document.getElementById(id)?.addEventListener('click',cleanup);
 window.studioSpeakingSimulation=Object.freeze({sync});
})();
