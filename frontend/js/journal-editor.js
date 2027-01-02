// Journal pictures, the rich writing surface and the read-only shared entry.
// The diary page owns drafts, saving and access. This file only builds and reads elements.
const StudioJournalEditor=(function(){
 const node=(tag,text='',cls='')=>make(tag,cls,text);
 const b=(text,fn,cls='secondary')=>button(text,cls,fn);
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
   const fragment=(html)=>{if(html){const part=node('div','','journal-rich-fragment');part.append(richFragment(html,true));showJournalPhotoSets(part);reading.append(part)}return reading.lastElementChild};
   fragment(before);appendPicture(reading,item.image_url,'일기 사진');const end=fragment(after);if(end?.matches('.journal-rich-fragment')&&!end.querySelector('[data-journal-placement]'))trimJournalEnd(end);
  }else renderIllustrated(reading,text,item.image_url,item.image_position,'일기 사진');
  // Compact excess blank lines only after the original photo position is resolved.
  const compact=value=>value.replace(/\n{3,}/g,'\n\n');
  if(!item.journal_rich)for(const part of reading.querySelectorAll('p'))part.textContent=compact(part.textContent).replace(/\n\s*$/,part===reading.lastElementChild?'':'$&');
  if(reading.querySelector('[data-journal-placement],[data-journal-flow]')){
   const toggle=b('장식 숨기기',()=>{const hide=reading.classList.toggle('journal-reading-mode');toggle.textContent=hide?'장식 보기':'장식 숨기기';toggle.setAttribute('aria-pressed',String(hide))});
   toggle.setAttribute('aria-pressed','false');toggle.classList.add('journal-decoration-toggle');parent.append(toggle);
  }
  parent.append(reading);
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
 function diaryRichPicture(input,row,onChange,active,storePhoto=null){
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
  const lastPart=legacy?tail:front;
  if(lastPart.textContent.trim()&&!lastPart.querySelector('[data-journal-placement]'))trimJournalEnd(lastPart);
  let acknowledged=JSON.stringify(format());
  const saveSelection=selection.save;
  // The hint is not content, so it never reaches the word count or a saved entry.
  function hint(){front.toggleAttribute('data-empty',!front.textContent.trim()&&!front.querySelector(journalDecorSelector))}
  front.dataset.placeholder='Write your thoughts here...';front.setAttribute('aria-placeholder',front.dataset.placeholder);hint();
  function sync(){input.value=text();hint();onChange()}
  // Blank lines at the end leave once the writer has moved on. The wait lets a press on a button below land first,
  // and a tool opened from the page keeps the line the caret was on.
  let fitting=0;
  root.addEventListener('focusin',()=>clearTimeout(fitting));
  root.addEventListener('focusout',()=>{
   clearTimeout(fitting);
   fitting=setTimeout(()=>{
    if(!root.isConnected||disabled||!active()||selectedMedia||!document.hasFocus()||document.activeElement?.closest('.diary-editor-heading,.journal-practice-heading,.diary-rich-wrap,dialog,[popover]'))return;
    if(fitJournalPage(legacy?tail:front))sync();
   },500);
  });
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
   showJournalPhotoSets(root);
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
   ed.addEventListener('paste',e=>{e.preventDefault();insertPlainText(e.clipboardData.getData('text/plain'));sync()});
   ed.addEventListener('drop',e=>e.preventDefault());
  }
  const rows=richToolRows(bar);
  function tool(row,label,aria,fn){const btn=b(label,fn);btn.title=aria;btn.setAttribute('aria-label',aria);btn.onmousedown=e=>{saveSelection();e.preventDefault()};row.append(btn);return btn}
  const font=node('select');font.setAttribute('aria-label','글꼴');font.title='글꼴';for(const name of richFonts.slice(0,7))font.add(new Option(richFontLabel(name),name));for(const [name,label] of Object.entries(handwritingFonts))font.add(new Option(label,name));font.value='Georgia';font.onmousedown=saveSelection;font.onchange=()=>{loadHandwriting(font.value);command('fontName',font.value)};
  const size=node('select');size.setAttribute('aria-label','글자 크기');size.title='글자 크기';size.add(new Option('기본 18px','default'));size.options[0].disabled=true;richSizes.forEach((n,i)=>size.add(new Option(n+'px',String(i+1))));size.value='default';size.onmousedown=saveSelection;size.onchange=()=>{if(size.value!=='default')command('fontSize',size.value)};
  rows.primary.append(font,size);
  for(const [label,cmd,aria] of [['↶','undo','실행 취소'],['↷','redo','다시 실행']])tool(rows.primary,label,aria,()=>{if(!travelMedia(cmd))command(cmd)}).dataset.studyIcon=cmd;
  for(const [label,cmd,aria] of [['B','bold','굵게'],['I','italic','기울임'],['U','underline','밑줄']])tool(rows.format,label,aria,()=>command(cmd)).dataset.richMark=cmd;
  for(const [label,cmd,initial] of [['글자색','foreColor','#332b3e'],['형광펜','hiliteColor','#fff1a8']])rows.format.append(richColorTool({label,command:cmd,initial,save:saveSelection,apply:value=>command(cmd,value)}));
  let inlineUpload=false,selectedMedia=null,cropper=null;
  const choose=b('사진',()=>{saveSelection();inlineUpload=true;void openPhotos()}),media=node('div','','journal-photo');
  choose.onmousedown=saveSelection;
  const decor=node('div','','journal-sticker-panel');
  const picker=journalDecorationPicker(node,saveSelection),stickers=journalStickerPicker(node,decor,saveSelection);
  const categories=node('div','','journal-sticker-categories'),stickerGrid=node('div','','journal-sticker-grid');
  function insertAtom(element,arrange){
   if(disabled||!active()||!selection.restore())return false;
   const range=getSelection()?.getRangeAt(0);if(!range)return false;
   rememberMedia();
   element.tabIndex=0;element.contentEditable='false';element.draggable=false;
   // Do not replace the student's selected words when adding a decoration.
   range.collapse(false);
   // Native insertHTML rewrites empty non-editable spans and can move the caret.
   range.insertNode(element);range.setStartAfter(element);range.collapse(true);
   const sel=getSelection();sel.removeAllRanges();sel.addRange(range);
   arrange?.(element,element.closest('.diary-rich-editor'));
   // A decoration beside the text leaves no line of its own. Keep one, or a page with
   // nothing else on it would not take any typing.
   const ed=element.closest('.diary-rich-editor');
   if(getComputedStyle(element).float!=='none'||element.dataset.journalPlacement){
    if(!ed.textContent.trim()&&!ed.querySelector('br'))element.after(node('br'));
   }
   saveSelection();sync();return true;
  }
  // A tape starts right below the line. Everything else starts beside the writing, which flows
  // around it at every width. Dragging either one places it freely.
  function arrangeSticker(mark,ed){
   const tape=journalIsTape(mark),memo=Object.hasOwn(journalMemos,mark.dataset.journalSticker);
   if(memo){
    // A date stamp starts with the day of the entry.
    const day=row?.day||(typeof seoulDayKey==='function'?seoulDayKey():'');
    journalMemoText(mark,mark.dataset.journalSticker==='date'?day.replaceAll('-','. '):'');return;
   }
   if(!tape){journalWrap(mark);return}
   const paper=journalPaperWidth(ed),y=journalDecorationCenter(mark,ed)[1],layer=1+Math.min(32,ed.querySelectorAll('[data-journal-placement]').length);
   const length=Math.min(260,paper*.6);
   placeJournalDecoration(mark,ed,ed.clientWidth/2,y+30,
    {size:journalRelativeSize(length,ed),angle:0,ratio:Math.round(1000*length/journalTapeHeight),layer});
  }
  function showPack(key){
   for(const button of categories.children)button.setAttribute('aria-pressed',String(button.dataset.pack===key));
   stickerGrid.replaceChildren();
   for(const [id,label] of journalStickerPacks[key]){
    const button=b('',()=>{
     if(root.querySelectorAll('[data-journal-sticker]').length>=30){message.textContent='스티커는 최대 30개까지 붙일 수 있어요.';return}
     const mark=journalSticker(id);
     if(insertAtom(mark,arrangeSticker)){stickers.close();message.textContent='';selectMedia(mark)}
    },'secondary journal-sticker-choice');
    button.setAttribute('aria-label',label);button.onmousedown=e=>e.preventDefault();
    const art=node('span');art.dataset.journalSticker=id;art.setAttribute('aria-hidden','true');button.append(art,node('span',label));stickerGrid.append(button);
   }
  }
  for(const [key,label] of journalStickerCategories){
   const button=b(label,()=>showPack(key));button.dataset.pack=key;button.onmousedown=e=>e.preventDefault();categories.append(button);
  }
  decor.append(categories,stickerGrid);showPack('watercolor');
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
  // Writing on a memo happens right below it, without opening a menu.
  const memoField=node('textarea','','journal-memo-field');
  memoField.rows=2;memoField.placeholder='메모에 쓰기';memoField.setAttribute('aria-label','메모에 쓰기');
  let memoRemembered=false;
  memoField.onfocus=()=>{memoRemembered=false};
  memoField.oninput=()=>{
   if(!selectedMedia||!canEditMedia())return;
   if(!memoRemembered){rememberMedia();memoRemembered=true}
   journalMemoText(selectedMedia,memoField.value);sync();
  };
  memoField.onkeydown=event=>{if(event.key==='Escape'){event.stopPropagation();const mark=selectedMedia;mark?.focus();selectMedia(mark)}};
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
   const flow=journalFlowGeometry(mark.dataset.journalFlow);
   if(flow){journalFlowSticker(mark,[flow.side,g.size,(g.angle+360)%360,flow.x].join(','));return}
   if(mark.hasAttribute('data-journal-header')){const old=journalGeometry(mark.dataset.journalPlacement);journalPlacement(mark,[old.x,old.y,g.size,(g.angle+360)%360,g.ratio,g.layer].join(','));return}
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
  const inline=menuAction(layout,'본문 배치',mark=>{clearJournalPlacement(mark);clearJournalFlow(mark);delete mark.dataset.journalMode;mark.removeAttribute('data-journal-wrap');mark.style.removeProperty('--journal-wrap')});
  const float=menuAction(layout,'자유 배치',(mark,ed)=>placeAtCenter(mark,ed,journalDecorationGeometry(mark,ed)));
  const auto=menuAction(layout,'자동 여백',(mark,ed)=>journalDropSticker(mark,ed,...journalDecorationCenter(mark,ed),journalDecorationGeometry(mark,ed),'auto'));
  const overlay=menuAction(layout,'글 위에 배치',(mark,ed)=>{
   const center=journalDecorationCenter(mark,ed),g=journalDecorationGeometry(mark,ed);
   if(mark.hasAttribute('data-journal-header')){mark.dataset.journalMode='overlay';return}
   clearJournalFlow(mark);clearJournalPlacement(mark);mark.removeAttribute('data-journal-wrap');mark.dataset.journalMode='overlay';
   placeJournalDecoration(mark,ed,...center,g);
  });
  // Photos that turn in one place: take out the one on show, or lay them one after another.
  const setActions=node('div','','journal-media-group');
  function layOut(set,photos){
   for(const photo of photos){photo.alt='일기 사진';photo.tabIndex=0;photo.contentEditable='false'}
   set.replaceWith(...photos);
  }
  menuAction(setActions,'이 사진만 빼기',set=>{
   set.querySelectorAll('img')[journalPhotoSetAt(set)]?.remove();
   const left=[...set.querySelectorAll('img')];if(left.length>1)showJournalPhotoSets(set);else layOut(set,left);
  });
  menuAction(setActions,'한 장씩 따로 놓기',set=>layOut(set,[...set.querySelectorAll('img')]));
  // A picture in the writing can change places with it.
  const moves=node('div','','journal-media-group'),moveButtons=[];
  for(const [label,up,all] of [['글 맨 위로',true,true],['글 맨 아래로',false,true],['한 줄 위로',true,false],['한 줄 아래로',false,false]]){
   const button=menuAction(moves,label,(mark,ed)=>{moveJournalPhoto(mark,ed,up,all);requestAnimationFrame(()=>mark.scrollIntoView({block:'nearest'}))});
   moveButtons.push([button,up,all]);
  }
  // Keep × and ⋯ on corners that the resize handle does not use.
  function refreshMediaControls(){
   const item=selectedMedia,ed=item?.closest('.diary-rich-editor');
   if(!ed||!item.offsetWidth)return;
   // Text stickers follow the letter size. A wrapped or floating one has a resize corner.
   const sticker=!!item.dataset.journalSticker,resizable=!sticker||!!item.dataset.journalPlacement||journalWraps(item)||!!item.dataset.journalFlow;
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
   layers.hidden=item.hasAttribute('data-journal-photos')||!overlaps(item,ed);
   if(!memoField.hidden){
    const half=memoField.offsetWidth/2+4,reach=memoField.offsetHeight/2+20;
    // Below the memo, or above it when the page ends there.
    const y=bottom+reach*2>root.clientHeight&&top>reach*2?top-reach:bottom+reach;
    place(memoField,[Math.max(half,Math.min(root.clientWidth-half,(left+right)/2)),y]);
   }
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
   const sticker=!!item.dataset.journalSticker,set=item.hasAttribute('data-journal-photos'),ed=item.closest('.diary-rich-editor');
   setActions.hidden=!set;layout.hidden=rotation.hidden=set;
   inline.hidden=!item.dataset.journalPlacement&&!journalWraps(item)&&!item.dataset.journalFlow;
   const flexible=sticker&&!journalIsTape(item);
   float.hidden=flexible||!!item.dataset.journalPlacement;
   auto.hidden=overlay.hidden=!flexible;
   auto.setAttribute('aria-pressed',String(flexible&&journalDragMode(item)==='auto'));
   overlay.setAttribute('aria-pressed',String(flexible&&journalDragMode(item)==='overlay'));
   moves.hidden=sticker||!!item.dataset.journalPlacement;
   if(!moves.hidden)for(const [button,up,all] of moveButtons)button.disabled=journalPhotoTarget(item,ed,up,all)===undefined;
   positions.hidden=frames.hidden=photoHandle.hidden=sticker||set;duplicate.hidden=!sticker;
   memoField.hidden=!(item.dataset.journalPlacement||item.hasAttribute('data-journal-note'))||!Object.hasOwn(journalMemos,item.dataset.journalSticker);
   if(!memoField.hidden){
    memoField.maxLength=journalMemos[item.dataset.journalSticker];
    if(document.activeElement!==memoField)memoField.value=item.dataset.journalNote||'';
   }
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
   const copy=journalSticker(mark.dataset.journalSticker,place,mark);
   rememberMedia();
   copy.tabIndex=0;copy.draggable=false;mark.after(copy);selectMedia(copy);sync();
  });
  const removeInline=b('×',editMedia(mark=>mark.remove()),'journal-media-remove');
  removeInline.title='선택 항목 삭제';removeInline.setAttribute('aria-label','선택 항목 삭제');
  removeInline.onmousedown=e=>e.preventDefault();
  mediaMenu.append(setActions,moves,positions,frames,layout,rotation,layers,duplicate);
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
  mediaActions.append(more.menu,removeInline,photoHandle,memoField);
  memoField.hidden=true;
  for(const ed of [front,tail]){
   for(const item of ed.querySelectorAll(journalDecorSelector)){item.tabIndex=0;item.contentEditable='false';item.draggable=false}
   bindJournalDecorationDrag(ed,{enabled:canEditMedia,select:selectMedia,change:sync,before:rememberMedia,move:refreshMediaControls});
   ed.addEventListener('click',e=>selectMedia(e.target.closest(journalDecorSelector)));
   ed.addEventListener('focusin',e=>{const item=e.target.closest(journalDecorSelector);if(item)selectMedia(item)});
   ed.addEventListener('input',()=>{if(selectedMedia)selectMedia(null)});
   ed.addEventListener('keydown',e=>{
    if(!selectedMedia||e.target!==selectedMedia)return;
    if(e.key==='Delete'||e.key==='Backspace'){e.preventDefault();removeInline.click()}
    else if(/^[+=-]$/.test(e.key)&&selectedMedia.dataset.journalSticker&&(selectedMedia.dataset.journalPlacement||journalWraps(selectedMedia)||selectedMedia.dataset.journalFlow)&&!e.ctrlKey&&!e.metaKey){e.preventDefault();editMedia((mark,box)=>resizeJournalSticker(mark,box,(journalFlowGeometry(mark.dataset.journalFlow)?Math.min(320,Math.max(44,journalFlowGeometry(mark.dataset.journalFlow).size/1000*journalPaperWidth(box))):mark.offsetWidth)+(e.key==='-'?-12:12)))()}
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
  // A stored photo is sharp. Without a connection, or without an account, a smaller one goes inside the writing instead.
  async function keepPhoto({file,crop,tones}){
   if(storePhoto)try{
    const saved=await storePhoto((await StudioPhoto.journalImage(file,crop,tones,true)).split(',')[1]);
    const shown=new Image();shown.src=saved.src;await shown.decode();
    return saved;
   }catch{}
   return {src:await StudioPhoto.journalImage(file,crop,tones)};
  }
  // The app opens the phone's photo picker itself; a browser, or an older app, uses the page's file field.
  async function openPhotos(){
   const bridge=window.StudioNativeBridge;
   if(!bridge?.canPickPhotos?.()){file.click();return}
   const remaining=3-root.querySelectorAll('[data-journal-photo]').length;
   if(remaining<=0){message.textContent='본문 사진은 최대 3장까지 넣을 수 있어요.';return}
   const {result,files}=await bridge.pickPhotos(remaining);
   if(!root.isConnected||!active()||disabled)return;
   if(files.length)void takePhotos(files);
   else if(result!=='cancelled')message.textContent='사진을 읽지 못했어요.';
  }
  file.onchange=()=>void takePhotos(StudioPhoto.takeFiles(file));
  async function takePhotos(files){
   if(!files.length)return;
   const embed=inlineUpload;inlineUpload=false;
   const kind=embed?'journal':'legacy';
   const token=++generation,valid=files.filter(f=>!StudioPhoto.error(f,kind)).slice(0,8);
   if(!valid.length){message.textContent=StudioPhoto.error(files[0],kind);return}
   try{
    if(embed){
     const remaining=3-root.querySelectorAll('[data-journal-photo]').length;
     if(remaining<=0){message.textContent='본문 사진은 최대 3장까지 넣을 수 있어요.';return}
     message.textContent='';
     if(!cropper){cropper=journalPhotoCrop(node,b);root.append(cropper.dialog)}
     const {opened,photos,ratio}=await cropper.open(valid.slice(0,remaining));
     if(!opened){message.textContent='사진을 읽지 못했어요.';return}
     if(!photos?.length||!root.isConnected||!active()||disabled)return;
     // Saving may have run while the writer framed the photos, so the turn starts here.
     const turn=++generation,prepared=[];message.textContent='사진 준비 중…';
     // Decode one original at a time to limit memory on mobile devices.
     for(const photo of photos){
      try{prepared.push(await keepPhoto(photo))}catch{}
      if(turn!==generation||!active()||disabled)return;
     }
     const images=prepared.map(({src,width,height})=>{const img=node('img');img.src=src;if(width&&height){img.width=width;img.height=height}img.alt='일기 사진';img.dataset.journalPhoto='wide';img.draggable=false;return img});
     let whole=images[0];
     if(images.length>1){whole=journalPhotoSet(ratio*1000);whole.append(...images);showJournalPhotoSets(whole)}
     const inserted=whole&&insertAtom(whole)?images.length:0;
     message.textContent=inserted===photos.length&&opened===files.length?'':inserted?('사진 '+inserted+'장을 첨부했어요. 본문 최대 3장 · JPG, PNG, WebP · 15MB 이하'):'사진을 읽지 못했어요.';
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
  }
  const formatting=node('details','','journal-format');
  // The letters' tools wait behind Aa, so the paper has the room. They open above the row that holds it.
  formatting.addEventListener('toggle',()=>{if(formatting.open)formatting.parentElement?.scrollIntoView({block:'nearest'})});
  formatting.append(node('summary','Aa  글자 서식'),bar);
  const heading=node('div','','diary-writing-heading');
  heading.append(formatting);
  root.append(front,tail,mediaActions,file,input);studyEditingDisclosure(formatting);formatting.querySelector('summary').textContent='편집';paint();
  const textRoots=()=>legacy?[front,tail]:[front];
  // A set lines up at the foot of the page, below the writing. Choosing another set replaces it.
  function applySet(items){
   if(!canEditMedia())return false;
   const old=[...root.querySelectorAll('[data-journal-set]')];
   if(root.querySelectorAll('[data-journal-sticker]').length-old.length+items.length>30){message.textContent='스티커는 최대 30개까지 붙일 수 있어요.';return false}
   const ed=legacy?tail:front;
   selectMedia(null);rememberMedia();
   for(const mark of old)mark.remove();
   const paper=journalPaperWidth(ed),layer=ed.querySelectorAll('[data-journal-placement]').length;
   items.forEach(([id,x,pixels,angle],i)=>{
    const mark=journalSticker(id),tape=journalIsTape(mark),length=tape?Math.min(300,paper*pixels/100):Math.min(pixels,Math.max(journalStickerMin,paper*.18));
    mark.setAttribute('data-journal-set','');mark.tabIndex=0;mark.draggable=false;ed.append(mark);
    journalPlacement(mark,[x,1000,journalRelativeSize(length,ed),angle,tape?Math.round(1000*length/journalTapeHeight):1000,Math.min(33,layer+i+1)].join(','));
   });
   message.textContent='';sync();return true;
  }
  // Returns a mark that stays valid until the next change to the entry.
  function replaceText(after){
   if(!canEditMedia())return null;
   selectMedia(null);rememberMedia();const mark=mediaPast.at(-1);
   applyJournalText(textRoots(),after);sync();return mark;
  }
  return {root,heading,formatting,media,choose,picker,stickers:stickers.menu,message,applySet,replaceText,textMap:()=>journalTextMap(textRoots()),canRevert:mark=>!!mark&&mediaPast.at(-1)===mark,revert:mark=>!!mark&&mediaPast.at(-1)===mark&&travelMedia('undo'),get legacyImage(){return preview.querySelector('img')},setReadingMode(on){root.classList.toggle('journal-reading-mode',on);if(on)selectMedia(null)},get readingRoots(){return [front,tail]},bookmark:()=>selection.bookmark?.(),restoreBookmark:mark=>{if(!selection.restoreBookmark?.(mark))return false;return selection.restore()},get value(){return value},get position(){return source?(legacy?row.image_position:0):-1},get text(){return text()},get rich(){return format()},get formatDirty(){return JSON.stringify(format())!==acknowledged},get hasImage(){return !!source},acknowledge(sent,rich){if(value===sent)value=undefined;if(rich)acknowledged=JSON.stringify(rich)},disable(flag){disabled=flag;for(const ed of [front,tail])ed.contentEditable=String(!flag);for(const el of [...bar.querySelectorAll('button,input,select'),...gallery.querySelectorAll('button')])el.disabled=flag;choose.disabled=remove.disabled=replaceLegacy.disabled=file.disabled=flag;for(const menu of bar.querySelectorAll('details'))menu.inert=flag;picker.menu.inert=mediaActions.inert=flag;if(flag){picker.close();stickers.close();generation++}}};
 }
 return Object.freeze({appendPicture,renderIllustrated,renderSharedEntry,pictureField,diaryRichPicture});
})();
