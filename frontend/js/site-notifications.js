// Lessons can end while the workspace stays open, without a notification arriving.
function refreshTeacherBadges(){
 if(qaIdentity()!=='teacher'||document.hidden)return;
 refreshQuestionBadge();
 teacherWorkspaceActions.refreshVisible();
}
setInterval(refreshTeacherBadges,30000);window.addEventListener('focus',refreshQuestionBadge);


let giftChoiceTarget=null;
let teacherNoticeRevision=null,teacherNoticeChecking=false;
let siteNoticeIdentity='',siteNoticeRows=[],siteNoticePage=1,siteNoticeBusy=false,siteNoticeGeneration=0,siteNoticeOpenPending=false,siteNoticeFilter='all',siteNoticeWrites=0,siteNoticeWriteVersion=0;
function localNoticeVisibility(identity,items,data){
 const key='blissful-dismissed-notices:'+identity;let dismissed=new Set();
 try{dismissed=new Set(JSON.parse(localStorage.getItem(key)||'[]'))}catch{}
 if(data?.action==='dismiss'||data?.action==='dismiss_all'){
  const wanted=new Set(data.ids||[]);
  for(const r of items)if(data.action==='dismiss_all'||wanted.has(r.id))dismissed.add(r.id);
  localStorage.setItem(key,JSON.stringify([...dismissed]));
 }
 const visible=items.filter(r=>!dismissed.has(r.id)).slice(0,100);
 return {items:visible,unread:visible.filter(r=>!r.read).length};
}
async function siteNoticeApi(data){if(!local)return api('studio/notification-center',data);const identity=qaIdentity(),teacher=identity==='teacher';if(!identity)throw Error('먼저 로그인해 주세요.');let rows=extraRows();const notes=rows.filter(r=>r.kind==='note');const field=teacher?'teacher_read':'student_read';const wanted=new Set(data?.ids||[]);if(data&&!data.action){rows=rows.map(m=>m.kind==='note_question'&&wanted.has('qa:'+m.id)&&m.sender===(teacher?'student':'teacher')&&notes.some(n=>n.id===m.note_id&&n.owner===m.owner&&(teacher||n.owner===student?.id))?{...m,[field]:teacher?data.read!==false:true}:m);extraSave(rows)}const items=rows.filter(m=>m.kind==='note_question'&&m.sender===(teacher?'student':'teacher')&&(teacher||m.owner===student?.id)&&notes.some(n=>n.id===m.note_id&&n.owner===m.owner)).map(m=>{const n=notes.find(n=>n.id===m.note_id);return {id:'qa:'+m.id,title:teacher?'새로운 수업 일지 질문':'수업 일지 질문에 답변이 도착했어요',detail:(teacher?(localStudents().find(u=>u.id===m.owner)?.name||'Member')+' · ':'')+(n.title||'Lesson notes'),created:m.created,read:!!m[field],target:'note',note_id:m.note_id}}).sort((a,b)=>b.created-a.created);return localNoticeVisibility(identity,items,data)}
// Opening a page syncs the menu again when the study code arrives. What was read a moment
// ago is still current; actions that change notices call refreshSiteNotices themselves.
const NAV_READ_GAP=3000;
let siteNoticeReadAt=-NAV_READ_GAP;
function syncSiteNotices(){const identity=qaIdentity();$('#siteNoticeBar').hidden=!identity;if(siteNoticeIdentity!==identity){siteNoticeIdentity=identity;siteNoticeReadAt=-NAV_READ_GAP;siteNoticeGeneration++;teacherNoticeRevision=null;siteNoticeOpenPending=false;siteNoticeRows=[];siteNoticePage=1;siteNoticeFilter='all';$('#siteNoticeCount').hidden=true;$('#siteNoticeList').replaceChildren();if($('#siteNoticeDialog').open)$('#siteNoticeDialog').close();if($('#giftChoiceDialog').open)$('#giftChoiceDialog').close();giftChoiceTarget=null}if(identity&&performance.now()-siteNoticeReadAt>=NAV_READ_GAP)refreshSiteNotices()}
function siteNoticeIcon(icon,label,action){
 const control=button('','site-notice-icon',action),glyph=make('span');
 control.setAttribute('aria-label',label);control.title=label;
 glyph.dataset.actionIcon=icon;glyph.setAttribute('aria-hidden','true');
 control.append(glyph);
 return control;
}
// Keep the normal numbered pager, reducing its middle window only when necessary.
function paintSiteNoticePager(batch){
 const host=$('#siteNoticePager'),list=$('#siteNoticeList');
 const change=p=>{siteNoticePage=p;list.scrollTop=0;paintSiteNotices()};
 for(let count=5;count>=1;count--){
  studioPager(host,batch,change,'numbers',count);
  const left=host.getBoundingClientRect().left;
  if(!host.clientWidth||host.scrollWidth<=host.clientWidth+1&&
   [...host.children].every(e=>e.getBoundingClientRect().left>=left-1))break;
 }
 host.dataset.width=String(host.clientWidth);
}
const siteNoticePagerObserver=new ResizeObserver(entries=>{
 const host=entries[0].target,width=host.clientWidth;
 if(width&&host.dataset.width!==String(width)&&$('#siteNoticeDialog').open){
  const rows=qaIdentity()==='teacher'&&siteNoticeFilter==='unread'?siteNoticeRows.filter(r=>!r.read):siteNoticeRows;
  paintSiteNoticePager(studioListPage(rows,siteNoticePage,6));
 }
});
siteNoticePagerObserver.observe($('#siteNoticePager'));
function siteNoticeTime(created){
 const date=new Date(Number(created)*1000),time=make('time','notice-time');
 if(!Number.isFinite(date.getTime()))return time;
 const {year,month,day,hour,minute}=seoulMinuteParts(date);
 const stamp=month+'.'+day+' '+hour+':'+minute;
 time.dateTime=date.toISOString();
 time.title=year+'.'+stamp;
 time.textContent=year===today().slice(0,4)?stamp:time.title;
 return time;
}
function paintSiteNotices(){
 const el=$('#siteNoticeList'),teacher=qaIdentity()==='teacher',unread=siteNoticeRows.filter(r=>!r.read).length;
 const filter=$('#siteNoticeFilter');filter.hidden=!teacher;filter.value=teacher?siteNoticeFilter:'all';
 $('#siteNoticeSummary').textContent='읽지 않은 알림 '+unread+'개';$('#siteNoticeReadAll').disabled=!unread||siteNoticeWrites>0||siteNoticeOpenPending;
 const deleteAll=$('#siteNoticeDeleteAll');deleteAll.hidden=false;deleteAll.disabled=!siteNoticeRows.length||siteNoticeWrites>0||siteNoticeOpenPending;
 const rows=teacher&&siteNoticeFilter==='unread'?siteNoticeRows.filter(r=>!r.read):siteNoticeRows;
 el.replaceChildren();const batch=studioListPage(rows,siteNoticePage,6);siteNoticePage=batch.page;
 if(!rows.length)el.append(make('p','tiny',teacher&&siteNoticeFilter==='unread'?'읽지 않은 알림이 없습니다.':'아직 알림이 없습니다.'));
 for(const r of batch.items){
  const row=make('div','site-notice-item'+(r.read?'':' unread'));
  const b=button('','site-notice-row',()=>openSiteNotice(r));
  const line=make('span','notice-line');
  line.append(siteNoticeTime(r.created),make('span','notice-title',r.title));
  b.append(line,make('span','notice-detail',r.detail));
  if(r.target==='gift_selection')b.append(make('span','tiny','선택 기한: '+giftDate(r.selection_expires)+' · 음료 선택하기 ›'));
  const disabled=siteNoticeWrites>0||siteNoticeOpenPending;
  const del=siteNoticeIcon('close',r.title+' 삭제',()=>dismissSiteNotices([r.id]));
  del.title='알림 삭제';
  del.disabled=disabled;
  const actions=make('div','site-notice-actions');
  actions.append(del);
  if(teacher){
   const label=r.read?'안 읽음 처리':'읽음 처리';
   const read=siteNoticeIcon(r.read?'mail':'check',r.title+' '+label,async()=>{if(qaIdentity()!=='teacher'||siteNoticeWrites||siteNoticeOpenPending)return;try{await markSiteNotices([r.id],!r.read);refreshQuestionBadge()}catch(e){setStudioNotice($('#siteNoticeStatus'),e.message,'error')}});
   read.disabled=disabled;actions.append(read);
  }
  row.append(b,actions);el.append(row);
 }
 paintSiteNoticePager(batch);
}
function applySiteNotices(d){
 // Use the existing notice revision to invalidate counts without another polling timer.
 if(teacherNoticeRevision!=null&&d.revision!=null&&d.revision!==teacherNoticeRevision&&qaIdentity()==='teacher')
  notifyTeacherAttentionChanged();
 teacherNoticeRevision=d.revision??null;
 siteNoticeRows=d.items||[];
 noticePaymentApprovals(siteNoticeRows);
 const n=Number(d.unread)||0,b=$('#siteNoticeCount');
 b.textContent=n>99?'99+':String(n);
 b.hidden=!n;
 $('#siteNoticeBell').setAttribute('aria-label','알림 · 읽지 않은 알림 '+n+'개');
 if($('#siteNoticeDialog').open)paintSiteNotices();
}
async function checkTeacherNotices(){
 if(local||document.hidden||qaIdentity()!=='teacher'||teacherNoticeChecking||siteNoticeBusy||siteNoticeWrites||teacherNoticeRevision===null)return;
 const generation=siteNoticeGeneration;
 teacherNoticeChecking=true;
 try{
  const {revision}=await api('studio/notification-center?revision=1',null,'GET',{noStore:true});
  if(generation===siteNoticeGeneration&&qaIdentity()==='teacher'&&!document.hidden&&!siteNoticeWrites&&
     revision!=null&&revision!==teacherNoticeRevision)await refreshSiteNotices();
 }catch{
  // Keep the existing full refresh on focus and every minute as a fallback.
 }finally{teacherNoticeChecking=false}
}
async function refreshSiteNotices(){if(!qaIdentity()||siteNoticeBusy)return;siteNoticeBusy=true;siteNoticeReadAt=performance.now();const identity=qaIdentity(),gen=siteNoticeGeneration;const current=()=>identity===qaIdentity()&&gen===siteNoticeGeneration;try{const writesAtStart=siteNoticeWriteVersion;const d=await siteNoticeApi();if(!current()||siteNoticeWriteVersion!==writesAtStart||siteNoticeWrites>0)return;applySiteNotices(d);setStudioNotice($('#siteNoticeStatus'));if(siteNoticeOpenPending){siteNoticeOpenPending=false;const ids=(d.items||[]).filter(r=>!r.read).map(r=>r.id);if(ids.length){await markSiteNotices(ids);if(current())refreshQuestionBadge()}else if($('#siteNoticeDialog').open)paintSiteNotices()}}catch(e){if(current()){siteNoticeOpenPending=false;if($('#siteNoticeDialog').open){setStudioNotice($('#siteNoticeStatus'),e.message,'error');paintSiteNotices()}}}finally{siteNoticeBusy=false;if(qaIdentity()&&(!current()||siteNoticeOpenPending))refreshSiteNotices()}}
async function writeSiteNotices(data){const identity=qaIdentity();if(!identity||(!data.ids?.length&&data.action!=='dismiss_all'))return;const gen=siteNoticeGeneration;siteNoticeWrites++;siteNoticeWriteVersion++;if($('#siteNoticeDialog').open)paintSiteNotices();try{const d=await siteNoticeApi(data);if(identity===qaIdentity()&&gen===siteNoticeGeneration)applySiteNotices(d)}finally{siteNoticeWrites--;siteNoticeWriteVersion++;if($('#siteNoticeDialog').open)paintSiteNotices()}}
function markSiteNotices(ids,read=true){return writeSiteNotices({ids,read})}
async function dismissSiteNotices(ids,all=false){
 const identity=qaIdentity();if(!identity||siteNoticeWrites||siteNoticeOpenPending)return;
 if(all&&!confirm('모든 알림을 삭제할까요? 원본 기록은 유지됩니다.'))return;
 const dialog=$('#siteNoticeDialog'),list=$('#siteNoticeList');
 const index=[...list.children].indexOf(document.activeElement.closest('.site-notice-item'));
 try{await writeSiteNotices({ids,action:all?'dismiss_all':'dismiss'});if(identity===qaIdentity())setStudioNotice($('#siteNoticeStatus'),all?'모든 알림을 삭제했습니다.':'알림을 삭제했습니다.','success')}
 catch(e){if(identity===qaIdentity())setStudioNotice($('#siteNoticeStatus'),e.message,'error')}
 finally{
  // Repainting removes the focused button. Continue on a non-destructive target.
  if(dialog.open&&identity===qaIdentity()&&document.activeElement===document.body&&(all||index>=0)){
   const next=list.children[Math.min(index,list.children.length-1)];
   (next?.querySelector('.site-notice-row')||$('#siteNoticeClose')).focus();
  }
 }
}
const siteNoticeDeleteAll=siteNoticeIcon('trash','전체 삭제',()=>dismissSiteNotices([],true));siteNoticeDeleteAll.id='siteNoticeDeleteAll';siteNoticeDeleteAll.hidden=true;$('#siteNoticeReadAll').after(siteNoticeDeleteAll);
async function openSiteNotice(row) {
 const identity = qaIdentity(), target = row.target;
 try {
  if (target === 'gift_selection') {
   if (identity.startsWith('student:')) openGiftChoice(row);
   return;
  }
  if (target === 'note' && identity !== 'teacher') {
   $('#siteNoticeDialog').close();
   view('myLessons');
   selectMyLessonTab('vocab');
   await openQuestionConversation(row.note_id);
   if (!row.id.startsWith('qa:') && identity === qaIdentity()) await markSiteNotices([row.id]);
   return;
  }

  await markSiteNotices([row.id]);
  if (identity !== qaIdentity()) return;
  $('#siteNoticeDialog').close();
  if (['reader', 'garden'].includes(target) && $('#learningToolsDialog').open) $('#learningToolsDialog').close();
  switch (target) {
   case 'reader':
    view('teacherReaderPage');
    if (currentStudioView === 'teacherReaderPage' && !$('#readerLibrary').open) $('#readerLibraryOpen').click();
    return;
   case 'direct_message': await window.openDirectMessage(row.note_id || ''); return;
   case 'followers': studioFriends.openTab('followers'); return;
   case 'stories': await studioStories.openMine(); return;
   case 'garden_reports': view('neighborsPage'); return;
   case 'waterers': await studioFriends.waterers(); return;
   case 'neighbor_message': await studioFriends.openChat(row.note_id); return;
   case 'greenhouse': await studioFriends.visit(row.note_id); return;
   case 'journal_post': case 'journal_comment':
    if(!window.studioSevenBeatitudes)await ensureStudioScripts(null,true);
    if(identity===qaIdentity())window.studioSevenBeatitudes.openPost(row.note_id,target==='journal_comment');
    return;
   case 'materials': await openMaterials('', row.note_id); return;
   case 'contact': await studioSupport.open('','',row.note_id); return;
   case 'garden':
    view('myLessons');
    selectMyLessonTab('journey');
    await refreshGarden();
    return;
   case 'note': await openQuestionConversation(row.note_id); return;
   case 'exam_report':
    window.requestSavedExam?.(row.note_id);
    view('myLessons');
    selectMyLessonTab('journey');
    return;
  }
  if (identity === 'teacher' && target === 'payssam_connect') {
   window.StudioPayssamConnect.open();
   return;
  }
  if (identity === 'teacher' && target === 'teacher_health') {
   view('teacherProfile',false,{settingsTab:'system'});
   const panel = $('#systemStatusPanel');
   if (panel) {
    if (panel.open) $('#systemStatusRefresh').click();
    else panel.open = true;
    panel.scrollIntoView({block:'start'});
   }
   return;
  }
  if (identity === 'teacher' && ['teacher_calendar', 'teacher_students'].includes(target)) {
   if(target==='teacher_students'&&row.order_owner){
    openManagedStudent(row.order_owner,'payments');
   }else view(target === 'teacher_calendar' ? 'teacher' : 'extras');
   return;
  }
  if (row.post_id && ['board', 'daily'].includes(target)) {
   sharedTarget.page = target === 'daily' ? 'daily-beatitudes' : 'board';
   sharedTarget.post = row.post_id;
  }
  view(({board:'board', daily:'dailyBeatitudes', profile:'profile', booking:'student', reviews:'reviews'})[target] || 'profile');
 } catch (error) {
  if (identity === qaIdentity()) setStudioNotice($('#siteNoticeStatus'),error.message,'error');
 }
}
function openGiftChoice(r){if(!student||admin||local||Date.now()/1000>=r.selection_expires){setStudioNotice($('#siteNoticeStatus'),'음료 선택 기간이 종료되었습니다.','error');refreshSiteNotices();return}giftChoiceTarget={...r,identity:qaIdentity()};$('#giftChoiceForm').reset();$('#giftChoiceStatus').textContent='';$('#giftChoiceExpiry').textContent='선택 기한: '+giftDate(r.selection_expires);$('#siteNoticeDialog').close();$('#giftChoiceDialog').showModal()}
$('#giftChoiceClose').onclick=()=>$('#giftChoiceDialog').close();$('#giftChoiceDialog').addEventListener('close',()=>{giftChoiceTarget=null});
$('#giftChoiceForm').onsubmit=async e=>{e.preventDefault();const r=giftChoiceTarget,f=e.target,b=f.querySelector('button[type=submit]');if(!r||r.identity!==qaIdentity()||!f.elements.drink.value)return;if(!confirm('선택한 음료로 확정할까요? 이후 변경할 수 없습니다.'))return;b.disabled=true;try{await api('studio/gift-selection',{gift_id:r.gift_id,notification_id:r.id,drink:f.elements.drink.value});if(r.identity===qaIdentity()){ $('#giftChoiceDialog').close();await refreshSiteNotices();if(!$('#siteNoticeDialog').open)$('#siteNoticeDialog').showModal();paintSiteNotices();setStudioNotice($('#siteNoticeStatus'),'음료 선택이 완료되었습니다. 발송을 기다려 주세요.','success')}}catch(err){if(r.identity===qaIdentity())$('#giftChoiceStatus').textContent=err.message}finally{b.disabled=false}};
$('#siteNoticeBell').onclick=()=>{if(!qaIdentity())return;siteNoticePage=1;siteNoticeFilter='all';siteNoticeOpenPending=true;setStudioNotice($('#siteNoticeStatus'));$('#siteNoticeDialog').showModal();paintSiteNotices();refreshSiteNotices()};$('#siteNoticeFilter').onchange=()=>{siteNoticeFilter=$('#siteNoticeFilter').value;siteNoticePage=1;paintSiteNotices()};$('#siteNoticeClose').onclick=()=>$('#siteNoticeDialog').close();$('#siteNoticeReadAll').onclick=async()=>{try{await markSiteNotices(siteNoticeRows.filter(r=>!r.read).map(r=>r.id));refreshQuestionBadge()}catch(e){setStudioNotice($('#siteNoticeStatus'),e.message,'error')}};
$('#qaForm').elements.text.addEventListener('input',()=>{$('#qaCounter').textContent=$('#qaForm').elements.text.value.length+' / 3000'});
setInterval(checkTeacherNotices,5000);
setInterval(()=>{if(!document.hidden)refreshSiteNotices()},60000);window.addEventListener('focus',refreshSiteNotices);

