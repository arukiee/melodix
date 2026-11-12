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

function midiToNote(midi: number) { return keyboardMapper.getNoteNameFromIndex(midi - 24); }

const WHITE_KEYS = ['a', 's', 'd', 'f', 'g', 'h', 'j', 'k', 'l', ';', "'"];
const BLACK_KEYS: Array<string | null> = ['w', 'e', null, 't', 'y', 'u', null, 'o', 'p', null, null];

export function FocusKeyboard({ notes, activeNote, wrongNote, onNotePlay, onNoteEvent }: FocusKeyboardProps) {
  const [activeKeys, setActiveKeys] = useState<Set<number>>(new Set());
  const [startOctave, setStartOctave] = useState(4);
  const onNotePlayRef = useRef(onNotePlay);
  onNotePlayRef.current = onNotePlay;
  const range = useMemo(() => ({ start: startOctave * 12 + 12, end: startOctave * 12 + 24 }), [startOctave]);
  const keyMap = useMemo(() => {
    const map: Record<string, number> = {};
    let whiteIndex = 0;
    for (let midi = range.start; midi <= range.end && whiteIndex < WHITE_KEYS.length; midi += 1) {
      if (WHITE_PITCHES.has(midi % 12)) {
        map[WHITE_KEYS[whiteIndex]] = midi;
        const blackKey = BLACK_KEYS[whiteIndex];
        if (blackKey && midi + 1 <= range.end && BLACK_PITCHES.has((midi + 1) % 12)) map[blackKey] = midi + 1;
        whiteIndex += 1;
      }
    }
    return map;
  }, [range.end, range.start]);
  const laptopKeyForMidi = (midi: number) => Object.entries(keyMap).find(([, mapped]) => mapped === midi)?.[0];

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
      const key = event.key.toLowerCase();
      if (key === 'z') {
        setStartOctave(octave => Math.max(2, octave - 1));
        return;
      }
      if (key === 'x') {
        setStartOctave(octave => Math.min(5, octave + 1));
        return;
      }
      const midi = keyMap[key];
      if (midi !== undefined && !activeKeys.has(midi)) void playKey(midi);
    };
    const handleKeyUp = (event: KeyboardEvent) => {
      const midi = keyMap[event.key.toLowerCase()];
      if (midi !== undefined) setActiveKeys(previous => {
        const next = new Set(previous);
        next.delete(midi);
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
          onMouseUp={() => setActiveKeys(previous => new Set([...previous].filter(key => key !== midi)))}
          onMouseLeave={() => setActiveKeys(previous => new Set([...previous].filter(key => key !== midi)))}
          onTouchStart={event => { event.preventDefault(); void playKey(midi); }}
          onTouchEnd={() => setActiveKeys(previous => new Set([...previous].filter(key => key !== midi)))}
        >
          <small>{laptopKeyForMidi(midi)?.toUpperCase() ?? ''}</small>
          <span>{note}</span>
        </button>
        {hasBlackKey && (
          <button
            aria-label={midiToNote(midi + 1)}
            className={`${styles.blackKey} ${activeNote === midiToNote(midi + 1) ? styles.target : ''} ${wrongNote === midiToNote(midi + 1) ? styles.wrong : ''}`}
            onMouseDown={() => void playKey(midi + 1)}
            onMouseUp={() => setActiveKeys(previous => new Set([...previous].filter(key => key !== midi + 1)))}
            onTouchStart={event => { event.preventDefault(); void playKey(midi + 1); }}
            onTouchEnd={() => setActiveKeys(previous => new Set([...previous].filter(key => key !== midi + 1)))}
          >
            {laptopKeyForMidi(midi + 1)?.toUpperCase() ?? ''}
          </button>
        )}
      </div>,
    );
  }

  return (
    <section className={styles.keyboardSection}>
      <div className={styles.keyboardControls}>
        <button type="button" onClick={() => setStartOctave(octave => Math.max(2, octave - 1))}>← Lower</button>
        <strong>Octave {startOctave} · C{startOctave}–C{startOctave + 2}</strong>
        <button type="button" onClick={() => setStartOctave(octave => Math.min(5, octave + 1))}>Higher →</button>
      </div>
      <p className={styles.keyboardHint}>A S D F G H J K L ; ' = white keys · W E T Y U O P = black keys · Z/X shift octave</p>
      <div className={styles.keyboard} aria-label="Focus piano keyboard">{whiteKeys}</div>
    </section>
  );
}
