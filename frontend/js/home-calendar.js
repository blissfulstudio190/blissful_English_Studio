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
 const months=['January','February','March','April','May','June','July','August','September','October','November','December'];
 const weekdays=['일','월','화','수','목','금','토'];
 const monthLabel=d=>{const v=date(d);return months[v.getUTCMonth()]+' '+v.getUTCFullYear()};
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
 function element(tag,cls,text){const el=document.createElement(tag);if(cls)el.className=cls;if(text!==undefined)el.textContent=text;return el}
 function label(d){try{return callbacks.dateLabel?callbacks.dateLabel(d):''}catch{return ''}}
 function paintSlots(times,slotDate){
  const slots=byId('homeSlots'),hint=byId('homeSlotHint');
  slots.replaceChildren();hint.textContent=times.length?'':'예약 가능한 시간이 없습니다. 다른 날짜를 선택해 주세요.';
  const canClick=guest()||!!callbacks.onMemberSlot;
  for(const t of times){const item=element(canClick?'button':'span','preview-time',timeLabel(t));if(canClick){item.type='button';if(guest())item.setAttribute('aria-haspopup','dialog');item.onclick=()=>{if(guest())requestBooking();else callbacks.onMemberSlot?.(slotDate,t)}}slots.append(item)}
 }
 async function loadSlots(findFirst=false){
  const request=++seq,d=chosen,slots=byId('homeSlots'),hint=byId('homeSlotHint'),title=byId('homeSlotTitle');
  if(!slots||!hint||!title)return;
  paintedSlots=null;title.textContent=dayLabel(d);slots.replaceChildren();hint.classList.remove('login-required');hint.textContent='예약 가능 시간 확인 중…';
  try{
   let result;
   if(callbacks.getSlots)result=await callbacks.getSlots(d,findFirst);
   else{
    const base=location.pathname.startsWith('/review')||location.pathname==='/studio'?'/review/api/':'/api/';
    const response=await fetch(base+'slots?date='+encodeURIComponent(d)+'&duration=50'+(findFirst?'&first_available=1':''),{credentials:'same-origin',cache:'no-store'});
    if(!response.ok)throw Error('Slot lookup failed');result=await response.json();
   }
   if(request!==seq)return;const times=result?.slots;if(!Array.isArray(times))throw Error('Invalid slot response');
   if(findFirst&&times.length&&result.date&&result.date!==d&&monthStart(result.date)===month&&result.date>=today()&&result.date<=limit()){chosen=result.date;renderGrid();title.textContent=dayLabel(chosen)}
   paintedSlots={times,day:chosen};
   paintSlots(times,chosen);
  }catch(e){if(request===seq){hint.textContent='예약 가능 시간을 불러오지 못했습니다. ';const retry=element('button','link','다시 시도');retry.type='button';retry.onclick=()=>loadSlots(findFirst);hint.append(retry)}}
 }
 // The lightweight shell already has a complete server-rendered month.
 // Reuse that actual DOM for the active month, updating attributes rather
 // than constructing and laying out a second calendar on first paint.
 function hydrateLightGrid(min,max,isGuest){
  if(document.body.dataset.lightHome===undefined||heading.textContent!==monthLabel(month))return false;
  const buttons=grid.querySelectorAll?.('button.day[aria-label]')||[];
  if(!buttons.length)return false;
  const entries=Array.from(buttons,b=>({b,d:b.dataset.homeDate||b.getAttribute('aria-label')}));
  if(entries.some(({d})=>!/^\d{4}-\d{2}-\d{2}$/.test(d)||monthStart(d)!==month))return false;
  for(const {b,d} of entries){
   const holiday=schedule.holidays?.[d],extra=label(d);
   b.dataset.homeDate=d;
   b.disabled=d<min||d>max;
   b.classList.toggle('active',d===chosen);b.classList.toggle('today',d===min);
   b.classList.toggle('login-needed',isGuest);b.classList.toggle('studio-public-holiday',!!holiday);
   b.setAttribute('aria-label',[String(Number(d.slice(-2))),d,extra,holiday].filter(Boolean).join(' · '));
   b.setAttribute('aria-pressed',String(d===chosen));
   b.title=[extra,holiday].filter(Boolean).join(' · ');
   if(!b.onclick)b.onclick=()=>selectDate(b,d);
  }
  prev.disabled=month<=monthStart(min);next.disabled=month>=monthStart(max);
  callbacks.onSelect?.(chosen);
  return true;
 }
 function renderGrid(){
  const min=today(),max=limit(),isGuest=guest();if(month<monthStart(min)||month>monthStart(max)||chosen<min||chosen>max){chosen=min;month=monthStart(min)}
  if(hydrateLightGrid(min,max,isGuest))return;
  const first=date(month),y=first.getUTCFullYear(),m=first.getUTCMonth(),last=new Date(Date.UTC(y,m+1,0)).getUTCDate();
  const fragment=document.createDocumentFragment();
  for(const name of ['Sun','Mon','Tue','Wed','Thu','Fri','Sat'])fragment.append(element('span','dow',name));
  for(let i=0;i<first.getUTCDay();i++)fragment.append(element('span'));
  for(let i=1;i<=last;i++){
   const d=key(new Date(Date.UTC(y,m,i))),holiday=schedule.holidays?.[d],extra=label(d);
   const b=element('button','day'+(d===chosen?' active':'')+(d===min?' today':'')+(isGuest?' login-needed':'')+(holiday?' studio-public-holiday':''),String(i));
   b.type='button';if(document.body.dataset.lightHome!==undefined&&b.dataset)b.dataset.homeDate=d;b.disabled=d<min||d>max;b.setAttribute('aria-label',[String(i),d,extra,holiday].filter(Boolean).join(' · '));b.title=[extra,holiday].filter(Boolean).join(' · ');b.setAttribute('aria-pressed',String(d===chosen));
   b.onclick=()=>selectDate(b,d);fragment.append(b)
  }
  heading.textContent=monthLabel(month);grid.replaceChildren(fragment);prev.disabled=month<=monthStart(min);next.disabled=month>=monthStart(max);
  callbacks.onSelect?.(chosen)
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
