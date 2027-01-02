// All support entry points use the same desk and the same explicit AI opt-in.
const studioSupport=(()=>{
const copy=JSON.parse(`<!-- STUDIO_INCLUDE:frontend/shared/customer-support.json -->`);
const entry='/contact';
function contact(reason=''){return reason?reason+' '+copy.contact:copy.contact}
function bookingButton(duration){
 return button('도움이 필요하세요?','link',()=>open('booking',duration+'분 수업의 예약 변경과 취소 기준을 알고 싶어요.'));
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
function configureManualLink(link,english=false){
 const channel=!!config.kakaoChannel&&!config.review&&!window.studioSampleSession;
 link.href=channel?'/kakao':entry;link.textContent=channel?(english?'KakaoTalk channel':'카카오톡 채널'):(english?'Customer centre':'고객센터');
 link.target='_blank';link.rel='noopener noreferrer';return link;
}
function manualLink(english=false){return configureManualLink(make('a','link'),english)}
function invoiceHelp(){
 const help=make('p','','청구서가 3~5분 이내에 도착하지 않으면 '),link=make('a','link');
 link.dataset.supportTopic='invoice';configureLink(link);
 help.append(link,'에 문의해 주세요.');return help;
}
const policy=Object.freeze(JSON.parse(`<!-- STUDIO_INCLUDE:frontend/shared/booking-policy.json -->`));
const faq=JSON.parse(`<!-- STUDIO_INCLUDE:frontend/shared/support-faq.json -->`);
function readSetting(key){try{return sessionStorage.getItem(key)}catch{return null}}
function remember(key,value){try{sessionStorage.setItem(key,value)}catch{}}
async function open(kind='',question='',target=''){
 if(window.studioMockExam||publicPage){window.open(entry,'_blank','noopener');return}
 const identity=qaIdentity(),topic=copy.topics[kind]||'';
 const e=learningOpen(topic?copy.name+' · '+topic:copy.name,'contact','',{compact:identity!=='teacher'});
 await contactDesk(learningBody,()=>e===learningEpoch&&identity===qaIdentity(),topic,question,target);
}
function reservations(member){
 learningDialog.close();
 if(member)openJourneyReservations();
 else $('#headerStudentSignIn').click();
}
async function contactDesk(host,live,topic='',question='',target=''){
 const identity=qaIdentity(),teacher=identity==='teacher',member=identity.startsWith('student:');
 const list=make('div','learning-list support-log'),deliveryLabels={sending:'이메일 발송 처리 중 (확인 필요)',sent:'이메일 발송 접수 완료',failed_or_uncertain:'이메일 발송 결과 확인 필요',unavailable:'이메일 발송 설정 확인 필요',no_email:'기존 문의 · 이메일 주소 없음',on_screen:'화면에서 바로 답변 · 이메일 없음'};
 const ai=!teacher&&!!config.contactAI&&!window.studioSampleSession;
 const consentKey='support.ai.v1.'+(identity||'guest');
 let english=!teacher&&readSetting('support.language')==='en',entries=[],changed=false;
 const tr=(ko,en)=>english?en:ko;
 function state(r){
  if(r.needs_person||!r.replies.length){
   if(teacher)return '직접 답변 필요';
   if(r.needs_person&&!r.replies.length)return tr('자동 답변이 어려워 상담원에게 전달했어요','Forwarded to an agent for review');
   return tr('상담원 확인 중','Awaiting an agent');
  }
  const last=r.replies.at(-1).author;
  if(last==='ai')return tr('AI 답변 완료','AI answered');
  if(last==='faq')return tr('바로 답변 완료','FAQ answered');
  return tr('상담원 답변 완료','Agent replied');
 }
 function jump(){
  return button(member?tr('내 예약 바로가기','My bookings'):tr('로그인하고 예약 보기','Sign in to view bookings'),'secondary',()=>reservations(member));
 }
 function followUp(d,r){
  if(teacher||r.needs_person||!['ai','faq'].includes(r.replies.at(-1)?.author))return;
  const row=make('div','learning-actions'),status=make('p','message'),buttons=[];status.setAttribute('role','status');
  const act=(label,cls,action)=>buttons.push(button(label,cls,async()=>{
   for(const b of buttons)b.disabled=true;
   try{const result=await learningApi('contact',{action,id:r.id});if(live())show(result.item)}
   catch(err){for(const b of buttons)b.disabled=false;setStudioNotice(status,err.message,'error')}
  }));
  if(r.can_resend)act(tr('청구서 다시 보내기','Resend invoice'),'primary','resend');
  act(tr('상담원 연결','Ask an agent'),'secondary','person');
  row.append(...buttons);d.append(row,status);
 }
 function show(item){
  changed=true;paint([item,...entries.filter(r=>r.id!==item.id)],item.id);
 }
 function paint(items,opened=''){
  if(!live())return;
  entries=items;list.replaceChildren();
  const date=new Intl.DateTimeFormat(tr('ko-KR','en-US'),{month:'long',day:'numeric',hour:'numeric',minute:'2-digit',timeZone:'Asia/Seoul'});
  for(const r of items){
   const d=make('details','learning-entry');d.dataset.id=r.id;d.open=r.id===opened;
   const summary=make('summary');
   summary.append(make('span','support-title',teacher?r.title+' · '+(r.student_display_name||r.name):r.text.slice(0,36)+(r.text.length>36?'…':'')));
   summary.append(make('span','support-state',state(r)));
   d.append(summary,make('p','support-question',r.text));
   if(teacher&&r.language==='en')d.append(make('p','tiny','English'));
   if(teacher&&r.contact_email)d.append(make('p','tiny','답변 이메일: '+r.contact_email));
   for(const reply of r.replies){
    const author=reply.author==='ai'?tr('AI 상담','AI'):reply.author==='faq'?tr('바로 답변','FAQ'):'Blissful Studio';
    d.append(make('p','tiny',author+' · '+date.format(Number(reply.created)*1000)),make('p','support-answer',reply.text));
    if(teacher&&reply.email_state)d.append(make('p','tiny',deliveryLabels[reply.email_state]||'이메일 상태 확인 필요'));
   }
   if(!teacher&&/예약|수업 취소|booking|reschedul|cancel.*lesson/i.test(r.text+' '+r.title))d.append(jump());
   followUp(d,r);
   if(teacher)learningForm(d,[['답변','text','textarea',6000]],'답변 보내기',async(x,status,f)=>{
    const result=await learningApi('contact',{action:'reply',id:r.id,text:x.text});f.reset();
    setStudioNotice(status,'답변 저장 완료 · '+(deliveryLabels[result.email_state]||'이메일 상태 확인 필요'),result.email_state==='sent'?'success':'info');
    await refresh();
   });
   list.append(d);
   if(d.open)requestAnimationFrame(()=>d.isConnected&&d.scrollIntoView({block:'nearest'}));
  }
 }
 async function refresh(){
  const d=await learningApi('contact');
  if(!changed)paint(d.items||[],target);
  else paint([...entries,...(d.items||[]).filter(old=>!entries.some(r=>r.id===old.id))],entries[0]?.id);
 }
 if(!teacher){
  if(!window.studioSampleSession)window.blissfulAnalytics?.send('support_open');
  const chat=make('div','support-chat'),heading=make('div','support-heading'),chips=make('div','support-chips'),answer=make('div','support-guide');
  const text=make('textarea'),email=make('input'),status=make('p','message'),actions=make('div','learning-actions'),privacy=make('details','support-privacy');
  const send=button('','secondary',()=>submit(false)),bot=button('','primary',()=>submit(true));
  const channelLink=config.kakaoChannel&&!config.review&&!window.studioSampleSession?manualLink():null;
  const directHelp=channelLink?make('p','tiny'):null;
  const language=button('','link',()=>{english=!english;remember('support.language',tr('ko','en'));labels();paint(entries,list.querySelector('details[open]')?.dataset.id)});
  const questions=make('details','support-faq'),title=make('summary'),rows=make('div');
  questions.append(title,rows);
  let selected='',busy=false;
  questions.ontoggle=()=>{
   if(questions.open!==rows.contains(answer)&&selected)guide('');
  };
  text.name='text';text.rows=2;text.maxLength=6000;text.required=true;
  email.name='email';email.type='email';email.autocomplete='email';email.maxLength=200;email.required=true;
  status.setAttribute('role','status');answer.setAttribute('aria-live','polite');
  function guide(key){
   selected=key;answer.replaceChildren();
   for(const chip of chips.children)chip.setAttribute('aria-pressed',String(chip.dataset.key===key));
   for(const row of rows.querySelectorAll('button[data-key]')){
    const active=questions.open&&row.dataset.key===key;
    row.setAttribute('aria-expanded',String(active));
    if(active)row.after(answer);
   }
   if(!key||!questions.open)chips.after(answer);
   if(!key)return;
   const [label,prompt,...lines]=faq[key][chat.lang];
   if(!questions.open)answer.append(make('strong','',prompt));
   for(const line of lines)answer.append(make('p','',line.replace(/\{(\w+)\}/g,(_,name)=>policy[name])));
   if(key==='change'||key==='cancel')answer.append(jump());
   answer.append(button(tr('상담원 연결','Ask an agent'),'link',()=>{
    if(!text.value.trim())text.value=label+tr(' 관련해서 도움이 필요해요.',' — I need help.');
    text.focus();
   }));
  }
  function labels(){
   language.textContent=tr('English','한국어');chat.lang=tr('ko','en');
   heading.replaceChildren(make('strong','',tr('무엇을 도와드릴까요?','How can we help?')),language);
   title.textContent=tr('자주 묻는 질문 (FAQ)','Frequently asked questions');
   chips.replaceChildren();rows.replaceChildren();
   for(const [key,translations] of Object.entries(faq)){
    const row=button(translations[chat.lang][1],'link',()=>guide(key===selected?'':key));
    row.dataset.key=key;rows.append(row);
    if(!['change','cancel','passes','refund','access'].includes(key))continue;
    const chip=button(translations[chat.lang][0],'secondary',()=>{questions.open=false;guide(key===selected?'':key)});
    chip.dataset.key=key;chips.append(chip);
   }
   guide(selected);
   text.setAttribute('aria-label',tr('문의 내용','Message'));text.placeholder=tr('메시지를 입력해 주세요.','Type a message');
   email.placeholder=tr('답변받을 이메일','Email for replies');email.setAttribute('aria-label',email.placeholder);
   send.textContent=tr('상담원에게 문의','Message an agent');
   if(channelLink){configureManualLink(channelLink,english);directHelp.replaceChildren(tr('개별 문의는 ','For individual enquiries, use '),channelLink,tr('에 남겨 주세요. 답변이 늦어질 수 있어요.','; replies may take time.'))}
   const agreed=readSetting(consentKey)==='yes';
   bot.textContent=agreed?tr('AI 상담','Ask AI'):tr('동의하고 AI 상담 시작','Agree & ask AI');
   privacy.replaceChildren(make('summary','',tr('AI 상담 시 문의 내용이 미국 Anthropic에 전송돼요. 개인정보는 적지 마세요. 자세히 보기','AI sends your message to Anthropic in the US. Omit personal details. Learn more')),
    make('p','',tr('문의 제목과 내용만 Claude에 보내 답변을 만들어요. 계정과 이메일은 따로 보내지 않아요. 전송 내용은 원칙적으로 30일 이내 삭제되며 법적 의무 등에 따른 예외가 있어요. 동의하지 않아도 상담원에게 문의할 수 있어요.','Only the subject and message go to Claude for a reply. Account and email fields stay here. Anthropic generally deletes inputs within 30 days, subject to legal and policy exceptions. You can always ask an agent instead.')));
   if(agreed)privacy.append(button(tr('AI 동의 철회','Withdraw consent'),'link',()=>{remember(consentKey,'');labels()}));
  }
  async function submit(instant){
   if(busy||!live()||!text.reportValidity()||!text.value.trim()||(!member&&!email.reportValidity()))return;
   busy=bot.disabled=send.disabled=text.disabled=email.disabled=language.disabled=true;
   const data={action:'new',chat:true,title:faq[selected]?.[chat.lang][0]||topic||tr('일반 문의','Question'),text:text.value.trim()};
   if(english)data.language='en';
   if(!member)Object.assign(data,{name:tr('비회원','Guest'),email:email.value.trim()});
   if(instant){data.ai=true;remember(consentKey,'yes')}
   setStudioNotice(status,tr('잠시만 기다려 주세요…','One moment…'));
   try{
    const {item}=await learningApi('contact',data);
    if(!live())return;
    if(!window.studioSampleSession)window.blissfulAnalytics?.send('support_started',{method:instant?'ai':'agent'});
    text.value='';selected='';privacy.open=false;labels();
    setStudioNotice(status,window.studioSampleSession?'샘플 문의를 저장했어요. 이메일은 발송되지 않아요.':item?.replies.length?'':tr('접수했어요. 상담원 답변은 이메일로도 보내드려요.','Received. We’ll also email the agent’s reply.'),'success');
    if(item)show(item);else if(window.studioSampleSession)await refresh();
   }catch(err){setStudioNotice(status,err.message,'error')}
   finally{busy=bot.disabled=send.disabled=text.disabled=email.disabled=language.disabled=false}
  }
  labels();text.value=question;
  chat.append(heading,chips,answer,questions,text);
  if(!member)chat.append(email);
  actions.append(send);
  if(ai){chat.append(privacy);actions.append(bot)}
  chat.append(actions,status);if(directHelp)chat.append(directHelp);host.append(chat);
 }
 host.append(list);
 if(!topic)try{await refresh()}catch(err){if(!changed)list.textContent=err.message}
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

// Keep the floating button clear of interactive controls as the page scrolls.
function placeLauncher(launcher){
 let frame=0,offset=0;
 function place(){
  frame=0;
  const box=launcher.getBoundingClientRect();
  if(!box.width)return;
  if(document.documentElement.matches('[data-loading],[data-switching]'))return;
  const bottom=box.bottom-offset;
  let next=0;
  for(let i=0;i<5;i++){
   const y=bottom+next;
   const hits=new Set();
   for(let x=box.left+5;x<box.right;x+=26){
    for(const py of [y-5,y-22,y-40]){
     for(const element of document.elementsFromPoint(x,py)){
      const control=element.closest('button,input,textarea,select,summary,a,[role="button"],[contenteditable=true],.calendar,.booking-summary .summary-grid');
      if(control&&control!==launcher)hits.add(control);
     }
    }
   }
   if(!hits.size)break;
   const above=Math.min(...[...hits].map(el=>el.getBoundingClientRect().top))-bottom-6;
   if(bottom+above<115||above>=next)break;
   next=above;
  }
  if(offset!==next){offset=next;launcher.style.setProperty('--support-offset',offset+'px')}
 }
 const update=()=>{if(!frame)frame=requestAnimationFrame(place)};
 window.addEventListener('scroll',update,{passive:true});
 window.addEventListener('resize',update);
 // Settle the launcher in the same paint that reveals the page.
 new MutationObserver(place).observe(document.documentElement,{attributeFilter:['data-loading','data-switching']});
 new ResizeObserver(update).observe(launcher);
 new ResizeObserver(update).observe(document.querySelector('main'));
}
function init(){
 placeLauncher($('#supportFloat'));
 document.querySelectorAll('[data-payment-question]').forEach(paymentQuestion);
 document.querySelectorAll('a[data-support-topic]').forEach(configureLink);
 document.addEventListener('click',event=>{
  const link=event.target.closest('a[data-support-topic]');
  if(!link||event.ctrlKey||event.metaKey||event.shiftKey||event.altKey)return;
  event.preventDefault();open(link.dataset.supportTopic);
 });
 for(const id of ['contactCenterOpen','supportNav','supportFloat'])$('#'+id).onclick=()=>open();
}
return Object.freeze({init,open,policy,contact,bookingButton,invoiceHelp,configureManualLink,manualLink,receivedPaymentQuestion,refersToSupport,addNoticeAction,name:copy.name,english:copy.english,trialHelp:copy.trialHelp});
})();
