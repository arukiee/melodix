import { useEffect, useRef, useState } from 'react';
import * as Tone from 'tone';
import { FocusKeyboard } from './Studio/FocusKeyboard';
import { StaffNote } from './StaffNote';
import { noteFromMidi } from '../services/pianoNotes';
import { playNote, unlockAudio } from '../services/lessonAudio';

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

function Unit1Basics() {
  return <>
    <h3>The keyboard</h3>
    <p>Black keys come in groups of two and three. Find a group of <strong>two black keys</strong>: the white key just to its left is <strong>C</strong>.</p>
    <p>The C nearest the middle of a piano is <strong>middle C</strong> (written C4). On the keyboard below it is the first key, marked with the A key on your computer.</p>
    <h3>The treble clef and staff</h3>
    <p>Music is written on five lines called the staff. The curly sign 𝄞 is the treble clef, used for the right hand. Middle C sits on a short extra line just below the staff.</p>
    <h3>Your hand</h3>
    <p>Fingers are numbered 1 to 5: thumb is 1, little finger is 5. Sit tall, keep your wrist level, and curve your fingers as if holding a small ball.</p>
  </>;
}

function HoldTheKey({ beats, name }: { beats: number; name: string }) {
  const [held, setHeld] = useState(0);
  const [verdict, setVerdict] = useState('');
  const started = useRef<number | null>(null);
  const timer = useRef<number | null>(null);
  const target = beats * BEAT_MS;
  useEffect(() => () => { if (timer.current) window.clearInterval(timer.current); }, []);
  const down = () => {
    if (started.current !== null) return;
    unlockAudio(); playNote(noteFromMidi(60));
    started.current = performance.now(); setVerdict('');
    timer.current = window.setInterval(() => setHeld(performance.now() - started.current!), 30);
  };
  const up = () => {
    if (started.current === null) return;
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
    <button type="button" style={BUTTON} onPointerDown={down} onPointerUp={up} onPointerLeave={up}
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
    const click = new Tone.MembraneSynth().toDestination();
    for (let i = 0; i < 4; i += 1) window.setTimeout(() => { click.triggerAttackRelease('C6', '32n'); setBeat(i + 1); }, i * BEAT_MS);
    window.setTimeout(() => { setBeat(0); click.dispose(); }, 4 * BEAT_MS + 200);
  };
  return <p>
    <button type="button" style={BUTTON} onClick={() => void play()}>Play 4 metronome beats</button>{' '}
    <span aria-live="polite">{beat ? `Beat ${beat}` : `One ${beats === 0.5 ? 'eighth note is half a beat: two fit in each click' : `note lasts ${beats} click${beats === 1 ? '' : 's'}`}.`}</span>
  </p>;
}

export function UnitIntro({ unit, onStart }: { unit: number; onStart: () => void }) {
  const concept = UNITS[unit];
  if (!concept) return <button type="button" style={BUTTON} onClick={onStart}>Start the drills</button>;
  return <section aria-label={`Unit ${unit} introduction`} style={{ padding: 20, borderRadius: 12, background: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
    <h2>Before you start</h2>
    {unit === 1 && <Unit1Basics />}
    {concept.kind === 'note' && <>
      <h3>Meet {noteFromMidi(concept.midi).name.replace(/\d+$/, '')}</h3>
      <p>{noteFromMidi(concept.midi).name} is played with right-hand finger {concept.finger}. Here it is on the staff and on the keyboard. Press it to hear it.</p>
      <StaffNote midi={concept.midi} />
      <p><button type="button" style={BUTTON} onClick={() => { unlockAudio(); playNote(noteFromMidi(concept.midi)); }}>Hear {noteFromMidi(concept.midi).name}</button></p>
      <FocusKeyboard notes={[]} midiRange={{ start: 60, end: 72 }} activeNote={noteFromMidi(concept.midi)} onNotePlay={() => undefined} />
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
    <button type="button" onClick={onStart} style={{ ...BUTTON, marginTop: 16 }}>Start the drills</button>
  </section>;
}
