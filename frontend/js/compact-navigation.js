// Responsive, role-aware navigation. Keep the real destinations mounted and expose
// only overflowing destinations through a compact menu, with their original actions.
function installStudioAdaptiveNavigation(root, trigger, {sources,active,priority=()=>false,pinPrimary=()=>false,maxVisible=()=>Infinity,menuOnly=()=>false,fixedGrid=()=>false,onOpen=()=>{}}){
 const menu=make('div','studio-adaptive-menu');menu.hidden=true;
 root.append(menu);root.setAttribute('data-adaptive-nav','');
 trigger.classList.add('studio-adaptive-trigger');trigger.setAttribute('aria-expanded','false');
 const baseLabel=trigger.getAttribute('aria-label')||'더보기';
 const events=new AbortController(),signal=events.signal;
 let frame=0,layoutKey='',overflow=[],disposed=false,width=null,pageClass=null,settled='';
 const measured=new Map();
 const close=()=>{trigger.setAttribute('aria-expanded','false');trigger.setAttribute('aria-label',trigger.dataset.menuLabel||baseLabel);menu.hidden=true;menu.replaceChildren()};
 function cloneDestination(source){
  const copy=source.cloneNode(true);
  for(const node of [copy,...copy.querySelectorAll('[id]')])node.removeAttribute('id');
  copy.removeAttribute('data-adaptive-overflow');copy.removeAttribute('data-compact-primary');copy.removeAttribute('data-header-icon-only');copy.removeAttribute('role');copy.removeAttribute('tabindex');
  copy.classList.add('studio-adaptive-item');copy.dataset.overflowSource=source.id||source.textContent.trim();
  const sourceButtons=source.matches('button')?[source]:[...source.querySelectorAll('button')];
  const copyButtons=copy.matches('button')?[copy]:[...copy.querySelectorAll('button')];
  copyButtons.forEach((button,i)=>{
   // Overflow buttons no longer belong to a tablist. Retain their selected state.
   if(button.hasAttribute('aria-selected')){
    button.setAttribute('aria-pressed',button.getAttribute('aria-selected'));
    button.removeAttribute('aria-selected');
   }
   button.removeAttribute('tabindex');button.removeAttribute('data-header-icon-only');button.removeAttribute('role');button.type='button';
   button.addEventListener('click',e=>{e.stopPropagation();close();const original=sourceButtons[i];original?.click();schedule();requestAnimationFrame(()=>{if(original?.getClientRects().length&&root.isConnected)original.focus({preventScroll:true})})});
  });
  if(copy.matches('details'))copy.removeAttribute('open');
  return copy;
 }
 function open(keyboard){
  if(!overflow.length)return;menu.replaceChildren(...overflow.map(cloneDestination));menu.hidden=false;
  trigger.setAttribute('aria-expanded','true');trigger.setAttribute('aria-label','메뉴 닫기');onOpen(menu);
  if(keyboard&&pinPrimary())menu.querySelector('button:not([disabled]),summary')?.focus({preventScroll:true});
 }
 trigger.addEventListener('click',e=>menu.hidden?open(e.detail===0):close(),{signal});
 root.addEventListener('keydown',e=>{if(e.key==='Escape'&&!menu.hidden){e.preventDefault();e.stopPropagation();close();trigger.focus({preventScroll:true})}},{signal});
 document.addEventListener('pointerdown',e=>{if(!root.contains(e.target)&&!menu.hidden)close()},{signal});
 // Text may overflow a fixed-width legacy child even when the parent strip fits.
 // Measure each actual visible label, not just its button.
 function contentsFit(el){
  const controls=el.matches('button')?[el]:[...el.querySelectorAll(':scope > summary')];
  return controls.every(control=>{
   const b=control.getBoundingClientRect();
   const visible=[...control.querySelectorAll('.header-menu-label,.header-menu-icon')].filter(child=>child.getClientRects().length&&!(control.hasAttribute('data-header-icon-only')&&child.matches('.header-menu-label')));
   return visible.every(child=>{const r=child.getBoundingClientRect();return r.left>=b.left-1&&r.right<=b.right+1&&r.top>=b.top-1&&r.bottom<=b.bottom+1})&&control.scrollWidth<=control.clientWidth+1;
  });
 }
 function layout(){
  frame=0;if(root.hidden||root.classList.contains('hidden'))return;
  // The resize observer supplies the width. Reading it here restyles the whole page.
  // A page change can switch the header's layout, so the last width no longer counts.
  if(pageClass!==document.body.className){pageClass=document.body.className;width=null}
  if(!(width??=root.clientWidth))return;
  const all=sources(),items=all.filter(el=>!el.hidden&&!el.classList.contains('hidden'));
  // Several notices can follow one change. Measure again only if an input differs.
  const shape=JSON.stringify([width,document.body.className,pinPrimary(),items.map(el=>[el.id,el.className,el.textContent,active(el),priority(el)])]);
  const state=(typeof currentStudioView==='string'?currentStudioView:'')+shape;
  if(state===settled)return;
  settled=state;
  // A fixed mobile workspace grid or justified strip keeps all destinations on-screen. Do not
  // perform the max-content measuring pass in this mode: it can widen the page.
  const useFixedGrid=fixedGrid(width);
  root.toggleAttribute('data-adaptive-fixed',useFixedGrid);
  root.toggleAttribute('data-adaptive-narrow',useFixedGrid&&root.hasAttribute('data-adaptive-justify')&&width<240);
  if(useFixedGrid){
   all.forEach(el=>el.removeAttribute('data-adaptive-overflow'));
   overflow=[];layoutKey='';close();trigger.setAttribute('data-adaptive-unused','');
   trigger.removeAttribute('data-current-section');root.removeAttribute('data-adaptive-measuring');return;
  }
  const wasOpen=!menu.hidden,kept=new Set();
  let actual=items;
  function apply(){
   overflow=actual.filter(el=>!kept.has(el));
   trigger.toggleAttribute('data-adaptive-unused',!overflow.length);
   actual.forEach(el=>{el.toggleAttribute('data-adaptive-overflow',!kept.has(el));if(!kept.has(el)&&el.matches('details'))el.removeAttribute('open')});
  }
  // Student destinations share one responsive row on every page.
  if(pinPrimary()){
   items.filter(priority).forEach(el=>kept.add(el));
   all.forEach(el=>{if(!items.includes(el))el.removeAttribute('data-adaptive-overflow')});
   apply();
  }else if(measured.has(shape)){
   // The same items at the same width repeat an earlier result on another page. Apply
   // it and only check that it fits, instead of measuring from the start.
   const [shown,present]=measured.get(shape);
   actual=items.filter((el,i)=>present.includes(i));
   shown.forEach(i=>kept.add(items[i]));
   apply();
   if(![...kept].every(contentsFit)||root.scrollWidth>root.clientWidth+1){measured.delete(shape);settled='';schedule()}
  }else{
   // Show every item first, so one layout pass answers all of these reads.
   root.setAttribute('data-adaptive-measuring','');trigger.removeAttribute('data-adaptive-unused');
   all.forEach(el=>el.removeAttribute('data-adaptive-overflow'));
   menu.hidden=true;
   const style=getComputedStyle(root);
   const available=width-parseFloat(style.paddingLeft||0)-parseFloat(style.paddingRight||0);
   const gap=parseFloat(style.columnGap)||4;
   const sizes=new Map(items.map(el=>[el,Math.max(el.getBoundingClientRect().width,el.scrollWidth)]));
   actual=items.filter(el=>sizes.get(el)>0);
   const inline=actual.filter(el=>!menuOnly(el));
   const order=[...inline].sort((a,b)=>Number(active(b))-Number(active(a))||Number(priority(b))-Number(priority(a)));
   const total=inline.reduce((sum,el)=>sum+sizes.get(el),0)+Math.max(inline.length-1,0)*gap;
   const more=inline.length<actual.length?Math.max(trigger.getBoundingClientRect().width,trigger.scrollWidth)+gap:0;
   const limit=maxVisible(available);
   if(total+more<=available+0.5&&inline.length<=limit)inline.forEach(el=>kept.add(el));
   else{
    let remaining=available-Math.max(trigger.getBoundingClientRect().width,trigger.scrollWidth);
    for(const el of order){const cost=sizes.get(el)+gap;if(kept.size<limit&&cost<=remaining+0.5){kept.add(el);remaining-=cost}}
   }
   apply();
   for(const el of order)if(kept.has(el)&&!contentsFit(el)){kept.delete(el);apply()}
   // Final browser geometry check catches inherited minimum sizes and rounding.
   // Remove the lowest-priority destination first, keeping the active view visible.
   for(const el of [...order].reverse()){
    if(root.scrollWidth<=root.clientWidth+1)break;
    if(!kept.has(el))continue;
    kept.delete(el);apply();
   }
   if(measured.size>60)measured.clear();
   measured.set(shape,[[...kept].map(el=>items.indexOf(el)),actual.map(el=>items.indexOf(el))]);
  }
  root.removeAttribute('data-adaptive-measuring');
  const key=overflow.map(el=>el.id||el.textContent).join('|');
  if(key!==layoutKey||!overflow.length){layoutKey=key;close()}
  else if(wasOpen)menu.hidden=false;
  trigger.toggleAttribute('data-current-section',overflow.some(active));
 }
 function schedule(){if(!disposed&&!frame)frame=requestAnimationFrame(layout)}
 function remeasure(){settled='';measured.clear();schedule()}
 // Layout is already settled here, so these reads are free. Larger text or zoom keeps
 // the width, but changes the font size or the height, and must be measured again.
 let size='',height=0;
 function sized(){
  width=root.clientWidth;
  const next=width+' '+getComputedStyle(root).fontSize+' '+getComputedStyle(document.documentElement).fontSize;
  if(next!==size){size=next;height=root.clientHeight;remeasure();return}
  if(height!==root.clientHeight){height=root.clientHeight;settled=''}
  schedule();
 }
 const observer=new MutationObserver(records=>{
  if(records.some(r=>!menu.contains(r.target)&&r.target!==trigger))schedule();
 });
 observer.observe(root,{subtree:true,childList:true,attributes:true,attributeFilter:['class','hidden','aria-selected','aria-current','aria-pressed']});
 const resize=typeof ResizeObserver==='function'?new ResizeObserver(sized):null;resize?.observe(root);
 window.addEventListener('resize',()=>{width=null;remeasure()},{signal});
 // Asking for this promise restyles the page. All strips share one, taken after loading.
 const fonts=()=>(window.studioFontsReady??=document.fonts?.ready)?.then(remeasure);
 if(document.readyState==='complete')fonts();else window.addEventListener('load',fonts,{once:true,signal});
 schedule();
 return {schedule,close,dispose(){disposed=true;events.abort();resize?.disconnect();observer.disconnect();if(frame)cancelAnimationFrame(frame);sources().forEach(el=>el.removeAttribute('data-adaptive-overflow'));root.removeAttribute('data-adaptive-nav');root.removeAttribute('data-adaptive-fixed');root.removeAttribute('data-adaptive-narrow');close();menu.remove()}};
}

(()=>{
 const nav=document.getElementById('studioHeaderNav'),toggle=document.getElementById('studioHeaderMenuToggle');
 if(!nav||!toggle)return;
 // Hide, never move, the guest launcher if it covers a real control.
 const support=document.getElementById('supportFloat');
 let frame=0;
 function protect(){
  if(frame||role!=='guest')return;
  frame=requestAnimationFrame(()=>{
   frame=0;const r=support.getBoundingClientRect();if(!r.width)return;
   support.toggleAttribute('data-support-obstructed',[...document.querySelectorAll(':is(main,footer) :is(button,a,input,select,textarea,summary)')].some(e=>{
    const b=e.getBoundingClientRect();return b.left<r.right&&b.right>r.left&&b.top<r.bottom&&b.bottom>r.top;
   }));
  });
 }
 for(const event of ['scroll','resize','focusout'])window.addEventListener(event,protect,{passive:true});
 new MutationObserver(protect).observe(document.querySelector('main'),{subtree:true,childList:true});
 const primary={teacher:['adminCalendarNav','extraNav','teacherReaderNav'],guest:['dailyNav','favbreadNav','neighborsNav','studentNav','passNav','headerStudentSignIn']};
 const shared={dailyBeatitudes:'dailyNav',neighborsPage:'neighborsNav',sharedNotesPage:'sharedNotesNav',reviews:'reviewNav',about:'aboutNav',passes:'passNav',cart:'passNav',checkout:'passNav',orderReceived:'passNav'};
 const views={
  // STUDIO_MEMBER_ONLY: signed-in routes stay in the full app.
  student:{...shared,account:'dailyNav',favbreadPage:'favbreadNav',sevenBeatitudes:'favbreadNav',student:'bookNav',myLessons:'studentNav',studentMaterialsPage:'studentNav',studentNotePage:'studentNav',studentHomeworkPage:'studentNav',studentJournalPage:'studentNav',teacherReaderPage:'studentNav',profile:'profileNav'},
  teacher:{...shared,teacher:'adminCalendarNav',extras:'extraNav',adminAllNotesPage:'extraNav',adminMaterialsPage:'extraNav',accountingPage:'accountingNav',teacherMessagesPage:'teacherMessagesNav',teacherReaderPage:'teacherReaderNav',sevenBeatitudes:'favbreadNav',studentJournalPage:'teacherJournalNav',teacherProfile:'teacherProfileNav'},
  // STUDIO_MEMBER_ONLY_END
  guest:{...shared,sevenBeatitudes:'favbreadNav',loginPage:'headerStudentSignIn',signupPage:'headerStudentSignIn'}
 };
 const links=[...nav.querySelectorAll('button.link')],path=toggle.querySelector('svg path');
 const sources=()=>[...nav.querySelectorAll('.nav-left > button.link,.nav-right > button.link,.header-student-session > button.link')];
 let role='';
 // STUDIO_MEMBER_ONLY: the guest shell has no profile picture.
 const portrait=document.createElement('img');
 portrait.alt='';portrait.hidden=true;document.getElementById('profileNav')?.prepend(portrait);
 portrait.onerror=()=>{portrait.hidden=true};
 // STUDIO_MEMBER_ONLY_END
 const homes=[...nav.querySelectorAll('#studioHeaderNavLeft,#studioHeaderNavRight')].map(home=>[home,[...home.children]]);
 const brands=['dailyNav','favbreadNav','neighborsNav'];
 const other=['aboutNav','sharedNotesNav','reviewNav'];
 const services={guest:[...brands,'aboutNav','reviewNav'],teacher:['adminCalendarNav',...brands,...other]};
 // STUDIO_MEMBER_ONLY: the light homepage leaves this out.
 const memberServices=window.StudioBottomMenu?.serviceIds||['studentNav',...brands];
 services.student=[...memberServices,...other];
 primary.student=[...memberServices,'bookNav'];
 const lesson=document.getElementById('studentNav'),lessonLabel=lesson?.querySelector('.header-menu-label'),lessonName=lessonLabel?.textContent;
 // STUDIO_MEMBER_ONLY_END
 function placeServices(){
  for(const [home,children] of homes)home.append(...children);
  const order=services[role];
  if(order)homes[0][0].prepend(...order.map(id=>document.getElementById(id)).filter(Boolean));
 }
 // STUDIO_MEMBER_ONLY: the light homepage leaves this out.
 const memberNav=()=>document.body.dataset.studioSessionRole==='student'&&!(typeof student==='object'&&student?.guest_trial);
 // A trial student's button keeps its own name.
 function nameLesson(){
  if(!lesson)return;
  if(memberNav()){lesson.dataset.service='learning';lesson.title=lessonName;if(lessonLabel.textContent!=='My Learning')lessonLabel.textContent='My Learning'}
  else{lesson.removeAttribute('data-service');lesson.removeAttribute('title');if(lessonLabel.textContent==='My Learning')lessonLabel.textContent=lessonName}
 }
 // STUDIO_MEMBER_ONLY_END
 // A narrow visitor's row keeps 로그인 and the three services first, then 나의 학습 (owner report, December 31, 2026).
 const rank={headerStudentSignIn:6,dailyNav:5,favbreadNav:4,neighborsNav:3,studentNav:2};
 const normalTitle=toggle.title;
 // STUDIO_MEMBER_ONLY: the light homepage leaves this out.
 const profileShortcuts=[
  ['personal','프로필','M8 8a4 4 0 1 0 8 0a4 4 0 1 0-8 0M4 21v-2a8 8 0 0 1 16 0v2'],
  ['history','구매 내역','M5 3h14v18l-4-2-3 2-3-2-4 2zM9 8h6M9 12h6'],
  ['messages','개인 메시지','M3 5h18v14H3zM3 6l9 7 9-7'],
  ['settings','설정','M3 7h4m4 0h10M3 17h10m4 0h4M7 7a2 2 0 1 0 4 0a2 2 0 1 0-4 0M13 17a2 2 0 1 0 4 0a2 2 0 1 0-4 0']
 ];
 // STUDIO_MEMBER_ONLY_END
 const notices=document.getElementById('siteNoticeBar');
 function placeNotices(){
  if(!notices)return;
  // ☰ is always last in the row, right of the bell (owner request, December 31, 2026).
  if(role==='student'||role==='teacher'){
   if(notices.parentNode!==nav)nav.insertBefore(notices,toggle);
  }else if(notices.parentNode===nav)nav.before(notices);
 }
 // STUDIO_MEMBER_ONLY: the light homepage leaves this out.
 function visitPane(pane){
  const profile=document.getElementById('profileNav');
  if(!profile||profile.hidden||profile.classList.contains('hidden')||role!=='student')return;
  strip.close();
  profile.click();
  if(document.getElementById('profile')?.getClientRects().length)selectProfilePane(pane);
 }
 // STUDIO_MEMBER_ONLY_END
 function alignPanel(panel,button){
  if(!panel||!panel.getClientRects().length)return;
  const anchor=button.getBoundingClientRect(),parent=panel.offsetParent.getBoundingClientRect();
  const left=Math.max(6,Math.min(anchor.right,document.documentElement.clientWidth-6)-panel.offsetWidth);
  panel.style.left=(left-parent.left)+'px';panel.style.right='auto';
  panel.style.top=(anchor.bottom-parent.top+4)+'px';
  panel.style.maxHeight=Math.max(100,window.innerHeight-anchor.bottom-12)+'px';
 }
 // STUDIO_MEMBER_ONLY: the light homepage leaves this out.
 // Without the rail beside the page, ☰ holds the whole Studio Workspace, above the rest of the site (owner request, December 31, 2026).
 const railWide=matchMedia('(min-width:1350px)');
 const workspaceNav={teacher:'adminCalendarNav',extras:'extraNav',teacherReaderPage:'teacherReaderNav',teacherMessagesPage:'teacherMessagesNav',sevenBeatitudes:'favbreadNav',accountingPage:'accountingNav',teacherProfile:'teacherProfileNav'};
 function addWorkspace(menu){
  if(railWide.matches)return;
  const now={adminAllNotesPage:'teacherNotesPage',adminMaterialsPage:'teacherLibraryPage'}[currentStudioView]||currentStudioView;
  const items=[],title=text=>{const label=make('span','site-menu-label',text);label.setAttribute('role','presentation');return label};
  let last='';
  for(const {key,group} of teacherWorkspaceActions.destinations){
   // Favbread stands with the other services below.
   if(key==='sevenBeatitudes'||!teacherWorkspaceActions.available(key))continue;
   const id=workspaceNav[key];
   if(id){
    const copy=menu.querySelector('[data-overflow-source='+id+']');
    // A place that is already in the row above is not repeated here.
    if(!copy)continue;
    copy.remove();
   }
   if(group&&group!==last){items.push(title(group));last=group}
   const item=teacherWorkspaceActions.actionControl(key,()=>strip.close());
   item.className='link studio-adaptive-item';item.dataset.workspaceItem=key;
   if(key===now)item.setAttribute('aria-current','page');
   items.push(item);
  }
  menu.prepend(...items,title('Blissful'));
 }
 // STUDIO_MEMBER_ONLY_END
 function addSupport(menu){
  const source=document.getElementById('supportNav');
  if(!source||source.hidden||menu.querySelector('[data-overflow-source=supportNav],[data-shortcut=contact]'))return;
  const item=source.cloneNode(true);
  item.removeAttribute('id');
  item.className='link studio-adaptive-item';
  item.dataset.shortcut='contact';
  item.onclick=()=>{strip.close();toggle.focus({preventScroll:true});source.click()};
  menu.prepend(item);
 }
 function arrangeMenu(menu){
  if(role==='guest'){addSupport(menu);return}
  // STUDIO_MEMBER_ONLY: the light homepage leaves this out.
  if(role==='teacher'){addWorkspace(menu);addSupport(menu);alignPanel(menu,toggle);return}
  if(role!=='student')return;
  const profile=document.getElementById('profileNav');
  if(profile){

   const shortcuts=profileShortcuts.map(([pane,label,d])=>{
    const item=button('','link studio-adaptive-item',()=>visitPane(pane));
    item.dataset.shortcut=pane;
    item.innerHTML='<svg class="header-menu-icon" aria-hidden="true" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linejoin="round"><path d="'+d+'"/></svg><span class="header-menu-label">'+label+'</span>';
    if(pane==='personal'&&!portrait.hidden){const face=portrait.cloneNode();face.className='header-menu-icon menu-portrait';item.firstChild.replaceWith(face)}
    return item;
   });
   menu.prepend(...shortcuts);
  }
  // 프로필 above already opens the member's page. Passes come first.
  menu.querySelector('[data-overflow-source=profileNav]')?.remove();
  const pass=menu.querySelector('[data-overflow-source=passNav]');if(pass)menu.prepend(pass);
  window.StudioBottomMenu?.tidy(menu);
  addSupport(menu);
  if(canViewMyNotes()&&!config.review&&!publicPage&&!window.studioSelectedStudentPreview){
   const exam=button('','link studio-adaptive-item',()=>{strip.close();view('myLessons',false,{learningTab:'speaking'})});
   exam.dataset.shortcut='speaking';
   const mic=document.querySelector('#speakingSimulationTab svg').cloneNode(true);
   mic.setAttribute('class','header-menu-icon');
   exam.append(mic,make('span','header-menu-label','OPIc / TOSS'));
   const booking=menu.querySelector('[data-overflow-source=bookNav]')||pass;
   const anchor=booking||menu.querySelector('.menu-search');
   if(anchor)anchor.after(exam);else menu.prepend(exam);
  }
  alignPanel(menu,toggle);
  // STUDIO_MEMBER_ONLY_END
 }
 const strip=installStudioAdaptiveNavigation(nav,toggle,{sources,onOpen:arrangeMenu,// With the bottom menu on screen, only its own button is marked as the current page.
  active:el=>!window.StudioBottomMenu?.active()&&(el.getAttribute('aria-current')==='page'||!!el.querySelector('[aria-current="page"]')),priority:el=>el.hasAttribute('data-compact-primary')?role==='guest'&&rank[el.id]||1:0,pinPrimary:()=>role==='student',menuOnly:el=>el.id==='supportNav'||role==='guest'&&el.id==='reviewNav'||role==='teacher'&&['sharedNotesNav','reviewNav'].includes(el.id),maxVisible:available=>document.body.dataset.studioSessionRole!=='guest'&&available<380?1:Infinity});
 nav.addEventListener('click',event=>{if(event.target.closest('button[data-compact-primary],#siteNoticeBell'))strip.close();protect()});
 function alignOpenMenus(){
  if(role==='student'||role==='teacher')alignPanel(nav.querySelector(':scope > .studio-adaptive-menu'),toggle);
 }
 window.addEventListener('resize',alignOpenMenus);
 if(typeof ResizeObserver==='function')new ResizeObserver(alignOpenMenus).observe(nav);
 function setAvatar(value){
  // STUDIO_MEMBER_ONLY: the guest shell has no profile picture.
  const photo=role==='student'&&/^data:image\/jpeg;base64,[A-Za-z0-9+/=]+$/.test(value||'')?value:'';
  if(!photo){portrait.hidden=true;portrait.removeAttribute('src')}
  else if(portrait.getAttribute('src')!==photo){portrait.hidden=false;portrait.src=photo}
  // STUDIO_MEMBER_ONLY_END
 }
 function sync(view){
  const nextRole=document.body.dataset.studioSessionRole||'guest';
  // The bottom menu takes over on a member's phone. The header then keeps the bell and ☰.
  window.StudioBottomMenu?.sync(view);
  const bottom=!!window.StudioBottomMenu?.active(),destinations=bottom?[]:[...primary[nextRole]||primary.guest],activeId=views[nextRole]?.[view];
  // STUDIO_MEMBER_ONLY: trials keep their booking and pass controls.
  if(!bottom&&nextRole==='student'&&!memberNav())destinations.splice(destinations.indexOf('neighborsNav'),1,'passNav');
  // STUDIO_MEMBER_ONLY_END
  for(const link of links){
   if(link.id==='supportNav')link.classList.toggle('hidden',nextRole==='guest');
   link.toggleAttribute('data-compact-primary',destinations.includes(link.id));
   const selected=link.id===activeId&&!link.hidden&&!link.classList.contains('hidden');
   if(selected&&link.getAttribute('aria-current')!=='page')link.setAttribute('aria-current','page');else if(!selected&&link.hasAttribute('aria-current'))link.removeAttribute('aria-current');
  }
  if(role!==nextRole){
   role=nextRole;
   placeServices();
   const panel=nav.querySelector(':scope > .studio-adaptive-menu');
   panel.removeAttribute('style');
   panel.id='studioHeaderOptions';toggle.setAttribute('aria-controls',panel.id);
   toggle.dataset.menuLabel=role==='student'?'더보기':'메뉴';
   toggle.title=role==='student'?'더보기':normalTitle;
   strip.close();
  }
  // STUDIO_MEMBER_ONLY: the light homepage leaves this out.
  nameLesson();
  // STUDIO_MEMBER_ONLY_END
  placeNotices();
  setAvatar(typeof student==='object'?student?.avatar:null);
  strip.schedule();protect();
 }
 window.StudioCompactNavigation=Object.freeze({sync,setAvatar});
 toggle.hidden=false;
 new MutationObserver(()=>{const expanded=toggle.getAttribute('aria-expanded')==='true';path?.setAttribute('d',expanded?'M6 6l12 12M18 6L6 18':'M4 6h16M4 12h16M4 18h16')}).observe(toggle,{attributes:true,attributeFilter:['aria-expanded']});
 sync(typeof currentStudioView==='string'?currentStudioView:'account');
 // The light homepage appears once its header has settled. The full application shows itself later.
 if(document.body.dataset.lightHome!==undefined){let at=0;const settle=()=>++at<4||at<40&&document.fonts?.status==='loading'?requestAnimationFrame(settle):window.studioShowPage?.();settle()}
})();

// STUDIO_WORKSPACE_TABS
// Keep native disclosure semantics and mount only the open panel above its row.
let activeStudioDropdown=null;
function bindStudioDropdown(details,panel,{align='end',enabled=()=>true,dock=null}={}){
 const summary=details.querySelector(':scope > summary');
 let events=null;
 function cleanup(){
  if(!events)return;
  events.abort();events=null;
  if(activeStudioDropdown===close)activeStudioDropdown=null;
  if(dock){
   panel.classList.remove('above');
   panel.style.removeProperty('--available-height');
   return;
  }
  if(panel.hidePopover&&panel.matches(':popover-open'))panel.hidePopover();
  panel.removeAttribute('popover');
  panel.classList.remove('studio-dropdown-panel');
  for(const prop of ['top','left','max-width','max-height'])panel.style.removeProperty(prop);
 }
 function close(restore=false){
  details.open=false;cleanup();
  if(restore)summary.focus({preventScroll:true});
 }
 function fit(){
  if(!events)return;
  if(!details.open||!details.isConnected||!enabled()){cleanup();return}
  const rect=summary.getBoundingClientRect(),gap=2,edge=6;
  if(!rect.width||rect.bottom<=0||rect.top>=innerHeight){close();return}
  // Viewport rectangles include CSS zoom. Fixed coordinates use the panel's CSS units.
  // offsetWidth is rounded, so a tiny difference is not zoom.
  const zoom=rect.width/summary.offsetWidth,scale=Math.abs(zoom-1)<.02?1:zoom;
  // A reserved scrollbar can narrow the page without narrowing the root's client width.
  const root=document.documentElement,width=Math.min(root.clientWidth,root.scrollWidth)/scale,height=innerHeight/scale;
  const left=rect.left/scale,top=rect.top/scale,bottom=rect.bottom/scale;
  // Source playback must remain anchored under its sticky toolbar. The other
  // menus can also move to a side or use the browser's top layer.
  const gapToEdge=dock?12:gap+edge;
  const inset=dock?parseFloat(getComputedStyle(dock).getPropertyValue('--journal-sticky-top'))||0:0;
  const below=height-bottom-gapToEdge,above=top-inset-gapToEdge,needed=panel.scrollHeight+2;
  const flip=below<needed&&above>below,available=Math.max(0,flip?above:below)+'px';
  if(dock){
   panel.classList.toggle('above',flip);
   panel.style.setProperty('--available-height',available);
   return;
  }
  panel.style.maxWidth=Math.max(0,width-2*edge)+'px';
  const side=panel.offsetWidth+gap;
  if(Math.max(above,below)<needed&&(left>=side+edge||width-rect.right/scale>=side+edge)){
   panel.style.maxHeight=Math.max(0,height-2*edge)+'px';
   panel.style.left=(left>=side+edge?left-side:rect.right/scale+gap)+'px';
   panel.style.top=Math.max(edge,Math.min(top,height-edge-panel.offsetHeight))+'px';
  }else{
   panel.style.maxHeight=available;
   panel.style.top=(flip?top-gap-panel.offsetHeight:bottom+gap)+'px';
   const start=align==='start'?left:rect.right/scale-panel.offsetWidth;
   panel.style.left=Math.max(edge,Math.min(start,width-edge-panel.offsetWidth))+'px';
  }
 }
 function sync(){
  summary.setAttribute('aria-expanded',String(details.open));
  if(!details.open||!details.isConnected||!enabled()){cleanup();return}
  if(events){fit();return}
  activeStudioDropdown?.();activeStudioDropdown=close;
  events=new AbortController();
  const {signal}=events;
  if(!dock){
   panel.classList.add('studio-dropdown-panel');
   if(panel.showPopover){panel.setAttribute('popover','manual');panel.showPopover()}
  }
  function dismiss(event){if(!details.contains(event.target))close()}
  document.addEventListener('pointerdown',dismiss,{signal,capture:true});
  document.addEventListener('focusin',dismiss,{signal,capture:true});
  function escape(event){
   if(event.key==='Escape'&&!event.defaultPrevented){event.preventDefault();close(true)}
  }
  // Handle Escape before a surrounding editor can leave fullscreen.
  details.addEventListener('keydown',escape,{signal});
  document.addEventListener('keydown',escape,{signal});
  // Font-size and other settings can move the anchor without resizing it.
  panel.addEventListener('change',()=>requestAnimationFrame(fit),{signal});
  window.addEventListener('resize',fit,{signal,passive:true});
  document.addEventListener('scroll',event=>{if(!panel.contains(event.target))fit()},{signal,capture:true,passive:true});
  if(typeof ResizeObserver==='function'){
   const observer=new ResizeObserver(fit);
   observer.observe(panel);observer.observe(summary);
   if(dock)observer.observe(dock);
   signal.addEventListener('abort',()=>observer.disconnect(),{once:true});
  }
  fit();
 }
 new MutationObserver(sync).observe(details,{attributes:true,attributeFilter:['open']});
 sync();
 return close;
}

// Static menus use the same positioning as controls created on demand.
for(const panel of document.querySelectorAll('details > [data-studio-dropdown]')){
 bindStudioDropdown(panel.parentElement,panel);
}
// End shared disclosure helper
// Reuse the measured strip for secondary workspace menus. Fixed teacher grids
// and explicitly justified compact strips retain their original destinations.
(()=>{
 const selector='.student-management-tabs,.acct-tabs,.about-tabbar,.withdraw-tabs';
 const installed=new Map();
 function mount(root){
  if(root.matches('#profile .profile-menu,#student .booking-tab-menu')||installed.has(root)||root.hasAttribute('data-adaptive-nav'))return;
  const buttons=root.querySelectorAll(':scope > button');if(buttons.length<2)return;
  const more=studioMoreControl(button('','secondary'),'더보기');root.append(more);
  const strip=installStudioAdaptiveNavigation(root,more,{sources:()=>[...root.querySelectorAll(':scope > button:not(.studio-adaptive-trigger)')],active:el=>el.matches('[aria-selected="true"],[aria-current="page"],[aria-pressed="true"],.active,.selected'),fixedGrid:width=>root.matches('#extras .student-management-tabs')
   ?window.matchMedia('(max-width: 760px)').matches
   :root.hasAttribute('data-adaptive-justify')&&width>=100&&window.matchMedia('(max-width: 760px), (orientation: landscape) and (max-height: 540px) and (max-width: 1100px)').matches});installed.set(root,{strip,more});
 }
 function scan(node){if(node.nodeType!==1||!node.isConnected)return;if(node.matches(selector))mount(node);node.querySelectorAll(selector).forEach(mount)}
 scan(document.body);
 new MutationObserver(records=>{for(const [root,{strip,more}] of installed)if(!root.isConnected){strip.dispose();more.remove();installed.delete(root)}for(const record of records)for(const node of record.addedNodes)if(node.nodeType===1&&!node.closest('.studio-adaptive-menu'))scan(node)}).observe(document.body,{childList:true,subtree:true});
})();
