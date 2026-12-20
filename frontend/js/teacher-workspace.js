
let materialPageOwner='',materialPageRows=[],materialPageNotes=[],materialPageLessons=[],materialPageSelected='',materialEditing=false,materialPageEpoch=0,materialDetailEpoch=0,materialListPage=1,materialListPages=1,materialSearchTimer;
// Keep unsent materials in the current editor; never autosend or store private content locally.
let materialDraftBaseline=null,materialSaveBusy=false,materialEditVersion=0,materialEditorURL='',unlockMaterialForm=()=>{};
function materialDraftSnapshot(){const f=$('#materialNoteForm');return JSON.stringify([f.elements.lesson_id.value,f.elements.title.value,f.querySelector('.rich-editor')?.innerHTML||f.elements.text.value,f.elements.remove_attachment.checked,Array.from(f.elements.attachment.files||[],a=>[a.name,a.size,a.lastModified,a.type])]);}
function materialDraftDirty(){return materialEditing&&materialDraftBaseline!==materialDraftSnapshot()}
function leaveMaterialEditor(){if(qaIdentity()!=='teacher')return true;if(materialSaveBusy){setStudioNotice($('#materialSaveStatus'),'저장이 완료될 때까지 기다려 주세요.');return false}if(!materialEditing)return true;if(materialDraftDirty()&&!confirm('저장하지 않은 수업 자료 변경사항을 버릴까요?'))return false;materialEditing=false;materialDraftBaseline=null;return true}
window.addEventListener('beforeunload',e=>{if(qaIdentity()==='teacher'&&materialEditing&&(materialSaveBusy||materialDraftDirty())){e.preventDefault();e.returnValue=''}});
function clearTeacherWorkspace(page){
 if(page==='teacherNotesPage'){
  teacherNotesRequest++;
  $('#teacherNotesBody').replaceChildren();
  return;
 }
 if(page==='adminAllNotesPage'){resetNoteWritingLayout();allNotesEpoch++;allNotesOwner=null;allNoteRows=[];allNoteBookings=[];allNotesData=null;inlineNoteTarget=null;selectedNoteKey='';$('#adminAllNotesList').replaceChildren();$('#adminNotePreview').replaceChildren();detachNoteDraft($('#inlineNoteForm'));$('#inlineNoteForm').reset();$('#inlineNoteForm').classList.add('hidden');}else if(page==='adminMaterialsPage'){materialPageEpoch++;materialDetailEpoch++;materialListPage=1;materialListPages=1;clearTimeout(materialSearchTimer);materialPageOwner='';materialPageRows=[];materialPageNotes=[];materialPageLessons=[];materialPageSelected='';materialEditing=false;materialDraftBaseline=null;materialEditVersion++;unlockMaterialForm();materialSaveBusy=false;$('#adminMaterialsList').replaceChildren();$('#adminMaterialPreview').replaceChildren();$('#materialNoteForm').reset();$('#materialNoteForm').classList.add('hidden');}}
function returnToSelectedStudent(owner){if(!admin||!owner)return;view('extras',false,{studentOwner:owner})}
// Teacher-only editors are initialized after the authenticated role is established.
$('#teacherProfileNav').onclick=()=>view('teacherProfile');$('#teacherReaderNav').onclick=()=>view('teacherReaderPage');
$('#adminAddPast').onclick=()=>editInlineNote();$('#inlineNoteCancel').onclick=()=>{resetNoteWritingLayout();detachNoteDraft($('#inlineNoteForm'));inlineNoteTarget=null;$('#inlineNoteForm').classList.add('hidden');paintAllStudentNotes()};
$('#inlineNoteForm').onsubmit=async e=>{
 e.preventDefault();
 const f=e.target,t=inlineNoteTarget,status=$('#inlineNoteStatus'),exit=e.submitter?.value==='exit';
 if(!admin||student||!t||t.owner!==allNotesOwner||f.dataset.saving)return;
 const unlock=lockLessonNoteActions(f);
 try{
  const x={action:t.historical?'historical_note':'note',owner:t.owner,booking:t.n?.booking||'',...noteDraftSnapshot(f),attachment:await readAttachment(f.elements.attachment)};
  if(t.historical){if(!t.n?.booking){
   x.draft_booking='new-date-note';
   if(f.elements.teacher_private?.value)x.teacher_private=f.elements.teacher_private.value;
  }x.lesson_date=f.elements.lesson_date.value;x.lesson_start=f.elements.lesson_start.value;if(!validHistoricalDate(x.lesson_date,x.lesson_start))throw Error('Choose a valid lesson date.');}
  if(!StudioLessonNoteFields.hasContent(x)&&!t.n?.attachment)throw Error('수업 내용 또는 숙제를 입력해 주세요.');
  if(!admin||t!==inlineNoteTarget)return;
  await pauseNoteDraft(f);
  if(!admin||student||t!==inlineNoteTarget||t.owner!==allNotesOwner){resumeNoteDraft(f);return}
  const saved=await extraAction(x),key=saved?.booking||x.booking;
  forgetNoteDraft(f);
  if(t!==inlineNoteTarget||!admin||t.owner!==allNotesOwner)return;
  delete x.teacher_private;
  t.n={...t.n,...x,booking:key,unwritten:false,historical:t.historical,attachment:x.attachment||t.n?.attachment};
  selectedNoteKey=key;
  f.elements.attachment.value='';
  $('#inlineNoteAttachment').textContent=t.n.attachment?'Existing attachment: '+t.n.attachment.name:'';
  if(exit){resetNoteWritingLayout();inlineNoteTarget=null;f.classList.add('hidden')}
  else{setStudioNotice(status,'Saved','success');beginNoteDraft(f,t.owner,key)}
  await renderAllStudentNotes();
  if(!exit&&inlineNoteTarget===t&&f.elements.teacher_private){
   f.querySelector('[data-inline-private]')?.remove();
   enhanceTeacherNoteForm(f,t.n,allNotesData,t.owner,key,allNoteBookings);
  }
 }catch(err){resumeNoteDraft(f);if(t===inlineNoteTarget)setStudioNotice(status,err.message,'error')}
 finally{unlock();refreshLessonNoteEmailButton(f)}
};

function paintMaterialStudentNotes(el,rows,review=false){
 el.replaceChildren(make('h3','',review?'Student Notes · 학생 노트':'My Notes · 내 노트'));
 if(!rows.length)el.append(make('p','tiny','아직 작성한 노트가 없습니다.'));
 for(const n of rows){
  const box=make('div','material-student-note');
  box.append(make('p','tiny',qaTimestamp(n.created)),make('h3','',n.expression),make('p','',n.meaning));
  el.append(box);
 }
}
function addMaterialStudentNote(r,refresh,parent=learningBody){const identity=qaIdentity();if(!identity.startsWith('student:')||!canUseVocabulary())return;const panel=make('form','learning-form');panel.append(make('h3','','My Notes · 내 노트'));const title=learningField(panel,'제목','expression','input',200),body=learningField(panel,'노트','meaning','textarea',1000);title.value=r.title.slice(0,200);const chosen=String(window.getSelection()?.toString()||'').trim();if(chosen)body.value=chosen.slice(0,1000);const status=make('p','message'),save=make('button','secondary','Save · 저장');save.type='submit';panel.append(save,button('Cancel','secondary',()=>panel.remove()),status);parent.prepend(panel);body.focus();panel.onsubmit=async e=>{e.preventDefault();if(identity!==qaIdentity())return;save.disabled=true;try{await api('studio/action',{action:'vocab_add',material_id:r.id,expression:title.value.trim(),meaning:body.value.trim()});if(identity!==qaIdentity())return;panel.remove();await refresh();loadVocabulary().catch(()=>{})}catch(err){status.textContent=err.message}finally{save.disabled=false}}}
async function openTeacherMaterials(owner,target=''){if(qaIdentity()!=='teacher'||!leaveMaterialEditor())return;if(view('adminMaterialsPage',false,{studentOwner:owner})===false)return;materialPageOwner=owner;materialPageSelected=target;materialListPage=1;materialEditing=false;$('#materialNoteForm').classList.add('hidden');$('#adminMaterialsSearch').value='';$('#adminMaterialsHeading').textContent=teacherStudentName(extraData?.students?.find(s=>s.id===owner),extraData?.students||[])+' · Lesson materials';$('#adminMaterialsList').textContent='Loading…';$('#adminMaterialPreview').replaceChildren();await refreshTeacherMaterials(!!target)}
async function refreshTeacherMaterials(jump=false){const owner=materialPageOwner,epoch=++materialPageEpoch;materialDetailEpoch++;if(qaIdentity()!=='teacher'||!owner)return;try{const q=new URLSearchParams({owner,page:String(materialListPage),q:$('#adminMaterialsSearch').value});if(jump&&materialPageSelected)q.set('target',materialPageSelected);const d=await learningApi('materials?'+q);if(epoch!==materialPageEpoch||owner!==materialPageOwner||qaIdentity()!=='teacher')return;materialPageRows=d.items||[];materialPageLessons=d.lessons||[];materialListPage=d.page;materialListPages=d.pages;paintTeacherMaterials()}catch(err){if(epoch===materialPageEpoch)$('#adminMaterialsList').textContent=err.message}}
function paintTeacherMaterials(){const list=$('#adminMaterialsList');list.replaceChildren();const rows=materialPageRows;if(!rows.some(r=>r.id===materialPageSelected)&&!materialEditing)materialPageSelected=rows[0]?.id||'';for(const r of rows){const b=button('','teacher-list-row',()=>{if(!leaveMaterialEditor())return;materialPageSelected=r.id;paintTeacherMaterials();collapseLearningListOnMobile("adminMaterialsPage")});b.classList.toggle('selected',r.id===materialPageSelected);b.append(make('span','',r.title),make('small','tiny',r.lesson_date?'Lesson: '+r.lesson_date+(r.lesson_start?' · '+r.lesson_start:''):'General material'),make('small','tiny','Sent: '+qaTimestamp(r.created)));list.append(b)}if(!rows.length)list.append(make('p','tiny','보낸 수업 자료가 없습니다.'));appendMaterialPager(list,materialListPage,materialListPages,page=>{if(!leaveMaterialEditor())return;materialListPage=page;materialPageSelected='';refreshTeacherMaterials()});if(!materialEditing)loadSelectedTeacherMaterial()}
async function loadSelectedTeacherMaterial(){const epoch=++materialDetailEpoch,owner=materialPageOwner,id=materialPageSelected;if(!id){showTeacherMaterial(null);return}$('#materialNoteForm').classList.add('hidden');$('#adminMaterialPreview').textContent='Loading…';try{const d=await learningApi('materials?'+new URLSearchParams({owner,id}));if(epoch!==materialDetailEpoch||qaIdentity()!=='teacher'||owner!==materialPageOwner||id!==materialPageSelected||materialEditing)return;materialPageNotes=d.student_notes||[];showTeacherMaterial(d.item)}catch(e){if(epoch===materialDetailEpoch&&qaIdentity()==='teacher'&&!materialEditing&&owner===materialPageOwner&&id===materialPageSelected)$('#adminMaterialPreview').textContent=e.message}}
function mountTeacherMaterialStudy(parent,title,text,source=null){
    text=String(text||'').trim();if(!text||qaIdentity()!=='teacher')return;
    const tools=make('div','teacher-material-study');
    parent.append(tools);
    const options=source?{seek:true,liveSource:[source]}:{seek:true};
    openReadAloud(title,text,tools,source,options);
    openPractice(title,text,[],false,true,tools,null,false,null,options);
}
async function showTeacherAttachmentStudy(r,parent){
    const a=r.attachment,ext=a.name.split('.').pop().toLowerCase();
    if(!['txt','pdf','docx'].includes(ext))return;
    const area=make('section','teacher-attachment-study'),status=make('p','tiny','Loading attachment text…'),navigation=make('div','teacher-material-document-nav'),content=make('div');
    area.append(status,navigation,content);parent.append(area);
    const owner=materialPageOwner,selected=materialPageSelected,identity=qaIdentity();
    const valid=()=>area.isConnected&&identity==='teacher'&&qaIdentity()===identity&&owner===materialPageOwner&&selected===materialPageSelected&&!materialEditing;
    let pages=[],index=0,requestId=0;
    const select=make('select');select.setAttribute('aria-label','Attachment page or section');
    const scan=button('OCR scan','secondary',async()=>{
        if(!valid()||scan.disabled)return;
        const page=pages[index]?.page,token=++requestId;
        scan.disabled=true;select.disabled=true;status.textContent='Recognizing scanned page…';
        try{const d=await api('admin/reader/document',{name:a.name,data:a.data,scan_page:page});if(!valid()||token!==requestId)return;const result=d.pages?.[0];if(!result?.text?.trim()){status.textContent='No text recognized on this page.';return;}pages[index]={...result,label:pages[index].label};paint();}
        catch(e){if(valid()&&token===requestId)status.textContent=e.message}
        finally{if(valid()&&token===requestId){select.disabled=false;scan.disabled=false;}}
    });
    navigation.append(select,scan);scan.hidden=true;select.hidden=true;
    function paint(){
        disposeInlineStudy(content);content.replaceChildren();
        const p=pages[index];if(!p)return;scan.hidden=ext!=='pdf'||!!p.text?.trim();
        status.textContent=p.text?.trim()?'':'No readable text on this page.';
        if(!p.text?.trim())return;
        const body=make('div','material-reading-text teacher-material-document-text',p.text);content.append(body);
        mountTeacherMaterialStudy(content,a.name+' · '+p.label,p.text,body);
    }
    select.onchange=()=>{index=Number(select.value);paint()};
    try{
        const result=await api('admin/reader/document',{name:a.name,data:a.data});
        if(!valid())return;
        for(const p of result.pages||[]){
            const text=String(p.text||'');const parts=[];
            for(let offset=0;offset<text.length;){let end=Math.min(offset+8000,text.length);if(end<text.length){const space=text.lastIndexOf(' ',end);if(space>offset+4000)end=space+1;}parts.push(text.slice(offset,end));offset=end;}
            if(!parts.length)parts.push('');
            parts.forEach((part,i)=>pages.push({...p,text:part,label:(ext==='pdf'?'Page '+p.page:'Section '+(i+1))+(ext==='pdf'&&parts.length>1?' · '+(i+1):'')}));
        }
        if(!pages.length){status.textContent='No readable text found.';navigation.hidden=true;return}
        for(const [i,p] of pages.entries()){const o=make('option','',p.label);o.value=String(i);select.append(o)}
        select.hidden=pages.length===1;paint();
    }catch(e){if(valid()){status.textContent=e.message;navigation.hidden=true}}
}
function showTeacherMaterial(r){
    const p=$('#adminMaterialPreview');disposeInlineStudy(p);p.replaceChildren();$('#materialNoteForm').classList.add('hidden');
    if(!r){p.textContent='새 수업 자료를 작성할 수 있습니다.';return}
    const header=make('div','teacher-material-preview-heading'),meta=make('div','teacher-material-meta');
    meta.append(make('h3','',r.title),make('p','tiny',r.lesson_date?'Related lesson: '+r.lesson_date+(r.lesson_start?' · '+r.lesson_start:''):'General material'),make('p','tiny',qaTimestamp(r.created)+(r.updated?' · 수정 '+qaTimestamp(r.updated):'')));
    header.append(meta,button('Edit · 수정','secondary',()=>editTeacherMaterial(r)),button('Save to library','secondary',async()=>{if(!admin||student)return;try{await api('admin/material-library',{action:'copy_sent',owner:materialPageOwner,id:r.id});if(admin&&!student)void openTeacherMaterialLibrary({owner:materialPageOwner})}catch(e){header.append(make('p','message',e.message))}}));p.append(header);
    const body=make('div','extra-text teacher-material-body');renderRich(body,r.text,r.rich);
    const text=body.textContent.trim();
    if(text||body.querySelector('img')){p.append(body);if(text)mountTeacherMaterialStudy(p,r.title,text,body)}
    if(r.attachment){const actions=make('div','board-actions');actions.append(attachButton(r.attachment,'lesson_material'));if(/\.(pdf|docx|txt)$/i.test(r.attachment.name))actions.append(materialReaderButton(r.attachment));p.append(actions);if(r.attachment.name.toLowerCase().endsWith('.docx'))renderDocxMaterial(r,p,false);else if(r.attachment.name.toLowerCase().endsWith('.txt'))showTeacherAttachmentStudy(r,p);}
    const notes=make('div','material-student-notes');paintMaterialStudentNotes(notes,materialPageNotes.filter(n=>n.material_id===r.id),true);p.append(notes)
}
function editTeacherMaterial(r=null){if(qaIdentity()!=='teacher'||!materialPageOwner||!leaveMaterialEditor())return;materialEditing=true;materialEditVersion++;materialEditorURL=location.href;const f=$('#materialNoteForm');f.reset();f.dataset.materialId=r?.id||'';const lesson=f.elements.lesson_id;lesson.replaceChildren(make('option','','General material · No specific lesson'));lesson.options[0].value='';for(const row of materialPageLessons){const opt=make('option','',row.date+(row.start?' · '+row.start:'')+(row.duration?' · '+row.duration+' min':'')+(row.status==='historical'?' · Past lesson':''));opt.value=row.id;lesson.append(opt)}if(r?.lesson_id&&![...lesson.options].some(o=>o.value===r.lesson_id)){const opt=make('option','',r.lesson_date||'Previously linked lesson');opt.value=r.lesson_id;lesson.append(opt)}lesson.value=r?.lesson_id||'';f.elements.title.value=r?.title||'';setRichEditor(f,r?.text||'',r?.rich);$('#materialRemoveRow').classList.toggle('hidden',!r?.attachment);$('#materialAttachmentStatus').textContent=r?.attachment?'Existing attachment: '+r.attachment.name:'';$('#materialSave').textContent=r?'Save · 수정 저장':'Send · 보내기';setStudioNotice($('#materialSaveStatus'));$('#adminMaterialPreview').replaceChildren(make('h3','',r?'Edit lesson material':'New lesson material'));f.classList.remove('hidden');materialDraftBaseline=materialDraftSnapshot()}
$('#adminMaterialsBack').onclick=()=>{if(leaveMaterialEditor())returnToSelectedStudent(materialPageOwner)};$('#adminMaterialsSearch').oninput=()=>{materialPageEpoch++;materialDetailEpoch++;materialListPage=1;if(!materialEditing)materialPageSelected='';clearTimeout(materialSearchTimer);materialSearchTimer=setTimeout(()=>refreshTeacherMaterials(),250)};$('#adminNewMaterial').onclick=()=>editTeacherMaterial();$('#materialCancel').onclick=()=>{if(leaveMaterialEditor())paintTeacherMaterials()};
$('#materialNoteForm').onsubmit=async e=>{e.preventDefault();const f=e.target,owner=materialPageOwner,id=f.dataset.materialId,b=$('#materialSave'),status=$('#materialSaveStatus'),version=materialEditVersion;if(qaIdentity()!=='teacher'||!owner||!materialEditing||materialSaveBusy)return;materialSaveBusy=true;const inputs=[...f.querySelectorAll('input,select,textarea,button')].map(el=>[el,el.disabled]),ed=f.querySelector('.rich-editor'),editable=ed?.contentEditable;for(const [el] of inputs)el.disabled=true;if(ed)ed.contentEditable='false';unlockMaterialForm=()=>{for(const [el,disabled] of inputs)el.disabled=disabled;if(ed)ed.contentEditable=editable;unlockMaterialForm=()=>{}};const current=()=>qaIdentity()==='teacher'&&owner===materialPageOwner&&version===materialEditVersion&&materialEditing&&id===f.dataset.materialId;try{setStudioNotice(status,'저장 중…');const x={owner,id,lesson_id:f.elements.lesson_id.value,title:f.elements.title.value.trim(),text:f.elements.text.value,rich:richValue(f),attachment:await readAttachment(f.elements.attachment),remove_attachment:f.elements.remove_attachment.checked};if(!current())return;const d=await learningApi('materials',x);if(!current())return;materialEditing=false;materialDraftBaseline=null;materialPageSelected=d.id;$('#adminMaterialsSearch').value='';await refreshTeacherMaterials(true)}catch(err){if(current())setStudioNotice(status,err.message,'error')}finally{if(version===materialEditVersion){materialSaveBusy=false;unlockMaterialForm()}}};
async function teacherStudentLearning(owner,gardenOnly=false){if(qaIdentity()!=='teacher')throw Error('Admin access required.');if(local){const items=extraRows().filter(r=>r.owner===owner&&['vocab','scrap'].includes(r.kind));return {items,garden:{points:0,growth_points:0,master_count:0,level:currentStudentLevel(extraData,owner),counts:{}}}}return api('admin/student-learning?owner='+encodeURIComponent(owner)+(gardenOnly?'&view=garden':''))}
async function renderTeacherGarden(el,owner,epoch){
 const box=make('div','card teacher-garden-card');
 box.lang='en';
 box.textContent='Loading Garden…';
 el.append(box);
 try{
  const d=await teacherStudentLearning(owner,true);
  if(qaIdentity()!=='teacher'||extraOwner!==owner||epoch!==studentDirectoryEpoch||!box.isConnected)return;
  const {g,art}=gardenView(d.garden,'student:'+owner,'teacherGarden');
  const visual=make('div','garden-teacher-art'),info=make('div'),main=make('div','garden-main');
  const label=g.n>=43?gardenLabel(g.plant,'teacherGardenMeaning'):null;
  gardenPicture(visual,art,label,label?g.plant.name+' · '+g.phase:g.phase);
  info.append(make('div','garden-name',g.goal),gardenLeaves(g),make('div','tiny',gardenLevel(g)));
  if(label)info.append(label);
  main.append(visual,info);
  const heading=make('div','garden-heading'),counts=make('div','tiny');
  heading.append(make('span','','Garden'),make('span','tiny','Completed · '+g.cycle));
  counts.textContent=gardenCounts(d.garden).map(item=>item.textContent).join(' · ');
  box.replaceChildren(heading,main,counts);
 }catch(err){if(box.isConnected)box.textContent=err.message}
}

async function openStudentLearning(owner,el){if(qaIdentity()!=='teacher'||extraOwner!==owner)return;let box=el.querySelector('.student-learning-review');if(!box){box=make('div','card student-learning-review');el.append(box)}box.textContent='Loading…';try{const d=await teacherStudentLearning(owner);if(qaIdentity()!=='teacher'||extraOwner!==owner||!box.isConnected)return;box.replaceChildren(make('h2','','Student Notes & Scraps'));window.StudioLearningInsights?.teacherSummary(box,d,owner);const notes=d.items.filter(r=>r.kind==='vocab'),scraps=d.items.filter(r=>r.kind==='scrap');const cols=make('div','student-learning-columns'),left=make('section'),right=make('section');left.append(make('h3','','Student Notes · '+notes.length));right.append(make('h3','','Scraps · '+scraps.length));cols.append(left,right);box.append(cols);
 function recording(parent,n){const r=d.recordings?.[n.id];if(!r)return;const shared=make('div','shared-recording-box');sharedRecordingPlayer(shared,n.id,r);parent.append(shared)}
 if(!notes.length)left.append(make('p','tiny','아직 작성한 노트가 없습니다.'));for(const n of notes){const item=extraCard(n.expression,n.meaning);item.prepend(make('p','tiny','Student Note'+(n.material_id?' · 수업 자료':'')+' · '+qaTimestamp(n.created)));recording(item,n);left.append(item)}
 if(!scraps.length)right.append(make('p','tiny','스크랩이 없습니다.'));for(const n of scraps){const item=make('div','card extra-item'),details=make('details'),body=make('div','extra-text');renderRich(body,n.text,n.rich);details.append(make('summary','',n.title),body);if(n.attachment)details.append(attachButton(n.attachment,'lesson_note'));item.append(details);recording(item,n);right.append(item)}box.scrollIntoView({block:'start',behavior:'smooth'})}catch(err){if(box.isConnected)box.textContent=err.message}}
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
 status.setAttribute('role','status');const fresh=button('New material','primary',()=>editor());fresh.classList.add('teacher-library-new');fresh.title='New material';fresh.setAttribute('aria-label','New material');const toggle=button('Cards','secondary',()=>{const cards=rows.classList.toggle('teacher-library-cards');toggle.textContent=cards?'List':'Cards';toggle.setAttribute('aria-pressed',String(cards))});toggle.setAttribute('aria-pressed','false');toolbar.append(search,scope,toggle);assignPane.hidden=true;actions.hidden=true;host.append(toolbar,grid,actions,assignPane,status);
 let page=1,listSeq=0,detailSeq=0,selected='',timer,dirty=false,busy=false,assigning=false,roster=[];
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
    if(r.filename){const file=make('span','teacher-library-file',(r.filename.split('.').pop()||'FILE').toUpperCase());file.setAttribute('aria-hidden','true');open.append(file)}
    open.append(make('strong','',r.title),make('small','tiny',[r.tags,r.filename].filter(Boolean).join(' · ')));
    open.classList.toggle('selected',r.id===selected);if(r.id===selected)open.setAttribute('aria-current','true');row.append(selection,open);rows.append(row);
   }
   if(!data.items.length)rows.append(make('p','tiny','No matching materials.'));
   lessonPager(pager,page,data.pages,p=>{page=p;void refresh()},true);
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
   const result=await api('admin/material-library?id='+encodeURIComponent(id));if(!valid()||token!==detailSeq)return;
   const r={...result.item,id};detail.replaceChildren(make('h3','',r.title));if(r.tags)detail.append(make('p','tiny',r.tags));
   const body=make('div','extra-text');renderRich(body,r.text,r.rich);detail.append(body);
   if(r.attachment){const file=make('div','teacher-library-attachment-actions');file.append(attachButton(r.attachment,'lesson_material'));if(/\.(pdf|docx|txt)$/i.test(r.attachment.name)){file.append(materialReaderButton(r.attachment))}detail.append(file)}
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
  f.innerHTML='<label>Title<input name="title" maxlength="160"></label><label>Topic / level / tags<input name="tags" maxlength="200" placeholder="OPIc, Intermediate"></label><label>Content<textarea name="text" rows="7" maxlength="12000"></textarea></label><label>Attachment<input name="attachment" type="file" accept=".pdf,.png,.jpg,.jpeg,.txt,.docx,.xlsx,.pptx"></label><label class="check"><input name="remove_attachment" type="checkbox">Remove existing attachment</label>';
  f.elements.title.value=r?.title||'';f.elements.tags.value=r?.tags||'';f.elements.remove_attachment.closest('label').hidden=!r?.attachment;detail.append(f);installRich(f.id,'text');setRichEditor(f,r?.text||'',r?.rich);if(r?.attachment)f.append(make('p','tiny',r.attachment.name));
  const save=make('button','primary','Save to library');save.type='submit';f.append(save);f.elements.title.focus();f.oninput=()=>{dirty=true};f.onchange=f.oninput;
  f.onsubmit=async e=>{e.preventDefault();if(!valid()||busy)return;busy=true;save.disabled=true;
   try{const d=await mutate({action:'save',id:r?.id||'',title:f.elements.title.value,tags:f.elements.tags.value,text:f.elements.text.value,rich:richValue(f),attachment:await readAttachment(f.elements.attachment),remove_attachment:f.elements.remove_attachment.checked});if(!valid())return;dirty=false;busy=false;scope.value='all';search.value='';page=1;await preview(d.id);await refresh();message('Saved to library.','success')}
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
  if(!roster.length){
   const loading=make('p','tiny','Loading students…');assignPane.append(loading);
   try{const data=await workspace();if(!current())return;roster=data.students||[];}
   catch(e){if(current()){loading.remove();message(e.message)}return}
   loading.remove();
  }
  if(!current())return;
  const filter=make('input'),students=make('div','teacher-library-students'),selectedOwners=new Set(owner?[owner]:[]),footer=make('div','teacher-library-assignment-footer');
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
   for(const s of roster.filter(s=>!String(s.id).startsWith('trialguest_')&&(!s.enrollment_status||s.enrollment_status==='active'||s.id===owner)&&matchesSearch(filter.value,s.name)).slice(0,100)){
    const label=make('label','check'),check=make('input');check.type='checkbox';check.checked=selectedOwners.has(s.id);check.onchange=()=>{check.checked?selectedOwners.add(s.id):selectedOwners.delete(s.id);updateSend()};label.append(check,document.createTextNode(teacherStudentName(s,roster)));students.append(label)
   }
   if(!students.children.length)students.append(make('p','tiny','No matching students.'));
  }
  filter.oninput=paint;footer.append(send);assignPane.append(filter,students,footer);paint();updateSend();filter.focus();
 }
 search.oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>{page=1;void refresh()},250)};
 scope.onchange=()=>{chosen.clear();renderActions();page=1;void refresh()};
 void refresh();
}
function setNoteLibrarySelection(form,r){
 let field=form.elements.library_material_id;
 if(!field){field=make('input');field.type='hidden';field.name='library_material_id';form.append(field)}
 field.value=r.id;
 const clear=form.querySelector('[data-note-library-clear]');if(clear)clear.hidden=false;
 if(!form.elements.teaching_materials.value)form.elements.teaching_materials.value=r.title;
 if(!r.attachment&&r.text&&confirm('Insert this material’s text into Today’s Lesson?')){const editor=form.querySelector('.rich-editor');if(editor){editor.append(make('p','',r.title),richFragment(r.rich||''));if(!r.rich)editor.append(make('p','',r.text));editor.dispatchEvent(new Event('input',{bubbles:true}))}else form.elements.text.value=[form.elements.text.value,r.text].filter(Boolean).join('\n\n');}
 const status=form.querySelector('[data-note-library-status]');if(status)status.textContent=r.attachment?'Selected: '+r.attachment.name:'Selected: '+r.title;
 form.dispatchEvent(new Event('input',{bubbles:true}));
}
$('#adminMaterialsHeading').closest('.teacher-page-heading').append(button('Material Library','secondary',()=>openTeacherMaterialLibrary({owner:materialPageOwner})));

// Build a single date index from booked lessons and previously saved notes.
// Use the existing note editor/preview instead of duplicating its persistence.
function teacherLessonPickerRows(data,bookings){
 const roster=new Map(data.students.filter(s=>!String(s.id).startsWith('trialguest_')).map(s=>[s.id,s]));
 const key=(owner,booking)=>JSON.stringify([owner,booking]);
 const notes=new Map(data.items.filter(n=>n.kind==='note'&&roster.has(n.owner)&&n.booking).map(n=>[key(n.owner,n.booking),n]));
 const rows=[];
 for(const booking of bookings){
  const student=roster.get(booking.student_id);
  if(!student||!booking.date)continue;
  const noteKey=key(student.id,booking.id),note=notes.get(noteKey);
  if(!note&&!['paid','demo'].includes(booking.status))continue;
  rows.push({student,booking,note,date:booking.date,start:booking.start||'',end:booking.end||''});
  notes.delete(noteKey);
 }
 for(const note of notes.values()){
  if(!note.lesson_date)continue;
  rows.push({student:roster.get(note.owner),booking:null,note,date:note.lesson_date,start:note.lesson_start||'',end:''});
 }
 return rows.sort((a,b)=>a.date.localeCompare(b.date)||a.start.localeCompare(b.start)||a.student.name.localeCompare(b.student.name));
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
  const [data,bookings]=await Promise.all([workspace(),local?Promise.resolve(load()):api('admin/records').then(r=>r.records)]);
  if(current())mountTeacherLessonPicker(host,data,bookings);
 }catch(error){if(current())host.textContent=error.message}
}
function mountTeacherLessonPicker(host,data,bookings){
 const lessons=teacherLessonPickerRows(data,bookings),tabs=make('div','teacher-note-picker-tabs'),byDate=button('날짜별','secondary',()=>changeView('date')),byStudent=button('학생별','secondary',()=>changeView('student'));
 const datebar=make('div','teacher-note-picker-date'),date=make('input'),q=make('input'),list=make('div','teacher-note-picker-lessons'),students=make('div','teacher-picker-students');
 date.type='date';date.value=teacherNotesFilters?.date||today();date.setAttribute('aria-label','수업 날짜');
 q.type='search';q.value=teacherNotesFilters?.query||'';q.placeholder='학생 이름 검색';q.setAttribute('aria-label','Search students');
 function moveDate(direction){
  const current=new Date((date.value||today())+'T12:00:00Z');current.setUTCDate(current.getUTCDate()+direction);date.value=current.toISOString().slice(0,10);paintLessons();
 }
 const prev=button('‹','secondary',()=>moveDate(-1)),next=button('›','secondary',()=>moveDate(1)),todayButton=button('오늘','secondary',()=>{date.value=today();paintLessons()});
 prev.setAttribute('aria-label','이전 날짜');next.setAttribute('aria-label','다음 날짜');
 datebar.append(prev,date,next,todayButton);tabs.append(byDate,byStudent);host.replaceChildren(tabs,datebar,q,list,students);
 function paintLessons(){
  teacherNotesFilters={date:date.value,query:q.value,mode:'date'};
  list.replaceChildren();const rows=lessons.filter(r=>r.date===date.value&&matchesSearch(q.value,r.student.name,teacherStudentName(r.student,data.students)));
  for(const row of rows){
   const entry=make('div','teacher-note-picker-lesson'),time=make('span','teacher-note-picker-time',row.start+(row.end?'–'+row.end:'')||(row.note?'시간 미기록':'')),info=make('div','teacher-note-picker-person');
   info.append(make('strong','',teacherStudentName(row.student,data.students)),make('span',row.note?'teacher-note-written':'tiny',row.note?'작성 완료':'미작성'));
   const open=button(row.note?'일지 보기':'일지 작성',row.note?'secondary':'primary',()=>void openTeacherPickedLesson(row));
   entry.append(time,info,open);list.append(entry);
  }
  if(!rows.length)list.append(make('p','tiny','해당 날짜의 수업이 없습니다.'));
 }
 function paintStudents(){
  teacherNotesFilters={date:date.value,query:q.value,mode:'student'};
  students.replaceChildren();
  for(const s of data.students.filter(s=>!String(s.id).startsWith('trialguest_')&&matchesSearch(q.value,s.name,s.email)).slice(0,100))
   students.append(button(teacherStudentName(s,data.students),'secondary',()=>void openAllStudentNotes(s.id)));
  if(!students.children.length)students.append(make('p','tiny','No matching students.'));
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
 d.addEventListener('close',()=>d.remove(),{once:true});d.showModal();host.textContent='Loading…';
 try{
  const data=await workspace();
  if(!d.open||qaIdentity()!=='teacher')return;
  const q=make('input'),list=make('div','teacher-picker-students');q.type='search';q.placeholder='Search students';q.setAttribute('aria-label','Search students');host.replaceChildren(q,list);
  function paint(){list.replaceChildren();for(const s of data.students.filter(s=>!String(s.id).startsWith('trialguest_')&&matchesSearch(q.value,s.name,s.email)).slice(0,100)){
    const b=button(teacherStudentName(s,data.students),'secondary',()=>{d.close();view('extras',false,{studentOwner:s.id});selectStudentManagementTab('manual')});
    list.append(b)
   }if(!list.children.length)list.append(make('p','tiny','No matching students.'))}
  q.oninput=paint;paint();q.focus();
 }catch(e){if(d.open)host.textContent=e.message}
}
function syncTeacherWorkspaceNav(){
 const main=$('#studioMain');
 let nav=$('#teacherWorkspaceSideNav');
 const views=['teacher','extras','teacherNotesPage','teacherLibraryPage','adminAllNotesPage','adminMaterialsPage','teacherMessagesPage','teacherProfile','accountingPage'];
 const enabled=!!admin&&!student&&views.includes(currentStudioView)&&!config.review;
 document.body.classList.toggle('teacher-compact-workspace',enabled);
 if(!enabled){
  if(nav){
   if(window.innerWidth<1350)nav.querySelector('details').open=false;
   nav.hidden=true;
  }
  if(!admin){teacherNotesFilters=null;activeLibrary?.dispose();for(const id of ['teacherStudentPicker','lessonStudentPreview']){const d=$('#'+id);if(d?.open)d.close();}}
  return;
 }
 if(!nav){
  nav=make('aside','teacher-workspace-nav');nav.id='teacherWorkspaceSideNav';nav.setAttribute('aria-label','Studio workspace navigation');
  const disclosure=make('details','teacher-workspace-nav-details'),content=make('nav','teacher-workspace-nav-items');
  disclosure.append(make('summary','','Studio Workspace'));content.setAttribute('aria-label','Teaching');
  const rail=matchMedia('(min-width:1350px)');
  // A desktop rail can stay open across destinations. A narrow dropdown only opens on request.
  let railOpen=true;
  disclosure.open=rail.matches;
  disclosure.addEventListener('toggle',()=>{if(rail.matches)railOpen=disclosure.open});
  rail.addEventListener('change',()=>{disclosure.open=rail.matches&&railOpen});
  for(const [key,label,icon,action] of [
   ['teacher','수업예약','calendar',()=>view('teacher')],['extras','수강생','user',()=>view('extras')],['teacherNotesPage','Lesson Notes','note',()=>view('teacherNotesPage')],
   ['teacherLibraryPage','Lesson Materials','folder',()=>openTeacherMaterialLibrary()],['teacherReaderPage','Reader','book',()=>view('teacherReaderPage')],
   ['teacherMessagesPage','메시지','mail',()=>$('#teacherMessagesNav').click()],['accountingPage','Accounting','wallet',()=>view('accountingPage')],['sevenBeatitudes','커뮤니티','message',()=>view('sevenBeatitudes')],['teacherProfile','설정','tools',()=>view('teacherProfile')]
  ]){
   const b=button(label,'secondary',()=>{if(!rail.matches)disclosure.open=false;return action()});
   const glyph=make('span');glyph.dataset.icon='';glyph.dataset.actionIcon=icon;glyph.setAttribute('aria-hidden','true');
   b.dataset.navView=key;b.prepend(glyph);content.append(b);
  }
  disclosure.append(content);nav.append(disclosure);main.parentNode.insertBefore(nav,main);
  bindStudioDropdown(disclosure,content,{align:'start',enabled:()=>!rail.matches});
  const header=document.querySelector('body > header');if(header&&typeof ResizeObserver==='function'){const update=()=>document.body.style.setProperty('--teacher-nav-top',Math.ceil(header.getBoundingClientRect().height+12)+'px');new ResizeObserver(update).observe(header);update();}
 }
 const active=({adminAllNotesPage:'teacherNotesPage',adminMaterialsPage:'teacherLibraryPage'})[currentStudioView]||currentStudioView;
 nav.hidden=false;for(const b of nav.querySelectorAll('[data-nav-view]')){if(active===b.dataset.navView)b.setAttribute('aria-current','page');else b.removeAttribute('aria-current')}
}
