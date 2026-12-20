// Existing learning routes and study dialogs remain authoritative.
// No private search results are stored in browser persistence.
(function(){
 const host=document.getElementById('learningInsights'),quick=document.getElementById('learningQuickActions'),actions=document.getElementById('myProgressDetails');
 if(!host||!quick||!actions)return;
 const notebookLabels={vocab:'단어장',mistake:'오답노트',scrap:'스크랩'};
 const node=(tag,cls='',value='')=>make(tag,cls,value);
 const metric=(label,value)=>{const item=node('div','insight-metric');item.append(node('span','tiny',label),node('strong','',String(value)));return item};
 const addMetrics=(parent,values)=>{const grid=node('div','insight-metrics');for(const [key,value] of values)grid.append(metric(key,value));parent.append(grid)};
 const heading=(parent,text,icon)=>{const title=node('h3','',text);if(icon)title.dataset.actionIcon=icon;parent.append(title)};
 let savedExams,assignments;
 const clear=()=>{assignments?.remove();assignments=null;savedExams?.remove();savedExams=null;host.replaceChildren();actions.replaceChildren();actions.hidden=true;host.hidden=true;quick.replaceChildren();quick.hidden=true};
 function weekPanel(week,studentMode){
  const details=node('details',studentMode?'insight-detail insight-week-report':'insight-detail'),summary=node('summary','','최근 7일 학습 리포트');
  summary.dataset.actionIcon='report';if(studentMode){summary.textContent='세부 내역';summary.title='최근 7일 학습 리포트';summary.setAttribute('aria-label','최근 7일 학습 세부 내역')}details.append(summary);
  addMetrics(details,[...(!studentMode?[['학습한 날',week.total.active_days+'일']]:[]),['수업 시간',week.total.minutes+'분'],['읽기',week.total.read+'회'],['듣기',week.total.listen+'회'],['따라 읽기',week.total.shadow+'회'],...(week.total.homework?[['숙제',week.total.homework+'회']]:[])]);
  const table=node('div','insight-days');for(const d of week.days){const row=node('div','insight-day');row.append(node('span','',d.date.slice(5)),node('span','',d.lessons?d.minutes+'분 수업':'—'),node('span','',d.read+' 읽기 · '+d.listen+' 듣기 · '+d.shadow+' 쉐도잉'+(d.homework?' · '+d.homework+' 숙제':'')+(studentMode?' · '+d.write+' 일기':'')));table.append(row)}details.append(table);
  details.append(node('p','tiny','수업 시간과 Garden에 기록된 활동 횟수입니다. 실제 개인 학습 시간을 추정하지 않습니다.'));return details;
 }
 function nextCard(data){
  const box=node('section','insight-next');const next=data.next_lesson;
  heading(box,'다음 수업','calendar');
  if(next){box.append(node('strong','',next.date+' · '+next.start+'–'+next.end),node('span','tiny',next.duration+'분'));
  }else box.append(node('p','tiny','예정된 수업이 없습니다.'));
  return box;
 }
 function paint(data){
  clear();const d=data?.insights;if(!d||!canUseVocabulary())return;
  // The separate daily-goals editor is retired; tasks are the single planning surface.
  if(d.week)actions.append(weekPanel(d.week,true));
  // Saved attempts span all periods. Keep them independent of the weekly report.
  if(typeof speakingProgress==='function'&&!local&&student?.id&&!window.studioStudentPreview){
   savedExams=speakingProgress(student.id);actions.after(savedExams);
   const pending=assignments=node('div'),owner=student.id;
   savedExams.before(pending);
   const valid=()=>pending.isConnected&&student?.id===owner&&!window.studioStudentPreview;
   import('/static/speaking-kit/bridge.js').then(view=>{
    if(valid())return view.inbox(pending,speakingStudentPorts(view,owner,valid));
   }).catch(()=>{});
  }
  const reviewButton=button('단어장 복습 · '+d.vocab_due,'secondary',review),searchButton=button('내 학습 검색','secondary',search);
  reviewButton.dataset.actionIcon='repeat';searchButton.dataset.actionIcon='search';quick.append(reviewButton,searchButton);
  quick.hidden=false;
 }
 function openInsight(title,mode){
  if(!canUseVocabulary()||local||window.studioStudentPreview)return;
  const identity=qaIdentity(),epoch=learningOpen(title,mode,'',{compact:true});
  return ()=>epoch===learningEpoch&&identity===qaIdentity()&&learningDialog.open;
 }
 function search(){
  const current=openInsight('나의 학습 검색','search');
  if(!current)return;
  const form=node('form','insight-search-form'),input=node('input'),go=submitButton('검색');
  input.type='search';input.required=true;input.minLength=2;input.maxLength=100;
  input.title='단어 · 일기 · 수업 일지 · 자료 · 문서';
  input.placeholder='두 글자 이상 입력';
  input.setAttribute('aria-description',input.title);
  input.setAttribute('aria-label','학습 검색어');
  go.title='검색';go.setAttribute('aria-label','검색');go.dataset.actionIcon='search';
  form.append(input,go);
  const status=node('p','tiny'),results=node('div','insight-search-results');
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
    for(const [kind,title] of [['journal','My Journal'],['notebook','My Notebook'],['note','수업 일지'],['lesson_material','수업 자료'],['document','Reader']]){
     const matches=items.filter(r=>kind==='notebook'?Object.hasOwn(notebookLabels,r.kind):r.kind===kind);
     if(!matches.length)continue;
     const group=node('section','insight-search-group');
     group.append(node('h3','',title+' · '+matches.length));
     for(const r of matches){
      const row=button('','secondary insight-search-row',()=>{if(active())openResult(r)});
      const detail=kind==='notebook'?notebookLabels[r.kind]+' · '+r.detail:r.detail;
      row.append(node('strong','',r.title),node('span','',detail));
      group.append(row);
     }
     results.append(group);
    }
   }catch(err){if(active())status.textContent=err.message}
   finally{if(active())go.disabled=false}
  };
  input.focus();
 }
 function openResult(r){
  learningDialog.close();
  switch(r.kind){
   case 'document':view('teacherReaderPage');void window.teacherReader?.openSaved(r.id);break;
   case 'journal':view('studentJournalPage',false,{journalPane:'entry:'+r.id});break;
   case 'lesson_material':void openMaterials('',r.id);break;
   case 'note':void showLessonNote(r.booking,r.date||'',{noteId:r.id});break;
   case 'mistake':activateMyLessonTab('vocab');void openMyMistakes(r.id);break;
   case 'scrap':
   case 'vocab':{
    activateMyLessonTab('vocab');
    selectNotebookPane(r.kind);
    if(r.kind==='scrap')$('#scrapSource').value='all';
    else{vocabularyReviewFilter='all';vocabularyRecall='off'}
    $('#'+r.kind+'Month').value='all';
    const field=$('#'+r.kind+'Search');
    field.value=r.title;
    field.dispatchEvent(new Event('input'));
    field.focus();
    break;
   }
  }
 }
 async function review(){
  const current=openInsight('단어장 복습','practice');
  if(!current)return;
  const status=node('p','tiny'),card=node('section','card insight-review-card');status.setAttribute('role','status');learningBody.append(status,card);
  let busy=false;
  function show(data){
   if(!current())return;card.replaceChildren();status.textContent='오늘 복습할 표현 '+data.due+'개';
   const r=data.items[0];if(!r){card.append(node('h3','','오늘의 복습을 완료했습니다.'),node('p','tiny','다음 복습일에 다시 확인해 주세요.'));return}
   card.append(node('p','tiny','복습 단계 '+(r.stage+1)),node('h3','',r.expression));
   const reveal=button('뜻 확인','primary',()=>{
    reveal.remove();card.append(node('p','insight-answer',r.meaning||'단어장에 뜻을 아직 저장하지 않았어요.'));
    const actions=node('div','board-actions');for(const [label,remembered] of [['다시 연습',false],['기억했어요',true]])actions.append(button(label,remembered?'primary':'secondary',async()=>{
      if(busy||!current())return;busy=true;try{const data=await api('learning/vocab-review',{id:r.id,stage:r.stage,remembered});if(current()){show(data);if(currentStudioView==='myLessons')void refreshLearningOverview()}}
      catch(e){if(current())status.textContent=e.message}finally{busy=false}
     }));card.append(actions);
   });card.append(reveal);
  }
  try{show(await api('learning/vocab-review'))}catch(e){if(current())status.textContent=e.message}
 }
 function teacherSummary(parent,data,owner){
  if(!data.insights||qaIdentity()!=='teacher')return;
  const d=data.insights,box=node('section','insight-teacher');heading(box,'수업 준비','todo');box.append(nextCard(d),weekPanel(d.week,false));
  if(d.last_note){const n=d.last_note,section=node('section','insight-next');heading(section,'최근 수업 일지','note');section.append(node('strong','',(n.date||'')+' · '+(n.title||'수업 일지')));if(n.materials)section.append(node('p','','교재: '+n.materials));if(n.homework)section.append(node('p','','숙제: '+n.homework));box.append(section)}
  const notes=data.items.filter(r=>r.kind==='vocab'&&r.expression).slice(0,10);
  if(notes.length){const build=button('저장 표현 복습 자료 만들기','secondary',()=>{
    if(qaIdentity()!=='teacher'||extraOwner!==owner||!box.isConnected)return;
    const old=box.querySelector('.insight-worksheet');if(old){old.remove();return}
    const sheet=node('section','insight-worksheet');heading(sheet,'복습 연습','repeat');const text=node('textarea');text.rows=10;text.value=notes.map((n,i)=>(i+1)+'. '+n.expression+'\n   뜻: '+(n.meaning||'직접 설명해 보세요.')+'\n   예문을 하나 작성해 보세요.').join('\n\n');text.setAttribute('aria-label','편집할 복습 자료');sheet.append(text,button('복사','secondary',async()=>{try{await navigator.clipboard.writeText(text.value);if(sheet.isConnected)status.textContent='복사했습니다.'}catch{status.textContent='내용을 선택하여 복사해 주세요.'}}));const status=node('p','tiny');sheet.append(status);box.append(sheet);
   });box.append(build)}
  parent.append(box);
 }
 window.StudioLearningInsights=Object.freeze({paint,clear,teacherSummary});
})();
