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
  const label=document.createElement('span');label.textContent=studioJournalLabels.learning;label.dataset.compactLabel=studioJournalLabels.compact;entry.replaceChildren(art,label);
  journeyTab.after(entry);
 }else reader.after(entry);
 const canParticipate=id=>id==='teacher'||id.startsWith('student:');
 const isTeacher=()=>qaIdentity()==='teacher';
 const diaryReportReasons=[['abuse','욕설·비방'],['sexual','음란·불쾌한 내용'],['privacy','개인정보 노출'],['spam','광고·도배'],['other','기타']];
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
 let epoch=0,identity='',items=[],today='',aiAvailable=false,dirty=false,cancelAutosave=()=>{},leaveEditor=null,practiceHeaderObserver=null;
 // In-memory, account-scoped caret metadata only; no draft content or new storage.
 let cursorOwner='',journalCursors=new Map(),rememberCursor=()=>{};
 const entryKey=item=>item.entry_id||item.day;
 const journalOrder=(a,b)=>b.day.localeCompare(a.day)||String(b.updated||'').localeCompare(String(a.updated||''))||entryKey(b).localeCompare(entryKey(a));
 const newEntryKey=day=>day+'~'+Array.from(crypto.getRandomValues(new Uint8Array(16)),v=>v.toString(16).padStart(2,'0')).join('');
 function newJournal(day=today){editor(day,newEntryKey(day))}
 function rememberEntry(row){items=items.filter(x=>entryKey(x)!==entryKey(row));items.push(row)}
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
 function stop(){rememberCursor();rememberCursor=()=>{};window.CSS?.highlights?.delete('journal-correction');practiceHeaderObserver?.disconnect();practiceHeaderObserver=null;dialog.onkeydown=null;dialog.classList.remove('writing-focus','practice-focus');cancelAutosave();cancelAutosave=()=>{};leaveEditor=null;if(typeof disposeInlineStudy==='function')disposeInlineStudy(dialog);window.speechSynthesis?.cancel();for(const player of dialog.querySelectorAll('.journal-apple-attachment'))player.dispatchEvent(new Event('journal-stop'));for(const audio of dialog.querySelectorAll('audio')){audio.pause();audio.removeAttribute('src');audio.load()}}
 function clear(){epoch++;stop();dialog.replaceChildren();items=[];aiAvailable=false;dirty=false}
 function activePage(){return currentStudioView==='studentJournalPage'&&!dialog.classList.contains('hidden')}
 function current(e){return e===epoch&&activePage()&&eligible()&&identity===qaIdentity()}
 async function call(data){return studioJsonRequest('student/diary',data,undefined,{noStore:true,failureMessage:'일기를 불러오지 못했습니다.'})}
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
  const e=epoch;dialog.append(node('p','불러오는 중…'));
  try{
   const guided=pane?.mode==='topic';
   const [data,initialReading]=await Promise.all([call(),guided&&pane.day?loadTopic(pane.day):null]);
   if(!current(e))return;
   // A restored history entry carries just the mode. Resolve today on the server.
   const reading=guided&&!pane.day?await loadTopic(data.today):initialReading;
   if(!current(e))return;
   items=data.items;today=data.today;aiAvailable=data.ai_enabled===true;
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
   }else if(pane==='archive')journal();
   else if(pane==='new')newJournal(today);
   else if(pane==='resume'){
    const recent=items.slice().sort((a,b)=>String(b.updated||b.day).localeCompare(String(a.updated||a.day)))[0];
    editor(recent?.day||today,recent?entryKey(recent):undefined);
   }else editor(today);
  }catch(err){if(current(e)){
   const error=node('p',err.message);error.setAttribute('role','alert');dialog.replaceChildren(error);
   dialog.append(b(returnLabel(),closePage));
  }}
 }
 window.studentJournal={open:openPage,sync,beforeLeave,close(){clear();identity='';dialog.classList.add('hidden')}};
 entry.onclick=()=>{if(eligible())view('studentJournalPage')};
 function appendPicture(parent,src,alt='첨부 사진'){
  if(!src)return;const img=node('img');img.src=src;img.alt=alt;img.loading='lazy';img.style.cssText='display:block;max-width:100%;max-height:520px;object-fit:contain;border-radius:8px;margin:10px auto';parent.append(img);
 }
 function renderIllustrated(parent,text,src,position,alt){
  parent.replaceChildren();const lines=String(text||'').split('\n');const index=position>=0?Math.min(position,lines.length):lines.length;
  const part=lines=>{const t=lines.join('\n');if(t){const p=node('p',t);p.style.whiteSpace='pre-wrap';parent.append(p)}};
  if(!src){part(lines);return}part(lines.slice(0,index));appendPicture(parent,src,alt);part(lines.slice(index));
 }
 // Share the same document renderer between the preview and the feed.
 function renderSharedEntry(parent,item){
  const text=String(item.corrected||'');
  const reading=node('div','','journal-shared-text');
  if(item.card_design)reading.dataset.journalLayout=item.card_design.layout;
  if(Array.isArray(item.journal_rich)&&item.journal_rich.some(Boolean)){
   const [before,after]=item.journal_rich;
   const fragment=(html)=>{if(html){const part=node('div','','journal-rich-fragment');part.append(richFragment(html,true));reading.append(part)}};
   fragment(before);appendPicture(reading,item.image_url,'일기 사진');fragment(after);
  }else renderIllustrated(reading,text,item.image_url,item.image_position,'일기 사진');
  // Compact excess blank lines only after the original photo position is resolved.
  const compact=value=>value.replace(/\n{3,}/g,'\n\n');
  if(!item.journal_rich)for(const part of reading.querySelectorAll('p'))part.textContent=compact(part.textContent);
  if(reading.querySelector('[data-journal-placement]')){
   const toggle=b('장식 숨기기',()=>{const hide=reading.classList.toggle('journal-reading-mode');toggle.textContent=hide?'장식 보기':'장식 숨기기';toggle.setAttribute('aria-pressed',String(hide))});
   toggle.setAttribute('aria-pressed','false');toggle.classList.add('journal-decoration-toggle');parent.append(toggle);
  }
  parent.append(reading);
  // Only older publications used a separate paginated projection.
  if(item.journal_rich||!item.card_design)return;
  const image=reading.querySelector('img');
  const cardHost=node('details','','journal-card-disclosure');
  cardHost.append(node('summary','카드 디자인 보기'));parent.append(cardHost);
  let rendered=false;
  function showCard(){
   if(rendered||!parent.contains(reading)||!cardHost.open)return;
   if(image&&!image.complete)return;
   rendered=true;
   const canvas=node('canvas'),pager=node('div','','journal-card-pager'),count=node('span');
   canvas.setAttribute('role','img');count.setAttribute('aria-live','polite');
   let page=0;
   const previous=b('이전 카드',()=>paint(page-1)),next=b('다음 카드',()=>paint(page+1));
   const projection={text:compact(text),title:item.topic_title,day:item.day,style:item.card_design,image:image?.naturalWidth?image:null};
   function paint(index){
    const pages=drawJournalCard(canvas,projection,index,0.75);
    page=index;
    count.textContent=(page+1)+' / '+pages;
    previous.disabled=page===0;next.disabled=page===pages-1;pager.hidden=pages===1;
   }
   paint(0);
   pager.append(previous,count,next);
   const card=node('div','','journal-shared-card');card.append(canvas,pager);
   cardHost.append(card);
  }
  cardHost.addEventListener('toggle',showCard);
  if(image&&!image.complete){image.addEventListener('load',showCard,{once:true});image.addEventListener('error',showCard,{once:true})}
 }
 function pictureField(input,initial,initialPosition,onChange,active){
  const root=node('div','','diary-illustrated-editor'),toolbar=node('div','','board-actions'),file=StudioPhoto.createInput(),preview=node('div'),tail=node('textarea'),message=node('p','','tiny');
  tail.rows=3;tail.maxLength=input.maxLength;tail.setAttribute('aria-label','사진 아래 글');tail.placeholder='이어서 글을 써 보세요…';tail.hidden=true;
  let value,source='',generation=0,anchor=0,disabled=false;
  const choose=b('사진 삽입',()=>{anchor=input.selectionStart??input.value.length;file.click()});
  const remove=b('사진 삭제',()=>{generation++;input.value=text();tail.value='';value='';source='';file.value='';message.textContent='';paint();onChange()});
  function text(){return source?[input.value,tail.value].filter(t=>t.length).join('\n'):input.value}
  function position(){return source?(input.value?input.value.split('\n').length:0):-1}
  function paint(){preview.replaceChildren();appendPicture(preview,source);preview.hidden=!source;tail.hidden=!source;remove.hidden=!source;choose.textContent=source?'사진 교체':'사진 삽입'}
  function reset(src,pos){generation++;value=undefined;source=src||'';tail.value='';file.value='';message.textContent='';if(source){const lines=input.value.split('\n'),i=pos>=0?Math.min(pos,lines.length):lines.length;input.value=lines.slice(0,i).join('\n');tail.value=lines.slice(i).join('\n')}paint()}
  file.onchange=async()=>{
   const [f]=StudioPhoto.takeFiles(file);if(!f)return;
   const token=++generation,current=()=>token===generation&&active()&&!disabled;
   try{
    const src=await StudioPhoto.read(f,'legacy');
    if(!current())return;
    if(!source){const whole=input.value;input.value=whole.slice(0,anchor).replace(/\n$/,'');tail.value=whole.slice(anchor).replace(/^\n/,'')}
    source=src;value=source.split(',')[1];message.textContent='';paint();onChange();tail.focus();
   }catch(err){if(current())message.textContent=err.message||'사진을 읽지 못했어요.'}
  };
  tail.oninput=()=>onChange();toolbar.append(choose,remove,file);root.append(input,preview,tail,toolbar,message);reset(initial,initialPosition);
  return {root,get value(){return value},get source(){return source},get position(){return position()},get text(){return text()},get hasImage(){return !!source},acknowledge(sent){if(value===sent)value=undefined},reset,disable(flag){disabled=flag;file.disabled=choose.disabled=remove.disabled=tail.disabled=flag;if(flag)generation++}};
 }
 function diaryRichPicture(input,row,onChange,active){
  const root=node('div','','diary-illustrated-editor diary-rich-wrap'),bar=node('div','','diary-rich-toolbar'),file=StudioPhoto.createInput({multiple:true}),preview=node('div'),message=node('p','','tiny');
  const front=node('div','','diary-rich-editor'),tail=node('div','','diary-rich-editor diary-rich-tail');
  for(const [ed,label] of [[front,'영어 일기'],[tail,'사진 아래 글']]){ed.contentEditable='true';ed.spellcheck=true;ed.lang='en';ed.setAttribute('role','textbox');ed.setAttribute('aria-multiline','true');ed.setAttribute('aria-label',label);}
  input.hidden=true;input.removeAttribute('aria-label');
  let source=row?.image_url||'',value,generation=0,disabled=false;const selection=richSelection([front,tail],()=>!disabled&&active());
  const safe=html=>sanitizedRichHtml(html,true,true);
  const original=journalOriginalParts(row);
  let legacy=!!original.tail;
  fillJournalPart(front,original.front);
  if(legacy)fillJournalPart(tail,original.tail);
  function plain(ed){
   // Absolute elements introduce artificial line breaks in Chromium innerText.
   const floating=ed.querySelector(journalDecorSelector);
   // innerText drops line breaks while the editor is behind another version.
   const concealed=root.hidden;
   if(floating)ed.classList.add('journal-measure-text');
   root.hidden=false;
   try{return ed.innerText.replace(/\r/g,'').replace(/\u00a0/g,' ')}
   finally{root.hidden=concealed;if(floating)ed.classList.remove('journal-measure-text')}
  }
  function text(){return source?[plain(front),plain(tail)].filter(t=>t.length).join('\n'):plain(front)}
  function format(){return source&&!legacy?['',safe(front.innerHTML)]:[safe(front.innerHTML),legacy?safe(tail.innerHTML):'']}
  let acknowledged=JSON.stringify(format());
  const saveSelection=selection.save;
  // The hint is not content, so it never reaches the word count or a saved entry.
  function hint(){front.toggleAttribute('data-empty',!front.textContent.trim()&&!front.querySelector(journalDecorSelector))}
  front.dataset.placeholder='Write your thoughts here...';front.setAttribute('aria-placeholder',front.dataset.placeholder);hint();
  function sync(){input.value=text();hint();onChange()}
  // Native undo cannot see decoration edits. The shared undo buttons step through
  // those first; typing starts a new native history.
  const mediaPast=[],mediaFuture=[];
  const mediaState=()=>[front,tail].map(ed=>[...ed.childNodes].map(node=>node.cloneNode(true)));
  function rememberMedia(){mediaPast.push(mediaState());if(mediaPast.length>30)mediaPast.shift();mediaFuture.length=0}
  function travelMedia(direction){
   const from=direction==='undo'?mediaPast:mediaFuture,to=direction==='undo'?mediaFuture:mediaPast;
   if(!from.length||!canEditMedia())return false;
   selectMedia(null);to.push(mediaState());
   const state=from.pop();[front,tail].forEach((ed,i)=>ed.replaceChildren(...state[i]));
   for(const item of root.querySelectorAll(journalDecorSelector)){item.removeAttribute('data-journal-selected');item.querySelector?.('.journal-sticker-resize')?.remove()}
   sync();return true;
  }
  function command(cmd,val){if(!selection.restore())return;document.execCommand(cmd,false,val);saveSelection();sync()}
  for(const ed of [front,tail]){
   for(const event of ['focus','keyup','mouseup','touchend','blur'])ed.addEventListener(event,()=>{selection.select(ed);saveSelection()});
   ed.addEventListener('input',()=>{mediaPast.length=mediaFuture.length=0;selection.select(ed);saveSelection();sync()});
   ed.addEventListener('keydown',e=>{
    if(!(e.ctrlKey||e.metaKey)||e.altKey||!/^[zy]$/i.test(e.key))return;
    if(travelMedia(e.shiftKey||/^y$/i.test(e.key)?'redo':'undo'))e.preventDefault();
   });
   ed.addEventListener('paste',e=>{e.preventDefault();document.execCommand('insertText',false,e.clipboardData.getData('text/plain'));sync()});
   ed.addEventListener('drop',e=>e.preventDefault());
  }
  const rows=richToolRows(bar);
  function tool(row,label,aria,fn){const btn=b(label,fn);btn.title=aria;btn.setAttribute('aria-label',aria);btn.onmousedown=e=>{saveSelection();e.preventDefault()};row.append(btn);return btn}
  const font=node('select');font.setAttribute('aria-label','글꼴');font.title='글꼴';for(const name of richFonts.slice(0,7))font.add(new Option(name,name));font.value='Georgia';font.onmousedown=saveSelection;font.onchange=()=>command('fontName',font.value);
  const size=node('select');size.setAttribute('aria-label','글자 크기');size.title='글자 크기';size.add(new Option('기본 18px','default'));size.options[0].disabled=true;richSizes.forEach((n,i)=>size.add(new Option(n+'px',String(i+1))));size.value='default';size.onmousedown=saveSelection;size.onchange=()=>{if(size.value!=='default')command('fontSize',size.value)};
  rows.primary.append(font,size);
  for(const [label,cmd,aria] of [['↶','undo','실행 취소'],['↷','redo','다시 실행']])tool(rows.primary,label,aria,()=>{if(!travelMedia(cmd))command(cmd)}).dataset.studyIcon=cmd;
  for(const [label,cmd,aria] of [['B','bold','굵게'],['I','italic','기울임'],['U','underline','밑줄']])tool(rows.format,label,aria,()=>command(cmd)).dataset.richMark=cmd;
  for(const [label,cmd,initial] of [['글자색','foreColor','#332b3e'],['형광펜','hiliteColor','#fff1a8']])rows.format.append(richColorTool({label,command:cmd,initial,save:saveSelection,apply:value=>command(cmd,value)}));
  let inlineUpload=false,selectedMedia=null;
  const choose=b('사진',()=>{saveSelection();inlineUpload=true;file.click()}),media=node('div','','journal-photo');
  choose.onmousedown=saveSelection;
  const decor=node('div','','journal-sticker-panel');
  const picker=journalDecorationPicker(node,saveSelection),stickers=journalStickerPicker(node,decor,saveSelection);
  rows.format.append(stickers.menu);
  const categories=node('div','','journal-sticker-categories'),stickerGrid=node('div','','journal-sticker-grid');
  function insertAtom(element){
   if(disabled||!active()||!selection.restore())return false;
   const range=getSelection()?.getRangeAt(0);if(!range)return false;
   rememberMedia();
   element.tabIndex=0;element.contentEditable='false';element.draggable=false;
   // Do not replace the student's selected words when adding a decoration.
   range.collapse(false);
   // Native insertHTML rewrites empty non-editable spans and can move the caret.
   range.insertNode(element);range.setStartAfter(element);range.collapse(true);
   const sel=getSelection();sel.removeAllRanges();sel.addRange(range);
   saveSelection();sync();return true;
  }
  function showPack(key){
   for(const button of categories.children)button.setAttribute('aria-pressed',String(button.dataset.pack===key));
   stickerGrid.replaceChildren();
   for(const [id,label] of journalStickerPacks[key]){
    const button=b('',()=>{
     if(root.querySelectorAll('[data-journal-sticker]').length>=30){message.textContent='스티커는 최대 30개까지 붙일 수 있어요.';return}
     const mark=journalSticker(id);
     if(insertAtom(mark)){stickers.close();message.textContent='';selectMedia(mark)}
    },'secondary journal-sticker-choice');
    button.setAttribute('aria-label',label);button.onmousedown=e=>e.preventDefault();
    const art=node('span');art.dataset.journalSticker=id;art.setAttribute('aria-hidden','true');button.append(art,node('span',label));stickerGrid.append(button);
   }
  }
  for(const [key,label] of journalStickerCategories){
   const button=b(label,()=>showPack(key));button.dataset.pack=key;button.onmousedown=e=>e.preventDefault();categories.append(button);
  }
  decor.append(categories,stickerGrid);showPack('static');
  // Most entries never use the drawing board, so it is built on first use.
  let sketch=null;
  const attachSketch=src=>{
   if(root.querySelectorAll('[data-journal-photo]').length>=3){message.textContent='사진과 그림은 합쳐서 최대 3장까지 넣을 수 있어요.';return false}
   const img=node('img');img.src=src;img.alt='일기 사진';img.dataset.journalPhoto='wide';img.draggable=false;
   if(!insertAtom(img))return false;
   message.textContent='';selectMedia(img);return true;
  };
  const draw=b('직접 그리기',()=>{picker.close();if(!sketch){sketch=journalSketch(node,b,attachSketch);root.append(sketch.dialog)}sketch.open()},'journal-sketch-open');
  draw.onmousedown=e=>e.preventDefault();picker.borders.before(draw);
  // A selected decoration is edited in place: drag it, pull its corner, press × or open ⋯.
  const mediaActions=node('div','','journal-media-overlay'),mediaMenu=node('div','','journal-media-menu');mediaActions.hidden=true;
  const more=journalDropdown(node,'⋯',mediaMenu,'start');more.menu.classList.add('journal-media-more');
  more.trigger.setAttribute('aria-label','장식 메뉴');more.trigger.title='장식 메뉴';
  const frames=node('div','','journal-media-group'),positions=node('div','','journal-media-group'),rotation=node('div','','journal-media-group'),layers=node('div','','journal-media-group');
  const handle=node('span','','journal-sticker-resize');
  handle.setAttribute('aria-hidden','true');handle.title='드래그해서 스티커 크기 조절';
  function canEditMedia(){return !disabled&&active()&&!root.classList.contains('journal-reading-mode')}
  function editMedia(fn){
   return ()=>{
    if(!selectedMedia||!canEditMedia())return;
    const mark=selectedMedia,ed=mark.closest('.diary-rich-editor');
    if(!ed)return;
    rememberMedia();fn(mark,ed);
    selectMedia(mark.isConnected?mark:null);sync();
   };
  }
  function menuAction(group,label,fn,keepOpen=false){
   const button=b(label,()=>{if(!keepOpen)more.close();editMedia(fn)()});
   button.onmousedown=e=>e.preventDefault();group.append(button);
   return button;
  }
  function placeAtCenter(mark,ed,g){
   placeJournalDecoration(mark,ed,...journalDecorationCenter(mark,ed),g);
  }
  for(const [label,turn] of [['왼쪽으로 회전',-15],['오른쪽으로 회전',15]]){
   menuAction(rotation,label,(mark,ed)=>{
    const g=journalDecorationGeometry(mark,ed);
    placeAtCenter(mark,ed,{...g,angle:g.angle+turn});
   },true);
  }
  menuAction(layers,'맨 앞으로',(mark,ed)=>reorderJournalDecoration(mark,ed,true));
  menuAction(layers,'맨 뒤로',(mark,ed)=>reorderJournalDecoration(mark,ed,false));
  const overlaps=(mark,ed)=>{
   const a=mark.getBoundingClientRect();
   return [...ed.querySelectorAll(journalDecorSelector)].some(other=>{
    const b=other.getBoundingClientRect();
    return other!==mark&&(mark.dataset.journalPlacement||other.dataset.journalPlacement)&&a.left<b.right&&b.left<a.right&&a.top<b.bottom&&b.top<a.bottom;
   });
  };
  const layout=node('div','','journal-media-group');
  const inline=menuAction(layout,'본문 배치',mark=>clearJournalPlacement(mark));
  const float=menuAction(layout,'자유 배치',(mark,ed)=>placeAtCenter(mark,ed,journalDecorationGeometry(mark,ed)));
  // Keep × and ⋯ on corners that the resize handle does not use.
  function refreshMediaControls(){
   const item=selectedMedia,ed=item?.closest('.diary-rich-editor');
   if(!ed||!item.offsetWidth)return;
   // Text stickers follow the letter size. Only a floating one has a resize corner.
   const sticker=!!item.dataset.journalSticker,resizable=!sticker||!!item.dataset.journalPlacement;
   if(sticker&&resizable){
    if(handle.parentNode!==item)item.append(handle);
    positionStickerHandle(item,ed,handle);
   }else handle.remove();
   const area=root.getBoundingClientRect(),box=item.getBoundingClientRect();
   const left=box.left-area.left-root.clientLeft,top=box.top-area.top-root.clientTop,right=left+box.width,bottom=top+box.height;
   const place=(el,[x,y])=>{el.style.left=x+'px';el.style.top=y+'px'};
   place(photoHandle,[right,bottom]);
   let corners;
   if(resizable){
    const used=(sticker?handle:photoHandle).getBoundingClientRect();
    const hx=used.left+used.width/2-area.left-root.clientLeft,hy=used.top+used.height/2-area.top-root.clientTop;
    corners=[[right+7,top-7],[left-7,top-7],[left-7,bottom+7],[right+7,bottom+7]]
     .filter(([x,y])=>Math.hypot(x-hx,y-hy)>34)
     .map(([x,y])=>[Math.max(14,Math.min(root.clientWidth-14,x)),y]);
   }else{
    // Beside a letter-sized sticker the two buttons need a full touch target each.
    const x=Math.max(36,Math.min(root.clientWidth-36,(left+right)/2)),y=top>=34?top-16:bottom+16;
    corners=[[x+22,y],[x-22,y]];
   }
   place(removeInline,corners[0]);place(more.menu,corners[1]);
   layers.hidden=!overlaps(item,ed);
  }
  const mediaObserver=new ResizeObserver(refreshMediaControls);
  // The listener lives only while something is selected.
  function pressOutside(event){
   if(!root.isConnected){document.removeEventListener('pointerdown',pressOutside,true);return}
   if(selectedMedia?.contains(event.target)||mediaActions.contains(event.target)||mediaMenu.contains(event.target))return;
   selectMedia(null);
  }
  function selectMedia(item){
   if(item&&!canEditMedia())return;
   if(item!==selectedMedia){
    selectedMedia?.removeAttribute('data-journal-selected');
    mediaObserver.disconnect();handle.remove();more.close();
   }
   const started=item&&!selectedMedia;
   selectedMedia=item;mediaActions.hidden=!item;
   if(!item){document.removeEventListener('pointerdown',pressOutside,true);return}
   if(started)document.addEventListener('pointerdown',pressOutside,true);
   const sticker=!!item.dataset.journalSticker,ed=item.closest('.diary-rich-editor');
   inline.hidden=!item.dataset.journalPlacement;float.hidden=!inline.hidden;
   positions.hidden=frames.hidden=photoHandle.hidden=sticker;duplicate.hidden=!sticker;
   item.setAttribute('data-journal-selected','true');
   if(!sticker){
    for(const button of frames.children)button.setAttribute('aria-pressed',String(button.dataset.frame===(item.dataset.journalFrame||'')));
    for(const button of positions.children)button.setAttribute('aria-pressed',String(!item.dataset.journalPlacement&&button.dataset.layout===item.dataset.journalPhoto));
   }
   mediaObserver.observe(item);mediaObserver.observe(ed);refreshMediaControls();
  }
  for(const [layout,label] of [['left','왼쪽'],['wide','전체 너비'],['right','오른쪽']]){
   menuAction(positions,label,mark=>{clearJournalPlacement(mark);mark.dataset.journalPhoto=layout}).dataset.layout=layout;
  }
  for(const [frame,label] of [['','프레임 없음'],['polaroid','폴라로이드'],['tape','테이프'],['rounded','둥글게']]){
   menuAction(frames,label,mark=>{if(frame)mark.dataset.journalFrame=frame;else delete mark.dataset.journalFrame}).dataset.frame=frame;
  }
  const duplicate=b('복제',()=>{
   more.close();
   const mark=selectedMedia;
   if(!mark?.dataset.journalSticker||!canEditMedia())return;
   if(root.querySelectorAll('[data-journal-sticker]').length>=30){message.textContent='스티커는 최대 30개까지 붙일 수 있어요.';return}
   const g=journalGeometry(mark.dataset.journalPlacement);
   const place=g&&[g.x>940?g.x-60:g.x+60,g.y,g.size,g.angle,...(g.legacy?[]:[g.ratio,g.layer])].join(',');
   const copy=journalSticker(mark.dataset.journalSticker,place);
   rememberMedia();
   copy.tabIndex=0;copy.draggable=false;mark.after(copy);selectMedia(copy);sync();
  });
  const removeInline=b('×',editMedia(mark=>mark.remove()),'journal-media-remove');
  removeInline.title='선택 항목 삭제';removeInline.setAttribute('aria-label','선택 항목 삭제');
  removeInline.onmousedown=e=>e.preventDefault();
  mediaMenu.append(positions,frames,layout,rotation,layers,duplicate);
  const photoHandle=node('span','','journal-sticker-resize journal-photo-resize');
  photoHandle.setAttribute('aria-hidden','true');photoHandle.title='드래그해서 사진 크기 조절';
  let photoDrag=null;
  photoHandle.onpointerdown=e=>{
   const mark=selectedMedia,ed=mark?.closest('.diary-rich-editor');
   if(!ed||!canEditMedia()||!e.isPrimary||e.button)return;
   e.preventDefault();photoHandle.setPointerCapture(e.pointerId);
   const box=mark.getBoundingClientRect(),x=box.left+box.width/2,y=box.top+box.height/2;
   const g=journalDecorationGeometry(mark,ed);
   photoDrag={id:e.pointerId,mark,ed,x,y,g,size:journalRelativeSize(Math.max(mark.offsetWidth,mark.offsetHeight),ed),start:Math.max(12,Math.hypot(e.clientX-x,e.clientY-y)),center:journalDecorationCenter(mark,ed),before:mediaState(),moved:false};
  };
  photoHandle.onpointermove=e=>{
   if(photoDrag?.id!==e.pointerId)return;
   const {mark,ed,x,y,g,size,start,center}=photoDrag;photoDrag.moved=true;
   placeJournalDecoration(mark,ed,...center,{...g,size:Math.max(50,Math.min(900,Math.round(size*Math.hypot(e.clientX-x,e.clientY-y)/start)))});
   refreshMediaControls();
  };
  photoHandle.onpointerup=photoHandle.onpointercancel=e=>{
   if(photoDrag?.id!==e.pointerId)return;
   const {mark,moved,before}=photoDrag;photoDrag=null;
   if(moved){mediaPast.push(before);mediaFuture.length=0;selectMedia(mark);sync()}
  };
  mediaActions.append(more.menu,removeInline,photoHandle);
  for(const ed of [front,tail]){
   for(const item of ed.querySelectorAll(journalDecorSelector)){item.tabIndex=0;item.contentEditable='false';item.draggable=false}
   bindJournalDecorationDrag(ed,{enabled:canEditMedia,select:selectMedia,change:sync,before:rememberMedia,move:refreshMediaControls});
   ed.addEventListener('click',e=>selectMedia(e.target.closest(journalDecorSelector)));
   ed.addEventListener('focusin',e=>{const item=e.target.closest(journalDecorSelector);if(item)selectMedia(item)});
   ed.addEventListener('input',()=>{if(selectedMedia)selectMedia(null)});
   ed.addEventListener('keydown',e=>{
    if(!selectedMedia||e.target!==selectedMedia)return;
    if(e.key==='Delete'||e.key==='Backspace'){e.preventDefault();removeInline.click()}
    else if(/^[+=-]$/.test(e.key)&&selectedMedia.dataset.journalSticker&&selectedMedia.dataset.journalPlacement&&!e.ctrlKey&&!e.metaKey){e.preventDefault();editMedia((mark,box)=>resizeJournalSticker(mark,box,mark.offsetWidth+(e.key==='-'?-12:12)))()}
    else if(e.key==='Escape'){e.stopPropagation();selectedMedia.blur();selectMedia(null)}
   });
  }
  const gallery=node('div','','journal-photo-gallery'),thumbs=node('div','','journal-photo-thumbnails'),galleryHead=node('div','','journal-photo-gallery-heading');
  galleryHead.append(node('span','첨부할 사진 선택'),b('닫기',()=>{gallery.hidden=true;thumbs.replaceChildren();paint()}));
  gallery.append(galleryHead,thumbs);gallery.hidden=true;
  function attachPhoto(src){combine();source=src;value=src.split(',')[1];message.textContent='';gallery.hidden=true;thumbs.replaceChildren();paint();sync()}

  function combine(){
   if(legacy&&plain(tail)){
    if(plain(front))front.append(node('br'));
    front.append(...tail.childNodes);
   }
   legacy=false;tail.replaceChildren();
  }
  const replaceLegacy=b('기존 사진 교체',()=>{inlineUpload=false;file.click()});
  const remove=b('사진 삭제',()=>{generation++;combine();source='';value='';gallery.hidden=true;thumbs.replaceChildren();paint();sync()});
  preview.className='journal-photo-preview';media.append(gallery,preview);
  function paint(){
   preview.replaceChildren();appendPicture(preview,source);preview.append(replaceLegacy,remove);
   media.hidden=!source&&gallery.hidden;preview.hidden=remove.hidden=!source;tail.hidden=!legacy;
   journalMediaLabel(choose,'photo','사진');
  }
  file.onchange=async()=>{
   const files=StudioPhoto.takeFiles(file);if(!files.length)return;
   const embed=inlineUpload;inlineUpload=false;
   const kind=embed?'journal':'legacy';
   const token=++generation,valid=files.filter(f=>!StudioPhoto.error(f,kind)).slice(0,8);
   if(!valid.length){message.textContent=StudioPhoto.error(files[0],kind);return}
   try{
    if(embed){
     const remaining=3-root.querySelectorAll('[data-journal-photo]').length;
     if(remaining<=0){message.textContent='본문 사진은 최대 3장까지 넣을 수 있어요.';return}
     message.textContent='사진 준비 중…';
     const prepared=[];
     // Decode one original at a time to limit memory on mobile devices.
     for(const selected of valid.slice(0,remaining)){
      try{prepared.push(await StudioPhoto.journalImage(selected))}catch{}
      if(token!==generation||!active()||disabled)return;
     }
     let inserted=0;
     for(const src of prepared){
      const img=node('img');img.src=src;img.alt='일기 사진';img.dataset.journalPhoto='wide';img.draggable=false;
      if(insertAtom(img))inserted++;
     }
     message.textContent=inserted===files.length?'':inserted?('사진 '+inserted+'장을 첨부했어요. 본문 최대 3장 · JPG, PNG, WebP · 15MB 이하'):'사진을 읽지 못했어요.';
     return;
    }
    const results=await Promise.allSettled(valid.map(f=>StudioPhoto.read(f,kind)));
    if(token!==generation||!active()||disabled)return;
    const images=results.flatMap((r,i)=>r.status==='fulfilled'?[{src:r.value,name:valid[i].name}]:[]);
    if(!images.length){message.textContent='사진을 읽지 못했어요.';return}
    if(files.length===1){attachPhoto(images[0].src);return}
    thumbs.replaceChildren();
    images.forEach(({src,name},i)=>{const button=b('',()=>attachPhoto(src),'secondary journal-photo-thumbnail');button.setAttribute('aria-label','사진 '+(i+1)+' 선택: '+name);appendPicture(button,src);thumbs.append(button)});
    gallery.hidden=false;paint();if(images.length!==files.length)message.textContent='첨부 가능한 사진만 표시합니다 (최대 8장 미리보기).';
   }catch{if(active()&&token===generation)message.textContent='사진을 읽지 못했어요.'}
  };
  const formatting=node('details','','journal-format');
  formatting.append(node('summary','Aa  글자 서식'),bar);
  const heading=node('div','','diary-writing-heading');
  heading.append(formatting);
  root.append(front,tail,mediaActions,file,input);studyEditingDisclosure(formatting);formatting.querySelector('summary').textContent='편집';paint();
  const textRoots=()=>legacy?[front,tail]:[front];
  // Returns a mark that stays valid until the next change to the entry.
  function replaceText(after){
   if(!canEditMedia())return null;
   selectMedia(null);rememberMedia();const mark=mediaPast.at(-1);
   applyJournalText(textRoots(),after);sync();return mark;
  }
  return {root,heading,formatting,media,choose,picker,message,replaceText,textMap:()=>journalTextMap(textRoots()),canRevert:mark=>!!mark&&mediaPast.at(-1)===mark,revert:mark=>!!mark&&mediaPast.at(-1)===mark&&travelMedia('undo'),get legacyImage(){return preview.querySelector('img')},setReadingMode(on){root.classList.toggle('journal-reading-mode',on);if(on)selectMedia(null)},get readingRoots(){return [front,tail]},bookmark:()=>selection.bookmark?.(),restoreBookmark:mark=>{if(!selection.restoreBookmark?.(mark))return false;return selection.restore()},get value(){return value},get position(){return source?(legacy?row.image_position:0):-1},get text(){return text()},get rich(){return format()},get formatDirty(){return JSON.stringify(format())!==acknowledged},get hasImage(){return !!source},acknowledge(sent,rich){if(value===sent)value=undefined;if(rich)acknowledged=JSON.stringify(rich)},disable(flag){disabled=flag;for(const ed of [front,tail])ed.contentEditable=String(!flag);for(const el of [...bar.querySelectorAll('button,input,select'),...gallery.querySelectorAll('button')])el.disabled=flag;choose.disabled=remove.disabled=replaceLegacy.disabled=file.disabled=flag;for(const menu of bar.querySelectorAll('details'))menu.inert=flag;picker.menu.inert=mediaActions.inert=flag;if(flag){picker.close();stickers.close();generation++}}};
 }
 function blessingTabs(active,leave){
  const tabs=node('nav','','blessing-subnav');tabs.setAttribute('aria-label','일기 메뉴');
  for(const [key,label,icon] of [['diary','일기 쓰기','edit'],['archive','내 일기장','book'],['community','공유 일기장','message']]){
   const button=b('',()=>{
    if(active===key)return;
    leave(()=>{
     if(key==='community')view('sevenBeatitudes',false,{blessingFromLearning:true});
     else if(active==='community')view('studentJournalPage',false,{journalPane:key});
     else if(key==='archive')journal();
     else editor(today);
    });
   });
   button.append(node('span',studioJournalLabels[key],'journal-tab-name'),node('span',label,'journal-tab-label'));
   button.setAttribute('aria-label',studioJournalLabels[key]+' '+label);
   button.dataset.actionIcon=icon;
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
  const header=node('div','',editing?'journal-heading month diary-editor-heading':'journal-heading journal-archive-heading');
  const actions=node('div','',editing?'journal-heading-actions diary-date-row':'journal-heading-actions');
  const heading=node('div','','community-page-heading');
  heading.append(node('h2',studioJournalLabels[pane]),node('span',editing?'일상과 생각을 영어로':'일기 모음','community-intro'));
  header.append(heading,actions);
  dialog.append(blessingTabs(pane,leave),header);
  return {header,actions};
 }
 function journal(){
  stop();const e=++epoch;dirty=false;dialog.replaceChildren();
  const {actions:headingActions}=journalHeading('archive',next=>next());
  const month=node('select');month.setAttribute('aria-label','일기 작성 연월');const all=node('option','전체 기간');all.value='';month.append(all);
  for(const m of [...new Set(items.map(x=>x.day.slice(0,7)))].sort().reverse()){const o=node('option',studioMonthLabel(m));o.value=m;month.append(o)}
  month.className='journal-month-filter';month.hidden=!items.length;
  headingActions.append(month,b('새 일기',()=>newJournal(),'primary'));
  const list=node('div','','journal-list'),pager=node('div','','board-actions'),search=node('input');
  search.type='search';search.className='journal-search';search.placeholder='일기 검색';search.title='내용, 주제, 기분, 날짜 검색';
  search.setAttribute('aria-label','일기 검색');search.autocomplete='off';search.maxLength=200;
  const tools=node('div','','journal-archive-tools'),modes=node('div','','journal-modes'),summary=node('div','','journal-summary');
  modes.setAttribute('role','group');modes.setAttribute('aria-label','일기 보기 방식');
  if(items.length){tools.append(search,modes,summary);dialog.append(tools)}
  dialog.append(list,pager);
  let page=1,mode='list';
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
   const filtered=items.filter(x=>{
    if(month.value&&!x.day.startsWith(month.value))return false;
    const content=[x.day,x.topic_title,x.custom_title,x.original,x.corrected,x.design?.mood,journalMoods[x.design?.mood],journalMoodAliases[x.design?.mood]]
     .filter(Boolean).join(' ').normalize('NFKC').toLocaleLowerCase();
    return terms.every(term=>content.includes(term));
   }).sort(journalOrder);
   if(!filtered.length){list.append(node('p',terms.length?'검색 결과가 없어요.':month.value?'선택한 월에 저장된 일기가 없어요.':'아직 저장된 일기가 없어요.','tiny'));return}
   const batch=studioListPage(filtered,page,6);
   page=batch.page;
   for(const item of batch.items){
    const row=b('',()=>{if(current(e))editor(item.day,entryKey(item))},'journal-row journal-card');
    const heading=node('span','','journal-card-heading'),meta=node('span','','journal-card-meta');
    const date=node('time',item.day,'journal-entry-date');date.dateTime=item.day;
    const topic=node('span',item.topic_title||studioJournalLabels.diary,'journal-topic journal-entry-topic');topic.title=topic.textContent;
    topic.classList.toggle('journal-topic-title',!!item.topic_title&&!item.custom_title&&!item.free_topic);
    const vis=node('span',visibilityLabel(item.visibility),'journal-visibility');
    const body=node('span','','journal-card-body'),mood=journalMoodBadge(item.design?.mood);
    body.append(mode==='gallery'?journalOriginal(node,item):node('span',item.original,'journal-preview'));
    meta.append(date);
    if(mood)meta.append(mood);
    meta.append(vis);heading.append(meta,topic);
    row.append(heading,body);list.append(row);
   }
   studioPager(pager,batch,n=>{page=n;paint()},'journal');
  }
  function reset(){page=1;paint()}
  month.onchange=reset;search.oninput=reset;paint();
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
  let row=entryId?items.find(x=>entryKey(x)===entryId):items.filter(x=>x.day===day).sort(journalOrder)[0];
  entryId=entryId||(row?entryKey(row):newEntryKey(day));
  const cursorKey=entryId,initialCursor=cursorOwner===identity?journalCursors.get(cursorKey):null;
  const {actions:nav}=journalHeading('diary',next=>leave(next));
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
  const newButton=b('새 일기',()=>leave(()=>newJournal(day)),'primary');
  focus.classList.add('journal-writing-focus');
  nav.append(dayField.wrapper,newButton);nav.after(focus);
  const guided=mode==='topic';
  const topicBox=node('details','','card diary-topic-box');topicBox.setAttribute('aria-label','오늘의 글쓰기 주제');topicBox.hidden=true;
  // The topic and the writing choice sit beside the paper on wide screens and above it on phones.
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
  function paintWriting(){
   // Free writing folds the topic to its Today's Reflection line. One tap opens it again.
   topicBox.classList.toggle('journal-topic-folded',writingMode==='free');
   for(const choice of writingModes.children){
    choice.hidden=choice.dataset.mode==='topic'&&!topicTitle;
    choice.setAttribute('aria-pressed',String(topicTitle?choice.dataset.mode===writingMode:choice.dataset.mode==='free'));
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
   topicTitle=journalTopicTitle(t?.topic);topicBox.hidden=!topicTitle;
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
  titleLine.append(titleField);guide.append(writingModes);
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
  const decorations=journalDecorations({node,b,picker:picture.picker,initial:row?.design,changed,active:()=>current(e),
   readText:()=>picture.text});
  const mediaTools=node('div','','journal-media-tools');
  mediaTools.setAttribute('role','group');mediaTools.setAttribute('aria-label','일기 첨부 및 꾸미기');
  const attachments=node('div','','journal-attachments');
  const dictionary=b('',()=>{
   // Look up the selected words, in the entry or its corrected version.
   const chosen=getSelection(),inside=chosen?.rangeCount&&dialog.contains(chosen.anchorNode);
   openStudioDictionary(inside?chosen.toString():'',{anchor:inside?chosen.getRangeAt(0).cloneRange():null,origin:notebookOrigin('journal')});
  });
  journalMediaLabel(dictionary,'dictionary','사전');dictionary.title='영한 · 한영 사전';dictionary.setAttribute('aria-haspopup','dialog');
  dictionary.onmousedown=event=>event.preventDefault();
  attachments.append(picture.choose,decorations.music.toggle,decorations.toggle,dictionary);
  mediaTools.append(decorations.mood,attachments);
  const status=node('p','','message diary-save-status');status.setAttribute('role','status');
  const wordCount=node('span','','tiny journal-word-count'),visibilityState=node('span','','tiny journal-current-visibility');
  const editorMeta=node('div','','journal-editor-meta');editorMeta.append(wordCount,status,visibilityState);
  const corrected=node('div','','learning-passage diary-corrected-card');corrected.append(node('h3','After Edit'));const correctedText=node('div');corrected.append(correctedText);
  const versions=node('div','','journal-switch'),comparison=node('div','','journal-comparison');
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
   pane.append(comparisonTitle(word),line);comparison.append(pane);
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
  let fixRows=[],fixBase=null;
  const fixState=text=>journalCorrectionStates(fixRows.map(fix=>fix.item),text,correctionText());
  const openFix=(fix,state)=>!state.accepted&&!compared?.kept.has(fix.item.key);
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
  beforePane.pane.append(editBefore);points.append(fixes);afterPane.pane.append(applyRow);comparison.append(points);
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
   fixes.replaceChildren(...general,...fixRows.map(fix=>fix.root),...advice);
   points.hidden=!fixes.childElementCount;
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
   beforePane.line.hidden=editingBefore;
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
    beforePane.line.replaceChildren(...markedText(original,removed.filter(part=>!inKept(part,({state})=>[state.start,state.end])),'del').childNodes);
    afterPane.line.replaceChildren(...markedText(target,added.filter(part=>!inKept(part,({fix})=>[fix.item.afterStart,fix.item.afterEnd])),'ins').childNodes);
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
   }
   applyCorrection.hidden=!revert&&!Number(applyRow.dataset.left);
  }
  function switchVersion(id){
   if(id!=='compare')setBeforeEditing(false);
   if(id!=='original'&&!compared&&row?.corrected)compared={original:row.original,corrected:row.corrected,feedback:row.feedback,kept:new Set()};
   version=id;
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
  for(const [id,label] of [['original','내가 쓴 글'],['compare','달라진 부분'],['corrected','다듬은 글']]){
   const button=b(label,()=>selectVersion(id,button));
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
  async function leave(next){if(busy||!current(e))return false;cancelTimer();if(draftQueue.flight)await draftQueue.flight;if(!current(e))return false;if(dirty)await autosave();if(!current(e))return false;if(dirty&&!confirm('저장되지 않은 변경사항이 있어요. 이 화면을 나갈까요?')){scheduleSave();return false}next();return true}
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
   if(scope==='private'){setStudioNotice(status,'저장되었습니다.','success');return}
   journal();
   if(fromCommunity){window.studioSevenBeatitudes.openLatest();return}
   const result=node('div','','journal-published'),notice=node('p',music?'음악과 함께 게시했어요.':visibilityLabel(scope)+'로 게시했어요.');
   notice.setAttribute('role','status');result.append(notice,b('게시판에서 보기',()=>window.studioSevenBeatitudes.openLatest()));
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
    const result=await call({action:'correct',day,entry_id:entryId,consent:true,manual_review:true,updated:row.updated});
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
  const del=b('삭제',()=>{if(!confirm('이 일기를 삭제할까요?'))return;run(async()=>{await call({action:'delete',day,entry_id:entryId});if(!current(e))return;items=items.filter(x=>entryKey(x)!==entryId);journalCursors.delete(cursorKey);rememberCursor=()=>{};dirty=false;journal()})});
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
  const fitTopic=()=>{if(!box.open)box.classList.toggle('journal-topic-complete',!box.classList.contains('journal-topic-folded')&&!extra&&question.scrollHeight<=question.clientHeight+1)};
  new ResizeObserver(fitTopic).observe(question);
  summary.addEventListener('click',event=>{if(box.classList.contains('journal-topic-complete'))event.preventDefault()});
  box.replaceChildren(summary,detail);
 }
 const topicManager=typeof studioDiaryTopics==='function'?studioDiaryTopics({
  allowed:()=>isTeacher()&&eligible()&&!window.studioStudentPreview,
  pictureField,renderJournalPrompt
 }):null;
 dialog.classList.add('diary-compact-dialog');
 const compactStyle=node('style',`
 .diary-compact-dialog .teacher-journal-version{margin:8px 0 0;overflow-wrap:anywhere}
 .diary-compact-dialog .teacher-journal-version h4{font-size:13px;margin:0 0 4px;color:#52664c}
 .diary-compact-dialog details.teacher-journal-version summary{font-size:13px;color:#79649f;cursor:pointer}
 .diary-compact-dialog .diary-illustrated-editor textarea{display:block;width:100%!important;max-width:100%!important;box-sizing:border-box;min-height:100px;border:1px solid #ddd7df;border-radius:8px;font:inherit;resize:vertical;margin:0!important}
 .diary-compact-dialog .diary-illustrated-editor textarea[hidden]{display:none!important}
 .diary-compact-dialog .diary-illustrated-editor .board-actions{display:flex;justify-content:flex-end;gap:var(--studio-control-gap);margin:4px 0}
 .diary-compact-dialog .diary-illustrated-editor .board-actions button{width:auto;min-width:0;min-height:var(--studio-ui-control);padding:var(--studio-action-padding-block) var(--studio-action-padding-inline);margin:0}
 .diary-compact-dialog .diary-study-flow:not([hidden]){grid-template-columns:minmax(0,1fr);max-width:none;gap:6px;margin:4px 0}
 .diary-compact-dialog .diary-study-flow .diary-shadowing-section{padding:6px 0 0;border-top:1px solid #dce3d7}
 .diary-compact-dialog .diary-study-flow .diary-shadowing-section::before{display:none}
 .diary-compact-dialog .diary-study-flow .diary-speech-compact h3{text-align:left;margin:0!important;font-weight:400}
 .diary-compact-dialog .diary-study-flow .diary-playback-toolbar{justify-content:flex-start;gap:4px}
 .diary-compact-dialog .diary-study-flow .diary-recording-actions{justify-content:flex-end!important}

 .diary-compact-dialog{padding:14px;max-height:90dvh}

 #studentJournalPage.diary-compact-dialog{width:100%;max-height:none;overflow:visible;box-sizing:border-box;background:transparent;border:0;box-shadow:none}
 #studentJournalPage.hidden{display:none!important}
 #studentJournalPage .journal-list{max-height:none;overflow:visible}
 .diary-compact-dialog h2,.diary-compact-dialog h3,.diary-compact-dialog p{margin:4px 0 6px}
 .diary-compact-dialog .card,.diary-compact-dialog .learning-passage,.diary-compact-dialog .learning-feedback{padding:10px;margin:6px 0}
 .diary-compact-dialog textarea{min-height:0;line-height:1.55;padding:8px}
 .diary-compact-dialog [hidden]{display:none!important}
 .diary-compact-dialog .diary-rich-wrap{min-width:0;width:100%;box-sizing:border-box}
 .diary-compact-dialog .diary-rich-editor{width:100%!important;box-sizing:border-box;min-height:108px;max-width:100%;overflow-wrap:anywhere}
 .diary-study-flow .diary-speech-compact{background:transparent!important;border:0!important;box-shadow:none!important;padding:4px!important;margin:0!important}
 .diary-study-flow .diary-speech-compact .message{font-size:12px;line-height:1.4;margin:3px 0}
 .diary-study-flow .diary-speech-compact input[type=range]{accent-color:#829479}
 .diary-compact-dialog .board-actions{gap:6px;margin:6px 0}
 .diary-compact-dialog .diary-study-actions{display:flex!important;justify-content:flex-end;align-items:center;flex-wrap:wrap;gap:4px!important;margin:3px 0!important;padding:0!important}
 .diary-compact-dialog .diary-study-actions button{flex:0 0 auto!important;width:auto!important;min-width:0!important;min-height:32px!important;height:auto!important;padding:5px 10px!important;margin:0!important;font-size:12px!important;line-height:1.3!important}
 .diary-compact-dialog button{padding:6px 11px}
 .diary-compact-dialog label{margin:5px 0}
 .diary-compact-dialog input,.diary-compact-dialog select{padding:6px 8px}
 .diary-compact-dialog img{max-height:200px!important}
 .diary-compact-dialog p:empty{display:none}
 .diary-publish-panel:not([hidden]){
  box-sizing:border-box;display:grid;grid-template-columns:minmax(0,1fr);gap:16px;
  width:min(100%,820px);margin:10px auto;padding:clamp(12px,2vw,18px);border-radius:12px;
  background:white;box-shadow:inset 0 0 0 1px #ddd7e6;text-align:left;scroll-margin-block:110px;
  word-break:keep-all;overflow-wrap:anywhere
 }
 #studentJournalPage .diary-publish-panel :is(h3,p){margin:0;line-height:1.6;text-align:left}
 .diary-publish-settings,.journal-audience-content{display:grid;min-width:0;align-content:start;gap:8px}
 .diary-publish-settings h3{font-size:18px}
 .diary-publish-settings p{font-size:15px}
 .diary-scope-options,.diary-publish-actions,.journal-card-pager,.journal-published,.journal-preview-heading{
  display:flex;align-items:center;gap:8px;flex-wrap:wrap
 }
 .diary-scope-options button{flex:1 0 max-content}
 #studentJournalPage :is(.diary-publish-panel,.journal-published) button,.journal-card-pager button{
  width:auto;min-height:44px;line-height:1.4;margin:0;padding:8px 10px;font-size:14px;white-space:nowrap
 }
 .diary-publish-actions{justify-content:flex-end}
 #studentJournalPage .diary-publish-actions button{min-width:84px}
 .diary-publish-panel .message:empty{display:none}
 .diary-publish-panel .message{color:#922c38}
 .journal-preview-heading,.journal-published{justify-content:space-between}
 .journal-published{margin:12px 0;padding:10px 14px;background:#eff5ec;border-radius:10px;color:#365b40}
 .journal-audience{border-top:1px solid #e2deea;padding-top:6px;word-break:normal}
 :is(.journal-audience,.journal-card-disclosure)>summary{cursor:pointer;color:#594578;min-height:44px;display:list-item;align-content:center;font-size:14px;line-height:1.5}
 .journal-audience-content{padding:8px 0}
 .journal-shared-text{max-width:68ch;overflow-wrap:anywhere;font-size:16px;line-height:1.75;text-align:left}
 .journal-shared-text p{margin:0}
 .journal-shared-card{display:grid;gap:8px;max-width:500px;margin-inline:auto;min-width:0;width:100%}
 .journal-shared-card canvas{display:block;width:100%;height:auto;border-radius:10px;box-shadow:0 0 0 1px #e2deea}
 .journal-card-pager{justify-content:center;font-size:14px}
 .journal-card-pager[hidden]{display:none}
 .diary-scope-options button[aria-pressed='true']{background:#e3ebdd!important;color:#52664c!important;border:1px solid #829479!important}
 .diary-publish-panel[hidden]{display:none!important}
 .journal-list{display:grid;gap:0;margin:3px 0}
 .diary-compact-dialog .journal-row{display:flex;align-items:flex-start;justify-content:space-between;gap:6px;text-align:left;width:100%;background:transparent;border:0;border-bottom:1px solid #ddd;padding:6px 2px;border-radius:0;box-shadow:none;min-width:0;color:inherit}
 .journal-copy{display:grid;gap:2px;flex:1;min-width:0}
 .journal-topic{font-size:.95rem;line-height:1.35;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}
 .journal-preview{font-size:.85rem;line-height:1.35;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;overflow-wrap:anywhere}
 .journal-visibility{font-size:.75rem;white-space:nowrap;color:#71866a;margin-top:2px}
 .diary-compact-dialog audio{max-width:100%}
 .diary-saved-recordings{margin:4px 0 0;padding:3px 0;border-top:1px solid #e1e5dd;min-width:0}
 .diary-recordings-header{display:flex;align-items:center;justify-content:space-between;gap:6px;font-size:13px;line-height:1.3}
 .diary-compact-dialog .diary-recordings-play{width:30px!important;min-width:30px!important;min-height:30px!important;height:30px!important;padding:0!important;margin:0!important;border:0!important;background:transparent!important;box-shadow:none!important;color:#71866a!important;font-size:16px!important}
 .diary-compact-dialog .diary-recordings-play:disabled{opacity:.35;cursor:default}
 .diary-recordings-list{display:grid;gap:3px;margin-top:3px}
 .diary-recording-item{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:3px;align-items:center;padding:4px 0;border-top:1px solid #e1e5dd}
 .diary-recording-item p{grid-column:1/-1;margin:0!important;overflow-wrap:anywhere}
 .diary-recording-item audio{width:100%;min-width:0;height:32px}
 .diary-compact-dialog .diary-recording-item button{width:auto!important;min-width:0!important;min-height:30px!important;margin:0!important;padding:3px 7px!important;font-size:12px!important}

 .diary-speech-compact{display:grid!important;gap:3px!important;margin:0!important;padding:0!important;min-width:0}
 dialog:has(.diary-speech-compact){padding:12px!important;max-height:90dvh}
 .diary-speech-compact p,.diary-speech-compact h3{margin:0!important}
 .diary-speech-compact .read-aloud-passage,.diary-speech-compact .learning-passage{padding:10px!important;margin:0!important;line-height:1.55}
 .diary-speech-compact .learning-actions{display:flex!important;align-items:center;justify-content:center;flex-wrap:wrap;gap:2px!important;margin:0!important;padding:0!important}
 .diary-speech-compact .learning-actions button{min-height:32px!important;height:auto!important;width:auto!important;padding:3px 7px!important;margin:0!important;font-size:12px!important;line-height:1.3!important}
 .diary-study-flow:not([hidden]){display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);align-items:start;gap:12px;width:100%;max-width:460px;margin:3px auto 2px;border-top:0;padding-top:0;box-sizing:border-box}
 .diary-study-flow[hidden]{display:none!important}
 .diary-study-flow section{min-width:0;padding:0;margin:0;overflow-wrap:anywhere}
 .diary-study-flow .diary-shadowing-section{position:relative;border-left:0;padding-left:12px}
 .diary-study-flow .diary-shadowing-section::before{content:'';position:absolute;left:0;top:2px;width:1px;height:56px;background:#bcc8b5;pointer-events:none}
 .diary-study-flow .diary-speech-compact{min-width:0;width:100%;box-sizing:border-box}
 .diary-study-flow .diary-speech-compact .learning-controls,.diary-study-flow .diary-speech-compact .read-aloud-settings{flex-wrap:wrap;gap:3px!important}
 .diary-study-flow .diary-speech-compact select{max-width:100%;min-width:0}
 .diary-study-flow .diary-speech-compact .learning-actions{justify-content:flex-start}
 .diary-study-flow .diary-speech-compact .learning-feedback{min-width:0;overflow-wrap:anywhere}
 @media(max-width:420px){.diary-study-flow:not([hidden]){gap:5px}.diary-study-flow .diary-shadowing-section{padding-left:5px}.diary-study-flow .diary-speech-compact .learning-controls label,.diary-study-flow .diary-speech-compact .read-aloud-settings label{gap:3px!important}}
 .diary-speech-compact .learning-actions .speech-control-icon{min-width:40px!important;min-height:40px!important;background:transparent!important;border:0!important;box-shadow:none!important;padding:3px!important}
 .diary-speech-compact .speech-control-icon svg{width:24px!important;height:24px!important}
 .diary-speech-compact .speech-control-label{display:none!important}
 .diary-speech-compact .learning-selected-passage{margin:0!important;padding:6px!important}
 .diary-speech-compact .learning-controls,.diary-speech-compact .read-aloud-settings{display:flex!important;justify-content:center;align-items:center;flex-wrap:nowrap;gap:10px!important;margin:0!important;padding:0!important}
 .diary-speech-compact .learning-controls label,.diary-speech-compact .read-aloud-settings label{display:flex!important;align-items:center;gap:5px!important;margin:0!important;font-size:12px!important;white-space:nowrap;min-width:0;width:auto!important}
 .diary-speech-compact .learning-controls select,.diary-speech-compact .read-aloud-settings select{width:auto!important;min-width:0!important;padding:4px 6px!important;font-size:12px!important;min-height:28px!important}
 .diary-speech-compact .check{margin:0!important;font-size:12px!important;line-height:1.35}
 .diary-speech-compact .tiny{font-size:11px!important;line-height:1.35}
 .diary-speech-compact .learning-feedback{margin:0!important;padding:8px!important;gap:4px!important}
 .diary-speech-compact audio{width:100%;height:36px;margin:0!important}
 .diary-speech-compact [hidden],.diary-speech-compact .hidden,.diary-speech-compact .message:empty,.diary-speech-compact .learning-feedback:empty{display:none!important}
 .diary-study-flow .diary-speech-compact{gap:2px!important;align-content:start}
 .diary-study-flow .diary-speech-compact h3{font-size:15px;line-height:1.3;text-align:center}
 .diary-study-flow .diary-speech-compact .learning-actions{justify-content:center!important;gap:6px!important}
 .diary-study-flow .diary-speech-compact .learning-actions .speech-control-icon,.diary-study-flow .diary-record-icon{flex:0 0 40px!important;width:40px!important;height:40px!important;min-width:40px!important;min-height:40px!important;max-width:40px!important;padding:0!important;display:inline-flex!important;align-items:center;justify-content:center;background:transparent!important;border:0!important;box-shadow:none!important}
 .diary-study-flow .diary-record-icon{font-size:0!important;line-height:0!important;color:#71866a!important}
 .diary-study-flow .diary-record-icon::before{content:'';display:block;width:24px;height:24px;background:currentColor;mask:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24' fill='none' stroke='black' stroke-width='2' stroke-linecap='round'%3E%3Crect x='9' y='2' width='6' height='12' rx='3'/%3E%3Cpath d='M5 10v2a7 7 0 0 0 14 0v-2M12 19v3M9 22h6'/%3E%3C/svg%3E") center/contain no-repeat}
 .diary-study-flow .diary-record-icon[data-recording='true']{color:#b85c58!important}
 .diary-study-flow .diary-record-icon[data-recording='true']::before{mask:none;width:16px;height:16px;border-radius:2px}
 .diary-study-flow .diary-speech-compact .learning-controls,.diary-study-flow .diary-speech-compact .read-aloud-settings{gap:4px!important;flex-wrap:wrap;justify-content:center}
 .diary-study-flow:not([hidden]){max-width:740px;gap:12px}
 .diary-study-flow .diary-playback-toolbar{display:flex;align-items:center;justify-content:center;gap:3px;flex-wrap:wrap;min-width:0}
 .diary-study-flow .diary-playback-toolbar .learning-actions{flex:0 0 auto;flex-wrap:nowrap!important;width:auto!important}
 .diary-study-flow .diary-playback-toolbar .learning-controls,.diary-study-flow .diary-playback-toolbar .read-aloud-settings{flex:0 1 auto;flex-wrap:nowrap!important;width:auto!important;gap:3px!important}
 @media(max-width:600px){.diary-study-flow:not([hidden]){gap:6px}.diary-study-flow .diary-shadowing-section{padding-left:6px}.diary-study-flow .diary-playback-toolbar{gap:0;row-gap:1px}}
 .diary-study-flow .diary-speech-compact .diary-recording-actions{gap:4px!important}
 .diary-study-flow .diary-speech-compact .diary-recording-actions button{min-height:30px!important;padding:3px 7px!important}
 .diary-study-flow .diary-speech-compact .learning-feedback{padding:5px!important;gap:3px!important}
 @media(max-width:420px){.diary-study-flow:not([hidden]){gap:4px}.diary-study-flow .diary-shadowing-section{padding-left:4px}.diary-study-flow .diary-speech-compact .learning-actions .speech-control-icon,.diary-study-flow .diary-record-icon{flex-basis:36px!important;width:36px!important;min-width:36px!important;max-width:36px!important}}
 .diary-study-flow .study-single-row :is(.speech-control-icon,.diary-record-icon){flex:0 0 44px!important;width:44px!important;height:44px!important;min-width:44px!important;min-height:44px!important;max-width:44px!important}



 /* Compact student-only editor and single-column practice. */
 .diary-compact-dialog[id='studentJournalPage']{padding:8px 10px!important;max-height:94dvh;gap:3px!important}
 .diary-compact-dialog[id='studentJournalPage'] h2,.diary-compact-dialog[id='studentJournalPage'] h3,.diary-compact-dialog[id='studentJournalPage'] p{margin:2px 0!important}
 .diary-compact-dialog[id='studentJournalPage'] .card,.diary-compact-dialog[id='studentJournalPage'] .learning-passage,.diary-compact-dialog[id='studentJournalPage'] .learning-feedback{padding:5px 7px!important;margin:2px 0!important}
 .diary-compact-dialog[id='studentJournalPage'] .board-actions{margin:2px 0!important;gap:4px!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-study-flow:not([hidden]){gap:3px!important;margin:3px 0!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-shadowing-section{padding:3px 0 0!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-speech-compact{padding:4px 6px!important;gap:2px!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-speech-compact .learning-selected-passage,.diary-compact-dialog[id='studentJournalPage'] .diary-speech-compact .read-aloud-passage{padding:4px 6px!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-speech-compact .learning-actions{justify-content:flex-start!important}
 .diary-compact-dialog[id='studentJournalPage'] .diary-speech-compact .learning-actions.diary-recording-actions{justify-content:flex-end!important}
 .diary-compact-dialog .diary-rich-wrap{display:grid;gap:3px;min-width:0}
 .diary-compact-dialog .diary-rich-editor{width:100%;box-sizing:border-box;min-height:76px;padding:6px 8px;white-space:pre-wrap;overflow-wrap:anywhere;border:1px solid #ddd7df;border-radius:7px;line-height:1.6;font-size:16px;font-family:Arial,'Noto Sans KR','Malgun Gothic',sans-serif;outline-offset:1px}
 .diary-compact-dialog .diary-rich-tail{min-height:42px}
 .diary-compact-dialog .diary-rich-wrap [hidden]{display:none!important}
 .journal-photo{position:relative}
 .journal-photo button{position:absolute;right:8px;top:8px}
 .journal-media-tools{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
 .journal-attachments{display:flex;flex-wrap:wrap;align-items:center;gap:var(--studio-control-gap,8px);min-width:0}
 .journal-media-tools .journal-picker{padding:0;margin:0;border:0}
 .journal-picker summary{list-style:none}
 .journal-attachments .journal-picker summary::after{content:none}
 .journal-picker summary::-webkit-details-marker{display:none}
 .journal-media-tools .journal-media-action{display:inline-flex;align-items:center;justify-content:center;min-height:44px;min-width:44px;margin:0;padding:2px 5px;font-size:15px;line-height:1.35;gap:4px;box-sizing:border-box;white-space:nowrap}
 .journal-media-tools svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linejoin:round}
 .journal-media-tools .tiny{flex-basis:100%;font-weight:400}
 .journal-media-tools .journal-media-action[aria-expanded=true]{background:#ede9f6;color:#493568;border-color:#9481b5}
 .diary-compact-dialog .diary-rich-editor p,.diary-compact-dialog .diary-rich-editor div{margin:0!important}

 .diary-compact-dialog .diary-recordings-header{justify-content:flex-start;gap:4px;font-size:12px}
 .diary-compact-dialog .diary-saved-recordings{margin:2px 0 0;padding:2px 0 0}
 .diary-compact-dialog .diary-recordings-list[hidden]{display:none!important}
 .diary-compact-dialog .diary-seek{display:flex;align-items:center;gap:6px;min-width:0;margin:0!important;padding:0!important;flex:1 1 135px}
 .diary-compact-dialog .diary-seek input[type=range]{width:100%!important;min-width:50px;max-width:none!important;margin:0!important;accent-color:#79649f;flex:1}
 .diary-compact-dialog .diary-seek span{font-size:11px;white-space:nowrap;font-variant-numeric:tabular-nums}

 /* Journal page only: stronger contrast and comfortable writing, without enlarging archive or teacher dialogs. */
 #studentJournalPage.diary-compact-dialog .diary-topic-box{background:var(--studio-sage-surface,#f3f6f0);border:0;box-shadow:none;border-radius:12px;padding:10px 14px!important;margin:8px 0!important;color:#2f3b2c;min-width:0}
 #studentJournalPage .diary-topic-box>summary{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:2px 8px;align-items:center;min-height:44px;cursor:pointer;list-style:none}
 #studentJournalPage .diary-topic-box>summary>span{grid-column:1}
 #studentJournalPage .diary-topic-box>summary::after{grid-area:1/2/span 2/3}
 #studentJournalPage .diary-topic-box summary::-webkit-details-marker{display:none}
 /* Daily topics: Studio mark and purple. The writer's own titles: green. */
 #studentJournalPage .journal-entry-topic{color:#3b6233!important}
 #studentJournalPage .journal-entry-topic.journal-topic-title{color:#62438a!important}
 .journal-topic-title::before{
  content:'';display:inline-block;width:1.1em;height:1.1em;margin-inline-end:.35em;vertical-align:-.2em;border-radius:.3em;
  background:url('/blissful-bookmark-icon.png') center/cover no-repeat
 }
 .journal-topic-heading{display:flex;align-items:center;gap:8px;color:#51386f;font:400 15px/1.5 var(--studio-display-font,Georgia,serif)}
 .journal-topic-heading img{display:block;width:26px;height:26px;margin:0;flex:none;border-radius:7px}
 #studentJournalPage .diary-topic-box .journal-prompt{font-family:Georgia,'Gowun Dodum',serif!important;font-weight:400!important;font-size:1rem;line-height:1.6;font-synthesis:none;min-width:0;overflow-wrap:anywhere;white-space:pre-line}
 #studentJournalPage .diary-topic-box:not([open]) .journal-prompt{display:-webkit-box;-webkit-box-orient:vertical;-webkit-line-clamp:3;overflow:hidden}
 .diary-topic-box.journal-topic-complete>summary::after{display:none}
 #studentJournalPage .journal-topic-complete summary{cursor:default}
 .journal-topic-detail{display:flow-root;padding-top:8px}
 #studentJournalPage .journal-topic-detail p{margin:0 0 6px;font-size:15px;line-height:1.6;color:#374151;white-space:pre-wrap}
 #studentJournalPage .journal-topic-detail .journal-topic-example{font-family:Georgia,'Gowun Dodum',serif}
 #studentJournalPage .journal-topic-detail img{float:right;width:min(42%,240px);height:auto;border-radius:16px!important;margin:0 0 8px 14px!important}
 #studentJournalPage.writing-focus .diary-topic-box,#studentJournalPage .diary-topic-box[hidden]{display:none!important}
 #studentJournalPage.diary-compact-dialog .diary-topic-box:not([hidden]) ~ .diary-title-field input{margin-top:0!important}
 #studentJournalPage.diary-compact-dialog .diary-title-field{display:grid;grid-template-columns:minmax(0,1fr);gap:4px;margin:8px 0!important;font-size:15px;color:#111827}
 #studentJournalPage.diary-compact-dialog .diary-title-field textarea{width:100%!important;min-height:42px;padding:8px 11px!important;border:1px solid #9ca3af;border-radius:8px;color:#111827;background:#fff;font-size:16px;line-height:1.5}
 #studentJournalPage .diary-rich-wrap{gap:5px}
 #studentJournalPage .diary-writing-heading{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:4px;min-width:0}
 #studentJournalPage .diary-writing-heading h3{font-size:15px;margin:0!important}
 #studentJournalPage .diary-writing-heading .journal-format{min-width:0;max-width:100%;margin:0;flex:0 1 auto}
 #studentJournalPage .diary-writing-heading .journal-format[open]{flex:1 0 100%}
 #studentJournalPage .diary-writing-heading .journal-format>summary{display:flex!important;margin-inline-start:auto;align-items:center;justify-content:center}
 #studentJournalPage .diary-rich-editor{min-height:clamp(150px,26dvh,240px);padding:16px 20px;border:1px solid #a5a7b2;border-radius:10px;background:#fff;color:#1f2937;font-size:18px;line-height:1.8;letter-spacing:0}
 #studentJournalPage .diary-rich-tail{min-height:72px}
 /* The title, tools and entry read as one page, like a blog post. */
 #studentJournalPage.diary-compact-dialog .diary-rich-editor{border:0;border-radius:10px}
 #studentJournalPage.diary-compact-dialog .diary-rich-editor:focus{outline-width:1px}
 #studentJournalPage .diary-rich-editor[data-empty]::before{content:attr(data-placeholder);float:left;height:0;color:#6b7280;pointer-events:none}
 #studentJournalPage .journal-reading-mode .diary-rich-editor[data-empty]::before{content:none}
 #studentJournalPage :is(.diary-rich-editor,.diary-title-field textarea,.diary-date-row input[type=date]):focus{outline:2px solid #79649f;outline-offset:1px;border-color:#79649f}
 #studentJournalPage.diary-compact-dialog .diary-study-actions{gap:8px!important;margin:6px 0!important}
 #studentJournalPage.diary-compact-dialog .diary-study-actions :is(button,select){min-height:44px!important;padding:6px 10px!important;font-size:16px!important;margin:0!important}
 #studentJournalPage.diary-compact-dialog .diary-study-actions .journal-editor-meta{min-width:0;flex:1 1 auto;justify-content:flex-start;gap:6px 10px;margin:0}
 #studentJournalPage.diary-compact-dialog .journal-editor-meta .diary-save-status{margin:0;min-height:0;text-align:left;overflow-wrap:anywhere}
 #studentJournalPage.diary-compact-dialog .journal-editor-meta .diary-save-status:empty{display:none!important}
 #studentJournalPage.diary-compact-dialog .journal-editor-meta .journal-correction-actions{display:flex;align-items:center;gap:8px;flex:1 0 100%;margin:0}
 #studentJournalPage.diary-compact-dialog .journal-correction-actions:not(:has(button:not([hidden]))){display:none}
 #studentJournalPage.diary-compact-dialog .journal-editor-meta button[data-study-icon=refresh]{min-width:44px!important;padding:0!important}
 #studentJournalPage.diary-compact-dialog .journal-save-controls{display:flex;align-items:center;gap:var(--studio-control-gap,8px);flex-wrap:wrap;max-width:100%;justify-content:flex-end}
 #studentJournalPage.diary-compact-dialog .journal-save-controls .journal-delete-action{margin-right:0!important}
 main.wrap #studentJournalPage.diary-compact-dialog .diary-title-field textarea{padding-inline-start:0!important}
 main.wrap #studentJournalPage.diary-compact-dialog .diary-editor-heading>.journal-writing-focus{margin-left:auto!important}
 #studentJournalPage.diary-compact-dialog .journal-mood-options button{font-weight:400!important}
 @media(max-width:390px){
  /* Leave room for wider fallback fonts and a non-overlay scrollbar. */
  main.wrap #studentJournalPage.diary-compact-dialog .diary-editor-heading{--journal-gap:4px}
  main.wrap #studentJournalPage.diary-compact-dialog .diary-editor-heading>.diary-date-row>button.primary:not([hidden]),
  main.wrap #studentJournalPage.diary-compact-dialog .diary-study-actions .journal-save-controls :is(button,select):not([hidden]){
   padding-inline:5px!important;min-width:44px!important
  }
  main.wrap #studentJournalPage.diary-compact-dialog .journal-save-controls :is(button,select):not([hidden]){font-size:var(--studio-ui-control-font,16px)!important}
  main.wrap #studentJournalPage.diary-compact-dialog .journal-editor-meta{column-gap:6px}
  main.wrap #studentJournalPage.diary-compact-dialog .journal-correction-actions .diary-ai-correction{padding-inline:6px!important}
 }
 @container journal-heading (17rem <= width < 23rem){
  main.wrap #studentJournalPage.diary-compact-dialog .diary-editor-heading>.diary-date-row{flex-wrap:nowrap}
  main.wrap #studentJournalPage.diary-compact-dialog .diary-date-row>.journal-date-picker{flex:1 1 0}
  main.wrap #studentJournalPage.diary-compact-dialog .diary-date-row>button.primary{flex:none}
 }
 #studentJournalPage .diary-study-flow:not([hidden]){display:grid;grid-template-columns:minmax(0,1fr)!important;gap:10px!important;width:100%;max-width:none;margin:5px 0!important}
 #studentJournalPage .diary-study-flow > :is(.diary-reading-section,.diary-shadowing-section){box-sizing:border-box;width:100%;min-width:0;margin:0!important;border:1px solid var(--studio-surface-border,#d1d5db);border-radius:10px;background:var(--studio-surface,#fff)}
 #studentJournalPage .diary-study-flow > .diary-shadowing-section::before{display:none!important}
 #studentJournalPage .diary-study-flow > section .diary-speech-compact{padding:0!important;gap:5px!important}
 #studentJournalPage .diary-study-flow > section .diary-speech-compact > h3{text-align:left;font-size:16px;line-height:1.4;margin:0 0 2px!important}
 #studentJournalPage .diary-study-flow > .diary-reading-section .diary-speech-compact > h3{color:var(--studio-ui-accent,#655087)}
 #studentJournalPage .diary-study-flow > .diary-shadowing-section .diary-speech-compact > h3{color:var(--studio-sage-ink,#40583b)}
 #studentJournalPage .diary-shadowing-section :is(.learning-selected-passage,.learning-feedback,.diary-saved-recordings){background:var(--studio-surface,#fff);border-color:var(--studio-surface-border,#d1d5db)}
 #studentJournalPage .diary-shadowing-section .diary-saved-recordings{border-top:1px solid var(--studio-surface-border,#d1d5db);padding-top:5px}
 #studentJournalPage .diary-reading-section .diary-speech-compact :is(.read-aloud-passage,.learning-selected-passage){background:transparent;color:#1f2937;font-size:18px;line-height:1.8}
 #studentJournalPage.diary-compact-dialog .diary-corrected-card{background:#fff;border:1px solid #d1d5db;border-radius:9px;padding:10px 12px!important;font-size:18px;line-height:1.8;color:#1f2937}
 #studentJournalPage.diary-compact-dialog .learning-feedback{background:var(--studio-notice-bg,#f3f4f6);border-color:#d1d5db;font-size:15px;line-height:1.65;color:#1f2937}
 @media(max-width:480px){
  #studentJournalPage .diary-rich-editor{min-height:150px;padding:12px;font-size:18px}
  #studentJournalPage .diary-rich-tail{min-height:72px}
  #studentJournalPage .diary-study-flow:not([hidden]){gap:8px!important}
  #studentJournalPage .diary-playback-toolbar :is(.learning-controls,.read-aloud-settings){flex-wrap:wrap!important}
 }
 #studentJournalPage .diary-title-field textarea{
  field-sizing:content;overflow-wrap:anywhere;white-space:pre-wrap;resize:none;box-sizing:border-box;word-break:normal
 }
 /* Real document appearance, shared by the writer, audience preview and feed. */
 [data-journal-layout]{--journal-paper:#fff;--journal-edge:#d7d6dc;--journal-art:none;--journal-art-bottom:none}
 [data-journal-layout="signature"]{--journal-paper:#f2edf9;--journal-edge:#c3b3db}
 [data-journal-layout="paper"]{--journal-paper:#fdf9ed;--journal-edge:#d4c6aa}
 [data-journal-layout="botanical"]{--journal-paper:#f9fbf4;--journal-edge:#a5b29a}
 [data-journal-layout="letter"]{--journal-paper:#faf3e6;--journal-edge:#c2a17c}
 [data-journal-layout="handwritten"]{--journal-paper:#fffae9;--journal-edge:#ddc8a7}
 [data-journal-layout="editorial"]{--journal-paper:#faf8f2;--journal-edge:#94918b}
 [data-journal-layout="scrapbook"]{--journal-paper:#fbf3e5;--journal-edge:#cab596}
 [data-journal-layout="cafe"]{--journal-paper:#fcf4e8;--journal-edge:#c19a78}
 [data-journal-layout="lavender"]{--journal-paper:#faf7ff;--journal-edge:#c6b6d9}
 [data-journal-layout="daydream"]{--journal-paper:#f7fcff;--journal-edge:#b5d4e3}
 [data-journal-layout="auto"]{--journal-paper:#f6f4fa;--journal-edge:#c6c1d7}
 [data-journal-layout="minimal"]{--journal-edge:#94979e}
 [data-journal-layout="lined"]{--journal-paper:#fffefa;--journal-edge:#dcdde6}
 [data-journal-layout="grid"],[data-journal-layout="dotted"]{--journal-paper:#fff;--journal-edge:#d5dbe5}
 [data-journal-layout="kraft"]{--journal-paper:#e9d8bc;--journal-edge:#cdb48c}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout]:not([data-journal-layout="plain"]){
  --journal-corner:clamp(22px,5vw,36px);
  background-color:#fff;background-image:var(--journal-art),var(--journal-art-bottom);
  background-position:left top,right bottom;background-repeat:no-repeat;background-size:var(--journal-corner) auto;
  border:1px solid var(--journal-edge);border-radius:12px;box-shadow:none;box-sizing:border-box;min-width:0;
 }
 #studentJournalPage .diary-rich-wrap[data-journal-layout]:not([data-journal-layout="plain"]){padding:clamp(6px,2vw,18px)}
 #studentJournalPage .diary-rich-wrap[data-journal-layout]:not([data-journal-layout="plain"]) .diary-rich-editor{background:transparent;border-color:transparent}
 /* Notebook papers. Ruled lines follow the text's own line height. */
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample):is([data-journal-layout="grid"],[data-journal-layout="dotted"],[data-journal-layout="kraft"],[data-journal-layout="lined"]):not([data-journal-layout="plain"]){
  background-color:var(--journal-paper);background-image:none;background-position:0 0;background-repeat:repeat
 }
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout="grid"]:not([data-journal-layout="plain"]){
  background-image:linear-gradient(#dfe7f1 1px,transparent 1px),linear-gradient(90deg,#dfe7f1 1px,transparent 1px);background-size:20px 20px
 }
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout="dotted"]:not([data-journal-layout="plain"]){
  background-image:radial-gradient(circle,#c3cad8 1.2px,transparent 1.4px);background-size:18px 18px
 }
 [data-journal-layout="lined"] :is(.diary-rich-editor,.journal-rich-fragment),:is(.journal-shared-text,.journal-original,.diary-corrected-card)[data-journal-layout="lined"]>p{
  background-image:linear-gradient(transparent calc(100% - 1px),#dcdfeb 0)!important;background-size:100% 1lh!important;background-origin:content-box!important;background-repeat:repeat!important
 }
 #studentJournalPage .journal-border-sample[data-journal-layout="lined"]{background-image:repeating-linear-gradient(transparent 0 6px,#c5cadb 6px 7px)}
 #studentJournalPage .journal-border-sample:is([data-journal-layout="grid"],[data-journal-layout="dotted"]){background-size:7px 7px}
 #studentJournalPage .journal-border-sample[data-journal-layout="grid"]{background-image:linear-gradient(#c8d3e2 1px,transparent 1px),linear-gradient(90deg,#c8d3e2 1px,transparent 1px)}
 #studentJournalPage .journal-border-sample[data-journal-layout="dotted"]{background-image:radial-gradient(circle,#98a3b8 1px,transparent 1.2px)}
 #studentJournalPage .journal-border-sample[data-journal-layout="kraft"]{background-image:none}
 #studentJournalPage .journal-picker .journal-sketch-open{justify-content:center;border-bottom:1px solid var(--studio-nav-line)}
 .journal-sketch{width:min(620px,96vw);max-height:96dvh;box-sizing:border-box;padding:14px;border:0;border-radius:14px}
 .journal-sketch h3{margin:0 0 8px;font-weight:400}
 .journal-sketch canvas{display:block;width:100%;height:auto;max-height:56dvh;aspect-ratio:4/3;object-fit:fill;box-sizing:border-box;border:1px solid #d5dbe5;border-radius:10px;background:#fff;touch-action:none;cursor:crosshair}
 .journal-sketch-tools,.journal-sketch-actions{display:flex;flex-wrap:wrap;gap:6px 14px;margin-top:8px}
 .journal-sketch-actions{justify-content:flex-end;gap:6px}
 .journal-sketch-group{display:flex;gap:4px}
 .journal-sketch :is(.journal-sketch-tools,.journal-sketch-actions) button{width:auto;min-width:44px;min-height:44px;margin:0;padding:6px 10px}
 .journal-sketch .journal-sketch-tools button[aria-pressed=true]{background:#e9e2f4;color:#403451;border-color:#9c87b8}
 .journal-sketch .journal-sketch-colors button{display:grid;place-items:center;padding:0;border:0;background:none;box-shadow:none}
 .journal-sketch-colors button::before{content:'';width:26px;height:26px;border-radius:50%;background:var(--swatch)}
 .journal-sketch-colors button[aria-pressed=true]::before{outline:2px solid #624886;outline-offset:2px}
 .journal-shared-text[data-journal-layout]:not([data-journal-layout="plain"]),.journal-original[data-journal-layout]:not([data-journal-layout="plain"]){padding:var(--journal-corner);display:flow-root}
 .journal-rich-fragment{display:flow-root;white-space:pre-wrap;overflow-wrap:anywhere}
 .journal-picker>.studio-dropdown-panel{width:min(20rem,calc(100vw - 28px));padding:var(--studio-menu-inset,1px);margin:0;text-align:left}
 .journal-border-list{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0}
 .journal-sticker-categories{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:0;border-bottom:1px solid var(--studio-nav-line)}
 #studentJournalPage .journal-picker [hidden]{display:none!important}
 #studentJournalPage .journal-mood>summary.journal-media-action{cursor:pointer;border:1px solid #d2ceda;border-radius:7px;background:#fff;padding-inline:7px;gap:6px}
 #studentJournalPage .journal-mood>summary.journal-has-mood{
  background:#f1ecf8;color:#5e477c;border-color:#c9bbdb;box-shadow:none
 }
 .journal-mood-icon{display:block;flex:none;width:22px;height:22px}
 #studentJournalPage .journal-media-tools .journal-mood-icon{width:22px;height:22px}
 .journal-mood-badge{
  display:inline-flex;align-items:center;gap:6px;width:fit-content;max-width:100%;min-width:0;justify-self:start;
  padding:0;border:0;box-shadow:none;background:none;color:#362f41;font:400 15px/1.35 var(--studio-ui-font,sans-serif);
  box-sizing:border-box;vertical-align:middle;overflow-wrap:anywhere
 }
 .journal-preview-heading .journal-mood-badge{margin-inline-start:3px;vertical-align:middle}
 .journal-preview-heading>strong{max-width:100%;overflow-wrap:anywhere}
 #studentJournalPage .journal-mood-panel.studio-dropdown-panel{width:min(46rem,calc(100% - 16px))}
 .journal-mood-options{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:0}
 #studentJournalPage .journal-mood-options button{gap:6px}
 @media(max-width:750px){.journal-mood-options{grid-template-columns:repeat(3,minmax(0,1fr))}}
 @media(max-width:385px){.journal-mood-options{grid-template-columns:repeat(2,minmax(0,1fr))}}
 #studentJournalPage .journal-picker button{
  display:flex;align-items:center;justify-content:flex-start;gap:var(--studio-menu-icon-gap,4px);min-height:44px;height:auto;width:100%;min-width:0;
  margin:0;padding:2px var(--studio-menu-item-x,5px);font-size:15px;font-weight:400;line-height:1.3;text-align:start;white-space:normal;overflow-wrap:anywhere;
  border-radius:5px;box-shadow:none
 }
 #studentJournalPage .journal-picker button{
  color:#2c2936;background:transparent;border:0
 }
 #studentJournalPage .journal-picker button:focus-visible{outline-offset:-2px}
 #studentJournalPage .journal-picker button:is(:hover,:focus-visible){background:#f5f3f8}
 #studentJournalPage .journal-picker button[aria-pressed=true]{background:#eee9f6;color:#493766;box-shadow:inset 3px 0 #795e97}
 #studentJournalPage .journal-mood-options button[aria-pressed=true]{
  background:#f1ecf8;color:#5e477c;box-shadow:none;outline:1px solid #c9bbdb;outline-offset:-1px
 }
 #studentJournalPage .journal-mood-options button[aria-pressed=true]:focus-visible{outline:2px solid #624886;outline-offset:-2px}
 #studentJournalPage .journal-border-sample[data-journal-layout]{
  flex:none;width:26px;height:26px;border-radius:var(--journal-radius,4px);background-color:var(--journal-paper);
  background-size:85% auto;background-image:var(--journal-art)
 }
 .journal-border-sample[data-journal-layout=plain]{box-sizing:border-box;border:1px solid #dad8de;background:linear-gradient(135deg,transparent 47%,#aba5b4 48% 52%,transparent 53%)}
 .diary-rich-wrap{position:relative}
 .journal-media-overlay{position:absolute;inset:0;z-index:40;pointer-events:none}
 .journal-media-overlay[hidden]{display:none!important}
 .journal-media-overlay>*{position:absolute;pointer-events:auto;transform:translate(-50%,-50%)}
 #studentJournalPage .journal-media-overlay :is(.journal-media-remove,.journal-media-more>summary){
  display:grid;place-items:center;width:40px;min-width:40px;height:40px;min-height:40px;margin:0;padding:0!important;
  border:0!important;border-radius:50%;background:none!important;box-shadow:none!important;font-size:0!important;list-style:none;cursor:pointer;touch-action:manipulation
 }
 #studentJournalPage .journal-media-overlay :is(.journal-media-remove,.journal-media-more>summary)::before{
  content:'×';display:grid;place-items:center;width:24px;height:24px;box-sizing:border-box;border:1px solid #cfc4de;border-radius:50%;
  background:#fff;color:#51386f;font:400 18px/1 Arial,sans-serif;box-shadow:0 1px 4px #35224930
 }
 #studentJournalPage .journal-media-overlay .journal-media-more>summary::before{content:'⋯'}
 .journal-media-more>summary::-webkit-details-marker{display:none}
 .journal-media-menu{width:min(230px,calc(100vw - 24px))}
 .journal-media-group:not([hidden]){display:grid;grid-template-columns:repeat(2,minmax(0,1fr));border-bottom:1px solid var(--studio-nav-line,#e3dfea)}
 .journal-media-group[hidden],.journal-media-menu button[hidden],.journal-photo-resize[hidden]{display:none!important}
 #studentJournalPage .journal-media-menu button{justify-content:center;text-align:center;padding-inline:4px;font-size:15px}
 .journal-media-menu>button,.journal-media-group>button:only-child{grid-column:1/-1;width:100%}
 #studentJournalPage .journal-media-menu button[aria-pressed=true]{background:#e9e2f4;color:#403451}
 .journal-sticker-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0}
 #studentJournalPage .journal-picker .journal-sticker-categories button{padding-inline:2px}
 #studentJournalPage .journal-picker .journal-sticker-categories button[aria-pressed=true]{box-shadow:inset 0 -3px #795e97}
 #studentJournalPage .journal-picker .journal-sticker-panel button{justify-content:center;text-align:center;font-weight:400!important}
 #studentJournalPage .journal-picker button.journal-sticker-choice{flex-direction:column;gap:1px;padding:4px 1px}
 [data-journal-sticker]{display:inline-block;width:1em;height:1em;vertical-align:-.15em;line-height:0;position:relative;white-space:normal;user-select:all}
 [data-journal-sticker]::before{content:"";display:block;width:100%;height:100%;background:var(--journal-sticker-image) center/contain no-repeat;transform-origin:center bottom}
 .journal-sticker-choice [data-journal-sticker]{width:44px;height:44px;user-select:none}
 [data-journal-sticker="bounce"]::before{animation:journal-hop 2s ease-in-out infinite}
 [data-journal-sticker="wave"]::before{animation:journal-wiggle 1.8s ease-in-out infinite}
 [data-journal-sticker="love"]::before{animation:journal-heart 1.5s ease-in-out infinite}
 [data-journal-sticker="sparkle"]::before{animation:journal-heart 2.4s ease-in-out infinite}
 [data-journal-sticker="dance"]::before{animation:journal-wiggle 2.1s ease-in-out infinite}
 [data-journal-sticker="sleep"]::before{animation:journal-float 2.8s ease-in-out infinite}
 @keyframes journal-hop{0%,55%,100%{transform:translateY(0)}25%{transform:translateY(-9%) rotate(-5deg)}}
 @keyframes journal-wiggle{0%,100%{transform:rotate(-7deg)}50%{transform:rotate(7deg)}}
 @keyframes journal-heart{0%,100%{transform:scale(.9)}50%{transform:scale(1.08)}}
 @keyframes journal-float{0%,100%{transform:translateY(0)}50%{transform:translateY(-7%)}}
 @media(prefers-reduced-motion:reduce){[data-journal-sticker]::before{animation:none!important}}
 .journal-measure-text :is([data-journal-photo],[data-journal-sticker]),.journal-reading-mode [data-journal-placement]{display:none!important}
 :is(.diary-rich-editor,.journal-rich-fragment){display:flow-root;position:relative;isolation:isolate;container-type:inline-size}
 #studentJournalPage .diary-rich-editor:has([data-journal-placement]),.journal-rich-fragment:has([data-journal-placement]){min-height:180px;overflow:clip}
 #studentJournalPage .diary-rich-editor:has([data-journal-photo][data-journal-placement]),.journal-rich-fragment:has([data-journal-photo][data-journal-placement]){min-height:320px}
 :is(.diary-rich-editor,.journal-rich-fragment) :is(img[data-journal-photo],[data-journal-sticker])[data-journal-placement]{position:absolute;float:none;margin:0;max-width:none;max-height:none;object-fit:contain}
 .diary-rich-editor :is([data-journal-photo],[data-journal-sticker]){touch-action:manipulation;cursor:grab;user-select:none;-webkit-user-select:none;-webkit-touch-callout:none}
 .diary-rich-editor [data-journal-dragging]{cursor:grabbing;filter:drop-shadow(0 5px 7px #35224940)}
 .diary-rich-editor :is([data-journal-photo],[data-journal-sticker]):active{cursor:grabbing}
 .diary-rich-editor :is([data-journal-photo],[data-journal-sticker]):focus-visible{outline:2px solid #78629c}
 .journal-rich-fragment [data-journal-placement]{pointer-events:none}
 .diary-rich-editor [data-journal-sticker][data-journal-selected]:not([data-journal-placement]){z-index:1}
 :is(.diary-rich-editor,.journal-media-overlay) .journal-sticker-resize{
  position:absolute;width:var(--studio-ui-control,44px);height:var(--studio-ui-control,44px);display:grid;place-items:center;clip-path:circle(50%);
  cursor:nwse-resize;touch-action:none;user-select:none
 }
 .journal-sticker-resize:is([data-turn="90"],[data-turn="270"]){cursor:nesw-resize}
 .journal-sticker-resize::after{
  content:"";display:block;width:24px;height:24px;border:2px solid white;border-radius:50%;
  background:var(--studio-ui-accent,#655087) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath d='M6 6h6M6 6v6M18 18h-6M18 18v-6M6 6l12 12' fill='none' stroke='white' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center/20px no-repeat
 }
 #studentJournalPage .journal-reading-mode .diary-rich-editor:has([data-journal-placement]){min-height:clamp(150px,26dvh,240px);overflow:visible}
 .journal-reading-mode .journal-rich-fragment:has([data-journal-placement]){min-height:0;overflow:visible}

 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-photo]:not([data-journal-placement]){width:100%;max-width:100%;height:auto;max-height:420px;object-fit:contain;display:block;border-radius:6px;margin:8px auto}
 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-photo="left"]:not([data-journal-placement]){float:left;width:43%;margin:4px 14px 8px 0}
 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-photo="right"]:not([data-journal-placement]){float:right;width:43%;margin:4px 0 8px 14px}
 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-frame]{box-sizing:border-box}
 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-frame="rounded"]:is([data-journal-photo]){border-radius:22px}
 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-frame="polaroid"]:is([data-journal-photo]){padding:10px 10px 34px;background:#fff;border-radius:3px;box-shadow:0 2px 9px #3b32402e}
 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-frame="tape"]:is([data-journal-photo]){
  padding:20px 8px 8px;border-radius:3px;filter:drop-shadow(0 2px 4px #3b32402e);
  background:linear-gradient(#cdbce8d9,#cdbce8d9) center top/84px 24px no-repeat,linear-gradient(#fff,#fff) center bottom/100% calc(100% - 12px) no-repeat
 }
 [data-journal-selected]{outline:2px solid #78629c;outline-offset:2px}
 .journal-sticker-panel[hidden]{display:none!important}
[data-journal-layout="botanical"]{--journal-art:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAMAAAADACAYAAABS3GwHAAAJTklEQVR42u2dv2rcShTGtWY7Y0zA5bKF7Rfw6wQ2bUiVJm4SggkmbpLGlUmbwL6OX8BxYVwajAnuUtziMjeK7q6k0Xxn/ki/H9zqbkar2fOdc2bmkzz78uP9x8qD09XFeSXg9edXX6uqqr59+P6uEjJk3L5zcHN3v981ru98ts3xy09v37R97uRw96DKhOvb54f12eVVVRg71YT58uP9R5+APV4unro+r0gQfb/X9e3zQwVBzIZkrDFUgdBM3WcOFNWgLdBzqgCqmIjNnBxgHxShQjg53D0oPdu3tXMpW6dBLZAqs6VsfWKOYZEdc8r+bUHv/lN8jgowYcHlXAWaAg8JZPdvY1WFpItg16O7nj3GuMrqVXoljN3qpBgnWQXItecrMfvnXAXq30cdtC8/vX1jHSvzFOr/+3OPpM2COTncPagS9O5JW6BNPd/LgiehRHKqBCeHuwdWi3LruNqx/IJuYpr/1T/z6/eLn7HXAbnsfgxhfXZ5pW4LTlcX54qdKkshZNMC3dzd73cFf9ckuP/fzGJ9e75tfXWfH/F0dXGu6suVux+DhFBpD/Tc7xEaxCWdW3hXgOPl4kmVAXw/32UR8LU2xCjVykCwENym+ZqSxWIWEjD1iQrNGjd39/uuHWpWgaHf0VWrTZaIUKHUjXGxTGt1AdSvqRpfVQGUQrLeBQpaA6h7vr3545EyUF21slgHHC8XT33HVQTCtuB34yuuUWIPHywA1eJHEVAxb1xx333coSr6ukNz2x3KOftXVVXNVC2BAtcGuRtXfacuH7+1a9OqVYlxrVRtUKzD0nkuwe8y6unqIvopcSzXpnKXpS24Sm5jYrsEZjkJoJ6t1d+pz9NcirnwyXiKQN10vRyfExiyYxVDDHMMXdpWyGcP/Pr2+UEdrLlm/3owD7HMWIkBO3TBi0RfwaXK/r6B3yYGtRB2CEP9JsDUthJ9s3kO42QpAJcxrPw7zXFTPomkFEmOgrO2SY+yBfr3xh7l/fHp6uK8Hvw4VyMJvIB5zmYXyGWMvfnjkbNEKPfN3SmzG9s6i3btfqivp7SlWFYDq4V18RVg02JOUQXqY24L/tx2P0Kuo7yG8nzEUgjBawCFLUBlqVBbItzkdwW/tWszVtu1Pru8Uv+eSq9RlgJQ7aJYPFhRuskLm3QBa4C2mw5pO9QnnTG8NKHXaHNtWmVEbNKiCqDO4OqMUUIp9kki2KQzqwAhP2bsXQTl4thKILFcm6W+TTp19u8UQC4iaE5WrAAd23VyEkEuNukiKkCKtYA6aGIGZwk2aV8BWJnhihOA5QGSZXBikx7WtiVrgXKzSacUQIrdD7XgclvEbtpsSSGGYuzQ7kZPJvD8Ajbp/oTapCdvh+5609rYXZupSW2TLkIAMf78jhNC6jdXY5OOK4IiWqDXn199dV4epU26/ppHix8Etogyo3neSZl1hwRp7qU4tOWKkXlzEEEub5POvgIcLxdPTREoqkCfl/zGWNRbXx+bdMAaIBeb9PFy8aTOGM523RUY2KS338MYbNLmi+CcbdIWwgot1dik4zIbetMhfSg2aWzSVuL3XV/t9J1IbNL6zGkZCNikhRXAqiJYZAxs0v8XATZpsQByEQE26bwEl1IAQ7eWi64AKdYC6qDBJh0mgNAzldEIAJt0urZRSWyb9Kzk4E8tAGzSdgKoYymG4t8OjU3afwxs0n/g7dAtwsImnY5YNumiBYBNejyCS2WTno8lS6jfJm2RjaBDlAnmeSc0OFJhaZOuBzw26bgiiG2TLrYCHC8XT9e3z//7MTU26RcPqTI/Num4NumdkBtN3b9bZIzj5eJpb/54hE16+D2UZJNOtgjGJu1XqnO3SefeXm1jFhrEyonCJl2mTdrNz/rs8srSdq1qLWUCsBCChbXA0rMT07UZS3B9r5GTmS+pANRCsJgwbNK6ipPCXWplk56pgw+bdL7X8Ql+R9cfF8xdAF1by/OxBb+b/BQLMNVapuv7+14nl7ObmEzGDBczE/UVlvJUOkRwiiTw6/eLn3vzx6P6n69NGdB9K1f9c21ikAngywTcmDFF51PF6n9judmupDhdXp9dXlm5c4ccFLaJYbRu0BwMbLFxge+EoGgRho6rbLuUB4XNf4sdWiysnFybY0wAapv0KAUwJZt0TlWgOZ7aYmFhkx7lInjKNun12eXV68+vvvp8XnEfpVab0R2E3dzd7zd3K5T78127EerdnyEPibss/e3D93fK9mLoIntoXFhm/9EKwEoE7vmDbx++v2v7MawE4Ft5msHqm6G3XWOouHziQ/VgfHQBKERwuro4V5vsVIG5SViWIghpubad4Ia2Kq69GiKArhi5ubvf3zbupASgriixX+Jq7docgwh8x7USgHwXKGTl3/zB1Q9WxHoprPXLbZWbBKVgtcg22QXyfTSuSzRqa0Eszw7kj+k5QNcTX6eri/Obu/v9rm07lbXAIlNbVAFV9m/buw8Z17UoPtutinHVVWB9dnkV5RwgVzeitWfHt9K0LQLhT9Aqzy2SnwRvU/1/rzwcwQuhutYe17fPDy5JqLOqz8lwCVXAxcbQatD8t/OpZpJUNumYC7wpVIM+LV3UJ8KGsm0LTH24lvp16l0/zqZ5UJT80IMx398t13GbzKeaNVK/TZqsnwfYoYUB7RPUzpfeJ7tb7H7wi2XWAsVogyxOmTeNHdK61N2czXkIbYVCfDxjbYMmWwFyfbVh12IuZPeDfJ95BbCsApvcnKqFcH3/XmUz6JutfXc/SsvW1lVgPmX1694mrWlRyOxUAJMqUD9kUj8ncH37/DD05VH07OmrQFEVQG2yC60C9XVEynfmwMRaoC4h+HqPfA/HcIDSAiVrg0IJeQNzisCnDbIdd3KL4D6v+CPDT4dszwGs3YZqrHZjUroupzDuJA/C1NZgtiKpAMVVAZUI6sFv5dkhW9uNO2kz3N788Uj1YIW6ulBV4jBjCv5m6IMVvmMR+AgAYRH0AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAUA7/AKkU1ykASc7SAAAAAElFTkSuQmCC);--journal-art-bottom:url(data:image/png;base64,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)}
[data-journal-layout="lavender"]{--journal-art:url(data:image/png;base64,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);--journal-art-bottom:url(data:image/png;base64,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)}
[data-journal-layout="daydream"]{--journal-art:url(data:image/png;base64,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);--journal-art-bottom:url(data:image/png;base64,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)}
[data-journal-layout="letter"]{--journal-art:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAMAAAADACAYAAABS3GwHAAAC+0lEQVR42u3dIU8cQRgG4C25H4CpbQIezQ+ovFoMQZOgcCQnQIC4pK6KpJpgsJzkB6DxkGBr+hNQJJcKjt3u3M183/M4Ekjg7n13ZnZ2jq5L7mVxdhn1b3u4Pj7o+NDES9CvBDvTnxeCqAAhroq737b3Spbl+fXvk4gpQNqrYp+CKcuGCmB4bqssijKuL1kLMGT605r3snw/+X0n6tYAaUv+sjhbWfYhi3sFIIzSd8JqteWtJ7OUBcgw/y8l2lTJCIARALIKvwjenx7Nl7/+83R/6203/QlRgH/DDaEKUCLgX/d+HH72e40WCpD66q0sCmB6oixh5/+DC2DuXbYsj4ubWdfZr9hYAQR8HFezq9Pz+fmvoT/f58lPZQm4CK4pyLX/jqvKsvxEaN9joJEflJsI8uf8z5W85fl85DPTTRdgaJgjBbmPh+vjgyHnAqI/Jj1pNciZw0zhAjwubmZ9F8KCPJ796dH8/U4QDY0AgkxrtoQfBQAFAAVgRC1soFkEU2WQS9wJGroXoACCbJGfrQBD9gJaCLMgU9UI4KpMiAIIMulHAEGmNXaCUQDq5GSeAjAy/xBFAdbGTnCyRbAgE6oAtW+GrTPIFvlGgBBhFmSqKoCr8sccj2ykAIJM+hFAkGmNneCE7AUUKAAoAEQrgDsQm7kxsMwzQY0sggUZBQgaZIt8BQgRZkGmqgK4KhOiAILcFp8RVGAEEORyPBNUhp1gFGAVVx6MAKAAoACgAKyfZ4IUgBE5F6AAKADk5XHoCtl3qbAA0T4kS8gxAgi6AngJhFwBEHIFIGPIs58LmAg5RgBBRwGEHAVYGbh17wUIOeFHACEvw6H3ygog6IIdvgBCLtjhCyDkwp22AMIv2KZAgo0CCDYKINgogGCjAMKNAgg2gQsg2ITjw5EAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgoTcj5Etq4OffyAAAAABJRU5ErkJggg==);--journal-art-bottom:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAMAAAADACAYAAABS3GwHAAAC+0lEQVR42u3drU4cURgG4KHpBWCwTcCjuQAktRhSTYKqI1kBAgQJrooEvcFgu5ILQOPbBIvhEioKCELYmZ3f73zPo9lNmLzvzJxzZs5WFQAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAJDL3dXh/prDQInBrvu3CkCRwVYAUgdbAUgfbgUgbbAVgNTBVgBSB1sBBBsFEOxMdvZ+XNwv5rMmn/nqsAl3tJB3+X0KINjFh1wBBDt90BVAsNOGXAFIE/KmA2EFoIgzuSsAgq4ACHkz6RfCSh0IZw65MYAzOQog5CiAoKMAQp7vONcdByiAkKf2xSFAAUABcto9ur4VAwWgI03fSEIBQAFAAUABoL266zEKQDjns/OfXX2XleAe3C/mMyvCwwZZAVrYPbq+9YL8OEE+uTj5pQCED/PYQVYAijkrKwCCrAAIcv/sDv2ij0GwmaDxLXs2yzoAqSkACoD3ArJMDBgEU2SQFYCQQbYSXLCIzwRZCcZZ2UowglyGZZtkKUAAgtwf06DCrwD8Zy1AAeiYfYIUACYzMWAQTJFBVgBCBtlKMEWE2UowzsoT9dlimAIIcmoK8E4fewS1fShOkPtjGnTihF8BQAFAAaCyEowgd8bGWB/oa6foUjfKijJV+9FagCsAnYTZSvAE/V0cn23uXZ42/VwJvxdgAU0B3kpQ929XKYsgK0D44K/ymT+Pzw9D/S+CrACTs/VtfXuIsgh/u0HuMsXOAq1yBRjbxvb3AzHuLtxpCxAx/NnLMta7026Bgnp6+H0TpSxT3hhAAZSldVki73yhABQb7pRjgAz3/30Zcmp3KjwNSmoKgAK4/SHj7Y8rAOmlfR/A1cIVIHUB6nh9JLrJcz8KoABFlqCuiGXJGv6qshA2WpgyXFWaGOvHSRQgwFl3yLJk+5UcBYhxVqwdyqaD+ym+BUfgMUAkZsKq6h/LXUEDtX3z9QAAAABJRU5ErkJggg==)}
[data-journal-layout="scrapbook"]{--journal-art:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAMAAAADACAYAAABS3GwHAAAEVklEQVR42u3dPU8UURQG4IXsD7ChI8aPQhprGjoSGmhtjGJHQmVnQqGFFCR2ViR0fsTG1m1M6GysbbBQjLHbhp9gRbISZHeHndl7z3mehIJEE5T3nXvP3pndXi+508Gzl1H/bceHOw96XKnvv2C6EtzefPVCEBUgxFXxzs0b99ssy8/fZ99ETAHSXhWnKZiyzKkAlue6yqIos7WQtQBNtj+1OS/L+u7RR1E3A6Qt+eng2diyNxnuFYAw2n4lrFSLfvVklrIAGfb/bYm2VbICYAWArMIPwaubjw5Gvx9++/TBr932J0QBLoYbQhWgjYAv3d96OOmftVooQOqrt7IogO2JsoTd/zcugL13u2X5Oni/1+s5r5hbAQR8Nvb39p8+P3j+uunfn+bOT2UJOASXFOTSf8ZxZRm9I3Tax0Aj3yjXF+TJXOdKXvN+PvIz01UXoGmYIwV5GseHOw+aPBcQ/Tbpfq1BzhxmWi7A18H7vWkHYUGendXNRwfnrwRR0QogyNRmUfhRAFAAUABmqIYDNEMwRQa5jVeCmp4FKIAgG/KzFaDJWUANYRZkiloBXJUJUQBBJv0KIMjUxkkwCkCZPJmnAMyYD0RRgM44CU42BAsyoQpQ+mFYl0E25P/fn89vPy1vbG9ZASoIsyBfP+y2QK7KnZn345HRAt9aAQQ599W91m2Qk2BhNwQLf2z37q49+Tf8/36vAIQOPAog7B1tq2qbA8aeBHuDpvm8MDDq/Czm3t21Jxe/uvz3vBsOT6wAgtyJs5NfJ/O80kcMe/oClPxS7cXAdy1L4MMUoOaT4JrD/m44PHm8tLQSZQ5wEhw87Jmv7p0WwElwGYR9jiuAIAt82gII/+VurNxamdU2qJSwj5sDajLRE2HOAuYXtNGvWn7umu4zcg5gK5OaZ4JRANqfA6xYCsAVogyVtc0BCoAtECgA5oCEc4ACmANSzwETF8BhGBE5CGvZ6IXDs7oKED7k2dR+X5ACdBjy7z++vLEKKIAr+ZhBONJ9QaU/IdYXcqwAgk7SOaAv5N0yB5RlYdrPjOr6AzMiXsknKUBtc8C4FaDUOaCIFcB2hRQFEHRzQPgCCLk5IHwBhHx667tHH0e/H/ce/dHOA8IUQPivDjaXK/VAzEmwYKeeA/qCjS2QYHdueWN7ywfVKYArdqJBuMQ5oC/cZJ4D+oKNLZBgmwMyF0CwzQFZ54BF4aeNOaCWn9X7AmELBNfdpikAaQbhSO9gtyCCZQyGpe6r2wp7KYOwFYCQV3YFQOAVwBwg7GaAdHNALWEvYQ6wAtjK2AIh7Fk5Ca5oOyD8CkCyuUcBQAHAEEyCOadrzgHsi9OE3QpA+sArAGnDrgCkDrsZwByQOuxWANIHXgGEHQUQdswAIeYAYbcCuLpD1hUAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAgJr9BV4eOV7mzqx6AAAAAElFTkSuQmCC);--journal-art-bottom:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAMAAAADACAYAAABS3GwHAAAEOklEQVR42u3dL28UQRgH4CvpB6g51xD+CM6gMbgmNT2LIbQ4kqo6kooiONEEhyKpK20wta0hwdVU17SiQAjuTD8CgmAK9Hbvdm9n5n2eBAUkcP39dubdub3r9QAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAo3M/PH4+9Cmla9BIIuwIg8EEteAnmF/bl1Y2hV9EK4MqOAgg7CiDwmAFihd0cYAVwZUcBhB0FEHjMAPHCbg6wAriyk4Q7XgIUABTAfhgFYEYH4/GFuccQLOwogMCTumTOAVLbFswa9vV+f2D2sQK4st9SeCVQAFsZFEDYCT8DNDEHpBZ2c4AVwNXdHKAAwk6qnASjADmYtJ+Gur58ePUsuQdibhuEc9wGGYS7CXaIIbgEBuF2gq0AhA52kQVY7/cH7gYJd5OyeyjeHCDYtkDmAMFWAAQ7YAHMAYJdfAGWVzeG0Z+bFez6nqy92D07Ody2BUrMwXh8MWkQFvjqITcDFOjRw6cvL69O970SzYe8uAKYAwTdCoCQNyDpb4iJdiCW6xYotZDXGYStAOaAIq7k4bZA5gBBNwMg5CUXoLQDsSrnAUKuAOaAinOAkAcvQIQ5QMgVwB6d1vhYFEJfQJIvQGkPjLt1awVofA4o7YdyffFdSRQAFAAUwByAFcAcgAJAsxyEWaFCW8jpH5vLAzJNBX5pcE9xZlDlwZhitkBdXWXX+/3BzV/mgHaNtkdbtkC2M4KsAMKee5B3dnfeK4DAJ7PnnzbMXQc5xBA8aRCuMwyXHvacr8rzHILDrAC5Bl6QbYGyC/vl1el+kw+1CLItUOUtUBdh/9/vebIr/W1QditAl58U4cNrbYFCEXgFCGN5dWPoM/rzMNoebTU1Fy1GDbsYpRFkK0DLc4Cwpx1kJ8EFX93PTg63c7sTFO0keFHYXZVLCXOoAkQJvyDPZtI3R7oLlAFBbo9ngoVfAfhtZXPvyKugADSo7jeXowDQ2o0BQzBFBlkByDLIToIpIsxOgnFVTtRth2EKIMihKcANK5t7R00/FzDrm+IEuT1ugyZO+BUAFAAUAHpOghHkxiz4MfytrU+HKPWDsnK5VfuvswArAI2E2Ulwgr6dvH57f+3dm7p/r42zAFdlBeisBFX/7DRlEWQFyD740/ydrz+uz+f1fxFkBUjOg7tLj+dRFuGfbcidpNi7QNOsAF3rPx4+F+Pmwh22ADmGP3pZunp22hYoU+Pz40+5lCXlDwZQAGWZuSw5f/KFAlBsuEPOABH2/22Z563dVHg3KKEpAApg+0PE7Y8VgPDCPg9gtbAChC5AFX/eEl3nfT8KoABFlqCqHMsSNfy9noOwzsIUYVWpo6svJ1GADK668yxLtG/JUYA8roqVQ1l3uE/xKTgyngFy4k5Yr/cL/8wlzLujBRwAAAAASUVORK5CYII=)}
[data-journal-layout="cafe"]{--journal-art:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAMAAAADACAYAAABS3GwHAAAFlElEQVR42u3dPWhdVQAH8Gt5U0ApqKtQnTu3e8kUBVGkIKVjSBc7CMFQatESIoUOZrFkDEUIRRFqpuLgli5duqoBVxWKQmenB4/XvHfvue+c+3HO7zcpJnmx/f/Pxz33vldVhTs93v461/+3X77b/KRiqYk/grASXNi496UgKkAWo+K775y/mLIsf/z54rmIKUCxo2JIwZSlpwKYnsdVFkWJ67VSC9Bm+TM207JcuXHwSNTtAYot+enxdm3Z22zuFYBspL4SNlTn/NVTsiILUML6P5XclkpmAMwAUKrsN8GXNq7tzf77X89//t5fu+VPFgWYDzdkVYAUAX/74vufNv1as4UCFD16K4sCWJ4oy9L1/w/bH33R9Gd8fO/Hb7IogLV32rI8PX64U1XDO68ICXvT7++7FGfeDCfgcdzduXvz9t7tb0O/b1qAECnL8uzX316m/rPqqwjuBWoY5KH/jnW3Sc/eEdrkvp8uQr9oduiyDBNBbqbNSD629Xzbpc4Hn3/1Wd3XPL5/Zz+kDF2VYLRLoLZhHkOQ2yyBmqh7LqBp8JsEPlYhUhdhMtYg5zYqj2FzGyP48z+rrgjT3y1VERY+ERY6Cwjy8GeBs2aAJuGPGfxVZoQUJYg6AwhyfiN/F+Gfvk6T2SB2CSbCL/x9Bj90WRS7BG6HFv5BhD/k9Vc9kBvUJpjxh//W9au1Zwa7h0drMZdEsWYCM0BCQztAix3+W9evvmwS/tCv7XImiHYVSJDj741iXgl6cfr3e7HCHxrkVWeEus3xKjOBk2Cb/KrL4M//rNClUWxL3xluyLNAzifBsWeAGKN/zPC3mQ1SzQJOggvXd/inP7+uBE3OCXotgCAPU93o33f4Q0pQtyFuMws4CTb69x7+piVoMgscbK2fTP9588GTy3WveU74jf65mL8serC1fjJbiKQFIL6UFyGGNvo3fd02B3XLSqAARv8iLCqBAiQ0hkcphzT6x3j9N994/adFa/+zSuBeoIyDXLJpCer2AEsL8PT44U5Ot0S4VFu/ju579J/9PRZdEVrlTOBga/1kdoaYlBbmEq5Wlb7+nz0T2Hzw5PKyWcBJ8MBd2ri2l+oheZwEU8h+YHYWmF0GOQmmaE6CUQBQAFCAV7kC0c+FgVkeT03HSXCHQR6Kx/fv7C86DNs9PFobwmHYstuiYz4Y45lgm/zszR+EOQnO3PkLb/2+ymlw37PAqg/KhzwZ5iSYokb/ZAUQ5Hz2AX3OAnWj/6rr//lbpZ0Ej4R7guKO/FNOgjPeBzSZBVKuxfsY/f/5978PF4X/rAdlGhXAyFOurkqQ+nUWPSXmJNgssN93OGO8M1xVLb76s+ztURSAXksQK/yLgl/33kBOgguYBWI9ITYNa9fvDt3E7BNgId9nBhiRlPcEhYyyu4dHa20DHPq9Kd4PVAHsBaKELSTMbUrTxWcJWwLxSuhC330txf4g9chvBjAL9B6+GK+/6ueEmQEGKNW5S8iGeBrCLj8xMrR4MT4kb+knxHS5CRPy7oReFRrKJ8XHDr8ZIPOgx5gJUs8GbZZbMT8oWwEyDXnsEsQuQtt9RszwK0DmIU9RgrPC26QQMTbWscOvAAWEPFUJYoe7j/AXWQB3ti4OV4xPXh9L8LMvgKCPuwipg59FAYQ8Xfj6LEFX4a+qwHOAqur+LEDI07ty4+DRsv/eRRm6DP3gZgAh7yfYQ1ga9RX8Xgog6MMKdoywhpSi77B3UgAhH1+wxzyC91IAIS8j3CWYCL9gKwCCrQCCjQIINgog2CiAcKMAgo0CCDb5Cr0ZDgAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAMjA/4MhSRj3iYlaAAAAAElFTkSuQmCC);--journal-art-bottom:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAMAAAADACAYAAABS3GwHAAAFmUlEQVR42u3dQWhcRQAG4N2SU0EpqFeh1msvXszNg+RUBTGUgkiPIV7sQSiGUouG0hDowV4acixFKMUg1JxC7+m55xrwaoWg0LOnhSUm++btvHlvZuf7Ti1ss9vl/2fmzbzNjkYAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAABAXZ4/XLs69jawiMEOfawCsJDBVgCqDrYCUH24FYBqg60AVB1sBaDqYCuAYKMAgl2Tj698fe/F/uONNv9mydsm3KWFvMufl2UBfr355fehj13d3tsSbCEvdgnUJuxDlUKwywl62yXQeJGC37YIgr1Yo3n2Begj9G3KoABlhrzLEizVEP7J8+d0vSDkeVha9OCf9loUob6g916AnII/47W9EvK6LeUa/s+/+/Hbpsc8u3/nQcxzHB+9vnTh4ruvhLxe41zCHxL4VIUotQRCHn8RPB46/F0Ev4si5FoCIS+kAG3DnyL4sUUYsgSCXnABcgx/jiUQ8vxKMO4z/H0GP6YIMSUQ8rIKcK6G8Ld9/uOj15dEqA5LuYVv4tb1a2+aHnP30ZPzbV9H7NYpi2XuGSB09G8b/lvXr70JCX/bx7Z9PWYBBeh15J8nzPP+25TLsbZ3I1LAEmh3feVw8ue1nYPlLm9zmDf0s35W26XRrFlgUU+KCZgBdtdXDqfD3/Xo32X42/7coS/KybwAZwU/ZPQfMvxdl8C1QIUFmHfUH2LZk8PzkJ/Q85hzoeFf2zlYfuftt36LHVX7DmXT85kFyrO5sXmjt4vgtZ2DZW95Oy/2H284Ee43yJ0UIHbpk9voP/28s3aGHJANF+Tb927/nE0BjP7MG+ahg5xsCTQRu/c/9AVp0ywQch1Q0plAyaPyIAU4ufwx+gtyVQWINWv9n8t25KxZIOfrAEFO55y3II2u7gkS/vmF7MQpAGYAUACoYGMg2UUwDBnk6AKs7RwsT2+F7q6vHNoKJXWQsz4JJk6J9wQ5CZ4yPQusbu9t5fwLb1Mr7ZNhDtDCjE8L/fTfp5dBTQXI/TBs1q0QTYdg8xYgdgYQ5G5m4rmXQJNCuB4YjiCn879t0LOCvru+cvj3P/9+kWL0HXr0F34FCCqB9T9VFGDeEjSto4cahZueN+VNcH5PUKEFmJTgZBFq+34to39+ej8JbjMbPLt/58Gs3aC7j56c73NHaMjRn/6CnLQAJ8WeCfRVgtgll9E/fZAX8iS4aRboowQh4Tf6dxfmUneror4gI+ZgbCJFCboIf5ej/xC3QzhAC9uMGPxeoElYuyhCqXv9glzoDNDVLBA7I7QNfp+jf+wssLmxeUOQ080AvXxJXi7fEBMS/tXtva3nD9eu5lIACihAqhKkuDhvCv9oNBopQD0F6OwjkU0HZEPvuISGn7p0+pngkBL0XYSQ5xT+ejYGTup8FyjkkCzknKCPUV/4FyfI8xqn+sGpvkWyq+DPCn+Ka4BFvg4oZav2tOuAZOcAk3CFzAZdFSE2+DgJTqbtvUMhhWh7PdEm+KXvBDlAC5sBxn2+gCE/VP/RJx82nhlcvLL9Q24FEORCl0BNI3AfZQgJ/bSj/Zs/hT72jz+PX/b1vgnyAiyB+pwVVrf3ttqEObVJWRyG9T/CZ1+A2FKcta7PqQCh3rv82Vdi3F24iy1ArBLDX3tZhvrstF+NWKi/Xv7+SyllyfkXAyiAskSXpeTffKEALGy4q7wGqGH9n0qfW7u58A0xVE0BUADLH2pc/pgBqN641v+42cIMUHUBQkzuCP3g/QuXFUABqi5BqBLLUmv4RyMHYYOFqYZZpY1Pv9l9qgCKMnhZhgqiGYBZYQwOZduL++lPwUH0NUBJ7ISNRv8BHtkays1FDwkAAAAASUVORK5CYII=)}
[data-journal-sticker="bear"]{--journal-sticker-image:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAGgAAABoCAYAAAAdHLWhAAADuElEQVR42u2dP24UMRTGZ6ztkSiREAfgBmloqelSpqDhBhE1oqCnoaDkCrQ0e4McIIqUEokTQIE2mh2NZz3j9+d79vdJUVabzfj5/fzs57G9MwwURVEURVEURVEURVEURVEURVFUyxqlL3j99s3fpfd//Pw1IjsC1e5Ru4LooNDtHqUreXtztfiZz9+PcJAi2D1KVTJXwVyFvSFFsTtZVnL62dKuBQGOp93JspIIkKLZfdC46MsXr59ePzzehUlpEe1ONa1wqYLTSube25NFaWZsyHZXjUF7ugmJ/61VJLuTRvew5+8I3Rqi3YchqDyzQAJShjGdfA7Dcfj68X37gB4e71a7g61Z0SUoe8eCczj/9eHTt6fXc1je2dyhtiVKOioHRXJgXrrW1JY1WDm7NTXWdjtLFS6ZT0xvnSyB8crylgBMbbG+5aMyBm3pFkpuWHql4CcYp98e9lW1gr23TeatFAHMFnstb5i63c2OAGbNditILutBEeF4QTJfUY0KxguU2Z6EluBYQlINUbQMLSKkRDhyabnG/cFEONiQkpXhPUGCBlSz5t8KJMkoShpwKDlfpEjh3mNXl6RbTM9wNLq6NFDQSowe7ChiBIELatOI91IE4lJIdQRJpZPz5QjrtX/N8mt8JNbF1bS4nDOsIGmVLxGFHIN6yOKoxgHlugKrgdq7/BARNHeGtXO8yw+RZtc6pTZNRpxoNzMGeafpTQF6/ufV2Y91mixdfghAJS025xArR1mXLxHF1YBKd7KUOGCvk0qyMM3ypXzU9BiEmoU1lcXt6T6mINa3HR+HL++u+0wSTiG81uf+fnZ/8Toln9GUZPlS54iStQOWnJB7v6RLuzQQTyNNsvxwWVxJFM0dIuWYrWm2dPla0TMMwnuzPXaUljQIy4RBeq+2aJKQO29qkb1dOltqLamN9CqnG3rdRKJxwDhZhXsvcGCThFx49wBJ84yQWgT1AinsAa4eIFkcgVSfqLYKKewhYrR5UlQwZhHUUjSF/SKLmkiKEE2hvwqmZVCeYCAALUHyhrXW9XoAglmwu725OnOO5UmDHJTSJY3mu7hL34IoGWF7r+v17AbYJe+lL9bb4ui9ZaEpxJ6EPREWEUZYQC04OsRElSIgAqIIiEIBtGWrlqc8n7vHCGIEyczwe7XLHRD6E4q97UxIlUeLIoRnvsKNQSiQUOyAAYS0HI70WGuoCEKAhPbMccgB2mMpHGF5OwwgS1CoYEIAWoLUW8ofYg6iCSvKPIyiKIqiKOpM/wAsaVz/pxY7fQAAAABJRU5ErkJggg==)}
[data-journal-sticker="rabbit"]{--journal-sticker-image:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAGgAAABoCAYAAAAdHLWhAAADdklEQVR42u2cPW4bMRCFtYRPkPMESOsiQIBUcescIDdwkTZVDiC1TisghVsDuUAuksp9UgQCqAXJXe/OzxvyPcCALQua1Xz7+LND8nCgKIqiKB9NaBd0d/vub+n1x6fnKVKM7gDVkiaZRIsYXQLKE3c8nYvv+Xz/YVcCLWJoKEWAM//fWidYxugS0NrE7UmgRYyuHVRK3Muv31c/rfcixegK0OXuLCVurloCl+5wixhDOKiVuDX/Q4vRLSCKgAiIIiACogiIIiACogiIIiACogiIgCgCooq6if4F1tRr8rUG3++/EpC0vpwe/v9yEvysTMjQbuChVLS1LJ27qRTr+PZMQK+FIrlGoPRZObQSwOEBlZJiuXAjj4UGyG1xXqlzR1pNU4LlsZhxQoCDBgYJ1OQJBx1MC5QVpEQ42/oqq/VyE8FguykRDrabEuFgQ0qEgw0pEQ42pGR14SNBggZU2/IxEiRJFyUNOJRcLlIku4/Y1CXpO2ZkOBpNHdckgCvRPdguooPABVXyzh9AerjRO76Kg6SGk/OimHXpWTP+nhyJNXF77rhaMqwgacWXcCH7oBFGcVTngGpNgVVH7R0/hIPmybBOjnf8EMPsvUnZO0xGnGh30wd5D9O7ctCfnz+u/n7z/pPaMLnkCun4IQDVktFKzPx17URZx5dw8e4mbu2asFpyXvueraMwzfhSOeq6D0IdhXU1itvSfOQglo5b/vbxbsyJ6sXCrTZ3Tfvu3VlLxr/kYu+y4GSdgFISaq+vadKWOuLcaZLxrSS66Nu6sro0MfWq70i5Rw2QFySEJwTSux5EBwmPT8+T9dq4VlPnOZKT2pKisq9l1EUkkk2bySChl+dhnt81adt7BEiau+3UHDQKJO2tkKpNXO+QLPapqk9Ue4VktYnY9JyEHnbeWZ+VYPqoJ7qbPA6y4FEwG4bQXR8FEwnUsIcptSB5w2o1vR6AYAp2x9O5erCeNqwalLUlje6buKVSgaTDtn6uxnO2UA5qJaqUVMm7GnmQEmJNwhaHRYQRFlAPiQ4xUaUIiIAoAqJQAK1Z8IggrzkQHUQHyc3wR70ud0AezUak60xIXx7NRZ59D2wfhAIJ5TpgACGVwz1K2yEchAAJCc7hAFBRLcmjFI5Q3g4DyBIUKpgQgEqQRhvyh5iDaMKKMg+jKIqiKIq60j+uhjrRDGdSTwAAAABJRU5ErkJggg==)}
[data-journal-sticker="cat"]{--journal-sticker-image:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAGgAAABoCAYAAAAdHLWhAAADh0lEQVR42u2cPW7cMBCFtcz2OUgO4TZ1OgOp9xaptvQNXC+QK6TNIXwQHyBIKgU0QWm54vy8Id8DAhiBLWrm4xsOJe4uC0VRFEVRFEVRFEVRFEVRYfX89ekvY5ZRIiTsWBOdhB1jsghgVFAWcakCev3xfVg35fHkcYZz0IiQtuBoxJcsAhoJkpVzTAHVIEUEZQ3HFNAaVFQ3ecAxBxS15HnBcQMUBVJeikv3Dw8IHZKna2AAoTYPR+BoQUwIsxWpeeh1jvS9ny2c8cjfXK63/4H+/PX7JJ2I1mt6ljVVQL0zqAZJclbWrlWOgQJH1UGSkCRr/npddOdAAqolTzpptWvl4+Y/I8A6o4KxTE4+Vg2WJ6gzEhiEGVuD5QnqpNUk7AWDCEZqIl2ut91OEX4fVNZ4dDi1+9xaKzX2QskTTjQ9AinUGhQdTA3S5XozWZsS4WC7KREONiS1Li5Sl6axj5Pq5ExP9YyqsGvQDHC0Y02EoxOz1F5IFNCMn2rQVqJ7sGNP0u6ZGU4JSaKipIUav8TRPXouooPABfvK28ONiI+muh0k1VqXj0usHudbjN+TI7ES1zPjtpJhBUlrfAkXcg2acaNKDQZoqxRYLdTe44dwUJkM6+R4jx+ize5NSm+bjLjRHmYN8m7ThwL0/vbnwz/rNll6/BCAWmbsVkKsEmU9voSLuwG1Ho5oScDRJLV0YZrjS+Vo6DUItQsbqos7Uj5yEFtQ1t99+fY8Z5OwWniv5n7+8unudVp+R1OS46+56D0fl6wTUEvC1v+3lLR7C3HuNMnxw3VxLS4qEyKVmEfbbOnxtdyzLMJHfz0+jNsyISwbhvx+JACJNgnSH5nvLXWenZzU2eyTxs3NeohEsrSZNAmjPA/zjDVp23sGSNLrjomDZoGkCUe9xI0OSRuOyUZ1VEgWcNS6OKR9UlQwZg4ayU3WcMwdVHNSBDeVk8kKjhugKKA8wUAAqkHyhrVXej0Awbywy79lsUyUNqx7XyTouV5ClLh734Io6bCj19V4zhbKQXuJqiVVclYjNykhziQccVhEGGEBjZDoEBtVioAIiCIgCgXQI0e1POW1B6KD6CC5Hf6s9+UOyKNsRLrPhBQ8mos81x7YNQgFEsp9wABCeh3u8Wo7hIMQICHBWRaAN6o1ebwKR3i9HQaQJShUMCEA1SDN1vKH2INowoqyD6MoiqIoivqgf9twWy/xo3diAAAAAElFTkSuQmCC)}
[data-journal-sticker="flower"]{--journal-sticker-image:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAGgAAABoCAYAAAAdHLWhAAAD5UlEQVR42u2dIXNUMRDH9725L1BUFYj7FCc69Qg6lThAIVsU8iQKKqugDtkBUd+puE9RQdUp+AhFhQmdJC8v2c3mJf+/upm72yb7SzabTfqOCIIgCIIgCIIgCIIq0lBrw75//Proe+/1p3dDLTa7AhRyYKpjJWx2B8jlxOOjjffzt3e7SadK2OwSkO3IkANjHGscKmGzS0C5jgyNfk6bmpAGbTg5TvQ5VcKmFqQRcMIy9lKSjUUCkuioL8Qtoe1VziCJkS5lU9JudYCWFNpqCXVqMwgCIADqJbxphjnMIMwgCIAACAIgCIAAKCBTDeasm5m0t1QtTqOyvSq5B2pFdn+kYa1aAHP65g8R3Tjf+33/sggsKVBDCTj2Tp9r9/9sfTP7OzmwfO2WPnkdS8LxdawEnJzvhdpq908iYoxScI6PNk44GjOH6/u+ttt95YY0SsGRyL5y4aTYmROSJSCN3HBSUuQYUFxwYu3Z7UqZ9VyQ2EPcnM64kocScKbs2m2ZC4f76GPgnD2pjXPBMbak4DzN7kJt0NzUFtmoplQEzOvTdbkKgdQsWDyguSFP+m/XpOwQJ3GUHbv2vD37SURE3y5eZX1GquLAEeYWW802jn/6eu5naheOGwAI6hKQvab41peYz9Su1ZJHV4zTlwoGIa4XQBJH2XNS36nsLCZ7u746+Fd74+oHVyUBM4jch3ClN8pNrkFmjXFtRmM3qKEqxu3dTr3CwHZEq1lRcIWzWDC+MJpT0ea8/cMOSBsS9xo390yI+44C2xokff3o+uqgOBwbzNw1icsfrEmCVEZn7HEVNFPtTPVL4mKjyKiXeECFbScn3OXCcfVH8uqVSJptNzJ1NoUW6VQn58xAX6iTvhcnum5wPNAoZgaGZhTnOU9osC3uZukUqLmbR86QxAlIOjkqdks/BhJ3et7Cs3uKVxJqPfuvVajFARAEQAAEARCkC0jy5LXVFBszCDMIWhSgUmGupaf/qs0gKUgSdjUvkBQHVGoESpSUNJ6drTKDpE9eW3qwudqT57/82D4e7p6zjPiWfxpg1IJDRLTfPGTHeft7+80Du80uf1zDADKyZ1LM6Hc53gYjYfP8ZDt0Cyjk1Ck9BWP0635PFx8uh5TTXJ9NDVCqa1Do/RCskAMNHCKiF+tDNptakFTj6xSkFPngcKsUJNVSD3cnS8GRGlzVATKQckGdn2wHA6c1VfPvJzakmNGplVV1s1Hl1tnn9/9BxRpUuSRDXsnZ2/R5kIQjS4fWFTUu49DcrEtrzWseUGoSUksi0g2gpWaAuJMAQBAAARAEQBAAQRAEQRAEQRAEQRAEQZCi/gKg6lYVIP8CyQAAAABJRU5ErkJggg==)}
[data-journal-sticker="tea"]{--journal-sticker-image:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAGgAAABoCAYAAAAdHLWhAAACZElEQVR42u2cO3LCMBBAJY+vkkOkCV2GmRwgQ0mdMnWq1JTUlEwOwEyGLjQ5RA4DlTMO4SNha7UrvdcCtqXn/SB/nAMAAAAAAACAOLar3X672u1rHHurXUyK7T3OHzyCFMmxHH2thYMccsZbT42t9ugZMx1ZSm0dTenNhWU5KgWVMKlEUEWiGwcIIr0RQcWKJsUhCBCEIEAQIAhBA+m3xLVeoKsigkoSTYpDEGmOCCpYdMPkImgwt952VYJotYJSrEJbvL9O7VL8bDr5ncj587tzzrnVx9tN2+p+n1J+cYL6AqS4Jnr9+eWrFRQjZHZ/l+w41t8/4d9VIMznkJJSQCqBuWR5CTGahcQKkxblU4mxLCVElpSoBjkRY+yNS6rJaVIOonRJJgXFdEkl1CQzgvo5uVRJOWoQXVxNXVxfzmK5ca8vT+bq1Lno74/nkqT+yTmGzGRt9mK5+fPZOVmaVxIujeHc5J/q7oaI8qmi5xoxwqSIOe4YQUNEtVonI4XAEAFjNkv/avF0so+V5HNEj3VCatGlqIqRxF09Eo3HgBqEoAySYpaJEJSJUEkIUp7qEKQcBCmvRQgiggBBCAIEAYIQBAiyTuwVVwQRQXAqehCknNCFUwQprT0IUp7aOlqmT1ZM7DUhBAlGi6nbrmgIEGRaDIIUS6GLYyUBEIQgQBDICeq6F43P/YxJ7JMNRBARdPtZVmr0mBWk8XVeFv6MikZQqbVIuvYkTXGlScolxznB98VZfHY15LF704KOJVkRdRz5OWuryI5zvJ+0lMZHfOcWZNXSjQIAAAAAAAAAAAAAQBUcAESDPfMRvWVoAAAAAElFTkSuQmCC)}
[data-journal-sticker="heart"]{--journal-sticker-image:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAGgAAABoCAYAAAAdHLWhAAACQElEQVR42u2cMVLDMBBFEw034GJUHIA6DSdJQ80BUnGxnAEqGMaDsS1b2v9X71UwE9D6f620a9k5nQAAAAAAAAAAAAAAAAAAAAAAQItz1MD394/Ppc88vjydR40nxKA1IvQURy2eMIP2CNFCGLV4wgw6UogjhFGLZw3F0Zya/68WT1gGtRZi6+xViyc0gyLE+G9ctXikljgQMyhqts6NrxZPqEHRYkzjUIsntEhQEUOZPUUDe1DmPYjsaa8TGZQ1g8iePnqRQaP0QSBkEMtbv2WODGKJAwxKzINaQJfb9efnt+fX9ONaZdBvkf76Pdu4VgbNidJarKhx2YMoEmAog+Y25tYbdtS4TQ1q9QzYVJReIvUat0a3aqG53dPHIPagrHtQxJP+o2UPGZS9iiOL2utkmUGX23Vzp1/zNyn6ILKorT5FIYjavmVtRnx/rnfzeYQuRSkYMufARlWheV06w4k845E0KNqkpSXRzZwmBikZ5WxMc4MiTMqw53Q1aASjrF/Dz2xUqi+yyGRU73aijHCRznGXkS7WMd4y4kU7xVlGvniH+AoiaMfFiao4hdmqHU9BFO3JIrfERYujlsmSe1CUSIrFimyR0Fss1UpSuorrJZpyLyZfZrcWT71Rpg+iD9Kd5Q73Am0y6GgxXW7UWi1xR4nqdNRhtwftFdftHMqySKgV2fEk17aK2yq26zG7dZm9VnTn58bpgzAoNovc37pIkUFzJmR4JSbNEjc1g/eVROELNgAAAAAAAAAAAKCGLzWC+JnYn1QSAAAAAElFTkSuQmCC)}
[data-journal-sticker="bounce"]{--journal-sticker-image:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAGgAAABoCAYAAAAdHLWhAAADuElEQVR42u2dPW4bMRCFtYRO4PMESJvCQIBUduscIDdIkTZVDiC1SisghVoDuUAukip9UgQCKIHkcnfn55F8DzBgr2QNNR+HP8NZabejKIqiKB9NaA16fvf2b+r66fI6tWSjO0A5p0k60cJGl4Bixx2O5+RzPr683+RACxsaCi3AuX+sNhIsbXQJqNZxWxxoYaPrCEo57s/PXzc/peci2egK0LV3phx3r5wD53q4hY0hIqjkuJrH0Gx0C4giIAKiCIiAKAKiCIiAKAKiCIiAKAIiIIqAqKT2rb+BmvOauNbg28sXApLWp+Pn/78cBV8rEjK0PTyUjNYeS8fRlLJ1eHMmoKVQJGsEUq8VQ0sBHB5QyimWhRuxLTRAbsV5qckdqZomBcujmHFCgIMGBgnU5AkHHUwJlBWkQDjr5iqrermJYLCjKRAOdjQFwsGGFAgHG1IgHGxIwarhI0GCBpS75WMkSJJRFDTgUHK+CC2F+4hDXZDuMSPD0RjqWJMArsDowY4imBNV70M7b/vQQ1zuFNPqdNPbfkmbs7BbswZXJ5RqBTR7sqZ9iYy3WARJw4mva/VkbfsSHUssgrhAKHcC9wiiOl4kUATUrPY9vZl4Mu9lTgw9wkHZwzQbQb9/fL/5++HxSW2jmYokaftNAMo5o+SY++vajrK2LxHFm4e42vV9zjlLn7NkQxhf17Qv5aOu56B7SL0sEppdxaXSNHMft/z1w/OYq7hrCJfG3Jrx3XuylrS/NcXjMsQ9PD4lnZC7XjOkzU3EcaRJ2reSaNG3deJ0bmPqtXGVih41QF6Qlq7yPNqzFJr4bRNexw+IR+YSy2+V+1pGOyO6h1N630tvp1QF1DukrXNczZG4yiouNtZL0lJjAVJzV4TaMnsESBIjxNz/q+6DeoUkXW1UKnJU36iOEklaMskknC6vU5wOahmUddtNUz2tR5NHm82z2afL63Qday0qR1sFo7oPWrNfQgRV2lRKbsZLuTv3r6LMrf+9YJWiJQVoa1vnNqswgA7Hc9Y52rDm7OZ6uNSNA6VMwoQCZ+m4L/mRmDWvWxqGlgzVELk4CUCWk3QN7LkznjV30tVks5uoSVgTYVqpmaXz0xoozQFCWkRIRQbkRpUiIAKiCIhCAVRT8IggyTIqRhAjSLeXokbPsIA8ho2W2hmQ3jxaFHnOPbBzEAoklHbAAEI6Dvf4joYmIggBEhKc3Q7gwC4lj6NwhO8KagaQJShUME0ASkEabcnfxB5EE1Yr+zCKoiiKoqgb/QPBTIKHfdYnkgAAAABJRU5ErkJggg==)}
[data-journal-sticker="wave"]{--journal-sticker-image:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAGgAAABoCAYAAAAdHLWhAAAD9UlEQVR42u2dP24UMRTGZ63tkSiREAfgBmloqelSpqDhBhE1oqCnoaDkCrQ0e4McIIqUEokTQIE2mh3NeDzj9+d79vdJUaLN7vjZPz/7+dmzMwwURVEURVEURVEURVEURVEURVFUyzpIX/D67Zu/c6//+PnrgNwQqHYftCuIDgrd7oN0JW9vrmbf8/n7CQ5SBLsPUpVcquBShb0hRbE7WVZy/N7SoQUBjqfdybKSCJCi2X3UuOjLF6+f/n54vAsT0iLanWp64VwFx5Vcem1PFKUZsSHbXTUH7RkmJD5bq0h2J43hYc//EYY1RLuPQ1B5RoEEpAxjvPgchtPw9eP79gE9PN5lh4OtUdEalL1zwSWc//rw6dvT31NY3tHcsbYnSjbUEhTJiXnuWmNbcrCW7NbUoXbYmatwyXpinDqZA+MV5c0BGNtinfJRmYO2DAslCUuvEPwM4/zbw76qXrA3bTLtpQhgtthrmTB1y2ZHAJOz3QqSy35QRDhekMx3VKOC8QJldiahJTiWkFRdFC1CiwgpEY5cWK6RH0yEgw0pWRneEyRoQDV7/q1AkvSipAGHkmuLFMndexzqknSP6RmOxlCXBgpaid6D7UUwZxLWNspaLx96iFvaRrbaXvYuPyex/aC9PS63W2mxk6lZvkSeTsyDpOGMX9fqydrlS3Qs8x3V3lR7yIRhdg9hNkVA3erYUmUinxhq3oOmkRbCGiYsoOd/Xl38WC80pcsPAaikxy41iFVDWZcv4cXVgErj+5IG2NtIawtN7fKl2qjpOWgKqZUgIWwUN5emyR87Pg1f3l33GSScXTg35v5+dr96nZL3aEqyfKn7iJJ1A8w1wtLrJUPa2kQ89jTJ8sNFcSVeNG0QqYbZGmZLl6/lPcMgfDbb40RpSYfw3pmtiejU7m6wjqIQt8wlwm+Vuxt62yPacnPa1tspVQG1Dqk2OVuyJa4SxY0LayVpKQ1n+rml41lqYXYPkCRGiLXPq66DWoUkfdood8hRfaHaiyfBL1TXII0XspFBWdtumuqJ7k0eNptns8dfnuT5HTjoYFTXQXvWS4igcotKycV4Lnfn/hX9Ft8RJ+Utc4BqbV1brMIAur25WmwcbVhr5S71cKkbB3KZBNjnJ6yN+5Lf9Fhy3dwwtGWohsjFSQCynKRLYK/t8ey5k64kmx3iTMIeD9NKzWydn/ZACQcIKYiQ8gzIhSpFQAREERCFAmjLUS1PeT53jx5ED5JZ4fdqlzsg9CcUe9uZkCqP5kUIz3yFm4NQIKHYAQMIaTsc6bHWUB6EAAntmeOQE7THVrjnI2jCAbIEhQomBKA5SL2F/CHWIJqwoqzDKIqiKIqiLvQPKD6ktcfO7lAAAAAASUVORK5CYII=)}
[data-journal-sticker="love"]{--journal-sticker-image:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAGgAAABoCAYAAAAdHLWhAAACQElEQVR42u2cMVLDMBBFEw034GJUHIA6DSdJQ80BUnGxnAEqGMaDsS1b2v9X71UwE9D6f620a9k5nQAAAAAAAAAAAAAAAAAAAAAAQItz1MD394/Ppc88vjydR40nxKA1IvQURy2eMIP2CNFCGLV4wgw6UogjhFGLZw3F0Zya/68WT1gGtRZi6+xViyc0gyLE+G9ctXikljgQMyhqts6NrxZPqEHRYkzjUIsntEhQEUOZPUUDe1DmPYjsaa8TGZQ1g8iePnqRQaP0QSBkEMtbv2WODGKJAwxKzINaQJfb9efnt+fX9ONaZdBvkf76Pdu4VgbNidJarKhx2YMoEmAog+Y25tYbdtS4TQ1q9QzYVJReIvUat0a3aqG53dPHIPagrHtQxJP+o2UPGZS9iiOL2utkmUGX23Vzp1/zNyn6ILKorT5FIYjavmVtRnx/rnfzeYQuRSkYMufARlWheV06w4k845E0KNqkpSXRzZwmBikZ5WxMc4MiTMqw53Q1aASjrF/Dz2xUqi+yyGRU73aijHCRznGXkS7WMd4y4kU7xVlGvniH+AoiaMfFiao4hdmqHU9BFO3JIrfERYujlsmSe1CUSIrFimyR0Fss1UpSuorrJZpyLyZfZrcWT71Rpg+iD9Kd5Q73Am0y6GgxXW7UWi1xR4nqdNRhtwftFdftHMqySKgV2fEk17aK2yq26zG7dZm9VnTn58bpgzAoNovc37pIkUFzJmR4JSbNEjc1g/eVROELNgAAAAAAAAAAAKCGLzWC+JnYn1QSAAAAAElFTkSuQmCC)}
[data-journal-sticker="sparkle"]{--journal-sticker-image:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAGgAAABoCAYAAAAdHLWhAAAD5UlEQVR42u2dIXNUMRDH9725L1BUFYj7FCc69Qg6lThAIVsU8iQKKqugDtkBUd+puE9RQdUp+AhFhQmdJC8v2c3mJf+/upm72yb7SzabTfqOCIIgCIIgCIIgCIIq0lBrw75//Proe+/1p3dDLTa7AhRyYKpjJWx2B8jlxOOjjffzt3e7SadK2OwSkO3IkANjHGscKmGzS0C5jgyNfk6bmpAGbTg5TvQ5VcKmFqQRcMIy9lKSjUUCkuioL8Qtoe1VziCJkS5lU9JudYCWFNpqCXVqMwgCIADqJbxphjnMIMwgCIAACAIgCIAAKCBTDeasm5m0t1QtTqOyvSq5B2pFdn+kYa1aAHP65g8R3Tjf+33/sggsKVBDCTj2Tp9r9/9sfTP7OzmwfO2WPnkdS8LxdawEnJzvhdpq908iYoxScI6PNk44GjOH6/u+ttt95YY0SsGRyL5y4aTYmROSJSCN3HBSUuQYUFxwYu3Z7UqZ9VyQ2EPcnM64kocScKbs2m2ZC4f76GPgnD2pjXPBMbak4DzN7kJt0NzUFtmoplQEzOvTdbkKgdQsWDyguSFP+m/XpOwQJ3GUHbv2vD37SURE3y5eZX1GquLAEeYWW802jn/6eu5naheOGwAI6hKQvab41peYz9Su1ZJHV4zTlwoGIa4XQBJH2XNS36nsLCZ7u746+Fd74+oHVyUBM4jch3ClN8pNrkFmjXFtRmM3qKEqxu3dTr3CwHZEq1lRcIWzWDC+MJpT0ea8/cMOSBsS9xo390yI+44C2xokff3o+uqgOBwbzNw1icsfrEmCVEZn7HEVNFPtTPVL4mKjyKiXeECFbScn3OXCcfVH8uqVSJptNzJ1NoUW6VQn58xAX6iTvhcnum5wPNAoZgaGZhTnOU9osC3uZukUqLmbR86QxAlIOjkqdks/BhJ3et7Cs3uKVxJqPfuvVajFARAEQAAEARCkC0jy5LXVFBszCDMIWhSgUmGupaf/qs0gKUgSdjUvkBQHVGoESpSUNJ6drTKDpE9eW3qwudqT57/82D4e7p6zjPiWfxpg1IJDRLTfPGTHeft7+80Du80uf1zDADKyZ1LM6Hc53gYjYfP8ZDt0Cyjk1Ck9BWP0635PFx8uh5TTXJ9NDVCqa1Do/RCskAMNHCKiF+tDNptakFTj6xSkFPngcKsUJNVSD3cnS8GRGlzVATKQckGdn2wHA6c1VfPvJzakmNGplVV1s1Hl1tnn9/9BxRpUuSRDXsnZ2/R5kIQjS4fWFTUu49DcrEtrzWseUGoSUksi0g2gpWaAuJMAQBAAARAEQBAAQRAEQRAEQRAEQRAEQZCi/gKg6lYVIP8CyQAAAABJRU5ErkJggg==)}
[data-journal-sticker="dance"]{--journal-sticker-image:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAGgAAABoCAYAAAAdHLWhAAADvklEQVR42u2cPW7cMBCFJXp7H8SHSOs6nYHUe4tUW+YGqRfIFdzmEDlIDhAk1Qa0QFGkND9vqPcAA8ZiV9Tw45AzQ0rTRFEURVEURVEURVEURVFUWL29fvpLm2WUCAnb1kRPwrYxWRgwKigLu1QBff/6ZVhvyu3J7QznQSNCWoOjYV+yMGgkSFaeYwqoBCkiKGs4poAeRkX1Jg845oCiTnlecNwARYGUT8VL7x8eEDokT6+BAYQaPOyBowUxIYxWpODhqOdI3/vFwjN6fnO93f8b+uP95yzdEa3X9JzWVAEdHUElSJKjsnStZRsocFQ9SBKS5Jz/uC6650ACKnWedKeVrpW3m/+PAOuCCsayc/K2SrA8QV2QwCCM2BIsT1CzVpBQMwYRjNRAut7u1UgRPg9azvHocEr3ubZWauRCyRNONPVACrUGRQdTgnS93U3WpkQ42N6UCAcbkloUFylK08jjpCI501M9oyrsGnQGONq2JsLRsVkqFxIFdManGrSV6D3Ytidp7zkznCUkiRklTdT4Uxy9R8+LYHZUvTftvNuHnuLWyiRWFWPv9ms6XI44euCiVhG2qBZrtp8D3lv6EfMgaTj551ojWbt9iYEl5kEMEOqDwN2DqIGDBIqAwuoykjEj7uCmEeGg5DBhAf3+9efDn3WiKd1+CEAtI3atQ6w6yrp9CS8+DKg1vm/pgL2dtJVoarcv1UdDr0FLSKMECWGjuFKZZg3K47vfPr+dM0h4uHBtzn1+edq8Tst3NCXZ/tESj8sU9/zyVOyEtc9bprSthTj3NMn2w0VxLV607BCpjukNs6Xb1/KeaRI++uvxMG7LgPDemT0S0bk8YWfVMUhg9sKaNW72bHtEvY9I9kBSBTQ6pKPF2ZYtcZUoLm9slKKlNJzl79aOZ6mF2WeAJDFDbP1eNQ8aFZL0aaPaIUf1RPUsngSfqG5ByhPZyKCs79201BPdmzzu2byanb+bDeFlRahgVPOgPfkSIqhaUimZjNdqd7N3J0i/sE/TW0qAjt7rVrIKAyh/y6I1rK1210a41IMDtUrCjAKnd96XfCVmy3Vr01DPVA1Ri5MAZLlIt8De2uPZ8yRdSzU7xJmEPR6mVZrpXZ/2QAkHCCmIkPIMyESVIiACogiIQgHUc1TLU5LHqOhB9CDdUYrqPacF5DFtRLrPhGQ8mhd5rj2waxAKJJT7gAGEtB0u8Y6dIT0IARISnGkC2LAryWMrvHef5tSALEGhggkBqATpbCF/iBxEE1aUPIyiKIqiKOqD/gEucKLlUTSZQQAAAABJRU5ErkJggg==)}
[data-journal-sticker="sleep"]{--journal-sticker-image:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAGgAAABoCAYAAAAdHLWhAAACZElEQVR42u2cO3LCMBBAJY+vkkOkCV2GmRwgQ0mdMnWq1JTUlEwOwEyGLjQ5RA4DlTMO4SNha7UrvdcCtqXn/SB/nAMAAAAAAACAOLar3X672u1rHHurXUyK7T3OHzyCFMmxHH2thYMccsZbT42t9ugZMx1ZSm0dTenNhWU5KgWVMKlEUEWiGwcIIr0RQcWKJsUhCBCEIEAQIAhBA+m3xLVeoKsigkoSTYpDEGmOCCpYdMPkImgwt952VYJotYJSrEJbvL9O7VL8bDr5ncj587tzzrnVx9tN2+p+n1J+cYL6AqS4Jnr9+eWrFRQjZHZ/l+w41t8/4d9VIMznkJJSQCqBuWR5CTGahcQKkxblU4mxLCVElpSoBjkRY+yNS6rJaVIOonRJJgXFdEkl1CQzgvo5uVRJOWoQXVxNXVxfzmK5ca8vT+bq1Lno74/nkqT+yTmGzGRt9mK5+fPZOVmaVxIujeHc5J/q7oaI8qmi5xoxwqSIOe4YQUNEtVonI4XAEAFjNkv/avF0so+V5HNEj3VCatGlqIqRxF09Eo3HgBqEoAySYpaJEJSJUEkIUp7qEKQcBCmvRQgiggBBCAIEAYIQBAiyTuwVVwQRQXAqehCknNCFUwQprT0IUp7aOlqmT1ZM7DUhBAlGi6nbrmgIEGRaDIIUS6GLYyUBEIQgQBDICeq6F43P/YxJ7JMNRBARdPtZVmr0mBWk8XVeFv6MikZQqbVIuvYkTXGlScolxznB98VZfHY15LF704KOJVkRdRz5OWuryI5zvJ+0lMZHfOcWZNXSjQIAAAAAAAAAAAAAQBUcAESDPfMRvWVoAAAAAElFTkSuQmCC)}
 `);document.head.append(compactStyle);
 const community=document.getElementById('sevenBeatitudes'),communityNav=document.getElementById('sevenBeatitudesNav');
 if(community&&communityNav){
  const feed=document.getElementById('sevenBeatitudesFeed'),topic=document.getElementById('sevenBeatitudesTopic'),status=document.getElementById('sevenBeatitudesStatus'),more=document.getElementById('sevenBeatitudesMore');
  let communityEpoch=0,pageNumber=1,communityIdentity='',loading=false,learningCommunityOwner='';
  const learningNav=node('div','','blessing-community-navigation');learningNav.hidden=true;community.prepend(learningNav);
  function setLearningContext(fromLearning){
   const owner=fromLearning&&eligible()?qaIdentity():'';
   if(owner!==learningCommunityOwner){
    learningCommunityOwner=owner;
    learningNav.replaceChildren();
    if(owner)learningNav.append(blessingTabs('community',next=>next()));
   }
   learningNav.hidden=!owner;
   community.querySelector('.admin-community-tabs')?.classList.toggle('hidden',!!owner);
  }
  const seenPosts=new Set(),readings=[];
  const style=node('style',`
   #sevenBeatitudesFeed .diary-feed-post{margin:0;min-width:0;overflow-wrap:anywhere}
   #sevenBeatitudesFeed .journal-shared-text{color:#24262f}
   #sevenBeatitudesFeed .journal-shared-text p+p{margin-top:.65em}
   #sevenBeatitudesFeed .journal-card-disclosure{margin-top:6px;border-top:1px solid #e2deea}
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
  const resetDate=b('전체 보기',()=>{dateFilter.value='';dateFilter.focus();loadCommunity()});
  resetDate.hidden=true;
  dateFilter.addEventListener('change',()=>loadCommunity());
  const soundtrack=journalFeedMusic(feed,b,()=>currentStudioView==='sevenBeatitudes'&&!community.classList.contains('hidden'),journalSoundPreferences(qaIdentity));
  const sound=node('div','','journal-sound');sound.hidden=true;sound.append(soundtrack.toggle,soundtrack.volume);
  let feedMode='list';
  const feedModes=node('div','','journal-modes');feedModes.setAttribute('role','group');feedModes.setAttribute('aria-label','일기 보기 방식');
  for(const [id,name] of journalViewModes){
   const button=b(name,()=>{feedMode=id;paintFeedMode()});button.dataset.mode=id;feedModes.append(button);
  }
  function paintFeedMode(){
   closeActions();
   for(const button of feedModes.children)button.setAttribute('aria-pressed',String(button.dataset.mode===feedMode));
   feed.classList.toggle('journal-gallery',feedMode==='gallery');
   for(const {card,expand} of readings)if(card.isConnected)expand.showWhole?.(feedMode==='gallery');
  }
  const editTopic=b('',()=>window.openDiaryTopics(dateFilter.value||seoulDayKey()));
  editTopic.dataset.studyIcon='edit';editTopic.hidden=true;
  editTopic.title='일기 주제 관리';editTopic.setAttribute('aria-label',editTopic.title);
  filters.replaceChildren(dateField.wrapper,resetDate,editTopic,sound,feedModes);
  const clearFeed=()=>{closeActions();if(typeof disposeInlineStudy==='function')disposeInlineStudy(feed);soundtrack.clear();sound.hidden=true;communityEpoch++;loading=false;pageNumber=1;seenPosts.clear();readings.length=0;feed.replaceChildren();topic.replaceChildren();topic.hidden=true;reports.replaceChildren();reports.hidden=true;more.hidden=true;status.textContent=''};
  function syncCommunity(){const id=qaIdentity();editTopic.hidden=!topicManager?.sync();if(id!==communityIdentity){clearFeed();communityIdentity=id}if(learningCommunityOwner&&(!eligible()||learningCommunityOwner!==id))setLearningContext(false)}
  function reactionIcon(path){
   const ns='http://www.w3.org/2000/svg',icon=document.createElementNS(ns,'svg'),shape=document.createElementNS(ns,'path');
   icon.setAttribute('viewBox','0 0 24 24');icon.setAttribute('aria-hidden','true');icon.setAttribute('focusable','false');
   shape.setAttribute('d',path);icon.append(shape);return icon;
  }
  const reactionPaths={
   like:'M12 20S4 15.2 4 9.4A4.4 4.4 0 0 1 12 6.9a4.4 4.4 0 0 1 8 2.5C20 15.2 12 20 12 20Z',
   comment:'M20 11.5a7.5 7.5 0 0 1-8 7.4 8.6 8.6 0 0 1-3.3-.6L4.5 20l1.3-3.8A7.2 7.2 0 0 1 4 11.5C4 7.4 7.6 4 12 4s8 3.4 8 7.5Z'
  };
  // Likes and comments are the only actions below an entry. Comments load when opened.
  function addReactions(card,item){
   const owner=qaIdentity(),active=()=>card.isConnected&&currentStudioView==='sevenBeatitudes'&&owner===qaIdentity();
   const row=node('div','','diary-feed-reactions'),section=node('div','','diary-comments'),list=node('div'),message=node('p','','tiny');
   message.setAttribute('role','status');section.id='favbread-comments-'+(++actionsId);section.hidden=true;
   let likes=item.likes||0,liked=!!item.liked,total=item.comments||0,liking=false,busy=false,loaded=false;
   const like=b('',async()=>{
    if(liking||!active())return;
    liking=true;like.disabled=true;
    try{
     const result=await studioJsonRequest('diary/community/like',{post:item.post_key,liked:!liked},undefined,{failureMessage:'좋아요를 저장하지 못했습니다.'});
     if(!active())return;
     liked=result.liked;likes=result.likes;message.textContent='';paint();
    }catch(err){if(active())message.textContent=err.message}
    finally{liking=false;like.disabled=!canParticipate(owner)}
   },'diary-feed-reaction');
   const comment=b('',()=>{
    section.hidden=!section.hidden;comment.setAttribute('aria-expanded',String(!section.hidden));
    if(!section.hidden&&!loaded)requestComments();
   },'diary-feed-reaction');
   comment.setAttribute('aria-expanded','false');comment.setAttribute('aria-controls',section.id);
   like.disabled=!canParticipate(owner);
   const likeCount=node('span'),commentCount=node('span');
   like.append(reactionIcon(reactionPaths.like),likeCount);comment.append(reactionIcon(reactionPaths.comment),commentCount);
   function paint(){
    likeCount.textContent=likes;commentCount.textContent=total;
    like.setAttribute('aria-pressed',String(liked));
    like.setAttribute('aria-label',(liked?'좋아요 취소':'좋아요')+' · '+likes);comment.setAttribute('aria-label','댓글 · '+total);
   }
   paint();row.append(like,comment);
   const input=node('textarea');input.rows=1;input.maxLength=1000;input.setAttribute('aria-label','댓글 작성');
   const send=b('댓글 등록',()=>{if(!input.value.trim()||busy)return;requestComments({action:'add',text:input.value})});
   section.append(list);
   if(canParticipate(owner)){const composer=node('div','','diary-comment-composer');composer.append(input,send);section.append(composer)}
   card.append(row,message,section);
   function render(comments){
    list.replaceChildren();
    for(const comment of comments){
     const entry=node('div','','learning-feedback diary-comment-row'),actions=node('div','','board-actions diary-comment-actions');
     const copy=node('div','','diary-comment-copy');copy.append(node('strong',comment.display_name,'diary-comment-author'),node('p',comment.text));entry.append(copy);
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
  async function loadCommunity(append=false){
   syncCommunity();if(!append)clearFeed();if(loading||currentStudioView!=='sevenBeatitudes')return;
   if(!append){dateField.sync();resetDate.hidden=!dateFilter.value;soundtrack.restore()}
   const token=++communityEpoch,identity=qaIdentity();loading=true;more.disabled=true;status.textContent='불러오는 중…';
   try{
    const data=await studioJsonRequest('diary/community?page='+pageNumber+(dateFilter.value?'&day='+encodeURIComponent(dateFilter.value):''),undefined,undefined,{noStore:true,failureMessage:'게시판을 불러오지 못했습니다.'});
    if(token!==communityEpoch||identity!==qaIdentity()||currentStudioView!=='sevenBeatitudes')return;
    if(!append){showTopic(data.topic);void loadReports(token)}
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
     if(/^\/api\/diary\/community\/photo\?post=[0-9a-f]{64}$/.test(item.author_photo||'')){
      const photo=node('img','','diary-feed-photo');photo.src=item.author_photo;photo.alt='';photo.width=photo.height=24;photo.loading='lazy';
      photo.onerror=()=>photo.remove();byline.append(photo);
     }
     byline.append(node('strong',name));
     if(identity.startsWith('student:')&&!item.can_delete&&!item.studio_author&&window.studioFriends)
      window.studioFriends.author(byline,item.post_key,name);
     const date=node('time',item.day,'diary-feed-date');date.dateTime=item.day;
     written.append(byline,date);author.append(written);
     if(item.visibility==='member_only')written.append(node('span',visibilityLabel(item.visibility),'diary-feed-visibility'));
     // The mood sits on the name's line, just left of ⋮.
     const mood=journalMoodBadge(item.card_design?.mood);
     if(mood)author.append(mood);
     heading.append(author,headingTitle);
     const body=node('div','','journal-card-body diary-feed-body'),tools=node('div','','diary-feed-tools'),main=node('div','','diary-feed-main');
     main.append(body);card.append(heading,main);
     renderSharedEntry(body,item);
     const reading=body.querySelector('.journal-shared-text'),study=[];
     let postStudy;
     const expandReading=typeof expandableStudyText==='function'?expandableStudyText(reading,body,{close:()=>postStudy?.closePractice(),card}):()=>{};
     readings.push({card,expand:expandReading});
     if(feedMode==='gallery')expandReading.showWhole?.(true);
     if(item.visibility!=='member_only'&&reading&&typeof notebookSelectionTools==='function'&&typeof canUseVocabulary==='function'&&canUseVocabulary()){
      const host=node('div');
      main.append(notebookSelectionTools([reading],{source_kind:'community'},{bookmarkHost:host,wholePost:String(item.corrected||'').trim()}));
      const scrap=host.firstElementChild;
      if(scrap){scrap.append(node('span','스크랩'));study.push(scrap)}
     }
     if(reading&&String(item.corrected||'').trim()&&typeof passagePractice==='function'&&(canUseVocabulary()||qaIdentity()==='teacher')){
      postStudy=passagePractice(headingTitle.textContent,[reading],{prepare:expandReading});main.append(postStudy);
      const launcher=postStudy.querySelector('.study-shadow-toggle,.study-practice-toggle');
      if(launcher)study.push(launcher);
     }
     const decorations=body.querySelector(':scope > .journal-decoration-toggle');
     if(decorations)study.push(decorations);
     const feedback=node('p','','community-delete-error');feedback.setAttribute('role','alert');
     const options=publicPostActions(card,item,feedback,study);
     if(options){heading.append(options);body.append(feedback)}
     // A song is part of the entry, so it follows the writing.
     soundtrack.add(card,item.music,tools);
     if(tools.childElementCount)body.append(tools);
     addReactions(main,item);
     // The fold arrow shares the reactions' row, in the card's bottom right corner.
     const arrow=body.querySelector(':scope > .study-text-expand');
     if(arrow)main.querySelector('.diary-feed-reactions').append(arrow);feed.append(card);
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
  new MutationObserver(()=>{if(community.classList.contains('hidden'))clearFeed()}).observe(community,{attributes:true,attributeFilter:['class','hidden']});
  function openLatest(){
   dateFilter.value='';
   view('sevenBeatitudes',false,{blessingFromLearning:true});
  }
  window.studioSevenBeatitudes={load:loadCommunity,sync:syncCommunity,setLearningContext,openLatest};
 }
 sync();
})();
