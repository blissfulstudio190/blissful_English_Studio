// One comments window for the whole site: Greenhouses, shared journals, the board and Toofish.
// A sheet from below on a phone, a column at the right on a computer. Each caller supplies its own
// requests; every request answers with the full list, so what is shown is always what is saved.
const studioComments=(()=>{
 'use strict';
 let sheet,slot,shown=null,panels=0;
 const emoji=[['❤️','하트'],['🙌','만세'],['🔥','불꽃'],['👏','박수'],['🥹','감동'],['😍','반함'],['😮','놀람'],['😂','웃음'],['🌱','새싹'],['💧','물방울']];
 // One row of quick emoji, as in a phone messenger. The device's own keyboard has the rest.
 function emojiRow(input,tag=false){
  const row=make('div','emoji-row');row.setAttribute('role','group');row.setAttribute('aria-label','이모지');
  for(const [face,name] of [...emoji,...(tag?[['@','회원 태그']]:[])]){
   const key=button(face,'',()=>{
    if(input.value.length+face.length>input.maxLength)return;
    input.setRangeText(face,input.selectionStart,input.selectionEnd,'end');
    input.dispatchEvent(new Event('input',{bubbles:true}));input.focus()
   });
   key.setAttribute('aria-label',name);key.onpointerdown=e=>e.preventDefault();row.append(key)
  }
  return row
 }
 function emojiPicker(panel,line,row){
  const toggle=button('','picture-emoji-more',e=>{
   const open=toggle.getAttribute('aria-expanded')!=='true';
   expand(open);
   if(open){
    row.scrollIntoView({block:'nearest'});
    if(e.detail===0)row.querySelector('button')?.focus();
   }
  });
  function expand(open){
   row.hidden=!open;
   toggle.setAttribute('aria-expanded',String(open));
   toggle.setAttribute('aria-label',open?'이모지 닫기':'이모지 열기');
  }
  const smile=document.createElementNS('http://www.w3.org/2000/svg','svg');
  smile.setAttribute('viewBox','0 0 24 24');smile.setAttribute('aria-hidden','true');
  smile.innerHTML='<circle cx="12" cy="12" r="9.5" fill="none" stroke="currentColor" stroke-width="1.7"/><circle cx="9" cy="10" r="1.2"/><circle cx="15" cy="10" r="1.2"/><path d="M8 14q4 5 8 0" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round"/>';
  toggle.append(smile);
  line.prepend(toggle);expand(false);
  panel.addEventListener('studio:comments-open',()=>expand(false));
  row.addEventListener('click',e=>{if(e.target.closest('button'))expand(false)});
  panel.addEventListener('keydown',e=>{
   if(e.key==='Escape'&&toggle.getAttribute('aria-expanded')==='true'&&toggle.offsetWidth){
    e.preventDefault();expand(false);toggle.focus();
   }
  });
 }
 // Journals keep an ISO time, the others seconds.
 const millis=created=>typeof created==='string'&&/^\d{4}-/.test(created)?Date.parse(created):studioTimestampMillis(created);
 function ago(created){
  const minutes=Math.floor((Date.now()-millis(created))/60000);
  if(!Number.isFinite(minutes))return '';
  if(minutes<1)return '방금';
  if(minutes<60)return minutes+'분';
  if(minutes<1440)return Math.floor(minutes/60)+'시간';
  if(minutes<10080)return Math.floor(minutes/1440)+'일';
  return Math.floor(minutes/10080)+'주'
 }
 function face(name,{photo,avatar}={}){
  const box=make('span','cmt-face');box.setAttribute('aria-hidden','true');
  if(/^\/api\/(?:friends|diary\/community)\/comment-photo\?[\w=&-]+$/.test(photo||'')){
   const img=make('img');img.src=photo;img.alt='';img.loading='lazy';img.onerror=()=>paintAvatar(box,null,name);box.append(img)
  }else paintAvatar(box,avatar,name);
  return box
 }
 // Use the CSS layout itself so the drag gesture and keyboard path never disagree with the sheet.
 const small=()=>getComputedStyle(sheet).getPropertyValue('--comment-side').trim()!=='1';
 function build(){
  sheet=make('dialog','comment-window');sheet.setAttribute('aria-labelledby','commentWindowTitle');
  const top=make('div','comment-window-top'),title=make('h2','','댓글'),close=button('','comment-window-close',()=>sheet.close());
  title.id='commentWindowTitle';close.setAttribute('aria-label','댓글 닫기');close.append(teacherActionIcon('close'));
  slot=make('div','comment-window-body');top.append(title,close);sheet.append(top,slot);document.body.append(sheet);
  sheet.onclick=e=>{
   if(e.target!==sheet)return;
   const r=sheet.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)sheet.close()
  };
  sheet.addEventListener('close',()=>{const closed=shown;shown=null;sheet.style.translate='';closed?.paint();if(closed?.toggle.isConnected)closed.toggle.focus({preventScroll:true})});
  // Pull the top edge down to put the sheet away.
  let from=null;
  top.onpointerdown=e=>{if(e.target.closest('button')||!small())return;from=e.clientY;top.setPointerCapture(e.pointerId)};
  top.onpointermove=e=>{if(from!==null)sheet.style.translate='0 '+Math.max(0,e.clientY-from)+'px'};
  top.onpointerup=top.onpointercancel=e=>{if(from===null)return;const pulled=e.clientY-from;from=null;sheet.style.translate='';if(e.type==='pointerup'&&pulled>90)sheet.close()};
  // The keyboard covers part of the page, so the sheet ends where the visible part ends. Its own
  // measurements are used: the page's height can still count a browser bar that has come back.
  const view=window.visualViewport;
  if(view)for(const event of ['resize','scroll'])view.addEventListener(event,fit)
 }
 function fit(){
  const view=window.visualViewport;if(!view||!sheet.open)return;
  sheet.style.setProperty('--seen',view.height+'px');sheet.style.setProperty('--seen-end',view.offsetTop+view.height+'px')
 }
 function open(talk){
  if(!sheet)build();
  if(sheet.open)sheet.close();
  talk.panel.dispatchEvent(new Event('studio:comments-open'));
  shown=talk;sheet.dataset.owner=qaIdentity();slot.replaceChildren(talk.panel);sheet.showModal();fit();talk.paint();
  if(!talk.loaded())void talk.load()
 }
 const close=()=>{if(sheet?.open)sheet.close()};
 /* `load`, `add`, `like`, `remove`, `pin` answer with [{id,name,text,created,parent,…}]. Leave out what the reader may not do. */
 function create(o){
  const panel=make('section','cmt-panel'),list=make('div','cmt-list'),said=make('p','cmt-said'),identity=qaIdentity(),folded=new Map();
  const active=()=>identity===qaIdentity()&&(o.active?.()??true);
  const toggle=button('',o.toggleClass||'',()=>o.gate?.()===false?undefined:open(talk)),number=make('span','cmt-number');
  let items=[],count=o.count||0,loaded=false,busy=false,target=null,input,submit,answering,tagging;
  panel.id='comments-'+(++panels);panel.setAttribute('aria-label','댓글');said.setAttribute('role','status');
  toggle.append(teacherActionIcon('comment'),number);toggle.setAttribute('aria-haspopup','dialog');toggle.setAttribute('aria-controls',panel.id);toggle.title='댓글';
  function paint(){
   number.textContent=count||'';toggle.setAttribute('aria-label','댓글'+(count?' '+count+'개':''));
   toggle.setAttribute('aria-expanded',String(shown===talk))
  }
  function entry(item,root){
   const row=make('article','cmt-entry'+(root?' cmt-reply':'')),copy=make('div','cmt-copy'),head=make('div','cmt-head'),foot=make('div','cmt-foot');
   const visit=o.visit?.(item),time=make('time','',ago(item.created));time.title=boardDate(millis(item.created)/1000);
   row.dataset.comment=item.id;
   head.append(visit?button(item.name,'cmt-name',()=>{close();visit()}):make('strong','cmt-name',item.name));
   // Only the teacher receives the registered name behind a nickname.
   if(item.real_name)head.append(make('span','cmt-real-name',item.real_name));
   head.append(time);
   if(item.badge)head.append(make('span','cmt-badge',item.badge));
   if(item.pinned)head.append(make('span','cmt-badge','📌 고정'));
   const act=(label,name,run)=>{const b=button(label,'cmt-act',run);b.setAttribute('aria-label',name);foot.append(b);return b};
   if(input)act('답글',item.name+'에게 답글',()=>answer(item,root||item));
   if(o.pin&&!root)act(item.pinned?'고정 풀기':'고정',item.name+' 댓글 '+(item.pinned?'고정 풀기':'고정'),()=>void send(()=>o.pin(item,!item.pinned)));
   if(item.can_delete&&o.remove)act('삭제',item.name+' 댓글 삭제',()=>{if(confirm('댓글을 삭제할까요?'))void send(()=>o.remove(item))});
   if(o.report&&!(item.mine??item.can_delete))act('신고',item.name+' 댓글 신고',()=>o.report(foot,item));
   const text=o.words?.(item)||make('p','',item.text);text.classList.add('cmt-text');
   copy.append(head,text,foot);row.append(face(item.name,item),copy);
   const total=make('span','',item.likes?Number(item.likes).toLocaleString():'');
   if(o.like){
    const like=button('','cmt-like',()=>void send(()=>o.like(item,!item.liked)));
    like.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 20S4 15.2 4 9.4A4.4 4.4 0 0 1 12 6.9a4.4 4.4 0 0 1 8 2.5C20 15.2 12 20 12 20Z"/></svg>';like.append(total);
    like.setAttribute('aria-pressed',String(!!item.liked));like.setAttribute('aria-label',item.name+' 댓글 좋아요 '+(item.likes||0));row.append(like)
   }else if(item.likes){total.prepend('♡ ');total.className='cmt-likes';row.append(total)}
   return row
  }
  function render(){
   const known=new Set(items.map(i=>i.id)),roots=items.filter(i=>!i.parent||!known.has(i.parent)),rows=[];
   for(const root of roots){
    rows.push(entry(root));
    const replies=items.filter(i=>i!==root&&i.parent===root.id).sort((a,b)=>millis(a.created)-millis(b.created));
    if(!replies.length)continue;
    const seen=folded.get(root.id)===true,more=button(seen?'답글 숨기기':'답글 '+replies.length+'개 보기','cmt-more',()=>{folded.set(root.id,!seen);render();list.querySelector('[data-thread="'+CSS.escape(root.id)+'"]')?.focus()});
    more.dataset.thread=root.id;rows.push(more);
    if(seen)rows.push(...replies.map(r=>entry(r,root)))
   }
   const at=list.scrollTop;list.replaceChildren(...rows);list.scrollTop=at;
   if(!items.length)list.append(make('p','cmt-none','아직 댓글이 없어요.'))
  }
  function answer(item,root){
   target=item?{id:root.id,name:item.name}:null;
   answering.hidden=!target;answering.firstChild.textContent=target?target.name+'님에게 답글':'';
   if(!item)return;
   const call='@'+item.name+' ';
   if(!input.value.trim()||/^@\S+ $/.test(input.value))input.value=call;
   if(tagging&&item.code)tagging.pick(item.name,item.code);
   input.dispatchEvent(new Event('input'));input.focus();input.setSelectionRange(input.value.length,input.value.length)
  }
  async function send(run,done){
   if(busy||!active())return;
   busy=true;panel.setAttribute('aria-busy','true');setStudioNotice(said);
   try{
    const next=await run();if(!active())return;
    const before=new Set(items.map(i=>i.id));items=next;count=next.length;loaded=true;
    const fresh=done?next.find(i=>!before.has(i.id)):null;
    if(fresh?.parent)folded.set(fresh.parent,true);
    render();paint();o.counted?.(count);done?.();
    if(fresh)list.querySelector('[data-comment="'+CSS.escape(String(fresh.id))+'"]')?.scrollIntoView({block:'nearest'})
   }catch(e){if(active())setStudioNotice(said,e.message,'error')}
   finally{busy=false;panel.removeAttribute('aria-busy')}
  }
  panel.append(list);
  if(o.add){
   const dock=make('div','cmt-dock'),field=make('div','cmt-field'),line=make('div','cmt-line');
   input=make('textarea');input.rows=1;input.maxLength=o.limit||1000;input.placeholder='댓글 남기기';input.setAttribute('aria-label','댓글 남기기');
   submit=button('등록','cmt-submit',()=>{
    const text=input.value.trim();if(!text){input.focus();return}
    void send(()=>o.add(text,{parent:target?.id,tags:tagging?.tags(text)}),()=>{if(input.value.trim()===text){input.value='';tagging?.clear();answer(null);input.dispatchEvent(new Event('input'))}})
   });
   submit.onpointerdown=e=>e.preventDefault();
   input.addEventListener('input',()=>field.classList.toggle('has-text',!!input.value.trim()));
   // On a computer Enter sends and Shift+Enter starts a new line.
   input.addEventListener('keydown',e=>{if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&!e.defaultPrevented&&matchMedia('(pointer:fine)').matches){e.preventDefault();submit.click()}});
   answering=make('div','cmt-answering');answering.hidden=true;answering.append(make('span'));
   const stop=button('','cmt-answering-stop',()=>{answer(null);input.focus()});stop.setAttribute('aria-label','답글 취소');stop.append(teacherActionIcon('close'));answering.append(stop);
   tagging=o.tagging?.(input,active);
   const teacher=identity==='teacher',mine=face(teacher?'Blissful':studentAvatarName(student),{avatar:teacher?null:student?.avatar});
   const row=emojiRow(input,!!tagging);
   field.append(input,submit);line.append(mine,field);emojiPicker(panel,line,row);dock.append(row,answering,...(tagging?[tagging.list]:[]),line);panel.append(dock)
  }
  panel.append(said);
  const talk={toggle,panel,paint,open:()=>open(talk),loaded:()=>loaded,load:()=>send(o.load),
   // Set what is already known, without asking the server again.
   set(next){if(busy)return;items=next;count=next.length;loaded=true;render();paint()},
   // A count that changed elsewhere is fetched again only when the comments are open or opened.
   update(next){if(busy||next===count)return;count=next;loaded=false;paint();if(shown===talk)void talk.load()}};
  paint();return talk
 }
 const sync=()=>{if(shown&&sheet.open&&sheet.dataset.owner!==qaIdentity())sheet.close()};
 return {create,emojiRow,close,sync}
})();
