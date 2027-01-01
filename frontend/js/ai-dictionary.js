/* One AI dictionary for the whole site. It is a non-modal popup, so reading,
   scrolling and playback continue behind it. Callers pass the selected text, the
   Range or elements that hold it, its notebook origin and, if known, the passage. */
const StudioDictionary=(()=>{
 const externalRoots={ko:'https://en.dict.naver.com/#/search?query=',en:'https://dictionary.cambridge.org/dictionary/english/'};
 const readingMarks='.speech-word-active,.speech-original-active';
 const limits={text:200,sentence:600,around:700};
 const cache=new Map();
 let open=null,form=null;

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
 // At rest the Reader still marks its position, but only that word needs to stay visible.
 function readingRect(){
  const mark=[...document.querySelectorAll(readingMarks)].find(node=>node.getClientRects().length);
  let word=mark&&union([mark.getBoundingClientRect()]),host=mark?.parentElement;
  if(!word){
   const range=[...(window.CSS?.highlights?.get('studio-reading-active')||[])][0];
   word=range?.startContainer?.isConnected?union([...range.getClientRects()]):null;
   host=word&&range.startContainer.parentElement;
  }
  if(!word)return null;
  const reader=host.closest('#teacherReaderPage');
  if(reader&&!reader.classList.contains('reader-playback-active'))return word;
  const line=(host.closest('p,li')||host).getBoundingClientRect(),height=word.bottom-word.top;
  return {left:Math.min(word.left,line.left),right:Math.max(word.right,line.right),top:word.top-height*.3,bottom:word.bottom+height*1.6};
 }
 function screenArea(){
  const view=window.visualViewport,pad=innerWidth<600?8:12;
  const left=view?.offsetLeft||0,top=view?.offsetTop||0;
  return {left:left+pad,top:top+pad,right:left+Math.min(document.documentElement.getBoundingClientRect().right,view?.width||innerWidth)-pad,
   bottom:top+(view?.height||innerHeight)-pad};
 }
 const clear=(box,rect)=>box.right<=rect.left||box.left>=rect.right||box.bottom<=rect.top||box.top>=rect.bottom;
 // Open below the site header and Reader toolbars, so playback stays within reach.
 function openingArea(state){
  const area=screenArea();if(state.host!==document.body)return area;
  const bars=[...document.querySelectorAll('body>header,.document-reader-dock,.reader-paper-tools')].map(bar=>bar.getBoundingClientRect())
   .filter(r=>r.width&&r.height&&r.bottom>area.top&&r.bottom<area.top+(area.bottom-area.top)*.4);
  return {...area,top:Math.max(area.top,...bars.map(r=>r.bottom+4))};
 }
 // Prefer the top right. Try the other corners, then take the free strip above or below the text.
 function chooseSpot(size,area,avoid,gap=8){
  const width=Math.min(size.width,area.right-area.left),height=Math.min(size.height,area.bottom-area.top);
  const rects=avoid.filter(r=>r.bottom>area.top&&r.top<area.bottom&&r.right>area.left&&r.left<area.right)
   .map(r=>({left:r.left-gap,right:r.right+gap,top:r.top-gap,bottom:r.bottom+gap}));
  for(const [x,y] of [[1,0],[1,1],[0,0],[0,1]]){
   const left=x?area.right-width:area.left,top=y?area.bottom-height:area.top;
   const box={left,top,right:left+width,bottom:top+height};
   if(rects.every(rect=>clear(box,rect)))return {left,top,width,height,separate:false};
  }
  const edges=[area.top,...rects.flatMap(r=>[r.top,r.bottom]),area.bottom].map(y=>Math.min(area.bottom,Math.max(area.top,y))).sort((a,b)=>a-b);
  let best={top:area.top,height:0};
  for(let i=1;i<edges.length;i++){
   const top=edges[i-1],free=edges[i]-top;
   if(rects.some(r=>r.top<edges[i]&&r.bottom>top))continue;
   // Upper strips win ties, close to where the popup normally opens.
   if(free>best.height)best={top,height:free};
  }
  const usable=Math.min(height,best.height);
  return {left:area.right-width,top:best.top+best.height/2>(area.top+area.bottom)/2?best.top+best.height-usable:best.top,width,height:usable,separate:true};
 }
 function apply(state,box){
  const zoom=state.panel.currentCSSZoom||1,style=state.panel.style;
  state.box=box;
  style.left=box.left/zoom+'px';style.top=box.top/zoom+'px';style.maxHeight=box.height/zoom+'px';style.width=box.width/zoom+'px';
  state.panel.classList.toggle('dictionary-separate',!!box.separate);
 }
 function naturalSize(state){
  const {panel}=state,previous=panel.style.maxHeight,scroll=state.body.scrollTop;
  const area=screenArea(),zoom=panel.currentCSSZoom||1;
  panel.style.maxHeight=panel.style.width='';
  // A page scrollbar can leave less room than the stylesheet expects.
  const width=Math.min(panel.getBoundingClientRect().width,area.right-area.left);
  panel.style.width=width/zoom+'px';
  const size={width,height:panel.getBoundingClientRect().height};
  panel.style.maxHeight=previous;state.body.scrollTop=scroll;
  return size;
 }
 function moveTo(state,left,top){
  const area=screenArea(),size=naturalSize(state),height=Math.min(size.height,area.bottom-area.top);
  apply(state,{left:Math.max(area.left,Math.min(left,area.right-size.width)),top:Math.max(area.top,Math.min(top,area.bottom-height)),width:size.width,height});
 }
 function place(state,force=false){
  if(open!==state&&form!==state||!state.panel.isConnected)return;
  if(state.dragged)return moveTo(state,state.box.left,state.box.top);
  const avoid=[anchorRect(state.anchor),readingRect(),form&&form!==state&&anchorRect(form.panel)].filter(Boolean);
  // Stay put while the text is visible. Moving for every spoken word would distract.
  if(!force&&state.box){
   const rect=state.panel.getBoundingClientRect();
   if(avoid.every(item=>clear(rect,item)))return;
  }
  const size=naturalSize(state),spot=chooseSpot(size,openingArea(state),avoid);
  // A short screen may need the space over the toolbars to stay readable.
  apply(state,spot.height<Math.min(size.height,200)?chooseSpot(size,screenArea(),avoid):spot);
 }
 function bindDrag(state,handle){
  let drag=null;
  handle.addEventListener('pointerdown',event=>{
   if(event.button||event.target.closest('button:not(.dictionary-move)'))return;
   event.preventDefault();
   const rect=state.panel.getBoundingClientRect();
   drag={id:event.pointerId,x:event.clientX-rect.left,y:event.clientY-rect.top};handle.setPointerCapture(event.pointerId);
  });
  handle.addEventListener('pointermove',event=>{
   if(drag?.id!==event.pointerId)return;
   state.dragged=true;moveTo(state,event.clientX-drag.x,event.clientY-drag.y);
  });
  for(const type of ['pointerup','pointercancel'])handle.addEventListener(type,()=>{drag=null});
  handle.addEventListener('keydown',event=>{
   const step={ArrowLeft:[-24,0],ArrowRight:[24,0],ArrowUp:[0,-24],ArrowDown:[0,24]}[event.key];
   if(!step||!event.target.matches('.dictionary-move'))return;
   event.preventDefault();event.stopPropagation();state.dragged=true;
   moveTo(state,state.box.left+step[0],state.box.top+step[1]);
  });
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

 // Definitions ----------------------------------------------------------------
 // The account keeps the choice for every device. This browser's copy only avoids a flash on opening.
 const modes={ko:['영한','영한사전'],en:['영영','영영사전']},chosenModes=new Map();
 const modeKey=()=>'blissful-dictionary-mode-v1:'+qaIdentity();
 function rememberedMode(){
  try{return chosenModes.get(qaIdentity())||(localStorage.getItem(modeKey())==='en'?'en':'ko')}catch{return 'ko'}
 }
 function rememberMode(mode){try{localStorage.setItem(modeKey(),mode)}catch{}}
 function paintMode(state){for(const control of state.modes.children)control.setAttribute('aria-pressed',String(control.dataset.mode===state.mode))}
 function modePicker(state){
  const group=make('div','dictionary-mode');group.setAttribute('role','group');group.setAttribute('aria-label','사전 종류');
  for(const [mode,[label,title]] of Object.entries(modes)){
   const control=button(label,'secondary',()=>chooseMode(state,mode));
   control.dataset.mode=mode;control.title=title;control.setAttribute('aria-label',title);group.append(control);
  }
  return group;
 }
 function chooseMode(state,mode){
  if(open!==state||state.saving||state.mode===mode)return;
  state.mode=mode;chosenModes.set(state.identity,mode);rememberMode(mode);paintMode(state);
  // A failed save still keeps the choice in this browser and never blocks the lookup.
  if(!local&&state.identity&&studioLearningInteractive())void api('learning/dictionary/mode',{mode}).catch(()=>{});
  if(state.query)void lookup(state,state.query);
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
   close();notebookSavedNotice('vocab',!!result?.already_saved);
  }catch(error){
   if(open!==state)return;
   setStudioNotice(state.status,error.message||'저장하지 못했어요. 다시 눌러 주세요.','error');
   for(const save of state.panel.querySelectorAll('.dictionary-save'))save.disabled=save.dataset.saved==='true';
   place(state);control.focus({preventScroll:true});
  }finally{state.saving=false}
 }
 function senseRow(state,entry,sense,writing){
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
   save.disabled=saved||writing;save.dataset.saved=String(saved);save.classList.toggle('notebook-saved',saved);
   row.append(save);
  }
  return row;
 }
 function externalLinks(state,query,manual=false){
  if(window.studioSampleSession||!query)return null;
  const row=make('div','dictionary-links');
  const links=[newTabLink(externalRoots.ko+encodeURIComponent(query),korean(query)?'한영사전':'영한사전')];
  if(!korean(query))links[state.mode==='en'?'unshift':'push'](newTabLink(externalRoots.en+encodeURIComponent(query),'영영사전'));
  row.append(...links);
  if(manual&&canUseVocabulary()&&studioLearningInteractive()&&!korean(query))row.append(notebookLabel(button('직접 추가','secondary',()=>{
   const origin=state.origin;close();openVocabularySaveDialog(query,null,origin);
  }),'vocab'));
  return row;
 }
 // While an answer is still being written, its finished parts are shown and saving waits.
 function paint(state,entry,writing=false){
  const scroll=writing||state.writing?state.body.scrollTop:0;state.writing=writing;
  state.body.replaceChildren();
  if(entry.context_meaning){
   const context=make('div','dictionary-context');
   context.append(make('h4','','문맥 속 뜻'),make('p','dictionary-context-meaning',entry.context_meaning));
   if(entry.context_note)context.append(make('p','tiny',entry.context_note));
   state.body.append(context);
  }
  const list=make('ul','dictionary-senses');
  // Phones start with the first sense, so more of the text stays visible.
  const short=compactStudyMedia.matches,rest=short?make('div','dictionary-rest'):state.body,others=short?make('ul','dictionary-senses'):list;
  entry.senses.forEach((sense,i)=>(i?others:list).append(senseRow(state,entry,sense,writing)));
  if(entry.context_meaning&&entry.senses.length)state.body.append(make('h4','','사전 뜻'));
  state.body.append(list);
  if(writing){state.body.scrollTop=scroll;return}
  if(short&&others.children.length)rest.append(others);
  if(canUseVocabulary()&&studioLearningInteractive())rest.append(folderPicker(state));
  const links=externalLinks(state,state.query);if(links)rest.append(links);
  if(short&&rest.children.length){
   const count=others.children.length,more=button(count?'다른 뜻 '+count+'개 · 더 보기':'더 보기','secondary dictionary-more',()=>{
    more.remove();rest.hidden=false;place(state,true);rest.querySelector('button:enabled,select,a')?.focus({preventScroll:true});
   });
   more.setAttribute('aria-expanded','false');rest.hidden=true;state.body.append(more,rest);
  }
  state.body.scrollTop=scroll;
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
  if(state.query&&text!==state.query){state.sentence=state.paragraph='';state.origin={source_kind:state.origin.source_kind==='toofish'?'manual':state.origin.source_kind||'manual',...(state.origin.source_kind==='speaking'?state.origin:{})}}
  state.query=text;state.body.replaceChildren();setStudioNotice(state.status);
  if(!text)return place(state,true);
  const current=()=>open===state&&token===state.request&&state.identity===qaIdentity();
  if(text.length>limits.text){setStudioNotice(state.status,limits.text+'자 이하로 선택해 주세요.','error');return place(state,true)}
  if(!/[A-Za-zㄱ-ㅎㅏ-ㅣ가-힣]/.test(text)){setStudioNotice(state.status,'영어나 한국어를 입력해 주세요.','error');return place(state,true)}
  try{
   if(!state.capability){
    setStudioNotice(state.status,'뜻을 찾고 있어요…');place(state,true);
    state.capability=local||!studioLearningInteractive()?{enabled:false}:await api('learning/dictionary');
    if(!current())return;
    state.folders=state.capability.folders||[];
    // A choice made on another device applies unless the learner has just chosen here.
    if(!chosenModes.has(state.identity)&&modes[state.capability.mode]){state.mode=state.capability.mode;rememberMode(state.mode);paintMode(state)}
   }
   if(!state.capability.enabled){paintFallback(state,'AI 사전을 아직 이용할 수 없어요. 아래 사전에서 찾아보세요.','info');return}
   const {mode}=state,key=JSON.stringify([state.identity,text,state.sentence,mode]);
   let entry=cache.get(key);
   if(!entry){
    const agreed=await keepSelection(()=>requestStudyNotice('dictionary',{preferRemember:true,current}));
    if(!agreed){if(current())paintFallback(state,'동의하면 AI 사전을 이용할 수 있어요.','info');return}
    if(!current())return;
    setStudioNotice(state.status,'뜻을 찾고 있어요…');
    entry=await api('learning/dictionary',{text,sentence:state.sentence,paragraph:state.paragraph,mode,consent:true,stream:true},undefined,{onText:({entry:part})=>{
     if(!current())return;
     setStudioNotice(state.status);paint(state,part,true);place(state,true);
    }});
    if(cache.size>=40)cache.delete(cache.keys().next().value);
    cache.set(key,entry);
    if(!current())return;
   }
   setStudioNotice(state.status);paint(state,entry);
  }catch(error){if(current())paintFallback(state,error.message||'뜻을 찾지 못했어요. 다시 시도해 주세요.')}
  finally{if(current())place(state,true)}
 }

 // Popup -------------------------------------------------------------------
 function watch(state){
  // The host dialog, account or page can change without telling this popup.
  if(!state.panel.isConnected||state.identity!==qaIdentity()||state.view!==currentStudioView||state.host.matches('dialog:not([open])'))return close();
  place(state);
 }
 function close(){
  const state=open;if(!state)return;
  open=null;state.request++;clearInterval(state.timer);state.events.abort();state.panel.remove();
 }
 // The words are still selected, so offer their other actions again.
 function dismissPopup(){close();updateNotebookSelection()}
 function show(query,{anchor=null,origin={},passage=null}={}){
  close();
  const panel=make('section','studio-dictionary'),top=make('div','dictionary-top'),form=make('form','dictionary-search');
  const field=make('input'),status=make('p','message'),body=make('div','dictionary-body');
  const host=[...document.querySelectorAll('dialog:modal')].at(-1)||document.body;
  const source=anchorRect(anchor)?passage||anchorPassage(anchor):passage;
  const context=source&&source.end>source.start?passageContext(source):{sentence:'',paragraph:''};
  const state={panel,body,status,anchor,host,origin:{...origin},...context,query:'',request:0,folders:[],capability:null,mode:rememberedMode(),
   identity:qaIdentity(),account:typeof student==='undefined'?undefined:student?.id,view:currentStudioView,dragged:false,box:null,events:new AbortController()};
  // A saved source is always one of the coordinates the notebook understands.
  delete state.origin.source_prompt;
  panel.setAttribute('role','dialog');panel.setAttribute('aria-label','AI 사전');panel.tabIndex=-1;
  const move=button('','dictionary-move',()=>{}),dismiss=button('','dictionary-close',dismissPopup);
  move.setAttribute('aria-label','사전 위치 이동');move.title='끌어서 이동';dismiss.setAttribute('aria-label','사전 닫기');dismiss.title='닫기';
  state.modes=modePicker(state);paintMode(state);
  top.append(move,notebookLabel(make('h3','','AI 사전'),'dictionary'),state.modes,dismiss);
  field.type='search';field.maxLength=limits.text;field.autocomplete='off';field.placeholder='영어 또는 한국어';field.value=flat(query).slice(0,limits.text);
  field.setAttribute('aria-label','사전 검색어');
  form.setAttribute('role','search');form.append(field,submitButton('찾기','secondary'));
  form.onsubmit=event=>{event.preventDefault();void lookup(state,field.value)};
  status.setAttribute('role','status');
  panel.append(top,form,status,body);
  // Buttons must not clear the text selected behind the popup.
  panel.addEventListener('mousedown',event=>{if(!event.target.closest('input,select,.dictionary-copy,.dictionary-context'))event.preventDefault()});
  const {signal}=state.events;
  document.addEventListener('keydown',event=>{
   if(event.key!=='Escape'||event.defaultPrevented||[...document.querySelectorAll('dialog:modal')].at(-1)&&!host.matches('dialog:modal'))return;
   if(document.querySelector('#studioSelectMenu:popover-open'))return;
   event.preventDefault();event.stopImmediatePropagation();dismissPopup();
  },{capture:true,signal});
  const again=()=>place(state,true);
  addEventListener('resize',again,{signal});window.visualViewport?.addEventListener('resize',again,{signal});
  open=state;host.append(panel);
  if(panel.showPopover){panel.popover='manual';panel.showPopover()}
  bindDrag(state,top);place(state,true);
  state.timer=setInterval(()=>watch(state),400);
  (field.value?panel:field).focus({preventScroll:true});
  if(field.value)void lookup(state,field.value);
 }
 // A saving form opens in the dictionary's place, so the text stays readable while typing.
 // It is a non-modal dialog that keeps its own submit, cancel and account checks.
 function showForm(dialog,{anchor=null}={}){
  if(form){
   if(form.changed()){
    form.fields[0].focus({preventScroll:true});centerNotice('작성 중인 내용을 먼저 저장하거나 취소해 주세요.');return false;
   }
   form.panel.close();
  }
  const selection=getSelection(),host=[...document.querySelectorAll('dialog:modal')].at(-1)||document.body;
  if(!anchor&&selection.rangeCount&&!selection.isCollapsed)anchor=selection.getRangeAt(0).cloneRange();
  close();
  const fields=[...dialog.querySelectorAll('input,textarea')],before=fields.map(field=>field.value),events=new AbortController(),{signal}=events;
  const state={panel:dialog,body:dialog,anchor,host,dragged:false,box:null,identity:qaIdentity(),view:currentStudioView,fields,
   changed:()=>fields.some((field,i)=>field.value!==before[i])};
  const cancel=()=>{if(dialog.dispatchEvent(new Event('cancel',{cancelable:true})))dialog.close()};
  dialog.classList.add('studio-beside-form');
  document.addEventListener('keydown',event=>{
   if(event.key!=='Escape'||event.defaultPrevented||event.isComposing||open||!dialog.contains(document.activeElement)&&document.querySelector('dialog:modal')&&host===document.body)return;
   event.preventDefault();event.stopImmediatePropagation();cancel();
  },{capture:true,signal});
  const again=()=>place(state,true);
  addEventListener('resize',again,{signal});window.visualViewport?.addEventListener('resize',again,{signal});
  // Leaving the page closes an untouched form. Written words stay until saved or cancelled.
  const timer=setInterval(()=>{
   if(!dialog.isConnected||state.identity!==qaIdentity()||host.matches('dialog:not([open])')||state.view!==currentStudioView&&!state.changed())dialog.close();
  },400);
  dialog.addEventListener('close',()=>{clearInterval(timer);events.abort();if(form===state)form=null;dialog.remove()},{once:true});
  form=state;host.append(dialog);dialog.show();
  bindDrag(state,dialog.querySelector('h2'));place(state,true);
  return true;
 }
 return Object.freeze({show,close,chooseSpot,passageContext,showForm});
})();
function openStudioDictionary(query,options){StudioDictionary.show(query,options)}
function openBesideText(dialog,options){return StudioDictionary.showForm(dialog,options)}
