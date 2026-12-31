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
 // Each place says what it is for under its name (owner decision, December 31, 2026).
 const places=[
  ['toofish','Toofish','콘텐츠',()=>view(document.getElementById('homeFeed')?'account':'dailyBeatitudes')],
  ['favbread','Favbread','일기',()=>window.studioSevenBeatitudes?window.studioSevenBeatitudes.openPost(''):view('sevenBeatitudes')],
  // The gardens are Treedays. Where they are off, a member's own Greenhouse stands in for them.
  ['treedays','Treedays','정원',()=>config.gardenBrowsing?window.studioFriends.explore():learn()],
  ['learning','My Learning','공부',learn],
  ['profile','내 정보','프로필',()=>view('profile')]
 ];
 // The content home opens on Toofish, so both belong to the first place.
 const owner={account:'toofish',dailyBeatitudes:'toofish',myLessons:'learning',studentMaterialsPage:'learning',teacherReaderPage:'learning',studentJournalPage:'favbread',sevenBeatitudes:'favbread',favbreadPage:'favbread',neighborsPage:'treedays',profile:'profile'};
 let bar=null,brand=null;
 const active=()=>phone.matches&&document.body.classList.contains('mobile-member')&&!document.body.classList.contains('mock-exam-page');
 function paint(page){
  for(const item of bar.children)item.dataset.place===owner[page]?item.setAttribute('aria-current','page'):item.removeAttribute('aria-current');
 }
 function build(){
  const drawn=document.getElementById('studioBottomMenu');
  bar=make('nav');bar.id='studioBottomMenu';bar.setAttribute('aria-label','주요 메뉴');
  for(const [key,name,hint,go] of places){
   const item=button('','link',()=>go());
   item.dataset.place=key;
   if(logo[key]){const mark=make('img');mark.src=plain(key);mark.alt='';item.append(mark)}
   else item.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">'+icon[key]+'</svg>';
   const says=make('span','bottom-menu-hint',hint);says.setAttribute('aria-hidden','true');
   item.append(make('span','bottom-menu-name',name),says);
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
   brand.append(mark,label);document.querySelector('body>header').append(brand);
  }
  document.body.classList.toggle('service-in-header',!!key||(roomy.matches||phone.matches)&&named(page));
  if(brand)brand.hidden=!key;
  if(key&&brand.dataset.service!==key){
   brand.dataset.service=key;brand.firstChild.hidden=!logo[key];if(logo[key])brand.firstChild.src=logo[key];brand.children[1].textContent=places.find(place=>place[0]===key)[1];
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
 // Everywhere a member can go, with the words they may type for it.
 const pane=name=>()=>{view('profile');selectProfilePane(name)},press=(id,first)=>()=>{first?.();document.getElementById(id)?.click()};
 const journal=mode=>()=>view('studentJournalPage',false,{journalPane:mode}),notes=()=>view('myLessons',false,{learningTab:'vocab'});
 const destinations=[
  ...places.map(([key,name,,go])=>[name,{toofish:'투피쉬 홈 영어 표현 콘텐츠',favbread:'페이브레드 공유 일기 전체 일기',treedays:'트리데이스 정원 구경 둘러보기',learning:'마이러닝 학습 수업 공부',profile:'프로필 계정'}[key],go]),
  ['내 정원','greenhouse 꾸미기 화분 배경 물 my profile',()=>window.studioFriends?.openProfile()],
  ['새 일기','journal 햇빛받기 쓰기',journal('new')],['내 일기장','my journal 일기 모음',journal('archive')],
  ['Reader','읽기 리더 문서 흙갈아주기',()=>view('teacherReaderPage')],['My Notebook','노트장 노트 단어장 오답 스크랩',notes],
  ['메시지','대화 쪽지 message',()=>window.studioFriends?.openTab('messages')],
  ['Followers','팔로워',()=>window.studioFriends?.openTab('followers')],['Following','팔로잉',()=>window.studioFriends?.openTab('following')],
  ['OPIc / TOSS','오픽 토스 말하기 시험',()=>view('myLessons',false,{learningTab:'speaking'})],
  ['수업 예약','booking 레슨 예약',press('bookNav')],['수강권 충전','결제 구매 pass',press('passNav')],
  ['구매내역','결제 영수증',pane('history')],['수강내역','수강확인증',pane('certificates')],['내 예약','예약 변경 취소',pane('reservations')],['설정','알림 비공개 계정 setting',pane('settings')],
  ['고객센터','문의 contact',press('contactCenterOpen')]
 ];
 const plainText=text=>text.normalize('NFKC').toLocaleLowerCase().replace(/\s+/g,'');
 function finder(menu,leave){
  const form=make('form','menu-search'),input=make('input'),found=make('div','menu-found');
  form.setAttribute('role','search');input.type='search';input.maxLength=100;input.autocomplete='off';input.placeholder='메뉴 · 일기 · 단어 검색';input.setAttribute('aria-label','메뉴와 내 학습 검색');
  form.append(input,found);
  menu.classList.remove('menu-searching');
  const learning=q=>leave(()=>window.StudioLearningInsights?.search(q));
  input.oninput=()=>{
   const q=plainText(input.value);menu.classList.toggle('menu-searching',!!q);found.replaceChildren();if(!q)return;
   for(const [name,,go] of destinations.filter(([name,words])=>plainText(name+' '+words).includes(q)).slice(0,6))found.append(button(name,'link',leave(go)));
   if(input.value.trim().length>1&&window.StudioLearningInsights?.search)found.append(button('내 일기·단어·자료에서 “'+input.value.trim()+'” 찾기','link',learning(input.value)));
   if(!found.childElementCount)found.append(make('p','menu-group','두 글자 이상 입력해 주세요.'))
  };
  form.onsubmit=event=>{event.preventDefault();(input.value.trim().length>1?found.lastElementChild:found.firstElementChild)?.click?.()};
  return form
 }
 // ☰ leaves out what the bottom menu already has, and starts with a search. Passes come first in what is left, then booking.
 // Buttons a page needs only now and then are here on a phone, and press the page's own hidden button (owner request, December 31, 2026).
 function tidy(menu){
  if(!document.body.classList.contains('mobile-member'))return;
  const leave=go=>()=>{if(!menu.hidden)document.getElementById('studioHeaderMenuToggle').click();go()};
  if(active()){
   const item=id=>menu.querySelector('[data-overflow-source="'+id+'"]'),group=(name,items)=>items.length?[make('p','menu-group',name),...items]:[];
   const entry=(key,name,mark,go)=>{
    const made=button('','link studio-adaptive-item',leave(go));made.dataset.shortcut=key;
    if(typeof mark==='string')made.innerHTML='<svg class="header-menu-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="'+mark+'"/></svg>';
    else if(mark){mark.setAttribute('class','header-menu-icon');made.append(mark)}
    made.append(make('span','header-menu-label',name));return made
   };
   const seldom=(key,name,mark,source)=>source&&!source.hidden&&!source.disabled?[entry(key,name,mark,()=>source.click())]:[];
   for(const id of ['dailyNav','studentNav','profileNav','favbreadNav','neighborsNav'])item(id)?.remove();
   for(const old of menu.querySelectorAll('[data-shortcut]'))old.remove();
   const book=item('bookNav'),pass=item('passNav'),out=item('studentLogout');
   if(book)pass?pass.after(book):menu.prepend(book);
   const mine=[...document.querySelectorAll('#profileMainMenu>button')].filter(source=>!source.hidden&&!source.classList.contains('hidden')).map(source=>{
    const made=entry(source.dataset.profilePane||source.dataset.profileGroup||source.id,source.textContent.trim(),source.querySelector('svg')?.cloneNode(true),()=>{view('profile');source.click()});
    if(currentStudioView==='profile'&&source.getAttribute('aria-pressed')==='true')made.setAttribute('aria-current','page');
    return made
   });
   // Searching a page is for now and then: Favbread by date, and 내 일기장 by month or words.
   const page=document.getElementById('studentJournalPage'),search=page?.querySelector('.journal-search'),glass='M10.8 17.6a6.8 6.8 0 1 0 0-13.6 6.8 6.8 0 0 0 0 13.6ZM16 16l4.6 4.6';
   const finding=currentStudioView==='sevenBeatitudes'?group('Favbread',seldom('find','날짜 검색',glass,document.querySelector('#sevenBeatitudes .journal-find'))):
    currentStudioView==='studentJournalPage'&&search?group('내 일기장',[entry('find','일기 검색',glass,()=>{if(page.classList.toggle('journal-finding'))search.focus()})]):[];
   const groups=[...finding,...group('내 정보',mine),make('hr','menu-group')],first=book||pass;
   first?first.after(...groups):menu.prepend(...groups);
   const help=[...seldom('contact','고객센터','M20.5 11.2a8.5 8.5 0 0 1-12.3 7.6l-4.7 1.7 1.5-4.5A8.5 8.5 0 1 1 20.5 11.2Z',document.getElementById('contactCenterOpen')),
    ...seldom('install','홈 화면에 추가','M12 3v12M7.5 10.5 12 15l4.5-4.5M5 20h14',document.getElementById('installApp'))];
   out?out.before(...help):menu.append(...help)
  }
  menu.prepend(finder(menu,leave))
 }
 for(const size of [phone,roomy])size.addEventListener('change',()=>window.StudioCompactNavigation?.sync(currentStudioView));
 return Object.freeze({active,sync,tidy});
})();
