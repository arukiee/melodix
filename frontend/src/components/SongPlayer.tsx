import { useEffect, useMemo, useRef, useState } from 'react';
import * as Tone from 'tone';
import { FocusKeyboard } from './Studio/FocusKeyboard';
import { noteFromMidi, type PianoNote } from '../services/pianoNotes';
import type { SongScore } from '../services/songScoring';
import { cueAt, restAfter, canFinishTimed, createRun, expireNotes, finishTimed, releaseTimed, playTimed, playWaiting, runScore, type NoteOutcome, type SongRun } from '../services/songRun';

export type SongNoteResults = Array<{ outcome: Exclude<NoteOutcome, 'pending'>; played?: string; hold?: 'ok' | 'short' | 'long' | null }>;
import { audioEngine } from '../services/audioEngine';
import { courseApi, type StandardPerformance } from '../api/course';
import { pingPracticeActivity } from '../services/practiceActivity';

export interface CourseSong {
  id: string;
  title: string;
  bpm: number;
  time_signature: { numerator: number; denominator: number };
  golden_midi: Array<{ midi: number; start_ms: number; duration_ms: number }>;
}

type Mode = 'standard' | 'slow' | 'wait';
type Phase = 'starting' | 'idle' | 'listening' | 'countin' | 'playing' | 'done';

const MODES: Array<{ id: Mode; label: string; hint: string }> = [
  { id: 'standard', label: 'Standard', hint: 'Full tempo. This run counts toward passing.' },
  { id: 'slow', label: 'Slow', hint: 'Two-thirds speed, for practice.' },
  { id: 'wait', label: 'Wait for me', hint: 'The song waits for each right key, for practice.' },
];
const TOLERANCES = [{ ms: 100, label: 'Strict' }, { ms: 150, label: 'Normal' }, { ms: 250, label: 'Relaxed' }];
const SLOW_FACTOR = 1.5;
const letter = (midi: number) => noteFromMidi(midi).name;
const MARK: Record<NoteOutcome, string> = { pending: '', correct: '✓', early: '✓ early', late: '✓ late', wrong: '✗', missed: '✗ missed' };

export function SongPlayer({ song, lessonSlug, phrases, onFinish, onProgress }: {
  lessonSlug: string;
  phrases?: number[];
  onProgress: (fraction: number) => void;
  song: CourseSong & { version: string };
  /** Called once per Standard run; practice runs (Slow, Wait) are scored on screen only. */
  onFinish: (performance: StandardPerformance) => void;
}) {
  const [mode, setMode] = useState<Mode>('wait');
  const [tolerance, setTolerance] = useState(150);
  const [phase, setPhase] = useState<Phase>('idle');
  const [cue, setCue] = useState({ index: -1, sounding: false });
  const [countIn, setCountIn] = useState(0);
  const [, setTick] = useState(0);
  const [feedback, setFeedback] = useState('');
  const [flash, setFlash] = useState<PianoNote | null>(null);
  const [practiceScore, setPracticeScore] = useState<SongScore | null>(null);
  const run = useRef<SongRun>(createRun([]));
  const takeId = useRef('');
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
    if (modeRef.current === 'standard') {
      if (!run.current.presses.length) {
        setFeedback('No keys were played. Nothing was saved. Play again when ready.');
        return;
      }
      onFinish({
        take_id: takeId.current,
        elapsed_ms: performance.now() - startTime.current,
        presses: run.current.presses.map(({ pitch, time, duration }, id) => ({
          id, pitch, down_ms: time * 1000, up_ms: duration === undefined ? null : (time + duration) * 1000,
        })),
      });
    } else {
      if (modeRef.current === 'slow') finishTimed(run.current, tolerance);
      setPracticeScore(runScore(run.current));
    }
  };
  const finishRef = useRef(finish);
  finishRef.current = finish;

  const followScore = (origin: number, listen: boolean) => {
    const update = () => {
      const next = cueAt(notes, performance.now() - origin);
      setCue(previous => previous.index === next.index && previous.sounding === next.sounding ? previous : next);
    };
    update();
    timers.current.push(window.setInterval(update, 12));
    if (!listen) return;
    for (const note of notes) {
      timers.current.push(window.setTimeout(() => {
        audioEngine.playNote(letter(note.midi), 1, note.duration_ms / 1000);
      }, origin + note.start_ms - performance.now()));
    }
    const last = notes[notes.length - 1];
    timers.current.push(window.setTimeout(() => {
      clearTimers(); setPhase('idle');
    }, origin + last.start_ms + last.duration_ms - performance.now()));
  };

  const listenFirst = async () => {
    if (!notes.length || (phase !== 'idle' && phase !== 'done')) return;
    clearTimers(); setCue({ index: -1, sounding: false }); setFeedback(''); setFlash(null);
    setPhase('listening');
    await audioEngine.init();
    if (!mounted.current) return;
    followScore(performance.now(), true);
  };

  const start = async () => {
    if (!notes.length) return;
    clearTimers();
    run.current = createRun(notes);
    finished.current = false;
    setPracticeScore(null); setFeedback(''); setFlash(null);
    if (mode === 'wait') { setPhase('playing'); rerender(); return; }
    setPhase('starting');
    try {
      await audioEngine.init();
      if (mode === 'standard') takeId.current = await courseApi.startStandard(lessonSlug, song.version, tolerance);
    } catch {
      setFeedback('Could not start. Check your connection or reload the lesson and try again.');
      setPhase('idle');
      return;
    }
    if (!mounted.current) return;
    stopTransport(); Tone.Transport.position = 0; Tone.Transport.bpm.value = song.bpm / factor;
    synth.current ??= new Tone.Synth().toDestination();
    Tone.Transport.scheduleRepeat(time => synth.current?.triggerAttackRelease('C6', '32n', time), '4n');
    const firstClick = Tone.immediate() + 0.15;
    Tone.Transport.start(firstClick);
    const leadMs = (firstClick - Tone.immediate()) * 1000;
    const beats = Math.max(1, song.time_signature?.numerator || 4);
    startTime.current = performance.now() + leadMs + beats * beatMs;
    followScore(startTime.current, false);
    setPhase('countin'); setCountIn(0);
    const last = notes[notes.length - 1];
    Tone.Transport.stop(firstClick + (beats * beatMs + last.start_ms + last.duration_ms) / 1000);

    for (let beat = 0; beat < beats; beat += 1) timers.current.push(window.setTimeout(() => setCountIn(beats - beat), leadMs + beat * beatMs));
    timers.current.push(window.setTimeout(() => setPhase('playing'), leadMs + beats * beatMs));
    timers.current.push(window.setInterval(() => {
      const before = run.current.outcomes.filter(outcome => outcome === 'missed').length;
      const elapsed = performance.now() - startTime.current;
      expireNotes(run.current, elapsed, tolerance);
      const missed = run.current.outcomes.filter(outcome => outcome === 'missed').length;
      if (missed > before) {
        const index = run.current.outcomes.lastIndexOf('missed');
        setFeedback(`Missed: the note was ${letter(notes[index].midi)}.`);
      }
      if (canFinishTimed(run.current, elapsed, tolerance)) finishRef.current();
      else if (missed > before) rerender();
    }, 50));
    rerender();
  };

  const playKey = (note: PianoNote, onset: number) => {
    if (phase !== 'playing' && (phase !== 'countin' || onset < startTime.current - tolerance)) return;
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

  const mounted = useRef(true);
  useEffect(() => {
    mounted.current = true;
    return () => {
      mounted.current = false;
      clearTimers(); stopTransport();
      synth.current?.dispose(); synth.current = null;
    };
  }, []);

  const clocked = phase === 'listening' || (phase === 'playing' && mode !== 'wait');
  const cursor = clocked ? cue.index : phase === 'countin' ? 0 : run.current.pointer;
  const resting = clocked && cursor >= 0 && !cue.sounding && restAfter(notes, cursor) > 0;
  const current = phase === 'countin' || (clocked && !cue.sounding) ? undefined : notes[cursor];
  let first = 0;
  let phrase = 0;
  // Keep the full timeline for scoring, even when only one phrase fits above the piano.
  const windowed = phrases?.length && phrases.reduce((a, b) => a + b, 0) === notes.length;
  if (windowed) {
    while (phrase + 1 < phrases.length && first + phrases[phrase] <= cursor) first += phrases[phrase++];
  }
  const visible = windowed ? notes.slice(first, first + phrases[phrase]) : notes;
  const busy = phase === 'starting' || phase === 'listening' || phase === 'countin' || phase === 'playing';
  const counted = run.current.results.filter(result => result !== undefined).length;

  const progress = phase === 'listening' ? cue.index + 1 : counted;
  useEffect(() => onProgress(progress / Math.max(notes.length, 1)), [progress, notes.length, onProgress]);

  return <section style={{ display: 'grid', gap: 14 }} aria-label="Song player">
    <h2>{phase === 'starting' ? 'Preparing…' : phase === 'listening' ? 'Listen to the melody' : phase === 'playing' ? 'Your turn' : phase === 'countin' ? 'Get ready' : practiceScore ? 'Ready for the beat?' : 'Listen, then play'}</h2>
    {windowed && <small>Phrase {phrase + 1} / {phrases.length}</small>}
    <ol aria-label="Song notes" style={{ display: 'flex', flexWrap: 'wrap', gap: 8, listStyle: 'none', padding: 0, margin: 0 }}>
      {visible.map((note, position) => {
        const index = first + position;
        const outcome: NoteOutcome = run.current.notes.length ? run.current.outcomes[index] : 'pending';
        const isCurrent = busy && !!current && index === cursor;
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
          {restAfter(notes, index) > 0 && <small>Rest {restAfter(notes, index) / beatMs} beat after</small>}
          <div style={{ margin: '3px auto', background: 'currentColor', height: 3, borderRadius: 3, width: Math.min(44, 11 * note.duration_ms / beatMs) }} />
          <div style={{ fontSize: 11, fontWeight: 400, color: 'var(--text-secondary)' }}>{MARK[outcome]} {`${Math.round(note.duration_ms / beatMs * 2) / 2} beat${Math.round(note.duration_ms / beatMs * 2) / 2 === 1 ? '' : 's'}`}</div>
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
      {phase === 'countin' ? (countIn ? `Get ready… ${countIn}` : 'Get ready') : resting ? 'Rest · release the keys' : feedback || (phase === 'playing' ? `${counted}/${notes.length} notes played` : '')}
    </p>
    {practiceScore && <p role="status">Practice score: {practiceScore.score}/1000. Switch to Standard when you are ready to pass.</p>}

    <FocusKeyboard notes={[]} midiRange={{ start: 60, end: Math.max(72, ...notes.map(n => n.midi)) }}
      activeNote={busy && current ? noteFromMidi(current.midi) : undefined}
      wrongNote={flash}
      onRelease={pitch => {
        if ((phase !== 'playing' && phase !== 'countin') || mode === 'wait') return;
        const hold = releaseTimed(run.current, pitch, performance.now() - startTime.current);
        if (hold === 'short') setFeedback('Hold the key for the full bar.');
        if (hold === 'long') setFeedback('Release at the end of the bar.');
      }}
      onNoteEvent={event => playKey(noteFromMidi(event.pitch), event.onset)} />
  </section>;
}
