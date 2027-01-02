const extrasKey='blissful-studio-workspace-v1';
function extraRows(){try{return JSON.parse(previewStore.getItem(extrasKey)||'[]')}catch{return []}}
function extraSave(rows){previewStore.setItem(extrasKey,JSON.stringify(rows))}
function extraPut(rows,kind,owner,payload,id){let r={...payload,kind,owner,id:id||crypto.randomUUID(),created:Date.now()/1000};extraSave([r,...rows.filter(x=>x.id!==r.id)]);return r}
function lessonEnded(owner,regular=false){return load().some(r=>r.student_id===owner&&isCompletedLesson(r)&&(!regular||allOrders().some(o=>o.id===r.pass_order&&o.amount>0&&[4,8].includes(o.quantity))))}
function localGrant(owner,n,q,reason){saveOrders([...allOrders(),{id:'grant_'+crypto.randomUUID(),student_id:owner,duration:n,quantity:q,remaining:q,amount:0,status:'demo',created:Date.now(),expires_at:null,validity_weeks:grantExpiryWeeks[n],validity_start_at:null,reason}])}
async function extraAction(x){if(['wait','withdraw'].includes(x.action))throw Error('Waiting list is no longer available.');if(!local){
 const result=await api('studio/action',x);
 if(x.action==='note'||x.action==='manual')notifyTeacherAttentionChanged();
 return result;
}
let owner=admin?x.owner:student?.id,rows=extraRows(),act=x.action;let target=localStudents().find(s=>s.id===owner);if(!target&&!(admin&&act==='moderate'&&String(owner||'').startsWith('guest_')))throw Error('Choose a student.');let mine=rows.filter(r=>r.owner===owner),old=mine.find(r=>r.id===x.id);if(act==='message')throw Error('Messaging is disabled.');else if(act==='historical_note'&&admin){const prior=x.booking?mine.find(r=>r.kind==='note'&&r.historical===true&&r.booking===x.booking):null;if(x.booking&&!prior)throw Error('Historical lesson not found.');if(!validHistoricalDate(x.lesson_date,x.lesson_start))throw Error('Choose a valid lesson date/time.');if(x.private_only&&prior&&!prior.private_only)throw Error('This lesson note is already shared with the student.');if(!x.private_only&&!StudioLessonNoteFields.hasContent(x)&&!prior?.attachment)throw Error('Enter lesson content or homework.');const key=prior?.booking||'historical_'+crypto.randomUUID();extraPut(rows,'note',owner,{booking:key,historical:true,private_only:!!x.private_only,student_name:target.name,lesson_date:x.lesson_date,lesson_start:x.lesson_start||'',title:x.title?.trim()||defaultNoteTitle(target.name,x.lesson_date),text:x.text,rich:x.rich,attachment:x.attachment||prior?.attachment,hw_previous:x.hw_previous||'',hw_today:x.hw_today||'',teaching_materials:x.teaching_materials??prior?.teaching_materials??''},prior?.id);const p=extraRows().find(r=>r.kind==='teacher_lesson_note'&&r.owner===owner&&r.booking===key);if(x.teacher_private?.trim())extraPut(extraRows(),'teacher_lesson_note',owner,{booking:key,text:x.teacher_private.trim(),updated:Date.now()/1000},p?.id);else if(p&&'teacher_private' in x)extraSave(extraRows().filter(r=>r.id!==p.id));return {ok:true,booking:key}}else if(act==='teacher_lesson_note'&&admin){if(!mine.some(r=>r.kind==='note'&&r.historical===true&&r.booking===x.booking)&&!load().some(r=>r.id===x.booking&&r.student_id===owner&&['paid','demo','no_show','cancelled'].includes(r.status)))throw Error('Choose a valid lesson.');let prior=mine.find(r=>r.kind==='teacher_lesson_note'&&r.booking===x.booking);if(x.text.trim())extraPut(rows,'teacher_lesson_note',owner,{booking:x.booking,text:x.text.trim(),updated:Date.now()/1000},prior?.id);else extraSave(rows.filter(r=>r.id!==prior?.id&&!(r.private_only&&r.owner===owner&&r.booking===x.booking)))}else if(act==='student_level_set'&&admin){if(!LEVELS.some(l=>l[0]===x.level)||typeof x.text!=='string'||x.text.length>4000)throw Error('Invalid level or note.');const old=currentStudentLevel({items:rows},owner);if(old===x.level&&!x.text.trim())throw Error('Choose a different level or enter an assessment note.');extraPut(rows,'teacher_level_history',owner,{level:x.level,previous_level:old,text:x.text.trim()})}else if(act==='profile_note_add'&&admin){if(typeof x.text!=='string'||!x.text.trim()||x.text.length>8000)throw Error('Enter a private note.');extraPut(rows,'teacher_profile_note',owner,{text:x.text.trim()})}else if(act==='profile_note_delete'&&admin){extraSave(rows.filter(r=>!(r.kind==='teacher_profile_note'&&r.owner===owner&&r.id===x.id)))}else if(act==='learning_goal_add'&&admin){if(!x.text.trim()||x.text.length>4000)throw Error('Enter a learning goal.');extraPut(rows,'learning_goal',owner,{text:x.text.trim()})}else if(act==='learning_goal_edit'&&admin){if(typeof x.text!=='string'||!x.text.trim()||x.text.length>4000||old?.kind!=='learning_goal')throw Error('Enter a valid learning goal.');extraSave(rows.map(r=>r.id===old.id?{...r,text:x.text.trim(),updated:Date.now()/1000}:r))}else if(act==='learning_goal_delete'&&admin){extraSave(rows.filter(r=>!(r.kind==='learning_goal'&&r.owner===owner&&r.id===x.id)))}else if(act==='note'&&admin){let prior=mine.find(r=>r.kind==='note'&&r.booking===x.booking);if(!load().some(r=>r.id===x.booking&&r.student_id===owner&&(isConfirmedLesson(r)||!!prior)))throw Error('Choose a lesson.');extraPut(rows,'note',owner,{booking:x.booking,title:x.title?.trim()||prior?.title||defaultNoteTitle(load().find(r=>r.id===x.booking)?.name,load().find(r=>r.id===x.booking)?.date),text:x.text,rich:x.rich,attachment:x.attachment||prior?.attachment,student_name:target.name,lesson_date:load().find(r=>r.id===x.booking)?.date,hw_previous:x.hw_previous??prior?.hw_previous??'',hw_today:x.hw_today??prior?.hw_today??'',teaching_materials:x.teaching_materials??prior?.teaching_materials??''},prior?.id);if('teacher_private' in x)await extraAction({action:'teacher_lesson_note',owner,booking:x.booking,text:x.teacher_private})}else if(act==='manual'&&admin||act==='wait'&&!admin){let a=hours(x.date),t=mins(x.start),n=+x.duration;if(![25,50,100].includes(n)||t<a[0]||t+n>a[1]||(t-a[0])%30||seoulLessonMillis(x.date,x.start)<=Date.now()||x.date>dateKey(homeLimit()))throw Error('Choose a valid future slot.');let free=available(x.date,n,load(),0).includes(x.start);if(act==='wait'){if(free)throw Error('This slot is available. Book it directly.');if(mine.some(r=>r.kind==='wait'&&r.date===x.date&&r.start===x.start&&r.duration===n))throw Error('Already waiting.');extraPut(rows,'wait',owner,{date:x.date,start:x.start,duration:n,state:'waiting'})}else{if(!free)throw Error('Slot unavailable.');let orders=allOrders(),alloc=x.without_pass?[]:localDebit(orders,owner,n,seoulLessonMillis(x.date,x.start)+n*60000);saveOrders(orders);save([...load(),{id:'lesson_'+crypto.randomUUID(),student_id:owner,pass_order:alloc[0]?.[0]||null,pass_allocations:alloc,date:x.date,start:x.start,end:hm(t+n),duration:n,amount:0,name:target.name,email:target.email,phone:target.phone,focus:'Studio booking',status:'demo',lesson_mode:x.lesson_mode||'in_person',lesson_location:x.lesson_mode==='online'?'online':locationForDate(x.date,x.lesson_location),created:Date.now()}])}}else if(act==='adjust'&&admin){let n=+x.duration,q=+x.delta;if(!Number.isInteger(q*2)||!q||Math.abs(q)>100 )throw Error('Enter a valid adjustment.');if(q>0)localGrant(owner,n,q,String(x.reason||'').trim()||'Manual pass adjustment');else{let orders=allOrders(),os=orders.filter(o=>o.student_id===owner&&o.duration===n&&activePass(o));if(os.reduce((a,o)=>a+o.remaining,0)<-q)throw Error('Not enough passes.');let left=-q;for(let o of os){let take=Math.min(left,o.remaining);o.remaining-=take;left-=take}saveOrders(orders)}extraPut(rows,'adjust',owner,{duration:n,delta:q,reason:x.reason})}else if(act==='referral'&&!admin){let raw=String(x.code||'').trim(),ref=localStudents().find(s=>s.id===raw||previewReferralCode(s.id)===raw.toUpperCase());if(!ref||ref.id===owner||mine.some(r=>r.kind==='referral'))throw Error('Invalid code or already submitted.');extraPut(rows,'referral',owner,{referrer:ref.id,state:'pending'})}else if(act==='reward'&&admin){if(old?.kind!=='referral'||old.state!=='pending'||!lessonEnded(owner,true))throw Error('Referred member must finish a regular bundle lesson.');localGrant(old.referrer,50,1,'Referral reward');extraPut(rows,'referral',owner,{referrer:old.referrer,state:'approved'},old.id)}else if(act==='review'&&!admin){if(!lessonEnded(owner))throw Error('Complete a lesson first.');let prior=mine.find(r=>r.kind==='review');extraPut(rows,'review',owner,{rating:+x.rating,text:x.text,state:'pending'},prior?.id)}else if(act==='moderate'&&admin&&old?.kind==='review'){extraPut(rows,'review',owner,{rating:old.rating,text:old.text,state:x.state,anonymous:!!old.anonymous},old.id)}else if(act==='withdraw'&&!admin&&old?.kind==='wait'){extraSave(rows.filter(r=>r.id!==old.id))}else throw Error('Not permitted.');return {ok:true}}
function previewReferralCode(id){if(!id)return null;let clean=String(id).replace(/[^a-zA-Z0-9]/g,'').toUpperCase();for(let n=8;n<=clean.length;n++){let code=clean.slice(0,n);if(!localStudents().some(s=>s.id!==id&&String(s.id).replace(/[^a-zA-Z0-9]/g,'').toUpperCase().startsWith(code)))return code;}return id;}
function profileRequest(owner){
 return {noStore:true,headers:{'X-Studio-Scope':'profile','X-Studio-Owner':encodeURIComponent(owner)}};
}
async function loadTeacherBookings(withLessonNotes=false,owner=''){
 if(!local){
  if(owner)return (await api('admin/records',undefined,'GET',profileRequest(owner))).records;
  const data=withLessonNotes?await api('admin/records?lesson_notes=1',undefined,'GET',{noStore:true}):await api('admin/records');
  return data.records;
 }
 const rows=load();
 if(!withLessonNotes)return rows;
 // Offline preview has no server to project note flags.
 const key=(owner,id)=>JSON.stringify([owner,id]);
 const notes=new Set(extraRows().filter(r=>r.kind==='note').map(r=>key(r.owner,r.booking)));
 return rows.map(r=>({...r,lesson_note_status:notes.has(key(r.student_id,r.id))?'written':isCompletedLesson(r)?'unwritten':null}));
}
function loadTeacherLessonData(owner=''){
 return Promise.all([workspace(owner?'profile':'classroom',owner),loadTeacherBookings(true,owner)]);
}
async function workspace(scope='',owner=''){
 if(!local){
  const headers={'X-Studio-Attachments':'deferred'};
  if(scope)headers['X-Studio-Scope']=scope;
  if(owner)headers['X-Studio-Owner']=encodeURIComponent(owner);
  return api('studio/workspace',null,'GET',{headers});
 }
 let items=extraRows().filter(r=>!['message','wait','note_question'].includes(r.kind)&&(admin?!['vocab','scrap','lesson_annotation'].includes(r.kind):r.owner===student?.id&&!r.private_only&&!['teacher_lesson_note','learning_goal','teacher_profile_note','teacher_level_history'].includes(r.kind)));return {items,students:admin?localStudents().map(s=>({id:s.id,name:s.name,email:s.email,phone:s.phone,created:s.created,birth_date:s.birth_date,username:s.username,nickname:s.nickname,english_first_name:s.english_first_name,english_last_name:s.english_last_name,english_middle_initial:s.english_middle_initial,public_id:localPublicId(s.id),avatar:s.avatar,enrollment_status:s.enrollment_status||'active'})):[],adjustments:items.filter(r=>r.kind==='adjust'),code:previewReferralCode(student?.id)}}
// One download button per file.
function attachButton(attachment,area='other',reference=null){
 const buttons=attachmentList(attachment,reference).map(file=>downloadAttachmentButton(file,area));
 if(buttons.length===1)return buttons[0];
 const row=make('div','board-actions attachment-downloads');row.append(...buttons);return row;
}
function downloadAttachmentButton(a,area){return button('Download '+a.name,'secondary',async e=>{
 const control=e.currentTarget,identity=qaIdentity();control.disabled=true;
 let bytes;
 try{bytes=await attachmentBytes(a)}
 catch(err){if(control.isConnected)centerNotice(err.message);return}
 finally{control.disabled=false}
 if(identity!==qaIdentity())return;
 downloadStudioBlob(new Blob([bytes],{type:'application/octet-stream'}),a.name);
 if(!local&&!admin&&!config.review)window.blissfulAnalytics?.download(a.name,area);
})}
function formData(f){return Object.fromEntries(new FormData(f).entries())}
// A roster lookup is independent of the active page. Only the student directory
// should rely on its selection; lesson editors have their own explicit owner.
function rosterStudent(data,owner){
 return owner&&data?.students?.find(s=>s.id===owner)||null;
}
function inStudentDirectory(){
 return currentStudioView==='extras'&&qaIdentity()==='teacher';
}
function currentManagedStudent(){
 return inStudentDirectory()?rosterStudent(extraData,extraOwner):null;
}
function isManagedStudent(owner,epoch=studentDirectoryEpoch){
 return !!owner&&epoch===studentDirectoryEpoch&&currentManagedStudent()?.id===owner;
}
function openManagedStudent(owner,tab){
 if(!owner||qaIdentity()!=='teacher'||view('extras',false,{studentOwner:owner})===false)return false;
 // Navigation sets the requested ID synchronously, before the roster arrives.
 if(!inStudentDirectory()||extraOwner!==owner)return false;
 if(tab)selectStudentManagementTab(tab);
 return true;
}

const reselectStudentMessage='학생 목록에서 학생을 다시 선택해 주세요.';
function openPassAdjustment(){
 const target=currentManagedStudent(),form=$('#adjustForm');
 if(!target){
  setStudioNotice($('#extraStatus'),reselectStudentMessage,'error');
  return;
 }
 if(form.dataset.saving){
  setStudioNotice($('#extraStatus'),'앞서 요청한 수강권 조정 결과를 확인하고 있습니다.');
  return;
 }
 // Mount the optional classification only in the adjustment flow.
 if(!form.elements.financial_state)form.elements.delta.closest('label').insertAdjacentHTML('afterend', `<label class="full" id="adjustFinancialState">Payment status (optional)<select name="financial_state"><option value="unreviewed">Review in Accounting</option><option value="pending">Payment pending</option><option value="complimentary">Free / compensation</option><option value="adjustment">Administrative adjustment</option></select></label>`);
 // Derive both the label and the submitted ID from this single roster entry.
 form.reset();
 const state=form.elements.financial_state,delta=form.elements.delta;
 const syncState=()=>{state.disabled=Number(delta.value)<=0;const label=state.closest('label');label.hidden=state.disabled;label.style.display=state.disabled?'none':''};
 delta.oninput=syncState;syncState();
 form.dataset.owner=target.id;
 $('#adminPassAdjustOwner').textContent='Student: '+teacherStudentName(target,extraData.students);
 form.elements.message.closest('label').hidden=!!target.invited_pending||target.id.startsWith('trial');
 setStudioNotice($('#adminPassAdjustStatus'));
 const duration=$('#manualForm').elements.duration.value;
 if(duration)form.elements.duration.value=duration;
 showStudioViewDialog($('#adminPassAdjustDialog'));
}

function wireExtraForm(id,action,after){
 const f=$('#'+id),adjusting=action==='adjust';
 f.onsubmit=async e=>{
  e.preventDefault();
  if(f.dataset.saving)return;
  const unlock=action==='note'?lockLessonNoteActions(f):()=>{};
  const dialog=adjusting?$('#adminPassAdjustDialog'):null;
  const status=$('#'+(id==='referralForm'?'referralStatus':adjusting?'adminPassAdjustStatus':'extraStatus'));
  const submit=f.querySelector('button[type="submit"]');
  let current=()=>true;
  if(action!=='note')f.dataset.saving='1';
  submit.disabled=true;
  try{
   const x=formData(f);
   x.action=action;
   if(action!=='referral'){
    const target=currentManagedStudent();
    if(!target||target.id!==f.dataset.owner||(adjusting&&!dialog.open)){
     throw Error(reselectStudentMessage);
    }
    x.owner=target.id;
   }
   if(action==='manual'){
    Object.assign(x,locationSelection(x.lesson_mode));
    x.without_pass=manualWithoutPass(currentManagedStudent(),Number(x.duration));
    if(!x.start||!x.date)throw Error('날짜와 예약 가능 시간을 선택해 주세요.');
   }
   if(action==='note'||action==='manual'){
    const epoch=studentDirectoryEpoch;
    current=()=>isManagedStudent(x.owner,epoch)&&f.dataset.owner===x.owner&&
     (action!=='note'||f.elements.booking.value===x.booking);
   }
   delete x.attachment;
   const files=f.elements.attachment?attachmentField(f.elements.attachment):null;
   if(files)Object.assign(x,await files.collect());
   if(!current())return;
   if(action==='note'){
    delete x.teacher_private;
    Object.assign(x,noteDraftSnapshot(f));
    const shared=!!extraData?.items.some(n=>n.kind==='note'&&n.owner===x.owner&&n.booking===x.booking);
    if(x.booking&&onlyPrivateNote(f,x,files,shared)){
     await savePrivateNoteOnly(f,x.owner,x.booking,f.elements.teacher_private.value);
     if(!current())return;
     setStudioNotice(status);studioToast('Private note를 저장했어요');
     await refreshInlineLessonOverview(x.owner);
     if(e.submitter?.value==='exit'&&current())await openAllStudentNotes(x.owner);
     return;
    }
    if(!StudioLessonNoteFields.hasContent(x)&&!files.count())throw Error('수업 내용, 교재, 숙제 또는 비공개 메모를 입력해 주세요.');
    await pauseNoteDraft(f);
    if(!current())return;
   }
   if(adjusting)setStudioNotice(status,'수강권 조정 결과를 확인하고 있습니다.');
   const saved=await extraAction(x);
   if(!current())return;
   if(action==='note'){
    forgetNoteDraft(f);
    if('teacher_private' in x)f.dataset.privateSaved=x.teacher_private;
    files.set(saved&&'attachment' in saved?saved.attachment:x.attachment);
    setLessonNoteEmailTarget(f,()=>({owner:x.owner,booking:x.booking}));
    setStudioNotice(status);studioToast('저장했어요');
    if(e.submitter?.value==='exit'){await openAllStudentNotes(x.owner);return}
    beginNoteDraft(f,x.owner,x.booking);
    await refreshInlineLessonOverview(x.owner);
    return;
   }
   f.reset();
   if(adjusting){
    dialog.close();
    if(x.message.trim())notifyTeacherAttentionChanged();
    if(!isManagedStudent(x.owner))return;
    setStudioNotice($('#extraStatus'),x.message.trim()?'수강권을 조정하고 메시지를 보냈습니다.':'수강권이 조정되었습니다.','success');
    // Release the submit lock once the write is acknowledged, even if refreshing is slow.
    return after().catch(()=>{
     if(isManagedStudent(x.owner))setStudioNotice($('#extraStatus'),'수강권 조정은 완료됐지만 잔액을 불러오지 못했습니다. 새로고침해 주세요.','error');
    });
   }
   setStudioNotice(status,'Saved successfully.','success');
   if(action==='manual'){
    try{await after()}catch{
     if(isManagedStudent(x.owner))setStudioNotice(status,'예약은 완료됐지만 내역을 불러오지 못했습니다. 새로고침해 주세요.','error');
    }
   }else await after();
  }catch(err){
   if(!current())return;
   if(action==='note')resumeNoteDraft(f);
   // The draft panel already explains the conflict beside its two choices.
   if(err.draftConflict){setStudioNotice(status);return}
   const closed=adjusting&&!dialog.open;
   if(closed&&!isManagedStudent(f.dataset.owner))return;
   const missing=adjusting&&err.message==='Choose a student.';
   setStudioNotice(closed?$('#extraStatus'):status,missing?reselectStudentMessage:err.message||'Could not save.','error');
  }finally{
   if(action!=='note')delete f.dataset.saving;
   submit.disabled=action==='manual'?!f.elements.start.value:action==='note'&&!f.elements.booking.value;
   unlock();
   if(action==='note')refreshLessonNoteEmailButton(f);
  }
 };
}
function extraCard(text,details,attachment,rich){let r=make('div','card extra-item'),body=make('div','extra-text');renderRich(body,details,rich);r.append(make('b','',text),body);if(attachment)r.append(attachButton(attachment));return r}
let extraOwner='',extraData=null,extraLessonBookings=[],studentDirectoryPage=1,studentDirectoryEpoch=0;
function resetManualSelection(){
 manualSeq++;
 manualOrderRows=[];
 const form=$('#manualForm');
 delete form.dataset.owner;
 form.elements.start.value='';
 form.querySelector('button[type=submit]').disabled=true;
 $('#manualSlots').replaceChildren();
 $('#manualDurations').replaceChildren();
 $('#manualSlotHint').textContent='학생과 예약 가능 시간을 불러오는 중…';
 $('#manualOwner').textContent='학생 정보 확인 중…';
}

let followingStudentDirectory=false;
function followStudentDirectory(){
 if(followingStudentDirectory||local)return;
 followingStudentDirectory=true;
 followStudentRoster(()=>followingStudentDirectory=inStudentDirectory()&&!extraOwner&&!!extraData,students=>{
  // Do not replace a level menu while it is in use; the next check applies the change.
  if($('#adminStudentList').contains(document.activeElement))return false;
  extraData.students=students;renderAdminStudentList(extraData);
 });
}

async function loadExtras(){
 if(!inStudentDirectory())return;
 const epoch=++studentDirectoryEpoch,requested=extraOwner;
 const current=()=>inStudentDirectory()&&epoch===studentDirectoryEpoch&&requested===extraOwner;
 resetManualSelection();
 const el=$('#extraContent');
 try{
  const data=await workspace(requested?'profile':'directory',requested);
  if(!current())return;
  extraData=data;
  const target=currentManagedStudent();
  el.replaceChildren();
  $('#extraTitle').textContent='Students';
  $('#extraTeacher').classList.remove('hidden');
  $('#extraStudentTools').classList.add('hidden');
  if(!target){
   if(requested)setStudioNotice($('#extraStatus'),reselectStudentMessage,'error');
   extraOwner='';
   extraLessonBookings=[];
   $('#extraTeacherForms').classList.add('hidden');
   $('#adminScheduleBelow').replaceChildren();
   $('#adminStudentDetails').replaceChildren();
   setStudentDirectoryMode();
   renderAdminStudentList(data);
   followStudentDirectory();
   return;
  }
  setStudentDirectoryMode();
  const [bookings,orders]=await Promise.all([
   loadTeacherBookings(false,target.id),
   local?allOrders():api('admin/passes',undefined,'GET',profileRequest(target.id)).then(r=>r.orders)
  ]);
  if(!isManagedStudent(target.id,epoch))return;
  renderAdminStudentDetails(data,target,bookings,orders.filter(o=>o.student_id===target.id),epoch);
  $('#extraTeacherForms').classList.remove('hidden');
  extraLessonBookings=bookings;
  const choices=$('#noteBooking');
  choices.replaceChildren();
  for(const r of bookings.filter(r=>r.student_id===target.id&&isConfirmedLesson(r)).sort(latestLessonFirst)){
   choices.append(new Option(r.date+' · '+r.start+' · '+r.duration+' min',r.id));
  }
  $('#noteForm').querySelector('button[type=submit]').disabled=!choices.options.length;
  fillNoteEditor();
  void refreshManualSlots();
  renderStudentRecords(el,data,target.id);
 }catch(error){
  if(current())throw error;
 }
}

function referralRewardButton(row,label){
 const approve=button(label,'secondary',async()=>{
  if(approve.disabled||!isManagedStudent(row.owner))return;
  approve.disabled=true;
  try{
   await extraAction({action:'reward',owner:row.owner,id:row.id});
   if(isManagedStudent(row.owner))await loadExtras();
  }catch(error){
   if(isManagedStudent(row.owner))setStudioNotice($('#extraStatus'),error.message,'error');
   approve.disabled=false;
  }
 });
 return approve;
}

function renderStudentRecords(el,data,owner){
 const items=data.items.filter(r=>r.owner===owner);
 for(const [kind,title] of [['note','Lesson notes'],['referral','Referral rewards']]){
  el.append(make('h3','',title));
  const list=items.filter(r=>r.kind===kind);
  if(!list.length)el.append(make('p','tiny','No entries yet.'));
  for(const r of list){
   const referral=kind==='referral';
   const fallback=r.state==='approved'?'Reward granted':'Awaiting qualifying lesson and approval';
   const card=extraCard(referral?'Referral · '+r.state:'Lesson note',r.text||(referral?fallback:''),r.attachment);
   if(referral&&r.state==='pending')card.append(referralRewardButton(r,'Approve free 50-min pass'));
   el.append(card);
  }
 }
 el.append(make('h3','','Pass adjustment log'));
 for(const r of data.adjustments.filter(r=>r.student_id===owner||r.owner===owner)){
  el.append(extraCard((r.delta>0?'+':'')+r.delta+' · '+r.duration+' min',r.reason));
 }
}
function defaultNoteTitle(name,date){const raw=String(date||'').slice(0,10),match=/^(\d{4})-(\d{2})-(\d{2})$/.exec(raw),months=['January','February','March','April','May','June','July','August','September','October','November','December'];const formatted=match&&months[Number(match[2])-1]?months[Number(match[2])-1]+' '+Number(match[3])+', '+match[1]:raw;return (name||'Student')+(formatted?' · '+formatted:'')}
function fillNoteEditor(){
 const target=currentManagedStudent();
 if(!target)return;
 const f=$('#noteForm'),name=target.name,choice=$('#noteBooking'),date=choice.selectedOptions[0]?.textContent||'';
 const n=extraData.items.find(r=>r.kind==='note'&&r.owner===target.id&&r.booking===choice.value);
 f.dataset.owner=target.id;
 detachNoteDraft(f);f.elements.title.value=n?.title||defaultNoteTitle(name,date);setRichEditor(f,n?.text||'',n?.rich);fillLessonFields(f,n,extraData,target.id,choice.value,name,date,extraLessonBookings);attachmentField(f.elements.attachment).set(n?.attachment);setLessonNoteEmailTarget(f,()=>n?{owner:n.owner,booking:n.booking}:null);f.querySelector('[data-note-list]').onclick=()=>openAllStudentNotes(target.id);beginNoteDraft(f,target.id,choice.value);}
