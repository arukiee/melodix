// Run: npx tsc --ignoreConfig --target ES2023 --lib ES2023,DOM --module NodeNext --moduleResolution NodeNext --outDir node_modules/.tmp/coach-tests --skipLibCheck --types node tests/liveCoach.test.ts src/services/liveCoach.ts src/services/pianoNotes.ts && node --test node_modules/.tmp/coach-tests/tests/liveCoach.test.js
import assert from 'node:assert/strict';
import test from 'node:test';
import { coachPress, coachRelease, keyHint, paceCue, type CoachHit } from '../src/services/liveCoach.js';

test('key hints count white keys, single steps and octaves', () => {
  assert.equal(keyHint('D4', 'E4'), 'You played E4. D4 is 1 white key to the left.');
  assert.equal(keyHint('G4', 'C4'), 'You played C4. G4 is 4 white keys to the right.');
  assert.equal(keyHint('C#4', 'C4'), 'You played C4. C#4 is the very next key to the right.');
  assert.equal(keyHint('F#4', 'D4'), 'You played D4. F#4 is 4 keys to the right, counting black keys.');
  assert.equal(keyHint('C4', 'C5'), 'You played C5. Right note, wrong octave: C4 is one octave lower.');
  assert.equal(keyHint('C4', 'C4'), '');
});

const beats = (count: number, every: number, start = 0) =>
  Array.from({ length: count }, (_, i) => ({ expected: i * 0.5, played: start + i * every }));

test('pace: steady, too fast, too slow, late and early', () => {
  assert.equal(paceCue(beats(6, 0.5)), '');
  assert.match(paceCue(beats(6, 0.38), 120), /^You're going too fast \(about 158 BPM, aim for 120\)/);
  assert.match(paceCue(beats(6, 0.65)), /^You're going too slow/);
  assert.match(paceCue(beats(3, 0.5, 0.3)), /late/);
  assert.match(paceCue(beats(3, 0.5, -0.3)), /early/);
});

test('coachPress hints at the nearest note, accepts any chord note and praises streaks', () => {
  const events = [{ note: 'C4', relative_time: 0 }, { note: 'E4', relative_time: 0 }, { note: 'G4', relative_time: 1 }];
  const hits: CoachHit[] = [];
  assert.equal(coachPress(events, hits, 'E4', 0.02), '');
  assert.equal(hits.length, 1);
  assert.equal(coachPress(events, hits, 'A4', 1.01), 'You played A4. G4 is 1 white key to the left.');
  assert.equal(hits.length, 0);
  assert.equal(coachPress(events, hits, 'G4', 5), '', 'a press far from any note says nothing');
  const long = Array.from({ length: 8 }, (_, i) => ({ note: 'C4', relative_time: i * 0.5 }));
  let cue = '';
  long.forEach(event => { cue = coachPress(long, hits, 'C4', event.relative_time); });
  assert.equal(cue, '8 in a row. Nice and steady!');
});

test('release: a held note let go too soon or far too late gets a cue', () => {
  const song = [{ note: 'C4', relative_time: 0, duration: 1 }, { note: 'D4', relative_time: 1, duration: 0.25 }];
  assert.equal(coachRelease(song, 'C4', 0.02, 0.3, 120), 'Hold C4 longer for 2 beats: you let go too soon.');
  assert.equal(coachRelease(song, 'C4', 0.02, 0.95), '');
  assert.equal(coachRelease(song, 'C4', 0, 2), 'Let go of C4 sooner, so the next note starts cleanly.');
  assert.equal(coachRelease(song, 'D4', 1, 1.02, 120), '');
  assert.equal(coachRelease(song, 'E4', 0, 0.1), '');
});

test('one outlier does not establish a pace change', () => {
  const hits = beats(6, 0.5);
  hits[5].played += 0.6;
  assert.equal(paceCue(hits, 120), '');
});
