import type { PianoNote } from './pianoNotes.js';

let context: AudioContext | null = null;
const active = new Set<OscillatorNode>();

function getContext(): AudioContext {
  context ??= new AudioContext();
  return context;
}

export function unlockAudio() {
  void getContext().resume();
}

export function playNote(note: PianoNote) {
  globalThis.dispatchEvent?.(new Event('melodix:practice-activity')); // counts listening toward practice time
  const audio = getContext();
  unlockAudio();
  const gain = audio.createGain();
  const start = audio.currentTime;
  gain.gain.setValueAtTime(0.0001, start);
  gain.gain.exponentialRampToValueAtTime(0.55, start + 0.008);
  gain.gain.exponentialRampToValueAtTime(0.18, start + 0.12);
  gain.gain.setTargetAtTime(0.0001, start + 0.12, 0.32);
  gain.connect(audio.destination);
  for (const [harmonic, volume] of [[1, 0.68], [2, 0.22], [3, 0.08], [4, 0.03]]) {
    const oscillator = audio.createOscillator();
    const partial = audio.createGain();
    oscillator.frequency.value = note.frequency * harmonic;
    partial.gain.value = volume;
    oscillator.connect(partial);
    partial.connect(gain);
    active.add(oscillator);
    oscillator.onended = () => active.delete(oscillator);
    oscillator.start(start);
    oscillator.stop(start + 1.5);
  }
}

export function stopAll() {
  active.forEach(oscillator => {
    try { oscillator.stop(); } catch { /* already stopped */ }
  });
  active.clear();
}
