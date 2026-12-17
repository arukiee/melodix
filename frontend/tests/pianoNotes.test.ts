import assert from 'node:assert/strict';
import test from 'node:test';
import { audioEngine } from '../src/services/audioEngine.js';
import { playNote, stopAll } from '../src/services/lessonAudio.js';
import { noteForKeyboardKey, noteFromMidi, noteFromName, whiteNotesInRange } from '../src/services/pianoNotes.js';

const expected = [
  ['C4', 60, 261.63], ['D4', 62, 293.66], ['E4', 64, 329.63], ['F4', 65, 349.23],
  ['G4', 67, 392.00], ['A4', 69, 440.00], ['B4', 71, 493.88], ['C5', 72, 523.25],
] as const;
const keys = ['a', 's', 'd', 'f', 'g', 'h', 'j', 'k'] as const;
const blackExpected = [
  ['w', 'C#4', 61], ['e', 'D#4', 63], ['t', 'F#4', 66], ['y', 'G#4', 68], ['u', 'A#4', 70],
] as const;
test('on-screen and laptop white keys share canonical name, MIDI, and frequency', () => {
  const pianoKeys = whiteNotesInRange(60, 72);
  assert.equal(pianoKeys.length, expected.length);

  expected.forEach(([name, midi, frequency], index) => {
    const note = pianoKeys[index];
    assert.equal(note.name, name);
    assert.equal(note.midi, midi);
    assert.ok(Math.abs(note.frequency - frequency) < 0.005);
    assert.strictEqual(noteFromMidi(midi), note);
    assert.strictEqual(noteFromName(name), note);
    assert.strictEqual(noteForKeyboardKey(keys[index], 60, 72), note);

  });

  blackExpected.forEach(([key, name, midi]) => {
    const note = noteForKeyboardKey(key, 60, 72)!;
    assert.equal(note.name, name);
    assert.equal(note.midi, midi);
    assert.strictEqual(noteFromMidi(midi), note);
  });
});

test('lesson replay uses the keyboard piano and cancels stale previews', async t => {
  t.mock.method(audioEngine, 'init', async () => {});
  const stop = t.mock.fn();
  const play = t.mock.method(audioEngine, 'playNote', () => ({ stop }));
  await Promise.all([playNote(noteFromMidi(62)), playNote(noteFromMidi(60))]);
  assert.deepEqual(play.mock.calls.map(c => c.arguments), [['C4', 1, 0.5]]);
  stopAll();
  assert.equal(stop.mock.callCount(), 1);
});
