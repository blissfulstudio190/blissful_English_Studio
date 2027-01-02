// Saving an excerpt is always explicit and owner-scoped.
const notebookSourceLabels={reader:'Reader',journal:studioJournalLabels.diary,material:'수업 자료',lesson_note:'수업 일지',community:'게시판',toofish:'Toofish',speaking:'모의고사',my_note:'내 노트',manual:'개인 메모'};
function notebookSourceKind(r){return r.source_kind||(r.kind==='scrap'?(r.post_id?'community':'manual'):r.material_id?'material':'manual')}
function notebookOrigin(kind,id='',page=null){return {source_kind:kind,...(id?{source_id:id}:{}),...(Number.isInteger(page)&&page>0?{source_page:page}:{})}}
function notebookSourceLabel(r){
 if(r.source_kind!=='speaking')return notebookSourceLabels[notebookSourceKind(r)]||'개인 메모';
 const exam=r.source_exam==='opic'?'OPIc':'TOEIC Speaking';
 return exam+' · '+(r.source_mode==='practice'?'연습':'실전')+' · '+r.source_question+'번';
}
function notebookItemOrigin(r){
 const kind=notebookSourceKind(r);
 const origin=notebookOrigin(kind,r.source_id||r.material_id,r.source_page);
 if(kind==='speaking')Object.assign(origin,{source_exam:r.source_exam,source_mode:r.source_mode,source_question:r.source_question});
 return origin;
}
function notebookOriginLine(r){
 const kind=notebookSourceKind(r),id=r.source_id||r.material_id;
 const row=make('div','notebook-source-line');
 row.append(make('span','tiny',notebookSourceLabel(r)));
 if(r.source_page)row.append(make('span','tiny','Page '+r.source_page));
 if(id&&['reader','journal','material','lesson_note','speaking','my_note'].includes(kind)&&canUseVocabulary()){
  const owner=qaIdentity(),open=button('원문','secondary notebook-origin-link',async()=>{
   if(owner!==qaIdentity()||!canUseVocabulary())return;
   if(kind==='speaking')return window.openSpeakingNotebookSource(r);
   if(kind==='my_note')return window.studioNotes?.open(id);
   if(learningDialog.open&&learningDialog.contains(open))learningDialog.close();
   if(kind==='reader'){view('teacherReaderPage');if(owner===qaIdentity())await window.teacherReader?.openSaved(id,r.source_page)}
   else if(kind==='journal')view('studentJournalPage',false,{journalPane:'entry:'+id});
   else if(kind==='material')await openMaterials('',id,r.source_page);
   else await showLessonNote('', '',{noteId:id,targetPage:r.source_page});
  });open.setAttribute('aria-label','원문 보기');
  const separator=make('span','notebook-origin-separator','·');separator.setAttribute('aria-hidden','true');row.append(separator,open);
 }
 return row;
}
function notebookPrompt(origin){
 const details=make('details','notebook-prompt');
 details.append(make('summary','',notebookSourceLabel(origin)),make('p','',origin.source_prompt));
 details.open=origin.source_prompt.length<=180;
 return details;
}
function notebookDialogField(form,label,name,limit,value,rows=0){
 const wrapper=make('label','',label),field=make(rows?'textarea':'input');
 field.name=name;field.maxLength=limit;field.value=String(value||'').trim();
 if(rows)field.rows=rows;
 wrapper.append(field);form.append(wrapper);
 return field;
}
function saveLocalExcerpt(kind,x){
 const rows=extraRows(),items=rows.filter(r=>r.kind===kind&&r.owner===student.id);
 const duplicate=items.some(r=>kind==='vocab'
  ?r.expression?.trim().toLowerCase()===x.expression.toLowerCase()&&(!x.meaning||r.meaning===x.meaning)
  :r.source_type==='excerpt'&&r.text===x.text&&r.source_kind===x.source_kind&&r.source_id===x.source_id&&r.source_page===x.source_page);
 if(duplicate)return {already_saved:true};
 if(items.length>=300)throw Error('최대 300개까지 저장할 수 있습니다.');
 extraPut(rows,kind,student.id,x);
}
function notebookSavedNotice(kind,duplicate=false){
 const place={vocab:'단어장',mistake:'오답노트',scrap:'스크랩'}[kind];
 savedNotice(duplicate?'이미 '+place+'에 있습니다':place+'에 추가되었습니다');
}
function openNotebookSaveDialog(kind,text,onSaved,origin={},options={}){
 const owner=qaIdentity(),vocab=kind==='vocab',mistake=kind==='mistake',speaking=origin.source_kind==='speaking';
 const limit=mistake?12000:vocab?200:4000;
 if(!canUseVocabulary()||!studioLearningInteractive())return;
 if(String(text||'').length>limit)return centerNotice(limit+'자 이하의 문구를 선택해 주세요.');
 const d=make('dialog','lesson-create-note notebook-save-dialog'),form=make('form'),status=make('p','message');
 const title=mistake?(options.id?(options.after?'오답노트 수정':'다듬기'):'오답노트에 추가'):vocab?'단어장에 추가':'스크랩에 추가';
 const heading=make('h2','',title);
 notebookLabel(heading,kind);
 d.setAttribute('aria-label',title);form.append(heading);
 if(speaking)form.append(mistake&&origin.source_prompt?notebookPrompt(origin):make('p','tiny',notebookSourceLabel(origin)));
 const expr=notebookDialogField(form,mistake?'Before Edit':vocab?'영어 표현':'저장할 문장',mistake?'before':vocab?'expression':'text',limit,text,vocab?0:3);
 expr.required=true;
 if(mistake)expr.placeholder=speaking?'내 답변을 입력해 주세요.':'기억하고 싶은 표현을 입력해 주세요.';
 const after=mistake?notebookDialogField(form,'After Edit (선택)','after',16000,options.after,3):null;
 const meaning=notebookDialogField(form,mistake?'Learning Points (선택)':vocab?'뜻 / 예문 (선택)':'개인 메모 (선택)',
  mistake?'explanation':vocab?'meaning':'memo',1000,options.reason,mistake?2:3);
 const save=submitButton('저장'),cancel=button('취소','secondary',()=>d.close()),actions=make('div','notebook-dialog-actions');
 status.setAttribute('role','status');actions.append(cancel,save);form.append(status,actions);
 const current=()=>owner===qaIdentity()&&canUseVocabulary()&&d.open&&studioLearningInteractive();
 async function store(){
  const value=expr.value.trim(),note=meaning.value.trim(),account=student.id;
  if(!value)throw Error('내용을 입력해 주세요.');
  if(mistake){
   const target=options.id?{action:'update',id:options.id}:{action:'add',...origin};
   const result=await api('learning/mistakes',{...target,account,before:value,after:after.value.trim(),explanation:note});
   return {duplicate:result.saved===0,id:result.id};
  }
  // Vocabulary and excerpts only carry the source coordinates, never a private prompt.
  const coords=origin.source_kind?notebookItemOrigin(origin):{};
  const x=vocab?{expression:value,meaning:note,...coords}:{title:'Saved excerpt',text:value,memo:note,source_type:'excerpt',...coords};
  const result=local?saveLocalExcerpt(kind,x):await api('studio/action',{...x,account,action:vocab?'vocab_add':'scrap_excerpt'});
  return {duplicate:!!result?.already_saved};
 }
 function lock(locked){
  for(const field of [expr,after,meaning])if(field)field.readOnly=locked;
  save.disabled=cancel.disabled=locked;
 }
 d.oncancel=event=>{if(save.disabled)event.preventDefault()};
 form.onsubmit=async event=>{
  event.preventDefault();
  if(!current()||save.disabled)return;
  lock(true);setStudioNotice(status,'저장 중…');
  let result;
  try{result=await store()}
  catch(err){if(current()){lock(false);setStudioNotice(status,err.message,'error')}return}
  if(!current())return;
  const {duplicate,id}=result;
  d.close();onSaved?.(duplicate,id);
  if(options.id)savedNotice('수정했습니다');
  else notebookSavedNotice(kind,duplicate);
 };
 d.append(form);
 if(!openBesideText(d,{anchor:options.anchor}))return;
 const focus=!expr.value?expr:mistake?after:meaning;
 focus.focus({preventScroll:true});
}
function openMistakeSaveDialog(before,onSaved,origin={},options={}){return openNotebookSaveDialog('mistake',before,onSaved,origin,options)}
function openVocabularySaveDialog(expression,onSaved,origin={},options={}){return openNotebookSaveDialog('vocab',expression,onSaved,origin,options)}
function openScrapSaveDialog(text,onSaved,origin={},options={}){return openNotebookSaveDialog('scrap',text,onSaved,origin,options)}
// Floating notebook selection. Keep the controls in the source DOM and promote
// only the active group above clipped reading panes and full-screen dialogs.
let floatingNotebookTools=null,notebookAnchor=null,notebookFrame=0;
function hideNotebookSelectionTools(tools){
 if(!tools)return;
 if(tools===floatingNotebookTools){
  floatingNotebookTools=notebookAnchor=null;
  cancelAnimationFrame(notebookFrame);notebookFrame=0;
 }
 window.studioPractice?.close(tools);
 if(tools.hidePopover&&tools.matches(':popover-open'))tools.hidePopover();
 tools.hidden=true;
 tools.classList.remove('notebook-floating');
 tools.removeAttribute('popover');
}
function placeNotebookSelectionTools(){
 notebookFrame=0;
 const tools=floatingNotebookTools,anchor=notebookAnchor;
 if(!tools)return;
 const node=anchor.commonAncestorContainer||anchor;
 if(!tools.isConnected||node.isConnected===false||!tools.parentElement?.getClientRects().length||
    tools.closest('[hidden],.hidden,dialog:not([open])'))return hideNotebookSelectionTools(tools);
 const box=anchor.getBoundingClientRect?.()||anchor;
 const viewport=window.visualViewport,pad=8;
 const left=(viewport?.offsetLeft||0)+pad,top=(viewport?.offsetTop||0)+pad;
 const right=Math.min(document.documentElement.getBoundingClientRect().right,(viewport?.offsetLeft||0)+(viewport?.width||innerWidth))-pad;
 const bottom=top+(viewport?.height||innerHeight)-2*pad;
 const zoom=tools.currentCSSZoom||1;
 // CSS zoom changes fixed offsets, while client rectangles use viewport coordinates.
 tools.classList.toggle('notebook-narrow',(right-left)/zoom<260);
 tools.style.maxWidth=(right-left)/zoom+'px';
 tools.style.maxHeight=(bottom-top)/zoom+'px';
 const rect=tools.getBoundingClientRect();
 const x=(box.left+box.right-rect.width)/2;
 const below=box.bottom+pad,above=box.top-rect.height-pad;
 // The letters' tools under a short entry stay free: the words are often chosen for them.
 const letters=document.querySelector('.journal-format[open] .diary-rich-toolbar')?.getBoundingClientRect();
 const covers=letters?.height&&above>=top&&below<letters.bottom&&below+rect.height>letters.top;
 const fitsBelow=!covers&&below+rect.height<=bottom;
 const y=fitsBelow||above<top&&bottom-box.bottom>box.top-top?below:above;
 tools.style.left=Math.max(left,Math.min(x,right-rect.width))/zoom+'px';
 tools.style.top=Math.max(top,Math.min(y,bottom-rect.height))/zoom+'px';
}
function showNotebookSelectionTools(tools,anchor,text=''){
 if(!tools?.isConnected||!anchor)return;
 const practice=tools.querySelector(':scope > [data-notebook-action=practice]');
 if(practice)practice.hidden=!window.studioPractice.fits(text);
 if(!tools.querySelector(':scope > button:not([hidden])'))return hideNotebookSelectionTools(tools);
 if(floatingNotebookTools!==tools)hideNotebookSelectionTools(floatingNotebookTools);
 floatingNotebookTools=tools;notebookAnchor=anchor;
 tools.classList.add('notebook-floating');tools.hidden=false;
 if(tools.showPopover&&!tools.matches(':popover-open')){
  tools.popover='manual';tools.showPopover();
 }
 placeNotebookSelectionTools();
}
function updateNotebookPlacement(event){
 if(!floatingNotebookTools||notebookFrame||event.target===floatingNotebookTools)return;
 if(!notebookAnchor.getBoundingClientRect)return hideNotebookSelectionTools(floatingNotebookTools);
 notebookFrame=requestAnimationFrame(placeNotebookSelectionTools);
}
document.addEventListener('scroll',updateNotebookPlacement,true);
window.addEventListener('resize',updateNotebookPlacement);
window.visualViewport?.addEventListener('resize',updateNotebookPlacement);
window.visualViewport?.addEventListener('scroll',updateNotebookPlacement);
document.addEventListener('pointerdown',event=>{
 if(floatingNotebookTools&&!floatingNotebookTools.contains(event.target))hideNotebookSelectionTools(floatingNotebookTools);
},true);
document.addEventListener('keydown',event=>{
 if(event.key==='Escape'&&floatingNotebookTools&&!floatingNotebookTools.hidden){
  event.preventDefault();hideNotebookSelectionTools(floatingNotebookTools);
 }
});
document.addEventListener('close',event=>{
 if(floatingNotebookTools&&event.target.contains?.(floatingNotebookTools))hideNotebookSelectionTools(floatingNotebookTools);
},true);
// Route selection changes only to the passage containing both endpoints.
// Weak keys let removed feed cards and editor fragments be collected.
const notebookSources=new WeakMap();
function updateNotebookSelection(){
 const field=document.activeElement,selection=window.getSelection();
 // An open choice has its own copy of the text. Only a press outside or Escape closes it.
 if(field?.closest('.notebook-selection-tools')||window.studioStudentPreview||floatingNotebookTools?.classList.contains('practice-choosing'))return;
 let tools,anchor,text='';
 if(field?.matches('textarea,input')&&notebookSources.has(field)){
  text=field.value.slice(field.selectionStart,field.selectionEnd).trim();
  if(text){
   tools=notebookSources.get(field);anchor=field;
  }
 }else if(selection?.rangeCount&&!selection.isCollapsed){
  anchor=selection.getRangeAt(0);text=selection.toString().trim();
  for(let node=anchor.commonAncestorContainer;node;node=node.parentNode){
   tools=notebookSources.get(node);
   if(tools)break;
  }
 }
 if(tools?.isConnected&&text)showNotebookSelectionTools(tools,anchor,text);
 else if(floatingNotebookTools?.dataset.passageSelection)hideNotebookSelectionTools(floatingNotebookTools);
}
document.addEventListener('selectionchange',updateNotebookSelection);
document.addEventListener('select',updateNotebookSelection,true);
function renderPostScrap(control,saved,dialog=false){
 notebookAction(control,'scrap',saved?'스크랩 완료':'스크랩',dialog);
 control.disabled=saved;
 control.classList.toggle('notebook-saved',saved);
 return control;
}
function scrapBookmark(save=null,saved=false){
 const owner=qaIdentity();
 const control=button('','secondary notebook-bookmark',save&&(()=>{
  if(control.isConnected&&owner===qaIdentity()&&canUseVocabulary()&&!control.disabled)save(control);
 }));
 return renderPostScrap(control,saved,!save);
}
function notebookSelectionTools(roots,origin,{bookmarkHost,wholePost='',vocabularyOnly=false,title=''}={}){
 const owner=qaIdentity(),tools=make('div','notebook-selection-tools'),status=make('span','tiny');
 tools.hidden=true;status.setAttribute('role','status');tools.dataset.passageSelection='true';
 tools.setAttribute('role','group');tools.setAttribute('aria-label','선택한 문구');
 for(const root of roots)notebookSources.set(root,tools);
 function bind(control,save,limit,{fallback='',allowed=canUseVocabulary,keepOpen=false}={}){
  const selected=bindStudySelection(control,()=>roots);
  control.addEventListener('pointerdown',event=>{if(event.pointerType==='mouse')event.preventDefault()});
  control.addEventListener('click',()=>{
   if(!tools.isConnected||owner!==qaIdentity()||!allowed())return;
   const text=selected()||fallback;
   if(!text||text.length>limit){
    const message='본문에서 '+limit+'자 이하의 문구를 선택해 주세요.';
    if(tools.hidden)centerNotice(message);else setStudioNotice(status,message,'error');
    return;
   }
   setStudioNotice(status);
   const anchor=floatingNotebookTools===tools?notebookAnchor:null;
   if(!keepOpen)hideNotebookSelectionTools(tools);
   save(text,null,typeof origin==='function'?origin():origin,{anchor});
  });
  return control;
 }
 const add=(kind,save,limit,options)=>tools.append(notebookCaption(bind(notebookDialogButton(kind),save,limit,options),kind));
 // The same order and names as the Reader's selection toolbar. A teacher keeps only practice here.
 if(canUseVocabulary()){
  add('vocab',openVocabularySaveDialog,200);
  add('mistake',openMistakeSaveDialog,12000);
  add('dictionary',(text,_,source,{anchor})=>openStudioDictionary(text,{anchor,origin:source}),200);
  if(!vocabularyOnly)add('scrap',openScrapSaveDialog,4000);
 }
 const {permitted,choose}=window.studioPractice;
 if(permitted())add('practice',(text,_,source)=>choose(tools,{text,title:typeof title==='function'?title():title,origin:source},()=>hideNotebookSelectionTools(tools)),6000,{allowed:permitted,keepOpen:true});
 if(bookmarkHost){
  const bookmark=bind(scrapBookmark(),openScrapSaveDialog,4000,{fallback:wholePost});
  const menu=bookmarkHost.querySelector(':scope > .diary-feed-actions');
  bookmarkHost.insertBefore(bookmark,menu);
 }
 tools.append(status);return tools;
}
