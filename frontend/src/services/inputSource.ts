export type InputSourceKind = 'on_screen' | 'midi' | 'microphone';

export interface NoteEvent {
  pitch: number;
  note: string;
  onset: number;
  velocity: number;
  source: InputSourceKind;
}

export interface InputSource {
  readonly kind: InputSourceKind;
  subscribe(listener: (event: NoteEvent) => void): () => void;
  start(): Promise<void>;
  stop(): void;
}

export function noteEvent(
  note: string,
  pitch: number,
  velocity: number,
  source: InputSourceKind,
): NoteEvent {
  return {
    pitch,
    note,
    onset: performance.now(),
    velocity,
    source,
  };
}
