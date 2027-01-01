// The teacher builds a PDF post's 공부하기: turn the pages, press sentences to make a passage, press its words to make blanks,
// and set the order, the activity and an explanation (owner request, December 31, 2026). AI recommendations are optional and never applied automatically.
// The passages stay in the post form (`lesson`) and are saved with the post by studio_pdf_study.py.
const LESSON_PASSAGES=20,LESSON_WORDS=6;
const lessonActivities=[['blanks','읽고 빈칸 채우기'],['read','읽기만']];
// Lines on a page end where the paper does, so they are joined before the text is cut into sentences.
function lessonSentences(text){
 return String(text||'').split(/\n\s*\n/).flatMap(part=>part.replace(/-\n(?=[a-z])/g,'').replace(/\s+/g,' ').trim().match(/.+?(?:[.!?]+["'’”)\]]*(?=\s|$)|$)/g)||[]).map(s=>s.trim()).filter(s=>/[A-Za-z]/.test(s));
}
async function openLessonBuilder(form){
 const status=$('#dailyAdminStatus'),files=attachmentField(form.elements.attachment),post=form.elements.id.value;let notes,file;
 try{
  notes=readSlideNotes(form);
  const at=files.names().findIndex(name=>/\.pdf$/i.test(name));
  if(at<0)throw Error('PDF를 먼저 첨부해 주세요.');
  setStudioNotice(status,'PDF를 여는 중…');file=(await files.upload())[at];setStudioNotice(status,'');
 }catch(e){setStudioNotice(status,e.message,'error');return}
 if(!canManagePosts()||form.elements.id.value!==post)return;
 // `from` is where a passage stood before, so the teacher's own questions follow it.
 const steps=notes.map((n,from)=>({page:1,activity:'blanks',tip:'',text:'',meaning:'',...n,words:(n.words||[]).map(w=>({...w})),from}));
 const pages=new Map(),recommendations=new WeakMap();let refreshSuggestions=()=>{},at=0,page=steps[0]?.page||1,shown=null,asked=0,level='normal',edited=false,joining=null;
 const dialog=studioFormDialog('lessonBuilderDialog','lessonBuilderTitle');dialog.replaceChildren();
 const head=make('div','month'),title=make('h2','','공부 직접 만들기');title.id='lessonBuilderTitle';
 const list=make('div','quiz-editor-numbers lesson-builder-steps'),reader=make('div','lesson-builder-page'),fields=make('div','quiz-editor-fields'),problem=make('p','message'),foot=make('div','board-actions');
 list.setAttribute('role','group');list.setAttribute('aria-label','문단 순서');problem.setAttribute('role','status');
 const step=()=>steps[at];
 const add=()=>{edited=true;joining=null;steps.push({page,activity:'blanks',tip:'',text:'',meaning:'',words:[],from:-1});at=steps.length-1;paint()};
 const fault=s=>!s.text.trim()&&!s.words.length?'문장을 눌러 담거나 직접 적어 주세요.':s.words.some(w=>!w.expression.trim()||!w.meaning.trim())?'고른 단어의 뜻을 모두 적어 주세요.':'';
 function done(){
  const wrong=steps.findIndex(fault);
  if(wrong>=0){at=wrong;joining=null;paint();problem.textContent=(wrong+1)+'번 문단: '+fault(step());return}
  if(edited)keepLesson(form,steps);
  dialog.close();
 }
 head.append(title,button('닫기','secondary',done));foot.append(button('완료','primary',done));
 dialog.append(head,make('p','tiny','PDF의 문장을 눌러 문단을 만들고, 문단의 단어를 눌러 빈칸을 만드세요. 글을 저장하면 학생에게 보여요.'),list,reader,fields,problem,foot);
 dialog.oncancel=e=>{e.preventDefault();done()};
 function paint(){
  list.replaceChildren(...steps.map((s,i)=>{const b=button(String(i+1),'secondary',()=>{at=i;joining=null;turn(s.page);paint()});b.setAttribute('aria-label',(i+1)+'번 문단');b.setAttribute('aria-pressed',String(i===at));return b}));
  if(steps.length<LESSON_PASSAGES)list.append(button('문단 추가','secondary',add));
  problem.textContent='';paintPage();paintFields();
 }
 // The page beside the passage: its picture, and its sentences to press.
 async function turn(number){
  page=number;const request=++asked;
  if(shown?.page===number)return;
  shown=pages.get(number)||null;paintPage();if(shown)return;
  try{const found=await api('admin/lesson-page',{file,post,page:number});if(found.source!=='ocr_unavailable')pages.set(number,found);if(request!==asked)return;shown=found}
  catch(e){if(request!==asked)return;shown={page:number,pages:0,text:'',problem:e.message}}
  if(dialog.open)paintPage();
 }
 function paintPage(){
  const nav=make('div','quiz-editor-numbers lesson-builder-turn'),go=(name,to)=>{const b=button(name,'secondary',()=>void turn(to));b.disabled=!shown?.pages||to<1||to>shown.pages;return b};
  const number=make('input');number.type='number';number.min=1;number.max=shown?.pages||1;number.value=page;number.inputMode='numeric';number.setAttribute('aria-label','PDF 쪽');
  number.onchange=()=>{const to=Math.min(shown?.pages||1,Math.max(1,Math.trunc(Number(number.value))||1));number.value=to;void turn(to)};
  nav.append(go('이전 쪽',page-1),number,make('span','tiny',shown?.pages?'/ '+shown.pages+'쪽':''),go('다음 쪽',page+1));
  reader.replaceChildren(nav);
  if(!shown){reader.append(make('p','tiny','쪽을 불러오는 중… 스캔한 쪽은 조금 더 걸려요.'));return}
  if(shown.problem){reader.append(make('p','message',shown.problem));return}
  const picture=make('img');picture.alt='PDF '+page+'쪽';picture.src=shown.image;
  const sentences=lessonSentences(shown.text),lines=make('div','quiz-editor-numbers lesson-builder-sentences');
  if(shown.source==='ocr_unavailable'){
   lines.append(make('p','tiny','스캔한 쪽의 글자를 읽지 못했어요.'),button('다시 읽기','secondary',()=>{shown=null;void turn(page)}));
  }else if(!sentences.length)lines.append(make('p','tiny','이 쪽에서 영어 문장을 찾지 못했어요. 필요하면 직접 적어 주세요.'));
  else if(shown.source==='ocr')reader.append(make('p','tiny','스캔한 쪽이라 글자를 읽어 왔어요. 틀린 글자는 영어 문단에서 고쳐 주세요.'));
  lines.append(...sentences.map(sentence=>{
   const inside=!!step()?.text.includes(sentence),b=button(sentence,'secondary lesson-builder-pick',()=>pickSentence(sentence,sentences));
   b.lang='en';b.setAttribute('aria-pressed',String(inside));return b;
  }));
  reader.append(lines,picture);
 }
 function pickSentence(sentence,sentences){
  const lines=reader.querySelector('.lesson-builder-sentences'),place=sentences.indexOf(sentence),scroll=lines.scrollTop;
  if(!step())add();
  const s=step(),picked=sentences.filter(x=>s.text.includes(x));edited=true;
  if(s.text.includes(sentence))s.text=s.text.replace(sentence,'').replace(/ {2,}/g,' ').trim();
  else{
   // Sentences of one page keep their order on it, unless the teacher wrote something of their own between them.
   const next=[...picked,sentence].sort((a,b)=>sentences.indexOf(a)-sentences.indexOf(b)).join(' ');
   s.text=(picked.join(' ')===s.text?next:s.text+' '+sentence).trim().slice(0,600);
   if(picked.length===0)s.page=page;
  }
  s.words=s.words.filter(w=>scrapWordSpot(s.text,w.expression)||!w.picked);joining=null;paint();
  const after=reader.querySelector('.lesson-builder-sentences');after.scrollTop=scroll;after.children[place]?.focus({preventScroll:true});
 }
 function input(label,value,apply,{tag='input',max=600,lang=''}={}){
  const box=make('label','',label),control=make(tag);control.value=value;control.maxLength=max;if(tag==='textarea')control.rows=3;if(lang)control.lang=lang;
  control.addEventListener('input',()=>{edited=true;problem.textContent='';apply(control.value);preview();refreshSuggestions()});box.append(control);return box;
 }
 let preview=()=>{};
 // Each word of the passage as a button. Pressing the next word before writing a meaning joins it to the last one.
 function wordPicker(s){
  const box=make('div','quiz-editor-numbers lesson-builder-words');box.lang='en';box.setAttribute('role','group');box.setAttribute('aria-label','빈칸으로 만들 단어');
  const spots=s.words.map(w=>({w,...(scrapWordSpot(s.text,w.expression)||{start:-1,end:-1})}));
  for(const found of s.text.matchAll(/[A-Za-z0-9]+(?:['’-][A-Za-z0-9]+)*/g)){
   const start=found.index,end=start+found[0].length,taken=spots.find(x=>x.start<end&&x.end>start);
   const b=button(found[0],'secondary lesson-builder-pick',()=>{
    const last=joining&&s.words.includes(joining.word)&&!joining.word.meaning.trim()?joining:null;edited=true;
    if(taken){s.words=s.words.filter(w=>w!==taken.w);joining=null}
    else if(last&&/^\s+$/.test(s.text.slice(last.end,start))){last.word.expression=s.text.slice(last.start,end);last.end=end}
    else{
     if(s.words.length>=LESSON_WORDS){problem.textContent='한 문단에 단어는 '+LESSON_WORDS+'개까지 고를 수 있어요.';return}
     const word={expression:found[0],meaning:'',picked:true};s.words.push(word);joining={word,start,end};
    }
    problem.textContent='';paintFields();[...fields.querySelectorAll('.lesson-builder-words>button')].find(x=>x.dataset.at===String(start))?.focus({preventScroll:true});
   });
   b.dataset.at=start;b.setAttribute('aria-pressed',String(!!taken));box.append(b);
  }
  return box;
 }
 // Suggestions are tied to this passage and its exact text; only explicit application edits the lesson.
 function suggestionPanel(s){
  const panel=make('div','quiz-editor-fields'),status=make('p','message');
  status.setAttribute('role','status');
  const ask=button('AI 추천 받기','secondary',async()=>{
   const state={text:s.text,pending:true};recommendations.set(s,state);render();
   try{
    const result=await api('admin/lesson-suggestions',{text:state.text,words:s.words.map(w=>w.expression)});
    state.result=result.suggestions;
   }catch(e){state.error=e.message||'AI 추천을 가져오지 못했어요.'}
   finally{
    state.pending=false;
    if(dialog.open&&step()===s)refreshSuggestions();
   }
  });
  function render(){
   const state=recommendations.get(s),current=state?.text===s.text;
   ask.disabled=!s.text.trim()||!!state?.pending;
   ask.textContent=state?.pending?'AI 추천 중…':current&&state?.result?'다시 추천 받기':'AI 추천 받기';
   status.textContent=state?.pending?'현재 문단의 영어와 선택한 표현만 AI에 보내요.':current&&state?.error?state.error:
    state&&!current?'문단이 바뀌었어요. 다시 추천을 받을 수 있어요.':'';
   status.hidden=!status.textContent;panel.replaceChildren(ask,status);
   if(!current||!state?.result||state.pending)return;
   const result=state.result;
   const apply=(change)=>{
    if(!dialog.open||step()!==s||s.text!==state.text)return;
    edited=true;joining=null;change();paintFields();
    fields.querySelector('[data-lesson-ai]')?.focus({preventScroll:true});
   };
   const row=(label,value,action,change,disabled=false)=>{
    if(!value)return;
    const entry=make('div','quiz-editor-numbers'),copy=make('p'),control=button(action,'secondary',()=>apply(change));control.disabled=disabled;
    control.setAttribute('aria-label',label+' '+action);
    copy.append(make('b','',label+' · '),document.createTextNode(value));entry.append(copy,control);panel.append(entry);
   };
   panel.append(make('b','','AI 추천'),make('p','tiny','원하는 항목만 적용하세요. 기존 내용은 교체 버튼을 눌러야 바뀌어요.'));
   for(const word of result.words||[]){
    const selected=s.words.find(w=>w.expression.toLowerCase()===word.expression.toLowerCase()),spot=scrapWordSpot(s.text,word.expression);
    const overlaps=spot&&s.words.some(w=>{const other=scrapWordSpot(s.text,w.expression);return other&&other.start<spot.end&&other.end>spot.start});
    const action=selected?(selected.meaning===word.meaning?'적용됨':selected.meaning.trim()?'뜻 교체':'뜻 적용'):
     !spot||overlaps?'추가할 수 없음':s.words.length>=LESSON_WORDS?'6개 선택됨':'빈칸 추가';
    row(word.expression,word.meaning,action,()=>{
     if(selected)selected.meaning=word.meaning;
     else s.words.push({expression:word.expression,meaning:word.meaning,picked:true});
    },!['뜻 교체','뜻 적용','빈칸 추가'].includes(action));
   }
   for(const [key,label] of [['meaning','한국어 해석'],['tip','설명']]){
    const value=result[key],action=s[key]===value?'적용됨':s[key].trim()?'교체':'적용';
    row(label,value,action,()=>{s[key]=value},action==='적용됨');
   }
  }
  ask.dataset.lessonAi='';ask.title='현재 문단의 영어와 선택한 표현만 AI에 보냅니다.';refreshSuggestions=render;render();return panel;
 }
 function paintFields(){
  fields.replaceChildren();preview=()=>{};refreshSuggestions=()=>{};
  const s=step();
  if(!s){fields.append(make('p','tiny','아직 문단이 없어요. 왼쪽 PDF에서 첫 문장을 눌러 주세요.'));return}
  const picker=make('div'),repaint=()=>picker.replaceChildren(wordPicker(s));
  fields.append(input('영어 문단',s.text,v=>{s.text=v;joining=null;repaint();for(const b of reader.querySelectorAll('.lesson-builder-pick'))b.setAttribute('aria-pressed',String(v.includes(b.textContent)))},{tag:'textarea',lang:'en'}));
  if(s.text.trim()){repaint();fields.append(make('b','','빈칸으로 만들 단어를 누르세요'),make('p','tiny','뜻을 적기 전에 바로 다음 단어를 누르면 한 표현으로 묶여요. 다시 누르면 빠져요.'),picker)}
  for(const word of s.words){
   const row=make('div','quiz-editor-numbers lesson-builder-word'),remove=button('삭제','secondary',()=>{edited=true;s.words=s.words.filter(w=>w!==word);paintFields()});
   const meaning=input(word.expression,word.meaning,v=>{word.meaning=v},{max:200}),control=meaning.querySelector('input');
   control.placeholder='뜻';control.setAttribute('aria-label',word.expression+' 뜻');remove.setAttribute('aria-label',word.expression+' 삭제');row.append(meaning,remove);fields.append(row);
  }
  fields.append(input('한국어 해석',s.meaning,v=>{s.meaning=v},{tag:'textarea'}),input('설명 (선택)',s.tip,v=>{s.tip=v},{tag:'textarea'}));
  if(config.slideNotesAI)fields.append(suggestionPanel(s));
  const activity=make('label','','활동'),choose=make('select');choose.append(...lessonActivities.map(([key,name])=>new Option(name,key)));choose.value=s.activity;
  choose.onchange=()=>{edited=true;s.activity=choose.value;preview()};activity.append(choose);fields.append(activity);
  const order=make('div','quiz-editor-numbers'),move=(name,to)=>{const b=button(name,'secondary',()=>{edited=true;steps.splice(to,0,...steps.splice(at,1));at=to;joining=null;paint()});b.disabled=to<0||to>=steps.length;return b};
  order.append(move('앞 순서로',at-1),move('뒤 순서로',at+1),button('문단 삭제','danger',()=>{edited=true;steps.splice(at,1);at=Math.max(0,Math.min(at,steps.length-1));joining=null;paint()}));
  const sample=make('div','lesson-builder-preview');fields.append(order,make('b','','학생 화면'),sample);
  // The lesson's own view, so what the teacher tries is what a member gets.
  preview=()=>{
   const cut={...s,words:s.words.filter(w=>w.meaning.trim())},view=make('div','scrap-lesson quiz-editor-preview'),nodes=[];
   if(scrapBlanks(cut).length){
    const tabs=make('div','quiz-editor-levels');tabs.setAttribute('role','group');tabs.setAttribute('aria-label','난이도');
    tabs.append(...scrapLevels.map(([key,name])=>{const b=button(name,'secondary',()=>{level=key;preview()});b.setAttribute('aria-pressed',String(key===level));return b}));
    nodes.push(tabs,...scrapBlanksView(cut,scrapLessonWords(steps),level,()=>{}));
   }else{const text=make('p','scrap-lesson-english',cut.text||'…');text.lang='en';nodes.push(text)}
   if(s.tip.trim())nodes.push(scrapTipView(s.tip));
   view.append(...nodes);sample.replaceChildren(view);
  };
  preview();
 }
 paint();if(!dialog.open)dialog.showModal();void turn(page);
}
