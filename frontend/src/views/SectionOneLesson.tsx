import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { Link, useNavigate, useParams } from 'react-router-dom';
import { Star, X } from 'lucide-react';
import { courseApi, runRefusal, type InteractiveCourseLesson, type LessonCompleteResult } from '../api/course';
import { ExerciseRenderer, type ExerciseResult } from '../components/ExerciseRenderer';
import { SongPlayer, type SongNoteResults } from '../components/SongPlayer';
import { NotePractice, UnitIntro } from '../components/UnitIntro';
import { playNote } from '../services/lessonAudio';
import { noteFromMidi } from '../services/pianoNotes';
import { Button } from '../components/Button';
import type { SongScore } from '../services/songScoring';
import { useGamification } from '../hooks/useGamification';
import { usePracticeClock } from '../hooks/usePracticeClock';
import { continueDestination, resultHeading, showsContinue, showsPassHint, type Destination } from '../services/lessonResult';

function UnitPreview({ lesson }: { lesson: InteractiveCourseLesson }) {
  const [index, setIndex] = useState(0);
  const cards = lesson.exercises ?? [];
  const card = cards[index];
  return <section style={{ maxWidth: 560, margin: '0 auto', lineHeight: 1.6 }}>
    <Link to="/course">Back to course</Link>
    <p>Unit 1 · Read-only preview</p>
    <p>These are sample instructions. The piano and sound aren’t available yet. No answers or scores are saved.</p>
    <div aria-live="polite" aria-atomic="true">
      {card ? <>
        <h1>{lesson.title}</h1>
        <p>Exercise {index + 1} of {cards.length}</p>
        <p style={{ padding: 24, background: 'var(--bg-card)', borderRadius: 12, fontSize: '1.2rem' }}>
          {typeof card.payload.prompt === 'string' ? card.payload.prompt : 'This exercise is still in preview.'}
        </p>
      </> : <>
        <h1>You’ve finished the preview</h1>
        <p>You’ve seen how to find C4, D4 and E4 and how the first falling-note phrase works.</p>
      </>}
    </div>
    {card ? <div style={{ display: 'flex', gap: 12 }}>
      <Button variant="secondary" disabled={!index} onClick={() => setIndex(index - 1)}>Previous</Button>
      <Button onClick={() => setIndex(index + 1)}>{index + 1 === cards.length ? 'Finish preview' : 'Next'}</Button>
    </div> : <>
      <Button onClick={() => setIndex(0)}>Preview again</Button>
      <details style={{ marginTop: 16 }}>
        <summary>Review notes</summary>
        <p>Look at the pair of black keys. C4 is just to the left, D4 is between them and E4 is just to the right.</p>
      </details>
    </>}
  </section>;
}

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
  const [songScore, setSongScore] = useState<SongScore | null>(null);
  const [songNotes, setSongNotes] = useState<SongNoteResults | undefined>();
  const [coach, setCoach] = useState<string | null>(null);
  const [awaitNext, setAwaitNext] = useState(false);
  const [retryD, setRetryD] = useState(false);
  const [introDone, setIntroDone] = useState(false);
  const [complete, setComplete] = useState(false);
  const [saving, setSaving] = useState(false);
  const [result, setResult] = useState<LessonCompleteResult | null>(null);
  // undefined while the path loads after a save; null if it could not be loaded.
  const [continueTarget, setContinueTarget] = useState<Destination | null | undefined>(undefined);
  const [runNotice, setRunNotice] = useState('');
  const [answers, setAnswers] = useState({ correct: 0, wrong: 0 });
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
    setSongProgress(0); setSongScore(null); setComplete(false); setResult(null); setSaving(false); setFeedback(''); setRunNotice(message);
    setAnswers({ correct: 0, wrong: 0 }); setSaveError(''); setCoach(null); setAwaitNext(false);
    lessonStartedAt.current = performance.now();
  };

  const savingRef = useRef(false);
  const completeLesson = useCallback(async () => {
    if (!lesson || savingRef.current) return;
    savingRef.current = true;
    setSaving(true); setSaveError('');
    try {
      // Drill scores are computed by the server from this run's answers; only the song score is sent.
      // XP is awarded by the server on first pass and new stars only, so a retried save cannot double it.
      const saved = await courseApi.completeLesson(lesson.slug, songScore?.score, Math.round((performance.now() - lessonStartedAt.current) / 1000), songNotes);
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
      const response = (error as { response?: { data?: { detail?: string } } })?.response;
      setSaveError(typeof response?.data?.detail === 'string' ? response.data.detail : 'Your result could not be saved. Check your connection and try again.');
    } finally {
      savingRef.current = false;
      setSaving(false);
    }
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [lesson, songScore, songNotes]);

  // Save automatically when the last exercise or the song ends.
  useEffect(() => {
    if (complete && !result && !saveError) void completeLesson();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [complete]);

  if (!lesson) return <p role="status">{feedback || 'Loading lesson...'}</p>;
  if (lesson.lesson_type === 'preview') return <UnitPreview lesson={lesson} />;
  if (!game && !gameError) return <p role="status">Loading your progress…</p>;
  const isSong = Boolean(lesson.song);
  return <main className="courseFlow">
    <header>
      <button type="button" title="Back to Course" onClick={() => navigate('/course')}><X aria-hidden="true" size={18} /><span className="sr-only">Exit</span></button>
      <progress aria-label="Lesson progress" max={isSong ? 1 : exercises.length + 1}
        value={complete ? (isSong ? 1 : exercises.length + 1) : isSong ? songProgress : introDone ? index + 1 : 0} />
      <h1>{lesson.title}</h1>
    </header>
    {gameError && <p role="status">{gameError} <button type="button" onClick={() => void refreshGame()}>Retry</button></p>}
    <div>
      {runNotice && <p role="alert" style={{ color: '#fbbf24' }}>{runNotice}</p>}
    </div>

    {isSong && lesson.song ? <>
      {!complete && songScore === null && <SongPlayer song={lesson.song} onProgress={setSongProgress} onScore={(score, notes) => { setSongScore(score); setSongNotes(notes); setComplete(true); }} />}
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
        ? <><p role="alert">{saveError}</p><button type="button" disabled={saving} onClick={() => void completeLesson()}>Try saving again</button></>
        : <p role="status">Saving your result…</p>}
    </section>}
    {result && <section aria-label="Lesson result" style={{ marginTop: 24, padding: 20, background: 'var(--bg-card)', borderRadius: 12 }}>
      <h2>{resultHeading(result)}</h2>
      <p><Star size={16} /> Score: {result.score}/1000{result.passed && ` · ${'★'.repeat(result.stars)}`}{result.xp_awarded > 0 && ` · +${result.xp_awarded} XP`}</p>
      {isSong && songScore
        ? <p>Correct notes: {songScore.pitch_hits} · On time: {songScore.timing_hits} · Wrong notes: {songScore.pitch_misses} · Missed: {songScore.misses}</p>
        : <p>Correct answers: {answers.correct} · Mistakes: {answers.wrong}</p>}
      <section aria-label="Coach feedback" aria-live="polite" style={{ margin: '12px 0', padding: 12, borderRadius: 10, border: '1px solid var(--border-color)' }}>
        <h3 style={{ margin: '0 0 6px', fontSize: 15 }}>Coach</h3>
        <p style={{ margin: 0 }}>{coach === null ? 'Looking at your run…' : coach || 'Feedback is not available right now. Your score is saved.'}</p>
      </section>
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
