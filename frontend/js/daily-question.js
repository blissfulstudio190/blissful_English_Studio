// 오늘의 질문 on My Learning: one tap or one line, then everyone's answers. It never counts who has not answered.
window.studioDailyQuestion=(()=>{
 'use strict';
 const rpc=(action,extra={})=>studioJsonRequest('daily-question',{action,...extra},undefined,{noStore:true});
 const member=()=>qaIdentity().startsWith('student:')&&!student?.guest_trial&&!local&&!config.review&&!window.studioStudentPreview;
 const host=document.getElementById('dailyQuestion');
 let owner='',day='',run=0,latest=null;
 function answersList(d,send,note){
  const list=make('div','daily-answers');
  for(const a of d.answers){
   const row=make('div','daily-answer'),copy=make('div'),actions=make('div','daily-answer-actions'),text=make('p','',a.text);text.lang='en';
   copy.append(make('small','',a.name+(a.mine?' (나)':'')+(note?.(a)||'')+(a.teacher_liked&&!a.studio?' · 스튜디오 ♥':'')),text);
   const like=button((a.liked?'♥ ':'♡ ')+(a.hearts||''),'daily-heart',()=>void send('heart',{id:a.id,liked:!a.liked}));
   like.setAttribute('aria-pressed',String(a.liked));like.setAttribute('aria-label',(a.liked?'좋아요 취소':'좋아요')+' · '+a.name+' · '+a.hearts);
   actions.append(like);
   if(a.mine||qaIdentity()==='teacher'){const b=button('','daily-erase',()=>{if(confirm('이 답을 지울까요?'))void send('erase',{id:a.id})});b.append(teacherActionIcon('trash'));b.setAttribute('aria-label',a.name+' 답 삭제');actions.append(b)}
   else if(!a.studio)actions.append(button('신고','link garden-comment-report',()=>studioFriends.reportForm(row,reason=>rpc('report',{id:a.id,reason}))));
   row.append(copy,actions);list.append(row)
  }
  return list
 }
 function choices(d,pick){
  const row=make('div','daily-picks'),total=d.counts?Math.max(1,d.counts.reduce((a,b)=>a+b,0)):1;row.setAttribute('role','group');row.setAttribute('aria-label','보기');
  d.choices.forEach(([emoji,text],n)=>{
   const b=button('','daily-pick'+(d.choice===n?' mine':''),()=>pick?.(n)),words=make('span','',text);words.lang='en';b.append(make('i','',emoji),words);
   if(d.counts){b.append(make('b','',d.counts[n]+'명'));b.style.setProperty('--w',d.counts[n]/total*100+'%')}
   b.disabled=!pick;row.append(b)
  });return row
 }
 function goalLine(d){
  const box=make('div','daily-goal'),met=d.total>=d.goal,bar=make('div','daily-bar'),fill=make('i');fill.style.width=Math.min(100,d.total/d.goal*100)+'%';
  bar.setAttribute('role','progressbar');bar.setAttribute('aria-label','이번 주 함께 모은 답');bar.setAttribute('aria-valuemin','0');bar.setAttribute('aria-valuemax',String(d.goal));bar.setAttribute('aria-valuenow',String(Math.min(d.goal,d.total)));bar.append(fill);
  box.append(make('small','',met?(d.party?'함께 모았어요! Greenhouse에 나비가 찾아왔어요.':'이번 주 목표를 함께 채웠어요. 한 번 답하면 내 Greenhouse에도 나비가 와요.'):'이번 주 함께 모은 답 '+d.total+' / '+d.goal+' · 다 모이면 나비가 와요'),bar);
  return box
 }
 function paint(d,open=false){
  latest=d;const identity=qaIdentity(),current=()=>host.isConnected&&identity===qaIdentity();
  const said=make('p','tiny');said.setAttribute('role','status');
  const send=async(action,extra)=>{
   for(const b of host.querySelectorAll('button'))b.disabled=true;setStudioNotice(said);
   try{
    const next=await rpc(action,extra);if(!current())return;
    paint(next,true);
    if(action==='answer'){void refreshGarden();const note=host.querySelector('[role=status]');setStudioNotice(note,'고마워요! 내 Greenhouse에 물을 줬어요.','success');host.querySelector('h3').focus({preventScroll:true})}
   }catch(e){if(current()){for(const b of host.querySelectorAll('button'))b.disabled=false;setStudioNotice(said,e.message,'error')}}
  };
  const title=make('h3','',d.q);title.lang='en';title.tabIndex=-1;
  const head=make('div','daily-head');head.append(make('small','','오늘의 질문'),title,...(d.ko?[make('small','',d.ko)]:[]));
  if(!d.answered){
   const form=make('form','daily-line'),text=make('input'),who=make('select'),go=submitButton('답하기','primary'),more=make('details','daily-write');
   text.maxLength=200;text.lang='en';text.autocomplete='off';text.setAttribute('aria-label','한 줄로 답하기');text.placeholder=d.starter||'One line in English';
   for(const [value,label] of [['teacher','스튜디오에만'],['members','회원에게 보이기'],['hidden','이름 숨기고 회원에게']])who.add(new Option(label,value));who.setAttribute('aria-label','누가 볼까요');
   form.append(text,go,who);more.append(make('summary','','한 줄로 답하기'),form);
   more.ontoggle=()=>{if(more.open){if(!text.value)text.value=d.starter;text.focus()}};
   form.onsubmit=e=>{e.preventDefault();const value=text.value.trim();if(!value||value===d.starter.trim()){text.focus();return}void send('answer',{text:value,audience:who.value})};
   host.replaceChildren(head,choices(d,n=>void send('answer',{choice:n})),more,goalLine(d),said)
  }else{
   const more=make('details','daily-results'),mine=d.answers.find(a=>a.mine);
   more.append(make('summary','','모두의 답 보기'),choices(d),answersList(d,send,a=>a.mine?{teacher:' · 스튜디오에만',hidden:' · 이름 숨김'}[a.audience]||'':''));more.open=open;
   if(mine)more.append(button('내 답을 스토리에 올리기','link',()=>studioStories.share('answer')));
   host.replaceChildren(head,said,more,goalLine(d))
  }
  host.hidden=false
 }
 async function load(){
  if(!host)return;
  if(!member()){host.hidden=true;host.replaceChildren();owner='';return}
  const identity=qaIdentity(),today=seoulDayKey();
  if(owner===identity&&day===today&&latest)return;
  owner=identity;day=today;latest=null;host.hidden=true;host.replaceChildren();const id=++run;
  // Without it, My Learning is complete as it was.
  try{const d=await rpc('today');if(id===run&&identity===qaIdentity()&&host.isConnected)paint(d)}catch{if(id===run)owner=''}
 }
 function reveal(){
  view('myLessons');selectMyLessonTab('journey');
  void load().then(()=>{if(host.hidden)return;host.scrollIntoView({block:'center'});host.querySelector('h3')?.focus({preventScroll:true})})
 }
 function sync(){if(owner&&owner!==qaIdentity()){run++;owner='';latest=null;if(host){host.hidden=true;host.replaceChildren()}}}
 // The teacher answers first, sends hearts and edits the week, all in one place above the greenhouses.
 let panel;
 async function mountTeacher(board){
  panel?.remove();if(qaIdentity()!=='teacher'||local||config.review)return;
  const box=panel=make('details','daily-teacher'),body=make('div'),said=make('p','tiny');said.setAttribute('role','status');
  box.append(make('summary','','Question of the day'),body,said);board.prepend(box);
  const current=()=>box.isConnected&&qaIdentity()==='teacher';
  async function show(){
   setStudioNotice(said,'불러오는 중…');
   try{const [d,week]=await Promise.all([rpc('today'),rpc('week')]);if(!current())return;setStudioNotice(said);draw(d,week)}
   catch(e){if(current())setStudioNotice(said,e.message,'error')}
  }
  const send=async(action,extra)=>{setStudioNotice(said);try{await rpc(action,extra);if(current())await show()}catch(e){if(current())setStudioNotice(said,e.message,'error')}};
  function draw(d,week){
   const todayBox=make('section'),title=make('h3','',d.q),form=make('form','daily-line'),text=make('input'),go=submitButton('Answer','primary');
   title.lang='en';text.maxLength=200;text.lang='en';text.setAttribute('aria-label','My answer');text.placeholder=d.starter;form.append(text,go);
   form.onsubmit=e=>{e.preventDefault();if(text.value.trim())void send('answer',{text:text.value.trim()})};
   todayBox.append(title,choices({...d,choice:null}),...(d.answered?[]:[form]),answersList(d,send,a=>({teacher:' · 스튜디오에만',hidden:' · 이름 숨김'}[a.audience]||'')));
   const edit=make('form','daily-week'),fields=[];
   const cell=(value,max,label,lang)=>{const input=make('input');input.value=value;input.maxLength=max;input.setAttribute('aria-label',label);if(lang)input.lang=lang;return input};
   week.days.forEach((q,n)=>{
    const name=['Mon','Tue','Wed','Thu','Fri','Sat','Sun'][n],row=make('fieldset'),legend=make('legend','',name+' · '+q.answers);
    const f={q:cell(q.q,160,name+' question','en'),ko:cell(q.ko,160,name+' Korean','ko'),starter:cell(q.starter.trim(),60,name+' starter','en'),choices:q.choices.map(([e,t],i)=>[cell(e,12,name+' emoji '+(i+1)),cell(t,60,name+' choice '+(i+1),'en')])};
    row.disabled=!q.editable;row.append(legend,f.q,f.ko,f.starter,...f.choices.map(pair=>{const line=make('div','daily-choice');line.append(...pair);return line}));
    const read=()=>({day:q.day,q:f.q.value,ko:f.ko.value,starter:f.starter.value,choices:f.choices.map(([e,t])=>[e.value,t.value]).filter(([,t])=>t.trim())});
    fields.push({read,before:JSON.stringify(read()),editable:q.editable});edit.append(row)
   });
   const goal=cell(String(week.chosen),4,'Weekly goal');goal.type='number';goal.min='0';goal.max='1000';
   const line=make('label','daily-goal-edit');line.append(make('span','','Weekly goal (0 = auto, now '+week.goal+')'),goal);
   edit.append(line,make('p','tiny','This week: '+week.total+' / '+week.goal),submitButton('Save','primary'));
   edit.onsubmit=e=>{e.preventDefault();const days=fields.filter(f=>f.editable&&JSON.stringify(f.read())!==f.before).map(f=>f.read());void send('save',{days,goal:Math.trunc(Number(goal.value)||0)}).then(()=>{if(current()&&!said.textContent)studioToast('Saved')})};
   body.replaceChildren(todayBox,edit)
  }
  box.ontoggle=()=>{if(box.open&&!body.childElementCount)void show()}
 }
 return {load,reveal,sync,mountTeacher}
})();
