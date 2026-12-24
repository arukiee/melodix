import { scoreNotes, type PlayedNote } from './noteScoring';

// Beethoven, Symphony No. 9, finale, opening theme in C. One quarter note per beat.
export const ode = [64, 64, 65, 67, 67, 65, 64, 62].map((pitch, beat) => ({
  id: `ode-1-${beat + 1}`, pitch, beat,
}));

export function scoreOde(presses: PlayedNote[], downbeat: number, bpm: number) {
  const duration = 60 / bpm;
  const score = scoreNotes(ode.map(note => ({ ...note, startTime: note.beat * duration, duration })),
    presses.map(({ pitch, time }) => ({ pitch, time: (time - downbeat) / 1000 })));
  return { ...score, bpm, downbeat, presses,
    notes: score.notes.map((note, i) => ({ ...ode[i], ...note })) };
}
