
let materialPageOwner='',materialPageRows=[],materialPageNotes=[],materialPageLessons=[],materialPageSelected='',materialEditing=false,materialPageEpoch=0,materialDetailEpoch=0,materialListPage=1,materialListPages=1,materialSearchTimer;
// Keep unsent materials in the current editor; never autosend or store private content locally.
let materialDraftBaseline=null,materialSaveBusy=false,materialEditVersion=0,materialEditorURL='',unlockMaterialForm=()=>{};
function materialDraftSnapshot(){const f=$('#materialNoteForm');return JSON.stringify([f.elements.lesson_id.value,f.elements.title.value,f.querySelector('.rich-editor')?.innerHTML||f.elements.text.value,f.elements.remove_attachment.checked,Array.from(f.elements.attachment.files||[],a=>[a.name,a.size,a.lastModified,a.type])]);}
function materialDraftDirty(){return materialEditing&&materialDraftBaseline!==materialDraftSnapshot()}
function leaveMaterialEditor(){if(qaIdentity()!=='teacher')return true;if(materialSaveBusy){$('#materialSaveStatus').textContent='저장이 완료될 때까지 기다려 주세요.';return false}if(!materialEditing)return true;if(materialDraftDirty()&&!confirm('저장하지 않은 수업 자료 변경사항을 버릴까요?'))return false;materialEditing=false;materialDraftBaseline=null;return true}
window.addEventListener('beforeunload',e=>{if(qaIdentity()==='teacher'&&materialEditing&&(materialSaveBusy||materialDraftDirty())){e.preventDefault();e.returnValue=''}});
function clearTeacherWorkspace(page){if(page==='adminAllNotesPage'){allNotesEpoch++;allNotesOwner=null;allNoteRows=[];allNoteBookings=[];allNotesData=null;inlineNoteTarget=null;selectedNoteKey='';$('#adminAllNotesList').replaceChildren();$('#adminNotePreview').replaceChildren();detachNoteDraft($('#inlineNoteForm'));$('#inlineNoteForm').reset();$('#inlineNoteForm').classList.add('hidden');}else if(page==='adminMaterialsPage'){materialPageEpoch++;materialDetailEpoch++;materialListPage=1;materialListPages=1;clearTimeout(materialSearchTimer);materialPageOwner='';materialPageRows=[];materialPageNotes=[];materialPageLessons=[];materialPageSelected='';materialEditing=false;materialDraftBaseline=null;materialEditVersion++;unlockMaterialForm();materialSaveBusy=false;$('#adminMaterialsList').replaceChildren();$('#adminMaterialPreview').replaceChildren();$('#materialNoteForm').reset();$('#materialNoteForm').classList.add('hidden');}}
function returnToSelectedStudent(owner){if(!admin||!owner)return;view('extras',false,{studentOwner:owner})}
// Teacher-only editors are initialized after the authenticated role is established.
$('#teacherProfileNav').onclick=()=>view('teacherProfile');$('#teacherReaderNav').onclick=()=>view('teacherReaderPage');
$('#adminAddPast').onclick=()=>editInlineNote();$('#inlineNoteCancel').onclick=()=>{detachNoteDraft($('#inlineNoteForm'));inlineNoteTarget=null;$('#inlineNoteForm').classList.add('hidden');paintAllStudentNotes()};
$('#inlineNoteForm').onsubmit=async e=>{
 e.preventDefault();
 const f=e.target,t=inlineNoteTarget,status=$('#inlineNoteStatus'),exit=e.submitter?.value==='exit';
 if(!admin||student||!t||t.owner!==allNotesOwner||f.dataset.saving)return;
 const unlock=lockLessonNoteActions(f);
 try{
  const x={action:t.historical?'historical_note':'note',owner:t.owner,booking:t.n?.booking||'',...noteDraftSnapshot(f),attachment:await readAttachment(f.elements.attachment)};
  if(t.historical){x.lesson_date=f.elements.lesson_date.value;x.lesson_start=f.elements.lesson_start.value;if(!validHistoricalDate(x.lesson_date,x.lesson_start))throw Error('Choose a valid lesson date.');}
  if(!StudioLessonNoteFields.hasContent(x)&&!t.n?.attachment)throw Error('수업 내용 또는 숙제를 입력해 주세요.');
  if(!admin||t!==inlineNoteTarget)return;
  await pauseNoteDraft(f);
  if(!admin||student||t!==inlineNoteTarget||t.owner!==allNotesOwner){resumeNoteDraft(f);return}
  const saved=await extraAction(x),key=saved?.booking||x.booking;
  forgetNoteDraft(f);
  if(t!==inlineNoteTarget||!admin||t.owner!==allNotesOwner)return;
  t.n={...t.n,...x,booking:key,unwritten:false,historical:t.historical,attachment:x.attachment||t.n?.attachment};
  selectedNoteKey=key;
  f.elements.attachment.value='';
  $('#inlineNoteAttachment').textContent=t.n.attachment?'Existing attachment: '+t.n.attachment.name:'';
  if(exit){inlineNoteTarget=null;f.classList.add('hidden')}
  else{status.textContent='Saved';beginNoteDraft(f,t.owner,key)}
  await renderAllStudentNotes();
 }catch(err){resumeNoteDraft(f);if(t===inlineNoteTarget)status.textContent=err.message}
 finally{unlock();refreshLessonNoteEmailButton(f)}
};

function paintMaterialStudentNotes(el,rows){el.replaceChildren(make('h3','','Student Notes · 학생 노트'));if(!rows.length)el.append(make('p','tiny','아직 작성한 학생 노트가 없습니다.'));for(const n of rows){const box=make('div','material-student-note');box.append(make('p','tiny','Student Note · '+qaTimestamp(n.created)),make('h3','',n.expression),make('p','',n.meaning));el.append(box)}}
function addMaterialStudentNote(r,refresh,parent=learningBody){const identity=qaIdentity();if(!identity.startsWith('student:')||!canUseVocabulary())return;const panel=make('form','learning-form');panel.append(make('h3','','Student Note · 학생 노트'),make('p','tiny','학생 노트는 My Notes에 저장되며 담당 선생님도 확인할 수 있습니다.'));const title=learningField(panel,'제목','expression','input',200),body=learningField(panel,'노트','meaning','textarea',1000);title.value=r.title.slice(0,200);const chosen=String(window.getSelection()?.toString()||'').trim();if(chosen)body.value=chosen.slice(0,1000);const status=make('p','message'),save=make('button','secondary','Save · 저장');save.type='submit';panel.append(save,button('Cancel','secondary',()=>panel.remove()),status);parent.prepend(panel);body.focus();panel.onsubmit=async e=>{e.preventDefault();if(identity!==qaIdentity())return;save.disabled=true;try{await api('studio/action',{action:'vocab_add',material_id:r.id,expression:title.value.trim(),meaning:body.value.trim()});if(identity!==qaIdentity())return;panel.remove();await refresh();loadVocabulary().catch(()=>{})}catch(err){status.textContent=err.message}finally{save.disabled=false}}}
async function openTeacherMaterials(owner,target=''){if(qaIdentity()!=='teacher'||!leaveMaterialEditor())return;view('adminMaterialsPage');materialPageOwner=owner;materialPageSelected=target;materialListPage=1;materialEditing=false;$('#materialNoteForm').classList.add('hidden');$('#adminMaterialsSearch').value='';$('#adminMaterialsHeading').textContent=teacherStudentName(extraData?.students?.find(s=>s.id===owner),extraData?.students||[])+' · Lesson materials';$('#adminMaterialsList').textContent='Loading…';$('#adminMaterialPreview').replaceChildren();await refreshTeacherMaterials(!!target)}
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
    header.append(meta,button('Edit · 수정','secondary',()=>editTeacherMaterial(r)));p.append(header);
    const body=make('div','extra-text teacher-material-body');renderRich(body,r.text,r.rich);
    const text=body.textContent.trim();
    if(text||body.querySelector('img')){p.append(body);if(text)mountTeacherMaterialStudy(p,r.title,text,body)}
    if(r.attachment){const actions=make('div','board-actions');actions.append(attachButton(r.attachment,'lesson_material'));if(/\.(pdf|docx|txt)$/i.test(r.attachment.name))actions.append(materialReaderButton(r.attachment));p.append(actions);if(r.attachment.name.toLowerCase().endsWith('.docx'))renderDocxMaterial(r,p,false);else if(r.attachment.name.toLowerCase().endsWith('.txt'))showTeacherAttachmentStudy(r,p);}
    const notes=make('div','material-student-notes');paintMaterialStudentNotes(notes,materialPageNotes.filter(n=>n.material_id===r.id));p.append(notes)
}
function editTeacherMaterial(r=null){if(qaIdentity()!=='teacher'||!materialPageOwner||!leaveMaterialEditor())return;materialEditing=true;materialEditVersion++;materialEditorURL=location.href;const f=$('#materialNoteForm');f.reset();f.dataset.materialId=r?.id||'';const lesson=f.elements.lesson_id;lesson.replaceChildren(make('option','','General material · No specific lesson'));lesson.options[0].value='';for(const row of materialPageLessons){const opt=make('option','',row.date+(row.start?' · '+row.start:'')+(row.duration?' · '+row.duration+' min':'')+(row.status==='historical'?' · Past lesson':''));opt.value=row.id;lesson.append(opt)}if(r?.lesson_id&&![...lesson.options].some(o=>o.value===r.lesson_id)){const opt=make('option','',r.lesson_date||'Previously linked lesson');opt.value=r.lesson_id;lesson.append(opt)}lesson.value=r?.lesson_id||'';f.elements.title.value=r?.title||'';setRichEditor(f,r?.text||'',r?.rich);$('#materialRemoveRow').classList.toggle('hidden',!r?.attachment);$('#materialAttachmentStatus').textContent=r?.attachment?'Existing attachment: '+r.attachment.name:'';$('#materialSave').textContent=r?'Save · 수정 저장':'Send · 보내기';$('#materialSaveStatus').textContent='';$('#adminMaterialPreview').replaceChildren(make('h3','',r?'Edit lesson material':'New lesson material'));f.classList.remove('hidden');materialDraftBaseline=materialDraftSnapshot()}
$('#adminMaterialsBack').onclick=()=>{if(leaveMaterialEditor())returnToSelectedStudent(materialPageOwner)};$('#adminMaterialsSearch').oninput=()=>{materialPageEpoch++;materialDetailEpoch++;materialListPage=1;if(!materialEditing)materialPageSelected='';clearTimeout(materialSearchTimer);materialSearchTimer=setTimeout(()=>refreshTeacherMaterials(),250)};$('#adminNewMaterial').onclick=()=>editTeacherMaterial();$('#materialCancel').onclick=()=>{if(leaveMaterialEditor())paintTeacherMaterials()};
$('#materialNoteForm').onsubmit=async e=>{e.preventDefault();const f=e.target,owner=materialPageOwner,id=f.dataset.materialId,b=$('#materialSave'),status=$('#materialSaveStatus'),version=materialEditVersion;if(qaIdentity()!=='teacher'||!owner||!materialEditing||materialSaveBusy)return;materialSaveBusy=true;const inputs=[...f.querySelectorAll('input,select,textarea,button')].map(el=>[el,el.disabled]),ed=f.querySelector('.rich-editor'),editable=ed?.contentEditable;for(const [el] of inputs)el.disabled=true;if(ed)ed.contentEditable='false';unlockMaterialForm=()=>{for(const [el,disabled] of inputs)el.disabled=disabled;if(ed)ed.contentEditable=editable;unlockMaterialForm=()=>{}};const current=()=>qaIdentity()==='teacher'&&owner===materialPageOwner&&version===materialEditVersion&&materialEditing&&id===f.dataset.materialId;try{status.textContent='저장 중…';const x={owner,id,lesson_id:f.elements.lesson_id.value,title:f.elements.title.value.trim(),text:f.elements.text.value,rich:richValue(f),attachment:await readAttachment(f.elements.attachment),remove_attachment:f.elements.remove_attachment.checked};if(!current())return;const d=await learningApi('materials',x);if(!current())return;materialEditing=false;materialDraftBaseline=null;materialPageSelected=d.id;$('#adminMaterialsSearch').value='';await refreshTeacherMaterials(true)}catch(err){if(current())status.textContent=err.message}finally{if(version===materialEditVersion){materialSaveBusy=false;unlockMaterialForm()}}};
async function teacherStudentLearning(owner,gardenOnly=false){if(qaIdentity()!=='teacher')throw Error('Teacher access required.');if(local){const items=extraRows().filter(r=>r.owner===owner&&['vocab','scrap'].includes(r.kind));return {items,garden:{points:0,growth_points:0,master_count:0,level:currentStudentLevel(extraData,owner),counts:{}}}}return api('admin/student-learning?owner='+encodeURIComponent(owner)+(gardenOnly?'&view=garden':''))}
async function renderTeacherGarden(el,owner,epoch){const box=make('div','card teacher-garden-card');box.append(make('p','tiny','Loading learning garden…'));el.append(box);try{const d=await teacherStudentLearning(owner,true);if(qaIdentity()!=='teacher'||extraOwner!==owner||epoch!==studentDirectoryEpoch||!box.isConnected)return;const g=d.garden,state=StudioGardenArt.growth(g.level,g.growth_points,g.master_count,g.locked_level),art=make('div'),txt=make('div');art.innerHTML=StudioGardenArt.plant(state.stage,state.n,state.master,'student:'+owner);txt.append(make('h3','','My Learning Garden'),make('p','',state.phase+' · '+g.points+' pts'),make('p','tiny',(g.level||'')+' · 성장 '+state.n+'/100'+(state.lockedLevel?' · '+state.lockedLevel+' 필요':'')),make('p','tiny','읽기 '+(g.counts?.read||0)+' · 듣기 '+(g.counts?.listen||0)+' · 따라 읽기 '+(g.counts?.shadow||0)+' · Master '+(g.master_count||0)));box.replaceChildren(art,txt)}catch(err){if(box.isConnected)box.textContent=err.message}}
async function openStudentLearning(owner,el){if(qaIdentity()!=='teacher'||extraOwner!==owner)return;let box=el.querySelector('.student-learning-review');if(!box){box=make('div','card student-learning-review');el.append(box)}box.textContent='Loading…';try{const d=await teacherStudentLearning(owner);if(qaIdentity()!=='teacher'||extraOwner!==owner||!box.isConnected)return;box.replaceChildren(make('h2','','Student Notes & Scraps'));window.StudioLearningInsights?.teacherSummary(box,d,owner);const notes=d.items.filter(r=>r.kind==='vocab'),scraps=d.items.filter(r=>r.kind==='scrap');const cols=make('div','student-learning-columns'),left=make('section'),right=make('section');left.append(make('h3','','Student Notes · '+notes.length));right.append(make('h3','','Scraps · '+scraps.length));cols.append(left,right);box.append(cols);
 function recording(parent,n){const r=d.recordings?.[n.id];if(!r)return;const shared=make('div','shared-recording-box');sharedRecordingPlayer(shared,n.id,r);parent.append(shared)}
 if(!notes.length)left.append(make('p','tiny','아직 작성한 노트가 없습니다.'));for(const n of notes){const item=extraCard(n.expression,n.meaning);item.prepend(make('p','tiny','Student Note'+(n.material_id?' · 수업 자료':'')+' · '+qaTimestamp(n.created)));recording(item,n);left.append(item)}
 if(!scraps.length)right.append(make('p','tiny','스크랩이 없습니다.'));for(const n of scraps){const item=make('div','card extra-item'),details=make('details'),body=make('div','extra-text');renderRich(body,n.text,n.rich);details.append(make('summary','',n.title),body);if(n.attachment)details.append(attachButton(n.attachment,'lesson_note'));item.append(details);recording(item,n);right.append(item)}box.scrollIntoView({block:'start',behavior:'smooth'})}catch(err){if(box.isConnected)box.textContent=err.message}}
$('#teacherLogout').addEventListener('click',()=>{clearTeacherWorkspace('adminAllNotesPage');clearTeacherWorkspace('adminMaterialsPage');resetTeacherQaPanel();$('#adminStudentDetails').replaceChildren()});

