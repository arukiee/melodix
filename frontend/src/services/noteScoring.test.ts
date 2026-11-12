import { scoreNotes } from './noteScoring';

function assert(condition: boolean, message: string): void {
  if (!condition) throw new Error(message);
}

const expected = [{ pitch: 60, startTime: 1, duration: 0.5 }];

assert(scoreNotes(expected, [{ pitch: 60, time: 1 }]).notes[0].result === 'correct', 'exact note');
assert(scoreNotes(expected, [{ pitch: 60, time: 0.8 }]).notes[0].result === 'early', 'early note');
assert(scoreNotes(expected, [{ pitch: 60, time: 1.2 }]).notes[0].result === 'late', 'late note');
assert(scoreNotes(expected, [{ pitch: 61, time: 1 }]).notes[0].result === 'wrong_pitch', 'wrong pitch');
assert(scoreNotes(expected, []).notes[0].result === 'missed', 'missed note');
assert(scoreNotes(expected, [{ pitch: 60, time: 1 }, { pitch: 62, time: 1.1 }]).extraNotes.length === 1, 'extra note');
assert(
  scoreNotes(
    [{ pitch: 60, startTime: 1, duration: 0.5 }, { pitch: 64, startTime: 1, duration: 0.5 }],
    [{ pitch: 60, time: 1 }, { pitch: 64, time: 1 }],
  ).notes.every((note) => note.result === 'correct'),
  'chord',
);
