import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Flame, Star } from 'lucide-react';
import { courseApi, type InteractiveCourseLesson } from '../api/course';
import { ExerciseRenderer, type ExerciseResult } from '../components/ExerciseRenderer';
import { SongPlayer } from '../components/SongPlayer';
import type { SongScore } from '../services/songScoring';
import { useGamification } from '../hooks/useGamification';
import { usePracticeClock } from '../hooks/usePracticeClock';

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
  const [correctCount, setCorrectCount] = useState(0);
  const [scoreSum, setScoreSum] = useState(0);
  const [songScore, setSongScore] = useState<SongScore | null>(null);
  const [complete, setComplete] = useState(false);
  const [saving, setSaving] = useState(false);
  const [nextLesson, setNextLesson] = useState<string | null>(null);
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
    Promise.all([courseApi.getLesson(lessonSlug), courseApi.getPath()]).then(([data, path]) => {
      if (!active) return;
      setLesson(data);
      lessonStartedAt.current = performance.now();
      const all = path.modules.flatMap(module => module.units.flatMap(unit => unit.lessons));
      const lessonIndex = all.findIndex(item => item.slug === lessonSlug);
      setNextLesson(all[lessonIndex + 1]?.slug ?? null);
    }).catch((error: unknown) => {
      const response = (error as { response?: { data?: { detail?: string } } })?.response;
      if (active) setFeedback(response?.data?.detail || 'This lesson could not be loaded.');
    });
    return () => { active = false; };
  }, [lessonSlug]);

  const answerExercise = async (result: ExerciseResult) => {
    if (!lesson || !exercise || busy) return;
    setBusy(true);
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
      setCorrectCount(count => count + Number(answer.is_correct));
      setScoreSum(total => total + result.score_delta);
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

  const completeLesson = async () => {
    if (!lesson || saving) return;
    setSaving(true);
    try {
      const totalScore = songScore?.score ?? Math.round(scoreSum / Math.max(1, exercises.length));
      const result = await courseApi.completeLesson(lesson.slug, totalScore, Math.round((performance.now() - lessonStartedAt.current) / 1000));
      await refreshGame();
      setFeedback(`Lesson saved · ${result.stars} star${result.stars === 1 ? '' : 's'} · +${result.xp_awarded} XP`);
      if (nextLesson) window.setTimeout(() => navigate(`/course/lessons/${nextLesson}`), 700);
    } catch (error) {
      const response = (error as { response?: { data?: { detail?: string } } })?.response;
      setFeedback(response?.data?.detail || 'Lesson progress could not be saved.');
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
    </header>

    {isSong && lesson.song ? <>
      {!complete && songScore === null && <SongPlayer song={lesson.song} onScore={score => { setSongScore(score); setComplete(true); }} />}
      {songScore && <p role="status">Song score: {songScore.score}/1000 · Pitch hits {songScore.pitch_hits}, timing hits {songScore.timing_hits}, misses {songScore.misses}.</p>}
    </> : !complete && exercise ? <>
      <p>Exercise {index + 1} of {exercises.length}</p>
      <ExerciseRenderer key={`${exercise.id}-${retryKey}`} exercise={{ ...exercise, payload: exercise.payload }} onComplete={result => void answerExercise(result)} />
      {canSkipExercise && <button type="button" disabled={busy} onClick={continueToNextExercise}>Continue anyway</button>}
    </> : null}

    {complete && <section style={{ marginTop: 24, padding: 20, background: 'var(--bg-card)', borderRadius: 12 }}>
      <h2>{isSong ? 'Song complete' : 'Drills complete'}</h2>
      <p><Star size={16} /> Score: {songScore?.score ?? Math.round(scoreSum / Math.max(1, exercises.length))}/1000 · {correctCount} correct drills</p>
      <button type="button" disabled={saving} onClick={() => void completeLesson()}>{saving ? 'Saving…' : 'Complete lesson'}</button>
    </section>}
    {feedback && <p role="status" aria-live="polite">{feedback}</p>}
  </main>;
}
