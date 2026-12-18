// A separate, sandboxed student view; never change the teacher's login.
(function(){
 const open=document.getElementById('teacherStudentPreviewOpen'),picker=document.getElementById('teacherPreviewStudent'),status=document.getElementById('teacherPreviewStatus');
 if(!open||!picker)return;
 const allowed=()=>admin&&!student&&!config.review&&!local&&!window.studioStudentPreview&&currentStudioView==='teacherProfile';
 let epoch=0,loading=false;
 async function loadOptions(){
  if(!allowed()||loading)return;
  const request=++epoch,selected=picker.value;loading=true;picker.disabled=true;
  try{
   const data=await api('admin/student-preview-options');
   if(request!==epoch||!allowed())return;
   const students=data.students||[];
   picker.replaceChildren(new Option('샘플 계정',''),...students.map(s=>new Option(s.name+(students.filter(x=>x.name===s.name).length>1?' · '+(s.username||s.id.slice(-8)):''),s.id)));
   picker.value=[...picker.options].some(o=>o.value===selected)?selected:'';
   status.textContent='읽기 전용 · 개인 일기, 녹음 및 비공개 기록 제외';
  }catch(e){if(request===epoch&&allowed())status.textContent=e.message}
  finally{if(request===epoch){loading=false;picker.disabled=false}}
 }
 // Reload each time settings are opened, without requesting student records
 // until an eligible account is actually selected.
 window.loadTeacherPreviewOptions=loadOptions;
 window.clearTeacherPreviewOptions=()=>{++epoch;loading=false;picker.disabled=false;picker.replaceChildren(new Option('샘플 계정',''));const dialog=document.getElementById('teacherStudentPreviewDialog');if(dialog?.open)dialog.close()};
 picker.addEventListener('focus',()=>{if(picker.options.length===1)void loadOptions()});
 open.onclick=()=>{
  if(!allowed())return;
  let dialog=document.getElementById('teacherStudentPreviewDialog');
  if(!dialog){
   dialog=make('dialog');dialog.id='teacherStudentPreviewDialog';dialog.setAttribute('aria-label','학생 화면 보기');
   dialog.className='teacher-student-preview-dialog';
   const bar=make('div','month'),title=make('h2');title.id='teacherPreviewDialogTitle';bar.append(title);
   const controls=make('div','board-actions'),frame=make('iframe');
   frame.title='학생 화면';frame.setAttribute('sandbox','allow-scripts');
   const desktop=button('Desktop','secondary',()=>{frame.classList.remove('mobile-preview');desktop.setAttribute('aria-pressed','true');mobile.setAttribute('aria-pressed','false')});
   const mobile=button('Mobile','secondary',()=>{frame.classList.add('mobile-preview');desktop.setAttribute('aria-pressed','false');mobile.setAttribute('aria-pressed','true')});
   const newTab=make('a','secondary','새 탭');newTab.id='teacherPreviewNewTab';newTab.target='_blank';newTab.rel='noopener noreferrer';
   desktop.setAttribute('aria-pressed','true');mobile.setAttribute('aria-pressed','false');
   controls.append(desktop,mobile,newTab,button('닫기','secondary',()=>dialog.close()));bar.append(controls);
   dialog.append(bar,make('p','tiny','읽기 전용 · 개인 기록 및 첨부 파일 제외 · 실제 데이터 변경 불가'),frame);
   dialog.addEventListener('close',()=>{frame.src='about:blank'});
   document.body.append(dialog);
  }
  const url='/teacher/student-preview?'+new URLSearchParams({page:'my-lessons',...(picker.value?{student_id:picker.value}:{})});
  dialog.querySelector('#teacherPreviewDialogTitle').textContent='학생 화면 · '+picker.selectedOptions[0].textContent;
  dialog.querySelector('#teacherPreviewNewTab').href=url;
  dialog.querySelector('iframe').src=url;dialog.showModal();
 };
})();
