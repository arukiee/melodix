import { useEffect, useRef, useState } from 'react';
import * as Tone from 'tone';
import { createClick } from '../services/clickSound';
import { useChordSelection } from './Studio/LearnModeWorkspace';
import { FocusKeyboard } from './Studio/FocusKeyboard';
import { StaffNote } from './StaffNote';
import { noteFromMidi } from '../services/pianoNotes';
import { playNote, stopAll } from '../services/lessonAudio';

/** Teaching content shown before each Section 1 unit's drills. The unit list mirrors backend/app/db/section_one_seed.json. */
type Concept = { kind: 'note'; midi: number; finger: number } | { kind: 'rhythm'; name: string; beats: number; symbol: string } | { kind: 'rest' };
const UNITS: Record<number, Concept> = {
  1: { kind: 'note', midi: 60, finger: 1 }, 2: { kind: 'note', midi: 62, finger: 2 },
  3: { kind: 'rhythm', name: 'Quarter note', beats: 1, symbol: '♩' }, 4: { kind: 'rhythm', name: 'Half note', beats: 2, symbol: '𝅗𝅥' },
  5: { kind: 'note', midi: 64, finger: 3 }, 6: { kind: 'note', midi: 65, finger: 4 }, 7: { kind: 'note', midi: 67, finger: 5 },
  8: { kind: 'rhythm', name: 'Eighth note', beats: 0.5, symbol: '♪' }, 9: { kind: 'rest' },
  10: { kind: 'note', midi: 72, finger: 5 },
};
const BPM = 80;
const BUTTON = { padding: '8px 16px', borderRadius: 8, border: '1px solid var(--border-hover)', background: 'var(--bg-elevated)', color: 'var(--text-primary)', fontWeight: 600, cursor: 'pointer' } as const;
const BEAT_MS = 60000 / BPM;

function HoldTheKey({ beats, name }: { beats: number; name: string }) {
  const [held, setHeld] = useState(0);
  const [verdict, setVerdict] = useState('');
  const started = useRef<number | null>(null);
  const timer = useRef<number | null>(null);
  const target = beats * BEAT_MS;
  useEffect(() => () => { if (timer.current) window.clearInterval(timer.current); stopAll(); }, []);
  const down = () => {
    if (started.current !== null) return;
    void playNote(noteFromMidi(60), 12);
    started.current = performance.now(); setVerdict('');
    timer.current = window.setInterval(() => setHeld(performance.now() - started.current!), 30);
  };
  const up = () => {
    if (started.current === null) return;
    stopAll();
    const length = performance.now() - started.current;
    started.current = null;
    if (timer.current) window.clearInterval(timer.current);
    setHeld(length);
    const off = length - target;
    setVerdict(Math.abs(off) <= Math.max(150, target * 0.25) ? `Well held: about ${beats} beat${beats === 1 ? '' : 's'}.`
      : off < 0 ? 'Too short: keep holding until the bar is full.' : 'Too long: let go when the bar is full.');
  };
  return <div>
    <p>Hold C for one {name.toLowerCase()} ({beats} beat{beats === 1 ? '' : 's'} at {BPM} beats per minute). Press and hold the button, or hold Space while it is focused.</p>
    <button type="button" style={BUTTON} onPointerDown={down} onPointerUp={up} onPointerLeave={up} onPointerCancel={up} onBlur={up}
      onKeyDown={event => { if (event.key === ' ' && !event.repeat) { event.preventDefault(); down(); } }}
      onKeyUp={event => { if (event.key === ' ') up(); }}>Hold C</button>
    <div role="progressbar" aria-label="How long you held the key" aria-valuemin={0} aria-valuemax={100}
      aria-valuenow={Math.min(100, Math.round(held / target * 100))}
      style={{ height: 12, maxWidth: 320, marginTop: 10, borderRadius: 6, background: 'var(--border-color)', overflow: 'hidden' }}>
      <div style={{ width: `${Math.min(100, held / target * 100)}%`, height: '100%', background: 'var(--accent-primary)' }} />
    </div>
    {verdict && <p role="status">{verdict}</p>}
  </div>;
}

function Metronome({ beats }: { beats: number }) {
  const [beat, setBeat] = useState(0);
  const play = async () => {
    await Tone.start();
    const click = createClick();
    for (let i = 0; i < 4; i += 1) window.setTimeout(() => { click.triggerAttackRelease('C6', '32n'); setBeat(i + 1); }, i * BEAT_MS);
    window.setTimeout(() => { setBeat(0); click.dispose(); }, 4 * BEAT_MS + 200);
  };
  return <p>
    <button type="button" style={BUTTON} onClick={() => void play()}>Play 4 metronome beats</button>{' '}
    <span aria-live="polite">{beat ? `Beat ${beat}` : `One ${beats === 0.5 ? 'eighth note is half a beat: two fit in each click' : `note lasts ${beats} click${beats === 1 ? '' : 's'}`}.`}</span>
  </p>;
}

export function NotePractice({ retry, onDone, unit = 2 }: { retry?: boolean; unit?: number; onDone: () => void }) {
  const pattern = unit === 5 ? [64, 64, 62, 60, 62, 64, 64, 64] : retry ? [60, 62] : [62, 60, 62, 60, 62];
  const [index, setIndex] = useState(0);
  const [missed, setMissed] = useState(false);
  const target = pattern[index];
  const replay = (midi: number) => playNote(noteFromMidi(midi));
  const name = unit === 5 ? 'E4' : 'D4';
  const cue = unit === 5 ? 'E is just right of the two black keys.' : 'D is between the two black keys.';
  return <>
    <h2>{retry ? 'Quick retry · no points' : index === 0 ? 'Find ' + name : unit === 5 ? 'Mary Had a Little Lamb' : 'Play C and D'}</h2>
    {!retry && index === 0 && <p>{cue}</p>}
    <button type="button" style={BUTTON} onClick={() => replay(60)}>Reference C4</button>{' '}
    <button type="button" style={BUTTON} onClick={() => replay(unit === 5 ? 64 : 62)}>Hear {name}</button>
    <p role="status">{missed
      ? target === 64 ? cue : target === 62 ? 'Listen again. D is between the two black keys.' : 'C is just left of the two black keys.'
      : !retry && index === 0 ? 'Play the highlighted key.' :
        <>Play at your own pace · {pattern.slice(retry ? 0 : 1).map((pitch, i) =>
          <span key={i} style={{ opacity: i + (retry ? 0 : 1) < index ? 0.45 : 1 }}> {noteFromMidi(pitch).name[0]} </span>)}</>}
    </p>
    <FocusKeyboard notes={[]} midiRange={{ start: 60, end: 72 }}
      activeNote={missed || (!retry && index < 3) ? noteFromMidi(target) : undefined}
      onPianoNote={({ midi }) => {
        if (midi !== target) {
          setMissed(true);
          replay(target);
          return;
        }
        setMissed(false);
        if (index + 1 === pattern.length) onDone();
        else setIndex(index + 1);
      }} />
  </>;
}

export function UnitIntro({ unit, onStart }: { unit: number; onStart: () => void }) {
  const concept = UNITS[unit];
  const [ready, setReady] = useState(unit > 2 && unit !== 5);
  const [missed, setMissed] = useState(false);
  const [chordDone, setChordDone] = useState(false);
  const { select, check } = useChordSelection();
  if (!concept) return <button type="button" style={BUTTON} onClick={onStart}>Start the drills</button>;
  return <section aria-label={`Unit ${unit} introduction`}>
    {concept.kind === 'note' && <>
      {(unit === 2 || unit === 5) && !ready ? <NotePractice unit={unit} onDone={() => setReady(true)} /> : <>
        <h2>{unit === 1 ? 'Find middle C' : 'Meet ' + noteFromMidi(concept.midi).name}</h2>
        <p>{unit === 1 ? 'Play the white key just left of the two black keys.' : 'Use right-hand finger ' + concept.finger + '.'}</p>
        <StaffNote midi={concept.midi} />
        <button type="button" onClick={() => playNote(noteFromMidi(concept.midi))}>Hear {noteFromMidi(concept.midi).name}</button>
        {unit === 7 && (chordDone ? <p role="status">You found C major.</p> : <>
          <p>Try a C major chord. Play C4, E4 and G4 together or select one at a time.</p>
          {check(['C4', 'E4', 'G4'], () => setChordDone(true))}
        </>)}
        <FocusKeyboard notes={[]} midiRange={{ start: 60, end: 72 }} activeNote={noteFromMidi(concept.midi)}
          onPianoNote={note => {
            if (unit === 7 && !chordDone) select(note.name);
            setMissed(note.midi !== concept.midi);
            if (note.midi === concept.midi) setReady(true);
          }} />
        {unit === 1 && <p role="status">{missed ? 'Try the highlighted C with your right thumb.' : ready ? 'That’s middle C!' : 'Tap C4 or press A.'}</p>}
      </>}
    </>}
    {concept.kind === 'rhythm' && <>
      <h3>{concept.name} <span aria-hidden="true" style={{ fontSize: 32 }}>{concept.symbol}</span></h3>
      <p>A {concept.name.toLowerCase()} lasts {concept.beats === 0.5 ? 'half a beat' : `${concept.beats} beat${concept.beats === 1 ? '' : 's'}`}. Count it with the metronome, then try holding a key for that long.</p>
      <Metronome beats={concept.beats} />
      <HoldTheKey beats={concept.beats} name={concept.name} />
    </>}
    {concept.kind === 'rest' && <>
      <h3>Rests <span aria-hidden="true" style={{ fontSize: 32 }}>𝄽</span></h3>
      <p>A rest is a beat of silence. Count it like a note, but do not press any key.</p>
      <Metronome beats={1} />
    </>}
    {ready && <button type="button" className="next" onClick={onStart}>Start the drills</button>}
  </section>;
}
