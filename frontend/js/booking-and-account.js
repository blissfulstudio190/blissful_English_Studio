
const studioSchedule=JSON.parse(document.getElementById('studioSchedule').textContent);
const initialPublicPage=(()=>{const el=document.getElementById('publicPageData');return el?JSON.parse(el.textContent):null})();
// Only the isolated payment-review public landing uses read-only embedded data. Normal public routes use the regular site session and views.
const publicPage=initialPublicPage?.review?initialPublicPage:null;
let publicInitializing=false;let adminLoginIntent=location.pathname==='/admin-login'||new URLSearchParams(location.search).get('page')==='admin';
function publicNavigate(id){
 if(id==='guestTrialPage')window.blissfulAnalytics?.send('trial_interest');
 const publicRoutes={about:'/public/about',dailyBeatitudes:'/public/beatitudes'};
 if(publicRoutes[id]){location.assign(publicRoutes[id]);return;}
 const q={loginPage:'login',signupPage:'signup',reviews:'reviews',sevenBeatitudes:'seven-days-beatitudes',guestTrialPage:'trial',student:'login',passes:'login',profile:'login',myLessons:'login',teacher:'admin'}[id];
 if(publicPage.review&&id==='guestTrialPage'){location.assign('/');return;}
 location.assign(q?(publicPage.loginBase+'?page='+q):'/');
}

const $=s=>document.querySelector(s), prices={25:25000,50:47500,100:90000}, bundlePrices={25:{4:100000,8:192000},50:{4:190000,8:370000},100:{4:360000,8:700000}}, grantExpiryWeeks={25:6,50:6,100:10}, bundleExpiryWeeks={1:3,4:6,8:10}, fmt=n=>'₩'+Number(n).toLocaleString('en-US'), local=location.protocol==='file:';let config={demo:true,checkoutEnabled:false},duration=50,selected='',start='',month,year,admin=false,student=null,registerMode=false,requestNo=0, busy=false,passOrders=[],editing=null,bundleBusy=false;
const previewStore=(()=>{try{const s=window.localStorage;s.setItem('__studio_probe','1');s.removeItem('__studio_probe');return s}catch{const m=new Map();return {getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}}})();
const dateKey=d=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`, today=()=>{let p=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date()).map(x=>[x.type,x.value]));return `${p.year}-${p.month}-${p.day}`}, mins=s=>{let [h,m]=s.split(':').map(Number);return h*60+m}, hm=n=>`${String(Math.floor(n/60)).padStart(2,'0')}:${String(n%60).padStart(2,'0')}`, hours=d=>studioSchedule.overrides[d]?.hours||studioSchedule.weekly[(new Date(d+'T12:00:00').getDay()+6)%7], pretty=d=>new Date(d+'T12:00:00').toLocaleDateString('en-US',{weekday:'short',month:'short',day:'numeric'}), labelTime=t=>{let [h,m]=t.split(':').map(Number);return `${h%12||12}:${String(m).padStart(2,'0')} ${h<12?'AM':'PM'}`};
function load(){try{return JSON.parse(previewStore.getItem('karen-bookings-v1')||'[]')}catch{return []}}function save(a){const old=load();let events=readLocalBookingEvents();for(const r of old){if(r.student_id&&['paid','demo','cancelled','no_show'].includes(r.status)&&!events.some(e=>e.booking_id===r.id))events.push({booking_id:r.id,student_id:r.student_id,action:r.status==='cancelled'?'legacy_cancelled':r.status==='no_show'?'legacy_no_show':'legacy_booked',actor:'legacy',created:Number(r.created)||0,new_date:r.date,new_start:r.start,new_end:r.end,duration:r.duration})}for(const r of a){if(!r.student_id||!['paid','demo','cancelled','no_show'].includes(r.status))continue;const before=old.find(x=>x.id===r.id);let action=!before?(['paid','demo'].includes(r.status)?'booked':r.status):before.status!==r.status&&['cancelled','no_show'].includes(r.status)?r.status:before.date!==r.date||before.start!==r.start?'rescheduled':null;if(action)events.push({id:String(Date.now())+Math.random(),booking_id:r.id,student_id:r.student_id,action,actor:admin?'admin':'student',created:Date.now()/1000,old_date:before?.date,old_start:before?.start,old_end:before?.end,new_date:r.date,new_start:r.start,new_end:r.end,duration:r.duration})}previewStore.setItem('blissful-booking-events-v2',JSON.stringify(events));previewStore.setItem('karen-bookings-v1',JSON.stringify(a))}
function readLocalBookingEvents(){try{return JSON.parse(previewStore.getItem('blissful-booking-events-v2')||'[]')}catch{return []}}
function localBookingEvents(owner){const events=readLocalBookingEvents().filter(e=>e.student_id===owner);for(const r of load().filter(r=>r.student_id===owner&&['paid','demo','cancelled','no_show'].includes(r.status))){if(!events.some(e=>e.booking_id===r.id))events.push({booking_id:r.id,action:r.status==='cancelled'?'legacy_cancelled':r.status==='no_show'?'legacy_no_show':'legacy_booked',actor:'legacy',created:Number(r.created)||0,new_date:r.date,new_start:r.start,new_end:r.end,duration:r.duration})}return events.sort((a,b)=>b.created-a.created)}
function displayBookingEvents(el,nav,rows,page=1){el.replaceChildren();nav.replaceChildren();const limit=5,total=Math.max(1,Math.ceil(rows.length/limit));page=Math.min(page,total);if(!rows.length)el.append(make('p','tiny','예약 기록이 없습니다.'));for(const e of rows.slice((page-1)*limit,page*limit)){const title=({booked:'예약 완료',rescheduled:'예약 변경',cancelled:'예약 취소',no_show:'노쇼',legacy_booked:'기존 예약',legacy_cancelled:'기존 취소',legacy_no_show:'노쇼 · 기존 기록'})[e.action]||e.action;const date=(d,t,end)=>d?d+' '+(t||'')+(end?'–'+end:''):'';const detail=e.action==='rescheduled'?date(e.old_date,e.old_start,e.old_end)+' → '+date(e.new_date,e.new_start,e.new_end):date(e.new_date||e.old_date,e.new_start||e.old_start,e.new_end||e.old_end);const meta=e.actor==='legacy'?'기존 기록 · 상세 변경 시점 미확인':(e.actor==='admin'?'관리자':e.actor==='student'?'학생':'시스템')+(e.created?' · '+new Date(e.created*1000).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'}):'');el.append(extraCard(title,detail+'\n'+meta))}lessonPager(nav,page,total,n=>displayBookingEvents(el,nav,rows,n),true)}
let bookingHistoryOwner=null,bookingHistoryItems=[];
function bookingEventMonth(e){const t=Number(e.created);return e.actor!=='legacy'&&t>0?boardMonthKey(t):String(e.new_date||e.old_date||'').slice(0,7)}
function renderStudentBookingEvents(){const month=$('#bookingHistoryMonth').value,status=$('#bookingHistoryStatus').value;let rows=bookingHistoryItems.filter(e=>(month==='recent'||bookingEventMonth(e)===month)&&(status==='all'||String(e.action).replace(/^legacy_/,'')===status));if(month==='recent'&&status==='all')rows=rows.slice(0,5);displayBookingEvents($('#bookingEventList'),$('#bookingEventPager'),rows)}
function setStudentBookingEvents(owner,rows){const month=$('#bookingHistoryMonth'),status=$('#bookingHistoryStatus'),prior=bookingHistoryOwner===owner?month.value:'recent';if(bookingHistoryOwner!==owner)status.value='all';bookingHistoryOwner=owner;bookingHistoryItems=rows;const keys=[...new Set(rows.map(bookingEventMonth).filter(k=>/^\d{4}-\d{2}$/.test(k)))].sort().reverse();month.replaceChildren(new Option('최신 5개','recent'));for(const k of keys)month.add(new Option(new Date(k+'-15T12:00:00Z').toLocaleDateString('ko-KR',{month:'long',year:'numeric',timeZone:'Asia/Seoul'}),k));month.value=keys.includes(prior)?prior:'recent';renderStudentBookingEvents()}
$('#bookingHistoryMonth').onchange=$('#bookingHistoryStatus').onchange=renderStudentBookingEvents;
function available(d,len,rows,lead=5){let [a,b]=hours(d),out=[];for(let t=a;t+len<=b;t+=30){if((studioSchedule.blockedTimes[d]||[]).some(([lo,hi])=>lo<t+len&&hi>t))continue;if(new Date(d+'T'+hm(t)+':00+09:00').getTime()<Date.now()+lead*3600000)continue;if(!rows.some(r=>r.date===d&&['demo','paid','blocked','pending','processing','review'].includes(r.status)&&mins(r.start)<t+len&&mins(r.end)>t))out.push(hm(t))}return out}
function openBusinessAdminLogin(){if(admin||config.review||publicPage?.review)return;if(!local){location.assign('/admin-login');return;}adminLoginIntent=true;$('#login').classList.remove('hidden');$('#dashboard').classList.add('hidden');$('#loginError').textContent='';view('teacher')}
function renderBusinessFooter(items){const section=document.getElementById('businessFooter'),list=document.getElementById('businessDetails');list.replaceChildren();if(Array.isArray(items))for(const item of items){if(!item||typeof item.label!=='string'||typeof item.value!=='string'||!item.value.trim())continue;const group=document.createElement('div'),label=document.createElement('dt'),value=document.createElement('dd');group.dataset.field=item.label;label.textContent=item.label;if(item.label==='상호명'&&item.value.includes('Blissful Studio')){const pos=item.value.indexOf('Blissful Studio'),trigger=document.createElement('button');trigger.type='button';trigger.className='business-name-admin';trigger.textContent='Blissful Studio';trigger.setAttribute('aria-label','Blissful Studio · 관리자 로그인');trigger.onclick=openBusinessAdminLogin;value.append(document.createTextNode(item.value.slice(0,pos)),trigger,document.createTextNode(item.value.slice(pos+'Blissful Studio'.length)))}else value.textContent=item.value;group.append(label,value);list.append(group)}section.classList.toggle('hidden',!list.childElementCount)}
function acctRow(title,subtitle,amount){const row=make('div','acct-row'),left=make('div');left.append(make('p','acct-row-title',title));if(subtitle)left.append(make('p','tiny',subtitle));row.append(left,make('span','acct-row-amount',amount));return row}
// An in-page signup or a bootstrap retry can establish a role after the guest HTML arrived.
const ensureStudioScripts = (() => {
 const pending = new Map();
 function load(url) {
  if (!pending.has(url)) {
   pending.set(url, new Promise((resolve, reject) => {
    const script = document.createElement('script');
    script.src = url;
    script.onload = resolve;
    script.onerror = () => {
     pending.delete(url);
     script.remove();
     reject(Error('화면을 불러오지 못했습니다. 페이지를 새로고침해 주세요.'));
    };
    document.head.append(script);
   }));
  }
  return pending.get(url);
 }
 return async (identity,publicFeed=false) => {
  const core = document.getElementById('studioCore');
  if (!core || !(publicFeed || identity?.student || identity?.teacher)) return;
  if (identity?.teacher && typeof loadAccounting !== 'function') await load(core.dataset.accounting);
  if (!window.studentJournal) await load(core.dataset.study);
 };
})();
// The guest shell loads the shared journal code only when the feed is requested.
async function openCommunityFeed(){
 try{
  if(!window.studioSevenBeatitudes)await ensureStudioScripts(null,true);
  if(currentStudioView==='sevenBeatitudes')await window.studioSevenBeatitudes.load();
 }catch(error){
  if(currentStudioView==='sevenBeatitudes')document.getElementById('sevenBeatitudesStatus').textContent=error.message;
 }
}
document.getElementById('sevenBeatitudesNav')?.addEventListener('click',()=>view('sevenBeatitudes'));
async function api(path,data,method,options={}){if(publicPage){if(data||(method&&method!=='GET'))throw Error('로그인 후 이용해 주세요.');if(path==='board'||path==='daily-beatitudes')return {posts:publicPage.rows};throw Error('로그인 후 이용해 주세요.');}
return studioJsonRequest(path,data,method,{sessionCheck:true,bookingMessage:true,...options});
}
// A single JSON transport; access policy and binary responses remain in their callers.
async function studioJsonRequest(path,data,method,options={}){
if(window.studioStudentPreview)return window.studioPreviewRequest(path,data,method);
const verb=method||(data?'POST':'GET'),isRead=verb.toUpperCase()==='GET',startup=isRead&&['config','student/me'].includes(path);
const attempts=startup?2:1;
for(let attempt=0;attempt<attempts;attempt++){
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),startup?5000:isRead?60000:120000);
 try{
  let res=await fetch('/api/'+path,{method:verb,headers:{'Content-Type':'application/json','X-Booking-Request':'1'},signal:controller.signal,credentials:'same-origin',...(options.keepalive?{keepalive:true}:{}),...(options.noStore||isRead&&['config','policies','student/me','student/passes'].includes(path)?{cache:'no-store'}:{}),...(data?{body:JSON.stringify(data)}:{})});
  if(startup&&attempt+1<attempts&&[408,500,502,503,504].includes(res.status)){await new Promise(resolve=>setTimeout(resolve,700));continue}
  let obj;try{obj=await res.json()}catch(e){if(controller.signal.aborted)throw e;let err=Error('서버 응답을 읽을 수 없습니다 (HTTP '+res.status+'). '+(isRead?'잠시 후 다시 시도해 주세요.':'다시 요청하기 전에 처리 내역을 확인해 주세요.'));err.httpStatus=res.status;throw err}
  if(!res.ok){let err=Error(obj?.error||options.failureMessage||'요청을 처리하지 못했습니다.');err.response=obj;err.httpStatus=res.status;if(options.sessionCheck&&student&&![ 'student/me','student/login','student/register','student/logout'].includes(path)&&[401,403].includes(res.status))checkStudentSession();throw err}return obj
 }catch(e){
  const network=controller.signal.aborted||e instanceof TypeError;
  if(network&&attempt+1<attempts){await new Promise(resolve=>setTimeout(resolve,700));continue}
  if(network)throw Error(isRead?'서버에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.':options.bookingMessage?'응답을 확인하지 못했습니다. 중복 결제나 예약을 방지하려면 처리 내역을 확인한 후 다시 시도해 주세요.':'응답을 확인하지 못했습니다. 저장 또는 처리 내역을 확인한 후 다시 시도해 주세요.');
  throw e
 }finally{clearTimeout(timer)}
}
}
function button(text,cls,fn){let b=document.createElement('button');b.type='button';b.className=cls;b.textContent=text;b.onclick=fn;return b}function renderDur(){let el=$('#durations');el.replaceChildren();const options=lessonDurations();if(!options.includes(duration)){duration=options[0];start='';}const unavailable=!editing&&balance(duration)<1;$('#noBookingPass').classList.add('hidden');options.forEach(n=>{let b=button('','choice duration-'+n+(!editing&&balance(n)<1?' no-credit':'')+(n===duration?' active':''),()=>{duration=n;start='';renderDur();renderSlots();summary();$('#bookingCalendarMessage').textContent='';$('#bookingCalendarMessage').classList.add('hidden')});b.append(make('b','',n+'분'));b.setAttribute('aria-label',n+'분'+(!editing&&balance(n)<1?' · 사용 가능한 수강권 없음':''));b.setAttribute('aria-pressed',String(n===duration));el.append(b)});renderCal();$('#bookingCalendarMessage').textContent='';$('#bookingCalendarMessage').classList.add('hidden')}
function renderCal(){if(!Number.isInteger(year)||!Number.isInteger(month)||month<0||month>11){const parts=today().split('-').map(Number);year=parts[0];month=parts[1]-1;}if(!selected||!/^\d{4}-\d{2}-\d{2}$/.test(selected))selected=today();let el=$('#calendar');el.replaceChildren();$('#month').textContent=new Date(year,month,1).toLocaleDateString('en-US',{month:'long',year:'numeric'});['Sun','Mon','Tue','Wed','Thu','Fri','Sat'].forEach(x=>{let s=document.createElement('span');s.className='dow';s.textContent=x;el.append(s)});for(let i=0;i<new Date(year,month,1).getDay();i++)el.append(document.createElement('span'));let last=new Date(year,month+1,0).getDate();let max=new Date();max.setDate(max.getDate()+90);for(let i=1;i<=last;i++){let d=dateKey(new Date(year,month,i));let b=button(i,'day'+(d===selected?' active':'')+(d===today()?' today':''),()=>{selected=d;start='';renderCal();renderSlots();summary();if(!slotWatchMode)void notifyMissingBookingPass(d,'',duration);$('#bookingCalendarMessage').textContent='';$('#bookingCalendarMessage').classList.add('hidden')});b.disabled=d<today()||d>dateKey(max);b.setAttribute('aria-label',pretty(d)+' · '+dateAvailability(d));b.title=dateAvailability(d);markCalendarArea(b,d);el.append(b)}let t=today().split('-').map(Number);$('#prev').disabled=year===t[0]&&month===t[1]-1;$('#next').disabled=year*12+month>=max.getFullYear()*12+max.getMonth()}
let slotWatchMode=false,slotWatchOwner=null,slotWatchChoice=null,slotWatchSaving=false;
function slotWatchAllowed(){return !!student&&!admin&&!student.guest_trial&&!editing&&!config.review}
function syncSlotWatch(){const allowed=slotWatchAllowed(),owner=allowed?student.id:null;if(owner!==slotWatchOwner){slotWatchOwner=owner;slotWatchMode=false;slotWatchChoice=null;$('#slotWatchStatus').textContent='';$('#slotWatchEmail').checked=allowed&&notificationValue(student,'slot_notice_email');$('#slotWatchPush').checked=allowed&&notificationValue(student,'slot_notice_push');$('#slotWatchWeb').checked=allowed&&notificationValue(student,'slot_notice_web')}if(!allowed)slotWatchMode=false;$('#slotWatchPanel').hidden=!allowed;$('#slotWatchControls').hidden=!slotWatchMode;$('#slotWatchToggle').textContent=slotWatchMode?'일반 예약으로 돌아가기':'빈자리 알림 신청';$('#slotWatchToggle').setAttribute('aria-pressed',String(slotWatchMode));const saved=allowed&&student.watch_date&&student.watch_start&&(notificationValue(student,'slot_notice_email')||notificationValue(student,'slot_notice_push')||notificationValue(student,'slot_notice_web'));$('#slotWatchSaved').textContent=saved?'등록된 알림: '+student.watch_date+' · '+student.watch_start+' · '+student.watch_duration+'분':'예약이 찬 시간에 빈자리가 생기면 알려 드려요.';$('#slotWatchRemove').hidden=!saved;$('#slotWatchRemove').disabled=slotWatchSaving;if(slotWatchChoice&&(slotWatchChoice.date!==selected||slotWatchChoice.duration!==duration))slotWatchChoice=null;$('#slotWatchChoice').textContent=slotWatchChoice?slotWatchChoice.date+' · '+slotWatchChoice.start+' · '+slotWatchChoice.duration+'분':'시간을 선택해 주세요.';$('#slotWatchSave').disabled=slotWatchSaving||!slotWatchMode||!slotWatchChoice||!($('#slotWatchEmail').checked||$('#slotWatchPush').checked||$('#slotWatchWeb').checked);}
$('#slotWatchToggle').onclick=()=>{if(!slotWatchAllowed())return;slotWatchMode=!slotWatchMode;slotWatchChoice=null;start='';$('#slotWatchStatus').textContent='';if(slotWatchMode){$('#slotWatchEmail').checked=notificationValue(student,'slot_notice_email');$('#slotWatchPush').checked=notificationValue(student,'slot_notice_push');$('#slotWatchWeb').checked=notificationValue(student,'slot_notice_web')}syncSlotWatch();renderSlots();summary()};
$('#slotWatchEmail').onchange=$('#slotWatchPush').onchange=$('#slotWatchWeb').onchange=syncSlotWatch;
async function saveSlotWatch(remove=false){if(!slotWatchAllowed()||slotWatchSaving||(!remove&&(!slotWatchMode||!slotWatchChoice||!($('#slotWatchEmail').checked||$('#slotWatchPush').checked||$('#slotWatchWeb').checked))))return;const owner=student.id,choice=slotWatchChoice,x={scope:'slot',slot_notice_email:!remove&&$('#slotWatchEmail').checked,slot_notice_push:!remove&&$('#slotWatchPush').checked,slot_notice_web:!remove&&$('#slotWatchWeb').checked,watch_date:remove?'':choice.date,watch_start:remove?'':choice.start,watch_duration:remove?'':String(choice.duration)};slotWatchSaving=true;syncSlotWatch();$('#slotWatchStatus').textContent='';try{if(local){const rows=localStudents(),r=rows.find(v=>v.id===owner);if(!r)throw Error('다시 로그인해 주세요.');const {scope,...values}=x;Object.assign(r,values);setLocalStudents(rows);if(student?.id===owner)Object.assign(student,values)}else{const result=await api('student/notification-preferences',x);if(student?.id!==owner)return;Object.assign(student,result.preferences)}if(student?.id!==owner)return;slotWatchMode=false;slotWatchChoice=null;$('#slotWatchStatus').textContent=remove?'빈자리 알림을 취소했습니다.':'빈자리 알림을 저장했습니다. 자동 예약되지는 않습니다.'+(x.slot_notice_push&&!local?' My Profile에서 이 기기의 휴대폰 알림 연결을 확인해 주세요.':'');renderSlots();summary()}catch(e){if(student?.id===owner)$('#slotWatchStatus').textContent=e.message}finally{slotWatchSaving=false;syncSlotWatch()}}
$('#slotWatchSave').onclick=()=>saveSlotWatch();$('#slotWatchRemove').onclick=()=>saveSlotWatch(true);
async function renderSlots(){
  syncSlotWatch();
  let seq=++requestNo,el=$('#slots');el.replaceChildren();
  el.classList.remove('slot-duration-25','slot-duration-50','slot-duration-100');
  $('#slotHint').classList.remove('pass-required');$('#slotTitle').textContent=selected?studentDateLabel(selected):'예약 가능 시간';showModeLocation($('#bookingForm'),selected);
  $('#slotHint').textContent=selected?'':'날짜를 선택해 주세요.';
  if(!selected||!lessonDurations().includes(duration))return;
  try{
    const d=selected,len=duration;
    let list=local?available(d,len,load().filter(r=>r.id!==editing?.id)):(await api('slots?date='+d+'&duration='+len+(editing?'&reschedule='+encodeURIComponent(editing.id):''))).slots;
    if(seq!==requestNo)return;
    if(slotWatchMode&&slotWatchAllowed()){
      const [lo,hi]=hours(d),open=new Set(list);let blocked=0;
      const candidates=[];for(let m=lo;m+len<=hi;m+=30){const t=hm(m);if(new Date(d+'T'+t+':00+09:00').getTime()<Date.now()+5*3600000)continue;candidates.push(t)}
      if(slotWatchChoice&&(open.has(slotWatchChoice.start)||!candidates.includes(slotWatchChoice.start)))slotWatchChoice=null;
      for(const t of candidates){const free=open.has(t);if(!free)blocked++;const b=button(labelTime(t)+(free?' · 예약 가능':''),'slot '+(free?'watch-open':'watch-busy')+(!free&&slotWatchChoice?.start===t?' watch-selected':''),()=>{if(free)return;slotWatchChoice={date:d,start:t,duration:len};for(const child of el.children){const active=child.dataset.time===t;child.classList.toggle('watch-selected',active);child.setAttribute('aria-pressed',String(active))}syncSlotWatch()});b.dataset.time=t;b.disabled=free;b.setAttribute('aria-label',labelTime(t)+(free?' · 현재 예약 가능':' · 빈자리 알림 선택'));b.setAttribute('aria-pressed',String(!free&&slotWatchChoice?.start===t));el.append(b)}
      $('#slotHint').textContent=blocked?'보라색 시간은 현재 예약 불가 · 빈자리 알림 신청 가능':'이 날짜에는 신청할 수 있는 빈자리 알림 시간이 없습니다.';syncSlotWatch();return;
    }
    el.classList.add('slot-duration-'+len);
    const starts=new Set(list),cells=new Set();
    for(const t of list){cells.add(t);for(let m=mins(t)+30;m<mins(t)+len;m+=30)cells.add(hm(m));}
    const note='';
    if(start&&!starts.has(start)){start='';summary()}
    const eligible=t=>starts.has(t)&&(!!editing||slotCredit(d,t,len));
    function paint(t,preview=false){
      const from=t?mins(t):-1,end=t?from+len:-1;
      for(const b of el.children){const m=mins(b.dataset.time),covered=!!t&&m>=from&&m<end;
        b.classList.toggle('range-covered',covered);b.classList.toggle('range-start',covered&&m===from);b.classList.toggle('range-end',covered&&m+30>=end);
        b.classList.toggle('range-preview',covered&&preview);b.classList.toggle('range-no-credit',covered&&preview);
        if(starts.has(b.dataset.time))b.setAttribute('aria-pressed',String(!preview&&covered&&m===from));
        b.style.setProperty('--covered-pct',covered?Math.min(100,(end-m)/30*100)+'%':'0%');
      }
      if(!$('#slotHint').classList.contains('pass-required'))$('#slotHint').textContent=list.length?note:'예약 가능한 시간이 없습니다.';
    }
    [...cells].sort().forEach(t=>{
      const isStart=starts.has(t),blocked=isStart&&!eligible(t);
      let b=button(labelTime(t),'slot'+(!isStart?' continuation-slot':''),()=>{
        if(!isStart)return;
        if(!eligible(t)){start=t;paint(start,true);summary();$('#slotHint').textContent='';void notifyMissingBookingPass(d,t,len);return;}
        $('#slotHint').classList.remove('pass-required');start=t;paint(start);summary();
      });
      b.dataset.time=t;
      if(!isStart){b.disabled=true;b.setAttribute('aria-label',labelTime(t)+' · 수업 구간, 시작 시간 선택 불가');}
      else if(blocked)b.setAttribute('aria-label',labelTime(t)+' · 수강권 충전 필요');
      else {b.setAttribute('aria-label',labelTime(t)+' 시작 · '+labelTime(hm(mins(t)+len))+' 종료');

      }
      el.append(b);
    });paint(start,!!start&&!eligible(start));
  }catch(e){if(seq===requestNo)$('#slotHint').textContent=e.message}
}
const expiryMillis=r=>r.expires_at==null?Infinity:Number(r.expires_at)*(Number(r.expires_at)<1e12?1000:1);const projectedPassExpiry=(r,start)=>{const anchor=Number(r.validity_start_at||0)*(Number(r.validity_start_at||0)<1e12?1000:1),weeks=Number(r.validity_weeks||0);if(weeks&&(!anchor||anchor>Date.now()))return Math.min(anchor||Infinity,start)+weeks*7*86400000;return expiryMillis(r)};const activePass=r=>Number(r.amount)!==1&&r.status===(config.demo?'demo':'paid')&&expiryMillis(r)>=Date.now();const expiryLabel=r=>{if(r.expires_at==null||!Number.isFinite(expiryMillis(r)))return r.validity_weeks?'첫 수업일부터 '+r.validity_weeks+'주 (미개시)':'유효기간 정보 없음';const parts=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',year:'numeric',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(new Date(expiryMillis(r)));const d=Object.fromEntries(parts.map(x=>[x.type,x.value]));return `${d.year}년 ${d.month}월 ${d.day}일 ${d.hour}:${d.minute}`};
function allOrders(){try{return JSON.parse(previewStore.getItem('blissful-pass-orders-v1')||'[]')}catch{return []}}
function saveOrders(r){previewStore.setItem('blissful-pass-orders-v1',JSON.stringify(r))}
function balance(n){return passOrders.filter(r=>Number(r.duration)===Number(n)&&activePass(r)).reduce((a,r)=>a+Number(r.remaining),0)}
let passOrdersOwner=null,passLoadSequence=0,passAppliedSequence=0,manualPaymentReceipts=[],studentManualTransactions=[];
const paymentNoticeSeen=new Set(),paymentNoticeQueue=[];
let paymentNoticeOwner=null,paymentNoticeActive=null,paymentNoticeTimer=null,paymentNoticeSessionStart=Date.now()/1000;
const paymentReturnRef=(()=>{const q=new URLSearchParams(location.search);return q.get('result')==='paid'?q.get('ref'):null})();
function clearPaymentNotice(){
 clearTimeout(paymentNoticeTimer);paymentNoticeTimer=null;
 if(paymentNoticeActive){if(paymentNoticeActive.open)paymentNoticeActive.close();paymentNoticeActive.remove();paymentNoticeActive=null;}
 paymentNoticeQueue.length=0;
}
function syncPaymentNoticeOwner(){
 const owner=!admin&&student?student.id:null;
 if(owner!==paymentNoticeOwner){clearPaymentNotice();paymentNoticeOwner=owner;paymentNoticeSessionStart=Date.now()/1000;}
}
function queuePaymentApproval(order,owner){
 if(local||admin||config.review||config.demo||config.test||student?.id!==owner||order.status!=='paid'||Number(order.amount)<=0||Number(order.amount)===1||!order.id)return;
 syncPaymentNoticeOwner();
 const key='blissful.payment-approved.v1:'+encodeURIComponent(owner)+':'+encodeURIComponent(order.id);
 if(paymentNoticeSeen.has(key))return;
 try{if(localStorage.getItem(key)==='1')return}catch{}
 paymentNoticeSeen.add(key);try{localStorage.setItem(key,'1')}catch{}
 paymentNoticeQueue.push({owner,order});showNextPaymentApproval();
}
function showNextPaymentApproval(){
 if(paymentNoticeActive||!paymentNoticeQueue.length)return;
 const {owner,order}=paymentNoticeQueue.shift();
 if(admin||student?.id!==owner){showNextPaymentApproval();return}
 const surface=make('div','payment-approved-toast');
 surface.setAttribute('aria-label','수강권 충전 완료');
 surface.setAttribute('role','status');surface.setAttribute('aria-live','polite');
 const icon=makeBankGrowthIndicator();icon.classList.add('payment-approved-leaf');surface.append(icon);
 const words=make('div','payment-approved-words');
 words.append(make('h2','','수강권 충전 완료'),make('p','','입금 또는 결제가 확인되었어요.'),make('p','tiny',order.duration+'분 수강권 '+order.quantity+'회'));
 surface.append(words);
 const dismiss=()=>{if(paymentNoticeActive!==surface)return;clearTimeout(paymentNoticeTimer);if(surface.open)surface.close();surface.remove();paymentNoticeActive=null;showNextPaymentApproval()};
 const close=button('닫기','secondary',dismiss);close.setAttribute('aria-label','결제 완료 알림 닫기');surface.append(close);
 paymentNoticeActive=surface;
 const topDialog=[...document.querySelectorAll('dialog[open]')].at(-1);
 if(topDialog){surface.classList.add('studio-payment-inline');topDialog.prepend(surface)}
 else{const host=document.querySelector('main.wrap')||document.body;host.prepend(surface)}
 paymentNoticeTimer=setTimeout(dismiss,9000);
}
function detectPaymentApprovals(orders,owner){
 if(admin||student?.id!==owner)return;
 syncPaymentNoticeOwner();
 const previous=passOrdersOwner===owner?passOrders:[];
 const pending=new Set(previous.filter(o=>['bank_pending','pending','processing','review'].includes(o.status)).map(o=>o.id));
 if(receivedBankOrder?.owner===owner&&receivedBankOrder.status==='bank_pending')pending.add(receivedBankOrder.id);
 for(const order of orders)if(order.status==='paid'&&(pending.has(order.id)||order.id===paymentReturnRef))queuePaymentApproval(order,owner);
}
function noticePaymentApprovals(rows){
 if(!student||admin||document.hidden)return;
 syncPaymentNoticeOwner();const owner=student.id;
 for(const row of rows){
  if(row.read||!String(row.id).startsWith('content:payment_notice:')||Number(row.created)<paymentNoticeSessionStart-10)continue;
  const orderId=String(row.id).split(':')[2],order=passOrdersOwner===owner&&passOrders.find(o=>o.id===orderId);
  if(order)queuePaymentApproval(order,owner);
  else if(orderId)void loadPasses().then(()=>{if(student?.id!==owner)return;const found=passOrdersOwner===owner&&passOrders.find(o=>o.id===orderId);if(found)queuePaymentApproval(found,owner)}).catch(()=>{});
 }
}
async function loadPasses(onlyBankOrder=false){
 if(!student)return;
 const id=student.id,quiet=onlyBankOrder===true,watch=onlyBankOrder==='watch',watched=quiet?receivedBankReference()?.id:null,sequence=++passLoadSequence;
 if(quiet&&!watched)return;
 const result=local?{orders:allOrders().filter(r=>r.student_id===id)}:await api('student/passes');
 if(student?.id!==id||sequence<passAppliedSequence||(watch&&admin))return;
 if(watch&&passOrdersOwner===id&&student.bank_test_allowed===(result.bank_test_allowed===true)&&JSON.stringify(passOrders)===JSON.stringify(result.orders)&&JSON.stringify(manualPaymentReceipts)===JSON.stringify(result.manual_receipts||[])&&JSON.stringify(studentManualTransactions)===JSON.stringify(result.manual_transactions||[])){passAppliedSequence=sequence;return;}
 if(quiet){
  if(admin||currentStudioView!=='orderReceived'||receivedBankReference()?.id!==watched)return;
  const previous=(passOrdersOwner===id?passOrders.find(o=>o.id===watched):null)||(receivedBankOrder?.owner===id&&receivedBankOrder.id===watched?receivedBankOrder:null);
  const next=result.orders.find(o=>o.id===watched);
  if(!next)return;
  const late=next.status==='bank_pending'&&Number(next.bank_auto)===1&&Number(next.created)>0&&Date.now()/1000>Number(next.created)+86400;
  const keys=['status','bank_depositor','bank_auto','created','amount','duration','quantity','paid_at','bank_cancel_requested_at'];
  if(previous&&keys.every(k=>previous[k]===next[k])&&$('#orderReceived')?.dataset.bankOrderLate===String(late))return;
 }
 detectPaymentApprovals(result.orders,id);
 passAppliedSequence=sequence;student.bank_test_allowed=result.bank_test_allowed===true;passOrders=result.orders;manualPaymentReceipts=result.manual_receipts||[];studentManualTransactions=result.manual_transactions||[];passOrdersOwner=id;
 renderProgressPasses();renderDur();summary();renderPasses();
 if(currentStudioView==='orderReceived')renderBankOrderReceived();
 if(!$('#student').classList.contains('hidden'))renderSlots();
}
function weeklyDate(d,i){let x=new Date(d+'T12:00:00Z');x.setUTCDate(x.getUTCDate()+7*i);return x.toISOString().slice(0,10)}
function weeklyCount(){return !editing&&$('#weeklyRepeat').checked?Number($('#weeklyCount').value)||1:1}
let weeklyAvailability={key:'',state:'idle',days:{}};
function weeklyKey(){return student&&!editing&&selected&&start?student.id+'|'+selected+'|'+start+'|'+duration:''}
function weeklyPlan(){if(!weeklyKey())return [];const limit=dateKey(homeLimit()),orders=passOrders.filter(r=>Number(r.duration)===duration&&activePass(r)&&Number(r.remaining)>0).map(r=>({...r,remaining:Number(r.remaining),expiry:expiryMillis(r)})).sort((a,b)=>a.expiry-b.expiry||a.created-b.created);let count=Math.min(13,Math.floor(orders.reduce((a,o)=>a+o.remaining,0))),days=[];for(let i=0;i<count;i++){let d=weeklyDate(selected,i);if(d>limit){days.push({d,status:'90일 예약 기간 초과'});break}let until=new Date(d+'T'+start+':00+09:00').getTime()+duration*60000,os=orders.filter(o=>projectedPassExpiry(o,until-duration*60000)>=until&&o.remaining>0);if(os.reduce((a,o)=>a+o.remaining,0)<1){days.push({d,status:'유효기간 초과'});break}let left=1;for(let o of os){let take=Math.min(left,o.remaining);if(o.validity_weeks&&(!o.validity_start_at||o.validity_start_at*1000>Date.now())){o.expires_at=projectedPassExpiry(o,until-duration*60000)/1000;o.validity_start_at=o.expires_at-o.validity_weeks*7*86400;}o.remaining-=take;left-=take;if(!left)break}days.push({d,status:'eligible'})}return days}
function ensureWeeklyAvailability(plan){const key=weeklyKey();if(!key){weeklyAvailability={key:'',state:'idle',days:{}};return;}const dates=plan.filter(x=>x.status==='eligible').map(x=>x.d);const signature=key+'|'+dates.join(',');if(weeklyAvailability.key===signature)return;const state={key:signature,state:'loading',days:{}};weeklyAvailability=state;const time=start,n=duration; if(local){for(let d of dates)state.days[d]=available(d,n,load()).includes(time);state.state='ready';return}Promise.all(dates.map(async d=>[d,(await api('slots?date='+d+'&duration='+n)).slots.includes(time)])).then(rows=>{if(weeklyAvailability!==state)return;state.days=Object.fromEntries(rows);state.state='ready';summary()}).catch(()=>{if(weeklyAvailability!==state)return;state.state='error';summary()})}
function weeklyMax(){let plan=weeklyPlan();if(!plan.length){if(!weeklyKey())weeklyAvailability={key:'',state:'idle',days:{}};return 0;}ensureWeeklyAvailability(plan);let max=0;for(let x of plan){if(x.status!=='eligible'||(weeklyAvailability.state==='ready'&&!weeklyAvailability.days[x.d]))break; if(weeklyAvailability.state!=='ready'&&max>=1)break;max++}return max}
function syncWeekly(){let box=$('#weeklyBooking'),check=$('#weeklyRepeat'),sel=$('#weeklyCount'),plan=weeklyPlan(),max=weeklyMax(),prev=Number(sel.value)||2;box.classList.toggle('hidden',!!editing);if(editing||max<2)check.checked=false;check.disabled=!!editing||max<2||busy;sel.replaceChildren();for(let i=2;i<=max;i++){let opt=make('option','',i+'회');opt.value=i;sel.append(opt)}if(max>=2)sel.value=String(Math.min(max,Math.max(2,prev)));sel.disabled=busy;let remaining=Math.floor(balance(duration));const hint=$('#weeklyLimitHint');hint.textContent=!student||editing?'':remaining<2?'잔여 수강권 '+balance(duration)+'회 · 반복 예약은 2회 이상부터 가능합니다.':!selected||!start?'날짜와 시간을 먼저 선택해 주세요.':weeklyAvailability.state==='loading'?'반복 예약 가능 날짜 확인 중…':weeklyAvailability.state==='error'?'반복 예약 가능 날짜를 확인하지 못했습니다. 날짜를 다시 선택해 주세요.':'잔여 수강권 '+balance(duration)+'회 · 최대 '+max+'회 예약 가능 (첫 수업 포함)';$('#weeklyOptions').classList.toggle('hidden',!check.checked);const list=$('#weeklyDates');list.replaceChildren();if(check.checked){plan.slice(0,weeklyCount()).forEach(x=>list.append(make('span','weekly-available',new Date(x.d+'T12:00:00Z').toLocaleDateString('ko-KR',{month:'long',day:'numeric',weekday:'short',timeZone:'Asia/Seoul'})+' '+start+' · 예약 가능')))}let issues=$('#weeklyIssues');issues.replaceChildren();if(student&&!editing&&start&&selected&&remaining>=2)for(let x of plan){let reason=x.status==='eligible'?(weeklyAvailability.state==='ready'&&weeklyAvailability.days[x.d]===false?'예약 불가 (이미 예약되었거나 운영시간 제한)':''):x.status;if(reason)issues.append(make('p','tiny weekly-unavailable',x.d+' '+start+' · '+reason))}return weeklyCount()}
$('#weeklyRepeat').onchange=summary;$('#weeklyCount').onchange=summary;
function summary(){let valid=lessonDurations().includes(duration),need=!editing&&valid&&(start&&selected?!slotCredit(selected,start,duration):balance(duration)<1);$('#sumDuration').textContent=valid?duration+'분':'미선택';$('#sumDate').textContent=valid&&selected?new Date(selected+'T12:00:00').toLocaleDateString('ko-KR',{month:'long',day:'numeric',weekday:'short'}):'미선택';$('#sumTime').textContent=valid&&start?start+' – '+hm(mins(start)+duration):'미선택';const repeats=syncWeekly();$('#sumPrice').textContent=valid?(editing?'추가 차감 없음':repeats+'회'):'—';$('#bookingBalance').textContent=editing?'기존 예약 · 추가 차감 없음':'';const pay=$('#pay');pay.type='submit';pay.classList.remove('buy-first');pay.onclick=null;pay.disabled=slotWatchMode||!student||!valid||busy||need||!start;const buy=$('#bookingBuyPass');buy.classList.toggle('hidden',!student||admin||!need||slotWatchMode);buy.onclick=async()=>{await openPassManager();if(student&&!admin&&!editing)purchasePassNotice()};const dateLabel=valid&&selected?new Date(selected+'T12:00:00').toLocaleDateString('ko-KR',{month:'long',day:'numeric',weekday:'short'}):'';const timeLabel=valid&&start?start:'';pay.textContent=busy?'예약 처리 중…':editing?'예약 변경하기':repeats>1?'매주 '+repeats+'회 예약하기':'예약하기'}
let bookingSuccessOwner=null;
function showBookingSuccess(payload,count,wasEdit){
 const dialog=$('#bookingSuccessDialog');
 bookingSuccessOwner=student?.id;
 $('#bookingSuccessTitle').textContent=wasEdit?'예약이 변경되었어요.':'영어로 만나요!';
 $('#bookingSuccessSubtitle').textContent=wasEdit?'변경된 수업을 확인해 주세요.':'예약이 완료되었어요.';
 $('#bookingSuccessDate').textContent=studentDateLabel(payload.date)+' · '+studentTimeRange(payload.start,hm(mins(payload.start)+payload.duration));
 const region=payload.lesson_mode==='online'?'온라인 · Google Meet':locationForDate(payload.date,payload.lesson_location)==='bangbae'?'방배역 대면 수업':'영등포구청역 대면 수업';
 $('#bookingSuccessLesson').textContent=payload.duration+'분 수업 · '+region;
 $('#bookingSuccessRepeat').hidden=!wasEdit&&count===1;
 $('#bookingSuccessRepeat').textContent=wasEdit?'추가 차감 없음':'매주 '+count+'회 예약 · 수강권 '+count+'회 사용';
 $('#bookingSuccessRefresh').hidden=true;
 dialog.hidden=false;
 dialog.scrollIntoView({block:'nearest',behavior:'instant'});
}
function clearBookingSuccess(){const panel=$('#bookingSuccessDialog');panel.hidden=true;bookingSuccessOwner=null;}
$('#bookingSuccessClose').onclick=clearBookingSuccess;
$('#bookingSuccessLearning').onclick=()=>{
 if(!student||student.id!==bookingSuccessOwner||admin){clearBookingSuccess();return}
 clearBookingSuccess();
 $('#receipt').classList.add('hidden');
 if(student.guest_trial){view('student');selectBookingPane('upcoming');}
 else{view('myLessons');selectMyLessonTab('journey');}
};
function showReceipt(text){$('#receipt').textContent=text;$('#receipt').classList.remove('hidden');window.scrollTo({top:0,behavior:'smooth'})}
function canCancel(r){return !!r?.pass_order&&['demo','paid'].includes(r.status)&&new Date(r.date+'T'+r.start+':00+09:00').getTime()>Date.now()}
function localDebit(orders,owner,n,until=Date.now()){let os=orders.filter(o=>o.student_id===owner&&Number(o.duration)===Number(n)&&activePass(o)&&projectedPassExpiry(o,until-n*60000)>=until&&o.remaining>0).sort((a,b)=>expiryMillis(a)-expiryMillis(b)||a.created-b.created);if(os.reduce((a,o)=>a+Number(o.remaining),0)<1)throw Error('예약하려면 해당 시간의 수강권 1회가 필요합니다.');let left=1,alloc=[];for(let o of os){let take=Math.min(left,Number(o.remaining));if(o.validity_weeks&&(!o.validity_start_at||o.validity_start_at*1000>Date.now())){o.expires_at=projectedPassExpiry(o,until-n*60000)/1000;o.validity_start_at=o.expires_at-o.validity_weeks*7*86400;}o.remaining-=take;left-=take;alloc.push([o.id,take]);if(!left)break}return alloc}
function localRefund(orders,x,fraction){let left=fraction;for(let [id,used] of x.pass_allocations||[[x.pass_order,1]]){let amount=Math.min(left,used);if(!amount)break;let o=orders.find(o=>o.id===id&&o.student_id===x.student_id&&Number(o.duration)===Number(x.duration)&&['paid','demo'].includes(o.status));if(!o||Number(o.remaining)+amount>Number(o.quantity))throw Error('수강권 잔여 횟수를 확인해 주세요.');o.remaining=Number(o.remaining)+amount;left-=amount}if(left)throw Error('수강권 잔여 횟수를 확인해 주세요.')}
function canChange(r){return !!r.pass_order&&['demo','paid'].includes(r.status)&&new Date(r.date+'T'+r.start+':00+09:00').getTime()-Date.now()>=48*3600000}
function resetEdit(){editing=null;$('#bookingForm').elements.lesson_mode.value='in_person';if(!lessonDurations().includes(duration))duration=50;start='';$('#editNotice').classList.add('hidden');renderDur();summary()}
$('#bookingForm').onsubmit=async e=>{e.preventDefault();if(slotWatchMode||!student||!lessonDurations().includes(duration)||!start||busy)return;if(!editing&&!slotCredit(selected,start,duration)){$('#error').textContent='수강권을 먼저 구매해 주세요';purchasePassNotice();return;}let count=weeklyCount();if(!editing&&count>weeklyMax()){$('#error').textContent='잔여 수강권 또는 유효기간을 확인해 주세요. 예약은 진행되지 않았습니다.';if(balance(duration)<count||weeklyPlan().some(x=>x.status==='유효기간 초과'))shortagePassNotice();summary();return;}busy=true;summary();$('#error').textContent='';let details=Object.fromEntries(new FormData(e.target));Object.assign(details,locationSelection(details.lesson_mode));let payload={lesson_mode:details.lesson_mode,lesson_location:details.lesson_location,repeat_count:count,focus:details.focus==='기타 (직접입력)'?String(details.customFocus||'').trim():details.focus,date:selected,start,duration};try{let wasEdit=!!editing,confirmedStart=start;if(editing){if(local){let rows=load(),r=rows.find(r=>r.id===editing.id&&r.student_id===student.id);if(!r||!canChange(r))throw Error('Changes require at least 48 hours’ notice.');if(!available(selected,duration,rows.filter(x=>x.id!==r.id)).includes(start))throw Error('이미 예약되었거나 이용할 수 없는 시간입니다.');if(r.lesson_mode!==details.lesson_mode||r.date!==selected||r.start!==start)r.meeting_url='';Object.assign(r,{date:selected,start,end:hm(mins(start)+duration),lesson_mode:details.lesson_mode,lesson_location:details.lesson_mode==='online'?'online':locationForDate(selected,details.lesson_location)});save(rows)}else await api('student/change',{id:editing.id,action:'reschedule',date:selected,start,lesson_mode:details.lesson_mode,lesson_location:details.lesson_location});resetEdit()}else if(local){let rows=load(),orders=allOrders();for(let i=0;i<count;i++){let d=weeklyDate(selected,i);if(!available(d,duration,rows).includes(start))throw Error(d+' '+start+' 예약이 불가능합니다. 예약은 진행되지 않았습니다.');let alloc=localDebit(orders,student.id,duration,new Date(d+'T'+start+':00+09:00').getTime()+duration*60000);rows.push({id:crypto.randomUUID(),...payload,date:d,lesson_location:payload.lesson_mode==='online'?'online':locationForDate(d,payload.lesson_location),name:student.name,email:student.email,phone:student.phone,student_id:student.id,end:hm(mins(start)+duration),amount:0,status:'demo',pass_order:alloc[0][0],pass_allocations:alloc})}saveOrders(orders);save(rows)}else {const booked=await api('book',payload);if(!config.review&&!config.test&&booked.status==='paid'){const region=payload.lesson_mode==='online'?'online':locationForDate(payload.date,payload.lesson_location);const info={duration:payload.duration,lesson_count:booked.count,lesson_mode:payload.lesson_mode,lesson_location:region};window.blissfulAnalytics?.send('lesson_booked',info);if(booked.trial_count>0)window.blissfulAnalytics?.send('trial_booked',{...info,lesson_count:booked.trial_count});}}$('#receipt').classList.add('hidden');$('#weeklyRepeat').checked=false;start='';e.target.reset();syncCustomFocus();showBookingSuccess(payload,count,wasEdit);try{await loadPasses();await loadHistory();renderSlots()}catch(refreshError){if(!$('#bookingSuccessDialog').hidden)$('#bookingSuccessRefresh').hidden=false;}}catch(err){$('#error').textContent=err.message;if(/수강권이 부족하거나 수업일에 유효하지 않습니다|You need one full matching pass to book/i.test(err.message))purchasePassNotice();renderSlots()}finally{busy=false;summary()}};
function lessonDurations(){if(student?.guest_trial&&!editing)return [50];if(editing)return [Number(editing.duration)];return [25,50,100]}
function slotCredit(d,t,n){return passOrders.filter(r=>Number(r.duration)===Number(n)&&activePass(r)&&projectedPassExpiry(r,new Date(d+'T'+t+':00+09:00').getTime())>=new Date(d+'T'+t+':00+09:00').getTime()+n*60000).reduce((a,r)=>a+Number(r.remaining),0)>=1}
function make(tag,cls,text){let e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e}
function renderBalances(el){el.replaceChildren();let durations=[...new Set([25,50,100,...passOrders.filter(r=>activePass(r)&&Number(r.remaining)>0).map(r=>Number(r.duration))])].filter(n=>Number.isFinite(n)&&n>0).sort((a,b)=>a-b);for(let n of durations){let count=balance(n),chip=make('span','booking-pass-chip pass-'+n+(count<1?' no-credit':''));chip.append(make('span','booking-pass-duration',n+'분'),make('span','booking-pass-quantity',String(count)+'회'));chip.setAttribute('aria-label',n+'분 잔여 수강권 '+count+'회');el.append(chip)}}
function tossEnabled(){return !local&&config.checkoutEnabled===true&&!config.demo&&!!config.clientKey}
function bankEnabled(){return !local&&config.bankTransferEnabled===true&&!config.review&&!!config.bankAccount}
function bankAutoEnabled(){return bankEnabled()&&config.bankAutoEnabled===true}
function cardRequestEnabled(){return !local&&config.cardRequestEnabled===true&&!config.review&&!cartItem?.bankTest}
function cardSelected(){return cardRequestEnabled()&&$('#paymentChoice').value==='card'}
function bankSelected(){return bankEnabled()&&(cartItem?.bankTest||$('#paymentChoice').value==='bank'||(!cardSelected()&&!tossEnabled()))}
function paymentsEnabled(){return cartItem?.bankTest?bankEnabled():tossEnabled()||bankEnabled()||cardRequestEnabled()}
function checkoutPendingBankOrder(){
 return student&&!admin&&passOrdersOwner===student.id?passOrders.find(o=>o.payment_method==='bank'&&o.status==='bank_pending'):null;
}
function renderCheckoutExistingBankOrder(){
 const box=$('#checkoutExistingBankOrder');if(!box)return;
 const order=bankSelected()&&cartItem?checkoutPendingBankOrder():null;
 box.hidden=!order;box.replaceChildren();if(!order)return;
 const requested=!!order.bank_cancel_requested_at;
 box.append(make('h3','','기존 주문 확인 및 변경'),make('p','','기존 주문: '+itemName({n:order.duration,q:order.quantity,bankTest:Number(order.amount)===1})+' · '+fmt(order.amount)));
 box.append(make('p','tiny',requested?'기존 취소 요청이 있습니다. 주문 삭제를 누르면 즉시 취소됩니다. 이미 결제하셨다면 고객센터로 문의해 주세요.':'기존 주문을 바로 삭제하고 새 주문을 접수할 수 있습니다. 같은 금액과 입금자명으로도 재주문할 수 있습니다. 현재 장바구니는 유지됩니다.'));
 const actions=make('div','checkout-existing-actions');
 actions.append(button('기존 주문 보기','secondary',()=>{rememberBankOrder(order,{n:order.duration,q:order.quantity});view('orderReceived')}));
 if(!local){const change=button('기존 주문 삭제','secondary',async()=>{change.disabled=true;await deletePendingBankOrder(order);if(currentStudioView==='checkout')renderCheckoutExistingBankOrder();});change.disabled=bundleBusy||bankCancelBusy;actions.append(change);}
 const refresh=button('상태 새로고침','link',async()=>{refresh.disabled=true;try{await loadPasses()}catch(e){$('#checkoutError').textContent=e.message||'주문 상태를 확인하지 못했습니다.'}finally{refresh.disabled=false;}});actions.append(refresh);box.append(actions);
}
function syncPaymentAvailability(){const enabled=paymentsEnabled();$('#cashReceiptFields').classList.toggle('hidden',!config.cashReceiptEnabled||!bankSelected());$('#bankCheckout').classList.toggle('hidden',!bankEnabled()&&!cardRequestEnabled());const choice=$('#paymentChoice');choice.querySelector('[value="bank"]').disabled=!bankEnabled();choice.querySelector('[value="card"]').disabled=!cardRequestEnabled();choice.querySelector('[value="toss"]').disabled=!tossEnabled()||!!cartItem?.bankTest;if(cartItem?.bankTest&&bankEnabled())choice.value='bank';else if(choice.selectedOptions[0]?.disabled)choice.value=bankEnabled()?'bank':cardRequestEnabled()?'card':'toss';$('#cardCheckoutGuide').hidden=!cardSelected();$('#bankCheckoutFields').classList.toggle('hidden',!bankSelected());for(const el of document.querySelectorAll('#bankCheckoutFields .bank-account-display,#bankCheckoutFields .bank-amount-row'))el.classList.toggle('hidden',bankAutoEnabled());$('#bankAccountInfo').textContent=bankEnabled()?[config.bankAccount.bank,config.bankAccount.account,'예금주 '+config.bankAccount.holder].join(' · '):'';$('#paymentChoiceLabel').classList.toggle('hidden',!!cartItem?.bankTest);$('#bankPendingNotice').textContent='주문을 먼저 접수하시면 입금 계좌와 금액을 안내해 드립니다.';$('#bankPendingNotice').classList.toggle('hidden',!bankEnabled()||(!bankAutoEnabled()&&tossEnabled()));const help=$('#bankCheckoutHelp');if(help)help.textContent='실제 송금할 입금자명을 입력하고 주문을 접수해 주세요.';$('#bankAmount').textContent=fmt(cartItem?itemPrice(cartItem):0);$('#copyBankAccount').disabled=!bankEnabled();$('#copyBankAmount').disabled=!cartItem;$('#checkoutPay').textContent=cardSelected()?'카드결제 주문 접수하기':bankSelected()?'주문 접수하기':(config.test?'테스트 결제하기 ':'결제하기 ')+fmt(cartItem?itemPrice(cartItem):0);$('#buyBundle').disabled=bundleBusy;$('#checkoutPay').disabled=!enabled||bundleBusy||!cartItem;$('#checkoutUnavailable').classList.toggle('hidden',enabled);$('#checkoutBack').disabled=bundleBusy;$('#paymentUnavailable').classList.toggle('hidden',enabled);$('#homeTrial').disabled=!hasBookableTrial();$('#homeTrial').title='';renderCheckoutExistingBankOrder();}
$('#paymentChoice').onchange=syncPaymentAvailability;
async function copyBankValue(value){const status=$('#bankCopyStatus');try{await navigator.clipboard.writeText(String(value));status.textContent='복사했습니다.';}catch(e){status.textContent='자동 복사가 되지 않았습니다. 표시된 정보를 직접 복사해 주세요.';}}
$('#copyBankAccount').onclick=()=>{if(bankEnabled())copyBankValue(config.bankAccount.account)};$('#copyBankAmount').onclick=()=>{if(cartItem&&bankSelected())copyBankValue(itemPrice(cartItem))};
function renderPasses(){const pending=passOrdersOwner===student?.id&&student?passOrders.find(o=>o.payment_method==='bank'&&o.status==='bank_pending'&&Number(o.bank_auto)===1):null;const resume=$('#resumeBankOrder');if(resume){resume.hidden=!pending;resume.onclick=pending?()=>{rememberBankOrder(pending,{n:pending.duration,q:pending.quantity});view('orderReceived')}:null;}const test=$('#buyBankTestPass'),testOptions=$('#bankTestPassOptions');if(test&&testOptions){testOptions.hidden=!student?.bank_test_allowed||!!student?.guest_trial||!!admin;test.disabled=!bankEnabled()||bundleBusy;}syncPaymentAvailability();syncTrialAvailability();renderBalances($('#passBalances'));renderPurchaseHistory();bundleTotal()}

let historyPage=1,historyOwner=null,guestHistoryIntent=false;
function historyYear(r){let t=Number(r.created);if(!Number.isFinite(t)||t<=0)return 'unknown';return new Intl.DateTimeFormat('en',{timeZone:'Asia/Seoul',year:'numeric'}).format(new Date(t<1e12?t*1000:t));}
function placePurchaseHistory(){const guest=!!student?.guest_trial,slot=$(guest?'#guestHistorySlot':'#profileHistorySlot'),card=$('#passHistoryCard');if(card.parentElement!==slot)slot.append(card);$('#guestHistorySlot').classList.toggle('hidden',!guest);$('#purchaseHistoryLink').classList.toggle('hidden',guest);$('#passes').classList.toggle('guest-history-mode',guest);}
function renderPurchaseHistory(){placePurchaseHistory();renderStudentManualReceipts();renderStudentManualTransactions();const select=$('#historyYear'),owner=student?.id||null;if(historyOwner!==owner){historyOwner=owner;historyPage=1;select.value='all';}const old=select.value||'all',orders=(student?passOrders:[]).slice().sort((a,b)=>Number(b.created)-Number(a.created)),years=[...new Set(orders.map(historyYear))].sort((a,b)=>b.localeCompare(a));select.replaceChildren(new Option('전체','all'));for(const y of years)select.add(new Option(y==='unknown'?'날짜 미기록':y+'년',y));select.value=years.includes(old)?old:'all';const filtered=select.value==='all'?orders:orders.filter(r=>historyYear(r)===select.value);const total=Math.max(1,Math.ceil(filtered.length/5));historyPage=Math.max(1,Math.min(historyPage,total));const start=(historyPage-1)*5;renderOrders($('#passOrders'),filtered.slice(start,start+5));if(!filtered.length&&orders.length)$('#passOrders').textContent='선택한 연도의 충전 내역이 없습니다.';$('#historyPagination').classList.toggle('hidden',!filtered.length);$('#historyCount').textContent=filtered.length?`총 ${filtered.length}건 · ${start+1}–${Math.min(start+5,filtered.length)}건`:' ';const nav=$('#historyPages');nav.replaceChildren();function add(label,page,disabled=false,current=false){const b=button(label,'secondary'+(current?' active':''),()=>{historyPage=page;renderPurchaseHistory()});b.disabled=disabled||current;if(current)b.setAttribute('aria-current','page');nav.append(b);}if(total>1){add('‹ 이전',historyPage-1,historyPage===1);let pages=[...new Set([1,total,historyPage-1,historyPage,historyPage+1].filter(n=>n>=1&&n<=total))].sort((a,b)=>a-b);let prev=0;for(const n of pages){if(prev&&n-prev>1)nav.append(make('span','tiny','…'));add(String(n),n,false,n===historyPage);prev=n;}add('다음 ›',historyPage+1,historyPage===total);}}
$('#historyYear').onchange=()=>{historyPage=1;renderPurchaseHistory()};
$('#purchaseHistoryLink').onclick=()=>view('purchaseHistory');
function orderDate(r){let t=Number(r.created);if(!Number.isFinite(t)||t<=0)return '기록 없음';return new Date(t<1e12?t*1000:t).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',year:'numeric',month:'long',day:'numeric',hour:'numeric',minute:'2-digit',hour12:true})}
function receiptOrderDate(r){const t=Number(r.created);if(!Number.isFinite(t)||t<=0)return '기록 없음';const date=new Date(t<1e12?t*1000:t);if(!Number.isFinite(date.getTime()))return '기록 없음';const parts=Object.fromEntries(new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).formatToParts(date).map(p=>[p.type,p.value]));return `${parts.year}년 ${parts.month}월 ${parts.day}일 ${parts.hour}:${parts.minute}`;}
function receiptDisplayNumber(order){if(order.display_number)return order.display_number;const raw=String(order.id||'');const match=raw.match(/^(?:bank|bundle)_([a-f0-9]{32})$/i);return match?'BES-'+match[1].slice(-12).toUpperCase():raw;}
function receiptPaymentMethod(r){if(r.payment_method==='bank')return '계좌이체';const method=String(r.payment_detail||'').trim();return ({Card:'카드결제','Bank transfer':'계좌이체','Virtual account':'가상계좌','Mobile phone':'휴대폰결제','Easy pay':'간편결제',카드:'카드결제',계좌이체:'계좌이체',가상계좌:'가상계좌',휴대폰:'휴대폰결제',간편결제:'간편결제'})[method]||(method&&method!=='Unknown'?method:'결제수단 기록 없음');}
// Listed lesson prices are VAT-inclusive. Round the supply value to whole won
// and derive tax as the remainder so the two lines always sum to payment.
function appendReceiptIssuer(el,issuer){
 const contacts=[{label:'카카오톡',value:'blissful_English'},{label:'인스타그램',value:'@blissful_studio_190'}];
 const entries=[...issuer,...contacts.filter(c=>!issuer.some(v=>v.label===c.label&&v.value))];
 for(const group of [['상호명','사업자등록번호'],['사업장 주소'],['전화번호','이메일'],['카카오톡','인스타그램']]){
  const line=group.map(label=>entries.find(v=>v.label===label&&v.value)).filter(Boolean).map(v=>v.label+' '+v.value).join(' · ');
  if(line)el.append(make('p','receipt-issuer',line));
 }
}
function appendReceiptVat(el,amount){
 const total=Number(amount);
 if(!Number.isSafeInteger(total)||total<0)return;
 const supply=Math.round(total*10/11),vat=total-supply;
 for(const [label,value] of [['공급가액',supply],['부가세 (10%)',vat]]){
  const line=make('div','receipt-line receipt-tax-line');line.append(make('span','',label),make('b','',fmt(value)));el.append(line);
 }
}
function initReceiptBody(el,title,amount,order=false){
 el.replaceChildren();el.classList.remove('receipt-rendered');if(order)el.classList.remove('study-certificate');el.classList.add('compact-purchase-receipt');
 const logo=make('img','receipt-wordmark receipt-site-banner');logo.src='/static/top-banner.webp';logo.alt='Blissful English Studio';logo.width=2048;logo.height=240;if(order)logo.loading='eager';
 el.append(logo,make('h1','',title));
 const total=make('div','receipt-line receipt-total');total.append(make('span','','총 결제금액'),make('b','',amount));el.append(total);
}
function appendReceiptField(el,label,value){const line=make('div','receipt-line');line.append(make('span','',label),make('b','',value));el.append(line)}
function buildOrderReceipt(id,el){
 if(!student)return;let r=passOrders.find(o=>o.id===id);if(!r||!r.amount||!['demo','paid'].includes(r.status))return;
 let sample=r.status==='demo'||r.payment_live===0||(r.payment_live!==1&&(config.demo||config.test));
 initReceiptBody(el,sample?'테스트 영수증 — 실제 결제 없음':'영수증 · Payment Receipt',sample?'₩0 (테스트)':fmt(r.amount),true);
 const business=Array.isArray(config.business)?config.business:[];
 appendReceiptVat(el,sample?0:r.amount);
 const fields=[[r.paid_at?'결제 확인일시':'주문일시',receiptOrderDate({created:r.paid_at||r.created})],['구매자',student.name],['구매 항목',Number(r.amount)===1?'1원 결제 테스트 수강권 ('+r.duration+'분 × '+r.quantity+'회 · 실제 수업 예약 불가)':'영어 수업 '+r.duration+'분 × '+r.quantity+'회'],['결제수단',receiptPaymentMethod(r)],['주문번호',receiptDisplayNumber(r)]];
 for(const [label,value] of fields){appendReceiptField(el,label,value)}
 appendReceiptIssuer(el,business);
 el.append(make('p','receipt-notice',sample?'테스트용이며 결제 증빙으로 사용할 수 없습니다.':Number(r.amount)===1?'실제 1원 결제 확인용 · 실제 수업 예약 불가':'위 금액을 정히 영수하였습니다.'));
 return true
}
let previewOrderId=null,receiptPreviewEpoch=0;
async function storedOrderReceipt(id,el,owner){const order=passOrders.find(o=>o.id===id);if(!order||student?.id!==owner||admin)return false;const sample=local||order.status==='demo'||order.payment_live===0||(order.payment_live!==1&&(config.demo||config.test));if(sample)return buildOrderReceipt(id,el);const out=await api('student/order-receipts',{id});if(student?.id!==owner||admin)return false;buildManualReceipt(out.receipt,el);return true;}
async function viewOrderReceipt(id){
 const el=$('#receiptPreviewBody'),dialog=$('#receiptPreviewDialog'),owner=student?.id;
 const epoch=++receiptPreviewEpoch;
 try{
  const scratch=make('article','receipt-preview-body');if(!await storedOrderReceipt(id,scratch,owner)||epoch!==receiptPreviewEpoch||student?.id!==owner||admin)return;
  el.replaceChildren(...scratch.childNodes);el.classList.remove('receipt-rendered','study-certificate');el.classList.add('compact-purchase-receipt');previewOrderId=id;
  if(!dialog.open)dialog.showModal();
  const canvas=await renderReceiptCanvas(el);
  if(epoch!==receiptPreviewEpoch||student?.id!==owner||previewOrderId!==id||!dialog.open||admin)return;
  el.append(canvas);el.classList.add('receipt-rendered');
 }catch(e){if(epoch===receiptPreviewEpoch&&student?.id===owner&&!admin)alert(e.message||'영수증을 불러오지 못했습니다.');console.warn('Receipt preview rendering failed',e);}
}
function receiptFilename(order){const name=[student?.english_first_name,student?.english_last_name].filter(Boolean).join('').replace(/[^\p{L}\p{N}'-]/gu,'')||'Student';const stamp=Number(order?.paid_at||order?.created);let day=today();if(Number.isFinite(stamp)&&stamp>0){const p=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(stamp<1e12?stamp*1000:stamp)).map(x=>[x.type,x.value]));day=p.year+'-'+p.month+'-'+p.day;}return name+'-'+day+'-receipt.pdf';}
function buildManualReceipt(r,el,preview=false){
 initReceiptBody(el,'영수증 · Payment Receipt',fmt(r.amount));
 appendReceiptVat(el,r.amount);
 const day=String(r.paid_on||'');
 for(const [label,value] of [['결제일',day],['구매자',r.buyer],['구매 항목',r.item],['결제수단',r.method],...(r.order_number?[['주문번호',r.order_number]]:[]),['영수증 번호',r.id||'발행 시 부여'],['발행일',r.issued_at?receiptOrderDate({created:r.issued_at}):'발행 시 확정']]){appendReceiptField(el,label,value)}
 let issuer=Array.isArray(config.business)?config.business:[];if(r.issuer){try{issuer=JSON.parse(r.issuer)}catch{}}
 for(const label of ['전화번호','사업장 주소','이메일']){if(!issuer.some(v=>v.label===label&&v.value)){const field=(config.business||[]).find(v=>v.label===label&&v.value);if(field)issuer=[...issuer.filter(v=>v.label!==label),field];}}
 appendReceiptIssuer(el,issuer);
 el.append(make('p','receipt-notice',preview?'미리보기 · 아직 발행되지 않았습니다.':r.voided_at?'발행 취소된 영수증 · 보관용':r.order_id&&Number(r.amount)===1?'실제 1원 결제 확인용 · 실제 수업 예약 불가':'위 금액을 정히 영수하였습니다.'));
}
async function downloadReceiptPDF(el,filename,allowed){
 if(!allowed())return;
 const cv=await renderReceiptCanvas(el);
 const jpeg=await new Promise((resolve,reject)=>cv.toBlob(b=>b?resolve(b):reject(Error('PDF image export failed')),'image/jpeg',.97));
 const blob=receiptPdfBlob(new Uint8Array(await jpeg.arrayBuffer()),cv.width,cv.height);
 if(!allowed())return;
 const url=URL.createObjectURL(blob),link=document.createElement('a');link.href=url;link.download=filename;document.body.append(link);link.click();link.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
}
async function downloadManualReceipt(r,el,identity){
 return downloadReceiptPDF(el,r.id+'-receipt.pdf',()=>qaIdentity()===identity);
}
async function showManualReceiptCanvas(article){
 const marker=article.firstElementChild;try{const canvas=await renderReceiptCanvas(article);if(article.firstElementChild!==marker||article.hidden||!article.isConnected)return;article.append(canvas);article.classList.add('receipt-rendered');}catch(e){console.warn('Manual receipt preview rendering failed',e)}
}
function viewManualReceipt(r){
 const identity=qaIdentity();if(!identity||(r.voided_at&&!admin))return;
 let d=$('#manualReceiptViewDialog');if(!d){d=make('dialog');d.id='manualReceiptViewDialog';d.setAttribute('aria-label','수동 발행 영수증');document.body.append(d)}
 d.replaceChildren();const head=make('div','month');head.append(make('h2','','영수증'),button('닫기','secondary',()=>d.close()));const article=make('article','receipt-preview-body');buildManualReceipt(r,article);
 const status=make('p','message');status.setAttribute('role','status');
 const save=button('PDF 저장','primary',async()=>{if(qaIdentity()!==identity)return;save.disabled=true;try{await downloadManualReceipt(r,article,identity)}catch(e){status.textContent='PDF를 생성하지 못했습니다. 다시 시도해 주세요.'}finally{save.disabled=false}});
 d.append(head,article,save,status);if(!d.open)d.showModal();void showManualReceiptCanvas(article);
}
function renderStudentManualTransactions(){
 let host=$('#studentManualTransactions');if(!host){host=make('section');host.id='studentManualTransactions';$('#passHistoryCard').append(host)}
 host.replaceChildren();const rows=student&&!admin&&passOrdersOwner===student.id?studentManualTransactions:[];
 host.hidden=!rows.length;if(!rows.length)return;
 host.append(make('h3','','수동 등록 결제 및 환불 내역'));
 for(const r of rows)host.append(acctRow(r.day+' · '+r.description,r.method+' · '+(r.kind==='refund'?'환불':'결제'),fmt(r.kind==='refund'?-r.amount:r.amount)));
}
function renderStudentManualReceipts(){
 let host=$('#studentManualReceipts');if(!host){host=make('section');host.id='studentManualReceipts';$('#passHistoryCard').append(host)}
 host.replaceChildren();const rows=student&&!admin&&passOrdersOwner===student.id?manualPaymentReceipts:[];host.hidden=!rows.length;if(!rows.length)return;
 host.append(make('h3','','별도 발행 영수증'));
 for(const r of rows){const row=make('div','admin-row'),info=make('div');info.append(make('b','',r.item),make('p','tiny',r.paid_on+' · '+fmt(r.amount)));row.append(info,button('영수증 보기','secondary',()=>viewManualReceipt(r)));host.append(row)}
}
function openManualReceiptManager(owner){
 if(!admin||student||local||config.review||!owner?.id)return;
 let d=$('#manualReceiptDialog');if(!d){d=make('dialog');d.id='manualReceiptDialog';d.setAttribute('aria-labelledby','manualReceiptHeading');document.body.append(d)}
 d.replaceChildren();const head=make('div','month'),heading=make('h2','','영수증 발행 및 보관 내역');heading.id='manualReceiptHeading';head.append(heading,button('닫기','secondary',()=>d.close()));d.append(head,make('p','tiny','수납 확인용 영수증입니다. 수강권을 지급하거나 매출을 중복 기록하지 않으며 국세청 현금영수증은 별도입니다.'));
 const f=make('form'),fields={};
 function field(label,name,type,value,max){const l=make('label','',label),input=make('input');input.type=type;input.name=name;input.value=value||'';input.required=true;if(max)input.maxLength=max;l.append(input);f.append(l);fields[name]=input;return input}
 field('구매자','buyer','text',owner.name||'',100);const paid=field('결제일','paid_on','date',today());paid.max=today();const itemLabel=make('label','','구매 수강권'),itemChoice=make('select');itemChoice.name='item_choice';itemChoice.required=true;itemChoice.append(new Option('수강권 선택',''));const addBundle=(group,name,price)=>{const option=new Option(name+' · '+fmt(price),name);option.dataset.price=String(price);group.append(option)};addBundle(itemChoice,'50분 체험 수업',24000);
 for(const [minutes,quantities] of Object.entries(bundlePrices)){const group=make('optgroup');group.label=minutes+'분 수강권';for(const [quantity,price] of Object.entries(quantities)){addBundle(group,minutes+'분 수강권 × '+quantity+'회',price)}itemChoice.append(group)}
 itemChoice.append(new Option('기타 (직접 입력)','custom'));itemLabel.append(itemChoice);f.append(itemLabel);
 const customItem=field('기타 구매 항목','item','text','',160),customLabel=customItem.parentElement;
 const amount=field('결제금액 (원)','amount','number','');amount.min='1';amount.max='100000000';amount.step='1';
 const syncItem=(fillPrice=false)=>{const custom=itemChoice.value==='custom';customLabel.hidden=!custom;customLabel.classList.toggle('hidden',!custom);customItem.disabled=!custom;customItem.required=custom;if(!custom)customItem.value='';if(fillPrice)amount.value=itemChoice.selectedOptions[0]?.dataset.price||'';};
 itemChoice.addEventListener('change',()=>{syncItem(true);preview.hidden=true;confirmBox.checked=false;});syncItem();
 f.append(make('p','tiny','선택한 수강권의 결제금액이 자동 입력됩니다. 실제 수납 금액에 맞게 수정할 수 있습니다.'));
 const methodLabel=make('label','','결제수단'),method=make('select');for(const m of ['계좌이체','카드결제','현금','기타'])method.append(new Option(m,m));methodLabel.append(method);f.append(methodLabel);
 const confirmLabel=make('label','check'),confirmBox=make('input');confirmBox.type='checkbox';confirmBox.required=true;confirmLabel.append(confirmBox,document.createTextNode('실제 수납된 금액과 내용을 확인했습니다.'));f.append(confirmLabel);
 const status=make('p','message');status.setAttribute('role','status');const preview=make('article','receipt-preview-body');preview.hidden=true;
 const actions=make('div','board-actions'),issue=make('button','primary','영수증 발행');issue.type='submit';
 let requestId=crypto.randomUUID();const identity=qaIdentity(),valid=()=>d.open&&admin&&!student&&qaIdentity()===identity&&d.contains(f);
 const value=()=>({owner:owner.id,buyer:fields.buyer.value.trim(),paid_on:paid.value,item:itemChoice.value==='custom'?customItem.value.trim():itemChoice.value,amount:Number(amount.value),method:method.value,confirmed:confirmBox.checked,request_id:requestId});
 const previewButton=button('미리보기','secondary',()=>{if(!fields.buyer.reportValidity()||!paid.reportValidity()||!itemChoice.reportValidity()||(!customItem.disabled&&!customItem.reportValidity())||!amount.reportValidity())return;buildManualReceipt(value(),preview,true);preview.hidden=false;void showManualReceiptCanvas(preview)});
 actions.append(previewButton,issue);f.append(actions,status,preview);d.append(f);
 const list=make('div','manual-receipt-list');d.append(list);
 function paint(rows){if(!valid())return;list.replaceChildren(make('h3','','전체 영수증 발행 내역'));if(!rows.length)list.append(make('p','tiny','아직 발행한 영수증이 없습니다.'));for(const r of rows){const row=make('div','admin-row'),info=make('div');info.append(make('b','',r.item),make('p','tiny',r.paid_on+' · '+fmt(r.amount)+(r.voided_at?' · 발행 취소':'')));row.append(info,button('보기 / PDF','secondary',()=>viewManualReceipt(r)));if(!r.voided_at&&!r.order_id){const cancel=button('발행 취소','secondary',async()=>{if(!valid()||!confirm('이 영수증의 발행을 취소할까요? 결제나 수강권에는 영향이 없습니다.'))return;cancel.disabled=true;try{const out=await api('admin/manual-receipts',{owner:owner.id,action:'void',id:r.id});paint(out.receipts);status.textContent='영수증 발행이 취소되었어요.'}catch(e){if(valid())status.textContent=e.message}finally{cancel.disabled=false}});row.append(cancel)}list.append(row)}}
 f.addEventListener('input',()=>{preview.hidden=true;});
 f.onsubmit=async e=>{e.preventDefault();if(!valid())return;issue.disabled=true;status.textContent='';try{const out=await api('admin/manual-receipts',value());if(!valid())return;paint(out.receipts);f.reset();syncItem();fields.buyer.value=owner.name||'';paid.value=today();requestId=crypto.randomUUID();preview.hidden=true;status.textContent='영수증이 발행되었어요. 학생 구매내역에서도 확인할 수 있습니다.'}catch(err){if(valid())status.textContent=err.message}finally{issue.disabled=false}};
 if(!d.open)d.showModal();api('admin/manual-receipts?owner='+encodeURIComponent(owner.id)).then(out=>paint(out.receipts)).catch(e=>{if(valid())status.textContent=e.message});
}
const RECEIPT_A4_WIDTH=210*72/25.4,RECEIPT_A4_HEIGHT=297*72/25.4;
function receiptPdfBlob(image,width,height){
 const enc=new TextEncoder(),parts=[],offsets=[0];let size=0;
 function add(value){const bytes=typeof value==='string'?enc.encode(value):value;parts.push(bytes);size+=bytes.length;}
 function obj(n,body){offsets[n]=size;add(n+' 0 obj\n');add(body);add('\nendobj\n');}
 add('%PDF-1.4\n');
 obj(1,'<< /Type /Catalog /Pages 2 0 R >>');
 obj(2,'<< /Type /Pages /Kids [3 0 R] /Count 1 >>');
 obj(3,'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 '+RECEIPT_A4_WIDTH.toFixed(5)+' '+RECEIPT_A4_HEIGHT.toFixed(5)+'] /Resources << /XObject << /Receipt 4 0 R >> >> /Contents 5 0 R >>');
 offsets[4]=size;add('4 0 obj\n<< /Type /XObject /Subtype /Image /Width '+width+' /Height '+height+' /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length '+image.length+' >>\nstream\n');add(image);add('\nendstream\nendobj\n');
 const paint='q\n'+RECEIPT_A4_WIDTH.toFixed(5)+' 0 0 '+RECEIPT_A4_HEIGHT.toFixed(5)+' 0 0 cm\n/Receipt Do\nQ\n';obj(5,'<< /Length '+enc.encode(paint).length+' >>\nstream\n'+paint+'endstream');
 const xref=size;add('xref\n0 6\n0000000000 65535 f \n');for(let i=1;i<=5;i++)add(String(offsets[i]).padStart(10,'0')+' 00000 n \n');add('trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n'+xref+'\n%%EOF\n');
 return new Blob(parts,{type:'application/pdf'});
}
async function renderReceiptCanvas(el){
 try{await el.querySelector('.receipt-wordmark').decode()}catch{}
 if(document.fonts?.ready)await document.fonts.ready;
 const W=RECEIPT_A4_WIDTH,H=RECEIPT_A4_HEIGHT,cv=document.createElement('canvas'),scale=3;
 cv.width=Math.round(W*scale);cv.height=Math.round(H*scale);cv.className='receipt-a4-canvas';cv.setAttribute('aria-hidden','true');
 const g=cv.getContext('2d');if(!g)throw Error('PDF canvas unavailable');
 g.scale(cv.width/W,cv.height/H);g.fillStyle='#fff';g.fillRect(0,0,W,H);
 const left=58,right=W-58,w=right-left,center=W/2;
 const font=(n,bold=false)=>{g.font=(bold?'600 ':'400 ')+n+'px "Noto Sans KR","Malgun Gothic","Apple SD Gothic Neo",Arial,sans-serif';};
 const text=(s,x,y,n=11,color='#39323d',align='left',bold=false)=>{font(n,bold);g.fillStyle=color;g.textAlign=align;g.textBaseline='top';g.fillText(String(s??''),x,y);};
 const wrap=(s,max)=>{const lines=[];let line='';for(const ch of Array.from(String(s??''))){if(line&&g.measureText(line+ch).width>max){lines.push(line);line=ch;}else line+=ch;}if(line)lines.push(line);return lines.length?lines:[''];};
 const rule=(y,color='#e3dce8')=>{g.strokeStyle=color;g.lineWidth=.65;g.beginPath();g.moveTo(left,y);g.lineTo(right,y);g.stroke();};
 const logo=el.querySelector('.receipt-wordmark');
 let y=65;
 if(logo?.naturalWidth){const k=Math.min(w/logo.naturalWidth,82/logo.naturalHeight),lw=logo.naturalWidth*k,lh=logo.naturalHeight*k;g.drawImage(logo,center-lw/2,y,lw,lh);y+=lh+20;}else{text('Blissful English Studio',center,y,16,'#503264','center',true);y+=34;}
 const heading=el.querySelector('h1').textContent;
 const headingFont='400 20px Georgia,"Gowun Dodum","Times New Roman","Malgun Gothic",serif';
 try{if(document.fonts?.load)await document.fonts.load('400 20px "Gowun Dodum"',heading)}catch{}
 g.font=headingFont;g.fillStyle='#503264';g.textAlign='center';g.textBaseline='top';g.fillText(heading,center,y);y+=43;
 const total=el.querySelector('.receipt-total');g.fillStyle='#eee7f5';g.fillRect(left,y,w,60);text(total.firstElementChild.textContent,left+17,y+23,11,'#665575');text(total.lastElementChild.textContent,right-17,y+17,23,'#503264','right');y+=76;
 const rows=[...el.querySelectorAll('.receipt-line:not(.receipt-total)')];
 const footerRows=[...el.querySelectorAll('.receipt-issuer,.receipt-notice')];
 font(9);const footerLines=footerRows.map(row=>wrap(row.textContent,w));
 const footerHeight=footerLines.reduce((n,lines)=>n+lines.length*14+5,0);
 const footerLimit=H-58-footerHeight;
 let footerY=footerLimit;
 let rowFont=12,rowHeight=46,lineHeight=18,prepared;
 for(;;){
  font(rowFont);prepared=rows.map(row=>({label:row.firstElementChild.textContent,lines:wrap(row.lastElementChild.textContent,w-145)}));
  const height=prepared.reduce((sum,row)=>sum+Math.max(rowHeight,row.lines.length*lineHeight+22),0);
  if(y+height<=footerY-25)break;
  if(rowFont<=9)throw Error('Receipt too long for one page');
  rowFont--;rowHeight-=5;lineHeight-=1;
 }
 for(const row of prepared){
  const h=Math.max(rowHeight,row.lines.length*lineHeight+22),top=y+(h-row.lines.length*lineHeight)/2;
  text(row.label,left+2,top,rowFont,'#6c6473');
  row.lines.forEach((line,i)=>text(line,right-2,top+i*lineHeight,rowFont,'#302b36','right'));
  y+=h;rule(y);
 }
 footerY=Math.min(footerLimit,y+39);
 let fy=footerY;
 for(const lines of footerLines){for(const line of lines){text(line,center,fy,9,'#665e70','center');fy+=14;}fy+=5;}
 return cv;
}
async function exportReceiptPDF(el,filename,owner){
 return downloadReceiptPDF(el,filename,()=>student?.id===owner&&!admin);
}
async function printOrder(id){
 const button=$('#printReceiptPreview');if(button.disabled||admin)return;
 const el=$('#printReceipt');
 const order=passOrders.find(o=>o.id===id),owner=student?.id,filename=receiptFilename(order);
 button.disabled=true;
 try{if(await storedOrderReceipt(id,el,owner))await exportReceiptPDF(el,filename,owner);}
 catch(e){if(student?.id===owner&&!admin)alert('영수증 PDF를 생성하지 못했습니다. 다시 시도해 주세요.');}
 finally{button.disabled=false;el.replaceChildren();el.classList.remove('compact-purchase-receipt');}
}
$('#receiptPreviewDialog').addEventListener('close',()=>{receiptPreviewEpoch++;previewOrderId=null;$('#receiptPreviewBody').replaceChildren();$('#receiptPreviewBody').classList.remove('receipt-rendered');});
$('#closeReceiptPreview').onclick=()=>$('#receiptPreviewDialog').close();$('#printReceiptPreview').onclick=()=>{if(previewOrderId)printOrder(previewOrderId)};


const cashReceiptTimingGuide='현금영수증은 발행일 다음 날 오전 10시 이후 국세청 처리 결과를 확인할 수 있습니다. 처리 완료 후 충전 내역에서 PDF를 확인할 수 있으며, 처리 상황에 따라 지연될 수 있습니다.';
function requestTestCashReceipt(order){
 if(!student||admin||!student.bank_test_allowed||!config.cashReceiptEnabled)return;
 const owner=student.id;let d=$('#testCashReceiptDialog');
 if(!d){d=make('dialog');d.id='testCashReceiptDialog';d.setAttribute('aria-labelledby','testCashReceiptTitle');document.body.append(d);}
 if(d.open)return;d.replaceChildren();
 const heading=make('h2','','현금영수증 발급');heading.id='testCashReceiptTitle';
 const f=make('form'),typeLabel=make('label','','발급 유형'),type=make('select'),numberLabel=make('label','','휴대폰 번호 또는 현금영수증 카드 번호'),input=make('input'),status=make('p','message');
 type.append(new Option('소득공제','personal'),new Option('지출증빙','corporate'));typeLabel.append(type);input.required=true;input.maxLength=40;input.inputMode='numeric';input.autocomplete='off';numberLabel.append(input);
 type.onchange=()=>{numberLabel.firstChild.textContent=type.value==='corporate'?'사업자등록번호':'휴대폰 번호 또는 현금영수증 카드 번호';input.value=''};
 const actions=make('div','board-actions'),save=make('button','primary','발급 요청');save.type='submit';actions.append(save,button('취소','secondary',()=>d.close()));status.setAttribute('role','status');
 f.append(make('p','sub','실제 결제금액 '+fmt(order.amount)+'의 국세청 현금영수증 발급을 요청합니다.'),typeLabel,numberLabel,make('p','tiny',cashReceiptTimingGuide),actions,status);
 f.onsubmit=async e=>{e.preventDefault();if(student?.id!==owner||admin)return;save.disabled=true;status.textContent='';try{await api('student/test-cash-receipt',{id:order.id,cash_receipt_type:type.value,cash_receipt_identifier:input.value.trim()});input.value='';d.close();await loadPasses()}catch(e){status.textContent=e.message||'발급 요청 상태를 확인해 주세요.';try{await loadPasses()}catch(_){}}finally{save.disabled=false}};
 d.append(heading,f);d.showModal();
}
function openAdminCashReceipt(order){
 if(!admin||student||local||config.review)return;
 let d=$('#adminCashReceiptDialog');if(!d){d=make('dialog');d.id='adminCashReceiptDialog';d.setAttribute('aria-labelledby','adminCashReceiptTitle');document.body.append(d)}
 if(d.open)return;d.replaceChildren();
 const heading=make('h2','','현금영수증 수동 발행');heading.id='adminCashReceiptTitle';
 const f=make('form'),mode=make('select'),type=make('select'),num=make('input'),approval=make('input'),verify=make('input'),status=make('p','message');
 const label=(name,field)=>{const e=make('label','',name);e.append(field);return e};
 if(config.cashReceiptEnabled)mode.append(new Option('페이싱크 발급 요청','issue'));
 mode.append(new Option('홈택스 등 외부 발급 내역 등록','record_external'));
 type.append(new Option('소득공제','personal'),new Option('지출증빙','corporate'),new Option('자진발급','self'));
 num.inputMode='numeric';num.autocomplete='off';num.maxLength=40;approval.maxLength=40;approval.autocomplete='off';
 const numLabel=label('휴대폰 번호 또는 현금영수증 카드 번호',num),approvalLabel=label('실제 국세청 승인번호',approval),verifyLabel=make('label','check');verify.type='checkbox';verify.required=true;const verifyText=make('span');verifyLabel.append(verify,verifyText);
 const hint=make('p','tiny'),actions=make('div','board-actions'),save=make('button','primary');save.type='submit';status.setAttribute('role','status');
 const home=make('a','secondary','현금영수증 발급 (홈택스)');home.href='https://www.hometax.go.kr/';home.target='_blank';home.rel='noopener noreferrer';
 actions.append(save,button('닫기','secondary',()=>d.close()));
 function sync(){const external=mode.value==='record_external',needsNumber=!external&&type.value!=='self';numLabel.hidden=!needsNumber;numLabel.classList.toggle('hidden',!needsNumber);num.disabled=!needsNumber;num.required=needsNumber;if(!needsNumber)num.value='';numLabel.firstChild.textContent=type.value==='corporate'?'사업자등록번호':'휴대폰 번호 또는 현금영수증 카드 번호';approvalLabel.hidden=!external;approvalLabel.classList.toggle('hidden',!external);approval.required=external;approval.disabled=!external;if(!external)approval.value='';verify.checked=false;verifyText.textContent=external?'외부에서 실제 발급 완료 및 승인번호 확인':'실제 입금 확인 및 기존 발급 내역 없음 확인';hint.textContent=external?'외부에서 발급한 영수증을 등록합니다. 이 작업은 국세청에 새로 발급하지 않습니다.':cashReceiptTimingGuide;save.textContent=external?'발급 내역 저장':'발급 요청';home.hidden=!external}
 mode.onchange=type.onchange=sync;sync();
 f.append(make('p','sub',(order.student_display_name||order.name||'학생')+' · '+fmt(order.amount)),label('처리 방식',mode),label('발급 유형',type),numLabel,approvalLabel,home,hint,verifyLabel,actions,status);
 f.onsubmit=async e=>{e.preventDefault();if(!admin||student||save.disabled||!verify.checked)return;save.disabled=true;status.textContent='';try{
  const result=await api('admin/cash-receipt',{id:order.id,action:mode.value,cash_receipt_type:type.value,cash_receipt_identifier:num.value.trim(),approval:approval.value.trim(),verified:true});
  num.value='';approval.value='';order.cash_receipt=result.cash_receipt;d.close();
  try{await refresh();if(currentStudioView==='extras')await loadExtras()}catch(_){centerNotice('처리 내역이 저장되었어요. 목록을 새로고침해 주세요.');return}centerNotice('현금영수증 처리 내역이 저장되었어요.');
 }catch(err){status.textContent=err.message||'발급 상태를 확인해 주세요.'}finally{save.disabled=false}};
 d.addEventListener('close',()=>{num.value='';approval.value='';},{once:true});d.append(heading,f);d.showModal();
}
function cashReceiptHelp(){const details=make('details','cash-receipt-help'),summary=make('summary','cash-receipt-info','ⓘ');summary.setAttribute('aria-label','현금영수증 발급 안내');summary.title='현금영수증 발급 안내';details.append(summary,make('p','tiny',cashReceiptTimingGuide));return details;}
function appendCashReceipt(r,left,actions,teacher){const cr=r.cash_receipt;if(!cr){if(!teacher&&student?.bank_test_allowed&&config.cashReceiptEnabled&&Number(r.amount)===1&&r.status==='paid'&&r.payment_method==='bank'&&r.payment_live===1)actions.append(button('현금영수증 발급','secondary',()=>requestTestCashReceipt(r)));return;}const states={waiting_payment:'입금 확인 후 발급',queued:'발급 대기',submitting:'발급 요청 중',PENDING:'국세청 처리 중',ISSUED:'발급 완료',FAILED:'발급 실패 · 확인 필요',uncertain:'발급 확인 필요',CANCELED:'취소 완료',skipped:'발급하지 않음',external_recorded:'외부 발급 내역 등록',external_cancel_required:'외부 취소 확인 필요'};left.append(make('div','tiny','현금영수증 · '+(states[cr.status]||'확인 필요')+(cr.self_issued?' (자진발급)':'')));if(!teacher&&['waiting_payment','queued','submitting','PENDING'].includes(cr.status))left.append(cashReceiptHelp());if(cr.cancel_status)left.append(make('div','tiny','현금영수증 취소 · '+(states[cr.cancel_status]||'확인 필요')));if(teacher){if(cr.approval)left.append(make('div','tiny','국세청 승인번호 · '+cr.approval));if(['FAILED','uncertain','submitting'].includes(cr.status)||['FAILED','uncertain','submitting'].includes(cr.cancel_status)){const link=make('a','secondary','페이싱크에서 확인');link.href='https://paysync.kr/';link.target='_blank';link.rel='noopener noreferrer';actions.append(link);}}else if(['queued','submitting','PENDING'].includes(cr.status)&&!cr.self_issued&&!cr.cancel_status){const pending=button('현금영수증 발급 처리 중','secondary',()=>{});pending.disabled=true;pending.setAttribute('aria-label','현금영수증 발급 처리 중');actions.append(pending);}else if(config.cashReceiptEnabled&&!cr.self_issued&&cr.status==='ISSUED'&&!cr.cancel_status){actions.append(button('현금영수증 보기','secondary',async()=>{try{const out=await api('student/cash-receipt/'+encodeURIComponent(r.id));if(out.url)location.assign(out.url);}catch(e){alert(e.message||'현금영수증을 확인할 수 없습니다.')}}));}}
function renderOrders(el,orders,teacher=false){el.replaceChildren();if(!orders.length){el.textContent='아직 충전한 수강권이 없습니다.';return}orders.slice().sort((a,b)=>Number(b.created)-Number(a.created)).forEach(r=>{let row=make('div','admin-row'+(teacher?'':' topup-history-row')),left=make('div',teacher?'':'topup-history-info'),b=make('b',teacher?'':'topup-history-title',(teacher?(r.student_display_name||r.name||r.email||'Student')+' · ':'')+r.duration+'분 × '+r.quantity+'회'),meta=make('div',teacher?'tiny':'topup-history-price',(Number(r.amount)===0?'결제금액 미기록':fmt(r.amount))+(teacher?' · '+r.remaining+'/'+r.quantity+' remaining':'')),date=make('div','history-date',(teacher?'':(r.paid_at?'결제일 · ':'주문일 · '))+orderDate(r.paid_at?{created:r.paid_at}:r)),actions=make('div','history-actions'),pill=make('span','pill',({bank_pending:'입금 확인 대기 중',bank_rejected:'입금 신청 취소',card_pending:'카드결제 청구서 대기',card_cancelled:'카드결제 신청 취소',refund_pending:'환불 처리 중',refunded:'환불 완료',revoked:'회수 완료'})[r.status]||(r.amount===0?'수동 발행 / 조정':r.status==='demo'?'테스트 · 결제 없음':r.status==='paid'?(config.test?'테스트 결제 완료':'결제 완료'):r.status));left.append(b,meta,date);if(Number(r.amount)===1)left.append(make('div','tiny','1원 테스트 수강권 · 실제 예약 불가'));else if(!teacher&&(r.status==='demo'||r.payment_live===0))left.append(make('div','tiny','테스트 영수증 · 정식 결제 증빙 아님'));if(r.status==='refunded')left.append(make('div','tiny','환불 금액 · '+fmt(r.refunded_amount||0)));if(teacher)left.append(make('div','tiny','주문번호 · '+receiptDisplayNumber(r)));if(['paid','demo'].includes(r.status))left.append(make('div','tiny',(expiryMillis(r)<Date.now()?'만료 · ':'유효기간 · ')+expiryLabel(r)));if(!teacher&&r.payment_method==='bank'&&r.status==='bank_pending'){const open=button(r.bank_cancel_requested_at?'주문 취소 요청 중':'입금 확인 대기 중','secondary bank-pending-link',()=>{rememberBankOrder(r,{n:r.duration,q:r.quantity});view('orderReceived')});open.setAttribute('aria-label',open.textContent+' · 입금 안내 및 확인 상태 보기');open.title='입금 안내 및 확인 상태 보기';actions.append(open);if(!local)actions.append(button('주문 신청 삭제','link',()=>deletePendingBankOrder(r)));}else actions.append(pill);if(r.payment_method==='card'){left.append(make('div','tiny','카드결제 · 결제선생'));if(!teacher&&r.status==='card_pending'){actions.append(button('카드결제 주문 보기','secondary',()=>{rememberBankOrder(r,{n:r.duration,q:r.quantity});view('orderReceived')}),button('주문 신청 삭제','link',()=>deleteCardOrder(r)));}}if(teacher&&r.status==='bank_pending'&&r.bank_cancel_requested_at)left.append(make('div','tiny','학생이 주문 취소를 요청했습니다. 입금 내역 확인 후 주문 취소를 처리해 주세요.'));appendCashReceipt(r,left,actions,teacher);if(r.payment_method==='bank'){left.append(make('div','tiny','계좌이체 · 입금자 '+(r.bank_depositor||'')));if(r.status==='bank_pending'&&!teacher){left.append(make('div','tiny',r.bank_cancel_requested_at?'취소 요청을 확인하고 있습니다. 추가 입금하지 마세요.':Number(r.bank_auto)===1?'주문 접수 후 24시간 이내 입금해 주세요. 입금 확인은 일반적으로 5~10분 이내에 완료됩니다.':'기존 주문입니다. 중복 입금하지 마시고 고객센터에 문의해 주세요.'));}}if(teacher&&admin&&!student){if(['paid','demo'].includes(r.status)&&Number(r.amount)!==1)actions.append(button('유효기간 변경','secondary',()=>openPassExpiry(r)));if(r.status==='paid'&&r.payment_method==='bank'&&Number(r.amount)>0&&Number(r.payment_live)===1&&(!r.cash_receipt||r.cash_receipt.status==='skipped'))actions.append(button('현금영수증 수동 발행','secondary',()=>openAdminCashReceipt(r)));if(['paid','demo'].includes(r.status)&&r.amount>0)actions.append(button('환불 처리 시작','secondary',()=>openPassRefund(r,'hold')));if(['paid','demo'].includes(r.status)&&r.amount===0&&r.remaining>0)actions.append(button('미사용 수강권 회수','secondary',()=>openPassRefund(r,'revoke')));if(r.status==='refund_pending')actions.append(button('환불 완료 기록','secondary',()=>openPassRefund(r,'complete')),button('보류 해제','secondary',()=>openPassRefund(r,'release')))}if(!teacher&&Number(r.amount)>0&&['demo','paid'].includes(r.status))actions.append(button('영수증 보기','secondary',()=>viewOrderReceipt(r.id)));row.append(left,actions);el.append(row)})}
function bankIssueDialog(){
 let d=$('#bankIssueDialog');if(d)return d;
 d=make('dialog');d.id='bankIssueDialog';d.setAttribute('aria-labelledby','bankIssueHeading');d.style.maxWidth='480px';
 document.body.append(d);return d;
}
async function openBankIssueOrder(id){
 if(!admin||student||local||config.review||currentStudioView!=='accountingPage')throw Error('관리자 로그인 후 이용해 주세요.');
 const identity=qaIdentity(),data=await api('admin/passes');
 if(identity!=='teacher'||qaIdentity()!==identity)return;
 const order=(data.orders||[]).find(o=>o.id===id&&o.payment_method==='bank');
 if(!order)throw Error('해당 주문을 찾을 수 없습니다.');
 const d=bankIssueDialog();d.replaceChildren();
 const heading=make('h2','','입금 상태');heading.id='bankIssueHeading';
 const header=make('div','month');header.append(heading,button('닫기','secondary',()=>d.close()));d.append(header);
 for(const [label,value] of [['학생',order.student_display_name||order.name||'학생'],['수강권',order.duration+'분 × '+order.quantity+'회'],['입금자명',order.bank_depositor||'—'],['주문 금액',fmt(order.amount)],['주문 상태',({bank_pending:'입금 확인 중',paid:'지급 완료',bank_rejected:'입금 신청 취소',refunded:'환불 완료',refund_pending:'환불 처리 중'})[order.status]||order.status]]){
   const row=make('div','receipt-line');row.append(make('span','',label),make('b','',value));d.append(row);
 }
 if(order.status==='bank_pending')d.append(make('p','tiny','자동 입금 확인 대기 중입니다.'),button('주문 취소','secondary',()=>handleBankTransfer(order,'reject')));
 if(!d.open)d.showModal();
}
async function handleBankTransfer(r,action){
 if(!admin||student||local||config.review||currentStudioView!=='accountingPage')return;
 if(action!=='reject'||!confirm('실제 입금이 없거나 반환 완료된 신청만 취소하세요. 계속할까요?'))return;
 try{await api('admin/bank-transfer',{id:r.id,action,amount:0,reference:'',verified:true});if($('#bankIssueDialog')?.open)$('#bankIssueDialog').close();await loadAccounting()}catch(e){alert(e.message)}
}

function passExpiryDate(r){if(!Number.isFinite(expiryMillis(r)))return '';const d=Object.fromEntries(new Intl.DateTimeFormat('en-CA',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit'}).formatToParts(new Date(expiryMillis(r))).map(x=>[x.type,x.value]));return d.year+'-'+d.month+'-'+d.day}
function openPassExpiry(r){
 if(!admin||student||config.review||!['paid','demo'].includes(r.status)||Number(r.amount)===1)return;
 let dialog=$('#passExpiryDialog');if(!dialog){dialog=make('dialog');dialog.id='passExpiryDialog';dialog.setAttribute('aria-labelledby','passExpiryHeading');document.body.append(dialog)}
 dialog.replaceChildren();
 const heading=make('h2','','수강권 유효기간 변경');heading.id='passExpiryHeading';
 const f=make('form'),label=make('label','','새 만료일 (한국 시간)'),input=make('input');input.type='date';input.name='expires_on';input.required=true;input.value=passExpiryDate(r);label.append(input);
 const info=make('p','tiny','기존 유효기간: '+expiryLabel(r)+' · 선택한 날짜 23:59:59까지 유효합니다. 이미 예약된 수업에 영향을 주는 단축은 제한됩니다.');
 const status=make('p','message');status.setAttribute('role','status');
 const actions=make('div','board-actions'),save=make('button','primary','저장');save.type='submit';actions.append(save,button('취소','secondary',()=>dialog.close()));
 let needsTeacherAuth=false,saving=false,pendingDate='';
 const recovery=make('form','hidden');recovery.hidden=true;
 const passwordLabel=make('label','','관리자 비밀번호'),password=make('input');password.type='password';password.autocomplete='current-password';password.required=true;password.maxLength=256;passwordLabel.append(password);
 const reauth=make('button','secondary','관리자 로그인 다시 확인');reauth.type='submit';
 const recoveryStatus=make('p','message');recoveryStatus.setAttribute('role','status');
 recovery.append(make('p','tiny','관리자 세션을 다시 확인하면 입력한 만료일을 그대로 저장할 수 있어요. 다른 계정으로 로그인되어 있다면 관리자 계정으로 전환됩니다.'),passwordLabel,reauth,recoveryStatus);
 function showRecovery(show){needsTeacherAuth=show;recovery.hidden=!show;recovery.classList.toggle('hidden',!show);save.disabled=show||saving;input.disabled=show||saving;password.value='';recoveryStatus.textContent=''}
 recovery.onsubmit=async e=>{e.preventDefault();if(!needsTeacherAuth||reauth.disabled||!password.value||local||config.review)return;reauth.disabled=true;recoveryStatus.textContent='로그인 확인 중…';const entered=password.value;password.value='';try{
   const result=await api('admin/login',{password:entered,switch_student:true});if(result.ok!==true)throw Error('관리자 로그인 응답을 확인하지 못했습니다.');
   const me=await api('student/me');if(me.teacher!==true||me.student)throw Error('관리자 세션을 확인하지 못했습니다. 브라우저 쿠키 설정을 확인해 주세요.');
   window.blissfulAnalytics?.excludeTeacher();
   if(recovery.isConnected&&dialog.open){showRecovery(false);await saveExpiry(pendingDate,true);}
 }catch(err){if(recovery.isConnected&&dialog.open)recoveryStatus.textContent=err.message||'관리자 로그인을 확인하지 못했습니다.'}finally{password.value='';reauth.disabled=false}};
 f.append(info,label,actions,status);dialog.append(heading,make('p','sub',(r.student_display_name||r.name||'학생')+' · '+r.duration+'분 × '+r.quantity+'회 · 잔여 '+r.remaining+'회'),f,recovery);
 f.onsubmit=e=>{e.preventDefault();if(!admin||student||config.review||needsTeacherAuth||saving||!input.value)return;pendingDate=input.value;return saveExpiry(pendingDate,false);};
 async function saveExpiry(target,retried){
   if(saving||!target||!dialog.open||!f.isConnected||!admin||student||config.review)return;
   saving=true;save.disabled=true;input.disabled=true;status.textContent='';try{
   let updated;
   if(local){const rows=allOrders(),order=rows.find(o=>o.id===r.id);if(!order||!['paid','demo'].includes(order.status)||Number(order.amount)===1)throw Error('수강권 상태를 확인해 주세요.');const end=new Date(target+'T23:59:59+09:00').getTime();if(!Number.isFinite(end)||end<Number(order.paid_at||order.created)*1000)throw Error('결제일 이전으로 변경할 수 없습니다.');if(load().some(b=>b.student_id===order.student_id&&['paid','demo','pending','processing','review'].includes(b.status)&&new Date(b.date+'T'+b.end+':00+09:00').getTime()>Date.now()&&new Date(b.date+'T'+b.end+':00+09:00').getTime()>end&&(b.pass_allocations||[[b.pass_order,1]]).some(a=>a[0]===order.id)))throw Error('이미 예약된 수업보다 이전으로 변경할 수 없습니다.');order.expires_at=end/1000;order.validity_weeks=null;saveOrders(rows);updated={expires_at:order.expires_at};}
   else updated=await api('admin/pass-expiry',{id:r.id,expires_on:target});
   r.expires_at=updated.expires_at;status.textContent='유효기간이 변경되었어요.';dialog.close();try{await refresh();if(currentStudioView==='extras')await loadExtras()}catch(_){centerNotice('유효기간은 변경되었어요. 목록을 새로고침해 주세요.');return}centerNotice('수강권 유효기간이 변경되었어요.');
 }catch(err){
   if(!local&&[401,403].includes(err.httpStatus)&&dialog.open&&f.isConnected){
     let me;try{me=await api('student/me')}catch(checkError){status.textContent='로그인 상태를 확인할 수 없어요. 선택한 날짜는 유지됩니다. '+(checkError.message||'다시 시도해 주세요.');return;}
     if(!dialog.open||!f.isConnected)return;
     if(me.teacher===true&&!me.student){
       if(!retried){saving=false;return await saveExpiry(target,true);}
       status.textContent='관리자 로그인은 확인되었지만 저장이 거부되었어요. '+(err.message||'다시 시도해 주세요.');
     }else if(!retried){status.textContent='관리자 로그인이 만료되었거나 다른 계정으로 전환되었어요. 선택한 날짜는 그대로 유지됩니다.';showRecovery(true);}
     else{status.textContent='관리자 로그인을 확인하지 못했어요. 다시 저장을 시도해 주세요.';}
   }else status.textContent=err.message||'유효기간을 변경하지 못했습니다.';
 }finally{saving=false;save.disabled=needsTeacherAuth;input.disabled=needsTeacherAuth}}
 if(!dialog.open)dialog.showModal();
}
let refundTarget=null,refundAction=null;
function openPassRefund(r,action){if(!admin||student)return;refundTarget=r;refundAction=action;let f=$('#passRefundForm');f.reset();$('#passRefundStatus').textContent='';$('#passRefundHeading').textContent=({hold:'환불 처리 시작',complete:'환불 완료 기록',release:'환불 보류 해제',revoke:'수강권 회수'})[action];$('#passRefundOrder').textContent=r.duration+'분 × '+r.quantity+'회 · 남은 '+r.remaining+'회 · '+fmt(r.amount);$('#passRefundHint').textContent=(local?'데모: 실제 결제 및 환불 없음. ':'')+({hold:'보류 중에는 이 수강권을 예약에 사용할 수 없습니다. 연결된 예정·진행 중 수업은 먼저 정리해 주세요. 토스에서 실제 환불을 별도로 처리해야 합니다.',complete:'토스에서 확인한 실제 환불 금액을 기록합니다. 참고용 미사용분 비례 금액: '+fmt(Math.round(r.amount*r.remaining/r.quantity))+'. 법정 기준 및 계약 내용을 확인해 주세요. 이 버튼은 금액을 송금하지 않습니다.',release:'토스에서 환불되지 않은 것이 확인된 경우에만 해제하세요.',revoke:'남은 수강권을 회수합니다. 실제 수납 금액의 환불은 별도로 처리해야 하며, 이 작업은 송금하지 않습니다.'})[action];let complete=action==='complete',verify=complete||action==='release';$('#passRefundAmountFields').classList.toggle('hidden',!complete);f.elements.amount.required=complete;f.elements.amount.max=r.amount;f.elements.reference.required=complete;$('#passRefundVerify').classList.toggle('hidden',!verify);f.elements.verified.required=verify;$('#passRefundVerifyText').textContent=complete?(local?'데모 환불 확인':'토스에서 실제 환불 완료 확인'):(local?'데모 환불 미진행 확인':'토스에서 환불 미진행 확인');if(r.payment_method==='bank'){ $('#passRefundHint').textContent=({hold:'수강권을 보류합니다. 연결된 예약을 먼저 정리하고 실제 계좌이체 환불은 은행에서 별도로 처리해 주세요.',complete:'은행에서 실제 환불한 금액과 거래 확인번호를 기록합니다. 이 버튼은 송금하지 않습니다.',release:'은행 거래내역에서 환불되지 않았음을 확인한 경우에만 해제하세요.'})[action]||$('#passRefundHint').textContent;$('#passRefundVerifyText').textContent=complete?'은행 환불 완료 확인':'은행 환불 미진행 확인';}$('#passRefundDialog').showModal()}
function localPassRefund(x){const rows=allOrders(),r=rows.find(o=>o.id===x.id);if(!r)throw Error('수강권을 찾을 수 없습니다.');if(['hold','revoke'].includes(x.action)){if(!['paid','demo'].includes(r.status))throw Error('처리할 수 없는 상태입니다.');if(load().some(b=>b.student_id===r.student_id&&['paid','demo','pending','processing','review'].includes(b.status)&&new Date(b.date+'T'+b.end+':00+09:00').getTime()>Date.now()&&(b.pass_allocations||[[b.pass_order,1]]).some(a=>a[0]===r.id)))throw Error('연결된 예정·진행 중 예약을 먼저 정리해 주세요.');if(x.action==='hold'&&r.amount>0){r.refund_prior=r.status;r.status='refund_pending'}else if(x.action==='revoke'&&r.amount===0&&r.remaining>0){r.status='revoked';r.remaining=0}else throw Error('수강권 유형을 확인해 주세요.')}else{if(r.status!=='refund_pending'||!x.verified)throw Error('환불 확인이 필요합니다.');if(x.action==='complete'){if(!Number.isInteger(x.amount)||x.amount<=0||x.amount>r.amount||!x.reference)throw Error('환불 금액 및 참조번호를 확인하세요.');r.status='refunded';r.refunded_amount=x.amount;r.remaining=0}else r.status=r.refund_prior||'demo'}saveOrders(rows)}
$('#passRefundClose').onclick=()=>$('#passRefundDialog').close();$('#passRefundForm').onsubmit=async e=>{e.preventDefault();if(!admin||student||!refundTarget)return;const f=e.target,b=$('#passRefundSubmit');const x={id:refundTarget.id,action:refundAction,reason:f.elements.reason.value.trim(),amount:Number(f.elements.amount.value),reference:f.elements.reference.value.trim(),verified:f.elements.verified.checked};b.disabled=true;try{if(local)localPassRefund(x);else await api('admin/pass-refund',x);$('#passRefundDialog').close();await refresh()}catch(err){$('#passRefundStatus').textContent=err.message}finally{b.disabled=false}};
$('#cashReceiptType').onchange=()=>{const kind=$('#cashReceiptType').value;$('#cashReceiptNumberLabel').classList.toggle('hidden',kind==='none');$('#cashReceiptNumberText').textContent=kind==='corporate'?'사업자등록번호':'휴대폰 번호 또는 현금영수증 카드 번호';$('#cashReceiptNumber').value='';};
function resetCashReceiptChoice(){$('#cashReceiptType').value='none';$('#cashReceiptType').onchange();}
function bundleDurationMinutes(){return $('#bundleDuration').value==='trial'?50:Number($('#bundleDuration').value)}
function bundleTotal(){let trial=$('#bundleDuration').value==='trial',quantity=$('#bundleQuantity');if(trial)quantity.value='1';else if(![4,8].includes(+quantity.value))quantity.value='4';let q=+quantity.value,n=bundleDurationMinutes();$('#bundleTotal').textContent=fmt(itemPrice({n,q}));$('#bundleValidity').textContent='부가세 포함 · '+(trial?'결제 완료일':'실제 첫 수업일')+'로부터 '+bundleExpiryWeeks[q]+'주간 유효';renderBundleOptions()}
function renderBundleOptions(){let el=$('#bundleVisuals'),trial=$('#bundleDuration').value==='trial',n=bundleDurationMinutes(),q=+$('#bundleQuantity').value,locked=$('#bundleQuantity').disabled;el.replaceChildren();for(let qty of (trial?[1]:[4,8])){let d=trial?50:n,price=trial?24000:bundlePrices[d][qty];let b=button('','bundle-option'+(q===qty?' active':'')+(trial?' trial-option':''),()=>{$('#bundleQuantity').value=String(qty);bundleTotal()});b.disabled=locked;b.setAttribute('aria-pressed',String(q===qty));b.append(make('strong','',trial?'체험 수업 · 50분':d+'분 · '+qty+'회권'));let blocks=make('div','pass-blocks');for(let i=0;i<qty;i++)blocks.append(make('span','pass-block pass-block--'+d,d+' min'));b.append(blocks,make('span','bundle-price',fmt(price)),make('span','tiny','유효기간 '+bundleExpiryWeeks[qty]+'주 · '+(trial?'휴대폰 번호당 1회 구매 가능':'회당 '+fmt(price/qty))));el.append(b)}}
$('#bundleDuration').onchange=bundleTotal;$('#bundleQuantity').onchange=bundleTotal;
let cartItem=null, activeWindow=null, requesting=false;
const studioRoutes={account:'home',student:'booking',myLessons:'my-lessons',studentJournalPage:'my-journal',profile:'profile',passes:'passes',cart:'cart',checkout:'order',orderReceived:'order-received',studentMaterialsPage:'materials',loginPage:'login',signupPage:'signup',teacher:'admin',dailyBeatitudes:'daily-beatitudes',sevenBeatitudes:'seven-days-beatitudes',about:'about',reviews:'reviews',guestTrialPage:'trial',teacherProfile:'teacher-profile',teacherMessagesPage:'teacher-messages',accountingPage:'accounting',teacherReaderPage:'reader',extras:'students'};
const studentPrivateViews=new Set(['student','myLessons','profile','passes','cart','checkout','orderReceived','studentMaterialsPage','studentJournalPage']);
const viewForRoute=route=>route==='board'?'sevenBeatitudes':Object.keys(studioRoutes).find(id=>studioRoutes[id]===route)||(route==='content-studio'?'dailyBeatitudes':null);
let sessionReady=local||!!publicPage,sessionCheckBusy=false,pendingStudentView=null;
function sessionStorageKey(name){return 'blissful.'+name+'.v1.'+(location.pathname.startsWith('/review')?'review':'studio')}
function sessionWasSigned(){try{return sessionStorage.getItem(sessionStorageKey('signed'))==='1'}catch{return false}}
function markSessionSigned(signed){try{if(signed)sessionStorage.setItem(sessionStorageKey('signed'),'1');else sessionStorage.removeItem(sessionStorageKey('signed'))}catch{}}
function sessionStatus(message,retry=false){let el=document.getElementById('studioSessionStatus');if(!el){el=make('div','notice');el.id='studioSessionStatus';el.setAttribute('role','status');$('main.wrap').prepend(el)}el.replaceChildren();el.hidden=!message;if(message){el.append(document.createTextNode(message));if(retry)el.append(button('다시 연결','secondary',()=>location.reload()))}}
function clearStoredCart(){try{sessionStorage.removeItem(sessionStorageKey('cart'));sessionStorage.removeItem('blissful-policy-return')}catch{}}
function saveStoredCart(){if(!student||!cartItem){clearStoredCart();return}try{sessionStorage.setItem(sessionStorageKey('cart'),JSON.stringify({owner:student.id,n:cartItem.n,q:cartItem.q,bankTest:!!cartItem.bankTest,at:Date.now()}))}catch{}}
function restoreStoredCart(){cartItem=null;try{const x=JSON.parse(sessionStorage.getItem(sessionStorageKey('cart'))||'null');if(!student||!x||x.owner!==student.id||!Number.isFinite(x.at)||Date.now()-x.at>86400000||x.at>Date.now()||![25,50,100].includes(x.n)||!([4,8].includes(x.q)||(x.n===50&&x.q===1))||(x.bankTest===true&&x.q!==4)||(student.guest_trial&&(x.n!==50||x.q!==1))||(!student.guest_trial&&x.q===1&&!student.phone_verified&&!config.review)){clearStoredCart();return false}cartItem={n:x.n,q:x.q,bankTest:x.bankTest===true&&x.q===4};$('#purchaseAccept').checked=false;$('#bankDepositor').value=student.name||'';return true}catch{clearStoredCart();return false}}
async function checkStudentSession(){if(local||publicPage||!student||sessionCheckBusy)return;const owner=student.id;sessionCheckBusy=true;try{const me=await api('student/me');if(student?.id!==owner)return;if(!me||!Object.hasOwn(me,'student'))throw Error('Invalid session response');if(me.student?.id===owner){sessionStatus('');return;}const u=new URL(location.href);u.search='';u.hash='';u.searchParams.set('page','login');if(studentPrivateViews.has(currentStudioView))u.searchParams.set('returnPage',studioRoutes[currentStudioView]);u.searchParams.set('expired','1');location.replace(u.href)}catch{sessionStatus('서버 연결이 일시적으로 원활하지 않습니다. 로그아웃된 것은 아닙니다. 다시 연결해 주세요.',true)}finally{sessionCheckBusy=false}}

let receivedBankOrder=null;
function rememberBankOrder(r,item){
 receivedBankOrder={owner:student.id,id:r.id,duration:item.n,quantity:item.q,amount:r.amount,status:r.status,created:r.created||Date.now()/1000,payment_method:r.payment_method||'bank',bank_auto:r.bank_auto,bank_depositor:r.bank_depositor,bank_cancel_requested_at:r.bank_cancel_requested_at};
 try{sessionStorage.setItem(sessionStorageKey('bank-order-received'),JSON.stringify({owner:student.id,id:r.id,payment_method:r.payment_method||'bank'}))}catch{}
}
function receivedBankReference(){
 if(receivedBankOrder?.owner===student?.id)return receivedBankOrder;
 try{const r=JSON.parse(sessionStorage.getItem(sessionStorageKey('bank-order-received'))||'null');if(r?.owner===student?.id&&typeof r.id==='string')return r}catch{}
 return null;
}
function ensureBankOrderReceived(){
 let section=$('#orderReceived');if(section)return section;
 section=make('section','hidden');section.id='orderReceived';
 $('#checkout').after(section);return section;
}
function editBankDepositor(order){
 if(!student||admin||local||order.status!=='bank_pending')return;
 const owner=student.id;let d=$('#editBankDepositorDialog');
 if(!d){d=make('dialog');d.id='editBankDepositorDialog';d.setAttribute('aria-labelledby','editBankDepositorHeading');document.body.append(d);}
 if(d.open)return;d.replaceChildren();
 const heading=make('h2','','입금자명 수정');heading.id='editBankDepositorHeading';
 const f=make('form'),label=make('label','','실제 통장에 표시되는 입금자명'),input=make('input'),status=make('p','message');input.value=order.bank_depositor||'';input.maxLength=60;input.required=true;input.autocomplete='off';label.append(input);status.setAttribute('role','status');
 const actions=make('div','board-actions'),save=make('button','primary','저장');save.type='submit';
 actions.append(save,button('취소','secondary',()=>d.close()));f.append(label,make('p','tiny','이미 입금했다면 실제 입금 내역의 이름을 입력해 주세요. 다시 송금하지 않아도 됩니다.'),actions,status);d.append(heading,f);
 f.onsubmit=async e=>{e.preventDefault();if(student?.id!==owner||admin)return;save.disabled=true;status.textContent='';try{const result=await api('student/bank-order/depositor',{id:order.id,depositor:input.value.trim()});if(student?.id!==owner||admin){d.close();return;}if(receivedBankOrder?.id===order.id)receivedBankOrder.bank_depositor=result.depositor;const cached=passOrders.find(o=>o.id===order.id);if(cached)cached.bank_depositor=result.depositor;d.close();if(currentStudioView==='orderReceived')renderBankOrderReceived();try{await loadPasses()}catch(_){}}catch(e){status.textContent=e.message||'수정하지 못했습니다.'}finally{save.disabled=false}};
 d.showModal();
}
let bankCancelBusy=false;
async function deletePendingBankOrder(order){
 const owner=student?.id;
 if(!owner||admin||local||bundleBusy||bankCancelBusy||order.status!=='bank_pending')return;
 if(!confirm('기존 주문 신청을 삭제하시겠습니까? 이미 송금하거나 카드결제를 하셨다면 고객센터에 문의해 주세요. 삭제한 주문에는 입금하지 마세요.'))return;
 bankCancelBusy=true;
 try{
  await api('student/bank-order/delete',{id:order.id});
  if(student?.id!==owner||admin)return;
  const cached=passOrdersOwner===owner?passOrders.find(o=>o.id===order.id):null;
  if(cached)cached.status='bank_rejected';
  if(receivedBankOrder?.owner===owner&&receivedBankOrder.id===order.id)receivedBankOrder.status='bank_rejected';
  $('#checkoutError').textContent='';
  await loadPasses();
 }catch(e){alert(e.message||'주문 삭제 상태를 확인해 주세요.');if(student?.id===owner&&!admin)try{await loadPasses()}catch(_){}}
 finally{
  bankCancelBusy=false;
  if(student?.id===owner&&!admin){
   if(currentStudioView==='orderReceived')renderBankOrderReceived();
   if(currentStudioView==='checkout')renderCheckoutExistingBankOrder();
  }
 }
}
async function requestBankOrderCancellation(order){
 const owner=student?.id;
 if(!owner||admin||local||bankCancelBusy||order.status!=='bank_pending'||order.bank_cancel_requested_at)return;
 if(!confirm('아직 입금하지 않은 주문만 취소할 수 있습니다. 입금하지 않으셨다면 주문 취소를 요청해 주세요. 이미 입금하셨다면 고객센터로 문의해 주세요.'))return;
 bankCancelBusy=true;
 try{await api('student/bank-order/cancel-request',{id:order.id,not_transferred:true});if(student?.id===owner&&!admin)await loadPasses();}
 catch(e){alert(e.message||'취소 요청을 처리하지 못했습니다. 충전 내역을 확인해 주세요.');if(student?.id===owner&&!admin)try{await loadPasses()}catch(_){}}
 finally{bankCancelBusy=false;if(student?.id===owner&&!admin&&currentStudioView==='orderReceived')renderBankOrderReceived();}
}
function makeBankGrowthIndicator(){
 const ns='http://www.w3.org/2000/svg',svg=document.createElementNS(ns,'svg');
 svg.setAttribute('viewBox','0 0 48 48');svg.setAttribute('class','bank-received-growth');svg.setAttribute('aria-hidden','true');svg.setAttribute('focusable','false');
 const stages=[
  ['M24 39V19 M24 30C14 30 8 23 8 16c9 0 16 5 16 14Z M24 22C24 12 31 7 40 7c0 9-7 15-16 15Z'],
  ['M24 40V25 M24 34C16 34 12 29 11 24c7 0 13 4 13 10Z M24 30c0-6 5-10 12-10-1 6-6 10-12 10Z M24 9c-4-7-11-2-9 4-7-1-10 7-4 10 4 2 7 0 9-2 2 7 10 7 12 0 3 2 8 2 10-3 2-5-3-9-8-7 1-7-7-10-10-2Z M24 15h.01'],
  ['M21 40V12 M21 29C11 29 7 23 7 17c8 0 14 5 14 12Z M21 15c5-6 12-6 18-3 M21 22c0-7 6-10 12-10-1 6-6 10-12 10Z','M34 12v5 M34 18c-3-3-7-1-7 3 0 4 3 6 7 6s7-2 7-6c0-4-4-6-7-3Z'],
  ['M20 35c0-4 4-7 8-7 0 5-3 8-6 8-1 0-2 0-2-1Z M10 40h28']
 ];
 for(let i=0;i<stages.length;i++){
  const g=document.createElementNS(ns,'g');g.setAttribute('class','bank-growth-stage bank-growth-stage-'+i);
  for(const [j,d] of stages[i].entries()){const p=document.createElementNS(ns,'path');p.setAttribute('d',d);if(i===2&&j===1)p.setAttribute('class','bank-growth-falling-fruit');g.append(p)}
  svg.append(g);
 }
 return svg;
}
function renderCardOrderReceived(section,card,order){
 const pending=order.status==='card_pending';
 card.append(make('h1','',pending?'카드결제 주문 접수 완료':order.status==='card_cancelled'?'주문 신청 취소':'카드결제 주문 내역'));
 card.append(make('p','sub',order.duration+'분 × '+order.quantity+'회 · '+fmt(order.amount)));
 if(pending){
  const guide=make('aside','bank-card-payment-guide');
  guide.append(make('h2','','카드결제 청구서 안내'),make('p','','카카오톡(ID: blissful_English) 또는 문자(010-7309-9010)로 주문하신 수강권을 알려 주세요. 결제선생 모바일 청구서를 카카오톡 알림톡 또는 문자(SMS)로 보내드립니다.'),make('p','tiny','계좌이체는 필요하지 않습니다. 이미 결제하셨다면 중복 결제하지 마세요.'));
  card.append(guide,button('주문 신청 삭제','link bank-cancel-request',()=>deleteCardOrder(order)));
 }
 card.append(button('충전 내역 확인','primary',()=>view('purchaseHistory')),button('홈으로 돌아가기','secondary',()=>view('account')));
 section.append(card);
}
async function deleteCardOrder(order){
 if(!student||admin||local||order.status!=='card_pending'||!confirm('카드결제 주문 신청을 삭제하시겠습니까? 이미 결제했다면 고객센터에 문의해 주세요.'))return;
 const owner=student.id;
 try{await api('student/card-order/delete',{id:order.id});if(student?.id!==owner)return;if(receivedBankOrder?.id===order.id)receivedBankOrder.status='card_cancelled';await loadPasses();}catch(e){alert(e.message);}
}
function renderBankOrderReceived(){
 const section=ensureBankOrderReceived();section.replaceChildren();
 const ref=receivedBankReference(),order=student&&ref?(passOrdersOwner===student.id?passOrders.find(o=>o.id===ref.id):null)|| (receivedBankOrder?.owner===student.id?receivedBankOrder:null):null;
 const card=make('div','card bank-received-card');
 if(order?.payment_method==='card'){renderCardOrderReceived(section,card,order);return;}
 const pending=order?.status==='bank_pending',paid=order?.status==='paid',late=pending&&Number(order.bank_auto)===1&&Number(order.created)>0&&Date.now()/1000>Number(order.created)+86400;
 section.dataset.bankOrderLate=String(late);
 const cancelRequested=pending&&!!order.bank_cancel_requested_at;
 if(pending&&Number(order.bank_auto)===1&&!late&&bankAutoEnabled()){const live=make('div','bank-received-live bank-received-top-growth');live.append(makeBankGrowthIndicator());card.append(live);}
 else if(paid){const check=make('div','bank-received-check','✓');check.setAttribute('aria-hidden','true');card.append(check);}
 if(order&&Number(order.amount)===1)card.append(make('p','tiny','실제 1원 입금 테스트 · 실제 수업 예약에는 사용할 수 없습니다.'));card.append(make('h1','',pending?(cancelRequested?'주문 취소 요청이 접수되었습니다.':Number(order.bank_auto)===1?'입금 안내':'입금 확인 요청이 접수되었습니다.'):paid?'수강권 지급이 완료되었습니다.':order?'주문 상태를 확인해 주세요.':'충전 내역에서 주문 상태를 확인해 주세요.'));

 if(cancelRequested){card.append(make('p','sub','취소 요청을 확인하고 있습니다. 추가 입금하지 마세요. 이미 입금하셨다면 고객센터로 문의해 주세요.'));}else if(late){card.append(make('p','sub','입금 가능 시간이 지났습니다. 추가 입금하지 마시고 고객센터로 문의해 주세요. 이미 입금하셨다면 확인 후 안내해 드립니다.'));}else if(pending&&Number(order.bank_auto)===1&&!bankAutoEnabled()){card.append(make('p','sub','현재 자동 입금 확인이 지연되고 있습니다. 추가 입금하지 마시고 잠시 후 확인해 주세요.'));}else if(pending&&Number(order.bank_auto)===1){card.append(make('p','sub','아래 계좌로 주문 금액을 입금해 주세요. 입금 확인은 일반적으로 5~10분 이내에 완료됩니다. 입금이 확인되면 수강권이 자동 지급됩니다. 입금이 지연되거나 확인되지 않으면 고객센터에 문의해 주세요.'));const details=make('div','bank-received-details');if(config.bankAccount){for(const [label,value] of [['은행',config.bankAccount.bank],['계좌번호',config.bankAccount.account],['예금주',config.bankAccount.holder],['입금 금액',fmt(order.amount)]]){const line=make('div','receipt-line bank-received-row'+(label==='입금 금액'?' bank-received-amount':''));line.append(make('span','',label),make('b','',value));details.append(line)}const copies=make('div','bank-received-copy');copies.append(button('계좌번호 복사','secondary compact-action',async()=>{try{await navigator.clipboard.writeText(config.bankAccount.account);alert('계좌번호를 복사했습니다.')}catch(_){alert('계좌번호를 직접 복사해 주세요.')}}));copies.append(button('금액 복사','secondary compact-action',async()=>{try{await navigator.clipboard.writeText(String(order.amount));alert('금액을 복사했습니다.')}catch(_){alert('금액을 직접 복사해 주세요.')}}));details.append(copies);}card.append(details);}
 else if(pending){card.append(make('p','sub','기존 주문입니다. 추가 입금하지 마시고 고객센터에 문의해 주세요.'),make('p','sub',student.guest_trial?'수강권 지급 여부는 충전 내역에서 확인해 주세요.':'이메일 알림을 설정하신 경우 수강권 지급 완료 시 이메일로 안내해 드립니다.'),make('p','tiny','중복 입금하지 마세요.'));}

 if(pending&&!cancelRequested&&Number(order.bank_auto)===1&&!late&&!local){const editRow=make('div','receipt-line bank-depositor-edit');editRow.append(make('span','','입금자명'),make('b','',order.bank_depositor||'—'),button('입금자명 수정','secondary bank-depositor-action',()=>editBankDepositor(order)));(card.querySelector('.bank-received-details')||card).append(editRow);}
 if(pending&&!cancelRequested&&Number(order.bank_auto)===1&&!late&&bankAutoEnabled()){card.append(make('p','tiny bank-received-note','주문 접수 후 24시간 이내에 지정된 입금자명과 금액으로 입금해 주세요. 중복 입금하지 마세요.'));}
 if(pending&&!cancelRequested&&passOrdersOwner===student?.id&&passOrders.some(prior=>prior.id!==order.id&&prior.status==='bank_rejected'&&Number(prior.amount)===Number(order.amount)&&Number(prior.created)<Number(order.created)&&Number(prior.created)+86400>Number(order.created)))card.append(make('p','tiny bank-received-note','같은 금액의 취소 주문이 있어 입금 자동 확인이 지연될 수 있습니다. 이미 입금하셨다면 다시 입금하지 마시고 고객센터에 문의해 주세요.'));
 if(pending&&Number(order.bank_auto)===1){card.append(make('p','tiny bank-received-auto-note','입금이 확인되면 이 화면이 자동으로 갱신됩니다. 새로고침하지 않으셔도 됩니다.'));}
 if(order){const summary=make('div','bank-received-summary');for(const [label,value] of [['주문 수강권',Number(order.amount)===1?'1원 테스트 수강권 ('+order.duration+'분 × '+order.quantity+'회)':order.duration+'분 × '+order.quantity+'회'],['결제 금액',fmt(order.amount)],['주문 상태',pending?(cancelRequested?'주문 취소 요청 중':'입금 확인 중'):paid?'결제 완료':order.status==='bank_rejected'?'입금 신청 취소':'충전 내역 확인']]){const line=make('div','receipt-line bank-received-row');line.append(make('span','',label),make('b','',value));summary.append(line);}card.append(summary);}
 if(paid&&Number(order.amount)!==1){const book=button('수업 예약하기','primary',()=>view('student'));book.style.cssText='width:100%;margin-bottom:10px';card.append(book);}if(paid&&Number(order.amount)>0){const receipt=button('영수증 보기','secondary',()=>viewOrderReceipt(order.id));receipt.style.cssText='width:100%;margin-bottom:8px';card.append(receipt);}const history=button('충전 내역 확인',paid?'secondary':'primary',()=>view('purchaseHistory'));history.style.width='100%';card.append(history);

 if(pending&&!local){const cancel=button('주문 신청 삭제','link bank-cancel-request',()=>deletePendingBankOrder(order));cancel.disabled=bankCancelBusy;card.append(cancel);}
 const home=button('홈으로 돌아가기','secondary',()=>view('account'));home.style.cssText='margin-top:10px;width:100%';card.append(home);section.append(card);
}
let bankOrderPollBusy=false;
let bankOrderPollFailures=0,bankOrderPollRetryAt=0;
async function pollBankOrderPayment(){
 if(bankOrderPollBusy||studentPaymentWatchBusy||local||!student||admin||document.hidden||currentStudioView!=='orderReceived'||Date.now()<bankOrderPollRetryAt)return;
 const owner=student.id,ref=receivedBankReference(),order=ref&&((passOrdersOwner===owner?passOrders.find(o=>o.id===ref.id):null)||(receivedBankOrder?.owner===owner&&receivedBankOrder.id===ref.id?receivedBankOrder:null));
 if(!ref?.id||ref.payment_method==='card'||ref.id.startsWith('card_')||order?.payment_method==='card'||(order&&order.status!=='bank_pending'))return;
 const valid=()=>student?.id===owner&&!admin&&currentStudioView==='orderReceived'&&receivedBankReference()?.id===ref.id;
 bankOrderPollBusy=true;
 try{
  const result=await api('student/bank-order/status?id='+encodeURIComponent(ref.id));
  if(!valid()||result.order?.id!==ref.id)return;
  bankOrderPollFailures=0;bankOrderPollRetryAt=0;
  const latest=result.order,late=latest.status==='bank_pending'&&Number(latest.bank_auto)===1&&Number(latest.created)>0&&Date.now()/1000>Number(latest.created)+86400;
  const keys=['status','bank_auto','bank_depositor','created','amount','duration','quantity','bank_cancel_requested_at'];
  if(!order||keys.some(k=>order[k]!==latest[k])||$('#orderReceived')?.dataset.bankOrderLate!==String(late))await loadPasses(true);
 }catch(_){bankOrderPollFailures++;bankOrderPollRetryAt=Date.now()+Math.min(30000,2000*Math.pow(2,Math.min(4,bankOrderPollFailures)));}
 finally{bankOrderPollBusy=false}
}
function pendingStudentPayment(order){
 return ['bank_pending','refund_pending'].includes(order.status)||['queued','submitting','PENDING'].includes(order.cash_receipt?.status)||['queued','submitting','PENDING'].includes(order.cash_receipt?.cancel_status);
}
let studentPaymentWatchBusy=false,studentPaymentWatchRetryAt=0,studentPaymentWatchOwner=null,studentPaymentWatchFailures=0;
async function pollStudentPaymentHistory(){
 if(local||!student||admin||document.hidden||studentPaymentWatchBusy||bankOrderPollBusy||passOrdersOwner!==student.id)return;
 const owner=student.id;
 if(studentPaymentWatchOwner!==owner){studentPaymentWatchOwner=owner;studentPaymentWatchRetryAt=0;studentPaymentWatchFailures=0;}
 if(Date.now()<studentPaymentWatchRetryAt||!passOrders.some(pendingStudentPayment))return;
 studentPaymentWatchBusy=true;
 try{await loadPasses('watch');if(student?.id===owner){studentPaymentWatchFailures=0;studentPaymentWatchRetryAt=0;}}
 catch(_){if(student?.id===owner){studentPaymentWatchFailures++;studentPaymentWatchRetryAt=Date.now()+Math.min(30000,5000*Math.pow(2,Math.min(3,studentPaymentWatchFailures)));}}
 finally{studentPaymentWatchBusy=false;}
}
setInterval(pollBankOrderPayment,2000);
setInterval(pollStudentPaymentHistory,5000);
function refreshVisiblePaymentStatus(){if(document.hidden)return;void pollBankOrderPayment();void pollStudentPaymentHistory();}
document.addEventListener('visibilitychange',refreshVisiblePaymentStatus);
window.addEventListener('focus',refreshVisiblePaymentStatus);
function itemPrice(item){return item.bankTest?1:item.q===1?24000:bundlePrices[item.n][item.q]}
function itemName(item){return item.bankTest?'1원 테스트 수강권 ('+item.n+'분 × '+item.q+'회)':item.q===1?'50분 체험 수업':item.n+'분 영어회화 '+item.q+'회권'}
function itemLine(target,item){
 target.replaceChildren();
 if(!item){target.append(make('p','sub','장바구니가 비어 있습니다.'));return;}
 const trial=item.q===1,n=Number(item.n),q=Number(item.q),theme=trial?'trial':String(n);
 const row=make('div','checkout-line visual-pass-item visual-pass-item--'+theme),top=make('div','visual-pass-heading'),desc=make('div','visual-pass-description');
 desc.append(make('div','visual-pass-eyebrow',trial?'체험 수업':'수강권'),make('h3','',itemName(item)));
 top.append(desc,make('b','visual-pass-price',fmt(itemPrice(item))));
 const blocks=make('div','pass-blocks visual-pass-blocks');blocks.setAttribute('role','list');blocks.setAttribute('aria-label',n+'분 수강권 '+q+'장');
 for(let i=0;i<q;i++){const ticket=make('div','pass-block pass-block--'+n);ticket.setAttribute('role','listitem');ticket.setAttribute('aria-label',n+'분 수강권 '+(i+1)+'번');ticket.append(make('span','',n+'분'),make('small','',trial?'체험':'수강권'));blocks.append(ticket);}
 const details=make('div','visual-pass-meta');details.append(make('span','','수강권 '+q+'회'),make('span','',item.bankTest?'실제 수업 예약 불가':'유효기간 '+bundleExpiryWeeks[q]+'주'),make('span','','수량 1세트'));
 row.append(top,blocks,details);target.append(row);
}
function renderCart(){if(student&&!student.guest_trial&&cartItem?.q===1&&!student.phone_verified&&!config.review){cartItem=null;clearStoredCart()}itemLine($('#cartItem'),cartItem);itemLine($('#orderItem'),cartItem);let price=cartItem?itemPrice(cartItem):0;for(const id of ['cartTotal','orderTotal'])$('#'+id).textContent=fmt(price);$('#cartBankGuide').classList.toggle('hidden',!cartItem||!bankEnabled());$('#cartNext').textContent='구매하기';$('#cartNext').disabled=!cartItem;$('#cartRemove').disabled=!cartItem;$('#orderCustomer').textContent=student?student.name+' · '+(student.guest_trial?student.phone:student.email):'';$('#checkoutTest').classList.toggle('hidden',!config.test);$('#checkoutPay').textContent=(config.test?'테스트 결제하기 ':'결제하기 ')+fmt(price);syncPaymentAvailability()}
$('#buyBankTestPass').onclick=()=>{if(!student?.bank_test_allowed||!bankEnabled()||bundleBusy)return;const n=Number($('#bankTestDuration').value);if(![25,50,100].includes(n))return;cartItem={n,q:4,bankTest:true};saveStoredCart();$('#bankDepositor').value=student.name||'';resetCashReceiptChoice();$('#purchaseAccept').checked=false;view('cart')};
$('#buyBundle').onclick=()=>{if(!student||bundleBusy)return;let n=bundleDurationMinutes(),q=+$('#bundleQuantity').value;if(student.guest_trial&&(n!==50||q!==1))return;if(q===1&&!student.guest_trial&&!student.phone_verified&&!config.review){$('#memberPhoneTools').classList.remove('hidden');$('#memberPhone').focus();return}if(q===1&&regularPurchased()){$('#passError').textContent='체험 수강권은 신규 수강생에게만 제공됩니다.';return}if(q===1&&trialAlreadyPurchased()){$('#passError').textContent='체험 수업은 휴대폰 번호당 1회만 구매할 수 있습니다.';return}cartItem={n,q};saveStoredCart();$('#bankDepositor').value=student.name||'';$('#bankCopyStatus').textContent='';resetCashReceiptChoice();$('#purchaseAccept').checked=false;$('#checkoutError').textContent='';view('cart')};
$('#passCartLink').onclick=()=>view('cart');$('#cartBack').onclick=()=>view('passes');$('#cartRemove').onclick=()=>{cartItem=null;clearStoredCart();renderCart()};$('#cartNext').onclick=()=>{if(cartItem){if(!$('#bankDepositor').value.trim())$('#bankDepositor').value=student?.name||'';$('#bankCopyStatus').textContent='';$('#purchaseAccept').checked=false;$('#checkoutError').textContent='';view('checkout')}};$('#checkoutBack').onclick=()=>{if(!bundleBusy)view('cart')};
async function closePaymentWindow(){let old=activeWindow;activeWindow=null;if(old)try{await old.destroy()}catch(e){}bundleBusy=false;requesting=false;syncPaymentAvailability()}
$('#checkoutPay').onclick=async()=>{if(!student||!cartItem||bundleBusy||!paymentsEnabled())return;if(!$('#purchaseAccept').checked){$('#checkoutError').textContent='이용약관 및 환불규정을 확인하고 동의해 주세요.';return}let item={...cartItem},n=item.n,q=item.q;bundleBusy=true;syncPaymentAvailability();$('#checkoutError').textContent='';try{if(q===1&&!student.guest_trial&&!student.phone_verified&&!config.review)throw Error('휴대폰 인증을 완료해 주세요.');if(q===1&&regularPurchased())throw Error('체험 수강권은 신규 수강생에게만 제공됩니다.');if(q===1&&trialAlreadyPurchased())throw Error('이미 체험 수업을 구매했습니다.');if(student.policy_version!==config.policyVersion)student=(await api('student/accept-policies',{version:config.policyVersion})).student;let bank=bankSelected(),card=cardSelected();let depositor=$('#bankDepositor').value.trim();if(bank&&!depositor)throw Error('입금자명을 입력해 주세요.');let r=await api('passes/purchase',{duration:n,quantity:q,policy_version:config.policyVersion,accept:true,method:card?'card':bank?'bank':'toss',depositor:bank?depositor:'',order_before_transfer:bank&&bankAutoEnabled(),bank_test_pass:!!item.bankTest,...(bank&&config.cashReceiptEnabled?{cash_receipt_type:$('#cashReceiptType').value,cash_receipt_identifier:$('#cashReceiptNumber').value.trim()}:{})});if(bank||card){if(r.status!==(card?'card_pending':'bank_pending')||r.amount!==itemPrice(item))throw Error('주문을 확인할 수 없습니다.');rememberBankOrder(r,item);resetCashReceiptChoice();cartItem=null;clearStoredCart();$('#bankDepositor').value='';await closePaymentWindow();view('orderReceived',true);return}if(r.status!=='pending'||r.amount!==itemPrice(item))throw Error('주문 금액을 확인할 수 없습니다.');clearStoredCart();await loadToss();let widgets=TossPayments(config.clientKey).widgets({customerKey:r.customerKey});await widgets.setAmount({currency:'KRW',value:r.amount});let orderName=itemName(item);let win=await widgets.renderPaymentWindow({orderName});activeWindow=win;win.on('cancel',async()=>{if(activeWindow===win){await closePaymentWindow();$('#checkoutError').textContent='결제창을 닫았습니다.'}});win.on('paymentRequest',async()=>{if(requesting||activeWindow!==win)return;requesting=true;try{await widgets.requestPayment({orderId:r.id,orderName,successUrl:location.origin+'/payment/success',failUrl:location.origin+'/payment/fail',...(student.guest_trial?{}:{customerEmail:student.email}),customerName:student.name})}catch(err){await closePaymentWindow();$('#checkoutError').textContent=err.message||'결제 요청 실패'}})}catch(err){await closePaymentWindow();$('#checkoutError').textContent=err.message||'결제창을 열 수 없습니다.';if(bankSelected()&&String(err.message||'').includes('입금 확인 대기 중인 주문이 있습니다')){try{await loadPasses()}catch(_){ }renderCheckoutExistingBankOrder();}}};
window.addEventListener('popstate',()=>{if(bundleBusy)closePaymentWindow();if(location.pathname.startsWith('/public/')){location.reload();return}view(viewForRoute(new URLSearchParams(location.search).get('page'))||'account',true)});
function loadToss(){return new Promise((resolve,reject)=>{if(window.TossPayments)return resolve();let s=document.createElement('script');s.src='https://js.tosspayments.com/v2/standard';s.onload=resolve;s.onerror=()=>reject(Error('결제 서비스를 불러올 수 없습니다.'));document.head.append(s)})}
$('#prev').onclick=()=>{if(--month<0){month=11;year--}renderCal()};$('#next').onclick=()=>{if(++month>11){month=0;year++}renderCal()};// Local preview only: browser data is not a secure account database.
const teacherDigest='9e641b7866f3ad94a3f8738261fa94f7af6deb0f506aa9353750c6ace7c3f685';
async function digest(value){if(!globalThis.crypto?.subtle)throw Error('Open this preview in a modern browser, or run the shared server.');return [...new Uint8Array(await crypto.subtle.digest('SHA-256',new TextEncoder().encode(value)))].map(x=>x.toString(16).padStart(2,'0')).join('')}
function localStudents(){try{return JSON.parse(previewStore.getItem('blissful-students-preview-v1')||'[]')}catch{return []}}
function setLocalStudents(rows){previewStore.setItem('blissful-students-preview-v1',JSON.stringify(rows))}
function safeStudent(r){return {id:r.id,name:r.name,email:r.email,phone:r.phone,phone_verified:r.phone_verified||0,username:r.username||null,english_first_name:r.english_first_name||'',english_last_name:r.english_last_name||'',english_middle_initial:r.english_middle_initial||'',public_id:englishDisplayName(r.english_first_name,r.english_last_name,r.english_middle_initial)||r.public_id||r.username||null,avatar:r.avatar||null,booking_reminder:!!r.booking_reminder,renewal_reminder:!!r.renewal_reminder,email_notifications:r.email_notifications!==false&&r.email_notifications!==0,push_notifications:!!r.push_notifications,admin_change_reminder:!!r.admin_change_reminder,booking_reminder_email:notificationValue(r,'booking_reminder_email'),booking_reminder_push:notificationValue(r,'booking_reminder_push'),renewal_reminder_email:notificationValue(r,'renewal_reminder_email'),renewal_reminder_push:notificationValue(r,'renewal_reminder_push'),admin_change_reminder_email:notificationValue(r,'admin_change_reminder_email'),admin_change_reminder_push:notificationValue(r,'admin_change_reminder_push'),...Object.fromEntries(notificationKeys.map(k=>[k,notificationValue(r,k)])),watch_date:r.watch_date||'',watch_start:r.watch_start||'',watch_duration:r.watch_duration||'50'}}
function syncCustomFocus(){const custom=$('#lessonFocus').value==='기타 (직접입력)';$('#customFocusLabel').classList.toggle('hidden',!custom);$('#customFocus').disabled=!custom;$('#customFocus').required=custom;}$('#lessonFocus').onchange=syncCustomFocus;syncCustomFocus();

let certificateGeneration=0,certificateData=null,certificateOwner=null;
function clearCertificatePreview(){
 certificateData=null;certificateOwner=null;$('#certificatePreviewBody').replaceChildren();
 if($('#certificateDialog').open)$('#certificateDialog').close();
}
function syncCertificateKind(){
 const custom=$('#certificateSubject').value==='other';
 $('#certificateSubjectDetailLabel').classList.toggle('hidden',!custom);
 $('#certificateSubjectDetail').disabled=!custom;
 $('#certificatePreview').disabled=local||!!config.review||!student||admin||!$('#certificateStart').value||!$('#certificateEnd').value||$('#certificateStart').value>$('#certificateEnd').value||(custom&&!$('#certificateSubjectDetail').value.trim());
 $('#certificateHint').textContent=$('#certificateAttendance').checked?'출석·결석 횟수, 총 수강시간 및 출석률을 포함합니다.':'수강 등록 사실만 확인하며 출석 여부는 증명하지 않습니다.';
}
async function loadCertificates(){
 const generation=++certificateGeneration,owner=student?.id;
 clearCertificatePreview();$('#certificateStart').value='';$('#certificateEnd').value='';$('#certificateAttendance').checked=false;$('#certificateSubject').value='english';$('#certificateSubjectDetail').value='';
 $('#certificateStatus').textContent='';syncCertificateKind();
 if(!owner||admin||student.guest_trial||local||config.review){$('#certificateStatus').textContent='정식 회원 계정에서 발급할 수 있습니다.';return;}
 try{
  const d=await api('student/certificates');
  if(generation!==certificateGeneration||student?.id!==owner||admin)return;
  const orders=d.orders||[];if(orders.length){const min=orders.map(r=>r.start).sort()[0],max=orders.map(r=>r.end).sort().at(-1);for(const id of ['certificateStart','certificateEnd']){const input=$('#'+id);input.min=min;input.max=max;}$('#certificateStart').value=min;$('#certificateEnd').value=d.today<max?d.today:max;}else $('#certificateStatus').textContent='발급 가능한 수강권이 없습니다.';
  syncCertificateKind();
 }catch(e){if(generation===certificateGeneration&&student?.id===owner)$('#certificateStatus').textContent=e.message;}
}
function renderCertificate(d,el){
 el.replaceChildren();el.classList.add('study-certificate');
 const include=d.include_attendance===true;
 const brand=make('div','certificate-brand');
 const logo=make('img','certificate-brand-logo');
 logo.alt='';logo.src='/blissful-footer-wordmark.png';logo.decoding='async';
 logo.addEventListener('error',()=>{logo.hidden=true;},{once:true});
 brand.append(logo,make('div','certificate-brand-name','Blissful English Studio'));
 el.append(brand,make('h1','',include?'수강 및 출석확인증':'수강확인증'),make('p','certificate-english',include?'Certificate of Enrollment and Attendance':'Certificate of Enrollment'));
 const rows=[['수강생 성명',d.name],['수강과목',d.course]];
 if(d.subject_detail)rows.push(['세부 과목 (수강생 지정)',d.subject_detail]);
 rows.push(['수강기간',d.start+' ~ '+d.end]);if(!d.period)rows.push(['등록 수강 횟수',d.duration+'분 × '+d.quantity+'회']);
 const enrollment=make('section','certificate-enrollment');
 enrollment.append(make('h2','certificate-section-title','수강 정보'));
 for(const [label,value] of rows){const row=make('div','receipt-line');row.append(make('span','',label),make('b','',String(value)));enrollment.append(row);}
 el.append(enrollment);
 if(include){
  const attendance=make('section','certificate-attendance');
  attendance.append(make('h2','certificate-section-title','출석 정보'));
  const stats=make('div','certificate-stats');
  for(const [label,value] of [['출석 횟수',d.attended+'회'],['결석 횟수',d.absent+'회'],['출석률',d.rate==null?'산정 전':d.rate+'%']]){
   const stat=make('div','certificate-stat');stat.append(make('span','',label),make('b','',value));stats.append(stat);
  }
  const total=make('div','certificate-total');
  total.append(make('span','','총 수강시간'),make('b','',d.minutes+'분'+(d.minutes>=60?' ('+Math.floor(d.minutes/60)+'시간'+(d.minutes%60?' '+d.minutes%60+'분':'')+')':'')));
  attendance.append(stats,total);el.append(attendance);
 }
 if(include&&d.scheduled>0){
  el.append(make('p','certificate-statement','위 수강생의 수강 등록 및 출석 기록을 확인합니다.'));
  el.append(make('p','receipt-notice','출석률 = 출석 횟수 ÷ (출석 횟수 + 결석 횟수) × 100. 종료된 예약 기준이며 취소·예정 수업은 제외됩니다.'));
  if(d.split)el.append(make('p','receipt-notice','여러 수강권을 나누어 사용한 수업은 각 해당 확인증에 집계될 수 있습니다. 확인증 간 횟수·시간을 합산할 때 중복에 유의해 주세요.'));
 }else if(include) el.append(make('p','certificate-statement','위 수강생이 상기 강좌에 등록하였음을 확인합니다. 발급일 현재 해당 수강권으로 종료된 수업 기록이 없어 출석률은 산정하지 않습니다.'));
 else el.append(make('p','certificate-statement','위 수강생이 상기 강좌에 등록하였음을 확인합니다. 본 서류는 출석 여부를 증명하지 않습니다.'));
 el.append(make('p','certificate-issued','발급일: '+d.issued));
 const signature=make('div','certificate-signature');
 signature.append(make('span','certificate-signature-label','담당 강사 · Instructor'),make('b','certificate-instructor',d.instructor||'Karen'));
 const sign=make('span','certificate-signature-script',d.instructor||'Karen');
 sign.setAttribute('aria-label','강사명 자동 서명 표시: '+(d.instructor||'Karen'));
 signature.append(sign,make('span','certificate-signature-caption','강사명 자동 서명 · Electronic name signature'));
 el.append(signature);
 const issuer=(d.issuer||[]).filter(item=>['상호명','사업자등록번호','사업장 주소'].includes(item.label));
 const footer=issuer.map(item=>item.label==='상호명'?item.value:item.label+' '+item.value);
 footer.push('Blissful English Studio 시스템에서 발급한 서류입니다.');
 el.append(make('p','certificate-footer-line',footer.join(' · ')));
}
$('#certificateStart').onchange=$('#certificateEnd').onchange=$('#certificateAttendance').onchange=$('#certificateSubject').onchange=$('#certificateSubjectDetail').oninput=()=>{certificateGeneration++;clearCertificatePreview();syncCertificateKind();};
$('#certificatePreview').onclick=async()=>{
 if(!student||admin||local||config.review)return;
 const owner=student.id,generation=++certificateGeneration,btn=$('#certificatePreview');
 const subject=$('#certificateSubject').value;
 const params=new URLSearchParams({start:$('#certificateStart').value,end:$('#certificateEnd').value,attendance:$('#certificateAttendance').checked?'1':'0',subject});
 if(subject==='other')params.set('subject_detail',$('#certificateSubjectDetail').value.trim());
 clearCertificatePreview();btn.disabled=true;$('#certificateStatus').textContent='';
 try{
  const d=await api('student/certificates?'+params.toString());
  if(generation!==certificateGeneration||student?.id!==owner||admin||$('#profile').dataset.activePane!=='certificates'||currentStudioView!=='profile')return;
  certificateData=d;certificateOwner=owner;$('#certificateDialogTitle').textContent=d.include_attendance?'수강 및 출석확인증':'수강확인증';renderCertificate(d,$('#certificatePreviewBody'));$('#certificateDialog').showModal();
 }catch(e){if(generation===certificateGeneration&&student?.id===owner)$('#certificateStatus').textContent=e.message;}
 finally{if(generation===certificateGeneration)syncCertificateKind();}
};
$('#certificateClose').onclick=clearCertificatePreview;
$('#certificateDialog').addEventListener('close',()=>{certificateData=null;certificateOwner=null;$('#certificatePreviewBody').replaceChildren();});
$('#certificatePrint').onclick=async()=>{
 if(!certificateData||!student||student.id!==certificateOwner||admin)return;
 const data=certificateData,owner=certificateOwner,btn=$('#certificatePrint'),el=$('#printReceipt');
 if(btn.disabled)return;
 btn.disabled=true;
 try{
  renderCertificate(data,el);
  const logo=el.querySelector('.certificate-brand-logo');
  if(logo){try{await logo.decode();}catch(e){logo.hidden=true;}}
  if(certificateData!==data||!student||student.id!==owner||admin||!$('#certificateDialog').open)return;
  $('#certificateDialog').close();
  document.body.classList.add('printing-receipt');
  window.print();
 }finally{btn.disabled=false;document.body.classList.remove('printing-receipt');el.replaceChildren();el.classList.remove('study-certificate');}
};

function placeReservationCard(target){const slot=$(target==='profile'?'#profileReservationSlot':'#bookingUpcomingSlot'),card=$('#upcomingCard');if(slot&&card&&card.parentElement!==slot)slot.append(card);}
function selectBookingPane(pane='new'){const el=$('#student');el.dataset.bookingPane=pane;for(const b of el.querySelectorAll('[data-booking-pane]'))b.setAttribute('aria-pressed',String(b.dataset.bookingPane===pane));if(pane==='upcoming')paginateBookingRows();}
for(const b of document.querySelectorAll('[data-booking-pane]'))b.addEventListener('click',()=>selectBookingPane(b.dataset.bookingPane));
// Navigation preferences are deliberately in-memory and scoped to the current student.
let navigationStudent='',navigationChoices={learning:'journey',profile:'history'};
function navigationPreferences(){
 const owner=student&&!admin&&!student.guest_trial&&!config.review?String(student.id||''):'';
 if(owner!==navigationStudent){navigationStudent=owner;navigationChoices={learning:'journey',profile:'history'}}
 return navigationChoices;
}
function rememberNavigationChoice(key,value){const state=navigationPreferences();if(navigationStudent)state[key]=value;}
function preferredLearningTab(){
 const explicit=new URLSearchParams(location.search).get('tab');
 if(['journey','vocab','lessons'].includes(explicit))return explicit;
 return navigationPreferences().learning;
}
function selectProfilePane(pane,refreshHistory=true){
 const profile=$('#profile');if(!['history','certificates','messages','personal','notifications','voice','reservations','bookingHistory'].includes(pane))return;
 rememberNavigationChoice('profile',pane);const previous=profile.dataset.activePane;profile.dataset.activePane=pane;placeReservationCard(pane==='reservations'?'profile':'booking');if(['reservations','bookingHistory'].includes(pane)&&student&&!admin){loadHistory().catch(e=>{$('#bookingEventList').textContent=e.message;$('#upcomingRecords').textContent=e.message;});}
 for(const button of profile.querySelectorAll('[data-profile-pane]'))button.setAttribute('aria-pressed',String(button.dataset.profilePane===pane));
 if(previous==='certificates'&&pane!=='certificates'){certificateGeneration++;clearCertificatePreview();}
 if(pane==='certificates')loadCertificates();
 if(previous==='voice'&&pane!=='voice')stopProfileVoice();
 if(previous==='messages'&&pane!=='messages')window.clearProfileDirectMessages?.();
 if(pane==='messages'&&student&&!admin&&!student.guest_trial)window.loadProfileDirectMessages?.();
 if(refreshHistory&&pane==='history'&&student&&!admin)loadPasses().catch(e=>{$('#passOrders').textContent=e.message});
}
for(const button of document.querySelectorAll('#profile [data-profile-pane]'))button.addEventListener('click',()=>selectProfilePane(button.dataset.profilePane));
$('#profilePhotoEdit').onclick=()=>{const editor=$('#profilePhotoEditor');editor.hidden=!editor.hidden;$('#profilePhotoEdit').setAttribute('aria-expanded',String(!editor.hidden));};
let profileReturn='myLessons';
function openProfile(from='myLessons'){if(!student)return;$('#withdrawForm').reset();$('#withdrawDetails').open=false;$('#withdrawError').textContent='';profileReturn=from;$('#profileError').textContent='';$('#profileSuccess').classList.add('hidden');view('profile');}
$('#profileNav').onclick=()=>openProfile();

$('#withdrawForm').onsubmit=async e=>{
 e.preventDefault();if(!student)return;const f=e.target,password=f.elements.password.value,withdraw_reason=f.elements.withdraw_reason.value||'prefer_not',withdraw_detail=withdraw_reason==='prefer_not'?'':f.elements.withdraw_detail.value.trim(),btn=$('#withdrawSubmit'),errBox=$('#withdrawError');if(btn.disabled)return;errBox.textContent='';if(!f.elements.confirm.checked){errBox.textContent='Please confirm account closure. / 탈퇴에 동의해 주세요.';return;}btn.disabled=true;
 try{
  if(local){const id=student.id,rows=localStudents(),r=rows.find(x=>x.id===id);if(!r||r.hash!==await digest(r.salt+':'+password))throw Error('현재 비밀번호가 올바르지 않습니다.');const orders=allOrders(),bookings=load();const isDemoOrder=o=>o.student_id===id&&o.status==='demo'&&!o.paymentKey;const isDemoBooking=b=>b.student_id===id&&b.status==='demo'&&!b.paymentKey&&(!b.pass_order||orders.some(o=>o.id===b.pass_order&&isDemoOrder(o)));const upcoming=b=>new Date(b.date+'T'+b.end+':00+09:00').getTime()>Date.now();if(orders.some(x=>x.student_id===id&&['pending','processing','review'].includes(x.status))||bookings.some(x=>x.student_id===id&&['pending','processing','review'].includes(x.status)))throw Error('A payment is pending or under review. Contact the studio first.');if(bookings.some(x=>x.student_id===id&&['paid','demo'].includes(x.status)&&upcoming(x)&&!isDemoBooking(x)))throw Error('예정된 수업을 먼저 정리해 주세요.');if(orders.some(x=>x.student_id===id&&['paid','demo'].includes(x.status)&&x.remaining>0&&!isDemoOrder(x)))throw Error('남은 수강권을 먼저 정리해 주세요.');saveOrders(orders.map(o=>isDemoOrder(o)?{...o,remaining:0}:o));save(bookings.map(x=>x.student_id===id?{...x,status:isDemoBooking(x)&&upcoming(x)?'cancelled':x.status,name:'Former student',email:'',phone:'',focus:'',reason:''}:x));saveComments(localComments().filter(x=>x.student_id!==id));extraSave(extraRows().filter(x=>x.owner!==id&&x.referrer!==id));StudioWithdrawals.saveLocal([...StudioWithdrawals.readLocal(),{name:r.name,withdrawn_at:Date.now()/1000,reason:withdraw_reason,detail:withdraw_detail}]);setLocalStudents(rows.filter(x=>x.id!==id));}
  else {const result=await api('student/withdraw',{password,confirm:true,withdraw_reason,withdraw_detail});if(!result.ok)throw Error('회원탈퇴를 확인할 수 없습니다.');}
 }catch(err){errBox.textContent=err.message;btn.disabled=false;return;}
 // Account deletion has committed. Do not let a later UI error prevent logout.
 student=null;admin=false;passOrders=[];passOrdersOwner=null;signupStatusEpoch++;signupVerifiedEmail='';signupWaitingEmail='';signupEmailEdited=false;
 try{sessionStorage.removeItem('blissful-trial-intent');}catch{}
 if(!local){location.replace(location.pathname+'?account=closed');return;}
 f.reset();$('#withdrawDetails').open=false;$('#studentForm').reset();setTrialIntent(false);resetEdit();mode(false);view('account');showAccountMessage('회원탈퇴가 완료되었습니다.');btn.disabled=false;
};

$('#profileForm').onsubmit=async e=>{e.preventDefault();if(!student)return;let f=e.target,x=Object.fromEntries(new FormData(f));x.name=x.name.trim();x.email=x.email.trim().toLowerCase();x.phone=x.phone.trim();$('#profileError').textContent='';$('#profileSuccess').classList.add('hidden');$('#profileSave').disabled=true;try{if(!x.name||x.name.length>100||!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(x.email)||x.email.length>200||x.phone.length>40)throw Error('연락처를 확인해 주세요.');if(local){let rows=localStudents(),r=rows.find(r=>r.id===student.id);if(!r)throw Error('다시 로그인해 주세요.');if(x.email!==r.email){if(!x.password||r.hash!==await digest(r.salt+':'+x.password))throw Error('이메일을 변경하려면 현재 비밀번호를 입력해 주세요.');if(rows.some(o=>o.id!==r.id&&o.email===x.email))throw Error('사용할 수 없는 이메일입니다.');}Object.assign(r,{name:x.name,email:x.email,phone:x.phone});setLocalStudents(rows);student=safeStudent(r)}else {let response=await api('student/profile',x);if(response.verificationRequired){student=null;passOrders=[];view('account');mode(false);showAccountMessage(response.delivery?'새 이메일 인증 후 다시 로그인해 주세요.':'이메일이 변경되었습니다. 인증메일을 재발송해 새 주소를 인증해 주세요.');return}student=response.student;}f.elements.password.value='';$('#profileSuccess').classList.remove('hidden')}catch(err){$('#profileError').textContent=err.message}finally{$('#profileSave').disabled=false}};
function syncAdminNavigation(){
 const teacher=!!admin&&!student&&!config.review;
 document.body.classList.toggle('compact-admin-nav',teacher);
 $('#extraNav .header-menu-label').textContent=teacher?'Students':'Student management';
 $('#boardNav').classList.toggle('hidden',!teacher);$('#boardNav').hidden=!teacher;
 for(const nav of document.querySelectorAll('.admin-community-tabs'))nav.hidden=!teacher;
 const active={teacher:'adminCalendarNav',extras:'extraNav',adminAllNotesPage:'extraNav',adminMaterialsPage:'extraNav',accountingPage:'accountingNav',teacherMessagesPage:'teacherMessagesNav',sevenBeatitudes:'boardNav',dailyBeatitudes:'boardNav',reviews:'boardNav',teacherReaderPage:'teacherReaderNav',studentJournalPage:'teacherJournalNav',teacherProfile:'teacherProfileNav'}[currentStudioView];
 for(const id of ['adminCalendarNav','extraNav','accountingNav','teacherMessagesNav','boardNav','teacherReaderNav','teacherJournalNav','teacherProfileNav']){
  const b=$('#'+id);if(teacher&&id===active)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current');
 }
}
document.querySelectorAll('[data-admin-community]').forEach(b=>b.addEventListener('click',()=>{if(admin&&!student&&!config.review)view(b.dataset.adminCommunity)}));
function syncSessionActions(){
 syncPaymentNoticeOwner();
 if(bookingSuccessOwner&&student?.id!==bookingSuccessOwner)clearBookingSuccess();
 if(passOrdersOwner!==student?.id||admin){manualPaymentReceipts=[];studentManualTransactions=[];$('#studentManualTransactions')?.replaceChildren();$('#studentManualReceipts')?.replaceChildren();const manual=$('#manualReceiptDialog');if(manual?.open&&!admin)manual.close();const viewReceipt=$('#manualReceiptViewDialog');if(viewReceipt?.open)viewReceipt.close();}
 const role=student?'student':admin?'teacher':'guest';
 if(role==='teacher')window.blissfulAnalytics?.excludeTeacher();
 for(const [id,visible] of [['headerStudentSignIn',role==='guest'],['studentLogout',role==='student'],['teacherLogout',role==='teacher'],['teacherJournalNav',role==='teacher'&&!config.review]]){
  const control=$('#'+id);control.hidden=!visible;control.classList.toggle('hidden',!visible);
 }
 document.body.dataset.studioSessionRole=role;
 // Account identity and essential menu state must not depend on optional widgets.
 const signed=role!=='guest',member=role==='student',guestTrial=!!student?.guest_trial;
 if(signed)$('#guestLoginNotice')?.classList.add('hidden');
 for(const [id,visible] of [['studentNav',member],['bookNav',member&&!guestTrial],['profileNav',member&&!guestTrial],['guestAccessCard',!signed],['guestIntro',!signed]]){
  const el=$('#'+id);if(el){el.hidden=!visible;el.classList.toggle('hidden',!visible);}
 }
}
function syncLearningPageTitle(){
 const learningTitle=$('#historyGreetingText');
 const learningName=String(student?.english_first_name||'').trim();
 if(learningTitle)learningTitle.textContent=learningName?learningName+"'s Learning":'My Learning';
}
let referralViewOwner=null;function syncNav(){navigationPreferences();syncSessionActions();window.studioSevenBeatitudes?.sync?.();if(!student||admin||student.id!==certificateOwner)clearCertificatePreview();document.body.classList.toggle('studio-member-nav',!!student&&!admin);document.body.classList.toggle('studio-visitor-nav',!student&&!admin);if(!student||admin||student.guest_trial){for(const id of ['lessonNotesListDialog','lessonNoteDialog']){const d=$('#'+id);if(d.open)d.close()}}for(const id of ['boardSearch','dailySearch']){const visible=!!student&&!admin&&!student.guest_trial&&!config.review;const label=$('#'+id+'ActivityLabel'),sel=$('#'+id+'Activity');label.hidden=!visible;if(!visible||sel.dataset.owner!==student?.id)sel.value='all';sel.dataset.owner=student?.id||'';}const referralOwner=student&&!student.guest_trial&&!admin?student.id:null;$('#profileReferralCard').classList.toggle('hidden',referralOwner===null);if(referralViewOwner!==referralOwner){referralViewOwner=referralOwner;$('#refCode').textContent='';$('#referralEntries').replaceChildren();$('#referralStatus').textContent='';$('#referralForm').reset();}document.body.classList.toggle('teacher-workspace',!!admin);let signed=!!student||admin;for(const b of document.querySelectorAll('[data-calendar-subscribe]'))b.hidden=!student||admin||student.guest_trial||local||config.review;if(!student||admin||calendarSubscriptionOwner&&calendarSubscriptionOwner!==student.id)clearCalendarSubscription();$('#dailyFooterCta').hidden=signed;$('#aboutTrialStart').classList.toggle('hidden',signed);$('#aboutStart').textContent=student?'수강권 충전':'회원가입';$('#aboutNav').classList.remove('hidden');$('#aboutNav').hidden=false;$('#extraNav').classList.toggle('hidden',!admin);$('#extraNav .header-menu-label').textContent='Student management';const nameAdmin=document.querySelector('.business-name-admin');if(nameAdmin){nameAdmin.disabled=!!admin||!!config.review||!!publicPage?.review;if(nameAdmin.disabled)nameAdmin.removeAttribute('aria-label');else nameAdmin.setAttribute('aria-label',nameAdmin.textContent+' · 관리자 로그인');}$('#adminCalendarNav').classList.toggle('hidden',!admin);$('#accountingNav').classList.toggle('hidden',!admin||!!student||!!config.review);$('#accountingNav').hidden=!admin||!!student||!!config.review;for(const k of ['adminModeratorNav','adminDailyModeratorNav']){$('#'+k).classList.add('hidden');$('#'+k).hidden=true;}$('#studentNav').classList.toggle('hidden',!student||!!admin);$('#studentNav').hidden=!student||!!admin;$('#studentNav .header-menu-label').textContent='My Learning';for(let key of ['bookNav','profileNav']){const navButton=$('#'+key);navButton.classList.toggle('hidden',!student);navButton.hidden=!student;}$('#profileNav .header-menu-label').textContent='My Profile';$('#passNav').classList.toggle('hidden',admin);$('#passNav').classList.remove('login-needed');$('#passNav .header-menu-label').textContent=student?'수강권 충전':'예약 가능 시간';$('#guestIntro').classList.toggle('hidden',signed);$('#guestAccessCard').classList.toggle('hidden',signed);syncLearningPageTitle();$('#guestTrialOpen').classList.toggle('hidden',signed);$('#guestTrialNav').classList.toggle('hidden',signed);$('#guestTrialNav').hidden=signed;$('#mobileTrialShortcut').classList.toggle('hidden',signed);for(const k of ['profileNav','reviewNav']){const el=$('#'+k);if(!el)continue;const hide=k==='profileNav'?(!student||!!student.guest_trial):false;el.classList.toggle('hidden',hide);el.hidden=hide;}if(student?.guest_trial){$('#passNav .header-menu-label').textContent='체험 수강권';$('#studentNav .header-menu-label').textContent='예약 내역';$('#bookNav').classList.toggle('hidden',!hasBookableTrial());$('#bookNav').hidden=!hasBookableTrial();}for(const sync of [syncLearningNav,syncTrialAvailability,syncMobileNav,syncInlineEditors,syncQuestionNav,syncAdminNavigation]){try{sync()}catch(e){console.error('Optional navigation update failed',e)}}if(!qaIdentity()&&$('#directDialog').open)$('#directDialog').close();window.StudioNativeBridge?.sync();}
// All full-page navigation starts at the document top, not at the old view's offset.
let pageScrollEpoch=0;
if('scrollRestoration' in history)history.scrollRestoration='manual';
function resetPageScroll(){
 const epoch=++pageScrollEpoch;
 const top=()=>{window.scrollTo({top:0,left:0,behavior:'instant'});const root=document.scrollingElement;if(root){root.scrollTop=0;root.scrollLeft=0}};
 top();
 requestAnimationFrame(()=>{if(epoch===pageScrollEpoch)top()});
}
function view(id,replaceRoute=false,options={}){if(id==='board'||id==='moderator')id='sevenBeatitudes';if(currentStudioView==='adminMaterialsPage'&&id!==currentStudioView&&!leaveMaterialEditor()){if(replaceRoute&&materialEditorURL)history.replaceState({},'',materialEditorURL);return false;}if(['board','dailyBeatitudes','moderator','dailyModerator'].includes(currentStudioView)&&id!==currentStudioView&&!allowCommunityNavigation()){if(replaceRoute){const u=new URL(location.href);u.searchParams.set('page',studioRoutes[currentStudioView]);history.replaceState({},'',u.href)}return false;}if(currentStudioView==='teacherMessagesPage'&&id!==currentStudioView&&!canLeaveTeacherReply()){if(replaceRoute){const u=new URL(location.href);u.searchParams.set('page',studioRoutes[currentStudioView]);history.replaceState({},'',u.href)}return false;}if(currentStudioView==='studentJournalPage'&&id!==currentStudioView&&window.studentJournal?.beforeLeave(()=>view(id,replaceRoute,options),()=>{if(replaceRoute){const u=new URL(location.href);u.searchParams.set('page','my-journal');history.replaceState({},'',u.href)}}))return;$('#headerCommunity').open=false;if(currentStudioView==='extras'&&id!=='extras')detachNoteDraft($('#noteForm'));if(currentStudioView==='profile'&&id!=='profile')clearCalendarSubscription();if(!sessionReady){sessionStatus('로그인 상태를 확인하고 있습니다.');if(!local&&['loginPage','signupPage'].includes(id)){const u=new URL('/',location.origin);u.searchParams.set('page',studioRoutes[id]);if(location.pathname!==u.pathname||location.search!==u.search)location.assign(u.href);}return}if(currentStudioView==='teacherReaderPage'&&id!==currentStudioView)window.teacherReader?.stop();if(id==='teacherReaderPage'&&!qaIdentity())id=student?'myLessons':'account';if(id==='studentMaterialsPage'&&student&&(student.guest_trial||config.review))id='myLessons';if(id==='studentJournalPage'&&((!admin&&!student)||student?.guest_trial||config.review||local))id=student?'myLessons':'account';if(currentStudioView==='studentMaterialsPage'&&id!==currentStudioView)clearStudentMaterials();if(typeof inlineStudyPanels!=='undefined'&&currentStudioView!==id)suspendInlineStudy();if(id!=='profile'&&currentStudioView==='profile'){stopProfileVoice();certificateGeneration++;clearCertificatePreview();}if(document.getElementById('learningToolsDialog')?.open&&learningMode==='readaloud'&&currentStudioView!==id)learningDialog.close();if(['adminAllNotesPage','adminMaterialsPage','teacherProfile','teacherMessagesPage','accountingPage'].includes(id)&&(!admin||student||config.review))id='account';if(publicPage&&!publicInitializing){publicNavigate(id);return;}if(id==='dailyModerator')id='dailyBeatitudes';$('#guestLoginNotice').classList.add('hidden');if(student?.guest_trial&&['profile','extras','board','teacher','loginPage','signupPage'].includes(id)&&!(id==='teacher'&&adminLoginIntent))id='student';if(id==='purchaseHistory')id=student?.guest_trial?'passes':'profile';placePurchaseHistory();if(id==='extras'&&!admin)id=student?'myLessons':'account';if(['moderator','dailyModerator'].includes(id)&&(!admin||student||config.review))id='account';if(config.review&&id==='teacher')id='account';if(student&&id==='teacher'&&!adminLoginIntent)id='myLessons';if(id!=='teacher')adminLoginIntent=false;if(!student&&studentPrivateViews.has(id)&&!(admin&&id==='studentJournalPage')){pendingStudentView=id;id='loginPage';}if((student||admin)&&['loginPage','signupPage'].includes(id))id=student?'student':'teacher';if(id==='checkout'&&!cartItem)id='passes';ensureBankOrderReceived();if(id!=='student'){slotWatchMode=false;slotWatchChoice=null;clearBookingSuccess();}if(currentStudioView!==id&&currentStudioView==='teacherMessagesPage')clearTeacherMessages();if(currentStudioView!==id&&['adminAllNotesPage','adminMaterialsPage'].includes(currentStudioView))clearTeacherWorkspace(currentStudioView);if(id!=='profile')window.clearProfileDirectMessages?.();if(currentStudioView==='teacherProfile'&&id!=='teacherProfile'){stopTeacherProfileVoice();const backup=$('#databaseBackupPanel');backup.open=false;$('#databaseBackupForm').elements.password.value='';$('#systemStatusPanel').open=false;}if(currentStudioView==='studentJournalPage'&&id!==currentStudioView)window.studentJournal?.close();currentStudioView=id;window.studioSevenBeatitudes?.setLearningContext?.(id==='sevenBeatitudes'&&(options.blessingFromLearning===true||(replaceRoute&&new URLSearchParams(location.search).get('blessing')==='learning')));$('#adminSwitchNotice').hidden=!(id==='teacher'&&student&&!admin);window.blissfulAnalytics?.view(id,{excluded:local||admin||!!config.review||!!window.studioStudentPreview,signed:!!student});let auth=['loginPage','signupPage'].includes(id);let display=auth?'authPage':id;let route=studioRoutes[id];if(!window.studioStudentPreview&&!local&&!publicPage&&!publicInitializing){let u=new URL(location.href);if(u.pathname.startsWith('/public/')||u.pathname==='/admin-login'){u.pathname='/';u.search='';}if(route)u.searchParams.set('page',route);else u.searchParams.delete('page');if(route!==sharedTarget.page)u.searchParams.delete('post');if(id!=='loginPage'&&id!=='signupPage')pendingStudentView=null;if(id==='loginPage'&&studentPrivateViews.has(pendingStudentView))u.searchParams.set('returnPage',studioRoutes[pendingStudentView]);else u.searchParams.delete('returnPage');if(id!=='loginPage')u.searchParams.delete('expired');if(id==='sevenBeatitudes'&&(options.blessingFromLearning===true||(replaceRoute&&u.searchParams.get('blessing')==='learning')))u.searchParams.set('blessing','learning');else u.searchParams.delete('blessing');if(id!=='myLessons')u.searchParams.delete('tab');else if(['journey','vocab','lessons'].includes(options.learningTab))u.searchParams.set('tab',options.learningTab);else if(!replaceRoute&&!u.searchParams.has('tab'))u.searchParams.set('tab',navigationPreferences().learning);if(u.href!==location.href)history[replaceRoute||!route?'replaceState':'pushState']({},'',u.href)}if(auth){mode(id==='signupPage');if(registerMode)refreshSignupStatus()}if(['cart','checkout'].includes(id))renderCart();if(id==='orderReceived')renderBankOrderReceived();for(let name of ['student','teacher','account','myLessons','profile','board','dailyBeatitudes','sevenBeatitudes','extras','reviews','moderator','dailyModerator','passes','about','authPage','cart','checkout','orderReceived','guestTrialPage','adminAllNotesPage','adminMaterialsPage','teacherProfile','teacherMessagesPage','accountingPage','studentMaterialsPage','teacherReaderPage','studentJournalPage'])$('#'+name)?.classList.toggle('hidden',name!==display&&!(display==='studentMaterialsPage'&&name==='myLessons'));if(id==='account'){$('#guestCalendarMessage').classList.add('hidden');$('#guestPassMessage').classList.add('hidden');renderHomeCalendar()}syncNav();if(id==='reviews'){syncReviewForm();loadReviews().catch(e=>$('#reviewStatus').textContent=e.message)}if(id==='extras'){if(admin){resetStudentDirectory(!options.studentOwner);if(options.studentOwner){extraOwner=options.studentOwner;setStudentDirectoryMode();}}if(student||admin)loadExtras().catch(e=>$('#extraStatus').textContent=e.message)}if(id==='dailyBeatitudes')loadDaily();if(id==='sevenBeatitudes')openCommunityFeed();if(id==='dailyModerator'&&admin)loadDailyAdmin();if(id==='accountingPage'&&admin)loadAccounting().catch(e=>$('#accountingStatus').textContent=e.message);if(id==='teacher'&&admin)refresh().catch(e=>$('#adminError').textContent=e.message);if(id==='student'){placeReservationCard('booking');selectBookingPane('new');if(student?.guest_trial&&student.guest_focus&&!editing){const topic=$('#lessonFocus');const match=Array.from(topic.options).some(o=>o.value===student.guest_focus);topic.value=match?student.guest_focus:'기타 (직접입력)';$('#customFocus').value=match?'':student.guest_focus;syncCustomFocus()}$('#bookingCalendarMessage').classList.add('hidden');renderBalances($('#passBalances'));renderDur();renderSlots();summary();loadHistory().catch(e=>{$('#upcomingRecords').textContent=e.message;$('#bookingEventList').textContent='예약 기록을 불러오지 못했습니다. '+e.message;$('#bookingEventPager').replaceChildren()})}if(student)loadPasses().catch(e=>{$('#passError').textContent=e.message;$('#error').textContent=e.message});if(id==='studentMaterialsPage'){selectMyLessonTab('materials');if(replaceRoute)refreshStudentMaterials();}if(id==='myLessons'){refreshGarden();void refreshLearningOverview();const tab=['journey','vocab','lessons'].includes(options.learningTab)?options.learningTab:preferredLearningTab();selectMyLessonTab(tab,!!options.focusTab);loadHistory().catch(e=>$('#studentRecords').textContent=e.message).then(()=>{if(currentStudioView==='myLessons'&&canViewMyNotes())return loadVocabulary()}).catch(e=>$('#vocabStatus').textContent=e.message)}if(id==='profile'){selectProfilePane(navigationPreferences().profile,false);$('#profilePhotoEditor').hidden=true;$('#profilePhotoEdit').setAttribute('aria-expanded','false');if(student){renderAvatar();renderProfileVoice();const f=$('#profileForm');for(const n of ['name','email','phone'])f.elements[n].value=student[n]||'';f.elements.password.value='';}renderNotificationSettings();renderPublicId();}if(id==='teacherProfile'){renderTeacherProfileVoice();loadTeacherQaPrefs();StudioTeacherIdentity.load();void window.teacherReader?.loadPolicy();}if(id==='teacherReaderPage'){window.teacherReader?.open();if(options.resumeReader)void window.teacherReader?.resumeLatest();}if(id==='studentJournalPage')window.studentJournal?.open(options.journalPane);if(id==='passes'&&student&&!student.guest_trial&&!admin){loadStudentTools().catch(e=>$('#referralStatus').textContent=e.message);}resetPageScroll()}
// Localize native required-field prompts on the student account form.
$('#studentForm').addEventListener('invalid', event => {
 const field=event.target;
 if(field.validity.valueMissing) field.setCustomValidity('이 항목을 입력해 주세요.');
}, true);
for(const eventName of ['input','change','reset']) $('#studentForm').addEventListener(eventName,event=>{
 if(eventName==='reset'){for(const field of event.currentTarget.elements) if(field.setCustomValidity) field.setCustomValidity('');}
 else if(event.target.setCustomValidity) event.target.setCustomValidity('');
});
let signupVerifiedEmail='',signupWaitingEmail='',signupBusy=false,studentSubmitting=false,signupUsernameBusy=false,signupUsernameEpoch=0,signupLinkBusy=false,signupStatusEpoch=0,signupEmailEdited=false;
function englishDisplayName(first,last,middle=''){first=String(first||'').trim();last=String(last||'').trim();return first&&last?[first,String(middle||'').trim().toUpperCase(),Array.from(last)[0].toUpperCase()].filter(Boolean).join(' '):''}
function localMiddleInitial(first,last,value,owner=null,previous=''){const base=englishDisplayName(first,last).toLowerCase(),others=localStudents().filter(r=>r.id!==owner),occupied=new Set(others.map(r=>englishDisplayName(r.english_first_name,r.english_last_name,r.english_middle_initial).toLowerCase()));if(!previous&&!occupied.has(base)&&!others.some(r=>englishDisplayName(r.english_first_name,r.english_last_name).toLowerCase()===base))return '';const middle=String(value||'').trim().toUpperCase();let message='';if(!/^[A-Z]{1,5}$/.test(middle))message='같은 댓글 표시 이름이 있습니다. 한글 이름의 영문 이니셜을 입력해 주세요. 예: HJ';else if(occupied.has(englishDisplayName(first,last,middle).toLowerCase()))message='같은 이니셜까지 사용 중입니다. 한글 성을 포함한 이니셜을 입력해 보시거나 고객센터에 문의해 주세요.';if(message){const e=Error(message);e.response={field:'english_middle_initial'};throw e}return middle}
function validateEnglishName(value){const name=String(value||'').normalize('NFC').trim().replace(/\s+/g,' ');if(!name||Array.from(name).length>50||!name.split(/[ '’\-]/).every(part=>part&&Array.from(part).every(ch=>/\p{Script=Latin}/u.test(ch)&&/\p{L}/u.test(ch))))throw Error('영문 이름은 영문자, 공백, 하이픈 또는 아포스트로피로 입력해 주세요.');return name}
function setSignupMiddleVisible(visible){const input=$('#signupEnglishMiddle');$('#signupMiddleField').classList.toggle('hidden',!visible);input.disabled=!visible;input.required=visible;if(!visible)input.value='';}
function clearSignupUsernameCheck(){const name=englishDisplayName($('#signupEnglishFirst').value,$('#signupEnglishLast').value,$('#signupEnglishMiddle').disabled?'':$('#signupEnglishMiddle').value);$('#signupEnglishPreview').textContent=name?'댓글 표시 이름: '+name:'댓글에는 영문 이름과 성의 첫 글자만 표시됩니다. 예: Karen P'}
for(const id of ['signupEnglishFirst','signupEnglishLast'])$('#'+id).addEventListener('input',()=>{setSignupMiddleVisible(false);clearSignupUsernameCheck()});
$('#signupEnglishMiddle').addEventListener('input',e=>{e.target.value=e.target.value.toUpperCase();clearSignupUsernameCheck()});
function signupPhoneRequired(){return config.signupPhoneVerificationRequired===true}
let signupPhoneSent=null,signupPhoneConfirmed=null,signupExistingCodeOpen=false;
function signupPhoneIdentity(){let f=$('#studentForm').elements;return {phone:String(f.phone.value||'').replace(/[\s-]/g,'').replace(/^\+82(?=10[0-9]{8}$)/,'0'),email:f.email.value.trim().toLowerCase()}}
function signupPhoneMatches(state){const current=signupPhoneIdentity();return !!state&&state.phone===current.phone&&state.expires>Date.now()&&state.version===config.policyVersion}
function restoreSignupPhone(proof){if(!proof||proof.version!==config.policyVersion||!Number.isFinite(proof.expires_in)||proof.expires_in<=0||!signupPhoneRequired())return;const f=$('#studentForm').elements,phone=String(proof.phone||'').replace(/^\+82(?=10[0-9]{8}$)/,'0');if(!/^010[0-9]{8}$/.test(phone)||f.phone.value&&signupPhoneIdentity().phone!==phone)return;if(!f.phone.value)f.phone.value=phone;signupPhoneSent=signupPhoneConfirmed={phone,version:proof.version,expires:Date.now()+1000*proof.expires_in};renderSignupPhone()}
function signupPhoneIsConfirmed(){return signupPhoneMatches(signupPhoneConfirmed)&&$('#studentForm').elements.consent.checked}
function resetSignupPhone(){signupPhoneSent=null;signupPhoneConfirmed=null;$('#signupPhoneCode').value='';$('#signupPhoneStatus').textContent='';}
function renderSignupPhone(){const enabled=registerMode&&signupPhoneRequired()&&!config.review,done=enabled&&signupPhoneIsConfirmed(),sent=enabled&&signupPhoneMatches(signupPhoneSent);$('#signupPhoneSend').classList.toggle('hidden',!enabled||done);$('#signupPhoneDone').classList.toggle('hidden',!done);$('#signupPhoneTools').classList.toggle('hidden',!enabled||done);$('#signupPhoneCodeTools').classList.toggle('hidden',!sent||done);$('#signupPhoneCode').readOnly=done;$('#signupPhoneCode').required=false;$('#signupPhoneCode').disabled=!enabled;$('#signupPhoneSend').textContent=sent?'재발송':'인증하기';if(enabled&&!sent&&signupPhoneSent){resetSignupPhone();$('#signupPhoneStatus').textContent='인증 유효시간이 지났습니다. 다시 인증해 주세요.';}}
$('#signupExistingCode').onclick=()=>{signupExistingCodeOpen=true;syncSignupForm();$('#signupEmailCode').focus()};
function setStudentPasswordVisible(button,visible){const input=document.getElementById(button.dataset.passwordTarget);input.type=visible?'text':'password';button.setAttribute('aria-pressed',String(visible));button.setAttribute('aria-label',visible?'비밀번호 숨기기':'비밀번호 표시');}
for(const button of document.querySelectorAll('#studentForm .password-eye,#loginForm .password-eye,#databaseBackupForm .password-eye'))button.addEventListener('click',()=>setStudentPasswordVisible(button,button.getAttribute('aria-pressed')!=='true'));
for(const id of ['loginForm','databaseBackupForm']){const form=document.getElementById(id);if(!form)continue;const hide=()=>{for(const button of form.querySelectorAll('.password-eye'))setStudentPasswordVisible(button,false)};form.addEventListener('submit',hide,true);form.addEventListener('reset',hide);if(id==='databaseBackupForm')document.getElementById('databaseBackupPanel')?.addEventListener('toggle',()=>{if(!document.getElementById('databaseBackupPanel').open)hide()});}
$('#studentForm').addEventListener('reset',()=>{for(const button of document.querySelectorAll('#studentForm .password-eye'))setStudentPasswordVisible(button,false);});
function syncSignupForm(){let f=$('#studentForm'),ready=registerMode&&!!signupVerifiedEmail&&f.elements.email.value.trim().toLowerCase()===signupVerifiedEmail,details=registerMode,phoneCheck=details&&signupPhoneRequired()&&!config.review;$('#signupEmailTools').classList.toggle('hidden',!registerMode);$('#signupSend').classList.toggle('hidden',!registerMode||ready);$('#signupEmailDone').classList.toggle('hidden',!ready);$('#signupSend').disabled=!sessionReady||signupBusy||signupLinkBusy||studentSubmitting||!!config.review;let waiting=!!signupWaitingEmail&&f.elements.email.value.trim().toLowerCase()===signupWaitingEmail;$('#signupCodeTools').classList.toggle('hidden',!registerMode||ready||!!config.review||local||(!waiting&&!signupExistingCodeOpen));$('#signupExistingCode').classList.toggle('hidden',!registerMode||ready||!!config.review||local||waiting||signupExistingCodeOpen);$('#signupContinue').disabled=ready||signupBusy||signupLinkBusy||studentSubmitting;$('#signupEmailCode').disabled=ready||signupBusy||signupLinkBusy||studentSubmitting;$('#signupSend').textContent=signupBusy?'발송 중…':waiting?'재발송':'인증하기';$('#signupHint').textContent=ready?'':signupLinkBusy?'이메일 인증을 확인하는 중입니다.':waiting?'인증메일의 6자리 인증번호를 입력하거나 이메일에 포함된 링크를 클릭해 주세요. 인증번호와 링크는 30분 동안 유효합니다. 인증메일은 60초 후부터 다시 보낼 수 있습니다.':local?'Preview only: no real email will be sent.':'';f.elements.email.readOnly=signupBusy||signupLinkBusy||studentSubmitting;for(let id of ['newEnglishNames','newName','newPhone','newBirthDate','passwordHint','registerConsent'])$('#'+id).classList.toggle('hidden',!details);$('#signupPasswordLabel').classList.remove('hidden');for(const key of ['english_first_name','english_last_name']){f.elements[key].required=details;f.elements[key].disabled=!details}if(details)clearSignupUsernameCheck();f.elements.name.required=details;f.elements.name.disabled=!details;f.elements.phone.required=details;f.elements.phone.disabled=!details;if(!details)f.elements.birth_date.setCustomValidity('');f.elements.birth_date.required=details;f.elements.birth_date.disabled=!details;f.elements.birth_date.max=today();f.elements.code.required=false;f.elements.code.disabled=!phoneCheck;f.elements.consent.required=details;f.elements.consent.disabled=!details;$('#signupPasswordConfirmLabel').classList.toggle('hidden',!details);f.elements.password_confirmation.required=details;f.elements.password_confirmation.disabled=!details;if(!details){f.elements.password_confirmation.value='';setStudentPasswordVisible($('#signupPasswordConfirmLabel .password-eye'),false)}f.elements.password.required=true;f.elements.password.minLength=0;f.elements.password.setCustomValidity('');f.elements.password.autocomplete=registerMode?'new-password':'current-password';$('#studentSubmit').textContent=window.studioAuthActionPending&&!registerMode?'Signing in…':registerMode?'가입하기':'로그인';$('#studentSubmit').disabled=!!window.studioAuthActionPending||(!window.studioIndependentAuth||registerMode)&&!sessionReady||studentSubmitting||signupBusy||signupLinkBusy||(registerMode&&!!config.review);$('#signupCompletionHint').classList.toggle('hidden',!details||ready||!!config.review);if(registerMode&&config.review)$('#signupHint').textContent='심사용 회원가입 화면입니다. 실제 회원가입 및 인증메일 발송은 정식 운영 시 이용할 수 있습니다.';renderSignupPhone();}
function newPasswordLengthError(password){const n=Array.from(password||'').length;return n<8||n>128?'비밀번호는 8자 이상 128자 이하로 입력해 주세요.':!(/[A-Z]/.test(password)&&/[a-z]/.test(password)&&/[0-9]/.test(password)&&/[!-/:-@\[-`{-~]/.test(password))?'영문 대문자, 소문자, 숫자, 특수문자를 각각 1개 이상 포함해 주세요.':''}
function setSignupCodeError(message){const el=$('#signupCodeError');el.textContent=message;el.hidden=!message;$('#signupEmailCode').setAttribute('aria-invalid',String(!!message));}
function setStudentError(message){$('#studentError').textContent=message;if(!message)setSignupCodeError('');}
$('#signupEmailCode').addEventListener('input',()=>setSignupCodeError(''));
const rememberedStudentEmailKey='blissful.student.remembered-email.v1';
function rememberedStudentEmail(){try{return localStorage.getItem(rememberedStudentEmailKey)||''}catch{return ''}}
function saveRememberedStudentEmail(email,enabled){try{if(enabled&&email)localStorage.setItem(rememberedStudentEmailKey,email);else localStorage.removeItem(rememberedStudentEmailKey)}catch{}}
function syncStudentLoginPreferences(create){
 const email=$('#studentEmail'),saved=rememberedStudentEmail(),remember=$('#rememberStudentEmail'),stay=$('#rememberStudentLogin');
 const hidden=create||!!config.review;
 $('#studentLoginPreferences').classList.toggle('hidden',hidden);
 remember.disabled=stay.disabled=hidden;
 if(hidden){if(create&&email.dataset.remembered==='1'&&email.value===saved)email.value='';delete email.dataset.remembered;remember.checked=stay.checked=false;return}
 remember.checked=!!saved;
 try{stay.checked=localStorage.getItem('blissful.stay-signed-in.v1')!=='off'}catch{stay.checked=true}
 if(saved&&!email.value){email.value=saved;email.dataset.remembered='1'}
}
$('#studentEmail').addEventListener('input',()=>{delete $('#studentEmail').dataset.remembered});
$('#rememberStudentEmail').addEventListener('change',e=>{if(!e.target.checked)saveRememberedStudentEmail('',false)});
$('#rememberStudentLogin').addEventListener('change',e=>{try{localStorage.setItem('blissful.stay-signed-in.v1',e.target.checked?'on':'off')}catch{}});
function mode(create){if(registerMode!==create){signupStatusEpoch++;if(!create){signupExistingCodeOpen=false;resetSignupPhone();$('#signupEnglishFirst').value='';$('#signupEnglishLast').value='';setSignupMiddleVisible(false);}clearSignupUsernameCheck();}registerMode=create;setStudentError('');$('#authHeading').textContent=create?'회원가입':'로그인';$('#authSubtitle').textContent=create?(signupPhoneRequired()?'회원가입 · 이메일 및 휴대폰 인증':'회원가입 · 이메일 인증'):'학생 로그인';$('#signupToLogin').classList.toggle('hidden',!create);$('#loginToSignup').classList.toggle('hidden',create);$('#emailHelp').classList.toggle('hidden',create||!!config.review);$('#forgotPassword').classList.toggle('hidden',create);syncStudentLoginPreferences(create);syncSignupForm()}
async function refreshSignupStatus(duringSubmit=false){
 const input=$('#studentForm').elements.email,email=input.value.trim().toLowerCase();
 if(local||config.review)return !!signupVerifiedEmail&&signupVerifiedEmail===email;
 if(!registerMode||signupLinkBusy||signupBusy||(studentSubmitting&&!duringSubmit)||(signupEmailEdited&&!email))return false;
 const epoch=++signupStatusEpoch;
 try{
  const r=await api('student/signup-status');
  if(epoch!==signupStatusEpoch||!registerMode||signupLinkBusy||signupBusy||(studentSubmitting&&!duringSubmit)||input.value.trim().toLowerCase()!==email)return false;
  restoreSignupPhone(r.phone_verification);
  if(r.verified&&typeof r.email==='string'&&r.email&&((email&&email===r.email)||(!email&&!signupEmailEdited))){
   const changed=signupVerifiedEmail!==r.email;
   signupVerifiedEmail=r.email;signupEmailEdited=false;input.value=r.email;signupWaitingEmail='';
   if(changed){$('#signupEmailCode').value='';setSignupCodeError('');if(!duringSubmit){setStudentError('');showAccountMessage('이메일 인증이 완료되었습니다. 아래 정보를 입력하고 가입하기를 눌러 주세요.');}}
   syncSignupForm();return true;
  }
  if(signupVerifiedEmail){signupVerifiedEmail='';syncSignupForm();}
  return false;
 }catch(e){if(duringSubmit)throw e;return false;}
}
function applySignupVerification(result){
 if(!result?.verified||typeof result.email!=='string'||!result.email)throw Error('이메일 인증을 완료하지 못했습니다.');
 signupVerifiedEmail=result.email;signupEmailEdited=false;signupWaitingEmail='';
 $('#studentForm').elements.email.value=result.email;$('#signupEmailCode').value='';
 openSignupLinkPage();restoreSignupPhone(result.phone_verification);syncSignupForm();showAccountMessage('이메일 인증이 완료되었습니다. 아래 정보를 입력하고 가입하기를 눌러 주세요.');
}
$('#signupContinue').onclick=async()=>{if(!registerMode||config.review||signupLinkBusy||signupBusy||studentSubmitting)return;let f=$('#studentForm'),input=$('#signupEmailCode');if(!f.elements.email.reportValidity())return;let email=f.elements.email.value.trim().toLowerCase(),code=input.value.trim();setStudentError('');if(!/^[0-9]{6}$/.test(code)){setSignupCodeError('6자리 이메일 인증번호를 입력해 주세요.');input.focus();return}signupStatusEpoch++;signupLinkBusy=true;syncSignupForm();try{let r=await api('student/signup-verify',{email,code});applySignupVerification(r);}catch(e){setSignupCodeError(e.message);input.focus();}finally{signupLinkBusy=false;syncSignupForm()}};
$('#signupEmailCode').addEventListener('input',e=>{e.target.value=e.target.value.replace(/[^0-9]/g,'').slice(0,6)});
$('#signupEmailCode').addEventListener('keydown',e=>{if(e.key==='Enter'){e.preventDefault();$('#signupContinue').click()}});

function memberPhoneFields(){return {phone:$('#memberPhone').value,code:$('#memberPhoneCode').value,consent:$('#memberPhoneConsent').checked,policy_version:config.policyVersion,purpose:'member'}}

for(const b of $('#headerCommunity').querySelectorAll('button'))b.addEventListener('click',()=>{$('#headerCommunity').open=false;});
document.addEventListener('click',e=>{if(!$('#headerCommunity').contains(e.target))$('#headerCommunity').open=false;});
