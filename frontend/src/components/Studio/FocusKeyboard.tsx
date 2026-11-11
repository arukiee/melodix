import React, { useEffect, useMemo, useRef, useState } from 'react';
import { audioEngine } from '../../services/audioEngine';
import { keyboardMapper } from '../../services/keyboardMapper';
import { noteEvent, type NoteEvent } from '../../services/inputSource';
import styles from './FocusKeyboard.module.css';

interface FocusKeyboardProps {
  notes: string[];
  activeNote?: string;
  wrongNote?: string | null;
  onNotePlay: (note: string) => void;
  onNoteEvent?: (event: NoteEvent) => void;
}

const BLACK_PITCHES = new Set([1, 3, 6, 8, 10]);
const WHITE_PITCHES = new Set([0, 2, 4, 5, 7, 9, 11]);
const PITCH_CLASS: Record<string, number> = {
  C: 0, 'C#': 1, Db: 1, D: 2, 'D#': 3, Eb: 3, E: 4, F: 5,
  'F#': 6, Gb: 6, G: 7, 'G#': 8, Ab: 8, A: 9, 'A#': 10, Bb: 10, B: 11,
};

function noteToMidi(note: string) {
  const match = note.match(/^([A-G][#b]?)(\d+)$/);
  return match ? (Number(match[2]) + 1) * 12 + (PITCH_CLASS[match[1]] ?? 0) : null;
}

function midiToNote(midi: number) {
  return keyboardMapper.getNoteNameFromIndex(midi - 24);
}

export function FocusKeyboard({ notes, activeNote, wrongNote, onNotePlay, onNoteEvent }: FocusKeyboardProps) {
  const [activeKeys, setActiveKeys] = useState<Set<number>>(new Set());
  const onNotePlayRef = useRef(onNotePlay);
  onNotePlayRef.current = onNotePlay;
  const range = useMemo(() => {
    const midis = notes.map(noteToMidi).filter((midi): midi is number => midi !== null);
    const start = midis.length ? Math.floor(Math.min(...midis) / 12) * 12 : 60;
    const end = Math.max(start + 2, midis.length ? Math.floor(Math.max(...midis) / 12) * 12 + 11 : start + 11);
    return { start, end };
  }, [notes]);
  const keyMap = useMemo(() => keyboardMapper.generateMapping([]), []);
  const laptopKeyForMidi = (midi: number) => (
    Object.entries(keyMap).find(([, index]) => index + 24 === midi)?.[0]
  );

  const playKey = async (midi: number) => {
    if (!audioEngine.isInitialized()) await audioEngine.init();
    const note = midiToNote(midi);
    audioEngine.playNote(note);
    setActiveKeys(previous => new Set(previous).add(midi));
    onNotePlayRef.current(note);
    onNoteEvent?.(noteEvent(note, midi, 100, 'on_screen'));
  };

  useEffect(() => {
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.repeat) return;
      const index = keyMap[event.key.toLowerCase()];
      const midi = index === undefined ? null : index + 24;
      if (midi !== null && midi >= range.start && midi <= range.end) void playKey(midi);
    };
    const handleKeyUp = (event: KeyboardEvent) => {
      const index = keyMap[event.key.toLowerCase()];
      if (index !== undefined) setActiveKeys(previous => {
        const next = new Set(previous);
        next.delete(index + 24);
        return next;
      });
    };
    window.addEventListener('keydown', handleKeyDown);
    window.addEventListener('keyup', handleKeyUp);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      window.removeEventListener('keyup', handleKeyUp);
    };
  }, [keyMap, range.end, range.start]);

  const whiteKeys = [];
  for (let midi = range.start; midi <= range.end; midi += 1) {
    if (!WHITE_PITCHES.has(midi % 12)) continue;
    const note = midiToNote(midi);
    const hasBlackKey = midi + 1 <= range.end && BLACK_PITCHES.has((midi + 1) % 12);
    whiteKeys.push(
      <div className={styles.keyWrap} key={midi}>
        <button
          className={`${styles.whiteKey} ${activeNote === note ? styles.target : ''} ${wrongNote === note ? styles.wrong : ''} ${activeKeys.has(midi) ? styles.pressed : ''}`}
          onMouseDown={() => void playKey(midi)}
          onTouchStart={event => { event.preventDefault(); void playKey(midi); }}
        >
          <small>{laptopKeyForMidi(midi)?.toUpperCase() ?? ''}</small>
          <span>{note}</span>
        </button>
        {hasBlackKey && (
          <button
            aria-label={midiToNote(midi + 1)}
            className={`${styles.blackKey} ${activeNote === midiToNote(midi + 1) ? styles.target : ''} ${wrongNote === midiToNote(midi + 1) ? styles.wrong : ''}`}
            onMouseDown={() => void playKey(midi + 1)}
            onTouchStart={event => { event.preventDefault(); void playKey(midi + 1); }}
          >
            {laptopKeyForMidi(midi + 1)?.toUpperCase() ?? ''}
          </button>
        )}
      </div>,
    );
  }

  return (
    <section className={styles.keyboardSection}>
      <p className={styles.keyboardHint}>Press the laptop key shown on each piano key, or click the piano key.</p>
      <div className={styles.keyboard} aria-label="Focus piano keyboard">{whiteKeys}</div>
    </section>
  );
}
