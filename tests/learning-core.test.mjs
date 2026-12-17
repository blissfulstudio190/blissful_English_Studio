// Contract tests against the actual classic-script speech engine; no browser or paid API.
import { readFileSync } from 'node:fs';
import vm from 'node:vm';
import { test } from 'node:test';
import assert from 'node:assert/strict';

const source = readFileSync(new URL('../frontend/js/speech-engine.js', import.meta.url), 'utf8');
const engine = vm.runInNewContext(source + '\n;StudioSpeechEngine', { setInterval, clearInterval });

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
const study = vm.runInNewContext(source+'\n'+studySource+'\n;({documentShadowRanges,visiblePartOffset,englishChunks,studyWordAt})', {setInterval,clearInterval});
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
  const code = readFileSync(new URL('../frontend/js/learning-tools.js', import.meta.url), 'utf8');
  const pending=[],recorders=[],released=[],finished=[];
  const mediaDevices = {getUserMedia:()=>new Promise(resolve=>pending.push(resolve))};
  function grant(id){pending.shift()({getTracks:()=>[{stop(){released.push(id)}}]})}
  class MediaRecorder {
    constructor(){recorders.push(this)}
    start(){this.state='recording'}
    stop(){this.state='inactive'}
  }
  const capture = vm.runInNewContext(code.slice(code.indexOf('function createStudyRecorder('),
    code.indexOf('function paintRecordButton('))+';createStudyRecorder({})',
    {navigator:{mediaDevices},MediaRecorder,Blob,startRecordingClock:()=>0,clearInterval,clearTimeout,setTimeout});
  const start = () => capture.start(()=>true,()=>{},blob=>finished.push(blob.size));
  const stale=start();
  capture.dispose();
  const first=start();
  grant('stale');grant('first');
  assert.equal(await stale,false);
  assert.equal(await first,true);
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
