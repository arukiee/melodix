import type { NoteResult } from './noteScoring.js';

export function buildMistakeDrill<T extends { note: string; relative_time: number }>(
  events: T[],
  results: Pick<NoteResult, 'result'>[],
): { events: T[]; reason: string } | null {
  const pitchMistake = results.findIndex(note => note.result === 'missed' || note.result === 'wrong_pitch');
  const index = pitchMistake >= 0 ? pitchMistake
    : results.findIndex(note => note.result === 'early' || note.result === 'late');
  const target = events[index];
  if (!target) return null;

  const times = [...new Set(events.map(event => event.relative_time))].sort((a, b) => a - b);
  const center = times.indexOf(target.relative_time);
  const start = times[Math.max(0, center - 1)];
  const end = times[Math.min(times.length - 1, center + 1)];
  const detail = results[index].result === 'missed' ? 'missed'
    : results[index].result === 'wrong_pitch' ? 'the wrong key' : results[index].result;
  return {
    events: events.filter(event => event.relative_time >= start && event.relative_time <= end)
      .map(event => ({ ...event, relative_time: event.relative_time - start })),
    reason: detail === 'the wrong key'
      ? `Find ${target.note} and practise the notes around it.`
      : `${target.note} was ${detail}. Practise it with the notes around it.`,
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
