import assert from 'node:assert/strict';
import test from 'node:test';
import { parseServerDate, toUtcIso } from '../src/services/serverTime.js';

test('a timestamp with no timezone is read as UTC', () => {
  assert.equal(parseServerDate('2026-12-12 23:30:00.123456').toISOString(), '2026-12-12T23:30:00.123Z');
  assert.equal(parseServerDate('2026-12-12T23:30:00').toISOString(), '2026-12-12T23:30:00.000Z');
});

test('a timestamp that already has a timezone is left alone', () => {
  assert.equal(toUtcIso('2026-12-12T23:30:00Z'), '2026-12-12T23:30:00Z');
  assert.equal(toUtcIso('2026-12-12T23:30:00+05:30'), '2026-12-12T23:30:00+05:30');
  assert.equal(parseServerDate('2026-12-12T23:30:00-0800').toISOString(), '2026-12-13T07:30:00.000Z');
});

test('an empty value stays empty', () => {
  assert.equal(toUtcIso(''), '');
});
