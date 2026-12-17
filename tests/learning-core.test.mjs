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
const study = vm.runInNewContext(source+'\n'+studySource+'\n;({documentShadowRanges,visiblePartOffset,englishChunks})', {setInterval,clearInterval});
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
