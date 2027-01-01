
let materialPageOwner='',materialPageRows=[],materialPageNotes=[],materialPageLessons=[],materialPageSelected='',materialEditing=false,materialPageEpoch=0,materialDetailEpoch=0,materialListPage=1,materialListPages=1,materialSearchTimer;
// Keep unsent materials in the current editor; never autosend or store private content locally.
let materialDraftBaseline=null,materialSaveBusy=false,materialEditVersion=0,materialEditorURL='',unlockMaterialForm=()=>{};
function materialDraftSnapshot(){const f=$('#materialNoteForm');return JSON.stringify([f.elements.lesson_id.value,f.elements.title.value,f.querySelector('.rich-editor')?.innerHTML||f.elements.text.value,attachmentField(f.elements.attachment).snapshot()]);}
function materialDraftDirty(){return materialEditing&&materialDraftBaseline!==materialDraftSnapshot()}
function leaveMaterialEditor(){if(qaIdentity()!=='teacher')return true;if(materialSaveBusy){setStudioNotice($('#materialSaveStatus'),'저장이 완료될 때까지 기다려 주세요.');return false}if(!materialEditing)return true;if(materialDraftDirty()&&!confirm('저장하지 않은 수업 자료 변경사항을 버릴까요?'))return false;materialEditing=false;materialDraftBaseline=null;return true}
window.addEventListener('beforeunload',e=>{if(qaIdentity()==='teacher'&&materialEditing&&(materialSaveBusy||materialDraftDirty())){e.preventDefault();e.returnValue=''}});
function clearTeacherWorkspace(page){
 if(page==='teacherNotesPage'){
  teacherNotesRequest++;
  $('#teacherNotesBody').replaceChildren();
  return;
 }
 if(page==='adminAllNotesPage'){resetNoteWritingLayout();allNotesEpoch++;allNotesOwner=null;allNoteRows=[];allNoteBookings=[];allNotesData=null;inlineNoteTarget=null;selectedNoteKey='';$('#adminAllNotesList').replaceChildren();$('#adminNotePreview').replaceChildren();detachNoteDraft($('#inlineNoteForm'));$('#inlineNoteForm').reset();clearPrivateNote($('#inlineNoteForm'));$('#inlineNoteForm').classList.add('hidden');}else if(page==='adminMaterialsPage'){materialPageEpoch++;materialDetailEpoch++;materialListPage=1;materialListPages=1;clearTimeout(materialSearchTimer);materialPageOwner='';materialPageRows=[];materialPageNotes=[];materialPageLessons=[];materialPageSelected='';materialEditing=false;materialDraftBaseline=null;materialEditVersion++;unlockMaterialForm();materialSaveBusy=false;$('#adminMaterialsList').replaceChildren();$('#adminMaterialPreview').replaceChildren();$('#materialNoteForm').reset();$('#materialNoteForm').classList.add('hidden');}}
// Teacher-only editors are initialized after the authenticated role is established.
$('#teacherProfileNav').onclick=()=>view('teacherProfile');$('#teacherReaderNav').onclick=()=>view('teacherReaderPage');
$('#adminAddPast').onclick=()=>editInlineNote();$('#inlineNoteCancel').onclick=()=>{resetNoteWritingLayout();detachNoteDraft($('#inlineNoteForm'));inlineNoteTarget=null;$('#inlineNoteForm').classList.add('hidden');paintAllStudentNotes()};
$('#inlineNoteForm').onsubmit=async e=>{
 e.preventDefault();
 const f=e.target,t=inlineNoteTarget,status=$('#inlineNoteStatus'),exit=e.submitter?.value==='exit';
 if(!admin||student||!t||t.owner!==allNotesOwner||f.dataset.saving)return;
 const unlock=lockLessonNoteActions(f);
 try{
  const files=attachmentField(f.elements.attachment);
  const x={action:t.historical?'historical_note':'note',owner:t.owner,booking:t.n?.booking||'',...noteDraftSnapshot(f),...await files.collect()};
  if(t.historical){if(!t.n?.booking)x.draft_booking='new-date-note';x.lesson_date=f.elements.lesson_date.value;x.lesson_start=f.elements.lesson_start.value;if(!validHistoricalDate(x.lesson_date,x.lesson_start))throw Error('Choose a valid lesson date.');}
  const memo=f.elements.teacher_private.value,memoOnly=onlyPrivateNote(f,x,files,!!t.n&&!t.n.unwritten&&!t.n.private_only);
  // A date note has no booking to hold the memo, so its date is saved with it, unseen by the student.
  const dated=t.historical&&(!x.booking||!!t.n.private_only);
  if(memoOnly&&x.booking&&(!dated||!memo.trim())){
   await savePrivateNoteOnly(f,t.owner,x.booking,memo);
   if(!admin||t!==inlineNoteTarget||t.owner!==allNotesOwner)return;
   setStudioNotice(status);studioToast('Private note를 저장했어요');
   if(exit||dated){resetNoteWritingLayout();detachNoteDraft(f);inlineNoteTarget=null;f.classList.add('hidden')}
   await renderAllStudentNotes();
   return;
  }
  if(dated)x.private_only=memoOnly&&!!memo.trim();
  if(!x.private_only&&!StudioLessonNoteFields.hasContent(x)&&!files.count())throw Error('수업 내용, 숙제 또는 비공개 메모를 입력해 주세요.');
  if(x.private_only)x.hw_previous='';
  if(!admin||t!==inlineNoteTarget)return;
  await pauseNoteDraft(f);
  if(!admin||student||t!==inlineNoteTarget||t.owner!==allNotesOwner){resumeNoteDraft(f);return}
  const saved=await extraAction(x),key=saved?.booking||x.booking;
  forgetNoteDraft(f);
  if(t!==inlineNoteTarget||!admin||t.owner!==allNotesOwner)return;
  const created=!t.n?.booking;
  if('teacher_private' in x)f.dataset.privateSaved=x.teacher_private;
  delete x.teacher_private;
  t.n={...t.n,...x,booking:key,unwritten:false,historical:t.historical,attachment:saved&&'attachment' in saved?saved.attachment:'attachment' in x?x.attachment:t.n?.attachment};
  delete t.n.attachment_files;
  selectedNoteKey=key;
  files.set(t.n.attachment);
  if(exit){resetNoteWritingLayout();inlineNoteTarget=null;f.classList.add('hidden')}
  else{setStudioNotice(status);beginNoteDraft(f,t.owner,key)}
  studioToast(x.private_only?'Private note를 저장했어요':'저장했어요');
  await renderAllStudentNotes();
  if(!exit&&inlineNoteTarget===t&&created){
   enhanceTeacherNoteForm(f,t.n,allNotesData,t.owner,key,allNoteBookings);
  }
 }catch(err){resumeNoteDraft(f);if(t===inlineNoteTarget){if(err.draftConflict)setStudioNotice(status);else setStudioNotice(status,err.message,'error')}}
 finally{unlock();refreshLessonNoteEmailButton(f)}
};

function paintMaterialStudentNotes(el,rows,review=false){
 el.replaceChildren(make('h3','',review?'Student Notes':'내 노트'));
 if(!rows.length)el.append(make('p','tiny','아직 작성한 노트가 없습니다.'));
 for(const n of rows){
  const box=make('div','material-student-note');
  const title=make('h3','',n.expression),note=make('p','',n.meaning);
  box.append(make('p','tiny',qaTimestamp(n.created)),title,note);
  if((review?qaIdentity()==='teacher':canUseVocabulary())&&(n.meaning||n.expression)?.trim()){
   box.append(passagePractice(n.expression||'My Notes',[note.textContent.trim()?note:title]));
  }
  el.append(box);
 }
}
function addMaterialStudentNote(r,refresh,parent=learningBody){const identity=qaIdentity();if(!identity.startsWith('student:')||!canUseVocabulary())return;const panel=make('form','learning-form');panel.append(make('h3','','내 노트'));const title=learningField(panel,'제목','expression','input',200),body=learningField(panel,'노트','meaning','textarea',1000);title.value=r.title.slice(0,200);const chosen=String(window.getSelection()?.toString()||'').trim();if(chosen)body.value=chosen.slice(0,1000);const status=make('p','message'),save=submitButton('저장', 'secondary');panel.append(save,button('취소','secondary',()=>panel.remove()),status);parent.prepend(panel);body.focus();panel.onsubmit=async e=>{e.preventDefault();if(identity!==qaIdentity())return;save.disabled=true;try{await api('studio/action',{action:'vocab_add',material_id:r.id,expression:title.value.trim(),meaning:body.value.trim()});if(identity!==qaIdentity())return;panel.remove();await refresh();loadVocabulary().catch(()=>{})}catch(err){status.textContent=err.message}finally{save.disabled=false}}}
async function openTeacherMaterials(owner,target='',lesson=null){
 if(qaIdentity()!=='teacher'||!leaveMaterialEditor())return;
 if(lesson&&lesson.student_id!==owner)return;
 if(view('adminMaterialsPage',false,{studentOwner:owner})===false)return;
 materialPageOwner=owner;materialPageSelected=target;materialListPage=1;
 materialEditing=false;materialPageLessons=[];
 $('#materialNoteForm').classList.add('hidden');
 $('#adminMaterialsSearch').value='';
 const label=lesson?teacherBookingName(lesson):classroomAlias(rosterStudent(extraData,owner));
 $('#adminMaterialsHeading').textContent=label+' · Lesson materials';
 $('#adminMaterialsList').textContent='Loading…';
 $('#adminMaterialPreview').replaceChildren();
 await refreshTeacherMaterials(!!target,lesson?.id);
}
async function refreshTeacherMaterials(jump=false,booking=''){
 const owner=materialPageOwner,epoch=++materialPageEpoch;
 materialDetailEpoch++;
 if(qaIdentity()!=='teacher'||!owner)return;
 const current=()=>epoch===materialPageEpoch&&owner===materialPageOwner&&qaIdentity()==='teacher';
 try{
  const q=new URLSearchParams({owner,page:String(materialListPage),q:$('#adminMaterialsSearch').value});
  if(jump&&materialPageSelected)q.set('target',materialPageSelected);
  const d=await learningApi('materials?'+q);
  if(!current())return;
  materialPageRows=d.items||[];materialPageLessons=d.lessons||[];
  materialListPage=d.page;materialListPages=d.pages;
  if(booking&&!materialEditing&&currentStudioView==='adminMaterialsPage'){
   if(!materialPageLessons.some(row=>row.id===booking)){
    $('#adminMaterialsList').textContent='선택한 수업을 찾을 수 없습니다. 캘린더에서 수업을 다시 선택해 주세요.';
    return;
   }
   editTeacherMaterial(null,booking);
   collapseLearningListOnMobile('adminMaterialsPage');
  }
  paintTeacherMaterials();
 }catch(err){if(current())$('#adminMaterialsList').textContent=err.message}
}
function paintTeacherMaterials(){const list=$('#adminMaterialsList');list.replaceChildren();const rows=materialPageRows;if(!rows.some(r=>r.id===materialPageSelected)&&!materialEditing)materialPageSelected=rows[0]?.id||'';for(const r of rows){const b=button('','teacher-list-row',()=>{if(!leaveMaterialEditor())return;materialPageSelected=r.id;paintTeacherMaterials();collapseLearningListOnMobile("adminMaterialsPage")});b.classList.toggle('selected',r.id===materialPageSelected);b.append(make('span','',r.title),make('small','tiny',r.lesson_date?'Lesson: '+r.lesson_date+(r.lesson_start?' · '+r.lesson_start:''):'General material'),...(r.attachment?.count>1?[make('small','tiny','파일 '+r.attachment.count+'개')]:[]),make('small','tiny','Sent: '+qaTimestamp(r.created)));list.append(b)}if(!rows.length)list.append(make('p','tiny','보낸 수업 자료가 없습니다.'));appendMaterialPager(list,materialListPage,materialListPages,page=>{if(!leaveMaterialEditor())return;materialListPage=page;materialPageSelected='';refreshTeacherMaterials()});if(!materialEditing)loadSelectedTeacherMaterial()}
async function loadSelectedTeacherMaterial(){const epoch=++materialDetailEpoch,owner=materialPageOwner,id=materialPageSelected;if(!id){showTeacherMaterial(null);return}$('#materialNoteForm').classList.add('hidden');$('#adminMaterialPreview').textContent='Loading…';try{const d=await learningApi('materials?'+new URLSearchParams({owner,id}),undefined,{headers:{'X-Studio-Attachments':'deferred'}});if(epoch!==materialDetailEpoch||qaIdentity()!=='teacher'||owner!==materialPageOwner||id!==materialPageSelected||materialEditing)return;materialPageNotes=d.student_notes||[];showTeacherMaterial(d.item)}catch(e){if(epoch===materialDetailEpoch&&qaIdentity()==='teacher'&&!materialEditing&&owner===materialPageOwner&&id===materialPageSelected)$('#adminMaterialPreview').textContent=e.message}}
function mountTeacherMaterialStudy(parent,title,source){
 if(qaIdentity()!=='teacher'||!source.textContent.trim())return;
 parent.append(passagePractice(title,[source],{reader:{seek:true},seek:true}));
}
function showTeacherMaterial(r){
    const p=$('#adminMaterialPreview');disposeInlineStudy(p);p.replaceChildren();$('#materialNoteForm').classList.add('hidden');
    if(!r){p.textContent='새 수업 자료를 작성할 수 있습니다.';return}
    const header=make('div','teacher-material-preview-heading'),meta=make('div','teacher-material-meta');
    meta.append(make('h3','',r.title),make('p','tiny',r.lesson_date?'Related lesson: '+r.lesson_date+(r.lesson_start?' · '+r.lesson_start:''):'General material'),make('p','tiny',qaTimestamp(r.created)+(r.updated?' · 수정 '+qaTimestamp(r.updated):'')));
    const owner=materialPageOwner,id=r.id;
    const current=()=>header.isConnected&&qaIdentity()==='teacher'&&currentStudioView==='adminMaterialsPage'&&
     owner===materialPageOwner&&id===materialPageSelected&&!materialEditing;
    const copy=button('Save to library','secondary',async()=>{
     if(!current()||copy.disabled)return;
     copy.disabled=true;
     try{
      await api('admin/material-library',{action:'copy_sent',owner,id});
      if(current())openTeacherMaterialLibrary({owner});
     }catch(e){if(current())header.append(make('p','message',e.message))}
     finally{copy.disabled=false}
    });
    const actions=make('div','studio-action-group');
    actions.append(button('Edit','secondary',()=>editTeacherMaterial(r)),copy);
    header.append(meta,actions);p.append(header);
    const body=make('div','extra-text teacher-material-body');renderRich(body,r.text,r.rich);
    const text=body.textContent.trim();
    if(text||body.querySelector('img')){p.append(body);if(text)mountTeacherMaterialStudy(p,r.title,body)}
    if(r.attachment)p.append(lessonAttachmentActions(r.attachment,'lesson_material',{title:r.title}));
    const notes=make('div','material-student-notes');paintMaterialStudentNotes(notes,materialPageNotes.filter(n=>n.material_id===r.id),true);p.append(notes)
}
function editTeacherMaterial(r=null,booking=''){if(qaIdentity()!=='teacher'||!materialPageOwner||!leaveMaterialEditor())return;materialEditing=true;materialEditVersion++;materialEditorURL=location.href;const f=$('#materialNoteForm');f.reset();f.dataset.materialId=r?.id||'';const lesson=f.elements.lesson_id;lesson.replaceChildren(make('option','','General material · No specific lesson'));lesson.options[0].value='';for(const row of materialPageLessons){const opt=make('option','',row.date+(row.start?' · '+row.start:'')+(row.duration?' · '+row.duration+' min':'')+(row.status==='historical'?' · Past lesson':''));opt.value=row.id;lesson.append(opt)}if(r?.lesson_id&&![...lesson.options].some(o=>o.value===r.lesson_id)){const opt=make('option','',r.lesson_date||'Previously linked lesson');opt.value=r.lesson_id;lesson.append(opt)}lesson.value=r?.lesson_id||booking;f.elements.title.value=r?.title||'';setRichEditor(f,r?.text||'',r?.rich);attachmentField(f.elements.attachment).set(r?.attachment);$('#materialSave').textContent=r?'Save':'Send';setStudioNotice($('#materialSaveStatus'));$('#adminMaterialPreview').replaceChildren(make('h3','',r?'Edit lesson material':'New lesson material'));f.classList.remove('hidden');materialDraftBaseline=materialDraftSnapshot()}
$('#adminMaterialsBack').onclick=()=>{if(leaveMaterialEditor())openManagedStudent(materialPageOwner)};$('#adminMaterialsSearch').oninput=()=>{materialPageEpoch++;materialDetailEpoch++;materialListPage=1;if(!materialEditing)materialPageSelected='';clearTimeout(materialSearchTimer);materialSearchTimer=setTimeout(()=>refreshTeacherMaterials(),250)};$('#adminNewMaterial').onclick=()=>editTeacherMaterial();$('#materialCancel').onclick=()=>{if(leaveMaterialEditor())paintTeacherMaterials()};
$('#materialNoteForm').onsubmit=async e=>{e.preventDefault();const f=e.target,owner=materialPageOwner,id=f.dataset.materialId,b=$('#materialSave'),status=$('#materialSaveStatus'),version=materialEditVersion;if(qaIdentity()!=='teacher'||!owner||!materialEditing||materialSaveBusy)return;materialSaveBusy=true;const inputs=[...f.querySelectorAll('input,select,textarea,button')].map(el=>[el,el.disabled]),ed=f.querySelector('.rich-editor'),editable=ed?.contentEditable;for(const [el] of inputs)el.disabled=true;if(ed)ed.contentEditable='false';unlockMaterialForm=()=>{for(const [el,disabled] of inputs)el.disabled=disabled;if(ed)ed.contentEditable=editable;unlockMaterialForm=()=>{}};const current=()=>qaIdentity()==='teacher'&&owner===materialPageOwner&&version===materialEditVersion&&materialEditing&&id===f.dataset.materialId;try{setStudioNotice(status,'저장 중…');const x={owner,id,lesson_id:f.elements.lesson_id.value,title:f.elements.title.value.trim(),text:f.elements.text.value,rich:richValue(f),...await attachmentField(f.elements.attachment).collect()};if(!current())return;const d=await learningApi('materials',x);if(!current())return;materialEditing=false;materialDraftBaseline=null;materialPageSelected=d.id;$('#adminMaterialsSearch').value='';await refreshTeacherMaterials(true)}catch(err){if(current())setStudioNotice(status,err.message,'error')}finally{if(version===materialEditVersion){materialSaveBusy=false;unlockMaterialForm()}}};
async function teacherStudentLearning(owner,gardenOnly=false){if(qaIdentity()!=='teacher')throw Error('Admin access required.');if(local){const items=extraRows().filter(r=>r.owner===owner&&['vocab','scrap'].includes(r.kind));return {items,garden:{points:0,growth_points:0,master_count:0,level:currentStudentLevel(extraData,owner),counts:{}}}}return api('admin/student-learning?owner='+encodeURIComponent(owner)+(gardenOnly?'&view=garden':''))}
async function renderTeacherGarden(el,owner,epoch){
 const box=make('div','card teacher-garden-card');
 box.lang='en';
 box.textContent='Loading Greenhouse…';
 el.append(box);
 try{
  const d=await teacherStudentLearning(owner,true);
  if(!isManagedStudent(owner,epoch)||!box.isConnected)return;
  const {g,show}=gardenView(d.garden,'student:'+owner,'teacherGarden');
  const visual=make('div','garden-teacher-art'),info=make('div'),main=make('div','garden-main');
  const label=show(visual,'teacherGardenMeaning');
  info.append(make('div','garden-name',g.goal),gardenLeaves(g),make('div','tiny',gardenLevel(g)));
  if(label)info.append(label);
  main.append(visual,info);
  const heading=make('div','garden-heading'),counts=make('div','tiny');
  heading.append(make('span','','Greenhouse'),make('span','tiny','Completed · '+g.cycle));
  counts.textContent=gardenCounts(d.garden);
  box.replaceChildren(heading,main,counts);
 }catch(err){if(isManagedStudent(owner,epoch)&&box.isConnected)box.textContent=err.message}
}

async function openStudentLearning(owner,el){if(!isManagedStudent(owner))return;let box=el.querySelector('.student-learning-review');if(!box){box=make('div','card student-learning-review');el.append(box)}box.textContent='Loading…';try{const d=await teacherStudentLearning(owner);if(!isManagedStudent(owner)||!box.isConnected)return;box.replaceChildren(make('h2','','Student Notes & Scraps'));window.StudioLearningInsights?.teacherSummary(box,d,owner);const notes=d.items.filter(r=>r.kind==='vocab'),scraps=d.items.filter(r=>r.kind==='scrap');const cols=make('div','student-learning-columns'),left=make('section'),right=make('section');left.append(make('h3','','Student Notes · '+notes.length));right.append(make('h3','','Scraps · '+scraps.length));cols.append(left,right);box.append(cols);
 function recording(parent,n){const r=d.recordings?.[n.id];if(!r)return;const shared=make('div','shared-recording-box');sharedRecordingPlayer(shared,n.id,r);parent.append(shared)}
 if(!notes.length)left.append(make('p','tiny','아직 작성한 노트가 없습니다.'));for(const n of notes){const item=extraCard(n.expression,n.meaning);item.prepend(make('p','tiny','Student Note'+(n.material_id?' · 수업 자료':'')+' · '+qaTimestamp(n.created)));recording(item,n);left.append(item)}
 if(!scraps.length)right.append(make('p','tiny','스크랩이 없습니다.'));for(const n of scraps){const item=make('div','card extra-item'),details=make('details'),body=make('div','extra-text');renderRich(body,n.text,n.rich);details.append(make('summary','',n.title),...(n.slide?[scrapSlidePicture(n)]:[]),body);if(n.attachment)details.append(attachButton(n.attachment,'lesson_note',{scrap_id:n.id}));item.append(details);recording(item,n);right.append(item)}box.scrollIntoView({block:'start',behavior:'smooth'})}catch(err){if(isManagedStudent(owner)&&box.isConnected)box.textContent=err.message}}
$('#teacherLogout').addEventListener('click',()=>{clearTeacherWorkspace('teacherNotesPage');activeLibrary?.dispose();teacherNotesFilters=null;clearTeacherWorkspace('adminAllNotesPage');clearTeacherWorkspace('adminMaterialsPage');resetTeacherQaPanel();$('#adminStudentDetails').replaceChildren()});


// Teacher-only reusable material library. Deliveries are independent snapshots;
// changing a template never changes a student's existing notes or annotations.
let activeLibrary=null;
function leaveTeacherLibrary(id,replaceRoute){
 if(!activeLibrary)return true;
 if(qaIdentity()==='teacher'){
  if(id===currentStudioView&&!activeLibrary.contextual)return false;
  if(!activeLibrary.canLeave()){
   if(replaceRoute)history.replaceState({},'',activeLibrary.url);
   return false;
  }
 }
 activeLibrary.dispose();
 return true;
}
window.addEventListener('beforeunload',event=>{
 if(activeLibrary?.pending()){event.preventDefault();event.returnValue=''}
});
function openTeacherMaterialLibrary({owner='',lesson='',form=null}={}){
 if(qaIdentity()!=='teacher'||local||config.review)return;
 if(!form)return view('teacherLibraryPage',false,{library:{owner,lesson}});
 exitRichWritingFullscreen(form,false);
 // A note's attachment picker replaces the current content in place. Keep the
 // original editor mounted, including unsaved text, file inputs and selection.
 const parent=form.closest('main.wrap>section:not(.hidden)');
 if(!parent||activeLibrary)return;
 const panel=make('section','teacher-library'),focus=document.activeElement,y=window.scrollY;
 parent.classList.add('choosing-note-materials');parent.append(panel);
 mountTeacherLibrary(panel,{owner,lesson,form,restore:()=>{
  parent.classList.remove('choosing-note-materials');panel.remove();
  if(focus?.isConnected)focus.focus({preventScroll:true});
  window.scrollTo({top:y,behavior:'instant'});
 }});
 resetPageScroll();
}
function mountTeacherLibrary(panel,{owner='',lesson='',form=null,restore=null}={}){
 if(qaIdentity()!=='teacher'||local||config.review)return;
 const head=make('div','teacher-page-heading'),heading=make('h2','','Lesson Materials'),host=make('div','teacher-library-body');
 heading.dataset.actionIcon='folder';heading.id='teacherLibraryTitle';
 head.append(heading);panel.replaceChildren(head,host);
 const identity=qaIdentity(),valid=()=>activeLibrary?.panel===panel&&activeLibrary?.host===host&&identity===qaIdentity();
 const toolbar=make('div','teacher-library-toolbar'),search=make('input'),scope=make('select'),status=make('p','message');
 search.type='search';search.placeholder='Search title, content, filename, tags';search.setAttribute('aria-label','Search material library');
 for(const [value,label] of [['all','All materials'],['favorites','Favorites'],['archived','Archived']])scope.append(new Option(label,value));
 scope.setAttribute('aria-label','Material filter');
 const rows=make('div','teacher-library-rows'),detail=make('div','teacher-library-detail'),pager=make('div','journey-pager'),chosen=new Set(),actions=make('div','board-actions teacher-library-actions'),assignPane=make('section','teacher-library-assignment');
 const grid=make('div','teacher-library-layout'),list=make('div','teacher-library-list');list.append(rows,pager);grid.append(list,detail);
 status.setAttribute('role','status');const fresh=button('New material','primary',()=>editor());fresh.classList.add('teacher-library-new');fresh.title='New material';fresh.setAttribute('aria-label','New material');const toggle=button('Cards','secondary',()=>{const cards=rows.classList.toggle('teacher-library-cards');toggle.textContent=cards?'List':'Cards';toggle.setAttribute('aria-label',cards?'List':'Cards');toggle.title=cards?'List':'Cards';toggle.setAttribute('aria-pressed',String(cards))});toggle.setAttribute('aria-pressed','false');toolbar.append(search,scope,toggle);assignPane.hidden=true;actions.hidden=true;host.append(toolbar,grid,actions,assignPane,status);
 let page=1,listSeq=0,detailSeq=0,selected='',timer,dirty=false,busy=false,assigning=false;
 const guard=()=>!dirty||confirm('Discard unsaved material edits?');
 const session={panel,host,contextual:!!form,url:location.href,
  canLeave:()=>!busy&&guard(),pending:()=>busy||dirty,
  dispose(){
   if(activeLibrary!==session)return;
   clearTimeout(timer);listSeq++;detailSeq++;activeLibrary=null;
   panel.replaceChildren();restore?.();
  }};
 activeLibrary=session;
 head.append(fresh);
 if(form)head.append(button('‹ Lesson Notes','secondary',()=>{if(session.canLeave())session.dispose()}));
 if(owner&&!form)head.append(button('‹ Student materials','secondary',()=>openTeacherMaterials(owner)));
 function renderActions(){
  actions.replaceChildren();
  actions.hidden=!!form||!chosen.size||assigning;
  if(!actions.hidden){
   const assign=button('Assign selected ('+chosen.size+')','primary',()=>assignment()),remove=button('Delete selected ('+chosen.size+')','danger',()=>deleteMaterials([...chosen]));
   assign.disabled=busy;remove.disabled=busy||chosen.size>20;actions.append(assign,remove);
  }
 }
 function message(text='',state='error'){status.textContent=text;status.dataset.state=state}
 function showLibrary({clear=false}={}){
  detailSeq++;assigning=false;assignPane.hidden=true;assignPane.replaceChildren();
  heading.textContent='Lesson Materials';toolbar.hidden=grid.hidden=fresh.hidden=false;
  if(clear){selected='';detail.replaceChildren();chosen.clear();}
  renderActions();search.focus();
 }
 async function refresh(){
  const token=++listSeq;try{
   const q=new URLSearchParams({q:search.value,page:String(page),archived:scope.value==='archived'?'1':'0',favorites:scope.value==='favorites'?'1':'0'});
   const data=await api('admin/material-library?'+q);if(!valid()||token!==listSeq)return;
   rows.replaceChildren();page=data.page;renderActions();
   for(const r of data.items){
    const row=make('div','teacher-library-row'),selection=make('label','teacher-library-select'),check=make('input');check.type='checkbox';check.checked=chosen.has(r.id);selection.hidden=!!form||scope.value==='archived';check.setAttribute('aria-label','Select '+r.title);check.onchange=()=>{check.checked?chosen.add(r.id):chosen.delete(r.id);renderActions()};selection.append(check);
    const open=button('','teacher-list-row',()=>preview(r.id));open.dataset.materialId=r.id;
    if(r.filename){const file=make('span','teacher-library-file',(r.filename.split('.').pop()||'FILE').toUpperCase()+(r.files>1?' '+r.files:''));file.setAttribute('aria-hidden','true');open.append(file)}
    open.append(make('strong','',r.title));
    const stem=(r.filename||'').replace(/\.[^.]+$/,'').trim().toLocaleLowerCase();
    const meta=[r.tags,stem===(r.title||'').trim().toLocaleLowerCase()?null:r.filename,r.files>1?'파일 '+r.files+'개':''].filter(Boolean).join(' · ');
    if(meta)open.append(make('small','tiny',meta));
    open.classList.toggle('selected',r.id===selected);if(r.id===selected)open.setAttribute('aria-current','true');row.append(selection,open);rows.append(row);
   }
   if(!data.items.length)rows.append(make('p','tiny','No matching materials.'));
   studioPager(pager,{page,total:data.pages},p=>{page=p;void refresh()});
  }catch(e){if(valid()&&token===listSeq)message(e.message)}
 }
 async function mutate(data){return api('admin/material-library',data)}
 async function deleteMaterials(ids){
  if(form||!valid()||busy||!ids.length||!guard())return;
  if(!confirm('Permanently delete '+ids.length+' material(s) from the library? Already assigned materials and saved lesson notes will be kept.'))return;
  busy=true;renderActions();
  try{
   const result=await mutate({action:'delete',ids});if(!valid())return;
   for(const id of ids)chosen.delete(id);
   selected='';dirty=false;detailSeq++;detail.replaceChildren();
   await refresh();if(valid())status.textContent=result.deleted+' material(s) deleted from library.';
  }catch(e){if(valid())status.textContent=e.message}
  finally{busy=false;if(valid())renderActions()}
 }
 async function preview(id){
  if(busy||!guard())return;dirty=false;selected=id;for(const b of rows.querySelectorAll('[data-material-id]')){const current=b.dataset.materialId===id;b.classList.toggle('selected',current);if(current)b.setAttribute('aria-current','true');else b.removeAttribute('aria-current')}const token=++detailSeq;detail.textContent='Loading…';
  try{
   const result=await api('admin/material-library?id='+encodeURIComponent(id),undefined,'GET',{headers:{'X-Studio-Attachments':'deferred'}});if(!valid()||token!==detailSeq)return;
   const r={...result.item,id};detail.replaceChildren(make('h3','',r.title));if(r.tags)detail.append(make('p','tiny',r.tags));
   const body=make('div','extra-text');renderRich(body,r.text,r.rich);detail.append(body);
   if(r.attachment)detail.append(lessonAttachmentActions(r.attachment,'lesson_material',{title:r.title}));
   const controls=make('div','teacher-library-detail-actions');controls.append(button('Edit','secondary',()=>editor(r)));
   for(const [label,action,value] of [[r.favorite?'Remove favorite':'Favorite','favorite',!r.favorite],[r.archived?'Restore':'Archive','archive',!r.archived],['Duplicate','duplicate',null]]){
    controls.append(button(label,'secondary',async()=>{if(busy)return;busy=true;try{const d=await mutate({action,id,value});if(!valid())return;chosen.delete(id);busy=false;await preview(d.id);await refresh()}catch(e){if(valid())message(e.message)}finally{busy=false}}));
   }
   if(!form)controls.append(button('Delete','danger',()=>deleteMaterials([id])));
   if(form&&!r.archived)controls.prepend(button('Use in lesson note','primary',()=>{if(!form.isConnected||!valid())return;setNoteLibrarySelection(form,r);session.dispose()}));
   body.before(controls);if(window.innerWidth<=660)detail.scrollIntoView({block:'start'});
  }catch(e){if(valid()&&token===detailSeq)detail.textContent=e.message}
 }
 function editor(r=null){
  if(busy||!guard())return;detailSeq++;dirty=false;detail.replaceChildren(make('h3','',r?'Edit material':'New material'));
  const f=make('form');f.id='teacherLibraryNoteForm';
  f.innerHTML='<label>Title<input name="title" maxlength="160"></label><label>Topic / level / tags<input name="tags" maxlength="200" placeholder="OPIc, Intermediate"></label><label>Content<textarea name="text" rows="7" maxlength="12000"></textarea></label><label>첨부 파일 (여러 개 가능 · 하나당 3 MB)<input name="attachment" type="file" accept=".pdf,.png,.jpg,.jpeg,.txt,.docx,.xlsx,.pptx"></label>';
  f.elements.title.value=r?.title||'';f.elements.tags.value=r?.tags||'';detail.append(f);installRich(f.id,'text');setRichEditor(f,r?.text||'',r?.rich);const files=attachmentField(f.elements.attachment);files.set(r?.attachment);
  const save=submitButton('Save to library'),cancel=button('Cancel','secondary',()=>{
   if(busy||!guard())return;dirty=false;detailSeq++;
   if(r?.id)void preview(r.id);else if(selected)void preview(selected);else{detail.replaceChildren();fresh.focus()}
  });
  const editorActions=make('div','board-actions teacher-library-detail-actions');editorActions.append(cancel,save);f.append(editorActions);f.elements.title.focus();f.oninput=()=>{dirty=true};f.onchange=f.oninput;
  f.onsubmit=async e=>{e.preventDefault();if(!valid()||busy)return;busy=true;save.disabled=true;
   try{const d=await mutate({action:'save',id:r?.id||'',title:f.elements.title.value,tags:f.elements.tags.value,text:f.elements.text.value,rich:richValue(f),...await files.collect()});if(!valid())return;dirty=false;busy=false;scope.value='all';search.value='';page=1;await preview(d.id);await refresh();message('Saved to library.','success')}
   catch(e){if(valid())message(e.message)}finally{busy=false;save.disabled=false}
  }
 }
 async function assignment(){
  if(!chosen.size||busy||assigning||!guard())return;
  const token=++detailSeq;dirty=false;selected='';detail.replaceChildren();assigning=true;
  clearTimeout(timer);listSeq++;heading.textContent='Assign materials';toolbar.hidden=grid.hidden=fresh.hidden=true;renderActions();message();
  const back=button('Back to library','secondary',()=>{if(!busy){showLibrary();message();void refresh()}}),summary=make('strong','',chosen.size+' material'+(chosen.size===1?'':'s')+' selected'),top=make('div','teacher-library-assignment-head');
  top.append(back,summary);assignPane.replaceChildren(top);assignPane.hidden=false;
  const current=()=>valid()&&assigning&&token===detailSeq;
  const loading=make('p','tiny','Loading students…');assignPane.append(loading);
  let roster;
  try{roster=(await workspace('directory')).students||[]}
  catch(e){if(current())message(e.message);return}
  finally{loading.remove()}
  if(!current())return;
  const eligible=studentRoster(roster,isTeacherPickerStudent,owner);
  const selectedOwners=new Set();
  if(eligible.some(s=>s.id===owner))selectedOwners.add(owner);
  const filter=make('input'),students=make('div','teacher-library-students'),footer=make('div','teacher-library-assignment-footer');
  filter.type='search';filter.placeholder='Search students';filter.setAttribute('aria-label','Search students');
  const send=button('','primary',async()=>{
   if(!current()||!selectedOwners.size||busy)return;
   const ids=[...chosen],owners=[...selectedOwners];
   busy=true;back.disabled=filter.disabled=send.disabled=true;
   const inputs=[...students.querySelectorAll('input')];inputs.forEach(el=>el.disabled=true);message();
   try{
    const d=await mutate({action:'assign',ids,owners,lesson_id:owners.length===1&&owners[0]===owner?lesson:''});
    if(!current())return;
    busy=false;showLibrary({clear:true});
    message(d.assigned?d.assigned+' material'+(d.assigned===1?'':'s')+' assigned.':'Already assigned.','success');
    if(owner&&owner===materialPageOwner)void refreshTeacherMaterials();
    await refresh();
   }catch(e){if(current())message(e.message)}
   finally{
    busy=false;
    if(current()){back.disabled=filter.disabled=false;inputs.forEach(el=>el.disabled=false);updateSend()}
   }
  });
  function updateSend(){send.textContent='Assign to '+selectedOwners.size+' student'+(selectedOwners.size===1?'':'s');send.disabled=busy||!selectedOwners.size}
  function paint(){
   students.replaceChildren();
   // Keep every recipient visible when a search or the result limit hides their row.
   const selected=eligible.filter(s=>selectedOwners.has(s.id));
   const matches=eligible.filter(s=>!selectedOwners.has(s.id)&&matchesTeacherStudent(filter.value,s));
   for(const s of [...selected,...matches]){
    const label=make('label','check'),check=make('input');check.type='checkbox';check.checked=selectedOwners.has(s.id);check.onchange=()=>{check.checked?selectedOwners.add(s.id):selectedOwners.delete(s.id);updateSend()};label.append(check,document.createTextNode(classroomAlias(s)));students.append(label)
   }
   if(!students.children.length)students.append(make('p','tiny','No matching students.'));
  }
  filter.oninput=paint;footer.append(send);assignPane.append(filter,students,footer);paint();updateSend();filter.focus();
 }
 search.oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>{page=1;void refresh()},250)};
 scope.onchange=()=>{chosen.clear();renderActions();page=1;void refresh()};
 void refresh();
}
function isTeacherPickerStudent(person){
 return !!person?.id&&!String(person.id).startsWith('trialguest_');
}
// Every student picker matches the default Students list: active accounts, one entry per
// person, sorted by the displayed identity. `keep` retains a student who is already chosen.
function studentRoster(students,allowed=()=>true,keep=''){
 return students.filter(s=>s.id===keep||isDirectoryAccount(s)&&!s.duplicate&&enrollmentStatus(s)==='active'&&allowed(s))
  .sort((a,b)=>a.name&&b.name?compareStudentNames(a,b):byClassroomAlias(a,b));
}
// Follow sign-ups, edits and withdrawals while a student list stays on screen.
function followStudentRoster(live,apply){
 if(local)return;
 let revision='',busy=false;
 const stop=()=>{clearInterval(timer);document.removeEventListener('visibilitychange',check)};
 async function check(){
  if(!live())return stop();
  if(busy||document.hidden)return;
  busy=true;
  try{
   const data=await api('admin/student-roster?revision='+revision,undefined,'GET',{noStore:true});
   if(!live())return stop();
   if(Array.isArray(data.students)&&apply(data.students)!==false)revision=data.revision;
  }catch{/* Keep the current list; the next check retries. */}
  finally{busy=false}
 }
 const timer=setInterval(check,20000);
 document.addEventListener('visibilitychange',check);
}
function matchesTeacherStudent(query,s,...extra){
 return matchesSearch(query,s.name,s.english_first_name,s.english_last_name,s.nickname,s.username,s.public_id,s.email,s.phone,...extra);
}
function matchesTeacherNote(query,n,...extra){
 return matchesSearch(query,n.title,n.teaching_materials,n.text,n.hw_previous,n.hw_today,n.lesson_date,...extra);
}
function setNoteLibrarySelection(form,r){
 let field=form.elements.library_material_id;
 if(!field){field=make('input');field.type='hidden';field.name='library_material_id';form.append(field)}
 field.value=r.id;
 const clear=form.querySelector('[data-note-library-clear]');if(clear)clear.hidden=false;
 if(!form.elements.teaching_materials.value)form.elements.teaching_materials.value=r.title;
 const insert=()=>{const editor=form.querySelector('.rich-editor');if(editor){editor.append(make('p','',r.title),richFragment(r.rich||''));if(!r.rich)editor.append(make('p','',r.text));editor.dispatchEvent(new Event('input',{bubbles:true}))}else form.elements.text.value=[form.elements.text.value,r.text].filter(Boolean).join('\n\n');form.dispatchEvent(new Event('input',{bubbles:true}))};
 const status=form.querySelector('[data-note-library-status]');
 if(status){
  status.textContent=r.attachment?'Selected: '+attachmentSummary(r.attachment):'Selected: '+r.title;
  if(!r.attachment&&r.text){const add=button('Insert','secondary compact-action',()=>{insert();add.remove()});status.append(' ',add)}
 }
 form.dispatchEvent(new Event('input',{bubbles:true}));
}
$('#adminMaterialLibrary').onclick=()=>openTeacherMaterialLibrary({owner:materialPageOwner});

// Build a single date index from booked lessons and previously saved notes.
// Use the existing note editor/preview instead of duplicating its persistence.
function teacherLessonPickerRows(data,bookings){
 const roster=new Map(data.students.filter(isTeacherPickerStudent).map(s=>[s.id,s]));
 const key=(owner,booking)=>JSON.stringify([owner,booking]);
 const notes=new Map(data.items.filter(n=>n.kind==='note'&&roster.has(n.owner)&&n.booking).map(n=>[key(n.owner,n.booking),n]));
 const rows=[];
 for(const booking of bookings){
  const student=roster.get(booking.student_id);
  if(!student||!booking.date)continue;
  const noteKey=key(student.id,booking.id),note=notes.get(noteKey);
  if(!note&&!isConfirmedLesson(booking))continue;
  rows.push({student,booking,note,date:booking.date,start:booking.start||'',end:booking.end||''});
  notes.delete(noteKey);
 }
 for(const note of notes.values()){
  if(!note.lesson_date)continue;
  rows.push({student:roster.get(note.owner),booking:null,note,date:note.lesson_date,start:note.lesson_start||'',end:''});
 }
 return rows.sort((a,b)=>a.date.localeCompare(b.date)||a.start.localeCompare(b.start)||byClassroomAlias(a.student,b.student));
}
async function openTeacherPickedLesson(row){
 if(qaIdentity()!=='teacher')return;
 if(!row.note){await openCalendarNote(row.booking);return}
 await openAllStudentNotes(row.student.id);
 if(qaIdentity()!=='teacher'||allNotesOwner!==row.student.id||currentStudioView!=='adminAllNotesPage')return;
 if(allNoteRows.some(n=>n.booking===row.note.booking)){
  selectedNoteKey=row.note.booking;paintAllStudentNotes();collapseLearningListOnMobile('adminAllNotesPage');
 }
}
let teacherNotesRequest=0,teacherNotesFilters=null;
async function loadTeacherNotesPage(){
 if(qaIdentity()!=='teacher')return;
 const host=$('#teacherNotesBody'),request=++teacherNotesRequest;
 const current=()=>qaIdentity()==='teacher'&&currentStudioView==='teacherNotesPage'&&request===teacherNotesRequest;
 host.textContent='Loading…';
 try{
  const [data,bookings]=await loadTeacherLessonData();
  if(current())mountTeacherLessonPicker(host,data,bookings);
 }catch(error){if(current())host.textContent=error.message}
}
function renderTeacherStudentPicker(list,students,query,choose){
 list.replaceChildren();
 const matches=students.filter(s=>matchesTeacherStudent(query,s));
 for(const s of matches.sort(byClassroomAlias))list.append(button(classroomAlias(s),'secondary',()=>choose(s.id)));
 if(!matches.length)list.append(make('p','tiny','No matching students.'));
}
function mountTeacherLessonPicker(host,data,bookings){
 const lessons=teacherLessonPickerRows(data,bookings),tabs=make('div','teacher-note-picker-tabs'),byDate=button('날짜별','secondary',()=>changeView('date')),byStudent=button('학생별','secondary',()=>changeView('student'));
 const datebar=make('div','teacher-note-picker-date'),date=make('input'),q=make('input'),list=make('div','teacher-note-picker-lessons'),students=make('div','teacher-picker-students');
 date.type='date';date.value=teacherNotesFilters?.date||today();date.setAttribute('aria-label','수업 날짜');
 q.type='search';q.value=teacherNotesFilters?.query||'';q.placeholder='학생 닉네임 검색';q.setAttribute('aria-label','Search students');
 function moveDate(direction){
  const current=new Date((date.value||today())+'T12:00:00Z');current.setUTCDate(current.getUTCDate()+direction);date.value=current.toISOString().slice(0,10);paintLessons();
 }
 const prev=button('‹','secondary',()=>moveDate(-1)),next=button('›','secondary',()=>moveDate(1)),todayButton=button('오늘','secondary',()=>{date.value=today();paintLessons()});
 prev.setAttribute('aria-label','이전 날짜');next.setAttribute('aria-label','다음 날짜');
 datebar.append(prev,date,next,todayButton);tabs.append(byDate,byStudent);host.replaceChildren(tabs,datebar,q,list,students);
 function paintLessons(){
  teacherNotesFilters={date:date.value,query:q.value,mode:'date'};
  list.replaceChildren();const rows=lessons.filter(r=>r.date===date.value&&matchesTeacherStudent(q.value,r.student,teacherStudentName(r.student,data.students)));
  for(const row of rows){
   const entry=make('div','teacher-note-picker-lesson'),time=make('span','teacher-note-picker-time',row.start+(row.end?'–'+row.end:'')||(row.note?'시간 미기록':'')),info=make('div','teacher-note-picker-person');
   info.append(make('strong','',classroomAlias(row.student)),make('span',row.note?'teacher-note-written':'tiny',row.note?'작성 완료':'미작성'));
   const open=button(row.note?'일지 보기':'일지 작성',row.note?'secondary':'primary',()=>void openTeacherPickedLesson(row));
   entry.append(time,info,open);list.append(entry);
  }
  if(!rows.length)list.append(make('p','tiny','해당 날짜의 수업이 없습니다.'));
 }
 function paintStudents(){
  teacherNotesFilters={date:date.value,query:q.value,mode:'student'};
  renderTeacherStudentPicker(students,studentRoster(data.students,isTeacherPickerStudent),q.value,openAllStudentNotes);
 }
 function changeView(mode){
  const calendar=mode==='date';
  byDate.setAttribute('aria-pressed',String(calendar));byStudent.setAttribute('aria-pressed',String(!calendar));byDate.classList.toggle('selected',calendar);byStudent.classList.toggle('selected',!calendar);
  datebar.hidden=list.hidden=!calendar;students.hidden=calendar;
  if(calendar)paintLessons();else paintStudents();
 }
 date.onchange=()=>{if(!date.value)date.value=today();paintLessons()};q.oninput=()=>{if(datebar.hidden)paintStudents();else paintLessons()};
 changeView(teacherNotesFilters?.mode||'date');
}
async function openTeacherBookingPicker(){
 if(qaIdentity()!=='teacher')return;
 if(document.getElementById('teacherStudentPicker')?.open)return;
 const d=managementDialog('teacherStudentPicker','수업 예약'),host=d.querySelector('[id$="Body"]');
 showTemporaryDialog(d);host.textContent='Loading…';
 try{
  let everyone=(await workspace('directory')).students;
  if(!d.open||qaIdentity()!=='teacher')return;
  const q=make('input'),list=make('div','teacher-picker-students');q.type='search';q.placeholder='학생 닉네임 검색';q.setAttribute('aria-label','학생 닉네임 검색');host.replaceChildren(q,list);
  function paint(){
   renderTeacherStudentPicker(list,studentRoster(everyone),q.value,id=>{d.close();openManagedStudent(id,'manual')});
  }
  q.oninput=paint;paint();q.focus();
  followStudentRoster(()=>d.open&&list.isConnected&&qaIdentity()==='teacher',students=>{everyone=students;paint()});
 }catch(e){if(d.open)host.textContent=e.message}
}
function syncTeacherWorkspaceNav(){
 window.studioGardenAdmin?.sync();
 window.studioEncouragementAdmin?.sync();
 window.studioProCodesAdmin?.sync();
 const main=$('#studioMain');
 let nav=$('#teacherWorkspaceSideNav');
 const views=['teacher','extras','teacherNotesPage','teacherLibraryPage','adminAllNotesPage','adminMaterialsPage','teacherMessagesPage','teacherProfile','accountingPage'];
 const enabled=!!admin&&!student&&views.includes(currentStudioView)&&!config.review;
 document.body.classList.toggle('teacher-compact-workspace',enabled);
 if(!admin||student||config.review)teacherWorkspaceActions.reset();
 if(!enabled){
  if(nav)nav.hidden=true;
  if(!admin){teacherNotesFilters=null;activeLibrary?.dispose();for(const id of ['teacherStudentPicker','lessonStudentPreview']){const d=$('#'+id);if(d?.open)d.close();}}
  return;
 }
 if(!nav){
  nav=make('aside','teacher-workspace-nav');nav.id='teacherWorkspaceSideNav';nav.setAttribute('aria-label','Studio workspace navigation');
  const disclosure=make('details','teacher-workspace-nav-details'),content=make('nav','teacher-workspace-nav-items');
  disclosure.append(make('summary','','Studio Workspace'));content.setAttribute('aria-label','Teaching');
  // Beside the page on a wide screen. Narrower screens have the same places in ☰ (compact-navigation.js).
  const rail=matchMedia('(min-width:1350px)');
  // Folding is a choice about this browser's window, so it survives a reload here only.
  const railKey='studio-workspace-rail';
  let railOpen=true;
  try{railOpen=localStorage.getItem(railKey)!=='folded'}catch{}
  disclosure.open=rail.matches&&railOpen;
  // Toggle events arrive late and also follow a resize. Only the teacher's own press is a choice.
  disclosure.querySelector('summary').addEventListener('click',()=>{
   if(!rail.matches)return;
   railOpen=!disclosure.open;
   try{localStorage.setItem(railKey,railOpen?'open':'folded')}catch{}
  });
  rail.addEventListener('change',()=>{disclosure.open=rail.matches&&railOpen;syncNav()});
  const groups=new Map();
  for(const {key,group} of teacherWorkspaceActions.destinations){
   // Calendar and My Profile live in the header, including when the rail is folded.
   if(key==='teacher'||key==='teacherProfile'||!teacherWorkspaceActions.available(key))continue;
   if(group&&!groups.has(group)){
    const section=make('div','teacher-workspace-group'),title=make('span','teacher-workspace-label',group);
    title.id='teacherWorkspaceGroup-'+key;
    section.setAttribute('role','group');section.setAttribute('aria-labelledby',title.id);
    section.append(title);content.append(section);groups.set(group,section);
   }
   const b=teacherWorkspaceActions.actionControl(key);
   b.dataset.navView=key;
   if(['content','search'].includes(key))b.setAttribute('aria-haspopup','dialog');
   (groups.get(group)||content).append(b);
  }
  disclosure.append(content);nav.append(disclosure);main.parentNode.insertBefore(nav,main);
  const header=document.querySelector('body > header');if(header&&typeof ResizeObserver==='function'){const update=()=>document.body.style.setProperty('--teacher-nav-top',Math.ceil(header.getBoundingClientRect().height+12)+'px');new ResizeObserver(update).observe(header);}
 }
 const active=({adminAllNotesPage:'teacherNotesPage',adminMaterialsPage:'teacherLibraryPage'})[currentStudioView]||currentStudioView;
 teacherWorkspaceActions.enter(active);
 nav.hidden=false;for(const b of nav.querySelectorAll('[data-nav-view]')){if(active===b.dataset.navView)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')}
}

// One catalog drives workspace navigation, feature search and recent destinations.
// Keep only opaque route keys for the signed-in session. Never store a student's identity or search text.
const teacherWorkspaceActions=(()=>{
 function entry(key,label,icon,open,tags,group,url){return {key,label,icon,open,tags,group,url}}
 const destinations=[
  entry('search','Search','search',openSearch,'통합 검색'),
  entry('teacher','Calendar','calendar',()=>view('teacher'),'수업예약 예약 캘린더 일정 예약가능시간 수업','Lessons'),
  entry('extras','Students','user',()=>view('extras'),'수강생 수업 학생 화면 보기 학생화면보기 샘플 화면 보기 미리보기 관리 Account 탈퇴','Lessons'),
  entry('teacherNotesPage','Lesson Notes','note',()=>view('teacherNotesPage'),'수업 일지 수업노트 미작성 피드백','Lessons'),
  entry('teacherLibraryPage','Lesson Materials','folder',()=>openTeacherMaterialLibrary(),'수업 자료 교재 자료실','Lessons'),
  entry('content','Content','book',openContent,'Learning Content 학습 콘텐츠 학습컨텐츠 콘텐츠 관리','Learning'),
  entry('teacherReaderPage','Reader','book',()=>view('teacherReaderPage'),'리더 내 문서함 학습','Learning'),
  entry('teacherMessagesPage','Messages','mail',()=>openQuestionInbox(),'메시지 소통 질문 답장 미답변','Connect'),
  entry('sevenBeatitudes',studioJournalLabels.community,'message',()=>view('sevenBeatitudes'),'Community Shared Journals 커뮤니티 소통 공유 일기장','Connect'),
  entry('accountingPage','Accounting','wallet',()=>view('accountingPage'),'회계 관리 수입 지출 정산 매출 세금 수강권 결제 환불','Admin'),
  entry('teacherProfile','My Profile','tools',()=>view('teacherProfile'),'설정 관리','Admin')
 ];
 const learning=[
  entry('topics','Diary Topics','note',()=>window.openDiaryTopics(),studioJournalLabels.diary+' 일기 주제 관리 journal topic 글쓰기 주제 예문 초안 일기주제 AI','Content'),
  entry('bank','Mock Test Question Bank','book',null,'모의고사 문제은행 OPIc 오픽 TOSS TOEIC Speaking 토익 스피킹 시험 문제 출제 검수','Content','/admin/question-bank')
 ];
 const settings=(key,label,tags)=>entry('setting-'+key,label,'tools',()=>view('teacherProfile',false,{settingsTab:key}),tags+' 설정','Settings');
 const catalog=new Map([...destinations,...learning,
  settings('profile','Profile','프로필 이름 사진 계정'),
  settings('learning','Learning Settings','학습 설정 읽기 음성 팝업 학습 동의 AI 리더 Reader 저장 한도'),
  settings('notifications','Notification Settings','알림 설정 이메일 푸시 웹 휴대폰 알림'),
  settings('integrations','Integrations','연동 Google Calendar 구글 캘린더 동기화 결제 서비스 결제 테스트 계정'),
  settings('system','System','시스템 관리자 변경 기록 database backup DB 백업 복구 System health 상태'),
  entry('dailyBeatitudes','Toofish','toofish',()=>view('dailyBeatitudes'),'오늘의 글 커뮤니티','Community'),
  entry('reviews','Reviews','message',()=>view('reviews'),'수강후기 후기 리뷰 리뷰 관리 커뮤니티','Community'),
  entry('direct','Direct Messages','mail',()=>window.openDirectMessage(),'개인 메시지 쪽지 채팅 대화','Messages'),
  entry('manual','Add Booking','calendar',()=>openTeacherBookingPicker(),'수동 예약 예약 추가 수업예약','Calendar')
 ].map(item=>[item.key,item]));
 const allowed=()=>qaIdentity()==='teacher'&&!window.studioStudentPreview;
 const available=key=>!local||!['content','topics','bank'].includes(key);
 let recent=[],lastView='',values={},pending=null,lastCheck=0,epoch=0;
 const badgeInfo={teacherNotesPage:['notes','Unwritten notes'],content:['topics','Topics to approve'],topics:['topics','Topics to approve'],teacherMessagesPage:['messages','Unanswered messages'],direct:['direct','Unanswered direct messages']};
 function remember(key){
  if(key==='search'||!catalog.has(key))return;
  recent=[key,...recent.filter(k=>k!==key)].slice(0,4);
 }
 function decorate(control,key){
  const pair=badgeInfo[key];
  if(!pair)return;
  const [kind,name]=pair;
  const count=Number(values[kind])||0;
  let badge=control.querySelector('.teacher-task-count');
  if(!count){if(badge){badge.remove();control.removeAttribute('title')}return}
  if(!badge){badge=make('span','teacher-task-count');control.append(badge)}
  badge.setAttribute('aria-label',name+': '+count);
  badge.textContent=count>99?'99+':String(count);
  control.title=name+': '+count;
 }
 function paint(){
  document.querySelectorAll('[data-workspace-action]').forEach(el=>decorate(el,el.dataset.workspaceAction));
  const next=$('#teacherNextPending');
  if(next){
   next.hidden=!values.next_pending;
   next.textContent=values.next_pending?values.next_pending+' · Open topic to approve':'';
  }
 }
 async function refresh(force=false){
  if(!allowed()||local)return;
  if(document.hidden){if(force)lastCheck=0;return}
  if(!force&&(pending||Date.now()-lastCheck<30000))return;
  const request=++epoch;
  pending=request;lastCheck=Date.now();
  try{
   const data=await api('admin/workspace-attention',undefined,undefined,{noStore:true});
   if(request!==epoch||!allowed())return;
   values=data;paint();
   if(Number.isInteger(data.notes))void syncTeacherDashboardNotes(data.notes);
  }catch{
   if(request===epoch){values={};paint()}
  }finally{if(request===epoch)pending=null}
 }
 function reset(){
  epoch++;recent=[];values={};pending=null;lastCheck=0;lastView='';
  document.querySelectorAll('dialog.teacher-tool-dialog[open]').forEach(dialog=>dialog.close());
  paint();
 }
 function visit(key,close){
  if(!allowed()||!available(key))return;
  const item=catalog.get(key);if(!item)return;
  close?.();remember(key);item.open?.();
 }
 function actionControl(key,close){
  const {label,icon,url}=catalog.get(key);
  const control=url?newTabLink(url,label):button(label,'secondary');
  control.dataset.workspaceAction=key;
  if(url)control.setAttribute('aria-label',label+' (new tab)');
  control.addEventListener('click',event=>{
   if(!allowed()||!available(key)){event.preventDefault();return}
   visit(key,close);
  });
  control.prepend(teacherActionIcon(icon));decorate(control,key);return control;
 }
 function toolDialog(id,title){
  const d=make('dialog','teacher-tool-dialog');
  d.id=id;d.setAttribute('aria-labelledby',id+'Title');
  const heading=make('h2','',title),header=make('div','month');
  heading.id=id+'Title';header.append(heading,button('Close','secondary',()=>d.close()));
  d.append(header);return d;
 }
 function openContent(){
  if($('#teacherLearningContent')?.open)return;
  const d=toolDialog('teacherLearningContent','Learning Content'),items=make('div','teacher-tool-items');
  for(const {key} of learning)items.append(actionControl(key,()=>d.close()));
  const next=button('','secondary',()=>{
   if(!allowed()||!values.next_pending)return;
   d.close();remember('topics');window.openDiaryTopics(values.next_pending,{draft:true});
  });
  next.id='teacherNextPending';next.hidden=true;
  d.append(items,next);showTemporaryDialog(d);paint();void refresh();
 }
 function openSearch(){
  if($('#teacherGlobalSearch')?.open)return;
  const d=toolDialog('teacherGlobalSearch','Search'),q=make('input'),host=make('div','teacher-tool-items'),status=make('p','tiny');
  q.type='search';q.maxLength=100;q.placeholder='Menus, students, lessons, notes, files';q.setAttribute('aria-label','Search the workspace');
  q.id='teacherGlobalQuery';q.autofocus=true;host.id='teacherGlobalResults';status.id='teacherGlobalStatus';status.setAttribute('role','status');
  d.append(q,host,status);
  let timer,version=0,records=null,library=null;
  function render(){
   clearTimeout(timer);
   const current=++version,query=q.value.trim(),valid=()=>d.open&&allowed()&&current===version;
   host.replaceChildren();status.textContent='';
   const items=query?[...catalog.values()].filter(({key,label,tags,group})=>{
    const terms=[label,tags,group].join(' ');
    return key!=='search'&&available(key)&&matchesSearch(query,terms,terms.replace(/\s/g,''));
   }).map(item=>item.key):recent.filter(key=>available(key));
   if(items.length)host.append(make('h3','',query?'Menus':'Recent'));
   for(const key of items)host.append(actionControl(key,()=>d.close()));
   if(!query)return;
   const result=(title,detail,action)=>{
    const row=button('','secondary',()=>{if(valid()){d.close();action()}});
    row.append(make('span','',title),make('small','',detail));host.append(row);
   };
   timer=setTimeout(async()=>{
    if(!valid())return;
    status.textContent='Searching…';
    const errors=[];
    const main=async()=>{
     try{
      records??=loadTeacherLessonData();
      const [data,rows]=await records;if(!valid())return;
      const roster=new Map(data.students.map(s=>[s.id,s]));
      const names=new Map(data.students.map(s=>[s.id,classroomAlias(s)]));
      for(const s of data.students.filter(s=>matchesTeacherStudent(query,s)).sort(compareStudentNames).slice(0,5))result(names.get(s.id),'Student',()=>openManagedStudent(s.id));
      for(const r of rows.filter(r=>isConfirmedLesson(r)&&r.student_id&&matchesSearch(query,names.get(r.student_id)||teacherBookingName(r),r.date,r.start)).slice(0,5))result(names.get(r.student_id)||teacherBookingName(r),r.date+' '+r.start,()=>openCalendarNote(r));
      for(const note of data.items.filter(n=>n.kind==='note'&&n.booking&&roster.has(n.owner)&&matchesTeacherNote(query,n,names.get(n.owner))).slice(0,5)){
       result(note.title||'Lesson Note',names.get(note.owner),()=>openTeacherPickedLesson({student:roster.get(note.owner),note}));
      }
     }catch{records=null;errors.push('Lessons and students')}
    };
    const docs=async()=>{
     if(local)return;
     try{
      library??=api('reader/library');
      const data=await library;if(!valid())return;
      for(const doc of data.items.filter(doc=>matchesSearch(query,doc.name)).slice(0,5))result(doc.name,'Reader',()=>{if(view('teacherReaderPage')!==false&&currentStudioView==='teacherReaderPage')void window.teacherReader?.openSaved(doc.id)});
     }catch{library=null;errors.push('Reader')}
    };
    await Promise.all([main(),docs()]);
    if(valid())status.textContent=errors.length?'Search did not finish: '+errors.join(', ')+'.':host.childElementCount?'':'No results.';
   },250);
  }
  q.addEventListener('input',render);
  d.addEventListener('close',()=>{version++;clearTimeout(timer);host.replaceChildren()},{once:true});
  showTemporaryDialog(d);render();q.focus();
 }
 function enter(key){
  if(!allowed()){reset();return}
  if(key!==lastView){lastView=key;remember(key)}
  void refresh();
 }
 window.addEventListener('studio-topics-changed',()=>void refresh(true));
 window.addEventListener('studio-attention-changed',()=>void refresh(true));
 function refreshVisible(){
  if($('#teacherWorkspaceSideNav')?.hidden===false)void refresh();
 }
 window.addEventListener('focus',refreshVisible);
 return {destinations,actionControl,available,enter,reset,refreshVisible};
})();
