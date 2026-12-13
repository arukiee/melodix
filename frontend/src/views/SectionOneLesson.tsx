import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Flame, Star } from 'lucide-react';
import { courseApi, runRefusal, type InteractiveCourseLesson, type LessonCompleteResult } from '../api/course';
import { ExerciseRenderer, type ExerciseResult } from '../components/ExerciseRenderer';
import { SongPlayer } from '../components/SongPlayer';
import type { SongScore } from '../services/songScoring';
import { useGamification } from '../hooks/useGamification';
import { usePracticeClock } from '../hooks/usePracticeClock';
import { continueDestination, resultHeading, showsContinue, showsPassHint, type Destination } from '../services/lessonResult';

export function SectionOneLesson() {
  const { lessonSlug = '' } = useParams();
  const navigate = useNavigate();
  const { state: game, refresh: refreshGame, error: gameError } = useGamification();
  const [lesson, setLesson] = useState<InteractiveCourseLesson | null>(null);
  const lessonStartedAt = useRef(performance.now());
  const [index, setIndex] = useState(0);
  const [retryKey, setRetryKey] = useState(0);
  const [busy, setBusy] = useState(false);
  const [canSkipExercise, setCanSkipExercise] = useState(false);
  const [feedback, setFeedback] = useState('');
  const [songScore, setSongScore] = useState<SongScore | null>(null);
  const [complete, setComplete] = useState(false);
  const [saving, setSaving] = useState(false);
  const [result, setResult] = useState<LessonCompleteResult | null>(null);
  // undefined while the path loads after a save; null if it could not be loaded.
  const [continueTarget, setContinueTarget] = useState<Destination | null | undefined>(undefined);
  const [runNotice, setRunNotice] = useState('');
  const exercises = useMemo(() => lesson?.exercises ?? [], [lesson]);
  const exercise = exercises[index];
  usePracticeClock(!!lesson && !complete);

  const continueToNextExercise = () => {
    setCanSkipExercise(false);
    setFeedback('');
    if (index + 1 >= exercises.length) setComplete(true);
    else { setIndex(value => value + 1); setRetryKey(value => value + 1); }
  };

  useEffect(() => {
    let active = true;
    courseApi.getLesson(lessonSlug).then(data => {
      if (!active) return;
      setLesson(data);
      lessonStartedAt.current = performance.now();
    }).catch((error: unknown) => {
      const response = (error as { response?: { data?: { detail?: string } } })?.response;
      if (active) setFeedback(response?.data?.detail || 'This lesson could not be loaded.');
    });
    return () => { active = false; };
  }, [lessonSlug]);

  const answerExercise = async (result: ExerciseResult) => {
    if (!lesson || !exercise || busy) return;
    setBusy(true);
    setRunNotice('');
    try {
      const answer = await courseApi.submitExerciseAttempt(exercise.id,
        result.played_note ?? (result.correct ? 'correct' : 'incorrect'), result.tap_errors_ms ?? [], result.response_time_ms ?? null);
      if (result.retryable && !answer.is_correct) {
        setFeedback('Not quite. Listen again and retry, or continue to the next exercise.');
        setCanSkipExercise(true);
        setBusy(false);
        return;
      }
      setCanSkipExercise(false);
      setFeedback(answer.is_correct ? 'Correct!' : 'Not quite. Keep learning the pattern.');
      window.setTimeout(() => {
        continueToNextExercise();
        setBusy(false);
      }, 650);
    } catch (error) {
      const response = (error as { response?: { data?: { detail?: string } } })?.response;
      setFeedback(response?.data?.detail || 'Your answer could not be saved.');
      setBusy(false);
    }
  };

  const restartRun = (message = '') => {
    setIndex(0); setRetryKey(value => value + 1); setCanSkipExercise(false);
    setSongScore(null); setComplete(false); setResult(null); setSaving(false); setFeedback(''); setRunNotice(message);
    lessonStartedAt.current = performance.now();
  };

  const completeLesson = async () => {
    if (!lesson || saving) return;
    setSaving(true);
    try {
      // Drill scores are computed by the server from this run's answers; only the song score is sent.
      const saved = await courseApi.completeLesson(lesson.slug, songScore?.score, Math.round((performance.now() - lessonStartedAt.current) / 1000));
      setResult(saved);
      setContinueTarget(undefined);
      courseApi.getPath().then(path => setContinueTarget(path.continue_target)).catch(() => setContinueTarget(null));
      setFeedback(''); setRunNotice('');
      await refreshGame();
    } catch (error) {
      const refusal = runRefusal(error);
      if (refusal) { restartRun(refusal.message); return; }
      const response = (error as { response?: { data?: { detail?: string } } })?.response;
      setFeedback(typeof response?.data?.detail === 'string' ? response.data.detail : 'Lesson progress could not be saved.');
      setSaving(false);
    }
  };

  if (!lesson) return <p role="status">{feedback || 'Loading lesson...'}</p>;
  if (!game && !gameError) return <p role="status">Loading your progress…</p>;
  const isSong = Boolean(lesson.song);
  return <main style={{ maxWidth: 980, margin: '0 auto', padding: '12px 0 32px', color: 'var(--text-primary)' }}>
    <button type="button" onClick={() => navigate('/course')} style={{ color: 'inherit' }}>← Back to Section 1</button>
    <header style={{ margin: '20px 0' }}>
      <div style={{ display: 'flex', gap: 18, flexWrap: 'wrap', color: 'var(--text-secondary)' }}>
        <span>{game?.xp ?? 0} XP</span>
        <span><Flame size={16} color="#fb923c" /> {game?.streak_days ?? 0} day streak</span>
      </div>
      {gameError && <p role="status">{gameError} <button type="button" onClick={() => void refreshGame()}>Retry</button></p>}
      <h1>{lesson.title}</h1><p>{lesson.learning_goal}</p>
      {runNotice && <p role="alert" style={{ color: '#fbbf24' }}>{runNotice}</p>}
    </header>

    {isSong && lesson.song ? <>
      {!complete && songScore === null && <SongPlayer song={lesson.song} onScore={score => { setSongScore(score); setComplete(true); }} />}
      {songScore && <p role="status">Song score: {songScore.score}/1000 · Pitch hits {songScore.pitch_hits}, timing hits {songScore.timing_hits}, misses {songScore.misses}.</p>}
    </> : !complete && exercise ? <>
      <p>Exercise {index + 1} of {exercises.length}</p>
      <ExerciseRenderer key={`${exercise.id}-${retryKey}`} exercise={{ ...exercise, payload: exercise.payload }} onComplete={result => void answerExercise(result)} />
      {canSkipExercise && <button type="button" disabled={busy} onClick={continueToNextExercise}>Continue anyway</button>}
    </> : null}

    {complete && !result && <section style={{ marginTop: 24, padding: 20, background: 'var(--bg-card)', borderRadius: 12 }}>
      <h2>{isSong ? 'Song complete' : 'Drills complete'}</h2>
      {isSong ? <p><Star size={16} /> Score: {songScore?.score}/1000</p> : <p>Save to see your score for this run.</p>}
      <button type="button" disabled={saving} onClick={() => void completeLesson()}>{saving ? 'Saving…' : 'Complete lesson'}</button>
    </section>}
    {result && <section aria-label="Lesson result" style={{ marginTop: 24, padding: 20, background: 'var(--bg-card)', borderRadius: 12 }}>
      <h2>{resultHeading(result)}</h2>
      <p><Star size={16} /> Score: {result.score}/1000{result.passed && ` · ${'★'.repeat(result.stars)}`}{result.xp_awarded > 0 && ` · +${result.xp_awarded} XP`}</p>
      {result.unlocked_song_label && <p>{result.unlocked_song_label} unlocked</p>}
      {result.placement_kept && <p>Your placement still counts toward the path.</p>}
      {!result.placement_kept && showsContinue(result) && !result.unlocked_song_label
        && <p>{result.passed ? 'Next lesson unlocked.' : 'Your previous completion keeps the next lesson unlocked.'}</p>}
      {showsPassHint(result) && <p>Score {result.pass_score} to unlock the next lesson.</p>}
      {showsContinue(result) && continueTarget !== undefined && (() => {
        const to = continueDestination(continueTarget);
        return <><button type="button" onClick={() => navigate(to.href)}>{to.label}</button>{' '}</>;
      })()}
      <button type="button" onClick={() => restartRun()}>Try again</button>{' '}
      {!(showsContinue(result) && continueTarget === null) && <button type="button" onClick={() => navigate('/course')}>Back to Section 1</button>}
    </section>}
    {feedback && <p role="status" aria-live="polite">{feedback}</p>}
  </main>;
}
