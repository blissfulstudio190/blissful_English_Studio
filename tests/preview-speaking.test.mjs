import {test} from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const read=file=>readFileSync(new URL('../'+file,import.meta.url),'utf8');
const create=vm.runInNewContext(read('frontend/js/preview-speaking.js')+'\n;studioSampleSpeaking');
const bridgeSource=read('static/speaking-kit/bridge.js');
const bridge=vm.runInNewContext(bridgeSource.slice(bridgeSource.indexOf('function bridge('),bridgeSource.indexOf('export function hub('))+'\n;bridge',{URLSearchParams});

function sample(){
 const handler=create({owner:'demo',today:'2026-12-22',ts:100000,unavailable(){throw Error('Unavailable')}});
 return (path,data)=>{
  const [key,query]=path.split('?');
  return handler('studio/'+key,new URLSearchParams(query),data,Boolean(data));
 };
}

test('sample speaking is isolated from selected records, other owners and other handlers',()=>{
 assert.equal(create({snapshot:{},owner:'demo'})('studio/speaking-results'),undefined);
 const request=sample();
 assert.equal(request('workspace'),undefined);
 assert.throws(()=>request('speaking-results?owner=another'));
 assert.throws(()=>request('speaking-results',{account:'another',action:'delete',attempt:'sample-intro'}));
 assert.throws(()=>request('speaking-answers?attempt=sample-intro&audio=0'));
 assert.throws(()=>request('speaking-feedback',{action:'transcribe',audio:'blocked'}));
 assert.equal(request('speaking-feedback').enabled,false);
});

test('sample question reports are session-only and scoped to the sample account',()=>{
 const request=sample(),path='speaking-report',report={account:'demo',id:'opic:intro#0',reason:'wording'};
 assert.throws(()=>request(path,{...report,account:'other'}));
 assert.throws(()=>request(path,{...report,reason:'unknown'}));
 assert.equal(request(path,report).count,1);
 assert.equal(request(path,{...report,id:'other'}).count,2);
 assert.equal(sample()(path,report).count,1);
});

test('survey revisions and seen questions stay inside one sample session',()=>{
 const request=sample(),saved=request('opic-survey');
 const update={...saved,answers:[[0],[1],[2],[1],[0],[1],[3]]};
 assert.equal(request('opic-survey',update).revision,1);
 update.answers[0][0]=9;
 assert.equal(request('opic-survey').answers[0][0],0);
 assert.throws(()=>request('opic-survey',update));
 assert.equal(sample()('opic-survey').answers,null);
 const history={exam:'toss',account:'demo',seed:['one'],pending:['one','two']};
 assert.equal(request('speaking-history',history).keys.join(','),'one,two');
 assert.equal(request('speaking-history',{...history,exam:'opic',seed:[],pending:[]}).keys.length,0);
});

test('archive, retries, favorites and dates use the injected in-memory bridge without fetching audio',async()=>{
 const request=sample();
 let active=true;
 const ports=bridge('demo',()=>active,{request:(path,data)=>request('speaking-'+path,data)});
 const tasks=[{id:'toss:read:0#0',task:'Read aloud',recorded:true,assessed:false,issues:[]}];
 const payload={account:'demo',attempt:'take-1',exam:'toss',action:'save',tasks,answers:[{transcript:'An example.'}]};
 request('speaking-results',payload);
 assert.equal((await ports.results()).length,2);
 const answer=(await ports.answers(payload))[0];
 assert.equal(answer.transcript,'An example.');
 assert.equal(answer.url,undefined);
 assert.equal(answer.recorded,true);
 assert.throws(()=>request('speaking-results',{...payload,answers:[{audio:'blocked'}]}));
 const state=await ports.update({action:'date',exam:'toss',day:'2027-01-08'});
 assert.equal(state.dates.toss,'2027-01-08');
 const starred=await ports.update({action:'star',attempt:'take-1',position:0,selected:true});
 assert.equal(starred.stars.length,1);
 request('speaking-results',{...payload,answers:[{transcript:'A second example.'}]});
 assert.equal((await ports.results()).length,2);
 assert.equal((await ports.answers(payload))[0].transcript,'A second example.');
 request('speaking-results',{action:'delete',attempt:'take-1'});
 assert.equal(request('speaking-plan').stars.length,0);
 assert.equal((await ports.results()).length,1);
 assert.equal(sample()('speaking-plan').dates.toss,undefined);
 active=false;
 await assert.rejects(ports.results());
});
