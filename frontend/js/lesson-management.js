// Email is explicitly requested; send only a login reminder to the verified account.
const noteEmailTargets=new WeakMap();
// Keep the current rich editor's focus during a mouse click. Its blur may
// move the viewport between pointerdown and pointerup on narrow screens.
document.addEventListener('mousedown',event=>{
 if(event.button===0&&event.target.closest('.lesson-note-actions button')&&document.activeElement?.closest('.rich-editor'))event.preventDefault();
});
function refreshLessonNoteEmailButton(f){
 const b=f.querySelector('[data-note-email]');if(b)b.disabled=!!f.dataset.saving||!noteEmailTargets.get(f)?.()?.booking;
}
function setLessonNoteEmailTarget(f,target){
 noteEmailTargets.set(f,target);const b=f.querySelector('[data-note-email]');if(!b)return;f.querySelector('[data-email-status]')?.remove();
 b.onclick=()=>sendLessonNoteEmail(b,target);
 refreshLessonNoteEmailButton(f);
}
async function sendLessonNoteEmail(b,target){
 const t=target();if(!admin||student||!t?.booking||b.disabled)return;
 b.disabled=true;const status=make('span','message');status.setAttribute('role','status');b.nextElementSibling?.matches('[data-email-status]')&&b.nextElementSibling.remove();status.dataset.emailStatus='';b.after(status);
 try{if(local||config.review)throw Error('Email is available on the live website only.');await api('admin/lesson-note-email',t);status.textContent='Email accepted by the mail service.'}
 catch(e){status.textContent=e.message}
 finally{b.disabled=false;if(b.form)refreshLessonNoteEmailButton(b.form)}
}
function lessonNoteEmailButton(target){
 const b=button('Send email','secondary',()=>sendLessonNoteEmail(b,target));return b;
}
function lockLessonNoteActions(f){
 f.dataset.saving='1';f.inert=true;
 return ()=>{delete f.dataset.saving;f.inert=false};
}

// Copy the latest earlier completed lesson's saved assignment, never a future,
// cancelled, no-show or different student's lesson. Saved notes are immutable defaults.
function historicalRows(data,owner){
 const students=data?.students||[],person=rosterStudent(data,owner);
 return (data?.items||[]).filter(n=>n.kind==='note'&&n.owner===owner&&n.historical===true).map(n=>({
  id:n.booking,student_id:owner,name:n.student_name||person?.name||'',
  student_display_name:teacherStudentName(person||{name:n.student_name},students),
  date:n.lesson_date,start:n.lesson_start||'00:00',end:n.lesson_start||'00:00',
  recordedStart:n.lesson_start||'',historical:true,status:'historical',focus:'Previous lesson',duration:0
 })).filter(r=>/^\d{4}-\d{2}-\d{2}$/.test(r.date||''));
}
function validHistoricalDate(d,t){return /^\d{4}-\d{2}-\d{2}$/.test(d||'')&&d>='1900-01-01'&&(!t||/^([01]\d|2[0-3]):[0-5]\d$/.test(t))&&Number.isFinite(seoulLessonMillis(d,t||'00:00'))}
function previousHomeworkSource(data,bookings,owner,booking,nowMs=Date.now(),draft=null){
 const all=[...bookings.filter(r=>!r.historical),...historicalRows(data,owner)];
 const current=draft||all.find(r=>r.id===booking&&r.student_id===owner);
 if(!current)return null;
 const notes=new Map();
 for(const n of (data?.items||[]))if(n.kind==='note'&&n.owner===owner&&!notes.has(n.booking))notes.set(n.booking,n);
 const earlier=all.filter(r=>r.student_id===owner&&r.id!==booking&&(r.historical||isConfirmedLesson(r))&&notes.has(r.id)&&r.date+'T'+r.start<current.date+'T'+current.start&&r.date+'T'+r.end<=current.date+'T'+current.start&&lessonHasEnded(r,nowMs)).sort(latestLessonFirst);
 if(!earlier.length)return null;
 const r=earlier[0],n=notes.get(r.id);
 return {value:typeof n.hw_today==='string'?n.hw_today:'',date:r.date,start:r.historical?r.recordedStart:r.start};
}
// Focus mode temporarily hides chrome; the two independent panel choices survive its exit.
let noteWritingFocusController;
function setNoteWritingFocus(active){noteWritingFocusController?.set(active);}
function setNoteWorkspaceCollapsed(collapsed){
 const page=$('#adminAllNotesPage'),toggle=page.querySelector('[data-note-workspace-toggle]');
 page.classList.toggle('note-nav-collapsed',collapsed);
 toggle.textContent=collapsed?'Show workspace':'Hide workspace';
 toggle.setAttribute('aria-expanded',String(!collapsed));
}
function syncNoteWritingSummaries(f){
 if(f?.id!=='inlineNoteForm')return;
 const value=name=>f.elements[name]?.value.trim()||'';
 f.querySelector('[data-note-summary="lesson"]').textContent=[value('title'),value('lesson_date'),value('lesson_start')].filter(Boolean).join(' · ');
 f.querySelector('[data-note-summary="materials"]').textContent=value('teaching_materials');
}
function resetNoteWritingLayout(editing=false,newNote=false){
 const page=$('#adminAllNotesPage'),f=$('#inlineNoteForm');
 setNoteWritingFocus(false);
 setNoteWorkspaceCollapsed(editing);
 setLearningListCollapsed(page,editing);
 page.classList.toggle('note-writing-active',editing);
 if(editing){
  for(const section of f.querySelectorAll('[data-note-details]')){
   const key=section.dataset.noteDetails;
   section.open=(key==='lesson'&&newNote)||(key==='materials'&&!f.elements.teaching_materials.value.trim());
  }
  syncNoteWritingSummaries(f);
 }
}
function installNoteWritingLayout(){
 const page=$('#adminAllNotesPage'),f=$('#inlineNoteForm');
 // A long student name or enlarged text can wrap above the sticky formatting toolbar.
 const heading=page.querySelector(':scope > .teacher-page-heading');
 if(heading&&typeof ResizeObserver==='function'){
  new ResizeObserver(()=>f.style.setProperty('--note-heading-height',heading.offsetHeight+'px')).observe(heading);
 }
 noteWritingFocusController=bindStudioWritingFocus(page,page.querySelector('[data-inline-focus]'),'note-editor-focus');
 page.querySelector('[data-note-workspace-toggle]').onclick=()=>setNoteWorkspaceCollapsed(!page.classList.contains('note-nav-collapsed'));
 f.addEventListener('input',()=>syncNoteWritingSummaries(f));
 f.addEventListener('change',()=>syncNoteWritingSummaries(f));
 f.addEventListener('invalid',event=>{const section=event.target.closest('[data-note-details]');if(section)section.open=true},true);
}
installNoteWritingLayout();

let noteContextSerial=0;
function showNoteStudentContext(f,data,owner){
 if(!admin||student||!f||!owner)return;
 const person=rosterStudent(data,owner);if(!person)return;
 const compact=f.id==='inlineNoteForm';let box=f.querySelector('.note-student-context');if(!box){box=make(compact?'details':'section','note-student-context'+(compact?' note-compact-context':''));f.prepend(box)}
 const seq=String(++noteContextSerial);box.dataset.seq=seq;const meta=make('div','note-student-meta'),level=currentStudentLevel(data,owner),art=make('div','note-context-plant');meta.append(make('h3','',teacherStudentName(person,data.students)),make('p','tiny','Date of Birth · '+studentBirthAge(person.birth_date)));const line=make('div','level-summary');line.append(make('span','tiny','Level'),levelChip(level),make('span','tiny',levelName(level)));meta.append(line,make('p','tiny','Private'));art.textContent='Loading plant…';if(compact){const summary=make('summary','','Student profile · '+teacherStudentName(person,data.students)),body=make('div','note-student-context-body');body.append(meta,art);box.replaceChildren(summary,body);box.open=false}else box.replaceChildren(meta,art);
 teacherStudentLearning(owner,true).then(d=>{
  if(!admin||student||box.dataset.seq!==seq||!box.isConnected)return;
  const {g,show}=gardenView(d.garden,'student:'+owner,'noteGarden'+seq);
  const image=make('div');
  const label=show(image,'noteGardenMeaning'+seq);
  art.replaceChildren(image,label||make('p','tiny',g.phase));
 }).catch(()=>{if(box.dataset.seq===seq&&box.isConnected)art.textContent='Could not load plant.'});
}
function clearNoteStudentContexts(){document.querySelectorAll('.note-student-context').forEach(x=>{x.dataset.seq='';x.remove()});}
// Upload a new file without leaving the note: it joins the library, is linked to
// this note, and optionally reaches the student's materials in the same step.
function mountNoteMaterialUpload(f,row,{owner,lesson,attached}){
 f.querySelector('.note-material-upload')?.remove();
 if(!owner||local||config.review)return;
 const box=make('div','note-material-upload'),file=make('input'),share=make('label','check'),send=make('input'),status=make('p','tiny');
 file.type='file';file.accept='.pdf,.png,.jpg,.jpeg,.txt,.docx,.xlsx,.pptx';file.hidden=true;file.setAttribute('aria-label','새 수업 자료 파일');
 send.type='checkbox';send.checked=true;share.append(send,document.createTextNode('학생의 수업 자료에도 바로 올리기 (학생에게 알림이 가요)'));
 status.setAttribute('role','status');
 const pick=button('새 자료 올리기','primary',()=>file.click());
 // File choices and the share option are not lesson-note fields or draft edits.
 for(const type of ['input','change'])box.addEventListener(type,e=>e.stopPropagation());
 file.addEventListener('change',async()=>{
  const chosen=file.files?.[0];if(!chosen||pick.disabled)return;
  const shared=send.checked,replaces=attached||!!f.elements.library_material_id.value,identity=qaIdentity(),current=()=>box.isConnected&&identity===qaIdentity();
  pick.disabled=send.disabled=true;setStudioNotice(status,'올리는 중…','info');let saved=false;
  try{
   const attachment=await readAttachment(file),title=chosen.name.replace(/\.[^.]+$/,'').slice(0,160);
   const {id}=await api('admin/material-library',{action:'save',title,tags:'',text:'',attachment});
   if(!current())return;
   setNoteLibrarySelection(f,{id,title,attachment});saved=true;
   if(shared)await api('admin/material-library',{action:'assign',ids:[id],owners:[owner],lesson_id:lesson});
   if(current())setStudioNotice(status,(shared?'올렸어요. 학생의 수업 자료에서 바로 볼 수 있고, 일지를 저장하면 일지에도 첨부돼요.':'올렸어요. 일지를 저장하면 일지에 첨부돼요.')+(replaces?' 일지에는 파일이 하나만 첨부되어 이전 파일은 새 파일로 바뀌어요.':''),'success');
  }catch(e){if(current())setStudioNotice(status,(saved?'자료는 올라갔지만 학생에게 보내지 못했어요. ':'')+e.message,'error')}
  finally{file.value='';pick.disabled=send.disabled=false}
 });
 row.prepend(pick);box.append(file,share,status);row.after(box);
}
// Optional assignment metadata and context are shared across every note editor.
function enhanceTeacherNoteForm(f,n,data,owner,booking,bookings=[]){
 let options=f.querySelector('.homework-note-options');
 if(!options){
  options=make('details','homework-note-options');options.append(make('summary','','Homework options'));
  const fields=make('div','fields'),goal=make('select'),deadline=make('input');goal.name='hw_goal';deadline.name='hw_deadline';deadline.type='date';
  for(const [value,label] of [['','Not linked'],['read','Reading'],['listen','Listening'],['shadow','Shadowing'],['write','Writing']])goal.append(new Option(label,value));
  const g=make('label','','Learning goal'),d=make('label','','Due date (optional)');g.append(goal);d.append(deadline);fields.append(g,d);options.append(fields,studioFeatureDescription('Students choose Accept to add assigned homework to their own To-do List.','Info'));
  f.elements.hw_today.closest('label').after(options);
 }
 if(!f.elements.library_material_id){const field=make('input');field.type='hidden';field.name='library_material_id';f.append(field);}
 f.elements.library_material_id.value=n?.library_material_id||'';
 f.querySelector('.note-library-picker')?.remove();const libraryRow=make('div','board-actions note-library-picker'),libraryStatus=make('span','tiny',n?.library_material_id?'Library material selected':'');libraryStatus.dataset.noteLibraryStatus='';const clear=button('Clear selection','secondary',()=>{f.elements.library_material_id.value='';libraryStatus.textContent='';clear.hidden=true;f.dispatchEvent(new Event('input',{bubbles:true}))});
 clear.hidden=!f.elements.library_material_id.value;clear.dataset.noteLibraryClear='';
 libraryRow.append(button('Choose from Material Library','secondary',()=>openTeacherMaterialLibrary({owner,lesson:booking,form:f})),clear,libraryStatus);f.elements.teaching_materials.closest('label').after(libraryRow);mountNoteMaterialUpload(f,libraryRow,{owner,lesson:n&&!n.unwritten||bookings.some(r=>r.id===booking)?booking:'',attached:!!n?.attachment});
 f.elements.hw_goal.value=n?.hw_goal||'';f.elements.hw_deadline.value=n?.hw_deadline||'';options.open=!!(n?.hw_goal||n?.hw_deadline);
 f.querySelector('.previous-lesson-context')?.remove();
 const current=bookings.find(r=>r.id===booking)||{date:n?.lesson_date||f.elements.lesson_date?.value||today(),start:n?.lesson_start||f.elements.lesson_start?.value||'00:00'};
 const prior=(data?.items||[]).filter(r=>r.kind==='note'&&r.owner===owner&&r.booking!==booking&&r.lesson_date&&r.lesson_date<=current.date)
  .filter(r=>{const b=bookings.find(b=>b.id===r.booking);return (b?r.lesson_date+(b.start||'00:00'):r.lesson_date+(r.lesson_start||'00:00'))<current.date+(current.start||'00:00')})
  .sort((a,b)=>b.lesson_date.localeCompare(a.lesson_date)||Number(b.created||0)-Number(a.created||0))[0];
 if(prior){
  const context=make('details','previous-lesson-context');context.append(make('summary','','Previous lesson · '+prior.lesson_date));
  const body=make('div','lesson-context-copy');body.append(make('strong','',prior.title||'Lesson Note'));if(prior.teaching_materials)body.append(make('p','tiny',prior.teaching_materials));
  const text=make('div','extra-text');renderRich(text,prior.text,prior.rich);body.append(text);
  if(prior.hw_today)body.append(homeworkBlock('Previous homework',prior.hw_today));
  body.append(button('Reuse lesson content','secondary',()=>{if(f.elements.text.value.trim()&&!confirm('Replace current lesson content with the previous lesson?'))return;setRichEditor(f,prior.text,prior.rich);if(!f.elements.teaching_materials.value)f.elements.teaching_materials.value=prior.teaching_materials||'';f.dispatchEvent(new Event('input',{bubbles:true}));}));context.append(body);if(f.id==='inlineNoteForm')f.elements.hw_previous.closest('label').before(context);else f.elements.title.closest('label').before(context);
 }
 if(f.id==='inlineNoteForm'){
  f.querySelector('[data-inline-private]')?.remove();
  if(!booking&&!n){
   const block=make('div','teacher-private-editor');block.dataset.inlinePrivate='';
   const source=make('textarea');source.name='teacher_private';source.maxLength=8000;
   block.append(source);f.querySelector('.lesson-note-actions').before(block);installPrivateNotePopup(f);
  }
  if(booking&&n){const privateNote=(data.items||[]).find(x=>x.kind==='teacher_lesson_note'&&x.owner===owner&&x.booking===booking);const privateButton=button('Private note','secondary',()=>openPrivateLessonMemo({id:booking,student_id:owner,date:n.lesson_date,name:n.student_name||''},privateNote));privateButton.dataset.inlinePrivate='';f.querySelector('.note-save-actions').before(privateButton)}
 }
 if(!f.querySelector('[data-preview-note]')){
  const preview=button('Student preview','secondary',()=>{
   const dialog=managementDialog('lessonStudentPreview','Student preview'),body=dialog.querySelector('[id$="Body"]');
   const draft=noteDraftSnapshot(f);body.append(make('h3','',draft.title||'Lesson Note'));const content=make('div','extra-text');renderLessonBody(content,draft,{learner:true});body.append(content);
   if(draft.hw_goal||draft.hw_deadline)body.append(make('p','tiny',[homeworkGoalNames[draft.hw_goal],draft.hw_deadline].filter(Boolean).join(' · ')));
   showTemporaryDialog(dialog);
  });preview.dataset.previewNote='';f.querySelector('.lesson-note-actions').prepend(preview);
 }
}
function fillLessonFields(f,n,data,owner,booking,name,date,bookings=[]){
 StudioLessonNoteFields.fillMaterials(f,n,data,owner);
 enhanceTeacherNoteForm(f,n,data,owner,booking,bookings);
 showNoteStudentContext(f,data,owner);
 f.querySelector('[data-lesson-heading]').textContent=defaultNoteTitle(teacherStudentName(rosterStudent(data,owner)||{name},data.students),date);
 const source=n?null:previousHomeworkSource(data,bookings,owner,booking);
 f.elements.hw_previous.value=n?(n.hw_previous||''):(source?.value||'');f.elements.hw_today.value=n?.hw_today||'';
 const hint=f.querySelector('[data-hw-source]');
 if(hint)hint.textContent=source?.value?'Auto-filled from '+source.date+(source.start?' · '+source.start:'')+' (editable)':'';
 const p=data?.items.find(x=>x.kind==='teacher_lesson_note'&&x.owner===owner&&x.booking===booking);f.elements.teacher_private.value=p?.text||'';f.dataset.privateSaved=p?.text||'';f.querySelector('[data-private-status]').textContent=p?.updated?'Last saved · '+lessonTimestamp(p.updated):'';
 f.querySelector('[data-save-private]').disabled=!booking;f.dataset.privateOwner=owner||'';f.dataset.privateBooking=booking||'';
}
function lessonTimestamp(t){return new Intl.DateTimeFormat('en-GB',{timeZone:'Asia/Seoul',dateStyle:'medium',timeStyle:'short'}).format(new Date(Number(t)*1000))}
function hasLessonHomework(value){return typeof value==='string'&&!!value.trim()}
function homeworkBlock(label,value,empty='미등록'){
 const box=make('div','lesson-hw-block');
 const assigned=hasLessonHomework(value),text=make('div',assigned?'lesson-hw-text':'lesson-hw-text studio-learning-empty',assigned?value:empty);
 box.append(make('div','lesson-hw-label',label),text);return box;
}
// The current assignment leads the student's lesson list; the previous one stays available on request.
function lessonHomeworkSummary(n,failed=false){
 const box=make('div','lesson-hw-side');
 box.append(homeworkBlock('이번 숙제',n?.hw_today,failed?'불러오지 못했습니다.':'등록된 숙제가 없어요.'));
 if(hasLessonHomework(n?.hw_previous)){
  const previous=make('details','lesson-hw-previous');
  previous.append(make('summary','','지난 숙제'),make('div','lesson-hw-text',n.hw_previous));
  box.append(previous);
 }
 return box;
}
const lessonHomeworkActions={in_progress:'이어서 작성',completed:'숙제 보기'};
function lessonRecordBody(r,n,{failed=false,canAnswer=false}={}){
 const body=make('div','lesson-record-body');
 if(!n&&!failed){body.append(make('p','tiny','아직 등록된 수업 일지가 없어요.'));return body}
 const actions=make('div','lesson-record-actions'),when=studentDateLabel(r.date);
 const open=button('수업 일지 보기','secondary lesson-note-link',()=>showLessonNote(r.id,r.date));
 open.setAttribute('aria-label',when+' 수업 일지 보기');actions.append(open);
 if(canAnswer&&hasLessonHomework(n?.hw_today)){
  const label=lessonHomeworkActions[n.homework_status]||'숙제하기';
  const answer=button(label,(n.homework_status==='completed'?'secondary':'primary')+' lesson-homework-link',()=>showLessonNote(r.id,r.date,{homework:true}));
  answer.setAttribute('aria-label',when+' '+label);actions.append(answer);
 }
 body.append(lessonHomeworkSummary(n,failed),actions);
 return body;
}
function renderLessonBody(el,n,{learner=qaIdentity().startsWith('student:')}={}){el.replaceChildren();if(n.student_name&&n.lesson_date&&!el.closest('.extra-item'))el.append(make('div','lesson-auto-heading',defaultNoteTitle(n.student_name,n.lesson_date)));const content=make('div','lesson-note-main');renderRich(content,n.text,n.rich);if(n.teaching_materials)el.append(homeworkBlock('교재 (Teaching Materials)',n.teaching_materials));const previous=homeworkBlock('HW from previous class:',n.hw_previous),today=homeworkBlock("HW from today's class:",n.hw_today,learner?studioLearningPrompts.homework:undefined);if(hasLessonHomework(n.hw_previous))previous.querySelector('.lesson-hw-text').dataset.lessonSpeech='';content.dataset.lessonSpeech='';if(hasLessonHomework(n.hw_today)){today.querySelector('.lesson-hw-text').dataset.lessonSpeech='';if(n.hw_goal||n.hw_deadline)today.append(make('p','tiny',[homeworkGoalNames[n.hw_goal],n.hw_deadline?'Due '+n.hw_deadline:''].filter(Boolean).join(' · ')))}el.append(previous,content,today);return el}
{
 const form=$('#noteForm'),save=form.querySelector('[data-save-private]');
 save.onclick=async()=>{
  const {privateOwner:owner,privateBooking:booking}=form.dataset;
  const message=form.querySelector('[data-private-status]'),text=form.elements.teacher_private.value;
  const current=()=>isManagedStudent(owner)&&form.dataset.privateOwner===owner&&form.dataset.privateBooking===booking;
  if(save.disabled||!booking||!current())return;
  save.disabled=true;
  try{
   await extraAction({action:'teacher_lesson_note',owner,booking,text});
   if(!current())return;
   form.dataset.privateSaved=text;
   message.textContent='Saved · '+lessonTimestamp(Date.now()/1000);
   if($('#lessonOverviewDialog').open)await refreshLessonOverview();
   if(!current())return;
   await refreshInlineLessonOverview(owner);
  }catch(error){if(current())message.textContent=error.message}
  finally{if(current())save.disabled=false}
 };
}
function managementDialog(id,title){
 const dialog=make('dialog'),head=make('div','month'),heading=make('h2','',title),body=make('div');
 dialog.id=id;
 heading.id=id+'Title';
 body.id=id+'Body';
 dialog.setAttribute('aria-labelledby',heading.id);
 head.append(heading,button('Close','secondary',()=>dialog.close()));
 dialog.append(head,body);
 document.body.append(dialog);
 return dialog;
}
const inviteStudentDialog=managementDialog('inviteStudentDialog','Invite student');
$('#inviteStudentOpen').onclick=()=>{if(!admin||student)return;const el=$('#inviteStudentDialogBody'),form=make('form'),name=make('input'),email=make('input'),nl=make('label','','Name (optional)'),em=make('label','','Email'),status=make('p','message'),send=submitButton('Send invitation', 'secondary');name.maxLength=100;email.type='email';email.required=true;email.maxLength=200;nl.append(name);em.append(email);status.setAttribute('role','status');form.append(nl,em,send,status);el.replaceChildren(form);form.onsubmit=async e=>{e.preventDefault();if(!admin||student||send.disabled)return;if(local){status.textContent='Email invitations are available on the live server only.';return}const recipient=email.value.trim();if(!confirm('Send account invitation to '+recipient+'?'))return;send.disabled=true;try{await api('admin/account-invitation',{name:name.value.trim(),email:recipient,confirmed:true});if(admin&&!student&&inviteStudentDialog.open){status.textContent='Invitation accepted by the email service.';form.reset();invitedStudentDirectory=true;studentDirectoryPage=1;await loadExtras()}}catch(err){status.textContent=err.message}finally{send.disabled=false}};inviteStudentDialog.showModal()};
inviteStudentDialog.addEventListener('close',()=>$('#inviteStudentDialogBody').replaceChildren());
inviteStudentDialog.classList.add('studio-compact-dialog');
$('#teacherLogout').addEventListener('click',()=>{if(inviteStudentDialog.open)inviteStudentDialog.close();$('#inviteStudentDialogBody').replaceChildren()});
const overviewDialog=managementDialog('lessonOverviewDialog','Lesson Overview');
const goalsDialog=managementDialog('learningGoalsDialog','Learning Goals');
let overviewOwner=null,goalOwner=null,overviewEpoch=0,goalEpoch=0;
async function openLessonOverview(owner){if(!admin)return;overviewOwner=owner;if(!overviewDialog.open)overviewDialog.showModal();await refreshLessonOverview()}
function lessonOverviewRows(data,bookings,owner){
 const upcoming=[],completed=[];
 for(const r of bookings){
  if(r.student_id!==owner)continue;
  if(['no_show','cancelled'].includes(r.status)||isCompletedLesson(r))completed.push(r);
  else if(isUpcomingLesson(r))upcoming.push(r);
 }
 for(const r of historicalRows(data,owner))(lessonHasEnded(r)?completed:upcoming).push(r);
 return {upcoming:upcoming.sort(compareLessonStart),completed:completed.sort(latestLessonFirst)};
}
function paintLessonOverview(el,data,bookings,owner,inline=false){const heading=make('div','inline-overview-heading');heading.append(make('h3','','Lesson Overview'),button('Add date note','secondary',()=>{if(overviewDialog.open)overviewDialog.close();void openAllStudentNotes(owner,true)}));el.replaceChildren(heading);const notes=new Map(),priv=new Map();for(const n of data.items){if(n.owner!==owner)continue;if(n.kind==='note')notes.set(n.booking,n);else if(n.kind==='teacher_lesson_note')priv.set(n.booking,n)}const {upcoming,completed}=lessonOverviewRows(data,bookings,owner);for(const [title,rows] of [['Upcoming reservations · 예약된 수업',upcoming],['Lesson history · 지난 수업',completed]]){el.append(make('h3','',title));const list=make('div','lesson-overview-table');if(!rows.length)list.append(make('p','tiny','No lessons yet.'));const pager=make('div','journey-pager'),size=inline?2:Math.max(1,rows.length);function paint(page){const batch=studioListPage(rows,page,size);list.replaceChildren();if(!rows.length)list.append(make('p','tiny','No lessons yet.'));for(const r of batch.items){const n=notes.get(r.id),p=priv.get(r.id),row=make('div','lesson-overview-row');const date=homeworkBlock('Lesson date · 수업 날짜',r.historical?r.date+(r.recordedStart?'\n'+r.recordedStart:''):r.date+'\n'+r.start+'–'+r.end+' · '+r.duration+' min');date.append(r.status==='no_show'?studentNoShowLabel():make('p','tiny',r.historical?(lessonHasEnded(r)?'Previous lesson · 과거 기록':'Planned note · 예정 기록'):r.status==='cancelled'?'Cancelled':lessonHasEnded(r)?'Completed':r.status));const topic=homeworkBlock('Lesson content · 가르친 내용',n?.title,'Not recorded · 미작성');topic.classList.add('overview-content');if(n?.teaching_materials)topic.append(homeworkBlock('교재 (Teaching Materials)',n.teaching_materials));if(n?.text||n?.rich){const content=make('div','overview-taught-content');renderRich(content,n.text,n.rich);topic.append(content)}const prev=homeworkBlock('HW from previous class:',n?.hw_previous),today=homeworkBlock("HW from today's class:",n?.hw_today),privateCell=make('div','lesson-hw-block overview-private');date.classList.add('overview-date');prev.classList.add('overview-previous');today.classList.add('overview-today');privateCell.append(make('div','lesson-hw-label','Private note · 비공개'));if(p?.text?.trim())privateCell.append(make('div','lesson-hw-text',p.text));if(r.historical||['paid','demo','no_show','cancelled'].includes(r.status)){privateCell.append(button(p?.text?.trim()?'Edit private note':'Private note 쓰기','secondary overview-private-button',()=>openPrivateLessonMemo(r,p)))}else if(!p?.text?.trim()){privateCell.append(make('p','tiny','수업 확정 후 작성 가능'))}row.append(date,prev,topic,today,privateCell);const actions=make('div','lesson-overview-actions');if(isConfirmedLesson(r)||n)actions.append(button('Write / edit lesson notes','secondary',()=>openCalendarNote(r)));if(canMarkStudentNoShow(r))actions.append(studentNoShowButton(r));date.append(actions);list.append(row)}studioPager(pager,batch,paint)}paint(1);el.append(list,pager)}}
async function refreshInlineLessonOverview(owner){
 const el=$('#adminStudentDetails .student-inline-overview'),epoch=studentDirectoryEpoch;
 const current=()=>isManagedStudent(owner,epoch)&&el?.isConnected&&el.dataset.owner===owner;
 if(!current())return;
 try{
  const [data,bookings]=await loadTeacherLessonData();
  if(!current()||!rosterStudent(data,owner))return;
  extraData=data;
  paintLessonOverview(el,data,bookings,owner,true);
 }catch(error){if(current())el.textContent=error.message}
}
async function refreshLessonOverview(){const owner=overviewOwner,epoch=++overviewEpoch,el=$('#lessonOverviewDialogBody');if(!admin||!owner||!overviewDialog.open)return;el.textContent='Loading…';try{const [data,bookings]=await loadTeacherLessonData();if(!admin||owner!==overviewOwner||epoch!==overviewEpoch||!overviewDialog.open)return;const person=rosterStudent(data,owner);if(!person)throw Error('Student not found.');$('#lessonOverviewDialogTitle').textContent=teacherStudentName(person,data.students)+' · Lesson overview';paintLessonOverview(el,data,bookings,owner)}catch(e){if(epoch===overviewEpoch&&overviewDialog.open)el.textContent=e.message}}
function inlineStudentGoal(data,owner){
 const form=make('form','student-goal-inline'),label=make('label','','Learning goal · Private'),field=make('textarea'),status=make('p','tiny'),save=submitButton('', 'secondary'),latest=make('p','tiny');
 field.rows=2;field.maxLength=4000;field.required=true;field.placeholder='Learning goal / next steps';label.append(field);status.setAttribute('role','status');
 const rows=data.items.filter(r=>r.kind==='learning_goal'&&r.owner===owner).sort((a,b)=>b.created-a.created);
 const current=rows[0];field.value=current?.text||'';save.textContent=current?'Save changes':'Save goal';
 latest.textContent=current?'Last updated: '+lessonTimestamp(current.updated||current.created):'No goals recorded.';
 form.append(label,save,button('History / Add goal','link',()=>openLearningGoals(owner)),latest,status);
 form.onsubmit=async e=>{e.preventDefault();if(save.disabled||!isManagedStudent(owner)||!field.value.trim())return;const text=field.value.trim();if(current&&text===current.text){status.textContent='No changes';return}save.disabled=true;try{
  await extraAction({action:current?'learning_goal_edit':'learning_goal_add',owner,...(current?{id:current.id}:{}),text});
  if(form.isConnected&&isManagedStudent(owner)){if(current){current.text=text;current.updated=Date.now()/1000;latest.textContent='Last updated: '+lessonTimestamp(current.updated);status.textContent='Saved'}else{status.textContent='Saved';try{await loadExtras()}catch(_){save.disabled=true;status.textContent='Saved. Refresh the student record before editing again.';return}}}
 }catch(e){if(form.isConnected)status.textContent=e.message}finally{if(form.isConnected&&!status.textContent.startsWith('Saved. Refresh'))save.disabled=false}};
 return form;
}

// Expand note dialogs within the viewport without losing the current draft.
function addNoteFullscreen(dialog){
 const head=dialog.firstElementChild,close=head.lastElementChild;
 if(head.querySelector('[data-note-fullscreen]'))return;
 const toggle=button('Full screen','secondary');
 toggle.dataset.noteFullscreen='1';
 close.before(toggle);dialog.classList.add('expandable-note-dialog');
 bindStudioWritingFocus(dialog,toggle,'note-fullscreen');
}
const privateDraftDialog=managementDialog('privateDraftDialog',"Private note");
addNoteFullscreen(privateDraftDialog);
let privateDraftSource=null;
function installPrivateNotePopup(form){
 const source=form.elements.teacher_private,wrapper=source?.closest('.teacher-private-editor');
 if(!wrapper||wrapper.querySelector('[data-open-private-note]'))return;
 const opener=button('Open private note','secondary',()=>{
  if(!admin||student||!form.isConnected||privateDraftDialog.open)return;
  if(form.dataset.privateOwner!==undefined&&(!form.dataset.privateOwner||!form.dataset.privateBooking))return;
  privateDraftSource={form,source,owner:form.dataset.privateOwner,booking:form.dataset.privateBooking};
  const body=privateDraftDialog.querySelector('[id$="Body"]'),field=make('textarea');
  field.rows=12;field.maxLength=source.maxLength;field.value=source.value;field.setAttribute('aria-label','Private note');
  const status=make('p','message');status.setAttribute('role','status');
  const save=button('Save private note','primary',async()=>{
   const target=privateDraftSource;
   if(!admin||student||!target||target.form!==form||!form.isConnected||target.owner!==form.dataset.privateOwner||target.booking!==form.dataset.privateBooking){privateDraftDialog.close();return}
   source.value=field.value;source.dispatchEvent(new Event('input',{bubbles:true}));
   const existing=form.querySelector('[data-save-private]');
   if(!existing){privateDraftDialog.close();return}
   if(existing.disabled){status.textContent='Choose a lesson first.';return}
   save.disabled=true;
   try{await existing.onclick();if(privateDraftSource!==target||!privateDraftDialog.open)return;if(source.value===(form.dataset.privateSaved||''))privateDraftDialog.close();else status.textContent=form.querySelector('[data-private-status]')?.textContent||'Could not save private note.'}finally{save.disabled=false}
  });
  if(!form.querySelector('[data-save-private]'))save.textContent='Apply to lesson draft';
  body.replaceChildren(make('p','tiny','학생에게 공개되지 않습니다.'),field,save,status);privateDraftDialog.showModal();field.focus();
 });
 opener.dataset.openPrivateNote='1';source.hidden=true;source.classList.add('private-note-source');source.after(opener);
}
privateDraftDialog.addEventListener('close',()=>{privateDraftSource=null;privateDraftDialog.querySelector('[id$="Body"]').replaceChildren()});
$('#teacherLogout').addEventListener('click',()=>{if(privateDraftDialog.open)privateDraftDialog.close();privateDraftSource=null;privateDraftDialog.querySelector('[id$="Body"]').replaceChildren()});
for(const id of ['noteForm'])installPrivateNotePopup($('#'+id));
const memoDialog=managementDialog('privateLessonMemoDialog',"Private note");
addNoteFullscreen(memoDialog);
function openPrivateLessonMemo(r,p){if(!admin)return;const el=$('#privateLessonMemoDialogBody');el.replaceChildren(make('p','lesson-auto-heading',defaultNoteTitle(teacherBookingName(r),r.date)),make('p','tiny','학생에게 공개되지 않습니다.'));const f=make('form'),ta=make('textarea','');ta.rows=7;ta.maxLength=8000;ta.value=p?.text||'';ta.setAttribute('aria-label','Private note');const save=submitButton('Save private note');const msg=make('p','message');f.append(ta,save,msg);el.append(f);f.onsubmit=async e=>{e.preventDefault();if(!admin)return;save.disabled=true;try{await extraAction({action:'teacher_lesson_note',owner:r.student_id,booking:r.id,text:ta.value});memoDialog.close();await refreshLessonOverview();await refreshInlineLessonOverview(r.student_id)}catch(err){msg.textContent=err.message}finally{save.disabled=false}};memoDialog.showModal()}
async function openLearningGoals(owner){if(!admin)return;goalOwner=owner;if(!goalsDialog.open)goalsDialog.showModal();await refreshLearningGoals()}
async function refreshLearningGoals(){
 const owner=goalOwner,epoch=++goalEpoch,el=$('#learningGoalsDialogBody');
 const valid=()=>admin&&!student&&goalOwner===owner&&epoch===goalEpoch&&goalsDialog.open;
 if(!valid()||!owner)return;el.textContent='Loading…';
 try{
  const d=await workspace();if(!valid())return;const person=rosterStudent(d,owner);if(!person)throw Error('Student not found.');
  $('#learningGoalsDialogTitle').textContent=teacherStudentName(person,d.students)+' · Learning goals';
  el.replaceChildren(studioFeatureDescription('관리자만 볼 수 있는 학습 목표 기록입니다.'));
  const form=make('form'),ta=make('textarea');ta.rows=3;ta.maxLength=4000;ta.required=true;ta.placeholder='Learning goal / progress / next steps';ta.setAttribute('aria-label','New learning goal');
  const submit=submitButton('Add learning goal · 목표 기록 추가');const msg=make('p','message');msg.setAttribute('role','status');form.append(ta,submit,msg);el.append(form,make('h3','','Goal history · 학습 목표 기록'));
  async function refreshAfterSave(){if(isManagedStudent(owner)){try{await loadExtras()}catch(_){}}if(valid())await refreshLearningGoals()}
  form.onsubmit=async e=>{e.preventDefault();if(!valid()||!ta.value.trim())return;submit.disabled=true;try{await extraAction({action:'learning_goal_add',owner,text:ta.value});await refreshAfterSave()}catch(err){if(valid())msg.textContent=err.message}finally{submit.disabled=false}};
  const goals=d.items.filter(x=>x.kind==='learning_goal'&&x.owner===owner).sort((a,b)=>b.created-a.created);
  if(!goals.length)el.append(make('p','tiny','No learning goals recorded yet.'));
  for(const g of goals){
   const card=make('div','learning-goal-entry'),head=make('div','goal-stamp'),body=make('p','goal-text',g.text);
   const stamp=make('span','tiny',lessonTimestamp(g.created)+(g.updated?' · Edited '+lessonTimestamp(g.updated):''));
   const controls=make('div','board-actions'),edit=button('Edit · 수정','secondary',()=>{
    if(!valid()||card.querySelector('form'))return;
    const f=make('form'),field=make('textarea'),notice=make('p','message'),save=submitButton('Save changes');
    field.value=g.text;field.rows=3;field.required=true;field.maxLength=4000;field.setAttribute('aria-label','Edit learning goal');notice.setAttribute('role','status');
    const actions=make('div','board-actions');actions.append(save,button('Cancel','secondary',()=>{f.remove();body.hidden=false;edit.disabled=false}));f.append(field,actions,notice);body.hidden=true;edit.disabled=true;card.append(f);field.focus();
    f.onsubmit=async e=>{e.preventDefault();if(!valid()||!field.value.trim())return;save.disabled=true;try{await extraAction({action:'learning_goal_edit',owner,id:g.id,text:field.value});await refreshAfterSave()}catch(err){if(valid())notice.textContent=err.message}finally{save.disabled=false}};
   });
   controls.append(edit,button('Delete · 삭제','danger',async()=>{if(!valid()||!confirm('이 목표 기록을 삭제할까요?'))return;try{await extraAction({action:'learning_goal_delete',owner,id:g.id});await refreshAfterSave()}catch(e){if(valid())msg.textContent=e.message}}));head.append(stamp,controls);card.append(head,body);el.append(card);
  }
 }catch(e){if(valid())el.textContent=e.message}
}
const studentLevelDialog=managementDialog('studentLevelDialog','Assign level · 레벨 평가');
let levelOwner=null,levelEpoch=0;
async function openStudentLevel(owner){if(!admin||student)return;levelOwner=owner;if(!studentLevelDialog.open)studentLevelDialog.showModal();await refreshStudentLevel();}
async function refreshStudentLevel(){const owner=levelOwner,epoch=++levelEpoch,el=$('#studentLevelDialogBody');if(!admin||student||!owner||!studentLevelDialog.open)return;el.textContent='Loading…';try{const d=await workspace();if(!admin||student||owner!==levelOwner||epoch!==levelEpoch||!studentLevelDialog.open)return;const person=rosterStudent(d,owner);if(!person)throw Error('Student not found.');$('#studentLevelDialogTitle').textContent=teacherStudentName(person,d.students)+' · Level assessment';const current=currentStudentLevel(d,owner);el.replaceChildren(make('p','tiny','Private · 학생에게 공개되지 않는 내부 회화 평가입니다.'),make('p','tiny','CEFR A1–C2 기준을 참고하며 A0는 자체 입문 단계입니다.'));const summary=make('div','level-summary');summary.append(make('span','tiny','Current level'),levelChip(current),make('span','',levelName(current)));el.append(summary);const form=make('form'),label=make('label','','Level'),sel=make('select');sel.setAttribute('aria-label','Assign level');for(const [l,n] of LEVELS){const opt=make('option','',l==='unassessed'?n:l+' – '+n);opt.value=l;sel.append(opt)}sel.value=current;label.append(sel);const nl=make('label','','Assessment notes (optional)'),ta=make('textarea');ta.rows=3;ta.maxLength=4000;ta.spellcheck=true;ta.placeholder='Reason for this assessment / observations';nl.append(ta);const save=submitButton('Save assessment');const msg=make('p','message');form.append(label,nl,save,msg);el.append(form,make('h3','','Level history'));form.onsubmit=async e=>{e.preventDefault();if(!admin||student||owner!==levelOwner)return;save.disabled=true;try{await extraAction({action:'student_level_set',owner,level:sel.value,text:ta.value});await loadExtras();if(levelOwner===owner&&studentLevelDialog.open)await refreshStudentLevel()}catch(err){msg.textContent=err.message;save.disabled=false}};const rows=studentLevelHistory(d,owner);if(!rows.length)el.append(make('p','tiny','No assessments recorded yet.'));for(const r of rows){const card=make('div','learning-goal-entry'),transition=make('div','level-history-transition');transition.append(levelChip(r.previous_level||'unassessed'),make('span','','→'),levelChip(r.level),make('span','tiny',levelName(r.level)));card.append(make('p','tiny',lessonTimestamp(r.created)),transition);if(r.text)card.append(make('div','extra-text',r.text));el.append(card)}}catch(e){if(admin&&levelOwner===owner&&epoch===levelEpoch)el.textContent=e.message}}
studentLevelDialog.addEventListener('close',()=>{levelOwner=null;levelEpoch++;$('#studentLevelDialogBody').replaceChildren()});
$('#teacherLogout').addEventListener('click',()=>{if(studentLevelDialog.open)studentLevelDialog.close();levelOwner=null;levelEpoch++;$('#studentLevelDialogBody').replaceChildren();$('#adminStudentList').replaceChildren();$('#adminStudentDetails').replaceChildren()});
const profileNotesDialog=managementDialog('profileNotesDialog','Private notes · 학생 비공개 메모');
addNoteFullscreen(profileNotesDialog);
let profileNoteOwner=null,profileNoteEpoch=0;
async function openProfileNotes(owner){if(!admin)return;profileNoteOwner=owner;if(!profileNotesDialog.open)profileNotesDialog.showModal();await refreshProfileNotes()}
async function refreshProfileNotes(){const owner=profileNoteOwner,epoch=++profileNoteEpoch,el=$('#profileNotesDialogBody');if(!admin||!owner||!profileNotesDialog.open)return;el.textContent='Loading…';try{const d=await workspace();if(!admin||profileNoteOwner!==owner||epoch!==profileNoteEpoch||!profileNotesDialog.open)return;const person=rosterStudent(d,owner);if(!person)throw Error('Student not found.');$('#profileNotesDialogTitle').textContent=teacherStudentName(person,d.students)+' · Private notes';const form=make('form'),field=make('textarea'),save=submitButton('Save private note'),status=make('p','message');field.rows=8;field.maxLength=8000;field.required=true;field.setAttribute('aria-label','Private student note');status.setAttribute('role','status');form.append(field,save,status);form.onsubmit=async e=>{e.preventDefault();if(!admin||student||profileNoteOwner!==owner||epoch!==profileNoteEpoch||!profileNotesDialog.open||!field.value.trim())return;save.disabled=true;try{await extraAction({action:'profile_note_add',owner,text:field.value.trim()});if(admin&&profileNoteOwner===owner&&epoch===profileNoteEpoch&&profileNotesDialog.open)await refreshProfileNotes()}catch(err){status.textContent=err.message}finally{save.disabled=false}};el.replaceChildren(form,make('h3','','Private note history · 비공개 메모 기록'));const goals=d.items.filter(x=>x.kind==='teacher_profile_note'&&x.owner===owner).sort((a,b)=>b.created-a.created);if(!goals.length)el.append(make('p','tiny','No private notes recorded yet.'));for(const g of goals){const card=make('div','learning-goal-entry'),head=make('div','goal-stamp');head.append(make('span','tiny',lessonTimestamp(g.created)),button('Delete · 삭제','danger',async()=>{if(!admin||profileNoteOwner!==owner||!confirm('이 비공개 메모를 삭제할까요?'))return;try{await extraAction({action:'profile_note_delete',owner,id:g.id});await refreshProfileNotes()}catch(e){alert(e.message)}}));card.append(head,make('p','goal-text',g.text));el.append(card)}}catch(e){if(epoch===profileNoteEpoch&&profileNotesDialog.open)el.textContent=e.message}}
for(const [d,clear] of [[overviewDialog,()=>{overviewOwner=null;overviewEpoch++}],[goalsDialog,()=>{goalOwner=null;goalEpoch++}],[profileNotesDialog,()=>{profileNoteOwner=null;profileNoteEpoch++}],[memoDialog,()=>{}]])d.addEventListener('close',()=>{clear();d.querySelector('[id$="Body"]').replaceChildren()});
// Clear all private DOM and cached teacher data when leaving the teacher account.
$('#teacherLogout').addEventListener('click',()=>{clearNoteStudentContexts();for(const d of [memoDialog,goalsDialog,overviewDialog,profileNotesDialog]){if(d.open)d.close();d.querySelector('[id$="Body"]').replaceChildren()}for(const id of ['noteForm']){const f=$('#'+id);f.elements.teacher_private.value='';f.dataset.privateOwner='';f.dataset.privateBooking='';f.dataset.privateSaved='';f.querySelector('[data-private-status]').textContent=''}extraData=null;});

// Native browser spelling suggestions for lesson editors, boards, comments, reviews and notes.
// No external proofreading API or transmission of private notes is introduced by this code.
const spellingSelector='textarea, [contenteditable="true"], input[name="title"], input[name="expression"], input[name="meaning"]';
function enableSpelling(el){if(!el.matches?.(spellingSelector))return;el.spellcheck=true;if(!el.hasAttribute('lang'))el.lang='en';}
function enableSpellingWithin(root){enableSpelling(root);root.querySelectorAll?.(spellingSelector).forEach(enableSpelling);}
enableSpellingWithin(document);new MutationObserver(records=>{for(const record of records)for(const node of record.addedNodes)if(node.nodeType===1)enableSpellingWithin(node)}).observe(document.body,{childList:true,subtree:true});
document.addEventListener('focusin',e=>enableSpelling(e.target));
// Browser dictionary support varies by OS/browser. English is the initial editor language.
const spellingHelp=make('div','tiny spelling-help');spellingHelp.textContent='Spelling · 맞춤법: 밑줄이 표시된 단어를 우클릭(모바일은 길게 누르기)하여 브라우저의 교정 제안을 확인하세요.';
const spellingStyle=document.createElement('style');spellingStyle.textContent='.spelling-help{margin:4px 0;color:var(--muted)}';document.head.append(spellingStyle);
// The initial teacher forms add their spelling hints when their editors mount.


// After an explicit document selection, free the mobile reading viewport.
function setLearningListCollapsed(page,collapsed){
 const toggle=page?.querySelector('[data-learning-list-toggle]');
 if(!toggle)return null;
 page.classList.toggle('learning-list-collapsed',collapsed);
 toggle.textContent=collapsed?toggle.dataset.expandLabel:toggle.dataset.collapseLabel;
 toggle.setAttribute('aria-expanded',String(!collapsed));
 return toggle;
}
function collapseLearningListOnMobile(pageId){
 if(!compactStudyMedia.matches)return;
 const page=document.getElementById(pageId);
 if(!page||page.classList.contains('learning-list-collapsed'))return;
 setLearningListCollapsed(page,true)?.focus();
}
// A compact list toggle shared by the student and teacher document workspaces.
for(const [pageId,listClass,showLabel,hideLabel] of [
 ['studentMaterialsPage','student-material-list','자료 목록 보기','자료 목록 접기'],
 ['adminMaterialsPage','teacher-list-pane','Show materials','Hide materials'],
 ['adminAllNotesPage','teacher-list-pane','Show notes','Hide notes']
]){
 const page=document.getElementById(pageId),pane=page?.querySelector('.'+listClass),heading=page?.querySelector('.teacher-page-heading');
 if(!pane||!heading||heading.querySelector('[data-learning-list-toggle]'))continue;
 pane.id=pane.id||pageId+'ListPane';
 const toggle=button(hideLabel,'secondary compact-action',()=>setLearningListCollapsed(page,!page.classList.contains('learning-list-collapsed')));
 toggle.dataset.learningListToggle='1';toggle.dataset.expandLabel=showLabel;toggle.dataset.collapseLabel=hideLabel;
 toggle.setAttribute('aria-controls',pane.id);
 // Keep the disclosure directly adjacent to the list/detail workspace.
 if(pageId==='studentMaterialsPage'||pageId==='adminAllNotesPage')heading.append(toggle);else pane.parentElement.before(toggle);
 setLearningListCollapsed(page,page.classList.contains('learning-list-collapsed'));
}
