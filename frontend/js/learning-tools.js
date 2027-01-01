async function appendMaterialImage(parent,file){
 const type={png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg'}[file.name.split('.').pop().toLowerCase()];
 if(!type)return;
 const box=make('div'),epoch=studentMaterialDetailEpoch;parent.append(box);
 try{
  const bytes=await attachmentBytes(file);
  if(epoch!==studentMaterialDetailEpoch||!box.isConnected)return;
  const img=make('img','material-file-preview'),url=URL.createObjectURL(new Blob([bytes],{type}));
  studentMaterialURLs.push(url);img.src=url;img.alt=file.name;box.replaceWith(img);
 }catch{if(box.isConnected)box.append(make('p','tiny','첨부 이미지를 표시할 수 없습니다.'))}
}
// A student's own name for a material. The teacher keeps seeing the original title.
function materialRenameButton(r,heading){
 const open=button('이름 수정','secondary compact-action',()=>{
  const form=make('form','material-rename'),name=make('input'),save=submitButton('저장','primary'),status=make('p','message');
  name.maxLength=160;name.value=r.title;name.placeholder=r.original_title||r.title;name.setAttribute('aria-label','자료 이름');status.setAttribute('role','status');
  const close=()=>{form.remove();heading.hidden=false;open.focus({preventScroll:true})};
  form.append(name,save,button('취소','secondary',close),status);
  form.onkeydown=event=>{if(event.key==='Escape'&&!event.isComposing){event.preventDefault();close()}};
  form.onsubmit=async event=>{
   event.preventDefault();if(save.disabled)return;
   const identity=qaIdentity();save.disabled=true;
   try{
    await learningApi('materials',{action:'rename',id:r.id,title:name.value.trim()});
    if(identity!==qaIdentity()||!form.isConnected)return;
    studioToast('이름을 바꿨어요.');await refreshStudentMaterials(true);
   }catch(e){if(form.isConnected){save.disabled=false;setStudioNotice(status,e.message,'error')}}
  };
  heading.hidden=true;heading.after(form);name.focus();name.select();
 });
 open.hidden=!studioLearningInteractive();return open;
}
function showStudentMaterial(r,{targetPage=null}={}){releaseMaterialPreview();const p=$('#studentMaterialPreview');if(!r){p.replaceChildren();return}const heading=make('div','material-top-heading');if(r.lesson_date)heading.append(make('span','material-lesson-date',r.lesson_date));heading.append(make('h3','material-detail-title',r.title),materialRenameButton(r,heading));if(r.lesson_id)heading.append(button('수업 일지','secondary',()=>showLessonNote(r.lesson_id,r.lesson_date||'')));p.append(heading);const body=make('div','learning-passage material-reading-text');renderRich(body,r.text,r.rich);if(body.textContent.trim()||body.querySelector('img'))p.append(body);const text=body.textContent.trim();if(text){mountMaterialPractice(r,r.title,body,'text');mountLessonAnnotation(p,body,{...r,material_id:r.id},(studentMaterialData.annotations||[]).find(a=>a.note_id===r.id))}if(r.attachment){
 const a=r.attachment;
 p.append(lessonAttachmentActions(a,'lesson_material',{targetPage,materialId:r.id,title:r.title}));
 // The old material PDF annotation records remain downloadable with the original.
 if(r.legacy_pdf_annotations){
  const exportButton=button('PDF (주석 포함)','secondary',async()=>{
   const identity=qaIdentity();exportButton.disabled=true;
   try{const result=await learningApi('materials/'+encodeURIComponent(r.id)+'/pdf-study?page=1&export=1');if(identity===qaIdentity()&&exportButton.isConnected)pdfAnnotationDownload(result)}
   catch(e){if(exportButton.isConnected)centerNotice(e.message)}
   finally{exportButton.disabled=false}
  });p.append(exportButton);
 }
 for(const file of attachmentList(a))void appendMaterialImage(p,file);
}

 if(text){
  const manual=make('details','material-manual-search'),dictionary=make('div','material-dictionary');
  const word=make('input'),status=make('p','tiny');
  word.placeholder='영어 단어 또는 표현';word.maxLength=120;word.setAttribute('aria-label','사전 검색어');
  status.setAttribute('role','status');
  const read=()=>{const query=word.value.trim();status.textContent=query?'':'단어나 표현을 입력해 주세요.';return query};
  dictionary.append(word,notebookLabel(button('AI 사전','secondary',()=>{
   const query=read();if(query)openStudioDictionary(query,{origin:notebookOrigin('material',r.id)});
  }),'dictionary'),notebookDialogButton('vocab',()=>{
   const query=read();if(query)openVocabularySaveDialog(query,null,notebookOrigin('material',r.id));
  }),status);
  manual.append(notebookLabel(make('summary','','사전 검색'),'dictionary'),dictionary);p.append(manual);
 }
 const notes=make('div','material-student-notes');paintMaterialStudentNotes(notes,(studentMaterialData.student_notes||[]).filter(n=>n.material_id===r.id));p.append(notes,button('+ 내 노트','secondary',()=>addMaterialStudentNote(r,refreshStudentMaterials,p)))}
$('#studentMaterialsBack').onclick=()=>activateMyLessonTab('journey');$('#studentMaterialsSearch').oninput=()=>{studentMaterialEpoch++;studentMaterialDetailEpoch++;studentMaterialPage=1;studentMaterialSelected='';clearTimeout(studentMaterialSearchTimer);studentMaterialSearchTimer=setTimeout(()=>refreshStudentMaterials(),250)};

studioSupport.init();
$('#learningInboxOpen').onclick=()=>activateMyLessonTab('materials');
function syncLearningNav(){window.studioNotes?.sync();syncMistakePane();window.studioFriends?.sync();studioComments.sync();window.studioNoteBoards?.sync();window.studioStories?.sync();window.studioSpeakingSimulation?.sync();if(!canUseVocabulary())clearLearningOverview();if(gardenOwner&&gardenOwner!==qaIdentity()){gardenRequest++;resetGarden()}$('#contactCenterOpen').hidden=!!config.review;for(const id of ['supportNav','supportFloat'])document.getElementById(id).hidden=!!(config.review||admin||publicPage);const allowed=!!student&&!student.guest_trial&&!admin&&!config.review&&!publicPage;$('#learningInboxOpen').classList.toggle('hidden',!allowed);$('#quickPracticeForm').classList.toggle('hidden',!allowed);if(!allowed)$('#quickPracticeForm').reset();if(learningDialog.open&&!['contact','readaloud'].includes(learningMode)&&!allowed&&!admin)learningDialog.close()}
for(const id of ['studentLogout','teacherLogout'])$('#'+id).addEventListener('click',()=>{if(learningDialog.open)learningDialog.close();stopPractice()});

$('#quickPracticeForm').onsubmit=e=>{e.preventDefault();if(!canUseVocabulary())return;const text=$('#quickPracticeText').value.trim();if(text)openPractice('따라 말하기 연습',text)};
