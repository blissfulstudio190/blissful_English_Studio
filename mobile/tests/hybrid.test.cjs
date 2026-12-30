const test=require('node:test');
const assert=require('node:assert/strict');
const vm=require('node:vm');
const fs=require('node:fs');
const path=require('node:path');
const {readBridgeMessage,validOfflineDocument,routeMessage}=require('../bridge.cjs');
const origin='https://blissful-english-studio.com',capability='ab'.repeat(32);
const state={type:'state',role:'member',owner:'student:alice',tab:'learning',hideTabs:false,reader:true,pushEnabled:false};
const message=(x,cap=capability)=>JSON.stringify({v:1,capability:cap,...x});
test('bridge requires the exact origin, handshake and matching account role',()=>{
 assert.deepEqual(readBridgeMessage(message(state),origin+'/?page=reader',origin,capability),{v:1,capability,...state});
 for(const url of ['https://example.com','https://blissful-english-studio.com.evil.test','http://blissful-english-studio.com'])assert.equal(readBridgeMessage(message(state),url,origin,capability),null);
 assert.equal(readBridgeMessage(message(state,'wrong'),origin,origin,capability),null);
 for(const bad of [{role:'teacher'},{role:'guest'},{role:'member',owner:'teacher'},{tab:'checkout'},{reader:'true'}])assert.equal(readBridgeMessage(message({...state,...bad}),origin,origin,capability),null);
 assert.equal(routeMessage('checkout'),null);assert.equal(routeMessage('booking').tab,'booking');
});
test('bounded native audio and offline document inputs reject malformed messages',()=>{
 const audio={type:'audio-load',id:'clip_123',owner:'student:alice',mime:'audio/mpeg',data:'YWJj',rate:1,volume:.8,deadline:0};
 assert.ok(readBridgeMessage(message(audio),origin,origin,capability));
 for(const bad of [{mime:'text/html'},{id:'../escape'},{data:'not base64!!'},{rate:10},{volume:-1},{deadline:null}])assert.equal(readBridgeMessage(message({...audio,...bad}),origin,origin,capability),null);
 const document={id:'a'.repeat(32),title:'Sample',pages:[{text:'Hello there',label:'Page 1'}],page:0,offset:4};
 assert.ok(validOfflineDocument(document));
 for(const bad of [{id:'../../x'},{page:1},{offset:999},{pages:Array(501).fill(document.pages[0])},{pages:Array(20).fill({label:'Page',text:'x'.repeat(6000)})}])assert.equal(validOfflineDocument({...document,...bad}),false);
 assert.ok(readBridgeMessage(message({type:'offline-save',owner:state.owner,document}),origin,origin,capability));
});
const source=fs.readFileSync(path.join(__dirname,'../../frontend/js/native-app-bridge.js'),'utf8');
function environment({native=true}={}){
 const outgoing=[],routes=[],signals=[];
 let blocked=false;
 const window={ReactNativeWebView:{postMessage:x=>outgoing.push(JSON.parse(x))}};
 const context=vm.createContext({window,isStudioNativeApp:()=>native,config:{},local:false,publicPage:null,sessionReady:true,admin:false,student:{id:'alice'},currentStudioView:'teacherReaderPage',
  document:{body:{},querySelector:()=>blocked?{}:null,dispatchEvent:e=>signals.push(e.type)},
  MutationObserver:class{observe(){}},Event:class{constructor(type){this.type=type}},CustomEvent:class{constructor(type,o){this.type=type;this.detail=o.detail}},
  qaIdentity:()=>context.student?'student:'+context.student.id:context.admin?'teacher':'',
  view:(...args)=>routes.push(args),openProfile:()=>routes.push(['profile']),$:()=>({click:()=>routes.push(['click'])}),
  api:()=>Promise.resolve({ok:true}),crypto:{getRandomValues:a=>{a.fill(7);return a}},
  FileReader:class{readAsDataURL(){this.result='data:audio/mpeg;base64,YWJj';this.onload()}},setTimeout,clearTimeout});
 vm.runInContext(source,context);
 const bridge=window.StudioNativeBridge;
 const receive=x=>bridge.receive({capability,...x});
 return {bridge,context,outgoing,routes,signals,receive,block:()=>{blocked=true}};
}
test('browser mode is unchanged; app handshake synchronizes and routes only authorized views',()=>{
 assert.equal(environment({native:false}).bridge,undefined);
 const e=environment();
 e.bridge.sync();assert.equal(e.outgoing.length,0);
 e.receive({type:'init',background:true});assert.equal(e.outgoing[0].owner,'student:alice');assert.equal(e.outgoing[0].reader,true);
 e.receive({type:'route',tab:'learning'});assert.equal(e.routes[0][0],'myLessons');
 e.receive({type:'route',tab:'checkout'});assert.equal(e.routes.length,1);
 e.bridge.receive({capability:'wrong',type:'route',tab:'home'});assert.equal(e.routes.length,1);
 e.block();e.receive({type:'route',tab:'booking'});assert.equal(e.routes.length,1);
 e.bridge.signedOut();assert.equal(e.outgoing.at(-1).owner,'');assert.equal(e.outgoing.at(-1).role,'guest');
 e.receive({type:'route',tab:'home'});assert.equal(e.routes.length,1);
});
test('native clip awaits readiness and propagates time, pause, finish and disposal',async()=>{
 const e=environment();e.receive({type:'init',background:true});
 const clip=e.bridge.createAudio({type:'audio/mpeg'},'student:alice');
 assert.ok(clip.native);assert.equal(e.outgoing.at(-1).type,'audio-load');
 const play=clip.play();e.receive({type:'audio-status',id:clip.id,loaded:true,playing:false,time:0,duration:9});
 await play;assert.equal(e.outgoing.at(-1).command,'play');
 let pauses=0,ends=0;clip.onpause=()=>pauses++;clip.onended=()=>ends++;
 e.receive({type:'audio-status',id:clip.id,loaded:true,playing:true,time:2,duration:9});assert.equal(clip.currentTime,2);
 clip.currentTime=4;assert.equal(e.outgoing.at(-1).command,'seek');
 e.receive({type:'audio-status',id:clip.id,loaded:true,playing:false,time:4,duration:9});assert.equal(pauses,1);
 e.receive({type:'audio-status',id:clip.id,loaded:true,playing:false,finished:true,time:9,duration:9});assert.equal(ends,1);
 clip.setDeadline(123456);assert.equal(e.outgoing.at(-1).command,'deadline');
 clip.removeAttribute('src');assert.equal(e.outgoing.at(-1).command,'dispose');
});
test('native config declares platform capabilities rather than storing credentials',()=>{
 const config=require('../app.config.js')();
 const modules=config.plugins.map(p=>typeof p==='string'?p:p[0]);
 for(const name of ['expo-audio','expo-local-authentication','expo-secure-store','expo-notifications'])assert.ok(modules.includes(name));
 assert.equal(config.android.allowBackup,false);
 assert.equal(config.plugins.find(p=>Array.isArray(p)&&p[0]==='expo-audio')[1].enableBackgroundPlayback,true);
});

test('post images are bounded and require the active Favbread session', async()=>{
 const {postShareAllowed}=require('../bridge.cjs');
 const e=environment();
 e.context.currentStudioView='sevenBeatitudes';
 e.receive({type:'init',postShare:true});
 assert.equal(e.bridge.canSharePost(),true);
 const shared=e.bridge.sharePost(['/9j/AA==','/9j/AA==']);
 const post=e.outgoing.at(-1);
 assert.equal(post.type,'share-post');
 assert.ok(readBridgeMessage(JSON.stringify(post),origin,origin,capability));
 // The website says which screens hold posts; its share window hides the tabs.
 assert.equal(e.outgoing.findLast(x=>x.type==='state').share,true);
 assert.equal(postShareAllowed({...state,share:true,hideTabs:true},post),true);
 assert.equal(postShareAllowed({...state,tab:'favbread'},post),false);
 assert.equal(postShareAllowed({...state,share:false},post),false);
 assert.equal(postShareAllowed({...state,share:true,owner:'student:bob'},post),false);
 assert.equal(readBridgeMessage(message({...state,share:'true'}),origin,origin,capability),null);
 // A whole Instagram post is 20 pictures; other messages keep the smaller limit.
 assert.ok(readBridgeMessage(message({...post,images:Array(20).fill('/9j/'+'A'.repeat(700000))}),origin,origin,capability));
 assert.equal(readBridgeMessage(message({...post,images:Array(20).fill('/9j/'+'A'.repeat(900000))}),origin,origin,capability),null);
 assert.equal(readBridgeMessage(message({...state,padding:'x'.repeat(6000000)}),origin,origin,capability),null);
 for(const images of [[],Array(21).fill('/9j/AA=='),['data:text/html,hi'],['/9j/@@=='],[null]]){
  assert.equal(readBridgeMessage(message({...post,images}),origin,origin,capability),null);
 }
 e.receive({type:'post-share-result',id:post.id,result:'opened'});
 assert.equal(await shared,'opened');
 e.context.currentStudioView='dailyBeatitudes';
 const toofish=e.bridge.sharePost(['/9j/AA==']);
 e.receive({type:'post-share-result',id:e.outgoing.at(-1).id,result:'cancelled'});
 assert.equal(await toofish,'cancelled');
 e.context.currentStudioView='teacherReaderPage';
 assert.equal(await e.bridge.sharePost(['/9j/AA==']),'failed');
});
