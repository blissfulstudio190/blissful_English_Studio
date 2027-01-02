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

// STUDIO_DEFERRED_HOME_CONTROLS
// Compact carousel position, shared by the light content home and the full Toofish viewer.
// At most seven dots: the smaller end dots indicate pictures outside this window.
function studioPageDots(element,total){
 element.setAttribute('role','progressbar');
 element.setAttribute('aria-label','그림 진행 상황');
 element.setAttribute('aria-valuemin','1');element.setAttribute('aria-valuemax',String(total));
 const size=Math.min(7,total),dots=Array.from({length:size},()=>make('span','post-page-dot'));
 for(const dot of dots)dot.setAttribute('aria-hidden','true');
 element.replaceChildren(...dots);
 return at=>{
  const start=Math.max(0,Math.min(total-size,at-Math.floor(size/2)));
  dots.forEach((dot,i)=>{
   const page=start+i;
   dot.classList.toggle('is-current',page===at);
   dot.classList.toggle('is-edge',page!==at&&(i===0&&start>0||i===size-1&&start+size<total));
   dot.dataset.page=String(page+1);
  });
  element.setAttribute('aria-valuenow',String(at+1));
  element.setAttribute('aria-valuetext',(at+1)+' / '+total);
 };
}

// STUDIO_APP_CONTROLS
// A script's own styles follow the site's. On a shared post those stand after the first picture (studio_shared_post.py).
function addStudioStyle(style){(document.getElementById('studioStyles')?.parentNode||document.head).append(style)}
// Show the start of a panel, never behind the header that stays on top while scrolling.
function revealBelowHeader(el){
 const header=document.querySelector('header'),covered=header&&/sticky|fixed/.test(getComputedStyle(header).position)?header.offsetHeight:0;
 el.style.scrollMarginTop=covered+8+'px';
 const {top,bottom}=el.getBoundingClientRect();
 if(top<covered||bottom>innerHeight&&top>innerHeight*.4)el.scrollIntoView({block:'start',behavior:'instant'});
}
// Shared by the teacher roster, navigation, and message and booking actions.
function teacherActionIcon(icon){
 const glyph=make('span');glyph.dataset.icon='';glyph.dataset.actionIcon=icon;glyph.setAttribute('aria-hidden','true');
 return glyph;
}
function notifyTeacherAttentionChanged(){
 if(qaIdentity()==='teacher')window.dispatchEvent(new CustomEvent('studio-attention-changed'));
}

// One display vocabulary for the journal, archive, and the approved 나의 학습
// shortcut. These are UI labels only; route IDs, saved source kinds, and data
// contracts must never depend on their wording.
const studioJournalLabels=Object.freeze({
 diary:'Daily Blessing',archive:'7 Days of Beatitudes',community:'Favbread',
 learning:'My Journal',topic:'오늘의 주제로 일기쓰기'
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
function studioJournalActions(start){
 const actions=make('div','today-journal-actions');
 // One action. The topic opens in the editor, and free writing stays in My Journal.
 actions.append(button(studioJournalLabels.topic,'secondary compact-action today-journal-topic',start));
 return actions;
}

// Notebook graphics are fixed artwork. All user content stays in text nodes.
// Use the same paths for menu labels and compact actions. Shadowing keeps
// the existing shared playback glyph and its separate selected-range outline.
const notebookShapes=Object.freeze({
 note:
  `<path d="M5.2 2.6h9.6l4.4 4.4v14.4H5.2Z" fill="var(--notebook-tint)"/>
   <path d="M14.6 2.8v4.4H19M8.2 11h8M8.2 14.4h8M8.2 17.8h5" fill="none"/>`,
 vocab:
  `<rect x="5.1" y="3.5" width="17.35" height="13.5" rx="2.3" fill="var(--notebook-tint)"/>
   <rect x="1.55" y="7.15" width="17.35" height="13.5" rx="2.3" fill="white"/>
   <path d="M4.3 10.15h3.1m-.9.08 2.3 7.2 2.05-6.5m-1.25-.78h2.8m-1.64.06 2.32 7.22 2.2-7.18m-1.1-.1h2.37" fill="none" stroke-width="1.12"/>`,
 practice:
  `<rect x="2.6" y="2.8" width="14" height="18.4" rx="2.3" fill="var(--notebook-tint)"/>
   <path d="M6 7.6h7.2M6 11.2h3.6M6 14.8h2.4" fill="none"/>
   <rect x="13.4" y="8.6" width="5.2" height="8" rx="2.6" fill="white"/>
   <path d="M11.4 13.8a4.6 4.6 0 0 0 9.2 0M16 18.4v3m-2.2 0h4.4" fill="none"/>`,
 mistake:
  `<rect x="4.1" y="2.1" width="16.5" height="19.8" rx="2.4" fill="white"/>
<path d="M6.1 2.8h1.5v18.4H6.1q-1.3 0-1.3-1.6V4.5q0-1.7 1.3-1.7Z" fill="var(--notebook-tint)" stroke="none"/>
<path d="M2 6.5h4.2M2 12h4.2M2 17.5h4.2" stroke-width="1.7"/>
<path d="m10.6 5.5 5.2 5.15m0-5.15-5.2 5.15" stroke-linecap="round" stroke-width="1.7"/>
<circle cx="13.2" cy="16.3" r="2.95" fill="var(--notebook-tint)" stroke-width="1.65"/>`,
 dictionary:
  `<path d="M1.2 6.4H3v11.5l4-1 5 1.5 5-1.5 4 1V6.4h1.8v13.7h-9.2l-1.6.65-1.6-.65H1.2Z" fill="var(--notebook-tint)"/>
<path d="M12 5Q7.5 2.4 2.8 4.9v13q4.7-2.2 9.2.5 4.5-2.6 9.2-.5v-13Q16.5 2.4 12 5Zm0 0v13M5.4 8.5h3.9M5.4 12h3.9" fill="white"/>
<path d="M16.9 15.2v5.3" stroke-width="2.45"/>
   <circle cx="16.9" cy="10.65" r="4.5" fill="white"/>
<path d="M15.34 9.34a1.53 1.43 0 1 1 2.39 1.17q-.87.52-.87 1.23" stroke-width="1.26"/>
   <circle cx="16.86" cy="13.27" r=".7" fill="currentColor" stroke="none"/>`,
 scrap:
  `<path stroke-width="1.35" fill="#e4d8f7" d="M1.05 6.4h1.7v10.55q4.3-1.5 9.25.85 4.95-2.35 9.25-.85V6.4h1.7v13.25h-8.4L12 20.7l-2.55-1.05h-8.4Z"/>
   <path stroke-width="1.4" fill="#fff" d="M12 5.6Q7.8 2.9 2.55 4.5v12.85q5.25-1.6 9.45 1.15 4.2-2.75 9.45-1.15V4.5Q16.2 2.9 12 5.6Z"/>
   <path stroke-width="1.15" d="M12 5.8v12.35"/>
   <path fill="currentColor" stroke="none" transform="translate(4.073 8.18) scale(1.06) rotate(180 1.3 2.72)" d="M0 0H2.6v2.08c0 1.35-.66 2.65-2.14 3.36L0 4.51q1.32-.9 1.3-2.1H0Z"/>
   <path fill="currentColor" stroke="none" transform="translate(17.171 8.18) scale(1.06)" d="M0 0H2.6v2.08c0 1.35-.66 2.65-2.14 3.36L0 4.51q1.32-.9 1.3-2.1H0Z"/>
   <path fill="currentColor" stroke="none" transform="translate(7.571 8.18) scale(1.06) rotate(180 1.3 2.72)" d="M0 0H2.6v2.08c0 1.35-.66 2.65-2.14 3.36L0 4.51q1.32-.9 1.3-2.1H0Z"/>
   <path fill="currentColor" stroke="none" transform="translate(13.673 8.18) scale(1.06)" d="M0 0H2.6v2.08c0 1.35-.66 2.65-2.14 3.36L0 4.51q1.32-.9 1.3-2.1H0Z"/>`
});
function notebookGlyph(kind){
 const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
 svg.setAttribute('viewBox','0 0 24 24');svg.setAttribute('aria-hidden','true');svg.setAttribute('focusable','false');
 svg.setAttribute('width','20');svg.setAttribute('height','20');svg.classList.add('notebook-glyph');
 svg.dataset.glyph=kind;
 svg.innerHTML=notebookShapes[kind];
 return svg;
}
function notebookLabel(control,kind){
 control.removeAttribute('data-action-icon');
 control.prepend(notebookGlyph(kind));
 return control;
}
function notebookAction(control,kind,label,dialog=false){
 control.dataset.notebookAction=kind;
 control.setAttribute('aria-label',label);control.title=label;
 if(dialog)control.setAttribute('aria-haspopup','dialog');
 control.replaceChildren(notebookGlyph(kind));
 return control;
}
// Short visible names for the selection toolbars. The full name stays the accessible one.
const notebookCaptions=Object.freeze({vocab:'단어장',mistake:'오답',dictionary:'사전',scrap:'스크랩',journal:'일기',shadowing:'쉐도잉',practice:'연습장'});
function notebookCaption(control,kind){
 const caption=make('span','notebook-caption',notebookCaptions[kind]);
 caption.setAttribute('aria-hidden','true');control.append(caption);
 return control;
}
function notebookDialogButton(kind,onClick){
 const label={vocab:'단어장에 추가',mistake:'오답노트에 추가',dictionary:'사전',scrap:'스크랩에 추가',practice:'쉐도잉 연습장에 추가'}[kind];
 return notebookAction(button('','secondary',onClick),kind,label,!['dictionary','practice'].includes(kind));
}

// A form that opens where it was asked for, instead of over the page. It stays a
// <dialog>, so its owner keeps the same open, close and cancel handling.
const inlineFormHomes=new WeakMap();
function openInlineForm(dialog,anchor,{before=false}={}){
 if(!inlineFormHomes.has(dialog)){
  inlineFormHomes.set(dialog,dialog.parentElement);dialog.classList.add('studio-inline-form');
  dialog.addEventListener('keydown',e=>{
   if(e.key!=='Escape'||e.isComposing)return;
   e.preventDefault();e.stopPropagation();
   if(dialog.dispatchEvent(new Event('cancel',{cancelable:true})))dialog.close();
  });
 }
 if(before)anchor.before(dialog);else anchor.after(dialog);
 dialog.show();dialog.scrollIntoView({block:'nearest'});
}
// Call before repainting a list that may hold the form.
function parkInlineForm(dialog){
 const home=inlineFormHomes.get(dialog);
 if(!home||dialog.parentElement===home)return;
 if(dialog.open)dialog.close();home.append(dialog);
}
// A few fields that take the place of their button. `save` reports its own errors
// and returns true once the owner may repaint; Escape or 취소 brings the button back.
function openInlineFields(control,fields,submitText,save){
 const form=make('form','studio-inline-fields'),inputs={},done=submitButton(submitText,'primary');
 const close=()=>{form.remove();control.hidden=false;control.focus({preventScroll:true})};
 for(const {name,label,...attributes} of fields){
  const input=make('input'),caption=make('label','',label);
  Object.assign(input,attributes);caption.append(input);form.append(caption);inputs[name]=input;
 }
 form.append(done,button('취소','secondary',close));
 form.onkeydown=e=>{if(e.key==='Escape'&&!e.isComposing){e.preventDefault();e.stopPropagation();close()}};
 form.onsubmit=async e=>{
  e.preventDefault();if(done.disabled)return;done.disabled=true;
  try{await save(Object.fromEntries(Object.entries(inputs).map(([name,input])=>[name,input.value.trim()])))}
  finally{done.disabled=false}
 };
 control.hidden=true;control.after(form);form.querySelector('input').focus({preventScroll:true});
}
function topModalDialog(){return [...document.querySelectorAll('dialog[open]')].filter(d=>d.matches(':modal')).at(-1)}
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

// One icon-only fold control for the whole site. The chevron comes from CSS and follows
// aria-expanded. `subject` stays visible when the icon alone would be ambiguous.
function studioFoldControl(control,open,subject=''){
 const action=open?'접기':'펼치기',label=subject?subject+' '+action:action;
 control.classList.add('studio-fold');
 control.setAttribute('aria-expanded',String(open));
 control.setAttribute('aria-label',label);control.title=label;
 if(control.textContent!==subject)control.textContent=subject;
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

function studioPageNumbers(page,total,short=false,innerCount=5){
 // The purchase history keeps just the immediate neighbours. Other lists show
 // five inner pages, shifted at the ends, plus the first and last page.
 const start=short?Math.max(2,page-1):Math.max(2,Math.min(page-Math.floor(innerCount/2),total-innerCount));
 const end=Math.min(total-1,short?page+1:start+innerCount-1);
 const numbers=[1];
 for(let n=start;n<=end;n++)numbers.push(n);
 if(total>1)numbers.push(total);
 return numbers;
}

// Also accepts a server-supplied page and total page count without slicing again.
function studioPager(host,{page,total},onChange,mode='numbers',innerCount=5){
 host.replaceChildren();
 if(total<=1)return;
 const history=mode==='history';
 const [back,forward]=({compact:['‹','›'],arrows:['‹','›'],journal:['이전','다음'],english:['‹ Previous','Next ›']})[mode]||['‹ 이전','다음 ›'];
 const prev=button(back,'secondary',()=>onChange(page-1));
 const next=button(forward,'secondary',()=>onChange(page+1));
 if(!history&&mode!=='journal'&&mode!=='english'){
  prev.setAttribute('aria-label','이전 페이지');
  next.setAttribute('aria-label','다음 페이지');
 }
 prev.disabled=page<=1;
 next.disabled=page>=total;
 host.append(prev);
 if(history||mode==='numbers'||mode==='arrows'){
  const list=({progressCalendar:'다음 수업',lessonNotesPager:'수업 일지',vocabPager:'표현 노트',reviewPager:'수강 후기',journalFixPager:'고칠 부분'})[host.id]||'목록';
  let last=0;
  for(const n of studioPageNumbers(page,total,history||mode==='arrows',innerCount)){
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
    studioFoldControl(toggle,expanded);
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
 const toggle=button('','studio-feedback-toggle',()=>host.setExpanded?.(!host.hasAttribute('data-expanded')));
 toggle.hidden=true;studioFoldControl(toggle,false);toggle.setAttribute('aria-controls',copy.id);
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

// The caller supplies the working source-specific controls. Keep their events and playback state.
function learningActions(bar,{study,dialog}={}){
 bar.classList.add('reading-actions');
 if(study)bar.append(study);
 if(StudioFlow.writes()){
  const owner=qaIdentity();
  const write=button('글쓰기','secondary flow-write',()=>{
   if(owner!==qaIdentity()||!StudioFlow.writes())return;
   if(dialog?.open)dialog.close();
   view('myLessons',false,{learningTab:'vocab'});
   if(currentStudioView==='myLessons')selectNotebookPane('notes');
  });
  write.prepend(teacherActionIcon('edit'));bar.append(write);
 }
}
function readingStudyButton(title,text,origin){
 if(!studioLearningInteractive()||!text?.trim())return null;
 const study=studyTextReaderButton(title,text,origin);
 study.textContent='공부하기';
 study.title='본문 리더에서 열기';
 return study;
}
