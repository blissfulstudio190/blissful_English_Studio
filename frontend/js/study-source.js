// Shared text segmentation and non-destructive highlighting for study surfaces.
function englishChunks(text){return String(text||'').split(/(?<=[.!?])\s+|\n+/).map(s=>s.trim()).filter(s=>s&&/[A-Za-z]/.test(s)&&!/[가-힣]/.test(s));}
function speechSegments(text,maxChars=150,maxWords=32){const words=String(text||'').trim().split(/\s+/).filter(Boolean),out=[];let part=[];for(const w of words){if(part.length&&(part.length>=maxWords||part.join(' ').length+1+w.length>maxChars)){out.push(part.join(' '));part=[]}if(w.length>maxChars){if(part.length){out.push(part.join(' '));part=[]}for(let i=0;i<w.length;i+=maxChars)out.push(w.slice(i,i+maxChars));}else part.push(w)}if(part.length)out.push(part.join(' '));return out}
function practiceUnits(text,examples,paragraphMode){if(!paragraphMode)return [...new Set([...englishChunks(text),...examples.flatMap(englishChunks)])].map((text,i)=>({text,label:text.length>90?text.slice(0,90)+'…':text}));const paragraphs=String(text||'').split(/\r?\n\s*\r?\n|\r?\n/).map(t=>t.trim()).filter(Boolean),units=[];paragraphs.forEach((p,i)=>{if(!/[A-Za-z]/.test(p)||/[가-힣]/.test(p))return;const parts=speechSegments(p,500,45);parts.forEach((text,j)=>units.push({text,label:'문단 '+(i+1)+(parts.length>1?' · '+(j+1)+'/'+parts.length:'')+' — '+text.slice(0,65)+(text.length>65?'…':'')}))});return units}
// A cancellable queue: on browsers without word boundary events, resume at the current short segment.
// Keep the spoken text and the original display text in the same UTF-16 coordinate system.
function speechSlices(...args){return StudioSpeechEngine.speechSlices(...args)}
function speechHighlighter(element){
 const text=element.textContent||'',words=[],fragment=document.createDocumentFragment();let at=0,active=null;
 for(const m of text.matchAll(/[\p{L}\p{N}\p{M}]+(?:['’\-][\p{L}\p{N}\p{M}]+)*/gu)){
  fragment.append(document.createTextNode(text.slice(at,m.index)));const span=document.createElement('span');span.textContent=m[0];fragment.append(span);words.push({start:m.index,end:m.index+m[0].length,span});at=m.index+m[0].length;
 }
 fragment.append(document.createTextNode(text.slice(at)));element.replaceChildren(fragment);
 function clear(){active?.classList.remove('speech-word-active');active=null;}
 return {clear,show(pos){if(pos==null){clear();return;}const word=words.find(w=>w.start<=pos&&pos<w.end);if(!word){clear();return;}if(active===word.span)return;clear();active=word.span;active.classList.add('speech-word-active');const dialog=element.closest('dialog');if(dialog&&active.isConnected){const r=active.getBoundingClientRect(),d=dialog.getBoundingClientRect();if(r.top<Math.max(0,d.top)+20||r.bottom>Math.min(innerHeight,d.bottom)-20)active.scrollIntoView({block:'nearest',inline:'nearest'});}}};
}
function richSpeechHighlighter(element){const nodes=[];const walker=document.createTreeWalker(element,NodeFilter.SHOW_TEXT);while(walker.nextNode()){const n=walker.currentNode;if(n.parentElement?.closest('script,style,button,iframe,video,audio,[hidden]')||!n.nodeValue.trim())continue;nodes.push(n)}let text='',words=[],active=null;for(const node of nodes){const original=node.nodeValue;if(text&&!/\s$/.test(text)&&!/^\s/.test(original))text+=' ';const base=text.length;text+=original;const frag=document.createDocumentFragment();let at=0;for(const m of original.matchAll(/[\p{L}\p{N}\p{M}]+(?:['’\-][\p{L}\p{N}\p{M}]+)*/gu)){frag.append(document.createTextNode(original.slice(at,m.index)));const span=make('span','',m[0]);frag.append(span);words.push({start:base+m.index,end:base+m.index+m[0].length,span});at=m.index+m[0].length}frag.append(document.createTextNode(original.slice(at)));node.replaceWith(frag)}function clear(){active?.classList.remove('speech-word-active');active=null}return {text,clear,show(pos){if(pos==null){clear();return}const w=words.find(w=>w.start<=pos&&pos<w.end);if(w?.span===active)return;clear();if(w){active=w.span;active.classList.add('speech-word-active');const rect=active.getBoundingClientRect();if(rect.top<0||rect.bottom>innerHeight)active.scrollIntoView({block:'nearest',inline:'nearest'})}}}}
// Paint live authored text without inserting spans or changing the saved HTML/selection.
function visibleSpeechHighlighter(roots,sourceText){
 const name='studio-reading-active',text=String(sourceText||'');
 const compact=value=>String(value).replace(/\s/gu,'');
 const source=compact(text);
 function clear(){window.CSS?.highlights?.delete(name)}
 function show(pos,part=text){
  clear();if(pos==null||!window.CSS?.highlights||typeof Highlight==='undefined')return;
  const value=String(part),partOffset=source.indexOf(compact(value));
  if(partOffset<0)return;
  const word=[...value.matchAll(/[^\s]+/gu)].find(m=>m.index<=pos&&pos<m.index+m[0].length);
  if(!word)return;
  const start=partOffset+compact(value.slice(0,word.index)).length,end=start+compact(word[0]).length;
  const {actual,positions}=visibleSpeechPositions(roots);
  if(actual!==source)return;
  const range=visibleSpeechRange(positions,start,end);
  if(!range)return;
  const first=positions[start];
  CSS.highlights.set(name,new Highlight(range));
  const rect=range.getBoundingClientRect();if(rect.top<0||rect.bottom>innerHeight-100)first[0].parentElement?.scrollIntoView({block:'center',inline:'nearest'});
 }
 return {text,show,clear};
}
// Shared accessible navigation for shadowing; never duplicates the passage.
function shadowSegmentNavigation(label,count=0){
 const nav=make('div','shadow-segment-navigation'),prev=button('‹ 이전','secondary',()=>move(-1)),next=button('다음 ›','secondary',()=>move(1)),position=make('span','tiny');
 nav.setAttribute('role','group');nav.setAttribute('aria-label',label);position.setAttribute('aria-live','polite');
 let index=0,locked=false;
 function paint(){position.textContent=label+' '+(count?index+1:0)+' / '+count;prev.disabled=locked||index<=0;next.disabled=locked||index>=count-1;nav.hidden=count<2}
 function move(delta){if(locked||index+delta<0||index+delta>=count)return;index+=delta;paint();nav.onchange?.()}
 prev.type=next.type='button';nav.append(prev,position,next);
 Object.defineProperties(nav,{value:{get:()=>String(index),set:v=>{index=Math.max(0,Math.min(count-1,Number(v)||0));paint()}},disabled:{get:()=>locked,set:v=>{locked=!!v;paint()}}});
 nav.setCount=n=>{count=n;index=Math.max(0,Math.min(index,count-1));paint()};paint();return nav;
}
function visibleSpeechPositions(roots){
 const positions=[];let actual='';
 for(const root of roots){
  if(!root?.isConnected||root.hidden||root.closest('[hidden],.hidden'))continue;
  const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);
  while(walker.nextNode()){
   const n=walker.currentNode;if(n.parentElement?.closest('[hidden],script,style,button,audio,video'))continue;
   for(let i=0;i<n.length;i++){if(!/\s/u.test(n.data[i])){actual+=n.data[i];positions.push([n,i])}}
  }
 }
 return {actual,positions};
}
function visibleSpeechRange(positions,start,end){
 if(start<0||end<=start||!positions[start]||!positions[end-1])return null;
 const first=positions[start],last=positions[end-1],range=document.createRange();range.setStart(first[0],first[1]);range.setEnd(last[0],last[1]+1);return range;
}
function markShadowSource(roots,part){
 if(!window.CSS?.highlights||typeof Highlight==='undefined'||!part)return;
 const {actual,positions}=visibleSpeechPositions(roots);
 const value=String(part).replace(/\s/gu,''),start=actual.indexOf(value);
 const range=visibleSpeechRange(positions,start,start+value.length);
 if(!range)return;
 const first=positions[start];CSS.highlights.set('studio-reading-active',new Highlight(range));
 const rect=range.getBoundingClientRect();if(rect.top<0||rect.bottom>innerHeight-100)first[0].parentElement?.scrollIntoView({block:'center',inline:'nearest'});
}
