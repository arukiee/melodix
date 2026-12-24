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

export function midiKey(data: Uint8Array, held: Set<number>) {
  if (data.length !== 3) return;
  const [status, pitch, velocity] = data;
  const command = status & 0xf0;
  if (pitch > 127 || velocity > 127 || (command !== 0x90 && command !== 0x80)) return;
  const down = command === 0x90 && velocity > 0;
  if (down === held.has(pitch)) return;
  if (down) held.add(pitch);
  else held.delete(pitch);
  return { pitch, velocity, down };
}

export function melodyOnly(notes: { relative_time: number; duration: number; hand?: string }[]) {
  return notes.length > 0 && notes.every((note, i) => note.hand !== 'left' &&
    (i === 0 || note.relative_time >= notes[i - 1].relative_time + notes[i - 1].duration - 0.001));
}
