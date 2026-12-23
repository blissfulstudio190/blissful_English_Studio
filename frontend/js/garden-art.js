// Pure, deterministic artwork shared by the student and teacher learning views.
const StudioGardenArt = (() => {
const bloomAt=43, formAt=60, fruitAt=80, ripeAt=90;
const meterSteps=5;
// Keep the stored growth thresholds and species paths intact. Each next milestone
// has its own label, illustration and five progress illustrations.
function gardenGoal(n,dry){
 if(n<5)return ['Until it sprouts','sprout',0,5];
 if(n<15)return ['Until it grows','leaves',5,15];
 if(n<35)return ['Until it buds','bud',15,35];
 // Opening and full bloom both belong to the blooming milestone.
 if(n<formAt)return ['Until it blooms','blossom',35,formAt];
 if(!dry&&n<fruitAt)return ['Until it fruits','fruit',formAt,fruitAt];
 if(n<ripeAt)return ['Until it seeds','seed',dry?formAt:fruitAt,ripeAt];
 return ['Until a seed is buried','buried',ripeAt,100];
}

function gardenGrowth(level,points,masterCount=0,lockedLevel=null,identity='',order){
 const n=Math.max(0,Math.min(99,Math.floor(Number(points)||0)));
 const stage=n<5?0:n<15?1:n<35?2:n<formAt?3:4;
 const cycle=Number.isSafeInteger(masterCount)&&masterCount>0?masterCount:0;
 const master=cycle>0&&stage===0;
 const plant=gardenVariety(identity,cycle,order),dry=!plant.fruit;
 const [goal,target,start,end]=gardenGoal(n,dry);
 const marker={sprout:'sprouting',leaves:'leaf',bud:'bud',blossom:'bloom',fruit:'fruit-forming',seed:plant.fruit?'fruit-ripening':'pod',buried:'water'}[target];
 const bloomed=n>=bloomAt;
 // The last seed frame fills the fifth drawing before the meter resets at 5.
 const progress=target==='sprout'?n/(end-1):(n-start)/(end-start);
 const leaves=Array.from({length:meterSteps},(_,i)=>Math.max(0,Math.min(1,progress*meterSteps-i)));
 const phase=target==='buried'?goal:stage===0?(master?'New seed':'Seed'):stage===1?'Sprout':stage===2?'Leaves':
   !bloomed?'Buds':n<51?'In bloom':n<formAt?'Full bloom':dry?'Developing seeds':
   n<70?'Young fruit':n<80?'Growing fruit':'Ripening fruit';
 return {level,stage,n,progress,phase,goal,master,lockedLevel,cycle,plant,bloomed,target,marker,leaves};
}

// Split a gain into one step per milestone. Totals count 100 points for each finished
// plant; start and end count filled drawings, so every step ends on a real meter state.
function gardenGain(from,to,identity='',order){
 const steps=[];
 if(!Number.isSafeInteger(from)||!Number.isSafeInteger(to)||from<0)return steps;
 const state=total=>gardenGrowth('',total%100,Math.floor(total/100),null,identity,order);
 const units=g=>g.leaves.reduce((sum,fill)=>sum+fill,0);
 while(from<to){
  const g=state(from),goal=from-g.n+gardenGoal(g.n,!g.plant.fruit)[3];
  const complete=to>=goal;
  steps.push({cycle:g.cycle,n:g.n,start:units(g),end:complete?meterSteps:units(state(to)),complete});
  from=complete?goal:to;
 }
 // After a long absence, show the most recent milestones instead of every plant.
 return steps.slice(-6);
}

// The goal uses the same watercolor parts as the current plant; buds and
// open blooms are deliberately different pictures.
function goalArtwork(target,plant){
 if(target==='sprout'||target==='leaves'){
  const young=target==='sprout';
  const view=young?'72 62 136 158':'32 58 216 164';
  return `<svg width="30" height="30" viewBox="${view}">${shoot(plant,young?5:34)}</svg>`;
 }
 if(target==='bud')return tile('buds',plant.index,0,0,30);
 if(target==='blossom')return tile('flowers',plant.index,0,0,30);
 if(target==='fruit')return fruitStudy(plant,30,0,15,15);
 if(target==='seed')return tile('kernels',plant.index,0,0,30);
 // Prepare the soil for a hidden seed: bare pot with water falling from above.
 return wateringPot(30);
}
// Each forming marker is a different botanical moment, rather than five copies
// of a mature fruit. Ripening then reuses the same fruit with increasing size
// and the harvest renderer's pigment shift from green to its natural ripe color.
function fruitStudy(plant,size,progress,cx=15,cy=13){
 const art=tile('fruit',harvestCell(plant),cx-size/2,cy-size/2,size);
 return `<g style="filter:${harvestPigment(progress)}">${art}</g>`;
}
function formingFruitMarker(plant,i){
 if(i===0)return tile('flowers',plant.index,2,0,26);
 if(i===1){
  const flower=tile('flowers',plant.index,1,0,20);
  return `<g opacity=".78" style="filter:saturate(.65)">${flower}</g>${fruitStudy(plant,13,0,19,18)}`;
 }
 return fruitStudy(plant,[0,0,15,20,26][i],0);
}
function ripeningFruitMarker(plant,i){
 return fruitStudy(plant,[18,20,22,24,26][i],i/4);
}
// The plant's own shoot gains one leaf at a time.
function sproutingLeaves(plant,i){
 const leaves=foliageBlades(plant,plant.leaf==='rosette'?34:15).slice(0,i+1).join('');
 const stalk=plant.leaf==='rosette'?'':stem('M140 215 C158 176 124 163 138 124',plant);
 return `<svg width="30" height="26" viewBox="42 72 196 150">${stalk}${leaves}</svg>`;
}
// Bud, first color, half open, wide open, then a full cluster of flowers.
function bloomingMarker(plant,i){
 const flower=(x,y,size,squeeze=1)=>`<g transform="translate(${x} ${y}) scale(${squeeze} 1)">${tile('flowers',plant.index,-size/2,-size/2,size)}</g>`;
 if(i===0)return tile('buds',plant.index,4,2,22);
 if(i===1)return tile('buds',plant.index,4,3,22)+flower(15,8.5,14,.72);
 if(i===2)return flower(15,13,19,.86);
 if(i===3)return flower(15,13,25);
 return flower(8,17,15)+flower(22.5,16.5,15)+flower(15,9.5,19);
}
function waterMarker(){
 return `<path d="M15 2.5C12.5 8 7.5 12 7.5 16.8a7.5 7.2 0 0 0 15 0C22.5 12 17.5 8 15 2.5Z" fill="#7fb4da" stroke="#5b93c0" stroke-width=".8"/>
  <path d="M15 5C13.5 9 9.6 12.6 9.6 16.6a5.2 5.2 0 0 0 3 4.6C11 16.5 13.6 10 15 5Z" fill="#a9d0ea"/><ellipse cx="18.3" cy="17" rx="1.3" ry="2.4" fill="#d9edf8" transform="rotate(18 18.3 17)"/>`;
}
// Share one fill mechanism; only the marker artwork changes for the current goal.
function progressMarker(marker,plant,i){
 if(marker==='sprouting'){
  const box=['104 161 72 62','95 158 90 64','98 147 96 76','90 130 110 91','81 107 118 113'][i];
  return `<svg width="30" height="26" viewBox="${box}" overflow="hidden">${seedling(plant,i)}</svg>`;
 }
 if(marker==='leaf')return sproutingLeaves(plant,i);
 if(marker==='bud'){const size=[11,14,18,22,26][i];return tile('buds',plant.index,15-size/2,26-size,size)}
 if(marker==='bloom')return bloomingMarker(plant,i);
 if(marker==='fruit-forming')return formingFruitMarker(plant,i);
 if(marker==='fruit-ripening')return ripeningFruitMarker(plant,i);
 if(marker==='pod'){const size=[14,17,20,23,26][i];return `<g style="filter:${podPigment(i/4)}">${tile('seeds',harvestCell(plant),15-size/2,26-size,size)}</g>`}
 return waterMarker();
}
// A live meter keeps every wash and color layer in place while a gain fills it.
function gardenMeter({leaves,target,marker,plant},live=false){
 const row=leaves.map((fill,i)=>{
  const art=progressMarker(marker,plant,i);
  const wash=live||fill<1?`<g class="garden-leaf-wash">${art}</g>`:'';
  const color=live?`<svg class="garden-fill" width="${fill*30}" height="26" overflow="hidden">${art}</svg>`:fill===1?art:fill===0?'':`<svg width="${fill*30}" height="26" overflow="hidden">${art}</svg>`;
  return `<svg viewBox="0 0 30 26" data-garden-marker="${marker}" data-garden-step="${i+1}" aria-hidden="true" overflow="hidden">${wash}${color}</svg>`;
 }).join('');
 return row+`<svg viewBox="0 0 30 30" data-garden-target="${target}" aria-hidden="true" overflow="hidden">${goalArtwork(target,plant)}</svg>`;
}

// English equivalents of Korean flower meanings in the National Institute of
// Horticultural and Herbal Science's flower dictionary (page index in comments).
// https://nihhs.go.kr/usr/persnal/Flower_library.do
// The remaining meanings follow Kate Greenaway, Language of Flowers,
// https://www.gutenberg.org/ebooks/31591, except the wish on a dandelion
// (https://folklore.usc.edu/dandelions/). Meanings vary by tradition.
// The order is part of the saved cycle mapping. Keep the v1 wheel stable.
const species=[
 //                         English name, meaning, Korean name, meaning, fruit, bud color, bloom and harvest diameters
 ['akebia','Chocolate Vine','The chocolate vine represents talent.','으름꽃','으름꽃은 타고난 재능을 상징해요.',true,3,80,76], // 26
 ['cherry','Cherry Blossom','Cherry blossoms symbolize inner beauty.','벚꽃','벚꽃은 마음의 아름다움을 상징해요.',true,0,87,88], // 31
 ['cornel','Japanese Cornel','The Japanese cornel symbolizes constancy.','산수유꽃','산수유꽃은 변함없는 마음을 뜻해요.',true,2,79,72], // 31
 ['plum','Plum Blossom','Plum blossoms symbolize a pure heart.','매화','매화는 깨끗한 마음을 상징해요.',true,4,78,81], // 27
 ['pomegranate','Pomegranate Blossom','The pomegranate blossom represents the elegance that comes with age.','석류꽃','석류꽃은 세월이 흐르며 깊어지는 아름다움을 뜻해요.',true,4,94,76], // 8
 ['yuzu','Yuzu Blossom','Yuzu blossoms signal good news.','유자꽃','유자꽃은 기쁜 소식을 전해요.',true,1,85,80], // 2
 ['rose','Rugosa Rose','The rugosa rose symbolizes gentleness.','해당화','해당화는 온화한 마음을 상징해요.',true,0,93,70], // 24
 ['pear','Pear Blossom','Pear blossoms offer a message of comfort.','서양배꽃','서양배꽃은 위로의 마음을 전해요.',true,1,83,78],
 ['lemon','Lemon Blossom','The lemon blossom represents faithfulness in love.','레몬꽃','레몬꽃은 사랑의 약속을 지키는 마음을 뜻해요.',true,1,85,83],
 ['olive','Olive','The olive blossom stands for peace.','올리브꽃','올리브꽃은 평화를 상징해요.',true,1,77,68],
 ['arbutus','Strawberry Tree','The strawberry tree blossom symbolizes respect and love.','딸기나무꽃','딸기나무꽃은 존중과 사랑을 상징해요.',true,0,82,71],
 // Dry seed heads and capsules have their own post-bloom path.
 ['dandelion','Dandelion','A dandelion carries a wish.','민들레','민들레는 소원을 담고 있어요.',false,2,90,95],
 ['sunflower','Dwarf Sunflower','The dwarf sunflower symbolizes adoration.','키 작은 해바라기','키 작은 해바라기는 누군가를 깊이 사랑하는 마음을 뜻해요.',false,2,104,92],
 ['daisy','Daisy','The daisy represents innocence.','데이지','데이지는 순수함을 상징해요.',false,1,87,56],
 ['poppy','Red Poppy','The red poppy offers comfort in times of sorrow.','붉은 개양귀비','붉은 개양귀비는 슬플 때 위로를 전해요.',false,4,87,56],
 ['violet','Blue Violet','The blue violet stands for faithfulness.','푸른 제비꽃','푸른 제비꽃은 한결같은 마음을 뜻해요.',false,3,78,56],
 ['zinnia','Zinnia','A zinnia says, “I miss you.”','백일홍','백일홍은 멀리 있는 사람을 그리워하는 마음을 전해요.',false,0,93,61],
 ['flax','Flax','A flax flower says, “I feel your kindness.”','아마꽃','아마꽃은 “당신의 친절이 느껴져요”라는 뜻을 담고 있어요.',false,5,78,54],
 ['pansy','Pansy','A pansy says, “I am thinking of you.”','팬지','팬지는 “당신을 생각하고 있어요”라는 마음을 전해요.',false,3,86,56],
 // Studio themes for the second palette, presented in English and Korean.
 ['garden-rose','Rose','A rose is a symbol of love.','장미','장미는 사랑을 상징해요.',true,4,94,66],
 ['azalea','Korean Azalea','The Korean azalea represents the joy of love.','진달래','진달래는 사랑의 기쁨을 뜻해요.',false,0,86,52],
 ['hibiscus','Rose of Sharon','The rose of Sharon symbolizes perseverance.','무궁화','무궁화는 끝까지 포기하지 않는 끈기를 상징해요.',false,0,93,60],
 ['magnolia','Magnolia','The magnolia stands for dignity.','목련','목련은 품위를 상징해요.',false,1,99,61],
 ['lilac','Lilac','Lilacs remind us of our first love.','라일락','라일락은 첫사랑을 떠올리게 해요.',false,3,95,67],
 ['hydrangea','Hydrangea','A hydrangea expresses heartfelt sincerity.','수국','수국은 진심 어린 마음을 전해요.',false,5,103,85],
 ['peony','Peony','The peony symbolizes shyness.','작약','작약은 수줍음을 상징해요.',false,0,102,63],
 ['forsythia','Forsythia','Forsythia blossoms are a sign of hope.','개나리','개나리꽃은 희망을 상징해요.',false,2,84,66],
 ['royal-azalea','Royal Azalea','The royal azalea celebrates the joy of love.','철쭉','철쭉은 사랑의 기쁨을 표현해요.',false,0,90,52],
 ['pasque','Korean Pasque Flower','The Korean pasque flower brings back memories.','할미꽃','할미꽃은 지난날의 추억을 떠올리게 해요.',false,3,82,89],
 ['balsam','Garden Balsam','Garden balsam represents a gentle touch.','봉숭아','봉숭아는 다정한 손길을 뜻해요.',false,0,79,61]
].map(([key,name,meaning,ko,koMeaning,fruit,bud,diameter,harvest])=>({key,name,meaning,ko,koMeaning,fruit,bud,diameter,harvest}));

// How each plant really grows. rosette: leaves only at the base; bare: flowers open on
// leafless twigs before the leaves; slim: many narrow leaves; whorl: leaves ring the flower.
const habits={
 rosette:['dandelion','daisy','poppy','violet','pasque'],
 bare:['cherry','cornel','plum','azalea','magnolia','forsythia'],
 slim:['flax'],whorl:['royal-azalea']
};
const woody=new Set(['akebia','cherry','cornel','plum','pomegranate','yuzu','rose','pear','lemon','olive','arbutus','garden-rose','azalea','hibiscus','magnolia','lilac','hydrangea','forsythia','royal-azalea']);
// Seed leaves in the last row of leaves.webp: 0 oval, 1 round, 2 slim, 3 wide, 4 paddle, 5 broad.
const seedLeaves={dandelion:4,sunflower:3,daisy:1,poppy:2,violet:1,pansy:1,zinnia:4,flax:0,pasque:0,balsam:1,akebia:3,olive:0,pomegranate:5,hibiscus:5,magnolia:0,yuzu:4,lemon:4};
for(const v of species){
 v.leaf=Object.keys(habits).find(key=>habits[key].includes(v.key))||'stem';
 v.woody=woody.has(v.key);
 v.seedLeaf=30+(seedLeaves[v.key]??0);
}

// The first 19 positions retain the original mapping. The second palette
// uses another prime size, so every stride visits all eleven additions.
function gardenVariety(identity='',cycle=0,order){
 let h=typeof identity==="number"?identity:2166136261;
 if(typeof identity!=="number")for(const ch of String(identity)){h^=ch.codePointAt(0);h=Math.imul(h,16777619)}
 const pick=(salt,count)=>{let v=(h^salt)>>>0;v=Math.imul(v^(v>>>16),0x7feb352d);v=Math.imul(v^(v>>>15),0x846ca68b);return ((v^(v>>>16))>>>0)%count};
 const slot=order?.[cycle%order.length]??cycle%species.length;
 const start=slot<19?0:19,count=start?11:19;
 const first=pick(0x125adf,count),stride=1+pick(0x7391ac,count-1);
 const index=start+(first+(slot-start)*stride)%count;
 return {...species[index],index};
}

// All cutouts have transparent gutters. Flowers and leaves are bottom aligned,
// fruit clusters are registered at their top stalk, and the pot never moves.
const sheets={growth:[3,3],flowers:[6,6],leaves:[6,6],buds:[6,5],kernels:[6,5],fruit:[4,3],seeds:[6,3]};
function tile(sheet,index,x,y,size){
 const [cols,rows]=sheets[sheet];
 return `<svg x="${x}" y="${y}" width="${size}" height="${size}" viewBox="0 0 1 1" overflow="hidden"><image x="${-(index%cols)}" y="${-Math.floor(index/cols)}" width="${cols}" height="${rows}" href="/static/garden/${sheet}.webp"/></svg>`;
}
const stem=(d,plant)=>`<path d="${d}" fill="none" stroke="${plant?.woody?'#9a7a55':'#88934e'}" stroke-width="3.6" stroke-linecap="round"/>`;
const fraction=(n,start,end)=>Math.min(1,Math.max(0,(n-start)/(end-start)));

function blade(shape,x,y,side,angle,size){
 return `<g transform="translate(${x} ${y}) scale(${side} 1) rotate(${angle})">${tile('leaves',shape,-size*.08,-size*.95,size)}</g>`;
}
// The pot and the meter share the same five watercolor frames.
function seedling(plant,step){
 const seed=(size,opacity=1)=>`<g class="garden-seed" opacity="${opacity}">${tile('kernels',plant.index,140-size/2,193-size/2,size)}</g>`;
 if(step===0)return seed(50);
 const t=step/4,x=140+10*Math.sin(Math.PI*t),y=191-39*t;
 const hull=step<4?seed(48-20*t,1-fraction(t,.68,1)):'';
 const left=fraction(t,.23,1),right=fraction(t,.38,1),shape=plant.seedLeaf;
 const leaves=blade(shape,x,y,-1,-34+39*left,8+32*left)+(right?blade(shape,x,y,1,-39+34*right,6+39*right):'');
 return hull+stem(`M140 215 Q161 ${y+12} ${x} ${y}`)+`<g class="garden-foliage">${leaves}</g>`;
}

// Every plant wears its own leaves, arranged the way it grows.
function foliageBlades(plant,n){
 const leaf=(...args)=>blade(plant.index,...args);
 if(plant.leaf==='rosette'){
  const s=n<15?.62:1;
  return [leaf(140,213,-1,36,80*s),leaf(140,213,1,40,80*s),leaf(140,213,1,8,88*s),leaf(140,213,-1,4,86*s),leaf(140,213,1,-26,78*s),leaf(140,213,-1,-30,74*s)].slice(0,n<15?4:6);
 }
 if(n<15)return [leaf(140,132,-1,5,55),leaf(140,132,1,-6,63)];
 if(plant.leaf==='slim')return [[142,194],[144,186],[145,176],[142,166],[139,156],[137,146],[137,136],[138,126]].map(([x,y],i)=>leaf(x,y,i%2?1:-1,-6+i%3*7,52-i));
 if(plant.leaf==='whorl')return [leaf(143,180,-1,34,58),leaf(139,128,-1,58,52),leaf(139,128,1,58,52),leaf(139,126,-1,24,54),leaf(139,126,1,26,54),leaf(139,124,1,-26,50)];
 const angle=plant.index%5*3;
 return [leaf(143,180,-1,32+angle,77),leaf(143,182,1,19+angle,70),leaf(137,139,-1,4+angle,64),leaf(138,130,1,17+angle,69),leaf(138,124,-1,-22,48)].slice(0,n<35?5:4);
}
function foliage(plant,n,hanging){
 const blades=foliageBlades(plant,n);
 if(hanging&&plant.leaf==='stem')blades.splice(3,1,blade(plant.index,139,69,-1,26,58));
 // Seed leaves stay below the first true leaves.
 const first=n<15&&plant.leaf!=='rosette'?blade(plant.seedLeaf,141,170,-1,22,30)+blade(plant.seedLeaf,141,170,1,22,30):'';
 return `<g class="garden-foliage">${first}${blades.join('')}</g>`;
}

function blossom(plant,n,hanging){
 const opening=n<bloomAt?0:.4+.6*fraction(n,bloomAt,51);
 const bud=39+19*fraction(n,35,bloomAt);
 const size=plant.diameter*(.44+.56*opening);
 const closed=opening<1&&!hanging?`<g opacity="${1-opening}" >${tile('buds',plant.index,-bud/2,-bud,bud)}</g>`:'';
 const open=opening>0?`<g opacity="${Math.min(1,opening*1.6)}" transform="scale(${.6+.4*opening} 1)">${tile('flowers',plant.index,-size/2,hanging?-size*(plant.key==='arbutus' ? .24 : .12):-size*.81,size)}</g>`:'';
 return `<g class="garden-blossom">${closed}${open}</g>`;
}

// Early shrubs carry buds and flowers along leafless twigs.
const twigs=[[141,168,99,140],[142,158,187,132],[138,128,103,92],[140,118,184,86]];
function twigBlooms(plant,n){
 return twigs.map(([x,y,tx,ty],i)=>{
  const later=n<bloomAt?n:Math.max(bloomAt,n-i*1.5);
  return `<g class="garden-companion">${stem(`M${x} ${y} Q${(x+tx)/2} ${y-6} ${tx} ${ty}`,plant)}<g transform="translate(${tx} ${ty}) rotate(${tx<140?-16:16}) scale(${n<bloomAt?.6:.66})">${blossom(plant,later)}</g></g>`;
 }).join('');
}
// Smaller flowers join the first one, so full bloom keeps growing richer.
function companionBlooms(plant,n,hanging,side){
 const spots=hanging?[[138,66,112,70],[154,41,146,58]]:side?[[139,122,108,104]]:[[139,124,102,103],[140,116,186,99]];
 return spots.map(([x,y,tx,ty],i)=>{
  const grown=fraction(n,46+i*2,55+i*3);
  if(!grown)return '';
  const size=plant.diameter*.62*(.4+.6*grown);
  const art=tile('flowers',plant.index,-size/2,hanging?-size*.12:-size*.81,size);
  return `<g class="garden-companion" opacity="${Math.min(1,grown*2.5)}">${stem(`M${x} ${y} Q${(x+tx)/2} ${y-4} ${tx} ${ty}`,plant)}<g transform="translate(${tx} ${ty})">${art}</g></g>`;
 }).join('');
}

// Geometry and pigment change together. Only the attached head ripens.
function harvestPigment(progress){
 return `grayscale(${1-progress}) sepia(${1-progress}) hue-rotate(${48*(1-progress)}deg) saturate(${1.5-.5*progress}) brightness(${1.06-.06*progress})`;
}
// Dry pods keep a soft olive green while young; a bright one reads as a new leaf.
function podPigment(progress){
 const young=1-progress;
 return `sepia(${.35*young}) hue-rotate(${30*young}deg) saturate(${1+.15*young}) brightness(${1+.04*young})`;
}
function harvestCell({index,fruit}){
 return fruit?(index===19?11:index):index-(index<19?11:12);
}
function harvest(plant,n){
 const progress=fraction(n,formAt,ripeAt);
 const {fruit}=plant;
 const young=fruit?.59:.74;
 const size=(young+(1-young)*progress)*plant.harvest;
 const pigment=fruit?harvestPigment(progress):podPigment(progress);
 const cell=harvestCell(plant);
 const anchor=fruit ? .5 : ({7:.22,8:.36,11:.28,14:.2,16:.28,17:.28}[cell]??.5);
 const art=tile(fruit?'fruit':'seeds',cell,-size*anchor,fruit?-3:-size*.94,size);
 return `<g class="garden-${fruit?'fruit':'seeds'}" style="filter:${pigment}">${art}</g>`;
}
function shoot(plant,n){
 if(n<5)return seedling(plant,n);
 if(n<15)return (plant.leaf==='rosette'?'':stem('M140 215 C126 179 154 154 140 132'))+foliage(plant,n);
 const bearing=n>=formAt;
 const hanging=n>=bloomAt&&(bearing?plant.fruit:['pasque','arbutus'].includes(plant.key));
 const bare=plant.leaf==='bare'&&n>=35&&!bearing;
 // Both ends of a stalk meet the artwork, including downward-facing buds.
 const side=plant.key==='balsam';
 const tip=hanging?[187,44]:side?[169,99]:[145,88];
 const path=(hanging?'C121 60 162 15':side?'Q146 100':'Q140 104')+' '+tip.join(' ');
 const stalk=plant.leaf==='rosette'&&n<35?'':stem('M140 215 C158 176 124 163 138 124 '+(n>=35?path:''),plant);
 const leaves=bare?'':foliage(plant,n,hanging);
 if(n<35)return stalk+leaves;
 const head=bearing?harvest(plant,n):blossom(plant,n,hanging);
 const companions=bearing?'':bare?twigBlooms(plant,n):companionBlooms(plant,n,hanging,side);
 return stalk+leaves+companions+`<g transform="translate(${tip.join(' ')})">${head}</g>`;
}

function wateringPot(size){
 return `<image href="/static/garden/watering-pot.webp" width="${size}" height="${size}" preserveAspectRatio="xMidYMid meet"/>`;
}
function wateringCan(phase){
 // Crop just the can from the existing watercolor. The plant remains a separate layer.
 const fall=phase<5?62:phase<15?42:30;
 const drops=[0,1,2,3].map(i=>`<path class="water-drop" transform="translate(${-12*(i+1)} ${fall*(i+1)/4})"
  style="animation-delay:-${i*.16}s" d="M0 -5 Q-6 4 0 4 Q6 4 0 -5" fill="#73add5"/>`).join('');
 return `<svg class="garden-water-can" viewBox="0 0 300 180" aria-hidden="true">
  <g transform="translate(182 62)">
   <g class="water-spout"><svg x="-1" y="-54" width="75" height="70" viewBox="176 12 165 154" overflow="hidden">${wateringPot(400)}</svg></g>
   <g style="--drop-fall:${fall}px">${drops}</g>
  </g>
 </svg>`;
}
function gardenPlant(stage,n=0,cycle=0,identity='',scope='',wilt=0,order,currentCycle=false){
 // Keep collection specimens at full ripeness; current views prepare a fresh pot.
 if(currentCycle&&n>=ripeAt)return `<svg class="garden-watercolor" viewBox="0 0 280 280" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><g class="garden-watering-pot">${wateringPot(280)}</g></svg>`;
 const plant=gardenVariety(identity,cycle,order);
 const scale=n<5 ? .70:n<15 ? .54+.45*fraction(n,5,14):n<35 ? .65+.35*fraction(n,15,34):1;
 const droop=stage>0?Math.min(2,Math.max(0,Number(wilt)||0)):0;
 const lean=droop?`rotate(${6*droop}) scale(1 ${1-.13*droop})`:'';
 const top=n<5?127:n<15?Math.floor(205-scale*145):n<35?Math.floor(205-scale*155):0;
 return `<svg class="garden-watercolor" viewBox="0 ${top} 280 ${288-top}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <g class="garden-pot">${tile('growth',0,93,195,94)}</g>
  <g class="garden-crown" style="transform-origin:140px ${215-top}px"><g transform="translate(140 215) ${lean} scale(${scale}) translate(-140 -215)" style="filter:saturate(${1-.34*droop})">${shoot(plant,n)}</g></g>
 </svg>`;
}
return Object.freeze({speciesCount:species.length, growth:gardenGrowth, gain:gardenGain, plant:gardenPlant, variety:gardenVariety, meter:gardenMeter, wateringCan,
 seed:plant=>`<svg viewBox="0 0 30 30" aria-hidden="true">${tile('kernels',plant.index,0,0,30)}</svg>`});
})();
