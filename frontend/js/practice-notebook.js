// My Notebook's practice page: the saved list, its search and filters, and one open practice.
// The server holds every passage, position and completion. Takes live only in the open session.
window.studioPracticeNotebook=(()=>{
 // Built here, so the page that every visitor downloads does not carry it.
 document.getElementById('shadowPracticePage').innerHTML=`<div class="hero"><div><h1 class="learning-page-title">쉐도잉 연습장</h1></div><div class="board-actions"><button type="button" class="secondary" id="practiceBack">‹ 돌아가기</button></div></div>
<div class="card" id="practiceNotebookList">
<div class="practice-tools"><input type="search" id="practiceSearch" maxlength="100" autocomplete="off" placeholder="제목과 본문 검색" aria-label="연습 문장 검색"><button type="button" class="primary" id="practiceContinue" hidden>이어서 연습</button></div>
<div class="practice-tools"><div class="studio-segments" id="practiceFilter" role="group" aria-label="연습 상태"><button type="button" class="secondary" data-practice-status="all" aria-pressed="true">전체</button><button type="button" class="secondary" data-practice-status="new" aria-pressed="false">미연습</button><button type="button" class="secondary" data-practice-status="active" aria-pressed="false">연습 중</button><button type="button" class="secondary" data-practice-status="done" aria-pressed="false">완료</button></div><button type="button" class="secondary" id="practiceReviewReset" aria-label="복습 단계 선택 해제" hidden></button></div>
<details class="notebook-add-disclosure"><summary>문장 추가</summary><form id="practiceAddForm"><textarea name="text" lang="en" rows="3" maxlength="6000" required aria-label="연습할 영어 문장" placeholder="연습할 영어 문장"></textarea><button type="submit" class="primary">저장</button></form></details>
<p id="practiceNotebookStatus" class="message" role="status"></p><div id="practiceItems"></div></div>
<div class="card" id="practiceNotebookDetail" hidden><div class="practice-detail-heading"><h2 id="practiceItemTitle"></h2><span class="tiny" id="practicePosition"></span><button type="button" class="secondary" id="practiceDone" aria-pressed="false">완료</button><button type="button" class="secondary" id="practiceDetailClose" aria-label="연습 닫기" title="연습 닫기">✕</button></div><div id="practiceShadowPanel"></div><p id="practiceDetailStatus" class="message" role="status"></p><details id="practiceWhole"><summary>전체 글</summary><p lang="en"></p></details></div>`;
 const $p=id=>document.getElementById(id),{permitted,request}=window.studioPractice;
 const list=$p('practiceNotebookList'),detail=$p('practiceNotebookDetail'),host=$p('practiceShadowPanel'),items=$p('practiceItems'),status=$p('practiceNotebookStatus'),detailStatus=$p('practiceDetailStatus');
 const search=$p('practiceSearch'),filters=$p('practiceFilter'),addForm=$p('practiceAddForm'),reviewReset=$p('practiceReviewReset'),whole=$p('practiceWhole');
 const stateNames={new:'미연습',active:'연습 중',done:'완료'},newSession=()=>({attempts:[]});
 let owner='',turn=0,rows=[],selected='',queue=[],filter='all',review=null,returnView='myLessons',session=newSession(),sending=Promise.resolve();
 const visible=()=>permitted()&&currentStudioView==='shadowPracticePage'&&owner===qaIdentity();
 const rowOf=id=>rows.find(r=>r.id===id),titleOf=row=>row.title||row.source_title;
 function closeDetail(){
  disposeInlineStudy(host);host.replaceChildren();selected='';detail.hidden=true;list.hidden=false;
 }
 function leave(){
  turn++;closeDetail();rows=[];queue=[];items.replaceChildren();session=newSession();owner='';review=null;filter='all';
  search.value='';addForm.reset();status.textContent='';
 }
 function sync(){
  if(owner&&owner!==qaIdentity())leave();
  $p('notebookPracticeOpen').hidden=!permitted();
 }
 // Writes go out one at a time, so an earlier position can never land on a later one.
 function update(data){
  const account=owner,send=()=>request({...data,account});
  const result=sending.then(send,send);
  sending=result.then(({item})=>{if(owner===account)rows=rows.map(r=>r.id===item.id?{...r,...item}:r)});
  sending.catch(error=>{if(visible())(selected?detailStatus:status).textContent=error.message});
  return sending;
 }
 function shown(){
  const words=search.value.normalize('NFKC').toLowerCase().trim();
  return rows.filter(r=>!studioDeletePending(r.id)&&(filter==='all'||r.status===filter)&&(!review||r.review_stage===review.stage)
   &&(!words||[r.title,r.source_title,r.text].join('\n').normalize('NFKC').toLowerCase().includes(words)));
 }
 const groupsOf=found=>found.reduce((groups,row)=>{
  const label=notebookSourceLabel(row);return groups.set(label,[...groups.get(label)||[],row]);
 },new Map());
 function card(row){
  const entry=make('article','practice-notebook-item'),excerpt=make('p','practice-notebook-excerpt',row.text),actions=make('div','board-actions');
  excerpt.lang='en';if(titleOf(row))entry.append(make('h4','',titleOf(row)));
  const menu=make('details','notebook-mistake-menu'),options=make('div','notebook-mistake-options');
  menu.append(studioMoreControl(make('summary'),(titleOf(row)||'문장')+' 관리','더보기'),options);
  const closeMenu=bindStudioDropdown(menu,options);
  options.append(button('이름 변경','secondary',()=>{
   closeMenu(true);
   openInlineFields(menu,[{name:'title',label:'이름',maxLength:255,value:titleOf(row)}],'저장',async({title})=>{
    await update({action:'rename',id:row.id,title}).then(render,()=>{});
   });
  }),button('삭제','secondary danger',()=>{
   const account=owner;closeMenu();
   studioUndoableDelete(row.id,{text:'연습장에서 삭제했어요',paint:()=>{if(visible())render()},
    commit:async()=>{await request({action:'delete',id:row.id,account});rows=rows.filter(r=>r.id!==row.id);session.attempts=session.attempts.filter(t=>!t.key.startsWith(row.id+':'))},
    failed:error=>studioProblem(error.message)});
  }));
  const state=make('span','tiny practice-state',stateNames[row.status]);state.dataset.state=row.status;
  actions.append(state,button('연습하기','secondary',()=>start(row.id)),menu);
  entry.append(excerpt,actions);return entry;
 }
 function render(){
  const found=shown();
  items.replaceChildren();
  for(const choice of filters.children)choice.setAttribute('aria-pressed',String(choice.dataset.practiceStatus===filter));
  reviewReset.hidden=!review;if(review)reviewReset.textContent=mistakeReviewStageLabel(review.stage)+' ×';
  $p('practiceContinue').hidden=!resumable();
  if(!found.length)items.append(make('p','tiny',rows.length?'조건에 맞는 문장이 없어요.':'글에서 문장을 선택해 추가하거나, 문장 추가로 직접 적어 보세요.'));
  for(const [label,group] of groupsOf(found)){
   const section=make('section','practice-group');section.append(make('h3','',label+' '+group.length),...group.map(card));items.append(section);
  }
 }
 // The passage touched last on any device comes first, then the newest one not yet practised.
 function resumable(){
  const found=shown(),active=found.filter(r=>r.status==='active').sort((a,b)=>b.touched-a.touched);
  return active[0]||found.find(r=>r.status==='new');
 }
 function start(id){
  queue=[...groupsOf(shown()).values()].flat().map(r=>r.id);if(!queue.includes(id))queue=[id];
  show(id);$p('practiceDetailClose').focus({preventScroll:true});detail.scrollIntoView({block:'nearest'});
 }
 function paintDone(row){
  const done=row.status==='done',control=$p('practiceDone');
  control.setAttribute('aria-pressed',String(done));control.textContent=done?'완료됨':'완료';
 }
 function show(id){
  const row=rowOf(id);if(!row||!visible())return;
  const units=documentShadowRanges(row.text),identity=owner,at=queue.indexOf(id);
  if(!units.length){status.textContent='영어 연습 구간이 없습니다.';return}
  // Keep the height while one sentence replaces another, so the page does not jump.
  const height=host.offsetHeight,focused=host.contains(document.activeElement);host.style.minHeight=height?height+'px':'';
  closeDetail();selected=id;list.hidden=true;detail.hidden=false;detailStatus.textContent='';
  $p('practiceItemTitle').textContent=titleOf(row)||notebookSourceLabel(row);$p('practicePosition').textContent=queue.length>1?(at+1)+' / '+queue.length:'';
  paintDone(row);whole.hidden=units.length<2;whole.open=false;whole.querySelector('p').textContent=row.text;
  let practiced=false,offset=row.offset;
  const panel=openShadowPractice(host,titleOf(row)||'연습장',units,session,{
   key:id,resume:Math.max(0,units.findLastIndex(u=>u.start<=offset)),isLast:at===queue.length-1,
   remember(index){const next=units[index].start;if(next!==offset&&(index||offset)){offset=next;void update({action:'progress',id,offset}).catch(()=>{})}},
   practiced(){practiced=true;void update({action:'progress',id,offset,practiced:true}).catch(()=>{})},
   advance(){
    if(practiced)void update({action:'status',id,status:'done'}).catch(()=>{});
    const next=queue.slice(at+1).find(rowOf);
    if(next)show(next);else back();
   },
   close:back,isCurrent:()=>visible()&&selected===id&&owner===identity,
   save:canUseVocabulary()?word=>openVocabularySaveDialog(word,null,notebookItemOrigin(row)):null,
   savePractice:canUseVocabulary()?(reference,reason,anchor)=>openScrapSaveDialog(reference,null,notebookItemOrigin(row),{reason,anchor}):null
  });
  activateInlineStudy(panel);host.style.minHeight='';
  if(focused)panel.querySelector('.shadow-studio-next').focus({preventScroll:true});
 }
 function back(){
  const id=selected;closeDetail();render();
  void sending.then(()=>{if(visible()&&!selected)render()},()=>{});
  (items.querySelector('button')||search).focus({preventScroll:true});return id;
 }
 async function load(){
  const token=++turn,query=review?'?period='+encodeURIComponent(review.period):'';
  try{
   await sending.catch(()=>{});
   const result=await request(undefined,query);if(!visible()||token!==turn)return false;
   rows=result.items||[];status.textContent='';if(!selected)render();return true;
  }catch(error){if(visible()&&token===turn)status.textContent=error.message;return false}
 }
 async function enter({practiceFrom,practiceId,practiceReview}={}){
  if(!permitted())return;
  if(owner!==qaIdentity()){leave();owner=qaIdentity()}
  returnView=practiceFrom||(owner==='teacher'?'teacherReaderPage':'myLessons');review=practiceReview||null;
  closeDetail();items.replaceChildren();status.textContent='불러오는 중…';
  if(await load()&&practiceId)start(practiceId);
 }
 function open(options={}){if(permitted())view('shadowPracticePage',false,options)}
 search.oninput=render;
 filters.onclick=event=>{const choice=event.target.closest('[data-practice-status]');if(choice){filter=choice.dataset.practiceStatus;render()}};
 reviewReset.onclick=()=>{review=null;void load()};
 addForm.onsubmit=async event=>{
  event.preventDefault();const save=addForm.querySelector('[type=submit]'),account=owner;if(save.disabled)return;
  save.disabled=true;status.textContent='';
  try{
   const {saved}=await request({action:'add',account,text:addForm.elements.text.value});
   if(!visible()||owner!==account)return;
   addForm.reset();savedNotice(saved?'이미 연습장에 있습니다':'연습장에 추가되었습니다');await load();
  }catch(error){if(visible())status.textContent=error.message}
  finally{save.disabled=false}
 };
 $p('practiceContinue').onclick=()=>{const row=resumable();if(row)start(row.id)};
 $p('practiceDone').onclick=()=>{
  const row=rowOf(selected);if(!row)return;
  const done=row.status!=='done';paintDone({status:done?'done':'active'});
  void update({action:'status',id:row.id,status:done?'done':'active'}).catch(()=>{if(selected===row.id)paintDone(row)});
 };
 $p('practiceDetailClose').onclick=()=>host.querySelector('.inline-study').requestClose();
 $p('notebookPracticeOpen').onclick=()=>open({practiceFrom:'myLessons'});
 notebookLabel($p('readerPracticeOpen'),'practice').onclick=()=>open({practiceFrom:'teacherReaderPage'});
 $p('practiceBack').onclick=()=>returnView==='myLessons'?view('myLessons',false,{learningTab:'vocab'}):returnView==='teacherReaderPage'?view(returnView):history.back();
 // Coming back from another device or app shows what was done there.
 document.addEventListener('visibilitychange',()=>{if(!document.hidden&&visible()&&!selected)void load()});
 return Object.freeze({open,enter,leave,sync});
})();
