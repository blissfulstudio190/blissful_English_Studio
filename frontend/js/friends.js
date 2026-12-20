// The studio supplies session identity, transport and the existing plant artwork.
window.studioFriends=(()=>{
 'use strict';
 const el=(tag,text='',cls='')=>{const n=document.createElement(tag);n.className=cls;n.textContent=text;return n};
 const style=el('style',`
 .friend-strip,.friend-line{display:flex;align-items:center;flex-wrap:wrap;gap:6px}
 #learningGarden .friend-strip{grid-column:1/-1;justify-content:flex-end}
 .friend-strip span,.friend-line>strong{flex:1;overflow-wrap:anywhere}
 .friend-strip span{font-size:14px;color:#40574a}
 dialog.friend-sheet{width:min(440px,calc(100vw - 20px));max-width:calc(100% - 20px);max-height:min(calc(100% - 24px),calc(100dvh - 24px));box-sizing:border-box;border:1px solid #d6e1d5;border-radius:19px;padding:16px;background:#fffefa;color:#253e35;margin:auto;overflow:auto;font:16px/1.5 system-ui,sans-serif;overflow-wrap:anywhere}
 dialog.friend-sheet::backdrop{background:#1a302e55}
 .friend-sheet :is(input,select),.friend-sheet button,#learningGarden .friend-strip button{margin:0;box-sizing:border-box;min-width:0;width:auto;max-width:100%;border:1px solid #ccdad0;border-radius:12px;padding:7px 11px;background:#fff;color:#234939;font:inherit;font-size:16px;min-height:42px;line-height:1.4;white-space:normal;box-shadow:none}
 .friend-sheet button:hover,#learningGarden .friend-strip button:hover{background:#eaf2eb}
 .friend-sheet button.primary,#learningGarden .friend-strip button.primary{background:#315f50;color:white}
 .friend-sheet button:disabled,#learningGarden .friend-strip button:disabled{opacity:.72}
 .friend-sheet input{flex:1 1 118px}
 .friend-sheet .friend-line+*,.friend-sheet section>*+*{margin-top:10px}
 .friend-sheet .friend-top strong{font:400 22px/1.4 'Gowun Dodum',sans-serif}
 .friend-sheet .friend-top button{min-width:42px}
 .friend-sheet .person{padding:10px 0;border-top:1px solid #dae2d8}
 .friend-sheet .person strong{flex-basis:52px}
 .friend-sheet section>strong{display:block;margin-top:14px}
 .friend-sheet .person button{padding-inline:9px}
 .friend-sheet .person button[aria-label]{min-width:40px}
 @media(max-width:359px){dialog.friend-sheet{padding:12px}.friend-sheet .person button{padding-inline:7px}}
 .friend-sheet small{display:block;color:#51655b;font-size:14px}
 .friend-sheet .garden-visit{text-align:center;padding:12px;background:linear-gradient(#eff5ed,#f9f5e8);border-radius:16px}
 .garden-visit>svg{width:min(180px,52vw);max-height:36dvh;display:block;margin:auto}
 .friend-sheet .thread{display:flex;flex-direction:column;gap:8px;overflow:auto;max-height:48dvh;padding:4px}
 .friend-sheet .bubble{max-width:82%;align-self:flex-start;border-radius:14px 14px 14px 3px;padding:9px 12px;background:#f0ecf6;white-space:pre-wrap}
 .friend-sheet .mine{align-self:flex-end;border-radius:14px 14px 3px 14px;background:#dfeee3}
 .friend-sheet time{display:block;font-size:13px;color:#536057}
 .friend-sheet [role=status]:empty{display:none}
 .friend-sheet [role=status]{color:#754328;margin-top:8px}
 .diary-feed-byline[role=button]{cursor:pointer}
 .diary-feed-byline[role=button]:is(:hover,:focus-visible) strong{text-decoration:underline}
 @media(max-height:450px){dialog.friend-sheet{padding:10px}.friend-sheet .thread{max-height:35dvh}}
 `);
 document.head.append(style);
 const dialog=el('dialog','','friend-sheet'),header=el('div','','friend-line friend-top'),body=el('section'),status=el('div');
 dialog.setAttribute('aria-labelledby','friendTitle');status.setAttribute('role','status');
 dialog.append(header,body,status);document.body.append(dialog);
 const line=(...nodes)=>{const row=el('div','','friend-line');row.append(...nodes);return row};
 const rpc=(action,data={})=>studioJsonRequest('friends',{action,...data});
 let epoch=0,owner='',timer,code='',strip;
 const valid=id=>id===epoch&&owner===qaIdentity()&&dialog.open;
 function button(label,fn,cls=''){
  const b=el('button',label,cls);b.type='button';
  b.onclick=async()=>{
   const id=epoch;b.disabled=true;status.textContent='';
   try{await fn(b)}catch(e){if(valid(id))status.textContent=e.message}
   finally{b.disabled=false}
  };return b
 }
 function screen(title,back){
  clearInterval(timer);epoch++;owner=qaIdentity();header.replaceChildren();body.replaceChildren();status.textContent='';
  const heading=el('strong',title);heading.id='friendTitle';
  if(back){const prev=button('←',back);prev.setAttribute('aria-label','뒤로');header.append(prev)}
  const close=button('×',()=>dialog.close());close.setAttribute('aria-label','닫기');
  header.append(heading,close);if(!dialog.open)dialog.showModal();dialog.scrollTop=0;close.focus();return epoch
 }
 dialog.onclose=()=>{epoch++;clearInterval(timer);body.replaceChildren();header.replaceChildren();status.textContent=''};
 async function load(title,action,args,render,back){
  const id=screen(title,back);status.textContent='불러오는 중…';
  try{const result=await rpc(action,args);if(valid(id)){status.textContent='';render(result)}}
  catch(e){if(valid(id))status.textContent=e.message}
 }
 const open=()=>load('친구','list',{},directory);
 const visit=(key,back=open)=>load('정원','visit',{code:key},d=>garden(d,key,back),back);
 function garden(d,key,back){
  header.querySelector('strong').textContent=d.mine?'내 정원':d.name+'의 정원';
  const box=el('div','','garden-visit');
  const g=StudioGardenArt.growth('',d.phase,d.variety_offset||(d.new_seed?19:0),null,d.seed);
  box.innerHTML=StudioGardenArt.plant(g.stage,g.n,g.cycle,d.seed,'visit',d.wilt);
  box.append(el('strong',g.phase+' · '+['생기 가득','조금 시들었어요','시들었어요'][d.wilt]),el('small','오늘 받은 물 '+d.drops+'회'));
  body.replaceChildren(box);
  if(d.can_water){
   const water=button(d.watered?'오늘 물주기 완료':'물주기',async()=>{
    const id=epoch,r=await rpc('water',{code:key});
    if(valid(id)){garden(r,key,back);if(r.mine)refreshGarden()}
   },'primary');water.disabled=d.watered;box.append(water)
  }else box.append(el('small','로그인한 회원만 물을 줄 수 있어요.'));
  if(d.mine)body.append(el('small','3일 쉬면 조금 시들고 7일째 더 시들어요. 물을 주면 오늘 한 단계, 공부하면 바로 회복돼요.'))
 }
 function person(p){
  const row=line(el('strong',p.name));row.classList.add('person');
  function action(label,kind,primary=false){
   row.append(button(label,async()=>{
    if(['remove','block'].includes(kind)&&!confirm(label+' 시 다시 친구가 될 때까지 대화할 수 없어요. 계속할까요?'))return;
    const id=epoch;await rpc(kind,{code:p.code});if(valid(id))await open()
   },primary?'primary':''))
  }
  if(p.state==='none')action('친구 신청','request',true);
  if(p.state==='received'){action('수락','accept',true);action('거절','decline')}
  if(p.state==='sent')action('신청 취소','cancel');
  if(p.state==='friends')row.append(button('메시지'+(p.unread?' '+p.unread:''),()=>chat(p),'primary'));
  if(p.visit)row.append(button('정원',()=>visit(p.code)));
  if(p.state==='blocked')action('차단 해제','unblock');
  else{
   const more=button('⋯',()=>{more.remove();if(p.state==='friends')action('친구 해제','remove');action('차단','block')});
   more.setAttribute('aria-label',p.name+' 관리');row.append(more)
  }
  return row
 }
 function copy(label,value){
  return button(label,async()=>{
   const id=epoch;
   try{await copyStudioText(value);if(valid(id))status.textContent='복사했어요.'}
   catch{
    if(!valid(id))return;
    const input=body.querySelector('input[readonly]')||el('input');
    input.value=value;input.readOnly=true;input.setAttribute('aria-label',label);
    body.prepend(input);input.select()
   }
  })
 }
 function directory(d){
  code=d.code;
  const select=el('select');select.setAttribute('aria-label','정원 공개 범위');
  for(const [value,title] of Object.entries({private:'나만 보기',friends:'친구만',members:'회원 전체',public:'전체 공개 (비회원 포함)'}))select.add(new Option(title,value));
  select.value=d.audience;
  select.onchange=async()=>{
   const id=epoch;select.disabled=true;
   try{const changed=await rpc('scope',{audience:select.value});if(valid(id)){directory(changed);status.textContent='공개 범위를 저장했어요.'}}
   catch(e){if(valid(id)){select.value=d.audience;select.disabled=false;status.textContent=e.message}}
  };
  const settings=line(el('strong','내 정원'),select);
  body.replaceChildren(settings);
  const sharing=line(button('내 정원 보기',()=>visit(code)),copy('내 코드 복사',code));
  if(d.audience!=='private')sharing.append(copy('정원 링크 복사',location.origin+'/?page=home#garden='+code));
  body.append(sharing);
  const input=el('input');input.placeholder='친구 코드';input.setAttribute('aria-label',input.placeholder);input.maxLength=32;
  const find=button('찾기',()=>load('친구 찾기','find',{code:input.value.trim().toLowerCase()},p=>body.append(person(p)),open));
  input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)find.click()};body.append(line(input,find));
  if(!d.people.length)body.append(el('small','공유 일기장에서 이름을 누르거나 친구 코드로 신청해 보세요.'));
  for(const [state,label] of Object.entries({received:'받은 신청',friends:'내 친구',sent:'보낸 신청',blocked:'차단 목록'})){
   const people=d.people.filter(p=>p.state===state);if(!people.length)continue;
   body.append(el('strong',label+' '+people.length),...people.map(person))
  }
 }
 function author(row,post,name){
  row.tabIndex=0;row.setAttribute('role','button');row.setAttribute('aria-label',name+' 친구 및 정원');
  row.onclick=()=>load(name,'author',{post},p=>body.append(person(p)),open);
  row.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();row.click()}}
 }
 function chat(p){
  const id=screen(p.name,open),list=el('div','','thread'),input=el('input'),items=new Map();
  list.setAttribute('role','log');input.placeholder='친구에게 메시지 입력';input.maxLength=2000;input.setAttribute('aria-label',input.placeholder);
  let busy=false,queued=false;
  const older=button('이전 메시지',()=>update('chat',true));older.hidden=true;
  async function update(action='chat',past=false){
   if(!valid(id))return;
   if(busy){if(action==='send')queued=true;return}
   busy=true;
   const text=input.value.trim();
   if(action==='send'&&!text){busy=false;return}
   try{
    const r=await rpc(action,{code:p.code,...(past?{before:Math.min(...items.keys())}:{}),...(action==='send'?{text}:{})});
    if(!valid(id))return;
    status.textContent='';
    if(past||!items.size)older.hidden=!r.more;
    const height=list.scrollHeight,near=height-list.scrollTop-list.clientHeight<60;
    if(action==='send'&&input.value.trim()===text)input.value='';
    const fragment=document.createDocumentFragment();
    for(const m of r.items){
     if(items.has(m.id))continue;items.set(m.id,m);
     const bubble=el('div',m.text,'bubble'+(m.mine?' mine':''));
     bubble.append(el('time',new Date(m.created*1000).toLocaleString('ko-KR',{month:'short',day:'numeric',hour:'2-digit',minute:'2-digit'})));fragment.append(bubble)
    }
    if(past){list.prepend(fragment);list.scrollTop+=list.scrollHeight-height}
    else{list.append(fragment);if(near||action==='send')list.scrollTop=list.scrollHeight}
   }catch(e){if(valid(id)){status.textContent=e.message;if([401,403,404].includes(e.httpStatus)){clearInterval(timer);body.replaceChildren()}}}
   finally{busy=false;if(queued){queued=false;update('send')}}
  }
  const send=button('보내기',()=>update('send'),'primary');
  input.onkeydown=e=>{if(e.key==='Enter'&&!e.isComposing)send.click()};
  body.append(older,list,line(input,send));update();
  timer=setInterval(()=>{if(!document.hidden)update()},5000)
 }
 function mount(d){
  if(!strip){strip=el('div','','friend-strip');document.getElementById('learningGarden').append(strip)}
  const water=button(d.watered?'물주기 완료':'물주기',async b=>{
   const who=qaIdentity();
   try{const mine=await rpc('list');if(who!==qaIdentity())return;await rpc('water',{code:mine.code});if(who===qaIdentity())await refreshGarden()}
   catch(e){if(who===qaIdentity()){b.previousSibling.textContent=e.message}}
  },'primary');water.disabled=!!d.watered;
  strip.dataset.owner=qaIdentity();
  strip.replaceChildren(el('span',d.wilt?'시들었어요':'오늘 받은 물 '+(d.drops||0)+'회'),water,button('친구',open))
 }
 function link(){
  const key=new URLSearchParams(location.hash.slice(1)).get('garden');
  if(/^[a-f0-9]{16}$/.test(key||''))visit(key,null)
 }
 function sync(){
  if(dialog.open&&owner!==qaIdentity())dialog.close();
  if(strip&&strip.dataset.owner!==qaIdentity()){strip.remove();strip=null}
 }
 return {open,author,mount,link,sync}
})();
