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
 adminCalendarRows=rows;applySchedule(schedule);drawWeek();drawAdminCalendar();paintCalendarUpcoming(rows);
 if(showSummary&&currentStudioView==='teacher')paintTeacherToday(rows);
 el.replaceChildren();rows=rows.filter(isUpcomingLesson);if(!rows.length){el.textContent='예정된 예약이 없습니다.';return}rows.sort(compareLessonStart).forEach(r=>{let row=document.createElement('div');row.className='admin-row';let left=document.createElement('div'),name=document.createElement('b'),desc=document.createElement('div'),meta=document.createElement('div');name.textContent=teacherBookingName(r);desc.className='tiny';desc.textContent=`${r.date} · ${r.start}–${r.end}`;meta.className='tiny';meta.textContent=[r.email,r.phone,r.amount?fmt(r.amount):''].filter(Boolean).join(' · ');left.append(name,desc,meta);let status=document.createElement('span');status.className='pill';status.textContent=r.status;row.append(left,status);left.append(make('p','tiny',lessonModeLabel(r)));if(r.lesson_mode==='online'&&adminCanChange(r))left.append(onlineMeetingAdmin(r));if(['demo','pending','failed'].includes(r.status)||(r.pass_order&&r.status==='paid')){row.append(button('Remove','danger',async()=>{if(!confirm('Remove this entry?'))return;try{if(local){let rows=load(),x=rows.find(x=>x.id===r.id);if(x?.pass_order&&isConfirmedLesson(x)){let orders=allOrders();localRefund(orders,x,1);x.status='cancelled';saveOrders(orders);save(rows)}else save(rows.filter(x=>x.id!==r.id))}else await api('admin/remove',{id:r.id});await refresh()}catch(e){$('#adminError').textContent=e.message}}))}el.append(row)})}

// The week view opens and closes time. Selection is a set of 'date time' keys in one
// state (open or closed), so the save bar always has a single, clear action.
const weekView={start:null,day:null,from:540,to:1320,picked:new Map(),closing:false,lesson:null,ended:new Map(),note:null,drag:null,saving:false,booking:{},people:null};
function weekDate(day,offset){const d=new Date(day+'T00:00:00Z');d.setUTCDate(d.getUTCDate()+offset);return d.toISOString().slice(0,10)}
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
function clearWeekSelection(){weekView.picked.clear();weekView.ended.clear();weekView.lesson=null;weekView.booking={}}
// Past weeks stay reachable as far back as the first lesson, to mark attendance.
function weekFloor(){return adminCalendarRows.reduce((first,r)=>r.student_id&&showsOnTeacherCalendar(r)&&r.date<first?r.date:first,today())}
function showWeek(date){
 const first=today(),floor=weekFloor(),last=weekDate(first,90);
 const day=date<floor?floor:date>last?last:date;
 weekView.start=weekDate(first,7*Math.floor((seoulLessonMillis(day,'12:00')-seoulLessonMillis(first,'12:00'))/604800000));weekView.day=day;
 clearWeekSelection();weekView.note=null;drawWeek();
}
function openWeekAt(date){showWeek(date);$('#weekCard').scrollIntoView({block:'start'})}
function drawWeek(){
 if(!admin)return;
 weekView.start||=today();weekView.day||=weekView.start;
 const dates=weekDates(),rows=new Map(dates.map(d=>[d,adminCalendarRows.filter(r=>r.date===d&&showsOnTeacherCalendar(r))]));
 // Always include opening hours and lessons, even outside the usual span.
 let from=weekView.from,to=weekView.to;
 for(const d of dates){
  for(const [a,b] of openRanges(d)){from=Math.min(from,a);to=Math.max(to,b)}
  for(const r of rows.get(d))if(r.status!=='blocked'){from=Math.min(from,Math.floor(mins(r.start)/30)*30);to=Math.max(to,Math.ceil(mins(r.end)/30)*30)}
 }
 to=Math.min(to,1410);
 $('#weekTitle').textContent=weekLabel(dates[0]).replace(/ \(.*$/,'')+' – '+weekLabel(dates[6]).replace(/ \(.*$/,'');
 $('#weekPrev').disabled=dates[0]<=weekFloor();$('#weekNext').disabled=weekDate(weekView.start,7)>weekDate(today(),90);
 $('#weekEarlier').hidden=from<=0;$('#weekLater').hidden=to>=1410;
 $('#weekStrip').replaceChildren(...dates.map(d=>{
  const b=button(weekLabel(d).match(/\((.)\)/)[1]+' '+Number(d.slice(8)),'secondary',()=>{weekView.day=d;drawWeek()});b.setAttribute('aria-label',weekLabel(d));b.setAttribute('aria-pressed',String(d===weekView.day));markHoliday(b,d);return b;
 }));
 const live=new Map();
 $('#weekGrid').replaceChildren(...dates.map(date=>{
  const column=make('section','week-day'+(date===weekView.day?' current':'')),head=make('div','week-head'),name=make('b','',weekLabel(date));
  column.dataset.date=date;column.setAttribute('aria-label',weekLabel(date));markHoliday(name,date);
  const place=make('select');place.setAttribute('aria-label',weekLabel(date)+' 대면 장소');
  for(const [value,label] of [['','영등포·방배'],['yeongdeungpo','영등포'],['bangbae','방배']]){const o=make('option','',label);o.value=value;place.append(o)}
  place.value=restrictedLocation(date)||'';place.disabled=date<today()||date>weekDate(today(),90);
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
 bar.replaceChildren();
 if(weekView.ended.size)return paintWeekAttendance(bar,[...weekView.ended.values()].sort(compareLessonStart));
 if(weekView.lesson)return paintWeekLesson(bar,weekView.lesson);
 const times=weekPicked();
 if(!times.length){
  const note=weekView.note;if(!note)return;
  const text=make('span','',note.text);text.setAttribute('role',note.error?'alert':'status');bar.append(text);
  if(note.undo)bar.append(button('되돌리기','secondary',()=>undoWeek(note.undo)));
  if(note.lessons?.length){const list=make('div','week-kept');list.append(make('b','','그대로 둔 수업 '+note.lessons.length+'건'));for(const x of note.lessons){const row=adminCalendarRows.find(r=>r.id===x.id);list.append(button(weekLabel(x.date)+' '+x.start+(row?' '+weekLessonName(row):''),'secondary',()=>{showWeek(x.date);if(row){weekView.lesson=row;paintWeek()}}))}bar.append(list)}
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
 const {orders}=weekView.people,begins=seoulLessonMillis(date,start),passless=manualWithoutPass(target,orders);
 return [25,50,100].map(n=>{
  const usable=orders.filter(o=>projectedPassExpiry(o,begins)>=begins+n*60000);
  const count=target.invited_pending||passless?null:manualPassCount(target,n,0,usable);
  const label=n+'분 · '+(target.invited_pending?'임시 예약':passless?'수강권 없이':count+'회')+' · '+hm(mins(start)+n)+'까지';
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
   without_pass:manualWithoutPass(target,people.orders)},teacherStudentName(target,people.students));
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
 actions.append(button('선택 취소','secondary',()=>{clearWeekSelection();paintWeek()}));
 bar.append(actions);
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
 try{await refreshAdminChange()}catch(e){weekView.note={text:weekView.note.text+' · '+e.message,error:true};drawWeek()}
}
function paintWeekLesson(bar,row){
 bar.append(make('strong','',weekLessonName(row)),make('span','',weekLabel(row.date)+' '+row.start+'–'+row.end+' · '+lessonModeLabel(row)));
 const actions=make('div','week-actions');
 if(row.student_id&&isConfirmedLesson(row))actions.append(button('Lesson notes','secondary',()=>openCalendarNote(row)));
 if(adminCanChange(row))actions.append(button('예약 변경','secondary',()=>openAdminChange(row)),button('예약 취소','secondary',async()=>{
  if(!confirm(weekLessonName(row)+' · '+row.date+' '+row.start+(row.pass_order?'\n예약을 취소하고 수강권 1회를 돌려줄까요?':'\n예약을 취소할까요? 자동 환불은 되지 않습니다.')))return;
  try{await applyAdminChange(row,'cancel');weekView.lesson=null;weekView.note={text:'예약을 취소했어요'};await refreshAdminChange()}
  catch(e){weekView.lesson=null;weekView.note={text:e.message,error:true};paintWeek()}
 }));
 actions.append(button('닫기','secondary',()=>{weekView.lesson=null;paintWeek()}));bar.append(actions);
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
async function saveWeek(path,data,text){
 if(weekView.saving)return;weekView.saving=true;
 for(const el of $('#weekBar').querySelectorAll('button'))el.disabled=true;
 try{
  const result=await api(path,data);applySchedule(result.schedule);clearWeekSelection();
  weekView.note={text:text+(result.kept?.length?' · 따로 정한 '+result.kept.length+'일은 그대로예요':''),undo:result.undo,lessons:result.lessons};
 }catch(e){clearWeekSelection();weekView.note={text:e.message,error:true}}
 finally{weekView.saving=false}
 // Reload after a refusal too: another change may have made this view outdated.
 try{await refresh()}catch(e){weekView.note={text:e.message,error:true};drawWeek()}
}
function undoWeek(undo){return saveWeek('admin/availability/undo',{undo},'되돌렸어요')}
$('#weekPrev').onclick=()=>showWeek(weekDate(weekView.start,-7));$('#weekNext').onclick=()=>showWeek(weekDate(weekView.start,7));$('#weekToday').onclick=()=>showWeek(today());
$('#weekEarlier').onclick=()=>{weekView.from=Math.max(0,weekView.from-120);drawWeek()};$('#weekLater').onclick=()=>{weekView.to=Math.min(1410,weekView.to+120);drawWeek()};
