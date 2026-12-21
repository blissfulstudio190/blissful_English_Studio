let teacherCalendarEpoch=0,teacherCalendarBusy=false;
$('#teacherLogout').addEventListener('click',()=>{
 teacherCalendarEpoch++;teacherCalendarBusy=false;
 unwrittenOwner='';unwrittenNotes=[];$('#teacherUnwrittenList').replaceChildren();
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
 adminCalendarRows=rows;drawAdminCalendar();paintCalendarUpcoming(rows);
 if(showSummary&&currentStudioView==='teacher')paintTeacherToday(rows);
 el.replaceChildren();rows=rows.filter(r=>r.status==='blocked'?!lessonHasEnded(r):isUpcomingLesson(r));if(!rows.length){el.textContent='No upcoming bookings or blocked times.';return}rows.sort(compareLessonStart).forEach(r=>{let row=document.createElement('div');row.className='admin-row';let left=document.createElement('div'),name=document.createElement('b'),desc=document.createElement('div'),meta=document.createElement('div');name.textContent=r.status==='blocked'?'Blocked · '+(r.reason||'Unavailable'):teacherBookingName(r);desc.className='tiny';desc.textContent=`${r.date} · ${r.start}–${r.end}`;meta.className='tiny';meta.textContent=[r.email,r.phone,r.amount?fmt(r.amount):''].filter(Boolean).join(' · ');left.append(name,desc,meta);let status=document.createElement('span');status.className='pill';status.textContent=r.status;row.append(left,status);if(r.status!=='blocked'){left.append(make('p','tiny',lessonModeLabel(r)));if(r.lesson_mode==='online'&&adminCanChange(r))left.append(onlineMeetingAdmin(r));}if(['blocked','demo','pending','failed'].includes(r.status)||(r.pass_order&&r.status==='paid')){row.append(button(r.status==='blocked'?'Unblock':'Remove','danger',async()=>{if(!confirm('Remove this entry?'))return;try{if(local){let rows=load(),x=rows.find(x=>x.id===r.id);if(x?.pass_order&&isConfirmedLesson(x)){let orders=allOrders();localRefund(orders,x,1);x.status='cancelled';saveOrders(orders);save(rows)}else save(rows.filter(x=>x.id!==r.id))}else await api('admin/remove',{id:r.id});await refresh()}catch(e){$('#adminError').textContent=e.message}}))}el.append(row)})}
$('#blockForm').onsubmit=async e=>{e.preventDefault();let r=Object.fromEntries(new FormData(e.target));$('#adminError').textContent='';try{if(r.start>=r.end)throw Error('End time must follow start time.');if(local){if(load().some(x=>occupiesCalendarSlot(x)&&x.date===r.date&&x.start<r.end&&x.end>r.start))throw Error('This overlaps an existing entry.');save([...load(),{...r,id:(globalThis.crypto?.randomUUID?.()||('demo-'+Date.now()+'-'+Math.random().toString(36).slice(2))),status:'blocked'}])}else await api('admin/block',r);await refresh();e.target.reset()}catch(err){$('#adminError').textContent=err.message}};

