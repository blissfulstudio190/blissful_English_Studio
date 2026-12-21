// The sandbox never changes the teacher session. Sample and selected accounts
// have separate entry points so an unavailable student cannot fall back to a sample.
function openTeacherStudentPreview(ident=''){
 if(!inStudentDirectory()||local||window.studioStudentPreview||$('#teacherStudentPreviewDialog')?.open)return;
 const owner=currentManagedStudent();
 if(ident?owner?.id!==ident||!owner.preview_eligible:!!extraOwner)return;

 const params=new URLSearchParams({page:'my-lessons'});
 if(ident)params.set('student_id',ident);
 const url='/teacher/student-preview?'+params;
 const dialog=make('dialog','teacher-student-preview-dialog');
 dialog.id='teacherStudentPreviewDialog';
 dialog.dataset.ownerView='extras';
 dialog.dataset.owner=ident;
 dialog.setAttribute('aria-labelledby','teacherPreviewDialogTitle');
 const bar=make('div','month'),title=make('h2','','학생 화면 · '+(owner?teacherStudentName(owner,extraData.students):'샘플 계정'));
 title.id='teacherPreviewDialogTitle';
 const controls=make('div','board-actions'),frame=make('iframe');
 frame.title='학생 화면';
 frame.setAttribute('sandbox','allow-scripts');
 function size(mobileView){
  frame.classList.toggle('mobile-preview',mobileView);
  desktop.setAttribute('aria-pressed',String(!mobileView));
  mobile.setAttribute('aria-pressed',String(mobileView));
 }
 const desktop=button('Desktop','secondary',()=>size(false));
 const mobile=button('Mobile','secondary',()=>size(true));
 size(false);
 const newTab=newTabLink(url,'새 탭');
 newTab.id='teacherPreviewNewTab';
 controls.append(desktop,mobile,newTab,button('닫기','secondary',()=>dialog.close()));
 bar.append(title,controls);
 dialog.append(bar,make('p','tiny',owner?'읽기 전용 · 일기, 녹음, 첨부 제외':'샘플 전용 · 결제, 발송, 녹음과 AI 응답은 모의 동작입니다. 닫으면 기록이 초기화돼요.'),frame);
 frame.src=url;
 showTemporaryDialog(dialog);
}
document.getElementById('teacherSamplePreview')?.addEventListener('click',()=>openTeacherStudentPreview());
