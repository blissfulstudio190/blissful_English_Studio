// The journal behind a Greenhouse, under its picture: the page as its writer decorated it, a few lines long,
// stopped at a verb so the rest is worth opening. An entry without decoration is simply its words.
function gardenJournal(d,rpc,link,active){
 if(!d.journal?.preview)return null;
 const lang=text=>/[가-힣]/.test(text)?'ko':'en',words=(tag,cls,text)=>{const el=make(tag,cls,text);el.lang=lang(text);return el};
 const box=make('section','garden-journal'),page=button('','garden-page',()=>void open()),full=make('div','garden-page-full'),said=make('p','tiny');
 let entry=null,read=null,busy=false,shown=0;
 box.setAttribute('aria-label',(d.name?d.name+'의 ':'')+'일기');said.setAttribute('role','status');full.hidden=true;
 page.setAttribute('aria-expanded','false');page.setAttribute('aria-label',(d.name?d.name+'의 ':'')+'일기 이어 읽기');
 const letters=text=>text.replace(/\s/g,'').length;
 async function decorated(){
  if(entry)return entry;
  if(!window.studioSevenBeatitudes)await ensureStudioScripts(null,true);
  const r=await studioJsonRequest('diary/community?page=1&post='+d.journal.post,undefined,undefined,{noStore:true});
  return entry=r.items[0]
 }
 function render(item){
  const host=make('div');StudioJournalEditor.renderSharedEntry(host,item);
  return host.querySelector('.journal-shared-text')
 }
 // Keep the paper, stickers and pictures, and only the words between the two places the server chose.
 function cut(reading,{start,end,size}){
  if(letters(reading.textContent)!==size)return false;
  const walk=document.createTreeWalker(reading,NodeFilter.SHOW_TEXT),nodes=[];let count=0,last=null;
  while(walk.nextNode())nodes.push(walk.currentNode);
  for(const text of nodes){
   let kept='';
   for(const letter of text.data){
    if(/\s/.test(letter)){if(count>start&&count<end)kept+=letter;continue}
    if(count>=start&&count<end)kept+=letter;
    count++
   }
   text.data=kept;if(kept.trim())last=text
  }
  if(!last)return false;
  last.data=last.data.trimEnd()+'…';
  // Lines that are now empty would leave gaps between the last words and the edge of the page.
  for(const el of [...reading.querySelectorAll('p,div,span,li,ul,ol,h1,h2,h3,h4,blockquote')].reverse())
   if(!el.textContent.trim()&&!el.matches('[data-journal-sticker]')&&!el.querySelector('img,[data-journal-sticker]'))el.remove();
  for(const gap of reading.querySelectorAll('br'))if(last.compareDocumentPosition(gap)&Node.DOCUMENT_POSITION_FOLLOWING)gap.remove();
  // One picture is enough to make someone curious.
  [...reading.querySelectorAll('img')].slice(1).forEach(img=>img.remove());
  return true
 }
 function paint(reading=null){
  const {title,preview}=d.journal,sheet=make('span','garden-page-sheet');
  if(title)sheet.append(words('strong','garden-page-title',title));
  sheet.append(reading||words('span','garden-page-text',preview.text));
  page.classList.toggle('decorated',!!reading);page.replaceChildren(sheet,make('span','garden-page-more','이어 읽기'))
 }
 async function decorate(){
  const id=++shown;
  try{
   const item=await decorated();if(!active()||id!==shown||!item)return;
   const reading=render(item);if(cut(reading,d.journal.preview))paint(reading)
  }catch{}// The words are already there.
 }
 async function choose(text){
  if(busy)return;busy=true;
  try{
   const r=await rpc('line',{code:d.code,line:text});if(!active())return;
   read=r;d.journal.preview=r.preview;paint();if(d.journal.decorated)void decorate();fill()
  }catch(e){if(active())setStudioNotice(said,e.message,'error')}finally{busy=false}
 }
 function fill(){
  const date=make('small','',Number(d.journal.day.slice(5,7))+'월 '+Number(d.journal.day.slice(8,10))+'일 일기'),foot=make('div','garden-page-foot');
  const picking=full.querySelector('.garden-lines')?.open;
  full.replaceChildren(date);
  if(read.title)full.append(words('strong','garden-page-title',read.title));
  full.append(entry?render(entry):words('p','garden-page-text',read.text));
  foot.append(button('접기','link',close),link());full.append(foot);
  if(read.lines?.length>1){
   const pick=make('details','garden-lines'),list=make('div');pick.open=!!picking;
   list.append(...read.lines.map(x=>{const b=button(x.hook,'garden-line-choice',()=>void choose(x.text));b.lang=lang(x.hook);b.setAttribute('aria-pressed',String(x.text===read.line));return b}));
   pick.append(make('summary','','미리보기를 멈출 문장 고르기'),list);full.append(pick)
  }
 }
 function show(on){full.hidden=!on;page.hidden=on;page.setAttribute('aria-expanded',String(on))}
 function close(){show(false);page.focus({preventScroll:true});box.scrollIntoView({block:'nearest'})}
 async function open(){
  if(busy)return;busy=true;setStudioNotice(said);
  try{
   if(!read)read=await rpc('read',{code:d.code});
   if(d.journal.decorated)await decorated();
   if(!active())return;
   fill();show(true);full.querySelector('button').focus({preventScroll:true})
  }catch(e){if(active())setStudioNotice(said,e.message,'error')}finally{busy=false}
 }
 paint();box.append(page,full,said);
 // The decorated page is fetched only when its garden is about to be seen.
 if(d.journal.decorated&&typeof IntersectionObserver==='function'){
  const near=new IntersectionObserver(entries=>{if(entries.some(e=>e.isIntersecting)){near.disconnect();void decorate()}},{rootMargin:'500px 0px'});
  near.observe(box)
 }
 return box
}
