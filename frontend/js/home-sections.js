// Content, Learning and Booking: one switch in the same place for visitors and members. Both the
// light homepage and the full application use this file. The server adds #homeSections only when
// there is content to show. A visitor switches parts of the homepage; for a member the same
// buttons open the content home, My Learning and lesson booking.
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
 function show(name){
  if(!nav)return;
  mark(name);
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
 window.studioHomeSections={show,follow};
 if(!nav)return;
 // A post opened from the grid returns to the same section; a new visit starts with content.
 try{
  const saved=sessionStorage.getItem(key);
  if(nav.dataset.for==='guest'){
   if(performance.getEntriesByType('navigation')[0]?.type==='back_forward'&&nav.querySelector('[data-home-open="'+saved+'"]'))mark(saved);
   else show('content');
  }
 }catch{}
 function open(name){
  if(nav.dataset.for!=='student')return show(name);
  if(name==='booking')document.getElementById('bookNav').click();
  else window.view(name==='learning'?'myLessons':'account');
 }
 nav.parentElement.addEventListener('click',event=>{
  const opener=event.target.closest('[data-home-open]');
  if(!opener)return;
  open(opener.dataset.homeOpen);
  if(nav.contains(opener))return;
  // The next step sits at the end of a section, so continue from the top of the next one.
  nav.scrollIntoView({block:'start'});
  nav.querySelector('[aria-current]').focus({preventScroll:true});
 });
 for(const id of ['homeNav','footerHomeNav'])document.getElementById(id)?.addEventListener('click',()=>{if(nav.dataset.for==='guest')show('content')});
 for(const image of document.querySelectorAll('#homeFeed img')){
  image.addEventListener('error',()=>image.remove());
  if(image.complete&&!image.naturalWidth)image.remove();
 }
})();
