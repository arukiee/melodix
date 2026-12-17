import * as Tone from 'tone';
import Soundfont from 'soundfont-player';
import { pingPracticeActivity } from './practiceActivity.js';

class AudioEngine {
  private ac: AudioContext | null = null;
  private piano: Soundfont.Player | null = null;
  private output: GainNode | null = null;
  private recordingDestination: MediaStreamAudioDestinationNode | null = null;
  private initialized: boolean = false;
  private muted = false;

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
      this.piano = await Soundfont.instrument(this.ac, 'acoustic_grand_piano', { destination: this.output });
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
    return this.piano.play(note, this.ac?.currentTime, {
      gain: velocity,
      duration: duration
    });
  }

  playChord(notes: string[], velocity: number = 1.0, duration: number = 0.5) {
    if (!this.piano || this.muted) return;
    const now = this.ac?.currentTime || 0;
    notes.forEach(note => {
      this.piano!.play(note, now, {
        gain: velocity,
        duration: duration
      });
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
