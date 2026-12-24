let teacherCalendarEpoch=0,teacherCalendarBusy=false;
$('#teacherLogout').addEventListener('click',()=>{
 teacherCalendarEpoch++;teacherCalendarBusy=false;
 unwrittenOwner='';unwrittenNotes=[];$('#teacherUnwrittenList').replaceChildren();$('#blockTimes').replaceChildren();
});
async function refresh(){
 if(!admin||student)return;
 const epoch=++teacherCalendarEpoch,showSummary=currentStudioView==='teacher',el=$('#records');
 let rows;
 teacherCalendarBusy=true;
 try{
  if(currentStudioView==='accountingPage')await loadAccounting();
  if(epoch!==teacherCalendarEpoch||!admin||student)return;
  rows=await loadTeacherBookings(showSummary);
 }finally{if(epoch===teacherCalendarEpoch)teacherCalendarBusy=false}
 if(epoch!==teacherCalendarEpoch||!admin||student)return;
 adminCalendarRows=rows;blockForm.elements.date.value||=today();paintBlockTimes();drawAdminCalendar();paintCalendarUpcoming(rows);
 if(showSummary&&currentStudioView==='teacher')paintTeacherToday(rows);
 el.replaceChildren();rows=rows.filter(r=>r.status==='blocked'?!lessonHasEnded(r):isUpcomingLesson(r));if(!rows.length){el.textContent='No upcoming bookings or blocked times.';return}rows.sort(compareLessonStart).forEach(r=>{let row=document.createElement('div');row.className='admin-row';let left=document.createElement('div'),name=document.createElement('b'),desc=document.createElement('div'),meta=document.createElement('div');name.textContent=r.status==='blocked'?'Blocked · '+blockSourceLabel(r)+(r.reason?' · '+r.reason:''):teacherBookingName(r);desc.className='tiny';desc.textContent=`${r.date} · ${r.start}–${r.end}`;meta.className='tiny';meta.textContent=[r.email,r.phone,r.amount?fmt(r.amount):''].filter(Boolean).join(' · ');left.append(name,desc,meta);let status=document.createElement('span');status.className='pill';status.textContent=r.status;row.append(left,status);if(r.status!=='blocked'){left.append(make('p','tiny',lessonModeLabel(r)));if(r.lesson_mode==='online'&&adminCanChange(r))left.append(onlineMeetingAdmin(r));}if(['blocked','demo','pending','failed'].includes(r.status)||(r.pass_order&&r.status==='paid')){row.append(button(r.status==='blocked'?'Unblock':'Remove','danger',async()=>{if(!confirm('Remove this entry?'))return;try{if(local){let rows=load(),x=rows.find(x=>x.id===r.id);if(x?.pass_order&&isConfirmedLesson(x)){let orders=allOrders();localRefund(orders,x,1);x.status='cancelled';saveOrders(orders);save(rows)}else save(rows.filter(x=>x.id!==r.id))}else await api('admin/remove',{id:r.id});await refresh()}catch(e){$('#adminError').textContent=e.message}}))}el.append(row)})}

// One form for closing and reopening time. From–To is the only selection state;
// the time buttons fill it, and every status comes from the same booking rows
// that decide student availability.
const blockForm=$('#blockForm');
function blockSourceLabel(row){return row.block_source==='weekly'?'매주 반복 차단':row.block_source==='fixed'?'고정 일정':'수동 차단'}
function blockDayTimes(date){
 const rows=adminCalendarRows.filter(r=>r.date===date&&occupiesCalendarSlot(r)),blocks=rows.filter(r=>r.status==='blocked');
 const [open,close]=hours(date),from=Math.min(open,...blocks.map(r=>Math.floor(mins(r.start)/30)*30)),to=Math.max(close,...blocks.map(r=>mins(r.end)));
 const out=[];
 for(let t=from;t<to;t+=30){
  const at=rows.filter(r=>mins(r.start)<t+30&&mins(r.end)>t),lesson=at.find(r=>r.status!=='blocked'),row=lesson||at[0];
  const state=seoulLessonMillis(date,hm(t))+1800000<=Date.now()?'past':lesson?'booked':row?'blocked':'open';
  const label=lesson?(isConfirmedLesson(lesson)?teacherBookingName(lesson):'결제 확인 중'):row?blockSourceLabel(row):t<open||t>=close?'운영 시간 외':state==='past'?'지난 시간':seoulLessonMillis(date,hm(t))<Date.now()+5*3600000?'예약 마감':'예약 가능';
  out.push({t,state,label,row});
 }
 return out;
}
function blockSelection(){
 const {date,start,end}=blockForm.elements;
 return date.value&&start.value&&end.value&&start.value<end.value?{date:date.value,start:start.value,end:end.value}:null;
}
function setBlockRange(from,to){
 blockForm.elements.start.value=from===null?'':hm(from);blockForm.elements.end.value=to===null?'':hm(Math.min(to,1439));paintBlockTimes();
}
function pickBlockTime(cell,times){
 const picked=blockSelection(),from=picked?mins(picked.start):0,to=picked?mins(picked.end):0,t=cell.t;
 if(picked&&t>=from&&t<to)return to-from>30?setBlockRange(t,t+30):setBlockRange(null,null);
 const low=Math.min(from,t),high=Math.max(to,t+30);
 // A second tap extends the range only across times in the same state.
 if(picked&&times.filter(x=>x.t+30>low&&x.t<high).every(x=>x.state===cell.state))return setBlockRange(low,high);
 // The first tap on a blocked time selects its whole block. Tap again for 30 minutes.
 return cell.state==='blocked'?setBlockRange(mins(cell.row.start),mins(cell.row.end)):setBlockRange(t,t+30);
}
function paintBlockTimes(){
 const host=$('#blockTimes'),date=blockForm.elements.date.value,picked=blockSelection();
 const times=date?blockDayTimes(date):[];
 host.replaceChildren(...times.map(x=>{
  const on=!!picked&&mins(picked.start)<x.t+30&&mins(picked.end)>x.t;
  const b=button('','slot block-time '+x.state+(on?' active':''),()=>{
   pickBlockTime(x,times);[...host.children].find(el=>el.dataset.time===hm(x.t))?.focus({preventScroll:true});
  });
  b.type='button';b.dataset.time=hm(x.t);b.disabled=x.state==='past'||x.state==='booked';b.setAttribute('aria-pressed',String(on));
  const reason=x.state==='blocked'&&x.row.reason?' · '+x.row.reason:'';b.title=x.label+reason;
  b.append(make('b','',hm(x.t)),make('span','',x.label+reason));return b;
 }));
 const hit=picked?adminCalendarRows.filter(r=>r.date===picked.date&&occupiesCalendarSlot(r)&&r.start<picked.end&&r.end>picked.start):[];
 const blocks=hit.filter(r=>r.status==='blocked'),series=blocks.find(r=>r.block_series)?.block_series||'';
 $('#blockSave').disabled=!picked||!!hit.length;$('#blockRelease').disabled=!blocks.length;
 const all=$('#blockReleaseSeries');all.hidden=all.disabled=!series;all.dataset.series=series;
}
function selectBlockEntry(row){
 blockForm.elements.date.value=row.date;setBlockRange(mins(row.start),mins(row.end));blockForm.scrollIntoView({block:'center'});
}
async function saveBlockChange(path,data){
 const status=$('#adminError');status.textContent='';
 for(const b of blockForm.querySelectorAll('.block-actions button'))b.disabled=true;
 try{await api(path,data);blockForm.elements.reason.value='';blockForm.elements.weeks.value='1';blockForm.elements.start.value=blockForm.elements.end.value=''}
 catch(e){status.textContent=e.message}
 // Reload after a refusal too: another change may have made this view outdated.
 try{await refresh()}catch(e){status.textContent=e.message}
 paintBlockTimes();
}
blockForm.onsubmit=e=>{e.preventDefault();if($('#blockSave').disabled)return;const {reason,weeks}=blockForm.elements;return saveBlockChange('admin/block',{...blockSelection(),reason:reason.value,weeks:Number(weeks.value)})};
$('#blockRelease').onclick=()=>saveBlockChange('admin/unblock',blockSelection());
$('#blockReleaseSeries').onclick=e=>{if(confirm('Unblock every remaining week?'))return saveBlockChange('admin/unblock',{series:e.currentTarget.dataset.series})};
for(const name of ['date','start','end'])blockForm.elements[name].addEventListener('input',paintBlockTimes);
