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
