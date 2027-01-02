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
 picture.title=description+' · 꽃말';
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
 const art=StudioGardenArt.plant(g.stage,g.n,g.cycle,owner,scope,d.wilt,d.variety_order,true,d.look?.pot||greenhousePot,d.watered);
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
 if(owner===qaIdentity())item.append(button('키우며 쓴 일기','link',()=>void StudioFlow.plant(cycle)));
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
  for(const layer of before){
   // When a finished plant gives way to a fresh pot, lift it away
   // before the new one appears. Ordinary gains keep the same soil line.
   const next=state?host.querySelector('.garden-before'):host.firstElementChild;
   const repotted=!!layer.querySelector('.garden-watering-pot')!==!!next?.querySelector('.garden-watering-pot');
   if(repotted){
    layer.animate({transform:['none','translateY(-6%) scale(.93)']},{duration:360,easing:'ease-in',fill:'forwards'});
    next?.animate({opacity:[0,0,1],transform:['translateY(4%)','translateY(4%)','none']},{duration:580,easing:'ease-out'});
   }
   layer.animate({opacity:[1,0]},{duration:repotted?310:490,easing:'ease-in-out',fill:'forwards'}).onfinish=()=>{layer.remove();keepRoom()};
  }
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
let gardenLook={},gardenLookSave=Promise.resolve();
// Until the member picks a background, the sky suits what they last shared.
let writingSky='soft';
const paintSky=()=>{
 const card=$('#learningGarden'),view=greenhouseBackground((gardenLook.sky||'writing')==='writing'?writingSky:gardenLook.sky);
 card.dataset.room=greenhouseRoom(gardenLook);card.dataset.sky=view.sky;card.dataset.weather=view.weather;card.dataset.painting=view.painting;
 greenhouseMaterials(card,gardenLook,greenhousePhone.matches);
 // A matching colour remains under the painting while it loads.
 if(view.sky==='soft')card.style.removeProperty('--sky');
 else card.style.setProperty('--sky',greenhouseSkyArt(view)+' '+greenhouseSkyPaper(view));
 if(gardenLook.sky!=='weather'||!gardenOwner||Date.now()-skyChecked<1800000)return;
 // The server answers for the studio's own area; the student's location is never asked for.
 skyChecked=Date.now();
 skyAnswer=learningApi('sky').then(r=>{skyWeather=['cloudy','rain','rainbow'].includes(r.weather)?r.weather:'clear';paintSky()}).catch(()=>{});
};
// The choices open under the garden, so each one shows on the real thing at once.
const gardenDecorate=(()=>{
 const panel=$('#gardenDecorate'),usual={room:'stone',pot:greenhousePot,sky:'writing',bench:'room',shelf:'none',lamp:'auto'},names={room:'공간',pot:'화분',sky:'배경',bench:'바닥',shelf:'선반',lamp:'전등'};
 let looks,changed=null;const filled=new Set();
 // 내 정원 borrows the panel and shows one group at a time. My Learning takes it back when it opens its own.
 const seat=document.createComment('gardenDecorate'),tell=()=>changed?.({...gardenLook,sky:(gardenLook.sky||'writing')==='writing'?writingSky:gardenLook.sky});
 panel.before(seat);
 function goHome(){
  if(!changed)return;
  changed=null;seat.after(panel);delete panel.dataset.only;groups();panel.hidden=true;$('#gardenDecorateClose').hidden=false
 }
 const chosen=part=>gardenLook[part]||usual[part];
 function say(){
  for(const b of panel.querySelectorAll('.garden-choice'))b.setAttribute('aria-pressed',String(b.dataset.key===chosen(b.dataset.part)));
 }
 function paint(part){
  if(part==='pot')StudioGardenArt.repot($('#gardenArt'),gardenLook.pot||greenhousePot);else paintSky();
  tell();
 }
 function choose(part,key){
  if(key===chosen(part)&&!(part==='room'&&chosen('bench')!=='room'))return;
  const delta=part==='room'&&chosen('bench')!=='room'?{room:key,bench:'room'}:{[part]:key};
  const owner=gardenOwner,before={...gardenLook};
  gardenLook={...gardenLook,...delta};paint(part);say();
  gardenLookSave=gardenLookSave.then(async()=>{
   if(owner!==gardenOwner)return;
   try{await learningApi('garden',{look:delta})}
   catch(e){
    if(owner!==gardenOwner)return;
    for(const [slot,value] of Object.entries(delta))if(gardenLook[slot]===value){gardenLook={...gardenLook};if(before[slot])gardenLook[slot]=before[slot];else delete gardenLook[slot]}
    paint(part);say()
    studioToast(e.message)
   }
  });
 }
 function choice(part,[key,label],i,all){
  const b=button('','garden-choice garden-choice-'+part,()=>choose(part,key)),picture=make('span','garden-choice-picture');
  b.dataset.part=part;b.dataset.key=key;b.setAttribute('aria-label',names[part]+' '+label);
  const extra=['bench','shelf','lamp'].includes(part)?1:0,total=all.length-extra,index=i-extra;
  if(extra&&i===0){picture.classList.add('garden-choice-empty');picture.textContent=part==='bench'||part==='lamp'?'기본':'—'}
  else{
   picture.style.backgroundImage=part==='pot'?'url('+StudioGardenArt.potSheet+')':'url(/static/garden/greenhouse-pick-'+part+'.webp?v=7)';
   picture.style.backgroundSize=total*100+'% auto';picture.style.backgroundPositionX=(total>1?index/(total-1)*100:0)+'%';
  }
  b.append(picture,make('span','garden-choice-name',label));
  return b
 }
 function groups(part){
  for(const node of panel.querySelectorAll('[data-group]'))node.hidden=part?node.dataset.group!==part:!['room','pot','sky'].includes(node.dataset.group);
 }
 function fill(part){
  looks??=JSON.parse($('#greenhouseLook').textContent);
  if(filled.has(part))return;
  filled.add(part);
  if(part==='sky'){
   const skies=looks.sky.map((sky,i,all)=>choice('sky',sky,i,all)),changing=b=>['auto','weather','writing'].includes(b.dataset.key),place=b=>b.dataset.key.startsWith('place-');
   $('#gardenAutoChoices').append(...skies.filter(changing));
   $('#gardenPlaceChoices').append(...skies.filter(place));
   $('#gardenSkyChoices').append(...skies.filter(b=>!changing(b)&&!place(b)));
  }else{
   const id='garden'+part[0].toUpperCase()+part.slice(1)+'Choices';
   $('#'+id).append(...looks[part].map((item,i,all)=>choice(part,item,i,all)))
  }
 }
 function place(host,part,told){
  fill(part);$('#learningGarden').classList.remove('garden-decorating');
  host.append(panel);changed=told;panel.dataset.only=part;groups(part);panel.hidden=false;$('#gardenDecorateClose').hidden=true;say()
 }
 function open(on){
  goHome();
  if(on){for(const part of ['room','pot','sky'])fill(part);groups()}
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
  goHome();open(panel.hidden);
  if(panel.hidden)return;
  // Where the card stays in view, the choices begin right under it. Elsewhere they only need to be on screen.
  const card=$('#learningGarden');
  if(getComputedStyle(card).position==='sticky')toCard();
  else panel.scrollIntoView({block:'nearest'});
 }
 return {open,toggle,place,release:goHome,shown:()=>!panel.hidden};
})();
greenhousePhone.addEventListener('change',()=>paintSky());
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
   plant.setAttribute('aria-label',v.name+' · '+v.ko+' 화분. 누르면 키우며 쓴 일기를 보고, 끌거나 방향키로 옮길 수 있어요');
   plant.innerHTML=glazedPlant(StudioGardenArt.plant(3,57,cycle,gardenOwner,'greenhouse'+cycle,0,gardenOrder),cycle%5);
   // Neighbouring plants differ in height, as on a real shelf.
   plant.style.setProperty('--height',[1,.88,1.08,.94,1.12,.9,1.04][cycle%7]);
   plant.style.setProperty('--tone',plantTone(v.index,cycle));
   movablePot(plant,()=>cycle);
   // A tap opens the days it grew; a drag has already been stopped above.
   plant.addEventListener('click',()=>void StudioFlow.plant(cycle));
   plant.addEventListener('keydown',event=>{if(event.key==='Enter'||event.key===' '){event.preventDefault();void StudioFlow.plant(cycle)}});
   breezeOnTouch(plant);
  }
  plant.dataset.place=place;
  return [plant];
 }));
}
// Finished plants stand in five quiet glazes; the chosen pot belongs to the one still growing.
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
// static/index.html fetches the paintings this device showed last while the rest of the page is still loading.
const greenhouseSeenKey='blissful-greenhouse-paintings';
function rememberPaintings(found){
 if(window.studioStudentPreview)return;
 try{localStorage.setItem(greenhouseSeenKey,[...new Set(found.match(/\/static\/garden\/[\w-]+\.webp(?:\?v=\d+)?/g))].join(' '))}catch{}
}
async function revealGreenhouse(card,current=()=>true){
 let found='';
 const painted=(async()=>{
  // The weather decides which sky is painted.
  if(card.id==='learningGarden'&&gardenLook.sky==='weather')await skyAnswer;
  // Read the styles when the frame works them out anyway; asking sooner makes a slow phone do it twice.
  await new Promise(requestAnimationFrame);
  found=greenhousePaintings(card);
  if(card.id==='learningGarden')rememberPaintings(found);
  await StudioGardenArt.ready(found);
 })();
 // One stuck image must not hide the Greenhouse for good.
 await Promise.race([painted,new Promise(done=>setTimeout(done,10000))]);
 if(!current())return;
 StudioGardenArt.late(found);
 card.classList.remove('greenhouse-loading');
 if(card.id==='learningGarden'){gardenSlow(false);gardenMotion.play()}
}
// A Greenhouse that takes longer than a second says so in its empty place (owner request, December 31, 2026).
let gardenSlowTimer=0;
function gardenSlow(wait){
 const card=$('#learningGarden'),status=$('#gardenLoadStatus');
 clearTimeout(gardenSlowTimer);
 if(card.classList.contains('greenhouse-slow')){card.classList.remove('greenhouse-slow');status.hidden=true;status.textContent=''}
 if(wait)gardenSlowTimer=setTimeout(()=>{
  if(!card.classList.contains('greenhouse-loading'))return;
  card.classList.add('greenhouse-slow');status.hidden=false;status.textContent='정원을 불러오는 중…';
 },1000);
}
function gardenLoading(message,retry=false){
 if(message){$('#learningGarden').classList.toggle('greenhouse-loading',!retry);gardenSlow(!retry)}
 else if($('#learningGarden').classList.contains('greenhouse-slow'))return;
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
  gardenLoading('정원을 불러오는 중…');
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
  return d;
 }catch(err){
  if(current())gardenLoading('Could not load your garden.',true);
 }
}
$('#gardenRetry').onclick=refreshGarden;
async function gardenCredit(activity,text,identity){if(local||!identity.startsWith('student:')||identity!==qaIdentity()||!text||!window.crypto?.subtle)return;try{const normal=String(text).normalize('NFKC').trim().replace(/\s+/g,' ').toLowerCase(),digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(normal)),item_hash=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');if(identity!==qaIdentity())return;const d=await learningApi('garden',{activity,item_hash});if(identity===qaIdentity()){refreshGarden();if(currentStudioView==='myLessons')void refreshLearningOverview();refreshSiteNotices();return d.gain}}catch{}}

