import assert from 'node:assert/strict';
import test from 'node:test';
import { letters, localVerdict, verdictFor } from '../src/services/pilotCards.js';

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
