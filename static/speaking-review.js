import {reviewCard,compareAudio} from './speaking-kit/ui.js';
import {bridge} from './speaking-kit/bridge.js';
import {reportWithAnswers} from './speaking-kit/exam-report.js';
export {bridge,overview} from './speaking-kit/bridge.js';
const element=(tag,text='',className='')=>{
 const el=document.createElement(tag);el.textContent=text;el.className=className;return el;
};
const stamp=r=>new Date(r.created*1000).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'short',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false});
const ratio=(n,d,scale=1,suffix='')=>d?Number((n*scale/d).toFixed(1))+suffix:'—';
function measures(r){
 const assessed=r.tasks.filter(t=>t.assessed),recorded=r.tasks.filter(t=>t.recorded).length;
 return [
  ['예상 범위',r.band||'—'],['답변 문항',recorded+' / '+r.tasks.length],
  ['평균 답변 시간',ratio(r.seconds,recorded,1,'초')],
  ['분당 단어 수',r.samples?r.wpm+'개':'—'],
  ['긴 침묵 / 답변',ratio(r.pauses,r.audioSamples,1,'회')],
  ['추임새 / 100단어',ratio(r.fillers,r.words,100,'회')],
  ['어휘 다양성',ratio(r.distinct,r.words,100,'%')],
  ['문법 지적 비율',ratio(assessed.filter(t=>t.issues.includes('grammar')).length,assessed.length,100,'%')]
 ];
}
export function compare(host,history,ports){
 if(history.length<2)return;
 const section=element('section','','sr-compare'),pickers=element('div','','sr-pickers'),grid=element('div','','sr-grid');
 const heading=element('h4','결과 비교');
 const choices=['이전 기록','최근 기록'].map((label,i)=>{
  const wrap=element('label',label),select=element('select');
  for(let n=0;n<history.length;n++){
   const r=history[n];select.add(new Option(stamp(r)+' · '+(r.mode==='exam'?'실전':'연습')+' #'+(history.length-n),n));
  }
  select.selectedIndex=1-i;wrap.append(select);pickers.append(wrap);
  return select;
 });
 const note=element('p','','sr-note'),matches=element('div');
 function paint(){
  const [a,b]=choices.map(s=>history[s.selectedIndex]);
  const left=measures(a),right=measures(b);
  grid.replaceChildren();matches.replaceChildren();
  if(ports)compareAudio(matches,a,b,ports);
  for(let i=0;i<left.length;i++){
   const row=element('div','','sr-line');
   row.append(element('span',left[i][0]),element('span',left[i][1]),element('span',right[i][1]));
   grid.append(row);
  }
  note.textContent=(a.mode!==b.mode?'실전과 연습은 문항 구성이 다릅니다. ':'')+'예상 범위는 비공식입니다. — 표시는 측정값이 없는 항목입니다.';
 }
 choices.forEach((s,i)=>s.onchange=()=>{
  const other=choices[1-i];
  if(s.value===other.value)other.selectedIndex=s.selectedIndex?0:1;
  if(choices[0].selectedIndex<choices[1].selectedIndex){
   const first=choices[0].selectedIndex;choices[0].selectedIndex=choices[1].selectedIndex;choices[1].selectedIndex=first;
  }
  paint();
 });
 paint();
 const help=element('details');
 help.append(element('summary','측정 기준'),element('p','긴 침묵은 말하는 중 2초 이상 멈춘 횟수입니다. 어휘 다양성은 전체 단어 중 서로 다른 단어의 비율이고, 문법 지적 비율은 분석한 답변 중 문법 피드백이 있는 비율입니다. 답변 길이와 문제 유형에 따라 달라집니다.','sr-note'));
 section.append(heading,pickers,grid,matches,note,help);host.append(section);
}
export function answerView(host,owner,result,valid,ports=bridge(owner,valid,{teacher:true}),history=[]){
 const exam=result.mode==='exam',name=exam?'리포트':'답변';
 const button=element('button',name,'secondary studio-fold'),panel=element('div','','sr-answers');
 const fold=open=>{
  button.setAttribute('aria-expanded',String(open));
  button.title=name+' '+(open?'접기':'펼치기');button.setAttribute('aria-label',button.title);
 };
 button.type='button';fold(false);

 let opened=false;
 async function toggle(){
  if(!valid()||button.disabled)return;
  if(opened){
   if(panel.querySelector('[data-dirty]')&&!confirm('작성 중인 코멘트를 닫을까요?'))return;
   for(const a of panel.querySelectorAll('audio'))a.pause();
    ports.stop?.();panel.replaceChildren();fold(false);opened=false;return;
  }
  button.disabled=true;
  try{
   const detail=await ports.detail(result);
   if(!valid()||!host.isConnected)return;
   if(!detail.answers.length)throw Error();
   panel.replaceChildren();
    const cards=target=>detail.answers.forEach((a,i)=>target.append(reviewCard(result,i,a,ports,i===0)));
    if(exam)reportWithAnswers(panel,result,detail,ports,history,cards);else cards(panel);
    fold(true);opened=true;
  }catch{panel.textContent='답변을 불러오지 못했습니다. 다시 확인해 주세요.';}
  finally{button.disabled=false;}
 }
 button.onclick=toggle;
 host.append(button,panel);
 return {open:async()=>{if(!opened)await toggle();}};
}
