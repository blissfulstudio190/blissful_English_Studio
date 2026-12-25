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
function gardenPicture(host,svg,label,description,mature=false){
 host.classList.add('garden-picture');
 const meaning=label?.querySelector('.garden-meaning');
 const tag=meaning?'button':'div';
 let picture=host.firstElementChild;
 if(picture?.localName!==tag){
  picture=meaning?button('','garden-illustration'):make('div','garden-illustration');
  // A touch press can end before a hover animation is painted.
  picture.onpointerup=event=>{
   if(event.pointerType==='touch'&&!matchMedia('(prefers-reduced-motion: reduce)').matches){
    picture.classList.add('garden-sway');
   }
  };
  picture.onanimationend=picture.onanimationcancel=event=>{
   if(event.animationName!=='garden-breeze'||!picture.classList.contains('garden-sway'))return;
   // Blurring the focused flower can deliver animationcancel after the next touch.
   // Only clear the touch state when no newer breeze is playing on this crown.
   if(event.target.getAnimations().some(a=>a.animationName===event.animationName&&a.playState==='running'))return;
   picture.classList.remove('garden-sway');
  };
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
function paintGarden(d){
 gardenOrder=d.variety_order;
 const {g,show}=gardenView(d,gardenOwner,'garden');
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
 if(gardenSeenMaster===null)gardenLoading('Loading your garden…');
 const current=()=>id===qaIdentity()&&seq===gardenRequest;
 try{
  const d=await learningApi('garden');
  if(!current())return;
  if(!Number.isFinite(d.points)||!Number.isFinite(d.growth_points))throw Error('Invalid garden data');
  paintGarden(d);
  gardenLoading('');
 }catch(err){
  if(current())gardenLoading('Could not load your garden.',true);
 }
}
$('#gardenRetry').onclick=refreshGarden;
async function gardenCredit(activity,text,identity){if(local||!identity.startsWith('student:')||identity!==qaIdentity()||!text||!window.crypto?.subtle)return;try{const normal=String(text).normalize('NFKC').trim().replace(/\s+/g,' ').toLowerCase(),digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(normal)),item_hash=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');if(identity!==qaIdentity())return;await learningApi('garden',{activity,item_hash});if(identity===qaIdentity()){refreshGarden();if(currentStudioView==='myLessons')void refreshLearningOverview();refreshSiteNotices()}}catch{}}
