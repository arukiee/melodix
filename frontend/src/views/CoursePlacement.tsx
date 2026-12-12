import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { courseApi, type PlacementAnswer, type PlacementCheck } from '../api/course';
import { ExerciseRenderer, type ExerciseResult } from '../components/ExerciseRenderer';

function placementError(error: unknown, fallback: string) {
  const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
  return typeof detail === 'string' ? detail : fallback;
}

export function CoursePlacement() {
  const [plan, setPlan] = useState<PlacementCheck | null>(null);
  const [index, setIndex] = useState(0);
  const [result, setResult] = useState<PlacementAnswer | null>(null);
  const [pending, setPending] = useState<ExerciseResult | null>(null);
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  const start = () => {
    setError('');
    setPlan(null);
    setIndex(0);
    setPending(null);
    setResult(null);
    courseApi.startPlacement().then(setPlan).catch(error => setError(placementError(error, 'Your placement check could not be loaded.')));
  };
  useEffect(start, []);

  const answer = async (response: ExerciseResult) => {
    if (!plan || busy || result) return;
    setBusy(true);
    setError('');
    setPending(response);
    try {
      const saved = await courseApi.answerPlacement(plan.token, index, response.played_note ?? '', response.tap_errors_ms);
      setPending(null);
      if (saved.start_unit !== null) setResult(saved);
      else setIndex(index + 1);
    } catch (error) {
      setError(placementError(error, 'Your answer could not be saved.'));
    } finally {
      setBusy(false);
    }
  };

  const round = plan?.rounds[index];
  return (
    <section style={{ maxWidth: 900, margin: '0 auto' }}>
      <Link to="/course">Back to course</Link>
      <h1>Placement check</h1>
      {result ? <>
        <h2>You start at Unit {result.start_unit}</h2>
        {result.href && <p><Link to={result.href}>Continue: Unit {result.start_unit} drills</Link></p>}
        <button type="button" onClick={start}>Retake</button>
        <p>A retake replaces your previous placement. Your answers stay in your practice history.</p>
      </> : round ? <>
        <h2>Unit {round.unit}</h2>
        <p>Question {index + 1} of {plan.rounds.length}</p>
        <fieldset disabled={busy || !!pending}>
          <legend>Answer the question</legend>
          <ExerciseRenderer key={round.exercise.id} exercise={round.exercise} onComplete={result => { void answer(result); }} />
        </fieldset>
      </> : !error && <p role="status">Loading your placement check…</p>}
      {error && <>
        <p role="alert">{error}</p>
        <button type="button" onClick={() => pending ? void answer(pending) : start()}>Retry</button>
      </>}
    </section>
  );
}
