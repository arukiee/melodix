import type { PianoNote } from './pianoNotes.js';
import { audioEngine } from './audioEngine.js';

let current: { stop(): void } | undefined;
let request = 0;

export function unlockAudio() {
  void audioEngine.init();
}

export async function playNote(note: PianoNote, duration = 0.5) {
  stopAll();
  const id = request;
  await audioEngine.init();
  if (request === id) current = audioEngine.playNote(note.name, 1, duration);
}

export function stopAll() {
  request++;
  current?.stop();
  current = undefined;
}
