// The song of a shared journal, played with its story. Only the clip its writer agreed to share arrives here.
// It starts by itself when sound is on, as in the shared journals, and the same choice is remembered for both.
// Apple's player starts only from its own button, so opening it holds the card.
const storyMusic=(()=>{
 let audio=null,fade=null,song=null,run=0,quiet=false;
 const sound=()=>journalSoundPreferences(qaIdentity);
 const allowed=()=>sound().get('enabled',true);
 function label(on,failed=false){
  const post=song?.post;if(!post?.button)return;
  post.button.setAttribute('aria-pressed',String(on));
  post.button.title=journalSong(song.clip.track).title+' · '+(failed?'재생 실패':on?'소리 끄기':'재생');
  post.button.setAttribute('aria-label',post.button.title);
  post.action.textContent=failed?'재생 실패':'';
 }
 function player(){
  if(audio)return;
  audio=new Audio();audio.preload='none';fade=journalAudioFade(audio);
  audio.ontimeupdate=()=>{if(song&&audio.dataset.track===song.clip.track)loopJournalClip(audio,song.clip)};
  audio.onended=()=>{if(song?.on)start()};
 }
 function silence(){run++;fade?.cancel();audio?.pause()}
 function start(){
  const mine=song,turn=++run,here=()=>mine===song&&turn===run;
  player();mine.on=true;label(true);
  // The shared journals behind the story stop their own song.
  document.dispatchEvent(new Event('studio:journal-preview'));
  fade.cancel();audio.volume=0;
  playJournalClip(audio,mine.clip,here).then(()=>{if(here())fade.to(sound().get('volume',40)/100);else if(!song?.on||quiet)audio.pause()}).catch(error=>{
   // A browser that keeps sound for a tap leaves the button ready.
   if(here()&&error.name!=='AbortError'){mine.on=false;label(false,error.name!=='NotAllowedError')}
  });
 }
 function toggle(){
  const on=!song.on;sound().set('enabled',on);
  if(on)start();else{song.on=false;silence();label(false)}
 }
 function stop(){silence();song?.post?.stop?.();song=null}
 // The row for one card. Drawing the same card again keeps its row, so the song goes on.
 function show(id,clip,hold){
  if(song?.id===id)return song.row;
  stop();if(!clip)return null;
  const mine=song={id,clip,row:make('div','post-music story-music'),on:false};
  postMusicReady().then(()=>{
   if(mine!==song||!journalSong(clip.track))return;
   const post=mine.post=mountJournalMusic(mine.row,mine.row,clip.track,postMusicButton,toggle,null,expanded=>{
    if(!expanded){post.stop();hold(false);return}
    document.dispatchEvent(new Event('studio:journal-preview'));post.setExpanded(true);hold(true)
   });
   if(post.slot){resolveJournalSongs([clip.track]).then(()=>{if(mine===song)post.refresh()}).catch(()=>{});return}
   label(false);if(allowed()&&!quiet)start();else mine.waiting=allowed()
  }).catch(()=>{});
  return mine.row
 }
 // A held card is silent, and its song goes on from the same place.
 function pause(on){
  if(quiet===on)return;quiet=on;
  if(on){if(song?.on)audio.pause();return}
  if(song?.waiting){song.waiting=false;start()}
  else if(song?.on)audio.play().then(()=>fade.to(sound().get('volume',40)/100)).catch(()=>{})
 }
 return {show,stop,pause}
})();
