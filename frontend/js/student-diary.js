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
 let epoch=0,audio=null,url=null,identity='',items=[],today='',enabled=false,dirty=false;
 const node=(tag,text='',cls='')=>{const el=document.createElement(tag);el.textContent=text;if(cls)el.className=cls;return el};
 const b=(text,fn,cls='secondary')=>{const el=node('button',text,cls);el.type='button';el.onclick=fn;return el};
 function stop(){if(audio){audio.pause();audio.removeAttribute('src');audio.load();audio=null}if(url){URL.revokeObjectURL(url);url=null}window.speechSynthesis?.cancel()}
 function clear(){epoch++;stop();dialog.replaceChildren();items=[];dirty=false}
 function current(e){return e===epoch&&dialog.open&&eligible()&&identity===qaIdentity()}
 async function call(data){const r=await fetch('/api/student/diary',{cache:'no-store',...(data?{method:'POST',headers:{'Content-Type':'application/json','X-Booking-Request':'1'},body:JSON.stringify(data)}:{})});const j=await r.json();if(!r.ok)throw Error(j.error||'일기를 불러오지 못했습니다.');return j}
 function sync(){const valid=eligible();entry.hidden=!valid;entry.classList.toggle('hidden',!valid);if(dialog.open&&(!valid||identity!==qaIdentity()||currentStudioView!=='myLessons'))dialog.close()}
 const observer=new MutationObserver(sync);observer.observe(reader,{attributes:true,attributeFilter:['hidden','class']});
 const learning=document.getElementById('myLessons');if(learning)observer.observe(learning,{attributes:true,attributeFilter:['class','hidden']});
 dialog.addEventListener('close',clear);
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
  const feedback=node('p',row?.feedback||'','learning-feedback');feedback.style.whiteSpace='pre-wrap';
  const actions=node('div','','board-actions');
  let busy=false;
  const run=async fn=>{if(busy||!current(e))return;busy=true;for(const x of actions.querySelectorAll('button'))x.disabled=true;input.disabled=date.disabled=archive.disabled=true;try{await fn()}catch(err){if(current(e))status.textContent=err.message}finally{if(current(e)){busy=false;for(const x of actions.querySelectorAll('button'))x.disabled=false;input.disabled=date.disabled=archive.disabled=false;paint()}}};
  const reload=async()=>{const data=await call();if(!current(e))return;items=data.items;enabled=data.ai_enabled;editor(day)};
  const save=b('저장',()=>run(async()=>{await call({action:'save',day,original:input.value});if(!current(e))return;dirty=false;await reload()}),'primary');
  const correct=b('AI 교정',()=>{if(!confirm('영어 일기를 OpenAI에 전송하여 교정합니다. 개인정보가 포함된 글은 전송하지 마세요. 동의하시나요?'))return;run(async()=>{await call({action:'correct',day,consent:true});if(current(e))await reload()})});
  const practice=b('듣기 · 녹음 · 피드백',()=>{const text=row?.corrected||row?.original;if(!text||dirty)return;dialog.close();openPractice('My Diary · '+day,text,[],false,true)});
  const dict=b('Dictation',()=>{const text=row?.corrected||row?.original;if(text&&!dirty)dictation(day,text)});
  const del=b('삭제',()=>{if(!confirm('이 날짜의 일기를 삭제할까요?'))return;run(async()=>{await call({action:'delete',day});if(!current(e))return;dirty=false;await reload()})});
  function paint(){if(busy)return;save.disabled=!input.value.trim()||!dirty;correct.disabled=!enabled||!row||dirty||!!row.corrected;practice.disabled=dict.disabled=!row||dirty;del.disabled=!row;corrected.hidden=feedback.hidden=dirty||!row?.corrected}
  input.oninput=()=>{dirty=input.value!==(row?.original||'');paint()};
  actions.append(save,correct,practice,dict,del);dialog.append(input,actions,status,corrected,feedback);if(!enabled)dialog.append(node('p','AI 교정은 준비 중입니다. 저장한 원문으로 듣기와 녹음 연습을 할 수 있어요.','tiny'));paint();
 }
 function dictation(day,text){
  stop();const e=++epoch;dialog.replaceChildren();let revealed=false;
  const head=node('div','','month');head.append(node('h2','My Diary · Dictation'),b('돌아가기',()=>editor(day)));dialog.append(head);
  const status=node('p','','message');status.setAttribute('role','status');
  const answer=node('textarea');answer.rows=6;answer.maxLength=3000;answer.setAttribute('aria-label','받아쓰기 답안');
  const result=node('div','','learning-feedback');result.style.whiteSpace='pre-wrap';
  const listen=b('듣기',async()=>{
   if(!current(e))return;listen.disabled=true;stop();
   try{
    const voice=defaultReadingVoice();
    if(voice.startsWith('azure:')){
     if(!await azureReadingConsent()||!current(e))return;
     const chunks=speechSegments(text,1000,100);const clips=[];
     for(const chunk of chunks){clips.push(await requestAzureAudio(chunk,voice.slice(6)));if(!current(e))return}
     let index=0;
     const next=async()=>{if(!current(e)||index>=clips.length)return;if(url)URL.revokeObjectURL(url);url=URL.createObjectURL(clips[index++]);audio=new Audio(url);audio.onended=()=>next().catch(()=>{if(current(e))status.textContent='재생 실패'});await audio.play()};await next();
    }else{if(!window.speechSynthesis)throw Error('음성 재생을 지원하지 않는 기기입니다.');const u=new SpeechSynthesisUtterance(text);u.lang='en-US';speechSynthesis.speak(u)}
   }catch(err){if(current(e))status.textContent=err.message+' · 기기 음성은 별도 버튼으로 이용할 수 있어요.'}
   finally{if(current(e))listen.disabled=false}
  });
  const device=b('기기 음성',()=>{stop();if(!window.speechSynthesis){status.textContent='기기 음성을 지원하지 않습니다.';return}const u=new SpeechSynthesisUtterance(text);u.lang='en-US';speechSynthesis.speak(u)});
  const grade=b('채점',()=>{
   if(revealed)return;const words=s=>s.toLowerCase().replace(/[’‘]/g,"'").match(/[\p{L}\p{N}]+(?:'[\p{L}\p{N}]+)*/gu)||[];
   const a=words(text),v=words(answer.value);if(!a.length||!v.length){status.textContent='답안을 작성해 주세요.';return}
   let prev=Array.from({length:v.length+1},(_,i)=>i);
   for(let i=1;i<=a.length;i++){const cur=[i];for(let j=1;j<=v.length;j++)cur[j]=Math.min(prev[j]+1,cur[j-1]+1,prev[j-1]+(a[i-1]===v[j-1]?0:1));prev=cur}
   const score=Math.max(0,Math.round(100*(1-prev[v.length]/a.length)));
   result.textContent='단어 기준 정확도 '+score+'%\n\n정답\n'+text+'\n\n내 답안\n'+answer.value;revealed=true;grade.disabled=true;answer.readOnly=true;status.textContent='대소문자와 문장부호는 채점에 포함하지 않습니다.';
  },'primary');
  dialog.append(node('p','일기를 듣고 기억나는 문장을 적어 보세요.','tiny'),listen,device,b('정지',stop),answer,grade,b('다시 연습',()=>dictation(day,text)),status,result);
 }
 sync();
})();
