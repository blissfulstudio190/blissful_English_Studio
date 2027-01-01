// All support entry points use the same desk and the same explicit AI opt-in.
const studioSupport=(()=>{
const copy=JSON.parse(`<!-- STUDIO_INCLUDE:frontend/shared/customer-support.json -->`);
const entry='/?page=home&entry=contactCenterOpen';
function contact(reason=''){return reason?reason+' '+copy.contact:copy.contact}
function bookingButton(duration){
 return button(copy.name,'link',()=>open('booking',duration+'분 수업의 예약 변경과 취소 기준을 알고 싶어요.'));
}
function refersToSupport(text){
 return text.includes(copy.name)||text.toLowerCase().includes(copy.english.toLowerCase());
}
function addNoticeAction(host,messages){
 if(!messages.some(refersToSupport)||qaIdentity()==='teacher'||config.review||host.closest('#learningToolsDialog[data-mode="contact"]'))return;
 host.append(button(copy.action,'link',()=>open()));
}
function configureLink(link){
 link.href=entry;
 link.textContent=link.dataset.supportTopic==='history'?copy.action:copy.name;
}
function invoiceHelp(){
 const help=make('p','','청구서가 3~5분 이내에 도착하지 않으면 '),link=make('a','link');
 link.dataset.supportTopic='invoice';configureLink(link);
 help.append(link,'에 문의해 주세요.');return help;
}
async function open(kind='',question=''){
 const topic=copy.topics[kind]||'';
 if(window.studioMockExam||publicPage){
  window.open(entry,'_blank','noopener');return;
 }
 const identity=qaIdentity(),teacher=identity==='teacher',member=identity.startsWith('student:');
 const caption=teacher?'':member?'등록된 이메일로 답변을 보내드리며, 이곳에서도 확인하실 수 있습니다.':'입력하신 이메일로 답변을 보내드립니다. 이메일 주소를 정확히 입력하고 민감한 개인정보는 작성하지 마세요.';
 const e=learningOpen(topic?copy.name+' · '+topic:copy.name,'contact',caption,{compact:!teacher,captionRequired:!teacher&&!member});
 await contactDesk(learningBody,()=>e===learningEpoch&&identity===qaIdentity(),topic,question);
}
// The same questions and answers, in the customer centre or in place on a payment page.
// With a topic, the title is already known and only this visit's question is listed.
async function contactDesk(host,live,topic='',question=''){
 const identity=qaIdentity(),teacher=identity==='teacher',member=identity.startsWith('student:');
 const list=make('div','learning-list'),deliveryLabels={sending:'이메일 발송 처리 중 (확인 필요)',sent:'이메일 발송 접수 완료',failed_or_uncertain:'이메일 발송 결과 확인 필요',unavailable:'이메일 발송 설정 확인 필요',no_email:'기존 문의 · 이메일 주소 없음',on_screen:'화면에서 바로 답변 · 이메일 없음'};
 const ai=!teacher&&!!config.contactAI&&!window.studioSampleSession;
 const state=r=>r.needs_person||!r.replies.length?(teacher&&r.needs_person?'직접 답변 필요':'답변 대기'):r.replies.at(-1).author==='ai'?'AI 답변':'답변 완료';
 function followUp(d,r){
  if(teacher||r.replies.at(-1)?.author!=='ai')return;
  if(r.needs_person){d.append(make('p','tiny','고객센터에서 직접 확인하고 답변드릴게요.'));return}
  const row=make('div','learning-actions'),status=make('p','message'),buttons=[];status.setAttribute('role','status');
  const act=(label,cls,action)=>buttons.push(button(label,cls,async()=>{
   for(const b of buttons)b.disabled=true;
   try{const result=await learningApi('contact',{action,id:r.id});if(live()){show(result.item);list.firstElementChild?.scrollIntoView({block:'end'})}}
   catch(err){for(const b of buttons)b.disabled=false;setStudioNotice(status,err.message,'error')}
  }));
  if(r.can_resend)act('청구서 다시 보내기','primary','resend');
  act('고객센터 답변 요청','secondary','person');
  row.append(...buttons);d.append(row,status);
 }
 // Replace or add one entry and leave it open, so the answer is read where it was asked.
 function show(item){entries=[item,...entries.filter(r=>r.id!==item.id)];paint(entries,item.id)}
 let entries=[];
 function paint(items,opened=''){
  if(!live())return;
  entries=items;list.replaceChildren();
  for(const r of items){
   const d=make('details','learning-entry');d.open=r.id===opened;
   d.append(make('summary','',r.title+(teacher?' · '+(r.student_display_name||r.name):'')+' · '+state(r)),make('p','learning-passage',r.text));
   if(teacher&&r.contact_email)d.append(make('p','tiny','답변 이메일: '+r.contact_email));
   for(const reply of r.replies){
    d.append(make('p','tiny',(reply.author==='ai'?'AI 답변 · ':'Blissful Studio · ')+qaTimestamp(reply.created)),make('p','learning-passage',reply.text));
    if(teacher&&reply.email_state)d.append(make('p','tiny',deliveryLabels[reply.email_state]||'이메일 상태 확인 필요'));
   }
   followUp(d,r);
   if(teacher)learningForm(d,[['답변','text','textarea',6000]],'답변 보내기',async(x,status,f)=>{
    const result=await learningApi('contact',{action:'reply',id:r.id,text:x.text});f.reset();
    setStudioNotice(status,'답변 저장 완료 · '+(deliveryLabels[result.email_state]||'이메일 상태 확인 필요'),result.email_state==='sent'?'success':'info');
    await refresh();
   });
   list.append(d);
  }
 }
 async function refresh(){const d=await learningApi('contact');paint(d.items)}
 if(!teacher){
  const fields=[...(topic?[]:[['제목','title','input',160]]),['문의 내용','text','textarea',6000]];
  if(!member)fields.unshift(['이름','name','input',100],['이메일','email','input',200]);
  let askAI=false;
  const form=learningForm(host,fields,'문의 보내기',async(x,status,f)=>{
   const instant=askAI;askAI=false;
   if(instant){
    aiSubmit.disabled=true;setStudioNotice(status,'답변을 찾고 있어요…');
    try{
     const {item}=await learningApi('contact',{...(topic?{title:topic}:{}),...x,action:'new',ai:true});f.reset();
     if(!live())return;
     const answered=item.replies.length>0;
     setStudioNotice(status,answered?'아래에 답변이 도착했어요.':'문의가 접수되었습니다. 고객센터에서 직접 확인하고 이메일로 답변드릴게요.','success');
     show(item);if(answered)list.firstElementChild?.scrollIntoView({block:'nearest'});
    }finally{aiSubmit.disabled=false}
    return;
   }
   await learningApi('contact',{...(topic?{title:topic}:{}),...x,action:'new'});f.reset();
   setStudioNotice(status,window.studioSampleSession?'샘플 문의를 저장했어요. 이메일은 발송되지 않아요.':'문의가 접수되었습니다. 이메일로 답변을 보내드리겠습니다.','success');
   if(member&&!topic)await refresh();
  });
  if(question)form.elements.text.value=question;
  const aiSubmit=submitButton('AI 답변');
  if(ai){
   const send=form.querySelector('button[type="submit"]'),actions=make('div','learning-actions');
   // Enter uses the first button, so the text is never sent to the provider by accident.
   send.className='secondary';send.before(actions);actions.append(send,aiSubmit);
   aiSubmit.onclick=()=>{askAI=true};send.onclick=()=>{askAI=false};
   form.addEventListener('invalid',()=>{askAI=false},true);
   actions.after(make('p','tiny','‘AI 답변’을 누르면 제목과 문의 내용이 Anthropic(미국)의 Claude로 전송되는 데 동의하는 것으로 봐요. 이름, 연락처, 주문 정보는 보내지 않아요.'));
  }
  if(!member){form.elements.email.type='email';form.elements.email.autocomplete='email';form.elements.name.autocomplete='name';}
 }
 host.append(list);
 if((member||teacher)&&!topic)try{await refresh()}catch(err){list.textContent=err.message}
}
// A question asked while paying opens under the order, so the payment screen stays as it is.
function paymentQuestion(box){
 box.querySelector('summary').textContent=copy.paymentAction;
 let owner=null;const host=box.querySelector('div');
 box.ontoggle=()=>{
  if(!box.open||owner===qaIdentity())return;
  owner=qaIdentity();host.replaceChildren();
  const asked=owner;void contactDesk(host,()=>asked===qaIdentity(),copy.topics.payment);
 };
 return box;
}
// One box survives redrawing, so a question being written is kept when the order's state changes.
let receivedQuestion=null;
function receivedPaymentQuestion(){
 if(!receivedQuestion){receivedQuestion=make('details','checkout-disclosure payment-question card');receivedQuestion.append(make('summary'),make('div'));paymentQuestion(receivedQuestion)}
 return receivedQuestion;
}

function init(){
 document.querySelectorAll('[data-payment-question]').forEach(paymentQuestion);
 document.querySelectorAll('a[data-support-topic]').forEach(configureLink);
 document.addEventListener('click',event=>{
  const link=event.target.closest('a[data-support-topic]');
  if(!link||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
  event.preventDefault();open(link.dataset.supportTopic);
 });
 $('#contactCenterOpen').onclick=()=>open();
}
return Object.freeze({init,open,contact,bookingButton,invoiceHelp,receivedPaymentQuestion,refersToSupport,addNoticeAction,name:copy.name,english:copy.english,trialHelp:copy.trialHelp});
})();
