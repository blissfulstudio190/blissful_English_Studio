// Portable rules. The host supplies a Korean calendar day and its own saved attempts.
export const names={opic:'OPIc',toss:'TOEIC Speaking'};
export const bands={
 opic:['NL–NH','NH–IL','IL–IM1','IM1–IM2','IM2–IM3','IM3–IH','IH–AL'],
 toss:['0–50','40–80','60–100','90–130','120–160','150–180','170–200']
};
const topics={
 article:['관사','처음 말하는 명사와 이미 언급한 명사의 관사를 구분하세요.'],
 tense:['시제','과거 경험과 현재 습관을 구분해 동사 시제를 확인하세요.'],
 agreement:['주어와 동사의 일치','주어에 맞춰 동사의 형태를 확인하세요.'],
 preposition:['전치사','시간과 장소 앞에 쓴 전치사를 다시 확인하세요.'],
 plural:['단수·복수','수량과 명사의 단수·복수 형태를 맞추세요.'],
 grammar:['문법','다듬은 문장과 비교하고 같은 형태로 새 문장을 만드세요.'],
 vocabulary:['어휘·표현','반복한 단어 하나를 다른 표현으로 바꿔 보세요.'],
 organization:['답변 구성','결론을 먼저 말하고 이유와 예시를 연결하세요.'],
 detail:['구체적인 근거','언제, 어디서, 무슨 일이 있었는지 예시를 추가하세요.'],
 task:['과제 수행','질문의 요구 사항을 나눠서 모두 답했는지 확인하세요.'],
 transcript_match:['낭독 정확성','원문을 따라 읽고 빠뜨린 단어를 확인하세요.']
};
export function patterns(history){
 const problems=new Map(),types=new Map();
 for(const r of history.slice(0,10)){
  for(const t of r.tasks){
   if(!t.assessed)continue;
   const codes=t.issues.flatMap(k=>k==='grammar'&&t.grammar?.length?t.grammar:[k]);
   const group=types.get(t.task)||{task:t.task,total:0,flagged:0};
   group.total++;
   if(codes.length)group.flagged++;
   types.set(t.task,group);
   for(const code of new Set(codes)){
    if(!Object.hasOwn(topics,code))continue;
    const item=problems.get(code)||{code,label:topics[code][0],tip:topics[code][1],sessions:new Set(),count:0,tasks:new Map()};
    item.count++;item.sessions.add(r.attempt);
    item.tasks.set(t.task,(item.tasks.get(t.task)||0)+1);problems.set(code,item);
   }
  }
 }
 const ranked=[...problems.values()].sort((a,b)=>b.sessions.size-a.sessions.size||b.count-a.count);
 const main=ranked[0];
 const task=main?[...main.tasks].sort((a,b)=>b[1]-a[1])[0][0]:history[0]?.tasks.find(t=>!t.recorded)?.task;
 const strong=[...types.values()].filter(g=>g.total>=2&&g.flagged<g.total).sort((a,b)=>a.flagged/a.total-b.flagged/b.total)[0];
 return {task,main,strong,repeated:ranked.filter(x=>x.sessions.size>=2).slice(0,4)};
}
export function studyPlan(exam,history,today,day){
 const findings=patterns(history);
 const task=findings.task||(exam==='opic'?'Past experience':'Express an opinion');
 const days=day?Math.round((Date.parse(day)-Date.parse(today))/86400000):null;
 const soon=days!==null&&days>=0&&days<=2;
 const minutes=soon?5:days>2&&days<=7?10:15;
 const tip=findings.main?.tip||(exam==='opic'?'사건의 순서와 그때 느낀 점을 구체적으로 말하세요.':'의견을 말하고 이유와 예시를 하나씩 덧붙이세요.');
 const steps=[task+' · '+(soon?'익숙한 문항에 가볍게 답하세요.':'답변을 녹음하고 텍스트로 변환하세요.'),tip,
   soon?'녹음을 한 번 듣고 마무리하세요.':'다듬은 문장을 따라 읽고 다시 녹음해 두 답변을 비교하세요.'];
 const homework=names[exam]+' · '+task+' '+(soon?'1문항':'3문항')+' 연습. '+tip+' 답변을 다시 녹음해 처음과 비교하세요.';
 return {...findings,task,days,minutes,steps,homework,tip};
}
export function score(t){
 const value=t?.accuracy;
 return Number.isFinite(value)&&value>=0&&value<=100?value:null;
}
export function series(exam,history,metric){
 return history.slice().reverse().flatMap(r=>{
  const points=r.tasks.map(score).filter(n=>n!==null);
  const rank=bands[exam].indexOf(r.band);
  const value={band:rank>=0?rank:null,wpm:r.samples?r.wpm:null,pauses:r.audioSamples?r.pauses/r.audioSamples:null,
   pronunciation:points.length?points.reduce((a,b)=>a+b,0)/points.length:null}[metric];
  if(!Number.isFinite(value))return [];
  return [{r,value,label:metric==='band'?r.band:String(+value.toFixed(1))}];
 }).slice(-10);
}
export function matching(a,b){
 return a.tasks.flatMap((q,i)=>{
  if(!q.id||!q.recorded)return [];
  const j=b.tasks.findIndex(t=>t.id===q.id&&t.recorded);
  return j<0?[]:[{i,j,task:q.task}];
 });
}
