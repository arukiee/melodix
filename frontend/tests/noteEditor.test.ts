// Run: npx tsc --ignoreConfig --target ES2023 --lib ES2023,DOM --module NodeNext --moduleResolution NodeNext --outDir node_modules/.tmp/editor-tests --skipLibCheck --types node tests/noteEditor.test.ts src/services/noteEditor.ts && node node_modules/.tmp/editor-tests/tests/noteEditor.test.js
import assert from 'node:assert/strict';
import test from 'node:test';
import { addNote, suggestLeft, fromServer, moveNote, overlappingKeys, resizeNote, snap, toServer } from '../src/services/noteEditor.js';

test('times snap to sixteenth notes at the song tempo', () => {
  assert.equal(snap(0.13, 0.125), 0.125);
  assert.equal(snap(-1, 0.125), 0);
  const [notes, added] = addNote([], 55, 1.02, 120);
  assert.deepEqual([added.start, added.end, added.hand, notes.length], [1, 1.5, 'LEFT', 1]);
});

test('move keeps the length; resize never goes below one step; edits clear converter confidence', () => {
  const [note] = fromServer([{ id: 7, midi: 61, start: 0.5, end: 0.9, hand: 'RIGHT', confidence: 0.2 }]);
  const moved = moveNote(note, 0.26, 1, 120);
  assert.deepEqual([moved.midi, moved.start, Math.round((moved.end - moved.start) * 1000), moved.confidence], [62, 0.75, 400, null]);
  assert.equal(resizeNote(note, 0.4, 120).end, 0.625);
  assert.equal(moveNote(note, 0, 100, 120).midi, 108);
});

test('overlapping presses of one key are flagged and saved notes come out sorted', () => {
  const notes = fromServer([
    { id: 1, midi: 60, start: 1, end: 2, hand: 'RIGHT' }, { id: 2, midi: 60, start: 1.5, end: 2, hand: 'RIGHT' },
    { id: 3, midi: 64, start: 0, end: 1, hand: 'RIGHT' },
  ]);
  assert.deepEqual([...overlappingKeys(notes)].sort(), ['s1', 's2']);
  assert.deepEqual(toServer(notes).map(n => n.midi), [64, 60, 60]);
});

test('opt-in bass keeps the right hand intact, sparse and below the melody', () => {
  const notes = fromServer(Array.from({length: 10}, (_, i) => ({midi: 60+i, start: i, end: i+.6, hand: 'RIGHT'})));
  const before = structuredClone(notes);
  const bass = suggestLeft(notes, 120, true);
  assert.deepEqual(notes, before);
  assert.deepEqual(bass.map(n => n.start), [0,0,1,1,2,2,3,3]);
  assert.ok(bass.every(n => n.suggested && n.hand === 'LEFT' && n.midi >= 36 && n.midi <= 55 && n.end-n.start === .5));
  assert.equal(bass[1].midi - bass[0].midi, 7);
  assert.equal(suggestLeft(notes, 120, false).length, 4);
  assert.equal(suggestLeft(notes, 120, false, true).length, 10);
  assert.deepEqual(suggestLeft([...notes, ...bass], 120, false), []);
  assert.deepEqual(suggestLeft([{...notes[0], midi: 34}], 120, false), []);
  assert.deepEqual(suggestLeft([...notes, ...notes, ...notes], 120, true), []);
});
