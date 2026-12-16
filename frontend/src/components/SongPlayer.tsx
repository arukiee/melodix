import { useEffect, useMemo, useRef, useState } from 'react';
import * as Tone from 'tone';
import { FocusKeyboard } from './Studio/FocusKeyboard';
import { noteFromMidi, type PianoNote } from '../services/pianoNotes';
import type { SongScore } from '../services/songScoring';
import { createRun, expireNotes, noteResults, playTimed, playWaiting, runScore, type NoteOutcome, type SongRun } from '../services/songRun';

export type SongNoteResults = Array<{ outcome: Exclude<NoteOutcome, 'pending'>; played?: string }>;
import { playNote, stopAll, unlockAudio } from '../services/lessonAudio';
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
const letter = (midi: number) => noteFromMidi(midi).name.replace(/\d+$/, '');
const MARK: Record<NoteOutcome, string> = { pending: '', correct: '✓', early: '✓ early', late: '✓ late', wrong: '✗', missed: '✗ missed' };

export function SongPlayer({ song, onScore }: {
  song: CourseSong;
  /** Called once per Standard run; practice runs (Slow, Wait) are scored on screen only. */
  onScore: (score: SongScore, notes: SongNoteResults) => void;
}) {
  const [mode, setMode] = useState<Mode>('standard');
  const [tolerance, setTolerance] = useState(150);
  const [phase, setPhase] = useState<Phase>('idle');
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
    const score = runScore(run.current);
    if (modeRef.current === 'standard') {
      onScore(score, noteResults(run.current).map(({ outcome, played }) => played === undefined ? { outcome } : { outcome, played: noteFromMidi(played).name }));
    }
    else setPracticeScore(score);
  };
  const finishRef = useRef(finish);
  finishRef.current = finish;

  const listenFirst = () => {
    if (phase !== 'idle' && phase !== 'done') return;
    unlockAudio(); clearTimers();
    setPhase('listening');
    notes.forEach(note => timers.current.push(window.setTimeout(() => playNote(noteFromMidi(note.midi)), note.start_ms)));
    const last = notes[notes.length - 1];
    timers.current.push(window.setTimeout(() => setPhase('idle'), (last ? last.start_ms + last.duration_ms : 0) + 300));
  };

  const start = async () => {
    if (!notes.length) return;
    clearTimers(); stopAll();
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
      expireNotes(run.current, performance.now() - startTime.current, tolerance);
      const missed = run.current.outcomes.filter(outcome => outcome === 'missed').length;
      if (missed > before) {
        const index = run.current.outcomes.lastIndexOf('missed');
        setFeedback(`Missed: the note was ${letter(notes[index].midi)}.`);
      }
      if (run.current.done) finishRef.current();
      else if (missed > before) rerender();
    }, 50));
    rerender();
  };

  const playKey = (note: PianoNote) => {
    if (phase !== 'playing' && phase !== 'countin') return;
    pingPracticeActivity();
    const current = run.current;
    const result = mode === 'wait'
      ? playWaiting(current, note.midi)
      : playTimed(current, note.midi, performance.now() - startTime.current, tolerance);
    if (!result) return;
    const target = result.index >= 0 ? notes[result.index] : null;
    const messages: Record<string, string> = {
      correct: 'Correct!',
      early: 'Too early',
      late: 'A little late',
      wrong: target ? `That was ${letter(note.midi)}. The note is ${letter(target.midi)}.` : 'Not that key.',
    };
    setFeedback(result.index === -1 ? 'Too early: wait for the beat.' : messages[result.outcome] ?? '');
    setFlash(result.outcome === 'wrong' ? note : null);
    if (current.done) finishRef.current();
    rerender();
  };

  useEffect(() => () => {
    clearTimers(); stopTransport(); stopAll();
    synth.current?.dispose(); synth.current = null;
  }, []);

  const current = run.current.notes.length ? notes[run.current.pointer] : notes[0];
  const busy = phase === 'listening' || phase === 'countin' || phase === 'playing';
  const counted = run.current.results.filter(result => result !== undefined).length;

  return <section style={{ display: 'grid', gap: 14 }} aria-label="Song player">
    <ol aria-label="Song notes" style={{ display: 'flex', flexWrap: 'wrap', gap: 8, listStyle: 'none', padding: 0, margin: 0 }}>
      {notes.map((note, index) => {
        const outcome: NoteOutcome = run.current.notes.length ? run.current.outcomes[index] : 'pending';
        const isCurrent = busy && index === run.current.pointer;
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
          <div style={{ fontSize: 11, fontWeight: 400, color: 'var(--text-secondary)' }}>{MARK[outcome] || `${Math.round(note.duration_ms / beatMs * 2) / 2} beat${Math.round(note.duration_ms / beatMs * 2) / 2 === 1 ? '' : 's'}`}</div>
        </li>;
      })}
    </ol>

    <fieldset disabled={busy} style={{ display: 'flex', flexWrap: 'wrap', gap: 16, border: 0, padding: 0, margin: 0 }}>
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
    </fieldset>
    <p style={{ margin: 0, color: 'var(--text-secondary)' }}>{MODES.find(option => option.id === mode)?.hint}</p>

    <div style={{ display: 'flex', gap: 8, flexWrap: 'wrap' }}>
      <button type="button" disabled={busy} onClick={listenFirst}>{phase === 'listening' ? 'Playing the melody…' : 'Listen first'}</button>
      <button type="button" disabled={busy} onClick={() => void start()}>{phase === 'done' ? 'Play again' : 'Start song'}</button>
    </div>

    <p role="status" aria-live="polite" style={{ margin: 0, minHeight: 24, fontWeight: 600 }}>
      {phase === 'countin' ? `Get ready… ${countIn}` : feedback || (phase === 'playing' ? `${counted}/${notes.length} notes played` : '')}
    </p>
    {practiceScore && <p role="status">Practice score: {practiceScore.score}/1000. Switch to Standard when you are ready to pass.</p>}

    <FocusKeyboard notes={[]} midiRange={{ start: 60, end: 84 }}
      activeNote={busy && current ? noteFromMidi(current.midi) : undefined}
      wrongNote={flash}
      onNotePlay={() => undefined} onPianoNote={playKey} />
  </section>;
}
