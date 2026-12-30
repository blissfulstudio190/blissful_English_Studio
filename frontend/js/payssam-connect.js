// Sign in to 결제선생 again from the website, a phone included. The name and password go once
// to Payssam's own page on the server; nothing typed here is kept in the browser or on the server.
window.StudioPayssamConnect=(()=>{
 const card=$('#payssamConnectCard'),state=$('#payssamConnectState'),begin=$('#payssamConnectStart');
 const login=$('#payssamConnectLogin'),live=$('#payssamConnectLive'),picture=$('#payssamConnectPicture'),typing=$('#payssamConnectType');
 const status=$('#payssamConnectStatus');
 let token='',busy=false,timer=null,run=0,placed=false,needed=true;
 const allowed=()=>qaIdentity()==='teacher'&&!local;
 const tell=(text,kind='info')=>setStudioNotice(status,text,kind);
 const showing=()=>card.open&&currentStudioView==='teacherProfile'&&!$('#teacherSettings-integrations').hidden;
 function mark(need){needed=need;state.textContent=need?'다시 연결 필요':'연결됨';begin.textContent=need?'다시 연결':'연결됨';begin.disabled=!need||busy}
 function reset(){
  run++;clearTimeout(timer);token='';busy=false;placed=false;
  login.hidden=live.hidden=true;login.reset();typing.reset();picture.removeAttribute('src');
  begin.hidden=false;begin.disabled=!needed;
 }
 function stop(){if(token)api('admin/payssam-connect',{action:'stop'}).catch(()=>{});reset();tell('')}
 function fold(){if(card.contains(document.activeElement))card.querySelector('summary').focus();card.open=false}
 function paint(d){
  const step=d.step;
  if(step==='connected'){reset();fold();mark(false);tell('다시 연결했어요. 카드 청구서를 자동으로 보내요.','success');void refreshSiteNotices();return}
  if(step==='failed'){reset();tell(d.notice,'error');return}
  begin.hidden=true;login.hidden=step!=='login';live.hidden=step!=='screen';
  if(d.notice)tell(d.notice,'error');
  if(step==='login'){if(!d.notice)tell('');return}
  picture.src='data:image/jpeg;base64,'+d.image;
  // The provider's page is made for a computer, with its form on the right.
  if(!placed){placed=true;const frame=picture.parentElement;requestAnimationFrame(()=>{frame.scrollLeft=frame.scrollWidth})}
  later();
 }
 // Approval in KakaoTalk moves the page on by itself, so keep looking while this screen is open.
 function later(){clearTimeout(timer);const mine=run;timer=setTimeout(()=>{if(mine!==run)return;if(busy||document.hidden)later();else if(!showing())stop();else void send({action:'look'},'')},2500)}
 async function send(data,waiting){
  if(busy||!allowed())return;
  const mine=run;busy=true;clearTimeout(timer);if(waiting)tell(waiting);
  for(const b of [begin,...login.querySelectorAll('button'),...live.querySelectorAll('button')])b.disabled=!!waiting;
  try{
   const d=await api('admin/payssam-connect',{...data,token});
   if(mine!==run)return;
   if(d.token)token=d.token;
   if(waiting)tell('');
   busy=false;paint(d);
  }catch(e){
   if(mine!==run)return;
   // An ended browser cannot be continued. A mistake in a field can.
   if(e.httpStatus===400){busy=false;tell(e.message,'error');if(!live.hidden)later()}
   else{reset();tell(e.message,'error')}
  }finally{
   if(mine===run)busy=false;
   begin.disabled=!needed;
   for(const b of [...login.querySelectorAll('button'),...live.querySelectorAll('button')])b.disabled=false;
  }
 }
 // Entering the tab opens the card while a sign-in is needed and folds it otherwise.
 async function refresh(entering){
  if(!allowed())return;
  const mine=run;
  try{
   const d=await api('admin/payssam-connect');if(mine!==run)return;
   card.hidden=!d.available;mark(d.needed);
   if(entering&&!token&&!busy){if(d.needed)card.open=true;else fold()}
  }catch{if(mine===run)state.textContent='확인 불가'}
 }
 begin.onclick=()=>void send({action:'start'},'결제선생을 여는 중…');
 login.onsubmit=e=>{
  e.preventDefault();const f=login.elements,data={action:'login',name:f.name.value,password:f.password.value};
  f.password.value='';void send(data,'로그인하는 중…');
 };
 picture.onclick=e=>{const r=picture.getBoundingClientRect();void send({action:'tap',x:(e.clientX-r.left)/r.width,y:(e.clientY-r.top)/r.height},'누르는 중…')};
 typing.onsubmit=e=>{e.preventDefault();const text=typing.elements.text.value;if(!text)return;typing.reset();void send({action:'type',text},'입력하는 중…')};
 live.querySelectorAll('[data-payssam-key]').forEach(b=>b.onclick=()=>void send({action:'key',key:b.dataset.payssamKey},'입력하는 중…'));
 live.querySelectorAll('[data-payssam-scroll]').forEach(b=>b.onclick=()=>void send({action:'scroll',down:b.dataset.payssamScroll==='down'},'움직이는 중…'));
 $('#payssamConnectStop').onclick=stop;$('#payssamConnectCancel').onclick=stop;
 card.addEventListener('toggle',()=>{if(card.open)void refresh();else if(token||busy)stop()});
 $('#teacherLogout').addEventListener('click',stop);
 function open(){view('teacherProfile',false,{settingsTab:'integrations'});card.hidden=false;card.open=true;mark(true);card.scrollIntoView({block:'start'});if(!token)void send({action:'start'},'결제선생을 여는 중…')}
 return Object.freeze({open,refresh:()=>refresh(true)});
})();
