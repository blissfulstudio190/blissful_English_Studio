// Pure, deterministic artwork shared by the student and teacher learning views.
const StudioGardenArt = (() => {
const bloomAt=43, formAt=60, fruitAt=80, ripeAt=90;
const meterSteps=5;
// Browsers keep these images for a day. Raise this whenever a sheet is repainted.
const artVersion=5;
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
const settledSheets=new Map();
function sheetsOf(svg){return new Set(svg.match(/\/static\/garden\/[\w-]+\.webp\?v=\d+/g))}
function revealReady(){
 for(const svg of document.querySelectorAll('svg.garden-waiting')){
  if([...sheetsOf(svg.outerHTML)].every(url=>settledSheets.get(url)?.done!==false))svg.classList.remove('garden-waiting');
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
function whenPainted(svg){
 if(typeof document==='undefined'||typeof Image==='undefined')return svg;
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
const sheets={growth:[3,3],'greenhouse-pot-designs':[8,1],flowers:[6,6],leaves:[6,6],buds:[6,5],kernels:[6,6],fruit:[4,3],seeds:[6,3]};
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
// Blend the plant's second tint over the first, by a different amount every time.
function tinted(sheet,index,x,y,size,amount){
 return tile(sheet,index,x,y,size)+`<g opacity="${Math.round(amount*20)/20}">${tile('species-'+index,sheet==='leaves'?0:5,x,y,size)}</g>`;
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
// Bark is never smooth: small swellings and scars follow the position on the plant.
const knots=(x,y)=>1+.09*Math.sin(y*.83+x*.31)+.07*Math.sin(y*.37-x*.53+1);
// A tapering, rounded stem: shaded edge, body color, soft light and, on wood, bark marks.
function limb(points,from,to,plant,length=1){
 const count=plant?.woody?40:points.length>5?30:18,rows=Array.from({length:count+1},(_,i)=>{
  const t=i/count,[x,y,angle]=pointOn(points,t*length),a=angle*Math.PI/180;
  return {x,y,nx:Math.cos(a),ny:Math.sin(a),w:stemWidth(from,to,t)/2*(plant?.woody&&from>1?knots(x,y):1)};
 });
 const edge=(scale,shift)=>{
  const side=k=>rows.map(p=>near(p.x+p.nx*p.w*(k*scale+shift))+' '+near(p.y+p.ny*p.w*(k*scale+shift)));
  return 'M'+side(-1).join('L')+'L'+side(1).reverse().join('L')+'Z';
 };
 const [shade,body,light]=plant?.woody?['#6a5039','#a58662','#dcc6a0']:['#587838','#92b05a','#d0e09a'];
 // The normal of a rising stem points right, so the lit side is always the left one.
 const line=side=>'M'+rows.map(p=>near(p.x+p.nx*p.w*side)+' '+near(p.y+p.ny*p.w*side)).join('L');
 const pen=`<path d="${line(-1)}" stroke-width=".4" opacity=".45"/><path d="${line(1)}" stroke-width=".6" opacity=".65"/>`;
 // Short sepia furrows and pale lichen flecks thin out toward the twig.
 const bark=plant?.woody&&from>1.5?rows.filter((p,i)=>i%2&&p.w>.8).map((p,i)=>{
  const side=[-.55,.35,-.1,.6,-.35][i%5],px=near(p.x+p.nx*p.w*side),py=near(p.y+p.ny*p.w*side),run=near(p.w*(.7+i%3*.4));
  return `<path d="M${px} ${py}l${near(p.ny*run-p.nx*.3)} ${near(-p.nx*run)}" stroke="${i%4===2?'#d8c9a8':'#4c3a2a'}" stroke-width="${near(Math.min(.8,p.w*.3))}" opacity=".55" stroke-linecap="round"/>`;
 }).join(''):'';
 // Broken touches of light and blue shade, as if laid on with a brush.
 const touches=from<1.5?'':`<path d="${line(-.4)}" stroke="${plant?.woody?'#f0dcc0':'#e2ecb4'}" stroke-width="${near(from*.26)}" stroke-dasharray="7 5 3 9 11 6" opacity=".7"/><path d="${line(.42)}" stroke="${plant?.woody?'#5b4a6e':'#35566b'}" stroke-width="${near(from*.26)}" stroke-dasharray="5 8 9 4 3 7" opacity=".55"/>`;
 return `<g class="garden-stem"><path d="${edge(1,0)}" fill="${shade}" /><path d="${edge(.66,-.24)}" fill="${body}"/><path d="${edge(.2,-.42)}" fill="${light}" opacity=".85"/><g fill="none" stroke="${plant?.woody?'#4a3828':'#4d5429'}" stroke-linecap="round" stroke-linejoin="round">${pen}${touches}</g>${bark}</g>`;
}
const fraction=(n,start,end)=>Math.min(1,Math.max(0,(n-start)/(end-start)));

// Young leaves near the top are lighter and yellower; now and then an old one turns.
const leafTint=(x,y)=>{const c=chance(x,y);return c>.9?.95:Math.max(0,Math.min(1,.5*(1-fraction(y,70,200))+.62*c-.04))};
// No two leaves are drawn alike: each differs in width, bend and angle, and some turn
// partly edge-on. The leaf itself lies on the diagonal of its cell.
// A breeze crosses the plant from left to right and moves every leaf and flower on its own joint.
const breeze=(x,y,reach)=>`--beat:${near(Math.max(0,Math.min(1,x/280))*.4+.3*chance(y,x))}s;--reach-angle:${near(reach*(.7+.6*chance(x,y+7)))}deg`;
// `stalk` is the length of the leaf's own stalk, drawn from the stem to the foot of the leaf.
function blade(shape,x,y,side,angle,size,stalk=0,open=false){
 // Folded, tip rolled over, seen from the side or weathered; most face the viewer.
 const c=chance(x*1.7+shape,y+11),pose=shape>29||c>.36||open?0:c<.13?1:c<.22?2:c<.31?3:4;
 const a=chance(x+3,y),b=chance(y,x+5),turned=!pose&&a>.8,width=near((turned?.6:.84)+.26*b)||1;
 const lift=near(stalk*.72),px=near(lift-size*.08),py=near(-lift-size*.95);
 const stem=stalk?`<path d="M0 0Q${near(lift*.75)} ${near(-lift*.35)} ${near(lift*1.15)} ${near(-lift*1.15)}" fill="none" stroke="${toneOf(leafTones,{index:Math.min(shape,29)},1)}" stroke-width="${near(Math.max(1.1,size*.034))}" stroke-linecap="round"/>`:'';
 const hand=`rotate(${near(angle+(a-.5)*13)}) rotate(45) skewX(${near((b-.5)*16)}) scale(${width} ${near(.94+.12*a)}) rotate(-45)`;
 return `<g transform="translate(${x} ${y}) scale(${side} 1)"><g class="garden-blade" style="${breeze(x,y,6)}"><g transform="${hand}">${stem}${pose?tile('species-'+shape,pose,px,py,size):shape>29?tile('leaves',shape,px,py,size):tinted('leaves',shape,px,py,size,leafTint(x,y))}</g></g></g>`;
}
// Leaf at an angle from upright: negative leans left, positive leans right.
function leafAt(shape,x,y,angle,size,stalk=0,open=false){
 return blade(shape,near(x),near(y),angle<0?-1:1,near(Math.abs(angle)-45),near(size),near(stalk),open);
}
// The pot and the meter share the same five watercolor frames.
// Real seedlings are never mirror images: each species leans its own way, one seed leaf is
// larger and lower than the other, and the first true leaves open one after another.
const younger=plant=>{const side=chance(plant.index,1)<.5?-1:1,more=chance(plant.index,2);return {side,more,x:140+side*(6+6*more)}};
function sprout(plant,n){
 const {side,more,x}=younger(plant),open=fraction(n,5,14);
 const pair=[
  leafAt(plant.seedLeaf,140+side*1.6,183,-side*(70+10*more),48),
  leafAt(plant.seedLeaf,140+side*2.4,177,side*(50+12*more),37),
  leafAt(plant.index,140+side*4.4,156,-side*(46+12*more),36+15*open),
  leafAt(plant.index,x,137,side*(30-10*more),24+17*open)
 ];
 if(open>.55)pair.push(leafAt(plant.index,x,136,-side*(12+8*more),13+16*(open-.55)));
 return pair;
}
const sproutStem=plant=>{const {side,x}=younger(plant);return [[140,216],[140+side*.6,190],[140+side*3.4,162],[x,135]]};
function seedling(plant,step){
 const seed=(size,opacity=1)=>`<g class="garden-seed" opacity="${opacity}">${tile('kernels',plant.index,140-size/2,193-size/2,size)}</g>`;
 if(step===0)return seed(50);
 const t=step/4,{side,more}=younger(plant),x=140+side*(2+5*more)*t,y=191-39*t;
 const hull=step<4?seed(48-20*t,1-fraction(t,.68,1)):'';
 const left=fraction(t,.23,1),right=fraction(t,.38,1),shape=plant.seedLeaf;
 const leaves=blade(shape,x,y,side,-34+(34+12*more)*left,9+36*left)+(right?blade(shape,x,y-1.5,-side,-39+(20+10*more)*right,6+27*right):'');
 return hull+limb([[140,215],[140-side*1.5*t,(215+y)/2],[x,y]],3.8,2.8)+`<g class="garden-foliage">${leaves}</g>`;
}

// Branch layouts in pot coordinates: [points, base width, tip width].
// Botanical studies with open paper around them. Stems grow toward the light: nearly
// straight, easing one way only, and turning slightly just where a shoot leaves them.
const layouts={
 rosette:[[[[140,214],[141,168],[143,122],[147,74]],3.2,1.3],[[[138,214],[128,186],[114,160],[95,138]],2.6,1.1],[[[142,214],[153,192],[168,174],[187,160]],2.6,1.1]],
 herb:[[[[140,216],[141,168],[143,119],[147,70]],5.2,1.6],[[[141,160],[127,143],[111,127],[93,113]],2.8,1.1],[[[142,134],[154,122],[168,111],[184,102]],2.2,.9]],
 slim:[[[[140,216],[141,167],[144,117],[149,66]],2.6,.9],[[[138,216],[130,184],[116,152],[95,122]],2.3,.8],[[[142,216],[153,190],[171,165],[195,144]],2.3,.8]],
 cane:[[[[140,217],[142,168],[147,118],[155,68]],5.6,1.4],[[[141,192],[124,171],[104,149],[82,128]],3.4,1.1],[[[143,156],[159,142],[179,129],[202,118]],2.7,1]],
 arching:[[[[140,217],[145,160],[158,106],[184,64]],4.2,1],[[[139,214],[126,172],[98,134],[58,112]],3.8,1],[[[142,214],[158,180],[186,150],[222,132]],3.4,1]],
 tree:[[[[140,218],[139,184],[141,150],[144,116],[151,82],[156,48]],8.4,1.3],[[[141,152],[124,138],[101,122],[75,106]],4,1],[[[144,122],[161,111],[184,100],[210,92]],3.2,.9],[[[149,90],[138,78],[125,65],[113,50]],2.2,.8]],
 vine:[[[[140,217],[148,196],[156,177],[150,158],[144,139],[150,120],[156,101],[150,82],[145,56]],3.8,1.1],[[[144,139],[126,133],[106,133],[84,144]],2.2,.8],[[[156,101],[174,94],[194,94],[214,104]],1.9,.8]]
};
// Side shoots start exactly on the main stem and take their thickness from it.
for(const [habit,[[main,from,to],...shoots]] of Object.entries(layouts)){
 if(habit==='rosette'||habit==='slim')continue;
 const stem=Array.from({length:81},(_,i)=>[...pointOn(main,i/80),i/80]);
 for(const shoot of shoots){
  const [x,y]=shoot[0][0],away=p=>Math.hypot(p[0]-x,p[1]-y),joint=stem.reduce((a,b)=>away(a)<=away(b)?a:b);
  shoot[0][0]=[near(joint[0]),near(joint[1])];
  // A shoot starts almost as thick as the stem that bears it.
  shoot[1]=near(.8*stemWidth(from,to,joint[3]));
 }
}
// Every second species leans the other way. Only the drawing is mirrored, never its light.
const mirrored=Object.fromEntries(Object.entries(layouts).map(([habit,lines])=>[habit,lines.map(([points,...widths])=>[points.map(([x,y])=>[280-x,y]),...widths])]));
const branches=plant=>(plant.index%2?mirrored:layouts)[plant.leaf];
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
 const grown=fraction(n,15,34);
 return n>=35||!b&&plant.leaf==='tree'?1:.62+.38*grown-late[b]*(1-grown);
}
// Loose touches of the brush. Foliage is massed first in the plant's own deeper greens, then
// leaves are laid over it; around each flower a few petals are only suggested.
// Four leaf tones and three petal tones for each species, sampled from its own sheets.
const leafTones='466b60547f5d608e687da070 53724f64874674984c957d49 5876506b8e487ca04e99b05f 506e5561824e709256899454 44734651893b5c9a3e90823f 2b544331613834683a578448 31594539673a3e703c628641 3f66474b793d548640789a4f 4e70415e86356c963695ad46 5d6f6c71846d84947cabb7a4 2f544736613d3a6840785d43 54794766913d76a44093845a 4f6f4b6084426e944693a552 3b604746713d4e7c40709251 57706a69866a7a967898ae93 34574c3c6643426e485d6369 5d7b5571944e84a856a2b968 557479688a7d789c9096b4a9 446b4b517f425c8e467ba054 2e5046345c3b38623e695040 627a5278924b8ca652ab934b 4b6b525b7f4b688e52859f60 5c7652708e4b82a052a0a557 3b61564672504e7e58698f70 46704f54864660964c818674 35574f3e6646446e4c735f4d 627e4b7897428cac46aab952 69825c819c5898b262b5a75e 62786c788f6d8ca27cb1bea2 6485587ba15390b85caec770'.split(' ');
const petalTones='b15d75d28396efb0b9 edd0ccf6e2defbefe9 e9cc57f5e483fbf4b1 e6537ef3729afaa4b6 e6635af1948bfabfae ece5d2f5f0e3fbf7eb ea6f99f58ab1fabac5 eae3d7f5eee2fbf7ed eae2cdf5f1e2fcf8eb e1cda8f1e5c8faf2dc e5ad94f4d6c9fbf1e5 edcc59f5e586faf4b0 e0bb51f5e286faf3ae e6e0d6f6f0e5fcf8ee e35b4ef38d80fabeb0 ab8edccdb3edecd7f0 e98389f6b2b5f9dad7 c4cae3d8dcefeeeef3 c286adeac9c5f9e7d9 c52b51e8537af98fac f0bacaf6d4ddfbe4e8 e6b3d2f4d6e4fbe5ef ebdccbf6eddcfbf6e8 c796c9e8c6e3f9e2f0 afb5e0dadcecefeff2 e8a9b7f7d7d9fbebe8 eeda70f7ed92fcf7b5 ed9eb2f7c0ccfbdbdf bb698cdf9caef5d6d2 e55996f386bafbb5d6'.split(' ');
const toneOf=(tones,plant,i)=>'#'+tones[plant.index].slice(i*6,i*6+6);
function dab(x,y,long,thick,turn,fill,opacity){
 return `<ellipse cx="${near(x)}" cy="${near(y)}" rx="${near(long)}" ry="${near(thick)}" transform="rotate(${near(turn)} ${near(x)} ${near(y)})" fill="${fill}" opacity="${opacity}"/>`;
}
// A far leaf in one touch: pointed at both ends, so it belongs with the painted leaves in front of it.
// It starts on the branch and points the way the branch grows.
function leafDab(x,y,long,thick,turn,fill,opacity){
 const l=near(long),t=near(thick);
 return `<path d="M0 0Q${near(l*.42)} ${-t} ${l} 0Q${near(l*.42)} ${t} 0 0Z" transform="translate(${near(x)} ${near(y)}) rotate(${near(turn)})" fill="${fill}" opacity="${opacity}"/>`;
}
function foliageMass(plant,n){
 if(n<28)return '';
 const grown=fraction(n,28,42),marks=[];
 const lines=plant.leaf==='rosette'?[]:branches(plant);
 lines.forEach(([points],b)=>{
  const count=Math.round((b?11:15)*grown),length=reach(plant,b,n);
  for(let i=0;i<count;i++){
   const a=chance(i*3.7+b*11,plant.index+2),c=chance(i*5.3+b*7,plant.index+9),d=chance(i+b*13,plant.index*3+1);
   const [x,y,direction]=pointOn(points,Math.min(length,(plant.leaf==='tree'&&!b?.52:.22)+(.76-(plant.leaf==='tree'&&!b?.30:0))*(i+a)/count));
   const side=i%2?1:-1,tone=i%4,slim=plant.leaf==='slim';
   marks.push(leafDab(x,y,(slim?9:13)+(slim?6:13)*c,(slim?2:4.4)+3*d,leafAngle(direction,side,34+22*c,y)-90,toneOf(leafTones,plant,tone===3?1:tone),near(.58*(.7+.3*d))));
  }
 });
 return `<g class="garden-mass">${marks.join('')}</g>`;
}
// Petals half seen behind each flower, and clouds of blossom along branches that bloom
// before their leaves. Touches facing the light, at the upper left, are the palest.
function petalMass(plant,n){
 if(n<bloomAt||n>=formAt)return '';
 const open=fraction(n,bloomAt,52),marks=[];
 const cloud=(x,y,wide,count,seed)=>{
  for(let i=0;i<count;i++){
   const a=chance(i*2.9+seed,plant.index+4),c=chance(i*7.1+seed*3,plant.index+6),d=chance(i*4.3+seed*7,plant.index+8),turn=2*Math.PI*(i*.618%1),out=wide*(.35+.75*Math.sqrt(c));
   const px=Math.cos(turn)*out,py=Math.sin(turn)*out*.86;
   marks.push(dab(x+px,y+py,3+3*a,1.9+1.9*d,turn*57.3+70*(a-.5),toneOf(petalTones,plant,px+py<-wide*.25?2:px+py>wide*.45?0:1),near(.72+.24*c)));
  }
 };
 if(plant.bare)branches(plant).forEach(([points],b)=>{
  const sites=b?[.34,.52,.70,.88,1]:[.50,.62,.74,.86,1];
  sites.forEach((t,i)=>{const [x,y]=pointOn(points,t);cloud(x+(chance(i,b+plant.index)-.5)*9,y-3,8+7*chance(b+3,i+plant.index),Math.round(11*open),b*17+i*5)});
 });
 heads(plant).slice(0,plant.leaf==='arching'?12:7).forEach(([x,y,tilt,scale],h)=>{
  const size=plant.diameter*scale,lift=['arbutus','akebia'].includes(plant.key)?-.3:.31;
  cloud(x+Math.sin(tilt*Math.PI/180)*size*.16,y-size*lift,size*(plant.bare?.46:.37),Math.round((plant.leaf==='arching'?6:size>60?14:9)*open),h*23+90);
 });
 return `<g class="garden-petals">${marks.join('')}</g>`;
}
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
function foliageBlades(plant,n){
 const grown=fraction(n,15,34);
 if(plant.leaf==='rosette'){
  const s=n<15?.62:.76+.24*grown;
  const all=[[-34,76],[42,70],[-68,88],[74,82],[6,50]];
  return all.slice(0,n<15?3:3+Math.round(2*grown)).map(([angle,size])=>leafAt(plant.index,140+angle*.06,213,plant.index%2?-angle:angle,size*s*(plant.key==='violet'?.94:1)));
 }
 const base=leafSize[plant.key]||50,leaves=[];
 branches(plant).forEach(([points],b)=>{
  const main=b===0,places=plant.leaf==='slim'?[.2,.36,.52,.68,.84]:plant.leaf==='vine'?(main?[.2,.42,.6,.78,.96]:[.6]):plant.leaf==='herb'?(main?[.16,.36,.55,.76]:[.55]):plant.leaf==='arching'?[.3,.46,.62,.78,.96]:plant.leaf==='cane'?[.3,.56,.82]:main?[.56,.8]:b===3?[.55,.97]:[.4,.68,.97];
  const pairs=paired.has(plant.key),tuft=gathered.has(plant.key);
  const sites=tuft?[.8,.84,.88,.92,.97].map(t=>t*reach(plant,b,n)):pairs?places.filter((_,i)=>i%2===(places.length>4?0:b%2)||places.length<3):[...places];
  const length=reach(plant,b,n);
  // A shoot that is still growing always ends in a young leaf.
  if(!tuft&&(length<.94||!b&&plant.leaf==='tree'&&n<35))sites.push(near(length-.01));
  sites.forEach((t,i)=>{
   if(t>length&&!tuft)return;
   const [x,y,direction]=pointOn(points,t),tip=!tuft&&(t>.95||t===near(length-.01));
   const spread=plant.leaf==='slim'?26:plant.leaf==='herb'?52:plant.leaf==='vine'?58:48;
   const stalk=size=>plant.leaf==='slim'?0:size*(plant.leaf==='vine'?.2:plant.leaf==='herb'?.07:.12);
   for(const side of pairs&&!tip?[1,-1]:[(i+b)%2?1:-1]){
    // A shoot ends in one leaf that carries its line on; leaves at the tip of an azalea open like a fan.
    const angle=tuft?direction+[-80,76,-44,48,-7][i]:tip?direction+side*6:leafAngle(direction,side,spread,y);
    // Old leaves near the soil are the largest; each younger leaf above is smaller.
    const age=(tuft?.86:1)*(.5+.78*fraction(y,58,188));
    const full=fraction(n,26,42);
    if(full>0&&plant.leaf!=='slim'&&!tip){
     const c=chance(x+i,y+b);
     // The next leaf sits across from this one, a little further down the branch.
     const [fx,fy,along]=pointOn(points,Math.max(.12,t-.07-.05*c)),size=base*full*(.60+.30*c)*(.55+.62*fraction(y,58,188));
     leaves.push([fy+3,leafAt(plant.index,fx,fy,leafAngle(along,-side,spread*(.82+.3*c),fy),size,stalk(size))]);
    }
    const size=(1+.12*full)*(plant.leaf==='slim'?48:base*1.08)*age*(tip&&t<.95?.8:pairs&&side<0?.84:1)*(.78+.22*grown);
    leaves.push([y,leafAt(plant.index,x+side*.01,y,angle,size,tip||tuft?0:stalk(size),tip)]);
   }
  });
 });
 return leaves.sort((a,b)=>a[0]-b[0]).map(([,leaf])=>leaf);
}
function foliage(plant,n){
 // Seed leaves stay below the first true leaves.
 if(n<15&&plant.leaf!=='rosette'){
  const pair=sprout(plant,n);
  return `<g class="garden-foliage">${pair.join('')}</g>`;
 }
 return `<g class="garden-foliage">${foliageBlades(plant,n).filter((_,i)=>n<15||i%4!==1).join('')}</g>`;
}
// Every fourth leaf grows behind the stems, paler with distance.
function farFoliage(plant,n){
 return `<g class="garden-far" opacity=".68">${foliageBlades(plant,n).filter((_,i)=>i%4===1).join('')}</g>`;
}
function woodwork(plant,n){
 if(plant.leaf==='rosette'&&n<35)return '';
 const stake=plant.leaf==='vine'?limb((plant.index%2?[[129,218],[129.5,130],[130,36]]:[[151,218],[150.5,130],[150,36]]),2.2,1.9,{woody:true}):'';
 return stake+branches(plant).map(([points,from,to],i)=>limb(points,from,to,plant.leaf==='rosette'?null:plant,reach(plant,i,n))).join('');
}
// Where flowers and fruit sit: [x, y, tilt, scale, order].
function heads(plant){
 const list=[],add=(b,t,scale)=>{const [x,y,direction]=pointOn(branches(plant)[b][0],t);list.push([near(x),near(y),near(Math.max(-42,Math.min(42,direction*.6))),scale])};
 const large=plant.diameter>98?.94:1.12;
 if(plant.leaf==='rosette'||plant.leaf==='herb'){add(0,1,.96*large);add(1,1,.70);add(2,1,.58);if(plant.leaf==='herb'){add(1,.62,.42);add(0,.72,.40)}}
 else if(plant.leaf==='slim'){add(0,1,.84);add(1,1,.70);add(2,1,.60);add(0,.80,.44)}
 else if(plant.leaf==='vine'){add(0,.98,.56);add(1,.98,.52);add(2,.98,.5)}
 else if(plant.leaf==='arching'){for(const t of [1,.82,.64,.46])for(let b=0;b<3;b++)add(b,t,.36-.03*(b%2))}
 else if(plant.leaf==='cane'){
  add(0,1,.86*large);add(1,1,.70*large);add(2,1,.60*large);
  if(plant.crowded)for(const [b,t] of [[0,.7],[2,.62]])add(b,t,.42);
 }else{
  add(0,1,plant.crowded?.62:.76);add(1,1,plant.crowded?.56:.66);add(2,1,plant.crowded?.54:.60);if(!plant.crowded){add(3,1,.46);add(1,.58,.40)}if(plant.bare){add(1,.46,.34);add(2,.72,.40);add(0,.60,.36);add(3,.56,.36);add(0,.84,.42);add(1,.78,.40)}
  if(plant.crowded)for(const [b,t] of [[3,1],[0,.74],[1,.5],[2,.52]])add(b,t,.4);
  
 }
 return list;
}

function blossom(plant,n,hanging,tint=.3,view=0){
 const opening=n<bloomAt?0:.4+.6*fraction(n,bloomAt,51);
 const bud=39+19*fraction(n,35,bloomAt);
 const size=plant.diameter*(.44+.56*opening)*(view>2?1.12:1);
 const top=hanging?-size*(plant.key==='arbutus'?.24:.12):-size*(view>2?.9:.81);
 const closed=opening<1&&!hanging?`<g opacity="${1-opening}" >${tile('buds',plant.index,-bud/2,-bud,bud)}</g>`:'';
 const open=opening>0?`<g opacity="${Math.min(1,opening*1.6)}" transform="scale(${.6+.4*opening} 1)">${view?tile('species-'+plant.index,5+view,-size/2,top,size):tinted('flowers',plant.index,-size/2,top,size,tint)}</g>`:'';
 return `<g class="garden-blossom">${closed}${open}</g>`;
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
 if(!plant.fruit)return heads(plant).slice(0,plant.leaf==='arching'?10:plant.crowded?6:5).map(([x,y,tilt,scale])=>`<g style="${breeze(x,y,4.5)}" transform="translate(${x} ${y}) rotate(${tilt})">${harvest(plant,n,Math.min(1,scale*(plant.leaf==='arching'?1.2:1.12)))}</g>`).join('');
 const spots=plant.leaf==='vine'?[[1,.8,.62],[2,.8,.66],[0,.56,.5]]:plant.leaf==='cane'?[[1,.86,.56],[2,.86,.6],[0,.8,.54]]:[[1,.8,.64],[2,.76,.58],[0,.84,.5]];
 return spots.map(([b,t,scale])=>{const [x,y]=pointOn(branches(plant)[b][0],t);return `<g style="${breeze(x,y,4.5)}" transform="translate(${near(x)} ${near(y)})">${harvest(plant,n,scale)}</g>`}).join('');
}
function flowers(plant,n){
 const nodding=['arbutus','akebia'].includes(plant.key);
 const all=heads(plant),gap=all.length>12?.5:all.length>6?.8:1.8;
 return all.map(([x,y,tilt,scale],i)=>{
  const opened=all.length<4&&i===2?Math.min(n,50):n;
  const later=n<bloomAt?n:Math.max(bloomAt,opened-i*gap),hanging=nodding&&n>=bloomAt;
  // Flowers of one plant open in turn, so full bloom keeps growing richer.
  // Seen from a slightly different side each time, as in a study from life.
  const turn=hanging?0:near(tilt+(chance(i,plant.index)-.5)*22),flat=i%4===3?.86:1,flip=!hanging&&i%2?-1:1;
  // One bloom faces us; its companions are half open, tilted, in profile or simply different.
  const view=i?[4,2,3,1][(i-1+plant.index)%4]:0;
  return `<g class="garden-head" style="${breeze(x,y,4.5)}" transform="translate(${x} ${y}) rotate(${turn}) scale(${near(scale*100*flip)/100} ${near(scale*(hanging||n<bloomAt?1:flat)*100)/100})">${blossom(plant,later,hanging,.05+.85*chance(i*3.1+plant.index,7),view)}</g>`;
 }).reverse().join('');
}
function shoot(plant,n){
 if(n<5)return seedling(plant,n);
 if(n<15)return (plant.leaf==='rosette'?'':limb(sproutStem(plant),4.8,2))+foliage(plant,n);
 const bearing=n>=formAt,leafless=plant.bare&&n>=35&&!bearing;
 const leaves=leafless?'':foliage(plant,n);
 // Basal leaves stand in front of their flower stalks; other leaves cover the wood.
 return (leafless?'':foliageMass(plant,n)+farFoliage(plant,n))+woodwork(plant,n)+leaves+(n<35?'':bearing?harvests(plant,n):petalMass(plant,n)+flowers(plant,n));
}

function wateringPot(size){
 return `<image href="/static/garden/watering-pot.webp?v=${artVersion}" width="${size}" height="${size}" preserveAspectRatio="xMidYMid meet"/>`;
}
function wateringCan(){
 // Crop just the can from the existing watercolor. The plant remains a separate layer.
 // Loose, uneven drops leave the rose together, then gravity stretches their paths.
 // The soil sits at the same place for every plant size.
 const spread=(i,step)=>i*step%1;
 const drops=Array.from({length:22},(_,i)=>{
  const lane=spread(i,.618),t=(i+.5)/22,size=near(4+3.2*spread(i,.383)),reach=54+22*spread(i,.271),rise=-7+13*lane,drop=70-rise;
  const x=-reach*t,y=drop*(.25*t+.75*t*t),lean=near(Math.atan2(reach,drop*(.25+1.5*t))*180/Math.PI);
  return `<g transform="translate(0 ${near(rise)})"><g class="water-drop" style="--reach:${-near(reach)}px;--drop-fall:${near(drop)}px;animation-delay:-${near(t*7)/10}s" transform="translate(${near(x)} ${near(y)})"><g transform="rotate(${lean}) scale(.8 ${near(1.05+.5*t)})">${tile('kernels',30,-size/2,-size/2,size)}</g></g></g>`;
 }).join('');
 return `<svg class="garden-water-can" viewBox="0 0 300 180" aria-hidden="true">
  <g transform="translate(182 62)">
   <g class="water-spout"><svg x="-5.5" y="-54" width="79.5" height="70" viewBox="166 12 175 154" overflow="hidden">${wateringPot(400)}</svg></g>
   <g class="water-fall">${drops}</g>
  </g>
 </svg>`;
}
// The pots a member can choose for the growing plant, in the order of greenhouse-look.json. Every cell
// holds the pot at the same place as the growth sheet, whose own striped pot is the usual one.
const potDesigns=['stripe','terracotta','sage','sky','pink','dots','flowers','leaves'];
function growingPot(pot,x,y,size){
 const design=potDesigns.indexOf(pot);
 return design>0?tile('greenhouse-pot-designs',design,x,y,size):tile('growth',0,x,y,size);
}
// A plant that waits for its new seed is one painting with the usual pot in it; a chosen pot covers that one.
const wateredPot=pot=>potDesigns.indexOf(pot)>0?growingPot(pot,13.5,125.8,180):'';
// Another choice changes the pot alone, so the plant and its motion stay as they are.
function repot(host,pot){
 for(const layer of host.querySelectorAll('.garden-pot'))layer.innerHTML='watering' in layer.dataset?wateredPot(pot):growingPot(pot,75,188.5,130);
}
function gardenPlant(stage,n=0,cycle=0,identity='',scope='',wilt=0,order,currentCycle=false,pot=''){
 // Keep collection specimens at full ripeness; current views prepare a fresh pot.
 if(currentCycle&&n>=ripeAt)return whenPainted(`<svg class="garden-watercolor" viewBox="0 0 280 280" xmlns="http://www.w3.org/2000/svg" aria-hidden="true"><g class="garden-watering-pot">${wateringPot(280)}</g><g class="garden-pot" data-watering>${wateredPot(pot)}</g></svg>`);
 const plant=gardenVariety(identity,cycle,order);
 const scale=n<5 ? .70:n<15 ? .54+.45*fraction(n,5,14):n<35 ? .65+.35*fraction(n,15,34):1;
 const droop=stage>0?Math.min(2,Math.max(0,Number(wilt)||0)):0;
 const lean=droop?`rotate(${6*droop}) scale(1 ${1-.13*droop})`:'';
 const top=n<5?127:n<15?Math.floor(205-scale*145):n<35?Math.max(0,Math.floor(205-scale*205)):0;
 return whenPainted(`<svg class="garden-watercolor" style="--garden-top:${top}px" viewBox="0 ${top} 280 ${288-top}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <g class="garden-ground">${tile('growth',1,14,79,246)}</g>
  <g class="garden-pot">${growingPot(pot,75,188.5,130)}</g>
  <g class="garden-crown" style="transform-origin:140px ${215-top}px"><g transform="translate(140 215) ${lean} scale(${scale}) translate(-140 -215)" style="filter:saturate(${1-.34*droop})">${shoot(plant,n)}</g></g>
 </svg>`);
}
return Object.freeze({speciesCount:species.length, growth:gardenGrowth, gain:gardenGain, plant:gardenPlant, repot, potSheet:`/static/garden/greenhouse-pot-designs.webp?v=${artVersion}`, variety:gardenVariety, meter:gardenMeter, wateringCan, ready:paintingsReady, common:['growth','leaves'].map(sheet=>`/static/garden/${sheet}.webp?v=${artVersion}`).join(' '),
 seed:plant=>`<svg viewBox="0 0 30 30" aria-hidden="true">${tile('kernels',plant.index,0,0,30)}</svg>`});
})();
