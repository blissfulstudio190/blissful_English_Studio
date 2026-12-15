/* Private student diary: reuse the existing speech, recording and feedback tools. */
(function(){
 const entry=document.createElement('button');
 entry.type='button';entry.className='secondary compact-action hidden';entry.hidden=true;entry.textContent='My Diary';
 const reader=document.getElementById('studentReaderOpen');
 if(!reader)return;
 reader.after(entry);
 const eligible=()=>!local&&qaIdentity().startsWith('student:')&&!student?.guest_trial&&!config.review;
 const dialog=document.createElement('dialog');dialog.setAttribute('aria-label','My Diary');dialog.style.width='min(620px, 94vw)';
 document.body.append(dialog);
 let epoch=0,identity='',items=[],today='',enabled=false,dirty=false;
 const node=(tag,text='',cls='')=>{const el=document.createElement(tag);el.textContent=text;if(cls)el.className=cls;return el};
 const b=(text,fn,cls='secondary')=>{const el=node('button',text,cls);el.type='button';el.onclick=fn;return el};
 function stop(){window.speechSynthesis?.cancel()}
 function clear(){epoch++;stop();dialog.replaceChildren();items=[];dirty=false}
 function current(e){return e===epoch&&dialog.open&&eligible()&&identity===qaIdentity()}
 async function call(data){const r=await fetch('/api/student/diary',{cache:'no-store',...(data?{method:'POST',headers:{'Content-Type':'application/json','X-Booking-Request':'1'},body:JSON.stringify(data)}:{})});const j=await r.json();if(!r.ok)throw Error(j.error||'일기를 불러오지 못했습니다.');return j}
 function sync(){const valid=eligible();entry.hidden=!valid;entry.classList.toggle('hidden',!valid);if(dialog.open&&(!valid||identity!==qaIdentity()||currentStudioView!=='myLessons'))dialog.close()}
 const observer=new MutationObserver(sync);observer.observe(reader,{attributes:true,attributeFilter:['hidden','class']});
 const learning=document.getElementById('myLessons');if(learning)observer.observe(learning,{attributes:true,attributeFilter:['class','hidden']});
 dialog.addEventListener('close',()=>{if(!dialog.open){epoch++;dialog.replaceChildren();items=[];dirty=false}});
 dialog.addEventListener('cancel',e=>{if(dirty&&!confirm('저장하지 않은 변경사항을 버릴까요?'))e.preventDefault()});
 entry.onclick=async()=>{if(!eligible())return;clear();identity=qaIdentity();dialog.showModal();const e=epoch;dialog.append(node('p','불러오는 중…'));try{const data=await call();if(!current(e))return;items=data.items;today=data.today;enabled=data.ai_enabled;editor(today)}catch(err){if(current(e)){dialog.replaceChildren(node('p',err.message),b('닫기',()=>dialog.close()))}}};
 function editor(day){
  stop();const e=++epoch;dirty=false;dialog.replaceChildren();
  const row=items.find(x=>x.day===day);
  const header=node('div','','month');header.append(node('h2','My Diary'),b('닫기',()=>{if(!dirty||confirm('저장하지 않은 변경사항을 버릴까요?'))dialog.close()}));dialog.append(header,node('p','나의 일기는 기본 비공개입니다.','tiny'));
  const date=node('input');date.type='date';date.max=today;date.value=day;date.setAttribute('aria-label','일기 날짜');
  const archive=node('select');archive.setAttribute('aria-label','저장된 일기');const placeholder=node('option','저장된 일기 선택');placeholder.value='';archive.append(placeholder);for(const item of items){const o=node('option',item.day);o.value=item.day;archive.append(o)}archive.value=row?day:'';
  function select(d){if(!d)return;if(dirty&&!confirm('저장하지 않은 변경사항을 버릴까요?')){date.value=day;archive.value=row?day:'';return}editor(d)}
  date.onchange=()=>select(date.value);archive.onchange=()=>select(archive.value);
  const nav=node('div','','board-actions');nav.append(date,archive);dialog.append(nav);
  const topicBox=node('div','','card');topicBox.setAttribute('aria-label','오늘의 글쓰기 주제');topicBox.append(node('h3',"Today's Writing Topic"),node('p','주제를 불러오는 중…','tiny'));dialog.append(topicBox);
  fetch('/api/student/diary/topic?day='+encodeURIComponent(day),{cache:'no-store'}).then(async r=>{if(!r.ok)throw Error();return r.json()}).then(({topic:t})=>{
   if(!current(e)||!t)return;topicBox.replaceChildren(node('h3',t.source==='teacher'?"Today's Topic · From your teacher":"Today's Writing Idea"),node('p',t.topic));if(t.hint)topicBox.append(node('p',t.hint,'tiny'));topicBox.append(node('h4','A little example'),node('p',t.example),node('p','다른 주제로 자유롭게 써도 좋아요.','tiny'));
  }).catch(()=>{if(current(e))topicBox.replaceChildren(node('p','주제를 불러오지 못했어요. 자유롭게 일기를 작성해 주세요.','tiny'))});
  const input=node('textarea');input.rows=6;input.maxLength=1200;input.value=row?.original||'';input.placeholder='How was your day?';input.setAttribute('aria-label','영어 일기');
  const status=node('p','','message');status.setAttribute('role','status');
  const corrected=node('p',row?.corrected||'','learning-passage');corrected.style.whiteSpace='pre-wrap';
  const feedback=node('div','','learning-feedback');feedback.append(node('h3','Learning Points'));const explanation=node('p',row?.feedback||'');explanation.style.whiteSpace='pre-wrap';feedback.append(explanation);
  const actions=node('div','','board-actions');
  let busy=false;
  const run=async fn=>{if(busy||!current(e))return;busy=true;for(const x of actions.querySelectorAll('button'))x.disabled=true;input.disabled=date.disabled=archive.disabled=true;try{await fn()}catch(err){if(current(e))status.textContent=err.message}finally{if(current(e)){busy=false;for(const x of actions.querySelectorAll('button'))x.disabled=false;input.disabled=date.disabled=archive.disabled=false;paint()}}};
  const reload=async()=>{const data=await call();if(!current(e))return;items=data.items;enabled=data.ai_enabled;editor(day)};
  const save=b('저장',()=>run(async()=>{await call({action:'save',day,original:input.value});if(!current(e))return;dirty=false;await reload()}),'primary');
  const correct=b('AI 교정',()=>{if(!confirm('영어 일기를 OpenAI에 전송하여 교정합니다. 개인정보가 포함된 글은 전송하지 마세요. 동의하시나요?'))return;run(async()=>{await call({action:'correct',day,consent:true});if(current(e))await reload()})});
  const practice=b('Shadowing',()=>{const text=row?.corrected||row?.original;if(!text||dirty)return;clear();dialog.close();openPractice('My Diary · Shadowing · '+day,text,[],false,true,null,null,true)});
  const del=b('삭제',()=>{if(!confirm('이 날짜의 일기를 삭제할까요?'))return;run(async()=>{await call({action:'delete',day});if(!current(e))return;dirty=false;await reload()})});
  function paint(){if(busy)return;save.disabled=!input.value.trim()||!dirty;correct.disabled=!enabled||!row||dirty||!!row.corrected;practice.disabled=!row||dirty;del.disabled=!row;corrected.hidden=feedback.hidden=dirty||!row?.corrected}
  input.oninput=()=>{dirty=input.value!==(row?.original||'');paint()};
  actions.append(save,correct,practice,del);dialog.append(input,actions,status,corrected,feedback);if(!enabled)dialog.append(node('p','AI 교정은 준비 중입니다. 저장한 원문으로 Shadowing 연습을 할 수 있어요.','tiny'));paint();
 }
 const dashboard=document.getElementById('dashboard'),teacherPage=document.getElementById('teacher');
 if(dashboard&&teacherPage){
  const openTopics=b('Daily Diary Topics',()=>topicDialog.showModal());dashboard.prepend(openTopics);
  const topicDialog=document.createElement('dialog');topicDialog.setAttribute('aria-label','Daily Diary Topics');topicDialog.style.width='min(620px, 94vw)';document.body.append(topicDialog);
  let topicEpoch=0,topicDirty=false;
  const closeTopics=()=>{if(!topicDirty||confirm('저장하지 않은 변경사항을 버릴까요?'))topicDialog.close()};
  const hd=node('div','','month');hd.append(node('h2','Daily Diary Topics'),b('닫기',closeTopics));
  const dateField=node('input');dateField.type='date';dateField.setAttribute('aria-label','주제 날짜');
  const topicField=node('textarea');topicField.rows=2;topicField.maxLength=200;topicField.setAttribute('aria-label','영어 일기 주제');
  const hintField=node('textarea');hintField.rows=2;hintField.maxLength=300;hintField.setAttribute('aria-label','한국어 주제 설명');
  const exampleField=node('textarea');exampleField.rows=3;exampleField.maxLength=500;exampleField.setAttribute('aria-label','짧은 영어 예문');
  const label=(text,el)=>{const l=node('label',text);l.append(el);return l};
  const source=node('p','','tiny'),msg=node('p','','message');msg.setAttribute('role','status');
  let loadedDay='',isTeacher=false;
  async function topicRequest(data,day){const r=await fetch('/api/admin/diary/topic'+(day?'?day='+encodeURIComponent(day):''),{cache:'no-store',...(data?{method:'POST',headers:{'Content-Type':'application/json','X-Booking-Request':'1'},body:JSON.stringify(data)}:{})});const j=await r.json();if(!r.ok)throw Error(j.error||'주제를 불러오지 못했습니다.');return j}
  const saveTopic=b('저장',()=>changeTopic('save'),'primary'),deleteTopic=b('기본 주제로 되돌리기',()=>{if(confirm('선생님이 작성한 주제를 삭제할까요?'))changeTopic('delete')});
  const fields=[dateField,topicField,hintField,exampleField];
  function busyTopics(flag){fields.forEach(el=>el.disabled=flag);saveTopic.disabled=flag||!loadedDay;deleteTopic.disabled=flag||!isTeacher}
  function displayTopic(t){loadedDay=dateField.value=t.day;topicField.value=t.topic;hintField.value=t.hint;exampleField.value=t.example;isTeacher=t.source==='teacher';topicDirty=false;source.textContent=isTeacher?'선생님이 등록한 주제':'기본 제공 주제 · 수정 후 저장하면 선생님 주제로 표시됩니다.'}
  async function loadTopic(day){const token=++topicEpoch;loadedDay='';isTeacher=false;busyTopics(true);msg.textContent='불러오는 중…';try{const data=await topicRequest(null,day);if(token!==topicEpoch||!topicDialog.open)return;displayTopic(data.topic);msg.textContent=''}catch(err){if(token===topicEpoch&&topicDialog.open)msg.textContent=err.message}finally{if(token===topicEpoch&&topicDialog.open)busyTopics(false)}}
  async function changeTopic(action){if(!loadedDay)return;const token=++topicEpoch;busyTopics(true);msg.textContent='저장 중…';try{const data=await topicRequest({action,day:loadedDay,topic:topicField.value,hint:hintField.value,example:exampleField.value});if(token!==topicEpoch||!topicDialog.open)return;displayTopic(data.topic);msg.textContent='저장되었습니다.'}catch(err){if(token===topicEpoch&&topicDialog.open)msg.textContent=err.message}finally{if(token===topicEpoch&&topicDialog.open)busyTopics(false)}}
  dateField.onchange=()=>{if(!dateField.value){dateField.value=loadedDay;return}if(topicDirty&&!confirm('저장하지 않은 변경사항을 버릴까요?')){dateField.value=loadedDay;return}loadTopic(dateField.value)};
  for(const field of [topicField,hintField,exampleField])field.oninput=()=>{topicDirty=true};
  topicDialog.append(hd,node('p','날짜별로 모든 학생에게 보여줄 일기 주제와 짧은 예문을 작성하세요. 미래 날짜도 미리 등록할 수 있어요.','tiny'),label('날짜',dateField),source,label('영어 주제',topicField),label('한국어 설명 (선택)',hintField),label('짧은 영어 예문',exampleField),saveTopic,deleteTopic,msg);
  openTopics.onclick=()=>{if(dashboard.classList.contains('hidden')||teacherPage.classList.contains('hidden'))return;topicDialog.showModal();loadTopic()};
  topicDialog.addEventListener('cancel',event=>{if(topicDirty&&!confirm('저장하지 않은 변경사항을 버릴까요?'))event.preventDefault()});
  topicDialog.addEventListener('close',()=>{if(!topicDialog.open){topicEpoch++;topicDirty=false;loadedDay='';fields.forEach(el=>el.value='')}});
  const guardTopics=()=>{if(topicDialog.open&&(dashboard.classList.contains('hidden')||teacherPage.classList.contains('hidden')))topicDialog.close()};
  const topicObserver=new MutationObserver(guardTopics);topicObserver.observe(dashboard,{attributes:true,attributeFilter:['class','hidden']});topicObserver.observe(teacherPage,{attributes:true,attributeFilter:['class','hidden']});
 }
 sync();
})();
