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
// One active preview across editors. Study audio claims focus without retaining old DOM nodes.
let activeJournalPreview=null;
function stopJournalPreview(){
 const stop=activeJournalPreview;activeJournalPreview=null;stop?.();
}
if(typeof document!=='undefined'){
 document.addEventListener('studio:study-playback',stopJournalPreview);
 document.addEventListener('studio:journal-playback',stopJournalPreview);
}
