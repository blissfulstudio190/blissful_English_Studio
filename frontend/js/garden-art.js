// Pure, deterministic artwork shared by the student and teacher learning views.
const StudioGardenArt = (() => {
function gardenGrowth(level,points,masterCount=0,lockedLevel=null){
 const n=Math.max(0,Math.min(99,Math.floor(Number(points)||0)));
 const stage=n<5?0:n<15?1:n<35?2:n<60?3:4;
 const master=masterCount>0&&stage===0;
 const phase=stage===0?(master?'새로운 씨앗':'씨앗'):stage===1?'새싹':stage===2?'잎이 자라는 중':stage===3?(n<43?'꽃봉오리':n<51?'꽃이 피는 중':'만개'):n<70?'어린 열매':n<80?'자라는 열매':n<90?'익어가는 열매':'잘 익은 열매';
 return {level,stage,n,progress:n/100,phase,master,lockedLevel};
}
// A stable, local visual seed: no personal information is displayed or sent.
function paletteSeed(identity){
 if(typeof identity==='number')return identity>>>0;
 let h=2166136261;for(const ch of String(identity)){h^=ch.codePointAt(0);h=Math.imul(h,16777619)}
 return h;
}
function gardenVariety(identity=''){
 const h=paletteSeed(identity);
 const pick=(salt,count)=>{let v=(h^salt)>>>0;v=Math.imul(v^(v>>>16),0x7feb352d);v=Math.imul(v^(v>>>15),0x846ca68b);return ((v^(v>>>16))>>>0)%count};
 const flowers=[
 ['#fcf4fb','#e8d4ed','#caa6dc','#a67cb9','#fff5f7','#e6c7e6','#c498cc','#b99bcf','#b893c8'],
 ['#fff6f0','#f6d8db','#e8a9b7','#bd788e','#fff7f2','#f4c9d0','#d58e9f','#ca8c9c','#c7899a'],
 ['#fffaf0','#f7e8ba','#e7c781','#bc9557','#fffaf0','#f4e1b2','#d4b06d','#c3a064','#bd9a61'],
 ['#f8fbff','#dce8f5','#b0c9e1','#7899ba','#f8fbff','#d2e2f3','#a0b9d4','#93b0ce','#8ba8c6'],
 ['#fff8ed','#f9dfc6','#e9b88f','#c08a6e','#fffaf4','#f4d3bc','#d7a27f','#c49a83','#c08e73'],
 // White petals with ivory highlights and soft pearl-grey contours.
 ['#ffffff','#fffefa','#eeeae1','#c7c9c0','#ffffff','#faf9f2','#e1e0d8','#c4c8c0','#c8ccc5'],
 // Hydrangea-inspired periwinkle, sky blue and violet-blue shading.
 ['#f0f7ff','#c0d8f3','#829bdb','#626da9','#eaf2ff','#b1c7ef','#8594ce','#788bc5','#7388be']];
 const fruits=[
 [[239,207,122],[231,144,118],[176,77,84],[255,218,177],[207,92,105]],
 [[237,213,143],[223,116,132],[158,68,100],[255,213,212],[196,82,119]],
 [[240,222,147],[238,190,91],[184,126,51],[255,239,184],[224,154,64]],
 [[218,207,159],[176,137,190],[112,78,139],[239,216,244],[151,102,174]],
 [[225,220,142],[204,192,112],[134,147,73],[251,240,181],[180,174,87]]];
 // Keep original colour assignments for most students while introducing two new palettes.
 const extra=pick(0x42bfa9,7),flowerIndex=extra<2?5+extra:pick(0x125adf,5);
 // Independent foliage palette; changing leaf colours never reassigns flowers or fruit.
 const leaves=[
  ['#edf3cb','#c5d99a','#8aaa69','#d4e6ae','#adc686','#719351','#83a366','#76985c','#f1f4d6','#b7cc8f'],
  ['#e3efc9','#b2ca94','#749d68','#c0d7a6','#94b67c','#587e50','#76996b','#6b905f','#e7efce','#b5cfa2'],
  ['#d0dfaa','#a6bf8a','#668c61','#adc99a','#82a779','#547c57','#789b6d','#719369','#e0e9c3','#c6d8a9'],
  ['#c5dfbd','#97ba95','#5a886b','#a9ccb1','#74a183','#426e58','#648b70','#5e876b','#dcebdd','#b5d0ba'],
  ['#b7d2a0','#82aa79','#47764e','#95ba88','#608e61','#345e40','#557d52','#50794e','#dceac7','#a6c49a'],
  ['#a6c6a3','#709b77','#386b49','#85ac8a','#4f805d','#294f3c','#477459','#426d50','#d5e7d1','#9fbea1']];
 const leafIndex=pick(0x5e3a71,leaves.length);
 return {leaf:leaves[leafIndex],leafIndex,flower:flowers[flowerIndex],fruit:fruits[pick(0x7391ac,fruits.length)],petals:[5,6,7][pick(0x284c3f,3)],petalShape:pick(0x8b62d1,3),fruitShape:pick(0x51ce22,3),tilt:pick(0x6ade81,7)-3};
}
function gardenPlant(stage,n=0,master=false,identity='',wilt=0){
 const variety=gardenVariety(identity),f=variety.flower,fp=variety.fruit,l=variety.leaf;
 const petalPaths=['M0 3 C-6 1 -14 -7 -13 -15 C-13 -22 -5 -24 0 -21 C5 -25 13 -21 13 -14 C14 -6 6 1 0 3Z','M0 3 C-5 0 -12 -8 -10 -17 Q-7 -23 0 -26 Q9 -22 11 -15 C12 -8 6 0 0 3Z','M0 3 C-9 3 -16 -8 -15 -15 C-14 -24 -5 -23 0 -19 C6 -24 15 -23 15 -15 C17 -7 8 2 0 3Z'];
 const petalWidth=[1,.82,1.09][variety.petalShape];
 const clamp=x=>Math.max(0,Math.min(1,x)),mix=(a,b,t)=>a+(b-a)*clamp(t),color=(a,b,t)=>'#'+a.map((v,i)=>Math.round(mix(v,b[i],t)).toString(16).padStart(2,'0')).join('');
 const defs=`<defs>
 <linearGradient id="gardenPot" x1="0" y1="0" x2="1" y2=".35"><stop stop-color="#cba68e"/><stop offset=".36" stop-color="#f0d9c5"/><stop offset=".75" stop-color="#dfbfa8"/><stop offset="1" stop-color="#bc967f"/></linearGradient>
 <linearGradient id="gardenLeaf" x1=".1" y1="0" x2=".9" y2="1"><stop stop-color="${l[0]}"/><stop offset=".4" stop-color="${l[1]}"/><stop offset="1" stop-color="${l[2]}"/></linearGradient>
 <linearGradient id="gardenLeafDark" x1="0" y1="0" x2="1" y2="1"><stop stop-color="${l[3]}"/><stop offset=".48" stop-color="${l[4]}"/><stop offset="1" stop-color="${l[5]}"/></linearGradient>
 <radialGradient id="gardenPetal" cx="45%" cy="12%" r="95%"><stop stop-color="${f[0]}"/><stop offset=".45" stop-color="${f[1]}"/><stop offset=".8" stop-color="${f[2]}"/><stop offset="1" stop-color="${f[3]}"/></radialGradient>
 <linearGradient id="gardenPetalInner" x1="0" y1="0" x2=".4" y2="1"><stop stop-color="${f[4]}"/><stop offset=".55" stop-color="${f[5]}"/><stop offset="1" stop-color="${f[6]}"/></linearGradient>
 <radialGradient id="gardenCenter"><stop stop-color="#fff1ba"/><stop offset=".68" stop-color="#e7c179"/><stop offset="1" stop-color="#b78d55"/></radialGradient>
 <radialGradient id="gardenSoil"><stop stop-color="#a38a6b"/><stop offset="1" stop-color="#77614d"/></radialGradient></defs>`;
 // Stable, asymmetric foliage: each leaf retains its individual proportions as it grows.
 let leafSlot=0;
 const foliageSeed=paletteSeed(identity);
 const leafRandom=(slot,salt)=>{let v=(foliageSeed^Math.imul(slot+1,0x9e3779b1)^salt)>>>0;v=Math.imul(v^(v>>>16),0x7feb352d);v=Math.imul(v^(v>>>15),0x846ca68b);return ((v^(v>>>16))>>>0)/4294967295;};
 const leafLengths=[1.03,.79,1.13,.91,.76,.62,.94,.79,.68,.57,.72,.63];
 const leaf=(x,y,angle,size=1,dark=false)=>{
  const slot=leafSlot++,length=leafLengths[slot%leafLengths.length],
   sx=size*length*mix(.91,1.09,leafRandom(slot,0x529ab1)),
   sy=size*length*mix(.86,1.10,leafRandom(slot,0x38c9df)),
   turn=angle+mix(-9,9,leafRandom(slot,0x4e91b3));
  return `<g transform="translate(${x} ${y}) rotate(${turn}) scale(${sx} ${sy})"><path d="M0 0 Q-4 -3 -7 -5" stroke="${l[7]}" stroke-width="1.1" fill="none" stroke-linecap="round"/><path d="M-5 -4 C-11 -19 -24 -20 -36 -15 C-30 -13 -30 2 -18 3 C-12 4 -8 1 -5 -4Z" fill="url(#${dark?'gardenLeafDark':'gardenLeaf'})" stroke="${l[6]}" stroke-width=".35"/><path d="M-5 -4 Q-19 -8 -34 -15" stroke="${l[8]}" stroke-width=".8" opacity=".85" fill="none"/><path d="M-12 -6 Q-17 -12 -18 -15 M-17 -8 Q-23 -4 -26 -2 M-22 -10 Q-25 -15 -28 -16" stroke="${l[8]}" stroke-width=".5" opacity=".62" fill="none"/></g>`;};
 const pot='<ellipse cx="72" cy="143" rx="40" ry="4" fill="#b7c9ae" opacity=".3"/><path d="M43 111 H101 L94 137 Q72 144 50 137Z" fill="url(#gardenPot)" stroke="#b89b85" stroke-width=".5"/><path d="M50 121 L54 134 Q58 137 63 137" fill="none" stroke="#fff2e0" stroke-width="1.5" opacity=".45"/><ellipse cx="72" cy="111" rx="31" ry="6.7" fill="url(#gardenSoil)"/><path d="M41 112 Q72 120 103 112 L101 118 Q72 126 43 118Z" fill="#e4c8b2" stroke="#c4a38d" stroke-width=".4"/><path d="M44 114 Q72 122 100 114" fill="none" stroke="#f6e1cf" stroke-width=".85"/>';
 const seed=(x,y,r=1)=>`<g transform="translate(${x} ${y}) rotate(-25) scale(${r})"><path d="M-7 1 C-7 -5 3 -7 7 -1 C7 3 -3 6 -7 1Z" fill="#ae8964" stroke="#957352" stroke-width=".5"/><path d="M-4 1 Q-1 -3 4 -2" fill="none" stroke="#e0c2a0" stroke-width="1" stroke-linecap="round"/></g>`;
 let plant='';
 if(stage===0){plant=seed(72,109,1.15)+(master?seed(56,110,.78)+seed(86,110,.8):'');}
 else {
  const top=stage===1?mix(88,67,(n-5)/9):stage===2?mix(67,39,(n-15)/19):22;
  plant=`<path d="M72 111 C69 89 76 68 71 ${top}" stroke="${l[7]}" stroke-width="2.5" fill="none" stroke-linecap="round"/><path d="M71 107 Q71 ${Math.max(top+8,82)} 72 ${Math.max(top+3,65)}" stroke="${l[9]}" stroke-width=".65" fill="none" opacity=".65"/>`;
  const sprout=clamp((n-5)/9), foliage=clamp((n-15)/19);
  plant+=leaf(71,100,-8,stage===1?mix(.28,.77,sprout):.85)+leaf(72,Math.max(top+3,91),174,stage===1?mix(.3,.82,sprout):.92,true);
  if(stage>=2){plant+=leaf(71,Math.max(top+4,79),18,stage===2?mix(.25,1.03,foliage):1.02,true)+leaf(72,Math.max(top+3,68),155,stage===2?mix(.23,1.07,foliage):1.02);if(n>=23)plant+=leaf(71,Math.max(top+2,57),12,mix(.22,.85,(n-23)/11))+leaf(71,Math.max(top+1,48),160,mix(.22,.78,(n-23)/11),true);}
  if(stage>=3){plant+=`<path d="M71 87 C54 68 42 58 35 49 M72 73 C89 60 105 53 110 42 M71 49 Q61 33 71 22" stroke="${l[7]}" stroke-width="1.75" fill="none" stroke-linecap="round"/>`+leaf(48,66,-7,.78)+leaf(94,57,168,.78,true)+leaf(62,39,20,.62)+leaf(83,44,170,.65);}
  if(stage===3){
   const flower=(x,y,scale,open,tilt)=>{const o=clamp(open);if(o<.1)return `<g transform="translate(${x} ${y}) rotate(${tilt}) scale(${scale})"><path d="M0 11 C-9 8 -13 0 -9 -9 Q-5 -18 0 -20 Q8 -15 10 -6 C13 2 7 10 0 11Z" fill="url(#gardenPetal)" stroke="${f[7]}" stroke-width=".55"/><path d="M0 9 Q-6 -1 0 -18 M3 7 Q9 -3 5 -12" stroke="${f[8]}" stroke-width=".65" opacity=".7" fill="none"/><path d="M0 12 Q-12 8 -11 -1 Q-6 2 0 6 Q6 1 11 -1 Q12 8 0 12Z" fill="url(#gardenLeaf)"/></g>`;
   const outer=Array.from({length:variety.petals},(_,i)=>-12+i*360/variety.petals).map((r,i)=>`<g transform="rotate(${r}) scale(${mix(.43,1,o)*(i%2?.96:1)*petalWidth} ${mix(.56,1,o)})"><path d="${petalPaths[variety.petalShape]}" fill="url(#gardenPetal)" stroke="${f[7]}" stroke-width=".45"/><path d="M0 0 Q-2 -9 0 -19 M-2 -1 Q-8 -9 -9 -15 M2 -1 Q7 -9 9 -15" fill="none" stroke="${f[8]}" stroke-width=".5" opacity=".42"/></g>`).join('');
   const inner=Array.from({length:variety.petals-1},(_,i)=>17+i*360/(variety.petals-1)).map(r=>`<path d="M0 2 C-6 -2 -8 -9 -5 -13 Q0 -17 5 -13 C9 -9 6 -2 0 2Z" transform="rotate(${r}) scale(${mix(.36,.8,o)})" fill="url(#gardenPetalInner)" stroke="${f[7]}" stroke-width=".35"/>`).join('');
   const dots=Array.from({length:11},(_,i)=>{const a=i*2.4,r=2.1+2*(i%3)/2;return `<circle cx="${Math.cos(a)*r}" cy="${Math.sin(a)*r}" r=".7" fill="#a57b4c" opacity=".8"/>`}).join('');return `<g transform="translate(${x} ${y}) rotate(${tilt}) scale(${scale})">${outer}${inner}<circle r="${mix(2.3,6,o)}" fill="url(#gardenCenter)" stroke="#c09b64" stroke-width=".45"/>${o>.55?dots:''}</g>`;};
   const o=clamp((n-35)/16);plant+=flower(35,49,.78,o-.08,-16)+flower(110,43,.76,o-.03,19)+flower(71,24,1,o,4+variety.tilt);
  }
  if(stage===4){
   const maturity=clamp((n-60)/30),growth=clamp((n-60)/39);
   const fruit=(x,y,s,k,tilt)=>{const m=clamp(maturity-k*(1-maturity)),g=clamp(growth-k*(1-growth)),r=mix(7,19,g)*s;const palette=(a,b,c)=>m<.5?color(a,b,m/.5):color(b,c,(m-.5)/.5);const base=palette([145,180,115],fp[0],fp[1]),shade=palette([87,135,74],[198,151,66],fp[2]),hi=palette([223,237,177],[255,239,185],fp[3]),blush=palette([143,178,105],[232,178,91],fp[4]);const id='gardenFruit'+x;const shapeScale=[[1,1],[.87,1.13],[1.08,.9]][variety.fruitShape];const silhouette=`M0 ${-r*.75} C${-r*.44} ${-r*1.19} ${-r*1.09} ${-r*.87} ${-r*1.04} ${-r*.12} C${-r*1.01} ${r*.63} ${-r*.44} ${r*1.07} ${-r*.06} ${r*1.02} C${r*.42} ${r*1.18} ${r*1.02} ${r*.66} ${r*1.04} ${-r*.12} C${r*1.1} ${-r*.86} ${r*.43} ${-r*1.17} 0 ${-r*.75}Z`;const flecks=Array.from({length:13},(_,i)=>{const a=i*2.39996,d=r*(.2+.48*((i*7)%13)/13);return `<circle cx="${Math.cos(a)*d}" cy="${Math.sin(a)*d}" r="${r*.019}" fill="${shade}" opacity=".18"/>`}).join('');return `<g transform="translate(${x} ${y}) rotate(${tilt+variety.tilt}) scale(${shapeScale[0]} ${shapeScale[1]})"><defs><radialGradient id="${id}" cx="28%" cy="23%" r="85%"><stop stop-color="${hi}"/><stop offset=".39" stop-color="${base}"/><stop offset=".76" stop-color="${blush}"/><stop offset="1" stop-color="${shade}"/></radialGradient></defs><path d="M0 ${-r*.72} Q-3 ${-r-4} 2 ${-r-9}" stroke="#846b4c" stroke-width="1.8" fill="none" stroke-linecap="round"/><path d="${silhouette}" fill="url(#${id})" stroke="${shade}" stroke-width=".55"/><path d="M0 ${-r*.76} C${r*.33} ${-r*.38} ${r*.35} ${r*.52} ${r*.05} ${r*.96}" stroke="${shade}" stroke-width=".8" fill="none" opacity=".42"/><ellipse cx="${-r*.41}" cy="${-r*.35}" rx="${r*.14}" ry="${r*.26}" fill="#fff6dd" opacity=".43" transform="rotate(30 ${-r*.41} ${-r*.35})"/>${flecks}</g>`;};
   plant+=fruit(35,60,.88,.07,-15)+fruit(109,57,.86,.045,12)+fruit(71,35,1,0,3)+leaf(70,18,168,.62)+leaf(108,43,150,.42,true);
  }
 }
 if(wilt&&stage>0)plant=`<g transform="translate(72 111) rotate(${wilt*7}) scale(1 ${1-wilt*.13}) translate(-72 -111)" style="filter:saturate(${1-wilt*.34})">${plant}</g>`;
 return `<svg viewBox="0 0 144 148" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">${defs}${stage===0?pot+plant:plant+pot}</svg>`;
}
return Object.freeze({growth:gardenGrowth, plant:gardenPlant});
})();
