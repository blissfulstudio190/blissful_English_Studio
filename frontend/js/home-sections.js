// Content, Learning and Booking on the guest homepage. Both the light homepage and the full
// application use this file. The server adds #homeSections only when there is content to show.
(function(){
 'use strict';
 const nav=document.getElementById('homeSections'),key='blissful.home.section';
 function show(name){
  if(!nav)return;
  nav.dataset.section=name;
  for(const tab of nav.children){
   if(tab.dataset.homeOpen===name)tab.setAttribute('aria-current','true');
   else tab.removeAttribute('aria-current');
  }
  try{sessionStorage.setItem(key,name)}catch{}
 }
 window.studioHomeSection=show;
 if(!nav)return;
 // A post opened from the grid returns to the same section; a new visit starts with content.
 try{
  const saved=sessionStorage.getItem(key);
  if(performance.getEntriesByType('navigation')[0]?.type==='back_forward'&&nav.querySelector('[data-home-open="'+saved+'"]'))show(saved);
  else show('content');
 }catch{}
 document.getElementById('account').addEventListener('click',event=>{
  const opener=event.target.closest('[data-home-open]');
  if(!opener)return;
  show(opener.dataset.homeOpen);
  if(nav.contains(opener))return;
  // The next step sits at the end of a section, so continue from the top of the next one.
  nav.scrollIntoView({block:'start'});
  nav.querySelector('[aria-current]').focus({preventScroll:true});
 });
 for(const id of ['homeNav','footerHomeNav'])document.getElementById(id)?.addEventListener('click',()=>show('content'));
 for(const image of document.querySelectorAll('#homeFeed img')){
  image.addEventListener('error',()=>image.remove());
  if(image.complete&&!image.naturalWidth&&image.loading!=='lazy')image.remove();
 }
})();
