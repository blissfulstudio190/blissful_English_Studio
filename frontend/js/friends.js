// The studio supplies session identity, transport and the existing plant artwork.
window.studioFriends=(()=>{
 'use strict';
 const dialog=studioFormDialog('studioFriendsDialog','friendTitle'),header=make('div','friend-line friend-top'),body=make('section'),status=make('div');
 dialog.classList.add('friend-sheet','neighbor-surface');status.setAttribute('role','status');
 dialog.append(header,body,status);
 const line=(...nodes)=>{const row=make('div','friend-line');row.append(...nodes);return row};
 const rpc=(action,data={})=>studioJsonRequest('friends',{action,...data},undefined,{noStore:true});
 let waterPopup,waterOwner;
 // The server keeps each visitor's turn, so a reload or another device never restarts the round.
 function showWaterMessage(d,plant,invite){
  if(d.water_message&&plant)presentWaterMessage(plant,d.water_message,invite);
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
 // `invite` adds one quiet link to 오늘의 10분, or today's learning when nothing is due.
 function presentWaterMessage(plant,[english,korean],invite){
  const en=make('div','garden-water-en',english),ko=make('div','garden-water-ko',korean);
  en.lang='en';ko.lang='ko';en.id='gardenWaterEnglish';ko.id='gardenWaterKorean';
  const popup=make('dialog','studio-compact-dialog garden-water-popup');
  popup.dataset.ownerView=currentStudioView;
  popup.setAttribute('aria-label','물주기 완료');
  popup.setAttribute('aria-describedby',en.id+' '+ko.id);
  // Use the watered garden's freshly rendered plant, including its variety, phase and wilt.
  const scene=make('div','garden-water-scene');
  scene.append(plant.cloneNode(true));
  if(!plant.querySelector('.garden-watering-pot')){
   scene.insertAdjacentHTML('beforeend',StudioGardenArt.wateringCan())
  }
  const words=make('div','garden-water-text');
  words.append(en,ko);
  if(invite)words.append(button('물주러 가기','link garden-water-invite',e=>{e?.stopPropagation?.();popup.close();invite()}));
  popup.append(scene,words);
  popup.onclick=()=>popup.close();
  popup.onkeydown=e=>{if(e.target.closest('button'))return;if(e.key==='Enter'||e.key===' '){e.preventDefault();popup.close()}};
  showTemporaryDialog(popup);
  const fit=()=>fitWaterMessage(popup,ko);
  fit();document.fonts?.ready.then(fit);addEventListener('resize',fit);
  waterPopup=popup;waterOwner=qaIdentity();
  // A message with a link waits for the reader. Tapping anywhere still closes it.
  const timeout=invite?0:setTimeout(()=>popup.close(),4500);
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
 let epoch=0,owner='',timer,strip,settingsButton;
 const valid=id=>id===epoch&&owner===qaIdentity()&&dialog.open;
 // A surface is the dialog or the Neighbors page. It owns its notices, freshness check and return path.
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
 dialog.onclose=()=>{epoch++;clearInterval(timer);body.replaceChildren();header.replaceChildren();setStudioNotice(status);if(onPage())void loadPage()};
 async function load(title,action,args,render,back){
  const id=screen(title,back);setStudioNotice(status,'불러오는 중…');
  try{const result=await rpc(action,args);if(valid(id)){setStudioNotice(status);render(result)}}
  catch(e){if(valid(id))setStudioNotice(status,e.message,'error')}
 }
 const open=()=>{if(dialog.open)dialog.close();view('neighborsPage')};
 const openSettings=()=>load('Greenhouse 설정','list',{},gardenPreferences);
 const visit=(key,back=null)=>load('Greenhouse','visit',{code:key},d=>garden(d,key,back),back);
 function garden(d,key,back){
  if(d.name&&!d.mine)header.querySelector('strong').textContent=d.name;
  const box=make('div','garden-visit');
  const g=StudioGardenArt.growth('',d.phase,d.variety_offset||(d.new_seed?30:0),null,d.seed);
  box.innerHTML=StudioGardenArt.plant(g.stage,g.n,g.cycle,d.seed,'visit',d.wilt,undefined,true);
  box.append(make('strong','',g.phase+' · '+['생기 가득','조금 시들었어요','시들었어요'][d.wilt]),make('small','','오늘 받은 물 '+d.drops+'회'));
  body.replaceChildren(box);
  if(d.can_water){
   const water=asyncButton(d.watered?'오늘 물주기 완료':'물주기',async()=>{
    const id=epoch,r=await rpc('water',{code:key});
    if(!valid(id))return;
    garden(r,key,back);
    if(r.mine)refreshGarden();
    showWaterMessage(r,body.querySelector('.garden-visit>svg'))
   },'primary');water.disabled=d.watered;water.classList.add('garden-water-button');box.append(water)
  }else box.append(make('small','','로그인한 회원만 물을 줄 수 있어요.'));
  if(d.mine)body.append(make('small','garden-care-note','3일 쉬면 조금 시들고 7일째 더 시들어요. 물을 주면 오늘 한 단계, 공부하면 바로 회복돼요.'))
 }
 function person(p,surface=sheet){
  const row=line(make('strong','',p.name));row.classList.add('person');
  const control=(label,fn,cls='')=>asyncButton(label,fn,cls,surface);
  function action(label,kind,primary=false){
   row.append(control(label,async()=>{
    if(['remove','block'].includes(kind)&&!confirm(label+' 시 다시 이웃이 될 때까지 대화할 수 없어요. 계속할까요?'))return;
    const id=surface.token();await rpc(kind,{code:p.code});if(surface.valid(id))await surface.done()
   },primary?'primary':''))
  }
  if(p.state==='none')action('이웃 신청','request',true);
  if(p.state==='received'){action('수락','accept',true);action('거절','decline')}
  if(p.state==='sent')action('신청 취소','cancel');
  if(p.state==='friends')row.append(control('메시지'+(p.unread?' '+p.unread:''),()=>chat(p,surface.back),'primary'));
  if(p.visit)row.append(control('Greenhouse',()=>visit(p.code,surface.back)));
  if(p.state==='blocked')action('차단 해제','unblock');
  else{
   const more=studioMoreControl(control('',()=>{more.remove();if(p.state==='friends')action('이웃 해제','remove');action('차단','block')}),p.name+' 관리');
   row.append(more)
  }
  return row
 }
 function copy(label,value){
  return asyncButton(label,async()=>{
   const id=epoch;
   try{await copyStudioText(value);if(valid(id))setStudioNotice(status,'복사했어요.','success')}
   catch{
    if(!valid(id))return;
    const input=body.querySelector('.copy-field')||make('input','copy-field');
    input.value=value;input.readOnly=true;input.setAttribute('aria-label','복사할 내용');
    body.prepend(input);input.select()
   }
  })
 }
 // Who sees the garden. The garden card and the feed edit the same saved choice through this one control.
 function audienceSelect(d,notice,current,saved=()=>{},toast=false){
  const select=make('select');select.setAttribute('aria-label','내 Greenhouse 공개 범위');select.dataset.menuIcons='lock people people globe';
  for(const [value,title] of Object.entries({private:'나만 보기',friends:'이웃만',members:'회원 전체',public:'전체 공개 (비회원 포함)'}))select.add(new Option(title,value));
  select.value=d.audience;select.dataset.gardenAudience='';
  select.onchange=async()=>{
   select.disabled=true;
   try{const changed=await rpc('scope',{audience:select.value});if(current()){
    d.audience=changed.audience;saved();
    for(const other of document.querySelectorAll('select[data-garden-audience]')){other.value=d.audience;showAudience(other)}
    if(toast){setStudioNotice(notice);studioToast('공개 범위를 저장했어요.')}
    else setStudioNotice(notice,'공개 범위를 저장했어요.','success')
   }}
   catch(e){if(current()){select.value=d.audience;setStudioNotice(notice,e.message,'error')}}
   finally{select.disabled=false;showAudience(select)}
  };
  return select
 }
 // On the garden card the choice is one icon beside the name. The select lies over it, so it stays the real control.
 const audienceIcons={private:'M6 11h12v9H6zM8.5 11V8a3.5 3.5 0 0 1 7 0v3',
  friends:'M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM3 19v-1a5 5 0 0 1 5-4h2a5 5 0 0 1 5 4v1M16 5.3a3 3 0 0 1 0 5.4M18 14.4a5 5 0 0 1 3 3.6v1',
  public:'M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM3 12h18M12 3c5 5 5 13 0 18M12 3c-5 5-5 13 0 18'};
 audienceIcons.members=audienceIcons.friends;
 function showAudience(select){
  const picture=select.parentElement?.querySelector('.garden-audience-icon');if(!picture)return;
  picture.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+audienceIcons[select.value]+'"/></svg>';
  select.title='내 Greenhouse 공개 범위: '+select.selectedOptions[0].text
 }
 // The licence of the weather data asks for this credit.
 function weatherCredit(){
  const credit=make('p','garden-weather-credit');
  const link=(text,href)=>{const a=make('a','',text);a.href=href;a.rel='license noopener';return a};
  credit.append('Greenhouse 하늘 날씨: ',link('MET Norway','https://api.met.no/'),' · ',link('CC BY 4.0','https://creativecommons.org/licenses/by/4.0/'));
  return credit;
 }
 function gardenPreferences(d){
  const id=epoch,code=d.code,sharing=line();sharing.classList.add('friend-sharing');
  function syncSharing(){
   body.querySelector('.copy-field')?.remove();
   sharing.replaceChildren(asyncButton('내 Greenhouse',()=>visit(code,openSettings)));
   if(d.audience!=='private')sharing.append(copy('링크 복사',location.origin+'/?page=home#garden='+code));
  }
  const discover=asyncButton(d.discoverable?'검색 허용':'검색 비공개',async()=>{
   const id=epoch,r=await rpc('discoverability',{enabled:discover.getAttribute('aria-pressed')!=='true'});
   if(valid(id)){discover.setAttribute('aria-pressed',String(r.discoverable));discover.textContent=r.discoverable?'검색 허용':'검색 비공개';setStudioNotice(status,r.discoverable?'이름으로 나를 찾을 수 있어요.':'이름 검색을 비공개로 설정했어요.','success')}
  });
  discover.setAttribute('aria-pressed',String(!!d.discoverable));discover.setAttribute('aria-label','이름 검색 허용');
  syncSharing();
  body.replaceChildren(sharing,line(discover),weatherCredit());
 }
 // Neighbors page: everyone can browse the garden feed. For members, one list request fills
 // the other tabs and the menu count.
 const tabNames={feed:'둘러보기',neighbors:'My Neighbors',find:'이웃 찾기',requests:'이웃 신청'};
 const pageHost=document.getElementById('neighborsPage'),navButton=document.getElementById('neighborsNav');
 const member=()=>qaIdentity().startsWith('student:')&&!student?.guest_trial&&!local&&!config.review;
 const browsable=()=>!local&&!config.review;
 const onPage=()=>!!pageHost&&currentStudioView==='neighborsPage'&&browsable();
 let pageEpoch=0,pageTab='feed',pageOwner=null,people=[],pageReady=false,navOwner=null,panels,tabs,tabList,findQuery;
 const page={status:make('p','tiny'),token:()=>pageEpoch,valid:id=>id===pageEpoch&&pageOwner===qaIdentity()&&onPage(),back:null,done:()=>loadPage()};
 page.status.setAttribute('role','status');
 const rows=state=>people.filter(p=>p.state===state);
 function group(state,label){const found=rows(state);return found.length?[make('strong','',label+' '+found.length),...found.map(p=>person(p,page))]:[]}
 function setCount(count){
  for(const target of [navButton,document.querySelector('#headerCommunity>summary')]){
   if(!target)continue;
   target.querySelector('.neighbor-count')?.remove();
   if(count){const badge=make('span','neighbor-count',count>9?'9+':count);badge.setAttribute('aria-label','새 소식 '+count+'개');target.append(badge)}
  }
 }
 const countNews=list=>list.reduce((n,p)=>n+(p.state==='received'?1:0)+(p.unread||0),0);
 function selectTab(key,focus=false){
  pageTab=key;
  for(const [name,tab] of Object.entries(tabs)){
   const chosen=name===key;tab.setAttribute('aria-selected',String(chosen));tab.tabIndex=chosen?0:-1;panels[name].hidden=!chosen;
   if(chosen&&focus)tab.focus()
  }
  setStudioNotice(page.status);
  if(key==='feed')void feed.fill()
 }
 function buildPage(){
  if(tabs)return;
  const list=make('nav','neighbor-tabs'),keys=Object.keys(tabNames);
  list.setAttribute('role','tablist');list.setAttribute('aria-label','Neighbors');tabs={};panels={};
  for(const key of keys){
   const tab=button(tabNames[key],'secondary',()=>selectTab(key)),panel=make('section');
   tab.id='neighborTab-'+key;panel.id='neighborPanel-'+key;
   tab.setAttribute('role','tab');tab.setAttribute('aria-controls',panel.id);
   panel.setAttribute('role','tabpanel');panel.setAttribute('aria-labelledby',tab.id);
   tab.onkeydown=e=>{
    const step={ArrowRight:1,ArrowLeft:-1}[e.key];if(!step)return;
    e.preventDefault();selectTab(keys[(keys.indexOf(key)+step+keys.length)%keys.length],true)
   };
   tabs[key]=tab;panels[key]=panel;list.append(tab)
  }
  const board=pageHost.querySelector('#neighborsBoard');
  board.append(list,...Object.values(panels),page.status);
  tabList=list;feed.build(panels.feed);buildSearch()
 }
 function buildSearch(){
  const form=make('form','friend-search friend-line'),input=make('input'),find=submitButton('찾기','primary'),results=make('div','friend-results');
  input.type='search';input.placeholder='이름 (예: Jiyoung)';input.setAttribute('aria-label',input.placeholder);
  input.maxLength=32;input.required=true;input.minLength=2;input.autocomplete='off';
  form.append(input,find);panels.find.append(form,results);
  let request=0;
  findQuery=async(quiet=false)=>{
   const query=input.value.trim(),current=++request,id=pageEpoch;if(query.length<2){results.replaceChildren();return}
   find.disabled=true;input.readOnly=true;if(!quiet){results.replaceChildren();setStudioNotice(page.status,'찾는 중…')}
   try{
    const r=await rpc('search',{query});
    if(!page.valid(id)||current!==request)return;
    setStudioNotice(page.status);
    results.replaceChildren(...(r.people.length?r.people.map(p=>person(p,page)):[make('small','','검색 결과가 없어요. 이름을 확인해 주세요.')]))
   }catch(e){if(page.valid(id)&&current===request)setStudioNotice(page.status,e.message,'error')}
   finally{if(current===request){find.disabled=false;input.readOnly=false}}
  };
  findQuery.clear=()=>{request++;input.value='';input.readOnly=find.disabled=false;results.replaceChildren()};
  form.onsubmit=e=>{e.preventDefault();if(form.reportValidity())void findQuery()}
 }
 function paintPage(){
  const mine=group('friends','My Neighbors').slice(1),blocked=group('blocked','차단 목록').slice(1),incoming=rows('received').length;
  if(!mine.length)mine.push(make('small','','아직 이웃이 없어요.'));
  if(blocked.length){const box=make('details','neighbor-blocked');box.append(make('summary','','차단 목록 '+blocked.length),...blocked);mine.push(box)}
  panels.neighbors.replaceChildren(...mine);
  const requests=[...group('received','받은 신청'),...group('sent','보낸 신청')];
  panels.requests.replaceChildren(...(requests.length?requests:[make('small','','받거나 보낸 신청이 없어요.')]));
  tabs.requests.textContent=tabNames.requests+(incoming?' '+incoming:'');
  setCount(countNews(people))
 }
 // Never leave one member's lists or feed for the next person on this browser.
 function clearPage(){
  people=[];pageReady=false;findQuery.clear();feed.clear();
  for(const panel of [panels.neighbors,panels.requests])panel.replaceChildren()
 }
 // The garden feed: strangers' gardens in a new order each time the menu opens it.
 const feed=(()=>{
  let host,own,grid,more,notice,watcher,run=0,seed=0,after='',ended=false,busy=false,shown=new Set(),ownScope='';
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
   run++;seed=crypto.getRandomValues(new Uint32Array(1))[0];after='';ended=busy=false;shown.clear();ownScope='';
   if(!host)return;
   watcher?.disconnect();delete more.dataset.failed;more.hidden=true;own.classList.remove('garden-feed-scope');own.replaceChildren();grid.replaceChildren();setStudioNotice(notice)
  }
  function fill(){
   if(!host||!onPage())return;
   if(!member()&&!own.childElementCount&&!qaIdentity()&&!student){
    own.append(make('span','','로그인하면 물을 주고 이웃이 될 수 있어요.'),button('로그인','primary',()=>{pendingStudentView='neighborsPage';view('loginPage')}))
   }
   if(!shown.size&&!ended)return load()
  }
  // Each member decides here who sees their garden. It is the same saved setting as the icon on their own Greenhouse.
  function audience(d){
   if(!host||ownScope===d.audience&&own.childElementCount)return;
   ownScope=d.audience;const identity=qaIdentity();
   const select=audienceSelect(d,notice,()=>identity===qaIdentity()&&onPage(),()=>{ownScope=d.audience});
   own.classList.add('garden-feed-scope');own.replaceChildren(make('span','','공개 범위'),select)
  }
  async function load(){
   if(busy||ended||!onPage())return;
   const id=run,fresh=()=>id===run&&onPage();busy=true;more.disabled=true;delete more.dataset.failed;
   if(!shown.size)setStudioNotice(notice,'불러오는 중…');
   try{
    const d=await rpc('feed',{seed,after});if(!fresh())return;
    setStudioNotice(notice);after=d.after;ended=!d.more;
    for(const item of d.items)if(!shown.has(item.code)){shown.add(item.code);grid.append(card(item))}
    if(!shown.size)setStudioNotice(notice,'아직 공개된 Greenhouse가 없어요.');
    more.hidden=ended
   }catch(e){if(fresh()){setStudioNotice(notice,e.message,'error');more.dataset.failed='1';more.hidden=false}}
   finally{
    if(id===run){
     busy=false;more.disabled=false;
     // Observing again reports a button that is still on screen.
     watcher?.disconnect();if(!ended&&!more.dataset.failed)watcher?.observe(more)
    }
   }
  }
  // One greenhouse per card, as its owner decorated it.
  function scene(item){
   const box=make('div','garden-scene'),look=item.look||{},view=greenhouseBackground(look.sky);
   box.dataset.sky=view.sky;box.style.setProperty('--sky',greenhouseSkyArt(view));
   const built=greenhouseScene(look,'-wide','center/100% 100% no-repeat');
   if(built)box.style.setProperty('--scene',built);
   if(look.lamp?look.lamp!=='none':view.sky==='night'){
    const lamp=make('div','garden-scene-lamp');box.append(lamp);
    lamp.style.backgroundImage=greenhousePart('lamp',look.lamp,'green')||greenhouseArt('lamp')
   }
   const pot=(place,svg,growing)=>{
    const plant=make('div','garden-scene-pot'+(growing?' growing':''));plant.dataset.place=place;plant.innerHTML=svg;box.append(plant)
   };
   for(const p of item.pots)pot(p.place,glazedPlant(StudioGardenArt.plant(3,57,p.slot,item.seed,'feed'+p.place),p.glaze));
   const g=StudioGardenArt.growth('',item.phase,item.variety_offset||(item.new_seed?30:0),null,item.seed);
   pot(item.growing_place,StudioGardenArt.plant(g.stage,g.n,g.cycle,item.seed,'feed',item.wilt,undefined,true),true);
   box.setAttribute('role','img');
   box.setAttribute('aria-label',g.phase+(item.wilt?', 시들었어요':'')+(item.pots.length?', 다 키운 화분 '+item.pots.length+'개':''));
   return box
  }
  function card(item){
   const box=make('article','garden-post'),head=make('div','garden-post-head'),name=item.name?make('strong','',item.name):'',
    actions=make('div','garden-post-actions'),said=make('p','tiny');
   let picture=scene(item);
   said.setAttribute('role','status');box.setAttribute('aria-label',item.name?item.name+'의 Greenhouse':'Greenhouse');
   const identity=qaIdentity(),surface={status:said,token:()=>run,valid:id=>id===run&&identity===qaIdentity()&&onPage()&&box.isConnected};
   const control=(label,fn,cls='')=>asyncButton(label,fn,cls,surface);
   function paint(){
    const count=item.drops?make('span','garden-post-count','오늘 받은 물 '+item.drops):'';
    actions.replaceChildren(count);
    head.replaceChildren(name);
    if(!item.can_water)return;
    // Watering is the one main action, like a heart. It sits first and fills in once done.
    const water=control('물주기',async()=>{
     const id=run,r=await rpc('water',{code:item.code});if(!surface.valid(id))return;
     const {water_message,water_added,...garden}=r;Object.assign(item,garden);
     const fresh=scene(item);picture.replaceWith(fresh);picture=fresh;paint();
     actions.querySelector('button:enabled')?.focus({preventScroll:true});
     showWaterMessage(r,picture.querySelector('.growing>svg'))
    },'garden-post-water');
    water.setAttribute('aria-label',item.watered?'물주기 완료':'물주기');water.title=water.getAttribute('aria-label');
    water.replaceChildren(teacherActionIcon('water-drop'));water.disabled=item.watered;
    actions.replaceChildren(water,count);
    const step={none:['이웃 신청','request','sent'],sent:['신청 취소','cancel','none'],received:['수락','accept','friends']}[item.state];
    actions.append(step?control(step[0],()=>change(step[1],step[2]),'garden-post-neighbor'):make('small','','이웃'));
    const manage=studioMoreControl(control('',async()=>{
     manage.replaceWith(control('차단',async()=>{
      if(confirm(item.name+'님을 차단할까요? 서로의 Greenhouse를 볼 수 없어요.'))await change('block','blocked')
     }))
    }),item.name+' 관리');
    head.append(manage)
   }
   async function change(kind,state){
    const id=run;await rpc(kind,{code:item.code});if(!surface.valid(id))return;
    if(state==='blocked')box.remove();else{item.state=state;paint()}
    void loadPage()
   }
   paint();box.append(head,picture,actions,said);return box
  }
  return {build,clear,fill,audience}
 })();
 async function loadPage(){
  if(!onPage())return;
  buildPage();
  if(pageOwner!==qaIdentity()){pageOwner=qaIdentity();clearPage();selectTab('feed')}
  // Visitors have only the feed, so they see no tabs.
  const signed=member();tabList.hidden=!signed;
  if(pageTab==='feed')void feed.fill();
  if(!signed)return;
  const id=++pageEpoch;if(!pageReady)setStudioNotice(page.status,'불러오는 중…');
  try{
   const d=await rpc('list');if(!page.valid(id))return;
   people=d.people;pageReady=true;setStudioNotice(page.status);paintPage();feed.audience(d);
   await findQuery(true)
  }catch(e){if(page.valid(id))setStudioNotice(page.status,e.message,'error')}
 }
 async function refreshCount(){
  const identity=qaIdentity();
  try{const d=await rpc('count');if(identity===qaIdentity()&&member())setCount(d.count)}catch{}
 }
 function syncPage(){
  if(!navButton)return;
  const identity=member()?qaIdentity():'',visible=browsable();
  navButton.hidden=!visible;navButton.classList.toggle('hidden',!visible);
  if(identity===navOwner)return;
  navOwner=identity;setCount(0);
  // Another member must never see the previous lists.
  if(tabs&&pageOwner!==null&&pageOwner!==qaIdentity()){pageEpoch++;pageOwner=null;clearPage();if(onPage())void loadPage()}
  if(identity)void refreshCount()
 }
 const explore=()=>{if(tabs){feed.clear();selectTab('feed')}view('neighborsPage')};
 if(navButton)navButton.onclick=explore;
 document.getElementById('headerCommunity')?.addEventListener('toggle',e=>{if(e.target.open&&member())void refreshCount()});
 function author(row,post,name){
  row.tabIndex=0;row.setAttribute('role','button');row.setAttribute('aria-label',name+' 이웃 및 Greenhouse');
  const show=()=>load(name,'author',{post},p=>body.append(person(p,{...sheet,back:show,done:show})));
  row.onclick=show;
  row.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();row.click()}}
 }
 function chat(p,back=null){
  const id=screen(p.name,back),list=make('div','thread'),input=make('input'),items=new Map();
  list.setAttribute('role','log');input.placeholder='이웃에게 메시지 입력';input.maxLength=2000;input.setAttribute('aria-label',input.placeholder);
  let busy=false,queued=false;
  const older=asyncButton('이전 메시지',()=>update('chat',true));older.hidden=true;
  async function update(action='chat',past=false){
   if(!valid(id))return;
   if(busy){if(action==='send')queued=true;return}
   busy=true;
   const text=input.value.trim();
   if(action==='send'&&!text){busy=false;return}
   try{
    const r=await rpc(action,{code:p.code,...(past?{before:Math.min(...items.keys())}:{}),...(action==='send'?{text}:{})});
    if(!valid(id))return;
    setStudioNotice(status);
    if(past||!items.size)older.hidden=!r.more;
    const height=list.scrollHeight,near=height-list.scrollTop-list.clientHeight<60;
    if(action==='send'&&input.value.trim()===text)input.value='';
    const fragment=document.createDocumentFragment();
    for(const m of r.items){
     if(items.has(m.id))continue;items.set(m.id,m);
     const bubble=make('div','bubble'+(m.mine?' mine':''),m.text);
     bubble.append(make('time','',seoulConversationTime(m.created,true)));fragment.append(bubble)
    }
    if(past){list.prepend(fragment);list.scrollTop+=list.scrollHeight-height}
    else{list.append(fragment);if(near||action==='send')list.scrollTop=list.scrollHeight}
   }catch(e){if(valid(id)){setStudioNotice(status,e.message,'error');if([401,403,404].includes(e.httpStatus)){clearInterval(timer);body.replaceChildren()}}}
   finally{busy=false;if(queued){queued=false;update('send')}}
  }
  const send=asyncButton('보내기',()=>update('send'),'primary');
  input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)send.click()};
  body.append(older,list,line(input,send));update();
  timer=setInterval(()=>{if(!document.hidden)update()},5000)
 }
 function mount(d){
  if(!strip){
   const host=document.getElementById('learningGarden');
   strip=make('div','friend-strip');host.append(strip);
   settingsButton=studioMoreControl(button('','garden-settings',openSettings),'Greenhouse 설정');
   settingsButton.setAttribute('aria-haspopup','dialog');
   host.querySelector('.garden-heading')?.append(settingsButton);
  }
  const water=asyncButton(d.watered?'물주기 완료':'물주기',async b=>{
   const who=qaIdentity();
   try{
    const mine=await rpc('list');
    if(who!==qaIdentity())return;
    const r=await rpc('water',{code:mine.code});
    if(who!==qaIdentity())return;
    await refreshGarden();
    if(who!==qaIdentity())return;
    // A failed follow-up read must not re-enable today's completed watering.
    if(b.isConnected&&r.watered)paintGarden({...d,watered:true,drops:r.drops,wilt:r.wilt});
    if(!document.querySelector('dialog[open]')&&strip?.getClientRects().length){
     showWaterMessage(r,document.querySelector('#gardenArt .garden-watercolor'),
      window.StudioTenMinutes?.available()?window.StudioTenMinutes.start:
       document.getElementById('todayLearning')?.hidden===false?visitTodayLearning:null)
    }
   }catch(e){if(who===qaIdentity()&&b.isConnected)strip.firstChild.textContent=e.message}
  },'primary');water.disabled=!!d.watered;water.classList.add('garden-water-button','garden-water-icon');
  // A picture instead of words; the name stays for assistive technology and as a tooltip.
  water.setAttribute('aria-label',water.textContent);water.title=water.textContent;
  water.replaceChildren(teacherActionIcon('water-drop'),...(d.watered?[teacherActionIcon('check')]:[]));
  const heading=settingsButton.parentElement,identity=qaIdentity(),said=make('span');said.setAttribute('role','status');
  heading.querySelector('.garden-audience')?.remove();
  if(d.audience){
   const scope=audienceSelect(d,said,()=>identity===qaIdentity()&&said.isConnected,undefined,true);
   const holder=make('div','garden-audience');
   holder.append(make('span','garden-audience-icon'),scope);heading.querySelector('span').after(holder);showAudience(scope)
  }
  strip.dataset.owner=qaIdentity();
  said.textContent=d.wilt?'시들었어요':'';
  const decorate=button('꾸미기','garden-explore garden-decorate',()=>gardenDecorate.toggle());
  decorate.setAttribute('aria-controls','gardenDecorate');decorate.setAttribute('aria-expanded',String(gardenDecorate.shown()));
  const around=button('둘러보기','garden-explore',explore);around.setAttribute('aria-label','다른 Greenhouse 둘러보기');
  strip.replaceChildren(said,decorate,around);
  // The drop stands just left of the garden's menu.
  settingsButton.parentElement?.querySelector('.garden-water-icon')?.remove();settingsButton.before(water)
 }
 function link(){
  const key=new URLSearchParams(location.hash.slice(1)).get('garden');
  if(/^[a-f0-9]{16}$/.test(key||''))visit(key,null)
 }
 function sync(){
  syncPage();
  if(waterPopup&&waterOwner!==qaIdentity())waterPopup.close();
  if(dialog.open&&owner!==qaIdentity())dialog.close();
  if(strip&&strip.dataset.owner!==qaIdentity()){strip.remove();strip=null;settingsButton.parentElement.querySelector('.garden-audience')?.remove();settingsButton.remove();settingsButton=null}
 }
 return {open,openPage:loadPage,author,mount,link,sync,presentWaterMessage}
})();
