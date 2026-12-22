// The studio supplies session identity, transport and the existing plant artwork.
window.studioFriends=(()=>{
 'use strict';
 const dialog=studioFormDialog('studioFriendsDialog','friendTitle'),header=make('div','friend-line friend-top'),body=make('section'),status=make('div');
 dialog.classList.add('friend-sheet');status.setAttribute('role','status');
 dialog.append(header,body,status);
 const line=(...nodes)=>{const row=make('div','friend-line');row.append(...nodes);return row};
 const rpc=(action,data={})=>studioJsonRequest('friends',{action,...data},undefined,{noStore:true});
 let waterPopup,waterOwner;
 // The server keeps each visitor's turn, so a reload or another device never restarts the round.
 function showWaterMessage(d,plant){
  if(d.water_message&&plant)presentWaterMessage(plant,d.phase,d.water_message);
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
 function presentWaterMessage(plant,phase,[english,korean]){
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
   scene.insertAdjacentHTML('beforeend',StudioGardenArt.wateringCan(phase))
  }
  const words=make('div','garden-water-text');
  words.append(en,ko);
  popup.append(scene,words);
  popup.onclick=()=>popup.close();
  popup.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();popup.close()}};
  showTemporaryDialog(popup);
  const fit=()=>fitWaterMessage(popup,ko);
  fit();document.fonts?.ready.then(fit);addEventListener('resize',fit);
  waterPopup=popup;waterOwner=qaIdentity();
  const timeout=setTimeout(()=>popup.close(),4500);
  popup.onclose=()=>{
   clearTimeout(timeout);removeEventListener('resize',fit);
   if(waterPopup===popup){waterPopup=null;waterOwner=''}
  }
 }
 let epoch=0,owner='',timer,strip,settingsButton;
 const valid=id=>id===epoch&&owner===qaIdentity()&&dialog.open;
 function asyncButton(label,fn,cls=''){
  const b=button(label,cls,async()=>{
   const id=epoch;b.disabled=true;setStudioNotice(status);
   try{await fn(b)}catch(e){if(valid(id))setStudioNotice(status,e.message,'error')}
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
 dialog.onclose=()=>{epoch++;clearInterval(timer);body.replaceChildren();header.replaceChildren();setStudioNotice(status)};
 async function load(title,action,args,render,back){
  const id=screen(title,back);setStudioNotice(status,'불러오는 중…');
  try{const result=await rpc(action,args);if(valid(id)){setStudioNotice(status);render(result)}}
  catch(e){if(valid(id))setStudioNotice(status,e.message,'error')}
 }
 function paintGardenName(name){const heading=document.querySelector('#learningGarden .garden-heading>span');if(heading)heading.textContent=name||'Garden'}
 const open=()=>load('친구','list',{},directory);
 const openSettings=()=>load('정원 설정','list',{},gardenPreferences);
 const visit=(key,back=open)=>load('정원','visit',{code:key},d=>garden(d,key,back),back);
 function garden(d,key,back){
  header.querySelector('strong').textContent=d.name;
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
   },'primary');water.disabled=d.watered;box.append(water)
  }else box.append(make('small','','로그인한 회원만 물을 줄 수 있어요.'));
  if(d.mine)body.append(make('small','garden-care-note','3일 쉬면 조금 시들고 7일째 더 시들어요. 물을 주면 오늘 한 단계, 공부하면 바로 회복돼요.'))
 }
 function person(p){
  const row=line(make('strong','',p.name));row.classList.add('person');
  function action(label,kind,primary=false){
   row.append(asyncButton(label,async()=>{
    if(['remove','block'].includes(kind)&&!confirm(label+' 시 다시 친구가 될 때까지 대화할 수 없어요. 계속할까요?'))return;
    const id=epoch;await rpc(kind,{code:p.code});if(valid(id))await open()
   },primary?'primary':''))
  }
  if(p.state==='none')action('친구 신청','request',true);
  if(p.state==='received'){action('수락','accept',true);action('거절','decline')}
  if(p.state==='sent')action('신청 취소','cancel');
  if(p.state==='friends')row.append(asyncButton('메시지'+(p.unread?' '+p.unread:''),()=>chat(p),'primary'));
  if(p.visit)row.append(asyncButton('정원',()=>visit(p.code)));
  if(p.state==='blocked')action('차단 해제','unblock');
  else{
   const more=studioMoreControl(asyncButton('',()=>{more.remove();if(p.state==='friends')action('친구 해제','remove');action('차단','block')}),p.name+' 관리');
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
 function gardenPreferences(d){
  const code=d.code,sharing=line();sharing.classList.add('friend-sharing');
  // Change only the link controls. An unsaved name must survive an audience change.
  function syncSharing(){
   body.querySelector('.copy-field')?.remove();
   sharing.replaceChildren(asyncButton('내 정원',()=>visit(code,openSettings)),copy('이름 복사',d.garden_name));
   if(d.audience!=='private')sharing.append(copy('링크 복사',location.origin+'/?page=home#garden='+code));
  }
  const select=make('select');select.setAttribute('aria-label','정원 공개 범위');
  for(const [value,title] of Object.entries({private:'나만 보기',friends:'친구만',members:'회원 전체',public:'전체 공개 (비회원 포함)'}))select.add(new Option(title,value));
  select.value=d.audience;
  select.onchange=async()=>{
   const id=epoch;select.disabled=true;
   try{const changed=await rpc('scope',{audience:select.value});if(valid(id)){d.audience=changed.audience;select.disabled=false;syncSharing();setStudioNotice(status,'공개 범위를 저장했어요.','success')}}
   catch(e){if(valid(id)){select.value=d.audience;select.disabled=false;setStudioNotice(status,e.message,'error')}}
  };
  const nameForm=make('form','friend-name-form friend-line'),name=make('input'),save=submitButton('저장','primary');
  name.type='text';name.value=d.garden_name;name.setAttribute('aria-label','내 정원 이름');name.placeholder='내 정원 이름';
  name.maxLength=32;name.minLength=2;name.required=true;name.autocomplete='off';save.disabled=true;
  name.oninput=()=>{save.disabled=name.value.trim()===d.garden_name};
  nameForm.append(name,save);nameForm.onsubmit=async e=>{
   e.preventDefault();if(!nameForm.reportValidity())return;
   const id=epoch;name.readOnly=true;save.disabled=true;
   try{const changed=await rpc('rename',{name:name.value});if(valid(id)){name.readOnly=false;name.value=d.garden_name=changed.garden_name;paintGardenName(d.garden_name);syncSharing();setStudioNotice(status,'정원 이름을 저장했어요.','success')}}
   catch(e){if(valid(id)){name.readOnly=false;save.disabled=false;setStudioNotice(status,e.message,'error')}}
  };
  const discover=asyncButton(d.discoverable?'검색 허용':'검색 비공개',async()=>{
   const id=epoch,r=await rpc('discoverability',{enabled:discover.getAttribute('aria-pressed')!=='true'});
   if(valid(id)){discover.setAttribute('aria-pressed',String(r.discoverable));discover.textContent=r.discoverable?'검색 허용':'검색 비공개';setStudioNotice(status,r.discoverable?'정원 이름으로 나를 찾을 수 있어요.':'정원 이름 검색을 비공개로 설정했어요.','success')}
  });
  discover.setAttribute('aria-pressed',String(!!d.discoverable));discover.setAttribute('aria-label','정원 이름 검색 허용');
  const settings=line(select,discover);settings.classList.add('garden-privacy');
  syncSharing();
  body.replaceChildren(make('strong','','내 정원 이름'),nameForm,make('strong','','정원 공개 범위'),settings,sharing);
 }
 function directory(d){
  const {form:searchForm}=searchField('',searchScreen);
  body.replaceChildren(searchForm);
  if(!d.people.length)body.append(make('small','','친구의 정원 이름으로 검색해 보세요.'));
  for(const [state,label] of Object.entries({received:'받은 신청',friends:'내 친구',sent:'보낸 신청',blocked:'차단 목록'})){
   const people=d.people.filter(p=>p.state===state);if(!people.length)continue;
   body.append(make('strong','',label+' '+people.length),...people.map(person))
  }
 }
 function searchField(query,onSearch){
  const form=make('form','friend-search friend-line'),input=make('input'),find=submitButton('찾기','primary');
  input.type='search';input.placeholder='정원 이름';input.setAttribute('aria-label',input.placeholder);
  input.value=query;input.maxLength=32;input.required=true;input.minLength=2;input.autocomplete='off';
  form.append(input,find);form.onsubmit=e=>{e.preventDefault();if(form.reportValidity())onSearch(input.value.trim())};
  return {form,input,find}
 }
 function searchScreen(query){
  const id=screen('친구 찾기',open),results=make('div','friend-results');
  const {form,input,find}=searchField(query,search);body.append(form,results);
  let request=0;
  async function search(){
   const current=++request;find.disabled=true;input.readOnly=true;results.replaceChildren();setStudioNotice(status,'찾는 중…');
   try{
    const r=await rpc('search',{query:input.value.trim()});
    if(!valid(id)||current!==request)return;
    setStudioNotice(status);
    if(!r.people.length)results.append(make('small','','검색 결과가 없어요. 정원 이름을 확인해 주세요.'));
    else results.append(...r.people.map(person));
   }catch(e){if(valid(id)&&current===request)setStudioNotice(status,e.message,'error')}
   finally{if(valid(id)&&current===request){find.disabled=false;input.readOnly=false}}
  }
  search();input.focus()
 }
 function author(row,post,name){
  row.tabIndex=0;row.setAttribute('role','button');row.setAttribute('aria-label',name+' 친구 및 정원');
  row.onclick=()=>load(name,'author',{post},p=>body.append(person(p)),open);
  row.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();row.click()}}
 }
 function chat(p){
  const id=screen(p.name,open),list=make('div','thread'),input=make('input'),items=new Map();
  list.setAttribute('role','log');input.placeholder='친구에게 메시지 입력';input.maxLength=2000;input.setAttribute('aria-label',input.placeholder);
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
  paintGardenName(d.garden_name);
  if(!strip){
   const host=document.getElementById('learningGarden');
   strip=make('div','friend-strip');host.append(strip);
   settingsButton=button('설정','garden-settings',openSettings);
   settingsButton.setAttribute('aria-label','정원 설정');
   settingsButton.setAttribute('aria-haspopup','dialog');
   settingsButton.dataset.actionIcon='tools';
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
     showWaterMessage(r,document.querySelector('#gardenArt .garden-watercolor'))
    }
   }catch(e){if(who===qaIdentity()&&b.isConnected)b.previousSibling.textContent=e.message}
  },'primary');water.disabled=!!d.watered;
  strip.dataset.owner=qaIdentity();
  strip.replaceChildren(make('span','',d.wilt?'시들었어요':'오늘 받은 물 '+(d.drops||0)+'회'),water,asyncButton('친구',open))
 }
 function link(){
  const key=new URLSearchParams(location.hash.slice(1)).get('garden');
  if(/^[a-f0-9]{16}$/.test(key||''))visit(key,null)
 }
 function sync(){
  if(waterPopup&&waterOwner!==qaIdentity())waterPopup.close();
  if(dialog.open&&owner!==qaIdentity())dialog.close();
  if(strip&&strip.dataset.owner!==qaIdentity()){strip.remove();strip=null;settingsButton.remove();settingsButton=null;paintGardenName('')}
 }
 return {open,author,mount,link,sync,presentWaterMessage}
})();
