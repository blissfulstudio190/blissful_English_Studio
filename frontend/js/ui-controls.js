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

// STUDIO_APP_CONTROLS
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
