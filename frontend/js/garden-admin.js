// Preview the same artwork as My Learning with a stable, synthetic variety order.
window.studioGardenAdmin=(()=>{
 const panel=document.getElementById('gardenAdmin');
 if(!panel)return;
 const item=id=>panel.querySelector('#'+id);
 const tabs=Array.from(panel.querySelectorAll('.garden-admin-tabs button'));
 const atlas=item('gardenAtlas'),stages=item('gardenStages'),editor=item('gardenWaterEditor');
 const select=item('gardenPlantSelect'),slider=item('gardenPoints'),wilt=item('gardenWilt');
 const art=StudioGardenArt,identity='garden-catalog';
 let plants,cleanup,active=atlas;
 const allowed=()=>admin&&!student&&!config.review&&!local&&!window.studioStudentPreview;
 const visible=()=>allowed()&&currentStudioView==='teacherProfile'&&panel.open;
 const state=(cycle,n)=>art.growth('',n,cycle,null,identity);
 function illustration(g,current=true,condition=0){
  const box=make('span','garden-admin-picture');
  box.innerHTML=art.plant(g.stage,g.n,g.cycle,identity,'catalog',condition,undefined,current);
  return box;
 }
 function preview(en,ko){
  if(!visible())return;
  const g=state(Number(select.value),Number(slider.value));
  const svg=illustration(g,true,Number(wilt.value)).firstElementChild;
  window.studioFriends.presentWaterMessage(svg,g.n,[en,ko]);
 }
 function showPoint(n){
  const g=state(Number(select.value),n);
  slider.value=String(n);
  wilt.disabled=g.stage===0||g.target==='buried';
  item('gardenStageArt').replaceChildren(illustration(g,true,Number(wilt.value)));
  item('gardenStageGoal').textContent=g.goal;
  item('gardenStageMeter').replaceChildren(gardenLeaves(g));
  item('gardenPointsLabel').value=n+'점';
  for(const b of stages.querySelectorAll('[data-point]')){
   b.setAttribute('aria-pressed',String(Number(b.dataset.point)===n));
  }
 }
 function showStages(){
  const cycle=Number(select.value),plant=art.variety(identity,cycle),fruit=plant.fruit;
  item('gardenStageMeaning').replaceChildren(gardenMeaning(plant));
  const landmarks=[
   [0,'씨앗'],[1,'싹 틔우기'],[2,'어린 싹'],[3,'떡잎 펼치기'],[4,'떡잎'],
   [5,'새싹'],[15,'잎'],[35,'꽃봉오리'],[43,'개화'],[51,'만개'],
   [60,fruit?'어린 열매':'씨 맺기'],[70,fruit?'열매 성장':'씨앗 성장'],
   [80,fruit?'열매 익기':'씨앗 익기'],[89,fruit?'익은 열매':'여문 씨앗'],[90,'물주기']
  ];
  stages.querySelector('.garden-admin-grid').replaceChildren(...landmarks.map(([n,label])=>{
   const b=button('','secondary garden-admin-tile',()=>showPoint(n));
   b.dataset.point=n;
   b.append(illustration(state(cycle,n)),make('span','',label));
   return b;
  }));
  showPoint(Number(slider.value));
 }
 function buildAtlas(){
  plants=Array.from({length:art.speciesCount},(_,cycle)=>({cycle,...art.variety(identity,cycle)}))
   .sort((a,b)=>a.ko.localeCompare(b.ko,'ko'));
  select.replaceChildren(...plants.map(p=>new Option(p.ko+' · '+p.name,String(p.cycle))));
  item('gardenAtlasHint').textContent='식물 '+plants.length+'종 · 그림을 누르면 성장 단계를 볼 수 있어요.';
  atlas.querySelector('.garden-admin-grid').replaceChildren(...plants.map(p=>{
   const b=button('','secondary garden-admin-tile',()=>{
    select.value=String(p.cycle);
    show(stages);
    select.focus({preventScroll:true});
    tabs[0].parentElement.scrollIntoView({block:'nearest'});
   });
   const pair=make('span','garden-admin-pair');
   pair.append(illustration(state(p.cycle,51)),illustration(state(p.cycle,99),false));
   const name=make('span','',p.name);name.lang='en';
   b.append(pair,make('span','',p.ko),name,gardenMeaning(p));
   return b;
  }));
 }
 function show(section){
  if(!visible())return;
  if(!plants)buildAtlas();
  active=section;
  for(const tab of tabs){
   const el=item(tab.getAttribute('aria-controls'));
   el.hidden=el!==section;
   tab.setAttribute('aria-pressed',String(!el.hidden));
  }
  if(section===stages)showStages();
  if(section===editor){
   if(cleanup)cleanup.refresh();
   else cleanup=mountGardenWaterEditor(editor,{defaults:window.studioFriends.defaults(),preview});
  }
 }
 function sync(){
  const hidden=!allowed();
  panel.hidden=hidden;
  if(hidden){
   panel.open=false;
   cleanup?.();cleanup=null;
   active=atlas;
  }
 }
 panel.addEventListener('toggle',()=>{if(visible())show(active)});
 for(const tab of tabs)tab.onclick=()=>show(item(tab.getAttribute('aria-controls')));
 item('gardenMeaningToggle').onclick=event=>{
  const showing=atlas.classList.toggle('show-meanings');
  event.currentTarget.setAttribute('aria-pressed',String(showing));
  event.currentTarget.textContent=showing?'꽃말 접기':'꽃말 보기';
 };
 select.onchange=showStages;
 slider.oninput=()=>showPoint(Number(slider.value));
 wilt.onchange=()=>showPoint(Number(slider.value));
 const water=item('gardenPreviewWater'),status=item('gardenPreviewStatus');
 water.onclick=async()=>{
  if(!visible()||water.disabled)return;
  water.disabled=true;status.textContent='';
  try{
   const {items}=await studioJsonRequest('admin/garden/water-messages',undefined,'GET',{noStore:true});
   if(visible()&&active===stages)preview(...window.studioFriends.pickWaterMessage(items.map(({en,ko})=>[en,ko])));
  }catch(error){if(visible())status.textContent=error.message}
  finally{water.disabled=false}
 };
 return {sync};
})();
