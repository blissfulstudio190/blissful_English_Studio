// Practice for picture slides kept in 스크랩: read each cut, fill in its words there, then answer a few questions about all of them.
// The pictures' words come from the saved scrap (studio_post_slides.py), so no lettering is read from an image.
const SCRAP_LESSON_QUESTIONS=5;
// In a passage 쉬움 gives its own words and the Korean, 보통 mixes in other words, and 어려움 asks the member to write them.
// A question at the end shows the Korean sentence and two choices, three choices, or a field to write in.
const scrapLevelTasks={easy:'골라 넣기',normal:'섞인 보기',hard:'직접 쓰기'},scrapBlankWrong={easy:0,normal:2,hard:0};
const scrapLevels=[['easy','쉬움'],['normal','보통'],['hard','어려움']],scrapWrongChoices={easy:1,normal:2,hard:0};
const scrapLevel=value=>scrapLevels.some(([key])=>key===value)?value:'normal';
// A post with a PDF and no pictures is studied from the passages chosen from it (studio_pdf_study.py).
const scrapLessonCuts=r=>(r.slides?.length?r.slides:r.slide?[r.slide]:r.pdf_cuts||[]).filter(s=>s.text||s.words?.length);
// Each word once, in reading order.
function scrapLessonWords(cuts){
 const words=[];
 for(const cut of cuts)for(const word of cut.words||[])if(!words.some(w=>scrapSameText(w.expression,word.expression)))words.push({...word,cut});
 return words;
}
// Each step by what it shows, a picture or a word, not by its number.
const scrapLessonSteps=(cuts,questions)=>[...cuts.map(cut=>cut.id||''),...questions.map(q=>q.word.expression)];
// Where the member stopped, also after the pictures changed order. A post whose cuts changed otherwise starts again.
function scrapLessonPlace(r,cuts=scrapLessonCuts(r)){
 const saved=r.lesson||{},steps=scrapLessonSteps(cuts,scrapQuestions(cuts,[],saved.level,r.quiz)),total=steps.length;
 const open=!saved.done&&saved.total===total&&saved.step>0&&saved.step<total;
 const step=!open?0:saved.at?Math.max(0,steps.indexOf(saved.at,saved.step<cuts.length?0:cuts.length)):saved.step;
 return {step,total,done:!!saved.done,text:saved.done?'완료':!step?'공부 전':step<cuts.length?(step+1)+'번째까지':'퀴즈 푸는 중'};
}
function scrapSlideSource(r,slide){
 if(slide.page)return pdfPageUrl(String(r.post_id).replace(/^daily:/,''),slide.page)+'&trim=1';
 if(slide.data)return postSlideUrl({id:''},slide);
 // An older scrap of a whole post shows the pictures of the post itself while it is public.
 if(r.slides_live)return postSlideUrl({id:String(r.post_id).replace(/^daily:/,'')},slide);
 return '/api/studio/scrap-slide/'+encodeURIComponent(r.id)+(r.slides?.length?'?file='+encodeURIComponent(slide.id):'');
}
function scrapSlidePicture(r,slide=r.slide,alt=r.title){
 const img=make('img','scrap-slide'+(slide.page?' is-page':''));img.alt=alt;img.loading='lazy';img.onerror=()=>img.remove();
 img.src=scrapSlideSource(r,slide);return img;
}
// Same length as the source, so a match can be cut from the original text.
const scrapPlainText=text=>String(text||'').replace(/[‘’]/g,"'").replace(/[A-Z]/g,c=>c.toLowerCase());
const scrapSameText=(a,b)=>scrapPlainText(a).trim()===scrapPlainText(b).trim();
function scrapWordAt(text,expression){
 const source=scrapPlainText(text),wanted=scrapPlainText(expression).trim(),letter=c=>/[a-z0-9]/.test(c||'');
 if(!wanted)return -1;
 for(let at=source.indexOf(wanted);at>=0;at=source.indexOf(wanted,at+1))
  if(!letter(source[at-1])&&!letter(source[at+wanted.length]))return at;
 return -1;
}
// Words are kept in dictionary form, but the story bends them: follow the rule → follows the rule, on one’s side →
// on his side, let ~ go → let her go. Common irregular verbs are listed; the rest follow the spelling rules.
const scrapVerbForms='be am is are was were been being|go goes went gone going|do does did done doing|have has had having|take took taken|come came|see saw seen|get got gotten|make made|give gave given|keep kept|hold held|hide hid hidden|shake shook shaken|break broke broken|think thought|know knew known|say said|tell told|feel felt|leave left|find found|stand stood|sit sat|write wrote written|speak spoke spoken|buy bought|bring brought|teach taught|catch caught|fight fought|meet met|lose lost|win won|begin began begun|drive drove driven|ride rode ridden|wear wore worn|throw threw thrown|fall fell fallen|fly flew flown|grow grew grown|hear heard|pay paid|send sent|spend spent|build built|sell sold|eat ate eaten|drink drank drunk|forget forgot forgotten|choose chose chosen|rise rose risen|steal stole stolen|wake woke woken|sleep slept|run ran|swim swam swum|sing sang sung|ring rang rung|draw drew drawn|hang hung|stick stuck|strike struck|swear swore sworn|tear tore torn|lead led|lie lay lain|understand understood|mean meant|deal dealt|dig dug|feed fed|shoot shot|shine shone|slide slid|spin spun|sweep swept|swing swung'.split('|').map(line=>line.split(' '));
function scrapWordForms(word){
 const forms=new Set([word]),known=scrapVerbForms.find(line=>line[0]===word);
 for(const form of known||[])forms.add(form);
 if(word==='be')for(const form of ["'s","'re","'m"])forms.add(form);
 if(!/^[a-z]{2,}$/.test(word))return [...forms];
 const stem=word.replace(/e$/,''),last=word.at(-1);
 forms.add(word+(/(s|x|z|ch|sh)$/.test(word)?'es':'s')).add(stem+'ing').add(stem+'ed');
 if(/[^aeiou]y$/.test(word))forms.add(word.slice(0,-1)+'ies').add(word.slice(0,-1)+'ied').add(word+'ing');
 if(/ie$/.test(word))forms.add(word.slice(0,-2)+'ying');
 if(/[^aeiou][aeiou][^aeiouwxy]$/.test(word))forms.add(word+last+'ing').add(word+last+'ed');
 return [...forms];
}
// Where an expression stands in the text, in whatever form: {start,end}, or null.
function scrapWordSpot(text,expression){
 const exact=scrapWordAt(text,expression);
 if(exact>=0)return {start:exact,end:exact+expression.trim().length};
 const words=scrapPlainText(expression).replace(/[()]/g,' ').trim().split(/\s+/),safe=t=>t.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');
 if(!words.some(w=>/[a-z]/.test(w)))return null;
 const parts=words.map(w=>w==='~'||w==='…'?"[a-z']+(?:\\s+[a-z']+){0,3}?":w==="one's"?"(?:my|your|his|her|its|our|their|[a-z]+'s)":'(?:'+scrapWordForms(w).sort((a,b)=>b.length-a.length).map(safe).join('|')+')');
 // 's joins the word before it, so a contraction needs no space or word break of its own.
 const pattern=(/^\(\?:.*'s/.test(parts[0])&&words[0]==='be'?"(?<![a-z0-9](?!'))":'(?<![a-z0-9])')+parts.join('\\s+')+'(?![a-z0-9])';
 const found=new RegExp(pattern).exec(scrapPlainText(text));
 return found?{start:found.index,end:found.index+found[0].length}:null;
}
// The text in order, with each study word it contains marked. Overlapping words keep the longer one.
function scrapTextParts(text,words){
 const found=[];
 for(const word of [...words].sort((a,b)=>b.expression.length-a.expression.length)){
  const {start,end}=scrapWordSpot(text,word.expression)||{start:-1,end:-1};
  if(start>=0&&!found.some(f=>start<f.end&&end>f.start))found.push({start,end,word});
 }
 const parts=[];let at=0;
 for(const {start,end,word} of found.sort((a,b)=>a.start-b.start)){
  if(start>at)parts.push({text:text.slice(at,start)});
  parts.push({text:text.slice(start,end),word});at=end;
 }
 if(at<text.length)parts.push({text:text.slice(at)});
 return parts;
}
function scrapShuffle(list){
 const out=[...list];
 for(let i=out.length-1;i>0;i--){const j=Math.floor(Math.random()*(i+1));[out[i],out[j]]=[out[j],out[i]]}
 return out;
}
// A question as the lesson shows it, from what the teacher wrote or from the generator below.
function scrapWrittenQuestion({kind,sentence,answer,hint,wrong,base=answer},cut,level){
 const at=scrapWordAt(sentence,answer);
 return {word:{expression:answer,meaning:hint,base},cut,kind,sentence,wrong,before:sentence.slice(0,Math.max(0,at)),after:at<0?'':sentence.slice(at+answer.trim().length),
  korean:level==='easy'?cut.meaning||'':'',options:kind==='choice'&&wrong.length?scrapShuffle([answer,...wrong]):[]};
}
// The teacher's own questions of a level, or one per word, answered from the other words of the scrap and then the member's notebook.
function scrapQuestions(cuts,saved=[],level='normal',quiz=null){
 level=scrapLevel(level);
 if(quiz)return (quiz[level]||[]).flatMap(q=>{const cut=cuts.find(c=>c.id===q.slide);return cut?[scrapWrittenQuestion(q,cut,level)]:[]});
 const same=scrapSameText,words=scrapLessonWords(cuts);
 const sentenceOf=word=>String(word.cut.text||'').split(/\n+|(?<=[.!?])\s+/).find(s=>scrapWordSpot(s,word.expression))||'';
 // A word that its picture only lists has no sentence to complete, so it waits behind the others.
 const asked=[...words.filter(sentenceOf),...words.filter(word=>!sentenceOf(word))];
 return asked.slice(0,SCRAP_LESSON_QUESTIONS).map(word=>{
  const sentence=sentenceOf(word),spot=scrapWordSpot(sentence,word.expression),shown=spot?sentence.slice(spot.start,spot.end):word.expression,answer=same(shown,word.expression)?word.expression:shown,wrong=[];
  for(const other of [...scrapShuffle(words),...scrapShuffle(saved)]){
   if(wrong.length===scrapWrongChoices[level])break;
   if(/[A-Za-z]/.test(other.expression||'')&&!same(other.expression,word.expression)&&!same(other.meaning,word.meaning)&&!wrong.some(w=>same(w,other.expression)))wrong.push(other.expression);
  }
  // One word alone leaves nothing to choose between, so it is written.
  return scrapWrittenQuestion({kind:level==='hard'||!wrong.length?'type':'choice',sentence,answer,hint:word.meaning,wrong,base:word.expression},word.cut,level);
 });
}
// A cover often has a title and no words. Its level buttons would change nothing.
const scrapHasQuiz=(cuts,quiz)=>scrapLevels.some(([level])=>scrapQuestions(cuts,[],level,quiz).length);
// Keep a whole post, or find it kept already, and start its lesson. `control` is locked meanwhile, so it is kept once.
async function studyWholePost(postId,control){
 const owner=student?.id;if(control.disabled||!canUseVocabulary())return;
 control.disabled=true;
 try{
  await api('studio/action',{action:'daily_scrap_add',post_id:postId});
  if(student?.id!==owner)return;
  const post=dailyRows.find(p=>p.id===postId);if(post)post.scrapped=true;
  $('#studioToast')?.classList.remove('show');
  await openKeptScrap(r=>r.post_id==='daily:'+postId);
 }catch(e){if(student?.id===owner)studioProblem(e.message)}
 finally{control.disabled=false}
}
// The way on from a picture without a question.
function scrapWholeButton(postId,title,look='primary scrap-lesson-start'){
 const start=button('글 전체 공부하기',look,()=>void studyWholePost(postId,start));
 start.setAttribute('aria-label',title+' 글 전체 공부하기');return start;
}
// One question on screen. The lesson and the teacher's preview share it.
function scrapQuizView(question,{solved=()=>{},missed=()=>{}}={}){
 const {word,before,after,sentence,options,kind,korean}=question,blank=make('span','scrap-lesson-blank','빈칸'),line=make('p','scrap-lesson-english'),status=make('p','scrap-lesson-status');
 line.lang='en';status.setAttribute('role','status');line.append(document.createTextNode(before),blank,document.createTextNode(after));
 const nodes=[];
 if(word.meaning)nodes.push(make('p','scrap-lesson-ask',word.meaning));
 nodes.push(line);if(korean)nodes.push(make('p','scrap-lesson-korean',korean));
 const list=make('div','scrap-lesson-options');
 const solve=()=>{
  question.solved=true;blank.textContent=sentence?sentence.slice(before.length,sentence.length-after.length):word.expression;blank.classList.add('is-solved');solved();
 };
 const reveal=()=>button('정답 보기','secondary',e=>{question.missed=true;missed();for(const other of list.querySelectorAll('input,button'))other.disabled=true;e.currentTarget.remove();solve()});
 if(kind==='type'){
  // The first letters are enough to recall the word without giving it away.
  const row=make('form','scrap-lesson-write'),field=make('input'),check=submitButton('확인','secondary');let tries=0;
  field.lang='en';field.autocomplete='off';field.autocapitalize='off';field.spellcheck=false;field.maxLength=200;field.setAttribute('aria-label','빈칸에 들어갈 말');
  field.placeholder=word.expression.trim().split(/\s+/).map(w=>w[0]+'…').join(' ');
  const plain=text=>scrapPlainText(text).replace(/\s+/g,' ').trim().replace(/[.!?,]+$/,'');
  row.onsubmit=e=>{
   e.preventDefault();if(question.solved||!field.value.trim())return;
   // The dictionary form is right too.
   if([word.expression,word.base].some(form=>plain(field.value)===plain(form))){field.disabled=check.disabled=true;list.querySelector('.scrap-lesson-reveal')?.remove();status.textContent='맞았어요!';solve();return}
   question.missed=true;missed();status.textContent='다시 써 보세요.';field.select();
   if(++tries===2){const show=reveal();show.classList.add('scrap-lesson-reveal');list.append(show)}
  };
  row.append(field,check);list.append(row);
  if(question.solved){field.value=word.expression;field.disabled=check.disabled=true}
 }else if(options.length)list.append(...options.map(text=>{
  const b=button(text,'secondary',()=>{
   if(question.solved)return;
   const right=text===word.expression;b.classList.add(right?'is-right':'is-wrong');
   if(right){for(const other of list.children)other.disabled=true;status.textContent='맞았어요!';solve()}
   else{question.missed=true;missed();b.disabled=true;status.textContent='다시 골라 보세요.'}
  });
  b.lang='en';if(question.solved){b.disabled=true;if(text===word.expression)b.classList.add('is-right')}return b;
 }));
 // Without another word to choose from, the member recalls it and checks.
 else if(!question.solved)list.append(button('정답 보기','secondary',e=>{solve();e.currentTarget.remove()}));
 nodes.push(list,status);if(question.solved)solve();
 return nodes;
}
// What the teacher wrote about a passage (lesson-builder.js).
function scrapTipView(text){
 const box=make('div','scrap-lesson-word scrap-lesson-tip'),copy=make('div'),said=make('span','scrap-lesson-korean',text);copy.append(make('small','','설명'),said);box.append(copy);return box;
}
// The words a passage can ask for: those that stand in its text. A passage may be for reading only.
const scrapBlanks=cut=>cut.text&&cut.activity!=='read'?scrapTextParts(cut.text,cut.words||[]).filter(p=>p.word):[];
// The passage itself with its words taken out. Each blank tells its meaning; the words wait below, or are written.
function scrapBlanksView(cut,others,level,solved){
 const parts=scrapTextParts(cut.text,cut.words||[]),line=make('p','scrap-lesson-english'),ask=make('p','scrap-lesson-ask'),status=make('p','scrap-lesson-status'),work=make('div','scrap-lesson-words scrap-lesson-bank');
 const plain=text=>scrapPlainText(text).replace(/\s+/g,' ').trim(),nodes=[line];
 line.lang='en';ask.setAttribute('aria-live','polite');status.setAttribute('role','status');
 const blanks=parts.filter(p=>p.word).map((part,n)=>{
  const slot=button(String(n+1),'scrap-lesson-slot',()=>{if(!slot.disabled)choose(blank)}),blank={part,slot,tries:0,done:false};
  slot.lang='en';slot.setAttribute('aria-label','빈칸 '+(n+1)+': '+part.word.meaning);part.slot=slot;return blank;
 });
 let active=null;
 line.append(...parts.map(p=>p.slot||document.createTextNode(p.text)));
 function choose(blank){
  active=blank;ask.textContent=blank.part.word.meaning;
  for(const b of blanks){b.slot.classList.toggle('is-active',b===blank);b.slot.setAttribute('aria-pressed',String(b===blank))}
  if(level==='hard')write();
 }
 function fill(blank,said='맞았어요!'){
  blank.done=blank.slot.disabled=true;blank.slot.textContent=blank.part.text;blank.slot.dataset.passageWord='';blank.slot.classList.add('is-solved');blank.slot.removeAttribute('aria-label');
  status.textContent=said;
  const left=blanks.slice(blanks.indexOf(blank)).concat(blanks).find(b=>!b.done);
  if(left)return choose(left);
  blank.slot.classList.remove('is-active');ask.textContent='';work.replaceChildren();
  status.textContent='다 채웠어요! 소리 내어 읽어 보세요.';solved(line);
 }
 // The first letters are enough to recall the word without giving it away.
 function write(){
  const blank=active,row=make('form','scrap-lesson-write'),field=make('input'),show=button('정답 보기','secondary',()=>fill(blank,'정답을 읽어 보세요.'));
  field.lang='en';field.autocomplete='off';field.autocapitalize='off';field.spellcheck=false;field.maxLength=200;field.setAttribute('aria-label','빈칸에 들어갈 말');
  field.placeholder=blank.part.text.trim().split(/\s+/).map(w=>w[0]+'…').join(' ');show.hidden=blank.tries<2;
  row.onsubmit=e=>{
   e.preventDefault();if(!field.value.trim())return;
   if([blank.part.text,blank.part.word.expression].some(form=>plain(form)===plain(field.value))){
    fill(blank);work.querySelector('input')?.focus({preventScroll:true});return;
   }
   status.textContent='다시 써 보세요.';field.select();show.hidden=++blank.tries<2;
  };
  row.append(field,submitButton('확인','secondary'));work.replaceChildren(row,show);
 }
 if(level!=='hard'){
  const inside=blanks.map(b=>b.part.text),extra=[];
  // One word alone would be no choice.
  const wanted=Math.max(scrapBlankWrong[level],2-inside.length);
  for(const word of scrapShuffle(others)){
   if(extra.length>=wanted)break;
   if(/[A-Za-z]/.test(word.expression||'')&&![...inside,...extra].some(t=>scrapSameText(t,word.expression))&&!blanks.some(b=>scrapSameText(b.part.word.expression,word.expression)||scrapSameText(b.part.word.meaning,word.meaning)))extra.push(word.expression);
  }
  work.append(...scrapShuffle([...inside,...extra]).map(text=>{
   const b=button(text,'secondary',()=>{
    if(!active||active.done)return;
    if(scrapSameText(text,active.part.text)){b.disabled=true;b.classList.add('is-used');fill(active);return}
    // It may be the word of another blank, so it stays.
    b.classList.add('is-wrong');setTimeout(()=>b.classList.remove('is-wrong'),900);status.textContent='다시 골라 보세요.';
   });
   b.lang='en';return b;
  }));
 }
 if(level==='easy'&&cut.meaning)nodes.push(make('p','scrap-lesson-korean',cut.meaning));
 nodes.push(ask,work,status);choose(blanks[0]);
 return nodes;
}
function openScrapLesson(r){
 const cuts=scrapLessonCuts(r);
 if(!cuts.length||!canUseVocabulary()||!studioLearningInteractive())return;
 const owner=student.id,epoch=learningOpen(r.title,'scrap-lesson'),current=()=>epoch===learningEpoch&&student?.id===owner&&canUseVocabulary();
 // A lesson goes on at its own level; a new one starts at the level chosen last on this device.
 const chosen='studio-scrap-level';let level=r.lesson?.level;
 if(!r.lesson)try{level=localStorage.getItem(chosen)}catch{}
 level=scrapLevel(level);
 const quizSteps=list=>list.map(question=>({question,cut:question.cut}));let questions,whole;
 const prepare=()=>{questions=scrapQuestions(cuts,vocabItems,level,r.quiz);whole=[...cuts.map(cut=>({cut})),...quizSteps(questions)]};
 prepare();const place=scrapLessonPlace(r,cuts);
 // `steps` is the whole lesson, or only the missed words when they are tried again.
 let steps=whole,saving=Promise.resolve(),resumed=place.step>0,moved=false;
 for(const {question} of whole.slice(0,place.step))if(question){question.solved=true;question.missed=(r.lesson.missed||[]).includes(question.word.expression)}
 const kept=new Set(),wordKey=w=>scrapPlainText(w.expression).trim()+'='+w.meaning;
 const isKept=w=>kept.has(wordKey(w))||vocabItems.some(v=>wordKey({expression:v.expression||'',meaning:v.meaning})===wordKey(w));
 const root=make('div','scrap-lesson'),picture=make('div','scrap-lesson-picture'),panel=make('div','scrap-lesson-panel');
 const progress=make('div','scrap-lesson-progress'),bar=make('div','scrap-lesson-bar'),count=make('span','scrap-lesson-count'),content=make('div','scrap-lesson-content');
 bar.setAttribute('aria-hidden','true');bar.append(make('span'));progress.append(bar,count);
 const back=button('이전','secondary',()=>filling?show(at):at<steps.length?show(at-1):begin(whole)),next=button('','primary',()=>{if(at<steps.length)return canFill()?show(at,true):show(at+1);const missed=missedWords();missed.length?begin(quizSteps(missed)):begin(whole)}),nav=make('div','scrap-lesson-nav');
 const levels=make('div','scrap-lesson-levels');levels.setAttribute('role','group');levels.setAttribute('aria-label','난이도');
 for(const [key,name] of scrapLevels){const b=button(name,'secondary',()=>setLevel(key)),task=make('small','',scrapLevelTasks[key]);task.setAttribute('aria-hidden','true');b.append(make('br'),task);b.dataset.level=key;levels.append(b)}
 const hasQuiz=scrapHasQuiz(cuts,r.quiz);levels.hidden=!hasQuiz;
 nav.append(back,next);
 if(!hasQuiz&&r.whole_post){next.className='secondary';nav.append(scrapWholeButton(r.whole_post,r.title))}
 panel.append(progress,levels,content,nav);root.append(picture,panel);learningBody.append(root);
 let at=0,shownCut=null,filling=false;
 const canFill=()=>!filling&&!!steps[at]&&!steps[at].question&&scrapBlanks(steps[at].cut).length>0;
 const missedWords=()=>questions.filter(q=>q.missed);
 // On a passage the level shows at once, in its blanks. A question, or the end, starts that level's questions.
 function setLevel(key){
  const reading=steps===whole&&at<cuts.length;
  if(key===level){if(reading&&canFill())show(at,true);return}
  level=key;prepare();steps=whole;
  try{localStorage.setItem(chosen,key)}catch{}
  if(reading)show(at,scrapBlanks(cuts[at]).length>0);else show(cuts.length);
 }
 function begin(list){
  for(const {question} of list)if(question){question.solved=question.missed=false;question.options=scrapShuffle(question.options)}
  steps=list;show(0);
 }
 // Kept with the scrap, so another device goes on from the same place. A finished lesson stays finished.
 function remember(){
  if(steps!==whole||r.lesson?.done||!at||r.lesson?.total===whole.length&&r.lesson.step===at&&scrapLevel(r.lesson.level)===level)return;
  const done=at===whole.length,lesson={step:at,total:whole.length,done,level,missed:done?[]:missedWords().map(q=>q.word.expression),...(done?{}:{at:scrapLessonSteps(cuts,questions)[at]})};
  r.lesson=lesson;moved=true;
  // Practice goes on without a connection; the next step sends the place again.
  saving=saving.then(()=>updateNotebookItem(owner,r,'scrap_progress',{lesson})).catch(()=>{});
 }
 async function keepWord(word){
  const sentence=word.sentence?.replace(/\n/g,' '),item={expression:word.expression,meaning:word.meaning,...(sentence?{source_sentence:sentence}:{}),...notebookOrigin('toofish_scrap',r.id)};
  const result=local?saveLocalExcerpt('vocab',item):await api('studio/action',{...item,action:'vocab_add',account:owner});
  kept.add(wordKey(word));return !!result?.already_saved;
 }
 function wordCard(word){
  const card=make('div','scrap-lesson-word'),copy=make('div'),english=make('b','',word.expression);
  english.lang='en';copy.append(english,make('span','',word.meaning));
  const save=button('','secondary',async()=>{
   if(!current()||isKept(word))return;
   save.disabled=true;
   try{
    const already=await keepWord(word);
    if(!current())return;
    paint();card.dispatchEvent(new Event('wordkept',{bubbles:true}));notebookSavedNotice('vocab',already);
   }catch(e){if(current()){save.disabled=false;studioProblem(e.message)}}
  });
  function paint(){save.textContent=isKept(word)?'저장됨':'단어 저장';save.disabled=isKept(word);save.setAttribute('aria-label',word.expression+' '+save.textContent)}
  paint();card.append(copy,save);return card;
 }
 function reading({cut}){
  const words=(cut.words||[]).map(w=>({...w,sentence:cut.text})),english=make('p','scrap-lesson-english'),holder=make('div'),controls=[];
  english.lang='en';holder.setAttribute('aria-live','polite');
  const choose=word=>{for(const [b,w] of controls)b.setAttribute('aria-pressed',String(w===word));holder.replaceChildren(wordCard(word))};
  const pick=(text,word)=>{const b=button(text,'scrap-lesson-pick',()=>choose(word));b.lang='en';b.dataset.passageWord='';controls.push([b,word]);return b};
  const parts=scrapTextParts(cut.text||'',words);
  english.append(...parts.map(p=>p.word?pick(p.text,p.word):document.createTextNode(p.text)));
  if(cut.text)content.append(english);
  // A word written differently in the picture still gets its own button.
  const rest=words.filter(w=>!parts.some(p=>p.word===w));
  if(rest.length){const row=make('div','scrap-lesson-words');row.append(...rest.map(w=>pick(w.expression,w)));content.append(row)}
  let toggle=null;
  if(cut.meaning){
   const korean=make('p','scrap-lesson-korean',cut.meaning);korean.hidden=true;
   toggle=button('한국어 보기','secondary',()=>{korean.hidden=!korean.hidden;toggle.textContent=korean.hidden?'한국어 보기':'한국어 숨기기';toggle.setAttribute('aria-expanded',String(!korean.hidden))});
   toggle.setAttribute('aria-expanded','false');content.append(korean);
  }
  if(/[A-Za-z]/.test(cut.text||'')){
   const study=passagePractice(r.title,[english],{text:()=>cut.text,isCurrent:current});
   if(toggle)study.firstChild.prepend(toggle);
   content.append(study);
  }else if(toggle)content.append(toggle);
  if(words.length){content.append(holder);choose(parts.find(p=>p.word)?.word||words[0])}
  if(cut.tip)content.append(scrapTipView(cut.tip));
 }
 function fillIn({cut}){
  next.className='secondary';next.textContent='건너뛰기';
  content.append(...scrapBlanksView(cut,[...scrapLessonWords(cuts),...vocabItems],level,line=>{
   root.classList.remove('is-asking');next.className='primary';next.textContent=nextLabel();
   // The finished passage is ready to hear and shadow.
   if(/[A-Za-z]/.test(cut.text))content.append(passagePractice(r.title,[line],{text:()=>cut.text,isCurrent:current}));
  }));
 }
 const nextLabel=()=>at===steps.length-1?(steps===whole?'공부 마치기':'다시 풀기 마치기'):steps[at+1].question&&!steps[at].question?'퀴즈 풀기':'다음';
 function quiz({question}){
  next.disabled=!question.solved;
  content.append(...scrapQuizView(question,{solved:()=>{root.classList.remove('is-asking');next.disabled=false}}));
 }
 function finish(){
  const missed=missedWords(),entry=q=>({...q.word,expression:q.word.base,sentence:q.cut.text}),card=q=>wordCard(entry(q));
  content.append(make('h3','',missed.length?'틀린 단어 '+missed.length+'개':'공부를 마쳤어요'));
  if(!missed.length){content.append(...questions.map(card));return}
  const list=make('div','scrap-lesson-missed'),left=()=>missed.map(entry).filter(w=>!isKept(w));
  list.append(...missed.map(card));
  if(left().length){
   const hint=make('p','scrap-lesson-hint','단어장에 저장하면 복습할 때 다시 나와요.');content.append(hint);
   if(left().length>1){
    const all=button('틀린 단어 모두 저장','secondary',async()=>{
     all.disabled=true;let added=0;
     try{for(const word of left())if(!await keepWord(word))added++}
     catch(e){if(current())studioProblem(e.message)}
     if(!current())return;
     list.replaceChildren(...missed.map(card));all.disabled=false;settle();
     if(added)savedNotice('단어 '+added+'개를 단어장에 추가했습니다');
    });
    const settle=()=>{all.hidden=left().length<2};
    list.addEventListener('wordkept',settle);content.append(all);
   }
  }
  content.append(list);
 }
 function show(step,fill=false){
  if(!current()||step<0||step>steps.length)return;
  const focused=root.contains(document.activeElement);
  stopPractice();disposeInlineStudy(content);content.replaceChildren();at=step;filling=fill;next.disabled=false;next.className=!hasQuiz&&r.whole_post?'secondary':'primary';
  const item=steps[at],cut=item?.cut||cuts.at(-1);
  if(cut!==shownCut){shownCut=cut;const img=scrapSlidePicture(r,cut,r.title);img.loading='eager';picture.replaceChildren(img)}
  bar.firstChild.style.width=Math.min(at+1,steps.length)/steps.length*100+'%';
  count.textContent=item?(steps!==whole?'다시 풀기 ':item.question?'퀴즈 ':filling?'빈칸 ':'읽기 ')+(at+1)+' / '+steps.length:'완료';
  back.textContent=item?'이전':'처음부터 다시';back.hidden=item?!at&&!filling:!missedWords().length;
  // The picture is lettered with its own answer, so it stays covered until the question is solved.
  root.classList.toggle('is-quiz',!!item?.question||filling);
  for(const b of levels.children)b.setAttribute('aria-pressed',String(b.dataset.level===level));
  root.classList.toggle('is-asking',filling||!!item?.question&&!item.question.solved);
  next.textContent=!item?(missedWords().length?'틀린 단어 다시 풀기':'처음부터 다시'):canFill()?'빈칸 채우기':nextLabel();
  if(!item)finish();else if(item.question)quiz(item);else if(filling)fillIn(item);else reading(item);
  if(resumed){
   resumed=false;const line=make('div','scrap-lesson-resume');
   line.append(make('span','','지난번에 이어서 시작해요.'),button('처음부터','secondary',()=>begin(whole)));content.prepend(line);
  }
  remember();
  content.tabIndex=-1;content.setAttribute('aria-label',count.textContent);
  if(focused){content.focus({preventScroll:true});learningDialog.scrollTop=0}
 }
 // The lists behind the dialog show the new words and the place once it closes.
 learningDialog.addEventListener('close',()=>{if(kept.size||moved)void saving.then(()=>{if(student?.id===owner)return loadVocabulary()}).catch(()=>{})},{once:true});
 show(place.step);
}
// A kept picture as one short row: picture, title, progress and 공부하기. Everything else waits behind ⋯.
function scrapSlideCard(entry,r,detail,{save,remove}){
 const slide=r.slide||r.slides?.[0]||{page:1},cuts=scrapLessonCuts(r),copy=make('div','scrap-card-copy'),row=make('div','scrap-card-actions');
 const ready=cuts.length&&canUseVocabulary()&&studioLearningInteractive(),words=scrapLessonWords(cuts).length;
 const whole=r.whole_post&&!scrapHasQuiz(cuts,r.quiz)&&canUseVocabulary()&&studioLearningInteractive();
 copy.append(make('h3','',r.title));
 if(whole)copy.append(make('p','scrap-card-state','그림 1장'));
 else if(cuts.length)copy.append(make('p','scrap-card-state',(words?'단어 '+words+'개 · ':'')+scrapLessonPlace(r,cuts).text));
 if(whole)row.append(scrapWholeButton(r.whole_post,r.title));
 else if(ready){
  const start=button('공부하기','primary scrap-lesson-start',()=>openScrapLesson(r));
  start.setAttribute('aria-label',r.title+' 공부하기');row.append(start);
 }
 // The word notebook's own overflow menu, so both lists behave alike.
 const more=make('details','vocab-management'),menu=make('div','vocab-management-actions');
 more.append(studioMoreControl(make('summary'),r.title+' 관리','스크랩 관리'),menu);
 const editor=make('div','scrap-memo-editor'),field=make('textarea'),problem=make('p','message');
 editor.hidden=detail.hidden=true;field.value=r.memo||'';field.maxLength=1000;field.setAttribute('aria-label','스크랩 메모');problem.setAttribute('role','status');
 const shut=()=>{editor.hidden=true;more.querySelector('summary').focus({preventScroll:true})};
 editor.append(field,button('취소','secondary',()=>{field.value=r.memo||'';shut()}),button('저장','secondary',async e=>{
  const control=e.currentTarget;control.disabled=true;
  try{await save(field.value.trim(),shut)}catch(error){setStudioNotice(problem,error.message,'error')}finally{control.disabled=false}
 }),problem);
 const show=button('글 보기','secondary',()=>{detail.hidden=!detail.hidden;show.textContent=detail.hidden?'글 보기':'글 접기'});
 menu.append(show,button(r.memo?'메모 편집':'메모 추가','secondary',()=>{editor.hidden=false;field.focus()}),button('스크랩 삭제','danger',remove));
 const close=bindStudioDropdown(more,menu);
 menu.addEventListener('click',e=>{if(e.target.closest('button'))close(true)},{capture:true});
 row.append(more);copy.append(row);
 entry.classList.add('scrap-card');entry.replaceChildren(scrapSlidePicture(r,slide),copy);
 if(r.memo)entry.append(make('p','scrap-memo-preview',r.memo));
 entry.append(editor,detail);
}
// The practice of something already kept, wherever its button stands.
async function openKeptScrap(match){
 const owner=student?.id;
 try{
  await loadVocabulary();
  if(student?.id!==owner)return;
  const kept=scrapItems.find(match);
  if(kept)openScrapLesson(kept);else centerNotice('스크랩에서 찾을 수 없어요. 페이지를 새로고침해 주세요.');
 }catch(e){studioProblem(e.message)}
}
// Right after a scrap is kept, its practice is one tap away.
// `post` comes with a single kept picture: the notice says so, and a picture without words leads to the whole post.
function scrapKeptNotice(slides,match,post=null){
 const owner=student?.id,said=post?'이 그림 1장을 스크랩했어요':'스크랩에 추가되었습니다';
 if(post&&!local&&studioLearningInteractive()&&!scrapLessonWords(slides).length&&scrapLessonWords(post.slides).length)
  return studioToast(said,scrapWholeButton(post.id,post.title,''));
 if(!scrapLessonCuts({slides}).length||!studioLearningInteractive())return notebookSavedNotice('scrap');
 const start=button('공부하기','',async()=>{
  $('#studioToast').classList.remove('show');
  await openKeptScrap(match);
 });
 studioToast(said,start);
}
