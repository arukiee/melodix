import { buildMistakeDrill } from '../src/services/mistakeDrill.js';
import { scoreNotes, type NoteResult } from '../src/services/noteScoring.js';
import { CheckCircle2, Circle, Lock, Play, Star } from 'lucide-react';
import { coursePathIcon } from '../src/services/coursePathIcon.js';
import assert from 'node:assert/strict';
import test from 'node:test';
import { lessonXp } from '../src/services/gamification.js';
import { scoreSong, starsForSongScore } from '../src/services/songScoring.js';

test('song scoring combines pitch and timing accuracy with the requested weights', () => {
  const score = scoreSong([
    { pitch_match: true, timing_match: true },
    { pitch_match: false, timing_match: true },
  ]);
  assert.equal(score.score, 650);
  assert.equal(score.pitch_misses, 1);
  assert.equal(score.timing_hits, 2);
  assert.equal(score.stars, 1);
});

test('a missed song note lowers both accuracies', () => {
  assert.equal(scoreSong([{ pitch_match: false, timing_match: false, missed: true }]).score, 0);
  assert.deepEqual([starsForSongScore(599), starsForSongScore(600), starsForSongScore(800), starsForSongScore(950)], [0, 1, 2, 3]);
});

test('lesson XP is awarded independent of answer accuracy', () => {
  assert.equal(lessonXp(false, 2), 20);
  assert.equal(lessonXp(true, 3), 35);
});

test('course lesson states map to distinct icons', () => {
  assert.deepEqual(coursePathIcon, {
    locked: Lock, available: Circle, current: Play, passed: CheckCircle2, completed: Star,
  });
});

test('mistake drill keeps neighbouring beats and all notes of the target chord', () => {
  const notes = ['F4', 'C4', 'D4', 'F4', 'E4', 'G4'].map((note, i) => ({
    note, relative_time: [0, 2, 3, 3, 4, 6][i], duration: 0.5, note_id: i + 1,
  }));
  const results = ['correct', 'early', 'wrong_pitch', 'correct', 'correct', 'correct']
    .map(result => ({ result })) as Pick<NoteResult, 'result'>[];
  const drill = buildMistakeDrill(notes, results);
  assert.deepEqual(drill?.events.map(note => [note.note_id, note.relative_time]), [[2, 0], [3, 1], [4, 1], [5, 2]]);
  assert.match(drill?.reason ?? '', /D4/);
  assert.equal(notes[1].relative_time, 2);
});

test('a late first note gives a timing drill; clean attempts give no drill', () => {
  const notes = [{note: 'C4', relative_time: 1}, {note: 'D4', relative_time: 2}];
  const drill = buildMistakeDrill(notes, [{result: 'late'}, {result: 'correct'}]);
  assert.match(drill?.reason ?? '', /C4 was late/);
  assert.deepEqual(drill?.events.map(note => note.relative_time), [0, 1]);
  assert.equal(buildMistakeDrill(notes, [{result: 'correct'}, {result: 'correct'}]), null);
  assert.equal(buildMistakeDrill([], []), null);
});

test('a skipped note produces a drill even if later notes matched', () => {
  const score = scoreNotes([
    {pitch: 60, startTime: 0, duration: 0.25},
    {pitch: 62, startTime: 0.5, duration: 0.25},
    {pitch: 64, startTime: 1, duration: 0.25},
  ], [{pitch: 60, time: 0.01}, {pitch: 64, time: 1.01}]);
  assert.deepEqual(score.notes.map(note => note.result), ['correct', 'missed', 'correct']);
  const drill = buildMistakeDrill([
    {note: 'C4', relative_time: 0},
    {note: 'D4', relative_time: 0.5},
    {note: 'E4', relative_time: 1},
  ], score.notes);
  assert.match(drill?.reason ?? '', /D4 was missed/);
});

import { melodyOnly, midiKey } from '../src/services/inputSource.js';
import { timingCue } from '../src/services/mistakeDrill.js';

test('MIDI sustains simultaneous notes until separate releases', () => {
  const held = new Set<number>();
  const send = (...bytes: number[]) => midiKey(Uint8Array.from(bytes), held);
  assert.equal(send(0x93, 60, 80)?.velocity, 80);
  send(0x93, 64, 70);
  assert.equal(send(0x93, 60, 70), undefined);
  assert.deepEqual([...held], [60, 64]);
  send(0x83, 60, 64);
  assert.deepEqual([...held], [64]);
  send(0x93, 64, 0);
  assert.equal(held.size, 0);
  assert.equal(send(0xb0, 64, 127), undefined);
});

test('mic excludes chords and coaching needs three matching attacks', () => {
  const events = ['C4','D4','E4'].map((note, relative_time) => ({ note, relative_time, duration: 1 }));
  assert.ok(melodyOnly(events));
  assert.ok(!melodyOnly([events[0], events[0]]));
  assert.ok(!melodyOnly([events[0], { ...events[1], relative_time: 0.5 }]));
  const played = events.map(e => ({ note: e.note, onset: e.relative_time / 0.75 + 0.2 }));
  assert.equal(timingCue(events, played.slice(0, 2), 0.75), '');
  assert.match(timingCue(events, played, 0.75), /late/);
  played[1].note = 'G4';
  assert.equal(timingCue(events, played, 0.75), '');
});

import { cueAt, endTime, phraseStarts } from '../src/services/phraseWindow.js';

test('long arrangements keep chords intact, rests silent and the longest final release', () => {
  const events = Array.from({ length: 512 }, (_, i) => ({ relative_time: Math.floor(i / 2) / 2, duration: 0.25 }));
  events[510].duration = 2;
  const starts = phraseStarts(events);
  assert.equal(starts.length, 32);
  assert.deepEqual(starts, Array.from({ length: 32 }, (_, i) => i * 16));
  assert.equal(endTime(events), 129.5);
  for (const scale of [0.75, 1]) {
    const note = events[2];
    const at = (seconds: number) => cueAt(note, seconds * scale);
    assert.equal(at(0.49 / scale), 'next');
    assert.equal(at(0.5 / scale), 'press');
    assert.equal(at(0.7 / scale), 'hold');
    assert.equal(at(0.75 / scale), 'release');
  }
});

test('a missed onset and a short hold stay separate in a slower drill', () => {
  const events = ['E4','G4','A4','F4'].map((note, i) => ({ id: i, note, hand: 'right', relative_time: i, duration: 1 }));
  const outcomes = scoreNotes(events.map((event, i) => ({ pitch: [64,67,69,65][i], startTime: i, duration: event.duration })),
    [{pitch:64,time:0}, {pitch:69,time:2,duration:0.14}, {pitch:65,time:3,duration:0.9}]).notes;
  assert.deepEqual(outcomes.map(n => n.hold), [null,null,'short','ok']);
  const drill = buildMistakeDrill(events, outcomes);
  assert.deepEqual(drill?.events.map(e => e.id), [0,1,2]);
  assert.match(drill!.reason, /Phrase 1 · right hand · G4 was missed/);
  assert.match(drill!.reason, /A4 was released early/);
  assert.doesNotMatch(drill!.reason, /speed|slow|fast/);
  outcomes[1].result = 'correct';
  assert.deepEqual(buildMistakeDrill(events, outcomes)?.events.map(e => e.id), [1,2,3]);
  outcomes[2].hold = null;
  assert.equal(buildMistakeDrill(events, outcomes), null);
});
