// Real Greenhouses and diaries that members opened to everyone, on the homepage: in the dropdown of the
// Content section, and as the visitor's Learning section (owner request, December 30, 2026: no examples
// and no sample student). The server decides what is public and never sends a visitor the gardener's name.
window.studioHomeGardens=(()=>{
 const byId=id=>document.getElementById(id);
 let started=false,turn=0;
 async function ask(path,data){
  const response=await fetch('/api/'+path,{credentials:'same-origin',cache:'no-store',...(data?{method:'POST',
   headers:{'Content-Type':'application/json','X-Booking-Request':'1'},body:JSON.stringify(data)}:{})});
  if(!response.ok)throw Error('Homepage list unavailable');
  return response.json();
 }
 async function reveal(box){
  await new Promise(requestAnimationFrame);
  await Promise.race([StudioGardenArt.ready(greenhousePaintings(box)),new Promise(done=>setTimeout(done,10000))]);
  box.classList.remove('greenhouse-loading');
 }
 function diary(row){
  const item=make('li'),link=make('a'),text=String(row.corrected||'').replace(/\s+/g,' ').trim();
  link.href='/?page=board&post='+encodeURIComponent(row.post_key);
  link.append(make('b','',row.topic_title||text.slice(0,40)),make('span','',text.slice(0,140)));
  item.append(link);return item;
 }
 const lists={
  treedays:async()=>(await ask('friends',{action:'feed',seed:Math.floor(Math.random()*4294967296)})).items.slice(0,6).map(item=>{
   const row=make('li');row.append(greenhouseScene(item,reveal));return row;
  }),
  favbread:async()=>(await ask('diary/community')).items.filter(row=>row.post_key&&row.corrected).slice(0,6).map(diary)
 };
 async function fill(kind,host,status,current=()=>true){
  let rows=[],words='아직 공개된 글이 없어요.';
  try{rows=await lists[kind]()}catch{words='불러오지 못했어요. 잠시 후 다시 열어 주세요.'}
  if(!current())return;
  host.className=kind==='treedays'?'home-gardens':'home-diaries';
  host.replaceChildren(...rows);host.hidden=!rows.length;status.textContent=words;status.hidden=!!rows.length;
 }
 return {
  show(){window.studioHomePractice?.show();if(!started&&byId('homeGardenList')){started=true;void fill('treedays',byId('homeGardenList'),byId('homeGardenStatus'))}},
  choose(kind){
   const mine=++turn,other=byId('homeOther'),status=byId('homeOtherStatus');
   byId('homePosts').hidden=kind!=='toofish';other.hidden=status.hidden=true;other.replaceChildren();
   if(kind!=='toofish')return fill(kind,other,status,()=>mine===turn);
  }
 };
})();
