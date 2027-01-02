// The contract of frontend/modules and of the page's one way into it.
import assert from 'node:assert/strict';
import {readFileSync,readdirSync} from 'node:fs';
import test from 'node:test';
import {createSpeakingExam} from '../frontend/modules/speaking/exam-data.mjs';

const root=new URL('../frontend/modules/',import.meta.url);
const names=readdirSync(root,{recursive:true}).filter(name=>name.endsWith('.mjs'));
const loaderSource=readFileSync(new URL('../frontend/js/studio-modules.js',import.meta.url),'utf8');

test('a module does nothing when it is imported and never reaches for the page',async()=>{
 assert.ok(names.length);
 for(const name of names){
  const source=readFileSync(new URL(name,root),'utf8');
  assert.doesNotMatch(source,/\b(?:window|globalThis)\.(?:studio|speaking|blissful)\w*/i,name+' uses a page global');
  // The question bank page has no other script: that module is its entry point.
  if(name!=='speaking/question-editor.mjs')await import(new URL(name,root));
 }
});

test('two exams keep separate edits and released questions',()=>{
 const first=createSpeakingExam(),second=createSpeakingExam(),size=second.catalog().length;
 first.configure({edition:6,changes:[{id:'toss:read:0#0',disabled:true}]});
 assert.equal(first.available('toss:read:0'),false);
 assert.equal(second.available('toss:read:0'),true);
 assert.ok(first.catalog().length>size);
 assert.equal(second.catalog().length,size);
});

function loader(manifest,load){
 const links=[],document={
  getElementById:id=>id==='studioModules'?{textContent:JSON.stringify(manifest)}:null,
  createElement:()=>({}),head:{append:link=>links.push([link.rel,link.href])}
 };
 const body=loaderSource.replace('import(address(urls[0]))','request(address(urls[0]))')+';return studioModules;';
 return {links,modules:new Function('document','request','console',body)(document,load,{error(){}})};
}

test('the loader fetches a feature once, asks for all its files together and retries under new addresses',async()=>{
 const asked=[];let online=false;
 const {links,modules}=loader({sample:['/a.mjs','/b.mjs','/c.mjs']},async url=>{asked.push(url);if(!online)throw Error('offline');return {mount:1}});
 assert.equal(modules.has('sample'),true);assert.equal(modules.has('other'),false);
 assert.deepEqual(asked,[]);
 await assert.rejects(modules.load('sample'),/새로고침/);
 online=true;
 const [one,two]=await Promise.all([modules.load('sample'),modules.load('sample')]);
 assert.equal(one,two);
 assert.deepEqual(asked,['/a.mjs','/a.mjs?retry=1']);
 assert.deepEqual(links.map(link=>link[1]),['/b.mjs','/c.mjs','/b.mjs?retry=1','/c.mjs?retry=1']);
 assert.ok(links.every(([rel])=>rel==='modulepreload'));
 await assert.rejects(modules.load('other'),/새로고침/);
});
