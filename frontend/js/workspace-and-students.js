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
async function loadTeacherBookings(withLessonNotes=false){
 if(!local){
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
function loadTeacherLessonData(){
 return Promise.all([workspace(),loadTeacherBookings()]);
}
async function workspace(){if(!local)return api('studio/workspace',null,'GET',{headers:{'X-Studio-Attachments':'deferred'}});let items=extraRows().filter(r=>!['message','wait','note_question'].includes(r.kind)&&(admin?!['vocab','scrap','lesson_annotation'].includes(r.kind):r.owner===student?.id&&!r.private_only&&!['teacher_lesson_note','learning_goal','teacher_profile_note','teacher_level_history'].includes(r.kind)));return {items,students:admin?localStudents().map(s=>({id:s.id,name:s.name,email:s.email,phone:s.phone,created:s.created,birth_date:s.birth_date,username:s.username,nickname:s.nickname,english_first_name:s.english_first_name,english_last_name:s.english_last_name,english_middle_initial:s.english_middle_initial,public_id:localPublicId(s.id),avatar:s.avatar,enrollment_status:s.enrollment_status||'active'})):[],adjustments:items.filter(r=>r.kind==='adjust'),code:previewReferralCode(student?.id)}}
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
 // Derive both the label and the submitted ID from this single roster entry.
 form.reset();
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
  const data=await workspace();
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
   loadTeacherBookings(),
   local?allOrders():api('admin/passes').then(r=>r.orders)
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
// Note identifiers stay in the signed-in page. A cold link opens the list.
// History keeps only a random key, so Back returns from the homework to its note.
const studentNoteViews=new Set(['studentNotePage','studentHomeworkPage']),lessonVisits=new Map();
function rememberLesson(lesson){
 for(const [key,visit] of lessonVisits)if(visit.lesson===lesson)return {lesson:key};
 const key=Math.random().toString(36).slice(2);
 lessonVisits.set(key,{owner:student.id,lesson});return {lesson:key};
}
function recallLesson(){
 const visit=lessonVisits.get(history.state?.lesson);
 return visit&&visit.owner===student?.id?visit.lesson:undefined;
}
let activeStudentNote=null;
function clearStudentNote(){
 const note=activeStudentNote;
 if(!note)return;
 activeStudentNote=null;
 note.writer?.dispose();
 disposeInlineStudy(note.body);note.body.replaceChildren();$('#homeworkNoteToggle').hidden=true;
}
async function finishStudentHomework(){
 const note=activeStudentNote,writer=note?.writer;
 if(!writer?.pending())return true;
 if(note.leaving||writer.busy())return false;
 note.leaving=true;
 try{
  const saved=await writer.settle();
  if(activeStudentNote!==note||!canViewMyNotes()||student.id!==note.owner)return false;
  if(!saved){
   if(!confirm('숙제가 저장되지 않았습니다. 닫을까요?'))return false;
   writer.dispose();note.writer=null;
  }
  return true;
 }finally{note.leaving=false}
}
window.addEventListener('beforeunload',event=>{
 if(activeStudentNote?.writer?.pending()){event.preventDefault();event.returnValue=''}
});
function showLessonNote(id,lessonDate='',options={}){
 if(!canViewMyNotes())return;
 const homework=options.homework&&canUseVocabulary()&&!local&&!config.review;
 view(homework?'studentHomeworkPage':'studentNotePage',false,{lesson:{id,lessonDate,options}});
}
async function loadStudentNote({id,lessonDate,options},homework=false){
 const owner=student.id,el=homework?$('#studentHomeworkBody'):$('#lessonNoteBody');
 const note=activeStudentNote={owner,url:location.href,state:history.state,body:el,fromNotebook:!!options.studentEdit};
 const current=()=>note===activeStudentNote&&student?.id===owner&&canViewMyNotes();
 el.textContent='수업일지를 불러오는 중입니다.';
 try{
  const data=await workspace();
  if(!current())return;
  const r=data.items.find(x=>x.kind==='note'&&x.owner===owner&&(options.noteId?x.id===options.noteId:x.booking===id));
  if(!r){el.textContent='아직 등록된 수업일지가 없습니다.';return}
  const related=kind=>data.items.find(x=>x.kind===kind&&x.note_id===r.id&&x.owner===owner);
  const lesson={...r,student_name:r.student_name||student.name,lesson_date:r.lesson_date||lessonDate};
  if(homework){el.replaceChildren(homeworkAvailable(lesson)?studentHomeworkWorkspace(lesson):make('p','','등록된 숙제가 없어요.'));return}
  el.replaceChildren(noteWithQuestions(lesson,'Lesson Notes',related('lesson_annotation'),related('student_lesson_note_edit'),options));
  // Opened from My Notebook: go straight to the student's own version.
  if(options.studentEdit)requestAnimationFrame(()=>{if(current())el.querySelector('.student-lesson-edit')?.scrollIntoView({block:'start',behavior:'instant'})});
 }catch(error){if(current())el.textContent=error.message}
}
$('#extraNav').onclick=()=>view('extras');$('#noteBooking').onchange=fillNoteEditor;$('#noteClose').onclick=()=>view('myLessons',false,{learningTab:activeStudentNote?.fromNotebook?'vocab':'lessons'});
for(let [id,act] of [['noteForm','note'],['manualForm','manual'],['adjustForm','adjust']])wireExtraForm(id,act,loadExtras);
wireExtraForm('referralForm','referral',loadStudentTools);
async function loadStudentTools(){if(!student||admin)return;const owner=student.id,data=await workspace();if(student?.id!==owner||admin)return;$('#refCode').textContent=data.code||'';let f=$('#referralEntries');f.replaceChildren();const rows=data.items.filter(r=>r.owner===owner&&r.kind==='referral');if(!rows.length)f.append(make('p','tiny','아직 등록한 추천 코드가 없어요.'));for(const r of rows)f.append(extraCard('친구 추천 · '+(r.state==='approved'?'완료':'확인 중'),r.state==='approved'?'추천인에게 수강권이 지급됐어요.':'정규 수업 1회 완료 후 승인되면 추천인에게 수강권이 지급돼요.'));}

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
 $('#guestTrialHelp').textContent=verify?'휴대폰 인증번호는 5분 동안 유효합니다.':'기존 구매내역 조회는 본인 확인 또는 고객센터 문의가 필요합니다.';
 $('#guestSmsVerify').textContent=recover?'인증 후 확인하기'
  :verify?'인증 후 신청하기':'신청하기';
 $('#guestHistoryPrompt').textContent=recover?'새로운 체험 수업을 신청하시나요?':'이미 체험 수업을 구매하셨나요?';
 $('#guestTrialPage .guest-trial-history-option').toggleAttribute('data-web-purchase',recover);
 $('#guestHistoryOpen').textContent=recover?'체험 신청':'충전 내역';
 $('#guestSmsStatus').textContent=local?'':recover
  ?(config.guestTrialSmsRecovery?'':'문자 인증 조회는 고객센터로 문의해 주세요.')
  :(config.guestTrialEnabled?'':'체험 수업 신청은 고객센터로 문의해 주세요.');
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
 if(local||!config.guestTrialSmsRecovery){status.textContent='문자 인증 조회는 고객센터로 문의해 주세요.';return}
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
 if(lookup?!config.guestTrialSmsRecovery:!config.guestTrialEnabled){status.textContent='고객센터로 문의해 주세요.';return}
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


function studentAvatarName(person){return String(person?.english_first_name||person?.nickname||'').trim()||String(person?.public_id||person?.username||'').trim()||'Student';}
function renderAvatar(){
 window.StudioCompactNavigation?.setAvatar?.(student?.avatar);
 for(const el of [$('#profileAvatar'),$('#favbreadAvatar')])if(el)paintMyAvatar(el);
}
function paintMyAvatar(el){
 el.replaceChildren();
 el.style.backgroundColor=el.style.color='';
 if(!student)return;
 if(student.avatar&&/^data:image\/jpeg;base64,[A-Za-z0-9+/=]+$/.test(student.avatar)){
  const img=make('img');img.src=student.avatar;img.alt='내 프로필 사진';el.append(img);
 }else fallbackAvatar(el,studentAvatarName(student));
}
async function saveAvatar(photo,owner){
 if(!owner||student?.id!==owner)return;
 if(local){
  const rows=localStudents(),r=rows.find(x=>x.id===owner);
  if(!r)throw Error('다시 로그인해 주세요.');
  r.avatar=photo;setLocalStudents(rows);student=safeStudent(r);
 }else{
  const data=await api('student/avatar',{avatar:photo});
  if(student?.id!==owner)return;
  if(data.student?.id!==owner)throw Error('다시 로그인해 주세요.');
  student=data.student;
 }
 renderAvatar();
 $('#avatarStatus').textContent=photo?'사진을 저장했습니다.':'사진을 삭제했습니다.';
}

const profilePhotos=(()=>{
 const trigger=$('#profilePhotoEdit'),editor=$('#profilePhotoEditor'),picker=$('#avatarFile');
 const choose=$('#avatarChoose'),remove=$('#avatarRemove'),sample=$('#avatarSample');
 const save=$('#avatarSave'),erase=$('#avatarDelete'),cancel=$('#avatarCancel'),error=$('#avatarError');
 let owner=null,version=0,saving=false;
 function show(step){
  const preview=step==='preview',confirm=step==='confirm';
  $('#avatarTitle').textContent=preview?'사진 미리보기':confirm?'사진 삭제':'프로필 사진';
  $('#avatarChooser').hidden=preview||confirm;
  $('#avatarPreview').hidden=!preview;
  $('#avatarConfirmation').hidden=!confirm;
  remove.hidden=!student?.avatar;
  choose.querySelector('span').textContent=student?.avatar?'사진 변경':'사진 선택';
  error.textContent='';
  (preview?save:confirm?cancel:choose).focus({preventScroll:true});
 }
 function close(restore=false){
  if(editor.hidden)return;
  version++;owner=null;
  picker.value='';sample.removeAttribute('src');error.textContent='';
  editor.hidden=true;trigger.setAttribute('aria-expanded','false');
  if(restore)trigger.focus({preventScroll:true});
 }
 function toggle(){
  if(!editor.hidden)return close(true);
  if(!student?.id||saving)return;
  owner=student.id;save.disabled=remove.disabled=false;
  $('#avatarStatus').textContent='';
  editor.hidden=false;trigger.setAttribute('aria-expanded','true');
  show('choose');
 }
 function current(id){return id===version&&owner!==null&&student?.id===owner}
 picker.onchange=async()=>{
  const [file]=StudioPhoto.takeFiles(picker);
  if(!file||saving||!current(version))return;
  const id=++version;
  save.disabled=remove.disabled=true;error.textContent='';
  try{
   const photo=await prepareAvatar(file);
   if(!current(id))return;
   sample.src=photo;save.disabled=false;show('preview');
  }catch(e){
   if(current(id))error.textContent=e.message;
  }finally{
   if(id===version)save.disabled=remove.disabled=false;
  }
 };
 async function submit(photo){
  if(saving||!current(version))return;
  const id=version;
  saving=true;
  trigger.setAttribute('aria-busy','true');
  const action=photo?save:erase;
  const label=action.textContent;
  action.textContent=photo?'저장 중…':'삭제 중…';
  for(const button of editor.querySelectorAll('button:not(#avatarClose)'))button.disabled=true;
  error.textContent='';
  try{
   await saveAvatar(photo,owner);
   if(current(id))close(true);
  }catch(e){
   if(current(id))error.textContent=e.message;
  }finally{
   saving=false;action.textContent=label;
   trigger.removeAttribute('aria-busy');
   for(const button of editor.querySelectorAll('button'))button.disabled=false;
  }
 }
 choose.onclick=$('#avatarReselect').onclick=()=>picker.click();
 save.onclick=()=>{if(sample.hasAttribute('src'))return submit(sample.src)};
 remove.onclick=()=>show('confirm');
 cancel.onclick=()=>show('choose');
 erase.onclick=()=>submit(null);
 $('#avatarClose').onclick=()=>close(true);
 function dismiss(event){
  if(!editor.hidden&&!editor.contains(event.target)&&!trigger.contains(event.target))close();
 }
 document.addEventListener('pointerdown',dismiss);
 document.addEventListener('focusin',dismiss);
 document.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&!editor.hidden){event.preventDefault();close(true)}
 });
 return {toggle,close};
})();
let reviewPage=1,publishedReviewItems=[],reviewLoadEpoch=0,reviewSubmitBusy=false;
function renderPublishedReviews(){const el=$('#reviewBoardList'),nav=$('#reviewPager'),batch=studioListPage(publishedReviewItems,reviewPage,5);reviewPage=batch.page;el.replaceChildren();$('#reviewCount').textContent='총 '+publishedReviewItems.length+'개';if(!publishedReviewItems.length)el.append(make('p','tiny','아직 공개된 후기가 없습니다.'));for(const r of batch.items){const card=extraCard('★'.repeat(r.rating),r.text),identity=make('div','tiny',r.anonymous||String(r.owner||'').startsWith('guest_')?'익명 방문자 · 수강 여부 미확인':'수강 인증 회원');card.insertBefore(identity,card.firstChild);if(r.gift_notice)card.append(make('p','tiny',r.gift_notice));el.append(card)}studioPager(nav,batch,p=>{reviewPage=p;renderPublishedReviews()})}
function syncReviewForm(){const blocked=!!config.review||!student||local;$('#reviewWrite').classList.toggle('hidden',!!admin);$('#reviewForm').querySelectorAll('select,textarea,button').forEach(el=>el.disabled=true);$('#reviewForm').classList.add('hidden');$('#reviewOwn').replaceChildren();$('#reviewSummary').textContent='';$('#reviewSummary').classList.add('hidden');$('#reviewModeHint').classList.toggle('hidden',!config.review);$('#reviewIdentityHint').textContent=student?'후기는 이름을 공개하지 않고 수강 인증 회원으로 표시됩니다.':'로그인 후 완료한 수업의 후기를 남겨주세요.';if(blocked)$('#reviewOwn').textContent=local?'실제 서버에서 수업별 후기와 기프티콘 관리를 이용해 주세요.':!student?'로그인이 필요합니다.':'';}
const giftLabels={approved:'음료 선택 대기',selected:'발송 대기',sent:'발송 완료',received:'수신 확인',expired:'선택기간 만료'};
function giftStateText(g){return giftLabels[g.status]||g.status}
function giftDate(t){return t?seoulTimestamp(t):'기록 없음'}
function giftHistoryCard(g){const c=make('div','extra-item');c.append(make('h3','',(g.drink||'음료 미선택')+' · '+giftStateText(g)),make('p','tiny','승인: '+giftDate(g.approved_at)),make('p','tiny','발송: '+giftDate(g.sent_at)+' · 수신 확인: '+giftDate(g.received_at)));if(g.selection_expires&&g.status==='approved')c.append(make('p','tiny','선택 기한: '+giftDate(g.selection_expires)));if(g.use_expires)c.append(make('p','tiny','사용기한: '+g.use_expires));if(g.reference)c.append(make('p','tiny','발송 참조: '+g.reference));return c}
function renderGiftQueue(rows){const q=$('#reviewGiftQueue');q.replaceChildren();for(const s of rows){const card=make('div','card extra-item');card.append(make('h3','',(s.student_display_name||s.name)+' · '+(s.phone||'전화번호 미등록')),make('p','tiny','승인 대기 '+s.groups.length+'매 · 승인 기록 '+s.gifts.filter(g=>g.approved_at).length+'매 · 발송 완료 '+s.gifts.filter(g=>['sent','received'].includes(g.status)).length+'매 · 수신 확인 '+s.gifts.filter(g=>g.status==='received').length+'매'));for(const ids of s.groups){const line=make('div','admin-row');const b=button('기프티콘 지급 승인','secondary',async()=>{if(!confirm('학생에게 음료 선택 알림을 보낼까요? 승인 후 7일 동안 선택할 수 있습니다.'))return;b.disabled=true;try{await api('admin/review-gifts',{action:'approve',owner:s.owner,review_ids:ids});await loadReviews();setStudioNotice($('#reviewStatus'),'지급 승인 및 사이트 알림 등록 완료','success')}catch(e){setStudioNotice($('#reviewStatus'),e.message,'error');b.disabled=false}});line.append(make('span','tiny','검토 완료 후기 '+ids.length+'개'),b);card.append(line)}for(const g of s.gifts){const line=giftHistoryCard(g);if(g.status==='selected'){const b=button('발송 완료 처리','secondary',()=>openInlineFields(b,[{name:'reference',label:'발송 참조번호 또는 메모 (선택)'},{name:'use_expires',label:'사용 만료일 (선택)',type:'date'}],'실제 발송 확인',async({reference,use_expires})=>{try{await api('admin/review-gifts',{action:'send',owner:s.owner,gift_id:g.id,reference,use_expires,confirmed:true});await loadReviews()}catch(e){setStudioNotice($('#reviewStatus'),e.message,'error')}}));line.append(b)}if(g.status==='sent'){const b=button('수신 확인 기록','secondary',async()=>{if(!confirm('외부 발송 서비스 또는 학생을 통해 실제 수신을 확인했나요?'))return;b.disabled=true;try{await api('admin/review-gifts',{action:'receive',owner:s.owner,gift_id:g.id,confirmed:true});await loadReviews()}catch(e){setStudioNotice($('#reviewStatus'),e.message,'error');b.disabled=false}});line.append(b)}card.append(line)}q.append(card)}}
async function renderStudentGiftDetails(el,ident,epoch){const box=make('section','card student-gift-detail');box.append(make('h3','','Reviews & Gifts'),make('p','tiny','불러오는 중…'));el.append(box);try{if(local){box.lastChild.textContent='실제 서버에서 확인할 수 있습니다.';return}const d=await api('admin/review-gifts?student_id='+encodeURIComponent(ident));if(!isManagedStudent(ident,epoch))return;const s=d.students[0];if(!s)throw Error('학생을 찾을 수 없습니다.');box.lastChild.remove();box.append(make('p','','후기 '+s.reviews.length+'회 · 승인 '+s.gifts.filter(g=>g.approved_at).length+'매 · 발송 '+s.gifts.filter(g=>['sent','received'].includes(g.status)).length+'매 · 수신 확인 '+s.gifts.filter(g=>g.status==='received').length+'매'));const drinks=new Map();for(const g of s.gifts.filter(g=>['sent','received'].includes(g.status)))drinks.set(g.drink,(drinks.get(g.drink)||0)+1);if(drinks.size)box.append(make('p','tiny','발송 음료: '+[...drinks].map(([n,q])=>n+' '+q+'매').join(' · ')));const receivedDrinks=new Map();for(const g of s.gifts.filter(g=>g.status==='received'))receivedDrinks.set(g.drink,(receivedDrinks.get(g.drink)||0)+1);if(receivedDrinks.size)box.append(make('p','tiny','수신 확인 음료: '+[...receivedDrinks].map(([n,q])=>n+' '+q+'매').join(' · ')));if(s.gifts.some(g=>!g.approved_at))box.append(make('p','tiny','기존 발송 기록은 승인일과 음료 정보가 없을 수 있습니다.')); const hist=make('details');hist.append(make('summary','','기프티콘 내역 ('+s.gifts.length+')'));for(const g of s.gifts)hist.append(giftHistoryCard(g));box.append(hist);const reviews=make('details');reviews.append(make('summary','','후기 내역 ('+s.reviews.length+')'));for(const r of s.reviews){const g=s.gifts.find(g=>g.id===r.gift_id),c=extraCard(seoulTimestamp(r.created)+' · '+'★'.repeat(r.rating),r.text);c.append(make('p','tiny','후기: '+({approved:'공개',pending:'검토 중',rejected:'비공개'}[r.state]||r.state)+' · 기프티콘 승인: '+(g?(g.approved_at?'승인 완료':'기존 발송 기록'):'미승인')+' · 발송: '+(g?.sent_at?'완료':'미발송')+' · 수신: '+(g?.received_at?'확인':'미확인')+(g?' · '+giftStateText(g)+(g.drink?' · '+g.drink:''):'')));reviews.append(c)}box.append(reviews)}catch(e){if(isManagedStudent(ident,epoch))box.lastChild.textContent=e.message}}
async function loadReviews(){const epoch=++reviewLoadEpoch,role=admin,ident=student?.id;syncReviewForm();const live=()=>epoch===reviewLoadEpoch&&role===admin&&ident===student?.id;const publicRows=local?extraRows().filter(r=>r.kind==='review'&&r.state==='approved'):(await api('studio/reviews')).items;if(!live())return;publishedReviewItems=publicRows.slice();reviewPage=1;renderPublishedReviews();$('#reviewModeration').classList.toggle('hidden',!role);$('#reviewQueue').replaceChildren();$('#reviewGiftQueue').replaceChildren();if(config.review||local)return;
if(role){const [data,gifts]=await Promise.all([workspace(),api('admin/review-gifts')]);if(!live())return;const q=$('#reviewQueue'),rows=data.items.filter(r=>r.kind==='review');for(const r of rows){const person=rosterStudent(data,r.owner),name=person?teacherStudentName(person,data.students):'익명 방문자 · 미인증',card=extraCard(name+' · '+'★'.repeat(r.rating)+' · '+r.state,r.text);card.append(make('p','tiny',seoulTimestamp(r.created)+(r.booking?' · 수업 ID: '+r.booking:' · 기존 후기')));for(const state of ['approved','rejected'])card.append(button(state==='approved'?'Publish':'Hide','secondary',async()=>{try{await extraAction({action:'moderate',owner:r.owner,id:r.id,state});await loadReviews()}catch(e){setStudioNotice($('#reviewStatus'),e.message,'error')}}));q.append(card)}renderGiftQueue(gifts.students);return}
if(!ident){$('#reviewForm').classList.add('hidden');$('#reviewOwn').replaceChildren(make('p','tiny','로그인 후 이용해 주세요.'),button('로그인','secondary',()=>openStudentAuth(false)));return}
const data=await api('studio/lesson-reviews');if(!live())return;const f=$('#reviewForm'),sel=f.elements.booking;f.reset();sel.replaceChildren();const placeholder=make('option','','완료한 수업 선택');placeholder.value='';sel.append(placeholder);for(const b of data.options){const opt=make('option','',b.date+' · '+b.start+' · '+b.duration+'분'+(b.reward_units?' · 기프티콘 대상':' · 기프티콘 제외'));opt.value=b.id;sel.append(opt)}f.classList.toggle('hidden',!data.options.length);f.querySelectorAll('select,textarea,button').forEach(el=>el.disabled=!data.options.length);const own=$('#reviewOwn');own.replaceChildren();const reviewSummary=$('#reviewSummary');reviewSummary.textContent='작성 가능한 후기 '+data.options.length+'개 · 기프티콘 지급 대기 '+data.pending+'매 · 지급 완료 '+data.paid+'매';reviewSummary.classList.remove('hidden');if(!data.options.length)own.append(make('p','tiny','현재 작성할 수 있는 완료 수업이 없습니다.'));if(data.reviews.length){const hist=make('details','');hist.append(make('summary','','작성한 후기 ('+data.reviews.length+')'));for(const r of data.reviews){const card=extraCard('★'.repeat(r.rating)+' · '+seoulTimestamp(r.created),r.text);card.append(make('p','tiny',!r.valid?'취소/결석 수업':r.gifted?'기프티콘 발송 완료':r.gift_status?'기프티콘 · '+giftLabels[r.gift_status]:r.reward_units?'기프티콘 이벤트 참여 · '+r.state:r.state));hist.append(card)}own.append(hist)}}
$('#aboutNav').onclick=()=>{selectAboutTab('studioPrices');view('about')};$('#aboutStart').onclick=()=>{if(student){view('passes');return}if(admin){view('teacher');return}openStudentAuth(true)};$('#reviewNav').onclick=()=>{ setStudioNotice($('#reviewStatus'));view('reviews')};$('#reviewForm').onsubmit=async e=>{e.preventDefault();if(admin||config.review||!student||local||reviewSubmitBusy)return;const f=e.target,b=f.querySelector('button[type="submit"]'),owner=student.id;reviewSubmitBusy=true;b.disabled=true;try{await api('studio/lesson-reviews',{booking:f.elements.booking.value,rating:Number(f.elements.rating.value),text:f.elements.text.value});if(student?.id===owner){await loadReviews();refreshSiteNotices();setStudioNotice($('#reviewStatus'),'후기가 등록되었습니다. 관리자의 검토 후 공개됩니다.','success')}}catch(err){if(student?.id===owner)setStudioNotice($('#reviewStatus'),err.message,'error')}finally{reviewSubmitBusy=false;if(student?.id===owner)b.disabled=!f.elements.booking.options.length||f.elements.booking.options.length===1}};



let adminMonthDate=new Date(today()+'T12:00:00'),adminCalendarRows=[];
function canMarkStudentNoShow(r){return !!(admin&&r&&r.student_id&&!r.historical&&isCompletedLesson(r))}
const ATTENDANCE={present:'Present',absent:'Absent',no_show:'No show'};
function canMarkAttendance(r){return !!(admin&&r&&r.student_id&&!r.historical&&lessonHasEnded(r)&&(isConfirmedLesson(r)||r.status==='no_show'))}
// Lessons marked before Absent existed are all No show.
function lessonAttendance(r){return r.status==='no_show'?(r.attendance==='absent'?'absent':'no_show'):r.attendance==='present'?'present':''}
async function markStudentAttendance(r,mark){
 if(!local)return api('admin/no-show',{id:r.id,mark});
 const rows=load(),x=rows.find(x=>x.id===r.id&&x.student_id===r.student_id);
 if(!canMarkAttendance(x))throw Error('종료된 확정 수업만 표시할 수 있습니다.');
 if(mark!=='present')x.status='no_show';
 else if(x.status==='no_show')x.status=allOrders().find(o=>o.id===x.pass_order)?.status==='paid'?'paid':'demo';
 x.attendance=mark;save(rows);
}
function studentNoShowButton(r){
 const b=button('Mark No show','danger',async()=>{
  if(b.disabled||!canMarkStudentNoShow(r)||!confirm(r.date+' '+r.start+'–'+r.end+' 수업을 No show로 기록할까요? 수강권은 반환되지 않으며 완료 수업시간에 포함되지 않습니다.'))return;
  b.disabled=true;
  try{
   await markStudentAttendance(r,'no_show');
  }catch(e){studioProblem(e.message);b.disabled=false;return}
  r.status='no_show';r.attendance='no_show';b.textContent='노쇼';
  notifyTeacherAttentionChanged();
  try{if($('#lessonOverviewDialog').open&&overviewOwner===r.student_id)await refreshLessonOverview();await refreshAdminChange()}catch(e){studioProblem('결석 처리는 저장되었습니다. 화면을 새로고침해 주세요. '+e.message)}
 });return b
}
function studentNoShowLabel(r){return make('span','student-no-show-label',lessonAttendance(r)==='absent'?'결석':'노쇼')}

function restrictedLocation(d){return studioSchedule.days[d]?.location||null}
// A paused place takes no new lessons. A lesson already booked there may stay.
function placePaused(place,kept=''){return place!==kept&&(studioSchedule.pausedLocations||[]).includes(place)}
function locationForDate(d,requested){return restrictedLocation(d)||(requested==='bangbae'?'bangbae':'yeongdeungpo')}
function locationSelection(value){return {lesson_mode:value==='online'?'online':'in_person',lesson_location:value==='online'?'online':value==='bangbae'?'bangbae':'yeongdeungpo'}}
function holidayName(d){return studioSchedule.holidays[d]||''}
function markHoliday(el,d){const name=holidayName(d);if(name){el.classList.add('studio-public-holiday');el.title=(el.title?el.title+' · ':'')+name;const label=el.getAttribute('aria-label');if(label)el.setAttribute('aria-label',label+' · '+name)}}
function areaName(d,requested){return locationForDate(d,requested)==='bangbae'?'방배동':'영등포'}
function dateAvailability(d){const times=openRanges(d).map(r=>r.map(hm).join('–')).join(', ');const places=[['yeongdeungpo','영등포'],['bangbae','방배동']].filter(([place])=>(!restrictedLocation(d)||restrictedLocation(d)===place)&&!placePaused(place)).map(([,name])=>name).join('·');return times?(places?places+' 대면 · ':'')+'온라인 가능 · '+times:'휴무'}
function lessonModeLabel(r){return r.lesson_mode==='online'?'온라인 · Google Meet':(r.lesson_location==='bangbae'?'서초':'영등포')+' 대면 수업'}
function showModeLocation(form,d,kept=''){const sel=form?.elements.lesson_mode;if(!sel)return;const only=restrictedLocation(d);for(const [value,place] of [['in_person','yeongdeungpo'],['bangbae','bangbae']]){const option=sel.querySelector(`option[value="${value}"]`);option.disabled=option.hidden=(!!only&&only!==place)||placePaused(place,kept)}if(sel.selectedOptions[0]?.disabled)sel.value=[...sel.options].find(option=>!option.disabled).value}
function validMeetUrl(url){return /^https:\/\/meet\.google\.com\/[a-z]{3}-[a-z]{4}-[a-z]{3}$/.test(url||'')}
function onlineMeetingStudent(r){const el=make('div','online-meeting');if(validMeetUrl(r.meeting_url)){const a=newTabLink(r.meeting_url,'Google Meet 수업 입장');el.append(a)}else el.append(make('span','tiny','수업 링크 준비 중'));return el}
function onlineMeetingAdmin(r){const el=make('div','online-meeting');const link=newTabLink('https://meet.google.com/','Google Meet에서 회의 만들기');el.append(link);if(validMeetUrl(r.meeting_url)){const a=newTabLink(r.meeting_url,'수업 입장');el.append(a)}const change=button(r.meeting_url?'회의 링크 변경':'회의 링크 등록','secondary',()=>openInlineFields(change,[{name:'url',label:'Google Meet 링크 (비우면 제거)',type:'text',inputMode:'url',value:r.meeting_url||''}],'저장',async({url})=>{try{if(url&&!validMeetUrl(url))throw Error('올바른 Google Meet 링크를 입력해 주세요.');if(local){const rows=load(),found=rows.find(x=>x.id===r.id);if(!found)throw Error('예약을 찾을 수 없습니다.');found.meeting_url=url;save(rows)}else await api('admin/meeting-link',{id:r.id,url});r.meeting_url=url;el.replaceWith(onlineMeetingAdmin(r))}catch(e){studioProblem(e.message)}}));el.append(change);return el}
function adminBookingLine(r){return pretty(r.date)+' · '+labelTime(r.start)+' – '+labelTime(r.end)+' · '+r.duration+' min · '+(r.focus||'English lesson')+' · '+lessonModeLabel(r)}
let allNotesOwner=null,allNoteRows=[],allNoteBookings=[],allNotesData=null,selectedNoteKey='',inlineNoteTarget=null,allNotesEpoch=0;
async function openAllStudentNotes(ident,create=false,editBooking=''){
 if(qaIdentity()!=='teacher'||!ident)return;
 const fromIndex=currentStudioView==='teacherNotesPage';
 if(view('adminAllNotesPage',false,{studentOwner:ident})===false)return;
 const back=$('#adminAllNotesClose');
 back.textContent=fromIndex?'‹ Lesson Notes':'‹ Students';
 back.title=fromIndex?'Lesson Notes':'Student Management';
 back.onclick=()=>fromIndex?view('teacherNotesPage'):openManagedStudent(ident);
 resetNoteWritingLayout();allNotesOwner=ident;allNotesData=null;selectedNoteKey=editBooking;inlineNoteTarget=null;
 detachNoteDraft($('#inlineNoteForm'));
 $('#adminAllNotesSearch').value='';$('#adminAllNotesList').textContent='Loading…';
 $('#adminAllNotesHeading').textContent='Lesson Notes';
 $('#adminNotePreview').replaceChildren();$('#inlineNoteForm').classList.add('hidden');
 const loading=renderAllStudentNotes(),request=allNotesEpoch;
 const current=()=>request===allNotesEpoch&&qaIdentity()==='teacher'&&allNotesOwner===ident&&currentStudioView==='adminAllNotesPage';
 try{
  await loading;
  if(!current()||!allNotesData)return;
  if(editBooking){
   const item=allNoteRows.find(n=>n.booking===editBooking);
   if(!item){$('#adminNotePreview').textContent='수업 일지를 찾을 수 없습니다.';return}
   editInlineNote(item);
  }else if(create){editInlineNote();$('#inlineNoteForm').elements.lesson_date.focus()}
 }catch(error){if(current())$('#adminAllNotesList').textContent=error.message}
}
async function renderAllStudentNotes(){const ident=allNotesOwner,epoch=++allNotesEpoch;if(!admin||student||!ident||currentStudioView!=='adminAllNotesPage')return;const [data,bookings]=await loadTeacherLessonData();if(!admin||student||ident!==allNotesOwner||epoch!==allNotesEpoch||currentStudioView!=='adminAllNotesPage')return;const owner=rosterStudent(data,ident);if(!owner)throw Error('Student not found.');allNotesData=data;paintNotesHeading();allNoteBookings=[...bookings.filter(r=>r.student_id===ident),...historicalRows(data,ident)];allNoteRows=data.items.filter(n=>n.kind==='note'&&n.owner===ident);for(const r of allNoteBookings){if(!r.historical&&isConfirmedLesson(r)&&!allNoteRows.some(n=>n.booking===r.id))allNoteRows.push({booking:r.id,owner:ident,title:defaultNoteTitle(owner.name,r.date),lesson_date:r.date,lesson_start:r.start,unwritten:true});}allNoteRows.sort((a,b)=>{const ar=allNoteBookings.find(r=>r.id===a.booking),br=allNoteBookings.find(r=>r.id===b.booking);return ((br?.date||b.lesson_date||'')+(br?.start||'')).localeCompare((ar?.date||a.lesson_date||'')+(ar?.start||''))||Number(b.created||0)-Number(a.created||0)});paintAllStudentNotes();}
function paintAllStudentNotes(){const el=$('#adminAllNotesList'),query=$('#adminAllNotesSearch').value;el.replaceChildren();const rows=allNoteRows.filter(n=>matchesTeacherNote(query,n,allNoteBookings.find(r=>r.id===n.booking)?.date));$('#adminAllNotesCount').textContent='총 '+rows.length+'개';if(!rows.length){el.append(make('p','tiny','수업일지가 없습니다.'));if(!inlineNoteTarget){$('#inlineNoteForm').classList.add('hidden');$('#adminNotePreview').textContent='수업일지가 없습니다.'}return}if(!rows.some(n=>n.booking===selectedNoteKey)&&!inlineNoteTarget)selectedNoteKey=rows[0].booking;for(const n of rows){const r=allNoteBookings.find(r=>r.id===n.booking),b=button('','teacher-list-row',()=>{detachNoteDraft($('#inlineNoteForm'));inlineNoteTarget=null;selectedNoteKey=n.booking;paintAllStudentNotes();collapseLearningListOnMobile("adminAllNotesPage")});b.classList.toggle('selected',n.booking===selectedNoteKey);b.append(make('span','',n.title||'Lesson notes'),make('small','tiny',(r?.date||n.lesson_date||'')+(n.unwritten?' · 미작성':n.private_only?' · 비공개 메모만':'')+(n.historical?(lessonHasEnded(r||{date:n.lesson_date,end:n.lesson_start||'00:00'})?' · 과거 기록':' · 예정 기록'):'')));el.append(b)}if(!inlineNoteTarget)showInlineNotePreview(rows.find(n=>n.booking===selectedNoteKey)||rows[0]);}
function showInlineNotePreview(n){resetNoteWritingLayout();detachNoteDraft($('#inlineNoteForm'));inlineNoteTarget=null;$('#inlineNoteForm').classList.add('hidden');const p=$('#adminNotePreview');p.replaceChildren();if(!n)return;const r=allNoteBookings.find(r=>r.id===n.booking);const actions=make('div','note-preview-actions');p.append(make('h3','',n.title),make('p','tiny',r?.date||n.lesson_date||''),actions);actions.append(button(n.unwritten?'Write':'Edit','secondary',()=>editInlineNote(n)));if(!n.unwritten&&!n.private_only){actions.append(lessonNoteEmailButton(()=>({owner:allNotesOwner,booking:n.booking})));const body=make('div','extra-text');renderLessonBody(body,n);p.append(body);if(n.hw_today?.trim())mountTeacherHomework(p,n);if(n.attachment)p.append(lessonAttachmentActions(n.attachment,'lesson_note',{title:n.title}));if(n.id&&qaAllowed())p.append(questionButton(n))}const privateNote=allNotesData?.items.find(x=>x.kind==='teacher_lesson_note'&&x.owner===allNotesOwner&&x.booking===n.booking);if(privateNote)p.append(make('h3','','Private note'),make('p','extra-text',privateNote.text))}
function configurePreviousHomework(f,n){
 const fields=f.elements,previous=fields.hw_previous;
 const blank=!n||n.unwritten||n.private_only;let edited=!blank,last=previous.value;
 delete previous.dataset.carried;
 previous.oninput=()=>{edited=true};
 function sync(){
  if(edited||last!==previous.value)return;
  const date=n?null:{date:fields.lesson_date.value,start:fields.lesson_start.value||'00:00'};
  last=previousHomeworkSource(allNotesData,allNoteBookings,allNotesOwner,n?.booking||'',Date.now(),date)?.value||'';
  previous.value=previous.dataset.carried=last;
 }
 fields.lesson_date.onchange=fields.lesson_start.onchange=()=>{const before=previous.value;sync();if(previous.value!==before)showPreviousHomework(f)};
 sync();
 if(!blank&&!hasLessonHomework(previous.value))previous.value=lateHomework(previousHomeworkSource(allNotesData,allNoteBookings,allNotesOwner,n.booking),n.created);
}
function editInlineNote(n=null){if(!admin||!allNotesOwner||!allNotesData)return;const f=$('#inlineNoteForm'),historical=!n||!!n.historical,r=n&&allNoteBookings.find(x=>x.id===n.booking);detachNoteDraft(f);inlineNoteTarget={n,owner:allNotesOwner,historical};f.reset();setLessonNoteEmailTarget(f,()=>inlineNoteTarget?.n&&!inlineNoteTarget.n.unwritten&&!inlineNoteTarget.n.private_only?{owner:inlineNoteTarget.owner,booking:inlineNoteTarget.n.booking}:null);$('#adminNotePreview').replaceChildren();$('#inlinePastFields').classList.toggle('hidden',!historical);f.elements.lesson_date.required=historical;f.elements.lesson_date.removeAttribute('max');f.elements.lesson_date.value=n?.lesson_date||r?.date||today();f.elements.lesson_start.value=n?.lesson_start||'';f.elements.title.value=n?.title||'';setRichEditor(f,n?.text||'',n?.rich);f.elements.hw_previous.value=n?.hw_previous||'';f.elements.hw_today.value=n?.hw_today||'';StudioLessonNoteFields.fillMaterials(f,n,allNotesData,allNotesOwner);enhanceTeacherNoteForm(f,n,allNotesData,allNotesOwner,n?.booking||"",allNoteBookings);configurePreviousHomework(f,n);attachmentField(f.elements.attachment).set(n?.attachment);setStudioNotice($('#inlineNoteStatus'));f.classList.remove('hidden');showNoteStudentContext(f,allNotesData,allNotesOwner);resetNoteWritingLayout(true,!n);beginNoteDraft(f,allNotesOwner,n?.booking||'new-date-note');}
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

function studentDirectoryComparator(data,sort){const levels=new Map(data.students.map(s=>[s.id,LEVELS.findIndex(r=>r[0]===currentStudentLevel(data,s.id))]));const joined=s=>{const n=Number(s.created);return Number.isFinite(n)&&n>0?studioTimestampMillis(n):null;};return (a,b)=>{let result=0;if(sort==='new'||sort==='old'){const x=joined(a),y=joined(b);result=x===null?(y===null?0:1):y===null?-1:sort==='new'?y-x:x-y;}else if(sort==='low'||sort==='high'){const x=levels.get(a.id),y=levels.get(b.id);result=x<=0?(y<=0?0:1):y<=0?-1:sort==='low'?x-y:y-x;}return result||compareStudentNames(a,b);};}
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
function teacherStudentName(s,students=[]){if(!s)return 'Student';const suffix=directoryBirthSuffix(s,directoryNameCounts(students));return (s.name||'Student')+(suffix?' '+suffix:'');}
function teacherBookingName(r){if(!r)return 'Lesson';if(r.student_display_name)return r.student_display_name;const roster=local?localStudents():extraData?.students||[];const person=rosterStudent({students:roster},r.student_id);return person?teacherStudentName(person,roster):r.name||'Lesson';}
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
function renderAdminStudentList(data){const invited=invitedStudentDirectory,filter=$('#adminEnrollmentFilter').value,roster=data.students.filter(s=>(invited?!!s.invited_at&&s.invitation_delivery!=='private':isDirectoryAccount(s))&&(filter==='all'||enrollmentStatus(s)===filter&&(invited||!s.duplicate)));$('#invitedStudentsView').setAttribute('aria-pressed',String(invited));$('#invitedStudentsView').textContent=invited?'Account':'Invited Students ('+data.students.filter(s=>s.invited_at&&s.invitation_delivery!=='private').length+')';$('#studentDirectoryDateLabel').textContent=invited?'Invitation sent':'Joined';const list=$('#adminStudentList'),pager=$('#adminStudentPager'),query=$('#adminStudentSearch').value.trim().toLowerCase();list.replaceChildren();pager.replaceChildren();const nameCounts=directoryNameCounts(data.students),rows=roster.filter(s=>matchesTeacherStudent(query,s,s.birth_date,studentJoinedDate(s.created),currentStudentLevel(data,s.id),studentBirthAge(s.birth_date))).sort(studentDirectoryComparator(data,$('#adminStudentSort').value)),batch=studioListPage(rows,studentDirectoryPage,10);studentDirectoryPage=batch.page;$('#adminStudentCount').textContent=(rows.length===roster.length?rows.length:rows.length+' of '+roster.length)+' students';if(!rows.length){list.append(make('p','tiny','No matching students.'));return;}for(const s of batch.items){const b=make('div','student-directory-row');const openStudent=()=>openManagedStudent(s.id);const name=button(s.name,'student-directory-name directory-name-link',openStudent),suffix=directoryBirthSuffix(s,nameCounts);if(suffix)name.append(make('span','student-directory-phone',suffix));const identity=make('div','directory-identity'),avatar=make('span','directory-avatar');paintAvatar(avatar,s.avatar,studentAvatarName(s));const text=make('div','directory-name-text');text.append(name,make('span','tiny directory-public-id',(invited||s.invited_pending)?invitationLabel(s):[s.english_first_name,s.english_last_name].filter(Boolean).join(' ')||s.public_id||s.username||'—'));if(s.nickname){const nickname=make('span','tiny directory-public-id directory-nickname','@'+s.nickname);nickname.title='Nickname';text.append(nickname)}if(filter==='all'||enrollmentStatus(s)!=='active')text.append(make('span','tiny',enrollmentStatusLabel(s)+(s.duplicate?' · 중복':'')));identity.append(avatar,text);b.append(identity,inlineLevelSelect(data,s.id),make('span','directory-contact directory-phone',s.phone||'—'),make('span','directory-contact directory-email',s.email||'—'),make('span','student-directory-birth',studentBirthAge(s.birth_date)),make('span','student-joined',invited?(s.invitation_sent_at?studentJoinedDate(s.invitation_sent_at):'—'):studentJoinedDate(s.created)),make('span','student-directory-arrow','›'));name.setAttribute('aria-label',s.name+(suffix?' '+suffix:'')+' · '+levelName(currentStudentLevel(data,s.id))+' · Joined '+studentJoinedDate(s.created)+' · View student');b.addEventListener('click',e=>{if(!e.target.closest('button,select,.inline-level-control'))openStudent()});list.append(b)}studioPager(pager,batch,n=>{studentDirectoryPage=n;renderAdminStudentList(data)},'english')}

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
let unwrittenNotes=[],unwrittenOwner='';
$('#teacherLogout').addEventListener('click',()=>{enrollmentUndo=null;$('#teacherActivityItems').replaceChildren()});

function renderTeacherUnwrittenNotes(){
 const host=$('#teacherUnwrittenList'),panel=$('#teacherUnwrittenNotes'),query=$('#teacherUnwrittenSearch').value;
 host.replaceChildren();if(!admin||student||unwrittenOwner!==qaIdentity()||currentStudioView!=='teacher'){showUnwrittenNotes(false);return;}
 if(panel.hidden)return;
 const rows=unwrittenNotes.filter(r=>matchesSearch(query,teacherBookingName(r),r.date,r.start,r.name));
 for(const r of rows){const row=make('div','admin-row'),info=make('div');info.append(make('b','',teacherBookingName(r)),make('p','tiny',r.date+' · '+r.start+'–'+r.end+' · '+r.duration+' min'));row.append(info,button('노트 작성','secondary',()=>openCalendarNote(r)));host.append(row)}
 if(!rows.length)host.append(make('p','tiny',unwrittenNotes.length?'검색 결과가 없습니다.':'미작성 수업 노트가 없습니다.'));
 pageStudentCards(host,5);
}
$('#teacherUnwrittenSearch').oninput=renderTeacherUnwrittenNotes;
// The lesson being taught leads the main menu: from ten minutes before it starts
// until its note is written, or thirty minutes after it ends.
const liveLessonLead=10*60000,liveLessonTail=30*60000;
let liveLessonTimer=0;
function teachingLesson(rows,written=new Set(),nowMs=Date.now()){
 const candidates=rows.map(r=>({r,start:seoulLessonMillis(r.date,r.start),end:seoulLessonMillis(r.date,r.end)}));
 const pick=(test,order)=>candidates.filter(test).sort(order)[0];
 const active=pick(x=>x.start<=nowMs&&nowMs<x.end,(a,b)=>a.start-b.start);
 if(active)return {row:active.r,state:'live',minutes:Math.ceil((active.end-nowMs)/60000)};
 const next=pick(x=>x.start>nowMs&&x.start-nowMs<=liveLessonLead,(a,b)=>a.start-b.start);
 if(next)return {row:next.r,state:'soon',minutes:Math.ceil((next.start-nowMs)/60000)};
 const ended=pick(x=>x.end<=nowMs&&nowMs-x.end<=liveLessonTail&&!written.has(x.r.student_id+':'+x.r.id),(a,b)=>b.end-a.end);
 return ended?{row:ended.r,state:'ended',minutes:0}:null;
}
async function openLiveLessonNote(r){
 await openCalendarNote(r);
 const f=$('#inlineNoteForm');
 if(qaIdentity()!=='teacher'||currentStudioView!=='adminAllNotesPage'||f.classList.contains('hidden')||inlineNoteTarget?.n?.booking!==r.id)return;
 // Class has begun: fold the optional details and start on the writing line.
 for(const section of f.querySelectorAll('[data-note-details]'))section.open=false;
 showPreviousHomework(f);
 setNoteWritingFocus(true);
 const editor=f.querySelector('.rich-editor'),range=document.createRange();
 range.selectNodeContents(editor);range.collapse(false);editor.focus({preventScroll:true});
 const selection=getSelection();selection.removeAllRanges();selection.addRange(range);
 f.querySelector('.note-main-writing').scrollIntoView({block:'nearest',behavior:'instant'});followRichCaret(editor,f);
}
function startLiveLesson(rows){
 clearInterval(liveLessonTimer);
 const host=$('#teacherLiveLesson'),identity=qaIdentity();
 const written=new Set(rows.filter(r=>r.lesson_note_status==='written').map(r=>r.student_id+':'+r.id));
 let shown='',data=null,loading=false;
 const paint=()=>{
  if(!admin||student||identity!==qaIdentity()){clearInterval(liveLessonTimer);host.hidden=true;host.replaceChildren();return}
  if(currentStudioView!=='teacher')return;
  const current=teachingLesson(rows,written),r=current?.row,key=r?r.id+current.state:'';
  for(const chip of $('#teacherTodayLessons').querySelectorAll('.teacher-today-chip'))chip.classList.toggle('is-live',chip.dataset.bookingId===r?.id);
  // The card already has the note button of its lesson.
  const open=$('#teacherTodayOpen');if(!open.hidden)open.querySelector('.teacher-today-note').hidden=open.dataset.bookingId===r?.id;
  if(!current){host.hidden=true;host.replaceChildren();shown='';return}
  const label=current.state==='live'?'수업 중 · '+current.minutes+'분 남음':current.state==='soon'?current.minutes+'분 뒤 시작':'방금 끝난 수업';
  // Refresh only the countdown so focus stays on the action between ticks.
  if(shown===key){host.querySelector('.live-lesson-state').textContent=label;return}
  shown=key;host.dataset.state=current.state;
  const info=make('div','live-lesson-info'),actions=make('div','live-lesson-actions');
  info.append(make('span','live-lesson-state',label),make('strong','live-lesson-name',teacherBookingName(r)),make('span','live-lesson-meta',r.start+'–'+r.end+' · '+lessonModeLabel(r)));
  const homework=data?previousHomeworkSource(data,rows,r.student_id,r.id):null;
  if(homework?.value)info.append(make('p','live-lesson-homework','지난 숙제 · '+homework.value));
  actions.append(button(written.has(r.student_id+':'+r.id)?'일지 이어 쓰기':'일지 바로 쓰기','primary',()=>openLiveLessonNote(r)));
  if(current.state!=='ended'&&validMeetUrl(r.meeting_url)){const meet=newTabLink(r.meeting_url,'수업 입장');meet.classList.add('live-lesson-meet');actions.append(meet)}
  host.replaceChildren(info,actions);host.hidden=false;
  // The dashboard does not load every note. Fetch them once, only when a lesson needs its homework.
  if(!data&&!loading){
   loading=true;const timer=liveLessonTimer;
   workspace().then(result=>{if(timer!==liveLessonTimer)return;data=result;if(!host.contains(document.activeElement)){shown='';paint()}}).catch(()=>{});
  }
 };
 liveLessonTimer=setInterval(paint,15000);paint();
}
function syncTeacherDashboardNotes(count){
 // The existing badge refresh also observes lessons ending while this tab stays open.
 if(local||config.review||window.studioStudentPreview||document.hidden||qaIdentity()!=='teacher'||
    currentStudioView!=='teacher'||unwrittenOwner!=='teacher'||teacherCalendarBusy)return;
 if(count===unwrittenNotes.length&&$('#teacherTodayDate').dataset.date===today())return;
 refresh().catch(error=>{
  if(qaIdentity()==='teacher'&&currentStudioView==='teacher')$('#teacherTodayStatus').textContent=error.message;
 });
}
// Today is one line above the calendar. A lesson or the unwritten notes open below it, one at a time.
function showUnwrittenNotes(open){
 $('#teacherUnwrittenNotes').hidden=!open;$('#teacherUnwrittenTitle').setAttribute('aria-expanded',String(open));
}
function closeTodayLesson(){
 const host=$('#teacherTodayOpen');host.hidden=true;host.replaceChildren();delete host.dataset.bookingId;
 for(const chip of $('#teacherTodayLessons').querySelectorAll('.teacher-today-chip'))chip.setAttribute('aria-expanded','false');
}
function openTodayLesson(chip,r,lessons){
 const host=$('#teacherTodayOpen'),info=make('div','teacher-today-info'),note=button(r.lesson_note_status==='written'?'Review note':'Lesson Note','secondary teacher-today-note',()=>openCalendarNote(r));
 closeTodayLesson();showUnwrittenNotes(false);
 chip.setAttribute('aria-expanded','true');host.dataset.bookingId=r.id;note.hidden=chip.classList.contains('is-live');
 info.append(make('strong','',teacherBookingName(r)),make('span','tiny',r.start+'–'+r.end+' · '+lessonModeLabel(r)));
 host.append(info,note);
 // A finished lesson needs its note, not a brief.
 if(!local&&!lessonHasEnded(r)){
  const prep=window.StudioLessonPrep.panel(r,booking=>{const earlier=lessons.find(x=>x.id===booking);return earlier?()=>openCalendarNote(earlier):null});
  prep.open=true;host.append(prep);
 }
 host.hidden=false;
}
$('#teacherUnwrittenTitle').onclick=()=>{
 const open=$('#teacherUnwrittenNotes').hidden;closeTodayLesson();showUnwrittenNotes(open);renderTeacherUnwrittenNotes();
};
$('#teacherTodayQuestions').onclick=()=>openQuestionInbox();
function paintTeacherToday(rows){
 const identity=qaIdentity(),chips=$('#teacherTodayLessons'),first=!chips.childElementCount;
 if(!admin||student||unwrittenOwner!==identity){unwrittenNotes=[];unwrittenOwner='';closeTodayLesson();showUnwrittenNotes(false);$('#teacherUnwrittenList').replaceChildren()}
 if(!admin||student)return;
 unwrittenOwner=identity;$('#teacherTodayStatus').textContent='';
 const lessons=rows.filter(r=>isConfirmedLesson(r)&&r.student_id).sort(compareLessonStart),todayRows=lessons.filter(r=>r.date===today());
 $('#teacherTodayDate').dataset.date=today();$('#teacherTodayDate').textContent=studentDateLabel(today());
 // An opened lesson stays open while the bookings refresh underneath.
 const opened=$('#teacherTodayOpen').dataset.bookingId,current=todayRows.find(r=>r.id===opened);
 if(opened&&!current)closeTodayLesson();
 if(current)$('#teacherTodayOpen .teacher-today-note').textContent=current.lesson_note_status==='written'?'Review note':'Lesson Note';
 chips.replaceChildren(...todayRows.map(r=>{
  const chip=button('','secondary teacher-today-chip',()=>{if(chip.getAttribute('aria-expanded')==='true')closeTodayLesson();else openTodayLesson(chip,r,lessons)});
  chip.dataset.bookingId=r.id;chip.setAttribute('aria-controls','teacherTodayOpen');chip.setAttribute('aria-expanded',String(r.id===opened));
  chip.classList.toggle('is-done',lessonHasEnded(r));chip.append(make('strong','',r.start),make('span','',teacherBookingName(r)));return chip;
 }));
 if(!todayRows.length)chips.append(make('p','tiny','오늘 예정된 수업이 없습니다.'));
 // On a phone the line starts at the next lesson. Earlier ones are a swipe to the left.
 const next=chips.querySelector('.teacher-today-chip:not(.is-done)');
 if(first&&next)chips.scrollLeft=next.offsetLeft-chips.firstChild.offsetLeft;
 startLiveLesson(lessons);
 $('#teacherQuickActions').replaceChildren(...['manual','teacherNotesPage','teacherLibraryPage','extras'].map(key=>teacherWorkspaceActions.quickAction(key)));
 $('#teacherTodayUnread').textContent=$('#teacherMessageBadge').hidden?'0':$('#teacherMessageBadge').textContent;
 unwrittenNotes=lessons.filter(r=>r.lesson_note_status==='unwritten');
 $('#teacherUnwrittenCount').textContent=unwrittenNotes.length+'건';
 renderTeacherUnwrittenNotes();
}
function paintCalendarUpcoming(rows){const el=$('#calendarUpcoming');el.replaceChildren();const upcoming=rows.filter(adminCanChange).sort(compareLessonStart);if(!upcoming.length)el.append(make('p','tiny','예정된 예약이 없습니다.'));for(const r of upcoming){const item=make('div','upcoming-compact');item.append(make('b','',teacherBookingName(r)),make('p','tiny',r.date+' · '+r.start+'–'+r.end),make('p','tiny',lessonModeLabel(r)),button('Lesson notes','secondary',()=>openCalendarNote(r)));el.append(item)}}
function drawAdminCalendar(){
 if(!admin)return;
 const year=adminMonthDate.getFullYear(),month=adminMonthDate.getMonth(),current=today();
 const events=new Map();
 for(const row of adminCalendarRows){
  if(!showsOnTeacherCalendar(row))continue;
  if(!events.has(row.date))events.set(row.date,[]);
  events.get(row.date).push(row);
 }
 $('#adminCalendarGrid').replaceChildren(studioMonthGrid(year,month,(date,day)=>{
  const cell=make('div','admin-cal-day'+(date===current?' current':''));
  const head=make('div','admin-day-head'),label=make('span','admin-day-area',String(day));
  head.title=dateAvailability(date);markHoliday(label,date);
  if(holidayName(date))head.title+=' · '+holidayName(date);
  head.append(label,button('+','',()=>{
   openWeekAt(date);
  }));
  // The empty part of a day opens it too.
  cell.onclick=e=>{if(!e.target.closest('button'))openWeekAt(date)};
  cell.append(head);
  for(const row of (events.get(date)||[]).sort((a,b)=>a.start.localeCompare(b.start))){
   const lesson=isConfirmedLesson(row)&&row.student_id,blocked=row.status==='blocked',absent=row.status==='no_show';
   const name=blocked?'Blocked':teacherBookingName(row)+(lessonAttendance(row)?' · '+ATTENDANCE[lessonAttendance(row)]:'');
   const place=row.lesson_mode==='online'?'온라인':row.lesson_location==='bangbae'?'서초':'영등포';
   const event=button(row.start+' '+name,'admin-cal-event'+(blocked?' blocked':absent?' absent':''),()=>{
    if(blocked)openWeekAt(row.date);else tapWeekLesson(row);
   });
   if(!blocked)event.dataset.lesson=row.id;
   if(lesson)event.append(make('span','admin-cal-place',' · '+place));
   event.title=row.start+'–'+row.end+' · '+(blocked?blockSourceLabel(row)+(row.reason?' · '+row.reason:''):name+' · '+lessonModeLabel(row));
   cell.append(event);
  }
  return cell;
 },'div',true));
}
// Calendar, directory and date index use the same page and versioned draft.
async function openCalendarNote(r){
 if(qaIdentity()!=='teacher'||!r?.student_id||!r.id)return;
 await openAllStudentNotes(r.student_id,false,r.id);
}
$('#adminAllNotesSearch').oninput=paintAllStudentNotes;$('#invitedStudentsView').onclick=()=>{if(!admin||student||!extraData)return;invitedStudentDirectory=!invitedStudentDirectory;studentDirectoryPage=1;renderAdminStudentList(extraData)};$('#adminEnrollmentFilter').onchange=()=>{studentDirectoryPage=1;if(admin&&extraData)renderAdminStudentList(extraData)};$('#adminStudentSort').onchange=()=>{studentDirectoryPage=1;if(admin&&extraData)renderAdminStudentList(extraData)};$('#adminStudentSearch').oninput=()=>{studentDirectoryPage=1;if(admin&&extraData)renderAdminStudentList(extraData)};$('#adminStudentBack').onclick=()=>{if(!admin)return;resetStudentDirectory();window.scrollTo({top:0,behavior:'auto'});loadExtras().catch(e=>setStudioNotice($('#extraStatus'),e.message,'error'))};
$('#adminModeratorNav').onclick=()=>view('moderator');$('#adminDailyModeratorNav').onclick=()=>view('dailyModerator');$('#adminCalendarNav').onclick=()=>view('teacher');$('#accountingNav').onclick=()=>view('accountingPage');

function adminCanChange(r){return !!r?.student_id&&isConfirmedLesson(r)&&seoulLessonMillis(r.date,r.start)>Date.now()}
let adminChangeTarget=null, adminSlotRequest=0;
async function adminChangeSlots(){const r=adminChangeTarget,f=$('#adminChangeForm'),seq=++adminSlotRequest;const d=f.elements.date.value,sel=f.elements.start,submit=$('#adminChangeSubmit');sel.replaceChildren();submit.disabled=true;$('#adminChangeStatus').textContent='';$('#adminNewLocation').textContent=r&&d?(r.lesson_mode==='online'?'온라인 · Google Meet':areaName(d,r.lesson_location)+' 대면 수업'):'';if(!r||!admin||!d)return;try{const list=local?available(d,Number(r.duration),load().filter(x=>x.id!==r.id),0):(await api('admin/booking-slots?id='+encodeURIComponent(r.id)+'&date='+encodeURIComponent(d))).slots;if(seq!==adminSlotRequest||!admin)return;for(const t of list){let o=make('option','',labelTime(t));o.value=t;sel.append(o)}if(d===r.date&&list.includes(r.start))sel.value=r.start;submit.disabled=!list.length;$('#adminChangeStatus').textContent=list.length?'':'No available times on this date.'}catch(e){if(seq===adminSlotRequest)$('#adminChangeStatus').textContent=e.message}}
function openAdminChange(r){if(!admin||!adminCanChange(r))return;adminChangeTarget=r;const f=$('#adminChangeForm');f.reset();f.elements.date.min=today();const max=new Date(today()+'T00:00:00Z');max.setUTCDate(max.getUTCDate()+90);f.elements.date.max=max.toISOString().slice(0,10);f.elements.date.value=r.date;$('#adminChangeTitle').textContent=teacherBookingName(r)+' · '+adminBookingLine(r);$('#adminChangeDialog').showModal();adminChangeSlots()}
async function applyAdminChange(r,action,d,s){if(!admin)throw Error('Admin login required.');if(local){const rows=load(),x=rows.find(b=>b.id===r.id);if(!adminCanChange(x))throw Error('확정된 예정 수업만 변경할 수 있습니다.');if(action==='cancel'){if(x.pass_order){const orders=allOrders();localRefund(orders,x,1);saveOrders(orders)}x.status='cancelled'}else{const max=new Date(today()+'T00:00:00Z');max.setUTCDate(max.getUTCDate()+90);if(!d||d<today()||d>max.toISOString().slice(0,10)||!available(d,Number(x.duration),rows.filter(b=>b.id!==x.id),0).includes(s))throw Error('선택한 시간은 더 이상 예약할 수 없습니다.');x.date=d;x.start=s;x.end=hm(mins(s)+Number(x.duration));x.lesson_location=x.lesson_mode==='online'?'online':locationForDate(d,x.lesson_location)}save(rows)}else await api('admin/booking-change',{id:r.id,action,date:d,start:s});}
async function refreshAdminChange(){await loadExtras();await refresh()}
$('#adminChangeForm').elements.date.onchange=adminChangeSlots;
$('#adminChangeClose').onclick=()=>$('#adminChangeDialog').close();
$('#adminChangeDialog').addEventListener('close',()=>{adminChangeTarget=null;++adminSlotRequest});
$('#adminChangeForm').onsubmit=async e=>{e.preventDefault();const r=adminChangeTarget,b=$('#adminChangeSubmit'),f=e.target;if(!r||b.disabled)return;b.disabled=true;try{await applyAdminChange(r,'reschedule',f.elements.date.value,f.elements.start.value);const calendar=weekView.lesson?.id===r.id;$('#adminChangeDialog').close();await refreshAdminChange();if(calendar)openChangedLessonContact(r)}catch(err){$('#adminChangeStatus').textContent=err.message;b.disabled=false}};


let vocabPage=1,vocabOwner=null,vocabItems=[];
function canViewMyNotes(){return !!student?.id&&!admin&&!student?.guest_trial}
function canUseVocabulary(){return canViewMyNotes()&&!config.review&&!window.studioMockExam}
const myLessonTabsConfig=[['journey','journeyTab','journeyPanel'],['vocab','vocabTab','notesPanel'],['speaking','speakingSimulationTab','speakingSimulationPanel']];
const lessonWorkspaceTabsConfig=[['lessons','lessonNotesSubTab','lessonNotesTabPanel'],['materials','learningInboxOpen','studentMaterialsPage']];
// Lesson notes and materials are part of My Notebook, beside notes, words, scraps and mistakes.
const inNotebook=tab=>['vocab','lessons','materials'].includes(tab);
let activeLearningTab='journey';
function paintNotebookNavigation(active){
 const lessons=active!=='vocab';
 $('#notebookNavigation').classList.toggle('hidden',!canViewMyNotes()||!inNotebook(active));
 $('#lessonNotesOpen').setAttribute('aria-pressed',String(lessons));
 for(const pane of document.querySelectorAll('#notebookNavigation [data-notebook-pane]'))
  pane.setAttribute('aria-pressed',String(!lessons&&!$('#'+pane.getAttribute('aria-controls')).hidden));
 $('#vocabTab').setAttribute('aria-controls',lessons?'lessonWorkspace':'notesPanel');
}
function paintLearningTabs(tabs,active,focus=false){
 for(const [key,tabId,panelId] of tabs){
  const selected=active===key,tab=$('#'+tabId);
  setStudioPanelVisible($('#'+panelId),selected);
  tab.setAttribute('aria-selected',String(selected));
  tab.tabIndex=selected?0:-1;
  if(selected&&focus)tab.focus();
 }
}
function selectMyLessonTab(tab,focus=false){if(tab!=='vocab')suspendInlineStudy();
 if(tab==='speaking'&&window.studioSelectedStudentPreview)tab='journey';
 const allowed=canViewMyNotes(),materialsAllowed=allowed&&!config.review&&!publicPage,active=allowed&&(inNotebook(tab)||myLessonTabsConfig.some(([key])=>key===tab))&&(!['materials','speaking'].includes(tab)||materialsAllowed)?tab:'journey';
 if(allowed&&active!=='materials'&&!window.studioMockExam)rememberNavigationChoice('learning',active);
 window.blissfulAnalytics?.learningTab(active);
 $('#myLessonTabs').classList.toggle('hidden',!allowed);
 $('#learningInboxOpen').classList.toggle('hidden',!materialsAllowed);
 $('#lessonWorkspaceTabs').classList.toggle('hidden',!materialsAllowed);
 $('#speakingSimulationTab').classList.toggle('hidden',!materialsAllowed||!!window.studioSelectedStudentPreview);
 $('#vocabForm').querySelectorAll('input,textarea,button').forEach(el=>el.disabled=!!config.review);
 $('#notesReviewHint').classList.toggle('hidden',!config.review);
 const panel=$('#lessonNotesPanel'),journey=$('#journeyPanel'),target=student?.guest_trial?journey:$('#lessonNotesTabPanel');if(panel.parentElement!==target)target.append(panel);
 panel.classList.remove('hidden');
 activeLearningTab=active;
 paintLearningTabs(myLessonTabsConfig,inNotebook(active)?'vocab':active,focus);
 setStudioPanelVisible($('#notesPanel'),active==='vocab');
 setStudioPanelVisible($('#lessonWorkspace'),inNotebook(active)&&active!=='vocab');
 paintNotebookNavigation(active);
 paintLearningTabs(lessonWorkspaceTabsConfig,active);
 window.studioSpeakingSimulation?.sync();
 if(active==='vocab')window.studioNotes?.enter();else window.studioNotes?.leave();
 if(active==='speaking')ensureSpeakingScripts();
 syncMobileNav();
}
function activateMyLessonTab(tab,focus=false){if(!canViewMyNotes()||(tab==='speaking'&&(config.review||publicPage)))return;if(tab!=='speaking'&&currentStudioView==='myLessons'&&window.studioSpeakingSimulation?.canLeave()===false)return;if(tab==='materials'){if(config.review||publicPage)return;openMaterials().catch(e=>$('#studentMaterialsList').textContent=e.message);if(focus)$('#learningInboxOpen').focus();return;}
 if(currentStudioView!=='myLessons'){view('myLessons',false,{learningTab:tab,focusTab:focus});return;}
 if(activeLearningTab===tab){if(focus)selectMyLessonTab(tab,true);return;}
 selectMyLessonTab(tab,focus);
 if(!local&&!publicPage&&currentStudioView==='myLessons'){const u=new URL(location.href);u.searchParams.set('tab',tab);if(u.href!==location.href)history.pushState({},'',u.href)}
 if(tab==='journey')void refreshLearningProgress();
 if(tab==='vocab')loadVocabulary().catch(e=>setStudioNotice($('#vocabStatus'),e.message,'error'));
 if(tab==='lessons')loadHistory().catch(e=>$('#studentRecords').textContent=e.message);
}
$('#journeyTab').onclick=()=>activateMyLessonTab('journey');
// The tab keeps the notebook that is already open.
$('#vocabTab').onclick=()=>{if(!inNotebook(activeLearningTab))activateMyLessonTab('vocab')};
$('#speakingSimulationTab').onclick=()=>activateMyLessonTab('speaking');
function bindLearningTabKeys(root,config,activate){
 root.addEventListener('keydown',e=>{if(!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home','End'].includes(e.key)||!canViewMyNotes())return;
  const tabs=config.filter(([,id])=>$('#'+id).getClientRects().length);const current=tabs.findIndex(([,id])=>id===e.target.id);if(current<0)return;e.preventDefault();
  const next=e.key==='Home'?0:e.key==='End'?tabs.length-1:(current+(['ArrowLeft','ArrowUp'].includes(e.key)?-1:1)+tabs.length)%tabs.length;activate(tabs[next]);});
}
bindLearningTabKeys($('#myLessonTabs'),myLessonTabsConfig,([tab])=>activateMyLessonTab(tab,true));
bindLearningTabKeys($('#lessonWorkspaceTabs'),lessonWorkspaceTabsConfig,([tab,id])=>{activateMyLessonTab(tab);$('#'+id).focus();});
$('#lessonNotesSubTab').onclick=()=>activateMyLessonTab('lessons');

$('#reviewPerksOpen').onclick=()=>{const dialog=$('#reviewPerksDialog');resetStudioFeatureDescriptions(dialog);dialog.showModal();};
$('#reviewPerksClose').onclick=()=>$('#reviewPerksDialog').close();

// Private, server-backed drafts. The existing Save button is the only publishing action.
const activeNoteDrafts=new Map(), pendingNoteDrafts=new Set();
$('#teacherActivityLog').addEventListener('toggle',async()=>{if(!$('#teacherActivityLog').open||!admin||student||local||config.review)return;const identity=qaIdentity(),host=$('#teacherActivityItems'),status=$('#teacherActivityStatus');host.replaceChildren();status.textContent='불러오는 중…';try{const r=await api('admin/activity-log');if(identity!==qaIdentity()||currentStudioView!=='teacherProfile')return;for(const item of r.items)host.append(extraCard(item.action+' · '+item.student,seoulTimestamp(item.created)+' · '+item.detail));pageStudentCards(host,5);status.textContent=r.items.length?'':'변경 기록이 없습니다.'}catch(e){if(identity===qaIdentity())status.textContent=e.message}});

function noteDraftSnapshot(f){return {...StudioLessonNoteFields.snapshot(f,richValue(f)),...privateNoteChange(f)}}
// A private note may be saved before the lesson content exists. The refreshed draft
// no longer carries it once it equals the saved text.
async function savePrivateNoteOnly(f,owner,booking,text){
 await extraAction({action:'teacher_lesson_note',owner,booking,text});
 f.dataset.privateSaved=text;
 const draft=activeNoteDrafts.get(f);if(draft)queueNoteDraft(draft);
}
function noteDraftKey(x){return JSON.stringify(x)}
// Drafts save by themselves, so the ordinary states stay out of sight. Problems and a restored draft still show.
const quietNoteDraftStatus=/^(저장 중…|자동저장 준비됨|초안 불러오는 중…|✓ 초안 저장됨.*)$/;
function noteDraftStatus(s,message){if(activeNoteDrafts.get(s.form)===s){s.status.textContent=message;s.status.hidden=quietNoteDraftStatus.test(message);const failed=/실패|사용 불가/.test(message);if(s.retry)s.retry.hidden=!failed||!!s.loadFailed;if(s.copy)s.copy.hidden=!failed;s.keep.hidden=!s.conflict;s.load.hidden=!s.conflict?.draft;}}
function applyNoteDraft(s,d){StudioLessonNoteFields.applyDraft(s.form,d);s.form.elements.teacher_private.value=Object.hasOwn(d,'teacher_private')?d.teacher_private:s.form.dataset.privateSaved||'';syncPrivateNote(s.form);setRichEditor(s.form,d.text||'',d.rich);syncNoteWritingSummaries(s.form);showPreviousHomework(s.form);s.last=noteDraftKey(noteDraftSnapshot(s.form));}
// Homework saved after this draft fills the draft's empty field.
function draftWithHomework(s,d){
 const draft=d.draft;
 if(s.form.id!=='inlineNoteForm'||hasLessonHomework(draft.hw_previous))return draft;
 const when=s.booking==='new-date-note'&&draft.lesson_date?{date:draft.lesson_date,start:draft.lesson_start||'00:00'}:null;
 const value=lateHomework(previousHomeworkSource(allNotesData,allNoteBookings,s.owner,s.booking,Date.now(),when),d.history?.[0]?.updated);
 return value?{...draft,hw_previous:value}:draft;
}
function noteDraftHistory(s,history){if(activeNoteDrafts.get(s.form)!==s)return;s.versions.replaceChildren();for(const v of history||[])s.versions.add(new Option(seoulTimestamp(v.updated),String(v.id)));s.history.hidden=!s.versions.options.length;}
function stopDraftWatch(s){s.saves.cancel();s.observer?.disconnect();s.form.removeEventListener('input',s.onInput);s.paused=true;}
function watchNoteDraft(s){s.paused=false;s.form.addEventListener('input',s.onInput);const editor=s.form.querySelector('.rich-editor');if(editor){s.observer=new MutationObserver(s.onInput);s.observer.observe(editor,{childList:true,subtree:true,characterData:true,attributes:true});}}
function queueNoteDraft(s){if(s.paused||!admin||student||activeNoteDrafts.get(s.form)!==s)return;try{const draft=noteDraftSnapshot(s.form),key=noteDraftKey(draft);if(key===s.last&&!s.pending&&!s.saves.flight)return;s.pending=draft;pendingNoteDrafts.add(s);if(s.conflict)return;noteDraftStatus(s,'저장 중…');s.saves.schedule();}catch(e){noteDraftStatus(s,e.message);}}
// A second window changed this draft. Nothing is overwritten until the teacher chooses.
function noteDraftConflictMessage(s){return s.conflict.draft?'다른 창에서 이 일지의 초안이 바뀌었습니다. 남길 내용을 골라 주세요.':'다른 창에서 이미 저장했거나 삭제한 초안입니다. 일지 목록을 확인해 주세요.'}
function noteDraftConflictError(s){return Object.assign(Error(noteDraftConflictMessage(s)),{draftConflict:true})}
function showNoteDraftConflict(s,latest){s.conflict=latest;noteDraftHistory(s,latest.history);noteDraftStatus(s,noteDraftConflictMessage(s));}
function readNoteDraft(s){return api('admin/lesson-note-draft',{action:'get',owner:s.owner,booking:s.booking})}
async function sendNoteDraft(s,draft){
 const send=()=>api('admin/lesson-note-draft',{action:'save',owner:s.owner,booking:s.booking,expected:s.version,editor:s.editor,save_number:++s.saveNumber,draft});
 try{return await send()}
 catch(e){
  if(e.httpStatus!==409)throw e;
  const latest=await readNoteDraft(s);
  // Saving the lesson note clears its draft. When only that answer was lost, start a new draft.
  if(!latest.version&&s.published){s.version=0;return send()}
  showNoteDraftConflict(s,latest);
  throw noteDraftConflictError(s);
 }
}
// Both choices keep the other version in 수정 기록.
async function resolveNoteDraftConflict(s,useOther){
 if(!s.conflict||s.resolving||activeNoteDrafts.get(s.form)!==s)return;
 s.resolving=true;s.keep.disabled=s.load.disabled=true;
 const other=s.conflict;
 try{
  s.pending=noteDraftSnapshot(s.form);s.last='';s.version=other.version;s.conflict=null;
  noteDraftStatus(s,'저장 중…');
  await flushNoteDraft(s);
  if(!useOther||activeNoteDrafts.get(s.form)!==s)return;
  stopDraftWatch(s);applyNoteDraft(s,other.draft);s.last='';watchNoteDraft(s);queueNoteDraft(s);
 }catch(e){if(!s.conflict)showNoteDraftConflict(s,other);}
 finally{s.resolving=false;s.keep.disabled=s.load.disabled=false}
}
async function writeNoteDraft(s){
 if(!s.loaded)await s.ready;
 if(!s.pending||!admin||student)return false;
 if(s.loadFailed)throw Error('초안 버전을 확인하지 못했습니다. 편집 내용을 보관하고 다시 열어 주세요.');
 if(s.conflict)throw noteDraftConflictError(s);
 const draft=s.pending,key=noteDraftKey(draft);
 s.pending=null;
 if(key===s.last){noteDraftStatus(s,'✓ 초안 저장됨 · 학생에게는 아직 안 보임');return true}
 try{
  const d=await sendNoteDraft(s,draft);
  s.published=false;s.version=d.version;s.last=key;noteDraftHistory(s,d.history);
  noteDraftStatus(s,s.pending?'저장 중…':'✓ 초안 저장됨 · 학생에게는 아직 안 보임');
  return true;
 }catch(e){
  if(!s.pending)s.pending=draft;
  pendingNoteDrafts.add(s);noteDraftStatus(s,s.conflict?e.message:'저장 실패 · '+e.message);throw e;
 }
}
async function flushNoteDraft(s){
 s.saves.cancel();
 if(!s.loaded)await s.ready;
 await s.saves.settle();
}
function detachNoteDraft(f){const s=activeNoteDrafts.get(f);if(!s)return;queueNoteDraft(s);stopDraftWatch(s);activeNoteDrafts.delete(f);if(s.pending||s.saves.flight)flushNoteDraft(s).catch(()=>{});}
function forgetNoteDraft(f){const s=activeNoteDrafts.get(f);if(!s)return;stopDraftWatch(s);s.pending=null;pendingNoteDrafts.delete(s);activeNoteDrafts.delete(f);s.panel.remove();}
async function pauseNoteDraft(f){const s=activeNoteDrafts.get(f);if(!s)return;queueNoteDraft(s);stopDraftWatch(s);try{await flushNoteDraft(s)}catch(e){if(s.conflict)s.panel.scrollIntoView({block:'center'});throw e}s.published=s.booking!=='new-date-note';}
function resumeNoteDraft(f){const s=activeNoteDrafts.get(f);if(!s||!s.paused)return;watchNoteDraft(s);}
function beginNoteDraft(f,owner,booking){const active=activeNoteDrafts.get(f),prior=[...pendingNoteDrafts].find(s=>s.owner===owner&&s.booking===booking)||active;if(active)detachNoteDraft(f);f.querySelector('.note-draft-panel')?.remove();if(!admin||student||local||config.review||!owner||!booking)return;
 const panel=make('div','note-draft-panel'),status=make('span','tiny','초안 불러오는 중…'),history=make('details','note-draft-history'),summary=make('summary','tiny','수정 기록'),versions=make('select');versions.setAttribute('aria-label','저장된 초안 수정 기록');const restore=button('복원','secondary compact-action',async()=>{if(activeNoteDrafts.get(f)!==s||!versions.value)return;try{stopDraftWatch(s);await flushNoteDraft(s);const latest=await api('admin/lesson-note-draft',{action:'get',owner,booking});const d=await api('admin/lesson-note-draft',{action:'version',owner,booking,version:Number(versions.value)});if(activeNoteDrafts.get(f)!==s)return;s.version=latest.version;applyNoteDraft(s,d.draft);s.last='';watchNoteDraft(s);queueNoteDraft(s);history.open=false;}catch(e){noteDraftStatus(s,e.message);resumeNoteDraft(f);}});history.append(summary,versions,restore);status.hidden=history.hidden=true;const retry=button('다시 저장','secondary compact-action',()=>flushNoteDraft(s).catch(e=>noteDraftStatus(s,'저장 실패 · '+e.message))),copy=button('복구용 복사','secondary compact-action',async()=>{if(!admin||student||activeNoteDrafts.get(f)!==s)return;const draft=noteDraftSnapshot(f);try{await copyStudioText([draft.title,draft.teaching_materials,draft.hw_previous,draft.text,draft.hw_today].filter(Boolean).join('\n\n'));noteDraftStatus(s,'복사했습니다. 저장 실패 상태라면 편집창을 유지해 주세요.')}catch(e){noteDraftStatus(s,'저장 실패 · 복사할 수 없습니다. 편집창을 유지해 주세요.')}});const keep=button('이 창 내용 사용','secondary compact-action',()=>resolveNoteDraftConflict(s,false)),load=button('다른 창 내용 사용','secondary compact-action',()=>resolveNoteDraftConflict(s,true));retry.hidden=copy.hidden=keep.hidden=load.hidden=true;panel.append(status,keep,load,retry,copy,history);(f.id==='inlineNoteForm'?f.querySelector('.lesson-note-actions'):f).prepend(panel);
 const s={form:f,owner,booking,panel,status,history,versions,retry,copy,keep,load,conflict:null,published:false,editor:crypto.randomUUID(),saveNumber:0,version:0,last:noteDraftKey(noteDraftSnapshot(f)),pending:null,loaded:false,paused:false};
 s.saves=StudioAutosave.createQueue({
  delay:1800,drain:true,valid:()=>!!admin&&!student,pending:()=>!!s.pending,
  write:()=>writeNoteDraft(s),onIdle:()=>{if(!s.pending)pendingNoteDrafts.delete(s)}
 });
 s.onInput=()=>queueNoteDraft(s);activeNoteDrafts.set(f,s);watchNoteDraft(s);
 s.ready=(async()=>{try{if(prior&&(prior.saves.flight||prior.pending)){try{await flushNoteDraft(prior)}catch(e){if(prior.owner===owner&&prior.booking===booking&&!prior.conflict)throw e;}}const d=await api('admin/lesson-note-draft',{action:'get',owner,booking});s.version=d.version;s.loaded=true;if(activeNoteDrafts.get(f)!==s)return;const edited=noteDraftKey(noteDraftSnapshot(f))!==s.last;if(!edited&&prior?.conflict&&prior.pending&&prior.owner===owner&&prior.booking===booking){
  // Reopened with the choice still open: bring back the text this window had.
  applyNoteDraft(s,prior.pending);s.last='';s.pending=prior.pending;pendingNoteDrafts.delete(prior);pendingNoteDrafts.add(s);showNoteDraftConflict(s,d);return;
 }if(edited&&!s.pending)queueNoteDraft(s);if(d.draft&&!s.pending&&!edited){applyNoteDraft(s,draftWithHomework(s,d));noteDraftStatus(s,'✓ 저장된 초안 복원됨 · 학생에게는 아직 안 보임');}else noteDraftStatus(s,s.pending?'저장 중…':'자동저장 준비됨');noteDraftHistory(s,d.history);if(s.pending)queueNoteDraft(s);}catch(e){s.loaded=true;s.loadFailed=true;noteDraftStatus(s,'자동저장 사용 불가 · '+e.message);}})();
}
window.addEventListener('online',()=>{for(const s of pendingNoteDrafts)if(s.pending)flushNoteDraft(s).catch(()=>{});});
window.addEventListener('beforeunload',e=>{if([...pendingNoteDrafts].some(s=>s.pending||s.saves.flight)){e.preventDefault();e.returnValue='';}});

function openPrivateStudentDialog(owner=null){
    const epoch=studentDirectoryEpoch;
    const active=()=>inStudentDirectory()&&epoch===studentDirectoryEpoch&&
     (owner?isManagedStudent(owner.id,epoch):!extraOwner);
    if(local||!active())return;
    const d=make('dialog','studio-compact-dialog'), f=make('form');
    const title=owner?'Link account':'Add student',heading=make('div','studio-heading-caption');
    d.setAttribute('aria-label',title);
    heading.append(make('h2','',title),make('p','tiny',owner?'가입 전에는 이메일을 연결하고, 이미 가입한 회원은 본인 확인 후 기존 기록을 병합할 수 있습니다.':'학생은 로그인할 수 없으며 관리자만 기록을 관리합니다. 초대 이메일은 보내지 않습니다.'));
    f.append(heading);
    function field(label,name,type,value,required=false){const l=make('label','',label),i=document.createElement('input');i.name=name;i.type=type;i.value=value||'';i.required=required;i.maxLength=name==='name'?100:name==='phone'?40:200;l.append(i);f.append(l);return i;}
    const name=owner?null:field('Name','name','text','',true);
    const email=field(owner?'Student email (optional)':'Signup email (optional)','email','email',owner?.email);
    const phone=owner?null:field('Phone (optional)','phone','tel','');
    const label=make('label','check'),check=document.createElement('input');check.type='checkbox';label.append(check,document.createTextNode('학생 본인의 이메일임을 확인했습니다.'));f.append(label);
    const sync=()=>{label.hidden=!email.value.trim();check.required=!!email.value.trim();};email.oninput=()=>{check.checked=false;sync()};sync();
    const status=make('p','message'),buttons=make('div','board-actions'),save=submitButton('Save');
    const close=button('Cancel','secondary',()=>d.close());buttons.append(save,close);f.append(buttons,status);d.append(f);
    f.onsubmit=async e=>{
     e.preventDefault();
     if(save.disabled||!d.open)return;
     if(!active()){status.textContent=reselectStudentMessage;return}
     save.disabled=close.disabled=true;
     status.textContent='저장 중…';
     try{
      const payload={action:owner?'link':'create',student_id:owner?.id,name:name?.value,phone:phone?.value,email:email.value.trim(),confirmed:check.checked};
      let result=await api('admin/private-student',payload);
      if(!d.open||!active())return;
      if(result.merge_required){
       const t=result.target;
       const details=[t.name,t.email,t.phone?'휴대폰: '+t.phone:''].filter(Boolean).join('\n');
       if(!window.confirm('비공개 프로필: '+owner.name+'\n\n기존 회원:\n'+details+'\n\n같은 학생이 맞습니까? 수강권, 예약, 수업일지 등 기존 기록을 이 회원에게 병합합니다. 로그인 정보와 비공개 메모의 공개 범위는 유지됩니다.')){status.textContent='병합하지 않았습니다.';return}
       result=await api('admin/private-student',{...payload,action:'merge',target_id:t.id,merge_confirmed:true});
       if(!d.open||!active())return;
      }
      d.close();
      if(openManagedStudent(result.student_id)&&result.merged)setStudioNotice($('#extraStatus'),'기존 회원 계정에 기록을 병합했습니다.','success');
     }catch(err){if(d.open&&active())status.textContent=err.message}
     finally{save.disabled=close.disabled=false}
    };
    showTemporaryDialog(d);
}
$('#addPrivateStudent').onclick=()=>openPrivateStudentDialog();

function mountSpeakingSummary(data,owner){
 const previous=$('#adminSpeakingSummary'),details=$('#adminStudentDetails'),person=rosterStudent(data,owner);
 if(!details||local||!admin||student||!person||person.invited_pending){
  previous?.remove();return;
 }
 if(previous?.dataset.owner===String(owner))return;
 previous?.remove();
 const summary=speakingProgress(owner,true);
 summary.id='adminSpeakingSummary';summary.dataset.owner=owner;
 summary.dataset.studentPane='overview';
 details.after(summary);
}
$('#teacherLogout').addEventListener('click',()=>$('#adminSpeakingSummary')?.remove());

// Shared summaries use the same labels and calculations in My Progress and the student directory.
function speakingProgress(owner,teacher=false){
 const box=make('details','insight-detail'),heading=make('summary','','모의고사 결과');
 if(!teacher)heading.dataset.actionIcon='clipboard';
 const body=make('div');box.append(heading,body);
 const valid=()=>box.isConnected&&box.open&&(teacher?isManagedStudent(owner):!admin&&student?.id===owner&&studioLearningInteractive());
 const labels={task:'문항 요구사항',grammar:'문법',vocabulary:'어휘',organization:'답변 구성',detail:'구체적 근거',transcript_match:'지문 일치'};
 let version=0,wanted=null,reopen='';
 function paint(rows){
  body.replaceChildren();
  if(!rows.length){body.append(make('p','tiny',teacher?'저장된 결과가 없습니다.':'시험 종료 후 결과를 저장하면 여기에 표시됩니다.'));return;}
  for(const exam of ['opic','toss']){
   const history=rows.filter(row=>row.exam===exam);
   if(!history.length)continue;
   const name=exam==='opic'?'OPIc':'TOEIC Speaking';
   const bands=history.filter(r=>r.band).slice(0,5).reverse().map(r=>r.band);
   body.append(make('h4','',name));
   const comparisons=make('div'),attempts=new Map();
   body.append(comparisons);
   const kit=studioSpeakingKit(true).then(view=>{
    if(!valid()||!comparisons.isConnected)return;
    const ports=teacher?null:speakingStudentPorts(view,owner,()=>valid()&&comparisons.isConnected);
    const chart=make('div');comparisons.append(chart);
    if(ports)void view.overview(chart,exam,history,ports,r=>{
     const row=attempts.get(r.attempt);if(row){row.open=true;row.scrollIntoView({block:'nearest'});}
    });
    view.compare(comparisons,history,ports);
    return {view,ports};
   }).catch(()=>{comparisons.textContent='비교 화면을 불러올 수 없습니다.';});
   if(bands.length)body.append(make('p','','답변 내용 기준 예상 범위 · '+bands.join(' → ')),make('p','tiny','공식 점수가 아니며 발음과 억양은 반영하지 않습니다.'));
   const groups=new Map(),grammar={article:'관사',tense:'시제',agreement:'주어와 동사의 일치',preposition:'전치사',plural:'단수·복수'};
   const recent=history.slice(0,5);
   for(const t of recent.flatMap(r=>r.tasks)){
    if(!t.assessed)continue;
    if(!groups.has(t.task))groups.set(t.task,{task:t.task,n:0,miss:0,details:new Map()});
    const g=groups.get(t.task);g.n++;
    if(t.issues.some(key=>['task','transcript_match'].includes(key)))g.miss++;
    for(const key of t.issues){
     const notes=key==='grammar'&&t.grammar?.length?t.grammar.map(tag=>grammar[tag]):[labels[key]];
     for(const note of notes)g.details.set(note,(g.details.get(note)||0)+1);
    }
   }
   const ranked=[...groups.values()].sort((a,b)=>b.miss/b.n-a.miss/a.n||b.n-a.n);
   const strong=ranked.find(g=>g.n>=2&&!g.miss);
   if(strong)body.append(make('p','','강점 · '+strong.task+' · 분석 '+strong.n+'문항 모두 과제 수행 관련 지적 없음'));
   const focus=ranked.find(g=>g.details.size);
   if(focus){
    const [category,count]=[...focus.details].sort((a,b)=>b[1]-a[1])[0];
    body.append(make('p','','최근 최대 5회 · '+focus.task+' · '+category+' '+count+'/'+focus.n+'문항'));
    if(teacher)body.append(make('p','','수업 제안 · '+focus.task+' 답변에서 '+category+' 점검하기'),make('p','','과제 제안 · '+focus.task+' 3문항 녹음 후 '+category+'에 집중해 다시 답하기'));
   }
   const trend=recent.slice().reverse().map(r=>r.tasks.filter(t=>t.assessed)).filter(list=>list.length)
    .map(list=>list.filter(t=>t.issues.includes('grammar')).length+'/'+list.length);
   if(trend.length)body.append(make('p','','문법 지적 문항 / 분석 문항 · '+trend.join(' → ')));
   for(const r of history){
    const row=make('details','insight-detail'),date=new Date(r.created*1000).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false});
    const n=r.tasks.filter(t=>t.recorded).length;
    row.append(make('summary','',date+' · '+(r.mode==='practice'?'연습':'실전')+' · '+n+'/'+r.tasks.length+'문항'+(r.band?' · '+r.band:'')));
    row.append(make('p','','목표 '+(r.goal||'미정')+' · 문항당 평균 녹음 '+Math.round(r.seconds/Math.max(1,n))+'초'));
    if(r.samples)row.append(make('p','','텍스트 '+r.samples+'문항 · 분당 약 '+r.wpm+'단어 · 서로 다른 단어 '+r.distinct+'/'+r.words+'개 · 추임새 '+r.fillers+'회'));
    if(r.audioSamples)row.append(make('p','','녹음 '+r.audioSamples+'문항 · 2초 이상 내부 묵음 약 '+r.pauses+'회'));
    const points=r.tasks.flatMap((t,i)=>t.issues.length?[(i+1)+'번 '+t.task+' · '+t.issues.map(k=>labels[k]).join(', ')]:[]);
    for(const point of points)row.append(make('p','',point));
    // Mock exam guests agreed that the teacher can open their recordings and answers.
    if(teacher&&r.archived&&(r.guest||String(owner).startsWith('mockguest_'))){
     const answers=make('div');row.append(answers);
     kit.then(module=>{
      if(module&&valid()&&answers.isConnected)module.view.answerView(answers,owner,r,valid,module.view.bridge(owner,valid,{teacher:true,readOnly:true}));
     }).catch(()=>{answers.textContent='답변을 불러올 수 없습니다.';});
    }
    if(!teacher){
     const tools=make('div','board-actions');
     if(r.archived){
      const answers=make('div');row.append(answers);
      kit.then(module=>{
       if(!module||!valid()||!answers.isConnected)return;
       const saved=module.view.answerView(answers,owner,r,valid,module.ports,history);
       if(wanted!==r.attempt)return;
       wanted=null;row.open=true;
       void saved.open().then(()=>{if(row.isConnected)row.scrollIntoView({block:'start'});});
      }).catch(()=>{answers.textContent='답변을 불러올 수 없습니다.';});
     }else row.append(make('p','tiny','요약만 저장된 기록입니다.'));
     if(r.guest&&r.archived&&r.tasks.some(t=>t.recorded&&!t.assessed&&t.task!=='Read aloud'))tools.append(finishGuestFeedback(r,row));
     tools.append(button('삭제','secondary',()=>{
      if(valid()&&confirm('이 결과와 저장한 녹음, 답변, 피드백을 삭제할까요? 수업 기록에서도 사라집니다.'))void load({action:'delete',attempt:r.attempt,account:owner});
     }));
     row.append(tools);
    }
    if(reopen?reopen===r.attempt:!teacher&&r.guest&&r===history[0])row.open=true;
    attempts.set(r.attempt,row);body.append(row);
   }
  }
 }
 // An exam taken before signing up keeps its answers, so the remaining feedback can be added here.
 function finishGuestFeedback(r,row){
  const note=make('p','tiny');note.setAttribute('role','status');row.append(note);
  const current=()=>valid()&&row.isConnected;
  const start=button('나머지 피드백','primary',async()=>{
   if(start.disabled||!current())return;
   start.disabled=true;
   let done=0,message='';
   try{
    if(!await requestStudyNotice('speaking',{preferRemember:true,current})||!current())return;
    const kit=await studioSpeakingKit(true),answers=await kit.bridge(owner,current).answers(r);
    const waiting=answers.flatMap((a,i)=>a.recorded&&a.transcript&&!a.suggested&&r.tasks[i].task!=='Read aloud'?[i]:[]);
    if(!waiting.length)message='텍스트로 변환된 답변이 없어요.';
    for(const position of waiting){
     if(!current())return;
     note.textContent='AI 피드백 작성 중… '+(done+1)+'/'+waiting.length;
     await api('studio/speaking-saved-feedback',{account:owner,attempt:r.attempt,position,consent:true});done++;
    }
   }catch(error){message=error.message;}
   finally{
    start.disabled=false;
    if(current()){if(done){reopen=r.attempt;await load();if(message)body.prepend(make('p','',message));}else note.textContent=message;}
   }
  });
  return start;
 }
 async function load(payload){
  const seq=++version;
  body.replaceChildren(make('p','tiny','불러오는 중…'));
  try{
   const response=await api('studio/speaking-results'+(teacher?'?owner='+encodeURIComponent(owner):''),payload);
   if(valid()&&version===seq&&(teacher||response.account===String(owner)))paint(response.rows);
  }catch{if(valid()&&version===seq)body.replaceChildren(make('p','','결과를 확인할 수 없습니다. 잠시 후 다시 열어 주세요.'));}
 }
 box.ontoggle=()=>{if(valid())void load();else{version++;body.replaceChildren();}};
 // A notice opens its own report. Setting open starts the usual load.
 box.openAttempt=attempt=>{wanted=attempt;if(box.open)void load();else box.open=true;};
 return box;
}

// A note is a separate, explicit text save. It never archives the recording or
// initiates analysis. Use the same attempt key before and after “결과 저장”.
function speakingNotebook({exam,mode,attempt},i,prompt,valid){
 if(!attempt||!canUseVocabulary()||window.studioStudentPreview)return;
 const origin={source_kind:'speaking',source_id:attempt,source_exam:exam,source_mode:mode,source_question:i+1};
 const mistakeOrigin={...origin,source_prompt:prompt};
 function actions(read=()=>({})){
  const row=make('div','notebook-quick-actions');
  row.setAttribute('role','group');row.setAttribute('aria-label',(i+1)+'번 노트');
  const available=()=>row.isConnected&&valid()&&canUseVocabulary()&&!window.studioStudentPreview;
  row.append(notebookDialogButton('vocab',()=>{
   if(available())openVocabularySaveDialog(read().word||'',null,origin);
  }),notebookDialogButton('mistake',()=>{
   if(!available())return;
   const {before='',after='',reason=''}=read();
   openMistakeSaveDialog(before,null,mistakeOrigin,{after:before===after?'':after,reason:reason.slice(0,1000)});
  }));
  return row;
 }
 return {origin:mistakeOrigin,actions,selection:roots=>notebookSelectionTools(roots,mistakeOrigin)};
}

// The saved question remains useful even if the learner never archived the
// session. Load the original answer only through the owner's private archive.
async function openSpeakingNotebookSource(item){
 if(!canUseVocabulary()||window.studioStudentPreview)return;
 const owner=String(student.id),i=item.source_question-1;
 const title=(item.source_exam==='opic'?'OPIc':'TOEIC Speaking')+' · '+item.source_question+'번';
 const dialog=make('dialog','studio-compact-dialog'),head=make('div','month'),body=make('div','sr-answers');
 const valid=()=>dialog.open&&canUseVocabulary()&&String(student?.id)===owner&&!window.studioStudentPreview;
 dialog.setAttribute('aria-label',title);
 head.append(make('h2','',title),button('닫기','secondary',()=>dialog.close()));
 const status=make('p','tiny','저장된 결과를 확인하고 있어요.');status.setAttribute('role','status');
 if(item.source_prompt)body.append(make('p','sr-question',item.source_prompt));
 body.append(status);dialog.append(head,body);showTemporaryDialog(dialog);
 try{
  const kit=await import('/static/speaking-kit/bridge.js');
  const ports=kit.bridge(owner,valid,{readOnly:true});
  const result=(await ports.results()).find(r=>r.attempt===item.source_id&&r.exam===item.source_exam&&r.mode===item.source_mode);
  if(!valid())return;
  if(!result?.archived||!result.tasks[i]){status.textContent='저장된 모의고사 결과가 없어요.';return;}
  const answer=(await ports.answers(result))[i];
  if(!valid())return;
  if(!answer)throw Error();
  body.replaceChildren(kit.reviewCard(result,i,answer,ports,true));
 }catch{if(valid())status.textContent='저장된 답변을 불러올 수 없어요.';}
}

// Studio integration boundary. Portable speaking widgets never receive global session objects.
function speakingStudentPorts(view,owner,valid){
 const check=()=>valid()&&String(student?.id)===String(owner)&&!admin&&studioLearningInteractive();
 const run=async options=>{
  if(!check())return;
  activateMyLessonTab('speaking',true);
  if(!window.studioSpeakingSimulation)await ensureSpeakingScripts();
  if(String(student?.id)!==String(owner)||!window.studioSpeakingSimulation)throw Error('연습 화면을 불러오지 못했습니다.');
  window.studioSpeakingSimulation.launch(options);
 };
 const passages=speakingPassages(check);
 return view.bridge(owner,check,{
  ...(window.studioSampleSession?{request:(path,data)=>api('studio/speaking-'+path,data)}:{}),
  refresh:()=>{if(check())void refreshLearningOverview();},
  practice:(exam,task,r,minutes)=>run({exam,task,r,minutes}),
  retry:(r,i,a)=>run({exam:r.exam,r,i,a}),
  notebook:(r,i,a)=>speakingNotebook(r,i,a.question,check),
  stop:passages.stop,
  passage:passages.mount,
  feedback:(text,kind)=>studioFeedbackList(text,{kind,separator:/\n+/})
 });
}
