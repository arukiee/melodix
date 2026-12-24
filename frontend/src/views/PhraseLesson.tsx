import { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { Button } from '../components/Button';
import { FocusKeyboard } from '../components/Studio/FocusKeyboard';
import { ode, scoreOde } from '../services/ode';
import type { PlayedNote } from '../services/noteScoring';
import { noteFromMidi, type PianoNote } from '../services/pianoNotes';

const chord = [60, 64, 67];
const name = (pitch: number) => noteFromMidi(pitch).name;
type Attempt = ReturnType<typeof scoreOde>;
type Mode = 'Learn' | 'Chord' | 'Practice' | 'Results' | 'Drill';

export function PhraseLesson({ learner }: { learner: string }) {
  const storageKey = `melodx:ode-1:${learner}`;
  const [mode, setMode] = useState<Mode>('Learn');
  const [phrase, setPhrase] = useState(ode);
  const [index, setIndex] = useState(0);
  const [bpm, setBpm] = useState(60);
  const [message, setMessage] = useState('');
  const [selected, setSelected] = useState<number[]>([]);
  const [result, setResult] = useState<Attempt>();
  const [saveError, setSaveError] = useState(false);
  const [drill, setDrill] = useState(-1);
  const presses = useRef<PlayedNote[]>([]);
  const timer = useRef<number>(0);
  useEffect(() => () => clearTimeout(timer.current), []);

  function finish(downbeat: number) {
    const attempt = scoreOde(presses.current, downbeat, bpm);
    setResult(attempt);
    setMode('Results');
    setSaveError(false);
    setDrill(-1);
    try {
      const history: Attempt[] = JSON.parse(localStorage.getItem(storageKey) ?? '[]');
      const previous = history.at(-1);
      setDrill(attempt.notes.findIndex((note, i) => {
        const last = previous?.notes[i];
        return note.result !== 'correct' && note.id === last?.id && note.result === last.result &&
          (note.result !== 'wrong_pitch' || note.playedPitch === last.playedPitch);
      }));
      localStorage.setItem(storageKey, JSON.stringify([...history, attempt]));
    } catch {
      setSaveError(true);
    }
  }

  function startPractice() {
    setMode('Practice');
    setPhrase(ode);
    setMessage('');
    presses.current = [];
    const beatMs = 60000 / bpm;
    const downbeat = performance.now() + 4 * beatMs;
    function tick(beat: number) {
      if (beat === ode.length) return finish(downbeat);
      setIndex(beat);
      timer.current = window.setTimeout(() => tick(beat + 1), downbeat + (beat + 1) * beatMs - performance.now());
    }
    tick(-4);
  }

  function play({ midi }: PianoNote) {
    if (mode === 'Practice') {
      if (index >= 0) presses.current.push({ pitch: midi, time: performance.now() });
    } else if (mode === 'Chord') {
      setSelected(keys => keys.includes(midi) ? keys.filter(key => key !== midi) : [...keys, midi]);
      setMessage('');
    } else if ((mode === 'Learn' || mode === 'Drill') && phrase[index]) {
      if (midi !== phrase[index].pitch) return setMessage(`You played ${name(midi)}. Try ${name(phrase[index].pitch)} again.`);
      setMessage(index + 1 === phrase.length ? 'Well played!' : '');
      setIndex(index + 1);
    }
  }

  function checkChord() {
    const missing = chord.filter(key => !selected.includes(key));
    const extra = selected.filter(key => !chord.includes(key));
    setMessage([missing.length && 'Missing ' + missing.map(name).join(', '),
      extra.length && 'Remove ' + extra.map(name).join(', ')].filter(Boolean).join(' · ') || 'Correct! C major.');
  }

  const running = mode === 'Practice';
  const target = mode === 'Chord' || mode === 'Results' ? undefined : phrase[index];
  return <main style={{ maxWidth: 800, margin: 'auto', padding: '5vh 16px', lineHeight: 1.7 }}>
    <Link to="/course">← Course</Link>
    <h1>Ode to Joy</h1>
    <p>{mode} · {mode === 'Chord' ? 'Select C major, then check. Tap again to remove a key.' : 'One note per beat'}</p>
    {mode === 'Chord' ? <p>Selected {selected.map(name).join(' · ') || '—'}</p> :
      <div style={{ display: 'flex', gap: 6, flexWrap: 'wrap', margin: '16px 0' }}>
        {phrase.map((note, i) => <div key={note.id} style={{ flex: 1, textAlign: 'center', padding: 8, borderRadius: 10,
          background: target === note ? '#17644f' : 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
          <strong>{name(note.pitch)}</strong>
          {mode === 'Results' && result && <div>{result.notes[i].result.replace('_', ' ')}
            {result.notes[i].result === 'wrong_pitch' && <div>Played {name(result.notes[i].playedPitch!)}</div>}</div>}
        </div>)}
      </div>}
    <p role="status" style={{ minHeight: 32 }}>{running ? index < 0 ? `Count in ${-index}` : `Beat ${index + 1}` : message}</p>
    {mode !== 'Results' && <FocusKeyboard screenOnly notes={[]} midiRange={{ start: 60, end: 69 }}
      activeNote={target && name(target.pitch)} onPianoNote={play} onNotePlay={() => undefined} />}
    {mode === 'Results' && result && <>
      <p>Pitch {Math.round(result.pitchAccuracy * 100)}% · On time {Math.round(result.timingAccuracy * 100)}% · Extra notes {result.extraNotes.map(n => name(n.pitch)).join(', ') || '0'}</p>
      {saveError ? <p role="alert">Could not save this attempt.</p> : <p>Saved in this browser.</p>}
    </>}
    {!running && <div style={{ display: 'flex', alignItems: 'center', gap: 12, flexWrap: 'wrap', marginTop: 24 }}>
      {mode === 'Learn' && <Button variant="secondary" onClick={() => { setMode('Chord'); setMessage(''); }}>C major chord</Button>}
      {mode === 'Chord' && <Button onClick={checkChord}>Check chord</Button>}
      {mode === 'Results' && drill >= 0 && <Button onClick={() => {
        setPhrase(ode.slice(Math.max(0, drill - 1), drill + 2));
        setMode('Drill'); setIndex(0);
      }}>Drill {name(ode[drill].pitch)} · beat {drill + 1}</Button>}
      <label>Tempo <select value={bpm} onChange={event => setBpm(Number(event.target.value))}>
        <option value={60}>60 BPM</option><option value={120}>120 BPM</option>
      </select></label>
      <Button onClick={startPractice}>{mode === 'Results' || mode === 'Drill' ? 'Retry original phrase' : 'Practice'}</Button>
      {mode !== 'Learn' && <Button variant="secondary" onClick={() => {
        setMode('Learn'); setPhrase(ode); setIndex(0); setMessage('');
      }}>Learn</Button>}
    </div>}
  </main>;
}
