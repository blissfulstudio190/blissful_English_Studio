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
// Preserve search terms for older entries. Only English labels appear in the picker.
const journalMoods={
 happy:'😊 Happy',
 excited:'🤩 Excited',
 proud:'🏆 Proud',
 worship:'🙏 Grateful',
 hopeful:'🌱 Hopeful',
 inspired:'💡 Inspired',
 calm:'😌 Calm',
 acoustic:'☕ Cozy',
 relaxed:'🏝️ Relaxed',
 curious:'🧐 Curious',
 thoughtful:'💭 Reflective',
 nostalgic:'📷 Nostalgic',
 tired:'😴 Tired',
 anxious:'😟 Anxious',
 stressed:'😣 Stressed',
 sad:'😢 Sad',
 lonely:'🌙 Lonely',
 angry:'😠 Angry',
 rainy:'🌧️ Rainy',
};
const journalMoodAliases={happy:'기쁨',calm:'평온',rainy:'비 오는 날',acoustic:'포근함',worship:'감사'};
function journalMood(text){
 for(const [key,pattern] of [
  ['worship',/pray|bless|thank|grateful|worship|감사|기도/i],
  ['rainy',/rain|storm|sad|비가|슬프/i],
  ['happy',/happy|joy|smile|excited|기쁨|행복/i],
  ['acoustic',/home|warm|friend|가족|따뜻/i]
 ])if(pattern.test(text))return key;
 return 'calm';
}

// Align words and punctuation first. Offsets stay in UTF-16 for DOM Range and slice.
function journalDiff(before,after){
 const tokens=text=>Array.from(text.matchAll(/[\p{L}\p{M}\p{N}]+(?:['’][\p{L}\p{M}\p{N}]+)*|[^\s]/gu),
  m=>({text:m[0],key:m[0].toLowerCase(),start:m.index,word:/[\p{L}\p{M}\p{N}]/u.test(m[0])}));
 const a=tokens(before),b=tokens(after),removed=[],added=[];
 // Prefer case-only edits to word substitutions. Never pair a word with punctuation.
 const cost=(x,y)=>x.text===y.text?0:x.key===y.key?1:x.word===y.word?3:5;
 const rows=Array.from({length:a.length+1},()=>new Uint16Array(b.length+1));
 for(let i=0;i<=a.length;i++)rows[i][b.length]=2*(a.length-i);
 for(let j=0;j<b.length;j++)rows[a.length][j]=2*(b.length-j);
 for(let i=a.length-1;i>=0;i--)for(let j=b.length-1;j>=0;j--)
  rows[i][j]=Math.min(rows[i+1][j]+2,rows[i][j+1]+2,rows[i+1][j+1]+cost(a[i],b[j]));

 function mark(list,token,start=0,end=token.text.length){
  if(start<end)list.push({start:token.start+start,end:token.start+end});
 }
 function replace(x,y){
  if(x.text===y.text)return;
  // Preserve the rest of each word for capitalization and single-letter edits.
  const left=Array.from(x.text),right=Array.from(y.text);
  if(x.key===y.key&&left.length===right.length){
   let p=0,q=0;
   left.forEach((letter,k)=>{
    if(letter!==right[k]){mark(removed,x,p,p+letter.length);mark(added,y,q,q+right[k].length)}
    p+=letter.length;q+=right[k].length;
   });
   return;
  }
  let start=0,end=0;
  const n=Math.min(left.length,right.length);
  while(start<n&&left[start]===right[start])start++;
  while(end<n-start&&left.at(-1-end)===right.at(-1-end))end++;
  if(Math.max(left.length,right.length)-start-end===1){
   const from=left.slice(0,start).join('').length,tail=left.slice(left.length-end).join('').length;
   mark(removed,x,from,x.text.length-tail);mark(added,y,from,y.text.length-tail);
  }else{mark(removed,x);mark(added,y)}
 }
 let i=0,j=0;
 while(i<a.length||j<b.length){
  if(i<a.length&&j<b.length&&rows[i][j]===rows[i+1][j+1]+cost(a[i],b[j]))replace(a[i++],b[j++]);
  else if(i<a.length&&rows[i][j]===rows[i+1][j]+2)mark(removed,a[i++]);
  else mark(added,b[j++]);
 }
 return {removed,added};
}

function journalSummary(node,items,month){
 const rows=items.filter(x=>x.day.startsWith(month));
 const days=new Set(rows.map(x=>x.day));
 const words=rows.reduce((n,x)=>n+(x.original.match(/[\p{L}\p{N}]+(?:['’][\p{L}\p{N}]+)*/gu)||[]).length,0);
 return node('p',month+'  ·  '+days.size+'일 작성  ·  '+rows.length+'편  ·  '+words.toLocaleString()+'단어','tiny');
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
 const fragment=richFragment(part.html,true);
 el.replaceChildren(fragment);
}
function journalOriginal(node,item){
 const page=node('span','','journal-preview journal-original rich-render');
 if(item.design?.layout)page.dataset.journalLayout=item.design.layout;
 const {front,tail}=journalOriginalParts(item);
 const append=part=>{
  if(!part.html&&!part.plain)return;
  const text=node('span','','journal-original-part journal-rich-fragment');text.lang='en';
  fillJournalPart(text,part);page.append(text);
 };
 if(tail||!item.image_url)append(front);
 if(item.image_url){
  const photo=node('img');photo.alt='일기 사진';photo.loading='lazy';photo.src=item.image_url;
  page.append(photo);append(tail||front);
 }
 return page;
}
