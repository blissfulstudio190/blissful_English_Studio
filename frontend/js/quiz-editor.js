// The teacher's preview of 공부하기: each level's questions as a member sees them, with the fields to change one beside it.
// Until something is changed, the questions stay automatic and follow the words written for the pictures.
function openQuizEditor(form){
 const status=$('#dailyAdminStatus');let notes;
 try{notes=readSlideNotes(form)}catch(e){setStudioNotice(status,e.message,'error');return}
 const cuts=notes.map((note,id)=>({...note,id,words:scrapMappedWords(note)})),field=form.elements.quiz;
 let edited=!!field.value,level='normal',at=0;
 const automatic=key=>scrapQuestions(cuts,[],key).slice(0,SCRAP_LESSON_QUESTIONS).map(q=>({cut:q.cut.id,kind:q.kind,sentence:q.sentence,answer:q.word.expression,hint:q.word.meaning,wrong:q.wrong}));
 const saved=edited?JSON.parse(field.value):null,levels=Object.fromEntries(scrapLevels.map(([key])=>[key,saved?saved[key]||[]:automatic(key)]));
 const dialog=studioFormDialog('quizEditorDialog','quizEditorTitle');dialog.replaceChildren();
 const head=make('div','month'),title=make('h2','','공부하기 문제');title.id='quizEditorTitle';
 const tabs=make('div','quiz-editor-levels'),numbers=make('div','quiz-editor-numbers'),preview=make('div','scrap-lesson quiz-editor-preview'),fields=make('div','quiz-editor-fields'),problem=make('p','message');
 tabs.setAttribute('role','group');tabs.setAttribute('aria-label','난이도');numbers.setAttribute('role','group');numbers.setAttribute('aria-label','문제');problem.setAttribute('role','status');
 // Closing keeps the changes in the post form. They are saved with the post.
 const done=()=>{
  for(const [key] of scrapLevels)for(const [i,q] of levels[key].entries())if(fault(q)){level=key;at=i;paint();problem.textContent=(i+1)+'번: '+fault(q);return}
  if(edited){field.value=JSON.stringify(levels);field.dispatchEvent(new Event('input',{bubbles:true}))}
  dialog.close();
 };
 head.append(title,button('닫기','secondary',done));
 const reset=button('자동 문제로 되돌리기','secondary',()=>{
  edited=false;field.value='';field.dispatchEvent(new Event('input',{bubbles:true}));for(const [key] of scrapLevels)levels[key]=automatic(key);at=0;paint();
 });
 const foot=make('div','board-actions');foot.append(reset,button('완료','primary',done));
 dialog.append(head,tabs,numbers,preview,fields,problem,make('p','tiny','바꾼 문제는 글을 저장할 때 함께 저장돼요.'),foot);
 dialog.oncancel=e=>{e.preventDefault();done()};
 function fault(q){
  if(!q.answer.trim())return '정답을 적어 주세요.';
  if(q.sentence.trim()&&scrapWordAt(q.sentence,q.answer)<0)return '문장 안에 정답이 그대로 들어 있어야 해요.';
  if(!q.sentence.trim()&&!q.hint.trim())return '문장이나 뜻을 적어 주세요.';
  const wrong=q.wrong.filter(w=>w.trim());
  if(q.kind==='choice'&&!wrong.length)return '틀린 보기를 하나 이상 적어 주세요.';
  if(q.kind==='choice'&&new Set([q.answer,...wrong].map(w=>scrapPlainText(w).trim())).size<=wrong.length)return '보기가 서로 달라야 해요.';
  return '';
 }
 function show(){
  const q=levels[level][at];problem.textContent=q?fault(q):'';
  if(!q){preview.replaceChildren(make('p','tiny','이 난이도에는 문제가 없어요.'));return}
  const cut=cuts[q.cut]||{},question=scrapWrittenQuestion({...q,wrong:q.wrong.filter(w=>w.trim())},cut,level);
  preview.replaceChildren(...scrapQuizView(question));
 }
 function change(update){edited=true;reset.hidden=false;update(levels[level][at]);show()}
 function input(label,value,apply,tag='input'){
  const box=make('label','',label),control=make(tag);control.value=value;control.maxLength=tag==='textarea'?600:200;if(tag==='textarea')control.rows=2;
  control.addEventListener('input',()=>change(q=>apply(q,control.value)));box.append(control);return box;
 }
 function paint(){
  tabs.replaceChildren(...scrapLevels.map(([key,name])=>{const b=button(name+' '+levels[key].length,'secondary',()=>{level=key;at=0;paint()});b.setAttribute('aria-pressed',String(key===level));return b}));
  const list=levels[level];at=Math.min(at,Math.max(0,list.length-1));
  numbers.replaceChildren(...list.map((q,i)=>{const b=button(String(i+1),'secondary',()=>{at=i;paint()});b.setAttribute('aria-label',(i+1)+'번 문제');b.setAttribute('aria-pressed',String(i===at));return b}));
  if(list.length<SCRAP_LESSON_QUESTIONS&&cuts.length)numbers.append(button('문제 추가','secondary',()=>{
   edited=true;const from=cuts.findIndex(c=>c.text||c.words?.length);
   list.push({cut:Math.max(0,from),kind:level==='hard'?'type':'choice',sentence:'',answer:'',hint:'',wrong:[]});at=list.length-1;paint();
  }));
  reset.hidden=!edited;show();
  const q=list[at];fields.replaceChildren();if(!q)return;
  const kind=make('label','','푸는 방법'),choose=make('select');
  choose.append(new Option('보기에서 고르기','choice'),new Option('직접 쓰기','type'));choose.value=q.kind;
  choose.onchange=()=>{change(item=>{item.kind=choose.value});paint()};kind.append(choose);
  const cut=make('label','','그림'),picture=make('select');
  picture.append(...cuts.map((c,i)=>new Option((i+1)+'번'+(c.text?' · '+c.text.replace(/\s+/g,' ').slice(0,40):''),i)));picture.value=q.cut;
  picture.onchange=()=>change(item=>{item.cut=Number(picture.value)});cut.append(picture);
  fields.append(input('문장',q.sentence,(item,v)=>{item.sentence=v},'textarea'),input('정답',q.answer,(item,v)=>{item.answer=v}),input('뜻',q.hint,(item,v)=>{item.hint=v}));
  if(q.kind==='choice')for(let i=0;i<3;i++)fields.append(input('틀린 보기 '+(i+1),q.wrong[i]||'',(item,v)=>{item.wrong=[0,1,2].map(n=>n===i?v:item.wrong[n]||'')}));
  fields.append(kind,cut,button('이 문제 삭제','danger',()=>{edited=true;list.splice(at,1);paint()}));
 }
 paint();if(!dialog.open)dialog.showModal();
}

