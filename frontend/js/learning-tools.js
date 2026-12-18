function inlineAssessment(){const owner=qaIdentity();if(inlineAssessmentOwner!==owner||!inlineAssessmentPromise){inlineAssessmentOwner=owner;inlineAssessmentPromise=learningApi('pronunciation').catch(e=>{if(inlineAssessmentOwner===owner)inlineAssessmentPromise=null;throw e})}return inlineAssessmentPromise}
function activateInlineStudy(panel){if(!panel.isConnected||(!canUseVocabulary()&&qaIdentity()!=='teacher'))return false;document.dispatchEvent(new Event('studio:study-playback'));if(activePractice){activePractice.dispose();activePractice=null}if(activeInlineStudy!==panel){inlineStudyPanels.get(activeInlineStudy)?.suspend();activeInlineStudy=panel;}if(floatingReader&&!panel.contains(floatingReader))undockReader();return true}
function suspendInlineStudy(){inlineStudyPanels?.get(activeInlineStudy)?.suspend();activeInlineStudy=null;undockReader()}
function disposeInlineStudy(root){for(const [panel,control] of inlineStudyPanels){if(!panel.isConnected||(root&&root.contains(panel))){control.dispose();inlineStudyPanels.delete(panel);if(activeInlineStudy===panel)activeInlineStudy=null}}}
function registerInlineStudy(panel,control){const previous=inlineStudyPanels.get(panel);if(previous&&previous!==control){previous.dispose();if(activeInlineStudy===panel)activeInlineStudy=null}inlineStudyPanels.set(panel,control)}
const inlineStudyObserver=new MutationObserver(()=>disposeInlineStudy());inlineStudyObserver.observe(document.body,{childList:true,subtree:true});

let gardenOwner='',gardenRequest=0,gardenSeenMaster=null;
function gardenGrowth(level,points,masterCount=0,lockedLevel=null){
 const n=Math.max(0,Math.min(99,Math.floor(Number(points)||0)));
 const stage=n<5?0:n<15?1:n<35?2:n<60?3:4;
 const master=masterCount>0&&stage===0;
 const phase=stage===0?(master?'새로운 씨앗':'씨앗'):stage===1?'새싹':stage===2?'잎이 자라는 중':stage===3?(n<43?'꽃봉오리':n<51?'꽃이 피는 중':'만개'):n<70?'어린 열매':n<80?'자라는 열매':n<90?'익어가는 열매':'잘 익은 열매';
 return {level,stage,n,progress:n/100,phase,master,lockedLevel};
}
// A stable, local visual seed: no personal information is displayed or sent.
function gardenVariety(identity=''){
 let h=2166136261;for(const ch of String(identity)){h^=ch.codePointAt(0);h=Math.imul(h,16777619)}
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
function gardenPlant(stage,n=0,master=false,identity=''){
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
 let foliageSeed=2166136261;for(const ch of String(identity)){foliageSeed^=ch.codePointAt(0);foliageSeed=Math.imul(foliageSeed,16777619)}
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
 return `<svg viewBox="0 0 144 148" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">${defs}${stage===0?pot+plant:plant+pot}</svg>`;
}
function paintGarden(d){
 const points=Math.max(0,Math.floor(Number(d.points)||0)),g=gardenGrowth(d.level,d.growth_points,d.master_count,d.locked_level);
 const newMaster=gardenSeenMaster!==null&&Number(d.master_count)>gardenSeenMaster;
 gardenSeenMaster=Number(d.master_count)||0;
 $('#gardenArt').innerHTML=gardenPlant(g.stage,g.n,g.master,qaIdentity());
 $('#gardenStage').textContent=(g.level==='unassessed'?'':g.level+' · ')+g.phase;
 $('#gardenFill').style.width=(100*g.progress)+'%';
 $('#gardenProgress').textContent=points+' pts · 성장 '+g.n+'/100'+(g.lockedLevel?' · 🔒 '+g.lockedLevel+' 필요':'');
 $('#gardenToday').textContent='오늘 '+d.today+'/'+d.limit;
 $('#gardenCounts').textContent='읽기 '+(d.counts?.read||0)+' · 듣기 '+(d.counts?.listen||0)+' · 따라 읽기 '+(d.counts?.shadow||0)+(d.master_count?' · Master ×'+d.master_count:'');
 $('#gardenMasterMessage').hidden=!(g.master||newMaster);$('#learningGarden').classList.remove('hidden');
}
function gardenLoading(message,retry=false){$('#learningGarden').classList.remove('hidden');$('#gardenLoadStatus').hidden=false;$('#gardenLoadStatus').textContent=message;$('#gardenRetry').hidden=!retry}
async function refreshGarden(){const id=qaIdentity(),seq=++gardenRequest;if(!id.startsWith('student:')){gardenOwner='';$('#learningGarden').classList.add('hidden');return}if(gardenOwner!==id){gardenOwner=id;gardenSeenMaster=null;$('#gardenArt').innerHTML=gardenPlant(0,0,false,id);$('#gardenStage').textContent='';$('#gardenProgress').textContent='—';$('#gardenToday').textContent='';$('#gardenCounts').textContent='';$('#gardenFill').style.width='0%';$('#gardenMasterMessage').hidden=true;}gardenLoading('성장 기록 불러오는 중…');try{const d=await learningApi('garden');if(id===qaIdentity()&&seq===gardenRequest){if(!Number.isFinite(d.points)||!Number.isFinite(d.growth_points))throw Error('성장 기록 응답을 확인해 주세요.');paintGarden(d);$('#gardenLoadStatus').hidden=true;$('#gardenRetry').hidden=true}}catch(err){if(id===qaIdentity()&&seq===gardenRequest)gardenLoading('성장 기록을 불러오지 못했어요. '+err.message,true)}}
$('#gardenRetry').onclick=refreshGarden;
async function gardenCredit(activity,text,identity){if(local||!identity.startsWith('student:')||identity!==qaIdentity()||!text||!window.crypto?.subtle)return;try{const normal=String(text).normalize('NFKC').trim().replace(/\s+/g,' ').toLowerCase(),digest=await crypto.subtle.digest('SHA-256',new TextEncoder().encode(normal)),item_hash=Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,'0')).join('');if(identity!==qaIdentity())return;await learningApi('garden',{activity,item_hash});if(identity===qaIdentity()){refreshGarden();if(currentStudioView==='myLessons')void refreshLearningOverview();refreshSiteNotices()}}catch{}}
function stopPractice(){suspendInlineStudy();if(activePractice){activePractice.dispose();activePractice=null;}if('speechSynthesis' in window)speechSynthesis.cancel()}
function learningOpen(title,mode){stopPractice();learningEpoch++;learningMode=mode;const heading=$('#learningToolsTitle');heading.textContent=title;if(title==='오답노트')heading.dataset.actionIcon='mistakes';else heading.removeAttribute('data-action-icon');learningBody.replaceChildren();if(!learningDialog.open)learningDialog.showModal();return learningEpoch}
$('#learningToolsClose').onclick=()=>learningDialog.close();learningDialog.addEventListener('close',()=>{learningEpoch++;stopPractice();learningBody.replaceChildren()});
function learningField(form,label,name,tag,max){const l=make('label','',label),e=make(tag);e.name=name;e.required=true;e.maxLength=max;if(tag==='textarea')e.rows=5;l.append(e);form.append(l);return e}
function learningForm(parent,fields,submit,handler){const f=make('form','learning-form'),entries={};for(const [label,name,tag,max] of fields)entries[name]=learningField(f,label,name,tag,max);const b=make('button','primary',submit),status=make('p','message');b.type='submit';f.append(b,status);parent.append(f);f.onsubmit=async e=>{e.preventDefault();b.disabled=true;status.textContent='';try{await handler(Object.fromEntries(Object.entries(entries).map(([k,v])=>[k,v.value.trim()])),status,f)}catch(err){status.textContent=err.message}finally{b.disabled=false}};return f}
async function learningApi(path,data){if(local)throw Error('실제 서버에 로그인 후 이용해 주세요.');try{return await studioJsonRequest('studio/'+path,data,undefined,{noStore:true})}catch(e){if(e.httpStatus===404)throw Error('서버에 최신 학습 기능이 배포되었는지 확인해 주세요 (HTTP 404).');throw e}}
async function recordingWav(blob){const C=window.AudioContext||window.webkitAudioContext;if(!C||!window.OfflineAudioContext)throw Error('이 브라우저에서는 발음 평가용 음성 변환을 지원하지 않습니다.');const ctx=new C();let decoded;try{decoded=await ctx.decodeAudioData(await blob.arrayBuffer())}finally{await ctx.close()}if(decoded.duration>30.05)throw Error('30초 이하로 녹음해 주세요.');const len=Math.min(480000,Math.round(decoded.duration*16000)),off=new OfflineAudioContext(1,len,16000),src=off.createBufferSource();src.buffer=decoded;src.connect(off.destination);src.start();const buffer=await off.startRendering(),samples=buffer.getChannelData(0),out=new ArrayBuffer(44+samples.length*2),v=new DataView(out);function str(at,s){for(let i=0;i<s.length;i++)v.setUint8(at+i,s.charCodeAt(i))}str(0,'RIFF');v.setUint32(4,out.byteLength-8,true);str(8,'WAVE');str(12,'fmt ');v.setUint32(16,16,true);v.setUint16(20,1,true);v.setUint16(22,1,true);v.setUint32(24,16000,true);v.setUint32(28,32000,true);v.setUint16(32,2,true);v.setUint16(34,16,true);str(36,'data');v.setUint32(40,samples.length*2,true);for(let i=0;i<samples.length;i++){const n=Math.max(-1,Math.min(1,samples[i]));v.setInt16(44+i*2,n<0?n*32768:n*32767,true)}const bytes=new Uint8Array(out);let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));return btoa(binary)}
function speechWordMode(parent){const label=make('label','speech-word-mode'),check=make('input');check.type='checkbox';label.append(check,document.createTextNode('단어별 동기화 모드 (기기 음성)'));parent.append(label);label.classList.toggle('hidden',!!student&&!student.guest_trial&&!config.review);return check;}
function createPracticeSpeech(options){return StudioSpeechEngine.createPracticeSpeech(options)}
const AZURE_ENGLISH_VOICES=[["female", "Ava · Female · US · Multilingual"], ["female2", "Emma · Female · US · Multilingual"], ["aria", "Aria · Female · US"], ["jenny", "Jenny · Female · US"], ["sara", "Sara · Female · US"], ["ana", "Ana · Girl / child · US"], ["male", "Andrew · Male · US · Multilingual"], ["male2", "Brian · Male · US · Multilingual"], ["guy", "Guy · Male · US"], ["davis", "Davis · Male · US"], ["tony", "Tony · Male · US"], ["sonia", "Sonia · Female · UK"], ["ryan", "Ryan · Male · UK"], ["clara", "Clara · Female · Canada"], ["liam", "Liam · Male · Canada"]];
const STUDENT_AZURE_VOICES=AZURE_ENGLISH_VOICES.filter(([key])=>key!=='ana');
function addAzureVoiceOptions(select){const group=make('optgroup');group.label='Azure English voices';for(const [v,label] of STUDENT_AZURE_VOICES){const o=make('option','',label);o.value='azure:'+v;group.append(o)}select.append(group)}
// Only expose modern, natural-sounding browser voices. A browser default remains an emergency fallback.
function naturalDeviceVoices(englishOnly=false){return (window.speechSynthesis?.getVoices()||[]).filter(v=>(englishOnly?/^en[-_]/i:/^(en|ko)([-_]|$)/i).test(v.lang)&&!(/child|kid|girl|boy|junior|ana\b|어린이|아동|เด็ก/i.test(v.name))&&(/\bGoogle\b/i.test(v.name)||/\bMicrosoft\b.*\bNatural\b/i.test(v.name)||/\b(?:Enhanced|Premium|Siri)\b/i.test(v.name)));}
function preferredDeviceVoice(choice='device:google',lang='en-US'){const all=naturalDeviceVoices(false),same=all.filter(v=>v.lang.split(/[-_]/)[0].toLowerCase()===lang.split(/[-_]/)[0].toLowerCase());const exact=same.find(v=>v.voiceURI===choice);if(exact)return exact;const google=same.filter(v=>/\bGoogle\b/i.test(v.name)),natural=same.filter(v=>/\bMicrosoft\b.*\bNatural\b/i.test(v.name));const pick=group=>group.find(v=>v.lang.replace('_','-').toLowerCase()===lang.replace('_','-').toLowerCase())||group[0];return (choice==='device:microsoft'?pick(natural)||pick(google):pick(google)||pick(natural))||pick(same)||null;}
function fillStudyVoices(select,englishOnly=false,allowDeviceForMember=false){const previous=select.value;select.replaceChildren();const member=!!student&&!student.guest_trial&&!config.review;const teacher=!!admin&&!config.review;const add=(value,label,parent=select)=>{const o=make('option','',label);o.value=value;parent.append(o)};if(window.speechSynthesis){const group=make('optgroup');group.label='Browser · Natural voices';for(const [value,label] of READING_DEVICE_CHOICES)add(value,label,group);for(const v of naturalDeviceVoices(englishOnly))add(v.voiceURI,v.name+' ('+v.lang+')',group);select.append(group)}if(member||teacher)addAzureVoiceOptions(select);if([...select.options].some(o=>o.value===previous))select.value=previous;else if([...select.options].some(o=>o.value===defaultReadingVoice()))select.value=defaultReadingVoice();if(!select.options.length){add('','사용 가능한 음성이 없습니다.');select.options[0].disabled=true}}
const READING_DEVICE_CHOICES=[['device:google','Google US English (preferred)'],['device:microsoft','Microsoft Natural English (preferred)']];
let teacherSpeechVoice='device:google';
function defaultReadingVoice(){const v=admin&&!student&&!config.review?teacherSpeechVoice:student?.speech_voice;return STUDENT_AZURE_VOICES.some(([key])=>key===v)?'azure:'+v:v==='device:microsoft'?'device:microsoft':'device:google'}
function createProfileVoiceSettings(prefix,teacherMode){
 const select=$('#'+prefix+'SpeechVoice'),preview=$('#'+prefix+'VoicePreview'),save=$('#'+prefix+'VoiceSave'),audio=$('#'+prefix+'VoiceAudio'),status=$('#'+prefix+'VoiceStatus'),section=$('#'+prefix+'SpeechSettings');
 let url=null,epoch=0;
 const allowed=()=>teacherMode?qaIdentity()==='teacher'&&!window.studioStudentPreview:canUseVocabulary();
 const active=()=>allowed()&&currentStudioView===(teacherMode?'teacherProfile':'profile');
 const value=()=>teacherMode?teacherSpeechVoice:student?.speech_voice;
 function stop(){epoch++;audio.pause();audio.removeAttribute('src');audio.hidden=true;if(url){URL.revokeObjectURL(url);url=null}window.speechSynthesis?.cancel()}
 function render(){section.hidden=!allowed();if(section.hidden)return;stop();select.replaceChildren();for(const [v,label] of [...READING_DEVICE_CHOICES,...STUDENT_AZURE_VOICES]){const o=make('option','',label);o.value=v;select.append(o)}select.value=[...select.options].some(o=>o.value===value())?value():'device:google';status.textContent='저장된 기본 음성: '+select.options[select.selectedIndex].textContent;renderStudyNoticeSettings(section)}
 select.onchange=()=>{stop();status.textContent='저장하면 읽기 연습의 기본 음성으로 적용됩니다.'};
 save.onclick=async()=>{if(!active())return;const owner=qaIdentity(),choice=select.value;save.disabled=true;try{if(teacherMode){if(!local)await api('admin/speech-voice',{voice:choice});if(owner!==qaIdentity())return;teacherSpeechVoice=choice;}else{if(local){const rows=localStudents(),row=rows.find(r=>r.id===student.id);if(row){row.speech_voice=choice;saveLocalStudents(rows)}}else await api('student/speech-voice',{voice:choice});if(owner!==qaIdentity())return;student.speech_voice=choice;}if(active())status.textContent='기본 음성이 저장되었습니다.'}catch(e){if(active()&&owner===qaIdentity())status.textContent=e.message}finally{save.disabled=false}};
 preview.onclick=async()=>{if(!active())return;stop();const token=epoch,owner=qaIdentity(),v=select.value,sample='Hello! Welcome to Blissful English Studio. Let us learn English together.';const current=()=>token===epoch&&owner===qaIdentity()&&active();if(v.startsWith('device:')){if(window.speechSynthesis){const u=new SpeechSynthesisUtterance(sample);u.voice=preferredDeviceVoice(v);u.lang=u.voice?.lang||'en-US';status.textContent='미리 듣기 · '+(u.voice?.name||'기기 기본 음성');speechSynthesis.speak(u)}else status.textContent='기기 음성을 지원하지 않습니다.';return}if(!await azureReadingConsent()||!current())return;preview.disabled=true;try{const blob=await requestAzureAudio(sample,v);if(!current())return;url=URL.createObjectURL(blob);audio.src=url;audio.hidden=false;await audio.play();if(current())status.textContent='미리 듣기 · Preview'}catch(e){if(current())status.textContent=e.message}finally{preview.disabled=false}};
 return {render,stop};
}
const studentVoiceSettings=createProfileVoiceSettings('profile',false),teacherVoiceSettings=createProfileVoiceSettings('teacherProfile',true);
function renderProfileVoice(){studentVoiceSettings.render()}
function stopProfileVoice(){studentVoiceSettings.stop()}
function renderTeacherProfileVoice(){teacherVoiceSettings.render()}
function stopTeacherProfileVoice(){teacherVoiceSettings.stop()}
async function requestAzureSpeech(text,voice,{age='adult',tone='natural',wordTiming=false}={}){
 const payload={text,voice,age,tone,consent:true};if(wordTiming)payload.word_timing=true;
 const signal=typeof AbortSignal!=='undefined'&&typeof AbortSignal.timeout==='function'?AbortSignal.timeout(30000):undefined;
 const response=await fetch('/api/studio/tts',{method:'POST',headers:{'Content-Type':'application/json','X-Booking-Request':'1'},body:JSON.stringify(payload),signal});
 if(!response.ok){let msg='Azure 음성 생성 실패';try{msg=(await response.json()).error||msg}catch{}throw Error(msg)}
 return response;
}
async function requestAzureAudio(text,voice,age='adult',tone='natural'){return (await requestAzureSpeech(text,voice,{age,tone})).blob()}
async function requestTimedAzureAudio(text,voice){const r=await requestAzureSpeech(text,voice,{wordTiming:true});const data=await r.json(),binary=atob(data.audio),bytes=new Uint8Array(binary.length);for(let i=0;i<binary.length;i++)bytes[i]=binary.charCodeAt(i);return {blob:new Blob([bytes],{type:data.mime==='audio/mpeg'?'audio/mpeg':'audio/wav'}),words:Array.isArray(data.words)?data.words.filter(w=>Number.isFinite(w.time)&&Number.isInteger(w.offset)&&w.offset>=0&&w.offset<text.length).sort((a,b)=>a.time-b.time):[]}}
function studyNoticeOwner(){
 const owner=qaIdentity();
 return !local&&!config.review&&!student?.guest_trial&&!window.studioStudentPreview&&(owner==='teacher'||String(owner).startsWith('student:'))?owner:'';
}
function requestStudyNotice(kind,options={}){
 const identity=qaIdentity(),owner=studyNoticeOwner();
 return StudioStudyNotices.request(kind,{owner,current:()=>identity===qaIdentity(),region:config.speechProcessingLocation||'개인정보처리방침의 리전',...options});
}
function azureReadingConsent(){return requestStudyNotice('listening')}
function resetAzureReadingConsent(){StudioStudyNotices.clear('listening',studyNoticeOwner());const status=$('#profileVoiceStatus');if(status)status.textContent='음성 전송 안내를 다시 표시합니다.';renderStudyNoticeSettings($('#profileSpeechSettings'));}
function renderStudyNoticeSettings(section){
 if(!section)return;let root=section.querySelector('[data-study-notice-preferences]');
 if(!root){root=make('div','study-notice-preferences');root.dataset.studyNoticePreferences='';section.append(root)}
 const owner=studyNoticeOwner();root.hidden=!owner;root.replaceChildren();if(!owner)return;
 root.append(make('h4','','학습 팝업 표시 설정'),make('p','tiny','처음 전송에는 동의가 필요합니다. 이 브라우저에서만 기억하며 체크를 해제하면 안내가 다시 표시됩니다. AI 교정은 현재 비활성화 상태입니다.'));
 const status=make('p','tiny');status.setAttribute('role','status');
 for(const [kind,policy] of Object.entries(StudioStudyNotices.policies)){
  const label=make('label','check study-notice-option'),check=make('input');check.type='checkbox';check.checked=StudioStudyNotices.remembered(kind,owner);label.append(check,make('span','',policy.label+' · 앞으로 표시하지 않기'));
  check.onchange=async()=>{if(studyNoticeOwner()!==owner)return;if(!check.checked){StudioStudyNotices.clear(kind,owner);status.textContent='안내를 다시 표시합니다.';return}check.disabled=true;try{await requestStudyNotice(kind,{preferRemember:true,settings:true,current:()=>studyNoticeOwner()===owner&&root.isConnected});if(studyNoticeOwner()===owner){check.checked=StudioStudyNotices.remembered(kind,owner);status.textContent=check.checked?'이 브라우저에 저장했습니다.':'변경하지 않았습니다.'}}finally{check.disabled=false}};
  root.append(label);
 }
 root.append(status);
}
function createStudyAudioSettings(){const speed=make('select'),volume=make('input'),voice=make('select');speed.setAttribute('aria-label','재생 속도');for(const rate of [.5,.75,.85,1,1.25,1.5]){const option=make('option','',rate+'×');option.value=String(rate);speed.append(option)}speed.value='1';volume.type='range';volume.min=0;volume.max=100;volume.value=80;volume.setAttribute('aria-label','음량');voice.setAttribute('aria-label','영어 음성');return {speed,volume,voice}}
function bindStudyVoiceOptions(voice,englishOnly){const refresh=()=>fillStudyVoices(voice,englishOnly);refresh();const preferred=defaultReadingVoice();if(preferred&&[...voice.options].some(o=>o.value===preferred))voice.value=preferred;window.speechSynthesis?.addEventListener('voiceschanged',refresh);return ()=>window.speechSynthesis?.removeEventListener('voiceschanged',refresh)}
function speechSkipControls(toolbar,getPlayer){const create=(label,description,seconds)=>{const b=make('button','secondary speech-skip',label);b.type='button';b.setAttribute('aria-label',description);b.title=description+' · 기기 음성은 예상 위치';b.onclick=()=>getPlayer()?.skip?.(seconds);toolbar.append(b);return b};const back=create('−10s','10초 뒤로',-10),forward=create('+10s','10초 앞으로',10);return {update(){const p=getPlayer();back.disabled=forward.disabled=typeof p?.skip!=='function'||!['playing','paused'].includes(p.state)}}}
function diarySeekControl(toolbar){
 const wrap=make('div','diary-seek'),range=make('input'),clock=make('span','','0:00 / 0:00');range.type='range';range.min=0;range.max=1;range.step=.05;range.value=0;range.disabled=true;range.setAttribute('aria-label','재생 위치');wrap.append(range,clock);toolbar.append(wrap);
 const time=n=>Math.floor(n/60)+':'+String(Math.floor(n%60)).padStart(2,'0');
 let player=null;const skips=speechSkipControls(wrap,()=>player);range.oninput=()=>player?.seek(Number(range.value));
 return {bind(p){player=p;skips.update()},update(position,duration){skips.update();const valid=Number.isFinite(duration)&&duration>0;range.disabled=!valid;range.max=valid?duration:1;range.value=valid?Math.min(duration,Math.max(0,position||0)):0;const label=valid?time(position||0)+' / '+time(duration):'0:00 / 0:00';if(clock.textContent!==label)clock.textContent=label;if(range.getAttribute('aria-valuetext')!==label)range.setAttribute('aria-valuetext',label);range.title=valid?'원하는 재생 위치로 이동':'Azure 음성이 준비되면 이동할 수 있어요.'}};
}
function createSelectableSpeech(opts,voice,speed,volume,status){
 let mode='device',state='idle',generation=0,media=null,url=null,parts=[],index=0,raf=0,words=[],partStart=0,last=-1,deviceBase=0,sourceText='',deviceChoice='',deviceNotice='',selectedVoice='',seekOffset=null,prefetched=null,pagePrefetched=null,playbackOwner='';const device=createPracticeSpeech({...opts,configure:u=>{opts.configure?.(u);const lang=(u.text.match(/[가-힣]/g)||[]).length>(u.text.match(/[A-Za-z]/g)||[]).length?'ko-KR':u.lang||'en-US';u.voice=preferredDeviceVoice(deviceChoice,lang);u.lang=u.voice?.lang||lang;status.textContent=(deviceNotice?deviceNotice+' · ':'')+'재생 음성: '+(u.voice?.name||'기기 기본 음성');},onNoBoundary:()=>{if(!status.textContent.includes('예상 위치'))status.textContent+=' · 단어 위치는 예상 위치로 표시됩니다.';},onState:s=>{opts.onState(s);opts.onProgress?.(0,0)},onWord:pos=>opts.onWord?.(pos==null?null:deviceBase+pos)});
 const azure=()=>voice.value.startsWith('azure:');function startDevice(text,base=0,notice=''){mode='device';deviceBase=base;deviceChoice=selectedVoice.startsWith('azure:')?'device:google':selectedVoice;deviceNotice=notice;if(!window.speechSynthesis){status.textContent='기기 음성을 지원하지 않습니다.';setState('idle');return}device.start(text)}function setState(s){state=s;opts.onState(s);if(s==='idle')opts.onWord?.(null)}
 function cancelFrame(){if(raf){cancelAnimationFrame(raf);raf=0}}
 function sync(){if(!media||!['playing','paused'].includes(state)||!words.length)return;const time=media.currentTime;let lo=0,hi=words.length;while(lo<hi){const mid=(lo+hi)>>1;if(words[mid].time<=time)lo=mid+1;else hi=mid}const pos=lo?partStart+words[lo-1].offset:-1;if(pos!==last){last=pos;opts.onWord?.(pos<0?null:pos)}}
 function tick(){raf=0;if(state!=='playing'||!media||media.paused)return;sync();raf=requestAnimationFrame(tick)}
 function beginTick(){cancelFrame();if(state==='playing'&&media&&!media.paused){sync();raf=requestAnimationFrame(tick)}}
 function clear(){cancelFrame();opts.onProgress?.(0,0);if(media){media.onended=null;media.onerror=null;media.onplaying=null;media.ontimeupdate=null;media.onloadedmetadata=null;media.onseeked=null;media.pause();media.removeAttribute('src');media=null}if(url){URL.revokeObjectURL(url);url=null}words=[];last=-1}
 function stop(){generation++;prefetched=null;pagePrefetched=null;playbackOwner='';clear();if(mode==='device')device.stop();else setState('idle');parts=[];seekOffset=null;index=0;opts.onWord?.(null)}
 function readerFallback(token,message){if(token!==generation)return;if(opts.allowDeviceFallback&&window.speechSynthesis){const base=last>=0?last:(parts[index]?.start||0),remaining=sourceText.slice(base),paused=state==='paused';stop();status.textContent='Azure 음성을 사용할 수 없어 기기 음성으로 읽어드려요.';startDevice(remaining,base,'Azure 연결 실패: '+(message||'음성 생성 실패'));if(paused)device.pause()}else{stop();status.textContent=(message||'음성을 재생할 수 없습니다.')+(opts.prefetchAzure?' · 읽던 위치에서 다시 재생해 주세요.':'')}}
 function speechParts(text,quickStart=false){
  if(opts.onProgress&&String(text).length<=1200)return [{text:String(text),start:0}];
  if(!quickStart)return speechSlices(text,1100,160);
  const first=speechSlices(text,320,45)[0];if(!first)return [];
  const end=first.start+first.text.length;return [first,...speechSlices(text.slice(end),1100,160).map(part=>({...part,start:part.start+end}))];
 }
 function bufferAudio(part,token,nextIndex,page){
  const buffer={token,index:nextIndex,page,text:part.text,voice:selectedVoice,owner:playbackOwner,ready:false};
  buffer.result=requestTimedAzureAudio(part.text,selectedVoice.slice(6)).then(data=>{buffer.ready=true;return {data}},error=>({error}));return buffer;
 }
 function prefetchNext(token,clip){
  if(!opts.prefetchAzure||token!==generation||playbackOwner!==qaIdentity()||state!=='playing'||clip!==media)return;
  const remaining=(clip.duration-clip.currentTime)/(Number(clip.playbackRate)||1),nextIndex=index+1,following=parts[nextIndex];
  if(following&&!prefetched&&Number.isFinite(remaining)&&remaining<=24)prefetched=bufferAudio(following,token,nextIndex,false);
  // Prepare the next page before a short final clip, not only as that clip
  // finishes. Bound speculation to the next chunk and first clip of one page.
  if(!pagePrefetched&&(!following||(nextIndex===parts.length-1&&Number.isFinite(remaining)&&remaining<=35))){
   const nextPage=opts.nextPageText?.(),first=nextPage?.trim()?speechParts(nextPage)[0]:null;
   if(first)pagePrefetched=bufferAudio(first,token,0,true);
  }
 }
 function matchesPage(buffer,part){return buffer?.page&&part&&buffer.text===part.text&&buffer.voice===selectedVoice&&buffer.owner===qaIdentity()}
 async function readAzurePart(part,token){
  const buffered=prefetched;prefetched=null;
  const usable=buffered?.token===token&&buffered.index===index&&!buffered.page&&buffered.text===part.text&&buffered.voice===selectedVoice&&buffered.owner===playbackOwner;
  if(!usable||!buffered.ready)status.textContent='Azure 음성 생성 중…';
  const result=usable?await buffered.result:null;// A failed speculative request is retried once when actually needed.
  return result?.data||requestTimedAzureAudio(part.text,selectedVoice.slice(6));
 }
 function attachAzureClip(data,part,token){
  media=opts.nativeReader?window.StudioNativeBridge?.createAudio(data.blob,playbackOwner,opts.nativeDeadline?.()||0):null;if(!media){url=URL.createObjectURL(data.blob);media=new Audio(url)}words=data.words;partStart=part.start;last=-1;
  media.playbackRate=Number(speed.value);media.volume=Number(volume.value)/100;const clip=media;
  const current=()=>clip===media&&token===generation;
  const progress=()=>{if(current())opts.onProgress?.(clip.currentTime,clip.duration)};
  media.onplaying=()=>{if(current()){if(clip.native&&state==='paused')setState('playing');beginTick();prefetchNext(token,clip)}};
  if(clip.native){media.onpause=()=>{if(current()&&state==='playing'){sync();cancelFrame();setState('paused')}};media.onsleep=()=>{if(current())opts.onSleep?.()}};
  media.onloadedmetadata=()=>{if(!current())return;if(seekOffset!==null){const target=seekOffset;seekOffset=null;moveAzure((target.fromEnd?clip.duration:0)+target.delta)}progress()};
  media.ontimeupdate=()=>{if(current()){sync();progress();prefetchNext(token,clip)}};
  media.onseeked=()=>{if(current()){sync();progress()}};
  media.onended=()=>{if(current()){index++;next(token)}};
  media.onerror=()=>readerFallback(token,'음성을 재생할 수 없습니다.');
  status.textContent=words.length?'':'이 음성의 단어 위치를 받지 못했습니다. 음성만 재생합니다.';
  return clip;
 }
 async function next(token){
  if(token!==generation)return;if(playbackOwner!==qaIdentity()){stop();return}
  if(index>=parts.length){const continuation=pagePrefetched?.token===token?pagePrefetched:null;prefetched=null;pagePrefetched=null;clear();setState('idle');opts.onComplete?.(continuation);return}
  const part=parts[index];clear();opts.onWord?.(null);
  try{const data=await readAzurePart(part,token);if(token!==generation)return;if(playbackOwner!==qaIdentity()){stop();return}opts.onUsage?.();const clip=attachAzureClip(data,part,token);if(state==='playing'){await clip.play();if(token===generation)beginTick()}}catch(e){if(token===generation)opts.onUsage?.();readerFallback(token,e.message)}
 }
 function seekText(offset){
  if(mode!=='azure'||!media||!['playing','paused'].includes(state)||!Number.isFinite(media.duration))return false;
  const relative=offset-partStart,word=words.find(w=>w.offset===relative);
  if(!word||relative<0||word.time<0||word.time>=media.duration)return false;
  media.currentTime=word.time;last=-1;sync();return true;
 }
 function moveAzure(seconds){if(!media||!Number.isFinite(media.duration))return;if(seconds<0&&index>0){index--;seekOffset={fromEnd:true,delta:seconds};pagePrefetched=null;next(++generation);return;}if(seconds>media.duration&&index+1<parts.length){seekOffset={fromEnd:false,delta:seconds-media.duration};index++;generation++;if(pagePrefetched)pagePrefetched.token=generation;if(prefetched&&!prefetched.page&&prefetched.index===index)prefetched.token=generation;next(generation);return;}media.currentTime=Math.min(media.duration,Math.max(0,seconds));opts.onProgress?.(media.currentTime,media.duration);last=-1;sync();}
 voice.addEventListener('change',()=>stop());speed.addEventListener('change',()=>{if(media)media.playbackRate=Number(speed.value)});volume.addEventListener('input',()=>{if(media)media.volume=Number(volume.value)/100});
 return {async start(text,continuation=null,{quickStart=false}={}){stop();sourceText=String(text);if(student&&!student.guest_trial&&!config.review&&!opts.allowVoiceSelection&&!voice.value)voice.value=defaultReadingVoice();selectedVoice=voice.value;const requestGeneration=generation;if(!voice.value){status.textContent='음성을 선택해 주세요.';return}mode=azure()?'azure':'device';if(mode==='device'){startDevice(text);return}if(opts.allowDeviceFallback){let available=false;try{const result=await learningApi('tts');available=!!result.enabled}catch{}if(requestGeneration!==generation)return;if(!available&&window.speechSynthesis){status.textContent='Azure 음성을 사용할 수 없어 기기 음성으로 읽어드려요.';startDevice(text,0,'Azure 음성을 사용할 수 없습니다.');return}if(!available){status.textContent='Azure 음성을 사용할 수 없으며 기기 음성도 지원하지 않습니다.';return}}{const owner=qaIdentity();if(!await azureReadingConsent()||requestGeneration!==generation||owner!==qaIdentity())return;playbackOwner=owner;}parts=speechParts(text,quickStart);index=0;if(matchesPage(continuation,parts[0]))prefetched={...continuation,token:generation,index:0,page:false};setState('playing');next(generation)},pause(){if(mode==='device')return device.pause();if(state==='playing'){sync();media?.pause();cancelFrame();setState('paused')}},resume(){if(mode==='device')return device.resume();if(state==='paused'){setState('playing');const token=generation;media?.play().then(()=>{if(token===generation)beginTick()}).catch(()=>{readerFallback(token,'재생을 다시 시도하세요.')})}},setDeadline(value){media?.setDeadline?.(value)},seekText,seek(seconds){if(mode==='azure'&&Number.isFinite(seconds))moveAzure(seconds)},skip(seconds){if(!Number.isFinite(seconds))return;if(mode==='device')return device.skip(seconds);if(media&&['playing','paused'].includes(state))moveAzure(media.currentTime+seconds)},stop,get state(){return mode==='device'?device.state:state}};
}
function speechControlIcon(kind,label,action,showLabel=false){
 const b=button('','secondary speech-control-icon'+(showLabel?' speech-control-text':''),action),ns='http://www.w3.org/2000/svg';
 b.dataset.speechAction=kind;const svg=document.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('width','17');svg.setAttribute('height','17');svg.setAttribute('fill','currentColor');svg.setAttribute('aria-hidden','true');svg.setAttribute('focusable','false');
 const path=document.createElementNS(ns,'path');path.setAttribute('d',kind==='pause'?'M6 4h4v16H6zM14 4h4v16h-4z':kind==='stop'?'M5 5h14v14H5z':'M7 4.5 20 12 7 19.5z');svg.append(path);b.append(svg);
 if(showLabel){const caption=make('span','speech-control-label',label);b.append(caption)}b.setAttribute('aria-label',label);b.title=label;return b;
}
let learningOverviewSequence=0;
function clearLearningOverview(){learningOverviewSequence++;window.StudioLearningInsights?.clear();for(const id of ['todayLearning','myProgressOverview','learningTasks'])$('#'+id).hidden=true;$('#learningTaskList').replaceChildren();$('#learningTaskText').value='';$('#learningTaskUrgent').checked=$('#learningTaskImportant').checked=false;$('#learningTaskStatus').textContent='';$('#todayLearningList').replaceChildren();$('#myProgressList').replaceChildren();$('#myProgressMonth').textContent='';$('#learningOverviewStatus').textContent=''}
let learningTaskBusy=false;
function paintLearningTasks(items=[]){
 const list=$('#learningTaskList');list.replaceChildren();$('#learningTaskCount').textContent=items.filter(x=>x.done).length+' / '+items.length+' 완료';
 for(const item of items.slice().sort((a,b)=>Number(a.done)-Number(b.done)||Number(!!b.urgent)-Number(!!a.urgent)||Number(!!b.important)-Number(!!a.important))){
  const row=make('div','learning-task-row'),label=make('label','learning-task-label'),check=make('input'),text=make('span','',item.text);check.type='checkbox';check.checked=item.done;label.append(check,text);row.classList.toggle('done',item.done);
  check.onchange=async()=>{const done=check.checked;check.disabled=true;if(!await changeLearningTask({action:'check',id:item.id,done})){check.checked=!done;check.disabled=false}};
  const edit=button('수정','secondary compact-action',()=>{const next=prompt('학습 할 일 수정',item.text);if(next?.trim())void changeLearningTask({action:'edit',id:item.id,text:next})});
  const remove=button('삭제','secondary compact-action',()=>void changeLearningTask({action:'delete',id:item.id}));const actions=make('div','learning-task-actions'),priorities=make('div','learning-task-priorities');
  for(const [key,name] of [['urgent','Urgent'],['important','Important']]){
   const toggle=button(name,'secondary compact-action',async()=>{toggle.disabled=true;if(!await changeLearningTask({action:'priority',id:item.id,[key]:!item[key]}))toggle.disabled=false});
   toggle.setAttribute('aria-pressed',String(!!item[key]));priorities.append(toggle);
  }
  actions.append(edit,remove);row.append(label,priorities,actions);list.append(row);
 }
 $('#learningTasks').hidden=false;
}
async function changeLearningTask(data){
 if(learningTaskBusy||!canUseVocabulary()||local||window.studioStudentPreview)return false;
 const identity=qaIdentity(),seq=learningOverviewSequence,status=$('#learningTaskStatus');learningTaskBusy=true;
 const current=()=>identity===qaIdentity()&&seq===learningOverviewSequence&&currentStudioView==='myLessons';
 try{const r=await api('learning/tasks',data);if(!current())return false;paintLearningTasks(r.items);status.textContent='';return true}catch(e){if(current())status.textContent=e.message;return false}finally{learningTaskBusy=false}
}
$('#learningTaskForm').onsubmit=async e=>{e.preventDefault();const field=$('#learningTaskText'),urgent=$('#learningTaskUrgent'),important=$('#learningTaskImportant'),text=field.value.trim();if(text&&await changeLearningTask({action:'add',text,urgent:urgent.checked,important:important.checked})&&field.value.trim()===text){field.value='';urgent.checked=important.checked=false}};
async function refreshLearningOverview(){
 clearLearningOverview();const seq=learningOverviewSequence,identity=qaIdentity();
 if(!canUseVocabulary()||local||window.studioStudentPreview)return;
 const current=()=>seq===learningOverviewSequence&&identity===qaIdentity()&&currentStudioView==='myLessons';
 const status=$('#learningOverviewStatus');status.textContent='학습 현황 불러오는 중…';
 try{const d=await api('learning/overview');if(!current())return;
  paintLearningTasks(d.tasks||[]);window.StudioLearningInsights?.paint(d);const list=$('#todayLearningList'),progress=$('#myProgressList');
  const task=(title,detail,fn,icon)=>{const row=make('div','admin-row'),info=make('div'),label=make('span','',title);if(icon)label.dataset.actionIcon=icon;info.append(label,make('p','tiny',detail));row.append(info,button('열기','secondary',fn));list.append(row)};
  if(d.topic)task("Today's Blessing",d.topic+(d.journal_done?' · 작성 기록 있음':''),()=>view('studentJournalPage'),'note');
  if(d.homework)task('최근 숙제',d.homework.text,()=>activateMyLessonTab('lessons'),'note');
  if(d.recent_note?.booking)task('최근 수업 노트',d.recent_note.title,()=>showLessonNote(d.recent_note.booking,d.recent_note.date),'note');
  if(d.recent_material)task('최근 수업 자료',d.recent_material.title,()=>openMaterials('',d.recent_material.id),'folder');
  if(d.latest_document)task('Continue Learning',d.latest_document.name+' · Page '+d.latest_document.page,()=>view('teacherReaderPage',false,{resumeReader:true}),'book');
  if(d.expiring_count)task('Reader 문서 만료 예정','7일 이내 '+d.expiring_count+'개',()=>{view('teacherReaderPage');const lib=$('#readerLibrary');if(!lib.open)$('#readerLibraryOpen').click()},'folder');
  if(d.vocabulary)task('Saved Expressions','저장한 표현 '+d.vocabulary+'개',()=>activateMyLessonTab('vocab'),'vocab');
  if(d.mistakes_due)task('오답노트','복습할 표현 '+d.mistakes_due+'개',()=>openMyMistakes(),'mistakes');
  if(!list.children.length)list.append(make('p','tiny','오늘 표시할 학습 항목이 아직 없어요.'));
  $('#myProgressMonth').textContent=d.month+' · 학습 정원에 기록된 활동 기준';
  for(const [title,value] of [['완료 수업',d.progress.lessons+'회'],['수업 시간',d.progress.minutes+'분'],['작성한 일기',d.progress.journals+'편'],['학습한 날짜',d.progress.days+'일'],['읽기 · 듣기 · 따라 읽기',d.progress.read+' · '+d.progress.listen+' · '+d.progress.shadow+'회'],['저장 표현 (전체)',d.vocabulary+'개']]){const row=make('div','admin-row');row.append(make('span','',title),make('span','',value));progress.append(row)}
  $('#todayLearning').hidden=false;$('#myProgressOverview').hidden=false;status.textContent='';
 }catch(e){if(current())status.textContent=e.message}
}
async function openMyMistakes(){
 if(!canUseVocabulary()||local||window.studioStudentPreview)return;
 const identity=qaIdentity(),epoch=learningOpen('오답노트','practice'),host=learningBody;
 const current=()=>epoch===learningEpoch&&identity===qaIdentity();
 const status=make('p','tiny','불러오는 중…'),list=make('div');host.append(status,list);
 async function paint(){try{const data=await api('learning/mistakes');if(!current())return;list.replaceChildren();status.textContent=data.items.length+' / '+data.limit+' · 나의 복습 표현';
  for(const r of data.items.slice().sort((a,b)=>Number(!!a.mastered)-Number(!!b.mastered)||String(a.next_review).localeCompare(String(b.next_review)))){const row=make('section','card'),actions=make('div','board-actions');row.append(make('p','tiny','Counting My Blessings · '+r.source_day+' · '+(r.mastered?'복습 완료':'다음 복습 '+r.next_review)),make('p','','Before · '+r.before),make('p','','After · '+r.after),make('p','',r.explanation));
   actions.append(button('표현 저장','secondary',async()=>{try{if(r.after.length>200)throw Error('단어장은 200자 이하의 표현을 저장할 수 있어요. 이 문장은 오답노트에서 복습할 수 있습니다.');const saved=await api('studio/action',{action:'vocab_add',expression:r.after,meaning:(r.explanation||'').slice(0,1000)});if(current())status.textContent=saved.already_saved?'이미 저장된 표현입니다.':'단어장에 저장했어요.'}catch(e){if(current())status.textContent=e.message}}),button('Reader','secondary',()=>openReadAloud('오답노트',r.after)),button('Shadowing','secondary',()=>openPractice('오답노트',r.after,[],false,true,null,null,true)),button('삭제','secondary',async()=>{try{await api('learning/mistakes',{action:'delete',id:r.id});if(current())await paint()}catch(e){if(current())status.textContent=e.message}}));if(!r.mastered&&r.next_review<=data.today){for(const [label,remembered] of [['다시 연습',false],['기억했어요',true]])actions.append(button(label,'secondary',async()=>{try{await api('learning/mistakes',{action:'review',id:r.id,remembered});if(current())await paint();if(currentStudioView==='myLessons')void refreshLearningOverview()}catch(e){if(current())status.textContent=e.message}}))}row.append(actions);list.append(row)}
  if(!data.items.length)list.append(make('p','tiny','아직 저장된 복습 항목이 없어요. Counting My Blessings의 Learning Points에서 저장할 수 있어요.'));
  pageStudentCards(list,5);
 }catch(e){if(current())status.textContent=e.message}}
 await paint();
}
$('#myMistakesOpen').onclick=()=>void openMyMistakes();
function openReadAloud(title,text,inlineParent=null,richSource=null,options={}){
 text=String(text||'');if(!text.trim())return;
 const inline=!!inlineParent,epoch=inline?learningEpoch:learningOpen(title,'readaloud'),identity=qaIdentity();let dead=false,player=null,readingState='idle',activeTarget=null,followEvents=null;
 let seekControl=null;const diaryReader=options.diaryReader===true;const panel=make('div','learning-practice'+(inline?' inline-study read-inline':'')+(diaryReader?' diary-speech-compact':'')),controls=make('div','read-aloud-settings'),actions=make('div','learning-actions'),status=make('p','message');
 const liveSource=options.liveSource,wordSource=options.wordSource,source=richSource||make('p','read-aloud-passage',text),{speed,voice,volume}=createStudyAudioSettings();
 for(const [label,el] of [['속도',speed],['음성',voice],['음량',volume]]){const l=make('label','',label);l.append(el);controls.append(l)}
 const releaseVoiceOptions=bindStudyVoiceOptions(voice,false);if(inline)panel.append(make('h3','',diaryReader?'Reader':'Read Aloud · 읽어주기'));if(inline&&inlineParent.closest('#studentMaterialsPage'))panel.append(make('p','tiny','내 프로필에 저장된 음성 사용'));panel.append(controls);const wordMode=speechWordMode(panel);panel.append(actions,status);if(!richSource&&!liveSource&&!wordSource)panel.append(source);(inlineParent||learningBody).append(panel);
 const current=()=>!dead&&(inline?panel.isConnected&&(canUseVocabulary()||qaIdentity()==='teacher'):epoch===learningEpoch)&&identity===qaIdentity();
 const follow=createStudyReadingFollow({target:()=>activeTarget,enabled:()=>current()&&['playing','paused'].includes(readingState),onChange:()=>paintFollow()});
 const back=button('읽던 위치로 가기','secondary reader-follow-position',()=>{
  if(!current()||!activeTarget)return;
  follow.resume();studyScrollTarget(activeTarget,studyFollowPane(studyFollowElement(activeTarget)),{force:true});
 });
 studyIcon(back,'target','읽던 위치로 가기');back.hidden=true;
 function paintFollow(){const hidden=follow.following||!studyFollowElement(activeTarget)?.getClientRects().length||readingState==='idle';if(back.hidden!==hidden)back.hidden=hidden}
 function resetFollowing(){followEvents?.abort();followEvents=null;activeTarget=null;follow.resume();paintFollow()}
 function scrollWord(target){activeTarget=target;paintFollow();if(follow.check())studyScrollTarget(target)}
 const highlight=wordSource?mappedSpeechHighlighter(wordSource,scrollWord):liveSource?visibleSpeechHighlighter(liveSource,text,scrollWord):richSource?richSpeechHighlighter(source,scrollWord):speechHighlighter(source,scrollWord),supported=true;if(richSource&&!liveSource)text=highlight.text||text;
 const play=speechControlIcon('play','읽어주기',()=>{if(!current()||!player||(inline&&!activateInlineStudy(panel)))return;if(player.state==='paused'){player.resume();return}status.textContent='';player.start(text)},true),pause=speechControlIcon('pause','일시정지',()=>player?.pause()),stop=speechControlIcon('stop','정지',()=>{player?.stop();status.textContent=''});actions.append(play,pause,stop,back);
 const dock=buildStudyDock('Reader',actions,speed.parentElement,[wordMode.closest('label')||wordMode]);
 dock.dataset.studyTitle='Reader · '+title;
 const row=dock.querySelector('.reader-dock-row');
 const dockTitle=row.querySelector('.reader-dock-title');
 if(inline)dockTitle.remove();else dockTitle.title=title;
 const level=make('output','',volume.value+'%');
 volume.addEventListener('input',()=>level.textContent=volume.value+'%');
 volume.parentElement.append(level);
 row.querySelector('.reader-dock-settings').before(voice.parentElement,volume.parentElement);
 controls.remove();
 seekControl=diarySeekControl(dock,actions);dock.append(status);panel.classList.add('reader-panel');if(source.parentNode===panel)source.before(dock);else panel.append(dock);offerStudyDock(dock);
 function paint(state){
  readingState=state;
  if(state==='idle')resetFollowing()
  else if(!followEvents){followEvents=new AbortController();bindStudyFollowGestures(document,follow,{pane:()=>studyFollowPane(studyFollowElement(activeTarget)),capture:true,signal:followEvents.signal})}
  paintFollow();
  const label=state==='paused'?'이어 듣기':'읽어주기';play.querySelector('.speech-control-label').textContent=label;play.setAttribute('aria-label',label);play.title=label;play.disabled=!supported||state==='playing';pause.disabled=state!=='playing';stop.disabled=state==='idle';wordMode.disabled=state!=='idle'}paint('idle');
 if(supported)player=createSelectableSpeech({allowDeviceFallback:true,onProgress:seekControl?.update,synth:window.speechSynthesis||{cancel(){}},createUtterance:t=>new SpeechSynthesisUtterance(t),configure:u=>{const lang=(u.text.match(/[가-힣]/g)||[]).length>(u.text.match(/[A-Za-z]/g)||[]).length?'ko-KR':'en-US';const all=speechSynthesis.getVoices();u.voice=all.find(v=>v.voiceURI===voice.value)||all.find(v=>v.lang===lang&&v.localService)||all.find(v=>v.lang===lang)||null;u.lang=u.voice?.lang||lang;u.rate=Number(speed.value);u.volume=Number(volume.value)/100;},onState:paint,onWord:pos=>{if(!current())return;if(pos==null){activeTarget=null;paintFollow()}highlight.show(pos)},wordMode:()=>wordMode.checked,onNoBoundary:()=>{if(current())status.textContent='이 음성은 단어 위치를 제공하지 않습니다. 정지 후 단어별 동기화 모드를 선택해 다시 재생해 주세요.'},onError:()=>{if(current())status.textContent='음성 재생에 실패했습니다. 다른 음성을 선택해 주세요.'}},voice,speed,volume,status);else status.textContent='이 브라우저에서는 읽어주기를 지원하지 않습니다.';seekControl?.bind(player);
 const control={suspend(){player?.stop();resetFollowing();highlight.clear();status.textContent='';undockReader(dock)},dispose(){dead=true;undockReader(dock);player?.stop();resetFollowing();highlight.clear();releaseVoiceOptions()}};if(inline)registerInlineStudy(panel,control);else activePractice=control;
}
// Mount the same Reader against visible content, with a lazy toggle for feed cards.
function visibleReaderToggle(title,text,roots,prepare=()=>{}){
 const wrap=make('div','visible-post-reader'),tools=make('div'),toggle=button('▶ 읽어주기','secondary',()=>{
  if(tools.childElementCount){close();return}
  prepare();
  const visible=roots.map(root=>root.innerText||root.textContent).filter(Boolean).join('\n\n').trim();
  openReadAloud(title,visible||text,tools,null,{liveSource:roots,diaryReader:true});
  toggle.setAttribute('aria-expanded','true');
 });
 function close(){disposeInlineStudy(tools);tools.replaceChildren();toggle.setAttribute('aria-expanded','false')}
 wrap.closeReader=close;toggle.setAttribute('aria-expanded','false');wrap.append(toggle,tools);return wrap;
}
function readAloudButton(title,text){if(qaIdentity()==='teacher'){const wrap=make('div','teacher-direct-read');openReadAloud(title,text,wrap,null,{float:true});wrap.querySelector('.read-aloud-passage')?.classList.add('hidden');return wrap}return button('▶ 읽어주기','secondary',()=>openReadAloud(title,text))}

function startRecordingClock(status){const started=performance.now();const update=()=>{const s=Math.min(30,Math.floor((performance.now()-started)/1000));status.textContent='녹음 중 · 00:'+String(s).padStart(2,'0')+' / 00:30';};update();return setInterval(update,200);}
// Each practice surface owns one capture. Late permission grants and delayed
// stop events must never touch a replacement recording or another owner's UI.
function createStudyRecorder(status){
 let active=null;
 function release(session){
  if(active===session)active=null;
  clearTimeout(session.timer);
  clearInterval(session.clock);
  session.stream?.getTracks().forEach(track=>track.stop());
  session.stream=null;
 }
 function stop(){
  if(active?.recorder?.state==='recording')active.recorder.stop();
 }
 function dispose(){
  const session=active;
  if(!session)return;
  active=null;
  try{if(session.recorder?.state==='recording')session.recorder.stop()}
  finally{release(session)}
 }
 async function start(valid,prepare,finish){
  if(active)return false;
  const session=active={};
  try{
   session.stream=await navigator.mediaDevices.getUserMedia({audio:true});
   if(active!==session||!valid()){release(session);return false}
   prepare();
   const chunks=[],recorder=session.recorder=new MediaRecorder(session.stream);
   recorder.ondataavailable=e=>{if(e.data.size)chunks.push(e.data)};
   recorder.onstop=()=>{
    if(active!==session)return;
    release(session);
    finish(new Blob(chunks,{type:recorder.mimeType}),Date.now()-started);
   };
   const started=Date.now();
   recorder.start();
   session.clock=startRecordingClock(status);
   session.timer=setTimeout(()=>{if(active===session)stop()},29000);
   return true;
  }catch(error){
   const current=active===session;
   release(session);
   if(current)throw error;
   return false;
  }
 }
 return {start,stop,dispose,get state(){return active?.recorder?.state},get capturing(){return !!active?.recorder}};
}

function paintRecordButton(b,recording=false,again=false){b.classList.add('practice-record');b.dataset.recording=recording?'true':'false';const label=recording?'녹음 종료':again?'다시 녹음':'녹음';b.replaceChildren(make('span','practice-record-label',label));b.setAttribute('aria-label',label);b.title=label;}
function pronunciationBand(n){if(typeof n!=='number'||!Number.isFinite(n))return null;return n>=95?0:n>=85?1:n>=75?2:n>=60?3:n>=40?4:5;}
const pronunciationComments=[
 ['Excellent!','매우 자연스러운 발음이에요.','말의 흐름이 매우 자연스러워요.','원문을 매우 충실하게 읽었어요.'],
 ['Very good!','발음이 명확해요.','말의 흐름이 명확하고 매끄러워요.','원문을 대부분 정확히 읽었어요.'],
 ['Good effort!','조금만 다듬으면 더 자연스러워요.','조금만 다듬으면 더 매끄럽게 읽을 수 있어요.','원문과 비교하며 빠진 부분을 확인해 보세요.'],
 ['Keep practicing!','해당 단어의 발음을 다시 연습해 보세요.','문장을 의미 단위로 나누어 다시 읽어 보세요.','빠뜨린 단어를 확인하고 문장을 다시 읽어 보세요.'],
 ['Needs more practice','원어민 음성을 천천히 듣고 따라 해 보세요.','원어민 음성을 천천히 듣고 말의 흐름을 따라 해 보세요.','원문을 한 문장씩 확인하며 읽어 보세요.'],
 ['Try again','음절을 나누어 천천히 발음해 보세요.','짧은 구절로 나누어 천천히 다시 읽어 보세요.','원문을 한 단어씩 확인하며 다시 읽어 보세요.']
];
function groupedPronunciationTips(tips){const groups=new Map(),other=[];for(const value of tips||[]){const text=String(value).replace(/\s*\(\s*\d+(?:\.\d+)?\s*\/\s*100\s*\)/g,'');const ix=text.indexOf(' — ');if(ix<0){if(!other.includes(text))other.push(text);continue}const names=text.slice(0,ix).trim(),advice=text.slice(ix+3).trim();if(!groups.has(advice))groups.set(advice,new Set());for(const name of names.split(',').map(x=>x.trim()).filter(Boolean))groups.get(advice).add(name)}return [...Array.from(groups,([advice,names])=>Array.from(names).join(', ')+' — '+advice),...other]}
function renderPronunciationFeedback(feedback,data,previous){
 feedback.replaceChildren(make('h3','','발음 피드백'));feedback.classList.add('pronunciation-results');
 const metrics=data.metrics||{},summary=make('div','pronunciation-summary'),details=make('details','pronunciation-details'),detailList=make('div','pronunciation-detail-list');
 details.append(make('summary','','평가 자세히 보기'),detailList);
 for(const [key,label,column] of [['accuracy','발음 정확도',1],['fluency','유창성',2],['completeness','완성도',3]]){
  const band=pronunciationBand(metrics[key]);if(band===null)continue;const comment=pronunciationComments[band],row=make('div','pronunciation-comment');
  row.dataset.band=String(band);row.append(make('span','pronunciation-label',label),make('span','pronunciation-band',comment[0]));summary.append(row);
  const detail=make('div','pronunciation-metric-detail');detail.append(make('span','pronunciation-label',label),make('p','',comment[column]));detailList.append(detail);
 }
 if(summary.children.length)feedback.append(summary);
 const before=pronunciationBand(previous?.accuracy),after=pronunciationBand(metrics.accuracy);
 if(before!==null&&after!==null){const text=after<before?'이전보다 발음이 좋아졌어요.':after===before?'이전과 비슷한 발음 수준을 유지하고 있어요.':'이번에는 발음이 이전보다 덜 명확하게 인식됐어요.';feedback.append(make('p','pronunciation-comparison',text))}
 const tips=groupedPronunciationTips(data.tips);
 function tipRow(tip,compact){
  const row=make('div','pronunciation-tip'),ix=tip.indexOf(' — ');let advice=tip;
  if(ix>=0){const names=tip.slice(0,ix).split(',').map(x=>x.trim()).filter(Boolean);const shown=compact?names.slice(0,4):names;row.append(make('p','pronunciation-tip-words',shown.join(' · ')+(shown.length<names.length?' 외 '+(names.length-shown.length)+'개':'')));advice=tip.slice(ix+3)}
  row.append(make('p','pronunciation-tip-advice',advice));return row;
 }
 if(tips.length){const focus=make('section','pronunciation-focus');focus.append(make('h4','','이번 연습의 핵심'));for(const tip of tips.slice(0,3))focus.append(tipRow(tip,true));feedback.append(focus);
  const needsFull=tips.length>3||tips.slice(0,3).some(t=>t.includes(' — ')&&t.split(' — ')[0].split(',').length>4);
  if(needsFull){const more=make('details','pronunciation-details');more.append(make('summary','','전체 개선 팁 보기 ('+tips.length+'개)'));for(const tip of tips)more.append(tipRow(tip,false));feedback.append(more)}
 }
 if(detailList.children.length)feedback.append(details);
 feedback.append(make('p','tiny','자동 평가 결과는 실제 발음과 차이가 있을 수 있습니다.'));
}
function confirmPronunciationTransfer(){return requestStudyNotice('shadowing')}
function openParallelReading(title,text){
 const epoch=learningOpen(title,'practice'),identity=qaIdentity();let dead=false,busy=null,speechEnabled=false,player=null;const rows=[],toolbars=[],chooser=shadowSegmentNavigation('문단');let listeningText='',listeningKey='',highlight=null,highlightOffset=0,wordMode=null,selectedRow=null,dock=null,seekControl=null,dockListen=null,dockRecord=null,dockFeedback=null,dockAudio=null;
 const panel=make('div','learning-practice parallel-reading');learningBody.append(panel);const anchor=make('div','reading-anchor');anchor.tabIndex=-1;panel.append(anchor);
 const {speed,volume,voice}=createStudyAudioSettings();
 const speechStatus=make('p','message');const supported=true;
 const releaseVoiceOptions=bindStudyVoiceOptions(voice,true);
 function current(){return !dead&&epoch===learningEpoch&&identity===qaIdentity()}
 function paint(){chooser.disabled=!!busy;const state=player?.state||'idle';for(const t of toolbars){t.pause.disabled=state!=='playing';t.resume.disabled=!!busy||state!=='paused';t.stop.disabled=state==='idle'}for(const r of rows)r.update();if(selectedRow&&dockListen){for(const [proxy,actual] of [[dockListen,selectedRow.listen],[dockRecord,selectedRow.record],[dockFeedback,selectedRow.assess]]){proxy.disabled=actual.disabled;proxy.textContent=actual.textContent;proxy.setAttribute('aria-label',actual.getAttribute('aria-label')||actual.textContent.trim());proxy.title=proxy.getAttribute('aria-label')}dockAudio.disabled=selectedRow.audio.hidden||!!busy;dockAudio.textContent=selectedRow.audio.paused?'녹음 듣기':'녹음 일시정지';}}
 function pauseRecordings(except){for(const r of rows)if(r.audio!==except)r.audio.pause()}
 function speak(t,reader,base,key){if(!supported||busy||!current())return;pauseRecordings();player?.stop();highlight?.clear();highlight=reader;highlightOffset=base;listeningKey=key;listeningText=t;speechStatus.textContent='';player.start(t)}
 if(supported)player=createSelectableSpeech({allowDeviceFallback:true,onProgress:(...args)=>seekControl?.update(...args),synth:window.speechSynthesis||{cancel(){}},createUtterance:t=>new SpeechSynthesisUtterance(t),configure:u=>{u.lang='en-US';u.rate=Number(speed.value);u.volume=Number(volume.value)/100;const vs=speechSynthesis.getVoices().filter(v=>/^en[-_]/i.test(v.lang));u.voice=vs.find(v=>v.voiceURI===voice.value)||vs.find(v=>v.lang==='en-US')||vs[0]||null;if(u.voice)u.lang=u.voice.lang},onState:state=>{paint();if(wordMode)wordMode.disabled=state!=='idle'},onWord:pos=>highlight?.show(pos==null?null:highlightOffset+pos),wordMode:()=>!!wordMode?.checked,onNoBoundary:()=>{if(current())speechStatus.textContent='이 음성은 단어 위치를 제공하지 않습니다. 정지 후 단어별 동기화 모드를 선택해 다시 재생해 주세요.'},onComplete:()=>{if(current())gardenCredit('listen',listeningText,identity)},onError:()=>{if(current())speechStatus.textContent='음성 재생에 실패했습니다. 다시 시도해 주세요.'}},voice,speed,volume,speechStatus);
 function toolbar(top){const box=make('div','passage-toolbar'),actions=make('div','learning-actions');const pause=speechControlIcon('pause','일시정지',()=>player?.pause()),resume=speechControlIcon('play','이어 듣기',()=>player?.resume()),stop=speechControlIcon('stop','정지',()=>player?.stop());actions.append(pause,resume,stop);box.append(actions);toolbars.push({pause,resume,stop});if(top){const controls=make('div','learning-controls'),sl=make('label','','속도'),vl=make('label','','음량'),el=make('label','','영어 음성');sl.append(speed);vl.append(volume);el.append(voice);controls.append(sl,vl);controls.append(el);box.append(controls);wordMode=speechWordMode(box);box.append(speechStatus)}return box}
 const legacy=toolbar(true),actions=legacy.querySelector('.learning-actions'),controls=legacy.querySelector('.learning-controls');
 chooser.onchange=()=>{selectedRow=rows[Number(chooser.value)]||null;selectedRow?.mark();paint()};
 dockListen=button('▶ 듣기','secondary',()=>selectedRow?.listen.click());dockRecord=button('녹음','secondary',()=>selectedRow?.record.click());dockFeedback=button('Feedback','secondary',()=>selectedRow?.assess.click());dockAudio=button('녹음 듣기','secondary',()=>{const audio=selectedRow?.audio;if(!audio||audio.hidden)return;if(audio.paused)audio.play().catch(()=>{});else audio.pause();paint()});for(const b of [dockListen,dockRecord,dockFeedback,dockAudio])b.disabled=true;
 for(const b of [dockAudio,dockFeedback,...actions.querySelectorAll('[data-speech-action]')])b.dataset.studySecondary='';studyIcon(dockListen,'play','듣기');studyIcon(dockRecord,'mic','녹음');actions.prepend(dockListen);actions.append(dockRecord,dockAudio,dockFeedback);
 dock=buildStudyDock('Shadowing',actions,speed.parentElement,[controls,wordMode.parentElement],[chooser,speechStatus]);dock.classList.add('shadow-control-dock');dock.dataset.studyTitle='Shadowing · '+title;seekControl=diarySeekControl(dock);seekControl.bind(player);panel.append(dock);offerStudyDock(dock);
 function chooseRow(entry){dockReader(dock);selectedRow=entry;chooser.value=String(rows.indexOf(entry));paint()}
 const paragraphs=String(text||'').split(/\r?\n\s*\r?\n|\r?\n/).map(p=>p.trim()).filter(Boolean);
 for(const [i,p] of paragraphs.entries()){
  const row=make('section','reading-row'),left=make('div','reading-copy'),right=make('div','shadow-panel');const passage=make('p','learning-passage',p);left.append(make('p','tiny','Paragraph '+(i+1)),passage);right.append(make('h3','','따라 말하기 연습'));row.append(left,right);panel.append(row);
  const partRanges=/[A-Za-z]/.test(p)&&!/[가-힣]/.test(p)?speechSlices(p,500,45):[],parts=partRanges.map(r=>r.text),reader=parts.length?speechHighlighter(passage):null;
  if(!parts.length){right.append(make('p','tiny','영어 연습 문장이 없습니다.'));continue}
  const select=shadowSegmentNavigation('연습 구간',parts.length);right.append(select);
  const audio=make('audio');audio.controls=true;audio.hidden=true;audio.preload='none';audio.volume=Number(volume.value)/100;audio.playbackRate=Number(speed.value);const status=make('p','message'),feedback=make('div','learning-feedback'),actions=make('div','learning-actions');const recorder=createStudyRecorder(status);let recordingPart=0,pending=false;const recordings=new Map();
  const selected=()=>Number(select.value)||0;const state=()=>recordings.get(selected());
  const listen=button('▶ 듣기','secondary',()=>{chooseRow(entry);const t=parts[selected()];const key=i+':'+selected();if(listeningKey===key&&player?.state==='playing')player.pause();else if(listeningKey===key&&player?.state==='paused')player.resume();else speak(t,reader,partRanges[selected()].start,key)});
  const record=button('● 녹음','secondary',async()=>{if(recorder?.state==='recording'){recorder.stop();return}if(busy||!current())return;chooseRow(entry);if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder){status.textContent='HTTPS 및 마이크 권한을 확인해 주세요.';return}busy=entry;pending=true;paint();try{player?.stop();pauseRecordings();if(!await recorder.start(current,()=>{recordingPart=selected();entry.mark()},(blob,elapsed)=>{pending=false;if(busy===entry)busy=null;if(!current())return;const prior=recordings.get(recordingPart);if(prior?.url)URL.revokeObjectURL(prior.url);recordings.set(recordingPart,{blob,url:URL.createObjectURL(blob),previous:prior?.metrics||prior?.previous});if(blob.size>100&&elapsed>=2000)gardenCredit('shadow',parts[recordingPart],identity);status.textContent='';showPart();paint()}))return;pending=false;paint()}catch(e){pending=false;if(busy===entry)busy=null;if(current()){status.textContent='마이크를 사용할 수 없습니다.';paint()}}});
  const assess=button('Feedback','secondary',async()=>{const item=state(),part=selected();if(!item?.blob||!speechEnabled||busy||!current())return;chooseRow(entry);busy=entry;paint();if(!await confirmPronunciationTransfer()||!current()){if(busy===entry)busy=null;if(current())paint();return;}status.textContent='발음 분석 중…';try{const encoded=await recordingWav(item.blob);if(!current())return;const data=await learningApi('pronunciation',{reference:parts[part],audio:encoded,consent:true});if(!current())return;item.result=data;item.metrics=data.metrics;showFeedback(item);status.textContent=''}catch(e){if(current())status.textContent=e.message}finally{if(busy===entry)busy=null;if(current())paint()}});
  function showFeedback(item){feedback.replaceChildren();if(item?.result)renderPronunciationFeedback(feedback,item.result,item.previous)}
  function showPart(){audio.pause();const item=state();if(item?.url){audio.src=item.url;audio.hidden=false}else{audio.removeAttribute('src');audio.load();audio.hidden=true}showFeedback(item)}
  const entry={audio,listen,record,assess,mark(){markShadowSource([passage],parts[selected()])},update(){const recording=recorder?.state==='recording';select.disabled=!!busy;listen.disabled=!!busy||!supported;record.disabled=!!busy&&!(busy===entry&&recording&&!pending);paintRecordButton(record,recording,!!state()?.blob);listen.textContent=listeningKey===i+':'+selected()&&player?.state==='playing'?'Ⅱ 일시정지':listeningKey===i+':'+selected()&&player?.state==='paused'?'▶ 이어 듣기':'▶ 듣기';assess.disabled=!!busy||!state()?.blob||!speechEnabled;assess.title=speechEnabled?'':'발음 평가 서비스 준비 중';audio.controls=!busy},dispose(){recorder.dispose();audio.pause();audio.removeAttribute('src');for(const item of recordings.values())if(item.url)URL.revokeObjectURL(item.url);recordings.clear()}};
  rows.push(entry);chooser.setCount(rows.length);if(!selectedRow)selectedRow=entry;select.onchange=()=>{if(busy)return;chooseRow(entry);player?.stop();entry.mark();status.textContent='';showPart();paint()};audio.addEventListener('play',()=>{if(busy){audio.pause();return}chooseRow(entry);player?.stop();pauseRecordings(audio);paint()});audio.addEventListener('pause',paint);audio.addEventListener('ended',paint);actions.append(listen,record,assess);right.append(actions,audio,status,feedback);
 }
 const readDone=make('div','garden-read');readDone.append(button('읽기 완료 ✓','secondary',()=>{gardenCredit('read',text,identity);readDone.querySelector('button').disabled=true}));panel.append(readDone);const bottom=make('div','bottom-tools');bottom.append(button('↑ Move to top','secondary',()=>{learningDialog.scrollTo({top:0,behavior:'smooth'});anchor.focus({preventScroll:true})}));panel.append(bottom);
 volume.oninput=()=>{for(const r of rows)r.audio.volume=Number(volume.value)/100};speed.onchange=()=>{for(const r of rows)r.audio.playbackRate=Number(speed.value)};
 activePractice={dispose(){dead=true;undockReader(dock);player?.stop();for(const r of rows)r.dispose();releaseVoiceOptions()}};paint();learningApi('pronunciation').then(d=>{if(!current())return;speechEnabled=!!d.enabled;paint()}).catch(()=>{});
}

function sharedRecordingPlayer(parent,itemId,recording){
 if(!recording)return;parent.append(make('p','tiny','Student recording · '+qaTimestamp(recording.created)),make('p','tiny',recording.reference));const audio=make('audio');audio.controls=true;audio.preload='none';audio.src='/api/studio/shared-recording/'+encodeURIComponent(itemId)+'?audio=1&v='+encodeURIComponent(recording.created);audio.setAttribute('aria-label','학생 녹음');parent.append(audio);
}
function studentRecordingShare(panel,item,identity,getBlob,getText,isCurrent){
 const box=make('div','shared-recording-box'),saved=make('div'),status=make('p','message');let busy=false,metadata=null,touched=false;const path='studio/shared-recording/'+encodeURIComponent(item.id);const valid=()=>isCurrent()&&identity===qaIdentity()&&canUseVocabulary()&&panel.isConnected;
 const share=button('Share recording with teacher · 선생님에게 공유','secondary',async()=>{const blob=getBlob(),text=getText();if(!valid()||!blob||busy)return;if(!confirm('이 녹음을 선생님과 공유할까요? 이 노트/스크랩의 이전 공유 녹음은 새 녹음으로 교체됩니다. 언제든지 삭제할 수 있습니다.'))return;busy=true;touched=true;refresh();status.textContent='녹음 저장 중…';try{const encoded=await recordingWav(blob);if(!valid())return;const r=await api(path,{action:'share',consent:true,reference:text,audio:encoded});if(!valid())return;metadata=r.recording;paint();status.textContent='선생님에게 공유되었습니다.'}catch(e){if(valid())status.textContent=e.message}finally{busy=false;if(valid())refresh()}});
 function refresh(){share.disabled=busy||!getBlob()||local;share.hidden=!getBlob()}
 function paint(){saved.replaceChildren();if(!metadata)return;sharedRecordingPlayer(saved,item.id,metadata);saved.append(button('공유 녹음 삭제','secondary',async()=>{if(!valid()||busy||!confirm('선생님과 공유한 녹음을 삭제할까요?'))return;busy=true;touched=true;refresh();try{await api(path,{action:'delete'});if(valid()){metadata=null;paint();status.textContent='공유 녹음이 삭제되었습니다.'}}catch(e){if(valid())status.textContent=e.message}finally{busy=false;if(valid())refresh()}}))}
 box.append(make('p','tiny','녹음은 공유 버튼을 눌렀을 때만 선생님에게 저장됩니다. (항목당 최신 녹음 1개)'),share,saved,status);panel.append(box);refresh();if(!local)api(path).then(r=>{if(valid()&&!touched){metadata=r.recording;paint()}}).catch(e=>{if(valid())status.textContent=e.message});return refresh;
}
function openPractice(title,text,examples=[],paragraphMode=false,allowShadow=false,inlineParent=null,shareItem=null,shadowByDefault=false,diaryDay=null,options={}){if(paragraphMode)return openParallelReading(title,text);const documentMode=Array.isArray(options.sourceRanges),inline=!!inlineParent,epoch=inline?learningEpoch:learningOpen(title,'practice'),identity=qaIdentity();let speechReady=false,assessing=false;const current=()=>!dead&&identity===qaIdentity()&&(!options.isCurrent||options.isCurrent())&&(inline?panel.isConnected&&(canUseVocabulary()||identity==='teacher'):epoch===learningEpoch);let refreshSharedRecording=()=>{};let listeningText='',blob=null,url=null,dead=false,recordingText='',previousAssessments=new Map();const panel=make('div','learning-practice'+(inline?' inline-study shadow-inline':'')+(diaryDay?' diary-speech-compact':''));(inlineParent||learningBody).append(panel);if(inline&&!documentMode)panel.append(make('h3','',diaryDay?'Shadowing':'Shadowing · 듣기 · 녹음 · Feedback'));const source=make('p','learning-passage',text),liveRoots=options.liveSource?.length?options.liveSource:null;if(!liveRoots)panel.append(source);const units=documentMode?options.sourceRanges:practiceUnits(text,examples,false).flatMap(u=>speechSegments(u.text,150,28).map(t=>({text:t}))),candidates=units.map(u=>u.text);const select=shadowSegmentNavigation('연습 구간',units.length);const selectedUnit=()=>units[Number(select.value)],selectedText=()=>selectedUnit()?.text||'';const selectedOffset=()=>documentMode?selectedUnit()?.start??null:null;panel.append(select);const selectedPassage=make('p','learning-selected-passage',liveRoots?'':selectedText());selectedPassage.hidden=true;panel.append(selectedPassage);const liveHighlight=visibleSpeechHighlighter(liveRoots||[source],text),sourceReader=liveRoots?null:speechHighlighter(source);let reader=sourceReader,readerBase=0;function markCurrent(){markShadowSource(liveRoots||[source],selectedText(),documentMode?text:null,selectedOffset())}function selectReader(t){reader?.clear();if(liveRoots||(!String(text).includes(t)&&String(text).replace(/\s/gu,'').includes(t.replace(/\s/gu,'')))){readerBase=0;reader={clear:liveHighlight.clear,show:pos=>liveHighlight.show(pos,t,selectedOffset())};selectedPassage.hidden=true;return}readerBase=String(text).indexOf(t);selectedPassage.hidden=readerBase>=0;if(readerBase>=0)reader=sourceReader;else{readerBase=0;selectedPassage.textContent=t;reader=speechHighlighter(selectedPassage)}}selectReader(selectedText());if(!candidates.length){panel.append(make('p','tiny','영어 문장이 없습니다.'));return}const controls=make('div','learning-controls');const {speed,volume,voice}=createStudyAudioSettings();const vl=make('label','','음량');vl.append(volume);const spl=make('label','','속도');spl.append(speed);controls.append(spl,vl);panel.append(controls);const voiceLabel=make('label','','영어 음성');voiceLabel.append(voice);panel.append(voiceLabel);const shadowToggle=make('input');shadowToggle.type='checkbox';shadowToggle.style.width='auto';shadowToggle.checked=false;if(allowShadow){const shadowLabel=make('label','check');shadowLabel.append(shadowToggle,make('span','','음성을 들으며 동시에 따라 말하기 (이어폰 권장)'));panel.append(shadowLabel,make('p','tiny','스피커 소리가 녹음에 섞이면 평가가 부정확할 수 있습니다. 정확한 발음 평가에는 음성을 끄고 따로 녹음하세요.'))}const wordMode=speechWordMode(panel);const releaseVoiceOptions=bindStudyVoiceOptions(voice,true);const status=make('p','message'),actions=make('div','learning-actions'),feedback=make('div','learning-feedback'),audio=make('audio');audio.controls=true;audio.hidden=true;audio.preload='none';function resetFeedback(){feedback.replaceChildren();if(diaryDay){feedback.append(make('h3','','Feedback'),make('p','tiny','녹음 후 발음 피드백을 누르면 맞춤 발음 피드백을 볼 수 있어요.'))}}resetFeedback();const recorder=createStudyRecorder(status);const speakSupported=true;let player=null,seekControl=null;const listen=diaryDay?speechControlIcon('play','듣기',()=>{if(player?.state==='playing')player.pause();else if(player?.state==='paused'){if(!inline||activateInlineStudy(panel))player.resume()}else startListening(selectedText())}):button('▶ 듣기','secondary',()=>{if(listen.closest('.study-single-row')&&player?.state==='playing')player.pause();else if(listen.closest('.study-single-row')&&player?.state==='paused'){if(!inline||activateInlineStudy(panel))player.resume()}else startListening(selectedText())}),pause=speechControlIcon('pause','일시정지',()=>player?.pause()),resume=speechControlIcon('play','이어 듣기',()=>{if(!inline||activateInlineStudy(panel))player?.resume()}),stop=speechControlIcon('stop','정지',()=>{if((diaryDay||documentMode)&&recorder?.state==='recording')recorder.stop();player?.stop();if(diaryDay||documentMode)audio.pause()});function paintPlayback(state){pause.disabled=state!=='playing';resume.disabled=state!=='paused';stop.disabled=state==='idle'&&!((diaryDay||documentMode)&&recorder?.state==='recording');wordMode.disabled=state!=='idle';if(diaryDay){const label=state==='playing'?'일시정지':state==='paused'?'이어 듣기':'듣기';listen.setAttribute('aria-label',label);listen.dataset.speechAction=state==='playing'?'pause':'play';listen.title=label;listen.querySelector('path')?.setAttribute('d',state==='playing'?'M6 4h4v16H6zM14 4h4v16h-4z':'M7 4.5 20 12 7 19.5z')}else studyIcon(listen,state==='playing'?'pause':'play',state==='playing'?'일시정지':state==='paused'?'이어 듣기':'듣기')}paintPlayback('idle');if(speakSupported)player=createSelectableSpeech({allowDeviceFallback:!!diaryDay||!!options.seek,onProgress:(diaryDay||options.seek)?(...args)=>seekControl?.update(...args):undefined,synth:window.speechSynthesis||{cancel(){}},createUtterance:t=>new SpeechSynthesisUtterance(t),configure:u=>{u.lang='en-US';u.rate=Number(speed.value);u.volume=Number(volume.value)/100;const vs=speechSynthesis.getVoices().filter(v=>/^en[-_]/i.test(v.lang));u.voice=vs.find(v=>v.voiceURI===voice.value)||vs.find(v=>v.lang==='en-US')||vs[0]||null;if(u.voice)u.lang=u.voice.lang},onState:paintPlayback,onWord:pos=>reader.show(pos==null?null:readerBase+pos),wordMode:()=>wordMode.checked,onNoBoundary:()=>{if(!dead)status.textContent='이 음성은 단어 위치를 제공하지 않습니다. 정지 후 단어별 동기화 모드를 선택해 다시 재생해 주세요.'},onComplete:()=>{if(!dead&&identity===qaIdentity())gardenCredit('listen',listeningText,identity)},onError:()=>{if(!dead)status.textContent='음성 재생에 실패했습니다. 다시 시도해 주세요.'}},voice,speed,volume,status);function startListening(t){if(!current()||(inline&&!activateInlineStudy(panel)))return;if(!player){status.textContent='이 브라우저는 영어 음성 재생을 지원하지 않습니다.';return}if(recorder?.state==='recording'||record.disabled)return;audio.pause();status.textContent='';listeningText=t;player.stop();selectReader(t);player.start(t)}select.onchange=()=>{if(!current()||(inline&&!activateInlineStudy(panel)))return;player?.stop();selectReader(selectedText());markCurrent();if(documentMode)dockReader(shadowDock);resetFeedback();if(blob){audio.pause();audio.removeAttribute('src');audio.load();audio.hidden=true;if(url)URL.revokeObjectURL(url);url=null;blob=null;assess.disabled=true;refreshSharedRecording();}status.textContent=''};const record=button('● 녹음','secondary',async()=>{if(recorder?.state==='recording'){recorder.stop();return}if(!current()||(inline&&!activateInlineStudy(panel)))return;if(!navigator.mediaDevices?.getUserMedia||!window.MediaRecorder){status.textContent='이 기기에서는 녹음을 지원하지 않습니다. HTTPS와 마이크 권한을 확인해 주세요.';return}if(selectedText().length>500){status.textContent='500자 이하 연습 구간을 선택해 주세요.';return}record.disabled=true;select.disabled=true;listen.disabled=true;try{player?.stop();audio.pause();
if(!await recorder.start(current,()=>{recordingText=selectedText();markCurrent()},(recording,elapsed)=>{player?.stop();if(diaryDay||documentMode)stop.disabled=true;shadowToggle.disabled=false;voice.disabled=false;if(!current())return;if(url)URL.revokeObjectURL(url);blob=recording;if(blob.size>100&&elapsed>=2000)gardenCredit('shadow',recordingText,identity);url=URL.createObjectURL(blob);audio.src=url;audio.hidden=false;paintRecordButton(record,false,true);select.disabled=false;record.disabled=false;listen.disabled=false;assess.disabled=!blob.size||(!diaryDay&&!speechReady);refreshSharedRecording();status.textContent=blob.size?'':'녹음이 비어 있어요. 다시 녹음해 주세요.';resetFeedback()}))return;if(diaryDay||documentMode)stop.disabled=false;refreshSharedRecording();select.disabled=true;listen.disabled=true;shadowToggle.disabled=true;voice.disabled=true;if(allowShadow&&shadowToggle.checked){listeningText=recordingText;selectReader(recordingText);player?.start(recordingText);}paintRecordButton(record,true);record.disabled=false;assess.disabled=true;}catch(e){if(current()){status.textContent='마이크를 사용할 수 없습니다.';record.disabled=false;select.disabled=false;listen.disabled=false}}});const assess=button(diaryDay||documentMode?'발음 피드백':inline?'Feedback':'발음 피드백','secondary speech-feedback-action',async()=>{if(!blob?.size||assessing||recorder?.state==='recording'||(!diaryDay&&!speechReady)||!current()||(inline&&!activateInlineStudy(panel)))return;assessing=true;assess.disabled=true;record.disabled=true;select.disabled=true;if(!await confirmPronunciationTransfer()||!current()){assessing=false;if(current()){assess.disabled=false;record.disabled=false;select.disabled=false}return;}status.textContent='발음 분석 중…';try{const encoded=await recordingWav(blob);if(!current())return;const data=await learningApi('pronunciation',{reference:recordingText,audio:encoded,consent:true});if(!current())return;speechReady=true;renderPronunciationFeedback(feedback,data,previousAssessments.get(recordingText));previousAssessments.set(recordingText,data.metrics);status.textContent=''}catch(e){if(current())status.textContent=e.message||'발음 평가를 완료하지 못했어요. 다시 시도해 주세요.'}finally{assessing=false;if(current()){assess.disabled=!blob?.size||recorder?.state==='recording'||(!diaryDay&&!speechReady);record.disabled=false;select.disabled=false}}});assess.disabled=true;paintRecordButton(record);if(diaryDay){actions.append(record,stop,listen,assess);}else{for(const b of [pause,resume,assess])b.dataset.studySecondary='';actions.append(listen,pause,resume,stop,record,assess);}panel.append(actions,audio,status,feedback);const diaryResults=diaryDay?make('div','learning-actions diary-recording-actions'):null;if(diaryDay){panel.insertBefore(actions,controls);controls.append(speed.parentElement);const toolbar=make('div','diary-playback-toolbar');panel.insertBefore(toolbar,actions);toolbar.append(actions,controls);seekControl=diarySeekControl(toolbar);seekControl.bind(player);panel.insertBefore(audio,status);panel.insertBefore(diaryResults,status);diaryResults.append(assess);record.classList.add('diary-record-icon');}if(shadowByDefault)panel.append(make('p','tiny',documentMode?'녹음은 현재 연습에만 보관됩니다. 구간을 변경하거나 닫으면 삭제됩니다.':'녹음과 발음 피드백은 나만 볼 수 있으며 게시판에 공유되지 않아요.'));if(diaryDay&&identity.startsWith('student:')){
 const saveRecording=button('녹음 저장','secondary',async()=>{
  if(!blob||recorder?.state==='recording'||!current())return;
  if(!confirm('이 녹음을 7 Days of Beatitudes에 비공개로 저장할까요?'))return;
  const captured=blob,reference=recordingText;saveRecording.disabled=true;
  try{const encoded=await recordingWav(captured);if(!current()||captured!==blob)return;const d=await studioJsonRequest('student/diary/recordings',{action:'save',day:diaryDay,entry_id:options.diaryEntryId||diaryDay,reference,audio:encoded,consent:true},undefined,{noStore:true,failureMessage:'녹음을 저장하지 못했어요.'});if(current())panel.closest('#studentJournalPage,dialog')?.querySelector('.diary-saved-recordings')?.dispatchEvent(new CustomEvent('diary-recordings-changed',{detail:{day:diaryDay,entry_id:options.diaryEntryId||diaryDay,items:d.items}}));if(current()&&captured===blob){status.textContent='7 Days of Beatitudes에 녹음이 저장되었어요.';saveRecording.dataset.saved='1'}}
  catch(err){if(current())status.textContent=err.message}
  finally{if(current())saveRecording.disabled=!blob||recorder?.state==='recording'||saveRecording.dataset.saved==='1'}
 });
 saveRecording.disabled=true;(diaryResults||actions).prepend(saveRecording);
 let previousBlob=null;refreshSharedRecording=()=>{if(previousBlob!==blob){previousBlob=blob;delete saveRecording.dataset.saved}saveRecording.disabled=!blob||recorder?.state==='recording'||saveRecording.dataset.saved==='1'};
}if(!shadowByDefault&&shareItem&&identity.startsWith('student:'))refreshSharedRecording=studentRecordingShare(panel,shareItem,identity,()=>recorder?.state==='recording'?null:blob,()=>recordingText,current);volume.oninput=()=>audio.volume=Number(volume.value)/100;audio.volume=.8;speed.onchange=()=>audio.playbackRate=Number(speed.value);audio.playbackRate=1;audio.addEventListener('play',()=>{if(inline&&!activateInlineStudy(panel)){audio.pause();return}dockReader(shadowDock);player?.stop()});const shadowDock=diaryDay?panel.querySelector('.diary-playback-toolbar'):make('div','reader-control-dock');shadowDock.classList.add('reader-control-dock','shadow-control-dock');shadowDock.setAttribute('role','region');shadowDock.setAttribute('aria-label','Shadowing controls');if(!diaryDay)panel.insertBefore(shadowDock,audio);
 const top=make('div','reader-dock-row');shadowDock.prepend(top);top.append(actions,spl,voiceLabel);
 const settings=studyDockSettings(shadowDock,top);settings.append(vl);
 const wordLabel=wordMode.closest('label');if(wordLabel)settings.append(wordLabel);
 controls.remove();shadowDock.dataset.studyTitle='Shadowing · '+title;shadowDock.append(audio,status);if(!diaryDay&&options.seek){seekControl=diarySeekControl(shadowDock);seekControl.bind(player);}if(diaryResults)shadowDock.append(diaryResults);offerStudyDock(shadowDock);actions.addEventListener('click',e=>{if(e.target.closest('button')&&current()&&(!inline||activeInlineStudy===panel))dockReader(shadowDock)});const control={suspend(){undockReader(shadowDock);player?.stop();reader?.clear();audio.pause();if(recorder?.state==='recording')recorder.stop();else if(!recorder.capturing){recorder.dispose();record.disabled=false;select.disabled=false;listen.disabled=false}},dispose(){dead=true;undockReader(shadowDock);player?.stop();reader?.clear();recorder.dispose();audio.pause();audio.removeAttribute('src');if(url)URL.revokeObjectURL(url);releaseVoiceOptions()}};if(inline)registerInlineStudy(panel,control);else activePractice=control;if(documentMode)markCurrent();speechReady=false;(inline?inlineAssessment():learningApi('pronunciation')).then(d=>{if(!current())return;speechReady=!!d.enabled;assess.disabled=assessing||!blob?.size||recorder?.state==='recording'||(!diaryDay&&!speechReady);if(!speechReady){assess.title='발음 평가 서비스 준비 중';if(!diaryDay)assess.textContent='발음 평가 준비 중'}}).catch(()=>{if(current()&&diaryDay){assess.disabled=assessing||!blob?.size||recorder?.state==='recording';assess.title='Feedback을 눌러 발음 평가를 다시 시도해 주세요.'}});return panel;}
let studentMaterialEpoch=0,studentMaterialData=null,studentMaterialSelected='',studentMaterialURL='',studentMaterialDetailEpoch=0,studentMaterialPage=1,studentMaterialSearchTimer;
function releaseMaterialPreview(){disposeInlineStudy($('#studentMaterialPreview'));$('#studentMaterialPreview').replaceChildren();if(studentMaterialURL){URL.revokeObjectURL(studentMaterialURL);studentMaterialURL=''}}
function clearStudentMaterials(){studentMaterialEpoch++;studentMaterialDetailEpoch++;studentMaterialPage=1;clearTimeout(studentMaterialSearchTimer);studentMaterialData=null;studentMaterialSelected='';releaseMaterialPreview();$('#studentMaterialsList').replaceChildren();$('#studentMaterialsSearch').value=''}
async function openMaterials(owner='',target=''){const identity=qaIdentity();if(identity==='teacher'){if(owner)await openTeacherMaterials(owner,target);return}if(!identity.startsWith('student:'))return;if(learningDialog.open)learningDialog.close();if(currentStudioView!=='studentMaterialsPage'){clearStudentMaterials();view('studentMaterialsPage')}if(target)studentMaterialSelected=target;await refreshStudentMaterials(!!target)}
function appendMaterialPager(list,page,pages,change){if(pages<=1)return;const bar=make('div','board-actions');lessonPager(bar,page,pages,change,false,true);list.append(bar)}
// Common content state component. Retry is explicit and only for safe read operations.
function learningContentState(kind,title,detail='',retry=null){
 const box=make('div','studio-content-state');box.dataset.state=kind;box.setAttribute('role',kind==='error'?'alert':'status');
 const heading=make('p','studio-state-title',title);box.append(heading);
 if(detail)box.append(make('p','studio-state-detail',detail));
 if(kind==='loading'){const bar=make('div','studio-state-loading');bar.setAttribute('aria-hidden','true');bar.append(make('span'),make('span'));box.append(bar)}
 if(typeof retry==='function'){const control=button('다시 시도','secondary',retry);box.append(control)}
 return box;
}
function setLearningContentState(parent,kind,title,detail='',retry=null){parent.replaceChildren(learningContentState(kind,title,detail,retry))}
async function refreshStudentMaterials(jump=false){const epoch=++studentMaterialEpoch,identity=qaIdentity();studentMaterialDetailEpoch++;if(!identity.startsWith('student:')||currentStudioView!=='studentMaterialsPage')return;releaseMaterialPreview();setLearningContentState($('#studentMaterialPreview'),'loading','수업 자료를 불러오고 있어요.');try{const q=new URLSearchParams({page:String(studentMaterialPage),q:$('#studentMaterialsSearch').value});if(jump&&studentMaterialSelected)q.set('target',studentMaterialSelected);const data=await learningApi('materials?'+q);if(epoch!==studentMaterialEpoch||identity!==qaIdentity()||currentStudioView!=='studentMaterialsPage')return;studentMaterialPage=data.page;studentMaterialData=data;paintStudentMaterials()}catch(err){if(epoch===studentMaterialEpoch&&identity===qaIdentity()&&currentStudioView==='studentMaterialsPage'){setLearningContentState($('#studentMaterialsList'),'error','수업 자료를 불러오지 못했어요.',err.message,()=>refreshStudentMaterials(jump));$('#studentMaterialPreview').replaceChildren()}}}
function paintStudentMaterials(){if(!studentMaterialData||!qaIdentity().startsWith('student:'))return;const list=$('#studentMaterialsList'),rows=studentMaterialData.items;if(!rows.some(r=>r.id===studentMaterialSelected))studentMaterialSelected=rows[0]?.id||'';list.replaceChildren();for(const r of rows){const b=button('','teacher-list-row',()=>{studentMaterialSelected=r.id;paintStudentMaterials();collapseLearningListOnMobile("studentMaterialsPage")});b.classList.toggle('selected',r.id===studentMaterialSelected);if(r.lesson_date)b.append(make('small','material-lesson-date',r.lesson_date));b.append(make('span','',r.title));list.append(b)}if(!rows.length)list.append(learningContentState('empty','수업 자료가 없어요.','새 자료가 등록되면 이곳에서 확인할 수 있어요.'));appendMaterialPager(list,studentMaterialPage,studentMaterialData.pages,page=>{studentMaterialPage=page;studentMaterialSelected='';refreshStudentMaterials()});loadSelectedStudentMaterial()}
async function loadSelectedStudentMaterial(){const epoch=++studentMaterialDetailEpoch,identity=qaIdentity(),id=studentMaterialSelected;releaseMaterialPreview();if(!id){showStudentMaterial(null);return}setLearningContentState($('#studentMaterialPreview'),'loading','수업 자료를 불러오고 있어요.');try{const d=await learningApi('materials?id='+encodeURIComponent(id));if(epoch!==studentMaterialDetailEpoch||identity!==qaIdentity()||id!==studentMaterialSelected||currentStudioView!=='studentMaterialsPage')return;studentMaterialData.annotations=d.annotations||[];showStudentMaterial(d.item)}catch(e){if(epoch===studentMaterialDetailEpoch&&identity===qaIdentity()&&id===studentMaterialSelected&&currentStudioView==='studentMaterialsPage')setLearningContentState($('#studentMaterialPreview'),'error','자료를 열지 못했어요.',e.message,()=>loadSelectedStudentMaterial())}}
async function renderDocxMaterial(r,parent,studentMode=true){const identity=qaIdentity(),box=make('div','material-docx-preview'),status=make('p','tiny','Word 문서 불러오는 중…');parent.append(status,box);try{const data=await learningApi('materials/'+encodeURIComponent(r.id)+'/docx-preview');if(!box.isConnected||identity!==qaIdentity())return;const content=make('div','learning-passage material-reading-text');for(const b of data.blocks||[]){if(b.kind==='table'){const table=make('table','material-word-table'),tbody=make('tbody');for(const row of b.rows||[]){const tr=make('tr');for(const cell of row)tr.append(make('td','',cell));tbody.append(tr)}table.append(tbody);content.append(table)}else{const match=/^Heading([1-6])$/i.exec(b.style||'');content.append(make(match?'h'+match[1]:'p','',b.text||''))}}box.append(content);status.textContent='Word 문서 · 텍스트 및 표 미리보기 (원본 서식 및 이미지는 다운로드 파일에서 확인)';const text=content.innerText.trim();if(studentMode&&text){mountLessonAnnotation(box,content,{...r,title:r.attachment.name,material_id:r.id},(studentMaterialData?.annotations||[]).find(a=>a.note_id===r.id));openReadAloud(r.attachment.name,text,box,null,{liveSource:[content]});openPractice(r.attachment.name,text,[],false,true,box,null,false,null,{liveSource:[content]})}else if(!studentMode&&text&&identity==='teacher'){mountTeacherMaterialStudy(box,r.attachment.name,text,content)}}catch(e){if(box.isConnected&&identity===qaIdentity())status.textContent=e.message}}
// One shared Reader tool for attachments and the original text of lesson materials/notes.
function openLearningFile(file,trigger){
 const identity=qaIdentity();if(!identity||!window.teacherReader)return;
 const dialog=trigger?.closest('dialog');if(dialog?.open)dialog.close();
 view('teacherReaderPage');
 if(qaIdentity()===identity&&currentStudioView==='teacherReaderPage')void window.teacherReader.importFile(file);
}
function materialReaderButton(attachment){
 return button('리더에서 열기','secondary',e=>{
  if(!attachment?.data)return;
  try{const bytes=Uint8Array.from(atob(attachment.data),c=>c.charCodeAt(0));openLearningFile(new File([bytes],attachment.name),e.currentTarget)}
  catch(err){alert(err.message)}
 });
}
function studyTextReaderButton(title,text){
 return button('본문 리더에서 열기','secondary',e=>openLearningFile(new File([String(text)],String(title||'수업 내용').slice(0,100)+'.txt',{type:'text/plain'}),e.currentTarget));
}
function openVocabularySaveDialog(expression,onSaved){
 const owner=qaIdentity();if(!canUseVocabulary()||!expression||String(expression).length>200||window.studioStudentPreview)return;
 const d=make('dialog','lesson-create-note'),form=make('form'),expr=make('input'),meaning=make('textarea'),status=make('p','message'),save=make('button','primary','단어장에 저장');
 const l1=make('label','','영어 표현'),l2=make('label','','뜻 / 예문 (선택)');expr.value=String(expression).trim();expr.maxLength=200;expr.required=true;meaning.maxLength=1000;meaning.rows=4;l1.append(expr);l2.append(meaning);save.type='submit';
 form.append(make('h2','','단어장에 추가'),l1,l2,status,save,button('취소','secondary',()=>d.close()));
 form.onsubmit=async e=>{e.preventDefault();if(owner!==qaIdentity()||!canUseVocabulary()||!d.open||save.disabled)return;save.disabled=true;
  try{const x={expression:expr.value.trim(),meaning:meaning.value.trim()};if(!x.expression)throw Error('영어 표현을 입력해 주세요.');let result;
   if(local){const rows=extraRows();if(rows.filter(r=>r.kind==='vocab'&&r.owner===student.id).length>=300)throw Error('최대 300개까지 저장할 수 있습니다.');extraPut(rows,'vocab',student.id,x)}
   else result=await api('studio/action',{action:'vocab_add',...x});
   if(owner!==qaIdentity()||!d.open)return;status.textContent=result?.already_saved?'이미 단어장에 저장되어 있습니다.':'단어장에 저장했습니다.';onSaved?.();save.hidden=true;form.append(button('계속 읽기','secondary',()=>d.close()),button('단어장 열기','primary',()=>{d.close();const parent=document.querySelector('#lessonNoteDialog[open]');parent?.close();view('myLessons',false,{learningTab:'vocab'})}));
  }catch(err){if(d.open)status.textContent=err.message}finally{save.disabled=false}};
 d.append(form);document.body.append(d);d.addEventListener('close',()=>d.remove(),{once:true});d.showModal();meaning.focus()
}
function showStudentMaterial(r){releaseMaterialPreview();const p=$('#studentMaterialPreview');if(!r){setLearningContentState(p,'empty','선택한 수업 자료가 없어요.','자료 목록에서 읽고 싶은 자료를 선택해 주세요.');return}const heading=make('div','material-top-heading');if(r.lesson_date)heading.append(make('span','material-lesson-date',r.lesson_date));heading.append(make('h3','',r.title));p.append(heading);const body=make('div','learning-passage material-reading-text');renderRich(body,r.text,r.rich);if(body.textContent.trim()||body.querySelector('img'))p.append(body);const text=body.textContent.trim();if(text){p.append(studyTextReaderButton(r.title,text));mountLessonAnnotation(p,body,{...r,material_id:r.id},(studentMaterialData.annotations||[]).find(a=>a.note_id===r.id));openReadAloud(r.title,text,p,null,{liveSource:[body]});openPractice(r.title,text,[],false,true,p,null,false,null,{liveSource:[body]})}if(r.attachment){const a=r.attachment,ext=a.name.split('.').pop().toLowerCase(),types={pdf:'application/pdf',png:'image/png',jpg:'image/jpeg',jpeg:'image/jpeg',txt:'text/plain'},mime=types[ext];if(a.name!==r.title)p.append(make('p','tiny material-file-name',a.name));if(['pdf','docx','txt'].includes(ext))p.append(materialReaderButton(a));try{const bytes=Uint8Array.from(atob(a.data),c=>c.charCodeAt(0));if(ext==='pdf'){renderPdfStudy(r,p,bytes)}else if(ext==='docx'){renderDocxMaterial(r,p)}else if(ext==='txt'){const content=make('div','learning-passage material-reading-text',new TextDecoder().decode(bytes));p.append(content);const attachmentNote={...r,material_id:r.id,title:a.name};if(!text){mountLessonAnnotation(p,content,attachmentNote,(studentMaterialData.annotations||[]).find(a=>a.note_id===r.id));openReadAloud(a.name,content.textContent,p,null,{liveSource:[content]})}}else if(mime){studentMaterialURL=URL.createObjectURL(new Blob([bytes],{type:mime}));const el=make(ext==='pdf'?'iframe':'img','material-file-preview');el.src=studentMaterialURL;if(ext==='pdf')el.title=a.name;else el.alt=a.name;p.append(el)}else p.append(make('p','tiny','이 파일 형식은 브라우저 미리보기를 지원하지 않습니다. 다운로드해 주세요.'))}catch(e){p.append(make('p','tiny','첨부 파일을 표시할 수 없습니다.'))}p.append(attachButton(a,'lesson_material'))}
const dictionary=make('div','material-dictionary'),word=make('input'),status=make('p','tiny');word.placeholder='영어 단어 또는 표현';word.maxLength=120;word.setAttribute('aria-label','사전 검색어');const selected=button('선택한 단어','secondary',()=>{const t=String(window.getSelection()?.toString()||'').trim();if(t)word.value=t.slice(0,120);else status.textContent='본문에서 단어를 선택해 주세요.'});selected.addEventListener('pointerdown',e=>{if(e.pointerType==='mouse')e.preventDefault()});const lookup=button('영영사전','secondary',()=>{const q=word.value.trim();if(!q)return;window.open('https://dictionary.cambridge.org/dictionary/english/'+encodeURIComponent(q),'_blank','noopener,noreferrer')});const korean=button('영한사전','secondary',()=>{const q=word.value.trim();if(q)window.open('https://en.dict.naver.com/#/search?query='+encodeURIComponent(q),'_blank','noopener,noreferrer')});dictionary.append(make('h3','','사전'),word,selected,lookup,korean,button('단어장에 추가','secondary',()=>{const t=word.value.trim();if(t)openVocabularySaveDialog(t);else status.textContent='단어를 먼저 선택해 주세요.'}),status);p.append(dictionary);p.addEventListener('dblclick',materialDictionaryDoubleClick);const notes=make('div','material-student-notes');paintMaterialStudentNotes(notes,(studentMaterialData.student_notes||[]).filter(n=>n.material_id===r.id));p.append(notes,button('+ Student Note · 학생 노트','secondary',()=>addMaterialStudentNote(r,refreshStudentMaterials,p)))}
$('#studentMaterialsBack').onclick=()=>activateMyLessonTab('journey');$('#studentMaterialsRefresh').onclick=()=>refreshStudentMaterials();$('#studentMaterialsSearch').oninput=()=>{studentMaterialEpoch++;studentMaterialDetailEpoch++;studentMaterialPage=1;studentMaterialSelected='';clearTimeout(studentMaterialSearchTimer);studentMaterialSearchTimer=setTimeout(()=>refreshStudentMaterials(),250)};

function materialDictionaryDoubleClick(e){if(e.target.closest('button,input,textarea,select')||!e.target.closest('.material-reading-text,.pdf-word,.read-aloud-passage'))return;const q=(e.target.closest('.pdf-word')?.textContent||String(window.getSelection()?.toString()||'')).trim().replace(/^[^\p{L}]+|[^\p{L}]+$/gu,'');if(q&&q.length<=120)materialDictionaryPopup(q)}
function materialDictionaryPopup(q){const d=make('dialog','pdf-dictionary-dialog');d.append(make('h3','',q),button('영영사전','secondary',()=>window.open('https://dictionary.cambridge.org/dictionary/english/'+encodeURIComponent(q),'_blank','noopener,noreferrer')),button('영한사전','secondary',()=>window.open('https://en.dict.naver.com/#/search?query='+encodeURIComponent(q),'_blank','noopener,noreferrer')),button('닫기','secondary',()=>d.close()));document.body.append(d);d.addEventListener('close',()=>d.remove(),{once:true});d.showModal()}
async function renderPdfStudy(r,parent,bytes){
 const identity=qaIdentity(),box=make('div','pdf-study'),bar=make('div','pdf-study-toolbar'),status=make('p','tiny pdf-study-status'),scroll=make('div','pdf-study-scroll'),sheet=make('div','pdf-study-page'),study=make('div','pdf-study-reading'),pageLabel=make('span','tiny');let current=1,data=null,epoch=0,selected=new Set(),noteMode=false,overlayKind='note',busy=false,drag=null,pageWords=[];const pageCache=new Map();
 box.append(bar,status,scroll,study);scroll.append(sheet);parent.append(box);
 const valid=()=>box.isConnected&&identity===qaIdentity();
 const path=(page=current)=> 'materials/'+encodeURIComponent(r.id)+'/pdf-study?page='+page;
 const prev=button('‹','secondary',()=>navigate(-1)),next=button('›','secondary',()=>navigate(1)),zoomOut=button('−','secondary',()=>zoom(scale-.2)),zoomIn=button('+','secondary',()=>zoom(scale+.2)),zoomFit=button('100%','secondary',()=>zoom(1));let scale=1;
 zoomFit.setAttribute('aria-label','PDF 화면 맞춤');zoomFit.title='화면 맞춤';
 function zoom(value){
  const anchor=captureStudyAnchor(scroll,[sheet]);
  scale=Math.max(.8,Math.min(2.4,Math.round(value*100)/100));
  sheet.style.width=(scale*100)+'%';zoomFit.textContent=Math.round(scale*100)+'%';
  zoomOut.disabled=scale<=.8;zoomIn.disabled=scale>=2.4;
  restoreStudyAnchor(scroll,anchor,true);
 }
 const highlight=button('Highlight','secondary',()=>mark(true)),erase=button('표시 지우기','secondary',()=>mark(false)),note=button('Sticky Note','secondary',()=>{if(!data)return;overlayKind='note';noteMode=true;sheet.classList.add('pdf-note-mode');status.textContent='PDF에서 노트를 놓을 위치를 클릭하세요.'});
 const lookup=button('사전','secondary',()=>{const q=selectionText();if(q)materialDictionaryPopup(q.slice(0,120));else status.textContent='단어를 먼저 선택하세요.'});
 const retry=button('다시 불러오기','secondary',()=>load());retry.hidden=true;const ocr=button('OCR 스캔','secondary',()=>load(true));const typeText=button('Typewriter','secondary',()=>{if(!data)return;overlayKind='type';noteMode=true;sheet.classList.add('pdf-note-mode');status.textContent='PDF에서 글자를 입력할 위치를 클릭하세요.'});const addVocab=button('단어장에 추가','secondary',()=>{const t=selectionText();if(t&&t.length<=200)openVocabularySaveDialog(t);else status.textContent='200자 이하의 표현을 선택해 주세요.'});const exportPdf=button('PDF 저장','primary',async()=>{if(!valid()||!data||busy)return;exportPdf.disabled=true;try{const result=await learningApi(path()+'&export=1');if(valid()){pdfAnnotationDownload(result);if(result.warnings)status.textContent='일부 하이라이트의 원문 위치를 확인하지 못했습니다.'}}catch(e){if(valid())status.textContent=e.message}finally{exportPdf.disabled=false}});
 const continuousToggle=button('연속 보기','secondary',()=>continuousViewer.toggle());continuousToggle.setAttribute('aria-pressed','false');continuousToggle.disabled=true;studyIcon(continuousToggle,'pages','연속 보기');
 const pageGroup=make('div','study-tool-group'),zoomGroup=make('div','study-tool-group'),markGroup=make('div','study-tool-group'),noteGroup=make('div','study-tool-group'),learnGroup=make('div','study-tool-group');
 pageGroup.append(prev,pageLabel,next);zoomGroup.append(zoomOut,zoomFit,zoomIn);markGroup.append(highlight,erase);noteGroup.append(typeText,note);learnGroup.append(lookup,addVocab);for(const [el,icon,label] of [[prev,'left','이전 페이지'],[next,'right','다음 페이지'],[zoomOut,'minus','축소'],[zoomIn,'plus','확대'],[highlight,'highlight'],[erase,'eraser'],[typeText,'type'],[note,'note'],[lookup,'search'],[addVocab,'vocab'],[exportPdf,'download'],[ocr,'scan']])studyIcon(el,icon,label);
 const editTools=make('details','study-advanced-tools study-pdf-edit-tools');editTools.open=true;
 const editFields=make('div','study-edit-fields');editFields.append(zoomGroup,markGroup,noteGroup,exportPdf,learnGroup,ocr);editTools.append(make('summary','','편집 도구'),editFields);bar.append(pageGroup,continuousToggle,editTools,retry);studyEditingDisclosure(editTools);
 // Keep page editing and its write operations independent of continuous viewing.
 function cachePage(n,d){
  pageCache.delete(n);pageCache.set(n,d);
  if(pageCache.size>6)pageCache.delete(pageCache.keys().next().value);
  return d;
 }
 const continuousViewer=createMaterialContinuousPdf({
  scroll,sheet,study,editTools,toggle:continuousToggle,pageLabel,prev,next,valid,
  currentPage:()=>current,getData:()=>data,isBusy:()=>busy,
  fetchPage:async n=>pageCache.get(n)||cachePage(n,await learningApi(path(n))),
  editPage:n=>{current=n;void load()}
 });
 function navigate(delta){
  if(!data||busy)return;
  if(continuousViewer.active()){continuousViewer.move(delta);return}
  const n=current+delta;if(n>=1&&n<=data.count){current=n;void load()}
 }
 function selectionText(){return [...selected].sort((a,b)=>a-b).map(i=>data?.words[i]?.text||'').join(' ').trim()}
 function showSelection(){
  if(!data)return;const marks=new Set(data.marks);
  for(const [i,el] of pageWords.entries()){
   const chosen=selected.has(i),marked=marks.has(i);
   if(el.classList.contains('chosen')!==chosen)el.classList.toggle('chosen',chosen);
   if(el.classList.contains('marked')!==marked)el.classList.toggle('marked',marked);
  }
 }
 function collectSelection(){const sel=window.getSelection();if(!sel||sel.isCollapsed||!sel.rangeCount)return;const range=sel.getRangeAt(0);if(!sheet.contains(range.startContainer)||!sheet.contains(range.endContainer))return;selected=new Set(pageWords.flatMap((el,i)=>range.intersectsNode(el)?[i]:[]));showSelection()}
 sheet.addEventListener('pointerup',()=>setTimeout(()=>{if(valid()&&data)collectSelection()},0));
 for(const b of [highlight,erase,lookup,addVocab])b.addEventListener('pointerdown',e=>{collectSelection();if(e.pointerType==='mouse')e.preventDefault()});
 async function save(marks,notes){if(!valid()||busy||!data)return false;busy=true;const original=data,req=path();try{await learningApi(req,{revision:original.revision,marks,notes,boxes:marks.every(i=>original.words[i])?marks.map(i=>original.words[i]).map(({x,y,w,h})=>({x,y,w,h})):[]});if(!valid()||data!==original)return false;data.marks=marks;data.notes=notes;status.textContent='';return true}catch(e){if(valid())status.textContent=e.message;return false}finally{busy=false}}
 async function mark(on){if(!data||busy)return;collectSelection();if(!selected.size){status.textContent='PDF에서 텍스트를 선택하세요.';return}let marks=new Set(data.marks);for(const i of selected)on?marks.add(i):marks.delete(i);if(await save([...marks],data.notes)){selected.clear();window.getSelection()?.removeAllRanges();showSelection()}}
 function noteDialog(index,x,y){
  if(!valid()||!data)return;
  const initial=data,note=index===null?{kind:overlayKind,x,y}:data.notes[index];
  if(!note)return;
  const current=()=>valid()&&data===initial;
  async function saveNotes(notes){
   if(!current()||!await save(data.marks,notes))return false;
   drawNotes();return true;
  }
  openPdfAnnotationEditor({note,surface:sheet,words:()=>initial.words,
   otherNotes:()=>initial.notes.filter((_,i)=>i!==index),isCurrent:current,
   onOpen:()=>{noteMode=false;sheet.classList.remove('pdf-note-mode')},
   onSave:position=>saveNotes(index===null?[...initial.notes,position]:initial.notes.map((n,i)=>i===index?position:n)),
   onDelete:index===null?null:()=>saveNotes(initial.notes.filter((_,i)=>i!==index)),
   errorMessage:()=>status.textContent});
 }
 function drawNotes(){paintPdfPageNotes(sheet,data.notes,(n,i)=>noteDialog(i,n.x,n.y))}
 sheet.addEventListener('click',e=>{if(!noteMode||!data||e.target.closest('.pdf-annotation-marker'))return;const rect=sheet.getBoundingClientRect();noteDialog(null,Math.max(0,Math.min(1,(e.clientX-rect.left)/rect.width)),Math.max(0,Math.min(1,(e.clientY-rect.top)/rect.height)))});
 sheet.addEventListener('pointerdown',e=>{if(noteMode||e.pointerType!=='mouse'||!e.target.closest('.pdf-word'))return;const i=Number(e.target.dataset.index);drag=i;selected=new Set([i]);showSelection()});
 sheet.addEventListener('pointerover',e=>{if(drag===null||!(e.buttons&1)||noteMode||!e.target.closest('.pdf-word'))return;const end=Number(e.target.dataset.index);selected=new Set(Array.from({length:Math.abs(end-drag)+1},(_,i)=>Math.min(drag,end)+i));showSelection()});
 sheet.addEventListener('pointerup',()=>{drag=null});sheet.addEventListener('pointerleave',()=>{drag=null});
 async function load(forceOcr=false){const token=++epoch;data=null;pageWords=[];continuousToggle.disabled=true;selected.clear();noteMode=false;sheet.classList.remove('pdf-note-mode');disposeInlineStudy(study);study.replaceChildren();sheet.replaceChildren();prev.disabled=next.disabled=highlight.disabled=erase.disabled=note.disabled=lookup.disabled=ocr.disabled=typeText.disabled=exportPdf.disabled=true;retry.hidden=true;status.textContent=forceOcr?'OCR 스캔 중…':'PDF 불러오는 중…';try{const d=!forceOcr&&pageCache.has(current)?pageCache.get(current):await learningApi(path()+(forceOcr?'&ocr=1':''));if(!valid()||epoch!==token)return;cachePage(current,d);data=d;continuousToggle.disabled=false;sheet.pdfAspect=d.width/d.height;highlight.disabled=erase.disabled=lookup.disabled=!d.words.length;note.disabled=false;typeText.disabled=false;ocr.disabled=false;exportPdf.disabled=false;pageLabel.textContent=current+' / '+d.count;prev.disabled=current<=1;next.disabled=current>=d.count;const img=make('img');img.alt='PDF '+current+'쪽';img.src='data:image/jpeg;base64,'+d.image;img.width=d.width;img.height=d.height;const fragment=document.createDocumentFragment();fragment.append(img);for(const [i,w] of d.words.entries()){const el=make('span','pdf-word',w.text);el.dataset.index=i;el.style.cssText='left:'+w.x*100+'%;top:'+w.y*100+'%;width:'+w.w*100+'%;height:'+w.h*100+'%;font-size:'+Math.max(1,w.h*d.height)+'px';fragment.append(el);pageWords.push(el)}sheet.append(fragment);showSelection();drawNotes();status.textContent=d.source==='ocr_unavailable'?'OCR을 실행하지 못했습니다. 다시 시도해 주세요. 메모와 텍스트 입력은 가능합니다.':['none','scan'].includes(d.source)?'스캔 이미지 · 필요하면 OCR을 실행하세요.':d.source==='ocr'?'OCR 인식 텍스트 · 일부 오류가 있을 수 있습니다.':'';const text=d.words.map(w=>w.text).join(' ');if(text){const details=make('details','pdf-study-text'),content=make('div','material-reading-text',text);details.open=true;details.append(make('summary','','인식된 텍스트 · Azure 읽어주기'),content);study.append(details);openReadAloud(r.title+' · '+current+'쪽',text,details,null,{wordSource:pageWords})}scroll.scrollTop=0}catch(e){if(!valid()||epoch!==token)return;status.textContent='편집 모드를 불러오지 못했습니다. '+e.message;retry.hidden=false;ocr.disabled=false;sheet.replaceChildren();if(studentMaterialURL)URL.revokeObjectURL(studentMaterialURL);const url=URL.createObjectURL(new Blob([bytes],{type:'application/pdf'}));studentMaterialURL=url;const iframe=make('iframe','material-file-preview');iframe.title=r.title;iframe.src=url+'#navpanes=0&zoom=page-width';sheet.append(iframe)}}
 await load()
}


// Original-page continuous viewing shares cached layout data, but never writes
// annotations. It owns its observer, scroll anchor and bounded fetch queue.
function createMaterialContinuousPdf({scroll,sheet,study,editTools,toggle,pageLabel,prev,next,valid,currentPage,getData,isBusy,fetchPage,editPage}){
 const continuous=make('div','pdf-study-continuous');continuous.hidden=true;scroll.append(continuous);
 let observer=null,generation=0,pageNumber=1,anchor=null,editAnchor=null,loading=false,queue=[],lastWidth=0;
 const active=()=>!continuous.hidden;
 function paintLocation(n){
  const d=getData();if(!d)return;
  pageNumber=n;pageLabel.textContent=n+' / '+d.count;prev.disabled=n<=1;next.disabled=n>=d.count;
 }
 function scrollToPage(n){
  const node=continuous.children[n-1];if(!node)return;
  scroll.scrollTop+=node.getBoundingClientRect().top-scroll.getBoundingClientRect().top;
  paintLocation(n);anchor=captureStudyAnchor(scroll,continuous.children);
 }
 function drawPage(node,d,n){
  const snapshot=captureStudyAnchor(scroll,continuous.children),img=make('img');
  img.alt='PDF '+n+'쪽';img.width=d.width;img.height=d.height;img.src='data:image/jpeg;base64,'+d.image;
  const fragment=document.createDocumentFragment();fragment.append(img);
  for(const i of d.marks||[]){
   const w=d.words[i];if(!w)continue;
   const mark=make('span','pdf-word marked');mark.setAttribute('aria-hidden','true');
   Object.assign(mark.style,{left:w.x*100+'%',top:w.y*100+'%',width:w.w*100+'%',height:w.h*100+'%'});fragment.append(mark);
  }
  node.pdfAspect=d.width/d.height;node.replaceChildren(fragment);node.style.aspectRatio='auto';
  node.classList.remove('pdf-study-page-pending');
  paintPdfPageNotes(node,d.notes||[],()=>close(n));restoreStudyAnchor(scroll,snapshot);
 }
 function schedule(node,token){
  if(node.dataset.queued)return;
  node.dataset.queued='true';queue.push({node,token});void drain();
 }
 const current=({node,token})=>valid()&&active()&&token===generation&&node.isConnected;
 function nearViewport(node){
  const rect=node.getBoundingClientRect(),view=scroll.getBoundingClientRect();
  return rect.bottom>=view.top-200&&rect.top<=view.bottom+200;
 }
 async function drain(){
  if(loading)return;loading=true;
  try{
   while(queue.length){
    const task=queue.shift(),{node,token}=task,n=Number(node.dataset.page);
    if(!current(task))continue;
    if(!nearViewport(node)){delete node.dataset.queued;observer?.observe(node);continue}
    try{
     const d=await fetchPage(n);if(current(task))drawPage(node,d,n);
    }catch(e){
     if(current(task))node.replaceChildren(button('다시 불러오기','secondary',()=>{delete node.dataset.queued;schedule(node,token)}));
    }
   }
  }finally{loading=false}
 }
 function paintMode(on){
  continuous.hidden=!on;sheet.hidden=study.hidden=editTools.hidden=on;
  scroll.classList.toggle('pdf-study-continuous-scroll',on);
  toggle.textContent=on?'페이지 편집':'연속 보기';
  studyIcon(toggle,on?'edit':'pages',on?'현재 페이지 편집':'연속 보기');
  toggle.setAttribute('aria-pressed',String(on));
 }
 function createPages(d){
  const fragment=document.createDocumentFragment(),fraction=d.width/d.height||.75;
  for(let n=1;n<=d.count;n++){
   const node=make('figure','pdf-study-page pdf-study-continuous-page pdf-study-page-pending');
   node.dataset.page=String(n);node.style.aspectRatio=String(fraction);node.append(make('span','tiny',n+'쪽'));fragment.append(node);
  }
  continuous.replaceChildren(fragment);
 }
 function observePages(token){
  const instance=new IntersectionObserver(entries=>{
   if(!valid()||token!==generation){instance.disconnect();return}
   for(const entry of entries)if(entry.isIntersecting){instance.unobserve(entry.target);schedule(entry.target,token)}
  },{root:scroll,rootMargin:'160px'});
  observer=instance;for(const node of continuous.children)instance.observe(node);
 }
 function open(){
  const d=getData();if(!d||isBusy())return;
  const token=++generation;disposeInlineStudy(study);paintMode(true);
  createPages(d);scrollToPage(currentPage());lastWidth=scroll.clientWidth;observePages(token);
 }
 function close(n){
  if(!active()||isBusy())return;
  generation++;observer?.disconnect();queue=[];anchor=null;continuous.replaceChildren();
  paintMode(false);editPage(n);
 }
 scroll.addEventListener('scroll',()=>{
  const d=getData();if(!d||lastWidth!==scroll.clientWidth)return;
  if(!active()){editAnchor=captureStudyAnchor(scroll,[sheet]);return}
  anchor=captureStudyAnchor(scroll,continuous.children);
  if(anchor){const end=scroll.scrollHeight>scroll.clientHeight&&scroll.scrollHeight-scroll.clientHeight-scroll.scrollTop<2;paintLocation(end?d.count:Number(anchor.node.dataset.page))}
 },{passive:true});
 const resize=new ResizeObserver(()=>{
  if(!valid()){resize.disconnect();observer?.disconnect();return}
  if(lastWidth&&lastWidth!==scroll.clientWidth)restoreStudyAnchor(scroll,active()?anchor:editAnchor,!active());
  lastWidth=scroll.clientWidth;if(active())anchor=captureStudyAnchor(scroll,continuous.children);else editAnchor=captureStudyAnchor(scroll,[sheet]);
 });
 resize.observe(scroll);
 return {
  active,
  toggle(){if(active())close(pageNumber);else open()},
  move(delta){const n=pageNumber+delta;if(n>=1&&n<=(getData()?.count||0))scrollToPage(n)}
 };
}

async function openContact(){
 const e=learningOpen('고객센터','contact'),identity=qaIdentity(),teacher=identity==='teacher',member=identity.startsWith('student:');
 const list=make('div','learning-list'),deliveryLabels={sending:'이메일 발송 처리 중 (확인 필요)',sent:'이메일 발송 접수 완료',failed_or_uncertain:'이메일 발송 결과 확인 필요',unavailable:'이메일 발송 설정 확인 필요',no_email:'기존 문의 · 이메일 주소 없음'};
 function paint(items){
  if(e!==learningEpoch)return;
  list.replaceChildren();
  for(const r of items){
   const d=make('details','learning-entry');
   d.append(make('summary','',r.title+(teacher?' · '+(r.student_display_name||r.name):'')+' · '+(r.replies.length?'답변 완료':'답변 대기')),make('p','learning-passage',r.text));
   if(teacher&&r.contact_email)d.append(make('p','tiny','답변 이메일: '+r.contact_email));
   for(const reply of r.replies){
    d.append(make('p','tiny','Blissful Studio · '+qaTimestamp(reply.created)),make('p','learning-passage',reply.text));
    if(teacher&&reply.email_state)d.append(make('p','tiny',deliveryLabels[reply.email_state]||'이메일 상태 확인 필요'));
   }
   if(teacher)learningForm(d,[['답변','text','textarea',6000]],'답변 보내기',async(x,status,f)=>{
    const result=await learningApi('contact',{action:'reply',id:r.id,text:x.text});f.reset();
    status.textContent='답변 저장 완료 · '+(deliveryLabels[result.email_state]||'이메일 상태 확인 필요');
    await refresh();
   });
   list.append(d);
  }
 }
 async function refresh(){const d=await learningApi('contact');paint(d.items)}
 if(!teacher){
  const fields=[['제목','title','input',160],['문의 내용','text','textarea',6000]];
  if(!member)fields.unshift(['이름','name','input',100],['이메일','email','input',200]);
  learningBody.append(make('p','tiny',member?'등록된 이메일로 답변을 보내드리며, 이곳에서도 확인하실 수 있습니다.':'입력하신 이메일로 답변을 보내드립니다. 이메일 주소를 정확히 입력하고 민감한 개인정보는 작성하지 마세요.'));
  const form=learningForm(learningBody,fields,'문의 보내기',async(x,status,f)=>{
   await learningApi('contact',{...x,action:'new'});f.reset();
   status.textContent='문의가 접수되었습니다. 이메일로 답변을 보내드리겠습니다.';
   if(member)await refresh();
  });
  if(!member){form.elements.email.type='email';form.elements.email.autocomplete='email';form.elements.name.autocomplete='name';}
 }
 learningBody.append(list);
 if(member||teacher)try{await refresh()}catch(err){list.textContent=err.message}
}
$('#contactCenterOpen').onclick=openContact;$('#learningInboxOpen').onclick=()=>activateMyLessonTab('materials');
function syncLearningNav(){if(!canUseVocabulary())clearLearningOverview();if(gardenOwner&&gardenOwner!==qaIdentity()){gardenOwner='';gardenRequest++;$('#learningGarden').classList.add('hidden')}$('#contactCenterOpen').hidden=!!config.review;const allowed=!!student&&!student.guest_trial&&!admin&&!config.review&&!publicPage;$('#learningInboxOpen').classList.toggle('hidden',!allowed);$('#quickPracticeForm').classList.toggle('hidden',!allowed);if(!allowed)$('#quickPracticeForm').reset();if(learningDialog.open&&!['contact','readaloud'].includes(learningMode)&&!allowed&&!admin)learningDialog.close()}
for(const id of ['studentLogout','teacherLogout'])$('#'+id).addEventListener('click',()=>{if(learningDialog.open)learningDialog.close();stopPractice()});

$('#quickPracticeForm').onsubmit=e=>{e.preventDefault();if(!canUseVocabulary())return;const text=$('#quickPracticeText').value.trim();if(text)openPractice('따라 말하기 연습',text)};
function renderVocabulary(){const list=$('#vocabList'),nav=$('#vocabPager'),owner=student?.id;disposeInlineStudy(list);list.replaceChildren();const filtered=filterSavedItems(vocabItems,'vocabMonth','vocabSearch');const total=Math.max(1,Math.ceil(filtered.length/5));vocabPage=Math.min(total,Math.max(1,vocabPage));if(!filtered.length)list.append(learningContentState('empty',vocabItems.length?'검색 결과가 없어요.':'아직 저장된 표현이 없어요.',vocabItems.length?'다른 검색어 또는 날짜를 선택해 보세요.':'새롭게 배운 영어 표현을 기록해 보세요.'));for(const r of filtered.slice((vocabPage-1)*5,vocabPage*5)){const entry=extraCard(r.expression,r.meaning);if(r.material_id)entry.prepend(make('p','tiny','Student Note · 수업 자료'));list.append(entry);if(canUseVocabulary()){openReadAloud(r.expression,r.expression,entry);openPractice(r.expression,r.expression,[r.meaning],false,true,entry,r);}const edit=make('details'),meaning=make('textarea');meaning.maxLength=1000;meaning.value=r.meaning||'';meaning.setAttribute('aria-label','뜻 또는 예문');edit.append(make('summary','tiny','뜻 / 예문 편집'),meaning,button('저장','secondary',async()=>{if(student?.id!==owner||!canUseVocabulary())return;try{if(local){const rows=extraRows(),record=rows.find(x=>x.id===r.id&&x.kind==='vocab'&&x.owner===owner);if(record){record.meaning=meaning.value.trim();extraSave(rows)}}else await api('studio/action',{action:'vocab_update',id:r.id,meaning:meaning.value});if(student?.id===owner)await loadVocabulary()}catch(e){$('#vocabStatus').textContent=e.message}}));entry.append(edit);entry.append(button('삭제','secondary',async()=>{if(student?.id!==owner||!canUseVocabulary())return;try{if(local)extraSave(extraRows().filter(x=>!(x.id===r.id&&x.kind==='vocab'&&x.owner===owner)));else await api('studio/action',{action:'vocab_delete',id:r.id});await loadVocabulary()}catch(e){$('#vocabStatus').textContent=e.message}}))}lessonPager(nav,vocabPage,total,p=>{vocabPage=p;renderVocabulary()},true)}
let scrapItems=[],scrapPage=1;
function scrapStudyText(r){const raw=[r.title,r.expression,r.text,...(Array.isArray(r.cards)?r.cards.map(c=>c.text):[])];return [...new Set(raw.map(t=>String(t||'').trim()).filter(Boolean))].join('\n\n')}
function scrapEnglish(text){return [...new Set(String(text||'').split(/\n+|(?<=[.!?])\s+/).flatMap(s=>s.replace(/https?:\/\/[^\s]+/g,'').split(/[가-힣ㄱ-ㅎㅏ-ㅣ]+/)).map(s=>s.trim().replace(/^[\s:：·—,;()\[\]“”]+|[\s:：·—,;()\[\]“”]+$/g,'')).filter(s=>/[A-Za-z]/.test(s)))].join('\n')}
function studioCardGallery(cards,compact=false){const wrap=make('div','studio-card-gallery');const rows=Array.isArray(cards)?cards:[];for(const [i,c] of rows.slice(0,compact?1:6).entries()){if(!c||typeof c.image!=='string'||!/^[A-Za-z0-9+/=]+$/.test(c.image)||c.image.length>1500000)continue;const f=make('figure','studio-card-figure'),img=make('img');img.src='data:image/jpeg;base64,'+c.image;img.alt=String(c.text||'학습 카드 '+(i+1));img.loading='lazy';img.decoding='async';f.append(img);wrap.append(f)}if(compact&&rows.length>1)wrap.append(make('p','tiny','카드뉴스 '+rows.length+'장 · 자세히 보기'));return wrap}
function scrapPractice(r){const raw=scrapStudyText(r),initial=scrapEnglish(raw);const e=learningOpen(r.title+' · Shadowing','scrap-practice'),panel=make('div','learning-practice');learningBody.append(panel);if(r.cards?.length)panel.append(make('p','tiny','이미지 속 글자는 자동 인식되지 않습니다.'));const label=make('label','','연습할 영어 문장 (수정 가능)'),field=make('textarea');field.rows=7;field.value=initial;field.maxLength=12000;field.style.width='100%';label.append(field);panel.append(label,button('연습 시작 · Start shadowing','primary',()=>{if(e!==learningEpoch||!canUseVocabulary())return;const text=scrapEnglish(field.value);if(!text.trim()){field.focus();return}openPractice(r.title,text,[],false,true,null,r)}));if(r.cards?.length)panel.append(studioCardGallery(r.cards));}
async function saveDailyScrap(p,control){if(!canUseVocabulary()||!p.published)return;const owner=student.id;control.disabled=true;try{if(local){const rows=extraRows(),key='daily:'+p.id;if(!rows.some(r=>r.kind==='scrap'&&r.owner===owner&&r.post_id===key)){if(rows.filter(r=>r.kind==='scrap'&&r.owner===owner).length>=300)throw Error('최대 300개까지 스크랩할 수 있습니다.');extraPut(rows,'scrap',owner,{post_id:key,source_type:'daily',title:p.title,text:p.content,expression:p.expression,category:p.category,post_created:p.created,rich:p.rich,attachment:p.attachment,cards:p.cards||[],source:p.source,url:p.url,studio_video:!!p.studio_video})}}else await api('studio/action',{action:'daily_scrap_add',post_id:p.id});if(student?.id!==owner)return;p.scrapped=true;control.textContent='스크랩 완료';await loadDaily();centerNotice('My Notes에 저장되었습니다. 감사의 마음을 전해 보세요!')}catch(e){alert(e.message);control.disabled=false}}
function renderScraps(){const list=$('#scrapList'),nav=$('#scrapPager'),owner=student?.id;disposeInlineStudy(list);list.replaceChildren();const filtered=filterSavedItems(scrapItems,'scrapMonth','scrapSearch');const total=Math.max(1,Math.ceil(filtered.length/5));scrapPage=Math.min(total,Math.max(1,scrapPage));if(!filtered.length)list.append(learningContentState('empty',scrapItems.length?'검색 결과가 없어요.':'아직 스크랩한 게시글이 없어요.',scrapItems.length?'다른 검색어 또는 날짜를 선택해 보세요.':'커뮤니티에서 저장한 게시글이 이곳에 표시돼요.'));for(const r of filtered.slice((scrapPage-1)*5,scrapPage*5)){const daily=r.source_type==='daily'||String(r.post_id).startsWith('daily:');const p={...r,content:r.text,created:r.post_created};const entry=make('article',(daily?'daily-post':'board-post')+' saved-post'),meta=make('div',daily?'daily-meta':'board-top');meta.append(daily?dailyCategoryChip(r.category):make('span','pill',r.category),make('span','tiny',boardDate(r.post_created)));if(r.source)meta.append(make('span','tiny',r.source));const headings=[];if(r.expression)headings.push(make('h3','',r.expression));headings.push(make(r.expression?'h4':'h3','',r.title));const body=make('div',daily?'daily-text':'board-content');renderRich(body,r.text,r.rich);const layout=postContentLayout(body,postMedia(p),headings);if(r.rich)for(const img of layout.querySelectorAll('.post-inline-previews > .inline-image-preview'))img.hidden=true;entry.append(meta,layout);if(r.attachment)layout.querySelector('.post-text-column').append(attachButton(r.attachment,'lesson_material'));if(r.cards?.length)entry.append(studioCardGallery(r.cards));if(daily&&r.studio_video&&!local){const v=make('video');v.controls=true;v.preload='none';v.src='/api/studio/content-video/'+encodeURIComponent(String(r.post_id).replace(/^daily:/,''));v.style.cssText='width:100%;max-width:360px;display:block;margin:8px auto;border-radius:10px';entry.append(v)}if(r.studio_authored||r.source==='직접 작성'||r.cards?.length||r.studio_video)entry.append(studioCopyrightLine());list.append(entry);const text=scrapStudyText(r),english=scrapEnglish(text);if(canUseVocabulary()){if(text.trim())openReadAloud(r.title,text,entry,body.textContent.trim()?layout.querySelector('.post-text-column'):null);if(english.trim())openPractice(r.title,english,[],false,true,entry,r)}const tools=make('div','board-actions');tools.append(button('스크랩 삭제','secondary',async()=>{if(student?.id!==owner||!canUseVocabulary()||!confirm('저장한 게시글을 삭제할까요? 게시판의 자동 댓글은 별도로 삭제할 수 있습니다.'))return;try{if(local)extraSave(extraRows().filter(x=>!(x.id===r.id&&x.kind==='scrap'&&x.owner===owner)));else await api('studio/action',{action:'scrap_delete',id:r.id});await loadVocabulary()}catch(e){$('#scrapStatus').textContent=e.message}}));entry.append(tools)}lessonPager(nav,scrapPage,total,p=>{scrapPage=p;renderScraps()},true)}
let vocabularyReadSequence=0;
async function loadVocabulary(){const owner=student?.id,request=++vocabularyReadSequence;if(vocabOwner!==owner){vocabOwner=owner;vocabPage=1;vocabItems=[];scrapItems=[];scrapPage=1;$('#vocabMonth').value='recent';$('#scrapMonth').value='recent';$('#vocabSearch').value='';$('#scrapSearch').value='';lessonSearchOwner=null;lessonSearchIndex.clear();$('#scrapList').replaceChildren();$('#scrapPager').replaceChildren();$('#scrapStatus').textContent='';$('#vocabForm').reset();$('#vocabStatus').textContent='';$('#vocabList').replaceChildren();$('#vocabPager').replaceChildren()}if(!canViewMyNotes())return;let data=await workspace();if(request!==vocabularyReadSequence||student?.id!==owner||!canViewMyNotes())return;const owned=data.items.filter(r=>r.owner===owner),notes=new Map();for(const item of owned){if(item.kind==='note'&&!notes.has(item.booking))notes.set(item.booking,item)}for(const row of $('#studentRecords').children){const n=notes.get(row.dataset.bookingId),summary=row.querySelector('.lesson-note-popup');if(n&&summary){summary.textContent=n.title||defaultNoteTitle(student?.name,row.dataset.lessonDate);summary.setAttribute('aria-label','수업일지 열기: '+summary.textContent)}}lessonSearchOwner=owner;lessonSearchIndex=new Map(Array.from(notes,([booking,r])=>[booking,[r.title,r.teaching_materials,r.text,r.hw_previous,r.hw_today,r.attachment?.name].filter(Boolean).join(' ')]));paginateLessonNotes();vocabItems=owned.filter(r=>r.kind==='vocab').sort((a,b)=>Number(b.created)-Number(a.created));scrapItems=owned.filter(r=>r.kind==='scrap').sort((a,b)=>Number(b.created)-Number(a.created));renderVocabulary();renderScraps()}
$('#vocabForm').onsubmit=async e=>{e.preventDefault();const owner=student?.id;if(!owner||admin||student?.guest_trial||config.review)return;const f=e.target,submit=f.querySelector('button[type=submit]'),x=Object.fromEntries(new FormData(f));if(submit.disabled)return;x.expression=x.expression.trim();x.meaning=x.meaning.trim();if(!x.expression){$('#vocabStatus').textContent='영어 표현을 입력해 주세요.';return}submit.disabled=true;try{if(local){const rows=extraRows();if(rows.filter(r=>r.kind==='vocab'&&r.owner===owner).length>=300)throw Error('최대 300개까지 저장할 수 있습니다.');extraPut(rows,'vocab',owner,{expression:x.expression,meaning:x.meaning})}else await api('studio/action',{action:'vocab_add',expression:x.expression,meaning:x.meaning});if(student?.id===owner&&!admin){f.reset();$('#vocabStatus').textContent='표현을 저장했어요!';vocabPage=1;await loadVocabulary()}}catch(e){if(student?.id===owner&&!admin)$('#vocabStatus').textContent=e.message}finally{submit.disabled=false}};
function selectAboutTab(id, focus=false){const tabs=[...document.querySelectorAll('#about .about-tabbar [role="tab"]')];for(const tab of tabs){const active=tab.getAttribute('aria-controls')===id;tab.setAttribute('aria-selected',String(active));tab.tabIndex=active?0:-1;const panel=document.getElementById(tab.getAttribute('aria-controls'));panel.hidden=!active;panel.classList.toggle('hidden',!active);if(active&&focus)tab.focus()}}
for(const tab of document.querySelectorAll('#about .about-tabbar [role="tab"]')){tab.addEventListener('click',()=>selectAboutTab(tab.getAttribute('aria-controls')));tab.addEventListener('keydown',e=>{const tabs=[...document.querySelectorAll('#about .about-tabbar [role="tab"]')];const i=tabs.indexOf(tab);let next;if(e.key==='ArrowRight')next=(i+1)%tabs.length;else if(e.key==='ArrowLeft')next=(i+tabs.length-1)%tabs.length;else if(e.key==='Home')next=0;else if(e.key==='End')next=tabs.length-1;else return;e.preventDefault();selectAboutTab(tabs[next].getAttribute('aria-controls'),true)})}
$('#aboutTrialStart').onclick=()=>$('#guestTrialOpen').click();
function showAboutPart(id){view('about');selectAboutTab(id)}
$('#mobileTrialShortcut').onclick=()=>$('#guestTrialOpen').click();$('#homePrices').onclick=()=>showAboutPart('studioPrices');$('#homeFaq').onclick=()=>showAboutPart('studioFaq');$('#guestRecover').onclick=()=>$('#guestTrialOpen').click();$('#guestHistoryOpen').onclick=()=>{if(student||admin)return;setGuestHistoryMode(!guestHistoryIntent);$('#guestTrialForm').elements.phone.focus()};
function downloadLessonCalendar(r){const stamp=(d,t)=>d.replace(/-/g,'')+'T'+t.replace(/:/g,'')+'00';const lines=['BEGIN:VCALENDAR','VERSION:2.0','PRODID:-//Blissful English Studio//Lesson//EN','CALSCALE:GREGORIAN','BEGIN:VEVENT','UID:'+r.id+'@blissful-studio','DTSTAMP:'+new Date().toISOString().replace(/[-:]/g,'').replace(/\.\d{3}Z$/,'Z'),'DTSTART:'+new Date(r.date+'T'+r.start+':00+09:00').toISOString().replace(/[-:]/g,'').replace(/\.\d{3}Z$/,'Z'),'DTEND:'+new Date(r.date+'T'+r.end+':00+09:00').toISOString().replace(/[-:]/g,'').replace(/\.\d{3}Z$/,'Z'),'SUMMARY:Blissful English Studio - English lesson','LOCATION:'+(r.lesson_mode==='online'&&validMeetUrl(r.meeting_url)?r.meeting_url:lessonModeLabel(r)),'END:VEVENT','END:VCALENDAR'];const u=URL.createObjectURL(new Blob([lines.join('\r\n')+'\r\n'],{type:'text/calendar;charset=utf-8'}));const a=document.createElement('a');a.href=u;a.download='blissful-lesson-'+r.date+'.ics';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(u),1000)}
function openGoogleLessonCalendar(r){const iso=t=>new Date(r.date+'T'+t+':00+09:00').toISOString().replace(/[-:]/g,'').replace(/\.\d{3}Z$/,'Z');const p=new URLSearchParams({action:'TEMPLATE',text:'Blissful English Studio · English lesson',dates:iso(r.start)+'/'+iso(r.end),ctz:'Asia/Seoul',location:r.lesson_mode==='online'&&validMeetUrl(r.meeting_url)?r.meeting_url:lessonModeLabel(r)});window.open('https://calendar.google.com/calendar/render?'+p.toString(),'_blank','noopener,noreferrer')}
let journeyNextPage=1,journeyOwner=null,journeyFuture=[],bookingPage=1,bookingOwner=null;
let visualPassPage=1,visualPassOwner=null,notesPage=1,notesOwner=null;
const progressExpiryLabel=r=>{if(r.expires_at==null||!Number.isFinite(expiryMillis(r)))return '유효기간 정보 없음';const f=new Intl.DateTimeFormat('ko-KR',{timeZone:'Asia/Seoul',year:'numeric',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});const d=Object.fromEntries(f.formatToParts(new Date(expiryMillis(r))).map(x=>[x.type,x.value]));return `유효기간: ${d.year}년 ${d.month}월 ${d.day}일 ${d.hour}:${d.minute}`};
function renderProgressPasses(){const e=$('#progressPasses');if(!e)return;e.replaceChildren();if(visualPassOwner!==student?.id){visualPassOwner=student?.id;visualPassPage=1}const durations=student?[25,50,100].filter(n=>passOrders.some(r=>Number(r.duration)===n&&['paid','demo'].includes(r.status)&&Number(r.amount)>0)||balance(n)>0):[];if(!durations.length){e.append(make('p','tiny','보유 수강권이 없습니다.'));return}const fmtCount=n=>Number(n).toLocaleString('en-US',{maximumFractionDigits:2});const totals=make('div','journey-pass-totals');totals.append(make('div','journey-count-heading','남은 회차'));for(const n of durations){const cell=make('div','journey-pass-cell');cell.append(make('b','',fmtCount(balance(n))+'회'),make('span','',n+'분 수강권'));totals.append(cell)}const orders=passOrders.filter(r=>durations.includes(Number(r.duration))&&['paid','demo'].includes(r.status)&&(Number(r.amount)>0||activePass(r)&&Number(r.remaining)>0)&&Number(r.quantity)>0).sort((a,b)=>Number(activePass(b)&&Number(b.remaining)>0)-Number(activePass(a)&&Number(a.remaining)>0)||Number(b.created)-Number(a.created));const total=Math.max(1,Math.ceil(orders.length/2));visualPassPage=Math.max(1,Math.min(visualPassPage,total));const grid=make('div','journey-bundles');for(const r of orders.slice((visualPassPage-1)*2,visualPassPage*2)){const n=Number(r.duration),qty=Number(r.quantity),remaining=activePass(r)?Math.min(qty,Math.max(0,Number(r.remaining))):0,expired=expiryMillis(r)<Date.now(),card=make('div','journey-bundle'),head=make('div','journey-bundle-head'),blocks=make('div','pass-blocks');head.append(make('b','',n+'분 · '+fmtCount(qty)+'회권'),make('span','tiny','잔여 '+fmtCount(remaining)+' / '+fmtCount(qty)+'회'));for(let i=0;i<Math.ceil(qty);i++){const available=Math.max(0,Math.min(1,remaining-i)),capacity=Math.min(1,qty-i),block=make('span','pass-block pass-block--'+n+(available===0?' unavailable':''),available>0&&available<1?fmtCount(available)+'회':n+' min');if(available>0&&available<1){const color=({25:'#fff5df',50:'#dcefe8',100:'#e7dcf6'})[n];block.style.background='linear-gradient(to right,'+color+' '+(available*100)+'%,#eeebf0 '+(available*100)+'%)'}block.setAttribute('aria-label',n+'분 수강권 '+(available>0?'잔여 '+fmtCount(available)+'회':expired?'만료':'차감 또는 사용 불가'));blocks.append(block)}card.append(head,blocks,make('p','tiny',expired?'유효기간 만료':progressExpiryLabel(r)));grid.append(card)}const visual=make('div','journey-visual-area');visual.append(grid);const nav=make('div','journey-pager');visual.append(nav);lessonPager(nav,visualPassPage,total,p=>{visualPassPage=p;renderProgressPasses()});e.append(visual,totals)}
function paginateLessonNotes(){
 const el=$('#studentRecords'),nav=$('#lessonNotesPager'),select=$('#lessonNotesYear'),rows=Array.from(el.children).filter(r=>r.classList.contains('admin-row'));
 if(notesOwner!==student?.id){notesOwner=student?.id;notesPage=1;select.value='recent';$('#lessonNoteSearch').value=''}
 const old=select.value||'recent',monthOf=r=>/^\d{4}-(0[1-9]|1[0-2])-/.test(r.dataset.lessonDate||'')?r.dataset.lessonDate.slice(0,7):'unknown';
 const months=[...new Set(rows.map(monthOf))].sort((a,b)=>a==='unknown'?1:b==='unknown'?-1:b.localeCompare(a));
 select.replaceChildren(new Option('최신 6개','recent'));for(const m of months){const label=m==='unknown'?'날짜 미기록':new Intl.DateTimeFormat('ko-KR',{month:'long',year:'numeric',timeZone:'UTC'}).format(new Date(m+'-01T00:00:00Z'));select.add(new Option(label,m))}select.value=months.includes(old)?old:'recent';
 const query=$('#lessonNoteSearch').value.trim(),matched=rows.filter(r=>(select.value==='recent'||monthOf(r)===select.value)&&matchesSearch(query,r.dataset.lessonDate,r.querySelector('div')?.textContent,lessonSearchOwner===student?.id?lessonSearchIndex.get(r.dataset.bookingId):'')),filtered=select.value==='recent'&&!query?matched.slice(0,6):matched,total=Math.max(1,Math.ceil(filtered.length/6));
 notesPage=Math.max(1,Math.min(notesPage,total));const start=(notesPage-1)*6,visible=new Set(filtered.slice(start,start+6));
 $('#lessonNotesCount').textContent=select.value==='recent'&&!query&&rows.length?`최근 ${filtered.length}건 · 전체 ${rows.length}건`:filtered.length?`총 ${filtered.length}건 · ${start+1}–${Math.min(start+6,filtered.length)}건`:'총 0건';
 rows.forEach(r=>{const hide=!visible.has(r);r.classList.toggle('hidden',hide);if(hide)r.querySelectorAll('details[open]').forEach(d=>d.open=false)});
 lessonPager(nav,notesPage,total,p=>{notesPage=p;paginateLessonNotes()},true);
}

$('#lessonNotesOpen').onclick=()=>activateMyLessonTab('lessons');
$('#lessonNotesListClose').onclick=()=>$('#lessonNotesListDialog').close();
$('#lessonNoteDialog').addEventListener('close',()=>{lessonPopupEpoch++;disposeInlineStudy($('#lessonNoteBody'));$('#lessonNoteBody').replaceChildren()});
$('#lessonNotesYear').onchange=()=>{notesPage=1;paginateLessonNotes()};
function lessonPager(el,page,total,onChange,numbered=false,compact=false){el.replaceChildren();if(total<=1)return;const prev=button(compact?'‹':'‹ 이전','secondary',()=>onChange(page-1)),next=button(compact?'›':'다음 ›','secondary',()=>onChange(page+1));prev.setAttribute('aria-label','이전 페이지');next.setAttribute('aria-label','다음 페이지');prev.disabled=page<=1;next.disabled=page>=total;el.append(prev);if(numbered){const pages=total<=7?Array.from({length:total},(_,i)=>i+1):[...new Set([1,...Array.from({length:5},(_,i)=>Math.max(2,Math.min(page-2,total-5))+i),total])].filter(n=>n<=total).sort((a,b)=>a-b);let last=0;for(const n of pages){if(last&&n>last+1)el.append(make('span','tiny','…'));const b=button(String(n),'secondary'+(n===page?' page-current':''),()=>onChange(n));b.setAttribute('aria-label',(({progressCalendar:'다음 수업',lessonNotesPager:'수업 일지',vocabPager:'표현 노트',reviewPager:'수강 후기'})[el.id]||'목록')+' '+n+' 페이지');if(n===page)b.setAttribute('aria-current','page');el.append(b);last=n}}else el.append(make('span','tiny',page+' / '+total));el.append(next)}
function openJourneyReservations(){if(!student||admin)return;view('student');selectBookingPane('upcoming');}
function renderJourneyFuture(){
 const list=$('#progressNext'),nav=$('#progressCalendar');
 list.replaceChildren();nav.replaceChildren();
 const rows=journeyFuture.slice().sort((a,b)=>(a.date+a.start).localeCompare(b.date+b.start)),r=rows.find(x=>['paid','demo'].includes(x.status))||rows[0];
 if(!r){list.append(make('p','tiny','예정된 수업이 없습니다.'),button('수업 예약하기','secondary',()=>{resetEdit();view('student')}));return}
 const date=new Date(r.date+'T12:00:00+09:00'),parts=r.date.split('-').map(Number),days=Math.round((Date.parse(r.date+'T00:00:00Z')-Date.parse(today()+'T00:00:00Z'))/86400000);
 const row=make('button','journey-next-feature');row.type='button';row.onclick=openJourneyReservations;
 row.setAttribute('aria-label','예약 상세 보기 · '+studentDateLabel(r.date)+' '+studentTimeRange(r.start,r.end));
 const calendar=make('span','journey-next-date'),info=make('span','journey-next-info'),tag=make('span','journey-next-tag',days===0?'오늘':days>0?'D-'+days:'진행 중');
 calendar.append(make('span','',parts[1]+'월'),make('strong','',String(parts[2])),make('span','',new Intl.DateTimeFormat('ko-KR',{weekday:'long',timeZone:'Asia/Seoul'}).format(date)));
 const status=['paid','demo'].includes(r.status)?'예약 확정':({pending:'결제 대기',processing:'처리 중',review:'결제 확인 중'})[r.status]||r.status;
 const loc=r.lesson_mode==='online'?'온라인 · Google Meet':r.lesson_location==='bangbae'?'방배역':'영등포구청역';
 info.append(make('strong','journey-next-time',studentTimeRange(r.start,r.end).split('–')[0]),make('span','',r.duration+'분 수업 · '+loc),make('span','journey-next-status',status));
 row.append(calendar,info,tag);list.append(row);
 nav.append(button('예약 상세 보기 ›','link',openJourneyReservations));
}
function renderStudentProgress(completed,future){$('#studentProgress').classList.toggle('hidden',!!student?.guest_trial);const minutes=completed.reduce((n,r)=>n+(Number(r.duration)||0),0);const h=Math.floor(minutes/60),m=minutes%60;$('#progressMinutes').textContent=h+'h '+m+'min';const booked=future.filter(r=>['paid','demo'].includes(r.status)).reduce((n,r)=>n+(Number(r.duration)||0),0);$('#progressBookedMinutes').textContent=Math.floor(booked/60)+'h '+(booked%60)+'min';renderProgressPasses();if(journeyOwner!==student?.id){journeyOwner=student?.id;journeyNextPage=1}journeyFuture=future;renderJourneyFuture()}
function studentDateLabel(d){return new Intl.DateTimeFormat('ko-KR',{month:'long',day:'numeric',weekday:'short',timeZone:'Asia/Seoul'}).format(new Date(d+'T12:00:00+09:00'))}
function studentTimeRange(start,end){const label=t=>{const [h,m]=t.split(':').map(Number);return (h<12?'오전 ':'오후 ')+(h%12||12)+':'+String(m).padStart(2,'0')};return label(start)+'–'+label(end)}
function studentBookingLimit(days){const d=new Date(today()+'T12:00:00Z');if(days===null){const day=d.getUTCDate();d.setUTCDate(1);d.setUTCMonth(d.getUTCMonth()+1);const last=new Date(Date.UTC(d.getUTCFullYear(),d.getUTCMonth()+1,0)).getUTCDate();d.setUTCDate(Math.min(day,last))}else d.setUTCDate(d.getUTCDate()+days);return d.toISOString().slice(0,10)}
let bookingScope='';
function paginateBookingRows(){const el=$('#upcomingRecords'),all=Array.from(el.children).filter(r=>r.dataset.lessonDate),nav=$('#upcomingPager'),profile=$('#upcomingCard').parentElement===$('#profileReservationSlot'),scope=profile?'all':'month',rows=all.filter(r=>profile||r.dataset.lessonDate<=studentBookingLimit(null));if(bookingOwner!==student?.id||bookingScope!==scope){bookingOwner=student?.id;bookingScope=scope;bookingPage=1}const total=Math.max(1,Math.ceil(rows.length/3));bookingPage=Math.max(1,Math.min(bookingPage,total));const visible=new Set(rows.slice((bookingPage-1)*3,bookingPage*3));all.forEach(r=>r.classList.toggle('hidden',!visible.has(r)));el.querySelector('.booking-empty-filter')?.remove();if(all.length&&!rows.length)el.append(make('p','tiny booking-empty-filter','예정된 수업이 없습니다.'));lessonPager(nav,bookingPage,total,p=>{bookingPage=p;paginateBookingRows()})}
let calendarSubscriptionURL='',calendarSubscriptionOwner=null,calendarSubscriptionEpoch=0;
const calendarSubscriptionButtons=['calendarSubscriptionCopy','calendarSubscriptionApple','calendarSubscriptionGoogle','calendarSubscriptionRevoke'];
function clearCalendarSubscription(){calendarSubscriptionEpoch++;calendarSubscriptionURL='';calendarSubscriptionOwner=null;$('#calendarSubscriptionAddress').value='';$('#calendarSubscriptionStatus').textContent='';if($('#calendarSubscriptionDialog').open)$('#calendarSubscriptionDialog').close();}
const calendarSubscriptionCurrent=(owner,epoch)=>student?.id===owner&&!admin&&epoch===calendarSubscriptionEpoch&&$('#calendarSubscriptionDialog').open;
async function calendarSubscription(action='get'){if(!student||admin||local||config.review||student.guest_trial)return;const owner=student.id,epoch=++calendarSubscriptionEpoch,status=$('#calendarSubscriptionStatus'),check=$('#calendarSubscriptionCheck');check.disabled=true;status.textContent='확인 중…';try{const d=await api('student/calendar-subscription',{action});if(!calendarSubscriptionCurrent(owner,epoch))return;const u=d.path?new URL(d.url||d.path,location.origin):null;if(u&&u.protocol!=='https:')throw Error('보안 구독 주소를 확인해 주세요.');calendarSubscriptionURL=u?u.href:'';calendarSubscriptionOwner=owner;$('#calendarSubscriptionAddress').value=calendarSubscriptionURL;status.textContent=action==='revoke'?'기존 구독 주소가 해제되었습니다. 새로 등록하려면 창을 다시 열어 주세요.':d.last_fetched?'마지막 구독 주소 조회: '+new Date(d.last_fetched*1000).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'})+' KST (개인 캘린더에서 일정 표시를 확인해 주세요.)':'구독 주소 준비 완료 · 아직 외부 캘린더의 조회 기록이 없습니다.';for(const id of calendarSubscriptionButtons)$('#'+id).disabled=!calendarSubscriptionURL;}catch(e){if(calendarSubscriptionCurrent(owner,epoch)){calendarSubscriptionURL='';$('#calendarSubscriptionAddress').value='';status.textContent=e.message;for(const id of calendarSubscriptionButtons)$('#'+id).disabled=true;}}finally{if(calendarSubscriptionCurrent(owner,epoch))check.disabled=action==='revoke'&&!calendarSubscriptionURL;}}
for(const b of document.querySelectorAll('[data-calendar-subscribe]'))b.onclick=()=>{if(!student||admin||student.guest_trial||local||config.review)return;clearCalendarSubscription();for(const id of calendarSubscriptionButtons)$('#'+id).disabled=true;$('#calendarSubscriptionDialog').showModal();calendarSubscription();};
$('#calendarSubscriptionClose').onclick=clearCalendarSubscription;
$('#calendarSubscriptionDialog').addEventListener('close',()=>{if(!$('#calendarSubscriptionDialog').open){calendarSubscriptionEpoch++;calendarSubscriptionURL='';calendarSubscriptionOwner=null;$('#calendarSubscriptionAddress').value='';$('#calendarSubscriptionStatus').textContent='';}});
$('#calendarSubscriptionAddress').onclick=e=>e.target.select();
async function copyCalendarAddress(){if(calendarSubscriptionOwner!==student?.id||!calendarSubscriptionURL)return;const owner=student.id,epoch=calendarSubscriptionEpoch;try{await navigator.clipboard.writeText(calendarSubscriptionURL);if(calendarSubscriptionCurrent(owner,epoch))$('#calendarSubscriptionStatus').textContent='구독 주소를 복사했습니다. 캘린더의 URL 추가란에 붙여 넣으세요.';}catch{if(calendarSubscriptionCurrent(owner,epoch)){$('#calendarSubscriptionAddress').focus();$('#calendarSubscriptionAddress').select();$('#calendarSubscriptionStatus').textContent='위 주소를 길게 눌러 복사해 주세요.';}}}
$('#calendarSubscriptionCopy').onclick=copyCalendarAddress;
$('#calendarSubscriptionApple').onclick=()=>{if(calendarSubscriptionOwner===student?.id&&calendarSubscriptionURL)location.href=calendarSubscriptionURL.replace(/^https:/,'webcal:')};
$('#calendarSubscriptionGoogle').onclick=()=>{if(calendarSubscriptionOwner===student?.id&&calendarSubscriptionURL){window.open('https://calendar.google.com/calendar/u/0/r/settings/addbyurl','_blank','noopener,noreferrer');copyCalendarAddress();}};
$('#calendarSubscriptionCheck').onclick=()=>calendarSubscription();
$('#calendarSubscriptionRevoke').onclick=()=>{if(calendarSubscriptionOwner===student?.id&&confirm('현재 구독 주소를 비활성화하시겠습니까?'))calendarSubscription('revoke')};



let lessonSearchOwner=null,lessonSearchIndex=new Map();
function matchesSearch(query,...fields){const q=String(query||'').trim().toLocaleLowerCase();const hay=fields.filter(x=>x!=null).join(' ').toLocaleLowerCase();return !q||q.split(/\s+/).every(word=>hay.includes(word))}
function filterSavedItems(items,id,searchId){const select=$('#'+id),query=$('#'+searchId).value.trim();syncMonthOptions(select,items,'recent','최신 3개 · Recent 3');const filtered=items.filter(r=>(select.value==='recent'||boardMonthKey(r.created)===select.value)&&matchesSearch(query,r.expression,r.meaning,r.title,r.text,r.category));return select.value==='recent'&&!query?filtered.slice(0,3):filtered}
$('#vocabMonth').onchange=$('#vocabSearch').oninput=()=>{vocabPage=1;renderVocabulary()};
$('#scrapMonth').onchange=$('#scrapSearch').oninput=()=>{scrapPage=1;renderScraps()};
$('#lessonNoteSearch').oninput=()=>{notesPage=1;paginateLessonNotes()};
for(const t of [false,true])$(t?'#adminBoardSearch':'#boardSearch').oninput=()=>{boardViewState(t).page=1;renderBoardPage(t)};
function validateUsername(value){const x=String(value||'').trim().toLowerCase();if(!/^[a-z0-9_]{4,24}$/.test(x)||['admin','teacher','administrator','moderator'].includes(x))throw Error('아이디는 영문·숫자·밑줄 4–24자로 입력해 주세요. 관리자용 아이디는 사용할 수 없습니다.');return x}
function renderPublicId(){if(!student)return;const first=$('#profileEnglishFirst'),last=$('#profileEnglishLast'),disabled=!!config.review||!!student.guest_trial;first.value=student.english_first_name||'';last.value=student.english_last_name||'';first.readOnly=last.readOnly=disabled;const middle=$('#profileEnglishMiddle');middle.value=student.english_middle_initial||'';middle.disabled=disabled||!middle.value;$('#profileMiddleField').classList.toggle('hidden',!middle.value);$('#savePublicId').classList.toggle('hidden',disabled);$('#publicIdStatus').textContent='';const display=englishDisplayName(first.value,last.value,student.english_middle_initial);$('#publicIdHint').textContent=display?'댓글 표시 이름: '+display:'영문 이름을 설정하면 댓글에 이름과 성의 첫 글자만 표시됩니다. 기존 표시 이름: '+(student.public_id||student.username||localPublicId(student.id))}
$('#savePublicId').onclick=async()=>{if(!student||student.guest_trial||config.review)return;const owner=student.id,b=$('#savePublicId');b.disabled=true;try{const english_first_name=validateEnglishName($('#profileEnglishFirst').value),english_last_name=validateEnglishName($('#profileEnglishLast').value),english_middle_initial=$('#profileEnglishMiddle').disabled?'':$('#profileEnglishMiddle').value.trim();if(local){const rows=localStudents(),r=rows.find(s=>s.id===owner);if(!r)throw Error('다시 로그인해 주세요.');const same=englishDisplayName(r.english_first_name,r.english_last_name).toLowerCase()===englishDisplayName(english_first_name,english_last_name).toLowerCase();Object.assign(r,{english_first_name,english_last_name,english_middle_initial:localMiddleInitial(english_first_name,english_last_name,english_middle_initial,owner,same?r.english_middle_initial:'')});setLocalStudents(rows);student=safeStudent(r)}else{const response=await api('student/english-name',{english_first_name,english_last_name,english_middle_initial});if(student?.id!==owner)return;student=response.student}renderPublicId();renderAvatar();$('#publicIdStatus').textContent='영문 이름이 저장되었습니다.'}catch(e){if(e.response?.field==='english_middle_initial'){$('#profileMiddleField').classList.remove('hidden');$('#profileEnglishMiddle').disabled=false;$('#profileEnglishMiddle').focus()}$('#publicIdStatus').textContent=e.message}finally{b.disabled=false}};



