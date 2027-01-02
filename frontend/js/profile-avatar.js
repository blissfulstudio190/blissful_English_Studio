function studentAvatarName(person){return String(person?.english_first_name||person?.nickname||'').trim()||String(person?.public_id||person?.username||'').trim()||'Student';}
function renderAvatar(){
 window.StudioCompactNavigation?.setAvatar?.(student?.avatar);
 if($('#profileAvatar'))paintMyAvatar($('#profileAvatar'));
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
