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
