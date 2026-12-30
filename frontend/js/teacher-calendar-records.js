let teacherCalendarEpoch=0,teacherCalendarBusy=false;
$('#teacherLogout').addEventListener('click',()=>{
 teacherCalendarEpoch++;teacherCalendarBusy=false;
 unwrittenOwner='';unwrittenNotes=[];$('#teacherUnwrittenList').replaceChildren();clearWeekSelection();weekView.note=null;weekView.people=null;adminCalendarRows=[];$('#weekGrid').replaceChildren();$('#weekBar').replaceChildren();
});
async function refresh(){
 if(!admin||student)return;
 const epoch=++teacherCalendarEpoch,showSummary=currentStudioView==='teacher',el=$('#records');
 let rows,schedule;
 teacherCalendarBusy=true;
 try{
  if(currentStudioView==='accountingPage')await loadAccounting();
  if(epoch!==teacherCalendarEpoch||!admin||student)return;
  [rows,schedule]=await Promise.all([loadTeacherBookings(showSummary),showSummary&&!local?api('admin/availability'):null]);
 }finally{if(epoch===teacherCalendarEpoch)teacherCalendarBusy=false}
 if(epoch!==teacherCalendarEpoch||!admin||student)return;
 adminCalendarRows=rows;applySchedule(schedule);drawCalendar();paintCalendarUpcoming(rows);
 if(showSummary&&currentStudioView==='teacher')paintTeacherToday(rows);
 el.replaceChildren();rows=rows.filter(isUpcomingLesson);if(!rows.length){el.textContent='예정된 예약이 없습니다.';return}rows.sort(compareLessonStart).forEach(r=>{let row=document.createElement('div');row.className='admin-row';let left=document.createElement('div'),name=document.createElement('b'),desc=document.createElement('div'),meta=document.createElement('div');name.textContent=teacherBookingName(r);desc.className='tiny';desc.textContent=`${r.date} · ${r.start}–${r.end}`;meta.className='tiny';meta.textContent=[r.email,r.phone,r.amount?fmt(r.amount):''].filter(Boolean).join(' · ');left.append(name,desc,meta);let status=document.createElement('span');status.className='pill';status.textContent=r.status;row.append(left,status);left.append(make('p','tiny',lessonModeLabel(r)));if(r.lesson_mode==='online'&&adminCanChange(r))left.append(onlineMeetingAdmin(r));if(['demo','pending','failed'].includes(r.status)||(r.pass_order&&r.status==='paid')){row.append(button('Remove','danger',async()=>{if(!confirm('Remove this entry?'))return;try{if(local){let rows=load(),x=rows.find(x=>x.id===r.id);if(x?.pass_order&&isConfirmedLesson(x)){let orders=allOrders();localRefund(orders,x,1);x.status='cancelled';saveOrders(orders);save(rows)}else save(rows.filter(x=>x.id!==r.id))}else await api('admin/remove',{id:r.id});await refresh()}catch(e){$('#adminError').textContent=e.message}}))}el.append(row)})}

// The week view opens and closes time. Selection is a set of 'date time' keys in one
// state (open or closed), so the save bar always has a single, clear action.
// Day, Week and Month are one calendar. A computer opens on Week and a phone on Day.
const calendarViewKey='blissful-teacher-calendar-view';
function savedCalendarView(){
 try{const saved=localStorage.getItem(calendarViewKey);if(['day','week','month'].includes(saved))return saved}catch{}
 return matchMedia('(max-width:760px)').matches?'day':'week';
}
const weekView={mode:savedCalendarView(),start:null,day:null,from:540,to:1320,picked:new Map(),closing:false,lesson:null,ended:new Map(),note:null,drag:null,saving:false,booking:{},people:null,contact:null};
function weekDate(day,offset){const d=new Date(day+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+offset);return d.toISOString().slice(0,10)}
function weekMonday(date){return weekDate(date,-((new Date(date+'T00:00:00Z').getUTCDay()+6)%7))}
function weekDates(){return Array.from({length:7},(_,i)=>weekDate(weekView.start,i))}
function weekLabel(date){return studentDateLabel(date)}
function weekKey(date,t){return date+' '+hm(t)}
function weekCell(date,t,rows){
 const at=rows.filter(r=>mins(r.start)<t+30&&mins(r.end)>t),lesson=at.find(r=>r.status!=='blocked'),block=at.find(r=>r.status==='blocked');
 const past=seoulLessonMillis(date,hm(t))+1800000<=Date.now()||date>weekDate(today(),90);
 const inside=openRanges(date).some(([a,b])=>a<=t&&t+30<=b);
 return {date,t,lesson,block,past,state:lesson?(lesson.status==='no_show'?'absent':'booked'):block||!inside?'closed':'open'};
}
function weekLessonName(row){return isConfirmedLesson(row)||row.status==='no_show'?teacherBookingName(row):'결제 확인 중'}
// The mark sits in the second half hour, where the name cannot push it out.
function weekCellName({lesson,t},first){
 const name=first?weekLessonName(lesson):'',mark=ATTENDANCE[lessonAttendance(lesson)];
 if(!mark)return name;
 if(mins(lesson.end)-mins(lesson.start)<=30)return mark+' · '+name;
 return name||(t<mins(lesson.start)+60?mark:'');
}
function weekReason(cell){return cell.block?blockSourceLabel(cell.block)+(cell.block.reason?' · '+cell.block.reason:''):'운영 시간 외'}
function blockSourceLabel(row){return row.block_source==='weekly'?'매주 반복 차단':row.block_source==='fixed'?'고정 일정':'직접 닫음'}
function weekPicked(){
 // Neighboring cells become one range per date.
 const out=[];
 for(const {date,t} of [...weekView.picked.values()].sort((a,b)=>a.date.localeCompare(b.date)||a.t-b.t)){
  const last=out.at(-1);
  if(last?.date===date&&last.end===t)last.end=t+30;else out.push({date,start:t,end:t+30});
 }
 return out;
}
function weekRangeText(times){
 const text=times.slice(0,3).map(x=>weekLabel(x.date)+' '+hm(x.start)+'–'+hm(x.end)).join(', ');
 return text+(times.length>3?' 외 '+(times.length-3)+'곳':'');
}
function clearWeekSelection(){weekView.picked.clear();weekView.ended.clear();weekView.lesson=null;weekView.booking={};weekView.contact=null}
// Past weeks stay reachable as far back as the first lesson, to mark attendance.
function weekFloor(){return adminCalendarRows.reduce((first,r)=>r.student_id&&showsOnTeacherCalendar(r)&&r.date<first?r.date:first,today())}
function showWeek(date){
 // A week always runs from Monday to Sunday.
 const first=weekMonday(weekFloor()),last=weekDate(today(),90);
 weekView.day=date<first?first:date>last?last:date;weekView.start=weekMonday(weekView.day);
 clearWeekSelection();weekView.note=null;drawCalendar();
}
function openWeekAt(date){setCalendarView('day',date);$('#weekStrip').scrollIntoView({block:'center'})}
function setCalendarView(mode,date){
 // Leaving a month opens the chosen day in it, today, or its first day.
 if(!date&&weekView.mode==='month'){
  const month=dateKey(adminMonthDate).slice(0,7);
  date=weekView.day?.startsWith(month)?weekView.day:today().startsWith(month)?today():month+'-01';
 }
 weekView.mode=mode;try{localStorage.setItem(calendarViewKey,mode)}catch{}
 if(mode==='month')adminMonthDate=new Date((weekView.day||today()).slice(0,7)+'-01T12:00:00');
 showWeek(date||weekView.day||today());
}
function moveCalendar(step){
 if(weekView.mode==='day')return showWeek(weekDate(weekView.day,step));
 if(weekView.mode==='week'){const start=weekDate(weekView.start,7*step);return showWeek(start<=today()&&today()<weekDate(start,7)?today():start)}
 adminMonthDate=new Date(adminMonthDate.getFullYear(),adminMonthDate.getMonth()+step,1);drawCalendar();
}
function drawCalendar(){
 if(!admin)return;
 const month=weekView.mode==='month';
 $('#weekCard').dataset.view=weekView.mode;
 for(const b of $('#calendarViews').children)b.setAttribute('aria-pressed',String(b.dataset.value===weekView.mode));
 $('#monthView').hidden=!month;$('#weekStrip').hidden=weekView.mode!=='day';$('#weekGrid').hidden=month;
 paintTimeOff();drawWeek();
 if(!month)return;
 $('#weekTitle').textContent=studioMonthTitle(adminMonthDate.getFullYear(),adminMonthDate.getMonth());
 $('#weekPrev').disabled=$('#weekNext').disabled=false;$('#weekEarlier').hidden=$('#weekLater').hidden=true;
 drawAdminCalendar();
}
function drawWeek(){
 if(!admin)return;
 const firstWeek=weekMonday(weekFloor()),lastDay=weekDate(today(),90),single=weekView.mode==='day';
 if(!weekView.start||weekView.start<firstWeek){weekView.day=today();weekView.start=weekMonday(today())}
 const dates=weekDates(),rows=new Map(dates.map(d=>[d,adminCalendarRows.filter(r=>r.date===d&&showsOnTeacherCalendar(r))]));
 // Always include opening hours and lessons, even outside the usual span.
 let from=weekView.from,to=weekView.to;
 for(const d of single?[weekView.day]:dates){
  for(const [a,b] of openRanges(d)){from=Math.min(from,a);to=Math.max(to,b)}
  for(const r of rows.get(d))if(r.status!=='blocked'){from=Math.min(from,Math.floor(mins(r.start)/30)*30);to=Math.max(to,Math.ceil(mins(r.end)/30)*30)}
 }
 to=Math.min(to,1410);
 $('#weekTitle').textContent=single?weekLabel(weekView.day):weekLabel(dates[0]).replace(/ \(.*$/,'')+' – '+weekLabel(dates[6]).replace(/ \(.*$/,'');
 $('#weekPrev').disabled=(single?weekView.day:dates[0])<=firstWeek;$('#weekNext').disabled=weekDate(single?weekView.day:weekView.start,single?1:7)>lastDay;
 $('#weekEarlier').hidden=from<=0;$('#weekLater').hidden=to>=1410;
 $('#weekStrip').replaceChildren(...dates.map(d=>{
  const b=button(weekLabel(d).match(/\((.)\)/)[1]+' '+Number(d.slice(8)),'secondary',()=>showWeek(d));b.setAttribute('aria-label',weekLabel(d));b.setAttribute('aria-pressed',String(d===weekView.day));b.disabled=d>lastDay;b.classList.toggle('today',d===today());markHoliday(b,d);return b;
 }));
 const live=new Map();
 $('#weekGrid').replaceChildren(...(weekView.mode==='month'?[]:single?[weekView.day]:dates).map(date=>{
  const column=make('section','week-day'+(date===today()?' today':'')),head=make('div','week-head'),name=single?make('b'):button('','week-date',()=>setCalendarView('day',date));
  // Seven columns on a phone have room for the weekday and the day only.
  name.append(make('span','week-date-full',weekLabel(date)),make('span','week-date-short',weekLabel(date).match(/\((.)\)/)[1]+' '+Number(date.slice(8))));
  if(!single)name.setAttribute('aria-label',weekLabel(date)+' 하루 보기');
  column.dataset.date=date;column.setAttribute('aria-label',weekLabel(date));markHoliday(name,date);
  const place=make('select');place.setAttribute('aria-label',weekLabel(date)+' 대면 장소');
  for(const [value,label] of [['',placePaused('bangbae')?'제한 없음':'영등포·방배'],['yeongdeungpo','영등포'],['bangbae','방배']]){if(value&&placePaused(value,restrictedLocation(date)))continue;const o=make('option','',label);o.value=value;place.append(o)}
  place.value=restrictedLocation(date)||'';place.disabled=date<today()||date>lastDay;
  place.onchange=()=>saveWeek('admin/availability/location',{date,location:place.value||null},weekLabel(date)+' 장소를 바꿨어요');
  head.append(name,place);column.append(head);
  const times=make('div','week-times');
  for(let t=from;t<to;t+=30){
   const cell=weekCell(date,t,rows.get(date)),key=weekKey(date,t),b=button('','week-cell '+cell.state);
   const first=cell.lesson&&(t===from||!(mins(cell.lesson.start)<t));
   b.append(make('span','week-time',hm(t)));
   if(cell.lesson)b.append(make('span','week-name',weekCellName(cell,first)));
   b.dataset.key=key;b.disabled=cell.past&&!cell.lesson;
   b.setAttribute('aria-label',weekLabel(date)+' '+hm(t)+' '+(cell.lesson?weekLessonName(cell.lesson)+(lessonAttendance(cell.lesson)?' · '+ATTENDANCE[lessonAttendance(cell.lesson)]:''):cell.state==='open'?'열림':'닫힘 · '+weekReason(cell)));
   if(!b.disabled)live.set(key,cell);
   times.append(b);
  }
  column.append(times);return column;
 }));
 weekView.cells=live;
 for(const id of weekView.ended.keys()){const row=adminCalendarRows.find(r=>r.id===id);if(canMarkAttendance(row))weekView.ended.set(id,row);else weekView.ended.delete(id)}
 // Drop a selected time that changed underneath, for example a new booking.
 for(const [key] of weekView.picked){const cell=live.get(key);if(cell&&cell.state===(weekView.closing?'open':'closed'))weekView.picked.set(key,cell);else weekView.picked.delete(key)}
 paintWeek();
}
function paintWeek(){
 for(const b of $('#weekGrid').querySelectorAll('.week-cell')){
  const cell=weekView.cells.get(b.dataset.key),on=weekView.picked.has(b.dataset.key)||!!cell?.lesson&&(cell.lesson.id===weekView.lesson?.id||weekView.ended.has(cell.lesson.id));
  b.classList.toggle('picked',on);b.setAttribute('aria-pressed',String(on));
 }
 const bar=$('#weekBar');
 // Keep the reason field and its focus while the selection grows.
 const reason=bar.querySelector('input')?.value||'';
 // An open message stays as it is, unsent words included, while its lesson is selected.
 const chosen=weekView.lesson||(weekView.ended.size===1?[...weekView.ended.values()][0]:null);
 if(weekView.contact?.id!==chosen?.id&&!(weekView.contact?.cancelled&&weekView.note&&!chosen))weekView.contact=null;
 const contact=weekView.contact,writing=contact?.panel.contains(document.activeElement)?document.activeElement:null,read=contact?.panel.firstChild.scrollTop;
 bar.replaceChildren();
 if(contact)queueMicrotask(()=>{if(weekView.contact!==contact||!contact.panel.isConnected)return;contact.panel.firstChild.scrollTop=read;writing?.focus({preventScroll:true})});
 if(weekView.ended.size)return paintWeekAttendance(bar,[...weekView.ended.values()].sort(compareLessonStart));
 if(weekView.lesson)return paintWeekLesson(bar,weekView.lesson);
 const times=weekPicked();
 if(!times.length){
  const note=weekView.note;if(!note)return;
  const text=make('span','',note.text);text.setAttribute('role',note.error?'alert':'status');bar.append(text);
  if(note.undo)bar.append(button('되돌리기','secondary',()=>undoWeek(note.undo)));
  if(note.also)bar.append(button('그 '+note.also.days+'일도 '+(note.also.open?'열기':'닫기'),'secondary',()=>saveDates(note.also.ranges,note.also.open,'')));
  if(note.lessons?.length){const list=make('div','week-kept');list.append(make('b','','그대로 둔 수업 '+note.lessons.length+'건'));for(const x of note.lessons){const row=adminCalendarRows.find(r=>r.id===x.id);list.append(button(weekLabel(x.date)+' '+x.start+(row?' '+weekLessonName(row):''),'secondary',()=>{showWeek(x.date);if(row){weekView.lesson=row;paintWeek()}}))}bar.append(list)}
  if(weekView.contact)bar.append(button('닫기','secondary',()=>{clearWeekSelection();weekView.note=null;paintWeek()}),weekView.contact.panel);
  return;
 }
 const closing=weekView.closing,verb=closing?'닫기':'열기',days=new Set(times.map(x=>x.date)).size,cells=[...weekView.picked.values()];
 const booking=closing&&times.length===1?weekBookingForm(times[0]):null;
 if(booking)bar.append(booking);
 bar.append(make('strong','',weekRangeText(times)));
 if(!closing)bar.append(make('span','',[...new Set(cells.map(weekReason))].join(', ')));
 else{const input=make('input');input.placeholder='사유 (선택)';input.maxLength=100;input.value=reason;input.setAttribute('aria-label','사유');bar.append(input)}
 const save=scope=>saveWeek('admin/availability',{times:times.map(x=>({date:x.date,start:hm(x.start),end:hm(x.end)})),open:!closing,scope,reason:bar.querySelector('input')?.value||''},weekRangeText(times)+(scope==='week'?' 매주':'')+(closing?' 닫았어요':' 열었어요'));
 const actions=make('div','week-actions');
 actions.append(button((days>1?'선택한 날만 ':'이 날만 ')+verb,booking?'secondary':'primary',()=>save('date')),button('매주 '+verb,'secondary',()=>save('week')),button('선택 취소','secondary',()=>{clearWeekSelection();paintWeek()}));
 bar.append(actions);
}
// Adding a lesson uses the same roster, passes and booking action as the Students page.
function loadWeekPeople(){
 if(weekView.people&&(!weekView.people.ready||Date.now()-weekView.people.at<60000))return;
 const people=weekView.people={at:Date.now(),ready:false,students:[],orders:[]};
 const current=()=>weekView.people===people&&qaIdentity()==='teacher';
 Promise.all([
  local?workspace():api('admin/student-roster',undefined,'GET',{noStore:true}),
  local?{orders:allOrders()}:api('admin/passes')
 ]).then(([roster,passes])=>{
  if(!current())return;
  Object.assign(people,{ready:true,students:roster.students,orders:passes.orders});paintWeek();
 }).catch(e=>{
  if(!current())return;
  Object.assign(people,{ready:true,at:0,error:e.message});paintWeek();
 });
}
function weekBookingLengths(date,start,target){
 const {orders}=weekView.people,begins=seoulLessonMillis(date,start);
 return [25,50,100].map(n=>{
  const usable=orders.filter(o=>projectedPassExpiry(o,begins)>=begins+n*60000);
  const passless=manualWithoutPass(target,n,orders),part=manualLeftover(target,n,0,usable);
  const count=target.invited_pending||passless?null:part?1:manualPassCount(target,n,0,usable);
  const label=n+'분 · '+(target.invited_pending?'임시 예약':passless?'수강권 없이':manualPassLabel(target,n,usable))+' · '+hm(mins(start)+n)+'까지';
  return {n,label,count,open:count!==0&&available(date,n,adminCalendarRows,0).includes(start)};
 }).filter(x=>x.count!==0);
}
function weekBookingForm(time){
 const {date}=time,start=hm(time.start),booking=weekView.booking;
 if(!available(date,25,adminCalendarRows,0).includes(start))return null;
 // A repaint while choosing must not start another request.
 if(!booking.asked){booking.asked=true;loadWeekPeople()}
 const people=weekView.people,form=make('form','week-book'),who=make('select'),length=make('select');
 const place=$('#manualForm').elements.lesson_mode.cloneNode(true),submit=submitButton('수업 추가');
 who.name='owner';who.setAttribute('aria-label','학생');
 length.name='duration';length.setAttribute('aria-label','수업 시간');place.setAttribute('aria-label','수업 방식');
 const students=people?.ready?studentRoster(people.students):[],target=students.find(s=>s.id===booking.owner);
 who.append(new Option(people?.ready?'학생 선택':'학생 불러오는 중…',''),...students.map(s=>new Option(teacherStudentName(s,people.students),s.id)));
 who.value=target?.id||'';who.disabled=!people?.ready;
 const lengths=target?weekBookingLengths(date,start,target):[],open=lengths.filter(x=>x.open);
 for(const x of lengths){const option=new Option(x.label,x.n);option.disabled=!x.open;length.append(option)}
 // The marked time decides the length. One marked cell means a regular 50-minute lesson.
 const span=time.end-time.start,fits=open.filter(x=>span<=30?x.n===50:x.n<=span).at(-1)||open[0];
 const chosen=open.find(x=>x.n===booking.duration)||fits;
 if(chosen)length.value=String(chosen.n);else length.selectedIndex=-1;
 length.hidden=!target||!lengths.length;
 if(booking.place)place.value=booking.place;
 form.append(who,length,place,submit);showModeLocation(form,date);
 submit.disabled=!chosen;
 const text=booking.error||people?.error||(target&&!chosen?'이 시간에 쓸 수 있는 수강권이 없어요':'');
 if(text){const note=make('span','week-book-note',text);note.setAttribute('role','alert');form.append(note)}
 const repaint=name=>{paintWeek();$('#weekBar').querySelector('[name='+name+']')?.focus({preventScroll:true})};
 who.onchange=()=>{booking.owner=who.value;booking.duration=0;booking.error='';repaint('owner')};
 length.onchange=()=>{booking.duration=Number(length.value);booking.error=''};
 place.onchange=()=>{booking.place=place.value};
 form.onsubmit=e=>{
  e.preventDefault();
  if(!target||!length.value)return;
  void addWeekLesson({action:'manual',owner:target.id,date,start,duration:length.value,...locationSelection(place.value),
   without_pass:manualWithoutPass(target,Number(length.value),people.orders)},teacherStudentName(target,people.students));
 };
 return form;
}
async function addWeekLesson(data,name){
 if(weekView.saving)return;weekView.saving=true;
 for(const el of $('#weekBar').querySelectorAll('button,select'))el.disabled=true;
 const booking=weekView.booking;
 try{
  await extraAction(data);
  clearWeekSelection();
  weekView.note={text:name+' · '+weekLabel(data.date)+' '+data.start+'–'+hm(mins(data.start)+Number(data.duration))+' 수업을 추가했어요'};
 }catch(e){
  // Keep the choices. If the time is gone after the reload, the note still explains why.
  booking.error=e.message;booking.asked=false;weekView.note={text:e.message,error:true};
 }finally{weekView.saving=false;weekView.people=null}
 try{await refresh()}catch(e){weekView.note={text:e.message,error:true};drawWeek()}
}
// Write to the student without leaving the calendar. The message carries the lesson it is about.
// One panel serves both buttons, so switching between them keeps what is already written.
function weekContactButton(row,asking=false){
 const contact=weekView.contact?.id===row.id?weekView.contact:null,open=!!contact&&contact.asking===asking;
 const b=button(asking?'변경 요청':'메시지','secondary',()=>{
  if(open)weekView.contact=null;
  else{weekView.contact=contact||weekContact(row);weekView.contact.ask(asking)}
  paintWeek();
  if(!open)weekView.contact.panel.querySelector('textarea').focus({preventScroll:true});
 });
 b.setAttribute('aria-expanded',String(open));return b;
}
function canMessageStudent(row){return !!row.student_id&&!row.student_id.startsWith('trial')}
// After a new time or a cancellation, the message to the student is ready to write.
function openChangedLessonContact(row,cancelled=false){
 const current=cancelled?row:adminCalendarRows.find(r=>r.id===row.id);
 if(!current||!canMessageStudent(current)||weekView.mode==='month')return;
 weekView.lesson=cancelled?null:current;weekView.contact=weekContact(current);weekView.contact.cancelled=cancelled;paintWeek();
}
function weekContact(row){
 const panel=make('div','week-contact'),log=make('div','week-contact-log'),form=make('form','week-contact-form'),text=make('textarea'),send=submitButton('보내기'),status=make('span','week-contact-status');
 const contact={id:row.id,panel,asking:false},owner=row.student_id,current=()=>weekView.contact===contact&&qaIdentity()==='teacher';
 log.setAttribute('role','log');log.setAttribute('aria-label',weekLessonName(row)+' 메시지');log.tabIndex=0;
 text.name='text';text.required=true;text.maxLength=3000;text.rows=2;text.setAttribute('aria-label',weekLessonName(row)+'에게 메시지');text.placeholder='메시지';
 status.setAttribute('role','status');
 const about=make('span','direct-lesson',lessonReferenceText(row));
 let lesson=row;
 const showAbout=()=>{
  about.textContent=lessonReferenceText(contact.asking?{date:row.date,start:row.start,end:row.end,requested:true}:lesson);
  text.placeholder=contact.asking?'변경이 필요한 이유':'메시지';send.textContent=contact.asking?'변경 요청 보내기':'보내기';
 };
 contact.ask=on=>{contact.asking=on;showAbout()};showAbout();
 form.append(about,text,send,status);panel.append(log,form);
 const load=async()=>{
  const data=await api('studio/direct-messages?owner='+encodeURIComponent(owner)+'&booking='+encodeURIComponent(row.id));if(!current())return;
  const {messages}=data;lesson=data.lesson;showAbout();
  log.replaceChildren();renderDirectConversation(log,messages,'teacher');log.scrollTop=log.scrollHeight;
  const ids=messages.filter(m=>m.sender==='student'&&!m.teacher_read).map(m=>m.id);
  if(ids.length){await api('studio/direct-messages',{owner,action:'read',ids});if(current())syncSiteNotices()}
 };
 const attempt=async work=>{try{await work();return true}catch(e){status.textContent=e.message;return false}};
 form.onsubmit=async e=>{
  e.preventDefault();const value=text.value.trim();if(!value||send.disabled)return;
  send.disabled=true;text.readOnly=true;status.textContent='';
  if(await attempt(()=>api('studio/direct-messages',{owner,action:'send',text:value,booking:row.id,request:contact.asking}))){
   text.value='';contact.ask(false);if(current())paintWeek();notifyTeacherAttentionChanged();await attempt(load);
  }
  send.disabled=false;text.readOnly=false;
 };
 if(local){send.disabled=true;status.textContent='실제 웹사이트에서 메시지를 보낼 수 있습니다.'}
 else void attempt(load);
 return contact;
}
// Ended lessons are chosen together, so one press marks several students. A mark can be
// changed by choosing the lesson again.
function paintWeekAttendance(bar,rows){
 const one=rows.length===1?rows[0]:null,actions=make('div','week-actions');
 bar.append(make('strong','',one?weekLessonName(one):'수업 '+rows.length+'건'),make('span','',one?weekLabel(one.date)+' '+one.start+'–'+one.end+' · '+lessonModeLabel(one):rows.map(weekAttendanceText).join(', ')));
 for(const [mark,label] of Object.entries(ATTENDANCE)){
  const b=button(label,'secondary',()=>saveWeekAttendance(rows,mark));
  b.setAttribute('aria-pressed',String(rows.every(r=>lessonAttendance(r)===mark)));actions.append(b);
 }
 if(one&&isConfirmedLesson(one))actions.append(button('Lesson notes','secondary',()=>openCalendarNote(one)));
 if(one&&canMessageStudent(one))actions.append(weekContactButton(one));
 actions.append(button('선택 취소','secondary',()=>{clearWeekSelection();paintWeek()}));
 bar.append(actions);if(weekView.contact)bar.append(weekView.contact.panel);
}
function weekAttendanceText(row){return weekLessonName(row)+' '+weekLabel(row.date)+' '+row.start}
async function saveWeekAttendance(rows,mark){
 if(weekView.saving)return;weekView.saving=true;
 for(const el of $('#weekBar').querySelectorAll('button'))el.disabled=true;
 const done=[],failed=[];
 for(const row of rows){
  try{await markStudentAttendance(row,mark);done.push(row)}catch(e){failed.push(weekAttendanceText(row)+': '+e.message)}
 }
 weekView.saving=false;clearWeekSelection();
 weekView.note={text:[done.length?done.map(weekLessonName).join(', ')+' · '+ATTENDANCE[mark]:'',...failed].filter(Boolean).join(' · '),error:!!failed.length};
 notifyTeacherAttentionChanged();
 try{await refreshAdminChange()}catch(e){weekView.note={text:weekView.note.text+' · '+e.message,error:true};drawCalendar()}
}
function paintWeekLesson(bar,row){
 bar.append(make('strong','',weekLessonName(row)),make('span','',weekLabel(row.date)+' '+row.start+'–'+row.end+' · '+lessonModeLabel(row)));
 const actions=make('div','week-actions');
 if(row.student_id&&isConfirmedLesson(row))actions.append(button('Lesson notes','secondary',()=>openCalendarNote(row)));
 if(canMessageStudent(row)){
  actions.append(weekContactButton(row));
  // Asking the student and moving the lesson here are two different things, so the names say who acts.
  if(adminCanChange(row))actions.append(weekContactButton(row,true));
 }
 if(adminCanChange(row))actions.append(button('직접 변경','secondary',()=>openAdminChange(row)),button('예약 취소','secondary',async()=>{
  if(!confirm(weekLessonName(row)+' · '+row.date+' '+row.start+(row.pass_order?'\n예약을 취소하고 수강권 1회를 돌려줄까요?':'\n예약을 취소할까요? 자동 환불은 되지 않습니다.')))return;
  try{await applyAdminChange(row,'cancel');weekView.lesson=null;weekView.note={text:'예약을 취소했어요'};await refreshAdminChange();openChangedLessonContact(row,true)}
  catch(e){weekView.lesson=null;weekView.note={text:e.message,error:true};paintWeek()}
 }));
 actions.append(button('닫기','secondary',()=>{weekView.lesson=null;paintWeek()}));bar.append(actions);if(weekView.contact)bar.append(weekView.contact.panel);
}
function pickWeekCells(cells,closing){
 if(weekView.closing!==closing)weekView.picked.clear();
 weekView.closing=closing;weekView.lesson=null;weekView.ended.clear();weekView.note=null;weekView.booking.error='';
 for(const cell of cells)weekView.picked.set(weekKey(cell.date,cell.t),cell);
}
function tapWeekCell(cell){
 if(canMarkAttendance(cell.lesson)){
  const {id}=cell.lesson,chosen=weekView.ended.has(id);
  weekView.picked.clear();weekView.lesson=null;weekView.note=null;
  if(chosen)weekView.ended.delete(id);else weekView.ended.set(id,cell.lesson);
  return paintWeek();
 }
 if(cell.lesson){const same=weekView.lesson?.id===cell.lesson.id;clearWeekSelection();weekView.lesson=same?null:cell.lesson;return paintWeek()}
 const key=weekKey(cell.date,cell.t);
 if(weekView.picked.has(key)){weekView.picked.delete(key);return paintWeek()}
 // The first tap on a time closed as one block selects that block.
 const block=!weekView.picked.size&&cell.block?[...weekView.cells.values()].filter(x=>x.block?.id===cell.block.id&&!x.lesson):[cell];
 pickWeekCells(block,cell.state==='open');paintWeek();
}
function weekCellFrom(target){return weekView.cells?.get(target.closest?.('.week-cell')?.dataset.key)}
$('#weekGrid').addEventListener('pointerdown',e=>{
 // Touch scrolls the page, so dragging is for a mouse only.
 const cell=weekCellFrom(e.target);if(e.pointerType!=='mouse'||e.button||!cell||cell.lesson)return;
 weekView.drag={from:cell,moved:false};
});
$('#weekGrid').addEventListener('pointerover',e=>{
 const drag=weekView.drag,cell=drag&&weekCellFrom(e.target);if(!cell||!drag.moved&&cell===drag.from)return;
 const dates=[drag.from.date,cell.date].sort(),low=Math.min(drag.from.t,cell.t),high=Math.max(drag.from.t,cell.t);
 if(!drag.moved)drag.base=weekView.closing===(drag.from.state==='open')?[...weekView.picked.values()]:[];
 drag.moved=true;weekView.picked.clear();
 pickWeekCells([...drag.base,...[...weekView.cells.values()].filter(x=>x.state===drag.from.state&&x.date>=dates[0]&&x.date<=dates[1]&&x.t>=low&&x.t<=high)],drag.from.state==='open');paintWeek();
});
document.addEventListener('pointerup',()=>{const drag=weekView.drag;weekView.drag=null;weekView.dragged=!!drag?.moved;setTimeout(()=>{weekView.dragged=false})});
document.addEventListener('pointercancel',()=>{weekView.drag=null});
$('#weekGrid').addEventListener('click',e=>{const cell=weekCellFrom(e.target);if(cell&&!weekView.dragged)tapWeekCell(cell)});
function applySchedule(schedule){if(schedule?.weekly&&schedule.days)Object.assign(studioSchedule,schedule)}
async function saveWeek(path,data,text,kept=[]){
 if(weekView.saving)return;weekView.saving=true;
 for(const el of [...$('#weekBar').querySelectorAll('button'),$('#timeOffSave'),...$('#timeOffRules').querySelectorAll('button')])el.disabled=true;
 let saved=false;
 try{
  const result=await api(path,data);applySchedule(result.schedule);clearWeekSelection();
  weekView.note={text:text+(result.kept?.length?' · 따로 정한 '+result.kept.length+'일은 그대로예요':''),undo:result.undo,lessons:[...kept,...result.lessons||[]],also:weekExceptions(data,result.kept)};saved=true;
 }catch(e){clearWeekSelection();weekView.note={text:e.message,error:true}}
 finally{weekView.saving=false}
 // Reload after a refusal too: another change may have made this view outdated.
 try{await refresh()}catch(e){weekView.note={text:e.message,error:true};drawCalendar()}
 return saved;
}
function undoWeek(undo){return saveWeek('admin/availability/undo',{undo},'되돌렸어요')}
$('#weekPrev').onclick=()=>moveCalendar(-1);$('#weekNext').onclick=()=>moveCalendar(1);
$('#weekToday').onclick=()=>{adminMonthDate=new Date(today()+'T12:00:00');showWeek(today())};
for(const b of $('#calendarViews').children)b.onclick=()=>setCalendarView(b.dataset.value);
$('#weekEarlier').onclick=()=>{weekView.from=Math.max(0,weekView.from-120);drawWeek()};$('#weekLater').onclick=()=>{weekView.to=Math.min(1410,weekView.to+120);drawWeek()};

// Closing time without looking for it on the calendar: every week or on chosen dates.
const timeOff={open:false,weekly:true,days:new Set()};
const weekdayNames='월화수목금토일';
function weekdayOf(date){return (new Date(date+'T00:00:00Z').getUTCDay()+6)%7}
function weekdayText(days){return [...days].length===7?'매일':[...days].sort().map(i=>weekdayNames[i]).join('·')}
function weeklyText(days){return [...days].length===7?'매일':'매주 '+weekdayText(days)}
function rangeText(start,end){return start===0&&end===1410?'하루 종일':hm(start)+'–'+hm(end)}
// Dates with their own hours keep them after a weekly change. One more press includes them.
function weekExceptions(data,kept){
 if(data.scope!=='week'||!kept?.length)return null;
 const ranges=kept.flatMap(date=>data.times.filter(x=>weekdayOf(x.date)===weekdayOf(date)).map(x=>({date,start:mins(x.start),end:mins(x.end)})));
 return {days:kept.length,ranges,open:data.open};
}
function saveWeekly(days,start,end,open){
 const times=[...days].sort().map(i=>({date:weekDate(today(),(i-weekdayOf(today())+7)%7),start:hm(start),end:hm(end)}));
 return saveWeek('admin/availability',{times,open,scope:'week',reason:''},weeklyText(days)+' '+rangeText(start,end)+(open?' 열었어요':' 닫았어요'));
}
// Lessons inside the chosen time stay, and are listed after saving.
function saveDates(ranges,open,reason){
 const times=[],lessons=new Map();
 for(const {date,start,end} of ranges){
  const rows=adminCalendarRows.filter(r=>r.date===date&&occupiesCalendarSlot(r));
  for(let t=start;t<end;t+=30){
   const cell=weekCell(date,t,rows),last=times.at(-1);
   if(cell.lesson&&!cell.past)lessons.set(cell.lesson.id,cell.lesson);
   if(cell.lesson||cell.past)continue;
   if(last?.date===date&&last.end===t)last.end=t+30;else times.push({date,start:t,end:t+30});
  }
 }
 const kept=[...lessons.values()].sort(compareLessonStart);
 if(!times.length||times.length>200){
  clearWeekSelection();weekView.note={text:times.length?'기간을 나누어 저장해 주세요':kept.length?'선택한 시간에 모두 수업이 있어요':'이미 지난 시간이에요',error:true,lessons:kept};paintWeek();return false;
 }
 const dates=[...new Set(times.map(x=>x.date))],plain=d=>weekLabel(d).replace(/ \(.*$/,'');
 const text=(dates.length>1?plain(dates[0])+' – '+plain(dates.at(-1)):weekLabel(dates[0]))+' '+rangeText(ranges[0].start,ranges[0].end)+(open?' 열었어요':' 닫았어요');
 return saveWeek('admin/availability',{times:times.map(x=>({date:x.date,start:hm(x.start),end:hm(x.end)})),open,scope:'date',reason},text,kept);
}
function timeOffChoice(){
 const f=$('#timeOffForm').elements,all=!timeOff.open&&f.allday.checked;
 const start=all?0:Number(f.start.value),end=all?1410:Number(f.end.value),verb=timeOff.open?' 열기':' 닫기';
 if(timeOff.weekly)return timeOff.days.size?{start,end,label:weeklyText(timeOff.days)+' '+rangeText(start,end)+verb}:{label:'요일을 선택하세요'};
 const from=f.from.value,until=f.until.value||from;
 if(!from)return {label:'날짜를 선택하세요'};
 if(until<from||from<today()||until>weekDate(today(),90))return {label:'날짜를 확인하세요'};
 const plain=d=>weekLabel(d).replace(/ \(.*$/,'');
 return {start,end,from,until,label:(until===from?weekLabel(from):plain(from)+' – '+plain(until))+' '+rangeText(start,end)+verb};
}
function paintTimeOff(){
 const form=$('#timeOffForm'),f=form.elements,press=(id,on)=>{for(const b of $(id).children)b.setAttribute('aria-pressed',String(on(b.dataset.value)))};
 if(!f.start.options.length){
  for(let t=0;t<=1410;t+=30){if(t<1410)f.start.append(new Option(hm(t),t));if(t)f.end.append(new Option(hm(t),t))}
  f.start.value='840';f.end.value='900';
 }
 press('#timeOffAction',v=>(v==='open')===timeOff.open);press('#timeOffRepeat',v=>(v==='week')===timeOff.weekly);press('#timeOffDays',v=>timeOff.days.has(Number(v)));
 $('#timeOffDays').hidden=!timeOff.weekly;$('#timeOffDates').hidden=timeOff.weekly;$('#timeOffAllDay').hidden=timeOff.open;f.reason.hidden=timeOff.open||timeOff.weekly;
 f.from.min=f.until.min=today();f.from.max=f.until.max=weekDate(today(),90);
 f.start.disabled=f.end.disabled=!timeOff.open&&f.allday.checked;
 const choice=timeOffChoice();$('#timeOffSave').textContent=choice.label;$('#timeOffSave').disabled=weekView.saving||choice.start===undefined;
 // The regular week in one line. A break inside it can be opened again right here.
 const hours=new Map(),breaks=new Map(),add=(map,key,day)=>map.set(key,[...map.get(key)||[],day]);
 studioSchedule.weekly.forEach((ranges,day)=>{
  add(hours,ranges.length?hm(ranges[0][0])+'–'+hm(ranges.at(-1)[1]):'휴무',day);
  for(let i=1;i<ranges.length;i++)add(breaks,ranges[i-1][1]+' '+ranges[i][0],day);
 });
 const rules=$('#timeOffRules');rules.replaceChildren(make('b','','매주 수업'));
 for(const [text,days] of hours)rules.append(make('span','',weekdayText(days)+' '+text));
 if(!breaks.size)return;
 rules.append(make('b','','매주 닫음'));
 for(const [key,days] of breaks){
  const [start,end]=key.split(' ').map(Number),text=weekdayText(days)+' '+rangeText(start,end);
  const b=button(text+' ✕','secondary',()=>saveWeekly(days,start,end,true));b.setAttribute('aria-label','매주 '+text+' 다시 열기');rules.append(b);
 }
}
$('#timeOffForm').addEventListener('click',e=>{
 const b=e.target.closest('.studio-segments>button');if(!b)return;
 const value=b.dataset.value,group=b.parentElement.id;
 if(group==='timeOffAction')timeOff.open=value==='open';
 else if(group==='timeOffRepeat')timeOff.weekly=value==='week';
 else if(!timeOff.days.delete(Number(value)))timeOff.days.add(Number(value));
 paintTimeOff();
});
$('#timeOffForm').addEventListener('change',e=>{
 const f=e.currentTarget.elements,start=Number(f.start.value),end=Number(f.end.value);
 // The other end follows, so the range is always valid.
 if(end<=start){if(e.target===f.end)f.start.value=String(Math.max(0,end-60));else f.end.value=String(Math.min(1410,start+60))}
 if(e.target===f.from&&(!f.until.value||f.until.value<f.from.value))f.until.value=f.from.value;
 paintTimeOff();
});
$('#timeOffForm').addEventListener('submit',async e=>{
 e.preventDefault();
 const f=e.currentTarget.elements,choice=timeOffChoice();if(weekView.saving||choice.start===undefined)return;
 let saved;
 if(timeOff.weekly)saved=await saveWeekly(timeOff.days,choice.start,choice.end,timeOff.open);
 else{
  const ranges=[];for(let date=choice.from;date<=choice.until;date=weekDate(date,1))ranges.push({date,start:choice.start,end:choice.end});
  saved=await saveDates(ranges,timeOff.open,f.reason.value);
 }
 if(saved){timeOff.days.clear();f.from.value=f.until.value=f.reason.value='';f.allday.checked=false}
 paintTimeOff();
});
