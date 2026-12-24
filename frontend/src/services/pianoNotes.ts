export interface PianoNote {
  readonly name: string;
  readonly midi: number;
  readonly frequency: number;
}

const SHARP_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
const PITCH_CLASS: Record<string, number> = {
  C: 0, 'C#': 1, Db: 1, D: 2, 'D#': 3, Eb: 3, E: 4, F: 5,
  'F#': 6, Gb: 6, G: 7, 'G#': 8, Ab: 8, A: 9, 'A#': 10, Bb: 10, B: 11,
};
const noteCache = new Map<number, PianoNote>();

export const WHITE_PITCH_CLASSES = new Set([0, 2, 4, 5, 7, 9, 11]);
export const BLACK_PITCH_CLASSES = new Set([1, 3, 6, 8, 10]);
export const WHITE_LAPTOP_KEYS = ['a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l', ';', "'"] as const;
export const BLACK_LAPTOP_KEYS: ReadonlyArray<string | null> = ['w', 'e', null, 't', 'y', 'u', null, 'o', 'p', null, ']'];
export const PIANO_KEY_INDEX_BASE = 24;

export function noteFromMidi(midi: number): PianoNote {
  if (!Number.isInteger(midi) || midi < 0 || midi > 127) throw new RangeError(`Invalid MIDI note: ${midi}`);
  const cached = noteCache.get(midi);
  if (cached) return cached;
  const name = `${SHARP_NAMES[midi % 12]}${Math.floor(midi / 12) - 1}`;
  const note = Object.freeze({ name, midi, frequency: 440 * 2 ** ((midi - 69) / 12) });
  noteCache.set(midi, note);
  return note;
}

export function noteFromName(name: string): PianoNote | null {
  const match = name.trim().match(/^([A-G][#b]?)(-?\d+)$/);
  const pitch = match && PITCH_CLASS[match[1]];
  if (!match || pitch === undefined || pitch === null) return null;
  const midi = (Number(match[2]) + 1) * 12 + pitch;
  return midi >= 0 && midi <= 127 ? noteFromMidi(midi) : null;
}

export function noteFromKeyboardIndex(index: number): PianoNote {
  return noteFromMidi(index + PIANO_KEY_INDEX_BASE);
}

export function keyboardIndexFromMidi(midi: number): number {
  return midi - PIANO_KEY_INDEX_BASE;
}

export function noteForKeyboardKey(key: string, startMidi = 60, endMidi = startMidi + 12): PianoNote | undefined {
  let whiteIndex = 0;
  let blackIndex = 0;
  for (let midi = startMidi; midi <= endMidi; midi += 1) {
    const pitchClass = midi % 12;
    if (WHITE_PITCH_CLASSES.has(pitchClass)) {
      if (WHITE_LAPTOP_KEYS[whiteIndex] === key) return noteFromMidi(midi);
      const blackKey = BLACK_PITCH_CLASSES.has((midi + 1) % 12) ? blackKeys[blackIndex++] : null;
      if (blackKey === key && midi + 1 <= endMidi && BLACK_PITCH_CLASSES.has((midi + 1) % 12)) {
        return noteFromMidi(midi + 1);
      }
      whiteIndex += 1;
    }
  }
  return undefined;
}

export function whiteNotesInRange(startMidi = 60, endMidi = startMidi + 12): PianoNote[] {
  const notes: PianoNote[] = [];
  for (let midi = startMidi; midi <= endMidi; midi += 1) {
    if (WHITE_PITCH_CLASSES.has(midi % 12)) notes.push(noteFromMidi(midi));
  }
  return notes;
}

const blackKeys = BLACK_LAPTOP_KEYS.filter(key => key !== null);

export function laptopRange(notes: string[]) {
  const pitches = notes.map(name => noteFromName(name)?.midi ?? 60);
  const low = pitches.length ? Math.min(...pitches) : 60;
  const high = pitches.length ? Math.max(...pitches) : 72;
  const octave = low - low % 12;
  const fits = (start: number) => {
    const whites = whiteNotesInRange(start, high).length;
    return whites <= WHITE_LAPTOP_KEYS.length && high - start + 1 - whites <= blackKeys.length;
  };
  const start = fits(octave) ? octave : low - Number(BLACK_PITCH_CLASSES.has(low % 12));
  return { start, end: Math.min(127, Math.max(start + 12, high + Number(BLACK_PITCH_CLASSES.has(high % 12)))), fits: fits(start) };
}
