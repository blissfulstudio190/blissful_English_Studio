// Stories: small cards that last a day. Everything can be shared without writing a sentence, and only its owner learns who looked.
window.studioStories=(()=>{
 'use strict';
 const data=JSON.parse(document.getElementById('storyChoices')?.textContent||'{}');
 const rpc=(action,extra={})=>studioJsonRequest('stories',{action,...extra},undefined,{noStore:true});
 const teacher=()=>qaIdentity()==='teacher',member=()=>qaIdentity().startsWith('student:')&&!student?.guest_trial;
 const usable=()=>!local&&!config.review&&(teacher()||member());
 let bar,panel,groups=[],owner='',run=0,closed=false,expiry=0;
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
  const mine=groups.find(g=>g.mine),add=circle('내 스토리',null,()=>compose());
  add.classList.add('story-add');add.setAttribute('aria-label','스토리 올리기');add.setAttribute('aria-expanded',String(!panel.hidden));
  bar.replaceChildren(add,...groups.map(group=>{
   const item=circle(group.mine&&!group.studio?'나':group.name,group,()=>group.mine?void openOwn():openLive(group));
   item.setAttribute('aria-label',(group===mine?'내':group.name)+' 스토리 보기');return item
  }))
 }
 function take(d){groups=d.groups||[];closed=!!d.private;paint()}
 async function load(){
  if(!bar?.isConnected||!usable())return;
  const id=++run,identity=qaIdentity();
  try{const d=await rpc('list');if(id===run&&identity===qaIdentity())take(d)}catch{if(id===run)bar.hidden=true}
 }
 // The row stands at the top of Greenhouses, for members and the teacher.
 function mount(host){
  if(!bar){bar=make('div','story-bar neighbor-surface');bar.setAttribute('role','group');bar.setAttribute('aria-label','스토리');panel=make('section','story-composer neighbor-surface');panel.hidden=true;panel.setAttribute('aria-label','스토리 올리기')}
  if(owner!==qaIdentity()){owner=qaIdentity();groups=[];run++;bar.replaceChildren();panel.replaceChildren();panel.hidden=true}
  if(!usable()){bar.remove();panel.remove();return}
  bar.hidden=false;if(bar.parentElement!==host)host.prepend(bar,panel);
  paint();void load()
 }
 const kinds=()=>teacher()?[['note','✏️ 한 문장'],['weather','☀️ 기분 날씨'],['choice','🔀 This or That'],['photo','📷 사진과 단어'],['blank','🌱 빈칸']]:
  [...(config.gardenBrowsing?[['garden','🪴 내 Greenhouse']]:[]),['weather','☀️ 기분 날씨'],['word','📒 단어 하나'],['sentence','📖 좋았던 문장'],['choice','🔀 This or That'],['photo','📷 사진과 단어'],['blank','🌱 빈칸']];
 // Composing opens in place under the row. One tap picks a card, one more shares it.
 async function compose(start=''){
  if(!usable())return;
  if(!start&&!panel.hidden){panel.hidden=true;paint();return}
  const identity=qaIdentity(),current=()=>identity===qaIdentity()&&panel.isConnected&&!panel.hidden;
  panel.hidden=false;paint();
  const picks=make('div','story-kinds'),body=make('div','story-body'),said=make('p','tiny'),foot=make('div','story-foot'),scope=make('select');
  said.setAttribute('role','status');picks.setAttribute('role','group');picks.setAttribute('aria-label','스토리 종류');
  scope.setAttribute('aria-label','누가 볼까요');for(const [value,title] of [['friends','팔로워만'],...(closed?[]:[['members','회원 전체']])])scope.add(new Option(title,value));
  try{scope.value=localStorage.getItem('studio-story-scope')||'friends'}catch{}
  if(!scope.value)scope.value='friends';
  let chosen=null;
  const send=button('스토리에 올리기','primary',async()=>{
   const extra=chosen?.();if(!extra){setStudioNotice(said,'먼저 하나를 골라 주세요.');return}
   send.disabled=true;setStudioNotice(said);
   try{
    const d=await rpc('post',{...extra,audience:scope.value});if(!current())return;
    try{localStorage.setItem('studio-story-scope',scope.value)}catch{}
    panel.hidden=true;panel.replaceChildren();take(d);studioToast('올렸어요. 24시간 뒤에 사라져요.')
   }catch(e){if(current())setStudioNotice(said,e.message,'error')}finally{send.disabled=false}
  });
  foot.append(...(teacher()?[]:[scope]),send,button('닫기','',()=>{panel.hidden=true;paint();bar.querySelector('.story-add')?.focus()}));
  panel.replaceChildren(picks,body,foot,said);
  // A list of buttons where one is chosen.
  const list=(items,label,pick)=>{
   const row=make('div','story-options');row.setAttribute('role','group');row.setAttribute('aria-label',label);
   items.forEach((item,index)=>{const b=button(item,'',()=>{for(const other of row.children)other.setAttribute('aria-pressed',String(other===b));pick(index)});b.setAttribute('aria-pressed','false');row.append(b)});
   return row
  };
  const field=(label,max,lang='en')=>{const input=make('input');input.maxLength=max;input.lang=lang;input.placeholder=label;input.setAttribute('aria-label',label);input.autocomplete='off';return input};
  let saved=null;
  const options=async()=>saved||=await rpc('options');
  async function choose(kind){
   chosen=null;setStudioNotice(said);body.replaceChildren();
   for(const b of picks.children)b.setAttribute('aria-pressed',String(b.dataset.kind===kind));
   if(kind==='garden'){chosen=()=>({kind});body.append(make('p','','지금 내 Greenhouse 모습이 그대로 올라가요.'));return}
   if(kind==='weather'){body.append(list(data.weather.map(([,face,en])=>face+' '+en),'오늘의 기분',n=>{chosen=()=>({kind,weather:data.weather[n][0]})}));return}
   if(kind==='choice'){body.append(list(data.choice.map(pair=>pair.join('  or  ')),'질문',n=>{chosen=()=>({kind,choice:n})}));return}
   if(kind==='note'){const text=field('한 문장',160);body.append(text);chosen=()=>text.value.trim()&&{kind,text:text.value.trim()};text.focus();return}
   if(kind==='blank'){
    const text=field('이어서 쓰기',120);let index=-1;text.hidden=true;
    body.append(list(data.blank.map(s=>s.trim()+' …'),'문장 시작',n=>{index=n;text.hidden=false;text.placeholder=data.blank[n];text.focus()}),text);
    chosen=()=>index>=0&&text.value.trim()&&{kind,blank:index,text:text.value.trim()};return
   }
   if(kind==='photo'){
    const file=make('input'),word=field('영어 단어 하나 (예: peaceful)',40),shot=make('img','story-shot');let photo='';
    file.type='file';file.accept='image/*';file.setAttribute('aria-label','사진 고르기');shot.alt='고른 사진';shot.hidden=true;
    file.onchange=async()=>{photo='';shot.hidden=true;setStudioNotice(said);if(!file.files[0])return;try{photo=await shrink(file.files[0]);if(!shot.isConnected)return;shot.src=photo;shot.hidden=false}catch{setStudioNotice(said,'이 사진은 열 수 없어요. 다른 사진을 골라 주세요.','error')}};
    body.append(file,shot,word,make('p','tiny','얼굴, 집 주소, 차 번호가 보이지 않는지 한 번 봐 주세요. 사진의 위치 정보는 지워져요.'));
    chosen=()=>photo&&word.value.trim()&&{kind,photo,word:word.value.trim()};return
   }
   const waiting=make('p','tiny','불러오는 중…');body.append(waiting);
   try{
    const d=await options();if(!current()||!waiting.isConnected)return;waiting.remove();
    const rows=kind==='word'?d.words:d.sentences;
    if(!rows.length){body.append(make('p','',kind==='word'?'단어장에 저장한 단어가 아직 없어요.':'Reader에서 스크랩한 짧은 문장이 아직 없어요.'));return}
    body.append(list(rows.map(r=>kind==='word'?r.expression+(r.meaning?' · '+r.meaning.slice(0,40):''):r.text),kind==='word'?'내 단어장':'내 스크랩',n=>{chosen=()=>({kind,item:rows[n].id})}))
   }catch(e){if(waiting.isConnected){waiting.remove();setStudioNotice(said,e.message,'error')}}
  }
  picks.append(...kinds().map(([kind,label])=>{const b=button(label,'',()=>void choose(kind));b.dataset.kind=kind;b.setAttribute('aria-pressed','false');return b}));
  if(start)void choose(start);else picks.firstElementChild.focus({preventScroll:true});
  panel.scrollIntoView({block:'nearest'})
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
  else if(story.kind==='journal'){
   // The entry on its own paper, and the way to the whole of it.
   const page=make('div','journal-shared-text story-journal',p.text);page.dataset.journalLayout=p.layout;page.lang='en';
   text('story-small',p.title);card.append(page,button('일기 읽기','primary',async()=>{
    viewer?.close();if(!window.studioSevenBeatitudes)await ensureStudioScripts(null,true);window.studioSevenBeatitudes.openPost(p.post)
   }))
  }
  else if(story.kind==='weather'){const [,emoji,en,ko,art]=weather(p.weather);sky(art);card.append(make('span','story-emoji',emoji));text('story-big',en);text('story-small',ko,'ko')}
  else if(story.kind==='photo'){const photo=make('img');photo.src='/api/stories/photo?id='+encodeURIComponent(story.id);photo.alt='사진 · '+p.word;card.append(photo);text('story-word',p.word)}
  else{
   sky({word:'day-4',sentence:'dawn-1',choice:'sunset-5',blank:'day-2',answer:'dawn-2',note:'day-1'}[story.kind]||'day-1');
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
 function hold(why,on=true){if(on)holds.add(why);else holds.delete(why);if(clock){if(holds.size)clock.pause();else clock.play()}}
 function reading(s){
  const words=JSON.stringify(Object.entries(s.payload).filter(([key])=>['text','title','expression','meaning','word','q','options'].includes(key)).map(([,value])=>value)).split(/\s+/).length;
  return Math.min(20000,Math.max(s.kind==='choice'?8000:6000,3000+words*400))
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
  holds.clear();shown='';if(document.hidden)holds.add('hidden');
  document.addEventListener('visibilitychange',()=>hold('hidden',document.hidden),{signal});
  // A finger or the mouse resting on the card holds it, as in photo apps.
  viewer.addEventListener('pointerdown',e=>{if(e.target.closest('.story-card')&&!e.target.closest('button'))hold('press')});
  for(const type of ['pointerup','pointercancel','blur'])window.addEventListener(type,()=>hold('press',false),{signal});
  viewer.addEventListener('click',()=>{if(viewer===mine)hold('report',!!mine.querySelector('.garden-report select'))});
  viewer.onkeydown=e=>{if(e.target.matches('select,input'))return;if(e.key==='ArrowRight')step(1);if(e.key==='ArrowLeft')step(-1)};
  showTemporaryDialog(viewer);
  viewer.addEventListener('close',()=>{off.abort();if(viewer===mine){clock?.cancel();clock=viewer=null}if(identity===qaIdentity())paint()},{once:true});
  render()
 }
 function step(by){
  if(index+by>=0&&index+by<group.stories.length){index+=by;render();return}
  const at=groups.findIndex(g=>g===group)+by,next=groups[at];
  if(next){group=next;index=by>0?0:next.stories.length-1;render()}else if(by>0)viewer?.close()
 }
 function render(notice=''){
  const s=story();if(!viewer||!s)return;
  const from=s.id===shown?Math.min(clock?.currentTime||0,reading(s)-2500):0,onPause=document.activeElement?.classList.contains('story-pause');
  clock?.cancel();clock=null;shown=s.id;for(const why of ['press','people','report','ask','busy','photo'])holds.delete(why);
  markSeen(s.id);
  const told=qaIdentity()+s.id;
  if(!s.mine&&!sent.has(told)){sent.add(told);rpc('seen',{id:s.id}).catch(()=>sent.delete(told))}
  const top=make('div','story-top'),dots=make('div','story-dots'),said=make('p','tiny',notice),foot=make('div','story-actions'),stage=make('div','story-stage');
  let list=null;
  said.setAttribute('role','status');
  dots.append(...group.stories.map((_,n)=>make('i',n<index?'on':n===index?'now':'')));const fill=make('b');dots.children[index].append(fill);dots.setAttribute('role','img');dots.setAttribute('aria-label',(index+1)+' / '+group.stories.length);
  const name=make('div','story-who'),who=group.code&&group.visit?button(group.name,'link',()=>{viewer.close();void studioFriends.visit(group.code)}):make('strong','',group.name);
  name.append(avatar(group),who,make('time','',seoulConversationTime(s.created,true)));
  const pause=button('','story-pause',()=>{hold('button',!holds.has('button'));mark()}),mark=()=>{const still=holds.has('button');pause.replaceChildren(teacherActionIcon(still?'play':'pause'));pause.setAttribute('aria-label',still?'계속 넘기기':'잠시 멈추기')};
  mark();name.append(pause);
  const close=button('','story-close',()=>viewer.close());close.setAttribute('aria-label','닫기');close.append(teacherActionIcon('close'));name.append(close);top.append(dots,name);
  const back=button('','story-step back',()=>step(-1)),next=button('','story-step next',()=>step(1));back.append('‹');next.append('›');back.setAttribute('aria-label','이전 스토리');next.setAttribute('aria-label','다음 스토리');
  back.disabled=!index&&groups[0]===group;stage.append(face(s),back,next);
  if(s.mine){
   const seenBy=s.viewers||[],people=make('div','story-people'),names=make('ul','story-viewers');names.hidden=true;names.id='storyViewers';names.setAttribute('aria-label','본 사람');
   names.append(...seenBy.map(p=>{
    const row=make('li');row.append(p.code&&!teacher()?button(p.name,'link',()=>{viewer.close();void studioFriends.openChat(p.code)}):make('span','',p.name));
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
   foot.append(row);
   if(group.message){const write=button('메시지','',()=>{viewer.close();void studioFriends.openChat(group.code,group.name)});foot.append(write)}
   if(teacher())foot.append(button('내리기','',()=>{if(ask('스토리를 내릴까요?'))void act('delete')}));
   else if(!group.studio)foot.append(button('신고','link garden-comment-report',()=>studioFriends.reportForm(foot,reason=>rpc('report',{id:s.id,reason}))))
  }
  viewer.replaceChildren(top,stage,foot,...(list?[list]:[]),said);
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
   if(!same){dialog.close();return}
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
 function sync(){if(viewer&&owner!==qaIdentity())viewer.close()}
 return {mount,share,openMine,sync}
})();
