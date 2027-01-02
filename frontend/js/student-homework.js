// Homework has its own page. The lesson note stays a page for reading.
const homeworkActionLabels={in_progress:'이어 쓰기',completed:'숙제보기'};
const homeworkActionLabel=status=>homeworkActionLabels[status]||'숙제하기';
function homeworkAvailable(n){return !!n?.id&&hasLessonHomework(n.hw_today)&&!local&&!config.review&&canUseVocabulary()}
function homeworkOpenButton(n){
 const label=homeworkActionLabel(n.homework_status);
 return button(label,(n.homework_status==='completed'?'secondary':'primary')+' lesson-homework-open',
  ()=>showLessonNote(n.booking,n.lesson_date,{noteId:n.id,homework:true}));
}
// Teachers see an answer only after the student presses 숙제 완료.
async function mountTeacherHomework(parent,n){
 if(!n.id||!n.hw_today?.trim()||local||config.review)return;
 const identity=qaIdentity(),section=make('details','lesson-homework');
 section.hidden=true;section.append(make('summary','','학생 숙제'));parent.append(section);
 await null;
 try{
  const data=await api('learning/homework?note_id='+encodeURIComponent(n.id));
  if(!section.isConnected||identity!==qaIdentity()||!data.completed)return;
  section.append(make('div','lesson-homework-answer',data.text));section.hidden=false;
 }catch(e){if(section.isConnected&&identity===qaIdentity()){section.append(make('p','tiny',e.message));section.hidden=false;section.open=true}}
}
function homeworkSavedLabel(updated){
 const date=typeof updated==='string'?new Date(updated):new Date();
 if(!Number.isFinite(date.getTime()))return '저장됨';
 const {year,month,day,hour,minute}=seoulMinuteParts(date),time=hour+':'+minute;
 return '저장됨 '+(today()===year+'-'+month+'-'+day?'':Number(month)+'월 '+Number(day)+'일 ')+time;
}
// Pinned parts stay inside the space left by the header and the keyboard.
function fitHomeworkPage(workspace){
 const viewport=window.visualViewport;
 const stop=()=>{window.removeEventListener('resize',fit);viewport?.removeEventListener('resize',fit)};
 function fit(){
  if(!workspace.isConnected){stop();return}
  const header=document.querySelector('body>header'),sticky=header&&['sticky','fixed'].includes(getComputedStyle(header).position);
  workspace.style.setProperty('--homework-top',(sticky?Math.round(header.getBoundingClientRect().height):0)+'px');
  workspace.style.setProperty('--homework-view',Math.round(viewport?.height||innerHeight)+'px');
 }
 window.addEventListener('resize',fit);viewport?.addEventListener('resize',fit);queueMicrotask(fit);
}
// The lesson note opens on this page, so the answer being written never leaves the screen.
function homeworkNotePane(n){
 const pane=make('section','card homework-note');pane.id='homeworkNote';pane.hidden=true;pane.tabIndex=-1;pane.setAttribute('aria-label','수업 일지');
 const toggle=$('#homeworkNoteToggle');toggle.hidden=false;
 const paint=()=>{toggle.textContent=pane.hidden?'일지 보기':'일지 닫기';toggle.setAttribute('aria-expanded',String(!pane.hidden))};
 toggle.onclick=()=>{
  if(!pane.isConnected)return;
  if(!pane.childElementCount){
   const body=make('div','extra-text');
   renderLessonBody(body,n);
   if(n.title&&n.title!==body.firstChild.textContent)body.firstChild.after(make('div','lesson-topic',n.title));
   pane.append(body,notebookSelectionTools([...body.querySelectorAll('[data-lesson-speech]')],notebookOrigin('lesson_note',n.id),{title:n.title}));
  }
  pane.hidden=!pane.hidden;pane.parentElement.classList.toggle('homework-note-open',!pane.hidden);paint();
  // Beside the answer it is already in view.
  if(!pane.hidden&&!matchMedia('(min-width:1000px)').matches)pane.scrollIntoView({block:'nearest'});
 };
 paint();return pane;
}
// The answer belongs to this exact lesson note; it never replaces the teacher's assignment.
function studentHomeworkWorkspace(n){
 const identity=qaIdentity(),note=activeStudentNote,workspace=make('div','homework-workspace');
 const valid=()=>workspace.isConnected&&identity===qaIdentity()&&note===activeStudentNote;
 const task=make('section','homework-task'),head=make('div','homework-task-head'),badge=make('span','homework-state');
 const title=make('h3','','이번 숙제');title.append(badge);
 head.append(title,lessonTextSize(workspace));task.append(head,make('div','lesson-hw-text',n.hw_today));
 const answer=make('div','homework-answer'),status=make('p','homework-save-status','불러오는 중…');status.setAttribute('role','status');
 answer.append(status);workspace.append(task,homeworkNotePane(n),answer);fitHomeworkPage(workspace);
 async function load(){
  if(!valid())return;
  try{
   const data=await api('learning/homework?note_id='+encodeURIComponent(n.id));
   if(valid())mountForm(data);
  }catch(e){
   if(!valid())return;
   status.textContent=e.message;
   const retry=button('다시 시도','secondary',()=>{retry.remove();status.textContent='불러오는 중…';void load()});answer.append(retry);
  }
 }
 function mountForm(data){
  const form=make('form','lesson-homework-form'),label=make('label','','나의 숙제'),field=make('textarea');
  field.rows=8;field.maxLength=12000;field.value=data.text||'';field.placeholder='숙제를 작성하세요.';label.append(field);
  const controls=make('div','lesson-homework-actions'),save=button('저장','secondary',()=>persist('save')),complete=button('숙제 완료','primary',()=>persist('complete'));
  save.dataset.actionIcon='save';complete.dataset.actionIcon='check';
  controls.append(status,save,complete);form.append(label,controls);form.onsubmit=e=>e.preventDefault();answer.replaceChildren(form);
  let completed=data.completed,submitted=data.submitted_text||'',revision=data.updated??null,submitting=false;
  status.textContent=field.value?homeworkSavedLabel(revision):'';
  const paint=()=>{
   const state=completed?'completed':field.value.trim()?'in_progress':'not_started',saving=submitting||autosave.state().saving;
   badge.textContent={not_started:'시작 전',in_progress:'작성 중',completed:'완료'}[state];badge.dataset.homeworkState=state;
   complete.hidden=completed&&field.value.trim()===submitted;complete.textContent=completed?'수정 완료':'숙제 완료';
   complete.disabled=!field.value.trim()||saving;save.disabled=saving||!autosave.dirty();
   save.hidden=complete.hidden&&!autosave.dirty();form.classList.toggle('homework-finished',complete.hidden);
  };
  const send=async(action,value)=>{
   const result=await api('learning/homework',{action,note_id:n.id,text:value,expected_updated:revision});
   revision=result.updated;completed=result.completed;submitted=result.submitted_text||'';
   return result;
  };
  const autosave=StudioAutosave.create({initial:field.value,snapshot:()=>field.value,valid,write:value=>send('save',value),
   onState:state=>{if(!valid())return;status.textContent=state.error?'저장 실패 · '+state.error.message:state.failed?status.textContent:state.saving?'저장 중…':state.dirty?'저장 전':homeworkSavedLabel(revision);paint()}});
  async function persist(action){
   if(!valid()||submitting)return;
   if(action==='save'){await autosave.settle();return}
   if(!field.value.trim())return;
   submitting=true;field.readOnly=true;paint();status.textContent='';
   try{
    if(!await autosave.settle()||!valid())return;
    const value=field.value,result=await send('complete',value);
    if(!valid())return;autosave.acknowledge(value);
    status.textContent=result.awarded?'완료 · 정원 +1 pt':'숙제를 완료했습니다.';
    void refreshGarden();void refreshLearningOverview();refreshSiteNotices();
   }catch(e){if(valid())status.textContent=e.message}
   finally{submitting=false;if(valid()){field.readOnly=false;paint()}}
  }
  field.addEventListener('input',()=>{autosave.schedule();paint()});
  const retryOnline=()=>{if(valid()&&autosave.dirty())void autosave.flush()};
  window.addEventListener('online',retryOnline);
  note.writer={
   pending:()=>submitting||autosave.dirty()||autosave.state().saving,
   busy:()=>submitting,settle:async()=>{if(autosave.state().saving&&!await autosave.flush())return false;return autosave.settle()},
   dispose(){window.removeEventListener('online',retryOnline);autosave.dispose()}
  };
  paint();if(!completed)field.focus({preventScroll:true});
 }
 queueMicrotask(load);
 return workspace;
}
$('#homeworkClose').onclick=()=>view('myLessons',false,{learningTab:'lessons'});
