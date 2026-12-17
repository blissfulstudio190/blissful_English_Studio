// The waveform is the normalized RMS of 76 equal windows from each bundled loop.
function journalMusic(node,b,initial,changed,active,recommend,preferences){
 const tracks={
  rain:{genre:'rainy',title:'Window Rain',mood:'빗소리',seconds:21,wave:'ea966a4629c88474330fa96562529c88474451ea966a5529c89474330fa96573629c88474551'},
  acoustic:{genre:'acoustic',title:'Cedar Strings',mood:'어쿠스틱',seconds:17,wave:'fba758353ae99676440eb97573539d99675340fca758353aea9676440eb97573539d99675340'},
  grace:{genre:'worship',title:'Quiet Grace',mood:'묵상',seconds:25,wave:'e9957a362ad88474440fa9556162ac88373440f9957a462ad88474440fa9556262ac88374440'},
  morning:{genre:'happy',title:'Morning Light',mood:'산뜻한 아침',seconds:15,wave:'fb97583629d9a585461fba7583529e9a585440fba7584629d9a586561fba8583529e9a585440'},
  breeze:{genre:'calm',title:'Soft Breeze',mood:'편안한 오후',seconds:18,wave:'fb97572629d99574340fa97572529d89474340fb97573629d99574340fa97573529d99474340'},
  moonlight:{genre:'calm',title:'Moonlight',mood:'잔잔한 밤',seconds:24,wave:'e98546252ac88373440fa9646252ac88373440e98546252ac88374440fa9646252ac88374440'}
 };
 const time=s=>'0:'+String(s).padStart(2,'0');
 const duration=choice=>choice.length||tracks[choice.track].seconds;
 const range=choice=>choice.length?time(choice.start)+' – '+time(choice.start+choice.length):'전체 곡';
 let selection={},draft={},playing=null,frame=0;
 if(initial?.track&&Object.hasOwn(tracks,initial.track)){
  selection={track:initial.track};
  if(initial.length)Object.assign(selection,{start:initial.start,length:initial.length});
 }
 const panel=node('div','','journal-music'),audio=node('audio'),sheet=node('dialog','','music-sheet');
 const toggle=b('음악 추가',open),attached=node('div','','music-row'),notice=node('p','','tiny');
 const heading=node('div','','music-heading'),title=node('h3','음악 선택');
 const cancel=b('취소',()=>sheet.close(),'music-cancel'), done=b('완료',()=>commit(draft),'music-confirm');
 const search=node('input'),list=node('div','','music-list'),empty=node('p','검색 결과가 없어요.','tiny');
 const chosen=node('strong'),hint=node('span','파형을 밀어 시작 지점을 조절하세요','tiny');
 const editor=node('div','','music-clip'),lengths=node('div','','music-lengths'),wave=node('div','','music-wave');
 const bars=node('div','','music-bars'),slider=node('input'),windowBox=node('span','','music-window');
 const cursor=node('span','','music-cursor'),interval=node('output'),error=node('p','','tiny');
 const rows=[];
 const ids=name=>{
  const stored=preferences.get(name,[]);
  return Array.isArray(stored)?stored.filter(id=>typeof id==='string'&&Object.hasOwn(tracks,id)):[];
 };
 const favorites=new Set(ids('favorites'));
 let recent=ids('recent');
 const categories={all:'전체',favorites:'즐겨찾기',recent:'최근 사용',happy:'Happy',calm:'Calm',rainy:'Rainy',acoustic:'Acoustic',worship:'Worship'};
 const filters=node('div','','music-filters'),volume=node('input'),level=node('output');
 const volumeRow=node('label','음악 음량','music-volume');
 let filter='all',suggested='';
 volume.type='range';volume.min=0;volume.max=100;volume.value=preferences.get('volume',40);
 volume.setAttribute('aria-label','음악 음량');
 volume.oninput=()=>{audio.volume=Number(volume.value)/100;level.textContent=volume.value+'%'};
 volume.onchange=()=>preferences.set('volume',Number(volume.value));
 volumeRow.append(volume,level);volume.oninput();audio.preload='none';
 for(const [id,label] of Object.entries(categories)){
  const chip=b(label,()=>{filter=id;search.oninput()},'music-length');
  chip.dataset.filter=id;filters.append(chip);
 }
 sheet.setAttribute('aria-label','음악 선택');
 toggle.setAttribute('aria-haspopup','dialog');
 search.type='search';search.placeholder='곡 제목이나 분위기로 검색';search.setAttribute('aria-label','음악 검색');
 slider.type='range';slider.min=0;slider.step=1;slider.setAttribute('aria-label','음악 시작 지점');
 bars.setAttribute('aria-hidden','true');
 error.setAttribute('role','alert');notice.setAttribute('role','alert');
 function artwork(id){
  const art=node('span','','music-cover');art.dataset.track=id;art.setAttribute('aria-hidden','true');return art;
 }
 function description(id,subtitle){
  const text=node('span','','music-copy');
  text.append(node('strong',tracks[id].title),node('span',subtitle));return text;
 }
 function setPlay(button,id){
  const on=!!playing&&playing.track===id&&!audio.paused;
  button.textContent=on?'Ⅱ':'▶';
  button.setAttribute('aria-label',tracks[id].title+(on?' 일시정지':' 미리 듣기'));
 }
 function updatePlay(){
  for(const row of rows)setPlay(row.listen,row.id);
  if(selection.track)setPlay(attachedPlay,selection.track);
 }
 function pause(){
  cancelAnimationFrame(frame);playing=null;audio.pause();cursor.hidden=true;updatePlay();
 }
 function tick(){
  if(!playing||audio.paused)return;
  if(!active()||!panel.isConnected){pause();return}
  loopClip();
  cursor.hidden=!sheet.open||playing.track!==draft.track;
  cursor.style.left=Math.min(100,audio.currentTime/tracks[playing.track].seconds*100)+'%';
  frame=requestAnimationFrame(tick);
 }
 function play(choice){
  if(playing?.track===choice.track){pause();return}
  pause();notice.textContent=error.textContent='';
  const id=choice.track;
  if(audio.dataset.track!==id){audio.dataset.track=id;audio.src='/static/journal/'+id+'.mp3'}
  playing=choice;audio.currentTime=choice.start||0;
  audio.play().catch(err=>{
   if(err.name==='AbortError'||playing!==choice)return;
   pause();(sheet.open?error:notice).textContent='음악을 재생할 수 없어요. 다시 시도해 주세요.';
  });
 }
 audio.onplaying=()=>{cancelAnimationFrame(frame);updatePlay();tick()};
 audio.onpause=()=>{if(audio.paused)pause()};
 audio.onended=()=>pause();
 function loopClip(){
  if(playing?.length&&audio.currentTime>=playing.start+playing.length)audio.currentTime=playing.start;
 }
 audio.ontimeupdate=loopClip;
 function choose(id){
  if(playing?.track!==id)pause();
  search.value='';search.oninput();
  draft=id===selection.track?{...selection}:{track:id,start:0,length:Math.min(10,tracks[id].seconds)};
  paint();
 }
 for(const [id,track] of Object.entries(tracks)){
  const row=node('div','','music-row journal-track');
  const pick=b('',()=>choose(id),'music-pick'),listen=b('',()=>play(draft.track===id?draft:{track:id}),'music-play');
  pick.append(artwork(id),description(id,track.mood+' · '+time(track.seconds)));
  pick.setAttribute('aria-label',track.title+' 선택');setPlay(listen,id);
  const star=b('',()=>{
   if(favorites.has(id))favorites.delete(id);else favorites.add(id);
   preferences.set('favorites',[...favorites]);search.oninput();
  },'music-star');
  star.setAttribute('aria-label',track.title+' 즐겨찾기');
  row.append(pick,star,listen);rows.push({id,row,pick,listen,star});list.append(row);
 }
 search.oninput=()=>{
  const term=search.value.trim().toLowerCase();
  for(const chip of filters.children)chip.setAttribute('aria-pressed',String(filter===chip.dataset.filter));
  const rank=id=>filter==='recent'?recent.indexOf(id):Number(tracks[id].genre!==suggested);
  for(const {id,row,pick,star} of [...rows].sort((a,b)=>rank(a.id)-rank(b.id))){
   const track=tracks[id],match=filter==='all'||filter===track.genre||
    (filter==='favorites'&&favorites.has(id))||(filter==='recent'&&recent.includes(id));
   row.hidden=!match||![track.title,track.mood,track.genre,journalMoods[track.genre]].join(' ').toLowerCase().includes(term);
   star.textContent=favorites.has(id)?'★':'☆';star.setAttribute('aria-pressed',String(favorites.has(id)));
   pick.querySelector('.music-copy span').textContent=(track.genre===suggested?'추천 · ':'')+track.mood+' · '+time(track.seconds);
   list.append(row);
  }
  empty.hidden=rows.some(({row})=>!row.hidden);
 };
 const attachedPlay=b('',()=>play(selection),'music-play');
 function paintAttached(){
  const id=selection.track;
  journalMediaLabel(toggle,'music',id?'음악 변경':'음악 추가');
  attached.hidden=!id;
  if(!id){attached.replaceChildren();return}
  const edit=b('',open,'music-pick');
  edit.append(artwork(id),description(id,range(selection)));
  const remove=b('×',()=>commit({}),'music-remove');remove.setAttribute('aria-label','음악 제거');
  setPlay(attachedPlay,id);attached.replaceChildren(edit,attachedPlay,remove);
 }
 function commit(choice){
  pause();selection={...choice};
  if(choice.track){
   recent=[choice.track,...recent.filter(id=>id!==choice.track)].slice(0,6);
   preferences.set('recent',recent);
  }
  if(sheet.open)sheet.close();paintAttached();changed();
 }
 function open(){
  pause();suggested=recommend();filter='all';search.value='';search.oninput();error.textContent=notice.textContent='';
  draft={...selection};paint();sheet.showModal();toggle.setAttribute('aria-expanded','true');
 }
 sheet.onclose=()=>{pause();toggle.setAttribute('aria-expanded','false')};
 sheet.onclick=e=>{if(e.target===sheet&&e.clientY<sheet.getBoundingClientRect().top)sheet.close()};
 function changeRange(){
  const total=tracks[draft.track].seconds, size=duration(draft), start=draft.start||0;
  slider.max=total-size;slider.value=start;slider.disabled=size===total;
  hint.hidden=slider.disabled;
  slider.setAttribute('aria-valuetext',range(draft));
  interval.textContent=range(draft);
  windowBox.style.left=start/total*100+'%';windowBox.style.width=size/total*100+'%';
  if(playing?.track===draft.track){playing=draft;audio.currentTime=start}
 }
 slider.oninput=()=>{draft.start=Number(slider.value);changeRange()};
 function paint(){
  done.disabled=editor.hidden=!draft.track;
  for(const {id,pick} of rows)pick.setAttribute('aria-pressed',String(id===draft.track));
  if(!draft.track)return;
  const track=tracks[draft.track];
  chosen.textContent=track.title;
  lengths.replaceChildren();
  for(const seconds of [5,10,15,0]){
   if(seconds>track.seconds)continue;
   const choice=b(seconds?seconds+'초':'전체',()=>{
    if(seconds){draft.length=seconds;draft.start=Math.min(draft.start||0,track.seconds-seconds)}
    else{delete draft.length;delete draft.start}
    paint();
   },'music-length');
   choice.setAttribute('aria-pressed',String((draft.length||0)===seconds));lengths.append(choice);
  }
  bars.replaceChildren(...Array.from(track.wave,n=>{
   const bar=node('i');bar.style.height=(16+parseInt(n,16)*5)+'%';return bar;
  }));
  changeRange();
 }
 cancel.autofocus=true;
 heading.append(cancel,title,done);wave.append(bars,windowBox,cursor,slider);
 editor.append(chosen,lengths,wave,interval,hint);
 sheet.append(heading,search,filters,list,empty,editor,volumeRow,error,node('p','나만 듣는 음악이에요. 게시물과 PNG에는 포함되지 않아요.','tiny'));
 panel.append(attached,audio,notice,sheet);
 paintAttached();
 return {panel,toggle,get volume(){return audio.volume},get selection(){return selection},pause};
}
