// A member's five main places at the foot of a phone, as in a photo-sharing app. Everything
// else stays in ☰ at the top (compact-navigation.js), with the header's own buttons.
window.StudioBottomMenu=(()=>{
 const phone=matchMedia('(max-width:600px)');
 // Toofish and Treedays carry their own brand marks. The others use line icons.
 const logo={toofish:'/static/toofish-logo.svg',garden:'/static/treedays-logo.svg'};
 const icon={
  journal:'<rect x="3" y="3" width="18" height="18" rx="5"/><path d="M12 8v8M8 12h8"/>',
  learning:'<path d="M12 6c-2-1.500-5-2-8-1.500v14c3-.500 6 0 8 1.500 2-1.500 5-2 8-1.500v-14c-3-.500-6 0-8 1.500zM12 6v14"/>',
  profile:'<circle cx="12" cy="8" r="4"/><path d="M4 21c1-5 4-7 8-7s7 2 8 7"/>'
 };
 function showGarden(){
  view('myLessons',false,{learningTab:'journey'});
  requestAnimationFrame(()=>$('#learningGarden').scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'}));
 }
 const places=[
  ['toofish','Toofish','컨텐츠',()=>view('dailyBeatitudes')],
  ['garden','Treedays','정원',showGarden],
  ['journal','Journal','일기쓰기',()=>view('studentJournalPage',false,{journalPane:'new'})],
  ['learning','My Learning','나의 학습',()=>view('myLessons',false,{learningTab:'journey'})],
  ['profile','Profile','내 정보',()=>view('profile')]
 ];
 const owner={dailyBeatitudes:'toofish',studentJournalPage:'journal',myLessons:'learning',studentMaterialsPage:'learning',teacherReaderPage:'learning',profile:'profile'};
 let bar=null,garden=false;
 const active=()=>phone.matches&&document.body.classList.contains('mobile-member');
 function paint(page){
  const here=garden&&page==='myLessons'?'garden':owner[page];
  for(const item of bar.children)item.dataset.place===here?item.setAttribute('aria-current','page'):item.removeAttribute('aria-current');
 }
 function build(){
  bar=make('nav');bar.id='studioBottomMenu';bar.setAttribute('aria-label','주요 메뉴');
  for(const [key,name,note,go] of places){
   const item=button('','link',()=>{garden=key==='garden';go();paint(currentStudioView)});
   item.dataset.place=key;
   if(logo[key]){const mark=make('img');mark.src=logo[key];mark.alt='';item.append(mark)}
   else item.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'+icon[key]+'</svg>';
   item.append(make('span','bottom-menu-name',name),make('span','bottom-menu-note',note));
   bar.append(item);
  }
  document.body.append(bar);
 }
 function sync(page){
  const on=active();
  document.body.classList.toggle('studio-bottom-menu',on);
  if(on&&!bar)build();
  if(bar){bar.hidden=!on;if(on){if(page!=='myLessons')garden=false;paint(page)}}
 }
 phone.addEventListener('change',()=>window.StudioCompactNavigation?.sync(currentStudioView));
 return Object.freeze({active,sync});
})();
