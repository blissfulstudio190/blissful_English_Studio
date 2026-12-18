// Existing learning routes and study dialogs remain authoritative.
// No private search results are stored in browser persistence.
(function(){
 const host=document.getElementById('learningInsights'),quick=document.getElementById('learningQuickActions'),actions=document.getElementById('learningGoalActions');
 if(!host||!quick||!actions)return;
 let generation=0;
 const labels={read:'읽기',listen:'듣기',write:'일기',shadow:'따라 읽기'};
 const kindLabels={note:'수업 일지',lesson_material:'수업 자료',journal:'일기',vocab:'단어장',document:'문서함'};
 const node=(tag,cls='',value='')=>make(tag,cls,value);
 const metric=(label,value)=>{const item=node('div','insight-metric');item.append(node('span','tiny',label),node('strong','',String(value)));return item};
 const addMetrics=(parent,values)=>{const grid=node('div','insight-metrics');for(const [key,value] of values)grid.append(metric(key,value));parent.append(grid)};
 const heading=(parent,text,icon)=>{const title=node('h3','',text);if(icon)title.dataset.actionIcon=icon;parent.append(title)};
 function updateTaskGoals(items=[]){
  for(const el of host.querySelectorAll('[data-goal-task-count]')){
   const linked=items.filter(x=>x.note_id&&x.goal===el.dataset.goalTaskCount);
   el.hidden=!linked.length;el.textContent=linked.filter(x=>x.done).length+' / '+linked.length+' homework tasks';
  }
 }
 const clear=()=>{generation++;host.replaceChildren();actions.querySelectorAll(':scope > .insight-detail').forEach(el=>el.remove());host.hidden=true;quick.replaceChildren();quick.hidden=true};
 function weekPanel(week,studentMode){
  const details=node('details',studentMode?'insight-detail insight-week-report':'insight-detail'),summary=node('summary','','최근 7일 학습 리포트');
  summary.dataset.actionIcon='report';if(studentMode){summary.textContent='7일 리포트';summary.title='최근 7일 학습 리포트';summary.setAttribute('aria-label','최근 7일 학습 리포트')}details.append(summary);
  addMetrics(details,[['학습한 날',week.total.active_days+'일'],['수업 시간',week.total.minutes+'분'],['읽기',week.total.read+'회'],['듣기',week.total.listen+'회'],['따라 읽기',week.total.shadow+'회'],...(week.total.homework?[['숙제',week.total.homework+'회']]:[]),...(studentMode?[['일기',week.total.write+'편']]:[])]);
  const table=node('div','insight-days');for(const d of week.days){const row=node('div','insight-day');row.append(node('span','',d.date.slice(5)),node('span','',d.lessons?d.minutes+'분 수업':'—'),node('span','',d.read+' 읽기 · '+d.listen+' 듣기 · '+d.shadow+' 쉐도잉'+(d.homework?' · '+d.homework+' 숙제':'')+(studentMode?' · '+d.write+' 일기':'')));table.append(row)}details.append(table);
  details.append(node('p','tiny','수업 시간과 학습 정원에 기록된 활동 횟수입니다. 실제 개인 학습 시간을 추정하지 않습니다.'));return details;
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
  const identity=qaIdentity(),version=generation,current=()=>version===generation&&identity===qaIdentity()&&currentStudioView==='myLessons';
  host.hidden=false;
  const goalsBox=node('section','insight-goals');heading(goalsBox,'오늘의 학습 목표','target');const counts=node('div','insight-metrics');goalsBox.append(counts);
  let goals={shadow:0,...d.goals};
  const progress=()=>{counts.replaceChildren();for(const key of ['read','listen','shadow','write']){
    if(!goals[key])continue;
    const card=metric(labels[key],d.today_counts[key]+' / '+goals[key]);
    const bar=node('progress');bar.max=goals[key];bar.value=Math.min(goals[key],d.today_counts[key]);bar.setAttribute('aria-label',labels[key]+' 목표 진행률');const tasks=node('span','tiny');tasks.dataset.goalTaskCount=key;tasks.hidden=true;card.append(bar,tasks);counts.append(card);
   }if(!counts.children.length)counts.append(node('p','tiny','설정한 목표가 없습니다.'))};
  progress();updateTaskGoals(data.tasks);
  const details=node('details','insight-detail'),form=node('form','insight-goal-form'),msg=node('p','tiny');msg.setAttribute('role','status');
  const summary=node('summary','','목표 수정');summary.dataset.actionIcon='edit';details.append(summary);const fields={};
  for(const key of ['read','listen','shadow','write']){const label=node('label','',labels[key]),input=node('input');input.type='number';input.min='0';input.max='10';input.step='1';input.required=true;input.value=goals[key];fields[key]=input;label.append(input);form.append(label)}
  const save=node('button','primary','저장');save.type='submit';form.append(save);
  form.onsubmit=async e=>{e.preventDefault();if(!current()||save.disabled)return;save.disabled=true;try{const r=await api('learning/goals',Object.fromEntries(Object.entries(fields).map(([k,v])=>[k,Number(v.value)])));if(!current())return;goals=r.goals;progress();updateTaskGoals(data.tasks);msg.textContent='저장했습니다.'}catch(e){if(current())msg.textContent=e.message}finally{save.disabled=false}};
  details.append(form,msg);actions.prepend(details,weekPanel(d.week,true));host.append(goalsBox);
  const reviewButton=button('단어장 복습 · '+d.vocab_due,'secondary',review),searchButton=button('내 학습 검색','secondary',search);
  reviewButton.dataset.actionIcon='repeat';searchButton.dataset.actionIcon='search';quick.append(reviewButton,searchButton);
  quick.hidden=false;
 }
 function search(){
  const identity=qaIdentity();if(!canUseVocabulary()||local||window.studioStudentPreview)return;
  const epoch=learningOpen('나의 학습 검색','search'),current=()=>epoch===learningEpoch&&identity===qaIdentity()&&learningDialog.open;
  const form=node('form','insight-search-form'),input=node('input');input.type='search';input.required=true;input.minLength=2;input.maxLength=100;input.placeholder='단어 · 일기 · 수업 일지 · 자료 · 문서';input.setAttribute('aria-label','학습 검색어');const go=node('button','primary','검색');go.type='submit';form.append(input,go);
  const status=node('p','tiny'),results=node('div','insight-search-results');status.setAttribute('role','status');learningBody.append(form,status,results);
  let request=0;
  form.onsubmit=async e=>{e.preventDefault();const q=input.value.trim();if(q.length<2)return;const id=++request;go.disabled=true;status.textContent='검색 중…';results.replaceChildren();try{const data=await api('learning/search?q='+encodeURIComponent(q));if(id!==request||!current())return;
    status.textContent=data.items.length+'개 결과 · 항목 유형별 최대 8개';
    for(const [kind,title] of [['journal','My Journal'],['notebook','My Notebook'],['note','수업 일지'],['lesson_material','수업 자료'],['document','Reader']]){
     const matches=data.items.filter(r=>kind==='notebook'?['vocab','mistake','scrap'].includes(r.kind):r.kind===kind);if(!matches.length)continue;
     const group=node('section','insight-search-group');group.append(node('h3','',title+' · '+matches.length));
     for(const r of matches){const row=button('','secondary insight-search-row',()=>{if(current())openResult(r)});row.append(node('strong','',r.title),node('span','',kind==='notebook'?({'vocab':'단어장','mistake':'오답노트','scrap':'스크랩'}[r.kind])+' · '+r.detail:r.detail));group.append(row)}results.append(group)
    }
    if(!data.items.length)results.append(node('p','tiny','검색 결과가 없습니다.'));
   }catch(e){if(current()&&id===request)status.textContent=e.message}finally{if(current()&&id===request)go.disabled=false}};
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
   case 'scrap':activateMyLessonTab('vocab');$('#scrapMonth').value='recent';$('#scrapSearch').value=r.title;$('#scrapSearch').dispatchEvent(new Event('input'));$('#scrapList').scrollIntoView({block:'nearest'});break;
   case 'vocab':activateMyLessonTab('vocab');$('#vocabMonth').value='recent';$('#vocabSearch').value=r.title;$('#vocabSearch').dispatchEvent(new Event('input'));break;
  }
 }
 async function review(){
  if(!canUseVocabulary()||local||window.studioStudentPreview)return;
  const identity=qaIdentity(),epoch=learningOpen('단어장 복습','practice'),current=()=>epoch===learningEpoch&&identity===qaIdentity()&&learningDialog.open;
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
 window.StudioLearningInsights=Object.freeze({paint,clear,updateTaskGoals,teacherSummary});
})();
