// One minute of practice for a visitor: hear a real Toofish expression, say it, check its meaning
// (owner request, December 30, 2026). The device's own voice reads it, and a recording is played back
// from memory only: nothing is uploaded, kept or billed. Each step grows the plant beside it.
window.studioHomePractice=(()=>{
 const host=document.getElementById('homePractice');
 if(!host)return null;
 const steps=['listen','say','mean'],stages=[2,12,30,51],identity='student:home-practice';
 let words=[],at=0,done=new Set(),stream=null,recorder=null,audio=null,url='',timer=0,built=null,run=0;
 const synth=window.speechSynthesis,records=!!(navigator.mediaDevices?.getUserMedia&&window.MediaRecorder);
 function silence(){
  run++;clearTimeout(timer);synth?.cancel();audio?.pause();audio=null;
  if(recorder?.state==='recording')recorder.stop();recorder=null;
  for(const track of stream?.getTracks()||[])track.stop();stream=null;
  if(url)URL.revokeObjectURL(url);url='';
 }
 function finish(step){
  if(done.has(step))return;
  done.add(step);paint();
  built.plant.classList.remove('grew');void built.plant.offsetWidth;built.plant.classList.add('grew');
 }
 function speak(ended){
  const line=new SpeechSynthesisUtterance(words[at].say),mine=run;
  line.lang='en-US';line.rate=.9;
  const voice=synth.getVoices().find(v=>/^en[-_]US/i.test(v.lang));if(voice)line.voice=voice;
  line.onend=()=>{if(mine===run)ended()};
  line.onerror=()=>{if(mine===run)built.status.textContent='이 기기에서는 소리가 나지 않아요.'};
  synth.speak(line);
 }
 async function say(){
  if(recorder?.state==='recording'){recorder.stop();return}
  silence();const mine=run;
  try{
   const live=await navigator.mediaDevices.getUserMedia({audio:true});
   if(mine!==run){for(const track of live.getTracks())track.stop();return}
   stream=live;const chunks=[];recorder=new MediaRecorder(live);
   recorder.ondataavailable=event=>{if(event.data.size)chunks.push(event.data)};
   recorder.onstop=()=>{
    for(const track of live.getTracks())track.stop();
    clearTimeout(timer);
    if(mine!==run)return;
    recorder=stream=null;
    url=URL.createObjectURL(new Blob(chunks,{type:chunks[0]?.type||'audio/webm'}));
    audio=new Audio(url);void audio.play().catch(()=>{});
    finish('say');paint();
   };
   recorder.start();timer=setTimeout(()=>{if(recorder?.state==='recording')recorder.stop()},8000);paint();
  }catch{if(mine===run){silence();built.status.textContent='마이크를 켜면 따라 말할 수 있어요.'}}
 }
 const act={
  listen(){silence();speak(()=>finish('listen'))},
  say:()=>void say(),
  mean(){built.meaning.hidden=!built.meaning.hidden;if(!built.meaning.hidden)finish('mean');paint()}
 };
 const labels={listen:['듣기','M5 10v4h3l4 3V7l-4 3ZM16 9a4 4 0 0 1 0 6'],say:['따라 말하기','M12 4a2.5 2.5 0 0 1 2.5 2.5v5a2.5 2.5 0 0 1-5 0v-5A2.5 2.5 0 0 1 12 4ZM6.5 11.5a5.5 5.5 0 0 0 11 0M12 17v3'],mean:['뜻','M5 5h14v10H11l-4 4v-4H5Z']};
 function paint(){
  const row=words[at],open=steps.filter(step=>built.buttons[step]);
  built.say.textContent=row.say;built.meaning.textContent=row.meaning;
  for(const step of open){
   built.buttons[step].classList.toggle('given',done.has(step));
   built.buttons[step].setAttribute('aria-label',labels[step][0]+(done.has(step)?' · 했어요':''));
  }
  const live=recorder?.state==='recording';
  if(built.buttons.say)built.buttons.say.querySelector('span').textContent=live?'그만 말하기':labels.say[0];
  built.buttons.mean?.setAttribute('aria-expanded',String(!built.meaning.hidden));
  built.status.textContent=live?'듣고 있어요':'';
  built.next.hidden=words.length<2;
  const n=stages[Math.round(done.size/open.length*3)],g=StudioGardenArt.growth('',n,at,null,identity);
  built.plant.innerHTML=StudioGardenArt.plant(g.stage,g.n,g.cycle,identity,'practice',0,undefined,true,greenhousePot);
 }
 function build(){
  const plant=make('div','home-practice-plant'),body=make('div','home-practice-body'),row=make('div','home-practice-steps'),buttons={};
  plant.setAttribute('aria-hidden','true');
  const phrase=make('p','home-practice-say'),meaning=make('p','home-practice-meaning'),status=make('p','tiny');
  phrase.lang='en';status.setAttribute('role','status');meaning.hidden=true;meaning.id='homePracticeMeaning';
  for(const step of steps){
   if(step==='listen'&&!synth||step==='say'&&!records)continue;
   const b=button('','',act[step]);b.dataset.step=step;
   b.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="'+labels[step][1]+'"/></svg>';
   b.append(make('span','',labels[step][0]));buttons[step]=b;row.append(b);
  }
  buttons.mean.setAttribute('aria-controls',meaning.id);
  const next=button('다음 표현','link home-practice-next',()=>{silence();at=(at+1)%words.length;done=new Set();meaning.hidden=true;paint()});
  row.append(next);
  body.append(phrase,meaning,row,status);host.replaceChildren(plant,body);
  built={say:phrase,meaning,status,plant,buttons,next};
 }
 document.addEventListener('visibilitychange',()=>{if(document.hidden&&built){silence();paint()}});
 return {
  show(){
   if(built)return;
   words=[...document.querySelectorAll('#homePosts [data-say]')].map(a=>({say:a.dataset.say,meaning:a.dataset.meaning})).filter(row=>row.meaning);
   if(!words.length)return;
   build();paint();host.hidden=false;
  },
  stop(){if(built){silence();paint()}}
 };
})();
