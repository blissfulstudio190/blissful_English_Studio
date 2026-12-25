import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';

// The kit is served as browser modules. Join the pure rules without a DOM or a build step.
const kit=file=>readFileSync(new URL('../static/speaking-kit/'+file,import.meta.url),'utf8').replace(/^import .*$/gm,'');
const rules=await import('data:text/javascript,'+encodeURIComponent(
 'const el=()=>{throw Error("DOM")},action=el;'+kit('insights.js')+kit('exam-report.js')));

const check=(question,accuracy,fluency,sounds=[],seconds=30)=>({question,seconds,metrics:{accuracy,fluency},sounds});
const hit=(sound,word,score,start)=>({sound,word,score,start,guide:'tip'});

test('missing checks are left out instead of counting as zero',()=>{
 const {delivery}=rules.combineChecks([check(1,90,null),check(8,80,70)]);
 assert.deepEqual(delivery,{checked:2,accuracy:85,fluency:70,full:true});
 // Clips of one answer count as one answer, and a short last clip weighs less.
 assert.deepEqual(rules.combineChecks([check(1,90,90),check(1,60,60,[],10)]).delivery,{checked:1,accuracy:83,fluency:83,full:true});
 assert.deepEqual(rules.combineChecks([check(1,75,null)]).delivery,{checked:1,accuracy:75,full:true});
 assert.deepEqual(rules.combineChecks([]),{delivery:null,sound:null});
 assert.equal(rules.deliveryLabel('accuracy',undefined),'');
 assert.equal(rules.deliveryLabel('accuracy',80),'Clear');
 assert.equal(rules.deliveryLabel('fluency',79),'Needs practice');
});

test('a sound missed in two words outranks one low score and keeps its own second',()=>{
 const sound=rules.weakestSound([
  check(1,80,80,[hit('v','very',10,2)]),
  check(9,80,80,[hit('θ','think',55,21.4),hit('θ','three',50,8)])]);
 assert.deepEqual(sound,{question:9,start:8,sound:'θ',guide:'tip',words:['three','think']});
 assert.equal(rules.weakestSound([check(1,80,80,[{sound:'x',word:'a',score:1}])]),null);
 assert.equal(rules.weakestSound([check(1,80,80,[hit('v','very',10)])]).start,null);
});

test('only an earlier full exam of the same type is compared, without rows it cannot support',()=>{
 const row=(attempt,exam,mode,more={})=>({attempt,exam,mode,tasks:[],band:'',...more});
 const now=row('d','opic','exam',{band:'IM2–IM3',delivery:{checked:3,accuracy:85,fluency:60}});
 const old=row('a','opic','exam',{band:'IM1–IM2'});
 const history=[row('e','opic','exam'),now,row('c','opic','practice'),row('b','toss','exam'),old];
 assert.equal(rules.previousExam(history,now),old);
 assert.equal(rules.previousExam(history,old),null);
 assert.deepEqual(rules.comparisonRows(old,now),[{label:'예상 범위',before:'IM1–IM2',after:'IM2–IM3',better:true}]);
 const lower=rules.comparisonRows(now,{...now,band:'IL–IM1',delivery:{accuracy:85}});
 assert.deepEqual(lower.map(r=>[r.label,r.better]),[['예상 범위',false],['발음',false]]);
});

test('recordings are paired by question type, never by position',()=>{
 const tasks=list=>({tasks:list.map(([task,recorded=true])=>({task,recorded}))});
 const before=tasks([['Description'],['Opinion',false],['Comparison']]),after=tasks([['Comparison'],['Opinion'],['Description'],['Description']]);
 assert.deepEqual(rules.sharedTypes(before,after),[{task:'Comparison',before:2,after:0},{task:'Description',before:0,after:2}]);
});

test('the level bar marks the predicted steps only',()=>{
 const on=(exam,band)=>rules.levelCells(exam,band).filter(c=>c.on);
 assert.deepEqual(on('opic','IM2–IM3').map(c=>c.label),['IM2','IM3']);
 assert.equal(rules.levelCells('opic','NL–NH').length,9);
 assert.equal(on('toss','120–160').length,4);
 assert.equal(rules.levelCells('toss','IM2–IM3'),null);
 assert.equal(rules.levelCells('opic',''),null);
});
