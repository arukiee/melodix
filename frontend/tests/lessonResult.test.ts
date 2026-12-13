import assert from 'node:assert/strict';
import test from 'node:test';
import { BACK_TO_COURSE, continueDestination, resultHeading, showsContinue, showsPassHint } from '../src/services/lessonResult.js';

const base = { passed: false, status: 'available' as const, placement_kept: false, next_unlocked: false };

test('Continue goes to the server target when the path loaded', () => {
  assert.deepEqual(continueDestination({ href: '/course/review', label: 'Review 4 weak skills' }), { href: '/course/review', label: 'Review 4 weak skills' });
});

test('Continue falls back to the course page when the path fetch failed', () => {
  assert.deepEqual(continueDestination(null), BACK_TO_COURSE);
  assert.deepEqual(continueDestination({ href: '', label: '' }), BACK_TO_COURSE);
});

test('a run under 600 on a lesson still completed keeps the completion and offers Continue', () => {
  const kept = { ...base, status: 'completed' as const, next_unlocked: true };
  assert.equal(resultHeading(kept), 'Previous completion kept');
  assert.equal(showsPassHint(kept), false);
  assert.equal(showsContinue(kept), true);
});

test('a new learner failing still sees the pass mark and no Continue', () => {
  assert.equal(resultHeading(base), 'Not passed yet');
  assert.equal(showsPassHint(base), true);
  assert.equal(showsContinue(base), false);
});

test('a pass and a kept placement keep their headings', () => {
  assert.equal(resultHeading({ ...base, passed: true, status: 'completed', next_unlocked: true }), 'Lesson passed');
  const placed = { ...base, placement_kept: true, next_unlocked: true };
  assert.equal(resultHeading(placed), 'Placement kept');
  assert.equal(showsPassHint(placed), false);
});
