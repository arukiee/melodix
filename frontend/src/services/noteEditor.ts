/** Pure editing rules for the note editor: every time snaps to a sixteenth-note grid at the song's BPM. */
export type Hand = 'RIGHT' | 'LEFT';

export interface EditorNote {
  key: string;
  suggested?: boolean;
  midi: number;
  start: number; // seconds
  end: number;   // seconds
  hand: Hand;
  /** Converter confidence 0-1; null once a person has placed or changed the note. */
  confidence: number | null;
}

export const LOWEST_MIDI = 21;
export const HIGHEST_MIDI = 108;
/** Below this the converter was unsure: the editor marks the note so it gets checked first. */
export const UNSURE_CONFIDENCE = 0.5;

const round = (value: number) => Math.round(value * 1e6) / 1e6;
const clampMidi = (midi: number) => Math.min(HIGHEST_MIDI, Math.max(LOWEST_MIDI, midi));

export const gridSeconds = (bpm: number) => 60 / (bpm > 0 ? bpm : 100) / 4;
export const snap = (time: number, grid: number) => round(Math.max(0, Math.round(time / grid) * grid));
export const defaultHand = (midi: number): Hand => (midi < 60 ? 'LEFT' : 'RIGHT');

let counter = 0;
export const newKey = () => `n${Date.now().toString(36)}${(counter++).toString(36)}`;

export function sortNotes(notes: EditorNote[]): EditorNote[] {
  return [...notes].sort((a, b) => a.start - b.start || a.midi - b.midi);
}

/** A one-beat note at the snapped time, in the hand its pitch usually belongs to. */
export function addNote(notes: EditorNote[], midi: number, time: number, bpm: number): [EditorNote[], EditorNote] {
  const grid = gridSeconds(bpm);
  const start = round(Math.max(0, Math.floor(time / grid) * grid)); // the grid cell that was clicked
  const note: EditorNote = { key: newKey(), midi: clampMidi(midi), start, end: round(start + 4 * grid), hand: defaultHand(midi), confidence: null };
  return [sortNotes([...notes, note]), note];
}

/** Move by whole grid steps and semitones, keeping the note's length. */
export function moveNote(note: EditorNote, deltaSeconds: number, deltaMidi: number, bpm: number): EditorNote {
  const grid = gridSeconds(bpm);
  const length = note.end - note.start;
  const start = snap(note.start + deltaSeconds, grid);
  return { ...note, start, end: round(start + length), midi: clampMidi(note.midi + deltaMidi), confidence: null };
}

/** Set where the note ends, never shorter than one grid step. */
export function resizeNote(note: EditorNote, end: number, bpm: number): EditorNote {
  const grid = gridSeconds(bpm);
  return { ...note, end: round(Math.max(note.start + grid, snap(end, grid))), confidence: null };
}

export function replaceNote(notes: EditorNote[], next: EditorNote): EditorNote[] {
  return sortNotes(notes.map(note => (note.key === next.key ? next : note)));
}

/** Same key pressed twice at once: the second press would cut the first short. */
export function overlappingKeys(notes: EditorNote[]): Set<string> {
  const flagged = new Set<string>();
  const byPitch = new Map<number, EditorNote[]>();
  sortNotes(notes).forEach(note => byPitch.set(note.midi, [...(byPitch.get(note.midi) ?? []), note]));
  byPitch.forEach(list => list.forEach((note, i) => {
    if (i && note.start < list[i - 1].end - 1e-6) { flagged.add(note.key); flagged.add(list[i - 1].key); }
  }));
  return flagged;
}

export function fromServer(notes: { id?: number; midi: number; start: number; end: number; hand: Hand; confidence?: number | null }[]): EditorNote[] {
  return sortNotes(notes.map(note => ({
    key: note.id === undefined ? newKey() : `s${note.id}`, midi: note.midi, start: note.start, end: note.end,
    hand: note.hand, confidence: note.confidence ?? null,
  })));
}

export function toServer(notes: EditorNote[]) {
  return sortNotes(notes).map(({ midi, start, end, hand }) => ({ midi, start, end, hand }));
}

/** Optional accompaniment, never a claim about the recorded harmony. */
export function suggestLeft(notes: EditorNote[], bpm: number, fifths: boolean, wholeSong = false): EditorNote[] {
  if (!notes.length || notes.some(n => n.hand === 'LEFT')) return [];
  const top = Math.min(55, Math.min(...notes.map(n => n.midi)) - 1);
  const beat = 60 / bpm;
  const last = Math.max(...notes.map(n => n.end));
  const bass: EditorNote[] = [];
  let next = 0;
  for (const { midi, start } of sortNotes(notes)) {
    if (start < next || (!wholeSong && bass.length >= (fifths ? 8 : 4))) continue;
    const ceiling = top - (fifths ? 7 : 0);
    const root = midi - 12 * Math.ceil((midi - ceiling) / 12);
    if (root < 36) continue;
    for (const pitch of fifths ? [root, root + 7] : [root]) {
      bass.push({key: newKey(), midi: pitch, start, end: round(Math.min(last, start + beat)),
        hand: 'LEFT', confidence: null, suggested: true});
    }
    next = start + 2 * beat;
  }
  return wholeSong || notes.length + bass.length <= 24 ? bass : [];
}
