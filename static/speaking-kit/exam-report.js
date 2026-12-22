// Mock exam report. The host supplies one saved or finished exam and its private evidence.
import {el,action} from './ui.js';
import {bands,score} from './insights.js';
const opicLevels=['NL','NM','NH','IL','IM1','IM2','IM3','IH','AL'];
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
const clockText=seconds=>Math.floor(seconds/60)+':'+String(Math.floor(seconds%60)).padStart(2,'0');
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
function practiceSection(view,play){
 const {fix}=view.report||{},{r}=view,points=[];
 if(fix){
  const line=el('p','','sk-fix');line.lang='en';line.append(el('del',fix.before),el('ins',fix.after));
  points.push([fix.title,[line,el('p',fix.note)],fix.question-1,'처음부터',0]);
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
// Returns null when an older exam has nothing to report.
export function examReport(view){
 const root=el('div','','sk-report'),play=recordings(root),{r,report}=view;
 const sections=[rangeSection(r,report?.reason)];
 if(report?.strength){
  const well=el('section'),quote=el('p',report.strength.quote,'sk-quote');quote.lang='en';
  well.append(el('h4','What you did well'),el('p',report.strength.note),quote);sections.push(well);
 }
 sections.push(practiceSection(view,play));
 const shown=sections.filter(Boolean);root.append(...shown);
 return shown.length?root:null;
}
// A saved exam, for My Progress, Previous Results and the lead instructor.
export function savedReport(r,detail,ports,history){
 const audio=(row,i)=>ports.audio?.(row,i)||'';
 return examReport({r,report:detail.report,
  audio:i=>audio(r,i),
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
