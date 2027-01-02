const studentNameCollator=new Intl.Collator('en',{sensitivity:'base',numeric:true});
function compareStudentNames(a,b){return studentNameCollator.compare(String(a.name||'').trim().normalize('NFC'),String(b.name||'').trim().normalize('NFC'))||String(a.id).localeCompare(String(b.id));}
const LEVELS=[['unassessed','Not assessed'],['A0','Absolute Beginner'],['A1','Beginner'],['A2','Elementary'],['B1','Intermediate'],['B2','Upper Intermediate'],['C1','Advanced'],['C2','Proficient']];
function studentLevelHistory(data,owner){return (data?.items||[]).filter(r=>r.kind==='teacher_level_history'&&r.owner===owner).sort((a,b)=>Number(b.created)-Number(a.created));}
function currentStudentLevel(data,owner){const l=studentLevelHistory(data,owner)[0]?.level;return LEVELS.some(r=>r[0]===l)?l:'unassessed';}
function levelName(l){return LEVELS.find(r=>r[0]===l)?.[1]||'Not assessed';}
function levelChip(l){const chip=make('span','student-level-chip',l==='unassessed'?'—':l);chip.dataset.level=l;chip.title=levelName(l);chip.setAttribute('aria-label',levelName(l));return chip;}
function inlineLevelSelect(data,owner){const current=currentStudentLevel(data,owner),box=make('div','inline-level-control'),select=make('select','inline-level-select'),status=make('span','tiny inline-level-status');select.setAttribute('aria-label','Student level');status.setAttribute('role','status');for(const [value,label] of LEVELS){const opt=make('option','',value==='unassessed'?label:value+' · '+label);opt.value=value;opt.dataset.level=value;select.append(opt)}select.value=current;select.dataset.level=current;box.append(select,status);select.addEventListener('click',e=>e.stopPropagation());select.addEventListener('keydown',e=>e.stopPropagation());const active=()=>select.isConnected&&inStudentDirectory()&&rosterStudent(extraData,owner);
 select.onchange=async()=>{if(!active()||select.disabled)return;const next=select.value;if(next===current)return;select.dataset.level=next;select.disabled=true;status.textContent='Saving…';try{await extraAction({action:'student_level_set',owner,level:next,text:''});if(!active())return;status.textContent='Saved';await loadExtras()}catch(err){if(active()){select.value=current;select.dataset.level=current;status.textContent=err.message||'Could not save.';select.disabled=false}}};return box}
function inlineLevelHistory(data,owner){const rows=studentLevelHistory(data,owner),d=make('details','inline-level-history');d.append(make('summary','tiny','Level history ('+rows.length+')'));for(const r of rows){const line=make('div','level-history-transition');line.append(levelChip(r.previous_level||'unassessed'),make('span','','→'),levelChip(r.level),make('span','tiny',lessonTimestamp(r.created)));d.append(line);if(r.text)d.append(make('p','tiny',r.text))}if(!rows.length)d.append(make('p','tiny','No assessments recorded.'));return d}

function studentDirectoryComparator(data,sort){const levels=new Map(data.students.map(s=>[s.id,LEVELS.findIndex(r=>r[0]===currentStudentLevel(data,s.id))]));const joined=s=>{const n=Number(s.created);return Number.isFinite(n)&&n>0?studioTimestampMillis(n):null;};return (a,b)=>{let result=0;if(sort==='new'||sort==='old'){const x=joined(a),y=joined(b);result=x===null?(y===null?0:1):y===null?-1:sort==='new'?y-x:x-y;}else if(sort==='low'||sort==='high'){const x=levels.get(a.id),y=levels.get(b.id);result=x<=0?(y<=0?0:1):y<=0?-1:sort==='low'?x-y:y-x;}return result||byClassroomAlias(a,b);};}
function studentJoinedDate(created){const n=Number(created);if(!Number.isFinite(n)||n<=0)return '—';const d=new Date(studioTimestampMillis(n));if(!Number.isFinite(d.getTime()))return '—';return seoulDayKey(d);}
let studentManagementOwner='',studentManagementTab='overview';
function selectStudentManagementTab(tab){const root=$('#extras');if(!['overview','booking','manual','lessons','payments','learning','other'].includes(tab))return;studentManagementTab=tab;root.dataset.studentManagement=tab;for(const b of root.querySelectorAll('[data-student-tab]'))b.setAttribute('aria-pressed',String(b.dataset.studentTab===(tab==='manual'?'booking':tab)));}
function setStudentDirectoryMode(){
 const selected=!!extraOwner;
 const preview=$('#teacherStudentPreviewDialog');
 if(preview?.open&&preview.dataset.owner!==extraOwner)preview.close();
 $('#teacherSamplePreview').hidden=selected||!inStudentDirectory()||local||!!window.studioStudentPreview;
 mountSpeakingSummary(extraData,extraOwner);$('#adminStudentDirectory').classList.toggle('hidden',selected);$('#adminSelectedStudent').classList.toggle('hidden',!selected);if(selected){if(studentManagementOwner!==extraOwner){studentManagementOwner=extraOwner;studentManagementTab='overview';$('#studentManagementName').textContent='';}selectStudentManagementTab(studentManagementTab);}else{studentManagementOwner='';studentManagementTab='overview';delete $('#extras').dataset.studentManagement;}}
for(const b of document.querySelectorAll('[data-student-tab]'))b.onclick=()=>{if(admin&&extraOwner)selectStudentManagementTab(b.dataset.studentTab)};
function pageStudentCards(section,size=4){
 const items=Array.from(section.children).filter(x=>!['H3','H2'].includes(x.tagName));
 if(items.length<=size)return;
 const pager=make('div','student-compact-pager');
 section.append(pager);
 function paint(page){
  const batch=studioListPage(items,page,size);
  items.forEach((item,i)=>{item.hidden=i<batch.start||i>=batch.end});
  studioPager(pager,batch,paint,'count');
 }
 paint(1);
}
function renderCompactStudentPurchases(target,orders){
 const rows=orders.slice().sort((a,b)=>Number(!!pendingOrderRequest(b))-Number(!!pendingOrderRequest(a))||Number(b.created)-Number(a.created));
 if(!rows.length){target.append(make('p','tiny','충전 내역이 없습니다.'));return}
 const list=make('div','student-compact-orders'),pager=make('div','student-compact-pager');
 target.append(list,pager);
 function paint(page){
  const batch=studioListPage(rows,page,5);
  list.replaceChildren();
  for(const r of batch.items){
   const item=make('div','student-compact-order'),head=make('div','student-compact-order-line'),main=make('div','student-compact-order-main'),detail=make('div','student-compact-order-detail');
   detail.hidden=true;
   const status=orderStatusLabel(r,true);
   main.append(make('b','',fmt(r.amount)),make('span','tiny',orderDate(r)),make('span','',orderPasses(r)+' · 잔여 '+r.remaining+'회'));
   const toggle=button('상세','secondary',()=>{
    const open=detail.hidden;
    for(const d of list.querySelectorAll('.student-compact-order-detail')){
     d.hidden=true;
     const control=d.parentElement.querySelector('.student-compact-order-line button');
     control.setAttribute('aria-expanded','false');control.textContent='상세';
    }
    if(open){
     detail.hidden=false;toggle.textContent='닫기';toggle.setAttribute('aria-expanded','true');
     renderOrders(detail,[r],true);
    }
   });
   toggle.setAttribute('aria-expanded','false');
   head.append(main,make('span','pill',status),toggle);item.append(head);
   if(r.invoice_state)item.append(make('div','tiny',invoiceLabel(r)));
   item.append(detail);list.append(item);
  }
  pager.hidden=batch.total<=1;
  studioPager(pager,batch,paint,'count');
 }
 paint(1);
}

function resetStudentDirectory(clearSearch=false){++studentDirectoryEpoch;extraOwner='';extraData=null;extraLessonBookings=[];detachNoteDraft($('#noteForm'));delete $('#noteForm').dataset.owner;$('#extraTeacherForms').classList.add('hidden');$('#adminStudentDetails').replaceChildren();$('#adminScheduleBelow').replaceChildren();setStudioNotice($('#extraStatus'));setStudentDirectoryMode();if(clearSearch){studentDirectoryPage=1;$('#adminStudentSearch').value='';$('#adminStudentSort').value='name';}$('#adminStudentCount').textContent='';$('#adminStudentPager').replaceChildren();$('#adminStudentList').textContent='Loading students…';}
function directoryNameKey(name){return String(name||'').normalize('NFKC').trim().replace(/\s+/g,' ').toLowerCase();}
// Each workspace response supplies a fresh roster. Count duplicate names once per response.
const rosterNameCounts=new WeakMap();
function directoryNameCounts(students){
 if(rosterNameCounts.has(students))return rosterNameCounts.get(students);
 const counts=new Map();
 for(const s of students){
  if(s.duplicate)continue;
  const key=directoryNameKey(s.name);
  if(key)counts.set(key,(counts.get(key)||0)+1);
 }
 rosterNameCounts.set(students,counts);
 return counts;
}
function directoryBirthSuffix(s,counts){return (counts.get(directoryNameKey(s.name))||0)>1?'('+(/^\d{4}-\d{2}-\d{2}$/.test(s.birth_date||'')?s.birth_date:'DOB not provided')+')':'';}
function teacherStudentName(s,students=[]){if(!s)return 'Student';if(!s.name)return classroomAlias(s);const suffix=directoryBirthSuffix(s,directoryNameCounts(students));return (s.name||'Student')+(suffix?' '+suffix:'');}
// Scheduling and classroom lists never fall back to registered names or birth dates.
function classroomAlias(person){
 return person?.nickname?.trim()||person?.student_alias||'학생';
}
function byClassroomAlias(a,b){
 return studentNameCollator.compare(classroomAlias(a),classroomAlias(b))||String(a.id).localeCompare(String(b.id));
}
function teacherBookingName(r){
 if(!r?.student_id)return '비회원';
 if(r.student_alias)return r.student_alias;
 const roster=local?localStudents():extraData?.students||[];
 return classroomAlias(rosterStudent({students:roster},r.student_id));
}
function studentBirthAge(value){if(!/^\d{4}-\d{2}-\d{2}$/.test(String(value||'')))return '—';const d=new Date(value+'T00:00:00Z');if(!Number.isFinite(d.getTime())||d.toISOString().slice(0,10)!==value)return '—';
 const [year,month,day]=seoulDayKey().split('-').map(Number);
 const [y,m,dob]=value.split('-').map(Number);
 const age=year-y-((month<m||(month===m&&day<dob))?1:0);
 return age>=0?value+' ('+age+'세)':'—';}
let invitedStudentDirectory=false;
function invitationLabel(s){return s.invitation_activated_at?'가입 완료':s.invitation_delivery==='private'?'Private':s.invitation_delivery==='sent'?'가입 대기 중':s.invitation_delivery==='sending'?'발송 중':'발송 확인 필요'}
function enrollmentStatus(s){return ['active','inactive','withdrawn'].includes(s?.enrollment_status)?s.enrollment_status:'active'}
function enrollmentStatusLabel(s){const v=enrollmentStatus(s);return v.charAt(0).toUpperCase()+v.slice(1)}
let enrollmentUndo=null;
// Removing also keeps the same nickname from being chosen again.
function studentNicknameLine(owner){
 const line=make('div','student-info-line student-nickname-line'),message=make('span','tiny');
 message.setAttribute('role','status');
 const remove=button('Remove','link',async()=>{
  const nickname=owner.nickname;
  if(remove.disabled||!confirm('Remove the nickname "'+nickname+'"?\nTheir English name will be shown instead, and no one can use this nickname again.'))return;
  const identity=qaIdentity();remove.disabled=true;message.textContent='Removing…';
  try{
   if(local){const rows=localStudents(),row=rows.find(s=>s.id===owner.id);if(!row)throw Error('Student not found.');row.nickname=null;setLocalStudents(rows)}
   else await api('admin/student-nickname/remove',{student_id:owner.id,nickname});
   if(identity!==qaIdentity())return;
   owner.nickname=null;line.remove();
   if(isManagedStudent(owner.id))await loadExtras();
  }catch(e){message.textContent=e.message}finally{remove.disabled=false}
 });
 remove.setAttribute('aria-label','Remove nickname '+owner.nickname);
 line.append(make('span','','Nickname: '+owner.nickname),remove,message);
 return line;
}
function enrollmentStatusControl(owner){
 const box=make('div','student-info-line'),label=make('label','','Enrollment status · Private'),select=make('select'),message=make('span','tiny');
 message.setAttribute('role','status');
 for(const value of ['active','inactive','withdrawn']){const option=make('option','',value.charAt(0).toUpperCase()+value.slice(1));option.value=value;select.append(option)}
 select.value=enrollmentStatus(owner);label.append(select);box.append(label);
 async function change(status,undo=false){
  if(select.disabled||!box.isConnected||!isManagedStudent(owner.id)||status===enrollmentStatus(owner))return;
  const prior=enrollmentStatus(owner),identity=qaIdentity();select.disabled=true;message.textContent='Saving…';
  try{if(local){const rows=localStudents(),row=rows.find(s=>s.id===owner.id);if(!row)throw Error('Student not found.');row.enrollment_status=status;setLocalStudents(rows)}
   else await api('admin/student-enrollment-status',{student_id:owner.id,enrollment_status:status,expected_status:prior});
   if(identity!==qaIdentity()||!isManagedStudent(owner.id))return;owner.enrollment_status=status;
   enrollmentUndo=undo?null:{owner:owner.id,prior,current:status,identity};await loadExtras();
  }catch(e){select.value=enrollmentStatus(owner);message.textContent=e.message}finally{select.disabled=false}
 }
 select.onchange=()=>void change(select.value);
 if(enrollmentUndo?.owner===owner.id&&enrollmentUndo.identity===qaIdentity()&&enrollmentUndo.current===enrollmentStatus(owner)){
  box.append(button('실행 취소','secondary',()=>change(enrollmentUndo.prior,true)));
 }
 box.append(message);return box;
}
// Pending email invitations belong only to the Invited Students view.
function isDirectoryAccount(s){return !s.invited_pending||s.invitation_delivery==='private'}
function renderAdminStudentList(data){
 const invited=invitedStudentDirectory,filter=$('#adminEnrollmentFilter').value;
 const roster=data.students.filter(s=>(invited?!!s.invited_at&&s.invitation_delivery!=='private':isDirectoryAccount(s))&&(filter==='all'||enrollmentStatus(s)===filter&&(invited||!s.duplicate)));
 $('#invitedStudentsView').setAttribute('aria-pressed',String(invited));
 $('#invitedStudentsView').textContent=invited?'Account':'Invited Students ('+data.students.filter(s=>s.invited_at&&s.invitation_delivery!=='private').length+')';
 $('#studentDirectoryDateLabel').textContent=invited?'Invitation sent':'Joined';
 const list=$('#adminStudentList'),pager=$('#adminStudentPager'),query=$('#adminStudentSearch').value.trim().toLowerCase();
 list.replaceChildren();pager.replaceChildren();
 const rows=roster.filter(s=>matchesSearch(query,classroomAlias(s),studentJoinedDate(s.created),currentStudentLevel(data,s.id)))
  .sort(studentDirectoryComparator(data,$('#adminStudentSort').value));
 const batch=studioListPage(rows,studentDirectoryPage,10);
 studentDirectoryPage=batch.page;
 $('#adminStudentCount').textContent=(rows.length===roster.length?rows.length:rows.length+' of '+roster.length)+' students';
 if(!rows.length){list.append(make('p','tiny','No matching students.'));return}
 for(const s of batch.items){
  const b=make('div','student-directory-row'),openStudent=()=>openManagedStudent(s.id);
  const label=classroomAlias(s),name=button(label,'student-directory-name directory-name-link',openStudent);
  const identity=make('div','directory-identity'),avatar=make('span','directory-avatar');
  paintAvatar(avatar,s.avatar,label);
  const text=make('div','directory-name-text');text.append(name);
  if(invited||s.invited_pending)text.append(make('span','tiny directory-public-id',invitationLabel(s)));
  if(filter==='all'||enrollmentStatus(s)!=='active')text.append(make('span','tiny',enrollmentStatusLabel(s)+(s.duplicate?' · 중복':'')));
  identity.append(avatar,text);
  b.append(identity,inlineLevelSelect(data,s.id),make('span','student-joined',invited?(s.invitation_sent_at?studentJoinedDate(s.invitation_sent_at):'—'):studentJoinedDate(s.created)),make('span','student-directory-arrow','›'));
  name.setAttribute('aria-label',label+' · '+levelName(currentStudentLevel(data,s.id))+' · Joined '+studentJoinedDate(s.created)+' · View student');
  b.addEventListener('click',e=>{if(!e.target.closest('button,select,.inline-level-control'))openStudent()});
  list.append(b);
 }
 studioPager(pager,batch,n=>{studentDirectoryPage=n;renderAdminStudentList(data)},'english');
}

async function renderManagedBookingEvents(list,pager,owner,epoch){
 const current=()=>isManagedStudent(owner,epoch)&&list.isConnected;
 list.textContent='Loading…';
 try{
  const events=local?localBookingEvents(owner):(await api('admin/booking-history?student_id='+encodeURIComponent(owner))).events;
  if(current())displayBookingEvents(list,pager,events);
 }catch(error){if(current())list.textContent=error.message}
}

function managedStudentShortcuts(owner,epoch){
 const ident=owner.id,bar=make('div','managed-student-shortcuts');
 bar.setAttribute('role','group');
 bar.setAttribute('aria-label','수강생 바로가기');
 bar.dataset.studentPane='overview';
 function add(label,icon,action,modal=false){
  const control=button('','secondary',()=>{
   if(control.isConnected&&isManagedStudent(ident,epoch))action();
  });
  control.append(teacherActionIcon(icon),make('span','',label));
  if(modal)control.setAttribute('aria-haspopup','dialog');
  bar.append(control);
 }
 add('수업 노트','note',()=>openAllStudentNotes(ident));
 add('수업 자료','folder',()=>openMaterials(ident));
 // The server projects the same eligibility rule used by the read-only snapshot.
 if(!local&&owner.preview_eligible&&!window.studioStudentPreview){
  if(!ident.startsWith('trial'))add('메시지','message',()=>window.openDirectMessage(ident),true);
  add('학생 화면 보기','user',()=>openTeacherStudentPreview(ident),true);
 }
 return bar;
}
// Retain the full name for assistive technology in the narrow student pane.
function studentDetailAction(context,label,open){
 const action=button(label,'secondary',open);
 action.prepend(make('span','student-action-context',context+' '));
 action.setAttribute('aria-label',context+' '+label);
 return action;
}
function renderAdminStudentDetails(data,owner,bookings,orders,epoch){
 const ident=owner.id,el=$('#adminStudentDetails');
 el.replaceChildren();
 $('#adminScheduleBelow').replaceChildren();
 $('#manualForm').dataset.owner=ident;
 $('#studentManagementName').textContent=teacherStudentName(owner,data.students)+(owner.invited_pending?(owner.invitation_delivery==='private'?' · Private':' · 가입 대기'):'');paintAvatar($('#studentManagementAvatar'),owner.avatar,studentAvatarName(owner));manualOrderRows=orders;$('#manualOwner').textContent='Student: '+teacherStudentName(owner,data.students);renderManualDurations();renderManualCalendar();const identityGrid=make('div','student-identity-grid'),identity=make('div','student-identity-info'),avatar=make('div','student-admin-avatar'),info=make('div','admin-student-info');paintAvatar(avatar,owner.avatar,studentAvatarName(owner));for(const [label,value] of [['English name',[owner.english_first_name,owner.english_last_name].filter(Boolean).join(' ')||owner.public_id||owner.username||'—'],['Email',owner.email],['Phone',owner.phone],['DOB',studentBirthAge(owner.birth_date)],['Joined',studentJoinedDate(owner.created)]])info.append(make('div','student-info-line',label+': '+(value||'—')));if(owner.nickname)info.append(studentNicknameLine(owner));info.append(enrollmentStatusControl(owner));if(!local&&!owner.invited_pending&&!owner.id.startsWith('trialguest_'))info.append(studentProSwitch(owner));identity.append(avatar,info);const assessment=make('div','student-assessment-inline'),levelSummary=make('div','level-summary');levelSummary.append(make('span','tiny','Level · Private'),inlineLevelSelect(data,ident));const level=make('div','student-level-inline');level.append(levelSummary,inlineLevelHistory(data,ident));assessment.append(level,inlineStudentGoal(data,ident),teacherRecords(data,ident,{kind:'teacher_profile_note',title:'Private notes',add:'profile_note_add',remove:'profile_note_delete',max:8000,question:'이 비공개 메모를 삭제할까요?'}));const actions=make('div','student-detail-actions board-actions');actions.append(button('Add date note','secondary',()=>openAllStudentNotes(ident,true)));if(owner.invited_pending&&owner.invitation_delivery==='private')actions.append(button('Link account','secondary',()=>openPrivateStudentDialog(owner)));identityGrid.append(identity,assessment,actions);identityGrid.dataset.studentPane='overview';el.append(managedStudentShortcuts(owner,epoch),identityGrid);const overview=make('section','card student-inline-overview');overview.dataset.owner=ident;overview.dataset.studentPane='learning';el.append(overview);paintLessonOverview(overview,data,bookings,ident,true);const garden=make('div');garden.dataset.studentPane='learning';const learningActions=make('div','student-detail-actions board-actions');learningActions.dataset.studentPane='learning';learningActions.append(studentDetailAction('All','Lesson Notes',()=>openAllStudentNotes(ident)),studentDetailAction('Student','Notes & Scraps',()=>openStudentLearning(ident,garden)));el.append(learningActions,garden);if(typeof studioNoteBoards==='function'){const shared=studioNoteBoards(ident);shared.dataset.studentPane='learning';el.append(shared)}renderTeacherGarden(garden,ident,epoch);const grid=make('div','admin-details-grid');const section=(title,pane)=>{let e=make('div','card');e.dataset.studentPane=pane;e.append(make('h3','',title));grid.append(e);return e};const history=section('수업 내역','lessons'),reservations=section('예정된 예약','booking'),pastBookings=section('Booking History','booking'),eventsCard=section('예약 변경 내역','booking'),passes=section('잔여 수강권','payments');const lessonActions=make('div','student-detail-actions board-actions');lessonActions.dataset.studentPane='lessons';lessonActions.append(studentDetailAction('Lesson','Materials',()=>openMaterials(ident)),studentDetailAction('All','Lesson Notes',()=>openAllStudentNotes(ident)),button('Add date note','secondary',()=>openAllStudentNotes(ident,true)));el.append(lessonActions);const purchases=make('div','card admin-purchases-card');purchases.dataset.studentPane='payments';purchases.append(make('h3','','충전 내역'));if(!local&&!config.review)purchases.append(button('영수증 내역','secondary',()=>openManualReceiptManager(owner)));grid.append(purchases);passes.append(button('수강권 조정','secondary',openPassAdjustment));const bookingActions=make('div','student-detail-actions board-actions');bookingActions.dataset.studentPane='booking';bookingActions.append(button('＋ 수동 예약','secondary',()=>selectStudentManagementTab('manual')));el.append(bookingActions);const eventsList=make('div'),eventsPager=make('div','journey-pager');eventsCard.append(eventsList,eventsPager);void renderManagedBookingEvents(eventsList,eventsPager,ident,epoch);let mine=bookings.filter(r=>r.student_id===ident);let future=mine.filter(isUpcomingLesson).sort(compareLessonStart);for(let r of future){let card=extraCard(adminBookingLine(r),r.status);if(adminCanChange(r)){let actions=make('div','admin-booking-actions');let cancel=button('취소','danger',async()=>{if(!confirm(r.pass_order?'Cancel this lesson and return one pass to the student?':'Cancel this lesson? No automatic cash refund will be issued.'))return;cancel.disabled=true;try{await applyAdminChange(r,'cancel');await refreshAdminChange()}catch(e){studioProblem(e.message);cancel.disabled=false}});actions.append(button('변경','secondary',()=>openAdminChange(r)),cancel);card.append(actions)}if(isConfirmedLesson(r))card.append(button('Lesson notes','secondary',()=>openCalendarNote(r)));if(r.lesson_mode==='online'&&adminCanChange(r))card.append(onlineMeetingAdmin(r));reservations.append(card)}if(!future.length)reservations.append(make('p','tiny','예정된 수업 예약이 없습니다.'));const past=mine.filter(r=>lessonHasEnded(r)||['cancelled','canceled','no_show','failed','expired'].includes(r.status)).sort(latestLessonFirst);for(const r of past){const status=({paid:'지난 수업',demo:'지난 수업',cancelled:'취소',canceled:'취소',no_show:'노쇼',failed:'실패',expired:'만료',pending:'미확정',processing:'처리 중',review:'확인 필요'})[r.status]||r.status;pastBookings.append(extraCard(adminBookingLine(r),status));}if(!past.length)pastBookings.append(make('p','tiny','지난 예약 또는 취소 기록이 없습니다.'));pageStudentCards(pastBookings);let active=orders.filter(activePass);for(let n of [...new Set(active.map(o=>Number(o.duration)))].sort((a,b)=>a-b)){let os=active.filter(o=>Number(o.duration)===n),left=os.reduce((a,o)=>a+Number(o.remaining),0),total=os.reduce((a,o)=>a+Number(o.quantity),0);passes.append(extraCard(n+' min · '+left+' / '+total+' remaining','Available passes: '+left))}if(!active.length)passes.append(make('p','tiny','충전한 수강권이 없습니다.'));for(const r of data.items.filter(r=>r.kind==='referral'&&r.owner===ident&&r.state==='pending')){passes.append(referralRewardButton(r,'Approve referral reward · +1 pass'))}let realOrders=orders.filter(o=>Number(o.amount)>0&&o.status!=='bank_pending');renderCompactStudentPurchases(purchases,realOrders);if(!local){const financial=make('section','card');purchases.append(financial);void renderStudentAccounting(financial,owner,epoch);}const grants=orders.filter(o=>Number(o.amount)===0&&['paid','demo'].includes(o.status));if(grants.length){const grantDetails=make('details');grantDetails.append(make('summary','','수동 발행 수강권 · 유효기간 관리'));const grantList=make('div');renderOrders(grantList,grants,true);grantDetails.append(grantList);passes.append(grantDetails)}let completed=mine.filter(r=>r.status==='no_show'||isCompletedLesson(r)).sort(latestLessonFirst);for(let r of completed){let note=data.items.find(n=>n.kind==='note'&&n.owner===ident&&n.booking===r.id),card=extraCard(adminBookingLine(r),'',note?.attachment);const content=card.querySelector('.extra-text');if(note){card.firstChild.textContent=adminBookingLine(r)+' · '+(note.title||defaultNoteTitle(owner.name,r.date));renderLessonBody(content,note)}else content.textContent='아직 수업 일지가 없습니다.';if(r.status==='no_show')card.firstChild.after(studentNoShowLabel(r));if(r.status!=='no_show'||note)card.append(button('Edit lesson notes','secondary',()=>openCalendarNote(r)));if(canMarkStudentNoShow(r))card.append(studentNoShowButton(r));history.append(card)}if(!completed.length)history.append(make('p','tiny','지난 수업이 없습니다.'));pageStudentCards(history);pageStudentCards(reservations);el.append(grid);const quick=make('div','student-quick-summary');quick.dataset.studentPane='overview';const goal=data.items.find(r=>r.kind==='learning_goal'&&r.owner===ident);const last=completed.find(r=>r.status!=='no_show');const next=future.find(isConfirmedLesson);quick.append(make('span','','잔여 수강권 '+active.reduce((n,o)=>n+Number(o.remaining),0)+'회'),make('span','','다음 수업 '+(next?next.date+' '+next.start:'—')),make('span','','최근 수업 '+(last?last.date:'—')),make('span','','학습 목표 '+(goal?.text||goal?.goal||'—')));identityGrid.after(quick);renderStudentGiftDetails($('#adminScheduleBelow'),ident,epoch)}
