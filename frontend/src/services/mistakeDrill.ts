import { phraseStarts } from './phraseWindow.js';
import type { HoldResult, NoteResult } from './noteScoring.js';

type Target = { note: string; relative_time: number; hand?: string };
type Outcome = Pick<NoteResult, 'result'> & { played?: string | null; hold?: HoldResult | null };

export function describeMistake(event: Target, outcome: Outcome, phrase: number) {
  const hand = event.hand ? ` · ${event.hand} hand` : '';
  const issue = outcome.result === 'wrong_pitch' ? (outcome.played ? `You played ${outcome.played}. Find ${event.note}.` : `Find ${event.note}.`)
    : outcome.result !== 'correct' ? `${event.note} was ${outcome.result}.` : '';
  const hold = outcome.hold === 'short' ? `${event.note} was released early. Hold it for its full length.`
    : outcome.hold === 'long' ? `Release ${event.note} sooner.` : '';
  return `Phrase ${phrase}${hand} · ${[issue, hold].filter(Boolean).join(' ')}`;
}

export function buildMistakeDrill<T extends Target>(
  events: T[],
  results: Outcome[],
): { events: T[]; reason: string } | null {
  const pitchMistake = results.findIndex(note => note.result === 'missed' || note.result === 'wrong_pitch');
  const index = pitchMistake >= 0 ? pitchMistake
    : results.findIndex(note => note.result === 'early' || note.result === 'late' || note.hold === 'short' || note.hold === 'long');
  const target = events[index];
  if (!target) return null;

  const times = [...new Set(events.map(event => event.relative_time))].sort((a, b) => a - b);
  const center = times.indexOf(target.relative_time);
  const start = times[Math.max(0, center - 1)];
  const end = times[Math.min(times.length - 1, center + 1)];
  const starts = phraseStarts(events);
  const reasons = events.flatMap((event, i) => {
    const outcome = results[i];
    if (!outcome || event.relative_time < start || event.relative_time > end ||
        (outcome.result === 'correct' && (!outcome.hold || outcome.hold === 'ok'))) return [];
    return [describeMistake(event, outcome, starts.findLastIndex(slot => slot <= i) + 1)];
  });
  return {
    events: events.filter(event => event.relative_time >= start && event.relative_time <= end)
      .map(event => ({ ...event, relative_time: event.relative_time - start })),
    reason: reasons.join(' '),
  };
}

export function timingCue(events: { note: string; relative_time: number }[], played: { note: string; onset: number }[], scale: number) {
  const end = played.length;
  if (end < 3 || end > events.length) return '';
  const offsets = [];
  for (let i = end - 3; i < end; i++) {
    const target = events[i];
    if (target.note !== played[i].note) return '';
    const offset = played[i].onset - target.relative_time / scale;
    // Suppress ambiguous beats and chords.
    const gap = Math.min(target.relative_time - (events[i - 1]?.relative_time ?? -Infinity),
      (events[i + 1]?.relative_time ?? Infinity) - target.relative_time);
    if (Math.abs(offset) * 2 * scale >= gap) return '';
    offsets.push(offset);
  }
  if (offsets.every(offset => offset > 0.15)) return 'Last three notes were late. Play a little sooner.';
  if (offsets.every(offset => offset < -0.15)) return 'Last three notes were early. Wait for the beat.';
  return '';
}
