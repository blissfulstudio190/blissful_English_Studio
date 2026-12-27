// The community has one page frame for members: its title, their photo, 새 일기 and the three services.
// Every community screen draws it, so it never moves when a member goes from one to the other.
const communityServices={
 feed:['Favbread','M5 19v-2c0-4 3-6 7-6s7 2 7 6v2ZM9.5 13.5l1.2 2M13.3 13.5l1.2 2M9 8c-1-1 1-2 0-3M12.5 8c-1-1 1-2 0-3M16 8c-1-1 1-2 0-3'],
 toofish:['Toofish','M3 12c3-5 9-6.5 14-2l4-3v10l-4-3c-5 4.5-11 3-14-2ZM8 11.5v.1'],
 treedays:['Treedays','M12 21v-9M12 15c-5 0-7-2.5-7-7 4.5 0 7 2 7 7Zm0-3c0-5 2.5-8 7-8 0 5-2 8-7 8ZM7 21h10']
};
const communityMember=()=>qaIdentity().startsWith('student:')&&!student?.guest_trial&&!local&&!config.review;
function favbreadMenu({active,go={},composeLabel='새 일기'}){
 const open={
  feed:()=>view('sevenBeatitudes'),toofish:()=>view('dailyBeatitudes'),treedays:openTreedays,
  archive:()=>window.studentJournal?.fromCommunity('archive'),compose:()=>window.studentJournal?.compose(),...go
 };
 const items={},labels=[],composers=[],photos=[];
 const composer=cls=>{
  const add=button('','primary favbread-compose '+cls,()=>open.compose()),text=make('span','',composeLabel);
  add.append(journalReactionIcon('M12 5v14M5 12h14'),text);labels.push(text);composers.push(add);return add;
 };
 // The member's own photo opens their journal, as a profile does in a photo app.
 const me=(cls,text)=>{
  const own=button('','secondary favbread-me-open '+cls,()=>open.archive()),photo=make('span','profile-avatar');
  photo.setAttribute('aria-hidden','true');own.append(photo);if(text)own.append(make('span','','내 일기장'));
  own.setAttribute('aria-label','내 일기장');own.title='내 일기장';photos.push(photo);return own;
 };
 // Phones have the photo and 새 일기 in the title row. Wide screens have them in the menu at the left.
 const top=make('div','favbread-top'),meTop=me('favbread-me-top'),meSide=me('favbread-me-side',true);
 top.append(meTop,composer('favbread-compose-top'));
 const title=make('div','journal-heading favbread-title'),rail=make('div','favbread-rail'),list=make('nav','journal-feed-rail');
 title.append(make('h2','','커뮤니티'),top);list.setAttribute('aria-label','커뮤니티 메뉴');
 for(const [key,[name,path]] of Object.entries(communityServices)){
  const item=button('','secondary journal-feed-menu',()=>open[key]());
  item.append(journalReactionIcon(path),make('span','',name));item.dataset.favbreadMenu=key;item.lang='en';
  items[key]=item;list.append(item);
 }
 rail.append(composer('favbread-compose-side'),list,meSide);
 function current(key){
  for(const [name,item] of Object.entries(items))item.setAttribute('aria-current',name===key?'page':'false');
  for(const own of [meTop,meSide])own.setAttribute('aria-current',key==='archive'?'page':'false');
  for(const add of composers)add.setAttribute('aria-current',key==='compose'?'page':'false');
 }
 function label(text){for(const el of labels)el.textContent=text}
 function paint(){if(typeof paintMyAvatar==='function')for(const photo of photos)paintMyAvatar(photo)}
 current(active);paint();
 return {title,rail,top,current,label,paint};
}

// Treedays is the feed of members' gardens. Where visiting gardens is off, it is the member's own Greenhouse.
function openTreedays(){
 if(config.gardenBrowsing){view('neighborsPage');return}
 view('myLessons',false,{learningTab:'journey'});
 const card=document.getElementById('learningGarden');
 // The page returns to its top first.
 if(card)requestAnimationFrame(()=>requestAnimationFrame(()=>card.scrollIntoView({block:'center',behavior:'instant'})));
}

// Toofish and Treedays keep their own page and take the same frame.
const communityFrames=new Map();
function syncCommunityFrame(){
 const member=communityMember();
 for(const [id,key] of [['dailyBeatitudes','toofish'],['neighborsPage','treedays']]){
  const page=document.getElementById(id);if(!page)continue;
  let frame=communityFrames.get(id);
  if(member&&!frame){frame=favbreadMenu({active:key});communityFrames.set(id,frame);page.prepend(frame.title,frame.rail)}
  if(!frame)continue;
  page.classList.toggle('favbread-shell',member);page.classList.toggle('community-framed',member);
  frame.title.hidden=frame.rail.hidden=!member;
  if(member){frame.paint();frame.label(window.studentJournal?.composeLabel()||'새 일기')}
 }
}

// One month of the member's own journal. A written day opens it, and today without one starts writing.
function favbreadMonth({items,month,today,picked,onMonth,onDay}){
 const host=document.createDocumentFragment(),[year,number]=month.split('-').map(Number),written=new Map();
 for(const item of items)if(item.day.startsWith(month)&&!written.has(item.day))written.set(item.day,item);
 const shift=step=>new Date(Date.UTC(year,number-1+step,1)).toISOString().slice(0,7);
 const head=make('div','journal-month-heading'),count=make('strong','',number+'월에 '+written.size+'일 썼어요'),grid=make('div','journal-month-grid');
 const turn=(text,path,step)=>{const arrow=button('','secondary journal-month-turn',()=>onMonth(shift(step)));arrow.append(journalReactionIcon(path));arrow.setAttribute('aria-label',text);arrow.title=text;return arrow};
 const next=turn('다음 달','M9 5l7 7-7 7',1);next.disabled=month>=today.slice(0,7);
 count.title=studioMonthTitle(year,number-1);
 if(year!==Number(today.slice(0,4)))count.textContent=year+'년 '+count.textContent;
 head.append(count,turn('이전 달','M15 5l-7 7 7 7',-1),next);
 grid.append(studioMonthGrid(year,number-1,(day,date)=>{
  const item=written.get(day);
  if(!item&&day!==today)return make('span','journal-month-day',date);
  const cell=button(date,'secondary journal-month-day',()=>onDay(day)),mood=item?.design?.mood;
  cell.classList.toggle('written',!!item);cell.classList.toggle('today',day===today);
  cell.setAttribute('aria-label',number+'월 '+date+'일 '+(item?'일기 보기':'일기 쓰기'));
  if(item)cell.setAttribute('aria-pressed',String(day===picked));
  if(mood)cell.title=journalMoods[mood]||'';
  return cell;
 }));
 host.append(head,grid);return host;
}
