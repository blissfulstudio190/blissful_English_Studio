// Shared lightweight playback utilities: one player, no overlapping fades.
function journalAudioFade(audio){
 let frame=0,epoch=0;
 function cancel(){epoch++;cancelAnimationFrame(frame);frame=0}
 function to(volume,done){
  cancel();const version=epoch,start=audio.volume,target=Math.max(0,Math.min(1,volume));
  if(start===target||typeof matchMedia==='function'&&matchMedia('(prefers-reduced-motion: reduce)').matches){audio.volume=target;done?.();return}
  const begin=performance.now();
  function tick(now){
   if(version!==epoch)return;
   // A frame timestamp can be slightly earlier than the start of this fade.
   const fraction=Math.max(0,Math.min(1,(now-begin)/300));
   audio.volume=start+(target-start)*fraction;
   if(fraction<1)frame=requestAnimationFrame(tick);else{frame=0;done?.()}
  }
  frame=requestAnimationFrame(tick);
 }
 return {cancel,to};
}
function journalSoundPreferences(owner){
 const key=()=> 'studio:journal-sound:'+owner();
 return {
  get(name,fallback){try{return JSON.parse(localStorage.getItem(key())||'{}')[name]??fallback}catch{return fallback}},
  set(name,value){try{const k=key(),data=JSON.parse(localStorage.getItem(k)||'{}');data[name]=value;localStorage.setItem(k,JSON.stringify(data))}catch{}}
 };
}
// Real measured RMS from decoded samples; never invent a waveform for a remote track.
function journalWaveRms(samples,count=76){
 const bars=[];let peak=0;
 for(let i=0;i<count;i++){const start=Math.floor(i*samples.length/count),end=Math.floor((i+1)*samples.length/count);let sum=0;for(let j=start;j<end;j++)sum+=samples[j]*samples[j];const rms=Math.sqrt(sum/Math.max(1,end-start));bars.push(rms);peak=Math.max(peak,rms)}
 return bars.map(value=>Math.round(peak?15*value/peak:0).toString(16)).join('');
}
async function journalLoadWave(url,signal){
 const cap=5*1024*1024;
 const response=await fetch(url,{signal,credentials:'omit',referrerPolicy:'no-referrer'});
 if(!response.ok||Number(response.headers.get('content-length'))>cap||!response.body)throw Error('파형을 불러올 수 없어요.');
 const reader=response.body.getReader(),chunks=[];let size=0;
 try{while(true){const {done,value}=await reader.read();if(done)break;size+=value.byteLength;if(size>cap){await reader.cancel();throw Error('파형 파일이 너무 커요.')}chunks.push(value)}}finally{reader.releaseLock()}
 const bytes=new Uint8Array(size);let offset=0;for(const chunk of chunks){bytes.set(chunk,offset);offset+=chunk.byteLength}
 const Context=window.AudioContext||window.webkitAudioContext;if(!Context)throw Error('파형을 지원하지 않는 브라우저입니다.');
 const context=new Context();try{const decoded=await context.decodeAudioData(bytes.buffer);return journalWaveRms(decoded.getChannelData(0))}finally{await context.close()}
}

// One active preview across editors. Study audio claims focus without retaining old DOM nodes.
let activeJournalPreview=null;
function stopJournalPreview(){
 const stop=activeJournalPreview;activeJournalPreview=null;stop?.();
}
if(typeof document!=='undefined'){
 document.addEventListener('studio:study-playback',stopJournalPreview);
 document.addEventListener('studio:journal-playback',stopJournalPreview);
}
