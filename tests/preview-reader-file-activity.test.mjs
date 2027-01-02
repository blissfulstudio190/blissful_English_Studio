import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';
const source=readFileSync(new URL('../frontend/js/reader-file-activity.js',import.meta.url),'utf8');
const create=vm.runInNewContext(source+';createReaderFileActivity');
function deferred(){let resolve,reject;const promise=new Promise((yes,no)=>{resolve=yes;reject=no});return {promise,resolve,reject}}
function fixture(prepareDisplayedSheet=()=>{}){
 const calls=[];const activity=create({paint:(...args)=>calls.push(args),hide:()=>calls.push('hide'),prepareDisplayedSheet});
 return {activity,calls};
}
test('ordinary upload retains name and clears on completion',async()=>{
 const {activity,calls}=fixture(()=>assert.fail('unexpected page preparation'));
 await activity.finish(activity.show('upload','a.pdf'));
 assert.deepEqual(calls,[['upload','a.pdf'],'hide']);
});
test('old completion cannot clear a newer upload',async()=>{
 const {activity,calls}=fixture();const old=activity.show('upload','a.pdf');const current=activity.show('upload','b.pdf');
 await activity.finish(old);assert.equal(calls.length,2);await activity.finish(current);assert.equal(calls.at(-1),'hide');
});
test('visible sheet preparation delays clearing until ready',async()=>{
 const wait=deferred();const {activity,calls}=fixture(()=>wait.promise);
 const done=activity.finish(activity.show('open'),true);assert.deepEqual(calls,[['open','']]);wait.resolve();await done;assert.equal(calls.at(-1),'hide');
});
test('account change invalidates a pending preparation',async()=>{
 const wait=deferred();const {activity,calls}=fixture(()=>wait.promise);
 const done=activity.finish(activity.show('old','private.pdf'),true);activity.reset();activity.show('new','new.pdf');wait.resolve();await done;
 assert.deepEqual(calls,[['old','private.pdf'],'hide',['new','new.pdf']]);
});
test('stale opened completion does not prepare the new document',async()=>{
 const {activity,calls}=fixture(()=>assert.fail('stale preparation'));
 const token=activity.show('old');activity.reset();await activity.finish(token,true);assert.deepEqual(calls,[['old',''],'hide']);
});
test('independent Readers do not share notice state',async()=>{
 const a=fixture(),b=fixture();const token=a.activity.show('a');b.activity.show('b');await a.activity.finish(token);assert.deepEqual(b.calls,[['b','']]);
});
test('failed preparation clears current notice and allows retry',async()=>{
 const wait=deferred();const {activity,calls}=fixture(()=>wait.promise);
 const done=activity.finish(activity.show('open'),true);wait.reject(Error('decode'));await assert.rejects(done,/decode/);assert.equal(calls.at(-1),'hide');
 await activity.finish(activity.show('retry'));assert.equal(calls.at(-1),'hide');
});
test('unstarted work does not clear a notice',async()=>{
 const {activity,calls}=fixture();activity.show('other');await activity.finish(undefined);assert.deepEqual(calls,[['other','']]);
});
