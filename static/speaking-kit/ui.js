import {studyPlan,names,series,score,matching} from './insights.js';
import {reportWithAnswers} from './exam-report.js';
export const el=(tag,text='',cls='')=>{
 const n=document.createElement(tag);n.textContent=text;n.className=cls;return n;
};
const dateLabel=r=>new Date(r.created*1000).toLocaleString('ko-KR',{timeZone:'Asia/Seoul',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false});
const note=t=>el('p',t,'sk-note');
export function action(title,run){
 const b=el('button',title,'secondary sk-btn');b.type='button';
 b.onclick=async()=>{
  if(b.disabled)return;
  b.disabled=true;
  try{await run(b);}
  catch(e){
   const msg=el('span',e.message||'다시 시도하세요.','sk-error');msg.role='alert';
   b.parentElement?.querySelector('.sk-error')?.remove();b.after(msg);
  }finally{b.disabled=false;}
 };
 return b;
}
const bar=(...nodes)=>{const n=el('div','','sk-bar');n.append(...nodes);return n;};
const box=(label,opened=false)=>{
 const n=el('details','','sk-box');n.open=opened;n.append(el('summary',label));return n;
};
export function plot(exam,history,open){
 const section=el('div','','sk-plot'),pick=el('select'),graph=el('div','','sk-bars'),status=el('output','','sk-value');
 const metrics={band:'예상 범위',wpm:'분당 단어 수',pauses:'답변당 긴 침묵',pronunciation:'발음 정확도'};
 for(const [k,label] of Object.entries(metrics))pick.add(new Option(label,k));
 pick.setAttribute('aria-label','추이 항목');
 pick.value=Object.keys(metrics).find(k=>series(exam,history,k).length)||'band';
 const controls=bar(el('h4','My Progress'),pick);
 function draw(){
  graph.replaceChildren();status.replaceChildren();
  const points=series(exam,history,pick.value);
  graph.hidden=!points.length;
  if(!points.length){status.textContent=pick.value==='band'?'실전 시험에서 예상 범위를 확인한 후 저장하세요.':'이 항목을 측정한 기록이 없습니다.';return;}
  const max={band:7,pronunciation:100}[pick.value]||Math.max(1,...points.map(p=>p.value));
  function select(index){
   const {r,label}=points[index];
   for(const [j,b] of [...graph.children].entries())b.setAttribute('aria-pressed',String(j===index));
   status.replaceChildren(el('span',dateLabel(r)+' · '+label+(pick.value==='band'?' (비공식)':'')));
   if(open)status.append(action('기록 보기',()=>open(r)));
  }
  points.forEach(({r,label,value},i)=>{
   const b=el('button','','sk-point');b.type='button';
   b.setAttribute('aria-label',dateLabel(r)+' · '+metrics[pick.value]+' '+label);
   b.title=b.getAttribute('aria-label');b.onclick=()=>select(i);
   const fill=el('span');fill.style.height=Math.max(3,(value+(pick.value==='band'?1:0))/max*100)+'%';
   b.append(fill,el('small',String(i+1)));graph.append(b);
  });
  select(points.length-1);
 }
 pick.onchange=draw;section.append(controls,graph,status);draw();return section;
}
export function pending(host,plan,ports,exam){
 for(const job of plan.homework.filter(j=>(!exam||j.exam===exam)&&(!j.accepted||ports.teacher))){
  const row=el('div','','sk-job');
  row.append(el('strong',job.accepted?'수락한 과제':'과제 제안'),el('p',job.text));
  if(job.due)row.append(note('기한 · '+job.due));
  if(!ports.teacher)row.append(action('수락하고 To-do List에 추가',async()=>{
   await ports.update({action:'accept',id:job.id});
   row.replaceChildren(note('To-do List에 추가했습니다.'));ports.refresh?.();
  }));
  host.append(row);
 }
}
export function planner(host,exam,history,ports,plan){
 const wrap=el('div','','sk-plan');host.append(wrap);
 function paint(){
  const day=plan.dates[exam]||'',p=studyPlan(exam,history,plan.today,day);
  const counter=p.days===null?'시험일 미정':p.days<0?'지난 시험':p.days===0?'D-Day':'D−'+p.days;
  const heading=el('h4',ports.teacher?'Next Lesson':'My Study Plan');
  wrap.replaceChildren(bar(heading,el('span',counter,'sk-chip')));
  if(ports.teacher){
   wrap.append(note('목표 '+(history[0]?.goal||'미정')+' · 예상 '+(history.find(r=>r.band)?.band||'미측정')+(day?' · '+day:'')));
  }else{
   const date=el('input');date.type='date';date.value=day;date.setAttribute('aria-label','시험일');
   const save=action('시험일 저장',async()=>{plan=await ports.update({action:'date',exam,day:date.value});paint();});
   wrap.append(bar(date,save));
  }
  wrap.append(el('p',p.task+' · '+p.minutes+'분','sk-focus'));
  const steps=el('ol');for(const step of p.steps)steps.append(el('li',step));wrap.append(steps);
  if(p.repeated.length){
   wrap.append(el('h5','Recurring Mistakes'));
   for(const item of p.repeated)wrap.append(note(item.label+' · 최근 '+Math.min(history.length,10)+'회 중 '+item.sessions.size+'회 · '+item.count+'문항'));
  }else wrap.append(note('같은 개선점이 두 번 이상의 기록에 나오면 여기에 표시됩니다.'));
  if(p.strong)wrap.append(note('상대적 강점 · '+p.strong.task+' (분석 '+p.strong.total+'문항)'));
  if(ports.teacher){
   const form=box('과제 지정'),text=el('textarea'),due=el('input');
   text.rows=4;text.maxLength=300;text.value=p.homework;text.setAttribute('aria-label','추천 과제');
   due.type='date';due.min=plan.today;due.setAttribute('aria-label','과제 기한');
   form.append(text,bar(due,action('과제 보내기',async()=>{
    if(!text.value.trim())throw Error('과제 내용을 작성하세요.');
    plan=await ports.update({action:'assign',exam,task:p.task,text:text.value.trim(),due:due.value});
    paint();wrap.append(note('학생이 수락하면 To-do List에 추가됩니다.'));
   })));wrap.append(form);
  }else if(ports.practice)wrap.append(action('추천 연습 시작',()=>ports.practice(exam,p.task,history[0],p.minutes)));
  pending(wrap,plan,ports,exam);
 }
 paint();
}
export function player(src,label){
 const a=el('audio');a.preload='none';a.controls=true;a.src=src;a.setAttribute('aria-label',label);
 a.onplay=()=>{for(const other of document.querySelectorAll('audio'))if(other!==a)other.pause();};
 return a;
}
export function pair(before,after){
 const grid=el('div','','sk-pair');
 for(const [name,item] of [['Before',before],['After',after]]){
  const column=el('div');column.append(el('h5',name));
  if(item.url)column.append(player(item.url,name));
  if(item.transcript)column.append(el('p',item.transcript));
  if(item.pronunciation)column.append(note(item.pronunciation));
  grid.append(column);
 }
 return grid;
}
export function compareAudio(host,a,b,ports){
 const matches=matching(a,b);
 if(!a.archived||!b.archived||!matches.length)return;
 const panel=box('Before & After · 같은 문항 '+matches.length+'개'),choice=el('select'),stage=el('div');
 choice.setAttribute('aria-label','비교할 문항');
 for(const {task,i} of matches)choice.add(new Option((i+1)+' · '+task));
 let seq=0;
 async function show(){
  const token=++seq;stage.replaceChildren();
  if(!panel.open)return;
  try{
   const {i,j}=matches[choice.selectedIndex];
   const [left,right]=await Promise.all([ports.answers(a),ports.answers(b)]);
   if(!ports.valid()||token!==seq||!panel.isConnected)return;
   if(left[i].question!==right[j].question){stage.append(note('문항 내용이 변경되어 직접 비교할 수 없습니다.'));return;}
   stage.append(el('p',left[i].question),pair(left[i],right[j]));
  }catch{if(token===seq)stage.append(note('답변을 다시 불러와 주세요.'));}
 }
 panel.ontoggle=show;choice.onchange=show;panel.append(choice,stage);host.append(panel);
}

export function reviewCard(r,i,a,ports,opened=false){
 const task=r.tasks[i],card=box((i+1)+' · '+task.task,opened);
 const interactive=!ports.teacher&&!ports.readOnly,notebook=interactive&&ports.notebook?.(r,i,a);
 card.classList.add('sr-item');
 const prompt=el('p',a.question,'sr-question');
 card.append(prompt);
 if(notebook)card.append(notebook.selection([prompt]),notebook.actions(()=>({
  before:a.transcript,after:a.corrected,reason:a.feedback
 })));
 if(/^\/static\/(toss-picture-\d+|toss-pictures\/[a-z0-9-]+)\.webp$/.test(a.picture)){
  const image=el('img');image.src=a.picture;image.alt='사진 묘사 문항';card.append(image);
 }
 if(a.context)card.append(note(a.context));
 if(a.recorded&&a.url){
  const audio=player(a.url,(i+1)+'번 답변 녹음');
  audio.onerror=()=>audio.replaceWith(note('녹음을 재생할 수 없습니다. 로그인을 확인하세요.'));
  if(a.before){
   const before=pair(a.before,{...a,transcript:''});
   card.append(before);
  }else card.append(audio);
 }else card.append(note(a.recorded?'텍스트 답변 · 미리보기':'녹음 없음'));
 if(interactive){
  const controls=bar();
  if(a.recorded){
   const star=action('☆ My Best Answers',async b=>{
    const selected=b.getAttribute('aria-pressed')!=='true';
    const current=await ports.update({action:'star',attempt:r.attempt,position:i,selected});
    mark(current);ports.onStar?.(current);
   });
   const mark=state=>{
    const selected=state.stars.some(x=>x.attempt===r.attempt&&x.position===i);
    star.textContent=(selected?'★ ':'☆ ')+'My Best Answers';
    star.setAttribute('aria-pressed',String(selected));star.disabled=false;
   };
   star.disabled=true;ports.state().then(mark).catch(()=>{star.textContent='북마크 조회 실패';});controls.append(star);
  }
  if(task.id)controls.append(action('Try Again',()=>ports.retry(r,i,a)));
  card.append(controls);
 }
 for(const [title,value,tools,kind] of [['Your Answer',a.transcript,true],['After Edit',a.corrected,true],['Suggested Answer'+(r.goal?' · '+r.goal:''),a.suggested,true],['Learning Points',a.feedback,false,'writing'],['발음 피드백',a.pronunciation,false,'pronunciation']]){
  if(!value)continue;
  const feedback=ports.feedback||(typeof window.studioFeedbackList==='function'?(text,kind)=>window.studioFeedbackList(text,{kind,separator:/\n+/}):null);
  const heading=el('h5',title),source=kind&&feedback?feedback(value,kind):el('p',value);
  if(kind==='writing'&&feedback)card.append(source);else card.append(heading,source);
  if(tools&&interactive)ports.passage(heading,source,{origin:notebook?.origin});
  if(kind&&notebook)card.append(notebook.selection([source]));
 }
 card.addEventListener('play',event=>{if(!event.target.closest('.source-study-tools'))ports.stop?.()},true);
 card.ontoggle=()=>{if(!card.open){for(const audio of card.querySelectorAll('audio'))audio.pause();ports.stop?.(card);}};
 return card;
}
export function archiveList(host,history,ports,stars=null){
 const list=el('div','','sr-answers');host.replaceChildren(list);
 if(stars===null&&history.length)list.append(plot(history[0].exam,history,r=>open(r)));
 const records=new Map();
 function open(r){
  const row=records.get(r.attempt);
  if(row){row.open=true;row.scrollIntoView({block:'nearest'});}
 }
 for(const r of history){
  const chosen=stars?.filter(x=>x.attempt===r.attempt);
  if(stars&&!chosen.length)continue;
  const row=box(dateLabel(r)+' · '+(r.mode==='exam'?'실전':'연습')+' · '+(r.band||'목표 '+(r.goal||'미정')));
  records.set(r.attempt,row);
  const stage=el('div');row.append(stage);list.append(row);
  let version=0;
  row.ontoggle=async()=>{
   const token=++version;stage.replaceChildren();
   if(!row.open){ports.stop?.();return;}
   if(!r.archived){stage.append(note('요약만 저장된 기록입니다.'));return;}
   stage.append(note('불러오는 중…'));
   try{
    const detail=await ports.detail(r);
    if(!ports.valid()||!stage.isConnected||token!==version)return;
    stage.replaceChildren();
    const cards=host=>detail.answers.forEach((a,i)=>{
     if(!chosen||chosen.some(x=>x.position===i))host.append(reviewCard(r,i,a,ports,!host.childElementCount));
    });
    if(chosen||r.mode!=='exam')cards(stage);
    else reportWithAnswers(stage,r,detail,ports,history,cards);
   }catch{stage.replaceChildren(note('답변을 불러올 수 없습니다. 다시 열어 주세요.'));}
  };
 }
 if(!records.size)list.append(note(stars?'저장된 답변에서 ☆를 누르면 여기에 모입니다.':'결과를 저장하면 여기에 표시됩니다.'));
}
