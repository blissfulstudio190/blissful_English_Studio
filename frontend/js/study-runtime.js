// Learning tools: device speech and recording; external assessment is opt-in.
const learningDialog=$('#learningToolsDialog'), learningBody=$('#learningToolsBody');
let activePractice=null,learningEpoch=0,learningMode='',speechReady=null;
var inlineStudyPanels=new Map(),activeInlineStudy=null,inlineAssessmentOwner='',inlineAssessmentPromise=null;
let floatingReader=null;
let floatingMini=null,miniCleanup=null,miniPosition=null;
const playbackDockPositions=new WeakMap();
let studyDockQueued=false,studyDockSuppressed=true,studyDockOwner='';
// Shared responsive study layout:
// Capture before a mouse click or touch moves focus away from the passage.
// Keep the selection local to this control and consume it only once.
function bindStudySelection(button,getRoots){
 let pending='';
 function read(){
  const roots=getRoots().filter(root=>root?.isConnected);
  const field=document.activeElement;
  if(roots.includes(field)&&field.matches('textarea,input')){
   return field.value.slice(field.selectionStart,field.selectionEnd).trim();
  }
  const selection=window.getSelection();
  if(!selection?.rangeCount||selection.isCollapsed)return '';
  const range=selection.getRangeAt(0);
  return roots.some(root=>root.contains(range.startContainer)&&root.contains(range.endContainer))
   ?selection.toString().trim():'';
 }
 const clear=()=>{pending=''};
 button.addEventListener('pointerdown',event=>{pending=event.button===0?read():''});
 button.addEventListener('pointercancel',clear);
 button.addEventListener('keydown',clear);
 button.addEventListener('click',()=>setTimeout(clear,0));
 return ()=>{const text=pending||read();clear();return text};
}
// Document and inline practice expose the same open state. Reader-only
// disclosures expand without acting as a pressed Shadowing button.
function paintStudyPracticeToggle(launcher,open,shadowing=true){
 const state=String(open);
 launcher.setAttribute('aria-expanded',state);
 if(shadowing)launcher.setAttribute('aria-pressed',state);
}
// Shared passage launcher: one entry for listening, recording and feedback.
// Continuous Reader playback remains an alternate mode in playback settings.
function studyPracticeControls(panel,getRoots,render,{expanded=false,shadowing=true}={}){
 const label=shadowing?'Shadowing':'Reader';
 const launcher=button(label,'secondary '+(shadowing?'study-shadow-toggle':'study-practice-toggle'));
 launcher.title=label;launcher.setAttribute('aria-label',label);launcher.setAttribute('aria-controls',panel.id);
 if(shadowing)launcher.dataset.actionIcon='practice';else launcher.replaceChildren(make('span','',label));
 const selection=bindStudySelection(launcher,getRoots);
 let mode=expanded?'Reader':'';
 function paint(){paintStudyPracticeToggle(launcher,!!mode,shadowing)}
 function change(next,selected){
  if(mode===next)return;
  const previous=mode;
  mode=next;
  if(render(next,next==='Shadowing'?(selected??selection()):'',previous)===false){mode=previous;return}
  paint();
 }
 const close=()=>change(''),startReading=()=>change('Reader'),startShadowing=selected=>change(shadowing?'Shadowing':'Reader',selected);
 launcher.onclick=()=>mode?close():startShadowing();
 paint();
 return {launcher,close,startReading,startShadowing,bindSelection:button=>bindStudySelection(button,getRoots),get mode(){return mode}};
}
function mountStudyModeAction(panel,controls,mode){
 const settings=panel.querySelector('.reader-dock-settings');
 if(!settings)return;
 const next=mode==='Reader'?'Shadowing':'Reader';
 const action=button(next,'secondary study-mode-switch',()=>{
  settings.open=false;
  if(next==='Reader')controls.startReading();else controls.startShadowing(readSelection());
  if(!action.isConnected||!action.offsetParent)controls.launcher.focus({preventScroll:true});
 });
 const readSelection=controls.bindSelection(action);
 studySettingsHost(settings).append(action);
}
// View-only typography, independent of saved rich text. Account-scoped local
// preference is shared by inline reading surfaces; no content or API writes.
// Until the member picks a size, every source keeps the size and face it already has.
function studyReadingSizeControl(roots,{label='읽기 글자 크기'}={}){
 const values=[16,18,20,22,24,28,32,34,36,40,48,56,64,72,80,96],key=()=> 'studio:reading-size-v1:'+qaIdentity();
 const element=document.createElement('label'),select=document.createElement('select');element.className='study-reading-size';element.textContent='Aa';
 element.title=label;select.setAttribute('aria-label',label);
 select.append(new Option('기본',''));
 for(const size of values){const option=new Option(size+'px',String(size));select.append(option)}
 element.append(select);
 let targets=[];
 function clear(){for(const root of targets){root.classList.remove('studio-readable-source');root.style.removeProperty('--study-reading-size')}targets=[]}
 function apply(){clear();if(!select.value)return;targets=[...new Set((roots()||[]).filter(Boolean))];for(const root of targets){root.classList.add('studio-readable-source');root.style.setProperty('--study-reading-size',select.value+'px')}}
 function refresh(){let value='';try{value=localStorage.getItem(key())||''}catch{}select.value=values.includes(Number(value))?value:'';apply()}
 select.addEventListener('change',()=>{
  const summary=select.closest('.reader-dock-settings[open]')?.querySelector(':scope > summary');
  try{if(select.value)localStorage.setItem(key(),select.value);else localStorage.removeItem(key())}catch{}apply();
  // Enlarging the expression can move the active settings below the viewport.
  // Keep the open control reachable so the member can adjust the size again.
  if(summary){const rect=summary.getBoundingClientRect();if(rect.bottom<=0||rect.top>=innerHeight)summary.scrollIntoView({block:'center',inline:'nearest'})}
 });
 return {element,refresh,clear};
}
// Portrait width, shallow landscape and focus mode.
const shallowStudyMedia=matchMedia('(orientation:landscape) and (max-height:540px) and (max-width:1100px)');
const compactStudyMedia=matchMedia('(max-width:760px), '+shallowStudyMedia.media);
const compactStudyFields=new WeakMap(),studyDisclosureState=new WeakMap(),studyDockToggles=new WeakMap();
function studyLayoutMode(node,media=compactStudyMedia){
 const focused=node.closest('.reader-focus-mode,.writing-focus,.note-fullscreen,.note-editor-focus,.studio-writing-fullscreen')||document.fullscreenElement?.contains(node);
 return focused?'focus':media.matches?'compact':'normal';
}
function studyIcon(node,kind,label){
 node.dataset.studyIcon=kind;
 if(label){node.setAttribute('aria-label',label);node.title=label}
 else if(!node.title)node.title=node.getAttribute('aria-label')||node.textContent.trim();
 return node;
}
function paintStudyFocusButton(button,active,enterLabel='집중 모드',exitLabel='집중 모드 종료'){
 const label=active?exitLabel:enterLabel;
 button.textContent=label;
 studyIcon(button,active?'minimize':'maximize',label);
 button.setAttribute('aria-pressed',String(active));
}
// Shared writing focus lifecycle for page, form and modal editors. Specialized
// Reader/Journal modes keep their own playback, scroll and annotation behavior.
const studioWritingFocusStack=new Set();
function studioWritingSurfaceVisible(surface){
 return surface.isConnected&&!surface.closest('.hidden,[hidden],details:not([open]),dialog:not([open])')&&surface.getClientRects().length>0;
}
function bindStudioWritingFocus(surface,toggle,modeClass,{onChange=()=>{}}={}){
 let active=false,observer=null,path=[];
 function ancestors(){
  const result=[];
  for(let node=surface;node&&node!==document.body;node=node.parentElement)result.push(node);
  return result;
 }
 function set(on,restoreFocus=false){
  on=!!on;
  if(on===active||on&&!studioWritingSurfaceVisible(surface))return active;
  active=on;
  surface.classList.toggle(modeClass,on);
  paintStudyFocusButton(toggle,on,'Full screen','Exit full screen');
  if(on){
   studioWritingFocusStack.add(controller);path=ancestors();
   observer=new MutationObserver(()=>{
    const current=ancestors();
    if(!studioWritingSurfaceVisible(surface)||current.length!==path.length||current.some((el,i)=>el!==path[i]))set(false);
   });
   for(const el of [...path,document.body])observer.observe(el,{attributes:true,attributeFilter:['class','hidden','open'],childList:true});
  }else{
   studioWritingFocusStack.delete(controller);observer?.disconnect();observer=null;path=[];
  }
  onChange(on);
  if(!on&&restoreFocus&&studioWritingSurfaceVisible(surface)&&toggle.isConnected)toggle.focus({preventScroll:true});
  return active;
 }
 const controller={set,get active(){return active},surface};
 toggle.dataset.studioWritingFocus='';
 toggle.onclick=()=>set(!active,true);
 paintStudyFocusButton(toggle,false,'Full screen','Exit full screen');
 if(surface.matches('form'))surface.addEventListener('reset',()=>set(false));
 if(surface.matches('dialog')){
  surface.addEventListener('close',()=>set(false));
  surface.addEventListener('cancel',event=>{if(active){event.preventDefault();set(false,true)}});
 }
 return controller;
}
document.addEventListener('keydown',event=>{
 if(event.key!=='Escape'||event.defaultPrevented||document.querySelector('dialog[open]'))return;
 const active=[...studioWritingFocusStack].reverse().find(c=>studioWritingSurfaceVisible(c.surface));
 if(active){event.preventDefault();active.set(false,true)}
});
// Treat focus as a distinct transition even if a phone is already compact.
// Restore only the disclosure state belonging to the mode we return to.
function syncStudyDisclosureMode(details,mode){
 let state=studyDisclosureState.get(details);
 if(!state){state={mode:'normal',normalOpen:details.open,beforeFocus:null};studyDisclosureState.set(details,state)}
 if(mode===state.mode)return;
 if(state.mode==='normal')state.normalOpen=details.open;
 if(mode==='focus'){
  state.beforeFocus={mode:state.mode,open:details.open};
  details.open=false;
 }else if(state.mode==='focus'&&state.beforeFocus?.mode===mode){
  details.open=state.beforeFocus.open;
 }else{
  details.open=mode==='normal'&&state.normalOpen;
 }
 if(mode!=='focus')state.beforeFocus=null;
 state.mode=mode;
}
function syncStudyEditingDisclosure(details){
 syncStudyDisclosureMode(details,studyLayoutMode(details,shallowStudyMedia));
}
function studyEditingDisclosure(details){
 details.classList.add('study-edit-disclosure');
 studyIcon(details.querySelector('summary'),'tools','편집 도구');
 syncStudyEditingDisclosure(details);
 return details;
}
function wrapStudyEditingToolbar(bar){
 const details=make('details','study-edit-disclosure');details.open=true;
 details.append(make('summary','','편집 도구'));bar.before(details);details.append(bar);
 return studyEditingDisclosure(details);
}
// Stable Reader control identity; other shared playback surfaces keep their existing labels.
const studyVoiceFieldSelector='select#readerVoice,select[aria-label="영어 음성"],select[aria-label="음성"]';
// Keep the actual controls, their values, event listeners and original DOM positions.
function studyAudioFields(row){
 const selector=studyVoiceFieldSelector+', [aria-label="속도"],[aria-label="재생 속도"],[aria-label="볼륨"],[aria-label="음량"]';
 return [...row.children].filter(el=>el.matches('label')&&el.querySelector(selector)).map(el=>{
  const anchor=document.createComment('study audio field');
  el.before(anchor);
  return {el,anchor};
 });
}
// Retain the original nodes so settings, keyboard focus and floating playback
// always control the same session. Anchors restore exact desktop order.
function studySecondaryFields(dock){
 const controls=dock.querySelectorAll('[data-study-secondary]:not([data-speech-action="stop"]),.study-dock-toggle,.reader-return-position');
 return [...controls].filter(el=>!el.closest('.reader-dock-settings')).map(el=>{
  const anchor=document.createComment('study secondary control');
  el.before(anchor);return {el,anchor};
 });
}
function moveStudyFields(fields,host,compact){
 for(const {el,anchor} of fields){
  if(compact)host.append(el);else anchor.after(el);
 }
}
function isFloatingStudyDock(dock){return floatingReader===dock&&!studyDockSuppressed}
function syncStudyDockToggle(dock){
 const toggle=studyDockToggles.get(dock);
 if(!toggle)return;
 const on=isFloatingStudyDock(dock),verb=on?'끄기':'켜기',label='플로팅 플레이어 '+verb;
 const caption=dock.classList.contains('study-compact-dock')?'플로팅 '+verb:label;
 if(toggle.textContent!==caption)toggle.textContent=caption;
 if(toggle.getAttribute('aria-label')!==label||toggle.title!==label)studyIcon(toggle,'float',label);
 if(toggle.getAttribute('aria-pressed')!==String(on))toggle.setAttribute('aria-pressed',String(on));
}
function syncCompactStudyDock(dock){
 // Shadowing Studio owns its inline settings layout; only sync the shared mini toggle.
 if(dock.querySelector('.shadow-studio-settings')){syncStudyDockToggle(dock);return}
 const settings=studyDockSettings(dock);
 let state=compactStudyFields.get(dock);
 if(!state){
  state={fields:studyAudioFields(settings.closest('.reader-dock-row')||settings.parentElement),secondary:studySecondaryFields(dock),compact:false,single:false};
  compactStudyFields.set(dock,state);
  // Reuse the same audio fields across layout changes. The document Reader,
  // Journal and PDF docks already have their own anchored settings panels.
  if(!settings.querySelector(':scope > .reader-settings-panel')&&
     dock.closest('.source-study-player,.lesson-note-speech,.source-study-material,.material-docx-preview,.teacher-material-study')){
   const panel=make('div','reader-settings-panel');
   panel.append(...settings.querySelectorAll(':scope > :not(summary)'));
   settings.classList.add('study-settings-dropdown');
   settings.append(panel);
   bindStudioDropdown(settings,panel);
  }
 }
 const mode=studyLayoutMode(dock);
 const reader=dock.matches('.document-reader-dock,.study-read-dock,.reader-shadow-dock,.journal-playback');
 const compact=reader||mode!=='normal',single=reader||mode==='focus'||shallowStudyMedia.matches;
 const fields=studySettingsHost(settings);
 dock.classList.toggle('study-compact-dock',compact);
 dock.classList.toggle('study-single-row',single);
 syncStudyDisclosureMode(settings,mode);
 if(compact!==state.compact){state.compact=compact;moveStudyFields(state.fields,fields,compact)}
 if(single!==state.single){
  state.single=single;moveStudyFields(state.secondary,fields,single);
  const preferences=fields.querySelector('.reader-settings-preferences'),toggle=studyDockToggles.get(dock);
  if(single&&preferences&&toggle)preferences.after(toggle);
 }
 syncStudyDockToggle(dock);
}
// A visible element and its normalized position survive reflow or PDF zoom.
// The binary search keeps anchor capture cheap even for long documents.
function captureStudyAnchor(pane,items,previous=null){
 if(!items.length||!pane.clientHeight)return null;
 const view=pane.getBoundingClientRect();
 const at=(index,rect)=>({node:items[index],index,y:(view.top-rect.top)/Math.max(1,rect.height),x:(view.left+view.width/2-rect.left)/Math.max(1,rect.width)});
 // During ordinary scrolling the previous visible page/paragraph usually remains visible.
 // Verify its identity and geometry before using the fast path; jumps/reflow use binary search.
 if(Number.isInteger(previous?.index)&&items[previous.index]===previous.node){
  const rect=previous.node.getBoundingClientRect();
  if(rect.top<=view.top&&rect.bottom>view.top)return at(previous.index,rect);
 }
 let lo=0,hi=items.length;
 while(lo<hi){const mid=(lo+hi)>>1;if(items[mid].getBoundingClientRect().bottom<=view.top)lo=mid+1;else hi=mid}
 const index=Math.min(lo,items.length-1);
 return at(index,items[index].getBoundingClientRect());
}
function restoreStudyAnchor(pane,anchor,horizontal=false){
 if(!anchor?.node.isConnected||!pane.contains(anchor.node)||!pane.clientHeight)return;
 const view=pane.getBoundingClientRect(),rect=anchor.node.getBoundingClientRect();
 const dy=rect.top+anchor.y*rect.height-view.top,dx=horizontal?rect.left+anchor.x*rect.width-view.left-view.width/2:0;
 studyScrollInstant(pane,dx,dy);
}
// One position manager for document Reader, inline Reader and Shadowing.
function createPlaybackDockPosition(dock,handle,visible,changed=()=>{}){
 let drag=null;
 function reset(){for(const key of ['left','top','bottom','transform'])dock.style.removeProperty(key);delete dock.dataset.moved;}
 function move(x,y){if(!visible()||!Number.isFinite(x)||!Number.isFinite(y))return;const b=dock.getBoundingClientRect();dock.style.left=Math.max(8,Math.min(x,innerWidth-b.width-8))+'px';dock.style.top=Math.max(8,Math.min(y,innerHeight-b.height-8))+'px';dock.style.bottom='auto';dock.style.transform='none';dock.dataset.moved='1';}
 function reclamp(){if(dock.dataset.moved&&visible()){const b=dock.getBoundingClientRect();move(b.left,b.top)}}
 handle.addEventListener('pointerdown',e=>{if(e.button!==0||!visible())return;const b=dock.getBoundingClientRect();drag={x:e.clientX-b.left,y:e.clientY-b.top};handle.setPointerCapture(e.pointerId);e.preventDefault()});
 handle.addEventListener('pointermove',e=>{if(drag)move(e.clientX-drag.x,e.clientY-drag.y)});
 for(const evt of ['pointerup','pointercancel','lostpointercapture'])handle.addEventListener(evt,()=>{if(drag){drag=null;changed()}});
 handle.addEventListener('keydown',e=>{if(!visible()||!['ArrowLeft','ArrowRight','ArrowUp','ArrowDown','Home'].includes(e.key))return;e.preventDefault();if(e.key==='Home')reset();else{const b=dock.getBoundingClientRect(),step=e.shiftKey?48:12;move(b.left+((e.key==='ArrowRight')-(e.key==='ArrowLeft'))*step,b.top+((e.key==='ArrowDown')-(e.key==='ArrowUp'))*step)}changed()});
 const position={reset,move,reclamp};playbackDockPositions.set(dock,position);return position;
}
// Original controls stay inline. The floating view forwards to the same controls
// rather than moving DOM nodes or starting a second audio/recording session.
function makeStudyMini(source){
 const mini=make('div','reader-control-dock reader-dock-active study-mini-dock'+(source.classList.contains('shadow-control-dock')?' shadow-control-dock':source.classList.contains('document-reader-dock')?' document-mini-dock':''));
 mini.setAttribute('role','region');mini.setAttribute('aria-label','Floating playback controls');
 const header=make('div','reader-dock-row'),title=make('span','reader-dock-title',source.dataset.studyTitle||'Reader'),handle=button('↕','secondary reader-drag-handle',()=>{});
 handle.setAttribute('aria-label','재생 컨트롤 이동');handle.title='드래그 또는 방향키로 이동';
 const position=createPlaybackDockPosition(mini,handle,()=>mini.isConnected,()=>{const b=mini.getBoundingClientRect();miniPosition=mini.dataset.moved?{left:b.left,top:b.top}:null});
 const mode=make('select','reader-switch-mode');mode.setAttribute('aria-label','Choose Reader or Shadowing controls');mode.hidden=true;mode.onchange=()=>chooseStudyDock(Number(mode.value));
 const reset=button('↺','secondary reader-reset-position',()=>{position.reset();miniPosition=null});reset.setAttribute('aria-label','재생 컨트롤 위치 초기화');
 const close=button('×','secondary reader-unpin',()=>closeStudyDock(source));close.setAttribute('aria-label','재생 컨트롤 고정 해제');close.title='미니 컨트롤 닫기';
 header.append(handle,title,mode,reset,close);const actions=make('div','learning-actions mini-transport'),settings=make('div','mini-settings'),progress=make('div','mini-progress');mini.append(header,actions,settings,progress);
 const settingsToggle=button('⚙','secondary mini-settings-toggle',()=>{settings.hidden=!settings.hidden;settingsToggle.setAttribute('aria-expanded',String(!settings.hidden));position.reclamp()});
 settingsToggle.setAttribute('aria-label','플로팅 플레이어 설정');settingsToggle.setAttribute('aria-expanded','false');settings.hidden=true;header.insertBefore(settingsToggle,reset);
 const pairs=[];
 function proxy(el,host){
  const copy=el.cloneNode(true);for(const node of [copy,...copy.querySelectorAll('[id]')])node.removeAttribute('id');copy.removeAttribute('name');copy.removeAttribute('form');copy.removeAttribute('autofocus');copy.removeAttribute('aria-controls');
  if(copy.tagName==='BUTTON'){copy.type='button';copy.onclick=()=>{if(source.isConnected&&!el.disabled)el.click();sync()}}
  else for(const evt of ['input','change'])copy.addEventListener(evt,()=>{if(!source.isConnected||el.disabled)return;el.value=copy.value;el.dispatchEvent(new Event(evt,{bubbles:true}));sync()});
  host.append(copy);pairs.push([el,copy]);
 }
 for(const el of source.querySelectorAll('.learning-actions button,.practice-step-stop,.reader-transport button,.reader-dock-settings [data-study-secondary],.reader-dock-settings [data-speech-action]')){
  if(el.closest('.diary-recording-actions')||el.matches('.reader-drag-handle,.reader-reset-position,.reader-unpin,.reader-minimize'))continue;
  proxy(el,source.classList.contains('document-reader-dock')&&el.hasAttribute('data-study-secondary')?settings:actions);
 }
 const speed=[...source.querySelectorAll('select,input[type=range]')].find(el=>/속도|speed/i.test((el.getAttribute('aria-label')||'')+' '+(el.closest('label')?.textContent||'')+' '+el.id));
 if(speed){const label=make('label','','속도');settings.append(label);proxy(speed,label)}
 const voice=source.querySelector(studyVoiceFieldSelector);if(voice){const label=make('label','','음성');settings.append(label);proxy(voice,label)}
 for(const skip of source.querySelectorAll('.diary-seek button'))proxy(skip,actions);
 // The page controls live on the document toolbar, which can move outside the dock.
 if(source.classList.contains('document-reader-dock')){
  const nav=source.closest('#teacherReaderPage')?.querySelector('.reader-page-stepper:not([hidden])');
  if(nav)for(const control of nav.querySelectorAll('button'))proxy(control,settings);
 }
 const returnPosition=source.querySelector('.reader-return-position');if(returnPosition)proxy(returnPosition,settings);
 const followPosition=source.querySelector('.reader-follow-position')||(source.classList.contains('document-reader-dock')?source.closest('#teacherReaderPage')?.querySelector('.reader-follow-position'):null);
 if(followPosition&&!pairs.some(([el])=>el===followPosition))proxy(followPosition,actions);
 const seek=source.querySelector('.diary-seek input,.reader-progress input');
 if(seek)proxy(seek,progress);
 const clock=source.querySelector('.diary-seek span,.reader-progress > span'),time=make('span','mini-clock');if(clock)progress.append(time);
 settingsToggle.hidden=!settings.childElementCount;
 const audio=source.querySelector('audio');let audioButton=null;
 if(audio){audioButton=button('녹음 듣기','secondary',()=>{if(audio.paused){const p=audio.play();p?.catch(()=>{})}else audio.pause();sync()});actions.append(audioButton)}
 function sync(){
  if(!mini.isConnected)return;
  for(const [el,copy] of pairs){
   if(copy.disabled!==el.disabled)copy.disabled=el.disabled;
   if(copy.hidden!==el.hidden)copy.hidden=el.hidden;
   for(const attr of ['aria-label','title','data-recording','data-speech-action','data-playback-state','data-study-icon','aria-pressed','min','max','step']){const value=el.getAttribute(attr);if(copy.getAttribute(attr)!==value){if(value===null)copy.removeAttribute(attr);else copy.setAttribute(attr,value)}}
   if(copy.tagName==='BUTTON'){if(copy.innerHTML!==el.innerHTML)copy.innerHTML=el.innerHTML;if(copy.className!==el.className)copy.className=el.className;}
   else {if(copy.tagName==='SELECT'&&copy.innerHTML!==el.innerHTML)copy.innerHTML=el.innerHTML;if(copy.value!==el.value&&document.activeElement!==copy)copy.value=el.value;}
  }
  if(clock&&time.textContent!==clock.textContent)time.textContent=clock.textContent;
  if(audioButton){const label=audio.paused?'녹음 듣기':'녹음 일시정지';if(audioButton.textContent!==label)audioButton.textContent=label;audioButton.hidden=audio.hidden||!audio.getAttribute('src')}
 }
 (source.closest('dialog:modal')||document.body).append(mini);
 if(miniPosition)position.move(miniPosition.left,miniPosition.top);
 // Tools that stick to the bottom of a page rest above the player's default place.
 const room=typeof ResizeObserver==='function'?new ResizeObserver(()=>{
  if(mini.isConnected&&!mini.dataset.moved)document.documentElement.style.setProperty('--study-mini-space',Math.ceil(innerHeight-mini.getBoundingClientRect().top)+4+'px');
 }):null;
 room?.observe(mini);
 const stopSync=startStudyMiniSync(sync,()=>mini.isConnected);
 miniCleanup=()=>{room?.disconnect();stopSync()};return mini;
}
window.addEventListener('resize',()=>{if(floatingMini)playbackDockPositions.get(floatingMini)?.reclamp();queueStudyDockRefresh()});
function startStudyMiniSync(sync,connected){
 let timer=null;
 function stop(){if(timer!==null){clearInterval(timer);timer=null}}
 function refresh(){
  stop();if(document.hidden||!connected())return;
  sync();timer=setInterval(()=>{if(!connected()||document.hidden)stop();else sync()},120);
 }
 document.addEventListener('visibilitychange',refresh);refresh();
 return ()=>{stop();document.removeEventListener('visibilitychange',refresh)};
}
function undockReader(dock=floatingReader){
 if(!dock||floatingReader!==dock)return;
 miniCleanup?.();miniCleanup=null;floatingMini?.remove();floatingMini=null;floatingReader=null;
 // A suspended dock may no longer be in the next visible layout pass.
 syncStudyDockToggle(dock);
}
function syncStudyDockOwner(){
 const identity=qaIdentity();if(identity===studyDockOwner)return;
 undockReader();studyDockOwner=identity;studyDockSuppressed=true;miniPosition=null;
 // The floating view is opt-in. Only an explicit previous enable may restore it.
 try{studyDockSuppressed=localStorage.getItem('blissful-study-dock-hidden:'+identity)!=='0'}catch{}
}
function dockReader(dock,explicit=false){
 if(!dock?.isConnected)return;
 syncStudyDockOwner();
 if(explicit)setStudyDockSuppressed(false);
 if(studyDockSuppressed)return;
 offerStudyDock(dock);
 if(floatingReader!==dock){
  undockReader();floatingReader=dock;floatingMini=makeStudyMini(dock);
  syncStudyDockToggle(dock);
 }
}
function setStudyDockSuppressed(value){studyDockSuppressed=value;try{localStorage.setItem('blissful-study-dock-hidden:'+qaIdentity(),value?'1':'0')}catch{}queueStudyDockRefresh()}
function closeStudyDock(source){setStudyDockSuppressed(true);const panel=[...inlineStudyPanels.keys()].find(p=>p.contains(source));if(panel){inlineStudyPanels.get(panel)?.suspend();if(activeInlineStudy===panel)activeInlineStudy=null}else if(activePractice?.suspend)activePractice.suspend();else if(activePractice){activePractice.dispose();activePractice=null}undockReader(source)}
function visibleStudyDocks(){
 const modal=[...document.querySelectorAll('dialog:modal')].at(-1),identity=qaIdentity();
 return [...document.querySelectorAll('.reader-control-dock')].filter(d=>identity&&studyDockToggles.has(d)&&d.dataset.studyOwner===identity&&d.isConnected&&!d.closest('.hidden,[hidden],dialog:not([open]),details:not([open])')&&(!modal||modal.contains(d))&&d.getClientRects().length);
}
function refreshStudyDockChooser(candidates=visibleStudyDocks()){
 const dock=floatingMini;if(!dock?.isConnected)return;const select=dock.querySelector('.reader-switch-mode');if(!select)return;
 const names=candidates.map((d,i)=>({value:String(i),label:d.dataset.studyTitle||'Reader'})),key=JSON.stringify(names);
 if(select.dataset.options!==key){select.replaceChildren(...names.map(({value,label})=>new Option(label,value)));select.dataset.options=key}
 const hide=candidates.length<2;if(select.hidden!==hide)select.hidden=hide;const value=String(candidates.indexOf(floatingReader));if(select.value!==value)select.value=value;
}
function refreshStudyDock(){
 studyDockQueued=false;for(const details of document.querySelectorAll('.study-edit-disclosure'))syncStudyEditingDisclosure(details);syncStudyDockOwner();const page=typeof currentStudioView==='undefined'?'':currentStudioView,modal=[...document.querySelectorAll('dialog:modal')].at(-1)||null;
 const candidates=visibleStudyDocks();
 if(floatingReader&&!candidates.includes(floatingReader)){
  const previous=floatingReader;if(typeof inlineStudyPanels!=='undefined'&&typeof activeInlineStudy!=='undefined'&&activeInlineStudy?.contains(previous)){inlineStudyPanels.get(activeInlineStudy)?.suspend();activeInlineStudy=null}undockReader(previous);
 }
 if(!floatingReader&&!studyDockSuppressed&&!modal){const defaultDock=page==='teacherReaderPage'?candidates.find(d=>d.classList.contains('document-reader-dock')):page==='studentJournalPage'?candidates.find(d=>d.closest('.diary-reading-section')):null;if(defaultDock)dockReader(defaultDock);}
 for(const candidate of candidates)syncCompactStudyDock(candidate);
 refreshStudyDockChooser(candidates);
}
function queueStudyDockRefresh(){if(!studyDockQueued){studyDockQueued=true;requestAnimationFrame(refreshStudyDock)}}
// Keep popover tools beside the disclosure which opened them, clamped to
// the actual containing toolbar instead of the opposite end of the page.
function anchorStudyDisclosure(details,panel,{viewport=false}={}){
 let queued=false;
 function place(){
  queued=false;
  if(!details.open||!details.isConnected||!panel.offsetParent)return;
  const trigger=details.querySelector(':scope > summary').getBoundingClientRect();
  const host=panel.offsetParent,box=host.getBoundingClientRect();
  const originX=box.left+host.clientLeft,originY=box.top+host.clientTop;
  const gutter=8,viewportWidth=document.documentElement.clientWidth;
  // Reader playback settings may overhang the dock, but never the viewport.
  // Document tools retain their existing toolbar-contained positioning.
  if(viewport)panel.style.setProperty('--study-panel-max-width',Math.max(0,viewportWidth-2*gutter)+'px');
  else panel.style.setProperty('--study-panel-left','0px');
  const width=panel.getBoundingClientRect().width;
  const left=viewport?Math.max(gutter,Math.min(trigger.left,viewportWidth-gutter-width))-originX:Math.max(0,Math.min(trigger.left-originX,host.clientWidth-width));
  const top=trigger.bottom-originY+3;
  panel.style.setProperty('--study-panel-left',left+'px');
  panel.style.setProperty('--study-panel-top',top+'px');
 }
 function schedule(){if(details.open&&!queued){queued=true;requestAnimationFrame(place)}}
 // Native toggle is queued and may be coalesced across a quick close/reopen.
 // Re-anchor playback settings before the first paint at the new viewport size.
 if(viewport){
  new MutationObserver(()=>{
   if(details.open)place();
   else for(const key of ['left','top','max-width'])panel.style.removeProperty('--study-panel-'+key);
  }).observe(details,{attributes:true,attributeFilter:['open']});
 }
 details.addEventListener('toggle',place,true);
 if(typeof ResizeObserver==='function'){const observer=new ResizeObserver(schedule);observer.observe(panel);observer.observe(details.querySelector(':scope > summary'));}
 window.addEventListener('resize',schedule,{passive:true});
}
function studyDockSettings(dock,host=dock.querySelector('.reader-dock-row,.reader-toolbar')||dock){
 let settings=dock.querySelector('.reader-dock-settings');
 if(!settings){
  settings=make('details','reader-dock-settings');settings.append(studyIcon(make('summary','','재생 설정'),dock.matches('.study-read-dock')?'settings':'chevron-down','재생 설정'));
  if(dock.matches('.document-reader-dock,.reader-shadow-dock')){const panel=make('div','reader-settings-panel'+(dock.classList.contains('reader-shadow-dock')?' reader-shadow-settings-panel':''));settings.append(panel);anchorStudyDisclosure(settings,panel,{viewport:true})}
  host.append(settings);
 }
 return settings;
}
function studySettingsHost(settings){return settings.querySelector(':scope > .reader-settings-panel')||settings}
// Keep native inputs and listeners in place; each icon opens only its own field.
function studySettingsField(host,field,kind,label,readValue){
 const details=make('details','reader-setting-field'),summary=studyIcon(make('summary','',label),kind,label);
 const value=make('span','reader-setting-value');if(readValue)summary.append(value);
 details.append(summary,field);host.append(details);
 function refresh(){if(readValue)value.textContent=readValue();}
 field.addEventListener('input',refresh);field.addEventListener('change',refresh);refresh();
 details.addEventListener('toggle',()=>{if(details.open)for(const sibling of host.querySelectorAll(':scope > .reader-setting-field[open]'))if(sibling!==details)sibling.open=false});
 return {details,refresh};
}
// Journal and PDF players sit beside their sources. Keep native
// disclosures in the toolbar and move only the settings fields out of flow.
function prepareSourcePlayback(dock,settings){
 dock.classList.add('journal-playback');
 const summary=settings.querySelector('summary'),panel=make('div','reader-settings-panel');
 // Both sizes of the Reader use the same settings icon; Shadowing keeps its caption.
 if(!dock.matches('.study-read-dock')){
  summary.dataset.studyIcon='chevron-down';
  const label=make('span','','설정');
  label.prepend(make('span','journal-playback-prefix','재생 '));
  summary.replaceChildren(label);
 }
 panel.append(...settings.querySelectorAll(':scope > :not(summary)'));
 settings.append(panel);
 bindStudioDropdown(settings,panel,{dock});
}
function offerStudyDock(dock){
 if(!dock)return;
 if(!studyDockToggles.has(dock)){
  const inlineSettings=dock.querySelector('.shadow-studio-settings'),settings=inlineSettings||studyDockSettings(dock),toggle=button('','secondary study-dock-toggle',()=>{
   if(isFloatingStudyDock(dock))closeStudyDock(dock);else dockReader(dock,true);
  });
  studyDockToggles.set(dock,toggle);
  if(dock.closest('.journal-lesson,.pdf-study-reading'))prepareSourcePlayback(dock,settings);
  if(inlineSettings)inlineSettings.querySelector('.shadow-studio-settings-fields').append(toggle);else settings.before(toggle);
  const row=settings.parentElement,size=row.querySelector(':scope > .study-reading-size');
  if(size&&row.matches('.reader-dock-row')&&!dock.matches('.journal-playback')){
   const group=make('div','study-dock-end');
   // Reading size belongs to the same native settings disclosure as voice
   // and speed; keep the actual control and its account-local preference.
   size.before(group);group.append(toggle,settings);
   studySettingsHost(settings).append(size);
  }
  // As in the full Reader, the return target sits directly before the settings.
  const target=row.querySelector(':scope > .reader-follow-position');
  if(target)settings.before(target);
  // The numbered practice steps keep optional tools in playback settings.
  if(dock.matches('.practice-steps'))studySettingsHost(settings).append(toggle);
  syncCompactStudyDock(dock);
  dock.addEventListener('click',e=>{const target=e.target.closest('.learning-actions button,.reader-transport button,.reader-dock-settings [data-speech-action],.reader-dock-settings [data-study-secondary]');if(target&&!target.disabled&&dock.isConnected&&visibleStudyDocks().includes(dock))dockReader(dock)});
 }
 const owner=qaIdentity();if(dock.dataset.studyOwner!==owner)dock.dataset.studyOwner=owner;queueStudyDockRefresh();
}
function chooseStudyDock(index){
 const target=visibleStudyDocks()[index];if(!target||target===floatingReader)return;
 const previous=floatingMini,position=previous?.dataset.moved?previous.getBoundingClientRect():null;
 const panel=typeof inlineStudyPanels==='undefined'?null:[...inlineStudyPanels.keys()].find(p=>p.contains(target));
 if(panel&&!activateInlineStudy(panel))return;dockReader(target);if(position&&floatingMini)playbackDockPositions.get(floatingMini)?.move(position.left,position.top);refreshStudyDockChooser()
}
compactStudyMedia.addEventListener('change',queueStudyDockRefresh);shallowStudyMedia.addEventListener('change',queueStudyDockRefresh);document.addEventListener('fullscreenchange',queueStudyDockRefresh);
document.addEventListener('toggle',queueStudyDockRefresh,true);
function studyDockMutationAffectsLayout(record){
 // The mini is a projection of controls, never an independent offered dock.
 if(record.target.closest?.('.study-mini-dock'))return false;
 if(record.type==='childList')return [...record.addedNodes,...record.removedNodes].some(n=>n.nodeType===1&&!n.matches('.study-mini-dock'));
 if(record.attributeName==='class'&&record.target.matches('.reader-pdf-word,.reader-original-word,[data-offset],[data-study-spoken-word],.speech-word,.speech-original-active'))return false;
 return true;
}
const studyDockVisibilityObserver=new MutationObserver(records=>{
 // Word highlighting changes classes many times per second, but never
 // changes dock ownership or visibility. Skip those high-frequency updates.
 if(records.some(studyDockMutationAffectsLayout))queueStudyDockRefresh();
});
studyDockVisibilityObserver.observe(document.body,{subtree:true,childList:true,attributes:true,attributeFilter:['hidden','class','open']});
window.visualViewport?.addEventListener('resize',()=>{if(floatingMini)playbackDockPositions.get(floatingMini)?.reclamp()});
function buildStudyDock(title,actions,speedLabel,settingsNodes,extras=[]){
 const dock=make('div','reader-control-dock'+(title==='Reader'?' study-read-dock':'')),row=make('div','reader-dock-row'),name=make('span','reader-dock-title',title);
 dock.setAttribute('role','region');dock.setAttribute('aria-label',title+' playback controls');dock.dataset.studyTitle=title;
 row.append(name,actions);if(speedLabel)row.append(speedLabel);
 dock.append(row,...extras);
 studySettingsHost(studyDockSettings(dock,row)).append(...settingsNodes);
 return dock;
}


// Keep the current/nearby PDF pages; discard decoded images and large overlays
// only well outside the viewport. Callers preserve the page's aspect ratio.
function pruneDistantPdfPages(pane, figures, protectedPage, isRendered, release, limit=6){
 const rendered=Array.from(figures).filter(isRendered);
 if(rendered.length<=limit)return;
 const view=pane.getBoundingClientRect(),margin=Math.max(pane.clientHeight*2,600);
 const candidates=rendered.filter(node=>node!==protectedPage).map(node=>{
  const rect=node.getBoundingClientRect();
  return {node,distance:Math.max(view.top-rect.bottom,rect.top-view.bottom,0)};
 }).filter(item=>item.distance>margin).sort((a,b)=>b.distance-a.distance);
 for(const item of candidates.slice(0,Math.max(0,rendered.length-limit)))release(item.node);
}
