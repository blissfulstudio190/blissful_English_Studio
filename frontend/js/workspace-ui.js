(()=>{const status=document.getElementById('teacherCalendarSyncStatus');if(!status)return;const b=document.getElementById('teacherCalendarRetry'),card=document.getElementById('teacherCalendarSyncCard');let busy=false;async function check(sync=false){if(!admin||student||busy)return;busy=true;b.disabled=true;try{if(sync){status.textContent='일정 동기화 중…';await api('admin/calendar/sync',{});}const r=await api('admin/calendar/status');if(!admin||student)return;const when=r.last_synced?new Date(r.last_synced*1000).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})+' KST':'아직 없음';const errors=r.error?.startsWith('Google authorization failed')?'Google 인증 갱신 필요'+(r.error.match(/HTTP [0-9]+/)?.[0]?' · '+r.error.match(/HTTP [0-9]+/)[0]:''):r.error||'';status.textContent=(r.enabled?'자동 연동 사용 중':r.configured?'연동 비활성화':'Google 인증 미설정')+' · 미반영 '+r.pending+'건 · 오류 '+r.failed+'건 · 마지막 반영 '+when+(errors?' · '+errors:'')+(r.reason?' · '+r.reason:'');}catch(e){status.textContent=e.message}finally{busy=false;b.disabled=false}}document.getElementById('teacherCalendarCheck').onclick=()=>check();b.onclick=()=>check(true);card?.addEventListener('toggle',()=>{if(card.open)check()});document.getElementById('teacherProfileNav')?.addEventListener('click',()=>check());setInterval(()=>{if(card?.open&&currentStudioView==='teacherProfile')check()},60000);})();
// Shared text + icon action vocabulary. Preserve the visible text, accessible
// name, existing SVG controls, and application-specific event handlers.
(()=>{
 const groups=[
  ['save',/^(?:save(?: and exit| private note)?|저장(?:하기| 후 닫기| 및 종료)?|.*(?:메모|설정|수정 내용|기록|프로필) 저장)$/i],
  ['edit',/^(?:edit|수정(?:하기)?|편집(?:하기)?|.* (?:수정|편집))$/i],
  ['trash',/^(?:delete|remove|삭제(?:하기)?|비우기|.* 삭제)$/i],
  ['search',/^(?:search|검색(?:하기)?|찾기|다음 찾기)$/i],
  ['plus',/^(?:add(?: date note| new)?|추가(?:하기)?|새로 만들기|.* 추가)$/i],
  ['close',/^(?:close|cancel|닫기(?: ✕)?|취소)$/i],
  ['download',/^(?:download|다운로드|.* 다운로드)$/i],
  ['upload',/^(?:upload|업로드|.* 업로드|새 문서 열기)$/i],
  ['print',/^(?:print|인쇄(?: \/ PDF 저장)?)$/i],
  ['copy',/^(?:copy|복사(?:하기)?|.* 복사)$/i],
  ['refresh',/^(?:refresh|새로고침|다시 시도|동기화)$/i],
  ['send',/^(?:send|보내기|.* 보내기|전송)$/i],
  ['mail',/^(?:send email|이메일 보내기|메일 보내기)$/i],
  ['check',/^(?:confirm|done|완료|확인|확정|모두 읽음)$/i],
  ['left',/^(?:back|뒤로|이전|돌아가기)$/i],
  ['right',/^(?:next|다음|계속하기)$/i],
  ['filter',/^(?:filter|필터)$/i],
  ['exit',/^(?:log out|로그아웃)$/i],
  ['calendar',/^(?:예약하기|수업 예약)$/i],
 ];
 const selector='button:not([data-study-icon]):not(.speech-control-icon):not([data-speech-action])';
 function decorate(el){
  if(!el.matches(selector)||el.querySelector('svg,img,i,[data-icon]')||el.closest('.rich-toolbar,.diary-rich-toolbar,#mobileNav')){el.removeAttribute('data-action-icon');return}
  const text=el.textContent.trim().replace(/\s+/g,' ');
  const icon=groups.find(([,pattern])=>pattern.test(text))?.[0];
  if(icon)el.dataset.actionIcon=icon;else el.removeAttribute('data-action-icon');
 }
 function scan(el){if(el.nodeType!==1)return;if(el.matches('button'))decorate(el);else for(const button of el.querySelectorAll(selector))decorate(button)}
 function start(){scan(document.body);new MutationObserver(records=>{
  for(const record of records){
   const button=(record.target.nodeType===1?record.target:record.target.parentElement)?.closest('button');
   if(button)decorate(button);
   else if(record.type==='childList')for(const node of record.addedNodes)scan(node);
  }
 }).observe(document.body,{subtree:true,childList:true,characterData:true})}
 if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',start,{once:true});else start();
})();
