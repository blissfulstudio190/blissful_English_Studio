// The waveform is the normalized RMS of 76 equal windows from each bundled loop.
const journalTracks={
  spring:{genre:'classical',title:'Spring · Allegro',artist:'Vivaldi · Modena Chamber Orchestra',mood:'비발디 봄',seconds:45,wave:'5cdb8dba8ba962335467658654bdfcbcdbcc7a78234676777778967566654457665754356531'},
  winter:{genre:'classical',title:'Winter · Largo',artist:'Vivaldi · Modena Chamber Orchestra',mood:'비발디 겨울',seconds:45,wave:'13ce9cccaca9886abbaaadb9bc8897ccbdfcdface98bba7eeacfb8aaa889a68a987ce9aa9773'},
  variation1:{genre:'classical',title:'Goldberg Variation 1',artist:'Bach · Shelley Katz',mood:'바흐 피아노',seconds:45,wave:'169d88b8b6ba77b8ca6cdc8bc898887ab68a9adfac988acaaad8bb7a8ca788ab97bbc8786631'},
  variation25:{genre:'classical',title:'Goldberg Variation 25',artist:'Bach · Shelley Katz',mood:'바흐 피아노',seconds:45,wave:'49895c87883535678c8c47554545def6c43223579a959583656aaa84426465757a5b9e7e8541'},
  rain:{genre:'rainy',title:'Window Rain',mood:'빗소리',seconds:21,wave:'ea966a4629c88474330fa96562529c88474451ea966a5529c89474330fa96573629c88474551'},
  acoustic:{genre:'acoustic',title:'Cedar Strings',mood:'어쿠스틱',seconds:17,wave:'fba758353ae99676440eb97573539d99675340fca758353aea9676440eb97573539d99675340'},
  grace:{genre:'worship',title:'Quiet Grace',mood:'묵상',seconds:25,wave:'e9957a362ad88474440fa9556162ac88373440f9957a462ad88474440fa9556262ac88374440'},
  morning:{genre:'happy',title:'Morning Light',mood:'산뜻한 아침',seconds:15,wave:'fb97583629d9a585461fba7583529e9a585440fba7584629d9a586561fba8583529e9a585440'},
  breeze:{genre:'calm',title:'Soft Breeze',mood:'편안한 오후',seconds:18,wave:'fb97572629d99574340fa97572529d89474340fb97573629d99574340fa97573529d99474340'},
  moonlight:{genre:'calm',title:'Moonlight',mood:'잔잔한 밤',seconds:24,wave:'e98546252ac88373440fa9646252ac88373440e98546252ac88374440fa9646252ac88374440'},
  lasttram:{genre:'jazz',title:'Last Tram',seconds:20,wave:'fa65bcaa9aa996da667fa88ac787aa897db767e977ac89aba996c9699e985ab799bb996db767'},
  blueink:{genre:'jazz',title:'Blue Ink',seconds:24,wave:'f887bc7a8a8859b9867e875bc7a8aa994d96a9f886bd7b9ba895d96a8e875bb6b9aa959c8448'},
  palmlane:{genre:'bossaNova',title:'Palm Lane',seconds:18,wave:'e89bcbbb9aba9dc9ac9f99bcbb9abbaacc8887f99adcc9aba99cc9ab8f99acbbbabb97ec8a99'},
  tangerine:{genre:'bossaNova',title:'Tangerine Bay',seconds:21,wave:'e98cdcc9bccb8ec89b9e88bcbbaaab94dc99bae98bcba9abba9db8ab9f99bcbbaaab97eb8a99'},
  nightbus:{genre:'lofi',title:'Night Bus',seconds:26,wave:'e748a5e84dc77999a42e74795d83cb636ca932f785b9ca5db67aa9b52f885b8aa5db68aa9c64'},
  postcards:{genre:'lofi',title:'Faded Postcards',seconds:24,wave:'e756d9bb9b9636daca4d7b7a8ab6ca746dab84f75a96c76bb888b8ba5e897c9cb8dba97daa40'},
  smallhours:{genre:'piano',title:'Small Hours',seconds:25,wave:'eb9b87ba8bc9a999b87dab9898a8ba776c9765f9c8898b9ba9c8b8ba6e8c9aa8a8bb9ba97766'},
  glassriver:{genre:'piano',title:'Glass River',seconds:22,wave:'fab99a9a9cbab9b8765d9a8988b9aa89988a96eab99a9b9da8a987a76e998aa9a8ca9a889b88'},
  lilac:{genre:'classical',title:'Lilac Waltz',seconds:19,wave:'eac999cd9cc9ac88e86f9bbbacf9ba8bd99e84facccabdacbaccc8ea7e9bddacc8cb8bc78d74'},
  starlit:{genre:'classical',title:'Starlit Courtyard',seconds:23,wave:'d9a9898979a9a7978a6daba77797ab98777975d9aa8a7a9ab88976976fb9879897ab98866864'},
  footpath:{genre:'acoustic',title:'Hilltop Footpath',seconds:20,wave:'fab9ac7b8ca8b8ca765d9b98a6b8b98c8b9655d9b9ba9a9cb9c7b9aa6d9a8897b8ba8c9a7664'},
  paperboat:{genre:'acoustic',title:'Paper Boat',seconds:21,wave:'fb8c96a97cdab8c9ba6e96b87a86bb78977b74e9aa9a7b8cdaab88c85faca9a7b8bb89a68fa6'},
  cornerseat:{genre:'cafe',title:'Corner Seat',seconds:22,wave:'e797bc9a7cbac6ea645f998bc9a8bb9b7eb9a7f898bc9a8cb869caa77f9a9bd7a8ba7c6ea745'},
  oatmilk:{genre:'cafe',title:'Oat Milk',seconds:24,wave:'e8479988599785c9588f977ab698a9742ca645e988bc797a9786c9677e866ad8a8a9775da535'},
 };

// Only numeric provider IDs are stored. Render the official Apple player
// in its own origin. No provider audio enters the local clip or export path.
const isAppleSong=id=>typeof id==='string'&&/^apple:[1-9][0-9]{3,11}$/.test(id);
const appleSongs=new Map(),openSongs=new Map();
const isOpenSong=id=>typeof id==='string'&&/^open:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/.test(id);
function openMusicApproved(song){
 return !!song?.verified&&typeof song.media==='string'&&/^https:\/\/upload\.wikimedia\.org\/wikipedia\/commons\//.test(song.media);
}
function rememberOpenSongs(items){
 const songs=(items||[]).filter(song=>isOpenSong(song.track)&&song.title);
 // A search hit is metadata only. It must not discard a verified player URL.
 for(const song of songs){
  if(openMusicApproved(song)||!openMusicApproved(openSongs.get(song.track)))openSongs.set(song.track,song);
 }
 return songs;
}
async function openMusicCatalog(params){
 const data=await studioJsonRequest('diary/open-music?'+new URLSearchParams(params),undefined,undefined,{noStore:true});
 return {items:rememberOpenSongs(data.items),hasMore:data.has_more===true};
}
async function verifyOpenSong(track){
 const data=await studioJsonRequest('diary/open-music/verify',{track},undefined,{noStore:true});
 if(!openMusicApproved(data.item))throw Error('원본 음원 정보를 확인할 수 없어요.');
 rememberOpenSongs([data.item]);return data.item;
}
function openMusicCredit(id){
 const song=openSongs.get(id);
 const credit=document.createElement('span');credit.className='music-credit tiny';
 if(!openMusicApproved(song))return credit;
 const link=(url,text)=>{const a=document.createElement('a');a.href=url;a.target='_blank';a.rel='noopener noreferrer';a.textContent=text;return a};
 credit.append(document.createTextNode(song.title+' · '+song.artist+' · '),
  link(song.license,song.license.includes('/zero/')?'CC0':'CC BY '+song.license.split('/').filter(Boolean).at(-1)),
  document.createTextNode(' · '),link(song.source,'원본'),document.createTextNode(' · 구간 편집'));
 return credit;
}
function journalSong(id){
 if(isAppleSong(id))return appleSongs.get(id)||{title:'Apple Music',artist:'Apple Music'};
 if(isOpenSong(id))return openSongs.get(id)||{title:'Open Music',artist:'',seconds:0};
 return Object.hasOwn(journalTracks,id)?journalTracks[id]:null;
}
async function journalCatalog(params){
 const data=await studioJsonRequest('diary/music?'+new URLSearchParams(params),undefined,undefined,{noStore:true});
 const songs=(data.items||[]).filter(item=>isAppleSong(item.track)&&item.title);
 for(const song of songs)appleSongs.set(song.track,song);
 return songs;
}
async function resolveJournalSongs(ids){
 const unique=[...new Set(ids)];
 const missing=unique.filter(id=>isAppleSong(id)&&!appleSongs.has(id)),open=unique.filter(isOpenSong);
 await Promise.all([
  (async()=>{for(let n=0;n<missing.length;n+=25)await journalCatalog({ids:missing.slice(n,n+25).map(id=>id.slice(6)).join(',')})})(),
  (async()=>{for(let n=0;n<open.length;n+=25){
   const batch=open.slice(n,n+25);
   const {items}=await openMusicCatalog({ids:batch.join(',')});
   const found=new Set(items.map(song=>song.track));
   batch.filter(id=>!found.has(id)).forEach(id=>openSongs.delete(id));
  }})()
 ]);
}
function applePlayer(id,{showLink=true}={}){
 if(!isAppleSong(id))throw Error('음악 번호를 확인해 주세요.');
 const box=document.createElement('div'),frame=document.createElement('iframe');
 box.className='journal-apple-player';
 frame.title='Apple Music · '+journalSong(id).title;
 frame.src='https://embed.music.apple.com/us/song/'+id.slice(6);
 frame.allow='encrypted-media';frame.referrerPolicy='no-referrer';frame.height='175';
 box.append(frame);
 if(!showLink)return box;
 const link=document.createElement('a');
 link.href='https://music.apple.com/us/song/'+id.slice(6);
 link.target='_blank';link.rel='noopener noreferrer';link.textContent='Apple Music에서 열기 ↗';
 box.append(link);return box;
}

function journalClipStart(total,length,seconds){
 return Math.round(Math.max(0,Math.min(Math.max(0,total-length),seconds)));
}
function journalClipPointerStart(total,length,pointer,grabOffset){
 return journalClipStart(total,length,pointer*total-grabOffset);
}
function playJournalClip(audio,clip){
 const song=journalSong(clip.track);
 if(isOpenSong(clip.track)&&!openMusicApproved(song))return Promise.reject(Error('음원을 사용할 수 없어요.'));
 if(!song||isAppleSong(clip.track))return Promise.reject(Error('음원을 사용할 수 없어요.'));
 const src=isOpenSong(clip.track)?song.media:'/static/journal/'+clip.track+'.mp3';
 if(audio.dataset.track!==clip.track||audio.dataset.source!==src){audio.dataset.track=clip.track;audio.dataset.source=src;audio.src=src}
 audio.currentTime=clip.start||0;
 return audio.play();
}
function loopJournalClip(audio,clip){
 if(clip?.length&&audio.currentTime>=clip.start+clip.length)audio.currentTime=clip.start;
}

function journalMusic(node,b,initial,changed,active,recommend,preferences){
 const tracks=journalTracks;
 let editing=false;
 const time=s=>Math.floor(s/60)+':'+String(s%60).padStart(2,'0');
 const duration=choice=>choice.length||journalSong(choice.track).seconds;
 const range=choice=>choice.length?time(choice.start)+' – '+time(choice.start+choice.length):'전체 곡';
 let selection={},draft={},playing=null,frame=0;
 if(initial?.track&&journalSong(initial.track)){
  selection={track:initial.track};
  if(initial.length)Object.assign(selection,{start:initial.start,length:initial.length});
 }
 const panel=node('div','','journal-music'),audio=node('audio'),sheet=node('dialog','','music-sheet');
 const toggle=b('음악 추가',open),attached=node('div','','music-row'),notice=node('p','','tiny');
 const heading=node('div','','music-heading'),title=node('h3','음악 선택');
 const cancel=b('취소',()=>sheet.close(),'music-cancel'), done=b('완료',()=>commit(draft),'music-confirm');
 const search=node('input'),list=node('div','','music-list'),empty=node('p','검색 결과가 없어요.','tiny');
 const library=node('div','','music-library'),back=b('‹ 곡 목록',browse,'music-back');
 const current=node('div','','music-current'),clipPlay=b('',()=>play(draft),'music-play');
 const hint=node('span','파형에서 선택 영역을 드래그하세요','tiny');
 const editor=node('div','','music-clip'),lengths=node('div','','music-lengths'),wave=node('div','','music-wave');
 const bars=node('div','','music-bars'),slider=node('input'),windowBox=node('span','','music-window');
 const cursor=node('span','','music-cursor'),interval=node('output'),timeline=node('div','','music-timeline'),totalTime=node('span'),error=node('p','','tiny');
 timeline.append(node('span','0:00'),interval,totalTime);
 const rows=[],clipControls=node('div'),external=node('div');
 const progress=node('p','','tiny');progress.setAttribute('role','status');
 let searchTimer,searchVersion=0,waveRequest=null;
 const fade=journalAudioFade(audio),waveCache=new Map();
 const waveform=b('파형 불러오기',loadWave,'music-length');
 const alternative=b('Studio 음원 보기',()=>{browse();selectFilter('studio')},'music-length');alternative.hidden=true;
 function cancelWave(){waveRequest?.abort();waveRequest=null}
 async function loadWave(){
  const track=journalSong(draft.track),id=draft.track;if(!openMusicApproved(track)||track.seconds>90)return;
  cancelWave();const request=new AbortController();waveRequest=request;waveform.disabled=true;waveform.textContent='불러오는 중…';
  try{const measured=await journalLoadWave(track.media,request.signal);if(request===waveRequest&&draft.track===id){waveCache.set(id,measured);paint()}}catch{if(request===waveRequest)waveform.textContent='파형을 사용할 수 없어요'}finally{if(request===waveRequest){waveRequest=null;waveform.disabled=false}}
 }

 const ids=name=>{
  const stored=preferences.get(name,[]);
  return Array.isArray(stored)?stored.filter(id=>typeof id==='string'&&journalSong(id)):[];
 };
 const favorites=new Set(ids('favorites'));
 let recent=ids('recent');
 // Each filter owns its label and discovery source; genre search uses the displayed label.
 const categories={
  all:{label:'All',source:'all'},
  studio:{label:'Studio',source:'studio'},open:{label:'Open Music',source:'open'},
  favorites:{label:'Favorites',source:'personal'},recent:{label:'Recent',source:'personal'},
  kr:{label:'K-Pop',source:'chart'},us:{label:'Pop',source:'chart'},
  jazz:{label:'Jazz',source:'genre',ko:'재즈'},
  bossaNova:{label:'Bossa Nova',source:'genre',ko:'보사노바'},
  lofi:{label:'Lo-fi',source:'genre',ko:'로파이'},
  piano:{label:'Piano',source:'local',ko:'피아노'},
  classical:{label:'Classical',source:'local',ko:'클래식'},
  acoustic:{label:'Acoustic',source:'local',ko:'어쿠스틱'},
  cafe:{label:'Café Music',source:'local',ko:'카페',query:'cafe music'},
  happy:{label:'Happy',source:'local'},calm:{label:'Calm',source:'local'},
  rainy:{label:'Rainy',source:'local'},worship:{label:'Worship',source:'local'}
 };
 const genres=Object.entries(categories).filter(([,item])=>['chart','genre','local'].includes(item.source));
 const genre=node('select','','music-genre'),tools=node('div','','music-discovery');
 genre.setAttribute('aria-label','음악 장르');
 genre.add(new Option('모든 장르',''));
 for(const [key,item] of genres)genre.add(new Option(item.label,key));
 genre.onchange=()=>{pause();if(filter==='all')search.value='';refreshLibrary()};
 const more=b('곡 더 보기',()=>loadMore(),'music-more');
 more.hidden=true;
 const normalize=text=>text.toLowerCase().replace(/é/g,'e').replace(/[\s-]+/g,'');
 const filters=node('div','','music-filters'),volume=node('input'),level=node('output');
 const volumeRow=node('label','음악 음량','music-volume');
 let filter='all',suggested='';
 volume.type='range';volume.min=0;volume.max=100;volume.value=preferences.get('volume',40);
 volume.setAttribute('aria-label','음악 음량');
 volume.oninput=()=>{fade.cancel();audio.volume=Number(volume.value)/100;level.textContent=volume.value+'%'};
 volume.onchange=()=>preferences.set('volume',Number(volume.value));
 volumeRow.append(volume,level);volume.oninput();audio.preload='none';
 for(const [id,{label,source}] of Object.entries(categories)){
  if(!['all','studio','open','personal'].includes(source))continue;
  const chip=b(label,()=>selectFilter(id),'music-length');
  chip.dataset.filter=id;filters.append(chip);
 }
 sheet.setAttribute('aria-label','음악 선택');
 toggle.setAttribute('aria-haspopup','dialog');
 search.type='search';search.maxLength=100;search.placeholder='곡명·가수 검색';search.setAttribute('aria-label','음악 검색');
 slider.type='range';slider.min=0;slider.step=1;slider.setAttribute('aria-label','음악 시작 지점');
 bars.setAttribute('aria-hidden','true');
 error.setAttribute('role','alert');notice.setAttribute('role','alert');
 function artwork(id){
  const song=journalSong(id);
  if(song.art){
   const image=node('img','','music-cover');image.alt='';image.loading='lazy';image.referrerPolicy='no-referrer';
   image.src=song.art;return image;
  }
  const art=node('span','','music-cover');art.dataset.track=id;
  if(song.genre)art.dataset.genre=song.genre;
  art.setAttribute('aria-hidden','true');return art;
 }
 function description(id,subtitle){
  const text=node('span','','music-copy');
  text.append(node('strong',journalSong(id).title),node('span',subtitle));return text;
 }
 function setPlay(button,id){
  const on=!!playing&&playing.track===id&&!audio.paused;
  button.textContent=on?'Ⅱ':'▶';
  button.setAttribute('aria-label',journalSong(id).title+(on?' 일시정지':' 미리 듣기'));
 }
 function updatePlay(){
  for(const row of rows)setPlay(row.listen,row.id);
  if(selection.track&&!isAppleSong(selection.track))setPlay(attachedPlay,selection.track);
  if(editing&&!isAppleSong(draft.track))setPlay(clipPlay,draft.track);
 }
 function pause(){
  cancelAnimationFrame(frame);fade.cancel();if(activeJournalPreview===pause)activeJournalPreview=null;playing=null;audio.pause();cursor.hidden=true;updatePlay();
 }
 function tick(){
  if(!playing||audio.paused)return;
  if(!active()||!panel.isConnected){pause();return}
  loopClip();
  cursor.hidden=!sheet.open||playing.track!==draft.track;
  cursor.style.left=Math.min(100,audio.currentTime/journalSong(playing.track).seconds*100)+'%';
  frame=requestAnimationFrame(tick);
 }
 function play(choice){
  if(playing?.track===choice.track){pause();return}
  pause();notice.textContent=error.textContent='';alternative.hidden=true;
  document.dispatchEvent(new Event('studio:journal-preview'));document.dispatchEvent(new Event('studio:journal-playback'));activeJournalPreview=pause;playing=choice;audio.volume=0;
  playJournalClip(audio,choice).then(()=>{if(playing===choice)fade.to(Number(volume.value)/100)}).catch(err=>{
   if(err.name==='AbortError'||playing!==choice)return;
   pause();alternative.hidden=!sheet.open;(sheet.open?error:notice).textContent='음악을 재생할 수 없어요. 다시 시도해 주세요.';
  });
 }
 audio.onplaying=()=>{cancelAnimationFrame(frame);updatePlay();tick()};
 audio.onpause=()=>{if(audio.paused)pause()};
 audio.onended=()=>pause();
 function loopClip(){
  loopJournalClip(audio,playing);
 }
 audio.ontimeupdate=loopClip;
 function browse(){
  pause();cancelWave();external.replaceChildren();editing=false;draft={...selection};
  title.textContent='음악 선택';volumeRow.hidden=false;library.hidden=false;editor.hidden=done.hidden=true;
  error.textContent='';
  if(sheet.open){
   sheet.scrollTop=libraryTop;
   const row=rows.find(r=>r.id===lastPick);
   (row&&!row.row.hidden?row.pick:search).focus({preventScroll:true});
  }
 }
 let lastPick='',libraryTop=0;
 function edit(choice){
  cancelWave();lastPick=choice.track;libraryTop=sheet.scrollTop;
  if(playing?.track!==choice.track)pause();
  draft=choice;editing=true;
  const apple=isAppleSong(draft.track);
  title.textContent=apple?'음악 선택':'구간 선택';library.hidden=true;editor.hidden=done.hidden=false;
  clipControls.hidden=volumeRow.hidden=apple;
  done.disabled=false;
  if(apple){
   external.replaceChildren(applePlayer(draft.track),node('p','Apple Music은 외부 플레이어로 재생됩니다. 시작 구간을 지정하려면 Studio 음원을 선택하세요.','tiny'));
   sheet.scrollTop=0;done.focus({preventScroll:true});return;
  }
  current.replaceChildren(artwork(draft.track),description(draft.track,journalSong(draft.track).artist||'Blissful Studio'),clipPlay);
  if(isOpenSong(draft.track))external.replaceChildren(openMusicCredit(draft.track));else external.replaceChildren();
  paint();updatePlay();sheet.scrollTop=0;clipPlay.focus({preventScroll:true});
 }
 async function choose(id){
  if(isOpenSong(id)){
   const token=++searchVersion;
   pause();more.disabled=false;progress.textContent='원본 라이선스 확인 중…';
   try{
    const song=await verifyOpenSong(id);
    if(!active()||!sheet.open||token!==searchVersion)return;
    progress.textContent='';
    const saved=id===selection.track&&selection.length&&selection.start+selection.length<=song.seconds;
    edit(saved?{...selection}:{track:id,start:0,length:song.seconds>=10?10:5});
   }catch(err){if(active()&&sheet.open&&token===searchVersion)progress.textContent=err.message}
   return;
  }
  edit(id===selection.track?{...selection}:isAppleSong(id)?{track:id}:{track:id,start:0,length:10});
 }
 async function preview(id){
  if(isOpenSong(id)&&!openMusicApproved(journalSong(id))){
   const token=searchVersion;progress.textContent='원본 라이선스 확인 중…';
   try{await verifyOpenSong(id);if(token!==searchVersion||!sheet.open||!active())return;progress.textContent='';play({track:id,start:0,length:Math.min(10,journalSong(id).seconds)})}catch(err){if(token===searchVersion)progress.textContent=err.message}return;
  }
  play(draft.track===id?draft:isOpenSong(id)?{track:id,start:0,length:Math.min(10,journalSong(id).seconds)}:{track:id});
 }
 function renderRows(ids,append=false){
  if(!append){rows.length=0;list.replaceChildren()}
  const seen=new Set(rows.map(row=>row.id));
  for(const id of ids){
   if(seen.has(id))continue;
   seen.add(id);
   const track=journalSong(id),apple=isAppleSong(id);
   const row=node('div','','music-row journal-track');
   const pick=b('',()=>choose(id),'music-pick');
   const listen=b('',()=>preview(id),'music-play');
   const subtitle=apple?track.artist+' · Apple Music':isOpenSong(id)?(track.artist||'Open Music')+' · '+(track.license?.includes('/zero/')?'CC0':'CC BY'):(track.genre===suggested?'추천 · ':'')+(track.artist||track.mood||categories[track.genre].label+' · Studio')+' · '+time(track.seconds);
   pick.append(artwork(id),description(id,subtitle));
   pick.setAttribute('aria-label',track.title+' 선택');
   pick.setAttribute('aria-pressed',String(id===selection.track));
   setPlay(listen,id);
   const star=b('',()=>{
    if(favorites.has(id))favorites.delete(id);else favorites.add(id);
    preferences.set('favorites',[...favorites]);paintStar();
    if(filter==='favorites')refreshLibrary();
   },'music-star');
   function paintStar(){
    star.textContent=favorites.has(id)?'★':'☆';star.setAttribute('aria-pressed',String(favorites.has(id)));
   }
   paintStar();star.setAttribute('aria-label',track.title+' 즐겨찾기');
   row.append(pick,star);if(!apple)row.append(listen);
   rows.push({id,row,pick,listen});list.append(row);
  }
  empty.hidden=rows.length>0;
 }
 let openQuery='',nextPage=1;
 async function loadMore(){
  const token=searchVersion,page=nextPage;
  const valid=()=>token===searchVersion&&active()&&sheet.open;
  if(more.disabled||filter!=='open'||!valid())return;
  more.disabled=true;progress.textContent='Open Music 검색 중…';
  try{
   const {items,hasMore}=await openMusicCatalog({q:openQuery,page});
   if(!valid())return;
   const count=rows.length;
   renderRows(items.map(song=>song.track),page>1);
   nextPage=page+1;more.hidden=!hasMore;
   progress.textContent=hasMore&&count===rows.length?'이 페이지에 추가할 수 있는 곡이 없어요.':'';
   if(hasMore)empty.hidden=true;
  }catch(err){
   if(!valid())return;
   empty.hidden=true;progress.textContent=err.message;
   alternative.hidden=rows.length>0;
  }finally{if(valid())more.disabled=false}
 }
 function refreshLibrary(){
  clearTimeout(searchTimer);
  const token=++searchVersion,term=search.value.trim();
  const valid=()=>token===searchVersion&&active()&&sheet.open;
  const categoryId=filter==='all'&&genre.value?genre.value:filter;
  const {label,source}=categories[categoryId];
  const personal=source==='personal',featured=source==='all'&&!term,open=source==='open';
  for(const chip of filters.children)chip.setAttribute('aria-pressed',String(filter===chip.dataset.filter));
  for(const option of genre.options){
   if(!option.value)continue;
   const item=categories[option.value];
   option.hidden=option.disabled=open?!item.ko:source==='studio'&&item.source==='chart';
  }
  genre.hidden=personal;more.hidden=alternative.hidden=true;more.disabled=false;
  progress.textContent='';list.scrollTop=sheet.scrollTop=0;
  if(open){
   const selected=categories[genre.value],alias=genres.find(([,item])=>item.ko===normalize(term))?.[1];
   const keyword=selected?.query||selected?.label||'',query=alias?.query||alias?.label||term;
   openQuery=(normalize(keyword)===normalize(query)?query:[keyword,query].filter(Boolean).join(' '))||'instrumental';
   nextPage=1;renderRows([]);empty.hidden=true;
   if(openQuery.length>100){progress.textContent='장르를 포함해 100자 이내로 검색해 주세요.';return}
   progress.textContent='Open Music 검색 중…';searchTimer=setTimeout(loadMore,term?480:0);return;
  }
  const params=featured?{chart:'us'}:source==='chart'?{chart:categoryId}:source==='genre'?{q:label}:source==='all'&&term?{q:term}:null;
  const preferred=preferences.get('preferredGenre','');
  const rank=id=>Number(tracks[id].genre===suggested)*4+Number(tracks[id].genre===preferred)*2+Number(recent.includes(id));
  const local=personal?[...(filter==='favorites'?favorites:recent)]:Object.keys(tracks).filter(id=>{
   const song=tracks[id];
   const category=categories[song.genre];
   return (!genre.value||genre.value===song.genre)&&
    [song.title,song.artist,song.mood,category.label,category.ko,journalMoods[song.genre]].some(text=>normalize(text||'').includes(normalize(term)));
  }).sort((a,b)=>rank(b)-rank(a));
  renderRows(featured?[]:local);
  if(personal?!local.some(id=>isOpenSong(id)||isAppleSong(id)&&!appleSongs.has(id)):!params)return;
  empty.hidden=true;progress.textContent='음악 검색 중…';
  searchTimer=setTimeout(async()=>{
   if(!valid())return;
   try{
    const remote=personal?await resolveJournalSongs(local):await journalCatalog(params);
    if(!valid())return;
    progress.textContent='';
    if(personal){renderRows(local);return}
    const matches=remote.map(item=>item.track);
    renderRows(featured?[...matches.slice(0,8),...local]:[...local,...matches]);
   }catch(err){
    if(valid()){
     if(featured)renderRows(local);
     empty.hidden=true;progress.textContent=err.message;
    }
   }
  },term?480:0);
 }
 function selectFilter(id,clearSearch=true){
  pause();filter=id;if(clearSearch){search.value='';genre.value=''}refreshLibrary();
 }
 search.oninput=()=>{
  if(filter==='open'||filter==='studio'){pause();refreshLibrary();return}
  genre.value='';selectFilter('all',false);
 };
 const attachedPlay=b('',()=>isOpenSong(selection.track)&&!openMusicApproved(journalSong(selection.track))?editSelected():play(selection),'music-play');
 function editSelected(){open();editCurrent()}
 function paintAttached(){
  const id=selection.track;
  journalMediaLabel(toggle,'music',id?'음악 변경':'음악 추가');
  attached.hidden=!id;
  if(!id){attached.replaceChildren();return}
  const edit=b('',editSelected,'music-pick');
  edit.append(artwork(id),description(id,isAppleSong(id)?journalSong(id).artist+' · Apple Music':range(selection)));
  const remove=b('×',()=>commit({}),'music-remove');remove.setAttribute('aria-label','음악 제거');
  setPlay(attachedPlay,id);attachedPlay.hidden=isAppleSong(id);attached.replaceChildren(edit,attachedPlay,remove);
  if(isOpenSong(id))attached.append(openMusicCredit(id));
 }
 function commit(choice){
  pause();selection={...choice};
  if(choice.track){
   recent=[choice.track,...recent.filter(id=>id!==choice.track)].slice(0,6);
   preferences.set('recent',recent);
   if(tracks[choice.track]?.genre)preferences.set('preferredGenre',tracks[choice.track].genre);
  }
  if(sheet.open)sheet.close();paintAttached();changed();
 }
 function open(){
  suggested=recommend();selectFilter('all');error.textContent=notice.textContent='';
  currentChoice.hidden=!selection.track;
  currentChoice.textContent=selection.track?(isAppleSong(selection.track)?'선택한 곡 · ':'구간 편집 · ')+journalSong(selection.track).title:'';
  browse();sheet.showModal();list.scrollTop=sheet.scrollTop=0;toggle.setAttribute('aria-expanded','true');
 }
 function editCurrent(){if(isOpenSong(selection.track))choose(selection.track);else edit({...selection})}
 const currentChoice=b('',editCurrent,'music-current-choice');
 sheet.onclose=()=>{
  if(sheet.open)return;
  clearTimeout(searchTimer);searchVersion++;cancelWave();external.replaceChildren();
  pause();editing=false;draft={};toggle.setAttribute('aria-expanded','false');
 };
 sheet.onclick=e=>{if(e.target===sheet&&e.clientY<sheet.getBoundingClientRect().top)sheet.close()};
 function changeRange(seek=true){
  const total=journalSong(draft.track).seconds, size=duration(draft), start=journalClipStart(total,size,draft.start||0);
  totalTime.textContent=time(total);
  slider.max=total-size;slider.value=start;slider.disabled=size===total;
  hint.hidden=slider.disabled;
  slider.setAttribute('aria-valuetext',range(draft));
  interval.textContent=range(draft);
  windowBox.style.left=start/total*100+'%';windowBox.style.width=size/total*100+'%';
  if(seek&&playing?.track===draft.track){playing=draft;audio.currentTime=start}
 }
 slider.oninput=()=>{draft.start=Number(slider.value);changeRange()};
 // Preserve where the finger grabbed the clip; tapping outside centers the clip.
 let clipDrag=null;
 function pointerFraction(e){const box=wave.getBoundingClientRect();return box.width?Math.max(0,Math.min(1,(e.clientX-box.left)/box.width)):0}
 function moveClip(e){
  if(clipDrag?.id!==e.pointerId)return;
  draft.start=journalClipPointerStart(journalSong(draft.track).seconds,duration(draft),pointerFraction(e),clipDrag.grab);
  changeRange(false);
 }
 wave.addEventListener('pointerdown',e=>{
  if(slider.disabled||!draft.track||isAppleSong(draft.track)||e.button!==0)return;
  const total=journalSong(draft.track).seconds,size=duration(draft),point=pointerFraction(e)*total,start=draft.start||0;
  clipDrag={id:e.pointerId,grab:point>=start&&point<=start+size?point-start:size/2};
  e.preventDefault();slider.focus({preventScroll:true});wave.setPointerCapture(e.pointerId);moveClip(e);
 });
 wave.addEventListener('pointermove',moveClip);
 function finishClip(e){
  if(clipDrag?.id!==e.pointerId)return;
  clipDrag=null;changeRange();
 }
 wave.addEventListener('pointerup',finishClip);
 wave.addEventListener('pointercancel',finishClip);
 wave.addEventListener('lostpointercapture',finishClip);
 function paint(){
  done.disabled=!draft.track;
  for(const {id,pick} of rows)pick.setAttribute('aria-pressed',String(id===draft.track));
  if(!draft.track)return;
  const track=journalSong(draft.track);
  lengths.replaceChildren();
  for(const seconds of (isOpenSong(draft.track)?[5,10,15]:[5,10,15,0])){
   if(seconds>track.seconds)continue;
   const choice=b(seconds?seconds+'초':'전체',()=>{
    if(seconds){draft.length=seconds;draft.start=Math.min(draft.start||0,track.seconds-seconds)}
    else{delete draft.length;delete draft.start}
    paint();
   },'music-length');
   choice.setAttribute('aria-pressed',String((draft.length||0)===seconds));lengths.append(choice);
  }
  const measured=track.wave||waveCache.get(draft.track)||'';
  hint.textContent=measured?'파형에서 선택 영역을 드래그하세요':'선택 영역을 드래그하세요';
  waveform.hidden=!!measured||!isOpenSong(draft.track)||track.seconds>90;waveform.textContent='파형 불러오기';
  bars.replaceChildren(...Array.from(measured,n=>{
   const bar=node('i');bar.style.height=(16+parseInt(n,16)*5)+'%';return bar;
  }));
  changeRange();
 }
 cancel.autofocus=true;
 heading.append(cancel,title,done);wave.append(bars,windowBox,cursor,slider);
 tools.append(search,genre);
 library.append(tools,filters,currentChoice,progress,list,empty,more);
 clipControls.append(current,lengths,wave,timeline,hint,waveform);
 editor.append(back,clipControls,external);
 sheet.append(heading,library,editor,volumeRow,error,alternative,node('p','공개 게시판에 음악을 함께 올리려면 게시할 때 선택해 주세요.','tiny'));
 panel.append(attached,audio,notice,sheet);

 paintAttached();
 if(isAppleSong(selection.track)||isOpenSong(selection.track))resolveJournalSongs([selection.track]).then(()=>{if(active())paintAttached()}).catch(()=>{});
 return {panel,toggle,get selection(){return selection},pause};
}

// Follow the visible post with one audio element. The Apple embed owns its own Play action.
function journalFeedMusic(feed,b,active,preferences={get:(_name,fallback)=>fallback,set(){}}){
 const audio=new Audio(),posts=new Map();
 audio.preload='none';audio.volume=0.4;const fade=journalAudioFade(audio);
 const volume=document.createElement('input');volume.type='range';volume.min=0;volume.max=100;volume.value=preferences.get('volume',40);volume.setAttribute('aria-label','게시판 음악 음량');volume.className='feed-sound-volume';volume.hidden=true;
 const targetVolume=()=>Number(volume.value)/100;
 // Clearing a filtered feed can queue one last timeupdate after both tracks are gone.
 const playingClip=()=>current&&audio.dataset.track===current.clip.track?current.clip:null;
 volume.oninput=()=>{if(playingClip()&&!audio.paused){fade.cancel();audio.volume=targetVolume()}};volume.onchange=()=>preferences.set('volume',Number(volume.value));
 let following=false,enabled=false,current=null,frame=0;
 const toggle=b('음악 켜기',()=>{
  if(!active())return;
  if(enabled){muteClips(true);return}
  enableClips();update();
 });
 toggle.classList.add('feed-sound-toggle');toggle.setAttribute('aria-pressed','false');
 function paintSound(){
  toggle.hidden=!!current?.apple;
  toggle.textContent=enabled?'음악 끄기':'음악 켜기';
  toggle.setAttribute('aria-pressed',String(enabled));
  volume.hidden=!enabled||toggle.hidden;
 }
 const header=document.querySelector('body > header');
 // Start observing before sound is enabled. The initial resize must not
 // immediately override a tap on a second visible post.
 const resize=new ResizeObserver(schedule);
 resize.observe(feed);
 function label(post,on){
  if(!post?.button)return;
  const song=journalSong(post.clip.track);
  const title=document.createElement('span'),action=document.createElement('span');
  const name=song.title+(post.apple&&song.artist&&song.artist!=='Apple Music'?' · '+song.artist:'');
  title.textContent='♫ '+name;
  if(post.apple){
   const expanded=!!post.player&&!post.player.hidden;
   post.button.setAttribute('aria-expanded',String(expanded));
   const hint=expanded?'Apple Music 플레이어 접기':'Apple Music 플레이어 펼치기';
   action.textContent=expanded?'접기':'';
   if(post.player)post.player.firstElementChild.title='Apple Music · '+name;
   post.button.title=name==='Apple Music'?hint:name+' · '+hint;
   post.button.setAttribute('aria-label',post.button.title);
   action.setAttribute('aria-hidden','true');
  }else{
   post.button.setAttribute('aria-pressed',String(on));
   action.textContent=on?'소리 끄기':'재생';
  }
  if(isOpenSong(post.clip.track)){post.credit?.remove();post.credit=openMusicCredit(post.clip.track);post.button.after(post.credit)}
  post.button.replaceChildren(title,action);
 }
 // Keep the embed in place when folding. Moving an iframe reloads its document.
 function displayApple(post,expanded){
  const focused=document.activeElement===post.button;
  if(expanded&&!post.player){
   post.player=applePlayer(post.clip.track,{showLink:false});
   post.button.after(post.player);
  }
  if(post.player){
   post.player.hidden=!expanded;
   const title=post.card.querySelector('.diary-feed-heading h3');
   if(expanded&&title)title.after(post.button);
   else if(!expanded)post.player.before(post.button);
  }
  label(post);
  if(focused)post.button.focus({preventScroll:true});
 }
 let selectionVersion=0;
 function select(post,explicit=false,immediate=false){
  if(post&&!post.apple&&!enabled)post=null;
  if(post&&isOpenSong(post.clip.track)&&!openMusicApproved(journalSong(post.clip.track)))post=null;
  if(post===current)return;
  const version=++selectionVersion;fade.cancel();
  const wasPlaying=!audio.paused;
  if(current?.player){displayApple(current,false);current.player.remove();current.player=null}
  label(current,false);current=post;paintSound();
  const begin=()=>{
   if(version!==selectionVersion)return;audio.pause();
   if(!post)return;
   if(post.apple){if(!post.folded)displayApple(post,true);return}
   label(post,true);
   document.dispatchEvent(new Event('studio:journal-playback'));
   audio.volume=0;
   playJournalClip(audio,post.clip).then(()=>{if(version===selectionVersion)fade.to(targetVolume())}).catch(err=>{
    if(version!==selectionVersion)return;
    // A browser's autoplay decision is temporary. Leave the track's Play action usable.
    muteClips();
    if(err.name!=='NotAllowedError'&&err.name!=='AbortError')post.button.lastElementChild.textContent='재생 실패';
   });
  };
  if(wasPlaying&&!post?.apple&&!explicit&&!immediate)fade.to(0,begin);else begin();
 }
 function muteClips(remember=false){
  if(remember)preferences.set('enabled',false);
  enabled=false;select(null,false,true);
  fade.cancel();audio.pause();paintSound();
 }
 function suspend(){
  following=false;muteClips();
  cancelAnimationFrame(frame);frame=0;
  window.removeEventListener('scroll',schedule,true);
  window.removeEventListener('resize',schedule);
 }
 function follow(){
  if(following)return;
  following=true;
  window.addEventListener('scroll',schedule,{capture:true,passive:true});
  window.addEventListener('resize',schedule);
 }
 function enableClips(){
  preferences.set('enabled',true);
  enabled=true;follow();paintSound();
 }
 function listen(post){
  if(!active())return;
  cancelAnimationFrame(frame);frame=0;
  if(post.apple){
   follow();
   post.folded=!!post.player&&!post.player.hidden;
   if(!post.folded)document.dispatchEvent(new Event('studio:journal-playback'));
   if(post!==current)select(post,true);
   else displayApple(post,!post.folded);
   return;
  }
  if(current===post){muteClips(true);return}
  enableClips();select(post,true);
 }
 function schedule(){
  if(following&&posts.size&&!frame)frame=requestAnimationFrame(update);
 }
 function update(){
  frame=0;
  if(!following||!active()||document.hidden){suspend();return}
  let best=null,distance=Infinity,currentVisible=false;
  const topEdge=Math.max(0,header?.getBoundingClientRect().bottom||0);
  const middle=(innerHeight+topEdge)/2;
  for(const [card,post] of posts){
   const {top,bottom}=card.getBoundingClientRect();
   if(bottom<=topEdge||top>=innerHeight||bottom<=top)continue;
   if(post&&post===current){
    // The Apple player belongs to the whole post, including
    // while folded or while its music row is above the viewport.
    if(post.player)return;
    currentVisible=true;
   }
   const gap=Math.max(top-middle,middle-bottom,0);
   if(gap<distance){best=post;distance=gap}
  }
  // A silent post wins the same way as a musical post.
  select(best,false,!currentVisible);
 }
 audio.ontimeupdate=()=>{const clip=playingClip();if(clip)loopJournalClip(audio,clip)};
 audio.onended=()=>{
  const post=current;
  if(playingClip()&&enabled&&active()&&!document.hidden){
   const version=selectionVersion;
   playJournalClip(audio,post.clip).catch(()=>{if(version===selectionVersion)muteClips()});
  }
 };
 window.addEventListener('pagehide',suspend);
 document.addEventListener('studio:study-playback',suspend);
 document.addEventListener('studio:journal-preview',suspend);
 document.addEventListener('visibilitychange',()=>{if(document.hidden)suspend()});
 return {
  toggle,volume,
  restore(){
   if(!active())return;
   volume.value=preferences.get('volume',40);
   enabled=preferences.get('enabled',true);
   follow();paintSound();schedule();
  },
  add(card,clip){
   let post=null;
   if(clip&&journalSong(clip.track)){
    post={card,clip,apple:isAppleSong(clip.track),button:b('',()=>listen(post),'feed-music')};
    if(post.apple)post.button.classList.add('feed-apple');
    card.append(post.button);label(post,false);
   }
   posts.set(card,post);schedule();
  },
  resolve(items){
   const ids=items.map(item=>item.music?.track).filter(id=>isAppleSong(id)||isOpenSong(id));
   if(!ids.length)return;
   resolveJournalSongs(ids).then(()=>{
    for(const post of posts.values())if(post&&(post.apple||isOpenSong(post.clip.track)))label(post,post===current);
    schedule();
   }).catch(()=>{});
  },
  clear(){
   suspend();posts.clear();audio.removeAttribute('src');delete audio.dataset.track;delete audio.dataset.source;audio.load();
  }
 };
}
