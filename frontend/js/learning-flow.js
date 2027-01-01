// What joins reading, the journal, review and the Greenhouse: the moment a plant grows, a journal begun from
// something read, saved words to try, the entries behind a grown plant, and one week looked back on.
window.StudioFlow=(()=>{
 'use strict';
 const member=()=>qaIdentity().startsWith('student:')&&!student?.guest_trial&&!local&&!config.review;
 const calm=()=>matchMedia('(prefers-reduced-motion:reduce)').matches;
 const dayName=day=>Number(day.slice(5,7))+'월 '+Number(day.slice(8,10))+'일';
 const ask=(part,query='')=>studioJsonRequest('learning/flow/'+part+query,undefined,undefined,{noStore:true});
 // The way to the flower in five stages, then to the next seed. A learning day grows a plant by 2.5 of its hundred steps.
 const stages=[['씨앗',0],['새싹',5],['잎',15],['꽃봉오리',35],['꽃',43]];
 function stage(points){
  const at=stages.findLastIndex(([,from])=>points>=from),next=stages[at+1]||['다음 씨앗',100];
  return {at,name:stages[at][0],next:next[0],to:next[1],days:Math.max(1,Math.ceil((next[1]-points)/2.5)),part:(points-stages[at][1])/(next[1]-stages[at][1])}
 }
 const wayTo=s=>s.next+'까지 돌보는 날 약 '+s.days+'일';
 // Right after a diary, reading or review: what the plant was given and what became of it. It never stands in the way.
 const gifts={sun:'햇빛을 받았어요',water:'물을 마셨어요',food:'흙이 부드러워졌어요'},grew=['','새싹이 돋았어요','잎이 자랐어요','꽃봉오리가 맺혔어요','꽃이 피었어요'];
 let shown=null;
 async function moment(gain,then=null){
  const given=(gain?.gifts||[]).filter(key=>gifts[key]);if(!given.length||!member())return;
  const identity=qaIdentity(),d=await refreshGarden()||await learningApi('garden').catch(()=>null);
  if(!d||identity!==qaIdentity())return;
  shown?.remove();
  const now=stage(d.growth_points),grown=Math.max(0,gain.grown||0),past=d.growth_points-grown;
  const title=!grown?given.map(key=>gifts[key]).join(' '):past<0?'다 자랐어요. 새 씨앗을 심었어요':stage(past).at<now.at?grew[now.at]:'오늘 자랐어요';
  const card=shown=make('div','grow-moment'),words=make('div','grow-moment-words'),picture=make('div','grow-moment-plant'),bar=make('div','garden-growth-bar'),fill=make('i');
  const g=StudioGardenArt.growth(d.level,d.growth_points,d.master_count,d.locked_level,identity,d.variety_order);
  picture.innerHTML=StudioGardenArt.plant(g.stage,g.n,g.cycle,identity,'moment',d.wilt,d.variety_order,true,d.look?.pot||greenhousePot,d.watered);
  picture.setAttribute('aria-hidden','true');for(const key of given)picture.append(make('i','grow-'+key));
  const said=make('div');said.setAttribute('role','status');
  words.append(said,bar);bar.append(fill);bar.setAttribute('aria-hidden','true');
  const share=(points,s)=>Math.round((points-stages[s.at][1])/(s.to-stages[s.at][1])*100)+'%',before=past>=0&&stage(past).at===now.at?share(past,now):'0%';
  fill.style.width=before;
  let timer=0;
  const leave=()=>{clearTimeout(timer);card.remove();if(shown===card)shown=null},wait=()=>{clearTimeout(timer);timer=setTimeout(leave,9000)};
  const open=button('내 정원 보기','link',()=>{leave();const modal=topModalDialog();modal?.close();studioFriends.openProfile()}),close=button('','grow-moment-close',leave);
  close.setAttribute('aria-label','닫기');close.append(teacherActionIcon('close'));const row=make('div','grow-moment-actions');row.append(open);if(then)row.append(button(then[0],'link',()=>{leave();then[1]()}));words.append(row);
  card.append(picture,words,close);card.dataset.gifts=given.join(' ');
  for(const type of ['pointerenter','focusin'])card.addEventListener(type,()=>clearTimeout(timer));
  for(const type of ['pointerleave','focusout'])card.addEventListener(type,wait);
  (topModalDialog()||document.body).append(card);wait();
  // The words arrive in a live region that is already on the page, so they are read out.
  requestAnimationFrame(()=>{
   said.append(make('strong','',title),make('span','',(grown?given.map(key=>gifts[key]).join(' · '):'오늘은 이미 자랐어요. 내일 또 자라요.')),make('small','',wayTo(now)));
   requestAnimationFrame(()=>{fill.style.width=share(d.growth_points,now)})
  })
 }
 // A journal begun from something read: its title and one sentence the reader picks.
 const hangul=/[가-힣]/;
 const sentences=text=>[...new Set((String(text||'').match(/[^.!?。\n]+(?:[.!?。]+["”’)]*|$)/g)||[]).map(line=>line.trim()).filter(line=>line.split(/\s+/).length>2&&line.length<=240&&/[a-z]/i.test(line)&&!hangul.test(line)))].slice(0,40);
 let begun=null;
 function begin(title,line){
  begun={identity:qaIdentity(),title:String(title||'').replace(/\s+/g,' ').trim().slice(0,200),text:line?'“'+line.replace(/^[“"']+|[”"']+$/g,'')+'”':''};
  for(let modal=topModalDialog();modal?.open;modal=topModalDialog()){modal.close();if(modal.open)break}
  view('studentJournalPage',false,{journalPane:'new'})
 }
 const starting=()=>!!begun;
 const takeStart=()=>{const start=begun;begun=null;return start?.identity===qaIdentity()?start:null};
 function writeFrom(title,text){
  const lines=sentences(text);if(!lines.length){begin(title,'');return}
  const dialog=make('dialog','studio-compact-dialog flow-dialog neighbor-surface'),head=make('div','flow-head'),name=make('h2','','어떤 문장으로 시작할까요?'),list=make('div','flow-lines');
  name.id='flowTitle';dialog.setAttribute('aria-labelledby',name.id);dialog.dataset.ownerView=currentStudioView;
  head.append(name,closer(dialog));
  list.append(...lines.map(line=>{const b=button(line,'flow-pick',()=>{dialog.close();begin(title,line)});b.lang='en';return b}));
  dialog.append(head,list,button('문장 없이 쓰기','secondary',()=>{dialog.close();begin(title,'')}));showTemporaryDialog(dialog)
 }
 const writes=()=>member()&&canUseVocabulary()&&!window.studioIndependentToofish;
 function writeButton(title,text){
  const b=button('이 글로 일기 쓰기','secondary flow-write',()=>writeFrom(title,typeof text==='function'?text():text));b.prepend(teacherActionIcon('edit'));return b
 }
 function closer(dialog){const b=button('','flow-close',()=>dialog.close());b.setAttribute('aria-label','닫기');b.append(teacherActionIcon('close'));return b}
 // Saved words to try in this entry. The server sends the forms each word may take and checks them again when it is saved.
 function words(read,alive){
  const root=make('div','flow-words'),row=make('div','flow-words-row'),meaning=make('p','flow-meaning');let items=[],from=0,open='';
  root.hidden=true;meaning.hidden=true;meaning.setAttribute('role','status');root.setAttribute('role','group');root.setAttribute('aria-label','오늘 써볼 표현');
  const head=make('div','flow-words-head');head.append(make('span','flow-words-title','오늘 써볼 표현'));root.append(head,row,meaning);
  const has=(text,forms)=>text.some((word,start)=>forms[0].includes(word)&&(()=>{
   let at=start;return forms.slice(1).every(wanted=>{const i=text.findIndex((other,index)=>index>at&&index<=at+4&&wanted.includes(other));at=i;return i>=0})
  })());
  const used=()=>{const text=read().toLowerCase().replace(/’/g,"'").match(/[a-z]+(?:'[a-z]+)?/g)||[];return items.filter(item=>has(text,item.forms)).map(item=>item.id)};
  function paint(){
   if(!items.length)return;
   const done=new Set(used()),kept=items.slice(from,from+3);
   for(const item of items)if(done.has(item.id)&&!kept.includes(item))kept.push(item);
   // The same chips stay in place while someone writes, so a tap never lands on another word.
   const key=kept.map(item=>item.id).join();
   if(row.dataset.key!==key){
    row.dataset.key=key;
    row.replaceChildren(...kept.map(item=>{
     const chip=button(item.expression,'flow-word',()=>{open=open===item.id?'':item.id;paint()});chip.dataset.word=item.id;chip.lang='en';
     chip.addEventListener('mousedown',event=>event.preventDefault());return chip
    }));
    if(items.length>3){const next=button('','flow-next',()=>{from=from+3<items.length?from+3:0;open='';paint()});next.setAttribute('aria-label','다른 표현 보기');next.title='다른 표현 보기';next.append(teacherActionIcon('refresh'));if(head.childElementCount<2)head.append(next)}
   }
   for(const chip of row.querySelectorAll('[data-word]')){
    const item=items.find(other=>other.id===chip.dataset.word),ok=done.has(item.id);
    chip.toggleAttribute('data-used',ok);chip.setAttribute('aria-expanded',String(open===item.id));chip.setAttribute('aria-label',item.expression+(ok?', 썼어요':', 뜻 보기'))
   }
   const item=items.find(other=>other.id===open);meaning.hidden=!item;meaning.textContent=item?item.meaning||'저장한 뜻이 아직 없어요.':''
  }
  if(member()&&canUseVocabulary())ask('words').then(d=>{if(alive()&&d.items?.length){items=d.items;root.hidden=false;paint()}}).catch(()=>{});
  return {root,paint,used:()=>items.length?used():[]}
 }
 function sheet(title){
  const dialog=make('dialog','studio-compact-dialog flow-dialog neighbor-surface'),head=make('div','flow-head'),name=make('h2','',title),body=make('div','flow-body');
  name.id='flowTitle';dialog.setAttribute('aria-labelledby',name.id);dialog.dataset.ownerView=currentStudioView;
  const wait=make('p','tiny','불러오는 중…');wait.setAttribute('role','status');body.append(wait);
  head.append(name,closer(dialog));dialog.append(head,body);showTemporaryDialog(dialog);
  const identity=qaIdentity();return {dialog,body,wait,alive:()=>dialog.open&&identity===qaIdentity()}
 }
 // A finished plant keeps the entries written while it grew. Only the garden's owner can open them.
 async function plant(cycle){
  if(!member())return;
  const {dialog,body,wait,alive}=sheet('이 꽃을 키우며 쓴 일기');
  try{
   const d=await ask('plant','?cycle='+cycle);if(!alive())return;
   body.replaceChildren(make('p','flow-when',dayName(d.from)+' – '+dayName(d.to)+(d.journals.length?' · 일기 '+d.journals.length+'편':'')));
   if(!d.journals.length)body.append(make('p','tiny','이 기간에 쓴 일기는 없어요. 읽기와 복습으로 키운 꽃이에요.'));
   const list=make('div','flow-lines');
   list.append(...d.journals.map(j=>{
    const row=button('','flow-pick flow-entry',()=>{dialog.close();view('studentJournalPage',false,{journalPane:'entry:'+j.entry_id})}),line=make('span','',j.title||j.line);
    line.lang=hangul.test(line.textContent)?'ko':'en';row.append(make('small','',dayName(j.day)),line);return row
   }));body.append(list)
  }catch(error){if(alive())setStudioNotice(wait,error.message,'error')}
 }
 // The week, on Sunday and the Monday after it.
 const weekOpen=()=>{const day=new Date(seoulDayKey()+'T00:00:00Z').getUTCDay();return member()&&(day===0||day===1)};
 const weekDates=d=>dayName(d.start)+' – '+dayName(d.end),weekPreview=()=>ask('week');
 function weekFigures(d){
  const row=make('div','flow-week-figures');
  for(const [count,unit,label] of [[d.days,'일','배운 날'],[d.journals,'편','일기'],[d.words,'개','새 표현']]){const box=make('div');box.append(make('strong','',count+unit),make('span','',label));row.append(box)}
  return row
 }
 async function week(){
  const {dialog,body,wait,alive}=sheet('이번 주 돌아보기');
  try{
   const [d,garden]=await Promise.all([ask('week'),refreshGarden()]);if(!alive())return;
   const card=make('div','flow-week-card'),picture=make('div','flow-week-plant');
   if(garden){const g=StudioGardenArt.growth(garden.level,garden.growth_points,garden.master_count,garden.locked_level,qaIdentity(),garden.variety_order);
    picture.innerHTML=StudioGardenArt.plant(g.stage,g.n,g.cycle,qaIdentity(),'week',garden.wilt,garden.variety_order,true,garden.look?.pot||greenhousePot,garden.watered);picture.setAttribute('aria-hidden','true')}
   card.append(make('p','flow-when',weekDates(d)),picture,weekFigures(d));
   if(d.expressions?.length){const line=make('p','flow-week-words',d.expressions.join(' · '));line.lang='en';card.append(line)}
   card.append(make('p','flow-week-said',!d.days?'쉬어 간 한 주였어요. 이번 주는 한 줄부터 시작해 볼까요?':d.grown?'한 주 동안 화분이 자랐어요.':'한 주 동안 화분을 잘 돌봤어요.'));
   const actions=make('div','board-actions');
   if(!d.days)actions.append(button('새 일기 쓰기','primary',()=>{dialog.close();view('studentJournalPage',false,{journalPane:'new'})}));
   else if(window.studioStories&&config.gardenBrowsing){
    actions.append(button('스토리에 올리기','primary',()=>{dialog.close();studioStories.share('week')}))
   }
   body.replaceChildren(card,actions)
  }catch(error){if(alive())setStudioNotice(wait,error.message,'error')}
 }
 const weekButton=()=>{const b=button('이번 주 돌아보기','secondary flow-week',()=>void week());b.prepend(teacherActionIcon('calendar'));return b};
 // My Progress carries the same button on those two days.
 function placeWeek(){
  const host=document.getElementById('myProgressOverview');host?.querySelector('.flow-week')?.remove();
  if(host&&weekOpen())host.querySelector('.progress-summary-head').after(weekButton())
 }
 // After watering someone: the first words of their newest shared entry, and a short hello that goes under it at once.
 const hellos=[['I enjoyed this line.','이 문장이 좋았어요'],['Thank you for sharing.','나눠 주셔서 고마워요'],['I want to read more!','더 읽고 싶어요'],['What a nice sentence.','문장이 참 좋아요'],['Have a good day!','좋은 하루 보내세요'],['Keep writing!','계속 써 주세요']];
 function hello(journal,read){
  const box=make('div','flow-hello'),line=button(journal.hook,'flow-hello-line',event=>{event?.stopPropagation?.();read()}),row=make('div','flow-hello-row'),said=make('p','tiny'),identity=qaIdentity();
  line.lang=hangul.test(journal.hook)?'ko':'en';line.setAttribute('aria-label',journal.hook+' 일기 읽기');said.setAttribute('role','status');
  const send=data=>studioJsonRequest('diary/community/comments',{post:journal.post,...data},undefined,{noStore:true});
  const first=(parseInt(journal.post.slice(0,4),16)+Number(seoulDayKey().slice(8)))%hellos.length,shown=()=>box.isConnected&&identity===qaIdentity();
  function offer(){
   setStudioNotice(said);
   row.replaceChildren(...[0,1,2].map(n=>{
    const [en,ko]=hellos[(first+n)%hellos.length],b=button('','flow-hello-choice',async event=>{
     event?.stopPropagation?.();for(const other of row.children)other.disabled=true;
     try{
      const d=await send({action:'add',text:en});if(!shown())return;
      const mine=d.comments.filter(item=>item.can_delete&&item.text===en&&!item.parent).sort((a,b)=>String(b.created).localeCompare(String(a.created)))[0];
      const note=make('span','','댓글을 남겼어요: '+en),undo=button('취소','link',async e=>{
       e?.stopPropagation?.();undo.disabled=true;
       try{await send({action:'delete',id:mine.id});if(shown())offer()}catch(error){if(shown()){undo.disabled=false;setStudioNotice(said,error.message,'error')}}
      });
      row.replaceChildren(note,...(mine?[undo]:[]));(mine?undo:line).focus({preventScroll:true})
     }catch(error){if(shown()){for(const other of row.children)other.disabled=false;setStudioNotice(said,error.message,'error')}}
    });
    const text=make('span','',en),small=make('small','',ko);text.lang='en';small.lang='ko';b.append(text,small);return b
   }))
  }
  offer();box.append(line,row,said);return box
 }
 return Object.freeze({stage,wayTo,moment,begin,writeFrom,writeButton,writes,starting,takeStart,words,plant,weekOpen,weekButton,weekDates,weekPreview,weekFigures,placeWeek,hello})
})();
