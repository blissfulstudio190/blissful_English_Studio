let teacherCalendarEpoch=0,teacherCalendarBusy=false;
$('#teacherLogout').addEventListener('click',()=>{
 teacherCalendarEpoch++;teacherCalendarBusy=false;
 unwrittenOwner='';unwrittenNotes=[];$('#teacherUnwrittenList').replaceChildren();closeTodayLesson();showUnwrittenNotes(false);$('#teacherTodayLessons').replaceChildren();clearWeekSelection();weekView.drafts.clear();showTimeOff(false);weekView.note=null;weekView.people=null;adminCalendarRows=[];$('#weekGrid').replaceChildren();$('#adminCalendarGrid').replaceChildren();paintWeek();
});
async function refresh(){
 if(!admin||student)return;
 const epoch=++teacherCalendarEpoch,showSummary=currentStudioView==='teacher';
 let rows,schedule;
 teacherCalendarBusy=true;
 try{
  if(currentStudioView==='accountingPage')await loadAccounting();
  if(epoch!==teacherCalendarEpoch||!admin||student)return;
  [rows,schedule]=await Promise.all([loadTeacherBookings(showSummary),showSummary&&!local?api('admin/availability'):null]);
 }finally{if(epoch===teacherCalendarEpoch)teacherCalendarBusy=false}
 if(epoch!==teacherCalendarEpoch||!admin||student)return;
 adminCalendarRows=rows;applySchedule(schedule);drawCalendar();
 if(showSummary&&currentStudioView==='teacher')paintTeacherToday(rows);
 paintUpcomingBookings(rows);
}
// The one list of coming lessons. It adds what the calendar has no room for: contact details, Meet links and unpaid entries.
function paintUpcomingBookings(rows){
 const upcoming=rows.filter(isUpcomingLesson).sort(compareLessonStart);
 $('#records').replaceChildren(...upcoming.map(r=>{
  const row=make('div','admin-row'),info=make('div'),actions=make('div','booking-actions');
  info.append(make('b','',teacherBookingName(r)),make('div','tiny',r.date+' · '+r.start+'–'+r.end+' · '+lessonModeLabel(r)),
   make('div','tiny',[r.email,r.phone,r.amount?fmt(r.amount):''].filter(Boolean).join(' · ')));
  if(r.lesson_mode==='online'&&adminCanChange(r))info.append(onlineMeetingAdmin(r));
  actions.append(make('span','pill',r.status));
  if(adminCanChange(r))actions.append(button('Lesson notes','secondary',()=>openCalendarNote(r)));
  if(['demo','pending','failed'].includes(r.status)||(r.pass_order&&r.status==='paid'))actions.append(button('Remove','danger',()=>removeUpcomingBooking(r)));
  row.append(info,actions);return row;
 }));
 if(!upcoming.length)$('#records').textContent='예정된 예약이 없습니다.';
}
async function removeUpcomingBooking(r){
 try{
  const quote=r.student_id&&isConfirmedLesson(r)?await cancellationQuote(r,true):null;
  if(!confirm(quote?cancellationMessage(quote):'Remove this entry?'))return;
  if(local){
   const rows=load(),x=rows.find(x=>x.id===r.id);
   if(x?.pass_order&&isConfirmedLesson(x)){const orders=allOrders();x.pass_returned=localRefund(orders,x,1);x.status='cancelled';saveOrders(orders);save(rows)}
   else save(rows.filter(x=>x.id!==r.id));
  }else await api('admin/remove',{id:r.id,quote});
  await refresh();
 }catch(e){$('#adminError').textContent=e.message}
}

// The week view opens and closes time. Selection is a set of 'date time' keys in one
// state (open or closed), so the panel beside it always has a single, clear action.
// Day, Week and Month are one calendar. It opens on Week on every device (owner request, December 31, 2026).
const weekView={mode:'week',start:null,day:null,from:720,to:1320,shown:[720,1320],picked:new Map(),closing:false,lesson:null,ended:new Map(),note:null,drag:null,saving:false,booking:{},people:null,contact:null,drafts:new Map(),adding:null,tapped:''};
function weekDate(day,offset){const d=new Date(day+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+offset);return d.toISOString().slice(0,10)}
function weekMonday(date){return weekDate(date,-((new Date(date+'T00:00:00Z').getUTCDay()+6)%7))}
function weekDates(){return Array.from({length:7},(_,i)=>weekDate(weekView.start,i))}
function weekLabel(date){return studentDateLabel(date)}
function weekShortDate(date){
 const short=make('span','week-date-short');
 short.append(make('i','',weekLabel(date).match(/\((.)\)/)[1]),' ',make('b','',String(Number(date.slice(8)))));return short;
}
function weekKey(date,t){return date+' '+hm(t)}
function weekCell(date,t,rows){
 const at=rows.filter(r=>mins(r.start)<t+30&&mins(r.end)>t),lesson=at.find(r=>r.status!=='blocked'),block=at.find(r=>r.status==='blocked');
 const past=seoulLessonMillis(date,hm(t))+1800000<=Date.now()||date>weekDate(today(),90);
 const inside=openRanges(date).some(([a,b])=>a<=t&&t+30<=b);
 return {date,t,lesson,block,past,state:lesson?(lesson.status==='no_show'?'absent':'booked'):block||!inside?'closed':'open'};
}
function weekLessonName(row){return isConfirmedLesson(row)||row.status==='no_show'?teacherBookingName(row):'결제 확인 중'}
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
function clearWeekSelection(){weekView.picked.clear();weekView.ended.clear();weekView.lesson=null;weekView.booking={};weekView.contact=null;weekView.adding=null}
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
 weekView.mode=mode;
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
 paintTimeOff();drawWeek();fitWeek();
 if(!month)return;
 $('#weekTitle').textContent=studioMonthTitle(adminMonthDate.getFullYear(),adminMonthDate.getMonth());
 $('#weekPrev').disabled=$('#weekNext').disabled=false;$('#weekEarlier').hidden=$('#weekLater').hidden=true;
 drawAdminCalendar();markWeekChoice();
}
// The whole week fits the screen below what stands above it. Where that would make a time too
// low to read or press, as on a phone on its side, the times keep their usual height and scroll.
function fitWeek(){
 const grid=$('#weekGrid'),times=grid.querySelector('.week-times');
 grid.style.removeProperty('--slot');
 if(weekView.mode!=='week'||!times?.getClientRects().length)return;
 const usual=parseFloat(getComputedStyle(times).gridTemplateRows),slots=(weekView.shown[1]-weekView.shown[0])/30;
 // What is only open for a moment above the calendar does not squeeze it.
 const open=['#timeOffPanel','#teacherTodayOpen','#teacherUnwrittenNotes'].reduce((sum,id)=>sum+$(id).offsetHeight,0);
 const room=document.documentElement.clientHeight-(times.getBoundingClientRect().top+scrollY-open)-8;
 const slot=Math.floor(room/slots*2)/2;
 if(slot>=12&&slot<usual)grid.style.setProperty('--slot',slot+'px');
}
window.addEventListener('resize',fitWeek);
function drawWeek(){
 if(!admin)return;
 const firstWeek=weekMonday(weekFloor()),lastDay=weekDate(today(),90),single=weekView.mode==='day';
 if(!weekView.start||weekView.start<firstWeek){weekView.day=today();weekView.start=weekMonday(today())}
 const dates=weekDates(),rows=new Map(dates.map(d=>[d,adminCalendarRows.filter(r=>r.date===d&&showsOnTeacherCalendar(r))]));
 // Noon to ten, and always all opening hours and lessons. Closed mornings open with 더 이른 시간.
 let from=weekView.from,to=weekView.to;
 for(const d of single?[weekView.day]:dates){
  for(const [a,b] of openRanges(d)){from=Math.min(from,a);to=Math.max(to,b)}
  for(const r of rows.get(d))if(r.status!=='blocked'){from=Math.min(from,Math.floor(mins(r.start)/30)*30);to=Math.max(to,Math.ceil(mins(r.end)/30)*30)}
 }
 to=Math.min(to,1410);weekView.shown=[from,to];
 $('#weekTitle').textContent=single?weekLabel(weekView.day):weekLabel(dates[0]).replace(/ \(.*$/,'')+' – '+weekLabel(dates[6]).replace(/ \(.*$/,'');
 $('#weekPrev').disabled=(single?weekView.day:dates[0])<=firstWeek;$('#weekNext').disabled=weekDate(single?weekView.day:weekView.start,single?1:7)>lastDay;
 $('#weekEarlier').hidden=from<=0;$('#weekLater').hidden=to>=1410;
 $('#weekStrip').replaceChildren(...dates.map(d=>{
  const b=button(weekLabel(d).match(/\((.)\)/)[1]+' '+Number(d.slice(8)),'secondary',()=>showWeek(d));b.setAttribute('aria-label',weekLabel(d));b.setAttribute('aria-pressed',String(d===weekView.day));b.disabled=d>lastDay;b.classList.toggle('today',d===today());markHoliday(b,d);return b;
 }));
 const live=new Map(),lessons=new Map(),row=t=>String((t-from)/30+1);
 const hours=make('div','week-hours');hours.setAttribute('aria-hidden','true');
 for(let t=Math.ceil(from/60)*60;t<to;t+=60){const label=make('span','',hm(t).slice(0,2));label.append(make('i','',':00'));label.style.gridRow=row(t);hours.append(label)}
 $('#weekGrid').style.setProperty('--slots',(to-from)/30);
 $('#weekGrid').replaceChildren(...(weekView.mode==='month'?[]:[hours,...(single?[weekView.day]:dates).map(date=>{
  const column=make('section','week-day'+(date===today()?' today':'')),head=make('div','week-head'),name=single?make('b'):button('','week-date',()=>setCalendarView('day',date));
  // Seven columns on a phone have room for the weekday and the day only.
  name.append(make('span','week-date-full',weekLabel(date)),weekShortDate(date));
  if(!single)name.setAttribute('aria-label',weekLabel(date)+' 하루 보기');
  column.dataset.date=date;column.setAttribute('aria-label',weekLabel(date));markHoliday(name,date);
  // The place is small text. A click on it opens the choices.
  const place=make('select','week-place');place.setAttribute('aria-label',weekLabel(date)+' 대면 장소');
  for(const [value,label] of [['',placePaused('bangbae')?'제한 없음':'영등포·방배'],['yeongdeungpo','영등포'],['bangbae','방배']]){if(value&&placePaused(value,restrictedLocation(date)))continue;const o=make('option','',label);o.value=value;place.append(o)}
  place.value=restrictedLocation(date)||'';place.disabled=date<today()||date>lastDay;
  place.onchange=()=>saveWeek('admin/availability/location',{date,location:place.value||null},weekLabel(date)+' 장소를 바꿨어요');
  head.append(name,place);column.append(head);
  // Open time is blank and closed time is shaded. A lesson lies over its own times as one block.
  const times=make('div','week-times'),booked=rows.get(date).filter(r=>r.status!=='blocked').sort(compareLessonStart);
  for(let t=from;t<to;t+=30){
   for(const r of booked)if(!lessons.has(r.id)&&mins(r.start)<t+30){lessons.set(r.id,r);times.append(weekLessonBlock(r,from,booked))}
   const cell=weekCell(date,t,rows.get(date));if(cell.lesson)continue;
   const key=weekKey(date,t),b=button('','week-cell '+cell.state);
   b.dataset.key=key;b.disabled=cell.past;b.style.gridRow=row(t);b.title=hm(t);
   b.setAttribute('aria-label',weekLabel(date)+' '+hm(t)+' '+(cell.state==='open'?'열림':'닫힘 · '+weekReason(cell)));
   if(!b.disabled)live.set(key,cell);
   times.append(b);
  }
  column.append(times);return column;
 })]));
 weekView.lessons=lessons;
 weekView.cells=live;
 for(const id of weekView.ended.keys()){const row=adminCalendarRows.find(r=>r.id===id);if(canMarkAttendance(row))weekView.ended.set(id,row);else weekView.ended.delete(id)}
 // Drop a selected time that changed underneath, for example a new booking.
 for(const [key] of weekView.picked){const cell=live.get(key);if(cell&&cell.state===(weekView.closing?'open':'closed'))weekView.picked.set(key,cell);else weekView.picked.delete(key)}
 paintWeek();
}
// Lessons at the same time, such as an absence and its new booking, stand side by side.
function weekLessonBlock(row,from,booked){
 const start=mins(row.start),end=mins(row.end),same=booked.filter(r=>mins(r.start)<end&&mins(r.end)>start),mark=ATTENDANCE[lessonAttendance(row)];
 const b=button('','week-lesson '+(row.status==='no_show'?'absent':'booked')+(end-start<=30?' short':''));
 b.dataset.lesson=row.id;b.dataset.key=weekKey(row.date,Math.floor(start/30)*30);
 for(const [name,value] of [['--top',(start-from)/30],['--span',(end-start)/30],['--lane',same.indexOf(row)],['--lanes',same.length]])b.style.setProperty(name,value);
 b.append(make('strong','week-name',weekLessonName(row)),make('span','week-lesson-time',row.start+'–'+row.end));
 if(mark)b.append(make('span','week-mark',mark));
 b.setAttribute('aria-label',weekLabel(row.date)+' '+row.start+'–'+row.end+' '+weekLessonName(row)+(mark?' · '+mark:''));
 return b;
}
function markWeekChoice(){
 for(const b of $('#weekBody').querySelectorAll('.week-cell,[data-lesson]')){
  const id=b.dataset.lesson,on=id?id===weekView.lesson?.id||weekView.ended.has(id):weekView.picked.has(b.dataset.key);
  b.classList.toggle('picked',on);b.setAttribute('aria-pressed',String(on));
 }
}
// The panel opens when a drag ends. Opening it earlier would move the times under the mouse.
function paintWeek(){
 markWeekChoice();
 if(weekView.drag?.moved)return;
 const bar=$('#weekBar');
 // Keep the reason field and its focus while the selection grows.
 const reason=bar.querySelector('.week-time-form input')?.value||'';
 // An open message stays as it is, unsent words included, while its lesson is selected.
 const chosen=weekView.lesson||(weekView.ended.size===1?[...weekView.ended.values()][0]:null);
 if(weekView.contact?.id!==chosen?.id&&!(weekView.contact?.cancelled&&weekView.note&&!chosen))weekView.contact=null;
 const contact=weekView.contact,writing=contact?.panel.contains(document.activeElement)?document.activeElement:null,read=contact?.panel.firstChild.scrollTop;
 bar.replaceChildren();
 fillWeekPanel(bar,reason);
 if(weekView.saving)for(const el of bar.querySelectorAll('button,select,input'))el.disabled=true;
 $('#weekBody').classList.toggle('with-panel',bar.childElementCount>0);
 $('#weekAdd').setAttribute('aria-expanded',String(!!weekView.adding));
 if(contact)queueMicrotask(()=>{if(weekView.contact!==contact||!contact.panel.isConnected)return;contact.panel.firstChild.scrollTop=read;writing?.focus({preventScroll:true})});
}
function weekPanelHead(title,detail,label,close){
 const head=make('div','week-panel-head'),text=make('div'),b=button('✕','secondary week-panel-close',close);
 text.append(make('strong','',title));if(detail)text.append(make('span','',detail));
 b.setAttribute('aria-label',label);head.append(text,b);return head;
}
function closeWeekPanel(){clearWeekSelection();weekView.note=null;paintWeek()}
function fillWeekPanel(bar,reason){
 if(weekView.ended.size)return paintWeekAttendance(bar,[...weekView.ended.values()].sort(compareLessonStart));
 if(weekView.lesson)return paintWeekLesson(bar,weekView.lesson);
 const times=weekPicked();
 if(!times.length&&weekView.adding){
  const booking=weekBookingForm(),{date,start}=weekView.adding;
  bar.append(weekPanelHead('수업 추가 · 시간 닫기','','닫기',closeWeekPanel),booking);
  if(date&&start)bar.append(weekTimeForm([{date,start:mins(start),end:mins(start)+30}],true,reason,true,true));
  return;
 }
 if(!times.length){
  const note=weekView.note;if(!note)return;
  const head=weekPanelHead(note.text,'','닫기',closeWeekPanel),actions=make('div','week-actions');head.firstChild.setAttribute('role',note.error?'alert':'status');bar.append(head);
  if(note.undo)actions.append(button('되돌리기','secondary',()=>undoWeek(note.undo)));
  if(note.also)actions.append(button('그 '+note.also.days+'일도 '+(note.also.open?'열기':'닫기'),'secondary',()=>saveDates(note.also.ranges,note.also.open,'')));
  if(actions.childElementCount)bar.append(actions);
  if(note.lessons?.length){const list=make('div','week-kept');list.append(make('b','','그대로 둔 수업 '+note.lessons.length+'건'));for(const x of note.lessons){const row=adminCalendarRows.find(r=>r.id===x.id);list.append(button(weekLabel(x.date)+' '+x.start+(row?' '+weekLessonName(row):''),'secondary',()=>{showWeek(x.date);if(row)tapWeekLesson(row)}))}bar.append(list)}
  if(weekView.contact)bar.append(weekView.contact.panel);
  return;
 }
 const closing=weekView.closing,cells=[...weekView.picked.values()];
 const booking=closing&&times.length===1?weekBookingForm(times[0]):null;
 bar.append(weekPanelHead(weekRangeText(times),closing?'':[...new Set(cells.map(weekReason))].join(', '),'선택 취소',closeWeekPanel));
 if(booking)bar.append(booking);
 bar.append(weekTimeForm(times,closing,reason,!!booking));
}
// Both a marked range and the toolbar's date/start picker can close time without choosing a student.
function weekTimeForm(times,closing,reason,booking,adding=false){
 const form=make('div','week-time-form'),verb=closing?'닫기':'열기',days=new Set(times.map(x=>x.date)).size;
 let end;
 if(adding){
  const range=times[0],label=make('label','week-close-end','닫는 시간 종료');
  end=make('select');end.name='closeEnd';end.setAttribute('aria-label','닫는 시간 종료');
  for(let t=range.end;t<=1410;t+=30)end.append(new Option(hm(t),String(t)));
  end.value=String(weekView.adding.closeEnd||range.end);
  if(!end.value)end.value=String(range.end);
  end.onchange=()=>{weekView.adding.closeEnd=Number(end.value)};
  label.append(end);form.append(label);
 }
 const input=closing?make('input'):null;
 if(input){input.placeholder='닫는 사유 (선택)';input.maxLength=100;input.value=reason;input.setAttribute('aria-label','사유');form.append(input)}
 const save=scope=>{
  const ranges=adding?[{...times[0],end:Number(end.value)}]:times,why=input?.value||'';
  // A typed interval can contain lessons; leave them intact just as the time-off form does.
  if(adding&&scope==='date')return saveDates(ranges,false,why);
  return saveWeek('admin/availability',{times:ranges.map(x=>({date:x.date,start:hm(x.start),end:hm(x.end)})),open:!closing,scope,reason:why},weekRangeText(ranges)+(scope==='week'?' 매주':'')+(closing?' 닫았어요':' 열었어요'));
 };
 const actions=make('div','week-actions');
 actions.append(button((days>1?'선택한 날만 ':'이 날만 ')+verb,booking?'secondary':'primary',()=>save('date')),button('매주 '+verb,'secondary',()=>save('week')));
 form.append(actions);return form;
}
// Adding a lesson uses the same roster, passes and booking action as the Students page.
function loadWeekPeople(){
 if(weekView.people&&(!weekView.people.ready||Date.now()-weekView.people.at<60000))return;
 const people=weekView.people={at:Date.now(),ready:false,students:[],orders:[]};
 const current=()=>weekView.people===people&&qaIdentity()==='teacher';
 Promise.all([
  local?workspace():api('admin/student-roster',undefined,'GET',{noStore:true}),
  local?{orders:allOrders()}:api('admin/passes',undefined,'GET',{headers:{'X-Studio-Scope':'classroom'}})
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
// A lesson can start in any open time up to 90 days ahead, also outside the week on the screen.
function openWeekAdd(){
 if(weekView.adding)return closeWeekPanel();
 clearWeekSelection();weekView.note=null;
 const shown=weekView.mode==='day'?weekView.day:weekView.mode==='week'?weekView.start:today();
 weekView.adding={date:shown<today()?today():shown,start:''};paintWeek();
}
function weekAddTime(){
 const adding=weekView.adding,dates=[];
 for(let date=today();date<=weekDate(today(),90);date=weekDate(date,1))if(available(date,25,adminCalendarRows,0).length)dates.push(date);
 if(!dates.includes(adding.date)){adding.date=dates.find(d=>d>adding.date)||dates[0]||'';adding.closeEnd=null}
 const starts=adding.date?available(adding.date,25,adminCalendarRows,0):[];
 if(!starts.includes(adding.start)){adding.start=starts[0]||'';adding.closeEnd=null}
 const date=make('select'),start=make('select');
 date.name='date';date.setAttribute('aria-label','날짜');date.append(...dates.map(d=>new Option(weekLabel(d),d)));date.value=adding.date;
 start.name='start';start.setAttribute('aria-label','시작 시간');start.append(...starts.map(t=>new Option(t,t)));start.value=adding.start;
 return {date,start};
}
function weekBookingForm(time){
 const when=time?null:weekAddTime();
 if(when)time={date:weekView.adding.date,start:mins(weekView.adding.start||'00:00')};
 const {date}=time,start=hm(time.start),booking=weekView.booking;
 if(!when&&!available(date,25,adminCalendarRows,0).includes(start))return null;
 // A repaint while choosing must not start another request.
 if(!booking.asked){booking.asked=true;loadWeekPeople()}
 const people=weekView.people,form=make('form','week-book'),who=make('select'),length=make('select');
 const place=$('#manualForm').elements.lesson_mode.cloneNode(true),submit=submitButton('수업 추가');
 who.name='owner';who.setAttribute('aria-label','학생');
 length.name='duration';length.setAttribute('aria-label','수업 시간');place.setAttribute('aria-label','수업 방식');
 const students=people?.ready?studentRoster(people.students):[],target=students.find(s=>s.id===booking.owner);
 who.append(new Option(people?.ready?'학생 선택':'학생 불러오는 중…',''),...students.map(s=>new Option(classroomAlias(s),s.id)));
 who.value=target?.id||'';who.disabled=!people?.ready;
 const lengths=target&&date?weekBookingLengths(date,start,target):[],open=lengths.filter(x=>x.open);
 for(const x of lengths){const option=new Option(x.label,x.n);option.disabled=!x.open;length.append(option)}
 // The marked time decides the length. One marked cell means a regular 50-minute lesson.
 const span=when?30:time.end-time.start,fits=open.filter(x=>span<=30?x.n===50:x.n<=span).at(-1)||open[0];
 const chosen=open.find(x=>x.n===booking.duration)||fits;
 if(chosen)length.value=String(chosen.n);else length.selectedIndex=-1;
 length.hidden=!target||!lengths.length;
 if(booking.place)place.value=booking.place;
 if(when)form.append(when.date,when.start);
 const repeat=make('select');
 repeat.name='repeat_count';repeat.setAttribute('aria-label','매주 반복 횟수');
 const maximum=target&&date&&!local&&!target.invited_pending&&!target.id.startsWith('trialguest_')
  ?Math.min(13,1+Math.floor((Date.parse(weekDate(today(),90))-Date.parse(date))/604800000)):1;
 for(let i=1;i<=maximum;i++)repeat.append(new Option(i===1?'반복 없음':'매주 '+i+'회 · '+weeklyDate(date,i-1)+'까지',i));
 repeat.hidden=maximum<2;
 repeat.value=String(booking.repeat<=maximum?booking.repeat:1);
 repeat.onchange=()=>{booking.repeat=Number(repeat.value)};
 form.append(who,length,place,repeat,submit);if(date)showModeLocation(form,date);
 submit.disabled=!chosen;
 const text=booking.error||people?.error||(!date?'열린 시간이 없어요':target&&!chosen?'이 시간에 쓸 수 있는 수강권이 없어요':'');
 if(text){const note=make('span','week-book-note',text);note.setAttribute('role','alert');form.append(note)}
 const repaint=name=>{paintWeek();$('#weekBar').querySelector('[name='+name+']')?.focus({preventScroll:true})};
 if(when){
  when.date.onchange=()=>{Object.assign(weekView.adding,{date:when.date.value,start:'',closeEnd:null});booking.error='';repaint('date')};
  when.start.onchange=()=>{Object.assign(weekView.adding,{start:when.start.value,closeEnd:null});booking.error='';repaint('start')};
 }
 who.onchange=()=>{booking.owner=who.value;booking.repeat=1;booking.duration=0;booking.error='';repaint('owner')};
 length.onchange=()=>{booking.duration=Number(length.value);booking.error=''};
 place.onchange=()=>{booking.place=place.value};
 form.onsubmit=e=>{
  e.preventDefault();
  if(!target||!length.value)return;
  const count=Number(repeat.value);
  if(count>1&&!confirm(date+'부터 '+weeklyDate(date,count-1)+'까지 매주 '+start+' (한국 시간) · '+count+'회 수업을 예약할까요?'))return;
  void addWeekLesson({...(count>1?{repeat_count:count}:{}),action:'manual',owner:target.id,date,start,duration:length.value,...locationSelection(place.value),
   without_pass:manualWithoutPass(target,Number(length.value),people.orders)},classroomAlias(target));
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
  // Show the day of the new lesson.
  weekView.day=data.date;weekView.start=weekMonday(data.date);adminMonthDate=new Date(data.date.slice(0,7)+'-01T12:00:00');
  weekView.note={text:name+(data.repeat_count?' · 매주 '+data.repeat_count+'회':'')+' · '+weekLabel(data.date)+' '+data.start+'–'+hm(mins(data.start)+Number(data.duration))+' 수업을 추가했어요'};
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
 if(!current||!canMessageStudent(current))return;
 weekView.lesson=cancelled?null:current;weekView.contact=weekContact(current);weekView.contact.cancelled=cancelled;paintWeek();revealWeekChoice();
}
function weekContact(row){
 const panel=make('div','week-contact'),log=make('div','week-contact-log'),form=make('form','week-contact-form'),text=make('textarea'),send=submitButton('보내기'),status=make('span','week-contact-status');
 const contact={id:row.id,panel,asking:false},owner=row.student_id,current=()=>weekView.contact===contact&&qaIdentity()==='teacher';
 log.setAttribute('role','log');log.setAttribute('aria-label',weekLessonName(row)+' 메시지');log.tabIndex=0;
 text.name='text';text.required=true;text.maxLength=3000;text.rows=2;text.setAttribute('aria-label',weekLessonName(row)+'에게 메시지');text.placeholder='메시지';
 status.setAttribute('role','status');
 // Unsent words wait here while another lesson or week is open.
 text.value=weekView.drafts.get(row.id)||'';text.oninput=()=>weekView.drafts.set(row.id,text.value);
 const about=make('span','direct-lesson',lessonReferenceText(row));
 let lesson=row;
 const showAbout=()=>{
  about.textContent=lessonReferenceText(contact.asking?{date:row.date,start:row.start,end:row.end,requested:true}:lesson);
  text.placeholder=contact.asking?'변경이 필요한 이유':'메시지';send.textContent=contact.asking?'변경 요청 보내기':'보내기';
 };
 contact.ask=on=>{contact.asking=on;showAbout()};showAbout();
 form.append(about,text,send,status);panel.append(log,form);
 const chat=local?null:directConversation('teacher',owner,{booking:row.id});
 const load=async()=>{
  await chat.load();if(!current())return;
  lesson=chat.lesson;showAbout();
  chat.draw(log);log.scrollTop=log.scrollHeight;
  const ids=chat.unread();
  if(ids.length){await api('studio/direct-messages',{owner,action:'read',ids});if(current())syncSiteNotices()}
 };
 const attempt=async work=>{try{await work();return true}catch(e){status.textContent=e.message;return false}};
 form.onsubmit=async e=>{
  e.preventDefault();const value=text.value.trim();if(!value||send.disabled)return;
  send.disabled=true;text.readOnly=true;status.textContent='';
  if(await attempt(()=>api('studio/direct-messages',{owner,action:'send',text:value,booking:row.id,request:contact.asking}))){
   text.value='';weekView.drafts.delete(row.id);contact.ask(false);if(current())paintWeek();notifyTeacherAttentionChanged();await attempt(load);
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
 const one=rows.length===1?rows[0]:null,marks=make('div','week-marks'),actions=make('div','week-actions');
 bar.append(weekPanelHead(one?weekLessonName(one):'수업 '+rows.length+'건',one?weekLessonDetail(one):rows.map(weekAttendanceText).join(', '),'선택 취소',closeWeekPanel));
 for(const [mark,label] of Object.entries(ATTENDANCE)){
  const b=button(label,'secondary',()=>saveWeekAttendance(rows,mark));
  b.setAttribute('aria-pressed',String(rows.every(r=>lessonAttendance(r)===mark)));marks.append(b);
 }
 bar.append(marks);
 if(one&&canMessageStudent(one))actions.append(weekContactButton(one));
 appendLessonActions(actions,one);
 if(actions.childElementCount)bar.append(actions);
 if(weekView.contact)bar.append(weekView.contact.panel);
}
function weekLessonDetail(row){return weekLabel(row.date)+' '+row.start+'–'+row.end+lessonZoneHint(row.date,row.start,row.end)+' · '+lessonModeLabel(row)}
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
function appendLessonActions(actions,row){
 if(!row?.student_id||!isConfirmedLesson(row))return;
 actions.append(button('Lesson notes','secondary',()=>openCalendarNote(row)));
 if(!row.student_id.startsWith('trialguest_')){
  actions.append(
   button('수업 자료','secondary',()=>openTeacherMaterials(row.student_id,'',row)),
   button('학생 정보','secondary',()=>openManagedStudent(row.student_id))
  );
 }
}
function paintWeekLesson(bar,row){
 const actions=make('div','week-actions');
 bar.append(weekPanelHead(weekLessonName(row),weekLessonDetail(row),'닫기',closeWeekPanel));
 appendLessonActions(actions,row);
 if(canMessageStudent(row)){
  actions.append(weekContactButton(row));
  // Asking the student and moving the lesson here are two different things, so the names say who acts.
  if(adminCanChange(row)&&row.date>seoulDayKey())actions.append(weekContactButton(row,true));
 }
 if(adminCanChange(row))actions.append(button('직접 변경','secondary',()=>openAdminChange(row)));
 if(actions.childElementCount)bar.append(actions);
 if(weekView.contact)bar.append(weekView.contact.panel);
 if(!adminCanChange(row))return;
 // Cancelling stands apart, so it is never pressed in place of a change.
 const cancel=make('div','week-cancel');cancel.append(button('예약 취소','danger',async()=>{
  try{
   const quote=await cancellationQuote(row,true);
   if(!confirm(weekLessonName(row)+' · '+cancellationMessage(quote)+(row.pass_order?'':' 자동 환불은 되지 않습니다.')))return;
   await applyAdminChange(row,'cancel',undefined,undefined,quote);weekView.lesson=null;weekView.note={text:'예약을 취소했어요'};await refreshAdminChange();openChangedLessonContact(row,true)}
  catch(e){weekView.lesson=null;weekView.note={text:e.message,error:true};paintWeek()}
 }));
 bar.append(cancel);
}
// On a phone the panel lies over the foot of the page, so the page moves until the choice is above it.
const weekSheet=matchMedia('(max-width:760px)');
function revealWeekChoice(){
 const bar=$('#weekBar'),chosen=weekView.tapped&&$('#weekBody').querySelector(weekView.tapped+'.picked');
 if(!weekSheet.matches||!bar.childElementCount||!chosen)return;
 const box=chosen.getBoundingClientRect(),fixed=weekView.mode==='week'?chosen.closest('.week-day').firstChild:$('#weekStrip');
 const top=Math.max(0,$('body>header').getBoundingClientRect().bottom)+fixed.offsetHeight+4;
 const foot=bar.offsetTop-8,move=box.bottom>foot?Math.min(box.bottom-foot,box.top-top):box.top<top?box.top-top:0;
 if(Math.abs(move)>1)scrollBy({top:move,behavior:'instant'});
}
new ResizeObserver(revealWeekChoice).observe($('#weekBar'));
if(window.visualViewport){
 // The on-screen keyboard covers the foot of the page, so the panel rises above it.
 const view=window.visualViewport,fit=()=>$('#weekBar').style.setProperty('--keyboard',Math.max(0,Math.round(innerHeight-view.height-view.offsetTop))+'px');
 view.addEventListener('resize',fit);view.addEventListener('scroll',fit);
}
function pickWeekCells(cells,closing){
 if(weekView.closing!==closing)weekView.picked.clear();
 weekView.closing=closing;weekView.lesson=null;weekView.adding=null;weekView.ended.clear();weekView.note=null;weekView.booking.error='';
 for(const cell of cells)weekView.picked.set(weekKey(cell.date,cell.t),cell);
}
function tapWeekLesson(row){
 weekView.tapped='[data-lesson="'+CSS.escape(row.id)+'"]';
 if(canMarkAttendance(row)){
  const {ended}=weekView;
  weekView.picked.clear();weekView.lesson=null;weekView.adding=null;weekView.note=null;
  if(!ended.delete(row.id))ended.set(row.id,row);
 }else{
  const same=weekView.lesson?.id===row.id;
  clearWeekSelection();weekView.note=null;weekView.lesson=same?null:row;
 }
 paintWeek();revealWeekChoice();
}
function tapWeekCell(cell){
 const key=weekKey(cell.date,cell.t);
 weekView.tapped='[data-key="'+key+'"]';
 if(weekView.picked.has(key)){weekView.picked.delete(key);return paintWeek()}
 // The first tap on a time closed as one block selects that block.
 const block=!weekView.picked.size&&cell.block?[...weekView.cells.values()].filter(x=>x.block?.id===cell.block.id):[cell];
 pickWeekCells(block,cell.state==='open');paintWeek();revealWeekChoice();
}
function weekCellFrom(target){return weekView.cells?.get(target.closest?.('.week-cell')?.dataset.key)}
$('#weekGrid').addEventListener('pointerdown',e=>{
 // Touch scrolls the page, so dragging is for a mouse only.
 const cell=weekCellFrom(e.target);if(e.pointerType!=='mouse'||e.button||!cell)return;
 weekView.drag={from:cell,moved:false};
});
$('#weekGrid').addEventListener('pointerover',e=>{
 const drag=weekView.drag,cell=drag&&weekCellFrom(e.target);if(!cell||!drag.moved&&cell===drag.from)return;
 const dates=[drag.from.date,cell.date].sort(),low=Math.min(drag.from.t,cell.t),high=Math.max(drag.from.t,cell.t);
 if(!drag.moved)drag.base=weekView.closing===(drag.from.state==='open')?[...weekView.picked.values()]:[];
 drag.moved=true;weekView.picked.clear();
 pickWeekCells([...drag.base,...[...weekView.cells.values()].filter(x=>x.state===drag.from.state&&x.date>=dates[0]&&x.date<=dates[1]&&x.t>=low&&x.t<=high)],drag.from.state==='open');paintWeek();
});
document.addEventListener('pointerup',()=>{const drag=weekView.drag;weekView.drag=null;weekView.dragged=!!drag?.moved;if(drag?.moved)paintWeek();setTimeout(()=>{weekView.dragged=false})});
document.addEventListener('pointercancel',()=>{const drag=weekView.drag;weekView.drag=null;if(drag?.moved)paintWeek()});
$('#weekGrid').addEventListener('click',e=>{
 if(weekView.dragged)return;
 const lesson=weekView.lessons?.get(e.target.closest('.week-lesson')?.dataset.lesson),cell=weekCellFrom(e.target);
 if(lesson)tapWeekLesson(lesson);else if(cell)tapWeekCell(cell);
});
$('#weekAdd').onclick=openWeekAdd;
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
$('#weekEarlier').onclick=()=>{weekView.from=Math.max(0,weekView.shown[0]-120);drawWeek();fitWeek()};$('#weekLater').onclick=()=>{weekView.to=Math.min(1410,weekView.shown[1]+120);drawWeek();fitWeek()};

// Closing time without looking for it on the calendar: every week or on chosen dates.
const timeOff={open:false,weekly:true,days:new Set()};
const weekdayNames='월화수목금토일';
function showTimeOff(open){$('#timeOffPanel').hidden=!open;$('#timeOffToggle').setAttribute('aria-expanded',String(open))}
$('#timeOffToggle').onclick=()=>showTimeOff($('#timeOffPanel').hidden);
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
