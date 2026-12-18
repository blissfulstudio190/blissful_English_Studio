// One role-aware header; the mobile disclosure reuses the existing destinations.
(()=>{
 const nav=document.getElementById('studioHeaderNav'),toggle=document.getElementById('studioHeaderMenuToggle');
 if(!nav||!toggle)return;
 const links=[...nav.querySelectorAll('button.link')],path=toggle.querySelector('svg path');
 const primary={
  student:['studentNav','bookNav','profileNav'],
  teacher:['adminCalendarNav','extraNav','teacherReaderNav'],
  guest:['aboutNav','passNav','headerStudentSignIn'],
 };
 const community={dailyBeatitudes:'dailyNav',sevenBeatitudes:'sevenBeatitudesNav',reviews:'reviewNav'};
 const purchases={passes:'passNav',cart:'passNav',checkout:'passNav',orderReceived:'passNav'};
 const views={
  student:{...community,...purchases,about:'aboutNav',student:'bookNav',myLessons:'studentNav',studentMaterialsPage:'studentNav',studentJournalPage:'studentNav',teacherReaderPage:'studentNav',profile:'profileNav'},
  teacher:{...community,teacher:'adminCalendarNav',extras:'extraNav',adminAllNotesPage:'extraNav',adminMaterialsPage:'extraNav',accountingPage:'accountingNav',teacherMessagesPage:'teacherMessagesNav',teacherReaderPage:'teacherReaderNav',studentJournalPage:'teacherJournalNav',teacherProfile:'teacherProfileNav'},
  guest:{...community,...purchases,about:'aboutNav',guestTrialPage:'guestTrialNav',loginPage:'headerStudentSignIn',signupPage:'headerStudentSignIn'},
 };
 let role='',current=null;
 function paintToggle(){
  const expanded=toggle.getAttribute('aria-expanded')==='true';
  const secondary=current&&!current.hasAttribute('data-compact-primary');
  const currentLabel=secondary?current.querySelector('.header-menu-label')?.textContent.trim():'';
  toggle.toggleAttribute('data-current-section',Boolean(secondary));
  const text=expanded?'메뉴 닫기':currentLabel?'메뉴 · '+currentLabel:'메뉴';
  if(toggle.getAttribute('aria-label')!==text)toggle.setAttribute('aria-label',text);
  if(toggle.title!==text)toggle.title=text;
  const shape=expanded?'M6 6l12 12M18 6L6 18':'M4 6h16M4 12h16M4 18h16';
  if(path.getAttribute('d')!==shape)path.setAttribute('d',shape);
 }
 function setExpanded(expanded){
  toggle.setAttribute('aria-expanded',String(expanded));
  if(!expanded)nav.querySelector('#headerCommunity')?.removeAttribute('open');
  paintToggle();
 }
 function sync(view){
  const nextRole=document.body.dataset.studioSessionRole||'guest';
  const destinations=primary[nextRole]||primary.guest,activeId=views[nextRole]?.[view];
  current=null;
  for(const link of links){
   link.toggleAttribute('data-compact-primary',destinations.includes(link.id));
   const active=link.id===activeId&&!link.hidden&&!link.classList.contains('hidden');
   if(active){if(link.getAttribute('aria-current')!=='page')link.setAttribute('aria-current','page');current=link}
   else link.removeAttribute('aria-current');
  }
  if(role!==nextRole){role=nextRole;setExpanded(false)}
  else paintToggle();
 }
 window.StudioCompactNavigation=Object.freeze({sync});
 sync(typeof currentStudioView==='string'?currentStudioView:'account');
 toggle.hidden=false;
 toggle.addEventListener('click',()=>setExpanded(toggle.getAttribute('aria-expanded')!=='true'));
 nav.addEventListener('keydown',event=>{
  if(event.key==='Escape'&&toggle.getAttribute('aria-expanded')==='true'){
   event.preventDefault();setExpanded(false);toggle.focus({preventScroll:true});
  }
 });
 nav.addEventListener('click',event=>{
  const destination=event.target.closest('button.link');
  if(!destination||toggle.getAttribute('aria-expanded')!=='true'||!toggle.getClientRects().length)return;
  setExpanded(false);
  if(document.activeElement===destination&&!destination.getClientRects().length)toggle.focus({preventScroll:true});
 });
 // Returning to a narrow viewport must not resurrect a stale expanded menu.
 window.addEventListener('resize',()=>{
  if(toggle.getAttribute('aria-expanded')==='true'&&!toggle.getClientRects().length)setExpanded(false);
 });
})();
