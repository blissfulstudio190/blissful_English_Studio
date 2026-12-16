/* Dependency-independent device speech engine. No studio account, DOM, or API state. */
const StudioSpeechEngine = (() => {
  function speechSlices(text,maxChars=150,maxWords=32){
   const src=String(text||''),tokens=Array.from(src.matchAll(/\S+/gu)),out=[];let first=-1,last=0,count=0;
   function flush(){if(first>=0)out.push({text:src.slice(first,last),start:first});first=-1;count=0;}
   for(const m of tokens){const start=m.index,end=start+m[0].length;if(first>=0&&(count>=maxWords||end-first>maxChars))flush();if(m[0].length>maxChars&&maxWords!==1){flush();let at=start;for(const cp of m[0]){if(last<at)last=at;if(first<0)first=at;if(last+cp.length-first>maxChars)flush();if(first<0)first=at;at+=cp.length;last=at}flush();continue}if(first<0)first=start;last=end;count++;}flush();return out;
  }
  function createPracticeSpeech({synth,createUtterance,configure,onState,onError,onComplete=()=>{},onWord=()=>{},wordMode=()=>false,onNoBoundary=()=>{}}){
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
   return {start(text){invalidate();onWord(null);isolated=!!wordMode();source=String(text);parts=speechSlices(text,150,isolated?1:32);index=0;offset=0;if(!parts.length){setState('idle');return}setState('playing');next()},pause(){if(state!=='playing')return;invalidate();setState('paused')},resume(){if(state!=='paused')return;setState('playing');next()},skip(seconds){if(!['playing','paused'].includes(state)||!parts.length)return;const wasPlaying=state==='playing',pos=parts[index].start+offset,tokens=Array.from(source.matchAll(/\S+/gu));if(!tokens.length)return;let i=tokens.findIndex(m=>m.index+m[0].length>pos);if(i<0)i=tokens.length-1;const target=tokens[Math.max(0,Math.min(tokens.length-1,i+Math.round(seconds*seekRate*2.5)))].index;invalidate();index=Math.max(0,parts.findIndex(p=>p.start+p.text.length>target));offset=Math.max(0,target-parts[index].start);onWord(parts[index].start+offset);if(wasPlaying)next();},stop(){invalidate();parts=[];source='';index=0;offset=0;setState('idle')},get state(){return state}};
  }
  return Object.freeze({speechSlices, createPracticeSpeech});
})();
