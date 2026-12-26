function selectAboutTab(id, focus=false){const tabs=[...document.querySelectorAll('#about .about-tabbar [role="tab"]')];for(const tab of tabs){const active=tab.getAttribute('aria-controls')===id;tab.setAttribute('aria-selected',String(active));tab.tabIndex=active?0:-1;const panel=document.getElementById(tab.getAttribute('aria-controls'));setStudioPanelVisible(panel,active);panel.hidden=!active;if(active&&focus)tab.focus()}}
for(const tab of document.querySelectorAll('#about .about-tabbar [role="tab"]')){tab.addEventListener('click',()=>selectAboutTab(tab.getAttribute('aria-controls')));tab.addEventListener('keydown',e=>{const tabs=[...document.querySelectorAll('#about .about-tabbar [role="tab"]')];const i=tabs.indexOf(tab);let next;if(e.key==='ArrowRight')next=(i+1)%tabs.length;else if(e.key==='ArrowLeft')next=(i+tabs.length-1)%tabs.length;else if(e.key==='Home')next=0;else if(e.key==='End')next=tabs.length-1;else return;e.preventDefault();selectAboutTab(tabs[next].getAttribute('aria-controls'),true)})}
function showAboutPart(id){view('about');selectAboutTab(id)}
$('#homePrices').onclick=()=>showAboutPart('studioPrices');
$('#homeFaq').onclick=()=>showAboutPart('studioFaq');
let journeyNextPage=1,journeyOwner=null,journeyFuture=[],bookingPage=1,bookingOwner=null;
let notesPage=1,notesOwner=null;
const progressExpiryLabel=r=>{
 const label=seoulDateTimeLabel(expiryMillis(r));
 return label?'유효기간: '+label:'유효기간 정보 없음';
};
function renderProgressPasses(){
 const e=$('#progressPasses');if(!e)return;e.replaceChildren();
 const durations=student?[25,50,100]:[];
 if(!durations.length){e.append(make('p','tiny','보유 수강권이 없습니다.'));return}
 const fmtCount=n=>Number(n).toLocaleString('en-US',{maximumFractionDigits:2});
 // This summary lists usable bundles only; completed or expired purchases remain in charge history.
 const orders=studentPassOrders().filter(r=>durations.includes(Number(r.duration))&&activePass(r)&&Number(r.remaining)>0&&Number(r.quantity)>0).sort((a,b)=>Number(a.duration)-Number(b.duration)||expiryMillis(a)-expiryMillis(b)||Number(a.created)-Number(b.created));
 const remainingOf=r=>activePass(r)?Math.min(Number(r.quantity),Math.max(0,Number(r.remaining))):0;
 // Show totals only when the bundles alone would not express the complete balance.
 const sameBalance=orders.length===1&&durations.length===1&&Number(orders[0].duration)===durations[0]&&Math.abs(Number(balance(durations[0]))-remainingOf(orders[0]))<1e-8;
 if(!sameBalance){
  const totals=make('div','journey-pass-totals');
  for(const n of durations){const cell=make('div','journey-pass-cell');cell.dataset.duration=String(n);cell.append(make('b','',fmtCount(balance(n))+'회'),make('span','',n+'분 수강권'));totals.append(cell)}
  e.append(totals);
 }
 if(!orders.length)return;
 const grid=make('div','journey-bundles');
 for(const r of orders){
  const n=Number(r.duration),qty=Number(r.quantity),remaining=remainingOf(r),expired=expiryMillis(r)<Date.now(),card=make('div','journey-bundle'),head=make('div','journey-bundle-head'),blocks=make('div','pass-blocks');
  head.append(make('b','',n+'분 수강권'),make('span','tiny','잔여 '+fmtCount(remaining)+' / '+fmtCount(qty)+'회'));
  blocks.setAttribute('role','list');blocks.setAttribute('aria-label',n+'분 수강권');
  for(let i=0;i<Math.ceil(qty);i++){
   const available=Math.max(0,Math.min(1,remaining-i)),block=make('span','pass-block pass-block--'+n+(available===0?' unavailable':available<1?' partial':''),available===1?n+'분':available>0?fmtCount(available)+'회':'');
   if(available>0&&available<1)block.style.setProperty('--pass-available',(available*100)+'%');
   block.setAttribute('role','listitem');
   block.setAttribute('aria-label',n+'분 수강권 '+(available>0?'잔여 '+fmtCount(available)+'회':expired?'만료':'차감 또는 사용 불가'));blocks.append(block);
  }
  card.append(head,blocks,make('p','tiny',expired?'유효기간 만료':progressExpiryLabel(r)));grid.append(card);
 }
 const visual=make('div','journey-visual-area');visual.append(grid);e.append(visual);
}
function paginateLessonNotes(){
 const el=$('#studentRecords'),nav=$('#lessonNotesPager'),select=$('#lessonNotesYear'),rows=Array.from(el.children).filter(r=>r.classList.contains('admin-row'));
 if(notesOwner!==student?.id){notesOwner=student?.id;notesPage=1;select.value='recent';$('#lessonNoteSearch').value=''}
 const old=select.value||'recent',monthOf=r=>/^\d{4}-(0[1-9]|1[0-2])-/.test(r.dataset.lessonDate||'')?r.dataset.lessonDate.slice(0,7):'unknown';
 const months=[...new Set(rows.map(monthOf))].sort((a,b)=>a==='unknown'?1:b==='unknown'?-1:b.localeCompare(a));
 select.replaceChildren(new Option('최신 6개','recent'));for(const m of months){const label=m==='unknown'?'날짜 미기록':studioMonthLabel(m);select.add(new Option(label,m))}select.value=months.includes(old)?old:'recent';
 const query=$('#lessonNoteSearch').value.trim(),matched=rows.filter(r=>(select.value==='recent'||monthOf(r)===select.value)&&matchesSearch(query,r.dataset.lessonDate,r.querySelector('div')?.textContent,lessonSearchOwner===student?.id?lessonSearchIndex.get(r.dataset.bookingId):'')),filtered=select.value==='recent'&&!query?matched.slice(0,6):matched,batch=studioListPage(filtered,notesPage,6);
 notesPage=batch.page;const start=batch.start,visible=new Set(batch.items);
 $('#lessonNotesCount').textContent=select.value==='recent'&&!query&&rows.length?(filtered.length<rows.length?`최근 ${filtered.length}건 · `:'')+`전체 ${rows.length}건`:filtered.length?`총 ${filtered.length}건 · ${start+1}–${batch.end}건`:'총 0건';
 rows.forEach(r=>{const hide=!visible.has(r);r.classList.toggle('hidden',hide);if(hide)r.querySelectorAll('details[open]').forEach(d=>d.open=false)});
 studioPager(nav,batch,p=>{notesPage=p;paginateLessonNotes()});
}

$('#lessonNotesOpen').onclick=()=>activateMyLessonTab('lessons');
$('#lessonNotesYear').onchange=()=>{notesPage=1;paginateLessonNotes()};

function openJourneyReservations(){if(!student||admin)return;view('student');selectBookingPane('upcoming');}
function renderJourneyFuture(){
 const list=$('#progressNext'),nav=$('#progressCalendar');
 list.replaceChildren();nav.replaceChildren();
 const rows=journeyFuture.slice().sort(compareLessonStart),r=rows.find(isConfirmedLesson)||rows[0];
 if(!r){list.append(make('p','tiny','예정된 수업이 없습니다.'),button('수업 예약하기','secondary',()=>{resetEdit();view('student')}));return}
 const days=Math.round((Date.parse(r.date+'T00:00:00Z')-Date.parse(today()+'T00:00:00Z'))/86400000);
 const row=button('','journey-next-feature',openJourneyReservations);
 row.setAttribute('aria-label','예약 상세 보기 · '+studentDateLabel(r.date)+' '+studentTimeRange(r.start,r.end));
 const status=isConfirmedLesson(r)?'예약 확정':({pending:'결제 대기',processing:'처리 중',review:'결제 확인 중'})[r.status]||r.status;
 const loc=r.lesson_mode==='online'?'온라인 · Google Meet':r.lesson_location==='bangbae'?'방배역':'영등포구청역';
 const date=make('strong','journey-next-when',studentDateLabel(r.date)+' · '+r.start+'–'+r.end),meta=make('span','journey-next-meta',loc+' · '+status),tag=make('span','journey-next-tag',days===0?'오늘':days>0?'D-'+days:'진행 중');
 row.append(date,meta,tag);list.append(row);
}
function renderStudentProgress(completed,future){$('#studentProgress').classList.toggle('hidden',!!student?.guest_trial);if(journeyOwner!==student?.id){journeyOwner=student?.id;journeyNextPage=1}journeyFuture=future;renderJourneyFuture()}
function studentTimeRange(start,end){const label=t=>{const [h,m]=t.split(':').map(Number);return (h<12?'오전 ':'오후 ')+(h%12||12)+':'+String(m).padStart(2,'0')};return label(start)+'–'+label(end)}
function studentBookingLimit(days){const d=new Date(today()+'T12:00:00Z');if(days===null){const day=d.getUTCDate();d.setUTCDate(1);d.setUTCMonth(d.getUTCMonth()+1);const last=new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,0)).getUTCDate();d.setUTCDate(Math.min(day,last))}else d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10)}
let bookingScope='';
function paginateBookingRows(){const el=$('#upcomingRecords'),all=Array.from(el.children).filter(r=>r.dataset.lessonDate),nav=$('#upcomingPager'),profile=$('#upcomingCard').parentElement===$('#profileReservationSlot'),scope=profile?'all':'month',rows=all.filter(r=>profile||r.dataset.lessonDate<=studentBookingLimit(null));if(bookingOwner!==student?.id||bookingScope!==scope){bookingOwner=student?.id;bookingScope=scope;bookingPage=1}const batch=studioListPage(rows,bookingPage,3);bookingPage=batch.page;const visible=new Set(batch.items);all.forEach(r=>r.classList.toggle('hidden',!visible.has(r)));el.querySelector('.booking-empty-filter')?.remove();if(all.length&&!rows.length)el.append(make('p','tiny booking-empty-filter','예정된 수업이 없습니다.'));studioPager(nav,batch,p=>{bookingPage=p;paginateBookingRows()},'count')}
let calendarSubscriptionURL='',calendarSubscriptionOwner=null,calendarSubscriptionEpoch=0;
const calendarSubscriptionButtons=['calendarSubscriptionCopy','calendarSubscriptionApple','calendarSubscriptionGoogle','calendarSubscriptionRevoke'];
function clearCalendarSubscription(){calendarSubscriptionEpoch++;calendarSubscriptionURL='';calendarSubscriptionOwner=null;$('#calendarSubscriptionAddress').value='';setStudioNotice($('#calendarSubscriptionStatus'));if($('#calendarSubscriptionDialog').open)$('#calendarSubscriptionDialog').close();}
const calendarSubscriptionCurrent=(owner,epoch)=>student?.id===owner&&!admin&&epoch===calendarSubscriptionEpoch&&$('#calendarSubscriptionDialog').open;
async function calendarSubscription(action='get'){if(!student||admin||local||config.review||student.guest_trial)return;const owner=student.id,epoch=++calendarSubscriptionEpoch,status=$('#calendarSubscriptionStatus'),check=$('#calendarSubscriptionCheck');check.disabled=true;setStudioNotice(status,'확인 중…','info');try{const d=await api('student/calendar-subscription',{action});if(!calendarSubscriptionCurrent(owner,epoch))return;const u=d.path?new URL(d.url||d.path,location.origin):null;if(u&&u.protocol!=='https:')throw Error('보안 구독 주소를 확인해 주세요.');calendarSubscriptionURL=u?u.href:'';calendarSubscriptionOwner=owner;$('#calendarSubscriptionAddress').value=calendarSubscriptionURL;setStudioNotice(status,action==='revoke'?'기존 구독 주소가 해제되었습니다. 새로 등록하려면 창을 다시 열어 주세요.':d.last_fetched?'마지막 구독 주소 조회: '+seoulTimestamp(d.last_fetched)+' KST (개인 캘린더에서 일정 표시를 확인해 주세요.)':'구독 주소 준비 완료 · 아직 외부 캘린더의 조회 기록이 없습니다.',action==='revoke'?'success':'info');for(const id of calendarSubscriptionButtons)$('#'+id).disabled=!calendarSubscriptionURL;}catch(e){if(calendarSubscriptionCurrent(owner,epoch)){calendarSubscriptionURL='';$('#calendarSubscriptionAddress').value='';setStudioNotice(status,e.message,'error');for(const id of calendarSubscriptionButtons)$('#'+id).disabled=true;}}finally{if(calendarSubscriptionCurrent(owner,epoch))check.disabled=action==='revoke'&&!calendarSubscriptionURL;}}
for(const b of document.querySelectorAll('[data-calendar-subscribe]'))b.onclick=()=>{if(!student||admin||student.guest_trial||local||config.review)return;clearCalendarSubscription();for(const id of calendarSubscriptionButtons)$('#'+id).disabled=true;$('#calendarSubscriptionDialog').showModal();calendarSubscription();};
$('#calendarSubscriptionClose').onclick=clearCalendarSubscription;
$('#calendarSubscriptionDialog').addEventListener('close',()=>{if(!$('#calendarSubscriptionDialog').open){calendarSubscriptionEpoch++;calendarSubscriptionURL='';calendarSubscriptionOwner=null;$('#calendarSubscriptionAddress').value='';setStudioNotice($('#calendarSubscriptionStatus'));}});
$('#calendarSubscriptionAddress').onclick=e=>e.target.select();
async function copyCalendarAddress(){if(calendarSubscriptionOwner!==student?.id||!calendarSubscriptionURL)return;const owner=student.id,epoch=calendarSubscriptionEpoch;try{await copyStudioText(calendarSubscriptionURL);if(calendarSubscriptionCurrent(owner,epoch))setStudioNotice($('#calendarSubscriptionStatus'),'구독 주소를 복사했습니다. 캘린더의 URL 추가란에 붙여 넣으세요.','success');}catch{if(calendarSubscriptionCurrent(owner,epoch)){$('#calendarSubscriptionAddress').focus();$('#calendarSubscriptionAddress').select();setStudioNotice($('#calendarSubscriptionStatus'),'위 주소를 길게 눌러 복사해 주세요.','info');}}}
$('#calendarSubscriptionCopy').onclick=copyCalendarAddress;
$('#calendarSubscriptionApple').onclick=()=>{if(window.studioStudentPreview)return setStudioNotice($('#calendarSubscriptionStatus'),'샘플 · Apple 캘린더 연결을 연습했어요.','success');if(calendarSubscriptionOwner===student?.id&&calendarSubscriptionURL)location.href=calendarSubscriptionURL.replace(/^https:/,'webcal:')};
$('#calendarSubscriptionGoogle').onclick=()=>{if(window.studioStudentPreview)return setStudioNotice($('#calendarSubscriptionStatus'),'샘플 · Google 캘린더 연결을 연습했어요.','success');if(calendarSubscriptionOwner===student?.id&&calendarSubscriptionURL){window.open('https://calendar.google.com/calendar/u/0/r/settings/addbyurl','_blank','noopener,noreferrer');copyCalendarAddress();}};
$('#calendarSubscriptionCheck').onclick=()=>calendarSubscription();
$('#calendarSubscriptionRevoke').onclick=()=>{if(calendarSubscriptionOwner===student?.id&&confirm('현재 구독 주소를 비활성화하시겠습니까?'))calendarSubscription('revoke')};



let lessonSearchOwner=null,lessonSearchIndex=new Map();
function matchesSearch(query,...fields){const q=String(query||'').trim().toLocaleLowerCase();const hay=fields.filter(x=>x!=null).join(' ').toLocaleLowerCase();return !q||q.split(/\s+/).every(word=>hay.includes(word))}
function filterSavedItems(items,id,searchId,predicate=()=>true){const select=$('#'+id),query=$('#'+searchId).value.trim();syncMonthOptions(select,items,'all','전체 기간');return items.filter(r=>predicate(r)&&(select.value==='all'||boardMonthKey(r.created)===select.value)&&matchesSearch(query,r.expression,r.meaning,r.title,r.text,r.category,r.memo,notebookSourceLabels[notebookSourceKind(r)]))}
$('#vocabFolder').onchange=$('#vocabMonth').onchange=$('#vocabSearch').oninput=()=>{vocabPage=1;renderVocabulary()};
notebookAction($('#scrapAdd'),'scrap','스크랩에 추가',true);
$('#scrapAdd').onclick=()=>openScrapSaveDialog('',()=>loadVocabulary());
$('#scrapSource').onchange=$('#scrapMonth').onchange=$('#scrapSearch').oninput=()=>{scrapPage=1;renderScraps()};
$('#lessonNoteSearch').oninput=()=>{notesPage=1;paginateLessonNotes()};
for(const t of [false,true])$(t?'#adminBoardSearch':'#boardSearch').oninput=()=>{boardViewState(t).page=1;renderBoardPage(t)};
function validateUsername(value){const x=String(value||'').trim().toLowerCase();if(!/^[a-z0-9_]{4,24}$/.test(x)||['admin','teacher','administrator','moderator'].includes(x))throw Error('아이디는 영문·숫자·밑줄 4–24자로 입력해 주세요. 관리자용 아이디는 사용할 수 없습니다.');return x}
// The nickname is optional. Until a member sets one, their English name is shown as before.
function renderPublicId(){
 if(!student)return;
 const nickname=$('#profileNickname'),first=$('#profileEnglishFirst'),last=$('#profileEnglishLast'),middle=$('#profileEnglishMiddle');
 const disabled=!!config.review||!!student.guest_trial;
 nickname.value=student.nickname||'';first.value=student.english_first_name||'';last.value=student.english_last_name||'';
 nickname.readOnly=first.readOnly=last.readOnly=disabled;
 middle.value=student.english_middle_initial||'';middle.disabled=disabled||!middle.value;
 $('#profileMiddleField').classList.toggle('hidden',!middle.value);
 $('#savePublicId').classList.toggle('hidden',disabled);
 setStudioNotice($('#publicIdStatus'));
 const display=englishDisplayName(first.value,last.value,student.english_middle_initial);
 $('#profileName').readOnly=disabled;
 $('#publicIdHint').textContent=(student.nickname?'표시 이름: '+student.nickname:
  display?'댓글 표시 이름: '+display+'. 닉네임을 정하면 공유 일기와 댓글에 닉네임이 보여요.':
  '닉네임이나 영문 이름을 설정해 주세요. 기존 표시 이름: '+(student.public_id||student.username||localPublicId(student.id)))+(display||student.nickname?' · ':'. ')+'한국 이름은 다른 학생에게 안 보여요.';
}
// The registered name shares this form with the public names. Contact details keep their saved values.
async function saveRegisteredName(name,owner){
 if(local){
  const rows=localStudents(),r=rows.find(s=>s.id===owner);if(!r)throw Error('다시 로그인해 주세요.');
  r.name=name;setLocalStudents(rows);student=safeStudent(r);return true;
 }
 const response=await api('student/profile',{name,email:student.email,phone:student.phone||''});
 if(student?.id!==owner)return false;
 student=response.student;return true;
}
async function saveNickname(nickname,owner){
 if(local){
  const rows=localStudents(),r=rows.find(s=>s.id===owner);if(!r)throw Error('다시 로그인해 주세요.');
  r.nickname=nickname||null;setLocalStudents(rows);student=safeStudent(r);return true;
 }
 const response=await api('student/nickname',{nickname});
 if(student?.id!==owner)return false;
 student=response.student;return true;
}
async function saveEnglishName(names,owner){
 const {english_first_name,english_last_name,english_middle_initial}=names;
 if(local){
  const rows=localStudents(),r=rows.find(s=>s.id===owner);if(!r)throw Error('다시 로그인해 주세요.');
  const same=englishDisplayName(r.english_first_name,r.english_last_name).toLowerCase()===englishDisplayName(english_first_name,english_last_name).toLowerCase();
  Object.assign(r,{english_first_name,english_last_name,english_middle_initial:localMiddleInitial(english_first_name,english_last_name,english_middle_initial,owner,same?r.english_middle_initial:'')});
  setLocalStudents(rows);student=safeStudent(r);return true;
 }
 const response=await api('student/english-name',names);
 if(student?.id!==owner)return false;
 student=response.student;return true;
}
$('#savePublicId').onclick=async()=>{
 if(!student||student.guest_trial||config.review)return;
 const owner=student.id,b=$('#savePublicId'),middle=$('#profileEnglishMiddle');
 const nickname=$('#profileNickname').value.trim().replace(/\s+/g,' '),first=$('#profileEnglishFirst').value.trim(),last=$('#profileEnglishLast').value.trim(),initial=middle.disabled?'':middle.value.trim();
 const renamed=first!==(student.english_first_name||'')||last!==(student.english_last_name||'')||initial!==(student.english_middle_initial||'');
 const registered=$('#profileName').value.trim();
 if(!registered){$('#profileName').focus();return setStudioNotice($('#publicIdStatus'),'한국 이름을 입력해 주세요.','error')}
 b.disabled=true;
 try{
  // Check the English name first, so a typing mistake there never leaves half of the form saved.
  const names=renamed?{english_first_name:validateEnglishName(first),english_last_name:validateEnglishName(last),english_middle_initial:initial}:null;
  if(names&&!await saveEnglishName(names,owner))return;
  if(nickname!==(student.nickname||'')&&!await saveNickname(nickname,owner))return;
  if(registered!==student.name&&!await saveRegisteredName(registered,owner))return;
  renderPublicId();renderAvatar();setStudioNotice($('#publicIdStatus'),'프로필이 저장되었습니다.','success');
 }catch(e){
  if(e.response?.field==='english_middle_initial'){$('#profileMiddleField').classList.remove('hidden');middle.disabled=false;middle.focus()}
  if(e.response?.field==='nickname')$('#profileNickname').focus();
  setStudioNotice($('#publicIdStatus'),e.message,'error');
 }finally{b.disabled=false}
};



