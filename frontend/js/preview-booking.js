// Loaded only inside the sandbox. The shared booking helpers run after the page
// has initialized, against this frame's schedule and synthetic records.
function studioSampleBooking(state){
 const {me,owner,today,dateAt,ts,order,completed,upcoming,unavailable}=state;
 const orders=[order],records=[upcoming,completed],events=[];
 let sequence=2,subscription=1;
 const now=()=>Date.now()/1000;
 function log(action,row,old,created=now()){
  events.unshift({action,actor:'student',created,booking_id:row.id,duration:row.duration,
   old_date:old?.date,old_start:old?.start,old_end:old?.end,
   new_date:row.date,new_start:row.start,new_end:row.end});
 }
 log('booked',completed,null,ts-604800);
 log('booked',upcoming,null,ts-86400);
 function slots(date,duration,editing){
  // Leave an occupied time for trying a vacancy alert without another student.
  const rows=records.filter(r=>r.id!==editing);
  const [open,close]=openRanges(date)[0]||[0,0];
  if(close-open>=210){
   const hold=open+60;
   rows.push({date,start:hm(hold),end:hm(hold+50),status:'blocked'});
  }
  return available(date,duration,rows);
 }
 function lesson(data,date,duration,editing){
  const {start,lesson_mode,lesson_location}=data;
  if(!slots(date,duration,editing).includes(start))throw Error('이미 예약되었거나 이용할 수 없는 시간입니다.');
  return {date,start,end:hm(mins(start)+duration),duration,lesson_mode,meeting_url:'',
   lesson_location:lesson_mode==='online'?'online':locationForDate(date,lesson_location)};
 }
 function book(data){
  const duration=Number(data.duration),count=Number(data.repeat_count||1);
  if(![25,50,100].includes(duration)||!Number.isInteger(count)||count<1||count>13)return unavailable();
  // Stage the whole series so a collision or exhausted pass leaves no partial booking.
  const balances=orders.map(r=>({...r})),pending=[];
  for(let i=0;i<count;i++){
   const date=weeklyDate(data.date,i),row=lesson(data,date,duration);
   const alloc=localDebit(balances,owner,duration,seoulLessonMillis(date,row.end),count===1?data.pass_order:'');
   pending.push({...row,student_id:owner,status:'paid',focus:data.focus,amount:0,pass_order:alloc[0][0],pass_allocations:alloc});
  }
  balances.forEach((r,i)=>Object.assign(orders[i],r));
  for(const row of pending){
   row.id='sample-lesson-'+(++sequence);records.unshift(row);log('booked',row);
  }
  state.notify?.({target:'booking',title:'예약 완료',detail:data.date+' '+data.start+' · '+count+'회'});
  return {status:'paid',count,trial_count:0};
 }
 function change(data){
  const row=records.find(r=>r.id===data.id);
  if(!row||!canCancel(row))return unavailable();
  const old={...row};
  if(data.action==='quote'||data.action==='cancel'){
   const quote={id:row.id,date:row.date,start:row.start,duration:row.duration,pass_returned:returnedPasses(row,cancellationFraction(row))};
   if(data.action==='quote')return {ok:true,quote};
   if(data.quote&&Object.keys(quote).some(key=>quote[key]!==data.quote[key]))return unavailable();
   const fraction=cancellationFraction(row);
   const returned=fraction?localRefund(orders,row,fraction):0;
   row.status='cancelled';log('cancelled',row,old);events[0].pass_returned=returned;
   return {ok:true,pass_returned:returned};
  }
  if(data.action!=='reschedule'||!canChangeTo(row,data.date))return unavailable();
  const update=lesson(data,data.date,row.duration,row.id);
  if((row.pass_allocations||[[row.pass_order]]).some(([id])=>expiryMillis(orders.find(o=>o.id===id))<seoulLessonMillis(update.date,update.end)))
   throw Error('수강권 유효기간 내의 날짜를 선택해 주세요.');
  Object.assign(row,update,{late_change:!canChange(row)});log('rescheduled',row,old);
  return {ok:true};
 }
 function purchase(data){
  const parts=data.items?.map(i=>({n:i.duration,q:i.quantity})),method=data.method;
  const n=Number(parts?parts[0].n:data.duration),q=Number(parts?parts[0].q:data.quantity);
  const item=parts?{items:parts}:{n,q,...(data.single===true?{single:true}:{})};
  if(!['bank','card'].includes(method)||!data.accept||!validCheckoutSelection(item))return unavailable();
  if(method==='bank'&&orders.some(o=>o.status==='bank_pending'))throw Error('입금 확인 대기 중인 주문이 있습니다.');
  const id=++sequence,bank=method==='bank';
  const row={id:method+'_sample_'+id,display_number:'SAMPLE-'+id,student_id:owner,duration:n,quantity:q,remaining:0,
   amount:itemPrice(item),status:method+'_pending',payment_method:method,payment_detail:bank?'Bank transfer':'Card',created:now(),
   ...(parts?{items:parts.map(i=>({duration:i.n,quantity:i.q,amount:singlePrices[i.n][i.q]}))}:{})};
  // Never store invoice or cash receipt identifiers in the sample.
  if(bank){
   Object.assign(row,{bank_auto:1,bank_depositor:data.depositor});
   if(data.cash_receipt_type&&data.cash_receipt_type!=='none')row.cash_receipt={status:'waiting_payment',type:data.cash_receipt_type};
  }else Object.assign(row,{invoice_auto:true,watch_payment:true,can_request_card_cancel:true,invoice_phone_last4:'0000'});
  orders.unshift(row);
  return row;
 }
 function settle(row){
  if(row.status==='paid'&&row.request_state==='pending'&&row.request_kind==='refund'){
   if(records.some(r=>isUpcomingLesson(r)&&(r.pass_allocations||[[r.pass_order]]).some(([id])=>id===row.id)))
    throw Error('예정된 수업을 먼저 취소해 주세요.');
   Object.assign(row,{status:'refunded',request_state:'approved',refunded_amount:Math.round(row.amount*row.remaining/row.quantity),remaining:0});
   if(row.cash_receipt)row.cash_receipt.cancel_status='CANCELED';
  }else if(['card_pending','bank_pending'].includes(row.status)){
   if(row.bank_cancel_requested_at||row.request_state==='pending'){
    row.status=row.payment_method==='bank'?'bank_rejected':'card_cancelled';row.request_state='approved';
   }else{
    const paid=now(),items=row.items||[row];delete row.items;
    const parts=items.map((part,at)=>at?{...row,id:row.id+'_'+(at+1),display_number:row.display_number+'-'+(at+1)}:row);
    for(const [at,pass] of parts.entries()){
     const {duration,quantity,amount}=items[at];Object.assign(pass,{duration,quantity,amount});
     const trial=isTrialPass(pass),weeks=trial?bundleExpiryWeeks[1]:regularPassWeeks(quantity),anchor=paid+(trial?0:604800);
     Object.assign(pass,{status:'paid',remaining:quantity,payment_live:1,paid_at:paid,validity_weeks:weeks,
      validity_start_at:anchor,expires_at:anchor+weeks*604800,watch_payment:false});
    }
    orders.splice(orders.indexOf(row)+1,0,...parts.slice(1));
    if(row.cash_receipt)row.cash_receipt.status='ISSUED';
   }
  }else return unavailable();
  return {order:row};
 }
 function certificates(q){
  const start=q.get('start'),end=q.get('end');
  if(!start||!end)return {today,orders:orders.filter(o=>o.status==='paid').map(o=>({
   id:o.id,duration:o.duration,quantity:o.quantity,start:seoulDayKey(o.paid_at*1000),end:seoulDayKey(o.expires_at*1000)}))};
  const lessons=records.filter(r=>r.date>=start&&r.date<=end&&isCompletedLesson(r)),attended=lessons.length;
  const details={conversation:'일상 영어회화 (English Conversation)',business:'비즈니스 영어 (Business English)',
   exam:'공인 영어시험 대비 (English Proficiency Test Preparation)',other:q.get('subject_detail')};
  return {period:true,name:me.student.name,course:'영어 (English)',subject_detail:details[q.get('subject')]||'',start,end,issued:today,
   include_attendance:q.get('attendance')==='1',attended,absent:0,scheduled:attended,minutes:lessons.reduce((sum,r)=>sum+r.duration,0),
   rate:attended?100:null,issuer:[{label:'상호명',value:'샘플 · 증빙 불가'}]};
 }
 return (key,q,data)=>{
  switch(key){
   case 'student/passes':return {orders,manual_receipts:[],manual_transactions:[],bank_test_allowed:false};
   case 'student/history':return {records,events};
   case 'slots':{
    let date=q.get('date')||today;
    const duration=Number(q.get('duration')||50),editing=q.get('reschedule');
    const last=q.get('first_available')==='1'?dateAt(90):date;
    for(let i=0;i<=90&&date<=last;i++){
     const times=slots(date,duration,editing);
     if(times.length||date===last)return {date,slots:times};
     const next=new Date(date+'T12:00:00Z');next.setUTCDate(next.getUTCDate()+1);
     if(next.toISOString().slice(0,7)!==date.slice(0,7))break;
     date=next.toISOString().slice(0,10);
    }
    return {date,slots:[]};
   }
   case 'book':return book(data);
   case 'student/change':return change(data);
   case 'student/notification-preferences':{
    if(data?.scope!=='slot')return;
    const preferences={};
    for(const key of ['slot_notice_email','slot_notice_push','slot_notice_web','watch_date','watch_start','watch_duration'])preferences[key]=data[key];
    Object.assign(me.student,preferences);return {preferences};
   }
   case 'student/calendar-subscription':{
    if(data?.action==='revoke'){subscription++;return {ok:true};}
    if(data?.action==='rotate')subscription++;
    const path='/sample/'+subscription+'.ics';
    return {path,url:'https://calendar.example.invalid'+path};
   }
   case 'student/certificates':return certificates(q);
   case 'student/accept-policies':me.student.policy_version=data.version;return {student:me.student};
   case 'passes/purchase':return purchase(data);
  }
  const row=orders.find(o=>o.id===(data?.id||q.get('id')));
  if(!row)return;
  switch(key){
   case 'student/bank-order/status':return {order:row};
   case 'student/bank-order/depositor':
    if(row.status!=='bank_pending'||!data.depositor)return unavailable();
    row.bank_depositor=data.depositor;return {depositor:row.bank_depositor};
   case 'student/bank-order/delete':
    if(row.status!=='bank_pending')return unavailable();
    row.status='bank_rejected';return {ok:true};
   case 'student/bank-order/cancel-request':
    if(row.status!=='bank_pending'||!data.not_transferred)return unavailable();
    row.bank_cancel_requested_at=now();return {ok:true};
   case 'student/card-order/delete':
    if(row.status!=='card_pending')return unavailable();
    row.status='card_cancelled';return {ok:true};
   case 'student/order-request':
    if(!((data.kind==='cancel'&&row.status==='card_pending')||(data.kind==='refund'&&row.status==='paid')))return unavailable();
    row.request_kind=data.kind;row.request_state='pending';return {ok:true};
   case 'sample/settle-order':return settle(row);
  }
 };
}

// No payment SDK, bank details, invoice links or external receipt pages in the sample.
function appendSampleSettlement(container,order){
 const request=pendingOrderRequest(order)||(order.bank_cancel_requested_at?'cancel':'');
 const label=request==='cancel'?'모의 취소 완료':request==='refund'?'모의 환불 완료':
  order.payment_method==='bank'?'모의 입금 완료':'모의 결제 완료';
 const control=button(label,request?'secondary':'primary',async()=>{
  control.disabled=true;
  try{
   await window.studioPreviewRequest('sample/settle-order',{id:order.id});
   await loadPasses();
   centerNotice(label+' · '+orderSummaryText(order));
  }catch(e){control.disabled=false;studioProblem(e.message);}
 });
 container.append(control);
}
function showSamplePayment(card,order){
 const bank=order.payment_method==='bank';
 card.append(make('p','sub',bank?'샘플 주문입니다. 실제 송금 없이 입금 과정을 체험하세요.':'샘플 청구서입니다. 문자 발송이나 실제 결제 없이 체험하세요.'));
 if(bank&&!order.bank_cancel_requested_at){
  const edit=make('div','receipt-line bank-depositor-edit');
  edit.append(make('span','','입금자명'),make('b','',order.bank_depositor),button('입금자명 수정','secondary bank-depositor-action',()=>editBankDepositor(order)));
  card.append(edit);
 }
 appendSampleSettlement(card,order);
}
