import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const source=name=>readFileSync(new URL('../frontend/js/'+name+'.js',import.meta.url),'utf8');
const checkout=source('booking-and-account'),workspace=source('workspace-and-students');
const helpers=checkout.split('\n').filter(line=>/^(const (dateKey|expiryMillis|projectedPassExpiry|activePass)=|function (available|cancellationFraction|canCancel|canChange|canChangeSameDay|canChangeTo|canChangeAnyDay|localDebit|localRefund|leftoverShare|bookingUnits|returnedPasses|weeklyDate|itemPrice|regularPassWeeks)\()/.test(line)).join('\n')+
 '\n'+checkout.slice(checkout.indexOf('function lessonOrders('),checkout.indexOf('function lessonCredits('))+
 '\n'+checkout.slice(checkout.indexOf('function trialNeedsPhone('),checkout.indexOf('function defaultCheckoutPaymentMethod('))+
 '\n'+workspace.slice(workspace.indexOf('function isTrialPass('),workspace.indexOf('function blocksTrialPurchase('));
const code=[source('studio-dates'),helpers,source('preview-booking'),'studioSampleBooking'].join('\n;\n');

function session(){
 const ts=Date.now()/1000,owner='preview-student';
 const student={id:owner,name:'Sample',phone_verified:1};
 const studioSchedule={days:{},weekly:Array(7).fill([[720,1140]])};
 const dateAt=n=>new Date((ts+9*3600+n*86400)*1000).toISOString().slice(0,10);
 const order={id:'sample-order',duration:50,quantity:4,remaining:2,status:'paid',student_id:owner,amount:190000,
  paid_at:ts-604800,expires_at:ts+3024000};
 const completed={id:'old',date:dateAt(-3),duration:50,student_id:owner,start:'15:00',end:'15:50',status:'paid',pass_order:order.id};
 const upcoming={...completed,id:'next',date:dateAt(3)};
 const state={me:{student},owner,ts,dateAt,today:dateAt(0),order,upcoming,completed,unavailable(){throw Error('unavailable')}};
 // Use the same slot, credit and expiry helpers as the actual page, with no network or storage.
 const handler=vm.runInNewContext(code,{studioSupport:{policy:JSON.parse(readFileSync(new URL('../frontend/shared/booking-policy.json',import.meta.url)))},student,config:{},studioSchedule,bundleExpiryWeeks:{1:2,4:6,8:10},
  bundlePrices:{50:{4:190000},25:{4:100000}},trialPrice:24000,singlePrices:{25:{2:60000},50:{1:50000,5:238000}},onePassSales:[[50,50000]]})(state);
 function api(path,data){
  const [key,query]=path.split('?');
  return structuredClone(handler(key,new URLSearchParams(query),data,!!data));
 }
 return {api,dateAt,student};
}

test('Booking and calendar share one schedule, with atomic repeat debits, changes and cancellation',()=>{
 const {api,dateAt}=session(),balance=()=>api('student/passes').orders[0].remaining;
 const date=dateAt(4),payload={duration:50,date,start:'14:00',lesson_mode:'online'};
 const slots=()=>api('slots?duration=50&date='+date).slots;
 assert.ok(slots().includes('14:00'));
 assert.ok(!slots().includes('13:00'));
 assert.throws(()=>api('book',{...payload,repeat_count:3}),/수강권/);
 assert.equal(balance(),2);assert.equal(api('student/history').records.length,2);
 assert.equal(api('book',{...payload,repeat_count:2}).count,2);
 assert.equal(balance(),0);assert.ok(!slots().includes('14:00'));
 assert.throws(()=>api('book',payload),/이용할 수 없는/);
 const {id}=api('student/history').records.find(r=>r.date===date);
 assert.ok(api('slots?duration=50&date='+date+'&reschedule='+id).slots.includes('14:00'));
 api('student/change',{id,action:'reschedule',date,start:'16:00',lesson_mode:'online'});
 assert.equal(balance(),0);assert.ok(slots().includes('14:00'));assert.ok(!slots().includes('16:00'));
 const {quote}=api('student/change',{id,action:'quote'});
 assert.equal(quote.pass_returned,1);
 assert.equal(api('student/change',{id,action:'cancel',quote}).pass_returned,1);
 assert.equal(api('student/history').events[0].pass_returned,1);
 assert.equal(balance(),1);assert.ok(slots().includes('16:00'));
 assert.throws(()=>api('student/change',{id,action:'cancel'}));
 assert.deepEqual(api('student/history').events.slice(0,2).map(e=>e.action),['cancelled','rescheduled']);
 assert.equal(session().api('student/passes').orders[0].remaining,2);
});

test('A single 50-minute pass is priced and dated as a regular pass, never as the trial',()=>{
 const {api}=session(),buy=extra=>api('passes/purchase',{method:'card',duration:50,accept:true,...extra});
 const paid=order=>api('sample/settle-order',{id:order.id}).order;
 const single=paid(buy({quantity:1,single:true})),trial=paid(buy({quantity:1}));
 assert.deepEqual([single.amount,single.validity_weeks],[50000,6]);
 assert.deepEqual([trial.amount,trial.validity_weeks],[24000,2]);
 assert.equal(buy({quantity:5,single:true}).amount,238000);
 assert.throws(()=>buy({quantity:5}));
 assert.throws(()=>buy({quantity:11,single:true}));
});

test('A combined sample order has one total and becomes one pass per length once paid',()=>{
 const {api}=session();
 const order=api('passes/purchase',{method:'card',accept:true,items:[{duration:25,quantity:2},{duration:50,quantity:1}]});
 assert.equal(order.amount,110000);assert.equal(order.items.length,2);
 api('sample/settle-order',{id:order.id});
 const paid=api('student/passes').orders.filter(o=>String(o.id).startsWith(order.id));
 assert.deepEqual(paid.map(o=>[o.duration,o.quantity,o.remaining,o.amount,o.status]),[[25,2,2,60000,'paid'],[50,1,1,50000,'paid']]);
 assert.throws(()=>api('passes/purchase',{method:'card',accept:true,items:[{duration:25,quantity:2},{duration:25,quantity:2}]}));
});

test('Card and bank samples only credit passes after explicit settlement, with refunds and no retained identifiers',()=>{
 const {api}=session();
 const buy=method=>api('passes/purchase',{method,duration:25,quantity:4,accept:true,
  cash_receipt_type:'personal',cash_receipt_identifier:'secret',invoice_phone:'secret',depositor:'Alex'});
 assert.throws(()=>buy('toss'));
 for(const method of ['card','bank']){
  const order=buy(method),id=order.id;
  assert.equal(order.remaining,0);assert.equal(order.status,method+'_pending');
  assert.ok(!JSON.stringify(order).includes('secret'));
  if(method==='bank'){
   api('student/bank-order/depositor',{id,depositor:'Kim'});
   assert.equal(api('student/bank-order/status?id='+id).order.bank_depositor,'Kim');
  }
  const paid=api('sample/settle-order',{id}).order;
  assert.equal(paid.status,'paid');assert.equal(paid.remaining,4);
  if(method==='bank')assert.equal(paid.cash_receipt.status,'ISSUED');
  assert.throws(()=>api('sample/settle-order',{id}));
  api('student/order-request',{id,kind:'refund'});
  const refund=api('sample/settle-order',{id}).order;
  assert.equal(refund.status,'refunded');assert.equal(refund.remaining,0);assert.equal(refund.refunded_amount,100000);
 }
 const {id}=buy('card');
 api('student/order-request',{id,kind:'cancel'});
 assert.equal(api('sample/settle-order',{id}).order.status,'card_cancelled');
 const bank=buy('bank');
 api('student/bank-order/delete',{id:bank.id});
 assert.throws(()=>api('sample/settle-order',{id:bank.id}));
});

test('Sample slot alerts, certificates and calendar subscriptions stay within this frame',()=>{
 const {api,dateAt,student}=session();
 api('student/notification-preferences',{scope:'slot',watch_date:dateAt(2),slot_notice_web:true,id:'replacement'});
 assert.equal(student.id,'preview-student');assert.equal(student.watch_date,dateAt(2));
 assert.equal(api('student/notification-preferences',{scope:'other'}),undefined);
 assert.equal(api('student/profile'),undefined);
 const before=api('student/calendar-subscription',{action:'get'}).url;
 assert.match(before,/^https:\/\/calendar\.example\.invalid\//);
 api('student/calendar-subscription',{action:'revoke'});
 assert.notEqual(api('student/calendar-subscription',{action:'get'}).url,before);
 const {start,end}=api('student/certificates').orders[0];
 const certificate=api('student/certificates?start='+start+'&end='+end+'&attendance=1&subject=business');
 assert.match(certificate.subject_detail,/비즈니스 영어/);
 assert.equal(certificate.attended,1);assert.equal(certificate.minutes,50);
 assert.match(certificate.issuer[0].value,/증빙 불가/);
});

test('A returned half of a 50-minute pass books one 25-minute lesson',()=>{
 const {api,dateAt}=session(),balance=()=>api('student/passes').orders[0].remaining;
 const book=(duration,start)=>api('book',{duration,date:dateAt(1),start,lesson_mode:'online'});
 const cancel=start=>api('student/change',{id:api('student/history').records.find(r=>r.date===dateAt(1)&&r.start===start&&r.status==='paid').id,action:'cancel'}).pass_returned;
 assert.throws(()=>book(25,'14:00'),/수강권/);
 book(50,'14:00');
 assert.equal(cancel('14:00'),0.5);
 assert.equal(balance(),1.5);
 book(25,'15:00');
 assert.equal(balance(),1);
 assert.throws(()=>book(25,'16:00'),/수강권/);
 assert.equal(cancel('15:00'),0);
 assert.equal(balance(),1);
});
