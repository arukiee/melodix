import assert from 'node:assert/strict';
import test from 'node:test';
import { cueAt, restAfter, canFinishTimed, createRun, expireNotes, finishTimed, releaseTimed, playTimed, playWaiting, runScore, runSummary, noteResults } from '../src/services/songRun.js';

const notes = [0, 750, 1500, 2250].map(start_ms => ({ midi: 60, start_ms, duration_ms: 700 }));

test('one note does not finish the song', () => {
  const run = createRun(notes);
  playTimed(run, 60, 0, 150);
  assert.equal(run.done, false);
  assert.equal(run.results.filter(r => r !== undefined).length, 1);
});

test('a perfect performance scores 1000', () => {
  const run = createRun(notes);
  notes.forEach(note => playTimed(run, 60, note.start_ms + 20, 150));
  assert.equal(run.done, true);
  assert.equal(runScore(run).score, 1000);
  assert.equal(runScore(run).stars, 3);
});

test('playing nothing scores zero and marks every note missed', () => {
  const run = createRun(notes);
  expireNotes(run, 10_000, 150);
  assert.equal(run.done, true);
  assert.deepEqual(run.outcomes, ['missed', 'missed', 'missed', 'missed']);
  assert.equal(runScore(run).score, 0);
});

test('partial play counts wrong and missed notes against all expected notes', () => {
  const run = createRun(notes);
  playTimed(run, 60, 0, 150);       // correct
  playTimed(run, 62, 760, 150);     // wrong pitch, on time
  expireNotes(run, 10_000, 150);    // last two missed
  assert.deepEqual(run.outcomes, ['correct', 'wrong', 'missed', 'missed']);
  assert.equal(runScore(run).score, Math.round(1000 * (0.7 * 1 / 4 + 0.3 * 2 / 4)));
});

test('repeated presses cannot inflate the score', () => {
  const run = createRun(notes);
  playTimed(run, 60, 0, 150);
  for (let i = 0; i < 5; i += 1) assert.deepEqual(playTimed(run, 60, 10 + i, 150), { index: -1, outcome: 'early' });
  assert.equal(run.results.filter(r => r !== undefined).length, 1);
});

test('early and late presses inside the window keep pitch but lose timing', () => {
  const run = createRun(notes);
  assert.equal(playTimed(run, 60, -130, 150)?.outcome, 'early');
  assert.equal(playTimed(run, 60, 880, 150)?.outcome, 'late');
});

test('wait mode waits for the right key and counts only first tries as correct', () => {
  const run = createRun(notes);
  assert.equal(playWaiting(run, 62)?.outcome, 'wrong');
  assert.equal(run.pointer, 0);
  assert.equal(playWaiting(run, 60)?.outcome, 'wrong');
  [1, 2, 3].forEach(() => playWaiting(run, 60));
  assert.equal(run.done, true);
  assert.equal(runScore(run).score, 750);
});

test('an empty song is already complete', () => {
  assert.equal(createRun([]).done, true);
});

test('the run summary counts timing slips and names wrong keys for the coach', () => {
  const run = createRun(notes);
  playTimed(run, 62, 0, 150);      // wrong key
  playTimed(run, 60, 870, 150);    // late
  playTimed(run, 60, 1380, 150);   // early but inside the window
  expireNotes(run, 3000, 150);     // last note missed
  assert.deepEqual(runSummary(run), { missed: 1, early: 1, late: 1, wrong_pairs: [[60, 62]] });
  assert.deepEqual(noteResults(run), [{ outcome: 'wrong', played: 62 }, { outcome: 'late' }, { outcome: 'early' }, { outcome: 'missed' }]);
});

test('final alignment handles a stray press inside the window, a skip and a long hold', () => {
  const run = createRun([64, 64, 64, 67, 60].map((midi, i) =>
    ({ midi, start_ms: [0, 1000, 2000, 4000, 5000][i], duration_ms: i === 2 ? 2000 : 1000 })));
  for (const [time, pitch] of [[0,64],[1950,62],[2000,64],[4000,67],[5000,60]]) playTimed(run,pitch,time,150);
  finishTimed(run, 150);
  assert.deepEqual(run.outcomes, ['correct', 'wrong', 'correct', 'correct', 'correct']);
});

test('an insertion does not consume the next correctly played key', () => {
  const run = createRun(notes);
  playTimed(run, 62, -50, 150);
  notes.forEach(note => playTimed(run, note.midi, note.start_ms, 150));
  assert.equal(finishTimed(run, 150), 1);
  assert.equal(runScore(run).score, 1000);
});

test('repeated timed notes keep independent release lengths', () => {
  const run = createRun(notes);
  playTimed(run, 60, 0, 150);
  assert.equal(releaseTimed(run, 60, 50), 'short');
  playTimed(run, 60, 750, 150);
  assert.equal(releaseTimed(run, 60, 1450), 'ok');
  assert.equal(releaseTimed(run, 60, 1600), null);
});

test('the cue follows the score through a dotted hold and rest, independent of the next answer', () => {
  const phrase = [{ midi: 60, start_ms: 0, duration_ms: 1125 }, { midi: 62, start_ms: 1875, duration_ms: 375 }];
  const run = createRun(phrase);
  playTimed(run, 60, 10, 150);
  assert.equal(run.pointer, 1);
  assert.deepEqual(cueAt(phrase, 1124), { index: 0, sounding: true });
  assert.equal(restAfter(phrase, 0), 750);
  assert.deepEqual(cueAt(phrase, 1125), { index: 0, sounding: false });
  assert.deepEqual(cueAt(phrase, 1875), { index: 1, sounding: true });
  assert.deepEqual(cueAt(phrase, 2250), { index: 1, sounding: false });
});

test('a final press can release after the written end, with bounded recovery for a lost keyup', () => {
  const run = createRun([{ midi: 60, start_ms: 0, duration_ms: 3000 }]);
  playTimed(run, 60, 90, 150);
  assert.equal(canFinishTimed(run, 2999, 150), false);
  assert.equal(canFinishTimed(run, 3090, 150), false);
  assert.equal(canFinishTimed(run, 3400, 150), true);
  assert.equal(releaseTimed(run, 60, 3090), 'ok');
  assert.equal(canFinishTimed(run, 3090, 150), true);
});
