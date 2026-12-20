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
 //                         English name, meaning, Korean name, meaning, petal gradients, ripe fruit colors
 ['akebia','Chocolate Vine','Talent','으름꽃','재능', ['#fbe1ff','#d99de0','#aa60ab','#692774'],[[255,201,233],[176,99,174],[78,38,104]]], // 26
 ['cherry','Cherry Blossom','Inner beauty','벚꽃','정신의 아름다움',['#fffaf9','#ffdbe8','#fa9dbc','#ce557d'],[[242,153,166],[133,38,77],[43,19,54]]], // 31
 ['cornel','Japanese Cornel','Constancy','산수유꽃','불변',['#fffbb2','#ffe967','#ffc32e','#c97d10'],[[255,179,100],[238,54,65],[142,19,41]]], // 31
 ['plum','Plum Blossom','Purity of heart','매화','깨끗한 마음',['#ffe1e5','#ffa1b2','#ee5a86','#b41c50'],[[255,255,161],[221,202,59],[143,130,32]]], // 27
 ['pomegranate','Pomegranate Blossom','Mature elegance','석류꽃','원숙한 아름다움',['#ffd395','#ff8352','#ef4324','#b0252d'],[[255,186,121],[232,61,65],[132,15,47]]], // 8
 ['yuzu','Yuzu Blossom','Good news','유자꽃','기쁜 소식',['#ffffff','#fffdf5','#f0ebdd','#beae96'],[[255,255,156],[255,202,37],[209,108,7]]], // 2
 ['rose','Rugosa Rose','Gentleness','해당화','온화',['#ffbddb','#f577b6','#e3458b','#aa225d'],[[255,204,103],[251,97,43],[178,43,25]]], // 24
 ['pear','Pear Blossom','Comfort','서양배꽃','위로',['#fff','#fffaf3','#ffeddf','#b28d96'],[[255,245,153],[216,187,45],[150,95,29]]],
 ['lemon','Lemon Blossom','Fidelity in love','레몬꽃','변치 않는 사랑',['#fff','#fff6ff','#ebc4e2','#b379a7'],[[255,255,180],[255,225,41],[231,155,10]]],
 ['olive','Olive','Peace','올리브꽃','평화',['#fff','#fffdf7','#f2ebcd','#988e63'],[[180,167,193],[94,75,104],[30,26,50]]],
 ['arbutus','Strawberry Tree','Esteem and love','딸기나무꽃','존중과 사랑',['#fffdfa','#ffefe3','#ffc7c7','#bf6677'],[[255,200,100],[251,83,40],[178,29,30]]],
 // Dry seed heads and capsules have their own post-bloom path.
 ['dandelion','Dandelion','Wishes','민들레','소원',['#fff570','#ffe737','#ffae10','#da7607']],
 ['sunflower','Dwarf Sunflower','Adoration','키 작은 해바라기','깊은 애정',['#fff681','#ffcf26','#ff9922','#bf5c19']],
 ['daisy','Daisy','Innocence','데이지','순수',['#fff','#fffef8','#ffe0e5','#c3889f']],
 ['poppy','Red Poppy','Consolation','붉은 개양귀비','위로',['#ffae88','#ff7263','#e7343a','#952238']],
 ['violet','Blue Violet','Faithfulness','푸른 제비꽃','한결같은 마음',['#bcb7ff','#8982f2','#6451bc','#332c89']],
 ['zinnia','Zinnia','Thoughts of absent friends','백일홍','멀리 있는 친구를 향한 그리움',['#ffd2bc','#ff9c94','#ed4d80','#a43269']],
 ['flax','Flax','I feel your kindness','아마꽃','당신의 친절을 느껴요',['#d1f7ff','#93d3ff','#5493df','#365caa']],
 ['pansy','Pansy','Thoughts','팬지','생각',['#ffe27b','#ffcb5d','#754acc','#482680']]
].map(([key,name,meaning,ko,koMeaning,flower,fruit])=>({key,name,meaning,ko,koMeaning,flower,fruit}));

function gardenVariety(identity='',cycle=0){
 let h=2166136261;
 for(const ch of String(identity)){h^=ch.codePointAt(0);h=Math.imul(h,16777619)}
 const pick=(salt,count)=>{let v=(h^salt)>>>0;v=Math.imul(v^(v>>>16),0x7feb352d);v=Math.imul(v^(v>>>15),0x846ca68b);return ((v^(v>>>16))>>>0)%count};
 // A nonzero stride visits every species exactly once before repeating (19 is prime).
 // Reopen on another device with the same owner + completion count. No local saves.
 const first=pick(0x125adf,species.length),stride=1+pick(0x7391ac,species.length-1);
 const index=(first+cycle*stride)%species.length;
 const leaves=[
  ['#d5e789','#8cbb55','#c2db85','#87b957','#447c42','#f1f4d6'],
  ['#b2da94','#69a565','#baefab','#7bb476','#377148','#e7efce'],
  ['#bada77','#80ae68','#a8d78f','#76a575','#396b52','#edf2c6'],
  ['#9cc990','#5a936b','#aadac1','#6cb68e','#276759','#dcebdd'],
  ['#8bc588','#528e5c','#b1d782','#609e59','#326143','#f1f3c9'],
  ['#92c59e','#428c60','#8ad2ac','#53a984','#285847','#e5f9d1']];
 return {...species[index],leaf:leaves[(pick(0x5e3a71,6)+cycle)%6],tilt:pick(0x6ade81,7)-3};
}
// Draw at a fixed scale so petals and buds stay aligned across all three views.
const clamp=t=>Math.max(0,Math.min(1,t));
const mix=(a,b,t)=>a+(b-a)*clamp(t);
const rgb=(a,b,t)=>'#'+a.map((v,i)=>Math.round(mix(v,b[i],t)).toString(16).padStart(2,'0')).join('');
const ring=(count,draw)=>Array.from({length:count},(_,i)=>draw(i*360/count,i)).join('');
const placed=(x,y,angle,size,art)=>`<g transform="translate(${x} ${y}) rotate(${angle}) scale(${size})">${art}</g>`;

// Use the Studio favicon itself so the pot follows changes to the site's mark.
function gardenMark(x,y,size){
 return `<g class="garden-mark" transform="translate(${x} ${y})">
  <rect width="${size}" height="${size}" rx="${size*.22}" fill="#eee6f5"/>
  <image href="/blissful-bookmark-icon.png" width="${size}" height="${size}"/>
 </g>`;
}
function watercolor(key,ripe){
 const src=`/static/garden/${key}-${ripe?'ripe':'bloom'}.webp`;
 // The pot sits below the canopy seam. Only the upper layer sways around the stem.
 const layer=(y,h)=>`<svg y="${y}" width="280" height="${h}" viewBox="0 ${y} 280 ${h}" overflow="hidden"><image width="280" height="280" href="${src}"/></svg>`;
 return `<svg class="garden-watercolor" viewBox="-6 -6 292 292" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <ellipse cx="140" cy="266" rx="57" ry="6" fill="#695135" opacity=".09"/>
  <g class="garden-crown">${layer(0,196)}</g>${layer(195,85)}
  ${gardenMark(118,209,44)}
 </svg>`;
}

function gardenPlant(stage,n=0,cycle=0,identity='',scope='garden'){
 const v=gardenVariety(identity,cycle),f=v.flower,l=v.leaf;
 if((n>=51&&n<60)||n>=90)return watercolor(v.key,n>=90);
 // Reference IDs must never contain the learner identity or collide with another open card.
 const prefix=String(scope).replace(/[^a-zA-Z0-9_-]/g,'');
 const paint=name=>'url(#'+prefix+name+')';
 const defs=[];
 function gradient(name,colors,radial=''){
  const type=radial?'radialGradient':'linearGradient';
  defs.push(`<${type} id="${prefix}${name}" ${radial}>`+colors.map((color,i)=>
   `<stop offset="${i/(colors.length-1)}" stop-color="${color}"/>`).join('')+`</${type}>`);
 }
 gradient('Porcelain',['#ad8f86','#efd1b9','#fff4df','#fffdf3','#ffefd9','#e7bfad','#aa857b']);
 gradient('Rim',['#a57140','#edbd7c','#fff4bc','#e5af62','#ab763c']);
 gradient('Soil',['#ad7d58','#85573e','#503b35'],'cx=".48" cy=".74" r=".65"');
 gradient('Sun',['#fff8bb','#ffcd64','#e18b35','#aa5635'],'cx=".34" cy=".27" r=".8"');
 gradient('Shade',[l[2],l[3],l[4],'#305441'],'cx=".1" cy=".12" r="1"');
 gradient('Leaf',['#edf3ac',l[0],l[1],l[4]],'cx=".18" cy=".04" r="1"');
 gradient('Petal',[f[0],f[1],f[2],f[3]],'cx=".35" cy=".01" r="1"');
 gradient('Silk',[f[0],f[0],f[1],f[2]],'cx=".58" cy=".02" r=".98"');
 const gold=paint('Rim'),green=paint('Leaf'),deep=paint('Shade');
 const pot=`
  <ellipse cx="90" cy="182" rx="58" ry="6" fill="#56764b" opacity=".09"/>
  <ellipse cx="90" cy="180" rx="37" ry="4" fill="#756044" opacity=".18"/>
  <rect x="65" y="173" width="50" height="8" rx="4" fill="${gold}"/>
  <path d="M48 132 C49 165 62 179 90 179 S131 165 132 132Z" fill="${paint('Porcelain')}" stroke="#bb977c"/>
  <path d="M55 139 Q58 163 71 172 M64 141 Q67 169 80 176 M76 143 Q77 169 85 176 M104 143 Q103 169 95 176 M116 141 Q113 169 100 176 M125 139 Q122 163 109 172" stroke="#b7876d" opacity=".25" stroke-width="2" fill="none"/>
  <path d="M50 135 Q90 153 130 135 L129 144 Q90 159 51 144Z" fill="#ab8065" opacity=".24"/>
  <path d="M46 131 Q90 145 134 131 L132 141 Q90 157 48 141Z" fill="${paint('Porcelain')}" stroke="#be946d"/>
  <path d="M48 140 Q90 155 132 140" fill="none" stroke="${gold}" stroke-width="2.4"/>
  <ellipse cx="90" cy="131" rx="44" ry="9" fill="${paint('Soil')}" stroke="${gold}" stroke-width="3"/>
  <path d="M55 131q3-6 9-3q4-5 9-1l7 3M101 133q6-8 12-6q5-4 10 3" fill="none" stroke="${l[3]}" stroke-width="4" stroke-linecap="round"/>
  <path d="M70 134h2m32 0h3m-14 1h2m-34-4h1" stroke="#f6cc85" stroke-width="2" stroke-linecap="round"/>`;
 const shine=(x,y,r)=>placed(x,y,0,r,'<path d="M0-9Q1-1 7 0Q1 1 0 9Q-1 1-7 0Q-1-1 0-9" fill="#e2a747" stroke="#fff7da" stroke-width=".9"/>');
 const seed=(x,y,size,shell)=>placed(x,y,-19,size,`
   <path d="M0-19 C2-11 13-9 11 1 C10 13-10 13-11 0 Q-11-8 0-19" fill="${paint('Sun')}" stroke="${shell}" stroke-width="2"/>
   <path d="M-6-2Q-6-6-2-9M2 6Q7 5 8 0" stroke="#fff5bd" stroke-width="2.5" stroke-linecap="round" fill="none"/>`);
 function stalk(path,width=3){
  return `<path d="${path}" fill="none" stroke="${l[4]}" stroke-width="${width}" stroke-linecap="round"/>
   <path d="${path}" fill="none" stroke="${l[0]}" stroke-width="${width/3}" transform="translate(-.7 0)"/>`;
 }
 function leaf(x,y,turn,size,dark=false){
  return placed(x,y,turn,size,`
   <g transform="scale(1 ${v.key==='olive'?.52:.91})">
   <path d="M0 0Q-3-4-9-7" fill="none" stroke="${l[4]}" stroke-width="2.8"/>
   <path d="M-5-4C-10-31-36-26-49-22 C-38-19-40 6-15 1 Q-8 0-5-4Z" fill="${dark?deep:green}" stroke="${l[4]}" stroke-width=".8"/>
   <path d="M-6-5Q-21-20-47-22C-34-19-39 5-15 1Q-9 0-6-5" fill="#174537" opacity=".18"/>
   <path d="M-6-4Q-22-19-44-21M-19-13Q-20-19-25-22M-26-16Q-31-13-36-12M-14-10Q-19-6-26-5" fill="none" stroke="${l[5]}" opacity=".55" stroke-linecap="round" stroke-width="1.05"/>
   <path d="M-13-15Q-17-21-25-22" fill="none" stroke="#ffffe0" opacity=".55" stroke-width="2" stroke-linecap="round"/></g>`);
 }
 function bud(x,y,turn,size){
  return placed(x,y,turn,size,`
   <path d="M0 13C-17 8-16-10 0-23C18-12 16 8 0 13" fill="${paint('Petal')}" stroke="${f[3]}" stroke-width="1.3"/>
   <path d="M1 11C-2-6 8-7 8-15Q16 5 1 11M-1 11Q-12-3-6-17Q-9-5-1-2" fill="${paint('Silk')}" stroke="${f[3]}" stroke-width=".9"/>
   <path d="M0 16Q-14 12-15 0Q-6 2-1 9L1 1L5 8Q10 1 15 0Q14 13 0 16" fill="${green}" stroke="${l[4]}"/>`);
 }
 // Create each bloom once. Small blossoms and fruit clusters reuse the same
 // local paint servers without duplicating the petal and stamen geometry.
 const ref=(name,x,y,angle,size)=>placed(x,y,angle,size,`<use href="#${prefix}${name}"/>`);
 function composite(){
  const sunflower=v.key==='sunflower',fluffy=v.key==='dandelion';
  const count=fluffy?32:sunflower?15:18;
  const path=fluffy?'M0 0L-2-32L-1-36L0-32L2-35L2-27L1 0Z':
   sunflower?'M0 0Q-15-19-1-37Q12-25 0 0Z':'M0 0C-2-5-12-32 0-35C11-32 4-9 0 0';
  defs.push(`<path id="${prefix}Ray" d="${path}" stroke="${f[3]}" stroke-width=".7" fill="${paint('Petal')}"/>`);
  const layer=(offset,k)=>ring(count,(a,i)=>ref('Ray',0,0,a+offset,k*(i%2?.96:1)));
  const center=sunflower?'#693725':paint('Sun');
  const pollen=ring(14,(a,i)=>placed(0,0,a,1,`<circle cy="-${i%2?7:11}" r="1.45" fill="${sunflower?'#d68b38':'#ffeb84'}"/>`));
  return layer(0,1)+layer(180/count,.85)+(fluffy||v.key==='zinnia'?layer(2,.65)+layer(11,.51):'')+
   `<circle r="${sunflower?16:12}" fill="${center}"/>`+pollen;
 }
 function seedHead(){
  const ripe=clamp((n-60)/30);
  if(v.key==='dandelion'){
   const plume=`<path d="M0 1V-25M-7-31Q-4-25 0-25Q5-25 7-31M0-25L-3-33M0-25V-34M0-25L3-33" fill="none" stroke="#fffef4" stroke-width="1.6" stroke-linecap="round"/><path d="M0 0V-7" stroke="#ac754d" stroke-width="2"/>`;
   defs.push(`<g id="${prefix}Plume">${plume}</g>`);
   const floaters=n<90?'':ref('Plume',-27,-21,-38,.55)+ref('Plume',27,-23,39,.45);
   return `<circle r="32" fill="#628779" opacity=".78"/><circle r="11" fill="#f8da8c"/>`+
     ring(28,(a,i)=>ref('Plume',0,0,a,i%2?.88:1))+ring(12,a=>ref('Plume',0,0,a+6,.6))+floaters;
  }
  if(['daisy','zinnia','sunflower'].includes(v.key)){
   const disk=v.key==='sunflower'?'#694034':'#a7723a';
   const hull=ring(14,a=>placed(0,0,a,1,`<path d="M-6-19Q-6-28 0-32Q7-29 6-19Z" fill="${ripe>.6?'#d5a756':l[3]}" stroke="#986939"/>`));
   return hull+`<circle r="23" fill="${disk}"/>`+
    [6,12,18,24].map((num,i)=>ring(num,a=>placed(0,0,a+i*5,1,`<ellipse cy="-${5+i*5}" rx="1.5" ry="2" fill="${(i%2)?'#efc881':'#f9e1b4'}" opacity=".85"/>`))).join('');
  }
  const shell=rgb([118,170,95],[200,154,87],ripe);
  if(v.key==='violet'||v.key==='pansy'){
   const seeds=ripe<.66?'':[-18,-12,-6].map(y=>`<circle cy="${y}" r="2.4" fill="#653b2b"/>`).join('');
   return ring(3,a=>placed(0,0,a,1,`<path d="M0 1Q-18-13 0-30Q18-13 0 1" fill="${shell}" stroke="#90663b" stroke-width="1.5"/>${seeds}`));
  }
  const cap=v.key==='poppy'?'<path d="M-18-20L-10-26L0-23L10-26L18-20L7-16H-7Z" fill="#83603f"/><path d="M-9-17h18" stroke="#64442d" stroke-width="3" stroke-dasharray="3 4"/>':'';
  return `<path d="M0-23C31-20 19 18 0 22C-19 18-31-20 0-23" fill="${shell}" stroke="#795d42"/>
   <path d="M0-22Q-18-7 0 21M0-22Q17-7 0 21M0-22V21" fill="none" stroke="#fff1b1" stroke-width="1.6"/>${cap}`;
 }
 function bells(){
  defs.push(`<g id="${prefix}Bell"><path d="M0-12C15-10 10 7 5 8L7 12Q0 16-7 12L-5 8C-12 5-13-10 0-12" fill="${paint('Silk')}" stroke="${f[3]}"/><ellipse cy="12" rx="5" ry="2.4" fill="#dd9b68"/></g>`);
  return stalk('M0-24Q-20-28-22-11M0-23Q14-30 21-13M0-26V15')+
   ref('Bell',-21,1,20,1.03)+ref('Bell',21,1,-16,1.1)+ref('Bell',0,-7,0,1.22)+ref('Bell',-5,19,14,.91)+ref('Bell',10,17,-18,.76);
 }

 function blossom(){
  if(['dandelion','sunflower','daisy','zinnia'].includes(v.key))return composite();
  if(v.key==='arbutus')return bells();
  const paths={
   flax:'M0 2Q-28-19-9-31Q6-40 17-23Q21-10 0 2',
   poppy:'M0 0Q-28-1-24-21Q-23-30-14-30Q-6-37 4-32Q22-36 24-20Q26 0 0 0',
   violet:'M0 0C-13-21-16-30 0-35C12-36 21-21 0 0',
   pansy:'M0 2C-23-4-31-36-5-35Q20-38 17-17Q14-4 0 2',
   pear:'M0 2C-17-10-21-31 1-33C22-31 16-10 0 2',
   lemon:'M0 0Q-19-28 0-35Q21-31 0 0',
   cherry:'M0 1C-7-4-24-19-15-30Q-8-36 0-29Q8-36 15-30C24-19 7-4 0 1',
   plum:'M0 1C-27-12-20-33-2-33C16-34 27-13 0 1',
   rose:'M0 2C-10-1-29-16-18-26Q-19-33-10-33Q-6-38 1-32C10-38 13-31 18-30C26-19 12-3 0 2',
   yuzu:'M0 0C-7-2-16-28-3-34Q6-40 10-23Q12-12 0 0',
   pomegranate:'M0 1Q-12-4-14-16Q-21-20-15-24Q-17-31-9-30Q-6-36 0-32Q7-36 10-29Q18-30 15-23Q19-17 12-14Q10-6 0 1',
   akebia:'M0 2C-20-3-36-29-9-32C3-35 24-29 23-18Q18-4 0 2',
   cornel:'M0 1C-5-1-7-11 0-15Q8-11 0 1'
  };
  const cluster=v.key==='cornel'||v.key==='olive';
  const count=cluster||v.key==='poppy'?4:({akebia:3,pomegranate:6}[v.key]||5);
  const petal=cluster?paths.cornel:paths[v.key];
  const petals=ring(count,(a,i)=>placed(0,0,a,i%2?.95:1,`
   <path d="${petal}" fill="${paint('Petal')}" stroke="${f[3]}" stroke-width=".92"/>
   ${cluster?'':'<path d="M0-3 Q-1-15-5-22M1-6Q5-15 7-19" fill="none" stroke="'+f[3]+'" stroke-width="1.1" opacity=".35"/>'}`));
  if(cluster){
   const floret=petals+'<circle r="4" fill="#d88420"/>';
   defs.push(`<g id="${prefix}Floret">${floret}</g>`);
   return ring(9,(a,i)=>placed(0,0,a,1,ref('Floret',0,-24,i*14,.72)))+
     ring(5,(a,i)=>placed(0,0,a,1,ref('Floret',0,-12,22*i,.73)))+ref('Floret',0,0,0,.72);
  }
  if(v.key==='akebia')return petals+ring(7,a=>placed(0,0,a,1,'<ellipse cy="-6" rx="2.6" ry="7" fill="#67365c" stroke="#f9c2db"/>'))+'<circle r="3.5" fill="#fddb95"/>';
  if(v.key==='poppy')return petals+ring(4,a=>placed(0,0,a,1,'<ellipse cy="-7" rx="7" ry="9" fill="#552636"/>'))+'<circle r="6" fill="#9bb78b"/>';
  if(v.key==='flax'||v.key==='pansy'||v.key==='violet'){
   const eye=v.key==='flax'?'#e8fbff':'#502986';
   return petals+ring(5,a=>placed(0,0,a,1,`<path d="M0 0Q-14-17 0-16Q13-17 0 0" fill="${eye}"/>`))+'<circle r="5" fill="#ffcc55"/>';
  }
  const stamens=ring(v.key==='rose'?23:16,(angle,i)=>placed(0,0,angle,i%2?.74:1,`
    <path d="M0 0Q-2-6 0-14" fill="none" stroke="#fff7c2" stroke-width="1.4"/>
    <ellipse cy="-14" rx="1.7" ry="2.2" fill="${v.key==='pear'?'#b45157':'#ffca40'}" stroke="#c6762d"  stroke-width=".6"/>`));
  return petals+stamens+`<circle r="${v.key==='rose'?9:5}" fill="${paint('Sun')}"/>`;
 }
 function fruit(){
  const t=clamp((n-60)/30);
  const skin=v.fruit.map((end,i)=>rgb([[231,255,161],[155,199,76],[65,113,48]][i],end,t));
  gradient('Fruit',skin,'cx=".3" cy=".25" r=".78"');
  const shapes={
   lemon:'M0-30L4-25C28-20 26 19 4 25L0 31L-4 25C-26 19-27-21-4-25Z',
   pear:'M0-27C11-28 10-17 14-9C31 13 18 27 0 26C-19 27-31 13-14-9C-10-17-11-28 0-27Z',
   olive:'M0-14C-15-14-14 14 0 15C14 14 16-14 0-14Z',
   arbutus:'M0-20A20 20 0 1 1 0 20A20 20 0 1 1 0-20Z',
   cherry:'M0-11C-14-18-21-4-13 8Q0 22 13 8C21-4 14-18 0-11Z',
   pomegranate:'M0-24C-34-24-34 14-5 21L-7 29L-2 27L1 31L5 26L9 28L6 21C34 14 33-24 0-24Z',
   rose:'M0-16C-28-19-31 11-5 17H5C31 11 28-19 0-16Z',
   akebia:'M0-28C-22-27-23 26 0 29C23 27 19-29 0-28Z',
   cornel:'M0-14C-13-14-14 14 0 15C14 14 12-14 0-14Z',
   plum:'M0-21C-31-24-32 19 0 23C32 20 31-25 0-21Z',
   yuzu:'M0-22C-7-24-13-21-18-17Q-26-13-25-2Q-28 9-17 17Q-10 24 0 22Q8 25 17 17Q29 8 25-5Q23-23 0-22Z'
  };
  const details={
   arbutus:ring(14,(a,i)=>placed(0,0,a,1,`<circle cy="-19" r="3.5" fill="${skin[1]}"/><circle cy="-${i%2?7:13}" r="2" fill="${skin[0]}"/>`)),
   rose:'<path d="M0 14l-10 9 8-4 3 8 2-8 10 3-10-8" fill="#885438"/>',
   akebia:t>=1?'<path d="M0-24Q-18 0 0 26Q14 3 0-24" fill="#fff4df"/><path d="M0-13V17" stroke="#4c3746" stroke-width="3.4" stroke-dasharray="3 4"/>':'',
   plum:'<path d="M1-20Q15 0 1 22" fill="none" stroke="#9d7437" opacity=".6"/>',
   yuzu:ring(15,(a,i)=>placed(0,0,a,1,`<circle cy="-${9+i%3*4}" r="1.1" fill="#97411b" opacity=".26"/>`)),
   pomegranate:'<path d="M-18 4Q-12 21 3 17" fill="none" stroke="#ffd1a8" opacity=".6" stroke-width="2"/>'
  };
  const small=['cherry','cornel','olive'].includes(v.key);
  const body=`<path d="${shapes[v.key]}" fill="${paint('Fruit')}" stroke="${skin[2]}" stroke-width="1.1"/>
   <g transform="scale(${small?.62:1})">
    <path d="M-14 -5 Q-13 -10-8-12" fill="none" stroke="#fff9d9" stroke-width="4.2" stroke-linecap="round" opacity=".8"/>
    <circle cx="-16" cy="1" r="1.65" fill="#fff" opacity=".84"/>
   </g>${details[v.key]||''}`;
  defs.push(`<g id="${prefix}FruitBody">${body}</g>`);
  if(small){
   return stalk('M0-24Q-2-13-16 2M0-24Q7-21 14-5',2.5)+
    ref('FruitBody',-16,11,16,1)+ref('FruitBody',14,6,-17,1.06)+
    (v.key==='cornel'?stalk('M0-24L2 6',2)+ref('FruitBody',2,17,4,1.13):'');
  }
  return stalk('M0-27Q-3-16 0-10',2.8)+ref('FruitBody',0,0,0,1);
 }
 function wildflower(){
  const dandelion=v.key==='dandelion',t=clamp((n-15)/20);
  let art='';
  const flowers=[[39,69,-13,.74,4],[143,63,16,.72,6],[89,41,3,1,0]];
  for(const [x,y,a,s,delay] of flowers){
   const h=y+(1-t)*(126-y);
   const tx=90+(x-90)*t;
   art+=stalk(`M90 132Q${tx+(x>90?10:-12)} ${h+24} ${tx} ${h}`,3.5);
   if(stage<3)continue;
   if(n<43+delay)art+=bud(x,y,a,s*mix(.55,1.13,(n-35)/8));
   else if(n<60)art+=ref('Flower',x,y,a,s*mix(.63,1,(n-43-delay)/8));
   else if(n<75&&delay)art+=ref('Flower',x,y,a,s*mix(1,.58,(n-60)/15));
   else art+=ref('SeedHead',x,y,a,s*mix(.6,1,(n-60)/30));
  }
  for(let i=0;i<4;i++){
   const size=(.65+t*.49)*(1-i*.075);
   const turn=14*i-17;
   if(dandelion){
    const blade=`<path d="M0 0L-23-1L-18-6L-42-4L-35-11L-52-10L-60-21L-42-23L-39-18L-27-24L-25-14L-13-17Z" stroke="${l[4]}" fill="${i%2?green:deep}"/><path d="M0 0Q-28-12-54-19" stroke="#daf0b7" fill="none" stroke-width="1.5"/>`;
    art+=placed(90,130,turn,size,blade)+placed(90,130,-turn,size,`<g transform="scale(-1 1)">${blade}</g>`);
   }else{
    art+=leaf(90,129-i*(6+8*t),turn,size,i%2)+leaf(90,129-i*(6+8*t),132-turn,size,! (i%2));
   }
  }
  return art+shine(22,102,.7)+shine(156,113,.76);
 }

 function canopy(){
  if(stage===0){
   const parent=cycle>0?gardenVariety(identity,cycle-1):null;
   const shell=parent?.flower[3]||'#ae7031';
   const seedling=n?stalk(`M90 126Q${76+n*2} 111 94 ${119-n*6}`,3)+
    leaf(94,120-n*6,14,.085*n)+leaf(94,120-n*6,115,.067*n,true):'';
   return seedling+seed(90,124,1,shell)+shine(69,99,.87)+shine(109,111,.54);
  }
  if((n>=43&&n<60)||(!v.fruit&&n>=60&&n<75))defs.push(`<g id="${prefix}Flower">${blossom()}</g>`);
  if(!v.fruit&&stage>=2){
   if(stage===4)defs.push(`<g id="${prefix}SeedHead">${seedHead()}</g>`);
   return wildflower();
  }
  const sprout=clamp((n-5)/10),crown=clamp((n-15)/20);
  const top=mix(93,64,sprout)-crown*29;
  let branches=stalk(`M90 133C80 101 101 89 89 ${top}`,stage>=3?5:3.8);
  if(stage>=3){
   branches+=stalk('M89 102Q52 93 39 65M92 91Q121 76 139 57M92 85Q65 66 60 39M92 72Q118 49 121 36',3);
   branches+=leaf(49,84,3,.81,true)+leaf(119,72,130,.85)+leaf(67,58,28,.87)+leaf(108,56,142,.84,true);
   branches+=leaf(56,80,59,.75,true)+leaf(122,78,180,.76);
  }
  branches+=leaf(88,115,-6,.62+sprout*.48,true)+leaf(89,106,157,.52+sprout*.59);
  branches+=leaf(91,top+3,17,.42+sprout*.42)+leaf(91,top+3,124,.38+sprout*.48,true);
  if(stage>=2){
   branches+=leaf(93,86,10,.48+crown*.58)+leaf(92,83,151,.54+crown*.6,true);
   if(n>=21)branches+=leaf(91,top+10,37,.33+crown*.5,true)+leaf(91,top+14,147,.35+crown*.55);
   if(n>=27)branches+=leaf(65,95,-13,.83,true)+leaf(115,97,173,.77);
  }
  if(stage>=3){
   branches+=leaf(89,117,-29,.82)+leaf(89,120,185,.8,true);
   if(v.key==='akebia'){
    for(const x of [38,140]){
     branches+=stalk(`M89 101 Q${x} 88 ${x} 105`,2);
     branches+=ring(5,a=>leaf(x,105,a,.47,true));
    }
   }

   if(stage===4)defs.push(`<g id="${prefix}FruitCluster">${fruit()}</g>`);
   const blooms=[[38,73,-17,.78,3],[140,65,14,.81,5],[87,40,v.tilt,1,0]];
   for(const [x,y,turn,size,delay] of blooms){
    if(stage===4){
     const s=size*mix(.44,1.12,(n-60)/39);
     const cy=y+10;
     branches+=stalk(`M${x} ${y}Q${x-6} ${y-23} ${x} ${cy-s*22}`,2.8);
     branches+=leaf(x,cy-s*22,turn<0?17:135,size*.66,true);
     branches+=ref('FruitCluster',x,cy,turn*.55,s);
    }else if(n<43+delay){
     branches+=bud(x,y,turn,size*mix(.6,1.15,(n-35)/8));
    }else{
     branches+=ref('Flower',x,y,turn,size*mix(.6,1,(n-43-delay)/8));
    }
   }
   if(stage===3){
    branches+=bud(58,37,-24,.43)+bud(122,34,26,.47);
   }
  }
  if(n>=12)branches+=shine(32,109,.67)+shine(153,100,.53);
  if(n>=23)branches+=shine(37,36,1)+shine(139,23,.73);
  if(n>=51)branches+=shine(156,44,.58)+shine(17,56,.54);
  return branches;
 }
 const art=canopy();
 // Subtle pigment bleed on the intermediate, continuously drawn growth stages.
 defs.push(`<filter id="${prefix}Wash" color-interpolation-filters="sRGB">
  <feTurbulence type="fractalNoise" baseFrequency=".13" numOctaves="3" seed="7" result="grain"/>
  <feDisplacementMap in="SourceGraphic" in2="grain" scale="2.8" xChannelSelector="R" yChannelSelector="G"/>
  <feGaussianBlur stdDeviation=".34" result="wet"/>
  <feComposite in="grain" in2="wet" operator="in" result="paper"/>
  <feComposite in="wet" in2="paper" operator="arithmetic" k2=".86" k3=".25"/>
 </filter>`);
 return `<svg viewBox="0 0 180 190" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
  <defs>${defs.join('')}</defs><g filter="${paint('Wash')}">${pot}
  <g class="garden-crown">${art}</g></g>${gardenMark(78,149,24)}
 </svg>`;
}
return Object.freeze({growth:gardenGrowth, plant:gardenPlant, variety:gardenVariety, meter:leafMeter});
})();
