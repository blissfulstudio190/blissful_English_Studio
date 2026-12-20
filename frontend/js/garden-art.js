// Pure, deterministic artwork shared by the student and teacher learning views.
const StudioGardenArt = (() => {
const bloomAt=43, formAt=60, ripeAt=90;
const leafColumns=[0,1,2,0,1];
const targetColumns={blossom:0,fruit:1,seed:2};

// Each interval starts with five pale leaves. The final interval stays full.
function gardenGoal(n,dry){
 if(n<bloomAt)return ['Until it blooms','blossom',0,bloomAt];
 const target=dry?'seed':'fruit';
 if(n<formAt)return [dry?'Until seeds form':'Until fruit forms',target,bloomAt,formAt];
 if(n<ripeAt)return [dry?'Until seeds ripen':'Until it ripens',target,formAt,ripeAt];
 return [dry?'Seeds are ready':'The fruit is ripe',target,formAt,ripeAt];
}

function gardenGrowth(level,points,masterCount=0,lockedLevel=null,identity=''){
 const n=Math.max(0,Math.min(99,Math.floor(Number(points)||0)));
 const stage=n<5?0:n<15?1:n<35?2:n<formAt?3:4;
 const cycle=Number.isSafeInteger(masterCount)&&masterCount>0?masterCount:0;
 const master=cycle>0&&stage===0;
 const plant=gardenVariety(identity,cycle),dry=!plant.fruit;
 const [goal,target,start,end]=gardenGoal(n,dry);
 const bloomed=target!=='blossom';
 const progress=Math.min(1,(n-start)/(end-start));
 const leaves=leafColumns.map((_,i)=>Math.max(0,Math.min(1,progress*leafColumns.length-i)));
 const phase=stage===0?(master?'New seed':'Seed'):stage===1?'Sprout':stage===2?'Leaves':
   !bloomed?'Buds':n<51?'In bloom':n<formAt?'Full bloom':dry?(n<ripeAt?'Developing seeds':'Mature seeds'):
   n<70?'Young fruit':n<80?'Growing fruit':n<ripeAt?'Ripening fruit':'Ripe fruit';
 return {level,stage,n,progress,phase,goal,master,lockedLevel,cycle,plant,bloomed,target,leaves};
}

// One transparent 3 × 2 watercolor sheet. Each square is 30 units wide.
// Center the first row in the shorter leaf viewport, keeping the vein aligned
// when a partially earned leaf reveals the same painting from left to right.
function meterTile(column,secondRow=false){
 return `<image href="/static/garden/meter.webp" width="90" height="60" x="${-30*column}" y="${secondRow?-30:-2}"/>`;
}
function leafMeter({leaves,target}){
 const row=leaves.map((fill,i)=>{
  const leaf=meterTile(leafColumns[i]);
  const wash=fill<1?`<g class="garden-leaf-wash">${leaf}</g>`:'';
  const color=fill===1?leaf:fill===0?'':`<svg width="${fill*30}" height="26" overflow="hidden">${leaf}</svg>`;
  return `<svg viewBox="0 0 30 26" aria-hidden="true" overflow="hidden">${wash}${color}</svg>`;
 }).join('');
 return row+`<svg viewBox="0 0 30 30" aria-hidden="true" overflow="hidden">${meterTile(targetColumns[target],true)}</svg>`;
}

// English equivalents of Korean flower meanings in the National Institute of
// Horticultural and Herbal Science's flower dictionary (page index in comments).
// https://nihhs.go.kr/usr/persnal/Flower_library.do
// The remaining meanings follow Kate Greenaway, Language of Flowers,
// https://www.gutenberg.org/ebooks/31591, except the wish on a dandelion
// (https://folklore.usc.edu/dandelions/). Meanings vary by tradition.
// The order is part of the saved cycle mapping. Keep the v1 wheel stable.
const species=[
 //                         English name, meaning, Korean name, meaning, fruit or dry seed
 ['akebia','Chocolate Vine','Talent','으름꽃','재능',true], // 26
 ['cherry','Cherry Blossom','Inner beauty','벚꽃','정신의 아름다움',true], // 31
 ['cornel','Japanese Cornel','Constancy','산수유꽃','불변',true], // 31
 ['plum','Plum Blossom','Purity of heart','매화','깨끗한 마음',true], // 27
 ['pomegranate','Pomegranate Blossom','Mature elegance','석류꽃','원숙한 아름다움',true], // 8
 ['yuzu','Yuzu Blossom','Good news','유자꽃','기쁜 소식',true], // 2
 ['rose','Rugosa Rose','Gentleness','해당화','온화',true], // 24
 ['pear','Pear Blossom','Comfort','서양배꽃','위로',true],
 ['lemon','Lemon Blossom','Fidelity in love','레몬꽃','변치 않는 사랑',true],
 ['olive','Olive','Peace','올리브꽃','평화',true],
 ['arbutus','Strawberry Tree','Esteem and love','딸기나무꽃','존중과 사랑',true],
 // Dry seed heads and capsules have their own post-bloom path.
 ['dandelion','Dandelion','Wishes','민들레','소원',false],
 ['sunflower','Dwarf Sunflower','Adoration','키 작은 해바라기','깊은 애정',false],
 ['daisy','Daisy','Innocence','데이지','순수',false],
 ['poppy','Red Poppy','Consolation','붉은 개양귀비','위로',false],
 ['violet','Blue Violet','Faithfulness','푸른 제비꽃','한결같은 마음',false],
 ['zinnia','Zinnia','Thoughts of absent friends','백일홍','멀리 있는 친구를 향한 그리움',false],
 ['flax','Flax','I feel your kindness','아마꽃','당신의 친절을 느껴요',false],
 ['pansy','Pansy','Thoughts','팬지','생각',false]
].map(([key,name,meaning,ko,koMeaning,fruit])=>({key,name,meaning,ko,koMeaning,fruit}));

function gardenVariety(identity='',cycle=0){
 let h=typeof identity==="number"?identity:2166136261;
 if(typeof identity!=="number")for(const ch of String(identity)){h^=ch.codePointAt(0);h=Math.imul(h,16777619)}
 const pick=(salt,count)=>{let v=(h^salt)>>>0;v=Math.imul(v^(v>>>16),0x7feb352d);v=Math.imul(v^(v>>>15),0x846ca68b);return ((v^(v>>>16))>>>0)%count};
 // A nonzero stride visits every species exactly once before repeating (19 is prime).
 // Reopen on another device with the same owner + completion count. No local saves.
 const first=pick(0x125adf,species.length),stride=1+pick(0x7391ac,species.length-1);
 const index=(first+cycle*stride)%species.length;
 return {...species[index]};
}

// The unmarked pot stays still. Both windows reference one cached watercolor,
// with a one-unit overlap at the stem so a fractional zoom can't open a gap.
function gardenPlant(stage,n=0,cycle=0,identity='',scope='',wilt=0){
 const plant=gardenVariety(identity,cycle);
 const asset=n<bloomAt?['seed','sprout','leaves','bud'][stage]:
  plant.key+(n<formAt?'-bloom':'-ripe');
 const src=`/static/garden/${asset}.webp`;
 const grow=(start,end,initial)=>initial+(1-initial)*Math.min(1,(n-start)/(end-start));
 const scale=n<5?1:n<15?grow(5,14,.65):n<35?grow(15,34,.40):
  n<bloomAt?grow(35,bloomAt-1,.9):n<formAt?grow(bloomAt,51,.79):grow(formAt,ripeAt,.71);
 const droop=stage>0?Math.min(2,Math.max(0,Number(wilt)||0)):0;
 const saturation=(n<formAt?1:grow(formAt,ripeAt,.36))*(1-.34*droop);
 const lean=droop?'rotate('+6*droop+') scale(1 '+(1-.13*droop)+') ':'';
 const layer=(y,h)=>`<svg y="${y}" width="280" height="${h}" viewBox="0 ${y} 280 ${h}" overflow="hidden"><image width="280" height="280" href="${src}"/></svg>`;
 return `<svg class="garden-watercolor" viewBox="-8 -8 296 296" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <g class="garden-crown"><g transform="translate(140 215) ${lean}scale(${scale.toFixed(3)}) translate(-140 -215)" style="filter:saturate(${saturation.toFixed(3)})">${layer(0,216)}</g></g>
  <g class="garden-pot">${layer(215,65)}</g>
 </svg>`;
}
return Object.freeze({growth:gardenGrowth, plant:gardenPlant, variety:gardenVariety, meter:leafMeter});
})();
