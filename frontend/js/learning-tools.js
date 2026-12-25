// Canonical browser voice selection for practice and mock-exam listening.
function configureStudyUtterance(u,voice,speed,volume){
 u.lang='en-US';u.rate=Number(speed.value);u.volume=Number(volume.value)/100;
 const vs=speechSynthesis.getVoices().filter(v=>/^en[-_]/i.test(v.lang));
 u.voice=vs.find(v=>v.voiceURI===voice.value)||vs.find(v=>v.lang==='en-US')||vs[0]||null;
 if(u.voice)u.lang=u.voice.lang;
}
function inlineAssessment(){const owner=qaIdentity();if(inlineAssessmentOwner!==owner||!inlineAssessmentPromise){inlineAssessmentOwner=owner;inlineAssessmentPromise=learningApi('pronunciation').catch(e=>{if(inlineAssessmentOwner===owner)inlineAssessmentPromise=null;throw e})}return inlineAssessmentPromise}
function activateInlineStudy(panel){if(!panel.isConnected||(!canUseVocabulary()&&qaIdentity()!=='teacher'))return false;document.dispatchEvent(new Event('studio:study-playback'));if(activePractice){activePractice.dispose();activePractice=null}if(activeInlineStudy!==panel){inlineStudyPanels.get(activeInlineStudy)?.suspend();activeInlineStudy=panel;}if(floatingReader&&!panel.contains(floatingReader))undockReader();return true}
document.addEventListener('studio:journal-playback',()=>{if(activeInlineStudy)suspendInlineStudy()});
function suspendInlineStudy(){inlineStudyPanels?.get(activeInlineStudy)?.suspend();activeInlineStudy=null;undockReader()}
function disposeInlineStudy(root){for(const [panel,control] of inlineStudyPanels){if(!panel.isConnected||(root&&root.contains(panel))){control.dispose();inlineStudyPanels.delete(panel);if(activeInlineStudy===panel)activeInlineStudy=null}}}
function registerInlineStudy(panel,control){const previous=inlineStudyPanels.get(panel);if(previous&&previous!==control){previous.dispose();if(activeInlineStudy===panel)activeInlineStudy=null}inlineStudyPanels.set(panel,control)}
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
 const art=StudioGardenArt.plant(g.stage,g.n,g.cycle,owner,scope,d.wilt,d.variety_order,true);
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
   layer.innerHTML=StudioGardenArt.plant(state.stage,state.n,state.cycle,gardenOwner,'before',wilt,gardenOrder,true);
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
  if(running||!steps.length||!visible||document.hidden||document.querySelector('dialog[open]')||gardenOwner!==qaIdentity())return;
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
 gardenDecorate.open(false);
 $('#greenhousePlants').replaceChildren();
 delete $('#greenhousePlants').dataset.key;
 $('#learningGarden').classList.toggle('hidden',!owner);
 for(const sel of ['gardenArt','gardenStage','gardenProgress','gardenSeeds','gardenHomework','gardenLevel','gardenBloom','gardenList','gardenSource','gardenToggle']){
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
// The student can move any pot. My collection still holds every plant once the places are full.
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
let skyWeather='clear',skyChecked=0;
const skyPaintings={dawn:2,day:4,cloudy:3,sunset:6,night:3};
// The usual sky is morning, afternoon or night by the viewer's clock. 오늘 날씨 also follows the studio's
// weather and shows another painting each day; any other choice stays as the member left it.
function greenhouseBackground(choice='auto',now=new Date()){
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
const greenhouseArt=name=>'url(/static/garden/greenhouse-'+name+'.webp)';
// Files keep their first names: the first dawn, the rain and the rainbow have no number.
const greenhouseSkyArt=({sky,painting})=>greenhouseArt('sky-'+(['rain','rainbow'].includes(sky)||sky==='dawn'&&painting===1?sky:sky+'-'+painting));
// One layer when nothing was chosen; otherwise the bench lies over the frame. `fit` places both.
function greenhouseScene(look,size,fit){
 if(!look.bench&&!look.frame)return '';
 const bench=greenhouseArt('bench-'+(look.bench||'oak-plank')+size);
 return look.frame==='none'?bench:bench+' '+fit+','+greenhouseArt('frame-'+(look.frame||'white')+size);
}
const greenhousePart=(part,key,usual)=>!key||key===usual?'':key==='none'?'none':greenhouseArt(part+'-'+key);
let gardenLook={},gardenLookSave=Promise.resolve();
const paintSky=()=>{
 const card=$('#learningGarden'),view=greenhouseBackground(gardenLook.sky),set=(name,value)=>value?card.style.setProperty(name,value):card.style.removeProperty(name);
 card.dataset.sky=view.sky;card.dataset.weather=view.weather;card.dataset.painting=view.painting;
 set('--scene',greenhouseScene(gardenLook,greenhousePhone.matches?'-wide':'','center bottom/cover no-repeat'));
 set('--shelf',greenhousePart('shelf',gardenLook.shelf,'oak'));
 set('--lamp',greenhousePart('lamp',gardenLook.lamp,'green'));
 if(gardenLook.lamp)card.dataset.lamp=gardenLook.lamp;else delete card.dataset.lamp;
 if(gardenLook.sky!=='weather'||!gardenOwner||Date.now()-skyChecked<1800000)return;
 // The server answers for the studio's own area; the student's location is never asked for.
 skyChecked=Date.now();
 learningApi('sky').then(r=>{skyWeather=['cloudy','rain','rainbow'].includes(r.weather)?r.weather:'clear';paintSky()}).catch(()=>{});
};
// Decorating happens under the garden, so every choice shows on the real thing at once.
const gardenDecorate=(()=>{
 const panel=$('#gardenDecorate'),parts=$('#gardenDecorateParts'),choices=$('#gardenDecorateChoices'),now=$('#gardenDecorateNow');
 const names={sky:'배경',frame:'프레임',bench:'바닥',shelf:'선반',lamp:'전등'};
 const groups={
  bench:[['널빤지',key=>key.endsWith('-plank')],['물결무늬',key=>key.endsWith('-grain')],['헤링본',key=>key.endsWith('-herringbone')],
   ['쪽마루',key=>key.endsWith('-parquet')],['대리석',key=>key.startsWith('marble')],['돌과 타일',key=>['stone','terracotta','tile'].includes(key)]]
 };
 let catalogue,part='sky';
 const chosen=()=>gardenLook[part]||catalogue[part][0][0];
 function say(){
  now.textContent=names[part]+': '+(catalogue[part].find(([key])=>key===chosen())||catalogue[part][0])[1];
  panel.classList.toggle('decorating-shelf',part==='shelf');
  for(const b of choices.querySelectorAll('button'))b.setAttribute('aria-pressed',String(b.dataset.key===chosen()));
 }
 function choose(key){
  if(key===chosen()&&gardenLook[part])return;
  const owner=gardenOwner,slot=part,before=gardenLook[slot];
  gardenLook={...gardenLook,[slot]:key};paintSky();say();
  gardenLookSave=gardenLookSave.then(async()=>{
   if(owner!==gardenOwner)return;
   try{await learningApi('garden',{look:{[slot]:key}})}
   catch(e){
    if(owner!==gardenOwner)return;
    if(gardenLook[slot]===key){gardenLook={...gardenLook};if(before)gardenLook[slot]=before;else delete gardenLook[slot];paintSky();say()}
    studioToast(e.message)
   }
  });
 }
 function show(next){
  part=next;
  for(const b of parts.children)b.setAttribute('aria-pressed',String(b.dataset.part===part));
  const list=catalogue[part],sheet='url(/static/garden/greenhouse-pick-'+part+'.webp)';
  choices.replaceChildren(...(groups[part]||[['',()=>true]]).map(([title,fits])=>{
   const group=make('div','garden-choice-group'),row=make('div','garden-choice-row');
   if(title)group.append(make('div','garden-choice-title',title));
   list.forEach(([key,label],i)=>{
    if(!fits(key))return;
    const b=button('','garden-choice',()=>choose(key));
    b.dataset.key=key;b.title=label;b.setAttribute('aria-label',names[part]+' '+label);
    b.style.backgroundImage=sheet;b.style.backgroundSize=list.length*100+'% 100%';
    b.style.backgroundPositionX=list.length>1?i/(list.length-1)*100+'%':'0';
    row.append(b)
   });
   group.append(row);return group
  }));
  say();
 }
 function open(on){
  if(on&&!catalogue){
   catalogue=JSON.parse($('#greenhouseLook').textContent);
   for(const [key,name] of Object.entries(names)){const b=button(name,'secondary',()=>show(key));b.dataset.part=key;parts.append(b)}
  }
  panel.hidden=!on;
  if(on)show(part);
  $('#learningGarden .garden-decorate')?.setAttribute('aria-expanded',String(on));
 }
 return {open,toggle:()=>open(panel.hidden),shown:()=>!panel.hidden};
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
// Finished plants stand in five plain glazes; the striped pot belongs to the one still growing.
function glazedPlant(svg,glaze){
 return svg.replace(/(<g class="garden-pot">.*?<image )[^>]*\/>/s,'$1x="'+-glaze+'" y="0" width="5" height="1" href="/static/garden/greenhouse-pots.webp?v=2"/>');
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
 gardenOrder=d.variety_order;
 const {g,show}=gardenView(d,gardenOwner,'garden');
 if(d.layouts)gardenLayouts=d.layouts;
 // A repaint while a choice is still being saved must not bring the old one back.
 if(d.look&&!gardenDecorate.shown())gardenLook=d.look;
 paintGreenhouse(g.cycle);
 window.studioFriends?.mount(d);
 const newMaster=gardenSeenMaster!==null&&g.cycle>gardenSeenMaster;
 if(gardenSeenMaster!==g.cycle){
  $('#gardenList').replaceChildren();
  $('#gardenBloom').replaceChildren();
  gardenSeenMaster=g.cycle;
  $('#gardenToggle').hidden=!g.cycle;
  $('#gardenToggle').textContent='My collection ('+g.cycle+')';
  setGardenOpen(!!g.cycle&&!$('#gardenCollection').hidden);
 }
 $('#gardenLevel').textContent=gardenLevel(g);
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
function gardenLoading(message,retry=false){
 $('#learningGarden').classList.remove('hidden');
 $('#gardenLoadStatus').hidden=!message;
 $('#gardenLoadStatus').textContent=message;
 $('#gardenRetry').hidden=!retry;
}
async function refreshGarden(){
 const id=qaIdentity(),seq=++gardenRequest;
 if(!id.startsWith('student:')){resetGarden();return}
 if(gardenOwner!==id)resetGarden(id);
 if(gardenSeenMaster===null)gardenLoading('Loading your Greenhouse…');
 const current=()=>id===qaIdentity()&&seq===gardenRequest;
 try{
  const d=await learningApi('garden');
  if(!current())return;
  if(!Number.isFinite(d.points)||!Number.isFinite(d.growth_points))throw Error('Invalid garden data');
  paintGarden(d);
  gardenLoading('');
 }catch(err){
  if(current())gardenLoading('Could not load your Greenhouse.',true);
 }
}
$('#gardenRetry').onclick=refreshGarden;
async function gardenCredit(activity,text,identity){if(local||!identity.startsWith('student:')||identity!==qaIdentity()||!text||!window.crypto?.subtle)return;try{const normal=String(text).normalize('NFKC').trim().replace(/\s+/g,' ').toLowerCase(),digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(normal)),item_hash=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');if(identity!==qaIdentity())return;await learningApi('garden',{activity,item_hash});if(identity===qaIdentity()){refreshGarden();if(currentStudioView==='myLessons')void refreshLearningOverview();refreshSiteNotices()}}catch{}}
function stopPractice(){suspendInlineStudy();if(activePractice){activePractice.dispose();activePractice=null;}if('speechSynthesis' in window)speechSynthesis.cancel()}
function learningOpen(title,mode,caption='',{compact=false,captionRequired=false}={}){
 stopPractice();learningEpoch++;learningMode=mode;
 learningDialog.classList.toggle('studio-compact-dialog',compact);
 learningDialog.dataset.mode=mode;
 learningDialog.scrollTop=0;
 const heading=$('#learningToolsTitle');
 heading.textContent=title;
 if(title==='오답노트')notebookLabel(heading,'mistake');
 // The same dialog is reused for contact, notebook and practice.
 const previous=heading.parentElement;
 if(previous.classList.contains('studio-heading-caption'))previous.replaceWith(heading);
 if(caption){
  const row=make('div','studio-heading-caption');
  heading.replaceWith(row);row.append(heading,captionRequired?make('p','tiny',caption):studioFeatureDescription(caption));
 }
 disposeInlineStudy(learningBody);learningBody.replaceChildren();if(!learningDialog.open)learningDialog.showModal();return learningEpoch;
}
$('#learningToolsClose').onclick=()=>learningDialog.close();learningDialog.addEventListener('close',()=>{if(learningDialog.open)return;learningEpoch++;stopPractice();disposeInlineStudy(learningBody);learningBody.replaceChildren()});
function learningField(form,label,name,tag,max){const l=make('label','',label),e=make(tag);e.name=name;e.required=true;e.maxLength=max;if(tag==='textarea')e.rows=5;l.append(e);form.append(l);return e}
function learningForm(parent,fields,submit,handler){const f=make('form','learning-form'),entries={};for(const [label,name,tag,max] of fields)entries[name]=learningField(f,label,name,tag,max);const b=submitButton(submit),status=make('p','message');f.append(b,status);parent.append(f);f.onsubmit=async e=>{e.preventDefault();b.disabled=true;setStudioNotice(status);try{await handler(Object.fromEntries(Object.entries(entries).map(([k,v])=>[k,v.value.trim()])),status,f)}catch(err){setStudioNotice(status,err.message,'error')}finally{b.disabled=false}};return f}
async function learningApi(path,data,options={}){if(local)throw Error('실제 서버에 로그인 후 이용해 주세요.');try{return await studioJsonRequest('studio/'+path,data,undefined,{noStore:true,...options})}catch(e){if(e.httpStatus===404)throw Error('서버에 최신 학습 기능이 배포되었는지 확인해 주세요 (HTTP 404).');throw e}}
async function decodeStudyRecording(blob,options){const C=window.AudioContext||window.webkitAudioContext;if(!C||!window.OfflineAudioContext)throw Error('이 브라우저에서는 음성 변환을 지원하지 않습니다.');const ctx=options?new C(options):new C();try{return await ctx.decodeAudioData(await blob.arrayBuffer())}finally{await ctx.close()}}
function studyWavBase64(buffer){const samples=buffer.getChannelData(0),out=new ArrayBuffer(44+samples.length*2),v=new DataView(out);function str(at,s){for(let i=0;i<s.length;i++)v.setUint8(at+i,s.charCodeAt(i))}str(0,'RIFF');v.setUint32(4,out.byteLength-8,true);str(8,'WAVE');str(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,16000,true);v.setUint32(28,32000,true);v.setUint16(32,2,true);v.setUint16(34,16,true);str(36,'data');v.setUint32(40,samples.length*2,true);for(let i=0;i<samples.length;i++){const n=Math.max(-1,Math.min(1,samples[i]));v.setInt16(44+i*2,n<0?n*32768:n*32767,true)}const bytes=new Uint8Array(out);let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(binary)}
async function renderRecordingWav(decoded,offset,frames,volume=1){const off=new OfflineAudioContext(1,frames,16000),src=off.createBufferSource();src.buffer=decoded;if(volume===1)src.connect(off.destination);else{const gain=off.createGain();gain.gain.value=volume;src.connect(gain).connect(off.destination);}src.start(0,offset/16000);return studyWavBase64(await off.startRendering())}
async function recordingWav(blob,maxSeconds=30){if(![30,120].includes(maxSeconds))throw Error('Unsupported audio duration.');const decoded=await decodeStudyRecording(blob);if(decoded.duration>maxSeconds+(maxSeconds===30?.05:.3))throw Error(maxSeconds+'초 이하로 녹음해 주세요.');return renderRecordingWav(decoded,0,Math.min(maxSeconds*16000,Math.round(decoded.duration*16000)))}
// Assess only the first bounded clip; do not transfer the rest of a long answer.
async function speakingPronunciationWav(blob){
 const decoded=await decodeStudyRecording(blob,{sampleRate:16000});
 const frames=Math.min(480000,Math.round(decoded.duration*16000));
 if(frames<1600)throw Error('녹음이 너무 짧습니다. 다시 녹음해 주세요.');
 return renderRecordingWav(decoded,0,frames);
}
// The provider accepts 30 seconds at a time. Cut long answers at the quietest moment before that.
async function* speakingPronunciationClips(blob,current=()=>true){
 const decoded=await decodeStudyRecording(blob,{sampleRate:16000}),samples=decoded.getChannelData(0);
 const frames=Math.round(decoded.duration*16000),limit=480000,span=3200;
 for(let offset=0;frames-offset>=1600&&current();){
  let size=frames-offset;
  if(size>limit){
   let quiet=Infinity;
   for(let at=offset+limit-80000;at+span<=offset+limit;at+=span/2){
    let energy=0;for(let i=at;i<at+span;i++)energy+=samples[i]*samples[i];
    if(energy<quiet){quiet=energy;size=at+span/2-offset;}
   }
  }
  const audio=await renderRecordingWav(decoded,offset,size);
  if(!current())return;
  yield {audio,start:offset/16000,seconds:size/16000,whole:size===frames};
  offset+=size;
 }
}
// The loudest tenth of a second and the highest sample, both from 0 to 1.
function recordingLevel(samples){
 let loudest=0,peak=0;
 for(let at=0;at<samples.length;at+=1600){
  const end=Math.min(at+1600,samples.length);let energy=0;
  for(let i=at;i<end;i++){const v=Math.abs(samples[i]);energy+=v*v;if(v>peak)peak=v;}
  loudest=Math.max(loudest,Math.sqrt(energy/(end-at)));
 }
 return {loudest,peak};
}
async function* speakingRecordingWavs(blob,current=()=>true){
 const decoded=await decodeStudyRecording(blob,{sampleRate:16000});
 if(decoded.duration>2400.5)throw Error('40분 이하의 녹음만 변환할 수 있습니다.');
 const frames=Math.round(decoded.duration*16000),total=Math.max(1,Math.ceil(frames/(120*16000))),size=Math.ceil(frames/total);
 // Nothing to transcribe: say so here instead of paying for an empty answer.
 const {loudest,peak}=recordingLevel(decoded.getChannelData(0));
 const silent=text=>Object.assign(Error(text),{httpStatus:422});
 if(frames<8000)throw silent('녹음이 너무 짧아요. 다시 녹음해 주세요.');
 if(loudest<.003)throw silent('녹음에 소리가 거의 없어요. 마이크를 확인하고 다시 녹음해 주세요.');
 // A quiet microphone is raised before sending. A normal one is left alone.
 const volume=peak<.4?Math.min(8,.8/peak):1;
 for(let offset=0,part=1;offset<frames&&current();offset+=size,part++){
  const audio=await renderRecordingWav(decoded,offset,Math.min(size,frames-offset),volume);
  if(!current())return;
  yield {audio,part,total};
 }
}
function createPracticeSpeech(options){return StudioSpeechEngine.createPracticeSpeech(options)}
const AZURE_ENGLISH_VOICES=[["female", "Ava · Female · US · Multilingual"], ["female2", "Emma · Female · US · Multilingual"], ["aria", "Aria · Female · US"], ["jenny", "Jenny · Female · US"], ["sara", "Sara · Female · US"], ["ana", "Ana · Girl / child · US"], ["male", "Andrew · Male · US · Multilingual"], ["male2", "Brian · Male · US · Multilingual"], ["guy", "Guy · Male · US"], ["davis", "Davis · Male · US"], ["tony", "Tony · Male · US"], ["sonia", "Sonia · Female · UK"], ["ryan", "Ryan · Male · UK"], ["clara", "Clara · Female · Canada"], ["liam", "Liam · Male · Canada"]];
const STUDENT_AZURE_VOICES=AZURE_ENGLISH_VOICES.filter(([key])=>key!=='ana');
function addAzureVoiceOptions(select){const group=make('optgroup');group.label='Azure English voices';for(const [v,label] of STUDENT_AZURE_VOICES){const o=make('option','',label);o.value='azure:'+v;group.append(o)}select.append(group)}
// Only expose modern, natural-sounding browser voices. A browser default remains an emergency fallback.
function naturalDeviceVoices(englishOnly=false){return (window.speechSynthesis?.getVoices()||[]).filter(v=>(englishOnly?/^en[-_]/i:/^(en|ko)([-_]|$)/i).test(v.lang)&&!(/child|kid|girl|boy|junior|ana\b|어린이|아동|เด็ก/i.test(v.name))&&(/\bGoogle\b/i.test(v.name)||/\bMicrosoft\b.*\bNatural\b/i.test(v.name)||/\b(?:Enhanced|Premium|Siri)\b/i.test(v.name)));}
function preferredDeviceVoice(choice='device:google',lang='en-US'){const all=window.studioStudentPreview?(window.speechSynthesis?.getVoices()||[]).filter(v=>v.localService):naturalDeviceVoices(false),same=all.filter(v=>v.lang.split(/[-_]/)[0].toLowerCase()===lang.split(/[-_]/)[0].toLowerCase());const exact=same.find(v=>v.voiceURI===choice);if(exact)return exact;const google=same.filter(v=>/\bGoogle\b/i.test(v.name)),natural=same.filter(v=>/\bMicrosoft\b.*\bNatural\b/i.test(v.name));const pick=group=>group.find(v=>v.lang.replace('_','-').toLowerCase()===lang.replace('_','-').toLowerCase())||group[0];return (choice==='device:microsoft'?pick(natural)||pick(google):pick(google)||pick(natural))||pick(same)||null;}
function fillStudyVoices(select,englishOnly=false,allowDeviceForMember=false){const previous=select.value;select.replaceChildren();const member=!!student&&!student.guest_trial&&!config.review;const teacher=!!admin&&!config.review;const add=(value,label,parent=select)=>{const o=make('option','',label);o.value=value;parent.append(o)};if(window.speechSynthesis){const group=make('optgroup');group.label='Browser · Natural voices';for(const [value,label] of READING_DEVICE_CHOICES)add(value,label,group);for(const v of naturalDeviceVoices(englishOnly))add(v.voiceURI,v.name+' ('+v.lang+')',group);select.append(group)}if(member||teacher)addAzureVoiceOptions(select);if([...select.options].some(o=>o.value===previous))select.value=previous;else if([...select.options].some(o=>o.value===defaultReadingVoice()))select.value=defaultReadingVoice();if(!select.options.length){add('','사용 가능한 음성이 없습니다.');select.options[0].disabled=true}}
const READING_DEVICE_CHOICES=[['device:google','Google US English (preferred)'],['device:microsoft','Microsoft Natural English (preferred)']];
const DEFAULT_READING_VOICE='female2';
let teacherSpeechVoice=DEFAULT_READING_VOICE;
function readingVoicePreference(value){return [...READING_DEVICE_CHOICES,...STUDENT_AZURE_VOICES].some(([key])=>key===value)?value:DEFAULT_READING_VOICE}
function defaultReadingVoice(){const v=readingVoicePreference(admin&&!student&&!config.review?teacherSpeechVoice:student?.speech_voice);return v.startsWith('device:')?v:'azure:'+v}
function createProfileVoiceSettings(prefix,teacherMode){
 const select=$('#'+prefix+'SpeechVoice'),preview=$('#'+prefix+'VoicePreview'),save=$('#'+prefix+'VoiceSave'),audio=$('#'+prefix+'VoiceAudio'),status=$('#'+prefix+'VoiceStatus'),section=$('#'+prefix+'SpeechSettings');
 let url=null,epoch=0;
 const setStatus=(message='',state='info')=>{status.dataset.noticeState=state;status.textContent=message};
 const allowed=()=>teacherMode?qaIdentity()==='teacher'&&!window.studioStudentPreview:canUseVocabulary();
 const active=()=>allowed()&&currentStudioView===(teacherMode?'teacherProfile':'profile');
 const value=()=>teacherMode?teacherSpeechVoice:student?.speech_voice;
 function stop(){epoch++;audio.pause();audio.removeAttribute('src');audio.hidden=true;if(url){URL.revokeObjectURL(url);url=null}window.speechSynthesis?.cancel()}
 function render(){section.hidden=!allowed();if(section.hidden)return;stop();select.replaceChildren();for(const [v,label] of [...READING_DEVICE_CHOICES,...STUDENT_AZURE_VOICES]){const o=make('option','',label);o.value=v;select.append(o)}select.value=readingVoicePreference(value());setStatus();if(teacherMode)renderStudyNoticeSettings(section)}
 select.onchange=()=>{stop();setStatus('저장 전 변경사항')};
 save.onclick=async()=>{if(!active())return;const owner=qaIdentity(),choice=select.value;save.disabled=true;try{if(teacherMode){if(!local)await api('admin/speech-voice',{voice:choice});if(owner!==qaIdentity())return;teacherSpeechVoice=choice;}else{if(local){const rows=localStudents(),row=rows.find(r=>r.id===student.id);if(row){row.speech_voice=choice;saveLocalStudents(rows)}}else await api('student/speech-voice',{voice:choice});if(owner!==qaIdentity())return;student.speech_voice=choice;}if(active())setStatus('저장되었습니다.','success')}catch(e){if(active()&&owner===qaIdentity())setStatus(e.message,'error')}finally{save.disabled=false}};
 preview.onclick=async()=>{if(!active())return;stop();const token=epoch,owner=qaIdentity(),v=select.value,sample='Hello! Welcome to Blissful English Studio. Let us learn English together.';const current=()=>token===epoch&&owner===qaIdentity()&&active();if(v.startsWith('device:')||window.studioSampleSession){if(window.studioSampleSession&&!preferredDeviceVoice(v))return setStatus('이 기기에 설치된 영어 음성이 없어요.','info');if(window.speechSynthesis){const u=new SpeechSynthesisUtterance(sample);u.voice=preferredDeviceVoice(v);u.lang=u.voice?.lang||'en-US';setStatus('미리 듣기 · '+(u.voice?.name||'기기 기본 음성'));speechSynthesis.speak(u)}else setStatus('기기 음성을 지원하지 않습니다.','error');return}if(!await azureReadingConsent()||!current())return;preview.disabled=true;try{const blob=await requestAzureAudio(sample,v);if(!current())return;url=URL.createObjectURL(blob);audio.src=url;audio.hidden=false;await audio.play();if(current())setStatus('미리 듣기')}catch(e){if(current())setStatus(e.message,'error')}finally{preview.disabled=false}};
 return {render,stop};
}
const studentVoiceSettings=createProfileVoiceSettings('profile',false),teacherVoiceSettings=createProfileVoiceSettings('teacherProfile',true);
function renderProfileVoice(){studentVoiceSettings.render()}
function stopProfileVoice(){studentVoiceSettings.stop()}
function renderTeacherProfileVoice(){teacherVoiceSettings.render()}
function stopTeacherProfileVoice(){teacherVoiceSettings.stop()}
const voiceUnavailable='음성을 불러오지 못했어요.';
async function requestAzureSpeech(text,voice,{age='adult',tone='natural',wordTiming=false,signal:cancelSignal}={}){
 if(globalThis.studioStudentPreview)throw Error('미리보기에서는 기기의 오프라인 음성을 사용합니다.');
 const payload={text,voice,age,tone,consent:true};if(wordTiming)payload.word_timing=true;
 const timeout=typeof AbortSignal!=='undefined'&&typeof AbortSignal.timeout==='function'?AbortSignal.timeout(30000):undefined;
 let signal=cancelSignal||timeout;
 if(cancelSignal&&timeout){
  if(typeof AbortSignal.any==='function')signal=AbortSignal.any([cancelSignal,timeout]);
  else{const combined=new AbortController(),abort=()=>{cancelSignal.removeEventListener('abort',abort);timeout.removeEventListener('abort',abort);combined.abort()};if(cancelSignal.aborted||timeout.aborted)abort();else{cancelSignal.addEventListener('abort',abort,{once:true});timeout.addEventListener('abort',abort,{once:true})}signal=combined.signal}
 }
 // The proxy answers without JSON, or not at all, while the server restarts. Wait
 // briefly and repeat. Answers from the studio itself, such as limits, are final.
 for(const delay of [1500,3000,5000,8000,0]){
  let response=null,message='';
  try{response=await fetch('/api/studio/tts',{method:'POST',headers:{'Content-Type':'application/json','X-Booking-Request':'1'},body:JSON.stringify(payload),signal})}
  catch(error){if(signal?.aborted)throw cancelSignal?.aborted?error:Error(voiceUnavailable)}
  if(response?.ok)return response;
  if(response){try{message=(await response.json()).error}catch{}}
  if(message)throw Error(message);
  if(!delay||response&&![502,503,504].includes(response.status))throw Error(voiceUnavailable);
  await new Promise(resolve=>{
   const done=()=>{clearTimeout(timer);signal?.removeEventListener('abort',done);resolve()},timer=setTimeout(done,delay);
   signal?.addEventListener('abort',done,{once:true});
  });
  if(signal?.aborted)throw cancelSignal?.aborted?new DOMException('Cancelled','AbortError'):Error(voiceUnavailable);
 }
}
async function requestAzureAudio(text,voice,age='adult',tone='natural'){return (await requestAzureSpeech(text,voice,{age,tone})).blob()}
async function requestTimedAzureAudio(text,voice,signal){const r=await requestAzureSpeech(text,voice,{wordTiming:true,signal});const data=await r.json(),binary=atob(data.audio),bytes=new Uint8Array(binary.length);for(let i=0;i<binary.length;i++)bytes[i]=binary.charCodeAt(i);return {blob:new Blob([bytes],{type:data.mime==='audio/mpeg'?'audio/mpeg':'audio/wav'}),words:Array.isArray(data.words)?data.words.filter(w=>Number.isFinite(w.time)&&Number.isInteger(w.offset)&&w.offset>=0&&w.offset<text.length).sort((a,b)=>a.time-b.time):[]}}
function studyNoticeOwner(){
 const owner=qaIdentity();
 return !local&&!config.review&&!student?.guest_trial&&studioLearningInteractive()&&(owner==='teacher'||String(owner).startsWith('student:'))?owner:'';
}
function requestStudyNotice(kind,options={}){
 const identity=qaIdentity(),owner=studyNoticeOwner();
 return StudioStudyNotices.request(kind,{owner,current:()=>identity===qaIdentity(),region:config.speechProcessingLocation||'개인정보처리방침의 리전',...options});
}
// An inline consent choice for a page that already explains the transfer.
function studyNoticeChoice(kind){
 const owner=studyNoticeOwner();
 return {agreed:StudioStudyNotices.remembered(kind,owner),
  message:StudioStudyNotices.policies[kind].message(config.speechProcessingLocation||'개인정보처리방침의 리전')+' 자세한 내용은 개인정보처리방침을 확인해 주세요.',
  set(on){if(on)StudioStudyNotices.remember(kind,owner);else StudioStudyNotices.clear(kind,owner);}};
}
function azureReadingConsent(){return requestStudyNotice('listening')}
function resetAzureReadingConsent(){StudioStudyNotices.clear('listening',studyNoticeOwner());const status=$('#profileVoiceStatus');if(status){status.dataset.noticeState='info';status.textContent='음성 전송 안내를 다시 표시합니다.';}renderStudyNoticeSettings($('#profileStudyNoticeSettings'));}
function setStudioSummaryCaption(summary,text){
 let detail=summary.parentElement.querySelector(':scope > .studio-feature-description');
 if(!detail){detail=studioFeatureDescription(text);summary.after(detail)}
 detail.lastElementChild.textContent=text;
 detail.hidden=!text;
 if(!text)detail.open=false;
}
function renderStudyNoticeSettings(section){
 if(!section)return;
 const teacher=section.id==='teacherProfileSpeechSettings';
 if(teacher)section=$('#teacherStudyNoticeSettings');
 if(!section)return;
 let root=section.querySelector('[data-study-notice-preferences]');
 if(!root){root=make('div','study-notice-preferences');root.dataset.studyNoticePreferences='';section.append(root)}
 const owner=studyNoticeOwner(),summary=teacher&&$('#teacherStudyNoticeCard > summary');
 const caption='최초 동의 필요 · 이 브라우저에 저장 · 체크 해제 시 다시 표시';
 if(summary)setStudioSummaryCaption(summary,owner?caption:'');
 root.hidden=!owner;root.replaceChildren();if(!owner)return;
 if(!summary){
  const row=make('div','studio-heading-caption');
  row.append(make('h4','','다음부터 표시하지 않을 안내'),studioFeatureDescription(caption));root.append(row);
 }
 const status=make('p','tiny');status.setAttribute('role','status');
 for(const [kind,policy] of Object.entries(StudioStudyNotices.policies)){
  if(['speaking','speakingExam','noteAI'].includes(kind)&&!owner.startsWith('student:'))continue;
  const label=make('label','check study-notice-option'),check=make('input');check.type='checkbox';check.checked=StudioStudyNotices.remembered(kind,owner);
  const name=kind==='correction'?(teacher?'일기 AI 다듬기 동의 기억하기':'일기 · AI 다듬기')
   :teacher?policy.label+' · 앞으로 표시하지 않기':policy.label;
  label.append(check,make('span','',name));
  check.onchange=async()=>{if(studyNoticeOwner()!==owner)return;if(!check.checked){StudioStudyNotices.clear(kind,owner);status.textContent='안내를 다시 표시합니다.';return}check.disabled=true;try{await requestStudyNotice(kind,{preferRemember:true,settings:true,current:()=>studyNoticeOwner()===owner&&root.isConnected});if(studyNoticeOwner()===owner){check.checked=StudioStudyNotices.remembered(kind,owner);status.textContent=check.checked?'이 브라우저에 저장했습니다.':'변경하지 않았습니다.'}}finally{check.disabled=false}};
  root.append(label);
 }
 root.append(status);
}
// Account-scoped playback speed. Reuse the same preference for a fresh
// document, an existing inline Reader and the floating controls.
const studyPlaybackRateMemory=new Map(),studyPlaybackRatePrefix='blissful-reading-rate-v1:';
function normalizeStudyPlaybackRate(value){const rate=Number(value);return Number.isFinite(rate)&&rate>=.5&&rate<=2?Number((Math.round(rate*20)/20).toFixed(2)):null}
function studyPlaybackRate(owner=qaIdentity()){
 if(!owner)return 1;
 // Once selected, the current session is authoritative, even if storage
 // still contains an older value after a failed write.
 if(studyPlaybackRateMemory.has(owner))return studyPlaybackRateMemory.get(owner);
 const key=studyPlaybackRatePrefix+owner;
 let rate=null;
 try{rate=normalizeStudyPlaybackRate(sessionStorage.getItem(key))}catch{}
 if(rate===null)try{rate=normalizeStudyPlaybackRate(localStorage.getItem(key))}catch{}
 if(rate!==null)studyPlaybackRateMemory.set(owner,rate);
 return rate??1;
}
function restoreStudyPlaybackRate(control,owner=qaIdentity()){
 const value=String(studyPlaybackRate(owner));if(control.value===value)return false;
 if(control.tagName==='SELECT'&&![...control.options].some(option=>option.value===value)){
  const option=make('option','',value+'×');option.value=value;control.insertBefore(option,[...control.options].find(o=>Number(o.value)>Number(value))||null);
 }
 control.value=value;return true;
}
function saveStudyPlaybackRate(value,owner=qaIdentity()){
 const rate=normalizeStudyPlaybackRate(value);if(!owner||rate===null||rate===studyPlaybackRate(owner))return;
 studyPlaybackRateMemory.set(owner,rate);
 const key=studyPlaybackRatePrefix+owner;
 try{
  localStorage.setItem(key,String(rate));
  try{sessionStorage.removeItem(key)}catch{}
 }catch{
  // Keep the choice through a same-tab reload when persistent storage is
  // temporarily unwritable. If both stores fail, memory still preserves it.
  try{sessionStorage.setItem(key,String(rate))}catch{}
 }
 document.dispatchEvent(new Event('studio:reading-rate'));
}
// One listener updates the shared cache even when no Reader is mounted.
// A removed or invalid stored value must not reset a custom in-memory rate.
window.addEventListener?.('storage',event=>{
 if(!event.key?.startsWith(studyPlaybackRatePrefix))return;
 try{if(event.storageArea&&event.storageArea!==localStorage)return}catch{return}
 const owner=event.key.slice(studyPlaybackRatePrefix.length),rate=normalizeStudyPlaybackRate(event.newValue);
 if(!owner||rate===null)return;
 studyPlaybackRateMemory.set(owner,rate);
 try{sessionStorage.removeItem(event.key)}catch{}
 if(owner===qaIdentity())document.dispatchEvent(new Event('studio:reading-rate'));
});
function createStudyAudioSettings(){const speed=make('select'),volume=make('input'),voice=make('select');speed.setAttribute('aria-label','재생 속도');for(const rate of [.5,.75,.85,1,1.1,1.2,1.25,1.5,1.75,2]){const option=make('option','',rate+'×');option.value=String(rate);speed.append(option)}restoreStudyPlaybackRate(speed);volume.type='range';volume.min=0;volume.max=100;volume.value=80;volume.setAttribute('aria-label','음량');voice.setAttribute('aria-label','영어 음성');return {speed,volume,voice}}
function bindStudyVoiceOptions(voice,englishOnly){const refresh=()=>fillStudyVoices(voice,englishOnly);refresh();const preferred=defaultReadingVoice();if(preferred&&[...voice.options].some(o=>o.value===preferred))voice.value=preferred;window.speechSynthesis?.addEventListener('voiceschanged',refresh);return ()=>window.speechSynthesis?.removeEventListener('voiceschanged',refresh)}
function speechSkipControls(toolbar,getPlayer,{idleSeek=null,canIdleSeek=()=>false}={}){
 const active=p=>typeof p?.skip==='function'&&['playing','paused'].includes(p.state);
 const create=(label,description,seconds)=>{
  const b=button(label,'secondary speech-skip');b.setAttribute('aria-label',description);
  b.title=description+' · 음성 재생 시간이 없으면 예상 위치';
  b.onclick=()=>{const p=getPlayer();if(active(p))p.skip(seconds);else if(idleSeek&&canIdleSeek())idleSeek(seconds)};
  toolbar.append(b);return b
 };
 const back=create('−10s','10초 뒤로',-10),forward=create('+10s','10초 앞으로',10);
 return {update(){back.disabled=forward.disabled=!active(getPlayer())&&!(idleSeek&&canIdleSeek())}}
}
function diarySeekControl(toolbar,skipHost=null){
 const wrap=make('div','diary-seek'),range=make('input'),clock=make('span','','0:00 / 0:00');range.type='range';range.min=0;range.max=1;range.step=.05;range.value=0;range.disabled=true;range.setAttribute('aria-label','재생 위치');wrap.append(range,clock);toolbar.append(wrap);
 const time=n=>Math.floor(n/60)+':'+String(Math.floor(n%60)).padStart(2,'0');
 let player=null;const skips=speechSkipControls(skipHost||wrap,()=>player);range.oninput=()=>player?.seek(Number(range.value));
 return {bind(p){player=p;skips.update()},update(position,duration){skips.update();const valid=Number.isFinite(duration)&&duration>0;range.disabled=!valid;range.max=valid?duration:1;range.value=valid?Math.min(duration,Math.max(0,position||0)):0;const label=valid?time(position||0)+' / '+time(duration):'0:00 / 0:00';if(clock.textContent!==label)clock.textContent=label;if(range.getAttribute('aria-valuetext')!==label)range.setAttribute('aria-valuetext',label);range.title=valid?'원하는 재생 위치로 이동':'Azure 음성이 준비되면 이동할 수 있어요.'}};
}
function createSelectableSpeech(opts,voice,speed,volume,status){
 // One session cursor in original UTF-16 coordinates, independent of provider,
 // chunk, media element or the UI that owns this controller.
 let state='idle',mode='device',generation=0,owner='',sourceText='',cursor=0,selectedVoice='',deviceBase=0,deviceChoice='',deviceNotice='',deviceActive=false;
 let parts=[],index=0,media=null,url=null,raf=0,words=[],partStart=0,last=-1,seekOffset=null,endedWhilePaused=false;
 let foreground=null,prefetched=null,pagePrefetched=null;
 const createdFor=qaIdentity(),preferenceOwner=()=>opts.allowVoiceSelection?qaIdentity():createdFor;
 const playingIntent=()=>state==='loading'||state==='playing';
 const valid=token=>token===generation&&owner===qaIdentity();
 function setState(next){if(state===next)return;state=next;opts.onState(next)}
 function word(pos){if(pos!=null)cursor=pos;opts.onWord?.(pos)}
 const device=createPracticeSpeech({...opts,
  configure:u=>{opts.configure?.(u);const lang=(u.text.match(/[가-힣]/g)||[]).length>(u.text.match(/[A-Za-z]/g)||[]).length?'ko-KR':u.lang||'en-US';u.voice=preferredDeviceVoice(deviceChoice,lang)||(window.studioSampleSession?preferredDeviceVoice(deviceChoice):null);u.lang=u.voice?.lang||lang;status.textContent=(deviceNotice?deviceNotice+' · ':'')+'재생 음성: '+(u.voice?.name||'기기 기본 음성')},
  onNoBoundary:()=>{if(deviceActive&&!status.textContent.includes('예상 위치'))status.textContent+=' · 단어 위치는 예상 위치로 표시됩니다.'},
  onState:s=>{if(deviceActive&&owner===qaIdentity()&&s!=='idle')setState(s)},
  onWord:pos=>{if(deviceActive&&owner===qaIdentity()&&pos!=null)word(deviceBase+pos)},
  onBackwardBoundary:seconds=>opts.onBackwardBoundary?.(seconds,deviceBase),
  onComplete:()=>{if(deviceActive&&owner===qaIdentity())finish()},
  onError:()=>{if(deviceActive)recover(generation,'음성 재생에 실패했습니다.')}
 });
 function cancelFrame(){if(raf){cancelAnimationFrame(raf);raf=0}}
 function sync(){
  if(!media||!['playing','paused'].includes(state)||!words.length)return;
  const time=media.currentTime;let lo=0,hi=words.length;
  while(lo<hi){const mid=(lo+hi)>>1;if(words[mid].time<=time)lo=mid+1;else hi=mid}
  const pos=lo?partStart+words[lo-1].offset:-1;
  if(pos>=0&&pos!==last){last=pos;word(pos)}
 }
 function tick(){raf=0;if(state!=='playing'||!media||media.paused)return;sync();raf=requestAnimationFrame(tick)}
 function beginTick(){cancelFrame();if(state==='playing'&&media&&!media.paused){sync();raf=requestAnimationFrame(tick)}}
 function clearMedia(){
  endedWhilePaused=false;cancelFrame();
  if(media){const clip=media;media=null;clip.onended=clip.onerror=clip.onplay=clip.onplaying=clip.ontimeupdate=clip.onloadedmetadata=clip.onseeked=clip.onpause=null;if(clip.native)clip.onsleep=null;clip.pause();clip.removeAttribute('src');
   // Removing src alone keeps the decoded clip playable from system media controls.
   if(!clip.native)clip.load?.()}
  if(url){URL.revokeObjectURL(url);url=null}words=[];last=-1;opts.onProgress?.(0,0);
 }
 function cancelBuffer(buffer){if(buffer&&!buffer.settled)buffer.controller.abort()}
 function cancelPagePrefetch(){cancelBuffer(pagePrefetched);pagePrefetched=null}
 function cancelSpeculation(){cancelBuffer(prefetched);prefetched=null;cancelPagePrefetch()}
 function resetTransport(){
  generation++;cancelBuffer(foreground);foreground=null;cancelSpeculation();
  if(deviceActive){deviceActive=false;device.stop()}
  clearMedia();parts=[];index=0;seekOffset=null;
 }
 function stop(){resetTransport();owner='';sourceText='';cursor=0;word(null);setState('idle')}
 function startDevice(base,notice=''){
  mode='device';deviceBase=base;deviceChoice=selectedVoice.startsWith('azure:')?'device:google':selectedVoice;deviceNotice=notice;
  if(!window.speechSynthesis){recover(generation,'기기 음성을 지원하지 않습니다.');return}
  deviceActive=true;setState('playing');device.start(sourceText.slice(base));
 }
 function recover(token,message){
  if(!valid(token))return;
  sync();const fallback=mode==='azure'&&playingIntent()&&opts.allowDeviceFallback&&window.speechSynthesis;
  resetTransport();
  if(fallback){startDevice(cursor,message||voiceUnavailable);return}
  setState('paused');word(cursor);status.textContent=(message||voiceUnavailable)+' 재생을 누르면 읽던 곳부터 이어져요.';
 }
 function speechParts(text,quickStart=false,offset=0){
  const remaining=text.slice(offset);
  const chunks=naturalSpeechSlices(remaining,quickStart?320:1100);
  return chunks.map(part=>({...part,start:part.start+offset}));
 }
 function bufferAudio(part,token,nextIndex,page){
  const controller=new AbortController(),buffer={token,index:nextIndex,page,text:part.text,voice:selectedVoice,owner,controller,ready:false,settled:false};
  buffer.result=requestTimedAzureAudio(part.text,selectedVoice.slice(6),controller.signal).then(data=>{buffer.ready=true;return {data}},error=>({error})).finally(()=>{buffer.settled=true});
  return buffer;
 }
 function matches(buffer,part){return !!(buffer&&part&&buffer.text===part.text&&buffer.voice===selectedVoice&&buffer.owner===owner&&!buffer.controller.signal.aborted)}
 function prefetchNext(token,clip){
  if(!opts.prefetchAzure||!valid(token)||state!=='playing'||clip!==media)return;
  const remaining=(clip.duration-clip.currentTime)/(Number(clip.playbackRate)||1),nextIndex=index+1,following=parts[nextIndex];
  if(following&&!prefetched&&(!Number.isFinite(remaining)||remaining<=45))prefetched=bufferAudio(following,token,nextIndex,false);
  if(!pagePrefetched&&(!following||(nextIndex===parts.length-1&&prefetched?.ready&&Number.isFinite(remaining)&&remaining<=45))){
   const nextPage=opts.nextPageText?.(),first=nextPage?.trim()?speechParts(nextPage)[0]:null;
   if(first)pagePrefetched=bufferAudio(first,token,0,true);
  }
 }
 async function readAzurePart(part,token,prepareOnly=false){
  const buffered=prefetched;prefetched=null;
  const usable=matches(buffered,part)&&buffered.token===token&&buffered.index===index&&!buffered.page;
  if(!usable)cancelBuffer(buffered);
  const request=usable?buffered:bufferAudio(part,token,index,false);foreground=request;
  if(!request.ready)status.textContent='Azure 음성 생성 중…';
  let result=await request.result;
  if(!valid(token)||!(playingIntent()||prepareOnly&&state==='paused'))return null;
  if(usable&&!result.data){
   // Retry a failed speculative fetch only once, when actually needed.
   const retry=bufferAudio(part,token,index,false);foreground=retry;result=await retry.result;
  }
  if(!valid(token)||!(playingIntent()||prepareOnly&&state==='paused'))return null;
  foreground=null;
  if(!result.data)throw result.error||Error(voiceUnavailable);
  return result.data;
 }
 function finish(){
  const continuation=pagePrefetched;pagePrefetched=null;resetTransport();sourceText='';owner='';cursor=0;word(null);setState('idle');
  // Transfer the prefetched next-page lease only to an actual continuation.
  // The document callback may wait for layout before claiming it.
  try{Promise.resolve(opts.onComplete?.(continuation)).finally(()=>{if(!continuation?.claimed)cancelBuffer(continuation)}).catch(()=>{})}
  catch(e){cancelBuffer(continuation);throw e}
 }
 function attachAzureClip(data,part,token){
  media=opts.nativeReader?window.StudioNativeBridge?.createAudio(data.blob,owner,opts.nativeDeadline?.()||0):null;
  if(!media){url=URL.createObjectURL(data.blob);media=new Audio(url)}
  words=data.words;partStart=part.start;last=-1;
  media.playbackRate=Number(speed.value);media.volume=Number(volume.value)/100;const clip=media;
  const current=()=>clip===media&&valid(token);
  const progress=()=>{if(current())opts.onProgress?.(clip.currentTime,clip.duration)};
  media.onplaying=()=>{if(current()&&(playingIntent()||clip.native&&state==='paused')){setState('playing');beginTick();prefetchNext(token,clip)}};
  // Bluetooth disconnects and system media keys can start the element directly.
  // After an in-app pause, only the in-app play button may start it again.
  if(!clip.native)media.onplay=()=>{if(current()&&state==='paused')clip.pause()};
  if(clip.native){media.onpause=()=>{if(current()&&state==='playing'){sync();cancelFrame();cancelSpeculation();setState('paused')}};media.onsleep=()=>{if(current())opts.onSleep?.()}};
  media.onloadedmetadata=()=>{if(!current())return;if(seekOffset!==null){const target=seekOffset;seekOffset=null;moveAzure((target.fromEnd?clip.duration:0)+target.delta)}progress()};
  media.ontimeupdate=()=>{if(current()){sync();progress();prefetchNext(token,clip)}};
  media.onseeked=()=>{if(current()){sync();progress()}};
  media.onended=()=>{if(!current())return;if(state==='paused'){endedWhilePaused=true;return}if(playingIntent()){index++;void next(token)}};
  media.onerror=()=>recover(token,'음성을 재생할 수 없습니다.');
  status.textContent=words.length?'':'이 음성의 단어 위치를 받지 못했습니다. 음성만 재생합니다.';
  return clip;
 }
 async function playClip(clip,token){
  try{await clip.play();if(valid(token)&&clip===media&&playingIntent()){if(!clip.native)setState('playing');beginTick();prefetchNext(token,clip)}}
  catch(e){if(valid(token)&&clip===media&&playingIntent()){if(e.name==='NotAllowedError'){cancelSpeculation();setState('paused');clip.pause();status.textContent='재생 버튼을 눌러 계속 읽어 주세요.'}else recover(token,e.message)}}
 }
 async function next(token,prepareOnly=false){
  if(!valid(token)||!(playingIntent()||prepareOnly&&state==='paused'))return;
  if(index>=parts.length){finish();return}
  const part=parts[index];clearMedia();cursor=part.start;if(!prepareOnly)setState('loading');
  try{
   const data=await readAzurePart(part,token,prepareOnly);if(!data||!valid(token)||!(playingIntent()||prepareOnly&&state==='paused'))return;
   opts.onUsage?.();const clip=attachAzureClip(data,part,token);if(valid(token)&&clip===media&&playingIntent())await playClip(clip,token);
  }catch(e){if(valid(token)&&(playingIntent()||prepareOnly&&state==='paused')){opts.onUsage?.();recover(token,e.message)}}
 }
 async function launch(continuation=null,quickStart=false){
  const token=generation;
  if(!selectedVoice){cancelBuffer(continuation);status.textContent='음성을 선택해 주세요.';setState('paused');return}
  if(window.studioSampleSession){
   cancelBuffer(continuation);
   if(!preferredDeviceVoice('device:google'))return recover(token,'이 기기에 설치된 영어 음성이 없어요.');
   startDevice(cursor,'샘플 · 기기 음성');return;
  }
  mode=selectedVoice.startsWith('azure:')?'azure':'device';
  if(mode==='device'){cancelBuffer(continuation);startDevice(cursor);return}
  setState('loading');status.textContent='음성 준비 중…';
  // Claim immediately so completion cleanup cannot cancel a continuation
  // during an asynchronous consent or availability check.
  if(continuation){continuation.claimed=true;foreground=continuation;}
  try{
   if(opts.allowDeviceFallback){
    let available=false;try{available=!!(await learningApi('tts')).enabled}catch{}
    if(!valid(token)||!playingIntent())return;
    if(!available&&window.speechSynthesis){startDevice(cursor,'Azure 음성을 사용할 수 없습니다.');return}
    if(!available){recover(token,'Azure 음성을 사용할 수 없습니다.');return}
   }
   if(!await azureReadingConsent()){if(valid(token)&&playingIntent()){resetTransport();setState('paused');word(cursor);status.textContent='음성 전송 동의가 필요합니다.'}return}
   if(!valid(token)||!playingIntent())return;
   parts=speechParts(sourceText,quickStart,cursor);index=0;
   if(continuation?.page&&matches(continuation,parts[0])){prefetched=continuation;foreground=null;Object.assign(prefetched,{token,index:0,page:false});continuation=null}
   void next(token);
  }catch(e){if(valid(token)&&playingIntent())recover(token,e.message)}
  finally{if(foreground===continuation)foreground=null;cancelBuffer(continuation)}
 }
 function start(text,continuation=null,{quickStart=false,offset=0}={}){
  document.dispatchEvent(new Event('studio:study-playback'));stop();syncPlaybackRate();sourceText=String(text);owner=qaIdentity();
  if(student&&!student.guest_trial&&!config.review&&!opts.allowVoiceSelection&&!voice.value)voice.value=defaultReadingVoice();
  selectedVoice=voice.value;cursor=Number.isFinite(offset)?Math.max(0,Math.min(sourceText.length-1,Math.trunc(offset))):0;if(!sourceText.trim()){cancelBuffer(continuation);return Promise.resolve()}
  return launch(continuation,quickStart);
 }
 function pause(){
  if(!playingIntent())return;
  sync();if(state==='loading'){resetTransport();setState('paused');word(cursor);status.textContent='';return}
  cancelSpeculation();if(deviceActive)device.pause();else{setState('paused');media?.pause();cancelFrame()}
 }
 function resume(){
  if(state!=='paused'||owner!==qaIdentity())return;
  syncPlaybackRate();document.dispatchEvent(new Event('studio:study-playback'));
  if(deviceActive){setState('playing');device.resume();return}
  if(foreground&&!media){setState('loading');return}
  if(media){const token=generation;setState('loading');if(endedWhilePaused){index++;void next(token);return}void playClip(media,token);return}
  resetTransport();selectedVoice=voice.value;void launch(null,true);
 }
 function seekText(offset){
  if(mode!=='azure'||!media||!['playing','paused'].includes(state)||!Number.isFinite(media.duration))return false;
  const relative=offset-partStart,entry=words.find(w=>w.offset===relative);
  if(!entry||relative<0||entry.time<0||entry.time>=media.duration)return false;
  endedWhilePaused=false;media.currentTime=entry.time;last=-1;cursor=offset;sync();return true;
 }
 function moveAzure(seconds){
  if(!media||!Number.isFinite(media.duration))return;
  if(seconds<0&&index>0||seconds>media.duration&&index+1<parts.length){
   const forward=seconds>media.duration;index+=forward?1:-1;
   const prepareOnly=state==='paused';
   cancelPagePrefetch();cancelBuffer(foreground);foreground=null;generation++;
   if(!forward||prefetched?.index!==index){cancelBuffer(prefetched);prefetched=null}else prefetched.token=generation;
   seekOffset={fromEnd:!forward,delta:forward?seconds-media.duration:seconds};void next(generation,prepareOnly);return;
  }
  if(seconds<0&&index===0&&opts.onBackwardBoundary?.(seconds,partStart))return;
  if(seconds<media.duration)endedWhilePaused=false;
  media.currentTime=Math.min(media.duration,Math.max(0,seconds));opts.onProgress?.(media.currentTime,media.duration);last=-1;sync();
 }
 function changeVoice(){
  if(state==='idle'||!sourceText)return;
  sync();const continuePlaying=playingIntent();
  resetTransport();selectedVoice=voice.value;word(cursor);status.textContent='';
  if(continuePlaying)void launch(null,true);else setState('paused');
 }
 function changeSpeed(){
  if(media){sync();media.playbackRate=Number(speed.value)}
  else if(deviceActive&&state==='playing'){device.pause();device.resume()}
 }
 function syncPlaybackRate(){
  const account=preferenceOwner();if(account!==qaIdentity()||!restoreStudyPlaybackRate(speed,account))return;
  // A preference update is a change, not a synthetic user drag.
  // The same listener updates the clip and its visible multiplier.
  if(typeof speed.dispatchEvent==='function')speed.dispatchEvent(new Event('change',{bubbles:true}));
  else changeSpeed();
 }
 const events=new AbortController(),listener={signal:events.signal};
 voice.addEventListener('change',changeVoice,listener);
 speed.addEventListener('change',()=>{const account=preferenceOwner();if(account===qaIdentity())saveStudyPlaybackRate(speed.value,account);changeSpeed()},listener);
 document.addEventListener?.('studio:reading-rate',syncPlaybackRate,listener);
 syncPlaybackRate();
 volume.addEventListener('input',()=>{if(media)media.volume=Number(volume.value)/100},listener);
 return {start,pause,resume,stop,dispose(){events.abort();stop()},cancelPagePrefetch,
  setDeadline(value){media?.setDeadline?.(value)},seekText,seek(seconds){if(mode==='azure'&&Number.isFinite(seconds))moveAzure(seconds)},
  skip(seconds){if(!Number.isFinite(seconds))return;if(deviceActive)return device.skip(seconds);if(media&&['playing','paused'].includes(state))moveAzure(media.currentTime+seconds)},
  get state(){return state},get position(){return cursor}};
}
function speechControlIcon(kind,label,action,showLabel=false){
 const b=button('','secondary speech-control-icon'+(showLabel?' speech-control-text':''),action),ns='http://www.w3.org/2000/svg';
 b.dataset.speechAction=kind;const svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('width','17');svg.setAttribute('height','17');svg.setAttribute('fill','currentColor');svg.setAttribute('aria-hidden','true');svg.setAttribute('focusable','false');
 const path=document.createElementNS(ns,'path');path.setAttribute('d',kind==='pause'?'M6 4h4v16H6zM14 4h4v16h-4z':kind==='stop'?'M5 5h14v14H5z':'M7 4.5 20 12 7 19.5z');svg.append(path);b.append(svg);
 if(showLabel){const caption=make('span','speech-control-label',label);b.append(caption)}b.setAttribute('aria-label',label);b.title=label;return b;
}
function speechPlaybackRunning(state){return state==='loading'||state==='playing'}
function toggleSpeechPlayback(player,start){
 if(!player)return;
 if(speechPlaybackRunning(player.state))player.pause();
 else if(player.state==='paused')player.resume();
 else start();
}
function paintSpeechPlaybackButton(control,state,{play='읽어주기',resume='이어 듣기',pause='일시정지'}={}){
 const action=speechPlaybackRunning(state)?'pause':'play',label=state==='loading'?'음성 준비 중 · 일시정지':state==='playing'?pause:state==='paused'?resume:play;
 control.dataset.speechAction=action;control.dataset.playbackState=state==='idle'?'stopped':state;
 control.setAttribute('aria-label',label);control.title=label;
 const path=control.querySelector('path');if(path)path.setAttribute('d',action==='pause'?'M6 4h4v16H6zM14 4h4v16h-4z':'M7 4.5 20 12 7 19.5z');
 const caption=control.querySelector('.speech-control-label');if(caption)caption.textContent=state==='loading'?'음성 준비 중':label;
}
let learningOverviewSequence=0;
function clearLearningOverview(){parkInlineForm($('#learningTaskDeadlineDialog'));learningOverviewSequence++;progressSnapshot=null;window.StudioLearningInsights?.clear();window.StudioTenMinutes?.clear();for(const id of ['todayLearning','learningReferences','myProgressOverview','learningTasks'])$('#'+id).hidden=true;$('#learningTaskList').replaceChildren();$('#learningTaskText').value='';$('#learningTaskUrgent').checked=$('#learningTaskImportant').checked=false;$('#learningTaskDeadline').value='';$('#learningTaskCategory').value='';$('#learningTaskRepeat').checked=false;syncTaskOptions('');$('#learningTaskDeadlineControl').open=false;$('#learningTaskDeadlineControl').classList.remove('has-date');$('#learningTaskDeadlineDialog').close();$('#learningTaskStatus').textContent='';$('#todayLearningList').replaceChildren();$('#learningReferenceList').replaceChildren();$('#myProgressList').replaceChildren();$('#reviewPathOverview').replaceChildren();$('#myProgressMoreList').replaceChildren();$('#learningOverviewStatus').textContent=''}
const homeworkGoalNames={read:'Reading',listen:'Listening',shadow:'Shadowing',write:'Writing'};
function homeworkAcceptControl(noteId, accepted=false){
 const host=make('div','homework-accept-control'),status=make('span','tiny'),identity=qaIdentity();
 const accept=button(studioTaskAddLabel,'secondary compact-action',async()=>{
  if(accept.disabled||!host.isConnected||identity!==qaIdentity())return;
  accept.disabled=true;
  try{const data=await api('learning/tasks',{action:'accept_homework',note_id:noteId});
   if(identity!==qaIdentity()||!host.isConnected)return;
   paint(true);if(currentStudioView==='myLessons')paintLearningTasks(data.items);
  }catch(e){if(identity===qaIdentity()&&host.isConnected){status.textContent=e.message;accept.disabled=false;}}
 });
 accept.title='To-do List에 숙제 추가';
 function paint(done){accept.hidden=done;status.textContent=done?'추가됨 ✓':'';}
 host.dataset.homeworkNoteId=noteId;host._paintAccepted=paint;host.setAttribute('role','group');host.setAttribute('aria-label','To-do List에 숙제 추가');status.setAttribute('role','status');host.append(accept,status);paint(accepted);return host;
}
let learningTaskBusy=false;
function paintLearningTasks(items=[]){
 parkInlineForm($('#learningTaskDeadlineDialog'));
 const linked=new Set(items.map(item=>item.note_id).filter(Boolean));document.querySelectorAll('[data-homework-note-id]').forEach(el=>el._paintAccepted?.(linked.has(el.dataset.homeworkNoteId)));
 const list=$('#learningTaskList'),open=list.querySelector('.learning-task-edit'),expanded=!!list.querySelector('.learning-task-overflow')?.open,showCompleted=!!list.querySelector('.learning-task-completed')?.open;
 // Another action on the list repaints it. Keep a text that is still being edited.
 const draft=open&&!open.readOnly?{id:open.closest('.learning-task-row').dataset.taskId,text:open.value}:null;let resume=null;
 const archived=x=>!!(x.done||x.expired);
 const doneCount=items.filter(x=>x.done).length,expiredCount=items.filter(x=>x.expired).length,pendingCount=items.length-doneCount-expiredCount,limit=5;
 list.replaceChildren();$('#learningTaskCount').textContent=expiredCount?doneCount+' / '+(items.length-expiredCount)+' Completed · '+expiredCount+' Expired':doneCount+' / '+items.length+' Completed';
 // A saved order wins over priority. A task added since then stays at the top until it is moved.
 const place=x=>x.position??-1;
 const sorted=items.slice().sort((a,b)=>Number(archived(a))-Number(archived(b))||place(a)-place(b)||Number(!!b.urgent)-Number(!!a.urgent)||Number(!!b.important)-Number(!!a.important)||(a.deadline||'9999-12-31').localeCompare(b.deadline||'9999-12-31'));
 const group=(cls,text,open)=>{
  const details=make('details',cls),summary=make('summary','learning-task-overflow-heading'),label=make('span','',text),chevron=make('span','learning-task-chevron');
  chevron.setAttribute('aria-hidden','true');summary.append(label,chevron);details.append(summary);details.open=open;return details;
 };
 const overflow=pendingCount>limit?group('learning-task-overflow','나머지 '+(pendingCount-limit)+'개',expanded):null;
 const completionOrder=x=>String(x.completed_at||(x.repeat_daily?today():''));
 const recentItems=items.filter(x=>x.done&&!x.expired).sort((a,b)=>completionOrder(b).localeCompare(completionOrder(a))).slice(0,3);
 const recentIds=new Set(recentItems.map(x=>x.id)),recent=recentItems.length?make('div','learning-task-recent'):null;
 if(recent)recent.append(make('p','learning-task-overflow-heading','Completed ('+doneCount+')'));
 const olderCount=doneCount+expiredCount-recentItems.length;
 const completed=olderCount?group('learning-task-completed',(expiredCount?(doneCount>recentItems.length?'Earlier completed & Expired':'Expired'):'Earlier completed')+' ('+olderCount+')',showCompleted):null;
 const recentRows=new Map();
 const pendingIds=sorted.filter(x=>!archived(x)).map(x=>x.id);
 let pendingIndex=0;
 for(const item of sorted){
  const row=make('div','learning-task-row'),label=make('label','learning-task-label'),check=make('input'),text=make('span','',item.text);check.type='checkbox';check.checked=!!item.done;label.append(check,text);row.classList.toggle('done',!!item.done);label.classList.toggle('task-long-text',String(item.text||'').length>36);
  const type=item.goal||item.category;if(type&&homeworkGoalNames[type])label.append(make('small','learning-task-deadline',homeworkGoalNames[type]));
  row.dataset.taskTone=item.expired?'expired':item.done?'complete':item.urgent?'urgent':item.important?'important':'normal';
  if(item.deadline){
   const overdue=!archived(item)&&item.deadline<today(),due=make('small','learning-task-deadline',item.deadline+(item.expired?' · Expired':item.done?' · Completed':overdue?' · Overdue':''));
   due.classList.toggle('overdue',overdue);label.append(due);
  }else if(archived(item))label.append(make('small','learning-task-deadline',item.expired?'Expired':'Completed'));
  check.onchange=async()=>{const done=check.checked;check.disabled=true;if(!await changeLearningTask({action:'check',id:item.id,done})){check.checked=!done;check.disabled=false}};
  const actions=make('div','learning-task-actions');
  actions.setAttribute('role','group');actions.setAttribute('aria-label','할 일 설정');
  const action=(name,icon,handler)=>{
   const control=button('','secondary compact-action learning-task-icon',handler);
   control.setAttribute('aria-label',name);control.title=name;
   const symbol=make('span');symbol.dataset.actionIcon=icon;symbol.setAttribute('aria-hidden','true');control.append(symbol);
   actions.append(control);return control;
  };
  row.append(label);
  if(!archived(item)&&pendingIds.length>1){
   const moves=make('div','learning-task-moves');moves.setAttribute('role','group');moves.setAttribute('aria-label','순서 변경');
   const index=pendingIds.indexOf(item.id);
   for(const [direction,step,name] of [['up',-1,'위로 이동'],['down',1,'아래로 이동']]){
    const move=action(name,'chevron-'+direction,()=>void moveLearningTask(pendingIds,index,step,limit));
    move.dataset.taskMove=direction;move.disabled=!pendingIds[index+step];moves.append(move);
   }
   row.append(moves);
  }
  for(const [key,name,icon] of [['urgent','Urgent','urgent'],['important','Important','star']]){
   const toggle=action(name,icon,async()=>{toggle.disabled=true;if(!await changeLearningTask({action:'priority',id:item.id,[key]:!item[key]}))toggle.disabled=false});
   toggle.classList.add('learning-task-priority-option');toggle.dataset.taskPriority=key;toggle.setAttribute('aria-pressed',String(!!item[key]));
  }
  const edit=action('수정','edit',()=>editLearningTask(item,row,edit));edit.dataset.taskEdit='';
  if(draft?.id===String(item.id))resume=()=>editLearningTask(item,row,edit,draft.text);
  const deadline=action(item.deadline?'마감일 변경':'마감일 설정','calendar',()=>openLearningTaskDeadline(item,deadline.closest('.learning-task-row')));
  deadline.title='학습 유형 · 반복 · 마감일 설정';
  deadline.classList.toggle('has-date',!!item.deadline);
  if(item.expired)action('Reopen','refresh',()=>void changeLearningTask({action:'reopen',id:item.id}));
  if(item.note_id)action('Open homework','note',()=>void showLessonNote('','',{noteId:item.note_id,homework:true}));
  action('삭제','trash',()=>void changeLearningTask({action:'delete',id:item.id}));
  row.dataset.taskId=item.id;row.append(actions);
  if(recentIds.has(item.id))recentRows.set(item.id,row);
  else (archived(item)?completed:pendingIndex++<limit?list:overflow).append(row);
 }
 if(overflow)list.append(overflow);
 if(recent){for(const item of recentItems)recent.append(recentRows.get(item.id));list.append(recent)}
 if(completed)list.append(completed);
 $('#learningTasks').hidden=false;
 resume?.();
}
function learningTaskEditButton(id){
 return [...document.querySelectorAll('#learningTaskList .learning-task-row')].find(el=>el.dataset.taskId===String(id))?.querySelector('[data-task-edit]');
}
// The text becomes a white field in the same place. Enter, the same button or a tap elsewhere saves; Escape cancels.
async function editLearningTask(item,row,control,draft=null){
 const open=document.querySelector('#learningTaskList .learning-task-edit');
 if(open){
  const same=row.contains(open);
  if(await open.commit(same)&&!same)learningTaskEditButton(item.id)?.click();
  return;
 }
 const text=row.querySelector('.learning-task-label>span'),field=make('textarea','learning-task-edit'),icon=control.querySelector('[data-action-icon]');
 const name=(label,symbol)=>{control.setAttribute('aria-label',label);control.title=label;icon.dataset.actionIcon=symbol};
 const resize=()=>{field.style.height='0px';field.style.height=field.scrollHeight+'px'};
 const outside=e=>{
  if(!field.isConnected){document.removeEventListener('pointerdown',outside,true);return}
  // Other to-do controls keep the text open, so their own tap is never lost to a save.
  if(e.target===field||e.target.closest?.('#learningTasks :is(button,input,select,summary,label,dialog)'))return;
  void field.commit();
 };
 const close=focus=>{
  document.removeEventListener('pointerdown',outside,true);field.replaceWith(text);name('수정','edit');
  if(focus)control.focus({preventScroll:true});
 };
 field.commit=async focus=>{
  const next=field.value.replace(/\s*\n\s*/g,' ').trim();
  if(field.readOnly)return false;
  if(!next||next===item.text){close(focus);return true}
  field.readOnly=true;
  if(!await changeLearningTask({action:'edit',id:item.id,text:next})){field.readOnly=false;return false}
  document.removeEventListener('pointerdown',outside,true);
  if(focus)learningTaskEditButton(item.id)?.focus({preventScroll:true});
  return true;
 };
 field.rows=1;field.maxLength=300;field.enterKeyHint='done';field.value=draft??item.text;field.setAttribute('aria-label','할 일 내용');
 field.oninput=resize;
 field.onkeydown=e=>{
  if(e.isComposing||!['Enter','Escape'].includes(e.key))return;
  e.preventDefault();e.stopPropagation();
  if(e.key==='Escape')close(true);else if(!e.repeat)void field.commit(true);
 };
 field.style.setProperty('font-weight',getComputedStyle(text).fontWeight,'important');
 text.replaceWith(field);name('저장','check');resize();
 document.addEventListener('pointerdown',outside,true);
 if(draft===null){field.focus({preventScroll:true});field.setSelectionRange(field.value.length,field.value.length)}
}
async function moveLearningTask(order,index,step,limit){
 const ids=order.slice(),id=ids[index];ids.splice(index,1);ids.splice(index+step,0,id);
 if(!await changeLearningTask({action:'reorder',ids}))return;
 const list=$('#learningTaskList'),overflow=list.querySelector('.learning-task-overflow');
 if(index+step>=limit&&overflow)overflow.open=true;
 const row=[...list.querySelectorAll('.learning-task-row')].find(el=>el.dataset.taskId===String(id));
 const moves=[...row?.querySelectorAll('[data-task-move]:not(:disabled)')||[]];
 (moves.find(el=>el.dataset.taskMove===(step<0?'up':'down'))||moves[0])?.focus();
}
// A new homework task starts with the next booked lesson as its due date.
function openLearningTaskForm(deadline=''){
 $('#learningTaskDisclosure').open=true;
 if(deadline&&!$('#learningTaskRepeat').checked){
  $('#learningTaskDeadline').value=deadline;$('#learningTaskDeadlineControl').classList.add('has-date');
  $('#learningTaskStatus').textContent='마감일을 다음 수업('+deadline+')로 설정했어요.';
 }
 $('#learningTaskText').scrollIntoView({block:'center'});$('#learningTaskText').focus({preventScroll:true});
}
function syncTaskOptions(suffix){
 const repeat=$('#learningTaskRepeat'+suffix),date=$('#learningTaskDeadline'+suffix);
 date.disabled=repeat.checked;if(repeat.checked)date.value='';
}
function taskOptions(suffix){
 return {category:$('#learningTaskCategory'+suffix).value,repeat_daily:$('#learningTaskRepeat'+suffix).checked};
}
function openLearningTaskDeadline(item,row){
 const dialog=$('#learningTaskDeadlineDialog'),form=$('#learningTaskDeadlineEditForm'),field=$('#learningTaskDeadlineEdit');
 field.value=item.deadline||'';$('#learningTaskCategoryEdit').value=item.category||'';$('#learningTaskRepeatEdit').disabled=!!item.note_id;$('#learningTaskRepeatEdit').checked=!!item.repeat_daily&&!item.note_id;syncTaskOptions('Edit');
 const save=async deadline=>{dialog.close();await changeLearningTask({action:'settings',id:item.id,deadline:deadline||null,...taskOptions('Edit')})};
 form.onsubmit=e=>{e.preventDefault();void save(field.value)};
 $('#learningTaskDeadlineRemove').onclick=()=>{field.value='';void save('')};
 $('#learningTaskDeadlineCancel').onclick=()=>dialog.close();
 parkInlineForm(dialog);openInlineForm(dialog,row);
}
async function changeLearningTask(data){
 if(learningTaskBusy||!canUseVocabulary()||local||!studioLearningInteractive())return false;
 const identity=qaIdentity(),seq=learningOverviewSequence,status=$('#learningTaskStatus');learningTaskBusy=true;
 const current=()=>identity===qaIdentity()&&seq===learningOverviewSequence&&currentStudioView==='myLessons';
 try{const r=await api('learning/tasks',data);if(!current())return false;paintLearningTasks(r.items);status.textContent='';return true}catch(e){if(current())status.textContent=e.message;return false}finally{learningTaskBusy=false}
}
for(const suffix of ['', 'Edit'])$('#learningTaskRepeat'+suffix).addEventListener('change',()=>syncTaskOptions(suffix));
for(const suffix of ['', 'Edit'])syncTaskOptions(suffix);
$('#learningTaskDeadline').onchange=()=>{$('#learningTaskDeadlineControl').classList.toggle('has-date',!!$('#learningTaskDeadline').value)};
// Some phone keyboards move Enter to the next field, so add the task here.
$('#learningTaskText').addEventListener('keydown',event=>{
 if(event.key!=='Enter'||event.isComposing||event.repeat)return;
 event.preventDefault();event.currentTarget.form.requestSubmit();
});
$('#learningTaskForm').onsubmit=async e=>{
 e.preventDefault();
 const field=$('#learningTaskText'),urgent=$('#learningTaskUrgent'),important=$('#learningTaskImportant'),deadline=$('#learningTaskDeadline'),text=field.value.trim(),date=deadline.value;
 if(text&&await changeLearningTask({action:'add',text,urgent:urgent.checked,important:important.checked,deadline:date||null,...taskOptions('')})&&field.value.trim()===text){
  field.value='';urgent.checked=important.checked=false;deadline.value='';$('#learningTaskCategory').value='';$('#learningTaskRepeat').checked=false;syncTaskOptions('');$('#learningTaskDeadlineControl').open=false;$('#learningTaskDeadlineControl').classList.remove('has-date');
 }
};
const progressPeriods=Object.freeze({today:'Daily Statistics',this_week:'Weekly Overview',month:'Monthly Overview',all:'All Records'});
let progressOwner='',progressPeriod='today',progressSnapshot=null,paintReviewPath=()=>{};
function practiceMetrics(counts,missing=null){
 return [['Reading',counts.read??missing],['Listening',counts.listen??missing],['Shadowing',counts.shadow??missing]];
}
const studyAreaNames=[['journal','내 일기'],['community','공유 일기 · Toofish'],['reader','Reader'],['speaking','OPIc / TOSS'],['notebook','노트 복습'],['materials','수업 자료 · 노트']];
function studyDuration(minutes){
 if(minutes==null)return '—';
 const hours=Math.floor(minutes/60),rest=minutes%60;
 return hours?hours+'시간'+(rest?' '+rest+'분':''):rest+'분';
}
function progressMetric(title,value){
 const row=make('div','monthly-progress-metric');
 row.append(make('span','',title),make('strong','',value));
 return row;
}
function progressSpan(period,day,start){
 if(/^\d{4}-/.test(period))return progressPeriods.month+' · '+studioMonthLabel(period);
 if(!day||period==='all')return progressPeriods[period];
 const label=(value,weekday)=>new Date(value+'T00:00:00Z').toLocaleDateString('ko-KR',{timeZone:'UTC',month:'long',day:'numeric',...(weekday&&{weekday:'short'})});
 return progressPeriods[period]+' · '+(start&&start!==day?label(start)+' – ':'')+label(day,true);
}
// Owner-written lines only. A missing or cleared line leaves no space.
function encouragementLines(pair){
 return ['en','ko'].filter(lang=>pair?.[lang]).map(lang=>{
  const text=make('p','',pair[lang]);text.lang=lang;return text;
 });
}
// Months with a record, newest first. The current month stays under This Month.
function paintProgressMonths(periods){
 const host=$('#myProgressMonths');if(!host)return;
 const months=Object.keys(periods).filter(key=>/^\d{4}-\d{2}$/.test(key)).sort().reverse();
 host.hidden=!months.length;
 host.replaceChildren(...months.map(key=>{const choice=make('button','',studioMonthLabel(key));choice.type='button';choice.dataset.progressPeriod=key;return choice}));
}
function paintProgress(){
 const selector=$('#myProgressPeriod'),host=$('#myProgressList'),details=$('#myProgressDetails'),note=$('#myProgressEncouragement');
 if(!progressSnapshot||!selector||!host)return;
 const {periods,day,starts,encouragements}=progressSnapshot;
 if(!periods[progressPeriod])progressPeriod=Object.keys(progressPeriods).find(key=>periods[key]);
 const values=periods[progressPeriod];if(!values)return;
 paintProgressMonths(periods);
 for(const choice of selector.querySelectorAll('[data-progress-period]')){
  choice.hidden=!periods[choice.dataset.progressPeriod];
  const chosen=choice.dataset.progressPeriod===progressPeriod;
  choice.setAttribute('aria-pressed',String(chosen));
  if(chosen&&$('#myProgressCurrent')){
   $('#myProgressCurrent').textContent=choice.textContent;
   $('#myProgressMenu>summary').setAttribute('aria-label','학습 성과 기간: '+choice.textContent);
  }
 }
 $('#myProgressSpan').textContent=progressSpan(progressPeriod,day,starts?.[progressPeriod]);
 const metrics=[['학습일',values.days+'일'],['완료 수업',values.lessons+'회'],['작성 일기',values.journals==null?'비공개':values.journals+'편']];
 // Total study time and three headline figures stay visible. The rest opens on request.
 const total=progressMetric('총 학습 시간',studyDuration(values.study_minutes));total.className+=' progress-total';
 host.replaceChildren(total,...metrics.map(([title,value])=>progressMetric(title,value)));
 $('#myProgressMoreList').replaceChildren(...practiceMetrics(values).map(([name,count])=>progressMetric(name,count==null?'—':count+'회')),
  ...(values.study_areas?studyAreaNames.map(([area,name])=>progressMetric(name,studyDuration(area==='materials'?(values.study_areas.materials||0)+(values.study_areas.notes||0):values.study_areas[area]))):[]));
 note.replaceChildren(...encouragementLines(encouragements?.[progressPeriod]?.[values.days?'recorded':'empty']));
 note.hidden=!note.childElementCount;
 if(details)details.hidden=progressPeriod!=='this_week'||!details.childElementCount;
}
$('#myProgressPeriod')?.addEventListener('click',event=>{
 const choice=event.target.closest('[data-progress-period]');if(!choice)return;
 progressPeriod=choice.dataset.progressPeriod;reviewProgressMonth='';
 paintProgress();paintReviewPath();
 const menu=$('#myProgressMenu');if(menu){menu.open=false;menu.querySelector('summary').focus({preventScroll:true})}
});
// Shared 5R tracker and labels; the two review stores keep their own schedules.
const reviewStages=Object.freeze([
 {number:'①',name:'Review',description:'첫 복습'},
 {number:'②',name:'Reiterate',description:'반복 복습'},
 {number:'③',name:'Retain',description:'기억 유지'},
 {number:'④',name:'Reconsolidate',description:'기억 확립'},
 {number:'⑤',name:'Remembered',description:'기억 완성'}
].map(stage=>Object.freeze(stage)));
const reviewPathTitle='Review Path';
function mistakeReviewStageLabel(index){const stage=reviewStages[index]||reviewStages[0];return stage.number+' '+stage.name}
function mistakeReviewStageName(item){const index=item.mastered?reviewStages.length-1:Number(item.review_stage);return mistakeReviewStageLabel(index)}
function reviewStageTracker(counts,onSelect,selected=null){
 const wrap=make('div','review-stage-wrap'),grid=make('div','review-stage-grid');
 grid.setAttribute('role','group');grid.setAttribute('aria-label',reviewPathTitle);
 reviewStages.forEach((stage,index)=>{
  const control=button('','secondary review-stage-button',()=>onSelect(index));
  control.dataset.reviewStage=String(index);
  control.setAttribute('aria-pressed',String(selected===index));
  const count=String(counts?.[index]??0);
  const number=make('span','review-stage-number',stage.number),label=make('span','review-stage-label',stage.name),description=make('span','review-stage-description',stage.description);
  number.setAttribute('aria-hidden','true');control.append(number,label,description,make('span','review-stage-count',count));
  control.setAttribute('aria-label',mistakeReviewStageLabel(index)+' '+stage.description+' '+count);
  grid.append(control);
 });
 wrap.append(grid);return wrap;
}
// The review lists filter the same cohorts as the overview: a current period or a saved month.
function reviewMonthSelect(onChange){
 const select=make('select','review-month-select');
 select.setAttribute('aria-label','학습 기간');select.title='Today · This Week · This Month: 저장하거나 복습한 표현 / 월: 저장한 달 기준';
 select.onchange=()=>onChange(select.value);return select;
}
function paintReviewMonths(select,months,selected='all'){
 const keys=[...new Set([...(months||[]),selected])].filter(key=>/^\d{4}-(0[1-9]|1[0-2])$/.test(key)).sort().reverse();
 select.replaceChildren(...[['all','전체 기간'],['today','Today'],['this_week','This Week'],['month','This Month']].map(([key,text])=>new Option(text,key)));
 for(const key of keys)select.add(new Option(studioMonthLabel(key),key));
 select.value=selected;
}
let reviewProgressOwner='',reviewProgressKind='vocab',reviewProgressMonth='';
// Follow the period chosen above unless the learner picks one saved month.
function paintMistakeProgress(snapshot,cohorts){
 const progress=$('#reviewPathOverview');paintReviewPath=()=>{};
 if(!progress||!snapshot||!studioLearningInteractive())return;
 const identity=qaIdentity();
 if(reviewProgressOwner!==identity){reviewProgressOwner=identity;reviewProgressKind='vocab';reviewProgressMonth=''}
 const groups=cohorts||{mistake:{all:snapshot.stages}};
 if(!groups[reviewProgressKind])reviewProgressKind='mistake';
 const box=make('section'),header=make('div','progress-summary-head'),controls=make('div','review-period-controls'),tracker=make('div');
 box.id='mistakeProgress';
 const kinds=make('div','studio-segments');kinds.setAttribute('role','group');kinds.setAttribute('aria-label','복습 노트');
 for(const [key,label] of [['vocab','단어장'],['mistake','오답노트']])if(groups[key]){
  // The same notebook icons as Reader. The name stays available to assistive technology.
  const choice=notebookAction(button('','secondary',()=>{reviewProgressKind=key;paint()}),key,label);
  choice.dataset.reviewKind=key;kinds.append(choice);
 }
 const month=make('select','review-month-icon');month.setAttribute('aria-label','저장한 달 선택');month.title='저장한 달';
 month.onchange=()=>{reviewProgressMonth=month.value;paint()};
 const clear=button('','secondary review-month-clear',()=>{reviewProgressMonth='';paint();month.focus()});
 function paint(){
  const group=groups[reviewProgressKind]||{},months=Object.keys(group).filter(key=>/^\d{4}-/.test(key)).sort().reverse();
  if(reviewProgressMonth&&!months.includes(reviewProgressMonth))months.unshift(reviewProgressMonth);
  month.replaceChildren(new Option('저장한 달',''),...months.map(key=>new Option(studioMonthLabel(key),key)));
  month.value=reviewProgressMonth;month.hidden=!months.length;
  clear.hidden=!reviewProgressMonth;
  if(reviewProgressMonth){const label=studioMonthLabel(reviewProgressMonth);clear.textContent=label+' ×';clear.setAttribute('aria-label',label+' 선택 해제')}
  for(const choice of kinds.children)choice.setAttribute('aria-pressed',String(choice.dataset.reviewKind===reviewProgressKind));
  // A past month without saved items is empty, not all records.
  const period=reviewProgressMonth||(group[progressPeriod]||/^\d{4}-/.test(progressPeriod)?progressPeriod:'all');
  tracker.replaceChildren(reviewStageTracker(group[period]||[0,0,0,0,0],index=>{
   if(reviewProgressKind==='vocab')void window.StudioLearningInsights?.review(index,period);
   else void openMyMistakes('',String(index),period);
  }));
 }
 paintReviewPath=paint;
 controls.append(clear,kinds,month);header.append(make('h3','',reviewPathTitle),controls);
 box.append(header,tracker);progress.append(box);paint();
}
// Unfinished homework leads as the largest card. Otherwise keep the chosen order, even when
// one item is complete. References are not daily assignments.
function paintTodayLearning(d){
 const list=$('#todayLearningList'),references=$('#learningReferenceList'),identity=qaIdentity();
 list.replaceChildren();references.replaceChildren();
 const task=(parent,{title,detail,fn,icon,action='열기',tone='reference',state='',accept=null,prompt=false,lead=false})=>{
  const row=make('div','admin-row today-learning-row'),info=make('div','today-learning-info'),label=make('span','today-learning-label',title);
  if(lead)row.classList.add('today-homework-lead');
  row.dataset.learningTone=tone;if(icon)label.dataset.actionIcon=icon;
  info.append(label);
  if(state){const badge=make('span','homework-state',({not_started:'시작 전',in_progress:'작성 중',completed:'완료'})[state]||'');badge.dataset.homeworkState=state;info.append(badge)}
  row.append(info);
  if(fn){const open=button(action,(lead?'primary':'secondary')+' compact-action',()=>{if(identity===qaIdentity())fn()});row.append(open)}
  if(accept)row.append(accept);
  if(detail){const snippet=make('p','tiny today-learning-detail'+(prompt?' today-learning-prompt':''),detail);snippet.title=detail;row.append(snippet)}
  parent.append(row);return row;
 };
 const journalState=d.journal_status??(d.journal_done?'completed':'');
 const journalDraft=journalState==='in_progress'&&d.journal_draft_id;
 const topic=d.day&&d.journal_prompt?.day===d.day?d.journal_prompt:null;
 const journalTopic=topic?.topic?.trim()||d.topic?.trim();
 const interactive=studioLearningInteractive(),assigned=interactive&&topic?.topic?.trim();
 // The question stays under the heading. An assigned topic opens from one button.
 const plainTopic=assigned?'':journalTopic;
 const journal=task(list,{title:'오늘의 일기',detail:plainTopic||studioLearningPrompts.journal,prompt:!plainTopic,
  fn:assigned||!interactive?null:()=>view('studentJournalPage',false,{journalPane:journalDraft?'entry:'+journalDraft:'new'}),
  icon:'note',action:journalDraft?'이어쓰기':'일기 쓰기',tone:'journal',state:journalState});
 if(assigned)journal.append(studioJournalActions(()=>{
  if(identity===qaIdentity()&&journal.isConnected&&studioLearningInteractive())
   view('studentJournalPage',false,{journalPane:{mode:'topic',day:d.day}});
 }));
 if(Number.isInteger(d.insights?.vocab_due)&&interactive){
  const due=d.insights.vocab_due;
  task(list,{title:'오늘의 복습',detail:due?'복습할 표현 '+due+'개':studioLearningPrompts.review,prompt:!due,fn:()=>void window.StudioLearningInsights?.review(),icon:'repeat',action:due?'복습하기':'복습 보기',tone:'review'});
 }
 const unfinished=!!d.homework?.text?.trim()&&!d.homework.completed;
 if(d.homework?.text?.trim()){
  const homework=task(list,{title:'Homework',detail:d.homework.text,fn:()=>showLessonNote(d.homework.booking,d.homework.date,{noteId:d.homework.note_id,homework:true}),icon:'todo',action:homeworkActionLabel(d.homework.completed?'completed':d.homework.status),tone:'homework',state:d.homework.status,accept:homeworkAcceptControl(d.homework.note_id,d.homework.accepted),lead:unfinished});
  if(unfinished)list.prepend(homework);
 }else task(list,{title:'Homework',detail:studioLearningPrompts.homework,prompt:true,icon:'todo',tone:'homework',
  fn:interactive?()=>openLearningTaskForm(d.insights?.next_lesson?.date):null,action:studioTaskAddLabel});
 if(d.recent_note?.booking)task(references,{title:'최근 수업 노트',detail:d.recent_note.title,fn:()=>showLessonNote(d.recent_note.booking,d.recent_note.date),icon:'note'});
 if(d.expiring_count)task(references,{title:'Reader 문서 만료 예정',detail:'7일 이내 '+d.expiring_count+'개',fn:()=>{view('teacherReaderPage');const lib=$('#readerLibrary');if(!lib.open)$('#readerLibraryOpen').click()},icon:'folder'});
 $('#learningReferences').hidden=!references.childElementCount;
 $('#todayLearning').hidden=false;
}
async function refreshLearningOverview(){
 clearLearningOverview();const seq=learningOverviewSequence,identity=qaIdentity();
 if(!canUseVocabulary()||local)return;
 const current=()=>seq===learningOverviewSequence&&identity===qaIdentity()&&currentStudioView==='myLessons';
 const status=$('#learningOverviewStatus');status.textContent='학습 현황 불러오는 중…';
 try{await window.StudioStudyTime?.flush();if(!current())return;const d=await api('learning/overview');if(!current())return;
  paintLearningTasks(d.tasks||[]);window.StudioLearningInsights?.paint(d);window.StudioTenMinutes?.paint(d);paintTodayLearning(d);
  // Keep the learner's choice for the day. A new day opens on its own overview.
  const opened=identity+'|'+d.day;
  if(progressOwner!==opened){progressOwner=opened;progressPeriod=d.progress_default||'today';reviewProgressMonth=''}
  progressSnapshot={periods:d.progress_periods||{month:d.progress},day:d.day,starts:d.progress_starts,encouragements:d.encouragements};paintProgress();paintMistakeProgress(d.mistake_progress,d.review_cohorts);
  $('#myProgressOverview').hidden=false;status.textContent='';
 }catch(e){if(current())status.textContent=e.message}
}
// Returning to Overview updates the figures without clearing an unfinished task.
async function refreshLearningProgress(){
 if(!progressSnapshot||!canUseVocabulary()||local)return;
 const seq=learningOverviewSequence,identity=qaIdentity();
 const current=()=>seq===learningOverviewSequence&&identity===qaIdentity()&&currentStudioView==='myLessons'&&!!progressSnapshot;
 try{await window.StudioStudyTime?.flush();if(!current())return;const d=await api('learning/overview');if(!current())return;
  progressSnapshot={periods:d.progress_periods||{month:d.progress},day:d.day,starts:d.progress_starts,encouragements:d.encouragements};paintProgress();
  window.StudioLearningInsights?.exams(d);
 }catch{}
}
// Beside the garden, the opened figures lie over the cards below, so anything outside or Escape folds them.
// Phones keep them in the page flow.
(function(){
 const over=matchMedia('(min-width:650px)');
 const opened=()=>over.matches&&document.querySelector('#myProgressMore[open]');
 const outside=e=>{const more=opened();if(more&&!e.target.closest?.('.learning-study-grid'))more.open=false};
 document.addEventListener('pointerdown',outside);
 document.addEventListener('focusin',outside);
 document.addEventListener('keydown',e=>{
  const more=opened();
  if(e.key!=='Escape'||!more||e.defaultPrevented||document.querySelector('dialog[open],#myProgressMenu[open]'))return;
  const inside=more.contains(document.activeElement);more.open=false;if(inside)more.querySelector('summary').focus({preventScroll:true});
 });
})();
async function openMyMistakes(onlyId='',initialStage='all',initialMonth='all'){
 if(!canUseVocabulary()||local)return;
 if(!studioLearningInteractive()){
  learningOpen('오답노트','practice');
  learningBody.append(learningContentState('empty',window.studioSelectedStudentPreview?'학생의 개인 복습 기록은 미리보기에 표시되지 않아요.':'샘플 화면에는 저장된 오답이 없어요.'));return;
 }
 const identity=qaIdentity(),epoch=learningOpen('오답노트','practice'),host=learningBody;
 const current=()=>epoch===learningEpoch&&identity===qaIdentity();
 const status=make('p','tiny','불러오는 중…'),list=make('div'),filters=make('div','mistake-review-tabs');
 let archive=initialStage==='4'?true:null,request=0,stage=initialStage,month=initialMonth;
 const tracker=make('div','mistake-stage-tracker'),reset=button('All Steps','secondary',()=>{stage='all';void paint()});
 const period=make('div','review-period-controls'),monthSelect=reviewMonthSelect(value=>{month=value;onlyId='';disposeInlineStudy(list);list.replaceChildren();tracker.replaceChildren();filters.hidden=true;status.textContent='불러오는 중…';void paint()});
 period.append(monthSelect);period.hidden=true;
 const reviewButton=button('복습','secondary',()=>switchList(false));
 const archiveButton=button('Archive','secondary',()=>switchList(true));
 filters.setAttribute('role','group');filters.setAttribute('aria-label','오답노트 목록');
 filters.append(reviewButton,archiveButton,reset);filters.hidden=true;reset.hidden=true;
 status.setAttribute('role','status');host.append(filters,period,tracker,status,list);
 function switchList(next){
  if(!current()||(archive===next&&!onlyId&&stage==='all'))return;
  onlyId='';archive=next;stage='all';
  void paint();
 }
 function chooseStage(index){
  onlyId='';stage=String(index);
  if(index===4)archive=true;
  void paint();
 }
 async function paint(){
  const sequence=++request;
  try{
   const data=await api('learning/mistakes'+(month==='all'?'':'?month='+encodeURIComponent(month)));if(!current()||sequence!==request)return;
   // Archive includes every saved item; selecting a stage also shows scheduled, not-yet-due items.
   const items=data.items.filter(x=>(!onlyId||x.id===onlyId)&&!studioDeletePending(x.id));
   const due=r=>!r.mastered&&r.next_review<=data.today;
   const active=items.filter(r=>!r.mastered&&(!r.archived||due(r)));
   if(archive===null)archive=!!onlyId&&!active.length&&!!items.length;
   const pool=archive?items:stage==='all'?active:items.filter(r=>!r.mastered);
   const results=pool.filter(r=>stage==='all'||String(r.review_stage)===stage),count=items.length;
   const counts=data.progress.stages;
   paintReviewMonths(monthSelect,data.months,month);period.hidden=false;
   const focused=tracker.contains(document.activeElement);
   tracker.replaceChildren(reviewStageTracker(counts,chooseStage,stage==='all'?null:Number(stage)));
   if(focused&&stage!=='all')tracker.querySelector('[data-review-stage=\"'+stage+'\"]').focus();
   reset.hidden=stage==='all';
   reviewButton.textContent='복습 '+active.length;
   archiveButton.textContent='Archive '+count;
   reviewButton.setAttribute('aria-pressed',String(!archive));
   archiveButton.setAttribute('aria-pressed',String(archive));
   filters.hidden=false;
   disposeInlineStudy(list);list.replaceChildren();
   status.textContent='';
   for(const r of results.sort((a,b)=>Number(!!a.mastered)-Number(!!b.mastered)||String(a.next_review).localeCompare(String(b.next_review)))){
    const row=make('section','card notebook-mistake-row'),header=make('div','notebook-practice-heading');
    const source=['vocab','mistake'].includes(r.source_kind)?'영작 연습':studioJournalLabels.diary;
    header.append(make('p','tiny',(r.manual?'':source+' · ')+r.source_day+' · '+(mistakeReviewStageName(r)+(r.mastered?'':' · '+(due(r)?'오늘 복습':'다음 복습 '+r.next_review)))));
    row.append(header);
    if(r.manual){
     row.append(notebookOriginLine(r));
     if(r.source_prompt)row.append(make('p','notebook-prompt',r.source_prompt));
    }
    for(const [kind,label,value] of [['before','Before Edit',r.before],['after','After Edit',r.after]]){
     if(!value)continue;
     const block=make('div','mistake-'+kind);
     block.append(make('span','tiny',label),make('p','mistake-expression',value));
     row.append(block);
    }
    const answer=row.querySelector('.mistake-after .mistake-expression');
    const practice=answer?notebookPractice('오답노트',answer):null;
    const actions=make('div','board-actions notebook-mistake-actions');
    const menu=make('details','notebook-mistake-menu'),summary=studioMoreControl(make('summary'),'오답노트 더보기','더보기'),options=make('div','notebook-mistake-options');
    menu.append(summary,options);
    const closeMenu=bindStudioDropdown(menu,options);
    function action(label,callback,style='secondary'){
     return button(label,style,async()=>{
      if(!current()||!row.isConnected||actions.hasAttribute('aria-busy'))return;
      if(menu.open)closeMenu(true);
      actions.setAttribute('aria-busy','true');
      try{await callback()}
      catch(e){if(current())status.textContent=e.message}
      finally{actions.removeAttribute('aria-busy')}
     });
    }
    if(due(r)){
     for(const [label,remembered] of [['다시 연습',false],['기억했어요',true]]){
      actions.append(action(label,async()=>{
       await api('learning/mistakes',{action:'review',id:r.id,remembered});
       if(current())await paint();
       if(currentStudioView==='myLessons')void refreshLearningOverview();
      }));
     }
    }
    if(r.manual)actions.append(action(r.after?'수정':'다듬기',()=>{
     openMistakeSaveDialog(r.before,()=>{
      if(current()&&row.isConnected)void paint();
     },r,{id:r.id,after:r.after,reason:r.explanation});
    }));
    if(r.after)options.append(notebookLabel(action('표현 저장',async()=>{
     if(r.after.length>200)throw Error('단어장은 200자 이하의 표현을 저장할 수 있어요. 이 문장은 오답노트에서 복습할 수 있습니다.');
     const saved=await api('studio/action',{action:'vocab_add',account:student.id,expression:r.after,
      meaning:(r.explanation||'').slice(0,1000),...(r.manual?notebookItemOrigin(r):{})});
     if(current())notebookSavedNotice('vocab',!!saved.already_saved);
    }),'vocab'));
    options.append(action('삭제',async()=>{
     const identity=qaIdentity();
     studioUndoableDelete(r.id,{
      paint:()=>{if(current())void paint()},
      commit:async()=>{
       if(identity!==qaIdentity())return;
       await api('learning/mistakes',{action:'delete',id:r.id});
       if(currentStudioView==='myLessons')void refreshLearningOverview();
      },
      failed:e=>{if(current())setStudioNotice(status,e.message,'error')}
     });
    },'danger'));
    actions.append(menu);
    if(practice)row.append(practice);
    if(r.explanation){
     const point=studioLearningPoint(r.manual?'Learning Points':'Learning Point');
     point.append(studioFeedbackNote(r.explanation,'mistake-learning-point',{learning:true}));row.append(point);
    }
    if(practice)attachExpressionWriting(row,practice.querySelector('.source-study-actions'),r,current,{kind:'mistake',practice});
    row.append(actions);list.append(row);
   }
   if(!results.length)list.append(learningContentState('empty',onlyId&&!count?'표현을 찾을 수 없어요.':stage!=='all'?'이 단계의 복습 항목이 없어요.':count?'복습할 표현이 없어요. 전체 기록은 Archive에서 볼 수 있어요.':month!=='all'?'선택한 기간에 저장된 복습 항목이 없어요.':studioLearningPrompts.review));
   pageStudentCards(list,5);
   list.querySelector('.student-compact-pager')?.addEventListener('click',()=>{for(const row of list.querySelectorAll('.notebook-mistake-row[hidden]'))row.querySelectorAll('.source-study-tools').forEach(tools=>tools.closePractice?.())});
  }catch(e){if(current()&&sequence===request)status.textContent=e.message}
 }
 await paint();
}
for(const label of document.querySelectorAll('#notesPanel [data-notebook-label]'))notebookLabel(label,label.dataset.notebookLabel);
$('#myMistakesOpen').onclick=()=>void openMyMistakes();
function selectNotebookPane(pane){
 const root=$('#notesPanel');if(!root?.querySelector('[data-notebook-pane]'))return;
 if(activeInlineStudy&&root.contains(activeInlineStudy))suspendInlineStudy();
 for(const control of root.querySelectorAll('[data-notebook-pane]')){
  const selected=control.dataset.notebookPane===pane;
  control.setAttribute('aria-pressed',String(selected));
  document.getElementById(control.getAttribute('aria-controls')).hidden=!selected;
 }
 window.studioNotes?.paneChanged(pane);
}
for(const control of document.querySelectorAll('[data-notebook-pane]'))control.onclick=()=>selectNotebookPane(control.dataset.notebookPane);

function openReadAloud(title,text,inlineParent=null,richSource=null,options={}){
 text=String(text||'');if(!text.trim())return;
 const inline=!!inlineParent,epoch=inline?learningEpoch:learningOpen(title,'readaloud'),identity=qaIdentity();let dead=false,player=null,readingState='idle',activeTarget=null,lastTarget=null,followEvents=null;
 let seekControl=null;const diaryReader=options.diaryReader===true;const panel=make('div','learning-practice'+(inline?' inline-study read-inline':'')+(diaryReader?' diary-speech-compact':'')),controls=make('div','read-aloud-settings'),actions=make('div','learning-actions'),status=make('p','message');
 status.setAttribute('role','status');
 const liveSource=options.liveSource,wordSource=options.wordSource,source=richSource||make('p','read-aloud-passage',text),{speed,voice,volume}=createStudyAudioSettings();
 for(const [label,el] of [['속도',speed],['음성',voice],['음량',volume]]){const l=make('label','',label);l.append(el);controls.append(l)}
 const releaseVoiceOptions=bindStudyVoiceOptions(voice,false);if(inline&&!options.externalReadingSize&&!wordSource&&!options.hideHeading)panel.append(make('h3','',diaryReader?'Reader':'Read Aloud · 읽어주기'));panel.append(controls);panel.append(actions,status);if(!richSource&&!liveSource&&!wordSource)panel.append(source);(inlineParent||learningBody).append(panel);
 const current=()=>!dead&&(!options.isCurrent||options.isCurrent())&&(inline?panel.isConnected&&(canUseVocabulary()||qaIdentity()==='teacher'):epoch===learningEpoch)&&identity===qaIdentity();
 const follow=createStudyReadingFollow({target:()=>activeTarget,enabled:()=>current()&&isStudyPlaybackActive(readingState),onChange:()=>paintFollow()});
 const back=button('읽던 위치로 가기','secondary reader-follow-position',()=>{
  if(!current())return;
  if(isStudyPlaybackActive(readingState)){if(activeTarget)follow.returnToTarget();return}
  if(!lastTarget)return;
  studyScrollTarget(lastTarget,null,{force:true});returnTarget.returned();
 });
 studyIcon(back,'target','읽던 위치로 가기');
 const shown=target=>!!target&&!!studyFollowElement(target)?.isConnected&&!!target.getClientRects().length;
 const returnTarget=createStudyReturnTarget({control:back,follow,
  reading:()=>isStudyPlaybackActive(readingState),
  ready:()=>current()&&shown(isStudyPlaybackActive(readingState)?activeTarget:lastTarget),
  away:()=>!studyReadingTargetVisible(lastTarget),
  // The player can sit in a short panel that scrolls away with its own text.
  onPaint:(reading,available)=>{
   const box=back.closest('.reader-control-dock')?.getBoundingClientRect();
   const reachable=!box||floatingReader===dock||box.bottom>0&&box.top<innerHeight;
   back.classList.toggle('study-return-floating',available&&!reachable);
  }});
 function paintFollow(){returnTarget.paint()}
 function resetFollowing(){followEvents?.abort();followEvents=null;activeTarget=null;follow.resume();paintFollow()}
 function scrollWord(target){
  activeTarget=lastTarget=target;paintFollow();
  studyFollowPlayback(target,readingState,follow);
 }
 const highlight=wordSource?mappedSpeechHighlighter(wordSource,scrollWord):liveSource?visibleSpeechHighlighter(liveSource,text,scrollWord):richSource?richSpeechHighlighter(source,scrollWord):speechHighlighter(source,scrollWord),supported=true;if(richSource&&!liveSource)text=highlight.text||text;
 const resumeSource=!local&&!config.review&&identity.startsWith('student:')&&studioLearningInteractive()?options.resumeSource:null;
 const anchors=resumeSource&&liveSource?.length?StudioReadingPosition.textAnchor(text,liveSource):null;
 const position=StudioReadingPosition.create({text,source:resumeSource,valid:()=>identity===qaIdentity(),
   read:async source=>(await api('learning/position?'+new URLSearchParams(source))).position,
   write:source=>api('learning/position',source,undefined,{keepalive:true}),onRestore:async offset=>{
    if(!current()||!offset)return;
    // A material can have text and an attachment. Only its most recent part
    // may move the viewport; each part still retains its own playback offset.
    const latest=await api('learning/position?'+new URLSearchParams({kind:resumeSource.kind,id:resumeSource.id})).then(r=>r.position).catch(()=>null);
    if(!current()||position.interacted||position.offset!==offset||readingState!=='idle'||latest?.part!==resumeSource.part)return;
    if(anchors)anchors.restore(offset);else studyScrollTarget(highlight.show(offset));
    status.textContent='이전 읽기 위치 복원됨';
   }});
 const manual=anchors?StudioReadingPosition.trackManual({roots:()=>liveSource,active:()=>current()&&readingState==='idle',
   locate:anchors.locate,save:position.update,onGesture:position.ignoreRestore,flush:position.flush}):null;
 const play=speechControlIcon('play','읽어주기',()=>{if(!current()||!player)return;if(!speechPlaybackRunning(player.state)&&inline&&!activateInlineStudy(panel))return;toggleSpeechPlayback(player,()=>{status.textContent='';player.start(text,null,{offset:position.start()})})},true),stop=speechControlIcon('stop','정지',()=>{player?.stop();status.textContent=''});actions.append(play,stop);
 const dock=buildStudyDock('Reader',actions,speed.parentElement,options.settings?.()||[]);
 dock.dataset.studyTitle='Reader · '+title;
 const row=dock.querySelector('.reader-dock-row');
 const dockTitle=row.querySelector('.reader-dock-title');
 if(inline)dockTitle.remove();else dockTitle.title=title;
 const level=make('output','',volume.value+'%');
 volume.addEventListener('input',()=>level.textContent=volume.value+'%');
 volume.parentElement.append(level);
 row.querySelector('.reader-dock-settings').before(voice.parentElement,volume.parentElement,back);
 controls.remove();
 const readingSize=options.externalReadingSize||wordSource?null:studyReadingSizeControl(()=>liveSource?.length?liveSource:[source]);
 if(readingSize){row.insertBefore(readingSize.element,back);readingSize.refresh()}
 seekControl=diarySeekControl(dock,actions);dock.append(status);
 // A narrow player keeps full-size buttons and offers the 10-second steps in its settings.
 const skips=[...actions.querySelectorAll('.speech-skip')],skipTools=make('div','study-skip-tools');
 for(const skip of skips)skip.dataset.speechAction='skip';
 let narrow=false;
 const sizer=typeof ResizeObserver==='function'?new ResizeObserver(()=>{
  const next=dock.clientWidth>0&&dock.clientWidth<376;
  if(next===narrow||!dock.clientWidth)return;
  narrow=next;
  if(narrow){skipTools.append(...skips);studySettingsHost(dock.querySelector('.reader-dock-settings')).prepend(skipTools)}
  else{actions.append(...skips);skipTools.remove()}
 }):null;
 sizer?.observe(dock);
panel.classList.add('reader-panel');if(source.parentNode===panel)source.before(dock);else panel.append(dock);offerStudyDock(dock);
 function paint(state){
  readingState=state;options.onPlaybackState?.(state);
  if(state==='playing'&&activeTarget)studyFollowPlayback(activeTarget,state,follow);
  if(state==='idle'||state==='paused')void position.flush();
  if(state==='idle')resetFollowing()
  else if(!followEvents){followEvents=new AbortController();bindStudyFollowGestures(document,follow,{pane:()=>studyFollowPane(studyFollowElement(activeTarget)),capture:true,signal:followEvents.signal})}
  paintFollow();
  paintSpeechPlaybackButton(play,state);play.disabled=!supported;stop.disabled=state==='idle';}paint('idle');
 if(supported)player=createSelectableSpeech({allowDeviceFallback:false,prefetchAzure:true,onProgress:seekControl?.update,synth:window.speechSynthesis||{cancel(){}},createUtterance:t=>new SpeechSynthesisUtterance(t),configure:u=>{const lang=(u.text.match(/[가-힣]/g)||[]).length>(u.text.match(/[A-Za-z]/g)||[]).length?'ko-KR':'en-US';const all=speechSynthesis.getVoices();u.voice=all.find(v=>v.voiceURI===voice.value)||all.find(v=>v.lang===lang&&v.localService)||all.find(v=>v.lang===lang)||null;u.lang=u.voice?.lang||lang;u.rate=Number(speed.value);u.volume=Number(volume.value)/100;},onState:paint,onWord:pos=>{if(!current())return;if(pos!==null&&pos!==undefined)position.update(pos);if(!highlight.show(pos)){activeTarget=null;paintFollow()}},onNoBoundary:()=>{if(current())status.textContent='이 음성은 단어 위치를 제공하지 않습니다.'},onError:()=>{if(current())status.textContent='음성 재생에 실패했습니다. 다른 음성을 선택해 주세요.'}},voice,speed,volume,status);else status.textContent='이 브라우저에서는 읽어주기를 지원하지 않습니다.';seekControl?.bind(player);
 const control={suspend(){void position.flush();player?.stop();resetFollowing();highlight.clear();status.textContent='';undockReader(dock)},dispose(){readingSize?.clear();manual?.dispose();anchors?.dispose();returnTarget.dispose();sizer?.disconnect();void position.flush();dead=true;undockReader(dock);player?.dispose?player.dispose():player?.stop();resetFollowing();highlight.clear();releaseVoiceOptions()}};if(inline)registerInlineStudy(panel,control);else activePractice=control;
}
// Read-only sources mount a single player on demand and release it on close.
let passagePlayerId=0;
function passagePractice(title,roots,options={}){
 const owner=qaIdentity(),wrap=make('div','source-study-tools'),bar=make('div','source-study-actions'),tools=make('div','source-study-player');
 tools.id='passage-player-'+(++passagePlayerId);
 const canShadow=options.shadowing!==false;
 const controls=studyPracticeControls(tools,options.selectionRoots||(()=>roots),render,{shadowing:canShadow});
 const {launcher,close}=controls;
 let panel=null;
 const current=()=>wrap.isConnected&&!wrap.hidden&&owner===qaIdentity()&&(owner==='teacher'||canUseVocabulary())&&(!options.isCurrent||options.isCurrent());
 function reset(){
  disposeInlineStudy(tools);tools.replaceChildren();panel=null;
  options.group?.release(wrap);
 }
 function render(next,selected,previous){
  if(!next){reset();return}
  if(!current())return false;
  options.prepare?.();
  const source=roots.filter(node=>node.isConnected&&!node.hidden);
  const visible=source.map(root=>root.matches('textarea,input')?root.value:root.innerText||root.textContent).join('\n\n').trim();
  const passage=options.text?.()??visible;
  if(!passage.trim())return false;
  if(previous)reset();
  options.group?.activate(wrap);
  if(next==='Reader'){
   openReadAloud(title,passage,tools,null,{liveSource:source,diaryReader:true,hideHeading:true,isCurrent:current,...options.reader});
  }else{
   const target=selected||options.shadowText||passage;
   panel=openPractice(title,target,selected?[]:options.examples||[],false,true,tools,null,true,null,{
    liveSource:target===visible?source:null,hideHeading:true,seek:!!options.seek,externalReadingSize:!!options.externalReadingSize,isCurrent:current
   });
   if(options.edit)tools.append(button('연습 문장 편집','secondary',()=>{
    if(!current()||!canUseVocabulary())return;
    close();options.edit(target);
   }));
  }
  if(canShadow)mountStudyModeAction(tools,controls,next);
 }
 wrap.closePractice=close;
 wrap.pronounce=()=>{
  if(!current())return;
  controls.startShadowing();
  panel?.playExpression?.();
 };
 wrap.setDisabled=disabled=>{launcher.disabled=disabled&&!controls.mode};
 wrap.setPracticeHidden=hidden=>{if(hidden)close();launcher.hidden=hidden};
 bar.append(launcher);
 wrap.append(bar,tools);return wrap;
}
// Related passages share one active player. Folding a different section
// must leave the current one alone.
function passagePracticeGroup(onStart){
 let active=null;
 function stop(scope){
  if(active&&(!scope||scope.contains(active)))active.closePractice();
 }
 return {
  stop,
  activate(tools){stop();onStart?.();active=tools},
  release(tools){if(active===tools)active=null}
 };
}
function speakingPassages(valid){
 const group=passagePracticeGroup(()=>{
  for(const audio of document.querySelectorAll('audio'))audio.pause();
 });
 function mount(heading,source,{title=heading?.textContent,save=true,origin=notebookOrigin('manual'),...options}={}){
  const study=passagePractice(title,[source],{
   ...options,group,seek:true,reader:{externalReadingSize:true},isCurrent:valid
  });
  study.classList.add('speaking-passage');
  if(save&&canUseVocabulary()&&studioLearningInteractive()){
   const row=make('div','speaking-passage-heading');
   heading.before(row);row.append(heading);
   source.after(notebookSelectionTools([source],origin,{
    bookmarkHost:row,wholePost:source.textContent.trim()
   }),study);
  }else source.after(study);
  return study;
 }
 return {stop:group.stop,mount};
}
function notebookPractice(title,expression,examples=[]){
 const text=expression.textContent;
 const wrap=passagePractice(title,[expression],{examples,isCurrent:()=>!expression.hidden&&canUseVocabulary()});
 wrap.classList.add('notebook-practice');
 expression.classList.add('notebook-pronounce');expression.tabIndex=0;
 expression.setAttribute('role','button');expression.title='발음 듣기';
 expression.setAttribute('aria-label',text+' · 발음 듣기');
 expression.addEventListener('click',()=>{
  if(window.getSelection()?.toString()&&window.getSelection().containsNode(expression,true))return;
  wrap.pronounce();
 });
 expression.addEventListener('keydown',event=>{
  if(event.key==='Enter'||event.key===' '){event.preventDefault();if(!event.repeat)wrap.pronounce()}
 });
 return wrap;
}
// A single deliberate expansion for long text. Study tools expand the same
// DOM source before reading it; folding closes any active embedded player.
function expandableStudyText(root,container,{minLength=420,close=()=>{},card}={}){
 // Only the view is folded. The full text stays in the page. A shared journal shows short
 // writing whole, with its photos and stickers. Longer writing folds to five lines, with the
 // first photo kept visible on the right.
 if(!root||(!card&&(root.textContent.trim().length<=minLength||root.querySelector('img,video,table'))))return ()=>{};
 let open=false,whole=false,measured='';
 const toggle=button('','study-text-expand',()=>open?fold():expand());
 const first=card&&root.querySelector('img:not([data-journal-sticker],[data-journal-sticker] img)');
 const photo=first?make('img','community-photo-preview'):null;
 if(photo){photo.src=first.src;photo.alt=first.alt;root.before(photo)}
 const preview=on=>{root.classList.toggle('community-text-preview',on);if(photo)photo.hidden=!on};
 function show(){
  preview(!open);
  studioFoldControl(toggle,open);
 }
 function fold(){close();open=false;measured='';show();measure()}
 function expand(){if(!toggle.hidden){open=true;show()}}
 function measure(){
  if(!card||whole||open||!root.clientWidth)return;
  // Measure again only when the available width or the text size changes.
  const size=root.clientWidth+'/'+getComputedStyle(root).fontSize;
  if(size===measured)return;
  measured=size;preview(true);
  toggle.hidden=root.scrollHeight<=root.clientHeight+1;
  preview(!toggle.hidden);
 }
 // The gallery shows each entry whole, as in the writer's own journal.
 expand.showWhole=on=>{
  whole=on;
  if(on){preview(false);toggle.hidden=true}
  else{toggle.hidden=false;fold()}
 };
 container.append(toggle);fold();
 if(card){
  new ResizeObserver(measure).observe(root);
  root.addEventListener('click',event=>{
   if(toggle.hidden||!root.classList.contains('community-text-preview')||getSelection()?.toString()||event.target.closest('a,button,input,select'))return;
   expand();
  });
 }
 return expand;
}
function startRecordingClock(status,seconds=30){const started=performance.now();const format=s=>String(Math.floor(s/60)).padStart(2,'0')+':'+String(s%60).padStart(2,'0');const update=()=>{const s=Math.min(seconds||Infinity,Math.floor((performance.now()-started)/1000));status.textContent='녹음 중 · '+format(s)+(seconds?' / '+format(seconds):'');if(seconds)status.style?.setProperty('--recorded',s/seconds);};update();return setInterval(update,200);}
// Each practice surface owns one capture. Late permission grants and delayed
// stop events must never touch a replacement recording or another owner's UI.
// A caller that records many times can lend one microphone stream instead of asking again.
function createStudyRecorder(status,{durationMs=29000,clockSeconds=30,onError,onStream,
 openStream=()=>navigator.mediaDevices.getUserMedia({audio:true}),
 closeStream=stream=>stream.getTracks().forEach(track=>track.stop())}={}){
 let active=null;
 function release(session){
  if(active===session)active=null;
  clearTimeout(session.timer);
  clearInterval(session.clock);
  if(status?.dataset)delete status.dataset.recording;
  if(session.stream)closeStream(session.stream);
  session.stream=null;
 }
 function stop(){
  if(active?.recorder?.state==='recording')active.recorder.stop();
 }
 function dispose(){
  const session=active;
  if(!session)return;
  active=null;
  try{if(session.recorder?.state==='recording')session.recorder.stop()}
  finally{release(session)}
 }
 async function start(valid,prepare,finish){
  if(active)return false;
  const session=active={};
  try{
   if(globalThis.studioSampleSession){
    if(!valid()){release(session);return false}
    prepare();
    session.recorder=studioSampleRecorder(status,(blob,duration)=>{
     if(active!==session)return;
     release(session);if(valid())finish(blob,duration);
    });
    session.timer=setTimeout(()=>{if(active===session)stop()},durationMs);
    return true;
   }
   session.stream=await openStream();
   if(active!==session||!valid()){release(session);return false}
   prepare();
   const chunks=[],recorder=session.recorder=new MediaRecorder(session.stream);
   recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
   if(onError)recorder.onerror=()=>{if(active!==session)return;release(session);onError();};
   recorder.onstop=()=>{
    if(active!==session)return;
    release(session);
    finish(new Blob(chunks,{type:recorder.mimeType}),Date.now()-started);
   };
   const started=Date.now();
   recorder.start();
   if(status?.dataset&&clockSeconds)status.dataset.recording='true';
   session.clock=startRecordingClock(status,clockSeconds);
   onStream?.(session.stream);
   session.timer=setTimeout(()=>{if(active===session)stop()},durationMs);
   return true;
  }catch(error){
   const current=active===session;
   release(session);
   if(current)throw error;
   return false;
  }
 }
 return {start,stop,dispose,get state(){return active?.recorder?.state},get capturing(){return !!active?.recorder}};
}

function paintRecordButton(b,recording=false,again=false){b.classList.add('practice-record');b.dataset.recording=recording?'true':'false';const label=recording?'녹음 종료':again?'다시 녹음':'녹음';b.replaceChildren(make('span','practice-record-label',label));b.setAttribute('aria-label',label);b.title=label;}
function pronunciationBand(n){if(typeof n!=='number'||!Number.isFinite(n))return null;return n>=95?0:n>=85?1:n>=75?2:n>=60?3:n>=40?4:5;}
const pronunciationComments=[
 ['Excellent!','매우 자연스러운 발음이에요.','말의 흐름이 매우 자연스러워요.','원문을 매우 충실하게 읽었어요.'],
 ['Very good!','발음이 명확해요.','말의 흐름이 명확하고 매끄러워요.','원문을 대부분 정확히 읽었어요.'],
 ['Good effort!','조금만 다듬으면 더 자연스러워요.','조금만 다듬으면 더 매끄럽게 읽을 수 있어요.','원문과 비교하며 빠진 부분을 확인해 보세요.'],
 ['Keep practicing!','해당 단어의 발음을 다시 연습해 보세요.','문장을 의미 단위로 나누어 다시 읽어 보세요.','빠뜨린 단어를 확인하고 문장을 다시 읽어 보세요.'],
 ['Needs more practice','원어민 음성을 천천히 듣고 따라 해 보세요.','원어민 음성을 천천히 듣고 말의 흐름을 따라 해 보세요.','원문을 한 문장씩 확인하며 읽어 보세요.'],
 ['Try again','음절을 나누어 천천히 발음해 보세요.','짧은 구절로 나누어 천천히 다시 읽어 보세요.','원문을 한 단어씩 확인하며 다시 읽어 보세요.']
];
function groupedPronunciationTips(tips){const groups=new Map(),other=[];for(const value of tips||[]){const text=String(value).replace(/\s*\(\s*\d+(?:\.\d+)?\s*\/\s*100\s*\)/g,'');const ix=text.indexOf(' — ');if(ix<0){if(!other.includes(text))other.push(text);continue}const names=text.slice(0,ix).trim(),advice=text.slice(ix+3).trim();if(!groups.has(advice))groups.set(advice,new Set());for(const name of names.split(',').map(x=>x.trim()).filter(Boolean))groups.get(advice).add(name)}return [...Array.from(groups,([advice,names])=>Array.from(names).join(', ')+' — '+advice),...other]}
function renderPronunciationFeedback(feedback,data,previous,actions=null){
 feedback.replaceChildren();if(!actions)feedback.append(make('h3','','발음 피드백'));feedback.classList.add('pronunciation-results');

 const metrics=data.metrics||{},summary=make('div','pronunciation-summary'),details=make('details','pronunciation-details'),detailList=make('div','pronunciation-detail-list');
 details.append(make('summary','','평가 자세히 보기'),detailList);
 for(const [key,label,column] of [['accuracy','발음 정확도',1],['fluency','유창성',2],['completeness','완성도',3]]){
  const band=pronunciationBand(metrics[key]);if(band===null)continue;const comment=pronunciationComments[band],row=make('div','pronunciation-comment');
  row.dataset.band=String(band);row.append(make('span','pronunciation-label',label),make('span','pronunciation-band',comment[0]));summary.append(row);
  const detail=make('div','pronunciation-metric-detail');detail.append(make('span','pronunciation-label',label),make('p','',comment[column]));detailList.append(detail);
 }
 if(summary.children.length)feedback.append(summary);
 const before=pronunciationBand(previous?.accuracy),after=pronunciationBand(metrics.accuracy);
 if(before!==null&&after!==null){const text=after<before?'이전보다 발음이 좋아졌어요.':after===before?'이전과 비슷한 발음 수준을 유지하고 있어요.':'이번에는 발음이 이전보다 덜 명확하게 인식됐어요.';feedback.append(make('p','pronunciation-comparison',text))}
 const tips=groupedPronunciationTips(data.tips);
 // The Reader's selected word has one compact action row, shared by all tips.
 let selectedWord='',selectionLabel=null,listenWord=null;
 const wordButtons=[];
 if(actions){
  const wordTools=make('div','pronunciation-word-tools');wordTools.hidden=true;
  selectionLabel=make('strong','pronunciation-selected-word');
  listenWord=button('듣기','secondary compact-action',()=>selectedWord&&actions.listen(selectedWord));
  studyIcon(listenWord,'play','선택 단어 듣기');
  wordTools.append(selectionLabel,listenWord);
  if(actions.save)wordTools.append(notebookDialogButton('vocab',()=>selectedWord&&actions.save(selectedWord)));
  feedback.append(wordTools);
  function chooseWord(word,kind){
   selectedWord=word;selectionLabel.textContent=word;
   for(const b of wordButtons)b.setAttribute('aria-pressed',String(b.dataset.word===word&&b.dataset.kind===kind));
   wordTools.hidden=false;actions.locate(word,kind);
  }
  actions={...actions,chooseWord};
 }
 function tipRow(tip,compact){
  const row=make('div','pronunciation-tip'),ix=tip.indexOf(' — ');let advice=tip;
  if(ix>=0){
   const names=tip.slice(0,ix).split(',').map(x=>x.trim()).filter(Boolean),shown=compact?names.slice(0,4):names;advice=tip.slice(ix+3);
   if(actions){
    const kind=advice.startsWith('원문에 없는 단어')?'inserted':advice.startsWith('빠진 단어')?'omitted':'practice';
    row.dataset.kind=kind;row.append(make('span','pronunciation-kind',kind==='inserted'?'추가된 단어':kind==='omitted'?'누락된 단어':'발음 연습'));
    const links=make('div','pronunciation-tip-words');
    for(const word of shown){
     const b=button(word,'pronunciation-word',()=>actions.chooseWord(word,kind));b.dataset.word=word;b.dataset.kind=kind;b.setAttribute('aria-pressed','false');b.title=kind==='inserted'?'원문에 없는 단어':word+' · 원문에서 확인';wordButtons.push(b);links.append(b);
    }
    if(shown.length<names.length)links.append(make('span','tiny','외 '+(names.length-shown.length)+'개'));row.append(links);
   }else row.append(make('p','pronunciation-tip-words',shown.join(' · ')+(shown.length<names.length?' 외 '+(names.length-shown.length)+'개':'')));
  }
  row.append(studioFeedbackNote(advice,'pronunciation-tip-advice',{learning:true}));return row;
 }
 if(tips.length){const focus=studioLearningPoint('Learning Points');focus.classList.add('pronunciation-focus');for(const tip of tips.slice(0,3))focus.append(tipRow(tip,true));feedback.append(focus);
  const remaining=[...tips.slice(0,3).flatMap(t=>{
   const ix=t.indexOf(' — ');if(ix<0)return [];const names=t.slice(0,ix).split(',').map(x=>x.trim());
   return names.length>4?[names.slice(4).join(', ')+t.slice(ix)]:[];
  }),...tips.slice(3)];
  if(remaining.length){const more=make('details','pronunciation-details');more.append(make('summary','','추가 개선 팁 ('+remaining.length+'개)'));for(const tip of remaining)more.append(tipRow(tip,false));feedback.append(more)}
 }
 if(detailList.children.length)feedback.append(details);
 feedback.append(make('p','tiny','자동 평가 결과는 실제 발음과 차이가 있을 수 있습니다.'));
}
function confirmPronunciationTransfer(){return requestStudyNotice('shadowing')}
function openParallelReading(title,text){
 const epoch=learningOpen(title,'practice'),identity=qaIdentity();let dead=false,busy=null,speechEnabled=false,player=null;const rows=[],toolbars=[],chooser=shadowSegmentNavigation('문단');let listeningText='',listeningKey='',highlight=null,highlightOffset=0,selectedRow=null,dock=null,seekControl=null,dockListen=null,dockRecord=null,dockFeedback=null,dockAudio=null;
 const panel=make('div','learning-practice parallel-reading');learningBody.append(panel);const anchor=make('div','reading-anchor');anchor.tabIndex=-1;panel.append(anchor);
 const {speed,volume,voice}=createStudyAudioSettings();
 const speechStatus=make('p','message');const supported=true;
 const releaseVoiceOptions=bindStudyVoiceOptions(voice,true);
 function current(){return !dead&&epoch===learningEpoch&&identity===qaIdentity()}
 function paint(){chooser.disabled=!!busy;const state=player?.state||'idle';for(const t of toolbars)t.stop.disabled=state==='idle';for(const r of rows)r.update();if(selectedRow&&dockListen){dockRecord.dataset.recording=selectedRow.record.dataset.recording;dockListen.disabled=selectedRow.listen.disabled;paintSpeechPlaybackButton(dockListen,selectedRow.listen.dataset.playbackState==='stopped'?'idle':selectedRow.listen.dataset.playbackState,{play:'듣기'});for(const [proxy,actual] of [[dockRecord,selectedRow.record],[dockFeedback,selectedRow.assess]]){proxy.disabled=actual.disabled;proxy.textContent=actual.textContent;proxy.setAttribute('aria-label',actual.getAttribute('aria-label')||actual.textContent.trim());proxy.title=proxy.getAttribute('aria-label')}dockAudio.disabled=selectedRow.audio.hidden||!!busy;dockAudio.textContent=selectedRow.audio.paused?'녹음 듣기':'녹음 일시정지';}}
 function pauseRecordings(except){for(const r of rows)if(r.audio!==except)r.audio.pause()}
 function speak(t,reader,base,key){if(!supported||busy||!current())return;pauseRecordings();player?.stop();highlight?.clear();highlight=reader;highlightOffset=base;listeningKey=key;listeningText=t;speechStatus.textContent='';player.start(t)}
 if(supported)player=createSelectableSpeech({allowDeviceFallback:true,onProgress:(...args)=>seekControl?.update(...args),synth:window.speechSynthesis||{cancel(){}},createUtterance:t=>new SpeechSynthesisUtterance(t),configure:u=>configureStudyUtterance(u,voice,speed,volume),onState:paint,onWord:pos=>highlight?.show(pos==null?null:highlightOffset+pos),onNoBoundary:()=>{if(current())speechStatus.textContent='이 음성은 단어 위치를 제공하지 않습니다.'},onComplete:()=>{if(current())gardenCredit('listen',listeningText,identity)},onError:()=>{if(current())speechStatus.textContent='음성 재생에 실패했습니다. 다시 시도해 주세요.'}},voice,speed,volume,speechStatus);
 function toolbar(top){const box=make('div','passage-toolbar'),actions=make('div','learning-actions');const stop=speechControlIcon('stop','정지',()=>player?.stop());actions.append(stop);box.append(actions);toolbars.push({stop});if(top){const controls=make('div','learning-controls'),sl=make('label','','속도'),vl=make('label','','음량'),el=make('label','','영어 음성');sl.append(speed);vl.append(volume);el.append(voice);controls.append(sl,vl);controls.append(el);box.append(controls);box.append(speechStatus)}return box}
 const legacy=toolbar(true),actions=legacy.querySelector('.learning-actions'),controls=legacy.querySelector('.learning-controls');
 chooser.onchange=()=>{selectedRow=rows[Number(chooser.value)]||null;selectedRow?.mark();paint()};
 dockListen=speechControlIcon('play','듣기',()=>selectedRow?.listen.click());dockRecord=button('녹음','secondary',()=>selectedRow?.record.click());dockFeedback=button('Feedback','secondary',()=>selectedRow?.assess.click());dockAudio=button('녹음 듣기','secondary',()=>{const audio=selectedRow?.audio;if(!audio||audio.hidden)return;if(audio.paused)audio.play().catch(()=>{});else audio.pause();paint()});for(const b of [dockListen,dockRecord,dockFeedback,dockAudio])b.disabled=true;
 for(const b of [dockAudio,dockFeedback])b.dataset.studySecondary='';studyIcon(dockRecord,'mic','녹음');actions.prepend(dockListen);actions.append(dockRecord,dockAudio,dockFeedback);
 dock=buildStudyDock('Shadowing',actions,speed.parentElement,[controls],[chooser,speechStatus]);dock.classList.add('shadow-control-dock');dock.dataset.studyTitle='Shadowing · '+title;seekControl=diarySeekControl(dock);seekControl.bind(player);panel.append(dock);offerStudyDock(dock);
 function chooseRow(entry){dockReader(dock);selectedRow=entry;chooser.value=String(rows.indexOf(entry));paint()}
 const paragraphs=String(text||'').split(/\r?\n\s*\r?\n|\r?\n/).map(p=>p.trim()).filter(Boolean);
 for(const [i,p] of paragraphs.entries()){
  const row=make('section','reading-row'),left=make('div','reading-copy'),right=make('div','shadow-panel');const passage=make('p','learning-passage',p);left.append(make('p','tiny','Paragraph '+(i+1)),passage);right.append(make('h3','','따라 말하기 연습'));row.append(left,right);panel.append(row);
  const partRanges=/[A-Za-z]/.test(p)&&!/[가-힣]/.test(p)?speechSlices(p,500,45):[],parts=partRanges.map(r=>r.text),reader=parts.length?speechHighlighter(passage,target=>studyFollowPlayback(target,player?.state)):null;
  if(!parts.length){right.append(make('p','tiny','영어 연습 문장이 없습니다.'));continue}
  const select=shadowSegmentNavigation('연습 구간',parts.length);right.append(select);
  const audio=make('audio');audio.controls=true;audio.hidden=true;audio.preload='none';audio.volume=Number(volume.value)/100;audio.playbackRate=Number(speed.value);const status=make('p','message'),feedback=make('div','learning-feedback'),actions=make('div','learning-actions');const recorder=createStudyRecorder(status);let recordingPart=0,pending=false;const recordings=new Map();
  const selected=()=>Number(select.value)||0;const state=()=>recordings.get(selected());
  const listen=speechControlIcon('play','듣기',()=>{chooseRow(entry);const t=parts[selected()];const key=i+':'+selected();if(listeningKey===key&&speechPlaybackRunning(player?.state))player.pause();else if(listeningKey===key&&player?.state==='paused')player.resume();else speak(t,reader,partRanges[selected()].start,key)});
  const record=button('● 녹음','secondary',async()=>{if(recorder?.state==='recording'){recorder.stop();return}if(busy||!current())return;chooseRow(entry);if(!window.studioSampleSession&&(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)){status.textContent='HTTPS 및 마이크 권한을 확인해 주세요.';return}busy=entry;pending=true;paint();try{player?.stop();pauseRecordings();if(!await recorder.start(current,()=>{recordingPart=selected();entry.mark()},(blob,elapsed)=>{pending=false;if(busy===entry)busy=null;if(!current())return;const prior=recordings.get(recordingPart);if(prior?.url)URL.revokeObjectURL(prior.url);recordings.set(recordingPart,{blob,url:URL.createObjectURL(blob),previous:prior?.metrics||prior?.previous});if(blob.size>100&&elapsed>=2000)gardenCredit('shadow',parts[recordingPart],identity);status.textContent='';showPart();paint()}))return;pending=false;paint()}catch(e){pending=false;if(busy===entry)busy=null;if(current()){status.textContent='마이크를 사용할 수 없습니다.';paint()}}});
  const assess=button('Feedback','secondary',async()=>{const item=state(),part=selected();if(!item?.blob||!speechEnabled||busy||!current())return;chooseRow(entry);busy=entry;paint();if(!await confirmPronunciationTransfer()||!current()){if(busy===entry)busy=null;if(current())paint();return;}status.textContent='발음 분석 중…';try{const encoded=await recordingWav(item.blob);if(!current())return;const data=await learningApi('pronunciation',{reference:parts[part],audio:encoded,consent:true});if(!current())return;item.result=data;item.metrics=data.metrics;showFeedback(item);status.textContent=''}catch(e){if(current())status.textContent=e.message}finally{if(busy===entry)busy=null;if(current())paint()}});
  function showFeedback(item){feedback.replaceChildren();if(item?.result)renderPronunciationFeedback(feedback,item.result,item.previous)}
  function showPart(){audio.pause();const item=state();if(item?.url){audio.src=item.url;audio.hidden=false}else{audio.removeAttribute('src');audio.load();audio.hidden=true}showFeedback(item)}
  let markedShadow=null;
  const entry={audio,listen,record,assess,mark(){clearMarkedShadow(markedShadow);markedShadow=markShadowSource([passage],parts[selected()])},update(){const recording=recorder?.state==='recording';select.disabled=!!busy;listen.disabled=!!busy||!supported;record.disabled=!!busy&&!(busy===entry&&recording&&!pending);paintRecordButton(record,recording,!!state()?.blob);paintSpeechPlaybackButton(listen,listeningKey===i+':'+selected()?player?.state||'idle':'idle',{play:'듣기'});assess.disabled=!!busy||!state()?.blob||!speechEnabled;assess.title=speechEnabled?'':'발음 평가 서비스 준비 중';audio.controls=!busy},dispose(){clearMarkedShadow(markedShadow);recorder.dispose();audio.pause();audio.removeAttribute('src');for(const item of recordings.values())if(item.url)URL.revokeObjectURL(item.url);recordings.clear()}};
  rows.push(entry);chooser.setCount(rows.length);if(!selectedRow)selectedRow=entry;select.onchange=()=>{if(busy)return;chooseRow(entry);player?.stop();entry.mark();status.textContent='';showPart();paint()};audio.addEventListener('play',()=>{if(busy){audio.pause();return}chooseRow(entry);player?.stop();pauseRecordings(audio);paint()});audio.addEventListener('pause',paint);audio.addEventListener('ended',paint);actions.append(listen,record,assess);right.append(actions,audio,status,feedback);
 }
 const readDone=make('div','garden-read');readDone.append(button('읽기 완료 ✓','secondary',()=>{gardenCredit('read',text,identity);readDone.querySelector('button').disabled=true}));panel.append(readDone);const bottom=make('div','bottom-tools');bottom.append(button('↑ Move to top','secondary',()=>{learningDialog.scrollTo({top:0,behavior:'smooth'});anchor.focus({preventScroll:true})}));panel.append(bottom);
 volume.oninput=()=>{for(const r of rows)r.audio.volume=Number(volume.value)/100};speed.onchange=()=>{for(const r of rows)r.audio.playbackRate=Number(speed.value)};
 activePractice={dispose(){dead=true;undockReader(dock);player?.dispose?player.dispose():player?.stop();for(const r of rows)r.dispose();releaseVoiceOptions()}};paint();learningApi('pronunciation').then(d=>{if(!current())return;speechEnabled=!!d.enabled;paint()}).catch(()=>{});
}

function sharedRecordingPlayer(parent,itemId,recording){
 if(!recording)return;parent.append(make('p','tiny','Shared recording · '+qaTimestamp(recording.created)),make('p','tiny',recording.reference));const audio=make('audio');audio.controls=true;audio.preload='none';audio.src=window.studioSampleSession?recording.sample_audio:'/api/studio/shared-recording/'+encodeURIComponent(itemId)+'?audio=1&v='+encodeURIComponent(recording.created);audio.setAttribute('aria-label','공유 녹음');parent.append(audio);
}
function studentRecordingShare(panel,item,identity,getBlob,getText,isCurrent){
 const box=make('div','shared-recording-box'),saved=make('div'),status=make('p','message');let busy=false,metadata=null,touched=false;const path='studio/shared-recording/'+encodeURIComponent(item.id);const valid=()=>isCurrent()&&identity===qaIdentity()&&canUseVocabulary()&&panel.isConnected;
 const share=button('녹음 공유','secondary',async()=>{const blob=getBlob(),text=getText();if(!valid()||!blob||busy)return;if(!confirm('이 녹음을 수업 담당자에게 공유할까요? 기존 공유 녹음은 교체되며 언제든지 삭제할 수 있습니다.'))return;busy=true;touched=true;refresh();status.textContent='녹음 저장 중…';try{const encoded=await recordingWav(blob);if(!valid())return;const r=await api(path,{action:'share',consent:true,reference:text,audio:encoded});if(!valid())return;metadata=r.recording;paint();status.textContent='녹음이 공유되었습니다.'}catch(e){if(valid())status.textContent=e.message}finally{busy=false;if(valid())refresh()}});
 function refresh(){share.disabled=busy||!getBlob()||local;share.hidden=!getBlob()}
 function paint(){saved.replaceChildren();if(!metadata)return;sharedRecordingPlayer(saved,item.id,metadata);saved.append(button('공유 녹음 삭제','secondary',async()=>{if(!valid()||busy||!confirm('공유 녹음을 삭제할까요?'))return;busy=true;touched=true;refresh();try{await api(path,{action:'delete'});if(valid()){metadata=null;paint();status.textContent='공유 녹음이 삭제되었습니다.'}}catch(e){if(valid())status.textContent=e.message}finally{busy=false;if(valid())refresh()}}))}
 box.append(make('p','tiny','공유한 녹음만 수업 담당자가 확인할 수 있습니다. 항목당 최신 1개가 저장됩니다.'),share,saved,status);panel.append(box);refresh();if(!local)api(path).then(r=>{if(valid()&&!touched){metadata=r.recording;paint()}}).catch(e=>{if(valid())status.textContent=e.message});return refresh;
}
function openPractice(title,text,examples=[],paragraphMode=false,_reserved=false,inlineParent=null,shareItem=null,shadowByDefault=false,diaryDay=null,options={}){if(paragraphMode)return openParallelReading(title,text);const documentMode=Array.isArray(options.sourceRanges),steps=!documentMode&&!diaryDay,inline=!!inlineParent,epoch=inline?learningEpoch:learningOpen(title,'practice'),identity=qaIdentity();let speechReady=false,assessing=false,recorderResultsDisclosure=null;const current=()=>!dead&&identity===qaIdentity()&&(!options.isCurrent||options.isCurrent())&&(inline?panel.isConnected&&(canUseVocabulary()||identity==='teacher'):epoch===learningEpoch);let refreshSharedRecording=()=>{};let listeningText='',blob=null,url=null,dead=false,recordingText='',previousAssessments=new Map();const panel=make('div','learning-practice'+(inline?' inline-study shadow-inline':'')+(diaryDay?' diary-speech-compact':'')+(documentMode?' reader-shadow-compact':''));(inlineParent||learningBody).append(panel);if(inline&&!documentMode&&!options.externalReadingSize&&!options.hideHeading)panel.append(make('h3','',diaryDay?'Shadowing':'Shadowing · 듣기 · 녹음 · Feedback'));const source=make('p','learning-passage',text),liveRoots=options.liveSource?.length?options.liveSource:null;if(!liveRoots)panel.append(source);const units=documentMode?options.sourceRanges:practiceUnits(options.selectedText||text,examples,false).flatMap(u=>speechSegments(u.text,150,28).map(t=>({text:t}))),candidates=units.map(u=>u.text);const select=shadowSegmentNavigation('연습 구간',units.length,{compact:documentMode||!!diaryDay});const selectedUnit=()=>units[Number(select.value)],selectedText=()=>selectedUnit()?.text||'';const selectedOffset=()=>documentMode?selectedUnit()?.start??null:null;panel.append(select);const selectedPassage=make('p','learning-selected-passage',liveRoots?'':selectedText());selectedPassage.hidden=true;panel.append(selectedPassage);const scrollWord=target=>studyFollowPlayback(target,player?.state);
 const liveHighlight=visibleSpeechHighlighter(liveRoots||[source],text,scrollWord),sourceReader=liveRoots?null:speechHighlighter(source,scrollWord);let reader=sourceReader,readerBase=0,markedShadow=null;function clearShadowMark(){clearMarkedShadow(markedShadow);markedShadow=null}function markCurrent(){clearShadowMark();markedShadow=markShadowSource(liveRoots||[source],selectedText(),documentMode?text:null,selectedOffset())}function selectReader(t){clearShadowMark();reader?.clear();if(liveRoots||(!String(text).includes(t)&&String(text).replace(/\s/gu,'').includes(t.replace(/\s/gu,'')))){readerBase=0;reader={clear:liveHighlight.clear,show:pos=>liveHighlight.show(pos,t,selectedOffset())};selectedPassage.hidden=true;return}readerBase=String(text).indexOf(t);selectedPassage.hidden=readerBase>=0;if(readerBase>=0)reader=sourceReader;else{readerBase=0;selectedPassage.textContent=t;reader=speechHighlighter(selectedPassage,scrollWord)}}selectReader(selectedText());if(!candidates.length){panel.append(make('p','tiny','영어 문장이 없습니다.'));return}const controls=make('div','learning-controls');const {speed,volume,voice}=createStudyAudioSettings();const vl=make('label','','음량');vl.append(volume);const spl=make('label','','속도');spl.append(speed);controls.append(spl,vl);panel.append(controls);const voiceLabel=make('label','','영어 음성');voiceLabel.append(voice);panel.append(voiceLabel);
 const releaseVoiceOptions=bindStudyVoiceOptions(voice,true);const status=make('p','message'),actions=make('div','learning-actions'),feedback=make('div','learning-feedback'),audio=make('audio');audio.controls=true;audio.hidden=true;audio.preload='none';const recordingResults=documentMode?make('div','reader-shadow-recording-results'):null,recordingNotice=documentMode?make('p','tiny reader-shadow-recording-notice','임시 녹음 · 구간 이동 또는 닫기 시 삭제'):null;if(recordingResults)recordingResults.hidden=true;
 const feedbackReveal=options.feedbackView?button('결과 보기','secondary',()=>options.feedbackView.reveal()):null;
 const syncFeedbackReveal=()=>{if(feedbackReveal)feedbackReveal.hidden=options.feedbackView.drawer.hidden||options.feedbackView.drawer.open};
 if(feedbackReveal){feedbackReveal.hidden=true;feedbackReveal.setAttribute('aria-controls',options.feedbackView.drawer.id);options.feedbackView.drawer.addEventListener('toggle',syncFeedbackReveal)}function paintRecordingResults(){if(!recordingResults)return;const ready=!!blob?.size&&recorder?.state!=='recording';recordingResults.hidden=!ready;assess.hidden=!ready;audio.hidden=!ready;}function paintPracticeRecord(recording=false,again=false){paintRecordButton(record,recording,again);if(documentMode)record.title=(record.getAttribute('aria-label')||record.textContent)+' · 임시 녹음, 구간 이동 또는 닫기 시 삭제'}function resetFeedback(){feedback.replaceChildren();if(diaryDay)feedback.hidden=true;options.feedbackView?.reset();syncFeedbackReveal();if(diaryDay){feedback.append(make('h3','','Feedback'),studioFeatureDescription('녹음 후 발음 피드백을 누르면 맞춤 발음 피드백을 볼 수 있어요.'))}}resetFeedback();const recorder=createStudyRecorder(status);const speakSupported=true;let player=null,seekControl=null;const listenLabel=steps?'모범 예시 듣기':'듣기',listen=speechControlIcon('play',listenLabel,()=>{if(!player||!current())return;if(!speechPlaybackRunning(player.state)&&player.state==='paused'&&inline&&!activateInlineStudy(panel))return;toggleSpeechPlayback(player,()=>startListening(selectedText()))},steps),stop=speechControlIcon('stop','정지',()=>{if((diaryDay||documentMode)&&recorder?.state==='recording')recorder.stop();player?.stop();if(diaryDay||documentMode)audio.pause()});function paintPlayback(state){stop.disabled=state==='idle'&&!((diaryDay||documentMode)&&recorder?.state==='recording');if(steps)stop.hidden=stop.disabled;paintSpeechPlaybackButton(listen,state,{play:listenLabel})}paintPlayback('idle');if(speakSupported)player=createSelectableSpeech({allowDeviceFallback:!!diaryDay||!!options.seek,onProgress:(diaryDay||options.seek)?(...args)=>seekControl?.update(...args):undefined,synth:window.speechSynthesis||{cancel(){}},createUtterance:t=>new SpeechSynthesisUtterance(t),configure:u=>configureStudyUtterance(u,voice,speed,volume),onState:paintPlayback,onWord:pos=>reader.show(pos==null?null:readerBase+pos),onNoBoundary:()=>{if(!dead)status.textContent='이 음성은 단어 위치를 제공하지 않습니다.'},onComplete:()=>{if(!dead&&identity===qaIdentity())gardenCredit('listen',listeningText,identity)},onError:()=>{if(!dead)status.textContent='음성 재생에 실패했습니다. 다시 시도해 주세요.'}},voice,speed,volume,status);function startListening(t){if(!current()||(inline&&!activateInlineStudy(panel)))return;if(!player){status.textContent='이 브라우저는 영어 음성 재생을 지원하지 않습니다.';return}if(recorder?.state==='recording'||record.disabled)return;audio.pause();status.textContent='';listeningText=t;player.stop();selectReader(t);player.start(t)}select.onchange=()=>{if(!current()||(inline&&!activateInlineStudy(panel)))return;player?.stop();selectReader(selectedText());markCurrent();if(documentMode)dockReader(shadowDock);resetFeedback();if(blob){audio.pause();audio.removeAttribute('src');audio.load();audio.hidden=true;if(url)URL.revokeObjectURL(url);url=null;blob=null;assess.disabled=true;refreshSharedRecording();}paintRecordingResults();if(documentMode)paintPracticeRecord();status.textContent=''};const record=button('● 녹음','secondary',async()=>{if(recorder?.state==='recording'){recorder.stop();return}if(!current()||(inline&&!activateInlineStudy(panel)))return;if(!window.studioSampleSession&&(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder)){status.textContent='이 기기에서는 녹음을 지원하지 않습니다. HTTPS와 마이크 권한을 확인해 주세요.';return}if(selectedText().length>500){status.textContent='500자 이하 연습 구간을 선택해 주세요.';return}record.disabled=true;select.disabled=true;listen.disabled=true;try{player?.stop();audio.pause();
if(!await recorder.start(current,()=>{recordingText=selectedText();markCurrent()},(recording,elapsed)=>{player?.stop();if(diaryDay||documentMode)stop.disabled=true;voice.disabled=false;if(!current())return;if(url)URL.revokeObjectURL(url);blob=recording;if(blob.size>100&&elapsed>=2000)gardenCredit('shadow',recordingText,identity);url=URL.createObjectURL(blob);audio.src=url;audio.hidden=false;if(recorderResultsDisclosure)recorderResultsDisclosure.open=true;paintPracticeRecord(false,true);select.disabled=false;record.disabled=false;listen.disabled=false;assess.disabled=!blob.size||(!diaryDay&&!speechReady);refreshSharedRecording();paintRecordingResults();status.textContent=blob.size?'':'녹음이 비어 있어요. 다시 녹음해 주세요.';resetFeedback()}))return;if(diaryDay||documentMode)stop.disabled=false;refreshSharedRecording();select.disabled=true;listen.disabled=true;voice.disabled=true;paintPracticeRecord(true);record.disabled=false;assess.disabled=true;paintRecordingResults();if(documentMode)resetFeedback();}catch(e){if(current()){status.textContent='마이크를 사용할 수 없습니다.';record.disabled=false;select.disabled=false;listen.disabled=false}}});const assess=button('발음 피드백','secondary speech-feedback-action',async()=>{if(!blob?.size||assessing||recorder?.state==='recording'||(!diaryDay&&!speechReady)||!current()||(inline&&!activateInlineStudy(panel)))return;assessing=true;assess.disabled=true;record.disabled=true;select.disabled=true;if(!await confirmPronunciationTransfer()||!current()){assessing=false;if(current()){assess.disabled=false;record.disabled=false;select.disabled=false}return;}status.textContent='발음 분석 중…';try{const encoded=await recordingWav(blob);if(!current())return;const data=await learningApi('pronunciation',{reference:recordingText,audio:encoded,consent:true});if(!current())return;speechReady=true;const feedbackActions=options.feedbackView?{
 locate:(word,kind)=>{if(current())options.feedbackView.locate(word,kind,selectedUnit())},
 listen:word=>{if(!current()||assessing||recorder.state==='recording'||record.disabled||(inline&&!activateInlineStudy(panel)))return;audio.pause();player?.stop();clearShadowMark();reader?.clear();reader={clear(){},show(){}};listeningText=word;player?.start(word)},
 save:options.feedbackView.save?word=>{if(current())options.feedbackView.save(word)}:null
}:null;renderPronunciationFeedback(feedback,data,previousAssessments.get(recordingText),feedbackActions);feedback.hidden=false;options.feedbackView?.show(data,selectedUnit());syncFeedbackReveal();previousAssessments.set(recordingText,data.metrics);status.textContent=''}catch(e){if(current())status.textContent=e.message||'발음 평가를 완료하지 못했어요. 다시 시도해 주세요.'}finally{assessing=false;if(current()){assess.disabled=!blob?.size||recorder?.state==='recording'||(!diaryDay&&!speechReady);record.disabled=false;select.disabled=false}}});assess.disabled=true;paintPracticeRecord();if(diaryDay){assess.title='녹음한 뒤 사용할 수 있어요.';actions.append(record,stop,listen);(options.feedbackHost||actions).append(assess);}else if(documentMode){actions.append(listen,stop,record);assess.hidden=true;}else{actions.append(listen,record,assess);stop.classList.add('practice-step-stop');}audio.setAttribute('aria-label','내 녹음');panel.append(actions,audio,status);(options.feedbackView?.host||panel).append(feedback);const diaryResults=diaryDay?make('div','learning-actions diary-recording-actions'):null;if(diaryDay){panel.insertBefore(actions,controls);controls.append(speed.parentElement);const toolbar=make('div','diary-playback-toolbar');panel.insertBefore(toolbar,actions);toolbar.append(actions,controls);seekControl=diarySeekControl(toolbar);seekControl.bind(player);panel.insertBefore(audio,status);panel.insertBefore(diaryResults,status);}record.classList.add('diary-record-icon');if(diaryDay&&identity.startsWith('student:')){
 const saveRecording=button('녹음 저장','secondary',async()=>{
  if(!blob||recorder?.state==='recording'||!current())return;
  if(!confirm('이 녹음을 7 Days of Beatitudes에 비공개로 저장할까요?'))return;
  const captured=blob,reference=recordingText;saveRecording.disabled=true;
  try{const encoded=await recordingWav(captured);if(!current()||captured!==blob)return;const d=await studioJsonRequest('student/diary/recordings',{action:'save',day:diaryDay,entry_id:options.diaryEntryId||diaryDay,reference,audio:encoded,consent:true},undefined,{noStore:true,failureMessage:'녹음을 저장하지 못했어요.'});if(current())panel.closest('#studentJournalPage,dialog')?.querySelector('.diary-saved-recordings')?.dispatchEvent(new CustomEvent('diary-recordings-changed',{detail:{day:diaryDay,entry_id:options.diaryEntryId||diaryDay,items:d.items}}));if(current()&&captured===blob){status.textContent='7 Days of Beatitudes에 녹음이 저장되었어요.';saveRecording.dataset.saved='1'}}
  catch(err){if(current())status.textContent=err.message}
  finally{if(current())saveRecording.disabled=!blob||recorder?.state==='recording'||saveRecording.dataset.saved==='1'}
 });
 saveRecording.disabled=true;(diaryResults||actions).prepend(saveRecording);
 let previousBlob=null;refreshSharedRecording=()=>{if(previousBlob!==blob){previousBlob=blob;delete saveRecording.dataset.saved}saveRecording.disabled=!blob||recorder?.state==='recording'||saveRecording.dataset.saved==='1'};
}if(!shadowByDefault&&shareItem&&identity.startsWith('student:'))refreshSharedRecording=studentRecordingShare(panel,shareItem,identity,()=>recorder?.state==='recording'?null:blob,()=>recordingText,current);volume.oninput=()=>audio.volume=Number(volume.value)/100;audio.volume=.8;speed.onchange=()=>audio.playbackRate=Number(speed.value);audio.playbackRate=Number(speed.value);audio.addEventListener('play',()=>{if(inline&&!activateInlineStudy(panel)){audio.pause();return}dockReader(shadowDock);player?.stop()});const shadowDock=diaryDay?panel.querySelector('.diary-playback-toolbar'):make('div','reader-control-dock');shadowDock.classList.add('reader-control-dock','shadow-control-dock');if(documentMode)shadowDock.classList.add('reader-shadow-dock');shadowDock.setAttribute('role','region');shadowDock.setAttribute('aria-label','Shadowing controls');if(!diaryDay)panel.insertBefore(shadowDock,audio);
 const top=make('div','reader-dock-row');shadowDock.prepend(top);if(steps){shadowDock.classList.add('practice-steps');top.append(actions,select,status,stop)}else top.append(select,actions);
 const settings=studyDockSettings(shadowDock,top),settingsHost=studySettingsHost(settings);
 studyIcon(settings.querySelector('summary'),'settings','쉐도잉 재생 설정');settingsHost.append(spl,voiceLabel,vl);
 controls.remove();shadowDock.dataset.studyTitle='Shadowing · '+title;
 const practiceReadingSize=documentMode||options.externalReadingSize?null:studyReadingSizeControl(()=>liveRoots||[source]);
 if(practiceReadingSize){top.insertBefore(practiceReadingSize.element,settings);practiceReadingSize.refresh()}
 // The model voice plays from step 1. The label marks this player as the student's own take.
 if(steps)shadowDock.append(make('p','practice-take-label','내 녹음'),audio);
 if(diaryDay){
  const results=make('details','journal-practice-results'),summary=make('summary','','지난 연습');
  results.append(summary,audio,diaryResults,status);panel.append(results,feedback);
  // Saved takes can collapse. Pronunciation feedback stays outside this disclosure.
  recorderResultsDisclosure=results;
 }
 if(!diaryDay&&options.seek){seekControl=diarySeekControl(shadowDock,documentMode?actions:null);seekControl.bind(player);}
 if(documentMode){
  const pair=make('div','studio-action-group');
  pair.append(assess);
  if(feedbackReveal)pair.append(feedbackReveal);
  recordingResults.append(audio,pair,recordingNotice);
  shadowDock.append(recordingResults,status);
  paintRecordingResults();
 }
 panel.playExpression=()=>{if(current()&&!record.disabled&&recorder.state!=='recording')startListening(text)};
 offerStudyDock(shadowDock);actions.addEventListener('click',e=>{if(e.target.closest('button')&&current()&&(!inline||activeInlineStudy===panel))dockReader(shadowDock)});const control={suspend(){options.feedbackView?.clearMarks();undockReader(shadowDock);player?.stop();reader?.clear();clearShadowMark();audio.pause();if(recorder?.state==='recording')recorder.stop();else if(!recorder.capturing){recorder.dispose();record.disabled=false;select.disabled=false;listen.disabled=false}},dispose(){practiceReadingSize?.clear();dead=true;if(options.feedbackHost)assess.remove();options.feedbackView?.reset();if(feedbackReveal)options.feedbackView.drawer.removeEventListener('toggle',syncFeedbackReveal);feedback.remove();undockReader(shadowDock);player?.dispose?player.dispose():player?.stop();reader?.clear();clearShadowMark();recorder.dispose();audio.pause();audio.removeAttribute('src');if(url)URL.revokeObjectURL(url);releaseVoiceOptions()}};if(inline)registerInlineStudy(panel,control);else activePractice=control;if(documentMode)markCurrent();speechReady=false;(inline?inlineAssessment():learningApi('pronunciation')).then(d=>{if(!current())return;speechReady=!!d.enabled;assess.disabled=assessing||!blob?.size||recorder?.state==='recording'||(!diaryDay&&!speechReady);if(!speechReady)assess.title='발음 평가 서비스 준비 중'}).catch(()=>{if(current()&&diaryDay){assess.disabled=assessing||!blob?.size||recorder?.state==='recording';assess.title='Feedback을 눌러 발음 평가를 다시 시도해 주세요.'}});return panel;}
let studentMaterialOpenRequested=false,studentMaterialListOwner='',studentMaterialEpoch=0,studentMaterialData=null,studentMaterialSelected='',studentMaterialSourcePage=null,studentMaterialLessonFilter='',studentMaterialURL='',studentMaterialDetailEpoch=0,studentMaterialPage=1,studentMaterialSearchTimer;
function releaseMaterialPreview(){disposeInlineStudy($('#studentMaterialPreview'));$('#studentMaterialPreview').replaceChildren();if(studentMaterialURL){URL.revokeObjectURL(studentMaterialURL);studentMaterialURL=''}}
function clearStudentMaterials(preserveList=false){
 studentMaterialEpoch++;studentMaterialDetailEpoch++;clearTimeout(studentMaterialSearchTimer);studentMaterialData=null;studentMaterialSourcePage=null;studentMaterialOpenRequested=false;releaseMaterialPreview();$('#studentMaterialsList').replaceChildren();
 if(!preserveList){studentMaterialPage=1;studentMaterialSelected='';studentMaterialLessonFilter='';$('#studentMaterialsSearch').value='';setLearningListCollapsed($('#studentMaterialsPage'),false)}
}
function syncStudentMaterialListOwner(){
 const identity=qaIdentity();if(studentMaterialListOwner!==identity){clearStudentMaterials();studentMaterialListOwner=identity}
}
async function openMaterials(owner='',target='',sourcePage=null,lesson=''){const identity=qaIdentity();if(identity==='teacher'){if(owner)await openTeacherMaterials(owner,target);return}if(!identity.startsWith('student:'))return;if(learningDialog.open)learningDialog.close();syncStudentMaterialListOwner();if(currentStudioView!=='studentMaterialsPage')view('studentMaterialsPage');if((lesson||target)&&studentMaterialLessonFilter!==lesson){studentMaterialLessonFilter=lesson;studentMaterialPage=1;if(!target)studentMaterialSelected=''}if(target){studentMaterialSelected=target;studentMaterialSourcePage=sourcePage;studentMaterialOpenRequested=true}await refreshStudentMaterials(!!target)}
function appendMaterialPager(list,page,pages,change){if(pages<=1)return;const bar=make('div','board-actions');studioPager(bar,{page,total:pages},change,'compact');list.append(bar)}
// Common content state component. Retry is explicit and only for safe read operations.
function learningContentState(kind,title,detail='',retry=null){
 const box=make('div','studio-content-state');box.dataset.state=kind;box.dataset.noticeState=kind==='error'?'error':'info';box.setAttribute('role',kind==='error'?'alert':'status');
 const heading=make('p','studio-state-title',title);box.append(heading);
 if(detail)box.append(make('p','studio-state-detail',detail));
 if(kind==='loading'){const bar=make('div','studio-state-loading');bar.setAttribute('aria-hidden','true');bar.append(make('span'),make('span'));box.append(bar)}
 if(typeof retry==='function'){const control=button('다시 시도','secondary',retry);box.append(control)}
 return box;
}
function setLearningContentState(parent,kind,title,detail='',retry=null){parent.replaceChildren(learningContentState(kind,title,detail,retry))}
async function refreshStudentMaterials(jump=false){syncStudentMaterialListOwner();const epoch=++studentMaterialEpoch,identity=qaIdentity();studentMaterialDetailEpoch++;if(!identity.startsWith('student:')||currentStudioView!=='studentMaterialsPage')return;releaseMaterialPreview();setLearningContentState($('#studentMaterialPreview'),'loading','수업 자료를 불러오고 있어요.');try{const q=new URLSearchParams({page:String(studentMaterialPage),q:$('#studentMaterialsSearch').value});if(studentMaterialLessonFilter)q.set('lesson',studentMaterialLessonFilter);if(jump&&studentMaterialSelected)q.set('target',studentMaterialSelected);const data=await learningApi('materials?'+q);if(epoch!==studentMaterialEpoch||identity!==qaIdentity()||currentStudioView!=='studentMaterialsPage')return;studentMaterialPage=data.page;studentMaterialData=data;paintStudentMaterials()}catch(err){if(epoch===studentMaterialEpoch&&identity===qaIdentity()&&currentStudioView==='studentMaterialsPage'){setLearningContentState($('#studentMaterialsList'),'error','수업 자료를 불러오지 못했어요.',err.message,()=>refreshStudentMaterials(jump));$('#studentMaterialPreview').replaceChildren()}}}
function paintStudentMaterials(){
 if(!studentMaterialData||!qaIdentity().startsWith('student:'))return;
 const list=$('#studentMaterialsList'),rows=studentMaterialData.items.slice().sort((a,b)=>String(b.lesson_date||'').localeCompare(String(a.lesson_date||''))||String(b.lesson_start||'').localeCompare(String(a.lesson_start||'')));
 $('#studentMaterialsPage').classList.toggle('material-empty',!rows.length);
 if(!rows.length)setLearningListCollapsed($('#studentMaterialsPage'),false);
 if(!rows.some(r=>r.id===studentMaterialSelected)){studentMaterialSelected=rows[0]?.id||'';studentMaterialSourcePage=null;studentMaterialOpenRequested=false}
 list.replaceChildren();
 if(studentMaterialLessonFilter)list.append(button('모든 수업 자료','secondary',()=>{studentMaterialLessonFilter='';studentMaterialPage=1;studentMaterialSelected='';refreshStudentMaterials()}));
 function row(r,label=r.title,showType=true){
  const b=button('','teacher-list-row',()=>{
   studentMaterialSelected=r.id;studentMaterialSourcePage=null;studentMaterialOpenRequested=true;
   paintStudentMaterials();collapseLearningListOnMobile('studentMaterialsPage')
  });
  b.classList.toggle('selected',r.id===studentMaterialSelected);
  b.setAttribute('aria-current',r.id===studentMaterialSelected?'true':'false');
  b.append(make('span','material-list-title',label));
  if(showType&&r.attachment?.name)b.append(make('small','material-file-type',r.attachment.name.split('.').pop().toUpperCase()));
  return b;
 }
 // A repeated label is not proof of duplicate data. Group identical visible
 // titles on the same lesson date, keeping each original record selectable.
 const groups=new Map();
 for(const r of rows){
  const day=r.lesson_date||'일반 자료',type=r.attachment?.name?.split('.').pop().toUpperCase()||'';
  const key=JSON.stringify([day,String(r.title||'').trim(),type]);
  if(!groups.has(key))groups.set(key,{day,type,items:[]});
  groups.get(key).items.push(r);
 }
 let previousDay;
 for(const {day,type,items} of groups.values()){
  if(day!==previousDay){list.append(make('h3','material-month-heading',day));previousDay=day}
  if(items.length===1){list.append(row(items[0]));continue}
  const group=make('details','material-title-group'),summary=make('summary','teacher-list-row');
  summary.append(make('span','material-list-title',items[0].title),make('small','material-file-type',[type,items.length+'개'].filter(Boolean).join(' · ')));
  group.append(summary);
  for(const [i,r] of items.entries()){
   const label='자료 '+(i+1)+(r.created?' · '+qaTimestamp(r.created):'');
   group.append(row(r,label,false));
  }
  group.open=items.some(r=>r.id===studentMaterialSelected);
  list.append(group);
 }
 if(!rows.length)list.append(learningContentState('empty','수업 자료가 없습니다.'));
 appendMaterialPager(list,studentMaterialPage,studentMaterialData.pages,page=>{studentMaterialPage=page;studentMaterialSelected='';refreshStudentMaterials()});
 void loadSelectedStudentMaterial();
}
async function loadSelectedStudentMaterial(){const epoch=++studentMaterialDetailEpoch,identity=qaIdentity(),id=studentMaterialSelected;releaseMaterialPreview();if(!id){showStudentMaterial(null);return}setLearningContentState($('#studentMaterialPreview'),'loading','수업 자료를 불러오고 있어요.');try{const d=await learningApi('materials?id='+encodeURIComponent(id));if(epoch!==studentMaterialDetailEpoch||identity!==qaIdentity()||id!==studentMaterialSelected||currentStudioView!=='studentMaterialsPage')return;studentMaterialData.annotations=d.annotations||[];studentMaterialData.student_notes=d.student_notes||[];const requested=studentMaterialOpenRequested;studentMaterialOpenRequested=false;const targetPage=studentMaterialSourcePage;studentMaterialSourcePage=null;showStudentMaterial(d.item,{targetPage});if(requested&&isReaderAttachment(d.item?.attachment)&&(!String(d.item.text||'').trim()&&!d.item.rich?.includes('<img ')||Number.isInteger(targetPage)))void openLessonAttachment(d.item.attachment,null,{targetPage,materialId:d.item.id})}catch(e){if(epoch===studentMaterialDetailEpoch&&identity===qaIdentity()&&id===studentMaterialSelected&&currentStudioView==='studentMaterialsPage')setLearningContentState($('#studentMaterialPreview'),'error','자료를 열지 못했어요.',e.message,()=>loadSelectedStudentMaterial())}}
function mountMaterialPractice(r,title,content,part){
 const text=(content.innerText||content.textContent).trim();
 if(!text)return;
 const controls=passagePractice(title,[content],{reader:{
  resumeSource:{kind:'material',id:r.id,part},
  settings:part==='text'?()=>[studyTextReaderButton(title,text,notebookOrigin('material',r.id))]:null
 }});
 controls.classList.add('source-study-material');
 if(canUseVocabulary())content.after(notebookSelectionTools([content],notebookOrigin('material',r.id)),controls);
 else content.after(controls);
}
// All lesson-document entry points share the same authenticated Reader.
function isReaderAttachment(attachment){
 return /\.(pdf|docx|txt)$/i.test(attachment?.name||'');
}
async function openLearningFile(file,trigger,options={}){
 const identity=qaIdentity(),sourceView=currentStudioView;
 if(!identity||!window.teacherReader||!studioLearningInteractive())return;
 if(identity!==qaIdentity()||sourceView!==currentStudioView||(trigger&&!trigger.isConnected))return;
 const dialog=trigger?.closest('dialog');
 if(dialog?.id==='noteQuestionDialog'&&dialog.querySelector('textarea')?.value.trim()&&!confirm('작성 중인 질문을 닫고 파일을 열까요?'))return;
 // Navigation guards must run before closing a source dialog or importing.
 view('teacherReaderPage');
 if(qaIdentity()!==identity||currentStudioView!=='teacherReaderPage')return;
 if(dialog?.open)dialog.close();
 await window.teacherReader.importFile(file,null,options);
}
// Note lists carry only a file's name. Its contents load once, on first use.
async function attachmentBytes(a){
 if(!a.data&&a.note_id)a.data=(await api('studio/note-attachment?id='+encodeURIComponent(a.note_id))).attachment.data;
 return Uint8Array.from(atob(a.data),c=>c.charCodeAt(0));
}
async function openLessonAttachment(attachment,trigger,options={}){
 if(!isReaderAttachment(attachment)||!attachment.data&&!attachment.note_id)return;
 try{
  const identity=qaIdentity(),sourceView=currentStudioView;
  const bytes=await attachmentBytes(attachment);
  // Only use old visual PDF coordinates when the Reader has not saved its own position.
  if(options.materialId&&identity.startsWith('student:')&&!local&&/\.pdf$/i.test(attachment.name)&&!Number.isInteger(options.targetPage)){
   const prior=await api('learning/position?'+new URLSearchParams({kind:'material',id:options.materialId})).then(r=>r.position).catch(()=>null);
   const match=/^pdf-view:(\d+)$/.exec(prior?.part||'');
   if(match&&prior.fingerprint===StudioReadingPosition.fingerprint(attachment.data))options={...options,legacyPage:Number(match[1])};
  }
  if(identity!==qaIdentity()||sourceView!==currentStudioView||(trigger&&!trigger.isConnected)||(options.materialId&&sourceView==='studentMaterialsPage'&&studentMaterialSelected!==options.materialId))return;
  await openLearningFile(new File([bytes],attachment.name),trigger,options);
 }catch(err){centerNotice(err.message)}
}
function sameLessonDocumentTitle(title,filename){
 const normalize=value=>String(value||'').replace(/\s*\.(pdf|docx|txt)$/i,'').trim().replace(/\s+/g,' ').toLowerCase();
 return !!title&&normalize(title)===normalize(filename);
}
function lessonAttachmentActions(attachment,area,options={}){
 const row=make('div','board-actions lesson-attachment-actions');
 if(!isReaderAttachment(attachment)||!studioLearningInteractive()){
  row.append(attachButton(attachment,area));return row;
 }
 const open=button(sameLessonDocumentTitle(options.title,attachment.name)?'문서 열기':attachment.name,'secondary lesson-document-open',e=>openLessonAttachment(attachment,e.currentTarget,options));
 open.setAttribute('aria-label',attachment.name+' · Reader');
 row.append(open);
 const download=attachButton(attachment,area);
 download.textContent='다운로드';download.setAttribute('aria-label',attachment.name+' 다운로드');
 row.append(download);return row;
}
function studyTextReaderButton(title,text,origin){
 return button('본문 리더에서 열기','secondary',e=>openLearningFile(new File([String(text)],String(title||'수업 내용').slice(0,100)+'.txt',{type:'text/plain'}),e.currentTarget,{origin,fromBody:true}));
}
// Saving an excerpt is always explicit and owner-scoped.
const notebookSourceLabels={reader:'Reader',journal:studioJournalLabels.diary,material:'수업 자료',lesson_note:'수업 일지',community:'게시판',speaking:'모의고사',my_note:'내 노트',manual:'개인 메모'};
function notebookSourceKind(r){return r.source_kind||(r.kind==='scrap'?(r.post_id?'community':'manual'):r.material_id?'material':'manual')}
function notebookOrigin(kind,id='',page=null){return {source_kind:kind,...(id?{source_id:id}:{}),...(Number.isInteger(page)&&page>0?{source_page:page}:{})}}
function notebookSourceLabel(r){
 if(r.source_kind!=='speaking')return notebookSourceLabels[notebookSourceKind(r)]||'개인 메모';
 const exam=r.source_exam==='opic'?'OPIc':'TOEIC Speaking';
 return exam+' · '+(r.source_mode==='practice'?'연습':'실전')+' · '+r.source_question+'번';
}
function notebookItemOrigin(r){
 const kind=notebookSourceKind(r);
 const origin=notebookOrigin(kind,r.source_id||r.material_id,r.source_page);
 if(kind==='speaking')Object.assign(origin,{source_exam:r.source_exam,source_mode:r.source_mode,source_question:r.source_question});
 return origin;
}
function notebookOriginLine(r){
 const kind=notebookSourceKind(r),id=r.source_id||r.material_id;
 const row=make('div','notebook-source-line');
 row.append(make('span','tiny',notebookSourceLabel(r)));
 if(r.source_page)row.append(make('span','tiny','Page '+r.source_page));
 if(id&&['reader','journal','material','lesson_note','speaking','my_note'].includes(kind)&&canUseVocabulary()){
  const owner=qaIdentity(),open=button('원문','secondary notebook-origin-link',async()=>{
   if(owner!==qaIdentity()||!canUseVocabulary())return;
   if(kind==='speaking')return window.openSpeakingNotebookSource(r);
   if(kind==='my_note')return window.studioNotes?.open(id);
   if(learningDialog.open&&learningDialog.contains(open))learningDialog.close();
   if(kind==='reader'){view('teacherReaderPage');if(owner===qaIdentity())await window.teacherReader?.openSaved(id,r.source_page)}
   else if(kind==='journal')view('studentJournalPage',false,{journalPane:'entry:'+id});
   else if(kind==='material')await openMaterials('',id,r.source_page);
   else await showLessonNote('', '',{noteId:id,targetPage:r.source_page});
  });open.setAttribute('aria-label','원문 보기');
  const separator=make('span','notebook-origin-separator','·');separator.setAttribute('aria-hidden','true');row.append(separator,open);
 }
 return row;
}
function notebookPrompt(origin){
 const details=make('details','notebook-prompt');
 details.append(make('summary','',notebookSourceLabel(origin)),make('p','',origin.source_prompt));
 details.open=origin.source_prompt.length<=180;
 return details;
}
function notebookDialogField(form,label,name,limit,value,rows=0){
 const wrapper=make('label','',label),field=make(rows?'textarea':'input');
 field.name=name;field.maxLength=limit;field.value=String(value||'').trim();
 if(rows)field.rows=rows;
 wrapper.append(field);form.append(wrapper);
 return field;
}
function saveLocalExcerpt(kind,x){
 const rows=extraRows(),items=rows.filter(r=>r.kind===kind&&r.owner===student.id);
 const duplicate=items.some(r=>kind==='vocab'
  ?r.expression?.trim().toLowerCase()===x.expression.toLowerCase()&&(!x.meaning||r.meaning===x.meaning)
  :r.source_type==='excerpt'&&r.text===x.text&&r.source_kind===x.source_kind&&r.source_id===x.source_id&&r.source_page===x.source_page);
 if(duplicate)return {already_saved:true};
 if(items.length>=300)throw Error('최대 300개까지 저장할 수 있습니다.');
 extraPut(rows,kind,student.id,x);
}
function notebookSavedNotice(kind,duplicate=false){
 const place={vocab:'단어장',mistake:'오답노트',scrap:'스크랩'}[kind];
 savedNotice(duplicate?'이미 '+place+'에 있습니다':place+'에 추가되었습니다');
}
function openNotebookSaveDialog(kind,text,onSaved,origin={},options={}){
 const owner=qaIdentity(),vocab=kind==='vocab',mistake=kind==='mistake',speaking=origin.source_kind==='speaking';
 const limit=mistake?12000:vocab?200:4000;
 if(!canUseVocabulary()||!studioLearningInteractive())return;
 if(String(text||'').length>limit)return centerNotice(limit+'자 이하의 문구를 선택해 주세요.');
 const d=make('dialog','lesson-create-note notebook-save-dialog'),form=make('form'),status=make('p','message');
 const title=mistake?(options.id?(options.after?'오답노트 수정':'다듬기'):'오답노트에 추가'):vocab?'단어장에 추가':'스크랩에 추가';
 const heading=make('h2','',title);
 notebookLabel(heading,kind);
 d.setAttribute('aria-label',title);form.append(heading);
 if(speaking)form.append(mistake&&origin.source_prompt?notebookPrompt(origin):make('p','tiny',notebookSourceLabel(origin)));
 const expr=notebookDialogField(form,mistake?'Before Edit':vocab?'영어 표현':'저장할 문장',mistake?'before':vocab?'expression':'text',limit,text,vocab?0:3);
 expr.required=true;
 if(mistake)expr.placeholder=speaking?'내 답변을 입력해 주세요.':'기억하고 싶은 표현을 입력해 주세요.';
 const after=mistake?notebookDialogField(form,'After Edit (선택)','after',16000,options.after,3):null;
 const meaning=notebookDialogField(form,mistake?'Learning Points (선택)':vocab?'뜻 / 예문 (선택)':'개인 메모 (선택)',
  mistake?'explanation':vocab?'meaning':'memo',1000,options.reason,mistake?2:3);
 const save=submitButton('저장'),cancel=button('취소','secondary',()=>d.close()),actions=make('div','notebook-dialog-actions');
 status.setAttribute('role','status');actions.append(cancel,save);form.append(status,actions);
 const current=()=>owner===qaIdentity()&&canUseVocabulary()&&d.open&&studioLearningInteractive();
 async function store(){
  const value=expr.value.trim(),note=meaning.value.trim(),account=student.id;
  if(!value)throw Error('내용을 입력해 주세요.');
  if(mistake){
   const target=options.id?{action:'update',id:options.id}:{action:'add',...origin};
   const result=await api('learning/mistakes',{...target,account,before:value,after:after.value.trim(),explanation:note});
   return {duplicate:result.saved===0,id:result.id};
  }
  // Vocabulary and excerpts only carry the source coordinates, never a private prompt.
  const coords=origin.source_kind?notebookItemOrigin(origin):{};
  const x=vocab?{expression:value,meaning:note,...coords}:{title:'Saved excerpt',text:value,memo:note,source_type:'excerpt',...coords};
  const result=local?saveLocalExcerpt(kind,x):await api('studio/action',{...x,account,action:vocab?'vocab_add':'scrap_excerpt'});
  return {duplicate:!!result?.already_saved};
 }
 function lock(locked){
  for(const field of [expr,after,meaning])if(field)field.readOnly=locked;
  save.disabled=cancel.disabled=locked;
 }
 d.oncancel=event=>{if(save.disabled)event.preventDefault()};
 form.onsubmit=async event=>{
  event.preventDefault();
  if(!current()||save.disabled)return;
  lock(true);setStudioNotice(status,'저장 중…');
  let result;
  try{result=await store()}
  catch(err){if(current()){lock(false);setStudioNotice(status,err.message,'error')}return}
  if(!current())return;
  const {duplicate,id}=result;
  d.close();onSaved?.(duplicate,id);
  if(options.id)savedNotice('수정했습니다');
  else notebookSavedNotice(kind,duplicate);
 };
 d.append(form);
 if(!openBesideText(d,{anchor:options.anchor}))return;
 const focus=!expr.value?expr:mistake?after:meaning;
 focus.focus({preventScroll:true});
}
function openMistakeSaveDialog(before,onSaved,origin={},options={}){return openNotebookSaveDialog('mistake',before,onSaved,origin,options)}
function openVocabularySaveDialog(expression,onSaved,origin={},options={}){return openNotebookSaveDialog('vocab',expression,onSaved,origin,options)}
function openScrapSaveDialog(text,onSaved,origin={},options={}){return openNotebookSaveDialog('scrap',text,onSaved,origin,options)}
// Floating notebook selection. Keep the controls in the source DOM and promote
// only the active group above clipped reading panes and full-screen dialogs.
let floatingNotebookTools=null,notebookAnchor=null,notebookFrame=0;
function hideNotebookSelectionTools(tools){
 if(!tools)return;
 if(tools===floatingNotebookTools){
  floatingNotebookTools=notebookAnchor=null;
  cancelAnimationFrame(notebookFrame);notebookFrame=0;
 }
 if(tools.hidePopover&&tools.matches(':popover-open'))tools.hidePopover();
 tools.hidden=true;
 tools.classList.remove('notebook-floating');
 tools.removeAttribute('popover');
}
function placeNotebookSelectionTools(){
 notebookFrame=0;
 const tools=floatingNotebookTools,anchor=notebookAnchor;
 if(!tools)return;
 const node=anchor.commonAncestorContainer||anchor;
 if(!tools.isConnected||node.isConnected===false||!tools.parentElement?.getClientRects().length||
    tools.closest('[hidden],.hidden,dialog:not([open])'))return hideNotebookSelectionTools(tools);
 const box=anchor.getBoundingClientRect?.()||anchor;
 const viewport=window.visualViewport,pad=8;
 const left=(viewport?.offsetLeft||0)+pad,top=(viewport?.offsetTop||0)+pad;
 const right=Math.min(document.documentElement.getBoundingClientRect().right,(viewport?.offsetLeft||0)+(viewport?.width||innerWidth))-pad;
 const bottom=top+(viewport?.height||innerHeight)-2*pad;
 const zoom=tools.currentCSSZoom||1;
 // CSS zoom changes fixed offsets, while client rectangles use viewport coordinates.
 tools.classList.toggle('notebook-narrow',(right-left)/zoom<260);
 tools.style.maxWidth=(right-left)/zoom+'px';
 tools.style.maxHeight=(bottom-top)/zoom+'px';
 const rect=tools.getBoundingClientRect();
 const x=(box.left+box.right-rect.width)/2;
 const below=box.bottom+pad,above=box.top-rect.height-pad;
 const fitsBelow=below+rect.height<=bottom;
 const y=fitsBelow||above<top&&bottom-box.bottom>box.top-top?below:above;
 tools.style.left=Math.max(left,Math.min(x,right-rect.width))/zoom+'px';
 tools.style.top=Math.max(top,Math.min(y,bottom-rect.height))/zoom+'px';
}
function showNotebookSelectionTools(tools,anchor){
 if(!tools?.isConnected||!anchor)return;
 if(floatingNotebookTools!==tools)hideNotebookSelectionTools(floatingNotebookTools);
 floatingNotebookTools=tools;notebookAnchor=anchor;
 tools.classList.add('notebook-floating');tools.hidden=false;
 if(tools.showPopover&&!tools.matches(':popover-open')){
  tools.popover='manual';tools.showPopover();
 }
 placeNotebookSelectionTools();
}
function updateNotebookPlacement(event){
 if(!floatingNotebookTools||notebookFrame||event.target===floatingNotebookTools)return;
 if(!notebookAnchor.getBoundingClientRect)return hideNotebookSelectionTools(floatingNotebookTools);
 notebookFrame=requestAnimationFrame(placeNotebookSelectionTools);
}
document.addEventListener('scroll',updateNotebookPlacement,true);
window.addEventListener('resize',updateNotebookPlacement);
window.visualViewport?.addEventListener('resize',updateNotebookPlacement);
window.visualViewport?.addEventListener('scroll',updateNotebookPlacement);
document.addEventListener('pointerdown',event=>{
 if(floatingNotebookTools&&!floatingNotebookTools.contains(event.target))hideNotebookSelectionTools(floatingNotebookTools);
},true);
document.addEventListener('keydown',event=>{
 if(event.key==='Escape'&&floatingNotebookTools&&!floatingNotebookTools.hidden){
  event.preventDefault();hideNotebookSelectionTools(floatingNotebookTools);
 }
});
document.addEventListener('close',event=>{
 if(floatingNotebookTools&&event.target.contains?.(floatingNotebookTools))hideNotebookSelectionTools(floatingNotebookTools);
},true);
// Route selection changes only to the passage containing both endpoints.
// Weak keys let removed feed cards and editor fragments be collected.
const notebookSources=new WeakMap();
function updateNotebookSelection(){
 const field=document.activeElement,selection=window.getSelection();
 if(field?.closest('.notebook-selection-tools')||window.studioStudentPreview)return;
 let tools,anchor;
 if(field?.matches('textarea,input')&&notebookSources.has(field)){
  if(field.value.slice(field.selectionStart,field.selectionEnd).trim()){
   tools=notebookSources.get(field);anchor=field;
  }
 }else if(selection?.rangeCount&&!selection.isCollapsed){
  anchor=selection.getRangeAt(0);
  for(let node=anchor.commonAncestorContainer;node;node=node.parentNode){
   tools=notebookSources.get(node);
   if(tools)break;
  }
 }
 if(tools?.isConnected&&(anchor===field||selection.toString().trim()))showNotebookSelectionTools(tools,anchor);
 else if(floatingNotebookTools?.dataset.passageSelection)hideNotebookSelectionTools(floatingNotebookTools);
}
document.addEventListener('selectionchange',updateNotebookSelection);
document.addEventListener('select',updateNotebookSelection,true);
function renderPostScrap(control,saved,dialog=false){
 notebookAction(control,'scrap',saved?'스크랩 완료':'스크랩',dialog);
 control.disabled=saved;
 control.classList.toggle('notebook-saved',saved);
 return control;
}
function scrapBookmark(save=null,saved=false){
 const owner=qaIdentity();
 const control=button('','secondary notebook-bookmark',save&&(()=>{
  if(control.isConnected&&owner===qaIdentity()&&canUseVocabulary()&&!control.disabled)save(control);
 }));
 return renderPostScrap(control,saved,!save);
}
function notebookSelectionTools(roots,origin,{bookmarkHost,wholePost='',vocabularyOnly=false}={}){
 const owner=qaIdentity(),tools=make('div','notebook-selection-tools'),status=make('span','tiny');
 tools.hidden=true;status.setAttribute('role','status');tools.dataset.passageSelection='true';
 tools.setAttribute('role','group');tools.setAttribute('aria-label','선택한 문구');
 for(const root of roots)notebookSources.set(root,tools);
 function bind(control,save,limit,fallback=''){
  const selected=bindStudySelection(control,()=>roots);
  control.addEventListener('pointerdown',event=>{if(event.pointerType==='mouse')event.preventDefault()});
  control.addEventListener('click',()=>{
   if(!tools.isConnected||owner!==qaIdentity()||!canUseVocabulary())return;
   const text=selected()||fallback;
   if(!text||text.length>limit){
    const message='본문에서 '+limit+'자 이하의 문구를 선택해 주세요.';
    if(tools.hidden)centerNotice(message);else setStudioNotice(status,message,'error');
    return;
   }
   setStudioNotice(status);
   const anchor=floatingNotebookTools===tools?notebookAnchor:null;
   hideNotebookSelectionTools(tools);
   save(text,null,typeof origin==='function'?origin():origin,{anchor});
  });
  return control;
 }
 const add=(kind,save,limit)=>tools.append(notebookCaption(bind(notebookDialogButton(kind),save,limit),kind));
 // The same order and names as the Reader's selection toolbar.
 add('vocab',openVocabularySaveDialog,200);
 add('mistake',openMistakeSaveDialog,12000);
 add('dictionary',(text,_,source,{anchor})=>openStudioDictionary(text,{anchor,origin:source}),200);
 if(!vocabularyOnly)add('scrap',openScrapSaveDialog,4000);
 if(bookmarkHost){
  const bookmark=bind(scrapBookmark(),openScrapSaveDialog,4000,wholePost);
  const menu=bookmarkHost.querySelector(':scope > .diary-feed-actions');
  bookmarkHost.insertBefore(bookmark,menu);
 }
 tools.append(status);return tools;
}
function showStudentMaterial(r,{targetPage=null}={}){releaseMaterialPreview();const p=$('#studentMaterialPreview');if(!r){p.replaceChildren();return}const heading=make('div','material-top-heading');if(r.lesson_date)heading.append(make('span','material-lesson-date',r.lesson_date));heading.append(make('h3','material-detail-title',r.title));if(r.lesson_id)heading.append(button('수업 일지','secondary',()=>showLessonNote(r.lesson_id,r.lesson_date||'')));p.append(heading);const body=make('div','learning-passage material-reading-text');renderRich(body,r.text,r.rich);if(body.textContent.trim()||body.querySelector('img'))p.append(body);const text=body.textContent.trim();if(text){mountMaterialPractice(r,r.title,body,'text');mountLessonAnnotation(p,body,{...r,material_id:r.id},(studentMaterialData.annotations||[]).find(a=>a.note_id===r.id))}if(r.attachment){
 const a=r.attachment,ext=a.name.split('.').pop().toLowerCase();
 p.append(lessonAttachmentActions(a,'lesson_material',{targetPage,materialId:r.id,title:r.title}));
 // The old material PDF annotation records remain downloadable with the original.
 if(r.legacy_pdf_annotations){
  const exportButton=button('기존 주석 포함 PDF 다운로드','secondary',async()=>{
   const identity=qaIdentity();exportButton.disabled=true;
   try{const result=await learningApi('materials/'+encodeURIComponent(r.id)+'/pdf-study?page=1&export=1');if(identity===qaIdentity()&&exportButton.isConnected)pdfAnnotationDownload(result)}
   catch(e){if(exportButton.isConnected)centerNotice(e.message)}
   finally{exportButton.disabled=false}
  });p.append(exportButton);
 }
 const mime={png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg'}[ext];
 if(mime)try{
  const bytes=Uint8Array.from(atob(a.data),c=>c.charCodeAt(0));
  studentMaterialURL=URL.createObjectURL(new Blob([bytes],{type:mime}));
  const img=make('img','material-file-preview');img.src=studentMaterialURL;img.alt=a.name;p.append(img);
 }catch(e){p.append(make('p','tiny','첨부 이미지를 표시할 수 없습니다.'))}
}

 if(text){
  const manual=make('details','material-manual-search'),dictionary=make('div','material-dictionary');
  const word=make('input'),status=make('p','tiny');
  word.placeholder='영어 단어 또는 표현';word.maxLength=120;word.setAttribute('aria-label','사전 검색어');
  status.setAttribute('role','status');
  const read=()=>{const query=word.value.trim();status.textContent=query?'':'단어나 표현을 입력해 주세요.';return query};
  dictionary.append(word,notebookLabel(button('AI 사전','secondary',()=>{
   const query=read();if(query)openStudioDictionary(query,{origin:notebookOrigin('material',r.id)});
  }),'dictionary'),notebookDialogButton('vocab',()=>{
   const query=read();if(query)openVocabularySaveDialog(query,null,notebookOrigin('material',r.id));
  }),status);
  manual.append(notebookLabel(make('summary','','사전 검색'),'dictionary'),dictionary);p.append(manual);
 }
 const notes=make('div','material-student-notes');paintMaterialStudentNotes(notes,(studentMaterialData.student_notes||[]).filter(n=>n.material_id===r.id));p.append(notes,button('+ My Notes · 내 노트','secondary',()=>addMaterialStudentNote(r,refreshStudentMaterials,p)))}
$('#studentMaterialsBack').onclick=()=>activateMyLessonTab('journey');$('#studentMaterialsSearch').oninput=()=>{studentMaterialEpoch++;studentMaterialDetailEpoch++;studentMaterialPage=1;studentMaterialSelected='';clearTimeout(studentMaterialSearchTimer);studentMaterialSearchTimer=setTimeout(()=>refreshStudentMaterials(),250)};

// Attached documents render only in the shared Reader.
async function openContact(){
 const identity=qaIdentity(),teacher=identity==='teacher',member=identity.startsWith('student:');
 const caption=teacher?'':member?'등록된 이메일로 답변을 보내드리며, 이곳에서도 확인하실 수 있습니다.':'입력하신 이메일로 답변을 보내드립니다. 이메일 주소를 정확히 입력하고 민감한 개인정보는 작성하지 마세요.';
 const e=learningOpen('고객센터','contact',caption,{compact:!teacher,captionRequired:!teacher&&!member});
 const list=make('div','learning-list'),deliveryLabels={sending:'이메일 발송 처리 중 (확인 필요)',sent:'이메일 발송 접수 완료',failed_or_uncertain:'이메일 발송 결과 확인 필요',unavailable:'이메일 발송 설정 확인 필요',no_email:'기존 문의 · 이메일 주소 없음'};
 function paint(items){
  if(e!==learningEpoch)return;
  list.replaceChildren();
  for(const r of items){
   const d=make('details','learning-entry');
   d.append(make('summary','',r.title+(teacher?' · '+(r.student_display_name||r.name):'')+' · '+(r.replies.length?'답변 완료':'답변 대기')),make('p','learning-passage',r.text));
   if(teacher&&r.contact_email)d.append(make('p','tiny','답변 이메일: '+r.contact_email));
   for(const reply of r.replies){
    d.append(make('p','tiny','Blissful Studio · '+qaTimestamp(reply.created)),make('p','learning-passage',reply.text));
    if(teacher&&reply.email_state)d.append(make('p','tiny',deliveryLabels[reply.email_state]||'이메일 상태 확인 필요'));
   }
   if(teacher)learningForm(d,[['답변','text','textarea',6000]],'답변 보내기',async(x,status,f)=>{
    const result=await learningApi('contact',{action:'reply',id:r.id,text:x.text});f.reset();
    setStudioNotice(status,'답변 저장 완료 · '+(deliveryLabels[result.email_state]||'이메일 상태 확인 필요'),result.email_state==='sent'?'success':'info');
    await refresh();
   });
   list.append(d);
  }
 }
 async function refresh(){const d=await learningApi('contact');paint(d.items)}
 if(!teacher){
  const fields=[['제목','title','input',160],['문의 내용','text','textarea',6000]];
  if(!member)fields.unshift(['이름','name','input',100],['이메일','email','input',200]);
  const form=learningForm(learningBody,fields,'문의 보내기',async(x,status,f)=>{
   await learningApi('contact',{...x,action:'new'});f.reset();
   setStudioNotice(status,window.studioSampleSession?'샘플 문의를 저장했어요. 이메일은 발송되지 않아요.':'문의가 접수되었습니다. 이메일로 답변을 보내드리겠습니다.','success');
   if(member)await refresh();
  });
  if(!member){form.elements.email.type='email';form.elements.email.autocomplete='email';form.elements.name.autocomplete='name';}
 }
 learningBody.append(list);
 if(member||teacher)try{await refresh()}catch(err){list.textContent=err.message}
}
$('#contactCenterOpen').onclick=openContact;$('#learningInboxOpen').onclick=()=>activateMyLessonTab('materials');
function syncLearningNav(){window.studioNotes?.sync();window.studioFriends?.sync();window.studioSpeakingSimulation?.sync();if(!canUseVocabulary())clearLearningOverview();if(gardenOwner&&gardenOwner!==qaIdentity()){gardenRequest++;resetGarden()}$('#contactCenterOpen').hidden=!!config.review;const allowed=!!student&&!student.guest_trial&&!admin&&!config.review&&!publicPage;$('#learningInboxOpen').classList.toggle('hidden',!allowed);$('#quickPracticeForm').classList.toggle('hidden',!allowed);if(!allowed)$('#quickPracticeForm').reset();if(learningDialog.open&&!['contact','readaloud'].includes(learningMode)&&!allowed&&!admin)learningDialog.close()}
for(const id of ['studentLogout','teacherLogout'])$('#'+id).addEventListener('click',()=>{if(learningDialog.open)learningDialog.close();stopPractice()});

$('#quickPracticeForm').onsubmit=e=>{e.preventDefault();if(!canUseVocabulary())return;const text=$('#quickPracticeText').value.trim();if(text)openPractice('따라 말하기 연습',text)};
/* One owner-scoped writing controller per visible expression. No network
   requests or paid correction until the learner explicitly opens a control. */
function attachExpressionWriting(entry,actions,r,allowed,{kind='vocab',practice=null,linkedActions=actions}={}){
 if(local||!studioLearningInteractive())return;
 const identity=qaIdentity(),current=()=>entry.isConnected&&allowed()&&identity===qaIdentity();
 const panel=make('section','vocab-writing-panel'),linked=make('section','vocab-linked-mistakes');
 panel.hidden=linked.hidden=true;
 const status=make('p','message'),field=make('textarea'),result=make('div','vocab-writing-result');
 status.setAttribute('role','status');field.maxLength=500;field.rows=3;field.placeholder='이 표현을 사용해 영어 문장을 만들어 보세요.';
 const label=make('label','','My Sentence');field.id='expression-sentence-'+kind+'-'+r.id;panel.id=field.id+'-panel';label.htmlFor=field.id;
 const controls=make('div','notebook-entry-actions expression-writing-controls');
 let data=null,loadPromise=null,busy=false,conflict=false;
 const path='learning/vocab-practice',read=()=>api(path+'?'+new URLSearchParams({id:r.id,kind}));
 const write=(action,fields={})=>api(path,{id:r.id,kind,action,revision:data.practice.revision,...fields});
 const show=()=>{panel.hidden=false;writing.setAttribute('aria-expanded','true')};
 const linkedStatus=make('p','tiny');linkedStatus.setAttribute('role','status');
 const linkedList=make('div','vocab-linked-list');linked.append(linkedStatus,linkedList);
 const group=passagePracticeGroup(()=>practice?.closePractice?.());
 function writingPractice(source,title){
  return passagePractice(title,[source],{
   group,isCurrent:()=>current()&&entry.contains(source)&&!source.closest('[hidden]')
  });
 }
 function updateControls(){
  field.disabled=busy||!data||conflict;
  save.disabled=busy||!data||conflict||field.value.trim()===data.practice.original;
  draftTools.setDisabled(busy||!data||!field.value.trim());
  correction.disabled=busy||conflict||!!data&&!data.ai_enabled;
  if(data&&!data.ai_enabled)correction.title='현재 AI 다듬기를 이용할 수 없어요.';
 }
 function paintLinked(items){
  if(kind!=='vocab')return;
  group.stop(linked);
  linkedList.replaceChildren();linkedStatus.textContent=items.length?'연결된 오답 '+items.length+'개':'연결된 오답 없음';
  for(const item of items){
   const row=make('div','vocab-linked-row'),after=make('p','',item.after);
   row.append(make('p','tiny','Before · '+item.before),after,writingPractice(after,'오답노트'));
   linkedList.append(row);
  }
  if(items.length)linkedList.append(notebookLabel(button('전체 오답노트','secondary',()=>{if(current())void openMyMistakes()}),'mistake'));
 }
 function paintResult(){
  group.stop(panel);
  result.replaceChildren();const practice=data?.practice;
  if(!practice?.corrected||field.value.trim()!==practice.original)return;
  const after=make('p','vocab-corrected-text',practice.corrected),feedback=make('div','vocab-correction-feedback');
  const blocks=String(practice.feedback||'').split(/\n\s*\n/).filter(x=>x.trim());
  const points=blocks.map(x=>x.split('\n')[0]).filter(x=>/^\[(필수 교정|표현 제안)\].*→/.test(x));
  const explanation=blocks.map(x=>/^\[(필수 교정|표현 제안)\].*→/.test(x.split('\n')[0])?x.split('\n').slice(1).join('\n'):x).filter(Boolean).join('\n');
  if(explanation){feedback.append(make('h4','','AI Feedback'),studioFeedbackList(explanation))}
  if(points.length)feedback.append(studioFeedbackList(points.map(line=>line.replace('[필수 교정]','[다듬기]')).join('\n'),{kind:'learning',separator:/\n/}));
  result.append(make('strong','','After Edit'),after,writingPractice(after,'After Edit'),feedback);
  const candidates=data.candidates||[];
  if(!candidates.length)return;
  const selection=make('div','vocab-mistake-selection'),checked=new Set();
  const add=button('선택한 오답 저장','secondary',async()=>{
   if(!current()||busy||!checked.size)return;
   busy=true;updateControls();add.disabled=true;
   try{
    const next=await write('save_mistakes',{keys:[...checked]});if(!current())return;
    data=next;paintResult();paintLinked(data.mistakes);
    if(next.saved){setStudioNotice(status);notebookSavedNotice('mistake')}
    else if(data.candidates.some(x=>!x.saved))setStudioNotice(status,'오답노트 저장 한도를 확인해 주세요.','error');
    else{setStudioNotice(status);notebookSavedNotice('mistake',true)}
   }catch(e){if(current())setStudioNotice(status,e.message,'error')}
   finally{busy=false;if(current())updateControls()}
  });
  add.disabled=true;
  for(const candidate of candidates){
   const item=make('label','vocab-mistake-choice'),check=make('input');check.type='checkbox';check.disabled=!!candidate.saved;
   check.checked=!!candidate.saved;check.onchange=()=>{if(check.checked)checked.add(candidate.key);else checked.delete(candidate.key);add.disabled=!checked.size||busy};
   item.append(check,make('span','',candidate.before+' → '+candidate.after+(candidate.saved?' · 저장됨':'')));selection.append(item);
  }
  selection.append(notebookLabel(add,'mistake'));result.append(selection);
 }
 function apply(next){data=next;field.value=data.practice.original;paintResult();paintLinked(data.mistakes||[]);updateControls()}
 async function ensure(){
  if(data)return true;
  if(!loadPromise)loadPromise=(async()=>{
   setStudioNotice(status,'불러오는 중…','info');field.disabled=true;
   try{const next=await read();if(!current())return false;apply(next);setStudioNotice(status,data.ai_enabled?'':'현재 AI 다듬기를 이용할 수 없어요.','info');return true}
   catch(e){if(current())setStudioNotice(status,e.message,'error');return false}
   finally{loadPromise=null;if(current())updateControls()}
  })();
  return loadPromise;
 }
 async function submit(action){
  if(!current()||busy||conflict||!await ensure()||!current()||busy)return;
  const original=field.value.trim();
  if(action==='correct'&&!original){setStudioNotice(status,'영어 문장을 먼저 입력해 주세요.','error');field.focus();return}
  if(action==='correct'&&!data.ai_enabled)return;
  busy=true;updateControls();
  try{
   if(action==='correct'&&!await requestStudyNotice('vocabCorrection',{current}))return;
   if(!current())return;
   setStudioNotice(status,action==='correct'?'다듬는 중…':'저장 중…','info');
   const next=await write(action,{original,...(action==='correct'?{consent:true}:{})});
   if(!current())return;
   apply(next);setStudioNotice(status,action==='correct'?'문장을 다듬었어요.':'문장을 저장했어요.','success');
  }catch(e){
   if(!current())return;
   setStudioNotice(status,e.message,'error');
   // The server may have committed the draft before a provider failure.
   // Recover its revision only when it is the same draft; never overwrite
   // a different tab's edit with an automatic retry.
   try{const latest=await read();if(!current())return;
    if(latest.practice.original===original){apply(latest)}
    else if(latest.practice.revision!==data.practice.revision){conflict=true;panel.dataset.conflict='true';setStudioNotice(status,'다른 화면에서 문장이 변경되었어요. 입력한 문장을 복사한 뒤 다시 열어 주세요.','error')}
   }catch{}
  }finally{busy=false;if(current())updateControls()}
 }
 const writing=button('영작하기','secondary',async()=>{
  if(!current())return;
  if(!panel.hidden){group.stop(panel);panel.hidden=true;writing.setAttribute('aria-expanded','false');return}
  practice?.closePractice?.();show();if(await ensure()&&current())field.focus()
 });
 writing.setAttribute('aria-expanded','false');writing.setAttribute('aria-controls',panel.id);
 const correction=button('AI 다듬기','secondary',async()=>{if(!current()||busy)return;await submit('correct')});
 const mistakes=button('오답노트','secondary',async()=>{
  if(!current())return;
  linked.hidden=!linked.hidden;mistakes.setAttribute('aria-expanded',String(!linked.hidden));
  if(linked.hidden){group.stop(linked);return}
  linkedStatus.textContent='불러오는 중…';
  try{const next=await read();if(!current()||linked.hidden)return;paintLinked(next.mistakes)}
  catch(e){if(current())linkedStatus.textContent=e.message}
 });
 mistakes.setAttribute('aria-expanded','false');
 const save=button('문장 저장','secondary',()=>void submit('save'));
 const draftTools=writingPractice(field,'My Sentence');
 field.oninput=()=>{paintResult();updateControls();status.textContent=''};
 draftTools.setDisabled(true);save.disabled=true;
 controls.append(save,correction);panel.append(label,field,draftTools,controls,status,result);entry.append(panel);
 if(kind==='vocab'){entry.append(linked);linkedActions.append(notebookLabel(mistakes,'mistake'))}
 actions.classList.add('expression-writing-actions');
 const shadow=actions.querySelector('.study-shadow-toggle');if(shadow)shadow.before(writing);else actions.append(writing);
}

// Dictionary details stay out of recall mode, where the example would give the answer away.
function vocabularyDetails(r){
 const box=make('div','vocab-details'),facts=[r.pronunciation,r.part_of_speech].filter(Boolean).join(' · ');
 if(facts)box.append(make('p','vocab-facts',facts));
 for(const [label,text,translation] of [['문맥 속 뜻',r.context_meaning],['예문',r.example,r.example_translation],['원문',r.source_sentence]]){
  if(!text)continue;
  const line=make('p','vocab-detail');line.append(make('span','vocab-detail-label',label),document.createTextNode(text));
  if(translation)line.append(make('span','vocab-detail-translation',translation));
  box.append(line);
 }
 return box.childElementCount?box:null;
}
function syncVocabularyFolders(){
 const select=$('#vocabFolder'),names=[...new Set(vocabItems.map(r=>r.folder).filter(Boolean))].sort(),chosen=select.value;
 const option=(value,text)=>{const el=make('option','',text);el.value=value;return el};
 select.replaceChildren(option('all','전체 폴더'),option('','기본 단어장'),...names.map(name=>option('f:'+name,name)));
 select.value=chosen==='all'||chosen===''||names.includes(chosen.slice(2))?chosen:'all';
 select.closest('label').hidden=!names.length;
 $('#vocabFolderNames').replaceChildren(...names.map(name=>option(name,name)));
}
const notebookPageSize=10;
// Opening the notebook paints saved rows first and refreshes them when the server
// answers. A row the student is already using (recording, writing, editing) stays
// in place if its saved record is unchanged; every other row is rebuilt.
const notebookEntryRecords=new WeakMap();
const notebookEntryRecord=r=>JSON.stringify([r,vocabularyRecall,canUseVocabulary(),studioLearningInteractive()]);
function notebookEntryInUse(entry){
 return !!entry.querySelector('.source-study-player:not(:empty),.vocab-expression-editor:not([hidden]),.vocab-writing-panel:not([hidden],[data-conflict]),.vocab-linked-mistakes:not([hidden]),details[open]');
}
function refreshNotebookEntries(list,rows,refresh){
 const records=new Map(rows.map(r=>[r.id,r])),kept=new Map();
 for(const child of [...list.children]){
  const saved=notebookEntryRecords.get(child),row=refresh&&saved?records.get(saved.id):null;
  if(row&&saved.record===notebookEntryRecord(row)&&notebookEntryInUse(child)){kept.set(row.id,child);continue}
  disposeInlineStudy(child);child.remove();
 }
 let last=null;
 return {
  // Kept rows are never detached, so their recorder, focus and drafts survive.
  keep(r){const entry=kept.get(r.id);if(entry)last=entry;return !!entry},
  add(r,entry){
   notebookEntryRecords.set(entry,{id:r.id,record:notebookEntryRecord(r)});
   if(last)last.after(entry);else list.prepend(entry);
   last=entry;
  }
 };
}
let vocabularyRecall='off';
function paintVocabularyRecall(){
 const panel=$('#vocabRecallControls');if(!panel)return;
 for(const control of panel.querySelectorAll('[data-vocab-recall]'))control.setAttribute('aria-pressed',String(control.dataset.vocabRecall===vocabularyRecall));
}
function mountVocabularyRecall(entry,expression,meaning,pronunciation){
 if(vocabularyRecall==='off'||!meaning?.textContent.trim())return;
 const target=vocabularyRecall==='expression'?expression:meaning;
 const reveal=button(vocabularyRecall==='expression'?'영어 표현 보기':'뜻 보기','secondary vocab-reveal',()=>{target.hidden=!target.hidden;if(vocabularyRecall==='expression'){pronunciation.setPracticeHidden(target.hidden)}reveal.textContent=target.hidden?(vocabularyRecall==='expression'?'영어 표현 보기':'뜻 보기'):'다시 가리기';reveal.setAttribute('aria-expanded',String(!target.hidden))});
 target.hidden=true;if(vocabularyRecall==='expression'){pronunciation.setPracticeHidden(true);}reveal.setAttribute('aria-expanded','false');target.after(reveal);
}
for(const control of document.querySelectorAll('[data-vocab-recall]'))control.onclick=()=>{vocabularyRecall=control.dataset.vocabRecall;renderVocabulary()};

function deleteNotebookItem(owner,r,kind,status){
 const current=()=>student?.id===owner;
 studioUndoableDelete(r.id,{
  paint:()=>{if(current())kind==='vocab'?renderVocabulary(true):renderScraps(true)},
  commit:async()=>{
   if(!current()||!canUseVocabulary())return;
   if(local)extraSave(extraRows().filter(x=>!(x.id===r.id&&x.kind===kind&&x.owner===owner)));
   else await api('studio/action',{action:kind+'_delete',id:r.id});
   if(current())await loadVocabulary();
  },
  failed:e=>{if(current())setStudioNotice(status,e.message,'error')}
 });
}
function renderVocabulary(refresh=false){
 const list=$('#vocabList'),nav=$('#vocabPager'),owner=student?.id;
 syncVocabularyFolders();
 const folder=$('#vocabFolder').value;
 const filtered=filterSavedItems(vocabItems.filter(r=>!studioDeletePending(r.id)),'vocabMonth','vocabSearch',r=>folder==='all'||(r.folder||'')===folder.slice(2)),batch=studioListPage(filtered,vocabPage,notebookPageSize);
 const entries=refreshNotebookEntries(list,batch.items,refresh===true);
 paintVocabularyRecall();
 $('#vocabCount').textContent=filtered.length+'개';
 vocabPage=batch.page;
 if(!filtered.length)list.append(vocabItems.length?learningContentState('empty','검색 결과가 없어요.','다른 검색어 또는 날짜를 선택해 보세요.'):learningContentState('empty',studioLearningPrompts.review));
 const allowed=()=>student?.id===owner&&canUseVocabulary();
 for(const r of batch.items){
  if(entries.keep(r))continue;
  const entry=extraCard(r.expression,r.meaning),actions=make('div','notebook-entry-actions'),management=make('details','vocab-management'),managementActions=make('div','vocab-management-actions');management.append(studioMoreControl(make('summary'),'표현 관리'),managementActions);
  entry.classList.add('notebook-vocab-entry');
  const expressionTitle=entry.querySelector('b'),meaningBody=entry.querySelector('.extra-text');
  const details=vocabularyRecall==='off'&&vocabularyDetails(r);if(details)entry.append(details);
  if(r.source_kind||r.material_id)entry.append(notebookOriginLine(r));
  if(r.folder)entry.append(make('p','tiny vocab-folder','폴더 · '+r.folder));
  entries.add(r,entry);entry.append(actions);
  // The full shared player is opened only when a learner chooses a practice
  // action, rather than mounting two expanded players for every saved word.
  if(allowed()){
   const heading=make('div','vocab-entry-heading'),title=expressionTitle;
   const pronunciation=notebookPractice(r.expression,title,[r.meaning]);
   pronunciation.classList.add('vocab-pronunciation');
   title.replaceWith(pronunciation);heading.append(title);
   // Word, meaning and 영작하기 stay together; the player opens below them.
   const practiceBar=pronunciation.querySelector('.source-study-actions'),meaningRow=make('div','vocab-meaning-row');
   practiceBar.prepend(heading);practiceBar.append(management);
   meaningRow.append(meaningBody,actions);practiceBar.after(meaningRow);
   mountVocabularyRecall(entry,title,meaningBody,pronunciation);
   attachExpressionWriting(entry,actions,r,allowed,{practice:pronunciation,linkedActions:managementActions});
  }
  const closeMenu=bindStudioDropdown(management,managementActions);
  managementActions.addEventListener('click',e=>{if(e.target.closest('button'))closeMenu(true)},{capture:true});
  const edit=make('div','vocab-expression-editor'),expression=make('input'),meaning=make('textarea'),folderField=make('input');
  edit.hidden=true;entry.append(edit);
  const editButton=button('표현 편집','secondary',()=>{edit.hidden=false;expression.focus()});
  const cancel=button('취소','secondary',()=>{edit.hidden=true;management.querySelector('summary').focus()});
  expression.value=r.expression;expression.maxLength=200;expression.required=true;expression.setAttribute('aria-label','영어 표현 편집');
  meaning.maxLength=1000;meaning.value=r.meaning||'';meaning.setAttribute('aria-label','뜻 또는 예문');
  folderField.value=r.folder||'';folderField.maxLength=40;folderField.placeholder='폴더 (선택)';folderField.setAttribute('aria-label','단어장 폴더');folderField.setAttribute('list','vocabFolderNames');
  edit.append(expression,meaning,folderField,cancel,button('저장','secondary',async()=>{
   if(!allowed())return;
   try{
    if(local){const rows=extraRows(),record=rows.find(x=>x.id===r.id&&x.kind==='vocab'&&x.owner===owner);if(record){if(!expression.value.trim())throw Error('영어 표현을 입력해 주세요.');record.expression=expression.value.trim();record.meaning=meaning.value.trim();record.folder=folderField.value.trim();extraSave(rows)}}
    else await api('studio/action',{action:'vocab_update',id:r.id,expression:expression.value,meaning:meaning.value,folder:folderField.value});
    edit.hidden=true;
    if(student?.id===owner)await loadVocabulary();
   }catch(e){setStudioNotice($('#vocabStatus'),e.message,'error')}
  }));
  managementActions.append(editButton,button('삭제','danger',async()=>{
   if(allowed())deleteNotebookItem(owner,r,'vocab',$('#vocabStatus'));
  }));
 }
 studioPager(nav,batch,p=>{vocabPage=p;renderVocabulary()});
}
async function updateNotebookItem(owner,item,action,fields){
 if(student?.id!==owner||!canUseVocabulary())return;
 if(local){const rows=extraRows(),r=rows.find(x=>x.id===item.id&&x.owner===owner&&x.kind===item.kind);if(!r)throw Error('저장한 항목을 찾을 수 없습니다.');Object.assign(r,fields);extraSave(rows)}
 else await api('studio/action',{action,id:item.id,...fields});
}
let scrapItems=[],scrapPage=1;
function scrapStudyText(r){const raw=[r.title,r.expression,r.text,...(Array.isArray(r.cards)?r.cards.map(c=>c.text):[])];return [...new Set(raw.map(t=>String(t||'').trim()).filter(Boolean))].join('\n\n')}
function scrapEnglish(text){return [...new Set(String(text||'').split(/\n+|(?<=[.!?])\s+/).flatMap(s=>s.replace(/https?:\/\/[^\s]+/g,'').split(/[가-힣ㄱ-ㅎㅏ-ㅣ]+/)).map(s=>s.trim().replace(/^[\s:：·—,;()\[\]“”]+|[\s:：·—,;()\[\]“”]+$/g,'')).filter(s=>/[A-Za-z]/.test(s)))].join('\n')}
function studioCardGallery(cards,compact=false){const wrap=make('div','studio-card-gallery');const rows=Array.isArray(cards)?cards:[];for(const [i,c] of rows.slice(0,compact?1:6).entries()){if(!c||typeof c.image!=='string'||!/^[A-Za-z0-9+/=]+$/.test(c.image)||c.image.length>1500000)continue;const f=make('figure','studio-card-figure'),img=make('img');img.src='data:image/jpeg;base64,'+c.image;img.alt=String(c.text||'학습 카드 '+(i+1));img.loading='lazy';img.decoding='async';f.append(img);wrap.append(f)}if(compact&&rows.length>1)wrap.append(make('p','tiny','카드뉴스 '+rows.length+'장 · 자세히 보기'));return wrap}
function scrapPractice(r,passage=scrapStudyText(r)){const initial=scrapEnglish(passage);const e=learningOpen(r.title+' · Shadowing','scrap-practice',r.cards?.length?'이미지 속 글자는 자동 인식되지 않습니다.':''),panel=make('div','learning-practice');learningBody.append(panel);const label=make('label','','연습할 영어 문장 (수정 가능)'),field=make('textarea');field.rows=7;field.value=initial;field.maxLength=12000;field.style.width='100%';label.append(field);panel.append(label,button('연습 시작 · Start shadowing','primary',()=>{if(e!==learningEpoch||!canUseVocabulary())return;const text=scrapEnglish(field.value);if(!text.trim()){field.focus();return}openPractice(r.title,text,[],false,true,null,r)}));if(r.cards?.length)panel.append(studioCardGallery(r.cards));}
async function saveDailyScrap(p,control){if(!canUseVocabulary()||!p.published)return;const owner=student.id;control.disabled=true;try{if(local){const rows=extraRows(),key='daily:'+p.id;if(!rows.some(r=>r.kind==='scrap'&&r.owner===owner&&r.post_id===key)){if(rows.filter(r=>r.kind==='scrap'&&r.owner===owner).length>=300)throw Error('최대 300개까지 스크랩할 수 있습니다.');extraPut(rows,'scrap',owner,{post_id:key,source_type:'daily',title:p.title,text:p.content,expression:p.expression,category:p.category,post_created:p.created,rich:p.rich,attachment:p.attachment,cards:p.cards||[],source:p.source,url:p.url,studio_video:!!p.studio_video})}}else await api('studio/action',{action:'daily_scrap_add',post_id:p.id});if(student?.id!==owner)return;p.scrapped=true;renderPostScrap(control,true);await loadDaily();centerNotice('My Notes에 저장되었습니다. 감사의 마음을 전해 보세요!')}catch(e){studioProblem(e.message);control.disabled=false}}
function renderScraps(refresh=false){const list=$('#scrapList'),nav=$('#scrapPager'),owner=student?.id;const filtered=filterSavedItems(scrapItems.filter(r=>!studioDeletePending(r.id)),'scrapMonth','scrapSearch',r=>$('#scrapSource').value==='all'||notebookSourceKind(r)===$('#scrapSource').value);const batch=studioListPage(filtered,scrapPage,5);const entries=refreshNotebookEntries(list,batch.items,refresh===true);scrapPage=batch.page;if(!filtered.length)list.append(learningContentState('empty',scrapItems.length?'검색 결과가 없어요.':'아직 스크랩한 게시글이 없어요.',scrapItems.length?'다른 검색어 또는 날짜를 선택해 보세요.':'커뮤니티에서 저장한 게시글이 이곳에 표시돼요.'));for(const r of batch.items){if(entries.keep(r))continue;const daily=r.source_type==='daily'||String(r.post_id).startsWith('daily:');const p={...r,content:r.text,created:r.post_created};const entry=make('article',(daily?'daily-post':'board-post')+' saved-post'),meta=make('div',daily?'daily-meta':'board-top');meta.append(make('span','pill',notebookSourceLabels[notebookSourceKind(r)]||'Scrap'),make('span','tiny',boardDate(r.post_created||r.created)));if(r.source)meta.append(make('span','tiny',r.source));const headings=[];if(r.expression)headings.push(make('h3','',r.expression));if(r.title&&r.title!=='Saved excerpt')headings.push(make(r.expression?'h4':'h3','',r.title));const body=make('div',daily?'daily-text':'board-content');renderRich(body,r.text,r.rich);const layout=postContentLayout(body,postMedia(p),headings);if(r.rich)for(const img of layout.querySelectorAll('.post-inline-previews > .inline-image-preview'))img.hidden=true;entry.append(meta,layout);if(r.source_kind&&(r.source_page||r.source_id||r.material_id))entry.append(notebookOriginLine(r));if(r.attachment)layout.querySelector('.post-text-column').append(attachButton(r.attachment,'lesson_material'));if(r.cards?.length)entry.append(studioCardGallery(r.cards));if(daily&&r.studio_video&&!local){const v=make('video');v.controls=true;v.preload='none';v.src='/api/studio/content-video/'+encodeURIComponent(String(r.post_id).replace(/^daily:/,''));v.style.cssText='width:100%;max-width:360px;display:block;margin:8px auto;border-radius:10px';entry.append(v)}if(r.studio_authored||r.source==='직접 작성'||r.cards?.length||r.studio_video)entry.append(studioCopyrightLine());entries.add(r,entry);const text=r.source_type==='excerpt'?r.text:scrapStudyText(r),english=scrapEnglish(text);let study;const expand=expandableStudyText(body,layout.querySelector('.post-text-column')||layout,{close:()=>study?.closePractice()});if(canUseVocabulary()&&text.trim()){
  study=passagePractice(r.title||'Scrap',[body],{
   prepare:expand,text:()=>body.innerText.trim()||text,shadowing:!!english.trim(),shadowText:english,edit:passage=>scrapPractice(r,passage)
  });
  entry.append(notebookSelectionTools([body],notebookItemOrigin(r),{vocabularyOnly:true}),study);
 }const tools=make('div','board-actions');const memo=make('details','scrap-memo'),field=make('textarea');field.value=r.memo||'';field.maxLength=1000;field.setAttribute('aria-label','스크랩 메모');memo.append(make('summary','',r.memo?'메모 보기 / 편집':'메모 추가'),field,button('저장','secondary',async()=>{try{await updateNotebookItem(owner,r,'scrap_update',{memo:field.value.trim()});memo.open=false;if(student?.id===owner)await loadVocabulary()}catch(e){$('#scrapStatus').textContent=e.message}}));if(r.memo)entry.append(make('p','scrap-memo-preview',r.memo));tools.append(memo,button('스크랩 삭제','secondary',()=>{if(student?.id===owner&&canUseVocabulary())deleteNotebookItem(owner,r,'scrap',$('#scrapStatus'))}));entry.append(tools)}studioPager(nav,batch,p=>{scrapPage=p;renderScraps()})}
let vocabularyReadSequence=0;
async function loadVocabulary(){const owner=student?.id,request=++vocabularyReadSequence;if(vocabOwner!==owner){selectNotebookPane(window.studioNotes?.home()||'vocab');vocabOwner=owner;vocabPage=1;vocabItems=[];scrapItems=[];scrapPage=1;$('#vocabMonth').value='all';$('#vocabFolder').value='all';$('#scrapMonth').value='all';$('#scrapSource').value='all';vocabularyRecall='off';$('#vocabSearch').value='';$('#scrapSearch').value='';lessonSearchOwner=null;lessonSearchIndex.clear();$('#scrapList').replaceChildren();$('#scrapPager').replaceChildren();$('#scrapStatus').textContent='';$('#vocabForm').reset();setStudioNotice($('#vocabStatus'));$('#vocabList').replaceChildren();$('#vocabPager').replaceChildren()}if(!canViewMyNotes())return;let data=await workspace();if(request!==vocabularyReadSequence||student?.id!==owner||!canViewMyNotes())return;const owned=data.items.filter(r=>r.owner===owner),notes=new Map();for(const item of owned){if(item.kind==='note'&&!notes.has(item.booking))notes.set(item.booking,item)}lessonSearchOwner=owner;lessonSearchIndex=new Map(Array.from(notes,([booking,r])=>[booking,[r.title,r.teaching_materials,r.text,r.hw_previous,r.hw_today,r.attachment?.name].filter(Boolean).join(' ')]));paginateLessonNotes();vocabItems=owned.filter(r=>r.kind==='vocab').sort((a,b)=>Number(b.created)-Number(a.created));scrapItems=owned.filter(r=>r.kind==='scrap').sort((a,b)=>Number(b.created)-Number(a.created));renderVocabulary(true);renderScraps(true)}
$('#vocabForm').onsubmit=async e=>{e.preventDefault();const owner=student?.id;if(!owner||admin||student?.guest_trial||config.review)return;const f=e.target,submit=f.querySelector('button[type=submit]'),x=Object.fromEntries(new FormData(f));if(submit.disabled)return;x.expression=x.expression.trim();x.meaning=x.meaning.trim();if(!x.expression){setStudioNotice($('#vocabStatus'),'영어 표현을 입력해 주세요.','error');return}submit.disabled=true;try{if(local){const rows=extraRows();if(rows.filter(r=>r.kind==='vocab'&&r.owner===owner).length>=300)throw Error('최대 300개까지 저장할 수 있습니다.');extraPut(rows,'vocab',owner,{expression:x.expression,meaning:x.meaning})}else {const result=await api('studio/action',{action:'vocab_add',expression:x.expression,meaning:x.meaning});if(student?.id!==owner||admin)return;if(result.already_saved){setStudioNotice($('#vocabStatus'));notebookSavedNotice('vocab',true);return}}if(student?.id===owner&&!admin){f.reset();setStudioNotice($('#vocabStatus'));notebookSavedNotice('vocab');vocabPage=1;await loadVocabulary()}}catch(e){if(student?.id===owner&&!admin)setStudioNotice($('#vocabStatus'),e.message,'error')}finally{submit.disabled=false}};
function selectAboutTab(id, focus=false){const tabs=[...document.querySelectorAll('#about .about-tabbar [role="tab"]')];for(const tab of tabs){const active=tab.getAttribute('aria-controls')===id;tab.setAttribute('aria-selected',String(active));tab.tabIndex=active?0:-1;const panel=document.getElementById(tab.getAttribute('aria-controls'));setStudioPanelVisible(panel,active);panel.hidden=!active;if(active&&focus)tab.focus()}}
for(const tab of document.querySelectorAll('#about .about-tabbar [role="tab"]')){tab.addEventListener('click',()=>selectAboutTab(tab.getAttribute('aria-controls')));tab.addEventListener('keydown',e=>{const tabs=[...document.querySelectorAll('#about .about-tabbar [role="tab"]')];const i=tabs.indexOf(tab);let next;if(e.key==='ArrowRight')next=(i+1)%tabs.length;else if(e.key==='ArrowLeft')next=(i+tabs.length-1)%tabs.length;else if(e.key==='Home')next=0;else if(e.key==='End')next=tabs.length-1;else return;e.preventDefault();selectAboutTab(tabs[next].getAttribute('aria-controls'),true)})}
function showAboutPart(id){view('about');selectAboutTab(id)}
$('#homePrices').onclick=()=>showAboutPart('studioPrices');
$('#homeFaq').onclick=()=>showAboutPart('studioFaq');
let journeyNextPage=1,journeyOwner=null,journeyFuture=[],bookingPage=1,bookingOwner=null;
let notesPage=1,notesOwner=null;
const progressExpiryLabel=r=>{
 const label=seoulDateTimeLabel(expiryMillis(r));
 return label?'유효기간: '+label:'유효기간 정보 없음';
};
function renderProgressPasses(){
 const e=$('#progressPasses');if(!e)return;e.replaceChildren();
 const durations=student?[25,50,100]:[];
 if(!durations.length){e.append(make('p','tiny','보유 수강권이 없습니다.'));return}
 const fmtCount=n=>Number(n).toLocaleString('en-US',{maximumFractionDigits:2});
 // This summary lists usable bundles only; completed or expired purchases remain in charge history.
 const orders=studentPassOrders().filter(r=>durations.includes(Number(r.duration))&&activePass(r)&&Number(r.remaining)>0&&Number(r.quantity)>0).sort((a,b)=>Number(a.duration)-Number(b.duration)||expiryMillis(a)-expiryMillis(b)||Number(a.created)-Number(b.created));
 const remainingOf=r=>activePass(r)?Math.min(Number(r.quantity),Math.max(0,Number(r.remaining))):0;
 // Show totals only when the bundles alone would not express the complete balance.
 const sameBalance=orders.length===1&&durations.length===1&&Number(orders[0].duration)===durations[0]&&Math.abs(Number(balance(durations[0]))-remainingOf(orders[0]))<1e-8;
 if(!sameBalance){
  const totals=make('div','journey-pass-totals');
  for(const n of durations){const cell=make('div','journey-pass-cell');cell.dataset.duration=String(n);cell.append(make('b','',fmtCount(balance(n))+'회'),make('span','',n+'분 수강권'));totals.append(cell)}
  e.append(totals);
 }
 if(!orders.length)return;
 const grid=make('div','journey-bundles');
 for(const r of orders){
  const n=Number(r.duration),qty=Number(r.quantity),remaining=remainingOf(r),expired=expiryMillis(r)<Date.now(),card=make('div','journey-bundle'),head=make('div','journey-bundle-head'),blocks=make('div','pass-blocks');
  head.append(make('b','',n+'분 수강권'),make('span','tiny','잔여 '+fmtCount(remaining)+' / '+fmtCount(qty)+'회'));
  blocks.setAttribute('role','list');blocks.setAttribute('aria-label',n+'분 수강권');
  for(let i=0;i<Math.ceil(qty);i++){
   const available=Math.max(0,Math.min(1,remaining-i)),block=make('span','pass-block pass-block--'+n+(available===0?' unavailable':available<1?' partial':''),available===1?n+'분':available>0?fmtCount(available)+'회':'');
   if(available>0&&available<1)block.style.setProperty('--pass-available',(available*100)+'%');
   block.setAttribute('role','listitem');
   block.setAttribute('aria-label',n+'분 수강권 '+(available>0?'잔여 '+fmtCount(available)+'회':expired?'만료':'차감 또는 사용 불가'));blocks.append(block);
  }
  card.append(head,blocks,make('p','tiny',expired?'유효기간 만료':progressExpiryLabel(r)));grid.append(card);
 }
 const visual=make('div','journey-visual-area');visual.append(grid);e.append(visual);
}
function paginateLessonNotes(){
 const el=$('#studentRecords'),nav=$('#lessonNotesPager'),select=$('#lessonNotesYear'),rows=Array.from(el.children).filter(r=>r.classList.contains('admin-row'));
 if(notesOwner!==student?.id){notesOwner=student?.id;notesPage=1;select.value='recent';$('#lessonNoteSearch').value=''}
 const old=select.value||'recent',monthOf=r=>/^\d{4}-(0[1-9]|1[0-2])-/.test(r.dataset.lessonDate||'')?r.dataset.lessonDate.slice(0,7):'unknown';
 const months=[...new Set(rows.map(monthOf))].sort((a,b)=>a==='unknown'?1:b==='unknown'?-1:b.localeCompare(a));
 select.replaceChildren(new Option('최신 6개','recent'));for(const m of months){const label=m==='unknown'?'날짜 미기록':studioMonthLabel(m);select.add(new Option(label,m))}select.value=months.includes(old)?old:'recent';
 const query=$('#lessonNoteSearch').value.trim(),matched=rows.filter(r=>(select.value==='recent'||monthOf(r)===select.value)&&matchesSearch(query,r.dataset.lessonDate,r.querySelector('div')?.textContent,lessonSearchOwner===student?.id?lessonSearchIndex.get(r.dataset.bookingId):'')),filtered=select.value==='recent'&&!query?matched.slice(0,6):matched,batch=studioListPage(filtered,notesPage,6);
 notesPage=batch.page;const start=batch.start,visible=new Set(batch.items);
 $('#lessonNotesCount').textContent=select.value==='recent'&&!query&&rows.length?(filtered.length<rows.length?`최근 ${filtered.length}건 · `:'')+`전체 ${rows.length}건`:filtered.length?`총 ${filtered.length}건 · ${start+1}–${batch.end}건`:'총 0건';
 rows.forEach(r=>{const hide=!visible.has(r);r.classList.toggle('hidden',hide);if(hide)r.querySelectorAll('details[open]').forEach(d=>d.open=false)});
 studioPager(nav,batch,p=>{notesPage=p;paginateLessonNotes()});
}

$('#lessonNotesOpen').onclick=()=>activateMyLessonTab('lessons');
$('#lessonNotesYear').onchange=()=>{notesPage=1;paginateLessonNotes()};

function openJourneyReservations(){if(!student||admin)return;view('student');selectBookingPane('upcoming');}
function renderJourneyFuture(){
 const list=$('#progressNext'),nav=$('#progressCalendar');
 list.replaceChildren();nav.replaceChildren();
 const rows=journeyFuture.slice().sort(compareLessonStart),r=rows.find(isConfirmedLesson)||rows[0];
 if(!r){list.append(make('p','tiny','예정된 수업이 없습니다.'),button('수업 예약하기','secondary',()=>{resetEdit();view('student')}));return}
 const days=Math.round((Date.parse(r.date+'T00:00:00Z')-Date.parse(today()+'T00:00:00Z'))/86400000);
 const row=button('','journey-next-feature',openJourneyReservations);
 row.setAttribute('aria-label','예약 상세 보기 · '+studentDateLabel(r.date)+' '+studentTimeRange(r.start,r.end));
 const status=isConfirmedLesson(r)?'예약 확정':({pending:'결제 대기',processing:'처리 중',review:'결제 확인 중'})[r.status]||r.status;
 const loc=r.lesson_mode==='online'?'온라인 · Google Meet':r.lesson_location==='bangbae'?'방배역':'영등포구청역';
 const date=make('strong','journey-next-when',studentDateLabel(r.date)+' · '+r.start+'–'+r.end),meta=make('span','journey-next-meta',loc+' · '+status),tag=make('span','journey-next-tag',days===0?'오늘':days>0?'D-'+days:'진행 중');
 row.append(date,meta,tag);list.append(row);
}
function renderStudentProgress(completed,future){$('#studentProgress').classList.toggle('hidden',!!student?.guest_trial);if(journeyOwner!==student?.id){journeyOwner=student?.id;journeyNextPage=1}journeyFuture=future;renderJourneyFuture()}
function studentTimeRange(start,end){const label=t=>{const [h,m]=t.split(':').map(Number);return (h<12?'오전 ':'오후 ')+(h%12||12)+':'+String(m).padStart(2,'0')};return label(start)+'–'+label(end)}
function studentBookingLimit(days){const d=new Date(today()+'T12:00:00Z');if(days===null){const day=d.getUTCDate();d.setUTCDate(1);d.setUTCMonth(d.getUTCMonth()+1);const last=new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,0)).getUTCDate();d.setUTCDate(Math.min(day,last))}else d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10)}
let bookingScope='';
function paginateBookingRows(){const el=$('#upcomingRecords'),all=Array.from(el.children).filter(r=>r.dataset.lessonDate),nav=$('#upcomingPager'),profile=$('#upcomingCard').parentElement===$('#profileReservationSlot'),scope=profile?'all':'month',rows=all.filter(r=>profile||r.dataset.lessonDate<=studentBookingLimit(null));if(bookingOwner!==student?.id||bookingScope!==scope){bookingOwner=student?.id;bookingScope=scope;bookingPage=1}const batch=studioListPage(rows,bookingPage,3);bookingPage=batch.page;const visible=new Set(batch.items);all.forEach(r=>r.classList.toggle('hidden',!visible.has(r)));el.querySelector('.booking-empty-filter')?.remove();if(all.length&&!rows.length)el.append(make('p','tiny booking-empty-filter','예정된 수업이 없습니다.'));studioPager(nav,batch,p=>{bookingPage=p;paginateBookingRows()},'count')}
let calendarSubscriptionURL='',calendarSubscriptionOwner=null,calendarSubscriptionEpoch=0;
const calendarSubscriptionButtons=['calendarSubscriptionCopy','calendarSubscriptionApple','calendarSubscriptionGoogle','calendarSubscriptionRevoke'];
function clearCalendarSubscription(){calendarSubscriptionEpoch++;calendarSubscriptionURL='';calendarSubscriptionOwner=null;$('#calendarSubscriptionAddress').value='';setStudioNotice($('#calendarSubscriptionStatus'));if($('#calendarSubscriptionDialog').open)$('#calendarSubscriptionDialog').close();}
const calendarSubscriptionCurrent=(owner,epoch)=>student?.id===owner&&!admin&&epoch===calendarSubscriptionEpoch&&$('#calendarSubscriptionDialog').open;
async function calendarSubscription(action='get'){if(!student||admin||local||config.review||student.guest_trial)return;const owner=student.id,epoch=++calendarSubscriptionEpoch,status=$('#calendarSubscriptionStatus'),check=$('#calendarSubscriptionCheck');check.disabled=true;setStudioNotice(status,'확인 중…','info');try{const d=await api('student/calendar-subscription',{action});if(!calendarSubscriptionCurrent(owner,epoch))return;const u=d.path?new URL(d.url||d.path,location.origin):null;if(u&&u.protocol!=='https:')throw Error('보안 구독 주소를 확인해 주세요.');calendarSubscriptionURL=u?u.href:'';calendarSubscriptionOwner=owner;$('#calendarSubscriptionAddress').value=calendarSubscriptionURL;setStudioNotice(status,action==='revoke'?'기존 구독 주소가 해제되었습니다. 새로 등록하려면 창을 다시 열어 주세요.':d.last_fetched?'마지막 구독 주소 조회: '+seoulTimestamp(d.last_fetched)+' KST (개인 캘린더에서 일정 표시를 확인해 주세요.)':'구독 주소 준비 완료 · 아직 외부 캘린더의 조회 기록이 없습니다.',action==='revoke'?'success':'info');for(const id of calendarSubscriptionButtons)$('#'+id).disabled=!calendarSubscriptionURL;}catch(e){if(calendarSubscriptionCurrent(owner,epoch)){calendarSubscriptionURL='';$('#calendarSubscriptionAddress').value='';setStudioNotice(status,e.message,'error');for(const id of calendarSubscriptionButtons)$('#'+id).disabled=true;}}finally{if(calendarSubscriptionCurrent(owner,epoch))check.disabled=action==='revoke'&&!calendarSubscriptionURL;}}
for(const b of document.querySelectorAll('[data-calendar-subscribe]'))b.onclick=()=>{if(!student||admin||student.guest_trial||local||config.review)return;clearCalendarSubscription();for(const id of calendarSubscriptionButtons)$('#'+id).disabled=true;$('#calendarSubscriptionDialog').showModal();calendarSubscription();};
$('#calendarSubscriptionClose').onclick=clearCalendarSubscription;
$('#calendarSubscriptionDialog').addEventListener('close',()=>{if(!$('#calendarSubscriptionDialog').open){calendarSubscriptionEpoch++;calendarSubscriptionURL='';calendarSubscriptionOwner=null;$('#calendarSubscriptionAddress').value='';setStudioNotice($('#calendarSubscriptionStatus'));}});
$('#calendarSubscriptionAddress').onclick=e=>e.target.select();
async function copyCalendarAddress(){if(calendarSubscriptionOwner!==student?.id||!calendarSubscriptionURL)return;const owner=student.id,epoch=calendarSubscriptionEpoch;try{await copyStudioText(calendarSubscriptionURL);if(calendarSubscriptionCurrent(owner,epoch))setStudioNotice($('#calendarSubscriptionStatus'),'구독 주소를 복사했습니다. 캘린더의 URL 추가란에 붙여 넣으세요.','success');}catch{if(calendarSubscriptionCurrent(owner,epoch)){$('#calendarSubscriptionAddress').focus();$('#calendarSubscriptionAddress').select();setStudioNotice($('#calendarSubscriptionStatus'),'위 주소를 길게 눌러 복사해 주세요.','info');}}}
$('#calendarSubscriptionCopy').onclick=copyCalendarAddress;
$('#calendarSubscriptionApple').onclick=()=>{if(window.studioStudentPreview)return setStudioNotice($('#calendarSubscriptionStatus'),'샘플 · Apple 캘린더 연결을 연습했어요.','success');if(calendarSubscriptionOwner===student?.id&&calendarSubscriptionURL)location.href=calendarSubscriptionURL.replace(/^https:/,'webcal:')};
$('#calendarSubscriptionGoogle').onclick=()=>{if(window.studioStudentPreview)return setStudioNotice($('#calendarSubscriptionStatus'),'샘플 · Google 캘린더 연결을 연습했어요.','success');if(calendarSubscriptionOwner===student?.id&&calendarSubscriptionURL){window.open('https://calendar.google.com/calendar/u/0/r/settings/addbyurl','_blank','noopener,noreferrer');copyCalendarAddress();}};
$('#calendarSubscriptionCheck').onclick=()=>calendarSubscription();
$('#calendarSubscriptionRevoke').onclick=()=>{if(calendarSubscriptionOwner===student?.id&&confirm('현재 구독 주소를 비활성화하시겠습니까?'))calendarSubscription('revoke')};



let lessonSearchOwner=null,lessonSearchIndex=new Map();
function matchesSearch(query,...fields){const q=String(query||'').trim().toLocaleLowerCase();const hay=fields.filter(x=>x!=null).join(' ').toLocaleLowerCase();return !q||q.split(/\s+/).every(word=>hay.includes(word))}
function filterSavedItems(items,id,searchId,predicate=()=>true){const select=$('#'+id),query=$('#'+searchId).value.trim();syncMonthOptions(select,items,'all','전체 기간');return items.filter(r=>predicate(r)&&(select.value==='all'||boardMonthKey(r.created)===select.value)&&matchesSearch(query,r.expression,r.meaning,r.title,r.text,r.category,r.memo,notebookSourceLabels[notebookSourceKind(r)]))}
$('#vocabFolder').onchange=$('#vocabMonth').onchange=$('#vocabSearch').oninput=()=>{vocabPage=1;renderVocabulary()};
notebookAction($('#scrapAdd'),'scrap','스크랩에 추가',true);
$('#scrapAdd').onclick=()=>openScrapSaveDialog('',()=>loadVocabulary());
$('#scrapSource').onchange=$('#scrapMonth').onchange=$('#scrapSearch').oninput=()=>{scrapPage=1;renderScraps()};
$('#lessonNoteSearch').oninput=()=>{notesPage=1;paginateLessonNotes()};
for(const t of [false,true])$(t?'#adminBoardSearch':'#boardSearch').oninput=()=>{boardViewState(t).page=1;renderBoardPage(t)};
function validateUsername(value){const x=String(value||'').trim().toLowerCase();if(!/^[a-z0-9_]{4,24}$/.test(x)||['admin','teacher','administrator','moderator'].includes(x))throw Error('아이디는 영문·숫자·밑줄 4–24자로 입력해 주세요. 관리자용 아이디는 사용할 수 없습니다.');return x}
// The nickname is optional. Until a member sets one, their English name is shown as before.
function renderPublicId(){
 if(!student)return;
 const nickname=$('#profileNickname'),first=$('#profileEnglishFirst'),last=$('#profileEnglishLast'),middle=$('#profileEnglishMiddle');
 const disabled=!!config.review||!!student.guest_trial;
 nickname.value=student.nickname||'';first.value=student.english_first_name||'';last.value=student.english_last_name||'';
 nickname.readOnly=first.readOnly=last.readOnly=disabled;
 middle.value=student.english_middle_initial||'';middle.disabled=disabled||!middle.value;
 $('#profileMiddleField').classList.toggle('hidden',!middle.value);
 $('#savePublicId').classList.toggle('hidden',disabled);
 setStudioNotice($('#publicIdStatus'));
 const display=englishDisplayName(first.value,last.value,student.english_middle_initial);
 $('#publicIdHint').textContent=student.nickname?'공유 일기와 댓글 표시 이름: '+student.nickname:
  display?'댓글 표시 이름: '+display+'. 닉네임을 정하면 공유 일기와 댓글에 닉네임이 보여요.':
  '닉네임이나 영문 이름을 설정해 주세요. 기존 표시 이름: '+(student.public_id||student.username||localPublicId(student.id));
}
async function saveNickname(nickname,owner){
 if(local){
  const rows=localStudents(),r=rows.find(s=>s.id===owner);if(!r)throw Error('다시 로그인해 주세요.');
  r.nickname=nickname||null;setLocalStudents(rows);student=safeStudent(r);return true;
 }
 const response=await api('student/nickname',{nickname});
 if(student?.id!==owner)return false;
 student=response.student;return true;
}
async function saveEnglishName(names,owner){
 const {english_first_name,english_last_name,english_middle_initial}=names;
 if(local){
  const rows=localStudents(),r=rows.find(s=>s.id===owner);if(!r)throw Error('다시 로그인해 주세요.');
  const same=englishDisplayName(r.english_first_name,r.english_last_name).toLowerCase()===englishDisplayName(english_first_name,english_last_name).toLowerCase();
  Object.assign(r,{english_first_name,english_last_name,english_middle_initial:localMiddleInitial(english_first_name,english_last_name,english_middle_initial,owner,same?r.english_middle_initial:'')});
  setLocalStudents(rows);student=safeStudent(r);return true;
 }
 const response=await api('student/english-name',names);
 if(student?.id!==owner)return false;
 student=response.student;return true;
}
$('#savePublicId').onclick=async()=>{
 if(!student||student.guest_trial||config.review)return;
 const owner=student.id,b=$('#savePublicId'),middle=$('#profileEnglishMiddle');
 const nickname=$('#profileNickname').value.trim().replace(/\s+/g,' '),first=$('#profileEnglishFirst').value.trim(),last=$('#profileEnglishLast').value.trim(),initial=middle.disabled?'':middle.value.trim();
 const renamed=first!==(student.english_first_name||'')||last!==(student.english_last_name||'')||initial!==(student.english_middle_initial||'');
 b.disabled=true;
 try{
  // Check the English name first, so a typing mistake there never leaves half of the form saved.
  const names=renamed?{english_first_name:validateEnglishName(first),english_last_name:validateEnglishName(last),english_middle_initial:initial}:null;
  if(names&&!await saveEnglishName(names,owner))return;
  if(nickname!==(student.nickname||'')&&!await saveNickname(nickname,owner))return;
  renderPublicId();renderAvatar();setStudioNotice($('#publicIdStatus'),'공개 프로필이 저장되었습니다.','success');
 }catch(e){
  if(e.response?.field==='english_middle_initial'){$('#profileMiddleField').classList.remove('hidden');middle.disabled=false;middle.focus()}
  if(e.response?.field==='nickname')$('#profileNickname').focus();
  setStudioNotice($('#publicIdStatus'),e.message,'error');
 }finally{b.disabled=false}
};



