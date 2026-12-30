// Practice for picture slides kept in 스크랩: read each cut, then fill in its words.
// The pictures' words come from the saved scrap (studio_post_slides.py), so no lettering is read from an image.
const SCRAP_LESSON_QUESTIONS=5;
const scrapLessonCuts=r=>(r.slides?.length?r.slides:r.slide?[r.slide]:[]).filter(s=>s.text||s.words?.length);
function scrapSlideSource(r,slide){
 if(slide.data)return postSlideUrl({id:''},slide);
 // An older scrap of a whole post shows the pictures of the post itself while it is public.
 if(r.slides_live)return postSlideUrl({id:String(r.post_id).replace(/^daily:/,'')},slide);
 return '/api/studio/scrap-slide/'+encodeURIComponent(r.id)+(r.slides?.length?'?file='+encodeURIComponent(slide.id):'');
}
function scrapSlidePicture(r,slide=r.slide,alt=r.title){
 const img=make('img','scrap-slide');img.alt=alt;img.loading='lazy';img.onerror=()=>img.remove();
 img.src=scrapSlideSource(r,slide);return img;
}
// Same length as the source, so a match can be cut from the original text.
const scrapPlainText=text=>String(text||'').replace(/[‘’]/g,"'").replace(/[A-Z]/g,c=>c.toLowerCase());
function scrapWordAt(text,expression){
 const source=scrapPlainText(text),wanted=scrapPlainText(expression).trim(),letter=c=>/[a-z0-9]/.test(c||'');
 if(!wanted)return -1;
 for(let at=source.indexOf(wanted);at>=0;at=source.indexOf(wanted,at+1))
  if(!letter(source[at-1])&&!letter(source[at+wanted.length]))return at;
 return -1;
}
// The text in order, with each study word it contains marked. Overlapping words keep the longer one.
function scrapTextParts(text,words){
 const found=[];
 for(const word of [...words].sort((a,b)=>b.expression.length-a.expression.length)){
  const start=scrapWordAt(text,word.expression),end=start+word.expression.trim().length;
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
// One question per word, answered from the other words of the scrap and then the member's own notebook.
function scrapQuestions(cuts,saved=[]){
 const same=(a,b)=>scrapPlainText(a).trim()===scrapPlainText(b).trim(),words=[];
 for(const cut of cuts)for(const word of cut.words||[])if(!words.some(w=>same(w.expression,word.expression)))words.push({...word,cut});
 return words.slice(0,SCRAP_LESSON_QUESTIONS).map(word=>{
  const sentence=String(word.cut.text||'').split(/\n+|(?<=[.!?])\s+/).find(s=>scrapWordAt(s,word.expression)>=0)||'';
  const at=scrapWordAt(sentence,word.expression),wrong=[];
  for(const other of [...scrapShuffle(words),...scrapShuffle(saved)]){
   if(wrong.length===2)break;
   if(/[A-Za-z]/.test(other.expression||'')&&!same(other.expression,word.expression)&&!same(other.meaning,word.meaning)&&!wrong.some(w=>same(w,other.expression)))wrong.push(other.expression);
  }
  return {word,cut:word.cut,before:sentence.slice(0,Math.max(0,at)),after:at<0?'':sentence.slice(at+word.expression.trim().length),
   sentence,options:wrong.length?scrapShuffle([word.expression,...wrong]):[]};
 });
}
function openScrapLesson(r){
 const cuts=scrapLessonCuts(r);
 if(!cuts.length||!canUseVocabulary()||!studioLearningInteractive())return;
 const owner=student.id,epoch=learningOpen(r.title,'scrap-lesson'),current=()=>epoch===learningEpoch&&student?.id===owner&&canUseVocabulary();
 const questions=scrapQuestions(cuts,vocabItems),steps=[...cuts.map(cut=>({cut})),...questions.map(question=>({question,cut:question.cut}))];
 const kept=new Set(),wordKey=w=>scrapPlainText(w.expression).trim()+'='+w.meaning;
 const isKept=w=>kept.has(wordKey(w))||vocabItems.some(v=>wordKey({expression:v.expression||'',meaning:v.meaning})===wordKey(w));
 const root=make('div','scrap-lesson'),picture=make('div','scrap-lesson-picture'),panel=make('div','scrap-lesson-panel');
 const progress=make('div','scrap-lesson-progress'),bar=make('div','scrap-lesson-bar'),count=make('span','scrap-lesson-count'),content=make('div','scrap-lesson-content');
 bar.setAttribute('aria-hidden','true');bar.append(make('span'));progress.append(bar,count);
 const back=button('이전','secondary',()=>show(at-1)),next=button('','primary',()=>{if(at<steps.length)return show(at+1);for(const q of questions)q.solved=false;show(0)}),nav=make('div','scrap-lesson-nav');
 nav.append(back,next);panel.append(progress,content,nav);root.append(picture,panel);learningBody.append(root);
 let at=0,shownCut=null;
 function wordCard(word){
  const card=make('div','scrap-lesson-word'),copy=make('div'),english=make('b','',word.expression);
  english.lang='en';copy.append(english,make('span','',word.meaning));
  const save=button('','secondary',async()=>{
   if(!current()||isKept(word))return;
   save.disabled=true;
   const sentence=word.sentence?.replace(/\n/g,' '),item={expression:word.expression,meaning:word.meaning,...(sentence?{source_sentence:sentence}:{}),source_kind:'community'};
   try{
    const result=local?saveLocalExcerpt('vocab',item):await api('studio/action',{...item,action:'vocab_add',account:owner});
    if(!current())return;
    kept.add(wordKey(word));paint();notebookSavedNotice('vocab',!!result?.already_saved);
   }catch(e){if(current()){save.disabled=false;studioProblem(e.message)}}
  });
  function paint(){save.textContent=isKept(word)?'저장됨':'단어 저장';save.disabled=isKept(word);save.setAttribute('aria-label',word.expression+' '+save.textContent)}
  paint();card.append(copy,save);return card;
 }
 function reading({cut}){
  const words=(cut.words||[]).map(w=>({...w,sentence:cut.text})),english=make('p','scrap-lesson-english'),holder=make('div'),controls=[];
  english.lang='en';holder.setAttribute('aria-live','polite');
  const choose=word=>{for(const [b,w] of controls)b.setAttribute('aria-pressed',String(w===word));holder.replaceChildren(wordCard(word))};
  const pick=(text,word)=>{const b=button(text,'scrap-lesson-pick',()=>choose(word));b.lang='en';controls.push([b,word]);return b};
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
 }
 function quiz({question}){
  const {word,before,after,sentence,options}=question,blank=make('span','scrap-lesson-blank','빈칸'),line=make('p','scrap-lesson-english'),status=make('p','scrap-lesson-status');
  const meaning=make('p','scrap-lesson-ask',word.meaning);
  line.lang='en';status.setAttribute('role','status');
  line.append(document.createTextNode(before),blank,document.createTextNode(after));
  content.append(meaning,line);
  const solve=()=>{
   question.solved=true;root.classList.remove('is-asking');blank.textContent=sentence?sentence.slice(before.length,sentence.length-after.length):word.expression;blank.classList.add('is-solved');next.disabled=false;
  };
  const list=make('div','scrap-lesson-options');
  if(options.length)list.append(...options.map(text=>{
   const b=button(text,'secondary',()=>{
    if(question.solved)return;
    const right=text===word.expression;b.classList.add(right?'is-right':'is-wrong');
    if(right){solve();for(const other of list.children)other.disabled=true;status.textContent='맞았어요!'}
    else{b.disabled=true;status.textContent='다시 골라 보세요.'}
   });
   b.lang='en';if(question.solved){b.disabled=true;if(text===word.expression)b.classList.add('is-right')}return b;
  }));
  // Without another word to choose from, the member recalls it and checks.
  else if(!question.solved)list.append(button('정답 보기','secondary',e=>{solve();e.currentTarget.remove()}));
  content.append(list,status);
  if(question.solved)solve();else next.disabled=true;
 }
 function finish(){
  content.append(make('h3','','학습을 마쳤어요'));
  if(questions.length)content.append(...questions.map(q=>wordCard({...q.word,sentence:q.cut.text})));
 }
 function show(step){
  if(!current()||step<0||step>steps.length)return;
  const moved=root.contains(document.activeElement);
  stopPractice();disposeInlineStudy(content);content.replaceChildren();at=step;next.disabled=false;
  const item=steps[at],cut=item?.cut||cuts.at(-1);
  if(cut!==shownCut){shownCut=cut;const img=scrapSlidePicture(r,cut,r.title);img.loading='eager';picture.replaceChildren(img)}
  bar.firstChild.style.width=Math.min(at+1,steps.length)/steps.length*100+'%';
  count.textContent=item?(item.question?'퀴즈 ':'읽기 ')+(at+1)+' / '+steps.length:'완료';
  back.hidden=!at||!item;
  // The picture is lettered with its own answer, so it stays covered until the question is solved.
  root.classList.toggle('is-quiz',!!item?.question);
  root.classList.toggle('is-asking',!!item?.question&&!item.question.solved);
  next.textContent=!item?'처음부터 다시':at===steps.length-1?'학습 마치기':steps[at+1].question&&!item.question?'퀴즈 풀기':'다음';
  if(!item)finish();else if(item.question)quiz(item);else reading(item);
  content.tabIndex=-1;content.setAttribute('aria-label',count.textContent);
  if(moved){content.focus({preventScroll:true});learningDialog.scrollTop=0}
 }
 // The word list behind the dialog shows the new words once it closes.
 learningDialog.addEventListener('close',()=>{if(kept.size&&student?.id===owner)void loadVocabulary()},{once:true});
 show(0);
}
// The picture in the 스크랩 list and the button that starts its practice.
function scrapSlideEntry(r){
 const slide=r.slide||r.slides?.[0];
 if(!slide)return [];
 const picture=scrapSlidePicture(r,slide);
 if(!scrapLessonCuts(r).length||!canUseVocabulary()||!studioLearningInteractive())return [picture];
 const start=button('학습하기','primary scrap-lesson-start',()=>openScrapLesson(r));
 start.setAttribute('aria-label',r.title+' 학습하기');
 return [picture,start];
}
