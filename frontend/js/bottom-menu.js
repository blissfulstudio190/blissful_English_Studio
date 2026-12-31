// A member's five main places at the foot of a phone, as in a photo-sharing app. Everything
// else stays in ☰ at the top (compact-navigation.js), with the header's own buttons.
window.StudioBottomMenu=(()=>{
 const phone=matchMedia('(max-width:600px)'),roomy=matchMedia('(min-width:50rem) and (min-height:501px),(min-width:60.0625rem)');
 // Journals lead in Favbread. The gardens are one of the ways into them, inside its own menu.
 // The three services carry their own brand marks. My Learning and the member's own page use line icons.
 const logo={toofish:'/static/toofish-logo.svg',treedays:'/static/treedays-logo.svg',favbread:'/static/favbread-logo.svg'};
 // In the bar the marks stand without their coloured tile, so the open place has one shade and the others none.
 const plain=key=>logo[key].replace('-logo','-mark');
 const icon={
  learning:'<path d="M12 6c-3-3-6-3-10-2v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-4-1-7-1-10 2v15"/>',
  profile:'<circle cx="12" cy="8" r="4"/><path d="M4 21c1-5 4-7 8-7s7 2 8 7"/>'
 };
 const learn=()=>view('myLessons',false,{learningTab:'journey'});
 const places=[
  ['toofish','Toofish',()=>view(document.getElementById('homeFeed')?'account':'dailyBeatitudes')],
  // The gardens are Treedays. Where they are off, a member's own Greenhouse stands in for them.
  ['treedays','Treedays',()=>config.gardenBrowsing?window.studioFriends.explore():learn()],
  ['favbread','Favbread',()=>window.studioSevenBeatitudes?window.studioSevenBeatitudes.openPost(''):view('sevenBeatitudes')],
  ['learning','My Learning',learn],
  ['profile','내 정보',()=>view('profile')]
 ];
 // The content home opens on Toofish, so both belong to the first place.
 const owner={account:'toofish',dailyBeatitudes:'toofish',myLessons:'learning',studentMaterialsPage:'learning',teacherReaderPage:'learning',studentJournalPage:'favbread',sevenBeatitudes:'favbread',favbreadPage:'favbread',neighborsPage:'treedays',profile:'profile'};
 let bar=null,brand=null;
 // Each service says what it is beside its name, in two short lines. Toofish's words come from its own page.
 const captions={toofish:document.querySelector('#dailyBeatitudes .community-intro')?.textContent.replace(/^(\S+ \S+) /,'$1\n')||'',treedays:'배움이\n자라는 정원',favbread:'오늘의\n일용할 일기'};
 const active=()=>phone.matches&&document.body.classList.contains('mobile-member')&&!document.body.classList.contains('mock-exam-page');
 function paint(page){
  for(const item of bar.children)item.dataset.place===owner[page]?item.setAttribute('aria-current','page'):item.removeAttribute('aria-current');
 }
 function build(){
  const drawn=document.getElementById('studioBottomMenu');
  bar=make('nav');bar.id='studioBottomMenu';bar.setAttribute('aria-label','주요 메뉴');
  for(const [key,name,go] of places){
   const item=button('','link',()=>go());
   item.dataset.place=key;
   if(logo[key]){const mark=make('img');mark.src=plain(key);mark.alt='';item.append(mark)}
   else item.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'+icon[key]+'</svg>';
   item.append(make('span','bottom-menu-name',name));
   // Requests to answer and unread messages show on Favbread, as they do on 커뮤니티 on wider screens.
   if(key==='favbread')item.dataset.favbreadNews='';
   bar.append(item);
  }
  // studio_first_view.py draws the same bar for the first paint; it only lacks the presses.
  if(drawn)drawn.replaceWith(bar);else document.body.append(bar);
  window.studioFriends?.showNews();
 }
 // On a member's phone the open tab's mark and name stand right of the studio's logo, so its page needs no title
 // band. On a computer, and on a visitor's phone, the menu itself names the open service (owner request, December 30, 2026).
 const studio=()=>document.body.dataset.studioSessionRole==='teacher';
 // A visitor's menu has Toofish and Favbread. 나의 학습 is a member's My Learning; a trial student has no such page name.
 const member=()=>document.body.dataset.studioSessionRole==='student'&&!student?.guest_trial;
 const named=page=>page==='dailyBeatitudes'||page==='sevenBeatitudes'||['neighborsPage','myLessons'].includes(page)&&member()||page==='neighborsPage'&&studio();
 // My Learning has no mark of its own, so its name stands there alone.
 const service=(on,page)=>on&&(logo[owner[page]]||owner[page]==='learning')?owner[page]:'';
 function name(key,page){
  // The name in the page as it arrived (studio_first_view.py) goes on; its place never changes.
  brand||=document.getElementById('serviceHeaderBrand');
  if(key&&!brand){
   brand=make('div');brand.id='serviceHeaderBrand';
   const mark=make('img');mark.alt='';
   const label=make('span');label.lang='en';label.setAttribute('aria-hidden','true');
   const caption=make('small');caption.setAttribute('aria-hidden','true');
   brand.append(mark,label,caption);document.querySelector('body>header').append(brand);
  }
  document.body.classList.toggle('service-in-header',!!key||(roomy.matches||phone.matches)&&named(page));
  if(brand)brand.hidden=!key;
  if(key&&brand.dataset.service!==key){
   brand.dataset.service=key;brand.firstChild.hidden=!logo[key];if(logo[key])brand.firstChild.src=logo[key];brand.children[1].textContent=places.find(place=>place[0]===key)[1];brand.children[2].textContent=captions[key]||'';
  }
 }
 function sync(page){
  const on=active();
  // The header and bar that came with the page stay until the scripts know the member.
  if(!on&&phone.matches&&member()&&'studioStarting' in document.body.dataset)return;
  name(service(on,page),page);
  document.body.classList.toggle('studio-bottom-menu',on);
  if(on&&!bar)build();
  else if(sessionReady&&!on&&!bar)document.getElementById('studioBottomMenu')?.remove();
  if(bar){bar.hidden=!on;if(on)paint(page)}
 }
 // ☰ leaves out what the bottom menu already has. Passes come first in what is left, then booking.
 function tidy(menu){
  if(!active())return;
  const item=id=>menu.querySelector('[data-overflow-source="'+id+'"]');
  for(const id of ['dailyNav','studentNav','profileNav','favbreadNav'])item(id)?.remove();
  const book=item('bookNav'),pass=item('passNav');
  if(book)pass?pass.after(book):menu.prepend(book);
  menu.querySelector('[data-shortcut=personal]')?.remove();
 }
 for(const size of [phone,roomy])size.addEventListener('change',()=>window.StudioCompactNavigation?.sync(currentStudioView));
 return Object.freeze({active,sync,tidy});
})();
