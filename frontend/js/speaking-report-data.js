// Speaking report data: pure calculation and serialization. No DOM, session, storage or API access.
const StudioSpeakingReportData=(()=>{
 const spokenMetrics=r=>{
  const values=r?.pronunciation?.metrics||{};
  return r?.comparison||[['accuracy','정확도'],['fluency','유창성'],['completeness','완성도']]
   .filter(([k])=>Number.isFinite(values[k])).map(([k,title])=>title+' '+values[k]).join(' · ');
 };
 function grammarTags(points){
  const notes=points.filter(p=>p.category==='grammar').map(p=>p.note).join(' ');
  const matches={article:/관사|articles?/i,tense:/시제|과거형|현재형|tense/i,agreement:/주어.{0,10}일치|agreement/i,preposition:/전치사|preposition/i,plural:/복수|단수|plural/i};
  return Object.keys(matches).filter(k=>matches[k].test(notes));
 }
 function reportData({questions,results,owner,trendSession,exam,mode,goal,level,band}){
  const words=[];let time=0,seconds=0,samples=0;
  const tasks=questions.map((q,i)=>{
   const r=results[i],text=r?.transcript?.trim()||'',duration=(r?.elapsed||0)/1000;
   seconds+=duration;
   if(text&&duration>=1&&q.type!=='Read aloud'){
    words.push(...(text.toLowerCase().match(/[a-z]+(?:'[a-z]+)?/g)||[]));
    time+=duration;samples++;
   }
   const assessed=!!r?.suggestion&&r.suggestionTranscript===text;
   return {id:q.itemId,accuracy:Number.isFinite(r?.pronunciation?.metrics?.accuracy)?Math.round(r.pronunciation.metrics.accuracy):null,level:exam==='opic'?Number(level):0,grammar:assessed?grammarTags(r.suggestion.diagnostics):[],task:q.type,recorded:!!r,assessed,issues:assessed?[...new Set(r.suggestion.diagnostics.map(d=>d.category))]:[]};
  });
  return {action:'save',account:owner,attempt:trendSession,exam,mode,goal:String(goal),tasks,band,
   seconds:Math.round(seconds),samples,words:words.length,distinct:new Set(words).size,
   fillers:words.filter(word=>/^(um+|uh+|erm+|hmm+)$/.test(word)).length,
   wpm:time?Math.min(2000,Math.round(60*words.length/time)):0};
 }
 function answerSnapshot({questions,results,firstTakes,data}){
  return questions.map((q,i)=>{
   const r=results[i],transcript=r?.transcript?.trim()||'';
   const ai=r?.suggestionTranscript===transcript?r.suggestion:null;
   const pronunciation=r?.pronunciation;
   const metrics=pronunciation?.metrics||{};
   const scores=[['accuracy','정확도'],['fluency','유창성'],['completeness','완성도']]
    .filter(([key])=>Number.isFinite(metrics[key])).map(([key,label])=>label+' '+metrics[key]);
   const original=firstTakes[i];
   const before=r&&original?.blob?{transcript:original.transcript||'',pronunciation:spokenMetrics(original)}:undefined;
   return {id:q.itemId,before,question:q.prompt,context:data.taskContext(q),picture:data.pictureDetails(q)?.src||'',
    transcript,corrected:ai?.corrected_answer||'',suggested:ai?.suggested_answer||'',
    feedback:(ai?.diagnostics||[]).map(d=>(d.before?d.before+' → '+d.after+' · ':'')+d.note).join('\n'),
    pronunciation:[...scores,...(pronunciation?.tips||[]).filter(x=>typeof x==='string')].join('\n')};
  });
 }
 return Object.freeze({spokenMetrics,reportData,answerSnapshot});
})();
