import assert from 'node:assert/strict';
import test from 'node:test';
import { playNote } from '../src/services/lessonAudio.js';
import { noteForKeyboardKey, noteFromMidi, noteFromName, whiteNotesInRange } from '../src/services/pianoNotes.js';

const expected = [
  ['C4', 60, 261.63], ['D4', 62, 293.66], ['E4', 64, 329.63], ['F4', 65, 349.23],
  ['G4', 67, 392.00], ['A4', 69, 440.00], ['B4', 71, 493.88], ['C5', 72, 523.25],
] as const;
const keys = ['a', 's', 'd', 'f', 'g', 'h', 'j', 'k'] as const;
const blackExpected = [
  ['w', 'C#4', 61], ['e', 'D#4', 63], ['t', 'F#4', 66], ['y', 'G#4', 68], ['u', 'A#4', 70],
] as const;
const playedFrequencies: number[] = [];

class FakeParam {
  value = 0;
  setValueAtTime() {}
  exponentialRampToValueAtTime() {}
  setTargetAtTime() {}
}

class FakeNode {
  onended: (() => void) | null = null;
  connect<T>(_node: T): T { return _node; }
  start() {}
  stop() {}
}

class FakeOscillator extends FakeNode {
  frequency = new FakeParam();
  type = 'sine';
  override start() { playedFrequencies.push(this.frequency.value); }
}

class FakeAudioContext {
  currentTime = 0;
  destination = {};
  resume() { return Promise.resolve(); }
  createOscillator() { return new FakeOscillator(); }
  createGain() { return { gain: new FakeParam(), connect: <T>(_node: T) => _node }; }
}

test('on-screen and laptop white keys share canonical name, MIDI, and frequency', () => {
  Object.defineProperty(globalThis, 'AudioContext', { configurable: true, value: FakeAudioContext });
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

    playNote(note);
    assert.equal(playedFrequencies[index], note.frequency);
  });

  blackExpected.forEach(([key, name, midi], index) => {
    const note = noteForKeyboardKey(key, 60, 72)!;
    assert.equal(note.name, name);
    assert.equal(note.midi, midi);
    assert.strictEqual(noteFromMidi(midi), note);
    playNote(note);
    assert.equal(playedFrequencies[expected.length + index], note.frequency);
  });
});
