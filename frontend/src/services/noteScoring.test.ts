import { scoreOde } from './ode';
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

const pitches = [64, 64, 65, 67, 67, 65, 64, 62];
const presses = pitches.map((pitch, i) => ({ pitch, time: 8000 + i * 500 }));
const exact = scoreOde(presses, 8000, 120);
assert(exact.accuracy === 1 && new Set(exact.notes.map(n => n.id)).size === 8, 'exact phrase');
const wrong = scoreOde(presses.with(2, { pitch: 60, time: 9000 }), 8000, 120);
assert(wrong.notes[2].result === 'wrong_pitch' && wrong.pitchAccuracy === 7 / 8, 'wrong F');
const extra = scoreOde(presses.toSpliced(3, 0, { pitch: 62, time: 9250 }), 8000, 120);
assert(extra.extraNotes[0].pitch === 62 && extra.notes.every(n => n.result === 'correct'), 'middle insertion');
const skip = scoreOde(presses.toSpliced(5, 1), 8000, 120);
assert(skip.notes[5].result === 'missed' && skip.accuracy === 7 / 8, 'skip F');
for (const i of [0, 1]) {
  const repeat = scoreOde(presses.toSpliced(i, 1), 8000, 120);
  assert(repeat.notes[i].result === 'missed' && repeat.accuracy === 7 / 8, 'one E cannot count twice');
}
assert(scoreOde(pitches.map((pitch, i) => ({ pitch, time: 10000 + i * 1000 })), 10000, 60).accuracy === 1, 'selected slow tempo');
assert(scoreOde(presses, 7700, 120).notes.every(n => n.result === 'late'), 'no first-press rebasing');

const triad = [60, 64, 67].map(pitch => ({ pitch, startTime: 1, duration: 2 }));
const rolled = scoreNotes(triad, [{ pitch: 67, time: 1.02 }, { pitch: 64, time: 1.04 }, { pitch: 60, time: 1.10 }]);
assert(rolled.accuracy === 1 && Math.round(rolled.notes[0].timingOffsetMs!) === 100, 'chord across clock boundaries');

// Releases: a two-beat note let go after a tap is short; held into the next bar is long; quick notes are not judged.
const held = [{ pitch: 60, startTime: 0, duration: 1 }, { pitch: 62, startTime: 1, duration: 1 }, { pitch: 64, startTime: 2, duration: 0.2 }];
const releases = scoreNotes(held, [
  { pitch: 60, time: 0, duration: 0.3 }, { pitch: 62, time: 1, duration: 0.9 }, { pitch: 64, time: 2, duration: 0.05 },
]);
assert(releases.notes.map(n => n.hold).join() === 'short,ok,', 'hold verdicts');
assert(releases.accuracy === 1 && releases.holdAccuracy === 0.5, 'holds do not change accuracy');
assert(scoreNotes(held, [{ pitch: 60, time: 0, duration: 2.5 }]).notes[0].hold === 'long', 'held too long');
assert(scoreNotes(held, [{ pitch: 60, time: 0 }]).holdAccuracy === null, 'no release seen');
