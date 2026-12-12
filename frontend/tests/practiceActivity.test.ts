import assert from 'node:assert/strict';
import test from 'node:test';
import { createActivityTracker, IDLE_MS, pingPracticeActivity, PRACTICE_ACTIVITY_EVENT } from '../src/services/practiceActivity.js';

test('a MIDI, mic or audio ping reaches the practice clock as a page event', () => {
  const target = new EventTarget();
  const g = globalThis as unknown as { dispatchEvent?: (event: Event) => boolean };
  g.dispatchEvent = event => target.dispatchEvent(event);
  let heard = 0;
  target.addEventListener(PRACTICE_ACTIVITY_EVENT, () => { heard += 1; });
  pingPracticeActivity();
  pingPracticeActivity();
  assert.equal(heard, 2);
  delete g.dispatchEvent;
  pingPracticeActivity(); // no window (e.g. tests): must not throw
});

test('a tab counts only while visible and recently active', () => {
  const t0 = Date.UTC(2026, 11, 13);
  const tab = createActivityTracker(() => undefined);
  assert.equal(tab.isCounting(t0, true), false); // never active
  tab.mark(t0);
  assert.equal(tab.isCounting(t0 + IDLE_MS - 1, true), true);
  assert.equal(tab.isCounting(t0 + IDLE_MS, true), false); // idle
  assert.equal(tab.isCounting(t0 + 1_000, false), false); // hidden
});

test('only the most recently active tab counts', () => {
  const sent: number[] = [];
  const a = createActivityTracker(at => sent.push(at));
  a.mark(10_000);
  a.heardFromOtherTab(12_000); // student moved to another tab
  assert.equal(a.isCounting(13_000, true), false);
  a.mark(14_000); // and came back
  assert.equal(a.isCounting(15_000, true), true);
  a.mark(14_500); // broadcasts are throttled to one per second
  assert.deepEqual(sent, [10_000, 14_000]);
});
