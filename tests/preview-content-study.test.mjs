import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const script=readFileSync(new URL('../frontend/js/scrap-lesson.js',import.meta.url),'utf8');
const fixture={id:'two',text:'Nine judges sit around one big table. They have one question.',meaning:'판사 아홉 명이 큰 탁자에 둘러앉아요.',words:[{expression:'fire',meaning:'불'},{expression:'judge',meaning:'판사'},{expression:'question',meaning:'질문'}]};
const api=vm.runInNewContext(script+'\n;({scrapLessonCuts,scrapQuestions,scrapBlanks,scrapChoiceQuestion,scrapLessonPlace})',{});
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
 append(...nodes){this.children.push(...nodes)}
 prepend(...nodes){this.children.unshift(...nodes)}
 replaceChildren(...nodes){this.children=nodes;this._text=''}
 setAttribute(k,v){this.attrs[k]=v}
 addEventListener(){}
 focus(){}
 select(){}
 contains(){return false}
 querySelectorAll(tags){return walk(this).filter(n=>tags.split(',').includes(n.tag))}
 click(){if(!this.disabled)this.onclick?.()}
}
const walk=el=>[el,...el.children.flatMap(walk)];
const byClass=(el,c)=>walk(el).find(n=>n.className.split(' ').includes(c));
const byText=(el,t)=>walk(el).find(n=>n.tag==='button'&&n.textContent===t);
function harness(level){
 const body=new Element(),updates=[],make=(tag,cls='',txt='')=>new Element(tag,cls,txt);
 const button=(label,cls,fn)=>{const b=make('button',cls,label);b.onclick=fn;return b};
 const ctx={make,button,submitButton:(label,cls)=>button(label,cls),document:{createTextNode:t=>make('text','',t),activeElement:null},
  learningBody:body,learningDialog:make('dialog'),student:{id:'test'},learningOpen:()=>1,learningEpoch:1,canUseVocabulary:()=>true,
  studioLearningInteractive:()=>true,localStorage:{getItem:()=>level,setItem(){}},vocabItems:[],stopPractice(){},disposeInlineStudy(){},
  postSlideUrl:()=>'/fixture',passagePractice:()=>make('div','source-study-player','Shadowing'),
  updateNotebookItem:async(...args)=>updates.push(args),studioProblem(){throw Error('unexpected persistence error')},
  local:true};
 const open=vm.runInNewContext(script+'\nopenScrapLesson',ctx);const row={id:'s',title:'Test',slides:[{...fixture,data:'fixture'}]};
 open(row);return {body,row,updates,next:()=>byClass(body,'scrap-lesson-nav').children[1].click(),back:()=>byClass(body,'scrap-lesson-nav').children[0].click()};
}
test('real study controller separates read, shadow, recall, application and review; answer image stays hidden',()=>{
 for(const level of ['easy','normal','hard']){
  const h=harness(level),{body}=h;const count=()=>byClass(body,'scrap-lesson-count').textContent;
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
