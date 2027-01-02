import test from 'node:test';
import assert from 'node:assert/strict';
import vm from 'node:vm';
import {readFileSync} from 'node:fs';

class Element{
 constructor(tag){this.tag=tag;this.children=[];this.dataset={};this.attrs={};this.className='';this.hidden=false;this.disabled=false;this.isConnected=true;
  this.classList={contains:n=>this.className.split(' ').includes(n),toggle:(n,on)=>{const classes=new Set(this.className.split(' ').filter(Boolean));on?classes.add(n):classes.delete(n);this.className=[...classes].join(' ')}};
 }
 setAttribute(k,v){this.attrs[k]=v}
 getAttribute(k){return this.attrs[k]??null}
 replaceChildren(...children){this.children=children}
 click(){if(!this.disabled)this.onclick?.()}
 querySelectorAll(){return this.children}
}
const controls=readFileSync(new URL('../frontend/js/ui-controls.js',import.meta.url),'utf8').split('// STUDIO_APP_CONTROLS')[0];
const slides=readFileSync(new URL('../frontend/js/post-slides.js',import.meta.url),'utf8');
const menuSource=slides.slice(slides.indexOf('function postSlideLearningItems('),slides.indexOf('function postSlideMenu('));
const {studioPageDots,postSlideLearningItems,button}=vm.runInNewContext(controls+menuSource+'\n;({studioPageDots,postSlideLearningItems,button})',{document:{createElement:tag=>new Element(tag)}});

test('Toofish and light home share at most seven circular positions for any slide count',()=>{
 for(const n of [2,3,7,8,19,20]){
  const box=new Element('div'),paint=studioPageDots(box,n);
  for(let i=0;i<n;i++){
   paint(i);
   assert.equal(box.children.length,Math.min(n,7));
   assert.equal(box.attrs['aria-valuetext'],(i+1)+' / '+n);
   assert.equal(box.attrs['aria-valuenow'],String(i+1));
   const active=box.children.filter(dot=>dot.classList.contains('is-current'));
   assert.equal(active.length,1);
   assert.equal(active[0].dataset.page,String(i+1));
   assert.equal(active[0].classList.contains('is-edge'),false);
   assert.ok(box.children.every(dot=>dot.attrs['aria-hidden']==='true'));
  }
 }
});

test('More menu uses current live controls, preserves disabled states and routes to existing callbacks',()=>{
 const root=new Element('article'),calls=[];
 const add=button('2개 +','secondary post-cut-add',()=>calls.push('current'));
 add.setAttribute('aria-label','이 그림의 단어 2개 추가');
 const all=button('5개 +','secondary post-cut-all',()=>calls.push('all'));
 const scrap=button('스크랩','secondary post-cut-scrap',()=>calls.push('scrap'));
 const study=button('공부하기','post-slides-study',()=>calls.push('study'));
 root.children=[study,add,all,scrap];
 study.disabled=true;
 const items=postSlideLearningItems(root);
 assert.deepEqual(Array.from(items,b=>b.dataset.postMenuAction),['words','all-words','scrap','study']);
 assert.ok(items[0].textContent.includes('2개'));
 items.forEach(b=>b.click());
 assert.deepEqual(calls,['current','all','scrap']);
 add.isConnected=false;
 items[0].click();
 assert.deepEqual(calls,['current','all','scrap']);
 const next=button('단어추가','secondary',()=>calls.push('next'));
 root.children=[next,scrap];scrap.hidden=true;
 const nextItems=postSlideLearningItems(root);
 assert.equal(nextItems.length,1);
 nextItems[0].click();
 assert.equal(calls.at(-1),'next');
});

test('A kept picture without words does not offer the whole-post lesson twice',()=>{
 const root=new Element('article'),calls=[];
 const scrap=button('저장됨','secondary post-cut-scrap',()=>calls.push('scrap'));
 scrap.setAttribute('aria-label','저장됨 · 글 전체 공부하기');scrap.dataset.wholePost='1';
 const study=button('공부하기','post-slides-study',()=>calls.push('study'));
 root.children=[scrap,study];
 const items=postSlideLearningItems(root);
 assert.deepEqual(Array.from(items,b=>b.textContent),['저장됨 · 글 전체 공부하기']);
 items[0].click();
 assert.deepEqual(calls,['scrap']);
 // A picture with words keeps its own lesson beside the whole post's.
 delete scrap.dataset.wholePost;scrap.setAttribute('aria-label','저장됨 · 이 그림 공부하기');
 assert.deepEqual(Array.from(postSlideLearningItems(root),b=>b.textContent),['저장됨 · 이 그림 공부하기','공부하기']);
});
