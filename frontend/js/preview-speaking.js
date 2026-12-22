// Loaded only in the isolated sample. No microphone, network, audio URL or durable storage.
function studioSampleSpeaking({owner,today,ts,unavailable,snapshot}){
 if(snapshot||!owner)return ()=>undefined;
 const account=String(owner),copy=value=>JSON.parse(JSON.stringify(value));
 let survey={account,version:1,revision:0,answers:null};
 const keys={opic:[],toss:[]},plan={today,dates:{},stars:[],homework:[]};
 const attempts=new Map(),reports=new Map();
 function save(payload,created=Date.now()/1000){
  const {answers,...row}=copy(payload);
  if(!Array.isArray(answers)||!Array.isArray(row.tasks)||answers.length!==row.tasks.length||
     !Object.hasOwn(keys,row.exam)||!row.attempt)return unavailable();
  const text=answers.map((a,i)=>{
   if(a.audio||a.before?.audio)return unavailable();
   return {...a,recorded:row.tasks[i].recorded};
  });
  attempts.set(row.attempt,{row:{...row,created,archived:true},answers:text});
 }
 // This stable introduction has a real question ID, so Try Again reopens the same prompt.
 save({account,attempt:'sample-intro',exam:'opic',mode:'practice',goal:'IH',seconds:22,samples:1,
  words:22,distinct:19,fillers:0,wpm:60,band:'',audioSamples:0,pauses:0,
  tasks:[{id:'opic:intro#0',level:3,task:'Introduction',assessed:true,recorded:true,issues:['detail'],grammar:[]}],
  answers:[{question:'To begin, please introduce yourself.',transcript:'Hi, I’m Min. I live in Seoul. I like swimming in the morning and reading with my friends on the weekend.',
   suggested:'Hi, I’m Min. I live in Seoul, and I start most mornings at the pool. Swimming helps me clear my head before work.',
   feedback:'취미가 하루에 어떤 영향을 주는지 한 문장 더 붙여 보세요.'}]},ts-86400);
 return (key,q,data,write)=>{
  if(key!=='studio/opic-survey'&&!key.startsWith('studio/speaking-'))return;
  if([q.get('owner'),data?.account,data?.owner].some(value=>value!=null&&String(value)!==account))return unavailable();
  switch(key){
   case 'studio/opic-survey':
    if(write){
     if(data.version!==survey.version||data.revision!==survey.revision||!Array.isArray(data.answers))return unavailable();
     survey={...survey,answers:copy(data.answers),revision:survey.revision+1};
    }
    return copy(survey);
   case 'studio/speaking-history':
    if(!write||!Object.hasOwn(keys,data.exam))return unavailable();
    keys[data.exam]=[...new Set([...keys[data.exam],...data.seed,...data.pending])].slice(-1024);
    return copy({keys:keys[data.exam],edition:0});
   case 'studio/speaking-results':
    if(write){
     if(data.action==='save')save(data);
     else if(data.action==='delete'){
      attempts.delete(data.attempt);
      plan.stars=plan.stars.filter(s=>s.attempt!==data.attempt);
     }else return unavailable();
    }
    return copy({account,rows:Array.from(attempts.values(),v=>v.row).sort((a,b)=>b.created-a.created)});
   case 'studio/speaking-answers':{
    const row=attempts.get(q.get('attempt'));
    if(write||!row||q.has('audio'))return unavailable();
    return copy({textOnly:true,answers:row.answers});
   }
   case 'studio/speaking-plan':
    if(write){
     if(data.action==='date'&&Object.hasOwn(keys,data.exam))plan.dates[data.exam]=data.day;
     else if(data.action==='star'){
      const {attempt,position}=data;
      if(!attempts.get(attempt)?.answers[position]?.recorded)return unavailable();
      plan.stars=plan.stars.filter(s=>s.attempt!==attempt||s.position!==position);
      if(data.selected)plan.stars.push({attempt,position});
     }else return unavailable();
    }
    return copy(plan);
   case 'studio/speaking-report':
    if(!write||!data?.id||!['wording','facts','duplicate','image','level'].includes(data.reason))return unavailable();
    reports.set(data.id,data.reason);
    return {ok:true,count:reports.size};
   case 'studio/speaking-feedback':
    if(!write)return {enabled:false};
  }
  return unavailable();
 };
}

// Share the actual survey, prompt generator, practice sequencing and results archive.
// The sample replaces capture and provider-backed analysis with local text practice.
function studioSampleSpeakingScreen(ui,examData){
 const field=make('textarea'),label=make('label','','My answer'),done=button('결과 미리보기','secondary');
 field.id='speakingSampleText';field.rows=3;field.maxLength=12000;
 label.htmlFor=field.id;field.placeholder='마이크를 사용하지 않고 답변을 적어 보세요.';
 ui.Advance.parentElement.before(label,field);ui.Advance.after(done);
 ui.Setup.querySelector('p.tiny').textContent='미리보기에서는 녹음과 AI 분석 없이 글로 답해요. 설문과 결과는 이 창을 닫으면 사라져요.';
 ui.SurveySaveRow.replaceChildren(ui.SurveySave,'이 미리보기에서 설문 응답 기억하기');
 ui.AutoTranscribe.closest('label').hidden=true;
 ui.SampleMic.hidden=ui.SampleListen.hidden=true;ui.Retry.textContent='다시 답하기';
 function orientation(){
  ui.OrientationGuide.textContent='모의고사 문항에 글로 답해 보세요. 한 문제만 풀고 결과를 확인할 수도 있어요.';
  ui.AutoGuide.textContent='시간 제한 없이 연습하며 마이크를 켜거나 음성을 전송하지 않아요.';
 }
 function question(q,practice,prior,submit){
  field.value=prior?.transcript||'';
  const model=examData.pictureDetails(q)?.example||(examData.readAloud(q)?q.prompt:
   q.type==='Introduction'?'Hi, I’m Min. I live in Seoul. I go swimming before work because it helps me clear my head.':'');
  ui.Countdown.textContent='—';ui.Phase.textContent='미리보기 · 텍스트 답변';
  ui.Prompt.hidden=false;ui.Listen.hidden=!model;
  ui.Listen.disabled=false;ui.Listen.textContent='예시 답변 입력';
  ui.Listen.onclick=()=>{field.value=model;field.focus();field.oninput();};
  ui.Advance.hidden=ui.Skip.hidden=false;ui.Skip.disabled=false;
  ui.Advance.textContent=practice?'답변 확인':'답변 제출';ui.Skip.textContent='건너뛰기';
  field.oninput=()=>{ui.Advance.disabled=!field.value.trim();};field.oninput();
  ui.Advance.onclick=()=>submit(field.value.trim(),false);
  ui.Skip.onclick=()=>submit('',false);
  done.onclick=()=>submit(field.value.trim()||model,true);
 }
 function feedback(item,q,result,prior){
  if(prior?.transcript)item.append(make('h5','','Before'),make('p','',prior.transcript));
  const text=result.transcript;
  item.append(make('h5','',prior?.transcript?'After':'My answer'),make('p','',text));
  const note=make('div','speaking-ai-feedback');
  note.append(make('h5','','연습 포인트 · 미리보기'));
  if(examData.readAloud(q)){
   const same=text.trim().toLowerCase()===q.prompt.trim().toLowerCase();
   note.append(make('p','',same?'지문과 글자가 일치해요. 의미 단위로 끊어 읽어 보세요.':'지문과 답변을 비교하고 빠진 표현을 찾아보세요.'));
  }else{
   const words=text.trim().split(/\s+/).length;
   note.append(make('p','',words+' words · '+(q.hint||'질문에 답한 뒤 이유나 예를 덧붙여 보세요.')));
  }
  item.append(note);
 }
 return {orientation,question,feedback};
}
