let homeDate=today(),homeDuration=50;
function homeLimit(){let d=new Date(today()+'T12:00:00');d.setDate(d.getDate()+90);return d}
let guestPassTimer;
function centerNotice(message){
 const login=message==='반가워요! 로그인해주세요.';
 const pass=/수강권을 (충전|준비)해 주세요/.test(message);
 const text=login?'로그인 후 이용할 수 있어요.':pass?(isStudioNativeApp()?'예약에 사용할 수 있는 수강권이 없습니다.':message.includes('충전')?'수강권이 부족해요. 수강권을 충전해 주세요.':'수업을 예약하려면 수강권이 필요해요.'):message;
 const dialog=topModalDialog();
 const home=currentStudioView==='account'&&!dialog;
 if(home&&(login||pass)){
  const el=$('#guestPassMessage');el.textContent=text;el.classList.remove('hidden');return;
 }
 if(currentStudioView==='student'&&pass&&!dialog){
  $('#noBookingPassText').textContent=text;$('#noBookingPass').classList.remove('hidden');return;
 }
 if(dialog){
  let el=dialog.querySelector('.studio-inline-notice');
  if(!el){el=document.createElement('p');el.className='studio-inline-notice';el.setAttribute('role','status');dialog.prepend(el)}
  el.textContent=text;return;
 }
 clearSavedNotice();
 const el=$('#guestLoginNotice');el.textContent=text;el.classList.remove('hidden');clearTimeout(guestPassTimer);guestPassTimer=setTimeout(()=>el.classList.add('hidden'),6000);
}
// A saved word or note is confirmed in the same corner, with the studio favicon.
// The top layer keeps it visible above an open dialog without moving that page.
function savedNotice(message){
 const el=$('#guestLoginNotice'),icon=make('img');
 icon.src='/blissful-bookmark-icon.png';icon.alt='';icon.width=icon.height=22;
 clearTimeout(guestPassTimer);
 if(el.matches(':popover-open'))el.hidePopover();
 el.replaceChildren(icon,make('span','',message));
 el.classList.add('saved-notice');el.classList.remove('hidden');
 if(el.showPopover){el.popover='manual';el.showPopover()}
 guestPassTimer=setTimeout(clearSavedNotice,3500);
}
function clearSavedNotice(){
 const el=$('#guestLoginNotice');
 if(el.popover&&el.matches(':popover-open'))el.hidePopover();
 el.removeAttribute('popover');el.classList.remove('saved-notice');el.classList.add('hidden');
}
function shortagePassNotice(){if(!student||editing)return;centerNotice('영어로 더 많은 이야기를 나눠요! 수강권을 충전해 주세요.')}
function purchasePassNotice(){if(!student||editing)return;if(studentPassOrders().some(r=>['paid','demo'].includes(r.status))){shortagePassNotice();return;}centerNotice('즐거운 영어의 시작, 수강권을 준비해 주세요.')}
async function notifyMissingBookingPass(d,t,n){
 if(!student||admin||editing)return false;
 const owner=student.id,viewAtRequest=currentStudioView;
 if(passOrdersOwner!==owner){try{await loadPasses()}catch(e){if(passOrdersOwner!==owner){if(student?.id===owner&&currentStudioView===viewAtRequest)centerNotice('수강권 정보를 확인하지 못했습니다. 다시 시도해 주세요.');return false}}}
 if(student?.id!==owner||admin||editing||currentStudioView!==viewAtRequest)return false;
 const missing=t&&d?!slotCredit(d,t,n):lessonCredits(n)<1;
 if(missing)purchasePassNotice();
 return missing;
}
function renderHomeCalendar(){
 const reusedInitialCalendar=window.studioHomeCalendar.connect({
  isGuest:()=>!student&&!admin,
  onSelect:d=>{homeDate=d},
  onMemberSlot:async(d,t)=>{if(!student||admin)return;await notifyMissingBookingPass(d,t,homeDuration)},
  getSlots:async(d,findFirst)=>local?{date:d,slots:available(d,homeDuration,load())}:await api('slots?date='+d+'&duration='+homeDuration+(findFirst?'&first_available=1':'')),
  dateLabel:dateAvailability
 });
 const book=$('#homeBook');
 book.textContent=admin?'관리 화면으로 이동':'예약하러 가기';
 if(!reusedInitialCalendar)window.studioHomeCalendar.reset();
}
$('#homeBook').onclick=()=>{if(admin){view('teacher');return}if(!student){window.studioHomeCalendar.requestBooking();return}resetEdit();duration=homeDuration;selected=homeDate;start='';let t=selected.split('-').map(Number);year=t[0];month=t[1]-1;view('student');void notifyMissingBookingPass(selected,'',duration)};
