// Existing learning routes and study dialogs remain authoritative.
// No private search results are stored in browser persistence.
(function(){
 const host=document.getElementById('learningInsights'),actions=document.getElementById('myProgressDetails');
 if(!host||!actions)return;
 const notebookLabels={vocab:'단어장',mistake:'오답노트',scrap:'스크랩',my_note:'내 노트'};
 const metric=(label,value)=>{const item=make('div','insight-metric');item.append(make('span','tiny',label),make('strong','',String(value)));return item};
 const addMetrics=(parent,values)=>{const grid=make('div','insight-metrics');for(const [key,value] of values)grid.append(metric(key,value));parent.append(grid)};
 const heading=(parent,text,icon)=>{const title=make('h3','',text);if(icon)title.dataset.actionIcon=icon;parent.append(title)};
 let savedExams,assignments,requestedExam=null;
 const searchOpen=document.getElementById('learningSearchOpen');
 function clear(){
  assignments?.remove();assignments=null;savedExams?.remove();savedExams=null;
  host.replaceChildren();actions.replaceChildren();actions.hidden=true;host.hidden=true;
  searchOpen.hidden=true;searchOpen.onclick=null;
 }
 // Bound to the member whose overview it is.
 function bindSearch(){
  if(!studioLearningInteractive())return;
  const owner=qaIdentity();
  searchOpen.onclick=()=>{if(owner===qaIdentity()&&canUseVocabulary()&&studioLearningInteractive())search()};searchOpen.hidden=false;
 }
 function weekPanel(week,studentMode){
  const details=make('details',studentMode?'insight-detail insight-week-report':'insight-detail'),summary=make('summary','',studentMode?'최근 7일 학습 기록':'최근 7일 학습 리포트');
  summary.dataset.actionIcon='report';details.append(summary);
  addMetrics(details,[...(!studentMode?[['학습한 날',week.total.active_days+'일']]:[]),['수업 시간',week.total.minutes+'분'],['읽기',week.total.read+'회'],['듣기',week.total.listen+'회'],['따라 읽기',week.total.shadow+'회'],...(week.total.homework?[['숙제',week.total.homework+'회']]:[])]);
  const table=make('div','insight-days');for(const d of week.days){const row=make('div','insight-day');row.append(make('span','',d.date.slice(5)),make('span','',d.lessons?d.minutes+'분 수업':'—'),make('span','',d.read+' 읽기 · '+d.listen+' 듣기 · '+d.shadow+' 쉐도잉'+(d.homework?' · '+d.homework+' 숙제':'')+(studentMode?' · '+d.write+' 일기':'')));table.append(row)}details.append(table);
  details.append(make('p','tiny','수업 시간과 Greenhouse에 기록된 활동 횟수입니다.'));return details;
 }
 function nextCard(data){
  const box=make('section','insight-next');const next=data.next_lesson;
  heading(box,'다음 수업','calendar');
  if(next){box.append(make('strong','',next.date+' · '+next.start+'–'+next.end),make('span','tiny',next.duration+'분'));
  }else box.append(make('p','tiny','예정된 수업이 없습니다.'));
  return box;
 }
 // Use the same owner-checked destinations as search. The dashboard never loads the documents.
 function continueLearning({document:doc,journal}={}){
  if(!studioLearningInteractive()||!doc&&!journal)return;
  const owner=qaIdentity(),buttons=make('div');
  const add=(kind,id,label,detail)=>{
   const control=button('','secondary',()=>{
    if(owner===qaIdentity()&&canUseVocabulary()&&studioLearningInteractive())openResult({kind,id});
   });
   control.dataset.resume=kind;control.title=detail;
   control.append(make('span','',label),make('span','tiny',detail));buttons.append(control);
  };
  if(doc)add('document',doc.id,'이어서 읽기',doc.name);
  if(journal)add('journal',journal,'일기 이어 쓰기',journal.slice(0,10));
  host.setAttribute('aria-label','이어서 학습하기');
  heading(host,'Continue Learning','book');host.append(buttons);
  document.getElementById('todayLearning').after(host);host.hidden=false;
 }
 function paint(data){
  clear();if(!data||!canUseVocabulary())return;
  bindSearch();continueLearning(data.continue_learning);
  const d=data.insights;if(!d)return;
  // The separate daily-goals editor is retired; tasks are the single planning surface.
  if(d.week)actions.append(weekPanel(d.week,true));
  exams(data);
  if(typeof speakingProgress==='function'&&!local&&student?.id&&studioLearningInteractive()){
   const pending=assignments=make('div'),owner=student.id;
   document.getElementById('todayLearning').after(pending);
   const valid=()=>pending.isConnected&&student?.id===owner&&studioLearningInteractive();
   studioSpeakingKit().then(view=>{
    if(valid())return view.inbox(pending,speakingStudentPorts(view,owner,valid));
   }).catch(()=>{});
  }
 }
 // Saved attempts span all periods. Members without a saved mock exam see no empty section.
 function exams(data){
  const show=!!data.has_speaking_results&&typeof speakingProgress==='function'&&!local&&!!student?.id&&studioLearningInteractive();
  if(!show){savedExams?.remove();savedExams=null;return}
  if(!savedExams?.isConnected){
   savedExams=speakingProgress(student.id);document.getElementById('myProgressReports').append(savedExams);
  }
  if(requestedExam?.owner===student.id)savedExams.openAttempt(requestedExam.attempt);
  requestedExam=null;
  if(window.studioOpenMockResult){
   window.studioOpenMockResult=false;savedExams.open=true;savedExams.scrollIntoView({block:'start'});
  }
 }
 // Opening My Learning repaints this section. The next paint opens the requested report.
 window.requestSavedExam=attempt=>{requestedExam=student?.id&&attempt?{owner:student.id,attempt}:null;};
 function openInsight(title,mode){
  if(!canUseVocabulary()||local||!studioLearningInteractive())return;
  const identity=qaIdentity(),epoch=learningOpen(title,mode,'',{compact:true});
  return ()=>epoch===learningEpoch&&identity===qaIdentity()&&learningDialog.open;
 }
 // ☰ passes what was typed there, so the answer is already on its way.
 function search(asked=''){
  const current=openInsight('나의 학습 검색','search');
  if(!current)return;
  const form=make('form','insight-search-form'),input=make('input'),go=submitButton('검색');
  input.type='search';input.required=true;input.minLength=2;input.maxLength=100;
  input.title='단어 · 일기 · 수업 일지 · 자료 · 문서';
  input.placeholder='두 글자 이상 입력';
  input.setAttribute('aria-description',input.title);
  input.setAttribute('aria-label','학습 검색어');
  go.title='검색';go.setAttribute('aria-label','검색');go.dataset.actionIcon='search';
  form.append(input,go);
  const status=make('p','tiny'),results=make('div','insight-search-results');
  status.setAttribute('role','status');
  learningBody.append(form,status,results);
  let request=0;
  input.oninput=()=>{
   request++;go.disabled=false;
   status.textContent='';results.replaceChildren();
  };
  form.onsubmit=async event=>{
   event.preventDefault();
   if(go.disabled||!current())return;
   const q=input.value.trim();
   if(q.length<2){status.textContent='두 글자 이상 입력해 주세요.';input.focus();return}
   const id=++request;
   const active=()=>id===request&&current();
   go.disabled=true;status.textContent='검색 중…';results.replaceChildren();
   try{
    const {items}=await api('learning/search?q='+encodeURIComponent(q));
    if(!active())return;
    status.textContent=items.length?items.length+'개 결과 · 항목 유형별 최대 8개':'검색 결과가 없습니다.';
    for(const [kind,title] of [['journal',studioJournalLabels.diary],['notebook','My Notebook'],['note','수업 일지'],['lesson_material','수업 자료'],['document','Reader']]){
     const matches=items.filter(r=>kind==='notebook'?Object.hasOwn(notebookLabels,r.kind):r.kind===kind);
     if(!matches.length)continue;
     const group=make('section','insight-search-group');
     group.append(make('h3','',title+' · '+matches.length));
     for(const r of matches){
      const row=button('','secondary insight-search-row',()=>{if(active()){learningDialog.close();openResult(r)}});
      const detail=kind==='notebook'?notebookLabels[r.kind]+' · '+r.detail:r.detail;
      row.append(make('strong','',r.title),make('span','',detail));
      group.append(row);
     }
     results.append(group);
    }
   }catch(err){if(active())status.textContent=err.message}
   finally{if(active())go.disabled=false}
  };
  if(typeof asked==='string'&&asked.trim().length>1){input.value=asked.trim().slice(0,100);form.requestSubmit()}else input.focus();
 }
 function openResult(r){
  switch(r.kind){
   case 'document':view('teacherReaderPage',false,{resumeReader:r.id});break;
   case 'journal':view('studentJournalPage',false,{journalPane:'entry:'+r.id});break;
   case 'lesson_material':void openMaterials('',r.id);break;
   case 'note':void showLessonNote(r.booking,r.date||'',{noteId:r.id});break;
   case 'my_note':window.studioNotes?.open(r.id);break;
   case 'mistake':activateMyLessonTab('vocab');void openMyMistakes(r.id);break;
   case 'scrap':
   case 'vocab':{
    activateMyLessonTab('vocab');
    selectNotebookPane(r.kind);
    if(r.kind==='scrap')$('#scrapSource').value='all';
    else{vocabularyRecall='off'}
    $('#'+r.kind+'Month').value='all';
    const field=$('#'+r.kind+'Search');
    field.value=r.title;
    field.dispatchEvent(new Event('input'));
    field.focus();
    break;
   }
  }
 }
 async function review(initialStage=null,initialMonth='all'){
  const current=openInsight('단어장 복습','practice');
  if(!current)return;
  const status=make('p','tiny'),card=make('section','card insight-review-card'),tracker=make('div');
  const period=make('div','review-period-controls'),monthSelect=reviewMonthSelect(value=>{if(busy||!current())return;month=value;tracker.replaceChildren();card.replaceChildren();reset.hidden=true;status.textContent='불러오는 중…';void load(stage,0)});
  period.append(monthSelect);period.hidden=true;
  const reset=button('All Steps','secondary',()=>load(null,0));reset.hidden=true;
  status.setAttribute('role','status');learningBody.append(period,tracker,reset,status,card);
  let busy=false,stage=initialStage,offset=0,month=initialMonth,gain=null;
  const endpoint=()=>{const params=new URLSearchParams();if(stage!==null){params.set('stage',stage);params.set('offset',offset)}if(month!=='all')params.set('month',month);return 'learning/vocab-review'+(params.size?'?'+params:'')};
  async function load(next,position){
   if(busy||!current())return;busy=true;monthSelect.disabled=true;stage=next;offset=position;
   try{show(await api(endpoint()))}catch(e){if(current())status.textContent=e.message}finally{busy=false;monthSelect.disabled=false}
  }
  function show(data,reviewed=false){
   if(!current())return;
   paintReviewMonths(monthSelect,data.months,month);period.hidden=false;
   const focused=tracker.contains(document.activeElement);tracker.replaceChildren(reviewStageTracker(data.stages,index=>void load(index,0),stage));
   if(focused&&stage!==null)tracker.querySelector('[data-review-stage="'+stage+'"]').focus();
   reset.hidden=stage===null;card.replaceChildren();status.textContent='오늘 복습할 표현 '+data.due+'개';
   const rows=stage===null?data.items.slice(0,1):data.items;
   if(!rows.length){
    const completed=stage===null&&reviewed&&data.due===0;
    const message=stage!==null?'이 단계의 표현이 없어요.':completed?'오늘의 복습을 완료했습니다.':month!=='all'?'선택한 기간에 복습할 표현이 없어요.':studioLearningPrompts.review;
    if(stage===null)status.textContent='';
    card.append(learningContentState(completed?'success':'empty',message));
    // The first answer of the day watered the plant; it is shown once the review is over.
    if(completed){void StudioFlow.moment(gain);gain=null}
    return
   }
   for(const r of rows){
    const item=make('section','vocab-review-item');
    item.append(make('p','tiny',mistakeReviewStageLabel(r.review_stage)+(r.review_stage===4?'':r.due?' · 오늘 복습':' · 다음 복습 '+r.next_review)),make('h3','',r.expression));
    const reveal=button('뜻 확인','primary',()=>{
     reveal.remove();item.append(make('p','insight-answer',r.meaning||'단어장에 뜻을 아직 저장하지 않았어요.'));
     if(!r.due)return;
     const actions=make('div','board-actions');for(const [label,remembered] of [['다시 연습',false],['기억했어요',true]])actions.append(button(label,remembered?'primary':'secondary',async()=>{
      if(busy||!current())return;busy=true;monthSelect.disabled=true;try{const data=await api(endpoint(),{id:r.id,stage:r.stage,remembered});gain||=data.gain;if(current()){if(offset&&offset>=data.total){offset=Math.max(0,offset-20);show(await api(endpoint()),true)}else show(data,true);if(currentStudioView==='myLessons')void refreshLearningOverview()}}
      catch(e){if(current())status.textContent=e.message}finally{busy=false;monthSelect.disabled=false}
     }));item.append(actions);
    });item.append(reveal);card.append(item);
   }
   if(stage!==null&&(offset||offset+20<data.total)){
    const pager=make('div','board-actions');if(offset)pager.append(button('이전','secondary',()=>load(stage,Math.max(0,offset-20))));
    if(offset+20<data.total)pager.append(button('다음','secondary',()=>load(stage,offset+20)));card.append(pager);
   }
  }
  await load(initialStage,0);
 }

 function teacherSummary(parent,data,owner){
  if(!data.insights||qaIdentity()!=='teacher')return;
  const d=data.insights,box=make('section','insight-teacher');heading(box,'수업 준비','todo');box.append(nextCard(d),weekPanel(d.week,false));
  if(d.last_note){const n=d.last_note,section=make('section','insight-next');heading(section,'최근 수업 일지','note');section.append(make('strong','',(n.date||'')+' · '+(n.title||'수업 일지')));if(n.materials)section.append(make('p','','교재: '+n.materials));if(n.homework)section.append(make('p','','숙제: '+n.homework));box.append(section)}
  const notes=data.items.filter(r=>r.kind==='vocab'&&r.expression).slice(0,10);
  if(notes.length){const build=button('복습 자료 만들기','secondary',()=>{
    if(!isManagedStudent(owner)||!box.isConnected)return;
    const old=box.querySelector('.insight-worksheet');if(old){old.remove();return}
    const sheet=make('section','insight-worksheet');heading(sheet,'복습 연습','repeat');const text=make('textarea');text.rows=10;text.value=notes.map((n,i)=>(i+1)+'. '+n.expression+'\n   뜻: '+(n.meaning||'직접 설명해 보세요.')+'\n   예문을 하나 작성해 보세요.').join('\n\n');text.setAttribute('aria-label','편집할 복습 자료');sheet.append(text,button('복사','secondary',async()=>{try{await copyStudioText(text.value);if(sheet.isConnected)status.textContent='복사했습니다.'}catch{status.textContent='내용을 선택하여 복사해 주세요.'}}));const status=make('p','tiny');sheet.append(status);box.append(sheet);
   });box.append(build)}
  parent.append(box);
 }
 window.StudioLearningInsights=Object.freeze({paint,clear,exams,teacherSummary,review,search});
})();
