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
 form.elements.slide_notes.value=form.elements.slide_notes.dataset.shown=lines.join('\n').trimEnd();paintSlideNotesReady(form);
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
 status.hidden=!total;form.querySelector('.post-cut-ai').hidden=!missing.length||local||!config.slideNotesAI;
 status.dataset.noticeState='info';
 status.textContent=!total?'':lines.length>total?'컷 설명이 이미지보다 많아요. 한 줄에 한 컷씩 적어 주세요.':total+'컷 중 '+(total-missing.length)+'컷 공부 가능'+(missing.length?' · 설명 없는 컷 '+missing.join(', ')+'번':'');
}
function readSlideNotes(form){
 const lines=form.elements.slide_notes.value.trimEnd();
 return lines?lines.split('\n').map((line,i)=>{
  const [text='',meaning='',words='']=line.split('|').map(t=>t.trim());
  return {text:text.replace(/ \/ /g,'\n'),meaning:meaning.replace(/ \/ /g,'\n'),words:words.split(';').map(w=>w.trim()).filter(Boolean).map(w=>{
   const at=w.indexOf('=');
   if(at<1||!w.slice(at+1).trim())throw Error((i+1)+'번째 줄의 단어를 단어=뜻 형식으로 적어 주세요.');
   return {expression:w.slice(0,at).trim(),meaning:w.slice(at+1).trim()};
  })};
 }):[];
}
function collectSlideNotes(form,post){
 const lines=form.elements.slide_notes.value.trimEnd();
 // Untouched notes stay out of the request, so an open editor never erases what AI wrote meanwhile.
 // The server keeps each saved note with its picture, also in a new order.
 if(form.elements.id.value&&lines===(form.elements.slide_notes.dataset.shown||'')){delete post.slide_notes;return}
 post.slide_notes=readSlideNotes(form);
}
// The teacher's own 공부하기 questions. The form counts pictures by their place; the server keeps them by picture.
function showQuiz(form,post){
 const place=id=>post.slides.findIndex(s=>s.id===id);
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
const slideWordKey=word=>word.expression+'='+word.meaning;
// The words of the picture on screen, with their meanings, beside the caption. A cover without words of its
// own shows the first words of the post. The space stays the same while the reader swipes.
function postSlideWords(post,save=null){
 const panel=make('section','post-words'),every=[...new Map(post.slides.flatMap(s=>s.words||[]).map(w=>[slideWordKey(w),w])).values()];
 if(!every.length)return null;
 const rows=Math.max(...post.slides.map(s=>s.words?.length||0),Math.min(3,every.length));
 panel.style.setProperty('--word-rows',rows);
 const title=make('h4','post-words-title'),list=make('ul','post-words-list');panel.append(title,list);
 function paint(slide,done=new Set(),busy=false){
  const cover=slide===post.slides[0]&&!slide.words?.length,words=cover?every.slice(0,rows):slide.words||[];
  title.textContent=cover?'이 글의 단어 '+every.length+'개':'이 그림의 단어';
  list.replaceChildren(...words.map(word=>{
   const row=make('li','post-word'),text=make('span','post-word-text');
   const name=make('strong','',word.expression);name.lang='en';text.append(name,make('span','',word.meaning));row.append(text);
   if(save){
    const kept=done.has(slideWordKey(word)),add=button(kept?'✓':'+','secondary post-word-add',()=>save(word));
    add.setAttribute('aria-label',word.expression+(kept?' 단어장에 추가됨':' 단어장에 추가'));add.disabled=kept||busy;row.append(add);
   }
   return row;
  }));
  if(!words.length)list.append(make('li','post-word-none','이 그림에는 새 단어가 없어요.'));
 }
 return {panel,paint};
}
// The buttons that keep the words of the picture on screen, or the picture, for members. The picture itself shows the words.
function postCutTools(post){
 // The list and the opened post share what was already added.
 const quick=make('div','post-cut-quick'),owner=student?.id,done=post.added_words||=new Set(),kept=new Set(post.scrapped_slides||[]);
 const episode=[...new Map(post.slides.flatMap(s=>(s.words||[]).map(w=>[slideWordKey(w),{...w,sentence:s.text}])))];
 const allowed=()=>student?.id===owner&&canUseVocabulary();
 const words=postSlideWords(post,word=>{const item=episode.find(([key])=>key===slideWordKey(word));void run(()=>addAll([item]))});
 let shown=null,busy=false;
 async function save(key,word){
  const item={expression:word.expression,meaning:word.meaning,...(word.sentence?{source_sentence:word.sentence.replace(/\n/g,' ')}:{}),source_kind:'community'};
  const result=local?saveLocalExcerpt('vocab',item):await api('studio/action',{...item,action:'vocab_add',account:owner});
  done.add(key);return !!result?.already_saved;
 }
 async function run(task){
  if(!allowed()||busy)return;
  busy=true;for(const b of [...quick.children,...words?.panel.querySelectorAll('button')||[]])b.disabled=true;
  try{await task()}catch(e){if(allowed())studioProblem(e.message)}
  finally{busy=false;if(allowed())paint(shown)}
 }
 async function addAll(words){
  let added=0;
  for(const [key,word] of words)if(allowed()&&!done.has(key)&&!await save(key,word))added++;
  if(allowed())added?savedNotice('단어 '+added+'개를 단어장에 추가했습니다'):notebookSavedNotice('vocab',true);
 }
 function paint(slide){
  shown=slide;const actions=[];
  const rest=(slide.words||[]).map(word=>[slideWordKey(word),{...word,sentence:slide.text}]).filter(([key])=>!done.has(key));
  // The first and last pictures also keep every word of the post, unless this picture has them all.
  const left=episode.filter(([key])=>!done.has(key));
  if((slide===post.slides[0]||slide===post.slides.at(-1))&&left.length>rest.length){
   const whole=button('','secondary post-cut-all',()=>void run(()=>addAll(left)));
   whole.append(notebookGlyph('vocab'),make('span','','+ 모든단어'));whole.setAttribute('aria-label','모든단어 단어장에 추가');
   actions.push(whole);
  }
  if(rest.length){
   const every=button('단어추가','secondary',()=>void run(()=>addAll(rest)));
   actions.push(every);
  }
  const has=kept.has(slide.id),scrap=button('','secondary post-cut-scrap',()=>void run(async()=>{
   if(local){
    const rows=extraRows(),number=post.slides.indexOf(slide)+1;
    if(rows.filter(r=>r.kind==='scrap'&&r.owner===owner).length>=300)throw Error('최대 300개까지 스크랩할 수 있습니다.');
    extraPut(rows,'scrap',owner,{title:post.title+' · '+number+' / '+post.slides.length,text:[slide.text,slide.meaning].filter(Boolean).join('\n')||post.title,source_type:'slide',source_kind:'community',post_created:post.created,slide});
   }else await api('studio/action',{action:'slide_scrap_add',post_id:post.id,slide_id:slide.id});
   kept.add(slide.id);post.scrapped_slides=[...kept];scrapKeptNotice([slide],r=>r.slide?.id===slide.id);
  }));
  // The shared notebook button is icon-only at a fixed width; this one names the picture it keeps.
  scrap.append(notebookGlyph('scrap'),make('span','',has?'스크랩됨':'스크랩'));
  scrap.setAttribute('aria-label',has?'스크랩 완료':'스크랩');scrap.disabled=has;actions.push(scrap);
  // A swipe during a save must not offer a second one.
  if(busy)for(const b of actions)b.disabled=true;
  quick.replaceChildren(...actions);words?.paint(slide,done,busy);
 }
 return {quick,paint,words};
}
// As on Instagram: comment and the study buttons under the picture, everything else in a small list behind ⋯.
function postSlideActions(actions,tools){
 actions.classList.add('post-slides-actions');
 if(tools)actions.append(tools.quick);
}
function postSlideMenu(post,items){
 const list=items.filter(Boolean);
 const open=studioMoreControl(button('','secondary post-slides-more',()=>{
  const sheet=make('dialog','post-slides-sheet');sheet.setAttribute('aria-label',post.title+' · 더보기');
  // Sharing keeps the sheet open for its status; other choices close it before they act.
  for(const item of list)item.classList.add('post-sheet-item');
  sheet.append(...list);
  // Credits the licences ask for, out of the way of the story.
  const credit=(open.closest('.daily-post')||$('#dailyPostPopupBody'))?.querySelector('.post-music .music-credit');
  if(credit){const song=make('p','tiny post-sheet-note',credit.textContent.startsWith('Music:')?'':'음악 · ');song.append(...credit.cloneNode(true).childNodes);sheet.append(song)}
  const rights=studioCopyrightLine();rights.classList.add('post-sheet-note');sheet.append(rights);
  sheet.addEventListener('click',event=>{
   if(event.target===sheet)sheet.close();
   else if(event.target.closest('button')&&!event.target.closest('[data-sheet-stay]'))sheet.close();
  },true);
  const shut=()=>sheet.close();window.addEventListener('resize',shut);
  sheet.addEventListener('close',()=>{window.removeEventListener('resize',shut);sheet.remove();if(open.isConnected)open.focus({preventScroll:true})});
  document.body.append(sheet);sheet.showModal();
  // A short list beside the button, so the post stays in view. It opens upward when there is more room there.
  const at=open.getBoundingClientRect(),edge=8,below=innerHeight-at.bottom-edge,up=below<sheet.offsetHeight&&at.top>below;
  sheet.style.setProperty('max-height',Math.max(120,(up?at.top:below)-edge)+'px','important');
  sheet.style.left=Math.max(edge,at.right-sheet.offsetWidth)+'px';
  sheet.style.top=(up?at.top-sheet.offsetHeight:at.bottom)+'px';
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
function postSlideUrl(post,slide){
 if(slide.url)return slide.url;
 if(slide.data)return 'data:image/'+(/\.png$/i.test(slide.name)?'png':'jpeg')+';base64,'+slide.data;
 return '/api/post-slide/'+encodeURIComponent(post.id)+'/'+encodeURIComponent(slide.id);
}
// The list and the opened post hand the place over, so a reader goes on from the same picture.
function postSlides(post,start=0){
 const total=post.slides.length,first=Math.min(start,total-1),wrap=make('div','post-slides'),track=make('div','post-slides-track');
 wrap.setAttribute('role','group');wrap.setAttribute('aria-roledescription','carousel');wrap.setAttribute('aria-label',post.title+' · 이미지 '+total+'장');
 track.tabIndex=0;track.setAttribute('aria-label','옆으로 넘겨 보기');
 track.append(...post.slides.map((slide,i)=>{
  const img=make('img');img.src=postSlideUrl(post,slide);img.alt=post.title+' '+(i+1)+' / '+total;
  img.loading=Math.abs(i-first)<2?'eager':'lazy';img.decoding='async';img.draggable=false;return img;
 }));
 wrap.append(track);
 const tools=canUseVocabulary()&&post.published?postCutTools(post):null;
 if(tools)tools.paint(post.slides[first]);
 // Visitors and the teacher read the words without the buttons.
 const reading=tools?null:postSlideWords(post);reading?.paint(post.slides[first]);
 wrap.tools=tools;wrap.words=(tools?.words||reading)?.panel;
 if(total<2)return wrap;
 const count=make('span','post-slides-count'),bar=make('div','post-slides-bar'),following=dailyRows.find(p=>p.id===post.next_episode);
 // Only after the last picture, and only within the same series.
 const on=following?button('다음 화 ›','post-slides-next',()=>openNextEpisode(following.id)):null;
 if(on){on.setAttribute('aria-label','다음 화: '+following.title);on.title=following.title}
 bar.setAttribute('aria-hidden','true');bar.append(make('span'));
 let at=first,width=0;
 const go=i=>track.scrollTo({left:i*track.clientWidth,behavior:matchMedia('(prefers-reduced-motion: reduce)').matches?'instant':'smooth'});
 const arrow=(label,text,step)=>{const b=button(text,'post-slides-arrow',()=>go(at+step));b.setAttribute('aria-label',label);b.title=label;return b};
 const back=arrow('이전 이미지','‹',-1),next=arrow('다음 이미지','›',1);
 function paint(){
  tools?.paint(post.slides[at]);reading?.paint(post.slides[at]);
  count.textContent=(at+1)+' / '+total;back.hidden=!at;next.hidden=at===total-1;
  bar.firstChild.style.width=(at+1)/total*100+'%';
  if(on)on.hidden=!(bar.hidden=at===total-1);
  // Prepare the next image, so a quick swipe does not meet an empty frame.
  if(track.children[at+1])track.children[at+1].loading='eager';
 }
 track.addEventListener('scroll',()=>{
  // The browser scrolls on its own while the frame changes size; that is not a swipe.
  if(track.clientWidth!==width)return;
  const now=Math.max(0,Math.min(total-1,Math.round(track.scrollLeft/(track.clientWidth||1))));
  if(now!==at){at=now;paint()}
 },{passive:true});
 // A resized or rotated screen keeps the same image in view.
 new ResizeObserver(()=>{width=track.clientWidth;track.scrollTo({left:at*width,behavior:'instant'})}).observe(track);
 track.addEventListener('keydown',e=>{
  const step={ArrowLeft:-1,ArrowRight:1}[e.key];
  if(step){e.preventDefault();go(Math.max(0,Math.min(total-1,at+step)))}
 });
 // Below the picture: a corner of it may hold a logo, and its foot the subtitles.
 const foot=make('div','post-slides-foot');foot.append(bar,...(on?[on]:[]),count);
 wrap.append(back,next,foot);paint();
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
 form.addEventListener('reset',()=>setTimeout(()=>paintSlideNotesReady(form)));
}
// The preview uses the lesson itself, which loads with the study code.
$('#dailyQuizOpen')?.addEventListener('click',()=>{const form=$('#dailyAdminForm');ensureStudioScripts({teacher:true},true).then(()=>{if(canManagePosts())openQuizEditor(form)}).catch(e=>setStudioNotice($('#dailyAdminStatus'),e.message,'error'))});
