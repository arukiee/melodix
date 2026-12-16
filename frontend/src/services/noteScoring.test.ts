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

// An early extra note must not push every later note out of place.
const melody = [60, 62, 64, 65].map((pitch, index) => ({ pitch, startTime: index * 0.5, duration: 0.5 }));
const withExtra = scoreNotes(melody, [{ pitch: 59, time: 0.1 }, ...melody.map(note => ({ pitch: note.pitch, time: note.startTime }))]);
assert(withExtra.accuracy === 1 && withExtra.extraNotes.length === 1, 'extra note does not shift matches');

// Playing the whole tune at half speed keeps the rhythm but loses the timing.
const halfSpeed = scoreNotes(melody, melody.map(note => ({ pitch: note.pitch, time: 0.2 + note.startTime * 2 })));
assert(halfSpeed.pitchAccuracy === 1 && halfSpeed.rhythmAccuracy === 1 && halfSpeed.accuracy < 1, 'tempo-independent rhythm');

// Uneven gaps lower the rhythm score.
const uneven = scoreNotes(melody, [0, 0.2, 1.2, 1.5].map((time, index) => ({ pitch: melody[index].pitch, time })));
assert(uneven.rhythmAccuracy < 1, 'uneven rhythm');
