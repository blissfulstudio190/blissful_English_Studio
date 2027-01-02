// Content, Learning and Booking: one switch on a visitor's homepage. Both the
// light homepage and the full application use this file. The server adds #homeSections only when
// there is content to show. A member's own menu leads to the same three places, so the switch is
// not shown to them; it still marks which part of the page they are on.
(function(){
 'use strict';
 const nav=document.getElementById('homeSections'),key='blissful.home.section';
 const memberViews={account:'content',dailyBeatitudes:'content',myLessons:'learning',studentJournalPage:'learning',student:'booking'};
 function mark(name){
  nav.dataset.section=name;
  for(const tab of nav.children){
   if(tab.dataset.homeOpen===name)tab.setAttribute('aria-current','true');
   else tab.removeAttribute('aria-current');
  }
 }
 // The real gardens are drawn once their section is on screen. The light page fetches their artwork first.
 const kind=document.getElementById('homeFeedKind');
 function gardens(){
  const drawn=window.studioHomeGardens;
  if(drawn){
   if(!nav||nav.dataset.section==='learning')drawn.show();
   if(kind&&kind.dataset.shown!==kind.value){kind.dataset.shown=kind.value;void drawn.choose(kind.value)}
   return;
  }
  const source=document.body.dataset.gardens;if(!source)return;
  delete document.body.dataset.gardens;
  const script=document.createElement('script');script.src=source;script.onload=gardens;
  document.body.append(script);
 }
 if(kind){
  // A page opened with Back starts at Toofish again, like the list below it.
  kind.value=kind.dataset.shown='toofish';
  const more=document.getElementById('homeFeedMore');
  kind.onchange=()=>{
   const href=kind.selectedOptions[0].dataset.more;
   document.getElementById('homeFeedMark').src='/static/'+kind.value+'-logo.svg';
   more.hidden=!href;if(href)more.href=href;
   gardens();
  };
  // The next ten posts open in place. Only posts older than those on this page are on the board.
  more.onclick=event=>{
   const rest=document.querySelectorAll('#homePosts>li[hidden]');
   if(kind.value!=='toofish'||!rest.length)return;
   event.preventDefault();
   for(const item of [...rest].slice(0,10))item.hidden=false;
   if(rest.length<11&&!('board' in more.dataset)){more.hidden=true;kind.options[0].dataset.more=''}
   rest[0].querySelector('a').focus({preventScroll:true});
  };
 }
 function show(name){
  if(!nav)return;
  mark(name);
  if(name!=='learning')window.studioHomePractice?.stop();
  if(name==='learning'&&nav.dataset.for==='guest')gardens();
  try{sessionStorage.setItem(key,name)}catch{}
 }
 // Called with every page change of the full application.
 function follow(id,role){
  if(!nav)return;
  const before=nav.dataset.for;
  nav.dataset.for=role;nav.dataset.view=id;
  if(role==='student'){if(memberViews[id])mark(memberViews[id]);}
  else if(before!==role)show('content');
 }
 // Where the switch stands, a visitor's header does not repeat 학습 and 예약. A member's menu always shows all its places.
 const covers=id=>!!nav&&(nav.dataset.for==='student'?id in memberViews:nav.dataset.for==='guest'&&id==='account');
 window.studioHomeSections={show,follow,covers};
 if(!nav){
  // Without the switch the page is one column, so the gardens belong to it from the start.
  if(document.body.dataset.lightHome!==undefined)window.addEventListener('load',gardens,{once:true});
  return;
 }
 // A post opened from the grid returns to the same section; a new visit starts with content.
 try{
  const saved=sessionStorage.getItem(key);
  if(nav.dataset.for==='guest'){
   if(performance.getEntriesByType('navigation')[0]?.type==='back_forward'&&nav.querySelector('[data-home-open="'+saved+'"]'))show(saved);
   else show(['#learning','#booking'].includes(location.hash)?location.hash.slice(1):'content');
   window.addEventListener('load',()=>setTimeout(gardens,800),{once:true});
  }
 }catch{}
 function open(name){
  if(nav.dataset.for!=='student')return show(name);
  if(name==='booking')document.getElementById('bookNav').click();
  else window.view(name==='learning'?'myLessons':'dailyBeatitudes');
 }
 nav.addEventListener('click',event=>{
  const tab=event.target.closest('[data-home-open]');
  if(tab)open(tab.dataset.homeOpen);
 });
 // The banner opens learning. A member goes to My Learning itself (sms-verification.js).
 document.getElementById('homeNav')?.addEventListener('click',()=>{if(nav.dataset.for==='guest')show('learning')});
 document.getElementById('footerHomeNav')?.addEventListener('click',()=>{
  if(nav.dataset.for==='guest')show('content');
  // The logo in the footer always leads to Toofish, whatever the dropdown showed.
  if(kind.value!=='toofish'){kind.value='toofish';kind.dispatchEvent(new Event('change'))}
 });
 for(const image of document.querySelectorAll('#homePosts img')){
  image.addEventListener('error',()=>image.remove());
  if(image.complete&&!image.naturalWidth)image.remove();
 }
})();
