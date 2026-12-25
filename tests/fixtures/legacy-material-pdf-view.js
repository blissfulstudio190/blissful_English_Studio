// The site no longer has this viewer, so its styles live here with it.
document.head.append(Object.assign(document.createElement('style'),{textContent:`
.pdf-study-toolbar{display:flex;align-items:center;flex-wrap:wrap;gap:5px;margin:4px 0 8px;padding:5px 0;border-bottom:1px solid #ded1ec}
.pdf-study-toolbar button{padding:5px 9px;min-height:30px}
.pdf-study-page{position:relative;width:100%;margin:0;line-height:0;isolation:isolate}
.pdf-study-page img{display:block;width:100%;height:auto;pointer-events:none;user-select:none}
.pdf-word{position:absolute;color:transparent;white-space:nowrap;overflow:hidden;line-height:1;cursor:text;user-select:text;z-index:1}
.pdf-word.marked{background:#ffe46a88;mix-blend-mode:multiply}
.pdf-word.chosen{background:#b4c6ef88}
.pdf-word::selection{background:#b4c6ef99;color:transparent}
.pdf-study-status{min-height:1em}
.pdf-study-text summary{cursor:pointer;color:#66517e}
.pdf-study-text{border-top:1px solid #ded1ec;margin-top:8px;padding-top:6px}
.pdf-study-toolbar{position:sticky;top:0;z-index:4;background:#fffdf7}
.pdf-study-toolbar{display:flex;flex-wrap:wrap;align-items:center;gap:var(--studio-control-gap)}
.pdf-study-toolbar .study-tool-group{flex:0 1 auto}
.reader-pdf-overlay,.pdf-study-page{container-type:inline-size}
.pdf-study-toolbar .study-pdf-edit-tools[hidden],.pdf-study-toolbar button[hidden],.pdf-study-status:empty,.pdf-study-reading:empty{display:none!important}
.pdf-study-toolbar .study-tool-group>.tiny{white-space:nowrap;font-variant-numeric:tabular-nums}
.pdf-study-toolbar .study-tool-group>button:not([data-study-icon]){padding-inline:6px}
.pdf-study-scroll.pdf-study-continuous-scroll{max-height:70dvh;min-height:min(180px,45dvh);overflow:auto;overscroll-behavior-y:auto}
.pdf-study-continuous:not([hidden]){display:grid;gap:8px;background:#eee;min-width:0}
.pdf-study-continuous-page{margin:0;max-width:100%;width:100%;background:white}
.pdf-study-page-pending{display:grid;place-items:center;min-height:100px;color:var(--studio-ui-muted)}
.pdf-study-continuous-page .pdf-word{pointer-events:none;user-select:none}
@media(max-width:620px){.study-tool-group>button,.study-advanced-tools>summary,.pdf-study-toolbar>button{min-height:var(--studio-ui-control)}}
@media screen{.pdf-study-page.pdf-mark-mode .pdf-word{touch-action:none;cursor:crosshair;user-select:none}}
`}));
// Shared original-document rendering and continuous PDF navigation.
async function renderPdfStudy(r,parent,bytes){
 const identity=qaIdentity(),box=make('div','pdf-study'),bar=make('div','pdf-study-toolbar'),status=make('p','tiny pdf-study-status'),scroll=make('div','pdf-study-scroll'),sheet=make('div','pdf-study-page'),study=make('div','pdf-study-reading'),pageLabel=make('span','tiny');let current=1,data=null,epoch=0,selected=new Set(),noteMode=false,overlayKind='note',busy=false,drag=null,markMode=null,pageWords=[],undo=[],redo=[];const pageCache=new Map();
 const transcript=make('details','pdf-study-text'),recognized=make('div','material-reading-text');
 transcript.hidden=true;transcript.append(make('summary','','인식된 텍스트'),recognized);
 box.append(bar,status,study,scroll,transcript);scroll.append(sheet);parent.append(box);
 let firstView=true,spokenPage=null;
 function resetReading(){
  spokenPage=null;disposeInlineStudy(study);study.replaceChildren();readingState='idle';
  transcript.hidden=true;recognized.textContent='';
 }
 function readPage(node,n){
  if(spokenPage===node)return;
  resetReading();
  if(!node)return;
  spokenPage=node;
  const words=[...node.querySelectorAll('.pdf-word')],text=words.map(w=>w.textContent).join(' ');
  if(!text)return;
  recognized.textContent=text;transcript.hidden=false;
  openReadAloud(r.title+' · '+n+'쪽',text,study,null,{
   wordSource:words,resumeSource:{kind:'material',id:r.id,part:'pdf:'+n},
   onPlaybackState:state=>{
    if(spokenPage!==node)return;
    readingState=state;
    if(state==='idle')queueMicrotask(()=>{if(valid()&&spokenPage===node)continuousViewer.syncReading()});
   }
  });
 }
 const valid=()=>box.isConnected&&identity===qaIdentity();
 const persistent=identity.startsWith('student:')&&!local&&!config.review&&!window.studioStudentPreview&&!!r.attachment?.data;
 const viewFingerprint=persistent?StudioReadingPosition.fingerprint(r.attachment.data):'';
 let visualDraft='',visualRestore=null,readingState='idle';
 const viewportWriter=persistent?StudioAutosave.create({initial:'',snapshot:()=>visualDraft,
  valid:()=>identity===qaIdentity(),write:value=>api('learning/position',JSON.parse(value),undefined,{keepalive:true})}):null;
 function saveViewport(page,offset){
  if(!viewportWriter||!valid())return;
  visualDraft=JSON.stringify({kind:'material',id:r.id,part:'pdf-view:'+page,offset,fingerprint:viewFingerprint});
  viewportWriter.schedule();
 }
 function restoreViewport(){
  if(visualRestore===null)return;
  const fraction=visualRestore/10000;visualRestore=null;
  const pane=studyFollowPane(sheet);
  if(pane!==document.scrollingElement&&pane.scrollHeight>pane.clientHeight){
   pane.scrollIntoView({block:'nearest',inline:'nearest',behavior:'instant'});
   studyScrollInstant(pane,0,sheet.getBoundingClientRect().top+fraction*sheet.getBoundingClientRect().height-studyReadingBounds(pane).top);
  }else{
   const rect=sheet.getBoundingClientRect();
   studyScrollInstant(pane,0,rect.top+fraction*rect.height-studyReadingBounds(pane).top);
  }
 }
 const path=(page=current)=> 'materials/'+encodeURIComponent(r.id)+'/pdf-study?page='+page;
 const prev=button('‹','secondary',()=>navigate(-1)),next=button('›','secondary',()=>navigate(1)),zoomOut=button('−','secondary',()=>zoom(scale-.2)),zoomIn=button('+','secondary',()=>zoom(scale+.2)),zoomFit=button('100%','secondary',()=>zoom(1));let scale=1;
 zoomFit.setAttribute('aria-label','PDF 화면 맞춤');zoomFit.title='화면 맞춤';
 function zoom(value){
  const anchor=captureStudyAnchor(scroll,continuousViewer.active()?continuousViewer.pages():[sheet]);
  scale=pdfZoomPercent(value*100,80,240)/100;
  sheet.style.width=(scale*100)+'%';continuousViewer.setWidth(sheet.style.width);zoomFit.textContent=Math.round(scale*100)+'%';
  zoomOut.disabled=scale<=.8;zoomIn.disabled=scale>=2.4;
  restoreStudyAnchor(scroll,anchor,true);
 }
 const highlight=button('Highlight','secondary',()=>chooseMark(true)),erase=button('표시 지우기','secondary',()=>chooseMark(false)),note=button('Sticky Note','secondary',()=>choosePlacement('note'));
 const lookup=button('사전','secondary',()=>{const q=selectionText();if(q)materialDictionaryPopup(q.slice(0,120));else status.textContent='단어를 먼저 선택하세요.'});
 const retry=button('다시 불러오기','secondary',()=>load());retry.hidden=true;const ocr=button('OCR 스캔','secondary',()=>load(true));const typeText=button('Typewriter','secondary',()=>choosePlacement('type'));const addVocab=button('단어장에 추가','secondary',()=>{const t=selectionText();if(t&&t.length<=200)openVocabularySaveDialog(t,null,notebookOrigin('material',r.id,current));else status.textContent='200자 이하의 표현을 선택해 주세요.'}),addScrap=button('스크랩','secondary',()=>{const t=selectionText();if(t&&t.length<=4000)openScrapSaveDialog(t,null,notebookOrigin('material',r.id,current));else status.textContent='4,000자 이하의 문구를 선택해 주세요.'});const exportPdf=button('PDF 저장','primary',async()=>{if(!valid()||!data||busy)return;exportPdf.disabled=true;try{const result=await learningApi(path()+'&export=1');if(valid()){pdfAnnotationDownload(result);if(result.warnings)status.textContent='일부 하이라이트의 원문 위치를 확인하지 못했습니다.'}}catch(e){if(valid())status.textContent=e.message}finally{exportPdf.disabled=false}});
 const continuousToggle=button('연속 보기','secondary',()=>{status.textContent='';continuousViewer.toggle()});continuousToggle.disabled=true;studyIcon(continuousToggle,'pages','연속 보기');
 const pageGroup=make('div','study-tool-group'),zoomGroup=make('div','study-tool-group'),markGroup=make('div','study-tool-group'),noteGroup=make('div','study-tool-group'),learnGroup=make('div','study-tool-group');
 pageGroup.append(prev,pageLabel,next);zoomGroup.append(zoomOut,zoomFit,zoomIn);markGroup.append(highlight,erase);noteGroup.append(typeText,note);learnGroup.append(lookup,addVocab,addScrap);for(const [el,icon,label] of [[prev,'left','이전 페이지'],[next,'right','다음 페이지'],[lookup,'search'],[addVocab,'vocab'],[ocr,'scan']])studyIcon(el,icon,label);for(const [el,key,label] of [[zoomOut,'zoomOut','축소'],[zoomIn,'zoomIn','확대'],[highlight,'highlight'],[erase,'erase'],[typeText,'typewriter'],[note,'sticky'],[exportPdf,'export']])pdfEditIcon(el,key,label);
 const undoButton=pdfEditIcon(button('실행 취소','secondary',()=>void replay(false)),'undo'),redoButton=pdfEditIcon(button('다시 실행','secondary',()=>void replay(true)),'redo');markGroup.append(undoButton,redoButton);
 const editTools=make('details','study-advanced-tools study-pdf-edit-tools');editTools.open=true;
 const editFields=make('div','study-edit-fields');editFields.append(markGroup,noteGroup,exportPdf,learnGroup,ocr);editTools.append(make('summary','','편집 도구'),editFields);bar.append(pageGroup,zoomGroup,continuousToggle,editTools,retry);studyEditingDisclosure(editTools);
 // Keep page editing and its write operations independent of continuous viewing.
 function cachePage(n,d){
  pageCache.delete(n);pageCache.set(n,d);
  if(pageCache.size>6)pageCache.delete(pageCache.keys().next().value);
  return d;
 }
 const continuousViewer=createMaterialContinuousPdf({
  scroll,sheet,editTools,toggle:continuousToggle,pageLabel,prev,next,valid,
  readPage,resetReading,reading:()=>readingState!=='idle'?spokenPage:null,
  currentPage:()=>current,getData:()=>data,isBusy:()=>busy,
  fetchPage:async (n,signal)=>pageCache.get(n)||cachePage(n,await learningApi(path(n),undefined,{signal})),
  editPage:(n,offset)=>{current=n;visualRestore=offset;void load()},onNavigate:n=>saveViewport(n,0)
 });
 function navigate(delta){
  if(!data||busy)return;
  if(continuousViewer.active()){continuousViewer.move(delta);return}
  const n=current+delta;if(n>=1&&n<=data.count){current=n;saveViewport(n,0);void load()}
 }
 if(persistent)StudioReadingPosition.trackManual({
  roots:()=>[scroll],active:()=>valid()&&!!data&&readingState==='idle',
  locate:()=>{
   const visible=continuousViewer.active()?continuousViewer.viewportPage():{page:current,node:sheet};
   if(!visible?.node)return null;
   const rect=visible.node.getBoundingClientRect(),bounds=studyReadingBounds(studyFollowPane(visible.node));
   if(!rect.height||rect.bottom<=bounds.top||rect.top>=bounds.bottom)return null;
   return {page:visible.page,offset:Math.round(Math.max(0,Math.min(1,(bounds.top-rect.top)/rect.height))*10000)};
  },save:({page,offset})=>saveViewport(page,offset),flush:()=>viewportWriter.flush(),autoDispose:true
 });
 function selectionText(){return [...selected].sort((a,b)=>a-b).map(i=>data?.words[i]?.text||'').join(' ').trim()}
 function showSelection(){
  if(!data)return;const marks=new Set(data.marks);
  for(const [i,el] of pageWords.entries()){
   const chosen=selected.has(i),marked=marks.has(i);
   if(el.classList.contains('chosen')!==chosen)el.classList.toggle('chosen',chosen);
   if(el.classList.contains('marked')!==marked)el.classList.toggle('marked',marked);
  }
 }
 function collectSelection(){const sel=window.getSelection();if(!sel||sel.isCollapsed||!sel.rangeCount)return;const range=sel.getRangeAt(0);if(!sheet.contains(range.startContainer)||!sheet.contains(range.endContainer))return;selected=new Set(pageWords.flatMap((el,i)=>range.intersectsNode(el)?[i]:[]));showSelection()}
 sheet.addEventListener('pointerup',()=>setTimeout(()=>{if(valid()&&data)collectSelection()},0));
 for(const b of [highlight,erase,lookup,addVocab])b.addEventListener('pointerdown',e=>{collectSelection();if(e.pointerType==='mouse')e.preventDefault()});
 function paintHistory(){
  const locked=busy||!data||!!box.querySelector('.pdf-annotation-editor');
  undoButton.disabled=locked||!undo.length;redoButton.disabled=locked||!redo.length;
 }
 function clearMode(){noteMode=false;markMode=null;sheet.classList.remove('pdf-note-mode','pdf-mark-mode');for(const control of [note,typeText,highlight,erase])control.setAttribute('aria-pressed','false')}
 function choosePlacement(kind){
  if(!data||busy)return;const active=noteMode&&overlayKind===kind;clearMode();if(active)return;
  suspendInlineStudy();overlayKind=kind;noteMode=true;sheet.classList.add('pdf-note-mode');(kind==='note'?note:typeText).setAttribute('aria-pressed','true');status.textContent=kind==='note'?'PDF에서 노트를 놓을 위치를 클릭하세요.':'PDF에서 글자를 입력할 위치를 클릭하세요.';
 }
 function chooseMark(on){
  if(!data||busy)return;const active=markMode===on;clearMode();if(active)return;
  collectSelection();if(selected.size){void mark(on);return}
  markMode=on;sheet.classList.add('pdf-mark-mode');(on?highlight:erase).setAttribute('aria-pressed','true');status.textContent='PDF에서 표시할 구간을 드래그하세요.';
 }
 function snapshot(){return {marks:[...data.marks],notes:structuredClone(data.notes)}}
 async function save(marks,notes,history=true){
  if(!valid()||busy||!data)return false;
  const before=snapshot(),original=data,req=path(),current=()=>valid()&&data===original;
  if(JSON.stringify(before)===JSON.stringify({marks,notes}))return true;
  busy=true;paintHistory();
  try{
   const payload={revision:original.revision,marks,notes,boxes:marks.every(i=>original.words[i])?marks.map(i=>original.words[i]).map(({x,y,w,h})=>({x,y,w,h})):[]};
   const result=await retryStudySave(()=>learningApi(req,payload),current);
   if(!current()||result===null)return false;
   data.marks=marks;data.notes=notes;
   if(history){undo.push(before);if(undo.length>30)undo.shift();redo=[]}
   status.textContent='';return true;
  }catch(e){if(current())status.textContent=e.message;return false}
  finally{busy=false;paintHistory()}
 }
 async function replay(forward){
  const from=forward?redo:undo,to=forward?undo:redo,entry=from.at(-1);if(!entry||busy||!data)return;
  clearMode();suspendInlineStudy();const before=snapshot();
  if(await save(entry.marks,entry.notes,false)){from.pop();to.push(before);showSelection();drawNotes();paintHistory()}
 }
 async function mark(on){if(!data||busy)return;collectSelection();if(!selected.size)return;let marks=new Set(data.marks);for(const i of selected)on?marks.add(i):marks.delete(i);if(await save([...marks],data.notes)){selected.clear();window.getSelection()?.removeAllRanges();showSelection()}}
 function editPageNote(index,x,y,mode,marker){
  if(!valid()||!data||busy)return;
  const initial=data,note=index===null?{kind:overlayKind,x,y}:data.notes[index];
  if(!note)return;
  const current=()=>valid()&&data===initial;
  async function saveNotes(notes){
   if(!current()||!await save(data.marks,notes))return false;
   drawNotes();return true;
  }
  // Keep the page revision and note index stable while the draft is open.
  const paused=[prev,next,continuousToggle,ocr,highlight,erase,exportPdf,...noteGroup.children].filter(b=>!b.disabled);
  function lockPage(locked){
   if(note.kind==='type'||!current())return;
   for(const b of paused)b.disabled=locked;
   paintHistory();
  }
  openPdfAnnotationEditor({note,mode,marker,pageNumber:initial.page,surface:sheet,words:()=>initial.words,
   otherNotes:()=>initial.notes.filter((_,i)=>i!==index),isCurrent:current,
   onOpen:()=>{clearMode();suspendInlineStudy();status.textContent=''},
   onReady:()=>lockPage(true),onClose:()=>lockPage(false),
   onSave:async position=>{
    const target=index??initial.notes.length,notes=[...initial.notes];
    notes[target]=position;
    if(!await saveNotes(notes))return false;
    index=target;
    return notes[target];
   },
   onDelete:index===null&&note.kind==='type'?null:()=>index!==null&&saveNotes(initial.notes.filter((_,i)=>i!==index)),
   errorMessage:()=>status.textContent});
 }
 function drawNotes(){paintPdfPageNotes(sheet,data.notes,(n,i,mode,marker)=>editPageNote(i,n.x,n.y,mode,marker))}
 sheet.addEventListener('click',e=>{if(!noteMode||!data||e.target.closest('.pdf-annotation-marker,.pdf-typewriter-editor'))return;const {x,y}=pdfNormalizedPoint(sheet,e);editPageNote(null,x,y)});
 sheet.addEventListener('pointerdown',e=>{
  if(noteMode||busy||!e.isPrimary||e.button!==0||!e.target.closest('.pdf-word')||sheet.querySelector('.pdf-typewriter-editor'))return;
  if(markMode===null&&e.pointerType!=='mouse')return;
  const i=Number(e.target.dataset.index);drag={i,id:e.pointerId,mark:markMode};selected=new Set([i]);showSelection();
  if(markMode!==null){e.preventDefault();sheet.setPointerCapture(e.pointerId)}
 });
 sheet.addEventListener('pointermove',e=>{
  if(!drag||drag.id!==e.pointerId||noteMode||!(e.buttons&1))return;
  const target=document.elementFromPoint(e.clientX,e.clientY)?.closest('.pdf-word');if(!target||!sheet.contains(target))return;
  const end=Number(target.dataset.index);selected=new Set(Array.from({length:Math.abs(end-drag.i)+1},(_,i)=>Math.min(drag.i,end)+i));showSelection();
 });
 sheet.addEventListener('pointerup',e=>{if(drag?.id!==e.pointerId)return;const mode=drag.mark;drag=null;if(mode!==null){window.getSelection()?.removeAllRanges();void mark(mode)}});
 sheet.addEventListener('pointercancel',()=>{drag=null;selected.clear();showSelection()});
 sheet.addEventListener('pointerleave',()=>{if(drag?.mark===null)drag=null});
 box.addEventListener('keydown',e=>{if(e.key==='Escape'&&!e.target.closest('textarea,select,input'))clearMode()});
 async function load(forceOcr=false){
  const token=++epoch;
  data=null;pageWords=[];continuousToggle.disabled=true;selected.clear();clearMode();undo=[];redo=[];paintHistory();
  resetReading();sheet.replaceChildren();
  prev.disabled=next.disabled=highlight.disabled=erase.disabled=note.disabled=lookup.disabled=ocr.disabled=typeText.disabled=exportPdf.disabled=true;
  retry.hidden=true;status.textContent=forceOcr?'OCR 스캔 중…':'PDF 불러오는 중…';
  try{
   const d=!forceOcr&&pageCache.has(current)?pageCache.get(current):await learningApi(path()+(forceOcr?'&ocr=1':''));
   if(!valid()||epoch!==token)return;
   cachePage(current,d);data=d;continuousToggle.disabled=false;
   pageLabel.textContent=current+' / '+d.count;prev.disabled=current<=1;next.disabled=current>=d.count;
   highlight.disabled=erase.disabled=lookup.disabled=!d.words.length;
   note.disabled=typeText.disabled=ocr.disabled=exportPdf.disabled=false;
   continuousToggle.hidden=d.count<=1;
   const readFirst=firstView&&d.count>1;firstView=false;
   if(readFirst){
    status.textContent='';
    continuousViewer.open(visualRestore);visualRestore=null;return;
   }
   pageWords=paintMaterialOriginal(sheet,d,current);
   showSelection();drawNotes();paintHistory();
   status.textContent=d.source==='ocr_unavailable'?'OCR을 실행하지 못했습니다. 다시 시도해 주세요. 메모와 텍스트 입력은 가능합니다.':['none','scan'].includes(d.source)?'스캔 이미지 · 필요하면 OCR을 실행하세요.':d.source==='ocr'?'OCR 인식 텍스트 · 일부 오류가 있을 수 있습니다.':'';
   readPage(sheet,current);scroll.scrollTop=0;restoreViewport();
  }catch(e){
   if(!valid()||epoch!==token)return;
   status.textContent='편집 모드를 불러오지 못했습니다. '+e.message;retry.hidden=false;ocr.disabled=false;sheet.replaceChildren();
   if(studentMaterialURL)URL.revokeObjectURL(studentMaterialURL);
   const url=URL.createObjectURL(new Blob([bytes],{type:'application/pdf'}));studentMaterialURL=url;
   const iframe=make('iframe','material-file-preview');iframe.title=r.title;iframe.src=url+'#navpanes=0&zoom=page-width';sheet.append(iframe);
  }
 }
 if(persistent){try{
  const saved=(await api('learning/position?'+new URLSearchParams({kind:'material',id:r.id}))).position;
  if(valid()&&/^pdf:[1-9][0-9]*$/.test(saved?.part||''))current=Number(saved.part.slice(4));
  else if(valid()&&/^pdf-view:[1-9][0-9]*$/.test(saved?.part||'')&&saved.fingerprint===viewFingerprint){
   current=Number(saved.part.slice(9));visualRestore=saved.offset;
  }
 }catch{}}
 if(Number.isInteger(r.sourcePage)&&r.sourcePage>0){current=r.sourcePage;visualRestore=null;}
 if(valid())await load()
}


// Both views point speech highlights at the actual page, independent of the transcript.
function paintMaterialOriginal(node,d,n){
 const img=make('img'),fragment=document.createDocumentFragment(),marks=new Set(d.marks);
 img.alt='PDF '+n+'쪽';img.decoding='async';img.width=d.width;img.height=d.height;img.src='data:image/jpeg;base64,'+d.image;
 fragment.append(img);
 const words=d.words.map((w,i)=>{
  const el=make('span','pdf-word',w.text);el.dataset.index=i;
  if(marks.has(i))el.classList.add('marked');
  Object.assign(el.style,{left:w.x*100+'%',top:w.y*100+'%',width:w.w*100+'%',height:w.h*100+'%',fontSize:Math.max(1,w.h*d.height)+'px'});
  fragment.append(el);return el;
 });
 node.pdfAspect=d.width/d.height;node.replaceChildren(fragment);return words;
}

// Original-page continuous viewing shares cached layout data, but never writes
// annotations. It owns its observer, scroll anchor and bounded fetch queue.
function createMaterialContinuousPdf({scroll,sheet,readPage,resetReading,reading,editTools,toggle,pageLabel,prev,next,valid,currentPage,getData,isBusy,fetchPage,editPage,onNavigate=()=>{}}){
 const continuous=make('div','pdf-study-continuous');continuous.hidden=true;scroll.append(continuous);
 let observer=null,generation=0,pageNumber=1,anchor=null,editAnchor=null,loading=false,queue=[],lastWidth=0,trimTimer=0,activeFetch=null;
 const active=()=>!continuous.hidden;
 function syncReading(){
  if(!active()||reading()||!valid())return;
  const node=continuous.children[pageNumber-1];
  readPage(node?.querySelector('img')?node:null,pageNumber);
 }
 function paintLocation(n){
  const changed=n!==pageNumber;
  const d=getData();if(!d)return;
  pageNumber=n;pageLabel.textContent=n+' / '+d.count;prev.disabled=n<=1;next.disabled=n>=d.count;
  if(changed)syncReading();
 }
 function scrollToPage(n,offset=0){
  const node=continuous.children[n-1];if(!node)return;
  const rect=node.getBoundingClientRect();
  scroll.scrollTop+=rect.top+rect.height*offset/10000-scroll.getBoundingClientRect().top;
  paintLocation(n);anchor=captureStudyAnchor(scroll,continuous.children,anchor);
 }
 function drawPage(node,d,n){
  const snapshot=captureStudyAnchor(scroll,continuous.children);
  paintMaterialOriginal(node,d,n);node.style.aspectRatio='auto';
  node.classList.remove('pdf-study-page-pending');
  paintPdfPageNotes(node,d.notes||[],()=>close(n));restoreStudyAnchor(scroll,snapshot);
  if(n===pageNumber)syncReading();
 }
 function scheduleTrim(){
  clearTimeout(trimTimer);trimTimer=setTimeout(()=>{
   if(!valid()||!active())return;
   pruneDistantPdfPages(scroll,continuous.children,continuous.children[pageNumber-1],
    node=>node!==reading()&&!node.classList.contains('pdf-study-page-pending')&&!!node.querySelector('img'),node=>{
     node.style.aspectRatio=String(node.pdfAspect||.75);
     node.replaceChildren(make('span','tiny',node.dataset.page+'쪽'));node.classList.add('pdf-study-page-pending');
     delete node.dataset.queued;observer?.observe(node);
    });
  },220);
 }
 function schedule(node,token){
  if(node.dataset.queued)return;
  node.dataset.queued='true';queue.push({node,token});void drain();
 }
 const current=({node,token})=>valid()&&active()&&token===generation&&node.isConnected;
 function nearViewport(node){
  const rect=node.getBoundingClientRect(),view=scroll.getBoundingClientRect();
  return rect.bottom>=view.top-200&&rect.top<=view.bottom+200;
 }
 async function drain(){
  if(loading)return;loading=true;
  try{
   while(queue.length){
    const task=queue.shift(),{node,token}=task,n=Number(node.dataset.page);
    if(!current(task))continue;
    if(!nearViewport(node)){delete node.dataset.queued;observer?.observe(node);continue}
    try{
     const controller=new AbortController();activeFetch={node,controller};
     const d=await fetchPage(n,controller.signal);
     if(!current(task))continue;
     if(controller.signal.aborted){delete node.dataset.queued;observer?.observe(node);continue}
     drawPage(node,d,n);scheduleTrim();
    }catch(e){
     if(current(task)&&activeFetch?.controller.signal.aborted){delete node.dataset.queued;observer?.observe(node)}
     else if(current(task))node.replaceChildren(button('다시 불러오기','secondary',()=>{delete node.dataset.queued;schedule(node,token)}));
    }finally{activeFetch=null}
   }
  }finally{loading=false}
 }
 function paintMode(on){
  continuous.hidden=!on;sheet.hidden=editTools.hidden=on;
  scroll.classList.toggle('pdf-study-continuous-scroll',on);
  toggle.textContent=on?'페이지 편집':'연속 보기';
  studyIcon(toggle,on?'edit':'pages',on?'현재 페이지 편집':'연속 보기');
  if(!on)editTools.open=true;
 }
 function createPages(d){
  const fragment=document.createDocumentFragment(),fraction=d.width/d.height||.75;
  for(let n=1;n<=d.count;n++){
   const node=make('figure','pdf-study-page pdf-study-continuous-page pdf-study-page-pending');
   node.dataset.page=String(n);node.style.aspectRatio=String(fraction);node.append(make('span','tiny',n+'쪽'));fragment.append(node);
  }
  continuous.replaceChildren(fragment);
 }
 function observePages(token){
  const instance=new IntersectionObserver(entries=>{
   if(!valid()||token!==generation){instance.disconnect();return}
   for(const entry of entries)if(entry.isIntersecting){instance.unobserve(entry.target);schedule(entry.target,token)}
  },{root:scroll,rootMargin:'160px'});
  observer=instance;for(const node of continuous.children)instance.observe(node);
 }
 function open(offset=null){
  const d=getData();if(!d||isBusy()||active())return;
  const token=++generation,n=currentPage(),y=offset??Math.max(0,(captureStudyAnchor(scroll,[sheet])?.y||0)*10000);
  resetReading();paintMode(true);createPages(d);pageNumber=n;
  sheet.replaceChildren();
  const node=continuous.children[n-1];node.dataset.queued='true';
  drawPage(node,d,n);scrollToPage(n,y);lastWidth=scroll.clientWidth;observePages(token);
 }
 function close(n){
  if(!active()||isBusy())return;
  const offset=anchor?.index===n-1&&anchor.y>0?Math.min(10000,Math.round(anchor.y*10000)):null;
  resetReading();generation++;clearTimeout(trimTimer);activeFetch?.controller.abort();observer?.disconnect();queue=[];anchor=null;continuous.replaceChildren();
  paintMode(false);editPage(n,offset);
 }
 scroll.addEventListener('scroll',()=>{
  const d=getData();if(!d||lastWidth!==scroll.clientWidth)return;
  if(!active()){editAnchor=captureStudyAnchor(scroll,[sheet],editAnchor);return}
  anchor=captureStudyAnchor(scroll,continuous.children,anchor);
  if(anchor){const end=scroll.scrollHeight>scroll.clientHeight&&scroll.scrollHeight-scroll.clientHeight-scroll.scrollTop<2;paintLocation(end?d.count:Number(anchor.node.dataset.page))}
  if(activeFetch&&!nearViewport(activeFetch.node))activeFetch.controller.abort();
  scheduleTrim();
 },{passive:true});
 const resize=new ResizeObserver(()=>{
  if(!valid()){resize.disconnect();observer?.disconnect();return}
  if(lastWidth&&lastWidth!==scroll.clientWidth)restoreStudyAnchor(scroll,active()?anchor:editAnchor,!active());
  lastWidth=scroll.clientWidth;if(active())anchor=captureStudyAnchor(scroll,continuous.children,anchor);else editAnchor=captureStudyAnchor(scroll,[sheet],editAnchor);
 });
 resize.observe(scroll);
 return {
  active,open,syncReading,pages:()=>continuous.children,setWidth:width=>{continuous.style.width=width},
  toggle(){if(active())close(pageNumber);else open()},
  viewportPage(){const snapshot=captureStudyAnchor(scroll,continuous.children,anchor);return snapshot?{page:Number(snapshot.node.dataset.page),node:snapshot.node}:null},
  move(delta){const n=pageNumber+delta;if(n>=1&&n<=(getData()?.count||0)){resetReading();scrollToPage(n);onNavigate(n)}}
 };
}

