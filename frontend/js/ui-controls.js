// Shared native controls. Keep labels as text, including user-supplied titles.
function make(tag,cls,text){
 const element=document.createElement(tag);
 if(cls)element.className=cls;
 if(text!==undefined)element.textContent=text;
 return element;
}

// A normal action must never submit its containing form.
function button(text,cls,fn){
 const action=make('button',cls,text);
 action.type='button';
 if(fn)action.onclick=fn;
 return action;
}

// STUDIO_APP_CONTROLS
// Shared by the teacher roster, navigation, and message and booking actions.
function teacherActionIcon(icon){
 const glyph=make('span');glyph.dataset.icon='';glyph.dataset.actionIcon=icon;glyph.setAttribute('aria-hidden','true');
 return glyph;
}
function notifyTeacherAttentionChanged(){
 if(qaIdentity()==='teacher')window.dispatchEvent(new CustomEvent('studio-attention-changed'));
}

// One display vocabulary for the journal, archive, and the approved My Learning
// shortcut. These are UI labels only; route IDs, saved source kinds, and data
// contracts must never depend on their wording.
const studioJournalLabels=Object.freeze({
 diary:'Daily Blessing',archive:'7 Days of Beatitudes',community:'Favbread',
 learning:'My Journal',compact:'Journal',topic:'오늘의 주제'
});
function syncStudioJournalLabels(root=document){
 for(const element of root.querySelectorAll('[data-studio-journal-label]')){
  const key=element.dataset.studioJournalLabel;
  if(Object.hasOwn(studioJournalLabels,key)&&element.textContent!==studioJournalLabels[key])
   element.textContent=studioJournalLabels[key];
 }
}

// Shared questions for confirmed empty learning states. Keep factual statuses separate.
const studioLearningPrompts=Object.freeze({
 journal:'How do you feel today?',
 review:'어떤 표현을 기억하고 싶나요?',
 homework:'오늘은 어떤 글을 읽어볼까요?'
});

// A real student's read-only snapshot never enters the interactive sample flow.
function studioLearningInteractive(){
 return !window.studioStudentPreview||window.studioSelectedStudentPreview===false;
}

function studioSpeakingKit(review=false){
 if(window.studioSampleSession)return Promise.resolve(window.studioSampleKit);
 return review?import('/static/speaking-review.js'):import('/static/speaking-kit/bridge.js');
}

// Return a new example for each teacher form or in-memory sample session.
function studioJoyTopic(){
 return {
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
   thought_ko:'오늘 하루 중 어떤 순간을 하나님께 들려드리고 싶나요?'
  }
 };
}
function studioTopicTitle(topic){
 return topic.reflection?.title?.trim()||topic.topic.trim();
}
function studioJournalActions(topic,start){
 const actions=make('div','today-journal-actions');
 const guided=button('','secondary compact-action today-journal-topic',()=>start('topic'));
 guided.append(make('span','today-topic-label',studioJournalLabels.topic),make('span','today-topic-title',studioTopicTitle(topic)));
 actions.append(guided,button('일기쓰기','secondary compact-action today-journal-free',()=>start('free')));
 return actions;
}

// One label for adding homework, assigned or self-set, to the private checklist.
const studioTaskAddLabel='+ To-do List';
// Shared saved-expression action; wording is identical in Reader and Notebook.
function studioScrapAddLabel(){return '+스크랩'}
function scrapAddButton(onClick){return button(studioScrapAddLabel(),'secondary',onClick)}

// Shared icon-only overflow action for buttons and native disclosure summaries.
// The same graphic rotates on compact screens; keep the control's original
// event handlers and a readable accessible name even when there is no text.
function studioMoreControl(control,label,title=label){
 const ns='http://www.w3.org/2000/svg',icon=document.createElementNS(ns,'svg');
 icon.setAttribute('viewBox','0 0 18 18');icon.setAttribute('aria-hidden','true');icon.setAttribute('focusable','false');
 icon.classList.add('studio-more-icon');
 for(const x of [3,9,15]){
  const dot=document.createElementNS(ns,'circle');
  dot.setAttribute('cx',String(x));dot.setAttribute('cy','9');dot.setAttribute('r','1.6');dot.setAttribute('fill','currentColor');icon.append(dot)
 }
 control.setAttribute('data-studio-more','');control.setAttribute('aria-label',label);control.title=title;
 control.replaceChildren(icon);
 return control;
}

// Optional explanatory copy only. Essential instructions, warnings, terms,
// feedback and authored content must not be hidden behind this disclosure.
function studioFeatureDescription(text,label='설명'){
 const detail=make('details','studio-feature-description');
 detail.append(make('summary','',label),make('p','tiny',text));
 return detail;
}
function resetStudioFeatureDescriptions(root){
 for(const detail of root.querySelectorAll('details.studio-feature-description[open]'))detail.open=false;
}

// Callers choose and validate the destination. Preview links receive their URL later.
function newTabLink(url,text,cls='secondary'){
 const link=make('a',cls,text);
 if(url)link.href=url;
 link.target='_blank';link.rel='noopener noreferrer';
 return link;
}

function submitButton(text,cls='primary'){
 const submit=make('button',cls,text);
 submit.type='submit';
 return submit;
}

// Hiding an open native modal's ancestor makes the destination inert.
// Close only dialogs in the outgoing panel, before changing its visibility.
function setStudioPanelVisible(panel,visible){
 if(!visible&&!panel.classList.contains('hidden')){
  for(const dialog of panel.querySelectorAll('dialog[open]'))dialog.close();
 }
 panel.classList.toggle('hidden',!visible);
}

// Only for single-use dialogs. Reusable dialogs own their state and cleanup.
function showTemporaryDialog(dialog){
 if(!dialog.isConnected)document.body.append(dialog);
 dialog.addEventListener('close',()=>dialog.remove(),{once:true});
 try{dialog.showModal()}
 catch(error){dialog.remove();throw error}
}

// Reusable forms keep their own submit, close and account checks. In particular,
// obtaining an already open dialog must not discard an in-progress form.
function studioFormDialog(id,headingId){
 const existing=document.getElementById(id);
 if(existing)return existing;
 const dialog=make('dialog','studio-compact-dialog');
 dialog.id=id;
 dialog.setAttribute('aria-labelledby',headingId);
 document.body.append(dialog);
 return dialog;
}

// Display pages are one-based. Filter and authorize the rows before calling this.
function studioListPage(rows,requested,size){
 if(!Number.isSafeInteger(size)||size<1)throw RangeError('Invalid page size');
 const total=Math.max(1,Math.ceil(rows.length/size));
 const page=Math.min(total,Math.max(1,Math.trunc(requested)||1));
 const start=(page-1)*size,end=Math.min(start+size,rows.length);
 return {page,total,start,end,items:rows.slice(start,end)};
}

function studioPageNumbers(page,total,short=false){
 // The purchase history keeps just the immediate neighbours. Other lists show
 // five inner pages, shifted at the ends, plus the first and last page.
 const start=short?Math.max(2,page-1):Math.max(2,Math.min(page-2,total-5));
 const end=Math.min(total-1,short?page+1:start+4);
 const numbers=[1];
 for(let n=start;n<=end;n++)numbers.push(n);
 if(total>1)numbers.push(total);
 return numbers;
}

// Also accepts a server-supplied page and total page count without slicing again.
function studioPager(host,{page,total},onChange,mode='numbers'){
 host.replaceChildren();
 if(total<=1)return;
 const history=mode==='history';
 const [back,forward]=({compact:['‹','›'],journal:['이전','다음'],english:['‹ Previous','Next ›']})[mode]||['‹ 이전','다음 ›'];
 const prev=button(back,'secondary',()=>onChange(page-1));
 const next=button(forward,'secondary',()=>onChange(page+1));
 if(!history&&mode!=='journal'&&mode!=='english'){
  prev.setAttribute('aria-label','이전 페이지');
  next.setAttribute('aria-label','다음 페이지');
 }
 prev.disabled=page<=1;
 next.disabled=page>=total;
 host.append(prev);
 if(history||mode==='numbers'){
  const list=({progressCalendar:'다음 수업',lessonNotesPager:'수업 일지',vocabPager:'표현 노트',reviewPager:'수강 후기'})[host.id]||'목록';
  let last=0;
  for(const n of studioPageNumbers(page,total,history)){
   if(last&&n>last+1)host.append(make('span','tiny','…'));
   const active=n===page;
   const action=button(String(n),'secondary'+(active?(history?' active':' page-current'):''),()=>onChange(n));
   if(!history)action.setAttribute('aria-label',list+' '+n+' 페이지');
   if(active)action.setAttribute('aria-current','page');
   action.disabled=history&&active;
   host.append(action);
   last=n;
  }
 }else host.append(make('span','tiny',page+' / '+total));
 host.append(next);
}

// A real three-line preview, measured at the available width and font size.
// The complete saved text stays in the same DOM node. No character or sentence
// approximation; a short note needs no disclosure. Lifecycle callbacks avoid
// retaining observers when a journal, exam or notebook panel is replaced.
if(typeof customElements!=='undefined'&&!customElements.get('studio-feedback-preview')){
 customElements.define('studio-feedback-preview',class extends HTMLElement{
  connectedCallback(){
   this.measure=()=>{
    const copy=this.querySelector('.studio-feedback-copy'),toggle=this.querySelector('.studio-feedback-toggle');
    if(!copy||!toggle||!copy.clientWidth)return;
    const line=parseFloat(getComputedStyle(copy).lineHeight);
    const overflow=copy.scrollHeight>line*3+1;
    toggle.hidden=!overflow;
    if(!overflow)this.setExpanded(false);
   };
   this.setExpanded=expanded=>{
    this.toggleAttribute('data-expanded',expanded);
    const toggle=this.querySelector('.studio-feedback-toggle');
    toggle.setAttribute('aria-expanded',String(expanded));
    toggle.textContent=expanded?'접기 ⌃':'더 보기 ⌄';
   };
   this.observer=new ResizeObserver(this.measure);
   this.observer.observe(this.querySelector('.studio-feedback-copy'));
   this.measure();
  }
  disconnectedCallback(){this.observer?.disconnect()}
 });
}
let studioFeedbackId=0;
function studioFeedbackNote(text,cls='',{learning=false}={}){
 const value=String(text||'').trim();
 const host=make(learning?'div':'studio-feedback-preview','studio-feedback-note '+cls);
 const copy=make('p','studio-feedback-copy',value);host.append(copy);
 if(learning||!value)return host;
 copy.id='studio-feedback-copy-'+(++studioFeedbackId);
 const toggle=button('더 보기 ⌄','studio-feedback-toggle',()=>host.setExpanded?.(!host.hasAttribute('data-expanded')));
 toggle.hidden=true;toggle.setAttribute('aria-expanded','false');toggle.setAttribute('aria-controls',copy.id);
 host.append(toggle);return host;
}

// Learning guidance never belongs inside the AI feedback disclosure.
function studioLearningPoint(title='Learning Point',headingTag='h4'){
 const host=make('section','studio-learning-point');
 const heading=make(headingTag,'studio-learning-point-heading',title);host.append(heading);
 return host;
}
function studioFeedbackList(text,{kind='',separator=/\n\s*\n/}={}){
 const host=make('div','studio-feedback-list'),points=String(text||'').split(separator).map(x=>x.trim()).filter(Boolean),scores=[];
 if(kind==='pronunciation'){
  while(points.length&&/^(정확도|유창성|완성도)\s+\d+(?:\.\d+)?%?$/.test(points[0]))scores.push(points.shift());
  if(scores.length)host.append(make('p','studio-feedback-scores',scores.join(' · ')));
 }
 if(kind==='learning'||kind==='writing'){
  if(points.length){const guidance=studioLearningPoint('Learning Points');for(const point of points)guidance.append(studioFeedbackNote(point,'',{learning:true}));host.append(guidance)}
 }else if(points.length)host.append(studioFeedbackNote(points.join('\n')));
 return host;
}
