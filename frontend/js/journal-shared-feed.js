// The shared journal feed. The diary page passes its access checks and shared controls.
function mountSharedJournal({eligible,canParticipate,isTeacher,visibilityLabel,journalViewModes,journalDate,topicManager}){
 const node=(tag,text='',cls='')=>make(tag,cls,text);
 const b=(text,fn,cls='secondary')=>button(text,cls,fn);
 const diaryReportReasons=[['abuse','욕설·비방'],['sexual','음란·불쾌한 내용'],['privacy','개인정보 노출'],['spam','광고·도배'],['other','기타']];
 const {renderSharedEntry}=StudioJournalEditor;
 // Favbread: every shared journal, for members, visitors and the studio.
 const community=document.getElementById('sevenBeatitudes');
 if(community){
  const feed=document.getElementById('sevenBeatitudesFeed'),topic=document.getElementById('sevenBeatitudesTopic'),status=document.getElementById('sevenBeatitudesStatus'),more=document.getElementById('sevenBeatitudesMore');
  let communityEpoch=0,pageNumber=1,communityIdentity='',loading=false;
  const seenPosts=new Set(),readings=[];
  const style=node('style',`
   #sevenBeatitudesFeed .diary-feed-post{margin:0;min-width:0;overflow-wrap:anywhere}
   #sevenBeatitudesFeed .journal-shared-text{color:#24262f}
   #sevenBeatitudesFeed .journal-shared-text p+p{margin-top:.65em}
   #sevenBeatitudesFeed .diary-feed-post details summary {cursor:pointer}
   #sevenBeatitudes .board-actions{gap:6px;margin:4px 0}
   #sevenBeatitudes .board-actions label{margin:0}
   #sevenBeatitudes .board-actions input{padding:5px 8px}
   #sevenBeatitudes button{padding:6px 10px}
   #sevenBeatitudesStatus:empty{display:none}
   #sevenBeatitudes img{max-height:320px!important;margin:6px auto!important}
   #sevenBeatitudesMore {display:block;margin:8px auto}

   #sevenBeatitudesMore[hidden] {display:none}
  `);addStudioStyle(style);
  const filters=document.getElementById('sevenBeatitudesFilters'),dateFilter=node('input');
  filters.classList.add('beatitudes-filter-toolbar');filters.setAttribute('role','group');filters.setAttribute('aria-label','게시판 날짜 및 음악');
  dateFilter.type='date';dateFilter.setAttribute('aria-label','일기 날짜 검색');
  dateFilter.max=seoulDayKey();
  const dateField=journalDate(dateFilter,'날짜 검색');
  let onlyPost='',showComments=false;
  // A garden in the app opens its writer's journal here: ?page=seven-days-beatitudes&post=…
  const linked=new URLSearchParams(location.search);
  if(linked.get('page')==='seven-days-beatitudes'&&/^[0-9a-f]{64}$/.test(linked.get('post')||''))onlyPost=linked.get('post');
  // The page of a photo feed: stories over one column, the menu, then the member's own corner.
  let searching=false;
  const rail=favbreadBar('home',{home:()=>{onlyPost='';dateFilter.value='';searching=false;loadCommunity()}});
  const back=rail.querySelector('[data-feed-menu=home]'),find=b('',()=>search(!searching||!!onlyPost),'secondary journal-find');
  find.append(journalReactionIcon('M10.8 17.6a6.8 6.8 0 1 0 0-13.6 6.8 6.8 0 0 0 0 13.6ZM16 16l4.6 4.6'));find.title='날짜 검색';find.setAttribute('aria-label',find.title);
  function search(on){
   searching=on;
   if(onlyPost||!on&&dateFilter.value){onlyPost='';dateFilter.value='';void loadCommunity()}else paintSearch();
   if(on){filters.scrollIntoView({block:'center'});dateFilter.focus({preventScroll:true})}
  }
  // A member opens the date field beside 목록 and 갤러리. Everyone else always sees it.
  function paintSearch(){
   const shown=rail.hidden||searching||!!dateFilter.value;
   filters.classList.toggle('journal-search-closed',!shown);find.hidden=rail.hidden;find.setAttribute('aria-expanded',String(shown));
   back.setAttribute('aria-current',onlyPost||shown?'false':'page')
  }
  const board=document.getElementById('sevenBeatitudesBoard'),stories=node('div','','journal-feed-stories'),aside=node('aside','','journal-feed-aside'),center=node('div','','journal-feed-center');
  const me=node('div','','journal-feed-me'),avatar=node('span','','profile-avatar'),myName=node('strong'),suggested=node('section','','journal-feed-suggested neighbor-surface');
  avatar.setAttribute('aria-hidden','true');me.append(avatar,myName);suggested.hidden=true;
  center.append(...[...board.children].filter(part=>part.id!=='sevenBeatitudesFilters'&&part!==topic));
  aside.append(me,document.getElementById('sevenBeatitudesFilters'),topic,suggested);
  board.append(stories,rail,aside,center);
  function paintMember(){
   const member=eligible()&&!isTeacher();
   for(const part of [rail,me])part.hidden=!member;
   if(member&&typeof paintMyAvatar==='function'){paintMyAvatar(avatar);paintMyAvatar(rail.querySelector('.journal-member-photo')||avatar);myName.textContent=journalMemberName()}
   if(!member){suggested.replaceChildren();suggested.hidden=true}
   paintSearch();
  }
  // Today and this week in words, older days by date.
  const feedDay=day=>{const days=Math.round((Date.parse(seoulDayKey())-Date.parse(day))/864e5);return days===0?'오늘':days>0&&days<7?days+'일 전':day};
  const resetDate=b('전체 보기',()=>{onlyPost='';dateFilter.value='';dateFilter.focus();loadCommunity()});
  resetDate.hidden=true;
  dateFilter.addEventListener('change',()=>{onlyPost='';loadCommunity()});
  const soundtrack=journalFeedMusic(feed,b,()=>currentStudioView==='sevenBeatitudes'&&!community.classList.contains('hidden'),journalSoundPreferences(qaIdentity),{autoplay:false});
  const sound=node('div','','journal-sound');sound.hidden=true;sound.append(soundtrack.toggle,soundtrack.volume);
  let feedMode='list',detail=null;
  // One entry opened by itself reads in the single column.
  const inGallery=()=>feedMode==='gallery'&&!onlyPost&&!detail;
  const feedModes=node('div','','journal-modes');feedModes.setAttribute('role','group');feedModes.setAttribute('aria-label','일기 보기 방식');
  for(const [id,name] of journalViewModes){
   const button=b(name,()=>{feedMode=id;journalPreferences().set('favbread-view',id);paintFeedMode()});button.dataset.mode=id;feedModes.append(button);
  }
  function paintFeedMode(){
   closeActions();
   for(const button of feedModes.children)button.setAttribute('aria-pressed',String(button.dataset.mode===feedMode));
   feed.classList.toggle('journal-gallery',inGallery());
   for(const control of feed.querySelectorAll('.diary-feed-detail'))control.hidden=!inGallery()&&control!==detail?.control;
  }
  // Keep the live card (including comments and music) rather than refetching the entry.
  function openDetail(card,writing,control){
   if(!inGallery())return;
   detail={card,control,offset:card.getBoundingClientRect().top};
   for(const sibling of feed.children)if(sibling!==card)sibling.hidden=true;
   stories.hidden=aside.hidden=feedModes.hidden=true;
   more.hidden=true;paintFeedMode();control.textContent='갤러리로 돌아가기';
   detail.restore=writing?.openForDetail();control.focus({preventScroll:true});card.scrollIntoView({block:'start'});
  }
  function closeDetail(){
   if(!detail)return;
   const {card,control,restore,offset}=detail;detail=null;
   for(const sibling of feed.children)sibling.hidden=false;
   stories.hidden=feedModes.hidden=!!onlyPost;aside.hidden=false;
   more.hidden=!hasMore;control.textContent='원본 보기';restore?.();
   paintFeedMode();control.focus({preventScroll:true});
   window.scrollBy(0,card.getBoundingClientRect().top-offset);
  }
  let hasMore=false;
  const editTopic=b('',()=>window.openDiaryTopics(dateFilter.value||seoulDayKey()));
  editTopic.dataset.studyIcon='edit';editTopic.hidden=true;
  editTopic.title='일기 주제 관리';editTopic.setAttribute('aria-label',editTopic.title);
  filters.replaceChildren(dateField.wrapper,resetDate,editTopic);
  // How the feed is shown stands beside its name.
  const viewTools=node('div','','journal-feed-tools');viewTools.append(sound,find,feedModes);community.querySelector('.journal-heading').append(viewTools);
  const clearFeed=()=>{if(detail)closeDetail();hasMore=false;closeActions();if(typeof disposeInlineStudy==='function')disposeInlineStudy(feed);soundtrack.clear();sound.hidden=true;communityEpoch++;loading=false;pageNumber=1;seenPosts.clear();readings.length=0;feed.replaceChildren();topic.replaceChildren();topic.hidden=true;reports.replaceChildren();reports.hidden=true;more.hidden=true;status.textContent=''};
  function syncCommunity(){const id=qaIdentity();editTopic.hidden=!topicManager?.sync();if(id!==communityIdentity){clearFeed();communityIdentity=id;feedMode=journalPreferences().get('favbread-view','list')==='gallery'?'gallery':'list';paintFeedMode()}paintMember();dateField.wrapper.hidden=!!onlyPost;feedModes.hidden=stories.hidden=!!onlyPost||!!detail;}
  // Likes and comments are the only actions below an entry. The heart likes it; the number beside it
  // lists who did, as in a photo app. Names and comments load when opened.
  function addReactions(card,item){
   const owner=qaIdentity(),active=()=>card.isConnected&&currentStudioView==='sevenBeatitudes'&&owner===qaIdentity();
   const row=node('div','','diary-feed-reactions'),message=node('p','','tiny');
   message.setAttribute('role','status');
   let likes=item.likes||0,liked=!!item.liked,liking=false;
   const likers=node('div','','diary-likers');likers.id='favbread-likers-'+(++actionsId);likers.hidden=true;likers.setAttribute('role','group');likers.setAttribute('aria-label','좋아하는 사람');
   let likersRequest=0;
   const like=b('',async()=>{
    if(liking||!active())return;
    liking=true;like.disabled=true;
    try{
     const result=await studioJsonRequest('diary/community/like',{post:item.post_key,liked:!liked},undefined,{failureMessage:'좋아요를 저장하지 못했습니다.'});
     if(!active())return;
     liked=result.liked;likes=result.likes;message.textContent='';paint();
     if(!likers.hidden)void showLikers();
    }catch(err){if(active())message.textContent=err.message}
    finally{liking=false;like.disabled=!canParticipate(owner)}
   },'diary-feed-reaction');
   async function showLikers(){
    const request=++likersRequest,names=node('div');
    names.hidden=true;likers.append(names);
    try{
     await window.studioFriends.likers(names,item.post_key);
     if(request===likersRequest&&active()){names.hidden=false;likers.replaceChildren(names);message.textContent=''}else names.remove();
    }catch(err){if(request===likersRequest&&active()){message.textContent=err.message;foldLikers()}}
   }
   function foldLikers(){likersRequest++;likers.hidden=true;likers.replaceChildren();likeCount.setAttribute('aria-expanded','false')}
   const likeCount=b('',()=>{
    if(!likers.hidden)return foldLikers();
    likers.hidden=false;likeCount.setAttribute('aria-expanded','true');void showLikers();
   },'diary-feed-like-count');
   likeCount.setAttribute('aria-expanded','false');likeCount.setAttribute('aria-controls',likers.id);
   like.disabled=!canParticipate(owner);
   like.append(journalReactionIcon(journalReactionPaths.like));
   function paint(){
    likeCount.textContent=likes;likeCount.disabled=!likes||!canParticipate(owner)||!window.studioFriends;
    likeCount.setAttribute('aria-label','좋아하는 사람 '+likes+'명');
    if(!likes)foldLikers();
    like.setAttribute('aria-pressed',String(liked));
    like.setAttribute('aria-label',(liked?'좋아요 취소':'좋아요')+' · '+likes);
   }
   const ask=async data=>{
    const result=await studioJsonRequest('diary/community/comments?post='+encodeURIComponent(item.post_key),data?{post:item.post_key,...data}:undefined,undefined,{noStore:true,failureMessage:'댓글을 불러오지 못했습니다.'});
    return result.comments.map(c=>({...c,name:c.display_name,badge:c.owner?'작성자':''}))
   };
   const talk=studioComments.create({
    count:item.comments||0,active:()=>owner===qaIdentity(),toggleClass:'diary-feed-reaction',counted:n=>{item.comments=n},
    load:()=>ask(),remove:c=>ask({action:'delete',id:c.id}),
    ...(canParticipate(owner)?{add:(text,extra)=>ask({action:'add',text,parent:extra.parent}),like:(c,liked)=>ask({action:'like',id:c.id,liked})}:{}),
    ...(owner.startsWith('student:')?{report:(anchor,c)=>openReport(anchor,item,c.id)}:{})
   });
   talk.toggle.dataset.openComments='';
   paint();row.append(like,likeCount,talk.toggle);card.append(row,message,likers);
  }
  let openedActions=null,actionsId=0;
  // Reporting opens in place under the entry or comment it names.
  function openReport(anchor,item,commentId=''){
   const form=node('form','','diary-report-form'),message=node('p','','diary-report-status'),label=node('label','신고 이유'),reason=node('select'),identity=qaIdentity();
   const previous=anchor.parentElement.querySelector(':scope > .diary-report-form');
   if(previous){previous.querySelector('select')?.focus();return}
   reason.required=true;reason.append(new Option('선택해 주세요',''),...diaryReportReasons.map(([value,name])=>new Option(name,value)));
   const send=submitButton('신고하기','primary'),cancel=b('취소',()=>form.remove());
   message.setAttribute('role','status');label.append(reason);form.append(label,send,cancel,message);
   form.onsubmit=async event=>{
    event.preventDefault();if(send.disabled||!reason.value||identity!==qaIdentity())return;
    send.disabled=true;message.textContent='';
    try{
     await studioJsonRequest('diary/community/report',{post:item.post_key,comment:commentId,reason:reason.value},undefined,{failureMessage:'신고를 접수하지 못했습니다.'});
     if(!form.isConnected||identity!==qaIdentity())return;
     form.replaceChildren(message);message.textContent='신고가 접수되었어요. 확인 후 처리할게요.';
    }catch(err){if(form.isConnected)message.textContent=err.message}
    finally{send.disabled=false}
   };
   anchor.after(form);reason.focus({preventScroll:true});form.scrollIntoView({block:'nearest'});
  }
  // Open reports stay above the board until each one is kept or taken down.
  const reports=node('section','','diary-reports');reports.hidden=true;reports.setAttribute('aria-label','신고된 글');topic.before(reports);
  function paintReports(items){
   reports.hidden=!items.length;reports.replaceChildren();if(!items.length)return;
   const note=node('p','','tiny');note.setAttribute('role','alert');
   reports.append(node('h2','신고된 글 '+items.length));
   for(const report of items){
    const row=node('div','','diary-report-row'),copy=node('div','','diary-report-copy'),actions=node('div','','diary-report-actions');
    copy.append(node('strong',(report.comment?'댓글':'게시글')+' · '+report.display_name+' · '+report.day),
     node('p',report.text,'diary-report-text'),node('p','신고 '+report.count+'건 · '+report.reasons.join(', '),'tiny'));
    const decide=async action=>{
     const buttons=reports.querySelectorAll('button');for(const button of buttons)button.disabled=true;note.textContent='';
     try{
      const result=await studioJsonRequest('diary/community/reports',{post:report.post,comment:report.comment,action},undefined,{failureMessage:'처리하지 못했습니다.'});
      if(!isTeacher())return;
      if(action==='remove')await loadCommunity();else paintReports(result.items);
     }catch(err){note.textContent=err.message;for(const button of buttons)button.disabled=false}
    };
    const remove=b(report.comment?'댓글 삭제':'게시판에서 내리기',()=>{
     if(confirm(report.comment?'댓글을 삭제할까요?':'게시판에서 내릴까요? 학생의 개인 일기는 그대로 남습니다.'))decide('remove');
    },'secondary diary-report-remove');
    actions.append(b('유지',()=>decide('keep')),remove);row.append(copy,actions);reports.append(row);
   }
   reports.append(note);
  }
  async function loadReports(token){
   if(!isTeacher())return;
   try{
    const data=await studioJsonRequest('diary/community/reports',undefined,undefined,{noStore:true,failureMessage:'신고 목록을 불러오지 못했습니다.'});
    if(token===communityEpoch&&isTeacher())paintReports(data.items||[]);
   }catch(err){if(token===communityEpoch&&isTeacher())status.textContent=err.message}
  }
  function closeActions(restore=false){
   if(!openedActions)return;
   const {trigger,panel}=openedActions;
   openedActions=null;panel.hidden=true;trigger.setAttribute('aria-expanded','false');
   if(restore&&trigger.isConnected)trigger.focus({preventScroll:true});
  }
  function dismissOutside(event){
   if(openedActions&&!openedActions.root.contains(event.target))closeActions();
  }
  document.addEventListener('pointerdown',dismissOutside,true);
  document.addEventListener('focusin',dismissOutside);
  window.addEventListener('blur',()=>closeActions());
  window.addEventListener('resize',()=>closeActions(true));
  function postOptions(buttons){
   const root=node('div','','diary-feed-actions'),panel=node('div','','post-options');
   const trigger=studioMoreControl(b('',()=>panel.hidden?open():closeActions(true),'post-more'),'게시글 더보기');
   panel.id='favbread-options-'+(++actionsId);panel.hidden=true;
   trigger.setAttribute('aria-controls',panel.id);
   trigger.setAttribute('aria-expanded','false');
   panel.setAttribute('role','group');panel.setAttribute('aria-label','게시글 작업');
   for(const button of buttons)button.classList.add('post-options-item');
   panel.append(...buttons);root.append(trigger,panel);
   function open(last=false){
    closeActions();
    openedActions={root,trigger,panel};
    panel.hidden=false;trigger.setAttribute('aria-expanded','true');
    const r=trigger.getBoundingClientRect();
    panel.classList.toggle('above',innerHeight-r.bottom<panel.offsetHeight+8&&r.top>innerHeight-r.bottom);
    buttons[last?buttons.length-1:0].focus({preventScroll:true});
   }
   root.onkeydown=event=>{
    if(event.key==='Escape'&&!panel.hidden){
     event.preventDefault();event.stopPropagation();closeActions(true);return;
    }
    if(!['ArrowUp','ArrowDown','Home','End'].includes(event.key))return;
    if(panel.hidden&&['Home','End'].includes(event.key))return;
    event.preventDefault();
    if(panel.hidden){open(event.key==='ArrowUp');return}
    const index=buttons.indexOf(document.activeElement),step=event.key==='ArrowUp'?-1:1;
    const next=event.key==='Home'?0:event.key==='End'?buttons.length-1:(index+step+buttons.length)%buttons.length;
    buttons[next].focus();
   };
   panel.addEventListener('click',event=>{if(event.target.closest('button'))closeActions(true)},true);
   return root;
  }
  // Everything except likes and comments lives in the ⋮ menu.
  function editPost(item){
   if(currentStudioView==='sevenBeatitudes'&&eligible())view('studentJournalPage',false,{journalPane:'community-entry:'+item.edit_entry_id});
  }
  function publicPostActions(card,item,feedback,study){
   const identity=qaIdentity(),active=()=>card.isConnected&&identity===qaIdentity()&&currentStudioView==='sevenBeatitudes';
   const buttons=[...study];
   if(item.visibility==='public'){
    const share=b('Instagram에 공유',()=>void shareFavbreadPost(b,item,card,active),'diary-feed-share');
    share.append(journalLineIcon(journalInstagramMark));
    buttons.push(share);
   }
   if(!item.can_delete){
    if(identity.startsWith('student:')){
     const report=b('신고',()=>{if(active())openReport(card.querySelector('.diary-feed-heading'),item)});
     report.setAttribute('aria-label','게시글 신고');buttons.push(report);
    }
    return buttons.length?postOptions(buttons):null;
   }
   if(item.edit_entry_id){
    const edit=b('수정',()=>{if(active())editPost(item)},'diary-feed-edit');
    edit.setAttribute('aria-label','게시글 수정');buttons.unshift(edit);
   }
   const remove=b('삭제',async()=>{
    if(!active()||remove.disabled||!confirm('게시글을 삭제할까요? 개인 일기는 나만 보기로 보관됩니다.'))return;
    for(const button of buttons)button.disabled=true;
    feedback.textContent='';
    try{
     await studioJsonRequest('diary/community/delete',{post:item.post_key},undefined,{failureMessage:'게시글을 삭제하지 못했습니다.'});
     if(active())await loadCommunity();
    }catch(err){if(active())feedback.textContent=err.message||'게시글을 삭제하지 못했습니다.'}
    finally{for(const button of buttons)button.disabled=false}
   },'diary-feed-delete');
   remove.setAttribute('aria-label','게시글 삭제');buttons.push(remove);
   return postOptions(buttons);
  }
  function showTopic(t){
   topic.hidden=!t;topic.replaceChildren();
   if(!t)return;
   // English first: the title, the start of its body and the photo. The arrow opens the rest and the
   // Korean. The sample answer never shows on the board.
   const [title,...rest]=t.topic.split('\n'),text=rest.join('\n').trim();
   const head=node('div','','community-topic-heading'),copy=node('div','','community-topic-copy'),question=node('h3',title);
   const day=t.day||dateFilter.value||seoulDayKey();
   if(t.image_url){const photo=node('img','','community-topic-photo');photo.src=t.image_url;photo.alt='주제 사진';head.append(photo)}
   question.lang='en';
   copy.append(node('p','오늘의 주제 · '+Number(day.slice(5,7))+'월 '+Number(day.slice(8,10))+'일','community-topic-date'),question);
   if(text){const body=node('p',text,'community-topic-body');body.lang='en';copy.append(body)}
   const hint=node('p',t.hint||'','community-topic-hint');copy.append(hint);
   head.append(copy);topic.append(head);
   const footer=node('div','','community-topic-footer'),actions=node('div','','community-topic-actions');
   const toggle=b('',()=>fold(toggle.getAttribute('aria-expanded')==='true'),'community-topic-toggle');
   function fold(folded){
    hint.hidden=folded||!t.hint;copy.classList.toggle('community-topic-folded',folded);studioFoldControl(toggle,!folded);
   }
   fold(true);
   // One way in. The editor opens with this topic and can switch to a free one.
   if(eligible()&&day===seoulDayKey())
    actions.append(b('일기쓰기',()=>{if(eligible())view('studentJournalPage',false,{journalPane:{mode:'topic',day}})}));
   footer.append(actions,toggle);topic.append(footer);
   new ResizeObserver(()=>{
    if(!copy.classList.contains('community-topic-folded')||!copy.clientWidth)return;
    toggle.hidden=!t.hint&&[...copy.children].every(part=>part.scrollHeight<=part.clientHeight+1);
   }).observe(copy);
  }
  // Update the prompt in place. Keep feed playback, scroll and unposted comments.
  window.addEventListener('studio-topics-changed',async event=>{
   const day=dateFilter.value||seoulDayKey(),token=communityEpoch;
   if(!event.detail?.published?.includes(day)||currentStudioView!=='sevenBeatitudes'||!isTeacher())return;
   try{
    const data=await studioJsonRequest('student/diary/topic?day='+encodeURIComponent(day),undefined,undefined,{noStore:true});
    if(token===communityEpoch&&isTeacher())showTopic(data.topic);
   }catch(err){if(token===communityEpoch&&isTeacher())status.textContent=err.message}
  });
  async function loadCommunity(append=false){
   syncCommunity();if(!append){clearFeed();paintFeedMode()}if(loading||currentStudioView!=='sevenBeatitudes')return;
   if(!append){dateField.sync();resetDate.hidden=!dateFilter.value||!!onlyPost;soundtrack.restore()}
   const token=++communityEpoch,identity=qaIdentity();loading=true;more.disabled=true;status.textContent='불러오는 중…';
   // The stories take their row at once, so the menu under them does not move when the journals arrive.
   const early=!append&&!isTeacher()&&!onlyPost&&window.studioStories;if(early)early.mount(stories);
   try{
    const data=await studioJsonRequest('diary/community?page='+pageNumber+(onlyPost?'&post='+onlyPost:dateFilter.value?'&day='+encodeURIComponent(dateFilter.value):''),undefined,undefined,{noStore:true,failureMessage:'게시판을 불러오지 못했습니다.'});
    if(token!==communityEpoch||identity!==qaIdentity()||currentStudioView!=='sevenBeatitudes')return;
    if(!append){showTopic(onlyPost?null:data.topic);void loadReports(token);if(!early&&!isTeacher()&&!onlyPost)void window.studioStories?.mount(stories);if(!append&&eligible()&&!isTeacher())void window.studioFriends?.suggest(suggested,data.items)}
    for(const item of data.items){
     if(seenPosts.has(item.post_key))continue;seenPosts.add(item.post_key);
     const card=node('article','','journal-card diary-feed-post'),heading=node('div','','journal-card-heading diary-feed-heading');
     // The writer's chosen border becomes the card's own single border.
     if(item.card_design?.layout)card.dataset.journalLayout=item.card_design.layout;
     const name=item.display_name||'회원';
     const headingTitle=node('h3',item.topic_title||'Daily Beatitude');
     if(item.visibility!=='member_only'&&typeof item.search_path==='string'&&/^\/public\/journal\/[0-9a-f]{64}$/.test(item.search_path)){
      const link=node('a',headingTitle.textContent);link.href=item.search_path;link.style.color='inherit';headingTitle.replaceChildren(link);
     }
     const author=node('div','','journal-card-meta diary-feed-identity'),written=node('div','','diary-feed-written'),byline=node('div','','diary-feed-byline');
     const initial=node('span','','diary-feed-initial');initial.dataset.initial=Array.from(name)[0].toUpperCase();initial.setAttribute('aria-hidden','true');
     if(/^\/api\/diary\/community\/photo\?post=[0-9a-f]{64}$/.test(item.author_photo||'')){
      const photo=node('img','','diary-feed-photo');photo.src=item.author_photo;photo.alt='';photo.width=photo.height=32;photo.loading='lazy';
      photo.onerror=()=>photo.replaceWith(initial);byline.append(photo);
     }else byline.append(initial);
     byline.append(node('strong',name));
     if(item.real_name)byline.append(node('span',item.real_name,'tiny diary-real-name'));
     if(identity.startsWith('student:')&&!item.can_delete&&!item.studio_author&&window.studioFriends)
      window.studioFriends.author(byline,item.post_key,name,item.follow);
     const date=node('time',feedDay(item.day),'diary-feed-date');date.dateTime=date.title=item.day;
     written.append(byline,date);author.append(written);
     const caption=node('div','','diary-feed-caption');caption.append(headingTitle);
     if(item.visibility==='member_only')caption.append(node('span',visibilityLabel(item.visibility),'diary-feed-visibility'));
     // The mood sits on the name's line, just left of ⋮.
     const mood=journalMoodBadge(item.card_design?.mood);
     if(mood)author.append(mood);
     heading.append(author);
     const body=node('div','','journal-card-body diary-feed-body'),tools=node('div','','diary-feed-tools'),main=node('div','','diary-feed-main');
     main.append(body);card.append(heading,main);
     renderSharedEntry(body,item);
     const reading=body.querySelector('.journal-shared-text'),study=[];
     let postStudy;
     if(reading)journalCardPage(reading);
     const writing=reading?journalReading(node,b,reading,{onFold:()=>postStudy?.closePractice()}):null;
     readings.push({card,writing});
     const detailControl=b('원본 보기',()=>detail?closeDetail():openDetail(card,writing,detailControl),'secondary diary-feed-detail');
     detailControl.hidden=!inGallery();main.prepend(detailControl);
     body.addEventListener('click',event=>{
      if(inGallery()&&!event.target.closest('a,button,input,select,textarea,iframe,video,audio')&&!getSelection()?.toString())openDetail(card,writing,detailControl);
     });
     if(item.visibility!=='member_only'&&reading&&typeof notebookSelectionTools==='function'&&typeof canUseVocabulary==='function'&&canUseVocabulary()){
      const host=node('div');
      main.append(notebookSelectionTools([reading],{source_kind:'community'},{bookmarkHost:host,wholePost:String(item.corrected||'').trim()}));
      const scrap=host.firstElementChild;
      if(scrap){scrap.append(node('span','스크랩'));study.push(scrap)}
     }
     if(reading&&String(item.corrected||'').trim()&&typeof passagePractice==='function'&&(canUseVocabulary()||qaIdentity()==='teacher')){
      postStudy=passagePractice(headingTitle.textContent,[reading],{prepare:()=>writing.setPractising(true),onClose:()=>writing.setPractising(false)});main.append(postStudy);
      const launcher=postStudy.querySelector('.study-shadow-toggle,.study-practice-toggle');
      if(launcher)study.push(launcher);
     }
     const decorations=body.querySelector(':scope > .journal-decoration-toggle');
     if(decorations)study.push(decorations);
     const feedback=node('p','','community-delete-error');feedback.setAttribute('role','alert');
     const options=publicPostActions(card,item,feedback,study);
     if(options){heading.append(options);body.append(feedback)}
     soundtrack.add(card,item.music,tools);
     addReactions(main,item);
     // Hearts, comments, the entry's song and the fold arrow share one row below the page.
     const reactions=main.querySelector('.diary-feed-reactions');
     if(tools.childElementCount)reactions.append(tools);
     if(writing)reactions.append(writing.fold);
     reactions.after(caption);
     feed.append(card);if(detail)card.hidden=true;
     if(showComments&&onlyPost===item.post_key)reactions.querySelector('[data-open-comments]')?.click();
    }
    soundtrack.resolve(data.items);
    sound.hidden=!feed.querySelector('.feed-music');
    if(!feed.children.length)feed.append(node('p',dateFilter.value?'선택한 날짜에 공유된 일기가 없어요.':'아직 공유된 일기가 없어요.','sub'));
    hasMore=!!data.has_more;more.hidden=!hasMore||!!detail;pageNumber++;status.textContent='';
   }catch(err){if(token===communityEpoch&&identity===qaIdentity())status.textContent=err.message}
   finally{if(token===communityEpoch){loading=false;more.disabled=false}}
  }
  studioFoldControl(more,false);more.setAttribute('aria-label','다음 글 불러오기');more.title='다음 글 불러오기';
  paintFeedMode();
  more.onclick=()=>loadCommunity(true);
  new MutationObserver(()=>{if(community.classList.contains('hidden')){onlyPost=dateFilter.value='';clearFeed()}}).observe(community,{attributes:true,attributeFilter:['class','hidden']});
  // One writer's entry, opened from their page.
  function openPost(key,comments=false){
   onlyPost=key;showComments=comments;dateFilter.value='';
   if(currentStudioView==='sevenBeatitudes')void loadCommunity();else view('sevenBeatitudes')
  }
  // The whole board, without a date chosen earlier: a new entry must be in view.
  function openBoard(){onlyPost='';dateFilter.value='';searching=false;if(currentStudioView==='sevenBeatitudes')void loadCommunity();else view('sevenBeatitudes')}
  window.studioSevenBeatitudes={openBoard,load:loadCommunity,sync:syncCommunity,openPost};
 }
}
