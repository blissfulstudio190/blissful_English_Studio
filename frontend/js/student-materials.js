let studentMaterialOpenRequested=false,studentMaterialListOwner='',studentMaterialEpoch=0,studentMaterialData=null,studentMaterialSelected='',studentMaterialSourcePage=null,studentMaterialLessonFilter='',studentMaterialURLs=[],studentMaterialDetailEpoch=0,studentMaterialPage=1,studentMaterialSearchTimer;
function releaseMaterialPreview(){disposeInlineStudy($('#studentMaterialPreview'));$('#studentMaterialPreview').replaceChildren();for(const url of studentMaterialURLs)URL.revokeObjectURL(url);studentMaterialURLs=[]}
function clearStudentMaterials(preserveList=false){
 studentMaterialEpoch++;studentMaterialDetailEpoch++;clearTimeout(studentMaterialSearchTimer);studentMaterialData=null;studentMaterialSourcePage=null;studentMaterialOpenRequested=false;releaseMaterialPreview();$('#studentMaterialsList').replaceChildren();
 if(!preserveList){studentMaterialPage=1;studentMaterialSelected='';studentMaterialLessonFilter='';$('#studentMaterialsSearch').value='';setLearningListCollapsed($('#studentMaterialsPage'),false)}
}
function syncStudentMaterialListOwner(){
 const identity=qaIdentity();if(studentMaterialListOwner!==identity){clearStudentMaterials();studentMaterialListOwner=identity}
}
async function openMaterials(owner='',target='',sourcePage=null,lesson=''){const identity=qaIdentity();if(identity==='teacher'){if(owner)await openTeacherMaterials(owner,target);return}if(!identity.startsWith('student:'))return;if(learningDialog.open)learningDialog.close();syncStudentMaterialListOwner();if(currentStudioView!=='studentMaterialsPage')view('studentMaterialsPage');if((lesson||target)&&studentMaterialLessonFilter!==lesson){studentMaterialLessonFilter=lesson;studentMaterialPage=1;if(!target)studentMaterialSelected=''}if(target){studentMaterialSelected=target;studentMaterialSourcePage=sourcePage;studentMaterialOpenRequested=true}await refreshStudentMaterials(!!target)}
function appendMaterialPager(list,page,pages,change){if(pages<=1)return;const bar=make('div','board-actions');studioPager(bar,{page,total:pages},change,'compact');list.append(bar)}
// Common content state component. Retry is explicit and only for safe read operations.
function learningContentState(kind,title,detail='',retry=null){
 const box=make('div','studio-content-state');box.dataset.state=kind;box.dataset.noticeState=kind==='error'?'error':'info';box.setAttribute('role',kind==='error'?'alert':'status');
 const heading=make('p','studio-state-title',title);box.append(heading);
 if(detail)box.append(make('p','studio-state-detail',detail));
 if(kind==='loading'){const bar=make('div','studio-state-loading');bar.setAttribute('aria-hidden','true');bar.append(make('span'),make('span'));box.append(bar)}
 if(typeof retry==='function'){const control=button('다시 시도','secondary',retry);box.append(control)}
 return box;
}
function setLearningContentState(parent,kind,title,detail='',retry=null){parent.replaceChildren(learningContentState(kind,title,detail,retry))}
function materialFileLabel(attachment){
 return !attachment?.name?'':attachment.name.split('.').pop().toUpperCase()+(attachment.count>1?' · 파일 '+attachment.count+'개':'');
}
async function refreshStudentMaterials(jump=false){syncStudentMaterialListOwner();const epoch=++studentMaterialEpoch,identity=qaIdentity();studentMaterialDetailEpoch++;if(!identity.startsWith('student:')||currentStudioView!=='studentMaterialsPage')return;releaseMaterialPreview();setLearningContentState($('#studentMaterialPreview'),'loading','수업 자료를 불러오고 있어요.');try{const q=new URLSearchParams({page:String(studentMaterialPage),q:$('#studentMaterialsSearch').value});if(studentMaterialLessonFilter)q.set('lesson',studentMaterialLessonFilter);if(jump&&studentMaterialSelected)q.set('target',studentMaterialSelected);const data=await learningApi('materials?'+q);if(epoch!==studentMaterialEpoch||identity!==qaIdentity()||currentStudioView!=='studentMaterialsPage')return;studentMaterialPage=data.page;studentMaterialData=data;paintStudentMaterials()}catch(err){if(epoch===studentMaterialEpoch&&identity===qaIdentity()&&currentStudioView==='studentMaterialsPage'){setLearningContentState($('#studentMaterialsList'),'error','수업 자료를 불러오지 못했어요.',err.message,()=>refreshStudentMaterials(jump));$('#studentMaterialPreview').replaceChildren()}}}
function paintStudentMaterials(){
 if(!studentMaterialData||!qaIdentity().startsWith('student:'))return;
 const list=$('#studentMaterialsList'),rows=studentMaterialData.items.slice().sort((a,b)=>String(b.lesson_date||'').localeCompare(String(a.lesson_date||''))||String(b.lesson_start||'').localeCompare(String(a.lesson_start||'')));
 $('#studentMaterialsPage').classList.toggle('material-empty',!rows.length);
 if(!rows.length)setLearningListCollapsed($('#studentMaterialsPage'),false);
 if(!rows.some(r=>r.id===studentMaterialSelected)){studentMaterialSelected=rows[0]?.id||'';studentMaterialSourcePage=null;studentMaterialOpenRequested=false}
 list.replaceChildren();
 if(studentMaterialLessonFilter)list.append(button('모든 수업 자료','secondary',()=>{studentMaterialLessonFilter='';studentMaterialPage=1;studentMaterialSelected='';refreshStudentMaterials()}));
 function row(r,label=r.title,showType=true){
  const b=button('','teacher-list-row',()=>{
   studentMaterialSelected=r.id;studentMaterialSourcePage=null;studentMaterialOpenRequested=true;
   paintStudentMaterials();collapseLearningListOnMobile('studentMaterialsPage')
  });
  b.classList.toggle('selected',r.id===studentMaterialSelected);
  b.setAttribute('aria-current',r.id===studentMaterialSelected?'true':'false');
  b.append(make('span','material-list-title',label));
  if(showType&&r.attachment?.name)b.append(make('small','material-file-type',materialFileLabel(r.attachment)));
  return b;
 }
 // A repeated label is not proof of duplicate data. Group identical visible
 // titles on the same lesson date, keeping each original record selectable.
 const groups=new Map();
 for(const r of rows){
  const day=r.lesson_date||'일반 자료',type=materialFileLabel(r.attachment);
  const key=JSON.stringify([day,String(r.title||'').trim(),type]);
  if(!groups.has(key))groups.set(key,{day,type,items:[]});
  groups.get(key).items.push(r);
 }
 let previousDay;
 for(const {day,type,items} of groups.values()){
  if(day!==previousDay){list.append(make('h3','material-month-heading',day));previousDay=day}
  if(items.length===1){list.append(row(items[0]));continue}
  const group=make('details','material-title-group'),summary=make('summary','teacher-list-row');
  summary.append(make('span','material-list-title',items[0].title),make('small','material-file-type',[type,items.length+'개'].filter(Boolean).join(' · ')));
  group.append(summary);
  for(const [i,r] of items.entries()){
   const label='자료 '+(i+1)+(r.created?' · '+qaTimestamp(r.created):'');
   group.append(row(r,label,false));
  }
  group.open=items.some(r=>r.id===studentMaterialSelected);
  list.append(group);
 }
 if(!rows.length)list.append(learningContentState('empty','수업 자료가 없습니다.'));
 appendMaterialPager(list,studentMaterialPage,studentMaterialData.pages,page=>{studentMaterialPage=page;studentMaterialSelected='';refreshStudentMaterials()});
 void loadSelectedStudentMaterial();
}
async function loadSelectedStudentMaterial(){const epoch=++studentMaterialDetailEpoch,identity=qaIdentity(),id=studentMaterialSelected;releaseMaterialPreview();if(!id){showStudentMaterial(null);return}setLearningContentState($('#studentMaterialPreview'),'loading','수업 자료를 불러오고 있어요.');try{const d=await learningApi('materials?id='+encodeURIComponent(id),undefined,{headers:{'X-Studio-Attachments':'deferred'}});if(epoch!==studentMaterialDetailEpoch||identity!==qaIdentity()||id!==studentMaterialSelected||currentStudioView!=='studentMaterialsPage')return;studentMaterialData.annotations=d.annotations||[];studentMaterialData.student_notes=d.student_notes||[];const requested=studentMaterialOpenRequested;studentMaterialOpenRequested=false;const targetPage=studentMaterialSourcePage;studentMaterialSourcePage=null;showStudentMaterial(d.item,{targetPage});if(requested&&isReaderAttachment(d.item?.attachment)&&(!d.item.attachment.more?.length||Number.isInteger(targetPage))&&(!String(d.item.text||'').trim()&&!d.item.rich?.includes('<img ')||Number.isInteger(targetPage)))void openLessonAttachment(d.item.attachment,null,{targetPage,materialId:d.item.id})}catch(e){if(epoch===studentMaterialDetailEpoch&&identity===qaIdentity()&&id===studentMaterialSelected&&currentStudioView==='studentMaterialsPage')setLearningContentState($('#studentMaterialPreview'),'error','자료를 열지 못했어요.',e.message,()=>loadSelectedStudentMaterial())}}
function mountMaterialPractice(r,title,content,part){
 const text=(content.innerText||content.textContent).trim();
 if(!text)return;
 const controls=passagePractice(title,[content],{reader:{
  resumeSource:{kind:'material',id:r.id,part}
 }});
 controls.classList.add('source-study-material');
 if(!canUseVocabulary()){content.after(controls);return}
 const origin=notebookOrigin('material',r.id),bar=controls.querySelector('.source-study-actions');
 const host=make('div');
 const selection=notebookSelectionTools([content],origin,{bookmarkHost:host,wholePost:text,title:r.title});
 const scrap=host.firstElementChild;
 scrap.append(make('span','','스크랩'));
 bar.prepend(scrap);
 learningActions(bar,{study:readingStudyButton(title,text,origin)});
 content.after(selection,controls);
}
// All lesson-document entry points share the same authenticated Reader.
function isReaderAttachment(attachment){
 return /\.(pdf|docx|txt)$/i.test(attachment?.name||'');
}
async function openLearningFile(file,trigger,options={}){
 const identity=qaIdentity(),sourceView=currentStudioView;
 if(!identity||!window.teacherReader||!studioLearningInteractive())return;
 if(identity!==qaIdentity()||sourceView!==currentStudioView||(trigger&&!trigger.isConnected))return;
 const dialog=trigger?.closest('dialog');
 if(dialog?.id==='noteQuestionDialog'&&dialog.querySelector('textarea')?.value.trim()&&!confirm('작성 중인 질문을 닫고 파일을 열까요?'))return;
 // Navigation guards must run before closing a source dialog or importing.
 view('teacherReaderPage');
 if(qaIdentity()!==identity||currentStudioView!=='teacherReaderPage')return;
 if(dialog?.open)dialog.close();
 await window.teacherReader.importFile(file,null,options);
}
// Lesson pages carry only a file's name and reference. Its contents load once, on first use.
function attachmentReference(a){
 const field=['note_id','material_id','library_id','scrap_id','board_id','daily_id'].find(name=>a?.[name]);
 return field?{[field]:a[field],...(a.file?{file:a.file}:{})}:null;
}
// Every file of an attachment. The first can carry its contents; the others are always loaded by reference.
function attachmentList(attachment,reference=null){
 if(!attachment)return [];
 const {more=[],...first}=attachment,{file,...owner}=reference||attachmentReference(attachment)||{};
 return [first,...more.map(({id,name,data})=>({name,file:id,...(data?{data}:{}),...owner}))];
}
async function attachmentBytes(a){
 const reference=!a.data&&attachmentReference(a);
 if(reference)a.data=(await api(a.note_id&&!a.file?'studio/note-attachment?id='+encodeURIComponent(a.note_id):(a.board_id||a.daily_id?'post-attachment?':'studio/attachment?')+new URLSearchParams(reference))).attachment.data;
 return Uint8Array.from(atob(a.data),c=>c.charCodeAt(0));
}
async function openLessonAttachment(attachment,trigger,options={}){
 if(!isReaderAttachment(attachment)||!attachment.data&&!attachmentReference(attachment))return;
 try{
  const identity=qaIdentity(),sourceView=currentStudioView;
  // Only use old visual PDF coordinates when the Reader has not saved its own position.
  if(options.materialId&&identity.startsWith('student:')&&!local&&/\.pdf$/i.test(attachment.name)&&!Number.isInteger(options.targetPage)){
   // Look it up while the document opens; the Reader asks for it only when needed.
   const legacyPage=api('learning/position?'+new URLSearchParams({kind:'material',id:options.materialId})).then(async ({position})=>{
    const match=/^pdf-view:(\d+)$/.exec(position?.part||'');
    if(!match)return null;
    if(!attachment.data)await attachmentBytes(attachment);
    return position.fingerprint===StudioReadingPosition.fingerprint(attachment.data)?Number(match[1]):null;
   }).catch(()=>null);
   options={...options,legacyPage};
  }
  // The server already has a referenced file, so the browser neither downloads nor re-uploads it.
  const reference=!attachment.data&&attachmentReference(attachment);
  const file=reference?{name:attachment.name,reference}:new File([await attachmentBytes(attachment)],attachment.name);
  if(identity!==qaIdentity()||sourceView!==currentStudioView||(trigger&&!trigger.isConnected)||(options.materialId&&sourceView==='studentMaterialsPage'&&studentMaterialSelected!==options.materialId))return;
  await openLearningFile(file,trigger,options);
 }catch(err){centerNotice(err.message)}
}
function sameLessonDocumentTitle(title,filename){
 const normalize=value=>String(value||'').replace(/\s*\.(pdf|docx|txt)$/i,'').trim().replace(/\s+/g,' ').toLowerCase();
 return !!title&&normalize(title)===normalize(filename);
}
function lessonAttachmentActions(attachment,area,options={}){
 const [first,...others]=attachmentList(attachment,options.reference);
 if(others.length){
  const list=make('div','lesson-attachment-list');
  // Saved pages, titles and notebook sources belong to the first file.
  list.append(lessonAttachmentActions(first,area,{...options,title:''}),...others.map(file=>lessonAttachmentActions(file,area)));
  return list;
 }
 const row=make('div','board-actions lesson-attachment-actions');
 if(!isReaderAttachment(attachment)||!studioLearningInteractive()){
  row.append(attachButton(attachment,area));return row;
 }
 const open=button(sameLessonDocumentTitle(options.title,attachment.name)?'문서 열기':attachment.name,'secondary lesson-document-open',e=>openLessonAttachment(attachment,e.currentTarget,options));
 open.setAttribute('aria-label',attachment.name+' · Reader');
 row.append(open);
 const download=attachButton(attachment,area);
 download.textContent='다운로드';download.setAttribute('aria-label',attachment.name+' 다운로드');
 row.append(download);return row;
}
function studyTextReaderButton(title,text,origin){
 return button('본문 리더에서 열기','secondary',e=>openLearningFile(new File([String(text)],String(title||'수업 내용').slice(0,100)+'.txt',{type:'text/plain'}),e.currentTarget,{origin,fromBody:true}));
}
