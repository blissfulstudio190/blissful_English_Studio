// Shared content study: read, optional shadowing, recall, application and review.
// Keep stable cut/word anchors across transient stages for legacy saved progress.
// The pictures' words come from the saved scrap (studio_post_slides.py), so no lettering is read from an image.
const SCRAP_LESSON_QUESTIONS=5;
// Automatic exercises use recall, not unrelated words guessed as distractors.
// Teacher-authored choices are retained; default practice gradually removes support.
const scrapLevelTasks={easy:'뜻 · 선택',normal:'문맥 · 입력',hard:'문장 · 말하기'};
const scrapLevels=[['easy','쉬움'],['normal','보통'],['hard','어려움']];
const scrapLevel=value=>scrapLevels.some(([key])=>key===value)?value:'normal';
// A post with a PDF and no pictures is studied from the passages chosen from it (studio_pdf_study.py).
function scrapLessonCuts(r){
 const structured=r.slides?.length?r.slides:r.slide?[r.slide]:r.pdf_cuts||[];
 if(structured.length)return structured.filter(s=>s.text||s.words?.length).map(cut=>({ ...cut,words:scrapMappedWords(cut)}));
 // A text/video post or saved excerpt without a prepared vocabulary list still supports comprehension.
 // Use only the supplied English text, not invented captions or guessed translations.
 const source=[r.text||r.content,...(r.cards||[]).map(c=>c.text)].filter(Boolean).join('\n');
 const english=[...new Set(source.replace(/https?:\/\/[^\s]+/g,'').split(/\n+|(?<=[.!?])\s+/)
  .map(s=>s.trim()).filter(s=>/[A-Za-z]{2}/.test(s)&&!/[가-힣ㄱ-ㅎㅏ-ㅣ]/.test(s)))];
 const passages=[];
 for(const sentence of english){
  if(passages.length&&passages.at(-1).length+sentence.length<600)passages[passages.length-1]+=' '+sentence;
  else passages.push(sentence);
 }
 return passages.slice(0,20).map((text,i)=>({id:'text:'+i,text,words:[],textOnly:true,activity:'read'}));
}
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
 const open=!saved.done&&saved.step>0&&(saved.at?steps.includes(saved.at):saved.total===total&&saved.step<total);
 // A removed stale vocabulary anchor restarts only the review portion, not the reading.
 const reviewFallback=!saved.done&&saved.at&&!steps.includes(saved.at)&&saved.step>=cuts.length&&total>cuts.length;
 const step=reviewFallback?cuts.length:!open?0:saved.at?Math.max(0,steps.indexOf(saved.at,saved.step<cuts.length?0:cuts.length)):saved.step;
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
// A caption is authoritative for its own scene. Preserve glossary-only cuts and
// saved notebook records; never attach absent vocabulary to a different scene.
function scrapMappedWords(cut){
 const words=(cut.words||[]).filter(w=>typeof w.expression==='string'&&w.expression.trim());
 return cut.text?.trim()?words.filter(w=>scrapWordSpot(cut.text,w.expression)):words;
}
function scrapChoiceQuestion(question,cut,words){
 const answer=question.word.expression,base=question.word.base;
 const candidates=[...words.map(w=>w.expression),...((cut.text||'').match(/[A-Za-z][A-Za-z'-]{2,}/g)||[])];
 const wrong=[...new Map(candidates.filter(w=>!scrapWordSpot(w,answer)&&!scrapWordSpot(w,base)&&!scrapWordSpot(answer,w))
  .map(w=>[scrapPlainText(w),w])).values()].slice(0,3);
 return wrong.length?{...question,kind:'choice',wrong,options:scrapShuffle([answer,...wrong])}:question;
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
// Mask every occurrence, including inflected repeats. Never show a second copy of the target,
// or accept a question whose answer is absent from the supplied source.
function scrapQuestionMask(sentence,answer,base=answer){
 const spans=[];let from=0;
 while(from<sentence.length){
  const tail=sentence.slice(from),spot=scrapWordSpot(tail,answer),other=scrapWordSpot(tail,base);
  const match=[spot,other].filter(Boolean).sort((a,b)=>a.start-b.start||b.end-a.end)[0];
  if(!match)break;
  spans.push({start:from+match.start,end:from+match.end});from+=match.end;
 }
 return spans;
}
function scrapWrittenQuestion({kind,sentence='',answer,hint='',wrong=[],base=answer},cut,level){
 const spans=scrapQuestionMask(sentence,answer,base);
 // An invalid old/manual question becomes a glossary recall rather than leaking the answer.
 const source=spans.length?sentence:'',first=spans[0],last=spans.at(-1);
 const safeHint=scrapQuestionMask(hint,answer,base).length?'':hint;
 const options=[...new Map(wrong.filter(w=>w.trim()&&!scrapSameText(w,answer)&&!scrapSameText(w,base))
  .map(w=>[scrapPlainText(w).trim(),w])).values()];
 const choice=kind==='choice'&&options.length>0&&!!(source||safeHint);
 return {word:{expression:answer,meaning:safeHint,definition:hint,base},cut,kind:choice?'choice':'type',sentence:source,wrong:options,
  spans,before:first?source.slice(0,first.start):'',after:last?source.slice(last.end):'',
  korean:'',level,options:choice?scrapShuffle([answer,...options]):[]};
}
// A teacher's explicitly written questions retain their order and choices. Automatic
// practice covers every unique expression, not just the first five in a long story.
function scrapQuestions(cuts,saved=[],level='normal',quiz=null){
 level=scrapLevel(level);
 if(quiz)return (quiz[level]||[]).flatMap(q=>{const cut=cuts.find(c=>c.id===q.slide);return cut?[scrapWrittenQuestion(q,cut,level)]:[]}).filter(q=>q.sentence||q.word.meaning);
 const words=scrapLessonWords(cuts);
 const sentences=cut=>String(cut.text||'').split(/\n+|(?<=[.!?])\s+/);
 const sentenceOf=word=>sentences(word.cut).find(s=>scrapWordSpot(s,word.expression))||'';
 const asked=[...words.filter(sentenceOf),...words.filter(word=>!sentenceOf(word))];
 return asked.map(word=>{
  const original=sentenceOf(word),alternate=cuts.filter(c=>c===word.cut||(c.words||[]).some(w=>scrapSameText(w.expression,word.expression)&&scrapSameText(w.meaning,word.meaning))).flatMap(sentences).find(s=>s!==original&&scrapWordSpot(s,word.expression));
  const sentence=alternate||original,spot=scrapWordSpot(sentence,word.expression),shown=spot?sentence.slice(spot.start,spot.end):word.expression;
  const question=scrapWrittenQuestion({kind:'type',sentence,answer:scrapSameText(shown,word.expression)?word.expression:shown,hint:word.meaning,wrong:[],base:word.expression},word.cut,level);
  return level==='easy'?scrapChoiceQuestion(question,word.cut,words):question;
 }).filter(q=>q.sentence||q.word.meaning);
}
// A cover often has a title and no words. Its level buttons would change nothing.
const scrapHasQuiz=(cuts,quiz)=>scrapLevels.some(([level])=>scrapQuestions(cuts,[],level,quiz).length);
// Keep a whole post, or find it kept already, and start its lesson. `control` is locked meanwhile, so it is kept once.
async function studyWholePost(postId,control,page=null){
 const owner=student?.id;if(control.disabled||!canUseVocabulary())return;
 control.disabled=true;
 try{
  await api('studio/action',{action:'daily_scrap_add',post_id:postId});
  if(student?.id!==owner)return;
  const post=dailyRows.find(p=>p.id===postId);
  if(post&&!post.scrapped){
   post.scrapped=true;
   // Update just the saved PDF. Rebuilding the feed resets active slides and playback.
   const card=[...$('#dailyPosts').children].find(el=>el.dataset.postId===postId);
   const actions=card?.querySelector(':scope.has-pdf-cover > .daily-actions');
   if(actions&&!actions.querySelector('.post-thanks-button')){
    const thanks=postThanksControl(post,true);
    if(thanks){actions.querySelector('.thanks-count')?.remove();actions.append(thanks)}
   }
  }
  $('#studioToast')?.classList.remove('show');
  await openKeptScrap(r=>r.post_id==='daily:'+postId,{page});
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
 const {word,sentence,spans,options,kind,level}=question,line=make('p','scrap-lesson-english'),status=make('p','scrap-lesson-status');
 line.lang='en';status.setAttribute('role','status');
 const blanks=[];let from=0;
 for(const spot of spans){
  line.append(document.createTextNode(sentence.slice(from,spot.start)));
  const blank=make('span','scrap-lesson-blank','빈칸');blanks.push([blank,sentence.slice(spot.start,spot.end)]);line.append(blank);from=spot.end;
 }
 if(sentence)line.append(document.createTextNode(sentence.slice(from)));
 else{const blank=make('span','scrap-lesson-blank','빈칸');blanks.push([blank,word.expression]);line.append(blank)}
 const ask=make('p','scrap-lesson-ask',sentence?(level==='hard'?'힌트 없이 문장에 맞는 형태를 써 보세요.':'문맥에 맞는 표현을 떠올려 보세요.'):'이 뜻에 맞는 영어 표현을 떠올려 보세요.');
 const meaning=make('p','scrap-lesson-korean',word.meaning);
 meaning.hidden=!!sentence&&level!=='easy'||!word.meaning;
 // An initial meaning for a standalone glossary question is the question, not assistance.
 const nodes=[ask,line,meaning],list=make('div','scrap-lesson-options'),tools=make('div','scrap-lesson-words');
 let hintLevel=0;
 const markMiss=()=>{question.missed=true;missed()};
 const solve=(revealed=false)=>{
  if(question.solved&&!revealed)return;
  question.solved=true;
  if(kind==='choice'||level==='easy'&&sentence&&word.meaning)markMiss();
  for(const [blank,text] of blanks){blank.textContent=text;blank.classList.add('is-solved')}
  meaning.textContent=word.definition||word.meaning;meaning.hidden=!meaning.textContent;
  if(sentence&&!scrapSameText(word.expression,word.base)){
   status.textContent+=(status.textContent?' ':'')+'문장 속 형태: '+word.expression+' · 기본형: '+word.base;
  }
  for(const control of list.querySelectorAll('input,button'))control.disabled=true;
  tools.hidden=true;solved();
 };
 const fieldHint=word.expression.trim().split(/\s+/).map(w=>w[0]+'…').join(' ');
 const hint=button('힌트','secondary',()=>{
  if(question.solved)return;
  markMiss();
  if(hintLevel++===0&&meaning.hidden&&word.meaning){meaning.hidden=false;status.textContent='뜻을 참고해 다시 떠올려 보세요.';return}
  status.textContent='첫 글자: '+fieldHint;hint.disabled=true;
 });
 const reveal=button('정답 보기','secondary',()=>{
  if(question.solved)return;
  markMiss();status.textContent='정답을 확인했어요. 나중에 다시 떠올려 보세요.';solve(true);
 });
 tools.append(hint,reveal);
 if(kind==='type'){
  const row=make('form','scrap-lesson-write'),field=make('input'),check=submitButton('확인','secondary');
  field.lang='en';field.autocomplete='off';field.autocapitalize='off';field.spellcheck=false;field.maxLength=200;field.setAttribute('aria-label','빈칸에 들어갈 말');
  field.placeholder='영어 표현 입력';
  row.onsubmit=e=>{
   e.preventDefault();if(question.solved||!field.value.trim())return;
   // A gap in a sentence requires its grammatical form; a gloss accepts the base form.
   if(scrapAnswerMatches(field.value,word.expression)||!sentence&&scrapAnswerMatches(field.value,word.base)){status.textContent='맞았어요!';solve();return}
   markMiss();status.textContent='다시 써 보세요. 문장의 형태도 확인해 보세요.';field.select();
  };
  row.append(field,check);list.append(row);
  if(question.solved)field.value=word.expression;
 }else list.append(...options.map(text=>{
  const b=button(text,'secondary',()=>{
   if(question.solved)return;
   const right=scrapSameText(text,word.expression);b.classList.add(right?'is-right':'is-wrong');
   if(right){status.textContent='맞았어요!';solve()}
   else{markMiss();b.disabled=true;status.textContent='다시 골라 보세요.'}
  });
  b.lang='en';if(question.solved&&scrapSameText(text,word.expression))b.classList.add('is-right');return b;
 }));
 nodes.push(list,tools,status);if(question.solved){question.solved=false;solve()}
 return nodes;
}
const scrapAnswerMatches=(a,b)=>{
 const plain=text=>scrapPlainText(text).replace(/\s+/g,' ').trim().replace(/[.!?,]+$/,'');
 return plain(a)===plain(b);
};
// What the teacher wrote about a passage (lesson-builder.js).
function scrapTipView(text){
 const box=make('div','scrap-lesson-word scrap-lesson-tip'),copy=make('div'),said=make('span','scrap-lesson-korean',text);copy.append(make('small','','설명'),said);box.append(copy);return box;
}
// The words a passage can ask for: those that stand in its text. A passage may be for reading only.
const scrapCanPractice=cut=>!!(cut.text?.trim()&&(cut.activity!=='read'||cut.textOnly)&&(cut.words?.length||/[.!?]/.test(cut.text)||cut.text.trim().split(/\s+/).length>4));
// Match only the current, exact source version. Never synthesize new questions locally.
function scrapBankLevel(cut,bank,level){
 const row=bank.get(cut?.id);
 return row?.source===cut.text&&row.levels?.[level]||null;
}
function scrapContentCheckpoints(cuts,bank,level){
 const eligible=cuts.flatMap((cut,index)=>scrapCanPractice(cut)?[{cut,index}]:[]);
 return new Map(eligible.flatMap(({cut,index},i)=>{
  const n=i+1,last=n===eligible.length;
  if(n%3!==0&&!last)return [];
  const q=scrapBankLevel(cut,bank,level);
  if(!q)return [];
  return [[index,{...q,discussion:n%6===0||last?q.discussion:''}]];
 }));
}
function scrapBlanks(cut){
 if(!scrapCanPractice(cut))return [];
 const matched=scrapTextParts(cut.text,cut.words||[]).filter(p=>p.word);
 if(matched.length)return matched;
 // No verified glossary: use one exact source token, not an invented translation
 // or unrelated imported word. These transient prompts never enter the notebook.
 const tokens=cut.text.match(/[A-Za-z][A-Za-z'-]{3,}/g)||[];
 const text=tokens.find(w=>!/^(that|there|this|with|from|have|were|they|their|will|what|when|then|which|would|could|should|about|been|them|some|into|your)$/i.test(w));
 return text?[{text,word:{expression:text,meaning:'',transient:true}}]:[];
}
// Guided retrieval uses one target at a time and the same safe question renderer.
function scrapBlanksView(cut,level,solved,missed=()=>{}){
 const holder=make('div','scrap-lesson-guided'),blanks=scrapBlanks(cut),count=make('p','scrap-lesson-hint');
 let index=0;
 const show=()=>{
  const part=blanks[index],baseQuestion=scrapWrittenQuestion({kind:'type',sentence:cut.text,answer:part.text,base:part.word.expression,hint:part.word.meaning|| (part.word.transient?cut.meaning||'':'' )},cut,level);
  const question=level==='easy'?scrapChoiceQuestion(baseQuestion,cut,cut.words||[]):baseQuestion;
  count.textContent='표현 연습 '+(index+1)+' / '+blanks.length;
  const advance=button(index===blanks.length-1?'표현 연습 마치기':'다음 표현','secondary',()=>{
   if(++index<blanks.length)return show();
   const line=make('p','scrap-lesson-english',cut.text);line.lang='en';
   holder.replaceChildren(line,make('p','scrap-lesson-status','다 채웠어요! 소리 내어 읽어 보세요.'));solved(line);
  });
  advance.disabled=true;
  holder.replaceChildren(count,...scrapQuizView(question,{missed:()=>{if(!part.word.transient)missed(part.word.expression)},solved:()=>{advance.disabled=false}}),advance);
 };
 show();return [holder];
}
function openScrapLesson(r,{page=null}={}){
 const focusedPage=Number.isInteger(page),cuts=scrapLessonCuts(r).filter(cut=>!focusedPage||cut.page===page);
 // A targeted page practice uses the same quiz and vocabulary actions, without overwriting whole-book progress.
 if(focusedPage)r={...r,lesson:null};
 if(!cuts.length||!canUseVocabulary()||!studioLearningInteractive())return;
 const owner=student.id,epoch=learningOpen(r.title,'scrap-lesson'),current=()=>epoch===learningEpoch&&student?.id===owner&&canUseVocabulary();
 // A lesson goes on at its own level; a new one starts at the level chosen last on this device.
 const chosen='studio-scrap-level:'+owner;let level=r.lesson?.level;
 if(!r.lesson)try{level=localStorage.getItem(chosen)}catch{}
 if(r.lesson?.done&&r.lesson.missed?.length)level=r.lesson.missed.length/Math.max(1,r.lesson.total-cuts.length)>.5?'easy':'normal';
 else if(r.lesson?.done&&r.lesson.level==='normal'&&r.lesson.total>cuts.length)level='hard';
 level=scrapLevel(level);
 const quizSteps=list=>list.map(question=>({question,cut:question.cut}));let questions,whole;
 const prepare=()=>{questions=scrapQuestions(cuts,vocabItems,level,r.quiz);whole=[...cuts.map(cut=>({cut})),...quizSteps(questions)]};
 prepare();const place=scrapLessonPlace(r,cuts);
 // `steps` is the whole lesson, or only the missed words when they are tried again.
 let steps=whole,saving=Promise.resolve(),resumed=place.step>0,moved=false,quickReturn=null;
 for(const {question} of whole.slice(0,place.step))if(question){question.solved=true;question.missed=(r.lesson.missed||[]).includes(question.word.expression)}
 const kept=new Set(),wordKey=w=>scrapPlainText(w.expression).trim()+'='+w.meaning;
 const isKept=w=>kept.has(wordKey(w))||vocabItems.some(v=>wordKey({expression:v.expression||'',meaning:v.meaning})===wordKey(w));
 const root=make('div','scrap-lesson'),picture=make('div','scrap-lesson-picture'),panel=make('div','scrap-lesson-panel');
 const progress=make('div','scrap-lesson-progress'),bar=make('div','scrap-lesson-bar'),count=make('span','scrap-lesson-count'),content=make('div','scrap-lesson-content');
 bar.setAttribute('aria-hidden','true');bar.append(make('span'));progress.append(bar,count);
 const back=button('이전','secondary',()=>{if(quickReturn!==null&&at===0){const resume=quickReturn;quickReturn=null;steps=whole;show(resume);return}
  if(phase==='shadow')return show(at);if(phase==='recall')return show(at,steps[at]?.cut.text?'shadow':'read');if(phase==='apply')return show(cuts.length-1,scrapCanPractice(cuts.at(-1))?'recall':'read');
  if(at===cuts.length&&steps===whole)return show(at,'apply');if(steps===whole&&at>0&&at<=cuts.length)return show(at-1,scrapCanPractice(cuts[at-1])?'recall':'read');return at<steps.length?show(at-1):begin(whole)}),
 next=button('','primary',()=>{if(phase==='apply')return show(at);if(at<steps.length){
  if(!steps[at].question){if(phase==='read'&&scrapCanPractice(steps[at].cut))return show(at,'shadow');if(phase==='shadow')return show(at,'recall');
   if(at===cuts.length-1&&steps===whole)return show(at+1,'apply')}
  return show(at+1)}
  if(quickReturn!==null){const resume=quickReturn;quickReturn=null;steps=whole;show(resume);return}const missed=questions.filter(needsReview);missed.length?begin(quizSteps(missed)):begin(whole)}),nav=make('div','scrap-lesson-nav');
 const levels=make('div','scrap-lesson-levels');levels.setAttribute('role','group');levels.setAttribute('aria-label','난이도');
 for(const [key,name] of scrapLevels){const b=button(name,'secondary',()=>setLevel(key)),task=make('small','',scrapLevelTasks[key]);task.setAttribute('aria-hidden','true');b.append(make('br'),task);b.dataset.level=key;levels.append(b)}
 const hasQuiz=scrapHasQuiz(cuts,r.quiz)||cuts.some(scrapCanPractice);levels.hidden=!hasQuiz;
 nav.append(back,next);
 if(!hasQuiz&&r.whole_post){next.className='secondary';nav.append(scrapWholeButton(r.whole_post,r.title))}
 panel.append(progress,levels,content,nav);root.append(picture,panel);learningBody.append(root);
 let at=0,shownCut=null,phase='read';
 const writingStages=new Map(),writingQuestionIndex=new Map(),drafts=new Map(),answerFeedback=new Map(),pendingFeedback=new Set(),feedbackViews=new Map();
 const bank=new Map(),postId=String(r.post_id||'').startsWith('daily:')?String(r.post_id).slice(6):'';
 let bankState=postId&&!local?'loading':'unavailable';
 const checkpoints=()=>scrapContentCheckpoints(cuts,bank,level);
 const bankLevel=cut=>scrapBankLevel(cut,bank,level);
 function paintBankCheckpoint(cut){
  const previous=content.querySelector?.('.scrap-bank-status');
  if(previous)previous.remove();
  const q=checkpoints().get(at);
  if(q?.translation)return;
  if(q&&!content.querySelector?.('.scrap-lesson-checkpoint')){contentCheckpoint(q,cut.text);return}
  if(!q&&scrapCanPractice(cut)&&!bankLevel(cut)){
   const row=bank.get(cut.id);
   content.append(make('p','scrap-lesson-hint scrap-bank-status',bankState==='loading'?'AI 문제를 불러오는 중…':row?.state==='failed'?'AI 문제를 준비하지 못했어요. 읽기 학습은 계속할 수 있어요.':bankState==='unavailable'?'이 콘텐츠의 AI 문제가 아직 없어요.':row?.state==='ready'?'이 난이도의 AI 문제가 없어요.':'AI 문제 준비 중 · 읽기를 계속할 수 있어요.'));
  }
 }
 if(postId&&!local)void (async()=>{
  try{
   const response=await api('learning/content-questions?post_id='+encodeURIComponent(postId));
   if(!current())return;
   for(const row of response.items||[])bank.set(row.id,row);
   bankState='ready';
  }catch{if(!current())return;bankState='unavailable'}
  if(phase==='read'&&steps===whole&&steps[at]?.cut){paintBankCheckpoint(steps[at].cut);if(!content.querySelector?.('.content-scene-actions'))content.append(sceneActions(steps[at].cut))}
  if(phase==='recall'&&steps===whole&&bankLevel(steps[at]?.cut||{})?.translation)show(at,'recall');
 })();
 const missedWords=()=>questions.filter(q=>q.missed);
 const guidedMissed=new Set(r.lesson?.missed||[]);
 // Read/support does not count as independent long-term memory. Only 5R's delayed
 // review schedule can advance that evidence after the student saves an expression.
 const markGuided=expression=>{if(!guidedMissed.has(expression)){guidedMissed.add(expression);remember()}};
 const needsReview=q=>q.missed||guidedMissed.has(q.word.base);

 // Change the difficulty on the reading screen without jumping into another scene.
 function setLevel(key){
  if(quickReturn!==null){const resume=quickReturn;quickReturn=null;steps=whole;at=resume;}
  const reading=steps===whole&&at<cuts.length;
  if(key===level)return;
  level=key;prepare();steps=whole;
  try{localStorage.setItem(chosen,key)}catch{}
  if(reading)show(at,phase);else show(cuts.length,phase==='apply'?'apply':'read');
 }
 function quickReview(){
  if(!questions.length)return;
  quickReturn=at;
  const weak=questions.filter(needsReview),selected=[...weak,...questions.filter(q=>!weak.includes(q))].slice(0,5);
  steps=quizSteps(selected.map(q=>({...q,kind:'type',level:'hard',solved:false,missed:false})));
  show(0);
 }
 function begin(list){
  if(list===whole){prepare();list=whole;}
  for(const {question} of list)if(question){guidedMissed.delete(question.word.base);guidedMissed.delete(question.word.expression);question.solved=question.missed=false;question.options=scrapShuffle(question.options);if(list!==whole){question.kind='type';question.level='hard'}}
  steps=list;show(0);
 }
 // Kept with the scrap, so another device goes on from the same place. A finished lesson stays finished.
 function remember(){
  if(focusedPage||quickReturn!==null)return;
  const done=at===steps.length&&phase!=='apply';
  if(phase==='apply'||steps!==whole&&!done||r.lesson?.done&&!done||!at)return;
  const lesson={step:done?whole.length:at,total:whole.length,done,level,missed:[...new Set([...missedWords().map(q=>q.word.expression),...guidedMissed])].slice(0,120),...(done?{}:{at:scrapLessonSteps(cuts,questions)[at]})};
  if(JSON.stringify(r.lesson)===JSON.stringify(lesson))return;
  r.lesson=lesson;moved=true;
  // Practice goes on without a connection; the next step sends the place again.
  saving=saving.then(()=>updateNotebookItem(owner,r,'scrap_progress',{lesson})).catch(()=>{
   if(current())studioProblem('학습 기록을 저장하지 못했어요. 연결을 확인하고 다시 진행해 주세요.');
   if(r.lesson===lesson)r.lesson=null;
  });
 }
 async function keepWord(word){
  const sentence=word.sentence?.replace(/\n/g,' ').slice(0,1000),item={expression:word.expression,meaning:word.meaning,...(sentence?{source_sentence:sentence}:{}),...notebookOrigin('toofish_scrap',r.id)};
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
 function attachContentFeedback(group,field,key,question,source,evidenceText,discussion,kind=null){
   if(local||!source?.trim())return;
    const status=make('p','scrap-lesson-status'),result=make('div','scrap-lesson-reflect');
    status.setAttribute('role','status');result.hidden=true;
    const stage=phase,visible=()=>current()&&phase===stage&&content.contains(group);
    const paint=()=>{
     const response=answerFeedback.get(key),original=field.value.trim();
     correct.disabled=!original||pendingFeedback.has(key)||response?.original===original;
     result.replaceChildren();result.hidden=!response||response.original!==original;
     if(result.hidden)return;
     const before=make('p','',response.original),after=make('p','',response.corrected);before.lang=after.lang='en';
     result.append(make('strong','','내가 쓴 글'),before,make('strong','','다듬은 글'),after,
      make('strong','',kind==='question'?'질문 표현 피드백':kind==='translation'?'원문 의미 전달 피드백':discussion?'의견 및 근거 피드백':'내용 이해 피드백'),make('p','',response.content_feedback),
      make('strong','','Learning Points'),studioFeedbackList(response.feedback));
     if(r.id&&response.corrected!==response.original&&response.feedback.includes('[필수 교정]')){
      const save=button(response.saved?'오답 저장됨':'My Mistakes에 저장','secondary',async()=>{
       save.disabled=true;
       try{
        await api('learning/mistakes',{action:'add',account:owner,source_kind:'toofish_scrap',source_id:r.id,before:response.original,after:response.corrected,explanation:response.feedback.slice(0,1000)});
        response.saved=true;if(visible())save.textContent='오답 저장됨';
       }catch(e){if(visible()){save.disabled=false;setStudioNotice(status,e.message,'error')}}
      });save.disabled=!!response.saved;result.append(save);
     }
    };
    const correct=button('AI 교정','secondary',async()=>{
     if(!visible()||pendingFeedback.has(key)||!field.value.trim())return;
     const original=field.value.trim();pendingFeedback.add(key);paint();
     const same=()=>visible()&&field.value.trim()===original;
     try{
      if(!await requestStudyNotice('contentCorrection',{current:same})||!same())return;
      setStudioNotice(status,'교정 중…','info');
      const response=await api('learning/content-writing',{kind:kind||(discussion?'discussion':'comprehension'),...(kind?{level}:{}),original,question,source:source.slice(Math.max(0,source.indexOf(evidenceText)-500)).slice(0,3000),consent:true});
      if(!same())return;
      answerFeedback.set(key,{...response,original});setStudioNotice(status,'교정 완료 · 직접 다시 써 보세요.','success');
     }catch(e){if(same())setStudioNotice(status,e.message,'error')}
     finally{pendingFeedback.delete(key);if(visible()&&!same())setStudioNotice(status);feedbackViews.get(key)?.()}
    });
    const previousInput=field.oninput;
    field.oninput=()=>{previousInput();setStudioNotice(status);paint()};
    group.append(correct,status,result);feedbackViews.set(key,()=>{if(visible())paint()});paint();
 }
 function contentCheckpoint(checkpoint,source){
  const box=make('section','scrap-lesson-checkpoint');
  const add=(title,question,key,discussion=false)=>{
   const group=make('div','scrap-lesson-reflect'),heading=make('h3','',title),prompt=make('p','scrap-lesson-ask',question),field=make('textarea');
   prompt.lang='en';field.lang='en';field.rows=3;field.maxLength=1500;field.placeholder=discussion?'Share your opinion in English.':'Write a complete English sentence.';
   field.setAttribute('aria-label',discussion?'Discussion 영어 답변':'내용 이해 영어 답변');field.value=drafts.get(key)||'';
   const guidance=make('p','scrap-lesson-hint',discussion?(level==='easy'?'I think … because …':level==='hard'?'Support your opinion with a reason and a concrete example.':'Write your opinion and explain why.'):(level==='easy'?'원문을 참고해 완전한 영어 문장으로 답해 보세요.':'핵심 내용을 자신의 영어 문장으로 정리해 보세요.'));
   group.append(heading,prompt);
   if(!discussion&&level==='easy'&&checkpoint.distractors?.length){
    const choices=make('div','scrap-lesson-options'),choiceStatus=make('p','scrap-lesson-status');
    choiceStatus.setAttribute('role','status');
    for(const option of scrapShuffle([checkpoint.answer,...checkpoint.distractors])){
     const choose=button(option,'secondary',()=>{
      choiceStatus.textContent=option===checkpoint.answer?'맞았어요! 이제 영어 문장으로 답해 보세요.':'원문을 다시 참고해 보세요.';
      choose.classList.add(option===checkpoint.answer?'is-right':'is-wrong');
      if(option!==checkpoint.answer)choose.disabled=true;
      else for(const b of choices.querySelectorAll('button'))b.disabled=true;
     });choices.append(choose);
    }
    group.append(choices,choiceStatus);
   }
   group.append(field,guidance);
   const evidence=make('p','scrap-lesson-hint');evidence.hidden=true;
   const compare=button('답변 확인','secondary',()=>{
    evidence.textContent='원문 근거: '+checkpoint.evidence+' · 예시 답변: '+checkpoint.answer;
    evidence.hidden=false;compare.setAttribute('aria-expanded','true');
   });
   compare.setAttribute('aria-expanded','false');compare.disabled=!field.value.trim();
   field.oninput=()=>{drafts.set(key,field.value);compare.disabled=!field.value.trim();evidence.hidden=true;compare.setAttribute('aria-expanded','false')};
   if(!discussion)group.append(compare,evidence);
   if(checkpoint.translation&&r.id)group.append(questionSaves(question,'', {text:source},'독해 질문'));
   attachContentFeedback(group,field,key,question,source,checkpoint.evidence,discussion);
   box.append(group);
  };
  add('Comprehension',checkpoint.question,'comprehension:'+at+':'+level);
  if(checkpoint.discussion)add('Discussion',checkpoint.discussion,'discussion:'+at+':'+level,true);
  content.append(box);
 }
 function reading({cut}){
  const words=(cut.words||[]).map(w=>({...w,sentence:cut.text})),english=make('p','scrap-lesson-english'),holder=make('div'),controls=[];
  english.lang='en';holder.setAttribute('aria-live','polite');
  const choose=word=>{for(const [b,w] of controls)b.setAttribute('aria-pressed',String(w===word));holder.replaceChildren(wordCard(word))};
  const pick=(text,word)=>{const b=button(text,'scrap-lesson-pick',()=>choose(word));b.lang='en';b.dataset.passageWord='';controls.push([b,word]);return b};
  const parts=scrapTextParts(cut.text||'',words);
  english.append(...parts.map(p=>p.word?pick(p.text,p.word):document.createTextNode(p.text)));
  if(cut.text)content.append(english);
  // Show only scene-matched expressions; glossary-only cuts retain their word list.
  const rest=cut.text?.trim()?[]:words.filter(w=>!parts.some(p=>p.word===w));
  if(rest.length){const row=make('div','scrap-lesson-words');row.append(...rest.map(w=>pick(w.expression,w)));content.append(row)}
  if(cut.meaning){
   const korean=make('p','scrap-lesson-korean',cut.meaning);korean.hidden=true;
   const toggle=button('한국어 보기','secondary scrap-translation-toggle',()=>{korean.hidden=!korean.hidden;toggle.textContent=korean.hidden?'한국어 보기':'한국어 숨기기';toggle.setAttribute('aria-expanded',String(!korean.hidden))});
   toggle.setAttribute('aria-expanded','false');content.append(toggle,korean);
  }
  if(words.length){content.append(holder);choose(parts.find(p=>p.word)?.word||words[0])}
  if(cut.tip)content.append(scrapTipView(cut.tip));
  paintBankCheckpoint(cut);
  if(postId)content.append(sceneActions(cut));
  if(at===0&&questions.length)content.append(button('빠른 복습 · 최대 5개','secondary',quickReview));
 }
 function shadow({cut}){
  const line=make('p','scrap-lesson-english',cut.text);line.lang='en';content.append(line);
  content.append(passagePractice(r.title,[line],{text:()=>cut.text,isCurrent:current}));
  content.append(make('p','scrap-lesson-hint','따라 말하기를 연습하거나 다음 단계로 건너뛸 수 있어요.'));
 }
 function reflection(cut,apply=false){
  const practice=make('div','scrap-lesson-reflect'),prompt=make('p','scrap-lesson-ask',bankLevel(cut)?.speaking||(apply?'Use what you learned to describe a situation from your own life.':'Without looking, retell the passage in your own words.'));
  const field=make('textarea'),key=(apply?'apply:':'recall:')+cut.id+':'+level;
  field.rows=3;field.maxLength=1500;field.lang='en';field.setAttribute('aria-label',apply?'나의 영어 표현':'기억한 영어 문장');field.placeholder='영어로 직접 쓰거나 소리 내어 말해 보세요.';
  field.value=drafts.get(key)||'';field.oninput=()=>drafts.set(key,field.value);
  practice.append(prompt,field,make('p','scrap-lesson-hint','자동 채점하지 않아요. 의미와 문법을 직접 확인해 보세요.'));
  if(!apply){
   const compare=button('원문과 비교','secondary',()=>{
    const original=make('p','scrap-lesson-english',cut.text);original.lang='en';practice.append(original);compare.disabled=true;
    root.classList.remove('is-asking');
   });practice.append(compare);
  }
  if(bankLevel(cut))attachContentFeedback(practice,field,key,prompt.textContent,cut.text,bankLevel(cut).evidence,apply);
  content.append(practice);
 }

 // Explicit, member-owned saves reuse the notebook routes, never the AI provider.
 function sceneSave(label,action,data){
  const save=button(label,'secondary',async()=>{
   if(!current()||save.disabled)return;
   save.disabled=true;
   try{await api('studio/action',{action,account:owner,...data});moved=true;if(current())save.textContent='저장됨'}
   catch(e){if(current()){save.disabled=false;studioProblem(e.message)}}
  });return save;
 }
 function sceneActions(cut){
  const row=make('div','board-actions content-scene-actions');
  const words=(cut.words||[]).map(w=>({...w,sentence:cut.text}));
  if(words.length){
   const add=button('이 장 단어장 추가','secondary',async()=>{
    add.disabled=true;
    try{for(const word of words){if(!current())return;if(!isKept(word))await keepWord(word)}if(current())add.textContent='단어 저장됨'}
    catch(e){if(current()){add.disabled=false;studioProblem(e.message)}}
   });row.append(add);
  }
  if(postId&&!cut.page&&!cut.textOnly)row.append(sceneSave('이 장 스크랩','slide_scrap_add',{post_id:postId,slide_id:cut.id}));
  else if(cut.text?.length<=4000)row.append(sceneSave('이 장 스크랩','scrap_excerpt',{title:r.title.slice(0,160),text:cut.text,...notebookOrigin('toofish_scrap',r.id)}));
  return row;
 }
 function writingHint(cut,q){
  if(level==='hard')return q.writing_hints.join(' · ');
  const spans=q.writing_hints.flatMap(hint=>{const start=scrapWordAt(cut.text,hint);return start<0?[]:[{start,end:start+hint.length}]}).sort((a,b)=>a.start-b.start);
  let end=0,masked='';
  for(const span of spans){if(span.start<end)continue;masked+=cut.text.slice(end,span.start)+'____';end=span.end}
  return end?masked+cut.text.slice(end):'힌트를 준비하지 못했어요.';
 }
 function independentWriting(cut,q){
  const stageKey=cut.id+':'+level,stage=writingStages.get(stageKey)||0;
  const prompts=[q.personal_prompt,...(q.alternate_prompts||[])],models=[q.personal_question,...(q.alternate_questions||[])];
  const questionIndex=writingQuestionIndex.get(stageKey)||0,questionId=stageKey+':'+questionIndex;
  const korean=prompts[questionIndex],model=models[questionIndex];
  const group=make('div','scrap-lesson-reflect'),field=make('textarea'),questionKey='personal-question:'+questionId;
  const ownQuestion=(drafts.get(questionKey)||'').trim();
  const task=stage===0?'translation':stage===1?'question':'personal';
  const key=stage===0?'original-writing:'+cut.id:stage===1?questionKey:'personal-answer:'+questionId;
  const prompt=stage===0?q.translation:stage===1?korean:ownQuestion;
  const feedbackKey=key+':'+level;
  group.append(make('h3','',['Original Writing','Make a Question','Personal Response'][stage]));
  if(stage>0&&prompts.length>1)group.append(make('p','scrap-lesson-hint','질문 '+(questionIndex+1)+' / '+prompts.length));
  group.append(make('p','scrap-lesson-ask',prompt));
  field.rows=4;field.maxLength=1500;field.lang='en';field.value=drafts.get(key)||'';
  field.placeholder='Write in English…';field.setAttribute('aria-label',['원문 영작','나에 관한 영어 질문','나의 경험 영어 답변'][stage]);
  const actions=make('div','board-actions'),hint=make('p','scrap-lesson-hint'),reference=make('p','scrap-lesson-english');
  hint.hidden=reference.hidden=true;
  if(stage===0){
   const help=button('힌트','secondary',()=>{hint.hidden=!hint.hidden;hint.textContent=hint.hidden?'':writingHint(cut,q);help.setAttribute('aria-expanded',String(!hint.hidden))});
   help.setAttribute('aria-expanded','false');actions.append(help);
  }
  const compare=button(stage===0?'원문과 비교':'예시 질문 보기','secondary',()=>{
   reference.textContent=stage===0?cut.text:model;reference.hidden=false;
   if(stage===1&&!group.querySelector?.('.content-question-save'))group.append(questionSaves(model,korean,cut,'예시 질문'));
  });
  compare.disabled=!field.value.trim();
  if(stage!==2)actions.append(compare);
  const move=button(stage===0?'다음 · 질문 만들기':'다음 · 나의 답변','primary',()=>{
   if(!field.value.trim())return;writingStages.set(stageKey,stage+1);show(at,'recall');
  });
  move.disabled=!field.value.trim();
  field.oninput=()=>{if(stage===1&&drafts.get(key)!==field.value)answerFeedback.delete('personal-answer:'+questionId+':'+level);drafts.set(key,field.value);compare.disabled=move.disabled=!field.value.trim();reference.hidden=true;group.querySelector?.('.content-question-save')?.remove()};
  group.append(field,actions,hint,reference);
  attachContentFeedback(group,field,feedbackKey,prompt,cut.text,q.evidence,stage===2,task);
  if(stage>0&&prompts.length>1)group.append(button('다른 질문 만들어 보기','secondary',()=>{writingQuestionIndex.set(stageKey,(questionIndex+1)%prompts.length);writingStages.set(stageKey,1);show(at,'recall')}));
  if(stage>0)group.append(button('이전 영작 단계','secondary',()=>{writingStages.set(stageKey,stage-1);show(at,'recall')}));
  if(stage<2){group.append(move);next.textContent='이 장 영작 건너뛰기'}
  if(stage===2&&ownQuestion){
   group.append(questionSaves(ownQuestion,korean,cut,'내 질문'));
   personalSpeaking(group,field,ownQuestion);
   const checkpoint=checkpoints().get(at);
   if(checkpoint)contentCheckpoint({...checkpoint,distractors:[]},cut.text);
  }
  content.prepend(group);
 }
 function personalSpeaking(group,field,question){
  const area=make('div','scrap-lesson-reflect content-personal-speaking');
  let study=null;
  const launch=button('내 질문과 답변 말하기','secondary',()=>{
   if(!current()||!field.value.trim())return;
   if(study){reset();return}
   const questionLine=make('p','scrap-lesson-ask',question),answerLine=make('p','scrap-lesson-ask',field.value.trim());
   questionLine.lang=answerLine.lang='en';
   const target=question+'\n'+field.value.trim();
   study=passagePractice('내 질문과 답변',[questionLine,answerLine],{text:()=>target,isCurrent:()=>current()&&content.contains(group)});
   area.append(questionLine,answerLine,study);
   launch.textContent='말하기 연습 닫기';launch.setAttribute('aria-expanded','true');
  });
  function reset(){
   if(study){study.closePractice?.();disposeInlineStudy(area);study=null}
   area.replaceChildren(launch);launch.textContent='내 질문과 답변 말하기';launch.setAttribute('aria-expanded','false');
   launch.disabled=!field.value.trim();
  }
  const previous=field.oninput;
  field.oninput=()=>{previous?.();reset()};
  launch.setAttribute('aria-expanded','false');launch.disabled=!field.value.trim();
  area.append(launch);group.append(area);
 }
 function questionSaves(expression,meaning,cut,label='질문'){
  const row=make('div','board-actions content-question-save');
  if(expression.length<=200)row.append(sceneSave(label+' 단어장 추가','vocab_add',{expression,meaning,source_sentence:cut.text.slice(0,1000),...notebookOrigin('toofish_scrap',r.id)}));
  row.append(sceneSave(label+' 스크랩','scrap_excerpt',{title:r.title.slice(0,160),text:expression+'\n'+meaning,...notebookOrigin('toofish_scrap',r.id)}));
  return row;
 }
 function fillIn({cut}){
  if(!cut.text?.trim()){content.append(make('p','scrap-lesson-ask','이 표현들은 마지막 복습에서 연습해 보세요.'));return}
  const generated=bankLevel(cut);
  if(generated?.translation){independentWriting(cut,generated);return}
  if(postId&&!generated){
   content.append(make('p','scrap-lesson-hint','AI 영작 문제 준비 중 · 다음 장면으로 이동하거나 마지막 단어 복습을 이용해 주세요.'));
   if(cut.meaning){
    const box=make('div','scrap-lesson-reflect'),field=make('textarea'),key='original-writing:'+cut.id;
    box.append(make('h3','','Original Writing'),make('p','scrap-lesson-ask',cut.meaning));field.value=drafts.get(key)||'';field.rows=4;field.maxLength=1500;field.setAttribute('aria-label','원문 영작');field.oninput=()=>drafts.set(key,field.value);box.append(field);
    attachContentFeedback(box,field,key+':'+level,cut.meaning,cut.text,'',false,'translation');content.append(box);
   }
   // Only matched glossary entries may supply drills while the bank is pending.
   if(level==='hard'||!scrapTextParts(cut.text,cut.words||[]).some(part=>part.word))return;
  }
  if(level==='hard'){reflection(cut);return}
  if(!generated){
   // Existing authored vocabulary drills stay available; never invent a new AI question.
   if(!(cut.words||[]).length){reflection(cut);return}
   content.append(make('p','scrap-lesson-hint','기존 단어 복습'));
   next.className='secondary';next.textContent='건너뛰기';
   content.append(...scrapBlanksView(cut,level,()=>{
    root.classList.remove('is-asking');next.className='primary';next.textContent=at===cuts.length-1?'다음 · Apply':'다음 · Read & Understand';
   },markGuided));return;
  }
  const base=(cut.words||[]).find(w=>scrapWordSpot(generated.blank,w.expression))?.expression||generated.blank;
  const question=scrapWrittenQuestion({kind:level==='easy'?'choice':'type',sentence:cut.text,answer:generated.blank,base:generated.blank,hint:generated.hint,wrong:generated.blank_distractors},cut,level);
  if(!question.spans.length){reflection(cut);return}
  next.className='secondary';next.textContent='건너뛰기';
  content.append(...scrapQuizView(question,{missed:()=>{if((cut.words||[]).some(w=>w.expression===base))markGuided(base)},solved:()=>{
   root.classList.remove('is-asking');next.className='primary';next.textContent=at===cuts.length-1?'다음 · Apply':'다음 · Read & Understand';
  }}));
 }
 const nextLabel=()=>at===steps.length-1?(quickReturn!==null?'빠른 복습 마치기':steps===whole?'공부 마치기':'다시 풀기 마치기'):steps[at+1].question&&!steps[at].question?'퀴즈 풀기':'다음';
 function quiz({question}){
  next.disabled=!question.solved;
  content.append(...scrapQuizView(question,{missed:()=>{if(quickReturn===null)markGuided(question.word.base)},solved:()=>{
   root.classList.remove('is-asking');next.disabled=false;bar.firstChild.style.width=(at+1)/steps.length*100+'%';
  }}));
 }
 function finish(){
  const sessionQuestions=quickReturn!==null?steps.map(s=>s.question):questions;
  const entries=quickReturn!==null?[]:scrapLessonWords(cuts).map(w=>({...w,sentence:w.cut.text})),entry=q=>({...q.word,meaning:q.word.definition||q.word.meaning,expression:q.word.base,sentence:q.sentence||q.cut.text});
  for(const q of sessionQuestions)if(!entries.some(w=>scrapSameText(w.expression,q.word.base)))entries.push(entry(q));
  const missed=sessionQuestions.filter(needsReview),weak=entries.filter(w=>missed.some(q=>scrapSameText(q.word.base,w.expression))||guidedMissed.has(w.expression));
  const ordered=[...weak,...entries.filter(w=>!weak.includes(w))];
  content.append(make('h3','','오늘의 학습 정리'));
  if(sessionQuestions.length)content.append(make('p','scrap-lesson-hint',missed.length+'개 표현은 다시 인출해 보세요. 이번 학습 완료는 장기 기억을 뜻하지 않아요.'));
  if(!entries.length)return;
  const list=make('div','scrap-lesson-missed'),left=()=>ordered.filter(w=>!isKept(w)),paint=()=>list.replaceChildren(...ordered.map(wordCard));
  paint();
  content.append(make('p','scrap-lesson-hint','단어장에 저장하면 기존 Review Path에서 간격을 두고 복습하고 영작 피드백을 받을 수 있어요.'));
  const all=button('표현 모두 단어장에 저장','secondary',async()=>{
   all.disabled=true;let added=0;
   try{for(const word of left()){if(!current())break;if(!await keepWord(word))added++}}
   catch(e){if(current())studioProblem(e.message)}
   if(!current())return;
   paint();settle();if(added)savedNotice('단어 '+added+'개를 단어장에 추가했습니다');
  });
  const settle=()=>{all.hidden=!left().length;all.disabled=!left().length};
  list.addEventListener('wordkept',settle);settle();content.append(all,list);
 }
 function show(step,stage='read'){
  if(!current()||step<0||step>steps.length)return;
  const focused=root.contains(document.activeElement);
  stopPractice();disposeInlineStudy(content);feedbackViews.clear();content.replaceChildren();at=step;phase=stage;next.disabled=false;next.className=!hasQuiz&&r.whole_post?'secondary':'primary';
  const item=steps[at],cut=item?.cut||cuts.at(-1);
  const asking=!!item?.question||phase==='recall'||phase==='apply'||!item;
  picture.hidden=asking||!!cut.textOnly;
  if(!picture.hidden&&cut!==shownCut){shownCut=cut;const img=scrapSlidePicture(r,cut,r.title);img.loading='eager';picture.replaceChildren(img)}
  bar.firstChild.style.width=Math.min(at+(item?.question?.solved?1:0),steps.length)/steps.length*100+'%';
  count.textContent=phase==='apply'?'Apply · 활용하기':item?(quickReturn!==null?'빠른 복습 ':steps!==whole?'다시 풀기 ':item.question?'Review · 복습 ':phase==='shadow'?'Listen & Shadow ':phase==='recall'&&bankLevel(cut)?.translation?'Writing Practice ':phase==='recall'?'Recall · 인출 ': 'Read & Understand ')+(at+1)+' / '+steps.length:'Review · 복습 완료';
  back.textContent=phase==='apply'?'이전':item?(quickReturn!==null&&at===0?'전체 공부':'이전'):'처음부터 다시';back.hidden=phase==='apply'?false:item?!at&&phase==='read'&&quickReturn===null:quickReturn!==null||!questions.some(needsReview);
  // The picture can give away the target. It remains hidden for retrieval and feedback.
  root.classList.toggle('is-quiz',asking||!!cut.textOnly);
  levels.hidden=quickReturn!==null||phase!=='read'||!!item?.question||!item||!hasQuiz&&!cuts.some(scrapCanPractice);
  for(const b of levels.children){b.setAttribute('aria-pressed',String(b.dataset.level===level));b.disabled=quickReturn!==null}
  root.classList.toggle('is-asking',phase==='recall'||!!item?.question&&!item.question.solved);
  next.textContent=phase==='apply'?'다음 · Review':!item?(quickReturn!==null?'전체 공부 계속':questions.some(needsReview)?'복습할 표현 다시 풀기':'처음부터 다시'):item.question?nextLabel():phase==='read'&&scrapCanPractice(cut)?'다음 · Listen & Shadow':phase==='shadow'?(bankLevel(cut)?.translation?'다음 · Writing':'다음 · Recall'):at===cuts.length-1?'다음 · Apply':'다음 · Read & Understand';
  if(phase==='apply')reflection(cuts.at(-1),true);else if(!item)finish();else if(item.question)quiz(item);else if(phase==='recall')fillIn(item);else if(phase==='shadow')shadow(item);else reading(item);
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
async function openKeptScrap(match,options={}){
 const owner=student?.id;
 try{
  await loadVocabulary();
  if(student?.id!==owner)return;
  const kept=scrapItems.find(match);
  if(kept)openScrapLesson(kept,options);else centerNotice('스크랩에서 찾을 수 없어요. 페이지를 새로고침해 주세요.');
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

