// Toofish picture slides: one image at a time, swiped sideways like an Instagram post.
// The server side is studio_post_slides.py; the editor reuses the shared attachment list and shows it as pictures.
const POST_SLIDES_MAX=20;
function postSlidesField(form){
 return attachmentField(form.elements.slides,/\.(png|jpe?g)$/i,{max:POST_SLIDES_MAX,unit:'장',sorted:true,
  view:tools=>postPhotoEditor(form,tools),onOrder:(order,was)=>moveSlideNotes(form,order,was)});
}
// Editing a post's pictures as on Instagram: the picture on screen above, all of them in order below.
// Nothing here is saved; the form's own save sends the whole list at once and cancel puts the saved one back.
function postPhotoEditor(form,{list,input,remove,move}){
 const stage=make('div','post-photo-stage'),count=make('span','post-photo-count'),adding=make('li','post-photo-adding');
 const tiles=new Map(),urls=new Map();
 let items=[],busy=false,chosen=null,shown=[],slides=null;
 const blocked=()=>busy||!!postEditors.inlineDailyEditor?.saving;
 const add=button('+','secondary post-photo-add',()=>{if(!blocked())input.click()});add.setAttribute('aria-label','사진 추가');adding.append(add);
 list.classList.add('post-photos');list.setAttribute('aria-label','사진 순서');list.before(stage);input.closest('label').append(count);
 function address(item){
  if(!item.file)return postSlideUrl({id:form.elements.id.value},item);
  if(!urls.has(item))urls.set(item,URL.createObjectURL(item.file));
  return urls.get(item);
 }
 function mark(){for(const [item,tile] of tiles)tile.firstChild.setAttribute('aria-pressed',String(item===chosen))}
 function tileOf(item){
  const tile=make('li','post-photo'),pick=button('','post-photo-pick',()=>{chosen=item;slides.showSlide(items.indexOf(item));mark()});
  const img=make('img');img.src=address(item);img.alt='';img.draggable=false;img.decoding='async';
  const drop=button('×','post-photo-remove',()=>{
   if(blocked())return;
   const at=items.indexOf(item);remove(item);
   (tiles.get(items[Math.min(at,items.length-1)])?.firstChild||add).focus({preventScroll:true});
  });
  pick.append(img,make('span','post-photo-number'));
  pick.addEventListener('keydown',event=>{
   const at=items.indexOf(item),to=at+({ArrowLeft:-1,ArrowRight:1}[event.key]||0);
   if(to===at)return;
   event.preventDefault();
   if(items[to]&&!blocked()){chosen=item;move(at,to);pick.focus({preventScroll:true})}
  });
  tile.append(pick,drop);return tile;
 }
 sortPostPhotos(list,blocked,(from,to)=>{chosen=items[from];move(from,to)});
 return (next,working)=>{
  const at=items.indexOf(chosen);items=[...next];busy=working;
  if(!items.includes(chosen))chosen=items[Math.min(Math.max(at,0),items.length-1)]||null;
  for(const [item,url] of urls)if(!items.includes(item)){URL.revokeObjectURL(url);urls.delete(item)}
  for(const item of tiles.keys())if(!items.includes(item))tiles.delete(item);
  for(const [i,item] of items.entries()){
   if(!tiles.has(item))tiles.set(item,tileOf(item));
   const [pick,drop]=tiles.get(item).children;
   pick.lastChild.textContent=i+1;pick.setAttribute('aria-label',(i+1)+'번째 사진');
   drop.setAttribute('aria-label',(i+1)+'번째 사진 삭제');drop.disabled=busy;
  }
  add.disabled=busy;adding.hidden=items.length>=POST_SLIDES_MAX;count.textContent=items.length+'/'+POST_SLIDES_MAX;
  list.hidden=false;list.replaceChildren(...items.map(item=>tiles.get(item)),adding);
  if(items.length!==shown.length||items.some((item,i)=>item!==shown[i])){
   shown=items;stage.hidden=!items.length;
   slides=items.length?postSlides({title:'사진',slides:items.map(item=>({name:item.name,url:address(item)}))},items.indexOf(chosen)):null;
   slides?.querySelector('.post-slides-track').addEventListener('scroll',()=>{chosen=items[slides.slideAt?.()||0];mark()},{passive:true});
   stage.replaceChildren(...(slides?[slides]:[]));
  }
  mark();
 };
}
// A mouse drags at once. A finger holds first, so a swipe over the pictures still scrolls the page.
function sortPostPhotos(list,blocked,move){
 const HOLD=350;
 let start=null,held=null,timer=0;
 const follow=on=>{for(const [type,act] of [['pointermove',onMove],['pointerup',onDrop],['pointercancel',reset]])window[on?'addEventListener':'removeEventListener'](type,act)};
 function reset(){
  clearTimeout(timer);follow(false);
  if(held){list.classList.remove('post-photos-sorting');held.tiles[held.from].classList.remove('post-photo-held');for(const tile of held.tiles)tile.style.translate=''}
  start=held=null;
 }
 function lift(){
  const tiles=[...list.querySelectorAll('.post-photo')],from=tiles.indexOf(start.tile);
  if(from<0||tiles.length<2||blocked())return reset();
  const box=list.getBoundingClientRect();
  held={tiles,from,to:from,left:box.left,top:box.top,places:tiles.map(tile=>({x:tile.offsetLeft,y:tile.offsetTop}))};
  list.classList.add('post-photos-sorting');start.tile.classList.add('post-photo-held');
 }
 function onMove(event){
  if(!start||event.pointerId!==start.id)return;
  if(!held){
   if(Math.hypot(event.clientX-start.x,event.clientY-start.y)<(start.touch?10:6))return;
   if(start.touch)return reset();
   lift();if(!held)return;
  }
  // The page may have scrolled under the pointer meanwhile.
  const box=list.getBoundingClientRect(),{tiles,places,from}=held;
  const x=event.clientX-start.x-(box.left-held.left),y=event.clientY-start.y-(box.top-held.top);
  const far=place=>Math.hypot(place.x-places[from].x-x,place.y-places[from].y-y);
  held.to=places.reduce((best,place,i)=>far(place)<far(places[best])?i:best,from);
  const order=tiles.map((_,i)=>i);order.splice(held.to,0,...order.splice(from,1));
  order.forEach((was,now)=>{if(was!==from)tiles[was].style.translate=(places[now].x-places[was].x)+'px '+(places[now].y-places[was].y)+'px'});
  tiles[from].style.translate=x+'px '+y+'px';
 }
 function onDrop(event){
  if(!start||event.pointerId!==start.id)return;
  const {from,to}=held||{};reset();
  if(from!==to&&!blocked())move(from,to);
 }
 list.addEventListener('pointerdown',event=>{
  const tile=event.target.closest('.post-photo');
  if(start||!tile||event.button||!event.isPrimary||event.target.closest('.post-photo-remove')||blocked())return;
  start={tile,id:event.pointerId,x:event.clientX,y:event.clientY,touch:event.pointerType!=='mouse'};follow(true);
  if(start.touch)timer=setTimeout(lift,HOLD);
 });
 list.addEventListener('touchmove',event=>{if(held)event.preventDefault()},{passive:false});
 // A long press must lift the picture, not open the phone's own image menu.
 list.addEventListener('contextmenu',event=>{if(start?.touch)event.preventDefault()});
 list.addEventListener('dragstart',event=>event.preventDefault());
}
async function collectPostSlides(form,post){
 if(!form.elements.slides)return;
 delete post.slides;
 const {attachment_files,attachment}=await postSlidesField(form).collect();
 if(attachment_files)post.slides=attachment_files;
 else if(attachment!==undefined)post.slides=attachment?[{id:attachment.id,name:attachment.name,data:attachment.data},...(attachment.more||[])]:[];
}
// One line per picture: English | Korean | word=meaning; word=meaning. An empty line leaves a picture without a note.
const slideNoteLine=s=>[s.text||'',s.meaning||'',(s.words||[]).map(w=>w.expression+'='+w.meaning).join('; ')].map(t=>t.replace(/\s*\n\s*/g,' / ')).join(' | ').replace(/ {2}/g,' ').replace(/^[ |]+$/,'');
function showSlideNotes(form,slides=[]){
 const lines=slides.map(slideNoteLine);
 const kept=slides.some(s=>s.page)?slides:null;
 form.elements.slide_notes.value=form.elements.slide_notes.dataset.shown=lines.join('\n').trimEnd();
 form.elements.lesson.value=form.elements.lesson.dataset.shown=kept?JSON.stringify(kept):'';paintSlideNotesReady(form);
}
// What the lesson builder made (lesson-builder.js), with the same passages as lines, and the teacher's own questions at their new places.
function keepLesson(form,steps){
 const notes=steps.map(({from,words,tip,activity,...s})=>({...s,words:words.map(({expression,meaning})=>({expression:expression.trim(),meaning:meaning.trim()})),...(tip.trim()?{tip:tip.trim()}:{}),...(activity==='read'?{activity}:{})}));
 form.elements.lesson.value=notes.length?JSON.stringify(notes):'';form.elements.slide_notes.value=notes.map(slideNoteLine).join('\n').trimEnd();
 const quiz=form.elements.quiz;
 if(quiz.value)quiz.value=JSON.stringify(Object.fromEntries(Object.entries(JSON.parse(quiz.value)).map(([level,list])=>[level,list.map(q=>({...q,cut:steps.findIndex(s=>s.from===q.cut)})).filter(q=>q.cut>=0)])));
 form.elements.slide_notes.dispatchEvent(new Event('input',{bubbles:true}));
}
// A line belongs to its picture, so it moves or leaves with it. `order` holds each picture's earlier place.
// The untouched copy moves too: a new order alone still leaves the notes out of the request.
function moveSlideNotes(form,order,was){
 const notes=form.elements.slide_notes;
 const moved=text=>{const lines=text.split('\n');return [...order.map(i=>lines[i]||''),...lines.slice(was)].join('\n').trimEnd()};
 notes.value=moved(notes.value);notes.dataset.shown=moved(notes.dataset.shown||'');
 // The teacher's own questions name their picture by place too. A removed picture takes its questions along.
 const quiz=form.elements.quiz;
 if(quiz.value)quiz.value=JSON.stringify(Object.fromEntries(Object.entries(JSON.parse(quiz.value)).map(([level,list])=>
  [level,list.map(q=>({...q,cut:order.indexOf(q.cut)})).filter(q=>q.cut>=0)])));
}
// Members can practise only the pictures that have English or words, so the teacher sees which ones still lack them.
function paintSlideNotesReady(form){
 const status=form.querySelector('.post-cut-ready'),total=postSlidesField(form).count();
 const lines=form.elements.slide_notes.value.trimEnd().split('\n'),missing=[];
 for(let i=0;i<total;i++){const [text='',,words='']=(lines[i]||'').split('|').map(t=>t.trim());if(!text&&!words)missing.push(i+1)}
 form.querySelector('#dailyLessonOpen').hidden=!!total||local||!attachmentField(form.elements.attachment).names().some(name=>/\.pdf$/i.test(name));
 const passages=total?0:lines.filter(line=>line.trim()).length;
 status.hidden=!total&&!passages;form.querySelector('.post-cut-ai').hidden=!missing.length||local||!config.slideNotesAI;
 status.dataset.noticeState='info';
 status.textContent=!total?(passages?'PDF 공부 카드 '+passages+'개':''):lines.length>total?'컷 설명이 이미지보다 많아요. 한 줄에 한 컷씩 적어 주세요.':total+'컷 중 '+(total-missing.length)+'컷 공부 가능'+(missing.length?' · 설명 없는 컷 '+missing.join(', ')+'번':'');
}
function readSlideNotes(form){
 const lines=form.elements.slide_notes.value.trimEnd(),lesson=postSlidesField(form).count()?[]:JSON.parse(form.elements.lesson.value||'[]');
 // Unchanged lines are the builder's passages themselves. A line changed by hand keeps its page, activity and explanation.
 if(lesson.length&&lines===lesson.map(slideNoteLine).join('\n').trimEnd())return lesson;
 return lines?lines.split('\n').map((line,i)=>{
  const [text='',meaning='',words='']=line.split('|').map(t=>t.trim());
  const {id,page,tip,activity}=lesson[i]||{};
  return {...(page?{page,...(id?{id}:{}),...(tip?{tip}:{}),...(activity?{activity}:{})}:{}),text:text.replace(/ \/ /g,'\n'),meaning:meaning.replace(/ \/ /g,'\n'),words:words.split(';').map(w=>w.trim()).filter(Boolean).map(w=>{
   const at=w.indexOf('=');
   if(at<1||!w.slice(at+1).trim())throw Error((i+1)+'번째 줄의 단어를 단어=뜻 형식으로 적어 주세요.');
   return {expression:w.slice(0,at).trim(),meaning:w.slice(at+1).trim()};
  })};
 }):[];
}
function collectSlideNotes(form,post){
 const lines=form.elements.slide_notes.value.trimEnd();
 // Untouched notes stay out of the request, so an open editor never erases what AI wrote meanwhile.
 if(form.elements.id.value&&lines===(form.elements.slide_notes.dataset.shown||'')&&form.elements.lesson.value===(form.elements.lesson.dataset.shown||'')){delete post.slide_notes;return}
 post.slide_notes=readSlideNotes(form);
}
// The teacher's own 공부하기 questions. The form counts pictures by their place; the server keeps them by picture.
function showQuiz(form,post){
 const cuts=post.slides?.length?post.slides:post.pdf_cuts||[],place=id=>cuts.findIndex(s=>s.id===id);
 form.elements.quiz.value=post.quiz?JSON.stringify(Object.fromEntries(Object.entries(post.quiz).map(([level,list])=>[level,list.map(({slide,...q})=>({...q,cut:place(slide)})).filter(q=>q.cut>=0)]))):'';
}
// Claude reads the pictures that have no note yet. The teacher checks the draft before saving; written lines stay.
async function draftSlideNotes(form,control){
 if(control.disabled||!canManagePosts())return;
 const notes=form.elements.slide_notes,status=form.querySelector('.post-cut-ready'),field=postSlidesField(form);
 const post=form.elements.id.value,same=()=>canManagePosts()&&form.elements.id.value===post;
 let done=0,problem='';
 control.disabled=notes.readOnly=true;
 try{
  const ids=await field.upload();let lines=notes.value.split('\n');
  const empty=ids.map((id,i)=>({id,i})).filter(({i})=>{const [text='',,words='']=(lines[i]||'').split('|').map(t=>t.trim());return !text&&!words});
  for(let at=0;at<empty.length;at+=4){
   const batch=empty.slice(at,at+4);
   setStudioNotice(status,'AI가 그림을 읽는 중… '+at+' / '+empty.length+'컷');
   const {notes:drafts}=await api('admin/slide-notes',{slides:batch.map(s=>s.id)});
   if(!same()){done=0;return}
   // The pictures may have been moved or removed meanwhile, and their lines with them.
   const now=field.ids();lines=notes.value.split('\n');
   while(lines.length<now.length)lines.push('');
   batch.forEach(({id},n)=>{const line=slideNoteLine(drafts[n]),i=now.indexOf(id);if(line&&i>=0){lines[i]=line;done++}});
   notes.value=lines.join('\n').trimEnd();
  }
 }catch(e){problem=e.message}
 finally{
  control.disabled=notes.readOnly=false;
  if(done){form.querySelector('.post-cut-notes').open=true;notes.dispatchEvent(new Event('input',{bubbles:true}))}else paintSlideNotesReady(form);
  if(problem)setStudioNotice(status,problem,'error');
  else if(!done&&same())setStudioNotice(status,'그림에서 영어 글자를 찾지 못했어요.');
  else if(done)setStudioNotice(status,status.textContent+' · AI가 쓴 내용을 확인해 주세요.');
 }
}
function postStudyButton(post,cls='post-slides-study'){
 const study=button('공부하기',cls,()=>void studyWholePost(post.id,study));
 study.setAttribute('aria-label',post.title+' 공부하기');
 return study;
}
function postVocabulary(cuts){
 return new Map(cuts.flatMap(cut=>(cut.words||[]).map(w=>[slideWordKey(w),{...w,sentence:cut.text}])));
}
async function savePostVocabulary(words,done,allowed,owner,post){
 let added=0;
 for(const word of words){
  if(!allowed())return;
  const key=slideWordKey(word);
  if(done.has(key))continue;
  if(!await keepPostWord(word,owner,post))added++;
  done.add(key);
 }
 if(allowed())wordsKeptNotice(added);
}
const slideWordKey=word=>JSON.stringify([word.expression,word.meaning]);
// What is kept stays one press away: the button that added it opens it (owner report, December 31, 2026).
function openSavedNotebook(kind){
 if(!canUseVocabulary())return;
 if($('#dailyPostPopup')?.open)$('#dailyPostPopup').close();
 $('#'+kind+'Month').value='all';$('#'+kind+'Search').value='';
 if(kind==='vocab'){$('#vocabFolder').value='all';vocabPage=1}else{$('#scrapSource').value='all';scrapPage=1}
 activateMyLessonTab('vocab');selectNotebookPane(kind);
}
// The notice of kept words opens the wordbook, as the notice of a scrap opens its practice.
function wordsKeptNotice(added){
 const text=added?'단어장에 추가되었습니다':'이미 단어장에 있습니다';
 if(!studioLearningInteractive())return savedNotice(text);
 studioToast(text,button('단어장 보기','',()=>{$('#studioToast').classList.remove('show');openSavedNotebook('vocab')}));
}
// The words kept so far, shared by every post: the wordbook as last read, and what was added since.
let postWords={};
function postWordsKept(){
 const owner=student?.id;
 if(postWords.owner!==owner||postWords.read!==vocabItems)
  postWords={owner,read:vocabItems,kept:new Set(vocabOwner===owner?vocabItems.map(slideWordKey):[])};
 return postWords.kept;
}
// A kept picture or post opens its practice, or its place in the notebook when it has no words.
const keptScrapAction=(cuts,match)=>studioLearningInteractive()&&cuts.some(cut=>cut.text||cut.words?.length)
 ?['공부하기',()=>openKeptScrap(match)]:['스크랩 보기',()=>openSavedNotebook('scrap')];
const keptPostAction=post=>keptScrapAction(scrapLessonCuts(post),r=>r.post_id==='daily:'+post.id);
// The bookmark icon of a whole post.
function keptPostBookmark(post,control){
 if(!post.scrapped)return control;
 const [name,open]=keptPostAction(post);
 control.disabled=false;control.onclick=open;control.title='스크랩 완료 · '+name;control.setAttribute('aria-label',control.title);
 return control;
}
// Under a post of the content home that has no picture slides: its words and the post itself.
function postWholeTools(post){
 const quick=make('div','post-cut-quick'),words=postPdfWords(post,true);
 function paint(){
  const [name,open]=post.scrapped?keptPostAction(post):['스크랩',async()=>{await saveDailyScrap(post,scrap);paint()}];
  const scrap=button('','secondary post-cut-scrap',open);
  scrap.append(notebookGlyph('scrap'),make('span','',name));
  quick.replaceChildren(...words?[words.addAll]:[],scrap);
 }
 paint();return quick;
}
function postWordRow(word,save,kept,busy,wholeButton=false){
 const row=make('li','post-word'),text=make('span','post-word-text');
 const name=make('strong','',word.expression);name.lang='en';text.append(name,make('span','',word.meaning));row.append(text);
 if(save){
  const add=button(kept?'✓':'+','secondary post-word-add',()=>save(word));
  if(wholeButton){
   add.prepend(text);
   add.classList.add('picture-word');
   if(kept)add.classList.add('is-kept');
   add.setAttribute('aria-description',word.meaning||'');
  }
  add.setAttribute('aria-label',word.expression+(kept?' 단어장에 추가됨':' 단어장에 추가'));add.disabled=kept||busy;row.append(add);
 }
 return row;
}
// Keeps one word of a post in the member's vocabulary. True when it was there already.
async function keepPostWord(word,owner,post){
 const item={expression:word.expression,meaning:word.meaning,...(word.sentence?{source_sentence:word.sentence.replace(/\n/g,' ')}:{}),...notebookOrigin('toofish',post.id)};
 const result=local?saveLocalExcerpt('vocab',item):await api('studio/action',{...item,action:'vocab_add',account:owner});
 return !!result?.already_saved;
}
const pdfPageUrl=(post,page)=>'/api/post-thumbnail/'+encodeURIComponent(post)+'?large=1&page='+page;
function postPdfFile(post){
 return attachmentList(post.attachment,{daily_id:post.id}).map(file=>({...file,daily_id:post.id})).find(file=>/\.pdf$/i.test(file.name||''));
}
function postPracticeSignIn(){
 const dialog=$('#dailyPostPopup');if(dialog?.open)dialog.close();view('loginPage');
}
// The authenticated Reader already knows how to open authorized referenced documents.
// A visitor reading a published file uses the browser's native PDF preview, not a private Reader session.
async function openPostPdf(post,trigger,page=null){
 const file=postPdfFile(post);if(!file||!post.published)return;
 if(qaIdentity()&&studioLearningInteractive()){
  const {data,...source}=file;await openLessonAttachment(source,trigger,{origin:notebookOrigin('toofish',post.id),...(Number.isInteger(page)?{targetPage:page}:{})});return;
 }
 const tab=window.open('about:blank','_blank');
 if(!tab){centerNotice('PDF를 보려면 팝업을 허용해 주세요.');return}
 tab.opener=null;
 try{
  if(!file.data)file.data=(await studioJsonRequest('post-attachment?'+new URLSearchParams(attachmentReference(file)))).attachment.data;
  const bytes=await attachmentBytes(file);
  if(tab.closed)return;
  const url=URL.createObjectURL(new Blob([bytes],{type:'application/pdf'}));
  tab.location.replace(url+(Number.isInteger(page)?'#page='+page:''));
  setTimeout(()=>URL.revokeObjectURL(url),300000);
 }catch(e){tab.close();centerNotice(e.message)}
}
function postPdfOpenButton(post,label='PDF'){
 const control=button(label,'secondary lesson-document-open',e=>void openPostPdf(post,e.currentTarget));
 control.setAttribute('aria-label',(postPdfFile(post)?.name||post.title)+' · PDF 보기');control.title='PDF 보기';return control;
}
function postPdfCardActions(post){
 const row=make('div','reading-actions post-pdf-card-actions');row.append(postPdfOpenButton(post,'PDF 보기'));
 if(scrapLessonCuts(post).length&&studioLearningInteractive()){
  if(canUseVocabulary())row.append(postStudyButton(post,'secondary'));
  else if(!student&&!admin)row.append(button('공부하기','secondary',postPracticeSignIn));
 }
 return row;
}
function postPdfGroups(post){
 const pages=new Map();
 for(const cut of post.pdf_cuts||[]){
  if(!Number.isInteger(cut.page)||cut.page<1)continue;
  if(!pages.has(cut.page))pages.set(cut.page,[]);
  pages.get(cut.page).push(cut);
 }
 return [...pages].map(([page,cuts])=>({page,cuts,words:[...postVocabulary(cuts).values()]}));
}
// The first page of a post's PDF, so the post shows what it holds (owner request, December 30, 2026).
function pdfCover(post){
 if(local||!post.published||post.slides?.length||!postPdfFile(post))return null;
 const img=make('img','post-pdf-cover');img.alt=post.title+' PDF 첫 쪽';img.loading='lazy';img.decoding='async';img.onerror=()=>img.remove();
 img.src=pdfPageUrl(post.id,1);img.setAttribute('role','button');img.tabIndex=0;img.setAttribute('aria-label',post.title+' PDF 보기');
 const open=e=>{e.preventDefault();e.stopPropagation();void openPostPdf(post,img)};
 img.addEventListener('click',open);img.addEventListener('keydown',e=>{if(e.key==='Enter'||e.key===' ')open(e)});return img;
}
// Every word chosen from a post's PDF, under the opened post. Members keep one, or all of them.
function postPdfWords(post,icon=false){
 const groups=post.slides?.length?[]:postPdfGroups(post),words=[...postVocabulary(groups.flatMap(g=>g.cuts)).values()];
 if(!groups.length)return null;
 const owner=student?.id,done=postWordsKept(),allowed=()=>student?.id===owner&&canUseVocabulary()&&post.published;
 const panel=make('section','post-words post-pdf-words'),list=make('ul','post-words-list'),all=button('','secondary',()=>words.every(word=>done.has(slideWordKey(word)))?openSavedNotebook('vocab'):void keep(words));
 const heading=make('h4','post-words-title','Vocabulary'),select=make('select'),row=make('div','reading-actions'),pageAll=button('이 페이지 단어 저장','secondary',()=>void keep(current().words));
 select.setAttribute('aria-label','학습 페이지');
 for(const group of groups)select.append(new Option('페이지 '+group.page,group.page));
 select.append(new Option('전체 단어','all'));
 const current=()=>groups.find(g=>String(g.page)===select.value)||{page:null,cuts:groups.flatMap(g=>g.cuts),words};
 const pageStudy=button('이 페이지 공부하기','secondary',()=>{const page=current().page;if(!page)return;if(allowed())void studyWholePost(post.id,pageStudy,page);else if(!student&&!admin)postPracticeSignIn()});
 const read=button('이 페이지 PDF 보기','secondary',e=>void openPostPdf(post,e.currentTarget,current().page));
 panel.append(heading,select,row,list);row.append(read,pageStudy,pageAll);let busy=false;
 select.hidden=groups.length===1;
 select.addEventListener('change',()=>{paint();panel.dispatchEvent(new Event('pdfpagechange'))});
 function paint(){
  const group=current();
  list.replaceChildren(...group.words.map(word=>postWordRow(word,allowed()?word=>void keep([word]):null,done.has(slideWordKey(word)),busy,!icon)));
  const every=words.every(word=>done.has(slideWordKey(word)));
  all.replaceChildren(...icon?[notebookGlyph('vocab'),make('span','',every?'단어장':'+ 모든단어')]:[every?'단어장':'모든단어']);all.setAttribute('aria-label',every?'단어장 보기':'모든단어 단어장에 추가');
  all.hidden=!words.length||!allowed();all.disabled=busy;
  pageAll.hidden=!group.page||!group.words.length||!allowed()||group.words.every(word=>done.has(slideWordKey(word)));pageAll.disabled=busy;
  read.hidden=!group.page;pageStudy.hidden=!group.page||(!allowed()&&(student||admin))||!studioLearningInteractive();
 }
 async function keep(chosen){
  if(!allowed()||busy)return;
  busy=true;paint();
  try{await savePostVocabulary(chosen,done,allowed,owner,post)}
  catch(e){if(allowed())studioProblem(e.message)}
  finally{busy=false;paint()}
 }
 panel.currentCuts=()=>current().cuts;panel.addAll=all;paint();return panel;
}
// The words of the picture on screen, with their meanings, beside the caption: always open. In the opened post every picture
// offers the folded vocabulary for the entire post.
function postSlideWords(post,open,save=null,vocabulary=postVocabulary(post.slides)){
 const panel=make('section','post-words'),every=[...vocabulary.values()];
 if(!every.length)return null;
 panel.style.setProperty('--word-rows',Math.max(...post.slides.map(s=>s.words?.length||0)));
 const title=make('h4','post-words-title','Vocabulary'),list=make('ul','post-words-list'),all=make('ul','post-words-all');
 const subject=save?'단어 전체보기':'단어 전체보기 ('+every.length+'개)',fold=button('','post-words-fold',()=>show(all.hidden));
 const show=open=>{all.hidden=!open;studioFoldControl(fold,open,subject)};
 const heading=open?make('div','picture-word-heading'):title;
 if(open)heading.append(title);
 let shown=null;panel.append(heading,list,fold,all);
 function paint(slide,done=new Set(),busy=false){
  const words=slide.words||[],ends=slide===post.slides[0]||slide===post.slides.at(-1);
  // Another picture starts folded again; keeping a word does not fold the list.
  if(slide!==shown)show(false);shown=slide;
  const line=word=>postWordRow(word,save,done.has(slideWordKey(word)),busy,open);
  if(open&&!save)title.textContent='Vocabulary ('+words.length+'개)';
  heading.hidden=list.hidden=ends&&!words.length;fold.hidden=!open;panel.hidden=!open&&list.hidden;
  list.replaceChildren(...words.map(w=>line({...w,sentence:slide.text})));
  if(!words.length)list.append(make('li','post-word-none','이 그림에는 새 단어가 없어요.'));
  if(open)all.replaceChildren(...every.map(line));
 }
 return {panel,paint,heading};
}
// The buttons that keep the words of the picture on screen, or the picture, for members. The picture itself shows the words.
// On the content home (`home`) a picture without words offers the post's words, so the scrap button is never alone.
function postCutTools(post,open,home=false){
 // The list and the opened post share what was already added.
 const quick=make('div','post-cut-quick'),owner=student?.id,done=postWordsKept(),kept=new Set(post.scrapped_slides||[]);
 const vocabulary=postVocabulary(post.slides),episode=[...vocabulary.values()];
 const allowed=()=>student?.id===owner&&canUseVocabulary();
 const extras=open?make('div','picture-extras'):null;
 const words=postSlideWords(post,open,word=>void run(()=>addAll([word])),vocabulary);
 let shown=null,busy=false;
 async function run(task){
  if(!allowed()||busy)return;
  busy=true;for(const b of [...quick.children,...extras?.children||[],...words?.panel.querySelectorAll('.post-word-add,.post-cut-add')||[]])b.disabled=true;
  try{await task()}catch(e){if(allowed())studioProblem(e.message)}
  finally{busy=false;if(allowed())paint(shown)}
 }
 const addAll=words=>savePostVocabulary(words,done,allowed,owner,post);
 function paint(slide){
  shown=slide;const actions=[];
  const remaining=word=>!done.has(slideWordKey(word));
  const rest=[...postVocabulary([slide]).values()].filter(remaining);
  // Detail separates the entire post from this picture. Keep the feed compact.
  const left=episode.filter(remaining);
  const ends=slide===post.slides[0]||slide===post.slides.at(-1)||home&&!slide.words?.length;
  extras?.replaceChildren();
  if(open?left.length:ends&&left.length>rest.length){
   const whole=button('','secondary post-cut-all',()=>void run(()=>addAll(left)));
   if(extras){
    whole.append(make('span','',left.length+'개 +'));
    whole.setAttribute('aria-label','게시글 단어 '+left.length+'개 추가');
    whole.title='이 게시글에서 아직 저장하지 않은 단어 '+left.length+'개 추가';
    extras.append(whole);
   }else{
    whole.append(notebookGlyph('vocab'),make('span','','+ 모든단어'));whole.setAttribute('aria-label','모든단어 단어장에 추가');
    actions.push(whole);
   }
  }
  if(open)words?.heading.querySelector('.post-cut-add')?.remove();
  if(rest.length){
   const every=button(open?'':'단어추가','secondary',()=>void run(()=>addAll(rest)));
   if(open){
    every.append(make('span','',rest.length+'개 +'));
    every.classList.add('post-cut-add');
    every.title='이 그림의 단어 '+rest.length+'개 추가';
    every.setAttribute('aria-label',every.title);
    every.disabled=busy;words.heading.append(every);
   }else actions.push(every);
  }
  if(!rest.length&&!actions.length&&!extras?.childElementCount&&(slide.words?.length||ends&&episode.length)){
   const book=button('','secondary',()=>openSavedNotebook('vocab'));
   if(open){book.classList.add('is-kept');book.title='저장됨 · 단어장 보기'}
   book.append(notebookGlyph('vocab'),make('span','','단어장'));book.setAttribute('aria-label','단어장 보기');
   if(extras&&words)extras.append(book);else actions.push(book);
  }
  const same=r=>r.slide?.id===slide.id,has=kept.has(slide.id),
   // A kept picture without words, such as a cover, has nothing to practise: its button starts the whole post.
   whole=has&&!local&&studioLearningInteractive()&&!slide.words?.length&&episode.length,
   [name,practise]=whole?['공부하기',()=>void studyWholePost(post.id,scrap)]:has?keptScrapAction([slide],same):['스크랩'];
  const scrap=button('','secondary post-cut-scrap',practise||(()=>void run(async()=>{
   if(local){
    const rows=extraRows(),number=post.slides.indexOf(slide)+1;
    if(rows.filter(r=>r.kind==='scrap'&&r.owner===owner).length>=300)throw Error('최대 300개까지 스크랩할 수 있습니다.');
    extraPut(rows,'scrap',owner,{title:post.title+' · '+number+' / '+post.slides.length,text:[slide.text,slide.meaning].filter(Boolean).join('\n')||post.title,source_type:'slide',source_kind:'community',post_created:post.created,slide});
   }else await api('studio/action',{action:'slide_scrap_add',post_id:post.id,slide_id:slide.id});
   kept.add(slide.id);post.scrapped_slides=[...kept];scrapKeptNotice([slide],same,post);
  })));
  // The shared notebook button is icon-only at a fixed width; this one names the picture it keeps.
  scrap.append(notebookGlyph('scrap'),make('span','',open&&has?'저장됨':name));
  if(whole){scrap.dataset.wholePost='1';scrap.setAttribute('aria-label','글 전체 공부하기')}
  actions.push(scrap);
  // A swipe during a save must not offer a second one.
  if(busy)for(const b of actions)b.disabled=true;
  if(open&&has){
   scrap.classList.add('is-kept');
   scrap.title='저장됨 · '+(whole?'글 전체 ':name==='공부하기'?'이 그림 ':'')+name;
   scrap.setAttribute('aria-label',scrap.title);
  }
  if(busy&&extras?.firstChild)extras.firstChild.disabled=true;
  quick.replaceChildren(...actions);words?.paint(slide,done,busy);
 }
 return {quick,paint,words,extras};
}
// In detail, learning actions follow the current vocabulary, even when there are no words.
function placePictureActions(post,slides,actions,layout,menu){
 const words=slides.words;
 actions.classList.add('picture-actions');
 actions.setAttribute('role','group');actions.setAttribute('aria-label','이 그림 학습');
 if(words){
  const row=make('div','picture-vocabulary');
  const fold=words.querySelector('.post-words-fold');
  fold.before(row);row.append(fold);
  words.querySelector('.post-words-all').after(actions);
  if(slides.tools)row.append(slides.tools.extras);
 }else layout.after(actions);
 const shadow=actions.querySelector('.study-shadow-toggle');
 if(shadow)actions.append(shadow);
 if(slides.tools)return;
 if(!post.published)return;
 const teacher=canManagePosts();
 if(!teacher&&(student||admin||config.review||window.studioMockExam))return;
 const sample=make('div','picture-sample');
 const login=()=>{
  if(sample.querySelector('.picture-login'))return;
  const prompt=make('div','picture-login','로그인하면 내 노트에 저장할 수 있어요.');
  const signIn=button('로그인','secondary',()=>{$('#dailyPostPopup').close();openStudentAuth(false)});
  prompt.append(signIn);sample.append(prompt);signIn.focus();
 };
 const add=button('단어추가','secondary post-cut-add',login),keep=button('스크랩','secondary',login);
 keep.prepend(notebookGlyph('scrap'));sample.append(add,keep);
 const update=()=>{
  const slide=post.slides[slides.slideAt?.()||0];
  add.hidden=!slide.words?.length;
  sample.querySelector('.picture-login')?.remove();
 };
 update();slides.addEventListener('picturechange',update);
 if(teacher){
  add.disabled=keep.disabled=true;sample.hidden=true;
  const preview=button('수강생 버튼 미리보기','secondary',()=>{
   sample.hidden=!sample.hidden;
   preview.textContent=sample.hidden?'수강생 버튼 미리보기':'미리보기 닫기';
  });
  sample.append(make('small','','수강생 미리보기 · 저장되지 않아요'));menu.append(preview);
 }
 if(shadow)shadow.before(sample);else actions.append(sample);
}
// The list and detail use the same live controls in different positions.
function postSlideActions(actions,tools){
 actions.classList.add('post-slides-actions');
 if(tools)actions.append(tools.quick);
}
// The same current-picture controls power the board and the opened post. Build
// menu items at open time (a swipe or completed save may have repainted them).
function postSlideLearningItems(root){
 if(!root)return [];
 const selectors=['.post-cut-quick button','.picture-word-heading .post-cut-add','.picture-extras button','.post-slides-study'];
 const sources=[...root.querySelectorAll(selectors.join(','))].filter(source=>!source.hidden);
 // A kept picture without words already offers 글 전체 공부하기: the post's own study button would repeat it.
 const whole=sources.some(source=>source.dataset.wholePost);
 return sources.filter(source=>!(whole&&source.classList.contains('post-slides-study'))).map(source=>{
  const all=source.classList.contains('post-cut-all')||source.getAttribute('aria-label')==='모든단어 단어장에 추가',add=source.classList.contains('post-cut-add');
  const scrap=source.classList.contains('post-cut-scrap'),study=source.classList.contains('post-slides-study');
  const text=source.textContent.trim(),label=source.getAttribute('aria-label');
  const name=all?'단어추가 · '+(label||text):add?'단어추가 · '+(label||text):
   study?'공부하기':scrap&&text!=='스크랩'?(label||'스크랩한 그림 '+text):text;
  const item=button(name,'secondary',()=>{if(source.isConnected&&!source.disabled)source.click()});
  item.disabled=source.disabled;if(study||source.dataset.wholePost)item.dataset.wholeLesson='1';item.dataset.postMenuAction=study?'study':scrap?'scrap':all?'all-words':add||text==='단어추가'?'words':'vocabulary';
  return item;
 }).sort((a,b)=>Number(a.dataset.postMenuAction==='study')-Number(b.dataset.postMenuAction==='study')||Number(a.dataset.postMenuAction==='scrap')-Number(b.dataset.postMenuAction==='scrap'));
}
function postSlideMenu(post,items){
 const list=items.filter(Boolean);
 const open=studioMoreControl(button('','secondary post-slides-more',()=>{
  const sheet=make('dialog','post-slides-sheet');sheet.setAttribute('aria-label',post.title+' · 더보기');
  // Sharing keeps the sheet open for its status; other choices close it before they act.
  const root=open.closest('.daily-post')||$('#dailyPostPopupBody')?.querySelector('.daily-post');
  let learning=[],place=()=>{};
  const paintLearning=()=>{
   const focused=learning.includes(document.activeElement);
   for(const item of learning)item.remove();
   learning=postSlideLearningItems(root);
   for(const item of [...learning,...list])item.classList.add('post-sheet-item');
   sheet.prepend(...learning);
   // A kept post's own 공부하기 opens the same whole-post lesson as the live one above it.
   for(const item of list)if(item.dataset?.postKept&&learning.some(live=>live.dataset.wholeLesson))item.remove();
   place();if(focused)learning[0]?.focus({preventScroll:true});
  };
  sheet.append(...list);paintLearning();
  // A swipe still settling, or a finished save, replaces the live buttons: follow them while the menu is open.
  const quick=root?.querySelector('.post-cut-quick'),watch=quick&&new MutationObserver(paintLearning);
  watch?.observe(quick,{childList:true});
  // Credits the licences ask for, out of the way of the story.
  const credit=(open.closest('.daily-post')||$('#dailyPostPopup'))?.querySelector('.post-music .music-credit');
  if(credit){const song=make('p','tiny post-sheet-note',credit.textContent.startsWith('Music:')?'':'음악 · ');song.append(...credit.cloneNode(true).childNodes);sheet.append(song)}
  const rights=studioCopyrightLine();rights.classList.add('post-sheet-note');sheet.append(rights);
  sheet.addEventListener('click',event=>{
   if(event.target===sheet)sheet.close();
   else if(event.target.closest('button')&&!event.target.closest('[data-sheet-stay]'))sheet.close();
  },true);
  const shut=()=>sheet.close();window.addEventListener('resize',shut);
  sheet.addEventListener('close',()=>{watch?.disconnect();window.removeEventListener('resize',shut);sheet.remove();if(open.isConnected)open.focus({preventScroll:true})});
  document.body.append(sheet);sheet.showModal();
  // A short list beside the button, so the post stays in view. It opens upward when there is more room there.
  place=()=>{
   sheet.style.removeProperty('max-height');
   const at=open.getBoundingClientRect(),edge=8,below=innerHeight-at.bottom-edge,up=below<sheet.offsetHeight&&at.top>below;
   sheet.style.setProperty('max-height',Math.max(120,(up?at.top:below)-edge)+'px','important');
   sheet.style.left=Math.max(edge,at.right-sheet.offsetWidth)+'px';
   sheet.style.top=(up?at.top-sheet.offsetHeight:at.bottom)+'px';
  };
  // Shared icons join the items just after they are added and widen the list: place it again once they are in.
  place();requestAnimationFrame(()=>{if(sheet.open)place()});
 }),'게시글 더보기');
 open.setAttribute('aria-haspopup','dialog');return open;
}
function postSlideHeader(post,meta,menu){
 // The board is Toofish; the post is written by the studio's own profile (owner decision, December 30, 2026).
 const face=make('span','post-slides-face'),name=make('div','post-slides-name');face.setAttribute('aria-hidden','true');
 if(dailyAuthor.avatar)paintAvatar(face,dailyAuthor.avatar,dailyAuthor.username);
 else{const icon=make('img');icon.src='/static/blissful-icon-192.png';icon.alt='';face.append(icon)}
 name.append(make('span','',dailyAuthor.username),make('div','post-slides-info'));
 name.lastChild.append(...[...meta.childNodes].slice(1).filter(node=>node.textContent!==post.source));meta.replaceChildren(face,name,menu);
}
// "Swipe" is how the pictures work, not what the post is about: the arrows, bar and count already say it.
// A last line that only says so stays in the saved text and out of the introduction.
const SWIPE_LINE=/(^|\n)[^\S\n]*옆으로[^\S\n]*넘겨[^\S\n]*(보세요|주세요)[.!~]*\s*$/;
const withoutSwipeLine=text=>SWIPE_LINE.test(text||'')?text.replace(SWIPE_LINE,'').trimEnd():text||'';
function dropSwipeLine(body){
 const texts=[],walk=document.createTreeWalker(body,NodeFilter.SHOW_TEXT);
 while(walk.nextNode())if(walk.currentNode.data.trim())texts.push(walk.currentNode);
 const last=texts.at(-1);if(!last||!SWIPE_LINE.test(last.data))return;
 last.data=withoutSwipeLine(last.data);
 // Its empty line goes too.
 for(let node=last;node!==body&&!node.textContent.trim()&&!node.querySelector?.('img');){
  const parent=node.parentNode;
  while(node.previousSibling&&(node.previousSibling.nodeName==='BR'||!node.previousSibling.textContent.trim()&&!node.previousSibling.querySelector?.('img')&&node.previousSibling.nodeName!=='IMG'))node.previousSibling.remove();
  node.remove();node=parent;
 }
}
function postSlideUrl(post,slide,display=false){
 if(slide.url)return slide.url;
 if(slide.data)return 'data:image/'+(/\.png$/i.test(slide.name)?'png':'jpeg')+';base64,'+slide.data;
 return '/api/post-slide/'+encodeURIComponent(post.id)+'/'+encodeURIComponent(slide.id)+(display?'?view=display':'');
}
// A touchpad rarely moves straight down. Over the pictures the browser gives the whole gesture to the sideways track, so
// the page stood still and the picture shook. A mostly vertical move scrolls the page, or the opened post, instead.
function passVerticalWheel(track){
 track.addEventListener('wheel',e=>{
  if(!e.deltaX||!e.cancelable||e.ctrlKey||e.shiftKey||Math.abs(e.deltaY)<=Math.abs(e.deltaX))return;
  e.preventDefault();
  let box=track.parentElement;
  while(box&&box!==document.body&&!(box.scrollHeight>box.clientHeight+1&&/auto|scroll/.test(getComputedStyle(box).overflowY)))box=box.parentElement;
  const page=!box||box===document.body;
  if(page&&track.closest('dialog'))return;
  (page?window:box).scrollBy({top:e.deltaY*(e.deltaMode===1?16:e.deltaMode===2?innerHeight:1),behavior:'instant'});
 },{passive:false});
}
// The list and the opened post hand the place over, so a reader goes on from the same picture.
function postSlides(post,start=0,open=false){
 const total=post.slides.length,first=Math.min(start,total-1),wrap=make('div','post-slides'),track=make('div','post-slides-track');
 wrap.setAttribute('role','group');wrap.setAttribute('aria-roledescription','carousel');wrap.setAttribute('aria-label',post.title+' · 이미지 '+total+'장');
 track.tabIndex=0;track.setAttribute('aria-label','옆으로 넘겨 보기');
 track.append(...post.slides.map((slide,i)=>{
  const img=make('img');img.alt=post.title+' '+(i+1)+' / '+total;img.decoding='async';img.draggable=false;
  // The browser fetches the first picture once its post is near the screen. The others wait for load().
  if(i===first){img.loading='lazy';img.src=postSlideUrl(post,slide,!open)}
  return img;
 }));
 wrap.append(track);passVerticalWheel(track);
 const tools=canUseVocabulary()&&post.published?postCutTools(post,open):null;
 if(tools)tools.paint(post.slides[first]);
 // Visitors and the teacher read the words without the buttons.
 const reading=tools?null:postSlideWords(post,open);reading?.paint(post.slides[first]);
 wrap.tools=tools;wrap.words=(tools?.words||reading)?.panel;
 const study=tools&&!local&&wrap.words?postStudyButton(post,open?'post-slides-study':'post-slides-next post-slides-study'):null;
 if(study&&open)wrap.words.append(study);
 if(total<2){
  if(study&&!open){const foot=make('div','post-slides-foot');foot.append(study);wrap.append(foot)}
  return wrap;
 }
 const count=make('span','post-slides-count'),bar=make('div','post-slides-bar'),following=dailyRows.find(p=>p.id===post.next_episode);
 // Only after the last picture, and only within the same series.
 const on=following?button('다음 화 ›','post-slides-next',()=>openNextEpisode(following.id)):null;
 if(on){on.setAttribute('aria-label','다음 화: '+following.title);on.title=following.title}
 // All entry points use the same bounded dot window and exact page count.
 const paintDots=studioPageDots(bar,total),ends=[open?null:study,on].filter(Boolean);
 let at=first,width=0,seen=false;
 // Keep the next picture ready, not the next two plus the previous one.
 function load(){
  for(const i of [at,at+1]){const img=track.children[i];if(img&&!img.hasAttribute('src'))img.src=postSlideUrl(post,post.slides[i],!open)}
 }
 const go=i=>track.scrollTo({left:i*track.clientWidth,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
 const arrow=(label,text,step)=>{const b=button(text,'post-slides-arrow',()=>go(at+step));b.setAttribute('aria-label',label);b.title=label;return b};
 const back=arrow('이전 이미지','‹',-1),next=arrow('다음 이미지','›',1);
 function paint(){
  tools?.paint(post.slides[at]);reading?.paint(post.slides[at]);
  if(open)wrap.dispatchEvent(new Event('picturechange'));
  count.textContent=(at+1)+' / '+total;back.hidden=!at;next.hidden=at===total-1;
  // At either end a swipe past the picture can trigger browser history.
  // Keep vertical scrolling and pinch zoom available at both edges.
  track.style.touchAction=!at?'pan-right pan-y pinch-zoom':next.hidden?'pan-left pan-y pinch-zoom':'';
  paintDots(at);
  if(on)on.hidden=at!==total-1;
  if(seen)load();
 }
 track.addEventListener('scroll',()=>{
  // The browser scrolls on its own while the frame changes size; that is not a swipe.
  if(!width||track.clientWidth!==width)return;
  const now=Math.max(0,Math.min(total-1,Math.round(track.scrollLeft/(track.clientWidth||1))));
  if(now!==at){at=now;paint()}
 },{passive:true});
 // A resized or rotated screen keeps the same image in view.
 new ResizeObserver(()=>{
  const next=track.clientWidth;if(!next||next===width)return;
  width=next;track.scrollTo({left:at*width,behavior:'instant'});
 }).observe(track);
 track.addEventListener('keydown',e=>{
  const step={ArrowLeft:-1,ArrowRight:1}[e.key];
  if(step){e.preventDefault();go(Math.max(0,Math.min(total-1,at+step)))}
 });
 // Below the picture: a corner of it may hold a logo, and its foot the subtitles.
 const foot=make('div','post-slides-foot');foot.append(bar,...ends,count);
 wrap.append(back,next,foot);paint();
 // A post further down the feed loads nothing more until the reader comes near it.
 new IntersectionObserver((entries,watch)=>{if(entries.some(e=>e.isIntersecting)){watch.disconnect();seen=true;load()}},{rootMargin:'200px'}).observe(track);
 wrap.slideAt=()=>at;
 wrap.showSlide=i=>{at=i;paint();track.scrollTo({left:at*track.clientWidth,behavior:'instant'})};
 return wrap;
}
// Android and desktop Chrome refuse more than 10 files in one share. Safari, also behind Chrome on an iPhone, takes them all.
const photoShareLimit=()=>/Chrome\//.test(navigator.userAgent)?10:POST_SLIDES_MAX;
const photoSources=post=>post.slides?.length?post.slides.map(slide=>postSlideUrl(post,slide)):previewImages(post);
// The pictures themselves go to Instagram, KakaoTalk or the photo album, not a link.
function photoShare(post,status){
 const sources=photoSources(post),total=sources.length,limit=photoShareLimit(),ready=new Map();
 const brand=post.slides?.length?'Toofish-':'Blissful-';
 let sent=0,busy=false;
 async function load(i){
  const response=await fetch(sources[i]);
  if(!response.ok)throw Error();
  const blob=await response.blob(),kind=blob.type.match(/^image\/(png|webp|gif)$/)?.[1]||'jpeg';
  return new File([blob],brand+String(i+1).padStart(2,'0')+'.'+kind.replace('jpeg','jpg'),{type:'image/'+kind});
 }
 // Each picture is fetched once. A failed one is fetched again on the next tap.
 const file=i=>{if(!ready.has(i)){const task=load(i);task.catch(()=>ready.delete(i));ready.set(i,task)}return ready.get(i)};
 const files=(from,to)=>Promise.all(sources.slice(from,to).map((_,i)=>file(from+i)));
 async function run(task){
  if(busy)return;
  if(window.studioSampleSession){status.textContent='샘플 공유를 완료했어요. 외부로 전송되지 않아요.';return}
  busy=true;status.textContent='이미지를 준비하는 중…';
  try{await task()}
  catch(e){
   if(e.name==='AbortError')status.textContent='';
   // Phones accept the share sheet only right after a tap. The images are ready for the next one.
   else if(e.name==='NotAllowedError')status.textContent='이미지가 준비됐어요. 한 번 더 눌러 주세요.';
   else status.textContent='이미지를 준비하지 못했어요. 잠시 후 다시 시도해 주세요.';
  }finally{busy=false}
 }
 return {
  total,limit,
  supported:()=>!!(navigator.share&&navigator.canShare?.({files:[new File([''],'a.jpg',{type:'image/jpeg'})]})),
  // Ready before the tap, so the share sheet opens at once.
  prepare(){files(0,limit).catch(()=>{})},
  share:()=>run(async()=>{
   const end=Math.min(total,sent+limit),batch=await files(sent,end);
   if(!navigator.share||!navigator.canShare?.({files:batch})){status.textContent='이 기기에서는 사진 공유를 지원하지 않아요. 사진 저장을 눌러 주세요.';return}
   await navigator.share({files:batch});
   status.textContent=end<total?(sent+1)+'–'+end+'번째 이미지를 보냈어요. 다시 누르면 '+(end+1)+'–'+Math.min(total,end+limit)+'번째 이미지를 보내요.':'';
   sent=end<total?end:0;
  }),
  save:()=>run(async()=>{
   for(const picture of await files(0,total)){
    const link=make('a'),url=URL.createObjectURL(picture);link.href=url;link.download=picture.name;link.click();
    setTimeout(()=>URL.revokeObjectURL(url),60000);
    await new Promise(done=>setTimeout(done,150));
   }
   status.textContent='이미지 '+total+'장을 저장했어요.';
  })
 };
}
function postSlideShareControls(post){
 if(!post.slides?.length||!post.published||post.shareable===false)return [];
 const status=make('p','message post-slides-status');status.setAttribute('role','status');
 const photos=photoShare(post,status);
 const share=button('사진으로 공유','secondary',()=>void photos.share());
 const save=button('사진 저장','secondary',()=>void photos.save());
 share.dataset.sheetStay=save.dataset.sheetStay='1';
 return [share,save,status];
}
// The list must exist before the editor takes its first unsaved-changes snapshot.
if(document.getElementById('dailyAdminForm')?.elements.slides){
 const form=document.getElementById('dailyAdminForm');postSlidesField(form);
 form.querySelector('.post-cut-ai').onclick=e=>void draftSlideNotes(form,e.currentTarget);
 form.addEventListener('input',()=>paintSlideNotesReady(form));
 // The fields are cleared after the event.
 form.addEventListener('reset',()=>{form.elements.lesson.value=form.elements.lesson.dataset.shown='';setTimeout(()=>paintSlideNotesReady(form))});
 $('#dailyLessonOpen').onclick=e=>{
  const control=e.currentTarget;control.disabled=true;
  ensureStudioScripts({teacher:true},true).then(()=>{if(canManagePosts())return openLessonBuilder(form)}).catch(e=>setStudioNotice($('#dailyAdminStatus'),e.message,'error')).finally(()=>{control.disabled=false});
 };
}
// The preview uses the lesson itself, which loads with the study code.
$('#dailyQuizOpen')?.addEventListener('click',()=>{const form=$('#dailyAdminForm');ensureStudioScripts({teacher:true},true).then(()=>{if(canManagePosts())openQuizEditor(form)}).catch(e=>setStudioNotice($('#dailyAdminStatus'),e.message,'error'))});
