type TimedNote = { relative_time: number; duration: number };

// Count attacks, not keys. Keep every member of a chord in the same phrase.
export function phraseStarts(events: { relative_time: number }[]) {
  const starts: number[] = [];
  let attacks = 0;
  events.forEach((event, i) => {
    if (i && event.relative_time === events[i - 1].relative_time) return;
    if (attacks++ % 8 === 0) starts.push(i);
  });
  return starts;
}

export function endTime(events: TimedNote[]) {
  return events.reduce((end, event) => Math.max(end, event.relative_time + event.duration), 0);
}

export function cueAt(event: TimedNote, time: number) {
  if (time < event.relative_time) return 'next';
  if (time >= event.relative_time + event.duration) return 'release';
  return time - event.relative_time < Math.min(0.1, event.duration / 2) ? 'press' : 'hold';
}
