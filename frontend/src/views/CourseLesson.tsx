import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, RotateCcw, Volume2 } from 'lucide-react';
import { courseApi, type InteractiveCourseLesson, type LessonCompleteResult } from '../api/course';
import { continueDestination, showsContinue, type Destination } from '../services/lessonResult';
import { FocusKeyboard } from '../components/Studio/FocusKeyboard';
import { playNote, stopAll } from '../services/lessonAudio';
import { noteFromName, type PianoNote } from '../services/pianoNotes';
import { TargetedPracticeLesson } from './TargetedPracticeLesson';
import { SectionOneLesson } from './SectionOneLesson';
import { usePracticeClock } from '../hooks/usePracticeClock';

type Step = 'hear' | 'find' | 'name' | 'summary';

const noteName = (note: string) => note.replace(/\d+$/, '');

export function CourseLesson({ practiceSession = false }: { practiceSession?: boolean }) {
  const { lessonSlug } = useParams<{ lessonSlug: string }>();
  if (practiceSession) return <TargetedPracticeLesson />;
  return lessonSlug?.startsWith('s1-') ? <SectionOneLesson key={lessonSlug} /> : <InteractiveCourseLesson />;
}

function InteractiveCourseLesson() {
  const { lessonSlug } = useParams<{ lessonSlug: string }>();
  const navigate = useNavigate();
  const [lesson, setLesson] = useState<InteractiveCourseLesson | null>(null);
  const [step, setStep] = useState<Step>('hear');
  const [round, setRound] = useState(0);
  const [correctCount, setCorrectCount] = useState(0);
  const [mistakes, setMistakes] = useState(0);
  const [wrongInRound, setWrongInRound] = useState(0);
  const [feedback, setFeedback] = useState('');
  const [flashNote, setFlashNote] = useState<PianoNote | null>(null);
  const [busy, setBusy] = useState(false);
  const [loadError, setLoadError] = useState('');
  const [saving, setSaving] = useState(false);
  const [result, setResult] = useState<LessonCompleteResult | null>(null);
  const [continueTarget, setContinueTarget] = useState<Destination | null | undefined>(undefined);
  usePracticeClock(!!lesson && step !== 'summary');
  const timer = useRef<number | undefined>(undefined);
  const promptAt = useRef<number | null>(null);
  const lessonStartedAt = useRef(performance.now());
  const targetNote = useMemo(() => lesson ? noteFromName(lesson.target_note) : null, [lesson]);

  useEffect(() => {
    let active = true;
    courseApi.getLesson(lessonSlug || '')
      .then(data => {
        if (!active) return;
        setLesson(data);
        lessonStartedAt.current = performance.now();
      })
      .catch((error: unknown) => {
        const response = (error as { response?: { status?: number; data?: { detail?: string } } })?.response;
        if (active) setLoadError(response?.data?.detail || `Lesson could not be loaded (${response?.status ?? 'network error'}). Return to the course and try again.`);
      });
    return () => {
      active = false;
      window.clearTimeout(timer.current);
      stopAll();
    };
  }, [lessonSlug]);

  const replay = useCallback(() => {
    if (targetNote) {
      stopAll();
      playNote(targetNote);
      promptAt.current = performance.now();
    }
  }, [targetNote]);
  // Response time runs from the last time the target note was played; null if it never was.
  const responseTimeMs = () => (promptAt.current === null ? null : Math.round(performance.now() - promptAt.current));

  useEffect(() => {
    if (lesson && step === 'hear') replay();
    if (lesson && step === 'name') replay();
  }, [lesson, step, round, replay]);

  const restart = () => {
    window.clearTimeout(timer.current);
    setResult(null);
    setSaving(false);
    lessonStartedAt.current = performance.now();
    setStep('hear');
    setRound(0);
    setCorrectCount(0);
    setMistakes(0);
    setWrongInRound(0);
    setFeedback('');
    setFlashNote(null);
    setBusy(false);
    setSaving(false);
  };

  const enterFind = () => {
    if (round + 1 < lesson!.rounds.hear) {
      setRound(value => value + 1);
      return;
    }
    setStep('find');
    setRound(0);
    setWrongInRound(0);
    setFeedback('Listen for the note, then find it on the piano.');
    replay();
  };

  const advanceFind = (nextRound: number) => {
    timer.current = window.setTimeout(() => {
      setFlashNote(null);
      setWrongInRound(0);
      setRound(nextRound);
      if (nextRound >= lesson!.rounds.find) {
        setStep('name');
        setRound(0);
        setFeedback('Now choose the note name you hear.');
      } else {
        setFeedback('Listen for the note, then find it on the piano.');
        replay();
      }
      setBusy(false);
    }, 650);
  };

  const answerFind = async (played: PianoNote) => {
    if (!lesson || !targetNote || busy) return;
    setBusy(true);
    try {
      const result = await courseApi.logLessonAttempt(lesson.slug, 'find', played, undefined, [], responseTimeMs());
      setFlashNote(played);
      if (result.correct) {
        setCorrectCount(count => count + 1);
        setFeedback(`That's ${noteName(targetNote.name)}. Correct!`);
        advanceFind(round + 1);
      } else {
        const wrongCount = wrongInRound + 1;
        setWrongInRound(wrongCount);
        setMistakes(count => count + 1);
        setFeedback(`That was ${noteName(played.name)}. ${lesson.teaching_text}`);
        replay();
        timer.current = window.setTimeout(() => {
          setFlashNote(null);
          setFeedback(wrongCount >= 2 ? `Hint: ${lesson.teaching_text}` : 'Listen again, then try another key.');
          setBusy(false);
        }, 550);
      }
    } catch {
      setFeedback('Your answer could not be saved. Check your connection and try again.');
      setBusy(false);
    }
  };

  const answerName = async (answer: string) => {
    if (!lesson || !targetNote || busy) return;
    setBusy(true);
    try {
      const octave = targetNote.name.match(/\d+$/)?.[0] ?? '4';
      const played = noteFromName(`${answer}${octave}`);
      if (!played) return;
      const result = await courseApi.logLessonAttempt(lesson.slug, 'name', played, undefined, [], responseTimeMs());
      if (result.correct) {
        setCorrectCount(count => count + 1);
        setFeedback(`That's ${answer}. Correct!`);
      } else {
        setMistakes(count => count + 1);
        setFeedback(`Not quite. The note was ${noteName(targetNote.name)}.`);
      }
      timer.current = window.setTimeout(() => {
        const next = round + 1;
        if (next >= lesson.rounds.name) {
          setStep('summary');
          setFeedback('You finished all three steps.');
        } else {
          setRound(next);
          setFeedback('Listen, then choose the note name.');
        }
        setBusy(false);
      }, 650);
    } catch {
      setFeedback('Your answer could not be saved. Check your connection and try again.');
      setBusy(false);
    }
  };

  const complete = async () => {
    if (!lesson || saving) return;
    setSaving(true);
    try {
      setResult(await courseApi.completeLesson(lesson.slug, undefined, Math.round((performance.now() - lessonStartedAt.current) / 1000)));
      setContinueTarget(undefined);
      courseApi.getPath().then(path => setContinueTarget(path.continue_target)).catch(() => setContinueTarget(null));
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: unknown } } })?.response?.data?.detail;
      setFeedback(typeof detail === 'string' ? detail : 'Lesson progress could not be saved. Please try again.');
      setSaving(false);
    }
  };

  if (loadError) return <p role="alert" style={{ color: '#ef4444' }}>{loadError}</p>;
  if (!lesson) return <p style={{ color: '#888' }}>Loading lesson...</p>;
  if (!targetNote) return <p role="alert" style={{ color: '#ef4444' }}>This lesson has an invalid target note.</p>;

  const progressText = step === 'hear' ? `Step 1 of 3 · Hear · Round ${round + 1} of ${lesson.rounds.hear}` : step === 'find' ? `Step 2 of 3 · Find · Round ${round + 1} of ${lesson.rounds.find}` : step === 'name' ? `Step 3 of 3 · Name · Round ${round + 1} of ${lesson.rounds.name}` : 'Lesson complete';

  return (
    <div style={{ maxWidth: 900, margin: '0 auto' }}>
      <button type="button" onClick={() => navigate('/course')} style={{ background: 'none', border: 0, color: 'var(--text-secondary)', cursor: 'pointer' }}>
        <ArrowLeft size={16} /> Back to course
      </button>
      <header style={{ margin: '22px 0' }}>
        <p style={{ color: 'var(--accent-primary)', fontSize: 12, fontWeight: 700 }}>HEAR → FIND → NAME</p>
        <h1>{lesson.title}</h1>
        <p style={{ color: 'var(--text-secondary)' }}>{lesson.learning_goal}</p>
      </header>
      <section style={{ padding: 24, borderRadius: 16, background: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
        <p style={{ color: 'var(--text-secondary)' }}>{progressText}</p>
        {step === 'summary' ? <>
          <h2>Lesson summary</h2>
          <p role="status">Accuracy: {correctCount + mistakes ? Math.round(correctCount / (correctCount + mistakes) * 100) : 0}% · Mistakes: {mistakes}</p>
          {result ? <section aria-label="Lesson result">
            <h3>{result.passed ? 'Lesson passed' : 'Not passed yet'}</h3>
            <p>Score: {result.score}/1000{result.passed && ` · ${'★'.repeat(result.stars)}`}{result.xp_awarded > 0 && ` · +${result.xp_awarded} XP`}</p>
            {!result.passed && <p>Score {result.pass_score} to unlock the next lesson.</p>}
            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
              {showsContinue(result) && continueTarget !== undefined && <button type="button" onClick={() => navigate(continueDestination(continueTarget).href)}>{continueDestination(continueTarget).label}</button>}
              <button type="button" onClick={restart}>Try again</button>
              {!(showsContinue(result) && continueTarget === null) && <button type="button" onClick={() => navigate('/course')}>Back to course</button>}
            </div>
          </section> : <button type="button" disabled={saving} onClick={() => void complete()}>{saving ? 'Saving…' : 'Complete lesson'}</button>}
        </> : <>
          <h2>{step === 'hear' ? 'Listen to the note' : step === 'find' ? 'Listen, then find the matching key' : 'Which note did you hear?'}</h2>
          <div style={{ display: 'flex', gap: 10, margin: '18px 0' }}>
            <button type="button" onClick={replay}><Volume2 size={16} /> Replay</button>
            <button type="button" onClick={restart}><RotateCcw size={16} /> Restart</button>
          </div>
          {step === 'hear' && <>
            <p>{lesson.teaching_text}</p>
            <FocusKeyboard notes={[targetNote.name]} activeNote={targetNote} onNotePlay={() => undefined} onPianoNote={() => undefined} />
            <button type="button" onClick={enterFind}>{round + 1 < lesson.rounds.hear ? 'Hear again' : 'Continue'}</button>
          </>}
          {step === 'find' && <>
            <FocusKeyboard
              notes={[]}
              activeNote={wrongInRound >= 2 ? targetNote : feedback.includes('Correct') ? flashNote ?? undefined : undefined}
              wrongNote={feedback.startsWith('That was') ? flashNote : null}
              hideNoteLabels
              onNotePlay={() => undefined}
              onPianoNote={note => { void answerFind(note); }}
            />
          </>}
          {step === 'name' && <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
            {lesson.options.map(option => <button key={option} type="button" disabled={busy} onClick={() => void answerName(option)}>{option}</button>)}
          </div>}
          <p role="status" aria-live="polite" style={{ minHeight: 24, marginTop: 18, color: feedback.includes('Correct') || feedback.startsWith("That's") ? '#22c55e' : 'var(--text-secondary)' }}>{feedback}</p>
        </>}
      </section>
    </div>
  );
}
