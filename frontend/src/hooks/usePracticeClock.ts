import { useEffect } from 'react';
import { xpService } from '../services/xpService';
import { createActivityTracker, PRACTICE_ACTIVITY_EVENT } from '../services/practiceActivity';

const tabId = Math.random().toString(36).slice(2);
const channel = typeof BroadcastChannel === 'undefined' ? null : new BroadcastChannel('melodix-practice-clock');
const tracker = createActivityTracker(at => channel?.postMessage({ tab: tabId, at }));

channel?.addEventListener('message', event => {
  if (event.data?.tab !== tabId) tracker.heardFromOtherTab(Number(event.data?.at) || 0);
});

const markPracticeActivity = () => tracker.mark(Date.now());
// Counts when visible, recently active, and the most recently active tab, so two open tabs never double count.
const isCounting = (now: number) => tracker.isCounting(now, document.visibilityState === 'visible');

/** MIDI notes don't create page events, so listen to every input; only if MIDI is already allowed, so no prompt appears. */
function listenToMidi(): () => void {
  let access: MIDIAccess | null = null;
  let stopped = false;
  const attach = () => access?.inputs.forEach(input => input.addEventListener('midimessage', markPracticeActivity));
  const detach = () => access?.inputs.forEach(input => input.removeEventListener('midimessage', markPracticeActivity));
  if (navigator.requestMIDIAccess && navigator.permissions) {
    navigator.permissions.query({ name: 'midi' as PermissionName })
      .then(status => (status.state === 'granted' && !stopped ? navigator.requestMIDIAccess() : null))
      .then(result => {
        if (!result || stopped) return;
        access = result;
        attach();
        access.addEventListener('statechange', attach); // newly plugged-in keyboards
      })
      .catch(() => undefined);
  }
  return () => {
    stopped = true;
    access?.removeEventListener('statechange', attach);
    detach();
  };
}

export function usePracticeClock(active: boolean) {
  useEffect(() => {
    if (!active) return;
    markPracticeActivity();
    let lastTick = Date.now();
    let remainderMs = 0;
    const flush = () => {
      const now = Date.now();
      if (isCounting(now)) {
        const elapsed = now - lastTick + remainderMs;
        const seconds = Math.floor(elapsed / 1000);
        remainderMs = elapsed % 1000;
        if (seconds) xpService.addPracticeSeconds(seconds);
      } else {
        remainderMs = 0;
      }
      lastTick = now;
    };
    const activityEvents = ['keydown', 'pointerdown', 'pointermove', 'wheel', 'touchstart', PRACTICE_ACTIVITY_EVENT];
    const interval = window.setInterval(flush, 10_000);
    document.addEventListener('visibilitychange', flush);
    activityEvents.forEach(name => window.addEventListener(name, markPracticeActivity, { passive: true }));
    const stopMidi = listenToMidi();
    return () => {
      stopMidi();
      flush();
      window.clearInterval(interval);
      document.removeEventListener('visibilitychange', flush);
      activityEvents.forEach(name => window.removeEventListener(name, markPracticeActivity));
    };
  }, [active]);
}
