import * as Tone from 'tone';
import Soundfont from 'soundfont-player';
import { pingPracticeActivity } from './practiceActivity';

class AudioEngine {
  private ac: AudioContext | null = null;
  private piano: Soundfont.Player | null = null;
  private output: GainNode | null = null;
  private recordingDestination: MediaStreamAudioDestinationNode | null = null;
  private initialized: boolean = false;
  private muted = false;

  async init() {
    if (this.initialized) return;
    
    // Tone.start() must be called after a user interaction
    await Tone.start();
    
    // Use Tone's context
    this.ac = Tone.getContext().rawContext as AudioContext;
    this.output = this.ac.createGain();
    this.output.connect(this.ac.destination);
    
    // Load piano soundfont
    // We'll use the default Gleitz soundfont for now, can be configured for local salamander later.
    this.piano = await Soundfont.instrument(this.ac, 'acoustic_grand_piano', { destination: this.output });
    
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
    this.piano.play(note, this.ac?.currentTime, {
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
