// Note identifiers stay in the signed-in page. A cold link opens the list.
// History keeps only a random key, so Back returns from the homework to its note.
const studentNoteViews=new Set(['studentNotePage','studentHomeworkPage']),lessonVisits=new Map();
function rememberLesson(lesson){
 for(const [key,visit] of lessonVisits)if(visit.lesson===lesson)return {lesson:key};
 const key=Math.random().toString(36).slice(2);
 lessonVisits.set(key,{owner:student.id,lesson});return {lesson:key};
}
function recallLesson(){
 const visit=lessonVisits.get(history.state?.lesson);
 return visit&&visit.owner===student?.id?visit.lesson:undefined;
}
let activeStudentNote=null;
function clearStudentNote(){
 const note=activeStudentNote;
 if(!note)return;
 activeStudentNote=null;
 note.writer?.dispose();
 disposeInlineStudy(note.body);note.body.replaceChildren();$('#homeworkNoteToggle').hidden=true;
}
async function finishStudentHomework(){
 const note=activeStudentNote,writer=note?.writer;
 if(!writer?.pending())return true;
 if(note.leaving||writer.busy())return false;
 note.leaving=true;
 try{
  const saved=await writer.settle();
  if(activeStudentNote!==note||!canViewMyNotes()||student.id!==note.owner)return false;
  if(!saved){
   if(!confirm('숙제가 저장되지 않았습니다. 닫을까요?'))return false;
   writer.dispose();note.writer=null;
  }
  return true;
 }finally{note.leaving=false}
}
window.addEventListener('beforeunload',event=>{
 if(activeStudentNote?.writer?.pending()){event.preventDefault();event.returnValue=''}
});
function showLessonNote(id,lessonDate='',options={}){
 if(!canViewMyNotes())return;
 const homework=options.homework&&canUseVocabulary()&&!local&&!config.review;
 view(homework?'studentHomeworkPage':'studentNotePage',false,{lesson:{id,lessonDate,options}});
}
async function loadStudentNote({id,lessonDate,options},homework=false){
 const owner=student.id,el=homework?$('#studentHomeworkBody'):$('#lessonNoteBody');
 const note=activeStudentNote={owner,url:location.href,state:history.state,body:el,fromNotebook:!!options.studentEdit};
 const current=()=>note===activeStudentNote&&student?.id===owner&&canViewMyNotes();
 el.textContent='수업일지를 불러오는 중입니다.';
 try{
  const data=await workspace();
  if(!current())return;
  const r=data.items.find(x=>x.kind==='note'&&x.owner===owner&&(options.noteId?x.id===options.noteId:x.booking===id));
  if(!r){el.textContent='아직 등록된 수업일지가 없습니다.';return}
  const related=kind=>data.items.find(x=>x.kind===kind&&x.note_id===r.id&&x.owner===owner);
  const lesson={...r,student_name:r.student_name||student.name,lesson_date:r.lesson_date||lessonDate};
  if(homework){el.replaceChildren(homeworkAvailable(lesson)?studentHomeworkWorkspace(lesson):make('p','','등록된 숙제가 없어요.'));return}
  el.replaceChildren(noteWithQuestions(lesson,'Lesson Notes',related('lesson_annotation'),related('student_lesson_note_edit'),options));
  // Opened from My Notebook: go straight to the student's own version.
  if(options.studentEdit)requestAnimationFrame(()=>{if(current())el.querySelector('.student-lesson-edit')?.scrollIntoView({block:'start',behavior:'instant'})});
 }catch(error){if(current())el.textContent=error.message}
}
$('#extraNav').onclick=()=>view('extras');$('#noteBooking').onchange=fillNoteEditor;$('#noteClose').onclick=()=>view('myLessons',false,{learningTab:activeStudentNote?.fromNotebook?'vocab':'lessons'});
for(let [id,act] of [['noteForm','note'],['manualForm','manual'],['adjustForm','adjust']])wireExtraForm(id,act,loadExtras);
wireExtraForm('referralForm','referral',loadStudentTools);
async function loadStudentTools(){if(!student||admin)return;const owner=student.id,data=await workspace();if(student?.id!==owner||admin)return;$('#refCode').textContent=data.code||'';let f=$('#referralEntries');f.replaceChildren();const rows=data.items.filter(r=>r.owner===owner&&r.kind==='referral');if(!rows.length)f.append(make('p','tiny','아직 등록한 추천 코드가 없어요.'));for(const r of rows)f.append(extraCard('친구 추천 · '+(r.state==='approved'?'완료':'확인 중'),r.state==='approved'?'추천인에게 수강권이 지급됐어요.':'정규 수업 1회 완료 후 승인되면 추천인에게 수강권이 지급돼요.'));}

