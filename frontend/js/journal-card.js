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
 panel.append(borders);
 return {...picker,borders};
}

// One search box for both directions: the language typed decides which way it looks up.
function journalDictionary(node,b,seed=''){
 const dialog=node('dialog','','journal-dictionary studio-compact-dialog'),form=node('form'),field=node('input'),status=node('p','영어를 넣으면 영한, 한국어를 넣으면 한영으로 찾아요.','tiny');
 const search=b('영한 · 한영 찾기',()=>{},'primary'),close=b('닫기',()=>dialog.close());
 dialog.setAttribute('aria-label','영한 · 한영 사전');
 field.type='search';field.maxLength=120;field.required=true;field.placeholder='영어 또는 한국어';field.autocomplete='off';field.setAttribute('aria-label','사전 검색어');
 field.value=seed.replace(/\s+/g,' ').trim().slice(0,120);search.type='submit';
 function direction(){
  const word=field.value.trim();
  search.textContent=!word?'영한 · 한영 찾기':/[ㄱ-ㅎㅏ-ㅣ가-힣]/.test(word)?'한영사전에서 찾기':'영한사전에서 찾기';
  search.disabled=!word;
 }
 field.oninput=direction;direction();
 form.onsubmit=event=>{
  event.preventDefault();const word=field.value.trim();
  // Naver's English dictionary answers in both directions from the same address.
  if(word)window.open('https://en.dict.naver.com/#/search?query='+encodeURIComponent(word),'_blank','noopener,noreferrer');
 };
 dialog.onclose=()=>dialog.remove();
 dialog.onclick=event=>{if(event.target===dialog)dialog.close()};
 const actions=node('div','','journal-dictionary-actions');actions.append(close,search);
 form.append(node('h3','영한 · 한영 사전'),field,status,actions);dialog.append(form);
 document.body.append(dialog);dialog.showModal();field.focus();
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

function journalDecorations({node,b,picker,initial,readText,changed,active}){
 const mood=journalMoodPicker(node,b,initial?.mood,changed);
 const {menu:toggle,close,borders:list}=picker;
 const layouts={plain:'기본',lined:'줄 노트',grid:'모눈 노트',dotted:'도트 노트',kraft:'크라프트지',botanical:'Botanical',letter:'Vintage Letter',cafe:'Cozy Café',lavender:'Lavender',scrapbook:'Memories',daydream:'Daydream',auto:'자동',signature:'Signature',paper:'Paper',handwritten:'손글씨',editorial:'매거진',minimal:'미니멀'};
 let layout=Object.hasOwn(layouts,initial?.layout)?initial.layout:'plain';
 for(const [id,label] of Object.entries(layouts)){
  const option=b('',()=>{
   close(true);
   if(layout!==id){layout=id;changed()}
  },'journal-border-option');
  const sample=node('span','','journal-border-sample');
  sample.dataset.journalLayout=id;sample.setAttribute('aria-hidden','true');
  option.dataset.layout=id;option.append(sample,node('span',label));list.append(option);
 }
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

// Rendering below is limited to existing publications and the public feed.
function journalLines(ctx,text,width){
 const lines=[];
 const segmenter=typeof Intl.Segmenter==='function'?new Intl.Segmenter(undefined,{granularity:'grapheme'}):null;
 for(const paragraph of text.split('\n')){
  let line='';
  for(const word of paragraph.match(/\S+|\s+/gu)||[]){
   if(ctx.measureText(line+word).width<=width){line+=word;continue}
   if(line){lines.push(line);line=''}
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

function drawJournalCard(canvas,{text,title,day,image,style},index,scale=1){
 const {layout,font,ratio}=style;
 const themes={
  plain:['#ffffff','#222b35',''],lined:['#fffefa','#2f3340',''],grid:['#ffffff','#2f3340',''],dotted:['#ffffff','#2f3340',''],kraft:['#e6d3b5','#463626',''],signature:['#ebe5f8','#403458','✦'],
  paper:['#fff9eb','#453b2f',''], botanical:['#e2efe0','#214638','❧'],
  letter:['#fbe6e0','#693c45','✉'],
  handwritten:['#fff8eb','#574335','✎'],editorial:['#f9f7f2','#27272a',''],minimal:['#fff','#222',''],
  scrapbook:['#f6e6cf','#514338','✿'], cafe:['#f3e5d6','#553929','☕'],
  lavender:['#f4eef9','#554369','❀'], daydream:['#e7f3fb','#345a76','☁'],
  auto:/night|dream|밤|꿈/i.test(text)?['#253c4e','#fff8e4','☾']:
   /rain|sad|비가|슬프/i.test(text)?['#eae4f5','#413657','☂']:
   /sea|water|바다/i.test(text)?['#dfeff1','#255359','≈']:
   /garden|walk|산책/i.test(text)?['#e3efda','#244636','❧']:
   /happy|joy|행복/i.test(text)?['#fce4d8','#683925','☀']:['#faedd6','#503622','☀']
 };
 let [paper,ink,motif]=themes[layout];
 if(image&&layout==='auto'){
  const sample=document.createElement('canvas');sample.width=sample.height=1;
  const pixel=sample.getContext('2d');pixel.drawImage(image,0,0,1,1);
  const rgb=Array.from(pixel.getImageData(0,0,1,1).data.slice(0,3));
  paper='rgb('+rgb.map(v=>Math.round(210+v*.17)).join(',')+')';ink='#252531';
 }
 const height=ratio==='portrait'?1920:ratio==='post'?1350:1080;
 canvas.width=Math.round(1080*scale);canvas.height=Math.round(height*scale);
 const ctx=canvas.getContext('2d'),width=920,step=66;
 ctx.scale(scale,scale);
 ctx.fillStyle=paper;ctx.fillRect(0,0,1080,height);
 ctx.fillStyle=ink;ctx.font='32px sans-serif';ctx.fillText(day,80,95);
 ctx.font='64px serif';ctx.fillText(motif,930,105);
 if(layout==='editorial'){ctx.fillRect(80,115,width,5);ctx.font='bold 40px serif';ctx.fillText('JOURNAL',740,95)}
 if(layout==='scrapbook'){ctx.strokeStyle='#c59e75';ctx.setLineDash([10,10]);ctx.strokeRect(34,34,1012,height-68);ctx.fillStyle='#bc885a';ctx.fillRect(410,20,260,37);ctx.fillStyle=ink}
 ctx.font=layout==='handwritten'?'italic 46px "Segoe Print", "Bradley Hand", cursive':
  (layout==='letter'?'italic ':layout==='editorial'?'bold ':'')+'46px '+(layout==='minimal'?'sans-serif':font);
 const lines=journalLines(ctx,title?title+'\n\n'+text:text,width);
 const photoHeight=image?Math.round(height*.4):0;
 const capacity=Math.floor((height-240)/step), first=Math.floor((height-240-photoHeight)/step);
 const pages=1+Math.ceil(Math.max(0,lines.length-first)/capacity);
 const start=index?first+(index-1)*capacity:0;
 const visible=lines.slice(start,start+(index?capacity:first));
 let y=195;
 if(!index&&image){
  const scale=Math[style.photo==='fill'?'max':'min'](width/image.naturalWidth,photoHeight/image.naturalHeight);
  const zoom=style.photo==='fill'?(style.zoom||100)/100:1;
  const w=image.naturalWidth*scale*zoom,h=image.naturalHeight*scale*zoom;
  ctx.save();ctx.beginPath();ctx.rect(80,130,width,photoHeight);ctx.clip();
  ctx.drawImage(image,80+(width-w)*(style.x??50)/100,130+(photoHeight-h)*(style.y??50)/100,w,h);ctx.restore();
  y+=photoHeight;
 }
 const align=style.align||(layout==='signature'?'center':'left');
 ctx.textAlign=align;
 const centered=align==='center';
 if(centered){ctx.textAlign='center';y+=(height-y-85-(visible.length-1)*step)/2}
 for(const line of visible){
  if(layout==='paper'){ctx.globalAlpha=.2;ctx.fillRect(80,y+12,width,2);ctx.globalAlpha=1}
  ctx.fillText(line,centered?540:align==='right'?1000:80,y,width);y+=step;
 }
 ctx.textAlign='right';ctx.font='28px sans-serif';ctx.fillText((index+1)+' / '+pages,1000,height-55);
 canvas.setAttribute('aria-label',day+' · '+visible.join('\n'));
 return pages;
}

// Render from the published projection only. Keep the Web Share call in the
// user's click task when the photograph is already available.
function favbreadImages(item,image){
 const style={layout:'signature',font:'serif',...item.card_design,ratio:'post'};
 const projection={text:String(item.corrected||'').replace(/\n{3,}/g,'\n\n'),
  title:item.topic_title||'Daily Beatitude',day:item.day,style,image};
 const canvas=document.createElement('canvas'),images=[];
 let pages=1,total=0;
 try{
  for(let index=0;index<pages;index++){
   pages=drawJournalCard(canvas,projection,index);
   if(pages>10)throw new RangeError();
   const ctx=canvas.getContext('2d');
   ctx.textAlign='left';ctx.font='28px sans-serif';
   ctx.fillText('Favbread · '+(item.display_name||'회원'),80,canvas.height-55,660);
   const data=canvas.toDataURL('image/jpeg',.92).split(',')[1];
   if(!data?.startsWith('/9j/'))throw Error();
   total+=data.length;
   if(total>5500000)throw new RangeError();
   images.push(data);
  }
  return images;
 }finally{canvas.width=canvas.height=0}
}

async function shareFavbreadPost(item,card,active,feedback){
 if(item.visibility!=='public'||!active())return;
 const notify=text=>{if(active())feedback.textContent=text};
 if(window.studioSampleSession)return notify('샘플 공유를 완료했어요. 외부로 전송되지 않아요.');
 const bridge=window.StudioNativeBridge;
 const native=bridge?.canSharePost?.();
 const unavailable='이 기기에서는 이미지 공유를 지원하지 않아요. 휴대폰의 Safari나 Chrome에서 열어 주세요.';
 if(!native&&(!navigator.share||!navigator.canShare)){notify(unavailable);return}
 notify('');
 try{
  const photo=card.querySelector('.journal-shared-text img');
  if(item.image_url&&!photo)throw Error();
  if(photo&&!photo.complete){
   photo.loading='eager';await photo.decode();
   if(!active()||document.hidden)return;
  }
  if(photo&&!photo.naturalWidth)throw Error();
  const images=favbreadImages(item,photo);
  if(!active()||document.hidden)return;
  if(native){
   const result=await bridge.sharePost(images);
   if(result==='unavailable')notify('Instagram 앱을 설치하거나 최신 버전으로 업데이트해 주세요.');
   else if(!['opened','cancelled'].includes(result))throw Error();
   return;
  }
  const files=images.map((data,i)=>new File([Uint8Array.from(atob(data),c=>c.charCodeAt(0))],
   'Favbread-'+String(i+1).padStart(2,'0')+'.jpg',{type:'image/jpeg'}));
  if(!navigator.canShare({files})){notify(unavailable);return}
  await navigator.share({files});
 }catch(error){
  if(error.name==='AbortError')return;
  if(error.name==='NotAllowedError')notify('이미지 공유 권한을 확인한 뒤 다시 눌러 주세요.');
  else if(error instanceof RangeError)notify('이미지 10장 또는 전송 용량을 초과해 공유할 수 없어요.');
  else notify('게시글 이미지를 공유하지 못했어요. 잠시 후 다시 시도해 주세요.');
 }
}
