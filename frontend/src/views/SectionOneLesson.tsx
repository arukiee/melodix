import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { Star, X } from 'lucide-react';
import { courseApi, runRefusal, type InteractiveCourseLesson, type StandardPerformance, type LessonCompleteResult } from '../api/course';
import { ExerciseRenderer, type ExerciseResult } from '../components/ExerciseRenderer';
import { SongPlayer } from '../components/SongPlayer';
import { CourseWarmup, type Warmup } from '../components/CourseWarmup';
import { NotePractice, UnitIntro } from '../components/UnitIntro';
import { playNote } from '../services/lessonAudio';
import { noteFromMidi } from '../services/pianoNotes';
import { PilotLesson } from '../components/PilotLesson';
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
  const [songProgress, setSongProgress] = useState(0);
  const [take, setTake] = useState<StandardPerformance>();
  const [coach, setCoach] = useState<string | null>(null);
  const [awaitNext, setAwaitNext] = useState(false);
  const [retryD, setRetryD] = useState(false);
  const [warmupProgress, setWarmupProgress] = useState(0);
  const [reviewing, setReviewing] = useState(false);
  const [introDone, setIntroDone] = useState(false);
  const [complete, setComplete] = useState(false);
  const [saving, setSaving] = useState(false);
  const [result, setResult] = useState<LessonCompleteResult | null>(null);
  // undefined while the path loads after a save; null if it could not be loaded.
  const [continueTarget, setContinueTarget] = useState<Destination | null | undefined>(undefined);
  const [runNotice, setRunNotice] = useState('');
  const [answers, setAnswers] = useState({ correct: 0, wrong: 0 });
  const [canResubmit, setCanResubmit] = useState(true);
  const [saveError, setSaveError] = useState('');
  const exercises = useMemo(() => lesson?.exercises ?? [], [lesson]);
  const exercise = exercises[index];
  usePracticeClock(!!lesson && lesson.lesson_type !== 'preview' && !complete);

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
      setAnswers(value => answer.is_correct ? { ...value, correct: value.correct + 1 } : { ...value, wrong: value.wrong + 1 });
      if (!answer.is_correct) {
        // Wrong answers wait for the learner, so the correction on screen can be read before moving on.
        if (lesson.slug === 's1-u2-drills' && index < 2) {
          setRetryD(true);
          playNote(noteFromMidi(62));
          setFeedback('Listen to D again. It sits between the two black keys.');
        } else setFeedback('Not quite. Look at the correction, then continue.');
        setAwaitNext(true);
        setBusy(false);
        return;
      }
      setFeedback('Correct!');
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
    setRetryD(false);
    setIndex(0); setRetryKey(value => value + 1); setCanSkipExercise(false);
    setSongProgress(0); setTake(undefined); setComplete(false); setResult(null); setSaving(false); setFeedback(''); setRunNotice(message);
    setAnswers({ correct: 0, wrong: 0 }); setSaveError(''); setCoach(null); setAwaitNext(false);
    lessonStartedAt.current = performance.now();
  };

  const savingRef = useRef(false);
  const completeLesson = useCallback(async () => {
    if (!lesson || savingRef.current) return;
    savingRef.current = true;
    setSaving(true); setSaveError('');
    try {
      const saved = await courseApi.completeLesson(lesson.slug, take, take ? undefined : Math.round((performance.now() - lessonStartedAt.current) / 1000));
      setResult(saved);
      setContinueTarget(undefined);
      setCoach(null);
      // Coach text is phrased from the saved run; if Ollama is offline the server returns its rule-based text.
      courseApi.coach(lesson.slug).then(reply => setCoach(reply.message)).catch(() => setCoach(''));
      courseApi.getPath().then(path => setContinueTarget(path.continue_target)).catch(() => setContinueTarget(null));
      setFeedback(''); setRunNotice('');
      await refreshGame();
    } catch (error) {
      const refusal = runRefusal(error);
      if (refusal) { savingRef.current = false; restartRun(refusal.message); return; }
      const response = (error as { response?: { status: number; data?: { detail?: string } } })?.response;
      const invalid = !!take && !!response && [403, 404, 409, 422].includes(response.status);
      setCanResubmit(!invalid);
      setSaveError(typeof response?.data?.detail === 'string' ? response.data.detail : invalid
        ? 'The recording was rejected. Reload the lesson and play again.'
        : 'Save could not be confirmed. Check your connection and try saving again.');
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lesson, take]);

  // Save automatically when the last exercise or the song ends.
  useEffect(() => {
    if (complete && !result && !saveError) void completeLesson();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [complete]);

  if (!lesson) return <p role="status">{feedback || 'Loading lesson...'}</p>;
  if (lesson.lesson_type === 'preview') return <PilotLesson lesson={lesson} />;
  if (!game && !gameError) return <p role="status">Loading your progress…</p>;
  const isSong = Boolean(lesson.song);
  const plan = exercises[0]?.payload as Warmup | undefined;
  const songNotes = result?.note_results;
  const finalPass = result?.status === 'completed' && result.next_lesson_slug === null;
  const guided = plan?.phrases && (!introDone || reviewing);
  const maximum = isSong ? (plan?.phrases ? 2 : 1) : exercises.length + 1;
  const progress = guided ? warmupProgress : complete ? maximum : isSong ? maximum - 1 + songProgress : introDone ? index + 1 : 0;
  return <main className="courseFlow">
    <header>
      <button type="button" title="Back to Course" onClick={() => navigate('/course')}><X aria-hidden="true" size={18} /><span className="sr-only">Exit</span></button>
      <progress aria-label="Lesson progress" max={maximum} value={progress} />
      <h1>{lesson.title}</h1>
    </header>
    {gameError && <p role="status">{gameError} <button type="button" onClick={() => void refreshGame()}>Retry</button></p>}
    <div>
      {runNotice && <p role="alert" style={{ color: '#fbbf24' }}>{runNotice}</p>}
    </div>

    {guided && plan ? <CourseWarmup plan={plan} bpm={lesson.song?.bpm ?? plan.bpm ?? 80}
      review={reviewing ? songNotes : undefined} onProgress={setWarmupProgress}
      onDone={() => { setIntroDone(true); setReviewing(false); }} />
    : isSong && lesson.song ? <>
      {!complete && <SongPlayer lessonSlug={lesson.slug} song={lesson.song} phrases={plan?.phrases} onProgress={setSongProgress} onFinish={data => { setTake(data); setComplete(true); }} />}
    </> : !complete && !introDone && index === 0 ? <UnitIntro unit={Number(/^s1-u(\d+)-/.exec(lesson.slug)?.[1] ?? 0)} onStart={() => { setIntroDone(true); lessonStartedAt.current = performance.now(); }} />
    : !complete && retryD && index === 2 ? <NotePractice retry onDone={() => setRetryD(false)} />
    : !complete && exercise ? <>

      <ExerciseRenderer key={`${exercise.id}-${retryKey}`} exercise={{ ...exercise, payload: exercise.payload }} onComplete={result => void answerExercise(result)} />
      {canSkipExercise && <button type="button" disabled={busy} onClick={continueToNextExercise}>Continue anyway</button>}
      {awaitNext && <button type="button" className="next" autoFocus onClick={() => { setAwaitNext(false); continueToNextExercise(); }}>Continue</button>}
    </> : null}

    {complete && !result && <section style={{ marginTop: 24, padding: 20, background: 'var(--bg-card)', borderRadius: 12 }}>
      <h2>{isSong ? 'Song complete' : 'Drills complete'}</h2>
      {saveError
        ? <><p role="alert">{saveError}</p>
          {canResubmit
            ? <button type="button" disabled={saving} onClick={() => void completeLesson()}>Try saving again</button>
            : <button type="button" onClick={() => window.location.reload()}>Reload lesson</button>}</>
        : <p role="status">Saving your result…</p>}
    </section>}
    {result && !reviewing && <section aria-label="Lesson result" style={{ marginTop: 24, padding: 20, background: 'var(--bg-card)', borderRadius: 12 }}>
      <h2>{finalPass && result.passed ? 'Section 1 complete' : resultHeading(result)}</h2>
      <p><Star size={16} /> Score: {result.score}/1000{result.passed && ` · ${'★'.repeat(result.stars)}`}{result.xp_awarded > 0 && ` · +${result.xp_awarded} XP`}</p>
      {isSong && songNotes
        ? <p>Correct notes: {result.pitch_hits} · On time: {result.timing_hits} · Wrong notes: {result.pitch_misses} · Missed: {result.misses}
          {!!result.extra_press_ids?.length && <> · Extra: {result.extra_press_ids.length}</>}
          {songNotes.some(n => n.hold === 'short') && <> · Hold short notes until the bar ends.</>}
          {songNotes.some(n => n.hold === 'long') && <> · Release long notes when the bar ends.</>}</p>
        : <p>Correct answers: {answers.correct} · Mistakes: {answers.wrong}</p>}
      <section aria-label="Coach feedback" aria-live="polite" style={{ margin: '12px 0', padding: 12, borderRadius: 10, border: '1px solid var(--border-color)' }}>
        <h3 style={{ margin: '0 0 6px', fontSize: 15 }}>Coach</h3>
        <p style={{ margin: 0 }}>{coach === null ? 'Looking at your run…' : coach || 'Feedback is not available right now. Your score is saved.'}</p>
      </section>
      {plan?.phrases && isSong && songNotes?.some(note => note.outcome !== 'correct') &&
        <button type="button" onClick={() => setReviewing(true)}>Review tricky phrases</button>}
      {result.unlocked_song_label && <p>{result.unlocked_song_label} unlocked</p>}
      {result.placement_kept && <p>Your placement still counts toward the path.</p>}
      {!result.placement_kept && showsContinue(result) && !result.unlocked_song_label
        && <p>{result.passed ? 'Next lesson unlocked.' : 'Your previous completion keeps the next lesson unlocked.'}</p>}
      {showsPassHint(result) && <p>Score {result.pass_score} to {result.next_lesson_slug ? 'unlock the next lesson' : 'finish Section 1'}.</p>}
      {(showsContinue(result) || finalPass) && continueTarget !== undefined && (() => {
        const to = continueDestination(continueTarget);
        return <button type="button" onClick={() => navigate(to.href)}>
          {to.href === '/library' ? 'Explore Library' : to.label}
        </button>;
      })()}
      <button type="button" onClick={() => restartRun()}>Try again</button>{' '}
      {!((showsContinue(result) || finalPass) && continueTarget === null) && <button type="button" onClick={() => navigate('/course')}>Back to Section 1</button>}
    </section>}
    {feedback && <p role="status" aria-live="polite">{feedback}</p>}
  </main>;
}
