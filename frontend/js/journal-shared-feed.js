// The shared journal feed. The diary page passes its access checks and shared controls.
function mountSharedJournal({eligible,canParticipate,isTeacher,visibilityLabel,journalViewModes,journalDate,topicManager,openJournal,compose,composeLabel,loadMine}){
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
   #sevenBeatitudes .diary-comments p{margin:2px 0;line-height:1.5}
   #sevenBeatitudes .diary-comments .learning-feedback{padding:5px 0;margin:0;background:transparent;border:0;box-shadow:none}
   #sevenBeatitudes .diary-comments .board-actions{margin:0}
   #sevenBeatitudes .diary-comments .board-actions button{background:none;border:0;padding:3px 6px;font-size:.85rem}
   #sevenBeatitudes .diary-comments textarea{min-height:0;line-height:1.4;padding:6px 8px}
   #sevenBeatitudes .diary-comments p:empty{display:none}
   #sevenBeatitudes img{max-height:320px!important;margin:6px auto!important}
   #sevenBeatitudesMore {display:block;margin:8px auto}

   #sevenBeatitudesMore[hidden] {display:none}
  `);document.head.append(style);
  const filters=document.getElementById('sevenBeatitudesFilters'),dateFilter=node('input');
  filters.classList.add('beatitudes-filter-toolbar');filters.setAttribute('role','group');filters.setAttribute('aria-label','게시판 날짜 및 음악');
  dateFilter.type='date';dateFilter.setAttribute('aria-label','일기 날짜 검색');
  dateFilter.max=seoulDayKey();
  const dateField=journalDate(dateFilter,'날짜 검색');
  let onlyPost='',showComments=false;
  // A garden in the app opens its writer's journal here: ?page=seven-days-beatitudes&post=…
  const linked=new URLSearchParams(location.search);
  if(linked.get('page')==='seven-days-beatitudes'&&/^[0-9a-f]{64}$/.test(linked.get('post')||''))onlyPost=linked.get('post');
  const menuIcon=(control,path)=>{control.prepend(journalReactionIcon(path));return control};
  // The page of a photo feed: a menu of icons, stories over one narrow column, then the member's own corner.
  let kept=null,seenAt=0;
  const back={onclick(){onlyPost='';dateFilter.value='';loadCommunity()}};
  const menu=favbreadMenu({active:'feed',go:{feed:()=>back.onclick(),compose,archive:()=>openJournal('archive')}});
  const rail=menu.rail,mine=node('div','','journal-month');mine.hidden=true;
  community.querySelector('.hero').append(menu.top);
  const board=document.getElementById('sevenBeatitudesBoard'),stories=node('div','','journal-feed-stories'),aside=node('aside','','journal-feed-aside'),center=node('div','','journal-feed-center');
  const me=node('div','','journal-feed-me'),avatar=node('span','','profile-avatar'),myName=node('strong'),suggested=node('section','','journal-feed-suggested neighbor-surface');
  const messages=menuIcon(b('메시지',()=>window.studioFriends?.openTab('messages'),'secondary journal-feed-messages'),'M21 3 10 14M21 3l-7 18-4-7-7-4Z');messages.id='favbreadMessages';
  avatar.setAttribute('aria-hidden','true');me.append(avatar,myName);suggested.hidden=true;
  center.append(...[...board.children].filter(part=>part.id!=='sevenBeatitudesFilters'&&part!==topic));
  aside.append(me,mine,document.getElementById('sevenBeatitudesFilters'),topic,suggested);
  board.append(rail,stories,aside,center,messages);
  function paintMember(){
   const member=eligible()&&!isTeacher();
   for(const part of [rail,me,messages,menu.top])part.hidden=!member;
   community.classList.toggle('favbread-shell',member);menu.label(composeLabel());if(member)menu.paint();
   if(member&&typeof paintMyAvatar==='function'){paintMyAvatar(avatar);myName.textContent=journalMemberName()}
   if(!member){suggested.replaceChildren();suggested.hidden=true;mine.replaceChildren();mine.hidden=true}
   menu.current(onlyPost?'':'feed');
  }
  // Today and this week in words, older days by date.
  const feedDay=day=>{const days=Math.round((Date.parse(seoulDayKey())-Date.parse(day))/864e5);return days===0?'오늘':days>0&&days<7?days+'일 전':day};
  const resetDate=b('전체 보기',()=>{onlyPost='';dateFilter.value='';dateFilter.focus();loadCommunity()});
  resetDate.hidden=true;
  dateFilter.addEventListener('change',()=>{onlyPost='';loadCommunity()});
  const soundtrack=journalFeedMusic(feed,b,()=>currentStudioView==='sevenBeatitudes'&&!community.classList.contains('hidden'),journalSoundPreferences(qaIdentity));
  const sound=node('div','','journal-sound');sound.hidden=true;sound.append(soundtrack.toggle,soundtrack.volume);
  let feedMode='gallery';
  // One entry opened by itself reads in the single column.
  const inGallery=()=>feedMode==='gallery'&&!onlyPost;
  const heading=community.querySelector('.community-page-heading h1>span');
  const feedModes=node('div','','journal-modes');feedModes.setAttribute('role','group');feedModes.setAttribute('aria-label','일기 보기 방식');
  for(const [id,name] of journalViewModes){
   const button=b(name,()=>{feedMode=id;paintFeedMode()});button.dataset.mode=id;feedModes.append(button);
  }
  function paintFeedMode(){
   closeActions();
   for(const button of feedModes.children)button.setAttribute('aria-pressed',String(button.dataset.mode===feedMode));
   feed.classList.toggle('journal-gallery',inGallery());
   for(const {card,writing} of readings)if(card.isConnected)writing?.setGallery(inGallery());
  }
  const editTopic=b('',()=>window.openDiaryTopics(dateFilter.value||seoulDayKey()));
  editTopic.dataset.studyIcon='edit';editTopic.hidden=true;
  editTopic.title='일기 주제 관리';editTopic.setAttribute('aria-label',editTopic.title);
  filters.replaceChildren(dateField.wrapper,resetDate,editTopic,feedModes,sound);
  const clearFeed=()=>{closeActions();if(typeof disposeInlineStudy==='function')disposeInlineStudy(feed);soundtrack.clear();sound.hidden=true;communityEpoch++;loading=false;pageNumber=1;seenPosts.clear();readings.length=0;feed.replaceChildren();topic.replaceChildren();topic.hidden=true;reports.replaceChildren();reports.hidden=true;more.hidden=true;status.textContent=''};
  function syncCommunity(){const id=qaIdentity();editTopic.hidden=!topicManager?.sync();if(id!==communityIdentity){clearFeed();communityIdentity=id}paintMember();dateField.wrapper.hidden=!!onlyPost;feedModes.hidden=!!onlyPost||eligible()&&!isTeacher();heading.textContent=isTeacher()?'Shared Journals':eligible()?'커뮤니티':'Favbread'}
  // Likes and comments are the only actions below an entry. The heart likes it; the number beside it
  // lists who did, as in a photo app. Names and comments load when opened.
  function addReactions(card,item){
   const owner=qaIdentity(),active=()=>card.isConnected&&currentStudioView==='sevenBeatitudes'&&owner===qaIdentity();
   const row=node('div','','diary-feed-reactions'),section=node('div','','diary-comments'),list=node('div'),message=node('p','','tiny');
   message.setAttribute('role','status');section.id='favbread-comments-'+(++actionsId);section.hidden=true;
   const likers=node('div','','diary-likers');likers.id='favbread-likers-'+actionsId;likers.hidden=true;likers.setAttribute('role','group');likers.setAttribute('aria-label','좋아하는 사람');
   let likersRequest=0;
   let likes=item.likes||0,liked=!!item.liked,total=item.comments||0,liking=false,busy=false,loaded=false;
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
   const comment=b('',()=>{
    section.hidden=!section.hidden;comment.setAttribute('aria-expanded',String(!section.hidden));
    if(!section.hidden&&!loaded)requestComments();
   },'diary-feed-reaction');
   comment.setAttribute('aria-expanded','false');comment.setAttribute('aria-controls',section.id);
   like.disabled=!canParticipate(owner);
   const commentCount=node('span');
   like.append(journalReactionIcon(journalReactionPaths.like));comment.append(journalReactionIcon(journalReactionPaths.comment),commentCount);
   function paint(){
    likeCount.textContent=likes;likeCount.disabled=!likes||!canParticipate(owner)||!window.studioFriends;
    likeCount.setAttribute('aria-label','좋아하는 사람 '+likes+'명');
    if(!likes)foldLikers();
    commentCount.textContent=total;
    like.setAttribute('aria-pressed',String(liked));
    like.setAttribute('aria-label',(liked?'좋아요 취소':'좋아요')+' · '+likes);comment.setAttribute('aria-label','댓글 · '+total);
   }
   paint();row.append(like,likeCount,comment);
   const input=node('textarea');input.rows=1;input.maxLength=1000;input.setAttribute('aria-label','댓글 작성');
   const send=b('댓글 등록',()=>{if(!input.value.trim()||busy)return;requestComments({action:'add',text:input.value})});
   section.append(list);
   if(canParticipate(owner)){const composer=node('div','','diary-comment-composer');composer.append(input,send);section.append(composer)}
   card.append(row,message,likers,section);
   function render(comments){
    list.replaceChildren();
    for(const comment of comments){
     const entry=node('div','','learning-feedback diary-comment-row'),actions=node('div','','board-actions diary-comment-actions');
     const copy=node('div','','diary-comment-copy');copy.append(node('strong',comment.display_name,'diary-comment-author'));
     // Only the teacher receives the registered name behind a nickname.
     if(comment.real_name)copy.append(node('span',comment.real_name,'tiny diary-real-name'));
     copy.append(node('p',comment.text));entry.append(copy);
     if(canParticipate(owner)){
      const like=b((comment.liked?'♥':'♡')+(comment.likes?' '+comment.likes:''),()=>requestComments({action:'like',id:comment.id,liked:!comment.liked}));
      like.setAttribute('aria-label',comment.liked?'좋아요 취소':'댓글 좋아요');like.setAttribute('aria-pressed',String(comment.liked));actions.append(like);
     }else if(comment.likes)actions.append(node('span','♡ '+comment.likes,'tiny'));
     if(comment.can_delete)actions.append(b('삭제',()=>{if(confirm('댓글을 삭제할까요?'))requestComments({action:'delete',id:comment.id})}));
     else if(owner.startsWith('student:')){
      const report=b('신고',()=>openReport(entry,item,comment.id));
      report.setAttribute('aria-label',comment.display_name+' 댓글 신고');actions.append(report);
     }
     if(actions.children.length)entry.append(actions);list.append(entry);
    }
   }
   async function requestComments(data){
    if(busy||!active())return;busy=true;send.disabled=true;
    try{
     const result=await studioJsonRequest('diary/community/comments?post='+encodeURIComponent(item.post_key),data?{post:item.post_key,...data}:undefined,undefined,{noStore:true,failureMessage:'댓글을 불러오지 못했습니다.'});if(!active())return;
     loaded=true;total=result.comments.length;paint();render(result.comments);if(data?.action==='add')input.value='';message.textContent='';
    }catch(err){if(active())message.textContent=err.message}finally{busy=false;send.disabled=false}
   }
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
    const photo=root.closest('article')?.querySelector('.journal-shared-text img');
    if(photo&&panel.querySelector('.diary-feed-share'))photo.loading='eager';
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
  function publicPostActions(card,item,feedback,study){
   const identity=qaIdentity(),active=()=>card.isConnected&&identity===qaIdentity()&&currentStudioView==='sevenBeatitudes';
   const buttons=[...study];
   if(item.visibility==='public'){
    const share=b('SNS 공유',async()=>{
     if(share.disabled||!active())return;
     share.disabled=true;
     try{await shareFavbreadPost(item,card,active,feedback)}
     finally{share.disabled=false}
    },'diary-feed-share');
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
    const edit=b('수정',()=>{
     if(active()&&eligible())view('studentJournalPage',false,{journalPane:'community-entry:'+item.edit_entry_id});
    },'diary-feed-edit');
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
  // The member's own month, beside the feed on wide screens. A day opens in 내 일기장.
  async function loadMonth(){
   if(!eligible()||isTeacher()||!matchMedia('(min-width:1040px)').matches)return;
   const identity=qaIdentity();
   try{
    const {items,today}=await loadMine();if(identity!==qaIdentity())return;
    const paint=month=>mine.replaceChildren(favbreadMonth({items,month,today,picked:'',onMonth:paint,
     onDay:day=>items.some(x=>x.day===day)?openJournal({mode:'archive',day}):compose()}));
    paint(today.slice(0,7));mine.hidden=false;
   }catch{mine.hidden=true}
  }
  // Coming back from writing or 내 일기장 finds the feed where it was left.
  window.addEventListener('scroll',()=>{if(currentStudioView==='sevenBeatitudes')seenAt=scrollY},{passive:true});
  function enter(){
   const held=kept;kept=null;
   if(!held||held.owner!==qaIdentity()||Date.now()-held.at>600000||!feed.children.length)return loadCommunity();
   syncCommunity();soundtrack.restore();void loadMonth();
   requestAnimationFrame(()=>requestAnimationFrame(()=>{if(currentStudioView==='sevenBeatitudes')window.scrollTo({top:held.y,behavior:'instant'})}));
  }
  async function loadCommunity(append=false){
   syncCommunity();if(!append){clearFeed();feed.classList.toggle('journal-gallery',inGallery())}if(loading||currentStudioView!=='sevenBeatitudes')return;
   if(!append){dateField.sync();resetDate.hidden=!dateFilter.value||!!onlyPost;soundtrack.restore()}
   const token=++communityEpoch,identity=qaIdentity();loading=true;more.disabled=true;status.textContent='불러오는 중…';
   try{
    const data=await studioJsonRequest('diary/community?page='+pageNumber+(onlyPost?'&post='+onlyPost:dateFilter.value?'&day='+encodeURIComponent(dateFilter.value):''),undefined,undefined,{noStore:true,failureMessage:'게시판을 불러오지 못했습니다.'});
    if(token!==communityEpoch||identity!==qaIdentity()||currentStudioView!=='sevenBeatitudes')return;
    if(!append){showTopic(onlyPost?null:data.topic);void loadReports(token);if(!isTeacher()&&!onlyPost)void window.studioStories?.mount(stories);if(!append&&eligible()&&!isTeacher())void window.studioFriends?.suggest(suggested,data.items);if(!onlyPost)void loadMonth()}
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
      window.studioFriends.author(byline,item.post_key,name);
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
     const writing=reading?journalReading(node,b,reading,{gallery:inGallery(),onFold:()=>postStudy?.closePractice()}):null;
     readings.push({card,writing});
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
     heading.append(journalFullView(node,b,{title:headingTitle.textContent,meta:name+' · '+item.day,render:host=>{renderSharedEntry(host,item);host.querySelector(':scope>.journal-decoration-toggle')?.remove()}}));
     soundtrack.add(card,item.music,tools);
     addReactions(main,item);
     // Hearts, comments, the entry's song and the fold arrow share one row below the page.
     const reactions=main.querySelector('.diary-feed-reactions');
     if(tools.childElementCount)reactions.append(tools);
     if(writing)reactions.append(writing.fold);
     // Writing is read from its title down.
     main.prepend(caption);
     feed.append(card);
     if(showComments&&onlyPost===item.post_key)reactions.querySelector('[aria-controls]').click();
    }
    soundtrack.resolve(data.items);
    sound.hidden=!feed.querySelector('.feed-music');
    if(!feed.children.length)feed.append(node('p',dateFilter.value?'선택한 날짜에 공유된 일기가 없어요.':'아직 공유된 일기가 없어요.','sub'));
    more.hidden=!data.has_more;pageNumber++;status.textContent='';
   }catch(err){if(token===communityEpoch&&identity===qaIdentity())status.textContent=err.message}
   finally{if(token===communityEpoch){loading=false;more.disabled=false}}
  }
  studioFoldControl(more,false);more.setAttribute('aria-label','다음 글 불러오기');more.title='다음 글 불러오기';
  paintFeedMode();
  more.onclick=()=>loadCommunity(true);
  const forget=()=>{kept=null;onlyPost=dateFilter.value='';clearFeed()};
  new MutationObserver(()=>{
   if(!community.classList.contains('hidden')||kept)return;
   if(currentStudioView==='studentJournalPage'&&eligible()&&!isTeacher()&&!onlyPost&&!dateFilter.value&&!loading&&seenPosts.size){
    closeActions();if(typeof suspendInlineStudy==='function')suspendInlineStudy();soundtrack.pause();
    kept={owner:qaIdentity(),y:seenAt,at:Date.now()};
   }else forget();
  }).observe(community,{attributes:true,attributeFilter:['class','hidden']});
  // Anywhere else, the held feed is dropped.
  const journalPage=document.getElementById('studentJournalPage');
  if(journalPage)new MutationObserver(()=>{if(kept&&!['studentJournalPage','sevenBeatitudes'].includes(currentStudioView))forget()}).observe(journalPage,{attributes:true,attributeFilter:['class','hidden']});
  // One writer's entry, opened from their page.
  function openPost(key,comments=false){
   kept=null;
   onlyPost=key;showComments=comments;dateFilter.value='';
   if(currentStudioView==='sevenBeatitudes')void loadCommunity();else view('sevenBeatitudes')
  }
  // The whole board, without a date chosen earlier: a new entry must be in view.
  function openBoard(){kept=null;onlyPost='';dateFilter.value='';if(currentStudioView==='sevenBeatitudes')void loadCommunity();else view('sevenBeatitudes')}
  window.studioSevenBeatitudes={openBoard,load:enter,sync:syncCommunity,openPost};
 }
}
