// Only non-content preferences are stored on the current device.
function journalPreferences(){
 const owner=typeof qaIdentity==='function'?qaIdentity():'';
 const key=name=>'studio-journal:'+encodeURIComponent(owner)+':'+name;
 return {
  get(name,fallback){
   try{if(owner)return JSON.parse(localStorage.getItem(key(name)))??fallback}catch{}
   return fallback;
  },
  set(name,value){
   try{if(owner){localStorage.setItem(key(name),JSON.stringify(value));return true}}catch{}
   return false;
  }
 };
}
const journalMoods={happy:'기쁨',calm:'평온',rainy:'비 오는 날',acoustic:'포근함',worship:'감사'};
function journalMood(text){
 for(const [key,pattern] of [
  ['worship',/pray|bless|thank|grateful|worship|감사|기도/i],
  ['rainy',/rain|storm|sad|비가|슬프/i],
  ['happy',/happy|joy|smile|excited|기쁨|행복/i],
  ['acoustic',/home|warm|friend|가족|따뜻/i]
 ])if(pattern.test(text))return key;
 return 'calm';
}

// Compare token sequences without changing the editor or its saved markup.
function journalDiff(node,before,after){
 const tokenize=text=>text.match(/[\p{L}\p{N}]+|\s+|[^\s]/gu)||[];
 const a=tokenize(before),b=tokenize(after),out=node('div','','journal-diff');
 const rows=Array.from({length:a.length+1},()=>new Uint16Array(b.length+1));
 for(let i=a.length-1;i>=0;i--)for(let j=b.length-1;j>=0;j--)
  rows[i][j]=a[i]===b[j]?1+rows[i+1][j+1]:Math.max(rows[i+1][j],rows[i][j+1]);
 let i=0,j=0;
 function append(tag,token){
  if(out.lastElementChild?.localName!==tag)out.append(node(tag));
  out.lastElementChild.append(token);
 }
 while(i<a.length||j<b.length){
  if(a[i]===b[j]){append('span',a[i++]);j++}
  else if(i<a.length&&(j===b.length||rows[i+1][j]>=rows[i][j+1]))append('del',a[i++]);
  else append('ins',b[j++]);
 }
 return out;
}

function journalCalendar(node,b,rows,month,choose){
 const grid=node('div','','journal-calendar');
 const [year,m]=month.split('-').map(Number);
 for(const day of '일월화수목금토')grid.append(node('span',day,'tiny'));
 const start=new Date(year,m-1,1).getDay();
 for(let i=0;i<start;i++)grid.append(node('span'));
 for(let n=1;n<=new Date(year,m,0).getDate();n++){
  const day=month+'-'+String(n).padStart(2,'0'),entries=rows.filter(x=>x.day===day);
  const cell=b(String(n),()=>choose(day));
  cell.disabled=!entries.length;
  cell.setAttribute('aria-label',day+' · '+entries.length+'편');
  if(entries.length)cell.append(node('small',entries.length+'편'));
  grid.append(cell);
 }
 return grid;
}

function journalSummary(node,items,month){
 const rows=items.filter(x=>x.day.startsWith(month));
 const days=new Set(rows.map(x=>x.day));
 const words=rows.reduce((n,x)=>n+(x.original.match(/[\p{L}\p{N}]+(?:['’][\p{L}\p{N}]+)*/gu)||[]).length,0);
 return node('p',month+'  ·  '+days.size+'일 작성  ·  '+rows.length+'편  ·  '+words.toLocaleString()+'단어','tiny');
}

function journalDownload(file){
 const link=document.createElement('a');
 link.href=URL.createObjectURL(file);link.download=file.name;
 link.click();setTimeout(()=>URL.revokeObjectURL(link.href),30000);
}

// Record a local page-turn slideshow. Only the chosen Studio loop enters the audio graph.
async function journalVideo(state,pages,music,active,progress,signal){
 const type=['video/mp4','video/webm;codecs=vp8,opus','video/webm'].find(t=>MediaRecorder.isTypeSupported(t));
 if(!type)throw Error('이 브라우저에서는 동영상을 만들 수 없어요.');
 const card=document.createElement('canvas'),movie=document.createElement('canvas');
 const streams=[],chunks=[];
 let context,recorder,source,frame,timeout;
 try{
  drawJournalCard(card,state,0);
  movie.width=720;movie.height=card.height*2/3;
  const ctx=movie.getContext('2d'),stream=movie.captureStream(24);
  streams.push(stream);
  const {track,start=0,length}=music.selection;
  if(track&&!isAppleSong(track)){
   context=new AudioContext();
   await context.resume();
   const response=await fetch('/static/journal/'+track+'.mp3',{signal});
   if(!response.ok)throw Error('음악 파일을 열 수 없어요.');
   source=context.createBufferSource();
   source.buffer=await context.decodeAudioData(await response.arrayBuffer());
   source.loop=true;source.loopStart=start;source.loopEnd=length?start+length:source.buffer.duration;
   const gain=context.createGain(),dest=context.createMediaStreamDestination();
   gain.gain.value=music.volume;source.connect(gain).connect(dest);
   stream.addTrack(dest.stream.getAudioTracks()[0]);
  }
  if(signal.aborted||!active())return;
  recorder=new MediaRecorder(stream,{mimeType:type,videoBitsPerSecond:3500000});
  const duration=pages*4000;
  await new Promise((resolve,reject)=>{
   recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
   recorder.onerror=()=>reject(Error('동영상 저장에 실패했어요.'));
   recorder.onstop=resolve;
   const end=()=>{if(recorder.state!=='inactive')recorder.stop()};
   signal.addEventListener('abort',end,{once:true});
   recorder.start(1000);source?.start(0,start);
   const begin=performance.now();
   let page=0;
   function draw(){
    if(signal.aborted||!active()||recorder.state==='inactive'){end();return}
    const elapsed=performance.now()-begin;
    if(elapsed>=duration){end();return}
    const index=Math.floor(elapsed/4000);
    if(index!==page){page=index;drawJournalCard(card,state,page)}
    const phase=elapsed%4000;
    ctx.fillStyle='#fff';ctx.fillRect(0,0,movie.width,movie.height);
    ctx.globalAlpha=Math.min(1,phase/320,(4000-phase)/320);
    ctx.drawImage(card,0,(1-ctx.globalAlpha)*24,movie.width,movie.height);ctx.globalAlpha=1;
    progress(Math.floor(elapsed*100/duration));
    frame=requestAnimationFrame(draw);
   }
   draw();timeout=setTimeout(end,duration+500);
  });
  if(signal.aborted||!active())return;
  if(!chunks.length)throw Error('동영상을 생성할 수 없어요.');
  const mime=type.split(';')[0];
  journalDownload(new File(chunks,'journal-'+state.day+'.'+mime.split('/')[1],{type:mime}));
 }finally{
  clearTimeout(timeout);cancelAnimationFrame(frame);
  for(const stream of streams)for(const track of stream.getTracks())track.stop();
  if(context)await context.close();
 }
}

function journalThumbnail(node,item){
 const image=node('img');
 image.alt='';image.loading='lazy';
 if(item.image_url){image.src=item.image_url;return image}
 const canvas=node('canvas');
 drawJournalCard(canvas,{text:item.corrected||item.original,title:item.custom_title,day:item.day,
  style:{layout:'plain',font:'serif',...item.design}},0,0.24);
 image.src=canvas.toDataURL();
 return image;
}
