const assert=require('node:assert/strict');
const fs=require('node:fs');
const vm=require('node:vm');
const source=['question-bank','exam-data'].map(name=>fs.readFileSync('frontend/js/speaking-'+name+'.js','utf8')).join('\n');
const [bank,exam]=vm.runInNewContext(source+'\n;[StudioSpeakingQuestionBank,StudioSpeakingExam]');
const unique=items=>new Set(items).size;
const oral=Object.values(bank.topicSets).flat(2).concat(bank.related,bank.comparisonPool,bank.opinionPool);
assert.equal(unique(oral)+2*bank.scenarios.length+1,900);
const toss=[...bank.readPassages,...bank.responseClusters.flat(),...bank.infoSets.flatMap(s=>s.prompts),...bank.opinions,...Object.values(bank.pictures).map(p=>p.src)];
assert.equal(unique(toss),550);
for(const [key,p] of Object.entries(bank.pictures)){
 if(key.startsWith('set'))assert.ok(fs.statSync('.'+p.src).size>1000);
}
for(let run=0;run<5;run++){
 const history=[],pictures=[],seen=new Set();
 for(let n=0;n<50;n++){
  const {questions}=exam.buildToss(pictures,Math.random,history);
  assert.ok(exam.validateMock('toss',questions));
  for(const q of questions){
   const id=q.picture||q.prompt;
   assert.ok(!seen.has(id),id);seen.add(id);
   if(q.picture)pictures.push(q.picture);
   history.push(q.bankKey);
  }
 }
 assert.equal(seen.size,550);
 const next=exam.buildToss(pictures,Math.random,history).questions;
 assert.equal(next[2].picture,pictures[0]);
 assert.equal(next[0].bankKey,history[0]);
}
for(let level=1;level<=6;level++){
 const history=[];
 for(let n=0;n<58;n++){
  const plan=exam.opicPlan([],level,Math.random,history);
  const questions=[...exam.opicFirst(plan),...exam.opicSecond(plan)];
  assert.ok(exam.validateMock('opic',questions,level));
  const keys=new Set(questions.slice(1).map(q=>q.bankKey));
  for(const k of keys){
   assert.ok(k);
   const limit=k.startsWith('opic:topic:')?15:/^opic:(role|related):/.test(k)?32:58;
   if(n<limit)assert.ok(!history.includes(k),k);
   history.push(k);
  }
 }
}
console.log('Original bank and rotation checks passed.');
// Six survey choices plus surprise topics cover 90 distinct clusters across 30 full mocks.
const answers=[[0],[0],[0],[0,1,2],[],[],[]],taken=[];
for(let i=0;i<30;i++){
 const plan=exam.opicPlan(answers,4,Math.random,taken);
 const items=[...exam.opicFirst(plan),...exam.opicSecond(plan)];
 for(const item of items.filter(q=>q.type==='Description')){
  assert.ok(!taken.includes(item.bankKey));
  taken.push(item.bankKey);
 }
}
assert.equal(taken.length,90);
for(const n of [5,10,15]){
 const items=exam.buildToss().questions;
 const practice=exam.quickPractice(items,n,['Use provided information']);
 assert.equal(practice[0].type,'Use provided information');
 assert.equal(practice.filter(x=>x.information).length,3);
 assert.ok(practice.every(q=>items.includes(q)));
}
for(let month=0;month<=6;month++){
 bank.releaseThrough(month);
 bank.releaseThrough(month);
 const spoken=Object.values(bank.topicSets).flat(2).concat(bank.related,bank.comparisonPool,bank.opinionPool);
 assert.equal(unique(spoken)+bank.scenarios.length*2+1,900+month*50);
 const written=[...bank.readPassages,...bank.responseClusters.flat(),...bank.infoSets.flatMap(s=>s.prompts),...bank.opinions];
 assert.equal(unique(written)+100,550+month*33);
 assert.ok([...spoken,...written].every(x=>typeof x==='string'&&!/undefined|null|\[object/.test(x)));
}
console.log('Six monthly editions, complete task groups and text integrity passed.');
exam.configure({edition:6});
const all=exam.catalog();
// Original catalog plus 32 new triplets and the third slot in 38 scenarios.
const expectedSize=1948+32*3+38;
assert.equal(all.length,expectedSize);
assert.equal(all.filter(q=>q.itemId.startsWith('opic:role:')&&q.type==='Related experience').length,38);
assert.equal(all.filter(q=>Object.hasOwn(bank.unexpected,q.bankKey?.split(':')[2])).length,96);
assert.equal(unique(all.map(q=>q.itemId)),expectedSize);
assert.ok(all.every(q=>q.prompt&&q.hint&&exam.available(q.bankKey)&&!q.prompt.includes('undefined')));
assert.ok(exam.similar('Describe your favorite film.','Tell me about your favourite movie.'));
assert.ok(!exam.similar('Describe your favorite movie.','Describe your favorite book.'));
exam.configure({edition:6,changes:[
 {id:'toss:info:0#1',disabled:true},
 {id:'toss:read:500#0',prompt:'This theater will reopen next Monday following extensive renovations.'},
 {id:'toss:opinion:0#0',prompt:'Describe your favorite movie.'},
 {id:'toss:opinion:1#0',prompt:'Tell me about your favourite film.'}
]});
assert.equal(exam.recall(['toss:info:0#0']).length,0);
assert.equal(exam.recall(['toss:info:1#1']).length,3);
assert.equal(exam.recall(['toss:read:500#0'])[0].prompt.startsWith('This theater'),true);
assert.equal(exam.available('toss:opinion:1'),false);
exam.configure({edition:6});
assert.equal(exam.catalog().length,expectedSize);
