// Shared native controls. Keep labels as text, including user-supplied titles.
function make(tag,cls,text){
 const element=document.createElement(tag);
 if(cls)element.className=cls;
 if(text!==undefined)element.textContent=text;
 return element;
}

// A normal action must never submit its containing form.
function button(text,cls,fn){
 const action=make('button',cls,text);
 action.type='button';
 if(fn)action.onclick=fn;
 return action;
}

// Shared saved-expression action; wording is identical in Reader and Notebook.
function studioScrapAddLabel(){return '+스크랩'}
function scrapAddButton(onClick){return button(studioScrapAddLabel(),'secondary',onClick)}

// STUDIO_APP_CONTROLS
// Shared icon-only overflow action for buttons and native disclosure summaries.
// The same graphic rotates on compact screens; keep the control's original
// event handlers and a readable accessible name even when there is no text.
function studioMoreControl(control,label,title=label){
 const ns='http://www.w3.org/2000/svg',icon=document.createElementNS(ns,'svg');
 icon.setAttribute('viewBox','0 0 18 18');icon.setAttribute('aria-hidden','true');icon.setAttribute('focusable','false');
 icon.classList.add('studio-more-icon');
 for(const x of [3,9,15]){
  const dot=document.createElementNS(ns,'circle');
  dot.setAttribute('cx',String(x));dot.setAttribute('cy','9');dot.setAttribute('r','1.6');dot.setAttribute('fill','currentColor');icon.append(dot)
 }
 control.setAttribute('data-studio-more','');control.setAttribute('aria-label',label);control.title=title;
 control.replaceChildren(icon);
 return control;
}

// Optional explanatory copy only. Essential instructions, warnings, terms,
// feedback and authored content must not be hidden behind this disclosure.
function studioFeatureDescription(text,label='설명'){
 const detail=make('details','studio-feature-description');
 detail.append(make('summary','',label),make('p','tiny',text));
 return detail;
}
function resetStudioFeatureDescriptions(root){
 for(const detail of root.querySelectorAll('details.studio-feature-description[open]'))detail.open=false;
}

// Callers choose and validate the destination. Preview links receive their URL later.
function newTabLink(url,text,cls='secondary'){
 const link=make('a',cls,text);
 if(url)link.href=url;
 link.target='_blank';link.rel='noopener noreferrer';
 return link;
}

function submitButton(text,cls='primary'){
 const submit=make('button',cls,text);
 submit.type='submit';
 return submit;
}

// Only for single-use dialogs. Reusable dialogs own their state and cleanup.
function showTemporaryDialog(dialog){
 if(!dialog.isConnected)document.body.append(dialog);
 dialog.addEventListener('close',()=>dialog.remove(),{once:true});
 try{dialog.showModal()}
 catch(error){dialog.remove();throw error}
}

// Reusable forms keep their own submit, close and account checks. In particular,
// obtaining an already open dialog must not discard an in-progress form.
function studioFormDialog(id,headingId){
 const existing=document.getElementById(id);
 if(existing)return existing;
 const dialog=make('dialog','studio-compact-dialog');
 dialog.id=id;
 dialog.setAttribute('aria-labelledby',headingId);
 document.body.append(dialog);
 return dialog;
}

// Display pages are one-based. Filter and authorize the rows before calling this.
function studioListPage(rows,requested,size){
 if(!Number.isSafeInteger(size)||size<1)throw RangeError('Invalid page size');
 const total=Math.max(1,Math.ceil(rows.length/size));
 const page=Math.min(total,Math.max(1,Math.trunc(requested)||1));
 const start=(page-1)*size,end=Math.min(start+size,rows.length);
 return {page,total,start,end,items:rows.slice(start,end)};
}

function studioPageNumbers(page,total,short=false){
 // The purchase history keeps just the immediate neighbours. Other lists show
 // five inner pages, shifted at the ends, plus the first and last page.
 const start=short?Math.max(2,page-1):Math.max(2,Math.min(page-2,total-5));
 const end=Math.min(total-1,short?page+1:start+4);
 const numbers=[1];
 for(let n=start;n<=end;n++)numbers.push(n);
 if(total>1)numbers.push(total);
 return numbers;
}

// Also accepts a server-supplied page and total page count without slicing again.
function studioPager(host,{page,total},onChange,mode='numbers'){
 host.replaceChildren();
 if(total<=1)return;
 const history=mode==='history';
 const [back,forward]=({compact:['‹','›'],journal:['이전','다음'],english:['‹ Previous','Next ›']})[mode]||['‹ 이전','다음 ›'];
 const prev=button(back,'secondary',()=>onChange(page-1));
 const next=button(forward,'secondary',()=>onChange(page+1));
 if(!history&&mode!=='journal'&&mode!=='english'){
  prev.setAttribute('aria-label','이전 페이지');
  next.setAttribute('aria-label','다음 페이지');
 }
 prev.disabled=page<=1;
 next.disabled=page>=total;
 host.append(prev);
 if(history||mode==='numbers'){
  const list=({progressCalendar:'다음 수업',lessonNotesPager:'수업 일지',vocabPager:'표현 노트',reviewPager:'수강 후기'})[host.id]||'목록';
  let last=0;
  for(const n of studioPageNumbers(page,total,history)){
   if(last&&n>last+1)host.append(make('span','tiny','…'));
   const active=n===page;
   const action=button(String(n),'secondary'+(active?(history?' active':' page-current'):''),()=>onChange(n));
   if(!history)action.setAttribute('aria-label',list+' '+n+' 페이지');
   if(active)action.setAttribute('aria-current','page');
   action.disabled=history&&active;
   host.append(action);
   last=n;
  }
 }else host.append(make('span','tiny',page+' / '+total));
 host.append(next);
}

// Shared concise view for cached and newly returned learning feedback. Never
// rewrite saved explanations; the rest remains available without another AI call.
function studioFeedbackNote(text,cls=''){
 const host=make('div','studio-feedback-note '+cls),value=String(text||'').trim();
 const parts=typeof Intl.Segmenter==='function'?[...new Intl.Segmenter('ko',{granularity:'sentence'}).segment(value)].map(x=>x.segment):value.split(/(?<=[.!?])\s+|\n/);
 const first=parts[0]?.trim()||'',rest=value.slice(value.indexOf(first)+first.length).trim();
 if(value.length<=80||!rest){host.append(make('p','',value));return host}
 host.append(make('p','',first));
 const details=make('details');details.append(make('summary','','더 보기'),make('p','',rest));host.append(details);return host;
}

// Stored feedback can predate the AI limit. Keep the first three points visible
// and leave every remaining point accessible; numeric pronunciation scores do
// not consume a learning-tip slot.
function studioFeedbackList(text,{kind='',separator=/\n\s*\n/}={}){
 const host=make('div','studio-feedback-list'),points=String(text||'').split(separator).map(x=>x.trim()).filter(Boolean),scores=[];
 if(kind==='pronunciation'){
  while(points.length&&/^(정확도|유창성|완성도)\s+\d+(?:\.\d+)?%?$/.test(points[0]))scores.push(points.shift());
  if(scores.length)host.append(make('p','studio-feedback-scores',scores.join(' · ')));
 }
 for(const point of points.slice(0,3))host.append(studioFeedbackNote(point));
 if(points.length>3){
  const details=make('details','studio-feedback-overflow');details.append(make('summary','','더 보기'));
  for(const point of points.slice(3))details.append(studioFeedbackNote(point));
  host.append(details);
 }
 return host;
}
