import React, { useEffect, useMemo, useRef, useState } from 'react';
import { audioEngine } from '../../services/audioEngine';
import { noteEvent, type NoteEvent } from '../../services/inputSource';
import {
  BLACK_LAPTOP_KEYS, BLACK_PITCH_CLASSES, WHITE_LAPTOP_KEYS,
  noteForKeyboardKey, noteFromMidi, noteFromName, whiteNotesInRange, type PianoNote,
} from '../../services/pianoNotes';
import { InstrumentInput } from './InstrumentInput';
import styles from './FocusKeyboard.module.css';

interface FocusKeyboardProps {
  notes: string[];
  screenOnly?: boolean;
  instruments?: boolean;
  melody?: boolean;
  onRelease?: (pitch: number) => void;
  midiRange?: { start: number; end: number };
  /** Only these keys sound and answer; the rest are shown greyed out. */
  playableNotes?: string[];
  activeNote?: string | PianoNote;
  wrongNote?: string | PianoNote | null;
  onNotePlay?: (note: string) => void;
  onPianoNote?: (note: PianoNote) => void;
  onNoteEvent?: (event: NoteEvent) => void;
}

export function FocusKeyboard({ notes, instruments, melody, onRelease, screenOnly, activeNote, wrongNote, onNotePlay, onPianoNote, onNoteEvent, hideNoteLabels = false, midiRange, playableNotes }: FocusKeyboardProps & { hideNoteLabels?: boolean }) {
  const [activeKeys, setActiveKeys] = useState<Set<number>>(new Set());
  const [startMidi, setStartMidi] = useState(60);
  const eventRef = useRef(onNoteEvent);
  eventRef.current = onNoteEvent;
  const onNotePlayRef = useRef(onNotePlay);
  onNotePlayRef.current = onNotePlay;
  const onPianoNoteRef = useRef(onPianoNote);
  onPianoNoteRef.current = onPianoNote;
  const active = typeof activeNote === 'string' ? noteFromName(activeNote) : activeNote;
  const wrong = typeof wrongNote === 'string' ? noteFromName(wrongNote) : wrongNote;
  const playable = useMemo(() => playableNotes && new Set(playableNotes.map(name => noteFromName(name)?.midi)), [playableNotes]);
  const locked = (midi: number) => !!playable && !playable.has(midi);
  const range = useMemo(() => {
    if (midiRange) return midiRange;
    if (!instruments || !notes.length) return { start: startMidi, end: startMidi + 12 };
    const pitches = notes.map(note => noteFromName(note)?.midi ?? 60);
    const start = Math.floor(Math.min(...pitches) / 12) * 12;
    return { start, end: Math.min(127, Math.max(start + 12, Math.max(...pitches) + 1)) };
  }, [instruments, midiRange, notes, startMidi]);

  useEffect(() => {
    if (active && !midiRange && !instruments) setStartMidi(Math.max(36, Math.min(84, Math.floor(active.midi / 12) * 12)));
  }, [active, midiRange, instruments]);
  const keyMap = useMemo(() => {
    const keys = [...WHITE_LAPTOP_KEYS, ...BLACK_LAPTOP_KEYS.filter((key): key is string => key !== null)];
    const map: Record<string, PianoNote> = {};
    keys.forEach(key => {
      const note = noteForKeyboardKey(key, range.start, range.end);
      if (note && !(playable && !playable.has(note.midi))) map[key] = note;
    });
    return map;
  }, [playable, range.end, range.start]);
  const laptopKeyForMidi = (midi: number) => screenOnly ? undefined : Object.entries(keyMap).find(([, mapped]) => mapped.midi === midi)?.[0];

  const voices = useRef(new Map<number, () => void>());
  const releaseKey = (pitch: number) => {
    voices.current.get(pitch)?.();
    voices.current.delete(pitch);
    setActiveKeys(keys => new Set([...keys].filter(key => key !== pitch)));
    onRelease?.(pitch);
  };
  useEffect(() => {
    const held = voices.current;
    const silence = () => {
      held.forEach(stop => stop());
      held.clear();
      setActiveKeys(new Set());
    };
    window.addEventListener('blur', silence);
    return () => { window.removeEventListener('blur', silence); held.forEach(stop => stop()); held.clear(); };
  }, []);

  const playKey = async (note: PianoNote, event = noteEvent(note.name, note.midi, 100, 'on_screen')) => {
    if (locked(note.midi)) return;
    // Mark the key pressed before awaiting audio: a quick tap's keyup can land during init and would leave it stuck.
    setActiveKeys(previous => new Set(previous).add(note.midi));
    onPianoNoteRef.current?.(note);
    eventRef.current?.(event);
    if (event.source === 'microphone') {
      window.setTimeout(() => setActiveKeys(keys => new Set([...keys].filter(key => key !== note.midi))), 180);
      return;
    }
    voices.current.get(note.midi)?.();
    let released = false;
    voices.current.set(note.midi, () => { released = true; });
    if (!audioEngine.isInitialized()) await audioEngine.init();
    const voice = audioEngine.playNote(note.name, event.source === 'midi' ? event.velocity / 127 : 1, released ? 0.12 : 12);
    if (!released && voice) {
      const minimum = performance.now() + 90;
      voices.current.set(note.midi, () => window.setTimeout(() => voice.stop(), Math.max(0, minimum - performance.now())));
    }
    onNotePlayRef.current?.(note.name);
  };

  useEffect(() => {
    if (screenOnly) return;
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.repeat || event.metaKey || event.ctrlKey || event.altKey ||
          (event.target instanceof HTMLElement && event.target.closest('input,textarea,select,[contenteditable]'))) return;
      const key = event.key.toLowerCase();
      const note = keyMap[key];
      if (note && !activeKeys.has(note.midi)) void playKey(note);
    };
    const handleKeyUp = (event: KeyboardEvent) => {
      if ((event.key === ' ' || event.key === 'Enter') && event.target instanceof HTMLButtonElement) {
        const pressed = noteFromName(event.target.getAttribute('aria-label')?.split(',')[0] ?? '');
        if (pressed) releaseKey(pressed.midi);
      }
      const note = keyMap[event.key.toLowerCase()];
      if (note) releaseKey(note.midi);
    };
    window.addEventListener('keydown', handleKeyDown);
    window.addEventListener('keyup', handleKeyUp);
    return () => {
      window.removeEventListener('keydown', handleKeyDown);
      window.removeEventListener('keyup', handleKeyUp);
    };
  }, [activeKeys, keyMap, screenOnly]);

  const whiteKeys = whiteNotesInRange(range.start, range.end).map(note => {
    const midi = note.midi;
    const blackNote = midi + 1 <= range.end && BLACK_PITCH_CLASSES.has((midi + 1) % 12) ? noteFromMidi(midi + 1) : null;
    return (
      <div className={styles.keyWrap} key={midi}>
        <button
          type="button"
          aria-label={`${note.name}${active?.midi === note.midi ? ', target note' : ''}${wrong?.midi === note.midi ? ', wrong key' : ''}`}
          disabled={locked(midi)}
          className={`${styles.whiteKey} ${locked(midi) ? styles.locked : ''} ${active?.midi === note.midi ? styles.target : ''} ${wrong?.midi === note.midi ? styles.wrong : ''} ${activeKeys.has(midi) ? styles.pressed : ''}`}
          onMouseDown={() => void playKey(note)}
          onKeyDown={event => { if ((event.key === 'Enter' || event.key === ' ') && !event.repeat) { event.preventDefault(); event.stopPropagation(); void playKey(note); } }}
          onMouseUp={() => releaseKey(midi)}
          onMouseLeave={event => { if (event.buttons) releaseKey(midi); }}
          onTouchStart={event => { event.preventDefault(); void playKey(note); }}
          onTouchEnd={() => releaseKey(midi)}
          onTouchCancel={() => releaseKey(midi)}
        >
          <small>{laptopKeyForMidi(midi)?.toUpperCase() ?? ''}</small>
          {/* A limited keyboard is the course pilot, which shows letter names only. */}
          {!hideNoteLabels && <span>{playable ? note.name.replace(/\d+$/, '') : note.name}</span>}
        </button>
        {blackNote && (
          <button
            type="button"
            aria-label={blackNote.name}
            onKeyDown={event => { if ((event.key === 'Enter' || event.key === ' ') && !event.repeat) { event.preventDefault(); event.stopPropagation(); void playKey(blackNote); } }}
            disabled={locked(blackNote.midi)}
            className={`${styles.blackKey} ${locked(blackNote.midi) ? styles.locked : ''} ${activeKeys.has(blackNote.midi) ? styles.pressed : ''} ${active?.midi === blackNote.midi ? styles.target : ''} ${wrong?.midi === blackNote.midi ? styles.wrong : ''}`}
            onMouseDown={() => void playKey(blackNote)}
            onMouseUp={() => releaseKey(blackNote.midi)}
            onMouseLeave={event => { if (event.buttons) releaseKey(blackNote.midi); }}
            onTouchStart={event => { event.preventDefault(); void playKey(blackNote); }}
            onTouchEnd={() => releaseKey(blackNote.midi)}
            onTouchCancel={() => releaseKey(blackNote.midi)}
          >
            {laptopKeyForMidi(blackNote.midi)?.toUpperCase() ?? ''}
          </button>
        )}
      </div>
    );
  });

  return (
    <section className={styles.keyboardSection}>
      {instruments && <InstrumentInput melody={!!melody}
        onEvent={event => void playKey(noteFromMidi(event.pitch), event)}
        onRelease={releaseKey} />}
      {!screenOnly && <p className={styles.keyboardHint}>{playable
        ? Object.entries(keyMap).sort(([, a], [, b]) => a.midi - b.midi).map(([key, note]) => hideNoteLabels ? key.toUpperCase() : `${key.toUpperCase()} = ${note.name.replace(/\d+$/, '')}`).join(' · ')
        : "A S D F G H J K L ; ' = white keys · W E T Y U O P = black keys"}</p>}
      <div className={styles.keyboard} aria-label="Focus piano keyboard">{whiteKeys}</div>
    </section>
  );
}
