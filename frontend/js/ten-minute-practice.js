// 오늘의 10분: one gentle path through reviews the member already has.
// It opens in place on My Learning. Schedules, homework, recording and garden
// growth stay with their existing owners; nothing here is saved separately.
(function(){
 const host=document.getElementById('tenMinutes');
 if(!host)return;
 const wordLimit=3,mistakeLimit=2;
 let owner='',running=false,run=0,plan=[],index=0,today=null,garden=null,spoken='';
 const plain=text=>String(text).normalize('NFKC').toLowerCase().replace(/[’‘]/g,"'").replace(/[^\p{L}\p{N}' ]+/gu,' ').replace(/\s+/g,' ').trim();
 function reset(){run++;owner='';running=false;plan=[];index=0;today=null;garden=null;spoken='';host.replaceChildren();host.hidden=true}
 // A refresh of the same member's overview never interrupts a practice in progress.
 function clear(){if(owner!==qaIdentity())reset();else if(!running)host.hidden=true}
 function steps(d){
  const list=[],words=Number(d.insights?.vocab_due)||0,homework=d.homework?.text?.trim()&&!d.homework.completed;
  if(words)list.push({kind:'words',name:'표현 '+Math.min(words,wordLimit)+'개 떠올리기',minutes:3});
  if(homework)list.push({kind:'homework',name:'숙제',minutes:4});
  else if(d.mistakes_due)list.push({kind:'mistakes',name:'문장 고쳐 쓰기',minutes:4});
  if(words||d.mistakes_due&&!homework)list.push({kind:'speak',name:'배운 표현으로 말하기',minutes:3});
  return list;
 }
 function paint(d){
  if(running&&owner===qaIdentity()){
   today=d;host.hidden=false;
   if(plan[index]?.kind==='homework'&&d.homework?.completed&&host.querySelector('[data-ten-homework]'))void finish();
   return;
  }
  reset();
  if(!canUseVocabulary()||!studioLearningInteractive())return;
  owner=qaIdentity();today=d;plan=steps(d);
  if(!plan.length){paintStart(d);return}
  const list=make('ul','ten-steps');
  for(const step of plan){
   const row=make('li');row.append(make('span','',step.name),make('span','ten-minutes',step.minutes+'분'));list.append(row);
  }
  host.append(make('h3','','오늘의 10분'),make('p','ten-hint','마음이 갈 때, 하나만 해도 좋아요'),list,button('10분 공부하기','secondary ten-start',()=>void start()));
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
  host.append(make('h3','','처음이라면 하나씩'),make('p','ten-hint','순서 없이, 편한 것부터 해 보세요'),list);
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
  running=true;index=0;spoken='';garden=null;const id=++run;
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
  const step=plan[index],bar=make('div','ten-bar'),heading=make('h3','',title);
  heading.tabIndex=-1;
  bar.append(button('나중에 하기','link',stop),make('span','tiny',step.name+' · '+(index+1)+'/'+plan.length));
  host.replaceChildren(bar,heading,...content);
  heading.focus({preventScroll:true});
 }
 const actions=(...items)=>{const row=make('div','ten-actions');row.append(...items);return row};
 async function open(){
  const step=plan[index],id=run;
  if(!step){stop();return}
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
  let at=0;
  function show(){
   const r=rows[at];
   if(!r){void finish();return}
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
  let at=0;
  function show(){
   const r=rows[at];
   if(!r){void finish();return}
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
   button(index+1<plan.length?'다음에 할게요':'닫기','link',()=>{index+1<plan.length?next():stop()}),
   button('숙제하기','secondary',()=>showLessonNote(h.booking,h.date,{noteId:h.note_id,homework:true}))));
 }
 function speak(){
  if(!spoken){stop();return}
  const card=make('div','ten-card'),expression=make('p','ten-expression',spoken);
  card.append(expression);
  const practice=notebookPractice('말하기',expression);
  screen('소리 내어 말해 볼까요?',make('p','ten-hint','듣고 따라 말한 뒤, 내 이야기로 한 문장 만들어 보세요.'),card,practice,
   actions(button('다 했어요','secondary',()=>void finish())));
  practice.querySelector('.study-shadow-toggle')?.click();
 }
 function next(){index++;void open()}
 // Growth is shown only when the member's real garden grew.
 async function finish(){
  const id=run,last=index+1>=plan.length,picture=make('div','ten-garden'),line=make('p','ten-hint',last?'오늘도 함께해 주셔서 고마워요.':'오늘은 여기까지여도 충분해요.');
  screen('잘하셨어요',picture,line,last?actions(button('닫기','secondary',stop))
   :actions(button('오늘은 여기까지 할게요','link',stop),button('조금 더 하기','secondary',next)));
  try{
   const before=garden,d=await learningApi('garden');
   if(!valid(id))return;
   garden=d;paintGarden(d);
   if(!picture.isConnected)return;
   gardenView(d,owner,'tenMinutes').show(picture,'tenGardenMeaning');
   if(before&&(d.growth_points>before.growth_points||d.master_count>before.master_count))host.querySelector('h3').textContent='정원이 조금 자랐어요';
  }catch{}
 }
 window.StudioTenMinutes=Object.freeze({paint,clear,start,available:()=>owner===qaIdentity()&&!host.hidden&&plan.length>0});
})();
