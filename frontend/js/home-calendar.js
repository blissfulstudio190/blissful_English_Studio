// Both the lightweight landing page and the full application use this grid.
// Use UTC for civil day arithmetic so a browser offset cannot move a column.
function studioMonthTitle(year,month){
 const months=['January','February','March','April','May','June','July','August','September','October','November','December'];
 return months[month]+' '+year;
}

function studioMonthGrid(year,month,dayCell,headingTag='span'){
 const fragment=document.createDocumentFragment();
 for(const name of ['Sun','Mon','Tue','Wed','Thu','Fri','Sat']){
  fragment.append(make(headingTag,'dow',name));
 }
 const first=new Date(Date.UTC(year,month,1)),last=new Date(Date.UTC(year,month+1,0)).getUTCDate();
 for(let i=0;i<first.getUTCDay();i++)fragment.append(make(headingTag));
 const prefix=first.toISOString().slice(0,8);
 for(let day=1;day<=last;day++)fragment.append(dayCell(prefix+String(day).padStart(2,'0'),day));
 return fragment;
}

function setStudioCalendarDay(button,date,selected,min,max){
 button.type='button';
 button.className='day'+(date===selected?' active':'')+(date===min?' today':'');
 button.disabled=date<min||date>max;
 button.setAttribute('aria-pressed',String(date===selected));
}

// Public calendar has its own script scope and does not depend on account startup.
(function(){
 'use strict';
 const byId=id=>document.getElementById(id);
 const grid=byId('homeCalendar'),heading=byId('homeMonth'),prev=byId('homePrev'),next=byId('homeNext');
 if(!grid||!heading||!prev||!next)return;
 const key=d=>d.toISOString().slice(0,10);
 // Modern South Korea is UTC+09:00 year-round. Avoid initializing Intl/ICU
 // during the first paint of a throttled mobile browser.
 const today=()=>key(new Date(new Date().getTime()+9*60*60*1000));
 const date=d=>new Date(d+'T12:00:00Z');
 const limit=()=>{const d=date(today());d.setUTCDate(d.getUTCDate()+90);return key(d)};
 const monthStart=d=>d.slice(0,7)+'-01';
 const weekdays=['일','월','화','수','목','금','토'];
 const monthLabel=d=>{const v=date(d);return studioMonthTitle(v.getUTCFullYear(),v.getUTCMonth())};
 const dayLabel=d=>{const v=date(d);return (v.getUTCMonth()+1)+'월 '+v.getUTCDate()+'일 ('+weekdays[v.getUTCDay()]+')'};
 const timeLabel=t=>{const [h,m]=t.split(':').map(Number);return (h%12||12)+':'+String(m).padStart(2,'0')+' '+(h<12?'AM':'PM')};
 let schedule={};try{schedule=JSON.parse(byId('studioSchedule').textContent)}catch(e){console.error('Calendar schedule metadata unavailable',e)}
 let chosen=today(),month=monthStart(chosen),seq=0,callbacks={},initialCalendar=false,paintedSlots=null;
 const guest=()=>{const role=document.body.dataset.studioSessionRole;if(role==='student'||role==='teacher')return false;return callbacks.isGuest?callbacks.isGuest():role==='guest'||location.protocol==='file:';};
 // Both shells use the same guest choice. Date changes only browse availability.
 const choice=byId('guestBookingChoice'),book=byId('homeBook');
 function requestBooking(){
  if(!guest())return;
  if(callbacks.onGuestNotice)return callbacks.onGuestNotice();
  if(choice&&!choice.open)choice.showModal();
 }
 if(choice){
  byId('guestBookingClose').onclick=()=>choice.close();
  for(const [action,target] of [['guestBookingTrial','guestTrialOpen'],['guestBookingLogin','headerStudentSignIn']]){
   byId(action).onclick=()=>{
    choice.close();
    if(guest())byId(target)?.click();
   };
  }
 }
 if(book)book.onclick=requestBooking;
 function selectDate(button,d){
  if(button.disabled)return;
  chosen=d;
  render();
 }
 function label(d){try{return callbacks.dateLabel?callbacks.dateLabel(d):''}catch{return ''}}
 function paintSlots(times,slotDate){
  const slots=byId('homeSlots'),hint=byId('homeSlotHint');
  slots.replaceChildren();hint.textContent=times.length?'':'예약 가능한 시간이 없습니다. 다른 날짜를 선택해 주세요.';
  const canClick=guest()||!!callbacks.onMemberSlot;
  for(const t of times){
   if(!canClick){slots.append(make('span','preview-time',timeLabel(t)));continue}
   const item=button(timeLabel(t),'preview-time',()=>{
    if(guest())requestBooking();
    else callbacks.onMemberSlot?.(slotDate,t);
   });
   if(guest())item.setAttribute('aria-haspopup','dialog');
   slots.append(item);
  }
 }
 async function loadSlots(findFirst=false){
  const request=++seq,d=chosen,slots=byId('homeSlots'),hint=byId('homeSlotHint'),title=byId('homeSlotTitle');
  if(!slots||!hint||!title)return;
  paintedSlots=null;title.textContent=dayLabel(d);slots.replaceChildren();hint.classList.remove('login-required');hint.textContent='예약 가능 시간 확인 중…';
  try{
   let result;
   if(callbacks.getSlots)result=await callbacks.getSlots(d,findFirst);
   else if(window.studioStudentPreview){
    result=await window.studioPreviewRequest('slots?date='+encodeURIComponent(d)+'&duration=50'+(findFirst?'&first_available=1':''));
   }else{
    const base=location.pathname.startsWith('/review')||location.pathname==='/studio'?'/review/api/':'/api/';
    const response=await fetch(base+'slots?date='+encodeURIComponent(d)+'&duration=50'+(findFirst?'&first_available=1':''),{credentials:'same-origin',cache:'no-store'});
    if(!response.ok)throw Error('Slot lookup failed');result=await response.json();
   }
   if(request!==seq)return;const times=result?.slots;if(!Array.isArray(times))throw Error('Invalid slot response');
   if(findFirst&&times.length&&result.date&&result.date!==d&&monthStart(result.date)===month&&result.date>=today()&&result.date<=limit()){chosen=result.date;renderGrid();title.textContent=dayLabel(chosen)}
   paintedSlots={times,day:chosen};
   paintSlots(times,chosen);
  }catch(e){
   if(request!==seq)return;
   hint.textContent='예약 가능 시간을 불러오지 못했습니다. ';
   hint.append(button('다시 시도','link',()=>loadSlots(findFirst)));
  }
 }
 // The lightweight shell already has a complete server-rendered month.
 // Preserve matching server-rendered buttons, including keyboard focus.
 function existingDays(){
  if(document.body.dataset.lightHome===undefined||heading.textContent!==monthLabel(month))return;
  const buttons=grid.querySelectorAll?.('button.day[aria-label]');
  if(!buttons?.length)return;
  const days=Array.from(buttons,b=>[b,b.dataset.homeDate||b.getAttribute('aria-label')]);
  if(days.every(([,d])=>/^\d{4}-\d{2}-\d{2}$/.test(d)&&monthStart(d)===month))return days;
 }
 function renderGrid(){
  const min=today(),max=limit(),isGuest=guest();
  if(month<monthStart(min)||month>monthStart(max)||chosen<min||chosen>max){chosen=min;month=monthStart(min)}
  function paintDay(b,d){
   const holiday=schedule.holidays?.[d],extra=label(d);
   setStudioCalendarDay(b,d,chosen,min,max);
   if(isGuest)b.className+=' login-needed';
   if(holiday)b.className+=' studio-public-holiday';
   if(document.body.dataset.lightHome!==undefined&&b.dataset)b.dataset.homeDate=d;
   b.setAttribute('aria-label',[Number(d.slice(-2)),d,extra,holiday].filter(Boolean).join(' · '));
   b.title=[extra,holiday].filter(Boolean).join(' · ');
   if(!b.onclick)b.onclick=()=>selectDate(b,d);
   return b;
  }
  const existing=existingDays();
  if(existing){
   for(const [b,d] of existing)paintDay(b,d);
  }else{
   const first=date(month);
   grid.replaceChildren(studioMonthGrid(first.getUTCFullYear(),first.getUTCMonth(),
    (d,day)=>paintDay(button(String(day),'day'),d)));
   heading.textContent=monthLabel(month);
  }
  prev.disabled=month<=monthStart(min);next.disabled=month>=monthStart(max);
  callbacks.onSelect?.(chosen);
 }
 function render(findFirst=false){renderGrid();return loadSlots(findFirst)}
 function reset(){chosen=today();month=monthStart(chosen);render(true)}
 function move(delta){const d=date(month);d.setUTCMonth(d.getUTCMonth()+delta);const target=key(d);if(target<monthStart(today())||target>monthStart(limit()))return;month=target;chosen=target<today()?today():target;render(true)}
 prev.onclick=()=>move(-1);next.onclick=()=>move(1);
 window.studioHomeCalendar={connect(options){
   callbacks=options||{};
   // Only reuse the independent initial public lookup for an ordinary guest.
   // It may still be pending, or may already reflect a guest's date selection.
   // A role change, different endpoint, or later visit always gets a fresh lookup.
   const reuse=initialCalendar===today()&&guest()&&location.protocol!=='file:'&&location.pathname!=='/studio'&&!location.pathname.startsWith('/review');
   initialCalendar=false;
   if(reuse){
    renderGrid(); // Add full availability labels and synchronize the chosen date.
    if(paintedSlots)paintSlots(paintedSlots.times,paintedSlots.day);
   }
   return reuse;
  },reset,render,requestBooking
 };
 // The initial HTML may be hidden for a direct sign-in or board route.
 // Render only on the home page; navigation calls reset when returning.
 initialCalendar=today();
 const home=byId('account');
 if(home&&!home.classList.contains('hidden')){
  if(document.body.dataset.lightHome!==undefined){
   requestAnimationFrame(()=>requestAnimationFrame(()=>{if(seq===0)reset()}));
  }else reset();
 }else initialCalendar=false;
})();
