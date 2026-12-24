import { readFileSync } from 'node:fs';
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

import { laptopRange, WHITE_LAPTOP_KEYS, BLACK_LAPTOP_KEYS } from '../src/services/pianoNotes.js';

test('phrase layouts keep all chromatic targets reachable and reject oversized spans', () => {
  for (const start of [24, 49, 60, 68, 84, 99, 115]) {
    const notes = Array.from({ length: 13 }, (_, i) => noteFromMidi(start + i).name);
    const range = laptopRange(notes);
    assert.equal(range.fits, true);
    const mapped = [...WHITE_LAPTOP_KEYS, ...BLACK_LAPTOP_KEYS].map(key =>
      key && noteForKeyboardKey(key, range.start, range.end)?.name);
    for (const note of notes) assert.ok(mapped.includes(note), note);
  }
  assert.equal(laptopRange(['C2', 'C7']).fits, false);
  assert.equal(laptopRange(['C4','D4','C4']).start, 60);
  assert.equal(laptopRange(['C6', 'C#6', 'G6']).start, 84);
});

test('all Section 1 activities and songs fit the same on-screen and laptop octave', () => {
  const { units } = JSON.parse(readFileSync('../backend/app/db/section_one_seed.json', 'utf8'));
  const piano = whiteNotesInRange(60, 72);
  assert.equal(units.length, 25);
  for (const unit of units) {
    const pitches = unit.song.map(([pitch]: [number | null, number]) => pitch);
    for (const activity of unit.activities) pitches.push(...(activity.keys ?? []));
    for (const midi of new Set(pitches)) {
      if (midi === null) continue;
      const index = piano.findIndex(note => note.midi === midi);
      assert.ok(index >= 0, unit.title + ' MIDI ' + midi);
      assert.strictEqual(noteForKeyboardKey(keys[index], 60, 72), piano[index]);
    }
  }
});
