/* One owner-scoped writing controller per visible expression. No network
   requests or paid correction until the learner explicitly opens a control. */
function attachExpressionWriting(entry,actions,r,allowed,{kind='vocab',practice=null,linkedActions=actions}={}){
 if(local||!studioLearningInteractive())return;
 const identity=qaIdentity(),current=()=>entry.isConnected&&allowed()&&identity===qaIdentity();
 const panel=make('section','vocab-writing-panel'),linked=make('section','vocab-linked-mistakes');
 panel.hidden=linked.hidden=true;
 const status=make('p','message'),field=make('textarea'),result=make('div','vocab-writing-result');
 status.setAttribute('role','status');field.maxLength=500;field.rows=3;field.placeholder='이 표현을 사용해 영어 문장을 만들어 보세요.';
 const label=make('label','','My Sentence');field.id='expression-sentence-'+kind+'-'+r.id;panel.id=field.id+'-panel';label.htmlFor=field.id;
 const controls=make('div','notebook-entry-actions expression-writing-controls');
 let data=null,loadPromise=null,busy=false,conflict=false;
 const path='learning/vocab-practice',read=()=>api(path+'?'+new URLSearchParams({id:r.id,kind}));
 const write=(action,fields={})=>api(path,{id:r.id,kind,action,revision:data.practice.revision,...fields});
 const show=()=>{panel.hidden=false;writing.setAttribute('aria-expanded','true')};
 const linkedStatus=make('p','tiny');linkedStatus.setAttribute('role','status');
 const linkedList=make('div','vocab-linked-list');linked.append(linkedStatus,linkedList);
 const group=passagePracticeGroup(()=>practice?.closePractice?.());
 function writingPractice(source,title){
  return passagePractice(title,[source],{
   group,isCurrent:()=>current()&&entry.contains(source)&&!source.closest('[hidden]')
  });
 }
 function updateControls(){
  field.disabled=busy||!data||conflict;
  save.disabled=busy||!data||conflict||field.value.trim()===data.practice.original;
  draftTools.setDisabled(busy||!data||!field.value.trim());
  correction.disabled=busy||conflict||!!data&&!data.ai_enabled;
  if(data&&!data.ai_enabled)correction.title='현재 AI 다듬기를 이용할 수 없어요.';
 }
 function paintLinked(items){
  if(kind!=='vocab')return;
  group.stop(linked);
  linkedList.replaceChildren();linkedStatus.textContent=items.length?'연결된 오답 '+items.length+'개':'연결된 오답 없음';
  for(const item of items){
   const row=make('div','vocab-linked-row'),after=make('p','',item.after);
   row.append(make('p','tiny','Before · '+item.before),after,writingPractice(after,'오답노트'));
   linkedList.append(row);
  }
  if(items.length)linkedList.append(notebookLabel(button('전체 오답노트','secondary',()=>{if(current())void openMyMistakes()}),'mistake'));
 }
 function paintResult(){
  group.stop(panel);
  result.replaceChildren();const practice=data?.practice;
  if(!practice?.corrected||field.value.trim()!==practice.original)return;
  const after=make('p','vocab-corrected-text',practice.corrected),feedback=make('div','vocab-correction-feedback');
  const blocks=String(practice.feedback||'').split(/\n\s*\n/).filter(x=>x.trim());
  const points=blocks.map(x=>x.split('\n')[0]).filter(x=>/^\[(필수 교정|표현 제안)\].*→/.test(x));
  const explanation=blocks.map(x=>/^\[(필수 교정|표현 제안)\].*→/.test(x.split('\n')[0])?x.split('\n').slice(1).join('\n'):x).filter(Boolean).join('\n');
  if(explanation){feedback.append(make('h4','','AI Feedback'),studioFeedbackList(explanation))}
  if(points.length)feedback.append(studioFeedbackList(points.map(line=>line.replace('[필수 교정]','[다듬기]')).join('\n'),{kind:'learning',separator:/\n/}));
  result.append(make('strong','','After Edit'),after,writingPractice(after,'After Edit'),feedback);
  const candidates=data.candidates||[];
  if(!candidates.length)return;
  const selection=make('div','vocab-mistake-selection'),checked=new Set();
  const add=button('선택한 오답 저장','secondary',async()=>{
   if(!current()||busy||!checked.size)return;
   busy=true;updateControls();add.disabled=true;
   try{
    const next=await write('save_mistakes',{keys:[...checked]});if(!current())return;
    data=next;paintResult();paintLinked(data.mistakes);
    if(next.saved){setStudioNotice(status);notebookSavedNotice('mistake')}
    else if(data.candidates.some(x=>!x.saved))setStudioNotice(status,'오답노트 저장 한도를 확인해 주세요.','error');
    else{setStudioNotice(status);notebookSavedNotice('mistake',true)}
   }catch(e){if(current())setStudioNotice(status,e.message,'error')}
   finally{busy=false;if(current())updateControls()}
  });
  add.disabled=true;
  for(const candidate of candidates){
   const item=make('label','vocab-mistake-choice'),check=make('input');check.type='checkbox';check.disabled=!!candidate.saved;
   check.checked=!!candidate.saved;check.onchange=()=>{if(check.checked)checked.add(candidate.key);else checked.delete(candidate.key);add.disabled=!checked.size||busy};
   item.append(check,make('span','',candidate.before+' → '+candidate.after+(candidate.saved?' · 저장됨':'')));selection.append(item);
  }
  selection.append(notebookLabel(add,'mistake'));result.append(selection);
 }
 function apply(next){data=next;field.value=data.practice.original;paintResult();paintLinked(data.mistakes||[]);updateControls()}
 async function ensure(){
  if(data)return true;
  if(!loadPromise)loadPromise=(async()=>{
   setStudioNotice(status,'불러오는 중…','info');field.disabled=true;
   try{const next=await read();if(!current())return false;apply(next);setStudioNotice(status,data.ai_enabled?'':'현재 AI 다듬기를 이용할 수 없어요.','info');return true}
   catch(e){if(current())setStudioNotice(status,e.message,'error');return false}
   finally{loadPromise=null;if(current())updateControls()}
  })();
  return loadPromise;
 }
 async function submit(action){
  if(!current()||busy||conflict||!await ensure()||!current()||busy)return;
  const original=field.value.trim();
  if(action==='correct'&&!original){setStudioNotice(status,'영어 문장을 먼저 입력해 주세요.','error');field.focus();return}
  if(action==='correct'&&!data.ai_enabled)return;
  busy=true;updateControls();
  try{
   if(action==='correct'&&!await requestStudyNotice('vocabCorrection',{current}))return;
   if(!current())return;
   setStudioNotice(status,action==='correct'?'다듬는 중…':'저장 중…','info');
   const next=await write(action,{original,...(action==='correct'?{consent:true}:{})});
   if(!current())return;
   apply(next);setStudioNotice(status,action==='correct'?'문장을 다듬었어요.':'문장을 저장했어요.','success');
  }catch(e){
   if(!current())return;
   setStudioNotice(status,e.message,'error');
   // The server may have committed the draft before a provider failure.
   // Recover its revision only when it is the same draft; never overwrite
   // a different tab's edit with an automatic retry.
   try{const latest=await read();if(!current())return;
    if(latest.practice.original===original){apply(latest)}
    else if(latest.practice.revision!==data.practice.revision){conflict=true;panel.dataset.conflict='true';setStudioNotice(status,'다른 화면에서 문장이 변경되었어요. 입력한 문장을 복사한 뒤 다시 열어 주세요.','error')}
   }catch{}
  }finally{busy=false;if(current())updateControls()}
 }
 const writing=button('영작하기','secondary',async()=>{
  if(!current())return;
  if(!panel.hidden){group.stop(panel);panel.hidden=true;writing.setAttribute('aria-expanded','false');return}
  practice?.closePractice?.();show();if(await ensure()&&current())field.focus()
 });
 writing.setAttribute('aria-expanded','false');writing.setAttribute('aria-controls',panel.id);
 const correction=button('AI 다듬기','secondary',async()=>{if(!current()||busy)return;await submit('correct')});
 const mistakes=button('오답노트','secondary',async()=>{
  if(!current())return;
  linked.hidden=!linked.hidden;mistakes.setAttribute('aria-expanded',String(!linked.hidden));
  if(linked.hidden){group.stop(linked);return}
  linkedStatus.textContent='불러오는 중…';
  try{const next=await read();if(!current()||linked.hidden)return;paintLinked(next.mistakes)}
  catch(e){if(current())linkedStatus.textContent=e.message}
 });
 mistakes.setAttribute('aria-expanded','false');
 const save=button('문장 저장','secondary',()=>void submit('save'));
 const draftTools=writingPractice(field,'My Sentence');
 field.oninput=()=>{paintResult();updateControls();status.textContent=''};
 draftTools.setDisabled(true);save.disabled=true;
 controls.append(save,correction);panel.append(label,field,draftTools,controls,status,result);entry.append(panel);
 if(kind==='vocab'){entry.append(linked);linkedActions.append(notebookLabel(mistakes,'mistake'))}
 actions.classList.add('expression-writing-actions');
 const shadow=actions.querySelector('.study-shadow-toggle');if(shadow)shadow.before(writing);else actions.append(writing);
}

// Dictionary details stay out of recall mode, where the example would give the answer away.
function vocabularyDetails(r){
 const box=make('div','vocab-details'),facts=[r.pronunciation,r.part_of_speech].filter(Boolean).join(' · ');
 if(facts)box.append(make('p','vocab-facts',facts));
 for(const [label,text,translation] of [['문맥 속 뜻',r.context_meaning],['예문',r.example,r.example_translation],['원문',r.source_sentence]]){
  if(!text)continue;
  const line=make('p','vocab-detail');line.append(make('span','vocab-detail-label',label),document.createTextNode(text));
  if(translation)line.append(make('span','vocab-detail-translation',translation));
  box.append(line);
 }
 return box.childElementCount?box:null;
}
function syncVocabularyFolders(){
 const select=$('#vocabFolder'),names=[...new Set(vocabItems.map(r=>r.folder).filter(Boolean))].sort(),chosen=select.value;
 const option=(value,text)=>{const el=make('option','',text);el.value=value;return el};
 select.replaceChildren(option('all','전체 폴더'),option('','기본 단어장'),...names.map(name=>option('f:'+name,name)));
 select.value=chosen==='all'||chosen===''||names.includes(chosen.slice(2))?chosen:'all';
 select.closest('label').hidden=!names.length;
 $('#vocabFolderNames').replaceChildren(...names.map(name=>option(name,name)));
}
const notebookPageSize=10;
// Opening the notebook paints saved rows first and refreshes them when the server
// answers. A row the student is already using (recording, writing, editing) stays
// in place if its saved record is unchanged; every other row is rebuilt.
const notebookEntryRecords=new WeakMap();
const notebookEntryRecord=r=>JSON.stringify([r,vocabularyRecall,canUseVocabulary(),studioLearningInteractive()]);
function notebookEntryInUse(entry){
 return !!entry.querySelector('.source-study-player:not(:empty),.vocab-expression-editor:not([hidden]),.vocab-writing-panel:not([hidden],[data-conflict]),.vocab-linked-mistakes:not([hidden]),.scrap-memo-editor:not([hidden]),.scrap-card-detail:not([hidden]),details[open]');
}
function refreshNotebookEntries(list,rows,refresh){
 const records=new Map(rows.map(r=>[r.id,r])),kept=new Map();
 for(const child of [...list.children]){
  const saved=notebookEntryRecords.get(child),row=refresh&&saved?records.get(saved.id):null;
  if(row&&saved.record===notebookEntryRecord(row)&&notebookEntryInUse(child)){kept.set(row.id,child);continue}
  disposeInlineStudy(child);child.remove();
 }
 let last=null;
 return {
  // Kept rows are never detached, so their recorder, focus and drafts survive.
  keep(r){const entry=kept.get(r.id);if(entry)last=entry;return !!entry},
  add(r,entry){
   notebookEntryRecords.set(entry,{id:r.id,record:notebookEntryRecord(r)});
   if(last)last.after(entry);else list.prepend(entry);
   last=entry;
  }
 };
}
let vocabularyRecall='off';
function paintVocabularyRecall(){
 const panel=$('#vocabRecallControls');if(!panel)return;
 for(const control of panel.querySelectorAll('[data-vocab-recall]'))control.setAttribute('aria-pressed',String(control.dataset.vocabRecall===vocabularyRecall));
}
function mountVocabularyRecall(entry,expression,meaning,pronunciation){
 if(vocabularyRecall==='off'||!meaning?.textContent.trim())return;
 const target=vocabularyRecall==='expression'?expression:meaning;
 const reveal=button(vocabularyRecall==='expression'?'영어 표현 보기':'뜻 보기','secondary vocab-reveal',()=>{target.hidden=!target.hidden;if(vocabularyRecall==='expression'){pronunciation.setPracticeHidden(target.hidden)}reveal.textContent=target.hidden?(vocabularyRecall==='expression'?'영어 표현 보기':'뜻 보기'):'다시 가리기';reveal.setAttribute('aria-expanded',String(!target.hidden))});
 target.hidden=true;if(vocabularyRecall==='expression'){pronunciation.setPracticeHidden(true);}reveal.setAttribute('aria-expanded','false');target.after(reveal);
}
for(const control of document.querySelectorAll('[data-vocab-recall]'))control.onclick=()=>{vocabularyRecall=control.dataset.vocabRecall;renderVocabulary()};

function deleteNotebookItem(owner,r,kind,status){
 const current=()=>student?.id===owner;
 studioUndoableDelete(r.id,{
  paint:()=>{if(current())kind==='vocab'?renderVocabulary(true):renderScraps(true)},
  commit:async()=>{
   if(!current()||!canUseVocabulary())return;
   if(local)extraSave(extraRows().filter(x=>!(x.id===r.id&&x.kind===kind&&x.owner===owner)));
   else await api('studio/action',{action:kind+'_delete',id:r.id});
   if(current())await loadVocabulary();
  },
  failed:e=>{if(current())setStudioNotice(status,e.message,'error')}
 });
}
function renderVocabulary(refresh=false){
 const list=$('#vocabList'),nav=$('#vocabPager'),owner=student?.id;
 syncVocabularyFolders();
 const folder=$('#vocabFolder').value;
 const filtered=filterSavedItems(vocabItems.filter(r=>!studioDeletePending(r.id)),'vocabMonth','vocabSearch',r=>folder==='all'||(r.folder||'')===folder.slice(2)),batch=studioListPage(filtered,vocabPage,notebookPageSize);
 const entries=refreshNotebookEntries(list,batch.items,refresh===true);
 paintVocabularyRecall();
 $('#vocabCount').textContent=filtered.length+'개';
 const scope=$('#vocabScope');
 if(scope.dataset.owner!==qaIdentity()){
  scope.dataset.owner=qaIdentity();
  scope.replaceChildren(...(canUseVocabulary()&&!local&&studioLearningInteractive()&&window.studioNoteBoards?[studioNoteBoards.audience('vocab')]:[]))
 }
 vocabPage=batch.page;
 if(!filtered.length)list.append(vocabItems.length?learningContentState('empty','검색 결과가 없어요.','다른 검색어 또는 날짜를 선택해 보세요.'):learningContentState('empty',studioLearningPrompts.review));
 const allowed=()=>student?.id===owner&&canUseVocabulary();
 for(const r of batch.items){
  if(entries.keep(r))continue;
  const entry=extraCard(r.expression,r.meaning),actions=make('div','notebook-entry-actions'),management=make('details','vocab-management'),managementActions=make('div','vocab-management-actions');management.append(studioMoreControl(make('summary'),'표현 관리'),managementActions);
  entry.classList.add('notebook-vocab-entry');
  const expressionTitle=entry.querySelector('b'),meaningBody=entry.querySelector('.extra-text');
  const details=vocabularyRecall==='off'&&vocabularyDetails(r);if(details)entry.append(details);
  if(r.source_kind||r.material_id)entry.append(notebookOriginLine(r));
  if(r.folder)entry.append(make('p','tiny vocab-folder','폴더 · '+r.folder));
  entries.add(r,entry);entry.append(actions);
  // The full shared player is opened only when a learner chooses a practice
  // action, rather than mounting two expanded players for every saved word.
  if(allowed()){
   const heading=make('div','vocab-entry-heading'),title=expressionTitle;
   const pronunciation=notebookPractice(r.expression,title,[r.meaning]);
   pronunciation.classList.add('vocab-pronunciation');
   title.replaceWith(pronunciation);heading.append(title);
   // Word, meaning and 영작하기 stay together; the player opens below them.
   const practiceBar=pronunciation.querySelector('.source-study-actions'),meaningRow=make('div','vocab-meaning-row');
   practiceBar.prepend(heading);practiceBar.append(management);
   meaningRow.append(meaningBody,actions);practiceBar.after(meaningRow);
   mountVocabularyRecall(entry,title,meaningBody,pronunciation);
   attachExpressionWriting(entry,actions,r,allowed,{practice:pronunciation,linkedActions:managementActions});
  }
  const closeMenu=bindStudioDropdown(management,managementActions);
  managementActions.addEventListener('click',e=>{if(e.target.closest('button'))closeMenu(true)},{capture:true});
  const edit=make('div','vocab-expression-editor'),expression=make('input'),meaning=make('textarea'),folderField=make('input');
  edit.hidden=true;entry.append(edit);
  const editButton=button('표현 편집','secondary',()=>{edit.hidden=false;expression.focus()});
  const cancel=button('취소','secondary',()=>{edit.hidden=true;management.querySelector('summary').focus()});
  expression.value=r.expression;expression.maxLength=200;expression.required=true;expression.setAttribute('aria-label','영어 표현 편집');
  meaning.maxLength=1000;meaning.value=r.meaning||'';meaning.setAttribute('aria-label','뜻 또는 예문');
  folderField.value=r.folder||'';folderField.maxLength=40;folderField.placeholder='폴더 (선택)';folderField.setAttribute('aria-label','단어장 폴더');folderField.setAttribute('list','vocabFolderNames');
  edit.append(expression,meaning,folderField,cancel,button('저장','secondary',async()=>{
   if(!allowed())return;
   try{
    if(local){const rows=extraRows(),record=rows.find(x=>x.id===r.id&&x.kind==='vocab'&&x.owner===owner);if(record){if(!expression.value.trim())throw Error('영어 표현을 입력해 주세요.');record.expression=expression.value.trim();record.meaning=meaning.value.trim();record.folder=folderField.value.trim();extraSave(rows)}}
    else await api('studio/action',{action:'vocab_update',id:r.id,expression:expression.value,meaning:meaning.value,folder:folderField.value});
    edit.hidden=true;
    if(student?.id===owner)await loadVocabulary();
   }catch(e){setStudioNotice($('#vocabStatus'),e.message,'error')}
  }));
  managementActions.append(editButton,button('삭제','danger',async()=>{
   if(allowed())deleteNotebookItem(owner,r,'vocab',$('#vocabStatus'));
  }));
 }
 studioPager(nav,batch,p=>{vocabPage=p;renderVocabulary()});
}
async function updateNotebookItem(owner,item,action,fields){
 if(student?.id!==owner||!canUseVocabulary())return;
 if(local){const rows=extraRows(),r=rows.find(x=>x.id===item.id&&x.owner===owner&&x.kind===item.kind);if(!r)throw Error('저장한 항목을 찾을 수 없습니다.');Object.assign(r,fields);extraSave(rows)}
 else await api('studio/action',{action,id:item.id,...fields});
}
let scrapItems=[],scrapPage=1;
function scrapStudyText(r){const raw=[r.title,r.expression,r.text,...(Array.isArray(r.cards)?r.cards.map(c=>c.text):[])];return [...new Set(raw.map(t=>String(t||'').trim()).filter(Boolean))].join('\n\n')}
function scrapEnglish(text){return [...new Set(String(text||'').split(/\n+|(?<=[.!?])\s+/).flatMap(s=>s.replace(/https?:\/\/[^\s]+/g,'').split(/[가-힣ㄱ-ㅎㅏ-ㅣ]+/)).map(s=>s.trim().replace(/^[\s:：·—,;()\[\]“”]+|[\s:：·—,;()\[\]“”]+$/g,'')).filter(s=>/[A-Za-z]/.test(s)))].join('\n')}
function studioCardGallery(cards,compact=false){const wrap=make('div','studio-card-gallery');const rows=Array.isArray(cards)?cards:[];for(const [i,c] of rows.slice(0,compact?1:6).entries()){if(!c||typeof c.image!=='string'||!/^[A-Za-z0-9+/=]+$/.test(c.image)||c.image.length>1500000)continue;const f=make('figure','studio-card-figure'),img=make('img');img.src='data:image/jpeg;base64,'+c.image;img.alt=String(c.text||'학습 카드 '+(i+1));img.loading='lazy';img.decoding='async';f.append(img);wrap.append(f)}if(compact&&rows.length>1)wrap.append(make('p','tiny','카드뉴스 '+rows.length+'장 · 자세히 보기'));return wrap}
function scrapPractice(r,passage=scrapStudyText(r)){const initial=scrapEnglish(passage);const e=learningOpen(r.title+' · Shadowing','scrap-practice',r.cards?.length?'이미지 속 글자는 자동 인식되지 않습니다.':''),panel=make('div','learning-practice');learningBody.append(panel);const label=make('label','','연습할 영어 문장 (수정 가능)'),field=make('textarea');field.rows=7;field.value=initial;field.maxLength=12000;field.style.width='100%';label.append(field);panel.append(label,button('연습 시작','primary',()=>{if(e!==learningEpoch||!canUseVocabulary())return;const text=scrapEnglish(field.value);if(!text.trim()){field.focus();return}openPractice(r.title,text,[],false,true,null,r)}));if(r.cards?.length)panel.append(studioCardGallery(r.cards));}
async function saveDailyScrap(p,control){if(!canUseVocabulary()||!p.published)return;const owner=student.id;control.disabled=true;try{if(local){const rows=extraRows(),key='daily:'+p.id;if(!rows.some(r=>r.kind==='scrap'&&r.owner===owner&&r.post_id===key)){if(rows.filter(r=>r.kind==='scrap'&&r.owner===owner).length>=300)throw Error('최대 300개까지 스크랩할 수 있습니다.');extraPut(rows,'scrap',owner,{post_id:key,source_type:'daily',title:p.title,text:p.content,expression:p.expression,category:p.category,post_created:p.created,rich:p.rich,attachment:p.attachment,cards:p.cards||[],...(p.slides?.length?{slides:p.slides}:{}),source:p.source,url:p.url,studio_video:!!p.studio_video})}}else await api('studio/action',{action:'daily_scrap_add',post_id:p.id});if(student?.id!==owner)return;p.scrapped=true;renderPostScrap(control,true);await loadDaily();if(scrapLessonCuts(p).length)scrapKeptNotice(scrapLessonCuts(p),r=>r.post_id==='daily:'+p.id);else centerNotice('My Notes에 저장되었습니다. 감사의 마음을 전해 보세요!')}catch(e){studioProblem(e.message);control.disabled=false}}
function renderScraps(refresh=false){const list=$('#scrapList'),nav=$('#scrapPager'),owner=student?.id;const filtered=filterSavedItems(scrapItems.filter(r=>!studioDeletePending(r.id)),'scrapMonth','scrapSearch',r=>$('#scrapSource').value==='all'||notebookSourceKind(r)===$('#scrapSource').value);const batch=studioListPage(filtered,scrapPage,5);const entries=refreshNotebookEntries(list,batch.items,refresh===true);scrapPage=batch.page;if(!filtered.length)list.append(learningContentState('empty',scrapItems.length?'검색 결과가 없어요.':'아직 스크랩한 게시글이 없어요.',scrapItems.length?'다른 검색어 또는 날짜를 선택해 보세요.':'커뮤니티에서 저장한 게시글이 이곳에 표시돼요.'));for(const r of batch.items){if(entries.keep(r))continue;const daily=r.source_type==='daily'||String(r.post_id).startsWith('daily:');const p={...r,content:r.text,created:r.post_created};const entry=make('article',(daily?'daily-post':'board-post')+' saved-post'),meta=make('div',daily?'daily-meta':'board-top');meta.append(make('span','pill',notebookSourceLabels[notebookSourceKind(r)]||'Scrap'),make('span','tiny',boardDate(r.post_created||r.created)));if(r.source)meta.append(make('span','tiny',r.source));const headings=[];if(r.expression)headings.push(make('h3','',r.expression));if(r.title&&r.title!=='Saved excerpt')headings.push(make(r.expression?'h4':'h3','',r.title));const body=make('div',daily?'daily-text':'board-content');renderRich(body,r.text,r.rich);const layout=postContentLayout(body,postMedia(p),headings);if(r.rich)for(const img of layout.querySelectorAll('.post-inline-previews > .inline-image-preview'))img.hidden=true;const pictured=!!(r.slide||r.slides?.length||r.pdf_cuts?.length),practised=pictured&&scrapLessonCuts(r).length>0;entry.append(meta);entry.append(layout);if(r.source_kind&&(r.source_page||r.source_id||r.material_id))entry.append(notebookOriginLine(r));if(r.attachment)layout.querySelector('.post-text-column').append(attachButton(r.attachment,'lesson_material',{scrap_id:r.id}));if(r.cards?.length)entry.append(studioCardGallery(r.cards));if(daily&&r.studio_video&&!local){const v=make('video');v.controls=true;v.preload='none';v.src='/api/studio/content-video/'+encodeURIComponent(String(r.post_id).replace(/^daily:/,''));v.style.cssText='width:100%;max-width:360px;display:block;margin:8px auto;border-radius:10px';entry.append(v)}if(r.studio_authored||r.source==='직접 작성'||r.cards?.length||r.studio_video)entry.append(studioCopyrightLine());entries.add(r,entry);const text=r.source_type==='excerpt'?r.text:scrapStudyText(r),english=scrapEnglish(text);let study;const expand=expandableStudyText(body,layout.querySelector('.post-text-column')||layout,{close:()=>study?.closePractice()});if(canUseVocabulary()&&text.trim()){
  // A picture with words is practised in its lesson, so its row has no second player.
  const sources=body.textContent.trim()?[body]:headings;
  if(!practised&&sources.length)study=passagePractice(r.title||'Scrap',sources,{
   prepare:expand,shadowing:!!english.trim(),shadowText:english,edit:passage=>scrapPractice(r,passage)
  });
  entry.append(notebookSelectionTools([body],notebookItemOrigin(r),{vocabularyOnly:true}),...(study?[study]:[]));
 }if(pictured){
  const detail=make('div','scrap-card-detail');detail.append(...entry.childNodes);
  scrapSlideCard(entry,r,detail,{
   save:async(memo,done)=>{await updateNotebookItem(owner,r,'scrap_update',{memo});done();if(student?.id===owner)await loadVocabulary()},
   remove:()=>{if(student?.id===owner&&canUseVocabulary())deleteNotebookItem(owner,r,'scrap',$('#scrapStatus'))}
  });continue;
 }const tools=make('div','board-actions');const memo=make('details','scrap-memo'),field=make('textarea');field.value=r.memo||'';field.maxLength=1000;field.setAttribute('aria-label','스크랩 메모');memo.append(make('summary','',r.memo?'메모 보기 / 편집':'메모 추가'),field,button('저장','secondary',async()=>{try{await updateNotebookItem(owner,r,'scrap_update',{memo:field.value.trim()});memo.open=false;if(student?.id===owner)await loadVocabulary()}catch(e){$('#scrapStatus').textContent=e.message}}));if(r.memo)entry.append(make('p','scrap-memo-preview',r.memo));const drop=button('삭제','secondary',()=>{if(student?.id===owner&&canUseVocabulary())deleteNotebookItem(owner,r,'scrap',$('#scrapStatus'))});drop.setAttribute('aria-label','스크랩 삭제');tools.append(memo,drop);if(canUseVocabulary()&&studioLearningInteractive()&&scrapLessonCuts(r).length)tools.append(button('공부하기','secondary',()=>openScrapLesson(r)));if(study){tools.classList.add('source-study-actions');tools.append(study.querySelector('.study-shadow-toggle'));study.querySelector('.source-study-actions').remove();study.before(tools)}else entry.append(tools)}studioPager(nav,batch,p=>{scrapPage=p;renderScraps()})}
let vocabularyReadSequence=0;
async function loadVocabulary(records){const owner=student?.id,request=++vocabularyReadSequence;if(vocabOwner!==owner){selectNotebookPane(window.studioNotes?.home()||'vocab');vocabOwner=owner;vocabPage=1;vocabItems=[];scrapItems=[];scrapPage=1;$('#vocabMonth').value='all';$('#vocabFolder').value='all';$('#scrapMonth').value='all';$('#scrapSource').value='all';vocabularyRecall='off';$('#vocabSearch').value='';$('#scrapSearch').value='';lessonSearchOwner=null;lessonSearchIndex.clear();$('#scrapList').replaceChildren();$('#scrapPager').replaceChildren();$('#scrapStatus').textContent='';$('#vocabForm').reset();setStudioNotice($('#vocabStatus'));$('#vocabList').replaceChildren();$('#vocabPager').replaceChildren()}if(!canViewMyNotes())return;
 const data=records?.owner===owner&&records?.items?records:await workspace();
 if(request!==vocabularyReadSequence||student?.id!==owner||!canViewMyNotes())return;
 const owned=data.items.filter(r=>r.owner===owner),notes=new Map();for(const item of owned){if(item.kind==='note'&&!notes.has(item.booking))notes.set(item.booking,item)}lessonSearchOwner=owner;lessonSearchIndex=new Map(Array.from(notes,([booking,r])=>[booking,[r.title,r.teaching_materials,r.text,r.hw_previous,r.hw_today,r.attachment?.name].filter(Boolean).join(' ')]));paginateLessonNotes();vocabItems=owned.filter(r=>r.kind==='vocab').sort((a,b)=>Number(b.created)-Number(a.created));scrapItems=owned.filter(r=>r.kind==='scrap').sort((a,b)=>Number(b.created)-Number(a.created));renderVocabulary(true);renderScraps(true)}
$('#vocabForm').onsubmit=async e=>{e.preventDefault();const owner=student?.id;if(!owner||admin||student?.guest_trial||config.review)return;const f=e.target,submit=f.querySelector('button[type=submit]'),x=Object.fromEntries(new FormData(f));if(submit.disabled)return;x.expression=x.expression.trim();x.meaning=x.meaning.trim();if(!x.expression){setStudioNotice($('#vocabStatus'),'영어 표현을 입력해 주세요.','error');return}submit.disabled=true;try{if(local){const rows=extraRows();if(rows.filter(r=>r.kind==='vocab'&&r.owner===owner).length>=300)throw Error('최대 300개까지 저장할 수 있습니다.');extraPut(rows,'vocab',owner,{expression:x.expression,meaning:x.meaning})}else {const result=await api('studio/action',{action:'vocab_add',expression:x.expression,meaning:x.meaning});if(student?.id!==owner||admin)return;if(result.already_saved){setStudioNotice($('#vocabStatus'));notebookSavedNotice('vocab',true);return}}if(student?.id===owner&&!admin){f.reset();setStudioNotice($('#vocabStatus'));notebookSavedNotice('vocab');vocabPage=1;await loadVocabulary()}}catch(e){if(student?.id===owner&&!admin)setStudioNotice($('#vocabStatus'),e.message,'error')}finally{submit.disabled=false}};
