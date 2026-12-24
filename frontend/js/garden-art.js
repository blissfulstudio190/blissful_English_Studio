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
  const view=young?'72 62 136 158':'32 48 216 174';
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
 if(plant.leaf==='rosette')return `<svg width="30" height="26" viewBox="42 92 196 150">${foliageBlades(plant,34).slice(0,2*i+1).join('')}</svg>`;
 const twig=[[140,218],[141,180],[139,140],[140,108-i*3]],slim=plant.leaf==='slim';
 const leaves=[[.3,-66,74],[.42,62,78],[.6,-50,74],[.72,46,70],[.97,-8,66]].slice(0,i+1).map(([t,angle,size])=>{const [x,y]=pointOn(twig,t);return leafAt(plant.index,x,y,angle,slim?size*.9:size)}).join('');
 return `<svg width="30" height="26" viewBox="52 52 176 170">${limb(twig,6,3,plant)}${leaves}</svg>`;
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
 return tile('kernels',30,2,0,26);
}
// A live meter keeps every wash and color layer in place while a gain fills it.
// Stems are vectors but leaves, flowers and pots are images. Until every image of an
// illustration has arrived it stays transparent, so a bare stem is never shown alone.
const settledSheets=new Map();
function sheetsOf(svg){return new Set(svg.match(/\/static\/garden\/[\w-]+\.webp/g))}
function revealReady(){
 for(const svg of document.querySelectorAll('svg.garden-waiting')){
  if([...sheetsOf(svg.outerHTML)].every(url=>settledSheets.get(url)?.done!==false))svg.classList.remove('garden-waiting');
 }
}
function whenPainted(svg){
 if(typeof document==='undefined'||typeof Image==='undefined')return svg;
 const urls=[...sheetsOf(svg)];
 for(const url of urls){
  if(settledSheets.has(url))continue;
  // Keep the decoded image so later drawings paint at once.
  const image=new Image(),entry={image,done:false};
  settledSheets.set(url,entry);
  image.src=url;
  // A failed image must not hide the rest of the plant. A later drawing retries it.
  image.decode().then(()=>{entry.done=true;revealReady()},()=>{
   entry.done=true;revealReady();settledSheets.delete(url);
  });
 }
 if(urls.every(url=>settledSheets.get(url).done))return svg;
 return svg.replace(/^<svg(?: class="([^"]*)")?/,(_,names)=>`<svg class="${names?names+' ':''}garden-waiting"`);
}
function gardenMeter({leaves,target,marker,plant},live=false){
 const row=leaves.map((fill,i)=>{
  const art=progressMarker(marker,plant,i);
  const wash=live||fill<1?`<g class="garden-leaf-wash">${art}</g>`:'';
  const color=live?`<svg class="garden-fill" width="${fill*30}" height="26" overflow="hidden">${art}</svg>`:fill===1?art:fill===0?'':`<svg width="${fill*30}" height="26" overflow="hidden">${art}</svg>`;
  return whenPainted(`<svg viewBox="0 0 30 26" data-garden-marker="${marker}" data-garden-step="${i+1}" aria-hidden="true" overflow="hidden">${wash}${color}</svg>`);
 }).join('');
 return row+whenPainted(`<svg viewBox="0 0 30 30" data-garden-target="${target}" aria-hidden="true" overflow="hidden">${goalArtwork(target,plant)}</svg>`);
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

// How each plant really grows. rosette: flower stalks rise straight from basal leaves;
// herb: upright leafy stems; flax: thin wiry stems; cane: several arching or upright
// shrub stems from the ground; tree: a tapering trunk with branches; vine: climbs a stake.
const habits={
 rosette:['dandelion','daisy','poppy','violet','pasque'],
 herb:['sunflower','zinnia','pansy','balsam','peony'],slim:['flax'],
 arching:['forsythia'],
 cane:['rose','garden-rose','azalea','royal-azalea','hibiscus','lilac','hydrangea'],
 vine:['akebia']
};
// These open on leafless wood in early spring; their leaves follow the flowers.
const bareBloom=new Set(['cherry','cornel','plum','azalea','magnolia','forsythia']);
// Small flowers crowd along the branches instead of only ending them.
const crowded=new Set(['cherry','cornel','plum','azalea','forsythia','pear','olive']);
const woody=new Set(['akebia','cherry','cornel','plum','pomegranate','yuzu','rose','pear','lemon','olive','arbutus','garden-rose','azalea','hibiscus','magnolia','lilac','hydrangea','forsythia','royal-azalea']);
// Seed leaves in the last row of leaves.webp: 0 oval, 1 round, 2 slim, 3 wide, 4 paddle, 5 broad.
const seedLeaves={dandelion:4,sunflower:3,daisy:1,poppy:2,violet:1,pansy:1,zinnia:4,flax:0,pasque:0,balsam:1,akebia:3,olive:0,pomegranate:5,hibiscus:5,magnolia:0,yuzu:4,lemon:4};
for(const v of species){
 v.leaf=Object.keys(habits).find(key=>habits[key].includes(v.key))||'tree';
 v.bare=bareBloom.has(v.key);
 v.crowded=crowded.has(v.key);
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
const sheets={growth:[3,3],flowers:[6,6],leaves:[6,6],buds:[6,5],kernels:[6,6],fruit:[4,3],seeds:[6,3]};
function tile(sheet,index,x,y,size){
 const [cols,rows]=sheets[sheet];
 return `<svg x="${x}" y="${y}" width="${size}" height="${size}" viewBox="0 0 1 1" overflow="hidden"><image x="${-(index%cols)}" y="${-Math.floor(index/cols)}" width="${cols}" height="${rows}" href="/static/garden/${sheet}.webp"/></svg>`;
}
// Smooth curve through the given points, sampled as [x, y, direction].
function pointOn(points,t){
 const last=points.length-1,at=Math.min(last-1e-6,Math.max(0,t*last)),i=Math.floor(at),u=at-i;
 const p=k=>points[Math.max(0,Math.min(last,k))],[a,b,c,d]=[p(i-1),p(i),p(i+1),p(i+2)];
 const value=k=>.5*(2*b[k]+(c[k]-a[k])*u+(2*a[k]-5*b[k]+4*c[k]-d[k])*u*u+(3*b[k]-a[k]-3*c[k]+d[k])*u*u*u);
 const slope=k=>.5*(c[k]-a[k]+2*(2*a[k]-5*b[k]+4*c[k]-d[k])*u+3*(3*b[k]-a[k]-3*c[k]+d[k])*u*u);
 return [value(0),value(1),Math.atan2(slope(0),-slope(1))*180/Math.PI];
}
const near=v=>Math.round(v*10)/10;
// A tapering, rounded stem: shaded edge, body color, soft light and, on wood, bark marks.
function limb(points,from,to,plant,length=1){
 const count=points.length>5?24:9,rows=Array.from({length:count+1},(_,i)=>{
  const t=i/count,[x,y,angle]=pointOn(points,t*length),a=angle*Math.PI/180;
  return {x,y,nx:Math.cos(a),ny:Math.sin(a),w:(from+(to-from)*t)/2};
 });
 const edge=(scale,shift)=>{
  const side=k=>rows.map(p=>near(p.x+p.nx*p.w*(k*scale+shift))+' '+near(p.y+p.ny*p.w*(k*scale+shift)));
  return 'M'+side(-1).join('L')+'L'+side(1).reverse().join('L')+'Z';
 };
 const [shade,body,light]=plant?.woody?['#6f5238','#957253','#c0a07c']:['#66793a','#8a9d50','#b7c67e'];
 const bark=plant?.woody&&from>3.5?rows.slice(1,-1).map((p,i)=>`<path d="M${near(p.x-p.nx*p.w*(i%2?.5:.1))} ${near(p.y-p.ny*p.w*(i%2?.5:.1))}l${near(p.nx*p.w*.6)} ${near(p.ny*p.w*.6)}" stroke="#5f452e" stroke-width=".7" opacity=".55"/>`).join(''):'';
 return `<g class="garden-stem"><path d="${edge(1,0)}" fill="${shade}" stroke="${shade}" stroke-width=".5" stroke-linejoin="round"/><path d="${edge(.72,-.14)}" fill="${body}"/><path d="${edge(.2,-.42)}" fill="${light}" opacity=".8"/>${bark}</g>`;
}
const fraction=(n,start,end)=>Math.min(1,Math.max(0,(n-start)/(end-start)));

function blade(shape,x,y,side,angle,size){
 return `<g transform="translate(${x} ${y}) scale(${side} 1) rotate(${angle})">${tile('leaves',shape,-size*.08,-size*.95,size)}</g>`;
}
// Leaf at an angle from upright: negative leans left, positive leans right.
function leafAt(shape,x,y,angle,size){
 return blade(shape,near(x),near(y),angle<0?-1:1,near(Math.abs(angle)-45),near(size));
}
// The pot and the meter share the same five watercolor frames.
function seedling(plant,step){
 const seed=(size,opacity=1)=>`<g class="garden-seed" opacity="${opacity}">${tile('kernels',plant.index,140-size/2,193-size/2,size)}</g>`;
 if(step===0)return seed(50);
 const t=step/4,x=140+10*Math.sin(Math.PI*t),y=191-39*t;
 const hull=step<4?seed(48-20*t,1-fraction(t,.68,1)):'';
 const left=fraction(t,.23,1),right=fraction(t,.38,1),shape=plant.seedLeaf;
 const leaves=blade(shape,x,y,-1,-34+39*left,8+32*left)+(right?blade(shape,x,y,1,-39+34*right,6+39*right):'');
 return hull+limb([[140,215],[146,(215+y)/2+4],[x,y]],3.8,2.8)+`<g class="garden-foliage">${leaves}</g>`;
}

// Branch layouts in pot coordinates: [points, base width, tip width].
const layouts={
 rosette:[[[[140,214],[142,170],[141,126],[143,78]],4,3],[[[138,214],[128,180],[112,146],[98,116]],3.4,2.6],[[[142,214],[153,178],[170,140],[184,104]],3.4,2.6]],
 herb:[[[[140,216],[141,176],[139,130],[141,84]],6.4,3.8],[[[140.5,160],[126,140],[112,124],[102,104]],3.6,2.6],[[[139.5,146],[154,126],[168,110],[180,92]],3.6,2.6]],
 slim:[[[[140,216],[141,170],[139,120],[143,70]],2.8,1.6],[[[138,216],[130,180],[118,140],[104,102]],2.6,1.5],[[[142,216],[151,180],[166,138],[184,94]],2.6,1.5],[[[139,216],[136,184],[126,128],[122,80]],2.4,1.4]],
 cane:[[[[140,217],[139,172],[141,122],[139,72]],5.6,2.6],[[[137,217],[126,178],[110,140],[96,102]],5,2.4],[[[143,217],[155,176],[172,138],[186,98]],5,2.4],[[[139,196],[122,176],[100,164],[78,148]],3.6,2],[[[141,192],[160,174],[182,162],[204,146]],3.6,2]],
 arching:[[[[139,217],[134,166],[126,110],[112,58]],4.8,1.8],[[[141,217],[146,164],[156,104],[174,62]],4.8,1.8],[[[137,217],[118,170],[88,128],[52,118]],4.6,1.6],[[[143,217],[164,168],[196,124],[230,122]],4.6,1.6],[[[140,217],[141,170],[142,120],[142,70]],4.2,1.6]],
 tree:[[[[140,218],[137,186],[142,152],[139,116]],10.5,6],[[[139,158],[120,140],[98,132],[72,112]],5,2],[[[141,142],[162,126],[184,118],[210,98]],5,2],[[[139,119],[130,98],[114,82],[104,56]],5.5,2],[[[139,119],[151,98],[166,82],[176,54]],5.5,2]],
 vine:[[[[138,217],[150,196],[166,176],[148,156],[134,136],[150,114],[166,94],[149,72],[140,52]],4.8,2.2],[[[134,137],[116,130],[100,132],[84,146]],2.6,1.6],[[[166,95],[184,86],[200,88],[214,102]],2.6,1.6]]
};
const branches=plant=>layouts[plant.leaf];
const leafSize={peony:66,sunflower:68,hydrangea:62,magnolia:58,akebia:54,rose:58,'garden-rose':60,olive:46,pomegranate:46,cherry:48,plum:46,cornel:48,azalea:42,'royal-azalea':46,forsythia:48,pansy:58,balsam:66,zinnia:62,lilac:58,hibiscus:54};
// Leaves follow their branch and appear from the lower stem upward.
function foliageBlades(plant,n){
 const grown=fraction(n,15,34);
 if(plant.leaf==='rosette'){
  const s=n<15?.62:.76+.24*grown;
  const all=[[-26,82],[27,84],[-52,86],[54,86],[-3,74],[-70,84],[72,84],[-86,76],[88,76]];
  return all.slice(0,n<15?4:5+Math.round(4*grown)).map(([angle,size])=>leafAt(plant.index,140+angle*.06,213,angle,size*s*(plant.key==='violet'?.94:1)));
 }
 const base=leafSize[plant.key]||50,leaves=[];
 branches(plant).forEach(([points],b)=>{
  const trunk=b===0&&plant.leaf==='tree';
  if(trunk)return;
  const main=b===0,places=plant.leaf==='slim'?[.16,.26,.36,.46,.56,.66,.76,.86]:plant.leaf==='vine'?(main?[.2,.33,.46,.58,.7,.83,.96]:[.45,.95]):plant.leaf==='herb'?(main?[.14,.17,.36,.39,.6,.63,.8]:[.45,.72]):plant.leaf==='arching'?[.3,.42,.56,.7,.84,.98]:plant.leaf==='cane'?(b>2?[.4,.7,.97]:[.34,.5,.66,.84]):[.3,.44,.58,.72,.86,.99];
  places.forEach((t,i)=>{
   if(t>.3+.75*grown)return;
   const [x,y,direction]=pointOn(points,t),side=(i+b)%2?1:-1,tip=t>.95;
   const spread=plant.leaf==='slim'?26:plant.leaf==='herb'?(main?68-34*t:50):54;
   let angle=direction+(tip?side*8:side*spread);
   angle=Math.max(-128,Math.min(128,angle));
   leaves.push(leafAt(plant.index,x,y,angle,(plant.leaf==='slim'?42:base)*(main?1:.9)*(1-.22*t)*(.78+.22*grown)));
  });
 });
 return leaves;
}
function foliage(plant,n){
 // Seed leaves stay below the first true leaves.
 if(n<15&&plant.leaf!=='rosette'){
  const pair=[leafAt(plant.seedLeaf,140,176,-68,30),leafAt(plant.seedLeaf,140,176,68,30),leafAt(plant.index,140,136,-38,54),leafAt(plant.index,140,136,36,58)];
  return `<g class="garden-foliage">${pair.join('')}</g>`;
 }
 return `<g class="garden-foliage">${foliageBlades(plant,n).join('')}</g>`;
}
function woodwork(plant,n){
 const grown=n<35?.62+.38*fraction(n,15,34):1;
 if(plant.leaf==='rosette'&&n<35)return '';
 const stake=plant.leaf==='vine'?limb([[151,218],[150.5,130],[150,36]],3.4,3,{woody:true}):'';
 return stake+branches(plant).map(([points,from,to],i)=>limb(points,from,to,plant.leaf==='rosette'?null:plant,!i&&plant.leaf==='tree'?1:grown)).join('');
}
// Where flowers and fruit sit: [x, y, tilt, scale, order].
function heads(plant){
 const list=[],add=(b,t,scale)=>{const [x,y,direction]=pointOn(branches(plant)[b][0],t);list.push([near(x),near(y),near(Math.max(-42,Math.min(42,direction*.6))),scale])};
 const large=plant.diameter>98?.86:1;
 if(plant.leaf==='rosette'||plant.leaf==='herb'){add(0,1,.94*large);add(1,1,.6);add(2,1,.62)}
 else if(plant.leaf==='slim'){add(0,1,.66);add(1,1,.58);add(2,1,.6);add(3,1,.5)}
 else if(plant.leaf==='vine'){add(0,.98,.56);add(1,.98,.54);add(2,.98,.54);add(0,.56,.5);add(0,.8,.44)}
 else if(plant.leaf==='arching'){for(const t of [1,.82,.64,.46])for(let b=0;b<5;b++)add(b,t,.36-.03*(b%2))}
 else if(plant.leaf==='cane'){
  add(0,1,.68*large);add(1,1,.58*large);add(2,1,.6*large);add(3,1,.48*large);add(4,1,.48*large);
  if(plant.crowded)for(const [b,t] of [[0,.72],[1,.68],[2,.68]])add(b,t,.44);
 }else{
  for(const b of [3,4,1,2])add(b,1,plant.crowded?.46:.56);
  if(plant.crowded)for(const [b,t] of [[3,.56],[4,.56],[1,.58],[2,.58],[0,.98],[1,.3],[2,.3]])add(b,t,.42);
  else add(0,1,.52);
 }
 return list;
}

function blossom(plant,n,hanging){
 const opening=n<bloomAt?0:.4+.6*fraction(n,bloomAt,51);
 const bud=39+19*fraction(n,35,bloomAt);
 const size=plant.diameter*(.44+.56*opening);
 const closed=opening<1&&!hanging?`<g opacity="${1-opening}" >${tile('buds',plant.index,-bud/2,-bud,bud)}</g>`:'';
 const open=opening>0?`<g opacity="${Math.min(1,opening*1.6)}" transform="scale(${.6+.4*opening} 1)">${tile('flowers',plant.index,-size/2,hanging?-size*(plant.key==='arbutus' ? .24 : .12):-size*.81,size)}</g>`:'';
 return `<g class="garden-blossom">${closed}${open}</g>`;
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
function harvest(plant,n,scale=1){
 const progress=fraction(n,formAt,ripeAt);
 const {fruit}=plant;
 const young=fruit?.59:.74;
 const size=(young+(1-young)*progress)*plant.harvest*scale;
 const pigment=fruit?harvestPigment(progress):podPigment(progress);
 const cell=harvestCell(plant);
 const anchor=fruit ? .5 : ({7:.22,8:.36,11:.28,14:.2,16:.28,17:.28}[cell]??.5);
 const art=tile(fruit?'fruit':'seeds',cell,-size*anchor,fruit?-3:-size*.94,size);
 return `<g class="garden-${fruit?'fruit':'seeds'}" style="filter:${pigment}">${art}</g>`;
}
// Fruit hangs from several points along the branches; seed heads replace the flowers.
function harvests(plant,n){
 if(!plant.fruit)return heads(plant).slice(0,plant.leaf==='arching'?10:plant.crowded?6:5).map(([x,y,tilt,scale])=>`<g transform="translate(${x} ${y}) rotate(${tilt})">${harvest(plant,n,Math.min(1,scale*(plant.leaf==='arching'?1.2:1.12)))}</g>`).join('');
 const spots=plant.leaf==='vine'?[[1,.8,.62],[2,.8,.66],[0,.56,.5]]:plant.leaf==='cane'?[[1,.86,.6],[2,.86,.62],[0,.9,.56],[3,.9,.5],[4,.9,.5]]:[[1,.8,.62],[2,.76,.66],[3,.62,.5],[4,.66,.52]];
 return spots.map(([b,t,scale])=>{const [x,y]=pointOn(branches(plant)[b][0],t);return `<g transform="translate(${near(x)} ${near(y)})">${harvest(plant,n,scale)}</g>`}).join('');
}
function flowers(plant,n){
 const nodding=['arbutus','akebia'].includes(plant.key);
 const all=heads(plant),gap=all.length>12?.5:all.length>6?.8:1.8;
 return all.map(([x,y,tilt,scale],i)=>{
  const later=n<bloomAt?n:Math.max(bloomAt,n-i*gap),hanging=nodding&&n>=bloomAt;
  // Flowers of one plant open in turn, so full bloom keeps growing richer.
  return `<g class="garden-head" transform="translate(${x} ${y}) rotate(${hanging?0:tilt}) scale(${near(scale*100)/100})">${blossom(plant,later,hanging)}</g>`;
 }).reverse().join('');
}
function shoot(plant,n){
 if(n<5)return seedling(plant,n);
 if(n<15)return (plant.leaf==='rosette'?'':limb([[140,216],[141,188],[139,160],[140,134]],4.4,3))+foliage(plant,n);
 const bearing=n>=formAt,leafless=plant.bare&&n>=35&&!bearing;
 const leaves=leafless?'':foliage(plant,n);
 // Basal leaves stand in front of their flower stalks; other leaves cover the wood.
 return woodwork(plant,n)+leaves+(n<35?'':bearing?harvests(plant,n):flowers(plant,n));
}

function wateringPot(size){
 return `<image href="/static/garden/watering-pot.webp" width="${size}" height="${size}" preserveAspectRatio="xMidYMid meet"/>`;
}
function wateringCan(phase){
 // Crop just the can from the existing watercolor. The plant remains a separate layer.
 const fall=phase<5?62:phase<15?42:30;
 const drops=[0,1,2,3].map(i=>`<g class="water-drop" transform="translate(${-12*(i+1)} ${fall*(i+1)/4})"
  style="animation-delay:-${i*.16}s">${tile('kernels',30,-6,-6,12)}</g>`).join('');
 return `<svg class="garden-water-can" viewBox="0 0 300 180" aria-hidden="true">
  <g transform="translate(182 62)">
   <g class="water-spout"><svg x="-1" y="-54" width="75" height="70" viewBox="176 12 165 154" overflow="hidden">${wateringPot(400)}</svg></g>
   <g style="--drop-fall:${fall}px">${drops}</g>
  </g>
 </svg>`;
}
function gardenPlant(stage,n=0,cycle=0,identity='',scope='',wilt=0,order,currentCycle=false){
 // Keep collection specimens at full ripeness; current views prepare a fresh pot.
 if(currentCycle&&n>=ripeAt)return whenPainted(`<svg class="garden-watercolor" viewBox="0 0 280 280" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><g class="garden-watering-pot">${wateringPot(280)}</g></svg>`);
 const plant=gardenVariety(identity,cycle,order);
 const scale=n<5 ? .70:n<15 ? .54+.45*fraction(n,5,14):n<35 ? .65+.35*fraction(n,15,34):1;
 const droop=stage>0?Math.min(2,Math.max(0,Number(wilt)||0)):0;
 const lean=droop?`rotate(${6*droop}) scale(1 ${1-.13*droop})`:'';
 const top=n<5?127:n<15?Math.floor(205-scale*145):n<35?Math.max(0,Math.floor(205-scale*205)):0;
 return whenPainted(`<svg class="garden-watercolor" viewBox="0 ${top} 280 ${288-top}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <g class="garden-pot">${tile('growth',0,93,195,94)}</g>
  <g class="garden-crown" style="transform-origin:140px ${215-top}px"><g transform="translate(140 215) ${lean} scale(${scale}) translate(-140 -215)" style="filter:saturate(${1-.34*droop})">${shoot(plant,n)}</g></g>
 </svg>`);
}
return Object.freeze({speciesCount:species.length, growth:gardenGrowth, gain:gardenGain, plant:gardenPlant, variety:gardenVariety, meter:gardenMeter, wateringCan,
 seed:plant=>`<svg viewBox="0 0 30 30" aria-hidden="true">${tile('kernels',plant.index,0,0,30)}</svg>`});
})();
