// Mock exam report. The host supplies one saved or finished exam and its private evidence.
import {el,action} from './ui.js';
import {bands,score} from './insights.js';
// Owner-adjustable: at or above these averages a label reads Clear.
export const clearFrom={accuracy:80,fluency:80};
export const minimumSeconds=5,minimumWords=5;
const opicLevels=['NL','NM','NH','IL','IM1','IM2','IM3','IH','AL'];
const soundNames={'θ':'th','ð':'th','ɹ':'r','r':'r','ʃ':'sh','ʒ':'s','tʃ':'ch','dʒ':'j','ŋ':'ng','j':'y','ɡ':'g'};
const reasons={
 insufficient:'답변이 짧거나 내용이 분명하지 않아 예상 범위를 정하지 않았어요.',
 incomplete:'녹음하지 않았거나 텍스트로 바꾸지 못한 답변이 있어 예상 범위를 표시하지 않았어요.',
 unavailable:'분석을 마치지 못해 예상 범위를 표시하지 않았어요.'
};
export function levelCells(exam,band){
 if(!bands[exam]?.includes(band))return null;
 const [from,to]=band.split('–');
 if(exam==='opic')return opicLevels.map((label,i)=>({label,on:i>=opicLevels.indexOf(from)&&i<=opicLevels.indexOf(to)}));
 return Array.from({length:20},(_,i)=>({label:'',on:i*10>=Number(from)&&(i+1)*10<=Number(to)}));
}
export function deliveryLabel(kind,value){
 const n=score({accuracy:value});
 return n===null?'':n>=clearFrom[kind]?'Clear':'Needs practice';
}
// Start, middle and end of the exam. Very short answers say little about delivery.
export function pickChecks(answers){
 const usable=answers.flatMap((a,i)=>a?.recorded&&a.seconds>=minimumSeconds&&
  (!a.transcript||a.transcript.trim().split(/\s+/).length>=minimumWords)?[i]:[]);
 if(usable.length<=3)return usable;
 const first=usable[0],last=usable.at(-1),center=(answers.length-1)/2;
 const middle=usable.slice(1,-1).sort((a,b)=>Math.abs(a-center)-Math.abs(b-center)||a-b)[0];
 return [first,middle,last];
}
// A sound heard in two different words is stronger evidence than a single low score.
export function weakestSound(checks){
 const groups=new Map();
 for(const check of checks)for(const hit of check.sounds||[]){
  if(!hit.guide||score({accuracy:hit.score})===null)continue;
  if(!groups.has(hit.sound))groups.set(hit.sound,[]);
  groups.get(hit.sound).push({...hit,question:check.question});
 }
 const ranked=[...groups.values()].map(hits=>({hits:hits.sort((a,b)=>a.score-b.score),
  words:[...new Set(hits.map(h=>h.word.toLowerCase()))],mean:hits.reduce((n,h)=>n+h.score,0)/hits.length}));
 ranked.sort((a,b)=>Number(b.words.length>1)-Number(a.words.length>1)||a.mean-b.mean);
 if(!ranked.length)return null;
 const {hits,words}=ranked[0],worst=hits[0];
 return {question:worst.question,start:worst.start??null,sound:worst.sound,guide:worst.guide,words:words.slice(0,3)};
}
export function combineChecks(checks){
 const average=key=>{
  const values=checks.map(c=>score({accuracy:c.metrics?.[key]})).filter(n=>n!==null);
  return values.length?Math.round(values.reduce((a,b)=>a+b,0)/values.length):null;
 };
 const accuracy=average('accuracy'),fluency=average('fluency');
 if(accuracy===null)return {delivery:null,sound:null};
 return {delivery:{checked:checks.length,accuracy,...(fluency===null?{}:{fluency})},sound:weakestSound(checks)};
}
// History is newest first. Only a full exam of the same type is comparable.
export function previousExam(history,r){
 const at=history.findIndex(row=>row.attempt===r.attempt);
 return at<0?null:history.slice(at+1).find(row=>row.exam===r.exam&&row.mode==='exam')||null;
}
export function comparisonRows(before,after){
 const rows=[];
 const add=(label,a,b,rank)=>{if(a&&b)rows.push({label,before:a,after:b,better:rank(b)>rank(a)});};
 add('예상 범위',before.band,after.band,value=>bands[after.exam].indexOf(value));
 for(const [kind,label] of [['accuracy','발음'],['fluency','유창성']])
  add(label,deliveryLabel(kind,before.delivery?.[kind]),deliveryLabel(kind,after.delivery?.[kind]),value=>Number(value==='Clear'));
 return rows;
}
export function sharedTypes(before,after){
 const types=new Map();
 after.tasks.forEach((task,i)=>{
  const j=before.tasks.findIndex(t=>t.task===task.task&&t.recorded);
  if(task.recorded&&j>=0&&!types.has(task.task))types.set(task.task,{task:task.task,before:j,after:i});
 });
 return [...types.values()];
}
const clockText=seconds=>Math.floor(seconds/60)+':'+String(Math.floor(seconds%60)).padStart(2,'0');
const dayText=r=>new Date(r.created*1000).toLocaleDateString('ko-KR',{timeZone:'Asia/Seoul',month:'long',day:'numeric'});
// Browser recordings often have no duration until they are scanned once, and
// cannot seek before that. Start muted inside the tap, then move and unmute.
export function playFrom(audio,url,seconds=0){
 if(audio.getAttribute('src')!==url)audio.src=url;
 audio.onloadedmetadata=audio.ondurationchange=audio.onseeked=null;
 const go=()=>{
  audio.ondurationchange=null;
  audio.onseeked=()=>{audio.onseeked=null;audio.muted=false;};
  audio.currentTime=Math.min(seconds,audio.duration);
 };
 const move=()=>{
  if(Number.isFinite(audio.duration)){go();return;}
  audio.ondurationchange=()=>{if(Number.isFinite(audio.duration))go();};
  audio.currentTime=1e7;
 };
 audio.muted=seconds>0;
 if(!seconds)audio.currentTime=0;
 else if(audio.readyState>0)move();
 else audio.onloadedmetadata=move;
 return audio.play();
}
function recordings(root){
 const audio=el('audio');audio.hidden=true;audio.preload='none';root.append(audio);
 let current=null;
 const idle=()=>{current?.setAttribute('aria-pressed','false');current=null;};
 audio.onpause=audio.onended=idle;
 return (label,name,url,start=0)=>{
  const b=el('button','','secondary sk-btn sk-play');b.type='button';
  b.setAttribute('aria-pressed','false');b.setAttribute('aria-label',name);b.append(el('span',label));
  b.onclick=async()=>{
   if(current===b){audio.pause();return;}
   for(const other of document.querySelectorAll('audio'))if(other!==audio)other.pause();
   idle();current=b;b.setAttribute('aria-pressed','true');
   b.parentElement.querySelector('.sk-error')?.remove();
   try{await playFrom(audio,url(),start||0);}
   catch(error){
    // A second tap interrupts the first request. That is not a failure.
    if(error.name==='AbortError'||current!==b)return;
    idle();const failed=el('span','녹음을 재생할 수 없습니다.','sk-error');failed.setAttribute('role','alert');b.after(failed);
   }
  };
  return b;
 };
}
function rangeSection(r,reason){
 const cells=levelCells(r.exam,r.band);
 if(!cells&&!reasons[reason])return null;
 const section=el('section','','sk-range');section.append(el('h4','Predicted range'));
 if(!cells){section.append(el('p',reasons[reason]));return section;}
 const [from,to]=r.band.split('–'),bar=el('div','','sk-level');
 bar.setAttribute('role','img');bar.dataset.exam=r.exam;
 bar.setAttribute('aria-label',r.exam==='opic'?'NL부터 AL까지 9단계 중 '+from+'부터 '+to+'까지':'0점부터 200점 중 '+from+'점부터 '+to+'점까지');
 for(const cell of cells){
  const step=el('span',cell.label);step.dataset.on=String(cell.on);bar.append(step);
 }
 section.append(el('p',r.band,'sk-band'),bar);
 if(r.exam==='toss'){
  const scale=el('div','','sk-scale');scale.setAttribute('aria-hidden','true');
  for(const n of [0,50,100,150,200])scale.append(el('span',String(n)));section.append(scale);
 }
 section.append(el('p','말한 내용만 보고 예상한 비공식 결과예요. 발음은 따로 확인하세요.'));
 return section;
}
function deliverySection(delivery,failed){
 if(!delivery&&!failed)return null;
 const section=el('section');section.append(el('h4','Delivery'));
 if(!delivery){section.append(el('p',failed,'sk-note'));return section;}
 const text={accuracy:['발음','대부분의 단어가 또렷하게 들려요.','몇몇 단어를 더 또렷하게 말하는 연습이 필요해요.'],
  fluency:['유창성','말이 자연스럽게 이어져요.','말을 끊지 않고 이어 가는 연습이 필요해요.']};
 for(const [kind,[label,clear,practice]] of Object.entries(text)){
  const value=deliveryLabel(kind,delivery[kind]);if(!value)continue;
  const row=el('div','','sk-delivery'),state=el('strong',value);state.dataset.clear=String(value==='Clear');
  row.append(el('span',label),state,el('p',value==='Clear'?clear:practice,'sk-note'));section.append(row);
 }
 section.append(el('p','답변 '+delivery.checked+'개의 앞부분을 최대 30초씩 확인했어요.'+(failed?' '+failed:''),'sk-note'));
 return section;
}
function practiceSection(view,play){
 const {fix,sound}=view.report||{},{r}=view,points=[];
 if(fix){
  const line=el('p','','sk-fix');line.lang='en';line.append(el('del',fix.before),el('ins',fix.after));
  points.push([fix.title,[line,el('p',fix.note)],fix.question-1,'처음부터',0]);
 }
 if(sound){
  const name=soundNames[sound.sound]||(/^[a-z]$/.test(sound.sound)&&!'aeiou'.includes(sound.sound)?sound.sound:'');
  points.push([sound.words.join(', ')+'의 '+(name?name+' 소리':'모음 소리'),[el('p',sound.guide)],sound.question-1,
   sound.start===null?'처음부터':clockText(sound.start),sound.start]);
 }
 if(!points.length)return null;
 const section=el('section');section.append(el('h4',points.length===2?'Practise these two':'Practise this one'));
 points.forEach(([title,body,i,from,start],n)=>{
  const item=el('article'),bar=el('div','','sk-bar');
  item.append(el('h5',(points.length>1?n+1+'. ':'')+title),...body);
  if(r.tasks[i]?.recorded&&view.audio(i))bar.append(play('Q'+(i+1)+' · '+from,(i+1)+'번 답변 '+(start?from+'부터':'처음부터')+' 듣기',()=>view.audio(i),start));
  if(view.retry&&r.tasks[i]?.id){
   const again=action('Say it again',()=>view.retry(i));again.className='primary sk-btn sk-again';
   again.setAttribute('aria-label',(i+1)+'번 문항 다시 말하기');bar.append(again);
  }
  if(bar.childElementCount)item.append(bar);section.append(item);
 });
 return section;
}
function teacherSection(comment){
 if(!comment)return null;
 const section=el('section','','sk-teacher');section.append(el('h4','From your teacher'),el('p',comment));
 return section;
}
function comparisonSection(view,play){
 const {previous,r}=view;if(!previous)return null;
 const rows=comparisonRows(previous,r),pairs=sharedTypes(previous,r).filter(p=>view.before(previous,p.before)&&view.audio(p.after));
 if(!rows.length&&!pairs.length)return null;
 const section=el('section');
 section.append(el('h4','Since your last mock exam'),el('p',dayText(previous)+'과 비교했어요.','sk-note'));
 for(const row of rows){
  const line=el('div','','sk-change'),after=el('span',row.after);after.dataset.better=String(row.better);
  const value=el('p');value.append(...(row.before===row.after?[after,', 지난번과 같아요']:[row.before+' → ',after]));
  line.append(el('span',row.label,'sk-note'),value);section.append(line);
 }
 if(pairs.length){
  const stage=el('div','','sk-listen'),pick=el('select');
  pick.setAttribute('aria-label','비교할 문항 유형');
  for(const p of pairs)pick.add(new Option(p.task,p.task));
  const preferred=pairs.findIndex(p=>p.task===r.tasks[(view.report?.fix?.question||0)-1]?.task);
  pick.selectedIndex=preferred>=0?preferred:Math.max(0,pairs.findIndex(p=>p.task!=='Read aloud'));
  const show=()=>{
   const p=pairs[pick.selectedIndex];
   stage.replaceChildren(play('지난번','지난번 '+p.task+' 답변 듣기',()=>view.before(previous,p.before)),
    play('이번','이번 '+p.task+' 답변 듣기',()=>view.audio(p.after)));
  };
  pick.onchange=()=>{section.parentElement?.querySelector(':scope > audio')?.pause();show();};show();
  section.append(el('h5','같은 유형의 답변 들어 보기'),pick,stage);
 }
 return section;
}
export function commentForm(r,comment,ports){
 const form=el('form','','sk-comment'),label=el('label','From your teacher'),field=el('textarea');
 const save=el('button','저장'),remove=el('button','삭제'),status=el('p','','sk-note'),bar=el('div','','sk-bar');
 save.className='primary sk-btn';remove.className='secondary sk-btn';
 field.maxLength=1000;field.rows=4;status.setAttribute('role','status');save.type='submit';remove.type='button';
 let saved=comment||'',busy=false;field.value=saved;
 const paint=()=>{
  const dirty=field.value.trim()!==saved;
  if(dirty)form.dataset.dirty='1';else delete form.dataset.dirty;
  save.disabled=busy||!dirty||!field.value.trim();remove.hidden=!saved;remove.disabled=busy;field.disabled=busy;
 };
 async function send(data,done){
  busy=true;paint();status.textContent='';
  try{saved=await ports.comment(r,data);field.value=saved;status.textContent=done;}
  catch(error){status.textContent=error.message||'저장하지 못했습니다.';}
  finally{busy=false;paint();}
 }
 field.oninput=paint;
 form.onsubmit=event=>{event.preventDefault();if(!save.disabled)void send({action:'save',text:field.value.trim()},'저장했습니다.');};
 remove.onclick=()=>{if(confirm('코멘트를 삭제할까요?'))void send({action:'delete'},'삭제했습니다.');};
 label.append(field);bar.append(save,remove);form.append(label,bar,status);paint();return form;
}
// Returns null when an older exam has nothing to report.
export function examReport(view){
 const root=el('div','','sk-report'),play=recordings(root),{r,report}=view;
 const sections=[rangeSection(r,report?.reason),deliverySection(r.delivery,view.deliveryNote)];
 if(report?.strength){
  const well=el('section'),quote=el('p',report.strength.quote,'sk-quote');quote.lang='en';
  well.append(el('h4','What you did well'),el('p',report.strength.note),quote);sections.push(well);
 }
 sections.push(practiceSection(view,play),view.form||teacherSection(view.comment),comparisonSection(view,play));
 const shown=sections.filter(Boolean);root.append(...shown);
 return shown.length?root:null;
}
// A saved exam, for My Progress, Previous Results and the lead instructor.
export function savedReport(r,detail,ports,history){
 const audio=(row,i)=>ports.audio?.(row,i)||'';
 return examReport({r,report:detail.report,comment:detail.comment,previous:previousExam(history,r),
  audio:i=>audio(r,i),before:audio,
  form:ports.teacher&&ports.comment&&!ports.readOnly?commentForm(r,detail.comment,ports):null,
  retry:ports.retry&&!ports.teacher&&!ports.readOnly?i=>ports.retry(r,i,detail.answers[i]):null});
}
export function reportWithAnswers(host,r,detail,ports,history,cards){
 const report=savedReport(r,detail,ports,history);
 if(!report){cards(host);return;}
 const list=el('div'),toggle=action(detail.answers.length+'개 답변 모두 보기',()=>{
  const open=toggle.getAttribute('aria-expanded')!=='true';
  for(const a of list.querySelectorAll('audio'))a.pause();
  ports.stop?.();list.replaceChildren();if(open)cards(list);
  toggle.setAttribute('aria-expanded',String(open));
  toggle.textContent=open?'답변 접기':detail.answers.length+'개 답변 모두 보기';
 });
 toggle.setAttribute('aria-expanded','false');
 host.append(report,toggle,list);
}
