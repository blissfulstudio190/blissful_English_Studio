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

// The private archive and editor share the two original fragments around an optional photo.
function journalOriginalParts(item){
 const lines=String(item?.original||'').split('\n');
 const top=!!item?.image_url&&item.image_position===0&&!item.rich?.[0];
 const inline=!!item?.image_url&&!top;
 const split=inline&&item.image_position>=0?item.image_position:lines.length;
 const part=(index,plain)=>({html:item?.rich?.[index],plain:plain.join('\n')});
 return {front:part(top?1:0,lines.slice(0,split)),tail:inline?part(1,lines.slice(split)):null};
}
function fillJournalPart(el,part){
 if(typeof part.html!=='string'||!part.html){el.textContent=part.plain;return}
 const fragment=richFragment(part.html);
 // Only the separately stored journal photo belongs in this document.
 fragment.querySelectorAll('img').forEach(img=>img.remove());
 el.replaceChildren(fragment);
}
function journalOriginal(node,item){
 const page=node('span','','journal-preview journal-original rich-render');
 const {front,tail}=journalOriginalParts(item);
 const append=part=>{
  if(!part.html&&!part.plain)return;
  const text=node('span','','journal-original-part');text.lang='en';
  fillJournalPart(text,part);page.append(text);
 };
 if(tail||!item.image_url)append(front);
 if(item.image_url){
  const photo=node('img');photo.alt='일기 사진';photo.loading='lazy';photo.src=item.image_url;
  page.append(photo);append(tail||front);
 }
 return page;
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
