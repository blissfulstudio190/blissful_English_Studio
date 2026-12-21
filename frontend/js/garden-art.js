// Pure, deterministic artwork shared by the student and teacher learning views.
const StudioGardenArt = (() => {
const bloomAt=43, formAt=60, ripeAt=90;
const leafColumns=[0,1,2,0,1];
// Keep the stored growth thresholds and species paths intact. Each next milestone
// has its own label, illustration and five-leaf interval.
function gardenGoal(n,dry){
 if(n<5)return ['Until it sprouts','sprout',0,5];
 if(n<15)return ['Until it grows','leaves',5,15];
 if(n<35)return ['Until it buds','bud',15,35];
 if(n<bloomAt)return ['Until it blooms','blossom',35,bloomAt];
 if(n<ripeAt){
  if(!dry&&n<formAt)return ['Until it fruits','fruit',bloomAt,formAt];
  return ['Until it seeds','seed',dry?bloomAt:formAt,ripeAt];
 }
 return ['Until a seed is buried','buried',ripeAt,100];
}

function gardenGrowth(level,points,masterCount=0,lockedLevel=null,identity='',order){
 const n=Math.max(0,Math.min(99,Math.floor(Number(points)||0)));
 const stage=n<5?0:n<15?1:n<35?2:n<formAt?3:4;
 const cycle=Number.isSafeInteger(masterCount)&&masterCount>0?masterCount:0;
 const master=cycle>0&&stage===0;
 const plant=gardenVariety(identity,cycle,order),dry=!plant.fruit;
 const [goal,target,start,end]=gardenGoal(n,dry);
 const marker=target==='blossom'?'petal':target==='fruit'?'fruit-forming':target==='seed'&&plant.fruit?'fruit-ripening':'leaf';
 const bloomed=n>=bloomAt;
 const progress=Math.min(1,(n-start)/(end-start));
 const leaves=leafColumns.map((_,i)=>Math.max(0,Math.min(1,progress*leafColumns.length-i)));
 const phase=n>=ripeAt?'Preparing the soil':stage===0?(master?'New seed':'Seed'):stage===1?'Sprout':stage===2?'Leaves':
   !bloomed?'Buds':n<51?'In bloom':n<formAt?'Full bloom':dry?'Developing seeds':
   n<70?'Young fruit':n<80?'Growing fruit':'Ripening fruit';
 return {level,stage,n,progress,phase,goal,master,lockedLevel,cycle,plant,bloomed,target,marker,leaves};
}

// One transparent 3 × 2 watercolor sheet. Each square is 30 units wide.
// Center the first row in the shorter leaf viewport, keeping the vein aligned
// when a partially earned leaf reveals the same painting from left to right.
function meterTile(column,secondRow=false){
 return `<image href="/static/garden/meter.webp" width="90" height="60" x="${-30*column}" y="${secondRow?-30:-2}"/>`;
}
function leafTint(plant){
 return `hue-rotate(${(plant.index*17)%33-5}deg) saturate(${.67+(plant.index%5)*.035})`;
}
// The goal uses the same watercolor parts as the current plant; buds and
// open blooms are deliberately different pictures. The five leaves are unchanged.
function goalArtwork(target,plant){
 if(target==='sprout'||target==='leaves'){
  const young=target==='sprout';
  const view=young?'72 62 136 158':'32 58 216 164';
  return `<svg width="30" height="30" viewBox="${view}">${shoot(plant,young?5:34)}</svg>`;
 }
 if(target==='bud')return tile('flowers',30+plant.bud,0,0,30);
 if(target==='blossom')return tile('flowers',plant.index,0,0,30);
 if(target==='fruit')return fruitStudy(plant,30,0,15,15);
 if(target==='seed')return meterTile(2,true);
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
// Share one fill mechanism; only the marker artwork changes for the current goal.
function progressMarker(marker,plant,i){
 if(marker==='petal')return `<image href="/static/garden/petal.webp" x="2" y="0" width="26" height="26" preserveAspectRatio="xMidYMid meet"/>`;
 if(marker==='fruit-forming')return formingFruitMarker(plant,i);
 if(marker==='fruit-ripening')return ripeningFruitMarker(plant,i);
 return meterTile(leafColumns[i]);
}
function gardenMeter({leaves,target,marker,plant}){
 const row=leaves.map((fill,i)=>{
  const art=progressMarker(marker,plant,i);
  const wash=fill<1?`<g class="garden-leaf-wash">${art}</g>`:'';
  const color=fill===1?art:fill===0?'':`<svg width="${fill*30}" height="26" overflow="hidden">${art}</svg>`;
  const tint=marker==='leaf'?` style="filter:${leafTint(plant)}"`:'';
  return `<svg viewBox="0 0 30 26" data-garden-marker="${marker}" data-garden-step="${i+1}"${tint} aria-hidden="true" overflow="hidden">${wash}${color}</svg>`;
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
 ['akebia','Chocolate Vine','Talent','으름꽃','재능',true,3,80,76], // 26
 ['cherry','Cherry Blossom','Inner beauty','벚꽃','정신의 아름다움',true,0,87,88], // 31
 ['cornel','Japanese Cornel','Constancy','산수유꽃','불변',true,2,79,72], // 31
 ['plum','Plum Blossom','Purity of heart','매화','깨끗한 마음',true,4,78,81], // 27
 ['pomegranate','Pomegranate Blossom','Mature elegance','석류꽃','원숙한 아름다움',true,4,94,76], // 8
 ['yuzu','Yuzu Blossom','Good news','유자꽃','기쁜 소식',true,1,85,80], // 2
 ['rose','Rugosa Rose','Gentleness','해당화','온화',true,0,93,70], // 24
 ['pear','Pear Blossom','Comfort','서양배꽃','위로',true,1,83,78],
 ['lemon','Lemon Blossom','Fidelity in love','레몬꽃','변치 않는 사랑',true,1,85,83],
 ['olive','Olive','Peace','올리브꽃','평화',true,1,77,68],
 ['arbutus','Strawberry Tree','Esteem and love','딸기나무꽃','존중과 사랑',true,0,82,71],
 // Dry seed heads and capsules have their own post-bloom path.
 ['dandelion','Dandelion','Wishes','민들레','소원',false,2,90,95],
 ['sunflower','Dwarf Sunflower','Adoration','키 작은 해바라기','깊은 애정',false,2,104,92],
 ['daisy','Daisy','Innocence','데이지','순수',false,1,87,56],
 ['poppy','Red Poppy','Consolation','붉은 개양귀비','위로',false,4,87,56],
 ['violet','Blue Violet','Faithfulness','푸른 제비꽃','한결같은 마음',false,3,78,56],
 ['zinnia','Zinnia','Thoughts of absent friends','백일홍','멀리 있는 친구를 향한 그리움',false,0,93,61],
 ['flax','Flax','I feel your kindness','아마꽃','당신의 친절을 느껴요',false,5,78,54],
 ['pansy','Pansy','Thoughts','팬지','생각',false,3,86,56],
 // Studio themes for the second palette, presented in English and Korean.
 ['garden-rose','Rose','Love','장미','사랑',true,4,94,66],
 ['azalea','Korean Azalea','The joy of love','진달래','사랑의 기쁨',false,0,86,52],
 ['hibiscus','Rose of Sharon','Perseverance','무궁화','끈기',false,0,93,60],
 ['magnolia','Magnolia','Dignity','목련','고귀함',false,1,99,61],
 ['lilac','Lilac','First love','라일락','첫사랑',false,3,95,67],
 ['hydrangea','Hydrangea','A sincere heart','수국','진심',false,5,103,85],
 ['peony','Peony','Shyness','작약','수줍음',false,0,102,63],
 ['forsythia','Forsythia','Hope','개나리','희망',false,2,84,49],
 ['royal-azalea','Royal Azalea','The joy of love','철쭉','사랑의 기쁨',false,0,90,52],
 ['pasque','Korean Pasque Flower','Memories','할미꽃','추억',false,3,82,89],
 ['balsam','Garden Balsam','A gentle touch','봉숭아','다정한 손길',false,0,79,61]
].map(([key,name,meaning,ko,koMeaning,fruit,bud,diameter,harvest])=>({key,name,meaning,ko,koMeaning,fruit,bud,diameter,harvest}));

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
const sheets={growth:[3,3],flowers:[6,6],fruit:[4,3],seeds:[6,3]};
function tile(sheet,index,x,y,size){
 const [cols,rows]=sheets[sheet];
 return `<svg x="${x}" y="${y}" width="${size}" height="${size}" viewBox="0 0 1 1" overflow="hidden"><image x="${-(index%cols)}" y="${-Math.floor(index/cols)}" width="${cols}" height="${rows}" href="/static/garden/${sheet}.webp"/></svg>`;
}
const stem=d=>`<path d="${d}" fill="none" stroke="#88934e" stroke-width="3.6" stroke-linecap="round"/>`;
const fraction=(n,start,end)=>Math.min(1,Math.max(0,(n-start)/(end-start)));

// Vary the natural washes independently of the flowers and fruit.
function foliage(plant,n,hanging){
 const sprout=n<15,basal=['dandelion','pasque'].includes(plant.key);
 const shape=sprout?4+plant.index%4:plant.key==='dandelion'?2:['violet','pansy','lilac'].includes(plant.key)?3:
  ['olive','flax','balsam','pasque'].includes(plant.key)?8:4+plant.index%4;
 function leaf(x,y,side,angle,size){
  const origin=shape===2?-.36:shape===3?-.51:-.08;
  return `<g transform="translate(${x} ${y}) scale(${side} 1) rotate(${angle})">${tile('growth',shape,size*origin,-size*.95,size)}</g>`;
 }
 let leaves;
 if(sprout){
  leaves=leaf(140,132,-1,5,55)+leaf(140,132,1,-6,63);
 }else if(basal){
  const a=shape===2?0:27;
  leaves=leaf(140,213,-1,34-a,86)+leaf(140,213,1,44-a,83)+
    leaf(140,213,1,4-a,92)+leaf(140,213,-1,-1-a,77);
 }else if(shape===3){
  leaves=leaf(142,184,-1,54,53)+leaf(144,178,1,64,51)+leaf(137,141,-1,46,52)+leaf(137,136,1,39,52);
 }else{
  const angle=plant.index%5*3;
  leaves=leaf(143,180,-1,32+angle,77)+leaf(143,182,1,19+angle,67)+
    leaf(137,139,-1,4+angle,59)+(hanging?leaf(139,69,-1,26,60):leaf(138,130,1,17+angle,69));
 }
 return `<g class="garden-foliage" style="filter:${leafTint(plant)}">${leaves}</g>`;
}

function blossom(plant,n,hanging){
 const opening=fraction(n,bloomAt-1,51);
 const bud=39+19*fraction(n,35,bloomAt);
 const size=plant.diameter*(.44+.56*opening);
 const closed=opening<1?`<g opacity="${1-opening}" transform="rotate(${hanging?174:0})">${tile('flowers',30+plant.bud,-bud/2,-bud,bud)}</g>`:'';
 const open=opening>0?`<g opacity="${Math.min(1,opening*1.6)}" transform="scale(${.6+.4*opening} 1)">${tile('flowers',plant.index,-size/2,hanging?-size*(plant.key==='arbutus' ? .24 : .12):-size*.81,size)}</g>`:'';
 return `<g class="garden-blossom">${closed}${open}</g>`;
}

// Geometry and pigment change together. Only the attached head ripens.
function harvestPigment(progress){
 return `grayscale(${1-progress}) sepia(${1-progress}) hue-rotate(${48*(1-progress)}deg) saturate(${2-progress}) brightness(${1.22-.22*progress})`;
}
function harvestCell({index,fruit}){
 return fruit?(index===19?11:index):index-(index<19?11:12);
}
function harvest(plant,n){
 const progress=fraction(n,formAt,ripeAt);
 const size=(.59+.41*progress)*plant.harvest;
 const pigment=harvestPigment(progress);
 const {fruit}=plant;
 const cell=harvestCell(plant);
 const anchor=fruit ? .5 : ({7:.22,8:.36,11:.28,14:.2,16:.28,17:.28}[cell]??.5);
 const art=tile(fruit?'fruit':'seeds',cell,-size*anchor,fruit?-3:-size*.94,size);
 return `<g class="garden-${fruit?'fruit':'seeds'}" style="filter:${pigment}">${art}</g>`;
}
function shoot(plant,n){
 if(n<5)return tile('growth',1,120,178,40);
 if(n<15)return stem('M140 215 C126 179 154 154 140 132')+foliage(plant,n);
 const bearing=n>=formAt;
 const hanging=n>=35&&(bearing?plant.fruit:['pasque','arbutus'].includes(plant.key));
 // Both ends of a stalk meet the artwork, including downward-facing buds.
 const side=plant.key==='balsam';
 const tip=hanging?[187,44]:side?[169,99]:[145,88];
 const path=(hanging?'C121 60 162 15':side?'Q146 100':'Q140 104')+' '+tip.join(' ');
 const stalk=stem('M140 215 C158 176 124 163 138 124 '+(n>=35?path:''));
 const leaves=foliage(plant,n,hanging);
 if(n<35)return stalk+leaves;
 const head=bearing?harvest(plant,n):blossom(plant,n,hanging);
 return stalk+leaves+`<g transform="translate(${tip.join(' ')})">${head}</g>`;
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
 const scale=n<5?1:n<15 ? .54+.45*fraction(n,5,14):n<35 ? .65+.35*fraction(n,15,34):1;
 const droop=stage>0?Math.min(2,Math.max(0,Number(wilt)||0)):0;
 const lean=droop?`rotate(${6*droop}) scale(1 ${1-.13*droop})`:'';
 const top=n<5?150:n<15?Math.floor(205-scale*145):n<35?Math.floor(205-scale*155):0;
 return `<svg class="garden-watercolor" viewBox="0 ${top} 280 ${288-top}" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <g class="garden-pot">${tile('growth',0,93,195,94)}</g>
  <g class="garden-crown" style="transform-origin:140px ${215-top}px"><g transform="translate(140 215) ${lean} scale(${scale}) translate(-140 -215)" style="filter:saturate(${1-.34*droop})">${shoot(plant,n)}</g></g>
 </svg>`;
}
return Object.freeze({growth:gardenGrowth, plant:gardenPlant, variety:gardenVariety, meter:gardenMeter, wateringCan});
})();
