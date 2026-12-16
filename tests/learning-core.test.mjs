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
