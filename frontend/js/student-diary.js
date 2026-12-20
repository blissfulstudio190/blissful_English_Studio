/* Private student diary: reuse the existing speech, recording and feedback tools. */
(function(){
 const journalTitles=Object.freeze({diary:'My Blessings',archive:'7 Days of Beatitudes',community:'Favbread'});
 const entry=document.createElement('button');
 entry.type='button';entry.className='secondary compact-action hidden';entry.hidden=true;entry.textContent='My Journal';
 const reader=document.getElementById('studentReaderOpen');
 if(!reader)return;
 const journeyTab=document.getElementById('journeyTab'),lessonTabs=document.getElementById('myLessonTabs');
 if(journeyTab&&lessonTabs){
  entry.id='todayBlessingOpen';entry.className='hidden';entry.setAttribute('aria-controls','studentJournalPage');
  const art=document.createElementNS('http://www.w3.org/2000/svg','svg');art.setAttribute('viewBox','0 0 24 24');art.setAttribute('aria-hidden','true');art.setAttribute('fill','none');art.setAttribute('stroke','currentColor');art.setAttribute('stroke-width','1.6');art.setAttribute('stroke-linecap','round');art.setAttribute('stroke-linejoin','round');
  const sprout=document.createElementNS('http://www.w3.org/2000/svg','path');sprout.setAttribute('d','M12 21V11M12 14C5 14 3 10 3 5c6 0 9 3 9 9Zm0-3c0-5 3-8 9-8 0 5-3 8-9 8Z');art.append(sprout);
  const label=document.createElement('span');label.textContent='My Journal';entry.replaceChildren(art,label);
  journeyTab.after(entry);
 }else reader.after(entry);
 const canParticipate=id=>id==='teacher'||id.startsWith('student:');
 const isTeacher=()=>qaIdentity()==='teacher';
 const eligible=()=>!local&&canParticipate(qaIdentity())&&!student?.guest_trial&&!config.review;
 const visibilityLabels=Object.freeze({private:'나만 보기',member_only:'회원만 공개',public:'전체 공개'});
 // Older direct shares retain their real audience until the owner changes it.
 const visibilityLabel=value=>visibilityLabels[value]||visibilityLabels.private;
 const returnLabel=()=>isTeacher()?'일정으로 돌아가기':'My Learning으로 돌아가기';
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
 const node=(tag,text='',cls='')=>{const el=document.createElement(tag);el.textContent=text;if(cls)el.className=cls;return el};
 function journalCaptionedHeading(title,caption){
  const heading=node('h3',title);
  if(!caption)return heading;
  const row=node('div','','studio-heading-caption');
  row.append(heading,node('p',caption,'tiny'));
  return row;
 }
 const b=(text,fn,cls='secondary')=>{const el=node('button',text,cls);el.type='button';el.onclick=fn;return el};
 function stop(){rememberCursor();rememberCursor=()=>{};window.CSS?.highlights?.delete('journal-correction');practiceHeaderObserver?.disconnect();practiceHeaderObserver=null;dialog.onkeydown=null;dialog.classList.remove('writing-focus','practice-focus');cancelAutosave();cancelAutosave=()=>{};leaveEditor=null;if(typeof disposeInlineStudy==='function')disposeInlineStudy(dialog);window.speechSynthesis?.cancel();for(const audio of dialog.querySelectorAll('audio')){audio.pause();audio.removeAttribute('src');audio.load()}}
 function clear(){epoch++;stop();dialog.replaceChildren();items=[];aiAvailable=false;dirty=false}
 function activePage(){return currentStudioView==='studentJournalPage'&&!dialog.classList.contains('hidden')}
 function current(e){return e===epoch&&activePage()&&eligible()&&identity===qaIdentity()}
 async function call(data){return studioJsonRequest('student/diary',data,undefined,{noStore:true,failureMessage:'일기를 불러오지 못했습니다.'})}
 function sync(){const valid=eligible();if(cursorOwner&&cursorOwner!==qaIdentity()){journalCursors.clear();cursorOwner=''}entry.hidden=!valid||isTeacher();entry.classList.toggle('hidden',!valid||isTeacher());if(journeyTab&&lessonTabs)lessonTabs.classList.toggle('has-blessing-shortcut',valid&&!isTeacher());if(identity&&(!valid||identity!==qaIdentity()||!activePage())){clear();identity='';dialog.classList.add('hidden')}}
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
 async function openPage(pane='diary'){if(!eligible()||!activePage()||identity===qaIdentity())return;clear();identity=qaIdentity();if(cursorOwner!==identity){journalCursors.clear();cursorOwner=identity}const e=epoch;dialog.append(node('p','불러오는 중…'));try{const data=await call();if(!current(e))return;items=data.items;today=data.today;aiAvailable=data.ai_enabled===true;if(typeof pane==='string'&&(pane.startsWith('entry:')||pane.startsWith('community-entry:')||pane.startsWith('resume-entry:'))){const fromCommunity=pane.startsWith('community-entry:'),key=pane.slice(pane.indexOf(':')+1);const found=items.find(r=>entryKey(r)===key);if(found)editor(found.day,entryKey(found),fromCommunity,pane.startsWith('resume-entry:'));else journal()}else if(pane==='archive')journal();else if(pane==='new')newJournal();else if(pane==='resume'){const recent=items.slice().sort((a,b)=>String(b.updated||b.day).localeCompare(String(a.updated||a.day)))[0];editor(recent?.day||today,recent?entryKey(recent):undefined)}else editor(today)}catch(err){if(current(e)){dialog.replaceChildren(node('p',err.message),b(returnLabel(),closePage))}}}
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
  const root=node('div','','diary-illustrated-editor'),toolbar=node('div','','board-actions'),file=node('input'),preview=node('div'),tail=node('textarea'),message=node('p','','tiny');
  tail.rows=3;tail.maxLength=input.maxLength;tail.setAttribute('aria-label','사진 아래 글');tail.placeholder='이어서 글을 써 보세요…';tail.hidden=true;
  file.type='file';file.accept='image/jpeg,image/png,image/webp';file.hidden=true;
  let value,source='',generation=0,anchor=0,disabled=false;
  const choose=b('사진 삽입',()=>{anchor=input.selectionStart??input.value.length;file.click()});
  const remove=b('사진 삭제',()=>{generation++;input.value=text();tail.value='';value='';source='';file.value='';message.textContent='';paint();onChange()});
  function text(){return source?[input.value,tail.value].filter(t=>t.length).join('\n'):input.value}
  function position(){return source?(input.value?input.value.split('\n').length:0):-1}
  function paint(){preview.replaceChildren();appendPicture(preview,source);preview.hidden=!source;tail.hidden=!source;remove.hidden=!source;choose.textContent=source?'사진 교체':'사진 삽입'}
  function reset(src,pos){generation++;value=undefined;source=src||'';tail.value='';file.value='';message.textContent='';if(source){const lines=input.value.split('\n'),i=pos>=0?Math.min(pos,lines.length):lines.length;input.value=lines.slice(0,i).join('\n');tail.value=lines.slice(i).join('\n')}paint()}
  file.onchange=()=>{const f=file.files?.[0];file.value='';if(!f)return;const token=++generation;if(f.size>2*1024*1024||!['image/jpeg','image/png','image/webp'].includes(f.type)){message.textContent='JPG, PNG, WebP 사진을 2MB 이하로 첨부해 주세요.';return}const reader=new FileReader();reader.onload=()=>{if(token!==generation||!active()||disabled)return;if(!source){const whole=input.value;input.value=whole.slice(0,anchor).replace(/\n$/,'');tail.value=whole.slice(anchor).replace(/^\n/,'')}source=String(reader.result);value=source.split(',')[1];message.textContent='';paint();onChange();tail.focus()};reader.onerror=()=>{if(active())message.textContent='사진을 읽지 못했어요.'};reader.readAsDataURL(f)};
  tail.oninput=()=>onChange();toolbar.append(choose,remove,file);root.append(input,preview,tail,toolbar,message);reset(initial,initialPosition);
  return {root,get value(){return value},get position(){return position()},get text(){return text()},get hasImage(){return !!source},acknowledge(sent){if(value===sent)value=undefined},reset,disable(flag){disabled=flag;file.disabled=choose.disabled=remove.disabled=tail.disabled=flag;if(flag)generation++}};
 }
 function diaryRichPicture(input,row,onChange,active){
  const root=node('div','','diary-illustrated-editor diary-rich-wrap'),bar=node('div','','diary-rich-toolbar'),file=node('input'),preview=node('div'),message=node('p','','tiny');
  const front=node('div','','diary-rich-editor'),tail=node('div','','diary-rich-editor diary-rich-tail');
  for(const [ed,label] of [[front,'영어 일기'],[tail,'사진 아래 글']]){ed.contentEditable='true';ed.spellcheck=true;ed.lang='en';ed.setAttribute('role','textbox');ed.setAttribute('aria-multiline','true');ed.setAttribute('aria-label',label);}
  input.hidden=true;input.removeAttribute('aria-label');file.type='file';file.accept='image/jpeg,image/png,image/webp';file.hidden=true;
  let source=row?.image_url||'',value,generation=0,disabled=false;const selection=richSelection([front,tail],()=>!disabled&&active());
  const safe=html=>sanitizedRichHtml(html,true,true);
  const original=journalOriginalParts(row);
  let legacy=!!original.tail;
  fillJournalPart(front,original.front);
  if(legacy)fillJournalPart(tail,original.tail);
  function plain(ed){
   // Absolute elements introduce artificial line breaks in Chromium innerText.
   const floating=ed.querySelector(journalDecorSelector);
   if(floating)ed.classList.add('journal-measure-text');
   try{return ed.innerText.replace(/\r/g,'').replace(/\u00a0/g,' ')}
   finally{if(floating)ed.classList.remove('journal-measure-text')}
  }
  function text(){return source?[plain(front),plain(tail)].filter(t=>t.length).join('\n'):plain(front)}
  function format(){return source&&!legacy?['',safe(front.innerHTML)]:[safe(front.innerHTML),legacy?safe(tail.innerHTML):'']}
  let acknowledged=JSON.stringify(format());
  const saveSelection=selection.save;
  function sync(){input.value=text();onChange()}
  function command(cmd,val){if(!selection.restore())return;document.execCommand(cmd,false,val);saveSelection();sync()}
  for(const ed of [front,tail]){
   for(const event of ['focus','keyup','mouseup','touchend','blur'])ed.addEventListener(event,()=>{selection.select(ed);saveSelection()});
   ed.addEventListener('input',()=>{selection.select(ed);saveSelection();sync()});
   ed.addEventListener('paste',e=>{e.preventDefault();document.execCommand('insertText',false,e.clipboardData.getData('text/plain'));sync()});
   ed.addEventListener('drop',e=>e.preventDefault());
  }
  function tool(label,aria,fn){const btn=b(label,fn);btn.title=aria;btn.setAttribute('aria-label',aria);btn.onmousedown=e=>{saveSelection();e.preventDefault()};bar.append(btn);return btn}
  const fontGroup=node('div','','study-tool-group');bar.append(fontGroup);const font=node('select');font.setAttribute('aria-label','글꼴');font.title='글꼴';for(const name of richFonts.slice(0,7))font.add(new Option(name,name));font.value='Georgia';font.onmousedown=saveSelection;font.onchange=()=>command('fontName',font.value);fontGroup.append(font);
  const size=node('select');size.setAttribute('aria-label','글자 크기');size.title='글자 크기';size.add(new Option('기본 18px','default'));size.options[0].disabled=true;richSizes.forEach((n,i)=>size.add(new Option(n+'px',String(i+1))));size.value='default';size.onmousedown=saveSelection;size.onchange=()=>{if(size.value!=='default')command('fontSize',size.value)};fontGroup.append(size);
  const formatGroup=node('div','','study-tool-group');bar.append(formatGroup);
  formatGroup.append(tool('B','굵게',()=>command('bold')),tool('I','기울임',()=>command('italic')),tool('U','밑줄',()=>command('underline')));
  const [boldButton,italicButton,underlineButton]=formatGroup.children;boldButton.style.fontWeight='bold';italicButton.style.fontStyle='italic';underlineButton.style.textDecoration='underline';
  for(const [label,cmd,initial] of [['글자색','foreColor','#332b3e'],['형광펜','hiliteColor','#fff1a8']]){
   const wrap=node('label','','diary-color-tool'),color=node('input');wrap.title=label;color.type='color';color.value=initial;color.setAttribute('aria-label',label);color.onmousedown=saveSelection;color.onchange=()=>command(cmd,color.value);
   const apply=tool(cmd==='foreColor'?'A':'▰',label+' 적용',()=>command(cmd,color.value));wrap.append(apply,color);bar.append(wrap);
  }
  const undoGroup=node('div','','study-tool-group diary-undo-group');undoGroup.append(tool('↶','실행 취소',()=>command('undo')),tool('↷','다시 실행',()=>command('redo')));bar.append(undoGroup);
  let inlineUpload=false,selectedMedia=null;
  const choose=b('사진',()=>{saveSelection();inlineUpload=true;file.click()}),media=node('div','','journal-photo');
  choose.onmousedown=saveSelection;
  const decor=node('div','','journal-sticker-panel');
  const picker=journalDecorationPicker(node,b,decor,saveSelection);
  const categories=node('div','','journal-sticker-categories'),stickerGrid=node('div','','journal-sticker-grid');
  function insertAtom(element){
   if(disabled||!active()||!selection.restore())return false;
   const range=getSelection()?.getRangeAt(0);if(!range)return false;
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
     if(insertAtom(mark)){picker.close();message.textContent='';selectMedia(mark)}
    },'secondary journal-sticker-choice');
    button.setAttribute('aria-label',label);button.onmousedown=e=>e.preventDefault();
    const art=node('span');art.dataset.journalSticker=id;art.setAttribute('aria-hidden','true');button.append(art,node('span',label));stickerGrid.append(button);
   }
  }
  for(const [key,label] of [['static','일반'],['motion','움직임']]){
   const button=b(label,()=>showPack(key));button.dataset.pack=key;button.onmousedown=e=>e.preventDefault();categories.append(button);
  }
  decor.append(categories,stickerGrid);showPack('static');
  const mediaActions=node('div','','journal-inline-media-actions');mediaActions.hidden=true;
  const positions=node('div','','journal-inline-positions');
  const sizing=node('div','','journal-media-pair'),rotation=node('div','','journal-media-pair'),layers=node('div','','journal-media-pair');
  sizing.append(node('span','크기'));
  const handle=node('span','','journal-sticker-resize');
  handle.setAttribute('aria-hidden','true');handle.title='드래그해서 스티커 크기 조절';
  function canEditMedia(){return !disabled&&active()&&!root.classList.contains('journal-reading-mode')}
  function editMedia(fn){
   return ()=>{
    if(!selectedMedia||!canEditMedia())return;
    const mark=selectedMedia,ed=mark.closest('.diary-rich-editor');
    if(!ed)return;
    fn(mark,ed);
    selectMedia(mark.isConnected?mark:null);sync();
   };
  }
  function adjustment(group,icon,label,fn){
   const button=b(icon,editMedia(fn));
   button.title=label;button.setAttribute('aria-label',label);group.append(button);
   return button;
  }
  function placeAtCenter(mark,ed,g){
   placeJournalDecoration(mark,ed,...journalDecorationCenter(mark,ed),g);
  }
  function resize(step){
   return (mark,ed)=>{
    if(mark.dataset.journalSticker)return resizeJournalSticker(mark,ed,mark.offsetWidth+step*12);
    const g=journalDecorationGeometry(mark,ed);
    placeAtCenter(mark,ed,{...g,size:Math.max(50,Math.min(900,g.size+step*60))});
   };
  }
  const smaller=adjustment(sizing,'−','장식 축소',resize(-1)),larger=adjustment(sizing,'+','장식 확대',resize(1));
  for(const [icon,label,turn] of [['↶','왼쪽으로 회전',-15],['↷','오른쪽으로 회전',15]]){
   adjustment(rotation,icon,label,(mark,ed)=>{
    const g=journalDecorationGeometry(mark,ed);
    placeAtCenter(mark,ed,{...g,angle:g.angle+turn});
   });
  }
  adjustment(layers,'⇧','맨 앞으로',(mark,ed)=>reorderJournalDecoration(mark,ed,true));
  adjustment(layers,'⇩','맨 뒤로',(mark,ed)=>reorderJournalDecoration(mark,ed,false));
  function useInlineLayout(mark,ed){
   const pixels=mark.offsetWidth;
   clearJournalPlacement(mark);
   if(mark.dataset.journalSticker)resizeJournalSticker(mark,ed,pixels);
  }
  const inline=b('본문 배치',editMedia(useInlineLayout));
  const float=b('자유 배치',editMedia((mark,ed)=>placeAtCenter(mark,ed,journalDecorationGeometry(mark,ed))));
  function refreshStickerControls(){
   if(!selectedMedia?.dataset.journalSticker||!selectedMedia.offsetWidth)return;
   smaller.disabled=selectedMedia.offsetWidth<=journalStickerMin;
   larger.disabled=selectedMedia.offsetWidth>=journalStickerMax;
   positionStickerHandle(selectedMedia,selectedMedia.closest('.diary-rich-editor'),handle);
  }
  const stickerObserver=new ResizeObserver(refreshStickerControls);
  function selectMedia(item){
   if(item&&!canEditMedia())return;
   if(item!==selectedMedia){
    selectedMedia?.removeAttribute('data-journal-selected');
    stickerObserver.disconnect();handle.remove();
   }
   selectedMedia=item;mediaActions.hidden=!item;
   inline.hidden=!item?.dataset.journalPlacement;
   float.hidden=!item||!!item.dataset.journalPlacement;
   positions.hidden=!item?.hasAttribute('data-journal-photo');
   if(!item)return;
   item.setAttribute('data-journal-selected','true');
   if(item.dataset.journalSticker){
    if(handle.parentNode!==item){
     item.append(handle);
     stickerObserver.observe(item);
     stickerObserver.observe(item.closest('.diary-rich-editor'));
    }
    refreshStickerControls();
   }else{
    const g=journalDecorationGeometry(item,item.closest('.diary-rich-editor'));
    smaller.disabled=g.size<=50;larger.disabled=g.size>=900;
    for(const button of positions.children)button.setAttribute('aria-pressed',String(!item.dataset.journalPlacement&&button.dataset.layout===item.dataset.journalPhoto));
   }
  }
  for(const [layout,label] of [['left','왼쪽'],['wide','전체 너비'],['right','오른쪽']]){
   const button=b(label,editMedia(mark=>{clearJournalPlacement(mark);mark.dataset.journalPhoto=layout}));
   button.dataset.layout=layout;positions.append(button);
  }
  const removeInline=b('×',editMedia(mark=>mark.remove()));
  removeInline.title='선택 항목 삭제';removeInline.setAttribute('aria-label','선택 항목 삭제');
  mediaActions.append(positions,sizing,float,inline,rotation,layers,removeInline);
  for(const ed of [front,tail]){
   for(const item of ed.querySelectorAll(journalDecorSelector)){item.tabIndex=0;item.contentEditable='false';item.draggable=false}
   bindJournalDecorationDrag(ed,{enabled:canEditMedia,select:selectMedia,change:sync});
   ed.addEventListener('click',e=>selectMedia(e.target.closest(journalDecorSelector)));
   ed.addEventListener('focusin',e=>{const item=e.target.closest(journalDecorSelector);if(item)selectMedia(item)});
   ed.addEventListener('input',()=>{if(selectedMedia)selectMedia(null)});
  }
  async function inlinePhoto(file){
   const src=await readPhoto(file),img=new Image();img.src=src;await img.decode();
   const canvas=document.createElement('canvas');const scale=Math.min(1,1000/Math.max(img.naturalWidth,img.naturalHeight));
   canvas.width=Math.max(1,Math.round(img.naturalWidth*scale));canvas.height=Math.max(1,Math.round(img.naturalHeight*scale));
   const ctx=canvas.getContext('2d');ctx.fillStyle='#fff';ctx.fillRect(0,0,canvas.width,canvas.height);ctx.drawImage(img,0,0,canvas.width,canvas.height);
   for(let quality=.8;quality>=.24;quality-=.08){const result=canvas.toDataURL('image/jpeg',quality);if(result.length<=145000)return result}
   throw Error('사진 용량');
  }
  const gallery=node('div','','journal-photo-gallery'),thumbs=node('div','','journal-photo-thumbnails'),galleryHead=node('div','','journal-photo-gallery-heading');
  galleryHead.append(node('span','첨부할 사진 선택'),b('닫기',()=>{gallery.hidden=true;thumbs.replaceChildren();paint()}));
  gallery.append(galleryHead,thumbs);gallery.hidden=true;file.multiple=true;
  function attachPhoto(src){combine();source=src;value=src.split(',')[1];message.textContent='';gallery.hidden=true;thumbs.replaceChildren();paint();sync()}
  function readPhoto(f){return new Promise((resolve,reject)=>{const reader=new FileReader();reader.onload=()=>resolve(String(reader.result));reader.onerror=reject;reader.readAsDataURL(f)})}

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
   const files=Array.from(file.files||[]);file.value='';if(!files.length)return;
   const embed=inlineUpload;inlineUpload=false;
   const token=++generation,valid=files.filter(f=>f.size<=2*1024*1024&&['image/jpeg','image/png','image/webp'].includes(f.type)).slice(0,8);
   if(!valid.length){message.textContent='JPG, PNG, WebP 사진을 2MB 이하로 첨부해 주세요.';return}
   try{
    if(embed){
     const remaining=3-root.querySelectorAll('[data-journal-photo]').length;
     if(remaining<=0){message.textContent='본문 사진은 최대 3장까지 넣을 수 있어요.';return}
     const results=await Promise.allSettled(valid.slice(0,remaining).map(inlinePhoto));
     if(token!==generation||!active()||disabled)return;
     let inserted=0;
     for(const result of results)if(result.status==='fulfilled'){
      const img=node('img');img.src=result.value;img.alt='일기 사진';img.dataset.journalPhoto='wide';img.draggable=false;
      if(insertAtom(img))inserted++;
     }
     message.textContent=inserted===files.length?'':inserted?'최대 3장까지 첨부했어요.':'사진을 읽지 못했어요.';
     return;
    }
    const results=await Promise.allSettled(valid.map(readPhoto));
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
  root.append(mediaActions,front,tail,file,input);studyEditingDisclosure(formatting);formatting.querySelector('summary').textContent='편집';paint();
  return {root,heading,formatting,media,choose,picker,message,get legacyImage(){return preview.querySelector('img')},setReadingMode(on){root.classList.toggle('journal-reading-mode',on);if(on)selectMedia(null)},get readingRoots(){return [front,tail]},bookmark:()=>selection.bookmark?.(),restoreBookmark:mark=>{if(!selection.restoreBookmark?.(mark))return false;return selection.restore()},get value(){return value},get position(){return source?(legacy?row.image_position:0):-1},get text(){return text()},get rich(){return format()},get formatDirty(){return JSON.stringify(format())!==acknowledged},get hasImage(){return !!source},acknowledge(sent,rich){if(value===sent)value=undefined;if(rich)acknowledged=JSON.stringify(rich)},disable(flag){disabled=flag;for(const ed of [front,tail])ed.contentEditable=String(!flag);for(const el of [...bar.querySelectorAll('button,input,select'),...gallery.querySelectorAll('button')])el.disabled=flag;choose.disabled=remove.disabled=replaceLegacy.disabled=file.disabled=flag;picker.menu.inert=mediaActions.inert=flag;if(flag){picker.close();generation++}}};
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
   button.append(node('span',journalTitles[key],'journal-tab-name'),node('span',label,'journal-tab-label'));
   button.setAttribute('aria-label',journalTitles[key]+' '+label);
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
  heading.append(node('h2',journalTitles[pane]),node('span',editing?'일상과 생각을 영어로':'일기 모음','community-intro'));
  header.append(heading,actions);
  dialog.append(blessingTabs(pane,leave),header);
  return {header,actions};
 }
 function journal(){
  stop();const e=++epoch;dirty=false;dialog.replaceChildren();
  const {actions:headingActions}=journalHeading('archive',next=>next());
  const month=node('select');month.setAttribute('aria-label','일기 작성 연월');const all=node('option','전체 기간');all.value='';month.append(all);
  for(const m of [...new Set(items.map(x=>x.day.slice(0,7)))].sort().reverse()){const o=node('option',new Intl.DateTimeFormat('ko-KR',{month:'long',year:'numeric',timeZone:'UTC'}).format(new Date(m+'-01T00:00:00Z')));o.value=m;month.append(o)}
  month.className='journal-month-filter';month.hidden=!items.length;
  headingActions.append(month,b('새 일기',()=>newJournal(),'primary'));
  const list=node('div','','journal-list'),pager=node('div','','board-actions'),search=node('input');
  search.type='search';search.className='journal-search';search.placeholder='일기 검색';search.title='내용, 주제, 기분, 날짜 검색';
  search.setAttribute('aria-label','일기 검색');search.autocomplete='off';search.maxLength=200;
  const tools=node('div','','journal-archive-tools'),modes=node('div','','journal-modes'),summary=node('div','','journal-summary');
  modes.setAttribute('role','group');modes.setAttribute('aria-label','일기 보기 방식');
  if(items.length){tools.append(search,modes,summary);dialog.append(tools)}
  dialog.append(list,pager);
  let page=0,mode='list';
  for(const [id,name] of [['list','목록'],['gallery','갤러리']]){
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
   for(const item of filtered.slice(page*6,page*6+6)){
    const row=b('',()=>{if(current(e))editor(item.day,entryKey(item))},'journal-row'),left=node('span','','journal-copy');
    const date=node('time',item.day,'journal-entry-date');date.dateTime=item.day;
    const topic=node('span',item.topic_title||journalTitles.diary,'journal-topic journal-entry-topic');topic.title=topic.textContent;left.append(topic,mode==='gallery'?journalOriginal(node,item):node('span',item.original,'journal-preview'));
    const vis=node('span',visibilityLabel(item.visibility),'journal-visibility');
    if(mode!=='gallery'){
     const mood=journalMoodBadge(item.design?.mood);
     if(mood)left.append(mood);
    }
    if(mode==='gallery'){
     const meta=node('span','','journal-original-meta');meta.append(date,vis);row.append(meta,left);
    }else row.append(date,left,vis);
    list.append(row);
   }
   if(filtered.length>6){const prev=b('이전',()=>{page--;paint()}),next=b('다음',()=>{page++;paint()});prev.disabled=page===0;next.disabled=(page+1)*6>=filtered.length;pager.append(prev,node('span',(page+1)+' / '+Math.ceil(filtered.length/6),'tiny'),next)}
  }
  function reset(){page=0;paint()}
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
   for(const item of rows){const line=node('div','','diary-recording-item');line.append(node('p',item.reference,'tiny'),node('p',item.created.replace('T',' ').slice(0,16),'tiny'));const audio=node('audio');audio.controls=true;audio.preload='none';audio.src='/api/student/diary/recordings/audio?id='+encodeURIComponent(item.id);audio.addEventListener('play',()=>{for(const other of list.querySelectorAll('audio'))if(other!==audio)other.pause()});line.append(audio,b('삭제',()=>{if(confirm('녹음을 삭제할까요?'))load({action:'delete',id:item.id})}));list.append(line)}
  }
  async function load(data){
   if(!current(e))return;const token=++requestId;
   try{const d=await studioJsonRequest('student/diary/recordings?day='+encodeURIComponent(day)+'&entry_id='+encodeURIComponent(entryId),data?{day,entry_id:entryId,...data}:undefined,undefined,{noStore:true,failureMessage:'녹음을 불러오지 못했어요.'});if(current(e)&&token===requestId)render(d.items)}
   catch(err){if(current(e)&&token===requestId)status.textContent=err.message||'녹음을 불러오지 못했어요.'}
  }
  section.addEventListener('diary-recordings-changed',event=>{if((event.detail?.entry_id||event.detail?.day)===entryId&&current(e)){requestId++;render(event.detail.items)}});
  load();return section;
 }
 function editor(day,entryId,fromCommunity=false,resumeReading=false){
  stop();const e=++epoch;dirty=false;dialog.replaceChildren();
  let row=entryId?items.find(x=>entryKey(x)===entryId):items.filter(x=>x.day===day).sort(journalOrder)[0];
  entryId=entryId||(row?entryKey(row):newEntryKey(day));
  const cursorKey=entryId,initialCursor=cursorOwner===identity?journalCursors.get(cursorKey):null;
  const {header,actions:nav}=journalHeading('diary',next=>leave(next));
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
  const free=node('input'),freeLabel=node('label','','check');
  free.type='checkbox';free.checked=!!row?.free_topic;freeLabel.append(free,node('span','자유 주제'));
  focus.classList.add('journal-writing-focus');
  nav.append(dayField.wrapper,newButton);nav.after(focus);
  const topicBox=node('details','','card diary-topic-box');topicBox.setAttribute('aria-label','오늘의 글쓰기 주제');topicBox.hidden=true;dialog.append(topicBox);
  let prompt='',hasTopic=null;
  function showPrompt(){
   topicBox.hidden=free.checked||hasTopic!==true;
   titleField.placeholder=free.checked?'Free writing':prompt||'제목을 입력해 주세요';
  }
  free.onchange=()=>{showPrompt();changed()};
  studioJsonRequest('student/diary/topic?day='+encodeURIComponent(day),undefined,undefined,{noStore:true}).then(({topic:t})=>{
   if(!current(e))return;
   prompt=t?.topic?.trim()||'';hasTopic=Boolean(prompt);showPrompt();
   if(!hasTopic)return;
   const summary=node('summary'),bulb=node('span','💡'),question=node('span',prompt,'journal-prompt');
   bulb.setAttribute('aria-hidden','true');
   summary.append(bulb,question);topicBox.append(summary);
   if(t.hint)topicBox.append(node('p',t.hint,'tiny'));
   const example=node('div');
   renderIllustrated(example,t.example,t.image_url,t.image_position,'오늘의 주제 사진');
   topicBox.append(example);
  }).catch(()=>{if(current(e)){hasTopic=false;showPrompt()}});
  const titleField=node('textarea'),titleLine=node('div','','diary-title-field journal-song-line');
  titleField.rows=1;titleField.maxLength=200;titleField.value=row?.custom_title||'';
  titleField.setAttribute('aria-label','Title (Topic)');
  titleField.onkeydown=event=>{if(event.key==='Enter'&&!event.isComposing)event.preventDefault()};
  titleLine.append(titleField);showPrompt();
  const input=node('textarea');input.rows=4;input.maxLength=JOURNAL_MAX_CHARS;input.value=row?.original||'';input.placeholder='';input.setAttribute('aria-label','영어 일기');
  let scope=Object.hasOwn(visibilityLabels,row?.visibility)?row.visibility:'private',displayName='',consentedClip='',nameRequest=null;
  const visLabel=node('section','','diary-publish-panel journal-inline-publish'),settings=node('div','','diary-publish-settings');
  const scopeOptions=node('select'),visibilityNote=node('p');
  visLabel.setAttribute('aria-label','공개 설정');
  scopeOptions.setAttribute('aria-label','공개 범위');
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
   const title=node('strong',titleField.value.trim()||row?.topic_title||journalTitles.diary);
   appendJournalMood(title,design);
   meta.append(title,node('span',displayName+' · '+day,'tiny'));
   previewContent.append(meta);
   renderSharedEntry(previewContent,{...row,original:picture.text,corrected:picture.text,image_url:picture.legacyImage?.src,image_position:picture.position,card_design:design,journal_rich:picture.rich});
  }
  const picture=diaryRichPicture(input,row,()=>changed(),()=>current(e));
  const decorations=journalDecorations({node,b,picker:picture.picker,initial:row?.design,changed,active:()=>current(e),
   readText:()=>picture.root.hidden?row.original:picture.text});
  titleLine.append(decorations.music.attachedPlay,decorations.music.attachedApple);
  const mediaTools=node('div','','journal-media-tools');
  mediaTools.setAttribute('role','group');mediaTools.setAttribute('aria-label','일기 첨부 및 꾸미기');
  const attachments=node('div','','journal-attachments');
  attachments.append(picture.choose,decorations.music.toggle,decorations.toggle);
  mediaTools.append(freeLabel,decorations.mood,attachments);header.after(mediaTools);
  const status=node('p','','message diary-save-status');status.setAttribute('role','status');
  const wordCount=node('span','','tiny journal-word-count'),visibilityState=node('span','','tiny journal-current-visibility');
  const editorMeta=node('div','','journal-editor-meta');editorMeta.append(wordCount,status,visibilityState);
  const corrected=node('div','','learning-passage diary-corrected-card');corrected.append(node('h3','After Edit'));const correctedText=node('div');corrected.append(correctedText);
  const feedback=node('section','','learning-feedback journal-learning-points');feedback.append(node('h3','Learning Points'));feedback.hidden=true;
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
  let version='original';
  function switchVersion(id){
   version=id;
   picture.root.hidden=id!=='original';picture.formatting.hidden=id!=='original';
   corrected.hidden=id!=='corrected';comparison.hidden=id!=='compare';
   if(id==='compare'&&!comparison.childElementCount){
    const originalPane=node('section','','journal-compare-original'),changedPane=node('section','','journal-compare-changes');
    const {removed,added}=review.diff??=journalDiff(row.original,row.corrected);
    originalPane.append(node('h3','Before Edit'),markedText(row.original,removed,'del','journal-diff'));
    changedPane.append(node('h3','After Edit'),markedText(row.corrected,added,'ins','journal-diff'));
    comparison.replaceChildren(originalPane,changedPane);
   }
   for(const button of versions.children)button.setAttribute('aria-pressed',String(button.dataset.version===id));
   if(typeof suspendInlineStudy==='function')suspendInlineStudy();
   mountStudy(id!=='original');placePracticeSource();refreshReview();
  }
  for(const [id,label] of [['original','내가 쓴 글'],['corrected','다듬은 글'],['compare','달라진 부분']]){
   const button=b(label,()=>switchVersion(id));
   button.dataset.version=id;versions.append(button);
  }
  let feedbackGeneration=0,review=null;
  // Highlight ranges are a view-only overlay. Never write markers into saved rich HTML.
  const issueRanges=new Map();
  const cssHighlights=typeof Highlight==='function'&&window.CSS?.highlights;
  function phraseOffsets(text,phrase){
   if(!phrase)return [];
   const offsets=[];const word=c=>!!c&&/[\p{L}\p{N}_]/u.test(c);
   let offset=0;
   while((offset=text.indexOf(phrase,offset))!==-1){
    const end=offset+phrase.length;
    if(!(word(phrase[0])&&word(text[offset-1]))&&!(word(phrase.at(-1))&&word(text[end])))offsets.push(offset);
    offset=end;
   }
   return offsets;
  }
  function rangesFor({before:phrase,changes,occurrences}){
   const ranges=[];
   if(!phrase)return ranges;
   if(version!=='original')return ranges;
   let occurrence=0;
   for(const root of picture.readingRoots){
    if(root.hidden)continue;
    const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT),parts=[];let text='',piece;
    while((piece=walker.nextNode())){parts.push({piece,start:text.length});text+=piece.data}
    if(!phraseOffsets(root.innerText,phrase).length)continue;
    for(const offset of phraseOffsets(text,phrase)){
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
  function refreshReview(){
   issueRanges.clear();
   const highlights=[];
   for(const item of review?.issues||[]){
    const ranges=rangesFor(item);issueRanges.set(item,ranges);
    const resolved=!phraseOffsets(picture.text,item.before).length;
    item.card.classList.toggle('journal-issue-resolved',resolved);
    item.state.textContent=resolved?(phraseOffsets(picture.text,item.after).length?'직접 수정함':'원문 변경됨'):item.priority?'중요 교정':'표현 제안';
    item.locate.disabled=resolved||!ranges.length;
    if(item.priority&&!resolved)highlights.push(...ranges.filter(r=>!r.collapsed));
    if(item.save)item.save.disabled=!!item.saved||row?.original!==review.original||!row?.corrected;
   }
   if(cssHighlights){if(highlights.length)cssHighlights.set('journal-correction',new Highlight(...highlights));else cssHighlights.delete('journal-correction')}
  }
  function focusIssue(item,select){
   for(const issue of review?.issues||[])issue.card.classList.toggle('journal-issue-active',issue===item);
   if(select){
    if(version!=='original')switchVersion('original');
    const range=issueRanges.get(item)?.[0];if(!range)return;
    range.startContainer.parentElement.closest('[contenteditable]').focus({preventScroll:true});
    const selection=getSelection();selection.removeAllRanges();selection.addRange(range);range.startContainer.parentElement.scrollIntoView({block:'nearest'});
   }else item.card.scrollIntoView({block:'nearest'});
  }
  for(const root of picture.readingRoots)root.addEventListener('click',event=>{
   if(!review||version!=='original'||!lesson.hidden)return;
   const caret=document.caretPositionFromPoint?.(event.clientX,event.clientY)||document.caretRangeFromPoint?.(event.clientX,event.clientY);
   const target=caret?.offsetNode||caret?.startContainer,offset=caret?.offset??caret?.startOffset;
   if(!target)return;
   for(const [item,ranges] of issueRanges)if(ranges.some(range=>range.isPointInRange(target,offset))){focusIssue(item,false);break}
  });
  function showCorrection(){
   comparison.replaceChildren();
   renderIllustrated(correctedText,row?.corrected||'',row?.image_url,row?.image_position,'일기 사진');
   if(!row?.corrected){refreshReview();return}
   if(review?.original===row.original&&review.corrected===row.corrected&&review.feedback===row.feedback){refreshReview();return}
   const generation=++feedbackGeneration;
   const data={original:row.original,corrected:row.corrected,feedback:row.feedback||'',issues:[]};review=data;
   feedback.replaceChildren(node('h3','Learning Points'));
   const parse=data.feedback.split(/\n\s*\n/).flatMap(block=>{
    const [line,...notes]=block.trim().split('\n'),match=line.match(/^\[(필수 교정|표현 제안)\]\s*(.*?)\s*→\s*(.+)$/);
    if(!match)return [];
    const before=match[2].replace(/^["“]|["”]$/g,'').trim(),after=match[3].replace(/^["“]|["”]$/g,'').trim();
    if(!before||!after||before===after||!phraseOffsets(data.original,before).length||!phraseOffsets(data.corrected,after).length)return [];
    return [{before,after,notes:notes.join('\n'),priority:match[1]==='필수 교정'}];
   });
   const required=parse.filter(x=>x.priority).slice(0,3),optional=parse.filter(x=>!x.priority);
   const extra=node('details','','journal-optional-corrections');extra.append(node('summary','추가 표현 제안 ('+optional.length+')'));
   for(const item of [...required,...optional]){
    item.card=node('article','','journal-issue');
    item.state=node('span','','journal-issue-label');
    item.changes=item.before===data.original&&item.after===data.corrected
     ?(data.diff??=journalDiff(data.original,data.corrected)):journalDiff(item.before,item.after);
    // A short quoted phrase can also occur unchanged elsewhere in the entry.
    const matches=phraseOffsets(data.original,item.before);
    if(matches.length>1&&item.changes.removed.length){
     const {removed}=data.diff??=journalDiff(data.original,data.corrected);
     item.occurrences=new Set();
     matches.forEach((offset,i)=>{
      if(removed.some(r=>r.start<offset+item.before.length&&r.end>offset))item.occurrences.add(i);
     });
    }
    const change=node('div','','journal-issue-change');
    change.append(markedText(item.before,item.changes.removed,'del'),node('span','→'),markedText(item.after,item.changes.added,'ins'));
    const reason=node('p',item.notes,'journal-issue-explanation');item.locate=b('원문에서 확인',()=>focusIssue(item,true),'secondary journal-issue-locate');
    item.card.append(item.state,change,reason,item.locate);data.issues.push(item);
    (item.priority?feedback:extra).append(item.card);
   }
   if(!data.issues.length){const note=node('p',data.feedback||'확인할 주요 교정 사항이 없어요.','journal-issue-explanation');feedback.append(note)}
   if(optional.length)feedback.append(extra);
   feedback.hidden=false;refreshReview();
   if(isTeacher()||!data.issues.length)return;
   studioJsonRequest('learning/mistakes?day='+encodeURIComponent(day)+'&entry_id='+encodeURIComponent(entryId),undefined,undefined,{noStore:true}).then(result=>{
    if(generation!==feedbackGeneration||!current(e)||review!==data)return;
    for(const item of data.issues){
     const candidate=result.candidates?.find(x=>x.before===item.before&&x.after===item.after);if(!candidate)continue;
     item.saved=candidate.saved;
     const save=b(item.saved?'오답노트 저장됨':'오답노트에 추가',async()=>{if(!current(e)||row?.original!==data.original||!row.corrected)return;save.disabled=true;
      try{await studioJsonRequest('learning/mistakes',{action:'save',day,entry_id:entryId,keys:[candidate.key]});if(current(e)){item.saved=true;save.textContent='오답노트 저장됨'}}
      catch(err){if(current(e))setStudioNotice(status,err.message,'error')}finally{refreshReview()}
     },'secondary journal-issue-save');item.save=save;item.card.append(save);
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
  const practiceControls=studyPracticeControls(lesson,practiceRoots,(mode,selected,previous)=>{
   if(previous&&typeof suspendInlineStudy==='function')suspendInlineStudy();
   lesson.hidden=!mode;
   if(mode)mountStudy(version!=='original',mode==='Shadowing'?selected:undefined);
   placePracticeSource();
   if(mode&&!previous)playerModes.scrollIntoView({block:'nearest'});
  },resumeReading);
  const {listen:practiceToggle,shadow:shadowToggle}=practiceControls;
  practiceToggle.classList.add('journal-practice-toggle');
  shadowToggle.dataset.practice='Shadowing';
  const titleRow=node('div','','journal-practice-heading');
  titleRow.append(titleLine,picture.formatting);
  function placePracticeSource(){
   picture.setReadingMode(!lesson.hidden);
   const active=practiceControls.mode?studyActions.querySelector('[data-practice="'+practiceControls.mode+'"]'):null;
   for(const section of studyActions.children)section.hidden=section!==active;
   if(lesson.hidden&&dialog.classList.contains('practice-focus'))setPracticeFullscreen(false);
   practiceToggle.hidden=dialog.classList.contains('writing-focus');
   if(!lesson.hidden&&picture.formatting.parentElement!==picture.heading)picture.heading.append(picture.formatting);
   if(lesson.hidden&&picture.formatting.parentElement!==titleRow)titleRow.append(picture.formatting);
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
  playerModes.append(readingSize.element,practiceFocus,shadowToggle);
  lesson.append(playerModes,studyActions);
  studyActions.addEventListener('click',event=>{
   if(event.target.closest('.learning-actions button'))decorations.music.pause();
  },true);
  let busy=false,autoInFlight=null,saveFailed=false;
  const autoTimer=StudioAutosave.createTimer(900);
  const cancelTimer=()=>autoTimer.cancel();cancelAutosave=cancelTimer;
  function setBusy(flag){
   busy=flag;
   for(const group of [actions,lesson,visLabel])group.inert=flag;
   for(const field of [publish,scopeOptions,correct,savedCorrection,checkCorrection,titleField,decorations.music.attachedPlay,input,date,newButton,free,focus,...versions.children])field.disabled=flag;
   decorations.music.attachedApple.inert=flag;picture.disable(flag);decorations.disable(flag);
  }
  async function run(fn){
   if(busy||!current(e))return;
   setBusy(true);cancelTimer();
   try{
    if(autoInFlight)await autoInFlight;
    if(current(e))await fn();
   }catch(err){if(current(e))setStudioNotice(status,err.message,'error')}
   finally{if(current(e)){setBusy(false);paint();if(dirty)scheduleSave()}}
  }
  function snapshot(){
   const key={day,entry_id:entryId};
   if(decorations.dirty)key.design=decorations.design();
   if(row&&!draftChanged())return {...key,action:'design'};
   return {...key,action:'save',free_topic:free.checked,title:titleField.value.trim(),
    original:picture.text,rich:picture.rich,
    ...(picture.hasImage?{image_position:picture.position}:{}),
    ...(picture.value===undefined?{}:{image:picture.value})};
  }
  function isDirty(){return decorations.dirty||draftChanged()}
  function draftChanged(){
   if(free.checked!==!!row?.free_topic||titleField.value.trim()!==(row?.custom_title||'')||picture.value!==undefined)return true;
   if(picture.root.hidden)return false;
   return picture.formatDirty||picture.text!==(row?.original||'')||
    (picture.hasImage&&row?.image_position>=0&&picture.position!==row.image_position);
  }
  async function persist(){
   if(!current(e))return false;
   const data=snapshot(),designOnly=data.action==='design';
   let result;
   try{
    result=await call(data);
    if(!(designOnly?result.design:result.item))throw Error('저장 결과를 확인하지 못했어요.');
   }catch(err){if(current(e))saveFailed=true;throw err}
   if(!current(e))return false;
   saveFailed=false;
   if(data.design)decorations.acknowledge(data.design);
   if(designOnly){
    if(['track','start','length'].some(key=>row.design?.[key]!==result.design[key]))delete row.share_music;
    row.design=result.design;dirty=isDirty();return true;
   }
   const previous=row;
   row={...row,...result.item,free_topic:!!result.item.free_topic,entry_id:result.item.entry_id||entryId};
   if(!result.item.image_url){delete row.image_url;delete row.image_position}
   if(!result.item.share_music)delete row.share_music;
   rememberEntry(row);
   picture.acknowledge(data.image,data.rich);dirty=isDirty();
   if(previous?.corrected!==row.corrected||previous?.feedback!==row.feedback||
      data.image!==undefined||previous?.image_position!==row.image_position){
    showCorrection();
    if(row.corrected)decorations.refresh();
   }

   return true;
  }
  async function autosave(){
   cancelTimer();if(autoInFlight)return autoInFlight;
   if(!current(e)||!dirty||busy||!picture.text.trim()||picture.text.length>JOURNAL_MAX_CHARS)return false;
   setStudioNotice(status,'저장 중…','info');retryDraft.disabled=true;
   let ok=false;
   autoInFlight=(async()=>{try{ok=await persist();if(ok&&current(e))setStudioNotice(status,dirty?'':'자동 저장됨','success');return ok}catch(err){if(current(e))setStudioNotice(status,'자동 저장 실패 · '+err.message,'error');return false}})();
   try{return await autoInFlight}finally{autoInFlight=null;if(current(e)){paint();if(ok&&dirty&&!busy)scheduleSave()}}
  }
  function scheduleSave(){cancelTimer();if(current(e)&&dirty&&!busy&&picture.text.trim()&&picture.text.length<=JOURNAL_MAX_CHARS)autoTimer.schedule(autosave)}
  async function leave(next){if(busy||!current(e))return false;cancelTimer();if(autoInFlight)await autoInFlight;if(!current(e))return false;if(dirty)await autosave();if(!current(e))return false;if(dirty&&!confirm('저장되지 않은 변경사항이 있어요. 이 화면을 나갈까요?')){scheduleSave();return false}next();return true}
  leaveEditor=leave;
  const publish=b('저장',()=>run(async()=>{
   if(!picture.text.trim()||picture.text.length>JOURNAL_MAX_CHARS)return;
   if((dirty||!row)&&!await persist())return;
   if(!current(e))return;
   if(scope==='private'&&row.visibility==='private'){setStudioNotice(status,'저장되었습니다.','success');return}
   if(scope!=='private'){
    await loadDisplayName();if(!current(e)||!displayName)return;
   }
   const music=scope!=='private'&&includeMusic.checked&&decorations.music.selection.track?decorations.music.selection:undefined;
   try{
    await call({action:'publish',day,entry_id:entryId,music,card_design:sharedDesign(),manual_review:true,rich_presentation:scope!=='private',
     visibility:scope,share_consent:scope!=='private',search_policy:scope==='public'?'public-search-v1':undefined,updated:row.updated});
   }catch(err){if(current(e))publishError.textContent=err.message;throw err}
   if(!current(e))return;
   row={...row,visibility:scope,share_music:!!music};rememberEntry(row);dirty=false;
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
   return aiAvailable&&!picture.root.hidden&&!!text.trim()&&text.length<=JOURNAL_MAX_CHARS&&(!row?.corrected||text!==row.original);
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
    if(typeof result.corrected!=='string'||!result.corrected.trim()||typeof result.feedback!=='string')throw Error('교정 결과를 확인하지 못했어요. 다시 시도해 주세요.');
    row={...row,corrected:result.corrected,feedback:result.feedback};rememberEntry(row);
   }
   showCorrection();decorations.refresh();switchVersion('original');
   setStudioNotice(status,'글을 다듬었어요.','success');
  }),'secondary diary-ai-correction');
  const savedCorrection=b('다듬은 글',()=>{
   if(busy||!row?.corrected||picture.text!==row.original)return;
   switchVersion('corrected');
   corrected.scrollIntoView({block:'center'});
  },'secondary diary-ai-correction');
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
   correct.title=!aiAvailable?'현재 AI 다듬기를 사용할 수 없어요.':'';
   checkCorrection.hidden=aiAvailable||saved||!picture.text.trim()||!!window.studioStudentPreview;
  }
  let mountedText=null,mountedMode='',mountedSelection='',recordingsSection=null;
  function mountStudy(useCorrected,selectionText){
   const text=String(useCorrected?row.corrected:picture.text).trim();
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
    const results=node('div','','learning-actions diary-recording-actions');for(const label of ['녹음 저장','발음 피드백']){const control=b(label,()=>{});control.disabled=true;results.append(control)}shadow.firstChild.append(results);
    const feedback=node('div','','learning-feedback');feedback.append(journalCaptionedHeading('Feedback','일기를 작성하면 듣기와 녹음 연습을 할 수 있어요.'));shadow.firstChild.append(feedback);attachRecordings(shadow);finishMount();
    return;
   }
   const liveSource=practiceRoots();
   openReadAloud(journalTitles.diary+' · Reader · '+day,text,reading,useCorrected?correctedText:null,{liveSource,diaryReader:true,externalReadingSize:true,resumeSource:{kind:'journal',id:entryId,part:useCorrected?'corrected':'original'}});
   openPractice(journalTitles.diary+' · Shadowing · '+day,text,[],false,true,shadow,null,true,day,{liveSource,selectedText:mountedSelection,diaryEntryId:entryId,externalReadingSize:true});attachRecordings(shadow);finishMount();
  }
  function attachRecordings(shadow){if(recordingsSection)shadow.append(recordingsSection);else recordingsSection=savedRecordings(day,entryId,e,shadow,row?.recording_count||0)}
  const del=b('삭제',()=>{if(!confirm('이 일기를 삭제할까요?'))return;run(async()=>{await call({action:'delete',day,entry_id:entryId});if(!current(e))return;items=items.filter(x=>entryKey(x)!==entryId);journalCursors.delete(cursorKey);rememberCursor=()=>{};dirty=false;journal()})});
  const retryDraft=b('초안 다시 저장',()=>{if(!busy&&!autoInFlight&&current(e))void autosave()},'secondary');retryDraft.hidden=true;
  function paint(){if(busy)return;
   const words=picture.text.trim().match(/[^\s]+/gu)||[];wordCount.textContent=words.length+' '+(words.length===1?'word':'words');
   visibilityState.hidden=scope===(row?.visibility||'private');
   visibilityState.textContent='현재: '+visibilityLabel(row?.visibility);
   retryDraft.hidden=!saveFailed||!dirty;retryDraft.disabled=!!autoInFlight||!picture.text.trim()||picture.text.length>JOURNAL_MAX_CHARS;
   publish.disabled=!picture.text.trim()||picture.text.length>JOURNAL_MAX_CHARS;versions.hidden=!row?.corrected||draftChanged();
   if(versions.hidden)version='original';picture.formatting.hidden=version!=='original';
   picture.root.hidden=version!=='original';picture.root.dataset.journalLayout=corrected.dataset.journalLayout=decorations.layout;corrected.hidden=version!=='corrected';comparison.hidden=version!=='compare';paintCorrection();
   for(const button of versions.children)button.setAttribute('aria-pressed',String(button.dataset.version===version));
   feedback.hidden=!review;refreshReview();mountStudy(version!=='original');placePracticeSource();del.hidden=!row;
  }
  function changed(){
   updateVisibility();
   if(version!=='original'&&draftChanged())switchVersion('original');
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
  const footer=node('div','','journal-save-controls');footer.append(del,scopeOptions,publish);
  actions.append(editorMeta,footer);
  const correctionActions=node('div','','journal-correction-actions');
  correctionActions.append(checkCorrection,correct,savedCorrection,practiceToggle);
  editorMeta.append(retryDraft,correctionActions);
  dialog.append(picture.media,picture.message,titleRow,decorations.music.panel,workspace);
  picture.heading.prepend(versions);
  practiceSource.append(picture.heading,picture.root,corrected,comparison);
  dialog.append(visLabel,actions,feedback);
  if(notebookTools)dialog.append(notebookTools);
  if(row)setStudioNotice(status,'저장됨','success');
  paint();
  rememberCursor=()=>{
   if(cursorOwner!==identity||identity!==qaIdentity()||!row||version!=='original'||!lesson.hidden)return;
   const mark=picture.bookmark?.();if(!mark)return;
   journalCursors.set(cursorKey,{mark,scroll:window.scrollY});
   if(journalCursors.size>40)journalCursors.delete(journalCursors.keys().next().value);
  };
  if(row&&initialCursor&&!resumeReading)requestAnimationFrame(()=>{
   if(!current(e)||version!=='original'||!lesson.hidden||dirty)return;
   if(picture.restoreBookmark?.(initialCursor.mark))window.scrollTo(0,initialCursor.scroll);
  });
  if(resumeReading&&row?.corrected){
   studioJsonRequest('learning/position?'+new URLSearchParams({kind:'journal',id:entryId}),undefined,undefined,{noStore:true})
    .then(data=>{if(current(e)&&!dirty&&data.position?.part==='corrected'&&!versions.hidden)switchVersion('corrected')}).catch(()=>{});
  }
 }
 const dashboard=document.getElementById('dashboard'),teacherPage=document.getElementById('teacher');
 if(dashboard&&teacherPage){
  const openTopics=b('일기 주제 관리',()=>topicDialog.showModal());dashboard.prepend(openTopics);
  const topicDialog=document.createElement('dialog');topicDialog.setAttribute('aria-label','일기 주제 관리');topicDialog.classList.add('diary-compact-dialog');topicDialog.style.width='min(620px, 94vw)';document.body.append(topicDialog);
  let topicEpoch=0,topicDirty=false;
  const closeTopics=()=>{if(!topicDirty||confirm('저장하지 않은 변경사항을 버릴까요?'))topicDialog.close()};
  const hd=node('div','','month');hd.append(node('h2','일기 주제 관리'),b('닫기',closeTopics));
  const dateField=node('input');dateField.type='date';dateField.setAttribute('aria-label','주제 날짜');
  const topicField=node('textarea');topicField.rows=2;topicField.maxLength=200;topicField.setAttribute('aria-label','영어 일기 주제');
  const hintField=node('textarea');hintField.rows=2;hintField.maxLength=300;hintField.setAttribute('aria-label','한국어 주제 설명');
  const exampleField=node('textarea');exampleField.rows=3;exampleField.maxLength=500;exampleField.setAttribute('aria-label','짧은 영어 예문');
  const label=(text,el)=>{const l=node('label',text);l.append(el);return l};
  const source=node('p','','tiny'),msg=node('p','','message');msg.setAttribute('role','status');
  let loadedDay='',isTeacher=false,hasDraft=false;
  async function topicRequest(data,day){return studioJsonRequest('admin/diary/topic'+(day?'?day='+encodeURIComponent(day):''),data,undefined,{noStore:true,failureMessage:'주제를 불러오지 못했습니다.'})}
  const saveTopic=b('승인 · 게시',()=>changeTopic('approve'),'primary'),draftTopic=b('초안 저장',()=>changeTopic('save_draft')),generateTopic=b('AI 주제 7개 추천',()=>{if(loadedDay&&confirm('선택한 날짜부터 7일간의 AI 추천 초안을 생성할까요? 기존 승인 주제는 유지되지만 초안은 대체됩니다.'))changeTopic('generate')}),deleteTopic=b('게시 취소',()=>{if(confirm('승인된 주제를 게시 취소할까요?'))changeTopic('delete')});
  const topicPicture=pictureField(exampleField,'',-1,()=>{topicDirty=true},()=>topicDialog.open);
  const fields=[dateField,topicField,hintField,exampleField];
  function busyTopics(flag){fields.forEach(el=>el.disabled=flag);topicPicture.disable(flag);saveTopic.disabled=flag||!loadedDay;deleteTopic.disabled=flag||!isTeacher;draftTopic.disabled=flag||!loadedDay;generateTopic.disabled=flag||!loadedDay}
  function displayTopic(data){loadedDay=dateField.value=data.day;const t=data.draft||data.topic||{};topicField.value=t.topic||'';hintField.value=t.hint||'';exampleField.value=t.example||'';topicPicture.reset(t.image_url,t.image_position);isTeacher=!!data.topic;hasDraft=!!data.draft;topicDirty=false;source.textContent=hasDraft?'승인 대기 · 아직 공개되지 않았어요.':isTeacher?'게시 중':'등록된 주제 없음'}
  async function loadTopic(day){const token=++topicEpoch;loadedDay='';isTeacher=false;busyTopics(true);msg.textContent='불러오는 중…';try{const data=await topicRequest(null,day);if(token!==topicEpoch||!topicDialog.open)return;displayTopic(data);msg.textContent=''}catch(err){if(token===topicEpoch&&topicDialog.open)msg.textContent=err.message}finally{if(token===topicEpoch&&topicDialog.open)busyTopics(false)}}
  async function changeTopic(action){if(!loadedDay)return;const token=++topicEpoch;busyTopics(true);msg.textContent='저장 중…';try{const data=await topicRequest({action,day:loadedDay,topic:topicField.value,hint:hintField.value,example:topicPicture.text,...(topicPicture.hasImage?{image_position:topicPicture.position}:{}),...(topicPicture.value===undefined?{}:{image:topicPicture.value})});if(token!==topicEpoch||!topicDialog.open)return;displayTopic(data);msg.textContent=action==='generate'?'7일치 추천 초안이 준비됐어요. 날짜를 바꿔 각각 검토하고 승인하세요.':action==='approve'?'승인되었습니다. 지정 날짜에 표시됩니다.':'저장되었습니다.'}catch(err){if(token===topicEpoch&&topicDialog.open)msg.textContent=err.message}finally{if(token===topicEpoch&&topicDialog.open)busyTopics(false)}}
  dateField.onchange=()=>{if(!dateField.value){dateField.value=loadedDay;return}if(topicDirty&&!confirm('저장하지 않은 변경사항을 버릴까요?')){dateField.value=loadedDay;return}loadTopic(dateField.value)};
  for(const field of [topicField,hintField,exampleField])field.oninput=()=>{topicDirty=true};
  topicDialog.append(hd,node('p','AI가 추천한 7일치 주제와 예문을 날짜별로 검토하고 승인하세요. 승인된 주제만 해당 날짜에 표시됩니다.','tiny'),label('날짜',dateField),source,label('영어 주제',topicField),label('한국어 설명 (선택)',hintField),label('짧은 영어 예문',topicPicture.root),generateTopic,draftTopic,saveTopic,deleteTopic,msg);
  openTopics.onclick=()=>{if(dashboard.classList.contains('hidden')||teacherPage.classList.contains('hidden'))return;topicDialog.showModal();loadTopic()};
  topicDialog.addEventListener('cancel',event=>{if(topicDirty&&!confirm('저장하지 않은 변경사항을 버릴까요?'))event.preventDefault()});
  topicDialog.addEventListener('close',()=>{if(!topicDialog.open){topicEpoch++;topicDirty=false;loadedDay='';fields.forEach(el=>el.value='');topicPicture.reset('')}});
  const guardTopics=()=>{if(topicDialog.open&&(dashboard.classList.contains('hidden')||teacherPage.classList.contains('hidden')))topicDialog.close()};
  const topicObserver=new MutationObserver(guardTopics);topicObserver.observe(dashboard,{attributes:true,attributeFilter:['class','hidden']});topicObserver.observe(teacherPage,{attributes:true,attributeFilter:['class','hidden']});
 }
 dialog.classList.add('diary-compact-dialog');
 const compactStyle=node('style',`
 .diary-compact-dialog .teacher-journal-version{margin:8px 0 0;overflow-wrap:anywhere}
 .diary-compact-dialog .teacher-journal-version h4{font-size:13px;margin:0 0 4px;color:#52664c}
 .diary-compact-dialog details.teacher-journal-version summary{font-size:13px;color:#79649f;cursor:pointer}
 .diary-compact-dialog .diary-illustrated-editor textarea{display:block;width:100%!important;max-width:100%!important;box-sizing:border-box;min-height:100px;border:1px solid #ddd7df;border-radius:8px;font:inherit;resize:vertical;margin:0!important}
 .diary-compact-dialog .diary-illustrated-editor textarea[hidden]{display:none!important}
 .diary-compact-dialog .diary-illustrated-editor .board-actions{display:flex!important;justify-content:flex-end;gap:4px;margin:4px 0!important}
 .diary-compact-dialog .diary-illustrated-editor .board-actions button{width:auto!important;min-width:0!important;min-height:32px!important;padding:4px 9px!important;margin:0!important}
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
 .diary-compact-dialog .diary-topic-box{padding:8px 10px;margin:4px 0}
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
 .diary-music-consent:not([hidden]){
  display:grid;grid-template-columns:18px minmax(0,1fr);align-items:start;gap:10px;
  padding:12px;margin:0;background:#f5f1fa;border-radius:10px;cursor:pointer;line-height:1.55;font-size:14px
 }
 .diary-music-consent input[type=checkbox]{width:18px;height:18px;margin:2px 0 0;padding:0;accent-color:#655087}
 .diary-music-consent strong{display:block;font-size:15px;margin-bottom:4px}
 .diary-music-consent span span{font-weight:400;word-break:normal}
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
 .diary-compact-dialog .diary-rich-toolbar{display:flex;align-items:center;flex-wrap:wrap;gap:3px;margin:0;padding:3px 4px;border:1px solid #ddd7df;border-radius:7px;background:#faf9f5}
 .diary-compact-dialog .diary-rich-toolbar button,.diary-compact-dialog .diary-rich-toolbar select{width:auto!important;min-width:0!important;min-height:30px!important;height:30px!important;margin:0!important;padding:3px 6px!important;font-size:12px!important;line-height:1.2!important;box-shadow:none!important}
 .diary-compact-dialog .diary-rich-toolbar label{display:inline-flex;align-items:center;gap:2px;margin:0!important}
 .diary-compact-dialog .diary-rich-toolbar input[type=color]{width:22px!important;height:28px!important;min-width:0!important;margin:0!important;padding:1px!important}
 .diary-compact-dialog .diary-rich-toolbar select:first-child{max-width:120px}
 .diary-compact-dialog .diary-rich-editor{width:100%;box-sizing:border-box;min-height:76px;padding:6px 8px;white-space:pre-wrap;overflow-wrap:anywhere;border:1px solid #ddd7df;border-radius:7px;line-height:1.6;font-size:16px;font-family:Arial,'Noto Sans KR','Malgun Gothic',sans-serif;outline-offset:1px}
 .diary-compact-dialog .diary-rich-tail{min-height:42px}
 .diary-compact-dialog .diary-rich-wrap [hidden]{display:none!important}
 .journal-photo{position:relative}
 .journal-photo button{position:absolute;right:8px;top:8px}
 .journal-media-tools{display:flex;flex-wrap:wrap;gap:8px;align-items:center}
 .journal-attachments{display:flex;flex-wrap:wrap;align-items:center;gap:0 2px;min-width:0}
 .journal-media-tools .journal-picker{padding:0;margin:0;border:0}
 .journal-picker summary{list-style:none}
 .journal-attachments .journal-picker summary::after{content:none}
 .journal-picker summary::-webkit-details-marker{display:none}
 .journal-media-tools .journal-media-action{display:inline-flex;align-items:center;justify-content:center;min-height:44px;min-width:44px;margin:0;padding:2px 5px;font-size:15px;line-height:1.35;gap:4px;box-sizing:border-box;white-space:nowrap}
 .journal-media-tools svg{width:18px;height:18px;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linejoin:round}
 .journal-media-tools .tiny{flex-basis:100%;font-weight:400}
 .journal-media-tools .journal-media-action[aria-expanded=true]{background:#ede9f6;color:#493568;border-color:#9481b5}
 .journal-music .music-sheet{box-sizing:border-box;width:min(100%,510px);max-width:100%;max-height:90dvh;margin:auto;padding:16px;background:white;color:#252130;border:0;border-radius:22px;overflow:auto;overscroll-behavior:contain}
 /* Keep the whole 175px Apple document visible at a compact size. */
 .journal-apple-player{width:min(100%,272px);margin:0 auto}
 .journal-apple-player iframe{display:block;width:100%;zoom:.84;border:0;border-radius:12px}
 .journal-song-line>.journal-apple-player{
  flex:none;box-sizing:border-box;width:176px;max-width:100%;height:97px;margin:0;background:#f7f7f9;border-radius:8px
 }
 .journal-song-line>.journal-apple-player iframe{zoom:.55}
 @media(max-width:360px){
  .journal-song-line>.journal-apple-player{width:152px;height:84px}
  .journal-song-line>.journal-apple-player iframe{zoom:.475}
 }
 #studentJournalPage.diary-compact-dialog .diary-title-field:has(>.journal-apple-player:not([hidden])){
  display:grid;grid-template-columns:minmax(0,1fr) auto;align-items:start;gap:8px!important
 }
 .journal-music .music-sheet [hidden]{display:none!important}
 .journal-music .music-library{container-type:inline-size;display:flex;flex-direction:column;height:min(640px,calc(90dvh - 92px));min-height:0}
 .music-sheet .music-discovery{display:flex;min-width:0}
 .journal-music .music-discovery input[type=search]{min-width:0;min-height:44px;margin:0}
 .journal-music .music-sheet .music-filters{display:flex;flex-wrap:wrap;justify-content:space-between;gap:3px;padding:2px 0 0;border-bottom:1px solid #e7e3ed}
 .journal-music .music-sheet .music-filters button{
  flex:0 0 auto;min-width:44px;min-height:44px;max-width:100%;white-space:nowrap;margin:0;
  background:none;color:#615b6c;padding:0 4px;border:0;border-radius:0;font-size:max(14px,.94rem);box-shadow:none
 }
 .journal-music .music-sheet .music-filters [aria-pressed=true]{color:#614388;box-shadow:inset 0 -3px #735599;font-weight:600}
 .journal-music .music-results{flex:1;min-height:0;overflow-y:auto;overscroll-behavior:contain;scrollbar-width:thin;padding:5px 0}
 .journal-music .music-sheet .music-list{max-height:none;overflow:visible}
 .music-sheet .music-facet,.music-sheet .music-quick,.music-sheet .music-trend-header{
  display:flex;align-items:center;gap:5px;min-width:0;color:#50485d;font-size:max(14px,.9rem)
 }
 .music-sheet .music-facet>span{flex:none;font-weight:600;min-width:2.15em}
 .music-sheet .music-facet .music-options,.music-sheet .music-expand{
  display:inline-flex;position:relative;align-items:center;justify-content:center;flex:none;width:auto;
  min-height:44px;margin:0 0 0 auto;padding:0 2px;white-space:nowrap;cursor:pointer;
  color:#60467c;background:none;border:0;box-shadow:none;font-size:max(14px,.9rem);font-weight:400
 }
 .music-options::after{content:'';width:7px;height:7px;margin:-3px 4px 0 8px;transform:rotate(45deg);border-right:2px solid;border-bottom:2px solid}
 .music-sheet .music-options select{position:absolute;inset:0;width:100%;height:100%;opacity:0;cursor:pointer;margin:0;padding:0;min-width:0;font-size:16px}
 .music-options:focus-within{outline:2px solid #8064a6;outline-offset:-2px;border-radius:8px}
 .music-sheet .music-quick .music-shortcut{
  flex:0 1 auto;width:auto;min-height:44px;min-width:0;margin:0;line-height:1.3;white-space:normal;overflow-wrap:anywhere;
  border:0;background:none;padding:6px 10px;position:relative;isolation:isolate;
  font:inherit;box-shadow:none;color:#454150;--chip:#f4f2f7
 }
 .music-quick .music-shortcut::before{content:'';position:absolute;inset:5px 0;z-index:-1;border-radius:18px;background:var(--chip)}
 .music-sheet .music-artists .music-shortcut{--chip:#eef4ef;color:#375b48}
 .music-sheet .music-quick .music-shortcut[aria-pressed=true]{--chip:#604886;color:white}
 .music-sheet .music-artists .music-shortcut[aria-pressed=true]{--chip:#406451}
 .music-trend-header{border-top:1px solid #ece9ef;margin-top:5px}
 .music-trend-header strong,.music-section-title{font-size:max(16px,1rem);color:#322a40;font-weight:600}
 .music-trend-header time{font-size:max(13px,.82rem);color:#70687b}
 .music-section-title{display:block;padding:10px 0 4px}
 .music-trend-header{flex-wrap:wrap}
 .journal-music .music-sheet .music-note{display:grid;place-items:center;color:#64498a;font-size:22px;border:0;border-radius:50%;padding:0;background:#f4f2f7;box-shadow:none}
 .journal-music .music-sheet .music-note[aria-expanded=true]{color:white;background:#604886}
 .journal-music .music-sheet .music-more{width:100%;min-height:44px;margin:6px 0}
 .journal-music .music-sheet .journal-track{display:grid;grid-template-columns:auto minmax(0,1fr);gap:4px;padding:2px 0;border-bottom:1px solid #ece9ef;position:relative}
 .journal-music .journal-track :is(.music-credit,.journal-apple-player){grid-column:1/-1}
 .journal-music .music-sheet .journal-track :is(.music-play,.music-note,.music-star){width:44px;min-height:44px;margin:0}
 .journal-music .music-sheet .journal-track .music-star{position:relative;grid-area:1/2;justify-self:end;right:48px;color:#71677d}
 .journal-music .music-sheet .journal-track .music-star[aria-pressed=true]{color:#c2831b}
 .journal-music .journal-track .music-pick{grid-area:1/2;display:grid;grid-template-columns:minmax(0,1fr) 46px;gap:48px;min-height:54px;margin:0;padding:5px 0 5px 4px;white-space:normal}
 .journal-music .music-pick .music-copy strong{display:block;overflow:visible;font-weight:400}
 .journal-music .music-pick-action{color:#664a89;text-align:center;font-size:max(14px,.89rem);word-break:keep-all}
 .journal-music .music-pick-action::after{content:' ›'}
 .music-sheet .music-clip .music-copy{margin-bottom:8px}
 .music-sheet .music-clip .music-copy strong{display:block;overflow:visible;overflow-wrap:anywhere}
 .journal-music .music-sheet .music-heading{position:relative;display:flex;gap:4px;align-items:center;min-height:44px;margin-bottom:6px}
 .music-sheet .music-heading button{border:0;box-shadow:none;border-radius:12px;flex:none;width:auto;min-width:44px;min-height:44px;padding:4px 7px;white-space:nowrap;margin:0}
 .music-heading .music-confirm{order:3}
 .journal-music .music-heading .music-cancel{order:4;background:none;color:#463e54}
 .journal-music .music-heading:has(.music-confirm[hidden]) .music-cancel{font-size:0;padding:0}
 .music-heading:has(.music-confirm[hidden]) .music-cancel::before{content:'×';font-size:26px;line-height:1}
 .journal-music .music-heading h3{flex:1;min-width:0;margin:0 auto 0 0;font-family:var(--studio-display-font,"Gowun Dodum",sans-serif)!important;font-weight:400!important;font-size:20px;word-break:keep-all;color:#2e263b}
 .music-heading h3::before{content:'♫';color:#654d8a;padding-right:8px}
 .journal-music .music-heading .music-sound{background:none;color:#514561;padding:0}
 .music-heading .music-sound svg{width:21px;height:21px;vertical-align:middle;fill:none;stroke:currentColor;stroke-width:1.7;stroke-linejoin:round;stroke-linecap:round}
 .music-heading .music-sound[aria-expanded=true]{background:#f4f0f9}
 .journal-music .music-sheet .music-volume{position:absolute;z-index:3;top:55px;right:12px;max-width:calc(100% - 24px);padding:10px 14px;border:1px solid #e9e5ef;border-radius:14px;background:white;box-shadow:0 6px 24px #35224924}
 .music-sheet .music-volume input{min-width:0;width:125px;margin:0;min-height:32px;accent-color:#685089}
 @container (max-width:24rem){
  .journal-music .music-sheet .music-filters [data-filter] span{position:absolute;clip-path:inset(50%);width:1px;height:1px;overflow:hidden}
  .music-filters [data-filter=favorites]::before{content:'☆';font-size:21px}
  .music-filters [data-filter=recent]::before{content:'◷';font-size:21px}
  .music-sheet .music-facet,.music-sheet .music-quick{gap:3px}
  .music-sheet .music-quick .music-shortcut{padding-inline:7px}
  .music-sheet .music-quick .music-shortcut:nth-child(n+4){display:none}
  .music-sheet .music-quick:has(.music-shortcut[aria-pressed=true]) .music-shortcut:nth-child(n+3){display:none}
 }
 @container (max-width:20rem){
  .journal-music .music-sheet .music-filters button{padding-inline:0;font-size:max(14px,.875rem)}
  .music-sheet .music-artists .music-shortcut:nth-child(n+3){display:none}
 }
 @container (max-width:17rem){
  .journal-music .music-sheet .music-filters button{flex:1 0 auto}
  .journal-music .music-sheet .music-filters button:is([data-filter=favorites],[data-filter=recent]){flex-basis:45%}
  .music-sheet .music-quick .music-shortcut:nth-child(n+2){display:none}
  .journal-music .music-pick-action::after{display:none}
  .journal-music .music-sheet .journal-track .music-star{right:2.15rem}
  .journal-music .journal-track .music-pick{grid-template-columns:minmax(0,1fr) 2.15rem}
 }
 @media(max-height:480px){
  .journal-music .music-sheet{max-height:calc(100dvh - 10px);padding-block:4px}
  .journal-music .music-library{height:calc(100dvh - 78px)}
 }
 .journal-music .music-heading .music-confirm{background:#664594;color:white;border:none;border-radius:16px}
 .music-heading .music-confirm:disabled{opacity:.45}
 .music-lengths button{border:0;border-radius:18px;background:#f4f2f7;color:#51485e;min-height:38px;font-size:14px}
 .music-sheet::backdrop{background:rgb(22 17 33 / .45)}
 .music-row,.music-pick,.music-lengths{display:flex;align-items:center;gap:10px}
 .music-sheet input[type=search]{width:100%;margin:0 0 10px;padding:11px 14px;background:#f3f2f6;border:0;border-radius:12px;font-size:16px}
 .journal-music .music-row[hidden],.music-sheet .music-clip[hidden]{display:none}
 .journal-music .music-row{padding:5px 0;min-width:0;flex-wrap:wrap}
 .journal-music .music-pick{flex:1;text-align:left;min-width:0;padding:6px;background:transparent;border:0;color:inherit;box-shadow:none}
 .journal-music .music-pick[aria-pressed=true],.music-lengths .music-length[aria-pressed=true]{background:#eee6fa;color:#50317e}
 .music-cover{width:46px;height:46px;border-radius:9px;flex:none;background:radial-gradient(circle at 65% 37%,#fff4b4 0 14%,transparent 15%),radial-gradient(ellipse 95% 55% at 15% 102%,#964d69 99%,transparent),linear-gradient(160deg,#ee8897,#ffce72 70%,#b86268 71%)}
 .music-cover[data-genre=jazz]{background:radial-gradient(circle at 32% 64%,#edbc70 0 18%,transparent 19%),linear-gradient(125deg,#382940 46%,#985063 47%)}
 .music-cover[data-genre=bossaNova]{background:radial-gradient(circle at 62% 31%,#fff6ca 0 14%,transparent 15%),linear-gradient(155deg,#ffb479 52%,#4caa9d 53%)}
 .music-cover[data-genre=lofi]{background:linear-gradient(50deg,#383965 28%,transparent 29%),linear-gradient(142deg,#785996,#efadc3)}
 .music-cover[data-genre=piano]{background:repeating-linear-gradient(125deg,#342b45 0 4px,#ede9fa 4px 12px)}
 .music-cover[data-genre=classical]{background:radial-gradient(ellipse at bottom right,#7f648e 47%,#f0c8af 48% 64%,#39395a 65%)}
 .music-cover[data-genre=acoustic]{background:radial-gradient(circle at 60% 50%,#583622 20%,#e4b878 21% 55%,#9d6034 56%)}
 .music-cover[data-genre=cafe]{background:radial-gradient(ellipse at 40% 60%,#926046 25%,#fff0d7 26% 38%,#90a895 39%)}
 .music-cover:is([data-track=blueink],[data-track=tangerine],[data-track=postcards],[data-track=glassriver],[data-track=starlit],[data-track=paperboat],[data-track=oatmilk]){filter:hue-rotate(55deg)}
 .music-cover[data-track=spring]{background:radial-gradient(ellipse at bottom left,#416648 34%,transparent 35%),linear-gradient(145deg,#ffdab0,#93b979)}
 .music-cover[data-track=winter]{background:linear-gradient(45deg,#e1ecf1 35%,transparent 36%),linear-gradient(140deg,#253f68,#a9cbdc)}
 .music-cover[data-track^=variation]{background:repeating-linear-gradient(120deg,#f1d6b1 0 5%,#5f3646 6% 12%)}
 .music-cover[data-track=variation25]{filter:hue-rotate(200deg)}
 .music-cover[data-track=breeze]{background:radial-gradient(ellipse 80% 49% at 77% 100%,#327770 98%,transparent),radial-gradient(ellipse 75% 60% at 9% 94%,#89bd94 98%,transparent),linear-gradient(#79ccde,#fcf8cc)}
 .music-cover[data-track=moonlight]{background:radial-gradient(circle at 66% 28%,#fff2ca 0 12%,transparent 13%),linear-gradient(35deg,#3b3168 35%,transparent 36%),linear-gradient(145deg,transparent 63%,#7567a3 64%),linear-gradient(#272752,#c69ad6)}
 .music-copy{display:grid;gap:2px;font-size:max(14px,.875rem);line-height:1.4;font-weight:400;color:#625d6b}
 .music-copy strong{color:#211e2a;font-size:max(16px,1rem);display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
 .journal-music .music-play{flex:none;width:40px;height:40px;border-radius:50%;padding:0;background:#f4f2f7;border:0;color:#392758}
 .journal-music .music-play::before{content:'';display:inline-block;width:14px;height:16px;background:currentColor;clip-path:polygon(8% 0,100% 50%,8% 100%);vertical-align:middle}
 .journal-music .music-play[aria-pressed=true]::before{clip-path:polygon(0 0,35% 0,35% 100%,65% 100%,65% 0,100% 0,100% 100%,0 100%)}
 .journal-music .music-play[aria-busy=true]::before{box-sizing:border-box;width:18px;height:18px;clip-path:none;background:none;border:2px solid currentColor;border-right-color:transparent;border-radius:50%}
 @media(prefers-reduced-motion:no-preference){.journal-music .music-play[aria-busy=true]::before{animation:music-loading .75s linear infinite}}
 @keyframes music-loading{to{transform:rotate(360deg)}}
 .music-selected-actions:not([hidden]){display:flex;align-items:stretch;gap:6px;flex-wrap:wrap;margin:6px 0}
 .music-sheet .music-selected-actions .music-current-choice{flex:1 1 10em;min-width:0;min-height:44px;margin:0;overflow-wrap:anywhere}
 .journal-music .music-remove{flex:0 0 auto;min-height:44px;margin:0;padding:4px 10px;font-size:15px;background:transparent;color:#84433f;border:1px solid #d9c4c2;border-radius:10px}
 .journal-song-credit:empty,.journal-music>p:empty{display:none}
 .music-clip{text-align:center}
 .music-sheet p.tiny{line-height:1.6;word-break:keep-all;overflow-wrap:anywhere;margin:8px 0 0;text-align:left}
 .music-sheet .music-clip p.tiny{margin:8px 0 0}
 .music-sheet .music-back,.music-sheet .music-current-choice{background:#f3eff9;color:#55377c;border:none;box-shadow:none;min-height:42px;border-radius:12px;font-size:14px;width:100%;overflow-wrap:anywhere}
 .music-sheet .music-back{display:block;width:auto;background:transparent;padding:0}
 .music-current{display:grid;grid-template-columns:52px minmax(0,1fr) 48px;align-items:center;text-align:left;gap:10px;margin:4px 0 12px}
 .music-current .music-cover{width:52px;height:52px;border-radius:10px;object-fit:cover}
 .journal-music .music-current .music-copy strong{font-family:Georgia,"Gowun Dodum",serif;font-weight:400;font-size:max(18px,1.125rem)}
 .journal-music .music-current .music-play{width:48px;height:48px;background:#624886;color:white}
 .music-current .music-copy,.music-row .music-copy{min-width:0;overflow-wrap:anywhere}
 .music-bounds:not([hidden]){display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:12px;margin:8px auto;max-width:360px}
 .music-bounds input:focus-visible{outline:2px solid #684799;outline-offset:1px}
 .music-bounds label{display:flex;flex-wrap:wrap;align-items:center;gap:5px;min-width:0;font-size:16px;color:#453950}
 .music-sheet .music-bounds input{width:5em;max-width:100%;flex:1 1 4em;min-width:0;min-height:44px;padding:6px;margin:0;font-size:max(16px,1rem);text-align:center;box-sizing:border-box;border:1px solid #aa9bbd;border-radius:10px;background:#faf8fc;color:#392758;font-variant-numeric:tabular-nums}
 .music-lengths{justify-content:center;flex-wrap:wrap;gap:6px;margin-top:10px}
 .music-lengths .music-length{min-width:52px;min-height:44px}
 .music-clip .tiny:not([hidden]){display:block;margin-top:3px}
 .music-sheet .music-pick{border-radius:12px}
 .music-wave{position:relative;touch-action:none;height:60px;margin:14px 0 6px;isolation:isolate}
 .music-credit{flex:1 0 100%;display:block;word-break:keep-all;overflow-wrap:anywhere;color:#554b5d;font-size:14px}.music-credit:empty{display:none}.music-credit a{text-decoration:underline;color:#52388a}.music-bars{border-radius:6px;background:#eee7f4;display:flex;align-items:center;justify-content:space-between;height:100%;gap:1px}
 .music-bars i{flex:1;border-radius:3px;background:#937bb6}
 .music-wave .music-window{min-width:5px;position:absolute;top:0;bottom:0;border:3px solid #694696;border-inline-width:5px;border-radius:10px;background:#8360b51c;box-sizing:border-box}
 .music-wave .music-cursor{position:absolute;top:0;bottom:0;width:2px;background:#231734}
 .music-wave input[type=range]{position:absolute;inset:0;width:100%;height:100%;opacity:0;margin:0;cursor:grab}
 .music-wave:focus-within{outline:2px solid #52388a;outline-offset:3px}
 .music-timeline{display:flex;align-items:center;justify-content:space-between;gap:8px;color:#655c6c;font-size:12px;font-variant-numeric:tabular-nums}
 .music-clip output{font-size:14px;font-weight:600;color:#52388a;font-variant-numeric:tabular-nums}
 .journal-music p:empty{display:none}
 @media(max-width:540px){
  .journal-music .music-sheet{margin:auto 0 0;border-radius:22px 22px 0 0;padding:12px 14px max(16px,env(safe-area-inset-bottom))}
  .journal-music .music-library{height:min(700px,calc(90dvh - 88px))}
 }
 .diary-compact-dialog .diary-rich-editor p,.diary-compact-dialog .diary-rich-editor div{margin:0!important}

 .diary-compact-dialog[id='studentJournalPage'] .diary-topic-box{padding:8px 10px!important;margin:5px 0 6px!important;line-height:1.5}
 .diary-compact-dialog[id='studentJournalPage'] .diary-topic-box .tiny{font-size:13px;line-height:1.5;color:#655c6c}
 .diary-compact-dialog .diary-recordings-header{justify-content:flex-start;gap:4px;font-size:12px}
 .diary-compact-dialog .diary-saved-recordings{margin:2px 0 0;padding:2px 0 0}
 .diary-compact-dialog .diary-recordings-list[hidden]{display:none!important}
 .diary-compact-dialog .diary-seek{display:flex;align-items:center;gap:6px;min-width:0;margin:0!important;padding:0!important;flex:1 1 135px}
 .diary-compact-dialog .diary-seek input[type=range]{width:100%!important;min-width:50px;max-width:none!important;margin:0!important;accent-color:#79649f;flex:1}
 .diary-compact-dialog .diary-seek span{font-size:11px;white-space:nowrap;font-variant-numeric:tabular-nums}

 /* Journal page only: stronger contrast and comfortable writing, without enlarging archive or teacher dialogs. */
 #studentJournalPage.diary-compact-dialog .diary-topic-box{background:var(--studio-notice-bg,#f3f4f6);border:1px solid #d1d5db;box-shadow:none;border-radius:10px;padding:0 12px!important;margin:6px 0 8px!important;color:#1f2937;line-height:1.6;min-width:0}
 #studentJournalPage.writing-focus .diary-topic-box,#studentJournalPage .diary-topic-box[hidden]{display:none!important}
 #studentJournalPage .diary-topic-box summary{display:flex;align-items:center;gap:8px;min-height:44px;cursor:pointer;list-style:none}
 #studentJournalPage .diary-topic-box summary::-webkit-details-marker{display:none}
 #studentJournalPage .diary-topic-box summary::after{content:'';width:9px;height:9px;flex:none;margin:0 4px 4px auto;border:solid currentColor;border-width:0 2px 2px 0;transform:rotate(45deg)}
 #studentJournalPage .diary-topic-box[open] summary::after{transform:rotate(225deg);margin-bottom:-4px}
 #studentJournalPage .diary-topic-box .journal-prompt{font-family:var(--studio-display-font,Georgia,'Gowun Dodum',serif)!important;font-weight:400!important;font-size:1.125rem;line-height:1.4;font-synthesis:none;min-width:0;overflow-wrap:anywhere}
 #studentJournalPage .diary-topic-box:not([open]) .journal-prompt{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
 #studentJournalPage.diary-compact-dialog .diary-topic-box[open]{padding-bottom:8px!important}
 #studentJournalPage.diary-compact-dialog .diary-topic-box:not([hidden]) ~ .diary-title-field input{margin-top:0!important}
 #studentJournalPage.diary-compact-dialog .diary-topic-box .tiny{color:#374151;font-size:14px;line-height:1.6}
 #studentJournalPage.diary-compact-dialog .diary-title-field{display:grid;grid-template-columns:minmax(0,1fr);gap:4px;margin:8px 0!important;font-size:15px;color:#111827}
 #studentJournalPage.diary-compact-dialog .diary-title-field textarea{width:100%!important;min-height:42px;padding:8px 11px!important;border:1px solid #9ca3af;border-radius:8px;color:#111827;background:#fff;font-size:16px;line-height:1.5}
 #studentJournalPage .diary-rich-wrap{gap:5px}
 #studentJournalPage .diary-writing-heading{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:4px;min-width:0}
 #studentJournalPage .diary-writing-heading h3{font-size:15px;margin:0!important}
 #studentJournalPage .diary-writing-heading .journal-format{min-width:0;max-width:100%;margin:0;flex:0 1 auto}
 #studentJournalPage .diary-writing-heading .journal-format[open]{flex:1 0 100%}
 #studentJournalPage .diary-writing-heading .journal-format>summary{display:flex!important;margin-inline-start:auto;align-items:center;justify-content:center}
 #studentJournalPage .diary-rich-toolbar{background:var(--studio-toolbar-bg,#f8f9fa);border-color:#d1d5db;gap:4px;padding:5px 6px}
 #studentJournalPage.diary-compact-dialog .diary-rich-toolbar :is(button,select,input[type=color]){min-height:44px!important;height:44px!important;font-size:16px!important}
 #studentJournalPage.diary-compact-dialog .diary-rich-toolbar input[type=color]{width:32px!important}
 #studentJournalPage .diary-rich-editor{min-height:clamp(150px,26dvh,240px);padding:16px 20px;border:1px solid #a5a7b2;border-radius:10px;background:#fff;color:#1f2937;font-size:18px;line-height:1.8;letter-spacing:0}
 #studentJournalPage .diary-rich-tail{min-height:72px}
 #studentJournalPage :is(.diary-rich-editor,.diary-title-field textarea,.diary-date-row input[type=date]):focus{outline:2px solid #79649f;outline-offset:1px;border-color:#79649f}
 #studentJournalPage.diary-compact-dialog .diary-study-actions{gap:8px!important;margin:6px 0!important}
 #studentJournalPage.diary-compact-dialog .diary-study-actions :is(button,select){min-height:44px!important;padding:6px 10px!important;font-size:16px!important;margin:0!important}
 #studentJournalPage.diary-compact-dialog .diary-study-actions .journal-editor-meta{min-width:0;flex:1 1 auto;justify-content:flex-start;gap:6px 10px;margin:0}
 #studentJournalPage.diary-compact-dialog .journal-editor-meta .diary-save-status{margin:0;min-height:0;text-align:left;overflow-wrap:anywhere}
 #studentJournalPage.diary-compact-dialog .journal-editor-meta .diary-save-status:empty{display:none!important}
 #studentJournalPage.diary-compact-dialog .journal-editor-meta .journal-correction-actions{display:flex;align-items:center;gap:8px;margin-inline-start:auto}
 #studentJournalPage.diary-compact-dialog .journal-correction-actions:not(:has(button:not([hidden]))){display:none}
 #studentJournalPage.diary-compact-dialog .journal-editor-meta button[data-study-icon=refresh]{min-width:44px!important;padding:0!important}
 #studentJournalPage.diary-compact-dialog .journal-save-controls{display:flex;align-items:center;gap:6px;flex-wrap:wrap;max-width:100%;justify-content:flex-end}
 #studentJournalPage.diary-compact-dialog .journal-save-controls .journal-delete-action{margin-right:0!important}
 main.wrap #studentJournalPage.diary-compact-dialog .diary-title-field textarea{padding-inline-start:0!important}
 main.wrap #studentJournalPage.diary-compact-dialog .journal-media-tools>.check{padding-left:0}
 main.wrap #studentJournalPage.diary-compact-dialog .diary-editor-heading>.journal-writing-focus{margin-left:auto!important}
 #studentJournalPage.diary-compact-dialog .journal-mood-options button{font-weight:400!important}
 @media(max-width:390px){
  /* Leave room for wider fallback fonts and a non-overlay scrollbar. */
  main.wrap #studentJournalPage.diary-compact-dialog .diary-editor-heading{--journal-gap:4px}
  main.wrap #studentJournalPage.diary-compact-dialog .diary-editor-heading>.diary-date-row>button.primary:not([hidden]),
  main.wrap #studentJournalPage.diary-compact-dialog .diary-study-actions .journal-save-controls :is(button,select):not([hidden]){
   padding-inline:5px!important;min-width:44px!important
  }
  main.wrap #studentJournalPage.diary-compact-dialog .journal-save-controls{gap:4px}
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
   :is(#studentJournalPage,#sevenBeatitudesFeed) .journal-song{
    display:flex;align-items:center;gap:6px;box-sizing:border-box;
    flex:none;width:fit-content;max-width:42%;min-width:44px;min-height:44px;margin:0;padding:0 4px 0 0;border:0;border-radius:6px;
    font-size:max(16px,1rem);font-weight:400!important;line-height:1.35;background:transparent;color:#5d457c;box-shadow:none;text-align:left;white-space:normal
   }
   :is(#studentJournalPage,#sevenBeatitudesFeed) .journal-song span:first-child{
    display:block;min-width:0;overflow:hidden;white-space:nowrap;text-overflow:ellipsis
   }
   :is(#studentJournalPage,#sevenBeatitudesFeed) .journal-song span:last-child{display:grid;place-items:center;flex:none;max-width:100%;overflow-wrap:anywhere}
   :is(#studentJournalPage,#sevenBeatitudesFeed) .journal-song[aria-pressed] span:last-child:empty{
    order:-1;width:16px;height:16px
   }
   :is(#studentJournalPage,#sevenBeatitudesFeed) .journal-song[aria-pressed=false] span:last-child:empty::before{
    content:'';margin-inline-start:2px;border-block:7px solid transparent;border-inline-start:11px solid currentColor
   }
   :is(#studentJournalPage,#sevenBeatitudesFeed) .journal-song[aria-pressed=true] span:last-child:empty::before{
    content:'';width:11px;height:11px;border-radius:2px;background:currentColor
   }
   :is(#studentJournalPage,#sevenBeatitudesFeed) .journal-song:hover span:first-child{text-decoration:underline;text-underline-offset:3px}
   :is(#studentJournalPage,#sevenBeatitudesFeed) .journal-song:focus-visible{outline:3px solid #624886;outline-offset:2px}

 :is(#studentJournalPage,#sevenBeatitudesFeed) .journal-song[hidden]{display:none!important}
 #studentJournalPage .journal-song-line:has(>.journal-song:not([hidden])){
  display:flex;align-items:flex-start;flex-wrap:nowrap;min-width:0;gap:8px
 }
 #sevenBeatitudesFeed .journal-song[aria-pressed] span:last-child:not(:empty){font-size:15px;word-break:keep-all;white-space:normal;flex-shrink:1}
 #studentJournalPage .diary-title-field .journal-song{margin-top:2px}
 #studentJournalPage .journal-song-line:has(>.journal-song:not([hidden])){gap:clamp(8px,100% - 304px,40px)!important;border-bottom:1px solid var(--studio-surface-border,#d1d5db)}
 #studentJournalPage.diary-compact-dialog .diary-title-field:has(>.journal-song:not([hidden])) textarea{
  flex:0 1 auto;width:auto!important;min-width:0;max-width:100%;border-bottom:0!important;margin:0!important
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
 [data-journal-layout="letter"]{--journal-line:double;--journal-width:3px}
 [data-journal-layout="scrapbook"]{--journal-line:dashed}
 [data-journal-layout="handwritten"]{--journal-line:dotted;--journal-width:2px}
 [data-journal-layout="editorial"]{--journal-radius:0;--journal-width:2px}
 [data-journal-layout="botanical"],[data-journal-layout="lavender"]{--journal-inset:inset 0 0 0 3px white,inset 0 0 0 4px var(--journal-edge)}
 [data-journal-layout="daydream"]{--journal-inset:inset 0 0 10px #d1e8fa}
 :is(.diary-rich-wrap,.journal-shared-text,.journal-original,.diary-corrected-card,.journal-border-sample)[data-journal-layout]:not([data-journal-layout="plain"]){
  --journal-corner:clamp(22px,5vw,36px);
  background-color:#fff;background-image:var(--journal-art),var(--journal-art-bottom);
  background-position:left top,right bottom;background-repeat:no-repeat;background-size:var(--journal-corner) auto;
  border:var(--journal-width,1px) var(--journal-line,solid) var(--journal-edge);border-radius:var(--journal-radius,8px);
  box-shadow:var(--journal-inset,none);box-sizing:border-box;min-width:0;
 }
 #studentJournalPage .diary-rich-wrap[data-journal-layout]:not([data-journal-layout="plain"]){padding:clamp(6px,2vw,18px)}
 #studentJournalPage .diary-rich-wrap[data-journal-layout]:not([data-journal-layout="plain"]) .diary-rich-editor{background:transparent;border-color:transparent}
 .journal-shared-text[data-journal-layout]:not([data-journal-layout="plain"]),.journal-original[data-journal-layout]:not([data-journal-layout="plain"]){padding:var(--journal-corner);display:flow-root}
 .journal-rich-fragment{display:flow-root;white-space:pre-wrap;overflow-wrap:anywhere}
 .journal-picker>.studio-dropdown-panel{width:min(20rem,calc(100vw - 28px));padding:var(--studio-menu-inset,1px);margin:0;text-align:left}
 .journal-decor-tabs,.journal-border-list,.journal-sticker-categories{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:0}
 .journal-decor-tabs{border-bottom:1px solid #ded9e6}
 #studentJournalPage .journal-picker [hidden]{display:none!important}
 #studentJournalPage .journal-mood>summary.journal-media-action{cursor:pointer;border:1px solid #d2ceda;border-radius:7px;background:#fff;padding-inline:7px;gap:6px}
 #studentJournalPage .journal-mood>summary.journal-has-mood{
  background:#f1ecf8;color:#5e477c;border-color:#c9bbdb;box-shadow:none
 }
 .journal-mood-icon{display:block;flex:none;width:22px;height:22px}
 #studentJournalPage .journal-media-tools .journal-mood-icon{width:22px;height:22px}
 .journal-mood-badge{
  display:inline-flex;align-items:center;gap:6px;width:fit-content;max-width:100%;min-width:0;justify-self:start;
  padding:3px 8px;border:1px solid rgba(79,65,98,.22);border-radius:8px;box-shadow:none;
  background:rgba(255,255,255,.75);color:#362f41;font:400 15px/1.35 var(--studio-ui-font,sans-serif);
  box-sizing:border-box;vertical-align:middle;overflow-wrap:anywhere
 }
 .journal-original>.journal-mood-badge{margin-block-end:6px}
 :is(.diary-feed-heading,.journal-preview-heading) .journal-mood-badge{margin-inline-start:3px;vertical-align:middle}
 .journal-preview-heading>strong{max-width:100%;overflow-wrap:anywhere}
 #studentJournalPage .journal-mood>summary::after{content:"";width:6px;height:6px;margin:0 2px 3px 1px;transform:rotate(45deg);border:solid currentColor;border-width:0 1.6px 1.6px 0}
 #studentJournalPage .journal-mood-panel.studio-dropdown-panel{width:min(46rem,calc(100% - 16px))}
 .journal-mood-options{display:grid;grid-template-columns:repeat(6,minmax(0,1fr));gap:0}
 #studentJournalPage .journal-mood-options button{gap:6px}
 @media(max-width:750px){.journal-mood-options{grid-template-columns:repeat(3,minmax(0,1fr))}}
 @media(max-width:385px){.journal-mood-options{grid-template-columns:repeat(2,minmax(0,1fr))}}
 #studentJournalPage .journal-picker button{
  display:flex;align-items:center;justify-content:flex-start;gap:var(--studio-menu-icon-gap,4px);min-height:44px;height:auto;width:100%;min-width:0;
  margin:0;padding:2px var(--studio-menu-item-x,5px);font-size:15px;font-weight:400;line-height:1.3;text-align:start;white-space:normal;overflow-wrap:anywhere;
  color:#2c2936;background:transparent;border:0;border-radius:5px;box-shadow:none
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
 #studentJournalPage .journal-picker .journal-decor-tabs button{justify-content:center}
 #studentJournalPage .journal-inline-media-actions,.journal-media-pair{display:flex;align-items:center;gap:var(--studio-control-gap,8px)}
 #studentJournalPage .journal-inline-media-actions{flex-wrap:wrap}
 .journal-media-pair{white-space:nowrap}
 #studentJournalPage .journal-inline-media-actions :is(.journal-media-pair>span,button){
  font-size:var(--studio-ui-control-font,16px);font-weight:400!important;font-synthesis:none
 }
 #studentJournalPage .journal-inline-media-actions :is(.journal-media-pair>span,button:not([aria-label])){
  font-family:var(--studio-display-font,"Gowun Dodum",sans-serif)!important
 }
 #studentJournalPage .journal-inline-media-actions button{min-height:var(--studio-ui-control,44px);min-width:var(--studio-ui-control,44px);width:auto;margin:0}
 .journal-inline-positions button[aria-pressed="true"]{background:#e9e2f4;color:#403451;border-color:#9c87b8}
 .journal-sticker-grid{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:0}
 #studentJournalPage .journal-picker .journal-sticker-panel button{justify-content:center;text-align:center;font-weight:400!important}
 #studentJournalPage .journal-picker button.journal-sticker-choice{flex-direction:column;gap:1px;padding:4px 1px}
 [data-journal-sticker]{display:inline-block;width:3.25em;height:3.25em;vertical-align:middle;position:relative;white-space:normal;user-select:all}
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
 .diary-rich-editor :is([data-journal-photo],[data-journal-sticker]){touch-action:none;cursor:grab;user-select:none}
 .diary-rich-editor :is([data-journal-photo],[data-journal-sticker]):active{cursor:grabbing}
 .diary-rich-editor :is([data-journal-photo],[data-journal-sticker]):focus-visible{outline:2px solid #78629c}
 .journal-rich-fragment [data-journal-placement]{pointer-events:none}
 .diary-rich-editor [data-journal-sticker][data-journal-selected]:not([data-journal-placement]){z-index:1}
 .diary-rich-editor .journal-sticker-resize{
  position:absolute;width:var(--studio-ui-control,44px);height:var(--studio-ui-control,44px);display:grid;place-items:center;clip-path:circle(50%);
  cursor:nwse-resize;touch-action:none;user-select:none
 }
 .journal-sticker-resize:is([data-turn="90"],[data-turn="270"]){cursor:nesw-resize}
 .journal-sticker-resize::after{
  content:"";display:block;width:24px;height:24px;border:2px solid white;border-radius:50%;
  background:var(--studio-ui-accent,#655087) url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Cpath d='M6 6h6M6 6v6M18 18h-6M18 18v-6M6 6l12 12' fill='none' stroke='white' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'/%3E%3C/svg%3E") center/20px no-repeat
 }
 #studentJournalPage .journal-inline-media-actions .journal-inline-positions:not([hidden]){display:contents}
 #studentJournalPage .journal-inline-media-actions :is(button[aria-label]:not([data-layout])){width:44px;padding:0;font-size:20px}
 #studentJournalPage .journal-reading-mode .diary-rich-editor:has([data-journal-placement]){min-height:clamp(150px,26dvh,240px);overflow:visible}
 .journal-reading-mode .journal-rich-fragment:has([data-journal-placement]){min-height:0;overflow:visible}

 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-photo]:not([data-journal-placement]){width:100%;max-width:100%;height:auto;max-height:420px;object-fit:contain;display:block;border-radius:6px;margin:8px auto}
 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-photo="left"]:not([data-journal-placement]){float:left;width:43%;margin:4px 14px 8px 0}
 :is(.diary-rich-editor,.journal-rich-fragment) img[data-journal-photo="right"]:not([data-journal-placement]){float:right;width:43%;margin:4px 0 8px 14px}
 [data-journal-selected]{outline:2px solid #78629c;outline-offset:2px}
 .journal-inline-media-actions button[hidden],.journal-inline-media-actions[hidden],.journal-inline-positions[hidden],.journal-sticker-panel[hidden]{display:none!important}
[data-journal-layout="botanical"]{--journal-art:url(data:image/png;base64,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);--journal-art-bottom:url(data:image/png;base64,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)}
[data-journal-layout="lavender"]{--journal-art:url(data:image/png;base64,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);--journal-art-bottom:url(data:image/png;base64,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)}
[data-journal-layout="daydream"]{--journal-art:url(data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAMAAAADACAYAAABS3GwHAAAoH0lEQVR42u19WWLjSq4lgAhSrp30Qt8O3yb6q+tOaYlkBE5/BGIgNVGynHbejFPla1tK2xKJGScA/p///b//h7bgK5/pyvdfDX7weyIiXPked56nB3/XpQ+98vX2Z/b87e9w3dvPvPleNo/zhX9nbxIEApRUFRojdFkQ5xnzdMT8/kPnH//o8a8/4/GvP+L7n//V9z/+G9///H/h+Ocf8fjnH3r6+694+ufvOB/fEU4nhGVCDAs0BECVABBhfTHl5hvEL3ZDvosCXnqe7zx3S2n5mxkd3mEkH71WXL9I/6uPpz/H6SFmImZmZsof9oU9zekrbl/q9QvoV8LMjYDfe0P4pt7g2mvlG8r7EevfXjtsvuYr14qv/G6+8Jpx5W98R2W/5AH4htJc+30mwSbKJvQm3Una04NsIp9Upv5AVYaqQVfgr94oXFAI3LhRHfsF9JqhwZXnbynJVwn9tfCH7gj8jT/CJRRqf6L8EnDze6vYc32sCv+Z1DOnXwuiVRjkd134awrxK3qDr1AGvuKReIfHuuWJ+JMV4V64wjfCtXtx/7Ww78J7bEKd1dd04bGVUuyAv3jxrgk/7tzcr1IE7PBKuCNQHwl/bt3EW9eSH3hPt147f/A1771nvDMBvhfq8I3rxkyMEtLXbIBTAJSeMPvPbThUBJ+JCPnn8kO44p79zfiYd3qDHhbdVgZ+8LrwpvhwzcjgA8L8rHLwEwrwjEIQE7U5QBZo4pLzrj5Tmy+c/9x1D3AtBNob4/awaJ8HvWf5dCP4l5Rhb2Hi1aHPswpwLzG+k1+00Xxr+HNC3CQDRTN483P3ZPB6CEQ7XPmemPd3VQS+kVtdgtwR4FsW/7Ou8S2LvdcD3EqG+YMviulGQrE3B3g0ybpVIboXFn2mIuzJA766KsQPvq5Xlz0fvSaPWn6i+6VP3vk677/1l1yZ232AvfHmnkS6e4T9CfA2FNp7L16V7NKO2H2vAuzJAR5SYWDToEUqa2IbPO66TP6qK72X9D4S996ryvwsr/Bd8oFbnuqRKhLtzN0evc57c4BbodDDSe/2xhltAVnG8/dYP7/6t1U3qOjE7evirwrnszXmewrzSH37GYG/F75996R4z899Voh0TwH2CPsLhH8tu8jCDCApAgBAy9f21FZJ9vkBvztmx4PWZo914hdGd7zD+n+lMtxKiveGRPdCKfwEJdgT2z+d9GIV+mWBBtQEXAkKSsQ2TY+rPVb+LUBZGSg7EVy9OP5uNeGWIjxike79/EcF8tF84ys4NfcoJ/eu5SXh/5kegJ4U/AeSXzShfhbkYu0VSEqgBM3C33yUMKgNkR7JAfZaz1dYa9z5/qOKQHeqUl+ZkD/iDa4J/c/2AHvDmmdLnRa/Zy3I5GiT/EbgI1QVqpE0pq+hEfb8yiNgrVUPKMAe4fhISPTsz34Wnq2/v0oJ9oZwj/6On+UVPmL1L3qBEtwTVEk1f47QqASNpFGhal8XD1C8QJMcJFeQH956Bf9waPFISPTsBX70pmLn7/luJdg9iTroNmnsMz3Ang72qwS/pLzmAdAmuQpopOIBYkxWP0ZoTM8lr2BewBQBQEmq9+UAj1hJfIFwfMSS742tv7pK9JHX9Irq2b1Ynq4kwx90wVhVPy2W15z4plNiiJE0JoufPkcyxViHPm1LAM/kAK+IvXHFkn2moOFJYcGdn+cvUvif1dn+ao+IRglKEGRZgKIku8XCxxrzm+UnpDiJ0geaPsCzOcC9F/yRgxqfpQx4Mib+bscNb1ll+glGZE95+tWVKNTqT+lnATWcaRShqQTR1vKjrSTtgP/YC77jRvGgMj1LmcCOm7mn3PgrKMIrq2S3/u6eBJtfX8zIwrtpbAFm2dGGRmed4cf/nv80C4IbSfI15XhWEPEBIXuUtvxVinAvRPtoMeOZys8rOtOlXEm17dskBNYErtXRWxdhdQSY17xoXHZZ/kUqe/tGfbbwYIdC7qmqPHpw5SuV4RWJ9isS9T3537M3FJelvBwAYCZioTohQtKHSPmeWNO/ZxCBCbzWIf+pQviKyQY/I/ncS+n+zrgXhux5fG/z66cYOC6DH+opMPsQIZEk6OKERRyJc8wiLCLM6Tnkf4/0H1D6P4G59AM+JwTaax2+SyPsmif4Tq/tVZ7hEW/5aMXqJQ3OeqQxT3lgYWYWEnHELgm7eJ8+3EDpsyfnPUXnSZwncYE1OrAoccoVmMAAEzFQlMB/2k3BE8rxVUL3LFvzuyjs3vuAO2Hq3mIB3cgnPhgOFZY154PuQswCdsLsHDuXBN/5gZ0f2A8Du2FkVz4vHMNC4jzERTaOkJWWwLnXlt+o/9QbdI+Ds+dC8Qet2t6bwvT9O8fPGBuiy32OjyTF2GlAHlboWlYqMb2IWX3PznkSP7DzI7lhZD8e2I0H8eMBfjxIXGbEZWEXAmmMLBpLiVQBMEBEyuYLCEyfrAB7qzt44GK/Il+4pwS/SlJ8L67HDgWgJ5T+keT3UYVgztYfOdYXcSzOQ/zAbhjYj6P48YDh8MbhMHGcJ4nzjLgsEkMgjUERI6cuce4lKDOANHxACcTEnxoCPZNwfUbyu2f62iNh0SsrM591fa9Z/3sh0KNKf+vM895QiJMgov2uVnWYxZE4D+e9Cf+B47jwcJglLjPC20xm+SWGAI2B00fkRJXQNgxiBWDlIwD0kxXgXhj0sxTvUcrE3nMF/A2u4y3rjweuyV5FeCakvKoIqfKfhV9EAKvwOD+QH0bWceF4OHAM/+EhLJKmPyfhjzGIxkAaIyEqGU+CtXaPweWcQeoP+G9nvT4iTHu6pvcO/D96yP/Rv/+qMGdvvH9NAfYo8F6P8OEcIM1ugyW/AKOUO1PFhyQquSGwjwfWEEVDIA0BMQTREMisPyFEaIy8+ihM0sISBROYlPB9FOAzQ6A98f3e+PVRDj5+4vXBjvh/z/S/Z5R377W64wUIuQIkYAazODjnCV4JOrKqio+qmmJ80RgIMVJMgk8aImJMytGEQ5QIdEkRSIWUQWCl76sAnyEwz3arH4lt+ScbBTyhAI/OK3p0pOMjXgBXFCF7AIAhjpz31YpHZcQodjaAEaPEGKFV8KHBwqGSFJsi2O9gKJiZ/YduAh547rsqAj3hvh/tiD7LfMWD92CPAtwqh74yn3lUGWBhkOUC1vIFCUicIwLY+UKGYxNk0aikMWqMUTRtg5EYFsRlIfvMMSysIXCMgVQjOCkAM4DfxwO8Ig+4VwW61yjCk6/1kbj/mdLnPQ/5kcrQQ++tyQUKuU1IhJhcKuQ4AjcKwGphkIZgyfCCuMzWE5hzeZTjsrDzKSxCjAQRsIJ+TwW4pxAfsXqfFf9jpwLsifvv5UgfCYNe8N44bbMw5puAhIgBFucTU3oA20F5Vo2kIbJZfgrLjDjPCPMsYZ7h54nDMrNfRo5hYQkeKpFYIrEo+99e6G9VPD5r2vJnhD6PhDt7Kln8E67/3dgp8+EEIvlJkMNApCCMKqpRc9gzLDOHeebwNsswTQjTicN4ED9MCMPAbvEcnWNxjjQ6YtYHQ6BfPf6/d7M/YxbnZya8tEPw8cB7/+xTZ3vDMqr5AGVPIAIhEMExHAjek9MBfoisY6AYFonLG4Z5ljCfEA4H9ocD++mQeEJ+YHEDi/MsEiBOCCo9BNrlDT6iCM/+3DMKsEe4HhHsz+ZGYUc+wNxERgIWInEgAAyN7HQgHwaKw8hxPLAbE0co84TcMMINIzvv2XlP4hyxE+aYeEb+JS/237BCdS9l4md6B7zwHuABBedPeA/Y+douJsVpEwxEmAlgOBYB4DyLiyR+gDFCxY8m8OMofhiRWKIDOz+kpppzLOKQD810D3Av/v2sOUgfVYBnBP9ZY/CZ7+3ue2RiTtSFdD5AUq9YhNk5iHNkZwPghoGcN1q0t6/9kCx/OT/giEXMm+z1AP926/9RRbj2/j+qJHiRYtAXK8Ez1akr4RATJwEGICKszpGII+d8iu+TwKeY36dDMuKS4Is4YkkeQERIuecAzyvCJQH/qjIofSMjdI97RE++7swaXa1CFRIWyla9hDjOs3g7NZYVwzlm5zgdpWQiEaa7IRAe+P67W39+sSLcU4Zn/zY+4bmvEP5HrP+j5zjykTFmkNRzwiyunBVOXztml88IO3tcEs2aE+HO/xbC/5ke4Vb489Hrgxf9m1/hmj4SCuWlqHlPMNsheOEq5NuPJPR5tyryzmH/cPntdxX+W5b/KwQTv+D1ejoHuGBcmOuh+bwfm89gZ4rz12XBNuWN2v7xQUY9NXhYGX4Hgd97/uDDoezqBFm98FzI1HRzau/m4dflAB2vOxCDf+E1eZX1PxN++2XIk35wW/twSQGeiTW78P+7hZm/8XtGowhlIG6eIbpCniGKdl9GuzdAuvB3fGr156XyUpddmPDnNTJ1P8B2b1idKI1me0wZrNtzgI4LCeYLQpxbhhMvUDSz6lQW6G3WJWkk1QjEslvsTBkAkAeww/vxv8NKcZfvs9t5bbH1JWXYSxfHC4V+G/vnxRkAEZQUaVsMVKEx2keAhohyPDKGtFYpLdUjKCgtHgM8Kc7eNDbvmBnfWxletSG943XJ+ys71at4H2Ulkq1NgmpEzIIeFsQQkMalBLJBWWhWKqUNkzYqxatG2En8zZtnIk6NZ6A+xs0Io18uwURXjJcJ/CMd3g/xobaW38KXdmdYCEnYyzngGTHY10kh8r9B9hZ5y4zXEM2blc0CxrMgImIQlwUDzNk7WC32yxRht3XBHZovd6HfkwPwlYt9q/a/+sxPKsJa+EkVKdE1K16tvk2HmzXMc1KAedaQJsalj7BQCZFyPgCQ12VBGUedx1EUD1A6aETCaZpo0oO1IvxMJbhZkcL5U7h1/5snmX9Poecd9gBkCyYuXVvcFnxsrvNew4Ot8KPuBa5WH3FZEJYFYZkR5nweeEKYJ8R5UlMMC4vK1LiyZM+HeUYJf8oCAubEr7AJXSzEYEZqK6MMME2O4ed5g6vCv12eg9Vz4O3l5/WP26x4bsO/jtUFL2FwWzTBxY1GnB1v/qGznJLO884z5ar7gtEuxctJroU6FJYk7GGaNEwnLNNJl+mEME3pY56yB4DGJXmMtGg7hUBhOqmNo+aGWQdm5oZMxOIcmMEkiXxEwiASstUbn+8NcEfwcx8Q2D5RFYCbK15ymrpSCq3F+td6BDyWTgHrgATNRUZj/YHmH3H5lmuJiYnRZpH1GuP875XGVtkVHEljNMFfzPLPmgQ9CX0S/iPCyb5PnkDDMkOXlBznMAiIAJT8fHzPzDikeex24EAcxImdoHFpmpZk7jWYIcRC9nP0ed7gotVHvVbFCjUNjiL/G79sQm+RnE0gK/yREvnl0dn/HiXAuTy3IQ1fzp+wcadlgTWwWmjdsA9qsdlCIC4H2y2fbJfXAXz+94F875r6fqrixBzypDCnCP3piOX0rvPxHcvxmL6fjhqmk4ZpSmHRMueyaNMTAPz0/iMy0craswjsYAHEOxbnYAcLCKqUlSJtXxKS7A1ADH5RkrxX8O1ulKaIVQqqMjS3kts8p/F46XBFPnpKK2X+ZZUAGwN+7kIbmUMb9RWPynb1GuoA5QpMs4wa2iznXVl+rmvtOB1A4SbUrlWK7WvOVh9W7swxfxX+cDrpcjrqcjxiPr7rYh/z8R3zKSvBKf3bZbLyqCXCebM8lPzp7780x/1pFrtN5E2raKiuo/EkfiDxnpx6EqfEcCQirHDEArL/nCfJlxKfvXz56xZ/7SJhVYLK/6iKkH+X2M2QzCHnqvQMIhEYrZAJv7ASrAhjWHPFyg7q6gWQPUKpAqE8tjIwbR2+CL4StNyXdeDD0iy4k9b4UJtHrl969uSrmJ9iCIiW6Ib5pMvphPn4jvn4Q+fju07vPzAlBUjKcDrqcjpZDpCqQRoCkAbllvfgT3//ESnNYie2kCcLf56nUvcvBXZxYJgiCDzBORKAGEmIWMRKp0mmUHsKaxUA35Z6bOQfKzdcbkBpbVfeBxSlzAWCrhUgnx5iIXGSzog6AcSxZI8lgl9TCdpiwMZQFCuOJsRBVYxG6M+eb42KXeMcQkC1ENKybuVYsnLxt+tL63rTrSFs6vxN3G/W36o7y3Qyy/9Dpx//6PTjH53ff+j8/o+aQmA5WQg0TxrmnARbR7gYSsC///WHMnPewMfiHTlvh4uHMS0hG0f2w4H9OIoOI3SI7HRgp0rwjiC+hkWAeTtTBJt2mhYztaYfOzx4exOpEXylVTMk35TU7YNqrApBWuxhuhecXqcTEnUkzhHgiR2IzKMlZZGa2/wKOcFq4TTWgp8tN60WxlHaF1SVIOWvaChnjRFRUAkd7Ppq1Op1axjUntllEbHc0jGLkLBw8cDc5AOl6mO1fiThTzsAForLgjBPqcJzOup8PGI+/qPTj6oE0/uPpAjHd11OpxICxTCXEqhqok/kzfP++Nd/o2kn5xETzntKFn+UNGRo5HhYOIYD+TGwj4E0jqRDJBc9Oa8E9cRO0xsWR8zKpvFN8mMru7mtDlwyYk1FAWfu1/Y+WSkr5qZIzLwPUpsFr7njR7nEyWBhW6NZVm2S80oCT+TA9h/zBjnRNyX4xsvCVsKfvSQZQ9K2o9iurFpaNAFPilD2siej0XReKQtN1EwwK5+TMlxWgCL06TPqZ8kKsIqCCmU5EdmqAiwzhWVGmJICLKd3Xd6PmI7/xPn9h04//sH04584//jHhP+oy+moqRdg4U+x/hFUZAjk3//8b+SydDgJRV09ecBwSFO2/DLLcHhDDIvEcGBTBNZhZI0xDx4CnGMWb4ogtaeQj6FZ1QW8LpLVhA3NjWxuqIU0xgFJlYFg8WEMJcNvXB1lT1APCrHlOJ7FD+QGTy4OgI7squCweEsBhUAQbosWiRf1vRaDrSq/wCaM0MYYZD6MfY2sFFkJ1p6iKEwOLa0ag5irMlkJcg5WlryUkEfSGJIUXTiXlaEYxywX5W+3nd4QStkz1fpPmE9W9Tm+63w0q//jh07vP8wDvOtyes/WP5VAg8X/TQfYLhb597/+G6XU+i3pHQb2w8huPHCYDuIPbzzYuOlhmREPbxzDIhoO7MbA3o+sQ2DxQwqhXIRKHkGR4z/OSRGXGnyuvV/o/pUKzyb2VE1WP20BidCYuB4xLFbrXRBjIkKVem8euC3C4oTytkEX0tK1XBFwKFaMyVP2BCCpSpAe/S5K0HShsoc0I2HVE6B4xwjVNB8/GYcAwP4NGoowbbwESmiZf0+6rplXE9M9IavCZU8vdhA9jSL0nDY92pLrOqGBV2GlhbVaur2l3o84T1imyUqeR7UEOM7Hd+SwZz7+sOdPxfpraJpfTeyflcAf//4jplKmNCFBowCHNxsxPUmY/4OwzDIsCw/LQvGw8BAWjsOBfUheQ7xndYOVTh2XcRRNElRoF5eEqMSvVFdcVo53bmSQsf1KRzA1R2aEVO5SDUviijQegPPCtWEgN47ix+S9oJEVKsUymCcXT9BGCahRgq/3BE3knkNEu16qxUpbSBgSFSB1QqkwJ7UxEjDPSpkoluLwLJD191lJMsbCskRsyqI5BBJhEVeHUpXPjtmMI4lNamg8AFUFaJpes3V2T5ink4bTEfPxqFb7L0nvfHpHOJ00TE31Z01/qBVDM4v+9M+fagqQNDWVPcnbIuIwnzDM/+EwT4hvtnhgTp+HZZa4vLEfZo5jUpg8jk68Z+cc2DTfxtElJcj5AF8IgXK1QtFWd4zFFxHj2jXGZUZYZorLrHGZUAhQSfNTjGqdXRFL8seR/XJADAfJu6Z84sfKure/VgJOM7prYvxVHePWU5ZycBMaxkoUi0uglAQumtiSc/WSOWfSCIXF8xb2lPypeIwIDfZ7Q11HZPlAir20dHiLlc/9o1JaL14gK4A0b6sWM2KMRnJbNOba/3RKXmA6YjlZLmDlzuV01JL0VvoDNbG/FUVQS+Mg8tOPv9skOL3YYWDvR3bjyMP8RmGeeTCNCktaPJA+TxjmSfz4lkZRz3MtmXqLsyVP5LKBpFnrWSrpbpXAETVhT2mEpLDHLorVhJMCTKk2nDkhxgosb14j8uY1EZfmRY4j+8OBh+U/pMEWKkO5oS5KE2SwOIDIMRORpFqvkcXbaIh/WsgDWoeICljJUIGSExkvPgtPuneIS7aMOVwMUDVLjporlHDT4nGsrX+iH8eQE2GCtst+uXh+d0EBuIRBfFEBcpgVw0IaQg6BNHd/w5RKoWE6YjkZB6gQ4GaNYc5bI3PZsxQGtsw9Px1/gNOIOZRExXsOw5i2aswz/DJxXCYJmVmXQiIE8wx+nHiYD+LHgyXPI3s/kAwDu/ymxbOkKV2wujA3fJxN7K9NHKuAudp8Y8NS6K+lMZI6hCcYHbZVgBJysXNkm8bZL29iXkKQFyqnvy+WeAgI5JrmmzhiFcklohIIlXMSn6YIW85TjWNXJDHNBqJ4xkoUmyeE+YRlSSzJ0ChBCYdygqyWINvvxSr+DytPkI8hklVV8nweydPZVpa/DYNsWJU0IZB5/awAarnd+l7bezGiW/4+0x2sZ0Ar4c+9IsLGexL55XTUZrRc9gJwy8xxGDkOM4cwc1xm+GURsygyzBPCYZLw9gY/vnGYDvDjm/UMRhtJPSYFSHPZmcWTOAuFcrOsEZhMe803NtWdA7UWJ1v+UC5KeyFO5fF6Y1MOwMwkrm4b9+liCWLMcSHX2BBiV4xTWGQeiUACRwIwiRAyfyoTAlcHhj6qDNtmYOngItew8zUqVIHElaEk/JOapTSy2BHLfGqtpZZwqDEWZwqgsfRXcmgCKzCUilBOglFJbpLlSRyJd8zO52hgrQCZk3V22ivkE13pNc7n993C8fR4WphdDr2Uci00J5Nnwk9E5MM8oSlbIXWDPWnwHEPguCzsw8IaFk4NiZljuoA8zBPC/MZ+fJNwOCB5gIMpgCmBG4oCpO0cuQQmlgOs68CrNrhqcWPFGjTWLb0Os/zF1RsHvBCfFImHJczOk88KEGbREHJTB1CV3DMAEZFCrKSogNqGQiVynsk5MNJNJEbDI0I9WATenDe4pxC4SgkuCW+pzKxJYrkMHMNSw8Es+EYMq/yYYwofFquRh2ws8lHBEi+jbFjPOUCM+RTWSvitG9xQ4djq/8Wo5uS3rQIl4ZcaAlFpcEak7Y/2vuJCcQnptS5LjgJq1S8fewymxNHYAMlQbIR/fdV9DIvdM+PGREcigdR5krpvFaYMiMkLsE/7mODnif1wwpL7BcPIfjiIG4bUTHN5LruNqV4rwHkVIJfxoKRRa6IWAhoPQGGZyumfVgHiyrWnpC5ls6nPEfyQ4v960wWlO7huuCmUoSpQJYxKDiNBlRw8sSjVch5swbl1QNO3tcRbjtJhV4K7qfLgjIeT8yKN5ean67BYGDhVwT8WpmRKGKf3RCXIyWJJikPuqsNyojaxbqpBurKw65EjVMNNlkKwlKYQsiqI5PJ4fsd6Zvws9wjN+wz5PEDdCZyVsngw6/QqNmHP+T3wGgIKS1KZmSNUHIlGEo2kLqpq4CKEyQtQWGbx88R+PqSG2XTIWznY5c0cfiTnvZRk2HtKCuAKR+RCHbjpBuakriS/KcFZGi+wzNokv034k2vdqAogjt0wlL2xVlkqFy17H4Uma6SWIKuVSqOyGwaGKotzBOdLlzNbNFOCqgylg3aj+91y7Qt1raUenwl/6XjXaljyhokinKx9JobNp8ySLF3Skjc14SLVhDEaw2EzV6coSMsHyqVF01guWQA2DOPm3oslwJkdwOtehh19LMl38341hHNvtBH8pEiVoHRN+JMCaCyU1cTtV+KUA9pW7lIB4Bgju7hoDAu7sGgcRg7LzM5PHMYk+D7H/mUxmYctKbCGyFYBmu2woNqEqVUNqNrp/hwPljCoSZDC3DTCQi2BIjfBmEQ8OwvtNMa0YhM1AS7lP1WYpROrSbPGKC5G8nEkHQKcH0RcNFpFM347W7+qDFY1ZQJd6H7Tuvu95d1vyGE1NEhdb03eMDeK7CDI6VipwcfaJDIFSCFQLRhYSTSibFJHPTSeG2uU+wRAokZopVeU6l2N9uzUoFUXWUDGCmhoELllvKkCrpP72slO773wkKoHshJu9uCtNzqP+c8UIBE5GrI8c6KHK1IdRJJFFI0kMQLRJ+tp+YHzE7thpDAPUlbU+LHd0lHLYOIT45RrE2SbBBvFNseWtU6dXWAZe1Hq/alWHJbUObT6dxmGlK0SM4lz0DjU5pdZDlJIHaikUs6daoktRUMgHwLrGNiHkXUIattIIM5zOSzETfe7pf22FS++0P1elTbRcOKTkNXZNxYONF3SWiNPHPn59G5UgUb4qwcwBWhownFB3FZMzJISVYtaHkMlwCUFaPIVrifu7BogE+PSEduGA8QtBxuXlQDaWveUcGsq/VJ5vHbB6U7Ic0EBkCNwImIA+cXlwUMChjKkTthiSYIhYeHoPbtlJvED2ZkBds6nPoDLi8l87QC6LBxNBWBD5NrEn01H00Ih62yawJOGRWPeFh7z7Bct5wHMA7CIoxovqmgy9wJA1axctTaxCH+0asSQNpFzHEf2ISX6mrwc5UNDTdxLK9Zj2/3mc9YrqvVv2JfVtddYN2Bd5pxb4bd4/6jLyfjx7++6nH40OcApJcjbalk7LqTxPNswrBXQ9rHzw/dcGp68PgNAZT7/9sDURQ9ovY589gBVGfNUuFwW3mv1VwpQLVAZjlLSeYCZgaQWqgRRVo0QcVCNLBJIgkN0nsXN6nKi65u6by59SSFC5VCB6YIHoAt8FosFG8Zn0+nMilGSuIh6RiDVdPINyLmNpiRPU+ijRAousW9UqEaxEEOiTR6IS9P9Hg9pJWeudlnTb72FMJf6uKGANN1vpku1/eawiTbjP8wIrJqA85ofnzkyp6Mup3cYRcAE/906pUddppT85j6AhqX8jSaMaE6Zoi3BlvtT85Q2YW9lmtvQuiVDNnH/eh4VVgUANKFVq3Baj2Pmxy/QwffCnzVbsvEvB/rBUBMiAKxCEGXWCIhAo2ORAHaOo7gVB0iyxS/EOMdZIEz4z2PA3KpuS2Jt/NvUpWs1os56SYO+mlNiVM6mgqUmbY23UQJYC4dG2erqqZsYgiSuUe2CG0NWnFW9nB9YhqEuamvKfnY2who+0gjApvtdqct59s2q+RRjgNrgp1oCnnSZJqSD4EedixK861KPBmZ2pHFkZoRl1hjmElauk0g092HtnZoDNmuB3YQatfrVjh1orX6TCV3yAG0PZKN8zQHwTZy/s8p2XQGaG2KHGtMiAs7RUWr9M4ihpgi5aiRWPk3VEKM9lM+l+9ta/kQnOBcGa4lvPUFpk7cluaZd3xySWVuowl9j4pzYo4kbNRPJVHNH2HKORP2uiXZixM4Th/lN/Jj6Hm3PI28orDmPK2esc+OnhgfbaRabU231jAOVcG/ZdHjnZiKCVXdKvT9b/NMR1vxaxf2ZMVsNjK4rJ1tq+lrIcDvMaBWm2DheDV9rlOT8x84UazXsY1U6eFLwrytAe1OaM71JotIElVTdQNIJViKVqggskERzhRTK66o6guZQ9I4YMMeilQ5NQEPWWmf/q9i0XKj09wCQWLvrQs4hUFVETRWi2niTav0nhMOb+MMb8jZyo380BYCh2U6YV3MW/nuz14rOjixuhL82gkrla6FS9q0KsK7+TEYHtsfDbDNySpl4KVWfdci4um64eEbjwjnta+K3CmyRp2+03W2+cTT8+t97Jsx5XAG2FQquR0XLgS2OKbpmJmJN3WRNQq6W5Kg0lZBEkUWJ+84OhK4OhpbYzhh8a49Q48HLQo8Le0RSNYgV5tlKqbj8rALKmqpDbDkAm+BlCggv04ThcMrCn/lPtpHc+h5uSMdKnctnjgsTtiaH65Cibf6VDm8I0Gj9j5by3XBglmlKNf0k8E2o0/BkGoZsbiiVPktO/psJG9cEDDcGFlz+t1y4syuGyKXJFPcGg3zQ0j+nAFcVIWs1yrhElHjPlIGZKG6y/1IeKyMx+Jr7WSdYOEu+mli1nhfeuMh1mymPNRMmTd1hLetFGlJZHsMRg8YQUtNsWSjMM/t54mE8IUwlB4Av3CfLBfwA5zP/yec86H73u0xB0Nr4CU34s6n8xFYJjBwW5ynxfebE+mxnY2rc8GRq2LMqH77WyuKyMf9GeGxRdlsxYjSzlVoNsflfzM23XOM+XmVBuNkWXZ0PRksDPrf02J6NbS53GfFABNJE21TiZsIEr2rPKTywbvHCGkIiBy4Th+EgfhzZjwekoQGJNl6mZ5SzEHVDOefmX6H/clP6bmfgxIYObBWu9uyDkcLWRMAZsaWFFI5P/plAzYz8EvPTKryk87j/N4H/iGYju4T1EGZkD1HX9p2XvBr+8G1SGLAe14R1knVV6M8U1xSyJHQKEmbVMv6Ga4hVjgAaDSOwLDOHZWQ/TAjzuCb81VJonqGUuU+Z+bhRACo5SeXBrxQgn+SiOuu+8vs3VJDSES8kMaNEF+qyxk2dfx9P5ncAv/RXnSX2fHEk+cUp5Rdd5Z5k6MEbVwjYtUvbzgoq0zFcpvKaYOeD9N4Xga8Wf0hDAXL323kWX/ogl7vfTQ5QjgKmyQt19Heoja/Mw6rhUKMQxoHP5yUyK7KhN6wKBuc8md937xV/6q/m1/yh1ydDvG7W5OoM18ZVbtqtjvGVI6OexA2rr53PzzcNMZfJf2fbyq92v1smZNsAS4pQhwCkeL79OqDtG9RD8aWz21CDf9+Q5ycqwK/w7rnpRXC7UbwKrBHdRNJ5AhHHzuWDHdXSp8c8iXgTflcVqdA/mu73tgqUE+FYBbfSNkJlxTaeoZyd1QjEUKnMsZmWd5Un07cddgU4C4kKX6eZbcPrA/2r7rZLJ9zM0peyZw57EvWX8wzSXd3vfCwwc+/zXqtY6eG6erxtBGqhEtdOOB5iR3YF+F0vQylQlYSdM426nF4zYZaSL7iG595SPmrZs3S/hdOhIz5v/yT5LOSuVpjPut2r8YSZoqztROzM4sxWn377RLcrwAPeoFyUNYOT235GFuriIfiSwK/PBjzV/W74+DWJXVn4i13cjxLEugJ0RWiWybQ9jLUiNFRfbicer/hOvA6trvf+gHbxxIoPhS0V+CJNGdgerOmC3xXgZaFRu1apbnkgrsK9mXvP7Raalv3IFxSgRujtPFTC6oBM7YK3SkNEL2JGdgXouFvSva4MDff9LIQiuhD8n1d7z2jGm02JhRt/Qei74HcF+PleYa0c1FB/VwdCVlf6Svd79QmXqcAbIe/WvivAN/MMW4VoFOO+/f+87ndHV4CfWUV6xcXFxUS5o6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo6Ojo+Nr8f8BRw89oMQxcD4AAAAASUVORK5CYII=);--journal-art-bottom:url(data:image/png;base64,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)}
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
  const seenPosts=new Set();
  const style=node('style',`
   #sevenBeatitudesFeed {display:flex;flex-direction:column;gap:10px}
   #sevenBeatitudesFeed .diary-feed-post{margin:0;min-width:0;overflow-wrap:anywhere}
   #sevenBeatitudesFeed .journal-shared-text{color:#24262f}
   #sevenBeatitudesFeed .journal-shared-text p+p{margin-top:.65em}
   #sevenBeatitudesFeed .journal-card-disclosure{margin-top:6px;border-top:1px solid #e2deea}
   #sevenBeatitudesFeed .diary-feed-post .diary-comments:has(.diary-comment-composer,.diary-comment-row,[role=status]:not(:empty)){border-top:1px solid rgba(120,137,112,.22);padding-top:6px}
   #sevenBeatitudesFeed .diary-feed-post details summary {cursor:pointer}
   #sevenBeatitudesTopic{padding:10px 12px;margin:6px 0}
   #sevenBeatitudesTopic p,#sevenBeatitudesTopic h3{margin:3px 0}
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
   #sevenBeatitudesTopic img{max-height:180px!important}
   #sevenBeatitudesMore {display:block;margin:8px auto}

   #sevenBeatitudesMore[hidden] {display:none}
   @media(max-width:480px){#sevenBeatitudesFeed{gap:8px}}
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
  const friendsButton=b('친구',()=>window.studioFriends?.open(),'secondary');
  friendsButton.hidden=true;
  filters.replaceChildren(dateField.wrapper,resetDate,sound,friendsButton);
  const clearFeed=()=>{closeActions();if(typeof disposeInlineStudy==='function')disposeInlineStudy(feed);soundtrack.clear();sound.hidden=true;communityEpoch++;loading=false;pageNumber=1;seenPosts.clear();feed.replaceChildren();topic.replaceChildren();topic.hidden=true;more.hidden=true;status.textContent=''};
  function syncCommunity(){const id=qaIdentity();friendsButton.hidden=!id.startsWith('student:')||!window.studioFriends;if(id!==communityIdentity){clearFeed();communityIdentity=id}if(learningCommunityOwner&&(!eligible()||learningCommunityOwner!==id))setLearningContext(false)}
  function addComments(card,item){
   const section=node('div','','diary-comments'),list=node('div'),message=node('p','','tiny');message.setAttribute('role','status');
   const toggle=b('댓글 더 보기',()=>{expanded=!expanded;render()});toggle.hidden=true;toggle.setAttribute('aria-expanded','false');
   section.append(list,toggle,message);card.append(section);
   let busy=false,expanded=false,comments=[];
   const owner=qaIdentity(),active=()=>card.isConnected&&currentStudioView==='sevenBeatitudes'&&owner===qaIdentity();
   const input=node('textarea');input.rows=1;input.maxLength=1000;input.setAttribute('aria-label','댓글 작성');
   const send=b('댓글 등록',()=>{if(!input.value.trim()||busy)return;requestComments({action:'add',text:input.value})});
   if(canParticipate(owner)){const composer=node('div','','diary-comment-composer');composer.style.cssText='display:flex;align-items:center;gap:6px;margin-top:5px';input.style.cssText='flex:1;min-width:0;resize:vertical;margin:0';send.style.whiteSpace='nowrap';composer.append(input,send);section.append(composer)}
   function render(){
    list.replaceChildren();
    for(const comment of (expanded?comments:comments.slice(0,3))){
     const entry=node('div','','learning-feedback diary-comment-row'),actions=node('div','','board-actions diary-comment-actions');
     const copy=node('div','','diary-comment-copy');copy.append(node('strong',comment.display_name,'diary-comment-author'),node('p',comment.text));entry.append(copy);
     if(canParticipate(owner)){
      const like=b((comment.liked?'♥':'♡')+(comment.likes?' '+comment.likes:''),()=>requestComments({action:'like',id:comment.id,liked:!comment.liked}));
      like.setAttribute('aria-label',comment.liked?'좋아요 취소':'댓글 좋아요');like.setAttribute('aria-pressed',String(comment.liked));actions.append(like);
     }else if(comment.likes)actions.append(node('span','♡ '+comment.likes,'tiny'));
     if(comment.can_delete)actions.append(b('삭제',()=>{if(confirm('댓글을 삭제할까요?'))requestComments({action:'delete',id:comment.id})}));
     if(actions.children.length)entry.append(actions);list.append(entry);
    }
    toggle.hidden=comments.length<=3;toggle.textContent=expanded?'댓글 접기':'댓글 '+(comments.length-3)+'개 더 보기';toggle.setAttribute('aria-expanded',String(expanded&&comments.length>3));
   }
   async function requestComments(data){
    if(busy||!active())return;busy=true;send.disabled=true;
    try{
     const result=await studioJsonRequest('diary/community/comments?post='+encodeURIComponent(item.post_key),data?{post:item.post_key,...data}:undefined,undefined,{noStore:true,failureMessage:'댓글을 불러오지 못했습니다.'});if(!active())return;
     comments=result.comments;render();if(data?.action==='add')input.value='';message.textContent='';
    }catch(err){if(active())message.textContent=err.message}finally{busy=false;send.disabled=false}
   }
   queueMicrotask(()=>requestComments());
  }
  let openedActions=null,actionsId=0;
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
   const trigger=b('',()=>panel.hidden?open():closeActions(true),'post-more');
   trigger.append(node('span','','post-dots'));
   trigger.setAttribute('aria-label','게시글 더보기');trigger.title='게시글 더보기';
   panel.id='favbread-options-'+(++actionsId);panel.hidden=true;
   trigger.setAttribute('aria-controls',panel.id);
   trigger.setAttribute('aria-expanded','false');
   panel.setAttribute('role','group');panel.setAttribute('aria-label','게시글 작업');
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
  function publicPostActions(card,item,feedback){
   const identity=qaIdentity(),active=()=>card.isConnected&&identity===qaIdentity()&&currentStudioView==='sevenBeatitudes';
   const buttons=[];
   if(item.visibility==='public'){
    const share=b('SNS 공유',async()=>{
     if(share.disabled||!active())return;
     share.disabled=true;
     try{await shareFavbreadPost(item,card,active,feedback)}
     finally{share.disabled=false}
    },'diary-feed-share');
    buttons.push(share);
   }
   if(!item.can_delete)return postOptions(buttons);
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
  async function loadCommunity(append=false){
   syncCommunity();if(!append)clearFeed();if(loading||currentStudioView!=='sevenBeatitudes')return;
   if(!append){dateField.sync();resetDate.hidden=!dateFilter.value;soundtrack.restore()}
   const token=++communityEpoch,identity=qaIdentity();loading=true;more.disabled=true;status.textContent='불러오는 중…';
   try{
    const data=await studioJsonRequest('diary/community?page='+pageNumber+(dateFilter.value?'&day='+encodeURIComponent(dateFilter.value):''),undefined,undefined,{noStore:true,failureMessage:'게시판을 불러오지 못했습니다.'});
    if(token!==communityEpoch||identity!==qaIdentity()||currentStudioView!=='sevenBeatitudes')return;
    if(data.topic){topic.replaceChildren(node('p',dateFilter.value?'Blessing · '+dateFilter.value:"Today's Blessing",'tiny'),journalCaptionedHeading(data.topic.topic,data.topic.hint));const example=node('div');renderIllustrated(example,data.topic.example,data.topic.image_url,data.topic.image_position,'주제 사진');topic.append(example);topic.hidden=false}
    for(const item of data.items){
     if(seenPosts.has(item.post_key))continue;seenPosts.add(item.post_key);
     const card=node('article','','card diary-feed-post'),heading=node('div','','diary-feed-heading');
     const name=item.display_name||'회원';
     const dateLabel=item.day;
     const headingTitle=node('h3',item.topic_title||'Daily Beatitude');
     if(item.visibility!=='member_only'&&typeof item.search_path==='string'&&/^\/public\/journal\/[0-9a-f]{64}$/.test(item.search_path)){
      const link=node('a',headingTitle.textContent);link.href=item.search_path;link.style.color='inherit';headingTitle.replaceChildren(link);
     }
     const author=node('div','','diary-feed-author diary-feed-identity');
     const byline=node('div','','diary-feed-byline');
     const avatar=node('span',name.trim().slice(0,1).toUpperCase()||'B','diary-feed-avatar');
     avatar.setAttribute('aria-hidden','true');
     byline.append(avatar,node('strong',name));
     if(identity.startsWith('student:')&&!item.can_delete&&!item.studio_author&&window.studioFriends)
      window.studioFriends.author(byline,item.post_key,name);
     const date=node('time',dateLabel,'diary-feed-date');
     date.dateTime=dateLabel;
     author.append(byline,date);
     if(item.visibility==='member_only')author.append(node('span',visibilityLabel(item.visibility),'diary-feed-visibility'));
     appendJournalMood(headingTitle,item.card_design);
     heading.append(author,headingTitle);
     const body=node('div','','diary-feed-body'),tools=node('div','','diary-feed-tools');
     card.append(heading,body);
     // Keep the controls beside the writing, outside the Reader and selection source.
     body.append(tools);
     renderSharedEntry(body,item);
     soundtrack.add(card,item.music,tools);
     if(item.can_delete||item.visibility==='public'){
      const feedback=node('p','','community-delete-error');feedback.setAttribute('role','alert');
      tools.append(publicPostActions(card,item,feedback));body.append(feedback);
     }
     const reading=body.querySelector('.journal-shared-text');
     let postStudy;
     const expandReading=typeof expandableStudyText==='function'?expandableStudyText(reading,body,{close:()=>postStudy?.closePractice()}):()=>{};
     if(item.visibility!=='member_only'&&reading&&typeof notebookSelectionTools==='function'&&typeof canUseVocabulary==='function'&&canUseVocabulary()){
      const full=String(item.corrected||'').trim();
      card.append(notebookSelectionTools([reading],{source_kind:'community'},{bookmarkHost:tools,wholePost:full}));
     }
     if(!tools.childElementCount)tools.remove();
     if(reading&&String(item.corrected||'').trim()&&typeof passagePractice==='function'&&(canUseVocabulary()||qaIdentity()==='teacher')){
      postStudy=passagePractice(headingTitle.textContent,[reading],{prepare:expandReading});card.append(postStudy);
     }
     addComments(card,item);feed.append(card);
    }
    soundtrack.resolve(data.items);
    sound.hidden=!feed.querySelector('.feed-music');
    if(!feed.children.length)feed.append(node('p',dateFilter.value?'선택한 날짜에 공유된 일기가 없어요.':'아직 공유된 일기가 없어요.','sub'));
    more.hidden=!data.has_more;pageNumber++;status.textContent='';
   }catch(err){if(token===communityEpoch&&identity===qaIdentity())status.textContent=err.message}
   finally{if(token===communityEpoch){loading=false;more.disabled=false}}
  }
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
