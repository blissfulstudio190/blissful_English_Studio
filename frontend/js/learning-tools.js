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
  const exportButton=button('기존 주석 포함 PDF 다운로드','secondary',async()=>{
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
 const notes=make('div','material-student-notes');paintMaterialStudentNotes(notes,(studentMaterialData.student_notes||[]).filter(n=>n.material_id===r.id));p.append(notes,button('+ My Notes · 내 노트','secondary',()=>addMaterialStudentNote(r,refreshStudentMaterials,p)))}
$('#studentMaterialsBack').onclick=()=>activateMyLessonTab('journey');$('#studentMaterialsSearch').oninput=()=>{studentMaterialEpoch++;studentMaterialDetailEpoch++;studentMaterialPage=1;studentMaterialSelected='';clearTimeout(studentMaterialSearchTimer);studentMaterialSearchTimer=setTimeout(()=>refreshStudentMaterials(),250)};

// Attached documents render only in the shared Reader.
async function openContact(){
 const identity=qaIdentity(),teacher=identity==='teacher',member=identity.startsWith('student:');
 const caption=teacher?'':member?'등록된 이메일로 답변을 보내드리며, 이곳에서도 확인하실 수 있습니다.':'입력하신 이메일로 답변을 보내드립니다. 이메일 주소를 정확히 입력하고 민감한 개인정보는 작성하지 마세요.';
 const e=learningOpen('고객센터','contact',caption,{compact:!teacher,captionRequired:!teacher&&!member});
 const list=make('div','learning-list'),deliveryLabels={sending:'이메일 발송 처리 중 (확인 필요)',sent:'이메일 발송 접수 완료',failed_or_uncertain:'이메일 발송 결과 확인 필요',unavailable:'이메일 발송 설정 확인 필요',no_email:'기존 문의 · 이메일 주소 없음'};
 function paint(items){
  if(e!==learningEpoch)return;
  list.replaceChildren();
  for(const r of items){
   const d=make('details','learning-entry');
   d.append(make('summary','',r.title+(teacher?' · '+(r.student_display_name||r.name):'')+' · '+(r.replies.length?'답변 완료':'답변 대기')),make('p','learning-passage',r.text));
   if(teacher&&r.contact_email)d.append(make('p','tiny','답변 이메일: '+r.contact_email));
   for(const reply of r.replies){
    d.append(make('p','tiny','Blissful Studio · '+qaTimestamp(reply.created)),make('p','learning-passage',reply.text));
    if(teacher&&reply.email_state)d.append(make('p','tiny',deliveryLabels[reply.email_state]||'이메일 상태 확인 필요'));
   }
   if(teacher)learningForm(d,[['답변','text','textarea',6000]],'답변 보내기',async(x,status,f)=>{
    const result=await learningApi('contact',{action:'reply',id:r.id,text:x.text});f.reset();
    setStudioNotice(status,'답변 저장 완료 · '+(deliveryLabels[result.email_state]||'이메일 상태 확인 필요'),result.email_state==='sent'?'success':'info');
    await refresh();
   });
   list.append(d);
  }
 }
 async function refresh(){const d=await learningApi('contact');paint(d.items)}
 if(!teacher){
  const fields=[['제목','title','input',160],['문의 내용','text','textarea',6000]];
  if(!member)fields.unshift(['이름','name','input',100],['이메일','email','input',200]);
  const form=learningForm(learningBody,fields,'문의 보내기',async(x,status,f)=>{
   await learningApi('contact',{...x,action:'new'});f.reset();
   setStudioNotice(status,window.studioSampleSession?'샘플 문의를 저장했어요. 이메일은 발송되지 않아요.':'문의가 접수되었습니다. 이메일로 답변을 보내드리겠습니다.','success');
   if(member)await refresh();
  });
  if(!member){form.elements.email.type='email';form.elements.email.autocomplete='email';form.elements.name.autocomplete='name';}
 }
 learningBody.append(list);
 if(member||teacher)try{await refresh()}catch(err){list.textContent=err.message}
}
$('#contactCenterOpen').onclick=openContact;$('#learningInboxOpen').onclick=()=>activateMyLessonTab('materials');
function syncLearningNav(){window.studioNotes?.sync();window.studioFriends?.sync();window.studioNoteBoards?.sync();window.studioStories?.sync();window.studioDailyQuestion?.sync();window.studioSpeakingSimulation?.sync();if(!canUseVocabulary())clearLearningOverview();if(gardenOwner&&gardenOwner!==qaIdentity()){gardenRequest++;resetGarden()}$('#contactCenterOpen').hidden=!!config.review;const allowed=!!student&&!student.guest_trial&&!admin&&!config.review&&!publicPage;$('#learningInboxOpen').classList.toggle('hidden',!allowed);$('#quickPracticeForm').classList.toggle('hidden',!allowed);if(!allowed)$('#quickPracticeForm').reset();if(learningDialog.open&&!['contact','readaloud'].includes(learningMode)&&!allowed&&!admin)learningDialog.close()}
for(const id of ['studentLogout','teacherLogout'])$('#'+id).addEventListener('click',()=>{if(learningDialog.open)learningDialog.close();stopPractice()});

$('#quickPracticeForm').onsubmit=e=>{e.preventDefault();if(!canUseVocabulary())return;const text=$('#quickPracticeText').value.trim();if(text)openPractice('따라 말하기 연습',text)};
