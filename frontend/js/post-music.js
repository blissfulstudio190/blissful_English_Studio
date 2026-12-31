// Background music on Toofish posts. The picker and the one-at-a-time player are the journal's
// (journal-music.js), which loads with the study bundle: at once for a member, and for a visitor
// only when a post on screen has music. A post keeps a validated track and, for Studio tracks, a clip.
const postMusicNode=(tag,text='',cls='')=>make(tag,cls,text);
const postMusicButton=(label,fn,cls='secondary')=>button(label,cls,fn);
const postMusicReady=()=>typeof journalFeedMusic==='function'?Promise.resolve():ensureStudioScripts({student,teacher:admin},true);
let postMusicPicker=null;
// The hidden field carries the choice through the editor's unsaved-changes check and its save.
function setPostMusic(form,music=null){
 if(!form.elements.music)return;
 postMusicPicker?.pause();postMusicPicker=null;
 form.elements.music.value=JSON.stringify(music||null);
 form.querySelector('.post-music-editor').replaceChildren();
 mountPostMusicPicker(form);
}
function mountPostMusicPicker(form){
 const host=form.querySelector('.post-music-editor'),field=form.elements.music;
 if(postMusicPicker||!canManagePosts()||!postEditorActive('inlineDailyEditor')&&!form.closest('details')?.open)return;
 postMusicReady().then(()=>{
  if(postMusicPicker||!canManagePosts()||typeof journalMusic!=='function')return;
  const picker=postMusicPicker=journalMusic(postMusicNode,postMusicButton,JSON.parse(field.value),
   ()=>{const {selection}=picker;field.value=JSON.stringify(selection.track?selection:null);field.dispatchEvent(new Event('input',{bubbles:true}))},
   ()=>picker===postMusicPicker&&host.isConnected&&canManagePosts(),()=>'',journalSoundPreferences(qaIdentity));
  // The clip's required time fields belong to the picker. Left in the post form, they would block saving.
  for(const input of picker.panel.querySelectorAll('input,select'))input.setAttribute('form','');
  host.replaceChildren(picker.toggle,picker.panel);
 }).catch(error=>{host.replaceChildren(make('p','tiny',error.message))});
}
function collectPostMusic(form,post){
 if(!form.elements.music)return;
 postMusicPicker?.pause();
 post.music=JSON.parse(form.elements.music.value||'null');
}
// The list and the opened post each have a player, and only the one in front may play.
const postSounds={};
const postSoundState=open=>postSounds[open]||={player:null,cards:[]};
function addPostMusic(card,post,open){
 const row=make('div','post-music');
 if(post.music)(card.querySelector(':scope > .post-slides-side')||card.querySelector(':scope > .post-slides')||card).append(row);
 postSoundState(open).cards.push([card,post,row]);
}
function clearPostMusic(open){
 const state=postSoundState(open);state.cards=[];state.player?.clear();
}
function playPostMusic(open){
 const state=postSoundState(open),cards=state.cards;
 if(state.playing===cards){state.player?.restore();return}
 if(!cards.some(([,post])=>post.music))return;
 postMusicReady().then(()=>{
  if(state.cards!==cards||typeof journalFeedMusic!=='function')return;
  state.player||=journalFeedMusic($(open?'#dailyPostPopupBody':'#dailyPosts'),postMusicButton,
   ()=>currentStudioView==='dailyBeatitudes'&&!!$('#dailyPostPopup')?.open===open,journalSoundPreferences(qaIdentity));
  if(state.playing!==cards){
   state.playing=cards;
   // A post without music is added too, so scrolling to it ends the previous song.
   for(const [card,post,row] of cards)state.player.add(card,post.music,row);
   state.player.resolve(cards.map(([,post])=>post));
  }
  state.player.restore();
 }).catch(()=>{});
}
if(document.getElementById('dailyAdminForm')?.elements.music){
 const form=document.getElementById('dailyAdminForm');
 // The form moves into its fold-out after this runs, and toggle does not bubble.
 document.addEventListener('toggle',event=>{if(event.target.contains(form))mountPostMusicPicker(form)},true);
 // The picker's search box sits inside the post form; Enter there must not publish the post.
 form.querySelector('.post-music-editor').addEventListener('keydown',event=>{if(event.key==='Enter'&&event.target.matches('input'))event.preventDefault()});
}
