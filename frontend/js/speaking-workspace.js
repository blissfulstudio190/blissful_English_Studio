function mountSpeakingSummary(data,owner){
 const previous=$('#adminSpeakingSummary'),details=$('#adminStudentDetails'),person=rosterStudent(data,owner);
 if(!details||local||!admin||student||!person||person.invited_pending){
  previous?.remove();return;
 }
 if(previous?.dataset.owner===String(owner))return;
 previous?.remove();
 const summary=speakingProgress(owner,true);
 summary.id='adminSpeakingSummary';summary.dataset.owner=owner;
 summary.dataset.studentPane='overview';
 details.after(summary);
}
$('#teacherLogout').addEventListener('click',()=>$('#adminSpeakingSummary')?.remove());

// Shared summaries use the same labels and calculations in My Progress and the student directory.
function speakingProgress(owner,teacher=false){
 const box=make('details','insight-detail'),heading=make('summary','','모의고사 결과');
 if(!teacher)heading.dataset.actionIcon='clipboard';
 const body=make('div');box.append(heading,body);
 const valid=()=>box.isConnected&&box.open&&(teacher?isManagedStudent(owner):!admin&&student?.id===owner&&studioLearningInteractive());
 const labels={task:'문항 요구사항',grammar:'문법',vocabulary:'어휘',organization:'답변 구성',detail:'구체적 근거',transcript_match:'지문 일치'};
 let version=0,wanted=null,reopen='';
 function paint(rows){
  body.replaceChildren();
  if(!rows.length){body.append(make('p','tiny',teacher?'저장된 결과가 없습니다.':'시험 종료 후 결과를 저장하면 여기에 표시됩니다.'));return;}
  for(const exam of ['opic','toss']){
   const history=rows.filter(row=>row.exam===exam);
   if(!history.length)continue;
   const name=exam==='opic'?'OPIc':'TOEIC Speaking';
   const bands=history.filter(r=>r.band).slice(0,5).reverse().map(r=>r.band);
   body.append(make('h4','',name));
   const comparisons=make('div'),attempts=new Map();
   body.append(comparisons);
   const kit=studioSpeakingKit(true).then(view=>{
    if(!valid()||!comparisons.isConnected)return;
    const ports=teacher?null:speakingStudentPorts(view,owner,()=>valid()&&comparisons.isConnected);
    const chart=make('div');comparisons.append(chart);
    if(ports)void view.overview(chart,exam,history,ports,r=>{
     const row=attempts.get(r.attempt);if(row){row.open=true;row.scrollIntoView({block:'nearest'});}
    });
    view.compare(comparisons,history,ports);
    return {view,ports};
   }).catch(()=>{comparisons.textContent='비교 화면을 불러올 수 없습니다.';});
   if(bands.length)body.append(make('p','','답변 내용 기준 예상 범위 · '+bands.join(' → ')),make('p','tiny','공식 점수가 아니며 발음과 억양은 반영하지 않습니다.'));
   const groups=new Map(),grammar={article:'관사',tense:'시제',agreement:'주어와 동사의 일치',preposition:'전치사',plural:'단수·복수'};
   const recent=history.slice(0,5);
   for(const t of recent.flatMap(r=>r.tasks)){
    if(!t.assessed)continue;
    if(!groups.has(t.task))groups.set(t.task,{task:t.task,n:0,miss:0,details:new Map()});
    const g=groups.get(t.task);g.n++;
    if(t.issues.some(key=>['task','transcript_match'].includes(key)))g.miss++;
    for(const key of t.issues){
     const notes=key==='grammar'&&t.grammar?.length?t.grammar.map(tag=>grammar[tag]):[labels[key]];
     for(const note of notes)g.details.set(note,(g.details.get(note)||0)+1);
    }
   }
   const ranked=[...groups.values()].sort((a,b)=>b.miss/b.n-a.miss/a.n||b.n-a.n);
   const strong=ranked.find(g=>g.n>=2&&!g.miss);
   if(strong)body.append(make('p','','강점 · '+strong.task+' · 분석 '+strong.n+'문항 모두 과제 수행 관련 지적 없음'));
   const focus=ranked.find(g=>g.details.size);
   if(focus){
    const [category,count]=[...focus.details].sort((a,b)=>b[1]-a[1])[0];
    body.append(make('p','','최근 최대 5회 · '+focus.task+' · '+category+' '+count+'/'+focus.n+'문항'));
    if(teacher)body.append(make('p','','수업 제안 · '+focus.task+' 답변에서 '+category+' 점검하기'),make('p','','과제 제안 · '+focus.task+' 3문항 녹음 후 '+category+'에 집중해 다시 답하기'));
   }
   const trend=recent.slice().reverse().map(r=>r.tasks.filter(t=>t.assessed)).filter(list=>list.length)
    .map(list=>list.filter(t=>t.issues.includes('grammar')).length+'/'+list.length);
   if(trend.length)body.append(make('p','','문법 지적 문항 / 분석 문항 · '+trend.join(' → ')));
   for(const r of history){
    const row=make('details','insight-detail'),date=new Date(r.created*1000).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false});
    const n=r.tasks.filter(t=>t.recorded).length;
    row.append(make('summary','',date+' · '+(r.mode==='practice'?'연습':'실전')+' · '+n+'/'+r.tasks.length+'문항'+(r.band?' · '+r.band:'')));
    row.append(make('p','','목표 '+(r.goal||'미정')+' · 문항당 평균 녹음 '+Math.round(r.seconds/Math.max(1,n))+'초'));
    if(r.samples)row.append(make('p','','텍스트 '+r.samples+'문항 · 분당 약 '+r.wpm+'단어 · 서로 다른 단어 '+r.distinct+'/'+r.words+'개 · 추임새 '+r.fillers+'회'));
    if(r.audioSamples)row.append(make('p','','녹음 '+r.audioSamples+'문항 · 2초 이상 내부 묵음 약 '+r.pauses+'회'));
    const points=r.tasks.flatMap((t,i)=>t.issues.length?[(i+1)+'번 '+t.task+' · '+t.issues.map(k=>labels[k]).join(', ')]:[]);
    for(const point of points)row.append(make('p','',point));
    // Mock exam guests agreed that the teacher can open their recordings and answers.
    if(teacher&&r.archived&&(r.guest||String(owner).startsWith('mockguest_'))){
     const answers=make('div');row.append(answers);
     kit.then(module=>{
      if(module&&valid()&&answers.isConnected)module.view.answerView(answers,owner,r,valid,module.view.bridge(owner,valid,{teacher:true,readOnly:true}));
     }).catch(()=>{answers.textContent='답변을 불러올 수 없습니다.';});
    }
    if(!teacher){
     const tools=make('div','board-actions');
     if(r.archived){
      const answers=make('div');row.append(answers);
      kit.then(module=>{
       if(!module||!valid()||!answers.isConnected)return;
       const saved=module.view.answerView(answers,owner,r,valid,module.ports,history);
       if(wanted!==r.attempt)return;
       wanted=null;row.open=true;
       void saved.open().then(()=>{if(row.isConnected)row.scrollIntoView({block:'start'});});
      }).catch(()=>{answers.textContent='답변을 불러올 수 없습니다.';});
     }else row.append(make('p','tiny','요약만 저장된 기록입니다.'));
     if(r.guest&&r.archived&&r.tasks.some(t=>t.recorded&&!t.assessed&&t.task!=='Read aloud'))tools.append(finishGuestFeedback(r,row));
     tools.append(button('삭제','secondary',()=>{
      if(valid()&&confirm('이 결과와 저장한 녹음, 답변, 피드백을 삭제할까요? 수업 기록에서도 사라집니다.'))void load({action:'delete',attempt:r.attempt,account:owner});
     }));
     row.append(tools);
    }
    if(reopen?reopen===r.attempt:!teacher&&r.guest&&r===history[0])row.open=true;
    attempts.set(r.attempt,row);body.append(row);
   }
  }
 }
 // An exam taken before signing up keeps its answers, so the remaining feedback can be added here.
 function finishGuestFeedback(r,row){
  const note=make('p','tiny');note.setAttribute('role','status');row.append(note);
  const current=()=>valid()&&row.isConnected;
  const start=button('나머지 피드백','primary',async()=>{
   if(start.disabled||!current())return;
   start.disabled=true;
   let done=0,message='';
   try{
    if(!await requestStudyNotice('speaking',{preferRemember:true,current})||!current())return;
    const kit=await studioSpeakingKit(true),answers=await kit.bridge(owner,current).answers(r);
    const waiting=answers.flatMap((a,i)=>a.recorded&&a.transcript&&!a.suggested&&r.tasks[i].task!=='Read aloud'?[i]:[]);
    if(!waiting.length)message='텍스트로 변환된 답변이 없어요.';
    for(const position of waiting){
     if(!current())return;
     note.textContent='AI 피드백 작성 중… '+(done+1)+'/'+waiting.length;
     await api('studio/speaking-saved-feedback',{account:owner,attempt:r.attempt,position,consent:true});done++;
    }
   }catch(error){message=error.message;}
   finally{
    start.disabled=false;
    if(current()){if(done){reopen=r.attempt;await load();if(message)body.prepend(make('p','',message));}else note.textContent=message;}
   }
  });
  return start;
 }
 async function load(payload){
  const seq=++version;
  body.replaceChildren(make('p','tiny','불러오는 중…'));
  try{
   const response=await api('studio/speaking-results'+(teacher?'?owner='+encodeURIComponent(owner):''),payload);
   if(valid()&&version===seq&&(teacher||response.account===String(owner)))paint(response.rows);
  }catch{if(valid()&&version===seq)body.replaceChildren(make('p','','결과를 확인할 수 없습니다. 잠시 후 다시 열어 주세요.'));}
 }
 box.ontoggle=()=>{if(valid())void load();else{version++;body.replaceChildren();}};
 // A notice opens its own report. Setting open starts the usual load.
 box.openAttempt=attempt=>{wanted=attempt;if(box.open)void load();else box.open=true;};
 return box;
}

// A note is a separate, explicit text save. It never archives the recording or
// initiates analysis. Use the same attempt key before and after “결과 저장”.
function speakingNotebook({exam,mode,attempt},i,prompt,valid){
 if(!attempt||!canUseVocabulary()||window.studioStudentPreview)return;
 const origin={source_kind:'speaking',source_id:attempt,source_exam:exam,source_mode:mode,source_question:i+1};
 const mistakeOrigin={...origin,source_prompt:prompt};
 function actions(read=()=>({})){
  const row=make('div','notebook-quick-actions');
  row.setAttribute('role','group');row.setAttribute('aria-label',(i+1)+'번 노트');
  const available=()=>row.isConnected&&valid()&&canUseVocabulary()&&!window.studioStudentPreview;
  row.append(notebookDialogButton('vocab',()=>{
   if(available())openVocabularySaveDialog(read().word||'',null,origin);
  }),notebookDialogButton('mistake',()=>{
   if(!available())return;
   const {before='',after='',reason=''}=read();
   openMistakeSaveDialog(before,null,mistakeOrigin,{after:before===after?'':after,reason:reason.slice(0,1000)});
  }));
  return row;
 }
 return {origin:mistakeOrigin,actions,selection:roots=>notebookSelectionTools(roots,mistakeOrigin)};
}

// The saved question remains useful even if the learner never archived the
// session. Load the original answer only through the owner's private archive.
async function openSpeakingNotebookSource(item){
 if(!canUseVocabulary()||window.studioStudentPreview)return;
 const owner=String(student.id),i=item.source_question-1;
 const title=(item.source_exam==='opic'?'OPIc':'TOEIC Speaking')+' · '+item.source_question+'번';
 const dialog=make('dialog','studio-compact-dialog'),head=make('div','month'),body=make('div','sr-answers');
 const valid=()=>dialog.open&&canUseVocabulary()&&String(student?.id)===owner&&!window.studioStudentPreview;
 dialog.setAttribute('aria-label',title);
 head.append(make('h2','',title),button('닫기','secondary',()=>dialog.close()));
 const status=make('p','tiny','저장된 결과를 확인하고 있어요.');status.setAttribute('role','status');
 if(item.source_prompt)body.append(make('p','sr-question',item.source_prompt));
 body.append(status);dialog.append(head,body);showTemporaryDialog(dialog);
 try{
  const kit=await import('/static/speaking-kit/bridge.js');
  const ports=kit.bridge(owner,valid,{readOnly:true});
  const result=(await ports.results()).find(r=>r.attempt===item.source_id&&r.exam===item.source_exam&&r.mode===item.source_mode);
  if(!valid())return;
  if(!result?.archived||!result.tasks[i]){status.textContent='저장된 모의고사 결과가 없어요.';return;}
  const answer=(await ports.answers(result))[i];
  if(!valid())return;
  if(!answer)throw Error();
  body.replaceChildren(kit.reviewCard(result,i,answer,ports,true));
 }catch{if(valid())status.textContent='저장된 답변을 불러올 수 없어요.';}
}

// Studio integration boundary. Portable speaking widgets never receive global session objects.
function speakingStudentPorts(view,owner,valid){
 const check=()=>valid()&&String(student?.id)===String(owner)&&!admin&&studioLearningInteractive();
 const run=async options=>{
  if(!check())return;
  activateMyLessonTab('speaking',true);
  if(!window.studioSpeakingSimulation)await ensureSpeakingScripts();
  if(String(student?.id)!==String(owner)||!window.studioSpeakingSimulation)throw Error('연습 화면을 불러오지 못했습니다.');
  window.studioSpeakingSimulation.launch(options);
 };
 const passages=speakingPassages(check);
 return view.bridge(owner,check,{
  ...(window.studioSampleSession?{request:(path,data)=>api('studio/speaking-'+path,data)}:{}),
  refresh:()=>{if(check())void refreshLearningOverview();},
  practice:(exam,task,r,minutes)=>run({exam,task,r,minutes}),
  retry:(r,i,a)=>run({exam:r.exam,r,i,a}),
  notebook:(r,i,a)=>speakingNotebook(r,i,a.question,check),
  stop:passages.stop,
  passage:passages.mount,
  feedback:(text,kind)=>studioFeedbackList(text,{kind,separator:/\n+/})
 });
}
