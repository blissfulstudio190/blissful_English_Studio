// Two boards of what members chose to share: 오답노트 and 단어장. A notebook stays private until its owner opens it.
window.studioNoteBoards=(()=>{
 'use strict';
 const kinds={mistake:'오답노트',vocab:'단어장'};
 const scopes={private:'나만 보기',friends:'팔로워만',members:'회원 전체',public:'전체 공개 (비회원 포함)'};
 const host=document.getElementById('sharedNotesBoard'),nav=document.getElementById('sharedNotesNav');
 const rpc=(action,data={})=>studioJsonRequest('shared-notes',{action,...data},undefined,{noStore:true});
 const open=()=>!local&&!config.review;
 const onPage=()=>!!host&&currentStudioView==='sharedNotesPage'&&open();
 const member=()=>qaIdentity().startsWith('student:')&&!student?.guest_trial&&open();
 let kind='mistake',run=0,after=null,busy=false,tabs,own,list,status,more,settings=null,settingsOwner='';
 async function readSettings(){
  const owner=qaIdentity();
  if(settings&&settingsOwner===owner)return settings;
  const saved=await rpc('settings');if(owner===qaIdentity()){settings=saved;settingsOwner=owner}
  return saved
 }
 // One control, on the board and in the notebook itself.
 function audience(which){
  const row=make('label','shared-notes-scope'),select=make('select'),owner=qaIdentity();
  row.append(make('span','','공개 범위'),select);
  // From the notebook itself this leads to what other members share.
  const line=make('div','shared-notes-line'),others=button('다른 회원 '+kinds[which],'link',()=>{line.closest('dialog')?.close();kind=which;view('sharedNotesPage')});
  select.setAttribute('aria-label','내 '+kinds[which]+' 공개 범위');select.dataset.sharedNotes=which;select.disabled=true;
  for(const [value,title] of Object.entries(scopes))select.add(new Option(title,value));
  const current=()=>row.isConnected&&owner===qaIdentity();
  readSettings().then(d=>{if(owner===qaIdentity()){select.value=d[which];select.disabled=false}}).catch(()=>{row.hidden=true});
  select.onchange=async()=>{
   select.disabled=true;
   try{
    const saved=await rpc('audience',{kind:which,audience:select.value});if(owner!==qaIdentity())return;
    settings=saved;settingsOwner=owner;
    for(const other of document.querySelectorAll('select[data-shared-notes='+which+']'))other.value=saved[which];
    studioToast(saved[which]==='private'?'이제 나만 볼 수 있어요.':'저장된 항목과 앞으로 저장할 항목이 게시판에 보여요. 하나씩 숨길 수도 있어요.');
    if(onPage()&&kind===which)void load(true)
   }catch(e){if(current()){select.value=settings?.[which]||'private';studioProblem(e.message)}}
   finally{select.disabled=false}
  };
  if(onPage())return row;
  line.append(row,others);return line
 }
 function card(item){
  const box=make('article','shared-note'+(item.hidden?' is-hidden':'')),head=make('div','shared-note-head'),said=make('p','tiny');
  said.setAttribute('role','status');
  if(item.name)head.append(make('strong','',item.name+(item.mine?' (나)':'')));
  const act=(label,fn)=>{
   const b=button(label,'secondary',async()=>{
    b.disabled=true;setStudioNotice(said);
    try{await fn()}catch(e){if(box.isConnected)setStudioNotice(said,e.message,'error')}finally{b.disabled=false}
   });head.append(b)
  };
  const english=kind==='vocab'?item.expression:item.after;
  if(item.mine&&item.removed)head.append(make('small','','스튜디오에서 내린 항목'));
  else if(item.mine)act(item.hidden?'다시 보이기':'숨기기',async()=>{
   const r=await rpc('hide',{id:item.id,hidden:!item.hidden});item.hidden=r.hidden;box.replaceWith(card(item))
  });
  else if(member()&&english&&english.length<=200)act('담기',async()=>{
   const saved=await api('studio/action',{action:'vocab_add',account:student.id,expression:english,
    meaning:kind==='vocab'?item.meaning:item.explanation,...(kind==='vocab'?{pronunciation:item.pronunciation.slice(0,120),example:item.example.slice(0,500),example_translation:item.example_translation.slice(0,500)}:{})});
   notebookSavedNotice('vocab',!!saved.already_saved)
  });
  else if(qaIdentity()==='teacher')act('내리기',async()=>{await rpc('hide',{id:item.id,hidden:true});box.remove()});
  if(member()&&!item.mine){
   const report=button('신고','link garden-comment-report',()=>studioFriends.reportForm(head,reason=>rpc('report',{kind,id:item.id,reason})));head.append(report)
  }
  const text=(cls,value,lang)=>{if(!value)return;const p=make('p',cls,value);if(lang)p.lang=lang;box.append(p)};
  if(head.childElementCount)box.append(head);
  if(kind==='vocab'){
   text('shared-note-word',item.expression,'en');text('tiny',item.pronunciation);text('',item.meaning);
   text('shared-note-example',item.example,'en');text('tiny',item.example_translation)
  }else{text('shared-note-before',item.before,'en');text('shared-note-after',item.after,'en');text('tiny',item.explanation)}
  box.append(said);return box
 }
 async function load(fresh=false){
  if(!onPage()||busy&&!fresh)return;
  if(fresh){run++;after=null;list.replaceChildren();more.hidden=true}
  const id=run,identity=qaIdentity(),current=()=>id===run&&identity===qaIdentity()&&onPage();
  busy=true;more.disabled=true;setStudioNotice(status,list.childElementCount?'':'불러오는 중…');
  try{
   const d=await rpc('feed',{kind,...(after?{after}:{})});if(!current())return;
   setStudioNotice(status);after=d.after;list.append(...d.items.map(card));more.hidden=!d.more;
   if(!list.childElementCount)setStudioNotice(status,'아직 공유된 '+kinds[kind]+(kind==='vocab'?'이':'가')+' 없어요.')
  }catch(e){if(current()){setStudioNotice(status,e.message,'error');more.hidden=false}}
  finally{if(id===run){busy=false;more.disabled=false}}
 }
 function choose(next,focus=false){
  kind=next;
  for(const [key,tab] of Object.entries(tabs)){const on=key===kind;tab.setAttribute('aria-selected',String(on));tab.tabIndex=on?0:-1;if(on&&focus)tab.focus()}
  list.setAttribute('aria-labelledby',tabs[kind].id);own.replaceChildren(...(member()?[audience(kind)]:[]));void load(true)
 }
 function build(){
  const bar=make('nav','neighbor-tabs shared-notes-tabs');bar.setAttribute('role','tablist');bar.setAttribute('aria-label','공유 노트');tabs={};
  for(const [key,title] of Object.entries(kinds)){
   const tab=button(title,'secondary',()=>choose(key));tab.id='sharedNotesTab-'+key;tab.setAttribute('role','tab');tab.setAttribute('aria-controls','sharedNotesList');
   tab.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();choose(key==='vocab'?'mistake':'vocab',true)}};
   tabs[key]=tab;bar.append(tab)
  }
  own=make('div');list=make('div','shared-notes-list');list.id='sharedNotesList';list.setAttribute('role','tabpanel');
  status=make('p','tiny');status.setAttribute('role','status');
  more=button('더 보기','secondary garden-feed-more',()=>void load());more.hidden=true;host.append(bar,own,list,status,more)
 }
 function openPage(){if(!onPage())return;if(!tabs)build();choose(kind)}
 let owner=null;
 function sync(){
  if(!nav)return;
  nav.hidden=!open();nav.classList.toggle('hidden',!open());
  // A member's button opens their own notebooks. The board is one step further, beside each audience.
  nav.querySelector('.header-menu-label').textContent=member()?'내 노트':'오답노트 · 단어장';
  if(owner===qaIdentity())return;
  owner=qaIdentity();settings=null;
  // Never leave one member's board for the next person on this browser.
  if(tabs){run++;busy=false;list.replaceChildren();own.replaceChildren();if(onPage())openPage()}
 }
 if(nav)nav.onclick=()=>member()?view('myLessons',false,{learningTab:'vocab'}):view('sharedNotesPage');
 // The account setting can narrow both notebooks.
 function reload(){
  settings=null;const selects=document.querySelectorAll('select[data-shared-notes]');
  if(selects.length)readSettings().then(d=>{for(const select of selects)select.value=d[select.dataset.sharedNotes]}).catch(()=>{})
 }
 return {openPage,audience,reload,sync}
})();
