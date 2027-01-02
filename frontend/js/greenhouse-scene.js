// How one greenhouse looks: its sky, room, pots and plants. The garden pages, stories and the
// light homepage draw the same picture. Everything a visitor needs is in the item the server sends.
// Sunrise and sunset drift with the season (about 7:45 and 17:20 in December, 5:15 and 19:50 in June).
function greenhouseSky(now=new Date()){
 const summer=Math.cos((now-new Date(now.getFullYear(),5,21))/864e5/365*2*Math.PI);
 const time=now.getHours()*60+now.getMinutes(),rise=388-75*summer,set=1115+75*summer;
 if(time<rise-40||time>=set+40)return 'night';
 return time<rise+40?'dawn':time<set-60?'day':'sunset';
}
let skyWeather='clear',skyChecked=0,skyAnswer;
const skyPaintings={dawn:2,day:4,cloudy:3,sunset:6,night:3};
// The usual sky is the first soft one, at any hour. 시간에 따라 is morning, afternoon or night by the viewer's
// clock; 오늘 날씨 follows the weather and the clock of Seoul, wherever the viewer is, and shows another painting each day; any other choice
// stays as the member left it. A place (place-sea) is a painting with a name.
function greenhouseBackground(choice='soft',now=new Date()){
 if(choice==='soft')return {sky:'soft',painting:1,weather:'clear'};
 // Korea keeps one time all year, nine hours ahead of UTC. Its weather belongs under its own sky and date.
 if(choice==='weather')now=new Date(now.getTime()+(now.getTimezoneOffset()+540)*60000);
 const hour=greenhouseSky(now);
 if(choice==='auto')return {sky:hour==='night'?'night':now.getHours()<12?'dawn':'day',painting:1,weather:'clear'};
 if(choice==='weather'){
  // A rainbow needs daylight; after dark the sky is simply clear again.
  const weather=skyWeather==='rainbow'&&hour==='night'?'clear':skyWeather,sky=weather!=='clear'&&hour!=='night'?weather:hour;
  const day=Math.round((new Date(now.getFullYear(),now.getMonth(),now.getDate())-new Date(now.getFullYear(),0,1))/864e5);
  return {sky,painting:day%(skyPaintings[sky]||1)+1,weather};
 }
 const [sky,n]=choice.split('-');
 return {sky,painting:sky==='place'?n:Number(n),weather:['cloudy','rain','rainbow'].includes(sky)?sky:'clear'};
}
const greenhouseArt=name=>'url(/static/garden/greenhouse-'+name+'.webp?v=3)';
// A matt white pot in a stone room, until the member chooses.
const greenhousePot='white',greenhouseRoom=look=>['oak','walnut'].includes(look?.room)?look.room:'stone';
// Background colours under the paintings, in the same order as the skies.
const skyPaper={
 day:['#ebefe6','#b3b9b6','#9db3bd','#bcbfb9'],dawn:['#f1e6e2','#b9cdc9'],
 sunset:['#c79a6c','#c0a67c','#b9a8a8','#a9a6b2','#a89a86','#c9a066'],
 cloudy:['#cccecb','#a39a8b','#93939d'],night:['#1f3868','#2a3a72','#28386f']
};
function greenhouseSkyPaper({sky,painting,weather}){
 if(sky==='night'&&weather!=='clear')return '#575e71';
 if(sky==='rain'||sky==='rainbow')return sky==='rain'?'#adb5b7':'#b9b4b8';
 return skyPaper[sky]?.[painting-1]||'#dfe5e6';
}
// Files keep their first names: the first dawn, the rain and the rainbow have no number.
const greenhouseSkyArt=({sky,painting,weather='clear'})=>sky==='night'&&weather!=='clear'?greenhouseArt('sky-overcast'):sky==='soft'?'linear-gradient(#bcd9ed,#e6f1f4 68%)':greenhouseArt('sky-'+(['rain','rainbow'].includes(sky)||sky==='dawn'&&painting===1?sky:sky+'-'+painting));
// Existing rooms remain the baseline; the custom floor is an independent, frame-free layer.
function greenhouseMaterials(card,look={},wide=true){
 const {bench,shelf,lamp}=look||{};
 const set=(key,value)=>value?card.style.setProperty(key,value):card.style.removeProperty(key);
 set('--scene',bench&&bench!=='room'?greenhouseArt('bench-'+bench+(wide?'-wide':'')):'');
 set('--garden-shelf',shelf&&shelf!=='none'?greenhouseArt(shelf==='oak'?'shelf':'shelf-'+shelf):'');
 set('--garden-lamp',lamp&&lamp!=='green'&&lamp!=='none'&&lamp!=='auto'?greenhouseArt('lamp-'+lamp):'');
 card.dataset.shelf=shelf||'none';card.dataset.lamp=lamp||'auto';
}
function glazedPlant(svg,glaze){
 return svg.replace(/(<g class="garden-pot">.*?<image )[^>]*\/>/s,'$1x="'+-glaze+'" y="0" width="5" height="1" href="/static/garden/greenhouse-pots.webp?v=5"/>');
}
function greenhousePaintings(card){
 let found=card.innerHTML;
 for(const part of [card,...card.querySelectorAll('.greenhouse-shelves,.greenhouse-shelves i,.greenhouse-lamp,#gardenArt,.garden-scene-lamp,.garden-scene-shelf')]){
  if(getComputedStyle(part).display==='none')continue;
  for(const layer of [null,'::before','::after']){
   const style=getComputedStyle(part,layer);
   if(style.display!=='none')found+=' '+style.backgroundImage+' '+(style.maskImage||style.webkitMaskImage||'');
  }
 }
 return found;
}
// One greenhouse per card, under the background its owner chose.
function greenhouseScene(item,reveal,defer=false){
 const box=make('div','garden-scene greenhouse-loading'),view=greenhouseBackground(item.look?.sky);
 box.dataset.room=greenhouseRoom(item.look);box.dataset.sky=view.sky;box.style.setProperty('--sky',greenhouseSkyArt(view));
 greenhouseMaterials(box,item.look);
 if(item.look?.shelf&&item.look.shelf!=='none')box.append(make('div','garden-scene-shelf'),make('div','garden-scene-shelf right'));
 if(item.look?.lamp!=='none'&&((item.look?.lamp&&item.look.lamp!=='auto')||view.sky==='night'))box.append(make('div','garden-scene-lamp'));
 const g=StudioGardenArt.growth('',item.phase,item.variety_offset||(item.new_seed?30:0),null,item.seed);
 box.setAttribute('role',item.pot_cycles?.length?'group':'img');
 box.setAttribute('aria-label',g.phase+(item.wilt?', 시들었어요':'')+(item.pots.length?', 다 키운 화분 '+item.pots.length+'개':''));
 const paint=()=>{
  const pot=(place,svg,growing)=>{
   const plant=make('div','garden-scene-pot'+(growing?' growing':''));plant.dataset.place=place;plant.innerHTML=svg;box.append(plant);return plant
  };
  for(const [index,p] of item.pots.entries()){
   const plant=pot(p.place,glazedPlant(StudioGardenArt.plant(3,57,p.slot,item.seed,'feed'+p.place),p.glaze)),cycle=item.pot_cycles?.[index];
   // Only the owner's own scene knows which plants these are, and opens the entries written meanwhile.
   if(!Number.isInteger(cycle)||typeof StudioFlow==='undefined')continue;
   plant.tabIndex=0;plant.setAttribute('role','button');plant.setAttribute('aria-label','다 키운 화분 '+(cycle+1)+' · 키우며 쓴 일기');
   plant.onclick=()=>void StudioFlow.plant(cycle);plant.onkeydown=event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();plant.onclick()}}
  }
  pot(item.growing_place,StudioGardenArt.plant(g.stage,g.n,g.cycle,item.seed,'feed',item.wilt,undefined,true,item.look?.pot||greenhousePot,item.watered),true);
  queueMicrotask(()=>reveal(box));
 };
 if(defer&&typeof IntersectionObserver==='function'){
  // Draw nearby cards first. Also finish the rest of this small batch
  // for fast jumps, keyboard navigation and full-page captures.
  let painted=false;
  const finish=()=>{
   if(painted)return;
   painted=true;clearTimeout(fallback);watch.disconnect();
   if(box.isConnected)paint();
  };
  const watch=new IntersectionObserver(entries=>{
   if(entries.some(entry=>entry.isIntersecting))finish();
  },{rootMargin:'420px 0px'});
  const fallback=setTimeout(finish,650);
  watch.observe(box);
 }else paint();
 return box;
}

