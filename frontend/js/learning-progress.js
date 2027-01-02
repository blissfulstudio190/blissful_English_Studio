let learningOverviewSequence=0;
let taskRequestDraft=null, taskReadVersion=0, taskRefreshAt=0;
function clearLearningOverview(){endTaskDrag($('#learningTaskList'));clearTimeout(taskDayTimer);dismissTaskUndo();parkInlineForm($('#learningTaskDeadlineDialog'));learningOverviewSequence++;progressSnapshot=null;window.StudioLearningInsights?.clear();for(const id of ['todayLearning','learningReferences','myProgressOverview','learningTasks'])$('#'+id).hidden=true;$('#learningTaskList').replaceChildren();$('#learningTaskList').taskItems=[];$('#learningTaskList').taskGroups=[];$('#learningTaskList').taskHistory=null;$('#learningTaskGroupEditor').replaceChildren();$('#learningTaskFilter').value='all';fillTaskGroups($('#learningTaskGroup'),[],'');taskRequestDraft=null;taskRefreshAt=0;restoreTaskSort();$('#learningTaskText').value='';$('#learningTaskUrgent').checked=$('#learningTaskImportant').checked=false;setTaskDate('','');setTaskRepeat('',{});$('#learningTaskDeadlineControl').open=false;$('#learningTaskDeadlineControl').classList.remove('has-date');$('#learningTaskDeadlineDialog').close();$('#learningTaskStatus').textContent='';$('#learningReferenceList').replaceChildren();$('#myProgressList').replaceChildren();$('#reviewPathOverview').replaceChildren();$('#myProgressMoreList').replaceChildren();$('#learningOverviewStatus').textContent=''}
const homeworkGoalNames={read:'Reading',listen:'Listening',shadow:'Shadowing',write:'Writing'};
let learningTaskBusy=false;
function paintLearningTasks(items=[],groups=$('#learningTaskList').taskGroups||[],history=$('#learningTaskList').taskHistory||null){
 parkInlineForm($('#learningTaskDeadlineDialog'));
 const list=$('#learningTaskList'),open=list.querySelector('.task-edit'),limit=5;
 endTaskDrag(list);
 // Preserve an unfinished edit and only the groups opened on this visit.
 const draft=open&&!open.readOnly?{id:open.closest('.task-row').dataset.taskId,text:open.value,group:open.groupPicker?.value}:null;let resume=null;
 list.taskItems=items;list.taskGroups=groups;list.taskHistory=history;
 fillTaskGroups($('#learningTaskGroup'),groups,$('#learningTaskGroup').value);
 const filter=$('#learningTaskFilter').value,filterDay=filter==='today'||filter==='upcoming'?today():'';
 const visible=t=>filter==='all'||(filter==='done'?t.done&&!t.expired:!t.done&&!t.expired&&(filter==='today'?t.deadline===filterDay||t.repeat_daily||t.repeat_days?.includes((new Date(filterDay+'T12:00:00Z').getUTCDay()+6)%7):t.deadline>filterDay));
 const auto=$('#learningTaskSort')?.getAttribute('aria-pressed')==='true';
 const archived=x=>x.done||x.expired;
 const pending=[],completed=[],expired=[];
 for(const item of items)(item.expired?expired:item.done?completed:pending).push(item);
 const place=x=>x.position??-1;
 const day=auto?today():'',priority=x=>x.deadline===day?0:x.urgent?1:x.important?2:3;
 const compare=(a,b)=>Number(!!b.urgent)-Number(!!a.urgent)||Number(!!b.important)-Number(!!a.important)||(a.deadline||'9999-12-31').localeCompare(b.deadline||'9999-12-31');
 pending.sort((a,b)=>auto?(priority(a)-priority(b)||compare(a,b)||place(a)-place(b)):(place(a)-place(b)||compare(a,b)));
 const time=x=>Date.parse(x.completed_at)||0;
 completed.sort((a,b)=>time(b)-time(a));
 const content=document.createDocumentFragment();
 function group(parent,previous,name,title,tasks,pendingIds,groupId=null,total=tasks.length){
  if(!total)return;
  const cls='task-'+name,details=make('details',cls),summary=make('summary','task-overflow-heading');
  summary.append(make('span','',title));
  details.open=(name==='completed'&&filter==='done')||!!previous?.querySelector('.'+cls)?.open;
  details.addEventListener('toggle',fitLearningTaskText);
  details.append(summary,...tasks.map(t=>taskRow(t,pendingIds)));
  if(name==='completed'&&tasks.length<total){
   const more=button('더 보기 ('+(total-tasks.length)+')','secondary',async()=>{
    more.disabled=true;
    if(!await loadTaskHistory(groupId,tasks.at(-1)?.id,more))more.disabled=false;
   });more.dataset.taskHistoryMore='';details.append(more);
  }
  parent.append(details);
 }
 function taskRow(item,pendingIds){
  const row=make('div','task-row'),label=make('label','task-label'),check=make('input'),text=make('span','task-clamped',item.text);check.type='checkbox';check.checked=!!item.done;label.append(check,text);row.classList.toggle('done',!!item.done);label.classList.toggle('task-long-text',String(item.text||'').length>36);
  if(String(item.text||'').length>36){
   const more=button('더 보기','link task-more',e=>{
    e.preventDefault();const cut=text.classList.toggle('task-clamped');more.textContent=cut?'더 보기':'접기';more.setAttribute('aria-expanded',String(!cut));
   });
   more.hidden=true;more.setAttribute('aria-expanded','false');label.append(more);
  }
  const type=item.goal||item.category;if(type&&homeworkGoalNames[type])label.append(make('small','task-deadline',homeworkGoalNames[type]));
  if(item.repeat_daily||item.repeat_days?.length){const days=['월','화','수','목','금','토','일'];label.append(make('small','task-deadline',item.repeat_daily?'매일 반복':'매주 '+item.repeat_days.map(d=>days[d]).join(' · ')))}
  if(/^#[0-9a-f]{6}$/i.test(item.color||''))row.dataset.customColor=item.color;
  row.dataset.urgent=String(!!item.urgent);row.dataset.important=String(!!item.important);
  row.dataset.taskTone=item.expired?'expired':item.done?'complete':item.urgent?'urgent':item.important?'important':'normal';
  if(item.deadline){
   const due=make('small','task-deadline',item.deadline+(item.expired?' · Expired':item.done?' · Completed':''));
   if(!archived(item))due.dataset.taskDeadline=item.deadline;
   label.append(due);
  }else if(archived(item))label.append(make('small','task-deadline',item.expired?'Expired':'Completed'));
  check.onchange=async()=>{const done=check.checked;check.disabled=true;if(!await changeLearningTask({action:'check',id:item.id,done})){check.checked=!done;check.disabled=false;if(document.activeElement===document.body)check.focus({preventScroll:true})}};
  const actions=make('div','task-actions');
  actions.setAttribute('role','group');actions.setAttribute('aria-label','할 일 설정');
  const action=(name,icon,handler)=>{
   const control=button('','secondary compact-action task-icon',handler);
   control.setAttribute('aria-label',name);control.title=name;
   const symbol=make('span');symbol.dataset.actionIcon=icon;symbol.setAttribute('aria-hidden','true');control.append(symbol);
   actions.append(control);return control;
  };
  row.append(label);
  if(!auto&&!archived(item)&&(pendingIds.length>1||groups.length)){
   const moves=make('div','task-moves');moves.setAttribute('role','group');moves.setAttribute('aria-label','순서 변경');
   const index=pendingIds.indexOf(item.id);
   for(const [direction,step,name] of [['up',-1,'위로 이동'],['down',1,'아래로 이동']]){
    const move=action(name,'chevron-'+direction,()=>void moveLearningTask(pendingIds,index,step,limit));
    move.dataset.taskMove=direction;move.disabled=!pendingIds[index+step];moves.append(move);
   }
   connectTaskDrag(moves,row,item.id,false);
    row.append(moves);
  }
  for(const [key,name,icon] of [['urgent','Urgent','urgent'],['important','Important','star']]){
   const toggle=action(name,icon,async()=>{toggle.disabled=true;if(!await changeLearningTask({action:'priority',id:item.id,[key]:!item[key]}))toggle.disabled=false});
   toggle.classList.add('task-priority-option');toggle.dataset.taskPriority=key;toggle.setAttribute('aria-pressed',String(!!item[key]));
  }
  const edit=action('수정','edit',()=>editLearningTask(item,row,edit));edit.dataset.taskEdit='';
  if(auto&&!archived(item)&&groups.length)connectTaskDrag(edit,row,item.id,true);
  if(draft?.id===String(item.id))resume=()=>editLearningTask(item,row,edit,draft.text,draft.group);
  const deadline=action(item.deadline?'마감일 변경':'마감일 설정','calendar',()=>openLearningTaskDeadline(item,deadline.closest('.task-row')));
  deadline.title='반복 · 마감일 설정';
  deadline.classList.toggle('has-date',!!(item.deadline||item.repeat_daily||item.repeat_days?.length));
  if(item.expired)action('Reopen','refresh',()=>void changeLearningTask({action:'reopen',id:item.id}));
  if(item.note_id)action('Open homework','note',()=>void showLessonNote('','',{noteId:item.note_id,homework:true}));
  action('삭제','trash',()=>void changeLearningTask({action:'delete',id:item.id,undoable:true}));
  row.dataset.taskId=item.id;row.append(actions);paintTaskRowColor(row);
  return row;
 }
 const groupIds=new Set(groups.map(g=>g.id));
 const key=t=>groupIds.has(t.group_id)?t.group_id:'';
 for(const g of [...groups,{id:'',name:'Ungrouped'}]){
  const allPending=pending.filter(t=>key(t)===g.id),allDone=completed.filter(t=>key(t)===g.id);
  const active=allPending.filter(visible),done=allDone.filter(visible),missed=expired.filter(t=>key(t)===g.id&&visible(t));
  const doneCount=history?.[g.id]?.count??allDone.length;
  const previous=[...list.querySelectorAll('.task-group')].find(el=>el.dataset.groupId===g.id);
  const section=make('section','task-group');section.dataset.groupId=g.id;if(g.id)section.style.setProperty('--task-group-color',/^#[0-9a-f]{6}$/i.test(g.color)?g.color:'#a6a6a6');
  const disclosure=make('details','task-group-body'),header=make('div','task-group-header');
  const summary=make('summary','task-group-summary');
  const icon=make('span','task-group-icon');icon.dataset.actionIcon=g.id?'folder':'todo';icon.setAttribute('aria-hidden','true');
  const ratio=make('span','task-group-count',doneCount+' / '+(allPending.length+doneCount));ratio.setAttribute('aria-label',doneCount+' of '+(allPending.length+doneCount)+' completed');
  summary.append(icon,make('span','task-group-name',g.name),ratio);
  disclosure.open=filter==='done'||(previous?previous.querySelector('.task-group-body').open:true);
  disclosure.addEventListener('toggle',fitLearningTaskText);
  const actions=make('div','task-group-actions');
  const add=button('+','secondary task-icon',()=>{if($('#learningTaskFilter').value!=='all'){$('#learningTaskFilter').value='all';paintLearningTasks(items,groups)}$('#learningTaskGroup').value=g.id;$('#learningTaskText').focus()});add.title='할 일 추가: '+g.name;add.setAttribute('aria-label',add.title);actions.append(add);
  if(g.id){const edit=button('⋯','secondary task-icon',()=>openTaskGroupEditor(g));edit.title='그룹 설정: '+g.name;edit.setAttribute('aria-label',edit.title);actions.append(edit)}
  // Keep the native disclosure and separate actions as siblings, not nested controls.
  header.append(actions);disclosure.append(summary);
  const body=make('div','task-group-rows'),pendingIds=allPending.map(t=>t.id);
  body.append(...active.slice(0,limit).map(t=>taskRow(t,pendingIds)));
  group(body,previous,'overflow','나머지 '+(active.length-limit)+'개',active.slice(limit),pendingIds);
  if(filter==='all'||filter==='done')group(body,previous,'completed','Completed ('+doneCount+')',done,pendingIds,g.id,doneCount);
  group(body,previous,'expired','Expired ('+missed.length+')',missed,pendingIds);
  disclosure.append(body);section.append(header,disclosure);content.append(section);

 }
 list.replaceChildren(content);
 refreshTaskDays();
 $('#learningTasks').hidden=false;fitLearningTaskText();
 resume?.();
}
function fillTaskGroups(select,groups,value){
 const empty=make('option','','Ungrouped');empty.value='';
 select.replaceChildren(empty,...groups.map(g=>{const option=make('option','',g.name);option.value=g.id;return option}));
 select.value=groups.some(g=>g.id===value)?value:'';
}
function openTaskGroupEditor(group=null){
 const editor=$('#learningTaskGroupEditor');
 const form=make('form','task-group-editor'),name=make('input'),colors=make('input');
 name.placeholder='그룹 이름';name.setAttribute('aria-label','그룹 이름');name.maxLength=80;name.required=true;name.value=group?.name||'';
 colors.type='color';colors.setAttribute('aria-label','그룹 색상');colors.value=group?.color||'#b9a6d8';
 const palette=make('div','task-group-palette');
 for(const [value,label] of [['#a8bba3','Sage green'],['#b9a6d8','Lavender'],['#d7b9ae','Rose'],['#b1c7d8','Sky blue'],['#e2cf9e','Gold']]){const swatch=button('','task-group-swatch',()=>{colors.value=value;colors.dispatchEvent(new Event('input'))});swatch.style.backgroundColor=value;swatch.setAttribute('aria-label',label);swatch.title=label;palette.append(swatch)}
 palette.append(colors);
 const close=()=>editor.replaceChildren();
 const save=make('button','primary','저장');save.type='submit';
 const cancel=button('취소','secondary',close);cancel.type='button';
 form.append(name,palette,save,cancel);
 if(group){
  const groups=$('#learningTaskList').taskGroups,idx=groups.findIndex(g=>g.id===group.id);
  for(const [step,label] of [[-1,'그룹 위로'],[1,'그룹 아래로']]){
   const move=button(label,'secondary',async()=>{if(await changeLearningTask({action:'group_move',id:group.id,step}))close()});move.type='button';move.disabled=!groups[idx+step];form.append(move);
  }
  const remove=button('그룹 삭제','secondary',async()=>{if(await changeLearningTask({action:'group_delete',id:group.id}))close()});remove.type='button';
  remove.title='할 일은 Ungrouped로 이동하며 삭제되지 않아요.';form.append(remove,make('span','tiny','그룹 삭제 시 할 일은 Ungrouped에 남아요.'));
 }
 form.onsubmit=async e=>{e.preventDefault();if(!name.value.trim())return;
  if(await changeLearningTask({action:group?'group_edit':'group_add',...(group?{id:group.id}:{}),name:name.value.trim(),color:colors.value}))close();
 };
 editor.replaceChildren(form);name.focus();
}
// Keep auto colors as the default. Each active state gets its own visible inset stripe.
function paintTaskRowColor(row){
 const custom=row.dataset.taskTone==='expired'?null:row.dataset.customColor,active=!['complete','expired'].includes(row.dataset.taskTone),stripes=[];
 if(active){if(row.classList.contains('task-today'))stripes.push('#66a36b');if(row.dataset.important==='true')stripes.push('#b18432');if(row.dataset.urgent==='true')stripes.push('#ad4450')}
 row.style.backgroundColor=custom?`color-mix(in srgb, ${custom} 20%, white)`:'';
 if(custom)stripes.push(custom);
 // Sort from red through violet regardless of the order flags were chosen.
 const hue=color=>{
  const [r,g,b]=color.slice(1).match(/../g).map(c=>parseInt(c,16)/255),max=Math.max(r,g,b),min=Math.min(r,g,b),d=max-min;
  if(!d)return 360;
  const h=(60*(max===r?(g-b)/d:max===g?(b-r)/d+2:(r-g)/d+4)+360)%360;
  return h>=345?h-360:h;
 };
 stripes.sort((a,b)=>hue(a)-hue(b));
 row.style.boxShadow=(stripes.length>1||custom)?stripes.map((color,index)=>`inset ${(index+1)*3}px 0 ${color}`).join(', '):'';
}
// Update only the date lines so midnight never interrupts an inline edit.
let taskDayTimer;
function refreshTaskDays(){
 clearTimeout(taskDayTimer);
 const dates=document.querySelectorAll('#learningTaskList [data-task-deadline]');
 if(!dates.length&&!$('#learningTaskList').taskItems?.some(t=>t.repeat_daily||t.repeat_days?.length))return;
 const day=today(),tomorrow=new Date(Date.parse(day)+86400000).toISOString().slice(0,10);
 const midnight=Date.parse(tomorrow+'T00:00:00+09:00');
 for(const due of dates){
  const date=due.dataset.taskDeadline,row=due.closest('.task-row');
  const badge=date===day?'Today':date===tomorrow?'Tomorrow':'';
  row.classList.toggle('task-today',date===day);paintTaskRowColor(row);
  due.classList.toggle('overdue',date<day);
  due.textContent=date+(date<day?' · Overdue':'');
  if(badge)due.replaceChildren(make('time','',date),make('b','task-day-badge',badge));
 }
 taskDayTimer=setTimeout(()=>{refreshTaskDays();if(typeof refreshTaskSnapshot==='function')void refreshTaskSnapshot(true)},Math.max(1,midnight-Date.now()));
}
document.addEventListener('visibilitychange',()=>{if(document.hidden)endTaskDrag($('#learningTaskList'));else refreshTaskDays()});
window.addEventListener('pageshow',refreshTaskDays);
// Long tasks show two lines. The button appears only where words are cut.
function fitLearningTaskText(){
 for(const more of document.querySelectorAll('#learningTaskList .task-more')){
  const text=more.parentElement.querySelector(':scope>span');
  if(text?.clientHeight&&text.classList.contains('task-clamped'))more.hidden=text.scrollHeight<=text.clientHeight+2;
 }
}
addEventListener('resize',fitLearningTaskText);
function learningTaskEditButton(id){
 return [...document.querySelectorAll('#learningTaskList .task-row')].find(el=>el.dataset.taskId===String(id))?.querySelector('[data-task-edit]');
}
// The text becomes a white field in the same place. Enter, the same button or a tap elsewhere saves; Escape cancels.
async function editLearningTask(item,row,control,draft=null,draftGroup=null){
 const open=document.querySelector('#learningTaskList .task-edit');
 if(open){
  const same=row.contains(open);
  if(await open.commit(same)&&!same)learningTaskEditButton(item.id)?.click();
  return;
 }
 const text=row.querySelector('.task-label>span'),field=make('textarea','task-edit'),icon=control.querySelector('[data-action-icon]');
 const name=(label,symbol)=>{control.setAttribute('aria-label',label);control.title=label;icon.dataset.actionIcon=symbol};
 const resize=()=>{field.style.height='0px';field.style.height=field.scrollHeight+'px'};
 const groups=$('#learningTaskList').taskGroups||[],currentGroup=groups.some(g=>g.id===item.group_id)?item.group_id:'';
 const groupField=make('div','task-edit-group task-group-toolbar'),picker=make('select'),moveButton=button('이동','secondary',()=>void field.commit(true)),notice=make('small','task-move-notice');
 if(groups.length){
  const caption=make('label','','Move to group');picker.id='learningTaskMoveGroup';caption.htmlFor=picker.id;
  notice.setAttribute('role','status');notice.hidden=true;groupField.append(caption,picker,moveButton,notice);
  fillTaskGroups(picker,groups,draftGroup===''||groups.some(g=>g.id===draftGroup)?draftGroup:currentGroup);field.groupPicker=picker;
  picker.onchange=()=>{moveButton.disabled=picker.value===currentGroup;notice.hidden=true};
  picker.onchange();
 }

 const outside=e=>{
  if(!field.isConnected){document.removeEventListener('pointerdown',outside,true);return}
  // Other to-do controls keep the text open, so their own tap is never lost to a save.
  if(e.target===field||e.target.closest?.('#learningTasks :is(button,input,select,summary,label,dialog)'))return;
  void field.commit();
 };
 const close=focus=>{
  document.removeEventListener('pointerdown',outside,true);field.replaceWith(text);groupField.remove();name('수정','edit');
  if(focus)control.focus({preventScroll:true});
 };
 field.commit=async focus=>{
  const next=field.value.replace(/\s*\n\s*/g,' ').trim();
  if(field.readOnly)return false;
  const group=field.groupPicker?.value??currentGroup,moving=group!==currentGroup,changed=!!next&&next!==item.text;
  if(!changed&&!moving){close(focus);return true}
  field.readOnly=true;picker.disabled=true;moveButton.disabled=true;notice.hidden=true;
  const data=changed?{action:'edit',id:item.id,text:next,...(moving?{group_id:group||null,expected_group_id:currentGroup||null}:{})}:{action:'move_group',id:item.id,group_id:group||null,expected_group_id:currentGroup||null};
  if(!await changeLearningTask(data)){field.readOnly=false;picker.disabled=false;moveButton.disabled=picker.value===currentGroup;if(moving){notice.textContent=$('#learningTaskStatus').textContent||'이동하지 못했어요. 다시 시도해 주세요.';notice.hidden=false}return false}
  document.removeEventListener('pointerdown',outside,true);
  if(moving)revealMovedTask(item.id,group);
  else if(focus)learningTaskEditButton(item.id)?.focus({preventScroll:true});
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
 text.replaceWith(field);if(groups.length)row.append(groupField);name('저장','check');resize();
 document.addEventListener('pointerdown',outside,true);
 if(draft===null){field.focus({preventScroll:true});field.setSelectionRange(field.value.length,field.value.length)}
}
async function moveLearningTask(order,index,step,limit){
 const ids=order.slice(),id=ids[index];ids.splice(index,1);ids.splice(index+step,0,id);
 if(!await changeLearningTask({action:'reorder',ids}))return;
 const list=$('#learningTaskList');
 const row=[...list.querySelectorAll('.task-row')].find(el=>el.dataset.taskId===String(id));
 const overflow=row?.closest('.task-overflow');if(index+step>=limit&&overflow)overflow.open=true;
 const moves=[...row?.querySelectorAll('[data-task-move]:not(:disabled)')||[]];
 (moves.find(el=>el.dataset.taskMove===(step<0?'up':'down'))||moves[0])?.focus();
}
function revealMovedTask(id,group,announce=true){
 const list=$('#learningTaskList'),section=[...list.querySelectorAll('.task-group')].find(s=>s.dataset.groupId===group);
 if(!section)return;
 section.querySelector('.task-group-body').open=true;
 const row=[...section.querySelectorAll('.task-row')].find(el=>el.dataset.taskId===String(id));
 // Completed history stays folded unless the learner has already opened it.
 const archive=row?.closest('.task-completed,.task-expired');
 const overflow=row?.closest('.task-overflow');if(overflow)overflow.open=true;
 const target=archive&&!archive.open?archive.querySelector('summary'):row?.querySelector('[data-task-edit]');
 (target||section.querySelector('.task-group-summary'))?.focus({preventScroll:true});
 if(announce&&!$('#learningTaskUndo')&&typeof studioToast==='function')studioToast(section.querySelector('.task-group-name').textContent+' 그룹으로 이동했어요.');
}
async function moveTaskToGroup(id,group,position={},source=null){
 const data={action:'move_group',id,group_id:group||null,...position};
 if(source!==null)data.expected_group_id=source||null;
 if(await changeLearningTask(data))revealMovedTask(id,group);
 else if(typeof studioProblem==='function'&&!$('#learningTaskUndo'))studioProblem($('#learningTaskStatus').textContent||'이동하지 못했어요. 다시 시도해 주세요.');
}
// One shared drag session for both native mouse drag and a deliberate touch hold.
// A regular swipe or arrow tap never enters the session.
function highlightTaskDrop(list,target=null){
 list.querySelectorAll('.task-drop-target,.task-drop-before,.task-drop-after').forEach(el=>el.classList.remove('task-drop-target','task-drop-before','task-drop-after'));
 if(!target)return;
 target.section.classList.add('task-drop-target');
 if(target.row)target.row.classList.add('task-drop-'+target.placement);
}
function taskDragTarget(list,session,element,y){
 const section=element?.closest?.('.task-group');
 if(!section||!list.contains(section))return null;
 const group=section.dataset.groupId,cross=group!==session.group;
 if(session.auto)return cross?{section,group}:null;
 const row=element.closest('.task-row');
 if(row&&row.dataset.taskId!==session.id&&!['complete','expired'].includes(row.dataset.taskTone)){
  const rect=row.getBoundingClientRect();
  return {section,group,row,placement:y<rect.top+rect.height/2?'before':'after',anchor_id:row.dataset.taskId};
 }
 return cross&&!row?{section,group,placement:'end'}:null;
}
function endTaskDrag(list,keepGroup=null){
 const session=list?.taskDragSession;if(!session)return;
 list.taskDragSession=null;
 session.controller.abort();clearTimeout(session.expandTimer);cancelAnimationFrame(session.frame);
 session.row.classList.remove('task-dragging');delete list.dataset.taskDragging;
 highlightTaskDrop(list);
 for(const details of session.opened)if(details.closest('.task-group')?.dataset.groupId!==keepGroup)details.open=false;
}
function startTaskDrag(list,row,id,auto){
 if(!row.isConnected||list.querySelector('.task-edit')||(typeof learningTaskBusy!=='undefined'&&learningTaskBusy))return null;
 endTaskDrag(list);
 const session={id,auto,row,group:row.closest('.task-group').dataset.groupId,controller:new AbortController(),opened:new Set(),target:null,point:null};
 list.taskDragSession=session;list.dataset.taskDragging='true';row.classList.add('task-dragging');
 const current=()=>list.taskDragSession===session;
 const update=(element,x,y)=>{
  if(!current())return null;
  const target=taskDragTarget(list,session,element,y);session.point={x,y};
  highlightTaskDrop(list,target);session.target=target;
  const details=target?.section.querySelector('.task-group-body');
  if(details!==session.hover){
   clearTimeout(session.expandTimer);session.hover=details;
   if(details&&!details.open)session.expandTimer=setTimeout(()=>{
    if(!current()||session.hover!==details)return;
    details.open=true;session.opened.add(details);
   },600);
  }
  return target;
 };
 const drop=(element,x,y)=>{
  const target=update(element,x,y);endTaskDrag(list,target?.group??null);
  if(!target)return;
  const position=target.placement?{placement:target.placement,...(target.anchor_id?{anchor_id:target.anchor_id}:{})}:{};
  void moveTaskToGroup(id,target.group,position,session.group);
 };
 session.update=update;session.drop=drop;
 // Scroll only during a deliberate drag. Respect the visible viewport and any
 // scrolling ancestor of the hovered list rather than blocking ordinary swipes.
 const frame=()=>{
  if(!current()||!row.isConnected){if(current())endTaskDrag(list);return}
  if(session.point){
   const {x,y}=session.point,edge=64,header=document.querySelector('header'),nav=document.querySelector('#studioBottomMenu');
   const top=header&&header.getClientRects().length&&['sticky','fixed'].includes(getComputedStyle(header).position)?Math.max(0,header.getBoundingClientRect().bottom):0;
   const bottom=nav&&nav.getClientRects().length&&getComputedStyle(nav).position==='fixed'?Math.min(innerHeight,nav.getBoundingClientRect().top):innerHeight;
   let delta=y<top+edge?-Math.min(16,(top+edge-y)/4):y>bottom-edge?Math.min(16,(y-bottom+edge)/4):0;
   if(delta&&x>=0&&x<=innerWidth&&y>=0&&y<=innerHeight){
    let scroller=list.parentElement;
    while(scroller&&scroller!==document.body&&!(scroller.scrollHeight>scroller.clientHeight&&/(auto|scroll)/.test(getComputedStyle(scroller).overflowY)))scroller=scroller.parentElement;
    const target=scroller&&scroller!==document.body?scroller:document.scrollingElement;
    const before=target.scrollTop;target.scrollTop+=delta;
    if(before!==target.scrollTop)update(document.elementFromPoint(x,y),x,y);
   }
  }
  session.frame=requestAnimationFrame(frame);
 };
 session.frame=requestAnimationFrame(frame);
 const options={signal:session.controller.signal,capture:true};
 document.addEventListener('dragover',e=>{
  if(update(e.target,e.clientX,e.clientY)){e.preventDefault();if(e.dataTransfer)e.dataTransfer.dropEffect='move'}
 },options);
 document.addEventListener('drop',e=>{if(!current())return;e.preventDefault();drop(e.target,e.clientX,e.clientY)},options);
 document.addEventListener('dragend',()=>endTaskDrag(list),options);
 document.addEventListener('keydown',e=>{if(e.key==='Escape'){e.preventDefault();endTaskDrag(list)}},options);
 return session;
}
function connectTaskDrag(handle,row,id,auto){
 handle.title=auto?'수정 · 드래그하여 그룹 이동':'길게 누르거나 드래그하여 그룹 또는 순서 변경';
 handle.classList.add('task-drag-handle');handle.draggable=true;
 const list=row.ownerDocument.querySelector('#learningTaskList');
 handle.addEventListener('dragstart',e=>{
  if(!startTaskDrag(list,row,id,auto)){e.preventDefault();return}
  e.dataTransfer.setData('text/plain',id);e.dataTransfer.effectAllowed='move';
 });
 let touch=null,timer=0,suppressUntil=0;
 const clearHold=()=>{clearTimeout(timer);touch=null};
 const touchPoint=(e,changed=false)=>Array.from(changed?e.changedTouches:e.touches).find(t=>t.identifier===touch?.id);
 handle.addEventListener('touchstart',e=>{
  if(e.touches.length!==1)return;
  const t=e.touches[0];touch={id:t.identifier,x:t.clientX,y:t.clientY,active:false};
  timer=setTimeout(()=>{if(touch&&(touch.active=!!startTaskDrag(list,row,id,auto))){suppressUntil=Date.now()+700}},350);
 },{passive:true});
 handle.addEventListener('touchmove',e=>{
  const t=touchPoint(e);if(!t)return;
  if(!touch.active){if(Math.hypot(t.clientX-touch.x,t.clientY-touch.y)>10)clearHold();return}
  if(!list.taskDragSession||!e.cancelable){clearHold();endTaskDrag(list);return}
  e.preventDefault();list.taskDragSession.update(document.elementFromPoint(t.clientX,t.clientY),t.clientX,t.clientY);
 },{passive:false});
 handle.addEventListener('touchend',e=>{
  const t=touchPoint(e,true);if(!t)return;
  if(touch.active){e.preventDefault();suppressUntil=Date.now()+500;list.taskDragSession?.drop(document.elementFromPoint(t.clientX,t.clientY),t.clientX,t.clientY)}
  clearHold();
 },{passive:false});
 handle.addEventListener('touchcancel',()=>{clearHold();endTaskDrag(list)});
 handle.addEventListener('contextmenu',e=>{if(touch?.active)e.preventDefault()});
 handle.addEventListener('click',e=>{if(Date.now()<suppressUntil){e.preventDefault();e.stopImmediatePropagation()}},true);
}
function setTaskDate(suffix,value){
 $('#learningTaskDeadline'+suffix).value=value;paintTaskDate(suffix);
}
function paintTaskDate(suffix){
 const chosen=!!$('#learningTaskDeadline'+suffix).value;
 $('#learningTaskDeadlineClear'+suffix).hidden=!chosen;
 if(!suffix)$('#learningTaskDeadlineControl').classList.toggle('has-date',chosen||!!$('#learningTaskRepeat').value);
}
// A click on an empty date starts from today and opens the calendar. A date already chosen or half typed stays.
function pickTaskDate(suffix){
 const date=$('#learningTaskDeadline'+suffix);
 if(date.disabled||date.validity.badInput)return;
 if(!date.value)setTaskDate(suffix,today());
 try{date.showPicker?.()}catch{} // The browser may only allow its own calendar button.
}
function selectedTaskDays(suffix){
 return Array.from({length:7},(_,i)=>i).filter(i=>$('#learningTaskDay'+suffix+i).checked);
}
function setTaskRepeat(suffix,item){
 const repeat=$('#learningTaskRepeat'+suffix);repeat.value=item.repeat_daily?'daily':item.repeat_days?.length?'weekly':'';
 for(let i=0;i<7;i++)$('#learningTaskDay'+suffix+i).checked=!!item.repeat_days?.includes(i);
 syncTaskOptions(suffix);
}
function syncTaskOptions(suffix){
 const repeat=$('#learningTaskRepeat'+suffix),date=$('#learningTaskDeadline'+suffix),weekly=repeat.value==='weekly';
 $('#learningTaskDays'+suffix).hidden=!weekly;
 for(let i=0;i<7;i++)$('#learningTaskDay'+suffix+i).disabled=!weekly||repeat.disabled;
 date.disabled=!!repeat.value;
 for(const key of ['Today','Tomorrow','None']){const control=$('#learningTask'+key+suffix);if(control)control.disabled=date.disabled}
 if(date.disabled)setTaskDate(suffix,'');else paintTaskDate(suffix);
}
function taskOptions(suffix){
 const repeat=$('#learningTaskRepeat'+suffix).value,days=repeat==='weekly'?selectedTaskDays(suffix):[];
 if(repeat==='weekly'&&!days.length){$('#learningTaskStatus').textContent='반복 요일을 하나 이상 선택해 주세요.';return null}
 return {repeat_daily:repeat==='daily',repeat_days:days};
}
function openLearningTaskDeadline(item,row){
 const dialog=$('#learningTaskDeadlineDialog'),form=$('#learningTaskDeadlineEditForm'),field=$('#learningTaskDeadlineEdit');
 $('#learningTaskRepeatEdit').disabled=!!item.note_id;setTaskDate('Edit',item.deadline||'');setTaskRepeat('Edit',item.note_id?{}:item);
 fillTaskGroups($('#learningTaskGroupEdit'),$('#learningTaskList').taskGroups||[],item.group_id||'');
 const color=$('#learningTaskColorEdit'),reset=$('#learningTaskColorReset');let custom=item.color||null;
 color.value=custom||'#b9a6d8';reset.disabled=!custom;
 color.oninput=()=>{custom=color.value;reset.disabled=false};reset.onclick=()=>{custom=null;color.value='#b9a6d8';reset.disabled=true};
 const save=async deadline=>{const options=taskOptions('Edit');if(!options)return;const selected=$('#learningTaskGroupEdit').value||null;await changeLearningTask({action:'settings',id:item.id,deadline:deadline||null,...options,...(selected!==(item.group_id||null)?{group_id:selected,expected_group_id:item.group_id||null}:{}),...(custom!==(item.color||null)?{color:custom}:{})})};
 form.onsubmit=e=>{e.preventDefault();void save(field.value)};
 $('#learningTaskDeadlineRemove').onclick=()=>{setTaskDate('Edit','');void save('')};
 $('#learningTaskDeadlineCancel').onclick=()=>dialog.close();
 parkInlineForm(dialog);openInlineForm(dialog,row);
}
function dismissTaskUndo(){
 const undo=$('#learningTaskUndo');
 if(!undo)return;
 clearTimeout(undo.timer);
 if(undo===document.activeElement)$('#learningTaskList .task-completed>summary')?.focus({preventScroll:true});
 undo.parentElement.classList.remove('show');undo.remove();
}
function offerTaskUndo(id,deleted=false,move=null){
 const undo=button('실행 취소','',async()=>{
  if(learningTaskBusy||!undo.isConnected||!$('#learningTasks').getClientRects().length)return;
  undo.disabled=true;
  if(!await changeLearningTask(move||{action:deleted?'restore':'reopen',id},{offerMoveUndo:false})){
   undo.disabled=false;if(move&&undo.isConnected)studioToast($('#learningTaskStatus').textContent||'실행 취소하지 못했어요.',undo,true);return
  }
  if(move){dismissTaskUndo();revealMovedTask(id,move.group_id||'',false);studioToast('이동을 취소했어요.');return}
  const row=learningTaskEditButton(id)?.closest('.task-row');
  const parent=row?.closest('.task-group-body');if(parent)parent.open=true;
  const more=row?.closest('details.task-overflow');
  if(more)more.open=true;
  row?.querySelector('input')?.focus({preventScroll:true});
 });
 undo.id='learningTaskUndo';undo.dataset.taskId=id;undo.dataset.taskDeleted=String(deleted);undo.dataset.taskMoved=String(!!move);
 studioToast(move?'이동했어요.':deleted?'삭제했어요.':'완료했어요.',undo,true);
 if(document.activeElement===document.body)undo.focus({preventScroll:true});
 undo.timer=setTimeout(()=>{if(undo.isConnected)dismissTaskUndo()},5000);
}
// Keep only the completed history pages the learner has opened; other groups
// continue to receive just their five newest completions with an exact count.
function taskSnapshotPath(path){
 const list=$('#learningTaskList'),groups=list.taskGroups||[],known=new Set(groups.map(g=>g.id)),limits={};
 for(const group of list.querySelectorAll('.task-group')){
  const completed=group.querySelector('.task-completed');
  if(!completed?.open||!group.querySelector('.task-group-body')?.open)continue;
  const id=group.dataset.groupId,count=(list.taskItems||[]).filter(t=>t.done&&!t.expired&&(known.has(t.group_id)?t.group_id:'')===id).length;
  if(count>5)limits[id]=count;
 }
 return path+'?compact=1'+(Object.keys(limits).length?'&history_limits='+encodeURIComponent(JSON.stringify(limits)):'');
}
async function loadTaskHistory(groupId,after,control){
 const list=$('#learningTaskList'),seq=learningOverviewSequence,owner=qaIdentity(),version=taskReadVersion,meta=list.taskHistory?.[groupId];
 if(!meta||learningTaskBusy||!studioLearningInteractive())return false;
 const current=()=>owner===qaIdentity()&&seq===learningOverviewSequence&&version===taskReadVersion&&!learningTaskBusy&&!$('#learningTaskList').taskDragSession&&currentStudioView==='myLessons';
 try{
  const page=await api('learning/tasks?history_group='+encodeURIComponent(groupId)+'&after='+encodeURIComponent(after||'')+'&version='+encodeURIComponent(meta.version));
  if(!current()||!control.isConnected||list.taskHistory?.[groupId]?.version!==meta.version)return false;
  if(page.reset){
   const snapshot=await api(taskSnapshotPath('learning/tasks'));if(!current())return false;
   paintLearningTasks(snapshot.items,snapshot.groups||[],snapshot.history||null);
  }else{
   const items=[...list.taskItems],seen=new Set(items.map(t=>t.id));
   items.push(...page.items.filter(t=>!seen.has(t.id)));
   paintLearningTasks(items,list.taskGroups,{...list.taskHistory,[groupId]:page.history});
  }
  const section=[...list.querySelectorAll('.task-group')].find(el=>el.dataset.groupId===groupId);
  (section?.querySelector('[data-task-history-more]')||section?.querySelector('.task-completed>summary'))?.focus({preventScroll:true});
  $('#learningTaskStatus').textContent='';return true;
 }catch(e){if(current())$('#learningTaskStatus').textContent=e.message;return false}
}
async function changeLearningTask(data,{offerMoveUndo=true}={}){
 if(learningTaskBusy||!canUseVocabulary()||local||!studioLearningInteractive())return false;
 const identity=qaIdentity(),seq=learningOverviewSequence,status=$('#learningTaskStatus');learningTaskBusy=true;taskReadVersion++;
 const current=()=>identity===qaIdentity()&&seq===learningOverviewSequence&&currentStudioView==='myLessons';
 try{
  const {items,groups,history,move_undo}=await api(taskSnapshotPath('learning/tasks'),data);if(!current())return false;
  const moveUndo=offerMoveUndo?move_undo:null;
  if(data.action==='check'&&data.done){const row=learningTaskEditButton(data.id)?.closest('.task-group');const completed=row?.querySelector('.task-completed');if(completed)completed.open=false}
  if(data.action==='reopen'||data.action==='check'&&!data.done){if($('#learningTaskFilter').value==='done')$('#learningTaskFilter').value='all'}
  paintLearningTasks(items,groups||[],history||null);status.textContent='';
  const done=data.action==='check'&&data.done,deleted=data.action==='delete'&&data.undoable,undo=$('#learningTaskUndo');
  if(done||deleted||moveUndo||data.action==='restore'||(undo&&undo.dataset.taskDeleted!=='true'&&undo.dataset.taskMoved!=='true'&&!items.some(t=>t.done&&t.id===undo.dataset.taskId)))dismissTaskUndo();
  if($('#learningTasks').getClientRects().length){
   if(moveUndo)offerTaskUndo(data.id,false,moveUndo)
   else if(deleted||done&&items.some(t=>t.id===data.id&&t.done))offerTaskUndo(data.id,deleted);
  }
  return true;
 }catch(e){if(current())status.textContent=e.message;return false}finally{learningTaskBusy=false;taskReadVersion++}
}
$('#learningTaskNewGroup').onclick=()=>openTaskGroupEditor();
$('#learningTaskFilter').onchange=async()=>{const draft=$('#learningTaskList .task-edit');if(draft&&!await draft.commit()){ $('#learningTaskFilter').value='all';return }paintLearningTasks($('#learningTaskList').taskItems||[])};
function taskSortKey(){return 'blissful-task-sort:'+qaIdentity()}
function restoreTaskSort(){let auto=false;try{auto=localStorage.getItem(taskSortKey())==='auto'}catch{}$('#learningTaskSort').setAttribute('aria-pressed',String(auto))}
$('#learningTaskSort').onclick=()=>{
 const sort=$('#learningTaskSort'),auto=sort.getAttribute('aria-pressed')!=='true';sort.setAttribute('aria-pressed',String(auto));
 try{localStorage.setItem(taskSortKey(),auto?'auto':'manual')}catch{}
 paintLearningTasks($('#learningTaskList').taskItems||[]);
};
for(const suffix of ['', 'Edit']){
 $('#learningTaskRepeat'+suffix).addEventListener('change',()=>{
  if($('#learningTaskRepeat'+suffix).value==='weekly'&&!selectedTaskDays(suffix).length){
   const weekday=(new Date(today()+'T12:00:00Z').getUTCDay()+6)%7;$('#learningTaskDay'+suffix+weekday).checked=true;
  }
  syncTaskOptions(suffix);
 });
 syncTaskOptions(suffix);
 const date=$('#learningTaskDeadline'+suffix);
 date.addEventListener('click',()=>pickTaskDate(suffix));
 date.addEventListener('change',()=>paintTaskDate(suffix));
 $('#learningTaskDeadlineClear'+suffix).addEventListener('click',()=>{setTaskDate(suffix,'');date.focus({preventScroll:true})});
 for(const [key,offset] of [['Today',0],['Tomorrow',1],['None',null]])$('#learningTask'+key+suffix)?.addEventListener('click',()=>{
  setTaskDate(suffix,offset===null?'':new Date(Date.parse(today())+offset*86400000).toISOString().slice(0,10));
 });
}
// Some phone keyboards move Enter to the next field, so add the task here.
$('#learningTaskText').addEventListener('keydown',event=>{
 if(event.key!=='Enter'||event.isComposing||event.repeat)return;
 event.preventDefault();event.currentTarget.form.requestSubmit();
});
$('#learningTaskForm').onsubmit=async e=>{
 e.preventDefault();
 if(learningTaskBusy)return;
 const field=$('#learningTaskText'),urgent=$('#learningTaskUrgent'),important=$('#learningTaskImportant'),deadline=$('#learningTaskDeadline'),text=field.value.trim(),date=deadline.value,options=taskOptions('');
 if(!text||!options)return;
 const group=$('#learningTaskGroup').value;
 const data={action:'add',text,urgent:urgent.checked,important:important.checked,deadline:date||null,...options,...(group?{group_id:group}:{})},signature=JSON.stringify(data);
 if(taskRequestDraft?.signature!==signature)taskRequestDraft={signature,id:globalThis.crypto?.randomUUID?.()||Date.now().toString(36)+'-'+Math.random().toString(36).slice(2)+'-'+Math.random().toString(36).slice(2)};
 if(await changeLearningTask({...data,request_id:taskRequestDraft.id})){
  taskRequestDraft=null;
  if(field.value.trim()===text){field.value='';urgent.checked=important.checked=false;setTaskDate('','');setTaskRepeat('',{});$('#learningTaskDeadlineControl').open=false;}
 }
};
async function refreshTaskSnapshot(force=false){
 if(learningTaskBusy||$('#learningTaskList').taskDragSession||!canUseVocabulary()||local||currentStudioView!=='myLessons'||!$('#learningTasks').getClientRects().length||
    $('#learningTaskDeadlineDialog').open||$('#learningTaskDeadlineControl').open)return;
 if(!force&&Date.now()-taskRefreshAt<15000)return;
 taskRefreshAt=Date.now();
 const owner=qaIdentity(),seq=learningOverviewSequence,version=taskReadVersion;
 try{const d=await api(taskSnapshotPath('learning/tasks'));if(owner===qaIdentity()&&seq===learningOverviewSequence&&version===taskReadVersion&&!learningTaskBusy&&!$('#learningTaskList').taskDragSession&&currentStudioView==='myLessons'&&!$('#learningTaskDeadlineDialog').open&&!$('#learningTaskDeadlineControl').open)paintLearningTasks(d.items||[],d.groups||[],d.history||null)}catch{}
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden)void refreshTaskSnapshot()});
window.addEventListener('pageshow',()=>void refreshTaskSnapshot());
window.addEventListener('focus',()=>void refreshTaskSnapshot());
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
 controls.append(clear,kinds,month);const title=make('h3'),words=make('span','card-title-icon',reviewPathTitle);
 words.dataset.actionIcon='path';title.append(words);header.append(title,controls);
 box.append(header,tracker);progress.append(box);paint();
}
// Keep recent references separate from the three dashboard shortcuts.
function paintTodayLearning(d){
 const references=$('#learningReferenceList'),identity=qaIdentity();
 references.replaceChildren();
 const task=(parent,{title,detail,fn,icon})=>{
  const row=make('div','admin-row today-learning-row'),info=make('div','today-learning-info'),label=make('span','today-learning-label',title);
  row.dataset.learningTone='reference';label.dataset.actionIcon=icon;info.append(label);
  const snippet=make('p','tiny today-learning-detail',detail);snippet.title=detail;
  row.append(info,button('열기','secondary compact-action',()=>{if(identity===qaIdentity())fn()}),snippet);parent.append(row);
 };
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
 try{await window.StudioStudyTime?.flush();if(!current())return;const d=await api(taskSnapshotPath('learning/overview'));if(!current())return;
  paintLearningTasks(d.tasks||[],d.task_groups||[],d.task_history||null);window.StudioLearningInsights?.paint(d);paintTodayLearning(d);
  // Keep the learner's choice for the day. A new day opens on its own overview.
  const opened=identity+'|'+d.day;
  if(progressOwner!==opened){progressOwner=opened;progressPeriod=d.progress_default||'today';reviewProgressMonth=''}
  progressSnapshot={periods:d.progress_periods||{month:d.progress},day:d.day,starts:d.progress_starts,encouragements:d.encouragements};paintProgress();paintMistakeProgress(d.mistake_progress,d.review_cohorts);
  $('#myProgressOverview').hidden=false;status.textContent='';StudioFlow.placeWeek();
 }catch(e){if(current())status.textContent=e.message}
}
// Returning to Overview updates the figures without clearing an unfinished task.
async function refreshLearningProgress(){
 dismissTaskUndo();
 if($('#learningTaskFilter').value==='done')$('#learningTaskFilter').value='all';
 for(const group of document.querySelectorAll('#learningTaskList :is(.task-completed,.task-expired,.task-overflow)'))group.open=false;
 if(!progressSnapshot||!canUseVocabulary()||local)return;
 const seq=learningOverviewSequence,identity=qaIdentity(),taskVersion=taskReadVersion;
 const current=()=>seq===learningOverviewSequence&&identity===qaIdentity()&&currentStudioView==='myLessons'&&!!progressSnapshot;
 try{await window.StudioStudyTime?.flush();if(!current())return;const d=await api(taskSnapshotPath('learning/overview'));if(!current())return;
  progressSnapshot={periods:d.progress_periods||{month:d.progress},day:d.day,starts:d.progress_starts,encouragements:d.encouragements};paintProgress();
  if(taskVersion===taskReadVersion&&!learningTaskBusy&&!$('#learningTaskList').taskDragSession&&!$('#learningTaskDeadlineDialog').open&&!$('#learningTaskDeadlineControl').open)paintLearningTasks(d.tasks||[],d.task_groups||[],d.task_history||null);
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
