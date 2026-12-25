/* One AI dictionary for the whole site. It uses the shared side panel: top right on
   wide screens, a bottom sheet on phones. Reading and playback continue. Callers pass the selected text, the
   Range or elements that hold it, its notebook origin and, if known, the passage. */
const StudioDictionary=(()=>{
 const externalRoots={ko:'https://en.dict.naver.com/#/search?query=',en:'https://dictionary.cambridge.org/dictionary/english/'};
 const readingMarks='.speech-word-active,.speech-original-active';
 const limits={text:200,sentence:600,around:700};
 const cache=new Map();
 let open=null;

 const flat=text=>String(text||'').replace(/\s+/g,' ').trim();
 const korean=text=>/[ㄱ-ㅎㅏ-ㅣ가-힣]/.test(text);

 // The sentence chooses the sense. Neighbouring text helps with pronouns and topic.
 function passageContext({text,start,end}){
  let from=0,to=text.length;
  const parts=typeof Intl.Segmenter==='function'?new Intl.Segmenter('en',{granularity:'sentence'}).segment(text):[];
  let found=false;
  for(const part of parts){
   const last=part.index+part.segment.length;
   if(!found&&last>start){from=part.index;found=true}
   if(found&&last>=end){to=last;break}
  }
  const left=Math.max(0,start-limits.around),right=Math.min(text.length,end+limits.around);
  let sentence=flat(text.slice(from,to));
  if(sentence.length>limits.sentence)sentence=flat(text.slice(Math.max(from,start-200),Math.min(to,end+200))).slice(0,limits.sentence);
  return {sentence,paragraph:flat(text.slice(left,right)).slice(0,1500)};
 }
 function anchorPassage(anchor){
  if(anchor?.matches?.('textarea,input'))return {text:anchor.value,start:anchor.selectionStart,end:anchor.selectionEnd};
  if(!(anchor instanceof Range)||!anchor.startContainer.isConnected)return null;
  const common=anchor.commonAncestorContainer,element=common.nodeType===1?common:common.parentElement;
  const block=element?.closest('p,li,blockquote,td,h1,h2,h3,h4,h5,h6,div,[contenteditable=true]')||element;
  if(!block)return null;
  const before=document.createRange();before.selectNodeContents(block);before.setEnd(anchor.startContainer,anchor.startOffset);
  const start=before.toString().length;
  return {text:block.textContent,start,end:start+anchor.toString().length};
 }

 // Placement ---------------------------------------------------------------
 function union(rects){
  const seen=rects.filter(r=>r.width&&r.height);
  if(!seen.length)return null;
  return {left:Math.min(...seen.map(r=>r.left)),right:Math.max(...seen.map(r=>r.right)),
   top:Math.min(...seen.map(r=>r.top)),bottom:Math.max(...seen.map(r=>r.bottom))};
 }
 function anchorRect(anchor){
  if(!anchor)return null;
  if(anchor instanceof Range)return anchor.startContainer.isConnected?union([...anchor.getClientRects()]):null;
  return union((Array.isArray(anchor)?anchor:[anchor]).filter(node=>node.isConnected).map(node=>node.getBoundingClientRect()));
 }
 // The spoken word moves along its line, so keep that whole line and the next one clear.
 function readingRect(){
  const mark=[...document.querySelectorAll(readingMarks)].find(node=>node.getClientRects().length);
  let word=mark&&union([mark.getBoundingClientRect()]),host=mark?.parentElement;
  if(!word){
   const range=[...(window.CSS?.highlights?.get('studio-reading-active')||[])][0];
   word=range?.startContainer?.isConnected?union([...range.getClientRects()]):null;
   host=word&&range.startContainer.parentElement;
  }
  if(!word)return null;
  const line=(host.closest('p,li')||host).getBoundingClientRect(),height=word.bottom-word.top;
  return {left:Math.min(word.left,line.left),right:Math.max(word.right,line.right),top:word.top-height*.3,bottom:word.bottom+height*1.6};
 }
 const isNode=value=>value?.nodeType===1;
 function passageElement(anchor){
  if(anchor instanceof Range){const node=anchor.startContainer;return isNode(node)?node:node.parentElement}
  return (Array.isArray(anchor)?anchor:[anchor]).find(node=>isNode(node)&&node.isConnected)||null;
 }
 // Text that fits now can need scrolling once the page narrows, so its size is not checked.
 function scrollersOf(anchor){
  const found=[];
  for(let node=passageElement(anchor);node&&node!==document.body&&node!==document.documentElement;node=node.parentElement)
   if(/auto|scroll/.test(getComputedStyle(node).overflowY))found.push(node);
  return [...found,document.scrollingElement];
 }
 // The innermost scroller moves first. The page takes the rest.
 function scrollPassage(state,distance){
  for(const node of state.scrollers){
   if(Math.abs(distance)<1)return;
   const from=node.scrollTop,zoom=node===document.scrollingElement?1:node.currentCSSZoom||1;
   node.scrollTo({top:from+distance/zoom,behavior:'instant'});distance-=(node.scrollTop-from)*zoom;
  }
 }
 const positions=state=>state.scrollers.map(node=>node.scrollTop);
 const unmoved=state=>!state.left||positions(state).every((top,i)=>Math.abs(top-state.left[i])<2);
 // A bottom sheet can lie on the words. Scroll them clear, or shorten the sheet at the end of a text.
 function clearSheet(state,rect){
  const {el}=sidePanel,zoom=el.currentCSSZoom||1;
  const covered=()=>{const now=rect();return now?now.bottom+12-el.getBoundingClientRect().top:0};
  if(covered()<=0)return;
  scrollPassage(state,covered());
  const over=covered();
  if(over>0){el.style.maxHeight=Math.max(150,(el.getBoundingClientRect().height-over)/zoom)+'px';fitSidePanel()}
 }
 function place(state,force=false){
  if(open!==state||sidePanel?.el!==state.panel)return;
  fitSidePanel();
  if(sidePanelBeside()){
   state.panel.style.maxHeight='';
   // A reading pane can settle a moment after the page narrows.
   if(force)state.settle=Date.now()+1000;
   if(!state.scrolled&&Date.now()<state.settle){holdPassage(state);state.left=positions(state)}
   return;
  }
  if(force){
   state.panel.style.maxHeight='';fitSidePanel();
   clearSheet(state,()=>anchorRect(state.anchor));state.left=positions(state);
  }
  // Follow the spoken line only when it runs under the sheet, not when the learner scrolls away.
  const line=readingRect(),top=state.panel.getBoundingClientRect().top;
  if(line&&line.top<innerHeight&&line.bottom>top&&line.top!==state.line){
   scrollPassage(state,line.bottom-top+12);state.left=positions(state);
  }
  state.line=readingRect()?.top;
 }
 // The page narrows for the panel. Keep the chosen words at the same height on the screen.
 function holdPassage(state){
  const now=anchorRect(state.anchor)?.top;
  if(now!==undefined&&state.hold!==undefined)scrollPassage(state,now-state.hold);
 }

 // Folders -----------------------------------------------------------------
 const folderKey=()=>'blissful-vocab-folder-v1:'+qaIdentity();
 function rememberedFolder(){try{return localStorage.getItem(folderKey())||''}catch{return ''}}
 function rememberFolder(name){try{localStorage.setItem(folderKey(),name)}catch{}}
 function folderPicker(state){
  const row=make('div','dictionary-folder'),select=make('select'),field=make('input');
  select.setAttribute('aria-label','단어장 폴더');
  field.maxLength=40;field.placeholder='새 폴더 이름';field.setAttribute('aria-label','새 폴더 이름');field.hidden=true;
  const chosen=rememberedFolder(),names=[...new Set([...state.folders,...(chosen?[chosen]:[])])].sort();
  const option=(value,text)=>{const el=make('option','',text);el.value=value;select.append(el)};
  option('','기본 단어장');for(const name of names)option('f:'+name,name);option('+','+ 새 폴더');
  select.value=chosen?'f:'+chosen:'';
  select.onchange=()=>{field.hidden=select.value!=='+';if(!field.hidden)field.focus({preventScroll:true});place(state)};
  state.folder=()=>select.value==='+'?flat(field.value):select.value.slice(2);
  row.append(select,field);return row;
 }

 // Entry -------------------------------------------------------------------
 const words=value=>flat(value).toLowerCase();
 const glosses=value=>String(value||'').split(/[,;/·]/).map(words).filter(Boolean);
 function alreadySaved(entry,sense){
  return (entry.saved||[]).some(row=>words(row.expression)===words(sense.expression)&&
   (words(row.meaning)===words(sense.meaning)||glosses(row.meaning).some(part=>glosses(sense.meaning).includes(part))));
 }
 async function saveSense(state,entry,sense,control){
  if(state.saving||open!==state||!canUseVocabulary())return;
  state.saving=true;setStudioNotice(state.status);
  for(const save of state.panel.querySelectorAll('.dictionary-save'))save.disabled=true;
  const folder=state.folder?.()||'';
  const details={pronunciation:sense.pronunciation,part_of_speech:sense.part_of_speech,example:sense.example,example_translation:sense.example_translation,
   context_meaning:sense.fits_context?entry.context_meaning:'',source_sentence:state.sentence};
  const item={expression:sense.expression,meaning:sense.meaning,...details,...(folder?{folder}:{}),...state.origin};
  try{
   const result=local?saveLocalExcerpt('vocab',item):await api('studio/action',{...item,action:'vocab_add',from_dictionary:true,account:state.account});
   if(open!==state)return;
   rememberFolder(folder);
   entry.saved=[...(entry.saved||[]),{expression:sense.expression,meaning:sense.meaning}];
   finish();notebookSavedNotice('vocab',!!result?.already_saved);
  }catch(error){
   if(open!==state)return;
   setStudioNotice(state.status,error.message||'저장하지 못했어요. 다시 눌러 주세요.','error');
   for(const save of state.panel.querySelectorAll('.dictionary-save'))save.disabled=save.dataset.saved==='true';
   place(state);control.focus({preventScroll:true});
  }finally{state.saving=false}
 }
 function senseRow(state,entry,sense){
  const row=make('li','dictionary-sense'),copy=make('div','dictionary-copy'),head=make('p','dictionary-word');
  head.append(make('b','',sense.expression));
  if(sense.pronunciation)head.append(make('span','dictionary-sound',sense.pronunciation));
  if(sense.part_of_speech)head.append(make('span','dictionary-part',sense.part_of_speech));
  copy.append(head,make('p','dictionary-meaning',sense.meaning));
  if(sense.example){
   const example=make('p','dictionary-example',sense.example);
   if(sense.example_translation)example.append(make('span','',sense.example_translation));
   copy.append(example);
  }
  row.append(copy);
  if(canUseVocabulary()&&studioLearningInteractive()){
   const saved=alreadySaved(entry,sense);
   const save=notebookAction(button('','secondary dictionary-save',()=>void saveSense(state,entry,sense,save)),'vocab',
    saved?'이미 단어장에 있음: '+sense.meaning:'단어장에 추가: '+sense.meaning);
   save.disabled=saved;save.dataset.saved=String(saved);save.classList.toggle('notebook-saved',saved);
   row.append(save);
  }
  return row;
 }
 function externalLinks(state,query,manual=false){
  if(window.studioSampleSession||!query)return null;
  const row=make('div','dictionary-links');
  row.append(newTabLink(externalRoots.ko+encodeURIComponent(query),korean(query)?'한영사전':'영한사전'));
  if(!korean(query))row.append(newTabLink(externalRoots.en+encodeURIComponent(query),'영영사전'));
  if(manual&&canUseVocabulary()&&studioLearningInteractive()&&!korean(query))row.append(notebookLabel(button('직접 추가','secondary',()=>{
   const origin=state.origin;close();openVocabularySaveDialog(query,null,origin);
  }),'vocab'));
  return row;
 }
 function paint(state,entry){
  state.body.replaceChildren();
  if(entry.context_meaning){
   const context=make('div','dictionary-context');
   context.append(make('h4','','문맥 속 뜻'),make('p','dictionary-context-meaning',entry.context_meaning));
   if(entry.context_note)context.append(make('p','tiny',entry.context_note));
   state.body.append(context);
  }
  const list=make('ul','dictionary-senses');
  for(const sense of entry.senses)list.append(senseRow(state,entry,sense));
  if(entry.context_meaning)state.body.append(make('h4','','사전 뜻'));
  state.body.append(list);
  if(canUseVocabulary()&&studioLearningInteractive())state.body.append(folderPicker(state));
  const links=externalLinks(state,state.query);if(links)state.body.append(links);
  state.body.scrollTop=0;
 }
 // The outside dictionaries and manual entry stay available without the AI service.
 function paintFallback(state,message,severity='error'){
  setStudioNotice(state.status,message,severity);
  const links=externalLinks(state,state.query,true);state.body.replaceChildren(...(links?[links]:[]));
 }
 // Answering the consent notice clears the browser selection behind it.
 async function keepSelection(task){
  const selection=getSelection(),range=selection.rangeCount&&!selection.isCollapsed?selection.getRangeAt(0).cloneRange():null;
  const result=await task();
  if(range?.startContainer.isConnected&&selection.isCollapsed){selection.removeAllRanges();selection.addRange(range)}
  return result;
 }
 async function lookup(state,query){
  const text=flat(query),token=++state.request;
  // A different typed word no longer belongs to the selected sentence.
  if(state.query&&text!==state.query){state.sentence=state.paragraph='';state.origin={source_kind:state.origin.source_kind||'manual',...(state.origin.source_kind==='speaking'?state.origin:{})}}
  state.query=text;state.body.replaceChildren();setStudioNotice(state.status);
  if(!text)return place(state,true);
  const current=()=>open===state&&token===state.request&&state.identity===qaIdentity();
  const key=JSON.stringify([state.identity,text,state.sentence]);
  if(text.length>limits.text){setStudioNotice(state.status,limits.text+'자 이하로 선택해 주세요.','error');return place(state,true)}
  if(!/[A-Za-zㄱ-ㅎㅏ-ㅣ가-힣]/.test(text)){setStudioNotice(state.status,'영어나 한국어를 입력해 주세요.','error');return place(state,true)}
  try{
   if(!state.capability){
    setStudioNotice(state.status,'뜻을 찾고 있어요…');place(state,true);
    state.capability=local||!studioLearningInteractive()?{enabled:false}:await api('learning/dictionary');
    if(!current())return;
    state.folders=state.capability.folders||[];
   }
   if(!state.capability.enabled){paintFallback(state,'AI 사전을 아직 이용할 수 없어요. 아래 사전에서 찾아보세요.','info');return}
   let entry=cache.get(key);
   if(!entry){
    const agreed=await keepSelection(()=>requestStudyNotice('dictionary',{preferRemember:true,current}));
    if(!agreed){if(current())paintFallback(state,'동의하면 AI 사전을 이용할 수 있어요.','info');return}
    if(!current())return;
    setStudioNotice(state.status,'뜻을 찾고 있어요…');
    entry=await api('learning/dictionary',{text,sentence:state.sentence,paragraph:state.paragraph,consent:true});
    if(cache.size>=40)cache.delete(cache.keys().next().value);
    cache.set(key,entry);
    if(!current())return;
   }
   setStudioNotice(state.status);paint(state,entry);
  }catch(error){if(current())paintFallback(state,error.message||'뜻을 찾지 못했어요. 다시 시도해 주세요.')}
  finally{if(current())place(state,true)}
 }

 // Panel -------------------------------------------------------------------
 function watch(state){
  // The host dialog, account or page can change without telling this panel.
  if(!state.panel.isConnected||state.identity!==qaIdentity()||state.view!==currentStudioView||state.host.matches('dialog:not([open])')){
   const form=state.form;close();form?.close();return;
  }
  place(state);
 }
 // Returns the unfinished save form that was open before the dictionary, if any.
 function close(){
  const state=open;if(!state)return null;
  open=null;state.request++;clearInterval(state.timer);state.events.abort();
  const still=state.left&&unmoved(state);
  closeSidePanel(state.panel);state.panel.remove();
  // Return to the earlier position unless the learner has scrolled since.
  if(still&&!state.scrolled){
   const back=()=>state.scrollers.forEach((node,i)=>node.scrollTo({top:state.before[i],behavior:'instant'}));
   // A reading pane sets its own position once more in the frame after it widens.
   back();requestAnimationFrame(()=>requestAnimationFrame(()=>{if(!open)back()}));
  }
  return state.form;
 }
 function finish(){
  const form=close();
  if(form?.open&&!sidePanel)mountSidePanel(form);
 }
 // The words are still selected, so offer their other actions again.
 function dismissPopup(){finish();updateNotebookSelection()}
 function show(query,{anchor=null,origin={},passage=null}={}){
  let form=close();
  if(!form&&sidePanel?.el.matches('dialog'))form=releaseSidePanel();
  const panel=make('section','studio-dictionary'),top=make('div','dictionary-top'),search=make('form','dictionary-search');
  const field=make('input'),status=make('p','message'),body=make('div','dictionary-body');
  const host=topModalDialog()||document.body;
  const source=anchorRect(anchor)?passage||anchorPassage(anchor):passage;
  const context=source&&source.end>source.start?passageContext(source):{sentence:'',paragraph:''};
  const state={panel,body,status,anchor,host,origin:{...origin},...context,query:'',request:0,folders:[],capability:null,
   identity:qaIdentity(),account:typeof student==='undefined'?undefined:student?.id,view:currentStudioView,form,line:null,settle:0,scrolled:false,left:null,scrollers:scrollersOf(anchor),events:new AbortController()};
  // A saved source is always one of the coordinates the notebook understands.
  delete state.origin.source_prompt;
  panel.setAttribute('role','dialog');panel.setAttribute('aria-label','AI 사전');panel.tabIndex=-1;
  const dismiss=button('','dictionary-close',dismissPopup);
  dismiss.setAttribute('aria-label','사전 닫기');dismiss.title='닫기';
  top.append(notebookLabel(make('h3','','AI 사전'),'dictionary'),dismiss);
  field.type='search';field.maxLength=limits.text;field.autocomplete='off';field.placeholder='영어 또는 한국어';field.value=flat(query).slice(0,limits.text);
  field.setAttribute('aria-label','사전 검색어');
  search.setAttribute('role','search');search.append(field,submitButton('찾기','secondary'));
  search.onsubmit=event=>{event.preventDefault();void lookup(state,field.value)};
  status.setAttribute('role','status');
  panel.append(top,search,status,body);
  // Buttons must not clear the text selected beside the panel.
  panel.addEventListener('mousedown',event=>{if(!event.target.closest('input,select,.dictionary-copy,.dictionary-context'))event.preventDefault()});
  const {signal}=state.events;
  document.addEventListener('keydown',event=>{
   if(event.key!=='Escape'||event.defaultPrevented||[...document.querySelectorAll('dialog:modal')].at(-1)&&!host.matches('dialog:modal'))return;
   if(document.querySelector('#studioSelectMenu:popover-open'))return;
   event.preventDefault();event.stopImmediatePropagation();dismissPopup();
  },{capture:true,signal});
  // Never pull the page back once the learner scrolls.
  for(const type of ['wheel','touchmove','pointerdown'])document.addEventListener(type,event=>{
   // Answering the consent notice is not scrolling.
   if(!panel.contains(event.target)&&(topModalDialog()||document.body)===host)state.scrolled=true;
  },{capture:true,passive:true,signal});
  const again=()=>place(state,true);
  addEventListener('resize',again,{signal});window.visualViewport?.addEventListener('resize',again,{signal});
  open=state;state.before=positions(state);
  state.hold=anchorRect(anchor)?.top;
  mountSidePanel(panel);place(state,true);
  state.timer=setInterval(()=>watch(state),400);
  (field.value?panel:field).focus({preventScroll:true});
  if(field.value)void lookup(state,field.value);
 }
 return Object.freeze({show,close,passageContext,isFor:text=>!!open&&flat(text)===open.query});
})();
function openStudioDictionary(query,options){StudioDictionary.show(query,options)}
