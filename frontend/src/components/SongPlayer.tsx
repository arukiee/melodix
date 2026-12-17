import { useEffect, useMemo, useRef, useState } from 'react';
import * as Tone from 'tone';
import { FocusKeyboard } from './Studio/FocusKeyboard';
import { noteFromMidi, type PianoNote } from '../services/pianoNotes';
import type { SongScore } from '../services/songScoring';
import { createRun, expireNotes, finishTimed, noteResults, playTimed, playWaiting, runScore, type NoteOutcome, type SongRun } from '../services/songRun';

export type SongNoteResults = Array<{ outcome: Exclude<NoteOutcome, 'pending'>; played?: string }>;
import { audioEngine } from '../services/audioEngine';
import { pingPracticeActivity } from '../services/practiceActivity';

export interface CourseSong {
  id: string;
  title: string;
  bpm: number;
  time_signature: { numerator: number; denominator: number };
  golden_midi: Array<{ midi: number; start_ms: number; duration_ms: number }>;
}

type Mode = 'standard' | 'slow' | 'wait';
type Phase = 'idle' | 'listening' | 'countin' | 'playing' | 'done';

const MODES: Array<{ id: Mode; label: string; hint: string }> = [
  { id: 'standard', label: 'Standard', hint: 'Full tempo. This run counts toward passing.' },
  { id: 'slow', label: 'Slow', hint: 'Two-thirds speed, for practice.' },
  { id: 'wait', label: 'Wait for me', hint: 'The song waits for each right key, for practice.' },
];
const TOLERANCES = [{ ms: 100, label: 'Strict' }, { ms: 150, label: 'Normal' }, { ms: 250, label: 'Relaxed' }];
const SLOW_FACTOR = 1.5;
const letter = (midi: number) => noteFromMidi(midi).name;
const MARK: Record<NoteOutcome, string> = { pending: '', correct: '✓', early: '✓ early', late: '✓ late', wrong: '✗', missed: '✗ missed' };

export function SongPlayer({ song, onScore, onProgress }: {
  onProgress: (fraction: number) => void;
  song: CourseSong;
  /** Called once per Standard run; practice runs (Slow, Wait) are scored on screen only. */
  onScore: (score: SongScore, notes: SongNoteResults) => void;
}) {
  const [mode, setMode] = useState<Mode>('wait');
  const [tolerance, setTolerance] = useState(150);
  const [phase, setPhase] = useState<Phase>('idle');
  const [previewIndex, setPreviewIndex] = useState(0);
  const [countIn, setCountIn] = useState(0);
  const [, setTick] = useState(0);
  const [feedback, setFeedback] = useState('');
  const [flash, setFlash] = useState<PianoNote | null>(null);
  const [practiceScore, setPracticeScore] = useState<SongScore | null>(null);
  const run = useRef<SongRun>(createRun([]));
  const startTime = useRef(0);
  const timers = useRef<number[]>([]);
  const synth = useRef<Tone.Synth | null>(null);
  const modeRef = useRef(mode);
  modeRef.current = mode;

  const factor = mode === 'slow' ? SLOW_FACTOR : 1;
  const notes = useMemo(() => song.golden_midi.map(note => ({ ...note, start_ms: note.start_ms * factor, duration_ms: note.duration_ms * factor })), [song, factor]);
  const beatMs = (60000 / song.bpm) * factor;
  const rerender = () => setTick(value => value + 1);

  const clearTimers = () => { timers.current.forEach(window.clearTimeout); timers.current.forEach(window.clearInterval); timers.current = []; };
  const stopTransport = () => { Tone.Transport.stop(); Tone.Transport.cancel(); };

  const finished = useRef(false);
  const finish = () => {
    if (finished.current) return;
    finished.current = true;
    clearTimers(); stopTransport();
    setPhase('done');
    if (modeRef.current !== 'wait') finishTimed(run.current, tolerance);
    const score = runScore(run.current);
    if (modeRef.current === 'standard') {
      onScore(score, noteResults(run.current).map(({ outcome, played }) => played === undefined ? { outcome } : { outcome, played: noteFromMidi(played).name }));
    }
    else setPracticeScore(score);
  };
  const finishRef = useRef(finish);
  finishRef.current = finish;

  const listenFirst = async () => {
    if (phase !== 'idle' && phase !== 'done') return;
    clearTimers(); setPreviewIndex(0); setFeedback('');
    setPhase('listening');
    await audioEngine.init();
    notes.forEach((note, i) => timers.current.push(window.setTimeout(() => {
      setPreviewIndex(i);
      audioEngine.playNote(noteFromMidi(note.midi).name, 1, note.duration_ms / 1000);
    }, note.start_ms)));
    const last = notes[notes.length - 1];
    timers.current.push(window.setTimeout(() => setPhase('idle'), (last ? last.start_ms + last.duration_ms : 0) + 300));
  };

  const start = async () => {
    if (!notes.length) return;
    clearTimers();
    run.current = createRun(notes);
    finished.current = false;
    setPracticeScore(null); setFeedback(''); setFlash(null);
    if (mode === 'wait') { setPhase('playing'); rerender(); return; }
    await Tone.start();
    stopTransport(); Tone.Transport.position = 0; Tone.Transport.bpm.value = song.bpm / factor;
    synth.current ??= new Tone.Synth().toDestination();
    Tone.Transport.scheduleRepeat(time => synth.current?.triggerAttackRelease('C6', '32n', time), '4n');
    Tone.Transport.start('+0.05');
    const beats = Math.max(1, song.time_signature?.numerator || 4);
    startTime.current = performance.now() + 50 + beats * beatMs;
    setPhase('countin'); setCountIn(beats);
    for (let beat = 1; beat < beats; beat += 1) timers.current.push(window.setTimeout(() => setCountIn(beats - beat), 50 + beat * beatMs));
    timers.current.push(window.setTimeout(() => setPhase('playing'), 50 + beats * beatMs));
    timers.current.push(window.setInterval(() => {
      const before = run.current.outcomes.filter(outcome => outcome === 'missed').length;
      const elapsed = performance.now() - startTime.current;
      expireNotes(run.current, elapsed, tolerance);
      const missed = run.current.outcomes.filter(outcome => outcome === 'missed').length;
      if (missed > before) {
        const index = run.current.outcomes.lastIndexOf('missed');
        setFeedback(`Missed: the note was ${letter(notes[index].midi)}.`);
      }
      const last = notes[notes.length - 1];
      if (elapsed >= last.start_ms + Math.max(last.duration_ms, tolerance)) finishRef.current();
      else if (missed > before) rerender();
    }, 50));
    rerender();
  };

  const playKey = (note: PianoNote, onset: number) => {
    if (phase !== 'playing' && (phase !== 'countin' || onset < startTime.current)) return;
    pingPracticeActivity();
    const current = run.current;
    const result = mode === 'wait'
      ? playWaiting(current, note.midi)
      : playTimed(current, note.midi, onset - startTime.current, tolerance);
    if (!result) return;
    const target = result.index >= 0 ? notes[result.index] : null;
    const messages: Record<string, string> = {
      correct: 'Correct!',
      early: 'Too early',
      late: 'A little late',
      wrong: target ? `That was ${letter(note.midi)}. The note is ${letter(target.midi)}.` : 'Not that key.',
    };
    setFeedback(result.index === -1 ? 'Too early: wait for the beat.' : messages[result.outcome] ?? '');
    if (mode === 'wait' && target?.midi === note.midi) setFeedback('Correct!');
    setFlash(result.outcome === 'wrong' && target?.midi !== note.midi ? note : null);
    if (mode === 'wait' && current.done) finishRef.current();
    rerender();
  };

  useEffect(() => () => {
    clearTimers(); stopTransport();
    synth.current?.dispose(); synth.current = null;
  }, []);

  const cursor = phase === 'listening' ? previewIndex : run.current.pointer;
  const current = notes[cursor];
  const busy = phase === 'listening' || phase === 'countin' || phase === 'playing';
  const counted = run.current.results.filter(result => result !== undefined).length;

  const progress = phase === 'listening' ? previewIndex + 1 : counted;
  useEffect(() => onProgress(progress / Math.max(notes.length, 1)), [progress, notes.length, onProgress]);

  return <section style={{ display: 'grid', gap: 14 }} aria-label="Song player">
    <h2>{phase === 'listening' ? 'Listen to the melody' : phase === 'playing' ? 'Your turn' : phase === 'countin' ? 'Get ready' : practiceScore ? 'Ready for the beat?' : 'Listen, then play'}</h2>
    <ol aria-label="Song notes" style={{ display: 'flex', flexWrap: 'wrap', gap: 8, listStyle: 'none', padding: 0, margin: 0 }}>
      {notes.map((note, index) => {
        const outcome: NoteOutcome = run.current.notes.length ? run.current.outcomes[index] : 'pending';
        const isCurrent = busy && index === cursor;
        const good = outcome === 'correct' || outcome === 'early' || outcome === 'late';
        const bad = outcome === 'wrong' || outcome === 'missed';
        return <li key={index} aria-current={isCurrent ? 'step' : undefined}
          aria-label={`Note ${index + 1}: ${letter(note.midi)}, ${Math.round(note.duration_ms / beatMs * 2) / 2} beats${outcome !== 'pending' ? `, ${outcome}` : ''}`}
          style={{
            minWidth: 44, padding: '8px 10px', borderRadius: 8, textAlign: 'center', fontWeight: 700,
            border: `2px solid ${isCurrent ? 'var(--accent-primary)' : good ? '#22c55e' : bad ? '#ef4444' : 'var(--border-color)'}`,
            background: isCurrent ? 'var(--bg-elevated)' : 'var(--bg-card)', opacity: outcome === 'pending' && !isCurrent && busy ? 0.75 : 1,
          }}>
          <div>{letter(note.midi)}</div>
          <div style={{ margin: '3px auto', background: 'currentColor', height: 3, borderRadius: 3, width: Math.min(44, 11 * note.duration_ms / beatMs) }} />
          <div style={{ fontSize: 11, fontWeight: 400, color: 'var(--text-secondary)' }}>{MARK[outcome] || `${Math.round(note.duration_ms / beatMs * 2) / 2} beat${Math.round(note.duration_ms / beatMs * 2) / 2 === 1 ? '' : 's'}`}</div>
        </li>;
      })}
    </ol>

    {!busy && <fieldset style={{ display: 'flex', flexWrap: 'wrap', gap: 16, border: 0, padding: 0, margin: 0 }}>
      <label>Mode{' '}
        <select value={mode} onChange={event => { setMode(event.target.value as Mode); setPhase('idle'); setPracticeScore(null); run.current = createRun([]); }}>
          {MODES.map(option => <option key={option.id} value={option.id}>{option.label}</option>)}
        </select>
      </label>
      {mode !== 'wait' && <label>Timing{' '}
        <select value={tolerance} onChange={event => setTolerance(Number(event.target.value))}>
          {TOLERANCES.map(option => <option key={option.ms} value={option.ms}>{option.label} (±{option.ms} ms)</option>)}
        </select>
      </label>}
    </fieldset>}
    {!busy && <p style={{ margin: 0, color: 'var(--text-secondary)' }}>{MODES.find(option => option.id === mode)?.hint}</p>}

    {!busy && <div className="playActions">
      <button type="button" onClick={listenFirst}>Listen first</button>
      <button className="next" type="button" onClick={() => void start()}>{phase === 'done' ? 'Play again' : 'Play now'}</button>
    </div>}

    <p role="status" aria-live="polite" style={{ margin: 0, minHeight: 24, fontWeight: 600 }}>
      {phase === 'countin' ? `Get ready… ${countIn}` : feedback || (phase === 'playing' ? `${counted}/${notes.length} notes played` : '')}
    </p>
    {practiceScore && <p role="status">Practice score: {practiceScore.score}/1000. Switch to Standard when you are ready to pass.</p>}

    <FocusKeyboard notes={[]} midiRange={{ start: 60, end: Math.max(72, ...notes.map(n => n.midi)) }}
      activeNote={busy && current ? noteFromMidi(current.midi) : undefined}
      wrongNote={flash}
      onNoteEvent={event => playKey(noteFromMidi(event.pitch), event.onset)} />
  </section>;
}
