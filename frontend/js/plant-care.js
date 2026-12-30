// The member's own plant, in one place above content, learning and diaries. Reading a post gives it
// sunlight, studying gives water and a finished diary gives food (owner request, December 30, 2026).
// It reacts where it stands, never in a popup. One gift is enough to grow, and nothing is ever lost.
window.studioPlantCare=(()=>{
 const strip=document.getElementById('plantCare');
 if(!strip)return null;
 const $p=id=>document.getElementById(id),pages=new Set(['account','dailyBeatitudes','myLessons','studentJournalPage']);
 const order=['sun','water','food'],names={sun:'햇빛',water:'물',food:'양분'},objects={sun:'햇빛을',water:'물을',food:'양분을'};
 let owner='',shown=null,request=0,loaded=0;
 const eligible=()=>!!student&&!admin&&!student.guest_trial&&!local&&!config.review;
 const open={
  // On the content home, the newest post is the next step.
  sun:()=>currentStudioView==='account'?document.querySelector('#homePosts li a')?.click():view('account'),
  water:()=>{view('myLessons',false,{learningTab:'journey'});document.getElementById('todayLearning')?.scrollIntoView({block:'center'})},
  food:()=>view('studentJournalPage',false,{journalPane:'new'})
 };
 for(const mark of strip.querySelectorAll('[data-gift]'))mark.onclick=()=>open[mark.dataset.gift]();
 $p('plantCarePlant').onclick=()=>{view('myLessons',false,{learningTab:'journey'});document.getElementById('learningGarden')?.scrollIntoView({block:'center'})};
 $p('plantCareVisit').onclick=()=>view(config.gardenBrowsing?'neighborsPage':'favbreadPage');
 function says(d,given){
  if(given.length===3)return '오늘은 모두 받았어요';
  if(!given.length)return d.wilt?'목이 말라요. 하나만 주세요':'오늘은 무엇부터 줄까요?';
  return given.map(gift=>given.length>1&&gift!==given.at(-1)?names[gift]+'과':objects[gift]).join(' ')+' 받았어요';
 }
 function react(gift,full){
  strip.classList.remove('plant-fed');void strip.offsetWidth;
  strip.dataset.fed=gift;strip.classList.add('plant-fed');
  strip.classList.toggle('plant-full',full);
 }
 strip.addEventListener('animationend',event=>{if(event.target===strip)strip.classList.remove('plant-fed')});
 function paint(d){
  const id=qaIdentity();
  if(!eligible()||!id.startsWith('student:')||!d?.gifts)return;
  const g=StudioGardenArt.growth(d.level,d.growth_points,d.master_count,d.locked_level,id,d.variety_order),plant=$p('plantCarePlant');
  plant.innerHTML=StudioGardenArt.plant(g.stage,g.n,g.cycle,id,'care',d.wilt,d.variety_order,true,d.look?.pot||greenhousePot);
  plant.setAttribute('aria-label','내 Greenhouse 보기');plant.title='내 Greenhouse 보기';
  const given=order.filter(gift=>d.gifts[gift]);
  for(const mark of strip.querySelectorAll('[data-gift]')){
   const gift=mark.dataset.gift,on=!!d.gifts[gift];
   mark.classList.toggle('given',on);
   mark.setAttribute('aria-label',names[gift]+(on?' · 오늘 받았어요':' · 아직이에요')+' · '+mark.querySelector('small').textContent);
  }
  const words=says(d,given);
  if($p('plantCareState').textContent!==words)$p('plantCareState').textContent=words;
  const visitors=$p('plantCareVisitors');
  visitors.hidden=!d.visitors;visitors.textContent=d.visitors?'오늘 '+d.visitors+'명이 물을 주고 갔어요':'';
  const fresh=owner===id&&shown?given.filter(gift=>!shown[gift]):[];
  owner=id;shown=d.gifts;loaded=Date.now();strip.hidden=false;
  if(fresh.length)react(fresh.at(-1),given.length===3);
  else strip.classList.toggle('plant-full',given.length===3);
 }
 // The pages work without the plant, so a failed request only leaves the strip as it was.
 async function refresh(){
  const id=qaIdentity(),turn=++request;
  if(!eligible()){strip.hidden=true;shown=null;owner='';return}
  if(owner&&owner!==id){strip.hidden=true;shown=null}
  try{const d=await learningApi('garden');if(turn===request&&id===qaIdentity())paint(d)}catch{}
 }
 return {
  paint,refresh,
  visit(id){
   if(!eligible()){strip.hidden=true;return}
   // My Learning loads the same data for its Greenhouse and paints both.
   if(pages.has(id)&&id!=='myLessons'&&(owner!==qaIdentity()||Date.now()-loaded>60000))return refresh();
  },
  // A post counts once it has been open for a few seconds and its end was on screen.
  reading(post,end){
   if(!eligible()||!post?.published||!end||!('IntersectionObserver' in window))return;
   const id=qaIdentity(),since=Date.now();let timer=0;
   const watch=new IntersectionObserver(entries=>{
    if(!entries.some(entry=>entry.isIntersecting))return;
    watch.disconnect();
    timer=setTimeout(async()=>{
     if(!end.isConnected||id!==qaIdentity()||document.hidden)return;
     try{const d=await learningApi('garden',{post:post.id});if(id===qaIdentity())paint(d)}catch{}
    },Math.max(0,5000-(Date.now()-since)));
   });
   watch.observe(end);
  }
 };
})();
