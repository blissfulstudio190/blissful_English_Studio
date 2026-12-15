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
 sync();
})();
