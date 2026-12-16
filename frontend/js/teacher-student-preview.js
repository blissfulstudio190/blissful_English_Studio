// A separate, sandboxed student view; never change the teacher's login.
(function(){
 const open=document.getElementById('teacherStudentPreviewOpen');if(!open)return;
 open.onclick=()=>{
  if(!admin||student||config.review||local||window.studioStudentPreview)return;
  let dialog=document.getElementById('teacherStudentPreviewDialog');
  if(!dialog){
   dialog=make('dialog');dialog.id='teacherStudentPreviewDialog';dialog.setAttribute('aria-label','학생 화면 미리보기');
   dialog.style.cssText='width:min(1240px,98vw);max-width:98vw;padding:12px;max-height:96dvh';
   const bar=make('div','month');bar.append(make('h2','','학생 화면 미리보기'));
   const controls=make('div','board-actions'),frame=make('iframe');
   frame.title='학생 화면 (샘플 계정)';frame.setAttribute('sandbox','allow-scripts');
   frame.style.cssText='display:block;width:100%;height:76dvh;border:1px solid #e5e7eb;border-radius:10px;margin:8px auto 0;background:white';
   const desktop=button('Desktop','secondary',()=>{frame.style.width='100%';desktop.setAttribute('aria-pressed','true');mobile.setAttribute('aria-pressed','false')});
   const mobile=button('Mobile','secondary',()=>{frame.style.width='min(390px,100%)';desktop.setAttribute('aria-pressed','false');mobile.setAttribute('aria-pressed','true')});
   desktop.setAttribute('aria-pressed','true');mobile.setAttribute('aria-pressed','false');
   controls.append(desktop,mobile,button('닫기','secondary',()=>dialog.close()));bar.append(controls);
   dialog.append(bar,make('p','tiny','샘플 데이터 · 실제 예약, 결제, 발송 및 외부 서비스 연결은 차단됩니다.'),frame);
   dialog.addEventListener('close',()=>{frame.src='about:blank'});
   document.body.append(dialog);
  }
  dialog.querySelector('iframe').src='/teacher/student-preview?page=my-lessons';dialog.showModal();
 };
})();
