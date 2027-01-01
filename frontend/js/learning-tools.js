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

// Attached documents render only in the shared Reader.
async function openContact({topic='',question=''}={}){
 if(window.studioMockExam||publicPage){
  window.open('/?page=home&entry=contactCenterOpen','_blank','noopener');return;
 }
 const identity=qaIdentity(),teacher=identity==='teacher',member=identity.startsWith('student:');
 const caption=teacher?'':member?'등록된 이메일로 답변을 보내드리며, 이곳에서도 확인하실 수 있습니다.':'입력하신 이메일로 답변을 보내드립니다. 이메일 주소를 정확히 입력하고 민감한 개인정보는 작성하지 마세요.';
 const e=learningOpen(topic?'고객센터 · '+topic:'고객센터','contact',caption,{compact:!teacher,captionRequired:!teacher&&!member});
 await contactDesk(learningBody,()=>e===learningEpoch&&identity===qaIdentity(),topic,question);
}
// The same questions and answers, in the customer centre or in place on a payment page.
// With a topic, the title is already known and only this visit's question is listed.
async function contactDesk(host,live,topic='',question=''){
 const identity=qaIdentity(),teacher=identity==='teacher',member=identity.startsWith('student:');
 const list=make('div','learning-list'),deliveryLabels={sending:'이메일 발송 처리 중 (확인 필요)',sent:'이메일 발송 접수 완료',failed_or_uncertain:'이메일 발송 결과 확인 필요',unavailable:'이메일 발송 설정 확인 필요',no_email:'기존 문의 · 이메일 주소 없음',on_screen:'화면에서 바로 답변 · 이메일 없음'};
 const ai=!teacher&&!!config.contactAI&&!window.studioSampleSession;
 const state=r=>r.needs_person||!r.replies.length?(teacher&&r.needs_person?'직접 답변 필요':'답변 대기'):r.replies.at(-1).author==='ai'?'AI 답변':'답변 완료';
 function followUp(d,r){
  if(teacher||r.replies.at(-1)?.author!=='ai')return;
  if(r.needs_person){d.append(make('p','tiny','고객센터에서 직접 확인하고 답변드릴게요.'));return}
  const row=make('div','learning-actions'),status=make('p','message'),buttons=[];status.setAttribute('role','status');
  const act=(label,cls,action)=>buttons.push(button(label,cls,async()=>{
   for(const b of buttons)b.disabled=true;
   try{const result=await learningApi('contact',{action,id:r.id});if(live()){show(result.item);list.firstElementChild?.scrollIntoView({block:'end'})}}
   catch(err){for(const b of buttons)b.disabled=false;setStudioNotice(status,err.message,'error')}
  }));
  if(r.can_resend)act('청구서 다시 보내기','primary','resend');
  act('고객센터 답변 요청','secondary','person');
  row.append(...buttons);d.append(row,status);
 }
 // Replace or add one entry and leave it open, so the answer is read where it was asked.
 function show(item){entries=[item,...entries.filter(r=>r.id!==item.id)];paint(entries,item.id)}
 let entries=[];
 function paint(items,opened=''){
  if(!live())return;
  entries=items;list.replaceChildren();
  for(const r of items){
   const d=make('details','learning-entry');d.open=r.id===opened;
   d.append(make('summary','',r.title+(teacher?' · '+(r.student_display_name||r.name):'')+' · '+state(r)),make('p','learning-passage',r.text));
   if(teacher&&r.contact_email)d.append(make('p','tiny','답변 이메일: '+r.contact_email));
   for(const reply of r.replies){
    d.append(make('p','tiny',(reply.author==='ai'?'AI 답변 · ':'Blissful Studio · ')+qaTimestamp(reply.created)),make('p','learning-passage',reply.text));
    if(teacher&&reply.email_state)d.append(make('p','tiny',deliveryLabels[reply.email_state]||'이메일 상태 확인 필요'));
   }
   followUp(d,r);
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
  const fields=[...(topic?[]:[['제목','title','input',160]]),['문의 내용','text','textarea',6000]];
  if(!member)fields.unshift(['이름','name','input',100],['이메일','email','input',200]);
  let askAI=false;
  const form=learningForm(host,fields,'문의 보내기',async(x,status,f)=>{
   const instant=askAI;askAI=false;
   if(instant){
    aiSubmit.disabled=true;setStudioNotice(status,'답변을 찾고 있어요…');
    try{
     const {item}=await learningApi('contact',{...(topic?{title:topic}:{}),...x,action:'new',ai:true});f.reset();
     if(!live())return;
     const answered=item.replies.length>0;
     setStudioNotice(status,answered?'아래에 답변이 도착했어요.':'문의가 접수되었습니다. 고객센터에서 직접 확인하고 이메일로 답변드릴게요.','success');
     show(item);if(answered)list.firstElementChild?.scrollIntoView({block:'nearest'});
    }finally{aiSubmit.disabled=false}
    return;
   }
   await learningApi('contact',{...(topic?{title:topic}:{}),...x,action:'new'});f.reset();
   setStudioNotice(status,window.studioSampleSession?'샘플 문의를 저장했어요. 이메일은 발송되지 않아요.':'문의가 접수되었습니다. 이메일로 답변을 보내드리겠습니다.','success');
   if(member&&!topic)await refresh();
  });
  if(question)form.elements.text.value=question;
  const aiSubmit=submitButton('AI 답변');
  if(ai){
   const send=form.querySelector('button[type="submit"]'),actions=make('div','learning-actions');
   // Enter uses the first button, so the text is never sent to the provider by accident.
   send.className='secondary';send.before(actions);actions.append(send,aiSubmit);
   aiSubmit.onclick=()=>{askAI=true};send.onclick=()=>{askAI=false};
   form.addEventListener('invalid',()=>{askAI=false},true);
   actions.after(make('p','tiny','‘AI 답변’을 누르면 제목과 문의 내용이 Anthropic(미국)의 Claude로 전송되는 데 동의하는 것으로 봐요. 이름, 연락처, 주문 정보는 보내지 않아요.'));
  }
  if(!member){form.elements.email.type='email';form.elements.email.autocomplete='email';form.elements.name.autocomplete='name';}
 }
 host.append(list);
 if((member||teacher)&&!topic)try{await refresh()}catch(err){list.textContent=err.message}
}
// A question asked while paying opens under the order, so the payment screen stays as it is.
function paymentQuestion(box){
 let owner=null;const host=box.querySelector('div');
 box.ontoggle=()=>{
  if(!box.open||owner===qaIdentity())return;
  owner=qaIdentity();host.replaceChildren();
  const asked=owner;void contactDesk(host,()=>asked===qaIdentity(),'결제 문의');
 };
 return box;
}
document.querySelectorAll('[data-payment-question]').forEach(paymentQuestion);
document.addEventListener('click',event=>{
 const link=event.target.closest('a[data-support-topic]');
 if(!link||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
 event.preventDefault();openContact({topic:link.dataset.supportTopic});
});
$('#contactCenterOpen').onclick=()=>openContact();$('#learningInboxOpen').onclick=()=>activateMyLessonTab('materials');
function syncLearningNav(){window.studioNotes?.sync();syncMistakePane();window.studioFriends?.sync();studioComments.sync();window.studioNoteBoards?.sync();window.studioStories?.sync();window.studioSpeakingSimulation?.sync();if(!canUseVocabulary())clearLearningOverview();if(gardenOwner&&gardenOwner!==qaIdentity()){gardenRequest++;resetGarden()}$('#contactCenterOpen').hidden=!!config.review;const allowed=!!student&&!student.guest_trial&&!admin&&!config.review&&!publicPage;$('#learningInboxOpen').classList.toggle('hidden',!allowed);$('#quickPracticeForm').classList.toggle('hidden',!allowed);if(!allowed)$('#quickPracticeForm').reset();if(learningDialog.open&&!['contact','readaloud'].includes(learningMode)&&!allowed&&!admin)learningDialog.close()}
for(const id of ['studentLogout','teacherLogout'])$('#'+id).addEventListener('click',()=>{if(learningDialog.open)learningDialog.close();stopPractice()});

$('#quickPracticeForm').onsubmit=e=>{e.preventDefault();if(!canUseVocabulary())return;const text=$('#quickPracticeText').value.trim();if(text)openPractice('따라 말하기 연습',text)};
