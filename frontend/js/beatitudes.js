// Toofish: independent public marketing feed; no access to member board.
let dailyRows=[],dailyPage=1,dailyAdminRows=[],dailyAdminPage=1,dailyOwner=null,dailyAdminOwner=null,dailyRequest=0,dailyAdminRequest=0;
let dailyAuthor={username:'Blissful',avatar:null};
let dailyPopupId=null,dailyPopupFromAdmin=false;
const dailyCategoryInfo={"Daily Quotes":{"label":"Daily Quotes (지혜 한소절)","slug":"quotes"},"Daily English":{"label":"Daily Conversation (일상의 대화)","slug":"conversation"},"Business English":{"label":"Business English (업무 소통)","slug":"business"},"Movie English":{"label":"Movie Clips (영화 표현)","slug":"movie"},"Book Recommendations (책과 함께 커피한잔)":{"label":"Book Recommendations (커피와 읽을 책)","slug":"books"},"Studio news":{"label":"Studio News (새 소식)","slug":"news"}};
function dailyCategoryLabel(value){return dailyCategoryInfo[value]?.label||value||""}
function dailyCategoryChip(value){const info=dailyCategoryInfo[value];return make("span","pill daily-category-chip"+(info?" daily-cat-"+info.slug:""),dailyCategoryLabel(value))}
function syncDailyCategoryColor(select){for(const info of Object.values(dailyCategoryInfo))select.classList.remove("daily-cat-"+info.slug);const info=dailyCategoryInfo[select.value];if(info)select.classList.add("daily-cat-"+info.slug)}
const dailyDemo=[{id:'demo-daily-1',source:'직접 작성',category:'Daily English',title:'속마음을 털어놓다, 영어로 어떻게 말할까요?',expression:'Get it off your chest.',content:'마음속에 담아두었던 이야기를 털어놓는다는 표현이에요.\n\nExample: If something is bothering you, get it off your chest.\n무언가 마음에 걸린다면 솔직히 털어놓아 봐요.',published:true,cta:true,created:Date.now()/1000,url:''},{id:'demo-daily-2',source:'직접 작성',category:'Business English',title:'직장인이 알아두면 좋은 영어 표현',expression:"Let's touch base.",content:"Let's touch base next week.\n다음 주에 다시 연락해서 이야기해요.",published:true,cta:true,created:Date.now()/1000-86400,url:''}];
function dailyLocal(){try{const v=previewStore.getItem('blissful-daily-beatitudes-v1');return v?JSON.parse(v):dailyDemo.slice()}catch{return dailyDemo.slice()}}
function dailyLocalSave(rows){previewStore.setItem('blissful-daily-beatitudes-v1',JSON.stringify(rows))}
function dailyMediaInfo(source,url){if(source==='직접 작성')return {url:'',embed:''};let u;try{u=new URL(url)}catch{throw Error('올바른 SNS 게시물 URL을 입력해 주세요.')}if(u.protocol!=='https:'||u.username||u.password||u.port)throw Error('HTTPS 게시물 URL을 입력해 주세요.');const host=u.hostname.toLowerCase(),parts=u.pathname.split('/').filter(Boolean);let id='',kind='';if(source==='YouTube'){if(host==='youtu.be')id=parts[0];else if(['youtube.com','www.youtube.com','m.youtube.com'].includes(host)){kind=parts[0];id=kind==='watch'?u.searchParams.get('v'):['shorts','embed','live'].includes(kind)?parts[1]:''}if(!/^[A-Za-z0-9_-]{11}$/.test(id||''))throw Error('YouTube 영상 또는 Shorts URL을 입력해 주세요.');return {url:'https://www.youtube.com/'+(kind==='shorts'?'shorts/'+id:'watch?v='+id),embed:'https://www.youtube-nocookie.com/embed/'+id,vertical:kind==='shorts'}}if(source==='Instagram'){if(['instagram.com','www.instagram.com'].includes(host)&&['p','reel','reels','tv'].includes(parts[0])&&/^[A-Za-z0-9_-]{3,80}$/.test(parts[1]||'')){kind=parts[0]==='reels'?'reel':parts[0];const base='https://www.instagram.com/'+kind+'/'+parts[1]+'/';return {url:base,embed:base+'embed/',vertical:true}}throw Error('Instagram 공개 게시물 또는 Reels URL을 입력해 주세요.')}if(source==='TikTok'){if(['tiktok.com','www.tiktok.com','m.tiktok.com'].includes(host)&&/^@[A-Za-z0-9._]+$/.test(parts[0]||'')&&parts[1]==='video'&&/^\d{5,30}$/.test(parts[2]||''))return {url:'https://www.tiktok.com/'+parts.slice(0,3).join('/'),embed:'https://www.tiktok.com/player/v1/'+parts[2],vertical:true};throw Error('TikTok 전체 영상 URL을 입력해 주세요.')}throw Error('지원하지 않는 콘텐츠 출처입니다.')}
function dailyMonthOptions(){const select=$('#dailyMonth');syncMonthOptions(select,dailyRows);if(select.options[0]?.value==='all')select.options[0].textContent='전체 월'}
function dailyTrial(){if(!admin&&!student)$('#guestTrialOpen').click()}
$('#dailyFooterTrial').onclick=dailyTrial;
function dailyDeleteButton(post,fromAdmin=false){
 const feedback=make('p','community-delete-error');feedback.setAttribute('role','alert');
 const control=button('삭제','danger',async()=>{
  if(control.disabled||!canManagePosts()||!confirm('이 콘텐츠를 삭제할까요?'))return;
  const owner=communityOwner();control.disabled=true;feedback.textContent='';
  try{
   if(local){dailyLocalSave(dailyLocal().filter(row=>row.id!==post.id));saveComments(localComments().filter(c=>c.post_id!=='daily:'+post.id))}
   else await api('admin/daily-beatitudes/delete',{id:post.id});
   if(owner!==communityOwner()||!canManagePosts())return;
   if($('#dailyAdminForm').elements.id.value===post.id)dailyAdminReset();
   if(dailyPopupId===post.id&&$('#dailyPostPopup')?.open)$('#dailyPostPopup').close();
   await (fromAdmin?loadDailyAdmin():loadDaily());
  }catch(e){if(owner===communityOwner()&&control.isConnected)feedback.textContent=e.message||'게시글을 삭제하지 못했습니다.'}
  finally{control.disabled=false}
 });
 const fragment=document.createDocumentFragment();fragment.append(control,feedback);return fragment;
}
// A small gap where the Korean explanation begins, whether the text is plain or rich.
const hangul=/[가-힣]/;
function markKoreanStart(body){
 let english=false;
 for(const node of [...body.childNodes]){
  const text=node.textContent;
  if(node.nodeType===Node.TEXT_NODE){
   const at=text.split('\n').findIndex(line=>hangul.test(line)),before=text.split('\n').slice(0,Math.max(at,0)).join('\n');
   if(at>0&&/[a-z]/i.test(before)){
    const korean=make('span','daily-text-korean',text.slice(before.length+1));
    node.textContent=before;node.after(korean);return;
   }
  }
  if(hangul.test(text)){if(english&&node.matches?.('div,p'))node.classList.add('daily-text-korean');return}
  english||=/[a-z]/i.test(text);
 }
}
// Aggregate counts are supplied only by the admin endpoint. Keep them out of member cards.
const toofishStatsHint='상세 조회·단어 추가: 집계 시작 이후 누적 · 스크랩: 현재 보관 중인 회원 (전체 글 또는 사진)';
function dailyPostStats(p){
 if(!canManagePosts()||!p.engagement)return null;
 const {views,scrappers,vocabulary_adds}=p.engagement,number=n=>Number(n).toLocaleString('ko-KR');
 const row=make('div','tiny daily-engagement','상세 조회 '+number(views)+'회 · 스크랩 '+number(scrappers)+'명 · 단어 추가 '+number(vocabulary_adds)+'회');
 row.title=toofishStatsHint;return row;
}
// Count detail opens, not list rendering, refresh responses, preview cards or polling.
const toofishViewCooldown=30*60*1000,toofishOpened=new Map();
function recordDailyView(post){
 if(!post.published||local||admin||config.review||publicPage||window.studioStudentPreview||document.hidden)return;
 if(config.public&&navigator.webdriver)return;
 let stored={};const key='blissful.toofish.views.v1',now=Date.now();
 try{
  if(localStorage.getItem('blissful.analytics.consent.v1')==='no'||localStorage.getItem('blissful.analytics.internal.v1')==='1')return;
  stored=JSON.parse(sessionStorage.getItem(key)||'{}')||{};
 }catch{}
 if(now-Math.max(toofishOpened.get(post.id)||0,Number(stored[post.id])||0)<toofishViewCooldown)return;
 toofishOpened.set(post.id,now);
 // Only post IDs and recent timestamps, with no cross-session tracking identifier.
 try{
  const recent=Object.fromEntries(Object.entries({...stored,[post.id]:now}).filter(([,t])=>now-t<toofishViewCooldown).sort((a,b)=>b[1]-a[1]).slice(0,100));
  sessionStorage.setItem(key,JSON.stringify(recent));
 }catch{}
 // This optional background write must never delay reading or re-check a session.
 void studioJsonRequest('daily-beatitudes/view',{post_id:post.id},'POST',{keepalive:true}).catch(()=>{});
}
function dailyPostCard(p,open=false,slide=0){const card=make('article','daily-post'),meta=make('div','daily-meta');meta.append(dailyCategoryChip(p.category),make('span','tiny',p.source),make('span','tiny',new Date(p.created*1000).toLocaleDateString('ko-KR',{timeZone:'Asia/Seoul',day:'numeric',month:'long',year:'numeric'})));if(canManagePosts())meta.append(make('span','tiny',p.published?'공개':'비공개 초안'));card.append(meta);const engagement=dailyPostStats(p);if(engagement)card.append(engagement);card.classList.toggle('daily-expanded',open);card.dataset.postId=p.id;const toggle=()=>{if(!open&&!postEditorActive('inlineDailyEditor'))openDailyPostPopup(p)};const headings=[];if(p.expression)headings.push(make('h3','daily-expression-toggle',p.expression));const postTitle=make(p.expression?'h4':'h3');if(open)postTitle.textContent=p.title;else{const titleButton=button(p.title,'daily-title-toggle',toggle);titleButton.setAttribute('aria-haspopup','dialog');titleButton.title='게시글 전체 보기';postTitle.append(titleButton);}headings.push(postTitle);const body=make('div','daily-text');const intro=p.slides?.length?withoutSwipeLine(p.content):p.content;if(open||(!p.rich&&intro.length<=160))renderRich(body,intro,p.rich);else if(p.slides?.length)body.textContent=intro;else body.textContent=intro.slice(0,160)+(intro.length>160?'…':'');if(open&&p.rich&&p.slides?.length)dropSwipeLine(body);markKoreanStart(body);const media=postMedia(p),cover=pdfCover(p);if(cover&&open)media.prepend(cover);const layout=postContentLayout(body,media,headings);layout.classList.toggle('daily-folded-content',!open);layout.addEventListener('click',e=>{if(!open&&!e.target.closest('a,button,input,textarea,select,label,iframe,video,audio,[contenteditable]')&&!String(window.getSelection()?.toString()||''))toggle()});if(open&&p.rich)for(const img of layout.querySelectorAll('.post-inline-previews > .inline-image-preview'))img.hidden=true;const files=p.attachment&&open?(cover?postPdfOpenButton(p):attachButton(p.attachment,'student_board',{daily_id:p.id})):null,tools=[];if(files){if(cover){tools.push(files);const pdf=postPdfFile(p),others=attachmentList(p.attachment,{daily_id:p.id}).filter(file=>file.name!==pdf.name||file.file!==pdf.file);for(const file of others)layout.querySelector('.post-text-column').append(downloadAttachmentButton(file,'student_board'))}else if(files.matches('button')){const name=files.textContent;files.textContent=(p.attachment.name.match(/\.(\w+)$/)?.[1].toUpperCase()||'파일');files.setAttribute('aria-label',name);files.title=name;tools.push(files)}else layout.querySelector('.post-text-column').append(files)}card.append(layout);if(cover&&!open){card.classList.add('has-pdf-cover');const frame=make('div','post-pdf-media');frame.append(cover);layout.before(frame);layout.after(postPdfCardActions(p))}let pdfWords=null;if(open){pdfWords=postPdfWords(p);if(pdfWords){card.append(pdfWords);tools.unshift(pdfWords.addAll)}}if(p.cards?.length){const gallery=studioCardGallery(p.cards,!open);if(!open){gallery.classList.add('daily-popup-preview');gallery.setAttribute('role','button');gallery.setAttribute('tabindex','0');gallery.setAttribute('aria-label','카드뉴스 전체 보기');gallery.onclick=toggle;gallery.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();toggle()}}}card.append(gallery)}if(p.slides?.length){card.classList.add('has-slides');const pictures=postSlides(p,slide,open);layout.before(pictures);
 // In the list the buttons and the song are their own block: under the picture on a phone, below the words on a computer.
 if(!open)pictures.after(make('div','post-slides-side'));if(pictures.words)layout.after(pictures.words);
 // On a computer the opened post shows the picture larger. A phone already has it edge to edge.
 if(!open)pictures.querySelector('.post-slides-track').addEventListener('click',()=>{if(matchMedia('(min-width:901px)').matches)toggle()})}if(p.studio_video&&!local){const video=regularPostPlayer(p,'daily');video.addEventListener('play',()=>document.dispatchEvent(new Event('studio:study-playback')));card.append(video)}addPostMusic(card,p,open);const actions=make('div','daily-actions');if(p.published&&(!open||!canCommentOnPosts()))actions.append(boardTalk(p,false,true).toggle);const slides=card.querySelector(':scope > .post-slides');if(!slides&&canUseVocabulary()&&p.published)meta.append(keptPostBookmark(p,scrapBookmark(control=>saveDailyScrap(p,control),!!p.scrapped)));
if(open&&!slides&&p.published&&!local&&canUseVocabulary()&&studioLearningInteractive()&&scrapLessonCuts(p).length)card.append(cover?postStudyButton(p,'secondary pdf-study-action'):scrapWholeButton(p.id,p.title,'secondary'));
if(open&&(p.content?.trim()||p.slides?.some(s=>s.text||s.words?.length)||cover&&p.pdf_cuts?.some(c=>c.text?.trim()))&&(canUseVocabulary()||qaIdentity()==='teacher')){
 if(canUseVocabulary()&&p.published)card.append(notebookSelectionTools([body],notebookOrigin('toofish',p.id),{vocabularyOnly:true}));
 const practice=slides?{
  selectionRoots:()=>[body,...slides.words?.querySelectorAll('.post-word-text strong')||[]],
  text:()=>{
   const picture=p.slides[slides.slideAt?.()||0];
   return [picture.text,...(picture.words||[]).map(w=>w.expression),body.innerText].filter(Boolean).join('\n\n');
  }
 }:cover&&p.pdf_cuts?.some(c=>c.text?.trim())?{text:()=>(pdfWords?.currentCuts()||p.pdf_cuts).map(c=>c.text).filter(Boolean).join('\n\n')}:{};
 const study=passagePractice(p.title,[body],practice);card.append(study);
 slides?.addEventListener('picturechange',()=>study.closePractice());pdfWords?.addEventListener('pdfpagechange',()=>study.closePractice());
 tools.splice(tools[0]===files?0:tools.length?1:0,0,study.querySelector('.study-shadow-toggle'));study.querySelector('.source-study-actions').remove();
}
if(p.published){const thanks=postThanksControl(p,true);if(thanks)actions.append(thanks)}const menu=slides?document.createDocumentFragment():actions;if(p.published&&p.shareable!==false)menu.append(...postSlideShareControls(p),...shareControls(p,'daily-beatitudes',{copy:!!slides}));if(slides&&open)actions.append(...tools);else actions.prepend(...tools);if(!slides){actions.classList.add('source-study-actions','post-tools');const thanks=actions.querySelector('.post-thanks-button');if(thanks)actions.append(thanks)}if(slides){postSlideActions(actions,slides.tools);const side=card.querySelector(':scope > .post-slides-side');if(side)side.prepend(actions);else placePictureActions(p,slides,actions,layout,menu)}else{const player=card.querySelector(':scope > .source-study-tools');player?player.before(actions):card.append(actions)}if(canManagePosts()&&!open){const tools=menu;if(socialShareable(p,'daily-beatitudes'))tools.append(button('SNS 발행','secondary',()=>openRegularSocial(p,'daily')));if(!local)(slides?tools:meta).append(button('AI 학습 문제','secondary',()=>openContentQuestionEditor(p)));tools.append(button('Edit','secondary',()=>dailyAdminEdit(p,card)),dailyDeleteButton(p));}if(canManagePosts()&&open)menu.append(dailyDeleteButton(p,dailyPopupFromAdmin));if(slides){const keep=canUseVocabulary()&&p.published?button(p.scrapped?keptPostAction(p)[0]:'글 전체 스크랩','secondary',p.scrapped?keptPostAction(p)[1]:()=>saveDailyScrap(p,keep)):null;if(keep&&p.scrapped&&keep.textContent==='공부하기')keep.dataset.postKept='1';postSlideHeader(p,meta,postSlideMenu(p,[keep,...menu.childNodes]))}if(!slides&&(p.source==='직접 작성'||p.cards?.length||p.studio_video))card.append(studioCopyrightLine());if(p.published&&open&&canCommentOnPosts())card.append(boardTalk(p,false,true).panel);appendEditFeedback(card,dailyEditFeedback,p.id);return card}
$('#boardSearchActivity').onchange=()=>{boardViewState(false).page=1;renderBoardPage(false)};$('#dailySearchActivity').onchange=()=>{dailyPage=1;renderDaily()};
// The next episode of the same series opens in the same window, from its first picture.
function openNextEpisode(id){
 const next=dailyRows.find(p=>p.id===id);if(!next)return;
 dailyListSlides(id)?.showSlide?.(0);openDailyPostPopup(next);
 $('#dailyPostPopupBody').scrollTop=0;$('#dailyPostPopup').scrollTop=0;
}
const dailyListSlides=id=>[...$('#dailyPosts').children].find(card=>card.dataset.postId===id)?.querySelector(':scope > .post-slides');
// Reading gives the member's Greenhouse sunlight: a post counts once it has been open for a few
// seconds and its end was on screen. Nothing has to be pressed. The plant shows what it was given.
function rewardPostReading(post,end){
 if(!student||admin||student.guest_trial||local||config.review||!post?.published||!('IntersectionObserver' in window))return;
 const id=qaIdentity(),since=Date.now();
 const watch=new IntersectionObserver(entries=>{
  if(!entries.some(entry=>entry.isIntersecting))return;
  watch.disconnect();
  setTimeout(()=>{
   if(end.isConnected&&id===qaIdentity()&&!document.hidden)learningApi('garden',{post:post.id}).then(d=>{if(end.isConnected&&id===qaIdentity())return StudioFlow.moment(d.gain)}).catch(()=>{});
  },Math.max(0,5000-(Date.now()-since)));
 });
 watch.observe(end);
}
function openDailyPostPopup(p,fromAdmin=false){
 const dialog=$('#dailyPostPopup'),body=$('#dailyPostPopupBody');if(!dialog||!p)return;
 const newlyOpened=!dialog.open||dailyPopupId!==p.id;
 const slide=(dialog.open&&dailyPopupId===p.id?body.querySelector('.post-slides'):dailyListSlides(p.id))?.slideAt?.()||0;
 dailyPopupId=p.id;dailyPopupFromAdmin=fromAdmin;
 if(!dialog.dataset.ready){dialog.dataset.ready='1';$('#dailyPostPopupClose').onclick=()=>dialog.close();dialog.addEventListener('close',()=>{if(dialog.open)return;const read=body.querySelector('.post-slides')?.slideAt?.();if(read!==undefined)dailyListSlides(dailyPopupId)?.showSlide?.(read);dailyPopupId=null;dailyPopupFromAdmin=false;disposeInlineStudy(body);clearPostMusic(true);body.replaceChildren();playPostMusic(false)});dialog.addEventListener('click',e=>{if(e.target===dialog){const r=dialog.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dialog.close()}})}
 disposeInlineStudy(body);clearPostMusic(true);const card=dailyPostCard(p,true,slide),layout=card.querySelector('.post-content-layout'),textColumn=layout.querySelector('.post-text-column'),comments=card.querySelector(':scope > .cmt-panel'),mediaPane=make('div','daily-popup-media-pane'),textPane=make('div','daily-popup-text-pane');
 const addMedia=(node,kind)=>{const tile=make('div','daily-popup-media-tile '+kind);tile.append(node);mediaPane.append(tile)};
 const seen=new Set();
 for(const img of [...textColumn.querySelectorAll('.post-inline-previews > img'),...textColumn.querySelectorAll('.daily-text img')]){const url=img.getAttribute('src');if(url&&seen.has(url)){img.remove();continue}if(url)seen.add(url);img.hidden=false;img.loading='eager';addMedia(img,'popup-image-tile')}
 // Their emptied row would stay as a blank band above the words.
 for(const row of textColumn.querySelectorAll('.post-inline-previews'))if(!row.childElementCount)row.remove();
 const linkColumn=layout.querySelector('.post-link-column');if(linkColumn)for(const thumb of [...linkColumn.children])addMedia(thumb,'popup-link-tile');
 for(const figure of [...card.querySelectorAll(':scope > .studio-card-gallery > figure')]){const img=figure.querySelector('img');if(img)img.loading='eager';addMedia(figure,'popup-image-tile')}
 const slides=card.querySelector(':scope > .post-slides');if(slides)addMedia(slides,'popup-slides-tile');
 const video=card.querySelector(':scope > video');if(video)addMedia(video,'popup-video-tile');
 const meta=card.querySelector(':scope > .daily-meta');const header=dialog.querySelector('.daily-popup-header');
 // Who and when share one row with the close button.
 header.querySelector('.daily-meta')?.remove();header.classList.toggle('has-slides',!!slides);if(meta)$('#dailyPostPopupClose').before(meta);
 if(slides){
  const title=textColumn.querySelector(':scope > h4')||textColumn.querySelector(':scope > h3');
  const split=p.title?.indexOf(' · ');
  if(title&&split>0&&title.textContent===p.title){
   title.replaceChildren(p.title.slice(0,split),make('span','picture-subtitle',p.title.slice(split+3)));
  }

 }
 const song=slides?.querySelector('.post-music');
 textPane.append(textColumn);
 for(const child of [...card.children])if(child!==layout&&child!==comments&&!child.matches('.studio-card-gallery'))textPane.append(child);
 const pdfWords=textPane.querySelector(':scope > .post-pdf-words'),pdfActions=textPane.querySelector(':scope > .daily-actions'),pdfStudy=textPane.querySelector(':scope > .pdf-study-action');
 if(pdfWords&&pdfActions){pdfWords.before(pdfActions);if(pdfStudy)pdfWords.before(pdfStudy)}
 if(mediaPane.querySelector('.post-pdf-cover')&&p.published&&!student&&!admin&&studioLearningInteractive()){
  const signIn=postPracticeSignIn,preview=make('div','reading-actions');
  preview.append(button('Shadowing','secondary',signIn));if(p.pdf_cuts?.some(c=>c.text?.trim()))preview.append(button('공부하기','secondary',signIn));
  pdfActions?.after(preview);
 }
 card.replaceChildren(textPane);const count=mediaPane.childElementCount;if(count){const columns=count===1?1:Math.ceil(Math.sqrt(count));mediaPane.style.setProperty('--media-columns',columns);mediaPane.style.setProperty('--media-rows',Math.ceil(count/columns));card.classList.add('popup-has-media');card.append(mediaPane)}
 if(comments){comments.dispatchEvent(new Event('studio:comments-open'));comments.classList.add('daily-popup-comments');if(!comments.querySelector('.daily-popup-comments-title'))comments.prepend(make('h3','daily-popup-comments-title','댓글'));card.classList.add('popup-has-comments');card.append(comments)}
 body.replaceChildren(card);
 const readingEnd=make('span','daily-reading-end');readingEnd.setAttribute('aria-hidden','true');textPane.append(readingEnd);rewardPostReading(p,readingEnd);
 if(p.published&&!fromAdmin&&StudioFlow.writes()){
  if(slides){
   const actions=textPane.querySelector('.picture-actions');
   const study=slides.words?.querySelector('.post-slides-study');
   learningActions(actions,{study,dialog});
  }else if(p.content?.trim()){
   const write=StudioFlow.writeButton(p.title,()=>textColumn.querySelector('.daily-text')?.innerText||p.content);
   const tools=textPane.querySelector('.daily-actions'),bar=make('div');
   const lesson=p.pdf_cuts?.some(c=>c.words?.length);
   const study=pdfStudy?null:lesson&&!local?postStudyButton(p):readingStudyButton(p.title,p.content,notebookOrigin('toofish',p.id));
   if(!p.attachment){
    const bookmark=meta.querySelector('.notebook-bookmark'),shadow=tools.querySelector('.study-shadow-toggle');
    if(bookmark){bookmark.classList.add('reading-bookmark');bar.append(bookmark)}
    if(shadow){bar.classList.add('source-study-actions');bar.append(shadow)}
    tools.prepend(write);
   }
   learningActions(bar,{study,dialog});
   if(p.attachment){bar.append(write);tools.after(bar)}
   else tools.before(bar);
  }
 }
 if(song)meta.querySelector('.post-slides-more').before(song);
 if(!dialog.open){dialog.showModal();dialog.scrollTop=0;$('#dailyPostPopupClose').focus({preventScroll:true})}
 if(newlyOpened&&!fromAdmin)recordDailyView(p);
 // The list falls silent before the opened post starts its own music.
 document.dispatchEvent(new Event('studio:journal-preview'));playPostMusic(true);
}
function refreshDailyPostPopup(rows,fromAdmin=false){
 const dialog=$('#dailyPostPopup');if(!dialog?.open||dailyPopupFromAdmin!==fromAdmin)return;
 const post=rows.find(p=>p.id===dailyPopupId);if(!post){dialog.close();return}
 const panes=['#dailyPostPopupBody','.daily-popup-media-pane','.daily-popup-text-pane','.daily-popup-comments'];
 const top=dialog.scrollTop,offsets=panes.map(key=>dialog.querySelector(key)?.scrollTop||0);
 openDailyPostPopup(post,fromAdmin);
 dialog.scrollTop=top;
 panes.forEach((key,i)=>{const pane=dialog.querySelector(key);if(pane)pane.scrollTop=offsets[i]});
}

function renderDaily(keepPlace=false){if(dailyOwner!==communityOwner())return;preservePostEditor('inlineDailyEditor');const rows=dailyRows.filter(r=>(!student||ownBoardActivity(r,$('#dailySearchActivity').value))&&($('#dailyCategory').value==='all'||r.category===$('#dailyCategory').value)&&($('#dailyMonth').value==='all'||boardMonthKey(r.created)===$('#dailyMonth').value)&&matchesSearch($('#dailySearch').value,r.title,r.expression,r.content,r.category,dailyCategoryLabel(r.category),r.source)).sort((a,b)=>b.created-a.created);const batch=studioListPage(rows,dailyPage,5);dailyPage=batch.page;const el=$('#dailyPosts'),previous=keepPlace?[...el.children]:[];
 const positions=new Map(previous.map(card=>[card.dataset.postId,card.querySelector(':scope > .post-slides')?.slideAt?.()||0]));
 const anchor=previous.find(card=>{const r=card.getBoundingClientRect();return card.dataset.postId&&r.bottom>0&&r.top<innerHeight});
 const anchorTop=anchor?.getBoundingClientRect().top;
 clearPostMusic(false);el.replaceChildren();$('#dailyCount').textContent='총 '+rows.length+'개'+(local?' · 데모 예시':'');if(!rows.length)el.append(make('p','sub','검색 조건에 맞는 게시글이 없습니다.'));for(const p of batch.items)el.append(dailyPostCard(p,false,positions.get(p.id)||0));playPostMusic(false);studioPager($('#dailyPager'),batch,p=>{dailyPage=p;renderDaily()});
 // Refreshing a save or comment is not navigation. Keep the visible post at its original screen offset.
 if(anchor){const current=[...el.children].find(card=>card.dataset.postId===anchor.dataset.postId);
  if(current){const delta=current.getBoundingClientRect().top-anchorTop;if(Math.abs(delta)>1)window.scrollBy({top:delta,behavior:'instant'})}
 }
}
async function loadDaily(){preservePostEditor('inlineDailyEditor');const role=canManagePosts(),owner=communityOwner(),request=++dailyRequest,current=()=>request===dailyRequest&&owner===communityOwner()&&role===canManagePosts();let author;if(dailyOwner!==owner){dailyOwner=owner;dailyRows=[];dailyPage=1;$('#dailyPosts').replaceChildren();$('#dailyCount').textContent='';}try{const rows=local?dailyLocal().filter(r=>canManagePosts()||r.published).map(p=>({...p,comments:canCommentOnPosts()?localComments().filter(c=>c.post_id==='daily:'+p.id).map(localCommentFields):[],scrapped:!!student&&extraRows().some(r=>r.kind==='scrap'&&r.owner===student.id&&r.post_id==='daily:'+p.id)})):await api(role?'admin/daily-beatitudes':'daily-beatitudes').then(r=>{author=r.author;return r.posts});if(!current())return;dailyAuthor=author||dailyAuthor;dailyRows=rows;dailyMonthOptions();$('#dailySeries')?.replaceChildren(...[...new Set(rows.map(p=>p.series).filter(Boolean))].map(name=>new Option(name,name)));if(sharedTarget.page==='daily-beatitudes'&&sharedTarget.post){const sorted=dailyRows.slice().sort((a,b)=>b.created-a.created),i=sorted.findIndex(p=>p.id===sharedTarget.post);if(i>=0){dailyPage=1+Math.floor(i/5);const target=sorted[i];sharedTarget.post='';renderDaily();
 // The content home hands over the picture it was showing.
 const slide=Number(new URLSearchParams(location.search).get('slide'));if(slide>1&&slide<=(target.slides?.length||0))dailyListSlides(target.id)?.showSlide?.(slide-1);
 openDailyPostPopup(target);
 // 댓글 on the content home opens the post at its comments.
 if(sharedTarget.comments){sharedTarget.comments=false;$('#dailyPostPopupBody .daily-popup-comments')?.scrollIntoView({block:'start'})}
 return;}}renderDaily(true);refreshDailyPostPopup(dailyRows)}catch(e){if(current()){$('#dailyPosts').textContent=e.message;$('#dailyCount').textContent=''}}}
// Search and filters stay behind one icon beside the title (owner request, December 30, 2026). Closing shows every post again.
const dailySearchToggle=button('','daily-search-toggle',()=>{
 const filters=$('#dailyFeed .daily-filters'),open=filters.classList.toggle('daily-search-closed')===false;
 dailySearchToggle.setAttribute('aria-expanded',String(open));
 if(open){$('#dailyFilters').scrollIntoView({block:'nearest'});$('#dailySearch').focus();return}
 const fields=[...filters.querySelectorAll('select,input')];
 if(fields.every(f=>f.value===(f.id==='dailySearch'?'':'all')))return;
 for(const f of fields)f.value=f.id==='dailySearch'?'':'all';
 syncDailyCategoryColor($('#dailyCategory'));dailyPage=1;renderDaily();
});
dailySearchToggle.id='dailySearchToggle';dailySearchToggle.setAttribute('aria-label','게시글 검색');dailySearchToggle.setAttribute('aria-expanded','false');
dailySearchToggle.setAttribute('aria-controls','dailyFilters');dailySearchToggle.append(teacherActionIcon('search'));
$('#dailyFilters').classList.add('daily-search-closed');$('#dailyBeatitudes .community-page-heading').append(dailySearchToggle);
$('#dailyNav').onclick=()=>view('dailyBeatitudes');for(const id of ['dailyCategory','dailyMonth','dailySearch'])$('#'+id)[id==='dailySearch'?'oninput':'onchange']=()=>{syncDailyCategoryColor($('#dailyCategory'));dailyPage=1;renderDaily()};
function dailyAdminReset(){restorePostEditor('inlineDailyEditor');const f=$('#dailyAdminForm');f.reset();f.elements.quiz.value='';setPostMusic(f);resetRegularVideo(f);f.elements.id.value='';$('#dailyAdminCancel').classList.add('hidden');if($('#inlineDailyEditor'))$('#inlineDailyEditor').open=false;f.querySelector('button[type=submit]').textContent='Publish post';dailySourceChange();markPostEditorClean('inlineDailyEditor')}
function dailySourceChange(){const f=$('#dailyAdminForm');syncDailyCategoryColor(f.elements.category);const direct=f.elements.source.value==='직접 작성';f.elements.url.required=!direct;f.elements.url.disabled=direct;f.elements.url.closest('label').classList.toggle('hidden',direct)}
$('#dailyAdminForm').elements.source.onchange=dailySourceChange;$('#dailyAdminForm').elements.category.onchange=()=>syncDailyCategoryColor($('#dailyAdminForm').elements.category);syncDailyCategoryColor($('#dailyCategory'));$('#dailyAdminCancel').onclick=()=>{if(!canReplacePostEditor('inlineDailyEditor'))return;const id=$('#dailyAdminForm').elements.id.value;dailyAdminReset();if(id)showDailyPost(id)};
// The form is several screens tall, so opening and closing it would leave the teacher at another post.
function showDailyCard(card){
 if(!card)return;
 const header=document.querySelector('body>header'),top=header&&getComputedStyle(header).position==='sticky'?header.offsetHeight:0;
 window.scrollTo({top:Math.max(0,scrollY+card.getBoundingClientRect().top-top-8),behavior:'instant'});
}
const showDailyPost=id=>showDailyCard([...$('#dailyPosts').children].find(card=>card.dataset.postId===id));
function dailyAdminEdit(p,card){if(!canManagePosts()||!canReplacePostEditor('inlineDailyEditor'))return;dailyAdminReset();placePostEditor('inlineDailyEditor',card);const f=$('#dailyAdminForm');for(const n of ['id','source','category','url','title','expression','content','series','episode'])f.elements[n].value=p[n]||'';f.elements.published.checked=!!p.published;f.elements.promotion.checked=!!p.promotion;f.elements.shareable.checked=p.shareable!==false;setRichEditor(f,p.content,p.rich);attachmentField(f.elements.attachment).set(p.attachment);postSlidesField(f).setFiles(p.slides);showSlideNotes(f,p.slides?.length?p.slides:p.pdf_cuts);showQuiz(f,p);setPostMusic(f,p.music);setRegularVideo(f,p,'daily');syncRegularShare(f);dailySourceChange();$('#dailyAdminCancel').classList.remove('hidden');f.querySelector('button[type=submit]').textContent='Save changes';markPostEditorClean('inlineDailyEditor');showDailyCard(card);f.elements.title.focus({preventScroll:true})}
// Teacher question bank: explicit edits and regeneration use the same versioned server store.
async function openContentQuestionEditor(post){
 if(!canManagePosts()||local)return;
 const owner=communityOwner(),dialog=studioFormDialog('contentQuestionDialog','contentQuestionTitle');
 const title=make('h2','','AI 학습 문제'),status=make('p','message'),fields=make('div','quiz-editor-fields'),progress=make('p','tiny'),cutSelect=make('select'),levelSelect=make('select');
 title.id='contentQuestionTitle';status.setAttribute('role','status');cutSelect.setAttribute('aria-label','문단');levelSelect.setAttribute('aria-label','난이도');
 const head=make('div','month'),actions=make('div','board-actions'),current=()=>canManagePosts()&&communityOwner()===owner&&dialog.open;
 let items=[],dirty=false,busy=false,enabled=false,index=0,level='easy',controls={};
 const choose=(select,value,label)=>{const opt=make('option','',label);opt.value=value;select.append(opt)};
 for(const [value,label] of scrapLevels)choose(levelSelect,value,label);
 head.append(title,button('닫기','secondary',()=>{if(!dirty||confirm('저장하지 않은 변경을 취소할까요?'))dialog.close()}));
 dialog.oncancel=e=>{if(dirty&&!confirm('저장하지 않은 변경을 취소할까요?'))e.preventDefault()};
 dialog.replaceChildren(head,progress,cutSelect,levelSelect,fields,status,actions);
 const sync=()=>{
  cutSelect.disabled=levelSelect.disabled=busy;
  save.disabled=busy||!items[index]?.levels?.[level];remove.disabled=save.disabled;regen.disabled=busy||!enabled||!post.published||!items[index];refresh.disabled=busy;regenAll.disabled=busy||!enabled||!post.published||!items.length;
 };
 const paint=()=>{
  fields.replaceChildren();controls={};dirty=false;cutSelect.value=String(index);levelSelect.value=level;
  progress.textContent=items.length?'준비 완료 '+items.filter(item=>item.state==='ready').length+' / '+items.length+' · 생성 중·대기 '+items.filter(item=>['pending','running'].includes(item.state)).length+' · 실패 '+items.filter(item=>item.state==='failed').length:'';
  const item=items[index];if(!item){fields.append(make('p','','학습할 영어 원문이 없습니다.'));sync();return}
  fields.append(make('p','scrap-lesson-english',item.source));
  const q=item.levels?.[level];
  if(!q){fields.append(make('p','','문제가 아직 준비되지 않았거나 삭제되었습니다.'));sync();return}
  for(const [key,label] of Object.entries({translation:'원문 한국어 영작',writing_hints:'영작 힌트 (원문에 있는 단어·구, 한 줄씩)',personal_prompt:'나에 관한 한국어 질문',personal_question:'영어 예시 질문',alternate_prompts:'다른 한국어 질문 2개 (한 줄씩)',alternate_questions:'다른 영어 예시 질문 2개 (같은 순서, 한 줄씩)',question:'독해 질문',answer:'예시 답변',evidence:'원문 근거',distractors:'독해 오답 선택지 (한 줄씩)',discussion:'Discussion',blank:'빈칸 정답',hint:'뜻 힌트',blank_distractors:'빈칸 오답 선택지 (한 줄씩)',speaking:'말하기·응용 질문'})){
   if(level!=='easy'&&key.endsWith('distractors'))continue;
   const wrap=make('label'),input=make('textarea');input.rows=key==='evidence'?3:2;input.value=Array.isArray(q[key])?q[key].join('\n'):q[key];input.setAttribute('aria-label',label);
   input.oninput=()=>{dirty=true};controls[key]=input;wrap.append(make('span','',label),input);fields.append(wrap);
  }
  sync();
 };
 const load=async(data=null)=>{
  if(busy)return;busy=true;sync();status.textContent=data?'저장 중…':'불러오는 중…';
  try{
   const result=data?await api('admin/content-questions',{post_id:post.id,...data}):await api('admin/content-questions?post_id='+encodeURIComponent(post.id));
   if(!current())return;
   items=result.items||[];enabled=!!result.enabled;index=Math.min(index,Math.max(0,items.length-1));cutSelect.replaceChildren();
   items.forEach((item,i)=>choose(cutSelect,String(i),(i+1)+' · '+(item.state==='ready'?'준비 완료':item.state==='failed'?'생성 실패':item.state==='running'?'생성 중':'대기')));
   status.textContent=['regenerate','regenerate_post'].includes(data?.action)?'재생성 요청 완료. 잠시 후 새로고침해 주세요.':data?'저장했어요.':'';
   paint();
  }catch(e){if(current())status.textContent=e.message}
  finally{busy=false;if(current())sync()}
 };
 const change=(action,value)=>{const item=items[index];if(item)void load({action,cut_id:item.id,source:item.source,revision:item.revision,level,value})};
 const save=button('저장','primary',()=>{const value={distractors:[],blank_distractors:[]};for(const [key,input] of Object.entries(controls))value[key]=(key.endsWith('distractors')||key==='writing_hints'||key.startsWith('alternate_'))?input.value.split(/\n/).map(s=>s.trim()).filter(Boolean):input.value;change('edit',value)});
 const remove=button('이 난이도 삭제','danger',()=>{if(confirm('이 난이도의 생성 문제를 삭제할까요?'))change('delete')});
 const regen=button('문단 문제 재생성','secondary',()=>{if(confirm('이 문단의 모든 난이도 문제를 Claude로 재생성할까요? 기존 편집 내용은 새 결과로 교체됩니다.'))change('regenerate')});
 const regenAll=button('게시물 전체 학습 문제 재생성','secondary',()=>{if(confirm('이 게시물의 '+items.length+'개 문단, 모든 난이도 문제를 Claude로 재생성할까요? 기존 편집 내용은 새 결과로 교체됩니다.'))void load({action:'regenerate_post',passages:items.map(({id,revision,source})=>({id,revision,source}))})});
 const refresh=button('새로고침','secondary',()=>{if(!dirty||confirm('저장하지 않은 변경을 취소할까요?'))void load()});
 const switching=(which)=>{if(dirty&&!confirm('저장하지 않은 변경을 취소할까요?')){cutSelect.value=String(index);levelSelect.value=level;return}if(which==='cut')index=Number(cutSelect.value);else level=levelSelect.value;paint()};
 cutSelect.onchange=()=>switching('cut');levelSelect.onchange=()=>switching('level');actions.append(save,remove,regen,regenAll,refresh);
 showTemporaryDialog(dialog);void load();
}
function renderDailyAdmin(){if(dailyAdminOwner!==communityOwner()||!admin||student)return;const el=$('#dailyAdminList');el.replaceChildren();const batch=studioListPage(dailyAdminRows,dailyAdminPage,5);dailyAdminPage=batch.page;if(!dailyAdminRows.length)el.append(make('p','tiny','등록된 콘텐츠가 없습니다.'));else if(batch.items.some(p=>p.engagement))el.append(make('div','tiny',toofishStatsHint));for(const p of batch.items){const row=make('div','daily-admin-row'),info=make('div');const title=button(p.title,'daily-title-toggle',()=>openDailyPostPopup(p,true));title.setAttribute('aria-haspopup','dialog');info.append(title,dailyCategoryChip(p.category),make('p','tiny',p.source+' · '+(p.published?'공개':'비공개 초안')));const engagement=dailyPostStats(p);if(engagement)info.append(engagement);const actions=make('div','daily-admin-buttons');if(socialShareable(p,'daily-beatitudes'))actions.append(button('SNS 발행','secondary',()=>openRegularSocial(p,'daily')));if(!local)actions.append(button('AI 학습 문제','secondary',()=>openContentQuestionEditor(p)));actions.append(button('수정','secondary',()=>dailyAdminEdit(p)),dailyDeleteButton(p,true));appendEditFeedback(info,dailyEditFeedback,p.id);row.append(info,actions);el.append(row)}const pager=make('div','board-pagination');el.append(pager);studioPager(pager,batch,p=>{dailyAdminPage=p;renderDailyAdmin()})}
async function loadDailyAdmin(){if(!admin||student)return;const owner=communityOwner(),request=++dailyAdminRequest,current=()=>request===dailyAdminRequest&&owner===communityOwner()&&admin&&!student;if(dailyAdminOwner!==owner){dailyAdminOwner=owner;dailyAdminRows=[];dailyAdminPage=1;$('#dailyAdminList').replaceChildren()}try{const rows=(local?dailyLocal():(await api('admin/daily-beatitudes')).posts).sort((a,b)=>b.created-a.created);if(!current())return;dailyAdminRows=rows;renderDailyAdmin();refreshDailyPostPopup(dailyAdminRows,true)}catch(e){if(current())$('#dailyAdminList').textContent=e.message}}
$('#dailyAdminForm').onsubmit=async e=>{e.preventDefault();if(!canManagePosts())return;const f=e.target,btn=f.querySelector('button[type=submit]'),status=$('#dailyAdminStatus'),social=e.submitter?.dataset.postSocial==='1';if(btn.disabled)return;btn.disabled=true;postEditors.inlineDailyEditor.saving=true;syncRegularShare(f);try{let drafting=0,reading=false;const x=Object.fromEntries(new FormData(f)),editing=!!x.id;delete x.post_video_file;x.published=f.elements.published.checked;x.promotion=f.elements.promotion.checked;x.cta=false;x.shareable=f.elements.shareable.checked;if(!await collectPostMedia(f,x))return;if(social&&!(x.published&&x.shareable))throw Error('공개 및 공유 허용을 선택하세요.');x.title=x.title.trim();x.content=x.content.trim();x.expression=x.expression.trim();x.url=dailyMediaInfo(x.source,x.url).url;if(!x.title||!x.content)throw Error('제목과 내용을 입력해 주세요.');if(local){const rows=dailyLocal(),old=rows.find(p=>p.id===x.id);if(x.id&&!old)throw Error('게시글이 없습니다.');x.id=old?.id||(crypto.randomUUID?.()||'demo-'+Date.now()+'-'+Math.random().toString(36).slice(2));x.created=old?.created||Date.now()/1000;if(!('attachment' in x))x.attachment=old?.attachment;x.cards=old?.cards||[];x.slides??=old?.slides||[];x.studio_video=!!old?.studio_video;dailyLocalSave([x,...rows.filter(p=>p.id!==x.id)])}else{const saved=await api('admin/daily-beatitudes/save',x);x.id=saved.id;drafting=saved.drafting||0;reading=!!saved.reading}if(!canManagePosts())return;const socialPost={id:x.id,title:x.title,content:x.content,expression:x.expression,rich:x.rich,attachment:await attachmentField(f.elements.attachment).first(),published:x.published,shareable:x.shareable,studio_video:regularHasVideo(f,x)};dailyAdminReset();setStudioNotice(status,drafting?'저장되었습니다. AI가 '+drafting+'컷의 자막과 단어를 쓰고 있어요. 몇 분 뒤 확인해 주세요.':reading?'저장되었습니다. AI가 PDF로 단어와 공부하기 문제를 만들고 있어요. 몇 분 뒤 확인해 주세요.':editing?'':'저장되었습니다.','success');if(editing){dailyEditFeedback.clear();dailyEditFeedback.add(x.id);}if(!editing)dailyPage=1;await loadDaily();if(editing)showDailyPost(x.id);if(social)await openRegularSocial(socialPost,'daily')}catch(err){setStudioNotice(status,err.message,'error')}finally{postEditors.inlineDailyEditor.saving=false;btn.disabled=false;syncRegularShare(f)}};dailySourceChange();

