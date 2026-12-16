import React, { useEffect, useMemo, useRef, useState } from 'react';
import { audioEngine } from '../../services/audioEngine';
import { noteEvent, type NoteEvent } from '../../services/inputSource';
import {
  BLACK_LAPTOP_KEYS, BLACK_PITCH_CLASSES, WHITE_LAPTOP_KEYS,
  noteForKeyboardKey, noteFromMidi, noteFromName, whiteNotesInRange, type PianoNote,
} from '../../services/pianoNotes';
import styles from './FocusKeyboard.module.css';

interface FocusKeyboardProps {
  notes: string[];
  midiRange?: { start: number; end: number };
  activeNote?: string | PianoNote;
  wrongNote?: string | PianoNote | null;
  onNotePlay: (note: string) => void;
  onPianoNote?: (note: PianoNote) => void;
  onNoteEvent?: (event: NoteEvent) => void;
}

export function FocusKeyboard({ notes, activeNote, wrongNote, onNotePlay, onPianoNote, onNoteEvent, hideNoteLabels = false, midiRange }: FocusKeyboardProps & { hideNoteLabels?: boolean }) {
  const [activeKeys, setActiveKeys] = useState<Set<number>>(new Set());
  const [startMidi, setStartMidi] = useState(60);
  const onNotePlayRef = useRef(onNotePlay);
  onNotePlayRef.current = onNotePlay;
  const onPianoNoteRef = useRef(onPianoNote);
  onPianoNoteRef.current = onPianoNote;
  const active = typeof activeNote === 'string' ? noteFromName(activeNote) : activeNote;
  const wrong = typeof wrongNote === 'string' ? noteFromName(wrongNote) : wrongNote;
  const range = useMemo(() => midiRange ?? ({ start: startMidi, end: startMidi + 12 }), [midiRange, startMidi]);

  useEffect(() => {
    if (active && !midiRange) setStartMidi(Math.max(36, Math.min(84, Math.floor(active.midi / 12) * 12)));
  }, [active, midiRange]);
  const keyMap = useMemo(() => {
    const keys = [...WHITE_LAPTOP_KEYS, ...BLACK_LAPTOP_KEYS.filter((key): key is string => key !== null)];
    const map: Record<string, PianoNote> = {};
    keys.forEach(key => {
      const note = noteForKeyboardKey(key, range.start, range.end);
      if (note) map[key] = note;
    });
    return map;
  }, [range.end, range.start]);
  const laptopKeyForMidi = (midi: number) => Object.entries(keyMap).find(([, mapped]) => mapped.midi === midi)?.[0];

  const playKey = async (note: PianoNote) => {
    // Mark the key pressed before awaiting audio: a quick tap's keyup can land during init and would leave it stuck.
    setActiveKeys(previous => new Set(previous).add(note.midi));
    onPianoNoteRef.current?.(note);
    if (!audioEngine.isInitialized()) await audioEngine.init();
    audioEngine.playNote(note.name);
    onNotePlayRef.current(note.name);
    onNoteEvent?.(noteEvent(note.name, note.midi, 100, 'on_screen'));
  };

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      const key = event.key.toLowerCase();
      const note = keyMap[key];
      if (note && !activeKeys.has(note.midi)) void playKey(note);
    };
    const handleKeyUp = (event: KeyboardEvent) => {
      const note = keyMap[event.key.toLowerCase()];
      if (note) setActiveKeys(previous => {
        const next = new Set(previous);
        next.delete(note.midi);
        return next;
      });
    };
    window.addEventListener('keydown', handleKeyDown);
    window.addEventListener('keyup', handleKeyUp);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      window.removeEventListener('keyup', handleKeyUp);
    };
  }, [activeKeys, keyMap]);

  const whiteKeys = whiteNotesInRange(range.start, range.end).map(note => {
    const midi = note.midi;
    const blackNote = midi + 1 <= range.end && BLACK_PITCH_CLASSES.has((midi + 1) % 12) ? noteFromMidi(midi + 1) : null;
    return (
      <div className={styles.keyWrap} key={midi}>
        <button
          type="button"
          aria-label={`${note.name}${active?.midi === note.midi ? ', target note' : ''}${wrong?.midi === note.midi ? ', wrong key' : ''}`}
          className={`${styles.whiteKey} ${active?.midi === note.midi ? styles.target : ''} ${wrong?.midi === note.midi ? styles.wrong : ''} ${activeKeys.has(midi) ? styles.pressed : ''}`}
          onMouseDown={() => void playKey(note)}
          onKeyDown={event => { if ((event.key === 'Enter' || event.key === ' ') && !event.repeat) { event.preventDefault(); event.stopPropagation(); void playKey(note); } }}
          onMouseUp={() => setActiveKeys(previous => new Set([...previous].filter(key => key !== midi)))}
          onMouseLeave={() => setActiveKeys(previous => new Set([...previous].filter(key => key !== midi)))}
          onTouchStart={event => { event.preventDefault(); void playKey(note); }}
          onTouchEnd={() => setActiveKeys(previous => new Set([...previous].filter(key => key !== midi)))}
        >
          <small>{laptopKeyForMidi(midi)?.toUpperCase() ?? ''}</small>
          {!hideNoteLabels && <span>{note.name}</span>}
        </button>
        {blackNote && (
          <button
            type="button"
            aria-label={blackNote.name}
            onKeyDown={event => { if ((event.key === 'Enter' || event.key === ' ') && !event.repeat) { event.preventDefault(); event.stopPropagation(); void playKey(blackNote); } }}
            className={`${styles.blackKey} ${active?.midi === blackNote.midi ? styles.target : ''} ${wrong?.midi === blackNote.midi ? styles.wrong : ''}`}
            onMouseDown={() => void playKey(blackNote)}
            onMouseUp={() => setActiveKeys(previous => new Set([...previous].filter(key => key !== blackNote.midi)))}
            onTouchStart={event => { event.preventDefault(); void playKey(blackNote); }}
            onTouchEnd={() => setActiveKeys(previous => new Set([...previous].filter(key => key !== blackNote.midi)))}
          >
            {laptopKeyForMidi(blackNote.midi)?.toUpperCase() ?? ''}
          </button>
        )}
      </div>
    );
  });

  return (
    <section className={styles.keyboardSection}>
      <p className={styles.keyboardHint}>A S D F G H J K L ; ' = white keys · W E T Y U O P = black keys</p>
      <div className={styles.keyboard} aria-label="Focus piano keyboard">{whiteKeys}</div>
    </section>
  );
}
