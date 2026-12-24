import * as Tone from 'tone';
import Soundfont from 'soundfont-player';
import { pingPracticeActivity } from './practiceActivity.js';
import { noteFromName } from './pianoNotes.js';

// Bundled FluidR3 samples (CC BY 3.0, see public/soundfonts/fluidr3/README.md), MIDI 48 (C3) to 84 (C6).
const LOW_SAMPLE = 48;
const HIGH_SAMPLE = 84;
const FLATS = ['C', 'Db', 'D', 'Eb', 'E', 'F', 'Gb', 'G', 'Ab', 'A', 'Bb', 'B'];
const SAMPLE_URLS = Object.fromEntries(Array.from({ length: HIGH_SAMPLE - LOW_SAMPLE + 1 }, (_, index) => {
  const midi = LOW_SAMPLE + index;
  const name = `${FLATS[midi % 12]}${Math.floor(midi / 12) - 1}`;
  return [name, `/soundfonts/fluidr3/acoustic_grand_piano/${name}.mp3`];
}));

/** A note outside the bundled range plays the nearest sample, pitched by cents. */
function sampleFor(note: string): [string | number, { cents?: number }] {
  const midi = noteFromName(note)?.midi;
  if (midi === undefined || (midi >= LOW_SAMPLE && midi <= HIGH_SAMPLE)) return [note, {}];
  const nearest = Math.min(HIGH_SAMPLE, Math.max(LOW_SAMPLE, midi));
  return [nearest, { cents: (midi - nearest) * 100 }];
}

class AudioEngine {
  private ac: AudioContext | null = null;
  private piano: Soundfont.Player | null = null;
  private output: GainNode | null = null;
  private recordingDestination: MediaStreamAudioDestinationNode | null = null;
  private initialized: boolean = false;
  private muted = false;
  private sampled = false;

  private loading?: Promise<void>;

  init() {
    if (this.initialized) return this.ac!.resume();
    return this.loading ??= this.load().finally(() => { this.loading = undefined; });
  }

  private async load() {
    
    // Tone.start() must be called after a user interaction
    await Tone.start();
    
    // Use Tone's context
    this.ac = Tone.getContext().rawContext as AudioContext;
    this.output = this.ac.createGain();
    this.output.connect(this.ac.destination);
    
    try {
      // nameToUrl may return a note -> URL map; audio-loader loads each local file.
      this.piano = await Soundfont.instrument(this.ac, 'acoustic_grand_piano', {
        destination: this.output, nameToUrl: () => SAMPLE_URLS,
      });
      this.sampled = true;
    } catch {
      // Keep the same voice for preview and keys when the remote samples are unavailable.
      const synth = new Tone.PolySynth(Tone.Synth, { volume: -12 }).connect(this.output);
      this.piano = {
        play(note, time, options) {
          const pitch = String(note);
          synth.triggerAttackRelease(pitch, options.duration, time, options.gain);
          return { stop: () => synth.triggerRelease(pitch) };
        },
        stop: () => synth.releaseAll(),
      };
    }
    this.initialized = true;
  }

  createRecordingStream(): MediaStream {
    if (!this.ac || !this.output || !this.piano) throw new Error('Audio engine is not initialized.');
    if (!this.recordingDestination) {
      this.recordingDestination = this.ac.createMediaStreamDestination();
      this.output.connect(this.recordingDestination);
    }
    return this.recordingDestination.stream;
  }

  playNote(note: string, velocity: number = 1.0, duration: number = 0.5) {
    pingPracticeActivity(); // listening counts toward practice time
    if (!this.piano || this.muted) return;
    const [sample, pitch] = this.sampled ? sampleFor(note) : [note, {}];
    return this.piano.play(sample as string, this.ac?.currentTime, { ...pitch, gain: velocity, duration });
  }

  playChord(notes: string[], velocity: number = 1.0, duration: number = 0.5) {
    if (!this.piano || this.muted) return;
    const now = this.ac?.currentTime || 0;
    notes.forEach(note => {
      const [sample, pitch] = this.sampled ? sampleFor(note) : [note, {}];
      this.piano!.play(sample as string, now, { ...pitch, gain: velocity, duration });
    });
  }

  isInitialized() {
    return this.initialized;
  }

  setMuted(muted: boolean) {
    this.muted = muted;
  }
}

export const audioEngine = new AudioEngine();
