// Contract tests against the actual classic-script speech engine; no browser or paid API.
import { readFileSync, readdirSync } from 'node:fs';
import { createHash } from 'node:crypto';
import vm from 'node:vm';
import { test } from 'node:test';
import assert from 'node:assert/strict';
import {learningToolsSource} from './studio-sources.mjs';

const gardenArtSource=()=>['garden-growth.js','garden-art.js'].map(name=>readFileSync(new URL('../frontend/js/'+name,import.meta.url),'utf8')).join('\n');

const studioDates = readFileSync(new URL('../frontend/js/studio-dates.js', import.meta.url),'utf8');
const source = readFileSync(new URL('../frontend/js/speech-engine.js', import.meta.url), 'utf8');
const engine = vm.runInNewContext(source + '\n;StudioSpeechEngine', { setInterval, clearInterval });

const uiControls=readFileSync(new URL('../frontend/js/ui-controls.js',import.meta.url),'utf8');
const sharedLearningPrompts=vm.runInNewContext(uiControls+';studioLearningPrompts');

test('Toofish counts only detail opens, suppresses repeat views and renders only admin numbers',()=>{
 const source=readFileSync(new URL('../frontend/js/beatitudes.js',import.meta.url),'utf8').split('const toofishStatsHint=')[1].split('function dailyPostCard')[0];
 const values=new Map(),session=new Map(),requests=[];
 const store=map=>({getItem:key=>map.get(key)||null,setItem:(key,value)=>map.set(key,value)});
 let now=2e9;
 const env={admin:false,local:false,publicPage:null,config:{review:false,public:false},document:{hidden:false},window:{},navigator:{webdriver:false},
  Date:{now:()=>now},sessionStorage:store(session),localStorage:store(values),
  studioJsonRequest:async(path,body)=>requests.push([path,body.post_id]),
  canManagePosts:()=>env.admin,make:(tag,style,text)=>({tag,style,text})};
 const load=()=>vm.runInNewContext('const toofishStatsHint='+source+'\n;({recordDailyView,dailyPostStats})',{...env,get admin(){return env.admin}});
 let {recordDailyView,dailyPostStats}=load(),post={id:'fixture',published:true,engagement:{views:10,scrappers:3,vocabulary_adds:12}};
 assert.equal(dailyPostStats(post),null);
 recordDailyView(post);recordDailyView(post);
 assert.deepEqual(requests,[['daily-beatitudes/view','fixture']]);
 ({recordDailyView,dailyPostStats}=load());recordDailyView(post);assert.equal(requests.length,1);
 now+=30*60*1000+1;recordDailyView(post);assert.equal(requests.length,2);
 env.admin=true;recordDailyView({...post,id:'admin'});assert.equal(requests.length,2);
 assert.match(dailyPostStats(post).text,/10회 · 스크랩 3명 · 단어 추가 12회/);
 env.admin=false;recordDailyView({...post,id:'draft',published:false});assert.equal(requests.length,2);
 values.set('blissful.analytics.consent.v1','no');recordDailyView({...post,id:'opt-out'});assert.equal(requests.length,2);
});

test('journal display labels are shared by static destinations without changing source keys',()=>{
 const {studioJournalLabels,syncStudioJournalLabels}=vm.runInNewContext(uiControls+'\n;({studioJournalLabels,syncStudioJournalLabels})');
 const teacherHeader={dataset:{studioJournalLabel:'diary'},textContent:''};
 const sourceOption={dataset:{studioJournalLabel:'diary'},value:'journal',textContent:''};
 const unknown={dataset:{studioJournalLabel:'constructor'},textContent:'keep'};
 const root={querySelectorAll(selector){
  assert.equal(selector,'[data-studio-journal-label]');
  return [teacherHeader,sourceOption,unknown];
 }};
 syncStudioJournalLabels(root);
 syncStudioJournalLabels(root);
 assert.equal(teacherHeader.textContent,'Daily Blessing');
 assert.equal(sourceOption.textContent,teacherHeader.textContent);
 assert.equal(sourceOption.value,'journal');
 assert.equal(unknown.textContent,'keep');
 assert.equal(studioJournalLabels.learning,'My Journal');
 assert.ok(Object.isFrozen(studioJournalLabels));
});

test('shared list pages keep original rows, page sizes and filter boundaries',()=>{
 const {studioListPage,studioPageNumbers}=vm.runInNewContext(uiControls+'\n;({studioListPage,studioPageNumbers})');
 for(const size of [2,3,4,5,6,8,10,20]){
  const rows=Object.freeze(Array.from({length:2*size+1},(_,id)=>({id})));
  const last=studioListPage(rows,99,size);
  assert.equal(last.page,3);
  assert.equal(last.total,3);
  assert.equal(last.start,2*size);
  assert.equal(last.end,rows.length);
  assert.equal(last.items[0],rows.at(-1));
  assert.equal(studioListPage(rows.slice(0,size),last.page,size).page,1);
  assert.equal(studioListPage([],0,size).total,1);
  assert.deepEqual(studioListPage(rows,'2',size).items,rows.slice(size,2*size));
 }
 assert.throws(()=>studioListPage([],1,0),/page size/);
 assert.deepEqual([...studioPageNumbers(1,4)],[1,2,3,4]);
 assert.deepEqual([...studioPageNumbers(6,14)],[1,4,5,6,7,8,14]);
 assert.deepEqual([...studioPageNumbers(6,14,true)],[1,5,6,7,14]);
 assert.deepEqual([...studioPageNumbers(14,14,true)],[1,13,14]);
});

test('journal cards and original text use one comparison for a complete entry',()=>{
 const review=vm.runInNewContext(readFileSync(new URL('../frontend/js/journal-tools.js',import.meta.url),'utf8')+'\n;journalReview');
 const original='hello i am fine',corrected='Hello, I am fine.';
 const whole=review({original,corrected,feedback:'[필수 교정] '+original+' → '+corrected+'\nKeep the case.\n\n[표현 제안] missing → fine'});
 assert.equal(whole.issues.length,1);
 assert.equal(whole.issues[0].changes,whole.diff);
 assert.equal(whole.issues[0].notes,'Keep the case.');
 const repeated=review({original:'She has one. I has two.',corrected:'She has one. I have two.',feedback:'[표현 제안] has → have'});
 assert.equal(repeated.issues[0],repeated.optional[0]);
 assert.deepEqual([...repeated.issues[0].occurrences],[1]);
 assert.equal(review({original,corrected}).issues.length,0);
});

test('word-mode slices preserve the original UTF-16 positions', () => {
  const text = '😀  hello world';
  const slices = Array.from(engine.speechSlices(text, 150, 1), p => [p.text, p.start]);
  assert.deepEqual(slices, [['😀', 0], ['hello', 4], ['world', 10]]);
  for (const [word, start] of slices) assert.equal(text.slice(start, start + word.length), word);
});

test('empty source has no slices', () => {
  assert.equal(engine.speechSlices('  \n  ').length, 0);
});

test('pause, resume and stale callbacks preserve playback state', () => {
  const queued = [], states = [], errors = [];
  let completed = 0;
  const player = engine.createPracticeSpeech({
    synth: { cancel() {}, speak(u) { queued.push(u); } },
    createUtterance: text => ({ text }),
    configure: u => { u.rate = 1; },
    onState: s => states.push(s),
    onError: e => errors.push(e),
    onComplete: () => completed++,
    wordMode: () => true,
  });
  player.start('one two');
  assert.equal(queued[0].text, 'one');
  player.pause();
  queued[0].onend();
  assert.equal(player.state, 'paused');
  player.resume();
  assert.equal(queued[1].text, 'one');
  queued[0].onend();
  assert.equal(queued.length, 2);
  queued[1].onend();
  assert.equal(queued[2].text, 'two');
  queued[2].onend();
  assert.equal(player.state, 'idle');
  assert.equal(completed, 1);
  assert.deepEqual(errors, []);
  assert.deepEqual(states, ['playing', 'paused', 'playing', 'idle']);
});


// Read the actual shared source helper in isolation, with no DOM or speech provider.
const studySource = readFileSync(new URL('../frontend/js/study-source.js', import.meta.url), 'utf8');
const study = vm.runInNewContext(source+'\n'+studySource+'\n;({documentShadowRanges,visiblePartOffset,englishChunks,studyWordAt,mappedSpeechHighlighter,pdfSelectionBands,pdfReaderSpeechPlan,normalizePdfSpeechPlan,pdfPageSentenceBridge,pdfReadingAreaPlan,pdfNotePlacement,pdfTypeWidth,pdfStickyLayout,resizePdfSticky,studyClearReadingBand,studyReadingScrollDelta})', {setInterval,clearInterval});
test('document shadowing preserves repeated sentences and their original offsets', () => {
  const text = '😀 First sentence.  First sentence.\n한글 안내\nSecond sentence.';
  const parts = Array.from(study.documentShadowRanges(text),p=>[p.text,p.start]);
  assert.deepEqual(parts, [
    ['😀 First sentence.',0], ['First sentence.',text.indexOf('First sentence.',4)], ['Second sentence.',text.indexOf('Second sentence.')]
  ]);
  for (const [value,start] of parts) assert.equal(text.slice(start,start+value.length),value);
  assert.equal(study.visiblePartOffset(text,parts[1][0],parts[1][1]),text.slice(0,parts[1][1]).replace(/\s/gu,'').length);
  assert.equal(study.visiblePartOffset(text,'First sentence.',0),-1);
  assert.deepEqual(Array.from(study.englishChunks('Hello.\n한글\nHello.')),['Hello.','Hello.']);
});
test('document shadowing only uses selected text and splits long passages safely', () => {
  const part = 'Read this word '.repeat(40).trim();
  const text = 'Ignored before. '+part+' Ignored after.';
  const start=text.indexOf(part),end=start+part.length;
  const units=Array.from(study.documentShadowRanges(text,start,end));
  assert.ok(units.length>1);
  for (const unit of units){
    assert.ok(unit.text.length<=150);
    assert.ok(unit.text.match(/\S+/g).length<=28);
    assert.ok(unit.start>=start && unit.start+unit.text.length<=end);
    assert.equal(text.slice(unit.start,unit.start+unit.text.length),unit.text);
  }
  assert.equal(study.documentShadowRanges('한글 안내').length,0);
});

test('reader and shadowing agree on UTF-16 word edges, gaps and bounded lookup', () => {
  const tokens = Array.from({length:4096}, (_,i)=>({start:3+i*6,end:8+i*6}));
  const {studyWordAt} = study;
  assert.equal(studyWordAt(tokens, 1), undefined);
  assert.equal(studyWordAt(tokens, 3), tokens[0]);
  assert.equal(studyWordAt(tokens, 8), undefined);
  assert.equal(studyWordAt(tokens, 8, true), tokens[1]);
  assert.equal(studyWordAt(tokens, tokens.at(-1).end, true), undefined);
  let reads = 0;
  const observed = new Proxy(tokens,{get(array,key){if(key!=='length')reads++;return array[key]}});
  assert.equal(studyWordAt(observed,tokens.at(-1).start),tokens.at(-1));
  assert.ok(reads<=14);
});

test('a late mic grant and a late stop cannot replace or release a newer recording', async () => {
  const code = learningToolsSource();
  const pending=[],recorders=[],released=[],finished=[];
  const mediaDevices = {getUserMedia:()=>new Promise(resolve=>pending.push(resolve))};
  function grant(id,index=0){pending.splice(index,1)[0]({getTracks:()=>[{stop(){released.push(id)}}]})}
  class MediaRecorder {
    constructor(){recorders.push(this)}
    start(){this.state='recording'}
    stop(){this.state='inactive'}
  }
  const status={dataset:{}};
  const capture = vm.runInNewContext(code.slice(code.indexOf('function createStudyRecorder('),
    code.indexOf('function paintRecordButton('))+';createStudyRecorder(status)',
    {status,navigator:{mediaDevices},MediaRecorder,Blob,startRecordingClock:()=>0,clearInterval,clearTimeout,setTimeout});
  const start = () => capture.start(()=>true,()=>{},blob=>finished.push(blob.size));
  const stale=start();
  capture.dispose();
  const first=start();
  grant('first',1);assert.equal(await first,true);
  grant('stale');assert.equal(await stale,false);
  assert.equal(status.dataset.recording,'true');
  capture.dispose();
  const last=start();
  grant('last');
  assert.equal(await last,true);
  recorders[0].onstop();
  assert.deepEqual(released,['stale','first']);
  assert.equal(capture.state,'recording');
  capture.stop();
  recorders[1].ondataavailable({data:new Blob(['ok'])});
  recorders[1].onstop();
  capture.dispose();
  assert.deepEqual(released,['stale','first','last']);
  assert.deepEqual(finished,[2]);
});

test('PDF drag bands span justified spaces by printed line without painting page margins',()=>{
 const w=(left,top,right,bottom)=>({left,top,right,bottom});
 const bands=Array.from(study.pdfSelectionBands([w(.18,.10,.24,.12),w(.36,.101,.42,.121),w(.49,.102,.56,.122),w(.17,.14,.26,.16),w(.34,.141,.39,.161)]),b=>({...b}));
 assert.deepEqual(bands,[{left:.18,top:.10,right:.56,bottom:.122},{left:.17,top:.14,right:.39,bottom:.161}]);
});
test('PDF reading follows visual paragraphs and adjacent list labels, keeping stored offsets',()=>{
 const source='(5) (a) (b) (c)\nDisposing assets\nTop paragraph.\nEach year.\nSecond body.\nThird body.';
 const at=(text,left,top,right)=>({start:source.indexOf(text),end:source.indexOf(text)+text.length,left,top,right,bottom:top+.012});
 const geometry=[
  at('(5)',.10,.40,.13),at('(a)',.15,.25,.18),at('(b)',.15,.30,.18),at('(c)',.15,.35,.18),at('Disposing',.16,.40,.26),at('assets',.27,.40,.33),
  at('Top',.21,.15,.25),at('paragraph.',.26,.15,.36),at('Each',.21,.25,.26),at('year.',.27,.25,.32),at('Second',.21,.30,.27),at('body.',.28,.30,.34),at('Third',.21,.35,.26),{...at('body.',.28,.35,.34),start:source.lastIndexOf('body.'),end:source.length}
 ];
 const plan=study.pdfReaderSpeechPlan(source,geometry);
 assert.equal(plan.reordered,true);
 assert.equal(plan.text,'Top paragraph.\n(a) Each year.\n(b) Second body.\n(c) Third body.\n(5) Disposing assets');
 for(const word of geometry){const start=plan.spokenAt(word.start);assert.equal(plan.sourceAt(start),word.start);assert.equal(plan.text.slice(start,start+word.end-word.start),source.slice(word.start,word.end))}
 assert.equal(plan.sourceAt(plan.text.length),source.length);
});
test('PDF ordering preserves already correct text and uncertain matches',()=>{
 const text='One two three.';
 const words=[{start:0,end:3,left:.1,top:.1,right:.2,bottom:.12},{start:4,end:7,left:.25,top:.1,right:.3,bottom:.12},{start:8,end:14,left:.1,top:.2,right:.2,bottom:.22}];
 assert.equal(study.pdfReaderSpeechPlan(text,words).text,text);
 assert.equal(study.pdfReaderSpeechPlan('Large unmapped document material followed by One two.',words.slice(0,1)).reordered,false);
});


test('PDF annotation finds actual empty space, refuses fully occupied pages, and avoids earlier notes', () => {
  const words=[{x:.08,y:.1,w:.82,h:.08},{x:.08,y:.3,w:.82,h:.08}];
  const draft={x:.2,y:.12,kind:'type',text:'Margin note'};
  const placed=study.pdfNotePlacement(draft,words,.75);
  assert.ok(placed);
  const hits=(a,b)=>a.x<b.x+b.w && a.x+a.width>b.x && a.y<b.y+b.h && a.y+a.height>b.y;
  assert.ok(words.every(w=>!hits(placed,w)));
  assert.ok(placed.x+placed.width<=1 && placed.y+placed.height<=1);
  const next=study.pdfNotePlacement(draft,words,.75,[placed]);
  assert.ok(next && !hits(next,{x:placed.x,y:placed.y,w:placed.width,h:placed.height}));
  assert.equal(study.pdfNotePlacement(draft,[{x:0,y:0,w:1,h:1}],.75),null);
});
test('a chosen typewriter width is kept, while an automatic one still follows its text', () => {
  const draft={x:.1,y:.1,kind:'type',text:'A fairly long margin note that wraps'};
  const auto=study.pdfNotePlacement(draft,[],.75),chosen=study.pdfNotePlacement(draft,[],.75,[],{width:.8,height:0});
  assert.equal(study.pdfTypeWidth(auto,.75),null);
  assert.equal(chosen.width,.8);
  assert.equal(study.pdfTypeWidth(chosen,.75),.8);
  assert.ok(study.pdfNotePlacement(draft,[],.75,[],{width:.12,height:0}).height>chosen.height);
});

const stickyRect=(left,top,width,height)=>({left,top,width,height,right:left+width,bottom:top+height});
test('all eight sticky resize handles keep the opposite edges fixed and stay in the visual viewport',()=>{
 const start=stickyRect(200,140,350,240),view=stickyRect(25,30,720,510);
 for(const edge of ['nw','ne','sw','se','n','s','e','w']){
  for(const delta of [-900,-11,11,900]){
   const {left,top,width,height}=study.resizePdfSticky(start,edge,delta,delta,view,160);
   assert.ok(left>=view.left+8 && top>=view.top+8);
   assert.ok(left+width<=view.right-8 && top+height<=view.bottom-8);
   assert.ok(width>=268 && height>=160);
   if(!edge.includes('w'))assert.equal(left,start.left);
   if(!edge.includes('n'))assert.equal(top,start.top);
   if(!edge.includes('e'))assert.equal(left+width,start.right);
   if(!edge.includes('s'))assert.equal(top+height,start.bottom);
   if(Math.abs(delta)===11){
    assert.equal(width,start.width+(edge.includes('e')?delta:edge.includes('w')?-delta:0));
    assert.equal(height,start.height+(edge.includes('s')?delta:edge.includes('n')?-delta:0));
   }
  }
 }
});

test('sticky popups prefer the closest real page margin, including a slightly narrower one',()=>{
 const page=stickyRect(325,0,780,1200),viewport=stickyRect(0,0,1480,850);
 const place=x=>study.pdfStickyLayout({viewport,page,anchor:stickyRect(x,150,24,24),width:340,height:200});
 assert.deepEqual({...place(345)},{left:8,top:150,width:309,maxHeight:200});
 assert.deepEqual({...place(1050)},{left:1113,top:150,width:340,maxHeight:200});
});

test('sticky popups in fullscreen avoid the marked line and use mapped space without rescanning words',()=>{
 const page=stickyRect(0,0,1100,800),anchor=stickyRect(535,400,24,24);
 const options={page,viewport:page,anchor,width:320,height:166};
 const scan=study.pdfStickyLayout(options);
 assert.equal(scan.top,anchor.bottom+8);
 let reads=0;
 const words=new Proxy([{x:.02,y:.5,w:.95,h:.04},{x:.38,y:.65,w:.2,h:.1}],{
  get(array,key){if(key==='0')reads++;return array[key]}
 });
 const above=study.pdfStickyLayout({...options,words});
 assert.equal(above.top+above.maxHeight,anchor.top-8);
 const shifted=study.pdfStickyLayout({...options,words,page:stickyRect(0,-40,1100,800),anchor:stickyRect(535,360,24,24)});
 assert.equal(shifted.top,above.top-40);
 assert.equal(reads,1);
 const openSide=study.pdfStickyLayout({...options,words:[{x:.5,y:.5,w:.5,h:.1}]});
 assert.equal(openSide.left+openSide.width,anchor.left-8);
 assert.equal(openSide.top,anchor.top);
});

test('sticky popup stays in an offset visual viewport during zoom and keyboard changes',()=>{
 const page=stickyRect(-200,-450,1280,1850);
 const landscape=stickyRect(0,40,800,160),marker=stickyRect(760,110,24,24);
 const side=study.pdfStickyLayout({viewport:landscape,page,anchor:marker,width:320,height:160});
 assert.equal(side.left+side.width,marker.left-8);
 for(const h of [125,180,305,425,810]){
  const viewport=stickyRect(58,190,320,h);
  for(const dy of [-96,5,h/2-12,h-29,h+96]){
   const anchor=stickyRect(345,viewport.top+dy,24,24);
   const box=study.pdfStickyLayout({viewport,page,anchor,width:380,height:240});
   assert.ok(box.left>=viewport.left&&box.left+box.width<=viewport.right);
   assert.ok(box.top>=viewport.top&&box.top+box.maxHeight<=viewport.bottom);
   assert.ok(box.maxHeight>0&&box.maxHeight<=240);
   if(h>=305)assert.ok(box.top>=anchor.bottom+8||box.top+box.maxHeight<=anchor.top-8);
  }
 }
});

test('reading bands avoid the player overlay without changing scroll policy', () => {
 const {studyClearReadingBand}=study;
 const bounds={left:0,right:320,top:0,bottom:250};
 const word={left:40,right:120,top:110,bottom:126,width:80,height:16};
 const player={left:0,right:320,top:90,bottom:150};
 // At the top of a document, a word can move up, but cannot be moved down.
 const above=studyClearReadingBand(bounds,word,[player],{min:0,max:500});
 assert.equal(above.top,0);assert.equal(above.bottom,90);
 const below=studyClearReadingBand(bounds,word,[player],{min:-500,max:0});
 assert.equal(below.top,150);assert.equal(below.bottom,250);
 const beside=studyClearReadingBand(bounds,word,[{...player,left:200}],{min:0,max:500});
 assert.equal(beside.top,0);assert.equal(beside.bottom,250);
 assert.equal(studyClearReadingBand(bounds,word,[{...player,top:0,bottom:250}]),null);
});

test('reading scroll deltas keep the complete word clear without moving already visible content',()=>{
 const {studyReadingScrollDelta:delta}=study;
 const bounds={left:0,right:320,top:0,bottom:250},range={min:-500,max:500};
 const word={left:20,right:100,top:100,bottom:116,width:80,height:16};
 assert.deepEqual({...delta(bounds,word,[],range,range)},{dx:0,dy:0});
 const player={left:0,right:320,top:90,bottom:240};
 const tall={...word,top:110,bottom:180,height:70};
 const moved=delta(bounds,tall,[player],range,range);
 assert.ok(tall.top-moved.dy>=bounds.top);
 assert.ok(tall.bottom-moved.dy<=player.top);
 const zoomed={...word,left:340,right:420};
 const shifted=delta(bounds,zoomed,[player],range,range);
 assert.ok(zoomed.right-shifted.dx<=bounds.right);
 assert.ok(zoomed.bottom-shifted.dy<=player.top);
 assert.deepEqual({...delta(bounds,word,[{...player,top:0,bottom:250}],range,range)},{dx:0,dy:0});
});

test('a visible highlight stays put at either edge, including a narrow gap beside the dock',()=>{
 const {studyReadingScrollDelta:delta}=study;
 const bounds={left:10,right:310,top:50,bottom:250},range={min:-500,max:500};
 const word=top=>({left:10,right:90,top,bottom:top+16,width:80,height:16});
 const scroll=(rect,overlays=[],options)=>delta(bounds,rect,overlays,range,range,options);
 for(const top of [49.5,50,55,61,74,229,234,234.5]){
  assert.deepEqual({...scroll(word(top))},{dx:0,dy:0},'top '+top);
 }
 const dock={left:0,right:320,top:70,bottom:120};
 assert.equal(scroll(word(52),[dock]).dy,0);
 assert.equal(scroll(word(120),[dock]).dy,0);
 assert.notEqual(scroll(word(80),[dock]).dy,0);
 assert.ok(scroll(word(240)).dy>0);
 assert.ok(scroll(word(15)).dy<0);
 assert.ok(scroll(word(55),[],{force:true}).dy<0);
 const zoomed=scroll({...word(55),left:310,right:390});
 assert.ok(zoomed.dx>0);
 assert.equal(zoomed.dy,0);
});

test('return to a clipped PDF highlight and resume only when the current word is visible',()=>{
 const body={},root={},viewport={top:0,left:0,bottom:300,right:400,width:400,height:300};
 const box=(top,left,width,height)=>({top,left,width,height,right:left+width,bottom:top+height});
 const pane={nodeType:1,isConnected:true,parentElement:body,scrollTop:0,scrollLeft:0,clientTop:0,clientLeft:0,clientHeight:200,clientWidth:300,scrollHeight:1400,scrollWidth:300,
  getBoundingClientRect:()=>box(50,20,300,200),overflow:'auto'};
 const overlay={nodeType:1,isConnected:true,parentElement:pane,clientTop:0,clientLeft:0,clientWidth:300,clientHeight:600,overflow:'hidden',
  getBoundingClientRect:()=>box(650-pane.scrollTop,20,300,600)};
 const word={nodeType:1,isConnected:true,parentElement:overlay,clientTop:0,clientLeft:0,clientWidth:60,clientHeight:16,overflow:'hidden',
  getBoundingClientRect:()=>box(750-pane.scrollTop,40,60,16)};
 let now=0,onTimer=null,states=[];
 const api=vm.runInNewContext(studySource+'\n;({studyReadingBounds,studyReadingTargetVisible,studyScrollTarget,createStudyReadingFollow,studyFollowPlayback})',{
  window:{visualViewport:{offsetTop:0,offsetLeft:0,height:viewport.height,width:viewport.width}},
  innerHeight:300,innerWidth:400,document:{body,documentElement:root,scrollingElement:root,querySelectorAll:()=>[]},
  getComputedStyle:node=>({overflowY:node.overflow||'visible',overflowX:node.overflow||'visible'}),
  Date:{now:()=>now},setTimeout:fn=>{onTimer=fn;return 1},clearTimeout:()=>{onTimer=null}
 });
 assert.deepEqual({...api.studyReadingBounds(pane)},{top:50,bottom:250,left:20,right:320});
 assert.equal(api.studyReadingTargetVisible(word,pane),false);
 assert.equal(api.studyScrollTarget(word,pane,{force:true}),true);
 assert.equal(api.studyReadingTargetVisible(word,pane),true);
 const returned=pane.scrollTop,follow=api.createStudyReadingFollow({target:()=>word,pane:()=>pane,enabled:()=>true,onChange:state=>states.push(state)});
 follow.detach();pane.scrollTop=0;follow.scrolled();now=200;onTimer();
 assert.equal(follow.following,false);
 assert.equal(api.studyFollowPlayback(word,'playing',follow,pane),false);
 assert.equal(pane.scrollTop,0);
 pane.scrollTop=returned;follow.scrolled();now=400;onTimer();
 assert.equal(follow.following,true);assert.deepEqual(states,[false,true]);
 follow.detach();pane.scrollTop=695;follow.scrolled();now=600;onTimer();
 assert.equal(follow.following,true);
 assert.equal(api.studyFollowPlayback(word,'playing',follow,pane),false);
 assert.equal(pane.scrollTop,695);
 pane.scrollTop=0;
 for(const state of ['paused','idle','loading']){
  assert.equal(api.studyFollowPlayback(word,state,follow,pane),false);
  assert.equal(pane.scrollTop,0);
 }
 assert.equal(api.studyFollowPlayback(word,'playing',follow,pane),true);
 assert.equal(api.studyReadingTargetVisible(word,pane),true);
 // A visible spoken word must not pull focus away from a search result.
 let searching=true;
 const browsing=api.createStudyReadingFollow({target:()=>word,pane:()=>pane,enabled:()=>true,canAutoResume:()=>!searching});
 browsing.detach();now+=200;onTimer();
 assert.equal(browsing.following,false);
 assert.equal(browsing.returnToTarget(),true);
 browsing.detach();now+=200;searching=false;onTimer();
 assert.equal(browsing.following,true);
});

test('landscape PDF follows and returns via the page when the inner pane has no vertical scroll range',()=>{
 const body={},viewport={width:844,height:360},box=(top,left,width,height)=>({top,left,width,height,right:left+width,bottom:top+height});
 const root={nodeType:1,isConnected:true,scrollTop:0,scrollLeft:0,scrollHeight:2600,clientHeight:360,scrollWidth:844,clientWidth:844};
 const pane={nodeType:1,isConnected:true,parentElement:body,scrollTop:0,scrollLeft:0,scrollHeight:2200,clientHeight:2200,scrollWidth:1000,clientWidth:800,clientTop:0,clientLeft:0,overflow:'auto',
  getBoundingClientRect:()=>box(110-root.scrollTop,22,800,2200)};
 const overlay={nodeType:1,isConnected:true,parentElement:pane,overflow:'hidden'};
 let wordTop=1000;const word={nodeType:1,isConnected:true,parentElement:overlay,getBoundingClientRect:()=>box(wordTop-root.scrollTop,900-pane.scrollLeft,48,18)};
 const dock={contains:()=>false,getClientRects:()=>[{}],getBoundingClientRect:()=>box(0,0,844,54),position:'sticky'};
 let now=0,timer=null;
 const api=vm.runInNewContext(studySource+'\n;({studyFollowPane,studyReadingTargetVisible,studyScrollTarget,createStudyReadingFollow})',{
  window:{visualViewport:{offsetTop:0,offsetLeft:0,...viewport}},innerHeight:360,innerWidth:844,
  document:{body,documentElement:root,scrollingElement:root,querySelectorAll:()=>[dock]},
  getComputedStyle:node=>({overflowY:node.overflow||'visible',overflowX:node.overflow||'visible',position:node.position||'static'}),
  Date:{now:()=>now},setTimeout:fn=>{timer=fn;return 1},clearTimeout:()=>{timer=null}
 });
 assert.equal(api.studyFollowPane(pane),root);
 assert.equal(api.studyFollowPane(pane,'X'),pane);
 assert.equal(api.studyScrollTarget(word,pane),true);
 assert.equal(pane.scrollTop,0);
 assert.ok(root.scrollTop>500);
 assert.ok(pane.scrollLeft>0);
 assert.equal(api.studyReadingTargetVisible(word,pane),true);
 const returned=root.scrollTop,follow=api.createStudyReadingFollow({target:()=>word,pane:()=>pane,enabled:()=>true});
 follow.detach();root.scrollTop=0;follow.scrolled();now=200;timer();
 assert.equal(follow.following,false);
 assert.equal(api.studyScrollTarget(word,pane,{force:true}),true);
 assert.equal(api.studyReadingTargetVisible(word,pane),true);
 root.scrollTop=0;follow.scrolled();root.scrollTop=returned;follow.scrolled();now=400;timer();
 assert.equal(follow.following,true);
 wordTop=1700;
 assert.equal(api.studyScrollTarget(word,pane),true);
 assert.equal(api.studyReadingTargetVisible(word,pane),true);
});

test('live highlight return scrolls both nested and outer panes and only resumes on success',()=>{
 const body={},box=(top,left,width,height)=>({top,left,width,height,right:left+width,bottom:top+height});
 const calls=[];
 const scrollTo=function(options){
  calls.push(options.behavior);
  this.scrollTop=options.top;this.scrollLeft=options.left;
 };
 const root={scrollTop:0,scrollLeft:0,scrollHeight:1400,clientHeight:400,scrollWidth:600,clientWidth:600,scrollTo};
 const pane={nodeType:1,isConnected:true,parentElement:body,scrollTop:0,scrollLeft:0,scrollHeight:1200,clientHeight:600,scrollWidth:440,clientWidth:440,clientTop:0,clientLeft:0,overflow:'auto',scrollTo,
  getBoundingClientRect:()=>box(48-root.scrollTop,0,440,600)};
 const word={nodeType:1,isConnected:true,parentElement:pane};
 const range={startContainer:{parentElement:word},getClientRects:()=>[box(1228-root.scrollTop-pane.scrollTop,20,80,16)]};
 const blocker={contains:()=>false,getClientRects:()=>[{}],getBoundingClientRect:()=>box(0,0,600,400),position:'fixed'};
 let blocked=false;
 const api=vm.runInNewContext(studySource+'\n;({studyReadingTargetVisible,createStudyReadingFollow})',{
  window:{visualViewport:{offsetTop:0,offsetLeft:0,width:600,height:400}},innerHeight:400,innerWidth:600,
  document:{body,documentElement:root,scrollingElement:root,querySelectorAll:()=>blocked?[blocker]:[]},
  getComputedStyle:node=>({overflowY:node.overflow||'visible',overflowX:node.overflow||'visible',position:node.position||'static'}),
  setTimeout:()=>1,clearTimeout:()=>{}
 });
 const follow=api.createStudyReadingFollow({target:()=>range,pane:()=>pane,enabled:()=>true});
 follow.detach();
 assert.equal(api.studyReadingTargetVisible(range,pane),false);
 assert.equal(follow.returnToTarget(),true);
 assert.ok(pane.scrollTop>0&&root.scrollTop>0);
 assert.ok(calls.length>=2&&calls.every(behavior=>behavior==='instant'));
 assert.equal(follow.following,true);
 blocked=true;follow.detach();
 assert.equal(follow.returnToTarget(),false);
 assert.equal(follow.following,false);
 blocked=false;
 assert.equal(follow.returnToTarget(),true);
 assert.equal(api.studyReadingTargetVisible(range,pane),true);
});

test('shared action icons preserve labels and skip existing and authored controls', () => {
  const source = readFileSync(new URL('../frontend/js/workspace-ui.js', import.meta.url), 'utf8');
  const script = source.slice(source.indexOf('// Shared text + icon action vocabulary.'));
  const styles = new URL('../frontend/styles/', import.meta.url);
  const css = readdirSync(styles).map(name => readFileSync(new URL(name, styles), 'utf8')).join('');
  const button = (label, options = {}) => ({
    nodeType: 1, isConnected: true, label, dataset: {}, reads: 0,
    options,
    get textContent(){this.reads++;return this.label},
    matches(selector) {
      return selector === 'button' || (selector.includes('data-study-icon') && !!this.options.study);
    },
    querySelector() {return this.options.svg ? {} : null},
    closest(selector) {return selector === 'button' ? this : this.options.excluded ? {} : null},
    removeAttribute(name) {if (name === 'data-action-icon') delete this.dataset.actionIcon},
  });
  const cases = [
    ['수업 예약하기','calendar'], ['통합 검색','search'], ['단어장 복습 · 0','repeat'], ['내 학습 검색','search'], ['학습 검색','search'],
    ['오답노트 · 3','mistakes'], ['Urgent','urgent'], ['Important','star'],
    ['예약 확인','calendar'], ['수강권 충전','ticket'], ['저장','save'], ['삭제','trash'],
    ['이메일 보내기','mail'], ['Reader','book'], ['Shadowing','practice'], ['결제하기','wallet'],
    ['내 문서함','library'], ['My Library','library'], ['수업 자료','folder'],
    ['사진 추가','image'], ['사진 삽입','image'], ['텍스트 붙여넣기','clipboard'], ['복사','copy'],
    ['연습 시작','practice'], ['Listen & Practice','practice'], ['쉐도잉','practice'], ['편집','edit'],
    ['+ Add student','plus'], ['My Journal','note'], ['Daily Blessing','note'], ['My Notebook','vocab'], ['새 일기','plus'], ['공개 범위 · 게시','send'],
  ];
  const controls = cases.map(([text]) => button(text));
  const excluded = [button('저장',{svg:true}),button('Reader',{study:true}),button('저장',{excluded:true})];
  const body = {nodeType:1,matches:()=>false,closest:()=>null,querySelectorAll:()=>[...controls,...excluded]};
  let observer, observedOptions;
  vm.runInNewContext(uiControls+script, {
    document:{readyState:'complete',body},
    MutationObserver: class { constructor(callback){observer=callback} observe(_target, options){observedOptions=options} },
  });
  for (const [index,[text,icon]] of cases.entries()) {
    assert.equal(controls[index].dataset.actionIcon,icon,text);
    assert.equal(controls[index].textContent,text);
    assert.ok(css.includes('[data-action-icon="'+icon+'"]'),icon);
  }
  for (const element of excluded) assert.equal(element.dataset.actionIcon,undefined);
  const added = button('오답노트 · 12');
  observer([{type:'childList',target:body,addedNodes:[added]}]);
  assert.equal(added.dataset.actionIcon,'mistakes');
  assert.equal(added.reads,1);
  // A single delivery can report both text and child-list changes for one
  // button, including the same newly inserted node in more than one record.
  added.label='오답노트 · 15';
  observer([
    {type:'characterData',target:{nodeType:3,parentElement:added}},
    {type:'childList',target:added,addedNodes:[]},
    {type:'childList',target:body,addedNodes:[added,added]},
  ]);
  assert.equal(added.reads,2);
  assert.equal(added.dataset.actionIcon,'mistakes');
  added.options.study=true;
  observer([{type:'attributes',attributeName:'data-study-icon',target:added}]);
  assert.equal(added.dataset.actionIcon,undefined);
  assert.equal(added.reads,2); // Explicit Reader controls never need label classification.
  added.options.study=false;
  observer([{type:'attributes',attributeName:'data-study-icon',target:added}]);
  assert.equal(added.dataset.actionIcon,'mistakes');
  added.options.svg=true;
  observer([{type:'childList',target:added,addedNodes:[]}]);
  assert.equal(added.dataset.actionIcon,undefined);
  added.options.svg=false;
  observer([{type:'childList',target:added,addedNodes:[]}]);
  assert.equal(added.dataset.actionIcon,'mistakes');
  added.options.excluded=true;
  const editor={nodeType:1,matches:()=>false,closest:()=>null,querySelectorAll:()=>[added]};
  observer([{type:'attributes',attributeName:'contenteditable',target:editor}]);
  assert.equal(added.dataset.actionIcon,undefined);
  added.options.excluded=false;
  observer([{type:'attributes',attributeName:'contenteditable',target:editor}]);
  assert.equal(added.dataset.actionIcon,'mistakes');
  added.isConnected=false;
  added.label='삭제';
  observer([{type:'childList',target:added,addedNodes:[]}]);
  assert.equal(added.dataset.actionIcon,'mistakes');
  assert.deepEqual(Array.from(observedOptions.attributeFilter),['data-study-icon','data-speech-action','data-icon','contenteditable']);
  assert.ok(!observedOptions.attributeFilter.includes('data-action-icon'));
});

test('mistake review names keep one shared five-R sequence for the progress filter and item', () => {
  const source=learningToolsSource();
  const script=source.slice(source.indexOf('const reviewStages='),source.indexOf('// The review lists filter the same cohorts'));
  const label=vm.runInNewContext(script+';mistakeReviewStageName');
  assert.deepEqual([0,1,2,3,4].map(stage=>label({review_stage:stage,mastered:stage===4})),['① Review','② Reiterate','③ Retain','④ Reconsolidate','⑤ Remembered']);
  assert.equal(label({review_stage:0,mastered:true}),'⑤ Remembered');
  assert.deepEqual(Array.from(vm.runInNewContext(script+';reviewStages'),stage=>stage.description),['첫 복습','반복 복습','기억 유지','기억 확립','기억 완성']);
  assert.equal(vm.runInNewContext(script+';reviewPathTitle'),'Review Path');
  const make=(tag,cls='',textContent='')=>({tag,cls,textContent,dataset:{},attributes:{},children:[],append(...items){this.children.push(...items)},setAttribute(key,value){this.attributes[key]=value}});
  const selected=[];
  const tracker=vm.runInNewContext(script+';reviewStageTracker',{make,button:(txt,cls,click)=>Object.assign(make('button',cls,txt),{click})});
  const grid=tracker([12,8,5,3,24],i=>selected.push(i),3).children[0];
  assert.equal(grid.attributes['aria-label'],'Review Path');
  assert.deepEqual(grid.children.map(c=>c.children.map(n=>n.textContent)),[
    ['①','Review','첫 복습','12'],['②','Reiterate','반복 복습','8'],['③','Retain','기억 유지','5'],['④','Reconsolidate','기억 확립','3'],['⑤','Remembered','기억 완성','24']]);
  assert.equal(grid.children[3].attributes['aria-label'],'④ Reconsolidate 기억 확립 3');
  assert.equal(grid.children[3].attributes['aria-pressed'],'true');
  assert.equal(grid.children[4].attributes['aria-label'],'⑤ Remembered 기억 완성 24');
  grid.children[4].click();assert.deepEqual(selected,[4]);

});

// The one place that names the homework button.
const homeworkLabels=(source=>source.slice(source.indexOf('const homeworkActionLabels='),source.indexOf('function homeworkAvailable(')))(
  readFileSync(new URL('../frontend/js/student-homework.js',import.meta.url),'utf8'));

test('오늘의 10분 keeps shortcuts separate from owner-scoped references', () => {
  const source=learningToolsSource();
  const script=source.slice(source.indexOf('function paintTodayLearning('),source.indexOf('async function refreshLearningOverview()'));
  const make=(tag,cls='',textContent='')=>({tag,cls,textContent,dataset:{},attrs:{},children:[],append(...items){this.children.push(...items)},setAttribute(k,v){this.attrs[k]=v},replaceChildren(){this.children=[]},get childElementCount(){return this.children.length}});
  const ids=Object.fromEntries(['learningReferenceList','learningReferences','todayLearning'].map(id=>['#'+id,make('div')]));
  const calls=[];let owner='student:one';
  const paint=vm.runInNewContext(script+';paintTodayLearning',{
    $:key=>ids[key],make,qaIdentity:()=>owner,button:(text,cls,fn)=>Object.assign(make('button',cls,text),{click:fn}),
    showLessonNote:(booking,date)=>calls.push([booking,date])
  });
  paint({journal_done:true,insights:{vocab_due:2},homework:{text:'Write a sentence'},recent_note:{booking:'class',date:'2026-12-20',title:'Prior lesson'}});
  assert.equal(ids['#todayLearning'].children.length,0);
  const open=ids['#learningReferenceList'].children[0].children[1];
  open.click();
  assert.deepEqual(calls,[['class','2026-12-20']]);
  owner='student:two';open.click();assert.equal(calls.length,1);
  paint({journal_status:'in_progress',journal_draft_id:'today~draft',insights:{vocab_due:0}});
  assert.equal(ids['#learningReferences'].hidden,true);
  assert.equal(ids['#todayLearning'].hidden,false);
  assert.equal(ids['#learningReferenceList'].children.length,0);
});

test('a topic fills an empty new title only when the writer chose the topic',()=>{
  const journal=readFileSync(new URL('../frontend/js/student-diary.js',import.meta.url),'utf8');
  const control=journal.slice(journal.indexOf('  function showTopic(t){'),journal.indexOf('  if(guided)showTopic(approvedTopic)'));
  for(const guided of [true,false]){
    for(const row of [undefined,{custom_title:''},{custom_title:'My own words'}]){
      const ctx={node:()=>({setAttribute(){},append(){}}),row,finished:!!row,start:null,picture:{text:''},window:{},current:()=>true,e:1,topicTitle:'',filledTitle:'',journalTopicTitle:topic=>String(topic||'').trim(),
        dialog:{append(){}},writingModes:{},paintWriting(){},
        guide:{append(){},after(){}},topicBox:{open:false},guided,renderJournalPrompt(box,t){box.question=t.topic}};
      const {showTopic,titleField}=vm.runInNewContext(control+';({showTopic,titleField})',ctx);
      for(const topic of [null,'   ','What did you learn?']){
        showTopic({topic});
        assert.equal(ctx.topicTitle,topic?.trim()||'');
      }
      assert.equal(titleField.value,guided&&!row?'What did you learn?':row?.custom_title||'');
      // The translation, reading and sample stay folded in every mode.
      assert.equal(ctx.topicBox.open,false);
      assert.equal(ctx.topicBox.question,'What did you learn?');
    }
  }
});

test('a long topic lends its question to the title within the title limit',()=>{
  const journal=readFileSync(new URL('../frontend/js/student-diary.js',import.meta.url),'utf8');
  const start=journal.indexOf(' const journalTopicTitle='),title=vm.runInNewContext(journal.slice(start,journal.indexOf('\n };',start)+4)+';journalTopicTitle');
  assert.equal(title('What are you grateful for?\nThink of one small thing.'),'What are you grateful for?');
  assert.equal(title(undefined),'');
  assert.equal(title('The season is busy. '.repeat(12)+'What matters most? Tell us.'),'What matters most?');
  const cut=title('word '.repeat(100));
  assert.ok(cut.length<=200&&cut.endsWith('word…'));
});

test('an untitled journal is named after the date it is written for',()=>{
  const journal=readFileSync(new URL('../frontend/js/student-diary.js',import.meta.url),'utf8');
  const start=journal.indexOf(' const journalDateTitle='),name=vm.runInNewContext(journal.slice(start,journal.indexOf('\n',start))+';journalDateTitle');
  assert.equal(name('2026-12-23'),'December 23, 2026 Reflection');
  assert.equal(name('2027-01-01'),'January 1, 2027 Reflection');
});

test('shared learning questions distinguish empty homework for teachers and learners',()=>{
  assert.ok(Object.isFrozen(sharedLearningPrompts));
  const tools=readFileSync(new URL('../frontend/js/lesson-management.js',import.meta.url),'utf8');
  const homework=tools.slice(tools.indexOf('function hasLessonHomework('),tools.indexOf("\nfunction managementDialog(",tools.indexOf('function hasLessonHomework(')));
  const make=(tag,cls='',textContent='')=>({tag,cls,textContent,dataset:{},children:[],append(...nodes){this.children.push(...nodes)},replaceChildren(){this.children=[]},closest(){return null},querySelector(selector){return this.children.find(c=>c.cls.split(' ').includes(selector.slice(1)))}});
  let owner='student:fixture';const opened=[];
  const {renderLessonBody,lessonHomeworkSummary,lessonRecordBody}=vm.runInNewContext(homeworkLabels+homework+';({renderLessonBody,lessonHomeworkSummary,lessonRecordBody})',{
    studentDateLabel:day=>day,button:(text,cls,onclick)=>Object.assign(make('button',cls,text),{onclick,attrs:{},setAttribute(k,v){this.attrs[k]=v}}),showLessonNote:(...args)=>opened.push(args),
    make,studioLearningPrompts:sharedLearningPrompts,qaIdentity:()=>owner,renderRich(){},homeworkGoalNames:{}
  });
  const host=make('div'),today=()=>host.children.at(-1).children[1];
  renderLessonBody(host,{hw_today:'  '});assert.equal(today().textContent,sharedLearningPrompts.homework);assert.equal(today().dataset.lessonSpeech,undefined);
  renderLessonBody(host,{hw_today:'Read chapter 2'});assert.equal(today().textContent,'Read chapter 2');assert.equal(today().dataset.lessonSpeech,'');
  owner='teacher';renderLessonBody(host,{});assert.equal(today().textContent,'미등록');
  renderLessonBody(host,{},{learner:true});assert.equal(today().textContent,sharedLearningPrompts.homework);
  const current=box=>box.children[0].children[1].textContent;
  assert.equal(current(lessonHomeworkSummary(undefined,true)),'불러오지 못했습니다.');
  assert.equal(current(lessonHomeworkSummary({})),'등록된 숙제가 없어요.');
  assert.equal(lessonHomeworkSummary({hw_today:'Write'}).children.length,1);
  const previous=lessonHomeworkSummary({hw_today:'Write',hw_previous:'Read'}).children[1];
  assert.deepEqual([previous.tag,previous.children[1].textContent],['details','Read']);

  const lesson={id:'lesson',date:'2026-12-19'};
  const actions=(note,options)=>lessonRecordBody(lesson,note,options).children.at(-1).children;
  const labels=(note,options)=>Array.from(actions(note,options),b=>b.textContent);
  const canAnswer=true;
  assert.deepEqual(labels({hw_today:'Write'},{canAnswer}),['수업 일지 보기','숙제하기']);
  assert.deepEqual(labels({hw_today:'Write',homework_status:'in_progress'},{canAnswer}),['수업 일지 보기','이어 쓰기']);
  assert.deepEqual(labels({hw_today:'Write',homework_status:'completed'},{canAnswer}),['수업 일지 보기','숙제보기']);
  assert.deepEqual(labels({hw_today:' '},{canAnswer}),['수업 일지 보기']);
  assert.deepEqual(labels({hw_today:'Write'},{}),['수업 일지 보기']);
  assert.deepEqual(labels(undefined,{failed:true,canAnswer}),['수업 일지 보기']);
  assert.equal(lessonRecordBody(lesson,undefined,{canAnswer}).children[0].textContent,'아직 등록된 수업 일지가 없어요.');
  actions({hw_today:'Write'},{canAnswer})[1].onclick();
  assert.equal(JSON.stringify(opened),JSON.stringify([['lesson','2026-12-19',{homework:true}]]));
});

test('review starts with a question, distinguishes filters and only confirms actual completion',async()=>{
  const script=readFileSync(new URL('../frontend/js/learning-insights.js',import.meta.url),'utf8');
  const definition=script.slice(script.indexOf(' async function review('),script.indexOf(' function teacherSummary('));
  const make=(tag,cls='',textContent='')=>({tag,cls,textContent,dataset:{},children:[],append(...nodes){this.children.push(...nodes)},replaceChildren(...nodes){this.children=nodes},setAttribute(){},contains(){return false},remove(){}});
  const host=make('div');const button=(label,cls,click)=>Object.assign(make('button',cls,label),{click});
  const empty={due:0,items:[],months:[],stages:[0,0,0,0,0],total:0};let data=empty;
  const review=vm.runInNewContext(definition+';review',{
    make,button,studioLearningPrompts:sharedLearningPrompts,learningBody:host,URLSearchParams,document:{activeElement:null},
    openInsight:()=>()=>true,reviewMonthSelect:()=>make('select'),paintReviewMonths(){},reviewStageTracker:()=>make('div'),mistakeReviewStageLabel:()=> 'Review',
    learningContentState:(kind,message)=>make('div',kind,message),api:async(_endpoint,submission)=>submission?empty:data,currentStudioView:'review'
  });
  await review();const card=()=>host.children.at(-1);assert.equal(card().children[0].textContent,sharedLearningPrompts.review);
  await review(1);assert.equal(card().children[0].textContent,'이 단계의 표현이 없어요.');
  await review(null,'2026-12');assert.equal(card().children[0].textContent,'선택한 기간에 복습할 표현이 없어요.');
  data={...empty,due:1,total:1,items:[{id:'a',expression:'I learned.',review_stage:0,due:true,stage:0}]};
  await review();const item=card().children[0];item.children.at(-1).click();await item.children.at(-1).children[1].click();
  assert.equal(card().children[0].textContent,'오늘의 복습을 완료했습니다.');assert.equal(card().children[0].cls,'success');
});

test('progress periods show their dates and only the encouragement the owner wrote', () => {
  const source=learningToolsSource();
  const script=source.slice(source.indexOf('const progressPeriods='),source.indexOf('// Shared 5R tracker and labels;'));
  const make=(tag,cls='',textContent='')=>({tag,cls,textContent,children:[],hidden:false,
    get childElementCount(){return this.children.length},
    append(...children){this.children.push(...children)},replaceChildren(...children){this.children=children}});
  const choices=['today','this_week','month','all'].map(progressPeriod=>({dataset:{progressPeriod},hidden:false,setAttribute(_key,value){this.pressed=value}}));
  const selector={querySelectorAll:()=>choices,addEventListener(_event,fn){this.click=key=>fn({target:{closest:()=>choices.find(c=>c.dataset.progressPeriod===key)}})}};
  const host=make('div'),more=make('div'),span=make('p'),note=make('div'),details={childElementCount:1,hidden:true};
  const nodes={'#myProgressPeriod':selector,'#myProgressList':host,'#myProgressMoreList':more,'#myProgressDetails':details,'#myProgressSpan':span,'#myProgressEncouragement':note};
  const api=vm.runInNewContext('let reviewProgressMonth="2026-10";'+script+`;({paint(value){progressSnapshot=value;paintProgress()},month:()=>reviewProgressMonth})`,{$:key=>nodes[key],make});
  const values=(days,rest={})=>({days,lessons:1,journals:2,read:3,listen:4,shadow:5,study_minutes:65,study_areas:{journal:5,reader:60},...rest});
  const snapshot={day:'2026-12-22',starts:{today:'2026-12-22',this_week:'2026-12-21',month:'2026-12-01'},
    periods:{today:values(0),this_week:values(2),month:values(9),all:values(40)},encouragements:{}};
  api.paint(snapshot);
  assert.equal(span.textContent,'Daily Statistics · 12월 22일 (화)');
  assert.equal(note.hidden,true);
  assert.equal(note.children.length,0);
  selector.click('this_week');
  assert.equal(api.month(),'');
  assert.equal(span.textContent,'Weekly Overview · 12월 21일 – 12월 22일 (화)');
  assert.equal(details.hidden,false);
  assert.deepEqual(choices.map(c=>c.pressed),['false','true','false','false']);
  assert.deepEqual(host.children.map(t=>t.children[1].textContent),['1시간 5분','2일','1회','2편']);
  assert.deepEqual(more.children.slice(0,6).map(t=>t.children[1].textContent),['3회','4회','5회','5분','—','1시간']);
  api.paint({...snapshot,encouragements:{today:{empty:{en:'Begin small.',ko:''}},this_week:{recorded:{en:'Well done.',ko:'잘했어요.'}}}});
  assert.deepEqual(note.children.map(p=>[p.lang,p.textContent]),[['en','Well done.'],['ko','잘했어요.']]);
  selector.click('today');
  assert.deepEqual(note.children.map(p=>p.textContent),['Begin small.']);
  selector.click('month');
  assert.equal(note.hidden,true);
  assert.equal(details.hidden,true);
  api.paint({day:'2026-12-22',periods:{month:values(3,{journals:null,read:undefined,study_minutes:undefined})}});
  assert.deepEqual(choices.map(c=>c.hidden),[true,true,false,true]);
  assert.equal(host.children[0].children[1].textContent,'—');
  assert.equal(host.children[3].children[1].textContent,'비공개');
  assert.equal(more.children[0].children[1].textContent,'—');
});

test('teacher material assignment has its own screen, preserves failed selections and returns after success', async () => {
  const source=readFileSync(new URL('../frontend/js/teacher-workspace.js',import.meta.url),'utf8');
  const script=source.slice(source.indexOf('function mountTeacherLibrary('),source.indexOf('function setNoteLibrarySelection('));
  const make=(tag,cls='',textContent='')=>{
    const el={tag,cls,textContent,children:[],dataset:{},hidden:false,disabled:false,open:false,
      append(...children){for(const child of children){if(child&&typeof child==='object')child.parent=this;this.children.push(child)}},replaceChildren(...children){this.children=[];this.append(...children);this.textContent=''},
      get firstElementChild(){return this.children[0]},get lastElementChild(){return this.children.at(-1)},
      insertBefore(child,before){this.children.splice(this.children.indexOf(before),0,child)},
      setAttribute(){},addEventListener(){},focus(){},remove(){if(this.parent)this.parent.children=this.parent.children.filter(child=>child!==this)},showModal(){this.open=true},close(){this.open=false},
      classList:{add(){},toggle(){}},
      querySelectorAll(selector){return this.children.flatMap(child=>typeof child==='object'?[...(child.tag===selector?[child]:[]),...child.querySelectorAll(selector)]:[])},
      querySelector(selector){return selector==='[id$="Body"]'?this.children[1]:this.querySelectorAll(selector)[0]},
    };return el;
  };
  const button=(label,cls,onclick)=>Object.assign(make('button',cls,label),{onclick});
  const panel=make('section');
  let attempts=0,payloads=[];
  const listing={page:1,pages:1,items:[{id:'material-one',title:'Sample material',filename:'sample.pdf'}]};
  function api(path,data){
    if(data?.action==='assign'){attempts++;payloads.push(data);return attempts===1?Promise.reject(Error('Retry available')):Promise.resolve({assigned:1})}
    return Promise.resolve(listing);
  }
  const context={make,button,panel,location:{href:"https://studio.test/"},api,qaIdentity:()=> 'teacher',local:false,config:{review:false},document:{createTextNode:s=>s},Option:function(label,value){return {label,value}},URLSearchParams,workspace:async()=>({students:[{id:'student',nickname:'Sample student'}]}),matchesSearch:()=>true,classroomAlias:s=>s.nickname,byClassroomAlias:()=>0,isDirectoryAccount:()=>true,enrollmentStatus:()=>'active',compareStudentNames:()=>0,studioPager(){},materialPageOwner:'other',clearTimeout,setTimeout};
  await vm.runInNewContext('let activeLibrary;'+script+';mountTeacherLibrary(panel)',context);
  await new Promise(resolve=>setImmediate(resolve));
  const [toolbar,grid,actions,assignment,status]=panel.children[1].children;
  const row=grid.children[0].children[0].children[0],check=row.querySelector('input');check.checked=true;check.onchange();
  assert.equal(actions.hidden,false);await actions.children[0].onclick();
  assert.equal(panel.children[0].children[0].textContent,'Assign materials');
  assert.equal(grid.hidden,true);assert.equal(toolbar.hidden,true);assert.equal(assignment.hidden,false);
  const studentCheck=assignment.children[2].children[0].children[0],send=assignment.children[3].children[0];
  assert.equal(send.disabled,true);studentCheck.checked=true;studentCheck.onchange();
  await send.onclick();
  assert.equal(attempts,1);assert.equal(assignment.hidden,false);assert.equal(studentCheck.checked,true);assert.equal(send.disabled,false);assert.equal(status.textContent,'Retry available');
  await send.onclick();
  assert.equal(attempts,2);assert.equal(assignment.hidden,true);assert.equal(toolbar.hidden,false);assert.equal(grid.hidden,false);assert.equal(actions.hidden,true);
  assert.equal(panel.children[0].children[0].textContent,'Lesson Materials');
  assert.equal(status.dataset.state,'success');assert.equal(status.textContent,'1 material assigned.');
  assert.deepEqual(Array.from(payloads[0].ids),['material-one']);assert.deepEqual(Array.from(payloads[1].owners),['student']);
});

test('inline PDF playback highlights and scrolls original word geometry, including repeated words',()=>{
 const words=['one','two','one'].map(textContent=>{
  const classes=new Set();
  return {textContent,classes,classList:{add:k=>classes.add(k),remove:k=>classes.delete(k)}};
 });
 const scrolled=[];
 const highlight=study.mappedSpeechHighlighter(words,word=>scrolled.push(word));
 highlight.show(0);
 assert.ok(words[0].classes.has('speech-original-active'));
 highlight.show(8);
 assert.ok(!words[0].classes.has('speech-original-active'));
 assert.ok(words[2].classes.has('speech-original-active'));
 assert.deepEqual(scrolled,[words[0],words[2]]);
 highlight.clear();
 assert.equal(words[2].classes.size,0);
});

test('music clip pointer keeps the grab position and clamps start at both track ends',()=>{
 const code=readFileSync(new URL('../frontend/js/journal-audio.js',import.meta.url),'utf8')+'\n'+readFileSync(new URL('../frontend/js/journal-music.js',import.meta.url),'utf8');
 const {journalClipStart,journalClipPointerStart}=vm.runInNewContext(code+'\n;({journalClipStart,journalClipPointerStart})');
 assert.equal(journalClipPointerStart(45,10,0.5,2.5),20);
 assert.equal(journalClipPointerStart(45,10,0,5),0);
 assert.equal(journalClipPointerStart(45,10,1,5),35);
 assert.equal(journalClipStart(15,15,10),0);
});

test('Studio retry preserves the clip start and never revives canceled audio',async()=>{
 const code=readFileSync(new URL('../frontend/js/journal-music.js',import.meta.url),'utf8');
 const play=vm.runInNewContext(code+'\n;playJournalClip',{setTimeout,clearTimeout});
 const clip={track:'usuan1300012',start:17,length:5};
 const calls=[];
 let fail;
 const audio={dataset:{},play(){
  calls.push([this.src,this.currentTime]);
  return new Promise((resolve,reject)=>{fail=reject;if(calls.length===2)resolve()});
 }};
 const started=play(audio,clip,()=>true);
 audio.currentTime=0;
 fail(Error('Offline'));
 await started;
 assert.equal(calls.length,2);
 assert.match(calls[0][0],/^https:\/\/upload\.wikimedia\.org\//);
 assert.match(calls[1][0],/^https:\/\/incompetech\.com\//);
 assert.deepEqual(calls.map(c=>c[1]),[17,17]);
 const old=play(audio,clip,()=>false);
 fail(Error('Superseded'));
 await assert.rejects(old,/Superseded/);
 assert.equal(calls.length,3);
 const denied=play(audio,clip,()=>true);
 fail(Object.assign(Error('Denied'),{name:'NotAllowedError'}));
 await assert.rejects(denied,/Denied/);
 assert.equal(calls.length,4);
});

test('journal sound preferences stay scoped to the current owner',()=>{
 const code=readFileSync(new URL('../frontend/js/journal-audio.js',import.meta.url),'utf8');
 const data=new Map();
 const {journalSoundPreferences}=vm.runInNewContext(code+'\n;({journalSoundPreferences})',{localStorage:{getItem:k=>data.get(k),setItem:(k,v)=>data.set(k,v)}});
 let owner='alice';const prefs=journalSoundPreferences(()=>owner);
 prefs.set('volume',70);assert.equal(prefs.get('volume',40),70);
 owner='bob';assert.equal(prefs.get('volume',40),40);
});

test('journal audio fades reach the intended volume and cancel stale transitions',()=>{
 const code=readFileSync(new URL('../frontend/js/journal-audio.js',import.meta.url),'utf8');
 const frames=new Map();let n=0,now=0;
 const {journalAudioFade}=vm.runInNewContext(code+'\n;({journalAudioFade})',{
  requestAnimationFrame:fn=>{frames.set(++n,fn);return n},
  cancelAnimationFrame:id=>frames.delete(id),performance:{now:()=>now}
 });
 const audio={volume:0};const fade=journalAudioFade(audio);
 const advance=ms=>{now+=ms;const pending=[...frames];frames.clear();for(const [,fn] of pending)fn(now)};
 // The first animation frame can predate performance.now() at play resolution.
 fade.to(0.8);advance(-2);assert.equal(audio.volume,0);
 advance(152);assert.equal(audio.volume,0.4);advance(150);assert.equal(audio.volume,0.8);
 let stale=false;fade.to(0,()=>stale=true);advance(100);fade.to(0.5);advance(300);
 assert.equal(audio.volume,0.5);assert.equal(stale,false);
});

// Garden artwork fixtures for the leaf meter and botanical collection. Ignore tiny engine-specific
// floating-point differences, but preserve the SVG structure, colours and geometry.
test('shared garden art preserves all growth stages and seeded artwork', () => {
  const source = gardenArtSource();
  const art = vm.runInNewContext(source + '\n;StudioGardenArt');
  assert.ok(Object.isFrozen(art));
  const samples = [
    [0,0,"student:fixture",0,"e37484b6c4ff0ba105a628b2f08e49fdadcb3a33ed172773791adc93b59ca74a"],
    [0,1,"student:fixture",0,"0492d90ac00ccf5968f883cae4319821a885be756c8dddd14c72082123a9f999"],
    [7,0,"student:fixture",1,"5d255badac0b38c6e09cf1d2cb0ddb1f9e2dfd860cefe0fc86dacdaabed236fc"],
    [20,0,"student:fixture",2,"cd29182e88e0cdcaf8f7ebf2b9205e8eb1a46ff455bd211b1d68595c1533de45"],
    [35,0,"student:fixture",3,"38cd260e9972f50c6891ffdaf5b0f45d5f3a62e0f69a309e459cd958fedb1c20"],
    [50,0,"student:fixture",3,"7140dbadb135509f8d22b90022b8e5daf7db4775ba111ecee53654af31203d45"],
    [59,0,"student:fixture",3,"28a22af5175e25e5d07b4b6b292020ecbf569e27dd5e5a0ee877397592311b95"],
    [65,0,"student:fixture",4,"5be28e4895fb7f151da51fd98054d72bd4844dc68cb0783b4975344485a2b8ff"],
    [85,0,"teacher",4,"cd6ebb1955dca9da294129422bfd530013208fb998a2a796255d0868160fc82f"],
    [99,0,"한글",4,"ab627251ec9cae77c8f8cf79f4bcd2338fd1a97c413fd08c25f86fbadcca2e3c"],
  ];
  for(const [points,master,seed,stage,expected] of samples){
    const state = art.growth('A1',points,master,null,seed);
    assert.equal(state.stage,stage);
    assert.equal(state.n,points);
    assert.equal(state.master,master > 0 && stage === 0);
    const svg = art.plant(stage,points,state.cycle,seed);
    const normalized = svg.replace(/-?\d+\.\d{9,}(?:e[+-]?\d+)?/g,v=>Number(v).toFixed(8));
    assert.equal(createHash('sha256').update(normalized).digest('hex'),expected);
  }
});

test('Garden milestones use matching watercolor goals and reset the five leaves', () => {
  const source = gardenArtSource();
  const art = vm.runInNewContext(source + '\n;StudioGardenArt');
  for(const filename of ['leaves','buds','kernels','watering-pot']){
    const asset=readFileSync(new URL(`../static/garden/${filename}.webp`,import.meta.url));
    assert.equal(asset.toString('ascii',8,12),'WEBP');
  }
  const owner='student:fixture';
  const seen = new Set();
  for(let cycle=0;cycle<30;cycle++){
    const fruit = art.variety(owner,cycle).fruit;
    if(seen.has(fruit))continue;
    seen.add(fruit);
    const intervals=[
      [0,5,'sprout','Until it sprouts'],[5,15,'leaves','Until its leaves unfold'],
      [15,35,'bud','Until it buds'],[35,60,'blossom','Until it blossoms'],
      ...(fruit?[[60,80,'fruit','Until it bears fruit'],[80,90,'seed','Until its fruit ripens']]:[[60,90,'seed','Until its seeds mature']]),
      [90,100,'buried','Until a new seed is planted']
    ];
    const targets=new Set();
    for(let n=0;n<=99;n++){
      const [start,end,target,goal]=intervals.find(([a,b])=>a<=n&&n<b);
      const g=art.growth('C2',n,cycle,null,owner);
      const units=target==='sprout'?5*n/4:5*((n-start)/(end-start));
      const expected=Array.from({length:5},(_,i)=>Math.max(0,Math.min(1,units-i)));
      assert.deepEqual(Array.from(g.leaves),expected);
      assert.equal(g.bloomed,n>=43);
      assert.equal(g.target,target);assert.equal(g.goal,goal);
      const ko={sprout:'새싹이 나기까지',leaves:'잎이 펼쳐지기까지',bud:'꽃봉오리가 맺히기까지',blossom:'꽃이 피기까지',fruit:'열매가 맺히기까지',seed:fruit?'열매가 익기까지':'씨앗이 여물기까지',buried:'새로운 씨앗을 심기까지'};
      assert.equal(g.goalKorean,ko[target]);
      const marker={sprout:'sprouting',leaves:'leaf',bud:'bud',blossom:'bloom',fruit:'fruit-forming',seed:fruit?'fruit-ripening':'pod',buried:'water'}[target];
      assert.equal(g.marker,marker);
      const svg=art.meter(g);
      assert.doesNotMatch(svg,/NaN|undefined|student:fixture/);
      assert.equal((svg.match(/garden-leaf-wash/g)||[]).length,5-Math.floor(units));
      const partial=expected.find(fill=>fill>0&&fill<1);
      if(partial)assert.ok(svg.includes(`<svg width="${partial*30}" height="26"`));
      assert.ok(svg.includes(`data-garden-target="${target}"`));
      assert.equal((svg.match(new RegExp(`data-garden-marker="${marker}"`,'g'))||[]).length,5);
      if(marker==='water')assert.ok(svg.split('data-garden-target=')[0].includes('<image x="0" y="-5"'),'painted water drop');
      if(marker==='fruit-forming'||marker==='fruit-ripening'){
        assert.match(svg,/fruit\.webp/);
        for(let step=1;step<=5;step++)assert.ok(svg.includes(`data-garden-step="${step}"`));
      }
      if(marker==='fruit-forming')assert.match(svg,/flowers\.webp/);
      if(marker==='fruit-ripening')assert.doesNotMatch(svg,/flowers\.webp/);
      const image=svg.split('data-garden-target=')[1].split('>')[1];
      assert.ok(image.includes('<'));
      const goalSvg=svg.slice(svg.lastIndexOf('data-garden-target='));
      assert.match(goalSvg,/href="\/static\/garden\/(?:growth|leaves|flowers|buds|kernels|fruit|watering-pot|species-\d+)\.webp\?v=\d+"/);
      if(n===start)targets.add(goalSvg.replace(/data-garden-target="[^"]+"/,''));
    }
    assert.equal(targets.size,intervals.length,'every distinct milestone uses a distinct drawing');
  }
  assert.equal(seen.size,2);
});

test('garden gains split at each milestone and end on the real meter state', () => {
  const source=gardenArtSource();
  const art=vm.runInNewContext(source+'\n;StudioGardenArt');
  const owner='student:gain',plain=value=>JSON.parse(JSON.stringify(value));
  const units=(cycle,n)=>art.growth('',n,cycle,null,owner).leaves.reduce((a,b)=>a+b,0);
  assert.deepEqual(plain(art.gain(6,9,owner)),[{cycle:0,n:6,start:.5,end:2,complete:false}]);
  assert.deepEqual(plain(art.gain(12,17,owner)),[
    {cycle:0,n:12,start:3.5,end:5,complete:true},{cycle:0,n:15,start:0,end:.5,complete:false}]);
  // Landing exactly on a milestone finishes the old meter, and a new plant follows a buried seed.
  assert.deepEqual(plain(art.gain(14,15,owner)).map(s=>s.complete),[true]);
  assert.deepEqual(plain(art.gain(98,102,owner)).map(s=>[s.cycle,s.n]),[[0,98],[1,0]]);
  for(const [from,to] of [[5,5],[9,5],[-1,4],[NaN,4],[null,4],[2,Infinity]])assert.equal(art.gain(from,to,owner).length,0);
  assert.equal(art.gain(0,5000,owner).length,6);
  for(let from=0;from<300;from++)for(const add of [1,4,30]){
    const steps=art.gain(from,from+add,owner),last=steps.at(-1);
    steps.forEach((step,i)=>{
      assert.ok(step.end>=step.start&&step.end<=5);
      assert.ok(Math.abs(step.start-units(step.cycle,step.n))<1e-9);
      if(i)assert.ok(steps[i-1].complete&&step.start===0);
    });
    if(!last.complete)assert.ok(Math.abs(last.end-units(Math.floor((from+add)/100),(from+add)%100))<1e-9);
  }
  // A live meter keeps five fill layers. The ordinary meter is unchanged.
  const g=art.growth('',9,0,null,owner);
  assert.equal((art.meter(g,true).match(/class="garden-fill"/g)||[]).length,5);
  assert.doesNotMatch(art.meter(g),/garden-fill/);
});

test('Repainted garden sheets get a new address', () => {
  const source=gardenArtSource();
  const hash=createHash('sha256');
  for(const name of ['buds','flowers','fruit','growth','kernels','leaves','paper','seeds','watering-pot',...Array.from({length:30},(_,i)=>`species-${i}`)])hash.update(readFileSync(new URL(`../static/garden/${name}.webp`,import.meta.url)));
  // Browsers keep the sheets for 30 days: after repainting, raise artVersion and update both values.
  assert.deepEqual([source.match(/const artVersion=(\d+);/)[1],hash.digest('hex').slice(0,16)],['7','0311b49c66e09bc3']);
});

test('Leaves and flowers on one plant differ in view, tint and shape', () => {
  const source=gardenArtSource();
  const styles=readFileSync(new URL('../frontend/styles/garden-illustration.html',import.meta.url),'utf8');
  const art=vm.runInNewContext(source+'\n;StudioGardenArt'),owner='garden-catalog';
  assert.equal(styles.match(/paper\.webp\?v=(\d+)/)[1],source.match(/const artVersion=(\d+);/)[1]);
  let folded=0;
  for(let cycle=0;cycle<art.speciesCount;cycle++){
    const {index,latin}=art.variety(owner,cycle),fruiting=art.plant(4,70,cycle,owner),blooming=art.plant(3,59,cycle,owner);
    assert.match(latin,/^[A-Z][a-z]+ (?:× )?[a-z]+$/);
    // Only this plant's own strip is requested.
    assert.deepEqual([...new Set((fruiting+blooming).match(/species-\d+/g))],['species-'+index]);
    const views=svg=>new Set([...svg.matchAll(/<image x="-?(\d+)"[^>]+species-/g)].map(m=>Number(m[1])));
    if([...views(fruiting)].some(view=>view>0&&view<5))folded++;
    // A flower is rendered from the original painted face or profile, never a
    // pre-warped companion view. Every fourth-or-later third head uses the
    // independently painted profile; the three-head plants keep natural faces.
    const headCount=(blooming.match(/class="garden-blossom"/g)||[]).length;
    const nativeProfiles=(blooming.match(/<image x="-5" y="0"[^>]+species-/g)||[]).length;
    const nativeFaces=(blooming.match(/<image[^>]+\/static\/garden\/flowers\.webp/g)||[]).length;
    assert.ok(headCount>=3,'companion flowers remain present');
    assert.equal(nativeProfiles,Math.floor((headCount-1)/3),'use native painted profile on companion heads');
    assert.equal(nativeFaces+nativeProfiles,headCount,'each open flower uses exactly one natural painted view');
    assert.ok(nativeFaces>0,'keep natural face flowers');
    assert.ok(![...views(blooming)].some(view=>view>5&&view<10),'never use distorted baked flower views');
    // Petals gather until it buds, then single buds until it blooms.
    for(const [n,icon,goal] of [[20,11,'species-'],[45,10,'flowers']]){
      const [steps,target]=art.meter(art.growth('',n,cycle,null,owner)).split('data-garden-target');
      assert.deepEqual([...views(steps)],[icon]);
      assert.doesNotMatch(steps,/buds\.webp|flowers\.webp/);
      assert.ok(target.includes(goal)&&(n>40||views(target).has(10)));
    }
    assert.ok(new Set(fruiting.match(/skewX\([^)]+\) scale\([^)]+\)/g)).size>=3,'leaf shapes');
    assert.equal(fruiting,art.plant(4,70,cycle,owner),'the drawing stays the same on every visit');
  }
  assert.ok(folded>=25);
});

test('Every stalk carries one opaque bud or blossom as the garden opens', () => {
  const source=gardenArtSource();
  const art=vm.runInNewContext(source+'\n;StudioGardenArt'),owner='garden-catalog';
  for(let cycle=0;cycle<art.speciesCount;cycle++){
    const {key}=art.variety(owner,cycle);
    let previous=0,joints;
    for(let n=35;n<60;n++){
      const svg=art.plant(3,n,cycle,owner);
      const [crown,fallen='']=svg.split('<g class="garden-fallen"');
      assert.equal((fallen.match(/<image /g)||[]).length,Math.max(0,n-56));
      const heads=crown.split('<g class="garden-head"').slice(1);
      const context=key+' at '+n;
      assert.ok(heads.length>=3,context);
      assert.doesNotMatch(svg,/stroke-dasharray/,context);
      const anchors=heads.map(head=>head.split('>')[0]);
      joints??=anchors;
      assert.deepEqual(anchors,joints,context);
      let open=0;
      for(const head of heads){
        assert.equal((head.match(/<image /g)||[]).length,1,context);
        assert.doesNotMatch(head,/opacity/,context);
        // Cell 10 of each species strip is a single bud.
        if(!/buds\.webp|<image x="-10"[^>]*species-/.test(head))open++;
      }
      assert.ok(open>=previous,context);
      if(n<43)assert.equal(open,0,context);
      if(n===43)assert.equal(open,1,context);
      if(n>=51)assert.equal(open,heads.length,context);
      previous=open;
    }
  }
});

test('Each garden species has its own stems and sets fruit or seeds at existing flowers', () => {
  const source=gardenArtSource();
  const art=vm.runInNewContext(source+'\n;StudioGardenArt'),owner='garden-catalog',forms=new Set();
  for(let cycle=0;cycle<art.speciesCount;cycle++){
    const {key,fruit}=art.variety(owner,cycle);
    const draw=n=>art.plant(art.growth('',n,cycle,null,owner).stage,n,cycle,owner);
    const stems=[...draw(34).matchAll(/class="garden-stem"><path d="([^"]+)"/g)].map(m=>m[1]);
    assert.ok(stems.length>=3,key);
    forms.add(stems.join('/'));
    const bloom=draw(51);
    const tips=[...bloom.matchAll(/class="garden-head"[^>]*transform="translate\(([^)]+)\)/g)].map(m=>m[1]).reverse();
    assert.ok(new Set(bloom.match(/--sway-time:[.\d]+s/g)).size>1,key);
    for(const n of [60,66,67,70,80,89,99]){
      const svg=draw(n);
      assert.equal(svg.includes('garden-fallen'),n<67,key);
      assert.ok(svg.includes('garden-blade'),key);
      const sites=[...svg.matchAll(/transform="translate\(([^)]+)\)[^"]*"><g class="garden-(fruit|seeds)"/g)];
      assert.ok(sites.length>=3,key);
      assert.ok(sites.every(m=>m[2]===(fruit?'fruit':'seeds')),key);
      assert.deepEqual(sites.map(m=>m[1]),tips.slice(0,sites.length),key);
    }
  }
  assert.equal(forms.size,art.speciesCount);
});

test('A growing plant keeps its first leaves, loads its spurs and prepares the next pot',()=>{
  const source=gardenArtSource();
  const art=vm.runInNewContext(source+'\n;StudioGardenArt'),owner='garden-catalog';
  for(let cycle=0;cycle<art.speciesCount;cycle++){
    const {key,leaf,fruit,bare}=art.variety(owner,cycle);
    const draw=n=>art.plant(art.growth('',n,cycle,null,owner).stage,n,cycle,owner,'',0,undefined,true);
    const leaves=n=>[...draw(n).matchAll(/translate\(([\d.]+ [\d.]+)\) scale\(-?1 1\)"><g class="garden-blade"/g)].map(m=>m[1]);
    const first=leaves(14),later=leaves(15);
    assert.ok(first.length>=2&&first.every(pos=>later.includes(pos)),key);
    if(leaf!=='rosette'){
      const height=n=>Number(draw(n).match(/data-size="([^"]+)"/)[1]);
      assert.ok(height(15)>=height(14)&&height(15)<height(14)*1.1,key);
    }
    if(bare){
      assert.equal(leaves(51).length,0,key);
      assert.ok(leaves(57).length>0&&leaves(60).length>0,key);
    }
    if(fruit){
      const load=n=>[...draw(n).matchAll(/class="garden-bunch" transform="translate\([-\d.]+ ([\d.]+)\)/g)].map(m=>Number(m[1]));
      assert.equal(load(60).length,3,key);
      for(const n of [70,80,89])assert.ok(load(n).every((drop,i)=>drop>load(n-10)[i]),key);
    }
    const water=new Set();
    for(let n=90;n<100;n++){
      const svg=draw(n);
      assert.equal((svg.match(/class="garden-pot"/g)||[]).length,1,key);
      assert.equal((svg.match(/water-drop"/g)||[]).length,22,key);
      water.add(svg);
    }
    assert.equal(water.size,10,key);
    const next=art.growth('',0,cycle+1,null,owner);
    assert.equal(next.phase,'New seed');
    assert.match(art.plant(next.stage,0,next.cycle,owner),/class="garden-seed"/);
  }
});

test('Young plants are never mirror images and never lose all their leaves', () => {
  const source=gardenArtSource();
  const art=vm.runInNewContext(source+'\n;StudioGardenArt'),owner='garden-catalog',lean=new Set();
  for(let cycle=0;cycle<art.speciesCount;cycle++){
    for(let n=5;n<35;n++)assert.ok(art.plant(2,n,cycle,owner).match(/skewX/g)?.length>=2,`${cycle} at ${n}`);
    if(art.variety(owner,cycle).leaf==='rosette')continue;
    const pair=[...art.plant(1,10,cycle,owner).matchAll(/translate\(([\d.]+) ([\d.]+)\) scale\((-?1) 1\)/g)].slice(0,2).map(m=>m.slice(1).map(Number));
    assert.notEqual(pair[0][1],pair[1][1],'seed leaves sit at different heights');
    lean.add(pair[0][2]);
  }
  assert.equal(lean.size,2,'species lean to either side');
});

test('Every stage uses the species own seed, leaf, bud and flower', () => {
  const source=gardenArtSource();
  const art=vm.runInNewContext(source+'\n;StudioGardenArt');
  const owner='garden-catalog',bare=['cherry','cornel','plum','azalea','magnolia','forsythia'];
  for(let cycle=0;cycle<art.speciesCount;cycle++){
    const {key,index}=art.variety(owner,cycle);
    const cells=(svg,sheet)=>new Set([...svg.matchAll(new RegExp(`<image x="(-?\\d+)" y="(-?\\d+)"[^>]+/${sheet}\\.webp`,'g'))].map(m=>-m[2]*6-m[1]));
    const own=(n,sheet)=>{
      const g=art.growth('',n,cycle,null,owner);
      return cells(art.plant(g.stage,n,cycle,owner)+art.meter(g),sheet);
    };
    assert.deepEqual([...own(0,'kernels')],[index]);
    // Young leaves come from the shared sheet or from the plant's own strip of views.
    const young=art.plant(2,20,cycle,owner);
    assert.ok(young.includes(`species-${index}.webp`));
    assert.ok([...own(20,'leaves')].every(cell=>cell===index));
    assert.deepEqual([...own(38,'buds')],[index]);
    for(const n of [43,51,59])assert.deepEqual([...own(n,'flowers')],[index]);
    // Early shrubs flower on leafless twigs, and their leaves follow.
    const foliage=n=>/garden-foliage/.test(art.plant(3,n,cycle,owner));
    assert.equal(foliage(51),!bare.includes(key));
    assert.equal(foliage(70),true);
    const strip=art.meter({...art.growth('',59,cycle,null,owner),leaves:[1,1,1,1,1]}).split('data-garden-target')[0];
    assert.equal(new Set(strip.split('data-garden-step=').slice(1).map(x=>x.slice(3))).size,5,'five opening moments');
  }
});

test('Each garden variety sprouts in five distinct frames in the pot and progress strip', () => {
  const source=gardenArtSource();
  const art=vm.runInNewContext(source+'\n;StudioGardenArt');
  assert.equal(art.speciesCount,30);
  const owner='garden-catalog',seen=new Set();
  for(let cycle=0;cycle<art.speciesCount;cycle++){
    const state=n=>art.growth('',n,cycle,null,owner);
    seen.add(state(0).plant.key);
    const plants=new Set();
    for(let n=0;n<5;n++){
      const g=state(n),plant=art.plant(g.stage,n,cycle,owner);
      assert.equal(g.goal,'Until it sprouts');
      assert.equal(g.marker,'sprouting');
      assert.equal(g.leaves.reduce((sum,f)=>sum+f,0),5*n/4);
      if(n===0)assert.doesNotMatch(plant,/garden-foliage/);
      else assert.match(plant,/garden-foliage/);
      plants.add(plant);
    }
    assert.equal(plants.size,5);
    const strip=art.meter(state(4)).split('data-garden-target')[0];
    assert.equal((strip.match(/data-garden-marker="sprouting"/g)||[]).length,5);
    assert.doesNotMatch(strip,/garden-leaf-wash|NaN|undefined/);
    assert.equal((strip.match(/garden-foliage/g)||[]).length,4);
    assert.equal(state(5).goal,'Until its leaves unfold');
    assert.equal(state(5).progress,0);
  }
  assert.equal(seen.size,art.speciesCount);
});

test('Each fruit-bearing species uses five distinct forming and ripening paintings in order', () => {
  const source=gardenArtSource();
  const art=vm.runInNewContext(source+'\n;StudioGardenArt');
  const owner='student:fixture';
  for(let cycle=0;cycle<30;cycle++){
    if(!art.variety(owner,cycle).fruit)continue;
    const state=n=>art.growth('C2',n,cycle,null,owner);
    const strips=n=>art.meter({...state(n),leaves:[1,1,1,1,1]}).split(/<svg viewBox="0 0 30 26" data-garden-marker="[^"]+" data-garden-step="\d+"/).slice(1).map(x=>x.split('<svg viewBox="0 0 30 30" data-garden-target=')[0]);
    const forming=strips(60),ripening=strips(80);
    assert.equal(forming.length,5);assert.equal(ripening.length,5);
    assert.equal(new Set(forming).size,5);assert.equal(new Set(ripening).size,5);
    assert.match(forming[0],/flowers\.webp/);
    assert.doesNotMatch(forming[0],/fruit\.webp/);
    assert.match(forming[1],/flowers\.webp/);assert.match(forming[1],/fruit\.webp/);
    for(const icon of forming.slice(2)){assert.match(icon,/fruit\.webp/);assert.doesNotMatch(icon,/flowers\.webp/)}
    for(const icon of ripening){assert.match(icon,/fruit\.webp/);assert.doesNotMatch(icon,/flowers\.webp/)}
    assert.match(ripening[0],/grayscale\(1\)/);
    assert.match(ripening[4],/grayscale\(0\)/);
    assert.equal(state(60).marker,'fruit-forming');
    assert.equal(state(80).marker,'fruit-ripening');
  }
});

test('Garden cycles through 30 species, five leaves, bloom and fruit or dry seed', () => {
  const source = gardenArtSource();
  const art = vm.runInNewContext(source + '\n;StudioGardenArt');
  const owner = 'student:fixture';
  const species = new Set(), ids = new Set();
  let dry = 0;
  for(let cycle=0;cycle<30;cycle++){
    const plant = art.variety(owner,cycle);
    species.add(plant.key);
    if(!plant.fruit)dry++;
    assert.equal(art.variety(owner,cycle+30).key,plant.key);
    assert.ok(plant.name && plant.meaning && plant.koMeaning);
    const state = n=>art.growth('C2',n,cycle,null,owner);
    assert.equal(state(0).master,cycle>0);
    assert.equal(state(0).progress,0);
    for(const n of [35,42,43,51,59]){
      assert.equal(state(n).goal,'Until it blossoms');
      assert.equal(state(n).marker,'bloom');
    }
    assert.equal(state(60).goal,plant.fruit?'Until it bears fruit':'Until its seeds mature');
    assert.equal(state(80).goal,plant.fruit?'Until its fruit ripens':'Until its seeds mature');
    assert.equal(state(59).progress,24/25);
    assert.equal(state(60).progress,0);
    assert.equal(state(80).progress,plant.fruit?0:2/3);
    assert.equal(state(90).progress,0);
    assert.equal(state(99).goal,'Until a new seed is planted');
    assert.equal(state(99).progress,.9);
    for(const n of [90,95,99]){
      const current=art.plant(4,n,cycle,owner,'active',0,undefined,true);
      assert.match(current,/garden-watering-pot/);
      assert.match(current,/watering-pot\.webp/);
      assert.doesNotMatch(current,/growth\.webp|flowers\.webp|fruit\.webp|seeds\.webp|garden-crown/);
      assert.match(art.meter(state(n)),/watering-pot\.webp/);
    }
    for(const n of [90,95,99])assert.equal(state(n).phase,'Until a new seed is planted');
    assert.doesNotMatch(art.plant(4,89,cycle,owner,'active',0,undefined,true),/watering-pot/);
    assert.doesNotMatch(art.plant(4,99,cycle,owner),/watering-pot/);
    assert.equal((art.meter(state(59)).match(/viewBox="0 0 30 26"/g)||[]).length,5);
    for(const n of [0,4,5,15,34,35,43,50,51,59,60,70,80,89,90,99]){
      const g = state(n);
      const svg = art.plant(g.stage,n,cycle,owner,'cycle'+cycle+'n'+n);
      assert.equal(g.plant.key,plant.key);
      assert.doesNotMatch(svg,/NaN|undefined|student:fixture/);
      assert.doesNotMatch(svg,/garden-mark|favicon|blissful-bookmark-icon/);
      assert.match(svg,/class="garden-pot"/);
      assert.match(svg,/class="garden-watercolor"/);
      assert.ok(svg.includes('/static/garden/growth.webp'));
      if(n<35)assert.doesNotMatch(svg,/flowers.webp|seeds.webp|fruit.webp/);
      if(n>=35&&n<43)assert.match(svg,/buds.webp/);
      if(n>=43&&n<60)assert.match(svg,/flowers.webp/);
      if(n<43)assert.ok(!svg.includes(plant.key+'-'));
      if(n>=60){
        const part=plant.fruit?'fruit':'seeds';
        assert.ok(svg.includes('class="garden-'+part+'"'));
        assert.ok(svg.includes('/static/garden/'+part+'.webp'));
        assert.doesNotMatch(svg,/flowers.webp/);
      }
      assert.match(svg,/class="garden-crown"/);
      const local = new Set();
      for(const [,id] of svg.matchAll(/ id="([^"]+)"/g)){
        assert.ok(!ids.has(id),id);
        ids.add(id);
        local.add(id);
      }
      for(const [,id] of svg.matchAll(/(?:url\(#|href="#)([\w-]+)/g))assert.ok(local.has(id),id);
    }
    const frames=[60,70,80,90].map(n=>art.plant(4,n,cycle,owner));
    const prefix=svg=>svg.split('<g class="garden-'+(plant.fruit?'fruit':'seeds')+'"')[0];
    assert.equal(new Set(frames.map(prefix)).size,1,'stalk, foliage and attachment point stay fixed');
    assert.equal(new Set(frames).size,4);
    const sizes=frames.map(svg=>Number(svg.slice(prefix(svg).length).match(/<svg [^>]+width="([^"]+)"/)[1]));
    assert.ok(sizes.every((size,i)=>!i||sizes[i-1]<size));
    assert.ok(!plant.fruit||sizes.at(-1)<=88);
    const blooms=[35,42,43,47,51].map(n=>art.plant(3,n,cycle,owner));
    assert.equal(new Set(blooms).size,5);
    assert.notEqual(art.plant(3,51,cycle,owner),art.plant(3,59,cycle,owner),'full bloom keeps growing richer');
  }
  for(const file of ['growth','flowers','seeds','fruit']){
    const data=readFileSync(new URL('../static/garden/'+file+'.webp',import.meta.url));
    assert.equal(data.toString('ascii',8,12),'WEBP');
  }
  const order=[0,19,1,2,20];
  for(const [cycle,slot] of order.entries()){
    const g=art.growth('C2',90,cycle,null,owner,order);
    assert.equal(g.plant.key,art.variety(owner,slot).key);
    assert.equal(art.plant(4,90,cycle,owner,'',0,order),art.plant(4,90,slot,owner));
  }
  assert.equal(species.size,30);
  assert.equal(dry,18);
  assert.ok(species.has('dandelion'));
});


test('calendar status severity uses counts, not an error word in a normal status', async () => {
  const script = readFileSync(new URL('../frontend/js/workspace-ui.js', import.meta.url), 'utf8').split('// Shared text + icon', 1)[0];
  const elements = new Map();
  const getElementById = id => {
    if (!elements.has(id)) elements.set(id, {dataset:{},addEventListener(){}});
    return elements.get(id);
  };
  let response = {enabled:true,configured:true,pending:0,failed:0,last_synced:0,error:'',reason:''};
  const context = {document:{getElementById},admin:true,student:null,setInterval(){},
    api:async()=>{if(response instanceof Error)throw response;return response}};
  vm.runInNewContext(script, context);
  const status = getElementById('teacherCalendarSyncStatus'), check = getElementById('teacherCalendarCheck');
  await check.onclick();
  assert.equal(status.dataset.noticeState,'info');
  assert.match(status.textContent,/오류 0건/);
  response={...response,pending:1,failed:1,error:'Google authorization failed HTTP 401'};
  await check.onclick();
  assert.equal(status.dataset.noticeState,'error');
  assert.match(status.textContent,/오류 1건/);
  response={...response,error:'Google authorization rejected (HTTP 400; invalid_grant); reconnect Google Calendar'};
  await check.onclick();
  assert.match(status.textContent,/Refresh Token 거부.*invalid_grant/);
  response={...response,error:'Google authorization rejected (HTTP 401; invalid_client); check Google OAuth client credentials'};
  await check.onclick();
  assert.match(status.textContent,/Client ID \/ Client Secret 확인.*invalid_client/);
  response=new Error('Connection lost');
  await check.onclick();
  assert.equal(status.dataset.noticeState,'error');
  assert.equal(status.textContent,'Connection lost');
  response={enabled:true,configured:true,pending:0,failed:0,error:''};
  await check.onclick();
  assert.equal(status.dataset.noticeState,'info');
});

test('explicit status severity preserves genuine errors and ignores normal summaries', () => {
  const script=readFileSync(new URL('../frontend/js/shared-notifications.js',import.meta.url),'utf8');
  const classify=vm.runInNewContext(script.split(' function schedule()',1)[0]+' return isError; })();');
  const element=(noticeState,role='status')=>({dataset:{noticeState},getAttribute:()=>role,
    classList:{contains:()=>false},id:''});
  assert.equal(classify(element('info'),'자동 연동 사용 중 · 오류 0건'),false);
  assert.equal(classify(element('success'),'저장되었습니다.'),false);
  assert.equal(classify(element('error'),'Connection lost'),true);
  assert.equal(classify(element('error'),'오류 없음 · 연결 실패'),true);
  assert.equal(classify(element(undefined),'연결 실패'),true);
  assert.equal(classify(element(undefined,'alert'),'Unknown problem'),true);
});

test('visible speech offsets use compact UTF-16 runs, including repeated words',()=>{
 const source=readFileSync(new URL('../frontend/js/study-source.js',import.meta.url),'utf8');
 const {visibleSpeechWordOffsets,studyWordAt}=vm.runInNewContext(source+'\n;({visibleSpeechWordOffsets,studyWordAt})');
 const words=visibleSpeechWordOffsets('😀  hello hello',12);
 assert.deepEqual(Array.from(words,w=>[w.start,w.end,w.compactStart,w.compactEnd]),[[0,2,12,14],[4,9,14,19],[10,15,19,24]]);
 assert.equal(studyWordAt(words,2),undefined);
 assert.equal(studyWordAt(words,10),words[2]);
});

test('JSON transport cancels stale layout reads without normalising abort into an error',async()=>{
 const source=readFileSync(new URL('../frontend/js/booking-and-account.js',import.meta.url),'utf8');
 const transport=source.slice(source.indexOf('async function studioJsonRequest('),source.indexOf('function renderDur('));
 let requests=0;
 const api=vm.runInNewContext(transport+'\n;studioJsonRequest',{
  window:{},AbortController,DOMException,setTimeout,clearTimeout,student:null,
  fetch:async(path,{signal})=>{
   requests++;
   if(path.endsWith('/normal'))return {ok:true,json:async()=>({ok:true})};
   return new Promise((_,reject)=>signal.addEventListener('abort',()=>reject(new DOMException('Cancelled','AbortError')),{once:true}));
  }
 });
 const controller=new AbortController();
 const cancelled=api('reader/library/fixture/layout',undefined,'GET',{signal:controller.signal});
 controller.abort();
 await assert.rejects(cancelled,{name:'AbortError'});
 await assert.rejects(api('reader/library/fixture/layout',undefined,'GET',{signal:controller.signal}),{name:'AbortError'});
 assert.equal(requests,1);
 assert.equal((await api('normal')).ok,true);
});

test('floating player polling stops while hidden and is disposed exactly once',()=>{
 const source=readFileSync(new URL('../frontend/js/study-runtime.js',import.meta.url),'utf8');
 const timers=new Map();let count=0,sequence=0,visible=true,listener=null;
 const doc={hidden:false,addEventListener(type,fn){assert.equal(type,'visibilitychange');listener=fn},removeEventListener(type,fn){assert.equal(listener,fn);listener=null}};
 const start=vm.runInNewContext(source.slice(source.indexOf('function startStudyMiniSync('),source.indexOf('function undockReader('))+'\n;startStudyMiniSync',{
  document:doc,setInterval:fn=>{timers.set(++sequence,fn);return sequence},clearInterval:id=>timers.delete(id)
 });
 const dispose=start(()=>count++,()=>visible);
 assert.equal(count,1);assert.equal(timers.size,1);
 doc.hidden=true;listener();assert.equal(timers.size,0);
 doc.hidden=false;listener();assert.equal(timers.size,1);assert.equal(count,2);
 visible=false;[...timers.values()][0]();assert.equal(timers.size,0);
 dispose();assert.equal(listener,null);
});

test('Reader captures the same visible anchor with a single geometry read and safely handles jumps', () => {
  const runtime=readFileSync(new URL('../frontend/js/study-runtime.js',import.meta.url),'utf8');
  const capture=vm.runInNewContext(runtime.slice(runtime.indexOf('function captureStudyAnchor'),runtime.indexOf('function restoreStudyAnchor'))+';captureStudyAnchor');
  let scroll=1015,reads=0;
  const pane={clientHeight:300,getBoundingClientRect:()=>({top:0,left:0,width:200,height:300})};
  const items=Array.from({length:150},(_,i)=>({getBoundingClientRect(){reads++;return {top:i*100-scroll,bottom:(i+1)*100-scroll,left:0,width:200,height:100}}}));
  const first=capture(pane,items);
  assert.equal(first.node,items[10]); assert.equal(first.y,.15);
  reads=0;scroll=1030;
  const second=capture(pane,items,first);
  assert.equal(second.node,first.node); assert.equal(second.y,.3); assert.equal(reads,1);
  scroll=6005;
  const jump=capture(pane,items,second);
  assert.equal(jump.node,items[60]); assert.equal(jump.y,.05);
  const replacement={getBoundingClientRect:items[60].getBoundingClientRect};
  items[60]=replacement;
  assert.equal(capture(pane,items,jump).node,replacement);
});

const calendarSource=uiControls.split('// STUDIO_APP_CONTROLS')[0]+
  readFileSync(new URL('../frontend/js/home-calendar.js',import.meta.url),'utf8');

test('home calendar uses first-available response without making a second slot request', async () => {
  const source=calendarSource;
  class FixedDate extends Date { constructor(...args){super(...(args.length?args:['2026-12-10T06:00:00Z']))} }
  const element=()=>({children:[],attrs:{},classList:{contains:()=>true,remove(){}},append(...children){this.children.push(...children)},replaceChildren(...children){this.children=children},setAttribute(k,v){this.attrs[k]=v}});
  const ids=Object.fromEntries(['homeCalendar','homeMonth','homePrev','homeNext','homeSlots','homeSlotHint','homeSlotTitle','studioSchedule','account'].map(id=>[id,element()]));
  ids.studioSchedule.textContent='{}';
  const window={},calls=[],selected=[],clicked=[];
  vm.runInNewContext(source,{Date:FixedDate,window,document:{body:{dataset:{studioSessionRole:'student'}},getElementById:id=>ids[id],createElement:element,createDocumentFragment:element},console});
  window.studioHomeCalendar.connect({
    getSlots:async (day,first)=>{calls.push([day,first]);return {date:'2026-12-12',slots:['13:00']}},
    onSelect:day=>selected.push(day),onMemberSlot:(day,time)=>clicked.push([day,time])
  });
  window.studioHomeCalendar.reset();
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(calls,[['2026-12-10',true]]);
  assert.deepEqual(selected,['2026-12-10','2026-12-12']);
  assert.equal(ids.homeSlots.children.length,1);
  ids.homeSlots.children[0].onclick();
  assert.deepEqual(clicked,[['2026-12-12','13:00']]);
  const days=ids.homeCalendar.children[0].children;
  assert.equal(days.find(b=>b.textContent==='12').attrs['aria-pressed'],'true');
  assert.match(days.find(b=>b.textContent==='12').attrs['aria-label'],/^12 · 2026-12-12/);
});

test('initial guest home calendar hands off its pending lookup without a duplicate request', async () => {
  const source=calendarSource;
  class FixedDate extends Date { constructor(...args){super(...(args.length?args:['2026-12-10T06:00:00Z']))} }
  const element=tag=>({tag,children:[],attrs:{},classList:{contains:()=>false,remove(){},add(){}},append(...children){this.children.push(...children)},replaceChildren(...children){this.children=children},setAttribute(k,v){this.attrs[k]=v}});
  const ids=Object.fromEntries(['homeCalendar','homeMonth','homePrev','homeNext','homeSlots','homeSlotHint','homeSlotTitle','studioSchedule','account'].map(id=>[id,element(id)]));
  ids.studioSchedule.textContent='{}';
  const window={},body={dataset:{}},selected=[],calls=[],notices=[],memberClicks=[];
  let resolveInitial;
  const fetch=url=>{calls.push(url);return new Promise(resolve=>{resolveInitial=resolve})};
  const location={protocol:'https:',pathname:'/'};
  vm.runInNewContext(source,{Date:FixedDate,window,location,fetch,document:{body,getElementById:id=>ids[id],createElement:element,createDocumentFragment:()=>element('fragment')},console});
  assert.equal(calls.length,1);
  body.dataset.studioSessionRole='guest';
  const options={isGuest:()=>body.dataset.studioSessionRole==='guest',onSelect:d=>selected.push(d),dateLabel:()=> 'Availability',
    onGuestNotice:()=>notices.push('guest'),onMemberSlot:(d,t)=>memberClicks.push([d,t]),getSlots:async(d,first)=>{calls.push([d,first]);return {date:d,slots:['14:00']}}};
  assert.equal(window.studioHomeCalendar.connect(options),true);
  resolveInitial({ok:true,json:async()=>({date:'2026-12-12',slots:['13:00']})});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(calls.length,1);
  assert.equal(selected.at(-1),'2026-12-12');
  assert.equal(ids.homeSlots.children[0].tag,'button');
  ids.homeSlots.children[0].onclick();
  assert.deepEqual(notices,['guest']);
  // A later visit, including a changed identity, must refresh rather than use
  // the initial public snapshot.
  body.dataset.studioSessionRole='student';
  assert.equal(window.studioHomeCalendar.connect(options),false);
  window.studioHomeCalendar.reset();
  await new Promise(resolve=>setImmediate(resolve));
  assert.deepEqual(calls.at(-1),['2026-12-10',true]);
  ids.homeSlots.children[0].onclick();
  assert.deepEqual(memberClicks,[['2026-12-10','14:00']]);
});

test('guest handoff upgrades already-rendered slots and keeps the selected date', async () => {
  const source=calendarSource;
  class FixedDate extends Date { constructor(...args){super(...(args.length?args:['2026-12-10T06:00:00Z']))} }
  const element=tag=>({tag,children:[],attrs:{},classList:{contains:()=>false,remove(){},add(){}},append(...children){this.children.push(...children)},replaceChildren(...children){this.children=children},setAttribute(k,v){this.attrs[k]=v}});
  const ids=Object.fromEntries(['homeCalendar','homeMonth','homePrev','homeNext','homeSlots','homeSlotHint','homeSlotTitle','studioSchedule','account'].map(id=>[id,element(id)]));
  ids.studioSchedule.textContent='{}';
  const window={},body={dataset:{}},calls=[],selected=[],notices=[];
  vm.runInNewContext(source,{Date:FixedDate,window,location:{protocol:'https:',pathname:'/'},
    fetch:async url=>{calls.push(url);return {ok:true,json:async()=>({date:'2026-12-12',slots:['13:00']})}},
    document:{body,getElementById:id=>ids[id],createElement:element,createDocumentFragment:()=>element('fragment')},console});
  await new Promise(resolve=>setImmediate(resolve));
  assert.equal(ids.homeSlots.children[0].tag,'span');
  body.dataset.studioSessionRole='guest';
  assert.equal(window.studioHomeCalendar.connect({onSelect:d=>selected.push(d),onGuestNotice:()=>notices.push('guest')}),true);
  assert.deepEqual(selected,['2026-12-12']);
  assert.equal(calls.length,1);
  assert.equal(ids.homeSlots.children[0].tag,'button');
  ids.homeSlots.children[0].onclick();
  assert.deepEqual(notices,['guest']);
});

test('member booking calendar reuses formatters and reads date availability once per cell', () => {
  const source=readFileSync(new URL('../frontend/js/booking-and-account.js',import.meta.url),'utf8');
  const dateHelpers=studioDates+source.slice(source.indexOf('const bookingPrettyDayFormatter='),source.indexOf('function load(){'));
  const renderer=source.slice(source.indexOf('function renderCal(){'),source.indexOf('let slotWatchMode='));
  class FixedDate extends Date { constructor(...args){super(...(args.length?args:['2026-12-10T06:00:00Z']))} }
  const counts={formatters:0,availability:0,renders:0};
  const element=()=>({children:[],append(...children){this.children.push(...children)},replaceChildren(...children){this.children=children;counts.renders++},setAttribute(){}});
  const els=Object.fromEntries(['calendar','month','prev','next'].map(id=>[id,element()]));
  function DateTimeFormat(...args){counts.formatters++;return new Intl.DateTimeFormat(...args)}
  const ctx=vm.createContext({Date:FixedDate,Intl:{DateTimeFormat},editing:null,year:2026,month:11,selected:'2026-12-10',document:{createElement:element,createDocumentFragment:element},
    $:s=>els[s.slice(1)],dateAvailability:()=>{counts.availability++;return 'Availability'},markHoliday(){}});
  vm.runInContext(calendarSource.split('// Public calendar')[0]+dateHelpers+'\n'+renderer+'\nrenderCal();renderCal()',ctx);
  assert.equal(counts.formatters,2);
  assert.equal(counts.availability,62);
  assert.equal(counts.renders,2);
  const days=els.calendar.children[0].children.filter(x=>x.className?.startsWith('day'));
  assert.equal(days.length,31);
  assert.equal(days[8].disabled,true);
  assert.match(days[9].className,/active today/);
  assert.equal(days[9].disabled,false);
});

test('static teacher editors mount once, only for an authenticated teacher', () => {
  const source=readFileSync(new URL('../frontend/js/messages-and-startup.js',import.meta.url),'utf8');
  const booking=readFileSync(new URL('../frontend/js/account-navigation.js',import.meta.url),'utf8');
  const init=source.slice(source.indexOf('let teacherEditorsReady='),source.indexOf('function initializePublicPage()'));
  const forms=Object.fromEntries(['noteForm','boardForm','dailyAdminForm','inlineNoteForm','materialNoteForm'].map(id=>[id,{id,editor:null,hint:false,video:false,
    querySelector(s){return s==='.rich-editor'?this.editor:s==='.spelling-help'?this.hint:null}}]));
  const installed=[],social=[],clean=[],hints=[];
  const ctx=vm.createContext({admin:false,student:null,$:s=>s==='#boardForm .rich-toolbar'?{before:()=>hints.push('board')}:forms[s.slice(1)],
    installRich(id,name){installed.push([id,name]);const f=forms[id];f.editor={before:()=>{f.hint=true}}},
    spellingHelp:{cloneNode:()=>({})},regularVideoFields:f=>f.video,installRegularPostControls:f=>{f.video=true;social.push(f.id)},
    markPostEditorClean:id=>clean.push(id),document:{createElement:tag=>({tag,children:[],append(...children){this.children.push(...children)}})}});
  const controls=readFileSync(new URL('../frontend/js/ui-controls.js',import.meta.url),'utf8');
  vm.runInContext(controls+init+'\ninitializeTeacherEditors();student={id:"student"};initializeTeacherEditors()',ctx);
  assert.equal(installed.length,0);
  vm.runInContext('student=null;admin=true;initializeTeacherEditors();initializeTeacherEditors()',ctx);
  assert.deepEqual(installed.map(([id])=>id),Object.keys(forms));
  assert.equal(Object.values(forms).filter(f=>f.hint).length,3);
  assert.deepEqual(social,['boardForm','dailyAdminForm']);
  assert.deepEqual(clean,['inlineBoardEditor','inlineDailyEditor']);
  assert.deepEqual(hints,['board']);
  assert.match(booking,/if\(role==='teacher'\)\{window\.blissfulAnalytics\?\.excludeTeacher\(\);initializeTeacherEditors\(\);\}/);
});

const examSource = ['speaking-question-bank.js','speaking-exam-data.js'].map(file=>readFileSync(new URL('../frontend/js/'+file,import.meta.url),'utf8')).join('\n');
const speakingExam = vm.runInNewContext(examSource + '\n;StudioSpeakingExam');
test('TOEIC Speaking original mock has all 11 tasks and the standard task timers', () => {
  const questions = speakingExam.build('toss',undefined,undefined,()=>0);
  assert.equal(questions.length, 11);
  assert.deepEqual(Array.from(questions, q => [q.prep, q.answer]),
    [[45,45],[45,45],[45,30],[45,30],[3,15],[3,15],[3,30],[3,15],[3,15],[3,30],[45,60]]);
  assert.deepEqual(Array.from(questions.filter(q => q.picture), q => q.picture), ['office','cafe']);
  assert.equal(questions[7].reading, 45);
  assert.equal(questions[9].repeat, 2);
  assert.equal(questions.filter(q => q.information).length, 3);
  assert.ok(questions.every(q => q.prompt && q.hint));
});
test('TOSS cycles through 100 original picture assets, two distinct per session', () => {
  let history=[], previous=[], all=new Set();
  for(let run=0;run<50;run++){
    const result=speakingExam.buildToss(history,()=>0);
    const pair=Array.from(result.questions.filter(q=>q.picture),q=>q.picture);
    assert.equal(new Set(pair).size,2);
    for(const key of pair){
      assert.ok(!all.has(key));all.add(key);
      const visual=speakingExam.pictureDetails({picture:key});
      assert.ok(visual.context&&visual.example);
      assert.ok(visual.example.split(/\s+/).length<=65);
      const bytes=readFileSync(new URL('..'+visual.src,import.meta.url));
      assert.equal(bytes.subarray(8,12).toString(),'WEBP');
      assert.ok(bytes.length<300000);
    }
    history=result.history;previous=pair;
  }
  assert.equal(all.size,100);
  const next=speakingExam.buildToss(history,()=>0);
  for(const q of next.questions.filter(q=>q.picture))assert.ok(!previous.includes(q.picture));
  assert.equal(next.history.length,100);
  assert.deepEqual(Array.from(next.history.slice(-2)),Array.from(history.slice(0,2)));
  assert.equal(speakingExam.buildToss(['unknown','office','office'],()=>0).history.length,3);
  assert.equal(speakingExam.buildToss(null,()=>0).history.length,2);
});
test('pronunciation payload separates original read-aloud text and free responses',()=>{
  const questions=speakingExam.build('toss',undefined,undefined,()=>0);
  const read=speakingExam.pronunciationRequest(questions[0],'audio');
  assert.equal(read.mode,'speaking-read-aloud');
  assert.equal(read.reference,questions[0].prompt);
  assert.equal(read.consent,true);
  const free=speakingExam.pronunciationRequest(questions[2],'audio');
  assert.equal(free.mode,'speaking');
  assert.ok(!Object.hasOwn(free,'reference'));
});
test('summary returns at most three actionable priorities, counting each question once',()=>{
  const a={category:'grammar',note:'관사를 확인하세요.'},b={category:'detail',note:'예시를 추가하세요.'};
  const result=speakingExam.summarizeFeedback([[a,a,b],[a,{category:'organization',note:'핵심부터 말하세요.'}],[{category:'task',note:'모든 요구에 답하세요.'}]]);
  assert.equal(result.length,3);
  assert.equal(result[0].category,'grammar');
  assert.equal(result[0].count,2);
  assert.equal(result[0].note,a.note);
});
test('TOSS picture questions use the matching original visual, observed context and 30-second example', () => {
  const questions=speakingExam.build('toss',undefined,undefined,()=>0);
  const office=speakingExam.pictureDetails(questions[2]),cafe=speakingExam.pictureDetails(questions[3]);
  assert.equal(office.src,'/static/toss-picture-03.webp');
  assert.equal(cafe.src,'/static/toss-picture-04.webp');
  assert.match(office.context,/four adults/);
  assert.match(office.context,/woman on the left writes/);
  assert.match(cafe.context,/five adults/);
  assert.match(cafe.context,/woman reads a book/);
  assert.equal(speakingExam.taskContext(questions[2]),office.context);
  assert.equal(speakingExam.taskContext(questions[3]),cafe.context);
  assert.equal(speakingExam.pictureDetails(questions[0]),null);
  for(const visual of [office,cafe]){
    const bytes=readFileSync(new URL('..'+visual.src,import.meta.url));
    assert.equal(bytes.subarray(0,4).toString(),'RIFF');
    assert.equal(bytes.subarray(8,12).toString(),'WEBP');
    assert.ok(bytes.length<250000);
    assert.ok(visual.example.split(/\s+/).length<=55);
  }
});
test('OPIc survey responses choose relevant topics and self-assessment changes difficulty, not target grade', () => {
  const home = [[],[],[0],[3],[2],[],[3]];
  const travel = [[],[],[1],[0],[0],[1],[0]];
  const low = speakingExam.build('opic',home,1,()=>0.8);
  const high = speakingExam.build('opic',travel,6,()=>0.8);
  assert.equal(speakingExam.survey.length, 7);
  assert.equal(speakingExam.assessment.length, 6);
  assert.equal(low.length, 12);
  assert.equal(high.length, 15);
  assert.notDeepEqual(Array.from(low.slice(1,10), q => q.prompt), Array.from(high.slice(1,10), q => q.prompt));
  assert.notEqual(low[3].prompt, high[3].prompt);
  assert.notEqual(low.at(-1).prompt, high.at(-1).prompt);
  assert.equal(low[0].prep, 0);
  assert.ok(low.some(q => q.type.startsWith('Role-play')));
  assert.ok(speakingExam.goals.opic.includes('IH'));
  assert.equal(speakingExam.goals.toss.at(-1),'200');
  assert.equal(speakingExam.clock(2400), '40:00');
  assert.equal(speakingExam.clock(0), '00:00');
  assert.match(speakingExam.taskContext(speakingExam.buildToss([],()=>0).questions[7]), /9:00 AM/);
});

test('OPIc second assessment selects the remaining original prompts without replacing the first seven', () => {
  const plan=speakingExam.opicPlan([[],[],[0],[0],[2],[],[0]],3,()=>0.8);
  const first=speakingExam.opicFirst(plan);
  assert.equal(first.length,7);
  assert.deepEqual(Array.from(first,q=>q.type),['Introduction','Description','Routine','Past experience','Description','Routine','Past experience']);
  assert.equal(speakingExam.opicSecond(plan,-1).length,5);
  assert.equal(speakingExam.opicSecond(plan,0).length,8);
  assert.equal(speakingExam.opicSecond(plan,1).length,8);
  const high=speakingExam.opicPlan([],5,()=>0.5);
  assert.notEqual(speakingExam.opicSecond(high,-1).at(-1).prompt,speakingExam.opicSecond(high,1).at(-1).prompt);
  assert.ok(first.every(q=>q.prep===0&&q.answer===0));
});
test('each goal has a concise description and Korea TOEIC scores map to the published bands', () => {
  for(const goal of speakingExam.goals.opic)assert.match(speakingExam.goalOption('opic',goal),new RegExp('^'+goal+' · .+'));
  const expected=['NL/NM','NL/NM','NL/NM','NL/NM','NL/NM','NL/NM','NH','NH','NH','IL','IL','IM1','IM2','IM3','IH','IH','AL','AL','AM','AM','AH'];
  assert.deepEqual(Array.from(speakingExam.goals.toss,v=>speakingExam.goalOption('toss',v).split(' ')[1]),expected);
});

test('long speaking answers are encoded in bounded sequential chunks and cancel on identity change', async () => {
  const source=learningToolsSource();
  const start=source.indexOf('function recordingLevel(');
  const end=source.indexOf('\n}',source.indexOf('async function* speakingRecordingWavs('))+2;
  const calls=[];let active=true,duration=241,level=.5,volume=0;
  const stream=vm.runInNewContext(source.slice(start,end)+';speakingRecordingWavs',{
    decodeStudyRecording:async()=>({duration,getChannelData:()=>new Float32Array(16000).fill(level)}),
    renderRecordingWav:async(_decoded,offset,length,gain)=>{volume=gain;calls.push([offset,length]);return 'wave-'+offset;}
  });
  const chunks=[];
  for await(const chunk of stream({},()=>active))chunks.push(chunk);
  assert.equal(chunks.length,3);
  assert.ok(calls.every(([,frames])=>frames<=120*16000));
  assert.equal(calls.reduce((sum,[,frames])=>sum+frames,0),241*16000);
  assert.equal(calls[1][0],calls[0][1]);
  calls.length=0;
  for await(const chunk of stream({},()=>active)){assert.equal(chunk.part,1);active=false;}
  assert.equal(calls.length,1);
  assert.equal(volume,1);
  // A quiet microphone is raised. Silence and accidental taps are never sent.
  active=true;level=.1;duration=20;
  for await(const chunk of stream({},()=>active))assert.equal(chunk.total,1);
  assert.ok(volume>7.9&&volume<=8);
  calls.length=0;
  const send=async()=>{for await(const chunk of stream({},()=>active))void chunk;};
  level=.001;await assert.rejects(send,error=>error.httpStatus===422&&/소리가 거의 없어요/.test(error.message));
  level=.5;duration=.3;await assert.rejects(send,error=>error.httpStatus===422&&/너무 짧아요/.test(error.message));
  assert.equal(calls.length,0);
});

test('OPIc always begins with a self introduction and the two exams have distinct exam-style Azure voice presets', () => {
  for(let level=1;level<=6;level++){
    const items=speakingExam.build('opic',[],level,()=>0.5);
    assert.equal(items[0].type,'Introduction');
    assert.match(items[0].prompt,/introduce yourself/i);
  }
  assert.equal(speakingExam.voiceProfiles.opic.voice,'jenny');
  assert.equal(speakingExam.voiceProfiles.toss.voice,'male');
  assert.equal(speakingExam.voiceProfiles.opic.tone,'opic-interview');
  assert.equal(speakingExam.voiceProfiles.toss.tone,'toss-instructions');
});


test('speaking pronunciation only encodes the first 30 seconds and rejects empty audio',async()=>{
  const source=learningToolsSource();
  const start=source.indexOf('async function speakingPronunciationWav('),end=source.indexOf('async function* speakingPronunciationClips(',start);
  let duration=121,rendered=[];
  const encode=vm.runInNewContext(source.slice(start,end)+';speakingPronunciationWav',{
    decodeStudyRecording:async()=>({duration}),renderRecordingWav:async(_decoded,offset,frames)=>{rendered.push([offset,frames]);return 'encoded';}
  });
  assert.equal(await encode({}),'encoded');assert.deepEqual(rendered,[[0,480000]]);
  duration=12;assert.equal(await encode({}),'encoded');assert.deepEqual(rendered[1],[0,192000]);
  duration=.01;await assert.rejects(encode({}),/녹음이 너무 짧습니다/);
});


test('exam pronunciation clips cover a whole answer and cut long ones where the speaker is quiet',async()=>{
  const source=learningToolsSource();
  const start=source.indexOf('async function* speakingPronunciationClips('),end=source.indexOf('async function* speakingRecordingWavs(',start);
  let seconds=70;
  const clips=vm.runInNewContext(source.slice(start,end)+';speakingPronunciationClips',{
    decodeStudyRecording:async()=>{
      const samples=new Float32Array(seconds*16000).fill(.5);samples.fill(0,27*16000,28*16000);
      return {duration:seconds,getChannelData:()=>samples};
    },renderRecordingWav:async(_decoded,offset,frames)=>[offset,frames]
  });
  const rows=[];for await(const clip of clips({}))rows.push(clip);
  assert.ok(rows[1].start>27&&rows[1].start<28);
  assert.ok(rows.every(row=>row.seconds<=30&&!row.whole));
  assert.equal(rows.reduce((sum,row)=>sum+row.audio[1],0),70*16000);
  rows.forEach((row,i)=>assert.equal(row.audio[0],i?rows[i-1].audio[0]+rows[i-1].audio[1]:0));
  seconds=30;rows.length=0;for await(const clip of clips({}))rows.push(clip);
  assert.deepEqual(rows.map(row=>[row.start,row.seconds,row.whole]),[[0,30,true]]);
});

test('manual PDF reading regions preserve source offsets and omit only selected geometry',()=>{
 const text='HEADER body one two FOOTER';
 const words=[['HEADER',0,.05],['body',7,.30],['one',12,.30],['two',16,.45],['FOOTER',20,.92]].map(([value,start,top],i)=>({start,end:start+value.length,left:i===2?.32:.1,right:i===2?.48:.25,top,bottom:top+.03}));
 const all=study.pdfReadingAreaPlan(text,words,{bounds:null,skips:[]});
 assert.equal(all.text,text);
 const plan=study.pdfReadingAreaPlan(text,words,{bounds:{x:0,y:.2,w:1,h:.6},skips:[{x:.3,y:.2,w:.2,h:.3}]});
 assert.equal(plan.text,'body two');
 assert.equal(plan.sourceAt(0),7);assert.equal(plan.sourceAt(5),16);
 assert.equal(plan.spokenAt(16),5);
 assert.equal(study.pdfReadingAreaPlan(text,words,{bounds:{x:.8,y:.8,w:.1,h:.1},skips:[]}).text,'');
});

test('new TOSS libraries vary non-photo tasks while keeping one consistent information source',()=>{
 const zero=speakingExam.buildToss([],()=>0).questions,other=speakingExam.buildToss([],()=>.99).questions;
 for(const i of [0,1,4,5,6,7,8,9,10])assert.notEqual(zero[i].prompt,other[i].prompt);
 assert.notEqual(other[0].prompt,other[1].prompt);
 for(const q of other.slice(7,10))assert.equal(speakingExam.taskContext(q),other[7].informationSet.rows.map(row=>row.join(' | ')).join('\n'));
 assert.match(other[7].informationSet.title,/Animal care/);
 assert.match(speakingExam.buildToss([],()=>.065).questions[7].informationSet.title,/Community center/);
});

test('OPIc topic prompts and roleplay scenarios vary without changing test structure',()=>{
 const answers=[[],[],[0],[0,1],[0,1],[0],[0]];
 const a=speakingExam.opicPlan(answers,4,()=>0),b=speakingExam.opicPlan(answers,4,()=>.99);
 const first=speakingExam.opicFirst(a),second=speakingExam.opicSecond(a);
 assert.equal(first.length,7);assert.equal(second.length,8);
 assert.notDeepEqual(Array.from(first.slice(1),q=>q.prompt),Array.from(speakingExam.opicFirst(b).slice(1),q=>q.prompt));
 assert.notEqual(second[3].prompt,speakingExam.opicSecond(b)[3].prompt);
 assert.equal(first[0].type,'Introduction');
 assert.equal(speakingExam.opicSecond(b,-2).length,5);
});


test('recent speaking task groups rotate without breaking mock timing or linked information',()=>{
 const history=[];let photos=[];
 for(let run=0;run<3;run++){
  const result=speakingExam.buildToss(photos,()=>0,history);photos=result.history;
  assert.ok(speakingExam.validateMock('toss',result.questions));
  const keys=[...new Set(result.questions.map(q=>q.bankKey).filter(key=>!key.startsWith('toss:picture:')))];
  assert.ok(keys.every(key=>!history.includes(key)));history.push(...keys);
 }
 const answers=[[],[],[0],[0],[0],[],[]],first=speakingExam.opicPlan(answers,3,()=>0,[]);
 const questions=[...speakingExam.opicFirst(first),...speakingExam.opicSecond(first)];
 const recent=questions.map(q=>q.bankKey).filter(Boolean),next=speakingExam.opicPlan(answers,3,()=>0,recent);
 const variants=[...speakingExam.opicFirst(next),...speakingExam.opicSecond(next)];
 assert.ok(speakingExam.validateMock('opic',variants,3));
 assert.ok(variants.slice(1).every(q=>!recent.includes(q.bankKey)));
 for(let level=1;level<=6;level++)for(let adj=-1;adj<=1;adj++){
  const plan=speakingExam.opicPlan(answers,level,()=>0.42);
  assert.ok(speakingExam.validateMock('opic',[...speakingExam.opicFirst(plan),...speakingExam.opicSecond(plan,adj)],level+adj));
 }
 const malformed=speakingExam.buildToss([],()=>0).questions;malformed[0].answer=60;assert.equal(speakingExam.validateMock('toss',malformed),false);
});
test('OPIc full mocks pin the introduction, a non-survey Q8–10 and a connected role-play even after adjustment',()=>{
 const sparse=[[3],[3],[0],[5],[4],[4],[4]];
 const broad=[[0],[1],[0],[0,1,2,3,4],[0,1,2,3],[0,1,2,3],[0,1,2,3]];
 const choices=new Set(speakingExam.survey.flatMap(group=>group.options.map(row=>row.topic)));
 assert.ok(speakingExam.validSurvey(sparse)&&speakingExam.validSurvey(broad));
 for(const row of [[],[1,1],[3,4],[-1],[true],[5]])assert.ok(!speakingExam.validSurvey([...sparse.slice(0,6),row]));
 speakingExam.configure({changes:[{id:'opic:intro#0',prompt:'Describe your house.'},
  {id:'opic:topic:weather:0#1',disabled:true},{id:'opic:role:0#2',disabled:true}]});
 try{
  for(const answers of [sparse,broad])for(let level=1;level<=6;level++){
   const plan=speakingExam.opicPlan(answers,level,()=>0);
   const first=speakingExam.opicFirst(plan);
   assert.equal(first[0].prompt,'To begin, please introduce yourself.');
   assert.equal(first[0].itemId,'opic:intro#0');
   assert.ok(choices.has(plan.topics[0]));
   assert.equal(choices.has(plan.topics[2]),false);
   for(const delta of [-1,0,1]){
    const items=[...first,...speakingExam.opicSecond(plan,delta)];
    assert.ok(speakingExam.validateMock('opic',items,level+delta));
    assert.equal(items.length,level+delta<=2?12:15);
    assert.ok(items.every(q=>speakingExam.available(q.bankKey)));
    for(const n of [1,4,7]){
     const group=items.slice(n,n+3);
     assert.equal(new Set(group.map(q=>q.bankKey)).size,1);
     assert.deepEqual(group.map(q=>q.type),['Description','Routine','Past experience']);
    }
    assert.notEqual(items[7].bankKey,'opic:topic:weather:0');
    assert.equal(items[10].bankKey,items[11].bankKey);
    assert.match(items[10].prompt,/three or four questions/);
    assert.match(items[11].prompt,/option|solutions|alternatives/);
    if(items.length===15){
     assert.equal(items[12].bankKey,items[10].bankKey);
     assert.equal(items[12].type,'Related experience');
     assert.equal(items[13].bankKey.replace(':comparison:',':opinion:'),items[14].bankKey);
    }
    const broken=[...items];broken[8]=items[2];
    assert.ok(!speakingExam.validateMock('opic',broken,level+delta));
    assert.ok(!speakingExam.validateMock('opic',[{...first[0],prompt:'Describe your house.'},...items.slice(1)],level+delta));
   }
  }
 }finally{speakingExam.configure({});}
});

test('weak task trends require repeated observed issues across sessions',()=>{
 const sessions=[{items:[{type:'Description',categories:['grammar']},{type:'Description',categories:[]},{type:'Opinion',categories:['detail']}]},{items:[{type:'Description',categories:['detail']},{type:'Opinion',categories:[]}]}];
 const trends=speakingExam.weakTaskTrends(sessions);
 assert.equal(trends.length,1);assert.equal(trends[0].type,'Description');assert.equal(trends[0].issues,2);assert.equal(trends[0].assessed,3);
});
test('PDF save retries only transient failures and keeps the same caller payload',async()=>{
 const source=readFileSync(new URL('../frontend/js/study-source.js',import.meta.url),'utf8');
 const retry=vm.runInNewContext(source+';retryStudySave');
 const token={mutation_id:'same'},requests=[];let n=0;
 const response=await retry(async()=>{requests.push(token);if(++n<3)throw Error('network');return {ok:true}},()=>true,async()=>{});
 assert.ok(response.ok);assert.equal(requests.length,3);assert.ok(requests.every(x=>x===token));
 n=0;await assert.rejects(retry(async()=>{n++;throw Object.assign(Error('conflict'),{httpStatus:400})},()=>true,async()=>{}),/conflict/);assert.equal(n,1);
 let current=true;n=0;assert.equal(await retry(async()=>{n++;throw Error('network')},()=>current,async()=>{current=false}),null);assert.equal(n,1);
});

const autosave=vm.runInNewContext(readFileSync(new URL('../frontend/js/studio-autosave.js',import.meta.url),'utf8')+';StudioAutosave',{setTimeout,clearTimeout});
test('autosave serializes rapid edits and preserves a failed draft for retry',async()=>{
 let value='first', release, calls=[],fail=false;
 const runner=autosave.create({initial:'',snapshot:()=>value,write:async v=>{calls.push(v);if(fail)throw Error('network');if(v==='first')await new Promise(r=>release=r)}});
 const a=runner.flush();value='second';const b=runner.settle();release();
 assert.equal(await a,true);assert.equal(await b,true);assert.deepEqual(calls,['first','second']);
 value='third';fail=true;assert.equal(await runner.flush(),false);assert.equal(runner.dirty(),true);
 fail=false;assert.equal(await runner.settle(),true);assert.equal(runner.dirty(),false);runner.dispose();
});
const positions=vm.runInNewContext(readFileSync(new URL('../frontend/js/studio-reading-position.js',import.meta.url),'utf8')+';StudioReadingPosition',{});
test('reading position restores matching content only and records first boundary',async()=>{
 const text='First passage';const writes=[];let restored=-1;
 const source={kind:'material',id:'1',part:'text'};
 const p=positions.create({text,source,read:async()=>({offset:6,fingerprint:positions.fingerprint(text)}),write:async v=>writes.push(v),valid:()=>true,onRestore:v=>restored=v});
 await new Promise(setImmediate);assert.equal(restored,6);assert.equal(p.start(),6);
 p.update(0);await p.flush();assert.equal(writes[0].offset,0);
 const q=positions.create({text,source,read:async()=>({offset:5,fingerprint:'old'}),write:async v=>writes.push(v),valid:()=>true,onRestore:()=>assert.fail('stale content')});
 await new Promise(setImmediate);assert.equal(q.start(),0);q.update(0);await q.flush();assert.equal(writes.length,2);
});

test('shared PDF pruning preserves active and nearby pages and releases farthest first', () => {
  const source=readFileSync(new URL('../frontend/js/study-runtime.js',import.meta.url),'utf8');
  const prune=vm.runInNewContext(source.slice(source.indexOf('function pruneDistantPdfPages'))+'\n;pruneDistantPdfPages');
  const pane={clientHeight:500,getBoundingClientRect:()=>({top:0,bottom:500})};
  const pages=Array.from({length:10},(_,i)=>({i,getBoundingClientRect:()=>({top:i*700,bottom:i*700+650})}));
  const released=[];
  prune(pane,pages,pages[9],()=>true,node=>released.push(node.i),6);
  assert.deepEqual(released,[8,7,6,5]);
});

test('light homepage schedules calendar after paint and uses Korean midnight independently of host timezone',async()=>{
 const source=calendarSource;
 class FixedDate extends Date {constructor(...args){super(...(args.length?args:['2026-12-31T15:01:00Z']))}}
 const element=tag=>({tag,children:[],attrs:{},classList:{contains:()=>false,remove(){},add(){}},append(...children){this.children.push(...children)},replaceChildren(...children){this.children=children},setAttribute(k,v){this.attrs[k]=v}});
 const ids=Object.fromEntries(['homeCalendar','homeMonth','homePrev','homeNext','homeSlots','homeSlotHint','homeSlotTitle','studioSchedule','account'].map(id=>[id,element(id)]));
 ids.studioSchedule.textContent='{}';const frames=[],calls=[];
 vm.runInNewContext(source,{Date:FixedDate,window:{},location:{protocol:'https:',pathname:'/'},fetch:async url=>{calls.push(url);return {ok:true,json:async()=>({slots:[]})}},document:{body:{dataset:{lightHome:'',studioSessionRole:'guest'}},getElementById:id=>ids[id],createElement:element,createDocumentFragment:()=>element('fragment')},requestAnimationFrame:fn=>frames.push(fn),console});
 assert.equal(calls.length,0);frames.shift()();assert.equal(calls.length,0);frames.shift()();
 await new Promise(resolve=>setImmediate(resolve));
 assert.match(calls[0],/date=2027-01-01/);assert.equal(ids.homeMonth.textContent,'2027년 1월');
 assert.match(ids.homeSlotTitle.textContent,/1월 1일/);
});

test('Reader word navigation only continues an already playing session', () => {
 const code=readFileSync(new URL('../frontend/js/teacher-reader.js',import.meta.url),'utf8');
 const run=vm.runInNewContext(code.slice(code.indexOf(' function seekLoadedWord('),code.indexOf(' let skipControls='))+
 `\nfunction stop(){playingState='idle';calls.push('stop')}
 function go(){playingState='idle';calls.push('go')}
 ;({state,index,start,seekable,singleWord=true})=>{
   playingState=state;pageIndex=0;calls.length=0;player.seekText=()=>seekable;
   const restart=moveWordPosition(index,start,{singleWord});
   return {restart,state:playingState,calls:[...calls]};
 }`,{
  // Read/write the existing state just as the document Reader does.
  playingState:'idle',pageIndex:0,abRange:null,activeSpeechPlan:null,base:0,calls:[],
  player:{resume(){throw Error('selection must not resume audio')}},
  isStudyPlaybackActive:s=>['playing','paused'].includes(s),
  follow:{resume(){}},paintFollow(){},rememberReadingPosition(){},clearAB(){},
  setPosition(){},
 });
 for(const state of ['idle','paused','playing']){
   for(const index of [0,1]){
     for(const seekable of [false,true]){
       const result=run({state,index,start:6,seekable});
       assert.equal(result.restart,state==='playing'&&!(index===0&&seekable),JSON.stringify({state,index,seekable}));
     }
   }
 }
 assert.equal(run({state:'playing',index:0,start:6,seekable:true,singleWord:false}).restart,false);
});

test('Azure stop invalidates deferred consent, audio and ended callbacks; pause never auto-advances', async () => {
 const code=learningToolsSource();
 const requests=[],clips=[],plays=[],consents=[],states=[];
 let completed=0;
 class Audio {
  constructor(){this.duration=10;this.currentTime=0;this.paused=true;clips.push(this)}
  async play(){this.paused=false;plays.push(this)}
  pause(){this.paused=true}
  removeAttribute(){}
 }
 const context={
  document:{dispatchEvent(){}},Event,AbortController,URL,Audio,
  window:{},student:null,config:{},qaIdentity:()=> 'teacher',
  createPracticeSpeech:()=>({stop(){},get state(){return 'idle'}}),
  speechSlices:engine.speechSlices,naturalSpeechSlices:engine.naturalSpeechSlices,
  azureReadingConsent:()=>new Promise(resolve=>consents.push(resolve)),
  requestTimedAzureAudio:text=>new Promise(resolve=>requests.push({text,resolve})),
  requestAnimationFrame:()=>1,cancelAnimationFrame(){},
 };
 const create=vm.runInNewContext(code.slice(code.indexOf('const studyPlaybackRateMemory='),code.indexOf('function speechControlIcon('))+';createSelectableSpeech',context);
 const input=value=>({value,addEventListener(){}});
 const player=create({onState:s=>states.push(s),onWord(){},onComplete(){completed++}},input('azure:ava'),input('1'),input('80'),{textContent:''});
 const flush=async()=>{for(let i=0;i<10;i++)await Promise.resolve()};
 const data={blob:new Blob(['synthetic']),words:[{offset:0,time:0},{offset:6,time:3}]};
 // A consent resolution after Stop must never even request audio.
 let start=player.start('First stale consent');
 player.stop();consents.shift()(true);await start;
 assert.equal(requests.length,0);
 // A delayed response after Stop must never construct or start a clip.
 start=player.start('Second stale audio');consents.shift()(true);await start;
 assert.equal(requests.length,1);
 player.stop();requests.shift().resolve(data);await flush();
 assert.equal(clips.length,0);
 assert.equal(player.state,'idle');
 // One real start, then Pause: even a queued media end cannot auto-advance.
 start=player.start('Active page');consents.shift()(true);await start;
 requests.shift().resolve(data);await flush();
 assert.equal(plays.length,1);
 const ended=clips[0].onended;
 player.pause();ended();
 assert.equal(player.state,'paused');
 assert.equal(completed,0);
 assert.equal(plays.length,1);
 // Explicit resume may complete the finished page normally.
 player.resume();
 assert.equal(completed,1);
 assert.equal(player.state,'idle');
 start=player.start('New page');consents.shift()(true);await start;
 requests.shift().resolve(data);await flush();
 assert.equal(plays.length,2);
 const lateEnd=clips[1].onended;
 player.stop();lateEnd();
 assert.equal(completed,1);
 assert.equal(player.state,'idle');
 assert.equal(plays.length,2);
});

// Exercise the actual shared Reader controller without a browser, network, or
// paid voice provider. All five learning surfaces use this same controller.
function playbackFixture(options={},fixture={}){
 const code=learningToolsSource();
 const requests=[],clips=[],states=[],positions=[],plays=[],devices=[];
 class Audio{
  constructor(){this.duration=60;this.currentTime=0;this.paused=true;clips.push(this)}
  async play(){this.paused=false;plays.push(this)}
  pause(){this.paused=true}
  removeAttribute(){}
 }
 const browserWindow=Object.assign(new EventTarget(),{speechSynthesis:{}});
 const create=vm.runInNewContext(code.slice(code.indexOf('const studyPlaybackRateMemory='),code.indexOf('function speechControlIcon('))+';createSelectableSpeech',{
  document:new EventTarget(),Event,AbortController,URL,Audio,
  localStorage:{getItem:k=>fixture.storage?.get(k)??null,setItem:(k,v)=>{if(fixture.storageBlocked?.())throw Error('Storage blocked');fixture.storage?.set(k,v)}},
  sessionStorage:{getItem:k=>fixture.session?.get(k)??null,setItem:(k,v)=>fixture.session?.set(k,v),removeItem:k=>fixture.session?.delete(k)},
  student:null,config:{},qaIdentity:fixture.identity||(()=> 'teacher'),window:browserWindow,
  createPracticeSpeech:opts=>({start(t){devices.push(t);opts.onState('playing');opts.onWord(0)},stop(){},pause(){opts.onState('paused')},resume(){opts.onState('playing')}}),
  azureReadingConsent:async()=>true,speechSlices:engine.speechSlices,naturalSpeechSlices:engine.naturalSpeechSlices,
  requestTimedAzureAudio:(text,voice,signal)=>new Promise((resolve,reject)=>requests.push({text,voice,signal,resolve,reject})),
  requestAnimationFrame:()=>1,cancelAnimationFrame(){},
 });
 const input=value=>Object.assign(new EventTarget(),{value});
 const voice=input('azure:ava'),speed=input('1'),volume=input('80'),status={textContent:''};
 const player=create({...options,onState:s=>states.push(s),onWord:pos=>positions.push(pos)},voice,speed,volume,status);
 const flush=async()=>{for(let i=0;i<20;i++)await Promise.resolve()};
 const resolve=(request,words=[{offset:0,time:0},{offset:6,time:3}])=>request.resolve({blob:new Blob(['synthetic']),words});
 const change=(control,value)=>{control.value=value;control.dispatchEvent(new Event('change'))};
 return {player,voice,speed,status,requests,clips,states,positions,plays,devices,flush,resolve,change,create,input,browserWindow};
}

test('shared Reader preserves the source word on voice and speed changes and explicitly resumes after a network error',async()=>{
 const f=playbackFixture(),{player,requests,clips,states,positions,devices,voice,speed,flush,resolve,change}=f;
 change(voice,'azure:ava');assert.equal(requests.length,0);
 const start=player.start('Alpha Beta Gamma.');
 assert.equal(player.state,'loading');await start;assert.equal(requests.length,1);
 resolve(requests[0]);await flush();assert.equal(player.state,'playing');
 clips[0].currentTime=3;clips[0].ontimeupdate();assert.equal(player.position,6);
 change(speed,'1.5');assert.equal(clips[0].playbackRate,1.5);assert.equal(clips[0].currentTime,3);assert.equal(requests.length,1);
 change(voice,'azure:jenny');assert.equal(player.state,'loading');await flush();
 assert.deepEqual([requests[1].text,requests[1].voice],['Beta Gamma.','jenny']);assert.equal(player.position,6);
 resolve(requests[1],[{offset:0,time:0},{offset:5,time:3}]);await flush();
 assert.equal(player.state,'playing');assert.equal(positions.at(-1),6);
 clips[1].currentTime=3;clips[1].ontimeupdate();assert.equal(player.position,11);
 clips[1].onerror();assert.equal(player.state,'paused');assert.equal(player.position,11);
 assert.match(f.status.textContent,/읽던 곳/);assert.equal(requests.length,2);assert.deepEqual(devices,[]);
 player.resume();await flush();assert.equal(requests[2].text,'Gamma.');
 resolve(requests[2],[{offset:0,time:0}]);await flush();assert.equal(player.state,'playing');assert.equal(player.position,11);
 player.pause();change(voice,'azure:andrew');await flush();
 assert.equal(player.state,'paused');assert.equal(requests.length,3);assert.equal(player.position,11);
 player.resume();await flush();assert.equal(requests[3].text,'Gamma.');assert.equal(requests[3].voice,'andrew');
 player.stop();assert.equal(requests[3].signal.aborted,true);resolve(requests[3]);await flush();assert.equal(player.state,'idle');
 assert.ok(states.includes('loading'));assert.ok(states.includes('paused'));assert.ok(states.includes('playing'));
});

test('pause and stop abort foreground Azure requests and unused prefetched chunks without late audio',async()=>{
 const f=playbackFixture({prefetchAzure:true,nextPageText:()=> 'Next page.'}),{player,requests,clips,plays,flush,resolve}=f;
 await player.start('Alpha Beta Gamma.');assert.equal(player.state,'loading');
 player.pause();assert.equal(player.state,'paused');assert.equal(requests[0].signal.aborted,true);
 resolve(requests[0]);await flush();assert.equal(plays.length,0);
 player.resume();await flush();assert.equal(requests[1].text,'Alpha Beta Gamma.');
 resolve(requests[1]);await flush();assert.equal(plays.length,1);
 clips[0].ontimeupdate();assert.equal(requests[2].text,'Next page.');
 player.cancelPagePrefetch();assert.equal(requests[2].signal.aborted,true);
 player.stop();resolve(requests[2]);await flush();assert.equal(plays.length,1);
 const long='Alpha Beta Gamma. '.repeat(100);
 await player.start(long);resolve(requests[3]);await flush();
 clips[1].currentTime=50;clips[1].ontimeupdate();
 assert.ok(requests.length>=5);const speculative=requests.slice(4);
 player.pause();assert.ok(speculative.every(r=>r.signal.aborted));speculative.forEach(r=>resolve(r));await flush();
 assert.equal(player.state,'paused');assert.equal(plays.length,2);
 player.resume();await flush();assert.equal(plays.length,3);player.stop();
});

test('system media controls or a Bluetooth disconnect cannot restart Reader audio after an in-app pause or stop',async()=>{
 const f=playbackFixture(),{player,requests,clips,states,flush,resolve}=f;
 await player.start('Alpha Beta Gamma.');resolve(requests[0]);await flush();
 const clip=clips[0];let loads=0;clip.load=()=>loads++;
 // The play event of a requested start never pauses it.
 clip.onplay();assert.equal(clip.paused,false);assert.equal(player.state,'playing');
 clip.currentTime=3;clip.ontimeupdate();player.pause();assert.equal(clip.paused,true);
 const before=states.length;
 for(let i=0;i<2;i++){clip.paused=false;clip.onplay();assert.equal(clip.paused,true)}
 assert.equal(player.state,'paused');assert.equal(states.length,before);assert.equal(player.position,6);
 // The in-app play button still resumes the same clip at the same word.
 player.resume();clip.onplay();await flush();
 assert.equal(clip.paused,false);assert.equal(player.state,'playing');assert.equal(clip.currentTime,3);assert.equal(requests.length,1);
 // Stop unloads the audio so no system control can restart it.
 player.stop();assert.equal(loads,1);assert.equal(clip.onplay,null);assert.equal(clip.paused,true);
});

test('Reader speed stays at 1.2 across mounted surfaces, reloads and account switches',async()=>{
 const storage=new Map();let account='student:alice';
 const fixture={storage,identity:()=>account},f=playbackFixture({},fixture);
 const otherSpeed=f.input('1'),other=f.create({onState(){},onWord(){}},f.input('azure:ava'),otherSpeed,f.input('80'),{textContent:''});
 f.change(f.speed,'1.2');
 assert.equal(otherSpeed.value,'1.2');assert.equal(storage.get('blissful-reading-rate-v1:student:alice'),'1.2');
 await other.start('Second page.');f.resolve(f.requests.shift());await f.flush();
 assert.equal(f.clips.at(-1).playbackRate,1.2);
 other.pause();other.resume();await f.flush();assert.equal(f.clips.at(-1).playbackRate,1.2);
 other.stop();assert.equal(otherSpeed.value,'1.2');other.dispose();
 const reloaded=playbackFixture({},fixture);assert.equal(reloaded.speed.value,'1.2');
 account='student:bob';const bob=playbackFixture({},fixture);assert.equal(bob.speed.value,'1');
 bob.change(bob.speed,'1.5');assert.equal(storage.get('blissful-reading-rate-v1:student:alice'),'1.2');assert.equal(storage.get('blissful-reading-rate-v1:student:bob'),'1.5');
 account='student:alice';assert.equal(playbackFixture({},fixture).speed.value,'1.2');
});
test('a failed persistent storage write cannot reset a custom Reader speed on play or reopen',async()=>{
 const key='blissful-reading-rate-v1:teacher',storage=new Map([[key,'1']]),session=new Map();
 let blocked=true;
 const fixture={storage,session,storageBlocked:()=>blocked},f=playbackFixture({},fixture);
 const otherSpeed=f.input('1'),other=f.create({onState(){},onWord(){}},f.input('azure:ava'),otherSpeed,f.input('80'),{textContent:''});
 f.change(f.speed,'1.35');assert.equal(storage.get(key),'1');assert.equal(session.get(key),'1.35');
 assert.equal(otherSpeed.value,'1.35');await f.player.start('First page.');f.resolve(f.requests[0]);await f.flush();
 assert.equal(f.clips[0].playbackRate,1.35);f.player.stop();
 const reopened=playbackFixture({},fixture);assert.equal(reopened.speed.value,'1.35');
 // Once storage is writable again, an explicit change clears the fallback.
 blocked=false;reopened.change(reopened.speed,'1.2');assert.equal(storage.get(key),'1.2');assert.equal(session.has(key),false);
 assert.equal(playbackFixture({},fixture).speed.value,'1.2');other.dispose();
});
test('valid cross-tab speed changes synchronize without resetting on storage deletion',()=>{
 const key='blissful-reading-rate-v1:teacher',storage=new Map([[key,'1.2']]),f=playbackFixture({}, {storage});
 const changeStorage=(newValue)=>f.browserWindow.dispatchEvent(Object.assign(new Event('storage'),{key,newValue}));
 storage.delete(key);changeStorage(null);
 assert.equal(f.speed.value,'1.2');
 storage.set(key,'1.45');changeStorage('1.45');assert.equal(f.speed.value,'1.45');
 const later=f.input('1'),player=f.create({onState(){},onWord(){}},f.input('azure:ava'),later,f.input('80'),{textContent:''});
 assert.equal(later.value,'1.45');player.dispose();
});
test('an Azure network failure during initial loading preserves the selected voice and never automatically retries',async()=>{
 const f=playbackFixture(),{player,requests,voice,flush,resolve}=f;
 await player.start('Alpha Beta.');requests[0].reject(Error('Offline'));await flush();
 assert.equal(player.state,'paused');assert.equal(player.position,0);assert.equal(requests.length,1);assert.equal(voice.value,'azure:ava');
 player.resume();await flush();assert.equal(requests.length,2);assert.equal(requests[1].voice,'ava');assert.equal(requests[1].text,'Alpha Beta.');
 resolve(requests[1]);await flush();assert.equal(player.state,'playing');player.stop();
});

test('TTS transport forwards an explicit cancellation signal while retaining a timeout',async()=>{
 const code=learningToolsSource();
 let signal,body;
 const request=vm.runInNewContext(code.slice(code.indexOf('async function requestAzureSpeech('),code.indexOf('async function requestAzureAudio('))+';requestAzureSpeech',{
  AbortController,AbortSignal,fetch:async(url,options)=>{signal=options.signal;body=JSON.parse(options.body);return {ok:true}}
 });
 const controller=new AbortController();await request('Hello','ava',{wordTiming:true,signal:controller.signal});
 assert.equal(body.word_timing,true);assert.equal(signal.aborted,false);
 controller.abort();assert.equal(signal.aborted,true);
});


test('voice requests outlast a server restart but accept a final answer at once',async()=>{
 const code=learningToolsSource();
 const slice=code.slice(code.indexOf("const voiceUnavailable="),code.indexOf('async function requestAzureAudio('))+';requestAzureSpeech';
 const run=answers=>{
  const waits=[];let sent=0;
  const request=vm.runInNewContext(slice,{AbortController,AbortSignal,DOMException,
   setTimeout:(done,ms)=>{waits.push(ms);queueMicrotask(done);return 1},clearTimeout(){},
   fetch:async()=>{const next=answers[Math.min(sent++,answers.length-1)];if(next instanceof Error)throw next;return next}});
  return {request,waits,sent:()=>sent};
 };
 const gateway={ok:false,status:502,json:async()=>{throw Error('HTML')}},limit={ok:false,status:400,json:async()=>({error:'한도'})};
 const restart=run([gateway,new TypeError('Failed to fetch'),{ok:true}]);
 assert.equal((await restart.request('Hello','ava')).ok,true);assert.equal(restart.sent(),3);assert.deepEqual(restart.waits,[1500,3000]);
 const final=run([limit]);await assert.rejects(final.request('Hello','ava'),/한도/);assert.equal(final.sent(),1);
 const down=run([gateway]);await assert.rejects(down.request('Hello','ava'),/음성을 불러오지 못했어요/);assert.equal(down.sent(),5);
});

test('natural speech uses sentence boundaries, avoids orphan tails and retains exact offsets',()=>{
 const sentence='The preference shareholders receive a dividend. ';
 const text='Mr. Smith reads about shares. '+sentence.repeat(30)+'Final word.';
 const chunks=Array.from(engine.naturalSpeechSlices(text));
 assert.ok(chunks.length>1);
 for(const part of chunks){assert.ok(part.text.length<=1200);assert.equal(text.slice(part.start,part.start+part.text.length),part.text);assert.match(part.text,/[.!?]$/)}
 assert.ok(chunks.every(p=>p.text.split(/\s+/).length>2));
 const long='x '.repeat(603)+'end';
 const forced=Array.from(engine.naturalSpeechSlices(long));
 assert.ok(forced.every(p=>p.text.length<=1200&&p.text.split(/\s+/).length>2));
 assert.equal(forced.map(p=>p.text).join(' '),long.trim());
 const quick=engine.naturalSpeechSlices('A complete sentence. '+sentence.repeat(20),320);
 assert.match(quick[0].text,/\.$/);
 const unpunctuated=engine.naturalSpeechSlices('Word '.repeat(150),320);
 assert.ok(unpunctuated.length>1);assert.ok(unpunctuated[0].text.length<=320);
 assert.equal(Array.from(unpunctuated,p=>p.text).join(' '),'Word '.repeat(150).trim());
});
test('PDF visual wraps and split hyphens normalize while preserving paragraphs, labels and UTF-16 positions',()=>{
 const source='😀 The share-\nholders own\nshares.\n\nA new paragraph.\n(a) Another item.';
 const identity={text:source,sourceAt:n=>n,spokenAt:n=>n,reordered:false};
 const plan=study.normalizePdfSpeechPlan(identity);
 assert.equal(plan.text,'😀 The share-holders own shares.\n\nA new paragraph.\n(a) Another item.');
 for(const word of ['holders','own','shares.','new','Another']){
  const raw=source.indexOf(word),spoken=plan.text.indexOf(word);
  assert.equal(plan.sourceAt(spoken),raw);assert.equal(plan.spokenAt(raw),spoken);
 }
 const lines='One line\nAnother paragraph';
 const geometry=[{start:4,end:8,top:.1,bottom:.12},{start:9,end:16,top:.18,bottom:.20}];
 const para=study.normalizePdfSpeechPlan({text:lines,sourceAt:n=>n,spokenAt:n=>n,reordered:false},geometry);
 assert.equal(para.text,'One line\n\nAnother paragraph');
});
test('PDF page bridge joins only a bounded clear sentence continuation',()=>{
 const next='separately in the Balance Sheet. The next sentence remains.';
 const b=study.pdfPageSentenceBridge('The different kinds of shares are shown',next);
 assert.equal(b.prefix,'separately in the Balance Sheet.');
 assert.equal(next.slice(b.end),'The next sentence remains.');
 assert.equal(study.pdfPageSentenceBridge('A finished sentence.',next),null);
 assert.equal(study.pdfPageSentenceBridge('A fragment','A heading. Another sentence.'),null);
 assert.equal(study.pdfPageSentenceBridge('A fragment','(a) first item. Next item.'),null);
});
test('prefetched next-page audio is transferred once, without a duplicate request at page end',async()=>{
 let f,advanced=false;const page='Next page with a complete sentence.';
 f=playbackFixture({prefetchAzure:true,nextPageText:()=>advanced?null:page,onComplete:lease=>{advanced=true;return f.player.start(page,lease)}});
 await f.player.start('First page.');f.resolve(f.requests[0]);await f.flush();
 assert.equal(f.requests.length,2);assert.equal(f.requests[1].text,page);
 f.change(f.speed,'1.35');assert.equal(f.clips[0].playbackRate,1.35);
 f.resolve(f.requests[1]);await f.flush();
 f.clips[0].onended();await f.flush();
 assert.equal(f.requests.length,2);assert.equal(f.plays.length,2);
 assert.equal(f.player.state,'playing');assert.equal(f.clips[1].playbackRate,1.35);f.player.stop();
 assert.equal(f.speed.value,'1.35');
});

test('saved inline reading offset starts shared playback at the original source coordinates',async()=>{
 const {player,requests,positions,flush,resolve,clips,voice,change}=playbackFixture();
 await player.start('Alpha Beta Gamma.',null,{offset:6});
 assert.equal(requests[0].text,'Beta Gamma.');
 resolve(requests[0],[{offset:0,time:0},{offset:5,time:3}]);await flush();
 assert.equal(player.position,6);assert.equal(positions.at(-1),6);
 clips[0].currentTime=3;clips[0].ontimeupdate();assert.equal(player.position,11);
 change(voice,'azure:jenny');await flush();assert.equal(requests[1].text,'Gamma.');
 player.stop();assert.equal(requests[1].signal.aborted,true);
});

test('selected student preview serves only its snapshot and rejects writes', async () => {
 const boot={config:{},me:{student:{id:'synthetic-a',name:'Sample A'}},
   preview:{orders:[{id:'a-order'}],records:[{id:'a-booking'}],
     notes:[{id:'a-note'}],materials:[{id:'a-material',title:'Lesson A'}],
     garden:{points:3},overview:{progress:{journals:null}}}};
 const win={},document={getElementById:()=>({textContent:JSON.stringify(boot)}),addEventListener(){}};
 vm.runInNewContext(uiControls+'\n'+readFileSync(new URL('../frontend/js/student-preview-runtime.js',import.meta.url),'utf8'),
   {window:win,document,URLSearchParams,history:{},Intl,Date});
 const read=win.studioPreviewRequest;
 assert.equal(win.studioSelectedStudentPreview,true);
 assert.equal((await read('student/passes')).orders[0].id,'a-order');
 assert.equal((await read('student/history')).records[0].id,'a-booking');
 assert.equal((await read('studio/workspace')).items[0].id,'a-note');
 assert.equal((await read('studio/materials?q=Lesson')).items[0].id,'a-material');
 assert.equal((await read('studio/materials?id=a-material')).item.id,'a-material');
 assert.equal((await read('studio/materials?q=unrelated')).total,0);
 assert.equal((await read('student/diary')).items.length,0);
 assert.equal((await read('learning/overview')).progress.journals,null);
 assert.equal((await read('student/diary/topic')).topic,null);
 assert.equal((await read('diary/community')).items.length,0);
 assert.equal((await read('daily-beatitudes')).posts.length,0);
 for(const route of ['learning/search?q=Lesson','learning/vocab-review','learning/homework?note_id=a-note']){
   await assert.rejects(read(route),/미리보기/);
 }
 await assert.rejects(read('studio/materials?id=other-owner'));
 for(const route of ['student/diary','student/booking','student/passes','studio/workspace','studio/garden','studio/notification-center','learning/homework','learning/tasks','learning/vocab-review']){
   await assert.rejects(read(route,{action:'save'},'POST'),/미리보기/);
 }
});

test('synthetic student preview opens learning and exam states without external writes', async () => {
 const boot={config:{},me:{student:{id:'sample',name:'Sample'}}};
 const win={},document={getElementById:()=>({textContent:JSON.stringify(boot)}),addEventListener(){}};
 const context=vm.createContext({window:win,document,URLSearchParams,history:{},Intl,Date,TextEncoder});
 for(const key of ['shell','account','booking','learning','reader','speaking','community']){
  vm.runInContext(readFileSync(new URL('../frontend/js/preview-'+key+'.js',import.meta.url),'utf8'),context);
 }
 vm.runInContext(readFileSync(new URL('../frontend/js/student-preview-runtime.js',import.meta.url),'utf8'),context);
 vm.runInContext(uiControls,context);
 const read=win.studioPreviewRequest;
 const overview=await read('learning/overview');
 assert.equal(overview.journal_done,false);
 assert.equal(overview.progress_periods.week.lessons,1);
 const {day,journal_prompt:prompt}=overview;
 assert.equal(prompt.day,day);assert.equal(prompt.source,'teacher');
 assert.equal(prompt.topic,overview.topic);assert.equal(prompt.reflection.title,'A Letter of Joy');
 assert.deepEqual((await read('student/diary/topic?day='+day)).topic,prompt);
 assert.equal((await read('student/diary/topic?day=2000-01-01')).topic,null);
 const save=(id,free_topic,original)=>read('student/diary',{action:'save',day,entry_id:id,free_topic,original});
 const guided=day+'~guided',free=day+'~free';
 await save(guided,false,'A quiet minute.');await save(free,true,'My own story.');
 const entries=(await read('student/diary')).items.filter(row=>row.day===day);
 assert.equal(entries.length,2);assert.equal(entries[0].free_topic,true);assert.equal(entries[0].topic_title,'Free writing');
 assert.equal(entries[1].free_topic,false);assert.equal(entries[1].topic_title,prompt.topic);
 assert.ok(entries.every(item=>item.completed===false&&item.visibility==='private'));
 const draft=await read('learning/overview');
 assert.equal(draft.journal_status,'in_progress');assert.equal(draft.journal_draft_id,free);assert.equal(draft.recent_journal.id,free);
 const publish={action:'publish',day,entry_id:free};
 await assert.rejects(read('student/diary',{...publish,visibility:'public'}),/미리보기/);
 await read('student/diary',{...publish,visibility:'private'});
 assert.equal((await read('learning/overview')).journal_done,true);
 assert.equal((await read('student/diary')).items[1].completed,false);
 const feed=await read('diary/community');
 assert.ok(feed.items[0].corrected);assert.equal(feed.topic.topic,'If you wrote a letter about today, what feeling would come through?');
 assert.ok(!JSON.stringify(feed).includes('My own story.'));
 assert.ok((await read('daily-beatitudes')).posts[0].content);
 assert.equal((await read('learning/search?q=Quiet')).items[0].id,guided);
 assert.equal((await read('learning/search?q=look')).items[0].kind,'vocab');
 const review=await read('learning/vocab-review'),{id,stage}=review.items[0];
 assert.equal(review.due,1);
 assert.equal((await read('learning/vocab-review',{id,stage,remembered:true})).due,0);
 assert.equal((await read('learning/vocab-review?stage=1')).items[0].due,false);
 assert.equal((await read('learning/overview')).insights.vocab_due,0);
 const {note_id}=overview.homework;
 await read('learning/tasks',{action:'accept_homework',note_id});
 await read('learning/homework',{action:'save',text:'I am learning.',note_id});
 assert.equal((await read('learning/homework?note_id='+note_id)).text,'I am learning.');
 await read('learning/homework',{action:'complete',text:'I am learning.',note_id});
 assert.equal((await read('learning/overview')).homework.status,'completed');
 const survey=await read('studio/opic-survey');
 assert.equal(survey.account,'sample');
 assert.equal(survey.answers,null);
 assert.equal((await read('learning/mistakes')).items.length,1);
 await assert.rejects(read('admin/students',{action:'delete'},'POST'),/미리보기/);
 await assert.rejects(read('studio/opic-survey',{answers:[]},'POST'),/미리보기/);
});

test('Azure boundary delegates only the remaining backward seconds and original clip offset',async()=>{
 const boundary=[];const f=playbackFixture({onBackwardBoundary:(seconds,offset)=>{boundary.push([seconds,offset]);return true}});
 await f.player.start('Alpha Beta Gamma.',null,{offset:6});f.resolve(f.requests[0]);await f.flush();
 f.clips[0].currentTime=12;f.player.skip(-10);assert.equal(f.clips[0].currentTime,2);assert.equal(boundary.length,0);
 f.player.skip(-10);assert.deepEqual(boundary,[[-8,6]]);
 f.player.pause();f.clips[0].currentTime=4;f.player.skip(-10);assert.deepEqual(boundary.at(-1),[-6,6]);assert.equal(f.player.state,'paused');f.player.stop();
 const ordinary=playbackFixture();await ordinary.player.start('Alpha Beta Gamma.');ordinary.resolve(ordinary.requests[0]);await ordinary.flush();ordinary.clips[0].currentTime=3;ordinary.player.skip(-10);assert.equal(ordinary.clips[0].currentTime,0);ordinary.player.stop();
});

test('device backward boundary can delegate before the first utterance while paused',()=>{
 const boundary=[],queued=[];const player=engine.createPracticeSpeech({synth:{cancel(){},speak(u){queued.push(u)}},createUtterance:text=>({text}),configure:u=>{u.rate=1},onState(){},onError(){},onBackwardBoundary:seconds=>{boundary.push(seconds);return true}});
 player.start('Saved position.');player.pause();player.skip(-10);assert.deepEqual(boundary,[-10]);assert.equal(player.state,'paused');assert.equal(queued.length,1);player.stop();
});

test('member directory uses the Seoul date at a birthday boundary',()=>{
  const directory=readFileSync(new URL('../frontend/js/student-directory.js',import.meta.url),'utf8');
  const joined=directory.split('\n').find(line=>line.startsWith('function studentJoinedDate('));
  const age=directory.slice(directory.indexOf('function studentBirthAge(')).split('\nfunction ')[0];
  class FixedDate extends Date { constructor(...args){super(...(args.length?args:['2026-12-31T15:01:00Z']))} }
  const api=vm.runInNewContext(studioDates+joined+'\n'+age+'\n({studentBirthAge,studentJoinedDate})',{Date:FixedDate});
  const ms=Date.parse('2026-12-31T15:01:00Z');
  assert.equal(api.studentJoinedDate(ms),'2027-01-01');
  assert.equal(api.studentJoinedDate(ms/1000),'2027-01-01');
  assert.equal(api.studentBirthAge('2000-01-01'),'2000-01-01 (27세)');
  assert.equal(api.studentBirthAge('2000-01-02'),'2000-01-02 (26세)');
  assert.equal(api.studentBirthAge('2001-02-29'),'—');
});

test('pass expiry and receipts use the same Seoul minute for seconds and milliseconds', () => {
  const read=name=>readFileSync(new URL('../frontend/js/'+name+'.js',import.meta.url),'utf8');
  const booking=read('booking-and-account'),learning=learningToolsSource(),receipts=read('booking-receipts');
  const code=studioDates+booking.slice(booking.indexOf('const expiryMillis='),booking.indexOf('function allOrders('))
    +learning.slice(learning.indexOf('const progressExpiryLabel='),learning.indexOf('function renderProgressPasses('))
    +receipts.slice(receipts.indexOf('function receiptOrderDate('),receipts.indexOf('function receiptDisplayNumber('));
  const {expiryLabel,progressExpiryLabel,receiptOrderDate,studentDateLabel,seoulTimestamp}=vm.runInNewContext(
    code+'\n({expiryLabel,progressExpiryLabel,receiptOrderDate,studentDateLabel,seoulTimestamp})');
  const ms=Date.parse('2026-12-31T15:04:00Z');
  for(const t of [ms,ms/1000,String(ms/1000)]){
    assert.equal(expiryLabel({expires_at:t}),'2027년 1월 1일 00:04');
    assert.equal(progressExpiryLabel({expires_at:t}),'유효기간: 2027년 1월 1일 00:04');
    assert.equal(receiptOrderDate({created:t}),'2027년 01월 01일 00:04');
  }
  assert.equal(expiryLabel({expires_at:null,validity_weeks:6}),'첫 수업일부터 6주 (미개시)');
  assert.equal(progressExpiryLabel({expires_at:null}),'유효기간 정보 없음');
  assert.equal(receiptOrderDate({created:0}),'기록 없음');
  assert.equal(receiptOrderDate({created:'unknown'}),'기록 없음');
  assert.match(studentDateLabel('2027-01-01'),/1월 1일/);
  assert.equal(seoulTimestamp(ms/1000),new Date(ms).toLocaleString('ko-KR',{timeZone:'Asia/Seoul'}));
});

test('Seoul day and board month change together at Korean midnight', () => {
  const board=readFileSync(new URL('../frontend/js/boards-and-checkout.js',import.meta.url),'utf8');
  const month=board.split('\n').find(line=>line.startsWith('function boardMonthKey('));
  const {seoulDayKey,boardMonthKey}=vm.runInNewContext(studioDates+month+'\n({seoulDayKey,boardMonthKey})');
  for(const [utc,key] of [['2026-12-31T14:59:59Z','2026-12-31'],['2026-12-31T15:00:00Z','2027-01-01'],['2028-02-28T15:00:00Z','2028-02-29']]){
    const ms=Date.parse(utc);
    assert.equal(seoulDayKey(ms),key);
    assert.equal(boardMonthKey(ms/1000),key.slice(0,7));
  }
  assert.equal(boardMonthKey('bad-date'),'');
});

test('Studio month filters keep the selected calendar key in Korean and English',()=>{
  const board=readFileSync(new URL('../frontend/js/boards-and-checkout.js',import.meta.url),'utf8');
  const sync=board.slice(board.indexOf('function boardMonthKey('),board.indexOf('function syncBoardMonths('));
  const {syncMonthOptions,studioMonthLabel}=vm.runInNewContext(studioDates+sync+'\n({syncMonthOptions,studioMonthLabel})',
    {Option:function(text,value){Object.assign(this,{text,value})}});
  const select={value:'2026-12',replaceChildren(first){this.options=[first]},add(option){this.options.push(option)}};
  const midnight=Date.parse('2026-12-31T15:00:00Z')/1000;
  syncMonthOptions(select,[midnight-1,midnight,midnight+1].map(created=>({created})));
  assert.deepEqual(select.options.map(o=>o.value),['all','2027-01','2026-12']);
  assert.deepEqual(select.options.slice(1).map(o=>o.text),['2027년 1월','2026년 12월']);
  assert.equal(select.value,'2026-12');
  assert.equal(studioMonthLabel('2027-01'),'2027년 1월');
  assert.equal(studioMonthLabel('2026-12'),'2026년 12월');
  assert.equal(studioMonthLabel('2026-13'),'Invalid Date');
});

test('notifications share the pass and receipt clock but retain their own year and accessibility labels',()=>{
  const messages=readFileSync(new URL('../frontend/js/site-notifications.js',import.meta.url),'utf8');
  const notice=messages.slice(messages.indexOf('function siteNoticeTime('),messages.indexOf('function paintSiteNotices('));
  const {siteNoticeTime,seoulDateTimeLabel}=vm.runInNewContext(studioDates+notice+'\n({siteNoticeTime,seoulDateTimeLabel})',
    {make:()=>({}),today:()=>'2027-01-01'});
  const midnight=Date.parse('2026-12-31T15:00:00Z');
  const current=siteNoticeTime(midnight/1000);
  assert.equal(current.dateTime,new Date(midnight).toISOString());
  assert.equal(current.title,'2027.01.01 00:00');
  assert.equal(current.textContent,'01.01 00:00');
  assert.equal(siteNoticeTime(midnight/1000-1).textContent,'2026.12.31 23:59');
  assert.equal(siteNoticeTime('invalid').dateTime,undefined);
  assert.equal(seoulDateTimeLabel(midnight,{padded:true}),'2027년 01월 01일 00:00');
});

test('journal feedback marks only edited words, letters and punctuation at UTF-16 offsets',()=>{
 const code=readFileSync(new URL('../frontend/js/journal-tools.js',import.meta.url),'utf8');
 const diff=vm.runInNewContext(code+'\n;journalDiff');
 for(const [before,after,red,green] of [
  ['hello i am fine thank you','Hello, I am fine, thank you.',['h','i'],['H',',','I',',','.']],
  ['🌿 I has a book.','🌿 I have a book.',['has'],['have']],
  ['It was a goood day!','It was a good day!',['o'],[]],
  ['We saw two cats','We saw two cats.',[],['.']],
  ['We saw two cat.','We saw two cats.',[],['s']],
  ['I read a book.','I read a good book.',[],['good']],
  ['I really really like it.','I really like it.',['really'],[]],
  ['I dont know.','I don’t know.',[],['’']],
  ['I went home.\nIt was quiet.','I went home.\nIt was quiet.',[],[]]
 ]){
  const {removed,added}=diff(before,after);
  assert.deepEqual(Array.from(removed,r=>before.slice(r.start,r.end)),red,before);
  assert.deepEqual(Array.from(added,r=>after.slice(r.start,r.end)),green,after);
 }
});

test('each correction can be accepted and taken back on its own',()=>{
 const code=readFileSync(new URL('../frontend/js/journal-tools.js',import.meta.url),'utf8');
 const {list,states,splice}=vm.runInNewContext(code+'\n;({list:journalCorrections,states:journalCorrectionStates,splice:journalSplice})');
 for(const [before,after,shown] of [
  ['I want to improve in my work. A lot nore prosuctjve year.','I want to improve my work. A much more productive year.',['in→','lot→much','nore→more','prosuctjve→productive']],
  ['from having xonsistwnt routine.','from having a consistent routine.',['xonsistwnt→a consistent']],
  ['hello i am fine thank you','Hello, I am fine, thank you.',['hello→Hello,','i→I','→,','→.']],
  ['go home','I go home',['→I']],
  ['We saw the the','We saw the.',null]
 ]){
  const items=list(before,after);
  if(shown)assert.deepEqual(Array.from(items,x=>x.before+'→'+x.after),shown,before);
  let text=before;
  items.forEach((_,i)=>{
   const one=splice(before,states(items,before,after)[i].edit),state=states(items,one,after);
   assert.equal(state[i].accepted,true,one);
   text=splice(text,states(items,text,after)[i].edit);
  });
  assert.equal(text,after);
  assert.ok(states(items,text,after).every(x=>x.accepted));
  items.forEach((_,i)=>{text=splice(text,states(items,text,after)[i].edit)});
  assert.equal(text,before);
 }
 const items=list('I has a book.','I have a book.'),now='A line I wrote later. I has a book. And one more.';
 assert.equal(splice(now,states(items,now,'I have a book.')[0].edit),'A line I wrote later. I have a book. And one more.');
});

test('applying a correction changes only the corrected characters and keeps line breaks',()=>{
 const code=readFileSync(new URL('../frontend/js/journal-tools.js',import.meta.url),'utf8');
 const edits=vm.runInNewContext(code+'\n;journalTextEdits');
 const apply=(before,after)=>Array.from(edits(before,after)).reverse()
  .reduce((text,e)=>text.slice(0,e.start)+e.text+text.slice(e.end),before);
 for(const [before,after,expected=after] of [
  ['part of thd nature','part of the nature'],
  ['I want to improve in my consistency.','I want to improve my consistency.'],
  ['from having xonsistwnt routine.\nI hope','from having a consistent routine.\nI hope'],
  ['a lot nore prosuctjve year nex tyear','a much more productive year next year'],
  ['hello i am fine thank you','Hello, I am fine, thank you.'],
  ['🌿 I has a book.','🌿 I have a book.'],
  ['One.\n\nTwo has.','One.\nTwo have.','One.\n\nTwo have.'],
  ['One.\nTwo.','One. Two.','One.\nTwo.'],
  ['One. Two.','One.\nTwo.'],
  ['Bad ending\nword start','Good\nbeginning start'],
  ['I went home.\n','I went home.','I went home.\n'],
  ['Same text.','Same text.']
 ])assert.equal(apply(before,after),expected,before);
 assert.deepEqual(Array.from(edits('part of thd nature','part of the nature'),e=>({...e})),[{start:10,end:11,text:'e'}]);
});

test('a draft queue serializes revisions and drains the newest pending note only',async()=>{
 let draft='A',release,version=0,active=0;
 const seen=[];
 const q=autosave.createQueue({pending:()=>draft!==null,drain:true,async write(){
  assert.equal(++active,1);
  const value=draft;draft=null;seen.push([version,value]);
  if(!version)await new Promise(resolve=>release=resolve);
  ++version;--active;
 }});
 const first=q.flush();
 draft='B';q.schedule();draft='C';q.schedule();
 const leaving=q.settle();
 assert.equal(q.flight,first);
 release();
 assert.equal(await leaving,true);
 assert.deepEqual(seen,[[0,'A'],[1,'C']]);
 assert.equal(q.flight,null);
});

test('a failed note remains available for retry and cancelled editors do not write',async()=>{
 let dirty=true,valid=true,calls=0;
 const q=autosave.createQueue({delay:1,valid:()=>valid,pending:()=>dirty,async write(){
  if(++calls===1)throw Error('offline');
  dirty=false;
 }});
 await assert.rejects(q.settle(),/offline/);
 assert.equal(q.flight,null);
 assert.equal(dirty,true);
 await q.settle();
 dirty=true;q.schedule();q.cancel();
 await new Promise(resolve=>setTimeout(resolve,10));
 valid=false;
 assert.equal(await q.flush(),false);
 assert.equal(calls,2);
});

test('an edit reverting to the initial value while saving is not lost on leave',async()=>{
 let value='edited',release;
 const seen=[];
 const editor=autosave.create({initial:'original',snapshot:()=>value,async write(text){
  seen.push(text);
  if(seen.length===1)await new Promise(resolve=>release=resolve);
 }});
 const first=editor.flush();
 value='original';editor.schedule();
 const leaving=editor.settle();release();
 await first;assert.equal(await leaving,true);
 assert.deepEqual(seen,['edited','original']);editor.dispose();
});

test('friend and lesson conversation times use shared Seoul formatting',()=>{
 const source=readFileSync(new URL('../frontend/js/studio-dates.js',import.meta.url),'utf8');
 const {seoulConversationDay,seoulConversationTime}=vm.runInNewContext(
  source+'\n;({seoulConversationDay,seoulConversationTime})');
 const ms=Date.parse('2026-12-31T15:01:00Z');
 assert.equal(seoulConversationTime(ms/1000),seoulConversationTime(ms));
 assert.match(seoulConversationDay(ms),/2027년 1월 1일/);
 assert.match(seoulConversationTime(ms,true),/1월 1일/);
 assert.equal(seoulConversationTime('invalid'),'');
});

test('bookings, profile and lesson notes agree at a Seoul end-time boundary',()=>{
 const now=Date.parse('2026-12-21T01:00:00Z');
 class Clock extends Date{static now(){return now}}
 const bookings=readFileSync(new URL('../frontend/js/booking-and-account.js',import.meta.url),'utf8');
 const policies=['canCancel','canChange','canChangeSameDay','canChangeAnyDay','canChangeTo'].map(name=>bookings.split('\n').find(line=>line.startsWith('function '+name+'(')));
 const reserved=bookings.slice(bookings.indexOf('function hasReservedPassLesson('),bookings.indexOf('function openPassExpiry('));
 const lesson=vm.runInNewContext([studioDates,...policies,reserved,
  '({isUpcomingLesson,isCompletedLesson,compareLessonStart,latestLessonFirst,seoulLessonMillis,canCancel,canChange,canChangeTo,occupiesCalendarSlot,hasReservedPassLesson})'
 ].join('\n'),{Date:Clock,studioSupport:{policy:JSON.parse(readFileSync(new URL('../frontend/shared/booking-policy.json',import.meta.url)))}});
 const order={id:'test',student_id:'alice'};
 const row={date:'2026-12-21',start:'09:10',end:'10:00',pass_order:order.id,student_id:order.student_id};
 assert.equal(lesson.seoulLessonMillis(row.date,row.end),now);
 for(const status of ['paid','demo','processing','review','pending','cancelled','no_show','blocked','failed']){
  const ended={...row,status},open={...ended,end:'10:01'};
  assert.equal(lesson.isUpcomingLesson(ended),false);
  assert.equal(lesson.isCompletedLesson(ended),['paid','demo'].includes(status));
  assert.equal(lesson.isUpcomingLesson(open),['paid','demo','processing','review','pending'].includes(status));
  assert.equal(lesson.isCompletedLesson(open),false);
  assert.equal(lesson.occupiesCalendarSlot(open),['paid','demo','processing','review','pending','blocked'].includes(status));
  assert.equal(lesson.hasReservedPassLesson([ended],order),false);
  assert.equal(lesson.hasReservedPassLesson([open],order),['paid','demo','processing','review','pending'].includes(status));
 }
 const shared={...row,end:'10:01',status:'paid',pass_order:'other',pass_allocations:[['other',0.5],['test',0.5]]};
 assert.equal(lesson.hasReservedPassLesson([shared],order,now+59999),true);
 assert.equal(lesson.hasReservedPassLesson([shared],order,now+60000),false);
 assert.equal(lesson.hasReservedPassLesson([shared],{...order,student_id:'bob'}),false);
 assert.equal(lesson.hasReservedPassLesson([{...shared,pass_allocations:[['other',1]]}],order),false);
 const paid={...row,status:'paid',date:'2026-12-23',start:'10:00'};
 assert.equal(lesson.canChange(paid),true);
 assert.equal(lesson.canChange({...paid,start:'09:59'}),false);
 const sameDay={...paid,date:row.date,start:'15:00'};
 assert.equal(lesson.canChange(sameDay),false);
 assert.equal(lesson.canChangeTo(sameDay,row.date),false);
 // A teacher request can be accepted only before the lesson date.
 assert.equal(lesson.canChangeTo({...sameDay,change_requested:true},'2026-12-29'),false);
 assert.equal(lesson.canChangeTo({...sameDay,date:'2026-12-22',change_requested:true},'2026-12-29'),true);
 assert.equal(lesson.canChangeTo({...sameDay,start:'09:59',change_requested:true},'2026-12-29'),false);
 assert.equal(lesson.canChangeTo(sameDay,'2026-12-22'),false);
 assert.equal(lesson.canChangeTo({...sameDay,start:'14:59'},row.date),false);
 assert.equal(lesson.canChangeTo(paid,'2026-12-30'),true);
 const moved={...paid,late_change:true};
 assert.equal(lesson.canChange(moved),false);
 assert.equal(lesson.canChangeTo(moved,'2026-12-30'),false);
 assert.equal(lesson.canChangeTo(moved,moved.date),true);
 assert.equal(lesson.canCancel({...paid,date:row.date}),false);
 assert.equal(lesson.canCancel({...paid,pass_order:null}),false);
 assert.equal(lesson.canCancel({...paid,status:'pending'}),false);
 const later={...paid,start:'10:30'};
 assert.deepEqual([paid,later,row].sort(lesson.compareLessonStart),[row,paid,later]);
 assert.deepEqual([paid,row,later].sort(lesson.latestLessonFirst),[later,paid,row]);
});

test('a stopped scrap lesson follows its picture into a new order',()=>{
 const script=readFileSync(new URL('../frontend/js/scrap-lesson.js',import.meta.url),'utf8');
 const place=vm.runInNewContext(script+'\nscrapLessonPlace',{});
 const cut=(id,word)=>({id,text:word,words:[{expression:word,meaning:'뜻'}]}),a=cut('a','one'),b=cut('b','two'),c=cut('c','three');
 const at=(slides,lesson)=>place({slides,lesson:{total:6,done:false,missed:[],...lesson}}).step;
 assert.equal(at([a,b,c],{step:1,at:'b'}),1);
 assert.equal(at([c,a,b],{step:1,at:'b'}),2);
 assert.equal(at([c,a,b],{step:4,at:'two'}),5);
 assert.equal(at([a,b,c],{step:1,at:'gone'}),0);
 // A place saved before this keeps its number.
 assert.equal(at([c,a,b],{step:1}),1);
});

test('board and daily editors recheck publishing rights after reading media',async()=>{
 const script=readFileSync(new URL('../frontend/js/post-media-actions.js',import.meta.url),'utf8');
 const source=script.slice(script.indexOf('async function collectPostMedia('),script.indexOf('async function collectRegularVideo('));
 let access=true;
 const collect=vm.runInNewContext(source+'\ncollectPostMedia',{
  richValue:f=>f.markup,attachmentField:input=>({collect:async()=>({attachment_files:[input]})}),
  collectPostSlides:async(f,post)=>{post.slides=f.slides},
  collectPostMusic:(f,post)=>{post.music=f.music},
  collectRegularVideo:async(f,post)=>{post.post_video=f.video;access=f.allowed},
  canManagePosts:()=>access,
 });
 for(const allowed of [false,true]){
  const draft={attachment:'browser file'};
  assert.equal(await collect({markup:'text',elements:{attachment:'a'},slides:['s'],music:null,video:'v',allowed},draft),allowed);
  assert.deepEqual(draft,{rich:'text',attachment_files:['a'],slides:['s'],music:null,post_video:'v'});
 }
});

test('image-only upload controls offer the native photo picker without forcing a camera',()=>{
  const source=path=>readFileSync(new URL('../'+path,import.meta.url),'utf8');
  for(const path of ['frontend/pages/student-profile.html','frontend/pages/teacher-profile.html']){
    const inputs=source(path).match(/<input[^>]*type="file"[^>]*>/g)||[];
    const photos=inputs.filter(input=>input.includes('accept="image/*"'));
    assert.equal(photos.length,1,path);
    assert.doesNotMatch(photos[0],/\bcapture\b/);
  }
  for(const [path,count] of [['frontend/js/journal-editor.js',2],['frontend/js/rich-text.js',1]]){
    const js=source(path);
    assert.equal((js.match(/StudioPhoto\.createInput\(/g)||[]).length,count,path);
    assert.doesNotMatch(js,/file\.(?:accept|capture|setAttribute\(['"]capture)/);
  }
  const browser=source('frontend/js/studio-browser.js');
  assert.equal((browser.match(/input\.accept='image\/\*'/g)||[]).length,1);
  assert.doesNotMatch(browser,/input\.(?:capture|setAttribute\(['"]capture)/);
  assert.match(source('frontend/pages/teacher-reader.html'),/type="file" accept="\.pdf,\.docx,\.txt"/);
});

test('shared photo policies keep native selection, separate limits and cleanup',async()=>{
  const browser=readFileSync(new URL('../frontend/js/studio-browser.js',import.meta.url),'utf8');
  const revoked=[];let decodable=true,readable=true;
  class ImageStub{
    naturalWidth=800;naturalHeight=600;
    async decode(){if(!decodable)throw Error('invalid image')}
  }
  class ReaderStub{
    readAsDataURL(file){if(!readable){this.onerror();return}this.result='data:'+file.type+';base64,AA==';this.onload()}
  }
  const photos=vm.runInNewContext(browser+';StudioPhoto',{
    navigator:{userAgent:'Mozilla/5.0 (iPhone)'},document:{createElement:tag=>({tag})},Image:ImageStub,FileReader:ReaderStub,
    URL:{createObjectURL:()=> 'blob:example',revokeObjectURL:url=>revoked.push(url)}
  });
  const single=photos.createInput(),multi=photos.createInput({multiple:true});
  assert.equal(single.accept,'image/*');assert.equal(single.multiple,false);assert.equal(multi.multiple,true);
  assert.ok(single.hidden);assert.equal(single.capture,undefined);
  const jpeg={type:'image/jpeg',size:3*1024*1024+1};
  assert.equal(photos.error({...jpeg,size:3*1024*1024},'legacy'),'');
  assert.equal(photos.error(jpeg,'avatar'),'');assert.equal(photos.error(jpeg,'journal'),'');
  assert.match(photos.error(jpeg,'legacy'),/3MB/);assert.match(photos.error(jpeg,'rich'),/650 KB/);
  const gif={type:'image/gif',size:10};
  assert.equal(photos.error(gif,'rich'),'');assert.notEqual(photos.error(gif,'journal'),'');
  assert.match(photos.error({type:'image/heic',size:10},'avatar'),/JPG/);
  assert.equal(photos.error({type:'image/png',size:15*1024*1024},'journal'),'');
  assert.match(photos.error({type:'image/png',size:15*1024*1024+1},'journal'),/15MB/);
  single.files=[jpeg];single.value='selected.jpg';
  assert.equal(photos.takeFiles(single)[0],jpeg);assert.equal(single.value,'');
  assert.equal(await photos.read(gif,'rich'),'data:image/gif;base64,AA==');
  await assert.rejects(photos.read(gif,'legacy'),/JPG/);
  readable=false;await assert.rejects(photos.read(gif,'rich'),/읽지 못했어요/);
  assert.equal(await photos.withImage(jpeg,'journal',img=>img.naturalWidth),800);
  decodable=false;await assert.rejects(photos.withImage(jpeg,'journal',()=>null),/열 수 없어요/);
  assert.deepEqual(revoked,['blob:example','blob:example']);
});

test('a study word is found in its sentence in whatever form the story uses',()=>{
 const source=readFileSync(new URL('../frontend/js/scrap-lesson.js',import.meta.url),'utf8').split('// One question on screen')[0];
 const {scrapWordSpot,scrapQuestions}=vm.runInNewContext(source+'\n;({scrapWordSpot,scrapQuestions})',{localStorage:{}});
 const found=(text,word)=>{const spot=scrapWordSpot(text,word);return spot&&text.slice(spot.start,spot.end)};
 for(const [text,word,wanted] of [
  ['Kevin follows the rule.','follow the rule','follows the rule'],['The law is on his side.','on one’s side','on his side'],
  ['He won’t let her go.','let ~ go','let her go'],['Then he’s fired.','be fired','’s fired'],['His hands are shaking.','shake','shaking'],
  ['The man has grabbed another woman.','grab','grabbed'],['He takes the company to court.','take ~ to court','takes the company to court'],
  ['She carries a bag.','carry','carries'],['They hid behind a plant.','hide','hid'],['He can’t afford a decent lunch.','can\'t afford','can’t afford'],
  ['The firemen came.','fire',null],['He is a good driver.','drive',null],['(quiet)','a.b(','' ],['A C++ book','c++','C++'],
 ])assert.equal(found(text,word)??null,wanted||null,text+' / '+word);
 // The sentence is completed with its own form, the notebook keeps the dictionary form, and a word without a sentence comes last.
 const cut={text:'Kevin follows the rule.\nHe sits there.',meaning:'케빈은 규칙을 지켜요.',words:[{expression:'sneeze',meaning:'재채기하다'},{expression:'follow the rule',meaning:'규칙을 지키다'}]};
 const [first,last]=scrapQuestions([cut],[],'hard');
 assert.deepEqual([first.before,first.word.expression,first.after,first.word.base],['Kevin ','follows the rule','.','follow the rule']);
 assert.deepEqual([last.word.expression,last.sentence],['sneeze','']);
});

// Exercise the Reader's real controller without a physical microphone or a
// Playwright download. The populated browser regression checks the CSS/DOM.
test('Reader Shadowing retains takes, coalesces assessment, supports retry, and cleans up on close',async()=>{
 const js=readFileSync(new URL('../frontend/js/passage-practice.js',import.meta.url),'utf8');
 const controller=js.slice(js.indexOf('function openReaderShadowing('));
 const speech=readFileSync(new URL('../frontend/js/study-speech.js',import.meta.url),'utf8'),transportSource=speech.slice(speech.indexOf('function createStudyTransport('));
 class Element {
  constructor(tag,cls='',text=''){this.tag=tag;this.className=cls;this.textContent=text;this.children=[];this.attrs={};this.dataset={};this.events={};this.hidden=false;this.paused=true;this.isConnected=true;this.value='';this.ended=false;this.reveals=0;}
  append(...children){for(const c of children){this.children.push(c);if(this.tag==='select'&&!this.value)this.value=c.value}}
  prepend(...children){this.children.unshift(...children)}
  replaceChildren(...children){this.children=[];this.append(...children)}
  setAttribute(k,v){this.attrs[k]=v}
  getAttribute(k){return this.attrs[k]}
  removeAttribute(k){delete this.attrs[k];if(k==='src')this.src=''}
  addEventListener(k,fn){(this.events[k]??=[]).push(fn)}
  emit(k){for(const fn of this.events[k]||[])fn({target:this})}
  querySelectorAll(tag){return this.children.flatMap(c=>c instanceof Element?[...(c.tag===tag?[c]:[]),...c.querySelectorAll(tag)]:[])}
  pause(){if(!this.paused){this.paused=true;this.emit('pause')}}
  async play(){this.paused=false;this.emit('play')}
  load(){this.ended=false}
  scrollIntoView(){this.reveals++}
 }
 const make=(tag,cls,text)=>new Element(tag,cls,text),button=(text,cls,fn)=>Object.assign(make('button',cls,text),{onclick:fn});
 let owner='student:a',control,recorder,player,voiceReleases=0,markClears=0,requestCount=0,rejectAnalysis=true,permission=true,lastProgress,closed=0;
 const heard=[],feedbackCalls=[],credits=[],pendingResolvers=[],offeredDocks=[],docked=[],undocked=[];
 const winEvents=new Map(),docEvents=new Map(),eventTarget=events=>({addEventListener:(k,f)=>events.set(k,f),removeEventListener:(k,f)=>{if(events.get(k)===f)events.delete(k)}});
 const document={hidden:false,...eventTarget(docEvents)};let nextGrant=null;
 const context={
  qaIdentity:()=>owner,make,button,Blob,URL,matchMedia:()=>({matches:false,addEventListener(){},removeEventListener(){}}),
  window:{studioSampleSession:true,...eventTarget(winEvents)},document,navigator:{},confirm:()=>true,
  activateInlineStudy:()=>true,registerInlineStudy:(_,c)=>{control=c},
  offerStudyDock:d=>offeredDocks.push(d),dockReader:d=>docked.push(d),undockReader:d=>undocked.push(d),
  shadowSegmentNavigation:()=>Object.assign(make('div','shadow-segment-navigation'),{value:'0',disabled:false}),
  createStudyAudioSettings:()=>({speed:Object.assign(make('select'),{value:'1'}),volume:Object.assign(make('input'),{value:'80'}),voice:make('select')}),
  bindStudyVoiceOptions:()=>()=>voiceReleases++,speechControlIcon:(_,label,fn)=>button(label,'speech-control-icon',fn),
  paintSpeechPlaybackButton(){},toggleSpeechPlayback(){},paintRecordButton:(b,recording,again)=>{b.textContent=recording?'녹음 종료':again?'다시 녹음':'녹음';b.setAttribute('aria-label',b.textContent)},
  createStudyRecorder:(_,options)=>recorder={state:'inactive',async start(valid,prepare,finish){if(nextGrant){const grant=nextGrant;nextGrant=null;await grant}if(!valid())return false;prepare();this.state='recording';this.finish=finish;return true},stop(){this.state='inactive';this.finish(new Blob(['synthetic'.repeat(30)],{type:'audio/webm'}),2300)},dispose(){this.state='inactive'},options},
  createSelectableSpeech:opts=>player={state:'idle',start(text){heard.push(text);this.state='playing';opts.onState(this.state)},stop(){this.state='idle';opts.onState(this.state)},prepare(){},dispose(){this.stop()},complete(){this.stop();opts.onComplete()}},
  diarySeekControl:()=>({bind(){},update(){}}),visibleSpeechHighlighter:()=>({show(){},clear(){}}),markShadowSource:()=>({}),clearMarkedShadow(){},
  gardenCredit:(...args)=>credits.push(args),inlineAssessment:async()=>({enabled:true}),confirmPronunciationTransfer:async()=>permission,
  recordingWav:async()=> 'fixture',learningApi:async()=>{requestCount++;if(rejectAnalysis)throw Error('offline');return new Promise(resolve=>pendingResolvers.push(resolve))},
  renderPronunciationFeedback:(_,d)=>feedbackCalls.push(d),studyFollowPlayback(){},console
 };
 const open=vm.runInNewContext(transportSource+controller+';openReaderShadowing',context),session={attempts:[],positions:new Map()},units=[{text:'Read this.',start:0},{text:'Read this.',start:11}];
 const opts={pageKey:'0',resume:0,remember:n=>lastProgress=n,close:()=>{closed++;control.dispose()},isCurrent:()=>true,feedback:{clearMarks(){markClears++},show(){},locate(){}}};
 const host=make('div'),panel=open(host,'Example','Read this. Read this.',units,[],session,opts);
 const by=(p,cls)=>{if(p.className?.split(' ').includes(cls))return p;for(const c of p.children){if(c instanceof Element){const result=by(c,cls);if(result)return result}}};
 const find=(p,label)=>p.querySelectorAll('button').find(x=>x.textContent===label);
 const nav=by(panel,'shadow-segment-navigation'),record=()=>find(panel,'녹음')||find(panel,'다시 녹음'),assessment=()=>by(panel,'speech-feedback-action');
 assert.equal(offeredDocks[0],by(panel,'reader-shadow-dock'));
 nav.value='1';nav.onchange();assert.equal(lastProgress,1);assert.equal(docked.at(-1),offeredDocks[0]);
 await record().onclick();assert.equal(recorder.state,'recording');assert.ok(winEvents.has('beforeunload'));recorder.stop();assert.equal(winEvents.has('beforeunload'),false);assert.equal(session.attempts.length,1);
 assert.equal(session.attempts[0].key,'0:11:Read this.');
 permission=false;await assessment().onclick();assert.equal(requestCount,0);
 permission=true;await assessment().onclick();assert.equal(requestCount,1);assert.equal(assessment().disabled,false);assert.equal(session.attempts.length,1);
 rejectAnalysis=false;const pending=assessment().onclick();await new Promise(r=>setImmediate(r));assert.equal(requestCount,2);
 await assessment().onclick();assert.equal(requestCount,2);
 // Closing while the request is outstanding must release the player/mic and
 // keep the same pending take available to the reopened panel.
 panel.requestClose();assert.equal(undocked.at(-1),offeredDocks[0]);assert.equal(closed,1);assert.equal(voiceReleases,1);assert.equal(recorder.state,'inactive');
 const panel2=open(make('div'),'Example','Read this. Read this.',units,[],session,{...opts,resume:1});
 assert.equal(by(panel2,'speech-feedback-action').disabled,true);
 pendingResolvers[0]({metrics:{accuracy:90},tips:['this — 연습']});await pending;await new Promise(r=>setImmediate(r));
 assert.equal(by(panel2,'reader-pronunciation-body').reveals,0);assert.equal(by(panel2,'speech-feedback-action').textContent,'분석 완료');assert.equal(feedbackCalls.length,1);assert.equal(requestCount,2);
 const nav2=by(panel2,'shadow-segment-navigation');nav2.value='0';nav2.onchange();assert.equal(by(panel2,'reader-shadow-recording-results').hidden,true);
 nav2.value='1';nav2.onchange();assert.equal(by(panel2,'reader-shadow-recording-results').hidden,false);
 assert.equal(by(panel2,'speech-feedback-action').disabled,true);
 await find(panel2,'다시 녹음').onclick();recorder.stop();assert.equal(session.attempts.length,2);
 assert.equal(by(panel2,'shadow-studio-history-list').children.length,2);
 assert.equal(credits.filter(x=>x[0]==='shadow').length,2);
 // Model repeats use one learning credit and can be stopped; compare uses
 // the model followed by the one selected take, with no assessment request.
 const loop=panel2.querySelectorAll('select').find(x=>x.getAttribute('aria-label')==='반복 듣기');loop.value='3';
 find(panel2,'모범 음성 듣기').onclick();player.complete();player.complete();player.complete();
 assert.equal(heard.length,3);assert.equal(credits.filter(x=>x[0]==='listen').length,1);
 find(panel2,'모범 음성 → 내 녹음').onclick();player.complete();await new Promise(r=>setImmediate(r));
 assert.equal(panel2.querySelectorAll('audio')[0].paused,false);assert.equal(requestCount,2);
 // Permission cancellation and late permission completion preserve the prior take.
 let grant;nextGrant=new Promise(r=>grant=r);
 const delayed=find(panel2,'다시 녹음').onclick();await new Promise(r=>setImmediate(r));
 await panel2.querySelectorAll('button').find(x=>x.getAttribute('aria-label')==='마이크 요청 취소').onclick();
 await find(panel2,'다시 녹음').onclick();grant();await delayed;
 assert.equal(recorder.state,'recording');assert.ok(winEvents.has('beforeunload'));
 document.hidden=true;docEvents.get('visibilitychange')();document.hidden=false;
 assert.equal(recorder.state,'inactive');assert.equal(session.attempts.length,3);assert.equal(winEvents.has('beforeunload'),false);
 // Permission denial is actionable and never discards a prior take.
 nextGrant=Promise.reject(Object.assign(Error('denied'),{name:'NotAllowedError'}));
 await find(panel2,'다시 녹음').onclick();
 assert.match(by(panel2,'message').textContent,/마이크 권한/);assert.equal(session.attempts.length,3);
 // A new successful assessment reveals only its feedback, never a cached/reopened result.
 const analysis=by(panel2,'speech-feedback-action').onclick();await new Promise(r=>setImmediate(r));
 pendingResolvers[1]({metrics:{accuracy:95,fluency:80,completeness:95},tips:[]});await analysis;
 assert.equal(by(panel2,'reader-pronunciation-body').reveals,1);assert.equal(requestCount,3);
 // Auto-next is opt-in, stays within the available page and never calls the provider.
 const auto=panel2.querySelectorAll('input').find(x=>x.getAttribute('aria-label')==='녹음 재생 후 다음 구간');
 const audio=panel2.querySelectorAll('audio')[0];assert.equal(auto.checked,false);
 nav2.value='0';nav2.onchange();await find(panel2,'녹음').onclick();recorder.stop();
 audio.ended=true;audio.emit('ended');assert.equal(Number(nav2.value),0);
 auto.checked=true;auto.onchange();assert.equal(session.autoNext,true);
 audio.ended=true;audio.emit('ended');assert.equal(Number(nav2.value),1);
 assert.equal(requestCount,3);
 owner='student:b';await find(panel2,'다시 녹음').onclick();assert.equal(session.attempts.length,4);
 panel2.requestClose();assert.equal(voiceReleases,2);assert.ok(markClears>0);assert.equal(docEvents.size,0);assert.equal(winEvents.size,0);
});

test('lesson local time follows the booking date, including daylight saving and date rollover',()=>{
 const hint=vm.runInNewContext(studioDates+'\nlessonZoneHint');
 assert.equal(hint('2027-02-01','09:00','09:50','Asia/Seoul'),'');
 assert.equal(hint('2027-02-01','09:00','09:50','unknown/zone'),'');
 assert.match(hint('2027-02-01','09:00','09:50','America/New_York'),/19:00/);
 assert.match(hint('2027-07-01','09:00','09:50','America/New_York'),/20:00/);
 assert.match(hint('2027-02-01','09:00','09:50','UTC'),/00:00/);
});


test('content practice masks every answer, uses source-based recall and covers all vocabulary',()=>{
 const source=readFileSync(new URL('../frontend/js/scrap-lesson.js',import.meta.url),'utf8');
 const {scrapQuestions,scrapWrittenQuestion,scrapAnswerMatches,scrapLessonCuts}=vm.runInNewContext(source+'\n;({scrapQuestions,scrapWrittenQuestion,scrapAnswerMatches,scrapLessonCuts})',{});
 const cut={id:'a',text:'An ordinary city on an ordinary day.',meaning:'평범한 도시',words:[{expression:'ordinary',meaning:'평범한'},{expression:'city',meaning:'도시'}]};
 const q=scrapQuestions([cut],[],'normal')[0];
 assert.equal(q.spans.length,2);
 assert.equal(q.kind,'type');
 assert.equal(q.options.length,0);
 assert.equal(q.before,'An ');
 assert.equal(q.after,' day.');
 assert.equal(q.korean,'');
 const author=scrapWrittenQuestion({kind:'choice',sentence:cut.text,answer:'ordinary',hint:'ordinary = 평범한',wrong:['ordinary','unusual','unusual']},cut,'normal');
 assert.equal(author.word.meaning,'');
 assert.equal(author.options.length,2);
 const missing=scrapWrittenQuestion({kind:'type',sentence:'A city.',answer:'ordinary',hint:'평범한'},cut,'hard');
 assert.equal(missing.sentence,'');
 assert.equal(missing.spans.length,0);
 assert.equal(scrapAnswerMatches(' Can’t  afford. ',"can't afford"),true);
 assert.equal(scrapAnswerMatches('follow the rule','follows the rule'),false);
 const many=Array.from({length:20},(_,i)=>({id:String(i),text:'',words:Array.from({length:6},(_,j)=>({expression:'word'+i+'x'+j,meaning:'뜻'+j}))}));
 assert.equal(scrapQuestions(many,[],'normal').length,120);
 const only=scrapLessonCuts({content:'A short story. Something happened.\n한국어 설명'});
 assert.equal(only.length,1);assert.equal(only[0].text,'A short story. Something happened.');
 assert.equal(only[0].textOnly,true);
 assert.equal(scrapQuestions(only,[]).length,0);
});

test('common Reader and Shadowing transport preserves order, identity and feature-specific locks',()=>{
 const source=readFileSync(new URL('../frontend/js/study-speech.js',import.meta.url),'utf8');
 const called=[],mounts=[];
 const makeTransport=vm.runInNewContext(source.slice(source.indexOf('function createStudyTransport('))+';createStudyTransport',{
  speechControlIcon:(kind,label,action,showLabel)=>({kind,label,action,showLabel,disabled:false}),
  paintSpeechPlaybackButton:(button,state,labels)=>{button.state=state;button.labels=labels}
 });
 const transport=makeTransport('모범 음성 듣기',()=>called.push('play'),()=>called.push('stop'),{showLabel:true});
 assert.equal(transport.stop.disabled,true);
 transport.mount({append:(...buttons)=>mounts.push(buttons)});
 assert.deepEqual(mounts[0],[transport.play,transport.stop]);
 transport.play.action();transport.stop.action();assert.deepEqual(called,['play','stop']);
 for(const state of ['loading','playing','paused','idle']){
  transport.paint(state);
  assert.equal(transport.play.state,state);
  assert.equal(transport.stop.disabled,state==='idle');
  assert.equal(transport.play.labels.play,'모범 음성 듣기');
 }
 transport.paint('idle',{playDisabled:true,stopEnabled:true}); // active capture or own recording
 assert.equal(transport.play.disabled,true);assert.equal(transport.stop.disabled,false);
 transport.paint('idle',{playDisabled:false});
 assert.equal(transport.play.disabled,false);assert.equal(transport.stop.disabled,true);
});

test('each frontend source has exactly one ordered entry point',()=>{
 const template=readFileSync(new URL('../static/index.html',import.meta.url),'utf8');
 const includes=Array.from(template.matchAll(/<!-- STUDIO_INCLUDE:frontend\/js\/([a-z0-9.-]+) -->/g),m=>m[1]);
 // These entry scripts have separate public-home or isolated preview delivery.
 const separate=new Set(['preview-account.js','preview-booking.js','preview-community.js','preview-learning.js','preview-reader.js','preview-shell.js','preview-speaking.js','public-home.js','student-preview-runtime.js']);
 const files=readdirSync(new URL('../frontend/js/',import.meta.url)).filter(name=>name.endsWith('.js')&&!separate.has(name));
 assert.equal(includes.length,new Set(includes).size,'Duplicate script registration');
 assert.deepEqual([...includes].sort(),files.sort(),'Unregistered or missing scripts');
 const read=name=>readFileSync(new URL('../frontend/js/'+name,import.meta.url),'utf8');
 const roles={
  'boards-and-checkout.js':['renderBoardPage'],
  'checkout-policy-navigation.js':['restorePolicyCart'],
  'booking-home-actions.js':['renderHomeCalendar'],
  'account-recovery-actions.js':['handleAccountLink'],
  'lesson-questions.js':['qaRequest'],
  'student-lesson-annotations.js':['mountLessonAnnotation'],
  'site-notifications.js':['refreshSiteNotices'],
  'post-media-actions.js':['collectPostMedia'],
  'messages-and-startup.js':['initializeTeacherEditors','startStudioWithEntry'],
  'workspace-and-students.js':['workspace','loadExtras'],
  'student-lesson-workspace.js':['loadStudentNote'],
  'trial-booking.js':['openTrial'],
  'profile-avatar.js':['saveAvatar'],
  'lesson-review-actions.js':['loadReviews'],
  'teacher-booking-actions.js':['markStudentAttendance'],
  'teacher-lesson-note-editor.js':['editInlineNote'],
  'student-directory.js':['renderAdminStudentList'],
  'teacher-calendar-workspace.js':['drawAdminCalendar'],
  'learning-navigation.js':['selectMyLessonTab'],
  'lesson-note-autosave.js':['queueNoteDraft'],
  'student-account-linking.js':['openPrivateStudentDialog'],
  'speaking-workspace.js':['speakingStudentPorts'],
  'account-preview-certificates.js':['loadCertificates'],
  'account-navigation.js':['view'],
  'student-authentication.js':['refreshSignupStatus']
 };
 const sources=Object.fromEntries(files.map(name=>[name,read(name)]));
 for(const [file,functions] of Object.entries(roles)){
  assert.ok(Buffer.byteLength(sources[file])<80000,file+' has grown beyond the feature-file limit');
  for(const fn of functions){
   const pattern=new RegExp('(?:^|\\n)(?:async )?function '+fn+'\\(');
   assert.deepEqual(files.filter(name=>pattern.test(sources[name])),[file],fn+' has exactly one owner');
  }
 }
});


test('retired Kevin MacLeod songs are excluded from discovery without invalidating saved references',()=>{
 const source=readFileSync(new URL('../frontend/js/journal-music.js',import.meta.url),'utf8');
 const {journalTracks,journalSong,availableJournalTracks,journalCatalog}=vm.runInNewContext(source+'\n;({journalTracks,journalSong,availableJournalTracks,journalCatalog})',{
  URLSearchParams,studioJsonRequest:async()=>({items:[
   {track:'apple:8000',title:'Retired',artist:'Kevin MacLeod'},
   {track:'apple:8001',title:'Current',artist:'Current artist'}]})
 });
 const active=Object.keys(journalTracks).filter(id=>!journalTracks[id].replacement);
 assert.equal(active.length,301);
 const available=availableJournalTracks(active);
 assert.equal(available.length,25);
 assert.equal(available.includes('usuan1100772'),false);
 assert.equal(journalSong('usuan1100772').title,'Sneaky Snitch');
 return journalCatalog({q:'test'}).then(result=>{
  assert.equal(result.songs.length,1);
  assert.equal(result.songs[0].track,'apple:8001');
  assert.equal(journalSong('apple:8000').title,'Retired');
 });
});

test('Instagram export preserves the left-to-right footer sticker composition at both aspect ratios',()=>{
 const source=readFileSync(new URL('../frontend/js/journal-card.js',import.meta.url),'utf8');
 const {journalFooterStickerLayout,placeJournalFooterStickers}=vm.runInNewContext(source+'\n;({journalFooterStickerLayout,placeJournalFooterStickers})');
 const marks=[{label:'shell',x:.12,afterText:70,size:110,angle:0,layer:1},
  {label:'whale',x:.50,afterText:72,size:130,angle:0,layer:2},
  {label:'wave',x:.86,afterText:74,size:120,angle:0,layer:3}];
 const group=journalFooterStickerLayout(marks);
 for(const h of [1350,1920]){
  const page={stickers:[],taken:[]},bodyEnd=h-450;
  assert.equal(placeJournalFooterStickers(group,page,[48,200,1032,h-160],bodyEnd),true);
  assert.equal(page.stickers.map(x=>x.label).join(','),'shell,whale,wave');
  assert.equal(page.stickers.every(x=>x.at.scale===group.scale),true);
  assert.ok(page.stickers[0].at.x<page.stickers[1].at.x&&page.stickers[1].at.x<page.stickers[2].at.x);
  assert.ok(Math.max(...page.stickers.map(x=>x.at.y))-Math.min(...page.stickers.map(x=>x.at.y))<=4);
  assert.ok(page.taken.every(x=>x[1]>bodyEnd&&x[3]<=h-160));
 }
});

test('music searches share equal requests, keep results and cancel the one before',async()=>{
 const source=readFileSync(new URL('../frontend/js/journal-music.js',import.meta.url),'utf8');
 const calls=[],song=n=>({track:'apple:'+n,title:'Song '+n,artist:'Artist'});
 let now=1000,reply=()=>({items:[song(8001)]});
 const {journalCatalog,journalCatalogKept}=vm.runInNewContext(source+'\n;({journalCatalog,journalCatalogKept})',{
  URLSearchParams,Date:{now:()=>now},
  studioJsonRequest:(path,data,method,{signal})=>new Promise((resolve,reject)=>{
   calls.push(path);
   signal?.addEventListener('abort',()=>reject(new DOMException('Request cancelled','AbortError')));
   setTimeout(()=>{try{resolve(reply())}catch(error){reject(error)}});
  })
 });
 await Promise.all([journalCatalog({q:'jazz'}),journalCatalog({q:'jazz'})]);
 await journalCatalog({q:'jazz'});
 assert.equal(calls.length,1,'equal searches share one request');
 now+=15*60*1000;await journalCatalog({q:'jazz'});
 assert.equal(calls.length,2,'an old result is read again');
 // A cancelled search is never handed to the next one for the same words.
 const first=new AbortController(),cancelled=journalCatalog({q:'pop'},first.signal);
 first.abort();
 const again=journalCatalog({q:'pop'},new AbortController().signal);
 await assert.rejects(cancelled,{name:'AbortError'});
 assert.equal((await again).songs.length,1);
 first.abort();assert.ok(journalCatalogKept({q:'pop'}));
 // Failures, empty answers and an incomplete chart are asked again.
 reply=()=>{throw Error('offline')};
 await assert.rejects(journalCatalog({q:'down'}));assert.equal(journalCatalogKept({q:'down'}),null);
 reply=()=>({items:[]});
 await journalCatalog({q:'none'});assert.equal(journalCatalogKept({q:'none'}),null);
 reply=()=>({items:[song(8001),song(8002),song(8003)]});
 await journalCatalog({chart:'trending'});assert.equal(journalCatalogKept({chart:'trending'}),null);
});

test('stickers between two paragraphs keep their words above and below and never straddle two pictures',()=>{
 const source=readFileSync(new URL('../frontend/js/journal-card.js',import.meta.url),'utf8');
 const {journalOpenStickerRows}=vm.runInNewContext(source+'\n;({journalOpenStickerRows})');
 const mark=(label,x,share)=>({label,x,size:110,angle:0,layer:1,gap:{share,y:90}});
 const marks=[mark('shell',.15,.5),mark('whale',.5,.5),mark('wave',.85,.5)];
 const run=(options,lines=['My day','','aaaa bbbb','','cccc dddd'])=>journalOpenStickerRows(lines,marks,{title:'My day',step:66,tallest:420,...options});
 const open=run({});
 assert.equal(open.bands.length,1);
 const {at,rows,group}=open.bands[0];
 assert.equal(open.lines.slice(0,at).filter(Boolean).at(-1),'aaaa bbbb');
 assert.equal(open.lines[at+rows],'cccc dddd');
 assert.equal(group.pieces.map(p=>p.mark.label).join(','),'shell,whale,wave');
 assert.ok(rows*66>=group.height);
 // Four lines to a picture: the group opens on the next one instead of being divided.
 const paged=run({room:used=>4-used%4});
 assert.equal(paged.bands[0].at%4+paged.bands[0].rows<=4,true);
 assert.equal(paged.lines.filter(Boolean).join('|'),'My day|aaaa bbbb|cccc dddd');
 // Without such stickers the writing is untouched.
 const plain=['a','','b'];
 assert.deepEqual([...journalOpenStickerRows(plain,[],{step:66,tallest:420}).lines],plain);
});
