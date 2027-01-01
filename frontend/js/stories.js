// Stories: small cards that last a day. Everything can be shared without writing a sentence, and only its owner learns who looked.
window.studioStories=(()=>{
 'use strict';
 const data=JSON.parse(document.getElementById('storyChoices')?.textContent||'{}');
 const rpc=(action,extra={})=>studioJsonRequest('stories',{action,...extra},undefined,{noStore:true});
 const teacher=()=>qaIdentity()==='teacher',member=()=>qaIdentity().startsWith('student:')&&!student?.guest_trial;
 const usable=()=>!local&&!config.review&&(teacher()||member());
 let bar,composer=null,drafts={},groups=[],owner='',run=0,closed=false,expiry=0;
 const seenKey=()=>'studio-stories-seen:'+qaIdentity();
 function seen(){try{return new Set(JSON.parse(localStorage.getItem(seenKey())||'[]'))}catch{return new Set()}}
 function markSeen(id){const ids=[...seen().add(id)].slice(-200);try{localStorage.setItem(seenKey(),JSON.stringify(ids))}catch{}}
 const weather=key=>data.weather.find(row=>row[0]===key)||data.weather[0];
 function avatar(group){
  const face=make('span','story-face'+(group?.studio?' studio':''));
  if(group?.studio){const logo=make('img');logo.src='/blissful-bookmark-icon.png';logo.alt='';face.append(logo)}
  else{face.textContent=group?group.name.slice(0,1).toUpperCase():'+';if(group)face.style.setProperty('--hue',String((group.seed||0)%360))}
  return face
 }
 // A page left open keeps nothing past its day, journals included.
 function current(){
  const now=Date.now()/1000;
  groups=groups.map(g=>g.stories.every(s=>s.expires>now)?g:{...g,stories:g.stories.filter(s=>s.expires>now)}).filter(g=>g.stories.length)
 }
 function paint(){
  if(!bar)return;
  if(!viewer)current();
  clearTimeout(expiry);
  if(groups.length)expiry=setTimeout(paint,Math.max(1000,Math.min(86400000,Math.min(...groups.flatMap(g=>g.stories.map(s=>s.expires)))*1000-Date.now()+500)));
  const known=seen(),circle=(label,group,fn)=>{
   const item=button('','story-circle'+(group&&group.stories.some(s=>!known.has(s.id))?' fresh':''),fn);
   item.append(avatar(group),make('span','story-name',label));return item
  };
  // My circle opens my story, and its plus writes another. Before the first one, the whole circle writes.
  const mine=groups.find(g=>g.mine),plus=()=>{const badge=make('span','story-plus','+');badge.setAttribute('aria-hidden','true');return badge};
  const own=make('div','story-own'),me=circle('내 스토리',mine||null,()=>mine?void openOwn():void compose());
  if(!mine)me.querySelector('.story-face').replaceWith(avatar(teacher()?{studio:true}:{name:myName(),seed:140}));
  me.setAttribute('aria-label',mine?'내 스토리 보기':'스토리 올리기');own.append(me);
  if(mine){const add=button('','story-add',()=>void compose());add.setAttribute('aria-label','스토리 올리기');add.append(plus());own.append(add)}
  else{me.classList.add('story-add-first');me.setAttribute('aria-haspopup','dialog');me.append(plus())}
  bar.replaceChildren(own,...groups.filter(g=>g!==mine).map(group=>{
   const item=circle(group.name,group,()=>openLive(group));
   item.setAttribute('aria-label',group.name+' 스토리 보기');return item
  }))
 }
 const myName=()=>student?.nickname||student?.english_first_name||student?.name||'나';
 function take(d){groups=d.groups||[];closed=!!d.private;paint()}
 async function load(){
  if(!bar?.isConnected||!usable())return;
  const id=++run,identity=qaIdentity();
  try{const d=await rpc('list');if(id===run&&identity===qaIdentity())take(d)}catch{if(id===run)bar.hidden=true}
 }
 // The row stands at the top of Greenhouses, for members and the teacher.
 function mount(host){
  if(!bar){bar=make('div','story-bar neighbor-surface');bar.setAttribute('role','group');bar.setAttribute('aria-label','스토리')}
  if(owner!==qaIdentity()){owner=qaIdentity();groups=[];drafts={};run++;bar.replaceChildren();composer?.close()}
  if(!usable()){bar.remove();return}
  bar.hidden=false;if(bar.parentElement!==host)host.prepend(bar);
  paint();void load()
 }
 const titles={garden:'내 Greenhouse',weather:'기분 날씨',word:'단어 하나',sentence:'좋았던 문장',choice:'둘 중 하나',photo:'사진과 단어',week:'이번 주 돌아보기',blank:'오늘의 빈칸',note:'한 문장'};
 // What each card looks like, shown instead of a list of names.
 const samples={garden:'My green\ncorner',weather:'A calm\nday.',word:'bloom',sentence:'“A line\nto keep”',choice:'Coffee\nor Tea',photo:'peaceful',week:'My week\nin green',note:'One line\nfor today'};
 const skies={word:'day-4',sentence:'dawn-1',choice:'sunset-5',blank:'day-2',answer:'dawn-2',note:'day-1'};
 const kinds=()=>teacher()?['note','weather','choice','photo']:[...(config.gardenBrowsing?['garden',...(StudioFlow.weekOpen()?['week']:[])]:[]),'weather','word','sentence','choice','photo'];
 const fillable=kind=>kind==='blank'||kinds().includes(kind);
 const leaves='<svg class="story-leaves" viewBox="0 0 170 178" aria-hidden="true"><path d="M92 178C92 110 96 70 110 24" stroke="#7fa083" stroke-width="3" fill="none"/><path d="M93 142C48 140 30 112 26 84C68 86 92 106 93 142M95 104C132 100 156 76 160 42C118 48 96 68 95 104" fill="#54755f"/><path d="M99 72C70 64 62 40 66 18C92 28 104 46 99 72" fill="#7fa083"/></svg>';
 // Composing has two steps in one dialog (owner decision, December 30, 2026): pick a card, then fill it at the size others will see.
 // `start` opens a card at once, and `n` the same question another member answered.
 async function compose(start='',n=-1){
  if(!usable()||composer)return;
  const identity=qaIdentity(),dialog=composer=make('dialog','story-composer neighbor-surface'),current=()=>identity===qaIdentity()&&dialog.open;
  dialog.dataset.ownerView=currentStudioView;
  dialog.addEventListener('close',()=>{if(composer===dialog)composer=null;if(identity===qaIdentity())bar?.querySelector('.story-add,.story-add-first')?.focus({preventScroll:true})},{once:true});
  const icon=(name,label,fn)=>{const b=button('','story-close',fn);b.setAttribute('aria-label',label);b.append(typeof name==='string'?teacherActionIcon(name):name);return b};
  const shut=()=>icon('close','닫기',()=>dialog.close());
  let turn=0,saved=null;
  const options=async()=>saved||=await rpc('options');
  function pick(){
   turn++;dialog.dataset.step='pick';dialog.setAttribute('aria-label','스토리 올리기');
   const head=make('div','story-pick-head'),day=Math.floor(Date.now()/864e5)%data.blank.length,tiles=make('div','story-tiles');
   head.append(make('h2','','오늘은 어떤 이야기를 남길까요?'),shut());
   const lead=button('','story-lead',()=>fill('blank',day));lead.innerHTML=leaves;lead.setAttribute('aria-label',titles.blank);
   const line=make('span','story-lead-line',data.blank[day]);line.lang='en';line.append(make('i'));lead.append(make('span','story-lead-title',titles.blank),line);
   tiles.append(...kinds().map(kind=>{
    const tile=button('','story-tile',()=>fill(kind)),art=make('span','story-tile-art',samples[kind]);
    tile.dataset.kind=kind;art.lang='en';art.setAttribute('aria-hidden','true');tile.append(art,make('span','',titles[kind]));return tile
   }));
   dialog.replaceChildren(head,lead,tiles);dialog.scrollTop=0;
   if(dialog.open)lead.focus({preventScroll:true})
  }
  function fill(kind,first=-1){
   const mine=++turn,here=()=>mine===turn&&current();
   dialog.dataset.step='fill';dialog.setAttribute('aria-label',titles[kind]);
   const head=make('div','story-fill-head'),stage=make('div','story-stage'),tools=make('div','story-tools'),said=make('p','tiny'),foot=make('div','story-foot'),scope=make('select');
   const arrow=make('span','','‹');arrow.setAttribute('aria-hidden','true');
   head.append(icon(arrow,'다른 스토리 고르기',pick),make('h2','',titles[kind]),shut());
   said.setAttribute('role','status');
   scope.setAttribute('aria-label','누가 볼까요');for(const [value,title] of [['friends','팔로워만'],...(closed?[]:[['members','회원 전체']])])scope.add(new Option(title,value));
   try{scope.value=localStorage.getItem('studio-story-scope')||'friends'}catch{}
   if(!scope.value||kind==='week')scope.value='friends';
   let ready=()=>null,ask='먼저 골라 주세요';
   const send=button('','primary',async()=>{
    const extra=ready();if(!extra||send.dataset.busy)return;
    send.dataset.busy='1';send.disabled=true;setStudioNotice(said);
    try{
     const d=await rpc('post',{...extra,audience:scope.value});if(identity!==qaIdentity())return;
     try{localStorage.setItem('studio-story-scope',scope.value)}catch{}
     delete drafts[kind];take(d);if(dialog.open)dialog.close();studioToast('올렸어요. 24시간 뒤에 사라져요.')
    }catch(e){if(here())setStudioNotice(said,e.message,'error')}finally{delete send.dataset.busy;check()}
   });
   const check=()=>{const ok=!!ready();send.disabled=!ok||!!send.dataset.busy;send.textContent=ok?'스토리에 올리기':ask};
   const show=card=>{stage.replaceChildren(card);check()};
   const card=(sky,...parts)=>{const box=make('div','story-card');box.dataset.kind=kind;box.style.setProperty('--story-sky',greenhouseSkyArt(greenhouseBackground(sky)));box.append(...parts);return box};
   const words=(cls,value,lang='en')=>{const line=make('p',cls,value);line.lang=lang;return line};
   // One of several, chosen under the card and drawn on it.
   const list=(items,label,choose,chosen=-1)=>{
    const row=make('div','story-options');row.setAttribute('role','group');row.setAttribute('aria-label',label);
    const press=index=>{[...row.children].forEach((b,at)=>b.setAttribute('aria-pressed',String(at===index)));choose(index)};
    row.append(...items.map((item,index)=>button(item,'',()=>press(index))));tools.append(row);
    for(const b of row.children)b.setAttribute('aria-pressed','false');
    if(chosen>=0)press(chosen);return row
   };
   // Writing happens on the card itself and grows with the words.
   const writing=(label,max,value,changed)=>{
    const area=make('textarea','story-write');area.maxLength=max;area.rows=1;area.lang='en';area.value=value;area.placeholder='여기를 채워 보세요';area.setAttribute('aria-label',label);area.autocomplete='off';
    const grow=()=>{area.style.height='auto';area.style.height=area.scrollHeight+'px'};
    area.oninput=()=>{if(/\n/.test(area.value))area.value=area.value.replace(/\s*\n\s*/g,' ');grow();changed(area.value);check()};
    requestAnimationFrame(grow);return area
   };
   dialog.replaceChildren(head,stage,...(['garden','week'].includes(kind)?[]:[tools]),said,foot);
   foot.append(...(teacher()?[]:[scope]),send);
   if(kind==='garden'){
    ready=()=>({kind});const art=make('div','story-garden-art');art.innerHTML=leaves;
    show(card('day-1',art,words('story-small','지금 내 Greenhouse 모습이 그대로 올라가요.','ko')))
   }else if(kind==='week'){
    ask='불러오는 중…';show(card('day-1',words('story-small','불러오는 중…','ko')));
    StudioFlow.weekPreview().then(d=>{
     if(!here())return;
     if(!d.days){ask='이번 주 기록이 없어요';show(card('day-1',words('story-small','이번 주 기록이 아직 없어요.','ko')));return}
     ready=()=>({kind});show(card('day-1',words('story-small',StudioFlow.weekDates(d),'ko'),StudioFlow.weekFigures(d),words('story-small','이 숫자와 지금 내 정원 모습만 올라가요.','ko')))
    }).catch(error=>{if(here())setStudioNotice(said,error.message,'error')})
   }else if(kind==='weather'){
    show(card('day-1',words('story-big','오늘 기분은 어때요?','ko')));
    list(data.weather.map(([,emoji,en])=>emoji+' '+en),'오늘의 기분',at=>{const key=data.weather[at][0];ready=()=>({kind,weather:key});show(face({kind,payload:{weather:key}}))},first)
   }else if(kind==='choice'){
    list(data.choice.map(pair=>pair.join('  or  ')),'질문',at=>{
     ready=()=>({kind,choice:at});const pair=make('div','story-vote');pair.append(...data.choice[at].map(label=>{const side=make('p','',label);side.lang='en';return side}));
     show(card(skies.choice,words('story-small','This or that?'),pair))
    },Math.max(0,first))
   }else if(kind==='note'||kind==='blank'){
    ask='먼저 채워 주세요';
    const draft=drafts[kind]||={text:'',index:0},area=writing(kind==='note'?'한 문장':'이어서 쓰기',kind==='note'?160:120,draft.text,value=>{draft.text=value});
    if(first>=0)draft.index=first;
    if(kind==='note'){ready=()=>draft.text.trim()&&{kind,text:draft.text.trim()};tools.remove();show(card(skies.note,area))}
    else{
     const start=words('story-big',data.blank[draft.index].trim());ready=()=>draft.text.trim()&&{kind,blank:draft.index,text:draft.text.trim()};
     tools.append(button('다른 질문','',()=>{draft.index=(draft.index+1)%data.blank.length;start.textContent=data.blank[draft.index].trim();area.focus()}));
     show(card(skies.blank,start,area))
    }
    area.focus({preventScroll:true})
   }else if(kind==='photo'){
    const file=make('input'),word=make('input','story-word'),shot=make('img','story-shot'),label=make('label','story-photo-pick','사진 고르기');let photo='',load=0;
    ask='사진과 단어를 넣어 주세요';
    file.type='file';file.accept='image/*';file.setAttribute('aria-label','사진 고르기');label.append(file);
    word.maxLength=40;word.lang='en';word.placeholder='영어 단어 하나 (예: peaceful)';word.setAttribute('aria-label',word.placeholder);word.autocomplete='off';word.oninput=check;
    shot.alt='고른 사진';shot.hidden=true;
    file.onchange=async()=>{
     if(!file.files[0])return;const now=++load;photo='';shot.hidden=true;setStudioNotice(said);check();
     try{const made=await shrink(file.files[0]);if(!here()||now!==load)return;photo=made;shot.src=photo;shot.hidden=false;label.firstChild.data='사진 바꾸기';label.classList.add('chosen')}
     catch{if(here()&&now===load)setStudioNotice(said,'이 사진은 열 수 없어요. 다른 사진을 골라 주세요.','error')}
     check()
    };
    ready=()=>photo&&word.value.trim()&&{kind,photo,word:word.value.trim()};
    tools.append(make('p','tiny','얼굴, 집 주소, 차 번호가 보이지 않는지 한 번 봐 주세요. 사진의 위치 정보는 지워져요.'));
    show(card('day-1',shot,label,word))
   }else void (async()=>{
    const waiting=words('story-small','불러오는 중…','ko');show(card(skies[kind],waiting));
    try{
     const d=await options();if(!here())return;
     const rows=kind==='word'?d.words:d.sentences;
     if(!rows.length){waiting.textContent=kind==='word'?'단어장에 저장한 단어가 아직 없어요.':'Reader에서 스크랩한 짧은 문장이 아직 없어요.';return}
     list(rows.map(r=>kind==='word'?r.expression:r.text),kind==='word'?'내 단어장':'내 스크랩',at=>{ready=()=>({kind,item:rows[at].id});show(face({kind,payload:rows[at]}))},0)
    }catch(e){if(here()){waiting.textContent='';setStudioNotice(said,e.message,'error')}}
   })();
   dialog.scrollTop=0;check();
   if(dialog.open&&!dialog.contains(document.activeElement))head.firstElementChild.focus({preventScroll:true})
  }
  pick();showTemporaryDialog(dialog);
  if(start)fill(start,n);else dialog.querySelector('.story-lead').focus({preventScroll:true})
 }
 // The same question, for the reader to answer next.
 function again(s){
  if(!fillable(s.kind))return null;
  const p=s.payload,at=s.kind==='blank'?data.blank.findIndex(text=>p.text.startsWith(text)):s.kind==='choice'?data.choice.findIndex(pair=>pair.join()===p.options.join()):-1;
  return button(s.kind==='blank'?'나도 채우기':'나도 올리기','primary story-again',()=>{closeViewer();void compose(s.kind,at)})
 }
 // Photos are redrawn small before they leave the device; the server encodes them once more.
 async function shrink(file){
  const image=await createImageBitmap(file,{imageOrientation:'from-image'}),scale=Math.min(1,1280/Math.max(image.width,image.height));
  const canvas=make('canvas');canvas.width=Math.max(1,Math.round(image.width*scale));canvas.height=Math.max(1,Math.round(image.height*scale));
  canvas.getContext('2d').drawImage(image,0,0,canvas.width,canvas.height);image.close?.();
  return canvas.toDataURL('image/jpeg',.82)
 }
 function face(story){
  const p=story.payload,card=make('div','story-card'),text=(cls,value,lang='en')=>{if(!value)return;const line=make('p',cls,value);line.lang=lang;card.append(line)};
  card.dataset.kind=story.kind;
  const sky=key=>card.style.setProperty('--story-sky',greenhouseSkyArt(greenhouseBackground(key)));
  if(story.kind==='garden')card.append(window.studioFriends.scene(p));
  else if(story.kind==='week'){card.append(window.studioFriends.scene(p.garden));text('story-small',StudioFlow.weekDates(p),'ko');card.append(StudioFlow.weekFigures(p))}
  else if(story.kind==='journal'){
   // The entry on its own paper, and the way to the whole of it.
   const page=make('div','journal-shared-text story-journal',p.text);page.dataset.journalLayout=p.layout;page.lang='en';
   text('story-small',p.title);card.append(page,button('일기 읽기','primary',async()=>{
    closeViewer();if(!window.studioSevenBeatitudes)await ensureStudioScripts(null,true);window.studioSevenBeatitudes.openPost(p.post)
   }))
  }
  else if(story.kind==='weather'){const [,emoji,en,ko,art]=weather(p.weather);sky(art);card.append(make('span','story-emoji',emoji));text('story-big',en);text('story-small',ko,'ko')}
  else if(story.kind==='photo'){const photo=make('img');photo.src='/api/stories/photo?id='+encodeURIComponent(story.id);photo.alt='사진 · '+p.word;card.append(photo);text('story-word',p.word)}
  else{
   sky(skies[story.kind]||'day-1');
   if(story.kind==='word'){text('story-big',p.expression);text('story-small',p.meaning,'ko')}
   else if(story.kind==='choice'){text('story-small','This or that?');card.append(vote(story))}
   else if(story.kind==='answer'){text('story-small',p.q);text('story-big',p.text)}
   else{text('story-big',p.text);text('story-small',p.title)}
  }
  return card
 }
 function vote(story){
  const row=make('div','story-vote'),shown=Array.isArray(story.votes),total=shown?Math.max(1,story.votes[0]+story.votes[1]):1;
  story.payload.options.forEach((label,n)=>{
   const b=button('',story.vote===n?'mine':'',()=>void act('vote',{choice:n}));
   b.append(make('span','',label));if(shown){b.append(make('b','',String(story.votes[n])));b.style.setProperty('--w',story.votes[n]/total*100+'%')}
   b.disabled=shown;row.append(b)
  });return row
 }
 // Cards move on by themselves and the last one closes the viewer (owner decision, December 28, 2026).
 // Longer words stay longer. Anything the reader is doing holds the card, and so does the pause button.
 let viewer,group,index=0,clock=null,shown='';
 const holds=new Set(),sent=new Set(),story=()=>group?.stories[index];
 // A native dialog's close event is queued; silence its story before closing,
 // so a new page or a quick reopen never inherits the previous song/clock.
 function closeViewer(dialog=viewer){
  if(!dialog?.open)return;
  if(dialog===viewer){storyMusic.stop();clock?.cancel();clock=null}
  dialog.close()
 }
 const quiet=()=>storyMusic.pause(['press','button','hidden'].some(why=>holds.has(why)));
 function hold(why,on=true){if(on)holds.add(why);else holds.delete(why);quiet();if(clock){if(holds.size)clock.pause();else clock.play()}}
 function reading(s){
  const words=JSON.stringify(Object.entries(s.payload).filter(([key])=>['text','title','expression','meaning','word','q','options'].includes(key)).map(([,value])=>value)).split(/\s+/).length;
  return Math.min(20000,Math.max(s.payload.music?15000:s.kind==='choice'?8000:6000,3000+words*400))
 }
 function play(fill,ms,from){
  const mine=clock=fill.animate([{transform:'scaleX(0)'},{transform:'scaleX(1)'}],{duration:ms,fill:'forwards'});
  mine.currentTime=from;mine.onfinish=()=>{if(clock===mine){clock=null;step(1)}};if(holds.size)mine.pause()
 }
 // A browser question stops the page but not the clock, so the card's time is put back afterwards.
 function ask(text){
  const at=clock?.currentTime;hold('ask');const yes=confirm(text);
  if(clock)clock.currentTime=at;if(!yes)hold('ask',false);return yes
 }
 function open(next){
  group=next;const known=seen(),fresh=next.stories.findIndex(s=>!known.has(s.id));index=Math.max(0,fresh);
  viewer=make('dialog','story-viewer neighbor-surface');viewer.setAttribute('aria-label',next.name+' 스토리');viewer.dataset.ownerView=currentStudioView;
  const mine=viewer,identity=qaIdentity(),off=new AbortController(),{signal}=off;
  holds.clear();shown='';if(document.hidden)holds.add('hidden');quiet();
  document.addEventListener('visibilitychange',()=>hold('hidden',document.hidden),{signal});
  // A finger or the mouse resting on the card holds it, as in photo apps.
  viewer.addEventListener('pointerdown',e=>{if(e.target.closest('.story-card')&&!e.target.closest('button'))hold('press')});
  for(const type of ['pointerup','pointercancel','blur'])window.addEventListener(type,()=>hold('press',false),{signal});
  viewer.addEventListener('click',()=>{if(viewer===mine)hold('report',!!mine.querySelector('.garden-report select'))});
  viewer.onkeydown=e=>{if(e.target.matches('select,input'))return;if(e.key==='ArrowRight')step(1);if(e.key==='ArrowLeft')step(-1)};
  viewer.addEventListener('cancel',event=>{event.preventDefault();closeViewer(mine)},{signal});
  showTemporaryDialog(viewer);
  viewer.addEventListener('close',()=>{off.abort();if(viewer===mine){storyMusic.stop();clock?.cancel();clock=viewer=null}if(identity===qaIdentity())paint()},{once:true});
  render()
 }
 function step(by){
  if(index+by>=0&&index+by<group.stories.length){index+=by;render();return}
  const at=groups.findIndex(g=>g===group)+by,next=groups[at];
  if(next){group=next;index=by>0?0:next.stories.length-1;render()}else if(by>0)closeViewer()
 }
 function render(notice=''){
  const s=story();if(!viewer||!s)return;
  const from=s.id===shown?Math.min(clock?.currentTime||0,reading(s)-2500):0,onPause=document.activeElement?.classList.contains('story-pause');
  clock?.cancel();clock=null;shown=s.id;for(const why of ['press','people','report','ask','busy','photo'])holds.delete(why);
  const song=storyMusic.show(s.id,s.payload.music,on=>hold('music',on));if(!song||!viewer.contains(song))holds.delete('music');quiet();
  markSeen(s.id);
  const told=qaIdentity()+s.id;
  if(!s.mine&&!sent.has(told)){sent.add(told);rpc('seen',{id:s.id}).catch(()=>sent.delete(told))}
  const top=make('div','story-top'),dots=make('div','story-dots'),said=make('p','tiny',notice),foot=make('div','story-actions'),stage=make('div','story-stage');
  let list=null;
  said.setAttribute('role','status');
  dots.append(...group.stories.map((_,n)=>make('i',n<index?'on':n===index?'now':'')));const fill=make('b');dots.children[index].append(fill);dots.setAttribute('role','img');dots.setAttribute('aria-label',(index+1)+' / '+group.stories.length);
  const name=make('div','story-who'),who=group.code&&group.visit?button(group.name,'link',()=>{closeViewer();void studioFriends.visit(group.code)}):make('strong','',group.name);
  name.append(avatar(group),who,make('time','',seoulConversationTime(s.created,true)));
  const pause=button('','story-pause',()=>{hold('button',!holds.has('button'));mark()}),mark=()=>{const still=holds.has('button');pause.replaceChildren(teacherActionIcon(still?'play':'pause'));pause.setAttribute('aria-label',still?'계속 넘기기':'잠시 멈추기')};
  mark();name.append(pause);
  const close=button('','story-close',()=>closeViewer());close.setAttribute('aria-label','닫기');close.append(teacherActionIcon('close'));name.append(close);top.append(dots,name);
  const back=button('','story-step back',()=>step(-1)),next=button('','story-step next',()=>step(1));back.append('‹');next.append('›');back.setAttribute('aria-label','이전 스토리');next.setAttribute('aria-label','다음 스토리');
  back.disabled=!index&&groups[0]===group;stage.append(face(s),back,next);
  if(s.mine){
   const seenBy=s.viewers||[],people=make('div','story-people'),names=make('ul','story-viewers');names.hidden=true;names.id='storyViewers';names.setAttribute('aria-label','본 사람');
   names.append(...seenBy.map(p=>{
    const row=make('li');row.append(p.code&&!teacher()?button(p.name,'link',()=>{closeViewer();void studioFriends.openChat(p.code)}):make('span','',p.name));
    if(p.emoji)row.append(make('span','story-sent',p.emoji));return row
   }));
   if(!seenBy.length)names.append(make('li','','아직 본 사람이 없어요.'));
   const count=button('본 사람 '+seenBy.length,'',()=>{names.hidden=!names.hidden;count.setAttribute('aria-expanded',String(!names.hidden));hold('people',!names.hidden)});
   count.setAttribute('aria-expanded','false');count.setAttribute('aria-controls','storyViewers');
   people.append(count,make('small','',s.audience==='friends'?'팔로워에게 보여요':'회원에게 보여요'));
   foot.append(people,button('삭제','',()=>{if(ask('스토리를 삭제할까요?'))void act('delete')}));list=names
  }else{
   const row=make('div','story-reactions');row.setAttribute('role','group');row.setAttribute('aria-label','반응');
   for(const emoji of data.reactions){const b=button(emoji,'',()=>void act('react',{emoji:s.reaction===emoji?'':emoji}));b.setAttribute('aria-pressed',String(s.reaction===emoji));row.append(b)}
   foot.append(row);const more=again(s);if(more)foot.append(more);
   if(group.message){const write=button('메시지','',()=>{closeViewer();void studioFriends.openChat(group.code,group.name)});foot.append(write)}
   if(teacher())foot.append(button('내리기','',()=>{if(ask('스토리를 내릴까요?'))void act('delete')}));
   else if(!group.studio)foot.append(button('신고','link garden-comment-report',()=>studioFriends.reportForm(foot,reason=>rpc('report',{id:s.id,reason}))))
  }
  // The song's row is never taken out while its card stays, since a moved frame starts over.
  for(const part of [...viewer.children])if(part!==song)part.remove();
  if(song&&!song.isConnected)viewer.append(song);
  viewer.prepend(top);viewer.append(stage,foot,...(list?[list]:[]),said);
  (onPause?pause:viewer.dataset.ready?next:close).focus({preventScroll:true});viewer.dataset.ready='1';
  const photo=stage.querySelector('[data-kind=photo]>img');
  if(photo&&!photo.complete){hold('photo');for(const type of ['load','error'])photo.addEventListener(type,()=>{if(photo.isConnected)hold('photo',false)},{once:true})}
  play(fill,reading(s),from)
 }
 async function act(action,extra={}){
  const s=story(),identity=qaIdentity(),dialog=viewer;if(!s)return;
  hold('busy');
  try{
   const d=await rpc(action,{id:s.id,...extra});if(identity!==qaIdentity())return;
   const key=group.studio?'studio':group.name+'|'+(group.seed||'');take(d);
   if(!dialog?.open)return;
   const same=groups.find(g=>(g.studio?'studio':g.name+'|'+(g.seed||''))===key);
   if(!same){closeViewer(dialog);return}
   group=same;const at=same.stories.findIndex(x=>x.id===s.id);index=at>=0?at:Math.min(index,same.stories.length-1);
   render(action==='react'&&extra.emoji?'마음을 전했어요.':'')
  }catch(e){if(dialog?.open){const said=dialog.querySelector(':scope>[role=status]');setStudioNotice(said,e.message,'error');hold('ask',false);hold('busy',false)}}
 }
 // Stories stand above the shared journals, or above Greenhouses where those are open.
 const home=()=>view(config.gardenBrowsing||teacher()?'neighborsPage':'sevenBeatitudes');
 // From the watering message: straight to a ready card.
 function share(kind){home();if(bar?.isConnected)void compose(kind)}
 function openLive(old){paint();const found=groups.find(g=>g===old||g.stories.some(s=>old.stories.includes(s)));if(found)open(found)}
 // Who looked may have changed since the row was drawn.
 async function openOwn(){await load();const mine=groups.find(g=>g.mine);if(mine&&!viewer)open(mine)}
 function openMine(){home();return openOwn()}
 function sync(){if(owner!==qaIdentity()){closeViewer();composer?.close()}}
 return {mount,share,openMine,sync}
})();
