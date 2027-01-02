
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

const {prices,bundlePrices,singlePrices,onePassSales,grantExpiryWeeks,bundleExpiryWeeks,trialPrice}=JSON.parse(document.getElementById('studioPassCatalog').textContent);
const $=s=>document.querySelector(s), fmt=n=>'₩'+Number(n).toLocaleString('en-US'), local=location.protocol==='file:';let config={demo:true,checkoutEnabled:false},duration=50,selected='',start='',month,year,admin=false,student=null,registerMode=false,requestNo=0, busy=false,passOrders=[],editing=null,bundleBusy=false;
const previewStore=(()=>{try{const s=window.localStorage;s.setItem('__studio_probe','1');s.removeItem('__studio_probe');return s}catch{const m=new Map();return {getItem:k=>m.get(k)??null,setItem:(k,v)=>m.set(k,String(v)),removeItem:k=>m.delete(k)}}})();
const bookingPrettyDayFormatter=new Intl.DateTimeFormat('en-US',{weekday:'short',month:'short',day:'numeric'});
const dateKey=d=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`, today=()=>seoulDayKey(), mins=s=>{let [h,m]=s.split(':').map(Number);return h*60+m}, hm=n=>`${String(Math.floor(n/60)).padStart(2,'0')}:${String(n%60).padStart(2,'0')}`, openRanges=d=>studioSchedule.days[d]?.ranges||studioSchedule.weekly[(new Date(d+'T12:00:00').getDay()+6)%7], pretty=d=>{const date=new Date(d+'T12:00:00');return Number.isNaN(date.getTime())?'Invalid Date':bookingPrettyDayFormatter.format(date)}, labelTime=t=>{let [h,m]=t.split(':').map(Number);return `${h%12||12}:${String(m).padStart(2,'0')} ${h<12?'AM':'PM'}`};
function legacyBookingEventFields(r){return {action:r.status==='cancelled'?'legacy_cancelled':r.status==='no_show'?'legacy_no_show':'legacy_booked',actor:'legacy',created:Number(r.created)||0,new_date:r.date,new_start:r.start,new_end:r.end,duration:r.duration}}
function load(){try{return JSON.parse(previewStore.getItem('karen-bookings-v1')||'[]')}catch{return []}}function save(a){const old=load();let events=readLocalBookingEvents();for(const r of old){if(r.student_id&&['paid','demo','cancelled','no_show'].includes(r.status)&&!events.some(e=>e.booking_id===r.id))events.push({booking_id:r.id,student_id:r.student_id,...legacyBookingEventFields(r)})}for(const r of a){if(!r.student_id||!['paid','demo','cancelled','no_show'].includes(r.status))continue;const before=old.find(x=>x.id===r.id);let action=!before?(['paid','demo'].includes(r.status)?'booked':r.status):before.status!==r.status&&['cancelled','no_show'].includes(r.status)?r.status:before.date!==r.date||before.start!==r.start?'rescheduled':null;if(action)events.push({id:String(Date.now())+Math.random(),booking_id:r.id,student_id:r.student_id,action,actor:admin?'admin':'student',created:Date.now()/1000,old_date:before?.date,old_start:before?.start,old_end:before?.end,new_date:r.date,new_start:r.start,new_end:r.end,duration:r.duration,pass_returned:r.pass_returned})}previewStore.setItem('blissful-booking-events-v2',JSON.stringify(events));previewStore.setItem('karen-bookings-v1',JSON.stringify(a))}
function readLocalBookingEvents(){try{return JSON.parse(previewStore.getItem('blissful-booking-events-v2')||'[]')}catch{return []}}
function localBookingEvents(owner){const events=readLocalBookingEvents().filter(e=>e.student_id===owner);for(const r of load().filter(r=>r.student_id===owner&&['paid','demo','cancelled','no_show'].includes(r.status))){if(!events.some(e=>e.booking_id===r.id))events.push({booking_id:r.id,...legacyBookingEventFields(r)})}return events.sort((a,b)=>b.created-a.created)}
function profileHistoryRow(date,info,label,tone=''){
 const row=make('div','profile-history-row');
 row.append(make('span','res-date',date),make('span','res-info',info),make('span',tone?'res-status '+tone:'res-status',label));
 return row;
}
function profileLessonTime(day,start,end){
 if(!day)return '';
 const year=day.slice(0,4)===today().slice(0,4)?'':day.slice(0,4)+'년 ';
 return year+studentDateLabel(day)+(start?' '+start+(end?'–'+end:''):'');
}
function displayBookingEvents(el,nav,rows,page=1){
 el.replaceChildren();nav.replaceChildren();
 const batch=studioListPage(rows,page,5);
 if(!rows.length)el.append(make('p','tiny','예약 기록이 없습니다.'));
 const profile=el.id==='bookingEventList';
 const date=profile?profileLessonTime:(d,t,end)=>d?d+' '+(t||'')+(end?'–'+end:''):'';
 for(const e of batch.items){
  const title=({booked:'예약 완료',rescheduled:'예약 변경',cancelled:'예약 취소',no_show:'노쇼',present:'출석',absent:'결석',legacy_booked:'기존 예약',legacy_cancelled:'기존 취소',legacy_no_show:'노쇼 · 기존 기록'})[e.action]||e.action;
  const detail=e.action==='rescheduled'?date(e.old_date,e.old_start,e.old_end)+' → '+date(e.new_date,e.new_start,e.new_end):date(e.new_date||e.old_date,e.new_start||e.old_start,e.new_end||e.old_end);
  const actor=e.actor==='admin'?'관리자':e.actor==='student'?'회원':'시스템';
  const refund=e.action==='cancelled'&&Number.isFinite(e.pass_returned)?' · 수강권 '+e.pass_returned+'회 반환':'';
  const meta=e.actor==='legacy'?'기존 기록 · 상세 변경 시점 미확인':actor+(e.created?' · '+seoulTimestamp(e.created):'')+refund;
  if(profile){
   const tone=e.action==='rescheduled'?'changed':/(cancelled|no_show|absent)$/.test(e.action)?'cancelled':'';
   el.append(profileHistoryRow(detail,meta,title,tone));
  }else el.append(extraCard(title,detail+'\n'+meta));
 }
 studioPager(nav,batch,n=>displayBookingEvents(el,nav,rows,n));
}

// A confirmed booking that has ended is not necessarily a record of attendance.
let profileLessonGeneration=0;
function clearProfileLessonHistory(){
 ++profileLessonGeneration;
 $('#profileLessonHistory')?.replaceChildren();
 $('#profileLessonPager')?.replaceChildren();
}
async function loadProfileLessonHistory(){
 clearProfileLessonHistory();
 const list=$('#profileLessonHistory'),pager=$('#profileLessonPager'),owner=student?.id;
 if(!list||!pager||!owner||admin)return;
 const generation=profileLessonGeneration;
 const active=()=>generation===profileLessonGeneration&&student?.id===owner&&!admin&&currentStudioView==='profile'&&$('#profile').dataset.activePane==='certificates';
 list.textContent='수강내역을 불러오는 중입니다.';
 try{
  const records=local?load().filter(r=>r.student_id===owner):(await api('student/history')).records;
  if(!active())return;
  const lessons=records.filter(isCompletedLesson)
   .sort(latestLessonFirst);
  if(!lessons.length){list.textContent='종료된 수업이 없습니다.';return;}
  const limit=5;
  function render(page){
   if(!active())return;
   const batch=studioListPage(lessons,page,limit);
   const rows=batch.items.map(r=>{
    const info=[r.focus||'영어 수업',r.duration&&r.duration+'분'].filter(Boolean).join(' · ');
    return profileHistoryRow(profileLessonTime(r.date,r.start,r.end),info,'수업 종료');
   });
   list.replaceChildren(...rows);
   studioPager(pager,batch,render);
  }
  render(1);
 }catch(error){
  if(active())list.textContent='수강내역을 불러오지 못했습니다. '+error.message;
 }
}
let bookingHistoryOwner=null,bookingHistoryItems=[];
function bookingEventMonth(e){const t=Number(e.created);return e.actor!=='legacy'&&t>0?boardMonthKey(t):String(e.new_date||e.old_date||'').slice(0,7)}
function renderStudentBookingEvents(){const month=$('#bookingHistoryMonth').value,status=$('#bookingHistoryStatus').value;let rows=bookingHistoryItems.filter(e=>(month==='recent'||bookingEventMonth(e)===month)&&(status==='all'||String(e.action).replace(/^legacy_/,'')===status));if(month==='recent'&&status==='all')rows=rows.slice(0,5);displayBookingEvents($('#bookingEventList'),$('#bookingEventPager'),rows)}
function setStudentBookingEvents(owner,rows){const month=$('#bookingHistoryMonth'),status=$('#bookingHistoryStatus'),prior=bookingHistoryOwner===owner?month.value:'recent';if(bookingHistoryOwner!==owner)status.value='all';bookingHistoryOwner=owner;bookingHistoryItems=rows;const keys=[...new Set(rows.map(bookingEventMonth).filter(k=>/^\d{4}-\d{2}$/.test(k)))].sort().reverse();month.replaceChildren(new Option('최신 5개','recent'));for(const k of keys)month.add(new Option(studioMonthLabel(k),k));month.value=keys.includes(prior)?prior:'recent';renderStudentBookingEvents()}
$('#bookingHistoryMonth').onchange=$('#bookingHistoryStatus').onchange=renderStudentBookingEvents;
function available(d,len,rows,lead=5){const out=[];for(const [a,b] of openRanges(d))for(let t=a;t+len<=b;t+=30){if(seoulLessonMillis(d,hm(t))<Date.now()+lead*3600000)continue;if(!rows.some(r=>r.date===d&&occupiesCalendarSlot(r)&&mins(r.start)<t+len&&mins(r.end)>t))out.push(hm(t))}return out}
function openBusinessAdminLogin(){if(admin||config.review||publicPage?.review)return;if(globalThis.studioStudentPreview)return;if(!local){location.assign('/admin-login');return;}adminLoginIntent=true;$('#login').classList.remove('hidden');$('#dashboard').classList.add('hidden');$('#loginError').textContent='';view('teacher')}
function renderBusinessFooter(items){const section=document.getElementById('businessFooter'),list=document.getElementById('businessDetails');list.replaceChildren();if(Array.isArray(items))for(const item of items){if(!item||typeof item.label!=='string'||typeof item.value!=='string'||!item.value.trim())continue;const group=document.createElement('div'),label=document.createElement('dt'),value=document.createElement('dd');group.dataset.field=item.label;label.textContent=item.label;if(item.label==='상호명'&&item.value.includes('Blissful Studio')){const pos=item.value.indexOf('Blissful Studio'),trigger=button('Blissful Studio','business-name-admin',openBusinessAdminLogin);trigger.setAttribute('aria-label','Blissful Studio · 관리자 로그인');value.append(document.createTextNode(item.value.slice(0,pos)),trigger,document.createTextNode(item.value.slice(pos+'Blissful Studio'.length)))}else if(item.label==='카카오톡 채널'&&item.value==='/kakao'){value.append(newTabLink('/kakao','채팅하기','link'))}else value.textContent=item.value;group.append(label,value);list.append(group)}section.classList.toggle('hidden',!list.childElementCount)}
function acctRow(title,subtitle,amount){const row=make('div','acct-row'),left=make('div');left.append(make('p','acct-row-title',title));if(subtitle)left.append(make('p','tiny',subtitle));row.append(left,make('span','acct-row-amount',amount));return row}
// An in-page signup or a bootstrap retry can establish a role after the guest HTML arrived.
const loadStudioScript = (() => {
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
 return load;
})();
async function ensureStudioScripts(identity,publicFeed=false,study=true){
  const core = document.getElementById('studioCore');
  if (!core || !(publicFeed || identity?.student || identity?.teacher)) return;
  if (identity?.teacher && typeof loadAccounting !== 'function') await loadStudioScript(core.dataset.accounting);
  if (study && !window.studentJournal) {if(publicFeed)studioReadsRunning++;try{await loadStudioScript(core.dataset.study)}finally{if(publicFeed)studioReadsRunning--}}
}
// These landing pages work without the Reader and journal. Show them first, then load
// that code. A press made in between starts the load at once and runs when it is ready.
const studioLightViews=new Set(['account','student','teacher']);
function opensLightView(){
 if(initialPublicPage||window.studioMockExam||location.hash)return false;
 // A mock test saved before signing up opens its result first (takeClaimedMockResult).
 try{if(localStorage.getItem('studio-mock-claim'))return false}catch{}
 const query=new URLSearchParams(location.search),page=viewForRoute(query.get('page'));
 // A signed-in member without a specific page opens the learning overview. Its other tabs need the study code.
 const first=student&&(!page||page==='loginPage'||page==='signupPage')?studentHomeView():page;
 return [...query.keys()].every(key=>key==='page')&&(!first||studioLightViews.has(first)||first==='myLessons'&&!!student&&preferredLearningTab()==='journey');
}
function loadStudyAfterFirstView(){
 if(!document.getElementById('studioCore')||window.studentJournal||!(student||admin))return;
 const identity={student,teacher:admin};let running=null,queued=null,failed=false,moved=false;
 const move=()=>{moved=true};window.addEventListener('popstate',move);
 const load=()=>running??=ensureStudioScripts(identity).then(()=>{
  document.removeEventListener('click',hold,true);
  if(failed)sessionStatus('');
  if(!(student||admin))return;
  syncNav();
  // Back or Forward may have opened a page that needed this code.
  window.removeEventListener('popstate',move);
  if(moved&&!studioLightViews.has(currentStudioView))view(currentStudioView,true);
 }).catch(error=>{running=null;throw error});
 function hold(event){
  // Plain links, fields and the reload button do not depend on this code.
  const target=event.target.closest?.('button,summary,[role=button]');
  if(!event.isTrusted||!target||target.closest('#studioSessionStatus'))return;
  event.preventDefault();event.stopImmediatePropagation();
  const first=!queued;queued=target;
  if(first)load().then(()=>{const next=queued;queued=null;if(next.isConnected)next.click()},
   error=>{queued=null;failed=true;sessionStatus(error.message,true)});
 }
 document.addEventListener('click',hold,true);
 const start=()=>{const run=()=>load().catch(()=>{});window.requestIdleCallback?requestIdleCallback(run,{timeout:1000}):setTimeout(run,200)};
 if(document.readyState==='complete')start();else window.addEventListener('load',start,{once:true});
}
// Only an authorized student's selected mock-test screen needs the speaking bundle.
let speakingLoadPending=null;
function ensureSpeakingScripts(){
 const core=document.getElementById('studioCore');
 if(!core?.dataset.speaking||window.studioSpeakingSimulation||speakingLoadPending)return;
 const panel=document.getElementById('speakingSimulationPanel'),setup=document.getElementById('speakingSetup'),status=document.getElementById('speakingStatus');
 const active=()=>!!student?.id&&!student.guest_trial&&!admin&&!config.review&&!publicPage&&currentStudioView==='myLessons'&&!panel.classList.contains('hidden');
 if(!active())return;
 setup.hidden=true;panel.setAttribute('aria-busy','true');status.textContent='모의고사 준비 중…';
 speakingLoadPending=loadStudioScript(core.dataset.speaking).then(()=>{
  if(!window.studioSpeakingSimulation){status.textContent='모의고사를 시작하지 못했습니다. 페이지를 새로고침해 주세요.';return;}
  setup.hidden=false;status.textContent='';window.studioSpeakingSimulation.sync();
 }).catch(error=>{
  // The transport removes a failed script, so retry is safe after a network failure.
  status.textContent=error.message+' ';
  const retry=button('다시 시도','secondary compact-action');
  retry.onclick=()=>{if(active())ensureSpeakingScripts();};status.append(retry);
 }).finally(()=>{speakingLoadPending=null;panel.removeAttribute('aria-busy');});
}
// The guest shell loads the shared journal code only when the feed is requested.
async function openCommunityFeed(){
 try{
  if(!window.studioSevenBeatitudes)await ensureStudioScripts(null,true);
  if(currentStudioView==='sevenBeatitudes')await window.studioSevenBeatitudes.load();
 }catch(error){
  if(currentStudioView==='sevenBeatitudes')document.getElementById('sevenBeatitudesStatus').textContent=error.message;
 }
}
async function api(path,data,method,options={}){if(publicPage){if(data||(method&&method!=='GET'))throw Error('로그인 후 이용해 주세요.');if(path==='board'||path==='daily-beatitudes')return {posts:publicPage.rows};throw Error('로그인 후 이용해 주세요.');}
return studioJsonRequest(path,data,method,{sessionCheck:true,bookingMessage:true,...options});
}
// Panels opening together ask for the same list. Share only a read that is still in
// flight, and never across a write, so nothing is served from a stale copy.
async function studioJsonRequest(path,data,method,options={}){
 if(window.studioStudentPreview)return window.studioPreviewRequest(path,data,method);
 // The public exam link has no account pages. The server also rejects these requests.
 if(window.studioMockExam&&!/^studio\/(speaking-|opic-survey|(?:tts|pronunciation)$)|^mock\/claim$/.test(path))throw Error('모의고사 링크에서는 이용할 수 없는 기능이에요.');
 if((method||(data?'POST':'GET')).toUpperCase()!=='GET'){
  studioSharedReads.clear();
  try{return await studioJsonFetch(path,data,method,options)}finally{studioSharedReads.clear()}
 }
 const key=studioSharedReadKey(path,data,options);
 if(key===null)return studioJsonFetch(path,data,method,options);
 const running=studioSharedReads.get(key);
 if(running)return structuredClone(await running);
 const read=studioJsonFetch(path,data,method,options);
 studioSharedReads.set(key,read);
 try{return structuredClone(await read)}finally{if(studioSharedReads.get(key)===read)studioSharedReads.delete(key)}
}
const studioSharedReads=new Map();
// Only equivalent, unscoped reads may share work; responses remain caller-owned.
function studioSharedReadKey(path,data,options){
 if(data||options.signal||options.onText||options.keepalive||path!=='studio/workspace'&&!path.startsWith('slots?'))return null;
 const headers=Object.entries(options.headers||{}).map(([name,value])=>[name.toLowerCase(),String(value)]);
 if(headers.some(([name])=>['x-studio-scope','x-studio-owner','content-type','x-booking-request'].includes(name))||new Set(headers.map(([name])=>name)).size!==headers.length)return null;
 headers.sort(([a],[b])=>a.localeCompare(b));
 return JSON.stringify([path,typeof admin!=='undefined'&&!!admin,typeof student!=='undefined'?student?.id??null:null,headers,
  !!options.noStore,!!options.sessionCheck,!!options.bookingMessage,options.failureMessage||'']);
}
// One JSON object a line: text as it is written, then the final status and result.
async function readStudioStream(res,onText){
 const reader=res.body.pipeThrough(new TextDecoderStream()).getReader();let rest='';
 while(true){
  const {done,value}=await reader.read();if(done)throw Error('Stream ended early');
  const lines=(rest+value).split('\n');rest=lines.pop();
  for(const line of lines.filter(Boolean)){
   const item=JSON.parse(line);
   if('status' in item)return item;
   onText(item);
  }
 }
}
// A single JSON transport; access policy and binary responses remain in their callers.
// Reads still on their way. The first view waits for its own (showStudioPage).
let studioReadsRunning=0;
async function studioJsonFetch(path,data,method,options={}){
 if((method||(data?'POST':'GET')).toUpperCase()!=='GET')return studioJsonAttempt(path,data,method,options);
 studioReadsRunning++;try{return await studioJsonAttempt(path,data,method,options)}finally{studioReadsRunning--}
}
async function studioJsonAttempt(path,data,method,options={}){
const verb=method||(data?'POST':'GET'),isRead=verb.toUpperCase()==='GET',startup=isRead&&['config','student/me'].includes(path);
const attempts=startup?2:1,external=options.signal;
for(let attempt=0;attempt<attempts;attempt++){
 if(external?.aborted)throw new DOMException('Request cancelled','AbortError');
 const controller=new AbortController(),timer=setTimeout(()=>controller.abort(),startup?5000:isRead?60000:120000);
 const cancel=()=>controller.abort();external?.addEventListener('abort',cancel,{once:true});
 try{
  let res=await fetch('/api/'+path,{method:verb,headers:{'Content-Type':'application/json','X-Booking-Request':'1',...options.headers},signal:controller.signal,credentials:'same-origin',...(options.keepalive?{keepalive:true}:{}),...(options.noStore||isRead&&['config','policies','student/me','student/passes'].includes(path)?{cache:'no-store'}:{}),...(data?{body:JSON.stringify(data)}:{})});
  if(startup&&attempt+1<attempts&&[408,500,502,503,504].includes(res.status)){await new Promise(resolve=>setTimeout(resolve,700));continue}
  let obj,ok=res.ok,status=res.status;try{if(options.onText&&res.headers?.get('Content-Type')?.startsWith('application/x-ndjson')){const last=await readStudioStream(res,options.onText);obj=last.result;status=last.status;ok=status<400}else obj=await res.json()}catch(e){if(controller.signal.aborted)throw e;let err=Error('서버 응답을 읽을 수 없습니다 (HTTP '+res.status+'). '+(isRead?'잠시 후 다시 시도해 주세요.':'다시 요청하기 전에 처리 내역을 확인해 주세요.'));err.httpStatus=res.status;throw err}
  if(!ok){let err=Error(obj?.error||options.failureMessage||'요청을 처리하지 못했습니다.');err.response=obj;err.httpStatus=status;if(options.sessionCheck&&student&&![ 'student/me','student/login','student/register','student/logout'].includes(path)&&[401,403].includes(res.status))checkStudentSession();throw err}return obj
 }catch(e){
  if(external?.aborted)throw new DOMException('Request cancelled','AbortError');
  const network=controller.signal.aborted||e instanceof TypeError;
  if(network&&attempt+1<attempts){await new Promise(resolve=>setTimeout(resolve,700));continue}
  if(network)throw Error(isRead?'서버에 연결하지 못했습니다. 잠시 후 다시 시도해 주세요.':options.bookingMessage?'응답을 확인하지 못했습니다. 중복 결제나 예약을 방지하려면 처리 내역을 확인한 후 다시 시도해 주세요.':'응답을 확인하지 못했습니다. 저장 또는 처리 내역을 확인한 후 다시 시도해 주세요.');
  throw e
 }finally{clearTimeout(timer);external?.removeEventListener('abort',cancel)}
}
}
function renderDur(){let el=$('#durations');el.replaceChildren();const options=lessonDurations();if(!options.includes(duration)){duration=options[0];start='';}const unavailable=!editing&&lessonCredits(duration)<1;$('#noBookingPass').classList.add('hidden');options.forEach(n=>{let b=button('','choice duration-'+n+(!editing&&lessonCredits(n)<1?' no-credit':'')+(n===duration?' active':''),()=>{duration=n;start='';renderDur();renderSlots();summary();$('#bookingCalendarMessage').textContent='';$('#bookingCalendarMessage').classList.add('hidden')});b.append(make('b','',n+'분'));b.setAttribute('aria-label',n+'분'+(!editing&&lessonCredits(n)<1?' · 사용 가능한 수강권 없음':''));b.setAttribute('aria-pressed',String(n===duration));el.append(b)});renderCal();$('#bookingCalendarMessage').textContent='';$('#bookingCalendarMessage').classList.add('hidden')}
function renderCal(){
 const min=today();
 if(!Number.isInteger(year)||!Number.isInteger(month)||month<0||month>11){
  const parts=min.split('-').map(Number);year=parts[0];month=parts[1]-1;
 }
 if(!selected||!/^\d{4}-\d{2}-\d{2}$/.test(selected))selected=min;
 const max=new Date();
 max.setDate(max.getDate()+90);
 renderBookingMonth({
  grid:$('#calendar'),heading:$('#month'),prev:$('#prev'),next:$('#next'),
  year,month,chosen:selected,min,max,only:editing&&!canChangeAnyDay(editing)?editing.date:'',
  select(d){
   selected=d;start='';renderCal();renderSlots();summary();
   if(!slotWatchMode)void notifyMissingBookingPass(d,'',duration);
   $('#bookingCalendarMessage').textContent='';$('#bookingCalendarMessage').classList.add('hidden');
  }
 });
}
// The member and manual booking forms own their selection and slot actions.
function renderBookingMonth({grid,heading,prev,next,year,month,chosen,min,max,only='',select}){
 const maxKey=dateKey(max);
 heading.textContent=studioMonthTitle(year,month);
 grid.replaceChildren(studioMonthGrid(year,month,(date,day)=>{
  const b=button(day,'day',()=>select(date));
  setStudioCalendarDay(b,date,chosen,min,maxKey);
  if(only&&date!==only)b.disabled=true;
  const availability=dateAvailability(date);
  b.title=availability;
  b.setAttribute('aria-label',pretty(date)+' · '+availability);
  markHoliday(b,date);
  return b;
 }));
 const [y,m]=min.split('-').map(Number);
 prev.disabled=!!only||year*12+month<=y*12+m-1;
 next.disabled=!!only||year*12+month>=max.getFullYear()*12+max.getMonth();
}
// Booking and teacher scheduling use the same time-cell coverage calculation.
function paintBookingSlotRange(el,starts,t,duration,preview=false){
 const from=t?mins(t):-1,end=t?from+duration:-1;
 for(const b of el.children){
  const m=mins(b.dataset.time),covered=!!t&&m>=from&&m<end;
  b.classList.toggle('range-covered',covered);b.classList.toggle('range-start',covered&&m===from);b.classList.toggle('range-end',covered&&m+30>=end);
  b.classList.toggle('range-preview',covered&&preview);b.classList.toggle('range-no-credit',covered&&preview);
  if(starts.has(b.dataset.time))b.setAttribute('aria-pressed',String(!preview&&covered&&m===from));
  b.style.setProperty('--covered-pct',covered?Math.min(100,(end-m)/30*100)+'%':'0%');
 }
}
let slotWatchMode=false,slotWatchOwner=null,slotWatchChoice=null,slotWatchSaving=false;
function slotWatchAllowed(){return !!student&&!admin&&!student.guest_trial&&!editing&&!config.review}
function syncSlotWatch(){const allowed=slotWatchAllowed(),owner=allowed?student.id:null;if(owner!==slotWatchOwner){slotWatchOwner=owner;slotWatchMode=false;slotWatchChoice=null;setStudioNotice($('#slotWatchStatus'));$('#slotWatchEmail').checked=allowed&&notificationValue(student,'slot_notice_email');$('#slotWatchPush').checked=allowed&&notificationValue(student,'slot_notice_push');$('#slotWatchWeb').checked=allowed&&notificationValue(student,'slot_notice_web')}if(!allowed)slotWatchMode=false;$('#slotWatchPanel').hidden=!allowed;$('#slotWatchControls').hidden=!slotWatchMode;$('#slotWatchToggle').textContent=slotWatchMode?'일반 예약':'알림신청';$('#slotWatchToggle').title=slotWatchMode?'일반 예약으로 돌아가기':'알림 신청';$('#slotWatchToggle').setAttribute('aria-pressed',String(slotWatchMode));const saved=allowed&&student.watch_date&&student.watch_start&&(notificationValue(student,'slot_notice_email')||notificationValue(student,'slot_notice_push')||notificationValue(student,'slot_notice_web'));$('#slotWatchSaved').textContent=saved?'등록: '+student.watch_date+' · '+student.watch_start+' · '+student.watch_duration+'분':'';$('#slotWatchRemove').hidden=!saved;$('#slotWatchRemove').disabled=slotWatchSaving;if(slotWatchChoice&&(slotWatchChoice.date!==selected||slotWatchChoice.duration!==duration))slotWatchChoice=null;$('#slotWatchChoice').textContent=slotWatchChoice?slotWatchChoice.date+' · '+slotWatchChoice.start+' · '+slotWatchChoice.duration+'분':'';$('#slotWatchSave').disabled=slotWatchSaving||!slotWatchMode||!slotWatchChoice||!($('#slotWatchEmail').checked||$('#slotWatchPush').checked||$('#slotWatchWeb').checked);}
$('#slotWatchToggle').onclick=()=>{if(!slotWatchAllowed())return;slotWatchMode=!slotWatchMode;slotWatchChoice=null;start='';setStudioNotice($('#slotWatchStatus'));if(slotWatchMode){$('#slotWatchEmail').checked=notificationValue(student,'slot_notice_email');$('#slotWatchPush').checked=notificationValue(student,'slot_notice_push');$('#slotWatchWeb').checked=notificationValue(student,'slot_notice_web')}syncSlotWatch();renderSlots();summary()};
$('#slotWatchEmail').onchange=$('#slotWatchPush').onchange=$('#slotWatchWeb').onchange=syncSlotWatch;
async function persistMemberNotificationPreferences(owner,x){
 if(local){const rows=localStudents(),r=rows.find(v=>v.id===owner);if(!r)throw Error('다시 로그인해 주세요.');const {scope,...values}=x;Object.assign(r,values);setLocalStudents(rows);if(student?.id===owner)Object.assign(student,values)}
 else{const result=await api('student/notification-preferences',x);if(student?.id!==owner)return false;Object.assign(student,result.preferences)}
 return student?.id===owner;
}
async function saveSlotWatch(remove=false){if(!slotWatchAllowed()||slotWatchSaving||(!remove&&(!slotWatchMode||!slotWatchChoice||!($('#slotWatchEmail').checked||$('#slotWatchPush').checked||$('#slotWatchWeb').checked))))return;const owner=student.id,choice=slotWatchChoice,x={scope:'slot',slot_notice_email:!remove&&$('#slotWatchEmail').checked,slot_notice_push:!remove&&$('#slotWatchPush').checked,slot_notice_web:!remove&&$('#slotWatchWeb').checked,watch_date:remove?'':choice.date,watch_start:remove?'':choice.start,watch_duration:remove?'':String(choice.duration)};slotWatchSaving=true;syncSlotWatch();setStudioNotice($('#slotWatchStatus'));try{if(!await persistMemberNotificationPreferences(owner,x))return;if(student?.id!==owner)return;slotWatchMode=false;slotWatchChoice=null;setStudioNotice($('#slotWatchStatus'),remove?'빈자리 알림을 취소했습니다.':'빈자리 알림을 저장했습니다. 자동 예약되지는 않습니다.'+(x.slot_notice_push&&!local?' 내 정보에서 이 기기의 휴대폰 알림 연결을 확인해 주세요.':''),'success');renderSlots();summary()}catch(e){if(student?.id===owner)setStudioNotice($('#slotWatchStatus'),e.message,'error')}finally{slotWatchSaving=false;syncSlotWatch()}}
$('#slotWatchSave').onclick=()=>saveSlotWatch();$('#slotWatchRemove').onclick=()=>saveSlotWatch(true);
async function renderSlots(){
  syncSlotWatch();
  let seq=++requestNo,el=$('#slots');el.replaceChildren();
  el.classList.remove('slot-duration-25','slot-duration-50','slot-duration-100');
  $('#slotHint').classList.remove('pass-required');$('#slotTitle').textContent=selected?studentDateLabel(selected):'예약 가능 시간';showModeLocation($('#bookingForm'),selected,editing?.lesson_location);
  $('#slotHint').textContent=selected?'':'날짜를 선택해 주세요.';
  if(!selected||!lessonDurations().includes(duration))return;
  try{
    const d=selected,len=duration;
    let list=local?available(d,len,load().filter(r=>r.id!==editing?.id)):(await api('slots?date='+d+'&duration='+len+(editing?'&reschedule='+encodeURIComponent(editing.id):''))).slots;
    if(seq!==requestNo)return;
    if(slotWatchMode&&slotWatchAllowed()){
      const open=new Set(list);let blocked=0;
      const candidates=[];for(const [lo,hi] of openRanges(d))for(let m=lo;m+len<=hi;m+=30){const t=hm(m);if(seoulLessonMillis(d,t)<Date.now()+5*3600000)continue;candidates.push(t)}
      if(slotWatchChoice&&(open.has(slotWatchChoice.start)||!candidates.includes(slotWatchChoice.start)))slotWatchChoice=null;
      for(const t of candidates){const free=open.has(t);if(!free)blocked++;const b=button(studentTimeLabel(t),'slot '+(free?'watch-open':'watch-busy')+(!free&&slotWatchChoice?.start===t?' watch-selected':''),()=>{if(free)return;slotWatchChoice={date:d,start:t,duration:len};for(const child of el.children){const active=child.dataset.time===t;child.classList.toggle('watch-selected',active);child.setAttribute('aria-pressed',String(active))}syncSlotWatch()});
        if(free)b.append(make('span','slot-availability',' 예약 가능'));
        b.dataset.time=t;b.disabled=free;b.setAttribute('aria-label',studentTimeLabel(t)+(free?' · 현재 예약 가능':' · 빈자리 알림 선택'));b.setAttribute('aria-pressed',String(!free&&slotWatchChoice?.start===t));el.append(b)}
      $('#slotHint').textContent=blocked?'보라색 시간에 신청할 수 있어요.':'신청 가능한 시간이 없어요.';syncSlotWatch();return;
    }
    el.classList.add('slot-duration-'+len);
    const starts=new Set(list),cells=new Set();
    for(const t of list){cells.add(t);for(let m=mins(t)+30;m<mins(t)+len;m+=30)cells.add(hm(m));}
    const note='';
    if(start&&!starts.has(start)){start='';summary()}
    const eligible=t=>starts.has(t)&&(!!editing||slotCredit(d,t,len));
    function paint(t,preview=false){
      paintBookingSlotRange(el,starts,t,len,preview);
      if(!$('#slotHint').classList.contains('pass-required'))$('#slotHint').textContent=list.length?note:'예약 가능한 시간이 없습니다.';
    }
    [...cells].sort().forEach(t=>{
      const isStart=starts.has(t),blocked=isStart&&!eligible(t);
      let b=button(studentTimeLabel(t),'slot'+(!isStart?' continuation-slot':''),()=>{
        if(!isStart)return;
        if(!eligible(t)){start=t;paint(start,true);summary();$('#slotHint').textContent='';void notifyMissingBookingPass(d,t,len);return;}
        $('#slotHint').classList.remove('pass-required');start=t;paint(start);summary();
      });
      b.dataset.time=t;
      if(!isStart){b.disabled=true;b.setAttribute('aria-label',studentTimeLabel(t)+' · 수업 구간, 시작 시간 선택 불가');}
      else if(blocked)b.setAttribute('aria-label',studentTimeLabel(t)+(isStudioNativeApp()?' · 수강권 필요':' · 수강권 충전 필요'));
      else {b.setAttribute('aria-label',studentTimeLabel(t)+' 시작 · '+studentTimeLabel(hm(mins(t)+len))+' 종료');

      }
      el.append(b);
    });paint(start,!!start&&!eligible(start));
  }catch(e){if(seq===requestNo)$('#slotHint').textContent=e.message}
}
const expiryMillis=r=>r.expires_at==null?Infinity:studioTimestampMillis(r.expires_at);
const projectedPassExpiry=(r,start)=>{const anchor=studioTimestampMillis(r.validity_start_at||0),weeks=Number(r.validity_weeks||0);if(weeks&&(!anchor||anchor>Date.now()))return Math.min(anchor||Infinity,start)+weeks*7*86400000;return expiryMillis(r)};
const activePass=r=>Number(r.amount)!==1&&r.status===(config.demo?'demo':'paid')&&expiryMillis(r)>=Date.now();
const expiryLabel=r=>seoulDateTimeLabel(expiryMillis(r))||
 (r.validity_weeks?'첫 수업일부터 '+r.validity_weeks+'주 (미개시)':'유효기간 정보 없음');
function allOrders(){try{return JSON.parse(previewStore.getItem('blissful-pass-orders-v1')||'[]')}catch{return []}}
function saveOrders(r){previewStore.setItem('blissful-pass-orders-v1',JSON.stringify(r))}
// Same rule as leftover_orders on the server: a returned half of a 50-minute pass is one 25-minute lesson.
function leftoverShare(order,n){return Number(order.duration)===2*n&&Number(order.remaining)*2%2===1?0.5:0}
// Whichever expires first: a matching pass, or one returned half of a longer pass. Units are what the lesson takes.
function lessonOrders(orders,n){
 const byExpiry=(a,b)=>expiryMillis(a)-expiryMillis(b)||a.created-b.created,sooner=(a,b)=>expiryMillis(a)<expiryMillis(b);
 const own=orders.filter(o=>Number(o.duration)===Number(n)&&Number(o.remaining)>0).sort(byExpiry),half=orders.filter(o=>leftoverShare(o,n)).sort(byExpiry)[0];
 const enough=own.reduce((a,o)=>a+Number(o.remaining),0)>=1;
 if(half&&(!enough||sooner(half,own[0])))return {orders:[half],units:leftoverShare(half,n)};
 return enough?{orders:own,units:1}:{orders:[],units:0};
}
// Every pass that covers this lesson by itself, soonest to expire first. The first is the default.
function passChoices(n,date='',time=''){
 const begins=date&&time?seoulLessonMillis(date,time):0,until=begins+n*60000;
 const usable=studentPassOrders().filter(o=>activePass(o)&&(!begins||projectedPassExpiry(o,begins)>=until));
 const first=lessonOrders(usable,n).orders[0],choices=[];
 for(const o of usable){
  const units=Number(o.duration)===n&&Number(o.remaining)>=1?1:leftoverShare(o,n);if(!units)continue;
  const ends=expiryMillis(o),label=o.duration+'분권 '+units+'회'+(Number.isFinite(ends)?' · '+studentDateLabel(dateKey(new Date(ends))).replace(/ \(.*$/,'')+'까지':o.validity_weeks?' · 시작 전':'');
  // Two identical passes are one choice.
  if(!choices.some(x=>x.label===label))choices.push({id:o.id,label,ends});
 }
 return choices.sort((a,b)=>(b.id===first?.id)-(a.id===first?.id)||a.ends-b.ends);
}
function syncBookingPass(open){
 const select=$('#bookingPass'),choices=open?passChoices(duration,selected,start):[],kept=select.value;
 select.hidden=choices.length<2;$('#sumPrice').hidden=!select.hidden;
 select.replaceChildren(...(select.hidden?[]:choices.map(x=>new Option(x.label,x.id))));
 if(!select.hidden&&choices.some(x=>x.id===kept))select.value=kept;
}
function lessonCredits(n){const orders=studentPassOrders().filter(activePass);return Math.floor(balance(n))+orders.filter(o=>leftoverShare(o,n)).length}
function leftoverUnits(n){const {orders:[part],units}=lessonOrders(studentPassOrders().filter(activePass),n);return units&&units<1?part.duration+'분권 '+units+'회':''}
function balance(n){return studentPassOrders().filter(r=>Number(r.duration)===Number(n)&&activePass(r)).reduce((a,r)=>a+Number(r.remaining),0)}
let passOrdersOwner=null,passLoadSequence=0,passAppliedSequence=0,manualPaymentReceipts=[],studentManualTransactions=[];
function studentPassOrders(){
 if(!student||admin)return [];
 if(local&&passOrdersOwner!==student.id)return allOrders().filter(o=>o.student_id===student.id);
 return passOrdersOwner===student.id?passOrders:[];
}
function orderPasses(order){return (order.items||[order]).slice().sort((a,b)=>a.duration-b.duration).map(r=>r.duration+'분 × '+r.quantity+'회').join(' + ')}
// Payment splits a combined order into one per length. Show the purchase as a whole again.
function wholeOrder(order,orders=studentPassOrders()){
 if(!order||order.items)return order;
 const parts=orders.filter(o=>String(o.id).replace(/_[23]$/,'')===order.id&&o.id!==order.id);
 if(!parts.length)return order;
 const all=[order,...parts];
 return {...order,amount:all.reduce((sum,o)=>sum+Number(o.amount),0),items:all.map(o=>({duration:o.duration,quantity:o.quantity,amount:o.amount}))};
}
function studentOrderById(id){
 return studentPassOrders().find(order=>order.id===id);
}
function receivedOrderById(id){
 if(!id||!student||admin)return null;
 return wholeOrder(studentOrderById(id))||
  (receivedBankOrder?.owner===student.id&&receivedBankOrder.id===id?receivedBankOrder:null);
}
function bankOrderLate(order){
 return order?.status==='bank_pending'&&Number(order.bank_auto)===1&&Number(order.created)>0&&
  Date.now()/1000>Number(order.created)+86400;
}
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
function queuePaymentApproval(order,owner,orders){
 if(local||admin||config.review||config.demo||config.test||student?.id!==owner||order.status!=='paid'||order.payment_live!==1||!(Number(order.amount)>1)||!order.id)return;
 syncPaymentNoticeOwner();
 const key='blissful.payment-approved.v1:'+encodeURIComponent(owner)+':'+encodeURIComponent(order.id);
 if(paymentNoticeSeen.has(key))return;
 try{if(localStorage.getItem(key)==='1')return}catch{}
 paymentNoticeSeen.add(key);try{localStorage.setItem(key,'1')}catch{}
 void window.blissfulAnalytics?.purchase(order);
 paymentNoticeQueue.push({owner,order:wholeOrder(order,orders)});showNextPaymentApproval();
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
 words.append(make('h2','','수강권 충전 완료'),make('p','','입금 또는 결제가 확인되었어요.'),make('p','tiny',orderPasses(order)));
 surface.append(words);
 const dismiss=()=>{if(paymentNoticeActive!==surface)return;clearTimeout(paymentNoticeTimer);if(surface.open)surface.close();surface.remove();paymentNoticeActive=null;showNextPaymentApproval()};
 const close=button('닫기','secondary',dismiss);close.setAttribute('aria-label','결제 완료 알림 닫기');surface.append(close);
 paymentNoticeActive=surface;
 const topDialog=[...document.querySelectorAll('dialog:modal')].at(-1);
 if(topDialog||currentStudioView==='orderReceived')surface.classList.add('studio-payment-inline');
 const host=topDialog||document.querySelector('main.wrap')||document.body;
 host.prepend(surface);
 paymentNoticeTimer=setTimeout(dismiss,9000);
}
function awaitsPaymentApproval(order){
 return ['bank_pending','card_pending','pending','processing','review'].includes(order.status);
}
function detectPaymentApprovals(orders,owner){
 if(admin||student?.id!==owner)return;
 syncPaymentNoticeOwner();
 const previous=studentPassOrders();
 const pending=new Set(previous.filter(awaitsPaymentApproval).map(o=>o.id));
 if(receivedBankOrder?.owner===owner&&awaitsPaymentApproval(receivedBankOrder)&&!studentOrderById(receivedBankOrder.id))pending.add(receivedBankOrder.id);
 for(const order of orders)if(order.status==='paid'&&(pending.has(order.id)||order.id===paymentReturnRef))queuePaymentApproval(order,owner,orders);
}
let paymentNoticeRefreshOwner=null;
function noticePaymentApprovals(rows){
 if(!student||admin||document.hidden)return;
 syncPaymentNoticeOwner();const owner=student.id,refresh=new Set();
 for(const row of rows){
  if(row.read||!String(row.id).startsWith('content:payment_notice:')||Number(row.created)<paymentNoticeSessionStart-10)continue;
  const orderId=String(row.id).split(':')[2],order=studentOrderById(orderId);
  if(order?.status==='paid')queuePaymentApproval(order,owner);
  else if(orderId&&(!order||awaitsPaymentApproval(order)))refresh.add(orderId);
 }
 // A payment notice can arrive after active polling ends. Resolve the whole
 // batch against fresh owner-scoped data, never grant or infer credit here.
 if(!refresh.size||paymentNoticeRefreshOwner===owner)return;
 paymentNoticeRefreshOwner=owner;
 void loadPasses('watch').then(()=>{
  if(student?.id!==owner||admin)return;
  for(const id of refresh){const found=studentOrderById(id);if(found)queuePaymentApproval(found,owner)}
 }).catch(()=>{}).finally(()=>{if(paymentNoticeRefreshOwner===owner)paymentNoticeRefreshOwner=null});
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
  const previous=receivedOrderById(watched);
  const next=result.orders.find(o=>o.id===watched);
  if(!next)return;
  const late=bankOrderLate(next);
  const keys=['status','invoice_auto','invoice_phone_last4','can_cancel_card','can_request_card_cancel','watch_payment','request_state','request_kind','bank_depositor','bank_auto','created','amount','duration','quantity','paid_at','bank_cancel_requested_at'];
  if(previous&&keys.every(k=>previous[k]===next[k])&&$('#orderReceived')?.dataset.bankOrderLate===String(late)&&
     trialPaymentBlocked(previous,studentPassOrders())===trialPaymentBlocked(next,result.orders))return;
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
function weeklyPlan(){if(!weeklyKey())return [];const limit=dateKey(homeLimit()),orders=studentPassOrders().filter(r=>activePass(r)&&Number(r.remaining)>0).map(r=>({...r,remaining:Number(r.remaining),expiry:expiryMillis(r)})).sort((a,b)=>a.expiry-b.expiry||a.created-b.created);let count=Math.min(13,lessonCredits(duration)),days=[];for(let i=0;i<count;i++){let d=weeklyDate(selected,i);if(d>limit){days.push({d,status:'90일 예약 기간 초과'});break}let until=seoulLessonMillis(d,start)+duration*60000,{orders:os,units}=lessonOrders(orders.filter(o=>projectedPassExpiry(o,until-duration*60000)>=until&&o.remaining>0),duration);if(!os.length){days.push({d,status:'유효기간 초과'});break}let left=units;for(let o of os){let take=Math.min(left,o.remaining);if(o.validity_weeks&&(!o.validity_start_at||o.validity_start_at*1000>Date.now())){o.expires_at=projectedPassExpiry(o,until-duration*60000)/1000;o.validity_start_at=o.expires_at-o.validity_weeks*7*86400;}o.remaining-=take;left-=take;if(!left)break}days.push({d,status:'eligible'})}return days}
function ensureWeeklyAvailability(plan){const key=weeklyKey();if(!key){weeklyAvailability={key:'',state:'idle',days:{}};return;}const dates=plan.filter(x=>x.status==='eligible').map(x=>x.d);const signature=key+'|'+dates.join(',');if(weeklyAvailability.key===signature)return;const state={key:signature,state:'loading',days:{}};weeklyAvailability=state;const time=start,n=duration; if(local){for(let d of dates)state.days[d]=available(d,n,load()).includes(time);state.state='ready';return}Promise.all(dates.map(async d=>[d,(await api('slots?date='+d+'&duration='+n)).slots.includes(time)])).then(rows=>{if(weeklyAvailability!==state)return;state.days=Object.fromEntries(rows);state.state='ready';summary()}).catch(()=>{if(weeklyAvailability!==state)return;state.state='error';summary()})}
function weeklyMax(){let plan=weeklyPlan();if(!plan.length){if(!weeklyKey())weeklyAvailability={key:'',state:'idle',days:{}};return 0;}ensureWeeklyAvailability(plan);let max=0;for(let x of plan){if(x.status!=='eligible'||(weeklyAvailability.state==='ready'&&!weeklyAvailability.days[x.d]))break; if(weeklyAvailability.state!=='ready'&&max>=1)break;max++}return max}
function syncWeekly(){let box=$('#weeklyBooking'),check=$('#weeklyRepeat'),sel=$('#weeklyCount'),plan=weeklyPlan(),max=weeklyMax(),prev=Number(sel.value)||2;box.classList.toggle('hidden',!!editing);if(editing||max<2)check.checked=false;check.disabled=!!editing||max<2||busy;sel.replaceChildren();for(let i=2;i<=max;i++){let opt=make('option','',i+'회');opt.value=i;sel.append(opt)}if(max>=2)sel.value=String(Math.min(max,Math.max(2,prev)));sel.disabled=busy;let remaining=lessonCredits(duration);const hint=$('#weeklyLimitHint');hint.textContent=!student||editing?'':remaining<2?(leftoverUnits(duration)?'':'잔여 수강권 '+balance(duration)+'회 · ')+'반복 예약은 2회 이상부터 가능합니다.':!selected||!start?'날짜와 시간을 먼저 선택해 주세요.':weeklyAvailability.state==='loading'?'반복 예약 가능 날짜 확인 중…':weeklyAvailability.state==='error'?'반복 예약 가능 날짜를 확인하지 못했습니다. 날짜를 다시 선택해 주세요.':'잔여 수강권 '+balance(duration)+'회 · 최대 '+max+'회 예약 가능 (첫 수업 포함)';$('#weeklyOptions').classList.toggle('hidden',!check.checked);const list=$('#weeklyDates');list.replaceChildren();if(check.checked){plan.slice(0,weeklyCount()).forEach(x=>list.append(make('span','weekly-available',studentDateLabel(x.d)+' '+start+' · 예약 가능')))}let issues=$('#weeklyIssues');issues.replaceChildren();if(student&&!editing&&start&&selected&&remaining>=2)for(let x of plan){let reason=x.status==='eligible'?(weeklyAvailability.state==='ready'&&weeklyAvailability.days[x.d]===false?'예약 불가 (이미 예약되었거나 운영시간 제한)':''):x.status;if(reason)issues.append(make('p','tiny weekly-unavailable',x.d+' '+start+' · '+reason))}return weeklyCount()}
$('#weeklyRepeat').onchange=summary;$('#weeklyCount').onchange=summary;
function summary(){let valid=lessonDurations().includes(duration),need=!editing&&valid&&(start&&selected?!slotCredit(selected,start,duration):lessonCredits(duration)<1);$('#sumDuration').textContent=valid?duration+'분':'미선택';$('#sumDate').textContent=valid&&selected?studentDateLabel(selected):'미선택';$('#sumTime').textContent=valid&&start?studentTimeRange(start,hm(mins(start)+duration))+lessonZoneHint(selected,start,hm(mins(start)+duration)):'미선택';const repeats=syncWeekly();$('#sumPrice').textContent=valid?(editing?'추가 차감 없음':repeats<2&&leftoverUnits(duration)||repeats+'회'):'—';syncBookingPass(valid&&!editing&&repeats<2);$('#bookingBalance').textContent=editing?'기존 예약 · 추가 차감 없음':'';const pay=$('#pay');pay.type='submit';pay.classList.remove('buy-first');pay.onclick=null;pay.disabled=slotWatchMode||!student||!valid||busy||need||!start;const buy=$('#bookingBuyPass');const buying=!!student&&!admin&&need&&!slotWatchMode&&!isStudioNativeApp();buy.classList.toggle('hidden',!buying);pay.classList.toggle('hidden',buying);buy.onclick=async()=>{await openPassManager();if(student&&!admin&&!editing)purchasePassNotice()};const dateLabel=valid&&selected?studentDateLabel(selected):'';const timeLabel=valid&&start?start:'';pay.textContent=busy?'예약 처리 중…':editing?'예약 변경하기':repeats>1?'매주 '+repeats+'회 예약하기':'예약하기'}
let bookingSuccessOwner=null;
function showBookingSuccess(payload,count,wasEdit){
 const dialog=$('#bookingSuccessDialog');
 bookingSuccessOwner=student?.id;
 $('#bookingSuccessTitle').textContent=wasEdit?'예약이 변경되었어요.':'영어로 만나요!';
 $('#bookingSuccessSubtitle').textContent=wasEdit?'변경된 수업을 확인해 주세요.':'예약이 완료되었어요.';
 $('#bookingSuccessDate').textContent=studentDateLabel(payload.date)+' · '+studentTimeRange(payload.start,hm(mins(payload.start)+payload.duration))+lessonZoneHint(payload.date,payload.start,hm(mins(payload.start)+payload.duration));
 const region=payload.lesson_mode==='online'?'온라인 · Google Meet':locationForDate(payload.date,payload.lesson_location)==='bangbae'?'방배역 대면 수업':'영등포구청역 대면 수업';
 $('#bookingSuccessLesson').textContent=payload.duration+'분 수업 · '+region;
 $('#bookingSuccessRepeat').hidden=!wasEdit&&count===1;
 $('#bookingSuccessRepeat').textContent=wasEdit?'추가 차감 없음':'매주 '+count+'회 예약 · 수강권 '+count+'회 사용';
 $('#bookingSuccessRefresh').hidden=true;
 dialog.hidden=false;
 revealBelowHeader(dialog);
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
function canCancel(r){return !!r?.pass_order&&isConfirmedLesson(r)&&seoulLessonMillis(r.date,r.start)>Date.now()}
function localDebit(orders,owner,n,until=Date.now(),chosen=''){let {orders:os,units:left}=lessonOrders(orders.filter(o=>o.student_id===owner&&(!chosen||o.id===chosen)&&activePass(o)&&projectedPassExpiry(o,until-n*60000)>=until&&o.remaining>0),n);if(!os.length)throw Error('예약하려면 해당 시간의 수강권 1회가 필요합니다.');let alloc=[];for(let o of os){let take=Math.min(left,Number(o.remaining));if(o.validity_weeks&&(!o.validity_start_at||o.validity_start_at*1000>Date.now())){o.expires_at=projectedPassExpiry(o,until-n*60000)/1000;o.validity_start_at=o.expires_at-o.validity_weeks*7*86400;}o.remaining-=take;left-=take;alloc.push([o.id,take]);if(!left)break}return alloc}
// Half a pass is the smallest unit, so a lesson booked with a half returns that half or nothing.
function returnedPasses(r,fraction){const units=fraction*bookingUnits(r);return units<0.5?0:units}
// Units taken from the pass: 1, or the returned half a shorter lesson was booked with.
function bookingUnits(r){return r.pass_units||(r.pass_allocations||[[r.pass_order,1]]).reduce((a,[,used])=>a+used,0)}
function localRefund(orders,x,fraction){let alloc=x.pass_allocations||[[x.pass_order,1]],returned=returnedPasses(x,fraction),left=returned;for(let [id,used] of alloc){let amount=Math.min(left,used);if(!amount)break;let o=orders.find(o=>o.id===id&&o.student_id===x.student_id&&Number(o.duration)>=Number(x.duration)&&['paid','demo'].includes(o.status));if(!o||Number(o.remaining)+amount>Number(o.quantity))throw Error('수강권 잔여 횟수를 확인해 주세요.');o.remaining=Number(o.remaining)+amount;left-=amount}if(left)throw Error('수강권 잔여 횟수를 확인해 주세요.');return returned}
// Within 48 hours a lesson may still move to another open time on its own date.
// It then keeps the late cancellation terms (late_change), even if its new start is further away.
// Only offline and sample bookings calculate their own return.
function cancellationFraction(r){return canChangeAnyDay(r)?1:Number(r.duration)===25?0:r.date===seoulDayKey(Date.now())?0.5/bookingUnits(r):0.5}
function canChangeSameDay(r){return r.date>seoulDayKey(Date.now())&&!!r.pass_order&&isConfirmedLesson(r)&&seoulLessonMillis(r.date,r.start)-Date.now()>=studioSupport.policy.timeHours*3600000}
function canChangeTo(r,date){return canChangeAnyDay(r)||(date===r.date&&canChangeSameDay(r))}
// The usual limits do not apply when the teacher asked for the change.
function canChangeAnyDay(r){return canChange(r)||!!r.change_requested&&r.date>seoulDayKey(Date.now())&&isConfirmedLesson(r)&&seoulLessonMillis(r.date,r.start)>Date.now()}
async function cancellationQuote(r,teacher=false){
 const {id,date,start,duration}=r;
 const quote=local?{id,date,start,duration,pass_returned:r.pass_order?returnedPasses(r,teacher?1:cancellationFraction(r)):0}:
  (await api(teacher?'admin/booking-change':'student/change',{id,action:'quote'})).quote;
 if(!quote||quote.id!==id||quote.date!==date||quote.start!==start||Number(quote.duration)!==Number(duration)||!Number.isFinite(quote.pass_returned))
  throw Error('예약 정보가 변경되었습니다. 다시 확인해 주세요.');
 return quote;
}
function cancellationMessage(quote){
 return quote.date+' '+quote.start+' · '+quote.duration+'분 수업 예약을 취소할까요?\n'+
  (quote.pass_returned?'수강권 '+quote.pass_returned+'회가 반환됩니다.':'수강권은 반환되지 않습니다. (0회)');
}
function startLessonChange(r){
 editing=r;$('#bookingForm').elements.lesson_mode.value=r.lesson_mode==='online'?'online':r.lesson_location==='bangbae'?'bangbae':'in_person';
 duration=Number(r.duration);selected=r.date;start='';[year,month]=selected.split('-').map(Number);month--;
 $('#receipt').classList.add('hidden');$('#error').textContent='';
 $('#editNotice').textContent=canChangeAnyDay(r)?duration+'분 수업의 새 날짜와 시간을 골라 주세요. 수강권은 추가로 차감되지 않아요.':'수업 전날까지 같은 날짜의 다른 빈 시간으로 바꿀 수 있어요. 수강권은 추가로 차감되지 않고, 취소 기준은 바꾸기 전과 같아요.';
 $('#editNotice').append(button('변경 취소','link',()=>{resetEdit();view('student')}));$('#editNotice').classList.remove('hidden');
 renderDur();renderCal();view('student');
}
function canChange(r){return !r.late_change&&!!r.pass_order&&isConfirmedLesson(r)&&seoulLessonMillis(r.date,r.start)-Date.now()>=studioSupport.policy.dateHours*3600000}
function resetEdit(){editing=null;$('#bookingForm').elements.lesson_mode.value='in_person';if(!lessonDurations().includes(duration))duration=50;start='';$('#editNotice').classList.add('hidden');renderDur();summary()}
$('#bookingForm').onsubmit=async e=>{e.preventDefault();if(slotWatchMode||!student||!lessonDurations().includes(duration)||!start||busy)return;if(!editing&&!slotCredit(selected,start,duration)){$('#error').textContent='수강권을 먼저 구매해 주세요';purchasePassNotice();return;}let count=weeklyCount();if(!editing&&count>weeklyMax()){$('#error').textContent='잔여 수강권 또는 유효기간을 확인해 주세요. 예약은 진행되지 않았습니다.';if(lessonCredits(duration)<count||weeklyPlan().some(x=>x.status==='유효기간 초과'))shortagePassNotice();summary();return;}const chosenPass=count===1&&!$('#bookingPass').hidden?$('#bookingPass').value:'';busy=true;summary();$('#error').textContent='';let details=Object.fromEntries(new FormData(e.target));Object.assign(details,locationSelection(details.lesson_mode));let payload={lesson_mode:details.lesson_mode,lesson_location:details.lesson_location,repeat_count:count,focus:details.focus==='기타 (직접입력)'?String(details.customFocus||'').trim():details.focus,date:selected,start,duration};if(!editing&&chosenPass)payload.pass_order=chosenPass;try{let wasEdit=!!editing,confirmedStart=start;if(editing){if(local){let rows=load(),r=rows.find(r=>r.id===editing.id&&r.student_id===student.id);if(!r||!canChangeTo(r,selected))throw Error('수업 당일에는 취소만 가능합니다. 다른 날짜로 변경하려면 수업 시작 48시간 전에 신청해 주세요.');if(!available(selected,duration,rows.filter(x=>x.id!==r.id)).includes(start))throw Error('이미 예약되었거나 이용할 수 없는 시간입니다.');if(r.lesson_mode!==details.lesson_mode||r.date!==selected||r.start!==start)r.meeting_url='';Object.assign(r,{late_change:!canChange(r),date:selected,start,end:hm(mins(start)+duration),lesson_mode:details.lesson_mode,lesson_location:details.lesson_mode==='online'?'online':locationForDate(selected,details.lesson_location)});save(rows)}else await api('student/change',{id:editing.id,action:'reschedule',date:selected,start,lesson_mode:details.lesson_mode,lesson_location:details.lesson_location});resetEdit()}else if(local){let rows=load(),orders=allOrders();for(let i=0;i<count;i++){let d=weeklyDate(selected,i);if(!available(d,duration,rows).includes(start))throw Error(d+' '+start+' 예약이 불가능합니다. 예약은 진행되지 않았습니다.');let alloc=localDebit(orders,student.id,duration,seoulLessonMillis(d,start)+duration*60000,chosenPass);rows.push({id:crypto.randomUUID(),...payload,date:d,lesson_location:payload.lesson_mode==='online'?'online':locationForDate(d,payload.lesson_location),name:student.name,email:student.email,phone:student.phone,student_id:student.id,end:hm(mins(start)+duration),amount:0,status:'demo',pass_order:alloc[0][0],pass_allocations:alloc})}saveOrders(orders);save(rows)}else {const booked=await api('book',payload);if(!config.review&&!config.test&&booked.status==='paid'){const region=payload.lesson_mode==='online'?'online':locationForDate(payload.date,payload.lesson_location);const info={duration:payload.duration,lesson_count:booked.count,lesson_mode:payload.lesson_mode,lesson_location:region};window.blissfulAnalytics?.send('lesson_booked',info);if(booked.trial_count>0)window.blissfulAnalytics?.send('trial_booked',{...info,lesson_count:booked.trial_count});}}$('#receipt').classList.add('hidden');$('#weeklyRepeat').checked=false;start='';e.target.reset();syncCustomFocus();showBookingSuccess(payload,count,wasEdit);try{await loadPasses();await loadHistory();renderSlots()}catch(refreshError){if(!$('#bookingSuccessDialog').hidden)$('#bookingSuccessRefresh').hidden=false;}}catch(err){$('#error').textContent=err.message;if(/수강권이 부족하거나 수업일에 유효하지 않습니다|You need one full matching pass to book/i.test(err.message))purchasePassNotice();renderSlots()}finally{busy=false;summary()}};
function lessonDurations(){if(student?.guest_trial&&!editing)return [50];if(editing)return [Number(editing.duration)];return [25,50,100]}
function slotCredit(d,t,n){return lessonOrders(studentPassOrders().filter(r=>activePass(r)&&projectedPassExpiry(r,seoulLessonMillis(d,t))>=seoulLessonMillis(d,t)+n*60000),n).units>0}
function renderBalances(el){el.replaceChildren();let durations=[...new Set([25,50,100,...studentPassOrders().filter(r=>activePass(r)&&Number(r.remaining)>0).map(r=>Number(r.duration))])].filter(n=>Number.isFinite(n)&&n>0).sort((a,b)=>a-b);for(let n of durations){let count=balance(n),chip=make('span','booking-pass-chip pass-'+n+(count<1?' no-credit':''));chip.append(make('span','booking-pass-duration',n+'분'),make('span','booking-pass-quantity',String(count)+'회'));chip.setAttribute('aria-label',n+'분 잔여 수강권 '+count+'회');el.append(chip)}}
function tossEnabled(){return !globalThis.studioStudentPreview&&!local&&config.checkoutEnabled===true&&!config.demo&&!!config.clientKey}
function bankEnabled(){return !local&&config.bankTransferEnabled===true&&!config.review&&!!config.bankAccount}
function bankAutoEnabled(){return bankEnabled()&&config.bankAutoEnabled===true}
function cardRequestEnabled(item=cartItem){return !local&&config.cardRequestEnabled===true&&!config.review&&!item?.bankTest}
function cardSelected(){return cardRequestEnabled()&&$('#paymentChoice').value==='card'}
function bankSelected(){return bankEnabled()&&(cartItem?.bankTest||$('#paymentChoice').value==='bank'||(!cardSelected()&&!tossEnabled()))}
function paymentsEnabled(){return cartItem?.bankTest?bankEnabled():tossEnabled()||bankEnabled()||cardRequestEnabled()}
function checkoutPendingBankOrder(){
 return studentPassOrders().find(o=>o.payment_method==='bank'&&o.status==='bank_pending');
}
function renderCheckoutExistingBankOrder(){
 const box=$('#checkoutExistingBankOrder');if(!box)return;
 const order=bankSelected()&&cartItem?checkoutPendingBankOrder():null;
 box.hidden=!order;box.replaceChildren();if(!order)return;
 const requested=!!order.bank_cancel_requested_at;
 box.append(make('h3','','기존 주문 확인'),make('p','',itemName(orderItem(order))+' · '+fmt(order.amount)));
 if(requested)box.append(make('p','tiny','주문 취소 요청을 확인하고 있습니다.'));
 const actions=make('div','checkout-existing-actions');
 actions.append(button('주문 보기','secondary',()=>openReceivedOrder(order)));
 actions.append(button('구매내역','secondary',()=>view('purchaseHistory')));
 const refresh=button('새로고침','secondary',async()=>{refresh.disabled=true;try{await loadPasses()}catch(e){setStudioNotice($('#checkoutError'),e.message||'주문 상태를 확인하지 못했습니다.','error')}finally{refresh.disabled=false;}});
 refresh.setAttribute('aria-label','주문 상태 새로고침');
 actions.append(refresh);box.append(actions);
}
function syncPaymentAvailability(){
 const enabled=paymentsEnabled(),choice=$('#paymentChoice');
 choice.disabled=bundleBusy;
 choice.querySelector('[value="bank"]').disabled=!bankEnabled();
 choice.querySelector('[value="card"]').disabled=!cardRequestEnabled();
 choice.querySelector('[value="toss"]').disabled=!tossEnabled()||!!cartItem?.bankTest;
 if(cartItem?.bankTest)choice.value='bank';
 else if(!choice.selectedOptions[0]||choice.selectedOptions[0].disabled)choice.value=defaultCheckoutPaymentMethod();
 const bank=bankSelected(),card=cardSelected();
 $('#cashReceiptFields').classList.toggle('hidden',!config.cashReceiptEnabled||!bank);
 $('#bankCheckout').classList.toggle('hidden',!bankEnabled()&&!cardRequestEnabled());
 $('#cardCheckoutGuide').hidden=!card;
 configureManualContactLink($('#manualCardContact'));
 const missingRecipient=syncCardDelivery(card);
 $('#bankCheckoutFields').classList.toggle('hidden',!bank);
 for(const el of document.querySelectorAll('#bankCheckoutFields .bank-account-display,#bankCheckoutFields .bank-amount-row'))el.classList.toggle('hidden',bankAutoEnabled());
 $('#bankAccountInfo').textContent=bankEnabled()?[config.bankAccount.bank,config.bankAccount.account,'예금주 '+config.bankAccount.holder].join(' · '):'';
 $('#paymentChoiceLabel').classList.toggle('hidden',!!cartItem?.bankTest);
 $('#bankPendingNotice').textContent=globalThis.studioSampleSession?'미리보기에서는 결제나 입금이 발생하지 않습니다.':'주문을 먼저 접수하시면 입금 계좌와 금액을 안내해 드립니다.';
 $('#bankPendingNotice').classList.toggle('hidden',!bankEnabled()||(!bankAutoEnabled()&&tossEnabled()));
 const help=$('#bankCheckoutHelp');if(help)help.textContent=globalThis.studioSampleSession?'연습용 이름을 입력해 주세요.':'실제 송금할 입금자명을 입력해 주세요.';
 if(globalThis.studioSampleSession&&bank){
  $('#bankDepositor').autocomplete='off';
  $('#cashReceiptFields > .tiny').textContent='샘플 현금영수증을 표시합니다. 실제 번호를 입력하지 마세요. 외부로 전송되지 않습니다.';
  $('#bankCheckoutHelp + .tiny').textContent='주문 후 모의 입금 완료를 누르면 샘플 수강권이 지급됩니다.';
 }
 $('#bankAmount').textContent=fmt(cartItem?itemPrice(cartItem):0);$('#copyBankAccount').disabled=!bankEnabled();$('#copyBankAmount').disabled=!cartItem;
 $('#checkoutPay').textContent=card?'주문하기':bank?'주문 접수하기':(config.test?'테스트 결제하기 ':'결제하기 ')+fmt(cartItem?itemPrice(cartItem):0);
 $('#buyBundle').disabled=bundleBusy||!passSelection();$('#checkoutPay').disabled=missingRecipient||!enabled||bundleBusy||!cartItem;
 $('#checkoutUnavailable').classList.toggle('hidden',enabled);$('#checkoutBack').disabled=bundleBusy;$('#paymentUnavailable').classList.toggle('hidden',enabled);
 $('#homeTrial').disabled=!hasBookableTrial();$('#homeTrial').title='';renderCheckoutExistingBankOrder();
}
// Checkout must work before the deferred customer desk script has loaded.
function configureManualContactLink(link,english=false){
 const channel=!!config.kakaoChannel&&!config.review&&!window.studioSampleSession;
 link.href=channel?'/kakao':'/contact';
 link.textContent=channel?(english?'KakaoTalk channel':'카카오톡 채널'):(english?'Customer centre':'고객센터');
 return link;
}
function manualContactLink(english=false){return configureManualContactLink(newTabLink(null,'','link'),english)}
$('#paymentChoice').onchange=syncPaymentAvailability;
function showCardInstructions(element){
 element.replaceChildren(make('span','','카카오톡이나 문자로 받으신 '),make('strong','','결제선생 청구서'),make('span','','에서 카드로 결제해 주세요.'));
}
function syncCardDelivery(card){
 const auto=card&&config.cardInvoiceAuto===true;
 const choice=$('#invoiceRecipient'),input=$('#invoicePhone'),label=$('#invoicePhoneLabel');
 const phone=smsPhoneKey(student?.phone),saved=/^010[0-9]{8}$/.test(phone)?phone:'';
 // Keep the alternate number only in this checkout's DOM, never in cart storage.
 if(invoiceOwner!==student?.id||invoiceCart!==cartItem||invoiceDefault!==saved){
  invoiceOwner=student?.id;invoiceCart=cartItem;invoiceDefault=saved;
  input.value='';input.removeAttribute('aria-invalid');
  choice.replaceChildren();
  if(saved&&cartItem)choice.add(new Option('내 번호 · 010-****-'+saved.slice(-4),saved));
  choice.add(new Option('다른 번호 입력',''));
 }
 $('#cardCheckoutGuide ol').classList.toggle('hidden',auto);
 $('#invoiceDelivery').hidden=!auto;
 const instructions=$('#invoiceInstructions');
 instructions.hidden=!auto;
 if(auto&&globalThis.studioSampleSession)instructions.textContent='샘플 청구서입니다. 실제 문자 발송이나 결제는 없습니다.';
 else if(auto&&!instructions.childNodes.length)instructions.textContent='청구서가 곧 도착할 거예요. 받으신 청구서에서 카드로 결제해 주세요.';
 const manual=!choice.value;
 choice.hidden=!saved;choice.disabled=!auto||!saved||bundleBusy;
 label.htmlFor=saved?'invoiceRecipient':'invoicePhone';
 input.hidden=!manual;input.disabled=!auto||!manual||bundleBusy;
 input.required=auto&&manual;
 const hint=$('#invoicePhoneHint');
 hint.hidden=!manual;
 if(!auto)return false;
 const valid=!!selectedInvoicePhone();
 const invalid=manual&&!valid&&(input.getAttribute('aria-invalid')==='true'||smsPhoneKey(input.value).length>=11);
 input.setAttribute('aria-invalid',String(invalid));
 hint.textContent=invalid?'010으로 시작하는 휴대전화 번호 11자리를 입력해 주세요.':'이번 주문에만 사용할 번호를 입력해 주세요.';
 return !valid;
}
let invoiceOwner,invoiceCart,invoiceDefault;
function selectedInvoicePhone(){
 const phone=$('#invoiceRecipient').value||smsPhoneKey($('#invoicePhone').value);
 return /^010[0-9]{8}$/.test(phone)?phone:'';
}
$('#invoiceRecipient').onchange=()=>{
 syncPaymentAvailability();
 if(!$('#invoicePhone').hidden)$('#invoicePhone').focus();
};
$('#invoicePhone').oninput=syncPaymentAvailability;
$('#invoicePhone').onblur=e=>{
 if(!e.target.disabled&&!selectedInvoicePhone()){
  e.target.setAttribute('aria-invalid','true');
  syncPaymentAvailability();
 }
};
async function copyBankValue(value,status=$('#bankCopyStatus')){
 try{
  await copyStudioText(value);
  setStudioNotice(status,'복사했습니다.','success');
 }catch{
  setStudioNotice(status,'자동 복사가 되지 않았습니다. 표시된 정보를 직접 복사해 주세요.','info');
 }
}
$('#copyBankAccount').onclick=()=>{if(bankEnabled())copyBankValue(config.bankAccount.account)};$('#copyBankAmount').onclick=()=>{if(cartItem&&bankSelected())copyBankValue(itemPrice(cartItem))};
function renderPasses(){
 const pending=checkoutPendingBankOrder(),resume=$('#resumeBankOrder');
 if(resume){
  resume.hidden=Number(pending?.bank_auto)!==1;
  resume.onclick=resume.hidden?null:()=>openReceivedOrder(pending);
 }
 const test=$('#buyBankTestPass'),testOptions=$('#bankTestPassOptions');
 if(test&&testOptions){
  testOptions.hidden=!student?.bank_test_allowed||!!student?.guest_trial||!!admin;
  test.disabled=!bankEnabled()||bundleBusy;
 }
 syncPaymentAvailability();syncTrialAvailability();renderBalances($('#passBalances'));renderPurchaseHistory();renderPassRows();
}

let historyPage=1,historyOwner=null;
function historyYear(r){let t=Number(r.created);if(!Number.isFinite(t)||t<=0)return 'unknown';return new Intl.DateTimeFormat('en',{timeZone:'Asia/Seoul',year:'numeric'}).format(new Date(studioTimestampMillis(t)));}
function placePurchaseHistory(){const guest=!!student?.guest_trial,slot=$(guest?'#guestHistorySlot':'#profileHistorySlot'),card=$('#passHistoryCard');if(card.parentElement!==slot)slot.append(card);$('#guestHistorySlot').classList.toggle('hidden',!guest);$('#purchaseHistoryLink').classList.toggle('hidden',guest);$('#passes').classList.toggle('guest-history-mode',guest);}
function purchaseHistoryGroup(order){
 const request=pendingOrderRequest(order);
 if(request)return request;
 if(order.status==='bank_pending'&&order.bank_cancel_requested_at)return 'cancel';
 switch(order.status){
  case 'bank_pending':case 'card_pending':return 'pending';
  case 'bank_rejected':case 'card_cancelled':return 'cancel';
  case 'refund_pending':case 'refunded':return 'refund';
  case 'paid':return Number(order.amount)>0?'paid':'';
  default:return '';
 }
}
function renderPurchaseHistory(){
 placePurchaseHistory();
 renderStudentManualReceipts();
 renderStudentManualTransactions();
 const select=$('#historyYear'),status=$('#historyStatus'),owner=student?.id||null;
 if(historyOwner!==owner){
  historyOwner=owner;
  historyPage=1;
  select.value=status.value='all';
 }
 const old=select.value||'all';
 const orders=studentPassOrders().slice().sort((a,b)=>Number(b.created)-Number(a.created));
 const years=[...new Set(orders.map(historyYear))].sort((a,b)=>b.localeCompare(a));
 select.replaceChildren(new Option('전체 연도','all'));
 for(const y of years)select.add(new Option(y==='unknown'?'날짜 미기록':y+'년',y));
 select.value=years.includes(old)?old:'all';
 const filtered=orders.filter(r=>
  (select.value==='all'||historyYear(r)===select.value)&&
  (status.value==='all'||purchaseHistoryGroup(r)===status.value));
 const batch=studioListPage(filtered,historyPage,5);
 historyPage=batch.page;
 renderOrders($('#passOrders'),batch.items);
 if(!filtered.length&&orders.length)$('#passOrders').textContent='선택한 조건에 맞는 구매 내역이 없습니다.';
 $('#historyPagination').classList.toggle('hidden',!filtered.length);
 $('#historyCount').textContent=filtered.length?'총 '+filtered.length+'건 · '+(batch.start+1)+'–'+batch.end+'건':' ';
 studioPager($('#historyPages'),batch,page=>{historyPage=page;renderPurchaseHistory()},'history');
}
$('#historyStatus').onchange=$('#historyYear').onchange=()=>{historyPage=1;renderPurchaseHistory()};
$('#purchaseHistoryLink').onclick=()=>view('purchaseHistory');
// Receipt presentation and export live in booking-receipts.js.
$('#receiptPreviewDialog').addEventListener('close',()=>{receiptPreviewEpoch++;previewOrderId=null;$('#receiptPreviewBody').replaceChildren();$('#receiptPreviewBody').classList.remove('receipt-rendered');});
$('#closeReceiptPreview').onclick=()=>$('#receiptPreviewDialog').close();$('#printReceiptPreview').onclick=()=>{if(previewOrderId)printOrder(previewOrderId)};


const cashReceiptTimingGuide='현금영수증은 발행일 다음 날 오전 10시 이후 국세청 처리 결과를 확인할 수 있습니다. 처리 완료 후 충전 내역에서 PDF를 확인할 수 있으며, 처리 상황에 따라 지연될 수 있습니다.';
function requestTestCashReceipt(order){
 if(!student||admin||!student.bank_test_allowed||!config.cashReceiptEnabled)return;
 const owner=student.id;const d=studioFormDialog('testCashReceiptDialog','testCashReceiptTitle');
 if(d.open)return;d.replaceChildren();
 const heading=make('h2','','현금영수증 발급');heading.id='testCashReceiptTitle';
 const f=make('form'),typeLabel=make('label','','발급 유형'),type=make('select'),numberLabel=make('label','','휴대폰 번호 또는 현금영수증 카드 번호'),input=make('input'),status=make('p','message');
 type.append(new Option('소득공제','personal'),new Option('지출증빙','corporate'));typeLabel.append(type);input.required=true;input.maxLength=40;input.inputMode='numeric';input.autocomplete='off';numberLabel.append(input);
 type.onchange=()=>{numberLabel.firstChild.textContent=type.value==='corporate'?'사업자등록번호':'휴대폰 번호 또는 현금영수증 카드 번호';input.value=''};
 const actions=make('div','board-actions'),save=submitButton('발급 요청');actions.append(save,button('취소','secondary',()=>d.close()));status.setAttribute('role','status');
 f.append(make('p','sub','실제 결제금액 '+fmt(order.amount)+'의 국세청 현금영수증 발급을 요청합니다.'),typeLabel,numberLabel,make('p','tiny',cashReceiptTimingGuide),actions,status);
 f.onsubmit=async e=>{e.preventDefault();if(student?.id!==owner||admin)return;save.disabled=true;status.textContent='';try{await api('student/test-cash-receipt',{id:order.id,cash_receipt_type:type.value,cash_receipt_identifier:input.value.trim()});input.value='';d.close();await loadPasses()}catch(e){status.textContent=e.message||'발급 요청 상태를 확인해 주세요.';try{await loadPasses()}catch(_){}}finally{save.disabled=false}};
 d.append(heading,f);d.showModal();
}
function openAdminCashReceipt(order){
 if(!admin||student||local||config.review)return;
 const d=studioFormDialog('adminCashReceiptDialog','adminCashReceiptTitle');
 if(d.open)return;d.replaceChildren();
 const heading=make('h2','','현금영수증 수동 발행');heading.id='adminCashReceiptTitle';
 const f=make('form'),mode=make('select'),type=make('select'),num=make('input'),approval=make('input'),verify=make('input'),status=make('p','message');
 const label=(name,field)=>{const e=make('label','',name);e.append(field);return e};
 if(config.cashReceiptEnabled)mode.append(new Option('페이싱크 발급 요청','issue'));
 mode.append(new Option('홈택스 등 외부 발급 내역 등록','record_external'));
 type.append(new Option('소득공제','personal'),new Option('지출증빙','corporate'),new Option('자진발급','self'));
 num.inputMode='numeric';num.autocomplete='off';num.maxLength=40;approval.maxLength=40;approval.autocomplete='off';
 const numLabel=label('휴대폰 번호 또는 현금영수증 카드 번호',num),approvalLabel=label('실제 국세청 승인번호',approval),verifyLabel=make('label','check');verify.type='checkbox';verify.required=true;const verifyText=make('span');verifyLabel.append(verify,verifyText);
 const hint=make('p','tiny'),actions=make('div','board-actions'),save=submitButton('');status.setAttribute('role','status');
 const home=newTabLink('https://www.hometax.go.kr/','현금영수증 발급 (홈택스)');
 actions.append(save,button('닫기','secondary',()=>d.close()));
 function sync(){const external=mode.value==='record_external',needsNumber=!external&&type.value!=='self';numLabel.hidden=!needsNumber;numLabel.classList.toggle('hidden',!needsNumber);num.disabled=!needsNumber;num.required=needsNumber;if(!needsNumber)num.value='';numLabel.firstChild.textContent=type.value==='corporate'?'사업자등록번호':'휴대폰 번호 또는 현금영수증 카드 번호';approvalLabel.hidden=!external;approvalLabel.classList.toggle('hidden',!external);approval.required=external;approval.disabled=!external;if(!external)approval.value='';verify.checked=false;verifyText.textContent=external?'외부에서 실제 발급 완료 및 승인번호 확인':'실제 입금 확인 및 기존 발급 내역 없음 확인';hint.textContent=external?'외부에서 발급한 영수증을 등록합니다. 이 작업은 국세청에 새로 발급하지 않습니다.':cashReceiptTimingGuide;save.textContent=external?'발급 내역 저장':'발급 요청';home.hidden=!external}
 mode.onchange=type.onchange=sync;sync();
 f.append(make('p','sub',(order.student_display_name||order.name||'회원')+' · '+fmt(order.amount)),label('처리 방식',mode),label('발급 유형',type),numLabel,approvalLabel,home,hint,verifyLabel,actions,status);
 f.onsubmit=async e=>{e.preventDefault();if(!admin||student||save.disabled||!verify.checked)return;save.disabled=true;status.textContent='';try{
  const result=await api('admin/cash-receipt',{id:order.id,action:mode.value,cash_receipt_type:type.value,cash_receipt_identifier:num.value.trim(),approval:approval.value.trim(),verified:true});
  num.value='';approval.value='';order.cash_receipt=result.cash_receipt;d.close();
  try{await refresh();if(currentStudioView==='extras')await loadExtras()}catch(_){centerNotice('처리 내역이 저장되었어요. 목록을 새로고침해 주세요.');return}centerNotice('현금영수증 처리 내역이 저장되었어요.');
 }catch(err){status.textContent=err.message||'발급 상태를 확인해 주세요.'}finally{save.disabled=false}};
 d.addEventListener('close',()=>{num.value='';approval.value='';},{once:true});d.append(heading,f);d.showModal();
}
function cashReceiptHelp(){const details=make('details','cash-receipt-help'),summary=make('summary','cash-receipt-info','ⓘ');summary.setAttribute('aria-label','현금영수증 발급 안내');summary.title='현금영수증 발급 안내';details.append(summary,make('p','tiny',cashReceiptTimingGuide));return details;}
function appendCashReceipt(r,left,actions,teacher){const cr=r.cash_receipt;if(!cr){if(!teacher&&student?.bank_test_allowed&&config.cashReceiptEnabled&&Number(r.amount)===1&&r.status==='paid'&&r.payment_method==='bank'&&r.payment_live===1)actions.append(button('현금영수증 발급','secondary',()=>requestTestCashReceipt(r)));return;}const states={waiting_payment:'입금 확인 후 발급',queued:'발급 대기',submitting:'발급 요청 중',PENDING:'국세청 처리 중',ISSUED:'발급 완료',FAILED:'발급 실패 · 확인 필요',uncertain:'발급 확인 필요',CANCELED:'취소 완료',skipped:'발급하지 않음',external_recorded:'외부 발급 내역 등록',external_cancel_required:'외부 취소 확인 필요'};left.append(make('div','tiny','현금영수증 · '+(states[cr.status]||'확인 필요')+(cr.self_issued?' (자진발급)':'')));if(!teacher&&['waiting_payment','queued','submitting','PENDING'].includes(cr.status))left.append(cashReceiptHelp());if(cr.cancel_status)left.append(make('div','tiny','현금영수증 취소 · '+(states[cr.cancel_status]||'확인 필요')));if(teacher){if(cr.approval)left.append(make('div','tiny','국세청 승인번호 · '+cr.approval));if(['FAILED','uncertain','submitting'].includes(cr.status)||['FAILED','uncertain','submitting'].includes(cr.cancel_status)){const link=newTabLink('https://paysync.kr/','페이싱크에서 확인');actions.append(link);}}else if(['queued','submitting','PENDING'].includes(cr.status)&&!cr.self_issued&&!cr.cancel_status){const pending=button('현금영수증 발급 처리 중','secondary',()=>{});pending.disabled=true;pending.setAttribute('aria-label','현금영수증 발급 처리 중');actions.append(pending);}else if(config.cashReceiptEnabled&&!cr.self_issued&&cr.status==='ISSUED'&&!cr.cancel_status){actions.append(button('현금영수증 보기','secondary',async()=>{if(globalThis.studioSampleSession)return viewOrderReceipt(r.id,'cash');try{const out=await api('student/cash-receipt/'+encodeURIComponent(r.id));if(out.url)location.assign(out.url);}catch(e){studioProblem(e.message||'현금영수증을 확인할 수 없습니다.')}}));}}
function invoiceLabel(order){
 const state=order.invoice_state;
 if(!state)return '';
 if(state==='sent')return order.invoice_provider==='manual'?'청구서 직접 발송 완료':'청구서 발송 완료';
 if(state==='sending'&&order.invoice_provider==='manual')return '청구서 직접 발송 중';
 if(state==='stopped')return '청구서 발송 중단';
 if(state==='review')return '청구서 발송 확인 필요';
 if(state==='failed')return '청구서 발송 실패';
 return '청구서 발송중';
}
function manualInvoiceBlockLabel(order){
 const reasons={
  not_unpaid:'미결제 주문 조건 불충족',
  previous_provider:'이전 발송 방식 또는 제공자 확인 필요',
  sent_timestamp:'기존 발송 시각 기록 있음',
  outside_window:'직접 발송 가능 기간 초과 또는 주문 시각 확인 필요',
  cancel_request:'취소 요청 처리 중',
  disabled:'운영 직접 발송 기능 비활성'
 };
 return reasons[order.manual_invoice_block_reason]||'직접 발송 가능 여부 확인 필요';
}
function pendingCardOrder(order){
 return order.payment_method==='card'&&order.status==='card_pending';
}
function pendingOrderRequest(order){
 if(order.request_state!=='pending')return '';
 if(order.request_kind==='cancel'&&pendingCardOrder(order))return 'cancel';
 if(order.request_kind==='refund'&&order.status==='paid')return 'refund';
 return '';
}
function orderRequestLabel(order){
 const kind=pendingOrderRequest(order);
 return kind==='cancel'?'취소 요청 접수':kind==='refund'?'환불 요청 접수':'';
}
function orderStatusLabel(order,compact=false){
 const request=orderRequestLabel(order);
 if(request)return request;
 const status={
  bank_pending:compact?'입금 확인 대기':'입금 확인 대기 중',
  bank_rejected:compact?'주문 취소':'입금 신청 취소',
  card_pending:'카드결제 대기',
  card_cancelled:compact?'주문 취소':'카드결제 취소',
  refund_pending:compact?'환불 대기':'환불 처리 중',
  refunded:'환불 완료',revoked:'회수 완료'
 }[order.status];
 if(status)return status;
 if(!compact&&order.amount===0)return '수동 발행 / 조정';
 if(order.status==='demo')return compact?'테스트':'테스트 · 결제 없음';
 if(order.status==='paid')return !compact&&config.test?'테스트 결제 완료':'결제 완료';
 return order.status;
}
function declinedOrderRequest(order){
 return order.request_state==='declined'&&['paid','card_pending'].includes(order.status);
}
function activeCardOrder(order){
 return pendingCardOrder(order)&&!pendingOrderRequest(order);
}
function trialPaymentBlocked(order,orders){
 // A previous invoice can settle after the replacement was ordered.
 return activeCardOrder(order)&&isTrialPass(order)&&orders.some(o=>o.id!==order.id&&blocksTrialPurchase(o));
}
function cardReorderItem(order){
 if(pendingOrderRequest(order)!=='cancel'||!student||admin||passOrdersOwner!==student.id)return null;
 if(order.payment_live!=null||order.paid_at||Number(order.remaining)>0)return null;
 const item=orderItem(order);
 if(!cardRequestEnabled(item)||!validCheckoutSelection(item))return null;
 const orders=studentPassOrders();
 // Trials are limited to one purchase even if their price has changed.
 if(isTrialItem(item)){
  if(trialPurchaseError(orders)||orders.some(o=>isTrialPass(o)&&(o.status==='pending'||activeCardOrder(o))))return null;
 }else if(orders.some(o=>activeCardOrder(o)&&sameItem(orderItem(o),item)&&o.amount===itemPrice(item)))return null;
 return item;
}
function cardReorderButton(order,style){
 if(!cardReorderItem(order))return null;
 const owner=student.id;
 return button('다시 주문',style,()=>{
  if(student?.id!==owner)return;
  const item=cardReorderItem(studentOrderById(order.id)||order);
  if(item)beginPassCheckout(item);
 });
}
function orderSummaryText(order){
 return orderPasses(order)+' · '+fmt(order.amount);
}
async function requestOrderChange(order,kind,control){
 if(!student||admin||local||config.review||control.disabled)return;
 const owner=student.id;
 const question=kind==='cancel'?'아직 결제하지 않은 주문의 취소를 요청할까요?':'환불을 요청할까요? 사용 내역을 확인한 뒤 환불 금액이 정해져요.';
 if(!confirm(orderSummaryText(order)+'\n'+question))return;
 control.disabled=true;
 try{
  await api('student/order-request',{id:order.id,kind});
  if(student?.id!==owner||admin)return;
  order.request_kind=kind;order.request_state='pending';
  if(receivedBankOrder?.id===order.id)Object.assign(receivedBankOrder,{request_kind:kind,request_state:'pending'});
  renderPurchaseHistory();
  centerNotice(orderRequestLabel(order)+' · '+orderSummaryText(order));
 }catch(e){if(student?.id===owner&&!admin)studioProblem(e.message)}
 finally{control.disabled=false}
 if(student?.id===owner&&!admin)try{await loadPasses()}catch(e){if(student?.id===owner)studioProblem(e.message)}
}
async function decideOrderRequest(order,action,control){
 if(!admin||student||local||config.review||control.disabled)return;
 const subject=order.request_kind==='cancel'?'취소':'환불';
 const question=action==='cancel'?'결제선생에서 미결제 상태와 청구서 취소를 모두 확인하셨나요? 확인하면 홈페이지 주문을 취소합니다.':subject+' 요청을 거절할까요? 회원의 구매 내역에 거절 결과가 표시됩니다.';
 if(!confirm([order.student_display_name||order.name,order.display_number,orderSummaryText(order),question].filter(Boolean).join('\n')))return;
 control.disabled=true;
 try{
  await api('admin/order-request',{id:order.id,request_id:order.request_id,action,verified:action==='cancel'});
  if(admin&&!student)centerNotice(action==='cancel'?'주문이 취소됐어요.':subject+' 요청을 거절했어요.');
 }catch(e){if(admin&&!student)studioProblem(e.message)}
 finally{control.disabled=false}
 if(admin&&!student)try{await loadExtras()}catch(e){if(admin&&!student)studioProblem(e.message)}
}
function appendOrderRequest(r,left,actions,teacher){
 if(pendingOrderRequest(r)){
  if(!teacher){
   if(globalThis.studioSampleSession)appendSampleSettlement(actions,r);
   const reorder=cardReorderButton(r,'secondary');
   if(reorder)actions.append(reorder);
  }
  if(teacher&&admin&&!student&&!local&&!config.review){
   if(r.request_kind==='cancel'){
    if(r.invoice_void_active){
     left.append(make('p','order-request-note','결제선생 청구서 취소 처리 중'));
     return;
    }
    if(['review','uncertain','queued','checking','voiding'].includes(r.invoice_void_state))
     left.append(make('p','order-request-note','결제선생 청구서 취소 결과 확인 필요'));
   }
   if(r.request_kind==='cancel'&&r.can_resolve_card_cancel===true){
    actions.append(button('주문 취소','secondary',e=>decideOrderRequest(r,'cancel',e.currentTarget)));
   }
   actions.append(button('요청 거절','secondary',e=>decideOrderRequest(r,'decline',e.currentTarget)));
  }
  return;
 }
 if(teacher&&declinedOrderRequest(r)){
  left.append(make('p','order-request-note',(r.request_kind==='cancel'?'취소':'환불')+' 요청이 거절됐어요.'));
 }
 if(teacher||local||admin||!student||student.guest_trial||config.review)return;
 if(activeCardOrder(r)&&r.can_request_card_cancel===true)
  actions.append(button('취소 요청','secondary',e=>requestOrderChange(r,'cancel',e.currentTarget)));
 if(r.status==='paid'&&r.payment_live===1&&Number(r.amount)>1)
  actions.append(button('환불 요청','secondary',e=>requestOrderChange(r,'refund',e.currentTarget)));
}
function purchaseTimestamp(r){
 const t=Number(r.created);
 if(!Number.isFinite(t)||t<=0)return '기록 없음';
 return new Intl.DateTimeFormat('sv-SE',{timeZone:'Asia/Seoul',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'}).format(new Date(studioTimestampMillis(t)));
}
function purchaseRow(title,amount,date,pill,actions,status){
 const row=make('div','admin-row topup-history-row'),summary=make('div','purchase-summary');
 row.dataset.orderStatus=status||'';
 title.className='topup-history-title';
 amount.className='topup-history-price';
 date.className='history-date';
 summary.append(title,amount,date,pill);
 row.append(summary);
 if(actions.childElementCount)row.append(actions);
 return row;
}
function showRefundHistory(r){
 const dialog=make('dialog','purchase-refund studio-compact-dialog');
 dialog.setAttribute('aria-label','환불 내역');
 dialog.append(make('h2','','환불 내역'),make('p','',r.duration+'분 × '+r.quantity+'회'),
  make('p','','주문일 · '+orderDate(r)),make('p','','결제 금액 · '+fmt(r.amount)),
  make('p','','환불 금액 · '+(r.refunded_amount==null?'기록 없음':fmt(r.refunded_amount))),
  button('닫기','secondary',()=>dialog.close()));
 showTemporaryDialog(dialog);
}
async function openManualCardInvoice(r){
 if(!admin||student||local||config.review||!r.can_manual_invoice)return;
 const identity=qaIdentity(),endpoint='admin/card-invoice/'+encodeURIComponent(r.id)+'/';
 const d=studioFormDialog('manualCardInvoiceDialog','manualCardInvoiceHeading');
 if(d.open)return;
 d.replaceChildren();
 const heading=make('h2','','청구서 직접 발송');heading.id='manualCardInvoiceHeading';
 const close=button('닫기','secondary',()=>d.close()),head=make('div','month');
 head.append(heading,close);d.append(head);
 const status=make('p','tiny','주문 정보 확인 중…');status.setAttribute('role','status');
 d.append(status);
 let grant=null,busy=false,closed=false;
 const live=()=>!closed&&d.open&&qaIdentity()===identity;
 const controls=make('div','history-actions');
 const clear=()=>{closed=true;grant=null;d.replaceChildren();};
 d.addEventListener('close',clear,{once:true});
 d.showModal();
 try{
  const preview=await api(endpoint+'inspect',{});
  if(!live())return;
  status.textContent='결제선생의 전체 발송 이력에서 동일 청구서가 없는지 먼저 확인하세요.';
  for(const [label,value] of [['주문번호',receiptDisplayNumber(r)],['수신자',preview.name],['전화번호',preview.phone],['품목',preview.item],['금액',fmt(preview.amount)]]){
   const line=make('div','receipt-line');line.append(make('span','',label),make('b','',String(value)));d.append(line);
  }
  d.append(newTabLink('https://manager.payssam.kr','결제선생 열기'));
  const verify=make('input');verify.type='checkbox';
  const label=make('label','check');label.append(verify,document.createTextNode(' 발송 이력에 동일 청구서가 없고 입력한 수신자·품목·금액이 정확합니다.'));
  const finish=async(action)=>{
   if(!grant||busy||!admin||student||qaIdentity()!==identity)return;
   busy=true;sent.disabled=review.disabled=true;close.disabled=true;
   try{
    await api(endpoint+action,{delivery:grant.delivery,claim:grant.claim,verified:action==='sent'});
    grant=null;d.close();
    centerNotice(action==='sent'?'직접 발송 완료를 기록했어요.':'발송 확인 필요로 기록했어요. 다시 발송하지 마세요.');
    try{await refresh();if(currentStudioView==='extras')await loadExtras()}catch(_){}
   }catch(e){status.textContent=(e.message||'결과 저장 오류.')+' 다시 발송하지 마세요.';sent.disabled=review.disabled=false;}
   finally{busy=false;close.disabled=false;}
  };
  const sent=button('발송 성공 기록','secondary',()=>finish('sent'));
  const review=button('결과 불확실 기록','secondary',()=>finish('review'));
  const authorize=button('발송 잠금','secondary',async()=>{
   if(!verify.checked||busy||grant||!admin||student||qaIdentity()!==identity)return;
   busy=true;authorize.disabled=true;close.disabled=true;verify.disabled=true;
   try{
    grant=await api(endpoint+'grant',{binding:preview.binding,verified:true});
    if(!live()){grant=null;return;}
    controls.replaceChildren(sent,review);
    const deadline=new Date(grant.deadline*1000).toLocaleTimeString('ko-KR',{timeZone:'Asia/Seoul',hour12:false});
    if(Date.now()>=grant.deadline*1000){status.textContent='발송 잠금 시간이 만료되었습니다. 발송하지 말고 확인 필요로 기록하세요.';sent.disabled=true;return;}
    status.textContent='발송 잠금 완료. '+deadline+'(한국시간) 전에 청구서를 한 번만 발송하고 명시적 성공 결과를 기록하세요. 시간이 지나거나 결과가 불확실하면 발송하지 말고 확인 필요로 기록하세요.';
   }catch(e){
    status.textContent=(e.message||'잠금 결과 미확인.')+' 발송하지 마세요. 목록에서 상태를 다시 확인하세요.';
   }finally{busy=false;close.disabled=false;}
  });
  authorize.disabled=true;verify.onchange=()=>{authorize.disabled=!verify.checked||busy||!!grant};
  controls.append(authorize);d.append(label,controls);
 }catch(e){if(d.open)status.textContent=e.message||'주문을 확인할 수 없습니다.';}
}
function renderOrders(el,orders,teacher=false){el.replaceChildren();if(!orders.length){el.textContent='아직 구매한 수강권이 없습니다.';return}orders.slice().sort((a,b)=>Number(b.created)-Number(a.created)).forEach(r=>{
 const left=make('div'),actions=make('div','history-actions'),pill=make('span','pill',orderStatusLabel(r));
 const owner=teacher?(r.student_display_name||r.name||r.email||'Member')+' · ':'';
 const b=make('b',teacher?'':'topup-history-title',owner+orderPasses(r));
 const amount=Number(r.amount)===0?'결제금액 미기록':fmt(r.amount);
 const meta=make('div',teacher?'tiny':'topup-history-price',amount+(teacher?' · '+r.remaining+'/'+r.quantity+' remaining':''));
 const date=make('div','history-date',teacher?orderDate(r.paid_at?{created:r.paid_at}:r):purchaseTimestamp(r));
 if(teacher)left.append(b,meta,date);
 if(!teacher&&pendingCardOrder(r)&&r.invoice_phone_last4)date.append(' · 수신 번호 010-****-'+r.invoice_phone_last4);
 if(teacher&&r.invoice_state){
  const time=r.invoice_sent_at?new Date(r.invoice_sent_at*1000).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',hour12:false}):'';
  const tag=r.invoice_code&&r.invoice_sent_at?'BES-'+r.invoice_code:'';
  left.append(make('div','tiny',[invoiceLabel(r),time,tag].filter(Boolean).join(' · ')));
 }
 if(!teacher){
  const bank=r.payment_method==='bank'&&r.status==='bank_pending';
  const card=activeCardOrder(r);
  if(trialPaymentBlocked(r,studentPassOrders()))pill.textContent='추가 결제 불필요';
  if(bank&&!r.bank_cancel_requested_at)pill.textContent='입금 확인 대기';
  if(bank&&r.bank_cancel_requested_at)pill.textContent='주문 취소 요청 중';
  const showOrder=bank||card;
  if(showOrder&&!student.guest_trial){
   if(bank&&!local&&!r.bank_cancel_requested_at)actions.append(button('주문 취소','link',()=>deletePendingBankOrder(r)));
   if(card&&canCancelCardOrder(r))actions.append(button('주문 취소','link',()=>deleteCardOrder(r)));
  }
  actions.append(...orderReceiptButtons(r));
  appendOrderRequest(r,left,actions,teacher);
  if(showOrder){
   // The order screen carries payment instructions, so the store app leaves it out.
   const open=button('주문 보기','secondary',()=>openReceivedOrder(r));
   open.dataset.webPurchase='';actions.append(open);
  }
  if(declinedOrderRequest(r))
   pill.textContent+=' · '+(r.request_kind==='cancel'?'취소':'환불')+' 요청 거절';
  if(Number(r.amount)===1)pill.textContent+=' · 예약 불가 테스트';
  else if(r.payment_live===0&&r.status==='paid')pill.textContent='테스트 결제 · 증빙 불가';
  if(['paid','demo'].includes(r.status))appendCashReceipt(r,left,actions,false);
  el.append(purchaseRow(b,meta,date,pill,actions,r.status));
  return;
 }
 if(Number(r.amount)===1)left.append(make('div','tiny','1원 테스트 수강권 · 실제 예약 불가'));
 if(r.status==='refunded')left.append(make('div','tiny','환불 금액 · '+fmt(r.refunded_amount||0)));
 left.append(make('div','tiny','주문번호 · '+receiptDisplayNumber(r)));
 if(['paid','demo'].includes(r.status))left.append(make('div','tiny',(expiryMillis(r)<Date.now()?'만료 · ':r.validity_weeks&&r.validity_start_at*1000>Date.now()?'예상 만료 · ':'유효기간 · ')+expiryLabel(r)));
 actions.append(pill);
 if(r.payment_method==='card')left.append(make('div','tiny','카드결제 · 결제선생'));
 if(admin&&!student&&!local&&!config.review){
  if(pendingCardOrder(r)&&r.invoice_payment_state==='review')
   left.append(make('p','order-request-note','납부 확인 필요 · 결제선생에서 청구서와 결제 내역을 대조해 주세요.'));
  if(r.can_manual_invoice)actions.append(button('직접 발송','secondary',()=>openManualCardInvoice(r)));
  else if(r.invoice_state==='failed')left.append(make('div','tiny','직접 발송 불가 · '+manualInvoiceBlockLabel(r)));
 }
 appendOrderRequest(r,left,actions,teacher);
 if(r.status==='bank_pending'&&r.bank_cancel_requested_at)left.append(make('div','tiny','회원이 주문 취소를 요청했습니다. 입금 내역 확인 후 주문 취소를 처리해 주세요.'));
 appendCashReceipt(r,left,actions,teacher);
 if(r.payment_method==='bank')left.append(make('div','tiny','계좌이체 · 입금자 '+(r.bank_depositor||'')));
 if(teacher&&admin&&!student){if(['paid','demo'].includes(r.status)&&Number(r.amount)!==1)actions.append(button('유효기간 변경','secondary',()=>openPassExpiry(r)));if(r.status==='paid'&&r.payment_method==='bank'&&Number(r.amount)>0&&Number(r.payment_live)===1&&(!r.cash_receipt||r.cash_receipt.status==='skipped'))actions.append(button('현금영수증 수동 발행','secondary',()=>openAdminCashReceipt(r)));if(['paid','demo'].includes(r.status)&&r.amount>0)actions.append(button('환불 처리 시작','secondary',()=>openPassRefund(r,'hold')));if(['paid','demo'].includes(r.status)&&r.amount===0&&r.remaining>0)actions.append(button('미사용 수강권 회수','secondary',()=>openPassRefund(r,'revoke')));if(r.status==='refund_pending')actions.append(button('환불 완료 기록','secondary',()=>openPassRefund(r,'complete')),button('보류 해제','secondary',()=>openPassRefund(r,'release')))}
 const row=make('div','admin-row');
 row.append(left,actions);
 el.append(row);
})}
async function openBankIssueOrder(id){
 if(!admin||student||local||config.review||currentStudioView!=='accountingPage')throw Error('관리자 로그인 후 이용해 주세요.');
 const identity=qaIdentity(),data=await api('admin/passes');
 if(identity!=='teacher'||qaIdentity()!==identity)return;
 const order=(data.orders||[]).find(o=>o.id===id&&o.payment_method==='bank');
 if(!order)throw Error('해당 주문을 찾을 수 없습니다.');
 const d=studioFormDialog('bankIssueDialog','bankIssueHeading');d.replaceChildren();
 const heading=make('h2','','입금 상태');heading.id='bankIssueHeading';
 const header=make('div','month');header.append(heading,button('닫기','secondary',()=>d.close()));d.append(header);
 for(const [label,value] of [['회원',order.student_display_name||order.name||'회원'],['수강권',orderPasses(order)],['입금자명',order.bank_depositor||'—'],['주문 금액',fmt(order.amount)],['주문 상태',({bank_pending:'입금 확인 중',paid:'지급 완료',bank_rejected:'입금 신청 취소',refunded:'환불 완료',refund_pending:'환불 처리 중'})[order.status]||order.status]]){
   const row=make('div','receipt-line');row.append(make('span','',label),make('b','',value));d.append(row);
 }
 if(order.status==='bank_pending')d.append(make('p','tiny','자동 입금 확인 대기 중입니다.'),button('주문 취소','secondary',()=>handleBankTransfer(order,'reject')));
 if(!d.open)d.showModal();
}
async function handleBankTransfer(r,action){
 if(!admin||student||local||config.review||currentStudioView!=='accountingPage')return;
 if(action!=='reject'||!confirm('실제 입금이 없거나 반환 완료된 신청만 취소하세요. 계속할까요?'))return;
 try{await api('admin/bank-transfer',{id:r.id,action,amount:0,reference:'',verified:true});if($('#bankIssueDialog')?.open)$('#bankIssueDialog').close();await loadAccounting()}catch(e){studioProblem(e.message)}
}

function passExpiryDate(r){const ms=expiryMillis(r);return Number.isFinite(ms)?seoulDayKey(ms):''}
function hasReservedPassLesson(rows,order,expiresAt=-Infinity){
 const cutoff=Math.max(Date.now(),expiresAt);
 return rows.some(row=>row.student_id===order.student_id&&isScheduledLesson(row)
  &&seoulLessonMillis(row.date,row.end)>cutoff
  &&(row.pass_allocations||[[row.pass_order,1]]).some(allocation=>allocation[0]===order.id));
}
function openPassExpiry(r){
 if(!admin||student||config.review||!['paid','demo'].includes(r.status)||Number(r.amount)===1)return;
 const dialog=studioFormDialog('passExpiryDialog','passExpiryHeading');
 dialog.replaceChildren();
 const heading=make('h2','','수강권 유효기간 변경');heading.id='passExpiryHeading';
 const f=make('form'),label=make('label','','새 만료일 (한국 시간)'),input=make('input');input.type='date';input.name='expires_on';input.required=true;input.value=passExpiryDate(r);label.append(input);
 const info=make('p','tiny','기존 유효기간: '+expiryLabel(r)+' · 선택한 날짜 23:59:59까지 유효합니다. 이미 예약된 수업에 영향을 주는 단축은 제한됩니다.');
 const status=make('p','message');status.setAttribute('role','status');
 const actions=make('div','board-actions'),save=submitButton('저장');actions.append(save,button('취소','secondary',()=>dialog.close()));
 let needsTeacherAuth=false,saving=false,pendingDate='';
 const recovery=make('form','hidden');recovery.hidden=true;
 const passwordLabel=make('label','','관리자 비밀번호'),password=make('input');password.type='password';password.autocomplete='current-password';password.required=true;password.maxLength=256;passwordLabel.append(password);
 const reauth=submitButton('다시 로그인', 'secondary');
 const recoveryStatus=make('p','message');recoveryStatus.setAttribute('role','status');
 recovery.append(make('p','tiny','관리자 세션을 다시 확인하면 입력한 만료일을 그대로 저장할 수 있어요. 다른 계정으로 로그인되어 있다면 관리자 계정으로 전환됩니다.'),passwordLabel,reauth,recoveryStatus);
 function showRecovery(show){needsTeacherAuth=show;recovery.hidden=!show;recovery.classList.toggle('hidden',!show);save.disabled=show||saving;input.disabled=show||saving;password.value='';recoveryStatus.textContent=''}
 recovery.onsubmit=async e=>{e.preventDefault();if(!needsTeacherAuth||reauth.disabled||!password.value||local||config.review)return;reauth.disabled=true;recoveryStatus.textContent='로그인 확인 중…';const entered=password.value;password.value='';try{
   const result=await api('admin/login',{password:entered,switch_student:true});if(result.ok!==true)throw Error('관리자 로그인 응답을 확인하지 못했습니다.');
   const me=await api('student/me');if(me.teacher!==true||me.student)throw Error('관리자 세션을 확인하지 못했습니다. 브라우저 쿠키 설정을 확인해 주세요.');
   window.blissfulAnalytics?.excludeTeacher();
   if(recovery.isConnected&&dialog.open){showRecovery(false);await saveExpiry(pendingDate,true);}
 }catch(err){if(recovery.isConnected&&dialog.open)recoveryStatus.textContent=err.message||'관리자 로그인을 확인하지 못했습니다.'}finally{password.value='';reauth.disabled=false}};
 f.append(info,label,actions,status);dialog.append(heading,make('p','sub',(r.student_display_name||r.name||'회원')+' · '+r.duration+'분 × '+r.quantity+'회 · 잔여 '+r.remaining+'회'),f,recovery);
 f.onsubmit=e=>{e.preventDefault();if(!admin||student||config.review||needsTeacherAuth||saving||!input.value)return;pendingDate=input.value;return saveExpiry(pendingDate,false);};
 async function saveExpiry(target,retried){
   if(saving||!target||!dialog.open||!f.isConnected||!admin||student||config.review)return;
   saving=true;save.disabled=true;input.disabled=true;status.textContent='';try{
   let updated;
   if(local){const rows=allOrders(),order=rows.find(o=>o.id===r.id);if(!order||!['paid','demo'].includes(order.status)||Number(order.amount)===1)throw Error('수강권 상태를 확인해 주세요.');const end=new Date(target+'T23:59:59+09:00').getTime();if(!Number.isFinite(end)||end<Number(order.paid_at||order.created)*1000)throw Error('결제일 이전으로 변경할 수 없습니다.');if(hasReservedPassLesson(load(),order,end))throw Error('이미 예약된 수업보다 이전으로 변경할 수 없습니다.');order.expires_at=end/1000;order.validity_weeks=null;saveOrders(rows);updated={expires_at:order.expires_at};}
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
function localPassRefund(x){const rows=allOrders(),r=rows.find(o=>o.id===x.id);if(!r)throw Error('수강권을 찾을 수 없습니다.');if(['hold','revoke'].includes(x.action)){if(!['paid','demo'].includes(r.status))throw Error('처리할 수 없는 상태입니다.');if(hasReservedPassLesson(load(),r))throw Error('연결된 예정·진행 중 예약을 먼저 정리해 주세요.');if(x.action==='hold'&&r.amount>0){r.refund_prior=r.status;r.status='refund_pending'}else if(x.action==='revoke'&&r.amount===0&&r.remaining>0){r.status='revoked';r.remaining=0}else throw Error('수강권 유형을 확인해 주세요.')}else{if(r.status!=='refund_pending'||!x.verified)throw Error('환불 확인이 필요합니다.');if(x.action==='complete'){if(!Number.isInteger(x.amount)||x.amount<=0||x.amount>r.amount||!x.reference)throw Error('환불 금액 및 참조번호를 확인하세요.');r.status='refunded';r.refunded_amount=x.amount;r.remaining=0}else r.status=r.refund_prior||'demo'}saveOrders(rows)}
$('#passRefundClose').onclick=()=>$('#passRefundDialog').close();$('#passRefundForm').onsubmit=async e=>{e.preventDefault();if(!admin||student||!refundTarget)return;const f=e.target,b=$('#passRefundSubmit');const x={id:refundTarget.id,action:refundAction,reason:f.elements.reason.value.trim(),amount:Number(f.elements.amount.value),reference:f.elements.reference.value.trim(),verified:f.elements.verified.checked};b.disabled=true;try{if(local)localPassRefund(x);else await api('admin/pass-refund',x);$('#passRefundDialog').close();await refresh()}catch(err){$('#passRefundStatus').textContent=err.message}finally{b.disabled=false}};
$('#cashReceiptType').onchange=()=>{const choice=$('#cashReceiptType'),kind=choice.value;$('#cashReceiptSelection').textContent=choice.selectedOptions[0]?.textContent||'신청하지 않음';$('#cashReceiptNumberLabel').classList.toggle('hidden',kind==='none');$('#cashReceiptNumberText').textContent=kind==='corporate'?'사업자등록번호':'휴대폰 번호 또는 현금영수증 카드 번호';$('#cashReceiptNumber').value='';};
function resetCashReceiptChoice(){$('#cashReceiptType').value='none';$('#cashReceiptType').onchange();$('#cashReceiptFields').open=false;}
// Same rule as regular_weeks on the server: 6, 10 or 14 weeks.
function regularPassWeeks(q){return 2+4*Math.ceil(q/4)}
function bundleValidityText(item){
 if(isTrialItem(item))return '결제 완료일부터 '+bundleExpiryWeeks[1]+'주';
 const weeks=[...new Set(itemParts(item).map(i=>regularPassWeeks(i.q)))].sort((a,b)=>a-b);
 return '첫 수업부터 '+weeks.join('·')+'주 · 결제 7일 후 자동 시작';
}
// Every length is chosen on one screen and paid together. A trial is bought on its own.
let passCounts={},trialChosen=false,trialOffered=false;
function singlePassLimit(n){return Math.max(...Object.keys(singlePrices[n]).map(Number))}
function chooseTrial(){trialChosen=true;passCounts={}}
function choosePassCount(n,count){trialChosen=false;passCounts[n]=Math.min(singlePassLimit(n),Math.max(0,count));renderPassRows()}
function passSelection(){
 if(trialChosen)return {n:50,q:1};
 const items=Object.keys(singlePrices).map(Number).filter(n=>passCounts[n]>0).map(n=>({n,q:passCounts[n]}));
 return items.length>1?{items}:items.length?{...items[0],single:true}:null;
}
function showPassSelection(item){
 passCounts={};trialChosen=false;
 if(!item||item.bankTest)return;
 if(isTrialItem(item))trialChosen=trialOffered;
 else for(const part of itemParts(item))passCounts[part.n]=part.q;
}
function renderPassRows(){
 const host=$('#passRows'),item=passSelection(),focused=host.contains(document.activeElement)?document.activeElement.dataset.passAction:'';
 host.replaceChildren();
 if(!student?.guest_trial)for(const n of Object.keys(singlePrices).map(Number))host.append(passRow(n));
 if(trialOffered)host.append(trialRow());
 $('#bundleTotal').textContent=fmt(item?itemPrice(item):0);
 $('#bundleValidity').textContent=item?'부가세 포함 · '+bundleValidityText(item):'횟수를 골라 주세요.';
 $('#buyBundle').disabled=bundleBusy||!item;
 const target=focused&&host.querySelector('[data-pass-action="'+focused+'"]');
 if(target)(target.disabled?target.parentElement.querySelector('button:not(:disabled)'):target)?.focus({preventScroll:true});
 syncMemberPhone();
}
function passRow(n){
 const q=passCounts[n]||0,price=singlePrices[n],row=make('div','pass-row'+(q?' active':''));
 row.dataset.duration=String(n);row.setAttribute('role','group');row.setAttribute('aria-label',n+'분 수강권');
 const action=(text,key,count,label,disabled)=>{const b=button(text,'secondary',()=>choosePassCount(n,count));b.dataset.passAction=n+key;b.disabled=!!disabled;if(label)b.setAttribute('aria-label',label);return b};
 const head=make('div','pass-row-head'),count=make('div','pass-row-count'),value=make('output','',q+'회');value.setAttribute('aria-live','polite');
 head.append(make('strong','',n+'분'),q?make('span','pass-row-price',fmt(price[q])):make('span','tiny','1회 '+fmt(price[1])));
 count.append(action('−','less',q-1,n+'분 1회 줄이기',!q),value,action('+','more',q+1,n+'분 1회 늘리기',q>=singlePassLimit(n)));
 const quick=make('div','pass-row-quick');
 for(const size of [4,8]){const b=action('','size'+size,q===size?0:size);b.append(make('span','',size+'회권'),make('b','',fmt(price[size])));b.setAttribute('aria-pressed',String(q===size));quick.append(b)}
 row.append(head,count,quick);
 if(q){
  const rates=make('p','tiny pass-row-rates');
  for(const text of ['유효기간 '+regularPassWeeks(q)+'주',q<4?'1회당 '+fmt(price[1]):'1회 추가 '+fmt(price[5]-price[4])])rates.append(make('span','',text));
  row.append(rates);
 }
 return row;
}
function trialRow(){
 const row=button('','pass-row pass-row-trial'+(trialChosen?' active':''),()=>{if(trialChosen&&!student?.guest_trial)trialChosen=false;else chooseTrial();renderPassRows()});
 row.dataset.duration='trial';row.dataset.passAction='trial';row.setAttribute('aria-pressed',String(trialChosen));
 row.append(make('strong','','체험 수업 · 50분'),make('span','pass-row-price',fmt(trialPrice)),make('span','tiny','휴대폰 번호당 1회 · 유효기간 '+bundleExpiryWeeks[1]+'주'));
 return row;
}
let cartItem=null, activeWindow=null, requesting=false;
// Members start with learning. Trial guests and payment reviewers start with booking.
function studentHomeView(){return student?.guest_trial||config.review?'student':'myLessons'}
function openLearningOverview(){return view('myLessons',false,{learningTab:'journey'})}
const studioRoutes={account:'home',student:'booking',myLessons:'my-lessons',studentJournalPage:'my-journal',profile:'profile',passes:'passes',checkout:'order',orderReceived:'order-received',studentMaterialsPage:'materials',studentNotePage:'lesson-note',studentHomeworkPage:'homework',loginPage:'login',signupPage:'signup',teacher:'admin',dailyBeatitudes:'daily-beatitudes',sevenBeatitudes:'seven-days-beatitudes',neighborsPage:'neighbors',favbreadPage:'following',sharedNotesPage:'shared-notes',about:'about',reviews:'reviews',guestTrialPage:'trial',teacherNotesPage:'teacher-lesson-notes',teacherLibraryPage:'teacher-lesson-materials',adminAllNotesPage:'teacher-note',adminMaterialsPage:'teacher-material',teacherProfile:'teacher-profile',teacherMessagesPage:'teacher-messages',accountingPage:'accounting',teacherReaderPage:'reader',shadowPracticePage:'shadow-practice',extras:'students'};
const studentPrivateViews=new Set(['student','myLessons','profile','passes','checkout','orderReceived','studentMaterialsPage','studentNotePage','studentHomeworkPage','studentJournalPage','neighborsPage','favbreadPage']);
const viewForRoute=route=>route==='cart'?'checkout':route==='board'||route==='favbread'?'sevenBeatitudes':Object.keys(studioRoutes).find(id=>studioRoutes[id]===route)||(route==='content-studio'?'dailyBeatitudes':null);
let sessionReady=local||!!publicPage,sessionCheckBusy=false,pendingStudentView=null;
function sessionStorageKey(name){return 'blissful.'+name+'.v1.'+(location.pathname.startsWith('/review')?'review':'studio')}
function sessionWasSigned(){try{return sessionStorage.getItem(sessionStorageKey('signed'))==='1'}catch{return false}}
function markSessionSigned(signed){if(window.studioMockExam)return;try{if(signed)sessionStorage.setItem(sessionStorageKey('signed'),'1');else sessionStorage.removeItem(sessionStorageKey('signed'))}catch{}}
function sessionStatus(message,retry=false){let el=document.getElementById('studioSessionStatus');if(!el){el=make('div','notice');el.id='studioSessionStatus';el.setAttribute('role','status');$('main.wrap').prepend(el)}el.replaceChildren();el.hidden=!message;if(message){el.append(document.createTextNode(message));if(retry)el.append(button('다시 연결','secondary',()=>location.reload()))}}
// A visitor chose to sign up from a mock exam result. The server moves the exam; this only opens it once.
function takeClaimedMockResult(){
 if(window.studioMockExam)return false;
 let started=0;
 try{started=Number(localStorage.getItem('studio-mock-claim'));localStorage.removeItem('studio-mock-claim')}catch{}
 return window.studioOpenMockResult=started>Date.now()-7200000;
}
function clearStoredCart(){try{sessionStorage.removeItem(sessionStorageKey('cart'));sessionStorage.removeItem('blissful-policy-return')}catch{}}
function saveStoredCart(){if(!student||!cartItem){clearStoredCart();return}try{sessionStorage.setItem(sessionStorageKey('cart'),JSON.stringify({owner:student.id,n:cartItem.n,q:cartItem.q,items:cartItem.items,bankTest:!!cartItem.bankTest,single:!!cartItem.single,at:Date.now()}))}catch{}}
function trialNeedsPhone(){
 return !!student&&!student.guest_trial&&!student.phone_verified&&!config.review;
}
// Only a trial pass asks for the phone, so regular buyers never see the form.
function syncMemberPhone(){
 const needed=trialChosen&&trialNeedsPhone();
 $('#memberPhoneTools').classList.toggle('hidden',!needed);
 if(needed&&!$('#memberPhone').value)$('#memberPhone').value=smsPhoneKey(student.phone);
}
function passNeedsPhone(item){
 return isTrialItem(item)&&trialNeedsPhone();
}
function validCheckoutSelection(item){
 if(item?.items)return !!(student&&!student.guest_trial&&item.bankTest!==true&&Array.isArray(item.items)&&item.items.length>1&&
  new Set(item.items.map(i=>i.n)).size===item.items.length&&item.items.every(i=>singlePrices[i.n]?.[i.q]));
 if(item?.single)return !!(student&&!student.guest_trial&&item.bankTest!==true&&singlePrices[item.n]?.[item.q]);
 return !!(student&&item&&[25,50,100].includes(item.n)&&([4,8].includes(item.q)||(item.n===50&&item.q===1))&&
  (item.bankTest!==true||(item.q===4&&student.bank_test_allowed&&!student.guest_trial))&&
  (!student.guest_trial||(item.n===50&&item.q===1))&&
  (item.q!==1||!trialNeedsPhone()));
}
function defaultCheckoutPaymentMethod(){return cartItem?.bankTest?'bank':cardRequestEnabled()?'card':bankEnabled()?'bank':'toss';}
function restoreCheckoutSelection(item){
 if(!validCheckoutSelection(item)||passNeedsPhone(item))return false;
 cartItem=item.items?{items:item.items.map(i=>({n:i.n,q:i.q}))}:{n:item.n,q:item.q};
 if(item.bankTest===true)cartItem.bankTest=true;
 if(item.single===true)cartItem.single=true;
 $('#paymentChoice').value=defaultCheckoutPaymentMethod();
 $('#purchaseAccept').checked=false;$('#bankDepositor').value=student.name||'';return true;
}
function restoreStoredCart(){cartItem=null;try{const x=JSON.parse(sessionStorage.getItem(sessionStorageKey('cart'))||'null');if(!student||!x||x.owner!==student.id||!Number.isFinite(x.at)||Date.now()-x.at>86400000||x.at>Date.now()||!restoreCheckoutSelection(x)){clearStoredCart();return false}return true}catch{clearStoredCart();return false}}

async function checkStudentSession(){if(window.studioMockExam||local||publicPage||!student||sessionCheckBusy)return;const owner=student.id;sessionCheckBusy=true;try{const me=await api('student/me');if(student?.id!==owner)return;if(!me||!Object.hasOwn(me,'student'))throw Error('Invalid session response');if(me.student?.id===owner){sessionStatus('');return;}const u=new URL(location.href);u.search='';u.hash='';u.searchParams.set('page','login');if(studentPrivateViews.has(currentStudioView))u.searchParams.set('returnPage',studioRoutes[currentStudioView]);u.searchParams.set('expired','1');location.replace(u.href)}catch{sessionStatus('서버 연결이 일시적으로 원활하지 않습니다. 로그아웃된 것은 아닙니다. 다시 연결해 주세요.',true)}finally{sessionCheckBusy=false}}

let receivedBankOrder=null;
function openReceivedOrder(order){
 rememberBankOrder(order,orderItem(order));
 view('orderReceived');
}
function rememberBankOrder(r,item){
 receivedBankOrder={owner:student.id,id:r.id,duration:item.n,quantity:item.q,...(item.items?{items:item.items.map(i=>({duration:i.n,quantity:i.q,amount:singlePrices[i.n][i.q]}))}:{}),amount:r.amount,status:r.status,created:r.created||Date.now()/1000,payment_method:r.payment_method||'bank',invoice_auto:r.invoice_auto,watch_payment:r.watch_payment,invoice_phone_last4:r.invoice_phone_last4,can_cancel_card:r.can_cancel_card,can_request_card_cancel:r.can_request_card_cancel,request_state:r.request_state,request_kind:r.request_kind,bank_auto:r.bank_auto,bank_depositor:r.bank_depositor,bank_cancel_requested_at:r.bank_cancel_requested_at};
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
 const owner=student.id;const d=studioFormDialog('editBankDepositorDialog','editBankDepositorHeading');
 if(d.open)return;d.replaceChildren();
 const heading=make('h2','','입금자명 수정');heading.id='editBankDepositorHeading';
 const f=make('form'),label=make('label','',globalThis.studioSampleSession?'샘플 입금자명':'실제 통장에 표시되는 입금자명'),input=make('input'),status=make('p','message');input.value=order.bank_depositor||'';input.maxLength=60;input.required=true;input.autocomplete='off';label.append(input);status.setAttribute('role','status');
 const actions=make('div','board-actions'),save=submitButton('저장');
 actions.append(save,button('취소','secondary',()=>d.close()));f.append(label,make('p','tiny',globalThis.studioSampleSession?'연습용 이름을 입력해 주세요.':'이미 입금했다면 실제 입금 내역의 이름을 입력해 주세요. 다시 송금하지 않아도 됩니다.'),actions,status);d.append(heading,f);
 f.onsubmit=async e=>{e.preventDefault();if(student?.id!==owner||admin)return;save.disabled=true;status.textContent='';try{const result=await api('student/bank-order/depositor',{id:order.id,depositor:input.value.trim()});if(student?.id!==owner||admin){d.close();return;}if(receivedBankOrder?.id===order.id)receivedBankOrder.bank_depositor=result.depositor;const cached=studentOrderById(order.id);if(cached)cached.bank_depositor=result.depositor;d.close();if(currentStudioView==='orderReceived')renderBankOrderReceived();try{await loadPasses()}catch(_){}}catch(e){status.textContent=e.message||'수정하지 못했습니다.'}finally{save.disabled=false}};
 d.showModal();
}
let bankCancelBusy=false;
async function deletePendingBankOrder(order){
 const owner=student?.id;
 if(!owner||admin||local||bundleBusy||bankCancelBusy||order.status!=='bank_pending')return;
 if(!confirm(globalThis.studioSampleSession?'샘플 계좌이체 주문을 취소할까요?':studioSupport.contact('계좌이체 주문을 취소할까요? 이미 입금했다면')))return;
 bankCancelBusy=true;
 try{
  await api('student/bank-order/delete',{id:order.id});
  if(student?.id!==owner||admin)return;
  const cached=studentOrderById(order.id);
  if(cached)cached.status='bank_rejected';
  if(receivedBankOrder?.owner===owner&&receivedBankOrder.id===order.id)receivedBankOrder.status='bank_rejected';
  setStudioNotice($('#checkoutError'));
  await loadPasses();
 }catch(e){studioProblem(e.message||'주문 취소 상태를 확인해 주세요.');if(student?.id===owner&&!admin)try{await loadPasses()}catch(_){}}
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
 if(!confirm(studioSupport.contact('아직 입금하지 않은 주문만 취소할 수 있습니다. 입금하지 않으셨다면 주문 취소를 요청해 주세요. 이미 입금하셨다면')))return;
 bankCancelBusy=true;
 try{await api('student/bank-order/cancel-request',{id:order.id,not_transferred:true});if(student?.id===owner&&!admin)await loadPasses();}
 catch(e){studioProblem(e.message||'취소 요청을 처리하지 못했습니다. 충전 내역을 확인해 주세요.');if(student?.id===owner&&!admin)try{await loadPasses()}catch(_){}}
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
function canCancelCardOrder(order){
 return activeCardOrder(order)&&order.can_cancel_card===true;
}
function appendOrderNavigation(card,{paid=false,reorder=null}={}){
 const actions=make('div','order-navigation');
 if(reorder)actions.append(reorder);
 actions.append(button('구매 내역 확인',paid||reorder?'secondary':'primary',()=>view('purchaseHistory')),
                button('홈으로 돌아가기','secondary',()=>view('account')));
 card.append(actions);
 return actions;
}
function appendPaymentNavigation(card,order){
 const paid=order?.status==='paid';
 const actions=appendOrderNavigation(card,{paid});
 if(paid)actions.prepend(...orderReceiptButtons(order));
 if(paid&&Number(order.amount)!==1)actions.prepend(button('수업 예약하기','primary',()=>view('student')));
}
function renderCardOrderReceived(section,card,order){
 const pending=pendingCardOrder(order);
 section.dataset.bankOrderLate='false';
 const cancelRequested=pendingOrderRequest(order)==='cancel';
 const blocked=trialPaymentBlocked(order,studentPassOrders());
 const title=cancelRequested?'취소 요청이 접수됐어요':blocked?'체험 수업 주문 내역':pending?'주문이 접수됐어요':order.status==='card_cancelled'?'주문이 취소됐어요':order.status==='paid'?'결제가 완료됐어요':'카드결제 주문 내역';
 card.append(make('h1','',title),make('p','sub',orderSummaryText(order)));
 if(blocked){
  card.append(make('p','sub','이 주문은 추가로 결제하지 마세요. 구매 내역에서 다른 주문을 확인해 주세요.'));
 }else if(pending&&globalThis.studioSampleSession){
  showSamplePayment(card,order);
 }else if(pending&&!cancelRequested){
  const guide=make('aside','bank-card-payment-guide');
  const instructions=make('p','card-instructions');
  if(!order.invoice_auto){
   const help=make('p');help.append(manualContactLink(),' 또는 문자(010-7309-9010)로 주문하신 수강권을 알려 주세요.');guide.append(help);
  }else{
   guide.append(make('p','','청구서가 곧 도착할 거예요.'));
  }
  showCardInstructions(instructions);
  guide.append(instructions);
  if(order.invoice_phone_last4)guide.append(make('p','invoice-destination','수신 번호 · 010-****-'+order.invoice_phone_last4));
  if(order.invoice_auto)guide.append(studioSupport.invoiceHelp());
  card.append(guide);
 }
 if(order.status==='paid')appendPaymentNavigation(card,order);
 else appendOrderNavigation(card,{reorder:cardReorderButton(order,'primary')});
 section.append(card);
}
async function deleteCardOrder(order){
 if(!student||admin||local||!canCancelCardOrder(order)||!confirm('카드결제 주문을 취소할까요?'))return;
 const owner=student.id;
 try{
  await api('student/card-order/delete',{id:order.id});
  if(student?.id!==owner)return;
  if(receivedBankOrder?.id===order.id)receivedBankOrder.status='card_cancelled';
 }catch(e){if(student?.id===owner)studioProblem(e.message);}
 if(student?.id===owner)try{await loadPasses()}catch(e){studioProblem(e.message)}
}
function renderBankOrderReceived(){
 const section=ensureBankOrderReceived();section.replaceChildren();
 queueMicrotask(()=>{if(section.childElementCount)section.append(studioSupport.receivedPaymentQuestion())});
 const order=receivedOrderById(receivedBankReference()?.id);
 const card=make('div','card bank-received-card');
 if(order?.payment_method==='card'){renderCardOrderReceived(section,card,order);return;}
 const pending=order?.status==='bank_pending',paid=order?.status==='paid',late=bankOrderLate(order);
 section.dataset.bankOrderLate=String(late);
 const cancelRequested=pending&&!!order.bank_cancel_requested_at;
 if(pending&&globalThis.studioSampleSession){
  card.append(make('h1','',cancelRequested?'주문 취소 요청이 접수되었습니다.':'입금 안내'),make('p','sub',orderSummaryText(order)));
  showSamplePayment(card,order);appendOrderNavigation(card);section.append(card);return;
 }
 if(pending&&Number(order.bank_auto)===1&&!late&&bankAutoEnabled()){const live=make('div','bank-received-live bank-received-top-growth');live.append(makeBankGrowthIndicator());card.append(live);}
 else if(paid){const check=make('div','bank-received-check','✓');check.setAttribute('aria-hidden','true');card.append(check);}
 if(order&&Number(order.amount)===1)card.append(make('p','tiny','실제 1원 입금 테스트 · 실제 수업 예약에는 사용할 수 없습니다.'));card.append(make('h1','',pending?(cancelRequested?'주문 취소 요청이 접수되었습니다.':Number(order.bank_auto)===1?'입금 안내':'입금 확인 요청이 접수되었습니다.'):paid?'수강권 지급이 완료되었습니다.':order?'주문 상태를 확인해 주세요.':'충전 내역에서 주문 상태를 확인해 주세요.'));

 if(cancelRequested){card.append(make('p','sub',studioSupport.contact('취소 요청을 확인하고 있습니다. 추가 입금하지 마세요. 이미 입금하셨다면')));}else if(late){card.append(make('p','sub',studioSupport.contact('입금 가능 시간이 지났습니다. 추가 입금하지 마시고')+' 이미 입금하셨다면 확인 후 안내해 드립니다.'));}else if(pending&&Number(order.bank_auto)===1&&!bankAutoEnabled()){card.append(make('p','sub','현재 자동 입금 확인이 지연되고 있습니다. 추가 입금하지 마시고 잠시 후 확인해 주세요.'));}else if(pending&&Number(order.bank_auto)===1){card.append(make('p','sub',studioSupport.contact('아래 계좌로 주문 금액을 입금해 주세요. 입금 확인은 일반적으로 5~10분 이내에 완료됩니다. 입금이 확인되면 수강권이 자동 지급됩니다. 입금이 지연되거나 확인되지 않으면')));const details=make('div','bank-received-details');if(config.bankAccount){for(const [label,value] of [['은행',config.bankAccount.bank],['계좌번호',config.bankAccount.account],['예금주',config.bankAccount.holder],['입금 금액',fmt(order.amount)]]){const line=make('div','receipt-line bank-received-row'+(label==='입금 금액'?' bank-received-amount':''));line.append(make('span','',label),make('b','',value));details.append(line)}const copies=make('div','bank-received-copy'),copyStatus=make('span','tiny');
  copyStatus.setAttribute('role','status');
  const account=config.bankAccount.account;
  copies.append(button('계좌번호 복사','secondary',()=>copyBankValue(account,copyStatus)),
                button('금액 복사','secondary',()=>copyBankValue(order.amount,copyStatus)));
  details.append(copies,copyStatus);
 }card.append(details);}
 else if(pending){card.append(make('p','sub',studioSupport.contact('기존 주문입니다. 추가 입금하지 마시고')),make('p','sub',student.guest_trial?'수강권 지급 여부는 충전 내역에서 확인해 주세요.':'이메일 알림을 설정하신 경우 수강권 지급 완료 시 이메일로 안내해 드립니다.'),make('p','tiny','중복 입금하지 마세요.'));}

 if(pending&&!cancelRequested&&Number(order.bank_auto)===1&&!late&&!local&&!student.guest_trial){const editRow=make('div','receipt-line bank-depositor-edit');editRow.append(make('span','','입금자명'),make('b','',order.bank_depositor||'—'),button('입금자명 수정','secondary bank-depositor-action',()=>editBankDepositor(order)));(card.querySelector('.bank-received-details')||card).append(editRow);}
 if(pending&&!cancelRequested&&Number(order.bank_auto)===1&&!late&&bankAutoEnabled()){card.append(make('p','tiny bank-received-note','주문 접수 후 24시간 이내에 지정된 입금자명과 금액으로 입금해 주세요. 중복 입금하지 마세요.'));}
 if(pending&&!cancelRequested&&studentPassOrders().some(prior=>prior.id!==order.id&&prior.status==='bank_rejected'&&Number(prior.amount)===Number(order.amount)&&Number(prior.created)<Number(order.created)&&Number(prior.created)+86400>Number(order.created)))card.append(make('p','tiny bank-received-note',studioSupport.contact('같은 금액의 취소 주문이 있어 입금 자동 확인이 지연될 수 있습니다. 이미 입금하셨다면 다시 입금하지 마시고')));
 if(pending&&Number(order.bank_auto)===1){card.append(make('p','tiny bank-received-auto-note','입금이 확인되면 이 화면이 자동으로 갱신됩니다. 새로고침하지 않으셔도 됩니다.'));}
 if(order){const summary=make('div','bank-received-summary');for(const [label,value] of [['주문 수강권',Number(order.amount)===1?'1원 테스트 수강권 ('+order.duration+'분 × '+order.quantity+'회)':orderPasses(order)],['결제 금액',fmt(order.amount)],['주문 상태',pending?(cancelRequested?'주문 취소 요청 중':'입금 확인 중'):paid?'결제 완료':order.status==='bank_rejected'?'입금 신청 취소':'충전 내역 확인']]){const line=make('div','receipt-line bank-received-row');line.append(make('span','',label),make('b','',value));summary.append(line);}card.append(summary);}
 appendPaymentNavigation(card,order);
 section.append(card);
}
let bankOrderPollBusy=false;
let bankOrderPollFailures=0,bankOrderPollRetryAt=0;
function activeBankStatusOrder(){
 if(currentStudioView!=='orderReceived'||student?.guest_trial)return null;
 const ref=receivedBankReference();
 if(!ref?.id||ref.payment_method==='card'||ref.id.startsWith('card_'))return null;
 const order=receivedOrderById(ref.id);
 return !order||order.status==='bank_pending'?ref:null;
}
async function pollBankOrderPayment(){
 if(bankOrderPollBusy||studentPaymentWatchBusy||local||!student||admin||document.hidden||Date.now()<bankOrderPollRetryAt)return;
 const ref=activeBankStatusOrder();
 if(!ref)return;
 const owner=student.id,order=receivedOrderById(ref.id);
 const valid=()=>student?.id===owner&&!admin&&currentStudioView==='orderReceived'&&receivedBankReference()?.id===ref.id;
 bankOrderPollBusy=true;
 try{
  const result=await api('student/bank-order/status?id='+encodeURIComponent(ref.id));
  if(!valid()||result.order?.id!==ref.id)return;
  bankOrderPollFailures=0;bankOrderPollRetryAt=0;
  const latest=result.order,late=bankOrderLate(latest);
  const keys=['status','bank_auto','bank_depositor','created','amount','duration','quantity','bank_cancel_requested_at'];
  if(!order||keys.some(k=>order[k]!==latest[k])||$('#orderReceived')?.dataset.bankOrderLate!==String(late))await loadPasses(true);
 }catch(_){bankOrderPollFailures++;bankOrderPollRetryAt=Date.now()+Math.min(30000,2000*Math.pow(2,Math.min(4,bankOrderPollFailures)));}
 finally{bankOrderPollBusy=false}
}
function pendingStudentPayment(order){
 return (order.status==='card_pending'&&order.watch_payment===true&&
    (pendingOrderRequest(order)==='cancel'||Date.now()/1000-order.created<2100))||
  ['bank_pending','refund_pending'].includes(order.status)||['queued','submitting','PENDING'].includes(order.cash_receipt?.status)||['queued','submitting','PENDING'].includes(order.cash_receipt?.cancel_status);
}
let studentPaymentWatchBusy=false,studentPaymentWatchRetryAt=0,studentPaymentWatchOwner=null,studentPaymentWatchFailures=0;
async function pollStudentPaymentHistory(){
 if(local||!student||admin||document.hidden||studentPaymentWatchBusy||bankOrderPollBusy||paymentNoticeRefreshOwner===student.id)return;
 const owner=student.id;
 if(studentPaymentWatchOwner!==owner){studentPaymentWatchOwner=owner;studentPaymentWatchRetryAt=0;studentPaymentWatchFailures=0;}
 if(Date.now()<studentPaymentWatchRetryAt)return;
 // The order screen and history share one pass-list refresh, even before a
 // new card purchase is in the cache. Bank status has its own light endpoint.
 const bankId=activeBankStatusOrder()?.id;
 const current=currentStudioView==='orderReceived'&&receivedOrderById(receivedBankReference()?.id);
 const needsUpdate=order=>order.id!==bankId&&pendingStudentPayment(order);
 if(!(current&&needsUpdate(current))&&!studentPassOrders().some(needsUpdate))return;
 studentPaymentWatchBusy=true;
 try{await loadPasses('watch');if(student?.id===owner){studentPaymentWatchFailures=0;studentPaymentWatchRetryAt=0;}}
 catch(_){if(student?.id===owner){studentPaymentWatchFailures++;studentPaymentWatchRetryAt=Date.now()+Math.min(30000,5000*Math.pow(2,Math.min(3,studentPaymentWatchFailures)));}}
 finally{studentPaymentWatchBusy=false;}
}
setInterval(pollBankOrderPayment,2000);
setInterval(pollStudentPaymentHistory,10000);
function refreshVisiblePaymentStatus(){if(document.hidden)return;void pollBankOrderPayment();void pollStudentPaymentHistory();}
document.addEventListener('visibilitychange',refreshVisiblePaymentStatus);
window.addEventListener('focus',refreshVisiblePaymentStatus);
function itemPrice(item){return item.items?item.items.reduce((sum,i)=>sum+singlePrices[i.n][i.q],0):item.bankTest?1:item.single?singlePrices[item.n][item.q]:item.q===1?trialPrice:bundlePrices[item.n][item.q]}
function itemName(item){return item.items?itemParts(item).map(i=>i.n+'분 '+i.q+'회').join(' + '):item.bankTest?'1원 테스트 수강권 ('+item.n+'분 × '+item.q+'회)':isTrialItem(item)?'50분 체험 수업':item.n+'분 영어회화 '+item.q+(item.single?'회':'회권')}
function itemLine(target,item){
 target.replaceChildren();
 if(!item){target.append(make('p','sub','선택한 수강권이 없습니다.'));return;}
 for(const part of itemParts(item))target.append(itemRow(part));
}
function itemRow(item){
 const row=make('div','checkout-line visual-pass-item visual-pass-item--'+(isTrialItem(item)?'trial':item.n)),top=make('div','visual-pass-heading');
 top.append(make('h3','',itemName(item)),make('b','visual-pass-price',fmt(itemPrice(item))));
 row.append(top,make('p','visual-pass-meta',item.bankTest?'실제 수업 예약 불가':'유효기간 '+bundleValidityText(item)));
 return row;
}
function renderCheckout(){
 if(cartItem&&passNeedsPhone(cartItem)){cartItem=null;clearStoredCart()}
 itemLine($('#orderItem'),cartItem);
 $('#orderTotal').textContent=fmt(cartItem?itemPrice(cartItem):0);
 $('#checkoutTest').classList.toggle('hidden',!config.test);
 syncPaymentAvailability();
}
// Verification interrupts a trial purchase once, then continues to the same order page.
let phonePurchase=null;
function requestPurchasePhone(item){
 phonePurchase={owner:student.id,item};
 if(currentStudioView!=='passes')view('passes');
 chooseTrial();renderPassRows();
 const phone=$('#memberPhone');
 $('#memberPhoneStatus').textContent='휴대폰 인증을 마치면 주문 화면으로 이어집니다.';
 $('#memberPhoneTools').scrollIntoView({block:'center'});
 phone.focus({preventScroll:true});
}
function resumePhonePurchase(){
 const saved=phonePurchase;phonePurchase=null;
 if(!saved||saved.owner!==student?.id||currentStudioView!=='passes')return;
 const problem=isTrialItem(saved.item)?trialPurchaseError():'';
 if(problem){$('#passError').textContent=problem;return}
 beginPassCheckout(saved.item);
}
function beginPassCheckout(item){
 if(!bundleBusy&&student&&passNeedsPhone(item)){requestPurchasePhone(item);return}
 if(bundleBusy||!restoreCheckoutSelection(item))return;
 saveStoredCart();
 $('#bankCopyStatus').textContent='';resetCashReceiptChoice();setStudioNotice($('#checkoutError'));
 $('#checkoutPolicyDetails').open=false;
 if(!item.bankTest){window.blissfulAnalytics?.send('cart_added');window.blissfulAnalytics?.send('checkout_started');}
 view('checkout');
}
function changeCheckoutPass(){
 if(bundleBusy)return;
 if(cartItem){
  if(cartItem.bankTest)$('#bankTestDuration').value=String(cartItem.n);
  else{showPassSelection(cartItem);renderPassRows()}
 }
 view('passes');
}
$('#buyBankTestPass').onclick=()=>{if(!student?.bank_test_allowed||!bankEnabled()||bundleBusy)return;const n=Number($('#bankTestDuration').value);if(![25,50,100].includes(n))return;window.blissfulAnalytics?.excludeTestBrowser();beginPassCheckout({n,q:4,bankTest:true})};
$('#buyBundle').onclick=()=>{
 if(!student||bundleBusy)return;
 const item=passSelection();
 if(!item)return;
 if(isTrialItem(item)){
  const error=trialPurchaseError();
  if(error){$('#passError').textContent=error;return}
 }
 beginPassCheckout(item);
};
$('#checkoutBack').onclick=changeCheckoutPass;
async function closePaymentWindow(){let old=activeWindow;activeWindow=null;if(old)try{await old.destroy()}catch(e){}bundleBusy=false;requesting=false;syncPaymentAvailability()}
$('#checkoutPay').onclick=async()=>{
 if(!student||!cartItem||bundleBusy||!paymentsEnabled())return;
 if(!$('#purchaseAccept').checked){
  setStudioNotice($('#checkoutError'),'이용약관 및 환불규정을 확인하고 동의해 주세요.','error');return;
 }
 const item={...cartItem},n=item.n,q=item.q;
 const bank=bankSelected(),card=cardSelected(),auto=card&&config.cardInvoiceAuto===true;
 const recipient=auto?selectedInvoicePhone():'';
 if(auto&&!recipient){syncPaymentAvailability();$('#invoicePhone').focus();return}
 bundleBusy=true;syncPaymentAvailability();setStudioNotice($('#checkoutError'));
 try{
  if(passNeedsPhone(item))throw Error('휴대폰 인증을 완료해 주세요.');
  if(isTrialItem(item)){
   const error=trialPurchaseError(studentPassOrders(),'이미 체험 수업을 구매했습니다.');
   if(error)throw Error(error);
  }
  if(student.policy_version!==config.policyVersion)student=(await api('student/accept-policies',{version:config.policyVersion})).student;
  const depositor=$('#bankDepositor').value.trim();
  if(bank&&!depositor)throw Error('입금자명을 입력해 주세요.');
  const r=await api('passes/purchase',{
   ...(item.items?{items:item.items.map(i=>({duration:i.n,quantity:i.q}))}:{duration:n,quantity:q,...(item.single?{single:true}:{})}),policy_version:config.policyVersion,accept:true,method:card?'card':bank?'bank':'toss',
   ...(auto?{invoice_phone:recipient}:{}),
   depositor:bank?depositor:'',order_before_transfer:bank&&bankAutoEnabled(),bank_test_pass:!!item.bankTest,
   ...(bank&&config.cashReceiptEnabled?{cash_receipt_type:$('#cashReceiptType').value,cash_receipt_identifier:$('#cashReceiptNumber').value.trim()}:{})
  });
  if(bank||card){
   if(r.status!==(card?'card_pending':'bank_pending')||r.amount!==itemPrice(item))throw Error('주문을 확인할 수 없습니다.');
   window.blissfulAnalytics?.send('order_submitted');rememberBankOrder(r,item);resetCashReceiptChoice();
   cartItem=null;clearStoredCart();$('#bankDepositor').value='';
   await closePaymentWindow();view('orderReceived',true);return;
  }
  if(r.status!=='pending'||r.amount!==itemPrice(item))throw Error('주문 금액을 확인할 수 없습니다.');window.blissfulAnalytics?.send('order_submitted');clearStoredCart();await loadToss();let widgets=TossPayments(config.clientKey).widgets({customerKey:r.customerKey});await widgets.setAmount({currency:'KRW',value:r.amount});let orderName=itemName(item);let win=await widgets.renderPaymentWindow({orderName});activeWindow=win;win.on('cancel',async()=>{if(activeWindow===win){await closePaymentWindow();setStudioNotice($('#checkoutError'),'결제창을 닫았습니다.')}});win.on('paymentRequest',async()=>{if(requesting||activeWindow!==win)return;requesting=true;try{await widgets.requestPayment({orderId:r.id,orderName,successUrl:location.origin+'/payment/success',failUrl:location.origin+'/payment/fail',...(student.guest_trial?{}:{customerEmail:student.email}),customerName:student.name})
  }catch(err){await closePaymentWindow();setStudioNotice($('#checkoutError'),err.message||'결제 요청 실패','error')}})
 }catch(err){
  await closePaymentWindow();setStudioNotice($('#checkoutError'),err.message||'결제창을 열 수 없습니다.','error');
  if(bankSelected()&&String(err.message||'').includes('입금 확인 대기 중인 주문이 있습니다')){
   try{await loadPasses()}catch(_){ }
   renderCheckoutExistingBankOrder();
  }
 }
};
window.addEventListener('popstate',()=>{if(bundleBusy)closePaymentWindow();if(location.pathname.startsWith('/public/')){location.reload();return}const route=new URLSearchParams(location.search).get('page');
 if(!route&&student)view(studentHomeView(),true,{learningTab:'journey'});
 else view(viewForRoute(route)||'account',true)});
function loadToss(){return new Promise((resolve,reject)=>{if(window.TossPayments)return resolve();let s=document.createElement('script');s.src='https://js.tosspayments.com/v2/standard';s.onload=resolve;s.onerror=()=>reject(Error('결제 서비스를 불러올 수 없습니다.'));document.head.append(s)})}
$('#prev').onclick=()=>{if(--month<0){month=11;year--}renderCal()};$('#next').onclick=()=>{if(++month>11){month=0;year++}renderCal()};
