const inlineStudyObserver=new MutationObserver(records=>{if(records.some(r=>[...r.removedNodes].some(n=>n.nodeType===1)))disposeInlineStudy()});inlineStudyObserver.observe(document.body,{childList:true,subtree:true});

let gardenOwner='',gardenOrder,gardenRequest=0,gardenSeenMaster=null;
const gardenBatchSize=6;

function gardenMeaning(plant){
 const meaning=make('span','garden-meaning');
 for(const [lang,text] of [['en',plant.meaning],['ko',plant.koMeaning]]){
  const sentence=make('span','',text);
  sentence.lang=lang;
  meaning.append(sentence);
 }
 return meaning;
}
function gardenLabel(plant,id){
 const box=make('div','garden-label'),meaning=gardenMeaning(plant);
 box.lang='en';
 meaning.id=id;
 meaning.hidden=true;
 const name=make('label','garden-name',plant.name);
 name.htmlFor=id+'Plant';
 const latin=make('span','garden-latin',plant.latin);
 latin.lang='la';
 box.append(name,latin,meaning);
 return box;
}
// The illustration and its name activate a single native control. A collected
// flower and its mature form share the same English / Korean disclosure.
// A tap lets one breeze through the leaves and flowers.
function breezeOnTouch(picture){
 // A touch press can end before a hover animation is painted.
 picture.onpointerup=event=>{
  if(event.pointerType==='touch'&&!matchMedia('(prefers-reduced-motion: reduce)').matches){
   picture.classList.add('garden-sway');
  }
 };
 picture.onanimationend=picture.onanimationcancel=event=>{
  if(event.animationName!=='garden-breeze'||!picture.classList.contains('garden-sway'))return;
  // Leaves and flowers finish one after another, and blurring a focused flower can deliver
  // animationcancel after the next touch. Clear the touch state only when all of them rest.
  if(picture.getAnimations({subtree:true}).some(a=>a.animationName===event.animationName&&a.playState==='running'))return;
  picture.classList.remove('garden-sway');
 };
}
function gardenPicture(host,svg,label,description,mature=false){
 host.classList.add('garden-picture');
 const meaning=label?.querySelector('.garden-meaning');
 const tag=meaning?'button':'div';
 let picture=host.firstElementChild;
 if(picture?.localName!==tag){
  picture=meaning?button('','garden-illustration'):make('div','garden-illustration');
  breezeOnTouch(picture);
  host.replaceChildren(picture);
 }
 picture.innerHTML=svg;
 if(!meaning){
  picture.setAttribute('role','img');
  picture.setAttribute('aria-label',description);
  return;
 }
 picture.id=meaning.id+(mature?'Mature':'Plant');
 picture.setAttribute('aria-controls',meaning.id);
 picture.setAttribute('aria-expanded',String(!meaning.hidden));
 picture.title=description+' · Flower meaning / 꽃말';
 picture.setAttribute('aria-label',picture.title);
 picture.onclick=()=>{
  meaning.hidden=!meaning.hidden;
  for(const control of host.parentElement.querySelectorAll('button.garden-illustration')){
   if(control.getAttribute('aria-controls')===meaning.id)control.setAttribute('aria-expanded',String(!meaning.hidden));
  }
 };
}
function gardenCounts({counts={}}){
 const entries=practiceMetrics(counts,0);
 if(counts.homework)entries.push(['Homework',counts.homework]);
 return entries.map(([title,value])=>title+' '+value).join(' · ');
}
function gardenView(d,owner,scope){
 const g=StudioGardenArt.growth(d.level,d.growth_points,d.master_count,d.locked_level,owner,d.variety_order);
 const art=StudioGardenArt.plant(g.stage,g.n,g.cycle,owner,scope,d.wilt,d.variety_order,true,d.look?.pot||greenhousePot);
 // Keep an open meaning when refreshing the current plant in place.
 function show(host,meaningId,currentLabel){
  const label=g.bloomed?(currentLabel||gardenLabel(g.plant,meaningId)):null;
  gardenPicture(host,art,label,label?g.plant.name+' · '+g.phase:g.phase);
  return label;
 }
 return {g,show};
}
function gardenLeaves(g,live=false){
 const row=make('div','garden-leaves');
 const filled=g.leaves.filter(fill=>fill===1).length;
 row.setAttribute('role','img');
 row.setAttribute('aria-label',g.phase+' · '+filled+' of '+g.leaves.length+' '+({sprouting:'sprouting stages',bud:'petals',bloom:'buds',pod:'seed stages',water:'water drops','fruit-forming':'fruit formation stages','fruit-ripening':'fruit ripening stages',leaf:'leaves'}[g.marker])+' filled');
 row.innerHTML=StudioGardenArt.meter(g,live);
 return row;
}
// Teachers only: a student's own card never names the level.
function gardenLevel(g){
 const level=g.level&&g.level!=='unassessed'?g.level:'';
 return [level,g.lockedLevel?g.lockedLevel+' required':''].filter(Boolean).join(' · ');
}
function gardenSpecimen(owner,cycle){
 const v=StudioGardenArt.variety(owner,cycle,gardenOrder);
 const item=make('div','garden-specimen'),pair=make('div','garden-pair');
 const label=gardenLabel(v,'gardenMeaning'+cycle);
 for(const ripe of [false,true]){
  const view=make('div'),phase=ripe?(v.fruit?' in fruit':' in seed'):' in bloom';
  const svg=StudioGardenArt.plant(ripe?4:3,ripe?99:57,cycle,owner,(ripe?'ripe':'bloom')+cycle,0,gardenOrder);
  gardenPicture(view,svg,label,v.name+phase,ripe);
  pair.append(view);
 }
 item.append(pair,label);
 return item;
}
function addGardenBatch(){
 if(gardenOwner!==qaIdentity()||!gardenSeenMaster)return;
 const list=$('#gardenList');
 let next=gardenSeenMaster-list.childElementCount-1;
 for(let i=0;i<gardenBatchSize&&next>=0;i++,next--)list.append(gardenSpecimen(gardenOwner,next));
 $('#gardenMore').hidden=next<0;
}
function setGardenOpen(open){
 $('#gardenCollection').hidden=!open;
 $('#gardenToggle').setAttribute('aria-expanded',String(open));
 if(open&&!$('#gardenList').childElementCount)addGardenBatch();
}
$('#gardenToggle').onclick=()=>setGardenOpen($('#gardenCollection').hidden);
$('#gardenMore').onclick=()=>{
 const first=$('#gardenList').childElementCount;
 addGardenBatch();
 $('#gardenList').children[first]?.querySelector('button')?.focus();
};
// Animate each gain once, from the amount last shown on this device to the new amount.
// A gain earned elsewhere waits, at its previous amount, until the meter is on screen.
const gardenMotion=(()=>{
 const host=$('#gardenArt'),meter=$('#gardenProgress'),reduced=matchMedia('(prefers-reduced-motion: reduce)');
 let shown=null,latest=null,steps=[],run=0,running=false,visible=false;
 const observer=typeof IntersectionObserver==='function'?new IntersectionObserver(entries=>{
  visible=entries.at(-1).isIntersecting;
  play();
 },{threshold:.6}):null;
 const key=()=>'blissful-garden-shown:'+gardenOwner;
 function lastShown(){
  let stored=null;
  try{stored=localStorage.getItem(key())}catch{}
  // Another tab may already have played this gain.
  return /^\d{1,9}$/.test(stored??'')?Math.max(Number(stored),shown??0):shown;
 }
 function remember(){
  shown=latest.total;
  if(!window.studioStudentPreview)try{localStorage.setItem(key(),String(shown))}catch{}
 }
 function drawMeter(g,live){
  $('#gardenStage').textContent=g.goal;
  meter.replaceChildren(gardenLeaves(g,live));
 }
 // A finished plant is taller than the new seed below it. Keep its space until it has faded.
 function keepRoom(){
  const tallest=Math.max(0,...Array.from(host.querySelectorAll('.garden-before'),layer=>layer.offsetHeight));
  const room=tallest-(host.firstElementChild?.offsetHeight||0);
  host.style.paddingTop=room>0?room+'px':'';
 }
 // The current plant is already in place. Earlier plants lie over it and fade away.
 function growPlant(state,wilt){
  const before=[...host.querySelectorAll('.garden-before')];
  if(state){
   const layer=make('div','garden-before');
   layer.setAttribute('aria-hidden','true');
   layer.innerHTML=StudioGardenArt.plant(state.stage,state.n,state.cycle,gardenOwner,'before',wilt,gardenOrder,true,gardenLook.pot||greenhousePot);
   if(before.length)before[0].before(layer);else host.append(layer);
  }
  keepRoom();
  host.classList.toggle('garden-growing',!!state);
  if(before.length)host.classList.add('garden-rise');
  for(const layer of before)layer.animate({opacity:[1,0]},{duration:600,easing:'ease-in-out',fill:'forwards'}).onfinish=()=>{layer.remove();keepRoom()};
 }
 function stop(){
  run++;running=false;steps=[];visible=false;
  observer?.disconnect();
  host.style.paddingTop='';
  host.classList.remove('garden-growing','garden-rise');
  for(const layer of host.querySelectorAll('.garden-before'))layer.remove();
 }
 function settle(){
  stop();
  drawMeter(latest.g);
  remember();
 }
 const stateAt=step=>StudioGardenArt.growth('',step.n,step.cycle,null,gardenOwner,gardenOrder);
 function hold(){
  drawMeter(stateAt(steps[0]),true);
  growPlant(stateAt(steps[0]),latest.wilt);
  observer.observe(meter);
 }
 const beat=(id,ms,draw)=>new Promise(done=>{
  let start;
  const tick=now=>{
   if(id!==run)return;
   start??=now;
   const part=reduced.matches?1:Math.min(1,(now-start)/ms);
   draw?.(part);
   if(part<1)requestAnimationFrame(tick);else done();
  };
  requestAnimationFrame(tick);
 });
 function fill(units){
  meter.querySelectorAll('.garden-fill').forEach((layer,i)=>{
   const amount=Math.max(0,Math.min(1,units-i));
   if(amount===1&&Number(layer.getAttribute('width'))<30)layer.parentNode.classList.add('garden-step-filled');
   layer.setAttribute('width',amount*30);
  });
 }
 async function play(){
  if(running||!steps.length||!visible||document.hidden||$('#learningGarden').classList.contains('greenhouse-loading')||document.querySelector('dialog[open]')||gardenOwner!==qaIdentity())return;
  if(reduced.matches){settle();return}
  const id=run,wilt=latest.wilt,goalTime=520;
  running=true;
  // Count the gain as shown before it moves, so an interrupted motion never repeats.
  remember();
  const times=steps.map(step=>step.end===step.start?1:Math.min(1400,450+420*(step.end-step.start)));
  const total=times.reduce((sum,ms,i)=>sum+ms+(steps[i].complete?goalTime:0),0),pace=Math.min(1,3000/total);
  for(const [i,step] of steps.entries()){
   if(i)drawMeter(stateAt(step),true);
   if(!step.complete)growPlant(null);
   await beat(id,times[i]*pace,part=>fill(step.start+(step.end-step.start)*(1-(1-part)**2)));
   if(step.complete){
    meter.querySelector('[data-garden-target]').classList.add('garden-goal-met');
    growPlant(steps[i+1]&&stateAt(steps[i+1]),wilt);
    await beat(id,goalTime*pace);
   }
  }
  await beat(id,650);
  // More progress can arrive while this gain is moving.
  running=false;
  show(latest);
 }
 function show(next){
  latest=next;
  if(running){
   if(!host.querySelector('.garden-before'))host.classList.remove('garden-growing');
   return;
  }
  const from=lastShown();
  stop();
  steps=from===null||reduced.matches||!observer?[]:StudioGardenArt.gain(from,latest.total,gardenOwner,gardenOrder);
  if(steps.length)hold();else settle();
 }
 document.addEventListener('visibilitychange',play);
 document.addEventListener('close',play,true);
 return {
  show:(g,wilt)=>show({g,wilt,total:g.cycle*100+g.n}),
  play,
  reset(){stop();shown=latest=null}
 };
})();
function resetGarden(owner=''){
 gardenMotion.reset();
 gardenOwner=owner;
 gardenOrder=undefined;
 gardenSeenMaster=null;
 gardenLayouts={};
 gardenLook={};
 gardenDecorate.open(false);$('#gardenSettings').hidden=true;
 $('#greenhousePlants').replaceChildren();
 delete $('#greenhousePlants').dataset.key;
 $('#learningGarden').classList.toggle('hidden',!owner);
 for(const sel of ['gardenArt','gardenStage','gardenProgress','gardenSeeds','gardenHomework','gardenBloom','gardenList','gardenSource']){
  $('#'+sel).replaceChildren();
 }
 $('#gardenMasterMessage').hidden=$('#gardenToggle').hidden=$('#gardenSeeds').hidden=true;
 setGardenOpen(false);
}
// Ripe seeds: offer up to three species this garden has not grown and plant the chosen one next.
// The species stays a surprise until it blooms, so only a silhouette is shown.
function paintGardenSeeds(seeds){
 const host=$('#gardenSeeds');
 host.hidden=!seeds?.offers?.length;
 if(host.hidden){host.replaceChildren();return}
 const title=make('div','garden-seed-title','Choose a seed to plant'),row=make('div','garden-seed-choices'),status=make('p','tiny');
 status.setAttribute('role','status');status.hidden=true;
 for(const [i,seed] of seeds.offers.entries()){
  const v=StudioGardenArt.variety(gardenOwner,0,[seed]);
  const b=button('','secondary',async()=>{
   if(b.getAttribute('aria-pressed')==='true')return;
   const id=qaIdentity(),all=row.querySelectorAll('button');
   all.forEach(x=>x.disabled=true);status.hidden=true;
   try{
    const d=await learningApi('garden',{seed,cycle:seeds.cycle});
    if(id!==qaIdentity()||id!==gardenOwner)return;
    gardenRequest++;
    paintGarden(d);
    host.querySelector('[aria-pressed=true]')?.focus({preventScroll:true});
   }catch(err){
    if(id!==qaIdentity())return;
    status.textContent=err.message;status.hidden=false;
    all.forEach(x=>x.disabled=false);
   }
  });
  b.innerHTML=StudioGardenArt.seed(v);
  b.setAttribute('aria-label','Mystery seed '+(i+1));
  b.setAttribute('aria-pressed',String(seed===seeds.chosen));
  row.append(b);
 }
 host.replaceChildren(title,row,status);
}
// The greenhouse starts empty. Place 0 is the middle of the bench, 1-4 its sides and 5-8 the shelves.
// The student can move any pot. The list under the arrow still holds every plant once the places are full.
// Two dashboard columns are still narrow on a tablet, so it uses the phone places.
const greenhousePhone=matchMedia('(max-width:1039.98px)');
const plantTone=(index,cycle)=>(.8+((index*7+cycle*3)%10)*.055).toFixed(2);
const growingPot=-1;
let gardenLayouts={},gardenLayoutSave=Promise.resolve();
const greenhouseView=()=>greenhousePhone.matches?'phone':'wide';
// The growing pot is larger, so it stays on the inner bench.
const potFits=(pot,place)=>pot!==growingPot||place<3;
function greenhousePlaces(count){
 const size=greenhousePhone.matches?5:9,saved=gardenLayouts[greenhouseView()];
 const recent=Array.from({length:Math.min(count,size-1)},(_,i)=>count-1-i);
 const places=Array(size).fill(null);
 if(Array.isArray(saved))saved.slice(0,size).forEach((pot,place)=>{if((pot===growingPot||recent.includes(pot))&&potFits(pot,place)&&!places.includes(pot))places[place]=pot});
 if(!places.includes(growingPot))places[places[0]===null?0:places.findIndex((pot,place)=>pot===null&&place<3)]=growingPot;
 for(const cycle of recent.reverse()){
  if(places.includes(cycle))continue;
  const usual=cycle%(size-1)+1;
  places[places[usual]===null?usual:places.indexOf(null)]=cycle;
 }
 return places;
}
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
// stays as the member left it.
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
 return {sky,painting:Number(n),weather:['cloudy','rain','rainbow'].includes(sky)?sky:'clear'};
}
const greenhouseArt=name=>'url(/static/garden/greenhouse-'+name+'.webp?v=3)';
// A matt white pot in a stone room, until the member chooses.
const greenhousePot='white',greenhouseRoom=look=>['oak','walnut'].includes(look?.room)?look.room:'stone';
// Files keep their first names: the first dawn, the rain and the rainbow have no number.
const greenhouseSkyArt=({sky,painting})=>sky==='soft'?'linear-gradient(#bcd9ed,#e6f1f4 68%)':greenhouseArt('sky-'+(['rain','rainbow'].includes(sky)||sky==='dawn'&&painting===1?sky:sky+'-'+painting));
let gardenLook={},gardenLookSave=Promise.resolve();
// Until the member picks a background, the sky suits what they last shared.
let writingSky='soft';
const paintSky=()=>{
 const card=$('#learningGarden'),view=greenhouseBackground((gardenLook.sky||'writing')==='writing'?writingSky:gardenLook.sky);
 card.dataset.room=greenhouseRoom(gardenLook);card.dataset.sky=view.sky;card.dataset.weather=view.weather;card.dataset.painting=view.painting;
 if(gardenLook.sky!=='weather'||!gardenOwner||Date.now()-skyChecked<1800000)return;
 // The server answers for the studio's own area; the student's location is never asked for.
 skyChecked=Date.now();
 skyAnswer=learningApi('sky').then(r=>{skyWeather=['cloudy','rain','rainbow'].includes(r.weather)?r.weather:'clear';paintSky()}).catch(()=>{});
};
// The choices open under the garden, so each one shows on the real thing at once.
const gardenDecorate=(()=>{
 const panel=$('#gardenDecorate'),usual={room:'stone',pot:greenhousePot,sky:'writing'},names={room:'공간',pot:'화분',sky:'배경'};
 let looks;
 const chosen=part=>gardenLook[part]||usual[part];
 function say(){
  for(const b of panel.querySelectorAll('.garden-choice'))b.setAttribute('aria-pressed',String(b.dataset.key===chosen(b.dataset.part)));
 }
 function paint(part){
  if(part!=='pot')return paintSky();
  StudioGardenArt.repot($('#gardenArt'),gardenLook.pot||greenhousePot);
 }
 function choose(part,key){
  if(key===chosen(part))return;
  const owner=gardenOwner,before=gardenLook[part];
  gardenLook={...gardenLook,[part]:key};paint(part);say();
  gardenLookSave=gardenLookSave.then(async()=>{
   if(owner!==gardenOwner)return;
   try{await learningApi('garden',{look:{[part]:key}})}
   catch(e){
    if(owner!==gardenOwner)return;
    if(gardenLook[part]===key){gardenLook={...gardenLook,[part]:before};paint(part);say()}
    studioToast(e.message)
   }
  });
 }
 function choice(part,[key,label],i,all){
  const b=button('','garden-choice garden-choice-'+part,()=>choose(part,key)),picture=make('span','garden-choice-picture');
  b.dataset.part=part;b.dataset.key=key;b.setAttribute('aria-label',names[part]+' '+label);
  picture.style.backgroundImage=part==='pot'?'url('+StudioGardenArt.potSheet+')':'url(/static/garden/greenhouse-pick-'+part+'.webp?v=6)';
  picture.style.backgroundSize=all.length*100+'% auto';picture.style.backgroundPositionX=i/(all.length-1)*100+'%';
  b.append(picture,make('span','garden-choice-name',label));
  return b
 }
 function open(on){
  if(on&&!looks){
   looks=JSON.parse($('#greenhouseLook').textContent);
   const skies=looks.sky.map((sky,i,all)=>choice('sky',sky,i,all)),changing=b=>['auto','weather','writing'].includes(b.dataset.key);
   $('#gardenRoomChoices').append(...looks.room.map((room,i,all)=>choice('room',room,i,all)));
   $('#gardenPotChoices').append(...looks.pot.map((pot,i,all)=>choice('pot',pot,i,all)));
   $('#gardenAutoChoices').append(...skies.filter(changing));
   $('#gardenSkyChoices').append(...skies.filter(b=>!changing(b)))
  }
  panel.hidden=!on;
  if(on)$('#gardenSettings').hidden=true;
  const card=$('#learningGarden');
  card.classList.toggle('garden-decorating',on);
  // The card stops just under the site's own fixed header.
  if(on)card.style.setProperty('--garden-pin',Math.max(0,...[...document.querySelectorAll('header,nav')].filter(e=>/sticky|fixed/.test(getComputedStyle(e).position)&&e.getBoundingClientRect().top<=1).map(e=>e.offsetHeight))+4+'px');
  if(on)say();
  $('#learningGarden .garden-decorate')?.setAttribute('aria-expanded',String(on));
 }
 $('#gardenDecorateClose').onclick=()=>{open(false);toCard();$('#learningGarden .garden-settings')?.focus({preventScroll:true})};
 // The card's top edge just under the site header, both when choosing begins and when it ends.
 function toCard(){
  const card=$('#learningGarden'),away=card.getBoundingClientRect().top-(parseFloat(card.style.getPropertyValue('--garden-pin'))||0);
  if(!panel.hidden||away<0)scrollBy({top:away,behavior:'instant'})
 }
 function toggle(){
  open(panel.hidden);
  if(panel.hidden)return;
  // Where the card stays in view, the choices begin right under it. Elsewhere they only need to be on screen.
  const card=$('#learningGarden');
  if(getComputedStyle(card).position==='sticky')toCard();
  else panel.scrollIntoView({block:'nearest'});
 }
 return {open,toggle,shown:()=>!panel.hidden};
})();
setInterval(()=>{if(!document.hidden)paintSky()},300000);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)paintSky()});
function paintGreenhouse(count){
 const host=$('#greenhousePlants');
 if(!host)return;
 paintSky();
 const places=greenhousePlaces(count);
 $('#gardenArt').dataset.place=places.indexOf(growingPot);
 $('#gardenArt').style.setProperty('--tone',plantTone(StudioGardenArt.variety(gardenOwner,count,gardenOrder).index,count));
 const key=[gardenOwner,count,...places,...(gardenOrder||[])].join();
 if(host.dataset.key===key)return;
 host.dataset.key=key;
 const kept=new Map([...host.children].map(plant=>[plant.dataset.plant,plant]));
 host.replaceChildren(...places.flatMap((cycle,place)=>{
  if(cycle===null||cycle===growingPot)return [];
  const v=StudioGardenArt.variety(gardenOwner,cycle,gardenOrder),id=[gardenOwner,cycle,v.key].join();
  let plant=kept.get(id);
  if(!plant){
   plant=make('div','greenhouse-plant');
   plant.dataset.plant=id;plant.tabIndex=0;
   plant.setAttribute('role','button');
   plant.setAttribute('aria-label',v.name+' · '+v.ko+' 화분 옮기기, 방향키로도 옮길 수 있어요');
   plant.innerHTML=glazedPlant(StudioGardenArt.plant(3,57,cycle,gardenOwner,'greenhouse'+cycle,0,gardenOrder),cycle%5);
   // Neighbouring plants differ in height, as on a real shelf.
   plant.style.setProperty('--height',[1,.88,1.08,.94,1.12,.9,1.04][cycle%7]);
   plant.style.setProperty('--tone',plantTone(v.index,cycle));
   movablePot(plant,()=>cycle);
   breezeOnTouch(plant);
  }
  plant.dataset.place=place;
  return [plant];
 }));
}
// Finished plants stand in five quiet glazes; the chosen pot belongs to the one still growing.
function glazedPlant(svg,glaze){
 return svg.replace(/(<g class="garden-pot">.*?<image )[^>]*\/>/s,'$1x="'+-glaze+'" y="0" width="5" height="1" href="/static/garden/greenhouse-pots.webp?v=5"/>');
}
function movePot(pot,to){
 const view=greenhouseView(),places=greenhousePlaces(gardenSeenMaster||0),from=places.indexOf(pot);
 // Dropping on another pot swaps the two.
 if(from<0||to===from||!potFits(pot,to)||(places[to]!==null&&!potFits(places[to],from)))return false;
 [places[from],places[to]]=[places[to],pot];
 const owner=gardenOwner;
 gardenLayouts={...gardenLayouts,[view]:places};
 paintGreenhouse(gardenSeenMaster||0);
 gardenLayoutSave=gardenLayoutSave.then(async()=>{
  if(owner!==qaIdentity()||local)return;
  try{await learningApi('garden',{layout:{view,places}})}
  catch(err){if(owner===qaIdentity())studioToast(err.message)}
 });
 return true;
}
function movablePot(element,potOf){
 let start=null,moved=false;
 // Bench and shelf places in card pixels; a pot stands on its bottom edge.
 const spots=pot=>{
  const card=$('#learningGarden').getBoundingClientRect(),probe=make('div','greenhouse-plant');
  probe.style.visibility='hidden';$('#greenhousePlants').append(probe);
  const list=[];
  for(let place=0;place<(greenhousePhone.matches?5:9);place++){
   if(!potFits(pot,place))continue;
   probe.dataset.place=place;
   const box=probe.getBoundingClientRect();
   list.push({place,x:box.left+box.width/2-card.left,y:box.bottom-card.top});
  }
  probe.remove();
  return list;
 };
 const follow=on=>{
  // Follow the pointer anywhere on the page: a quick drag leaves the pot before its first move.
  for(const [type,act] of [['pointermove',onMove],['pointerup',onDrop],['pointercancel',reset]])window[on?'addEventListener':'removeEventListener'](type,act);
 };
 function reset(){element.style.translate='';element.classList.remove('greenhouse-moving');start=null;follow(false)}
 element.addEventListener('pointerdown',event=>{
  if(event.button||!event.isPrimary)return;
  start={x:event.clientX,y:event.clientY,id:event.pointerId};moved=false;follow(true);
 });
 function onMove(event){
  if(!start||event.pointerId!==start.id)return;
  const x=event.clientX-start.x,y=event.clientY-start.y;
  if(!moved){
   if(Math.hypot(x,y)<6)return;
   moved=true;element.classList.add('greenhouse-moving');
  }
  element.style.translate=x+'px '+y+'px';
 }
 function onDrop(event){
  if(!start||event.pointerId!==start.id)return;
  if(moved){
   const card=$('#learningGarden').getBoundingClientRect(),box=element.getBoundingClientRect(),pot=potOf();
   const x=box.left+box.width/2-card.left,y=box.bottom-card.top;
   const near=spots(pot).sort((a,b)=>Math.hypot(a.x-x,a.y-y)-Math.hypot(b.x-x,b.y-y))[0];
   movePot(pot,near.place);
  }
  reset();
 }
 element.addEventListener('dragstart',event=>event.preventDefault());
 // A drag must not also open the flower's meaning.
 element.addEventListener('click',event=>{if(moved){moved=false;event.preventDefault();event.stopPropagation()}},true);
 element.addEventListener('keydown',event=>{
  const step={ArrowLeft:[-1,0],ArrowRight:[1,0],ArrowUp:[0,-1],ArrowDown:[0,1]}[event.key];
  if(!step)return;
  const pot=potOf(),all=spots(pot),here=all.find(spot=>spot.place===greenhousePlaces(gardenSeenMaster||0).indexOf(pot));
  const next=here&&all.filter(spot=>step[0]?(spot.x-here.x)*step[0]>4&&Math.abs(spot.y-here.y)<40:(spot.y-here.y)*step[1]>=40)
   .sort((a,b)=>Math.hypot(a.x-here.x,a.y-here.y)-Math.hypot(b.x-here.x,b.y-here.y))[0];
  event.preventDefault();
  if(next&&movePot(pot,next.place))(element.isConnected?element:null)?.focus({preventScroll:true});
 });
}
movablePot($('#gardenArt'),()=>growingPot);
greenhousePhone.addEventListener('change',()=>{if(gardenOwner&&gardenSeenMaster!==null)paintGreenhouse(gardenSeenMaster)});
function paintGarden(d){
 window.studioPlantCare?.paint(d);
 gardenOrder=d.variety_order;
 // A repaint while a choice is still being saved must not bring the old one back.
 if(d.look&&!gardenDecorate.shown())gardenLook=d.look;
 if(d.writing_sky)writingSky=d.writing_sky;
 const {g,show}=gardenView({...d,look:gardenLook},gardenOwner,'garden');
 if(d.layouts)gardenLayouts=d.layouts;
 paintGreenhouse(g.cycle);
 window.studioFriends?.mount(d);
 const newMaster=gardenSeenMaster!==null&&g.cycle>gardenSeenMaster;
 if(gardenSeenMaster!==g.cycle){
  $('#gardenList').replaceChildren();
  $('#gardenBloom').replaceChildren();
  gardenSeenMaster=g.cycle;
  $('#gardenToggle').hidden=!g.cycle;
  setGardenOpen(!!g.cycle&&!$('#gardenCollection').hidden);
 }
 $('#gardenHomework').textContent=d.counts?.homework?'Homework '+d.counts.homework:'';
 const bloom=$('#gardenBloom');
 const label=show($('#gardenArt'),'gardenCurrentMeaning',bloom.firstElementChild);
 if(!label)bloom.replaceChildren();
 else if(!bloom.firstElementChild)bloom.append(label);
 paintGardenSeeds(d.seeds);
 gardenMotion.show(g,d.wilt);
 $('#gardenSource').textContent=(g.master||newMaster)?
  'Grown from a seed left by your '+StudioGardenArt.variety(gardenOwner,g.cycle-1,gardenOrder).name+'.':'';
 $('#gardenMasterMessage').hidden=!(g.master||newMaster);
 $('#learningGarden').classList.remove('hidden');
}
// A Greenhouse stays out of sight until its scene, lights, pots and plants can all appear in one step.
function greenhousePaintings(card){
 let found=card.innerHTML;
 for(const part of [card,...card.querySelectorAll('.greenhouse-shelves,.greenhouse-shelves i,.greenhouse-lamp,#gardenArt,.garden-scene-lamp')]){
  if(getComputedStyle(part).display==='none')continue;
  for(const layer of [null,'::before','::after']){
   const style=getComputedStyle(part,layer);
   if(style.display!=='none')found+=' '+style.backgroundImage+' '+(style.maskImage||style.webkitMaskImage||'');
  }
 }
 return found;
}
// static/index.html fetches the paintings this device showed last while the rest of the page is still loading.
const greenhouseSeenKey='blissful-greenhouse-paintings';
function rememberPaintings(found){
 if(window.studioStudentPreview)return;
 try{localStorage.setItem(greenhouseSeenKey,[...new Set(found.match(/\/static\/garden\/[\w-]+\.webp(?:\?v=\d+)?/g))].join(' '))}catch{}
}
async function revealGreenhouse(card,current=()=>true){
 const painted=(async()=>{
  // The weather decides which sky is painted.
  if(card.id==='learningGarden'&&gardenLook.sky==='weather')await skyAnswer;
  // Read the styles when the frame works them out anyway; asking sooner makes a slow phone do it twice.
  await new Promise(requestAnimationFrame);
  const found=greenhousePaintings(card);
  if(card.id==='learningGarden')rememberPaintings(found);
  await StudioGardenArt.ready(found);
 })();
 // One stuck image must not hide the Greenhouse for good.
 await Promise.race([painted,new Promise(done=>setTimeout(done,10000))]);
 if(!current())return;
 card.classList.remove('greenhouse-loading');
 if(card.id==='learningGarden')gardenMotion.play();
}
function gardenLoading(message,retry=false){
 if(message)$('#learningGarden').classList.toggle('greenhouse-loading',!retry);
 $('#learningGarden').classList.remove('hidden');
 $('#gardenLoadStatus').hidden=!message;
 $('#gardenLoadStatus').textContent=message;
 $('#gardenRetry').hidden=!retry;
}
async function refreshGarden(){
 const id=qaIdentity(),seq=++gardenRequest;
 if(!id.startsWith('student:')){resetGarden();return}
 if(gardenOwner!==id)resetGarden(id);
 if(gardenSeenMaster===null){
  gardenLoading('Loading your Greenhouse…');
  // Nearly every Greenhouse needs these, so they need not wait for the member's own data.
  void StudioGardenArt.ready(StudioGardenArt.common);
 }
 const current=()=>id===qaIdentity()&&seq===gardenRequest;
 try{
  const d=await learningApi('garden');
  if(!current())return;
  if(!Number.isFinite(d.points)||!Number.isFinite(d.growth_points))throw Error('Invalid garden data');
  paintGarden(d);
  gardenLoading('');
  void revealGreenhouse($('#learningGarden'),()=>gardenOwner===id);
 }catch(err){
  if(current())gardenLoading('Could not load your Greenhouse.',true);
 }
}
$('#gardenRetry').onclick=refreshGarden;
async function gardenCredit(activity,text,identity){if(local||!identity.startsWith('student:')||identity!==qaIdentity()||!text||!window.crypto?.subtle)return;try{const normal=String(text).normalize('NFKC').trim().replace(/\s+/g,' ').toLowerCase(),digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(normal)),item_hash=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');if(identity!==qaIdentity())return;await learningApi('garden',{activity,item_hash});if(identity===qaIdentity()){refreshGarden();if(currentStudioView==='myLessons')void refreshLearningOverview();refreshSiteNotices()}}catch{}}
