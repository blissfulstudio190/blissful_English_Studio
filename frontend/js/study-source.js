// Shared text segmentation and non-destructive highlighting for study surfaces.
function englishChunkRanges(text){
 const source=String(text||''),out=[];let start=0;
 function append(end){const raw=source.slice(start,end),value=raw.trim();if(value&&/[A-Za-z]/.test(value)&&!/[가-힣]/.test(value))out.push({text:value,start:start+raw.indexOf(value)});}
 for(const m of source.matchAll(/(?<=[.!?])\s+|\n+/g)){append(m.index);start=m.index+m[0].length}
 append(source.length);return out;
}
function englishChunks(text){return englishChunkRanges(text).map(r=>r.text)}
// Preserve the exact document coordinates, including repeated sentences and non-ASCII text.
function documentShadowRanges(text,start=0,end=String(text||'').length){
 const source=String(text||'');start=Math.max(0,Math.min(source.length,start));end=Math.max(start,Math.min(source.length,end));
 return englishChunkRanges(source.slice(start,end)).flatMap(chunk=>speechSlices(chunk.text,150,28).map(part=>({text:part.text,start:start+chunk.start+part.start})));
}
function speechSegments(text,maxChars=150,maxWords=32){const words=String(text||'').trim().split(/\s+/).filter(Boolean),out=[];let part=[];for(const w of words){if(part.length&&(part.length>=maxWords||part.join(' ').length+1+w.length>maxChars)){out.push(part.join(' '));part=[]}if(w.length>maxChars){if(part.length){out.push(part.join(' '));part=[]}for(let i=0;i<w.length;i+=maxChars)out.push(w.slice(i,i+maxChars));}else part.push(w)}if(part.length)out.push(part.join(' '));return out}
function practiceUnits(text,examples,paragraphMode){if(!paragraphMode)return [...new Set([...englishChunks(text),...examples.flatMap(englishChunks)])].map((text,i)=>({text,label:text.length>90?text.slice(0,90)+'…':text}));const paragraphs=String(text||'').split(/\r?\n\s*\r?\n|\r?\n/).map(t=>t.trim()).filter(Boolean),units=[];paragraphs.forEach((p,i)=>{if(!/[A-Za-z]/.test(p)||/[가-힣]/.test(p))return;const parts=speechSegments(p,500,45);parts.forEach((text,j)=>units.push({text,label:'문단 '+(i+1)+(parts.length>1?' · '+(j+1)+'/'+parts.length:'')+' — '+text.slice(0,65)+(text.length>65?'…':'')}))});return units}
// A cancellable queue: on browsers without word boundary events, resume at the current short segment.
// Keep the spoken text and the original display text in the same UTF-16 coordinate system.
function speechSlices(...args){return StudioSpeechEngine.speechSlices(...args)}
function naturalSpeechSlices(...args){return StudioSpeechEngine.naturalSpeechSlices(...args)}
// First word ending after a UTF-16 offset. Seeking in whitespace moves
// forward, while highlighting must leave the gap unpainted.
function studyWordAt(words,pos,seek=false){
 let lo=0,hi=words.length;
 while(lo<hi){
  const mid=(lo+hi)>>1;
  if(words[mid].end<=pos)lo=mid+1;
  else hi=mid;
 }
 const word=words[lo];
 return seek||word?.start<=pos?word:undefined;
}
// Shared reading-viewport geometry. A word is visible only within the
// scrolling surface, clipped ancestors, visual viewport and playback chrome.
function studyFollowElement(target){return target?.nodeType===1?target:target?.startContainer?.parentElement}
function isStudyPlaybackActive(state){return state==='playing'||state==='paused'}
function studyScrollableAxes(node){
 const style=getComputedStyle(node),scrollable=/^(auto|scroll|overlay)$/;
 return {x:node.scrollWidth>node.clientWidth+1&&scrollable.test(style.overflowX),y:node.scrollHeight>node.clientHeight+1&&scrollable.test(style.overflowY)};
}
function studyFollowPanes(element){
 const root=document.scrollingElement||document.documentElement;let x=null,y=null;
 for(let node=element;node&&node!==document.body&&node!==root&&(!x||!y);node=node.parentElement){
  const axes=studyScrollableAxes(node);
  if(!x&&axes.x)x=node;
  if(!y&&axes.y)y=node;
 }
 return {x:x||root,y:y||root};
}
function studyFollowPane(element,axis='Y'){
 const root=document.scrollingElement||document.documentElement;
 for(let node=element;node&&node!==document.body&&node!==root;node=node.parentElement){
  if(studyScrollableAxes(node)[axis==='Y'?'y':'x'])return node;
 }
 return root;
}
function studyReadingBounds(pane){
 const viewport=window.visualViewport;
 let top=viewport?.offsetTop||0,left=viewport?.offsetLeft||0,bottom=top+(viewport?.height||innerHeight),right=left+(viewport?.width||innerWidth);
 // Clips inside the scrolling pane (PDF word/overlay, for example) travel with
 // the target. Only the pane and its outer ancestors bound the destination.
 for(let node=pane;node&&node!==document.body&&node!==document.documentElement;node=node.parentElement){
  const style=getComputedStyle(node),clipY=node===pane||/^(auto|scroll|hidden|clip|overlay)$/.test(style.overflowY),clipX=node===pane||/^(auto|scroll|hidden|clip|overlay)$/.test(style.overflowX);
  if(clipY||clipX){
   const r=node.getBoundingClientRect();
   if(clipY){top=Math.max(top,r.top+node.clientTop);bottom=Math.min(bottom,r.top+node.clientTop+node.clientHeight)}
   if(clipX){left=Math.max(left,r.left+node.clientLeft);right=Math.min(right,r.left+node.clientLeft+node.clientWidth)}
  }
 }
 return {top,left,bottom,right};
}
// Split vertical reading space at any overlay that crosses the word's
// horizontal position, choosing the nearest sufficiently tall clear segment.
function studyClearReadingBand(bounds,rect,overlays,scrollRange={min:-Infinity,max:Infinity}){
 let bands=[[bounds.top,bounds.bottom]];
 for(const overlay of overlays){
  if(overlay.right<=rect.left||overlay.left>=rect.right)continue;
  bands=bands.flatMap(([start,end])=>{
   if(overlay.bottom<=start||overlay.top>=end)return [[start,end]];
   const parts=[];
   if(overlay.top>start)parts.push([start,Math.min(end,overlay.top)]);
   if(overlay.bottom<end)parts.push([Math.max(start,overlay.bottom),end]);
   return parts;
  });
 }
 const minimum=Math.max(rect.height+8,24);
 const viable=bands.filter(([a,b])=>b-a>=minimum&&Math.max(rect.bottom-b,scrollRange.min)<=Math.min(rect.top-a,scrollRange.max));
 if(!viable.length)return null;
 const center=(rect.top+rect.bottom)/2;
 const distance=([a,b])=>center<a?a-center:center>b?center-b:0;
 const [top,bottom]=viable.sort((a,b)=>distance(a)-distance(b)||(b[1]-b[0])-(a[1]-a[0]))[0];
 return {...bounds,top,bottom};
}
function studyReadingOverlays(element){
 const overlays=[];
 for(const chrome of document.querySelectorAll('body>header,#mobileNav,.reader-control-dock,.reader-settings-panel,.reader-mobile-tools[open]>.reader-mobile-tool-fields')){
  if(chrome.contains(element)||!chrome.getClientRects().length)continue;
  const position=getComputedStyle(chrome).position;
  if(position!=='fixed'&&position!=='sticky'&&position!=='absolute')continue;
  const rect=chrome.getBoundingClientRect();
  if(rect.width>0&&rect.height>0)overlays.push(rect);
 }
 return overlays;
}
function studyScrollRange(position,extent,viewport){
 return {min:-position,max:Math.max(0,extent-viewport-position)};
}
function studyPaneScrollRange(pane,axis){
 return axis==='x'?studyScrollRange(pane.scrollLeft,pane.scrollWidth,pane.clientWidth):studyScrollRange(pane.scrollTop,pane.scrollHeight,pane.clientHeight);
}
// Use the same one-pixel rounding tolerance for resuming follow and moving
// the viewport. A visible word needs no extra padding at the reading edges.
function studyWordFitsWidth(bounds,rect){
 return rect.left>=bounds.left-1&&rect.right<=bounds.right+1;
}
function studyWordFitsHeight(bounds,rect,overlays){
 return rect.top>=bounds.top-1&&rect.bottom<=bounds.bottom+1&&
  !overlays.some(o=>o.left<rect.right&&o.right>rect.left&&o.top<rect.bottom&&o.bottom>rect.top);
}
function studyHorizontalScrollDelta(bounds,rect,horizontal){
 if(studyWordFitsWidth(bounds,rect))return 0;
 const clamp=(value,range)=>Math.max(range.min,Math.min(range.max,value));
 const desired=rect.left-bounds.left-(bounds.right-bounds.left)*.2;
 const fitting={min:Math.max(horizontal.min,rect.right-bounds.right),max:Math.min(horizontal.max,rect.left-bounds.left)};
 return fitting.min<=fitting.max?clamp(desired,fitting):clamp(desired,horizontal);
}
function studyReadingScrollDelta(bounds,rect,overlays,vertical,horizontal,{force=false}={}){
 const clamp=(value,range)=>Math.max(range.min,Math.min(range.max,value));
 const dx=studyHorizontalScrollDelta(bounds,rect,horizontal);
 // Test overlays at the word's destination rather than its offscreen position.
 const projected={...rect,left:rect.left-dx,right:rect.right-dx};
 // Test visibility before choosing a destination. Even a narrow strip beside
 // the dock can already fit the word exactly where the reader placed it.
 if(!force&&studyWordFitsHeight(bounds,projected,overlays))return {dx,dy:0};
 const band=studyClearReadingBand(bounds,projected,overlays,vertical);
 if(!band)return {dx:0,dy:0};
 const height=band.bottom-band.top;
 const dy=clamp(rect.top-band.top-height*.28,{min:Math.max(vertical.min,rect.bottom-band.bottom),max:Math.min(vertical.max,rect.top-band.top)});
 return {dx,dy};
}
function studyReadingGeometry(target,pane=null){
 const element=studyFollowElement(target);if(!element?.isConnected)return null;
 pane=pane||studyFollowPane(element);
 const bounds=studyReadingBounds(pane),rect=studyTargetRect(target);
 if(!rect.width||!rect.height||bounds.bottom<=bounds.top||bounds.right<=bounds.left)return null;
 return {pane,bounds,rect,overlays:studyReadingOverlays(element)};
}
function studyTargetRect(target){
 const first=target.nodeType===1?null:target.getClientRects?.()?.[0];
 const {top,bottom,left,right,width,height}=first||target.getBoundingClientRect();
 return {top,bottom,left,right,width,height};
}
function studyReadingTargetVisible(target,pane=null){
 const geometry=studyReadingGeometry(target,pane);if(!geometry)return false;
 const {bounds,rect,overlays}=geometry;
 return studyWordFitsWidth(bounds,rect)&&studyWordFitsHeight(bounds,rect,overlays);
}
function studyScrollInstant(pane,dx,dy){
 if(!dx&&!dy)return false;
 const left=pane.scrollLeft+dx,top=pane.scrollTop+dy;
 // A global smooth-scroll style must not delay a spoken-word jump.
 if(pane.scrollTo)pane.scrollTo({left,top,behavior:'instant'});
 else{pane.scrollLeft=left;pane.scrollTop=top}
 return true;
}
function studyScrollWithinReadingPane(target,pane,force){
 const element=studyFollowElement(target);if(!element?.isConnected)return false;
 // Landscape's original document can grow with the page: its PDF pane has
 // overflow:auto but no vertical scroll range. Resolve each real scroll axis
 // at the time of the word event, rather than assuming a fixed inner pane.
 const {y:verticalPane,x:horizontalPane}=studyFollowPanes(pane||element);
 let geometry=studyReadingGeometry(target,verticalPane);
 if(verticalPane!==document.scrollingElement&&
    (!geometry||geometry.bounds.bottom-geometry.bounds.top<Math.min(24,geometry.rect.height+8)&&
     (force||!studyWordFitsHeight(geometry.bounds,geometry.rect,geometry.overlays)))){
  verticalPane.scrollIntoView?.({block:'nearest',inline:'nearest',behavior:'instant'});
  geometry=studyReadingGeometry(target,verticalPane);
 }
 if(!geometry)return false;
 // Zoomed PDFs can scroll horizontally inside the pane while the page itself
 // scrolls vertically. Compute horizontal bounds for that distinct scroller.
 const xBounds=horizontalPane===verticalPane?geometry.bounds:studyReadingBounds(horizontalPane);
 const dx=studyHorizontalScrollDelta(xBounds,geometry.rect,studyPaneScrollRange(horizontalPane,'x'));
 if(dx){studyScrollInstant(horizontalPane,dx,0);geometry=studyReadingGeometry(target,verticalPane)||geometry}
 const {bounds,rect,overlays}=geometry;
 // Returning to an unloaded PDF page uses its top edge, not its entire height.
 if(force&&rect.height>bounds.bottom-bounds.top){rect.height=Math.min(16,bounds.bottom-bounds.top);rect.bottom=rect.top+rect.height}
 const {dy}=studyReadingScrollDelta(bounds,rect,overlays,studyPaneScrollRange(verticalPane,'y'),{min:0,max:0},{force});
 if(dy)studyScrollInstant(verticalPane,0,dy);
 return !!(dy||dx);
}
// A nested scroll pane may be partly outside the viewport, making its word
// impossible to reveal by changing its own scrollTop alone. Reveal the word
// in each actual scrolling ancestor, from the document surface to the page.
// Use the precise range geometry for authored text, not its entire paragraph.
function studyRevealReadingAncestors(target){
 const element=studyFollowElement(target);if(!element?.isConnected)return false;
 const root=document.scrollingElement||document.documentElement,ancestors=[];
 for(let node=element;node&&node!==document.body&&node!==root;node=node.parentElement){
  const {x,y}=studyScrollableAxes(node);
  if(x||y)ancestors.push({node,x,y});
 }
 ancestors.push({node:root,x:true,y:true});
 let moved=false;
 for(const {node,x,y} of ancestors){
  const rect=studyTargetRect(target);
  if(!rect.width||!rect.height)break;
  const box=node===root?studyReadingBounds(root):node.getBoundingClientRect();
  const bounds=node===root?box:{top:box.top+node.clientTop,left:box.left+node.clientLeft,bottom:box.top+node.clientTop+node.clientHeight,right:box.left+node.clientLeft+node.clientWidth};
  const vertical=y?studyPaneScrollRange(node,'y'):{min:0,max:0};
  const horizontal=x?studyPaneScrollRange(node,'x'):{min:0,max:0};
  const {dx,dy}=studyReadingScrollDelta(bounds,rect,node===root?studyReadingOverlays(element):[],vertical,horizontal,{force:true});
  moved=studyScrollInstant(node,dx,dy)||moved;
 }
 return moved;
}
function studyScrollTarget(target,pane=null,{force=false}={}){
 let moved=studyScrollWithinReadingPane(target,pane,force);
 if(force&&studyFollowElement(target)?.isConnected&&!studyReadingTargetVisible(target,pane)){
  moved=studyRevealReadingAncestors(target)||moved;
  if(!studyReadingTargetVisible(target,pane))moved=studyScrollWithinReadingPane(target,pane,force)||moved;
 }
 return moved;
}
// Late word events can still update the highlight during a pause. Only active
// playback may move the document. Explicit navigation has its own path.
function studyFollowPlayback(target,state,follow=null,pane=null){
 return state==='playing'&&(!follow||follow.check())&&studyScrollTarget(target,pane);
}
// A gesture temporarily suspends following. Once scrolling settles, resume only
// when the actual current word is visible, not merely a saved page or offset.
function createStudyReadingFollow({target,pane=()=>null,enabled,onChange=()=>{},canAutoResume=()=>true}){
 const settle=150;let following=true,lastScroll=0,timer=null;
 function set(next){if(following===next)return;following=next;onChange(next)}
 function clearTimer(){if(timer!==null){clearTimeout(timer);timer=null}}
 function resume(){clearTimer();lastScroll=0;set(true)}
 function check(){
  if(!following&&enabled()&&canAutoResume()&&Date.now()-lastScroll>=settle&&studyReadingTargetVisible(target(),pane()))resume();
  return following;
 }
 function scrolled(){if(following||!enabled())return;lastScroll=Date.now();clearTimer();timer=setTimeout(()=>{timer=null;check()},settle+16)}
 function detach(){if(!enabled())return;set(false);scrolled()}
 function returnToTarget(){
  if(!enabled())return false;
  const word=target(),surface=pane();
  studyScrollTarget(word,surface,{force:true});
  if(!studyReadingTargetVisible(word,surface))return false;
  resume();
  // Hiding the return button can change the dock and reading viewport.
  if(!studyReadingTargetVisible(word,surface))studyScrollTarget(word,surface,{force:true});
  if(!studyReadingTargetVisible(word,surface)){detach();return false}
  return true;
 }
 return {get following(){return following},detach,scrolled,check,resume,returnToTarget,cancelPendingCheck:clearTimer};
}
// Every Reader has one return target. During playback it follows the spoken word; when
// idle it compares the last reading position with the screen once scrolling settles.
// It never moves the document by itself, and it keeps its place while unavailable.
function createStudyReturnTarget({control,follow,reading,ready,away,onPaint=()=>{}}){
 let idleAway=false,timer=null;
 function check(){
  clearTimeout(timer);
  timer=setTimeout(()=>{
   if(reading())return;
   const next=ready()&&away();
   // Repaint even without a change: the player itself may have scrolled in or out of view.
   idleAway=next;paint(false);
  },166);
 }
 function paint(recheck=true){
  const live=reading();
  if(live)idleAway=false;else if(recheck)check();
  const disabled=!ready()||(live?follow.following:!idleAway);
  if(control.disabled!==disabled)control.disabled=disabled;
  onPaint(live,!disabled);
 }
 function returned(){idleAway=false;paint()}
 function scrolled(){if(ready()&&!reading())check()}
 document.addEventListener('scroll',scrolled,{passive:true,capture:true});
 return {paint,returned,dispose(){clearTimeout(timer);document.removeEventListener('scroll',scrolled,{capture:true})}};
}
// The handlers are shared by standalone and embedded readers; programmatic
// follow scrolls never detach the reader. Only input gestures do.
function bindStudyFollowGestures(surface,follow,{pane=()=>surface,onDetach=()=>{},active=()=>true,capture=false,signal}={}){
 const options={passive:true,capture,...(signal?{signal}:{})};
 const detach=()=>{if(active()){onDetach();follow.detach()}};
 const detachScroll=e=>{if(!e.target?.closest?.('input,select,button,summary,.reader-setting-field,.reader-dock-settings,.reader-mobile-tools'))detach()};
 surface.addEventListener('wheel',detachScroll,options);
 surface.addEventListener('touchmove',detachScroll,options);
 surface.addEventListener('scroll',()=>{if(active())follow.scrolled()},options);
 surface.addEventListener('pointerdown',e=>{
  if(!active())return;
  const requested=pane(),scroller=studyFollowPane(requested);if(e.pointerType==='touch'||!scroller||scroller===document.scrollingElement)return;
  const b=scroller.getBoundingClientRect();
  if(e.clientX>=b.right-24&&e.clientX<=b.right&&e.clientY>=b.top&&e.clientY<=b.bottom||
     scroller.scrollWidth>scroller.clientWidth+1&&e.clientY>=b.bottom-24&&e.clientY<=b.bottom&&e.clientX>=b.left&&e.clientX<=b.right)detach();
 },options);
 surface.addEventListener('keydown',e=>{
  if(e.target?.closest?.('input,textarea,select,button,[contenteditable=true]'))return;
  if(['ArrowUp','ArrowDown','PageUp','PageDown','Home','End',' '].includes(e.key))detach();
 },{capture,...(signal?{signal}:{})});
}
// All span-backed Readers own one active word and keep their UTF-16 offsets.
function studySpanHighlight(words,cssClass,scroll){
 let active=null;
 function clear(){active?.classList.remove(cssClass);active=null}
 function show(pos){
  const span=pos==null?null:studyWordAt(words,pos)?.span;
  if(span===active)return active;
  clear();
  if(span){active=span;span.classList.add(cssClass);scroll(span)}
  return active;
 }
 return {clear,show};
}
function speechHighlighter(element,scroll=studyScrollTarget){
 const text=element.textContent||'',words=[],fragment=document.createDocumentFragment();let at=0;
 for(const m of text.matchAll(/[\p{L}\p{N}\p{M}]+(?:['’\-][\p{L}\p{N}\p{M}]+)*/gu)){
  fragment.append(document.createTextNode(text.slice(at,m.index)));const span=document.createElement('span');span.textContent=m[0];span.dataset.studySpokenWord='';fragment.append(span);words.push({start:m.index,end:m.index+m[0].length,span});at=m.index+m[0].length;
 }
 fragment.append(document.createTextNode(text.slice(at)));element.replaceChildren(fragment);
 return studySpanHighlight(words,'speech-word-active',scroll);
}
function richSpeechHighlighter(element,scroll=studyScrollTarget){
 const nodes=[],walker=document.createTreeWalker(element,NodeFilter.SHOW_TEXT);
 while(walker.nextNode()){
  const n=walker.currentNode;
  if(!n.parentElement?.closest('script,style,button,iframe,video,audio,[hidden]')&&n.nodeValue.trim())nodes.push(n);
 }
 let text='';const words=[];
 for(const node of nodes){
  const original=node.nodeValue;
  if(text&&!/\s$/.test(text)&&!/^\s/.test(original))text+=' ';
  const base=text.length; text+=original;
  const frag=document.createDocumentFragment();let at=0;
  for(const m of original.matchAll(/[\p{L}\p{N}\p{M}]+(?:['’\-][\p{L}\p{N}\p{M}]+)*/gu)){
   frag.append(document.createTextNode(original.slice(at,m.index)));
   const span=make('span','',m[0]);span.dataset.studySpokenWord='';frag.append(span);
   words.push({start:base+m.index,end:base+m.index+m[0].length,span});at=m.index+m[0].length;
  }
  frag.append(document.createTextNode(original.slice(at)));node.replaceWith(frag);
 }
 return {text,...studySpanHighlight(words,'speech-word-active',scroll)};
}
// PDF overlays already expose word geometry; paint those words without duplicating the passage.
function mappedSpeechHighlighter(elements,scroll=studyScrollTarget){
 let offset=0;
 const words=elements.map(span=>{if(span.dataset)span.dataset.studySpokenWord='';const start=offset,end=start+span.textContent.length;offset=end+1;return {start,end,span}});
 return studySpanHighlight(words,'speech-original-active',scroll);
}
// Paint live authored text without inserting spans or changing saved HTML/selection.
// Cache source word offsets and immutable DOM text runs during a playback session.
function visibleSpeechHighlighter(roots,sourceText,scroll=studyScrollTarget){
 const name='studio-reading-active',text=String(sourceText||''),source=text.replace(/\s/gu,'');
 const index=createVisibleSpeechIndex(roots);
 let partCache=null,painted=null,active=null,validatedIndex=null,matchesSource=false;
 function clearPaint(){
  if(painted&&window.CSS?.highlights?.get(name)===painted)window.CSS.highlights.delete(name);
  painted=null;active=null;
 }
 function clear(){clearPaint();index.clear();partCache=null;validatedIndex=null;matchesSource=false}
 function show(pos,part=text,partStart=null){
  if(pos==null||!window.CSS?.highlights||typeof Highlight==='undefined'){clear();return null}
  const value=String(part);
  if(!partCache||partCache.value!==value||partCache.partStart!==partStart){
   const offset=value===text&&(partStart===null||partStart===0)?0:visiblePartOffset(text,value,partStart);
   partCache={value,partStart,offset,words:offset<0?[]:visibleSpeechWordOffsets(value,offset)};
  }
  const word=studyWordAt(partCache.words,pos);
  if(!word){clearPaint();return null}
  const current=index.read();
  if(current!==validatedIndex){validatedIndex=current;matchesSource=current.actual===source}
  if(!matchesSource){clearPaint();return null}
  if(active?.word===word&&active.index===current&&CSS.highlights.get(name)===painted)return active.range;
  const range=visibleSpeechRange(current.positions,word.compactStart,word.compactEnd);
  if(!range){clearPaint();return null}
  clearPaint();painted=new Highlight(range);active={word,index:current,range};
  CSS.highlights.set(name,painted);scroll(range);return range;
 }
 return {text,show,clear};
}
function visibleSpeechWordOffsets(value,offset=0){
 const words=[];
 for(const m of value.matchAll(/[^\s]+/gu)){
  const end=offset+m[0].length;
  words.push({start:m.index,end:m.index+m[0].length,compactStart:offset,compactEnd:end});offset=end;
 }
 return words;
}
function createVisibleSpeechIndex(roots){
 let cache=null,observer=null,states=[];
 function clear(){observer?.disconnect();observer=null;cache=null;states=[]}
 function read(){
  const next=roots.map(root=>({root,visible:visibleSpeechRootState(root),parent:root?.parentElement}));
  const changed=states.length!==next.length||next.some((state,i)=>state.root!==states[i]?.root||state.visible!==states[i]?.visible||state.parent!==states[i]?.parent);
  if(changed){clear();states=next}
  if(observer?.takeRecords().length)cache=null;
  if(typeof MutationObserver==='undefined')return visibleSpeechPositions(roots);
  if(!observer){
   observer=new MutationObserver(()=>{cache=null});
   // Source edits and visibility/tab changes invalidate synchronously through
   // takeRecords(), even when an edit and a boundary event share a task.
   for(const {root} of states)if(root){
    observer.observe(root,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['hidden','class']});
   }
  }
  return cache||(cache=visibleSpeechPositions(roots));
 }
 return {read,clear};
}
// Shared accessible navigation for shadowing; never duplicates the passage.
function shadowSegmentNavigation(label,count=0,{compact=false}={}){
 const nav=make('div','shadow-segment-navigation'+(compact?' shadow-segment-compact':'')),prev=button(compact?'‹':'‹ 이전','secondary',()=>move(-1)),next=button(compact?'›':'다음 ›','secondary',()=>move(1)),position=make('span','tiny');
 nav.setAttribute('role','group');nav.setAttribute('aria-label',label);position.setAttribute('aria-live','polite');
 if(compact){prev.setAttribute('aria-label','이전 연습 구간');prev.title='이전 연습 구간';next.setAttribute('aria-label','다음 연습 구간');next.title='다음 연습 구간'}
 let index=0,locked=false;
 function paint(){position.replaceChildren(...(compact?[]:[make('span','segment-word',label+' ')]),(count?index+1:0)+' / '+count);position.setAttribute('aria-label',label+' '+(count?index+1:0)+' / '+count);prev.disabled=locked||index<=0;next.disabled=locked||index>=count-1;nav.hidden=compact?!count:count<2}
 function move(delta){if(locked||index+delta<0||index+delta>=count)return;index+=delta;paint();nav.onchange?.()}
 // In a narrow player only the arrows and the numbers are drawn; the full names stay for assistive technology.
 if(!compact){prev.replaceChildren('‹',make('span','segment-word',' 이전'));next.replaceChildren(make('span','segment-word','다음 '),'›')}
 nav.append(prev,position,next);
 Object.defineProperties(nav,{value:{get:()=>String(index),set:v=>{index=Math.max(0,Math.min(count-1,Number(v)||0));paint()}},disabled:{get:()=>locked,set:v=>{locked=!!v;paint()}}});
 nav.setCount=n=>{count=n;index=Math.max(0,Math.min(index,count-1));paint()};paint();return nav;
}
function visibleSpeechRootState(root){return !!root?.isConnected&&!root.hidden&&!root.closest('[hidden],.hidden')}
function visibleSpeechPositions(roots){
 const positions=[],chunks=[];let offset=0;
 for(const root of roots){
  if(!visibleSpeechRootState(root))continue;
  const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
  while(walker.nextNode()){
   const n=walker.currentNode;if(n.parentElement?.closest('[hidden],script,style,button:not([data-passage-word]),audio,video'))continue;
   for(const m of n.data.matchAll(/[^\s]+/gu)){
    const end=offset+m[0].length;
    positions.push({node:n,local:m.index,start:offset,end});chunks.push(m[0]);offset=end;
   }
  }
 }
 return {actual:chunks.join(''),positions};
}
function visibleSpeechRange(positions,start,end){
 if(start<0||end<=start)return null;
 const first=studyWordAt(positions,start),last=studyWordAt(positions,end-1);
 if(!first?.node.isConnected||!last?.node.isConnected)return null;
 const range=document.createRange();
 range.setStart(first.node,first.local+start-first.start);range.setEnd(last.node,last.local+end-last.start);
 return range;
}
function visiblePartOffset(source,part,partStart=null){
 const compact=value=>String(value).replace(/\s/gu,'');
 if(partStart===null)return compact(source).indexOf(compact(part));
 return Number.isInteger(partStart)&&partStart>=0&&source.slice(partStart,partStart+part.length)===part?compact(source.slice(0,partStart)).length:-1;
}
function scrollStudyRange(range){studyScrollTarget(range)}
function markShadowSource(roots,part,sourceText=null,partStart=null,follow=true){
 if(!window.CSS?.highlights||typeof Highlight==='undefined'||!part)return;
 const {actual,positions}=visibleSpeechPositions(roots);
 const value=String(part).replace(/\s/gu,'');
 if(sourceText!==null&&actual!==String(sourceText).replace(/\s/gu,''))return;
 const start=sourceText===null?actual.indexOf(value):visiblePartOffset(String(sourceText),String(part),partStart);
 const range=visibleSpeechRange(positions,start,start+value.length);
 if(!range)return;
 const highlight=new Highlight(range);CSS.highlights.set('studio-reading-active',highlight);
 if(follow)scrollStudyRange(range);return highlight;
}

function clearMarkedShadow(highlight){
 if(highlight&&window.CSS?.highlights?.get('studio-reading-active')===highlight)CSS.highlights.delete('studio-reading-active');
}

// Group by printed baselines, not PDF text-stream newlines. Coordinates are page-relative.
function pdfVisualLines(words){
 const rows=[];
 for(const word of [...words].sort((a,b)=>(a.top+a.bottom)-(b.top+b.bottom)||a.left-b.left)){
  const center=(word.top+word.bottom)/2,height=word.bottom-word.top;
  const row=rows.at(-1),overlap=row?Math.min(row.bottom,word.bottom)-Math.max(row.top,word.top):0;
  if(row&&overlap>=Math.min(row.height,height)*.32&&Math.abs(center-row.center)<=Math.max(row.height,height)*.62){
   row.words.push(word);row.top=Math.min(row.top,word.top);row.bottom=Math.max(row.bottom,word.bottom);
   row.center+=(center-row.center)/row.words.length;row.height=Math.max(row.height,height);
  }else rows.push({top:word.top,bottom:word.bottom,center,height,words:[word]});
 }
 return rows.map(row=>row.words.sort((a,b)=>a.left-b.left));
}
function pdfSelectionBands(words){
 const bands=[];
 for(const row of pdfVisualLines(words)){
  let band=null;
  for(const w of row){
   // Connect justified words but don't paint an unrelated column across a gutter.
   const height=w.bottom-w.top;
   if(band&&w.left-band.right<=Math.max(.20,height*9)){
    band.right=Math.max(band.right,w.right);band.top=Math.min(band.top,w.top);band.bottom=Math.max(band.bottom,w.bottom);
   }else{band={left:w.left,top:w.top,right:w.right,bottom:w.bottom};bands.push(band)}
  }
 }
 return bands;
}
// The private document still stores its original UTF-16 offsets. Reorder only the
// spoken view, and map every spoken character back to its unchanged source.
function pdfReaderSpeechPlan(text,words){
 const source=String(text),mapped=words.filter(w=>Number.isInteger(w.start)&&w.start>=0&&w.end<=source.length&&w.start<w.end);
 const ordered=[...mapped].sort((a,b)=>a.start-b.start);
 const visual=pdfVisualLines(mapped).flat();
 const identity={text:source,sourceAt:p=>Math.max(0,Math.min(source.length,p)),spokenAt:p=>Math.max(0,Math.min(source.length,p)),reordered:false};
 if(ordered.length<2||ordered.some((w,i)=>i&&w.start<ordered[i-1].end)||visual.every((w,i)=>w===ordered[i]))return identity;
 // Avoid replacing a text layer if a material portion could not be matched.
 // Any remaining small gaps stay attached to adjoining mapped words, never lost.
 let end=0,missing=0;
 const chunks=new Map();
 for(const word of ordered){
  const gap=source.slice(end,word.start),prefix=gap.search(/\S/);
  missing+=gap.replace(/\s/g,'').length;
  const start=prefix<0?word.start:end+prefix;
  chunks.set(word,{start,end:word.end});end=word.end;
 }
 const tail=source.slice(end),tailContent=tail.replace(/\s/g,'').length;missing+=tailContent;
 if(missing>Math.max(12,source.replace(/\s/g,'').length*.12))return identity;
 if(tailContent)chunks.get(ordered.at(-1)).end=source.length;
 let spoken='';const runs=[];
 for(const row of pdfVisualLines(mapped)){
  for(const word of row){
   const chunk=chunks.get(word),previous=runs.at(-1);
   if(spoken&&(word===row[0]||previous?.end!==chunk.start))spoken+=word===row[0]?'\n':' ';
   const from=spoken.length;spoken+=source.slice(chunk.start,chunk.end);runs.push({...chunk,from,to:spoken.length});
  }
 }
 function sourceAt(pos){
  if(pos>=spoken.length)return source.length;
  const run=runs.find(r=>pos<r.to)||runs.at(-1);
  return Math.min(run.end,run.start+Math.max(0,pos-run.from));
 }
 function spokenAt(pos){
  if(pos>=source.length)return spoken.length;
  const run=runs.find(r=>r.start<=pos&&pos<r.end)||[...runs].sort((a,b)=>a.start-b.start).find(r=>r.start>pos);
  return run?run.from+Math.max(0,pos-run.start):spoken.length;
 }
 return {text:spoken,sourceAt,spokenAt,reordered:true};
}

// Strip visual wraps only in the spoken PDF view, never in the saved text.
 // Every UTF-16 unit is mapped through the existing visual/source plan.
function normalizePdfSpeechPlan(plan,geometry=[]){
 const text=plan.text,ordered=[...geometry].sort((a,b)=>a.start-b.start);
 const byStart=new Map(ordered.map(w=>[w.start,w])),byEnd=new Map(ordered.map(w=>[w.end,w]));
 const offsets=[];let spoken='',last=0;
 const append=(value,from)=>{spoken+=value;for(let i=0;i<value.length;i++)offsets.push(from+i)};
 for(const m of text.matchAll(/[ \t]*(?:\r?\n[ \t]*)+|\u00ad/gu)){
  const at=m.index,end=at+m[0].length;append(text.slice(last,at),last);last=end;
  if(m[0]==='\u00ad')continue;
  const before=text.slice(0,at),after=text.slice(end);
  const prev=byEnd.get(plan.sourceAt(Math.max(0,at-1))+1),next=byStart.get(plan.sourceAt(end));
  const gap=prev&&next?next.top-prev.bottom:0,height=prev&&next?Math.max(prev.bottom-prev.top,next.bottom-next.top):0;
  const paragraph=/\n[^\S\n]*\n/.test(m[0])||height>0&&gap>height*1.35;
  const list=/^\s*(?:[•▪*]|\([a-z\d]+\)|\d+[.)])\s+/i.test(after);
  if(!paragraph&&!list&&/[-\u00ad]$/.test(before)&&/^\p{Ll}/u.test(after))continue;
  spoken+=paragraph?'\n\n':list?'\n':' ';offsets.push(at);if(paragraph)offsets.push(at);
 }
 append(text.slice(last),last);
 if(spoken===text)return plan;
 return {text:spoken,reordered:plan.reordered||spoken.length!==text.length||offsets.some((v,i)=>i!==v),
  sourceAt:pos=>plan.sourceAt(pos>=spoken.length?text.length:offsets[Math.max(0,Math.floor(pos))]??text.length),
  spokenAt:pos=>{const target=plan.spokenAt(pos);let lo=0,hi=offsets.length;while(lo<hi){const mid=(lo+hi)>>1;if(offsets[mid]<target)lo=mid+1;else hi=mid}return lo}};
}

// A bounded continuation is joined only when the next page clearly starts
// mid-sentence. Never speculate across headings, missing pages or list items.
function pdfPageSentenceBridge(current,next){
 const tail=String(current||'').trimEnd(),head=String(next||'');
 if(!tail||/[.!?…:;"'”’\])}]$/u.test(tail)||!/^\s*\p{Ll}/u.test(head))return null;
 const first=head.match(/^[\s\S]*?[.!?…](?:["'”’\])}]*)?(?=\s|$)/u);
 if(!first||first[0].length>400)return null;
 let end=first[0].length;while(end<head.length&&/\s/u.test(head[end]))end++;
 if(end>=head.length)return null; // leave a normal continuation for the next session
 return {prefix:head.slice(0,first[0].length),end};
}

// Reading-area exclusions are based solely on user-chosen rectangles.
function pdfReadingAreaPlan(text,words,area){
 const base=pdfReaderSpeechPlan(text,words);
 if(!area?.bounds&&!area?.skips?.length)return base;
 const contains=(box,x,y)=>box&&x>=box.x&&x<=box.x+box.w&&y>=box.y&&y<=box.y+box.h;
 const excluded=words.filter(w=>{
  const x=(w.left+w.right)/2,y=(w.top+w.bottom)/2;
  return (area.bounds&&!contains(area.bounds,x,y))||area.skips?.some(box=>contains(box,x,y));
 });
 if(!excluded.length)return base;
 const mask=new Uint8Array(text.length);
 for(const {start,end} of excluded)mask.fill(1,Math.max(0,start),Math.min(text.length,end));
 let spoken='',offsets=[],space=null;
 for(let i=0;i<base.text.length;i++){
  const offset=base.sourceAt(i),char=base.text[i];
  if(mask[offset]||/\s/.test(char)){space=offset;continue}
  if(space!==null&&spoken){spoken+=' ';offsets.push(space)}space=null;
  spoken+=char;offsets.push(offset);
 }
 function sourceAt(pos){return pos>=spoken.length?text.length:offsets[Math.max(0,Math.floor(pos))]??text.length}
 function spokenAt(pos){
  if(pos>=text.length)return spoken.length;
  let best=Infinity,index=spoken.length;
  for(let i=0;i<offsets.length;i++)if(offsets[i]>=pos&&offsets[i]<best){best=offsets[i];index=i}
  return index;
 }
 return {text:spoken,sourceAt,spokenAt,reordered:true};
}

// Page-position annotations use visual, normalized coordinates across both
// PDF viewers. A coarse occupancy map finds nearby space without scanning
// every word for every candidate position. Exact bounds are checked first.
const pdfTypeFonts={sans:'Arial, sans-serif',serif:'Georgia, serif',mono:'ui-monospace, monospace'};
const pdfTypeColors={black:'#202124',blue:'#214061',green:'#315f42',red:'#922f39',purple:'#655087'};
function pdfTypeStyle(note){
 return {font_family:Object.hasOwn(pdfTypeFonts,note.font_family)?note.font_family:'sans',
  font_size:Number.isInteger(note.font_size)&&note.font_size>=8&&note.font_size<=36?note.font_size:12,
  font_color:Object.hasOwn(pdfTypeColors,note.font_color)?note.font_color:'blue'};
}
function paintPdfTypeStyle(node,note){
 const style=pdfTypeStyle(note);node.style.fontFamily=pdfTypeFonts[style.font_family];node.style.color=pdfTypeColors[style.font_color];
 node.style.fontSize='clamp(5px,'+(style.font_size/6)+'cqw,60px)';
}
const PDF_TYPE_MIN_WIDTH=.08;
// A chosen width is any stored width that the text would not take by itself.
function pdfTypeWidth(note,aspect){
 if(note.kind!=='type'||!note.width)return null;
 const {width,height,...draft}=note;
 return !height||Math.abs(width-pdfNoteExtent(draft,aspect).w)>.002?Math.max(PDF_TYPE_MIN_WIDTH,Math.min(1,width)):null;
}
function pdfNoteExtent(note,aspect,chosenWidth=null){
 const safeAspect=Math.max(.05,Math.min(20,Number(aspect)||.75));
 if(note.width&&note.height)return {w:note.width,h:note.height};
 if(note.kind!=='type')return {w:.035,h:Math.min(.1,.035*safeAspect)};
 const font=pdfTypeStyle(note),ratio=font.font_size/600;
 const advance=t=>Array.from(t).reduce((n,c)=>n+(/[\u1100-\uffff]/.test(c)?1:font.font_family==='mono'?.68:.65),0)*ratio;
 const raw=String(note.text||'').split('\n'),w=chosenWidth||Math.min(.46,Math.max(PDF_TYPE_MIN_WIDTH,...raw.map(line=>advance(line)+.01)));
 const lines=raw.reduce((n,line)=>n+Math.max(1,Math.ceil(advance(line)/Math.max(.01,w-.01))),0);
 return {w,h:Math.max(ratio*1.25*safeAspect,lines*ratio*1.4*safeAspect)};
}
function pdfOccupiedRects(words,notes,aspect){
 return [...words,...notes.map(n=>({...pdfNoteExtent(n,aspect),x:n.x,y:n.y}))]
  .filter(b=>[b.x,b.y,b.w,b.h].every(Number.isFinite)&&b.w>0&&b.h>0);
}
// Shared visual coordinates, zoom and bounded retries used by both PDF surfaces.
function createStudyToolOverflow({host,items,enabled}){
 const entries=items.map(({node,width,gapBefore=4})=>{const anchor=document.createComment('study-overflow');node.before(anchor);return {node,width,gapBefore,anchor}});
 let scheduled=false;
 function paint(){
  scheduled=false;const active=enabled();host.hidden=!active;
  let remaining=active?host.clientWidth:0,previous=null,overflowed=false;
  for(const {node,width:measure,gapBefore,anchor} of entries){
   const width=typeof measure==='function'?measure():measure;
   const gap=previous?(typeof gapBefore==='function'?gapBefore():gapBefore):0;
   const fits=active&&!overflowed&&!node.hidden&&remaining>=width+gap;
   if(fits){
    if(previous?previous.nextElementSibling!==node:host.firstElementChild!==node)host.insertBefore(node,previous?previous.nextSibling:host.firstChild);
    remaining-=width+gap;previous=node;
   }else{
    if(active&&!node.hidden)overflowed=true;
    if(node.parentNode!==anchor.parentNode||anchor.nextSibling!==node)anchor.after(node);
   }
  }
 }
 function refresh(){if(!scheduled){scheduled=true;requestAnimationFrame(paint)}}
 new ResizeObserver(refresh).observe(host);
 return {refresh};
}
const pdfEditIcons=Object.freeze({highlight:'highlight',erase:'eraser',sticky:'sticky-note',typewriter:'type',export:'save',undo:'undo',redo:'redo',previousPosition:'history-position',preview:'area-preview',original:'document',saved:'annotations',zoomIn:'plus',zoomOut:'minus'});
function pdfEditIcon(node,action,label){return studyIcon(node,pdfEditIcons[action],label)}
function pdfNormalizedPoint(surface,event){
 const r=surface.getBoundingClientRect();
 return {x:pdfClamp((event.clientX-r.left)/Math.max(1,r.width),1),y:pdfClamp((event.clientY-r.top)/Math.max(1,r.height),1)};
}
function pdfZoomPercent(value,min=50,max=250){return Math.max(min,Math.min(max,Math.round(value)))}
function studyMutationId(){return Array.from(crypto.getRandomValues(new Uint8Array(16)),b=>b.toString(16).padStart(2,'0')).join('')}
async function retryStudySave(send,valid=()=>true,wait=ms=>new Promise(resolve=>setTimeout(resolve,ms))){
 for(let attempt=0;attempt<3;attempt++){
  if(!valid())return null;
  try{return await send()}
  catch(e){
   if(attempt===2||!valid()||e?.name==='AbortError'||e?.httpStatus&&![408,429,500,502,503,504].includes(e.httpStatus))throw e;
   await wait(attempt===0?350:900);
  }
 }
}
function pdfClamp(value,limit){return Math.max(0,Math.min(limit,Number(value)||0))}
function pdfOccupancySums(occupied,cols,rows,pad){
 const stride=cols+1,grid=new Int32Array((rows+1)*stride),sums=new Int32Array(grid.length);
 for(const box of occupied){
  const l=Math.floor(pdfClamp(box.x-pad,1)*cols),r=Math.ceil(pdfClamp(box.x+box.w+pad,1)*cols);
  const t=Math.floor(pdfClamp(box.y-pad,1)*rows),b=Math.ceil(pdfClamp(box.y+box.h+pad,1)*rows);
  grid[t*stride+l]++;grid[t*stride+r]--;grid[b*stride+l]--;grid[b*stride+r]++;
 }
 for(let i=0;i<rows;i++)for(let j=0;j<cols;j++){
  const k=i*stride+j;
  grid[k]+=(i?grid[k-stride]:0)+(j?grid[k-1]:0)-(i&&j?grid[k-stride-1]:0);
  const q=(i+1)*stride+j+1;sums[q]=sums[q-stride]+sums[q-1]-sums[q-stride-1]+Number(grid[k]>0);
 }
 return sums;
}
function pdfNearestVacancy(occupied,x,y,w,h,aspect,pad){
 const cols=80,rows=100,stride=cols+1,sums=pdfOccupancySums(occupied,cols,rows,pad);
 const cw=Math.ceil(w*cols),ch=Math.ceil(h*rows);let best=null,dist=Infinity;
 for(let i=0;i+ch<=rows;i++)for(let j=0;j+cw<=cols;j++){
  const a=j/cols,b=i/rows,d=(a-x)**2+((b-y)/Math.max(.05,aspect))**2;
  if(d>=dist)continue;
  const count=sums[(i+ch)*stride+j+cw]-sums[i*stride+j+cw]-sums[(i+ch)*stride+j]+sums[i*stride+j];
  // The grid rounds each padded obstacle outward and each note extent up.
  // A zero sum therefore cannot intersect a precise obstacle rectangle.
  if(!count){best={x:a,y:b};dist=d}
 }
 return best;
}
function pdfNotePlacement(note,words,aspect,otherNotes=[],chosen=null){
 const {width:oldWidth,height:oldHeight,...draft}=note,{w,h:needed}=pdfNoteExtent(draft,aspect,chosen?.width),h=Math.max(needed,chosen?.height||0);
 if(w>1||h>1)return null;
 const x=pdfClamp(note.x,1-w),y=pdfClamp(note.y,1-h),pad=.003;
 const occupied=pdfOccupiedRects(words,otherNotes,aspect);
 const fits=!occupied.some(o=>x<o.x+o.w+pad&&x+w>o.x-pad&&y<o.y+o.h+pad&&y+h>o.y-pad);
 const position=fits?{x,y}:pdfNearestVacancy(occupied,x,y,w,h,aspect,pad);
 return position?{...draft,...position,width:w,height:h}:null;
}
const pdfNoteWindows=new WeakMap();
const pdfNotePainted=new WeakMap();
const pdfStickyDrop=new WeakMap();
// Document or identity change: discard only this pane's transient listeners
// and timers. Its previous owner must never write into the next document.
function closePdfSticky(pane){pdfNoteWindows.get(pane)?.close(false)}
function pdfStickyEditing(pane){return !!pdfNoteWindows.get(pane)?.editing()}

// Capture the marker only. Until a touch is held, native scroll and pinch
// remain available. A cancelled gesture must never write to the document.
function bindPdfStickyMove(mark,surface,note,notes,move,current,cancelHover){
 let drag,skipClick=false;
 const aspect=surface.pdfAspect||.75,{w,h}=pdfNoteExtent(note,aspect);
 const display=point=>{
  mark.style.left=pdfClamp(point.x,1-w)*100+'%';
  mark.style.top=pdfClamp(point.y,1-h)*100+'%';
 };
 function enabled(){
  const popup=current();
  return mark.isConnected&&move.enabled()&&(!popup?.editing()||popup.matches(surface,note,mark)&&popup.movable());
 }
 function finish(){
  if(!drag)return;
  clearTimeout(drag.timer);
  drag.events.abort();drag=null;
  mark.classList.remove('pdf-note-moving');
 }
 function cancel(){
  if(!drag)return;
  skipClick=true;display(note);finish();
 }
 function start(){
  if(!enabled()){cancel();return}
  if(current()?.preview())current().close(false);
  drag.active=true;skipClick=true;
  mark.classList.add('pdf-note-moving');
 }
 function track(event){
  if(!drag||event.pointerId!==drag.id)return;
  const distance=Math.hypot(event.clientX-drag.x,event.clientY-drag.y);
  if(!drag.active){
   if(drag.touch){if(distance>8)cancel();return}
   if(distance<5)return;
   start();
  }
  if(!drag||distance<3&&!drag.point)return;
  const point=pdfNormalizedPoint(surface,event);
  drag.point={x:pdfClamp(point.x-drag.dx,1-w),y:pdfClamp(point.y-drag.dy,1-h)};
  display(drag.point);
 }
 mark.classList.add('pdf-note-movable');
 mark.setAttribute('aria-description','드래그해서 위치 변경. 터치 화면에서는 0.5초간 누른 뒤 움직이세요.');
 mark.onpointerdown=e=>{
  if(!e.isPrimary||e.button!==0)return;
  skipClick=false;cancelHover();
  if(!enabled())return;
  const point=pdfNormalizedPoint(surface,e),events=new AbortController(),{signal}=events;
  drag={id:e.pointerId,x:e.clientX,y:e.clientY,dx:point.x-note.x,dy:point.y-note.y,touch:e.pointerType==='touch',events};
  mark.setPointerCapture(e.pointerId);
  // A queued text save would replace the captured button mid-gesture.
  // Resume it after release, or save both changes in the same write.
  current()?.pauseForDrag(signal);
  if(drag.touch)drag.timer=setTimeout(start,500);
  window.addEventListener('blur',cancel,{signal});
  document.addEventListener('pointerdown',other=>{if(other.pointerId!==drag.id)cancel()},{signal,capture:true});
  document.addEventListener('keydown',key=>{if(key.key==='Escape')cancel()},{signal,capture:true});
 };
 mark.addEventListener('touchmove',e=>{if(drag?.active&&e.cancelable)e.preventDefault()},{passive:false});
 mark.oncontextmenu=e=>{if(drag?.touch||skipClick)e.preventDefault()};
 mark.onpointermove=track;
 mark.onpointercancel=mark.onlostpointercapture=cancel;
 mark.onpointerup=async e=>{
  if(!drag||e.pointerId!==drag.id)return;
  track(e);
  if(!drag)return;
  const {point}=drag;
  finish();
  if(!point)return;
  if(!enabled()){display(note);return}
  const target=pdfNotePlacement({...note,...point},move.words(),aspect,notes.filter(n=>n.id!==note.id));
  if(!target){display(note);move.blocked();return}
  display(target);
  if(target.x===note.x&&target.y===note.y)return;
  // Repainting after a save can synthesize a new pointerenter under the
  // stationary mouse. Let a fresh approach to the marker preview it again.
  if(e.pointerType==='mouse')pdfStickyDrop.set(surface,{id:note.id,x:e.clientX,y:e.clientY});
  const {x,y,width,height}=target,popup=current();
  let saved=false;
  try{
   saved=popup?.matches(surface,note,mark)
    ?await popup.relocate({x,y,width,height}):await move.save(target);
  }finally{if(!saved&&mark.isConnected)display(note)}
 };
 mark.addEventListener('click',e=>{
  if(skipClick&&e.detail){e.preventDefault();e.stopImmediatePropagation();skipClick=false}
 },true);
}

function pdfPageNoteMarker(note,surface,open,notes,move){
 const aspect=surface.pdfAspect||surface.clientWidth/Math.max(1,surface.clientHeight),{w,h}=pdfNoteExtent(note,aspect);
 const typed=note.kind==='type',mark=button(typed?note.text:'','pdf-annotation-marker '+(typed?'pdf-annotation-type':'pdf-annotation-sticky'));
 mark.style.left=pdfClamp(note.x,1-w)*100+'%';mark.style.top=pdfClamp(note.y,1-h)*100+'%';
 mark.style.width=w*100+'%';mark.style.height=h*100+'%';
 mark.setAttribute('aria-label',(typed?'입력한 글자: ':'Sticky Note: ')+note.text);
 if(typed){
  mark.onclick=()=>open('edit');paintPdfTypeStyle(mark,note);mark.title=note.text;
  return mark;
 }
 // No native title tooltip: its tiny text would obscure the open note.
 mark.setAttribute('aria-haspopup','dialog');
 mark.setAttribute('aria-expanded','false');
 if(note.id)mark.dataset.noteId=note.id;
 const current=()=>pdfNoteWindows.get(surface.closest('.reader-pdf-pane,.pdf-study-scroll'));
 let timer;
 function cancel(){clearTimeout(timer)}
 mark.onpointerenter=e=>{
  if(e.pointerType==='touch'||e.buttons)return;
  const last=pdfStickyDrop.get(surface);
  pdfStickyDrop.delete(surface);
  if(last&&last.id===note.id&&Math.hypot(last.x-e.clientX,last.y-e.clientY)<2)return;
  cancel();current()?.enter(mark);
  timer=setTimeout(()=>{if(mark.isConnected)open('preview')},250);
 };
 mark.onpointerleave=()=>{cancel();current()?.leave(mark)};
 mark.onpointercancel=cancel;
 if(move&&note.id)bindPdfStickyMove(mark,surface,note,notes,move,current,cancel);
 mark.onclick=e=>{
  e.stopPropagation();cancel();
  open(e.detail===2?'edit':'read');
 };
 return mark;
}
function paintPdfPageNotes(surface,notes,onEdit,move){
 const signature=JSON.stringify(notes);if(pdfNotePainted.get(surface)===signature&&surface.querySelectorAll('.pdf-annotation-marker').length===notes.length)return;
 pdfNotePainted.set(surface,signature);
 surface.querySelectorAll('.pdf-annotation-marker').forEach(marker=>marker.remove());
 for(const [index,note] of notes.entries()){
  const marker=pdfPageNoteMarker(note,surface,mode=>onEdit(note,index,mode,marker),notes,move);
  surface.append(marker);
 }
}
// Typewriter remains part of the zoomed PDF.
function openPdfTypewriter({note,surface,words,otherNotes,isCurrent,onOpen,onReady,onClose,onSave,onDelete,errorMessage}){
 if(!surface?.isConnected||!isCurrent())return;
 const existing=document.querySelector('.pdf-typewriter-editor');
 if(existing){existing.querySelector('textarea')?.focus();return}
 onOpen?.();
 const editor=make('div','pdf-typewriter-editor'),field=make('textarea'),actions=make('div','pdf-typewriter-actions'),message=make('span','pdf-typewriter-status');
 const aspect=surface.pdfAspect||.75,initial=pdfNoteExtent(note,aspect);
 let chosenWidth=pdfTypeWidth(note,aspect),width=chosenWidth||Math.max(.12,Math.min(.46,Math.max(initial.w,.20))),left=pdfClamp(note.x,1-width);
 const initialWidth=chosenWidth,initialLeft=left,box=make('div','pdf-typewriter-field');
 const placeEditor=()=>{editor.style.left=left*100+'%';editor.style.width=width*100+'%'};
 placeEditor();editor.style.top=pdfClamp(note.y,1-initial.h)*100+'%';
 field.value=note.text||'';field.maxLength=1000;field.rows=1;
 const initialStyle=pdfTypeStyle(note),style={...initialStyle};
 function styleSelect(key,label,choices){const select=make('select');select.setAttribute('aria-label',label);for(const [value,text] of choices)select.append(new Option(text,value));select.value=String(style[key]);select.onchange=()=>{style[key]=key==='font_size'?Number(select.value):select.value;paintPdfTypeStyle(field,style);resize()};return select}
 const font=styleSelect('font_family','글꼴',[['sans','Sans'],['serif','Serif'],['mono','Mono']]);
 const size=styleSelect('font_size','글자 크기',[...new Set([8,10,12,14,16,18,20,24,28,32,36,style.font_size])].sort((a,b)=>a-b).map(n=>[n,String(n)]));
 const color=styleSelect('font_color','글자 색상',[['black','검정'],['blue','파랑'],['green','초록'],['red','빨강'],['purple','보라']]);
 paintPdfTypeStyle(field,style);
 field.setAttribute('aria-label','PDF에 직접 글자 입력');field.spellcheck=true;message.setAttribute('role','status');
 let busy=false,closed=false;
 const close=()=>{if(closed)return;closed=true;observer.disconnect();document.removeEventListener('pointerdown',outside,true);editor.remove();onClose?.()};
 const setBusy=value=>{busy=value;field.readOnly=value;for(const b of actions.querySelectorAll('button,select'))b.disabled=value};
 const resize=()=>{field.style.height='0px';field.style.height=Math.max(field.scrollHeight,18)+'px'};
 async function persist(operation){
  if(closed||busy)return;if(!isCurrent()){close();return}setBusy(true);
  try{if(await operation()){close();return}message.textContent=errorMessage?.()||'저장하지 못했습니다. 다시 시도해 주세요.'}
  catch(e){message.textContent=e.message}
  finally{if(!closed)setBusy(false)}
 }
 function commit(){
  if(closed||busy)return;
  const value=field.value.trim();
  const resized=chosenWidth!==initialWidth||left!==initialLeft;
  if(!value||!resized&&value===String(note.text||'').trim()&&JSON.stringify(style)===JSON.stringify(initialStyle)){close();return}
  // Lines wrap in a chosen width, so keep the height they really take on the page.
  const chosen=chosenWidth?{width:chosenWidth,height:Math.min(1,field.scrollHeight/Math.max(1,surface.clientHeight))}:null;
  const position=pdfNotePlacement({...note,...(resized?{x:left}:{}),text:value,...style},words(),aspect,otherNotes(),chosen);
  if(!position){message.textContent='원문을 가리지 않을 공간이 없습니다. 내용이나 폭을 줄여 주세요.';return}
  void persist(()=>onSave(position));
 }
 const save=button('저장','secondary',commit),cancel=button('취소','secondary',close);
 actions.append(font,size,color,save,cancel);if(onDelete)actions.append(button('삭제','danger',()=>persist(onDelete)));
 // Drag either side to set the width. The other side stays where it is.
 function setWidth(edge,start,delta){
  const right=start.left+start.width;
  if(edge==='e')width=Math.max(PDF_TYPE_MIN_WIDTH,Math.min(1-start.left,start.width+delta));
  else{left=Math.max(0,Math.min(right-PDF_TYPE_MIN_WIDTH,start.left+delta));width=right-left}
  chosenWidth=width;placeEditor();resize();
 }
 function widthHandle(edge,label){
  const handle=make('span','pdf-typewriter-width');let drag=null;
  handle.dataset.edge=edge;handle.tabIndex=0;handle.title='드래그해서 폭 조절';
  handle.setAttribute('role','separator');handle.setAttribute('aria-orientation','vertical');handle.setAttribute('aria-label',label);
  handle.onpointerdown=e=>{
   // Keep the text focused: losing focus saves the note.
   e.preventDefault();
   if(busy||!e.isPrimary||e.button!==0)return;
   drag={id:e.pointerId,x:e.clientX,left,width};handle.setPointerCapture(e.pointerId);
  };
  handle.onpointermove=e=>{if(drag?.id===e.pointerId)setWidth(edge,drag,(e.clientX-drag.x)/Math.max(1,surface.getBoundingClientRect().width))};
  handle.onpointerup=handle.onpointercancel=()=>{drag=null};
  handle.onkeydown=e=>{
   if(busy||e.key!=='ArrowLeft'&&e.key!=='ArrowRight')return;
   e.preventDefault();e.stopPropagation();setWidth(edge,{left,width},e.key==='ArrowLeft'?-.02:.02);
  };
  return handle;
 }
 box.append(field,widthHandle('w','왼쪽 폭 조절'),widthHandle('e','오른쪽 폭 조절'));
 editor.append(box,actions,message);surface.append(editor);
 const observer=new MutationObserver(()=>{if(!editor.isConnected||!isCurrent())close()});
 observer.observe(document.body,{childList:true,subtree:true});
 field.addEventListener('input',resize);
 editor.addEventListener('keydown',e=>{
  if(e.key==='Escape'){e.preventDefault();e.stopPropagation();close()}
  else if(e.key==='Enter'&&(e.ctrlKey||e.metaKey)){e.preventDefault();commit()}
 });
 const outside=e=>{if(!editor.contains(e.target))commit()};
 document.addEventListener('pointerdown',outside,true);
 editor.addEventListener('focusout',e=>{if(!editor.contains(e.relatedTarget))commit()});
 // Keep PDF drag selection, playback and placement from processing editor gestures.
 for(const event of ['pointerdown','pointerup','click'])editor.addEventListener(event,e=>e.stopPropagation());
 field.focus({preventScroll:true});resize();onReady?.();
}
// Page words are immutable for the lifetime of a rendered PDF surface. Reuse
// its normalized occupancy grid across scroll, zoom and keyboard resizes.
const pdfStickyGrids=new WeakMap();
function pdfStickyLayout({viewport,page,anchor,width,height,words=[],minimum=115}){
 const gap=8,padX=Math.min(gap,viewport.width/4),padY=Math.min(gap,viewport.height/4);
 const x0=viewport.left+padX,x1=viewport.right-padX,y0=viewport.top+padY,y1=viewport.bottom-padY;
 width=Math.min(width,x1-x0);height=Math.min(height,y1-y0);
 const mid=(anchor.left+anchor.right)/2;
 function beside(rect,right){
  const edge=right?Math.max(x0,rect.right+gap):Math.min(x1,rect.left-gap);
  const w=Math.min(width,right?x1-edge:edge-x0);
  if(w<Math.min(300,width))return null;
  return {left:right?edge:edge-w,top:Math.max(y0,Math.min(anchor.top,y1-height)),width:w,maxHeight:height};
 }
 // Only count real space beyond the page as an exterior margin.
 const rightFirst=page.right-mid<=mid-page.left;
 const edges={left:Math.min(anchor.left,page.left),right:Math.max(anchor.right,page.right)};
 const margin=beside(edges,rightFirst)||beside(edges,!rightFirst);
 if(margin)return margin;
 const cols=80,rows=100,stride=cols+1;
 const mapped=words.length&&page.width>0&&page.height>0;
 function covered(box){
  let sums=pdfStickyGrids.get(words);
  if(!sums){
   sums=pdfOccupancySums(words,cols,rows,0);
   pdfStickyGrids.set(words,sums);
  }
  const x=v=>pdfClamp((v-page.left)/page.width,1)*cols;
  const y=v=>pdfClamp((v-page.top)/page.height,1)*rows;
  const l=Math.floor(x(box.left)),r=Math.ceil(x(box.left+box.width));
  const t=Math.floor(y(box.top))*stride,b=Math.ceil(y(box.top+box.maxHeight))*stride;
  return sums[b+r]-sums[t+r]-sums[b+l]+sums[t+l];
 }
 // On scans, missing word geometry does not mean the page is empty.
 const sides=[beside(anchor,true),beside(anchor,false)].filter(Boolean);
 if(mapped)for(const side of sides)if(!covered(side))return side;
 // Keep the marker's line clear. Prefer the less occupied side when both
 // fit. Shrink the scrollable body before giving up the last usable row.
 const left=Math.max(x0,Math.min(mid-width/2,x1-width));
 const down=y1-anchor.bottom-gap,up=anchor.top-gap-y0;
 // A landscape keyboard can leave less than one row on either side.
 if(Math.max(down,up)<Math.min(minimum,height)&&sides.length){
  return mapped&&sides.length===2&&covered(sides[1])<covered(sides[0])?sides[1]:sides[0];
 }
 const maxHeight=Math.min(height,Math.max(minimum,down,up));
 const below={left,top:Math.max(y0,Math.min(anchor.bottom+gap,y1-maxHeight)),width,maxHeight};
 const above={left,top:Math.min(y1-maxHeight,Math.max(anchor.top-gap-maxHeight,y0)),width,maxHeight};
 if(mapped&&down>=height&&up>=height)return covered(above)<covered(below)?above:below;
 return down>=height||down>=up?below:above;
}
// Resize against the opposite edge so a corner never slides under the
// finger when it reaches the viewport or minimum usable note size.
function resizePdfSticky(rect,edge,dx,dy,view,minimum){
 const clamp=(n,min,max)=>Math.min(max,Math.max(min,n));
 let {left,right,top,bottom}=rect;
 if(edge.includes('w'))left=clamp(left+dx,view.left+8,right-Math.min(268,rect.width));
 if(edge.includes('e'))right=clamp(right+dx,left+Math.min(268,rect.width),view.right-8);
 if(edge.includes('n'))top=clamp(top+dy,view.top+8,bottom-Math.min(minimum,rect.height));
 if(edge.includes('s'))bottom=clamp(bottom+dy,top+Math.min(minimum,rect.height),view.bottom-8);
 return {left,top,width:right-left,height:bottom-top};
}
// Keep the PDF in its original layout. The popup follows its marker in the
// visual viewport, including during pinch zoom and soft keyboard changes.
function positionPdfSticky({form,bar,surface,anchor,words,signal,pin}){
 const viewport=window.visualViewport,pane=surface.closest('.reader-pdf-pane,.pdf-study-scroll');
 const bounds=()=>{
  const left=viewport?.offsetLeft||0,top=viewport?.offsetTop||0;
  const width=viewport?.width||innerWidth,height=viewport?.height||innerHeight;
  return {left,top,width,height,right:left+width,bottom:top+height};
 };
 const footer=form.querySelector('.pdf-note-footer');
 const minHeight=()=>form.dataset.mode==='edit'?bar.offsetHeight+footer.offsetHeight+66:115;
 let manual=null,drag=null,frame=0;
 function place(){
  frame=0;
  if(!form.isConnected)return;
  const view=bounds(),page=surface.getBoundingClientRect();
  // Leave the controls above the original accessible if there is room.
  const start=Math.max(view.top,pane.getBoundingClientRect().top);
  if(!manual&&view.bottom-start>=240){view.top=start;view.height=view.bottom-start}
  const width=Math.max(1,Math.min(manual?.width||352,view.width-16));
  form.style.width=width+'px';
  const minimum=minHeight();
  const limit=Math.max(1,Math.min(view.height-16,Math.max(minimum,manual?.height||Math.max(150,view.height*.45))));
  // Measure the intrinsic text height, not a previously flexed box. Feeding
  // the latter back into layout grows the popup on each scroll or resize.
  const content=form.querySelector('[data-note-content]:not([hidden])');
  const scrollTop=content.scrollTop;
  content.style.flex='none';
  const height=manual?.height?limit:Math.min(limit,bar.offsetHeight+footer.offsetHeight+
    content.scrollHeight+2);
  content.style.removeProperty('flex');
  if(!manual){
   const fit=pdfStickyLayout({viewport:view,page,anchor:anchor(page),width,height,words:words(),minimum});
   Object.assign(form.style,{left:fit.left+'px',top:fit.top+'px',width:fit.width+'px',maxHeight:fit.maxHeight+'px'});
  }else{
   const left=Math.max(view.left+8,Math.min(manual.left,view.right-8-width));
   const top=Math.max(view.top+8,Math.min(manual.top,view.bottom-8-Math.min(height,limit)));
   Object.assign(form.style,{left:left+'px',top:top+'px',maxHeight:limit+'px',height:manual.height?limit+'px':'auto'});
  }
  if(content.scrollTop!==scrollTop)content.scrollTop=scrollTop;
 }
 function schedule(){if(!frame)frame=requestAnimationFrame(place)}
 const resize=new ResizeObserver(schedule);
 resize.observe(surface);resize.observe(pane);
 window.addEventListener('resize',schedule,{signal});
 document.addEventListener('scroll',e=>{if(!form.contains(e.target))schedule()},{capture:true,passive:true,signal});
 for(const name of ['scroll','resize'])viewport?.addEventListener(name,schedule,{signal,passive:true});
 signal.addEventListener('abort',()=>{resize.disconnect();cancelAnimationFrame(frame)});
 for(const edge of ['','nw','ne','sw','se','n','s','e','w']){
  const handle=edge?make('span','pdf-note-resize'):bar;
  if(edge){
   handle.classList.add(edge.length===1?'pdf-note-edge':'pdf-note-corner');
   handle.dataset.edge=edge;
   handle.setAttribute('aria-hidden','true');form.append(handle);
  }
  handle.onpointerdown=e=>{
   if(!e.isPrimary||e.button!==0||e.target.closest('select,button'))return;
   if(edge.length===1&&e.pointerType==='touch')return;
   e.preventDefault();pin();
   const rect=form.getBoundingClientRect();
   drag={id:e.pointerId,x:e.clientX,y:e.clientY,rect};
   handle.setPointerCapture(e.pointerId);
  };
  handle.onpointermove=e=>{
   if(!drag||drag.id!==e.pointerId)return;
   const {left,top,width}=drag.rect,x=e.clientX-drag.x,y=e.clientY-drag.y;
   manual=edge?resizePdfSticky(drag.rect,edge,x,y,bounds(),minHeight()):{...manual,left:left+x,top:top+y,width};
   schedule();
  };
  handle.onlostpointercapture=()=>{drag=null};
 }
 return place;
}
function pdfNoteTime(time,created){
 if(!created)return;
 const millis=studioTimestampMillis(created);
 if(!Number.isFinite(millis)||millis<=0||!Number.isFinite(new Date(millis).getTime()))return;
 const {year,month,day,hour,minute}=seoulMinuteParts(millis);
 time.dateTime=new Date(millis).toISOString();
 time.textContent=year+'.'+month+'.'+day+' '+hour+':'+minute;
 time.setAttribute('aria-label','작성 시각 '+time.textContent+' 한국 시간');
}
function openPdfAnnotationEditor(options){
 const {note,surface,isCurrent,mode,marker}=options;
 if(!surface?.isConnected||!isCurrent())return;
 const pane=surface.closest('.reader-pdf-pane,.pdf-study-scroll');
 const active=pdfNoteWindows.get(pane);
 if(active){
  if(active.matches(surface,note,marker)){active.activate(mode);return}
  if(mode==='preview'&&!active.preview())return;
  if(active.editing()){active.focus();return}
  active.close(false);
 }
 if(note.kind==='type'){openPdfTypewriter(options);return}
 if(!pane||pane.querySelector('.pdf-typewriter-editor'))return;
 openPdfSticky(options,pane);
}
function openPdfSticky({note,surface,words,otherNotes,isCurrent,onOpen,onReady,onClose,onSave,onDelete,errorMessage,
                       pageNumber=note.page,mode,marker,preferenceKey},pane){
 const controller=new AbortController(),{signal}=controller;
 const form=make('form','pdf-annotation-editor'),bar=make('div','pdf-note-bar'),time=make('time');
 const size=make('select','pdf-note-size'),body=make('div','pdf-note-body',note.text||''),field=make('textarea');
 const footer=make('div','pdf-note-footer'),status=make('div','pdf-note-status'),returnTo=document.activeElement;
 const closeButton=studyIcon(button('','secondary pdf-note-close',()=>finish()),'minus','노트 접기');
 const remove=studyIcon(button('','danger pdf-note-delete',()=>finish(true,true)),'trash','삭제');
 form.setAttribute('role','dialog');form.setAttribute('aria-label','Sticky Note · '+pageNumber+'쪽');
 form.onsubmit=e=>e.preventDefault();
 size.setAttribute('aria-label','노트 글자 크기');
 for(const px of [16,18,20,22,24])size.append(new Option(px+'px',String(px)));
 size.value='18';
 try{const value=preferenceKey&&localStorage.getItem(preferenceKey);if(value&&[...size.options].some(o=>o.value===value))size.value=value}catch{}
 form.style.setProperty('--pdf-note-size',size.value+'px');
 body.tabIndex=0;body.setAttribute('role','button');
 body.setAttribute('aria-description','더블클릭, 터치 또는 Enter로 편집');
 field.rows=4;field.maxLength=1000;field.setAttribute('aria-label','Sticky Note 내용');
 field.placeholder='메모를 입력하세요.';field.value=note.text||'';
 for(const el of [field,body]){el.dir='auto';el.dataset.noteContent=''}
 status.setAttribute('role','status');
 bar.append(time,size,closeButton);footer.append(remove,status);form.append(bar,body,field,footer);
 let saved=note,origin=marker,closing=false,composing=false,hideTimer,hovering=false,moveTo=null;
 const editing=()=>form.dataset.mode==='edit',preview=()=>form.dataset.mode==='preview';
 const valid=()=>!signal.aborted&&form.isConnected&&surface.isConnected&&isCurrent();
 function syncMarker(){
  if(saved.id)origin=[...surface.querySelectorAll('.pdf-annotation-sticky')].find(b=>b.dataset.noteId===saved.id);
  if(!origin?.isConnected)origin=[...surface.querySelectorAll('.pdf-annotation-sticky')].find(b=>b.getAttribute('aria-label')==='Sticky Note: '+saved.text);
  origin?.setAttribute('aria-expanded','true');
  pdfNoteTime(time,saved.created);
  remove.hidden=!editing()||!saved.text||!onDelete;
 }
 function anchor(page){
  if(origin?.isConnected){
   const r=origin.getBoundingClientRect();
   // The glyph stays readable even on a zoomed-out page.
   const x=Math.max(0,(24-r.width)/2),y=Math.max(0,(24-r.height)/2);
   return {left:r.left-x,right:r.right+x,top:r.top-y,bottom:r.bottom+y,width:r.width+2*x,height:r.height+2*y};
  }
  const left=page.left+saved.x*page.width,top=page.top+saved.y*page.height;
  return {left,top,width:24,height:24,right:left+24,bottom:top+24};
 }
 function pin(){
  clearTimeout(hideTimer);
  if(preview())form.dataset.mode='read';
 }
 const place=positionPdfSticky({form,bar,surface,anchor,words,signal,pin});
 function say(message,failed=false){
  status.textContent=message;status.classList.toggle('pdf-note-error',failed);place();
 }
 function failure(e){
  if(valid())say(e?.message||errorMessage?.()||'저장하지 못했어요. 접기를 눌러 다시 시도해 주세요.',true);
  return false;
 }
 const queue=StudioAutosave.createQueue({
  delay:700,valid,pending:()=>!composing&&(!!moveTo||!!field.value.trim()&&field.value.trim()!==(saved.text||'')),
  async write(){
   const value=field.value.trim()||saved.text;
   const position=saved.text?{...saved,...moveTo,text:value}:pdfNotePlacement({...saved,text:value},words(),surface.pdfAspect||.75,otherNotes());
   moveTo=null;
   if(!position)return failure(Error('원문을 가리지 않고 메모를 놓을 여백이 없습니다.'));
   say('저장 중…');
   try{
    const result=await onSave(position);
    if(!valid())return false;
    if(!result)return failure();
    saved=result===true?position:result;
    syncMarker();say(field.value.trim()===value?'저장됨':'');
    return true;
   }catch(e){return failure(e)}
  }
 });
 function close(restore=true){
  if(signal.aborted)return;
  const locked=editing();
  clearTimeout(hideTimer);queue.cancel();controller.abort();
  pdfNoteWindows.delete(pane);surface.classList.remove('pdf-note-origin');
  origin?.setAttribute('aria-expanded','false');form.remove();
  if(locked)onClose?.();
  const target=origin?.isConnected?origin:returnTo;
  if(restore&&target?.isConnected)target.focus({preventScroll:true});
 }
 async function finish(restore=true,deleting=false){
  if(closing||!valid())return;
  if(!editing()){close(restore);return}
  closing=true;composing=false;field.readOnly=true;
  remove.disabled=closeButton.disabled=true;
  queue.cancel();
  try{
   if(deleting){
    if(queue.flight&&!await queue.flight)return;
    if(!valid())return;
    if(!await onDelete(saved)){failure();return}
   }else if(!await queue.settle())return;
   close(restore);
  }catch(e){failure(e)}
  finally{
   if(valid()){closing=false;field.readOnly=false;remove.disabled=closeButton.disabled=false;field.focus({preventScroll:true})}
  }
 }
 function activate(next){
  if(next==='preview'||editing())return;
  pin();
  if(next!=='edit')return;
  form.dataset.mode='edit';
  body.hidden=true;field.hidden=false;syncMarker();
  onOpen?.();onReady?.();
  place();field.focus({preventScroll:true});field.setSelectionRange(field.value.length,field.value.length);
 }
 function enter(mark){
  if(mark===origin){hovering=true;distance=Infinity;clearTimeout(hideTimer)}
 }
 function leave(mark){
  if(mark!==origin)return;
  hovering=false;clearTimeout(hideTimer);
  if(preview())hideTimer=setTimeout(()=>{if(preview()&&!hovering)close(false)},350);
 }
 // A margin can be far from the marker. Extend the leave delay only while
 // the pointer is closing that gap, without an invisible hit area over the PDF.
 let distance=Infinity;
 document.addEventListener('pointermove',e=>{
  if(!preview()||hovering||!hideTimer||e.pointerType!=='mouse')return;
  const r=form.getBoundingClientRect();
  const gap=Math.hypot(Math.max(0,r.left-e.clientX,e.clientX-r.right),Math.max(0,r.top-e.clientY,e.clientY-r.bottom));
  if(gap<distance)leave(origin);
  distance=gap;
 },{passive:true,signal});
 const observer=new MutationObserver(()=>{if(!valid())close(false)});
 observer.observe(document.body,{childList:true,subtree:true});
 signal.addEventListener('abort',()=>observer.disconnect());
 // Coalesce a drag with a pending text change. Both must use the latest
 // acknowledged ID and position when the editor is still open.
 const movable=()=>valid()&&!closing&&!composing&&!queue.flight;
 function pauseForDrag(gesture){
  if(!editing())return;
  queue.cancel();
  gesture.addEventListener('abort',queue.schedule,{once:true});
 }
 function relocate(point){
  if(!movable())return false;
  moveTo=point;
  return queue.flush();
 }
 pdfNoteWindows.set(pane,{close,activate,enter,leave,preview,editing,movable,pauseForDrag,relocate,focus:()=>field.focus({preventScroll:true}),
  matches:(node,n,m)=>node===surface&&(origin&&origin===m||saved===n||saved.id&&saved.id===n.id)});
 form.dataset.mode=mode==='preview'?'preview':'read';field.hidden=true;remove.hidden=true;
 if(form.showPopover)form.popover='manual';
 surface.classList.add('pdf-note-origin');pane.after(form);form.showPopover?.();
 syncMarker();place();
 form.onpointerenter=()=>enter(origin);
 form.onpointerleave=()=>leave(origin);
 form.onpointerdown=pin;
 size.onchange=()=>{
  pin();form.style.setProperty('--pdf-note-size',size.value+'px');place();
  try{if(preferenceKey)localStorage.setItem(preferenceKey,size.value)}catch{}
 };
 let pointer='mouse';
 body.onpointerdown=e=>{pointer=e.pointerType};
 body.onclick=e=>{if(e.detail===0||pointer==='touch'||pointer==='pen')activate('edit')};
 body.ondblclick=()=>activate('edit');
 body.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();activate('edit')}};
 field.addEventListener('compositionstart',()=>{composing=true;queue.cancel()},{signal});
 field.addEventListener('compositionend',()=>{composing=false;queue.schedule()},{signal});
 field.oninput=e=>{
  say(!field.value.trim()&&saved.text?'기존 내용 유지':'');
  if(!e.isComposing&&!composing)queue.schedule();
 };
 document.addEventListener('keydown',e=>{
  if(e.isComposing||composing||e.defaultPrevented||!valid())return;
  if(e.key==='Escape'||(e.key==='Enter'&&(e.ctrlKey||e.metaKey)&&form.contains(e.target))){
   e.preventDefault();e.stopPropagation();void finish(!preview());
  }else if(e.key==='Enter'&&e.target===origin&&!editing()){
   e.preventDefault();activate('edit');
  }
 },{capture:true,signal});
 document.addEventListener('pointerdown',e=>{
  if(form.contains(e.target)||origin?.contains(e.target)||e.target.closest('#readerPdfZoom,#readerFocusToggle,.reader-page-toggle'))return;
  void finish(false);
 },{capture:true,signal});
 if(!note.text||mode==='edit')activate('edit');
}
function pdfAnnotationDownload(result){
 const bytes=Uint8Array.from(atob(result.data),c=>c.charCodeAt(0));
 downloadStudioBlob(new Blob([bytes],{type:'application/pdf'}),result.filename);
}

// One search session per Reader. Surfaces own navigation and rendering.
function createReaderSearch({id,sections,visible,visit,clear,onOpen,onClose,initial=()=>0,returnFocus=null}){
 const search=make('input');search.type='search';search.placeholder='문서 내 검색';search.setAttribute('aria-label','문서 내 검색');
 // Search only the authenticated Reader's in-memory text. Never persist a second
 // copy of private documents on a shared student's or teacher's device.
 function matchSections(texts,query,exact,whole){
  const literal=query.replace(/[.*+?^${}()|[\]\\]/g,'\\$&').replace(/\s+/g,'\\s+');
  const edge='[\\p{L}\\p{M}\\p{N}_]';
  const pattern=new RegExp(whole?'(?<!'+edge+')'+literal+'(?!'+edge+')':literal,exact?'gu':'giu');
  const matches=[];
  for(const [i,text] of texts.entries()){
   for(const m of text.matchAll(pattern))matches.push({i,start:m.index,end:m.index+m[0].length});
  }
  return matches;
 }
 const searchTools=make('div','reader-search-tools'),searchCount=make('output'),searchList=make('div','reader-find-results');
 searchTools.id=id+'Bar';searchTools.hidden=searchList.hidden=true;
 searchTools.setAttribute('role','search');
 const findToggle=studyIcon(button('','secondary',()=>showFind(searchTools.hidden)),'search','문서 내 검색');
 findToggle.id=id;findToggle.setAttribute('aria-controls',searchTools.id);findToggle.setAttribute('aria-expanded','false');
 const earlier=button('↑','secondary',()=>stepFind(-1));earlier.setAttribute('aria-label','이전 찾기');
 const later=button('↓','secondary',()=>stepFind(1));later.setAttribute('aria-label','다음 찾기');
 const closeFind=button('닫기','secondary',()=>{showFind(false);(returnFocus||findToggle).focus()});
 const readHit=button('여기부터 읽기','secondary',()=>void visitHit(true));
 const listHits=button('목록','secondary',()=>{searchList.hidden=!searchList.hidden;paintHitList()});
 function findOption(text,label){
  const control=button(text,'secondary',()=>{control.setAttribute('aria-pressed',String(control.getAttribute('aria-pressed')!=='true'));runFind()});
  control.setAttribute('aria-pressed','false');control.setAttribute('aria-label',label);control.title=label;return control;
 }
 const matchCase=findOption('Aa','대소문자 구분'),wholeWord=findOption('단어','단어 단위로 검색');
 searchTools.append(search,searchCount,earlier,later,matchCase,wholeWord,listHits,readHit,closeFind,searchList);
 let resultsSource=[],hits=[],hitIndex=-1,findTimer,findWorker=null,findVersion=0,hitGroups=new Map();
 function clearHits(){
  clearTimeout(findTimer);findVersion++;findWorker?.terminate();findWorker=null;
  resultsSource=[];hits=[];hitIndex=-1;hitGroups.clear();searchCount.textContent='';searchList.replaceChildren();
  for(const b of [earlier,later,listHits,readHit])b.disabled=true;
  clear();
 }
 function showFind(open){
  clearHits();searchTools.hidden=!open;searchList.hidden=true;listHits.setAttribute('aria-expanded','false');
  findToggle.setAttribute('aria-expanded',String(open));
  if(!open){search.value='';onClose();return}
  onOpen();search.focus();search.select();runFind();
 }
 function paintHitList(){
  listHits.setAttribute('aria-expanded',String(!searchList.hidden));
  if(searchList.hidden)return;
  searchList.replaceChildren();
  const begin=Math.floor(hitIndex/25)*25;
  if(begin)searchList.append(button('이전 25개','secondary',()=>{hitIndex=begin-1;void visitHit()}));
  hits.slice(begin,begin+25).forEach(({i,start,end},j)=>{
   const p=resultsSource[i],row=button(p.label+' · '+p.text.slice(Math.max(0,start-18),end+24),'secondary',()=>{hitIndex=begin+j;searchList.hidden=true;void visitHit()});
   row.setAttribute('aria-current',String(begin+j===hitIndex));searchList.append(row);
  });
  if(begin+25<hits.length)searchList.append(button('다음 25개','secondary',()=>{hitIndex=begin+25;void visitHit()}));
  searchList.querySelector('[aria-current=true]')?.scrollIntoView({block:'nearest'});
 }
 async function visitHit(play=false){

  const hit=hits[hitIndex];if(!hit||!visible())return;
  searchCount.textContent=(hitIndex+1)+' / '+hits.length;
  paintHitList();
  await visit(hit,play);
 }
 function stepFind(direction){
  if(!hits.length){runFind();return}
  hitIndex=(hitIndex+direction+hits.length)%hits.length;void visitHit();
 }
 function runFind(){
  clearHits();
  const query=search.value.trim();if(!query)return;
  resultsSource=sections();if(!resultsSource.length)return;
  const token=findVersion,args=[resultsSource.map(p=>p.text),query,matchCase.getAttribute('aria-pressed')==='true',wholeWord.getAttribute('aria-pressed')==='true'];
  searchCount.textContent='검색 중';
  function done(result){
   if(token!==findVersion)return;
   findWorker?.terminate();findWorker=null;
   if(!visible())return;
   hits=result;
   if(!hits.length){searchCount.textContent='결과 없음';return}
   for(const hit of hits){if(!hitGroups.has(hit.i))hitGroups.set(hit.i,[]);hitGroups.get(hit.i).push(hit)}
   hitIndex=Math.max(0,hits.findIndex(h=>h.i>=initial()));
   earlier.disabled=later.disabled=hits.length<2;listHits.disabled=readHit.disabled=false;
   void visitHit();
  }
  const fallback=()=>{if(token===findVersion)done(matchSections(...args))};
  try{
   const url=URL.createObjectURL(new Blob(['self.onmessage=e=>self.postMessage(('+matchSections.toString()+')(...e.data))'],{type:'text/javascript'}));
   try{findWorker=new Worker(url)}finally{URL.revokeObjectURL(url)}
   findWorker.onmessage=e=>done(e.data);findWorker.onerror=fallback;findWorker.postMessage(args);
  }catch{fallback()}
 }
 search.addEventListener('input',()=>{clearHits();findTimer=setTimeout(runFind,200)});
 search.addEventListener('keydown',e=>{
  if(e.key==='Enter'&&!e.isComposing){e.preventDefault();stepFind(e.shiftKey?-1:1)}
 });

 function shortcut(e){
  if(!visible()||e.isComposing||e.defaultPrevented)return;
  if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='f'){
   e.preventDefault();if(searchTools.hidden)showFind(true);else{search.focus();search.select()}
  }else if(e.key==='Escape'&&!searchTools.hidden){e.preventDefault();closeFind.click()}

 }
 return {findToggle,searchTools,showFind,shortcut,
  get current(){return hits[hitIndex]},hitGroups,
  showList(){searchList.hidden=false;paintHitList()}};
}
