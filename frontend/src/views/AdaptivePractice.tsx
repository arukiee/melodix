import { useEffect, useState } from 'react';
import { useLocation, useNavigate } from 'react-router-dom';
import { ArrowLeft } from 'lucide-react';
import { courseApi, type AdaptivePractice as AdaptivePlan } from '../api/course';
import { FocusKeyboard } from '../components/Studio/FocusKeyboard';
import { playNote, stopAll } from '../services/lessonAudio';
import { noteFromName, type PianoNote } from '../services/pianoNotes';
import { usePracticeClock } from '../hooks/usePracticeClock';

export function AdaptivePractice() {
  const navigate = useNavigate();
  const location = useLocation();
  const plan = (location.state as { plan?: AdaptivePlan } | null)?.plan;
  const [round, setRound] = useState(0);
  const [feedback, setFeedback] = useState('');
  const [flash, setFlash] = useState<PianoNote | null>(null);
  const [busy, setBusy] = useState(false);
  const [correct, setCorrect] = useState(0);
  const [mistakes, setMistakes] = useState(0);
  const current = plan?.rounds[round];
  const target = current ? noteFromName(current.target_note) : null;
  usePracticeClock(!!current);

  useEffect(() => {
    if (target) { stopAll(); playNote(target); }
    return () => stopAll();
  }, [round, target?.name]);

  const answer = async (played: PianoNote) => {
    if (!current || !target || busy) return;
    setBusy(true);
    try {
      const result = await courseApi.logLessonAttempt(current.lesson_slug, current.step, played);
      if (result.correct) { setCorrect(value => value + 1); setFeedback(`That's ${target.name.replace(/\d+$/, '')}. Correct!`); }
      else { setMistakes(value => value + 1); setFeedback(`That was ${played.name.replace(/\d+$/, '')}. The target was ${target.name.replace(/\d+$/, '')}.`); }
      setFlash(played);
      window.setTimeout(() => { setRound(value => value + 1); setFlash(null); setBusy(false); setFeedback(''); }, 650);
    } catch {
      setFeedback('Your answer could not be saved. Try again.'); setBusy(false);
    }
  };

  if (!plan) return <p role="alert">Adaptive practice could not be loaded. Start again from Progress or Course.</p>;
  if (!plan.rounds.length) return <p role="status">Nothing to review right now</p>;
  if (!current) return <section style={{ maxWidth: 800, margin: '0 auto' }}><h1>Practice complete</h1><p role="status">Accuracy: {correct + mistakes ? Math.round(correct / (correct + mistakes) * 100) : 0}% · Mistakes: {mistakes}</p><button onClick={() => navigate('/progress')}>Back to progress</button></section>;
  return <section style={{ maxWidth: 900, margin: '0 auto' }}>
    <button type="button" onClick={() => navigate(-1)}><ArrowLeft size={16} /> Back</button>
    <h1>{plan.title}</h1><p>Round {round + 1} of {plan.rounds.length} · {current.step === 'find' ? 'Find the note' : 'Name the note'}</p>
    {current.step === 'find' ? <FocusKeyboard notes={[]} hideNoteLabels onNotePlay={() => undefined} onPianoNote={note => { void answer(note); }} activeNote={flash ?? undefined} wrongNote={feedback && !feedback.startsWith("That's") ? flash : null} /> : <div>{current.options.map(option => <button key={option} disabled={busy} onClick={() => { const octave = target?.name.match(/\d+$/)?.[0] ?? '4'; const note = noteFromName(`${option}${octave}`); if (note) void answer(note); }}>{option}</button>)}</div>}
    <p role="status" aria-live="polite">{feedback}</p>
  </section>;
}
