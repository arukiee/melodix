import { useState } from 'react';
import { noteFromMidi } from '../services/pianoNotes';

const NATURAL_PITCHES = [60, 62, 64, 65, 67, 69, 71, 72];
const LINES = [50, 70, 90, 110, 130];
const yForMidi = (note: number) => 150 - NATURAL_PITCHES.indexOf(note) * 10;
const PLACES: Record<number, string> = {
  60: 'ledger line below the staff', 62: 'space below the bottom line', 64: 'bottom line', 65: 'first space',
  67: 'second line', 69: 'second space', 71: 'middle line', 72: 'third space',
};
const describe = (midi: number) => PLACES[midi] ?? 'staff';

function NoteHead({ midi, color }: { midi: number; color: string }) {
  const y = yForMidi(midi);
  return <>
    {midi <= 60 && <line x1="145" x2="180" y1={y} y2={y} stroke={color} strokeWidth="2" />}
    <ellipse cx="162" cy={y} rx="11" ry="7" fill={color} transform={`rotate(-20 162 ${y})`} />
    <line x1="172" x2="172" y1={y} y2={y - 42} stroke={color} strokeWidth="2" />
  </>;
}

/** Treble staff. With onPlace, each line and space is a focusable target (click, tap, Enter, or arrow keys). */
export function StaffNote({ midi, onPlace, answer }: { midi?: number; onPlace?: (midi: number) => void; answer?: number }) {
  const [focus, setFocus] = useState(2);
  const placed = midi !== undefined && answer !== undefined;
  const correct = placed && midi === answer;
  const pick = (index: number) => onPlace?.(NATURAL_PITCHES[index]);
  const keyDown = (event: React.KeyboardEvent) => {
    if (!onPlace || placed) return;
    if (event.key === 'ArrowUp' || event.key === 'ArrowDown') {
      event.preventDefault();
      setFocus(value => Math.max(0, Math.min(NATURAL_PITCHES.length - 1, value + (event.key === 'ArrowUp' ? 1 : -1))));
    } else if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      pick(focus);
    }
  };
  const label = midi === undefined ? 'Blank treble staff'
    : placed ? `Treble staff: you placed ${noteFromMidi(midi).name}${correct ? ', correct' : `; the correct note ${noteFromMidi(answer!).name} is shown in green`}`
    : `Treble staff with the note on the ${describe(midi)}`;
  return <svg viewBox="0 0 320 180" role={onPlace && !placed ? 'group' : 'img'} aria-label={onPlace && !placed ? 'Treble staff: choose a line or space. Use the up and down arrow keys, then Enter.' : label}
    tabIndex={onPlace && !placed ? 0 : undefined} onKeyDown={keyDown}
    onDragOver={event => onPlace && event.preventDefault()}
    onDrop={event => {
      if (!onPlace || placed) return;
      const bounds = event.currentTarget.getBoundingClientRect();
      const y = (event.clientY - bounds.top) * (180 / bounds.height);
      pick(Math.max(0, Math.min(NATURAL_PITCHES.length - 1, Math.round((150 - y) / 10))));
    }}
    style={{ width: '100%', maxWidth: 420, background: 'white', borderRadius: 8, display: 'block' }}>
    {LINES.map(y => <line key={y} x1="24" x2="296" y1={y} y2={y} stroke="#333" strokeWidth="2" />)}
    <text x="28" y="142" fontSize="132" fill="#18181b" aria-hidden="true"
      style={{ fontFamily: "'Noto Music', 'Bravura', 'Apple Symbols', 'Segoe UI Symbol', serif" }}>𝄞</text>
    {onPlace && !placed && NATURAL_PITCHES.map((note, index) => <rect key={note} x="80" width="216" y={yForMidi(note) - 5} height="10"
      fill={focus === index ? 'rgba(59,130,246,0.25)' : 'transparent'} style={{ cursor: 'pointer' }}
      onMouseEnter={() => setFocus(index)} onClick={() => pick(index)}>
      <title>{`${noteFromMidi(note).name}: ${describe(note)}`}</title>
    </rect>)}
    {placed && !correct && <NoteHead midi={answer!} color="#16a34a" />}
    {midi !== undefined && <g transform={placed && !correct ? 'translate(60 0)' : undefined}>
      <NoteHead midi={midi} color={placed ? (correct ? '#16a34a' : '#dc2626') : '#18181b'} />
    </g>}
    {placed && <text x={correct ? 196 : 256} y={yForMidi(midi!) + 6} fontSize="20" fill={correct ? '#16a34a' : '#dc2626'} aria-hidden="true">{correct ? '✓' : '✗'}</text>}
  </svg>;
}
