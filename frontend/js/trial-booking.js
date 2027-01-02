let trialIntent=false;try{trialIntent=sessionStorage.getItem('blissful-trial-intent')==='1'}catch{}
function setTrialIntent(v){trialIntent=v;try{if(v)sessionStorage.setItem('blissful-trial-intent','1');else sessionStorage.removeItem('blissful-trial-intent')}catch{}$('#trialIntentHint').classList.toggle('hidden',!v||!!student)}
function isTrialPass(order){
 return Number(order.quantity)===1&&Number(order.duration)===50&&Number(order.amount)>1&&!isOnePassSale(order);
}
// One pass bought on its own is a regular purchase, told from a trial by its price.
function isOnePassSale(order){
 return Number(order.quantity)===1&&onePassSales.some(([n,won])=>n===Number(order.duration)&&won===Number(order.amount));
}
function isRegularPass(order){
 return Number(order.amount)>1&&(Number(order.quantity)>1||isOnePassSale(order));
}
// The checkout selection that an existing order came from.
function orderItem(order){
 if(order.items)return {items:order.items.map(i=>({n:i.duration,q:i.quantity}))};
 const n=Number(order.duration),q=Number(order.quantity),item={n,q};
 if(Number(order.amount)===1)item.bankTest=true;
 else if(!isTrialPass(order)&&![4,8].includes(q))item.single=true;
 return item;
}
function isTrialItem(item){return !item.items&&item.q===1&&!item.single}
// One selection holds one pass size, or items for several lengths paid together.
function itemParts(item){return item.items?item.items.map(i=>({...i,single:true})).sort((a,b)=>a.n-b.n):[item]}
function sameItem(a,b){const key=item=>JSON.stringify(itemParts(item).map(i=>[i.n,i.q]));return key(a)===key(b)}
function blocksTrialPurchase(order){
 return (isTrialPass(order)||isRegularPass(order))&&
  ['paid','demo','processing','review','refund_pending','refunded'].includes(order.status);
}
function trialPurchaseError(orders=studentPassOrders(),trialMessage='체험 수업은 휴대폰 번호당 1회만 구매할 수 있습니다.'){
 let trial=false;
 for(const order of orders){
  if(order.status!=='bank_pending'&&!blocksTrialPurchase(order))continue;
  if(isRegularPass(order))return '체험 수강권은 처음 수강할 때만 이용할 수 있습니다.';
  if(isTrialPass(order))trial=true;
 }
 return trial?trialMessage:'';
}
function hasBookableTrial(){
 return studentPassOrders().some(o=>isTrialPass(o)&&o.status===(local?'demo':'paid')&&Number(o.remaining)>=1&&
  expiryMillis(o)>=Date.now()+5*3600000+50*60000);
}
function syncTrialAvailability(){
 const used=!!trialPurchaseError(),guest=!!student?.guest_trial,eligible=hasBookableTrial();
 trialOffered=!!student&&!used;
 if(!trialOffered)trialChosen=false;
 else if(guest)chooseTrial();
 $('#passPurchaseCard').classList.toggle('hidden',guest&&used);
 $('#homeTrial').classList.toggle('hidden',!eligible);$('#homeTrial').disabled=!eligible;$('#trialBuy').classList.add('hidden');
 syncMemberPhone();
 if(guest){$('#bookNav').classList.toggle('hidden',!eligible);$('#bookNav').hidden=!eligible;}
}
async function openTrial(){if(admin)return;if(!student){$('#guestTrialOpen').click();return}window.blissfulAnalytics?.send('trial_interest');await openPassManager();if(!trialPurchaseError()){chooseTrial();renderPassRows()}}
// Recovery uses the same phone verification as a purchase but never starts checkout.
const guestForm=$('#guestTrialForm');
let guestLookup='';
function setGuestTrialMode(lookup){
 guestLookup=lookup;
 const recover=!!lookup,booking=lookup==='booking';
 const fields=guestForm.elements,verify=recover||config.guestTrialPhoneVerificationRequired===true;
 const title=booking?'체험 예약 확인':'비회원 충전 내역 확인';
 $('#guestTrialTitle').textContent=recover?title:'비회원 체험 수업';
 $('#guestTrialIntro').textContent=recover
  ?'신청 시 입력한 휴대폰 번호로 인증해 주세요.'
  :verify?'회원가입 없이 휴대폰 인증 후 신청하세요.':'회원가입 없이 신청하세요.';
 $('#guestTrialPage .guest-trial-offer-summary').hidden=recover;
 for(const key of ['email','focus']){
  const field=fields.namedItem(key);
  field.closest('label').classList.toggle('hidden',recover);
  field.required=key==='email'&&!recover;
  field.disabled=recover;
 }
 $('#guestSmsSend').classList.toggle('hidden',!verify);
 $('#guestTrialCodeField').classList.toggle('hidden',!verify);
 fields.code.required=verify;
 fields.code.disabled=!verify;
 $('#guestTrialHelp').textContent=verify?'휴대폰 인증번호는 5분 동안 유효합니다.':studioSupport.trialHelp;
 $('#guestSmsVerify').textContent=recover?'인증 후 확인하기'
  :verify?'인증 후 신청하기':'신청하기';
 $('#guestHistoryPrompt').textContent=recover?'새로운 체험 수업을 신청하시나요?':'이미 체험 수업을 구매하셨나요?';
 $('#guestTrialPage .guest-trial-history-option').toggleAttribute('data-web-purchase',recover);
 $('#guestHistoryOpen').textContent=recover?'체험 신청':'충전 내역';
 $('#guestSmsStatus').textContent=local?'':recover
  ?(config.guestTrialSmsRecovery?'':studioSupport.contact('문자 인증 조회는'))
  :(config.guestTrialEnabled?'':studioSupport.contact('체험 수업 신청은'));
}
function openGuestTrial(lookup=''){
 if(student||admin)return;
 if(!lookup&&!publicPage)window.blissfulAnalytics?.send('trial_interest');
 view('guestTrialPage',false,{lookup});
}
for(const id of ['guestTrialOpen','aboutTrialStart']){
 $('#'+id).onclick=()=>openGuestTrial();
}
$('#guestRecover').onclick=()=>openGuestTrial('booking');
$('#guestHistoryOpen').onclick=()=>openGuestTrial(guestLookup?'':'passes');
$('#guestTrialBack').onclick=()=>view('account');
function guestFields(){
 const f=guestForm.elements;
 const fields={name:f.name.value.trim(),phone:f.phone.value.trim(),code:f.code.value.trim(),
  consent:f.consent.checked,policy_version:config.policyVersion};
 if(!guestLookup){
  fields.email=f.email.value.trim();
  fields.focus=f.namedItem('focus').value.trim();
 }
 return fields;
}
$('#guestSmsSend').onclick=()=>{
 const status=$('#guestSmsStatus');
 if(!guestLookup&&!config.guestTrialPhoneVerificationRequired)return;
 if(local||!config.guestTrialSmsRecovery){status.textContent=studioSupport.contact('문자 인증 조회는');return}
 const x=guestFields();
 if(!x.phone||!x.consent){status.textContent='휴대폰 번호를 입력하고 약관에 동의해 주세요.';return}
 return sendSmsWithCountdown('guestSms',x,{focus:guestForm.elements.code});
};
guestForm.onsubmit=async e=>{
 e.preventDefault();
 const b=$('#guestSmsVerify'),status=$('#guestSmsStatus'),lookup=guestLookup;
 const verify=!!lookup||config.guestTrialPhoneVerificationRequired===true;
 if(b.disabled||student||admin)return;
 if(local){status.textContent='미리보기에서는 실제 신청 및 결제를 진행하지 않습니다.';return}
 if(lookup?!config.guestTrialSmsRecovery:!config.guestTrialEnabled){status.textContent=studioSupport.contact();return}
 b.disabled=true;
 $('#guestHistoryOpen').disabled=true;
 try{
  const result=await api(verify?'guest-trial/verify':'guest-trial/start',{...guestFields(),application:!lookup});
  student=result.student;
  smsFinish('guestSms');
  passOrders=[];
  guestForm.reset();
  markSessionSigned(true);
  if(lookup){
   if(lookup==='booking')view('student',true,{bookingPane:'upcoming'});
   else view('passes',true);
   return;
  }
  if(!config.review)window.blissfulAnalytics?.send('generate_lead');
  await loadPasses();
  beginPassCheckout({n:50,q:1});
 }catch(e){status.textContent=e.message}
 finally{b.disabled=false;$('#guestHistoryOpen').disabled=false}
};
$('#trialBuy').onclick=openTrial;$('#homeTrial').onclick=()=>{if(!hasBookableTrial()){syncTrialAvailability();return}resetEdit();duration=50;selected=homeDate;start='';let t=selected.split('-').map(Number);year=t[0];month=t[1]-1;renderDur();renderCal();view('student')};


