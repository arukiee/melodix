import { useEffect } from 'react';
import { xpService } from '../services/xpService';

// A student counts as practicing for this long after their last key, pointer or audio activity.
const IDLE_MS = 60_000;
const tabId = Math.random().toString(36).slice(2);
const channel = typeof BroadcastChannel === 'undefined' ? null : new BroadcastChannel('melodix-practice-clock');
let lastOwnActivity = 0;
let lastOtherActivity = 0;
let lastBroadcast = 0;

channel?.addEventListener('message', event => {
  if (event.data?.tab !== tabId) lastOtherActivity = Math.max(lastOtherActivity, Number(event.data?.at) || 0);
});

/** Records student activity (key, pointer, or audio playing) and tells other tabs this one is in use. */
function markPracticeActivity() {
  const now = Date.now();
  // Throttle the broadcast; the timestamp itself stays exact.
  lastOwnActivity = now;
  if (now - lastBroadcast > 1000) {
    lastBroadcast = now;
    channel?.postMessage({ tab: tabId, at: now });
  }
}

// Counts when visible, recently active, and the most recently active tab, so two open tabs never double count.
const isCounting = (now: number) =>
  document.visibilityState === 'visible' && now - lastOwnActivity < IDLE_MS && lastOwnActivity >= lastOtherActivity;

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
    const activityEvents = ['keydown', 'pointerdown', 'pointermove', 'wheel', 'touchstart', 'melodix:practice-activity'];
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
