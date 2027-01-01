// Set severity and copy together, including on retry and reset. The same state
// drives inline color and the accessible error summary below.
function setStudioNotice(el,text='',state='info'){
 el.dataset.noticeState=state;
 el.textContent=text;
}

// Brief confirmation for a finished action. Errors stay inline beside their form.
let studioToastTimer=0;
function studioToast(text,action=null,hold=false){
 let el=document.getElementById('studioToast');
 if(!el){el=document.createElement('div');el.id='studioToast';el.setAttribute('role','status');el.dataset.noticeState='info'}
 const host=topModalDialog()||document.body;
 if(el.parentElement!==host)host.append(el);
 el.replaceChildren(text);if(action)el.append(action);
 el.classList.add('show');
 clearTimeout(studioToastTimer);if(!hold)studioToastTimer=setTimeout(()=>el.classList.remove('show'),action?studioUndoDelay:4000);
}
// A problem with no form of its own to show it. It stays until closed, without blocking the page.
function studioProblem(text){
 const close=document.createElement('button');close.type='button';close.textContent='닫기';
 close.onclick=()=>document.getElementById('studioToast').classList.remove('show');
 studioToast(text,close,true);
}
// Small saved items leave the list at once and can be put back from the toast.
// The server delete runs only after that, so an interrupted page keeps the item.
const studioUndoDelay=6000,studioPendingDeletes=new Map();
function studioDeletePending(id){return studioPendingDeletes.has(id)}
function studioUndoableDelete(id,{text='삭제했어요',paint,commit,failed}){
 if(studioDeletePending(id))return;
 for(const entry of studioPendingDeletes.values())void entry.finish();
 let timer=0,started=false;
 const entry={async finish(){
  if(started)return;started=true;clearTimeout(timer);
  try{await commit()}catch(error){failed(error)}
  finally{studioPendingDeletes.delete(id);paint()}
 }};
 studioPendingDeletes.set(id,entry);timer=setTimeout(entry.finish,studioUndoDelay);paint();
 const undo=document.createElement('button');undo.type='button';undo.textContent='되돌리기';
 undo.onclick=()=>{
  if(started)return;started=true;clearTimeout(timer);studioPendingDeletes.delete(id);paint();
  document.getElementById('studioToast').classList.remove('show');
 };
 studioToast(text,undo);undo.focus({preventScroll:true});
}

// Shared error presentation; existing inline messages and request handling remain authoritative.
(function(){
 const selector='[role="alert"],[aria-invalid="true"][data-error],.message,.comment-error,[role="status"],#error,#readerStatus';
 const fail=/(?:고객센터(?:로|에) 문의|contact customer support|실패|오류|에러|못했|못하|못해|불가능|사용할 수 없|불러올 수 없|연결할 수 없|한도에 도달|다시 시도|다시 요청|인증이 필요|유효하지|확인해 주세요|동의해 주세요|입력해 주세요|선택해 주세요|수강권을 먼저|\b(?:error|failed|failure|unable|cannot|could not|unavailable|invalid|timed out|timeout|denied|quota|try again|HTTP [45]\d\d)\b)/i;
 const benign=/(?:오류 없음|no errors?|no failure|실패한 요청이 없습니다)/i;
 const notices=new Map(),seen=new WeakMap();
 let scheduled=false,activeScope=null,identity='';
 function eligible(el){
  if(!el.isConnected||el.closest('.studio-visible-error,[hidden],.hidden,dialog:not([open]),[aria-hidden=true]'))return false;
  if(el.closest('#printReceipt,.study-certificate,.receipt-preview-body,footer,script,style'))return false;
  return el.getClientRects().length>0&&getComputedStyle(el).visibility!=='hidden';
 }
 function scope(){const dialogs=[...document.querySelectorAll('dialog[open]')].filter(eligible);const modal=dialogs.findLast(d=>d.matches(':modal'));return modal||dialogs.at(-1)||document.body}
 function owner(){try{return typeof qaIdentity==='function'?qaIdentity():''}catch{return ''}}
 function panel(host){
  if(notices.has(host))return notices.get(host);
  const el=make('aside','studio-visible-error');el.hidden=true;el.setAttribute('aria-label','오류 알림');
  const heading=make('div','studio-error-heading'),title=make('span','','확인이 필요해요');
  const body=make('div');body.setAttribute('role','alert');body.setAttribute('aria-atomic','true');
  const record={el,body,entries:new Map()};
  const close=button('닫기','',()=>{record.entries.clear();render(record)});
  close.setAttribute('aria-label','오류 알림 닫기');
  heading.append(title,close);el.append(heading,body);if(host===document.body)(document.querySelector('main.wrap')||host).prepend(el);else host.prepend(el);notices.set(host,record);return record;
 }
 function render(record){
  const messages=[...new Set(record.entries.values())].slice(-4);
  if(record.last===messages.join('\n'))return;
  record.last=messages.join('\n');record.body.replaceChildren();
  for(const message of messages)record.body.append(make('p','studio-error-text',message));
  if(messages.some(msg=>/고객센터|customer support/i.test(msg))&&typeof openContact==='function'&&owner()!=='teacher'&&!config.review&&!record.el.closest('#learningToolsDialog[data-mode="contact"]')){
   record.body.append(button('고객센터 문의하기','link',()=>openContact()));
  }
  record.el.hidden=!messages.length;
 }
 function check(){
  scheduled=false;
  const host=scope(),who=owner();
  if(activeScope!==host||identity!==who){for(const rec of notices.values()){rec.entries.clear();render(rec)}activeScope=host;identity=who}
  for(const [h,rec] of notices){if(!h.isConnected){notices.delete(h);continue}for(const [source] of rec.entries)if(!eligible(source)||!source.textContent.trim()||!isError(source,source.textContent.trim()))rec.entries.delete(source);render(rec)}
  for(const el of host.querySelectorAll(selector)){
   if(el.matches('input,select,textarea'))continue;
   if(host===document.body&&el.closest('dialog'))continue;
   // Visibility needs the page's layout. Ask only when the answer matters, not for
   // every empty or informational message on every page change.
   const msg=el.textContent.trim(),error=msg&&msg.length<=600&&isError(el,msg);
   if(error?seen.get(el)===msg:!seen.has(el))continue;
   if(!eligible(el))continue;
   if(!error){seen.delete(el);continue}
   seen.set(el,msg);
   const rec=panel(host);rec.entries.set(el,msg);render(rec);
  }
 }
 function isError(el,msg){
  if(!msg)return false;
  // Structured status messages own their severity; unrelated legacy messages keep their fallback.
  const state=el.dataset.noticeState;
  if(state==='error')return true;
  if(state==='info'||state==='success')return false;
  return !benign.test(msg)&&(el.getAttribute('role')==='alert'||el.classList.contains('comment-error')||el.id==='error'||fail.test(msg));
 }
 function schedule(){if(scheduled)return;scheduled=true;requestAnimationFrame(check)}
 const observer=new MutationObserver(records=>{if(records.some(r=>!(r.target.nodeType===1?r.target:r.target.parentElement)?.closest('.studio-visible-error')))schedule()});
 observer.observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['hidden','class','open','aria-hidden','role','data-notice-state']});
 window.addEventListener('pageshow',schedule);schedule();
})();
