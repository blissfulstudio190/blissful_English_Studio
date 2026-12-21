// Date-based prompts are shared content. Never use a personal diary entry as a draft.
function studioDiaryTopics({allowed,pictureField,renderJournalPrompt}){
 const weekly='admin/diary/topics',daily='admin/diary/topic';
 const request=(path,data)=>studioJsonRequest(path,data,undefined,{noStore:true,failureMessage:'일기 주제를 확인하지 못했습니다.'});
 const offset=(day,n)=>new Date(Date.parse(day+'T00:00:00Z')+n*86400000).toISOString().slice(0,10);
 const monday=day=>offset(day,-((new Date(day+'T00:00:00Z').getUTCDay()+6)%7));
 const range=day=>day+' – '+offset(day,6);
 const stamp=({day,version})=>({day,version});
 const getWeek=day=>request(weekly+(day?'?day='+encodeURIComponent(day):''));
 const action=(text,fn,kind='secondary')=>button(text,kind,fn);
 const label=(text,field)=>{const el=make('label','topic-field',text);el.append(field);return el};
 const row=(...nodes)=>{const el=make('div','topic-actions');el.append(...nodes);return el};
 const icon=(name,kind,fn)=>{
  const el=action('',fn);
  el.title=name;el.setAttribute('aria-label',name);el.dataset.studyIcon=kind;
  return el;
 };
 const dateInput=(name,day)=>{
  const input=make('input');input.type='date';input.value=day;input.setAttribute('aria-label',name);
  return input;
 };
 const notice='지정일에 영어 주제, 한국어 설명, 영어 본문과 사진은 Favbread에서 비회원도 볼 수 있어요.';
 const reflectionNotice='묵상 제목, 인용문과 출처, 본문 번역, 추가 질문과 첫 문장 힌트는 로그인한 회원에게만 보여요.';
 const dialog=make('dialog','diary-compact-dialog');dialog.id='diaryTopicManager';dialog.setAttribute('aria-label','일기 주제 관리');
 const heading=make('h2','','일기 주제 관리'),panel=make('fieldset'),message=make('p','topic-status');
 const close=action('닫기',()=>{if(canLeave())dialog.close()});
 heading.tabIndex=-1;message.setAttribute('role','status');
 dialog.append(row(heading,close),message,panel);
 let data=null,epoch=0,dirty=false,posting=false;
 const selected=new Set();
 const valid=()=>dialog.open&&allowed();
 const canLeave=()=>!posting&&(!dirty||confirm('저장하지 않은 변경사항을 버릴까요?'));
 function reset(){
  epoch++;dirty=false;posting=false;data=null;selected.clear();
  panel.replaceChildren();panel.disabled=false;close.disabled=false;message.textContent='';dialog.removeAttribute('aria-busy');
 }
 function sync(){
  const permitted=allowed();
  if(!permitted&&dialog.open){dialog.close();reset()}
  return permitted;
 }
 dialog.addEventListener('cancel',event=>{if(!canLeave())event.preventDefault()});
 dialog.addEventListener('close',()=>{if(!dialog.open)reset()});
 window.addEventListener('beforeunload',event=>{
  if(valid()&&(dirty||posting)){event.preventDefault();event.returnValue=''}
 });
 function status(text='',error=false){
  message.textContent=text;message.classList.toggle('topic-error',error);
  if(error)message.scrollIntoView({block:'nearest'});
 }
 function page(...children){
  panel.replaceChildren(...children);status();heading.focus({preventScroll:true});dialog.scrollTop=0;
 }
 function busy(text,saving=false){
  posting=saving;close.disabled=saving;panel.disabled=true;
  dialog.setAttribute('aria-busy','true');status(text);return ++epoch;
 }
 function finish(token){
  if(token!==epoch)return;
  posting=false;close.disabled=false;panel.disabled=false;dialog.removeAttribute('aria-busy');
 }
 function current(token){return token===epoch&&valid()}
 async function load(start,editDay='',success=''){
  const token=busy('불러오는 중…');
  try{
   const fresh=await getWeek(start);
   if(!current(token))return;
   data=fresh;dirty=false;selected.clear();
   const item=data.items.find(item=>item.day===editDay);
   if(item)edit(item);else week();
   status(success);
  }catch(error){
   if(!current(token))return;
   if(!data)page(action('다시 시도',()=>load(start,editDay,success)));
   status([success,error.message].filter(Boolean).join(' '),true);
  }finally{finish(token)}
 }
 async function save(path,payload,success,{start=data.day,published=[]}={}){
  if(!valid()||panel.disabled)return;
  const token=busy(payload.action==='generate'?'7일치 초안 작성 중…':'저장 중…',true);
  try{
   await request(path,payload);
   if(!current(token))return;
   window.dispatchEvent(new CustomEvent('studio-topics-changed',{detail:{published}}));
   // A failed refresh after a completed write must not offer to repeat it.
   dirty=false;data=null;panel.replaceChildren();
   await load(start,'',success);
  }catch(error){
   if(!current(token))return;
   status(error.message,true);
   if(error.httpStatus===409&&!panel.querySelector('.topic-reload')){
    const reload=action('최신 내용 보기',()=>{if(canLeave())load(data.day)});
    reload.classList.add('topic-reload');panel.prepend(reload);
   }
  }finally{finish(token)}
 }
 function state(item){
  if(!item.topic)return item.draft?'초안':'미등록';
  const when=item.day>data.today?'게시 예약':item.day===data.today?'게시 중':'게시 완료';
  return item.draft?when+' · 초안':when;
 }
 function matchText(days){
  return days?.length?'같은 주제 · '+days.slice(0,3).join(', ')+(days.length>3?' 외 '+(days.length-3)+'건':''):'';
 }
 function week(){
  dirty=false;
  const start=data.day,list=make('div','topic-list'),drafts=data.items.filter(item=>item.draft);
  const selectedDrafts=()=>drafts.filter(item=>selected.has(item.day));
  const shift=n=>load(offset(start,n));
  const date=dateInput('주간 시작일',start);
  date.onchange=()=>{if(date.value)load(date.value);date.value=start};
  const nav=row(icon('이전 주','left',()=>shift(-7)),date,icon('다음 주','right',()=>shift(7)));
  nav.classList.add('topic-navigation');
  const dates=row(nav,make('span','topic-range',range(start)));
  if(monday(data.today)!==start)dates.append(action('이번 주',()=>load('')));
  const ai=action('AI 주제 7개 추천',generate),tools=row(ai);
  function compact(control,full,short){
   control.setAttribute('aria-label',full);
   control.replaceChildren(make('span','topic-long',full),make('span','topic-short',short));
  }
  compact(ai,'AI 주제 7개 추천','AI 추천');
  tools.classList.add('topic-tools');
  const batch=action('선택 검토',()=>review(selectedDrafts(),week),'primary');
  const all=action('전체 선택',()=>{
   if(selected.size===drafts.length)selected.clear();else drafts.forEach(item=>selected.add(item.day));
   for(const box of list.querySelectorAll('input[type=checkbox]'))box.checked=selected.has(box.value);
   updateBatch();
  });
  function updateBatch(){
   batch.disabled=!selected.size;
   compact(batch,selected.size?'선택 검토 ('+selected.size+')':'선택 검토',selected.size?'검토 ('+selected.size+')':'선택 검토');
   all.textContent=selected.size===drafts.length?'선택 해제':'전체 선택';
  }
  if(drafts.length)tools.append(all,batch);
  updateBatch();
  let dragging=null;
  for(const item of data.items){
   const root=make('div','topic-row'),day=item.day,entry=item.draft||item.topic;
   root.dataset.day=day;
   if(day===data.today)root.setAttribute('aria-current','date');
   const open=action('',()=>edit(item),'topic-open');
   const shortDay=day.slice(5).replace('-','.')+' '+'일월화수목금토'[new Date(day+'T00:00:00Z').getUTCDay()];
   const dateLabel=make('span','topic-day',shortDay);
   dateLabel.title=studentDateLabel(day);
   const name=make('span','topic-name',entry?.reflection?.title||entry?.topic||'+ 주제 추가');
   const badge=make('span','topic-state',state(item));
   badge.dataset.state=item.draft?'draft':!item.topic?'empty':day>data.today?'scheduled':'published';
   open.append(dateLabel,name,badge);
   if(item.duplicates?.length)open.append(make('span','topic-duplicate',matchText(item.duplicates)));
   root.append(open);list.append(root);
   if(!drafts.length)continue;
   if(item.draft){
    const mark=make('label','topic-check'),box=make('input');
    box.type='checkbox';box.value=day;box.checked=selected.has(day);
    box.setAttribute('aria-label',day+' 초안 선택');
    box.onchange=()=>{if(box.checked)selected.add(day);else selected.delete(day);updateBatch()};
    mark.append(box);root.prepend(mark);
    const move=icon(day+' 초안 날짜 이동','calendar',()=>moveForm(item));move.classList.add('topic-move');
    root.append(move);
    open.draggable=true;open.title='초안을 다른 날짜로 드래그하거나 날짜 이동을 눌러 주세요.';
    open.ondragstart=event=>{
     if(panel.disabled){event.preventDefault();return}
     dragging=item;event.dataTransfer.effectAllowed='move';event.dataTransfer.setData('text/plain',day);
    };
    open.ondragend=()=>{dragging=null;list.querySelector('.topic-target')?.classList.remove('topic-target')};
   }
   root.ondragover=event=>{
    if(!dragging||item===dragging||panel.disabled)return;
    event.preventDefault();event.dataTransfer.dropEffect='move';root.classList.add('topic-target');
   };
   root.ondragleave=event=>{if(!root.contains(event.relatedTarget))root.classList.remove('topic-target')};
   root.ondrop=event=>{
    event.preventDefault();root.classList.remove('topic-target');
    if(dragging&&dragging!==item)moveDraft(dragging,item);
    dragging=null;
   };
  }
  list.classList.toggle('topic-has-drafts',!!drafts.length);
  page(dates,list,tools);
 }
 function moveDraft(source,target){
  const note=target.draft?'두 날짜의 초안을 맞바꿀까요?':'초안을 이동할까요?';
  if(!confirm(source.day+' → '+target.day+'\n'+note+' 승인한 주제는 그대로 유지돼요.'))return;
  const start=data.items.includes(target)?data.day:monday(target.day);
  save(weekly,{action:'move',source:stamp(source),target:stamp(target)},'초안 날짜를 변경했어요.',{start});
 }
 function moveForm(source){
  const to=dateInput('이동할 날짜',source.day);
  const go=action('날짜 이동',async()=>{
   if(!to.value||to.value===source.day){status('다른 날짜를 선택해 주세요.',true);return}
   let target=data.items.find(item=>item.day===to.value);
   if(!target){
    const token=busy('이동할 날짜 확인 중…');
    try{
     target=await request(daily+'?day='+encodeURIComponent(to.value));
     if(!current(token))return;
     status();
    }catch(error){if(current(token))status(error.message,true);return}
    finally{finish(token)}
   }
   moveDraft(source,target);
  },'primary');
  page(make('h3','',source.day+' 초안'),make('p','',source.draft.topic),
       label('이동할 날짜',to),row(action('돌아가기',week),go));
 }
 function generate(){
  const first=dateInput('추천 시작일',data.day<data.today?data.today:data.day);
  first.min=data.today;first.max=offset(data.today,180);
  const help=make('p','topic-scope','기존 초안과 초안 사진은 새 추천으로 바뀌어요. 승인한 주제는 그대로 유지돼요.');
  const submit=action('7일치 생성',async()=>{
   if(!first.value||!first.reportValidity()){status('시작일을 확인해 주세요.',true);return}
   const start=first.value,token=busy('기존 초안 확인 중…');
   let days;
   try{
    days=start===data.day?data.items:(await getWeek(start)).items;
    if(!current(token))return;
    status();
   }catch(error){if(current(token))status(error.message,true);return}
   finally{finish(token)}
   const replace=days.filter(item=>item.draft).map(item=>item.day);
   if(replace.length&&!confirm(replace.join(', ')+'\n이 날짜의 초안과 초안 사진을 새 추천으로 바꿀까요?'))return;
   save(daily,{action:'generate',day:start,days:days.map(stamp)},'7일치 추천 초안을 검토해 주세요.',{start});
  },'primary');
  page(make('h3','','AI 주제 7개 추천'),label('추천 시작일',first),help,row(action('돌아가기',week),submit));
 }
 // A template only fills the current form. Approval still requires reviewing the chosen date.
 const joy={
  topic:'If you wrote a letter about today, what feeling would come through?',
  hint:'오늘 하루를 편지로 쓴다면, 어떤 마음이 묻어날까요?',
  example:'Paul was in chains when he wrote this letter. Yet the feeling that comes through is joy.',
  reflection:{
   title:'A Letter of Joy',
   quote:'Always be full of joy in the Lord. I say it again—rejoice!',
   reference:'Philippians 4:4 · NLT',
   quote_ko:'주님 안에서 언제나 기뻐하세요. 다시 말씀드려요. 기뻐하세요!',
   reading_ko:'바울은 쇠사슬에 묶인 채 이 편지를 썼어요. 그런데도 편지에는 기쁨이 묻어나요.',
   thought:'What’s one moment from today you’d like to talk to God about?',
   thought_ko:'오늘 하루 중 어떤 순간을 하나님께 들려드리고 싶나요?',
   starters:['Dear friend, today I felt','I can’t stop thinking about','God, I want to tell you about']
  }
 };
 function input(name,max,rows=2){
  const field=make('textarea');field.rows=rows;field.maxLength=max;field.setAttribute('aria-label',name);
  field.oninput=()=>{dirty=true};
  return field;
 }
 function reflectionFields(useTemplate){
  const mode=make('input'),toggle=make('label','topic-mode');
  mode.type='checkbox';toggle.append(mode,'묵상형 · Today’s Reflection');
  const template=action(joy.reflection.title+' 불러오기',useTemplate);
  const fields={
   title:input('묵상 제목',100,1),quote:input('인용문',500),reference:input('출처',120,1),
   quote_ko:input('인용문 번역',500),reading_ko:input('본문 번역',700,3),
   thought:input('추가 질문',300),thought_ko:input('추가 질문 번역',300)
  };
  const starters=[1,2,3].map(i=>input('첫 문장 힌트 '+i,160,1));
  const group=(...inputs)=>{
   const grid=make('div','topic-reflection-fields');
   for(const field of inputs)grid.append(label(field.getAttribute('aria-label'),field));
   return grid;
  };
  const optional=(name,...inputs)=>{
   const details=make('details','topic-options');
   details.append(make('summary','',name),group(...inputs));
   return details;
  };
  const heading=group(fields.title,fields.quote,fields.reference);
  const extras=group(fields.thought);
  const translations=optional('한국어 번역',fields.quote_ko,fields.reading_ko,fields.thought_ko);
  const hints=optional('첫 문장 힌트',...starters);
  extras.append(translations,hints);
  const populated=()=>[...Object.values(fields),...starters].some(field=>field.value.trim());
  function sync(){
   heading.hidden=extras.hidden=template.hidden=!mode.checked;
   fields.title.required=mode.checked;
  }
  mode.onchange=()=>{
   if(!mode.checked&&populated()&&!confirm('묵상형을 해제하면 다음 저장 시 묵상 추가 항목이 제외돼요. 해제할까요?')){
    mode.checked=true;return;
   }
   sync();dirty=true;
  };
  function fill(value){
   mode.checked=!!value;
   for(const [key,field] of Object.entries(fields))field.value=value?.[key]||'';
   starters.forEach((field,i)=>field.value=value?.starters?.[i]||'');
   translations.open=hints.open=false;
   sync();
  }
  function value(){
   if(!mode.checked)return null;
   const reflection={starters:starters.map(field=>field.value.trim()).filter(Boolean)};
   for(const [key,field] of Object.entries(fields))reflection[key]=field.value.trim();
   return reflection;
  }
  function validate(){
   if(mode.checked&&!fields.title.value.trim()){
    status('묵상 제목을 입력해 주세요.',true);fields.title.focus();return false;
   }
   return true;
  }
  return {controls:row(toggle,template),heading,extras,fill,value,validate,populated};
 }
 function edit(item){
  const {day,draft,topic}=item,entry=draft||topic;
  const form=make('div','topic-form'),date=dateInput('주제 날짜',day);
  const back=action('주간 목록',()=>{if(canLeave())week()});
  date.onchange=()=>{
   const next=date.value;date.value=day;
   if(!next||day===next||!canLeave())return;
   const target=data.items.find(item=>item.day===next);
   if(target)edit(target);else load(monday(next),next);
  };
  const prompt=input('영어 일기 주제',200),hint=input('한국어 주제 설명',300),example=input('영어 본문 또는 예문',500,3);
  const picture=pictureField(example,'',-1,()=>{dirty=true},()=>valid()&&form.isConnected&&!panel.disabled);
  const matches=make('p','topic-duplicate',matchText(item.duplicates));
  matches.setAttribute('role','status');
  let fromHistory=false,duplicateTimer=0;
  const reflection=reflectionFields(()=>{
   const existing=prompt.value||hint.value||picture.text||picture.hasImage||reflection.populated();
   if(existing&&!confirm('현재 입력한 글과 사진을 A Letter of Joy 예시로 바꿀까요?'))return;
   reuseText(joy);
  });
  function fill(value,reuse=false){
   fromHistory=reuse;
   prompt.value=value?.topic||'';hint.value=value?.hint||'';example.value=value?.example||'';
   picture.reset(value?.image_url,value?.image_position);
   reflection.fill(value?.reflection);
   dirty=reuse;
  }
  function reuseText(value){
   clearTimeout(duplicateTimer);fill(value,true);status();matches.textContent='';checkDuplicates();
  }
  fill(entry);
  async function checkDuplicates(){
   const text=prompt.value.trim();
   if(!valid()||!form.isConnected||!text)return;
   try{
    const result=await request(weekly,{action:'duplicates',day,topic:text});
    if(valid()&&form.isConnected&&text===prompt.value.trim())matches.textContent=matchText(result.duplicates);
   }catch{
    if(valid()&&form.isConnected&&text===prompt.value.trim())matches.textContent='중복 여부를 확인하지 못했어요.';
   }
  }
  prompt.addEventListener('input',()=>{
   matches.textContent='';clearTimeout(duplicateTimer);
   duplicateTimer=setTimeout(checkDuplicates,500);
  });
  const history=make('select');history.setAttribute('aria-label','이전 주제 불러오기');
  history.add(new Option('이전 주제 불러오기 (글만)',''));
  for(const t of data.history)if(t.day!==day)history.add(new Option(t.day+' · '+(t.reflection?.title||t.topic),t.day));
  history.hidden=history.options.length===1;
  history.onchange=()=>{
   const prior=data.history.find(t=>t.day===history.value);history.value='';
   if(!prior||!canLeave())return;
   reuseText(prior);prompt.focus();
  };
  function value(){
   return {topic:prompt.value.trim(),hint:hint.value.trim(),example:picture.text.trim(),
    reflection:reflection.value(),image:picture.value===undefined&&fromHistory?'':picture.value,
    image_position:picture.hasImage?picture.position:undefined};
  }
  function validate(){
   if(!reflection.validate())return false;
   if(!prompt.value.trim()){status('영어 주제를 입력해 주세요.',true);prompt.focus();return false}
   if(!picture.text.trim()||picture.text.trim().length>500){
    status('영어 본문이나 예문을 1~500자로 입력해 주세요.',true);example.focus();return false;
   }
   return true;
  }
  const saveDraft=action('초안 저장',()=>{
   if(validate())save(daily,{action:'save_draft',...stamp(item),...value()},'초안을 저장했어요.');
  });
  const preview=action('미리보기',async()=>{
   if(!validate())return;
   clearTimeout(duplicateTimer);
   const token=busy('주제 확인 중…');
   try{
    await checkDuplicates();
    if(!current(token))return;
    const fields=value();
    review([{...item,draft:{...fields,image_url:picture.source},match:matches.textContent}],
           ()=>page(form),{action:'approve',...stamp(item),...fields});
   }finally{finish(token)}
  },'primary');
  function remove(kind){
   if(!canLeave())return;
   const what=kind==='discard'?'초안을 삭제':'승인한 주제의 게시를 취소';
   if(confirm(day+' '+what+'할까요?'))save(daily,{action:kind,...stamp(item)},what+'했어요.',{published:kind==='delete'?[day]:[]});
  }
  const actions=row(saveDraft,preview);
  if(draft)actions.append(action('초안 삭제',()=>remove('discard'),'danger'));
  if(topic)actions.append(action('게시 취소',()=>remove('delete'),'danger'));
  form.append(row(back,date,make('span','topic-state',state(item))));
  if(draft&&topic)form.append(make('p','topic-scope','기존 승인 주제 · '+topic.topic));
  form.append(history,reflection.controls,reflection.heading,label('영어 주제',prompt),matches,label('한국어 설명 (선택)',hint),
              label('영어 본문 또는 예문',picture.root),reflection.extras,actions);
  page(form);
 }
 function review(items,back,payload){
  if(!items.length)return;
  const days=items.map(item=>item.day);
  const approve=action(payload?'승인 · 게시':days.length+'개 승인 · 게시',()=>{
   const body=payload||{action:'approve_many',days:items.map(stamp)};
   save(payload?daily:weekly,body,'승인했어요. 지정한 날짜에 표시돼요.',{published:days});
  },'primary');
  const previews=items.map(item=>{
   const section=make('section','topic-review'),box=make('details','card diary-topic-box');
   section.append(make('h3','',item.day+(item.day>data.today?' · 예약':' · 바로 게시')));
   if(item.topic)section.append(make('p','topic-duplicate','기존 승인 주제를 대체해요.'));
   const match=item.match??matchText(item.duplicates);
   if(match)section.append(make('p','topic-duplicate',match));
   box.open=true;renderJournalPrompt(box,item.draft);section.append(box);
   return section;
  });
  const scope=items.some(item=>item.draft.reflection)?notice+' '+reflectionNotice:notice;
  page(make('h3','','수강생 화면 미리보기'),make('p','topic-scope',scope),...previews,row(action('돌아가기',back),approve));
 }
 window.openDiaryTopics=day=>{
  if(!sync()||dialog.open)return;
  if(!dialog.isConnected){document.body.append(dialog);installStyles()}
  reset();dialog.showModal();
  const date=typeof day==='string'&&/^\d{4}-\d{2}-\d{2}$/.test(day)?day:'';
  return load(date?monday(date):'',date);
 };
 function installStyles(){
  const style=make('style');
  style.textContent=`
   #diaryTopicManager{width:min(760px,calc(100vw - 24px));padding:14px;overflow-wrap:anywhere;color:var(--studio-ui-ink);border:1px solid var(--studio-surface-border);border-radius:14px}
   #diaryTopicManager fieldset,#diaryTopicManager .topic-form{display:grid;grid-template-columns:minmax(0,1fr);gap:var(--studio-control-gap);min-width:0;padding:0;border:0;margin:8px 0 0}
   #diaryTopicManager .topic-form{margin:0}
   #diaryTopicManager .topic-actions{display:flex;align-items:center;flex-wrap:wrap;gap:var(--studio-control-gap)}
   #diaryTopicManager h2{font-size:1.25rem;margin:0 auto 0 0;outline:none}
   #diaryTopicManager .topic-navigation{display:grid;grid-template-columns:44px minmax(0,1fr) 44px;width:min(100%,270px)}
   #diaryTopicManager .topic-actions input[type=date]{width:10.5rem;min-width:0;margin:0}
   #diaryTopicManager .topic-actions .topic-navigation input[type=date]{width:100%}
   #diaryTopicManager .topic-actions button{width:auto;margin:0}
   #diaryTopicManager button[data-study-icon]:not([hidden]){inline-size:44px!important;min-inline-size:44px!important}
   #diaryTopicManager .topic-short{display:none}
   #diaryTopicManager .topic-tools span{font:inherit}
   #diaryTopicManager :is(button,h2,h3,.topic-day,.topic-state,.topic-field,.topic-mode,.topic-options>summary){font-family:var(--studio-display-font)!important;font-weight:400!important;font-synthesis:none}
   #diaryTopicManager :is(.topic-status,.topic-range,.topic-field,.topic-check,.topic-duplicate,h3){margin:0}
   #diaryTopicManager .topic-field{display:grid;grid-template-columns:minmax(0,1fr);gap:4px}
   #diaryTopicManager .topic-reflection-fields:not([hidden]){display:grid;grid-template-columns:minmax(0,1fr);gap:var(--studio-control-gap)}
   #diaryTopicManager :is(.topic-mode,.topic-options>summary){font:400 1rem/1.4 var(--studio-display-font);min-height:var(--studio-ui-control);cursor:pointer;margin:0}
   #diaryTopicManager .topic-mode{display:flex;gap:var(--studio-control-gap);align-items:center}
   #diaryTopicManager .topic-mode input{flex:none;width:20px;height:20px;accent-color:var(--studio-ui-accent);margin:0}
   #diaryTopicManager .topic-form textarea{field-sizing:content}
   #diaryTopicManager .topic-options>summary{padding-block:10px;color:var(--studio-nav-strong)}
   #diaryTopicManager :is(button,input:not([type=checkbox]),textarea,select):not([hidden]){min-height:var(--studio-ui-control)!important;max-width:100%;font-size:var(--studio-ui-control-font);box-sizing:border-box}
   #diaryTopicManager :is(select,textarea){margin:0;width:100%;min-width:0}
   #diaryTopicManager .diary-illustrated-editor .board-actions{gap:var(--studio-control-gap)!important;flex-wrap:wrap}
   #diaryTopicManager .diary-illustrated-editor .board-actions button{font-size:var(--studio-ui-control-font)!important}
   #diaryTopicManager :is(.topic-status,.topic-duplicate,p):empty{display:none}
   #diaryTopicManager .topic-status{color:var(--studio-nav-strong);line-height:1.5}
   #diaryTopicManager :is(.topic-error,.topic-duplicate){color:var(--studio-ui-error)}
   #diaryTopicManager .topic-duplicate{font:400 1rem/1.35 var(--studio-ui-font);grid-column:1/-1}
   #diaryTopicManager .topic-scope{padding:8px 10px;border-radius:8px;background:var(--studio-nav-hover);line-height:1.5}
   #diaryTopicManager .topic-row{display:grid;grid-template-columns:minmax(0,1fr);align-items:center;border-top:1px solid #e5e2eb;padding-block:3px}
   #diaryTopicManager .topic-has-drafts .topic-row{grid-template-columns:var(--studio-ui-control) minmax(0,1fr) var(--studio-ui-control)}
   #diaryTopicManager .topic-check{display:grid;place-items:center;min-height:var(--studio-ui-control);cursor:pointer}
   #diaryTopicManager .topic-check input{width:20px;height:20px;accent-color:var(--studio-ui-accent);margin:0}
   #diaryTopicManager .topic-open{display:grid;grid-template-columns:5.5rem minmax(0,1fr) auto;align-items:center;text-align:left;white-space:normal;gap:4px 8px;background:transparent;color:inherit;padding:6px;border:0}
   #diaryTopicManager .topic-has-drafts .topic-open{grid-column:2}
   #diaryTopicManager .topic-row[aria-current] {background:#f1f6ef}
   #diaryTopicManager .topic-open[draggable=true]{cursor:grab}
   #diaryTopicManager :is(.topic-open:hover,.topic-target){background:#f0ecf8}
   #diaryTopicManager .topic-target{outline:2px dashed var(--studio-ui-accent)}
   #diaryTopicManager .topic-name{font:400 1.05rem/1.35 var(--studio-reader-font);min-width:0;text-wrap:pretty;overflow-wrap:anywhere}
   #diaryTopicManager .topic-state{color:var(--studio-nav-strong);line-height:1.4}
   #diaryTopicManager .topic-state[data-state=draft]{color:#885008}
   #diaryTopicManager .topic-state[data-state=scheduled]{color:var(--studio-ui-accent)}
   #diaryTopicManager .topic-state[data-state=empty]{color:var(--studio-ui-muted)}
   #diaryTopicManager .topic-review .diary-topic-box{padding:10px 12px;margin:4px 0;background:#f3f4f6;border-color:#d1d5db;line-height:1.55}
   #diaryTopicManager .topic-review .journal-prompt{font:400 1.125rem/1.4 var(--studio-reader-font)}
   @media(max-width:680px){
    #diaryTopicManager{padding:10px}
    #diaryTopicManager .topic-open{grid-template-columns:minmax(0,1fr) auto}
    #diaryTopicManager .topic-name{grid-row:2;grid-column:1/-1}
    #diaryTopicManager .topic-state{max-width:8rem}
   }
   @media(max-width:450px){
    #diaryTopicManager .topic-tools .topic-short{display:inline}
    #diaryTopicManager .topic-tools .topic-long{display:none}
    #diaryTopicManager .topic-tools button{padding-inline:var(--studio-action-padding-compact)}
   }
   @media(min-width:345px) and (max-width:510px){
    #diaryTopicManager .topic-open{grid-template-columns:auto minmax(0,1fr);row-gap:2px}
    #diaryTopicManager .topic-state{max-width:none;justify-self:end}
   }
   @media(max-width:344px){
    #diaryTopicManager .topic-open{grid-template-columns:auto minmax(0,1fr);gap:2px 4px;padding-inline:2px}
    #diaryTopicManager .topic-state{justify-self:end;max-width:100%}
   }
  `;
  document.head.append(style);
 }
 return {sync};
}
