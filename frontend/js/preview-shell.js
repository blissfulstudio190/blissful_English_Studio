// Only installed inside the synthetic, opaque student frame. Never touch the teacher window.
function studioSampleShell(){
 // Sandboxed frames prohibit native form submission. Use the app's own submit handlers,
 // including browser field validation, without navigating or allowing network requests.
 function submit(form,submitter){
  if(!form||(!form.noValidate&&!submitter?.formNoValidate&&!form.reportValidity()))return;
  form.dispatchEvent(new SubmitEvent('submit',{bubbles:true,cancelable:true,submitter:submitter||null}));
 }
 document.addEventListener('submit',event=>event.preventDefault(),true);
 document.addEventListener('keydown',event=>{
  const field=event.target;
  if(event.key!=='Enter'||event.isComposing||event.defaultPrevented||!field.form||
     !field.matches('input:is([type=search],[type=text],[type=email],[type=number],[type=tel],:not([type]))'))return;
  const trigger=[...field.form.elements].find(el=>el.type==='submit');
  if(trigger?.disabled)return;
  event.preventDefault();if(trigger)trigger.click();else submit(field.form);
 });
 document.addEventListener('click',event=>{
  const trigger=event.target.closest?.('button,input');
  if(!event.defaultPrevented&&trigger?.form&&trigger.type==='submit'){
   event.preventDefault();submit(trigger.form,trigger);
  }
 });
 // A sandboxed iframe cannot show blocking browser dialogs. Re-run the same
 // local button after explicit confirmation, once, while it is still mounted.
 let trigger=null,decision=null,pending=false;
 document.addEventListener('click',e=>{trigger=e.target.closest?.('button,[role=button],input,summary')},true);
 function ask(message,kind,initial=''){
  if(decision&&decision.message===message&&decision.trigger===trigger){
   const saved=decision;decision=null;return saved.answer;
  }
  const cancel=kind==='prompt'?null:false;
  if(pending)return cancel;
  const caller=trigger,dialog=make('dialog','studio-compact-dialog'),label=make('p','',String(message));
  dialog.setAttribute('aria-label','샘플 학생 미리보기');
  dialog.append(label);
  const field=kind==='prompt'?make('input'):null;
  if(field){field.value=initial||'';field.setAttribute('aria-label',String(message));dialog.append(field)}
  const controls=make('div','board-actions');
  if(kind!=='alert')controls.append(button('취소','secondary',()=>dialog.close()));
  controls.append(button('확인','primary',()=>dialog.close('ok')));dialog.append(controls);
  pending=true;
  dialog.addEventListener('close',()=>{
   pending=false;dialog.remove();
   if(kind==='alert'||dialog.returnValue!=='ok'||!caller?.isConnected||caller.disabled)return;
   const saved={trigger:caller,message,answer:field?field.value:true};
   decision=saved;caller.click();setTimeout(()=>{if(decision===saved)decision=null},1500);
  },{once:true});
  document.body.append(dialog);dialog.showModal();return cancel;
 }
 window.confirm=message=>ask(message,'confirm');
 window.prompt=(message,initial)=>ask(message,'prompt',initial);
 window.alert=message=>{ask(message,'alert')};
 // Keep a clear simulation notice even when the sample is opened in a separate tab.
 document.addEventListener('DOMContentLoaded',()=>{
  if(window.top!==window)return;
  const notice=make('div','student-preview-banner','샘플 학생 · 예약, 결제, 발송과 AI 결과는 모의 동작입니다. 새로고침하면 초기화됩니다.');
  document.body.prepend(notice);
 },{once:true});
}
// Keep the sample in this frame. Signing back in resumes the same synthetic account.
function studioSampleSignOut(){
 const dialog=make('dialog','studio-compact-dialog');
 dialog.setAttribute('aria-label','샘플 로그아웃');
 dialog.append(make('p','','샘플 학생이 로그아웃했어요. 실제 계정은 그대로 유지돼요.'),
               button('샘플 학생으로 다시 로그인','primary',()=>dialog.close()));
 dialog.addEventListener('close',()=>dialog.remove(),{once:true});
 document.body.append(dialog);
 dialog.showModal();
}
// Give the practice controls the same lifecycle without capturing microphone input.
function studioSampleRecorder(status,finish){
 const start=Date.now();
 status.textContent='샘플 녹음 중 · 마이크는 사용하지 않아요.';
 return {state:'recording',stop(){
  if(this.state!=='recording')return;
  this.state='inactive';
  const samples=new Float32Array(16000);
  for(let i=0;i<samples.length;i++){
   const t=i/16000;
   samples[i]=0.08*Math.sin(2*Math.PI*(t<0.5?330:440)*t)*Math.sin(2*Math.PI*t)**2;
  }
  const wav=atob(studyWavBase64({getChannelData:()=>samples}));
  finish(new Blob([Uint8Array.from(wav,c=>c.charCodeAt(0))],{type:'audio/wav'}),Math.max(1000,Date.now()-start));
 }};
}
function studioSampleDictionary(word,lang){
 const words=new Map([
  ['joy',['a feeling of great happiness','기쁨, 즐거움']],['letter',['a written message to someone','편지']],
  ['look forward to',['to feel happy about something that will happen','~을 기대하다']],
  ['kindness',['a thoughtful or caring act','친절, 다정한 행동']],['stranger',['someone you have never met','낯선 사람']],
  ['feeling',['an emotion or a physical sensation','감정, 느낌']],['chains',['linked metal rings','사슬']],
  ['rain',['water that falls from clouds','비']],['walk',['to move on foot','걷다, 산책하다']],
  ['come through',['to be noticed or understood clearly','분명하게 전해지다']],['rejoice',['to feel or show great joy','기뻐하다']]
 ]);
 const entry=words.get(word.trim().toLowerCase()),dialog=make('dialog','studio-compact-dialog');
 dialog.append(make('h3','',word),make('p','',entry?entry[lang==='en'?0:1]:'샘플 사전에서 joy, letter, kindness, look forward to 등을 찾아볼 수 있어요.'),
  button('닫기','secondary',()=>dialog.close()));
 showTemporaryDialog(dialog);
}
