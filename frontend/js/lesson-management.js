// Email is explicitly requested; send only a login reminder to the verified account.
const noteEmailTargets=new WeakMap();
// Keep the current rich editor's focus during a mouse click. Its blur may
// move the viewport between pointerdown and pointerup on narrow screens.
document.addEventListener('mousedown',event=>{
 if(event.button===0&&event.target.closest('.lesson-note-actions button')&&document.activeElement?.closest('.rich-editor'))event.preventDefault();
});
// The button can sit in the page heading and still belong to its form.
function noteEmailButton(f){return [...f.elements].find(el=>el.matches('[data-note-email]'))}
function refreshLessonNoteEmailButton(f){
 const b=noteEmailButton(f);if(b)b.disabled=!!f.dataset.saving||!noteEmailTargets.get(f)?.()?.booking;
}
function setLessonNoteEmailTarget(f,target){
 noteEmailTargets.set(f,target);const b=noteEmailButton(f);if(!b)return;b.parentElement.querySelector('[data-email-status]')?.remove();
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
 f.dataset.saving='1';f.inert=true;refreshLessonNoteEmailButton(f);
 return ()=>{delete f.dataset.saving;f.inert=false};
}

// Copy the latest earlier lesson's saved assignment, never a later, cancelled,
// no-show or different student's lesson. Homework saved before that lesson ends counts too.
function historicalRows(data,owner){
 const students=data?.students||[],person=rosterStudent(data,owner);
 return (data?.items||[]).filter(n=>n.kind==='note'&&n.owner===owner&&n.historical===true).map(n=>({
  id:n.booking,student_id:owner,name:n.student_name||person?.name||'',
  student_display_name:teacherStudentName(person||{name:n.student_name},students),
  date:n.lesson_date,start:n.lesson_start||'00:00',end:n.lesson_start||'00:00',
  recordedStart:n.lesson_start||'',historical:true,private_only:!!n.private_only,status:'historical',focus:'Previous lesson',duration:0
 })).filter(r=>/^\d{4}-\d{2}-\d{2}$/.test(r.date||''));
}
function validHistoricalDate(d,t){return /^\d{4}-\d{2}-\d{2}$/.test(d||'')&&d>='1900-01-01'&&(!t||/^([01]\d|2[0-3]):[0-5]\d$/.test(t))&&Number.isFinite(seoulLessonMillis(d,t||'00:00'))}
function previousHomeworkSource(data,bookings,owner,booking,nowMs=Date.now(),draft=null){
 const all=[...bookings.filter(r=>!r.historical),...historicalRows(data,owner)];
 const current=draft||all.find(r=>r.id===booking&&r.student_id===owner);
 if(!current)return null;
 const notes=new Map();
 for(const n of (data?.items||[]))if(n.kind==='note'&&!n.private_only&&n.owner===owner&&!notes.has(n.booking))notes.set(n.booking,n);
 const earlier=all.filter(r=>r.student_id===owner&&r.id!==booking&&(r.historical||isConfirmedLesson(r))&&notes.has(r.id)&&r.date+'T'+r.start<current.date+'T'+current.start&&r.date+'T'+r.end<=current.date+'T'+current.start&&(lessonHasEnded(r,nowMs)||hasLessonHomework(notes.get(r.id).hw_today))).sort(latestLessonFirst);
 if(!earlier.length)return null;
 const r=earlier[0],n=notes.get(r.id);
 return {value:typeof n.hw_today==='string'?n.hw_today:'',date:r.date,start:r.historical?r.recordedStart:r.start,created:Number(n.created)||0};
}
// A blank saved before the assignment existed was never a choice, so it may still be filled.
// A later blank is left alone: the teacher cleared it.
function lateHomework(source,savedAt){return hasLessonHomework(source?.value)&&source.created>Number(savedAt)?source.value:''}
// Focus mode temporarily hides chrome; the two independent panel choices survive its exit.
let noteWritingFocusController,closeNoteMenu=null;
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
 f.querySelector('[data-note-summary="lesson"]').textContent=value('title');
 f.querySelector('[data-note-summary="materials"]').textContent=value('teaching_materials');
 $('#noteWritingDate').textContent=[value('lesson_date'),value('lesson_start')].filter(Boolean).join(' · ');
}
function paintNotesHeading(){
 const person=allNotesData&&rosterStudent(allNotesData,allNotesOwner);
 if(person)$('#adminAllNotesHeading').textContent=teacherStudentName(person,allNotesData.students)+($('#adminAllNotesPage').classList.contains('note-writing-active')?'':' · All lesson notes');
}
// Last homework is in view whenever there is any; an empty field stays one row.
function showPreviousHomework(f){
 const section=f.querySelector('[data-note-details=previous]');
 if(section)section.open=!!f.elements.hw_previous.value.trim();
}
function resetNoteWritingLayout(editing=false,newNote=false){
 const page=$('#adminAllNotesPage'),f=$('#inlineNoteForm');
 setNoteWritingFocus(false);
 setNoteWorkspaceCollapsed(editing);
 setLearningListCollapsed(page,editing);
 page.classList.toggle('note-writing-active',editing);
 paintNotesHeading();
 const more=page.querySelector('.note-more-menu');
 closeNoteMenu??=bindStudioDropdown(more,more.querySelector('div'));
 if(editing){
  // A new record needs its date first; otherwise writing comes first.
  const lesson=f.querySelector('[data-note-details=lesson]');
  if(newNote)f.querySelector('.note-main-writing').before(lesson);else f.querySelector('[data-note-details=private]').after(lesson);
  for(const section of f.querySelectorAll('[data-note-details]')){
   const key=section.dataset.noteDetails;
   section.open=(key==='lesson'&&newNote)||(key==='materials'&&!f.elements.teaching_materials.value.trim())||key==='today';
  }
  showPreviousHomework(f);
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
 const more=page.querySelector('.note-more-menu');
 studioMoreControl(more.querySelector('summary'),'더보기');
 noteWritingFocusController=bindStudioWritingFocus(page,page.querySelector('[data-inline-focus]'),'note-editor-focus');
 page.querySelector('[data-note-workspace-toggle]').onclick=()=>{closeNoteMenu?.(true);setNoteWorkspaceCollapsed(!page.classList.contains('note-nav-collapsed'))};
 f.addEventListener('input',()=>syncNoteWritingSummaries(f));
 f.addEventListener('change',()=>syncNoteWritingSummaries(f));
 f.addEventListener('invalid',event=>{const section=event.target.closest('[data-note-details]');if(section)section.open=true},true);
}
installNoteWritingLayout();

let noteContextSerial=0;
function showNoteStudentContext(f,data,owner){
 if(!admin||student||!f||!owner)return;
 const person=rosterStudent(data,owner);if(!person)return;
 const compact=f.id==='inlineNoteForm';let box=f.querySelector('.note-student-context');if(!box){box=make(compact?'details':'section','note-student-context'+(compact?' note-compact-context':''));if(compact)f.querySelector('.lesson-note-actions').before(box);else f.prepend(box)}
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
function mountNoteMaterialUpload(f,row,{owner,lesson}){
 f.querySelector('.note-material-upload')?.remove();
 if(!owner||local||config.review)return;
 const box=make('div','note-material-upload'),file=make('input'),share=make('label','check'),send=make('input'),status=make('p','tiny');
 file.type='file';file.multiple=true;file.accept='.pdf,.png,.jpg,.jpeg,.txt,.docx,.xlsx,.pptx';file.hidden=true;file.setAttribute('aria-label','새 수업 자료 파일');
 send.type='checkbox';send.checked=true;share.append(send,document.createTextNode('학생 수업 자료에도 올리기 · 알림 발송'));
 status.setAttribute('role','status');
 const pick=button('새 자료 올리기','secondary',()=>file.click());
 // File choices and the share option are not lesson-note fields or draft edits.
 for(const type of ['input','change'])box.addEventListener(type,e=>e.stopPropagation());
 file.addEventListener('change',async()=>{
  const chosen=Array.from(file.files||[]);if(!chosen.length||pick.disabled)return;
  const shared=send.checked,identity=qaIdentity(),current=()=>box.isConnected&&identity===qaIdentity();
  pick.disabled=send.disabled=true;setStudioNotice(status,'올리는 중…','info');let saved=false;
  try{
   if(chosen.length>STUDIO_ATTACHMENT_MAX)throw Error('파일은 '+STUDIO_ATTACHMENT_MAX+'개까지 첨부할 수 있어요.');
   for(const each of chosen){const problem=attachmentProblem(each);if(problem)throw Error(each.name+' · '+problem)}
   const files=[];
   for(const [index,each] of chosen.entries()){
    setStudioNotice(status,'올리는 중… '+(index+1)+'/'+chosen.length,'info');
    files.push({id:await uploadAttachmentFile(each),name:each.name});
    if(!current())return;
   }
   const rest=chosen.length-1,title=chosen[0].name.replace(/\.[^.]+$/,'').slice(0,140)+(rest?' 외 '+rest+'개':'');
   const {id}=await api('admin/material-library',{action:'save',title,tags:'',text:'',attachment_files:files.map(each=>each.id)});
   if(!current())return;
   setNoteLibrarySelection(f,{id,title,attachment:{name:files[0].name,more:files.slice(1)}});saved=true;
   if(shared)await api('admin/material-library',{action:'assign',ids:[id],owners:[owner],lesson_id:lesson});
   if(current())setStudioNotice(status,(shared?'올렸어요. 학생의 수업 자료에서 바로 볼 수 있고, 일지를 저장하면 일지에도 첨부돼요.':'올렸어요. 일지를 저장하면 일지에 첨부돼요.'),'success');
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
 libraryRow.append(button('자료실에서 선택','secondary',()=>openTeacherMaterialLibrary({owner,lesson:booking,form:f})),clear,libraryStatus);f.elements.teaching_materials.closest('label').after(libraryRow);mountNoteMaterialUpload(f,libraryRow,{owner,lesson:!n?.private_only&&(n&&!n.unwritten||bookings.some(r=>r.id===booking))?booking:''});
 f.elements.hw_goal.value=n?.hw_goal||'';f.elements.hw_deadline.value=n?.hw_deadline||'';options.open=!!(n?.hw_goal||n?.hw_deadline);
 f.querySelector('.previous-lesson-context')?.remove();
 const current=bookings.find(r=>r.id===booking)||{date:n?.lesson_date||f.elements.lesson_date?.value||today(),start:n?.lesson_start||f.elements.lesson_start?.value||'00:00'};
 const prior=(data?.items||[]).filter(r=>r.kind==='note'&&!r.private_only&&r.owner===owner&&r.booking!==booking&&r.lesson_date&&r.lesson_date<=current.date)
  .filter(r=>{const b=bookings.find(b=>b.id===r.booking);return (b?r.lesson_date+(b.start||'00:00'):r.lesson_date+(r.lesson_start||'00:00'))<current.date+(current.start||'00:00')})
  .sort((a,b)=>b.lesson_date.localeCompare(a.lesson_date)||Number(b.created||0)-Number(a.created||0))[0];
 if(prior){
  const context=make('details','previous-lesson-context');const when=make('summary','','Previous lesson · '+prior.lesson_date);when.title=when.textContent;context.append(when);
  const body=make('div','lesson-context-copy');body.append(make('strong','',prior.title||'Lesson Note'));if(prior.teaching_materials)body.append(make('p','tiny',prior.teaching_materials));
  const text=make('div','extra-text');renderRich(text,prior.text,prior.rich);body.append(text);
  if(prior.hw_today)body.append(homeworkBlock('Previous homework',prior.hw_today));
  body.append(button('Reuse lesson content','secondary',()=>{if(f.elements.text.value.trim()&&!confirm('Replace current lesson content with the previous lesson?'))return;setRichEditor(f,prior.text,prior.rich);if(!f.elements.teaching_materials.value)f.elements.teaching_materials.value=prior.teaching_materials||'';f.dispatchEvent(new Event('input',{bubbles:true}));}));context.append(body);if(f.id==='inlineNoteForm'){
   // The date sits on the heading row; phones show its month and day only.
   when.setAttribute('aria-label',when.textContent);when.replaceChildren(make('span','note-heading-long','Previous lesson · '+prior.lesson_date.slice(0,5)),prior.lesson_date.slice(5));
   f.elements.hw_previous.closest('label').after(context);
  }else f.elements.title.closest('label').before(context);
 }
 fillPrivateNote(f,data,owner,booking);
}
// The teacher-only note is part of the editor and is saved by the same Save buttons.
// Only an unsaved change enters the private draft or the save request.
function fillPrivateNote(f,data,owner,booking){
 const text=(data?.items||[]).find(x=>x.kind==='teacher_lesson_note'&&x.owner===owner&&x.booking===booking)?.text||'';
 const field=f.elements.teacher_private,unavailable=!booking&&f.id!=='inlineNoteForm';
 // Folded for every note; saving the open note keeps it open.
 if(field.value!==text||!text)field.closest('details').open=false;
 field.value=unavailable?'':text;field.disabled=unavailable;
 f.dataset.privateSaved=text;syncPrivateNote(f);
}
// The folded row says only that a note exists, never what it says.
function syncPrivateNote(f){f.querySelector('[data-note-summary="private"]').textContent=f.elements.teacher_private.value.trim()?'작성됨':''}
function clearPrivateNote(f){f.elements.teacher_private.value='';f.elements.teacher_private.closest('details').open=false;f.dataset.privateSaved='';syncPrivateNote(f)}
for(const id of ['noteForm','inlineNoteForm']){
 const field=$('#'+id).elements.teacher_private,fold=field.closest('details');
 field.addEventListener('input',()=>syncPrivateNote(field.form));
 // Unfolding is the only step before writing, like opening a notepad.
 fold.addEventListener('toggle',()=>{if(fold.open&&!field.disabled)field.focus({preventScroll:true})});
}
function privateNoteChange(f){
 const text=f.elements.teacher_private.value;
 return text===(f.dataset.privateSaved||'')?{}:{teacher_private:text};
}
// True when only the teacher's memo would be saved. Homework carried over from the last
// lesson and left as it was is not something the teacher wrote for the student.
// Emptying a shared note is never mistaken for saving its unchanged memo.
function onlyPrivateNote(f,x,files,shared){
 const previous=f.elements.hw_previous,carried=previous.dataset.carried||'';
 const written=carried&&x.hw_previous===carried?{...x,hw_previous:''}:x;
 if(StudioLessonNoteFields.hasContent(written)||x.library_material_id||files.count()||'attachment_files' in x)return false;
 return 'teacher_private' in x||!shared&&!!f.elements.teacher_private.value.trim();
}
function fillLessonFields(f,n,data,owner,booking,name,date,bookings=[]){
 StudioLessonNoteFields.fillMaterials(f,n,data,owner);
 enhanceTeacherNoteForm(f,n,data,owner,booking,bookings);
 showNoteStudentContext(f,data,owner);
 f.querySelector('[data-lesson-heading]').textContent=defaultNoteTitle(teacherStudentName(rosterStudent(data,owner)||{name},data.students),date);
 const source=n?null:previousHomeworkSource(data,bookings,owner,booking);
 f.elements.hw_previous.value=n?(n.hw_previous||''):(source?.value||'');f.elements.hw_previous.dataset.carried=source?.value||'';f.elements.hw_today.value=n?.hw_today||'';
 const hint=f.querySelector('[data-hw-source]');
 if(hint)hint.textContent=source?.value?'Auto-filled from '+source.date+(source.start?' · '+source.start:'')+' (editable)':'';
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
function lessonRecordBody(r,n,{failed=false,canAnswer=false}={}){
 const body=make('div','lesson-record-body');
 if(!n&&!failed){body.append(make('p','tiny','아직 등록된 수업 일지가 없어요.'));return body}
 const actions=make('div','lesson-record-actions'),when=studentDateLabel(r.date);
 const open=button('수업 일지 보기','secondary lesson-note-link',()=>showLessonNote(r.id,r.date));
 open.setAttribute('aria-label',when+' 수업 일지 보기');actions.append(open);
 if(canAnswer&&hasLessonHomework(n?.hw_today)){
  const label=homeworkActionLabel(n.homework_status);
  const answer=button(label,(n.homework_status==='completed'?'secondary':'primary')+' lesson-homework-link',()=>showLessonNote(r.id,r.date,{homework:true}));
  answer.setAttribute('aria-label',when+' '+label);actions.append(answer);
 }
 body.append(lessonHomeworkSummary(n,failed),actions);
 return body;
}
function renderLessonBody(el,n,{learner=qaIdentity().startsWith('student:')}={}){el.replaceChildren();if(n.student_name&&n.lesson_date&&!el.closest('.extra-item'))el.append(make('div','lesson-auto-heading',defaultNoteTitle(n.student_name,n.lesson_date)));const content=make('div','lesson-note-main');renderRich(content,n.text,n.rich);if(n.teaching_materials)el.append(homeworkBlock('교재 (Teaching Materials)',n.teaching_materials));const previous=homeworkBlock('HW from previous class:',n.hw_previous),today=homeworkBlock("HW from today's class:",n.hw_today,learner?studioLearningPrompts.homework:undefined);if(hasLessonHomework(n.hw_previous))previous.querySelector('.lesson-hw-text').dataset.lessonSpeech='';content.dataset.lessonSpeech='';if(hasLessonHomework(n.hw_today)){today.querySelector('.lesson-hw-text').dataset.lessonSpeech='';if(n.hw_goal||n.hw_deadline)today.append(make('p','tiny',[homeworkGoalNames[n.hw_goal],n.hw_deadline?'Due '+n.hw_deadline:''].filter(Boolean).join(' · ')))}el.append(previous,content,today);return el}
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
$('#inviteStudentOpen').onclick=()=>{if(!admin||student)return;const el=$('#inviteStudentDialogBody'),form=make('form'),name=make('input'),email=make('input'),nl=make('label','','Name (optional)'),em=make('label','','Email'),status=make('p','message'),send=submitButton('Send invitation', 'secondary');name.maxLength=100;email.type='email';email.required=true;email.maxLength=200;nl.append(name);em.append(email);status.setAttribute('role','status');form.append(nl,em,send,status);el.replaceChildren(form);form.onsubmit=async e=>{e.preventDefault();if(!admin||student||send.disabled)return;if(local){status.textContent='Email invitations are available on the live server only.';return}const recipient=email.value.trim();send.disabled=true;try{await api('admin/account-invitation',{name:name.value.trim(),email:recipient,confirmed:true});if(admin&&!student&&inviteStudentDialog.open){status.textContent='Invitation accepted by the email service.';form.reset();invitedStudentDirectory=true;studentDirectoryPage=1;await loadExtras()}}catch(err){status.textContent=err.message}finally{send.disabled=false}};openInlineForm(inviteStudentDialog,$('#inviteStudentOpen').closest('.student-directory-heading'))};
inviteStudentDialog.addEventListener('close',()=>$('#inviteStudentDialogBody').replaceChildren());
inviteStudentDialog.classList.add('studio-compact-dialog');
$('#teacherLogout').addEventListener('click',()=>{if(inviteStudentDialog.open)inviteStudentDialog.close();$('#inviteStudentDialogBody').replaceChildren()});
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
function paintLessonOverview(el,data,bookings,owner,inline=false){const heading=make('div','inline-overview-heading');heading.append(make('h3','','Lesson Overview'),button('Add date note','secondary',()=>{void openAllStudentNotes(owner,true)}));el.replaceChildren(heading);const notes=new Map(),priv=new Map();for(const n of data.items){if(n.owner!==owner)continue;if(n.kind==='note')notes.set(n.booking,n);else if(n.kind==='teacher_lesson_note')priv.set(n.booking,n)}const {upcoming,completed}=lessonOverviewRows(data,bookings,owner);for(const [title,rows] of [['Upcoming reservations · 예약된 수업',upcoming],['Lesson history · 지난 수업',completed]]){el.append(make('h3','',title));const list=make('div','lesson-overview-table');if(!rows.length)list.append(make('p','tiny','No lessons yet.'));const pager=make('div','journey-pager'),size=inline?2:Math.max(1,rows.length);function paint(page){const batch=studioListPage(rows,page,size);list.replaceChildren();if(!rows.length)list.append(make('p','tiny','No lessons yet.'));for(const r of batch.items){const n=notes.get(r.id),p=priv.get(r.id),row=make('div','lesson-overview-row');const date=homeworkBlock('Lesson date · 수업 날짜',r.historical?r.date+(r.recordedStart?' · '+r.recordedStart:''):r.date+' · '+r.start+'–'+r.end+' · '+r.duration+' min');date.append(r.status==='no_show'?studentNoShowLabel(r):make('p','tiny',r.historical?(lessonHasEnded(r)?'Previous lesson · 과거 기록':'Planned note · 예정 기록'):r.status==='cancelled'?'Cancelled':lessonHasEnded(r)?'Completed':r.status));const topic=homeworkBlock('Lesson content · 가르친 내용',n?.private_only?'':n?.title,'Not recorded · 미작성');topic.classList.add('overview-content');if(n?.teaching_materials)topic.append(homeworkBlock('교재 (Teaching Materials)',n.teaching_materials));if(n?.text||n?.rich){const content=make('div','overview-taught-content');renderRich(content,n.text,n.rich);topic.append(content)}const prev=homeworkBlock('HW from previous class:',n?.hw_previous),today=homeworkBlock("HW from today's class:",n?.hw_today),privateCell=make('div','lesson-hw-block overview-private');date.classList.add('overview-date');prev.classList.add('overview-previous');today.classList.add('overview-today');privateCell.append(make('div','lesson-hw-label','Private note · 비공개'));if(p?.text?.trim())privateCell.append(make('div','lesson-hw-text',p.text));if(r.historical||['paid','demo','no_show','cancelled'].includes(r.status)){privateCell.append(button(p?.text?.trim()?'Edit private note':'Private note 쓰기','secondary overview-private-button',()=>editOverviewPrivateNote(privateCell,r,p)))}else if(!p?.text?.trim()){privateCell.append(make('p','tiny','수업 확정 후 작성 가능'))}row.append(date,prev,topic,today,privateCell);const actions=make('div','lesson-overview-actions');if(isConfirmedLesson(r)||n)actions.append(button('Write / edit lesson notes','secondary',()=>openCalendarNote(r)));if(canMarkStudentNoShow(r))actions.append(studentNoShowButton(r));date.append(actions);list.append(row)}studioPager(pager,batch,paint)}paint(1);el.append(list,pager)}}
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
function inlineStudentGoal(data,owner,open=false){
 const root=make('div','student-goal-block'),form=make('form','student-goal-inline'),label=make('label','','Learning goal · Private'),field=make('textarea'),status=make('p','tiny'),save=submitButton('', 'secondary'),latest=make('p','tiny');
 field.rows=2;field.maxLength=4000;field.required=true;field.placeholder='Learning goal / next steps';label.append(field);status.setAttribute('role','status');
 const rows=data.items.filter(r=>r.kind==='learning_goal'&&r.owner===owner).sort((a,b)=>b.created-a.created);
 const current=rows[0];field.value=current?.text||'';save.textContent=current?'Save changes':'Save goal';
 latest.textContent=current?'Last updated: '+lessonTimestamp(current.updated||current.created):'No goals recorded.';
 form.append(label,save,latest,status);root.append(form,teacherRecords(data,owner,{
  kind:'learning_goal',title:'Goal history · 학습 목표 기록',add:'learning_goal_add',edit:'learning_goal_edit',remove:'learning_goal_delete',max:4000,open,
  question:'이 목표 기록을 삭제할까요?',changed:next=>root.replaceWith(inlineStudentGoal(next,owner,true))}));
 form.onsubmit=async e=>{e.preventDefault();if(save.disabled||!isManagedStudent(owner)||!field.value.trim())return;const text=field.value.trim();if(current&&text===current.text){status.textContent='No changes';return}save.disabled=true;try{
  await extraAction({action:current?'learning_goal_edit':'learning_goal_add',owner,...(current?{id:current.id}:{}),text});
  if(form.isConnected&&isManagedStudent(owner)){if(current){current.text=text;current.updated=Date.now()/1000;latest.textContent='Last updated: '+lessonTimestamp(current.updated);status.textContent='Saved'}else{status.textContent='Saved';try{await loadExtras()}catch(_){save.disabled=true;status.textContent='Saved. Refresh the student record before editing again.';return}}}
 }catch(e){if(form.isConnected)status.textContent=e.message}finally{if(form.isConnected&&!status.textContent.startsWith('Saved. Refresh'))save.disabled=false}};
 return root;
}

// Lesson Overview keeps its private notes in the row: the same cell opens for writing.
function editOverviewPrivateNote(cell,r,p){
 if(!admin||cell.querySelector('form'))return;
 const shown=[...cell.children].slice(1),f=make('form','overview-private-form'),field=make('textarea'),message=make('p','message'),save=submitButton('Save'),actions=make('div','board-actions');
 field.rows=4;field.maxLength=8000;field.value=p?.text||'';field.setAttribute('aria-label','Private note · 비공개 메모');message.setAttribute('role','status');
 actions.append(save,button('Cancel','secondary',()=>{f.remove();for(const el of shown)el.hidden=false}));
 f.append(field,actions,message);for(const el of shown)el.hidden=true;cell.append(f);field.focus();
 f.onsubmit=async e=>{
  e.preventDefault();if(!admin||save.disabled)return;save.disabled=true;
  try{
   await extraAction({action:'teacher_lesson_note',owner:r.student_id,booking:r.id,text:field.value});
   if(!admin)return;
   studioToast('저장했어요');
   await refreshInlineLessonOverview(r.student_id);
  }catch(err){setStudioNotice(message,err.message,'error')}finally{save.disabled=false}
 };
}
// Teacher-only history kept in the student's record: unfold, then add, edit or delete in place.
function teacherRecords(data,owner,{kind,title,add,edit,remove,max,question,open=false,changed=null}){
 const root=make('details','teacher-records'),summary=make('summary','',title+' '),count=make('span','tiny'),form=make('form'),field=make('textarea'),message=make('p','message'),save=submitButton('Add'),list=make('div','teacher-record-list');
 const valid=()=>admin&&!student&&root.isConnected&&isManagedStudent(owner);
 summary.append(count);root.open=open;
 field.rows=3;field.maxLength=max;field.required=true;field.setAttribute('aria-label',title);message.setAttribute('role','status');
 form.append(field,save,message);root.append(summary,form,list);
 async function run(change,control,text){
  control.disabled=true;setStudioNotice(message);
  try{
   await extraAction({owner,...change});
   const next=await workspace();
   if(!valid())return true;
   extraData=next;studioToast(text);
   if(changed)changed(next);else paint(next);
   return true;
  }catch(e){if(valid())setStudioNotice(message,e.message,'error');return false}
  finally{control.disabled=false}
 }
 form.onsubmit=async e=>{
  e.preventDefault();const text=field.value.trim();
  if(!valid()||!text||save.disabled)return;
  if(await run({action:add,text},save,'저장했어요'))field.value='';
 };
 function editRecord(row,card,body,controls){
  const f=make('form'),input=make('textarea'),apply=submitButton('Save'),actions=make('div','board-actions');
  input.value=row.text;input.rows=3;input.required=true;input.maxLength=max;input.setAttribute('aria-label',title);
  actions.append(apply,button('Cancel','secondary',()=>{f.remove();body.hidden=controls.hidden=false}));
  f.append(input,actions);body.hidden=controls.hidden=true;card.append(f);input.focus();
  f.onsubmit=e=>{e.preventDefault();const text=input.value.trim();if(valid()&&text&&!apply.disabled)void run({action:edit,id:row.id,text},apply,'저장했어요')};
 }
 function paint(source){
  const rows=source.items.filter(x=>x.kind===kind&&x.owner===owner).sort((a,b)=>b.created-a.created);
  count.textContent=rows.length?String(rows.length):'';list.replaceChildren();
  for(const row of rows){
   const card=make('div','learning-goal-entry'),head=make('div','goal-stamp'),body=make('p','goal-text',row.text),controls=make('div','board-actions');
   if(edit)controls.append(button('수정','secondary',()=>editRecord(row,card,body,controls)));
   const del=button('삭제','danger',()=>{if(valid()&&!del.disabled&&confirm(question))void run({action:remove,id:row.id},del,'삭제했어요')});
   controls.append(del);
   head.append(make('span','tiny',lessonTimestamp(row.created)+(row.updated?' · Edited '+lessonTimestamp(row.updated):'')),controls);
   card.append(head,body);list.append(card);
  }
 }
 paint(data);return root;
}
// Clear all private DOM and cached teacher data when leaving the teacher account.
$('#teacherLogout').addEventListener('click',()=>{clearNoteStudentContexts();$('#adminStudentList').replaceChildren();$('#adminStudentDetails').replaceChildren();for(const id of ['noteForm','inlineNoteForm'])clearPrivateNote($('#'+id));extraData=null;});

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
 studioFoldControl(toggle,!collapsed,toggle.dataset.listLabel);
 return toggle;
}
function collapseLearningListOnMobile(pageId){
 if(!compactStudyMedia.matches)return;
 const page=document.getElementById(pageId);
 if(!page||page.classList.contains('learning-list-collapsed'))return;
 setLearningListCollapsed(page,true)?.focus();
}
// A compact list toggle shared by the student and teacher document workspaces.
for(const [pageId,listClass,label] of [
 ['studentMaterialsPage','student-material-list','자료 목록'],
 ['adminMaterialsPage','teacher-list-pane','Materials'],
 ['adminAllNotesPage','teacher-list-pane','Notes']
]){
 const page=document.getElementById(pageId),pane=page?.querySelector('.'+listClass),heading=page?.querySelector('.teacher-page-heading');
 if(!pane||!heading||heading.querySelector('[data-learning-list-toggle]'))continue;
 pane.id=pane.id||pageId+'ListPane';
 const toggle=button(label,'secondary compact-action',()=>setLearningListCollapsed(page,!page.classList.contains('learning-list-collapsed')));
 toggle.dataset.learningListToggle='1';toggle.dataset.listLabel=label;
 toggle.setAttribute('aria-controls',pane.id);
 // Keep the disclosure directly adjacent to the list/detail workspace.
 if(pageId==='studentMaterialsPage'||pageId==='adminAllNotesPage')heading.append(toggle);else pane.parentElement.before(toggle);
 setLearningListCollapsed(page,page.classList.contains('learning-list-collapsed'));
}
