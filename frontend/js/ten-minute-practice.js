// 오늘의 10분: one gentle path through reviews the member already has.
// It opens in place on My Learning. Schedules, homework, recording and garden
// growth stay with their existing owners; only the day's closing
// (which steps were done, and whether all were) is saved here.
(function(){
 const host=document.getElementById('tenMinutes');
 if(!host)return;
 const wordLimit=3,mistakeLimit=2;
 let owner='',running=false,run=0,plan=[],index=0,today=null,garden=null,spoken='',done=[],closing=false,moment=0;
 const growth=text=>{document.getElementById('gardenGrowthNote').textContent=text};
 const plain=text=>String(text).normalize('NFKC').toLowerCase().replace(/[’‘]/g,"'").replace(/[^\p{L}\p{N}' ]+/gu,' ').replace(/\s+/g,' ').trim();
 function reset(){if(owner!==qaIdentity())growth('');run++;owner='';running=closing=false;plan=[];done=[];index=0;today=null;garden=null;spoken='';host.replaceChildren();host.hidden=true}
 // A refresh of the same member's overview never interrupts a practice in progress.
 function clear(){if(owner!==qaIdentity())reset();else if(!running&&!closing)host.hidden=true}
 const stepName=(kind,count)=>({words:'표현 '+count+'개 떠올리기',homework:'숙제',mistakes:'문장 고쳐 쓰기',speak:'배운 표현으로 말하기'})[kind];
 function steps(d){
  const list=[],words=Number(d.insights?.vocab_due)||0,homework=d.homework?.text?.trim()&&!d.homework.completed;
  if(words)list.push({kind:'words',name:stepName('words',Math.min(words,wordLimit)),minutes:3});
  if(homework)list.push({kind:'homework',name:stepName('homework'),minutes:4});
  else if(d.mistakes_due)list.push({kind:'mistakes',name:stepName('mistakes'),minutes:4});
  if(words||d.mistakes_due&&!homework)list.push({kind:'speak',name:stepName('speak'),minutes:3});
  return list;
 }
 // The highlighter color tells the day apart: green to do, sky blue done, ivory to rest.
 const title=(text,color,style='')=>{const h=make('h3',style);h.append(make('span','title-mark title-mark--'+color,text));return h};
 function paint(d){
  if(running&&owner===qaIdentity()){
   today=d;host.hidden=false;
   if(plan[index]?.kind==='homework'&&d.homework?.completed&&host.querySelector('[data-ten-homework]'))void finish();
   return;
  }
  const settled=closing&&owner===qaIdentity();
  reset();
  if(!canUseVocabulary()||!studioLearningInteractive())return;
  owner=qaIdentity();today=d;plan=steps(d);
  if(d.ten_minutes){paintDone(d.ten_minutes,plan.length>0,settled);return}
  if(!plan.length){
   // Reviews done today finish the day wherever they were done. A day with none is for resting.
   if(d.reviewed_today)paintDone({finished:true,steps:[]},false,false,'오늘 복습할 건 다 했어요');
   else{
    if(!d.vocabulary&&!d.mistake_progress?.waiting&&!d.mistake_progress?.completed)paintStart(d);
    if(host.hidden)paintRest();
   }
   return;
  }
  const list=make('ul','ten-steps');
  for(const step of plan){
   const row=make('li');row.append(make('span','',step.name),make('span','ten-minutes',step.minutes+'분'));list.append(row);
  }
  host.append(title('오늘의 10분','green'),make('p','ten-hint','마음이 갈 때, 하나만 해도 좋아요'),list,button('10분 공부하기','secondary ten-start',()=>void start()));
  host.hidden=false;
 }
 // The day is closed: the card keeps its place until tomorrow. Stopping early is enough too,
 // so it never shows what was left undone.
 function paintDone(record,more,focus,hint='오늘의 10분을 다 했어요'){
  const list=make('ul','ten-steps'),heading=title(record.finished?'Finished!':'오늘은 여기까지, 충분해요','sky','ten-finish');
  heading.tabIndex=-1;if(record.finished)heading.lang='en';
  for(const {kind,count} of record.steps){
   const row=make('li'),check=make('span','ten-check','✓');check.setAttribute('role','img');check.setAttribute('aria-label','완료');
   row.append(make('span','',stepName(kind,count)),check);list.append(row);
  }
  host.replaceChildren(heading,...(record.finished?[make('p','ten-hint',hint)]:[]),...(record.steps.length?[list]:[]));
  if(more)host.append(actions(button('조금 더 하기','link',()=>void start())));
  host.hidden=false;
  if(focus&&(document.activeElement===document.body||host.contains(document.activeElement)))heading.focus({preventScroll:true});
 }
 function paintRest(){
  host.append(title('오늘은 쉬어 가는 날','ivory'),make('p','ten-hint','복습할 게 없어요. 편히 쉬어 가세요'));
  host.hidden=false;
 }
 // Before the first lesson note there is nothing to review yet. Offer two small starts instead.
 // The card above already books a lesson.
 function paintStart(d){
  const total=d.progress_periods?.all;
  if(!total||d.recent_note||total.lessons)return;
  const rows=[
   ['영어로 한 문장 써 보기',!!(d.recent_journal||d.journal_status),'써 보기',()=>view('studentJournalPage',false,{journalPane:'new'})],
   ['오늘의 표현 들어 보기',!!total.listen,'들어 보기',()=>view('dailyBeatitudes')]];
  if(rows.every(row=>row[1]))return;
  const list=make('ul','ten-steps start-steps');
  for(const [name,done,action,open] of rows){
   const row=make('li');
   row.append(make('span','',name),done?make('span','start-done','했어요 ✓'):button(action,'secondary',()=>{if(owner===qaIdentity())open()}));
   list.append(row);
  }
  host.append(title('처음이라면 하나씩','green'),make('p','ten-hint','순서 없이, 편한 것부터 해 보세요'),list);
  host.hidden=false;
 }
 const valid=id=>id===run&&running&&owner===qaIdentity()&&host.isConnected;
 function reveal(){
  host.scrollIntoView({block:'start',behavior:matchMedia('(prefers-reduced-motion:reduce)').matches?'auto':'smooth'});
  host.querySelector('h3')?.focus({preventScroll:true});
 }
 async function start(){
  if(owner!==qaIdentity()||!plan.length)return;
  if(running){reveal();return}
  running=true;index=0;spoken='';done=[];garden=null;const id=++run;
  void learningApi('garden').then(d=>{if(valid(id)&&!garden)garden=d}).catch(()=>{});
  await open();
  if(valid(id))reveal();
 }
 function stop(){
  if(owner!==qaIdentity())return;
  running=false;run++;host.replaceChildren();void refreshLearningOverview();
 }
 // One screen at a time. Leaving is always the first control.
 function screen(title,...content){
  moment++;
  const step=plan[index],bar=make('div','ten-bar'),heading=make('h3','',title);
  heading.tabIndex=-1;growth('');
  bar.append(button('나중에 하기','link',stop),make('span','tiny',step.name+' · '+(index+1)+'/'+plan.length));
  host.replaceChildren(bar,heading,...content);
  heading.focus({preventScroll:true});
 }
 const actions=(...items)=>{const row=make('div','ten-actions');row.append(...items);return row};
 async function open(){
  const step=plan[index],id=run;
  if(!step){leave();return}
  try{
   if(step.kind==='words'){
    screen('불러오는 중…');
    const data=await api('learning/vocab-review');if(!valid(id))return;
    await words(data.items.filter(r=>r.due&&r.expression).slice(0,wordLimit),id);
   }else if(step.kind==='mistakes'){
    screen('불러오는 중…');
    const data=await api('learning/mistakes');if(!valid(id))return;
    await mistakes(data.items.filter(r=>!r.mastered&&r.next_review<=data.today&&r.after&&r.before.length<=300&&r.after.length<=300).slice(0,mistakeLimit),id);
   }else if(step.kind==='homework')homework();
   else speak();
  }catch(e){if(valid(id))screen('잠시 후 다시 열어 주세요.',make('p','',e.message),actions(button('닫기','secondary',stop)))}
 }
 // Remembered or not is the member's own judgment, saved to the existing schedule.
 function rate(id,save,next){
  const status=make('p','tiny');status.setAttribute('role','status');
  let busy=false;
  const send=(label,remembered,style)=>button(label,style,async()=>{
   if(busy||!valid(id))return;busy=true;
   try{await save(remembered);if(valid(id))next()}
   catch(e){if(valid(id)){status.textContent=e.message;if(e.httpStatus===409||e.httpStatus===404)next()}}
   finally{busy=false}
  });
  return [actions(send('아직 어려워요',false,'secondary'),send('기억났어요',true,'secondary')),status];
 }
 async function words(rows,id){
  if(!rows.length){skip();return}
  let at=0;
  function show(){
   const r=rows[at];
   if(!r){void finish(rows.length);return}
   spoken||=r.expression;
   const card=make('div','ten-card'),meaning=r.meaning?.trim();
   card.append(make('p','ten-prompt',meaning||r.expression));
   const answer=make('div','ten-answer');answer.append(make('p','','먼저 소리 내어 말해 보세요'));card.append(answer);
   const bottom=make('div');
   bottom.append(actions(button('정답 보기','secondary',()=>{
    answer.classList.add('ten-shown');
    answer.replaceChildren(make('p','ten-expression',meaning?r.expression:'단어장에 뜻을 아직 저장하지 않았어요.'));
    bottom.replaceChildren(...rate(id,remembered=>api('learning/vocab-review',{id:r.id,stage:r.stage,remembered}),()=>{at++;show()}));
    answer.tabIndex=-1;answer.focus({preventScroll:true});
   })));
   screen(meaning?'영어로 뭐라고 했죠?':'무슨 뜻이었죠?',make('p','tiny ten-count',(at+1)+' / '+rows.length),card,bottom);
  }
  show();
 }
 async function mistakes(rows,id){
  if(!rows.length){skip();return}
  let at=0;
  function show(){
   const r=rows[at];
   if(!r){void finish(rows.length);return}
   spoken||=r.after;
   const save=remembered=>api('learning/mistakes',{action:'review',id:r.id,remembered});
   const card=make('div','ten-card');card.append(make('p','ten-expression',r.before));
   const field=make('label','ten-field','다시 써 보면?'),input=make('textarea');
   input.rows=2;input.maxLength=1000;input.autocapitalize='off';field.append(input);
   const note=make('p','ten-note');note.setAttribute('role','status');
   const bottom=make('div');
   const done=(text,...next)=>{
    input.readOnly=true;note.replaceChildren(make('span','',text),make('span','ten-expression',r.after));
    bottom.replaceChildren(...next);bottom.querySelector('button').focus({preventScroll:true});
   };
   const check=button('확인하기','secondary',()=>{
    if(!input.value.trim()){input.focus();return}
    if(plain(input.value)===plain(r.after)){
     const [row,status]=rate(id,save,()=>{at++;show()});row.firstChild.remove();row.firstChild.textContent='다음';
     done('스스로 고쳤어요. 멋져요.',row,status);
    }else note.textContent=r.explanation?.trim()||'조금 달라요. 다른 표현도 괜찮으니 정답과 견주어 보세요.';
   });
   const answer=button('정답 보기','link',()=>done('저장해 둔 문장이에요.',...rate(id,save,()=>{at++;show()})));
   bottom.append(actions(answer,check));
   screen('이 문장을 다시 볼까요?',make('p','tiny ten-count',(at+1)+' / '+rows.length),card,field,note,bottom);
  }
  show();
 }
 function homework(){
  const h=today.homework,card=make('div','ten-card');
  card.dataset.tenHomework='';card.append(make('p','ten-homework',h.text));
  screen('지난 수업 숙제예요',card,actions(
   button(index+1<plan.length?'다음에 할게요':'닫기','link',()=>{index+1<plan.length?next():leave()}),
   button('숙제하기','secondary',()=>showLessonNote(h.booking,h.date,{noteId:h.note_id,homework:true}))));
 }
 function speak(){
  if(!spoken){skip();return}
  const card=make('div','ten-card'),expression=make('p','ten-expression',spoken);
  card.append(expression);
  const practice=notebookPractice('말하기',expression);
  screen('소리 내어 말해 볼까요?',make('p','ten-hint','듣고 따라 말한 뒤, 내 이야기로 한 문장 만들어 보세요.'),card,practice,
   actions(button('다 했어요','secondary',()=>void finish())));
  practice.querySelector('.study-shadow-toggle')?.click();
 }
 function next(){index++;void open()}
 // A step with nothing left to show drops out instead of counting as done.
 function skip(){plan.splice(index,1);void open()}
 const leave=()=>done.length?void conclude(done.length===plan.length):stop();
 async function finish(count=1){
  if(closing||!running||owner!==qaIdentity())return;
  done.push({kind:plan[index].kind,count});
  if(index+1>=plan.length){void conclude(done.length===plan.length);void grew();return}
  screen('잘하셨어요',make('p','ten-hint','오늘은 여기까지여도 충분해요.'),
   actions(button('오늘은 여기까지 할게요','link',()=>void conclude(false)),button('조금 더 하기','secondary',next)));
  await grew();
 }
 // The garden itself shows its growth, and only when the member's real garden grew.
 async function grew(){
  const who=owner,at=moment,before=garden;
  try{
   const d=await learningApi('garden');
   if(who!==qaIdentity()||who!==owner)return;
   garden=d;paintGarden(d);
   if(at===moment&&before&&(d.growth_points>before.growth_points||d.master_count>before.master_count))growth('Greenhouse가 조금 자랐어요');
  }catch{}
 }
 // Close the day in place. The card shows it at once and the overview follows.
 async function conclude(finished){
  if(closing||owner!==qaIdentity())return;
  closing=true;
  const id=run;let record={finished,steps:done},failed='';
  try{record=(await api('learning/ten-minutes',{steps:done,finished})).ten_minutes}catch(e){failed=e.message}
  if(!valid(id))return;
  running=false;run++;
  paintDone(record,false,true);
  if(failed){
   closing=false;
   const status=make('p','tiny','완료 기록을 저장하지 못했어요. '+failed);status.setAttribute('role','status');host.append(status);
  }else await refreshLearningOverview();
 }
 window.StudioTenMinutes=Object.freeze({paint,clear,start,available:()=>owner===qaIdentity()&&!host.hidden&&!today?.ten_minutes&&plan.length>0});
})();
