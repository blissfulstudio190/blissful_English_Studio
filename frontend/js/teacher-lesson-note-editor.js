let allNotesOwner=null,allNoteRows=[],allNoteBookings=[],allNotesData=null,selectedNoteKey='',inlineNoteTarget=null,allNotesEpoch=0;
async function openAllStudentNotes(ident,create=false,editBooking=''){
 if(qaIdentity()!=='teacher'||!ident)return;
 const fromIndex=currentStudioView==='teacherNotesPage';
 if(view('adminAllNotesPage',false,{studentOwner:ident})===false)return;
 const back=$('#adminAllNotesClose');
 back.textContent=fromIndex?'‹ Lesson Notes':'‹ Students';
 back.title=fromIndex?'Lesson Notes':'Student Management';
 back.onclick=()=>fromIndex?view('teacherNotesPage'):openManagedStudent(ident);
 resetNoteWritingLayout();allNotesOwner=ident;allNotesData=null;selectedNoteKey=editBooking;inlineNoteTarget=null;
 detachNoteDraft($('#inlineNoteForm'));
 $('#adminAllNotesSearch').value='';$('#adminAllNotesList').textContent='Loading…';
 $('#adminAllNotesHeading').textContent='Lesson Notes';
 $('#adminNotePreview').replaceChildren();$('#inlineNoteForm').classList.add('hidden');
 const loading=renderAllStudentNotes(),request=allNotesEpoch;
 const current=()=>request===allNotesEpoch&&qaIdentity()==='teacher'&&allNotesOwner===ident&&currentStudioView==='adminAllNotesPage';
 try{
  await loading;
  if(!current()||!allNotesData)return;
  if(editBooking){
   const item=allNoteRows.find(n=>n.booking===editBooking);
   if(!item){$('#adminNotePreview').textContent='수업 일지를 찾을 수 없습니다.';return}
   editInlineNote(item);
  }else if(create){editInlineNote();$('#inlineNoteForm').elements.lesson_date.focus()}
 }catch(error){if(current())$('#adminAllNotesList').textContent=error.message}
}
async function renderAllStudentNotes(){const ident=allNotesOwner,epoch=++allNotesEpoch;if(!admin||student||!ident||currentStudioView!=='adminAllNotesPage')return;const [data,bookings]=await loadTeacherLessonData();if(!admin||student||ident!==allNotesOwner||epoch!==allNotesEpoch||currentStudioView!=='adminAllNotesPage')return;const owner=rosterStudent(data,ident);if(!owner)throw Error('Student not found.');allNotesData=data;paintNotesHeading();allNoteBookings=[...bookings.filter(r=>r.student_id===ident),...historicalRows(data,ident)];allNoteRows=data.items.filter(n=>n.kind==='note'&&n.owner===ident);for(const r of allNoteBookings){if(!r.historical&&isConfirmedLesson(r)&&!allNoteRows.some(n=>n.booking===r.id))allNoteRows.push({booking:r.id,owner:ident,title:defaultNoteTitle(owner.name,r.date),lesson_date:r.date,lesson_start:r.start,unwritten:true});}allNoteRows.sort((a,b)=>{const ar=allNoteBookings.find(r=>r.id===a.booking),br=allNoteBookings.find(r=>r.id===b.booking);return ((br?.date||b.lesson_date||'')+(br?.start||'')).localeCompare((ar?.date||a.lesson_date||'')+(ar?.start||''))||Number(b.created||0)-Number(a.created||0)});paintAllStudentNotes();}
function paintAllStudentNotes(){const el=$('#adminAllNotesList'),query=$('#adminAllNotesSearch').value;el.replaceChildren();const rows=allNoteRows.filter(n=>matchesTeacherNote(query,n,allNoteBookings.find(r=>r.id===n.booking)?.date));$('#adminAllNotesCount').textContent='총 '+rows.length+'개';if(!rows.length){el.append(make('p','tiny','수업일지가 없습니다.'));if(!inlineNoteTarget){$('#inlineNoteForm').classList.add('hidden');$('#adminNotePreview').textContent='수업일지가 없습니다.'}return}if(!rows.some(n=>n.booking===selectedNoteKey)&&!inlineNoteTarget)selectedNoteKey=rows[0].booking;for(const n of rows){const r=allNoteBookings.find(r=>r.id===n.booking),b=button('','teacher-list-row',()=>{detachNoteDraft($('#inlineNoteForm'));inlineNoteTarget=null;selectedNoteKey=n.booking;paintAllStudentNotes();collapseLearningListOnMobile("adminAllNotesPage")});b.classList.toggle('selected',n.booking===selectedNoteKey);b.append(make('span','',n.title||'Lesson notes'),make('small','tiny',(r?.date||n.lesson_date||'')+(n.unwritten?' · 미작성':n.private_only?' · 비공개 메모만':'')+(n.historical?(lessonHasEnded(r||{date:n.lesson_date,end:n.lesson_start||'00:00'})?' · 과거 기록':' · 예정 기록'):'')));el.append(b)}if(!inlineNoteTarget)showInlineNotePreview(rows.find(n=>n.booking===selectedNoteKey)||rows[0]);}
function showInlineNotePreview(n){resetNoteWritingLayout();detachNoteDraft($('#inlineNoteForm'));inlineNoteTarget=null;$('#inlineNoteForm').classList.add('hidden');const p=$('#adminNotePreview');p.replaceChildren();if(!n)return;const r=allNoteBookings.find(r=>r.id===n.booking);const actions=make('div','note-preview-actions');p.append(make('h3','',n.title),make('p','tiny',r?.date||n.lesson_date||''),actions);actions.append(button(n.unwritten?'Write':'Edit','secondary',()=>editInlineNote(n)));if(!n.unwritten&&!n.private_only){actions.append(lessonNoteEmailButton(()=>({owner:allNotesOwner,booking:n.booking})));const body=make('div','extra-text');renderLessonBody(body,n);p.append(body);if(n.hw_today?.trim())mountTeacherHomework(p,n);if(n.attachment)p.append(lessonAttachmentActions(n.attachment,'lesson_note',{title:n.title}));if(n.id&&qaAllowed())p.append(questionButton(n))}const privateNote=allNotesData?.items.find(x=>x.kind==='teacher_lesson_note'&&x.owner===allNotesOwner&&x.booking===n.booking);if(privateNote)p.append(make('h3','','Private note'),make('p','extra-text',privateNote.text))}
function configurePreviousHomework(f,n){
 const fields=f.elements,previous=fields.hw_previous;
 const blank=!n||n.unwritten||n.private_only;let edited=!blank,last=previous.value;
 delete previous.dataset.carried;
 previous.oninput=()=>{edited=true};
 function sync(){
  if(edited||last!==previous.value)return;
  const date=n?null:{date:fields.lesson_date.value,start:fields.lesson_start.value||'00:00'};
  last=previousHomeworkSource(allNotesData,allNoteBookings,allNotesOwner,n?.booking||'',Date.now(),date)?.value||'';
  previous.value=previous.dataset.carried=last;
 }
 fields.lesson_date.onchange=fields.lesson_start.onchange=()=>{const before=previous.value;sync();if(previous.value!==before)showPreviousHomework(f)};
 sync();
 if(!blank&&!hasLessonHomework(previous.value))previous.value=lateHomework(previousHomeworkSource(allNotesData,allNoteBookings,allNotesOwner,n.booking),n.created);
}
function editInlineNote(n=null){if(!admin||!allNotesOwner||!allNotesData)return;const f=$('#inlineNoteForm'),historical=!n||!!n.historical,r=n&&allNoteBookings.find(x=>x.id===n.booking);detachNoteDraft(f);inlineNoteTarget={n,owner:allNotesOwner,historical};f.reset();setLessonNoteEmailTarget(f,()=>inlineNoteTarget?.n&&!inlineNoteTarget.n.unwritten&&!inlineNoteTarget.n.private_only?{owner:inlineNoteTarget.owner,booking:inlineNoteTarget.n.booking}:null);$('#adminNotePreview').replaceChildren();$('#inlinePastFields').classList.toggle('hidden',!historical);f.elements.lesson_date.required=historical;f.elements.lesson_date.removeAttribute('max');f.elements.lesson_date.value=n?.lesson_date||r?.date||today();f.elements.lesson_start.value=n?.lesson_start||'';f.elements.title.value=n?.title||'';setRichEditor(f,n?.text||'',n?.rich);f.elements.hw_previous.value=n?.hw_previous||'';f.elements.hw_today.value=n?.hw_today||'';StudioLessonNoteFields.fillMaterials(f,n,allNotesData,allNotesOwner);enhanceTeacherNoteForm(f,n,allNotesData,allNotesOwner,n?.booking||"",allNoteBookings);configurePreviousHomework(f,n);attachmentField(f.elements.attachment).set(n?.attachment);setStudioNotice($('#inlineNoteStatus'));f.classList.remove('hidden');showNoteStudentContext(f,allNotesData,allNotesOwner);resetNoteWritingLayout(true,!n);beginNoteDraft(f,allNotesOwner,n?.booking||'new-date-note');}
