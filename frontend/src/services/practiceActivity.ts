/* Practice activity: who is actively practicing, and in which tab. No React, so it can be unit-tested. */

export const PRACTICE_ACTIVITY_EVENT = 'melodix:practice-activity';
// A student counts as practicing for this long after their last key, pointer, MIDI, mic or audio activity.
export const IDLE_MS = 60_000;

/** Call from any input or playback handler (MIDI note, mic note, sound played) to mark the student as active. */
export function pingPracticeActivity() {
  globalThis.dispatchEvent?.(new Event(PRACTICE_ACTIVITY_EVENT));
}

/** Per-tab activity state; the most recently active tab is the only one that counts. */
export function createActivityTracker(broadcast: (at: number) => void) {
  let lastOwn = 0;
  let lastOther = 0;
  let lastBroadcast = 0;
  return {
    mark(now: number) {
      lastOwn = now;
      if (now - lastBroadcast > 1000) { // throttle; the timestamp itself stays exact
        lastBroadcast = now;
        broadcast(now);
      }
    },
    heardFromOtherTab(at: number) {
      lastOther = Math.max(lastOther, at);
    },
    isCounting(now: number, visible: boolean) {
      return visible && now - lastOwn < IDLE_MS && lastOwn >= lastOther;
    },
  };
}
