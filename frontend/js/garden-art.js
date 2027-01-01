// Pure, deterministic artwork shared by the student and teacher learning views.
const StudioGardenArt = (() => {
const bloomAt=43, formAt=60, fruitAt=80, ripeAt=90;
const meterSteps=5;
// Browsers keep these images for a day. Raise this whenever a sheet is repainted.
const artVersion=6;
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
 if(target==='bud')return tile('species-'+plant.index,loneBud,0,0,30);
 if(target==='blossom')return tile('flowers',plant.index,0,0,30);
 if(target==='fruit')return fruitStudy(plant,30,0,15,15);
 if(target==='seed')return tile('kernels',plant.index,0,0,30);
 // Prepare the soil for a hidden seed: bare pot with water falling from above.
 return `<svg width="30" height="30" viewBox="0 0 280 280">${waitingCan()}${wateredPot('')}</svg>`;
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
 const twig=[[140,218],[140,180],[140.8,142],[142,108-i*3]],slim=plant.leaf==='slim';
 const leaves=[[.26,-66,88],[.4,62,82],[.58,-50,68],[.72,46,58],[.97,-8,46]].slice(0,i+1).map(([t,angle,size])=>{const [x,y]=pointOn(twig,t);return leafAt(plant.index,x,y,angle,slim?size*.9:size)}).join('');
 return `<svg width="30" height="26" viewBox="52 52 176 170">${limb(twig,7.5,2.6,plant)}${leaves}</svg>`;
}
// Five petals gather until the plant buds. Each lies at its own angle.
function petalMarker(plant,i){
 return `<g transform="rotate(${[-16,11,-5,19,-10][i]} 15 13) scale(${[1,.96,1.02,.95,1][i]})">${tile('species-'+plant.index,lonePetal,2.5,.5,25)}</g>`;
}
// Five single buds, each a little fuller than the last, fill until the plant blooms.
function budMarker(plant,i){
 const size=[19,21,22.5,24,25.5][i];
 return tile('species-'+plant.index,loneBud,15-size/2,25.8-size,size);
}
// Share one fill mechanism; only the marker artwork changes for the current goal.
function progressMarker(marker,plant,i){
 if(marker==='sprouting'){
  const box=['104 161 72 62','95 158 90 64','98 147 96 76','90 130 110 91','81 107 118 113'][i];
  return `<svg width="30" height="26" viewBox="${box}" overflow="hidden">${seedling(plant,i)}</svg>`;
 }
 if(marker==='leaf')return sproutingLeaves(plant,i);
 if(marker==='bud')return petalMarker(plant,i);
 if(marker==='bloom')return budMarker(plant,i);
 if(marker==='fruit-forming')return formingFruitMarker(plant,i);
 if(marker==='fruit-ripening')return ripeningFruitMarker(plant,i);
 if(marker==='pod'){const size=[14,17,20,23,26][i];return `<g style="filter:${podPigment(i/4)}">${tile('seeds',harvestCell(plant),15-size/2,26-size,size)}</g>`}
 return tile('kernels',30,2,0,26);
}
// A live meter keeps every wash and color layer in place while a gain fills it.
// Stems are vectors but leaves, flowers and pots are images. Until every image of an
// illustration has arrived it stays transparent, so a bare stem is never shown alone.
const settledSheets=new Map(),waitingSheets=new WeakMap();
function sheetsOf(svg){return new Set(svg.match(/\/static\/garden\/[\w-]+\.webp\?v=\d+/g))}
function revealReady(){
 for(const svg of document.querySelectorAll('svg.garden-waiting')){
  // A full garden can have hundreds of tiles. Read each waiting drawing
  // once while its sheets decode, and let discarded drawings be collected.
  if(!waitingSheets.has(svg))waitingSheets.set(svg,[...sheetsOf(svg.outerHTML)]);
  if(waitingSheets.get(svg).every(url=>settledSheets.get(url)?.done!==false)){
   svg.classList.remove('garden-waiting');
   waitingSheets.delete(svg);
  }
 }
}
function loadSheet(url){
 let entry=settledSheets.get(url);
 if(entry)return entry;
 // Keep the decoded image so later drawings paint at once.
 const image=new Image();
 // A mask is fetched with CORS; asking the same way lets it reuse this download.
 if(url.includes('greenhouse-glow'))image.crossOrigin='anonymous';
 entry={image,done:false};
 settledSheets.set(url,entry);
 image.src=url;
 // A failed image must not hide the rest of the plant. A later drawing retries it.
 entry.settled=image.decode().then(()=>{entry.done=true;revealReady()},()=>{
  entry.done=true;revealReady();settledSheets.delete(url);
 });
 return entry;
}
// Resolves once every garden painting named in the markup or styles has arrived or failed.
function paintingsReady(text){
 return Promise.all([...new Set(text.match(/\/static\/garden\/[\w-]+\.webp(?:\?v=\d+)?/g))].map(url=>loadSheet(url).settled));
}
// Paintings that never answered no longer hold back the rest; each shows when it comes.
function paintingsLate(text){
 for(const url of text.match(/\/static\/garden\/[\w-]+\.webp(?:\?v=\d+)?/g)||[]){const entry=settledSheets.get(url);if(entry)entry.done=true}
 revealReady();
}
// Keep the complete drawing on small devices. Only animated compositing
// layers are optional when memory is limited or Data Saver is enabled.
const economy=typeof navigator!=='undefined'&&(navigator.connection?.saveData||navigator.deviceMemory<=2);
function whenPainted(svg){
 if(typeof document==='undefined'||typeof Image==='undefined')return svg;
 if(economy)svg=svg.replace('class="garden-watercolor"','class="garden-watercolor" data-economy');
 const urls=[...sheetsOf(svg)];
 urls.forEach(loadSheet);
 if(urls.every(url=>settledSheets.get(url).done))return svg;
 return svg.replace(/^<svg(?: class="([^"]*)")?/,(_,names)=>`<svg class="${names?names+' ':''}garden-waiting"`);
}
// What is still to fill is a flat grey shape, never a paler painting. An SVG filter
// is used because some browsers ignore CSS filters inside an SVG.
function unfilledMarker(art,id){
 return `<filter id="${id}" color-interpolation-filters="sRGB"><feColorMatrix values="0 0 0 0 .5 0 0 0 0 .5 0 0 0 0 .5 0 0 0 1 0"/></filter><g class="garden-leaf-wash"><g filter="url(#${id})">${art}</g></g>`;
}
function gardenMeter({leaves,target,marker,plant},live=false){
 const row=leaves.map((fill,i)=>{
  const art=progressMarker(marker,plant,i);
  const wash=live||fill<1?unfilledMarker(art,`garden-unfilled-${marker}-${plant.index}-${i}`):'';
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
// Brown bark belongs to trees and woody shrubs. Herbs, and the green canes of roses and
// hydrangeas, keep living green stems.
const woody=new Set(['akebia','cherry','cornel','plum','pomegranate','yuzu','rose','pear','lemon','olive','arbutus','azalea','hibiscus','magnolia','lilac','forsythia','royal-azalea']);
// Seed leaves in the last row of leaves.webp: 0 oval, 1 round, 2 slim, 3 wide, 4 paddle, 5 broad.
const seedLeaves={dandelion:4,sunflower:3,daisy:1,poppy:2,violet:1,pansy:1,zinnia:4,flax:0,pasque:0,balsam:1,akebia:3,olive:0,pomegranate:5,hibiscus:5,magnolia:0,yuzu:4,lemon:4};
// Botanical names, as written under the drawings of an old herbal.
const botanical={
 akebia:'Akebia quinata',
 cherry:'Prunus serrulata',
 cornel:'Cornus officinalis',
 plum:'Prunus mume',
 pomegranate:'Punica granatum',
 yuzu:'Citrus junos',
 rose:'Rosa rugosa',
 pear:'Pyrus communis',
 lemon:'Citrus × limon',
 olive:'Olea europaea',
 arbutus:'Arbutus unedo',
 dandelion:'Taraxacum officinale',
 sunflower:'Helianthus annuus',
 daisy:'Bellis perennis',
 poppy:'Papaver rhoeas',
 violet:'Viola sororia',
 zinnia:'Zinnia elegans',
 flax:'Linum usitatissimum',
 pansy:'Viola × wittrockiana',
 azalea:'Rhododendron mucronulatum',
 hibiscus:'Hibiscus syriacus',
 magnolia:'Magnolia kobus',
 lilac:'Syringa vulgaris',
 hydrangea:'Hydrangea macrophylla',
 peony:'Paeonia lactiflora',
 forsythia:'Forsythia koreana',
 pasque:'Pulsatilla koreana',
 balsam:'Impatiens balsamina',
 'garden-rose':'Rosa × hybrida',
 'royal-azalea':'Rhododendron schlippenbachii'
};
for(const v of species){
 v.latin=botanical[v.key];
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
const sheets={growth:[3,3],'greenhouse-pot-designs':[12,1],flowers:[6,6],leaves:[6,6],buds:[6,5],kernels:[6,6],fruit:[4,3],seeds:[6,3]};
// species-N.webp holds one plant's own twelve drawings, so a page never loads the other species:
// leaf second tint, folded, tip rolled, side, weathered; flower second tint, other petals,
// three-quarter, profile, half open; one bud, one petal.
const speciesStrip=[12,1],loneBud=10,lonePetal=11;
function tile(sheet,index,x,y,size){
 const [cols,rows]=sheets[sheet]||speciesStrip;
 return `<svg x="${x}" y="${y}" width="${size}" height="${size}" viewBox="0 0 1 1" overflow="hidden"><image x="${-(index%cols)}" y="${-Math.floor(index/cols)}" width="${cols}" height="${rows}" href="/static/garden/${sheet}.webp?v=${artVersion}"/></svg>`;
}
// A stable value from 0 to 1 for each place on a plant.
const chance=(x,y)=>{const v=Math.sin(x*12.99+y*78.23)*43758.55;return v-Math.floor(v)};
// Choose a wash once for each leaf. Avoid drawing two full images on top
// of one another for a slight shift in colour.
function tintedLeaf(index,x,y,size,amount){
 return amount>.2?tile('species-'+index,0,x,y,size):tile('leaves',index,x,y,size);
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
// Thick below, thin above, with a slight collar where it leaves the soil or a larger stem.
const stemWidth=(from,to,t)=>(to+(from-to)*(1-t)**1.35)*(1+.22*Math.exp(-16*t));
// Three nested washes follow the same taper, including the thinnest twig.
function limb(points,from,to,plant,length=1){
 if(length<=0)return '';
 const count=points.length>5?30:18,rows=Array.from({length:count+1},(_,i)=>{
  const t=i/count,[x,y,angle]=pointOn(points,t*length),a=angle*Math.PI/180;
  return {x,y,nx:Math.cos(a),ny:Math.sin(a),w:stemWidth(from,to,t)/2};
 });
 const edge=(scale,shift)=>{
  const side=k=>rows.map(p=>near(p.x+p.nx*p.w*(k*scale+shift))+' '+near(p.y+p.ny*p.w*(k*scale+shift)));
  return 'M'+side(-1).join('L')+'L'+side(1).reverse().join('L')+'Z';
 };
 const [shade,body,light]=plant?.woody?['#795943','#976e51','#c19a72']:['#52754b','#78964f','#b0c77a'];
 // Broken, tapered grain follows the wood. A young green stem stays smooth.
 const grain=plant?.woody&&from>3?rows.slice(3,-2).map((p,i)=>{
  if(i%5!==0)return '';
  const q=rows[i+5],side=i%2?-.48:.4;
  return `M${near(p.x+side*p.w)} ${near(p.y)} L${near(q.x+side*q.w)} ${near(q.y)}`;
 }).join(''):'';
 const bark=grain?`<path d="${grain}" fill="none" stroke="#633b29" stroke-width=".65" stroke-linecap="round" opacity=".38"/>`:'';
 return `<g class="garden-stem"><path d="${edge(1,0)}" fill="${shade}"/><path d="${edge(.81,-.17)}" fill="${body}"/><path d="${edge(.32,-.5)}" fill="${light}" opacity=".54"/>${bark}</g>`;
}
const fraction=(n,start,end)=>Math.min(1,Math.max(0,(n-start)/(end-start)));

// The leaves in front share one bright tone, a little yellower near the top.
const leafTint=(x,y)=>.3*(1-fraction(y,70,200))+.12*chance(x,y);
// No two leaves are drawn alike: each differs in width, bend and angle, and some turn
// partly edge-on. The leaf itself lies on the diagonal of its cell.
// A breeze crosses the plant from left to right and moves every leaf and flower on its own joint.
function breeze(x,y,reach,weight){
 const delay=.1+.3*fraction(215-y,0,170)+.14*x/280+.08*chance(y,x);
 const angle=reach*(.84+.32*chance(x,y+7))/(.78+.48*weight);
 return `--beat:${near(delay)}s;--reach-angle:${near(angle)}deg;--sway-time:${near(1.12+.58*weight+.18*chance(x,y))}s`;
}
// A fine midrib with tapering side veins on the face of a simple blade.
// Compound, folded and dissected leaves retain their own painted ribs.
const divided=new Set([0,6,11,14,19,25,28]);
function veins(shape,pose,lift,size){
 if(size<25||pose||shape>=30||divided.has(shape))return '';
 const slim=[4,9,17,26,29].includes(shape);
 const ribs=slim?'':'M0 -28Q8 -30 14 -40M0 -36Q-9 -40 -15 -52M0 -49Q8 -54 13 -65M0 -61Q-6 -65 -10 -73';
 return `<path transform="translate(${lift} ${-lift}) rotate(45) scale(${size/100})" d="M0 -4Q1 -43 0 -91${ribs}" fill="none" stroke="#fff7bf" stroke-width="1.05" stroke-linecap="round" opacity=".36"/>`;
}
// `stalk` is the length of the leaf's own stalk, drawn from the stem to the foot of the leaf.
function blade(shape,x,y,side,angle,size,stalk=0,open=false){
 // Folded, tip rolled over, seen from the side or weathered; most face the viewer.
 const c=chance(x*1.7+shape,y+11),pose=shape>29||c>.29||open?0:c<.13?1:c<.16?2:c<.24?3:4;
 const a=chance(x+3,y),b=chance(y,x+5),turned=!pose&&a>.86,width=near((turned?.59:.76)+.2*b);
 const lift=near(stalk*.71),px=near(lift-size*.08),py=near(-lift-size*.95);
 // Carry the midrib just inside the cutout's transparent gutter, even at a shoot tip.
 const end=near(lift+size*.065);
 // The edge-on view leaves the petiole at a shallower angle.
 const rise=pose===3?near(lift+size*.032):end;
 const stem=`<path d="M0 0Q${near(end*.65)} ${near(-rise*.36)} ${end} ${-rise}" fill="none" stroke="${toneOf(leafTones,{index:Math.min(shape,29)},1)}" stroke-width="${near(Math.max(.9,size*.029))}" stroke-linecap="round"/>`;
 const hand=`rotate(${near(angle+(a-.5)*13)}) rotate(45) skewX(${near((b-.5)*10)}) scale(${width} ${near(.94+.12*a)}) rotate(-45)`;
 const wet=size>=26&&shape<30&&!pose&&!divided.has(shape)&&b>.41;
 const drop=wet?`<g class="garden-dew" display="none" transform="translate(${near(lift+.36*size)} ${near(-lift-.39*size)})"><ellipse rx="2.3" ry="2.9" fill="#ceeefd99" stroke="#467669" stroke-width=".45"/><circle cx="-.7" cy="-1" r=".85" fill="#fff"/></g>`:'';
 const curl=!economy&&(pose===3||pose===1)?' style="filter:brightness(.92) saturate(.89)"':'';
 return `<g transform="translate(${x} ${y}) scale(${side} 1)"><g class="garden-blade" style="${breeze(x,y,6,size/80)}"><g class="garden-lamina"><g transform="${hand}"${curl}>${stem}${pose?tile('species-'+shape,pose,px,py,size):shape>29?tile('leaves',shape,px,py,size):tintedLeaf(shape,px,py,size,open?1:leafTint(x,y))}${veins(shape,pose,lift,size)}${drop}</g></g></g></g>`;
}
// Leaf at an angle from upright: negative leans left, positive leans right.
function leafAt(shape,x,y,angle,size,stalk=0,open=false){
 return blade(shape,near(x),near(y),angle<0?-1:1,near(Math.abs(angle)-45),near(size),near(stalk),open);
}
// The pot and the meter share the same five watercolor frames.
// Real seedlings are never mirror images: each species leans its own way, one seed leaf is
// larger and lower than the other, and the first true leaves open one after another.
const younger=plant=>{const side=forms[plant.key][2][0]<140?-1:1,more=chance(plant.index,2);return {side,more,x:140+side*(6+6*more)}};
function sprout(plant,n){
 const {side,more}=younger(plant),open=fraction(n,5,14),stem=sproutStem(plant,n);
 const sizeAtTip=(215-stem.at(-1)[1])/80;
 const at=(shape,t,angle,size)=>{
  const [x,y]=pointOn(stem,t);
  const fade=shape>=30?fraction(n,14,20):fraction(n,16,25);
  return fade>=1?'':leafAt(shape,x,y,angle,size*sizeAtTip*(1-fade));
 };
 const pair=[
  at(plant.seedLeaf,.42,-side*(56+10*more+18*open),44-10*open),
  at(plant.seedLeaf,.49,side*(42+12*more+13*open),32-6*open),
  at(plant.index,.74,-side*(24+12*more+20*open),13+34*open),
  at(plant.index,1,side*(18-8*more+16*open),9+30*open)
 ];
 if(open>.55)pair.push(at(plant.index,.98,-side*(12+8*more),6+36*(open-.55)));
 return pair;
}
// The juvenile line takes the form of this particular adult trunk before
// any branches emerge. The same curve carries the last seed leaves past 15.
function sproutStem(plant,n){
 const main=branches(plant)[0][0],{side,x}=younger(plant),mix=fraction(n,5,14);
 if(mix===1)return main;
 const young=[[140,216],[140+side*.6,190],[140+side*3.4,162],[x,135]];
 return main.map(([a,b],i)=>{
  const [u,v]=pointOn(young,i/(main.length-1));
  return [near(u+mix*(a-u)),near(v+mix*(b-v))];
 });
}
function seedling(plant,step){
 const seed=(size,opacity=1)=>`<g class="garden-seed" opacity="${opacity}">${tile('kernels',plant.index,140-size/2,193-size/2,size)}</g>`;
 if(step===0)return seed(50);
 const t=step/4,{side,more}=younger(plant),x=140+side*(2+5*more)*t,y=191-39*t;
 const hull=step<4?seed(48-20*t,1-fraction(t,.48,.86)):'';
 const split=step<4?`<path d="M139 183l3 6-4 4 3 6" fill="none" stroke="#563e2b" stroke-width="${near(1.1*t)}" opacity=".58"/>`:'';
 const left=fraction(t,.23,1),right=fraction(t,.38,1),shape=plant.seedLeaf;
 const leaves=blade(shape,x,y,side,-34+(34+12*more)*left,9+36*left)+(right?blade(shape,x,y-1.5,-side,-39+(20+10*more)*right,6+27*right):'');
 return hull+split+limb([[140,215],[140-side*1.5*t,(215+y)/2],[x,y]],3.8,2.8)+`<g class="garden-foliage">${leaves}</g>`;
}

// Branch layouts in pot coordinates: [points, base width, tip width].
// Botanical studies with open paper around them. Stems grow toward the light: nearly
// straight, easing one way only, and turning slightly just where a shoot leaves them.
const layouts={
 rosette:[[[[140,214],[137,167],[140,122],[149,91]],3.2,1.5],[[[138,214],[133,182],[116,152],[92,137]],2.6,1.3],[[[142,214],[153,185],[171,164],[193,154]],2.6,1.3]],
 herb:[[[[140,216],[137,168],[141,119],[149,87]],5.2,1.8],[[[141,160],[122,149],[108,129],[85,120]],2.8,1.3],[[[142,134],[157,129],[175,112],[195,107]],2.2,1.2]],
 slim:[[[[140,216],[137,167],[143,117],[152,71]],2.6,1.1],[[[138,216],[130,178],[112,147],[91,124]],2.3,1],[[[142,216],[152,186],[168,159],[195,144]],2.3,1]],
 cane:[[[[140,217],[136,166],[146,120],[151,82]],5.6,1.7],[[[141,192],[115,171],[104,146],[79,126]],3.4,1.4],[[[143,156],[157,146],[177,123],[204,114]],2.7,1.3]],
 arching:[[[[140,217],[145,160],[161,103],[191,65]],4.2,1.2],[[[139,214],[126,172],[98,131],[58,112]],3.8,1.2],[[[142,214],[158,175],[189,145],[222,137]],3.4,1.2]],
 tree:[[[[140,218],[144,185],[140,149],[145,117],[154,88],[151,64]],7.6,1.9],[[[141,152],[125,133],[101,122],[78,100]],4,1.4],[[[144,122],[165,115],[186,99],[209,91]],3.2,1.3],[[[149,90],[137,83],[122,68],[116,51]],2.2,1.1]],
 vine:[[[[140,217],[148,196],[156,177],[150,158],[144,139],[150,120],[156,101],[150,82],[145,56]],3.8,1.1],[[[144,139],[126,133],[106,133],[84,144]],2.2,1.2],[[[156,101],[174,94],[194,94],[214,104]],1.9,1.1]]
};
// Tip coordinates in the pot, in branch order. Tall spikes, spreading shrubs,
// hanging clusters and basal rosettes retain their silhouette at every size.
// Each entry also sets the relative stem thickness and the interval between
// the first and last flower. The saved variety order is independent of these keys.
const forms={
 akebia:        [1,5, [145,56],[69,149],[218,106]],
 cherry:        [1,4, [127,61],[57,111],[221,103],[178,53]],
 cornel:        [.87,5,[158,57],[68,122],[210,89],[108,68]],
 plum:          [1.08,6,[165,65],[60,92],[218,119],[115,49]],
 pomegranate:   [.92,6,[129,76],[71,114],[202,88],[175,54]],
 yuzu:          [1,7, [159,80],[74,109],[211,117],[109,65]],
 rose:          [.95,6,[126,99],[66,143],[201,119]],
 pear:          [1.03,5,[128,62],[67,114],[217,91],[176,48]],
 lemon:         [.9,7,[174,72],[68,99],[220,133],[118,53]],
 olive:         [.78,4,[161,64],[54,106],[226,111],[109,54]],
 arbutus:       [.92,6,[147,61],[70,92],[210,98],[102,54]],
 dandelion:     [.94,5,[153,89],[83,140],[200,127]],
 sunflower:     [1.4,7,[143,83],[83,129],[195,115]],
 daisy:         [.83,4,[133,110],[81,149],[186,135]],
 poppy:         [.76,7,[159,78],[83,110],[204,144]],
 violet:        [.81,5,[119,125],[77,154],[185,143]],
 zinnia:        [1,6,[157,88],[72,123],[208,132]],
 flax:          [.79,5,[148,74],[78,115],[202,126]],
 pansy:         [.92,5,[135,111],[78,149],[196,140]],
 'garden-rose': [.96,7,[160,83],[78,119],[203,147]],
 azalea:        [.88,4,[123,92],[62,138],[212,114]],
 hibiscus:      [1.11,6,[155,78],[79,137],[210,105]],
 magnolia:      [1.2,7,[159,76],[67,109],[218,103],[103,58]],
 lilac:         [.87,5,[132,78],[80,113],[204,103]],
 hydrangea:     [1.07,6,[153,100],[68,132],[209,137]],
 peony:         [1.08,7,[124,92],[73,140],[199,112]],
 forsythia:     [.86,4,[182,65],[53,107],[224,147]],
 'royal-azalea':[.9,5,[145,98],[66,121],[207,138]],
 pasque:        [.86,6,[167,99],[88,135],[195,157]],
 balsam:        [.91,7,[131,79],[85,129],[187,103]]
};
function skeleton({key,leaf}){
 const [weight,,...tips]=forms[key];
 // A displaced tip pulls its branch into a curve. Snap the shoot to the
 // reshaped trunk afterwards, keeping the collar on the wood.
 const lines=layouts[leaf].map(([points,base,end],b)=>{
  const [x,y]=tips[b],last=points.at(-1);
  const curve=points.map(([px,py],i)=>{
   const t=i/(points.length-1);
   return [near(px+(x-last[0])*t*t),near(py+(y-last[1])*t)];
  });
  return [curve,near(base*weight),near(end*Math.sqrt(weight))];
 });
 if(['rosette','slim','arching'].includes(leaf))return lines;
 const [[main,from,to],...shoots]=lines;
 const stem=Array.from({length:81},(_,i)=>[...pointOn(main,i/80),i/80]);
 for(const [i,shoot] of shoots.entries()){
  // New canes of these shrubs arise from the root crown.
  if(['hydrangea','rose','lilac','royal-azalea'].includes(key)){
   shoot[0][0]=[i?143:137,215];
   shoot[0][1][1]=174;
   continue;
  }
  const [x,y]=shoot[0][0],away=p=>Math.hypot(p[0]-x,p[1]-y);
  const joint=stem.reduce((a,b)=>away(a)<=away(b)?a:b);
  shoot[0][0]=[near(joint[0]),near(joint[1])];
  shoot[1]=near(.74*stemWidth(from,to,joint[3]));
 }
 return lines;
}
// A model has no SVG or account state. Resolve the species-specific
// geometry and timing once, independently of the score and current view.
const models=species.map(plant=>{
 const [,bloomDays]=forms[plant.key],lines=skeleton(plant);
 const height=215-lines[0][0].at(-1)[1];
 const flex=plant.woody?.62:plant.leaf==='rosette'?.35:.92;
 return {lines,height,bloomDays,flex};
});
const branches=plant=>models[plant.index].lines;
function development(plant,n){
 const model=models[plant.index],rosette=plant.leaf==='rosette';
 let scale=1;
 if(n<5)scale=.7;
 else if(rosette)scale=.58+.42*fraction(n,5,14);
 else if(n<15){
  const t=fraction(n,5,14);
  scale=(46+20*t)/(80+(model.height-80)*t);
 }else scale=66/model.height+(1-66/model.height)*fraction(n,14,34);
 const opening=fraction(n,28,35),fading=fraction(n,53,60);
 // Spring twigs put out their new leaves as the petals begin to fall.
 const foliage=plant.bare?1-fraction(n,30,35)+fading:1;
 const clearance=plant.bare?0:opening*(1-fading);
 return {scale,foliage,clearance,flex:model.flex};
}
const leafSize={peony:66,sunflower:68,hydrangea:62,magnolia:58,akebia:54,rose:58,'garden-rose':60,olive:46,pomegranate:46,cherry:48,plum:46,cornel:48,azalea:42,'royal-azalea':46,forsythia:48,pansy:58,balsam:66,zinnia:62,lilac:58,hibiscus:54};
// How leaves really sit on the stem: in facing pairs, gathered at the shoot tips, or, for
// every other plant, one at a time on alternating sides.
const paired=new Set(['lilac','hydrangea','forsythia','cornel','pomegranate','olive','zinnia']);
const gathered=new Set(['azalea','royal-azalea']);
// Shoots set out one after another, not all together; the young plant is lopsided until
// the later ones catch up.
const late=[0,.03,.2,.28];
// How much of each shoot has grown. A tree keeps its whole trunk and is scaled instead.
function reach(plant,b,n){
 if(!b)return 1;
 const start=14+late[b]*13;
 return fraction(n,start,34);
}
// Four leaf tones for each species, sampled from its own sheet.
const leafTones='466b60547f5d608e687da070 53724f64874674984c957d49 5876506b8e487ca04e99b05f 506e5561824e709256899454 44734651893b5c9a3e90823f 2b544331613834683a578448 31594539673a3e703c628641 3f66474b793d548640789a4f 4e70415e86356c963695ad46 5d6f6c71846d84947cabb7a4 2f544736613d3a6840785d43 54794766913d76a44093845a 4f6f4b6084426e944693a552 3b604746713d4e7c40709251 57706a69866a7a967898ae93 34574c3c6643426e485d6369 5d7b5571944e84a856a2b968 557479688a7d789c9096b4a9 446b4b517f425c8e467ba054 2e5046345c3b38623e695040 627a5278924b8ca652ab934b 4b6b525b7f4b688e52859f60 5c7652708e4b82a052a0a557 3b61564672504e7e58698f70 46704f54864660964c818674 35574f3e6646446e4c735f4d 627e4b7897428cac46aab952 69825c819c5898b262b5a75e 62786c788f6d8ca27cb1bea2 6485587ba15390b85caec770'.split(' ');
const toneOf=(tones,plant,i)=>'#'+tones[plant.index].slice(i*6,i*6+6);
// The direction of a leaf, from upright. It leaves its branch at an angle but points the way the branch
// grows. On a leaning branch the upper leaves lie closer to it, instead of standing up straight. Young leaves
// near the top reach for the light; old ones below sink under their own weight.
function leafAngle(direction,side,spread,y){
 const age=fraction(y,64,184),lean=Math.min(1,Math.abs(direction)/60),upper=side*direction<0;
 let angle=direction+side*spread*(.78+.34*age)*(upper?1-.34*lean:1-.12*lean);
 angle+=Math.sign(angle)*11*age*age*(Math.abs(angle)>30?1:0);
 // Daylight comes from the upper left.
 angle-=3.5*(1-age);
 return Math.max(-108,Math.min(108,angle));
}
// Leaves follow their branch and appear from the lower stem upward.
function foliageBlades(plant,n,frame=development(plant,n)){
 const grown=fraction(n,15,34);
 if(plant.leaf==='rosette'){
  const s=n<15?.62+.14*fraction(n,5,14):.76+.24*grown;
  const all=[[-34,76],[42,70],[-68,88],[74,82],[6,50]];
  return all.flatMap(([angle,size],i)=>{
   const unfurl=i<2?1:fraction(n,6+7*(i-2),13+7*(i-2));
   return unfurl?[leafAt(plant.index,140+angle*.03,213,plant.index%2?-angle:angle,size*s*unfurl*(plant.key==='violet'?.94:1),0,i===0)]:[];
  });
 }
 const rest=frame.foliage;
 const base=(leafSize[plant.key]||50)*.88*rest,leaves=[];
 // Reserve the eventual flower from the bud stage, so leaves stay in place as
 // the petals open. Check the whole blade against the tilted head, not just its base.
 const blooms=frame.clearance?heads(plant).map(({x,y,turn,scale})=>{
  const size=plant.diameter*scale,offset=size*(nodding(plant)?-.18:.29),a=turn*Math.PI/180;
  return [x+Math.sin(a)*offset,y-Math.cos(a)*offset,size*.41*frame.clearance];
 }):[];
 const clear=(x,y,angle,size)=>{
  const a=angle*Math.PI/180,dx=Math.sin(a),dy=-Math.cos(a);
  // Leave space for both the petiole and the outer tip during the breeze.
  const ex=x+dx*size*1.36,ey=y+Math.max(0,dy)*size*1.32;
  if(ex<11||ex>269||ey>217&&dy>0)return false;
  return blooms.every(([bx,by,r])=>{
   const d=Math.max(size*.28,Math.min(size*1.08,(bx-x)*dx+(by-y)*dy));
   return Math.hypot(x+d*dx-bx,y+d*dy-by)>r+size*.2;
  });
 };
 branches(plant).forEach(([points],b)=>{
  const main=b===0,places=plant.leaf==='slim'?[.2,.36,.52,.68,.84]:plant.leaf==='vine'?(main?[.2,.42,.6,.78,.96]:[.6]):plant.leaf==='herb'?(main?[.18,.42,.66]:[.62]):plant.leaf==='arching'?[.42,.62,.8,.97]:plant.leaf==='cane'?(main?[.34,.62,.86]:[.62,.9]):main?[.37,.61,.84]:b===3?[.97]:[.64,.97];
  const pairs=paired.has(plant.key),tuft=gathered.has(plant.key);
  const sites=tuft?[.8,.84,.88,.92,.97].map(t=>t*reach(plant,b,n)):pairs?places.filter((_,i)=>i%2===(places.length>4?0:b%2)||places.length<3):[...places];
  const length=reach(plant,b,n);
  if(length<.01)return;
  // A shoot that is still growing always ends in a young leaf.
  const lastLeaf=length-.01;
  if(!tuft&&n<35&&!sites.some(t=>t<=length&&t>length-.08))sites.push(lastLeaf);
  sites.forEach((t,i)=>{
   if(t>length&&!tuft)return;
   const [x,y,direction]=pointOn(points,t),tip=!tuft&&(t>.95||t===lastLeaf);
   const spread=plant.leaf==='slim'?26:plant.leaf==='herb'?52:plant.leaf==='vine'?58:48;
   const stalk=size=>plant.leaf==='slim'?0:size*(plant.leaf==='vine'?.2:plant.leaf==='herb'?.07:.12);
   for(const side of pairs&&!tip?[1,-1]:[(i+b)%2?1:-1]){
    // A shoot ends in one leaf that carries its line on; leaves at the tip of an azalea open like a fan.
    const angle=tuft?direction+[-80,76,-44,48,-7][i]:tip?direction+side*6:leafAngle(direction,side,spread,y);
    // A few large old leaves lead; every younger leaf above is clearly smaller.
    const age=(tuft?.86:1)*(.51+.86*fraction(y,58,182));
    const full=fraction(n,21,34);
    // One leaf behind each group of a shoot, never in the middle of the plant.
    if(full>0&&!pairs&&plant.leaf!=='slim'&&!tip&&(b||i===0)){
     const c=chance(x+i,y+b);
     // The next leaf sits across from this one, a little further down the branch.
     const [fx,fy,along]=pointOn(points,Math.max(.12,t-.07-.05*c)),size=base*full*(.66+.2*c)*(.55+.62*fraction(y,58,188));
     const back=leafAngle(along,-side,spread*(.82+.3*c),fy);
     if(clear(fx,fy,back,size))leaves.push([fy+3,leafAt(plant.index,fx,fy,back,size,stalk(size))]);
    }
    const opening=fraction(n,14,21)*(b?Math.min(1,length*3.5):1);
    const size=opening*(1+.08*full)*(plant.leaf==='slim'?39:base)*age*(tip&&t<.95?.8:pairs&&side<0?.84:1)*(.78+.22*grown);
    if(size<2.5)continue;
    // When a blade would cover a flower, turn it outwards or shorten it.
    const facing=[angle,angle+side*34,angle-side*40].find(a=>clear(x,y,a,size));
    if(facing!=null)leaves.push([y,leafAt(plant.index,x+side*.01,y,facing,size,tip||tuft?0:stalk(size),tip)]);
    else if(!tip&&clear(x,y,angle,size*.65))leaves.push([y,leafAt(plant.index,x,y,angle,size*.65,stalk(size))]);
   }
  });
 });
 return leaves.sort((a,b)=>a[0]-b[0]).map(([,leaf])=>leaf);
}
function woodwork(plant,n){
 if(plant.leaf==='rosette'&&n<27)return '';
 const stake=plant.leaf==='vine'?limb((plant.index%2?[[129,218],[129.5,130],[130,36]]:[[151,218],[150.5,130],[150,36]]),2.2,1.9,{woody:true},fraction(n,14,23)):'';
 return stake+branches(plant).map(([points,from,to],i)=>{
  const length=plant.leaf==='rosette'?fraction(n,26+i,35):reach(plant,i,n);
  if(!length)return '';
  const [x,y]=points[0];
  const knot=i&&y<207&&plant.woody?`<ellipse cx="${x}" cy="${y}" rx="${near(from*.64)}" ry="${near(from*.45)}" fill="#895735" opacity=".55"/>`:'';
  return limb(points,from,to,plant,length)+knot;
 }).join('');
}
const nodding=plant=>plant.key==='arbutus'||plant.key==='akebia';
// Terminal flowers attach directly. Lateral flowers sit on short curved stalks
// of their own, so neither the branch nor the next flower runs through them.
// Shared by the clearance check, flowers and harvest. Nothing depends on the owner.
const headLayouts=new Map();
function heads(plant){
 if(headLayouts.has(plant.index))return headLayouts.get(plant.index);
 const list=[],lines=branches(plant);
 function add(b,t,scale,side=0){
  const [px,py,direction]=pointOn(lines[b][0],t);
  const angle=direction+side*61,rad=angle*Math.PI/180;
  const length=side?10+scale*13:0;
  const x=near(px+length*Math.sin(rad)),y=near(py-length*Math.cos(rad));
  const turn=nodding(plant)?0:near(Math.max(-65,Math.min(65,angle*.62))+(chance(b+t,plant.index)-.5)*17);
  const stalk=side?`<path d="M${near(px)} ${near(py)}Q${near((px+x)/2-side*2)} ${near((py+y)/2+2)} ${x} ${y}" fill="none" stroke="${plant.woody?'#967452':'#73934d'}" stroke-width="1.5" stroke-linecap="round"/>`:'';
  list.push({x,y,turn,scale,stalk});
 }
 switch(plant.leaf){
  case 'rosette':case 'herb':
   add(0,1,plant.diameter>98?.85:.94);add(1,1,.65);add(2,1,.57);
   if(plant.leaf==='herb'&&plant.key!=='sunflower'){add(1,.54,.38,1);add(0,.55,.36,1)}
   break;
  case 'slim':add(0,1,.84);add(1,1,.70);add(2,1,.60);add(0,.75,.44,-1);break;
  case 'vine':add(0,1,.56);add(1,1,.52);add(2,1,.50);break;
  case 'arching':
   for(const t of [1,.78,.56,.30])for(let b=0;b<3;b++)add(b,t,.38-.03*(b%2),t===1?0:(b===1?-1:1)*(t===.56?-1:1));
   break;
  case 'cane':
   add(0,1,.86);add(1,1,.70);add(2,1,.61);
   if(plant.crowded){add(0,.64,.42,-1);add(2,.49,.42,-1)}
   break;
  default:
   add(0,1,plant.crowded?.64:.72);add(1,1,.61);add(2,1,.55);add(3,1,.46);
   add(1,.48,.4,1);
   if(plant.crowded){add(0,plant.key==='plum'?.49:.66,.41,1);add(2,.52,.4,-1)}
   if(plant.bare){
    add(1,.74,.36,-1);add(2,.72,.4,1);
    // The cherry's top fork bends back towards the terminal flower.
    if(plant.key!=='cherry')add(3,.58,.33,-1);
    if(plant.crowded)add(0,.46,.37,-1);
   }
 }
 headLayouts.set(plant.index,list);
 return list;
}

// The corolla opens from the centre. On individual, front-facing flowers,
// inner petal folds recede as the pollen-bearing filaments spread out.
const petals={cherry:5,plum:5,pomegranate:6,yuzu:5,rose:5,pear:5,lemon:5,
 poppy:4,flax:5,azalea:5,hibiscus:5,'royal-azalea':5};
function flowerHeart(plant,size,base,open){
 const count=petals[plant.key];
 if(!count)return '';
 const r=5+open*8,fold=14*(1-open),ink=plant.key==='poppy'?'#4d283b':'#d69b44';
 const parts=Array.from({length:count},(_,i)=>{
  const turn=near(360*i/count-16+(chance(plant.index,i)-.5)*11*(1-open)),tip=near(-r*(.82+.31*chance(i,plant.index)));
  const edge=fold?`<path d="M0 -3Q${near(-fold)} -12 -2 -31Q${near(fold)} -14 0 -3" fill="#fff4d942"/>`:'';
  return `<g transform="rotate(${turn})">${edge}<path d="M0 0Q-3 -4 0 ${tip}" fill="none" stroke="#fff0bdb0" stroke-width="1.2"/><ellipse cy="${tip}" rx="1.25" ry="1.8" fill="${ink}"/></g>`;
 }).join('');
 return `<g transform="translate(0 ${near((.52-base)*size)}) scale(${size/100})">${parts}</g>`;
}

// One opaque drawing per stalk. A bud opens in place, never behind an open flower.
function blossom(plant,n,i,delay){
 const age=n-bloomAt-delay;
 if(age<0){
  const swelling=fraction(n,35,bloomAt+delay);
  const size=near(plant.diameter*(.31+.31*swelling));
  const bud=i?tile('species-'+plant.index,loneBud,-size/2,-size*.95,size):tile('buds',plant.index,-size/2,-size*.95,size);
  return `<g transform="scale(${near(.7+.3*swelling)} 1)" style="filter:saturate(${near(.56+.52*swelling)})">${bud}</g>`;
 }
 const open=fraction(age,0,8),late=fraction(n,56,60);
 const view=i?[1,2,3,4][(i-1+plant.index)%4]:0;
 const size=near(plant.diameter*(.67+.33*open)*(view>2?1.08:1)*(1-.46*late));
 // Bell-shaped blooms attach at their upper fork. The olive's spray has
 // a gap between the two lower petals, so seat the stalk further inside.
 const base=nodding(plant)?.35:plant.key==='olive'?.71:view>2?.87:view===2?.72:.78;
 const art=view?tile('species-'+plant.index,5+view,-size/2,-base*size,size):tile('flowers',plant.index,-size/2,-base*size,size);
 const spread=near(100*(.68+.32*Math.sin(open*Math.PI/2)))/100;
 const tilt=near((chance(i,plant.index+1)-.5)*(1-open)*16);
 const detail=view?'':flowerHeart(plant,size,base,open);
 return `<g transform="rotate(${tilt}) scale(${spread} 1)">${art}${detail}</g>`;
}

// Geometry and pigment change together. Only the attached head ripens.
function harvestPigment(progress){
 return `grayscale(${1-progress}) sepia(${1-progress}) hue-rotate(${16*(1-progress)}deg) saturate(${.72+.28*progress}) brightness(${1-.04*(1-progress)})`;
}
// Dry pods keep a soft olive green while young; a bright one reads as a new leaf.
function podPigment(progress){
 const young=1-progress;
 return `sepia(${.35*young}) hue-rotate(${30*young}deg) saturate(${1+.15*young}) brightness(${1+.04*young})`;
}
function harvestCell({index,fruit}){
 return fruit?(index===19?11:index):index-(index<19?11:12);
}
const seedJoints={
 1:[.5,.88],6:[.4,.94],7:[.22,.94],8:[.36,.94],9:[.5,.84],11:[.22,.94],
 13:[.5,.84],14:[.2,.94],15:[.42,.94],16:[.21,.94],17:[.31,.94]
};
function harvest(plant,n,scale=1,side=1){
 const progress=fraction(n,formAt,ripeAt);
 const {fruit}=plant;
 const young=fruit?.39:.53;
 const size=(young+(1-young)*progress)*plant.harvest*scale;
 const pigment=fruit?harvestPigment(progress):podPigment(progress);
 const cell=harvestCell(plant);
 // Some dry heads split at the bottom or have an off-centre stalk.
 const [anchor,base]=seedJoints[cell]||[.5,.94];
 const art=fruit?tile('fruit',cell,-size/2,-3,size):tile('seeds',cell,-size*anchor,-size*base,size);
 // A fruiting spur bends as the bunch gains weight. Its base stays on
 // the original flower joint and its far end carries the whole cluster.
 const load=size/54,dx=near(side*(4+5*load)),dy=near(1+10*load*load);
 const spur=fruit?`<path d="M0 0Q${dx} -2 ${dx} ${dy}" fill="none" stroke="#86633d" stroke-width="1.65" stroke-linecap="round"/><g class="garden-bunch" transform="translate(${dx} ${dy})">${art}</g>`:art;
 return `<g class="garden-${fruit?'fruit':'seeds'}" style="filter:${pigment}">${spur}</g>`;
}
// Fruit hangs from several points along the branches; seed heads replace the flowers.
function harvests(plant,n){
 if(!plant.fruit)return heads(plant).slice(0,plant.leaf==='arching'?10:plant.crowded?6:5).map(({x,y,turn,scale,stalk})=>{
  const factor=Math.min(1,scale*(plant.leaf==='arching'?1.2:1.12),(y-7)/plant.harvest);
  return stalk+`<g style="${breeze(x,y,3,plant.harvest*factor/55)}" transform="translate(${x} ${y}) rotate(${turn})">${harvest(plant,n,factor)}</g>`;
 }).join('');
 // Fruit sets where the blossom was. The central bunch is a little smaller.
 return heads(plant).slice(0,3).map(({x,y},i)=>{
  const scale=[.47,.65,.59][i];
  return `<g style="${breeze(x,y,2.8,plant.harvest*scale/42)}" transform="translate(${x} ${y})">${harvest(plant,n,scale,x<140?-1:1)}</g>`;
 }).join('');
}
function flowers(plant,n){
 const all=heads(plant);
 return all.map(({x,y,turn,scale,stalk},i)=>{
  // Open the leading flower at 43, its companions at the pace of this species.
  const delay=Math.ceil(models[plant.index].bloomDays*i/(all.length-1)),flip=!nodding(plant)&&i%2?-1:1;
  return stalk+`<g class="garden-head" style="${breeze(x,y,4.8,plant.diameter*scale/74)}" transform="translate(${x} ${y}) rotate(${turn}) scale(${scale*flip} ${scale})"><g class="garden-blossom">${blossom(plant,n,i,delay)}</g></g>`;
 }).reverse().join('');
}
function shoot(plant,n,frame=development(plant,n)){
 if(n<5)return seedling(plant,n);
 if(n<15&&plant.leaf!=='rosette')return limb(sproutStem(plant,n),4.8,2,plant)+`<g class="garden-foliage">${sprout(plant,n).join('')}</g>`;
 const bearing=n>=formAt,leafless=!frame.foliage;
 const blades=leafless?[]:foliageBlades(plant,n,frame);
 if(n<25&&plant.leaf!=='rosette')blades.unshift(...sprout(plant,n));
 const nearLeaves=[],farLeaves=[];
 blades.forEach((blade,i)=>(n>=15&&i%4===1?farLeaves:nearLeaves).push(blade));
 const back=leafless?'':`<g class="garden-far" style="filter:brightness(.87) saturate(.8)">${farLeaves.join('')}</g>`;
 const front=leafless?'':`<g class="garden-foliage">${nearLeaves.join('')}</g>`;
 const display=bearing?harvests(plant,n):n>=35?flowers(plant,n):'';
 return back+woodwork(plant,n)+front+(display?`<g class="garden-sprays">${display}</g>`:'');
}

function wateringPot(size){
 // Clip the image itself. A CSS clip on the enclosing SVG can override
 // its overflow viewport and bring the original pot back into view.
 return `<image style="clip-path:polygon(0 0,100% 0,100% 43%,47% 43%,47% 35%,0 35%)" href="/static/garden/watering-pot.webp?v=${artVersion}" width="${size}" height="${size}" preserveAspectRatio="xMidYMid meet"/>`;
}
function waterDrops(bare=false){
 // Loose, uneven drops leave the rose together, then gravity stretches their paths.
 // The soil sits at the same place for every plant size.
 const spread=(i,step)=>i*step%1;
 return Array.from({length:22},(_,i)=>{
  const lane=spread(i,.618),t=(i+.5)/22,size=near(4+3.2*spread(i,.383)),reach=(bare?5:62)+18*spread(i,.271),rise=-3+6*lane,drop=(bare?65:71)-rise;
  const x=-reach*t,y=drop*(.25*t+.75*t*t),lean=near(Math.atan2(reach,drop*(.25+1.5*t))*180/Math.PI);
  return `<g transform="translate(0 ${near(rise)})"><g class="water-drop" style="--reach:${-near(reach)}px;--drop-fall:${near(drop)}px;animation-delay:-${near(t*7)/10}s" transform="translate(${near(x)} ${near(y)})"><g transform="rotate(${lean}) scale(.8 ${near(1.05+.5*t)})">${tile('kernels',30,-size/2,-size/2,size)}</g></g></g>`;
 }).join('');
}
// Crop away the stream printed on the original can. It would leave a
// stationary blue streak in the air after the last moving drop lands.
function waitingCan(){
 return `<svg width="280" height="124" viewBox="0 0 280 124" overflow="hidden">${wateringPot(280)}</svg>
 <g transform="translate(116 97)" class="water-fall">${waterDrops(true)}</g>
 <ellipse cx="111" cy="264" rx="72" ry="6" fill="#6d5243" opacity=".14"/>`;
}
function wateringCan(){
 return `<svg class="garden-water-can" viewBox="0 0 300 180" aria-hidden="true">
  <g transform="translate(182 62)">
   <g class="water-spout"><svg x="-5.5" y="-54" width="79.5" height="70" viewBox="166 12 175 154" overflow="hidden">${wateringPot(400)}</svg></g>
   <g class="water-fall">${waterDrops()}</g>
  </g>
 </svg>`;
}
// The pots a member can choose for the growing plant, in the order of greenhouse-look.json. Every cell
// holds the pot at the same place.
const potDesigns=['white','concrete','charcoal','sand','terracotta','sage','sky','pink','stripe','dots','flowers','leaves'];
function growingPot(pot,x,y,size){
 // Matt white is the usual pot everywhere.
 return tile('greenhouse-pot-designs',Math.max(0,potDesigns.indexOf(pot)),x,y,size);
}
// Keep the wider pot centred under the can while waiting for a new seed.
const wateredPot=pot=>growingPot(pot,13.5,125.8,180);
// Another choice changes the pot alone, so the plant and its motion stay as they are.
function repot(host,pot){
 for(const layer of host.querySelectorAll('.garden-pot'))layer.innerHTML='watering' in layer.dataset?wateredPot(pot):growingPot(pot,75,188.5,130);
}
// Petals on the soil remain level even when the crown droops.
function fallenPetals(plant,n){
 if(n<57||n>=67)return '';
 const petals=[[-23,215,-68],[14,212,69],[26,215,113],[-12,213,-113]].slice(0,n-56);
 return `<g class="garden-fallen" opacity="${near(.88*(1-fraction(n,60,67)))}">${petals.map(([x,y,a])=>
  `<g transform="translate(${140+x} ${y}) scale(1 .42) rotate(${a})">${tile('species-'+plant.index,lonePetal,-5,-5,10)}</g>`).join('')}</g>`;
}
function soil(n,wet){
 const next=n>=ripeAt,moisture=wet?.56:next?.12+.038*(n-ripeAt):.09;
 const crack=n<5?`<path d="M-17 1l7 -2 4 1 5 -3L4 0l9 1" stroke="#2f231c" fill="none" stroke-width="${near(.6+.29*n)}"/>`:'';
 // Both pot sheets share a rim. Keep the damp wash behind the stem and the
 // broken earth in front of the seed. The small flecks are fixed on reload.
 return `<g class="garden-soil" transform="${next?'translate(103.5 162.5) scale(1.38)':'translate(140 215)'}">
 <ellipse rx="40" ry="5.1" fill="#39271e" opacity=".29"/>
 <path d="M-29 0l4 -1m4 3h3m28 -4h3m6 3l3 -1m6 0h2M-5 3h1" stroke="#dfbf89" stroke-width="1.25" stroke-linecap="round" opacity=".66"/>
 ${crack}<ellipse class="garden-damp" rx="37" ry="4.7" fill="#1b1c21" opacity="${Math.round(moisture*100)/100}"/>
 <path class="garden-ripple" d="M-17 0a17 3 0 1 0 34 0a17 3 0 1 0 -34 0" fill="none" stroke="#cde8ef" opacity="0"/></g>`;
}
// The server response sets the resting state. Motion is a single, optional
// transition from the last visible tilt, with no timer or progress mutation.
function recover(svg,previousWilt){
 if(!svg)return;
 svg.dataset.watered='true';
 if(!svg.hasAttribute('data-wilt'))return;
 const before=Math.max(0,Math.min(2,Number(previousWilt)||0)),after=Number(svg.dataset.wilt)||0;
 const trunk=svg.querySelector('.garden-crown>g');
 if(!trunk||before<=after||matchMedia('(prefers-reduced-motion:reduce)').matches)return;
 const scale=Number(svg.dataset.size);
 const pose=w=>({transform:`translate(140px,215px) rotate(${6*w}deg) scale(${scale},${scale*(1-.13*w)}) translate(-140px,-215px)`,filter:`saturate(${1-.34*w})`});
 trunk.animate([pose(before),pose(after)],{delay:380,duration:1560,fill:'backwards',easing:'cubic-bezier(.26,.72,.24,1)'});
 svg.style.setProperty('--droop-from',before);
 svg.classList.add('garden-recovering');
}
function gardenPlant(stage,n=0,cycle=0,identity='',scope='',wilt=0,order,currentCycle=false,pot='',watered=false){
 // Keep collection specimens at full ripeness; current views prepare a fresh pot.
 if(currentCycle&&n>=ripeAt)return whenPainted(`<svg class="garden-watercolor" data-watered="${!!watered}" viewBox="0 0 280 280" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><g class="garden-watering-pot">${waitingCan()}</g><g class="garden-pot" data-watering>${wateredPot(pot)}</g>${soil(n,watered)}</svg>`);
 const plant=gardenVariety(identity,cycle,order);
 const frame=development(plant,n),{scale}=frame;
 const droop=stage>0?Math.min(2,Math.max(0,Number(wilt)||0)):0;
 const lean=droop?`rotate(${6*droop}) scale(1 ${1-.13*droop})`:'';
 // Maintain a continuous frame around the pot as the shoot rises.
 const top=n<5?127:Math.round(127*(1-fraction(n,4,34)));
 return whenPainted(`<svg class="garden-watercolor" ${stage>0?`data-wilt="${droop}"`:''} data-watered="${!!watered}" data-size="${scale}" style="--droop:${droop};--bend:${frame.flex}deg" viewBox="0 ${top} 280 ${288-top}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <g class="garden-ground">${tile('growth',1,14,79,246)}</g>
  <g class="garden-pot">${growingPot(pot,75,188.5,130)}</g>
  ${soil(Math.min(n,89),watered)}
  <g class="garden-crown"><g transform="translate(140 215) ${lean} scale(${scale}) translate(-140 -215)" style="filter:saturate(${1-.34*droop})">${shoot(plant,n,frame)}</g></g>${fallenPetals(plant,n)}
 </svg>`);
}
return Object.freeze({speciesCount:species.length, growth:gardenGrowth, gain:gardenGain, plant:gardenPlant, repot, recover, potSheet:`/static/garden/greenhouse-pot-designs.webp?v=${artVersion}`, variety:gardenVariety, meter:gardenMeter, wateringCan, late:paintingsLate, ready:paintingsReady, common:['growth','leaves'].map(sheet=>`/static/garden/${sheet}.webp?v=${artVersion}`).join(' '),
 seed:plant=>`<svg viewBox="0 0 30 30" aria-hidden="true">${tile('kernels',plant.index,0,0,30)}</svg>`});
})();
