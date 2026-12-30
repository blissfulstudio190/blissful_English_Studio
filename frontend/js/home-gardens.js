// Learning on the homepage for a visitor: real Greenhouses and diaries that members opened to everyone
// (owner request, December 30, 2026: no examples and no sample student). The server decides what is
// public and never sends a visitor the gardener's name.
window.studioHomeGardens=(()=>{
 const gardens=document.getElementById('homeGardenList'),diaries=document.getElementById('homeDiaryList');
 let started=false;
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
 // A list that is empty or cannot load leaves its part out instead of an empty frame.
 async function fill(host,load){
  try{const rows=await load();host.replaceChildren(...rows);host.closest('.home-real').hidden=!rows.length}
  catch{host.closest('.home-real').hidden=true}
 }
 function diary(row){
  const item=make('li'),link=make('a'),text=String(row.corrected||'').replace(/\s+/g,' ').trim();
  link.href='/?page=board&post='+encodeURIComponent(row.post_key);
  link.append(make('b','',row.topic_title||text.slice(0,40)),make('span','',text.slice(0,140)));
  item.append(link);return item;
 }
 return {show(){
  if(started||!gardens)return;started=true;
  void Promise.all([fill(gardens,async()=>(await ask('friends',{action:'feed',seed:Math.floor(Math.random()*4294967296)})).items.slice(0,6).map(item=>{
   const row=make('li');row.append(greenhouseScene(item,reveal));return row;
  })),fill(diaries,async()=>(await ask('diary/community')).items.filter(row=>row.post_key&&row.corrected).slice(0,6).map(diary))]).then(()=>{
   document.getElementById('homeRealEmpty').hidden=[gardens,diaries].some(host=>host.childElementCount);
  });
 }};
})();
