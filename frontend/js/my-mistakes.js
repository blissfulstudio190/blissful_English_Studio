async function openMyMistakes(onlyId='',initialStage='all',initialMonth='all'){
 if(!canUseVocabulary()||local)return;
 if(!studioLearningInteractive()){
  learningOpen('오답노트','practice');
  learningBody.append(learningContentState('empty',window.studioSelectedStudentPreview?'학생의 개인 복습 기록은 미리보기에 표시되지 않아요.':'샘플 화면에는 저장된 오답이 없어요.'));return;
 }
 const identity=qaIdentity(),epoch=learningOpen('오답노트','practice');
 await paintMyMistakes(learningBody,()=>epoch===learningEpoch&&identity===qaIdentity(),onlyId,initialStage,initialMonth);
}
// One list for both places: in My Notebook it opens on the page, from a review step or a search result in a dialog.
async function paintMyMistakes(host,current,onlyId='',initialStage='all',initialMonth='all'){
 const status=make('p','tiny','불러오는 중…'),list=make('div'),filters=make('div','mistake-review-tabs');
 let archive=initialStage==='4'?true:null,request=0,stage=initialStage,month=initialMonth;
 const tracker=make('div','mistake-stage-tracker'),reset=button('All Steps','secondary',()=>{stage='all';void paint()});
 const period=make('div','review-period-controls'),monthSelect=reviewMonthSelect(value=>{month=value;onlyId='';disposeInlineStudy(list);list.replaceChildren();tracker.replaceChildren();filters.hidden=true;status.textContent='불러오는 중…';void paint()});
 period.append(monthSelect);period.hidden=true;
 const reviewButton=button('복습','secondary',()=>switchList(false));
 const archiveButton=button('Archive','secondary',()=>switchList(true));
 filters.setAttribute('role','group');filters.setAttribute('aria-label','오답노트 목록');
 filters.append(reviewButton,archiveButton,reset);filters.hidden=true;reset.hidden=true;
 status.setAttribute('role','status');host.append(window.studioNoteBoards?.audience('mistake')||'',filters,period,tracker,status,list);
 function switchList(next){
  if(!current()||(archive===next&&!onlyId&&stage==='all'))return;
  onlyId='';archive=next;stage='all';
  void paint();
 }
 function chooseStage(index){
  onlyId='';stage=String(index);
  if(index===4)archive=true;
  void paint();
 }
 async function paint(){
  const sequence=++request;
  try{
   const data=await api('learning/mistakes'+(month==='all'?'':'?month='+encodeURIComponent(month)));if(!current()||sequence!==request)return;
   // Archive includes every saved item; selecting a stage also shows scheduled, not-yet-due items.
   const items=data.items.filter(x=>(!onlyId||x.id===onlyId)&&!studioDeletePending(x.id));
   const due=r=>!r.mastered&&r.next_review<=data.today;
   const active=items.filter(r=>!r.mastered&&(!r.archived||due(r)));
   if(archive===null)archive=!!onlyId&&!active.length&&!!items.length;
   const pool=archive?items:stage==='all'?active:items.filter(r=>!r.mastered);
   const results=pool.filter(r=>stage==='all'||String(r.review_stage)===stage),count=items.length;
   const counts=data.progress.stages;
   paintReviewMonths(monthSelect,data.months,month);period.hidden=false;
   const focused=tracker.contains(document.activeElement);
   tracker.replaceChildren(reviewStageTracker(counts,chooseStage,stage==='all'?null:Number(stage)));
   if(focused&&stage!=='all')tracker.querySelector('[data-review-stage=\"'+stage+'\"]').focus();
   reset.hidden=stage==='all';
   reviewButton.textContent='복습 '+active.length;
   archiveButton.textContent='Archive '+count;
   reviewButton.setAttribute('aria-pressed',String(!archive));
   archiveButton.setAttribute('aria-pressed',String(archive));
   filters.hidden=false;
   disposeInlineStudy(list);list.replaceChildren();
   status.textContent='';
   for(const r of results.sort((a,b)=>Number(!!a.mastered)-Number(!!b.mastered)||String(a.next_review).localeCompare(String(b.next_review)))){
    const row=make('section','card notebook-mistake-row'),header=make('div','notebook-practice-heading');
    const source=['vocab','mistake'].includes(r.source_kind)?'영작 연습':studioJournalLabels.diary;
    header.append(make('p','tiny',(r.manual?'':source+' · ')+r.source_day+' · '+(mistakeReviewStageName(r)+(r.mastered?'':' · '+(due(r)?'오늘 복습':'다음 복습 '+r.next_review)))));
    row.append(header);
    if(r.manual){
     row.append(notebookOriginLine(r));
     if(r.source_prompt)row.append(make('p','notebook-prompt',r.source_prompt));
    }
    for(const [kind,label,value] of [['before','Before Edit',r.before],['after','After Edit',r.after]]){
     if(!value)continue;
     const block=make('div','mistake-'+kind);
     block.append(make('span','tiny',label),make('p','mistake-expression',value));
     row.append(block);
    }
    const answer=row.querySelector('.mistake-after .mistake-expression');
    const practice=answer?notebookPractice('오답노트',answer):null;
    const actions=make('div','board-actions notebook-mistake-actions');
    const menu=make('details','notebook-mistake-menu'),summary=studioMoreControl(make('summary'),'오답노트 더보기','더보기'),options=make('div','notebook-mistake-options');
    menu.append(summary,options);
    const closeMenu=bindStudioDropdown(menu,options);
    function action(label,callback,style='secondary'){
     return button(label,style,async()=>{
      if(!current()||!row.isConnected||actions.hasAttribute('aria-busy'))return;
      if(menu.open)closeMenu(true);
      actions.setAttribute('aria-busy','true');
      try{await callback()}
      catch(e){if(current())status.textContent=e.message}
      finally{actions.removeAttribute('aria-busy')}
     });
    }
    if(due(r)){
     for(const [label,remembered] of [['다시 연습',false],['기억했어요',true]]){
      actions.append(action(label,async()=>{
       const {gain}=await api('learning/mistakes',{action:'review',id:r.id,remembered});
       void StudioFlow.moment(gain);
       if(current())await paint();
       if(currentStudioView==='myLessons')void refreshLearningOverview();
      }));
     }
    }
    if(r.manual)actions.append(action(r.after?'수정':'다듬기',()=>{
     openMistakeSaveDialog(r.before,()=>{
      if(current()&&row.isConnected)void paint();
     },r,{id:r.id,after:r.after,reason:r.explanation});
    }));
    if(r.after)options.append(notebookLabel(action('표현 저장',async()=>{
     if(r.after.length>200)throw Error('단어장은 200자 이하의 표현을 저장할 수 있어요. 이 문장은 오답노트에서 복습할 수 있습니다.');
     const saved=await api('studio/action',{action:'vocab_add',account:student.id,expression:r.after,
      meaning:(r.explanation||'').slice(0,1000),...(r.manual?notebookItemOrigin(r):{})});
     if(current())notebookSavedNotice('vocab',!!saved.already_saved);
    }),'vocab'));
    options.append(action('삭제',async()=>{
     const identity=qaIdentity();
     studioUndoableDelete(r.id,{
      paint:()=>{if(current())void paint()},
      commit:async()=>{
       if(identity!==qaIdentity())return;
       await api('learning/mistakes',{action:'delete',id:r.id});
       if(currentStudioView==='myLessons')void refreshLearningOverview();
      },
      failed:e=>{if(current())setStudioNotice(status,e.message,'error')}
     });
    },'danger'));
    actions.append(menu);
    if(practice)row.append(practice);
    if(r.explanation){
     const point=studioLearningPoint(r.manual?'Learning Points':'Learning Point');
     point.append(studioFeedbackNote(r.explanation,'mistake-learning-point',{learning:true}));row.append(point);
    }
    if(practice)attachExpressionWriting(row,practice.querySelector('.source-study-actions'),r,current,{kind:'mistake',practice});
    row.append(actions);list.append(row);
   }
   if(!results.length)list.append(learningContentState('empty',onlyId&&!count?'표현을 찾을 수 없어요.':stage!=='all'?'이 단계의 복습 항목이 없어요.':count?'복습할 표현이 없어요. 전체 기록은 Archive에서 볼 수 있어요.':month!=='all'?'선택한 기간에 저장된 복습 항목이 없어요.':studioLearningPrompts.review));
   pageStudentCards(list,5);
   list.querySelector('.student-compact-pager')?.addEventListener('click',()=>{for(const row of list.querySelectorAll('.notebook-mistake-row[hidden]'))row.querySelectorAll('.source-study-tools').forEach(tools=>tools.closePractice?.())});
  }catch(e){if(current()&&sequence===request)status.textContent=e.message}
 }
 await paint();
}
for(const label of document.querySelectorAll(':is(#notebookNavigation,#notesPanel) [data-notebook-label]'))notebookLabel(label,label.dataset.notebookLabel);
let mistakePane=0,mistakePaneOwner='';
function clearMistakePane(){
 const host=$('#mistakesCard');mistakePane++;mistakePaneOwner='';
 if(host){disposeInlineStudy(host);host.replaceChildren()}
}
function showMistakePane(){
 clearMistakePane();
 const host=$('#mistakesCard');if(!host||!canUseVocabulary()||local)return;
 if(!studioLearningInteractive()){
  host.append(learningContentState('empty',window.studioSelectedStudentPreview?'학생의 개인 복습 기록은 미리보기에 표시되지 않아요.':'샘플 화면에는 저장된 오답이 없어요.'));return;
 }
 const identity=mistakePaneOwner=qaIdentity(),turn=mistakePane;
 void paintMyMistakes(host,()=>turn===mistakePane&&identity===qaIdentity());
}
// Private notes never stay on the page after the account changes.
function syncMistakePane(){if(mistakePaneOwner&&mistakePaneOwner!==qaIdentity())clearMistakePane()}
function selectNotebookPane(pane){
 const root=$('#notesPanel'),panes=document.querySelectorAll('#notebookNavigation [data-notebook-pane]');if(!root||!panes.length)return;
 if(activeInlineStudy&&root.contains(activeInlineStudy))suspendInlineStudy();
 for(const control of panes){
  const selected=control.dataset.notebookPane===pane;
  control.setAttribute('aria-pressed',String(selected));
  document.getElementById(control.getAttribute('aria-controls')).hidden=!selected;
 }
 window.studioNotes?.paneChanged(pane);
 if(pane==='mistake')showMistakePane();else clearMistakePane();
}
for(const control of document.querySelectorAll('[data-notebook-pane]'))control.onclick=()=>{activateMyLessonTab('vocab');selectNotebookPane(control.dataset.notebookPane)};

