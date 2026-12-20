import * as Tone from 'tone';

/** A short, dry woodblock-like tick. MembraneSynth sweeps its pitch down, which sounds like a laser "pew". */
export const createClick = () => new Tone.Synth({
  oscillator: { type: 'triangle' },
  envelope: { attack: 0.001, decay: 0.035, sustain: 0, release: 0.01 },
  volume: -6,
}).toDestination();
