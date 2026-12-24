/* My Notebook → 노트: private free-form notes, separate from the teacher's Lesson Notes.
   Reuses the shared rich editor, autosave queue, passage player and selection tools. */
(function(){
 const root=$('#studentNotesCard'),form=$('#studentNoteForm');
 if(!root||!form)return;
 const paneButton=$('#notesPanel [data-notebook-pane=notes]'),listView=$('#studentNotesList'),editorView=$('#studentNoteEditor');
 const MAX_FILES=5,MAX_TEXT=50000,fileTypes='.pdf,.docx,.txt,.png,.jpg,.jpeg,.xlsx,.pptx,.hwp,.hwpx';
 const sourceKinds=[['note','수업 일지'],['lesson_material','수업 자료'],['speaking','OPIc · TOEIC'],['journal','일기']];
 const visibilities=[['private','나만 보기'],['teacher','스튜디오와 공유']];
 let owner='',items=[],folders=[],aiReady=false,filter='all',request=0,note=null,pane='',players=null,tools=null,opening=0;
 const available=()=>canUseVocabulary()&&!local&&!window.studioStudentPreview;
 const call=(data,path='')=>studioJsonRequest('student/notes'+path,data,undefined,{noStore:true,failureMessage:'노트를 불러오지 못했어요.'});
 const valid=()=>!!owner&&owner===qaIdentity()&&available();
 const newId=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
 const dayLabel=value=>{const [,m,d]=String(value||'').slice(0,10).split('-').map(Number);return m?m+'월 '+d+'일':''};
 const icon=(control,kind,label)=>studyIcon(control,kind,label);
 const editorTitle=()=>titleField.value.trim()||firstLine(body())||'내 노트';
 const firstLine=text=>String(text||'').split('\n').map(line=>line.trim()).find(Boolean)?.slice(0,80)||'';

 /* ---------- List ---------- */
 const add=button('새 노트','primary',()=>void openNote());add.dataset.actionIcon='plus';
 const search=make('input'),sort=make('select'),chips=make('div','student-note-folders'),folderBar=make('div','student-note-folder-actions');
 const listStatus=make('p','message'),list=make('div','student-note-list'),pager=make('div','journey-pager'),top=make('div','student-note-top');
 search.type='search';search.placeholder='제목과 본문 검색';search.maxLength=100;search.autocomplete='off';search.setAttribute('aria-label','노트 검색');
 sort.setAttribute('aria-label','노트 정렬');
 for(const [value,label] of [['updated','최근 수정순'],['created','최근 작성순'],['title','제목순']])sort.add(new Option(label,value));
 chips.setAttribute('role','group');chips.setAttribute('aria-label','노트 폴더');
 listStatus.setAttribute('role','status');folderBar.hidden=true;
 top.append(add,search,sort);listView.append(top,chips,folderBar,listStatus,list,pager);
 let page=1,searchTimer=null;
 const folderName=id=>folders.find(f=>f.id===id)?.name||'';
 async function refresh(){
  if(!valid())return;
  const id=++request;
  try{
   const query=search.value.trim(),data=await call(undefined,query?'?q='+encodeURIComponent(query):'');
   if(id!==request||!valid())return;
   items=data.items||[];folders=data.folders||[];aiReady=data.ai_enabled===true;
   if(!['all','favorite'].includes(filter)&&!folderName(filter))filter='all';
   setStudioNotice(listStatus);paintList();paintNoteMeta();
  }catch(err){if(id===request&&valid())setStudioNotice(listStatus,err.message,'error')}
 }
 search.oninput=()=>{clearTimeout(searchTimer);page=1;searchTimer=setTimeout(()=>void refresh(),250)};
 sort.onchange=()=>{page=1;paintList()};
 function chip(id,label){
  const control=button(label,'secondary',()=>{filter=id;page=1;folderBar.hidden=true;paintList()});
  control.setAttribute('aria-pressed',String(filter===id));return control;
 }
 function paintList(){
  chips.replaceChildren(chip('all','전체'),chip('favorite','★ 즐겨찾기'),...folders.map(f=>chip(f.id,f.name)));
  const create=button('+ 폴더','secondary',()=>editFolder());create.setAttribute('aria-label','새 폴더');chips.append(create);
  if(folderName(filter)&&folderBar.hidden)paintFolderBar();
  const rows=items.filter(n=>filter==='all'||(filter==='favorite'?n.favorite:n.folder===filter));
  const name=n=>n.title||firstLine(n.preview)||'사진 노트';
  if(sort.value==='title')rows.sort((a,b)=>name(a).localeCompare(name(b),'ko'));
  else rows.sort((a,b)=>String(b[sort.value]).localeCompare(String(a[sort.value])));
  list.replaceChildren();pager.replaceChildren();
  if(!rows.length){
   list.append(make('p','tiny',search.value.trim()?'검색 결과가 없어요.':filter==='all'?'첫 노트를 작성해 보세요.':filter==='favorite'?'별표한 노트가 없어요.':'이 폴더에 노트가 없어요.'));
   return;
  }
  const batch=studioListPage(rows,page,10);page=batch.page;
  for(const n of batch.items){
   const row=make('div','student-note-row'),open=button('','student-note-open',()=>void openNote(n.id));
   const preview=n.title?n.preview:n.preview.trim().split('\n').slice(1).join(' ');
   open.append(make('strong','',name(n)));
   if(preview.trim())open.append(make('span','student-note-preview',preview.replace(/\s+/g,' ').trim()));
   open.append(make('span','student-note-meta',[folderName(n.folder),dayLabel(n.updated),n.files?'파일 '+n.files:'',n.visibility==='teacher'?'스튜디오와 공유 중':''].filter(Boolean).join(' · ')));
   const star=button('','student-note-star',async()=>{
    star.disabled=true;
    try{const {item}=await call({action:'organize',id:n.id,favorite:!n.favorite});if(valid()){n.favorite=item.favorite;paintList()}}
    catch(err){star.disabled=false;setStudioNotice(listStatus,err.message,'error')}
   });
   paintStar(star,n.favorite);row.append(open,star);list.append(row);
  }
  studioPager(pager,batch,n=>{page=n;paintList()});
 }
 function paintStar(control,on){
  control.textContent=on?'★':'☆';control.setAttribute('aria-pressed',String(!!on));
  const label=on?'즐겨찾기 해제':'즐겨찾기';control.setAttribute('aria-label',label);control.title=label;
 }
 function paintFolderBar(){
  const id=filter;folderBar.hidden=false;
  folderBar.replaceChildren(button('이름 변경','secondary',()=>editFolder(id)),button('폴더 삭제','secondary',async()=>{
   if(!confirm('‘'+folderName(id)+'’ 폴더를 삭제할까요? 안에 있는 노트는 전체에 남아요.'))return;
   try{await call({action:'folder_delete',folder:id});if(!valid())return;filter='all';folderBar.hidden=true;if(note?.folder===id)note.folder='';await refresh()}
   catch(err){setStudioNotice(listStatus,err.message,'error')}
  }));
 }
 // Name a folder in place, without a dialog.
 function editFolder(id=''){
  const field=make('input'),save=submitButton('저장'),box=make('form','student-note-folder-form');
  field.maxLength=40;field.required=true;field.value=folderName(id);field.placeholder='폴더 이름';field.setAttribute('aria-label','폴더 이름');
  box.append(field,save,button('취소','secondary',()=>{folderBar.hidden=true;paintList()}));
  box.onsubmit=async event=>{
   event.preventDefault();save.disabled=true;
   try{
    const data=await call({action:'folder_save',name:field.value,...(id?{folder:id}:{})});
    if(!valid())return;
    folders=data.folders;filter=data.folder;folderBar.hidden=true;setStudioNotice(listStatus);paintList();paintNoteMeta();
   }catch(err){save.disabled=false;setStudioNotice(listStatus,err.message,'error')}
  };
  folderBar.hidden=false;folderBar.replaceChildren(box);field.focus();
 }

 /* ---------- Editor ---------- */
 installRich('studentNoteForm','text');
 const ed=form.querySelector('.rich-editor'),bar=form.querySelector('.rich-tools-format'),titleField=form.elements.title;
 ed.removeAttribute('lang');ed.setAttribute('aria-label','노트 본문');ed.dataset.placeholder='자유롭게 적어 보세요';
 const head=make('div','student-note-head'),status=make('span','student-note-status');status.setAttribute('role','status');
 const back=button('‹ 목록','secondary',()=>void closeNote());back.setAttribute('aria-label','노트 목록');
 const folderSelect=make('select'),shareSelect=make('select'),star=button('','student-note-star',()=>void organize({favorite:!note?.favorite}));
 folderSelect.setAttribute('aria-label','폴더');shareSelect.setAttribute('aria-label','노트 공개 범위');
 for(const [value,label] of visibilities)shareSelect.add(new Option(label,value));
 const pdf=button('PDF 저장','secondary',()=>printNote());pdf.setAttribute('aria-label','PDF 저장');pdf.title='PDF 저장 · 인쇄';
 const remove=button('노트 삭제','secondary',()=>void deleteNote());remove.setAttribute('aria-label','노트 삭제');
 const resolve=button('내 내용을 새 노트로 저장','secondary',()=>void forkNote());resolve.hidden=true;
 const retry=button('다시 저장','secondary',()=>void flush());retry.hidden=true;
 // Less frequent actions share one menu, away from the writing controls.
 const more=make('details','student-note-more'),moreButton=studioMoreControl(make('summary'),'노트 메뉴'),moreMenu=make('div','student-note-menu');
 moreButton.setAttribute('role','button');moreMenu.append(pdf,remove);more.append(moreButton,moreMenu);
 const closeMore=bindStudioDropdown(more,moreMenu);
 for(const control of [pdf,remove])control.addEventListener('click',()=>closeMore());
 head.append(back,status,retry,resolve,star,more);
 const settings=make('div','student-note-settings');settings.append(folderSelect,shareSelect);
 // One settings row holds the folder, sharing and full screen; the tools below stay open.
 const heading=form.querySelector('.rich-writing-heading'),fold=form.querySelector('.study-edit-disclosure');
 settings.append(form.querySelector('[data-rich-writing-focus]'));heading?.remove();
 if(fold)fold.replaceWith(form.querySelector('.rich-toolbar'));
 const sizes=form.querySelector('[aria-label="글씨 크기"]');
 form.before(head);titleField.closest('label').after(settings);
 const actions=make('div','student-note-actions'),playerHost=make('div','student-note-player'),panel=make('section','student-note-panel'),files=make('div','student-note-files');
 panel.hidden=true;panel.setAttribute('aria-live','polite');
 const fileInput=make('input');fileInput.type='file';fileInput.accept=fileTypes;fileInput.hidden=true;fileInput.setAttribute('aria-label','문서 선택');
 const attach=button('문서 첨부','secondary',()=>fileInput.click());attach.dataset.actionIcon='upload';
 const bring=button('자료 가져오기','secondary',()=>panel.dataset.kind==='import'&&!panel.hidden?closePanel():openImport());bring.dataset.actionIcon='folder';
 const polish=button('AI 다듬기','secondary',()=>void askCorrection());
 const polishSelection=bindStudySelection(polish,()=>[ed]);
 actions.append(playerHost,bring,attach,fileInput,polish);form.append(actions,panel,files);
 form.onsubmit=event=>event.preventDefault();
 titleField.onkeydown=event=>{if(event.key==='Enter'&&!event.isComposing){event.preventDefault();ed.focus()}};
 const body=()=>ed.innerText.replace(/\u00a0/g,' ').replace(/\r/g,'').trimEnd();
 const richBody=()=>{const html=sanitizedRichHtml(ed.innerHTML,true,false,true);return ed.textContent.trim()||ed.querySelector('img,table,li')?html:''};
 const hasContent=()=>!!(titleField.value.trim()||ed.textContent.trim()||ed.querySelector('img'));
 function hint(){ed.toggleAttribute('data-empty',!ed.textContent.trim()&&!ed.querySelector('img,table,li'))}

 // One queue per open note. A note left behind keeps saving until it is acknowledged.
 function makeQueue(target){
  return StudioAutosave.createQueue({delay:900,drain:true,valid:()=>target.owner===qaIdentity(),
   pending:()=>target.change!==target.saved&&!target.conflict&&!!target.draft,
   async write(){
    const change=target.change,draft=target.draft;
    paintState(target,'저장 중…');
    try{
     const {item}=await call({action:'save',id:target.id,revision:target.revision,folder:target.folder,...draft});
     target.revision=item.revision;target.saved=change;target.updated=item.updated;target.failed=false;
     if(!target.exists){target.exists=true;target.visibility=item.visibility}
     paintState(target,'저장됨');return true;
    }catch(err){
     target.failed=true;target.conflict=err.httpStatus===409&&/다른 화면/.test(err.message);
     paintState(target,err.message,true);return false;
    }
   }});
 }
 function paintState(target,text,error=false){
  if(target!==note)return;
  setStudioNotice(status,text,error?'error':'info');
  retry.hidden=!error||target.conflict;resolve.hidden=!target.conflict;
  more.hidden=star.hidden=!target.exists;shareSelect.disabled=!target.exists;
 }
 function changed(){
  if(!note||note.loading)return;
  hint();players?.stop();
  const draft={title:titleField.value.replace(/[\r\n]+/g,' ').trim(),text:body(),rich:richBody()};
  if(draft.title===note.draft?.title&&draft.text===note.draft.text&&draft.rich===note.draft.rich)return;
  polish.disabled=!draft.text.trim();
  if(draft.text.length>MAX_TEXT){paintState(note,'노트 하나에 50,000자까지 쓸 수 있어요.',true);retry.hidden=true;return}
  if(draft.rich.length>1500000){paintState(note,'사진 용량이 커요. 사진을 줄이거나 새 노트에 나눠 주세요.',true);retry.hidden=true;return}
  note.draft=draft;note.change++;
  if(!hasContent()&&!note.exists){note.saved=note.change;paintState(note,'');return}
  if(!hasContent()){paintState(note,'내용을 입력하면 자동으로 저장돼요.');note.queue.cancel();return}
  note.queue.schedule();
 }
 // Coalesce typing bursts; serializing inline photos on every key would be slow on phones.
 let changeTimer=null;
 const touched=()=>{if(!note||note.loading)return;hint();clearTimeout(changeTimer);changeTimer=setTimeout(changed,250)};
 const collect=()=>{if(changeTimer){clearTimeout(changeTimer);changeTimer=null;changed()}};
 new MutationObserver(touched).observe(ed,{childList:true,subtree:true,characterData:true,attributes:true,attributeFilter:['style','color','face','data-checked','data-note-check']});
 titleField.addEventListener('input',touched);
 const unsaved=()=>!!note&&hasContent()&&note.change!==note.saved;
 async function flush(){collect();return !note||!unsaved()||(await note.queue.settle())}
 async function canLeave(){
  if(await flush())return true;
  return confirm('저장되지 않은 내용이 있어요. 이 노트를 닫을까요?');
 }
 function fill(item){
  note={owner,id:item?.id||newId(),revision:item?.revision||0,exists:!!item,folder:item?item.folder:folderName(filter)?filter:'',
   favorite:!!item?.favorite,visibility:item?.visibility||'private',files:item?.files||[],updated:item?.updated||'',
   change:0,saved:0,draft:null,failed:false,conflict:false,loading:true};
  note.queue=makeQueue(note);
  form.reset();sizes.value='4';titleField.value=item?.title||'';
  ed.replaceChildren();if(item)ed.append(item.rich?richFragment(item.rich,false,true):document.createTextNode(item.text));
  note.draft={title:titleField.value.trim(),text:body(),rich:richBody()};
  closePanel();mountPlayers();paintNoteMeta();paintFiles();hint();
  polish.disabled=!note.draft.text.trim();
  paintState(note,item?'저장됨':'');
  const target=note;setTimeout(()=>{target.loading=false},0);
 }
 async function openNote(id=''){
  if(!valid())return;
  const token=++opening;
  if(note&&!await canLeave())return;
  try{
   const item=id?(await call(undefined,'?id='+encodeURIComponent(id))).item:null;
   if(token!==opening||!valid())return;
   selectPane();
   listView.hidden=true;editorView.hidden=false;showAllTools(false);fill(item);focusLayout(true);
   editorView.scrollIntoView({block:'nearest'});
   if(!item)ed.focus({preventScroll:true});
  }catch(err){if(token===opening&&valid())setStudioNotice(listStatus,err.message,'error')}
 }
 // An open note is a writing page: phones leave out the menus above it.
 function focusLayout(on){$('#myLessons').classList.toggle('student-note-open-page',on)}
 function discard(){
  focusLayout(false);
  exitRichWritingFullscreen(form,false);clearTimeout(changeTimer);changeTimer=null;
  players?.stop();disposeInlineStudy(playerHost);playerHost.replaceChildren();tools?.remove();tools=null;players=null;
  note=null;closePanel();form.reset();ed.replaceChildren();files.replaceChildren();
  editorView.hidden=true;listView.hidden=false;
 }
 async function closeNote(){
  const target=note;
  if(!await canLeave()||target!==note)return;
  target?.queue.cancel();discard();void refresh();
 }
 async function organize(change){
  const target=note;
  if(!target)return;
  if(!await flush()||!target.exists){paintNoteMeta();return}
  try{
   const {item}=await call({action:'organize',id:target.id,...change});
   Object.assign(target,{folder:item.folder,favorite:item.favorite,visibility:item.visibility});
   if(target===note)paintState(target,'visibility' in change?(item.visibility==='teacher'?'스튜디오와 공유했어요.':'나만 볼 수 있어요.'):'저장됨');
  }catch(err){paintState(target,err.message,true);retry.hidden=true}
  if(target===note)paintNoteMeta();
 }
 folderSelect.onchange=()=>{if(!note)return;note.folder=folderSelect.value;if(note.exists)void organize({folder:folderSelect.value})};
 shareSelect.onchange=()=>{
  const visibility=shareSelect.value;
  if(visibility==='teacher'&&!confirm('이 노트의 글, 사진, 첨부 문서를 스튜디오와 공유할까요? 이후 수정한 내용도 함께 보여요.')){paintNoteMeta();return}
  void organize({visibility,...(visibility==='teacher'?{share_consent:true}:{})});
 };
 function paintNoteMeta(){
  if(!note)return;
  folderSelect.replaceChildren(new Option('폴더 없음',''),...folders.map(f=>new Option(f.name,f.id)));
  folderSelect.value=folderName(note.folder)?note.folder:'';shareSelect.value=note.visibility;paintStar(star,note.favorite);
  polish.hidden=!aiReady;
 }
 async function deleteNote(){
  const target=note;
  if(!target?.exists||!confirm('이 노트를 삭제할까요? 첨부 문서도 함께 삭제되고 되돌릴 수 없어요.'))return;
  target.queue.cancel();if(target.queue.flight)await target.queue.flight;
  try{await call({action:'delete',id:target.id});if(target===note){discard();void refresh()}}
  catch(err){paintState(target,err.message,true)}
 }
 // Another tab changed this note. Keep both versions instead of overwriting either.
 function forkNote(){
  if(!note)return;
  Object.assign(note,{id:newId(),revision:0,exists:false,conflict:false,failed:false,files:[],visibility:'private',favorite:false});
  note.change++;note.queue=makeQueue(note);paintNoteMeta();paintFiles();void note.queue.flush();
 }

 /* Lists, checklists and tables */
 const toolbar=form.querySelector('.rich-tools'),compact=matchMedia('(max-width:600px),(max-height:520px) and (max-width:960px)');
 // Phones show the everyday tools in one row above the keyboard. Aa opens the rest.
 const allTools=button('Aa','secondary student-note-more-tools',()=>showAllTools(!toolbar.hasAttribute('data-all-tools')));
 allTools.onmousedown=event=>event.preventDefault();allTools.title='글자와 목록 도구';allTools.setAttribute('aria-label','글자와 목록 도구');
 function showAllTools(on){toolbar.toggleAttribute('data-all-tools',on);allTools.setAttribute('aria-expanded',String(on))}
 showAllTools(false);bar.append(allTools);toolbar.parentElement.classList.add('student-note-writing');
 function placeToolbar(){
  toolbar.classList.toggle('lesson-note-actions',compact.matches);
  const viewport=window.visualViewport,covered=viewport&&compact.matches&&viewport.scale<1.05?Math.max(0,innerHeight-viewport.height-viewport.offsetTop):0;
  form.style.setProperty('--note-keyboard',Math.round(covered)+'px');
 }
 compact.addEventListener('change',placeToolbar);
 for(const event of ['resize','scroll'])window.visualViewport?.addEventListener(event,placeToolbar);
 placeToolbar();
 const inEditor=()=>{const sel=getSelection();return !!sel?.rangeCount&&ed.contains(sel.getRangeAt(0).commonAncestorContainer)};
 function focusEditor(){
  if(inEditor()){ed.focus({preventScroll:true});return}
  ed.focus({preventScroll:true});const range=document.createRange();range.selectNodeContents(ed);range.collapse(false);
  const sel=getSelection();sel.removeAllRanges();sel.addRange(range);
 }
 const closest=selector=>{const node=getSelection()?.anchorNode,el=node?.nodeType===1?node:node?.parentElement,found=el?.closest(selector);return found&&ed.contains(found)?found:null};
 function editTool(label,aria,fn,kind=''){
  const control=button(label,'secondary',()=>{focusEditor();fn();touched()});
  control.title=aria;control.setAttribute('aria-label',aria);control.onmousedown=event=>event.preventDefault();
  if(kind)icon(control,kind,aria);return control;
 }
 // Chrome moves the caret to the start of the line when it turns into a list.
 function listCommand(command){
  const sel=getSelection(),node=sel.anchorNode,offset=sel.anchorOffset,collapsed=sel.isCollapsed;
  document.execCommand(command);
  if(!collapsed||node?.nodeType!==3)return;
  const item=closest('li'),range=document.createRange();
  if(ed.contains(node)&&offset<=node.length)range.setStart(node,offset);
  else if(item){range.selectNodeContents(item);range.collapse(false)}else return;
  range.collapse(true);const now=getSelection();now.removeAllRanges();now.addRange(range);
 }
 function toggleChecklist(){
  const current=closest('ul');
  if(current?.hasAttribute('data-note-check')){listCommand('insertUnorderedList');return}
  if(!current)listCommand('insertUnorderedList');
  const target=closest('ul');if(!target)return;
  target.dataset.noteCheck='1';for(const item of target.children)if(item.tagName==='LI')item.dataset.checked='false';
 }
 function insertTable(){
  const row='<tr>'+'<td><br></td>'.repeat(3)+'</tr>';
  document.execCommand('insertHTML',false,'<table><tbody>'+row.repeat(3)+'</tbody></table><div><br></div>');
 }
 const tableTools=make('div','student-note-table-tools');tableTools.hidden=true;tableTools.setAttribute('role','group');tableTools.setAttribute('aria-label','표 편집');
 const cellAction=fn=>()=>{const cell=closest('td,th'),table=cell?.closest('table');if(cell&&table)fn(cell,cell.parentElement,table)};
 const blank=()=>{const cell=make('td');cell.append(document.createElement('br'));return cell};
 for(const [label,fn] of [
  ['행 추가',cellAction((cell,row)=>{const next=make('tr');for(let i=0;i<row.cells.length;i++)next.append(blank());row.after(next)})],
  ['열 추가',cellAction((cell,row,table)=>{const at=cell.cellIndex;for(const line of table.rows)(line.cells[at]||line.lastElementChild)?.after(blank())})],
  ['행 삭제',cellAction((cell,row,table)=>{if(table.rows.length>1)row.remove();else table.remove()})],
  ['열 삭제',cellAction((cell,row,table)=>{const at=cell.cellIndex;if(row.cells.length>1)for(const line of table.rows)line.cells[at]?.remove();else table.remove()})],
  ['표 삭제',cellAction((cell,row,table)=>table.remove())]
 ])tableTools.append(editTool(label,label,()=>{fn();paintTableTools()}));
 function paintTableTools(){tableTools.hidden=!note||!inEditor()||!closest('td,th')}
 document.addEventListener('selectionchange',()=>{if(note&&!tableTools.contains(document.activeElement))paintTableTools()});
 bar.append(editTool('•','글머리표',()=>listCommand('insertUnorderedList'),'list'),
  editTool('1.','번호 목록',()=>listCommand('insertOrderedList'),'list-ordered'),
  editTool('☑ 체크','체크리스트',toggleChecklist),editTool('표','표 넣기',insertTable));
 for(const tool of [bar.querySelector('[data-rich-color=hiliteColor]')?.closest('details'),bar.querySelector('[data-study-icon=image]'),bar.querySelector('[aria-label="체크리스트"]')])tool?.classList.add('student-note-key');
 ed.before(tableTools);
 const checkItem=target=>target instanceof Element?target.closest('ul[data-note-check]>li'):null;
 ed.addEventListener('click',event=>{
  const item=checkItem(event.target);
  if(item&&event.clientX<item.getBoundingClientRect().left+2)item.dataset.checked=String(item.dataset.checked!=='true');
 });
 ed.addEventListener('keydown',event=>{
  if(event.key==='Enter'&&(event.ctrlKey||event.metaKey)){
   const item=closest('ul[data-note-check]>li');if(item){event.preventDefault();item.dataset.checked=String(item.dataset.checked!=='true')}
  }
  if(event.key!=='Tab'||event.ctrlKey||event.altKey)return;
  const cell=closest('td,th');if(!cell)return;
  const cells=[...cell.closest('table').querySelectorAll('td,th')],next=cells[cells.indexOf(cell)+(event.shiftKey?-1:1)];
  if(next){event.preventDefault();const range=document.createRange();range.selectNodeContents(next);const sel=getSelection();sel.removeAllRanges();sel.addRange(range)}
 });
 // Chrome copies the checked state to the line made by Enter.
 ed.addEventListener('input',event=>{
  if(event.inputType==='insertParagraph'){const item=closest('ul[data-note-check]>li');if(item&&!item.textContent.trim())item.dataset.checked='false'}
 });

 /* Reader, Shadowing and the selection toolbar */
 function mountPlayers(){
  players?.stop();disposeInlineStudy(playerHost);tools?.remove();
  const target=note;players=passagePracticeGroup();
  const isCurrent=()=>note===target&&valid();
  const options={group:players,isCurrent,text:()=>body(),prepare:closePanel};
  const listen=passagePractice('내 노트',[ed],{...options,shadowing:false}),shadow=passagePractice('내 노트',[ed],options);
  listen.querySelector('button').replaceChildren(make('span','','듣기'));listen.classList.add('student-note-listen');
  shadow.querySelector('button').setAttribute('aria-label','쉐도잉');
  playerHost.replaceChildren(listen,shadow);
  tools=notebookSelectionTools([ed],()=>notebookOrigin('my_note',note?.exists?note.id:''));
  if(aiReady){
   const meaning=button('뜻 보기','secondary student-note-meaning',()=>{const text=selected();if(text)void askMeaning(text)});
   const selected=bindStudySelection(meaning,()=>[ed]);
   meaning.addEventListener('pointerdown',event=>{if(event.pointerType==='mouse')event.preventDefault()});tools.prepend(meaning);
  }
  form.append(tools);
 }

 /* One inline panel for AI answers and imports; nothing opens as a popup. */
 function closePanel(){panel.hidden=true;panel.dataset.kind='';panel.replaceChildren();bring.setAttribute('aria-expanded','false')}
 function openPanel(kind,title){
  panel.dataset.kind=kind;panel.hidden=false;bring.setAttribute('aria-expanded',String(kind==='import'));
  const heading=make('div','student-note-panel-heading'),close=button('닫기','secondary',closePanel);
  const message=make('p','message');message.setAttribute('role','status');
  heading.append(make('h3','',title),close);panel.replaceChildren(heading,message);panel.scrollIntoView({block:'nearest'});
  const target=note,active=()=>note===target&&valid()&&panel.contains(message);
  return {message,active};
 }
 const consent=()=>StudioStudyNotices.request('noteAI',{owner,current:valid});
 function sentenceAround(text){
  const all=body(),at=all.indexOf(text);if(at<0)return '';
  const start=Math.max(...['.','!','?','\n'].map(mark=>all.lastIndexOf(mark,at-1)))+1;
  const ends=['.','!','?','\n'].map(mark=>all.indexOf(mark,at+text.length)).filter(i=>i>=0);
  return all.slice(start,ends.length?Math.min(...ends)+1:undefined).trim().slice(0,600);
 }
 async function askMeaning(text){
  hideNotebookSelectionTools(tools);
  if(text.length>120){paintState(note,'120자 이하로 선택해 주세요.',true);retry.hidden=true;return}
  const sentence=sentenceAround(text);
  if(!await consent())return;
  const {message,active}=openPanel('meaning',text);setStudioNotice(message,'뜻을 찾는 중…');
  try{
   const data=await call({kind:'meaning',text,sentence,consent:true},'/ai');
   if(!active())return;
   setStudioNotice(message);
   const lines=make('div','student-note-answer');
   lines.append(make('strong','',data.meaning),make('span','tiny',data.part_of_speech),make('p','',data.explanation));
   if(data.example)lines.append(make('p','',data.example),make('p','tiny',data.example_ko));
   const save=notebookLabel(button('단어장에 추가','primary',async()=>{
    save.disabled=true;
    try{
     const result=await api('studio/action',{action:'vocab_add',account:student.id,expression:text,
      meaning:[data.meaning,data.example].filter(Boolean).join('\n').slice(0,1000),...notebookOrigin('my_note',note?.exists?note.id:'')});
     if(active())setStudioNotice(message,result.already_saved?'이미 단어장에 있어요.':'단어장에 저장했어요.','success');
    }catch(err){save.disabled=false;if(active())setStudioNotice(message,err.message,'error')}
   }),'vocab');
   const row=make('div','student-note-panel-actions');row.append(save,...notebookDictionaryButtons(()=>text));panel.append(lines,row);
  }catch(err){if(active()){setStudioNotice(message,err.message,'error');panel.append(...notebookDictionaryButtons(()=>text))}}
 }
 async function askCorrection(){
  const picked=polishSelection(),text=picked||body().trim(),range=picked&&inEditor()?getSelection().getRangeAt(0).cloneRange():null;
  if(!text)return;
  if(text.length>2000){paintState(note,'다듬을 부분을 2,000자 이하로 선택해 주세요.',true);retry.hidden=true;return}
  if(!await consent())return;
  const {message,active}=openPanel('correct','AI 다듬기');setStudioNotice(message,'다듬는 중…');
  try{
   const data=await call({kind:'correct',text,consent:true},'/ai');
   if(!active())return;
   setStudioNotice(message);
   const answer=make('div','student-note-answer');answer.append(make('p','student-note-corrected',data.corrected),studioFeedbackNote(data.feedback,'journal-issue-explanation',{learning:true}));
   const row=make('div','student-note-panel-actions');
   if(range)row.append(button('선택한 글 바꾸기','primary',()=>{
    if(!ed.contains(range.commonAncestorContainer)||range.toString().trim()!==text.trim()){setStudioNotice(message,'원문이 바뀌었어요. 다시 선택해 주세요.','error');return}
    ed.focus({preventScroll:true});const sel=getSelection();sel.removeAllRanges();sel.addRange(range);
    document.execCommand('insertText',false,data.corrected);closePanel();
   }));
   row.append(button('아래에 넣기','secondary',()=>{insertBlocks('다듬은 글',data.corrected);closePanel()}));panel.append(answer,row);
  }catch(err){if(active())setStudioNotice(message,err.message,'error')}
 }

 /* Bring lesson notes, materials, exam answers and journals into this note */
 function insertBlocks(heading,text,rich=''){
  const block=make('div');block.append(make('h3','',heading));
  if(rich)block.append(richFragment(rich));
  else for(const line of String(text||'').split('\n')){const row=make('div','',line);if(!line)row.append(document.createElement('br'));block.append(row)}
  const tail=make('div');tail.append(document.createElement('br'));block.append(tail);
  ed.focus({preventScroll:true});const range=document.createRange();range.selectNodeContents(ed);range.collapse(false);
  const sel=getSelection();sel.removeAllRanges();sel.addRange(range);
  document.execCommand('insertHTML',false,sanitizedRichHtml(block.innerHTML,true,false,true));touched();
 }
 function openImport(){
  const {message,active}=openPanel('import','자료 가져오기'),kinds=make('div','student-note-kinds'),find=make('input'),results=make('div','student-note-sources');
  kinds.setAttribute('role','group');kinds.setAttribute('aria-label','자료 종류');
  find.type='search';find.maxLength=100;find.placeholder='날짜, 제목, 내용 검색';find.setAttribute('aria-label','가져올 자료 검색');
  let kind='note',turn=0,timer=null;
  for(const [id,label] of sourceKinds){const control=button(label,'secondary',()=>{kind=id;void load()});control.dataset.kind=id;kinds.append(control)}
  async function load(){
   const id=++turn;for(const control of kinds.children)control.setAttribute('aria-pressed',String(control.dataset.kind===kind));
   setStudioNotice(message,'불러오는 중…');
   try{
    const data=await call(undefined,'/sources?'+new URLSearchParams({kind,q:find.value.trim()}));
    if(id!==turn||!active())return;
    setStudioNotice(message,data.items?.length?'':'가져올 자료가 없어요.');results.replaceChildren();
    for(const item of data.items||[]){
     const row=make('div','student-note-source'),copy=make('div');
     copy.append(make('strong','',item.title),make('span','tiny',[item.day,item.file].filter(Boolean).join(' · ')));if(item.preview)copy.append(make('span','student-note-preview',item.preview));
     const take=button('가져오기','secondary',()=>void bringIn(item,take));row.append(copy,take);results.append(row);
    }
   }catch(err){if(id===turn&&active())setStudioNotice(message,err.message,'error')}
  }
  async function bringIn(item,control){
   control.disabled=true;
   try{
    const source=(await call(undefined,'/sources?'+new URLSearchParams({kind,id:item.id}))).item;
    if(!active())return;
    insertBlocks([source.title,source.day].filter(Boolean).join(' · '),source.text,source.rich);
    if(source.file){
     if(!await flush())throw Error('본문을 저장한 뒤 문서를 첨부할 수 있어요.');
     const data=await call({action:'file_add',id:note.id,material:item.id});if(!active())return;note.files=data.files;paintFiles();
    }
    setStudioNotice(message,'‘'+source.title+'’을(를) 노트에 넣었어요.','success');control.textContent='가져옴';
   }catch(err){control.disabled=false;if(active())setStudioNotice(message,err.message,'error')}
  }
  find.oninput=()=>{clearTimeout(timer);timer=setTimeout(()=>void load(),250)};
  panel.append(kinds,find,results);void load();
 }

 /* Attached documents */
 const fileUrl=file=>'/api/student/notes/file?id='+encodeURIComponent(file.id);
 fileInput.onchange=async()=>{
  const [picked]=StudioPhoto.takeFiles(fileInput),target=note;if(!picked||!target)return;
  try{
   if(!fileTypes.split(',').some(type=>picked.name.toLowerCase().endsWith(type)))throw Error('PDF, Word, 한글, PPT, Excel, TXT, 사진 파일을 첨부할 수 있어요.');
   if(picked.size>STUDIO_UPLOAD_MAX)throw Error('파일은 3MB 이하로 첨부해 주세요.');
   if(target.files.length>=MAX_FILES)throw Error('노트 하나에 파일을 '+MAX_FILES+'개까지 첨부할 수 있어요.');
   // A document alone is enough to start a note; its name becomes the title.
   if(!hasContent()){titleField.value=picked.name.replace(/\.[^.]+$/,'').slice(0,200);touched()}
   if(!await flush()||target!==note)return;
   paintState(target,'첨부 중…');
   const data=await call({action:'file_add',id:target.id,name:picked.name.slice(-120),data:await socialB64(picked)});
   target.files=data.files;if(target===note){paintFiles();paintState(target,'저장됨')}
  }catch(err){paintState(target,err.message,true);retry.hidden=true}
 };
 function paintFiles(){
  files.replaceChildren();
  for(const file of note?.files||[]){
   const row=make('div','student-note-file'),name=make('span','',file.name+' · '+(file.size<1048576?Math.max(1,Math.round(file.size/1024))+'KB':(file.size/1048576).toFixed(1)+'MB'));
   row.append(name);
   if(isReaderAttachment(file)){
    const open=button('Reader','secondary',async()=>{
     open.disabled=true;
     try{
      const response=await fetch(fileUrl(file),{credentials:'same-origin',cache:'no-store'});if(!response.ok)throw Error('문서를 열지 못했어요.');
      const blob=await response.blob();if(!valid()||!open.isConnected||!await flush())return;
      await openLearningFile(new File([blob],file.name),open);
     }catch(err){if(note)paintState(note,err.message,true);retry.hidden=true}finally{open.disabled=false}
    });
    open.setAttribute('aria-label',file.name+' · Reader에서 열기');row.append(open);
   }
   const save=make('a','secondary','다운로드');save.href=fileUrl(file);save.download=file.name;save.setAttribute('aria-label',file.name+' 다운로드');
   const drop=button('삭제','secondary',async()=>{
    const target=note;if(!confirm('‘'+file.name+'’ 파일을 삭제할까요?'))return;drop.disabled=true;
    try{const data=await call({action:'file_delete',id:target.id,file:file.id});target.files=data.files;if(target===note)paintFiles()}
    catch(err){drop.disabled=false;paintState(target,err.message,true);retry.hidden=true}
   });
   drop.setAttribute('aria-label',file.name+' 삭제');row.append(save,drop);files.append(row);
  }
 }

 // The browser's print sheet saves a PDF on phones and computers alike.
 function printNote(){
  if(!note)return;
  collect();players?.stop();
  const host=$('#printReceipt'),previous=document.title,content=make('div','rich-render');
  content.append(richFragment(richBody(),false,true));
  host.className='student-note-print';host.replaceChildren(make('h1','',editorTitle()),make('p','student-note-print-meta',[folderName(note.folder),dayLabel(note.updated),'Blissful English Studio'].filter(Boolean).join(' · ')),content);
  const clean=()=>{document.body.classList.remove('printing-receipt');host.replaceChildren();host.className='';document.title=previous};
  document.title=editorTitle();document.body.classList.add('printing-receipt');
  try{window.print()}finally{clean()}
 }

 /* Lifecycle */
 function selectPane(){if(pane!=='notes')selectNotebookPane('notes')}
 function reset(){request++;opening++;items=[];folders=[];filter='all';pane='';search.value='';clearTimeout(searchTimer);if(note){note.queue.cancel();discard()}list.replaceChildren();chips.replaceChildren();folderBar.hidden=true}
 function sync(){
  const allowed=available();
  if(owner&&owner!==qaIdentity()){reset();owner=''}
  paneButton.hidden=!allowed;
  // Fall back only while notes are unavailable; do not remember it as a choice.
  if(!allowed&&!root.hidden){selectNotebookPane('vocab');pane=''}
  if(allowed)owner=qaIdentity();
 }
 // Notes open first in My Notebook unless another notebook was already chosen.
 function enter(){sync();if(!available())return;if(!pane)selectNotebookPane('notes');else if(pane==='notes'){focusLayout(!!note);if(!note)void refresh()}}
 // A list that finishes loading later must not undo a notebook the student already opened.
 function home(){sync();return available()?pane||'notes':'vocab'}
 function paneChanged(next){pane=next;focusLayout(next==='notes'&&!!note);if(next==='notes'){sync();if(valid()&&!note)void refresh()}else{players?.stop();void flush()}}
 // Leaving the page or switching apps: send the last words at once.
 function leavePage(){
  if(!note||note.owner!==qaIdentity())return;
  collect();if(unsaved())void note.queue.flush().catch(()=>{});
 }
 document.addEventListener('visibilitychange',()=>{if(document.hidden)leavePage()});
 window.addEventListener('pagehide',leavePage);
 window.addEventListener('online',()=>{if(note?.failed)void flush()});
 window.addEventListener('beforeunload',event=>{leavePage();if(unsaved()){event.preventDefault();event.returnValue=''}});
 window.studioNotes=Object.freeze({sync,enter,paneChanged,home,leave:()=>{focusLayout(false);players?.stop();void flush()},
  open(id){if(currentStudioView!=='myLessons')view('myLessons',false,{learningTab:'vocab'});else activateMyLessonTab('vocab');sync();void openNote(id)}});
 sync();
 // The study bundle can finish loading after My Notebook is already on screen.
 if(currentStudioView==='myLessons'&&!$('#notesPanel').classList.contains('hidden'))enter();
})();

// Teacher's student page: only notes the student shares now. Loaded when opened.
function studioSharedNotes(ident){
 const box=make('details','card student-shared-notes'),host=make('div'),status=make('p','tiny');
 const identity=qaIdentity(),current=()=>box.isConnected&&identity===qaIdentity();
 const get=query=>studioJsonRequest('admin/student-notes?'+new URLSearchParams({owner:ident,...query}),undefined,undefined,{noStore:true});
 box.append(make('summary','','학생이 공유한 노트'),status,host);status.setAttribute('role','status');
 async function show(item,row){
  if(row.querySelector('.student-shared-note')){row.querySelector('.student-shared-note').remove();return}
  try{
   const note=(await get({id:item.id})).item;if(!current())return;
   const body=make('div','student-shared-note rich-render');body.append(note.rich?richFragment(note.rich,false,true):document.createTextNode(note.text));
   for(const file of note.files||[]){const link=make('a','secondary',file.name);link.href='/api/admin/student-notes?'+new URLSearchParams({owner:ident,file:file.id});link.download=file.name;body.append(link)}
   row.append(body);
  }catch(err){if(current())status.textContent=err.message}
 }
 box.addEventListener('toggle',async()=>{
  if(!box.open)return;
  status.textContent='불러오는 중…';host.replaceChildren();
  try{
   const {items=[]}=await get({});if(!current())return;
   status.textContent=items.length?'':'공유한 노트가 없어요.';
   for(const item of items){
    const row=make('div','student-shared-row'),open=button('','secondary student-note-open',()=>void show(item,row));
    open.append(make('strong','',item.title||item.preview.trim().split('\n')[0]||'사진 노트'),make('span','student-note-meta',[item.folder,item.updated.slice(0,10)].filter(Boolean).join(' · ')));
    row.append(open);host.append(row);
   }
  }catch(err){if(current())status.textContent=err.message}
 });
 return box;
}
