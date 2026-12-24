import { PitchDetector } from 'pitchy';
import { pingPracticeActivity } from './practiceActivity';

export type NoteDetectionCallback = (note: string, pitch: number, clarity: number, onset: number) => void;
export class MicrophonePermissionError extends Error {}

class LiveNoteDetector {
  private audioContext: AudioContext | null = null;
  private analyser: AnalyserNode | null = null;
  private stream: MediaStream | null = null;
  private detector: PitchDetector<Float32Array<ArrayBuffer>> | null = null;
  private inputBuffer: Float32Array<ArrayBuffer> | null = null;
  private animationFrameId: number | null = null;
  private callbacks: Set<NoteDetectionCallback> = new Set();
  private candidateNote: string | null = null;
  private candidateSince = 0;
  private lastEmittedNote: string | null = null;
  
  private isListening = false;
  private generation = 0;

  subscribe(cb: NoteDetectionCallback): () => void {
    this.callbacks.add(cb);
    return () => {
      this.callbacks.delete(cb);
    };
  }

  async startListening() {
    if (this.isListening) return;

    const generation = ++this.generation;
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true, video: false });
      if (generation !== this.generation) { stream.getTracks().forEach(track => track.stop()); return; }
      this.stream = stream;
      this.audioContext = new (window.AudioContext || (window as any).webkitAudioContext)();
      this.analyser = this.audioContext.createAnalyser();
      this.analyser.fftSize = 2048;
      
      const source = this.audioContext.createMediaStreamSource(this.stream);
      source.connect(this.analyser);

      this.detector = PitchDetector.forFloat32Array(this.analyser.fftSize) as PitchDetector<Float32Array<ArrayBuffer>>;
      this.inputBuffer = new Float32Array(this.detector.inputLength) as Float32Array<ArrayBuffer>;

      this.isListening = true;
      this.detectPitch();
    } catch (err) {
      if (generation !== this.generation) return;
      this.stopListening();
      throw new MicrophonePermissionError(
        err instanceof DOMException && err.name === 'NotAllowedError'
          ? 'Microphone access was denied. Keyboard input remains available.'
          : 'Microphone input is unavailable. Keyboard input remains available.',
      );
    }
  }

  stopListening() {
    this.generation++;
    this.lastEmittedNote = this.candidateNote = null;

    if (this.animationFrameId !== null) {
      cancelAnimationFrame(this.animationFrameId);
      this.animationFrameId = null;
    }

    if (this.stream) {
      this.stream.getTracks().forEach(track => track.stop());
      this.stream = null;
    }

    if (this.audioContext && this.audioContext.state !== 'closed') {
      this.audioContext.close();
      this.audioContext = null;
    }

    this.isListening = false;
  }

  private detectPitch = () => {
    if (!this.isListening || !this.analyser || !this.detector || !this.inputBuffer || !this.audioContext) return;

    this.analyser.getFloatTimeDomainData(this.inputBuffer as Float32Array<ArrayBuffer>);
    
    // Calculate volume to avoid triggering on background noise
    let sum = 0;
    for (let i = 0; i < this.inputBuffer.length; i++) {
        sum += this.inputBuffer[i] * this.inputBuffer[i];
    }
    const rms = Math.sqrt(sum / this.inputBuffer.length);
    
    if (rms > 0.01) { // Threshold for volume
      const [pitch, clarity] = this.detector.findPitch(this.inputBuffer, this.audioContext.sampleRate);
      
      if (clarity > 0.8) {
        const noteName = this.pitchToNoteName(pitch);
        const now = performance.now();
        if (noteName !== this.candidateNote) {
          this.candidateNote = noteName;
          this.candidateSince = now;
        } else if (now - this.candidateSince >= 60 && noteName !== this.lastEmittedNote) {
          this.lastEmittedNote = noteName;
          pingPracticeActivity();
          this.callbacks.forEach(cb => cb(noteName, pitch, clarity, this.candidateSince));
        }
      } else {
        this.candidateNote = null;
        this.lastEmittedNote = null;
      }
    } else {
      this.lastEmittedNote = this.candidateNote = null;
    }

    this.animationFrameId = requestAnimationFrame(this.detectPitch);
  }

  private pitchToNoteName(pitch: number): string {
    const noteNames = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
    // A4 = 440 Hz
    // Pitch equation: P = 69 + 12 * log2(f / 440)
    const midiNum = Math.round(69 + 12 * Math.log2(pitch / 440));
    const octave = Math.floor(midiNum / 12) - 1;
    const noteIndex = midiNum % 12;
    return `${noteNames[noteIndex]}${octave}`;
  }
}

export const liveNoteDetector = new LiveNoteDetector();
