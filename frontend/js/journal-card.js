// Use the existing button factory and keep text labels for narrow screens and assistive tech.
function journalMediaLabel(button,kind,label){
 button.classList.add('journal-media-action');
 const paths={
  photo:'M3 5Q3 3 5 3H19Q21 3 21 5V19Q21 21 19 21H5Q3 21 3 19ZM3 17L9 11L14 16L17 13L21 17M16 7a1.5 1.5 0 1 0 .01 0',
  music:'M9 17V6L20 3V15M9 10L20 7M9 17a3 3 0 1 1-6 0a3 3 0 1 1 6 0M20 15a3 3 0 1 1-6 0a3 3 0 1 1 6 0',
  sticker:'M20 13V8a5 5 0 0 0-5-5H8a5 5 0 0 0-5 5v8a5 5 0 0 0 5 5h5l7-8h-4a3 3 0 0 0-3 3v5M8 9v.3M14 9v.3M8 12q2 2 4 1',
  design:'M10 3Q11 12 19 13Q11 14 10 22Q9 14 1 13Q9 12 10 3ZM19 2V8M16 5H22'
 };
 const ns='http://www.w3.org/2000/svg',icon=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');
 icon.setAttribute('viewBox','0 0 24 24');icon.setAttribute('aria-hidden','true');
 path.setAttribute('d',paths[kind]);icon.append(path);button.replaceChildren(icon,document.createTextNode(label));
}

// Both pickers use the studio disclosure so that opening them never moves the writing.
function journalDropdown(node,kind,label,panel){
 const menu=node('details','','journal-picker'),trigger=node('summary');
 trigger.setAttribute('role','button');
 journalMediaLabel(trigger,kind,label);
 menu.append(trigger,panel);
 const close=bindStudioDropdown(menu,panel);
 return {menu,trigger,close};
}

// A private projection of the editor. The same canvas is previewed and exported.
function journalCard({node, b, day, maxChars, initial, read, changed, active}) {
 const panel=node('details','','journal-card-panel journal-card-export'), controls=node('div','','journal-export-fields'), canvas=node('canvas');
 const message=node('p','','tiny'), actions=node('div','','board-actions'), count=node('span','','tiny');
 message.setAttribute('role','status');
 canvas.style.cssText='width:100%;max-width:440px;height:auto';
 canvas.setAttribute('role','img');
 const fields={};
 function select(label, choices, key){
  const field=node('label',label), input=node('select');
  input.setAttribute('aria-label',label);
  for(const [value,name] of Object.entries(choices))input.add(new Option(name,value));
  if(key){
   fields[key]=input;
   if(initial?.[key])input.value=initial[key];
  }
  input.onchange=()=>{if(key)changed();else refresh()};
  field.append(input);controls.append(field);
  return input;
 }
 const version=select('내보낼 글',{original:'Before Edit',corrected:'After Edit'});
 const preferences=journalPreferences();
 const mood=node('select');mood.setAttribute('aria-label','오늘의 기분');
 mood.add(new Option('기분 선택',''));
 for(const [id,label] of Object.entries(journalMoods))mood.add(new Option(label,id));
 mood.value=initial?.mood||'';mood.onchange=changed;
 const layouts={plain:'기본',botanical:'Botanical',letter:'Vintage Letter',cafe:'Cozy Café',lavender:'Lavender',scrapbook:'Memories',daydream:'Daydream',auto:'자동',signature:'Signature',paper:'Paper',handwritten:'손글씨',editorial:'매거진',minimal:'미니멀'};
 const borders=node('div','','journal-borders'),list=node('div','','journal-border-list');
 borders.setAttribute('role','group');borders.setAttribute('aria-label','테두리');
 borders.append(node('strong','테두리'),list);
 const {menu:toggle,close}=journalDropdown(node,'design','다꾸',borders);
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
 select('이미지 글꼴',{serif:'명조','sans-serif':'고딕',monospace:'타자기'},'font');
 select('이미지 비율',{square:'정사각형',post:'피드 4:5',portrait:'스토리 9:16'},'ratio');
 select('정렬',{auto:'디자인 기본',left:'왼쪽',center:'가운데',right:'오른쪽'},'align');
 const photo=select('사진 배치',{fit:'전체 보기',fill:'채우기'},'photo');
 const crop=node('div','','fields journal-crop');
 const sliders={};
 for(const [key,label,min,max,base] of [['zoom','확대',100,200,100],['x','가로 위치',0,100,50],['y','세로 위치',0,100,50]]){
  const field=node('label',label),input=node('input');
  input.type='range';input.min=min;input.max=max;input.value=initial?.[key]??base;
  input.oninput=changed;input.setAttribute('aria-label',label);field.append(input);crop.append(field);sliders[key]=input;
 }
 const music=journalMusic(node,b,initial,changed,active,()=>mood.value||journalMood(read().original),preferences);
 function appearance(){
  const value={layout,...Object.fromEntries(Object.entries(fields).map(([key,input])=>[key,input.value]))};
  if(value.align==='auto')delete value.align;
  return value;
 }
 function design(){
  const value=appearance();
  if(mood.value)value.mood=mood.value;
  if(read().image&&photo.value==='fill')for(const [key,input] of Object.entries(sliders))value[key]=Number(input.value);
  return {...value,...music.selection};
 }
 // Previously saved device presets remain usable for image exports.
 const savedStyles=preferences.get('styles',[]);
 const styles=Array.isArray(savedStyles)?savedStyles.filter(v=>v&&Object.hasOwn(layouts,v.layout)).slice(0,6):[];
 const presets=node('div','','board-actions');
 function paintPresets(){
  presets.replaceChildren();presets.hidden=!styles.length;
  styles.forEach((item,i)=>{
   const use=b(layouts[item.layout]+' '+(i+1),()=>{
    layout=item.layout;
    for(const [key,input] of Object.entries(fields)){
     input.value=item[key]||input.options[0].value;
     if(input.selectedIndex<0)input.selectedIndex=0;
    }
    changed();
   });
   const remove=b('×',()=>{
    const rest=styles.filter((_,j)=>i!==j);
    if(!preferences.set('styles',rest)){message.textContent='브라우저 저장소를 사용할 수 없어요.';return}
    styles.splice(i,1);paintPresets();
   });
   remove.setAttribute('aria-label','디자인 '+(i+1)+' 삭제');presets.append(use,remove);
  });
 }
 if(styles.length)paintPresets();
 let saved=JSON.stringify(design()), page=0, generation=0, file=null, timer;
 const previous=b('이전 이미지',()=>render(page-1)), next=b('다음 이미지',()=>render(page+1));
 const download=b('PNG 저장',()=>{
  if(!file||!active())return;
  journalDownload(file);
 });
 const instructions=node('p','','tiny');
 const manual='PNG를 저장한 뒤 Instagram이나 Facebook에서 사진으로 올려 주세요.';
 const copy=b('캡션 복사',async()=>{
  if(!file||!active())return;
  const current=file;
  const copied=await socialCopy(read()[version.value]);
  if(current===file&&active()&&copied)message.textContent='선택한 본문 전체를 복사했어요. SNS 캡션에 붙여 넣으세요.';
 });
 const share=b('SNS 공유',async()=>{
  if(!file||!active())return;
  const current=file;
  message.textContent='';
  try{await navigator.share({files:[current]})}
  catch(error){if(error.name!=='AbortError'&&current===file&&active())message.textContent=manual}
 });
 let startTouch=null;
 canvas.style.touchAction='pan-y';
 canvas.addEventListener('touchstart',e=>{startTouch=e.touches[0]},{passive:true});
 canvas.addEventListener('touchend',e=>{
  if(!startTouch||!file)return;
  const dx=e.changedTouches[0].clientX-startTouch.clientX,dy=e.changedTouches[0].clientY-startTouch.clientY;
  if(Math.abs(dx)>45&&Math.abs(dx)>Math.abs(dy))(dx<0?next:previous).click();
  startTouch=null;
 });
 actions.append(previous,count,next,download,copy,share);
 panel.append(node('summary','이미지 내보내기'),...(styles.length?[presets]:[]),controls,crop,canvas,actions,instructions,message,
  node('p','한 번에 한 장씩 내보내요. 스티커와 음악, 자유 배치한 위치는 포함되지 않아요.','tiny'));
 panel.addEventListener('toggle',refresh);

 function refresh(){
  clearTimeout(timer);
  if(list.dataset.selected!==layout){
   list.dataset.selected=layout;
   for(const option of list.children)option.setAttribute('aria-pressed',String(option.dataset.layout===layout));
  }
  generation++;file=null;instructions.hidden=true;download.disabled=copy.disabled=share.disabled=true;
  actions.hidden=canvas.hidden=true;
  if(panel.open)timer=setTimeout(()=>{if(active()&&panel.open)render(0)},120);
  else if(canvas.width)canvas.width=0;
 }
 async function render(index){
  clearTimeout(timer);
  const token=++generation, state=read(), style=design();
  const stale=()=>token!==generation||!active()||!panel.open;
  file=null;instructions.hidden=true;download.disabled=copy.disabled=share.disabled=true;share.hidden=true;
  canvas.hidden=true;actions.hidden=true;
  version.options[1].disabled=!state.corrected;
  if(!state.corrected)version.value='original';
  photo.parentElement.hidden=!state.image;
  crop.hidden=!state.image||photo.value!=='fill';
  const text=state[version.value];
  if(!text.trim()||text.length>maxChars){message.textContent='본문을 1–2,000자로 작성해 주세요.';return}
  message.textContent='카드를 만드는 중…';
  try{
   if(state.image){state.image.loading='eager';await state.image.decode()}
   if(stale())return;
   const projection={...state,text,day,style};
   const pages=drawJournalCard(canvas,projection,index);
   page=index;
   count.textContent=(page+1)+' / '+pages;
   previous.disabled=page===0;next.disabled=page===pages-1;
   previous.hidden=next.hidden=pages===1;
   actions.hidden=canvas.hidden=false;
   const blob=await journalPng(canvas,stale);
   if(stale())return;
   if(!blob)throw Error();
   file=new File([blob],'journal-'+day+'-'+(page+1)+'.png',{type:'image/png'});
   download.disabled=copy.disabled=false;message.textContent='';
   let supported=false;
   try{supported=!!(navigator.share&&navigator.canShare?.({files:[file]}))}catch{}
   share.hidden=share.disabled=!supported;
   instructions.textContent=supported?'SNS 공유를 누르고 Instagram이나 Facebook을 선택하세요. 앱이 보이지 않으면 PNG로 저장해 주세요.':manual;
   instructions.hidden=false;
  }catch{
   if(!stale())message.textContent='이미지를 만들 수 없어요. 사진을 확인하거나 다시 시도해 주세요.';
  }
 }
 refresh();
 return {panel,toggle,mood,music,design,refresh,get layout(){return layout},get dirty(){return saved!==JSON.stringify(design())},
  acknowledge(value){saved=JSON.stringify(value)},
  disable(flag){
   panel.inert=music.panel.inert=flag;
   if(flag)close();
   toggle.inert=flag;
   mood.disabled=music.toggle.disabled=flag;
  }};
}

// Chromium can defer idle PNG encoding indefinitely during rapid page changes.
// Fall back only for a still-current page, so an older render cannot replace it.
function journalPng(canvas,stale){
 return new Promise((resolve,reject)=>{
  const fallback=setTimeout(()=>{
   if(stale()){resolve(null);return}
   try{
    const data=atob(canvas.toDataURL('image/png').split(',')[1]);
    const bytes=new Uint8Array(data.length);
    for(let i=0;i<data.length;i++)bytes[i]=data.charCodeAt(i);
    resolve(new Blob([bytes],{type:'image/png'}));
   }catch(error){reject(error)}
  },1500);
  canvas.toBlob(blob=>{clearTimeout(fallback);resolve(blob)},'image/png');
 });
}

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
  plain:['#ffffff','#222b35',''], signature:['#ebe5f8','#403458','✦'],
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
   ctx.fillText('Favbread · '+(item.display_name||'Student'),80,canvas.height-55,660);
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
