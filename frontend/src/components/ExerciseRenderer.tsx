import { useEffect, useMemo, useRef, useState } from 'react';
import * as Tone from 'tone';
import { createClick } from '../services/clickSound';
import { FocusKeyboard } from './Studio/FocusKeyboard';
import { StaffNote } from './StaffNote';
import { playNote, stopAll } from '../services/lessonAudio';
import { noteFromMidi, noteFromName } from '../services/pianoNotes';

export interface Exercise {
  id: string;
  type: string;
  payload: Record<string, unknown>;
}

export interface ExerciseResult {
  correct: boolean;
  score_delta: number;
  played_note?: string;
  tap_errors_ms?: number[];
  retryable?: boolean;
  response_time_ms?: number | null;
}

export function ExerciseRenderer({ exercise, onComplete }: { exercise: Exercise; onComplete: (result: ExerciseResult) => void }) {
  const payload = exercise.payload;
  const targetMidi = Number(payload.target_midi ?? 60);
  const options = Array.isArray(payload.options) ? payload.options.map(Number) : [targetMidi, 62, 64, 65];
  const [flash, setFlash] = useState<number | null>(null);
  const [order, setOrder] = useState<number[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [started, setStarted] = useState(false);
  const [taps, setTaps] = useState<number[]>([]);
  const startAt = useRef(0);
  const tapsRef = useRef<number[]>([]);
  const [completed, setCompleted] = useState(false);
  const [wrong, setWrong] = useState(false);
  const finishTimer = useRef<number | null>(null);
  const previews = useRef<number[]>([]);
  // Response time runs from when the exercise appeared, or from the last time its sound was played.
  const promptAt = useRef(performance.now());
  const elapsedMs = () => Math.round(performance.now() - promptAt.current);
  const notesToOrder = useMemo(() => Array.isArray(payload.notes) ? payload.notes.map(Number) : [], [payload.notes]);
  const pattern = Array.isArray(payload.pattern_beats) ? payload.pattern_beats as Array<number | null> : [];
  const bpm = Number(payload.bpm ?? 100);
  const requiredTaps = pattern.filter(beat => beat !== null).length;

  useEffect(() => () => {
    if (finishTimer.current !== null) window.clearTimeout(finishTimer.current);
    Tone.Transport.stop(); Tone.Transport.cancel();
    previews.current.forEach(window.clearTimeout);
    stopAll();
  }, []);

  useEffect(() => {
    if (exercise.type === 'pitch_order') setOrder([...notesToOrder].reverse());
  }, [exercise.id, exercise.type, notesToOrder]);

  const finish = (result: ExerciseResult) => {
    if (completed) return;
    setCompleted(true);
    // Rhythm taps are timed per beat in tap_errors_ms, so they have no single response time.
    onComplete(result.tap_errors_ms ? result : { ...result, response_time_ms: elapsedMs() });
  };
  const earNote = String(payload.correct_note ?? 'C4');
  const earOptions = Array.isArray(payload.options) ? payload.options.map(String) : [];
  const playEarNote = async () => {
    const note = noteFromName(earNote);
    if (note) await playNote(note);
    promptAt.current = performance.now();
  };
  useEffect(() => {
    if (exercise.type === 'ear_identify') void playEarNote();
  // Play once when this exercise mounts; the button remains available for replay.
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [exercise.id]);
  const noteAnswer = (midi: number) => {
    const correct = midi === targetMidi;
    setFlash(midi);
    setWrong(!correct);
    finish({ correct, score_delta: correct ? 1000 : 0, played_note: noteFromMidi(midi).name });
  };

  if (exercise.type === 'ear_identify') return <div>
    <p>Listen to the note, then choose its name.</p>
    <button type="button" onClick={() => void playEarNote()}>Play Note</button>
    <div style={{ display: 'flex', gap: 12, marginTop: 16 }}>
      {earOptions.map(note => <button key={note} type="button" disabled={completed}
        onClick={() => {
          const correct = note.toUpperCase() === earNote.toUpperCase();
          onComplete({ correct, score_delta: correct ? 1000 : 0, played_note: note, retryable: !correct, response_time_ms: elapsedMs() });
          if (correct) setCompleted(true);
          else setWrong(true);
        }}>{note.replace(/\d+$/, '')}</button>)}
    </div>
    {wrong && <div role="status" aria-live="polite"><p>That was {earOptions.find(note => note.toUpperCase() !== earNote.toUpperCase())}. The note was {earNote}. Try again.</p><StaffNote midi={noteFromMidi(Number(payload.target_midi ?? 60)).midi} /></div>}
    {completed && <p role="status">That's {earNote.replace(/\d+$/, '')}.</p>}
  </div>;

  const moveCard = (from: number, to: number) => setOrder(previous => {
    const next = [...previous]; const [card] = next.splice(from, 1); next.splice(to, 0, card); return next;
  });

  const startRhythm = async () => {
    await Tone.start();
    Tone.Transport.stop(); Tone.Transport.cancel(); Tone.Transport.position = 0; Tone.Transport.bpm.value = bpm;
    const click = createClick();
    const id = Tone.Transport.scheduleRepeat(time => click.triggerAttackRelease('C6', '32n', time), '4n');
    Tone.Transport.start('+0.2');
    startAt.current = performance.now() + 200;
    tapsRef.current = [];
    setStarted(true); setTaps([]);
    const span = pattern.reduce<number>((sum, beat) => sum + (beat ?? 1), 0) * 60000 / bpm;
    finishTimer.current = window.setTimeout(() => {
      Tone.Transport.clear(id); Tone.Transport.stop(); click.dispose();
      setStarted(false);
      const times: number[] = [];
      let elapsed = 0;
      for (const beat of pattern) { if (beat !== null) times.push(elapsed); elapsed += beat ?? 1; }
      const errors = times.map((time, index) => tapsRef.current[index] === undefined ? 999 : Math.round(tapsRef.current[index] - (startAt.current + time * 60000 / bpm))); // the server takes whole ms
      const score = errors.length ? Math.round(1000 * errors.filter(error => Math.abs(error) <= Number(payload.tolerance_ms ?? 100)).length / errors.length) : 0;
      finish({ correct: score === 1000, score_delta: score, played_note: score === 1000 ? 'in time' : 'out of time', tap_errors_ms: errors });
    }, span + 700);
  };

  const tap = () => setTaps(previous => {
    if (previous.length >= requiredTaps) return previous;
    const next = [...previous, performance.now()];
    tapsRef.current = next;
    return next;
  });

  const playOrderNotes = () => {
    previews.current.forEach(window.clearTimeout);
    promptAt.current = performance.now();
    previews.current = [...notesToOrder].reverse().map((midi, index) =>
      window.setTimeout(() => void playNote(noteFromMidi(midi), 0.25), index * 550));
  };

  if (exercise.type === 'locate_note') return <div><StaffNote midi={targetMidi} /><p>Tap the note shown on the staff.</p>
    <FocusKeyboard notes={[]} midiRange={{ start: 60, end: Math.max(72, targetMidi) }} activeNote={flash && !wrong ? noteFromMidi(flash) : undefined} wrongNote={wrong && flash ? noteFromMidi(flash) : null} onNotePlay={() => undefined} onPianoNote={note => noteAnswer(note.midi)} /></div>;

  if (exercise.type === 'note_match') {
    // Letters first: beginners name C-G on the staff; octave numbers come later in the course.
    const lettersOnly = !payload.show_octave;
    const target = noteFromMidi(targetMidi);
    const choices = lettersOnly
      ? [0, 2, 4, 5, 7, 9, 11].map(step => targetMidi - (targetMidi % 12) + step)
          .filter(midi => midi !== targetMidi).slice(0, 3).concat(targetMidi).sort((a, b) => a - b)
      : options;
    return <div><StaffNote midi={targetMidi} /><p>Which note is shown?</p>
      <div role="group" aria-label="Note names" style={{ display: 'flex', flexWrap: 'wrap', gap: 12, marginTop: 16 }}>{choices.map((midi, index) => {
        const name = noteFromMidi(midi).name;
        const shown = lettersOnly ? name.replace(/\d+$/, '') : name;
        const mark = flash === midi ? (midi === targetMidi ? ' ✓' : ' ✗') : '';
        return <button key={`${midi}-${index}`} type="button" disabled={completed} onClick={() => noteAnswer(midi)}
          aria-label={`${shown}${mark ? (midi === targetMidi ? ', correct' : ', wrong') : ''}`}
          style={{ minWidth: 88, padding: '12px 20px', border: `2px solid ${mark ? (midi === targetMidi ? '#16a34a' : '#dc2626') : 'var(--border-hover)'}`, borderRadius: 12, background: 'var(--bg-elevated)', color: 'var(--text-primary)', fontSize: 16, fontWeight: 600 }}>{shown}{mark}</button>;
      })}</div>
      {completed && <p role="status">{wrong ? `Not quite. This note is ${lettersOnly ? target.name.replace(/\d+$/, '') : target.name}.` : 'Correct!'}</p>}</div>;
  }

  if (exercise.type === 'rhythm_tap') return <div><h3>Tap this rhythm</h3><p style={{ fontSize: 30 }}>{pattern.map((beat, index) => <span key={index} style={{ marginRight: 14 }}>{beat === null ? '𝄽' : beat === 2 ? '𝅗𝅥' : beat === .5 ? '♪' : '♩'}</span>)}</p>
    {!started ? <button onClick={() => void startRhythm()}>Start metronome · {bpm} BPM</button> : <button onClick={tap}>Tap · {taps.length + 1}/{requiredTaps}</button>}</div>;

  if (exercise.type === 'pitch_order') return <div><h3>Order from lowest to highest</h3><button onClick={() => void playOrderNotes()}>Play notes</button><ol>{order.map((midi, index) => <li key={`${midi}-${index}`} draggable onDragStart={event => event.dataTransfer.setData('text/plain', String(index))}
      onDragOver={event => event.preventDefault()} onDrop={event => moveCard(Number(event.dataTransfer.getData('text/plain')), index)}>
      <button aria-label={`Move ${noteFromMidi(midi).name} up`} onClick={() => index > 0 && moveCard(index, index - 1)}>↑</button> {noteFromMidi(midi).name}
      <button aria-label={`Move ${noteFromMidi(midi).name} down`} onClick={() => index < order.length - 1 && moveCard(index, index + 1)}>↓</button></li>)}</ol>
    <button onClick={() => { const correct = order.join(',') === [...notesToOrder].sort((a, b) => a - b).join(','); finish({ correct, score_delta: correct ? 1000 : 0, played_note: order.join(',') }); }}>Check order</button></div>;

  if (exercise.type === 'create_note') return <div><h3>Place a quarter note on {noteFromMidi(targetMidi).name}</h3>
    <p>Click or tap a line or space, drag the note there, or use the arrow keys and Enter.</p>
    <div style={{ marginBottom: 12 }}><span draggable onDragStart={event => event.dataTransfer.setData('text/plain', 'quarter')}
      style={{ display: 'inline-block', padding: '6px 12px', borderRadius: 8, border: '1px solid var(--border-hover)', cursor: 'grab' }}>♩ Quarter note</span></div>
    <StaffNote midi={selected ?? undefined} answer={selected === null ? undefined : targetMidi}
      onPlace={midi => { setSelected(midi); const correct = midi === targetMidi; setWrong(!correct); finish({ correct, score_delta: correct ? 1000 : 0, played_note: noteFromMidi(midi).name }); }} />
    {selected !== null && <p role="status">{selected === targetMidi ? '✓ Correct!' : `✗ That is ${noteFromMidi(selected).name}. ${noteFromMidi(targetMidi).name} goes where the green note is.`}</p>}</div>;

  return <p role="alert">Unsupported exercise type: {exercise.type}</p>;
}
