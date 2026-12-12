import type { TimelineNote } from './timeline';
import { BLACK_LAPTOP_KEYS, WHITE_LAPTOP_KEYS, WHITE_PITCH_CLASSES, keyboardIndexFromMidi, noteFromKeyboardIndex, noteFromName } from './pianoNotes';

export class KeyboardMapper {
  // White keys from left to right on a standard QWERTY keyboard
  getMidiNoteIndex(midiName: string): number {
    const note = noteFromName(midiName);
    return note ? keyboardIndexFromMidi(note.midi) : -1;
  }

  getNoteNameFromIndex(index: number): string {
    return noteFromKeyboardIndex(index).name;
  }

  isWhiteKey(index: number): boolean {
    return WHITE_PITCH_CLASSES.has(noteFromKeyboardIndex(index).midi % 12);
  }

  /**
   * Generates a key map for the laptop keyboard based on the provided timeline notes.
   * If timeline notes are empty, it defaults to mapping starting at C4 (index 36).
   */
  generateMapping(notes: TimelineNote[]): Record<string, number> {
    const map: Record<string, number> = {};

    let minIndex = 36; // Default to C4
    
    if (notes.length > 0) {
      const indices = notes.map(n => this.getMidiNoteIndex(n.note)).filter(i => i >= 0);
      if (indices.length > 0) {
        // Find the lowest note in the piece
        let minNote = Math.min(...indices);
        // We will anchor to the lowest note directly if it's a white key, else the white key below it
        while (!this.isWhiteKey(minNote)) {
          minNote--;
        }
        minIndex = minNote;
      }
    }

    let whiteKeyIndex = 0;
    
    // Create the mapping starting from minIndex
    for (let currentNoteIdx = minIndex; currentNoteIdx < minIndex + 24; currentNoteIdx++) { // Map up to 2 octaves max if keys permit
      if (whiteKeyIndex >= WHITE_LAPTOP_KEYS.length) {
        break; // Out of laptop keys
      }
      
      if (this.isWhiteKey(currentNoteIdx)) {
        map[WHITE_LAPTOP_KEYS[whiteKeyIndex]] = currentNoteIdx;
        
        // Check if there's a black key coming next (between this and next white key)
        if (!this.isWhiteKey(currentNoteIdx + 1)) {
          const blackKeyChar = BLACK_LAPTOP_KEYS[whiteKeyIndex];
          if (blackKeyChar) {
            map[blackKeyChar] = currentNoteIdx + 1;
          }
        }
        whiteKeyIndex++;
      }
    }

    return map;
  }
}

export const keyboardMapper = new KeyboardMapper();
