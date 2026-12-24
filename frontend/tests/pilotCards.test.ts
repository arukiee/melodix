import assert from 'node:assert/strict';
import test from 'node:test';
import { letters, localVerdict, onsetWord, timedVerdict, verdictFor } from '../src/services/pilotCards.js';

test('pattern credit maps to Got it, Almost and Try again', () => {
  assert.equal(verdictFor(true, 1), 'got_it');
  assert.equal(verdictFor(false, 2 / 3), 'almost');
  assert.equal(verdictFor(false, 0), 'try_again');
  assert.equal(verdictFor(true), 'got_it');
  assert.equal(verdictFor(false, null), 'try_again');
});

test('retries are judged like the server: position by position', () => {
  assert.equal(localVerdict(['D4'], ['D4']), 'got_it');
  assert.equal(localVerdict(['E4'], ['D4']), 'try_again');
  assert.equal(localVerdict(['C4', 'E4', 'E4'], ['C4', 'D4', 'E4']), 'almost');
  assert.equal(localVerdict(['D4', 'E4', 'C4'], ['C4', 'D4', 'E4']), 'try_again');
});

test('prompts show letter names only', () => {
  assert.equal(letters('Meet middle C (C4). Tap C4.'), 'Meet middle C. Tap C.');
  assert.equal(letters('Choose C4, D4 or E4.'), 'Choose C, D or E.');
});

test('falling notes count only near the line', () => {
  const target = ['C4', 'D4', 'E4'];
  assert.equal(timedVerdict(target, [0, -250, 250], target), 'got_it');
  assert.equal(timedVerdict(target, [0, 251, -400], target), 'almost');
  assert.equal(timedVerdict(['-', '-', '-'], [0, 0, 0], target), 'try_again');
  assert.deepEqual([onsetWord(10), onsetWord(-300), onsetWord(300), onsetWord(undefined)], ['On time', 'Early', 'Late', 'Missed']);
});
