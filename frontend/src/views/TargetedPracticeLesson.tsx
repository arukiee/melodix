import { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowLeft, RotateCcw, Volume2 } from 'lucide-react';
import { courseApi, type CourseExercise, type CourseLesson } from '../api/course';
import { FocusKeyboard } from '../components/Studio/FocusKeyboard';
import { audioEngine } from '../services/audioEngine';
import type { NoteEvent } from '../services/inputSource';
import { noteFromName } from '../services/pianoNotes';
import { usePracticeClock } from '../hooks/usePracticeClock';

export function TargetedPracticeLesson() {
  const navigate = useNavigate();
  const [lesson, setLesson] = useState<CourseLesson | null>(null);
  const [exercise, setExercise] = useState<CourseExercise | null>(null);
  const [stageIndex, setStageIndex] = useState(0);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [hasHeard, setHasHeard] = useState(false);
  const stageStartedAt = useRef(performance.now());
  const [replaysUsed, setReplaysUsed] = useState(0);

  useEffect(() => {
    Promise.all([courseApi.getPath(), courseApi.getTargetedPractice()]).then(([path, targeted]) => {
      const lessons = path.modules.flatMap(module => module.units.flatMap(unit => unit.lessons));
      const exerciseId = targeted.items[0]?.exercise_id;
      const foundLesson = lessons.find(item => item.exercises.some(entry => entry.id === exerciseId)) ?? null;
      setLesson(foundLesson);
      setExercise(foundLesson?.exercises.find(entry => entry.id === exerciseId) ?? null);
    }).catch(() => setFeedback('Practice content could not be loaded.'));
  }, []);

  const stage = exercise?.content.stages?.[stageIndex];
  usePracticeClock(!!lesson && !!stage);
  const target = exercise?.content.concept?.note;
  const notes = useMemo(() => target ? [target] : [], [target]);

  const playTarget = async () => {
    if (!target) return;
    if (!audioEngine.isInitialized()) await audioEngine.init();
    audioEngine.playNote(target);
    setHasHeard(true);
  };

  useEffect(() => {
    stageStartedAt.current = performance.now();
    setHasHeard(false);
  }, [stageIndex]);

  const answer = async (given: string, source: 'on_screen' | 'midi' | 'microphone', played: NoteEvent[]) => {
    if (!lesson || !exercise || !target) return;
    try {
      const result = await courseApi.submitAttempt({
        exercise_id: exercise.id, input_source: source, answer_given: given, notes_played: played,
        response_time_ms: Math.round(performance.now() - stageStartedAt.current), hints_used: 0, replays_used: replaysUsed,
      });
      await courseApi.saveAttemptNoteResults(result.id, [{
        expected_pitch: noteFromName(target)?.midi ?? 0, played_pitch: played[0]?.pitch ?? null,
        result_type: result.is_correct ? 'correct' : played.length ? 'wrong_pitch' : 'missed', timing_offset_ms: null,
      }]);
      if (!result.is_correct) setFeedback(`You played ${given}. Listen again and try ${target}.`);
      else if (stageIndex < (exercise.content.stages?.length ?? 1) - 1) {
        setFeedback('Correct. Nice listening.');
        setStageIndex(index => index + 1);
      } else navigate('/summary/targeted-practice');
    } catch {
      setFeedback('Your answer could not be saved. Check your connection and try again.');
    }
  };

  if (!lesson || !exercise || !stage) return <p>{feedback ?? 'Loading targeted practice...'}</p>;
  return <div style={{ maxWidth: 900, margin: '0 auto' }}>
    <button type="button" onClick={() => navigate('/practice')}><ArrowLeft size={16} /> Back to practice</button>
    <h1>{lesson.title}</h1>
    <p>Step {stageIndex + 1} of {exercise.content.stages?.length}</p>
    <button type="button" onClick={() => { setReplaysUsed(count => count + 1); void playTarget(); }}><Volume2 size={16} /> Replay</button>
    <button type="button" onClick={() => { setStageIndex(0); setFeedback(null); }}><RotateCcw size={16} /> Restart</button>
    {stage.type === 'listen_and_identify' ? hasHeard && (stage.options || []).map(option => <button key={option} onClick={() => { void answer(option, 'on_screen', []); }}>{option}</button>) : <FocusKeyboard notes={hasHeard ? notes : []} onNotePlay={() => undefined} onNoteEvent={event => { if (hasHeard) void answer(event.note, event.source, [event]); }} />}
    {feedback && <p role="status">{feedback}</p>}
  </div>;
}
