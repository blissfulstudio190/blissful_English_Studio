(()=>{
 const status=document.getElementById('teacherCalendarSyncStatus');
 if(!status)return;
 const retry=document.getElementById('teacherCalendarRetry'),card=document.getElementById('teacherCalendarSyncCard');
 let busy=false;
 const setStatus=(message,state='info')=>{status.dataset.noticeState=state;status.textContent=message};
 async function check(sync=false){
  if(!admin||student||busy)return;
  busy=true;retry.disabled=true;
  try{
   if(sync){setStatus('일정 동기화 중…');await api('admin/calendar/sync',{});}
   const r=await api('admin/calendar/status');
   if(!admin||student)return;
   const when=r.last_synced?seoulTimestamp(r.last_synced)+' KST':'아직 없음';
   const authRejected=r.error?.startsWith('Google authorization rejected')||/^Google authorization failed.*HTTP (400|401|403)\b/.test(r.error||'');
   const authCode=authRejected?r.error.match(/\b(invalid_grant|invalid_client|unauthorized_client|invalid_request|invalid_scope|unsupported_grant_type|access_denied|admin_policy_enforced|temporarily_unavailable|server_error)\b/)?.[0]:null;
   const guidance=authCode==='invalid_grant'?'Refresh Token 거부 · 만료, 철회 또는 Client ID 불일치 확인':
    ['invalid_client','unauthorized_client'].includes(authCode)?'Google OAuth Client ID / Client Secret 확인':
    ['invalid_request','invalid_scope','unsupported_grant_type'].includes(authCode)?'Google OAuth 요청 및 권한 설정 확인':
    ['access_denied','admin_policy_enforced'].includes(authCode)?'Google 계정 권한 및 조직 정책 확인':
    'Google 인증 갱신 필요 · 상세 원인은 OAuth 응답 확인';
   const errors=authRejected?[guidance,r.error.match(/HTTP [0-9]+/)?.[0],authCode].filter(Boolean).join(' · '):r.error||'';
   const state=r.enabled?(r.failed>0?'자동 연동에 오류 발생':'자동 연동 사용 중'):r.configured?'연동 비활성화':'Google 인증 미설정';
   setStatus(state+' · 미반영 '+r.pending+'건 · 오류 '+r.failed+'건 · 마지막 반영 '+when+(errors?' · '+errors:'')+(r.reason?' · '+r.reason:''),Number(r.failed)>0||errors?'error':'info');
  }catch(e){if(admin&&!student)setStatus(e.message||'연동 상태 확인 실패','error')}
  finally{busy=false;retry.disabled=false}
 }
 document.getElementById('teacherCalendarCheck').onclick=()=>check();
 retry.onclick=()=>check(true);
 card?.addEventListener('toggle',()=>{if(card.open)check()});
 setInterval(()=>{if(card?.open&&currentStudioView==='teacherProfile')check()},60000);
})();
// Shared text + icon action vocabulary. Preserve the visible text, accessible
// name, existing SVG controls, and application-specific event handlers.
(()=>{
 const groups=[
  ['folder',/^폴더로 이동$/],['check',/^여러 개 선택$/],
  ['mistakes',/^(?:오답노트|my mistakes)(?:\s*·\s*\d+)?$/i],
  ['repeat',/^단어장 복습(?:\s*·\s*\d+)?$/i],
  ['vocab',/^(?:단어장(?: 복습|에 추가)?|나의 단어장|my notebook|saved expressions|뜻 확인)(?:\s*·\s*\d+)?$/i],
  ['search',/^(?:search|검색(?:하기)?|통합 검색|(?:내 )?학습 검색|일기 검색|찾기|다음 찾기)$/i],
  ['urgent',/^urgent$/i],['star',/^important$/i],
  ['calendar',/^(?:예약하기|수업 예약(?:하기)?|예약하러 가기|체험 (?:신청|예약)|신청하기|인증 후 신청하기|일반 예약|예약 확인|내 수업|reserve using student['’]s pass|reserve with pass|reserve for invited student|manual booking|calendar|캘린더 연동|체험 예약 확인)$/i],
  ['ticket',/^(?:수강권 (?:충전|안내|구매)|lesson passes|pass balances|충전 내역 확인|충전 내역)$/i],
  ['cart',/^(?:장바구니(?: 담기)?|계속 쇼핑|구매하기|← 장바구니|₩1 장바구니 담기)$/i],
  ['wallet',/^(?:결제하기|transactions|expenses|tax|payments & refunds|apply adjustment|(?:\+ )?(?:manual sale|manual refund|settlement|expense))$/i],
  ['book',/^(?:reader|reading|읽기|최근 문서 이어 읽기|continue learning|7 days of beatitudes(?:\s*일기 모음)?)$/i],
  ['practice',/^(?:listen & practice|listen & shadow|연습 시작|shadowing|쉐도잉|따라 읽기|선택 구간 쉐도잉|듣기 · 녹음 · 피드백)$/i],
  ['note',/^(?:본문 수정|최근 일기 이어 쓰기|all lesson notes|lesson notes|수업 일지|복습 자료 만들기|나의 수업 노트|공유받은 일기|일기 주제 관리)$/i],
  ['library',/^(?:내 문서함|my library|library)$/i],
  ['folder',/^(?:수업 자료|lesson materials|저장 목록)$/i],
  ['image',/^(?:사진 (?:추가|삽입|교체)|add photo|insert photo)$/i],
  ['clipboard',/^(?:텍스트 붙여넣기|붙여넣기|paste(?: text)?)$/i],
  ['repeat',/^(?:다시 연습|복습하기)$/i],
  ['save',/^(?:save(?: and exit| private note| changes| entry| profile| snapshot)?|저장(?:하기| 후 닫기| 및 종료)?|초안(?: 다시)? 저장|선택한 항목 저장|.*(?:메모|설정|수정 내용|기록|프로필|사진|표현|이름|개인정보|알림|항목) 저장(?:하기)?)$/i],
  ['edit',/^(?:edit|수정(?:하기)?|편집(?:하기)?|.* (?:수정|편집)|사진 변경|제목 변경|edit transactions)$/i],
  ['trash',/^(?:delete|remove|삭제(?:하기)?|비우기|.* 삭제|remove photo)$/i],
  ['plus',/^(?:\+?\s*add(?: date note| new| student| entry)?|\+ invite student|\+ new material|추가(?:하기)?|새로 만들기|새 일기|.* 추가)$/i],
  ['close',/^(?:close|cancel(?: edit)?|닫기|취소|게시 취소)$/i],
  ['download',/^(?:download|다운로드|.* 다운로드|.* csv|excel \/ csv|export tax records|export csv)$/i],
  ['upload',/^(?:upload|업로드|.* 업로드|새 문서 열기)$/i],
  ['print',/^(?:print(?: \/ save pdf)?|인쇄(?: \/ PDF 저장)?)$/i],
  ['copy',/^(?:copy|복사(?:하기)?|.* 복사)$/i],
  ['refresh',/^(?:refresh(?: status)?|새로고침|다시 시도|동기화|다시 불러오기|.* 다시 불러오기|.* 일정 동기화)$/i],
  ['mail',/^(?:send email|이메일 보내기|메일 보내기|new message \/ private messages)$/i],
  ['send',/^(?:send(?: reply)?|보내기|.* 보내기|전송|publish post|후기 등록하기|등록하기|게시|공개 범위 · 게시|승인 · 게시|댓글 등록)$/i],
  ['check',/^(?:confirm|done|apply|block|완료|확인|확정|변경 확정|인증 후 확인하기|모두 읽음|기억했어요|인증하기|인증번호 받기|인증 및 기록 연결|인증하고 연결|연동 상태 확인)$/i],
  ['left',/^(?:back|뒤로|이전|돌아가기|홈으로 돌아가기|‹ (?:my learning|나의 학습|student management|back to student list)|← 홈으로)$/i],
  ['right',/^(?:next|다음|계속하기|열기|더 보기)$/i],
  ['filter',/^(?:filter|필터)$/i],['exit',/^(?:log out|로그아웃)$/i],
  ['user',/^(?:로그인|회원 로그인|회원가입|teacher profile|account|invited students|학생 화면 보기|withdrawals)$/i],
  ['bell',/^(?:빈자리 알림 (?:신청|저장)|알림\s?신청|이 기기 연결|알림 연결)$/i],
  ['message',/^(?:favbread(?:\s*공개 게시판)?|게시판에서 보기|댓글 더 보기)$/i],
  ['report',/^(?:reports|overview|미리보기|수강후기)$/i],
  ['water-drop',/^(?:오늘 )?물주기(?: 완료)?$/],
 ];
 const controlSelector='button';
 const explicitIconSelector='[data-study-icon],.speech-control-icon,[data-speech-action]';
 const existingIconSelector='svg,img,i,[data-icon]';
 const protectedRegionSelector='.rich-toolbar,.diary-rich-toolbar,#mobileNav,[contenteditable]:not([contenteditable="false"]),.receipt-preview-body,.study-certificate';
 // These buttons show a saved title or name, or an English word to study such as back or close, so what is inside is not an action.
 const contentSelector='.reader-library-document,.reader-folder,.reader-annotation-entry,.student-note-open,.teacher-list-row,.daily-title-toggle,.directory-name-link,.insight-search-row,.site-notice-row,.direct-student-row,.scrap-lesson button[lang=en],.lesson-builder-pick';
 const observedAttributes=['data-study-icon','data-speech-action','data-icon','contenteditable'];

 function iconForLabel(label){
  const text=label.trim().replace(/\s+/g,' ');
  if([studioJournalLabels.diary,studioJournalLabels.learning].some(label=>label.toLowerCase()===text.toLowerCase()))return 'note';
  return groups.find(([,pattern])=>pattern.test(text))?.[0];
 }
 function mayDecorate(control){
  return !control.matches(explicitIconSelector)
   && !control.matches(contentSelector)
   && !control.querySelector(existingIconSelector)
   && !control.closest(protectedRegionSelector);
 }
 const practiceTitles=new WeakMap();
 function decorate(control){
  if(control.isConnected===false)return;
  const icon=mayDecorate(control)?iconForLabel(control.textContent):undefined;
  const autoTitle=practiceTitles.get(control);
  if(autoTitle && autoTitle===control.title && icon!=='practice')control.removeAttribute('title');
  if(icon!=='practice')practiceTitles.delete(control);
  else if(!control.title||control.title===autoTitle){
   control.title=control.textContent.trim();
   practiceTitles.set(control,control.title);
  }
  // A plain close button shows only ✕; its hidden text stays the accessible name.
  if(icon==='close'&&/^(?:닫기|close)$/i.test(control.textContent.trim()))control.dataset.closeMark='';
  else control.removeAttribute('data-close-mark');
  const previous=control.dataset.actionIcon;
  if(icon===previous)return;
  if(icon)control.dataset.actionIcon=icon;
  else control.removeAttribute('data-action-icon');
 }
 function collectControls(element,controls){
  if(element.nodeType!==1)return;
  if(element.matches(controlSelector)){controls.add(element);return}
  for(const control of element.querySelectorAll(controlSelector))controls.add(control);
 }
 function refreshControls(controls){
  for(const control of controls)decorate(control);
 }
 function refreshChanges(records){
  const controls=new Set();
  for(const record of records){
   const target=record.target.nodeType===1?record.target:record.target.parentElement;
   const control=target?.closest(controlSelector);
   if(control)controls.add(control);
   if(record.type==='attributes'&&record.attributeName==='contenteditable'){
    if(target)collectControls(target,controls);
   }else if(!control&&record.type==='childList'){
    for(const node of record.addedNodes)collectControls(node,controls);
   }
  }
  refreshControls(controls);
 }
 function start(){
  const controls=new Set();
  collectControls(document.body,controls);
  refreshControls(controls);
  // Limit attribute observation to ownership changes; never observe our own
  // data-action-icon writes or frequent Reader class/aria/progress updates.
  new MutationObserver(refreshChanges).observe(document.body,{
   subtree:true,childList:true,characterData:true,
   attributes:true,attributeFilter:observedAttributes,
  });
 }
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})();
