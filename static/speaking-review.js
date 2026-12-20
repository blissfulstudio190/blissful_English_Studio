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
export function compare(host,history){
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
 const note=element('p','','sr-note');
 function paint(){
  const [a,b]=choices.map(s=>history[s.selectedIndex]);
  const left=measures(a),right=measures(b);
  grid.replaceChildren();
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
 section.append(heading,pickers,grid,note,help);host.append(section);
}
export function answerView(host,owner,result,valid){
 const button=element('button','답변 보기','secondary'),panel=element('div','','sr-answers');
 button.type='button';button.setAttribute('aria-expanded','false');
 const url='/api/studio/speaking-answers?'+new URLSearchParams({owner,attempt:result.attempt});
 let opened=false;
 button.onclick=async()=>{
  if(!valid())return;
  if(opened){
   for(const a of panel.querySelectorAll('audio'))a.pause();
   panel.replaceChildren();button.textContent='답변 보기';button.setAttribute('aria-expanded','false');opened=false;return;
  }
  button.disabled=true;
  try{
   const response=await fetch(url,{credentials:'same-origin',cache:'no-store'});
   const data=await response.json();
   if(!valid()||!host.isConnected)return;
   if(!response.ok||!data.answers?.length)throw Error();
   panel.replaceChildren();
   for(const [i,a] of data.answers.entries()){
    const task=result.tasks[i],card=element('details','','sr-item');card.open=i===0;
    card.append(element('summary',(i+1)+' · '+task.task),element('p',a.question,'sr-question'));
    if(/^\/static\/(toss-picture-\d+|toss-pictures\/[a-z0-9-]+)\.webp$/.test(a.picture)){
     const image=element('img');image.src=a.picture;image.alt='사진 묘사 문항';card.append(image);
    }
    if(a.context)card.append(element('p',a.context,'sr-note'));
    if(a.recorded){
     const audio=element('audio');audio.controls=true;audio.preload='none';audio.src=url+'&audio='+i;
     audio.setAttribute('aria-label',(i+1)+'번 답변 녹음');
     audio.onplay=()=>{for(const other of panel.querySelectorAll('audio'))if(other!==audio)other.pause();};
     audio.onerror=()=>{audio.replaceWith(element('p','녹음을 재생할 수 없습니다. 다시 로그인하거나 다른 브라우저를 사용해 주세요.'));};
     card.append(audio);
    }else card.append(element('p','녹음 없음','sr-note'));
    for(const [label,value] of [['Your Answer',a.transcript],['Corrected Answer',a.corrected],['Suggested Answer · '+result.goal,a.suggested],['Learning Points',a.feedback],['발음 피드백',a.pronunciation]]){
     if(value)card.append(element('h5',label),element('p',value));
    }
    card.ontoggle=()=>{if(!card.open)card.querySelector('audio')?.pause();};
    panel.append(card);
   }
   button.textContent='답변 접기';button.setAttribute('aria-expanded','true');opened=true;
  }catch{panel.textContent='답변을 불러오지 못했습니다. 다시 확인해 주세요.';}
  finally{button.disabled=false;}
 };
 host.append(button,panel);
}
if(!document.querySelector('link[href="/static/speaking-review.css"]')){
 const css=document.createElement('link');css.rel='stylesheet';css.href='/static/speaking-review.css';document.head.append(css);
}
