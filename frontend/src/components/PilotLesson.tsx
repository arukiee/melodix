import { useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Star } from 'lucide-react';
import { courseApi, runRefusal, type InteractiveCourseLesson, type LessonCompleteResult } from '../api/course';
import { FocusKeyboard } from './Studio/FocusKeyboard';
import { FallingPhrase, type FallingTake } from './FallingPhrase';
import { Button } from './Button';
import { audioEngine } from '../services/audioEngine';
import { VERDICT_TEXT, letters, localVerdict, timedVerdict, verdictFor, type Verdict } from '../services/pilotCards';

interface Card {
  kind: string;
  mode: 'explore' | 'guided' | 'scored';
  prompt: string;
  target_note?: string;
  keys?: string[];
  options?: string[];
  notes?: string[];
  show_labels?: boolean;
  cue?: 'shown' | 'heard';
  beats?: number[];
  tempo_bpm?: number;
  count_in_beats?: number;
}

const RANGE = { start: 60, end: 64 }; // C4 to E4: five keys, only the card's keys play
const VERDICT_COLOR: Record<Verdict, string> = {
  got_it: 'var(--status-success)', almost: 'var(--status-warning)', try_again: 'var(--status-error)',
};

async function listen(notes: string[]) {
  await audioEngine.init();
  notes.forEach((note, index) => window.setTimeout(() => audioEngine.playNote(note, 1, 0.6), index * 700));
}

/** Unit 1 pilot: cards 1 to 10 play on the mini keyboard; the server saves and scores the first answer to each scored card. */
export function PilotLesson({ lesson }: { lesson: InteractiveCourseLesson }) {
  const cards = lesson.exercises ?? [];
  const [index, setIndex] = useState(0);
  const [played, setPlayed] = useState<string[]>([]);
  const [verdict, setVerdict] = useState<Verdict | null>(null);
  const [answered, setAnswered] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [result, setResult] = useState<LessonCompleteResult | null>(null);
  const [refusal, setRefusal] = useState('');
  const startedAt = useRef(performance.now());
  const shownAt = useRef(performance.now());
  const exercise = cards[index];
  const card = exercise?.payload as unknown as Card | undefined;
  const falling = card?.kind === 'falling_phrase';
  const scored = card?.mode === 'scored';
  const target = card?.kind === 'pattern' || falling ? card?.notes ?? [] : card?.target_note ? [card.target_note] : [];

  // Reset with the move itself, not in an effect: a key pressed right after Continue must see the new card's state.
  const goTo = (next: number) => {
    setIndex(next); setPlayed([]); setVerdict(null); setAnswered(false); setError(''); shownAt.current = performance.now();
  };

  const finish = async () => {
    setBusy(true); setRefusal(''); setError('');
    try {
      setResult(await courseApi.completeLesson(lesson.slug, undefined, Math.round((performance.now() - startedAt.current) / 1000)));
    } catch (failure) {
      const refused = runRefusal(failure);
      if (refused) setRefusal(refused.message);
      else setError('Your result could not be saved. Check your connection and try again.');
    } finally {
      setBusy(false);
    }
  };

  const answer = async (notes: string[], errorsMs?: number[]) => {
    if (!exercise) return;
    const local = errorsMs ? timedVerdict(notes, errorsMs, target) : localVerdict(notes, target);
    if (!scored || answered) { // guided cards and retries are judged here and not saved
      setVerdict(local);
      return;
    }
    setBusy(true); setError('');
    try {
      const saved = await courseApi.submitExerciseAttempt(exercise.id, notes.join(','), errorsMs ?? [], Math.round(performance.now() - shownAt.current));
      // After a reload the server keeps the run's first answer; judge this take on its own so the feedback matches it.
      setVerdict(saved.already_answered ? local : verdictFor(saved.is_correct, saved.credit));
      setAnswered(true);
    } catch {
      setError('Your answer could not be saved. Check your connection and try again.');
    } finally {
      setBusy(false);
    }
  };

  const onKey = (name: string) => {
    if (!card || busy || falling || card.kind === 'name_by_sound') return;
    if (card.mode === 'explore') { setPlayed(previous => [...previous, name]); return; }
    if (card.kind !== 'pattern') { void answer([name]); return; }
    const next = [...(played.length >= target.length ? [] : played), name];
    setPlayed(next);
    if (next.length < target.length) setVerdict(null);
    else void answer(next);
  };

  if (!card) {
    return <section style={{ maxWidth: 560, margin: '0 auto', lineHeight: 1.6 }}>
      <Link to="/course">Back to course</Link>
      {result ? <>
        <h1>{result.passed ? 'Unit 1 passed' : 'Not passed yet'}</h1>
        <p aria-label={`${result.stars} of 3 stars`}>
          {[1, 2, 3].map(star => <Star key={star} fill={star <= result.stars ? 'currentColor' : 'none'} />)}
        </p>
        <p>{result.passed ? 'You can find C, D and E by name and by sound.' : 'Go through the unit again to pass. Your new answers start a fresh run.'}</p>
        <Button onClick={() => { setResult(null); goTo(0); startedAt.current = performance.now(); }}>Play again</Button>
      </> : <>
        <h1>You’ve reached the end</h1>
        {refusal && <p role="alert">{refusal}</p>}
        {error && <p role="alert">{error}</p>}
        <div style={{ display: 'flex', gap: 12 }}>
          <Button disabled={busy} onClick={() => void finish()}>See my result</Button>
          <Button variant="secondary" onClick={() => goTo(0)}>Start again</Button>
        </div>
      </>}
    </section>;
  }

  const canContinue = (card.mode === 'explore'
    ? played.includes(card.target_note ?? '')
    : card.mode === 'guided' ? (falling ? verdict !== null : verdict === 'got_it') : answered);
  const sound = card.kind === 'find_by_sound' || card.kind === 'name_by_sound' || card.cue === 'heard';

  return <section style={{ maxWidth: 720, margin: '0 auto', lineHeight: 1.6 }}>
    <div style={{ display: 'flex', alignItems: 'center', gap: 12 }}>
      <Link to="/course" aria-label="Leave the lesson">✕</Link>
      <progress value={index} max={cards.length} style={{ flex: 1 }} aria-label={`Card ${index + 1} of ${cards.length}`} />
    </div>
    <h1 style={{ fontSize: '1.4rem' }}>{letters(card.prompt)}</h1>
    {card.cue === 'shown' && <p style={{ fontSize: '2rem', letterSpacing: '0.5em' }}>{letters(target.join(' '))}</p>}
    {card.kind === 'pattern' && <p aria-live="polite">Played: {played.length ? letters(played.join(' ')) : 'nothing yet'}</p>}
    <div style={{ display: 'flex', gap: 12, margin: '12px 0' }}>
      {sound && <Button variant="secondary" onClick={() => void listen(target)}>Play the sound</Button>}
      {card.mode === 'explore' && card.notes && <Button variant="secondary" onClick={() => void listen(card.notes!)}>Hear an example</Button>}
    </div>

    {falling ? <FallingPhrase key={index} notes={target} beats={card.beats ?? target.map(() => 1)} tempoBpm={card.tempo_bpm ?? 60}
      countInBeats={card.count_in_beats ?? 4} disabled={busy} onDone={(take: FallingTake) => void answer(take.played, take.errorsMs)} />
      : card.kind === 'name_by_sound'
        ? <div style={{ display: 'flex', gap: 12 }}>
          {(card.options ?? []).map(option => <Button key={option} variant="secondary" disabled={busy} onClick={() => void answer([option])}>{letters(option)}</Button>)}
        </div>
        : <FocusKeyboard notes={[]} screenOnly={false} midiRange={RANGE} playableNotes={card.keys ?? card.notes ?? []}
          hideNoteLabels={card.mode === 'scored' || card.show_labels === false} onPianoNote={note => onKey(note.name)} />}

    <div aria-live="assertive" style={{ minHeight: 48, marginTop: 12 }}>
      {verdict && <p style={{ fontWeight: 700, color: VERDICT_COLOR[verdict] }}>
        {VERDICT_TEXT[verdict]}{verdict !== 'got_it' && card.mode !== 'explore' && ` · It was ${letters(target.join(' '))}`}
      </p>}
      {error && <p role="alert">{error}</p>}
    </div>
    <Button disabled={!canContinue || busy} onClick={() => goTo(index + 1)}>Continue</Button>
  </section>;
}
