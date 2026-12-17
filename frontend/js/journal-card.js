// Use the existing button factory and keep text labels for narrow screens and assistive tech.
function journalMediaLabel(button,kind,label){
 const paths={
  photo:'M3 5Q3 3 5 3H19Q21 3 21 5V19Q21 21 19 21H5Q3 21 3 19ZM3 17L9 11L14 16L17 13L21 17M16 7a1.5 1.5 0 1 0 .01 0',
  music:'M9 17V6L20 3V15M9 10L20 7M9 17a3 3 0 1 1-6 0a3 3 0 1 1 6 0M20 15a3 3 0 1 1-6 0a3 3 0 1 1 6 0',
  design:'M10 3Q11 12 19 13Q11 14 10 22Q9 14 1 13Q9 12 10 3ZM19 2V8M16 5H22'
 };
 const ns='http://www.w3.org/2000/svg',icon=document.createElementNS(ns,'svg'),path=document.createElementNS(ns,'path');
 icon.setAttribute('viewBox','0 0 24 24');icon.setAttribute('aria-hidden','true');
 path.setAttribute('d',paths[kind]);icon.append(path);button.replaceChildren(icon,document.createTextNode(label));
}

// A private projection of the editor. The same canvas is previewed and exported.
function journalCard({node, b, day, maxChars, initial, read, changed, active}) {
 const panel=node('div','','journal-card-panel'), controls=node('div','','fields'), canvas=node('canvas');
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
 const version=select('카드 본문',{original:'Before Edit',corrected:'After Edit'});
 select('디자인',{plain:'기본',auto:'오늘의 분위기',signature:'Signature',paper:'Paper',botanical:'Botanical',letter:'Letter'},'layout');
 select('카드 글꼴',{serif:'명조', 'sans-serif':'고딕',monospace:'타자기'},'font');
 select('카드 비율',{square:'1:1',portrait:'9:16'},'ratio');
 const photo=select('사진 배치',{fit:'전체 보기',fill:'채우기'},'photo');
 const music=journalMusic(node,b,initial?.track,changed);
 function design(){
  const value=Object.fromEntries(Object.entries(fields).map(([key,input])=>[key,input.value]));
  if(music.track)value.track=music.track;
  return value;
 }
 let saved=JSON.stringify(design()), page=0, generation=0, file=null, timer;
 const previous=b('이전 카드',()=>render(page-1)), next=b('다음 카드',()=>render(page+1));
 const download=b('PNG 저장',()=>{
  if(!file||!active())return;
  const link=node('a');link.href=URL.createObjectURL(file);link.download=file.name;
  link.click();setTimeout(()=>URL.revokeObjectURL(link.href),30000);
 });
 const share=b('이미지 공유',async()=>{
  if(!file||!active())return;
  try{await navigator.share({files:[file]})}
  catch(error){if(error.name!=='AbortError')message.textContent='공유할 수 없어요. PNG로 저장해 주세요.'}
 });
 actions.append(previous,count,next,download,share);
 const toggle=b('꾸미기',()=>{
  panel.hidden=!panel.hidden;
  toggle.setAttribute('aria-expanded',String(!panel.hidden));refresh();
 });
 journalMediaLabel(toggle,'design','꾸미기');
 toggle.setAttribute('aria-expanded','false');
 panel.hidden=true;
 panel.append(controls,canvas,actions,message,
  node('p','현재 카드 한 장만 저장하거나 기기에서 공유해요. 일기 공개 범위는 바뀌지 않아요.','tiny'));

 function refresh(){
  clearTimeout(timer);
  generation++;file=null;download.disabled=share.disabled=true;
  actions.hidden=canvas.hidden=true;
  if(!panel.hidden)timer=setTimeout(()=>{if(active()&&!panel.hidden)render(0)},120);
  else canvas.width=0;
 }
 async function render(index){
  const token=++generation, state=read(), style=design();
  const stale=()=>token!==generation||!active()||panel.hidden;
  file=null;download.disabled=share.disabled=true;share.hidden=true;
  canvas.hidden=true;actions.hidden=true;
  version.options[1].disabled=!state.corrected;
  if(!state.corrected)version.value='original';
  photo.parentElement.hidden=!state.image;
  const text=state[version.value];
  if(!text.trim()||text.length>maxChars){message.textContent='본문을 1–2,000자로 작성해 주세요.';return}
  message.textContent='카드를 만드는 중…';
  try{
   if(state.image){state.image.loading='eager';await state.image.decode()}
   if(stale())return;
   const pages=drawJournalCard(canvas,{...state,text,day,style},index);
   page=index;
   count.textContent=(page+1)+' / '+pages;
   previous.disabled=page===0;next.disabled=page===pages-1;
   previous.hidden=next.hidden=pages===1;
   actions.hidden=canvas.hidden=false;
   const blob=await new Promise(resolve=>canvas.toBlob(resolve,'image/png'));
   if(stale())return;
   if(!blob)throw Error();
   file=new File([blob],'journal-'+day+'-'+(page+1)+'.png',{type:'image/png'});
   download.disabled=false;message.textContent='';
   share.hidden=share.disabled=!(navigator.share&&navigator.canShare?.({files:[file]}));
  }catch{
   if(!stale())message.textContent='카드를 만들 수 없어요. 사진을 확인하거나 다시 시도해 주세요.';
  }
 }
 return {panel,toggle,music,design,refresh,get dirty(){return saved!==JSON.stringify(design())},
  acknowledge(value){saved=JSON.stringify(value)},
  disable(flag){
   for(const input of [...controls.querySelectorAll('select'),...music.panel.querySelectorAll('button')])input.disabled=flag;
  }};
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

function drawJournalCard(canvas,{text,title,day,image,style},index){
 const {layout,font,ratio}=style;
 const themes={
  plain:['#ffffff','#222b35',''], signature:['#ebe5f8','#403458','✦'],
  paper:['#fff9eb','#453b2f',''], botanical:['#e2efe0','#214638','❧'],
  letter:['#fbe6e0','#693c45','✉'],
  auto:/night|dream|밤|꿈/i.test(text)?['#253c4e','#fff8e4','☾']:
   /rain|sad|비가|슬프/i.test(text)?['#eae4f5','#413657','☂']:
   /sea|water|바다/i.test(text)?['#dfeff1','#255359','≈']:
   /garden|walk|산책/i.test(text)?['#e3efda','#244636','❧']:
   /happy|joy|행복/i.test(text)?['#fce4d8','#683925','☀']:['#faedd6','#503622','☀']
 };
 const [paper,ink,motif]=themes[layout];
 canvas.width=1080;canvas.height=ratio==='portrait'?1920:1080;
 const ctx=canvas.getContext('2d'), height=canvas.height, width=920, step=66;
 ctx.fillStyle=paper;ctx.fillRect(0,0,1080,height);
 ctx.fillStyle=ink;ctx.font='32px sans-serif';ctx.fillText(day,80,95);
 ctx.font='64px serif';ctx.fillText(motif,930,105);
 ctx.font=(layout==='letter'?'italic ':'')+'46px '+font;
 const lines=journalLines(ctx,title?title+'\n\n'+text:text,width);
 const photoHeight=image?Math.round(height*.4):0;
 const capacity=Math.floor((height-240)/step), first=Math.floor((height-240-photoHeight)/step);
 const pages=1+Math.ceil(Math.max(0,lines.length-first)/capacity);
 const start=index?first+(index-1)*capacity:0;
 const visible=lines.slice(start,start+(index?capacity:first));
 let y=195;
 if(!index&&image){
  const scale=Math[style.photo==='fill'?'max':'min'](width/image.naturalWidth,photoHeight/image.naturalHeight);
  const w=image.naturalWidth*scale,h=image.naturalHeight*scale;
  ctx.save();ctx.beginPath();ctx.rect(80,130,width,photoHeight);ctx.clip();
  ctx.drawImage(image,(1080-w)/2,130+(photoHeight-h)/2,w,h);ctx.restore();
  y+=photoHeight;
 }
 const centered=layout==='signature';
 if(centered){ctx.textAlign='center';y+=(height-y-85-(visible.length-1)*step)/2}
 for(const line of visible){
  if(layout==='paper'){ctx.globalAlpha=.2;ctx.fillRect(80,y+12,width,2);ctx.globalAlpha=1}
  ctx.fillText(line,centered?540:80,y,width);y+=step;
 }
 ctx.textAlign='right';ctx.font='28px sans-serif';ctx.fillText((index+1)+' / '+pages,1000,height-55);
 canvas.setAttribute('aria-label',day+' · '+visible.join('\n'));
 return pages;
}

// Private writing soundtrack. Previewing a track does not select it.
function journalMusic(node,b,initial,changed){
 const tracks={morning:'Morning Light',breeze:'Soft Breeze',moonlight:'Moonlight'};
 let selected=Object.hasOwn(tracks,initial)?initial:'';
 const panel=node('div','','journal-music'), audio=node('audio'), rows=[], selectedName=node('span','','tiny');
 const toggle=b('음악 추가',()=>show(panel.hidden));
 const status=node('p','','tiny');status.setAttribute('role','status');
 audio.preload='none';audio.loop=true;audio.volume=.4;
 function show(open){
  panel.hidden=!open;toggle.setAttribute('aria-expanded',String(open));
  if(!open)audio.pause();
 }
 function paint(){
  journalMediaLabel(toggle,'music',selected?'음악 변경':'음악 추가');
  toggle.title=tracks[selected]||'음악 추가';
  toggle.setAttribute('aria-label',selected?'음악 변경 · '+tracks[selected]:'음악 추가');
  if(selected)toggle.append(selectedName);
  selectedName.textContent=tracks[selected]||'';
  for(const {id,listen,use} of rows){
   listen.textContent=audio.dataset.track===id&&!audio.paused?'정지':'미리 듣기';
   listen.setAttribute('aria-label',tracks[id]+' '+listen.textContent);
   use.textContent=selected===id?'제거':'선택';
   use.setAttribute('aria-label',tracks[id]+' '+use.textContent);
   use.setAttribute('aria-pressed',String(selected===id));
  }
 }
 for(const [id,name] of Object.entries(tracks)){
  const row=node('div','','journal-track');
  const listen=b('미리 듣기',async()=>{
   if(audio.dataset.track===id&&!audio.paused){audio.pause();return}
   status.textContent='';
   if(audio.dataset.track!==id){audio.dataset.track=id;audio.src='/static/journal/'+id+'.mp3'}
   try{await audio.play()}catch(err){if(err.name!=='AbortError')status.textContent='음악을 재생할 수 없어요.'}
  });
  const use=b('선택',()=>{
   selected=selected===id?'':id;
   if(audio.dataset.track!==selected)audio.pause();
   paint();changed();
  });
  rows.push({id,listen,use});row.append(node('span',name),listen,use);panel.append(row);
 }
 audio.onplay=audio.onpause=paint;
 panel.append(audio,status,node('p','나만 듣는 배경음악이에요. 게시물과 PNG에는 포함되지 않아요.','tiny'));
 show(false);paint();
 return {panel,toggle,get track(){return selected},pause:()=>audio.pause()};
}
