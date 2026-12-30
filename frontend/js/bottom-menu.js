// A member's five main places at the foot of a phone, as in a photo-sharing app. Everything
// else stays in ☰ at the top (compact-navigation.js), with the header's own buttons.
window.StudioBottomMenu=(()=>{
 const phone=matchMedia('(max-width:600px)');
 // Journals lead in Favbread. The gardens are one of the ways into them, inside its own menu.
 // The three services carry their own brand marks. Booking and the member's own page use line icons.
 const logo={toofish:'/static/toofish-logo.svg',treedays:'/static/treedays-logo.svg',favbread:'/static/favbread-logo.svg'};
 const icon={
  booking:'<rect x="3" y="5" width="18" height="16" rx="3"/><path d="M3 10h18M8 3v4M16 3v4M8.500 15.500l2.300 2.300 4.700-4.700"/>',
  profile:'<circle cx="12" cy="8" r="4"/><path d="M4 21c1-5 4-7 8-7s7 2 8 7"/>'
 };
 const places=[
  ['toofish','Toofish','컨텐츠',()=>view(document.getElementById('homeFeed')?'account':'dailyBeatitudes')],
  ['treedays','Treedays','나의 학습',()=>view('myLessons',false,{learningTab:'journey'})],
  ['favbread','Favbread','일기·소셜',()=>window.studioSevenBeatitudes?window.studioSevenBeatitudes.openPost(''):view('sevenBeatitudes')],
  ['booking','Booking','수업 예약',()=>view('student')],
  ['profile','Profile','내 정보',()=>view('profile')]
 ];
 // The content home opens on Toofish, so both belong to the first place.
 const owner={account:'toofish',dailyBeatitudes:'toofish',myLessons:'treedays',studentMaterialsPage:'treedays',teacherReaderPage:'treedays',studentJournalPage:'favbread',sevenBeatitudes:'favbread',favbreadPage:'favbread',neighborsPage:'treedays',student:'booking',profile:'profile'};
 let bar=null,brand=null;
 const active=()=>phone.matches&&document.body.classList.contains('mobile-member')&&!document.body.classList.contains('mock-exam-page');
 function paint(page){
  for(const item of bar.children)item.dataset.place===owner[page]?item.setAttribute('aria-current','page'):item.removeAttribute('aria-current');
 }
 function build(){
  bar=make('nav');bar.id='studioBottomMenu';bar.setAttribute('aria-label','주요 메뉴');
  for(const [key,name,note,go] of places){
   const item=button('','link',()=>go());
   item.dataset.place=key;
   if(logo[key]){const mark=make('img');mark.src=logo[key];mark.alt='';item.append(mark)}
   else item.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'+icon[key]+'</svg>';
   item.append(make('span','bottom-menu-name',name),make('span','bottom-menu-note',note));
   // Requests to answer and unread messages show on Favbread, as they do on 커뮤니티 on wider screens.
   if(key==='favbread')item.dataset.favbreadNews='';
   bar.append(item);
  }
  document.body.append(bar);
  window.studioFriends?.showNews();
 }
 // The open tab's mark and name stand right of the studio's logo, so its page needs no title band.
 // Toofish keeps its search there too (owner request, December 30, 2026).
 function name(key,page){
  const search=document.getElementById('dailySearchToggle'),band=document.querySelector('#dailyBeatitudes .community-page-heading');
  if(key&&!brand){
   brand=make('div');brand.id='serviceHeaderBrand';
   const mark=make('img');mark.alt='';
   const label=make('span');label.lang='en';label.setAttribute('aria-hidden','true');
   brand.append(mark,label);document.querySelector('body>header').append(brand);
  }
  document.body.classList.toggle('service-in-header',!!key);
  if(brand)brand.hidden=!key;
  if(key&&brand.dataset.service!==key){
   brand.dataset.service=key;brand.firstChild.src=logo[key];brand.children[1].textContent=places.find(place=>place[0]===key)[1];
  }
  const place=key&&page==='dailyBeatitudes'?brand:band;if(search&&place&&search.parentElement!==place)place.append(search);
 }
 function sync(page){
  const on=active();
  name(on&&logo[owner[page]]?owner[page]:'',page);
  document.body.classList.toggle('studio-bottom-menu',on);
  if(on&&!bar)build();
  if(bar){bar.hidden=!on;if(on)paint(page)}
 }
 // ☰ leaves out what the bottom menu already has. Passes come first in what is left.
 function tidy(menu){
  if(!active())return;
  const item=id=>menu.querySelector('[data-overflow-source="'+id+'"]');
  for(const id of ['studentNav','profileNav','favbreadNav','bookNav'])item(id)?.remove();
  menu.querySelector('[data-shortcut=personal]')?.remove();
  for(const copy of menu.querySelectorAll('.header-community-menu>button')){
   if(['Favbread','Toofish'].includes(copy.querySelector('.header-menu-label')?.textContent))copy.remove();
  }
  menu.prepend(...['passNav','headerCommunity'].map(item).filter(Boolean));
 }
 phone.addEventListener('change',()=>window.StudioCompactNavigation?.sync(currentStudioView));
 return Object.freeze({active,sync,tidy});
})();
