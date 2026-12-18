// Persist only an owner-scoped source ID, fingerprint and source coordinate.
// A changed passage deliberately starts at the beginning, never a wrong offset.
(function(root){
 function fingerprint(text){let hash=2166136261;for(let i=0;i<text.length;i++){hash^=text.charCodeAt(i);hash=Math.imul(hash,16777619)}return (hash>>>0).toString(16).padStart(8,'0')+':'+text.length}
 function create({text,source,read,write,valid,onRestore=()=>{},now=Date.now,maxOffset=Math.max(0,text.length-1)}){
  const mark=fingerprint(text);
  let last=0,ack=-1,requested=false,started=false,lastWrite=0,flight=Promise.resolve(),timer=null;
  const cancel=()=>{if(timer!==null)clearTimeout(timer);timer=null};
  const ready=source?Promise.resolve(read(source)).then(result=>{
   if(!valid()||started||!result||result.fingerprint!==mark)return;
   last=ack=Math.max(0,Math.min(maxOffset,result.offset||0));onRestore(last);
  }).catch(()=>{}):Promise.resolve();
  function flush(){
   cancel();
   if(!source||!requested||!valid()||last===ack)return flight;
   const value=last;ack=value;lastWrite=now();
   flight=flight.catch(()=>{}).then(()=>valid()?write({...source,offset:value,fingerprint:mark}):null).catch(()=>{if(ack===value)ack=-1});
   return flight;
  }
  function update(pos){
   if(!source||!Number.isInteger(pos)||pos<0||pos>maxOffset)return;
   started=requested=true;last=pos;
   const elapsed=now()-lastWrite;
   if(elapsed>=3000)void flush();
   else if(timer===null&&typeof setTimeout==='function')timer=setTimeout(()=>void flush(),3000-elapsed);
  }
  return {ready,start(){started=true;return last},ignoreRestore(){started=true},update,flush,get offset(){return last},get interacted(){return started}};
 }
 // Use the same non-destructive source mapping as live rich-text highlighting.
 // Cache the mapping until its authored text changes. Binary lookup avoids a
 // full document geometry scan on every scroll, even with long materials.
 function textAnchor(text,roots){
  let compact=0;
  const words=Array.from(text.matchAll(/[^\s]+/gu),m=>{
   const word={offset:m.index,start:compact,end:compact+m[0].length};compact=word.end;return word
  });
  const expected=text.replace(/\s/gu,''),index=createVisibleSpeechIndex(roots);
  const read=()=>{const value=index.read();return value.actual===expected?value.positions:null};
  const rangeAt=(word,positions)=>word&&positions?visibleSpeechRange(positions,word.start,word.end):null;
  function locate(){
   const positions=read();if(!positions?.length)return null;
   const first=roots.find(visibleSpeechRootState);if(!first)return null;
   const pane=studyFollowPane(first),bounds=studyReadingBounds(pane),line=bounds.top+(bounds.bottom-bounds.top)*.28;
   if(!roots.some(root=>{if(!visibleSpeechRootState(root))return false;const r=root.getBoundingClientRect();return r.top<=line&&r.bottom>=line}))return null;
   let lo=0,hi=words.length;
   while(lo<hi){
    const mid=(lo+hi)>>1,r=rangeAt(words[mid],positions)?.getBoundingClientRect();
    if(!r)return null;
    if(r.bottom<line)lo=mid+1;else hi=mid;
   }
   const word=words[Math.min(lo,words.length-1)],rect=rangeAt(word,positions)?.getBoundingClientRect();
   return rect?.height&&rect.top<bounds.bottom&&rect.bottom>bounds.top?word.offset:null;
  }
  function restore(offset){
   const word=words.find(w=>w.offset>=offset)||words.at(-1),range=rangeAt(word,read());
   if(range)studyScrollTarget(range,null,{force:true});
  }
  return {locate,restore,dispose:index.clear};
 }
 // A scroll only counts after a real wheel/touch/keyboard/scrollbar gesture.
 // Playback follow, initial restoration and automatic layout shifts never
 // overwrite a saved location. Gesture scope includes outer document scroll.
 function trackManual({roots,active,locate,save,onGesture=()=>{},flush=()=>{},autoDispose=false}){
  const events=new AbortController(),signal=events.signal,opts={capture:true,passive:true,signal};
  let gestureUntil=0,timer=null,observer=null;
  const relevant=target=>roots().some(root=>root?.isConnected&&(target===document||target===window||target?.contains?.(root)||root.contains(target)));
  const eligible=()=>active()&&roots().some(visibleSpeechRootState);
  const gesture=e=>{
   if(!eligible()||e.target?.closest?.('input,textarea,select,button,summary,[contenteditable=true]')&&e.type==='keydown')return;
   if(e.type==='keydown'&&!['ArrowUp','ArrowDown','PageUp','PageDown','Home','End',' '].includes(e.key))return;
   if(e.type==='pointerdown'){
    if(e.pointerType==='touch')return;
    const target=e.target,element=target?.nodeType===1?target:null;
    const rect=element?.getBoundingClientRect();
    if(!rect||element.scrollHeight<=element.clientHeight+1||e.clientX<rect.right-24)return;
   }
   gestureUntil=Date.now()+1400;
  };
  function capture(){
   if(timer!==null)clearTimeout(timer);timer=null;
   if(!eligible())return;
   const value=locate();if(value!==null&&value!==undefined)save(value);
  }
  function scroll(e){
   if(!eligible()||Date.now()>gestureUntil||!relevant(e.target))return;
   gestureUntil=Date.now()+700;onGesture();
   if(timer!==null)clearTimeout(timer);
   timer=setTimeout(capture,140);
  }
  for(const type of ['wheel','touchmove','pointerdown','keydown'])document.addEventListener(type,gesture,opts);
  document.addEventListener('scroll',scroll,opts);
  window.addEventListener('pagehide',()=>{if(timer!==null)capture();void flush()},{signal});
  function dispose(){if(timer!==null)capture();observer?.disconnect();events.abort();void flush()}
  if(autoDispose){
   observer=new MutationObserver(()=>{if(!roots().some(root=>root?.isConnected))dispose()});
   observer.observe(document.body,{childList:true,subtree:true});
  }
  return {dispose};
 }
 root.StudioReadingPosition=Object.freeze({create,fingerprint,textAnchor,trackManual});
})(globalThis);
