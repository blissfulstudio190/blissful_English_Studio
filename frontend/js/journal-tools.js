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
const journalMoods=Object.freeze({
 happy:'Happy',
 excited:'Excited',
 proud:'Proud',
 worship:'Grateful',
 hopeful:'Hopeful',
 inspired:'Inspired',
 calm:'Calm',
 acoustic:'Cozy',
 relaxed:'Relaxed',
 curious:'Curious',
 thoughtful:'Reflective',
 nostalgic:'Nostalgic',
 tired:'Tired',
 anxious:'Anxious',
 stressed:'Stressed',
 sad:'Sad',
 lonely:'Lonely',
 angry:'Angry',
 rainy:'Rainy',
});
const journalMoodAliases={happy:'기쁨',calm:'평온',rainy:'비 오는 날',acoustic:'포근함',worship:'감사'};

// Artwork is static. Never interpolate diary content into SVG markup.
const journalMoodIcons=(()=>{
 const path=d=>'<path d="'+d+'"/>';
 const circle=(x,y,r)=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'"/>';
 const dot=(x,y,r=1.45)=>'<circle cx="'+x+'" cy="'+y+'" r="'+r+'" fill="currentColor" stroke="none"/>';
 const face=features=>circle(16,16,12.1)+features;
 const pair=dot(10.9,14)+dot(21.1,14);
 return Object.freeze({
  happy: circle(16,16,7)+path('M16 2v3M16 27v3M2 16h3M27 16h3M6.1 6.1l2.15 2.15M23.75 23.75l2.15 2.15M6.1 25.9l2.15-2.15M23.75 8.25l2.15-2.15'),
  excited: face(path('M8.6 14.7q2.3-4.8 4.6 0M18.8 14.7q2.3-4.8 4.6 0M11.3 18.1h9.4c-.7 6.1-8.7 6.1-9.4 0Z')),
  proud: face(path('M8.9 13.3q2 1.8 4 .15M19.1 13.45q2 1.65 4-.15M12 18.4q4.9 3.8 9-1.1')),
  worship: path('M16 27.5C13.9 25.8 3.1 18.5 3.1 11.7C3.1 4.3 11.7 2.7 16 9.2C20.3 2.7 28.9 4.3 28.9 11.7C28.9 18.5 18.1 25.8 16 27.5Z'),
  hopeful: '<g transform="scale(1.333333)" stroke-width="1.55">'+path('M12 21v-9m0 4C6 16 3 12 3 7c5 0 9 3 9 9Z')+path('M12 12c0-5 3-9 8-9 0 5-3 9-8 9Zm0 7c0-4 3-7 8-7 0 4-3 7-8 7Z')+'</g>',
  inspired: path('M14 5C15 12 17.2 15.2 24.5 16.5C17.5 17.7 15.2 20.8 14 28C12.9 20.8 10.1 17.6 3.5 16.5C10.2 15.2 12.9 12 14 5ZM24.6 3v6.6M21.3 6.3h6.6'),
  calm: path('M3 14q3.25-3.8 6.5 0t6.5 0t6.5 0t6.5 0M3 21q3.25-3.8 6.5 0t6.5 0t6.5 0t6.5 0'),
  acoustic: '<g stroke-width="1.5">'+path('M6 12h17v8a5 5 0 0 1-5 5h-7a5 5 0 0 1-5-5Z M23 13h2a4 4 0 0 1 0 8h-2 M3 28h24 M10 8q-2-3 0-5 M16 8q-2-3 0-5')+'</g>',
  relaxed: path('M7 24C4.2 9.2 16.2 6.7 28 3.8C27.4 16.6 24.3 26.7 7 24ZM3.5 28l16-15.7'),
  curious: face(pair+path('M18.5 10.4Q21 8.4 23.2 10.3')+circle(16,20.6,2.4)),
  thoughtful: path('M3 14.6h26M8.2 14.6a7.8 7.8 0 0 1 15.6 0M8 20h16M12 25h8'),
  nostalgic: face(path('M8.7 14.3q2-4.1 4.2 0M19.1 14.3q2.2-4.1 4.2 0M13.1 19.5q3.3 3.1 6.7-.5M9.9 17.5l-.9 2')),
  tired: face(path('M8.7 14.2q2.2 2.6 4.3 0M19 14.2q2.1 2.6 4.3 0')+'<ellipse cx="16" cy="20.7" rx="1.9" ry="2.55"/>'),
  anxious: face(pair+path('M11.7 20.6q2.1-3.3 4.3-.6t4.3-.6M8.4 11.2l3-1.5M23.6 11.2l-3-1.5')),
  stressed: path('M18.7 2.5L5.2 18.4h9L12.6 29.5l14.2-16.7h-9Z'),
  sad: path('M8.3 19.3a5.35 5.35 0 0 1-.4-10.7A8.4 8.4 0 0 1 24 10.3a4.5 4.5 0 0 1-.15 9Z M10.9 23.6l-1.5 3.7M17.2 23.6l-1.5 3.7M23.5 23.6L22 27.3'),
  lonely: path('M17.9 3.6C4.3 3.7-.6 19 9.1 26.1C15.8 31 26.8 27 28.3 18.4C16.8 23.3 9.6 10 17.9 3.6Z')+dot(24.2,9.2,1.3),
  angry: face(path('M8.5 11.4l4.6 2.2M23.5 11.4l-4.6 2.2M12 21Q16 16.2 20 21')+dot(11.2,14.7,1.1)+dot(20.8,14.7,1.1)),
 });
})();

function journalMoodLabel(target,id){
 const key=Object.hasOwn(journalMoods,id)?id:'';
 const art=journalMoodIcons[key==='rainy'?'sad':key||'happy'];
 const icon=document.createElementNS('http://www.w3.org/2000/svg','svg');
 icon.setAttribute('viewBox','0 0 32 32');
 icon.setAttribute('class','journal-mood-icon');
 icon.setAttribute('aria-hidden','true');
 icon.setAttribute('width','22');
 icon.setAttribute('height','22');
 icon.innerHTML='<g fill="none" stroke="currentColor" stroke-width="1.82" stroke-linecap="round" stroke-linejoin="round">'+art+'</g>';
 target.replaceChildren(icon,document.createTextNode(journalMoods[key]||'Mood'));
}

function journalMoodBadge(id){
 if(!Object.hasOwn(journalMoods,id))return null;
 const badge=document.createElement('span');
 badge.className='journal-mood-badge';
 badge.lang='en';
 journalMoodLabel(badge,id);
 return badge;
}
// Keep post metadata out of Reader, vocabulary selection and the title link.
function appendJournalMood(title,design){
 const badge=journalMoodBadge(design?.mood);
 if(badge)title.append(' ',badge);
}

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
function journalAlign(before,after){
 const tokens=text=>Array.from(text.matchAll(/[\p{L}\p{M}\p{N}]+(?:['’][\p{L}\p{M}\p{N}]+)*|[^\s]/gu),
  m=>({text:m[0],key:m[0].toLowerCase(),start:m.index,end:m.index+m[0].length,word:/[\p{L}\p{M}\p{N}]/u.test(m[0])}));
 const a=tokens(before),b=tokens(after),ops=[];
 // Prefer case-only edits to word substitutions. Never pair a word with punctuation.
 const cost=(x,y)=>x.text===y.text?0:x.key===y.key?1:x.word===y.word?3:5;
 const rows=Array.from({length:a.length+1},()=>new Uint16Array(b.length+1));
 for(let i=0;i<=a.length;i++)rows[i][b.length]=2*(a.length-i);
 for(let j=0;j<b.length;j++)rows[a.length][j]=2*(b.length-j);
 for(let i=a.length-1;i>=0;i--)for(let j=b.length-1;j>=0;j--)
  rows[i][j]=Math.min(rows[i+1][j]+2,rows[i][j+1]+2,rows[i+1][j+1]+cost(a[i],b[j]));

 let i=0,j=0;
 while(i<a.length||j<b.length){
  if(i<a.length&&j<b.length&&rows[i][j]===rows[i+1][j+1]+cost(a[i],b[j]))ops.push([i++,j++]);
  else if(i<a.length&&rows[i][j]===rows[i+1][j]+2)ops.push([i++,-1]);
  else ops.push([-1,j++]);
 }
 return {a,b,ops};
}
function journalDiff(before,after,{a,b,ops}=journalAlign(before,after)){
 const removed=[],added=[];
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
 for(const [i,j] of ops){
  if(i<0)mark(added,b[j]);
  else if(j<0)mark(removed,a[i]);
  else replace(a[i],b[j]);
 }
 return {removed,added};
}

// One entry per change a writer can accept: each replaced word, together with any word
// or mark added or removed right beside it. Positions are token indexes on both sides.
function journalChanges({a,b,ops}){
 const groups=[];let run=null,i=0,j=0;
 const open=()=>{run={i0:i,i1:i,j0:j,j1:j,paired:false};groups.push(run)};
 for(const [x,y] of ops){
  const paired=x>=0&&y>=0;
  if(paired&&a[x].text===b[y].text)run=null;
  else{
   if(!run||(paired&&run.paired))open();
   run.paired||=paired;
  }
  if(x>=0)i++;
  if(y>=0)j++;
  if(run){run.i1=i;run.j1=j}
 }
 return groups;
}
const journalSpan=(text,tokens,from,to)=>from<to?text.slice(tokens[from].start,tokens[to-1].end):'';
// Text to add or take away together with the space that joins it to its neighbour.
function journalJoined(text,tokens,from,to){
 if(from)return text.slice(tokens[from-1].end,tokens[to-1].end);
 return text.slice(tokens[from].start,to<tokens.length?tokens[to].start:tokens[to-1].end);
}
// The corrections belong to the text that was corrected. Later writing never becomes a
// correction, so accepting one cannot delete a sentence the writer has added since.
function journalCorrections(original,corrected){
 const aligned=journalAlign(original,corrected),{a,b}=aligned;
 return journalChanges(aligned).map(({i0,i1,j0,j1})=>{
  const before=journalSpan(original,a,i0,i1),after=journalSpan(corrected,b,j0,j1);
  const spaced=(text,from,to)=>[/\s/.test(text[from-1]||' '),/\s/.test(text[to]||' ')];
  return {i0,i1,j0,j1,before,after,
   spacedBefore:i0<i1?spaced(original,a[i0].start,a[i1-1].end):null,spacedAfter:j0<j1?spaced(corrected,b[j0].start,b[j1-1].end):null,key:j0+':'+j1+':'+before,previous:j0?b[j0-1].text:'',
   beforeStart:i0<i1?a[i0].start:-1,beforeEnd:i0<i1?a[i1-1].end:-1,
   afterStart:j0<j1?b[j0].start:-1,afterEnd:j0<j1?b[j1-1].end:-1,
   joinedBefore:i0<i1?journalJoined(original,a,i0,i1):'',joinedAfter:j0<j1?journalJoined(corrected,b,j0,j1):''};
 });
}
// Where each correction stands in the current text, and the edit that would accept it
// (open) or take it back (accepted).
function journalCorrectionStates(corrections,current,corrected){
 const aligned=journalAlign(current,corrected),{a,b,ops}=aligned,changes=journalChanges(aligned),match=new Map();
 for(const [i,j] of ops)if(i>=0&&j>=0&&a[i].text===b[j].text)match.set(j,i);
 // Insert next to the closest neighbour that is still in the text.
 const beside=({j0,j1},joined)=>{
  const after=at=>({start:at,end:at,text:/^\s/.test(joined)||at===0||!/\s$/.test(joined)?joined:' '+joined.trimEnd()});
  const ahead=at=>({start:at,end:at,text:joined.trimStart()+(/\s$/.test(joined)?'':' ')});
  if(match.has(j0-1))return after(a[match.get(j0-1)].end);
  if(match.has(j1))return ahead(a[match.get(j1)].start);
  for(let j=j0-2;j>=0;j--)if(match.has(j))return after(a[match.get(j)].end);
  for(let j=j1+1;j<b.length;j++)if(match.has(j))return ahead(a[match.get(j)].start);
  return after(current.length);
 };
 // A mark that replaces a word joins the word before it, and a word that replaces a mark does not.
 const swap=(start,end,text,[left,right])=>{
  if(start&&left&&!/\s/.test(current[start-1]))text=' '+text;
  else if(!left&&current[start-1]===' ')start--;
  if(end<current.length&&right&&!/\s/.test(current[end]))text+=' ';
  else if(!right&&current[end]===' ')end++;
  return {start,end,text};
 };
 const cut=(start,end)=>{
  if(/\s/.test(current[start-1]||''))start--;
  else if(!start&&/\s/.test(current[end]||''))end++;
  return {start,end,text:''};
 };
 return corrections.map(item=>{
  const {j0,j1,before,after}=item;
  let accepted=true;
  for(let j=j0;j<j1;j++)accepted&&=match.has(j);
  const change=changes.find(g=>j0===j1?g.j0<=j0&&g.j1>=j0:g.j0<j1&&g.j1>j0&&!accepted);
  let start=-1,end=-1;
  if(change&&change.i0<change.i1){
   start=a[change.i0].start;end=a[change.i1-1].end;
   const [found]=journalPhraseOffsets(current.slice(start,end),before);
   if(found!==undefined){start+=found;end=start+before.length}
   else if(j0===j1)start=-1;
  }
  if(j0===j1)accepted=start<0;
  if(accepted){
   let edit;
   if(j0===j1)edit=beside(item,item.joinedBefore);
   else{
    const from=a[match.get(j0)].start,to=a[match.get(j1-1)].end;
    edit=before?swap(from,to,before,item.spacedBefore):cut(from,to);
   }
   return {accepted,shown:before,start:-1,end:-1,edit};
  }
  if(start<0)return {accepted,shown:before,start,end,edit:beside(item,item.joinedAfter)};
  return {accepted,shown:current.slice(start,end),start,end,edit:after?swap(start,end,after,item.spacedAfter):cut(start,end)};
 });
}
function journalStillCorrects(current,corrected){
 const {a,b,ops}=journalAlign(current,corrected);
 return ops.filter(([i,j])=>i>=0&&j>=0&&a[i].key===b[j].key).length*2>=b.length;
}
const journalSplice=(text,{start,end,text:next})=>text.slice(0,start)+next+text.slice(end);

// Smallest replacements that turn one passage into the other. Line breaks the writer
// made are kept: a correction may change words and add a paragraph, never merge them.
function journalTextEdits(before,after){
 const {removed,added}=journalDiff(before,after);
 // Characters outside the marked ranges are the same on both sides, in the same order.
 const kept=(text,ranges)=>{
  const result=[];let at=0;
  for(let i=0;i<text.length;i++){
   while(at<ranges.length&&i>=ranges[at].end)at++;
   if(!/\s/.test(text[i])&&!(at<ranges.length&&i>=ranges[at].start))result.push(i);
  }
  return result;
 };
 const a=kept(before,removed),b=kept(after,added),edits=[];
 for(let k=0;k<=a.length;k++){
  const from=k?a[k-1]+1:0,old=before.slice(from,k<a.length?a[k]:before.length);
  let next=after.slice(k?b[k-1]+1:0,k<b.length?b[k]:after.length);
  // Blank space at either end of the entry is not part of a correction.
  if(old===next||(!old.trim()&&!next.trim()&&(!k||k===a.length||(old.includes('\n')&&next.includes('\n')))))continue;
  if(old.includes('\n'))next=next.replace(/\s*\n\s*/g,'\n');
  const lines=old.split('\n'),parts=next.split('\n'),extra=parts.length-lines.length;
  if(extra>0)parts.unshift(parts.splice(0,extra+1).join('\n'));
  let start=from;
  lines.forEach((line,i)=>{
   let text=parts[i]??'',head=0,tail=0;
   // This break stays, so a space that stood in for it is not needed.
   if(extra<0&&i===parts.length-1)text=text.trimEnd();
   if(line.trim()||text.trim()||text.includes('\n')||lines.length===1){
    while(head<line.length&&line[head]===text[head])head++;
    while(tail<line.length-head&&tail<text.length-head&&line.at(-1-tail)===text.at(-1-tail))tail++;
    if(head+tail<line.length||head+tail<text.length)
     edits.push({start:start+head,end:start+line.length-tail,text:text.slice(head,text.length-tail)});
   }
   start+=line.length+1;
  });
 }
 return edits;
}

// Read the editor as text while remembering where every character lives.
function journalTextMap(roots){
 const units=[];let text='',pending=false;
 const add=(char,node,offset)=>{text+=char;units.push(node?{node,offset}:null)};
 const divide=()=>{if(text&&!text.endsWith('\n'))pending=true};
 function walk(node){
  if(node.nodeType===3){
   for(let i=0;i<node.data.length;i++){
    if(pending){add('\n');pending=false}
    add(node.data[i]==='\u00a0'?' ':node.data[i],node,i);
   }
   return;
  }
  if(node.nodeType!==1||node.matches('[data-journal-sticker],img'))return;
  if(node.tagName==='BR'){if(pending){add('\n');pending=false}add('\n');return}
  const block=/^(DIV|P|UL|OL|LI|H[1-6]|BLOCKQUOTE)$/.test(node.tagName);
  if(block)divide();
  for(const child of node.childNodes)walk(child);
  if(block)divide();
 }
 for(const root of roots){divide();walk(root)}
 return {text,units};
}
function journalMapRange({units},{start,end}){
 const first=units[start],last=units[end-1];
 if(!first||!last)return null;
 const range=document.createRange();
 range.setStart(first.node,first.offset);range.setEnd(last.node,last.offset+1);
 return range;
}
// Change only the corrected characters, so fonts, colors, photos and stickers stay put.
function applyJournalText(roots,after){
 const {text,units}=journalTextMap(roots);
 for(const edit of journalTextEdits(text,after).reverse()){
  const first=units.slice(edit.start,edit.end).find(Boolean),before=units[edit.start-1],next=units[edit.start];
  const spot=first||(before?{node:before.node,offset:before.offset+1}:next);
  for(let i=edit.end-1;i>=edit.start;i--)units[i]?.node.deleteData(units[i].offset,1);
  if(!edit.text)continue;
  if(spot)spot.node.insertData(spot.offset,edit.text);
  else roots[0].append(edit.text);
 }
}

function journalPhraseOffsets(text,phrase){
 if(!phrase)return [];
 const offsets=[];const word=c=>!!c&&/[\p{L}\p{N}_]/u.test(c);
 let offset=0;
 while((offset=text.indexOf(phrase,offset))!==-1){
  const end=offset+phrase.length;
  if(!(word(phrase[0])&&word(text[offset-1]))&&!(word(phrase.at(-1))&&word(text[end])))offsets.push(offset);
  offset=end;
 }
 return offsets;
}

// A review owns its own comparison. The editor, feedback cards and practice
// panes reuse the offsets without modifying the stored entry or rich HTML.
function journalReview({original,corrected,feedback}){
 feedback=feedback||'';
 let comparison;
 const fullDiff=()=>comparison??=journalDiff(original,corrected);
 const parse=feedback.split(/\n\s*\n/).flatMap(block=>{
  const [line,...notes]=block.trim().split('\n'),match=line.match(/^\[(필수 교정|표현 제안)\]\s*(.*?)\s*→\s*(.+)$/);
  if(!match)return [];
  const before=match[2].replace(/^["“]|["”]$/g,'').trim(),after=match[3].replace(/^["“]|["”]$/g,'').trim();
  if(!before||!after||before===after)return [];
  const matches=journalPhraseOffsets(original,before);
  if(!matches.length||!journalPhraseOffsets(corrected,after).length)return [];
  const changes=before===original&&after===corrected?fullDiff():journalDiff(before,after);
  const issue={before,after,changes,notes:notes.join('\n'),priority:match[1]==='필수 교정'};
  if(matches.length>1&&changes.removed.length){
   const {removed}=fullDiff();
   issue.occurrences=new Set();
   matches.forEach((offset,i)=>{
    if(removed.some(r=>r.start<offset+before.length&&r.end>offset))issue.occurrences.add(i);
   });
  }
  return [issue];
 });
 const required=parse.filter(x=>x.priority).slice(0,3),optional=parse.filter(x=>!x.priority);
 // The explanation that belongs to one correction: the shortest passage that covers it.
 const noteFor=({beforeStart,beforeEnd,afterStart,afterEnd})=>parse.filter(issue=>{
  const inside=(text,phrase,start,end)=>start>=0&&journalPhraseOffsets(text,phrase).some(at=>at<=start&&at+phrase.length>=end);
  return beforeStart<0?inside(corrected,issue.after,afterStart,afterEnd):inside(original,issue.before,beforeStart,beforeEnd);
 }).sort((x,y)=>x.before.length-y.before.length)[0];
 return {original,corrected,feedback,optional,issues:[...required,...optional],explained:parse,noteFor,get diff(){return fullDiff()}};
}

// The name a member's own journal pages show beside their photo.
function journalMemberName(){
 const me=typeof student==='undefined'?null:student;
 if(!me)return '';
 const english=typeof englishDisplayName==='function'?englishDisplayName(me.english_first_name,me.english_last_name,me.english_middle_initial):'';
 return me.nickname||english||me.public_id||'';
}
function journalMemberPhoto(node){
 const photo=node('span','','profile-avatar journal-member-photo');photo.setAttribute('aria-hidden','true');
 if(typeof paintMyAvatar==='function')paintMyAvatar(photo);
 return photo;
}
function journalSummary(node,items,month){
 const rows=items.filter(x=>x.day.startsWith(month));
 const days=new Set(rows.map(x=>x.day));
 const words=rows.reduce((n,x)=>n+(x.original.match(/[\p{L}\p{N}]+(?:['’][\p{L}\p{N}]+)*/gu)||[]).length,0);
 return node('p',month+'  ·  '+days.size+'일 작성  ·  '+rows.length+'편  ·  '+words.toLocaleString()+'단어','tiny');
}

// Hearts and comments use the same two drawings in both journals.
const journalReactionPaths={
 like:'M12 20S4 15.2 4 9.4A4.4 4.4 0 0 1 12 6.9a4.4 4.4 0 0 1 8 2.5C20 15.2 12 20 12 20Z',
 comment:'M20 11.5a7.5 7.5 0 0 1-8 7.4 8.6 8.6 0 0 1-3.3-.6L4.5 20l1.3-3.8A7.2 7.2 0 0 1 4 11.5C4 7.4 7.6 4 12 4s8 3.4 8 7.5Z'
};
function journalReactionIcon(path){
 const ns='http://www.w3.org/2000/svg',icon=document.createElementNS(ns,'svg'),shape=document.createElementNS(ns,'path');
 icon.setAttribute('viewBox','0 0 24 24');icon.setAttribute('aria-hidden','true');icon.setAttribute('focusable','false');
 shape.setAttribute('d',path);icon.append(shape);return icon;
}
// Favbread's own menu, as in a photo app: a floating bar of icons on a phone, a column with names on a computer.
// Followers live on the member's own page, so they need no button here.
function favbreadBar(active,open={}){
 const bar=make('nav','journal-feed-rail');bar.setAttribute('aria-label','Favbread 메뉴');
 const board=async()=>{if(!window.studioSevenBeatitudes)await ensureStudioScripts(null,true);window.studioSevenBeatitudes.openBoard()};
 const add=(key,label,path,run)=>{
  const item=button('','journal-feed-menu',open[key]||run),name=make('span','',label);item.dataset.feedMenu=key;
  item.setAttribute('aria-label',label);item.title=label;
  if(path)item.append(journalReactionIcon(path));else item.append(journalMemberPhoto((tag,text='',cls='')=>make(tag,cls,text)));
  if(key===active)item.setAttribute('aria-current','page');
  item.append(name);bar.append(item);return item
 };
 add('home','전체 일기','M3.5 11 12 3.8l8.5 7.2v8.2a1 1 0 0 1-1 1H15v-6H9v6H4.5a1 1 0 0 1-1-1Z',()=>board());
 // The gardens have their own place in the site's menu, so the bar holds journals and people only.
 add('journal','내 일기장','M12 6c-3-3-6-3-10-2v15c4-1 7-1 10 2 3-3 6-3 10-2V4c-4-1-7-1-10 2v15',()=>view('studentJournalPage',false,{journalPane:'archive'}));
 add('new','새 일기','M12 4v16M4 12h16',()=>view('studentJournalPage',false,{journalPane:'new'}));
 const messages=add('messages','메시지','M21 3 10 14M21 3l-7 18-4-7-7-4Z',()=>window.studioFriends?.openTab('messages'));messages.dataset.favbreadNews='';
 // My own page: my garden, followers and following. My journals have their own place above.
 add('me','내 프로필','',()=>window.studioFriends?.openProfile());
 bar.style.setProperty('--rail-items',bar.childElementCount);
 window.studioFriends?.showNews?.();
 return bar
}
// Short writing on a plain page is centered. On a paper or with stickers the card looks exactly like the editor.
function journalCardPage(page){
 page.classList.add('journal-card-page');
 const length=page.textContent.trim().length;
 const layout=page.dataset.journalLayout;
 page.classList.toggle('journal-as-written',!!layout&&layout!=='plain'||!!page.querySelector('[data-journal-placement],[data-journal-flow]'));
 page.classList.toggle('journal-page-long',length>420);
 page.classList.toggle('journal-page-brief',length<=130);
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
 el.replaceChildren(fragment);showJournalPhotoSets(el);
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
