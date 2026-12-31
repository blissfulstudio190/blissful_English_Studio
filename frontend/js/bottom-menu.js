// A member's two menus: where to go, at the top, and what to do, at the foot.
// The five main places on a phone are always in view, between the logo and ☰ in the header's one row (owner
// request, December 31, 2026; before, they stood at the foot). The bell is in ☰, which shows a dot for it. Everything else stays in ☰ (compact-navigation.js).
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
  ['favbread','Favbread',()=>window.studioSevenBeatitudes?window.studioSevenBeatitudes.openPost(''):view('sevenBeatitudes')],
  // The gardens are Treedays. Where they are off, a member's own Greenhouse stands in for them.
  ['treedays','Treedays',()=>config.gardenBrowsing?window.studioFriends.explore():learn()],
  ['learning','My Learning',learn],
  ['profile','내 정보',()=>view('profile')]
 ];
 // The content home opens on Toofish, so both belong to the first place.
 const owner={account:'toofish',dailyBeatitudes:'toofish',myLessons:'learning',studentMaterialsPage:'learning',teacherReaderPage:'learning',studentJournalPage:'favbread',sevenBeatitudes:'favbread',favbreadPage:'treedays',neighborsPage:'treedays',profile:'profile',messagesPage:'favbread'};
 let bar=null;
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
   // One row with the logo leaves room for one word. The full name stays for screen readers.
   item.append(make('span','bottom-menu-name',key==='learning'?'Learning':name));item.setAttribute('aria-label',name);
   // Unread messages show on Favbread and follow requests on Treedays, as they do in the header on wider screens.
   if(key==='favbread')item.dataset.favbreadNews='';
   bar.append(item);
  }
  // studio_first_view.py draws the same bar for the first paint; it only lacks the presses.
  if(drawn)drawn.replaceWith(bar);else document.getElementById('studioHeaderNav').before(bar);
  window.studioFriends?.showNews();
 }
 // Review Path is drawn after My Learning's own data arrives, so wait for it, then bring it to the top.
 function review(){
  learn();
  const path=document.getElementById('reviewPathOverview'),who=qaIdentity(),until=Date.now()+8000;
  if(!path)return;
  const timer=setInterval(()=>{
   if(currentStudioView!=='myLessons'||who!==qaIdentity()||Date.now()>until)return clearInterval(timer);
   if(!path.childElementCount||!path.getClientRects().length)return;
   clearInterval(timer);path.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'})
  },100)
 }
 // What a member does, wherever they are: the same six buttons at the foot of every page on a phone, and in a row
 // under the header of Toofish, Favbread and Treedays on wider screens (owner's order, December 31, 2026).
 // The first three care for the plant: each opens the study that feeds it.
 const tasks=[
  ['sun','햇빛받기','Journal','M12 8a4 4 0 1 0 0 8 4 4 0 0 0 0-8ZM12 2.500v2.500M12 19v2.500M2.500 12H5M19 12h2.500M5.300 5.300 7 7M17 17l1.700 1.700M18.700 5.300 17 7M7 17l-1.700 1.700',()=>view('studentJournalPage',false,{journalPane:typeof todayJournalPane==='undefined'?'new':todayJournalPane})],
  ['water','물주기','Review','M12 3.500c3.500 4.200 5.500 7.200 5.500 10.200a5.500 5.500 0 0 1-11 0c0-3 2-6 5.500-10.200z',review],
  ['food','흙갈아주기','Reading','M12 3v10M9 3h6M8.500 13h7v3.500L12 20l-3.500-3.500zM3 21h18',()=>view('teacherReaderPage')],
  ['notes','노트장','','M6 3.5h12a1 1 0 0 1 1 1v15a1 1 0 0 1-1 1H6zM6 3.5v17M3.5 8H8M3.5 12H8M3.5 16H8M11 8.5h5M11 12.5h5',()=>view('myLessons',false,{learningTab:'vocab'})],
  ['messages','메시지','','M21 3 10 14M21 3l-7 18-4-7-7-4Z',()=>window.studioFriends?.openMessages()],
  ['profile','My profile','','M6 13h12l-1.500 7.500h-9zM12 13V8M12 8c0-3 2-5 5-5 0 3-2 5-5 5zM12 10.500c0-2-2-3.500-4.500-3.500 0 2 2 3.500 4.500 3.500z',()=>window.studioFriends?.openTab('garden')]
 ];
 const social=new Set(['account','dailyBeatitudes','sevenBeatitudes','neighborsPage','favbreadPage','messagesPage','studentJournalPage']);
 let menu=null;
 const task=page=>page==='studentJournalPage'?document.querySelector('#studentJournalPage .journal-archive-heading')?'profile':'sun':
  page==='teacherReaderPage'?'food':page==='messagesPage'?'messages':page==='favbreadPage'?'profile':
  page==='studentMaterialsPage'||page==='studentNotePage'||page==='myLessons'&&typeof inNotebook==='function'&&inNotebook(activeLearningTab)?'notes':'';
 function buildTasks(){
  const drawn=document.getElementById('studioTaskMenu');
  menu=make('nav');menu.id='studioTaskMenu';menu.setAttribute('aria-label','내 활동');
  for(const [key,name,study,path,run] of tasks){
   const item=button('','link',()=>run()),words=make('span','task-name',name);
   item.dataset.task=key;item.setAttribute('aria-label',name+(study?' · '+study:''));
   item.innerHTML='<svg aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round"><path d="'+path+'"/></svg>';
   if(study){const small=make('small','',study);small.lang='en';words.append(small);item.dataset.gardenCare=key}
   if(key==='messages')item.dataset.news='messages';if(key==='profile')item.dataset.news='requests';
   item.append(words);menu.append(item)
  }
  if(drawn)drawn.replaceWith(menu);else document.querySelector('main.wrap').before(menu);
  window.studioFriends?.showNews();window.studioFriends?.showCare()
 }
 function syncTasks(page){
  const on=document.body.classList.contains('mobile-member')&&!document.body.classList.contains('mock-exam-page')&&(phone.matches||social.has(page));
  document.body.classList.toggle('studio-task-menu',on);
  if(on&&!menu)buildTasks();
  if(!menu){if(sessionReady)document.getElementById('studioTaskMenu')?.remove();return}
  menu.hidden=!on;const current=task(page);
  for(const item of menu.children)item.dataset.task===current?item.setAttribute('aria-current','page'):item.removeAttribute('aria-current')
 }
 // The menu itself names the open service, so its page needs no title band (owner request, December 30, 2026).
 const studio=()=>document.body.dataset.studioSessionRole==='teacher';
 // A visitor's menu has Toofish and Favbread. 나의 학습 is a member's My Learning; a trial student has no such page name.
 const member=()=>document.body.dataset.studioSessionRole==='student'&&!student?.guest_trial;
 const named=page=>page==='dailyBeatitudes'||page==='sevenBeatitudes'||['neighborsPage','myLessons'].includes(page)&&member()||page==='neighborsPage'&&studio();
 const service=(on,page)=>on&&(logo[owner[page]]||owner[page]==='learning');
 function sync(page){
  const on=active();
  // The menus that came with the page stay until the scripts know the member.
  if(!on&&phone.matches&&member()&&'studioStarting' in document.body.dataset)return;
  document.body.classList.toggle('service-in-header',!!service(on,page)||(roomy.matches||phone.matches)&&named(page));
  document.body.classList.toggle('studio-bottom-menu',on);
  if(on&&!bar)build();
  else if(sessionReady&&!on&&!bar)document.getElementById('studioBottomMenu')?.remove();
  if(bar){bar.hidden=!on;if(on)paint(page)}
  syncTasks(page)
 }
 // ☰ leaves out what the five places already have. Passes come first in what is left, then booking.
 // Everywhere a member can go, with the words they may type for it.
 const pane=name=>()=>{view('profile');selectProfilePane(name)};
 const press=(id,first)=>()=>{first?.();document.getElementById(id)?.click()};
 const inNotes=id=>press(id,()=>view('myLessons',false,{learningTab:'vocab'}));
 const destinations=[
  ...places.map(([key,name,go])=>[name,{toofish:'투피쉬 홈 영어 표현',favbread:'페이브레드 공유 일기 전체 일기',treedays:'트리데이스 정원 구경',learning:'마이러닝 학습 수업',profile:'프로필 계정'}[key],go]),
  ...tasks.map(([key,name,study,,go])=>[name,study+' '+{sun:'새 일기 쓰기',water:'복습',food:'읽기 리더 문서 reader',notes:'노트 notebook',messages:'대화 쪽지',profile:'내 정원 꾸미기 화분 배경'}[key],go]),
  ['내 일기장','my journal 일기 모음',()=>view('studentJournalPage',false,{journalPane:'archive'})],
  ['Followers','팔로워',()=>window.studioFriends?.openTab('followers')],['Following','팔로잉',()=>window.studioFriends?.openTab('following')],
  ['레슨노트','수업 일지 lesson',inNotes('lessonNotesOpen')],['수업 자료','material',inNotes('lessonMaterialsOpen')],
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
 function tidy(menu){
  if(!document.body.classList.contains('mobile-member'))return;
  const item=id=>menu.querySelector('[data-overflow-source="'+id+'"]');
  const book=item('bookNav'),pass=item('passNav');
  const leave=go=>()=>{if(!menu.hidden)document.getElementById('studioHeaderMenuToggle').click();go()},group=(name,items)=>{const title=make('p','menu-group',name);return [title,...items]};
  let pages=[],mine=[];
  if(active()){
  for(const id of ['dailyNav','studentNav','profileNav','favbreadNav','neighborsNav','sharedNotesNav'])item(id)?.remove();
  if(book)pass?pass.after(book):menu.prepend(book);
  // 내 정보's own six are here too, so its page starts with its content and the foot stays the same everywhere
  // (owner request, December 31, 2026). Each presses the page's own hidden button.
  for(const old of menu.querySelectorAll('[data-shortcut]'))old.remove();
  mine=[...document.querySelectorAll('#profileMainMenu>button')].filter(source=>!source.hidden&&!source.classList.contains('hidden')).map(source=>{
   const entry=button('','link studio-adaptive-item',leave(()=>{view('profile');source.click()})),mark=source.querySelector('svg')?.cloneNode(true);
   entry.dataset.shortcut=source.dataset.profilePane||source.dataset.profileGroup||source.id;
   if(mark){mark.setAttribute('class','header-menu-icon');entry.append(mark)}
   entry.append(make('span','header-menu-label',source.textContent.trim()));
   if(currentStudioView==='profile'&&source.getAttribute('aria-pressed')==='true')entry.setAttribute('aria-current','page');
   return entry
  });
  // My Learning's own five pages are here on a phone, so its page starts with the lesson (owner request, December 31, 2026).
  const marks={journey:'M5 3h14v18H5zM9 8h6M9 12h6M9 16h3',journal:'M12 21v-9M12 12c0-4 3-6 7-6 0 4-3 6-7 6zM12 15c0-3-3-5-7-5 0 3 3 5 7 5z',reader:'M12 6c-3-3-6-3-10-2v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-4-1-7-1-10 2v15',notebook:'M6 3.5h13v17H6zM3.5 8H8M3.5 12H8M3.5 16H8',speaking:'M9 6a3 3 0 0 1 6 0v5a3 3 0 0 1-6 0zM5 11a7 7 0 0 0 14 0M12 18v3'};
  pages=[['journey','Overview',learn],['journal','My Journal',()=>view('studentJournalPage',false,{journalPane:'archive'})],['reader','Reader',()=>view('teacherReaderPage')],
   ['notebook','My Notebook',()=>view('myLessons',false,{learningTab:'vocab'})],['speaking','OPIc / TOSS',()=>view('myLessons',false,{learningTab:'speaking'})]].map(([key,name,go])=>{
   const entry=button('','link studio-adaptive-item',leave(go));entry.dataset.learning=key;
   entry.innerHTML='<svg class="header-menu-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="'+marks[key]+'"/></svg><span class="header-menu-label">'+name+'</span>';
   return entry
  });
  }
  // Buttons a page needs only now and then are here on a phone, and press the page's own hidden button.
  const seldom=(key,name,path,source)=>{
   if(!source||source.hidden||source.disabled)return null;
   const entry=button('','link studio-adaptive-item',leave(()=>source.click()));entry.dataset.seldom=key;
   entry.innerHTML='<svg class="header-menu-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round"><path d="'+path+'"/></svg><span class="header-menu-label">'+name+'</span>';
   return entry
  };
  // Searching is for now and then: Favbread by date, and 내 일기장 by month or words.
  const journal=document.getElementById('studentJournalPage'),search=journal?.querySelector('.journal-search');
  const [place,found]=currentStudioView==='sevenBeatitudes'?['Favbread',document.querySelector('#sevenBeatitudes .journal-feed-find')]:
   currentStudioView==='studentJournalPage'&&search?['내 일기장',{click(){if(journal.classList.toggle('journal-finding'))search.focus()}}]:[];
  // One column looks the same either way, so only wider screens offer the other view.
  const other=phone.matches?null:document.querySelector((place==='Favbread'?'#sevenBeatitudes .journal-feed-tools':'#studentJournalPage')+' .journal-modes:not([hidden],.journal-writing-modes)>[aria-pressed=false]');
  const finding=place?[seldom('find',place==='Favbread'?'날짜 검색':'일기 검색','M10.8 17.6a6.8 6.8 0 1 0 0-13.6 6.8 6.8 0 0 0 0 13.6ZM16 16l4.6 4.6',found),
   other&&seldom('mode',other.textContent+' 보기',other.dataset.mode==='gallery'?'M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4zM13 13h7v7h-7z':'M4 6h16M4 12h16M4 18h16',other)].filter(Boolean):[];
  const groups=[...(finding.length?group(place,finding):[]),...(currentStudioView==='profile'?[...group('내 정보',mine),...group('학습',pages)]:pages.length?[...group('학습',pages),...group('내 정보',mine)]:[]).filter((part,i,all)=>!part.matches('p')||all[i+1]?.matches('button')),...(finding.length||pages.length?[make('hr','menu-group')]:[])];
  const help=[seldom('contact','고객센터','M20.5 11.2a8.5 8.5 0 0 1-12.3 7.6l-4.700 1.700 1.500-4.500A8.500 8.500 0 1 1 20.500 11.200Z',document.getElementById('contactCenterOpen')),
   seldom('install','홈 화면에 추가','M12 3v12M7.500 10.500 12 15l4.500-4.500M5 20h14',document.getElementById('installApp'))].filter(Boolean);
  const out=item('studentLogout');out?out.before(...help):menu.append(...help);
  (book||pass)?(book||pass).after(...groups):menu.prepend(...groups);
  if(active()){
   const count=document.getElementById('siteNoticeCount'),n=count&&!count.hidden?' '+count.textContent:'';
   const bell=seldom('notices','알림'+n,'M18 8a6 6 0 0 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9M10 21h4',document.getElementById('siteNoticeBell'));
   if(bell)menu.prepend(bell)
  }
  menu.prepend(finder(menu,leave));
 }
 for(const size of [phone,roomy])size.addEventListener('change',()=>window.StudioCompactNavigation?.sync(currentStudioView));
 return Object.freeze({active,sync,tidy,mark:()=>syncTasks(currentStudioView)});
})();
