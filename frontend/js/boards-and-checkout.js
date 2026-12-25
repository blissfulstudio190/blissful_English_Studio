// Studio bulletin board. Preview posts stay in this browser; server posts are shared.
const boardKey='blissful-studio-board-v1';
function localBoard(){try{return JSON.parse(previewStore.getItem(boardKey)||'[]')}catch{return []}}
function saveLocalBoard(rows){previewStore.setItem(boardKey,JSON.stringify(rows))}
function resetBoardEditor(){restorePostEditor('inlineBoardEditor');let f=$('#boardForm');f.reset();resetRegularVideo(f);f.elements.id.value='';$('#boardPublish').textContent='Publish post / 글쓰기';$('#boardCancelEdit').classList.add('hidden');if($('#inlineBoardEditor'))$('#inlineBoardEditor').open=false;$('#boardError').textContent='';setStudioNotice($('#boardStatus'));markPostEditorClean('inlineBoardEditor')}
function boardDate(t){return new Date(Number(t)*1000).toLocaleString('en-GB',{timeZone:'Asia/Seoul',day:'numeric',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit'})}
function editBoard(p,card){if(!canManagePosts()||!canReplacePostEditor('inlineBoardEditor'))return;resetBoardEditor();placePostEditor('inlineBoardEditor',card);let f=$('#boardForm');for(let n of ['id','title','content','category'])f.elements[n].value=p[n];f.elements.pinned.checked=!!p.pinned;f.elements.visibility.value=p.visibility||'members';f.elements.shareable.checked=p.shareable!==false&&p.shareable!==0;setRichEditor(f,p.content,p.rich);setRegularVideo(f,p,'board');syncRegularShare(f);$('#boardPublish').textContent='Save changes / 수정';$('#boardCancelEdit').classList.remove('hidden');$('#boardError').textContent='';setStudioNotice($('#boardStatus'));markPostEditorClean('inlineBoardEditor');f.scrollIntoView({behavior:'smooth',block:'center'});f.elements.title.focus({preventScroll:true})}
const commentsKey='blissful-studio-comments-v1';
function localComments(){try{return JSON.parse(previewStore.getItem(commentsKey)||'[]')}catch{return []}}
function saveComments(rows){previewStore.setItem(commentsKey,JSON.stringify(rows))}
function canCommentOnPosts(){return !config.review&&!!(admin||(student&&!student.guest_trial))}
const avatarPalette=[['#e9dff4','#71558e'],['#e1eddf','#4f7152'],['#e0ebf7','#506b8b'],['#f8e7dc','#94634d'],['#f5edcf','#81703d'],['#f3e0e9','#8e5c78'],['#dfefed','#49766d']];
function fallbackAvatar(el,id){const name=String(id||'member').trim()||'member';let hash=2166136261;for(const c of name.toLowerCase())hash=Math.imul(hash^c.charCodeAt(0),16777619);const [bg,fg]=avatarPalette[(hash>>>0)%avatarPalette.length];el.style.backgroundColor=bg;el.style.color=fg;el.textContent=Array.from(name)[0].toUpperCase();}
function paintAvatar(el,avatar,id,alt=''){el.replaceChildren();el.style.backgroundColor='';el.style.color='';if(avatar&&/^data:image\/jpeg;base64,[A-Za-z0-9+/=]+$/.test(avatar)){const img=make('img');img.src=avatar;img.alt=alt;img.loading='lazy';el.append(img)}else fallbackAvatar(el,id);}
const commentFormsOpen=new Set();
function localCommentFields(c){const likes=Array.isArray(c.likes)?c.likes:[];return {...c,public_id:localPublicId(c.student_id),avatar:localStudents().find(s=>s.id===c.student_id)?.avatar||null,mine:!!student&&c.student_id===student.id,like_count:likes.length,liked:!!student&&likes.includes(student.id)}}
function commentsPanel(p,teacher,daily=false,expanded=false){
 const postKey=daily?'daily:'+p.id:p.id,endpoint=daily?'daily-beatitudes':'board',reload=()=>daily?($('#dailyPostPopup')?.open&&dailyPopupFromAdmin?loadDailyAdmin():loadDaily()):loadBoard(teacher),comments=p.comments||[],area=make('section','comment-area compact-comments'+(expanded?'':' comments-collapsed')),list=make('div','comment-list'),msg=make('div','comment-error');msg.setAttribute('role','alert');
 const roots=comments.filter(c=>!c.parent_id||!comments.some(r=>r.id===c.parent_id));const latest=(a,b)=>Number(b.created)-Number(a.created)||String(b.id).localeCompare(String(a.id));const ranked=roots.slice().sort(roots.length>3?(a,b)=>Number(b.like_count||0)-Number(a.like_count||0)||latest(a,b):latest);const selected=expanded?ranked:ranked.slice(0,3);
 let replyTarget=null,form=null,input=null,replyBox=null,replyLabel=null;
 function openForm(c=null){if(!canCommentOnPosts()){centerNotice('반가워요! 로그인해주세요.');return}if(!form)return;commentFormsOpen.add(postKey);form.hidden=false;replyTarget=c;replyBox.hidden=!c;replyLabel.textContent=c?(c.public_id||'member'):'';input.focus();}
 function renderOne(c,isReply=false){const item=make('div','comment-item'+(isReply?' is-reply':'')),head=make('div','comment-head'),avatar=make('span','comment-avatar'),identity=make('div','comment-identity'),who=make('span','comment-who',c.public_id||'member');avatar.setAttribute('aria-hidden','true');paintAvatar(avatar,c.avatar,c.public_id);identity.append(avatar,who);if(c.real_name)identity.append(make('span','tiny comment-real-name',c.real_name));if(c.teacher)identity.append(make('span','tiny teacher-comment-badge','스튜디오'));head.append(identity,make('span','tiny',boardDate(c.created)));item.append(head,make('div','comment-text',c.content));const actions=make('div','compact-comment-actions');const heart=button((c.liked?'♥':'♡')+' '+Number(c.like_count||0),'comment-like'+(c.liked?' liked':''),async()=>{if(!student||student.guest_trial||config.review||admin){centerNotice('반가워요! 로그인해주세요.');return}heart.disabled=true;try{const liked=!c.liked;let result;if(local){const rows=localComments(),r=rows.find(r=>r.id===c.id);if(!r)throw Error('댓글을 찾을 수 없습니다.');const ids=new Set(r.likes||[]);if(liked)ids.add(student.id);else ids.delete(student.id);r.likes=[...ids];saveComments(rows);result={liked,like_count:ids.size}}else result=await api(endpoint+'/comment/like',{id:c.id,liked});c.liked=result.liked;c.like_count=result.like_count;heart.textContent=(c.liked?'♥':'♡')+' '+c.like_count;heart.classList.toggle('liked',c.liked);heart.setAttribute('aria-pressed',String(c.liked));if(!commentFormsOpen.has(postKey)){if(daily)renderDaily();else renderBoardPage(teacher)}}catch(e){msg.textContent=e.message}finally{heart.disabled=false}});heart.setAttribute('aria-label','좋아요');heart.setAttribute('aria-pressed',String(!!c.liked));actions.append(heart);if(!c.parent_id)actions.append(button('답글','link reply-button',()=>openForm(c)));if(admin||c.mine){const del=button('삭제','link comment-delete',async()=>{if(!confirm('댓글을 삭제할까요?'))return;del.disabled=true;try{if(local){const rows=localComments(),r=rows.find(r=>r.id===c.id);if(!r||(!admin&&r.student_id!==student?.id))throw Error('권한이 없습니다.');saveComments(rows.filter(r=>r.id!==c.id))}else await api(endpoint+'/comment/delete',{id:c.id});await reload()}catch(e){msg.textContent=e.message;del.disabled=false}});actions.append(del)}item.append(actions);return item;}
 for(const c of selected){list.append(renderOne(c,!!c.parent_id));if(expanded&&!c.parent_id)for(const reply of comments.filter(r=>r.parent_id===c.id).sort((a,b)=>-latest(a,b)))list.append(renderOne(reply,true));}
 if(selected.length)area.append(list);
 const controls=make('div','comment-entry-actions');controls.append(button('댓글 달기','secondary comment-write-button',()=>openForm()));area.append(controls);
 if(canCommentOnPosts()){form=make('form','comment-form');form.hidden=!commentFormsOpen.has(postKey);input=make('textarea');input.required=true;input.maxLength=1000;input.rows=2;input.placeholder='댓글을 남겨 주세요.';input.setAttribute('aria-label','댓글');replyBox=make('div','reply-selected');replyBox.hidden=true;replyLabel=make('span','tiny');replyBox.append(replyLabel,button('취소','link',()=>{replyTarget=null;replyBox.hidden=true}));const send=submitButton('등록', 'secondary');form.append(replyBox,input,send,button('닫기','link',()=>{form.hidden=true;commentFormsOpen.delete(postKey);replyTarget=null;replyBox.hidden=true}));form.onsubmit=async e=>{e.preventDefault();const content=input.value.trim();if(!content||content.length>1000){msg.textContent='댓글은 1,000자 이내로 입력해 주세요.';return}send.disabled=true;try{if(local){if(!canCommentOnPosts())throw Error('로그인해 주세요.');if(replyTarget?.parent_id)throw Error('대댓글에는 답글을 달 수 없습니다.');saveComments([...localComments(),{id:crypto.randomUUID(),post_id:postKey,student_id:student?.id||null,content,parent_id:replyTarget?.id||null,created:Date.now()/1000,likes:[]}])}else await api(endpoint+'/comment/add',{post_id:p.id,content,parent_id:replyTarget?.id||null});commentFormsOpen.delete(postKey);await reload()}catch(e){msg.textContent=e.message;send.disabled=false}};area.append(form)}area.append(msg);return area;
}
const boardViews={student:{owner:null,page:1,open:new Set(),rows:[],request:0,loaded:false},teacher:{owner:null,page:1,open:new Set(),rows:[],request:0,loaded:false}};
function communityOwner(){return JSON.stringify([!!admin,student?.id||'',!!student?.guest_trial,!!config.review])}
function boardCategoryRows(teacher,rows){const category=teacher?'':$('#boardFilter').value;return category?rows.filter(p=>p.category===category):rows}
function localPublicId(id){if(!id)return 'teacher';const member=localStudents().find(s=>s.id===id),chosen=member?.nickname||englishDisplayName(member?.english_first_name,member?.english_last_name,member?.english_middle_initial)||member?.username;if(chosen)return chosen;let h=2166136261;for(const c of String(id))h=Math.imul(h^c.charCodeAt(0),16777619);return 'member-'+(h>>>0).toString(16).padStart(8,'0')}
function boardMonthKey(t){const d=new Date(Number(t)*1000);return Number.isFinite(d.getTime())?seoulDayKey(d).slice(0,7):''}
function boardMonthSelect(teacher){return $(teacher?'#adminBoardMonth':'#boardMonth')}
function syncMonthOptions(select,rows,defaultValue='all',defaultLabel='전체 · All months'){const prev=select.value,keys=[...new Set(rows.map(p=>boardMonthKey(p.created)).filter(Boolean))].sort().reverse();select.replaceChildren(new Option(defaultLabel,defaultValue));for(const k of keys)select.add(new Option(studioMonthLabel(k),k));select.value=keys.includes(prev)?prev:defaultValue}
function syncBoardMonths(teacher,rows){syncMonthOptions(boardMonthSelect(teacher),rows.filter(p=>!p.pinned))}
function localThanksRows(){try{const rows=JSON.parse(previewStore.getItem('blissful-post-thanks-v1')||'[]');return Array.isArray(rows)?rows:[]}catch{return []}}
function thanksFields(p,daily){if(!local)return {thanks_count:Number(p.thanks_count)||0,thanked:!!p.thanked};const key=(daily?'daily:':'')+p.id,rows=localThanksRows().filter(r=>r.post_key===key);return {thanks_count:rows.length,thanked:rows.some(r=>r.student_id===student?.id)}}
function postThanksControl(p,daily,teacher=false){const key=(daily?'daily:':'')+p.id,fields=thanksFields(p,daily),eligible=canUseVocabulary()&&(p.scrapped||fields.thanked);if(!eligible){return fields.thanks_count?make('span','tiny thanks-count','공유해 주셔서 감사해요! · '+fields.thanks_count):null}
 const control=button('','secondary post-thanks-button',async()=>{if(!canUseVocabulary()||control.disabled)return;const owner=student.id,wanted=control.getAttribute('aria-pressed')!=='true';control.disabled=true;try{let result;if(local){let rows=localThanksRows().filter(r=>!(r.post_key===key&&r.student_id===owner));if(wanted){if(!extraRows().some(r=>r.kind==='scrap'&&r.owner===owner&&r.post_id===key))throw Error('먼저 게시글을 스크랩해 주세요.');rows.push({post_key:key,student_id:owner})}previewStore.setItem('blissful-post-thanks-v1',JSON.stringify(rows));result=thanksFields(p,daily)}else result=await api((daily?'daily-beatitudes':'board')+'/thanks',{post_id:p.id,thanked:wanted});if(student?.id!==owner)return;Object.assign(p,result);paint(result);if(daily)await loadDaily();else await loadBoard(teacher)}catch(e){studioProblem(e.message)}finally{control.disabled=false}});
 function paint(r){control.textContent='공유해 주셔서 감사해요!'+(r.thanks_count?' · '+r.thanks_count:'');control.setAttribute('aria-pressed',String(!!r.thanked));control.title=r.thanked?'감사 취소':'감사의 마음 전하기'}paint(fields);return control;
}
async function saveBoardScrap(p,control,teacher){if(!canUseVocabulary())return;const owner=student.id;control.disabled=true;try{if(local){const rows=extraRows();if(!rows.some(r=>r.kind==='scrap'&&r.owner===owner&&r.post_id===p.id)){if(rows.filter(r=>r.kind==='scrap'&&r.owner===owner).length>=300)throw Error('최대 300개까지 스크랩할 수 있습니다.');extraPut(rows,'scrap',owner,{post_id:p.id,title:p.title,text:p.content,category:p.category,post_created:p.created,rich:p.rich,attachment:p.attachment})}}else await api('studio/action',{action:'scrap_add',post_id:p.id});if(student?.id===owner){await loadBoard(teacher);centerNotice('나의 노트에 저장되었습니다. 감사의 마음을 전해 보세요!')}}catch(e){studioProblem(e.message);control.disabled=false}}

function boardViewState(teacher){return boardViews[teacher?'teacher':'student']}
async function loadBoard(teacher){if(teacher&&(!admin||student))return;if(!teacher)preservePostEditor('inlineBoardEditor');let ident=student?.id,el=$(teacher?'#adminBoardPosts':'#boardPosts'),state=boardViewState(teacher),owner=communityOwner(),request=++state.request;state.loaded=false;const current=()=>state.request===request&&owner===communityOwner()&&(!teacher||admin&&!student);if(state.owner!==owner){state.owner=owner;state.page=1;state.open.clear();state.rows=[];$(teacher?'#adminBoardSearch':'#boardSearch').value='';boardMonthSelect(teacher).value='all'}el.textContent='Loading posts…';try{let rows=local?localBoard().map(p=>({...p,scrapped:extraRows().some(r=>r.kind==='scrap'&&r.owner===ident&&r.post_id===p.id),comments:localComments().filter(c=>c.post_id===p.id).map(localCommentFields)})):(await api('board')).posts;if(!current())return;if(!admin)rows=rows.filter(p=>p.visibility==='public'||(student&&!student.guest_trial&&p.visibility==='members'));if(!teacher&&!admin&&!student)rows=rows.map(p=>({...p,comments:[]}));rows.sort((a,b)=>Number(b.pinned)-Number(a.pinned)||b.created-a.created);state.rows=rows;state.loaded=true;rows=boardCategoryRows(teacher,rows);syncBoardMonths(teacher,rows);if(!teacher&&sharedTarget.page==='board'&&sharedTarget.post){const target=rows.find(p=>p.id===sharedTarget.post);if(target){state.open.add(target.id);if(!target.pinned)state.page=1+Math.floor(rows.filter(p=>!p.pinned).indexOf(target)/5);sharedTarget.post='';}else if(!student&&!admin)$('#boardGate').querySelector('p').textContent='회원 전용 글이거나 삭제된 게시글입니다. 로그인 후 확인해 주세요.';}renderBoardPage(teacher)}catch(e){if(current())el.textContent=e.message}}
const boardEditFeedback=new Set(),dailyEditFeedback=new Set();
function appendEditFeedback(card,ids,id){if(canManagePosts()&&ids.has(id)){const p=make('p','post-edit-feedback','수정되었습니다.');p.setAttribute('role','status');card.append(p)}}
function ownBoardActivity(p,filter){return filter==='all'||(filter==='mine'&&!!(p.mine||local&&student&&p.author_id===student.id))||(filter==='commented'&&Array.isArray(p.comments)&&p.comments.some(c=>c.mine));}
function renderBoardPage(teacher){if(teacher&&(!admin||student)||boardViewState(teacher).owner!==communityOwner()||!boardViewState(teacher).loaded)return;if(!teacher)preservePostEditor('inlineBoardEditor');const manage=canManagePosts();let state=boardViewState(teacher),el=$(teacher?'#adminBoardPosts':'#boardPosts'),rows=boardCategoryRows(teacher,state.rows).filter(p=>(teacher||!student||ownBoardActivity(p,$('#boardSearchActivity').value))&&(p.pinned||boardMonthSelect(teacher).value==='all'||boardMonthKey(p.created)===boardMonthSelect(teacher).value)&&matchesSearch($(teacher?'#adminBoardSearch':'#boardSearch').value,p.title,p.content,p.category));disposeInlineStudy(el);el.replaceChildren();if(!rows.length){el.append(make('p','sub','검색 조건에 맞는 게시글이 없습니다.'));return}const pinned=rows.filter(p=>p.pinned),regular=rows.filter(p=>!p.pinned),batch=studioListPage(regular,state.page,5);state.page=batch.page;function renderPost(p){let card=make('article','board-post'+(p.pinned?' pinned':'')),top=make('div','board-top');top.append(make('span','pill',(p.pinned?'📌 Pinned · ':'')+p.category),make('span','board-meta',boardDate(p.created)+(p.updated>p.created?' · Edited':'')));let title=make('h3'),toggleTitle=button(p.title,'board-title-button',()=>toggle()),content=make('div','board-content',p.content),detail=make('div','board-detail'),controls=make('div','board-preview-actions'),count=make('span','tiny','댓글 '+(p.comments||[]).length+'개'),more=studioFoldControl(button('','study-text-expand',()=>toggle()),false);if(publicPage){const link=make('a','board-title-button',p.title);link.href='/public/student-board/'+encodeURIComponent(p.id);link.style.textDecoration='none';link.style.color='inherit';link.style.display='block';title.append(link);}else title.append(toggleTitle);controls.append(count,more);let reader;
if(String(p.content||'').trim()){
 if(canUseVocabulary()||qaIdentity()==='teacher'){
  reader=passagePractice(p.title,[content],{prepare:()=>{if(!state.open.has(p.id)){state.open.add(p.id);update()}}});
 }else controls.append(button('▶ 읽어주기','secondary',()=>openReadAloud(p.title,p.content)));
}
if(p.shareable!==false&&p.shareable!==0)controls.append(...shareControls(p,'board'));if(manage)top.append(make('span','tiny',(p.visibility==='public'?'전체 공개':p.visibility==='private'?'비공개 · 관리자만':'회원만')+' · '+(p.shareable===false||p.shareable===0?'공유 제한':'공유 허용')));if(!teacher&&canUseVocabulary())top.append(scrapBookmark(control=>saveBoardScrap(p,control,teacher),!!p.scrapped));if(p.visibility!=='private'){const thanks=postThanksControl(p,false,teacher);if(thanks)controls.append(thanks)}const media=postMedia(p),layout=postContentLayout(content,media,[title]);card.append(top,layout);
if(reader){
 if(canUseVocabulary())card.append(notebookSelectionTools([content],notebookOrigin('community'),{vocabularyOnly:true}));
 card.append(reader);
}
card.append(controls);if(p.studio_authored||local&&!p.author_id)card.append(studioCopyrightLine());if(manage){let actions=controls;if(socialShareable(p,'board')&&p.studio_authored)actions.append(button('SNS 발행','secondary',()=>openRegularSocial(p,'board')));actions.append(button('Edit / 수정','secondary',()=>editBoard(p,card)),button('Delete / 삭제','danger',async()=>{if(!canManagePosts()||!confirm('Delete this post for all students?'))return;try{if(local){saveLocalBoard(localBoard().filter(r=>r.id!==p.id));saveComments(localComments().filter(c=>c.post_id!==p.id))}else await api('admin/board/delete',{id:p.id});if($('#boardForm').elements.id.value===p.id)resetBoardEditor();await loadBoard(false)}catch(e){$('#boardError').textContent=e.message}}));}if(p.attachment)detail.append(attachButton(p.attachment,'student_board'));if(p.studio_video&&!local)detail.append(regularPostPlayer(p,'board'));card.append(detail);const commentSlot=make('div','board-comment-slot');card.append(commentSlot);function update(){const expanded=state.open.has(p.id);if(!expanded)reader?.closePractice();content.classList.toggle('board-preview',!expanded);if(expanded)renderRich(content,p.content,p.rich);else content.textContent=p.content;for(const img of layout.querySelectorAll('.post-inline-previews > .inline-image-preview'))img.hidden=expanded&&!!p.rich;detail.hidden=!expanded;toggleTitle.setAttribute('aria-expanded',String(expanded));studioFoldControl(more,expanded);commentSlot.replaceChildren(...(p.visibility==='private'?[]:[commentsPanel(p,teacher,false,expanded)]))}function toggle(){if(state.open.has(p.id))state.open.delete(p.id);else state.open.add(p.id);update()}update();appendEditFeedback(card,boardEditFeedback,p.id);el.append(card)}if(pinned.length){el.append(make('p','board-section-label','공지사항'));pinned.forEach(renderPost)}if(regular.length){if(pinned.length)el.append(make('p','board-section-label','게시글'));batch.items.forEach(renderPost)}const nav=make('div','board-pagination');el.append(nav);studioPager(nav,batch,p=>{state.page=p;renderBoardPage(teacher)})}
$('#boardNav').onclick=()=>view('dailyBeatitudes');$('#boardFilter').onchange=()=>{const state=boardViewState(false);state.page=1;if(state.loaded&&state.owner===communityOwner()){syncBoardMonths(false,boardCategoryRows(false,state.rows));renderBoardPage(false)}};for(const t of [false,true])boardMonthSelect(t).onchange=()=>{boardViewState(t).page=1;renderBoardPage(t)};$('#boardCancelEdit').onclick=()=>{if(canReplacePostEditor('inlineBoardEditor'))resetBoardEditor()};
$('#boardForm').onsubmit=async e=>{e.preventDefault();if(!canManagePosts()||$('#boardPublish').disabled)return;let f=e.target,x=Object.fromEntries(new FormData(f));const social=e.submitter?.dataset.postSocial==='1',editing=!!x.id;delete x.post_video_file;x.title=x.title.trim();x.content=x.content.trim();x.pinned=f.elements.pinned.checked;x.shareable=x.visibility!=='private'&&f.elements.shareable.checked;$('#boardError').textContent='';setStudioNotice($('#boardStatus'));$('#boardPublish').disabled=true;postEditors.inlineBoardEditor.saving=true;syncRegularShare(f);try{if(!await collectPostMedia(f,x))return;if(social&&!(x.visibility==='public'&&x.shareable))throw Error('전체 공개 및 공유 허용을 선택하세요.');if(!x.title||x.title.length>120||!x.content||x.content.length>3000)throw Error('Enter a title and a post of up to 3,000 characters.');if(local){let rows=localBoard(),t=Date.now()/1000;if(x.id){let old=rows.find(r=>r.id===x.id);if(!old)throw Error('게시글을 찾을 수 없습니다.');Object.assign(old,x,{attachment:x.attachment||old.attachment,updated:t})}else{ x.id=crypto.randomUUID();rows.push({...x,created:t,updated:t});}saveLocalBoard(rows)}else{x.id=(await api('admin/board/save',x)).id;}if(!canManagePosts())return;const socialPost={id:x.id,title:x.title,content:x.content,rich:x.rich,attachment:x.attachment,visibility:x.visibility,shareable:x.shareable,studio_video:regularHasVideo(f,x),studio_authored:true};resetBoardEditor();setStudioNotice($('#boardStatus'),editing?'':'Post published successfully.','success');if(editing){boardEditFeedback.clear();boardEditFeedback.add(x.id);}if(!editing)boardViewState(false).page=1;await loadBoard(false);if(social)await openRegularSocial(socialPost,'board')}catch(err){$('#boardError').textContent=err.message}finally{postEditors.inlineBoardEditor.saving=false;$('#boardPublish').disabled=false;syncRegularShare(f)}};


function showAccountMessage(text){if(!student&&!admin&&$('#authPage').classList.contains('hidden'))view('loginPage');$('#accountMessage').textContent=text;$('#accountMessage').classList.remove('hidden')}
// Policy navigation leaves the current page. Preserve only the selected product, not personal data or consent.
function policyReturnPath(){let p=location.pathname;if(!['/','/studio','/review'].includes(p))p='/';let q=new URLSearchParams(location.search).get('page');return p+(['login','signup','passes','cart','order','booking','my-lessons','profile','materials','home'].includes(q)?'?page='+q:'')}
for(const link of document.querySelectorAll('[data-policy]')){link.addEventListener('click',e=>{if(local)return;let back=policyReturnPath();link.href='/review-policy/'+link.dataset.policy+'?return='+encodeURIComponent(back);if(student&&cartItem&&/page=(cart|order)$/.test(back)){try{sessionStorage.setItem('blissful-policy-return',JSON.stringify({path:back,student:student.id,item:cartItem,at:Date.now()}))}catch{}}})}
function restorePolicyCart(){try{let raw=sessionStorage.getItem('blissful-policy-return');if(!raw)return false;sessionStorage.removeItem('blissful-policy-return');let saved=JSON.parse(raw),item=saved.item;if(student&&saved.student===student.id&&saved.path===policyReturnPath()&&Number.isFinite(saved.at)&&Date.now()>=saved.at&&Date.now()-saved.at<1800000&&restoreCheckoutSelection(item)){saveStoredCart();return true}}catch{}return false}
let homeDate=today(),homeDuration=50;
function homeLimit(){let d=new Date(today()+'T12:00:00');d.setDate(d.getDate()+90);return d}
let guestPassTimer;
function centerNotice(message){
 const login=message==='반가워요! 로그인해주세요.';
 const pass=/수강권을 (충전|준비)해 주세요/.test(message);
 const text=login?'로그인 후 이용할 수 있어요.':pass?(message.includes('충전')?'수강권이 부족해요. 수강권을 충전해 주세요.':'수업을 예약하려면 수강권이 필요해요.'):message;
 const dialog=topModalDialog();
 const home=currentStudioView==='account'&&!dialog;
 if(home&&(login||pass)){
  const el=$('#guestPassMessage');el.textContent=text;el.classList.remove('hidden');return;
 }
 if(currentStudioView==='student'&&pass&&!dialog){
  $('#noBookingPassText').textContent=text;$('#noBookingPass').classList.remove('hidden');return;
 }
 if(dialog){
  let el=dialog.querySelector('.studio-inline-notice');
  if(!el){el=document.createElement('p');el.className='studio-inline-notice';el.setAttribute('role','status');dialog.prepend(el)}
  el.textContent=text;return;
 }
 clearSavedNotice();
 const el=$('#guestLoginNotice');el.textContent=text;el.classList.remove('hidden');clearTimeout(guestPassTimer);guestPassTimer=setTimeout(()=>el.classList.add('hidden'),6000);
}
// A saved word or note is confirmed in the same corner, with the studio favicon.
// The top layer keeps it visible above an open dialog without moving that page.
function savedNotice(message){
 const el=$('#guestLoginNotice'),icon=make('img');
 icon.src='/blissful-bookmark-icon.png';icon.alt='';icon.width=icon.height=22;
 clearTimeout(guestPassTimer);
 if(el.matches(':popover-open'))el.hidePopover();
 el.replaceChildren(icon,make('span','',message));
 el.classList.add('saved-notice');el.classList.remove('hidden');
 if(el.showPopover){el.popover='manual';el.showPopover()}
 guestPassTimer=setTimeout(clearSavedNotice,3500);
}
function clearSavedNotice(){
 const el=$('#guestLoginNotice');
 if(el.popover&&el.matches(':popover-open'))el.hidePopover();
 el.removeAttribute('popover');el.classList.remove('saved-notice');el.classList.add('hidden');
}
function shortagePassNotice(){if(!student||editing)return;centerNotice('영어로 더 많은 이야기를 나눠요! 수강권을 충전해 주세요.')}
function purchasePassNotice(){if(!student||editing)return;if(studentPassOrders().some(r=>['paid','demo'].includes(r.status))){shortagePassNotice();return;}centerNotice('즐거운 영어의 시작, 수강권을 준비해 주세요.')}
async function notifyMissingBookingPass(d,t,n){
 if(!student||admin||editing)return false;
 const owner=student.id,viewAtRequest=currentStudioView;
 if(passOrdersOwner!==owner){try{await loadPasses()}catch(e){if(passOrdersOwner!==owner){if(student?.id===owner&&currentStudioView===viewAtRequest)centerNotice('수강권 정보를 확인하지 못했습니다. 다시 시도해 주세요.');return false}}}
 if(student?.id!==owner||admin||editing||currentStudioView!==viewAtRequest)return false;
 const missing=t&&d?!slotCredit(d,t,n):balance(n)<1;
 if(missing)purchasePassNotice();
 return missing;
}
function renderHomeCalendar(){
 const reusedInitialCalendar=window.studioHomeCalendar.connect({
  isGuest:()=>!student&&!admin,
  onSelect:d=>{homeDate=d},
  onMemberSlot:async(d,t)=>{if(!student||admin)return;await notifyMissingBookingPass(d,t,homeDuration)},
  getSlots:async(d,findFirst)=>local?{date:d,slots:available(d,homeDuration,load())}:await api('slots?date='+d+'&duration='+homeDuration+(findFirst?'&first_available=1':'')),
  dateLabel:dateAvailability
 });
 const book=$('#homeBook');
 book.textContent=admin?'관리 화면으로 이동':'예약하러 가기';
 if(admin||student){
  book.removeAttribute('aria-haspopup');
  book.removeAttribute('aria-controls');
  if($('#guestBookingChoice').open)$('#guestBookingChoice').close();
 }else{
  book.setAttribute('aria-haspopup','dialog');
  book.setAttribute('aria-controls','guestBookingChoice');
 }
 if(!reusedInitialCalendar)window.studioHomeCalendar.reset();
}
$('#homeBook').onclick=()=>{if(admin){view('teacher');return}if(!student){window.studioHomeCalendar.requestBooking();return}resetEdit();duration=homeDuration;selected=homeDate;start='';let t=selected.split('-').map(Number);year=t[0];month=t[1]-1;view('student');void notifyMissingBookingPass(selected,'',duration)};
let recoveryPurpose='reset',recoveryToken='';
function openRecovery(purpose,token=''){recoveryPurpose=purpose;recoveryToken=token;let f=$('#recoveryForm');f.reset();$('#recoveryError').textContent='';$('#recoveryTitle').textContent=token?(purpose==='reset'?'새 비밀번호 설정':'이메일 인증'):(purpose==='reset'?'비밀번호 찾기':'인증메일 재발송');$('#recoveryHint').textContent=token?(purpose==='reset'?'새 비밀번호를 8자 이상 입력해 주세요.':'일회용 링크를 이용해 이메일을 인증해 주세요.'):'가입하신 이메일 주소를 입력해 주세요. 발송 가능한 계정이면 안전한 인증 링크를 보내드립니다.';$('#recoveryEmailLabel').classList.toggle('hidden',!!token);f.elements.email.required=!token;$('#recoveryPasswordLabel').classList.toggle('hidden',!(token&&purpose==='reset'));f.elements.password.required=!!token&&purpose==='reset';f.elements.email.value=$('#studentForm').elements.email.value;$('#resendVerification').classList.toggle('hidden',!!token||purpose!=='reset');if(!$('#recoveryDialog').open)$('#recoveryDialog').showModal()}
$('#forgotPassword').onclick=()=>openRecovery('reset');$('#resendVerification').onclick=()=>{let email=$('#recoveryForm').elements.email.value;openRecovery('verify');$('#recoveryForm').elements.email.value=email};$('#recoveryClose').onclick=()=>$('#recoveryDialog').close();
$('#recoveryForm').onsubmit=async e=>{e.preventDefault();let x=Object.fromEntries(new FormData(e.target));$('#recoveryError').textContent='';$('#recoverySubmit').disabled=true;try{if(local||config.review||location.pathname.startsWith('/review')||publicPage?.review)throw Error('심사 또는 미리보기 환경에서는 실제 이메일을 발송하지 않습니다. 정식 홈페이지에서 이용해 주세요.');if(recoveryToken){if(recoveryPurpose==='reset'){const problem=newPasswordLengthError(x.password);if(problem)throw Error(problem)}await api('student/consume-link',{purpose:recoveryPurpose,token:recoveryToken,password:x.password});student=null;admin=false;passOrders=[];view('account');mode(false);showAccountMessage(recoveryPurpose==='verify'?'이메일 인증이 완료되었습니다. 로그인해 주세요.':'비밀번호가 변경되었습니다. 새 비밀번호로 로그인해 주세요.')}else{await api('student/request-link',{purpose:recoveryPurpose,email:x.email});showAccountMessage('요청이 접수되었습니다. 발송 가능한 계정이면 이메일로 링크가 도착합니다. 스팸메일함도 확인해 주세요. 아직 가입하지 않았다면 회원가입을 진행해 주세요.')}$('#recoveryDialog').close()}catch(err){$('#recoveryError').textContent=err.message}finally{$('#recoverySubmit').disabled=false}};
function openSignupLinkPage(){
 if(student||admin||config.review||publicPage)return;
 // A signup link must never depend on rendering booking or optional workspace widgets.
 try{view('signupPage')}catch(e){
  console.error('Signup navigation failed',e);
  displayStudioSection('authPage');
  currentStudioView='signupPage';mode(true);resetPageScroll();
 }
}
async function handleAccountLink(){let q=new URLSearchParams(location.hash.slice(1));if(q.has('signup')){if(signupLinkBusy)return;let token=q.get('signup');if(student||admin){studioProblem('로그아웃 후 인증 링크를 다시 열어 주세요.');return}signupStatusEpoch++;signupLinkBusy=true;try{if(local||config.review)throw Error('일반 홈페이지에서 인증 링크를 열어 주세요.');$('#authStartupStatus').hidden=false;$('#authStartupStatus').textContent='이메일 인증을 확인하는 중입니다.';let r=await api('student/signup-verify',{token});applySignupVerification(r);const verifiedUrl=new URL(location.href);verifiedUrl.searchParams.set('page','signup');verifiedUrl.hash='';history.replaceState({},'',verifiedUrl.href);}catch(e){openSignupLinkPage();setStudentError(e.message+' 기존 인증번호가 유효하다면 재발송 없이 입력할 수 있습니다.')}finally{signupLinkBusy=false;$('#authStartupStatus').hidden=true;syncSignupForm()}return}for(const purpose of ['verify','reset'])if(q.has(purpose)){let token=q.get(purpose);history.replaceState({},'',location.pathname+location.search);openRecovery(purpose,token);break}}

