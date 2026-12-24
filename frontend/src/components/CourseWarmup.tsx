import { useEffect, useState } from 'react';
import { restAfter } from '../services/songRun';
import { Volume2 } from 'lucide-react';
import { playNote, stopAll } from '../services/lessonAudio';
import { noteFromMidi } from '../services/pianoNotes';
import { useChordSelection } from './Studio/LearnModeWorkspace';
import { FocusKeyboard } from './Studio/FocusKeyboard';
import { StaffNote } from './StaffNote';
import type { CourseSong, SongNoteResults } from './SongPlayer';

type Activity = { title: string; kind: 'meet' | 'match' | 'ear' | 'staff' | 'chord'; keys: number[] }
  | { title: string; kind: 'memory' | 'rhythm' | 'phrase'; phrase: number };
export type Warmup = {
  activities?: Activity[];
  song_title?: string;
  phrases: number[];
  echo_phrases?: number[];
  golden_midi: CourseSong['golden_midi'];
  bpm?: number;
  count_in?: number;
};

const cues: Record<number, string> = {
  60: 'C is just left of the two black keys.',
  62: 'D is between the two black keys.',
  64: 'E is just right of the two black keys.',
  65: 'F is just left of the group of three black keys.',
  67: 'G is between the first two black keys in the group of three.',
  69: 'A is between the last two black keys in the group of three.',
  71: 'B is the white key just left of high C.',
  72: 'High C is the last white key on the right.',
};


export function CourseWarmup({ plan, bpm, review, onDone, onProgress }: {
  plan: Warmup; bpm: number; review?: SongNoteResults; onDone: () => void; onProgress: (value: number) => void;
}) {
  const { select, check } = useChordSelection();
  const [step, setStep] = useState(0);
  const [index, setIndex] = useState(0);
  const [wrong, setWrong] = useState<number>();
  const [resting, setResting] = useState(false);
  const [preview, setPreview] = useState<number>();
  const [holding, setHolding] = useState<number>();
  const [feedback, setFeedback] = useState('');
  const [retry, setRetry] = useState<number[]>([]);
  const playable = [...new Set(plan.golden_midi.map(n => noteFromMidi(n.midi).name))];
  const twoCs = playable.includes('C4') && playable.includes('C5');
  const letter = (midi: number) => twoCs ? noteFromMidi(midi).name : noteFromMidi(midi).name[0];
  const beat = 60000 / bpm;
  const starts = plan.phrases.map((_, i) => plan.phrases.slice(0, i).reduce((a, b) => a + b, 0));
  const activities: Activity[] = plan.activities ? [...plan.activities] : starts.flatMap<Activity>((start, phrase) => {
    if (review && !review.slice(start, start + plan.phrases[phrase]).some(n => n.outcome !== 'correct')) return [];
    if (!review && plan.echo_phrases?.includes(phrase)) {
      return [{ kind: 'memory' as const, title: 'Echo the phrase from memory', phrase }];
    }
    return [{ kind: 'phrase' as const, title: review ? 'Review phrase ' + (phrase + 1) : 'Practice phrase ' + (phrase + 1), phrase }];
  });
  if (retry.length) activities.push({ kind: 'match', title: 'One more try', keys: retry });
  useEffect(() => {
    const cancel = () => setHolding(undefined);
    window.addEventListener('blur', cancel);
    return () => window.removeEventListener('blur', cancel);
  }, []);
  const activity = activities[step];
  const { kind } = activity;
  const notes = 'keys' in activity ? activity.keys.map(midi => ({ midi, start_ms: 0, duration_ms: beat }))
    : plan.golden_midi.slice(starts[activity.phrase], starts[activity.phrase] + plan.phrases[activity.phrase]);
  const done = index === notes.length;
  const current = notes[Math.min(index, notes.length - 1)];
  const target = current.midi;
  const sequence = 'phrase' in activity;
  const listening = preview !== undefined;
  const memory = kind === 'memory';
  const rhythm = kind === 'rhythm';
  const total = activities.length;
  useEffect(() => { onProgress((step + index / notes.length) / total); }, [step, index, notes.length, total, onProgress]);

  const [replay, setReplay] = useState(0);
  const singleIndex = sequence ? 0 : index;
  useEffect(() => {
    if (singleIndex >= notes.length || (!replay && kind !== 'meet' && kind !== 'ear' && !sequence)) return;
    const sample = sequence ? notes : [notes[singleIndex]];
    const timers = sample.map((note, i) => window.setTimeout(() => {
      setResting(false); setPreview(sequence ? i : singleIndex);
      void playNote(noteFromMidi(note.midi), note.duration_ms / 1000);
    }, note.start_ms - sample[0].start_ms));
    sample.forEach((note, i) => {
      if (restAfter(sample, i)) timers.push(window.setTimeout(() => setResting(true),
        note.start_ms - sample[0].start_ms + note.duration_ms));
    });
    const last = sample[sample.length - 1];
    timers.push(window.setTimeout(() => setPreview(undefined), last.start_ms - sample[0].start_ms + last.duration_ms));
    return () => { timers.forEach(window.clearTimeout); stopAll(); };
    // Only a new prompt or an explicit replay should start audio.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [step, singleIndex, replay]);

  useEffect(() => {
    if (!resting || listening) return;
    const timer = window.setTimeout(() => setResting(false), restAfter(notes, index - 1));
    return () => window.clearTimeout(timer);
  }, [resting, listening, index, plan, step]);

  const advance = () => {
    if (rhythm && restAfter(notes, index)) setResting(true);
    setWrong(undefined);
    setFeedback(index + 1 === notes.length ? 'Nice work!' : 'Correct!');
    setIndex(index + 1);
  };
  const next = () => {
    if (step + 1 === total) { onDone(); return; }
    setFeedback(''); setIndex(0); setStep(step + 1); setReplay(0); setWrong(undefined);
  };
  if (activity.kind === 'chord') {
    const keys = activity.keys.map(midi => noteFromMidi(midi).name);
    return <div className="courseWarmup">
      <small>{plan.song_title} · {step + 1} / {total}</small>
      <h2>{activity.title}</h2>
      {done ? <><p role="status">You found {keys.join(' · ')}!</p>
        <button type="button" className="next" onClick={next}>{step + 1 < total ? 'Continue' : 'Check your reading'}</button></>
        : <><p>Play {keys.join(' · ')} together or one at a time.</p>
          {check(keys, () => setIndex(notes.length))}</>}
      <FocusKeyboard notes={[]} midiRange={{ start: 60, end: 72 }} showOctaves={twoCs} playableNotes={done ? [] : playable}
        onPianoNote={note => select(note.name)} />
    </div>;
  }
  const hint = wrong !== undefined || kind === 'meet' || kind === 'phrase' || rhythm;
  const show = listening ? kind !== 'ear' : !done && hint;
  return <div className="courseWarmup">
    <small>{review ? 'Review' : plan.activities ? plan.song_title ?? 'Hot Cross Buns' : 'Song practice'} · {step + 1} / {total}</small>
    <h2>{activity.title}</h2>
    {kind === 'staff' && <StaffNote midi={target} />}
    {sequence && <div className="phraseStrip" aria-label="Melody">
      {notes.map((n, i) => <span key={i} aria-current={!resting && i === (preview ?? index) ? 'step' : undefined}
        className={!listening && i < index ? 'played' : ''}>
        {memory && !listening && i >= index && !wrong ? '?' : letter(n.midi)}
        <i style={{ width: 14 * n.duration_ms / beat }} />
        {restAfter(notes, i) > 0 && <small style={{ fontSize: 11 }}>Rest</small>}
      </span>)}
    </div>}
    <p>{done ? 'You played all ' + notes.length + ' notes.' :
      kind === 'meet' ? cues[target] : kind === 'match' ? 'Play ' + letter(target) + '.' :
      kind === 'staff' ? ({ 60: 'C sits on the short line below the staff.', 62: 'D sits just below the bottom line.', 64: 'E sits on the bottom line.', 65: 'F sits in the space above the bottom line.', 67: 'G sits on the second line from the bottom.', 69: 'A sits in the second space from the bottom.', 71: 'B sits on the middle line.', 72: 'High C sits in the third space from the bottom.' } as Record<number, string>)[target] : kind === 'ear' ? 'Listen, then play the same sound.' :
      rhythm ? resting ? 'Release the keys for one beat.' : 'Hold ' + letter(target) + ' for ' + (current.duration_ms === beat / 2 ? 'half a beat.' : current.duration_ms === beat ? 'one beat.' : (current.duration_ms / beat) + ' beats.') :
      memory ? 'Listen, then repeat the pattern from memory.' : 'Play each note at your own pace.'}</p>
    <div className="playActions">
      {done ? <button type="button" className="next" onClick={next}>{step + 1 < total ? 'Continue' : review ? 'Back to results' : plan.activities ? plan.count_in ? 'Check your rhythm' : 'Check your reading' : 'Play the song'}</button>
        : <button type="button" disabled={resting || listening || holding !== undefined} onClick={() => setReplay(v => v + 1)}>
          <Volume2 size={16} aria-hidden="true" /> {listening ? 'Listening…' : 'Listen again'}</button>}
      {!plan.activities && !review && !done && <button type="button" onClick={onDone}>Go to full song</button>}
    </div>
    <div role="status" aria-live="polite">{holding !== undefined
      ? <div className="holdGuide" aria-label="Release when the bar fills"><div style={{ animationDuration: current.duration_ms + 'ms' }} /></div>
      : resting ? 'Rest' : listening ? 'Listen first' : feedback || 'Your turn'}</div>
    <FocusKeyboard notes={[]} midiRange={{ start: 60, end: 72 }} showOctaves={twoCs} playableNotes={resting || listening || done ? [] : playable}
      activeNote={!resting && show ? noteFromMidi(notes[preview ?? index].midi) : undefined}
      wrongNote={wrong === undefined ? null : noteFromMidi(wrong)}
      onPianoNote={({ midi }) => {
        if (resting || done || listening || holding !== undefined) return;
        if (midi !== target) {
          setWrong(midi);
          setFeedback(kind === 'meet' ? `You played ${letter(midi)}. Try ${letter(target)} again.` : cues[target]);
          if (plan.activities && !retry.includes(target)) setRetry([...retry, target]);
        } else if (rhythm) { setWrong(undefined); setHolding(performance.now()); }
        else advance();
      }}
      onRelease={pitch => {
        if (pitch !== target || holding === undefined) return;
        setHolding(undefined);
        const duration = performance.now() - holding;
        if (duration < current.duration_ms * 0.65) setFeedback('Keep holding until the bar fills.');
        else if (duration > current.duration_ms * 1.5) setFeedback('Let go when the bar fills.');
        else advance();
      }} />
  </div>;
}
