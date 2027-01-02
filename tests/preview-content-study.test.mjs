import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const script=readFileSync(new URL('../frontend/js/scrap-lesson.js',import.meta.url),'utf8');
const fixture={id:'two',text:'Nine judges sit around one big table. They have one question.',meaning:'판사 아홉 명이 큰 탁자에 둘러앉아요.',words:[{expression:'fire',meaning:'불'},{expression:'judge',meaning:'판사'},{expression:'question',meaning:'질문'}]};
const question={question:'How many judges sit around one big table?',answer:'Nine judges sit around one big table.',evidence:'Nine judges sit around one big table.',discussion:'Would you enjoy being a judge?',blank:'judges',hint:'판사',distractors:[],blank_distractors:[],speaking:'Explain the situation in your own words.'};
const rowFor=cut=>({id:cut.id,source:cut.text,state:'ready',levels:{easy:{...question,distractors:['Three people sit.','Five people sit.'],blank_distractors:['friends','children']},normal:question,hard:{...question,question:'What can you infer about the meeting?'}}});
const api=vm.runInNewContext(script+'\n;({scrapLessonCuts,scrapQuestions,scrapBlanks,scrapChoiceQuestion,scrapLessonPlace,scrapBankLevel,scrapContentCheckpoints})',{});
test('scene vocabulary follows actual inflected caption, without deleting source records',()=>{
 const row={slides:[{id:'one',text:'There is a fire.',words:[{expression:'fire',meaning:'불'}]},fixture]};
 const cuts=api.scrapLessonCuts(row);
 assert.equal(cuts[1].words.map(w=>w.expression).join(','),'judge,question');
 assert.equal(row.slides[1].words.length,3);
 assert.equal(api.scrapBlanks(cuts[1]).map(p=>p.text).join(','),'judges,question');
 assert.equal(api.scrapQuestions(cuts,[],'normal').filter(q=>q.word.base==='fire').map(q=>q.cut.id).join(','),'one');
 assert.equal(api.scrapLessonPlace({...row,lesson:{step:1,total:5,at:'two'}}).step,1);
});
test('easy is choice with meaning, normal is typed recall; no fake vocabulary or translation for text-only posts',()=>{
 const cuts=api.scrapLessonCuts({slides:[fixture]});
 const [easy]=api.scrapQuestions(cuts,[],'easy'),[normal]=api.scrapQuestions(cuts,[],'normal');
 assert.equal(easy.kind,'choice');assert.equal(easy.word.meaning,'판사');
 assert.ok(easy.options.includes('judges'));assert.equal(new Set(easy.options).size,easy.options.length);
 assert.equal(normal.kind,'type');assert.equal(normal.options.length,0);
 const fallback=api.scrapBlanks(api.scrapLessonCuts({content:'We walked through a beautiful park.'})[0])[0];
 assert.equal(fallback.word.transient,true);assert.equal(fallback.word.meaning,'');
 assert.equal(api.scrapBlanks({...fixture,activity:'read'}).length,0);
});
class Element{
 constructor(tag='div',cls='',txt=''){this.tag=tag;this.className=cls;this.children=[];this.dataset={};this.attrs={};this.style={};this.hidden=false;this.disabled=false;this._text=txt;this.classList={toggle:(name,on)=>{const c=new Set(this.className.split(' '));on?c.add(name):c.delete(name);this.className=[...c].join(' ')},add:(...names)=>names.forEach(n=>this.classList.toggle(n,true)),remove:(...names)=>names.forEach(n=>this.classList.toggle(n,false))}}
 get textContent(){return this._text+this.children.map(c=>c.textContent).join('')}
 set textContent(t){this._text=t;this.children=[]}
 get firstChild(){return this.children[0]}
 append(...nodes){for(const n of nodes)n.parent=this;this.children.push(...nodes)}
 prepend(...nodes){this.children.unshift(...nodes)}
 replaceChildren(...nodes){this.children=[];this.append(...nodes);this._text=''}
 remove(){if(this.parent)this.parent.children=this.parent.children.filter(n=>n!==this)}
 querySelector(selector){return selector.startsWith('.')?byClass(this,selector.slice(1)):undefined}
 setAttribute(k,v){this.attrs[k]=v}
 addEventListener(){}
 focus(){}
 select(){}
 contains(node){return walk(this).includes(node)}
 querySelectorAll(tags){return walk(this).filter(n=>tags.split(',').includes(n.tag))}
 click(){if(!this.disabled)return this.onclick?.()}
}
const walk=el=>[el,...el.children.flatMap(walk)];
const byClass=(el,c)=>walk(el).find(n=>n.className.split(' ').includes(c));
const byText=(el,t)=>walk(el).find(n=>n.tag==='button'&&n.textContent===t);
function harness(level,options={}){
 const body=new Element(),updates=[],make=(tag,cls='',txt='')=>new Element(tag,cls,txt);
 const button=(label,cls,fn)=>{const b=make('button',cls,label);b.onclick=fn;return b};
 const ctx={make,button,submitButton:(label,cls)=>button(label,cls),document:{createTextNode:t=>make('text','',t),activeElement:null},
  learningBody:body,learningDialog:make('dialog'),student:{id:'test'},learningOpen:()=>1,learningEpoch:1,canUseVocabulary:()=>true,
  studioLearningInteractive:()=>true,localStorage:{getItem:()=>level,setItem(){}},vocabItems:[],stopPractice(){},disposeInlineStudy(){},
  postSlideUrl:()=>'/fixture',passagePractice:()=>make('div','source-study-player','Shadowing'),
  updateNotebookItem:async(...args)=>updates.push(args),studioProblem(){throw Error('unexpected persistence error')},
  local:false,api:async()=>({items:[rowFor(fixture)]}),studioFeedbackList:t=>new Element('p','',t),setStudioNotice:(node,t='')=>{node.textContent=t},...options};
 const open=vm.runInNewContext(script+'\nopenScrapLesson',ctx);const row={id:'s',post_id:'daily:fixture',title:'Test',slides:[{...fixture,data:'fixture'}]};
 open(row);return {body,row,updates,ready:()=>new Promise(r=>setImmediate(r)),next:()=>byClass(body,'scrap-lesson-nav').children[1].click(),back:()=>byClass(body,'scrap-lesson-nav').children[0].click()};
}
test('real study controller separates read, shadow, recall, application and review; answer image stays hidden',async()=>{
 for(const level of ['easy','normal','hard']){
  const h=harness(level),{body}=h;await h.ready();const count=()=>byClass(body,'scrap-lesson-count').textContent;
  assert.match(count(),/^Read & Understand/);assert.ok(!body.textContent.includes('fire'));
  assert.equal(byClass(body,'source-study-player'),undefined);
  byText(body,'한국어 보기').click();assert.equal(byClass(body,'scrap-lesson-korean').hidden,false);
  h.next();assert.match(count(),/^Listen & Shadow/);assert.ok(byClass(body,'source-study-player'));
  h.next();assert.match(count(),/^Recall/);assert.equal(byClass(body,'scrap-lesson-picture').hidden,true);
  assert.equal(byClass(body,'source-study-player'),undefined);
  if(level==='easy')assert.ok(byClass(body,'scrap-lesson-options').children.every(n=>n.tag==='button'));
  else if(level==='normal')assert.ok(byClass(body,'scrap-lesson-write'));
  else {assert.ok(walk(body).find(n=>n.tag==='textarea'));assert.equal(byClass(body,'scrap-lesson-english'),undefined)}
  h.next();assert.equal(count(),'Apply · 활용하기');assert.equal(byClass(body,'scrap-lesson-picture').hidden,true);
  assert.ok(!h.row.lesson?.done);
  h.next();assert.match(count(),/^Review/);assert.equal(byClass(body,'scrap-lesson-picture').hidden,true);
 }
});

test('Claude bank is source and level scoped; checkpoints recur without local generation',()=>{
 const cuts=Array.from({length:13},(_,i)=>({...fixture,id:String(i)}));
 const bank=new Map(cuts.map(c=>[c.id,rowFor(c)]));
 const checkpoints=api.scrapContentCheckpoints(cuts,bank,'normal');
 assert.equal([...checkpoints.keys()].join(','),'2,5,8,11,12');
 assert.equal([...checkpoints].filter(([,q])=>q.discussion).map(([i])=>i).join(','),'5,11,12');
 assert.equal(api.scrapContentCheckpoints(cuts,new Map(),'normal').size,0);
 assert.equal(api.scrapBankLevel({...cuts[2],text:'unrelated'},bank,'normal'),null);
 assert.match(api.scrapBankLevel(cuts[2],bank,'hard').question,/infer/);
});
test('missing bank permits reading and recall but does not invent content questions',async()=>{
 const h=harness('normal',{api:async()=>({items:[]})});await h.ready();
 assert.equal(byClass(h.body,'scrap-lesson-checkpoint'),undefined);
 h.next();h.next();
 assert.ok(h.body.textContent.includes('AI 영작 문제 준비 중'));
 assert.ok(walk(h.body).find(n=>n.attrs['aria-label']==='원문 영작'));
 assert.equal(byClass(h.body,'scrap-lesson-checkpoint'),undefined);
});
test('written answers stay editable during navigation and evidence is gated by an answer',async()=>{
 const h=harness('normal'),{body}=h;await h.ready();
 const field=()=>walk(body).find(n=>n.attrs['aria-label']==='내용 이해 영어 답변');
 const discussion=()=>walk(body).find(n=>n.attrs['aria-label']==='Discussion 영어 답변');
 const evidence=()=>walk(body).find(n=>n.textContent.startsWith('원문 근거:')&&n.tag==='p');
 assert.equal(byText(body,'답변 확인').disabled,true);
 assert.ok(discussion());
 field().value='Nine judges sit together.';field().oninput();
 discussion().value='I think they should listen carefully.';discussion().oninput();
 byText(body,'답변 확인').click();
 assert.match(evidence().textContent,/Nine judges sit around one big table/);
 h.next();assert.equal(field(),undefined);
 h.next();assert.equal(byClass(body,'scrap-lesson-picture').hidden,true);assert.equal(field(),undefined);
 h.back();h.back();
 assert.equal(field().value,'Nine judges sit together.');
 assert.equal(discussion().value,'I think they should listen carefully.');
 assert.equal(evidence(),undefined);
 assert.equal(h.updates.length,0);
});

test('AI feedback is opt-in, keeps original and rejects stale responses',async()=>{
 const requests=[],consents=[];let allow=false,resolve;
 const h=harness('normal',{local:false,requestStudyNotice:async(kind)=>{consents.push(kind);return allow},
  api:(path,data)=>{if(path.startsWith('learning/content-questions?'))return Promise.resolve({items:[rowFor(fixture)]});requests.push({path,data});return new Promise(r=>resolve=r)},
  studioFeedbackList:t=>new Element('p','',t),setStudioNotice:(node,t='')=>{node.textContent=t}});
 await h.ready();
 const field=()=>walk(h.body).find(n=>n.attrs['aria-label']==='내용 이해 영어 답변');
 const correct=()=>byText(h.body,'AI 교정');
 assert.ok(correct().disabled);field().value='There is nine judges.';field().oninput();
 await correct().click();assert.equal(requests.length,0);assert.deepEqual(consents,['contentCorrection']);
 allow=true;const first=correct().click();await new Promise(r=>setImmediate(r));assert.equal(requests.length,1);
 assert.equal(requests[0].path,'learning/content-writing');assert.equal(requests[0].data.kind,'comprehension');
 assert.match(requests[0].data.source,/Nine judges/);
 field().value='Nine judges sit.';field().oninput();resolve({corrected:'There are nine judges.',feedback:'교정',content_feedback:'내용'});await first;
 assert.ok(!h.body.textContent.includes('다듬은 글'));assert.equal(correct().disabled,false);
 const second=correct().click();await new Promise(r=>setImmediate(r));resolve({corrected:'Nine judges sit.',feedback:'교정',content_feedback:'근거 확인'});await second;
 assert.match(h.body.textContent,/다듬은 글/);assert.match(h.body.textContent,/근거 확인/);assert.equal(field().value,'Nine judges sit.');
 assert.ok(correct().disabled);
});

test('version two starts with independent writing, optional level hints, then own question and personal response',async()=>{
 for(const level of ['easy','normal','hard']){
  const v2={...question,translation:'판사 아홉 명이 큰 탁자에 둘러앉아요.',personal_prompt:'언제 회의에 참석했나요?',personal_question:'When did you attend a meeting?',alternate_prompts:['회의에서 어떤 질문을 했나요?','회의를 어떻게 준비했나요?'],alternate_questions:['What did you ask at the meeting?','How did you prepare for the meeting?'],writing_hints:level==='normal'?['sit around']:['judges']};
  const row=rowFor(fixture);row.levels[level]={...row.levels[level],...v2};
  const spoken=[];const h=harness(level,{api:async()=>({items:[row]}),notebookOrigin:()=>({source_kind:'toofish_scrap',source_id:'s'}),passagePractice:(title,roots,options)=>{if(title==='내 질문과 답변')spoken.push(options.text());return new Element('div','source-study-player','Shadowing')}});await h.ready();h.next();h.next();
  const field=()=>walk(h.body).find(n=>n.attrs['aria-label']==='원문 영작');
  assert.ok(field());assert.equal(byClass(h.body,'scrap-lesson-english').hidden,true);
  assert.equal(byClass(h.body,'scrap-lesson-options'),undefined);
  field().value='Nine judges sit.';field().oninput();byText(h.body,'힌트').click();
  assert.equal(field().value,'Nine judges sit.');assert.match(h.body.textContent,level==='hard'?/judges/:/____/);
  byText(h.body,'다음 · 질문 만들기').click();
  const ask=walk(h.body).find(n=>n.attrs['aria-label']==='나에 관한 영어 질문');
  assert.ok(ask);ask.value='When did you attend a meeting?';ask.oninput();
  byText(h.body,'다음 · 나의 답변').click();
  assert.ok(walk(h.body).find(n=>n.attrs['aria-label']==='나의 경험 영어 답변'));
  assert.ok(byText(h.body,'내 질문 단어장 추가'));assert.ok(byText(h.body,'내 질문 스크랩'));
  const answer=walk(h.body).find(n=>n.attrs['aria-label']==='나의 경험 영어 답변');assert.ok(byText(h.body,'내 질문과 답변 말하기').disabled);answer.value='Yesterday.';answer.oninput();
  byText(h.body,'내 질문과 답변 말하기').click();assert.deepEqual(spoken,['When did you attend a meeting?\nYesterday.']);
  answer.value='Last Monday.';answer.oninput();assert.equal(byText(h.body,'말하기 연습 닫기'),undefined);
  answer.value='Yesterday.';answer.oninput();
  byText(h.body,'다른 질문 만들어 보기').click();assert.match(h.body.textContent,/회의에서 어떤 질문/);
  const other=walk(h.body).find(n=>n.attrs['aria-label']==='나에 관한 영어 질문');other.value='What did you ask?';other.oninput();
  byText(h.body,'다른 질문 만들어 보기').click();assert.match(h.body.textContent,/회의를 어떻게 준비/);
  byText(h.body,'다른 질문 만들어 보기').click();assert.equal(walk(h.body).find(n=>n.attrs['aria-label']==='나에 관한 영어 질문').value,'When did you attend a meeting?');
  byText(h.body,'다음 · 나의 답변').click();assert.equal(walk(h.body).find(n=>n.attrs['aria-label']==='나의 경험 영어 답변').value,'Yesterday.');
 }
});
