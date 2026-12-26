/* Dependency-independent device speech engine. No studio account, DOM, or API state. */
const StudioSpeechEngine = (() => {
  function speechSlices(text,maxChars=150,maxWords=32){
   const src=String(text||''),tokens=Array.from(src.matchAll(/\S+/gu)),out=[];let first=-1,last=0,count=0;
   function flush(){if(first>=0)out.push({text:src.slice(first,last),start:first});first=-1;count=0;}
   for(const m of tokens){const start=m.index,end=start+m[0].length;if(first>=0&&(count>=maxWords||end-first>maxChars))flush();if(m[0].length>maxChars&&maxWords!==1){flush();let at=start;for(const cp of m[0]){if(last<at)last=at;if(first<0)first=at;if(last+cp.length-first>maxChars)flush();if(first<0)first=at;at+=cp.length;last=at}flush();continue}if(first<0)first=start;last=end;count++;}flush();return out;
  }
  // Timed neural speech keeps whole sentences together whenever possible.
  // The hard provider limit is independent of the preferred startup size.
  function naturalSpeechSlices(text, firstTarget=1100, hard=1200){
   const src=String(text||''),tokens=Array.from(src.matchAll(/\S+/gu)),out=[];
   const abbrev=/^(?:[A-Za-z]\.|(?:Mr|Mrs|Ms|Dr|Prof|Sr|Jr|St|vs|etc|No|Ltd|Inc)\.|(?:[A-Za-z]\.){2,})$/i;
   let at=0;
   while(at<tokens.length){
    // After a short start, a medium part gives the long ones time to arrive.
    const start=tokens[at].index,target=Math.min(hard,out.length===0?firstTarget:out.length===1&&firstTarget<1100?500:1100);
    let limit=at;
    while(limit<tokens.length&&tokens[limit].index+tokens[limit][0].length-start<=hard)limit++;
    if(limit===at){
     const token=tokens[at++];out.push(...speechSlices(token[0],hard,160).map(p=>({...p,start:p.start+token.index})));continue;
    }
    let end=limit;
    if(limit<tokens.length||tokens[limit-1].index+tokens[limit-1][0].length-start>target){
     let before=-1,after=-1;
     for(let n=at;n<limit;n++){
      const t=tokens[n],stop=t.index+t[0].length,next=tokens[n+1];
      const paragraph=next&&/\n\s*\n/.test(src.slice(stop,next.index));
      const word=t[0].replace(/["'”’\])}]+$/u,'');
      const sentence=/[.!?…]$/u.test(word)&&!abbrev.test(word);
      if(!paragraph&&!sentence)continue;
      if(stop-start<=target)before=n+1;
      else if(after<0)after=n+1;
     }
     // Avoid starting a separate utterance for a tiny trailing fragment.
     if(limit===tokens.length&&before>at&&tokens.length-before<=2)end=limit;
     else if(before>at&&(tokens[before-1].index+tokens[before-1][0].length-start>=target*.4||after<0))end=before;
     else if(after>at)end=after;
     else if(target<hard){let near=at;while(near<limit&&tokens[near].index+tokens[near][0].length-start<=target)near++;if(near>at)end=near;}
     if(end<limit&&tokens.length-end<=2)end=limit;
     if(end===limit&&limit<tokens.length&&tokens.length-limit<=2&&limit-at>8)end=limit-5;
    }
    const last=tokens[end-1];
    out.push({text:src.slice(start,last.index+last[0].length),start});at=end;
   }
   return out;
  }
  function createPracticeSpeech({synth,createUtterance,configure,onState,onError,onComplete=()=>{},onWord=()=>{},wordMode=()=>false,onNoBoundary=()=>{},onBackwardBoundary=()=>false}){
   let parts=[],index=0,offset=0,state='idle',generation=0,utterance=null,isolated=false,estimateTimer=null,seekRate=1,source='';
   function clearEstimate(){if(estimateTimer!==null){clearInterval(estimateTimer);estimateTimer=null;}}
   function setState(next){state=next;if(next==='idle')onWord(null);onState(state)}
   function invalidate(){generation++;clearEstimate();utterance=null;synth.cancel()}
   function next(){
    if(index>=parts.length){setState('idle');onComplete();return}
    const token=++generation,part=parts[index],base=offset,u=createUtterance(part.text.slice(base));let boundaries=0;utterance=u;configure(u);seekRate=Math.max(.25,Number(u.rate)||1);
    const current=()=>token===generation&&state==='playing';
    u.onstart=()=>{if(!current())return;const tokens=Array.from(u.text.matchAll(/[\p{L}\p{N}\p{M}]+(?:['’\-][\p{L}\p{N}\p{M}]+)*/gu));if(!tokens.length){onWord(null);return}onWord(part.start+base+tokens[0].index);if(isolated||tokens.length<2)return;let j=1;const rate=Math.max(.25,Number(u.rate)||1);estimateTimer=setInterval(()=>{if(!current()||boundaries||j>=tokens.length){clearEstimate();return}offset=base+tokens[j++].index;onWord(part.start+offset)},400/rate)};
    u.onboundary=e=>{if(!current()||e.name==='sentence')return;if(Number.isInteger(e.charIndex)&&e.charIndex>=0&&base+e.charIndex<part.text.length){const pos=base+e.charIndex;clearEstimate();offset=pos;boundaries++;onWord(part.start+pos)}};
    u.onend=()=>{if(!current())return;clearEstimate();if(!isolated&&boundaries===0&&/\s/u.test(part.text.slice(base)))onNoBoundary();index++;offset=0;next()};
    u.onerror=e=>{if(!current())return;clearEstimate();setState('idle');onError(e)};try{synth.speak(u)}catch(e){if(current()){setState('idle');onError(e)}};
   }
   return {start(text){invalidate();onWord(null);isolated=!!wordMode();source=String(text);parts=isolated?speechSlices(text,150,1):naturalSpeechSlices(text,150,220);index=0;offset=0;if(!parts.length){setState('idle');return}setState('playing');next()},pause(){if(state!=='playing')return;invalidate();setState('paused')},resume(){if(state!=='paused')return;setState('playing');next()},skip(seconds){if(!['playing','paused'].includes(state)||!parts.length)return;const wasPlaying=state==='playing',pos=parts[index].start+offset,tokens=Array.from(source.matchAll(/\S+/gu));if(!tokens.length)return;let i=tokens.findIndex(m=>m.index+m[0].length>pos);if(i<0)i=tokens.length-1;const destination=i+Math.round(seconds*seekRate*2.5);if(destination<0&&onBackwardBoundary(destination/(seekRate*2.5)))return;const target=tokens[Math.max(0,Math.min(tokens.length-1,destination))].index;invalidate();index=Math.max(0,parts.findIndex(p=>p.start+p.text.length>target));offset=Math.max(0,target-parts[index].start);onWord(parts[index].start+offset);if(wasPlaying)next();},stop(){invalidate();parts=[];source='';index=0;offset=0;setState('idle')},get state(){return state}};
  }
  return Object.freeze({speechSlices, naturalSpeechSlices, createPracticeSpeech});
})();
