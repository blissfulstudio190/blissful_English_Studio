// The practice surface owns its saved excerpts, ephemeral takes and playback.
// Reader only passes an explicitly selected snapshot; it does not open a recorder.
window.studioPracticeNotebook=(()=>{
 const $p=id=>document.getElementById(id),page=$p('shadowPracticePage'),list=$p('practiceNotebookList'),detail=$p('practiceNotebookDetail'),host=$p('practiceShadowPanel'),items=$p('practiceItems'),status=$p('practiceNotebookStatus'),dialog=$p('practiceAddDialog');
 const addButtons=[$p('practiceAddOnly'),$p('practiceAddAndOpen')];
 let owner='',turn=0,rows=[],selected='',draft=null,returnView='myLessons',session={attempts:[],positions:new Map()};
 const permitted=()=>!!qaIdentity()&&studioLearningInteractive()&&!window.studioSelectedStudentPreview&&!window.studioMockExam&&!local&&!publicPage;
 const visible=()=>permitted()&&currentStudioView==='shadowPracticePage'&&owner===qaIdentity();
 const request=(data)=>learningApi('shadow-practice',data);
 const source=make('p','learning-passage practice-notebook-source');source.lang='en';detail.append(source);
 const marks=['studio-pronunciation-omitted','studio-pronunciation-practice','studio-pronunciation-current'];
 const clearMarks=()=>marks.forEach(key=>window.CSS?.highlights?.delete(key));
 function wordRanges(word,unit){
  const normalized=t=>String(t||'').normalize('NFKC').toLowerCase().replace(/’/g,"'").replace(/^[^\p{L}\p{N}]+|[^\p{L}\p{N}]+$/gu,'');
  const key=normalized(word);
  return [...source.querySelectorAll('[data-offset]')].filter(el=>{const start=Number(el.dataset.offset);return key&&start>=unit.start&&start+el.textContent.length<=unit.start+unit.text.length&&normalized(el.textContent)===key}).map(el=>{const r=document.createRange();r.selectNodeContents(el);return r});
 }
 function feedbackMarks(data,unit){
  clearMarks();if(!window.CSS?.highlights||typeof Highlight==='undefined')return;
  const omitted=[],practice=[];
  for(const w of data.words||[]){if(w.issue!=='Insertion')(w.issue==='Omission'?omitted:practice).push(...wordRanges(w.word,unit))}
  if(omitted.length)CSS.highlights.set(marks[0],new Highlight(...omitted));
  if(practice.length)CSS.highlights.set(marks[1],new Highlight(...practice));
 }
 function locate(word,kind,unit){
  window.CSS?.highlights?.delete(marks[2]);if(kind==='inserted')return;
  const ranges=wordRanges(word,unit);if(!ranges.length)return;
  if(window.CSS?.highlights&&typeof Highlight!=='undefined')CSS.highlights.set(marks[2],new Highlight(...ranges));
  scrollStudyRange(ranges[0]);
 }
 function closeDetail(){
  disposeInlineStudy(host);host.replaceChildren();source.replaceChildren();clearMarks();selected='';detail.hidden=true;list.hidden=false;
 }
 function leave(){
  turn++;closeDetail();rows=[];items.replaceChildren();session={attempts:[],positions:new Map()};owner='';status.textContent='';
 }
 function sync(){
  if(owner&&owner!==qaIdentity())leave();
  if(draft&&draft.account!==qaIdentity()){draft=null;dialog.close();$p('practiceAddText').textContent='';$p('practiceAddSource').textContent=''}
  const nav=$p('notebookPracticeOpen');nav.hidden=!permitted();
 }
 function render(){
  items.replaceChildren();
  if(!rows.length){items.append(make('p','tiny','Reader에서 영어 문장을 선택한 후 연습장에 추가해 주세요.'));return}
  for(const row of rows){
   const card=make('article','practice-notebook-item'),title=make('h3','',row.title||'저장한 문장'),meta=make('p','tiny',row.source||'Reader'),excerpt=make('p','practice-notebook-excerpt',row.text);
   excerpt.lang='en';const actions=make('div','board-actions');
   const practice=button('연습하기','primary',()=>show(row.id)),remove=button('삭제','secondary',async()=>{
    if(!visible()||!confirm('이 연습 문장을 삭제할까요? Reader 원문은 그대로 유지됩니다.'))return;
    const token=turn,identity=owner;remove.disabled=practice.disabled=true;
    try{await request({action:'delete',id:row.id,account:identity});if(!visible()||token!==turn)return;rows=rows.filter(r=>r.id!==row.id);session.attempts=session.attempts.filter(t=>t.page!==row.id);session.positions.delete(row.id);render()}
    catch(e){if(visible()&&token===turn){status.textContent=e.message;remove.disabled=practice.disabled=false}}
   });
   actions.append(practice,remove);card.append(title,meta,excerpt,actions);items.append(card);
  }
 }
 function show(id){
  const row=rows.find(r=>r.id===id);if(!row||!visible())return;
  const units=documentShadowRanges(row.text);if(!units.length){status.textContent='영어 연습 구간이 없습니다.';return}
  closeDetail();selected=id;list.hidden=true;detail.hidden=false;$p('practiceItemTitle').textContent=row.title||'저장한 문장';
  let at=0;for(const m of row.text.matchAll(/[\p{L}\p{N}\p{M}]+(?:['’\-][\p{L}\p{N}\p{M}]+)*/gu)){source.append(document.createTextNode(row.text.slice(at,m.index)));const span=make('span','',m[0]);span.dataset.offset=String(m.index);source.append(span);at=m.index+m[0].length}source.append(document.createTextNode(row.text.slice(at)));
  const key='blissful-practice-position:'+owner+':'+id;
  let resume=session.positions.get(id);if(resume===undefined&&!window.studioSampleSession){try{resume=Number(localStorage.getItem(key))||0}catch{resume=0}}
  const identity=owner,panel=openReaderShadowing(host,row.title||'연습장',row.text,units,[source],session,{
   standalone:true,pageKey:id,resume:Math.max(0,Math.min(units.length-1,Number.isInteger(resume)?resume:0)),
   remember(index){session.positions.set(id,index);if(!window.studioSampleSession){try{localStorage.setItem(key,String(index))}catch{}}},
   close(){closeDetail();list.querySelector('button')?.focus({preventScroll:true})},
   feedback:{show:feedbackMarks,locate,clearMarks,save:canUseVocabulary()?word=>openVocabularySaveDialog(word,null,{source_kind:'reader'}):null,savePractice:canUseVocabulary()?(reference,reason,anchor)=>openScrapSaveDialog(reference,null,{source_kind:'reader'},{reason,anchor}):null},
   isCurrent:()=>visible()&&selected===id&&owner===identity
  });
  activateInlineStudy(panel);panel.querySelector('.shadow-studio-heading button')?.focus({preventScroll:true});
 }
 async function enter(options={}){
  if(!permitted())return;
  if(owner!==qaIdentity()){leave();owner=qaIdentity()}
  returnView=options.practiceFrom|| (owner==='teacher'?'teacherReaderPage':'myLessons');
  closeDetail();const token=++turn;status.textContent='불러오는 중…';items.replaceChildren();
  try{const result=await request();if(!visible()||token!==turn)return;rows=result.items||[];status.textContent='';render();if(options.practiceId)show(options.practiceId)}
  catch(e){if(visible()&&token===turn)status.textContent=e.message}
 }
 function open(options={}){if(permitted())view('shadowPracticePage',false,options)}
 function capture(text,title,sourceLabel,onSaved){
  if(!permitted()||!documentShadowRanges(text).length)return false;
  draft={account:qaIdentity(),text,title,source:sourceLabel,onSaved};
  $p('practiceAddText').textContent=text;$p('practiceAddSource').textContent=[title,sourceLabel].filter(Boolean).join(' · ');$p('practiceAddStatus').textContent='';
  addButtons.forEach(b=>b.disabled=false);$p('practiceAddCancel').disabled=false;
  showStudioViewDialog(dialog);return true;
 }
 async function save(practiceNow){
  const current=draft;if(!current||!permitted()||current.account!==qaIdentity())return;
  addButtons.forEach(b=>b.disabled=true);$p('practiceAddCancel').disabled=true;$p('practiceAddStatus').textContent='저장 중…';
  try{const {text,title,source,account}=current,result=await request({action:'add',text,title,source,account});
   if(draft!==current||account!==qaIdentity())return;
   dialog.close();draft=null;
   current.onSaved?.(result.saved?'이미 연습장에 추가한 문장입니다.':'연습장에 추가했어요.');
   if(practiceNow)open({practiceFrom:'teacherReaderPage',practiceId:result.id})
  }catch(e){if(draft===current&&account===qaIdentity()){$p('practiceAddStatus').textContent=e.message;addButtons.forEach(b=>b.disabled=false);$p('practiceAddCancel').disabled=false}}
 }
 dialog.addEventListener('cancel',e=>{if(addButtons[0].disabled)e.preventDefault()});
 dialog.addEventListener('close',()=>{if(!dialog.open){draft=null;$p('practiceAddText').textContent='';$p('practiceAddSource').textContent=''}});
 $p('practiceAddCancel').onclick=()=>dialog.close();addButtons[0].onclick=()=>void save(false);addButtons[1].onclick=()=>void save(true);
 $p('notebookPracticeOpen').onclick=()=>open({practiceFrom:'myLessons'});
 $p('readerPracticeOpen').onclick=()=>open({practiceFrom:'teacherReaderPage'});
 $p('practiceReaderOpen').onclick=()=>view('teacherReaderPage');
 $p('practiceBack').onclick=()=>returnView==='myLessons'?view('myLessons',false,{learningTab:'vocab'}):view('teacherReaderPage');
 return {capture,enter,leave,sync,permitted};
})();
