// Use the existing button factory and keep text labels for narrow screens and assistive tech.
function journalMediaLabel(button,kind,label){
 button.classList.add('journal-media-action');
 const paths={
  photo:'M3 5Q3 3 5 3H19Q21 3 21 5V19Q21 21 19 21H5Q3 21 3 19ZM3 17L9 11L14 16L17 13L21 17M16 7a1.5 1.5 0 1 0 .01 0',
  music:'M9 17V6L20 3V15M9 10L20 7M9 17a3 3 0 1 1-6 0a3 3 0 1 1 6 0M20 15a3 3 0 1 1-6 0a3 3 0 1 1 6 0',
  sticker:'M14 21H7Q3 21 3 17V7Q3 3 7 3H17Q21 3 21 7V14ZM14 21V17Q14 14 17 14H21M8 9h.1M15 9h.1M8 13Q10 16 12.500 15',
  dictionary:'M5 4Q5 3 6 3H19V21H6Q5 21 5 20ZM5 18Q5 17 6 17H19M9 7H15M9 11H13',
  design:'M10 3Q11 12 19 13Q11 14 10 22Q9 14 1 13Q9 12 10 3ZM19 2V8M16 5H22'
 };
 const ns='http://www.w3.org/2000/svg',icon=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');
 icon.setAttribute('viewBox','0 0 24 24');icon.setAttribute('aria-hidden','true');
 path.setAttribute('d',paths[kind]);icon.append(path);button.replaceChildren(icon,document.createTextNode(label));
}

// A pencil in the card's heading: this part opens the entry for editing.
function journalLineIcon(shape){
 const ns='http://www.w3.org/2000/svg',icon=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');
 icon.setAttribute('viewBox','0 0 24 24');icon.setAttribute('aria-hidden','true');icon.setAttribute('class','journal-edit-mark');
 path.setAttribute('d',shape);icon.append(path);
 return icon;
}
const journalEditMark=()=>journalLineIcon('M4 20l1-5L16 4l4 4L9 19ZM13.500 6.500l4 4');

// The page of a journal card. An entry shows whole, as it was written: only a really long one (over thirty
// lines) folds, after twenty, and opens in place (owner request, December 31, 2026).
const journalFoldLines=[30,20];
function journalReading(node,b,root,{onFold=()=>{}}={}){
 const tag=root.localName,view=node(tag,'','journal-pages'),track=node(tag,'','journal-pages-track');
 track.append(...root.childNodes);view.append(track);root.append(view);
 const fold=b('',()=>setOpen(!open),'journal-unfold');
 fold.hidden=true;root.after(fold);
 let measured='',open=false;
 function setOpen(on){
  if(open===on)return;
  open=on;if(!on)onFold();
  measure(true);
  // Folding a long entry from its end returns to its title.
  const card=root.closest('.journal-card');
  if(!on&&card?.getBoundingClientRect().top<0)card.scrollIntoView({block:'start',behavior:'instant'});
 }
 function measure(force){
  if(!view.clientWidth)return;
  const css=getComputedStyle(track),size=view.clientWidth+'/'+css.fontSize;
  if(!force&&size===measured)return;
  measured=size;
  root.classList.remove('journal-folded','journal-short');view.style.removeProperty('height');view.style.removeProperty('mask-image');view.style.removeProperty('-webkit-mask-image');
  for(const part of track.querySelectorAll('.journal-rich-fragment'))journalKeepClear(part);
  const line=parseFloat(css.lineHeight),paper=track.getBoundingClientRect(),images=[...track.querySelectorAll('[data-journal-photos],img:not([data-journal-photos] *)')];
  // Pictures do not count: a short entry with photos still shows whole.
  const pictures=images.reduce((sum,img)=>sum+(getComputedStyle(img).position==='absolute'?0:img.offsetHeight),0);
  const long=track.scrollHeight-pictures>line*journalFoldLines[0]+2;
  fold.hidden=!long;root.classList.toggle('journal-short',!long);
  if(!long)return;
  studioFoldControl(fold,open);root.classList.toggle('journal-folded',!open);
  if(open)return;
  // A photo at the fold is shown whole rather than cut.
  const leaf=line*journalFoldLines[1];let end=leaf;
  for(const img of images){const box=img.getBoundingClientRect();if(box.top-paper.top<end&&box.bottom-paper.top>end)end=box.bottom-paper.top+4}
  view.style.height=end+'px';
  if(end>leaf){view.style.setProperty('mask-image','none');view.style.setProperty('-webkit-mask-image','none')}
 }
 view.addEventListener('click',event=>{
  if(root.classList.contains('journal-folded')&&!getSelection()?.toString()&&!event.target.closest('a,button,input,select'))setOpen(true);
 });
 track.addEventListener('load',()=>measure(true),true);
 new ResizeObserver(()=>measure()).observe(view);
 return {fold,
  // An open practice reads the entry from its full text.
  setPractising(on){if(on)setOpen(true)},
  openForDetail(){const wasOpen=open;setOpen(true);return ()=>setOpen(wasOpen)}
 };
}

// The writer sends an entry to Instagram as pictures. Nothing in the studio is published by it.
const journalInstagramMark='M8 3h8a5 5 0 0 1 5 5v8a5 5 0 0 1-5 5H8a5 5 0 0 1-5-5V8a5 5 0 0 1 5-5ZM12 8a4 4 0 1 0 0 8a4 4 0 0 0 0-8ZM17.2 6.7v.1';
function journalShareButton(b,item,page,name,active){
 const share=b('',()=>void openJournalShare(b,{text:item.original,title:item.topic_title||studioJournalLabels.diary,day:item.day,style:item.design,
  hasImage:!!item.image_url,name,unpublished:item.visibility==='private'?'나만 보는':item.visibility==='member_only'?'회원만 보는':''},page,active),'journal-card-share');
 share.append(journalLineIcon(journalInstagramMark));
 share.setAttribute('aria-label','Instagram에 공유');share.title='Instagram에 공유';
 return share;
}

// The shared dropdown keeps keyboard focus and closes when the user clicks elsewhere.
function journalDropdown(node,label,panel,align='end'){
 const menu=node('details','','journal-picker'),trigger=node('summary',label,'journal-media-action');
 trigger.setAttribute('role','button');
 menu.append(trigger,panel);
 const close=bindStudioDropdown(menu,panel,{align});
 return {menu,trigger,close};
}

function journalDecorationPicker(node,saveSelection){
 const panel=node('div','','journal-decor-panel'),borders=node('div','','journal-border-list');
 const picker=journalDropdown(node,'다꾸',panel);
 journalMediaLabel(picker.trigger,'design','다꾸');
 picker.trigger.onmousedown=saveSelection;
 const sets=node('div','','journal-set-list');
 sets.setAttribute('role','group');sets.setAttribute('aria-label','한 번에 꾸미기');
 panel.append(borders,sets);
 return {...picker,borders,sets};
}

// Stickers stand in the paper's own row, beside 다꾸.
function journalStickerPicker(node,stickers,saveSelection){
 const picker=journalDropdown(node,'',stickers);
 picker.menu.classList.add('journal-sticker-menu');
 journalMediaLabel(picker.trigger,'sticker','');
 picker.trigger.setAttribute('aria-label','스티커');picker.trigger.title='스티커';
 picker.trigger.onmousedown=event=>{saveSelection();event.preventDefault()};
 return picker;
}

// Draw on the page with a finger, pen or mouse. The result is an ordinary journal
// picture, so placement, saving and privacy follow the existing photo rules.
function journalSketch(node,b,insert){
 const dialog=node('dialog','','journal-sketch'),canvas=node('canvas'),tools=node('div','','journal-sketch-tools'),actions=node('div','','journal-sketch-actions'),status=node('p','','message');
 dialog.setAttribute('aria-label','직접 그리기');canvas.width=720;canvas.height=540;
 canvas.setAttribute('role','img');canvas.setAttribute('aria-label','손가락이나 펜으로 그리는 영역');status.setAttribute('role','status');
 const ctx=canvas.getContext('2d'),strokes=[];
 let color='#332b3e',mode='pen',width=6,active=null;
 function paint(){
  ctx.clearRect(0,0,canvas.width,canvas.height);ctx.lineCap=ctx.lineJoin='round';
  for(const stroke of strokes){
   ctx.globalCompositeOperation=stroke.mode==='eraser'?'destination-out':'source-over';
   ctx.globalAlpha=stroke.mode==='marker'?.4:1;ctx.strokeStyle=stroke.color;ctx.lineWidth=stroke.width;
   ctx.beginPath();ctx.moveTo(...stroke.points[0]);
   for(const point of stroke.points)ctx.lineTo(...point);
   ctx.stroke();
  }
  ctx.globalAlpha=1;ctx.globalCompositeOperation='source-over';
  undo.disabled=clear.disabled=done.disabled=!strokes.length;
 }
 const point=event=>{const box=canvas.getBoundingClientRect();return [(event.clientX-box.left)*canvas.width/box.width,(event.clientY-box.top)*canvas.height/box.height]};
 canvas.onpointerdown=event=>{
  if(active||event.button)return;
  event.preventDefault();canvas.setPointerCapture(event.pointerId);
  active={id:event.pointerId,mode,color,width:mode==='pen'?width:width*4,points:[point(event)]};strokes.push(active);paint();
 };
 canvas.onpointermove=event=>{if(active?.id===event.pointerId){active.points.push(point(event));paint()}};
 canvas.onpointerup=canvas.onpointercancel=event=>{if(active?.id===event.pointerId)active=null};
 function choice(group,label,name,selected,pick){
  const button=b(label,()=>{pick();for(const other of group.children)other.setAttribute('aria-pressed',String(other===button))});
  button.setAttribute('aria-label',name);button.title=name;button.setAttribute('aria-pressed',String(selected));group.append(button);return button;
 }
 const modes=node('div','','journal-sketch-group'),colors=node('div','','journal-sketch-group'),widths=node('div','','journal-sketch-group');
 for(const [value,label] of [['pen','펜'],['marker','형광펜'],['eraser','지우개']])choice(modes,label,'그리기 '+label,value===mode,()=>{mode=value});
 for(const [value,name] of [['#332b3e','먹색'],['#c2525e','빨강'],['#e3a83b','노랑'],['#6f9562','초록'],['#4d74b8','파랑'],['#8d6bb8','보라']])
  choice(colors,'','그리기 색 '+name,value===color,()=>{color=value}).style.setProperty('--swatch',value);
 colors.classList.add('journal-sketch-colors');
 for(const [value,label] of [[3,'가늘게'],[6,'보통'],[12,'굵게']])choice(widths,label,'선 '+label,value===width,()=>{width=value});
 const undo=b('되돌리기',()=>{strokes.pop();paint()}),clear=b('모두 지우기',()=>{strokes.length=0;paint()}),done=b('일기에 붙이기',finish,'primary');
 function finish(){
  // Crop to the drawing, then keep it inside the existing inline picture limit.
  const {data}=ctx.getImageData(0,0,canvas.width,canvas.height);
  let left=canvas.width,top=canvas.height,right=-1,bottom=-1;
  for(let y=0;y<canvas.height;y++)for(let x=0;x<canvas.width;x++)if(data[(y*canvas.width+x)*4+3]){
   left=Math.min(left,x);right=Math.max(right,x);top=Math.min(top,y);bottom=Math.max(bottom,y);
  }
  if(right<0){status.textContent='그림을 먼저 그려 주세요.';return}
  left=Math.max(0,left-8);top=Math.max(0,top-8);right=Math.min(canvas.width,right+9);bottom=Math.min(canvas.height,bottom+9);
  const crop=document.createElement('canvas');
  // Free placement accepts proportions up to 5:1.
  const w=Math.max(right-left,(bottom-top)/4),h=Math.max(bottom-top,(right-left)/4);
  for(let scale=1;scale>.2;scale*=.8){
   crop.width=Math.ceil(w*scale);crop.height=Math.ceil(h*scale);
   crop.getContext('2d').drawImage(canvas,left,top,right-left,bottom-top,(w-right+left)*scale/2,(h-bottom+top)*scale/2,(right-left)*scale,(bottom-top)*scale);
   const src=crop.toDataURL('image/png');
   if(src.length<=145000){
    dialog.close();
    if(insert(src)){strokes.length=0;paint()}
    return;
   }
  }
  status.textContent='그림이 너무 복잡해요. 조금 지운 뒤 다시 붙여 주세요.';
 }
 tools.append(modes,colors,widths);actions.append(undo,clear,b('닫기',()=>dialog.close()),done);
 dialog.append(node('h3','직접 그리기'),canvas,tools,status,actions);paint();
 return {dialog,open(){status.textContent='';dialog.showModal()}};
}

// After photos are chosen, they are framed before they go into the entry, as in a photo-sharing app:
// one shape for all, drag to place, pinch to enlarge, a filter, brightness and an order (owner requests, December 31, 2026).
// open() answers with [{file,crop,tones}] in order and their shape, or null when the writer cancels.
const journalPhotoFilters=[['원본',[]],['화사하게',[['brightness',1.08],['saturate',1.2]]],['선명하게',[['contrast',1.15],['saturate',1.15]]],
 ['따뜻하게',[['sepia',.25],['saturate',1.3],['brightness',1.04]]],['차분하게',[['saturate',.75],['contrast',.95],['brightness',1.05]]],
 ['필름',[['sepia',.2],['contrast',.9],['brightness',1.08],['saturate',.9]]],['흑백',[['grayscale',1],['contrast',1.05]]]];
function journalPhotoCrop(node,b){
 const dialog=node('dialog','','journal-crop'),head=node('div','','journal-crop-head'),title=node('h3'),stage=node('div','','journal-crop-stage'),frame=node('div','','journal-crop-frame'),picture=node('img');
 const panel=node('div','','journal-crop-panel'),shapes=node('div','','journal-crop-shapes'),filters=node('div','','journal-crop-filters'),light=node('input'),lightRow=node('label','','journal-crop-slider'),zoom=node('input'),zoomRow=node('label','','journal-crop-slider journal-crop-zoom');
 const tabs=node('div','','journal-crop-tabs'),strip=node('div','','journal-crop-strip'),order=node('div','','journal-crop-order'),status=node('p','','message');
 dialog.setAttribute('aria-label','사진 꾸미기');status.setAttribute('role','status');picture.alt='';picture.draggable=false;
 frame.tabIndex=0;frame.setAttribute('role','group');frame.setAttribute('aria-label','사진 위치. 끌거나 화살표 키로 옮기기');
 for(const [part,label] of [[shapes,'사진 모양'],[filters,'필터'],[strip,'고른 사진과 순서'],[tabs,'사진 꾸미기 종류']]){part.setAttribute('role','group');part.setAttribute('aria-label',label)}
 zoom.type=light.type='range';zoom.min=1;zoom.max=4;zoom.step=.01;zoomRow.append(node('span','확대'),zoom);
 light.min=-40;light.max=40;light.step=1;lightRow.append(node('span','밝기'),light);
 const ratios=[[0,'원본'],[1,'1:1'],[.8,'4:5'],[16/9,'16:9']],limit=(value,low,high)=>Math.min(high,Math.max(low,value));
 let items=[],at=0,ratio=0,filter=0,answer=null,run=0;
 const photo=()=>items[at];
 // Photos that turn in one place share a shape. Theirs is the first one's, short of a very long or tall picture.
 const shape=()=>ratio||(items.length>1?limit(items[0].natural,.5,2.5):items[0].natural);
 const tones=item=>[...journalPhotoFilters[filter][1],...(item.light?[['brightness',1+item.light/100]]:[])];
 const toneStyle=list=>list.map(([kind,amount])=>kind+'('+amount+')').join(' ')||'none';
 // How much of the photo the frame shows across and down.
 function view(item){const r=shape();return r>=item.natural?[1/item.zoom,item.natural/r/item.zoom]:[r/item.natural/item.zoom,1/item.zoom]}
 function settle(item){const [w,h]=view(item);item.x=limit(item.x,w/2,1-w/2);item.y=limit(item.y,h/2,1-h/2)}
 function place(shift=0){
  const item=photo();if(!item)return;
  settle(item);const [w,h]=view(item);
  frame.style.setProperty('--shape',shape());frame.style.setProperty('--shift',shift+'px');
  Object.assign(picture.style,{width:100/w+'%',height:100/h+'%',left:-(item.x-w/2)/w*100+'%',top:-(item.y-h/2)/h*100+'%',filter:toneStyle(tones(item))});
  zoom.value=item.zoom;zoom.setAttribute('aria-valuetext',Math.round(item.zoom*100)+'%');light.value=item.light
 }
 const press=(group,name,value)=>{for(const button of group.children)button.setAttribute('aria-pressed',String(button.dataset[name]===String(value)))};
 function show(i){
  at=limit(i,0,items.length-1);const item=photo();picture.src=item.url;
  title.textContent=items.length>1?'사진 '+(at+1)+' / '+items.length:'사진';
  press(shapes,'ratio',ratio);press(filters,'filter',filter);
  for(const sample of filters.querySelectorAll('img'))sample.src=item.url;
  strip.hidden=order.hidden=items.length<2;
  strip.replaceChildren(...items.map((other,n)=>{
   const cell=node('div','','journal-crop-item'),thumb=b('',()=>{if(!moved)show(items.indexOf(other))},'journal-crop-thumb'),small=node('img');small.src=other.url;small.alt='';small.draggable=false;small.style.filter=toneStyle(tones(other));
   thumb.append(small,node('span',String(n+1)));thumb.setAttribute('aria-label','사진 '+(n+1)+' 보기');thumb.setAttribute('aria-pressed',String(n===at));cell.append(thumb);
   if(n===at){const drop=b('',()=>{URL.revokeObjectURL(items.splice(at,1)[0].url);show(at)},'journal-crop-drop');drop.setAttribute('aria-label','이 사진 빼기');drop.title='이 사진 빼기';cell.append(drop)}
   return cell
  }));
  earlier.disabled=at===0;later.disabled=at===items.length-1;place()
 }
 function move(to){const [item]=items.splice(at,1);items.splice(to,0,item);show(to)}
 for(const [value,label] of ratios){const button=b(label,()=>{ratio=value;show(at)});button.dataset.ratio=value;shapes.append(button)}
 journalPhotoFilters.forEach(([label,list],i)=>{
  const button=b('',()=>{filter=i;show(at)},'journal-crop-filter'),sample=node('img');sample.alt='';sample.draggable=false;sample.style.filter=toneStyle(list);
  button.append(sample,node('span',label));button.dataset.filter=i;filters.append(button)
 });
 zoom.oninput=()=>{photo().zoom=+zoom.value;place()};
 // The middle is the photo as it was taken, and easy to find again.
 light.oninput=()=>{photo().light=Math.abs(+light.value)<3?0:+light.value;place()};
 light.onchange=()=>show(at);
 const parts={crop:[shapes,zoomRow],filter:[filters],light:[lightRow]};
 function tab(name){press(tabs,'part',name);for(const [key,list] of Object.entries(parts))for(const part of list)part.hidden=key!==name}
 for(const [name,label] of [['crop','자르기'],['filter','필터'],['light','밝기']]){const button=b(label,()=>tab(name));button.dataset.part=name;tabs.append(button)}
 function enlarge(times){const item=photo();item.zoom=limit(item.zoom*times,1,4);place()}
 // One finger places the photo; where it has no more room to the side, it turns to the next one. Two fingers enlarge.
 const fingers=new Map();let over=0;
 const apart=()=>{const [p,q]=[...fingers.values()];return Math.hypot(p.x-q.x,p.y-q.y)};
 frame.onpointerdown=event=>{
  if(event.button||fingers.size>1||done.disabled)return;
  event.preventDefault();frame.focus({preventScroll:true});frame.setPointerCapture(event.pointerId);fingers.set(event.pointerId,{x:event.clientX,y:event.clientY});over=0;frame.classList.add('moving')
 };
 frame.onpointermove=event=>{
  const last=fingers.get(event.pointerId),item=photo();if(!last)return;
  const before=fingers.size>1?apart():0,dx=event.clientX-last.x,dy=event.clientY-last.y,box=frame.getBoundingClientRect();
  fingers.set(event.pointerId,{x:event.clientX,y:event.clientY});
  if(fingers.size>1){over=0;if(before)enlarge(apart()/before);return}
  const [w,h]=view(item),wanted=item.x-(dx+over)/box.width*w;
  item.x=wanted;item.y-=dy/box.height*h;settle(item);
  over=(item.x-wanted)*box.width/w;place(items.length>1?over*.6:0)
 };
 frame.onpointerup=frame.onpointercancel=event=>{
  if(!fingers.delete(event.pointerId)||fingers.size)return;
  frame.classList.remove('moving');const turn=event.type==='pointerup'&&Math.abs(over)>50?at-Math.sign(over):at;over=0;
  if(turn!==at&&items[turn])show(turn);else place()
 };
 frame.addEventListener('wheel',event=>{event.preventDefault();if(!done.disabled)enlarge(Math.exp(-event.deltaY/400))},{passive:false});
 frame.onkeydown=event=>{
  const step={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[event.key];
  if(done.disabled)return;
  if(step){const item=photo(),[w,h]=view(item);item.x+=step[0]*w*.05;item.y+=step[1]*h*.05}
  else if(/^[+=-]$/.test(event.key)){event.preventDefault();return enlarge(event.key==='-'?1/1.1:1.1)}
  else return;
  event.preventDefault();place()
 };
 // A small photo below is dragged to its place in the order.
 let held=null,moved=false;
 strip.onpointerdown=event=>{moved=false;const i=[...strip.children].indexOf(event.target.closest('.journal-crop-item'));held=i<0||event.button||done.disabled||event.target.closest('.journal-crop-drop')?null:{id:event.pointerId,i,x:event.clientX}};
 strip.onpointermove=event=>{
  if(held?.id!==event.pointerId||!moved&&Math.abs(event.clientX-held.x)<10)return;
  if(!moved){moved=true;strip.setPointerCapture(event.pointerId);show(held.i)}
  const to=[...strip.children].findIndex(e=>{const box=e.getBoundingClientRect();return event.clientX>=box.left&&event.clientX<=box.right});
  if(to>=0&&to!==at)move(to)
 };
 strip.onpointerup=strip.onpointercancel=()=>{held=null;setTimeout(()=>{moved=false})};
 // Dragging is the way to order. These appear for a keyboard or a screen reader.
 const earlier=b('순서 앞',()=>move(at-1)),later=b('순서 뒤',()=>move(at+1));
 earlier.setAttribute('aria-label','이 사진을 앞으로');later.setAttribute('aria-label','이 사진을 뒤로');order.append(earlier,later);
 const done=b('완료',()=>{answer=items.map(item=>{settle(item);const [w,h]=view(item);return {file:item.file,crop:{x:item.x-w/2,y:item.y-h/2,w,h},tones:tones(item)}});dialog.close()},'primary');
 head.append(b('취소',()=>dialog.close(),'secondary'),title,done);frame.append(picture);stage.append(frame);
 panel.append(shapes,zoomRow,filters,lightRow);dialog.append(head,stage,status,strip,order,panel,tabs);
 async function open(files){
  const mine=++run;answer=null;items=[];at=ratio=filter=0;done.disabled=true;title.textContent='사진';status.textContent='사진 준비 중…';picture.removeAttribute('src');strip.hidden=order.hidden=true;fingers.clear();tab('crop');
  panel.inert=tabs.inert=true;
  const closed=new Promise(resolve=>dialog.addEventListener('close',resolve,{once:true}));dialog.showModal();
  for(const file of files){
   const url=URL.createObjectURL(file),test=new Image();test.src=url;
   try{await test.decode();if(!test.naturalWidth)throw Error();if(mine!==run||!dialog.open)throw Error();items.push({file,url,natural:test.naturalWidth/test.naturalHeight,zoom:1,light:0,x:.5,y:.5})}
   catch{URL.revokeObjectURL(url)}
  }
  const opened=items.length;
  if(dialog.open){if(opened){status.textContent='';done.disabled=panel.inert=tabs.inert=false;show(0);frame.focus({preventScroll:true})}else dialog.close()}
  await closed;const shared=items.length?shape():1;
  for(const item of items)URL.revokeObjectURL(item.url);
  for(const image of [picture,...filters.querySelectorAll('img')])image.removeAttribute('src');strip.replaceChildren();
  return {opened,photos:answer,ratio:shared}
 }
 return {dialog,open};
}

function journalMoodPicker(node,b,initial,changed){
 const panel=node('div','','journal-mood-panel'),choices=node('div','','journal-mood-options');
 const picker=journalDropdown(node,'Mood',panel,'start');
 picker.menu.classList.add('journal-mood');
 panel.append(choices);
 let value=Object.hasOwn(journalMoods,initial)?initial:'';
 function refresh(){
  journalMoodLabel(picker.trigger,value);
  picker.trigger.classList.toggle('journal-has-mood',!!value);
  picker.trigger.setAttribute('aria-label',value?'Mood · '+journalMoods[value]:'Mood');
  for(const button of choices.children){
   button.setAttribute('aria-pressed',String(button.value===value));
   // A saved rainy-day entry can still be displayed and cleared.
   button.hidden=button.value==='rainy'&&value!=='rainy';
  }
 }
 for(const id of Object.keys(journalMoods)){
  const button=b('',()=>{
   value=value===id?'':id;
   picker.close(true);refresh();changed();
  });
  journalMoodLabel(button,id);
  button.value=id;choices.append(button);
 }
 refresh();
 return {...picker,get value(){return value}};
}

const journalPapers={plain:'기본',lined:'줄 노트',grid:'모눈 노트',dotted:'도트 노트',ringnote:'링 노트',airmail:'편지지',wildflower:'들꽃',eucalyptus:'잎사귀',sunset:'노을',night:'밤하늘',news:'신문지',craft:'크래프트',pool:'수영장',sea:'바닷가',track:'운동장',cherry:'벚꽃',snow:'겨울',aurora:'오로라'};
// A paper with matching stickers: [sticker, horizontal place, size, angle]. A tape's size is a share of the page.
const journalSets=[
 ['들꽃 산책','wildflower',[['tape-sage',250,42,0],['wc-fern',590,80,0],['wc-poppy',760,84,0],['wc-lavender',925,80,4]]],
 ['숲속 티켓','eucalyptus',[['ticket',90,84,352],['wc-eucalyptus',590,84,0],['tag',760,80,8],['wax',925,64,0]]],
 ['노을 편지','sunset',[['tape-floral',250,42,0],['postage',590,84,356],['wc-lavender',760,84,0],['wax',925,64,8]]],
 ['별밤','night',[['tape-grid',250,42,0],['word-goodday',590,84,0],['wc-moon',760,80,0],['star',925,56,10]]],
 ['콜라주','news',[['tape-kraft',250,42,0],['receipt',590,84,354],['newsprint',760,84,4],['wax',925,64,0]]],
 ['공부 노트','ringnote',[['clip',90,72,14],['pencil',590,70,8],['book',760,78,0],['check',925,60,6]]],
 ['수영하는 날','pool',[['goggles',90,76,352],['swimmer',590,84,0],['swimring',760,80,0],['towel',925,68,6]]],
 ['바다 산책','sea',[['shell',90,72,350],['whale',590,84,0],['palm',760,84,0],['starfish',925,68,10]]],
 ['운동 일기','track',[['dumbbell',90,76,348],['sneaker',590,84,0],['sportbottle',760,80,6],['medal',925,72,0]]],
];
function journalDecorations({node,b,picker,initial,readText,changed,active,applySet}){
 const mood=journalMoodPicker(node,b,initial?.mood,changed);
 const {menu:toggle,close,borders:list,sets}=picker;
 let layout=Object.hasOwn(journalPapers,initial?.layout)?initial.layout:'plain';
 for(const [id,label] of Object.entries(journalPapers)){
  const option=b('',()=>{
   close(true);
   if(layout!==id){layout=id;changed()}
  },'journal-border-option');
  // The sample is the real paper, drawn small.
  const sample=node('span','Aa','journal-border-sample');
  sample.dataset.journalLayout=id;sample.setAttribute('aria-hidden','true');
  option.dataset.layout=id;option.append(sample,node('span',label));list.append(option);
 }
 for(const [name,paper,stickers] of applySet?journalSets:[]){
  const option=b('',()=>{
   if(!applySet(stickers))return;
   close(true);layout=paper;changed();
  },'journal-set-option');
  const art=node('span');art.dataset.journalSticker=stickers.at(-2)[0];art.setAttribute('aria-hidden','true');
  option.append(art,node('span',name));sets.append(option);
 }
 sets.hidden=!sets.children.length;
 // Music recommendations still use the five existing soundtrack categories.
 const genres={excited:'happy',proud:'happy',hopeful:'happy',inspired:'happy',curious:'happy',nostalgic:'acoustic',
  thoughtful:'calm',relaxed:'calm',tired:'calm',anxious:'calm',stressed:'calm',sad:'rainy',lonely:'rainy',angry:'calm'};
 const music=journalMusic(node,b,initial,changed,active,()=>genres[mood.value]||mood.value||journalMood(readText()),journalPreferences());
 // Keep earlier visual fields on existing entries without exposing export controls.
 const appearance={font:'serif',ratio:'square',photo:'fit'};
 for(const key of ['font','ratio','photo','align','zoom','x','y']){
  if(initial?.[key]!=null)appearance[key]=initial[key];
 }
 function design(){
  return {layout,...appearance,...(mood.value?{mood:mood.value}:{}),...music.selection};
 }
 let saved=JSON.stringify(design());
 function refresh(){
  if(list.dataset.selected===layout)return;
  list.dataset.selected=layout;
  for(const option of list.children)option.setAttribute('aria-pressed',String(option.dataset.layout===layout));
 }
 refresh();
 return {toggle,mood:mood.menu,music,design,refresh,get layout(){return layout},get dirty(){return saved!==JSON.stringify(design())},
  acknowledge(value){saved=JSON.stringify(value)},
  disable(flag){
   music.panel.inert=mood.menu.inert=music.toggle.disabled=flag;
   if(flag)mood.close();
  }};
}

// Rendering below serves the public feed and a writer's own journal.
function journalLines(ctx,text,width){
 const lines=[];
 const segmenter=typeof Intl.Segmenter==='function'?new Intl.Segmenter(undefined,{granularity:'grapheme'}):null;
 for(const paragraph of text.split('\n')){
  let line='';
  for(const word of paragraph.match(/\S+|\s+/gu)||[]){
   if(ctx.measureText(line+word).width<=width){line+=word;continue}
   if(line){lines.push(line);line=''}
   // The space at a turn of the line belongs to neither line.
   if(!word.trim())continue;
   const parts=segmenter?Array.from(segmenter.segment(word),x=>x.segment):Array.from(word);
   for(const part of parts){
    if(line&&ctx.measureText(line+part).width>width){lines.push(line);line=''}
    line+=part;
   }
  }
  lines.push(line);
 }
 return lines;
}

// Shared pictures carry the same paper as the entry. The art is loaded before drawing.
const journalPaperArt={wildflower:'wildflower-top',eucalyptus:'eucalyptus-top',sunset:'sunset-top',night:'night-top',news:'page-news',craft:'page-craft',airmail:'postage',pool:'pool-top',sea:'sea-top',aurora:'aurora-top',snow:'snow-top',cherry:'cherry-top',track:'track-top'};
// Papers painted as one band across the top of the page.
const journalBandPapers=new Set(['sunset','night','pool','sea','aurora','snow','cherry','track']);
const journalPaperFeet={wildflower:'wildflower-foot',eucalyptus:'eucalyptus-foot'};
const journalPaperImages=new Map();
function loadJournalPaper(layout){
 return Promise.all([journalPaperArt[layout],journalPaperFeet[layout]].filter(Boolean).map(loadJournalArt));
}
function loadJournalArt(name){
 if(!journalPaperImages.has(name)){
  const image=new Image();image.src=journalArtUrl(name);
  // A picture without its paper is better than no picture, so a failed load is not fatal.
  journalPaperImages.set(name,{image,ready:image.decode().catch(()=>journalPaperImages.delete(name))});
 }
 return journalPaperImages.get(name).ready;
}
// Returns how far the writing moves down to clear the artwork.
function drawJournalFrame(ctx,layout,height){
 const w=1080,edge=36,inside=ctx.fillStyle,image=journalPaperImages.get(journalPaperArt[layout])?.image,ready=!!image?.naturalWidth;
 const page=()=>{ctx.fillStyle=inside;ctx.fillRect(edge,edge,w-2*edge,height-2*edge)};
 if(layout==='ringnote'){
  ctx.fillStyle='#c9d0c0';ctx.fillRect(0,0,w,height);page();
  for(let y=80;y<height-60;y+=54){
   ctx.fillStyle='#d8d0c2';ctx.beginPath();ctx.arc(54,y,8,0,7);ctx.fill();
   ctx.fillStyle='#8d8478';ctx.fillRect(12,y-3,42,5);
  }
 }else if(layout==='airmail'){
  for(let i=-Math.ceil(height/44);i<w/44;i++){
   ctx.fillStyle=i%2?'#b4665f':'#5d7793';ctx.beginPath();
   ctx.moveTo(i*44,height);ctx.lineTo(i*44+24,height);ctx.lineTo(i*44+24+height,0);ctx.lineTo(i*44+height,0);ctx.fill();
  }
  page();if(ready)ctx.drawImage(image,w-300,58,230,110);
 }else if(ready&&(layout==='news'||layout==='craft')){
  ctx.fillStyle=ctx.createPattern(image,'repeat');ctx.fillRect(0,0,w,height);page();
 }else if(ready&&journalBandPapers.has(layout)){ctx.drawImage(image,0,0,w,236);return 170}
 else if(ready){
  ctx.drawImage(image,0,0,528,220);
  const foot=journalPaperImages.get(journalPaperFeet[layout])?.image;
  if(foot?.naturalWidth)ctx.drawImage(foot,w-528,height-220,528,220);
  return 170;
 }else if(layout==='grid'){
  ctx.fillStyle='#dfe7f1';
  for(let x=54;x<w;x+=54)ctx.fillRect(x,0,2,height);
  for(let y=54;y<height;y+=54)ctx.fillRect(0,y,w,2);
 }else if(layout==='dotted'){
  ctx.fillStyle='#c3cad8';
  for(let x=25;x<w;x+=50)for(let y=25;y<height;y+=50){ctx.beginPath();ctx.arc(x,y,3,0,7);ctx.fill()}
 }
 return 0;
}

// Stickers as the pictures draw them, read from the entry on screen. Sizes follow a phone page 360px wide.
// `x` and `y` are shares of the paper. A sticker in the text keeps its place in the writing.
const journalPhonePage=360,journalPhoneScale=920/journalPhonePage;
async function journalStickerMarks(page){
 // A reader who hid the decorations shares the entry without them.
 if(!page||page.closest('.journal-reading-mode'))return [];
 const length=page.textContent.length||1;
 // Measure the actual rendered fragment, rather than interpreting a bottom-of-paper
 // percentage as a percentage of the differently shaped Instagram image.
 const fragments='.journal-rich-fragment,.diary-rich-editor',roots=page.matches(fragments)?[page]:[...page.querySelectorAll(fragments)];
 const writing=new Map();let total=0;
 for(const root of roots.length?roots:[page]){
  const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT),range=document.createRange(),words=[],before=total;
  for(let text;text=walker.nextNode();)if(!text.parentElement.closest('[data-journal-sticker]'))for(const word of text.data.matchAll(/\S+/g)){
   range.setStart(text,word.index);range.setEnd(text,word.index+word[0].length);
   for(const box of range.getClientRects())words.push({box,from:total,to:total+word[0].length});
   total+=word[0].length;
  }
  writing.set(root,{words,before,photos:[...root.querySelectorAll('img')].map(photo=>photo.getBoundingClientRect())});
 }
 // Where a sticker stands in the writing: below all of it (`afterText`), on its own between two
 // lines (`gap`), or level with some words (`level`). Shares count letters, not spaces.
 function sourceGeometry(el){
  const root=el.closest(fragments)||page,source=writing.get(root);
  const box=el.getBoundingClientRect(),paper=root.getBoundingClientRect();
  if(!paper.width||!box.width||!source?.words.length)return null;
  const unit=920/paper.width,middle=box.top+box.height/2,graze=Math.min(12,box.height/5);
  const x=(box.left+box.width/2-paper.left)/paper.width,above=source.words.filter(word=>word.box.bottom<=box.top+graze);
  if(above.length===source.words.length)return {x,afterText:Math.max(0,(middle-Math.max(...above.map(word=>word.box.bottom)))*unit)};
  const level=source.words.filter(word=>!above.includes(word)&&word.box.top<box.bottom-graze);
  if(level.length)return {x,level:(Math.min(...level.map(word=>word.from))+Math.max(...level.map(word=>word.to)))/2/total};
  if(source.photos.some(photo=>photo.left<box.right&&photo.right>box.left&&photo.top<box.bottom&&photo.bottom>box.top))return {x};
  const from=above.length?Math.max(...above.map(word=>word.box.bottom)):paper.top;
  return {x,gap:{share:Math.max(source.before,...above.map(word=>word.to))/total,y:(middle-from)*unit}};
 }

 const marks=await Promise.all([...page.querySelectorAll('[data-journal-sticker]')].map(async el=>{
  const id=el.dataset.journalSticker,g=journalGeometry(el.dataset.journalPlacement),[least,limit]=journalLengthLimits(el);
  const clamp=n=>Math.max(least,Math.min(limit,n)),before=document.createRange();
  before.setStart(page,0);before.setEndBefore(el);
  const words=el.dataset.journalNote,wrapped=el.hasAttribute('data-journal-wrap');
  const size=g?g.legacy?g.size:clamp(g.size/1000*journalPhonePage):words!==undefined?144:wrapped?Math.max(44,(Number(el.dataset.journalWrap)||260)/1000*journalPhonePage):26;
  const image=new Image();image.src=journalStickerUrl(id);
  try{await image.decode()}catch{return null}
  const measured=g?sourceGeometry(el):null;
  const mark={image,size:size*journalPhoneScale,x:measured?.x??(g?g.x/1000:1),y:measured?.level??(g?g.y/1000:before.toString().length/length),
   afterText:measured?.afterText,gap:measured?.gap,angle:(g?.angle||0)*Math.PI/180,layer:g?.layer||0,inText:!g||measured?.level!==undefined,label:journalStickerLabels.get(id)};
  if(el.hasAttribute('data-journal-stretch'))mark.thick=Math.max(18,Math.min(44,size*1000/g.ratio))*journalPhoneScale;
  if(words){
   // The place of the writing on each memo is written once, in the memo's own styles.
   const css=getComputedStyle(el),after=getComputedStyle(el,'::after'),value=(name,initial)=>Number(css.getPropertyValue('--note-'+name))||initial;
   const label=/^(label|dymo|date)$/.test(id),line=/^(dymo|date)$/.test(id),font=css.getPropertyValue('--note-font').trim()||"'Gowun Dodum',sans-serif";
   mark.note={text:line?words.toUpperCase():words,x:value('x',0),y:value('y',0),w:value('w',.72),h:value('h',.7),size:value('size',.085),lead:value('lead',1.3),
    ink:css.getPropertyValue('--note-ink').trim()||after.color,font,weight:line?'700 ':'',center:label,line};
   await document.fonts?.load?.(mark.note.weight+'40px '+font,words).catch(()=>{});
  }
  return mark;
 }));
 return marks.filter(Boolean).sort((a,b)=>a.layer-b.layer);
}
function drawJournalSticker(ctx,{image,thick,angle,note,at:{x,y,scale},size}){
 const long=size*scale;
 ctx.save();ctx.translate(x,y);ctx.rotate(angle);
 if(thick){
  // A long tape repeats its pattern and keeps its torn ends.
  const tall=thick*scale,w=tall*image.naturalWidth/image.naturalHeight,l=-long/2,t=-tall/2,tooth=4*journalPhoneScale;
  ctx.beginPath();
  for(const [i,px] of [0,1,0,1,0].entries())ctx.lineTo(-l-px*tooth,t+tall*i/4);
  for(const [i,px] of [0,1,0,1,0].entries())ctx.lineTo(l+px*tooth,-t-tall*i/4);
  ctx.clip();
  for(let left=l;left<-l;left+=w)ctx.drawImage(image,left,t,w+1,tall);
 }else{
  const fit=long/Math.max(image.naturalWidth,image.naturalHeight),w=image.naturalWidth*fit,h=image.naturalHeight*fit;
  ctx.drawImage(image,-w/2,-h/2,w,h);
 }
 if(note){
  const font=Math.max(11*journalPhoneScale*scale,long*note.size),w=long*note.w,h=long*note.h,left=long*note.x-w/2,top=long*note.y-h/2;
  ctx.beginPath();ctx.rect(left,top,w,h);ctx.clip();
  ctx.fillStyle=note.ink;ctx.font=note.weight+font+'px '+note.font;ctx.textAlign=note.center?'center':'left';
  const lines=note.line?[note.text]:journalLines(ctx,note.text,w);
  lines.forEach((line,i)=>ctx.fillText(line,note.center?left+w/2:left,top+font*note.lead*(i+.5)+font*.35));
 }
 ctx.restore();
}
// Keep stickers deliberately arranged below the text as one composition. The
// group moves vertically with the writing, never individually above it.
// Only a uniform group scale is allowed when the new image is narrower/shorter.
function journalFooterStickerLayout(marks,tallest=320){
 const footer=marks.filter(mark=>Number.isFinite(mark.afterText));
 if(!footer.length)return null;
 const pieces=footer.map(mark=>{
  const tall=mark.thick||mark.size,c=Math.abs(Math.cos(mark.angle)),s=Math.abs(Math.sin(mark.angle));
  return {mark,w:(mark.size*c+tall*s)/2,h:(mark.size*s+tall*c)/2};
 });
 const top=Math.min(...pieces.map(p=>p.mark.afterText-p.h));
 const width=Math.max(...pieces.map(p=>p.mark.x*920+p.w))-Math.min(...pieces.map(p=>p.mark.x*920-p.w));
 const height=Math.max(...pieces.map(p=>p.mark.afterText+p.h))-top;
 const scale=Math.min(1,920/Math.max(1,width),tallest/Math.max(1,height));
 return {pieces,top,scale,height:height*scale};
}
function placeJournalFooterStickers(group,page,area,bodyEnd){
 if(!group)return;
 const {pieces,top,scale,height}=group;
 const left=Math.min(...pieces.map(p=>p.mark.x*920-p.w)),right=Math.max(...pieces.map(p=>p.mark.x*920+p.w));
 const xShift=Math.max(area[0]-(80+left*scale),Math.min(area[2]-(80+right*scale),0));
 const y=bodyEnd+16;
 if(y+height>area[3])return false;
 for(const {mark,w,h} of pieces){
  const cx=80+mark.x*920*scale+xShift,cy=y+(mark.afterText-top)*scale;
  const box=[cx-w*scale,cy-h*scale,cx+w*scale,cy+h*scale];
  page.taken.push(box);page.stickers.push({...mark,at:{x:cx,y:cy,scale}});
 }
 return true;
}
// Stickers standing on their own between two lines keep that place: empty lines are opened for each
// group where the same words end, however the writing is wrapped in the picture. `room` tells how many
// lines are left on a page, so that no group is divided over two pictures.
function journalOpenStickerRows(lines,marks,{title='',step,tallest,room=()=>Infinity}){
 const letters=text=>text.replace(/\s/g,'').length,skip=letters(title),total=lines.reduce((n,line)=>n+letters(line),0)-skip;
 const groups=new Map(),out=[],bands=[];let at=0,count=0;
 for(const mark of marks)groups.set(mark.gap.share,[...groups.get(mark.gap.share)||[],{...mark,afterText:mark.gap.y}]);
 for(const [share,members] of [...groups].sort((a,b)=>a[0]-b[0])){
  const target=skip+Math.round(share*total),group=journalFooterStickerLayout(members,tallest),rows=Math.ceil((group.height+24)/step);
  while(at<lines.length&&count<target){count+=letters(lines[at]);out.push(lines[at++])}
  const last=bands.at(-1),floor=last?last.at+last.rows:0;
  while(out.length>floor&&!out.at(-1).trim())out.pop();
  while(at<lines.length&&!lines[at].trim())at++;
  const left=room(out.length);
  if(rows>left)out.push(...Array(left).fill(''));
  bands.push({at:out.length,rows,group});out.push(...Array(rows).fill(''));
 }
 return {lines:[...out,...lines.slice(at)],bands};
}
// Each sticker keeps its own place. Where the picture has writing there, it moves to the nearest free
// place, so no word is ever covered. Returns the stickers that found no room.
function placeJournalStickers(marks,pages,area){
 const written=pages.filter(page=>!page.photo),last=written.length-1;
 const hits=(box,list)=>list.some(o=>box[0]<o[2]&&box[2]>o[0]&&box[1]<o[3]&&box[3]>o[1]);
 return marks.filter(mark=>{
  const place=Math.min(last,Math.floor(mark.y*written.length)),cos=Math.abs(Math.cos(mark.angle)),sin=Math.abs(Math.sin(mark.angle));
  const tall=mark.thick||mark.size,wide=mark.size*cos+tall*sin,high=mark.size*sin+tall*cos;
  const order=[...new Set([place,last,...written.keys()])];
  for(const index of order){
   const page=written[index],down=index===place?mark.y*written.length-place:mark.y;
   // The date and the name are the last two. A sticker in the text stays level with its words.
   const said=page.words.slice(0,-2),from=mark.inText&&said.length?said[0][1]:area[1],to=mark.inText&&said.length?said.at(-1)[3]:area[3];
   for(const scale of mark.note?[1,.8]:[1,.75,.55]){
    const w=wide*scale/2,h=high*scale/2,[left,top,right,bottom]=[area[0]+w,area[1]+h,area[2]-w,area[3]-h];
    if(left>right||top>bottom)continue;
    const x=Math.max(left,Math.min(right,area[0]+mark.x*(area[2]-area[0]))),y=Math.max(top,Math.min(bottom,from+down*(to-from)));
    const box=(x,y)=>[x-w,y-h,x+w,y+h];
    let best=hits(box(x,y),[...page.words,...page.taken,...page.photos])?null:[0,x,y];
    for(const taken of best?[]:[[...page.words,...page.taken,...page.photos],[...page.words,...page.taken]]){
     for(let py=top;py<=bottom;py+=24)for(let px=left;px<=right;px+=24){
      const far=(px-x)**2+(py-y)**2;
      if((!best||far<best[0])&&!hits(box(px,py),taken))best=[far,px,py];
     }
     if(best)break;
    }
    if(!best)continue;
    page.taken.push(box(best[1],best[2]));page.stickers.push({...mark,at:{x:best[1],y:best[2],scale}});
    return false;
   }
  }
  return true;
 });
}

// Short writing sits large in the middle of its picture, as on the card. Longer writing starts at the
// top left and goes on over as many pictures as it needs. `family` is the card's own typeface.
// Everything is placed before anything is drawn: each page lists its lines, photos and stickers.
function journalCardPages(ctx,{text,title,day,image,style,photos=[],family,imageFirst=true,stickers=[]},height,top,start,end){
 const width=920,font=family||style.font,story=style.ratio==='portrait';
 const area=[48,story?200:48,1032,height-(story?230:48)];
 const blank=photo=>({photo,lines:[],images:[],words:[],photos:[],taken:[],stickers:[],shown:photo?['사진']:[]});
 function write(page,lines,y,step,x,face,align,ruled=true){
  ctx.font=face;
  for(const line of lines){
   const w=Math.min(width,ctx.measureText(line).width),left=align==='center'?x-w/2:align==='right'?x-w:x;
   page.lines.push({line,x,y,step,face,align,ruled});
   if(w)page.words.push([left-14,y-step*.72,left+w+14,y+step*.3]);
   y+=step;
  }
 }
 function show(page,image,x,y,w,h,clip){page.images.push({image,x,y,w,h,clip});page.photos.push(clip||[x,y,x+w,y+h])}
 const between=stickers.filter(mark=>mark.gap);
 // `y` is the baseline of line `from`, the first of this page.
 function placeBands(page,bands,from,y,step){
  for(const {at,rows,group} of bands)if(at>=from&&at<from+page.shown.length)
   placeJournalFooterStickers(group,page,[area[0],0,area[2],Infinity],y+(at-from-.72)*step+(rows*step-group.height)/2-16);
 }
 function layout(end){
  // An alignment or crop saved with an earlier entry keeps its layout.
  const brief=text.length<=130,size=brief?64:54,step=brief?94:80,aligned=style.align&&style.align!=='center'||style.photo==='fill';
  let words,heading=[],photoHeight=0,pages=[],bands=[];
  let centered=!aligned&&text.length<=420;
  if(centered){
   ctx.font=size+'px '+font;words=journalLines(ctx,text.trim(),width);
   ({lines:words,bands}=journalOpenStickerRows(words,between,{step,tallest:420}));
   ctx.font='42px '+font;heading=title?journalLines(ctx,title,width):[];
   const room=end-start-words.length*step-(heading.length?heading.length*58+36:0);
   if(image)photoHeight=Math.min(room-44,width*image.naturalHeight/image.naturalWidth);
   centered=image?photoHeight>=300:room>=0;
  }
  if(centered){
   const page=blank();pages.push(page);page.shown=words;
   const block=(heading.length?heading.length*58+36:0)+words.length*step+(image?photoHeight+44:0);
   let y=start+(end-start-block)/2;
   if(heading.length){write(page,heading,y+44,58,540,'42px '+font,'center',false);y+=heading.length*58+36}
   const picture=()=>{const w=photoHeight*image.naturalWidth/image.naturalHeight;show(page,image,540-w/2,y,w,photoHeight);y+=photoHeight+44};
   if(image&&imageFirst)picture();
   write(page,words,y+size,step,540,size+'px '+font,'center');placeBands(page,bands,0,y+size,step);y+=words.length*step;
   if(image&&!imageFirst){y+=44;picture()}
  }else{
   const leading=66;
   ctx.font='46px '+font;
   let lines=journalLines(ctx,title?title+'\n\n'+text:text,width);
   photoHeight=image?Math.round(height*.4):0;
   const capacity=Math.floor((end-start-5)/leading),first=Math.max(0,Math.floor((end-start-5-photoHeight)/leading));
   ({lines,bands}=journalOpenStickerRows(lines,between,{title,step:leading,tallest:Math.min(420,capacity*leading-24),
    room:used=>used<first?first-used:capacity-(used-first)%capacity}));
   const written=1+Math.ceil(Math.max(0,lines.length-first)/capacity),align=style.align||'left';
   for(let index=0;index<written;index++){
    const page=blank(),from=index?first+(index-1)*capacity:0;pages.push(page);
    page.shown=lines.slice(from,from+(index?capacity:first));
    let y=start+65;
    if(!index&&image){
     const fill=style.photo==='fill',fit=Math[fill?'max':'min'](width/image.naturalWidth,photoHeight/image.naturalHeight)*(fill?(style.zoom||100)/100:1);
     const w=image.naturalWidth*fit,h=image.naturalHeight*fit;
     show(page,image,80+(width-w)*(style.x??50)/100,start+(photoHeight-h)*(style.y??50)/100,w,h,[80,start,80+width,start+photoHeight]);
     y+=photoHeight;
    }
    if(align==='center')y+=(end-y-(page.shown.length-1)*leading)/2;
    write(page,page.shown,y,leading,align==='center'?540:align==='right'?1000:80,'46px '+font,align);placeBands(page,bands,from,y,leading);
   }
  }
  // The date and the name keep their corners.
  for(const page of pages)page.words.push([66,55+top,520,110+top],[66,height-(story?270:90),620,height-(story?215:40)]);
  return pages;
 }
 const footer=journalFooterStickerLayout(stickers,image?320:420);
 const other=stickers.filter(mark=>!Number.isFinite(mark.afterText)&&!mark.gap);
 function withStickers(limit){
  const made=layout(limit-(footer?footer.height+32:0));
  if(footer){
   const last=made.at(-1),bodyEnd=Math.max(start,...last.words.slice(0,-2).map(b=>b[3]),...last.photos.map(b=>b[3]));
   // A footer must be above the signature/safe area, including on a story.
   const safe=[area[0],area[1],area[2],end];
   if(!placeJournalFooterStickers(footer,last,safe,bodyEnd)){
    const extra=blank();extra.words.push(...last.words.slice(-2));made.push(extra);
    if(!placeJournalFooterStickers(footer,extra,safe,start))throw new RangeError();
   }
  }
  return made;
 }
 let pages=withStickers(end);
 if(other.length){
  let left=placeJournalStickers(other,pages,area);
  // Full pages leave no room: keep some at the foot, and give what still does not fit a page of its own.
  if(left.length){pages=withStickers(end-260);left=placeJournalStickers(other,pages,area)}
  if(left.length&&pages.length+photos.length<10){
   const page=blank();pages.push(page);page.words.push(...pages[0].words.slice(-2));
   const unplaced=placeJournalStickers(left,[page],area);
   if(unplaced.length)throw new RangeError();
  }else if(left.length)throw new RangeError();
 }
 for(const page of pages)page.stickers.sort((a,b)=>a.layer-b.layer);
 // Every further photo of the entry has a picture of its own, whole.
 for(const more of photos){
  const page=blank(true),fit=Math.min(width/more.naturalWidth,(end-start)/more.naturalHeight),w=more.naturalWidth*fit,h=more.naturalHeight*fit;
  show(page,more,540-w/2,start+(end-start-h)/2,w,h);pages.push(page);
 }
 return pages;
}
function drawJournalCard(canvas,entry,index,scale=1){
 const {day,style,family}=entry,{layout,ratio}=style,font=family||style.font;
 const themes={
  wildflower:['#fdfbf5','#3f4a3a'],eucalyptus:['#fdfbf5','#37493f'],sunset:['#fdfaf4','#5a3f42'],night:['#fbfaf6','#2f3a5c'],airmail:['#fbf7ee','#453b2c'],ringnote:['#fefdf9','#3f3c36'],news:['#fdfbf5','#3d362e'],craft:['#fdfbf5','#46382a'],
  pool:['#fafdfd','#24505c'],sea:['#fdfbf5','#2c4f56'],track:['#fdfaf6','#5a3a30'],cherry:['#fefafa','#5c3a42'],snow:['#fbfcfd','#33465a'],aurora:['#fbfafc','#30365a'],
  plain:['#ffffff','#222b35'],lined:['#fffefa','#2f3340'],grid:['#ffffff','#2f3340'],dotted:['#ffffff','#2f3340']
 };
 const [paper,ink]=themes[layout]||themes.plain,story=ratio==='portrait';
 const height=story?1920:ratio==='post'?1350:1080;
 canvas.width=Math.round(1080*scale);canvas.height=Math.round(height*scale);
 const ctx=canvas.getContext('2d'),width=920;
 ctx.scale(scale,scale);
 ctx.fillStyle=paper;ctx.fillRect(0,0,1080,height);
 // Instagram lays its own controls over the top and foot of a story.
 const art=drawJournalFrame(ctx,layout,height),top=story?Math.max(art,180):art,foot=story?215:journalPaperFeet[layout]?150:0;
 // The places are found once and used for every picture of the entry.
 const pages=entry.pages||=journalCardPages(ctx,entry,height,top,130+top,height-105-foot),page=pages[index];
 for(const {image,x,y,w,h,clip} of page.images){
  ctx.save();
  if(clip){ctx.beginPath();ctx.rect(clip[0],clip[1],clip[2]-clip[0],clip[3]-clip[1]);ctx.clip()}
  ctx.drawImage(image,x,y,w,h);ctx.restore();
 }
 for(const {line,x,y,step,face,align,ruled} of page.lines){
  if(ruled&&layout==='lined'){ctx.fillStyle='#dcdfeb';ctx.fillRect(80,y+step*.28,width,2)}
  ctx.fillStyle=ink;ctx.font=face;ctx.textAlign=align;ctx.fillText(line,x,y,width);
 }
 for(const sticker of page.stickers)drawJournalSticker(ctx,sticker);
 ctx.fillStyle=ink;ctx.textAlign='left';ctx.font='32px '+font;
 ctx.fillText(day+(pages.length>1?'  ·  '+(index+1)+' / '+pages.length:''),80,95+top);
 canvas.setAttribute('aria-label',[day,page.shown.join('\n'),page.stickers.length?'스티커: '+page.stickers.map(x=>x.label+(x.note?' '+x.note.text:'')).join(', '):''].filter(Boolean).join(' · '));
 return pages.length;
}

// The pictures of one entry as JPEG text. Too much for one share is drawn again a little lighter
// before it is refused, and the page keeps moving between pictures.
const journalShareLimit=5500000;
async function journalPictures({name,ratio='post',...entry}){
 const canvas=document.createElement('canvas');
 const style={layout:'plain',font:'serif',...entry.style,ratio},drawn={...entry,style};
 try{
  for(const quality of [.92,.8,.65]){
   const images=[];
   let pages=1,total=0;
   for(let index=0;index<pages&&total<=journalShareLimit;index++){
    pages=drawJournalCard(canvas,drawn,index);
    if(pages>10)throw new RangeError();
    const ctx=canvas.getContext('2d');
    ctx.textAlign='left';ctx.font='28px '+(entry.family||'sans-serif');
    // The flowers at the foot keep their corner.
    ctx.fillText('Favbread · '+(name||'회원'),80,canvas.height-(ratio==='portrait'?235:55),journalPaperFeet[style.layout]&&ratio==='post'?440:660);
    const data=canvas.toDataURL('image/jpeg',quality).split(',')[1];
    if(!data?.startsWith('/9j/'))throw Error();
    total+=data.length;images.push({data,label:canvas.getAttribute('aria-label')});
    await new Promise(done=>setTimeout(done));
   }
   if(total<=journalShareLimit)return images;
  }
  throw new RangeError();
 }finally{canvas.width=canvas.height=0}
}

// Everything the pictures need, read from the page on screen: nothing is fetched beyond what its reader already sees.
async function journalShareEntry(entry,page){
 const photos=[...page?.querySelectorAll('img')||[]];
 if(entry.hasImage&&!photos.length)throw Error();
 await Promise.all(photos.filter(photo=>!photo.complete).map(photo=>{photo.loading='eager';return photo.decode()}));
 if(photos.some(photo=>!photo.naturalWidth))throw Error();
 const text=String(entry.text||'').replace(/\n{3,}/g,'\n\n'),lines=page?.querySelector('.journal-pages-track>*')||page;
 const family=lines?getComputedStyle(lines).fontFamily:'';
 // The typeface is loaded first, so a phone never draws its own in place of it.
 const [stickers]=await Promise.all([journalStickerMarks(page),loadJournalPaper(entry.style?.layout),
  family&&document.fonts?.load?.('46px '+family,(entry.title||'')+text+entry.name).catch(()=>{})]);
 let imageFirst=true;
 if(photos[0]){
  const walker=document.createTreeWalker(page,NodeFilter.SHOW_TEXT,{acceptNode:n=>n.data.trim()?NodeFilter.FILTER_ACCEPT:NodeFilter.FILTER_SKIP}),first=walker.nextNode();
  imageFirst=!first||!!(photos[0].compareDocumentPosition(first)&Node.DOCUMENT_POSITION_FOLLOWING);
 }
 return {...entry,text,family,imageFirst,stickers,image:photos[0],photos:photos.slice(1)};
}

// The pictures are shown before anything leaves the studio. They are ready before the tap on share,
// because phones open the share window only right after one.
async function openJournalShare(b,entry,page,active){
 if(!active())return;
 if(window.studioSampleSession){studioToast('샘플 공유를 완료했어요. 외부로 전송되지 않아요.');return}
 const el=(tag,text='',cls='')=>{const x=document.createElement(tag);x.className=cls;x.textContent=text;return x};
 const dialog=el('dialog','','journal-share'),head=el('div','','journal-share-heading'),strip=el('div','','journal-share-pages'),place=el('p','','journal-share-place'),status=el('p','','message journal-share-status'),actions=el('div','','journal-share-actions');
 const close=b('',()=>dialog.close(),'journal-share-close');
 close.append(journalLineIcon('M6 6L18 18M18 6L6 18'));close.setAttribute('aria-label','공유 닫기');close.title='닫기';
 head.append(el('h2','Instagram에 공유'),close);
 status.setAttribute('role','status');strip.tabIndex=0;strip.setAttribute('role','group');strip.setAttribute('aria-label','공유할 그림');
 const opener=document.activeElement;
 const bridge=window.StudioNativeBridge,native=!!bridge?.canSharePost?.();
 let ready=null,images=[],files=[],busy=false,ratio='post',turn=0;
 const here=()=>dialog.open&&active();
 // Only how it was shared is counted, under the visitor's own statistics choice. Never what was written.
 const count=method=>window.blissfulAnalytics?.send('share',{method,content_type:ratio==='post'?'journal_post':'journal_story'});
 // An installed app from before stories takes only the size of a post.
 const sizes=el('div','','journal-share-sizes');sizes.setAttribute('role','group');sizes.setAttribute('aria-label','그림 크기');
 for(const [value,label] of [['post','게시물'],['portrait','스토리']]){
  const size=b(label,()=>{if(!busy&&here()&&ratio!==value){ratio=value;void paint(size)}},'secondary');
  size.value=value;size.setAttribute('aria-pressed',String(value===ratio));sizes.append(size);
 }
 const share=b('Instagram에 공유',async()=>{
  if(busy||!here())return;
  busy=true;status.textContent='';
  try{
   if(native){
    // The app takes pictures only while no window is open over the page.
    dialog.close();
    const result=await bridge.sharePost(images.map(x=>x.data));
    if(result==='opened')count('instagram');
    if(result==='unavailable')studioToast('Instagram 앱을 설치하거나 최신 버전으로 업데이트해 주세요.');
    else if(!['opened','cancelled'].includes(result))studioToast('그림을 공유하지 못했어요. 잠시 후 다시 시도해 주세요.');
    return;
   }
   await navigator.share({files});count('instagram');
   dialog.close();
  }catch(error){
   if(error.name!=='AbortError'&&here())status.textContent='공유 창을 열지 못했어요. 다시 누르거나 사진 저장을 눌러 주세요.';
  }finally{busy=false}
 },'primary');
 share.prepend(journalLineIcon(journalInstagramMark));
 const save=b('사진 저장',async()=>{
  if(busy||!here())return;
  busy=true;
  try{
   for(const file of files){
    const link=el('a'),url=URL.createObjectURL(file);link.href=url;link.download=file.name;link.click();
    setTimeout(()=>URL.revokeObjectURL(url),60000);
    await new Promise(done=>setTimeout(done,150));
   }
   status.textContent='그림 '+files.length+'장을 저장했어요.';count('save');
  }finally{busy=false}
 },'secondary');
 const app=typeof isStudioNativeApp==='function'&&isStudioNativeApp();
 sizes.hidden=native&&!bridge.canShareStory?.();
 actions.append(share,save);dialog.append(head,sizes,strip,place);
 if(entry.unpublished)dialog.append(el('p',entry.unpublished+' 일기예요. 공유해도 스튜디오의 공개 범위는 바뀌지 않아요.','journal-share-note'));
 dialog.append(status,actions);dialog.setAttribute('aria-label','Instagram에 공유');
 dialog.addEventListener('close',()=>{if(opener?.isConnected)opener.focus({preventScroll:true})},{once:true});
 (page?.closest('.journal-card:not([hidden])')||opener?.closest('main')||document.body).append(dialog);
 strip.addEventListener('scroll',()=>{if(images.length)place.textContent=(1+Math.round(strip.scrollLeft/(strip.scrollWidth/images.length)))+' / '+images.length},{passive:true});
 // Draws the chosen size. Choosing again while it draws starts over.
 async function paint(chosen){
  const mine=++turn,current=()=>mine===turn&&here();
  images=[];files=[];share.hidden=save.hidden=place.hidden=true;
  for(const size of sizes.children)size.setAttribute('aria-pressed',String(size.value===ratio));
  status.textContent='그림을 만드는 중…';
  try{
   ready||=await journalShareEntry(entry,page);
   if(!current())return;
   const made=await journalPictures({...ready,ratio});
   if(!current())return;
   images=made;
   files=images.map(({data},i)=>new File([Uint8Array.from(atob(data),c=>c.charCodeAt(0))],
    'Favbread-'+(ratio==='post'?'':'story-')+String(i+1).padStart(2,'0')+'.jpg',{type:'image/jpeg'}));
   strip.replaceChildren(...images.map(({data,label})=>{
    const picture=el('img');picture.src='data:image/jpeg;base64,'+data;picture.alt=label;picture.width=1080;picture.height=ratio==='post'?1350:1920;return picture;
   }));
   strip.scrollLeft=0;place.textContent='1 / '+images.length;place.hidden=images.length<2;
   share.hidden=!native&&!(navigator.share&&navigator.canShare?.({files}));
   // The app has no downloads of its own.
   save.hidden=app;
   status.textContent=!share.hidden?'':app?'앱을 최신 버전으로 업데이트하면 공유할 수 있어요.':'이 기기에서는 바로 공유할 수 없어요. 사진을 저장한 뒤 Instagram에서 올려 주세요.';
   if(!chosen)(share.hidden?save:share).focus({preventScroll:true});
  }catch(error){
   if(!current())return;
   strip.replaceChildren();
   status.textContent=error instanceof RangeError?'그림이 10장을 넘거나 용량이 너무 커서 공유할 수 없어요.':'그림을 만들지 못했어요. 닫고 다시 시도해 주세요.';
  }
 }
 showTemporaryDialog(dialog);
 await paint();
 if(dialog.open&&!active())dialog.close();
}
// Offered once, right where an entry was just finished. A card out of sight gives the pictures its look.
function journalFinishedShare(node,b,item,name,active){
 const offer=node('span','','journal-finished-share'),card=node('span','','journal-card'),page=journalOriginal(node,item);
 card.hidden=true;card.append(page);
 const share=journalShareButton(b,item,page,name,()=>active()&&offer.isConnected);
 share.className='secondary';share.append('공유');share.removeAttribute('title');
 offer.append(share,card);
 return offer;
}
function shareFavbreadPost(b,item,card,active){
 if(item.visibility!=='public')return;
 return openJournalShare(b,{text:item.corrected,title:item.topic_title||'Daily Beatitude',day:item.day,style:item.card_design,
  hasImage:!!item.image_url,name:item.display_name},card.querySelector('.journal-shared-text'),active);
}
