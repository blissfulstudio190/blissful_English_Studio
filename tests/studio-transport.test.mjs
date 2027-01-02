import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

function fixture(){
 const source=readFileSync(new URL('../frontend/js/booking-and-account.js',import.meta.url),'utf8');
 const transport=source.slice(source.indexOf('async function studioJsonRequest('),source.indexOf('function renderDur('));
 const requests=[];
 const context=vm.createContext({
  window:{},AbortController,DOMException,setTimeout,clearTimeout,structuredClone,student:{id:'member-a'},admin:false,
  fetch:(path,options)=>new Promise(resolve=>requests.push({path,options,finish:value=>resolve({ok:true,json:async()=>value})}))
 });
 const api=vm.runInContext(transport+'\n;studioJsonRequest',context);
 return {requests,api,context};
}

test('equivalent pending workspace reads share one request and independent objects',async()=>{
 const {requests,api}=fixture();
 const a=api('studio/workspace',null,'GET',{headers:{'X-Studio-Attachments':'deferred'}});
 const b=api('studio/workspace',null,'GET',{headers:{'x-studio-attachments':'deferred'}});
 assert.equal(requests.length,1);
 requests[0].finish({items:[{id:1}]});
 const [first,second]=await Promise.all([a,b]);
 first.items[0].id=2;
 assert.equal(second.items[0].id,1);
 const c=api('studio/workspace',null,'GET',{headers:{'X-Studio-Attachments':'deferred'}});
 assert.equal(requests.length,2);
 requests[1].finish({items:[]});
 await c;
});

test('projections, scoped requests, session identities and request options remain isolated',async()=>{
 const {requests,api,context}=fixture(),path='studio/workspace';
 const read=options=>api(path,null,'GET',options);
 const pending=[read({}),read({headers:{'X-Studio-Attachments':'deferred'}}),
  read({headers:{'x-studio-scope':'profile'}}),read({headers:{'x-studio-scope':'profile'}}),
  read({headers:{'X-Studio-Owner':'member-b'}}),read({noStore:true}),read({sessionCheck:true})];
 context.student={id:'member-b'};
 pending.push(read({}));
 context.admin=true;
 pending.push(read({}));
 assert.equal(requests.length,pending.length);
 requests.forEach((request,index)=>request.finish({index}));
 const results=await Promise.all(pending);
 assert.deepEqual(results.map(result=>result.index),pending.map((_,index)=>index));
});

test('writes invalidate pending reads without letting an old completion evict a new read',async()=>{
 const {requests,api}=fixture();
 const before=api('slots?date=2027-01-04');
 const write=api('booking',{date:'2027-01-04'});
 const during=api('slots?date=2027-01-04');
 assert.equal(requests.length,3);
 requests[1].finish({ok:true});
 await write;
 const after=api('slots?date=2027-01-04');
 assert.equal(requests.length,4);
 requests[0].finish({slots:['old']});
 requests[2].finish({slots:['during']});
 await Promise.all([before,during]);
 const shared=api('slots?date=2027-01-04');
 assert.equal(requests.length,4);
 requests[3].finish({slots:['new']});
 assert.deepEqual((await after).slots,['new']);
 assert.deepEqual((await shared).slots,['new']);
});
