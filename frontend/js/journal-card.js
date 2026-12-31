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

// Long writing in a journal card. The list unfolds it in place; a gallery card turns it page by
// page, like the photos of one post, while its paper stands still. Columns split the saved text,
// so nothing is copied, and scrolling gives swipe and keys. Up to twelve lines show whole.
function journalReading(node,b,root,{gallery=false,onFold=()=>{}}={}){
 const tag=root.localName,view=node(tag,'','journal-pages'),track=node(tag,'','journal-pages-track'),bar=node('div','','journal-pager'),place=node('span','','journal-pager-place');
 track.append(...root.childNodes);view.append(track);root.append(view);
 const back=b('',()=>go(page-1),'journal-pager-turn'),next=b('',()=>go(page+1),'journal-pager-turn journal-pager-next');
 for(const [turn,label] of [[back,'이전 장'],[next,'다음 장']]){turn.setAttribute('aria-label',label);turn.title=label}
 place.setAttribute('role','status');bar.append(back,place,next);
 const fold=b('',()=>setOpen(!open),'journal-unfold');
 bar.hidden=fold.hidden=true;root.after(bar,fold);
 const placed=[...track.querySelectorAll('[data-journal-placement]')].map(el=>({el,left:el.style.left,top:el.style.top}));
 let page=0,count=1,step=1,measured='',open=false,whole=false;
 function paint(){
  back.disabled=page<=0;next.disabled=page>=count-1;
  place.setAttribute('aria-label',count+'장 중 '+(page+1)+'장');
  // Many pages read better as numbers than as a long row of dots.
  if(count>8)place.textContent=(page+1)+' / '+count;
  else place.replaceChildren(...Array.from({length:count},(_,i)=>node('i','',i===page?'journal-pager-dot on':'journal-pager-dot')));
 }
 function go(to){
  page=Math.max(0,Math.min(count-1,to));paint();
  view.scrollTo({left:page*step,behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'instant':'smooth'});
 }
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
  for(const mark of view.querySelectorAll('.journal-page-mark'))mark.remove();
  root.classList.remove('journal-paged','journal-folded','journal-short');view.style.removeProperty('height');view.style.removeProperty('mask-image');view.style.removeProperty('-webkit-mask-image');
  for(const {el,left,top} of placed)Object.assign(el.style,{left,top});
  const leaf=parseFloat(css.lineHeight)*12,paper=track.getBoundingClientRect(),images=[...track.querySelectorAll('img')];
  // Pictures do not count: a short entry with photos still shows whole.
  const pictures=images.reduce((sum,img)=>sum+(getComputedStyle(img).position==='absolute'?0:img.offsetHeight),0);
  const long=track.scrollHeight-pictures>leaf+2;
  bar.hidden=!long||!gallery||whole;fold.hidden=!long||gallery||whole;
  for(const name of ['tabindex','role','aria-label'])view.removeAttribute(name);
  view.scrollLeft=0;root.classList.toggle('journal-short',!long);
  if(!long||whole)return;
  if(!gallery){
   studioFoldControl(fold,open);root.classList.toggle('journal-folded',!open);
   if(open)return;
   // A photo at the fold is shown whole rather than cut.
   let end=leaf;
   for(const img of images){const box=img.getBoundingClientRect();if(box.top-paper.top<end&&box.bottom-paper.top>end)end=box.bottom-paper.top+4}
   view.style.height=end+'px';
   if(end>leaf){view.style.setProperty('mask-image','none');view.style.setProperty('-webkit-mask-image','none')}
   return;
  }
  const spots=placed.map(({el})=>{
   const box=el.getBoundingClientRect();
   return {x:(box.left+box.right)/2-paper.left,y:(box.top+box.bottom)/2-paper.top,half:box.height/2};
  });
  root.classList.add('journal-paged');
  view.tabIndex=0;view.setAttribute('role','group');view.setAttribute('aria-label','일기 넘겨 보기');
  step=view.clientWidth+parseFloat(getComputedStyle(track).columnGap);
  count=Math.max(1,Math.round((track.scrollWidth+step-view.clientWidth)/step));
  for(let i=0;i<count;i++){const mark=node('span','','journal-page-mark');mark.style.left=i*step+'px';view.append(mark)}
  // Placed stickers and photos follow their place in the writing, whole and inside one page.
  for(const [i,{el}] of placed.entries()){
   const {x,y,half}=spots[i],at=Math.min(count-1,Math.floor(y/leaf));
   el.style.left=at*step+x+'px';el.style.top=Math.max(half,Math.min(track.clientHeight-half,y-at*leaf))+'px';
  }
  page=Math.min(page,count-1);view.scrollLeft=page*step;paint();
 }
 view.addEventListener('scroll',()=>{
  if(!root.classList.contains('journal-paged'))return;
  const now=Math.max(0,Math.min(count-1,Math.round(view.scrollLeft/step)));
  if(now!==page){page=now;paint()}
 },{passive:true});
 view.addEventListener('click',event=>{
  if(root.classList.contains('journal-folded')&&!getSelection()?.toString()&&!event.target.closest('a,button,input,select'))setOpen(true);
 });
 track.addEventListener('load',()=>measure(true),true);
 new ResizeObserver(()=>measure()).observe(view);
 return {fold,
  setGallery(on){if(gallery!==on){gallery=on;open=false;page=0;measure(true)}},
  // An open practice reads the entry from its full text.
  setPractising(on){if(gallery){if(whole!==on){whole=on;measure(true)}}else if(on)setOpen(true);else if(whole){whole=false;measure(true)}}
 };
}

// The whole entry on the whole screen, from the icon in the card's title row.
function journalFullView(node,b,{title,meta,render}){
 const open=b('',()=>{
  const dialog=node('dialog','','journal-full'),head=node('div','','journal-full-heading'),words=node('div'),host=node('div','','journal-full-body');
  const close=b('',()=>dialog.close(),'journal-full-close');
  close.append(journalLineIcon('M6 6L18 18M18 6L6 18'));close.setAttribute('aria-label','전체보기 닫기');close.title='닫기';
  words.append(node('h2',title),node('span',meta));head.append(words,close);
  render(host);dialog.append(head,host);dialog.setAttribute('aria-label',title);
  dialog.addEventListener('close',()=>open.focus({preventScroll:true}),{once:true});
  open.closest('.journal-card').append(dialog);showTemporaryDialog(dialog);
 },'journal-full-open');
 open.append(journalLineIcon('M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5'));
 open.setAttribute('aria-label','전체보기');open.title='전체보기';
 return open;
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

// Stickers live in the writing toolbar, next to the text they decorate.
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

const journalPapers={plain:'기본',lined:'줄 노트',grid:'모눈 노트',dotted:'도트 노트',ringnote:'링 노트',airmail:'편지지',wildflower:'들꽃',eucalyptus:'잎사귀',sunset:'노을',night:'밤하늘',news:'신문지',craft:'크래프트'};
// A paper with matching stickers: [sticker, horizontal place, size, angle]. A tape's size is a share of the page.
const journalSets=[
 ['들꽃 산책','wildflower',[['tape-sage',250,42,0],['wc-fern',590,80,0],['wc-poppy',760,84,0],['wc-lavender',925,80,4]]],
 ['숲속 티켓','eucalyptus',[['ticket',90,84,352],['wc-eucalyptus',590,84,0],['tag',760,80,8],['wax',925,64,0]]],
 ['노을 편지','sunset',[['tape-floral',250,42,0],['postage',590,84,356],['wc-lavender',760,84,0],['wax',925,64,8]]],
 ['별밤','night',[['tape-grid',250,42,0],['word-goodday',590,84,0],['wc-moon',760,80,0],['star',925,56,10]]],
 ['콜라주','news',[['tape-kraft',250,42,0],['receipt',590,84,354],['newsprint',760,84,4],['wax',925,64,0]]],
 ['공부 노트','ringnote',[['clip',90,72,14],['pencil',590,70,8],['book',760,78,0],['check',925,60,6]]],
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
const journalPaperArt={wildflower:'wildflower-top',eucalyptus:'eucalyptus-top',sunset:'sunset-top',night:'night-top',news:'page-news',craft:'page-craft',airmail:'postage'};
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
 }else if(ready&&(layout==='sunset'||layout==='night')){ctx.drawImage(image,0,0,w,236);return 170}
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

// Short writing sits large in the middle of its picture, as on the card. Longer writing starts at the
// top left and goes on over as many pictures as it needs. `family` is the card's own typeface.
function drawJournalCard(canvas,{text,title,day,image,style,photos=[],family,imageFirst=true},index,scale=1){
 const {layout,ratio}=style,font=family||style.font;
 const themes={
  wildflower:['#fdfbf5','#3f4a3a'],eucalyptus:['#fdfbf5','#37493f'],sunset:['#fdfaf4','#5a3f42'],night:['#fbfaf6','#2f3a5c'],airmail:['#fbf7ee','#453b2c'],ringnote:['#fefdf9','#3f3c36'],news:['#fdfbf5','#3d362e'],craft:['#fdfbf5','#46382a'],
  plain:['#ffffff','#222b35'],lined:['#fffefa','#2f3340'],grid:['#ffffff','#2f3340'],dotted:['#ffffff','#2f3340']
 };
 const [paper,ink]=themes[layout]||themes.plain;
 const height=ratio==='portrait'?1920:ratio==='post'?1350:1080;
 canvas.width=Math.round(1080*scale);canvas.height=Math.round(height*scale);
 const ctx=canvas.getContext('2d'),width=920;
 ctx.scale(scale,scale);
 ctx.fillStyle=paper;ctx.fillRect(0,0,1080,height);
 const top=drawJournalFrame(ctx,layout,height),foot=journalPaperFeet[layout]?150:0;
 const start=130+top,end=height-105-foot;
 function write(lines,y,step,x=80){
  for(const line of lines){
   if(layout==='lined'){ctx.fillStyle='#dcdfeb';ctx.fillRect(80,y+step*.28,width,2);ctx.fillStyle=ink}
   ctx.fillText(line,x,y,width);y+=step;
  }
 }
 ctx.fillStyle=ink;
 // An alignment or crop saved with an earlier entry keeps its layout.
 const brief=text.length<=130,size=brief?64:54,step=brief?94:80,aligned=style.align&&style.align!=='center'||style.photo==='fill';
 let words,heading=[],photoHeight=0,pages,shown;
 let centered=!aligned&&text.length<=420;
 if(centered){
  ctx.font=size+'px '+font;words=journalLines(ctx,text.trim(),width);
  ctx.font='42px '+font;heading=title?journalLines(ctx,title,width):[];
  const room=end-start-words.length*step-(heading.length?heading.length*58+36:0);
  if(image)photoHeight=Math.min(room-44,width*image.naturalHeight/image.naturalWidth);
  centered=image?photoHeight>=300:room>=0;
 }
 if(centered){
  pages=1+photos.length;shown=words;
  if(!index){
   const block=(heading.length?heading.length*58+36:0)+words.length*step+(image?photoHeight+44:0);
   let y=start+(end-start-block)/2;
   ctx.textAlign='center';
   if(heading.length){ctx.font='42px '+font;for(const line of heading){ctx.fillText(line,540,y+44,width);y+=58}y+=36}
   const picture=()=>{const w=photoHeight*image.naturalWidth/image.naturalHeight;ctx.drawImage(image,540-w/2,y,w,photoHeight);y+=photoHeight+44};
   if(image&&imageFirst)picture();
   ctx.font=size+'px '+font;write(words,y+size,step,540);y+=words.length*step;
   if(image&&!imageFirst){y+=44;picture()}
  }
 }else{
  const leading=66;
  ctx.font='46px '+font;
  const lines=journalLines(ctx,title?title+'\n\n'+text:text,width);
  photoHeight=image?Math.round(height*.4):0;
  const capacity=Math.floor((end-start-5)/leading),first=Math.floor((end-start-5-photoHeight)/leading);
  const written=1+Math.ceil(Math.max(0,lines.length-first)/capacity),from=index?first+(index-1)*capacity:0;
  pages=written+photos.length;
  shown=lines.slice(from,from+(index?capacity:first));
  let y=start+65;
  if(!index&&image){
   const fill=style.photo==='fill',fit=Math[fill?'max':'min'](width/image.naturalWidth,photoHeight/image.naturalHeight)*(fill?(style.zoom||100)/100:1);
   const w=image.naturalWidth*fit,h=image.naturalHeight*fit;
   ctx.save();ctx.beginPath();ctx.rect(80,start,width,photoHeight);ctx.clip();
   ctx.drawImage(image,80+(width-w)*(style.x??50)/100,start+(photoHeight-h)*(style.y??50)/100,w,h);ctx.restore();
   y+=photoHeight;
  }
  const align=style.align||'left';
  ctx.textAlign=align;
  if(align==='center')y+=(end-y-(shown.length-1)*leading)/2;
  write(shown,y,leading,align==='center'?540:align==='right'?1000:80);
 }
 // Every further photo of the entry has a picture of its own, whole.
 const more=photos[index-(pages-photos.length)];
 if(more){
  const fit=Math.min(width/more.naturalWidth,(end-start)/more.naturalHeight),w=more.naturalWidth*fit,h=more.naturalHeight*fit;
  ctx.drawImage(more,540-w/2,start+(end-start-h)/2,w,h);shown=['사진'];
 }
 ctx.textAlign='left';ctx.font='32px '+font;
 ctx.fillText(day+(pages>1?'  ·  '+(index+1)+' / '+pages:''),80,95+top);
 canvas.setAttribute('aria-label',day+' · '+shown.join('\n'));
 return pages;
}

// The pictures of one entry as JPEG text. Too much for one share is drawn again a little lighter
// before it is refused, and the page keeps moving between pictures.
const journalShareLimit=5500000;
async function journalPictures({name,...entry}){
 const canvas=document.createElement('canvas');
 const style={layout:'plain',font:'serif',...entry.style,ratio:'post'};
 try{
  for(const quality of [.92,.8,.65]){
   const images=[];
   let pages=1,total=0;
   for(let index=0;index<pages&&total<=journalShareLimit;index++){
    pages=drawJournalCard(canvas,{...entry,style},index);
    if(pages>10)throw new RangeError();
    const ctx=canvas.getContext('2d');
    ctx.textAlign='left';ctx.font='28px '+(entry.family||'sans-serif');
    // The flowers at the foot keep their corner.
    ctx.fillText('Favbread · '+(name||'회원'),80,canvas.height-55,journalPaperFeet[style.layout]?440:660);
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
 await Promise.all([loadJournalPaper(entry.style?.layout),
  family&&document.fonts?.load?.('46px '+family,(entry.title||'')+text+entry.name).catch(()=>{})]);
 let imageFirst=true;
 if(photos[0]){
  const walker=document.createTreeWalker(page,NodeFilter.SHOW_TEXT,{acceptNode:n=>n.data.trim()?NodeFilter.FILTER_ACCEPT:NodeFilter.FILTER_SKIP}),first=walker.nextNode();
  imageFirst=!first||!!(photos[0].compareDocumentPosition(first)&Node.DOCUMENT_POSITION_FOLLOWING);
 }
 return journalPictures({...entry,text,family,imageFirst,image:photos[0],photos:photos.slice(1)});
}

// The pictures are shown before anything leaves the studio. They are ready before the tap on share,
// because phones open the share window only right after one.
async function openJournalShare(b,entry,page,active){
 if(!active())return;
 if(window.studioSampleSession){studioToast('샘플 공유를 완료했어요. 외부로 전송되지 않아요.');return}
 const el=(tag,text='',cls='')=>{const x=document.createElement(tag);x.className=cls;x.textContent=text;return x};
 const dialog=el('dialog','','journal-share'),head=el('div','','journal-share-heading'),strip=el('div','','journal-share-pages'),place=el('p','','journal-share-place'),status=el('p','','message journal-share-status'),actions=el('div','','journal-share-actions');
 const close=b('',()=>dialog.close(),'journal-full-close');
 close.append(journalLineIcon('M6 6L18 18M18 6L6 18'));close.setAttribute('aria-label','공유 닫기');close.title='닫기';
 head.append(el('h2','Instagram에 공유'),close);
 status.setAttribute('role','status');strip.tabIndex=0;strip.setAttribute('role','group');strip.setAttribute('aria-label','공유할 그림');
 const opener=document.activeElement;
 const bridge=window.StudioNativeBridge,native=!!bridge?.canSharePost?.();
 let images=[],files=[],busy=false;
 const here=()=>dialog.open&&active();
 const share=b('Instagram에 공유',async()=>{
  if(busy||!here())return;
  busy=true;status.textContent='';
  try{
   if(native){
    // The app takes pictures only while no window is open over the page.
    dialog.close();
    const result=await bridge.sharePost(images.map(x=>x.data));
    if(result==='unavailable')studioToast('Instagram 앱을 설치하거나 최신 버전으로 업데이트해 주세요.');
    else if(!['opened','cancelled'].includes(result))studioToast('그림을 공유하지 못했어요. 잠시 후 다시 시도해 주세요.');
    return;
   }
   await navigator.share({files});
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
   status.textContent='그림 '+files.length+'장을 저장했어요.';
  }finally{busy=false}
 },'secondary');
 share.hidden=save.hidden=place.hidden=true;actions.append(share,save);
 dialog.append(head,strip,place);
 if(entry.unpublished)dialog.append(el('p',entry.unpublished+' 일기예요. 공유해도 스튜디오의 공개 범위는 바뀌지 않아요.','journal-share-note'));
 dialog.append(status,actions);dialog.setAttribute('aria-label','Instagram에 공유');
 dialog.addEventListener('close',()=>{if(opener?.isConnected)opener.focus({preventScroll:true})},{once:true});
 (page?.closest('.journal-card')||document.body).append(dialog);
 status.textContent='그림을 만드는 중…';showTemporaryDialog(dialog);
 try{
  images=await journalShareEntry(entry,page);
  if(!here()){dialog.close();return}
  files=images.map(({data},i)=>new File([Uint8Array.from(atob(data),c=>c.charCodeAt(0))],
   'Favbread-'+String(i+1).padStart(2,'0')+'.jpg',{type:'image/jpeg'}));
  for(const {data,label} of images){
   const picture=el('img');picture.src='data:image/jpeg;base64,'+data;picture.alt=label;picture.width=1080;picture.height=1350;strip.append(picture);
  }
  const paint=()=>{place.textContent=(1+Math.round(strip.scrollLeft/(strip.scrollWidth/images.length)))+' / '+images.length};
  place.hidden=images.length<2;paint();strip.addEventListener('scroll',paint,{passive:true});
  const app=typeof isStudioNativeApp==='function'&&isStudioNativeApp();
  share.hidden=!native&&!(navigator.share&&navigator.canShare?.({files}));
  // The app has no downloads of its own.
  save.hidden=app;
  status.textContent=!share.hidden?'':app?'앱을 최신 버전으로 업데이트하면 공유할 수 있어요.':'이 기기에서는 바로 공유할 수 없어요. 사진을 저장한 뒤 Instagram에서 올려 주세요.';
  (share.hidden?save:share).focus({preventScroll:true});
 }catch(error){
  if(here())status.textContent=error instanceof RangeError?'그림이 10장을 넘거나 용량이 너무 커서 공유할 수 없어요.':'그림을 만들지 못했어요. 닫고 다시 시도해 주세요.';
 }
}
function shareFavbreadPost(b,item,card,active){
 if(item.visibility!=='public')return;
 return openJournalShare(b,{text:item.corrected,title:item.topic_title||'Daily Beatitude',day:item.day,style:item.card_design,
  hasImage:!!item.image_url,name:item.display_name},card.querySelector('.journal-shared-text'),active);
}
