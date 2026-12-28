/* Private student diary: reuse the existing speech, recording and feedback tools. */
(function(){
 const reader=document.getElementById('studentReaderOpen');
 if(!reader)return;
 const entry=button(studioJournalLabels.learning,'secondary compact-action hidden');entry.hidden=true;
 const journeyTab=document.getElementById('journeyTab'),lessonTabs=document.getElementById('myLessonTabs');
 if(journeyTab&&lessonTabs){
  entry.id='todayBlessingOpen';entry.setAttribute('aria-label',studioJournalLabels.learning);entry.className='hidden';entry.setAttribute('aria-controls','studentJournalPage');
  const art=document.createElementNS('http://www.w3.org/2000/svg','svg');art.setAttribute('viewBox','0 0 24 24');art.setAttribute('aria-hidden','true');art.setAttribute('fill','none');art.setAttribute('stroke','currentColor');art.setAttribute('stroke-width','1.6');art.setAttribute('stroke-linecap','round');art.setAttribute('stroke-linejoin','round');
  const sprout=document.createElementNS('http://www.w3.org/2000/svg','path');sprout.setAttribute('d','M12 21V11M12 14C5 14 3 10 3 5c6 0 9 3 9 9Zm0-3c0-5 3-8 9-8 0 5-3 8-9 8Z');art.append(sprout);
  const label=document.createElement('span');label.textContent=studioJournalLabels.learning;entry.replaceChildren(art,label);
  journeyTab.after(entry);
 }else reader.after(entry);
 const canParticipate=id=>id==='teacher'||id.startsWith('student:');
 const isTeacher=()=>qaIdentity()==='teacher';
 const eligible=()=>!local&&canParticipate(qaIdentity())&&!student?.guest_trial&&!config.review;
 const visibilityLabels=Object.freeze({private:'나만 보기',member_only:'회원만 공개',public:'전체 공개'});
 // Older direct shares retain their real audience until the owner changes it.
 const visibilityLabel=value=>visibilityLabels[value]||visibilityLabels.private;
 const returnLabel=()=>isTeacher()?'일정으로 돌아가기':'나의 학습으로 돌아가기';
 const teacherEntry=document.getElementById('teacherJournalNav');if(teacherEntry)teacherEntry.onclick=()=>{if(isTeacher()&&eligible())view('studentJournalPage')};
 // Version the notice and isolate consent by the signed-in account.
 const JOURNAL_MAX_CHARS=2000;
 const dialog=document.createElement('section');dialog.id='studentJournalPage';dialog.className='hidden';dialog.setAttribute('aria-label','일기');
 (document.querySelector('main.wrap')||reader.closest('section')?.parentElement||document.body).append(dialog);
 let loading=false,wanted='';
 let epoch=0,identity='',items=[],today='',aiAvailable=false,dirty=false,cancelAutosave=()=>{},leaveEditor=null,practiceHeaderObserver=null;
 // In-memory, account-scoped caret metadata only; no draft content or new storage.
 let cursorOwner='',journalCursors=new Map(),rememberCursor=()=>{};
 const entryKey=item=>item.entry_id||item.day;
 // Entries of one day keep the order they were first written in, as the server sends them.
 const journalOrder=(a,b)=>b.day.localeCompare(a.day);
 const lastEdited=(a,b)=>String(b.updated||'').localeCompare(String(a.updated||''));
 const newEntryKey=day=>day+'~'+Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
 function newJournal(day=today){editor(day,newEntryKey(day))}
 function rememberEntry(row){const at=items.findIndex(x=>entryKey(x)===entryKey(row));if(at<0)items.unshift(row);else items[at]=row}
 const node=(tag,text='',cls='')=>make(tag,cls,text);
 const journalViewModes=Object.freeze([['list','목록'],['gallery','갤러리']]);
 const journalWritingModes=Object.freeze({topic:'오늘의 주제',free:'자유 주제'});
 // A topic can be a long paragraph. Its question then stands in as the title, within the title limit.
 const journalTopicTitle=topic=>{
  // The first line of a stored topic is its title; the rest is the body.
  const text=String(topic||'').trim().split('\n')[0].replace(/\s+/g,' ').trim();
  if(text.length<=200)return text;
  const sentences=text.match(/[^.!?]+[.!?]+/g)||[],line=(sentences.find(part=>part.endsWith('?'))||sentences[0]||text).trim();
  return line.length<=200?line:line.slice(0,199).replace(/\s+\S*$/,'')+'…';
 };
 // "December 23, 2026 Reflection", from the date the entry is written for.
 const journalDateTitle=day=>new Intl.DateTimeFormat('en-US',{dateStyle:'long',timeZone:'UTC'}).format(new Date(day+'T00:00:00Z'))+' Reflection';
 function journalCaptionedHeading(title,caption){
  const heading=node('h3',title);
  if(!caption)return heading;
  const row=node('div','','studio-heading-caption');
  row.append(heading,node('p',caption,'tiny'));
  return row;
 }
 const b=(text,fn,cls='secondary')=>button(text,cls,fn);
 function stop(){rememberCursor();rememberCursor=()=>{};window.CSS?.highlights?.delete('journal-correction');for(const name of ['word','gap'])window.CSS?.highlights?.delete('journal-current-'+name);practiceHeaderObserver?.disconnect();practiceHeaderObserver=null;dialog.onkeydown=null;dialog.classList.remove('writing-focus','practice-focus','favbread-shell','favbread-composing');cancelAutosave();cancelAutosave=()=>{};leaveEditor=null;if(typeof disposeInlineStudy==='function')disposeInlineStudy(dialog);window.speechSynthesis?.cancel();for(const player of dialog.querySelectorAll('.journal-apple-attachment'))player.dispatchEvent(new Event('journal-stop'));for(const audio of dialog.querySelectorAll('audio')){audio.pause();audio.removeAttribute('src');audio.load()}}
 function clear(){epoch++;loading=false;stop();dialog.replaceChildren();items=[];aiAvailable=false;dirty=false}
 function activePage(){return currentStudioView==='studentJournalPage'&&!dialog.classList.contains('hidden')}
 function current(e){return e===epoch&&activePage()&&eligible()&&identity===qaIdentity()}
 async function call(data,onText){return studioJsonRequest('student/diary',data,undefined,{onText,noStore:true,failureMessage:'일기를 불러오지 못했습니다.'})}
 function sync(){topicManager?.sync();const valid=eligible();if(cursorOwner&&cursorOwner!==qaIdentity()){journalCursors.clear();cursorOwner=''}entry.hidden=!valid||isTeacher();entry.classList.toggle('hidden',!valid||isTeacher());if(journeyTab&&lessonTabs)lessonTabs.classList.toggle('has-blessing-shortcut',valid&&!isTeacher());if(identity&&(!valid||identity!==qaIdentity()||!activePage())){clear();identity='';dialog.classList.add('hidden')}}
 const observer=new MutationObserver(sync);observer.observe(reader,{attributes:true,attributeFilter:['hidden','class']});
 const learning=document.getElementById('myLessons');if(learning)observer.observe(learning,{attributes:true,attributeFilter:['class','hidden']});
 function closePage(){view(isTeacher()?'teacher':'myLessons')}
 let leaving=false,allowLeave=false;
 function beforeLeave(next,cancel){
  if(allowLeave||!identity||!eligible()||identity!==qaIdentity()||!leaveEditor)return false;
  if(leaving)return true;
  leaving=true;
  Promise.resolve(leaveEditor(()=>{allowLeave=true;try{next()}finally{allowLeave=false}})).then(ok=>{if(!ok)cancel?.()}).catch(()=>cancel?.()).finally(()=>{leaving=false});
  return true;
 }
 window.addEventListener('beforeunload',e=>{if(dirty&&activePage()){e.preventDefault();e.returnValue=''}});
 function loadTopic(day){
  return studioJsonRequest('student/diary/topic?day='+encodeURIComponent(day),undefined,undefined,{noStore:true});
 }
 async function openPage(pane='diary'){
  if(!eligible()||!activePage()||identity===qaIdentity())return;
  clear();identity=qaIdentity();
  if(cursorOwner!==identity){journalCursors.clear();cursorOwner=identity}
  const e=epoch;
  if(social())favbreadShell(pane==='archive'||pane?.mode==='archive'?'archive':'compose',next=>next());
  loading=true;wanted='';dialog.append(node('p','불러오는 중…'));
  try{
   const guided=pane?.mode==='topic';
   const [data,initialReading]=await Promise.all([call(),guided&&pane.day?loadTopic(pane.day):null]);
   if(!current(e))return;
   // A restored history entry carries just the mode. Resolve today on the server.
   const reading=guided&&!pane.day?await loadTopic(data.today):initialReading;
   if(!current(e))return;
   items=data.items;today=data.today;aiAvailable=data.ai_enabled===true;loading=false;
   if(wanted){journal();return}
   if(guided||pane?.mode==='free'){
    if(guided&&((pane.day&&pane.day!==today)||reading?.topic?.day!==today||!reading.topic.topic?.trim())){
     throw Error('오늘의 주제가 변경됐어요. My Progress에서 다시 확인해 주세요.');
    }
    const draft=items.find(item=>item.day===today&&item.completed===false&&item.visibility==='private'&&
      !!item.free_topic===(pane.mode==='free')&&item.original.trim());
    editor(today,draft?entryKey(draft):newEntryKey(today),false,false,pane.mode,reading?.topic);
   }else if(typeof pane==='string'&&(pane.startsWith('entry:')||pane.startsWith('community-entry:')||pane.startsWith('resume-entry:'))){
    const fromCommunity=pane.startsWith('community-entry:'),key=pane.slice(pane.indexOf(':')+1);
    const found=items.find(r=>entryKey(r)===key);
    if(found)editor(found.day,entryKey(found),fromCommunity,pane.startsWith('resume-entry:'));
    else journal();
   }else if(pane==='archive'||pane?.mode==='archive'){pickedDay=pane.day||'';journal()}
   else if(pane==='new')newJournal(today);
   else if(pane==='resume'){
    const recent=items.slice().sort((a,b)=>String(b.updated||b.day).localeCompare(String(a.updated||a.day)))[0];
    editor(recent?.day||today,recent?entryKey(recent):undefined);
   }else editor(today);
  }catch(err){if(current(e)){
   loading=false;
   const error=node('p',err.message);error.setAttribute('role','alert');dialog.replaceChildren(error);
   dialog.append(b(returnLabel(),closePage));
  }}
 }
  window.studentJournal={open:openPage,fromCommunity:pane=>openJournal(pane),compose:()=>compose(openJournal),composeLabel:()=>composeLabel(),sync,beforeLeave,close(){clear();identity='';dialog.classList.add('hidden')}};
 entry.onclick=()=>{if(eligible())view('studentJournalPage')};
 const {appendPicture,renderIllustrated,renderSharedEntry,pictureField,diaryRichPicture}=StudioJournalEditor;
 // A small tinted tile holds the icon, so only the icon carries color.
 function iconTile(icon,tint){
  const tile=node('span','','journal-button-icon');tile.dataset.actionIcon=icon;tile.setAttribute('aria-hidden','true');
  tile.style.setProperty('--tile','var(--studio-tint-'+tint+')');tile.style.setProperty('--tile-ink','var(--studio-tint-'+tint+'-ink)');
  return tile;
 }
 function newDiaryButton(run){const add=b('새 일기',run,'primary');add.prepend(iconTile('plus','lavender'));return add}
 function blessingTabs(active,leave){
  const tabs=node('nav','','blessing-subnav');tabs.setAttribute('aria-label','일기 메뉴');
  // The third tab opens whatever the Favbread menu opens, so both always lead to the same place.
  const shared=document.getElementById('favbreadNav');
  const destinations=[['diary','일기 쓰기','edit','peach'],['archive','내 일기장','book','sky']];
  if(shared)destinations.push(['shared','공유 일기장','journal-shared','rose']);
  for(const [key,label,icon,tint] of destinations){
   const name=key==='shared'?'Favbread':studioJournalLabels[key];
   const button=b('',()=>{
    if(active===key)return;
    leave(()=>{
     if(key==='shared')shared.click();
     else if(key==='archive')journal();
     else editor(today);
    });
   });
   button.append(iconTile(icon,tint),node('span',name,'journal-tab-name'),node('span',label,'journal-tab-label'));
   button.setAttribute('aria-label',name+' '+label);
   button.setAttribute('aria-current',key===active?'page':'false');
   tabs.append(button);
  }
  return tabs;
 }
 // Keep native date entry and the platform picker. Display the same ISO value
 // as the archive and feed when the field isn't being edited.
 function journalDate(input,placeholder=''){
  const wrapper=node('span','','journal-date-picker'),display=node('span');
  display.setAttribute('aria-hidden','true');
  const sync=()=>{display.textContent=input.value||placeholder};
  input.addEventListener('input',sync);input.addEventListener('change',sync);
  wrapper.append(input,display);sync();
  return {wrapper,sync};
 }
 function journalHeading(pane,leave){
  const editing=pane==='diary';
  if(social()){
   favbreadShell(editing?'compose':'archive',leave);
   const header=node('div','','journal-heading month diary-editor-heading favbread-compose-heading'),actions=node('div','','journal-heading-actions diary-date-row');
   if(editing)dialog.append(header);
   return {header,actions};
  }
  const header=node('div','',editing?'journal-heading month diary-editor-heading':'journal-heading journal-archive-heading');
  const actions=node('div','',editing?'journal-heading-actions diary-date-row':'journal-heading-actions');
  const heading=node('div','','community-page-heading');
  heading.append(node('h2',studioJournalLabels[pane]),node('span',editing?'일상과 생각을 영어로':'일기 모음','community-intro'));
  header.append(heading,actions);
  dialog.append(blessingTabs(pane,leave),header);
  return {header,actions};
 }
 // Members write and look back inside Favbread, under the same menu as the shared feed.
 const social=()=>!!document.getElementById('favbreadNav')&&eligible()&&!isTeacher();
 let openDraft=null;
 function openJournal(pane){view('studentJournalPage',false,{journalPane:pane})}
 const draftHere=()=>openDraft?.owner===qaIdentity()?openDraft.key:'';
 // A new entry, or the one left unfinished a moment ago.
 function compose(open){const key=draftHere();open(key?'entry:'+key:'new')}
 const composeLabel=()=>draftHere()?'이어 쓰기':'새 일기';
 // The menu stays where it is in the feed. Only the part below it changes.
 function favbreadShell(active,leave){
  const go={
   feed:()=>window.studioSevenBeatitudes?view('sevenBeatitudes'):openFavbread(),
   // A press while the entries are still loading waits for them.
   archive:()=>{if(loading){wanted='archive';menu.current(wanted)}else journal()},
   compose:()=>loading||compose(pane=>pane==='new'?newJournal(today):editor(items.find(x=>entryKey(x)===draftHere())?.day||today,draftHere()))
  };
  const away=(key,run)=>()=>{if(key!==active)leave(run)};
  const menu=favbreadMenu({active,composeLabel:composeLabel(),go:{
   feed:away('feed',go.feed),archive:away('archive',go.archive),compose:away('compose',go.compose),
   toofish:away('toofish',()=>view('dailyBeatitudes')),treedays:away('treedays',openTreedays)
  }});
  dialog.classList.add('favbread-shell');
  dialog.append(menu.title,menu.rail);
 }
 const openFavbread=()=>window.studioSevenBeatitudes?window.studioSevenBeatitudes.openBoard():view('sevenBeatitudes');
 let pickedDay='';
 function journalMatches(x,terms){
  const content=[x.day,x.topic_title,x.custom_title,x.original,x.corrected,x.design?.mood,journalMoods[x.design?.mood],journalMoodAliases[x.design?.mood]]
   .filter(Boolean).join(' ').normalize('NFKC').toLocaleLowerCase();
  return terms.every(term=>content.includes(term));
 }
 function journal(){
  stop();const e=++epoch;dirty=false;dialog.replaceChildren();
  if(social()){myJournal(e);return}
  const {actions:headingActions}=journalHeading('archive',next=>next());
  const month=node('select');month.setAttribute('aria-label','일기 작성 연월');const all=node('option','전체 기간');all.value='';month.append(all);
  for(const m of [...new Set(items.map(x=>x.day.slice(0,7)))].sort().reverse()){const o=node('option',studioMonthLabel(m));o.value=m;month.append(o)}
  month.className='journal-month-filter';month.hidden=!items.length;
  headingActions.append(month,newDiaryButton(()=>newJournal()));
  const list=node('div','','journal-list'),pager=node('div','','board-actions'),search=node('input');
  search.type='search';search.className='journal-search';search.placeholder='일기 검색';search.title='내용, 주제, 기분, 날짜 검색';
  search.setAttribute('aria-label','일기 검색');search.autocomplete='off';search.maxLength=200;
  const tools=node('div','','journal-archive-tools'),modes=node('div','','journal-modes'),summary=node('div','','journal-summary');
  modes.setAttribute('role','group');modes.setAttribute('aria-label','일기 보기 방식');
  // The member's own page of a photo feed: photo, name and counts, then every entry as a post.
  const profile=node('div','','journal-profile'),about=node('div','','journal-profile-about'),myName=journalMemberName();
  about.append(node('strong',myName),summary);profile.append(journalMemberPhoto(node),about);
  if(items.length){tools.append(profile,search,modes);dialog.append(tools)}
  dialog.append(list,pager);
  let page=1,mode='gallery';
  for(const [id,name] of journalViewModes){
   const button=b(name,()=>{mode=id;reset()});
   button.dataset.mode=id;modes.append(button);
  }
  function paint(){
   for(const el of modes.children)el.setAttribute('aria-pressed',String(el.dataset.mode===mode));
   const selected=month.value||today.slice(0,7);
   summary.replaceChildren(journalSummary(node,items,selected));
   const memories=items.filter(x=>x.day<today&&x.day.slice(5)===today.slice(5)).sort(journalOrder);
   if(memories.length){
    const past=node('details');past.append(node('summary','지난 오늘 · '+memories.length+'편'));
    for(const item of memories)past.append(b(item.day+' · '+(item.topic_title||item.original.slice(0,45)),()=>editor(item.day,entryKey(item))));
    summary.append(past);
   }
   list.classList.toggle('journal-gallery',mode==='gallery');
   list.replaceChildren();pager.replaceChildren();
   const terms=search.value.normalize('NFKC').toLocaleLowerCase().trim().split(/\s+/).filter(Boolean);
   const filtered=items.filter(x=>(!month.value||x.day.startsWith(month.value))&&journalMatches(x,terms)).sort(journalOrder);
   if(!filtered.length){list.append(node('p',terms.length?'검색 결과가 없어요.':month.value?'선택한 월에 저장된 일기가 없어요.':'아직 저장된 일기가 없어요.','tiny'));return}
   const batch=studioListPage(filtered,page,6);
   page=batch.page;
   for(const item of batch.items){
    const {row,text}=journalPost(item,e,myName);
    list.append(row);
    journalReading(node,b,text,{gallery:mode==='gallery'});
   }
   studioPager(pager,batch,n=>{page=n;paint()},'journal');
  }
  function reset(){page=1;paint()}
  month.onchange=reset;search.oninput=reset;paint();
 }
 // The comments themselves open with the shared entry.
 async function openShared(post,e){
  if(!window.studioSevenBeatitudes)await ensureStudioScripts(null,true);
  if(current(e))window.studioSevenBeatitudes.openPost(post,true);
 }
 function journalPost(item,e,myName){
  // A post: who and when, the page, hearts, then its title. The first line and the title open
  // the entry for editing. The writing is read right here.
  const row=node('article','','journal-row journal-card');
  const edit=()=>{if(current(e))editor(item.day,entryKey(item))};
  const heading=b('',edit,'journal-card-heading'),caption=b('',edit,'journal-card-caption'),byline=node('span','','journal-card-byline'),meta=node('span','','journal-card-meta');
  const date=node('time',item.day,'journal-entry-date');date.dateTime=item.day;
  const topic=node('span',item.topic_title||studioJournalLabels.diary,'journal-topic journal-entry-topic');topic.title=topic.textContent;
  topic.classList.toggle('journal-topic-title',!!item.topic_title&&!item.custom_title&&!item.free_topic);
  const vis=node('span',visibilityLabel(item.visibility),'journal-visibility');
  const body=node('div','','journal-card-body'),mood=journalMoodBadge(item.design?.mood);
  const text=journalOriginal(node,item);
  journalCardPage(text);body.append(text);
  byline.append(journalMemberPhoto(node),node('strong',myName));meta.append(byline,date);
  if(mood)meta.append(mood);
  meta.append(vis,journalEditMark());heading.title=caption.title='일기 수정';heading.append(meta);caption.append(topic);
  row.append(heading,caption,body,journalFullView(node,b,{title:topic.textContent,meta:item.day,render:host=>host.append(journalOriginal(node,item))}));
  if(item.post_key){
   const received=b('',()=>{if(current(e))void openShared(item.post_key,e)},'journal-row-reactions');
   received.setAttribute('aria-label','하트 '+(item.likes||0)+'개, 댓글 '+(item.comments||0)+'개 보기');
   received.append(journalReactionIcon(journalReactionPaths.like),node('span',String(item.likes||0)),journalReactionIcon(journalReactionPaths.comment),node('span',String(item.comments||0)));
   body.append(received);
  }
  return {row,text};
 }
 // 내 일기장: a month to press a day in, then every entry as two lines that open into its page.
 function myJournal(e){
  journalHeading('archive',next=>next());
  const wrap=node('div','','journal-mine'),side=node('div','','journal-mine-side'),main=node('div','','journal-mine-main');
  const profile=node('div','','journal-profile'),about=node('div','','journal-profile-about'),people=node('div','','journal-profile-people'),myName=journalMemberName();
  const person=(label,key)=>{const link=b(label,()=>window.studioFriends?.openTab(key),'secondary');link.lang='en';return link};
  people.append(person('Followers','followers'),person('Following','following'),b('메시지',()=>window.studioFriends?.openTab('messages'),'secondary favbread-messages'));
  about.append(node('strong',myName),people);profile.append(journalMemberPhoto(node),about);
  const month=node('div','','journal-month'),search=node('input'),head=node('div','','journal-mine-heading'),title=node('h3'),list=node('div','','journal-list journal-gallery journal-brief-list'),pager=node('div','','board-actions');
  search.type='search';search.className='journal-search';search.placeholder='일기 검색';search.title='내용, 주제, 기분, 날짜 검색';
  search.setAttribute('aria-label','일기 검색');search.autocomplete='off';search.maxLength=200;search.hidden=!items.length;
  let shown=(pickedDay||today).slice(0,7),day=pickedDay,only='',page=1;pickedDay='';
  const all=b('전체 보기',()=>{day=only=search.value='';paint()});
  head.append(title,all);side.append(profile,month);main.append(search,head,list,pager);wrap.append(side,main);dialog.append(wrap);
  function brief(item){
   const line=b('',open,'journal-brief'),meta=node('span','','journal-brief-meta'),date=node('time',Number(item.day.slice(5,7))+'월 '+Number(item.day.slice(8,10))+'일');
   date.dateTime=date.title=item.day;if(item.day.slice(0,4)!==today.slice(0,4))date.textContent=item.day.slice(0,4)+'년 '+date.textContent;
   meta.append(date);const mood=journalMoodBadge(item.design?.mood);if(mood)meta.append(mood);
   meta.append(node('span',item.completed===false?'작성 중':visibilityLabel(item.visibility),'journal-visibility'));
   line.append(meta,node('span',item.original.replace(/\s+/g,' ').trim(),'journal-brief-text'));line.setAttribute('aria-expanded','false');
   // The entry opens where it is and folds back to its two lines.
   function open(){
    if(!current(e))return;
    if(item.completed===false){editor(item.day,entryKey(item));return}
    const {row,text}=journalPost(item,e,myName),fold=b('접기',()=>{row.replaceWith(line);line.focus({preventScroll:true});if(line.getBoundingClientRect().top<0)line.scrollIntoView({block:'center',behavior:'instant'})},'secondary journal-brief-fold');
    fold.setAttribute('aria-expanded','true');row.append(fold);line.replaceWith(row);journalReading(node,b,text,{gallery:true});
    if(document.activeElement===document.body)fold.focus({preventScroll:true});
   }
   return {line,open};
  }
  function paint(){
   month.replaceChildren(favbreadMonth({items,month:shown,today,picked:day,
    onMonth:next=>{shown=only=next;day='';page=1;paint()},
    onDay:chosen=>{if(!current(e))return;if(items.some(x=>x.day===chosen)){day=day===chosen?'':chosen;page=1;paint()}else newJournal(chosen)}}));
   const terms=search.value.normalize('NFKC').toLocaleLowerCase().trim().split(/\s+/).filter(Boolean);
   const found=items.filter(x=>journalMatches(x,terms)&&(terms.length||(!day||x.day===day)&&(!only||x.day.startsWith(only)))).sort(journalOrder);
   title.textContent=terms.length?'검색 결과 '+found.length:day?Number(day.slice(5,7))+'월 '+Number(day.slice(8,10))+'일':only?studioMonthLabel(only):'지난 일기';
   all.hidden=!terms.length&&!day&&!only;list.replaceChildren();pager.replaceChildren();
   if(!found.length){list.append(node('p',terms.length?'검색 결과가 없어요.':only?'이 달에 쓴 일기가 없어요.':'아직 쓴 일기가 없어요.','tiny'));return}
   const batch=studioListPage(found,page,10);page=batch.page;
   const rows=batch.items.map(brief);for(const row of rows)list.append(row.line);
   if(day&&!terms.length)for(const row of rows)row.open();
   studioPager(pager,batch,n=>{page=n;paint()},'journal');
  }
  search.oninput=()=>{page=1;paint()};paint();
 }
 function savedRecordings(day,entryId,e,parent,initialCount=0){
  const section=node('section','','diary-saved-recordings'),header=node('div','','diary-recordings-header'),label=node('span','지난 녹음 ('+initialCount+')'),list=node('div','','diary-recordings-list'),status=node('p','','tiny');
  section.dataset.entryId=entryId;list.hidden=true;const play=b('▶',()=>{if(play.disabled)return;list.hidden=!list.hidden;play.setAttribute('aria-expanded',String(!list.hidden));if(list.hidden)for(const a of list.querySelectorAll('audio'))a.pause()},'secondary diary-recordings-play');
  header.hidden=!initialCount;play.title='저장된 녹음 목록';play.setAttribute('aria-label','저장된 녹음 목록');play.setAttribute('aria-expanded','false');header.append(play,label);section.append(header,list,status);parent.append(section);let requestId=0;
  function render(rows){
   if(!current(e)||!Array.isArray(rows))return;
   for(const a of list.querySelectorAll('audio')){a.pause();a.removeAttribute('src');a.load()}list.replaceChildren();status.textContent='';
   label.textContent='지난 녹음 ('+rows.length+')';header.hidden=!rows.length;
   if(!rows.length){list.hidden=true;play.setAttribute('aria-expanded','false')}
   const item=items.find(x=>entryKey(x)===entryId);if(item)item.recording_count=rows.length;
   for(const item of rows){const line=node('div','','diary-recording-item');line.append(node('p',item.reference,'tiny'),node('p',item.created.replace('T',' ').slice(0,16),'tiny'));const audio=node('audio');audio.controls=true;audio.preload='none';audio.src=window.studioSampleSession?item.audio_url:'/api/student/diary/recordings/audio?id='+encodeURIComponent(item.id);audio.addEventListener('play',()=>{for(const other of list.querySelectorAll('audio'))if(other!==audio)other.pause()});line.append(audio,b('삭제',()=>{if(confirm('녹음을 삭제할까요?'))load({action:'delete',id:item.id})}));list.append(line)}
  }
  async function load(data){
   if(!current(e))return;const token=++requestId;
   try{const d=await studioJsonRequest('student/diary/recordings?day='+encodeURIComponent(day)+'&entry_id='+encodeURIComponent(entryId),data?{day,entry_id:entryId,...data}:undefined,undefined,{noStore:true,failureMessage:'녹음을 불러오지 못했어요.'});if(current(e)&&token===requestId)render(d.items)}
   catch(err){if(current(e)&&token===requestId)status.textContent=err.message||'녹음을 불러오지 못했어요.'}
  }
  section.addEventListener('diary-recordings-changed',event=>{if((event.detail?.entry_id||event.detail?.day)===entryId&&current(e)){requestId++;render(event.detail.items)}});
  load();return section;
 }
 function editor(day,entryId,fromCommunity=false,resumeReading=false,mode='',approvedTopic=null){
  stop();const e=++epoch;dirty=false;dialog.replaceChildren();
  // The list may be scrolled far down. Every entry opens at its title, not at the tools below it.
  if(!resumeReading)requestAnimationFrame(()=>{if(current(e))window.scrollTo({top:0,behavior:'instant'})});
  let row=entryId?items.find(x=>entryKey(x)===entryId):items.filter(x=>x.day===day).sort(lastEdited)[0];
  entryId=entryId||(row?entryKey(row):newEntryKey(day));
  const cursorKey=entryId,initialCursor=cursorOwner===identity?journalCursors.get(cursorKey):null;
  const inFavbread=social();
  const {header:composeHeading,actions:nav}=journalHeading('diary',next=>leave(next));
  if(inFavbread)dialog.classList.add('favbread-composing');
  const focus=b('집중 모드',()=>{
   const on=dialog.classList.toggle('writing-focus');
   paintStudyFocusButton(focus,on,'집중 모드','집중 모드 끝내기');
   if(on){
    practiceControls.close();
    switchVersion('original');decorations.music.pause();
    if(typeof suspendInlineStudy==='function')suspendInlineStudy();
    picture.readingRoots[0].focus();
   }
   placePracticeSource();window.scrollTo(0,0);
  });
  paintStudyFocusButton(focus,false);
  const date=node('input');date.type='date';date.max=today;date.value=day;date.setAttribute('aria-label','일기 날짜');
  const dayField=journalDate(date);
  const restoreDay=()=>{date.value=day;dayField.sync()};
  date.onchange=()=>{
   const chosen=date.value;
   if(chosen&&chosen!==day&&date.validity.valid)leave(()=>editor(chosen)).then(ok=>{if(!ok&&current(e))restoreDay()});
   else restoreDay();
  };
  const newButton=newDiaryButton(()=>leave(()=>newJournal(day)));
  focus.classList.add('journal-writing-focus');
  nav.append(dayField.wrapper);
  // Date and full screen stay in the heading, as on every other page.
  if(inFavbread)composeHeading.append(nav);else nav.append(newButton);
  nav.after(focus);
  const guided=mode==='topic';
  const topicBox=node('details','','card diary-topic-box');topicBox.setAttribute('aria-label','오늘의 글쓰기 주제');topicBox.hidden=true;
  // The topic sits beside the paper on wide screens and above it on phones. The writing choice stays above the paper.
  const guide=node('div','','diary-writing-guide');guide.append(topicBox);dialog.append(guide);
  // Keep a draft in its original writing mode even when resumed from the archive.
  const draftMode=mode||(row?.completed===false?(row.free_topic?'free':'topic'):'');
  const finished=!!row&&row.completed!==false,keepsTopicTitle=finished&&!row.custom_title;
  let writingMode=draftMode,topicTitle='',defaultTitle='',filledTitle='',ownTitle='';
  function freeTopic(){return finished?!!row.free_topic:writingMode!=='topic'}
  // A finished entry keeps its saved title. Only a new entry or a draft offers the choice.
  const writingModes=node('div','','journal-modes journal-writing-modes');
  writingModes.setAttribute('role','group');writingModes.setAttribute('aria-label','일기 작성 방식');writingModes.hidden=finished;
  for(const [id,label] of Object.entries(journalWritingModes)){
   const choice=b(label,()=>chooseWriting(id));choice.dataset.mode=id;writingModes.append(choice);
  }
  // The topic shows only while writing on it, or on an entry written on it. It steps aside for a correction.
  let topicLoaded=false,reviewing=false;
  function paintWriting(){
   topicBox.hidden=reviewing||!topicTitle||freeTopic();
   writingModes.hidden=finished||reviewing||topicLoaded&&!topicTitle;
   // Keep their place while the topic loads, so the page doesn't jump on a day that has one.
   writingModes.style.visibility=topicLoaded?'':'hidden';
   for(const choice of writingModes.children){
    choice.setAttribute('aria-pressed',String((choice.dataset.mode==='topic')===(writingMode==='topic')));
   }
  }
  function chooseWriting(id){
   if(busy||writingMode===id)return;
   writingMode=id;
   if(id==='free')topicBox.open=false;
   const title=titleField.value.trim();
   if(id==='topic'){ownTitle=title;titleField.value=filledTitle=defaultTitle}
   else if(title===filledTitle){titleField.value=ownTitle;filledTitle=''}
   paintWriting();changed();
  }
  function showTopic(t){
   if(!current(e))return;
   topicLoaded=true;topicTitle=journalTopicTitle(t?.topic);
   if(topicTitle)renderJournalPrompt(topicBox,t);
   // The example sentence starts the title. A devotional's example is its reading, so the question stays.
   defaultTitle=topicTitle&&!t.reflection&&journalTopicTitle(t.example)||topicTitle;
   // Opened from the daily topic: fill in the title only, never the writing.
   if(guided&&!row&&!titleField.value)titleField.value=filledTitle=defaultTitle;
   paintWriting();
  }
  const titleField=node('textarea'),titleLine=node('div','','diary-title-field');
  titleField.rows=1;titleField.maxLength=200;titleField.value=row?.custom_title||'';
  titleField.setAttribute('aria-label','Title (Topic)');
  titleField.onkeydown=event=>{if(event.key==='Enter'&&!event.isComposing)event.preventDefault()};
  titleLine.append(titleField);guide.after(writingModes);paintWriting();
  if(guided)showTopic(approvedTopic);
  else loadTopic(day).then(({topic})=>showTopic(topic)).catch(()=>showTopic(null));
  const input=node('textarea');input.rows=4;input.maxLength=JOURNAL_MAX_CHARS;input.value=row?.original||'';input.placeholder='';input.setAttribute('aria-label','영어 일기');
  let scope=Object.hasOwn(visibilityLabels,row?.visibility)?row.visibility:'private',displayName='',consentedClip='',nameRequest=null;
  const visLabel=node('section','','diary-publish-panel journal-inline-publish'),settings=node('div','','diary-publish-settings');
  const scopeOptions=node('select'),visibilityNote=node('p');
  visLabel.setAttribute('aria-label','공개 설정');
  scopeOptions.setAttribute('aria-label','공개 범위');
  scopeOptions.dataset.menuIcons='lock people globe';scopeOptions.dataset.menuSide='top';
  visibilityNote.id='journalVisibilityNote';
  scopeOptions.setAttribute('aria-describedby',visibilityNote.id);
  for(const [value,label] of Object.entries(visibilityLabels))scopeOptions.add(new Option(label,value));
  scopeOptions.value=scope;
  scopeOptions.onchange=()=>{
   scope=scopeOptions.value;
   includeMusic.checked=false;consentedClip='';
   updateVisibility();paint();if(scope!=='private')void loadDisplayName();
  };
  const musicConsent=node('label','','diary-music-consent'),includeMusic=node('input'),musicLabel=node('span');
  includeMusic.type='checkbox';musicConsent.append(includeMusic,musicLabel);
  // Native focus can scroll the page between pointer-down and pointer-up on narrow
  // screens, losing the checkbox click. Keep the native click/keyboard toggle.
  includeMusic.addEventListener('mousedown',event=>{
   if(event.button!==0)return;
   event.preventDefault();
  });
  includeMusic.addEventListener('click',()=>includeMusic.focus({preventScroll:true}));
  includeMusic.onchange=()=>{consentedClip=includeMusic.checked?JSON.stringify(decorations.music.selection):'';updatePublishAction()};
  const audience=node('details','','journal-audience'),previewContent=node('div','','journal-audience-content'),privacy=node('p','','tiny');
  audience.append(node('summary','공개 미리보기'),previewContent);audience.addEventListener('toggle',()=>{if(audience.open)paintPreview()});
  const publishError=node('p','','message');
  publishError.setAttribute('role','alert');
  settings.append(visibilityNote,musicConsent,privacy);
  visLabel.append(settings);

  function sharedDesign(){
   if(scope==='private')return;
   const design=decorations.dirty?decorations.design():row?.design;if(!design)return;
   const fields=['layout','font','ratio','photo','align','zoom','x','y','mood'];
   return Object.fromEntries(fields.filter(key=>key in design).map(key=>[key,design[key]]));
  }
  function updatePublishAction(){
   publish.textContent=scope==='private'?'저장':'게시하기';
  }
  async function loadDisplayName(){
   if(displayName||!current(e))return;
   if(nameRequest)return nameRequest;
   nameRequest=(async()=>{
    try{const result=await call({action:'preview',day,entry_id:entryId});if(current(e)){if(!result.display_name)throw Error('Missing display name');displayName=result.display_name;publishError.textContent='';if(audience.open)paintPreview()}}
    catch{if(current(e))publishError.textContent='표시 이름을 확인하지 못했어요. 다시 시도해 주세요.'}
   })();
   try{await nameRequest}finally{nameRequest=null}
  }
  function updateVisibility(){
   scopeOptions.value=scope;updatePublishAction();
   const track=journalSong(decorations.music.selection.track);
   musicConsent.hidden=scope==='private'||!track;
   if(includeMusic.checked&&consentedClip!==JSON.stringify(decorations.music.selection))includeMusic.checked=false;
   if(track){
    musicLabel.replaceChildren(node('strong','음악도 함께 공개'),node('span',track.title));
    includeMusic.setAttribute('aria-label','음악도 함께 공개 · '+track.title);
   }
   const shared=sharedDesign()?.mood?'글, 사진, 스티커, 테두리, 기분과 표시 이름':'글, 사진, 스티커, 테두리와 표시 이름';
   const audienceText=scope==='member_only'?'로그인한 회원만':'비회원도';
   visibilityNote.textContent=scope==='private'?'':shared+'은 '+audienceText+' 볼 수 있어요.';
   privacy.hidden=audience.hidden=scope==='private';
   privacy.textContent='녹음과 학습 피드백은 공유되지 않아요.';
   visLabel.hidden=scope==='private';
   if(audience.open&&!audience.hidden)paintPreview();
  }
  function paintPreview(){
   if(!current(e)||audience.hidden||!audience.open)return;
   previewContent.replaceChildren();
   if(!displayName){void loadDisplayName();return}
   const meta=node('div','','journal-preview-heading');
   const design=sharedDesign();
   const title=node('strong',titleField.value.trim()||row?.topic_title||studioJournalLabels.diary);
   appendJournalMood(title,design);
   meta.append(title,node('span',displayName+' · '+day,'tiny'));
   previewContent.append(meta);
   renderSharedEntry(previewContent,{...row,original:picture.text,corrected:picture.text,image_url:picture.legacyImage?.src,image_position:picture.position,card_design:design,journal_rich:picture.rich});
  }
  const picture=diaryRichPicture(input,row,()=>changed(),()=>current(e));
  const decorations=journalDecorations({node,b,picker:picture.picker,initial:row?.design,changed,active:()=>current(e),applySet:picture.applySet,
   readText:()=>picture.text});
  const mediaTools=node('div','','journal-media-tools');
  mediaTools.setAttribute('role','group');mediaTools.setAttribute('aria-label','일기 첨부 및 꾸미기');
  const attachments=node('div','','journal-attachments');
  const dictionary=b('',()=>{
   // Look up the selected words, in the entry or its corrected version.
   const chosen=getSelection(),inside=chosen?.rangeCount&&dialog.contains(chosen.anchorNode);
   openStudioDictionary(inside?chosen.toString():'',{anchor:inside?chosen.getRangeAt(0).cloneRange():null,origin:notebookOrigin('journal')});
  });
  journalMediaLabel(dictionary,'dictionary','사전');dictionary.title='사전';
  dictionary.onmousedown=event=>event.preventDefault();
  attachments.append(picture.choose,decorations.music.toggle,decorations.toggle,dictionary);
  mediaTools.append(decorations.mood,attachments);
  const status=node('p','','message diary-save-status');status.setAttribute('role','status');
  const wordCount=node('span','','tiny journal-word-count'),visibilityState=node('span','','tiny journal-current-visibility');
  const editorMeta=node('div','','journal-editor-meta');editorMeta.append(wordCount,status,visibilityState);
  const corrected=node('div','','learning-passage diary-corrected-card');corrected.append(node('h3','After Edit'));const correctedText=node('div');corrected.append(correctedText);
  const versions=node('div','','journal-switch'),comparison=node('div','','journal-comparison'),compareTexts=node('div','','journal-compare-texts');comparison.append(compareTexts);
  function markedText(text,ranges,tag,cls=''){
   const line=node('span','',cls);
   let pos=0;
   for(const {start,end} of ranges){
    line.append(text.slice(pos,start),node(tag,text.slice(start,end)));
    pos=end;
   }
   line.append(text.slice(pos));
   return line;
  }
  function comparisonTitle(word){
   const title=node('h3');
   title.append(node('span',word,'journal-compare-word'));
   return title;
  }
  function comparePane(word,cls){
   const pane=node('section','',cls),line=node('span','','journal-diff');
   pane.append(comparisonTitle(word),line);compareTexts.append(pane);
   return {pane,line};
  }
  const beforePane=comparePane('Before','journal-compare-original'),afterPane=comparePane('After','journal-compare-changes');
  let version='original',editingBefore=false,comparedText=null,appliedMark=null;
  // The correction being worked through. Saving an edited entry clears the entry's own
  // correction, so this copy is stored with it and is still there after leaving.
  let compared=row?.comparison?{...row.comparison,kept:new Set(row.comparison.kept)}:null;
  let keptSaved=JSON.stringify([...compared?.kept||[]]);
  const keptText=()=>JSON.stringify([...compared?.kept||[]]);
  const correctionBase=()=>compared||(row?.corrected?row:null);
  const correctionText=()=>correctionBase()?.corrected||'';
  const editBefore=b('',()=>setBeforeEditing(!editingBefore),'secondary journal-compare-edit');
  // Every explanation lives in its own box below After, beside the buttons that act on it.
  const points=studioLearningPoint('Learning Points','h3');points.classList.add('journal-learning-points');
  const fixes=node('div','','journal-fixes'),fixStatus=node('span','','journal-fix-status');
  fixStatus.setAttribute('role','status');
  // A long list turns by number or arrow, eight corrections at a time.
  const fixPager=node('nav','','journal-fix-pager');fixPager.id='journalFixPager';fixPager.setAttribute('aria-label','고칠 부분 페이지');
  const fixesPerPage=8;
  let fixRows=[],fixBase=null,currentFix=null,fixPage=1;
  function paintFixPage(to,moved=false){
   const rows=[...fixes.children],batch=studioListPage(rows,to,fixesPerPage);fixPage=batch.page;
   rows.forEach((row,i)=>{row.hidden=i<batch.start||i>=batch.end});
   studioPager(fixPager,batch,page=>paintFixPage(page,true),'arrows');fixPager.hidden=batch.total<2;
   if(!moved)return;
   fixPager.querySelector('[aria-current]')?.focus({preventScroll:true});
   // Start each page at its first row, without moving a list that is already in view.
   const top=points.getBoundingClientRect().top,pane=beforePane.pane.getBoundingClientRect(),clear=pane.left<points.getBoundingClientRect().left?(pageHeader?.getBoundingClientRect().bottom||0)+8:pane.bottom+12;
   if(top<clear)(dialog.classList.contains('practice-focus')?dialog:window).scrollBy({top:top-clear,behavior:'instant'});
  }
  const fixState=text=>journalCorrectionStates(fixRows.map(fix=>fix.item),text,correctionText());
  const openFix=(fix,state)=>!state.accepted&&!compared?.kept.has(fix.item.key);
  // Show where a correction sits in both texts, which stay on screen beside the list.
  function showSpot(line,map,spot,name){
   const range=spot&&journalMapRange(map,spot);
   if(!range)return;
   if(cssHighlights){const marks=cssHighlights.get('journal-current-'+name);if(marks)marks.add(range);else cssHighlights.set('journal-current-'+name,new Highlight(range))}
   const word=range.getBoundingClientRect(),box=line.getBoundingClientRect();
   // Only the text inside its own box moves, never the page.
   if(word.height&&(word.top<box.top||word.bottom>box.bottom))line.scrollTop+=(word.top+word.bottom-box.top-box.bottom)/2;
  }
  function showFix(fix){
   currentFix=fix;
   if(cssHighlights)for(const name of ['word','gap'])cssHighlights.delete('journal-current-'+name);
   for(const item of fixRows)item.root.classList.toggle('journal-fix-current',item===fix);
   if(!fix||version!=='compare'||editingBefore)return;
   const line=beforePane.line,map=journalTextMap([line]),state=fixState(map.text)[fixRows.indexOf(fix)],{start,end}=state.start>=0?state:state.edit;
   const missing=state.start<0&&!state.accepted||start===end;
   // A missing word has no text of its own. Underline the word before it, or the first word.
   const before=map.text.slice(0,start).match(/\S+\s*$/),next=map.text.slice(start).match(/^\s*\S+/);
   const gap=before?{start:start-before[0].length,end:start-before[0].length+before[0].trimEnd().length}:next&&{start,end:start+next[0].length};
   if(missing)showSpot(line,map,gap,'gap');
   else showSpot(line,map,{start,end},'word');
   const {afterStart,afterEnd}=fix.item;
   if(afterStart>=0)showSpot(afterPane.line,journalTextMap([afterPane.line]),{start:afterStart,end:afterEnd},'word');
  }
  // A marked word in Before or After brings its correction level with it, ready to accept.
  let followTouch=true,still=null;
  const canHover=matchMedia('(hover:hover)').matches;
  // Scrolling slides other words under a resting pointer. Only a real move changes the current one.
  function hoverFix(fix,event){
   if(!canHover||event.pointerType!=='mouse'||still&&event.screenX===still[0]&&event.screenY===still[1])return;
   still=null;if(currentFix!==fix)showFix(fix);
  }
  function openMark(fix,mark,event){
   const button=[fix.apply,fix.undo].find(x=>!x.hidden),area=dialog.classList.contains('practice-focus')?dialog:window;
   followTouch=false;still=[event.screenX,event.screenY];
   paintFixPage(Math.floor([...fixes.children].indexOf(fix.root)/fixesPerPage)+1);
   // The pinned text settles while the page scrolls, so measure again until the row has arrived.
   for(let i=0,last=Infinity,moved=0;i<4;i++){
    const word=mark.getBoundingClientRect(),row=fix.root.getBoundingClientRect(),pane=beforePane.pane.getBoundingClientRect();
    const target=row.left>=word.right-1?word.top+(word.height-row.height)/2:pane.bottom+16;
    const by=row.top-Math.max(0,Math.min(target,innerHeight-row.height-12));
    if(Math.abs(by)<1)break;
    // Before the text is pinned, word and row move together and cannot come closer.
    if(Math.abs(by)>=last-1){area.scrollBy({top:-moved,behavior:'instant'});break}
    last=Math.abs(by);moved=by;area.scrollBy({top:by,behavior:'instant'});
   }
   const row=fix.root.getBoundingClientRect();
   if(row.top<0||row.bottom>innerHeight)fix.root.scrollIntoView({block:'center',behavior:'instant'});
   showFix(fix);button?.focus({preventScroll:true});
  }
  function linkMarks(line,parts,find){
   line.querySelectorAll('del,ins').forEach((mark,i)=>{
    const fix=find(parts[i]);if(!fix)return;
    mark.classList.add('journal-mark');
    // A shortcut for pointer and touch. The same buttons are in the list for the keyboard.
    mark.onclick=event=>{if(!busy&&getSelection().isCollapsed)openMark(fix,mark,event)};
    mark.onpointermove=event=>hoverFix(fix,event);
   });
  }
  comparison.addEventListener('touchmove',()=>{followTouch=true},{passive:true});
  // Touch has no hover, so Before follows the correction in the middle of the screen.
  const fixWatcher=typeof IntersectionObserver==='function'&&!canHover?new IntersectionObserver(entries=>{
   const seen=entries.findLast(entry=>entry.isIntersecting),fix=seen&&fixRows.find(item=>item.root===seen.target);
   if(fix&&followTouch)showFix(fix);
  },{rootMargin:'-60% 0px -39% 0px'}):null;
  // Edit the editor's own text, one correction at a time.
  function acceptFixes(chosen){
   let text=picture.textMap().text;
   const before=text;
   for(const fix of chosen){
    const {edit}=fixState(text)[fixRows.indexOf(fix)];
    if(edit)text=journalSplice(text,edit);
   }
   return text===before?null:picture.replaceText(text);
  }
  const applyCorrection=b('',()=>{
   if(busy)return;
   if(picture.canRevert(appliedMark)){picture.revert(appliedMark);appliedMark=null;paintComparison();return}
   const states=fixState(picture.textMap().text);
   appliedMark=acceptFixes(fixRows.filter((fix,i)=>openFix(fix,states[i])));paintComparison();
  },'secondary journal-compare-apply');
  const applyRow=node('div','','journal-compare-actions');applyRow.append(fixStatus,applyCorrection);
  beforePane.pane.append(editBefore);points.append(fixes,fixPager);afterPane.pane.append(applyRow);comparison.append(points);
  function keepFix(fix,keep){
   compared.kept[keep?'add':'delete'](fix.item.key);
   dirty=isDirty();paintComparison();paint();setStudioNotice(status);scheduleSave();
  }
  function buildFixes(){
   const base=correctionBase();
   if(!base||review?.original!==base.original||review.corrected!==base.corrected)return;
   if(fixBase===review)return;
   fixBase=review;comparedText=null;
   let lastNote=null;
   fixRows=journalCorrections(base.original,base.corrected).map(item=>{
    const root=node('div','','journal-fix'),change=node('div','','journal-fix-change'),buttons=node('div','','journal-fix-actions');
    const note=review.noteFor(item),result=node('span','','journal-fix-result');
    const fix={item,root,note,change,result};
    const act=(label,run)=>{
     const button=b(label,()=>{if(busy)return;run();(button.hidden?[fix.undo,fix.keep].find(x=>!x.hidden):button)?.focus({preventScroll:true})},'secondary');
     return button;
    };
    fix.keep=act('그대로 두기',()=>keepFix(fix,true));
    fix.apply=act('적용',()=>{acceptFixes([fix]);paintComparison()});fix.apply.classList.add('journal-fix-apply');
    fix.undo=act('실행 취소',()=>{if(compared.kept.has(item.key))keepFix(fix,false);else{acceptFixes([fix]);paintComparison()}});
    const copy=node('div','','journal-fix-copy');copy.append(change);root.append(copy);
    // One explanation can cover neighbouring corrections. Show it once, with the first.
    if(note&&note!==lastNote){
     if(note.notes)copy.append(studioFeedbackNote(note.notes,'journal-fix-reason',{learning:true}));
     fix.saveHost=buttons;
    }else if(note)root.classList.add('journal-fix-continued');
    lastNote=note||null;
    buttons.append(result,fix.undo,fix.keep,fix.apply);root.append(buttons);
    root.onpointermove=event=>hoverFix(fix,event);
    root.addEventListener('focusin',()=>{if(currentFix!==fix)showFix(fix)});
    return fix;
   });
   // Advice that matches no single change still belongs in the same list.
   const advice=review.explained.filter(issue=>!fixRows.some(fix=>fix.note===issue)).map(issue=>{
    const root=node('div','','journal-fix'),change=node('div','','journal-fix-change');
    change.append(markedText(issue.before,issue.changes.removed,'del'),node('span','→'),markedText(issue.after,issue.changes.added,'ins'));
    issue.saveHost=node('div','','journal-fix-actions');
    const copy=node('div','','journal-fix-copy');copy.append(change);root.append(copy);
    if(issue.notes)copy.append(studioFeedbackNote(issue.notes,'journal-fix-reason',{learning:true}));
    root.append(issue.saveHost);return root;
   });
   for(const issue of review.explained)issue.saveHost||=fixRows.find(fix=>fix.note===issue&&fix.saveHost).saveHost;
   const general=!review.explained.length&&review.feedback.trim()?[studioFeedbackNote(review.feedback,'journal-fix-reason',{learning:true})]:[];
   currentFix=null;fixWatcher?.disconnect();for(const fix of fixRows)fixWatcher?.observe(fix.root);
   fixes.replaceChildren(...general,...fixRows.map(fix=>fix.root),...advice);
   points.hidden=!fixes.childElementCount;paintFixPage(1);
   comparison.classList.toggle('journal-many-fixes',fixes.childElementCount>5);
  }
  function setBeforeEditing(on){
   if(on===editingBefore||on&&(busy||version!=='compare'))return;
   editingBefore=on;
   // Move the real editor in, so its formatting, stickers and autosave keep working.
   if(on)beforePane.line.after(picture.root);else corrected.before(picture.root);
   picture.root.hidden=!on&&version!=='original';
   paintComparison();refreshReview();paintCorrection();
   if(on)picture.readingRoots.find(root=>!root.hidden).focus({preventScroll:true});
  }
  function paintComparison(){
   beforePane.line.hidden=editingBefore;comparison.classList.toggle('journal-before-editing',editingBefore);
   studyIcon(editBefore,editingBefore?'check':'edit',editingBefore?'원문 수정 완료':'원문 수정');
   editBefore.setAttribute('aria-pressed',String(editingBefore));
   if(version!=='compare')return;
   buildFixes();
   const original=picture.text,target=correctionText(),kept=keptText(),revert=picture.canRevert(appliedMark);
   applyCorrection.textContent=revert?'모두 실행 취소':'모두 적용하기';
   const key=JSON.stringify([original,target,kept]);
   if(key!==comparedText){
    comparedText=key;
    const states=fixState(original),{removed,added}=journalDiff(original,target);
    const left=fixRows.filter((fix,i)=>openFix(fix,states[i])).length;
    // A correction the writer decided against is no longer marked on either side.
    const quiet=fixRows.map((fix,i)=>({fix,state:states[i]})).filter(({fix,state})=>!state.accepted&&compared.kept.has(fix.item.key));
    const inKept=(part,range)=>quiet.some(entry=>{const [start,end]=range(entry);return part.start>=start&&part.end<=end});
    const wrong=removed.filter(part=>!inKept(part,({state})=>[state.start,state.end])),better=added.filter(part=>!inKept(part,({fix})=>[fix.item.afterStart,fix.item.afterEnd]));
    beforePane.line.replaceChildren(...markedText(original,wrong,'del').childNodes);
    afterPane.line.replaceChildren(...markedText(target,better,'ins').childNodes);
    linkMarks(beforePane.line,wrong,part=>fixRows.find((fix,i)=>part.start<states[i].end&&part.end>states[i].start));
    linkMarks(afterPane.line,better,part=>fixRows.find(({item})=>part.start<item.afterEnd&&part.end>item.afterStart));
    fixRows.forEach((fix,i)=>{
     const {accepted,shown}=states[i],{after,previous,key:id}=fix.item,keeping=!accepted&&compared.kept.has(id);
     const from=shown?node('del',shown):node('span',previous||'처음'),to=after?node('ins',after):node('span','빼기');
     fix.change.replaceChildren(from,node('span',shown?'→':'+'),to);
     fix.root.classList.toggle('journal-fix-done',accepted||keeping);
     fix.result.textContent=accepted?'적용했어요':keeping?'그대로 뒀어요':'';
     fix.undo.hidden=!accepted&&!keeping;fix.keep.hidden=fix.apply.hidden=accepted||keeping;
     const name=[shown||previous,after||'빼기'].join(' → ');
     for(const button of [fix.keep,fix.apply,fix.undo])button.setAttribute('aria-label',button.textContent+': '+name);
    });
    fixStatus.textContent=!fixRows.length?'고칠 부분이 없어요':left?left+'개 남음':'모두 확인했어요';
    applyRow.dataset.left=left;
    showFix(currentFix);
   }
   applyCorrection.hidden=!revert&&!Number(applyRow.dataset.left);
  }
  function switchVersion(id){
   if(id!=='compare')setBeforeEditing(false);
   if(id!=='original'&&!compared&&row?.corrected)compared={original:row.original,corrected:row.corrected,feedback:row.feedback,kept:new Set()};
   version=id;reviewing=id!=='original';paintWriting();
   // An empty title is only a blank line while reading a correction.
   titleLine.hidden=reviewing&&!titleField.value.trim();
   picture.formatting.hidden=id!=='original';
   corrected.hidden=id!=='corrected';comparison.hidden=id!=='compare';
   picture.root.hidden=id!=='original'&&!editingBefore;
   paintComparison();
   for(const button of versions.children)button.setAttribute('aria-pressed',String(button.dataset.version===id));
   if(typeof suspendInlineStudy==='function')suspendInlineStudy();
   mountStudy(id!=='original');placePracticeSource();refreshReview();
  }
  // Keep the pressed tab in place when the versions differ in height.
  const versionSpace=node('div');versionSpace.hidden=true;versionSpace.setAttribute('aria-hidden','true');
  function selectVersion(id,button){
   const fullscreen=dialog.classList.contains('practice-focus'),scroller=fullscreen?dialog:window;
   const top=button.getBoundingClientRect().top,moved=()=>button.getBoundingClientRect().top-top;
   versionSpace.hidden=true;
   switchVersion(id);
   if(Math.abs(moved())>=1)scroller.scrollBy({top:moved(),behavior:'instant'});
   // A shorter version can end above the current scroll position. Reserve only the missing space.
   const missing=moved();
   if(missing>=1){
    // The page can also be shorter than the screen. Add room, scroll, then trim the excess.
    const view=fullscreen?dialog:document.documentElement,room=Math.ceil(missing)+view.clientHeight;
    versionSpace.style.height=room+'px';versionSpace.hidden=false;
    scroller.scrollBy({top:moved(),behavior:'instant'});
    versionSpace.style.height=Math.max(0,room-Math.floor(view.scrollHeight-view.clientHeight-view.scrollTop))+'px';
   }
  }
  for(const [id,label,icon,tint] of [['original','내가 쓴 글','note','gold'],['compare','달라진 부분','highlight','blue'],['corrected','다듬은 글','check','mint']]){
   const button=b(label,()=>selectVersion(id,button));button.prepend(iconTile(icon,tint));
   button.dataset.version=id;versions.append(button);
  }
  let feedbackGeneration=0,review=null;
  // Highlight ranges are a view-only overlay. Never write markers into saved rich HTML.
  const cssHighlights=typeof Highlight==='function'&&window.CSS?.highlights;
  function rangesFor({before:phrase,changes,occurrences}){
   const ranges=[];
   if(!phrase)return ranges;
   if(version!=='original')return ranges;
   let occurrence=0;
   for(const root of picture.readingRoots){
    if(root.hidden)continue;
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT),parts=[];let text='',piece;
    while((piece=walker.nextNode())){parts.push({piece,start:text.length});text+=piece.data}
    if(!journalPhraseOffsets(root.innerText,phrase).length)continue;
    for(const offset of journalPhraseOffsets(text,phrase)){
     if(occurrences&&!occurrences.has(occurrence++))continue;
     // Insertions have no incorrect source text. Locate the caret without painting a word.
     const caret=Math.min(phrase.length,changes.added[0]?.start??0);
     for(const part of changes.removed.length?changes.removed:[{start:caret,end:caret}]){
      const start=offset+part.start,end=offset+part.end;
      const a=parts.findLast(p=>p.start<=start),z=start===end?a:parts.findLast(p=>p.start<end);
      if(a&&z){const range=document.createRange();range.setStart(a.piece,start-a.start);range.setEnd(z.piece,end-z.start);ranges.push(range)}
     }
    }
   }
   return ranges;
  }
  // A stored comparison keeps the corrected text, so a correction can be noted after it is accepted.
  const canSaveMistake=()=>!!compared||row?.original===review.original&&!!row?.corrected;
  function refreshReview(){
   const highlights=[],currentText=review?.issues.length?picture.text:'';
   for(const item of review?.explained||[])if(item.save)item.save.disabled=!!item.saved||!canSaveMistake();
   for(const item of review?.issues||[]){
    if(item.priority&&journalPhraseOffsets(currentText,item.before).length)highlights.push(...rangesFor(item).filter(r=>!r.collapsed));
   }
   // While Before is being edited, the same red marks follow the typing.
   if(editingBefore&&cssHighlights){
    const map=picture.textMap();
    const kept=fixState(map.text).filter((state,i)=>!state.accepted&&compared.kept.has(fixRows[i].item.key));
    highlights.push(...journalDiff(map.text,correctionText()).removed.filter(part=>!kept.some(x=>part.start>=x.start&&part.end<=x.end)).map(part=>journalMapRange(map,part)).filter(Boolean));
   }
   if(cssHighlights){if(highlights.length)cssHighlights.set('journal-correction',new Highlight(...highlights));else cssHighlights.delete('journal-correction')}
  }
  function showCorrection(){
   renderIllustrated(correctedText,correctionText(),row?.image_url,row?.image_position,'일기 사진');
   const base=correctionBase();
   if(!base){refreshReview();return}
   if(review?.original===base.original&&review.corrected===base.corrected&&review.feedback===base.feedback){refreshReview();return}
   const generation=++feedbackGeneration;
   const data=journalReview(base);review=data;
   buildFixes();paintComparison();refreshReview();
   if(isTeacher()||!data.explained.length)return;
   studioJsonRequest('learning/mistakes?day='+encodeURIComponent(day)+'&entry_id='+encodeURIComponent(entryId),undefined,undefined,{noStore:true}).then(result=>{
    if(generation!==feedbackGeneration||!current(e)||review!==data)return;
    for(const item of data.explained){
     const candidate=result.candidates?.find(x=>x.before===item.before&&x.after===item.after);if(!candidate)continue;
     item.saved=candidate.saved;
     const save=b('오답노트',async()=>{
      if(!current(e)||review!==data||!canSaveMistake())return;
      save.disabled=true;
      try{await studioJsonRequest('learning/mistakes',{action:'save',day,entry_id:entryId,keys:[candidate.key]});if(current(e)){item.saved=true;paintSave();notebookSavedNotice('mistake')}}
      catch(err){if(current(e))setStudioNotice(status,err.message,'error')}finally{refreshReview()}
     },'secondary journal-issue-save');
     function paintSave(){
      notebookAction(save,'mistake',item.saved?'오답노트 저장됨':'오답노트 추가');
      save.classList.toggle('notebook-saved',!!item.saved);
     }
     paintSave();item.save=save;item.saveHost.prepend(save);
    }
    refreshReview();
   }).catch(()=>{});
  }
  showCorrection();
  const actions=node('div','','board-actions diary-study-actions'),studyActions=node('div','','diary-study-flow');
  const lesson=node('section','','journal-lesson'),playerModes=node('div','','journal-switch');
  const workspace=node('div','','journal-practice-workspace'),practiceSource=node('div','','journal-practice-source');
  const readingSize=studyReadingSizeControl(()=>[...picture.readingRoots,correctedText,...comparison.querySelectorAll('.journal-diff')],{label:'읽기 글자 크기'});
  lesson.id='journalPractice';lesson.hidden=!resumeReading;
  workspace.append(lesson,practiceSource);
  const pageHeader=document.querySelector('body > header');
  function syncPracticeHeader(){const header=dialog.classList.contains('practice-focus')?playerModes:pageHeader;const height=(header?.getBoundingClientRect().height||0)+'px';if(workspace.style.getPropertyValue('--journal-sticky-top')!==height)workspace.style.setProperty('--journal-sticky-top',height)}
  if(typeof ResizeObserver==='function'){practiceHeaderObserver=new ResizeObserver(syncPracticeHeader);if(pageHeader)practiceHeaderObserver.observe(pageHeader);practiceHeaderObserver.observe(playerModes)}
  let practiceReturnScroll=0;
  function setPracticeFullscreen(on){
   if(on===dialog.classList.contains('practice-focus'))return;
   if(on)practiceReturnScroll=window.scrollY;
   dialog.classList.toggle('practice-focus',on);dialog.classList.toggle('writing-focus',on);
   paintStudyFocusButton(practiceFocus,on,'전체화면','전체화면 종료');syncPracticeHeader();
   if(on)dialog.scrollTop=0;
   else requestAnimationFrame(()=>{if(current(e)&&!dialog.classList.contains('practice-focus'))window.scrollTo(0,practiceReturnScroll)});
  }
  const practiceFocus=b('전체화면',()=>setPracticeFullscreen(!dialog.classList.contains('practice-focus')),'secondary journal-practice-focus');
  paintStudyFocusButton(practiceFocus,false,'전체화면','전체화면 종료');
  dialog.onkeydown=event=>{
   if(event.key==='Escape'&&dialog.classList.contains('practice-focus')&&!event.defaultPrevented&&!document.querySelector('dialog[open]')&&!event.target.closest('select,input,textarea,[contenteditable=true]')){
    event.preventDefault();setPracticeFullscreen(false);practiceFocus.focus({preventScroll:true});
   }
  };
  const practiceRoots=()=>version==='original'?picture.readingRoots:
   version==='compare'?[...comparison.querySelectorAll('.journal-compare-changes .journal-diff')]:[correctedText];
  // Pronunciation feedback sits beside AI 다듬기. Outside Shadowing the button opens it;
  // during Shadowing the player's own feedback button takes its place.
  const pronunciation=node('div','','journal-pronunciation');
  const practiceControls=studyPracticeControls(lesson,practiceRoots,(mode,selected,previous)=>{
   if(previous&&typeof suspendInlineStudy==='function')suspendInlineStudy();
   lesson.hidden=!mode;pronunciation.classList.toggle('practicing',mode==='Shadowing');
   if(mode)mountStudy(version!=='original',mode==='Shadowing'?selected:undefined);
   placePracticeSource();
   if(mode&&!previous)playerModes.scrollIntoView({block:'nearest'});
  },{expanded:resumeReading});
  const {launcher:practiceToggle}=practiceControls;
  practiceToggle.classList.add('journal-practice-toggle');
  practiceToggle.dataset.practice='Shadowing';
  const titleRow=node('div','','journal-practice-heading');
  titleRow.append(titleLine,mediaTools,picture.formatting,decorations.music.panel);
  function placePracticeSource(){
   if(!lesson.hidden)setBeforeEditing(false);
   editBefore.hidden=applyRow.hidden=!lesson.hidden;
   points.classList.toggle('journal-points-reading',!lesson.hidden);
   picture.setReadingMode(!lesson.hidden);
   const active=practiceControls.mode?studyActions.querySelector('[data-practice="'+practiceControls.mode+'"]'):null;
   for(const section of studyActions.children)section.hidden=section!==active;
   if(lesson.hidden&&dialog.classList.contains('practice-focus'))setPracticeFullscreen(false);
   const launcherHost=lesson.hidden?correctionActions:playerModes;
   if(practiceToggle.parentElement!==launcherHost)launcherHost.append(practiceToggle);
   practiceToggle.hidden=lesson.hidden&&dialog.classList.contains('writing-focus');
   if(!lesson.hidden&&picture.formatting.parentElement!==picture.heading)picture.heading.append(picture.formatting);
   if(lesson.hidden&&picture.formatting.parentElement!==titleRow)titleRow.insertBefore(picture.formatting,decorations.music.panel);
   syncPracticeHeader();
   if(active){
    const dock=active.querySelector('.reader-control-dock');
    if(dock){if(dock.nextElementSibling!==practiceSource)dock.after(practiceSource)}
    else if(practiceSource.parentElement!==active)active.insertBefore(practiceSource,active.querySelector('.diary-saved-recordings'));
    readingSize.refresh();
   }else{
    if(practiceSource.parentElement!==workspace)workspace.append(practiceSource);
    readingSize.clear();
   }
  }
  playerModes.append(readingSize.element,practiceFocus);
  lesson.append(playerModes,studyActions);
  studyActions.addEventListener('click',event=>{
   if(event.target.closest('.learning-actions button'))decorations.music.pause();
  },true);
  let busy=false,saveFailed=false;
  const draftQueue=StudioAutosave.createQueue({
   valid:()=>current(e),
   pending:()=>dirty&&!busy&&!!picture.text.trim()&&picture.text.length<=JOURNAL_MAX_CHARS,
   write:saveDraft,onIdle:()=>paint()
  });
  const {schedule:scheduleSave,cancel:cancelTimer,flush:autosave}=draftQueue;
  cancelAutosave=cancelTimer;
  function setBusy(flag){
   busy=flag;
   for(const group of [actions,lesson,visLabel])group.inert=flag;
   for(const field of [publish,scopeOptions,correct,savedCorrection,checkCorrection,titleField,input,date,newButton,focus,editBefore,applyCorrection,...versions.children])field.disabled=flag;
   picture.disable(flag);decorations.disable(flag);fixes.inert=flag;
  }
  async function run(fn){
   if(busy||!current(e))return;
   setBusy(true);cancelTimer();
   try{
    if(draftQueue.flight)await draftQueue.flight;
    if(current(e))await fn();
   }catch(err){if(current(e))setStudioNotice(status,err.message,'error')}
   finally{if(current(e)){setBusy(false);paint();if(dirty)scheduleSave()}}
  }
  function snapshot(){
   const key={day,entry_id:entryId};
   if(decorations.dirty)key.design=decorations.design();
   if(compared)key.comparison={kept:[...compared.kept]};
   if(row&&!draftChanged())return {...key,action:key.design?'design':'comparison'};
   return {...key,action:'save',free_topic:freeTopic(),title:titleField.value.trim(),
    original:picture.text,rich:picture.rich,
    ...(picture.hasImage?{image_position:picture.position}:{}),
    ...(picture.value===undefined?{}:{image:picture.value})};
  }
  function isDirty(){return decorations.dirty||keptText()!==keptSaved||draftChanged()}
  function draftChanged(){
   // A topic title filled in for the writer is not a change until something is written.
   const title=titleField.value.trim();
   if(title!==(row?.custom_title||'')&&(row||title!==filledTitle)||picture.value!==undefined)return true;
   if(row&&!finished&&!!row.free_topic!==freeTopic())return true;
   return picture.formatDirty||picture.text!==(row?.original||'')||
    (picture.hasImage&&row?.image_position>=0&&picture.position!==row.image_position);
  }
  async function persist(){
   if(!current(e))return false;
   const data=snapshot(),designOnly=data.action!=='save';
   let result;
   try{
    result=await call(data);
    if(!(designOnly?data.design?result.design:result.ok:result.item))throw Error('저장 결과를 확인하지 못했어요.');
   }catch(err){if(current(e))saveFailed=true;throw err}
   if(!current(e))return false;
   saveFailed=false;
   if(data.design)decorations.acknowledge(data.design);
   if(data.comparison)keptSaved=JSON.stringify(data.comparison.kept);
   if(designOnly){
    if(data.comparison){row.comparison={original:compared.original,corrected:compared.corrected,feedback:compared.feedback,kept:data.comparison.kept};rememberEntry(row)}
    if(!data.design){dirty=isDirty();return true}
    if(['track','start','length'].some(key=>row.design?.[key]!==result.design[key]))delete row.share_music;
    row.design=result.design;dirty=isDirty();return true;
   }
   const previous=row;
   row={...row,...result.item,free_topic:!!result.item.free_topic,entry_id:result.item.entry_id||entryId};
   if(!result.item.image_url){delete row.image_url;delete row.image_position}
   if(!result.item.share_music)delete row.share_music;
   if(!result.item.comparison)delete row.comparison;
   rememberEntry(row);
   picture.acknowledge(data.image,data.rich);dirty=isDirty();
   if(previous?.corrected!==row.corrected||previous?.feedback!==row.feedback||
      data.image!==undefined||previous?.image_position!==row.image_position){
    showCorrection();
    if(row.corrected)decorations.refresh();
   }

   return true;
  }
  async function saveDraft(){
   setStudioNotice(status,'저장 중…','info');retryDraft.disabled=true;
   try{
    const ok=await persist();
    if(ok&&current(e))setStudioNotice(status,dirty?'':'자동 저장됨','success');
    return ok;
   }catch(err){
    if(current(e))setStudioNotice(status,'자동 저장 실패 · '+err.message,'error');
    return false;
   }
  }
  async function leave(next){if(busy||!current(e))return false;cancelTimer();if(draftQueue.flight)await draftQueue.flight;if(!current(e))return false;if(dirty)await autosave();if(!current(e))return false;if(dirty&&!confirm('저장되지 않은 변경사항이 있어요. 이 화면을 나갈까요?')){scheduleSave();return false}
   // An unfinished entry is one press away: 새 일기 becomes 이어 쓰기.
   if(inFavbread&&row?.completed===false&&picture.text.trim()){openDraft={owner:identity,key:entryId};studioToast('임시저장했어요')}
   next();return true}
  leaveEditor=leave;
  const publish=b('저장',()=>run(async()=>{
   if(!picture.text.trim()||picture.text.length>JOURNAL_MAX_CHARS)return;
   if(!titleField.value.trim()&&!keepsTopicTitle){titleField.value=journalDateTitle(day);dirty=true}
   if((dirty||!row)&&!await persist())return;
   if(!current(e))return;
   // Explicit Save also confirms an already-private autosave.
   // An autosave alone is not a completion.
   if(scope!=='private'){
    await loadDisplayName();if(!current(e)||!displayName)return;
   }
   const music=scope!=='private'&&includeMusic.checked&&decorations.music.selection.track?decorations.music.selection:undefined;
   try{
    await call({action:'publish',day,entry_id:entryId,music,card_design:sharedDesign(),manual_review:true,rich_presentation:scope!=='private',
     visibility:scope,share_consent:scope!=='private',search_policy:scope==='public'?'public-search-v1':undefined,updated:row.updated});
   }catch(err){if(current(e))publishError.textContent=err.message;throw err}
   if(!current(e))return;
   row={...row,completed:true,visibility:scope,share_music:!!music};rememberEntry(row);dirty=false;
   if(openDraft?.key===entryId)openDraft=null;
   // A private entry stays open for correction and practice.
   if(scope==='private'){setStudioNotice(status,'저장되었습니다.','success');return}
   // Everything is saved, so nothing holds this page.
   if(inFavbread){leaveEditor=null;openFavbread();studioToast(music?'음악과 함께 올렸어요':'올렸어요');return}
   journal();
   if(fromCommunity){openFavbread();return}
   const result=node('div','','journal-published'),notice=node('p',music?'음악과 함께 게시했어요.':visibilityLabel(scope)+'로 게시했어요.');
   notice.setAttribute('role','status');result.append(notice,b('Favbread에서 보기',openFavbread));
   dialog.querySelector('.journal-heading').after(result);
   window.scrollTo(0,0);
  }),'primary diary-publish-button');
  publish.addEventListener('mousedown',event=>event.preventDefault());
  visLabel.append(publishError,audience);
  includeMusic.checked=!!row?.share_music;consentedClip=includeMusic.checked?JSON.stringify(decorations.music.selection):'';
  updateVisibility();if(scope!=='private')void loadDisplayName();
  function canCorrect(){
   const text=picture.text;
   return aiAvailable&&(!picture.root.hidden||!!compared)&&!!text.trim()&&text.length<=JOURNAL_MAX_CHARS&&(!row?.corrected||text!==row.original);
  }
  const correct=b('AI 다듬기',()=>run(async()=>{
   if(!canCorrect())return;
   // Serialize correction behind autosave and use the saved owner-scoped entry.
   if((dirty||!row)&&!await persist())return;
   if(!current(e))return;
   if(!row?.corrected){
    const consent=await StudioStudyNotices.request('correction',{owner:identity,current:()=>current(e)});
    if(!consent||!current(e))return;
    setStudioNotice(status,'다듬는 중…','info');
    // A temporary 503 does not revoke the server's availability flag.
    // Show the corrected text while it is being written. The finished answer replaces it.
    const live=node('div','','learning-passage diary-corrected-card journal-live-correction'),liveText=node('div');
    live.append(node('h3','After Edit'),liveText);live.setAttribute('aria-busy','true');
    let result;
    try{
     result=await call({action:'correct',day,entry_id:entryId,consent:true,manual_review:true,updated:row.updated,stream:true},({text,done})=>{
      if(!current(e))return;
      if(!live.isConnected){live.dataset.journalLayout=decorations.layout;corrected.before(live)}
      liveText.append(text);
      if(done)setStudioNotice(status,'설명을 쓰는 중…','info');
     });
    }finally{live.remove()}
    if(!current(e))return;
    if(typeof result.corrected!=='string'||!result.corrected.trim()||typeof result.feedback!=='string')throw Error('다듬은 글을 확인하지 못했어요. 다시 시도해 주세요.');
    row={...row,corrected:result.corrected,feedback:result.feedback};rememberEntry(row);
   }
   compared=null;keptSaved='[]';delete row.comparison;
   showCorrection();decorations.refresh();switchVersion('compare');
   setStudioNotice(status,'글을 다듬었어요.','success');
  }),'secondary diary-ai-correction');
  const savedCorrection=b('다듬은 글',()=>{
   if(busy||!row?.corrected||picture.text!==row.original)return;
   switchVersion('corrected');
   corrected.scrollIntoView({block:'center'});
  },'secondary diary-ai-correction');
  const openPronunciation=b('발음 피드백',()=>{
   if(busy||!picture.text.trim())return;
   practiceControls.startShadowing();
   if(!pronunciation.querySelector('.speech-feedback-action:not(:disabled)'))setStudioNotice(status,'녹음한 뒤 발음 피드백을 눌러 주세요.','info');
  },'secondary journal-pronunciation-open');
  pronunciation.append(openPronunciation);
  const checkCorrection=b('',()=>run(async()=>{
   const data=await call();
   if(!current(e))return;
   aiAvailable=data.ai_enabled===true;
   setStudioNotice(status,aiAvailable?'AI 다듬기를 사용할 수 있어요.':'현재 AI 다듬기를 사용할 수 없어요.',aiAvailable?'info':'error');
  }));
  studyIcon(checkCorrection,'refresh','AI 다듬기 상태 다시 확인');
  function paintCorrection(){
   const saved=!!row?.corrected&&picture.text===row.original;
   savedCorrection.hidden=!saved||!versions.hidden;
   correct.hidden=saved;
   correct.disabled=!canCorrect();
   openPronunciation.disabled=!picture.text.trim();
   correct.title=!aiAvailable?'현재 AI 다듬기를 사용할 수 없어요.':'';
   checkCorrection.hidden=aiAvailable||saved||!picture.text.trim()||!!window.studioStudentPreview;
  }
  let mountedText=null,mountedMode='',mountedSelection='',recordingsSection=null;
  function mountStudy(useCorrected,selectionText){
   const text=String(useCorrected?correctionText():picture.text).trim();
   const mode=useCorrected?version:'original';
   studyActions.hidden=false;
   if(lesson.hidden)return;
   if(mountedText===text&&mountedMode===mode&&(selectionText===undefined||selectionText===mountedSelection))return;
   mountedSelection=selectionText||'';
   const focused=document.activeElement,selection=window.getSelection(),selected=selection?.rangeCount?selection.getRangeAt(0):null;
   const caret=selected&&practiceSource.contains(selected.startContainer)&&practiceSource.contains(selected.endContainer)?[selected.startContainer,selected.startOffset,selected.endContainer,selected.endOffset]:null;
   function finishMount(){
    placePracticeSource();
    if(practiceSource.contains(focused)){focused.focus({preventScroll:true});if(caret&&practiceSource.contains(caret[0])&&practiceSource.contains(caret[2])){try{const range=document.createRange();range.setStart(caret[0],caret[1]);range.setEnd(caret[2],caret[3]);selection.removeAllRanges();selection.addRange(range)}catch{}}}
   }
   workspace.append(practiceSource);disposeInlineStudy(studyActions);studyActions.replaceChildren();mountedText=text;mountedMode=mode;
   const reading=node('section','','diary-reading-section'),shadow=node('section','','diary-shadowing-section');reading.dataset.practice='Reader';shadow.dataset.practice='Shadowing';studyActions.append(reading,shadow);
   if(!text){
    for(const [section,label,icons] of [[reading,'Reader',['play','stop']],[shadow,'Shadowing',['record','stop','play']]]){
     const panel=node('div','','learning-practice inline-study diary-speech-compact');panel.append(node('h3',label));
     const toolbar=node('div','','diary-playback-toolbar'),controls=node('div','','learning-actions');
     for(const icon of icons){const control=b(({play:'▶',pause:'Ⅱ',stop:'■',record:'●'})[icon],()=>{});control.disabled=true;control.setAttribute('aria-label',icon);controls.append(control)}
     toolbar.append(controls);panel.append(toolbar);section.append(panel);
    }
    const results=node('div','','learning-actions diary-recording-actions');for(const label of ['녹음 저장']){const control=b(label,()=>{});control.disabled=true;results.append(control)}shadow.firstChild.append(results);
    const feedback=node('div','','learning-feedback');feedback.append(journalCaptionedHeading('Feedback','일기를 작성하면 듣기와 녹음 연습을 할 수 있어요.'));shadow.firstChild.append(feedback);attachRecordings(shadow);finishMount();
    return;
   }
   const liveSource=practiceRoots();
   openReadAloud(studioJournalLabels.diary+' · Reader · '+day,text,reading,useCorrected?correctedText:null,{liveSource,diaryReader:true,externalReadingSize:true,resumeSource:{kind:'journal',id:entryId,part:useCorrected?'corrected':'original'}});
   openPractice(studioJournalLabels.diary+' · Shadowing · '+day,text,[],false,true,shadow,null,true,day,{liveSource,selectedText:mountedSelection,diaryEntryId:entryId,externalReadingSize:true,feedbackHost:pronunciation});
   mountStudyModeAction(reading,practiceControls,'Reader');mountStudyModeAction(shadow,practiceControls,'Shadowing');
   attachRecordings(shadow);finishMount();
  }
  function attachRecordings(shadow){if(recordingsSection)shadow.append(recordingsSection);else recordingsSection=savedRecordings(day,entryId,e,shadow,row?.recording_count||0)}
  const del=b('삭제',()=>{if(!confirm('이 일기를 삭제할까요?'))return;run(async()=>{await call({action:'delete',day,entry_id:entryId});if(!current(e))return;items=items.filter(x=>entryKey(x)!==entryId);journalCursors.delete(cursorKey);if(openDraft?.key===entryId)openDraft=null;rememberCursor=()=>{};dirty=false;journal()})});
  const retryDraft=b('초안 다시 저장',()=>{if(!busy&&!draftQueue.flight&&current(e))void autosave()},'secondary');retryDraft.hidden=true;
  function paint(){if(busy)return;
   const words=picture.text.trim().match(/[^\s]+/gu)||[];wordCount.textContent=words.length+' '+(words.length===1?'word':'words');
   visibilityState.hidden=scope===(row?.visibility||'private');
   visibilityState.textContent='현재: '+visibilityLabel(row?.visibility);
   retryDraft.hidden=!saveFailed||!dirty;retryDraft.disabled=!!draftQueue.flight||!picture.text.trim()||picture.text.length>JOURNAL_MAX_CHARS;
   publish.disabled=!picture.text.trim()||picture.text.length>JOURNAL_MAX_CHARS;versions.hidden=!compared&&(!row?.corrected||draftChanged());
   if(versions.hidden){setBeforeEditing(false);version='original'}picture.formatting.hidden=version!=='original';
   picture.root.hidden=version!=='original'&&!editingBefore;picture.root.dataset.journalLayout=corrected.dataset.journalLayout=decorations.layout;corrected.hidden=version!=='corrected';comparison.hidden=version!=='compare';paintComparison();paintCorrection();
   for(const button of versions.children)button.setAttribute('aria-pressed',String(button.dataset.version===version));
   refreshReview();mountStudy(version!=='original');placePracticeSource();del.hidden=!row;
  }
  function changed(){
   updateVisibility();
   // After a rewrite the correction no longer describes this entry.
   if(version==='original'&&compared&&row?.original!==picture.text&&!journalStillCorrects(picture.text,compared.corrected)){compared=null;keptSaved='[]'}
   dirty=isDirty();decorations.refresh();paint();
   const text=picture.text;
   if(text.length>JOURNAL_MAX_CHARS)setStudioNotice(status,'일기는 최대 2,000자까지 저장할 수 있어요.','error');
   else if(dirty&&!text.trim())setStudioNotice(status,'본문을 입력하면 함께 자동 저장돼요.','info');
   else setStudioNotice(status);
   scheduleSave();
  }
  input.oninput=changed;
  titleField.oninput=()=>{
   // Allow visual wrapping without introducing newlines into the stored title.
   if(titleField.value.includes('\n')){
    const caret=titleField.selectionStart;
    titleField.value=titleField.value.replace(/\n/g,' ');
    titleField.setSelectionRange(caret,caret);
   }
   changed();
  };
  const notebookTools=typeof notebookSelectionTools==='function'&&canUseVocabulary()?notebookSelectionTools([...picture.readingRoots,correctedText],()=>({source_kind:'journal',...(row?{source_id:entryId}:{})})):null;
  del.classList.add('journal-delete-action');
  const footer=node('div','','journal-save-controls');footer.append(scopeOptions,publish);
  actions.append(editorMeta,footer);
  const correctionActions=node('div','','journal-correction-actions');
  // Left to right: 삭제, AI 다듬기, 발음 피드백, then Shadowing.
  correctionActions.append(del,correct,savedCorrection,pronunciation,practiceToggle);
  editorMeta.append(checkCorrection,retryDraft,correctionActions);
  dialog.append(picture.media,picture.message,titleRow,workspace);
  picture.heading.prepend(versions);
  practiceSource.append(picture.heading,picture.root,corrected,comparison);
  dialog.append(visLabel,actions);
  if(notebookTools)dialog.append(notebookTools);
  dialog.append(versionSpace);
  if(row)setStudioNotice(status,'저장됨','success');
  paint();
  rememberCursor=()=>{
   if(cursorOwner!==identity||identity!==qaIdentity()||!row||version!=='original'||!lesson.hidden)return;
   const mark=picture.bookmark?.();if(!mark)return;
   journalCursors.set(cursorKey,{mark});
   if(journalCursors.size>40)journalCursors.delete(journalCursors.keys().next().value);
  };
  if(row&&initialCursor&&!resumeReading&&!mode)requestAnimationFrame(()=>{
   if(!current(e)||version!=='original'||!lesson.hidden||dirty)return;
   picture.restoreBookmark?.(initialCursor.mark);
  });
  if(resumeReading&&row?.corrected){
   studioJsonRequest('learning/position?'+new URLSearchParams({kind:'journal',id:entryId}),undefined,undefined,{noStore:true})
    .then(data=>{if(current(e)&&!dirty&&data.position?.part==='corrected'&&!versions.hidden)switchVersion('corrected')}).catch(()=>{});
  }
 }
 // Use the same approved reading for the writing screen and teacher preview.
 function renderReflection(t){
  const r=t.reflection,root=node('section','','journal-reflection');
  root.setAttribute('aria-label','Today’s Reflection');
  const heading=node('div','','reflection-header'),translations=[];
  root.append(heading);
  function translated(parent,text){
   if(!text)return;
   const line=node('p',text,'reflection-translation');
   line.lang='ko';line.hidden=true;translations.push(line);parent.append(line);
  }
  if(r.quote||r.reference||r.quote_ko){
   const verse=node('blockquote','','reflection-quote');
   if(r.quote)verse.append(node('p',r.quote));
   translated(verse,r.quote_ko);
   if(r.reference)verse.append(node('cite',r.reference));
   root.append(verse);
  }
  const reading=node('div','','reflection-reading');
  renderIllustrated(reading,t.example,t.image_url,t.image_position,'오늘의 주제 사진');
  translated(reading,r.reading_ko);
  root.append(reading,node('p',t.topic,'reflection-question'));
  translated(root,t.hint);
  if(r.thought||r.thought_ko){
   const more=node('details','','reflection-thought');
   more.append(node('summary','One More Thought'),node('p',r.thought||r.thought_ko));
   if(r.thought)translated(more,r.thought_ko);
   root.append(more);
  }
  if(translations.length){
   const toggle=b('한국어',()=>{
    const show=toggle.getAttribute('aria-pressed')!=='true';
    toggle.setAttribute('aria-pressed',String(show));
    for(const line of translations)line.hidden=!show;
   },'secondary compact-action');
   toggle.setAttribute('aria-pressed','false');heading.append(toggle);
  }
  return root;
 }
 // One card for the writing screen and the teacher preview: the question first, the reading inside.
 function renderJournalPrompt(box,t){
  const summary=node('summary'),head=node('span','','journal-topic-heading'),question=node('span',studioTopicTitle(t),'journal-prompt');
  const sprout=node('img');sprout.src='/blissful-bookmark-icon.png';sprout.alt='';sprout.width=sprout.height=26;
  head.append(sprout,node('span',"Today's Reflection"));question.lang='en';
  summary.append(head,question);
  const detail=node('div','','journal-topic-detail');
  if(t.reflection)detail.append(renderReflection(t));
  else{
   appendPicture(detail,t.image_url,'오늘의 주제 사진');
   if(t.hint)detail.append(node('p',t.hint,'tiny'));
   if(t.example){const sample=node('p',t.example,'journal-topic-example');sample.lang='en';detail.append(sample)}
  }
  const extra=detail.childElementCount>0;
  // Without details or hidden lines there is nothing left to open.
  const fitTopic=()=>{if(!box.open)box.classList.toggle('journal-topic-complete',!extra&&question.scrollHeight<=question.clientHeight+1)};
  new ResizeObserver(fitTopic).observe(question);
  summary.addEventListener('click',event=>{if(box.classList.contains('journal-topic-complete'))event.preventDefault()});
  box.replaceChildren(summary,detail);
 }
 const topicManager=typeof studioDiaryTopics==='function'?studioDiaryTopics({
  allowed:()=>isTeacher()&&eligible()&&!window.studioStudentPreview,
  pictureField,renderJournalPrompt
 }):null;
 dialog.classList.add('diary-compact-dialog');
 const compactStyle=node('style',studioJournalStyles);document.head.append(compactStyle);
 mountSharedJournal({eligible,canParticipate,isTeacher,visibilityLabel,journalViewModes,journalDate,topicManager,
  openJournal,compose:()=>compose(openJournal),composeLabel,loadMine:async()=>{const {items,today}=await call();return {items,today}}});
 sync();if(typeof syncCommunityFrame==='function')syncCommunityFrame();
})();
