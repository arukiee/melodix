import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { ArrowLeft, RotateCcw, Volume2 } from 'lucide-react';
import { courseApi, type CourseExercise, type CourseLesson as CourseLessonData } from '../api/course';
import { FocusKeyboard } from '../components/Studio/FocusKeyboard';
import { audioEngine } from '../services/audioEngine';
import type { NoteEvent } from '../services/inputSource';

function noteToMidi(note: string): number | null {
  const pitchClass: Record<string, number> = {
    C: 0, 'C#': 1, Db: 1, D: 2, 'D#': 3, Eb: 3, E: 4, F: 5,
    'F#': 6, Gb: 6, G: 7, 'G#': 8, Ab: 8, A: 9, 'A#': 10, Bb: 10, B: 11,
  };
  const match = note.trim().match(/^([A-G][#b]?)(\d+)$/);
  return match ? (Number(match[2]) + 1) * 12 + (pitchClass[match[1]] ?? 0) : null;
}

export function CourseLesson({ practiceSession = false }: { practiceSession?: boolean }) {
  const { lessonSlug } = useParams<{ lessonSlug: string }>();
  const navigate = useNavigate();
  const [lesson, setLesson] = useState<CourseLessonData | null>(null);
  const [exercise, setExercise] = useState<CourseExercise | null>(null);
  const [stageIndex, setStageIndex] = useState(0);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [hasHeard, setHasHeard] = useState(false);
  const [hasAttempted, setHasAttempted] = useState(false);
  const stageStartedAt = useRef(performance.now());
  const [replaysUsed, setReplaysUsed] = useState(0);

  useEffect(() => {
    const load = async () => {
      const path = await courseApi.getPath();
      const lessons = path.modules.flatMap(module => module.units.flatMap(unit => unit.lessons));
      if (practiceSession) {
        const targeted = await courseApi.getTargetedPractice();
        const target = targeted.items[0];
        const match = lessons.find(item => item.exercises.some(itemExercise => itemExercise.id === target?.exercise_id));
        setLesson(match ?? null);
        setExercise(match?.exercises.find(itemExercise => itemExercise.id === target?.exercise_id) ?? null);
      } else {
        const match = lessons.find(item => item.slug === lessonSlug);
        setLesson(match ?? null);
        setExercise(match?.exercises[0] ?? null);
      }
    };
    load().catch(() => setFeedback('Lesson content could not be loaded.'));
  }, [lessonSlug, practiceSession]);

  const stage = exercise?.content.stages?.[stageIndex];
  const targetNote = exercise?.content.concept?.note;
  const options = stage?.options ?? [];
  const isLastStage = Boolean(exercise && stageIndex >= (exercise.content.stages?.length ?? 1) - 1);
  const keyboardNotes = useMemo(() => targetNote ? [targetNote] : [], [targetNote]);

  const playTarget = async () => {
    if (!targetNote) return;
    if (!audioEngine.isInitialized()) await audioEngine.init();
    audioEngine.playNote(targetNote);
    setHasHeard(true);
  };

  useEffect(() => {
    stageStartedAt.current = performance.now();
    setSelected(null);
    setHasHeard(false);
    setHasAttempted(false);
  }, [stageIndex]);

  const recordAnswer = async (
    givenAnswer: string,
    source: 'on_screen' | 'midi' | 'microphone',
    actualNotes: NoteEvent[],
  ) => {
    if (!lesson || !exercise || !targetNote) return;
    setHasAttempted(true);
    try {
      const result = await courseApi.submitAttempt({
        exercise_id: exercise.id,
        input_source: source,
        answer_given: givenAnswer,
        notes_played: actualNotes,
        response_time_ms: Math.round(performance.now() - stageStartedAt.current),
        hints_used: 0,
        replays_used: replaysUsed,
      });
      await courseApi.saveAttemptNoteResults(result.id, [{
        expected_pitch: noteToMidi(targetNote) ?? 0,
        played_pitch: actualNotes[0]?.pitch ?? null,
        result_type: result.is_correct ? 'correct' : actualNotes.length ? 'wrong_pitch' : 'missed',
        timing_offset_ms: actualNotes[0]
          ? Math.round(actualNotes[0].onset - stageStartedAt.current)
          : null,
      }]);
      if (result.is_correct) completeStage();
      else setFeedback(`You played ${givenAnswer}. Listen again and try ${targetNote}.`);
    } catch {
      setFeedback('Your answer could not be saved. Check your connection and try again.');
    }
  };

  const completeStage = () => {
    setFeedback('Correct. Nice listening.');
    if (!isLastStage) {
      setStageIndex(index => index + 1);
      setSelected(null);
    } else {
      if (practiceSession) navigate('/summary/targeted-practice');
      else setFeedback('Lesson complete. Great work.');
    }
  };

  const handleNoteEvent = (event: NoteEvent) => {
    if (!stage || !targetNote || !hasHeard || stage.type === 'listen_and_identify') return;
    void recordAnswer(event.note, event.source, [event]);
  };

  const chooseOption = (option: string) => {
    if (!hasHeard) return;
    setSelected(option);
    void recordAnswer(option, 'on_screen', []);
  };

  if (!lesson || !exercise || !stage) {
    return <p style={{ color: feedback?.includes('could') ? '#ef4444' : '#888' }}>{feedback ?? 'Loading lesson...'}</p>;
  }

  return (
    <div style={{ maxWidth: 900, margin: '0 auto' }}>
      <button type="button" onClick={() => navigate('/course')} style={{ background: 'none', border: 0, color: 'var(--text-secondary)', cursor: 'pointer' }}>
        <ArrowLeft size={16} /> Back to course
      </button>
      <header style={{ margin: '22px 0' }}>
        <p style={{ color: 'var(--accent-primary)', fontSize: 12, fontWeight: 700 }}>HEAR → FIND → PLAY → NAME</p>
        <h1>{lesson.title}</h1>
        <p style={{ color: 'var(--text-secondary)' }}>{lesson.learning_goal}</p>
      </header>
      <section style={{ padding: 24, borderRadius: 16, background: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
        <p style={{ color: 'var(--text-secondary)' }}>Step {stageIndex + 1} of {exercise.content.stages?.length ?? 1}</p>
        <h2>
          {hasAttempted
            ? 'Review your answer'
            : stage.type === 'listen_and_identify'
            ? 'Listen, then identify the note'
            : stage.type === 'find_and_play'
              ? 'Listen, then find and play the note'
              : 'Listen, then play the same note'}
        </h2>
        <div style={{ display: 'flex', gap: 10, margin: '18px 0' }}>
          <button type="button" onClick={() => { setReplaysUsed(count => count + 1); void playTarget(); }}><Volume2 size={16} /> Replay</button>
          <button type="button" onClick={() => { setStageIndex(0); setFeedback(null); }}><RotateCcw size={16} /> Restart</button>
        </div>
        {stage.type === 'listen_and_identify' ? (
          hasHeard && (
            <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
              {options.map(option => (
                <button key={option} type="button" onClick={() => chooseOption(option)} aria-pressed={selected === option}>
                  {option}
                </button>
              ))}
            </div>
          )
        ) : (
          <FocusKeyboard notes={hasHeard ? keyboardNotes : []} onNotePlay={() => undefined} onNoteEvent={handleNoteEvent} />
        )}
        {feedback && <p role="status" style={{ marginTop: 18, color: feedback.startsWith('Correct') || feedback.startsWith('Lesson') ? '#22c55e' : '#f59e0b' }}>{feedback}</p>}
      </section>
    </div>
  );
}
