let unwrittenNotes=[],unwrittenOwner='';
$('#teacherLogout').addEventListener('click',()=>{enrollmentUndo=null;$('#teacherActivityItems').replaceChildren()});

function renderTeacherUnwrittenNotes(){
 const host=$('#teacherUnwrittenList'),panel=$('#teacherUnwrittenNotes'),query=$('#teacherUnwrittenSearch').value;
 host.replaceChildren();if(!admin||student||unwrittenOwner!==qaIdentity()||currentStudioView!=='teacher'){showUnwrittenNotes(false);return;}
 if(panel.hidden)return;
 const rows=unwrittenNotes.filter(r=>matchesSearch(query,teacherBookingName(r),r.date,r.start));
 for(const r of rows){const row=make('div','admin-row'),info=make('div');info.append(make('b','',teacherBookingName(r)),make('p','tiny',r.date+' · '+r.start+'–'+r.end+' · '+r.duration+' min'));row.append(info,button('노트 작성','secondary',()=>openCalendarNote(r)));host.append(row)}
 if(!rows.length)host.append(make('p','tiny',unwrittenNotes.length?'검색 결과가 없습니다.':'미작성 수업 노트가 없습니다.'));
 pageStudentCards(host,5);
}
$('#teacherUnwrittenSearch').oninput=renderTeacherUnwrittenNotes;
// The lesson being taught leads the main menu: from ten minutes before it starts
// until its note is written, or thirty minutes after it ends.
const liveLessonLead=10*60000,liveLessonTail=30*60000;
let liveLessonTimer=0;
function teachingLesson(rows,written=new Set(),nowMs=Date.now()){
 const candidates=rows.map(r=>({r,start:seoulLessonMillis(r.date,r.start),end:seoulLessonMillis(r.date,r.end)}));
 const pick=(test,order)=>candidates.filter(test).sort(order)[0];
 const active=pick(x=>x.start<=nowMs&&nowMs<x.end,(a,b)=>a.start-b.start);
 if(active)return {row:active.r,state:'live',minutes:Math.ceil((active.end-nowMs)/60000)};
 const next=pick(x=>x.start>nowMs&&x.start-nowMs<=liveLessonLead,(a,b)=>a.start-b.start);
 if(next)return {row:next.r,state:'soon',minutes:Math.ceil((next.start-nowMs)/60000)};
 const ended=pick(x=>x.end<=nowMs&&nowMs-x.end<=liveLessonTail&&!written.has(x.r.student_id+':'+x.r.id),(a,b)=>b.end-a.end);
 return ended?{row:ended.r,state:'ended',minutes:0}:null;
}
async function openLiveLessonNote(r){
 await openCalendarNote(r);
 const f=$('#inlineNoteForm');
 if(qaIdentity()!=='teacher'||currentStudioView!=='adminAllNotesPage'||f.classList.contains('hidden')||inlineNoteTarget?.n?.booking!==r.id)return;
 // Class has begun: fold the optional details and start on the writing line.
 for(const section of f.querySelectorAll('[data-note-details]'))section.open=false;
 showPreviousHomework(f);
 setNoteWritingFocus(true);
 const editor=f.querySelector('.rich-editor'),range=document.createRange();
 range.selectNodeContents(editor);range.collapse(false);editor.focus({preventScroll:true});
 const selection=getSelection();selection.removeAllRanges();selection.addRange(range);
 f.querySelector('.note-main-writing').scrollIntoView({block:'nearest',behavior:'instant'});followRichCaret(editor,f);
}
function startLiveLesson(rows){
 clearInterval(liveLessonTimer);
 const host=$('#teacherLiveLesson'),identity=qaIdentity();
 const written=new Set(rows.filter(r=>r.lesson_note_status==='written').map(r=>r.student_id+':'+r.id));
 let shown='',data=null,loading=false;
 const paint=()=>{
  if(!admin||student||identity!==qaIdentity()){clearInterval(liveLessonTimer);host.hidden=true;host.replaceChildren();return}
  if(currentStudioView!=='teacher')return;
  const current=teachingLesson(rows,written),r=current?.row,key=r?r.id+current.state:'';
  for(const chip of $('#teacherTodayLessons').querySelectorAll('.teacher-today-chip'))chip.classList.toggle('is-live',chip.dataset.bookingId===r?.id);
  // The card already has the note button of its lesson.
  const open=$('#teacherTodayOpen');if(!open.hidden)open.querySelector('.teacher-today-note').hidden=open.dataset.bookingId===r?.id;
  if(!current){host.hidden=true;host.replaceChildren();shown='';return}
  const label=current.state==='live'?'수업 중 · '+current.minutes+'분 남음':current.state==='soon'?current.minutes+'분 뒤 시작':'방금 끝난 수업';
  // Refresh only the countdown so focus stays on the action between ticks.
  if(shown===key){host.querySelector('.live-lesson-state').textContent=label;return}
  shown=key;host.dataset.state=current.state;
  const info=make('div','live-lesson-info'),actions=make('div','live-lesson-actions');
  info.append(make('span','live-lesson-state',label),make('strong','live-lesson-name',teacherBookingName(r)),make('span','live-lesson-meta',r.start+'–'+r.end+' · '+lessonModeLabel(r)));
  const homework=data?previousHomeworkSource(data,rows,r.student_id,r.id):null;
  if(homework?.value)info.append(make('p','live-lesson-homework','지난 숙제 · '+homework.value));
  actions.append(button(written.has(r.student_id+':'+r.id)?'일지 이어 쓰기':'일지 바로 쓰기','primary',()=>openLiveLessonNote(r)));
  if(current.state!=='ended'&&validMeetUrl(r.meeting_url)){const meet=newTabLink(r.meeting_url,'수업 입장');meet.classList.add('live-lesson-meet');actions.append(meet)}
  host.replaceChildren(info,actions);host.hidden=false;
  // The dashboard does not load every note. Fetch them once, only when a lesson needs its homework.
  if(!data&&!loading){
   loading=true;const timer=liveLessonTimer;
   workspace().then(result=>{if(timer!==liveLessonTimer)return;data=result;if(!host.contains(document.activeElement)){shown='';paint()}}).catch(()=>{});
  }
 };
 liveLessonTimer=setInterval(paint,15000);paint();
}
function syncTeacherDashboardNotes(count){
 // The existing badge refresh also observes lessons ending while this tab stays open.
 if(local||config.review||window.studioStudentPreview||document.hidden||qaIdentity()!=='teacher'||
    currentStudioView!=='teacher'||unwrittenOwner!=='teacher'||teacherCalendarBusy)return;
 if(count===unwrittenNotes.length&&$('#teacherTodayDate').dataset.date===today())return;
 refresh().catch(error=>{
  if(qaIdentity()==='teacher'&&currentStudioView==='teacher'){$('#teacherTodayStatus').textContent=error.message;$('#teacherTodaySummary').hidden=false}
 });
}
// Today is one line above the calendar. A lesson or the unwritten notes open below it, one at a time.
function showUnwrittenNotes(open){
 $('#teacherUnwrittenNotes').hidden=!open;$('#teacherUnwrittenTitle').setAttribute('aria-expanded',String(open));
}
function closeTodayLesson(){
 const host=$('#teacherTodayOpen');host.hidden=true;host.replaceChildren();delete host.dataset.bookingId;
 for(const chip of $('#teacherTodayLessons').querySelectorAll('.teacher-today-chip'))chip.setAttribute('aria-expanded','false');
}
function openTodayLesson(chip,r,lessons){
 const host=$('#teacherTodayOpen'),info=make('div','teacher-today-info'),note=button(r.lesson_note_status==='written'?'Review note':'Lesson Note','secondary teacher-today-note',()=>openCalendarNote(r));
 closeTodayLesson();showUnwrittenNotes(false);
 chip.setAttribute('aria-expanded','true');host.dataset.bookingId=r.id;note.hidden=chip.classList.contains('is-live');
 info.append(make('strong','',teacherBookingName(r)),make('span','tiny',r.start+'–'+r.end+' · '+lessonModeLabel(r)));
 host.append(info,note);
 // A finished lesson needs its note, not a brief.
 if(!local&&!lessonHasEnded(r)){
  const prep=window.StudioLessonPrep.panel(r,booking=>{const earlier=lessons.find(x=>x.id===booking);return earlier?()=>openCalendarNote(earlier):null});
  prep.open=true;host.append(prep);
 }
 host.hidden=false;
}
$('#teacherUnwrittenTitle').onclick=()=>{
 const open=$('#teacherUnwrittenNotes').hidden;closeTodayLesson();showUnwrittenNotes(open);renderTeacherUnwrittenNotes();showTodaySummary();
};
// A day without lessons or notes to write needs no line of its own (owner request, December 31, 2026).
// An open list of notes keeps its button, which also closes it.
function showTodaySummary(){
 const lessons=$('#teacherTodayLessons').childElementCount>0,notes=unwrittenNotes.length>0||!$('#teacherUnwrittenNotes').hidden;
 $('#teacherTodayHeading').hidden=!lessons;$('#teacherUnwrittenTitle').hidden=!notes;
 $('#teacherTodaySummary').hidden=!lessons&&!notes&&$('#teacherLiveLesson').hidden;
 fitWeek();
}
function paintTeacherToday(rows){
 const identity=qaIdentity(),chips=$('#teacherTodayLessons'),first=!chips.childElementCount;
 if(!admin||student||unwrittenOwner!==identity){unwrittenNotes=[];unwrittenOwner='';closeTodayLesson();showUnwrittenNotes(false);$('#teacherUnwrittenList').replaceChildren()}
 if(!admin||student)return;
 unwrittenOwner=identity;$('#teacherTodayStatus').textContent='';
 const lessons=rows.filter(r=>isConfirmedLesson(r)&&r.student_id).sort(compareLessonStart),todayRows=lessons.filter(r=>r.date===today());
 $('#teacherTodayDate').dataset.date=today();$('#teacherTodayDate').textContent=studentDateLabel(today());
 // An opened lesson stays open while the bookings refresh underneath.
 const opened=$('#teacherTodayOpen').dataset.bookingId,current=todayRows.find(r=>r.id===opened);
 if(opened&&!current)closeTodayLesson();
 if(current)$('#teacherTodayOpen .teacher-today-note').textContent=current.lesson_note_status==='written'?'Review note':'Lesson Note';
 chips.replaceChildren(...todayRows.map(r=>{
  const chip=button('','secondary teacher-today-chip',()=>{if(chip.getAttribute('aria-expanded')==='true')closeTodayLesson();else openTodayLesson(chip,r,lessons)});
  chip.dataset.bookingId=r.id;chip.setAttribute('aria-controls','teacherTodayOpen');chip.setAttribute('aria-expanded',String(r.id===opened));
  chip.classList.toggle('is-done',lessonHasEnded(r));chip.append(make('strong','',r.start),make('span','',teacherBookingName(r)));return chip;
 }));
 // On a phone the line starts at the next lesson. Earlier ones are a swipe to the left.
 const next=chips.querySelector('.teacher-today-chip:not(.is-done)');
 if(first&&next)chips.scrollLeft=next.offsetLeft-chips.firstChild.offsetLeft;
 startLiveLesson(lessons);
 unwrittenNotes=lessons.filter(r=>r.lesson_note_status==='unwritten');
 $('#teacherUnwrittenCount').textContent=unwrittenNotes.length+'건';
 renderTeacherUnwrittenNotes();
 showTodaySummary();
}
function drawAdminCalendar(){
 if(!admin)return;
 const year=adminMonthDate.getFullYear(),month=adminMonthDate.getMonth(),current=today();
 const events=new Map();
 for(const row of adminCalendarRows){
  if(!showsOnTeacherCalendar(row))continue;
  if(!events.has(row.date))events.set(row.date,[]);
  events.get(row.date).push(row);
 }
 $('#adminCalendarGrid').replaceChildren(studioMonthGrid(year,month,(date,day)=>{
  const cell=make('div','admin-cal-day'+(date===current?' current':''));
  const head=make('div','admin-day-head'),label=make('span','admin-day-area',String(day));
  head.title=dateAvailability(date);markHoliday(label,date);
  if(holidayName(date))head.title+=' · '+holidayName(date);
  head.append(label,button('+','',()=>{
   openWeekAt(date);
  }));
  // The empty part of a day opens it too.
  cell.onclick=e=>{if(!e.target.closest('button'))openWeekAt(date)};
  cell.append(head);
  for(const row of (events.get(date)||[]).sort((a,b)=>a.start.localeCompare(b.start))){
   const lesson=isConfirmedLesson(row)&&row.student_id,blocked=row.status==='blocked',absent=row.status==='no_show';
   const name=blocked?'Blocked':teacherBookingName(row)+(lessonAttendance(row)?' · '+ATTENDANCE[lessonAttendance(row)]:'');
   const place=row.lesson_mode==='online'?'온라인':row.lesson_location==='bangbae'?'서초':'영등포';
   const event=button(row.start+' '+name,'admin-cal-event'+(blocked?' blocked':absent?' absent':''),()=>{
    if(blocked)openWeekAt(row.date);else tapWeekLesson(row);
   });
   if(!blocked)event.dataset.lesson=row.id;
   if(lesson)event.append(make('span','admin-cal-place',' · '+place));
   event.title=row.start+'–'+row.end+' · '+(blocked?blockSourceLabel(row)+(row.reason?' · '+row.reason:''):name+' · '+lessonModeLabel(row));
   cell.append(event);
  }
  return cell;
 },'div',true));
}
// Calendar, directory and date index use the same page and versioned draft.
async function openCalendarNote(r){
 if(qaIdentity()!=='teacher'||!r?.student_id||!r.id)return;
 await openAllStudentNotes(r.student_id,false,r.id);
}
$('#adminAllNotesSearch').oninput=paintAllStudentNotes;$('#invitedStudentsView').onclick=()=>{if(!admin||student||!extraData)return;invitedStudentDirectory=!invitedStudentDirectory;studentDirectoryPage=1;renderAdminStudentList(extraData)};$('#adminEnrollmentFilter').onchange=()=>{studentDirectoryPage=1;if(admin&&extraData)renderAdminStudentList(extraData)};$('#adminStudentSort').onchange=()=>{studentDirectoryPage=1;if(admin&&extraData)renderAdminStudentList(extraData)};$('#adminStudentSearch').oninput=()=>{studentDirectoryPage=1;if(admin&&extraData)renderAdminStudentList(extraData)};$('#adminStudentBack').onclick=()=>{if(!admin)return;resetStudentDirectory();window.scrollTo({top:0,behavior:'auto'});loadExtras().catch(e=>setStudioNotice($('#extraStatus'),e.message,'error'))};
$('#adminModeratorNav').onclick=()=>view('moderator');$('#adminDailyModeratorNav').onclick=()=>view('dailyModerator');$('#adminCalendarNav').onclick=()=>view('teacher');$('#accountingNav').onclick=()=>view('accountingPage');

function adminCanChange(r){return !!r?.student_id&&isConfirmedLesson(r)&&seoulLessonMillis(r.date,r.start)>Date.now()}
let adminChangeTarget=null, adminSlotRequest=0;
async function adminChangeSlots(){const r=adminChangeTarget,f=$('#adminChangeForm'),seq=++adminSlotRequest;const d=f.elements.date.value,sel=f.elements.start,submit=$('#adminChangeSubmit');sel.replaceChildren();submit.disabled=true;$('#adminChangeStatus').textContent='';$('#adminNewLocation').textContent=r&&d?(r.lesson_mode==='online'?'온라인 · Google Meet':areaName(d,r.lesson_location)+' 대면 수업'):'';if(!r||!admin||!d)return;try{const list=local?available(d,Number(r.duration),load().filter(x=>x.id!==r.id),0):(await api('admin/booking-slots?id='+encodeURIComponent(r.id)+'&date='+encodeURIComponent(d))).slots;if(seq!==adminSlotRequest||!admin)return;for(const t of list){let o=make('option','',labelTime(t));o.value=t;sel.append(o)}if(d===r.date&&list.includes(r.start))sel.value=r.start;submit.disabled=!list.length;$('#adminChangeStatus').textContent=list.length?'':'No available times on this date.'}catch(e){if(seq===adminSlotRequest)$('#adminChangeStatus').textContent=e.message}}
function openAdminChange(r){if(!admin||!adminCanChange(r))return;adminChangeTarget=r;const f=$('#adminChangeForm');f.reset();f.elements.date.min=today();const max=new Date(today()+'T00:00:00Z');max.setUTCDate(max.getUTCDate()+90);f.elements.date.max=max.toISOString().slice(0,10);f.elements.date.value=r.date;$('#adminChangeTitle').textContent=teacherBookingName(r)+' · '+adminBookingLine(r);$('#adminChangeDialog').showModal();adminChangeSlots()}
async function applyAdminChange(r,action,d,s,quote){if(!admin)throw Error('Admin login required.');if(local){const rows=load(),x=rows.find(b=>b.id===r.id);if(!adminCanChange(x))throw Error('확정된 예정 수업만 변경할 수 있습니다.');if(action==='cancel'){if(x.pass_order){const orders=allOrders();x.pass_returned=localRefund(orders,x,1);saveOrders(orders)}x.status='cancelled'}else{const max=new Date(today()+'T00:00:00Z');max.setUTCDate(max.getUTCDate()+90);if(!d||d<today()||d>max.toISOString().slice(0,10)||!available(d,Number(x.duration),rows.filter(b=>b.id!==x.id),0).includes(s))throw Error('선택한 시간은 더 이상 예약할 수 없습니다.');x.date=d;x.start=s;x.end=hm(mins(s)+Number(x.duration));x.lesson_location=x.lesson_mode==='online'?'online':locationForDate(d,x.lesson_location)}save(rows)}else await api('admin/booking-change',{id:r.id,action,date:d,start:s,quote});}
async function refreshAdminChange(){await loadExtras();await refresh()}
$('#adminChangeForm').elements.date.onchange=adminChangeSlots;
$('#adminChangeClose').onclick=()=>$('#adminChangeDialog').close();
$('#adminChangeDialog').addEventListener('close',()=>{adminChangeTarget=null;++adminSlotRequest});
$('#adminChangeForm').onsubmit=async e=>{e.preventDefault();const r=adminChangeTarget,b=$('#adminChangeSubmit'),f=e.target;if(!r||b.disabled)return;b.disabled=true;try{await applyAdminChange(r,'reschedule',f.elements.date.value,f.elements.start.value);const calendar=weekView.lesson?.id===r.id;$('#adminChangeDialog').close();await refreshAdminChange();if(calendar)openChangedLessonContact(r)}catch(err){$('#adminChangeStatus').textContent=err.message;b.disabled=false}};


