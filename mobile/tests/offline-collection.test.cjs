const {test}=require('node:test');
const assert=require('node:assert/strict');
const {normalizeVault,addDocument,removeDocument,updatePage,WEEK}=require('../offline-collection.cjs');
const doc=(n,expires=null)=>({id:String(n).padStart(32,'0'),title:'Doc '+n,expires,page:0,offset:0,pages:[{label:'Page 1',text:'one'},{label:'Page 2',text:'two'}]});
test('encrypted collection payload migrates an existing v1 single document and prunes expiry',()=>{
 const first=doc(1);const old=normalizeVault({owner:'a',expires:100,document:first},0);
 assert.deepEqual(old,{owner:'a',items:[{expires:100,document:first}]});
 const many=addDocument(old,'a',doc(2,200),0);
 assert.equal(normalizeVault(many,101).items.length,1);
 assert.equal(normalizeVault(many,201),null);
});
test('five documents, no silent eviction; same owner replacement and cross-account isolation',()=>{
 let v=null;
 for(let i=1;i<=5;i++)v=addDocument(v,'a',doc(i),0);
 assert.throws(()=>addDocument(v,'a',doc(6),0),/5개/);
 assert.equal(addDocument(v,'a',doc(1),1).items.length,5);
 assert.equal(addDocument(v,'b',doc(6),0).items.length,1);
 assert.equal(v.items[0].expires,WEEK);
});
test('per-document checkpoint and deletion preserve other documents and retention',()=>{
 let v=addDocument(addDocument(null,'a',doc(1),0),'a',doc(2),0);
 const next=updatePage(v,doc(1).id,1);
 assert.equal(next.items.find(x=>x.document.id===doc(1).id).document.page,1);
 assert.equal(next.items[0].document.page,0);
 assert.equal(next.items[1].expires,v.items[1].expires);
 assert.equal(updatePage(v,doc(1).id,3),null);
 assert.equal(removeDocument(next,doc(2).id).items.length,1);
 assert.equal(removeDocument(removeDocument(next,doc(2).id),doc(1).id),null);
});
