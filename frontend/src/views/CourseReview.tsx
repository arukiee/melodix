import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { courseApi, type CourseReview as ReviewPlan } from '../api/course';
import { ExerciseRenderer, type ExerciseResult } from '../components/ExerciseRenderer';
import { FocusKeyboard } from '../components/Studio/FocusKeyboard';
import { playNote, stopAll, unlockAudio } from '../services/lessonAudio';
import { noteFromMidi, noteFromName } from '../services/pianoNotes';
import { usePracticeClock } from '../hooks/usePracticeClock';

export function CourseReview() {
  const [plan, setPlan] = useState<ReviewPlan | null>(null);
  const [index, setIndex] = useState(0);
  const [error, setError] = useState(false);
  const [busy, setBusy] = useState(false);
  const [saved, setSaved] = useState<boolean | null>(null);
  const [pending, setPending] = useState<ExerciseResult | null>(null);
  const round = plan?.rounds[index];
  const target = round && round.target !== 'rhythm' ? noteFromName(round.target) : null;
  const midi = target?.midi;
  usePracticeClock(!!round);

  const load = () => {
    setError(false);
    courseApi.startReview().then(setPlan).catch(() => setError(true));
  };
  useEffect(load, []);
  useEffect(() => {
    const note = midi === undefined ? null : noteFromMidi(midi);
    if (note) playNote(note);
    return () => stopAll();
  }, [index, midi]);

  const save = async (answer: ExerciseResult) => {
    if (!plan?.token || busy || saved !== null) return;
    setError(false);
    setBusy(true);
    setPending(answer);
    try {
      const result = await courseApi.answerReview(plan.token, index, answer.played_note ?? '', answer.tap_errors_ms);
      setSaved(result.correct);
      setPending(null);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  };
  const submitNote = (name: string) => { void save({ played_note: name, correct: false, score_delta: 0 }); };

  if (!plan) return error
    ? <section><p role="alert">Your review could not be loaded</p><button onClick={load}>Retry</button></section>
    : <p role="status">Loading your review…</p>;
  if (!plan.rounds.length) return <section><p role="status">Nothing to review right now</p><Link to="/course">Back to course</Link></section>;
  if (!round) return <section><h1>Review complete</h1><Link to="/course">Back to course</Link></section>;

  const octaveStart = midi === undefined ? 60 : Math.min(120, Math.floor(midi / 12) * 12);
  return (
    <div style={{ maxWidth: 900, margin: '0 auto' }}>
      <Link to="/course">Back to course</Link>
      <h1>Review</h1>
      <h2>{round.label}</h2>
      <p>Round {index + 1} of {plan.rounds.length}</p>
      {saved === null && (round.type === 'rhythm_tap'
        ? <ExerciseRenderer key={index} exercise={{ id: String(index), type: round.type, payload: round.payload ?? {} }} onComplete={answer => { void save(answer); }} />
        : target && <fieldset disabled={busy || !!pending}>
            <legend>Listen and answer</legend>
            <button type="button" onClick={() => { unlockAudio(); playNote(target); }}>Play note again</button>
            {round.type === 'find'
              ? <FocusKeyboard notes={[]} midiRange={{ start: octaveStart, end: Math.min(127, octaveStart + 12) }} onNotePlay={() => undefined} onPianoNote={note => submitNote(note.name)} />
              : ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'].map(name =>
                  <button key={name} type="button" onClick={() => submitNote(`${name}${target.name.match(/-?\d+$/)?.[0]}`)}>{name}</button>)}
          </fieldset>)}
      {error && pending && <><p role="alert">Your answer could not be saved.</p><button onClick={() => { void save(pending); }}>Retry</button></>}
      {saved !== null && <>
        <p role="status">{saved ? 'Correct!' : target ? `The target was ${target.name}.` : 'Try that pattern again next time.'}</p>
        <button onClick={() => { setIndex(index + 1); setSaved(null); }}>{index + 1 === plan.rounds.length ? 'Finish review' : 'Next round'}</button>
      </>}
    </div>
  );
}
