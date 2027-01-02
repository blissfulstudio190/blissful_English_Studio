// Deterministic growth state and copy. No DOM, artwork, storage, or API dependencies.
const StudioGardenGrowth = (() => {
const bloomAt=43, formAt=60, fruitAt=80, ripeAt=90, meterSteps=5;
// Stable milestone IDs are independent of the English and Korean presentation.
const labels=Object.freeze({
 sprout:Object.freeze(['Until it sprouts','새싹이 나기까지']),
 leaves:Object.freeze(['Until its leaves unfold','잎이 펼쳐지기까지']),
 bud:Object.freeze(['Until it buds','꽃봉오리가 맺히기까지']),
 blossom:Object.freeze(['Until it blossoms','꽃이 피기까지']),
 fruit:Object.freeze(['Until it bears fruit','열매가 맺히기까지']),
 seed:Object.freeze(['Until its seeds mature','씨앗이 여물기까지']),
 ripening:Object.freeze(['Until its fruit ripens','열매가 익기까지']),
 buried:Object.freeze(['Until a new seed is planted','새로운 씨앗을 심기까지'])
});
function milestone(n,dry){
 if(n<5)return ['sprout',0,5];
 if(n<15)return ['leaves',5,15];
 if(n<35)return ['bud',15,35];
 if(n<formAt)return ['blossom',35,formAt];
 if(!dry&&n<fruitAt)return ['fruit',formAt,fruitAt];
 if(n<ripeAt)return ['seed',dry?formAt:fruitAt,ripeAt];
 return ['buried',ripeAt,100];
}
function growth(level,points,masterCount,lockedLevel,plantAt){
 const n=Math.max(0,Math.min(99,Math.floor(Number(points)||0)));
 const stage=n<5?0:n<15?1:n<35?2:n<formAt?3:4;
 const cycle=Number.isSafeInteger(masterCount)&&masterCount>0?masterCount:0;
 const master=cycle>0&&stage===0;
 const plant=plantAt(cycle),dry=!plant.fruit;
 const [target,start,end]=milestone(n,dry);
 const [goal,goalKorean]=labels[target==='seed'&&!dry?'ripening':target];
 const marker={sprout:'sprouting',leaves:'leaf',bud:'bud',blossom:'bloom',fruit:'fruit-forming',seed:plant.fruit?'fruit-ripening':'pod',buried:'water'}[target];
 const bloomed=n>=bloomAt;
 const progress=target==='sprout'?n/(end-1):(n-start)/(end-start);
 const leaves=Array.from({length:meterSteps},(_,i)=>Math.max(0,Math.min(1,progress*meterSteps-i)));
 const phase=target==='buried'?goal:stage===0?(master?'New seed':'Seed'):stage===1?'Sprout':stage===2?'Leaves':
   !bloomed?'Buds':n<51?'In bloom':n<formAt?'Full bloom':dry?'Developing seeds':
   n<70?'Young fruit':n<80?'Growing fruit':'Ripening fruit';
 return {level,stage,n,progress,phase,goal,goalKorean,master,lockedLevel,cycle,plant,bloomed,target,marker,leaves};
}
// Split gains without depending on illustration or animation implementation.
function gain(from,to,plantAt){
 const steps=[];
 if(!Number.isSafeInteger(from)||!Number.isSafeInteger(to)||from<0)return steps;
 const state=total=>growth('',total%100,Math.floor(total/100),null,plantAt);
 const units=g=>g.leaves.reduce((sum,fill)=>sum+fill,0);
 while(from<to){
  const g=state(from),goal=from-g.n+milestone(g.n,!g.plant.fruit)[2];
  const complete=to>=goal;
  steps.push({cycle:g.cycle,n:g.n,start:units(g),end:complete?meterSteps:units(state(to)),complete});
  from=complete?goal:to;
 }
 return steps.slice(-6);
}
return Object.freeze({bloomAt,formAt,ripeAt,growth,gain});
})();
