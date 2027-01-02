// The studio supplies session identity, transport and the existing plant artwork.
window.studioFriends=(()=>{
 'use strict';
 const dialog=studioFormDialog('studioFriendsDialog','friendTitle'),header=make('div','friend-line friend-top'),body=make('section'),status=make('div');
 dialog.classList.add('friend-sheet','neighbor-surface');status.setAttribute('role','status');
 dialog.append(header,body,status);
 const line=(...nodes)=>{const row=make('div','friend-line');row.append(...nodes);return row};
 const rpc=(action,data={})=>studioJsonRequest('friends',{action,...data},undefined,{noStore:true});
 let waterPopup,waterOwner,waterDayTimer;
 // Seoul calendar days, not elapsed 24 hours. No API polling, and a stale tab
 // never authorizes watering: the server still enforces owner/day/visitor.
 const dayMillis=86400000,seoulOffset=9*3600000;
 function releaseDailyWater(){
  clearTimeout(waterDayTimer);waterDayTimer=undefined;
  const today=seoulDayKey();
  for(const b of document.querySelectorAll('button[data-garden-water-day]')){
   if(b.dataset.gardenWaterDay!==today){
    delete b.dataset.gardenWaterDay;b.disabled=false;
    b.setAttribute('aria-label','물주기');b.title='물주기';
    if(b.dataset.gardenWaterText==='1')b.textContent='물주기';
   }
  }
  if(document.querySelector('button[data-garden-water-day]'))scheduleWaterDay()
 }
 function scheduleWaterDay(){
  if(waterDayTimer!==undefined)return;
  waterDayTimer=setTimeout(releaseDailyWater,dayMillis-(Date.now()+seoulOffset)%dayMillis+50)
 }
 document.addEventListener('visibilitychange',()=>{if(!document.hidden)releaseDailyWater()});
 addEventListener('pageshow',releaseDailyWater);
 function dailyWaterButton(b,watered,day=seoulDayKey(),words=false){
  const done=!!watered&&day===seoulDayKey();
  const title=done?(words?'오늘 물주기 완료':'물주기 완료'):'물주기';
  b.disabled=done;b.setAttribute('aria-label',title);b.title=title;
  if(words){b.dataset.gardenWaterText='1';b.textContent=title}
  if(done){b.dataset.gardenWaterDay=day;scheduleWaterDay()}
 }
 // The server keeps each visitor's turn, so a reload or another device never restarts the round.
 function showWaterMessage(d,plant,previousWilt,invite,share,confirmed=false,text=''){
  const message=d.water_message||(confirmed?['Watering complete.','물주기를 완료했어요.']:null);
  if(message&&plant)presentWaterMessage(plant,message,invite,share,null,previousWilt,false,confirmed&&text?'물과 응원을 보냈어요.':'');
 }
 const encouragementExamples=[
  ['Have a good day!','좋은 하루 보내세요'],['Keep going!','계속 힘내세요'],
  ['You’re doing great!','잘하고 있어요'],['Keep growing!','계속 성장해 나가요'],
  ['One step at a time.','한 걸음씩 나아가요'],['You’ve got this!','할 수 있어요!'],
  ['I believe in you.','당신을 믿어요'],['Enjoy the little things.','작은 행복을 즐겨요'],
  ['Take it at your own pace.','자신만의 속도로 나아가요'],['Every effort counts.','모든 노력이 소중해요'],
  ['Keep up the good work!','지금처럼 계속 힘내세요'],['You made progress today.','오늘도 한 걸음 성장했어요']
 ];
 const wateringQuotes=[
  'A little kindness goes a long way.','Small things make a difference.',
  'Kindness helps us grow.','Good things take time.',
  'A little care goes a long way.','Every day is a fresh start.',
  'Grow at your own pace.','A small act can brighten a day.'
 ];
 let previousWateringQuote='',previousEncouragementExamples=[];
 function nextWateringQuote(){
  const available=wateringQuotes.filter(quote=>quote!==previousWateringQuote);
  previousWateringQuote=available[Math.floor(Math.random()*available.length)];return previousWateringQuote
 }
 function chooseEncouragementExamples(){
  // The four examples (including the placeholder) never repeat on consecutive opens.
  const available=encouragementExamples.filter(pair=>!previousEncouragementExamples.includes(pair));
  const chosen=[];
  while(chosen.length<4)chosen.push(available.splice(Math.floor(Math.random()*available.length),1)[0]);
  previousEncouragementExamples=chosen;return chosen
 }
 function confirmWater(plant,commit){
  const form=make('form','garden-encourage-form'),input=make('textarea'),said=make('p','tiny'),
   choices=make('div','garden-encourage-choices'),label='물과 응원 주기',send=submitButton(label,'primary');
  const identity=qaIdentity(),examples=chooseEncouragementExamples();input.rows=2;input.maxLength=500;input.placeholder=examples[3][0];input.setAttribute('aria-label','응원 쓰기');send.title=label;
  said.setAttribute('role','status');
  for(const [en,ko] of examples.slice(0,3)){
   const pick=button('','secondary',()=>{input.value=en;input.focus({preventScroll:true})});
   const english=make('span','',en),korean=make('small','',ko);english.lang='en';korean.lang='ko';pick.append(english,korean);choices.append(pick)
  }
  form.append(choices,input,send,said);
  form.onsubmit=async e=>{
   e.preventDefault();if(send.disabled||identity!==qaIdentity()||!form.isConnected)return;
   form.dataset.busy='1';send.disabled=true;input.disabled=true;for(const b of choices.children)b.disabled=true;setStudioNotice(said);
   try{
    await commit(input.value.trim());
    if(form.isConnected)form.closest('dialog')?.close()
   }catch(error){
    if(form.isConnected&&identity===qaIdentity()){delete form.dataset.busy;input.disabled=false;for(const b of choices.children)b.disabled=false;send.disabled=false;setStudioNotice(said,error.message,'error')}
   }
  };
  presentWaterMessage(plant,[nextWateringQuote(),''],null,null,form,undefined,true)
 }
 // The usual sizes come from CSS. When a long message or enlarged text would need scrolling,
 // share the reduction between the picture and the words, and only as much as it takes.
 function fitWaterMessage(popup,korean){
  if(!popup.open)return;
  const size=(name,value)=>popup.style.setProperty('--water-'+name,String(value));
  let picture=1,text=1;
  size('picture',picture);size('text',text);
  const smallest=Math.min(1,13/parseFloat(getComputedStyle(korean).fontSize));
  // Measure whole words: shrink an enlarged word instead of splitting it.
  popup.style.overflowWrap='normal';
  const words=korean.parentNode;
  const overflows=()=>[popup,words].some(e=>e.scrollHeight>e.clientHeight||e.scrollWidth>e.clientWidth);
  for(const [pictureLimit,textLimit] of [[.8,Math.max(.8,smallest)],[.6,smallest]]){
   while(overflows()&&picture>pictureLimit)size('picture',picture=Math.round(picture*20-1)/20);
   while(overflows()&&text>textLimit)size('text',text=Math.max(textLimit,text-.04));
  }
  popup.style.overflowWrap='';
 }
 // Use the same scene for an administrator's local preview, without consuming a watering.
 // `invite` adds one quiet link to 오늘의 10분.
 function presentWaterMessage(plant,[english,korean],invite,share,hello,previousWilt,pending=false,confirmation=''){
  // WebKit can deliver the previous dialog's close event after the next
  // preview opens. Retire its IDs before the new description goes live.
  if(waterPopup){waterPopup.close();waterPopup.remove()}
  const en=make('div','garden-water-en',english),ko=make('div','garden-water-ko',korean);
  en.lang='en';ko.lang='ko';en.id='gardenWaterEnglish';ko.id='gardenWaterKorean';
  const popup=make('dialog','studio-compact-dialog garden-water-popup');
  popup.dataset.ownerView=currentStudioView;
  popup.setAttribute('aria-label',pending?'물주기':'물주기 완료');
  popup.setAttribute('aria-describedby',korean?en.id+' '+ko.id:en.id);
  // Use the watered garden's freshly rendered plant, including its variety, phase and wilt.
  const scene=make('div','garden-water-scene');
  if(plant)scene.append(plant.cloneNode(true));
  if(plant&&!plant.querySelector('.garden-watering-pot')){
   scene.insertAdjacentHTML('beforeend',StudioGardenArt.wateringCan())
  }
  const words=make('div','garden-water-text');
  words.append(en);if(korean)words.append(ko);
  if(confirmation){const status=make('p','tiny',confirmation);status.setAttribute('role','status');words.append(status)}
  if(invite)words.append(button('물주러 가기','link garden-water-invite',e=>{e?.stopPropagation?.();popup.close();invite()}));
  if(share)words.append(button('스토리에 올리기','link garden-water-invite',e=>{e?.stopPropagation?.();popup.close();share()}));
  if(hello){hello.onclick=e=>e.stopPropagation();words.append(hello);popup.classList.add('garden-water-encouragement')}
  // Always an obvious way out. It stays last, so the message itself is what opens in focus.
  const dismiss=()=>{if(!hello?.dataset.busy)popup.close()};
  const close=button('','garden-water-close',e=>{e?.stopPropagation?.();dismiss()});
  close.setAttribute('aria-label','닫기');close.append(teacherActionIcon('close'));popup.autofocus=true;
  popup.append(scene,words,close);
  popup.onclick=e=>{if(!hello||e.target===popup)dismiss()};
  popup.oncancel=e=>{if(hello?.dataset.busy)e.preventDefault()};
  popup.onkeydown=e=>{if(e.target.closest('button,textarea,input,form'))return;if(e.key==='Enter'||e.key===' '){e.preventDefault();dismiss()}};
  showTemporaryDialog(popup);
  popup.focus({preventScroll:true});
  if(!pending&&scene.firstElementChild)StudioGardenArt.recover(scene.firstElementChild,previousWilt);
  const fit=()=>fitWaterMessage(popup,korean?ko:en);
  if(!hello){fit();document.fonts?.ready.then(fit);addEventListener('resize',fit)}
  waterPopup=popup;waterOwner=qaIdentity();
  // A message with a link waits for the reader. Tapping anywhere still closes it.
  const timeout=invite||share||hello||confirmation?0:setTimeout(()=>popup.close(),4500);
  popup.onclose=()=>{
   clearTimeout(timeout);removeEventListener('resize',fit);
   if(waterPopup===popup){waterPopup=null;waterOwner=''}
  }
 }
 function visitTodayLearning(){
  const today=document.getElementById('todayLearning');
  if(!today||today.hidden)return;
  today.open=true;
  today.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'});
  today.querySelector('summary').focus({preventScroll:true});
 }
 let epoch=0,owner='',timer,strip,gardenMenu,stripTalk,stripSend,stripSaid;
 const valid=id=>id===epoch&&owner===qaIdentity()&&dialog.open;
 // A surface is the dialog or the Greenhouses page. It owns its notices, freshness check and return path.
 const sheet={status,token:()=>epoch,valid,back:null,done:async()=>{}};
 function asyncButton(label,fn,cls='',surface=sheet){
  const b=button(label,cls,async()=>{
   const id=surface.token();b.disabled=true;setStudioNotice(surface.status);
   try{await fn(b)}catch(e){if(surface.valid(id))setStudioNotice(surface.status,e.message,'error')}
   finally{b.disabled=false}
  });return b
 }
 function screen(title,back){
  clearInterval(timer);epoch++;owner=qaIdentity();header.replaceChildren();body.replaceChildren();setStudioNotice(status);
  const heading=make('strong','',title);heading.id='friendTitle';
  if(back){const prev=asyncButton('←',back);prev.setAttribute('aria-label','뒤로');header.append(prev)}
  const close=asyncButton('×',()=>dialog.close());close.setAttribute('aria-label','닫기');
  header.append(heading,close);if(!dialog.open)dialog.showModal();dialog.scrollTop=0;close.focus();return epoch
 }
 dialog.onclose=()=>{epoch++;clearInterval(timer);body.replaceChildren();header.replaceChildren();setStudioNotice(status);if(onPane())void loadPane()};
 async function load(title,action,args,render,back){
  const id=screen(title,back);setStudioNotice(status,'불러오는 중…');
  try{const result=await rpc(action,args);if(valid(id)){setStudioNotice(status);render(result)}}
  catch(e){if(valid(id))setStudioNotice(status,e.message,'error')}
 }
 const open=()=>{if(dialog.open)dialog.close();view('neighborsPage')};
 // The total, like hearts. On my own Greenhouse it opens the names.
 function received(d,cls,back=null,drop=true,history=null){
  if(!d.drops&&!history)return '';
  // A filled drop and the number, as a heart carries its count. Beside a watering button the button is the drop.
  const text=(d.drops||0).toLocaleString();
  const total=d.mine?button(text,cls,()=>history?history.toggle():void waterers(back)):make('span',cls,text);
  if(drop){const icon=teacherActionIcon('water-drop');icon.classList.add('water-drop-filled');total.prepend(icon)}
  if(!d.mine)total.setAttribute('role','img');
  total.setAttribute('aria-label','받은 물 '+(d.drops||0)+(d.mine?', 누가 줬는지 보기':''));
  history?.connect(total);
  return total
 }
 const waterers=back=>load('받은 물','waterers',{},d=>{
  body.replaceChildren(...d.people.map(p=>{
   const times=make('small','',(p.times>1?p.times.toLocaleString()+'번 · ':'')+(p.day===seoulDayKey()?'오늘':Number(p.day.slice(5,7))+'월 '+Number(p.day.slice(8,10))+'일'));
   const row=line(make('strong','',p.name+(p.mine?' (나)':'')));
   if(p.message)row.append(button('메시지','',()=>chat(p,()=>waterers(back))));
   if(p.visit&&browsing())row.append(button('정원','',()=>visit(p.code,()=>waterers(back))));
   row.classList.add('person');row.firstChild.after(times);return row
  }));
  if(!d.people.length)body.append(make('small','','아직 받은 물이 없어요.'))
 },back);
 // The same reasons as the journal board, opened in place under what it names.
 function reportForm(anchor,send){
  const open=anchor.parentElement.querySelector(':scope>.garden-report');if(open){open.remove();return}
  const form=make('form','garden-report'),reason=make('select'),said=make('p','tiny'),submit=submitButton('신고하기','primary');
  reason.setAttribute('aria-label','신고 이유');reason.required=true;said.setAttribute('role','status');
  for(const [value,title] of [['','신고 이유'],['abuse','욕설·비방'],['sexual','음란·불쾌한 내용'],['privacy','개인정보 노출'],['spam','광고·도배'],['other','기타']])reason.add(new Option(title,value));
  form.append(reason,submit,button('취소','',()=>form.remove()),said);
  form.onsubmit=async e=>{
   e.preventDefault();if(submit.disabled||!reason.value)return;
   const identity=qaIdentity();submit.disabled=true;setStudioNotice(said);
   try{await send(reason.value);if(!form.isConnected||identity!==qaIdentity())return;form.replaceChildren(said);setStudioNotice(said,'신고가 접수되었어요. 확인 후 처리할게요.','success')}
   catch(e){if(form.isConnected)setStudioNotice(said,e.message,'error')}finally{submit.disabled=false}
  };
  anchor.after(form);reason.focus({preventScroll:true});form.scrollIntoView({block:'nearest'})
 }
 // Open reports lead the teacher's page until each one is settled.
 let reportBox;
 async function loadReports(){
  reportBox?.remove();if(qaIdentity()!=='teacher'||!onPage())return;
  const box=reportBox=make('section','garden-reports'),said=make('p','tiny');said.setAttribute('role','status');box.setAttribute('aria-label','신고');
  const paint=items=>{
   box.replaceChildren();if(!items.length)return;
   box.append(make('strong','','신고 '+items.length));
   for(const r of items){
    const row=make('div','garden-report-row'),actions=line();
    const act=(label,remove)=>asyncButton(label,async()=>{
     if(remove&&!confirm(r.kind==='comment'?'댓글을 삭제할까요?':'게시판에서 내릴까요?'))return;
     const d=await rpc('decide',{kind:r.kind,target:r.target,remove});if(qaIdentity()!=='teacher')return;
     paint(d.items);void refreshSiteNotices();if(remove&&r.kind==='comment'){feed.clear();void feed.fill()}
    },'',{status:said,token:()=>0,valid:()=>box.isConnected});
    actions.append(act(r.kind==='message'?'확인 완료':'유지',false));
    if(r.kind!=='message')actions.append(act(r.kind==='comment'?'댓글 삭제':'내리기',true));
    row.append(make('strong','',r.name+' · '+r.title),make('p','',r.text),make('p','tiny','신고 '+r.count+'건 · '+r.reasons.join(', ')),actions);box.append(row)
   }
   box.append(said)
  };
  pageHost.querySelector('#neighborsBoard').prepend(box);
  try{const d=await rpc('reports');if(box.isConnected&&qaIdentity()==='teacher')paint(d.items)}
  catch(e){if(box.isConnected){box.append(said);setStudioNotice(said,e.message,'error')}}
 }
 const emojiRow=studioComments.emojiRow;
 const onlyEmoji=text=>text.length<=16&&/^(?:\p{Extended_Pictographic}|\p{Emoji_Modifier}|[\u200d\ufe0f\s])+$/u.test(text);
 // Water-linked messages are read here, not in a comment composer.
 function encouragements(d,code,active,expanded=false){
  const panel=make('details','garden-encouragements'),heading=make('summary'),
   list=make('div','garden-encouragement-list'),said=make('p','tiny'),more=button('더 보기','secondary',()=>void load(false));
  const title=make('strong','','받은 응원'),count=make('span','garden-encouragement-count');
  heading.append(title,count);panel.append(heading,list,more,said);said.setAttribute('role','status');
  const identity=qaIdentity(),current=()=>active()&&identity===qaIdentity()&&panel.isConnected;
  let offset=0,busy=false,loaded=false;
  const update=n=>{d.encouragements=n;count.textContent=n?String(n):''};
  update(d.encouragements||0);more.hidden=true;
  const row=item=>{
   const entry=make('article','garden-encouragement-entry'),face=make('span','cmt-face'),copy=make('div'),head=make('div','friend-line'),name=make('strong','',item.name),date=make('time','',boardDate(item.created)),text=make('p','',item.text),actions=make('div','friend-line');
   if(/^\/api\/friends\/comment-photo\?[\w=&-]+$/.test(item.photo||'')){
    const img=make('img');img.src=item.photo;img.alt='';img.loading='lazy';img.onerror=()=>paintAvatar(face,null,item.name);face.append(img)
   }else paintAvatar(face,null,item.name);
   head.append(name,date);copy.append(head,text,actions);entry.append(face,copy);
   if(item.can_delete)actions.append(button('삭제','link',async()=>{
    if(!confirm('응원을 삭제할까요?'))return;
    try{await rpc('uncomment',{code,id:item.id});if(current())void load(true)}catch(e){if(current())setStudioNotice(said,e.message,'error')}
   }));
   if(identity.startsWith('student:')&&!item.mine)actions.append(button('신고','link',()=>reportForm(actions,reason=>rpc('report',{code,id:item.id,reason}))));
   if(!actions.childElementCount)actions.remove();
   return entry
  };
  function apply(result,reset=true){
   if(reset){list.replaceChildren();offset=0}
   update(result.count);offset+=result.items.length;
   if(!offset)list.replaceChildren(make('p','tiny','아직 받은 응원이 없어요.'));
   else list.append(...result.items.map(row));
   more.hidden=!result.more;loaded=true
  }
  async function load(reset=true){
   if(busy||!current())return;
   busy=true;more.disabled=true;setStudioNotice(said);
   try{const result=await rpc('encouragements',{code,offset:reset?0:offset});if(current())apply(result,reset)}
   catch(e){if(current()){setStudioNotice(said,e.message,'error');more.hidden=false}}
   finally{busy=false;more.disabled=false}
  }
  panel.open=expanded;panel.addEventListener('toggle',()=>{if(panel.open&&!loaded)void load()});
  if(expanded)queueMicrotask(()=>{if(current()&&!loaded)void load()});
  return {panel,load,update,apply:result=>{if(current()){if(panel.open)apply(result);else{update(result.count);loaded=false}}}}
 }
 let waterHistorySerial=0;
 function inlineWaterers(active){
  const section=make('div','garden-waterers-inline'),list=make('div'),said=make('p','tiny');
  section.id='gardenWaterHistory'+(++waterHistorySerial);section.hidden=true;
  section.setAttribute('role','region');section.setAttribute('aria-label','받은 물 내역');
  said.setAttribute('role','status');section.append(list,said);
  let trigger;
  let busy=false;const identity=qaIdentity();
  async function load(){
   if(busy||!active()||!section.isConnected)return;
   busy=true;setStudioNotice(said);
   try{
    const d=await rpc('waterers');if(!active()||identity!==qaIdentity()||!section.isConnected)return;
    list.replaceChildren(...d.people.map(p=>line(make('strong','',p.name+(p.mine?' (나)':'')),make('small','',p.times+'회 · '+p.day))));
    if(!d.people.length)list.append(make('small','','아직 받은 물이 없어요.'))
   }catch(e){if(active()&&section.isConnected)setStudioNotice(said,e.message,'error')}finally{busy=false}
  }
  const sync=()=>trigger?.setAttribute('aria-expanded',String(!section.hidden));
  return {section,connect:button=>{trigger=button;button.setAttribute('aria-controls',section.id);sync()},toggle:()=>{
   section.hidden=!section.hidden;sync();if(!section.hidden)void load()
  }}
 }
 // The way from someone's Greenhouse to what they last shared. Nothing shared, nothing shown.
 function journalLink(d){
  if(!d.journal)return '';
  const link=button('최근 일기','garden-journal-link',async()=>{
   if(dialog.open)dialog.close();
   if(!window.studioSevenBeatitudes)await ensureStudioScripts(null,true);
   window.studioSevenBeatitudes.openPost(d.journal.post)
  });
  link.setAttribute('aria-label',(d.name?d.name+'의 ':'')+'최근 일기 읽기');
  link.title=Number(d.journal.day.slice(5,7))+'월 '+Number(d.journal.day.slice(8,10))+'일 일기';
  return link
 }
 // Each cell of a painting has clear edges, so the highest painted point of every column is read once.
 const inkTops=new Map();
 function inkTop(image){
  const box=['x','y','width','height'].map(k=>Number(image.getAttribute(k))),url=image.getAttribute('href'),key=url+box;
  if(!inkTops.has(key))inkTops.set(key,(async()=>{
   const sheet=new Image();sheet.src=url;await sheet.decode();
   const n=48,canvas=document.createElement('canvas');canvas.width=canvas.height=n;
   const ink=canvas.getContext('2d',{willReadFrequently:true}),points=[];ink.drawImage(sheet,...box.map(v=>v*n));
   const seen=ink.getImageData(0,0,n,n).data;
   for(let x=0;x<n;x++)for(let y=0;y<n;y++)if(seen[(y*n+x)*4+3]>40){points.push([(x+.5)/n,y/n]);break}
   return points
  })().catch(()=>{inkTops.delete(key);return []}));
  return inkTops.get(key)
 }
 // The bubble sits right above the tallest plant, and its tip points at the one still growing.
 function perchLine(frame,line){
  let turn=0;line.classList.add('unplaced');
  const perch=async()=>{
   const mine=++turn,cells=[...frame.querySelectorAll('.garden-scene-pot svg svg>image')],inks=await Promise.all(cells.map(inkTop));
   const room=frame.querySelector('.garden-scene').getBoundingClientRect();
   if(mine!==turn||!room.height)return;
   let top=Infinity;
   cells.forEach((cell,i)=>{const m=cell.parentNode.getScreenCTM();
    if(m)for(const [x,y] of inks[i])top=Math.min(top,m.b*x+m.d*y+m.f)});
   if(top<Infinity){
    line.style.top=Math.max(room.height*.03,top-room.top-line.offsetHeight-room.width*.09)+'px';
    const plant=frame.querySelector('.growing').getBoundingClientRect(),left=line.getBoundingClientRect().left;
    line.style.setProperty('--tip',Math.min(line.offsetWidth-26,Math.max(26,plant.left+plant.width/2-left))+'px')
   }
   line.classList.remove('unplaced')
  };
  const watch=new ResizeObserver(()=>void perch());watch.observe(frame);watch.observe(line);
  return ()=>void perch()
 }
 // The garden is seen first. Two or three lines of the journal behind it stand in a bubble, and a tap opens the rest.
 function journalLine(d,active){
  if(!d.journal?.hook)return null;
  const english=text=>/[가-힣]/.test(text)?'ko':'en',line=button('','garden-line',()=>void toggle()),panel=make('section','garden-writing');
  let read=null,busy=false,entry=null;
  // The same page as on Favbread: its paper, handwriting, stickers and photo. Plain words stand in when it cannot be drawn.
  async function decorated(post){
   try{
    if(typeof StudioJournalEditor==='undefined')await ensureStudioScripts(null,true);
    const item=(await studioJsonRequest('diary/community?page=1&post='+encodeURIComponent(post),undefined,undefined,{noStore:true})).items?.[0];
    if(!item)return null;
    const card=make('article','journal-card diary-feed-post garden-writing-page'),body=make('div','journal-card-body diary-feed-body');
    if(item.card_design?.layout)card.dataset.journalLayout=item.card_design.layout;
    StudioJournalEditor.renderSharedEntry(body,item);body.querySelector(':scope>.journal-decoration-toggle')?.remove();
    const page=body.querySelector('.journal-shared-text');card.append(body);
    if(page){journalCardPage(page);journalReading((tag,text='',cls='')=>make(tag,cls,text),(text,run,cls='')=>button(text,cls,run),page)}
    return card
   }catch{return null}
  }
  panel.hidden=true;panel.setAttribute('aria-label',(d.name?d.name+'의 ':'')+'일기');line.setAttribute('aria-expanded','false');
  const say=({title,hook})=>{
   const words=make('span','',hook);words.lang=english(hook);line.replaceChildren(words);
   if(title){const head=make('strong','',title);head.lang=english(title);line.prepend(head)}
   line.setAttribute('aria-label',(title?title+'. ':'')+hook+' '+(d.name?d.name+'의 ':'')+'일기 읽기')
  };
  async function choose(text){
   if(busy)return;busy=true;
   try{const r=await rpc('line',{code:d.code,line:text});if(active()){d.journal.hook=r.hook;say(r);read=r;render()}}
   catch(e){if(active())setStudioNotice(said,e.message,'error')}finally{busy=false}
  }
  const said=make('p','tiny');said.setAttribute('role','status');
  function render(){
   const words=make('p','garden-writing-text',read.text),date=make('small','',Number(read.day.slice(5,7))+'월 '+Number(read.day.slice(8,10))+'일 일기');
   words.lang=english(read.text);panel.replaceChildren(date);
   if(read.title){const title=make('strong','',read.title);title.lang=english(read.title);panel.append(title)}
   panel.append(entry||words,journalLink(d));
   if(read.lines?.length>1){
    const pick=make('details','garden-lines'),list=make('div');
    pick.open=panel.dataset.picking==='1';pick.ontoggle=()=>{panel.dataset.picking=pick.open?'1':''};
    list.append(...read.lines.map(x=>{const b=button(x.hook,'garden-line-choice',()=>void choose(x.text));b.lang=english(x.hook);b.setAttribute('aria-pressed',String(x.text===read.line));return b}));
    pick.append(make('summary','','보여줄 문장 고르기'),list);panel.append(pick)
   }
   panel.append(said)
  }
  async function toggle(){
   if(busy)return;
   if(!panel.hidden){panel.hidden=true;line.setAttribute('aria-expanded','false');return}
   busy=true;setStudioNotice(said);
   try{if(!read){const r=await rpc('read',{code:d.code});if(!active())return;const page=await decorated(r.post);if(!active())return;read=r;entry=page;render()}}
   catch(e){if(!active())return;setStudioNotice(said,e.message,'error');panel.replaceChildren(said)}
   finally{busy=false}
   panel.hidden=false;line.setAttribute('aria-expanded','true');panel.scrollIntoView({block:'nearest'})
  }
  say(d.journal);return {line,panel}
 }
 // Other members' gardens are visited in the app. Here a member opens only their own.
 const browsing=()=>!!config.gardenBrowsing||qaIdentity()==='teacher';
 const visit=(key,back=null)=>load('정원','visit',{code:key},d=>{if(d.mine||browsing())garden(d,key,back);else body.replaceChildren(make('p','','다른 회원의 정원은 TREEDAYS 앱으로 옮기고 있어요.'))},back);
 // What a member shares, folded under their Greenhouse. Empty parts stay out.
 function shelf(d){
  const box=make('div','profile-shelf'),part=(title,rows)=>{if(!rows.length)return;const fold=make('details'),list=make('div');list.append(...rows);fold.append(make('summary','',title+' '+rows.length),list);box.append(fold)};
  part('공유 일기',(d.journals||[]).map(j=>{
   const row=button('','profile-journal',async()=>{dialog.close();if(!window.studioSevenBeatitudes)await ensureStudioScripts(null,true);window.studioSevenBeatitudes.openPost(j.post)});
   row.append(make('span','',j.title||'일기'),make('small','',Number(j.day.slice(5,7))+'월 '+Number(j.day.slice(8,10))+'일'));return row
  }));
  part('단어장',(d.notes?.vocab||[]).map(v=>{const row=make('p');const word=make('strong','',v.expression);word.lang='en';row.append(word,' '+v.meaning);return row}));
  part('오답노트',(d.notes?.mistake||[]).map(m=>{const row=make('p'),old=make('s','',m.before),fresh=make('strong','',m.after);old.lang=fresh.lang='en';row.append(old,' → ',fresh);return row}));
  return box
 }
 // A flower for every third day two members watered each other. It only grows; a missed day takes nothing away.
 function togetherLine(d){
  if(!d.together)return '';
  const flowers=Math.floor(d.together/3),next=3-d.together%3;
  return make('small','garden-together','함께 물 준 날 '+d.together+'일'+(flowers?' · '+'🌸'.repeat(Math.min(5,flowers))+(flowers>5?' '+flowers:''):' · '+next+'일 더 함께하면 꽃이 피어요'))
 }
 function garden(d,key,back,talk=null,shared=null){
  if(d.name&&!d.mine)header.querySelector('strong').textContent=d.name;
  const box=make('div','garden-visit');
  const g=StudioGardenArt.growth('',d.phase,d.variety_offset||(d.new_seed?30:0),null,d.seed);
  box.innerHTML=StudioGardenArt.plant(g.stage,g.n,g.cycle,d.seed,'visit',d.wilt,undefined,true,d.look?.pot||greenhousePot,d.watered);
  const waters=d.mine?inlineWaterers(()=>dialog.open&&qaIdentity()===owner):null;
  box.append(make('strong','',g.phase+' · '+['생기 가득','조금 시들었어요','시들었어요'][d.wilt]),received(d,'garden-received',()=>visit(key,back),true,waters));
  body.replaceChildren(box);
  if(typeof d.encouragements==='number'&&!talk){const id=epoch;talk=encouragements(d,key,()=>valid(id),true)}
  if(d.can_water){
   const water=asyncButton(d.watered?'오늘 물주기 완료':'물주기',async()=>{
    const id=epoch,commit=async(text,confirmed=false)=>{
     if(!valid(id))return;
     const r=await rpc('water',{code:key,...(confirmed?{encouragement:text}:{})});
     if(!valid(id))return;
     garden(r,key,back,talk,shared);
     if(r.mine)refreshGarden();
     if(r.encouragement_page)talk?.apply(r.encouragement_page);
     showWaterMessage(r,body.querySelector('.garden-visit>svg'),d.wilt,null,null,confirmed,text)
    };
    if(!d.mine&&qaIdentity().startsWith('student:'))confirmWater(box.querySelector('svg'),text=>commit(text,true));
    else await commit()
   },'primary');dailyWaterButton(water,d.watered,seoulDayKey(),true);water.classList.add('garden-water-button');box.append(water)
  }else box.append(make('small','','로그인한 회원만 물을 줄 수 있어요.'));
  box.append(togetherLine(d));
  shared??=shelf(d);body.append(waters?.section||'');
  if(typeof d.encouragements==='number'){
   body.append(talk.panel)
  }
  body.append(shared);
  if(d.mine)body.append(make('small','garden-care-note','3일 쉬면 조금 시들고 7일째 더 시들어요. 물을 주면 오늘 한 단계, 공부하면 바로 회복돼요.'))
 }
 // One button says where I stand and changes it, the same everywhere.
 function followButton(p,control,done,cls=''){
  const [label,kind,name]={none:[p.follower==='following'?'Follow back':'Follow','request',p.name+' 팔로우'],
   requested:['Requested','cancel',p.name+' 팔로우 요청 취소'],following:['Following','unfollow',p.name+' 팔로우 취소']}[p.state];
  const b=control(label,async()=>{
   if(kind==='unfollow'&&!confirm(p.name+'님 팔로우를 취소할까요?'))return;
   const r=await rpc(kind,{code:p.code});await done(r.state)
  },(kind==='request'?'primary ':'')+cls);
  b.setAttribute('aria-label',name);b.lang='en';b.dataset.follow=p.state;return b
 }
 function person(p,surface=sheet){
  // The name opens that member's Greenhouse, as a profile does in a photo app.
  const open=p.visit&&browsing(),title=make('strong','',open?'':p.name),row=line(title);row.classList.add('person');
  const control=(label,fn,cls='')=>asyncButton(label,fn,cls,surface);
  function action(label,kind,primary=false){
   row.append(control(label,async()=>{
    if(['remove','block'].includes(kind)&&!confirm(kind==='block'?p.name+'님을 차단할까요? 서로의 정원과 메시지를 볼 수 없어요.':p.name+'님을 팔로워에서 삭제할까요?'))return;
    const id=surface.token();await rpc(kind,{code:p.code});
    if(['accept','decline','block'].includes(kind))void refreshSiteNotices();
    if(surface.valid(id))await surface.done()
   },primary?'primary':''))
  }
  if(open){const name=control(p.name,()=>visit(p.code,surface.back),'link person-name');name.setAttribute('aria-label',p.name+'의 정원');title.append(name)}
  if(p.follower==='requested'){action('수락','accept',true);action('거절','decline')}
  else if(p.state!=='blocked')row.append(followButton(p,control,async()=>{if(surface.valid(surface.token()))await surface.done()}));
  if(p.message&&p.follower!=='requested')row.append(control('메시지'+(p.unread?' '+p.unread:''),()=>chat(p,surface.back)));
  if(p.state==='blocked')action('차단 해제','unblock');
  else{
   const more=studioMoreControl(control('',()=>{more.remove();if(p.follower==='following')action('팔로워 삭제','remove');action('차단','block')}),p.name+' 관리');
   row.append(more)
  }
  return row
 }
 // The Greenhouse card and the feed edit the same saved audience through this one control.
 let mounted=null;
 const audiences={private:'나만 보기',friends:'팔로워만',members:'회원 전체',public:'전체 공개 (비회원 포함)'};
 async function saveAudience(d,audience){
  const who=qaIdentity();let changed;
  try{changed=await rpc('scope',{audience})}
  catch(e){
   // Only a private account is refused. It can open here, once the member has read what that brings.
   if(e.httpStatus!==409||who!==qaIdentity())throw e;
   if(!confirm('지금은 비공개 계정이에요.\n공개 계정으로 바꾸고 정원을 ‘'+audiences[audience]+'’로 할까요?\n\n누구나 바로 팔로우할 수 있고, 기다리던 팔로우 요청도 모두 수락돼요.'))return false;
   changed=await rpc('scope',{audience,open_account:true})
  }
  if(who!==qaIdentity())return false;
  d.audience=changed.audience;if(mounted&&strip?.dataset.owner===qaIdentity())mounted.audience=changed.audience;
  for(const other of document.querySelectorAll('select[data-garden-audience]'))other.value=changed.audience;
  return true
 }
 function audienceSelect(d,notice,current,saved=()=>{},toast=false){
  const select=make('select');select.setAttribute('aria-label','내 정원 공개 범위');select.dataset.menuIcons='lock people people globe';
  for(const [value,title] of Object.entries(audiences))select.add(new Option(title,value));
  select.value=d.audience;select.dataset.gardenAudience='';
  select.onchange=async()=>{
   select.disabled=true;
   try{const done=await saveAudience(d,select.value);if(current()){
    if(!done){select.value=d.audience;return}
    saved();if(toast){setStudioNotice(notice);studioToast('공개 범위를 저장했어요.')}
    else setStudioNotice(notice,'공개 범위를 저장했어요.','success')
   }}
   catch(e){if(current()){select.value=d.audience;setStudioNotice(notice,e.message,'error')}}
   finally{select.disabled=false}
  };
  return select
 }
 // Treedays opens the member's own Greenhouse. Favbread is the member's social profile: their Greenhouse,
 // Followers, Following with name search, and messages. How many followers someone has shows only there, to that member.
 const tabNames={garden:'내 정원',followers:'Followers',following:'Following',messages:'Messages'};
 const tabIcons={garden:'M12 21V11M12 14C5 14 3 10 3 5c6 0 9 3 9 9Zm0-3c0-5 3-8 9-8 0 5-3 8-9 8Z',followers:'M9 11.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM2.5 20v-1.5a6.5 6.5 0 0 1 13 0V20M16 4.8a3.5 3.5 0 0 1 0 6.4M18.5 14.2a6.5 6.5 0 0 1 3 4.8v1',
  following:'M9 11.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7ZM2.5 20v-1.5a6.5 6.5 0 0 1 13 0V20M16 11l2 2 4-4',messages:'M4 5h16v11H9l-5 4z'};
 let found=new Set();
 // One small news number on a tab: requests to answer, or unread messages.
 const tabNews=(key,count)=>{tabs[key].querySelector('.neighbor-count')?.remove();if(count){const badge=make('span','neighbor-count',count>9?'9+':count);badge.setAttribute('aria-label','새 소식 '+count+'개');tabs[key].append(badge)}};
 const pageHost=document.getElementById('neighborsPage'),navButton=document.getElementById('neighborsNav'),paneHost=document.getElementById('favbreadBoard'),paneNav=document.getElementById('favbreadNav');
 const member=()=>qaIdentity().startsWith('student:')&&!student?.guest_trial&&!local&&!config.review;
 const browsable=()=>!local&&!config.review;
 const onPage=()=>!!pageHost&&currentStudioView==='neighborsPage'&&browsable();
 const onFeed=()=>onPage()&&!pageHost.querySelector('#neighborsBoard').hidden;
 const onPane=()=>!!paneHost&&currentStudioView==='favbreadPage'&&member();
 let feedOwner=null,paneEpoch=0,paneOwner=null,people=[],paneReady=false,navOwner=null,panels,tabs,lists,myCard,findQuery;
 const pane={status:make('p','tiny'),token:()=>paneEpoch,valid:id=>id===paneEpoch&&paneOwner===qaIdentity()&&onPane(),back:null,done:()=>loadPane()};
 pane.status.setAttribute('role','status');
 const named=(label,found)=>found.length?[make('strong','',label),...found.map(p=>person(p,pane))]:[];
 let news=0;
 // News, not a follower count: requests to answer and unread messages.
 function setCount(count){
  news=count;
  for(const target of [paneNav,...document.querySelectorAll('[data-favbread-news]')]){
   if(!target)continue;
   target.querySelector('.neighbor-count')?.remove();
   if(count){const badge=make('span','neighbor-count',count>9?'9+':count);badge.setAttribute('aria-label','새 소식 '+count+'개');target.append(badge)}
  }
 }
 const countNews=list=>list.reduce((n,p)=>n+(p.follower==='requested'?1:0)+(p.unread||0),0);
 function selectTab(key,focus=false){
  for(const [name,tab] of Object.entries(tabs)){
   const chosen=name===key;tab.setAttribute('aria-selected',String(chosen));tab.tabIndex=chosen?0:-1;panels[name].hidden=!chosen;
   if(chosen&&focus)tab.focus()
  }
  // In Favbread's menu, messages have their own place and the rest is 내 프로필. Where that menu shows, the tabs are of people only.
  paneHost.toggleAttribute('data-talks',key==='messages');
  for(const item of paneHost.querySelectorAll('.journal-feed-menu'))item.dataset.feedMenu===(key==='messages'?'messages':'me')?item.setAttribute('aria-current','page'):item.removeAttribute('aria-current');
  setStudioNotice(pane.status)
 }
 function buildPane(){
  if(tabs)return;
  const list=make('nav','neighbor-tabs'),keys=Object.keys(tabNames).filter(key=>key!=='garden'||browsing());
  list.setAttribute('role','tablist');list.setAttribute('aria-label','Favbread');list.lang='en';tabs={};panels={};lists={};
  for(const key of keys){
   const tab=button(tabNames[key],'secondary',()=>selectTab(key)),panel=make('section');
   tab.id='favbreadTab-'+key;panel.id='favbreadPanel-'+key;
   tab.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="'+tabIcons[key]+'"/></svg><span></span>';tab.lastChild.textContent=tabNames[key];tab.dataset.favbreadTab=key;
   tab.setAttribute('role','tab');tab.setAttribute('aria-controls',panel.id);
   panel.setAttribute('role','tabpanel');panel.setAttribute('aria-labelledby',tab.id);
   tab.onkeydown=e=>{
    const step={ArrowRight:1,ArrowLeft:-1}[e.key];if(!step)return;
    e.preventDefault();selectTab(keys[(keys.indexOf(key)+step+keys.length)%keys.length],true)
   };
   tabs[key]=tab;panels[key]=panel;lists[key]=make('div');list.append(tab)
  }
  paneHost.append(favbreadBar('messages'));
  paneHost.append(list,...Object.values(panels),pane.status);buildSearch();for(const key of keys)panels[key].append(lists[key]);selectTab(keys[0])
 }
 function buildSearch(){
  const form=make('form','friend-search friend-line'),input=make('input'),find=submitButton('찾기','primary'),results=make('div','friend-results');
  input.type='search';input.placeholder='이름 (예: Jiyoung)';input.setAttribute('aria-label',input.placeholder);
  input.maxLength=32;input.required=true;input.minLength=2;input.autocomplete='off';
  form.append(input,find);panels.following.append(form,results);
  let request=0;
  // Someone found by name stands in the results only, not a second time in the list below.
  const show=rows=>{found=new Set(rows.map(p=>p.code));paintPane()};
  findQuery=async(quiet=false)=>{
   const query=input.value.trim(),current=++request,id=paneEpoch;if(query.length<2){find.disabled=false;results.replaceChildren();if(found.size)show([]);return}
   find.disabled=true;if(!quiet){results.replaceChildren();setStudioNotice(pane.status,'찾는 중…')}
   try{
    const r=await rpc('search',{query});
    if(!pane.valid(id)||current!==request||input.value.trim()!==query)return;
    setStudioNotice(pane.status);show(r.people);
    results.replaceChildren(...(r.people.length?r.people.map(p=>person(p,pane)):[make('small','','검색 결과가 없어요. 닉네임을 정확히 입력해 주세요.')]))
   }catch(e){if(pane.valid(id)&&current===request)setStudioNotice(pane.status,e.message,'error')}
   finally{if(current===request)find.disabled=false}
  };
  findQuery.clear=()=>{request++;found=new Set();input.value='';find.disabled=false;results.replaceChildren()};
  form.onsubmit=e=>{e.preventDefault();if(form.reportValidity())void findQuery()}
  // An emptied box ends the search, so its last answer never hides someone in the list.
  input.addEventListener('input',()=>{if(!input.value.trim())void findQuery(true)});
 }
 // One conversation per line, the latest first.
 function talkRow(p){
  const row=button('','talk-row'+(p.unread?' unread':''),()=>chat(p));
  const text=make('span','talk-last',(p.last.mine?'나: ':'')+p.last.text);
  row.append(make('strong','',p.name),make('time','',seoulConversationTime(p.last.created,true)),text);
  if(p.unread)row.append(make('span','neighbor-count',p.unread>9?'9+':p.unread));
  return row
 }
 function paintPane(){
  const asked=people.filter(p=>p.follower==='requested'),followers=people.filter(p=>p.follower==='following'),
   following=people.filter(p=>p.state==='following'),sent=people.filter(p=>p.state==='requested'),blocked=people.filter(p=>p.state==='blocked');
  const unread=people.reduce((n,p)=>n+(p.unread||0),0),rows=list=>list.map(p=>person(p,pane)),empty=text=>make('small','',text);
  lists.followers.replaceChildren(...named('받은 요청',asked),...(asked.length&&followers.length?named('Followers',followers):rows(followers)));
  if(!asked.length&&!followers.length)lists.followers.append(empty('아직 팔로워가 없어요.'));
  if(blocked.length){const box=make('details','neighbor-blocked');box.append(make('summary','','차단 목록'),...rows(blocked));lists.followers.append(box)}
  const waiting=sent.filter(p=>!found.has(p.code)),listed=following.filter(p=>!found.has(p.code));
  lists.following.replaceChildren(...named('보낸 요청',waiting),...(waiting.length&&listed.length?named('Following',listed):rows(listed)));
  if(!sent.length&&!following.length)lists.following.append(empty('아직 팔로우하는 회원이 없어요. 닉네임으로 찾거나 공유 일기에서 이름을 눌러 보세요.'));
  const talks=people.filter(p=>p.last).sort((a,b)=>b.last.created-a.last.created);
  lists.messages.replaceChildren(...(talks.length?talks.map(talkRow):[empty('아직 메시지가 없어요. Following에서 말을 걸어 보세요.')]));
  tabNews('messages',unread);tabNews('followers',asked.length);
  setCount(countNews(people))
 }
 // The owner card keeps the existing growth artwork and the existing saved look.
 const looks=[['pot','화분'],['room','공간'],['sky','배경'],['bench','바닥'],['shelf','선반'],['lamp','전등']];
 let growth;
 function releaseLooks(){if(typeof gardenDecorate!=='undefined')gardenDecorate.release()}
 function ownGarden(d,home,alive,done){
  releaseLooks();home.code=d.code;home.state='self';
  const said=make('p','tiny'),identity=qaIdentity(),live=()=>identity===qaIdentity()&&alive(),choices=make('div','garden-tool-choices'),dress=make('div','garden-looks'),items={};
  const card=feed.card(home,alive,done);card.classList.add('garden-mine');
  said.setAttribute('role','status');feed.scopeMenu(card.querySelector('.garden-post-head'),d,said,live);
  let current='';
  const show=part=>{
   current=part;
   for(const [key,item] of Object.entries(items))item.setAttribute('aria-pressed',String(key===part));
   if(!part){releaseLooks();return}
   gardenDecorate.place(choices,part,look=>{if(live()){home.look=look;card.refreshGardenLook()}});
  };
  for(const [part,name] of looks){
   const item=button(name,'garden-tool',()=>show(part));item.dataset.gardenLook=part;item.setAttribute('aria-pressed','false');items[part]=item;dress.append(item);
  }
  dress.hidden=true;dress.id='gardenLooks';dress.setAttribute('role','group');dress.setAttribute('aria-label','꾸미기');
  const open=button('','garden-dress-button',()=>{
   dress.hidden=!dress.hidden;open.setAttribute('aria-expanded',String(!dress.hidden));
   if(dress.hidden)show('');else show(current||'pot');
  });
  open.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24"><path d="M9.9 3.5 11.8 8l4.5 1.9-4.5 1.9-1.9 4.5L8 11.8 3.5 9.9 8 8zM18.5 13.5l1.1 2.9 2.9 1.1-2.9 1.1-1.1 2.9-1.1-2.9-2.9-1.1 2.9-1.1zM18 2v5M15.5 4.5h5"/></svg><span>꾸미기</span>';
  open.dataset.gardenDress='';open.setAttribute('aria-expanded','false');open.setAttribute('aria-controls',dress.id);
  card.querySelector('.garden-post-actions').append(open);
  growth=make('div','garden-growth');growth.hidden=true;const mine=growth;
  card.querySelector('.garden-post-actions').before(growth);
  void refreshGarden().then(()=>{if(live()&&mine===growth&&mounted&&strip?.dataset.owner===identity)paintGrowth()});
  return [card,said,dress,choices,...(StudioFlow.weekOpen()?[StudioFlow.weekButton()]:[]),shelf(home)]
 }
 // A single current milestone, using the same actual five painted markers as My Learning.
 function paintGrowth(){
  if(!growth?.isConnected||!mounted||!Number.isFinite(mounted.growth_points))return;
  const d=mounted,g=StudioGardenArt.growth(d.level,d.growth_points,d.master_count,d.locked_level,qaIdentity(),d.variety_order);
  const head=make('div','garden-growth-head'),english=make('strong','',g.goal),korean=make('span','',g.goalKorean);
  english.lang='en';korean.lang='ko';head.append(english,korean);
  growth.replaceChildren(head,gardenLeaves(g));growth.hidden=false;
 }
 function paintMine(d,home){
  myCard=home;const parts=ownGarden(d,home,onPane,()=>paintPane());
  lists.garden?.replaceChildren(...parts)
 }
 // Treedays opens a member's own garden or a synthetic preview; only 둘러보기 loads the public feed.
 let gardenTabs,ownBoard,ownRun=0;
 const gardenMode=()=>member()?'member':qaIdentity()==='teacher'?'teacher':'guest';
 function demoGarden(active){
  const card=make('article','garden-post garden-mine'),head=make('div','garden-post-head'),frame=make('div','garden-frame'),intro=make('div','friend-line garden-feed-own');
  card.dataset.gardenDemo='';card.setAttribute('aria-label','체험용 정원');head.append(make('strong','','체험용 정원'));
  const picture=greenhouseScene({phase:57,seed:20270102,variety_offset:4,pots:[],growing_place:0,look:{sky:'day-1',pot:'white'},wilt:0,watered:false},revealGreenhouse);
  frame.append(picture);card.append(head,frame);
  if(gardenMode()==='guest')intro.append(make('span','','로그인하면 나만의 정원을 키울 수 있어요.'),button('로그인','primary',()=>{pendingStudentView='neighborsPage';view('loginPage')}));
  // This is a sample plant, not another student's garden. Use only text already explicitly public on Favbread.
  void (async()=>{
   try{
    const d=await studioJsonRequest('diary/community?page=1',undefined,undefined,{noStore:true});
    if(!active()||!card.isConnected)return;
    const post=d.items?.find(x=>x.visibility==='public'&&x.post_key&&x.corrected?.trim());
    if(!post)return;
    const text=post.corrected.replace(/\s+/g,' ').trim(),words=make('span','',text.length>76?text.slice(0,76).trimEnd()+'…':text);
    const bubble=button('','garden-line',async()=>{
     if(!active())return;
     if(!window.studioSevenBeatitudes)await ensureStudioScripts(null,true);
     if(active())window.studioSevenBeatitudes?.openPost(post.post_key)
    });
    words.lang=/[가-힣]/.test(text)?'ko':'en';bubble.append(words);
    if(post.topic_title){const title=make('strong','',post.topic_title);title.lang=/[가-힣]/.test(post.topic_title)?'ko':'en';bubble.prepend(title)}
    bubble.setAttribute('aria-label','전체 공개 일기 읽기: '+words.textContent);
    frame.classList.add('has-line');frame.append(bubble);perchLine(frame,bubble)
   }catch{/* The demo still works when no public entry can be loaded. */}
  })();
  return intro.childElementCount?[card,intro]:[card]
 }
 function showGardens(mine){
  if(!gardenTabs)return;
  ownRun++;ownBoard.hidden=!mine;pageHost.querySelector('#neighborsBoard').hidden=mine;
  for(const tab of gardenTabs.children)if(tab.dataset.gardens)(tab.dataset.gardens==='mine')===mine?tab.setAttribute('aria-current','page'):tab.removeAttribute('aria-current');
  releaseLooks();ownBoard.replaceChildren();
  if(!mine){void openGardenFeed();return}
  feed.clear();
  const id=ownRun,identity=qaIdentity(),alive=()=>id===ownRun&&identity===qaIdentity()&&onPage();
  if(!member()){ownBoard.replaceChildren(...demoGarden(alive));return}
  const said=make('p','tiny','불러오는 중…');said.setAttribute('role','status');ownBoard.replaceChildren(said);
  void (async()=>{
   try{const d=await rpc('list'),home=await rpc('visit',{code:d.code});if(alive())ownBoard.replaceChildren(...ownGarden(d,home,alive,()=>{if(alive())showGardens(true)}))}
   catch(e){if(alive())setStudioNotice(said,e.message,'error')}
  })()
 }
 function placeGardenTabs(){
  const mode=gardenMode();
  if(gardenTabs?.dataset.mode===mode)return;
  if(gardenTabs){releaseLooks();gardenTabs.remove();ownBoard.remove();ownRun++}
  gardenTabs=make('nav','treedays-tabs');gardenTabs.dataset.mode=mode;gardenTabs.setAttribute('aria-label','Treedays 메뉴');
  ownBoard=make('div','card neighbor-surface treedays-own');ownBoard.hidden=true;
  const tab=(label,key,run)=>{const b=button(label,'',run);if(key)b.dataset.gardens=key;gardenTabs.append(b)};
  tab(member()?'내 정원':'체험용 정원','mine',()=>showGardens(true));tab('둘러보기','all',()=>showGardens(false));
  pageHost.querySelector('.hero').after(gardenTabs,ownBoard)
 }
 // Never leave one member's lists for the next person on this browser.
 function clearPane(){
  people=[];paneReady=false;if(!tabs)return;releaseLooks();
  myCard=null;findQuery.clear();
  for(const [key,box] of Object.entries(lists)){box.replaceChildren();tabNews(key,0)}
 }
 // The garden feed: strangers' gardens in a new order each time the menu opens it.
 const feed=(()=>{
  let host,own,grid,more,notice,watcher,run=0,seed=0,after='',ended=false,busy=false,shown=new Set();
  function build(panel){
   host=panel;own=make('div','friend-line garden-feed-own');grid=make('div','garden-feed');notice=make('p','tiny');notice.setAttribute('role','status');
   more=button('더 보기','secondary garden-feed-more',()=>void load());more.hidden=true;
   host.append(own,grid,notice,more);
   // Scrolling brings the next gardens. The button serves the keyboard, and a retry after a failure.
   if(typeof IntersectionObserver==='function')watcher=new IntersectionObserver(entries=>{
    if(entries.some(e=>e.isIntersecting)&&!more.dataset.failed)void load()
   },{rootMargin:'600px 0px'});
   clear()
  }
  function clear(){
   run++;seed=crypto.getRandomValues(new Uint32Array(1))[0];after='';ended=busy=false;shown.clear();scope=mineHead=null;
   if(!host)return;
   watcher?.disconnect();delete more.dataset.failed;more.hidden=true;own.replaceChildren();grid.replaceChildren();setStudioNotice(notice)
  }
  function fill(){
   if(!host||!onFeed())return;
   if(!member()&&!own.childElementCount&&!qaIdentity()&&!student){
    own.append(make('span','','로그인하면 물을 주고 팔로우할 수 있어요.'),button('로그인','primary',()=>{pendingStudentView='neighborsPage';view('loginPage')}))
   }
   if(!shown.size&&!ended)return load()
  }
  // Who sees my garden is chosen in the menu of my own card, as the menu of another garden holds 차단.
  let scope=null,mineHead=null,scopeTitles=0;
  function audience(d){scope=d;placeScope()}
  function placeScope(){
   if(!scope||!mineHead?.isConnected)return;
   const identity=qaIdentity();scopeMenu(mineHead,scope,notice,()=>identity===qaIdentity()&&onFeed())
  }
  function scopeMenu(head,d,notice,here){
   if(head.querySelector('.garden-menu'))return;
   const menu=make('details','garden-menu'),items=make('div','garden-menu-items garden-scope-items'),title=make('b','','공개 범위');
   const dots=studioMoreControl(make('summary'),'내 정원 메뉴');dots.setAttribute('role','button');title.id='gardenScopeTitle'+(++scopeTitles);
   items.setAttribute('role','group');items.setAttribute('aria-labelledby',title.id);
   const paint=()=>{for(const row of items.querySelectorAll('button'))row.setAttribute('aria-pressed',String(row.value===d.audience))};
   items.append(title,...Object.entries(audiences).map(([value,label])=>{
    const row=button(label,'',async()=>{
     close();if(value===d.audience)return;
     try{if(!await saveAudience(d,value)||!here())return;setStudioNotice(notice);paint();studioToast('공개 범위를 저장했어요.')}
     catch(e){if(here())setStudioNotice(notice,e.message,'error')}
    });
    row.value=value;return row
   }));
   menu.append(dots,items);paint();
   const close=bindStudioDropdown(menu,items);head.append(menu)
  }
  async function load(){
   if(busy||ended||!onFeed())return;
   const id=run,fresh=()=>id===run&&onFeed();busy=true;more.disabled=true;delete more.dataset.failed;
   if(!shown.size)setStudioNotice(notice,'불러오는 중…');
   try{
    const d=await rpc('feed',{seed,after});if(!fresh())return;
    setStudioNotice(notice);after=d.after;ended=!d.more;
    for(const item of d.items)if(!shown.has(item.code)){shown.add(item.code);grid.append(card(item))}
    placeScope();
    if(!shown.size)setStudioNotice(notice,'아직 공개된 정원이 없어요.');
    more.hidden=ended
   }catch(e){if(fresh()){setStudioNotice(notice,e.message,'error');more.dataset.failed='1';more.hidden=false}}
   finally{
    if(id===run){
     busy=false;more.disabled=false;
     // Observing again reports a button that is still on screen.
     watcher?.disconnect();if(onFeed()&&!ended&&!more.dataset.failed)watcher?.observe(more)
    }
   }
  }
  const scene=item=>greenhouseScene(item,revealGreenhouse);
  function card(item,shownHere=onFeed,changed=()=>{}){
   const box=make('article','garden-post'),head=make('div','garden-post-head'),name=item.name?(member()?button(item.name,'garden-post-name',()=>void visit(item.code)):make('strong','garden-post-name',item.name)):'',
    actions=make('div','garden-post-actions'),said=make('p','tiny');
   // Reserve the room immediately. A journal needs the painted silhouette
   // for its text, and the current member's pots must be keyboard-ready.
   const lazy=shownHere===onPage&&!item.mine&&!item.journal?.hook&&!item.pot_cycles?.length;
   let waterDay=seoulDayKey(),picture=greenhouseScene(item,revealGreenhouse,lazy);
   const writing=journalLine(item,()=>shownHere()&&box.isConnected),frame=make('div','garden-frame'+(writing?' has-line':''));
   frame.append(picture,writing?.line||'');
   const perch=writing?perchLine(frame,writing.line):()=>{};
   said.setAttribute('role','status');box.setAttribute('aria-label',item.name?item.name+'의 정원':'정원');
   const current=()=>shownHere()&&box.isConnected;
   const talk=typeof item.encouragements==='number'?encouragements(item,item.code,current,item.mine):null;
   const waters=item.mine?inlineWaterers(current):null;
   const identity=qaIdentity(),surface={status:said,token:()=>run,valid:id=>id===run&&identity===qaIdentity()&&shownHere()&&box.isConnected};
   const control=(label,fn,cls='')=>asyncButton(label,fn,cls,surface);
   box.refreshGardenLook=()=>{const fresh=scene(item);picture.replaceWith(fresh);picture=fresh;perch()};
   function paint(){
    const decorate=actions.querySelector('[data-garden-dress]');
    const count=received(item,'garden-post-count',null,!item.can_water,waters);
    actions.replaceChildren(count,writing?'':journalLink(item),decorate||'');
    box.ondblclick=null;
    head.replaceChildren(name);
    if(!item.can_water)return;
    // Watering is the one main action, like a heart. It sits first and fills in once done.
    const water=control('물주기',async()=>{
     const id=run,commit=async(text,confirmed=false)=>{
      if(!surface.valid(id))return;
      const r=await rpc('water',{code:item.code,...(confirmed?{encouragement:text}:{})});if(!surface.valid(id))return;
      const previousWilt=item.wilt;
      const {water_message,water_added,encouragement_page,...garden}=r;Object.assign(item,garden);waterDay=seoulDayKey();
      const fresh=scene(item);fresh.classList.remove('greenhouse-loading');picture.replaceWith(fresh);picture=fresh;perch();paint();
      if(item.mine)refreshGarden();changed();
      if(encouragement_page)talk?.apply(encouragement_page);
      actions.querySelector('button:enabled')?.focus({preventScroll:true});
      showWaterMessage(r,picture.querySelector('.growing>svg'),previousWilt,null,null,confirmed,text)
     };
     if(!item.mine&&qaIdentity().startsWith('student:'))confirmWater(picture.querySelector('.growing>svg'),text=>commit(text,true));
     else await commit()
    },'garden-post-water');
    dailyWaterButton(water,item.watered,waterDay);
    water.replaceChildren(teacherActionIcon('water-drop'));
    if(item.mine){
     actions.replaceChildren(water,count,writing?'':journalLink(item),decorate||'');
     if(shownHere===onFeed){mineHead=head;if(box.isConnected)placeScope()}
     box.ondblclick=e=>{if(e.target.closest('.garden-scene')&&!water.disabled)water.click()};return
    }
    const write=control('',()=>chat(item),'garden-post-send');
    write.append(teacherActionIcon('send'));write.setAttribute('aria-label','메시지 보내기');write.title='메시지';
    actions.replaceChildren(water,count,write,writing?'':journalLink(item));
    // Two quick taps on the picture water it, as hearts work elsewhere. The drop stays the plain way.
    box.ondblclick=e=>{if(e.target.closest('.garden-scene')&&!water.disabled)water.click()};
    // What concerns the person sits beside the name, what concerns the garden under it.
    head.append(followButton(item,control,state=>{if(box.isConnected&&identity===qaIdentity()){item.state=state;paint()}},'garden-post-neighbor'));
    const manage=studioMoreControl(control('',async()=>{
     manage.replaceWith(control('차단',async()=>{
      if(confirm(item.name+'님을 차단할까요? 서로의 정원을 볼 수 없어요.'))await block()
     }))
    }),item.name+' 관리');
    head.append(manage)
   }
   async function block(){
    const id=run;await rpc('block',{code:item.code});if(surface.valid(id))box.remove()
   }
   paint();box.append(head,frame,actions,...(item.mine?[waters?.section||'',talk?.panel||'',writing?.panel||'']:[writing?.panel||'',talk?.panel||'']),said);return box
  }
  return {build,clear,fill,audience,scopeMenu,scene,card}
 })();
 async function openGardenFeed(){
  if(!onFeed())return;
  void feed.fill();
  void window.studioStories?.mount(pageHost.querySelector('#neighborsBoard'));
  if(!member()){void loadReports();return}
  const identity=qaIdentity(),id=ownRun;
  // Only for the audience in the menu of my own card in the feed.
  try{const d=await rpc('list');if(id===ownRun&&identity===qaIdentity()&&onFeed())feed.audience(d)}catch{}
 }
 function loadPage(browse=false){
  if(!onPage())return;
  if(feedOwner===null)feed.build(pageHost.querySelector('#neighborsBoard'));
  if(feedOwner!==qaIdentity()){feedOwner=qaIdentity();feed.clear()}
  placeGardenTabs();
  reportBox?.remove();
  showGardens(!browse)
 }
 async function loadPane(){
  if(!onPane())return;
  buildPane();
  if(paneOwner!==qaIdentity()){paneOwner=qaIdentity();clearPane();selectTab(Object.keys(tabs)[0])}
  const id=++paneEpoch;if(!paneReady)setStudioNotice(pane.status,'불러오는 중…');
  try{
   const d=await rpc('list');if(!pane.valid(id))return;
   people=d.people;paneReady=true;setStudioNotice(pane.status);paintPane();
   const home=await rpc('visit',{code:d.code});if(!pane.valid(id))return;
   paintMine(d,home);paintPane();
   await findQuery(true)
  }catch(e){if(pane.valid(id))setStudioNotice(pane.status,e.message,'error')}
 }
 async function refreshCount(){
  const identity=qaIdentity();
  try{const d=await rpc('count');if(identity===qaIdentity()&&member())setCount(d.count)}catch{}
 }
 function syncPage(){
  if(!navButton)return;
  const identity=member()?qaIdentity():'',visible=browsable();
  const listed=visible&&browsing();navButton.hidden=!listed;navButton.classList.toggle('hidden',!listed);
  // Members, visitors and the teacher read the shared journals under the same name, from the same menu.
  if(paneNav){const reads=!!identity||visible&&(!student||qaIdentity()==='teacher');paneNav.hidden=!reads;paneNav.classList.toggle('hidden',!reads)}
  if(addFriend)addFriend.hidden=!identity;
  if(identity===navOwner)return;
  navOwner=identity;setCount(0);
  // Another member must never see the previous lists.
  if(paneOwner!==null&&paneOwner!==qaIdentity()){paneEpoch++;paneOwner=null;clearPane();if(onPane())void loadPane()}
  if(feedOwner!==null&&feedOwner!==qaIdentity()&&onPage())void loadPage();
  if(identity)void refreshCount()
 }
 const explore=()=>{if(browsing())view('neighborsPage');else allJournals()};
 // The menu always opens the whole list, also after one entry or one day was open.
 const allJournals=()=>window.studioSevenBeatitudes?window.studioSevenBeatitudes.openPost(''):view('sevenBeatitudes');
 const addFriend=document.getElementById('profileAddFriend');
 if(addFriend)addFriend.onclick=()=>{
  if(!member())return;
  openTab('following');
  if(onPane()&&panels)panels.following.querySelector('input[type=search]').focus()
 };
 if(navButton)navButton.onclick=explore;
 if(paneNav)paneNav.onclick=allJournals;
 // Where a notification leads.
 const openProfile=()=>openTab(browsing()?'garden':'followers');
 function openTab(key){if(dialog.open)dialog.close();view('favbreadPage');if(tabs)selectTab(key)}
 async function openChat(code,name=''){
  const identity=qaIdentity(),d=await rpc('list');if(identity!==qaIdentity())return;
  const other=d.people.find(p=>p.code===code&&p.message)||(name?{code,name}:null);
  if(other)chat(other);else openTab('messages')
 }
 // The name opens the member. A small Follow says so until this reader follows them.
 function author(row,post,name,follow=''){
  const hint=make('span','feed-follow'),mark=state=>{hint.hidden=!['none','requested'].includes(state);hint.textContent=state==='requested'?'Requested':'Follow'};
  hint.lang='en';hint.setAttribute('aria-hidden','true');mark(follow);row.append(hint);
  row.tabIndex=0;row.setAttribute('role','button');row.setAttribute('aria-label',name+' 팔로우'+(browsing()?' 및 정원':''));
  const show=()=>load(name,'author',{post},p=>{mark(p.state);body.append(person(p,{...sheet,back:show,done:show}))});
  row.onclick=show;
  row.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();row.click()}}
 }
 // Who liked a shared journal, listed in place under its hearts.
 async function likers(host,post){
  const identity=qaIdentity(),current=()=>identity===qaIdentity()&&host.isConnected;
  const {people}=await rpc('likers',{post});if(!current())return;
  const said=make('p','tiny'),surface={status:said,token:()=>0,valid:current};said.setAttribute('role','status');
  host.replaceChildren(...people.map(p=>{
   const row=make('div','diary-liker'),name=make('strong','',p.name+(p.mine?' (나)':''));
   const paint=()=>{
    row.replaceChildren(name);
    if(p.real_name)row.append(make('span','tiny diary-real-name',p.real_name));
    if(p.state)row.append(followButton(p,(label,fn,cls)=>asyncButton(label,fn,cls,surface),state=>{p.state=state;if(current())paint()}));
   };
   if(p.visit&&browsing()){
    const open=button(p.name,'link person-name',()=>visit(p.code));open.setAttribute('aria-label',p.name+'의 정원');name.replaceChildren(open)
   }
   paint();return row
  }),said);
  if(!people.length)host.prepend(make('p','tiny','표시할 회원이 없어요.'))
 }
 // Writers on the board this member doesn't follow yet, beside the board. Nothing to suggest, nothing shown.
 async function suggest(host,posts){
  const identity=qaIdentity(),current=()=>identity===qaIdentity()&&host.isConnected,writers=new Map();
  for(const post of posts)if(!post.can_delete&&!post.studio_author&&!writers.has(post.display_name))writers.set(post.display_name,post);
  const found=await Promise.allSettled([...writers.values()].slice(0,5).map(async post=>({post,p:await rpc('author',{post:post.post_key})})));
  if(!current())return;
  const said=make('p','tiny'),surface={status:said,token:()=>0,valid:current},seen=new Set();said.setAttribute('role','status');
  const rows=found.flatMap(({value})=>{
   if(!value||value.p.state!=='none'||seen.has(value.p.code))return [];
   seen.add(value.p.code);
   const {post,p}=value,row=make('div','suggest-row'),photo=make('span','diary-feed-initial');photo.dataset.initial=Array.from(p.name)[0].toUpperCase();photo.setAttribute('aria-hidden','true');
   if(/^\/api\/diary\/community\/photo\?post=[0-9a-f]{64}$/.test(post.author_photo||'')){const img=make('img');img.src=post.author_photo;img.alt='';img.onerror=()=>{photo.dataset.initial=Array.from(p.name)[0].toUpperCase();img.remove()};delete photo.dataset.initial;photo.append(img)}
   const paint=()=>row.replaceChildren(photo,make('strong','',p.name),followButton(p,(label,fn,cls)=>asyncButton(label,fn,cls,surface),state=>{p.state=state;if(current())paint()}));
   paint();return [row]
  });
  host.hidden=!rows.length;host.replaceChildren(...(rows.length?[make('h2','','팔로우할 만한 회원'),...rows,said]:[]))
 }
 function chat(p,back=null){
  const id=screen(p.name,back),list=make('div','thread'),input=make('input'),items=new Map();
  list.setAttribute('role','log');input.placeholder='메시지 보내기';input.maxLength=2000;input.setAttribute('aria-label',input.placeholder);
  let busy=false,queued=false;
  const older=asyncButton('이전 메시지',()=>update('chat',true));older.hidden=true;
  const report=button('신고','garden-comment-report',()=>reportForm(older,reason=>rpc('report_messages',{code:p.code,reason})));
  report.setAttribute('aria-label',p.name+'님의 메시지 신고');report.title='최근 받은 메시지 5개가 스튜디오에 전달돼요';
  const more=studioMoreControl(button('','',()=>{more.replaceWith(report);report.focus()}),p.name+' 대화 더보기');
  header.lastChild.before(more);
  // One date above each day's messages, also after older ones arrive.
  function days(){
   let last='';
   for(const mark of list.querySelectorAll('.direct-date-separator'))mark.remove();
   for(const row of list.querySelectorAll('.direct-message-row'))if(row.dataset.day!==last){last=row.dataset.day;row.before(make('div','direct-date-separator',last))}
  }
  async function update(action='chat',past=false){
   if(!valid(id))return;
   if(busy){if(action==='send')queued=true;return}
   busy=true;
   const text=input.value.trim(),asked=performance.now();
   if(action==='send'&&!text){busy=false;return}
   try{
    const r=await rpc(action,{code:p.code,...(past?{before:Math.min(...items.keys())}:{}),...(action==='send'?{text}:{})});
    if(!valid(id))return;
    setStudioNotice(status);
    if(past||!items.size)older.hidden=!r.more;
    const height=list.scrollHeight,near=height-list.scrollTop-list.clientHeight<60;
    if(action==='send'&&input.value.trim()===text){input.value='';composer.classList.remove('typing')}
    const fragment=document.createDocumentFragment();
    for(const m of r.items){
     if(items.has(m.id)){items.get(m.id)(m.reaction,asked);continue}
     const row=make('div','direct-message-row'+(m.mine?' own':''));row.dataset.day=seoulConversationDay(m.created);
     const bubble=make('div','bubble'+(m.mine?' mine':'')+(onlyEmoji(m.text)?' emoji':''),m.text);
     bubble.append(make('time','',seoulConversationTime(m.created)));row.append(bubble);fragment.append(row);
     items.set(m.id,messageReaction(m,row,bubble,m.mine,reaction=>rpc('react',{code:p.code,id:m.id,reaction})))
    }
    const fresh=fragment.childElementCount,place=()=>{if(fresh)days()};
    if(past){list.prepend(fragment);place();list.scrollTop+=list.scrollHeight-height}
    else{list.append(fragment);place();if(near||action==='send')list.scrollTop=list.scrollHeight}
   }catch(e){if(valid(id)){setStudioNotice(status,e.message,'error');if([401,403,404].includes(e.httpStatus)){clearInterval(timer);body.replaceChildren()}}}
   finally{busy=false;if(queued){queued=false;update('send')}}
  }
  const send=asyncButton('보내기',()=>update('send'),'primary');
  input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)send.click()};
  // The emoji go into a new message, so they wait until one is being written.
  const composer=make('div','friend-composer');composer.append(emojiRow(input),line(input,send));
  input.addEventListener('input',()=>composer.classList.toggle('typing',!!input.value));
  body.append(older,list,composer);update();
  timer=setInterval(()=>{if(!document.hidden)update()},5000)
 }
 // The member's own address and search choice, asked for once per account.
 let profile=null;
 const settingsPanel=document.getElementById('gardenSettings'),searchable=document.getElementById('gardenSearchable'),settingsStatus=document.getElementById('gardenSettingsStatus');
 async function ownProfile(){
  const who=qaIdentity();
  if(profile?.who!==who){const {code,discoverable}=await rpc('list');if(who!==qaIdentity())throw Error('로그인 정보가 바뀌었어요.');profile={who,code,discoverable}}
  return profile
 }
 const gardenLink=()=>(config.shareOrigin||location.origin)+'/?page=home#garden='+mounted.code;
 async function shareLink(){
  try{await navigator.share({title:'My Garden',url:gardenLink()})}
  catch(e){if(e.name!=='AbortError')await copyLink()}
 }
 async function copyLink(){
  const link=gardenLink();
  try{await copyStudioText(link);studioToast('링크를 복사했어요.')}
  catch{
   // Without clipboard access the address is shown, ready to copy by hand.
   await toggleSettings(true);
   const field=make('input','copy-field');field.value=link;field.readOnly=true;field.setAttribute('aria-label','복사할 링크');
   settingsStatus.replaceChildren(field);field.select()
  }
 }
 async function toggleSettings(on=settingsPanel.hidden){
  if(on)gardenDecorate.open(false);
  settingsPanel.hidden=!on;settingsStatus.replaceChildren();
  if(!on)return;
  settingsPanel.scrollIntoView({block:'nearest'});searchable.disabled=true;
  try{searchable.setAttribute('aria-checked',String(!!(await ownProfile()).discoverable));searchable.disabled=false}
  catch(e){setStudioNotice(settingsStatus,e.message,'error')}
 }
 // The community page can open without the Greenhouse card, so its settings may be absent.
 if(settingsPanel){
  document.getElementById('gardenSettingsClose').onclick=()=>{void toggleSettings(false);gardenMenu?.querySelector('summary')?.focus({preventScroll:true})};
  searchable.onclick=async()=>{
   const who=qaIdentity(),next=searchable.getAttribute('aria-checked')!=='true';
   searchable.setAttribute('aria-checked',String(next));searchable.disabled=true;setStudioNotice(settingsStatus);
   try{const r=await rpc('discoverability',{enabled:next});if(who!==qaIdentity())return;if(profile)profile.discoverable=r.discoverable;searchable.setAttribute('aria-checked',String(!!r.discoverable))}
   catch(e){if(who===qaIdentity()){searchable.setAttribute('aria-checked',String(!next));setStudioNotice(settingsStatus,e.message,'error')}}
   finally{searchable.disabled=false}
  };
 }
 // 내 정보 → 설정: a private account answers each follow itself. The server narrows what was wider, so the open controls follow.
 const accountPrivate=document.getElementById('accountPrivate'),accountStatus=document.getElementById('accountPrivateStatus');
 async function openAccount(){
  const who=qaIdentity();accountPrivate.disabled=true;setStudioNotice(accountStatus);
  try{const d=await rpc('list');if(who!==qaIdentity())return;accountPrivate.setAttribute('aria-checked',String(!!d.private));accountPrivate.disabled=false}
  catch(e){if(who===qaIdentity())setStudioNotice(accountStatus,e.message,'error')}
 }
 if(accountPrivate)accountPrivate.onclick=async()=>{
  const who=qaIdentity(),next=accountPrivate.getAttribute('aria-checked')!=='true';
  accountPrivate.setAttribute('aria-checked',String(next));accountPrivate.disabled=true;setStudioNotice(accountStatus);
  try{
   const r=await rpc('account',{private:next});if(who!==qaIdentity())return;
   accountPrivate.setAttribute('aria-checked',String(!!r.private));
   if(mounted&&strip?.dataset.owner===who)mounted.audience=r.audience;
   for(const other of document.querySelectorAll('select[data-garden-audience]'))other.value=r.audience;
   window.studioNoteBoards?.reload();studioToast(r.private?'비공개 계정으로 바꿨어요.':'공개 계정으로 바꿨어요.')
  }catch(e){if(who===qaIdentity()){accountPrivate.setAttribute('aria-checked',String(!next));setStudioNotice(accountStatus,e.message,'error')}}
  finally{accountPrivate.disabled=false}
 };
 // The week's shared goal is met: three butterflies visit everyone who took part.
 function butterflies(on){
  const host=document.getElementById('learningGarden'),shown=host.querySelector('.garden-butterflies');
  if(on===!!shown)return;
  if(!on){shown.remove();return}
  const box=make('div','garden-butterflies');box.setAttribute('role','img');box.setAttribute('aria-label','함께 목표를 채워 나비가 찾아왔어요');
  box.innerHTML=[['#b79ad6','#e0b3cf'],['#f0b26b','#f7d58b'],['#8fb8df','#c4dcf0']].map(([a,b])=>'<svg viewBox="0 0 40 36" aria-hidden="true"><g><path d="M20 18C12 0 0 2 3 13c1 6 9 8 17 5ZM20 18C28 0 40 2 37 13c-1 6-9 8-17 5Z" fill="'+a+'"/><path d="M20 18C10 18 5 25 10 31c5 4 9-3 10-13ZM20 18c10 0 15 7 10 13-5 4-9-3-10-13Z" fill="'+b+'"/></g><path d="M20 11v16" stroke="#4b3a4f" stroke-width="2" stroke-linecap="round"/></svg>').join('');
  host.append(box)
 }
 function mount(d){
  if(!strip){
   const host=document.getElementById('learningGarden');
   strip=make('div','friend-strip');host.append(strip);
   // The three dots open one short menu. Choices and settings open under the card, never over it.
   gardenMenu=make('details','garden-menu');
   const dots=studioMoreControl(make('summary','garden-settings'),'정원 메뉴'),items=make('div','garden-menu-items');
   dots.setAttribute('role','button');
   const decorate=button('배경 · 화분','garden-decorate',()=>{closeMenu();gardenDecorate.toggle()});
   decorate.setAttribute('aria-controls','gardenDecorate');decorate.setAttribute('aria-expanded',String(gardenDecorate.shown()));
   const settings=button('설정','garden-options',()=>{closeMenu();void toggleSettings()});
   settings.setAttribute('aria-label','정원 설정');settings.setAttribute('aria-controls','gardenSettings');
   gardenMenu.addEventListener('toggle',()=>{
    if(gardenMenu.open)settings.setAttribute('aria-expanded',String(!settingsPanel.hidden))
   });
   items.append(decorate,settings);gardenMenu.append(dots,items);
   const closeMenu=bindStudioDropdown(gardenMenu,items);
   host.querySelector('.garden-heading')?.append(gardenMenu);
   // Under the plant, as under a photo: the drop, comments, then messages and sharing.
   const go=button('','garden-post-comment',()=>{if(mounted?.code)void visit(mounted.code)}),number=make('span');
   go.append(teacherActionIcon('comment'),number);go.setAttribute('aria-label','받은 응원');go.title='받은 응원';
   stripTalk={toggle:go,update:n=>{number.textContent=n||'';go.setAttribute('aria-label','받은 응원'+(n?' '+n+'개':''));go.title=go.getAttribute('aria-label')}};
   stripSend=make('details','garden-menu garden-strip-send');
   const plane=make('summary'),ways=make('div','garden-menu-items');
   plane.append(teacherActionIcon('send'));plane.setAttribute('role','button');plane.setAttribute('aria-label','메시지 · 공유');plane.title='메시지 · 공유';
   const way=(label,act)=>button(label,'',()=>{closeSend();act()}),links=[way('링크 복사',()=>void copyLink())];
   if(navigator.share)links.unshift(way('공유하기',()=>void shareLink()));
   ways.append(way('메시지',()=>openTab('messages')));
   if(config.gardenBrowsing&&window.studioStories)ways.append(way('스토리에 올리기',()=>studioStories.share('garden')));
   ways.append(...links);stripSend.append(plane,ways);
   stripSend.addEventListener('toggle',()=>{if(stripSend.open)for(const b of links)b.hidden=mounted?.audience==='private'});
   const closeSend=bindStudioDropdown(stripSend,ways,{align:'start'});
   stripSaid=make('span','garden-strip-said');stripSaid.setAttribute('role','status');
   // Notes stand in the sky beside the menu, so the row stays one line on the narrowest phone.
   strip.append(stripTalk.toggle,stripSend);gardenMenu.before(stripSaid)
  }
  const water=asyncButton(d.watered?'물주기 완료':'물주기',async b=>{
   const who=qaIdentity();b.classList.add('garden-water-filling');
   try{
    const r=await rpc('water',{code:d.code});
    if(who!==qaIdentity())return;
    await refreshGarden();
    if(who!==qaIdentity())return;
    // A failed follow-up read must not re-enable today's completed watering.
    if(b.isConnected&&r.watered)paintGarden({...d,watered:true,drops:r.drops,wilt:r.wilt});
    if(!document.querySelector('dialog[open]')&&strip?.getClientRects().length){
     showWaterMessage(r,document.querySelector('#gardenArt .garden-watercolor'),d.wilt,
      document.getElementById('todayLearning')?.hidden===false?visitTodayLearning:null,
      window.studioStories?()=>studioStories.share('garden'):null)
    }
   }catch(e){if(who===qaIdentity()&&b.isConnected){b.classList.remove('garden-water-filling');stripSaid.textContent=e.message}}
  },'primary');dailyWaterButton(water,d.watered);water.classList.add('garden-water-button','garden-water-icon');
  // A picture instead of words; the name stays for assistive technology and as a tooltip.
  water.replaceChildren(teacherActionIcon('water-drop'));
  strip.dataset.owner=qaIdentity();mounted=d;butterflies(!!d.party);
  // Who can see this Greenhouse is always in view here, and changes in place.
  const seen=gardenMenu.parentElement?.querySelector('span:first-child');
  // A choice being saved, or its answer, outlives a redraw of the garden behind it.
  const busy=seen?.querySelector('select[data-garden-audience]:disabled,.garden-audience-notice:not(:empty)');
  if(seen&&d.audience&&!busy){
   const who=qaIdentity(),notice=make('span','garden-audience-notice');notice.setAttribute('role','status');
   const select=audienceSelect(d,notice,()=>who===qaIdentity()&&select.isConnected,undefined,true);
   select.lang='ko';
   select.addEventListener('change',()=>setStudioNotice(notice));
   seen.replaceChildren(select,notice)
  }
  stripSaid.textContent=d.wilt?'시들었어요':'';
  stripTalk.update(d.encouragements||0);
  // A preview of a student's page has no address of its own, so nothing to talk under or share.
  stripTalk.toggle.hidden=stripSend.hidden=!d.code;
  // Only the drop and its number change. An open comment or menu stays as it is.
  for(const old of strip.querySelectorAll('.garden-water-icon,.garden-received'))old.remove();
  strip.prepend(water,received({...d,mine:true},'garden-received',null,false))
 }
 function link(){
  const key=new URLSearchParams(location.hash.slice(1)).get('garden');
  if(/^[a-f0-9]{16}$/.test(key||''))visit(key,null)
 }
 function sync(){
  syncPage();
  if(waterPopup&&waterOwner!==qaIdentity())waterPopup.close();
  if(dialog.open&&owner!==qaIdentity())dialog.close();
  if(strip&&strip.dataset.owner!==qaIdentity()){strip.remove();stripSaid.remove();butterflies(false);strip=mounted=stripTalk=stripSend=stripSaid=null;gardenMenu.parentElement?.querySelector('span:first-child')?.replaceChildren();gardenMenu.remove();gardenMenu=null}
 }
 return {open,explore,openPage:loadPage,openPane:loadPane,openTab,openProfile,openChat,openAccount,suggest,likers,visit,waterers,author,reportForm,scene:item=>feed.scene(item),showNews:()=>queueMicrotask(()=>setCount(news)),mount,link,sync,presentWaterMessage}
})();
