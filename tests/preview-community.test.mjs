import test from 'node:test';
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import vm from 'node:vm';

const source=name=>readFileSync(new URL('../frontend/js/'+name+'.js',import.meta.url),'utf8');
const code=source('preview-community');
const today='2026-12-22',entry_id=today+'~01';
function fixture(){
 const state={today,ts:1234,me:{student:{public_id:'Sam'}},entries:[],board:[],
  daily:[{id:'sample',expression:'look forward to',comments:[]}],
  unavailable:()=>{throw Error('preview only')},topic:()=>({day:today,topic:'Joy?',reflection:{title:'A Letter of Joy'}})};
 const handler=vm.runInNewContext(code+'\nstudioSampleCommunity')(state);
 function request(url,data){
  const [key,query]=url.split('?');
  return handler(key,new URLSearchParams(query),data,!!data);
 }
 const save=(action,d={})=>request('student/diary',{day:today,entry_id,action,...d});
 const friends=(action,d={})=>request('friends',{action,...d});
 return {state,request,save,friends};
}

test('draft modes, private rich media and correction stay in this sample only',()=>{
 const {request,state,save}=fixture(),entries=state.entries;
 assert.equal(request('student/diary/topic').topic.reflection.title,'A Letter of Joy');
 assert.equal(request('student/diary/topic?day=2026-12-21').topic,null);
 const {item}=save('save',{original:'I goed home.',rich:['I goed home.',''],image:'YWJj'});
 assert.ok(item.image_url.startsWith('data:image/jpeg;base64,'));
 assert.equal(item.completed,false);
 save('save',{entry_id:today+'~02',original:'A different story',free_topic:true});
 assert.equal(entries.length,2);
 assert.equal(entries[0].free_topic,true);
 save('design',{design:{mood:'happy',track:'morning'}});
 const updated=item.updated;
 assert.throws(()=>save('correct',{updated}),/preview only/);
 const correction=save('correct',{updated,consent:true});
 assert.equal(correction.corrected,'I went home.');
 assert.match(correction.feedback,/샘플/);
 assert.equal(entries[1].design.mood,'happy');
 const recording={action:'save',entry_id,reference:'I went home.',audio:'UklGRg==',consent:true};
 const first=request('student/diary/recordings',recording).items[0];
 assert.ok(first.audio_url.startsWith('data:audio/wav;base64,'));
 assert.equal(entries[1].recording_count,1);
 request('student/diary/recordings',{entry_id,action:'delete',id:first.id});
 assert.equal(entries[1].recording_count,0);
 assert.equal(fixture().request('student/diary').items.length,0);
 save('delete');
 assert.equal(entries.length,1);
 assert.equal(request('student/booking'),undefined);
});

test('explicit publication, audience, retraction and comment permissions',()=>{
 const {request,save}=fixture();
 const {item}=save('save',{original:'Private text.'});
 const options={updated:item.updated,visibility:'member_only'};
 assert.throws(()=>save('publish',options),/preview only/);
 assert.throws(()=>save('publish',{...options,share_consent:true,updated:'stale'}),/preview only/);
 assert.equal(request('diary/community').items.length,1);
 save('publish',{...options,share_consent:true});
 const [post,sample]=request('diary/community').items;
 assert.equal(post.corrected,item.original);
 assert.equal(request('diary/community').topic.topic,'Joy?');
 assert.equal(request('diary/community?day='+today).topic.topic,'Joy?');
 assert.equal(request('diary/community?day=2026-11-03').topic,null);
 assert.equal(post.topic_title,'Joy?');
 assert.equal(sample.topic_title,'A little joy on the bus');
 assert.equal(request('student/diary').items[0].topic_title,'Joy?');
 assert.equal(request('student/diary').items[0].completed,true);
 assert.equal(request('diary/community?day=2026-11-03').items.length,0);
 const comment=d=>request('diary/community/comments',{post:sample.post_key,...d}).comments[0];
 const other=request('diary/community/comments?post='+sample.post_key).comments[0];
 assert.throws(()=>comment({action:'delete',id:other.id}));
 const {id}=comment({action:'add',text:'Nice!'});
 for(let n=0;n<2;n++)assert.equal(comment({action:'like',id,liked:true}).likes,1);
 assert.equal(comment({action:'delete',id}).id,other.id);
 const likers=()=>request('friends',{action:'likers',post:sample.post_key}).people;
 assert.equal(likers().map(p=>p.name).join(),'June,Alex');
 request('diary/community/like',{post:sample.post_key,liked:true});
 assert.equal(likers()[0].mine,true);assert.equal(likers().length,3);
 request('diary/community/like',{post:sample.post_key,liked:false});
 assert.throws(()=>request('diary/community/delete',{post:sample.post_key}));
 request('diary/community/delete',{post:post.post_key});
 assert.equal(request('student/diary').items[0].visibility,'private');
 save('publish',{...options,share_consent:true});
 // An edited journal keeps its audience, and its readers keep the saved version.
 const edited=save('save',{original:'A new thought.'}).item;
 assert.equal(request('diary/community').items.length,2);
 assert.notEqual(request('diary/community').items[0].corrected,'A new thought.');
 save('publish',{...options,updated:edited.updated,share_consent:true});
 assert.equal(request('diary/community').items[0].corrected,'A new thought.');
 save('publish',{visibility:'private'});
 assert.equal(request('diary/community').items.length,1);
});

test('Toofish comments, replies, hearts and thanks follow sample bookmarks',()=>{
 const {request,state}=fixture();
 const action=(op,d)=>request('daily-beatitudes/'+op,d);
 const {id}=action('comment/add',{post_id:'sample',content:'First'});
 action('comment/add',{post_id:'sample',parent_id:id,content:'Reply'});
 assert.equal(action('comment/like',{id,liked:true}).like_count,1);
 assert.equal(request('daily-beatitudes').posts[0].comments.length,2);
 action('comment/delete',{id});
 assert.equal(request('daily-beatitudes').posts[0].comments.length,0);
 assert.throws(()=>action('thanks',{post_id:'sample',thanked:true}));
 state.daily[0].scrapped=true;
 assert.equal(action('thanks',{post_id:'sample',thanked:true}).thanks_count,1);
 assert.equal(action('thanks',{post_id:'sample',thanked:false}).thanks_count,0);
});

test('garden privacy, requests, chat, water and blocking use frame-owned data',()=>{
 const {friends,state}=fixture();
 const {code}=friends('list');
 friends('scope',{audience:'private'});
 assert.equal(friends('list').audience,'private');
 assert.equal(friends('visit',{code}).mine,true);
 assert.throws(()=>friends('rename',{name:'My garden'}));
 for(let i=0;i<2;i++)friends('water',{code});
 assert.equal(state.gardenPreferences.drops,1);
 const p=friends('search',{query:'June'}).people[0];
 friends('accept',p);
 assert.equal(friends('send',{...p,text:'Hi June!'}).items[0].text,'Hi June!');
 assert.throws(()=>friends('react',{...p,id:friends('chat',p).items[0].id,reaction:'heart'}));
 friends('block',p);
 assert.throws(()=>friends('chat',p));
 assert.throws(()=>friends('visit',p));
 friends('unblock',p);
 friends('request',p);
 assert.equal(friends('search',{query:'June'}).people[0].state,'following');
});

test('sample songs generate local WAV data instead of remote players',async()=>{
 const {request}=fixture();
 assert.equal(request('diary/music?chart=trending').items.length,4);
 assert.equal(request('diary/music?q=quiet').items.length,1);
 const blobs=[];
 const context={studioSampleSession:true,URL:{createObjectURL:b=>{blobs.push(b);return 'blob:sample'}},
  Blob,document:{createElement:tagName=>({tagName,style:{}})}};
 const {appleFrame,journalClipSources}=vm.runInNewContext(code+'\n'+source('journal-music')+'\n;({appleFrame,journalClipSources})',context);
 const player=appleFrame('apple:91001');
 assert.equal(player.tagName,'audio');
 assert.equal(player.src,'blob:sample');
 assert.equal(journalClipSources('morning',{seconds:24})[0],'blob:sample');
 assert.equal(blobs[1].size,44+8000*24);
 assert.equal(await blobs[1].slice(0,4).text(),'RIFF');
});
