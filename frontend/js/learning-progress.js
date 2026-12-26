let learningOverviewSequence=0;
function clearLearningOverview(){parkInlineForm($('#learningTaskDeadlineDialog'));learningOverviewSequence++;progressSnapshot=null;window.StudioLearningInsights?.clear();window.StudioTenMinutes?.clear();for(const id of ['todayLearning','learningReferences','myProgressOverview','learningTasks'])$('#'+id).hidden=true;$('#learningTaskList').replaceChildren();$('#learningTaskText').value='';$('#learningTaskUrgent').checked=$('#learningTaskImportant').checked=false;setTaskDate('','');$('#learningTaskCategory').value='';$('#learningTaskRepeat').checked=false;syncTaskOptions('');$('#learningTaskDeadlineControl').open=false;$('#learningTaskDeadlineControl').classList.remove('has-date');$('#learningTaskDeadlineDialog').close();$('#learningTaskStatus').textContent='';$('#todayLearningList').replaceChildren();$('#learningReferenceList').replaceChildren();$('#myProgressList').replaceChildren();$('#reviewPathOverview').replaceChildren();$('#myProgressMoreList').replaceChildren();$('#learningOverviewStatus').textContent=''}
const homeworkGoalNames={read:'Reading',listen:'Listening',shadow:'Shadowing',write:'Writing'};
function homeworkAcceptControl(noteId, accepted=false){
 const host=make('div','homework-accept-control'),status=make('span','tiny'),identity=qaIdentity();
 const accept=button(studioTaskAddLabel,'secondary compact-action',async()=>{
  if(accept.disabled||!host.isConnected||identity!==qaIdentity())return;
  accept.disabled=true;
  try{const data=await api('learning/tasks',{action:'accept_homework',note_id:noteId});
   if(identity!==qaIdentity()||!host.isConnected)return;
   paint(true);if(currentStudioView==='myLessons')paintLearningTasks(data.items);
  }catch(e){if(identity===qaIdentity()&&host.isConnected){status.textContent=e.message;accept.disabled=false;}}
 });
 accept.title='To-do List에 숙제 추가';
 function paint(done){accept.hidden=done;status.textContent=done?'추가됨 ✓':'';}
 host.dataset.homeworkNoteId=noteId;host._paintAccepted=paint;host.setAttribute('role','group');host.setAttribute('aria-label','To-do List에 숙제 추가');status.setAttribute('role','status');host.append(accept,status);paint(accepted);return host;
}
let learningTaskBusy=false;
function paintLearningTasks(items=[]){
 parkInlineForm($('#learningTaskDeadlineDialog'));
 const linked=new Set(items.map(item=>item.note_id).filter(Boolean));document.querySelectorAll('[data-homework-note-id]').forEach(el=>el._paintAccepted?.(linked.has(el.dataset.homeworkNoteId)));
 const list=$('#learningTaskList'),open=list.querySelector('.learning-task-edit'),expanded=!!list.querySelector('.learning-task-overflow')?.open,showCompleted=!!list.querySelector('.learning-task-completed')?.open;
 // Another action on the list repaints it. Keep a text that is still being edited.
 const draft=open&&!open.readOnly?{id:open.closest('.learning-task-row').dataset.taskId,text:open.value}:null;let resume=null;
 const archived=x=>!!(x.done||x.expired);
 const doneCount=items.filter(x=>x.done).length,expiredCount=items.filter(x=>x.expired).length,pendingCount=items.length-doneCount-expiredCount,limit=5;
 list.replaceChildren();$('#learningTaskCount').textContent=expiredCount?doneCount+' / '+(items.length-expiredCount)+' Completed · '+expiredCount+' Expired':doneCount+' / '+items.length+' Completed';
 // A saved order wins over priority. A task added since then stays at the top until it is moved.
 const place=x=>x.position??-1;
 const sorted=items.slice().sort((a,b)=>Number(archived(a))-Number(archived(b))||place(a)-place(b)||Number(!!b.urgent)-Number(!!a.urgent)||Number(!!b.important)-Number(!!a.important)||(a.deadline||'9999-12-31').localeCompare(b.deadline||'9999-12-31'));
 const group=(cls,text,open)=>{
  const details=make('details',cls),summary=make('summary','learning-task-overflow-heading'),label=make('span','',text),chevron=make('span','learning-task-chevron');
  chevron.setAttribute('aria-hidden','true');summary.append(label,chevron);details.append(summary);details.open=open;return details;
 };
 const overflow=pendingCount>limit?group('learning-task-overflow','나머지 '+(pendingCount-limit)+'개',expanded):null;
 const completionOrder=x=>String(x.completed_at||(x.repeat_daily?today():''));
 const recentItems=items.filter(x=>x.done&&!x.expired).sort((a,b)=>completionOrder(b).localeCompare(completionOrder(a))).slice(0,3);
 const recentIds=new Set(recentItems.map(x=>x.id)),recent=recentItems.length?make('div','learning-task-recent'):null;
 if(recent)recent.append(make('p','learning-task-overflow-heading','Completed ('+doneCount+')'));
 const olderCount=doneCount+expiredCount-recentItems.length;
 const completed=olderCount?group('learning-task-completed',(expiredCount?(doneCount>recentItems.length?'Earlier completed & Expired':'Expired'):'Earlier completed')+' ('+olderCount+')',showCompleted):null;
 const recentRows=new Map();
 const pendingIds=sorted.filter(x=>!archived(x)).map(x=>x.id);
 let pendingIndex=0;
 for(const item of sorted){
  const row=make('div','learning-task-row'),label=make('label','learning-task-label'),check=make('input'),text=make('span','',item.text);check.type='checkbox';check.checked=!!item.done;label.append(check,text);row.classList.toggle('done',!!item.done);label.classList.toggle('task-long-text',String(item.text||'').length>36);
  const type=item.goal||item.category;if(type&&homeworkGoalNames[type])label.append(make('small','learning-task-deadline',homeworkGoalNames[type]));
  row.dataset.taskTone=item.expired?'expired':item.done?'complete':item.urgent?'urgent':item.important?'important':'normal';
  if(item.deadline){
   const overdue=!archived(item)&&item.deadline<today(),due=make('small','learning-task-deadline',item.deadline+(item.expired?' · Expired':item.done?' · Completed':overdue?' · Overdue':''));
   due.classList.toggle('overdue',overdue);label.append(due);
  }else if(archived(item))label.append(make('small','learning-task-deadline',item.expired?'Expired':'Completed'));
  check.onchange=async()=>{const done=check.checked;check.disabled=true;if(!await changeLearningTask({action:'check',id:item.id,done})){check.checked=!done;check.disabled=false}};
  const actions=make('div','learning-task-actions');
  actions.setAttribute('role','group');actions.setAttribute('aria-label','할 일 설정');
  const action=(name,icon,handler)=>{
   const control=button('','secondary compact-action learning-task-icon',handler);
   control.setAttribute('aria-label',name);control.title=name;
   const symbol=make('span');symbol.dataset.actionIcon=icon;symbol.setAttribute('aria-hidden','true');control.append(symbol);
   actions.append(control);return control;
  };
  row.append(label);
  if(!archived(item)&&pendingIds.length>1){
   const moves=make('div','learning-task-moves');moves.setAttribute('role','group');moves.setAttribute('aria-label','순서 변경');
   const index=pendingIds.indexOf(item.id);
   for(const [direction,step,name] of [['up',-1,'위로 이동'],['down',1,'아래로 이동']]){
    const move=action(name,'chevron-'+direction,()=>void moveLearningTask(pendingIds,index,step,limit));
    move.dataset.taskMove=direction;move.disabled=!pendingIds[index+step];moves.append(move);
   }
   row.append(moves);
  }
  for(const [key,name,icon] of [['urgent','Urgent','urgent'],['important','Important','star']]){
   const toggle=action(name,icon,async()=>{toggle.disabled=true;if(!await changeLearningTask({action:'priority',id:item.id,[key]:!item[key]}))toggle.disabled=false});
   toggle.classList.add('learning-task-priority-option');toggle.dataset.taskPriority=key;toggle.setAttribute('aria-pressed',String(!!item[key]));
  }
  const edit=action('수정','edit',()=>editLearningTask(item,row,edit));edit.dataset.taskEdit='';
  if(draft?.id===String(item.id))resume=()=>editLearningTask(item,row,edit,draft.text);
  const deadline=action(item.deadline?'마감일 변경':'마감일 설정','calendar',()=>openLearningTaskDeadline(item,deadline.closest('.learning-task-row')));
  deadline.title='학습 유형 · 반복 · 마감일 설정';
  deadline.classList.toggle('has-date',!!item.deadline);
  if(item.expired)action('Reopen','refresh',()=>void changeLearningTask({action:'reopen',id:item.id}));
  if(item.note_id)action('Open homework','note',()=>void showLessonNote('','',{noteId:item.note_id,homework:true}));
  action('삭제','trash',()=>void changeLearningTask({action:'delete',id:item.id}));
  row.dataset.taskId=item.id;row.append(actions);
  if(recentIds.has(item.id))recentRows.set(item.id,row);
  else (archived(item)?completed:pendingIndex++<limit?list:overflow).append(row);
 }
 if(overflow)list.append(overflow);
 if(recent){for(const item of recentItems)recent.append(recentRows.get(item.id));list.append(recent)}
 if(completed)list.append(completed);
 $('#learningTasks').hidden=false;
 resume?.();
}
function learningTaskEditButton(id){
 return [...document.querySelectorAll('#learningTaskList .learning-task-row')].find(el=>el.dataset.taskId===String(id))?.querySelector('[data-task-edit]');
}
// The text becomes a white field in the same place. Enter, the same button or a tap elsewhere saves; Escape cancels.
async function editLearningTask(item,row,control,draft=null){
 const open=document.querySelector('#learningTaskList .learning-task-edit');
 if(open){
  const same=row.contains(open);
  if(await open.commit(same)&&!same)learningTaskEditButton(item.id)?.click();
  return;
 }
 const text=row.querySelector('.learning-task-label>span'),field=make('textarea','learning-task-edit'),icon=control.querySelector('[data-action-icon]');
 const name=(label,symbol)=>{control.setAttribute('aria-label',label);control.title=label;icon.dataset.actionIcon=symbol};
 const resize=()=>{field.style.height='0px';field.style.height=field.scrollHeight+'px'};
 const outside=e=>{
  if(!field.isConnected){document.removeEventListener('pointerdown',outside,true);return}
  // Other to-do controls keep the text open, so their own tap is never lost to a save.
  if(e.target===field||e.target.closest?.('#learningTasks :is(button,input,select,summary,label,dialog)'))return;
  void field.commit();
 };
 const close=focus=>{
  document.removeEventListener('pointerdown',outside,true);field.replaceWith(text);name('수정','edit');
  if(focus)control.focus({preventScroll:true});
 };
 field.commit=async focus=>{
  const next=field.value.replace(/\s*\n\s*/g,' ').trim();
  if(field.readOnly)return false;
  if(!next||next===item.text){close(focus);return true}
  field.readOnly=true;
  if(!await changeLearningTask({action:'edit',id:item.id,text:next})){field.readOnly=false;return false}
  document.removeEventListener('pointerdown',outside,true);
  if(focus)learningTaskEditButton(item.id)?.focus({preventScroll:true});
  return true;
 };
 field.rows=1;field.maxLength=300;field.enterKeyHint='done';field.value=draft??item.text;field.setAttribute('aria-label','할 일 내용');
 field.oninput=resize;
 field.onkeydown=e=>{
  if(e.isComposing||!['Enter','Escape'].includes(e.key))return;
  e.preventDefault();e.stopPropagation();
  if(e.key==='Escape')close(true);else if(!e.repeat)void field.commit(true);
 };
 field.style.setProperty('font-weight',getComputedStyle(text).fontWeight,'important');
 text.replaceWith(field);name('저장','check');resize();
 document.addEventListener('pointerdown',outside,true);
 if(draft===null){field.focus({preventScroll:true});field.setSelectionRange(field.value.length,field.value.length)}
}
async function moveLearningTask(order,index,step,limit){
 const ids=order.slice(),id=ids[index];ids.splice(index,1);ids.splice(index+step,0,id);
 if(!await changeLearningTask({action:'reorder',ids}))return;
 const list=$('#learningTaskList'),overflow=list.querySelector('.learning-task-overflow');
 if(index+step>=limit&&overflow)overflow.open=true;
 const row=[...list.querySelectorAll('.learning-task-row')].find(el=>el.dataset.taskId===String(id));
 const moves=[...row?.querySelectorAll('[data-task-move]:not(:disabled)')||[]];
 (moves.find(el=>el.dataset.taskMove===(step<0?'up':'down'))||moves[0])?.focus();
}
// A new homework task starts with the next booked lesson as its due date.
function openLearningTaskForm(deadline=''){
 $('#learningTaskDisclosure').open=true;
 if(deadline&&!$('#learningTaskRepeat').checked){
  setTaskDate('',deadline);
  $('#learningTaskStatus').textContent='마감일을 다음 수업('+deadline+')로 설정했어요.';
 }
 $('#learningTaskText').scrollIntoView({block:'center'});$('#learningTaskText').focus({preventScroll:true});
}
function setTaskDate(suffix,value){
 $('#learningTaskDeadline'+suffix).value=value;paintTaskDate(suffix);
}
function paintTaskDate(suffix){
 const chosen=!!$('#learningTaskDeadline'+suffix).value;
 $('#learningTaskDeadlineClear'+suffix).hidden=!chosen;
 if(!suffix)$('#learningTaskDeadlineControl').classList.toggle('has-date',chosen);
}
// A click on an empty date starts from today and opens the calendar. A date already chosen or half typed stays.
function pickTaskDate(suffix){
 const date=$('#learningTaskDeadline'+suffix);
 if(date.disabled||date.validity.badInput)return;
 if(!date.value)setTaskDate(suffix,today());
 try{date.showPicker?.()}catch{} // The browser may only allow its own calendar button.
}
function syncTaskOptions(suffix){
 const repeat=$('#learningTaskRepeat'+suffix),date=$('#learningTaskDeadline'+suffix);
 date.disabled=repeat.checked;if(repeat.checked)setTaskDate(suffix,'');
}
function taskOptions(suffix){
 return {category:$('#learningTaskCategory'+suffix).value,repeat_daily:$('#learningTaskRepeat'+suffix).checked};
}
function openLearningTaskDeadline(item,row){
 const dialog=$('#learningTaskDeadlineDialog'),form=$('#learningTaskDeadlineEditForm'),field=$('#learningTaskDeadlineEdit');
 setTaskDate('Edit',item.deadline||'');$('#learningTaskCategoryEdit').value=item.category||'';$('#learningTaskRepeatEdit').disabled=!!item.note_id;$('#learningTaskRepeatEdit').checked=!!item.repeat_daily&&!item.note_id;syncTaskOptions('Edit');
 const save=async deadline=>{dialog.close();await changeLearningTask({action:'settings',id:item.id,deadline:deadline||null,...taskOptions('Edit')})};
 form.onsubmit=e=>{e.preventDefault();void save(field.value)};
 $('#learningTaskDeadlineRemove').onclick=()=>{field.value='';void save('')};
 $('#learningTaskDeadlineCancel').onclick=()=>dialog.close();
 parkInlineForm(dialog);openInlineForm(dialog,row);
}
async function changeLearningTask(data){
 if(learningTaskBusy||!canUseVocabulary()||local||!studioLearningInteractive())return false;
 const identity=qaIdentity(),seq=learningOverviewSequence,status=$('#learningTaskStatus');learningTaskBusy=true;
 const current=()=>identity===qaIdentity()&&seq===learningOverviewSequence&&currentStudioView==='myLessons';
 try{const r=await api('learning/tasks',data);if(!current())return false;paintLearningTasks(r.items);status.textContent='';return true}catch(e){if(current())status.textContent=e.message;return false}finally{learningTaskBusy=false}
}
for(const suffix of ['', 'Edit'])$('#learningTaskRepeat'+suffix).addEventListener('change',()=>syncTaskOptions(suffix));
for(const suffix of ['', 'Edit'])syncTaskOptions(suffix);
for(const suffix of ['', 'Edit']){
 const date=$('#learningTaskDeadline'+suffix);
 date.addEventListener('click',()=>pickTaskDate(suffix));
 date.addEventListener('change',()=>paintTaskDate(suffix));
 $('#learningTaskDeadlineClear'+suffix).addEventListener('click',()=>{setTaskDate(suffix,'');date.focus({preventScroll:true})});
}
// Some phone keyboards move Enter to the next field, so add the task here.
$('#learningTaskText').addEventListener('keydown',event=>{
 if(event.key!=='Enter'||event.isComposing||event.repeat)return;
 event.preventDefault();event.currentTarget.form.requestSubmit();
});
$('#learningTaskForm').onsubmit=async e=>{
 e.preventDefault();
 const field=$('#learningTaskText'),urgent=$('#learningTaskUrgent'),important=$('#learningTaskImportant'),deadline=$('#learningTaskDeadline'),text=field.value.trim(),date=deadline.value;
 if(text&&await changeLearningTask({action:'add',text,urgent:urgent.checked,important:important.checked,deadline:date||null,...taskOptions('')})&&field.value.trim()===text){
  field.value='';urgent.checked=important.checked=false;setTaskDate('','');$('#learningTaskCategory').value='';$('#learningTaskRepeat').checked=false;syncTaskOptions('');$('#learningTaskDeadlineControl').open=false;
 }
};
const progressPeriods=Object.freeze({today:'Daily Statistics',this_week:'Weekly Overview',month:'Monthly Overview',all:'All Records'});
let progressOwner='',progressPeriod='today',progressSnapshot=null,paintReviewPath=()=>{};
function practiceMetrics(counts,missing=null){
 return [['Reading',counts.read??missing],['Listening',counts.listen??missing],['Shadowing',counts.shadow??missing]];
}
const studyAreaNames=[['journal','내 일기'],['community','공유 일기 · Toofish'],['reader','Reader'],['speaking','OPIc / TOSS'],['notebook','노트 복습'],['materials','수업 자료 · 노트']];
function studyDuration(minutes){
 if(minutes==null)return '—';
 const hours=Math.floor(minutes/60),rest=minutes%60;
 return hours?hours+'시간'+(rest?' '+rest+'분':''):rest+'분';
}
function progressMetric(title,value){
 const row=make('div','monthly-progress-metric');
 row.append(make('span','',title),make('strong','',value));
 return row;
}
function progressSpan(period,day,start){
 if(/^\d{4}-/.test(period))return progressPeriods.month+' · '+studioMonthLabel(period);
 if(!day||period==='all')return progressPeriods[period];
 const label=(value,weekday)=>new Date(value+'T00:00:00Z').toLocaleDateString('ko-KR',{timeZone:'UTC',month:'long',day:'numeric',...(weekday&&{weekday:'short'})});
 return progressPeriods[period]+' · '+(start&&start!==day?label(start)+' – ':'')+label(day,true);
}
// Owner-written lines only. A missing or cleared line leaves no space.
function encouragementLines(pair){
 return ['en','ko'].filter(lang=>pair?.[lang]).map(lang=>{
  const text=make('p','',pair[lang]);text.lang=lang;return text;
 });
}
// Months with a record, newest first. The current month stays under This Month.
function paintProgressMonths(periods){
 const host=$('#myProgressMonths');if(!host)return;
 const months=Object.keys(periods).filter(key=>/^\d{4}-\d{2}$/.test(key)).sort().reverse();
 host.hidden=!months.length;
 host.replaceChildren(...months.map(key=>{const choice=make('button','',studioMonthLabel(key));choice.type='button';choice.dataset.progressPeriod=key;return choice}));
}
function paintProgress(){
 const selector=$('#myProgressPeriod'),host=$('#myProgressList'),details=$('#myProgressDetails'),note=$('#myProgressEncouragement');
 if(!progressSnapshot||!selector||!host)return;
 const {periods,day,starts,encouragements}=progressSnapshot;
 if(!periods[progressPeriod])progressPeriod=Object.keys(progressPeriods).find(key=>periods[key]);
 const values=periods[progressPeriod];if(!values)return;
 paintProgressMonths(periods);
 for(const choice of selector.querySelectorAll('[data-progress-period]')){
  choice.hidden=!periods[choice.dataset.progressPeriod];
  const chosen=choice.dataset.progressPeriod===progressPeriod;
  choice.setAttribute('aria-pressed',String(chosen));
  if(chosen&&$('#myProgressCurrent')){
   $('#myProgressCurrent').textContent=choice.textContent;
   $('#myProgressMenu>summary').setAttribute('aria-label','학습 성과 기간: '+choice.textContent);
  }
 }
 $('#myProgressSpan').textContent=progressSpan(progressPeriod,day,starts?.[progressPeriod]);
 const metrics=[['학습일',values.days+'일'],['완료 수업',values.lessons+'회'],['작성 일기',values.journals==null?'비공개':values.journals+'편']];
 // Total study time and three headline figures stay visible. The rest opens on request.
 const total=progressMetric('총 학습 시간',studyDuration(values.study_minutes));total.className+=' progress-total';
 host.replaceChildren(total,...metrics.map(([title,value])=>progressMetric(title,value)));
 $('#myProgressMoreList').replaceChildren(...practiceMetrics(values).map(([name,count])=>progressMetric(name,count==null?'—':count+'회')),
  ...(values.study_areas?studyAreaNames.map(([area,name])=>progressMetric(name,studyDuration(area==='materials'?(values.study_areas.materials||0)+(values.study_areas.notes||0):values.study_areas[area]))):[]));
 note.replaceChildren(...encouragementLines(encouragements?.[progressPeriod]?.[values.days?'recorded':'empty']));
 note.hidden=!note.childElementCount;
 if(details)details.hidden=progressPeriod!=='this_week'||!details.childElementCount;
}
$('#myProgressPeriod')?.addEventListener('click',event=>{
 const choice=event.target.closest('[data-progress-period]');if(!choice)return;
 progressPeriod=choice.dataset.progressPeriod;reviewProgressMonth='';
 paintProgress();paintReviewPath();
 const menu=$('#myProgressMenu');if(menu){menu.open=false;menu.querySelector('summary').focus({preventScroll:true})}
});
// Shared 5R tracker and labels; the two review stores keep their own schedules.
const reviewStages=Object.freeze([
 {number:'①',name:'Review',description:'첫 복습'},
 {number:'②',name:'Reiterate',description:'반복 복습'},
 {number:'③',name:'Retain',description:'기억 유지'},
 {number:'④',name:'Reconsolidate',description:'기억 확립'},
 {number:'⑤',name:'Remembered',description:'기억 완성'}
].map(stage=>Object.freeze(stage)));
const reviewPathTitle='Review Path';
function mistakeReviewStageLabel(index){const stage=reviewStages[index]||reviewStages[0];return stage.number+' '+stage.name}
function mistakeReviewStageName(item){const index=item.mastered?reviewStages.length-1:Number(item.review_stage);return mistakeReviewStageLabel(index)}
function reviewStageTracker(counts,onSelect,selected=null){
 const wrap=make('div','review-stage-wrap'),grid=make('div','review-stage-grid');
 grid.setAttribute('role','group');grid.setAttribute('aria-label',reviewPathTitle);
 reviewStages.forEach((stage,index)=>{
  const control=button('','secondary review-stage-button',()=>onSelect(index));
  control.dataset.reviewStage=String(index);
  control.setAttribute('aria-pressed',String(selected===index));
  const count=String(counts?.[index]??0);
  const number=make('span','review-stage-number',stage.number),label=make('span','review-stage-label',stage.name),description=make('span','review-stage-description',stage.description);
  number.setAttribute('aria-hidden','true');control.append(number,label,description,make('span','review-stage-count',count));
  control.setAttribute('aria-label',mistakeReviewStageLabel(index)+' '+stage.description+' '+count);
  grid.append(control);
 });
 wrap.append(grid);return wrap;
}
// The review lists filter the same cohorts as the overview: a current period or a saved month.
function reviewMonthSelect(onChange){
 const select=make('select','review-month-select');
 select.setAttribute('aria-label','학습 기간');select.title='Today · This Week · This Month: 저장하거나 복습한 표현 / 월: 저장한 달 기준';
 select.onchange=()=>onChange(select.value);return select;
}
function paintReviewMonths(select,months,selected='all'){
 const keys=[...new Set([...(months||[]),selected])].filter(key=>/^\d{4}-(0[1-9]|1[0-2])$/.test(key)).sort().reverse();
 select.replaceChildren(...[['all','전체 기간'],['today','Today'],['this_week','This Week'],['month','This Month']].map(([key,text])=>new Option(text,key)));
 for(const key of keys)select.add(new Option(studioMonthLabel(key),key));
 select.value=selected;
}
let reviewProgressOwner='',reviewProgressKind='vocab',reviewProgressMonth='';
// Follow the period chosen above unless the learner picks one saved month.
function paintMistakeProgress(snapshot,cohorts){
 const progress=$('#reviewPathOverview');paintReviewPath=()=>{};
 if(!progress||!snapshot||!studioLearningInteractive())return;
 const identity=qaIdentity();
 if(reviewProgressOwner!==identity){reviewProgressOwner=identity;reviewProgressKind='vocab';reviewProgressMonth=''}
 const groups=cohorts||{mistake:{all:snapshot.stages}};
 if(!groups[reviewProgressKind])reviewProgressKind='mistake';
 const box=make('section'),header=make('div','progress-summary-head'),controls=make('div','review-period-controls'),tracker=make('div');
 box.id='mistakeProgress';
 const kinds=make('div','studio-segments');kinds.setAttribute('role','group');kinds.setAttribute('aria-label','복습 노트');
 for(const [key,label] of [['vocab','단어장'],['mistake','오답노트']])if(groups[key]){
  // The same notebook icons as Reader. The name stays available to assistive technology.
  const choice=notebookAction(button('','secondary',()=>{reviewProgressKind=key;paint()}),key,label);
  choice.dataset.reviewKind=key;kinds.append(choice);
 }
 const month=make('select','review-month-icon');month.setAttribute('aria-label','저장한 달 선택');month.title='저장한 달';
 month.onchange=()=>{reviewProgressMonth=month.value;paint()};
 const clear=button('','secondary review-month-clear',()=>{reviewProgressMonth='';paint();month.focus()});
 function paint(){
  const group=groups[reviewProgressKind]||{},months=Object.keys(group).filter(key=>/^\d{4}-/.test(key)).sort().reverse();
  if(reviewProgressMonth&&!months.includes(reviewProgressMonth))months.unshift(reviewProgressMonth);
  month.replaceChildren(new Option('저장한 달',''),...months.map(key=>new Option(studioMonthLabel(key),key)));
  month.value=reviewProgressMonth;month.hidden=!months.length;
  clear.hidden=!reviewProgressMonth;
  if(reviewProgressMonth){const label=studioMonthLabel(reviewProgressMonth);clear.textContent=label+' ×';clear.setAttribute('aria-label',label+' 선택 해제')}
  for(const choice of kinds.children)choice.setAttribute('aria-pressed',String(choice.dataset.reviewKind===reviewProgressKind));
  // A past month without saved items is empty, not all records.
  const period=reviewProgressMonth||(group[progressPeriod]||/^\d{4}-/.test(progressPeriod)?progressPeriod:'all');
  tracker.replaceChildren(reviewStageTracker(group[period]||[0,0,0,0,0],index=>{
   if(reviewProgressKind==='vocab')void window.StudioLearningInsights?.review(index,period);
   else void openMyMistakes('',String(index),period);
  }));
 }
 paintReviewPath=paint;
 controls.append(clear,kinds,month);header.append(make('h3','',reviewPathTitle),controls);
 box.append(header,tracker);progress.append(box);paint();
}
// Unfinished homework leads as the largest card. Otherwise keep the chosen order, even when
// one item is complete. References are not daily assignments.
function paintTodayLearning(d){
 const list=$('#todayLearningList'),references=$('#learningReferenceList'),identity=qaIdentity();
 list.replaceChildren();references.replaceChildren();
 const task=(parent,{title,detail,fn,icon,action='열기',tone='reference',state='',accept=null,prompt=false,lead=false})=>{
  const row=make('div','admin-row today-learning-row'),info=make('div','today-learning-info'),label=make('span','today-learning-label',title);
  if(lead)row.classList.add('today-homework-lead');
  row.dataset.learningTone=tone;if(icon)label.dataset.actionIcon=icon;
  info.append(label);
  if(state){const badge=make('span','homework-state',({not_started:'시작 전',in_progress:'작성 중',completed:'완료'})[state]||'');badge.dataset.homeworkState=state;info.append(badge)}
  row.append(info);
  if(fn){const open=button(action,(lead?'primary':'secondary')+' compact-action',()=>{if(identity===qaIdentity())fn()});row.append(open)}
  if(accept)row.append(accept);
  if(detail){const snippet=make('p','tiny today-learning-detail'+(prompt?' today-learning-prompt':''),detail);snippet.title=detail;row.append(snippet)}
  parent.append(row);return row;
 };
 const journalState=d.journal_status??(d.journal_done?'completed':'');
 const journalDraft=journalState==='in_progress'&&d.journal_draft_id;
 const topic=d.day&&d.journal_prompt?.day===d.day?d.journal_prompt:null;
 const journalTopic=topic?.topic?.trim()||d.topic?.trim();
 const interactive=studioLearningInteractive(),assigned=interactive&&topic?.topic?.trim();
 // The question stays under the heading. An assigned topic opens from one button.
 const plainTopic=assigned?'':journalTopic;
 const journal=task(list,{title:'오늘의 일기',detail:plainTopic||studioLearningPrompts.journal,prompt:!plainTopic,
  fn:assigned||!interactive?null:()=>view('studentJournalPage',false,{journalPane:journalDraft?'entry:'+journalDraft:'new'}),
  icon:'note',action:journalDraft?'이어쓰기':'일기 쓰기',tone:'journal',state:journalState});
 if(assigned)journal.append(studioJournalActions(()=>{
  if(identity===qaIdentity()&&journal.isConnected&&studioLearningInteractive())
   view('studentJournalPage',false,{journalPane:{mode:'topic',day:d.day}});
 }));
 if(Number.isInteger(d.insights?.vocab_due)&&interactive){
  const due=d.insights.vocab_due;
  task(list,{title:'오늘의 복습',detail:due?'복습할 표현 '+due+'개':studioLearningPrompts.review,prompt:!due,fn:()=>void window.StudioLearningInsights?.review(),icon:'repeat',action:due?'복습하기':'복습 보기',tone:'review'});
 }
 const unfinished=!!d.homework?.text?.trim()&&!d.homework.completed;
 if(d.homework?.text?.trim()){
  const homework=task(list,{title:'Homework',detail:d.homework.text,fn:()=>showLessonNote(d.homework.booking,d.homework.date,{noteId:d.homework.note_id,homework:true}),icon:'todo',action:homeworkActionLabel(d.homework.completed?'completed':d.homework.status),tone:'homework',state:d.homework.status,accept:homeworkAcceptControl(d.homework.note_id,d.homework.accepted),lead:unfinished});
  if(unfinished)list.prepend(homework);
 }else task(list,{title:'Homework',detail:studioLearningPrompts.homework,prompt:true,icon:'todo',tone:'homework',
  fn:interactive?()=>openLearningTaskForm(d.insights?.next_lesson?.date):null,action:studioTaskAddLabel});
 if(d.recent_note?.booking)task(references,{title:'최근 수업 노트',detail:d.recent_note.title,fn:()=>showLessonNote(d.recent_note.booking,d.recent_note.date),icon:'note'});
 if(d.expiring_count)task(references,{title:'Reader 문서 만료 예정',detail:'7일 이내 '+d.expiring_count+'개',fn:()=>{view('teacherReaderPage');const lib=$('#readerLibrary');if(!lib.open)$('#readerLibraryOpen').click()},icon:'folder'});
 $('#learningReferences').hidden=!references.childElementCount;
 $('#todayLearning').hidden=false;
}
async function refreshLearningOverview(){
 clearLearningOverview();const seq=learningOverviewSequence,identity=qaIdentity();
 if(!canUseVocabulary()||local)return;
 const current=()=>seq===learningOverviewSequence&&identity===qaIdentity()&&currentStudioView==='myLessons';
 const status=$('#learningOverviewStatus');status.textContent='학습 현황 불러오는 중…';
 try{await window.StudioStudyTime?.flush();if(!current())return;const d=await api('learning/overview');if(!current())return;
  paintLearningTasks(d.tasks||[]);window.StudioLearningInsights?.paint(d);window.StudioTenMinutes?.paint(d);void window.studioDailyQuestion?.load();paintTodayLearning(d);
  // Keep the learner's choice for the day. A new day opens on its own overview.
  const opened=identity+'|'+d.day;
  if(progressOwner!==opened){progressOwner=opened;progressPeriod=d.progress_default||'today';reviewProgressMonth=''}
  progressSnapshot={periods:d.progress_periods||{month:d.progress},day:d.day,starts:d.progress_starts,encouragements:d.encouragements};paintProgress();paintMistakeProgress(d.mistake_progress,d.review_cohorts);
  $('#myProgressOverview').hidden=false;status.textContent='';
 }catch(e){if(current())status.textContent=e.message}
}
// Returning to Overview updates the figures without clearing an unfinished task.
async function refreshLearningProgress(){
 if(!progressSnapshot||!canUseVocabulary()||local)return;
 const seq=learningOverviewSequence,identity=qaIdentity();
 const current=()=>seq===learningOverviewSequence&&identity===qaIdentity()&&currentStudioView==='myLessons'&&!!progressSnapshot;
 try{await window.StudioStudyTime?.flush();if(!current())return;const d=await api('learning/overview');if(!current())return;
  progressSnapshot={periods:d.progress_periods||{month:d.progress},day:d.day,starts:d.progress_starts,encouragements:d.encouragements};paintProgress();
  window.StudioLearningInsights?.exams(d);
 }catch{}
}
// Beside the garden, the opened figures lie over the cards below, so anything outside or Escape folds them.
// Phones keep them in the page flow.
(function(){
 const over=matchMedia('(min-width:650px)');
 const opened=()=>over.matches&&document.querySelector('#myProgressMore[open]');
 const outside=e=>{const more=opened();if(more&&!e.target.closest?.('.learning-study-grid'))more.open=false};
 document.addEventListener('pointerdown',outside);
 document.addEventListener('focusin',outside);
 document.addEventListener('keydown',e=>{
  const more=opened();
  if(e.key!=='Escape'||!more||e.defaultPrevented||document.querySelector('dialog[open],#myProgressMenu[open]'))return;
  const inside=more.contains(document.activeElement);more.open=false;if(inside)more.querySelector('summary').focus({preventScroll:true});
 });
})();
