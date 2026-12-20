// Pure, deterministic artwork shared by the student and teacher learning views.
const StudioGardenArt = (() => {
function gardenGrowth(level,points,masterCount=0,lockedLevel=null,identity=''){
 const n=Math.max(0,Math.min(99,Math.floor(Number(points)||0)));
 const stage=n<5?0:n<15?1:n<35?2:n<60?3:4;
 const cycle=Number.isSafeInteger(masterCount)&&masterCount>0?masterCount:0;
 const master=cycle>0&&stage===0;
 const plant=gardenVariety(identity,cycle),dry=!plant.fruit;
 // Boundaries follow the server's growth milestones, including level locks.
 const [goal,start,end]=n<43?['Until it blooms',0,43]:
   n<60?[dry?'Until seeds form':'Until fruit forms',43,60]:
   n<90?[dry?'Until seeds ripen':'Until it ripens',60,90]:
   [dry?'Seeds are ready':'The fruit is ripe',60,90];
 const progress=Math.min(1,(n-start)/(end-start));
 const phase=stage===0?(master?'New seed':'Seed'):stage===1?'Sprout':stage===2?'Leaves':
   n<43?'Buds':n<51?'In bloom':n<60?'Full bloom':dry?(n<90?'Developing seeds':'Mature seeds'):
   n<70?'Young fruit':n<80?'Growing fruit':n<90?'Ripening fruit':'Ripe fruit';
 return {level,stage,n,progress,phase,goal,master,lockedLevel,cycle,plant};
}
function leafMeter({progress,n,plant}){
 const blade='<path d="M4 20C2 9 11 4 27 2C26 16 18 26 4 20Z" stroke-width="1.45"/>';
 const vein='<path d="M1.8 23Q10 14 21 8" fill="none" stroke-linecap="round" stroke-width="1.55"/>';
 const row=Array.from({length:5},(_,i)=>{
  const part=Math.max(0,Math.min(1,5*progress-i));
  const green=part?`<svg width="${part*30}" height="26" overflow="hidden" fill="#56815e" stroke="#416749">${blade}<g stroke="#e3f0ca">${vein}</g></svg>`:'';
  return `<svg viewBox="0 0 30 26" aria-hidden="true" fill="#e8efdf" stroke="#778e71">${blade}${vein}${green}</svg>`;
 }).join('');
 const emblem=n<43?
  '<path fill="#efbfd0" stroke="#a66380" stroke-width="1.4" d="M16 8C11-3 0 8 9 14C-4 13 2 29 12 22C7 34 25 33 20 22C31 29 36 13 23 14C32 6 21-2 16 8Z"/><circle cx="16" cy="16" r="4.3" fill="#ffe09b" stroke="#ad7942" stroke-width="1.3"/>':
  !plant.fruit?'<path d="M16 2 C12 9 5 12 6 20 A10 10 0 0 0 26 20 C27 12 20 9 16 2Z" fill="#f4c776" stroke="#9d6734" stroke-width="1.6"/><path d="M11 20Q11 16 15 12" stroke="#fff7d8" stroke-linecap="round" stroke-width="2.4" fill="none"/>':
  '<path d="M16 12q-1-6-5-9" fill="none" stroke="#705443" stroke-width="2" stroke-linecap="round"/><path d="M16 9q2-9 13-7Q25 11 16 9" fill="#749565" stroke="#527a50"/><path d="M16 12C1 4 1 24 11 29Q16 28 21 29C32 23 30 4 16 12Z" fill="#df8f8c" stroke="#ad5f61" stroke-width="1.4"/><path d="M11 15q-3 1-2 5" stroke="#ffe3cf" stroke-linecap="round" stroke-width="2" fill="none"/>';
 return row+'<svg viewBox="0 0 32 32" aria-hidden="true">'+emblem+'</svg>';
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
 const asset=n<43?['seed','sprout','leaves','bud'][stage]:
  plant.key+(n<60?'-bloom':'-ripe');
 const src=`/static/garden/${asset}.webp`;
 const grow=(start,end,initial)=>initial+(1-initial)*Math.min(1,(n-start)/(end-start));
 const scale=n<5?1:n<15?grow(5,14,.65):n<35?grow(15,34,.40):
  n<43?grow(35,42,.9):n<60?grow(43,51,.79):grow(60,90,.71);
 const droop=stage>0?Math.min(2,Math.max(0,Number(wilt)||0)):0;
 const saturation=(n<60?1:grow(60,90,.36))*(1-.34*droop);
 const lean=droop?'rotate('+6*droop+') scale(1 '+(1-.13*droop)+') ':'';
 const layer=(y,h)=>`<svg y="${y}" width="280" height="${h}" viewBox="0 ${y} 280 ${h}" overflow="hidden"><image width="280" height="280" href="${src}"/></svg>`;
 return `<svg class="garden-watercolor" viewBox="-8 -8 296 296" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <g class="garden-crown"><g transform="translate(140 215) ${lean}scale(${scale.toFixed(3)}) translate(-140 -215)" style="filter:saturate(${saturation.toFixed(3)})">${layer(0,216)}</g></g>
  <g class="garden-pot">${layer(215,65)}</g>
 </svg>`;
}
return Object.freeze({growth:gardenGrowth, plant:gardenPlant, variety:gardenVariety, meter:leafMeter});
})();
