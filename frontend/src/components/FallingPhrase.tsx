import { useEffect, useRef, useState } from 'react';
import { FocusKeyboard } from './Studio/FocusKeyboard';
import { Button } from './Button';
import { audioEngine } from '../services/audioEngine';
import { holdResult, type HoldResult } from '../services/noteScoring';
import { letters, onsetWord } from '../services/pilotCards';

export interface FallingTake { played: string[]; errorsMs: number[] }

interface Props {
  notes: string[];
  beats: number[];
  tempoBpm: number;
  countInBeats: number;
  disabled?: boolean;
  onDone: (take: FallingTake) => void;
}

const COLUMNS = ['C4', 'D4', 'E4'];
const COLUMN_PX = 78; // one white key in FocusKeyboard at full width
const LANE_PX = 240;
const PX_PER_S = 120;
const HOLD_TEXT: Record<HoldResult, string> = { ok: 'Held right', short: 'Let go early', long: 'Held too long' };

/** Blocks fall to the line; a block's height is how long to hold, and its bar fills while the key is held. */
export function FallingPhrase({ notes, beats, tempoBpm, countInBeats, disabled, onDone }: Props) {
  const beatS = 60 / tempoBpm;
  const onsets = beats.map((_, index) => (countInBeats + beats.slice(0, index).reduce((a, b) => a + b, 0)) * beatS);
  const lengths = beats.map(beat => beat * beatS);
  const reduced = typeof matchMedia === 'function' && matchMedia('(prefers-reduced-motion: reduce)').matches;
  const [start, setStart] = useState<number | null>(null);
  const [now, setNow] = useState(0);
  const [presses, setPresses] = useState<Array<{ note: string; at: number; release?: number }>>([]);
  const pressesRef = useRef(presses);
  pressesRef.current = presses;
  const finished = useRef(false);
  const end = onsets[onsets.length - 1] + lengths[lengths.length - 1] + 1;

  useEffect(() => {
    if (start === null) return;
    let frame = 0;
    const ticks = Array.from({ length: countInBeats }, (_, beat) =>
      window.setTimeout(() => audioEngine.playNote('C6', 0.25, 0.05), beat * beatS * 1000));
    const step = () => {
      const t = (performance.now() - start) / 1000;
      setNow(t);
      const taken = pressesRef.current;
      if (!finished.current && (t > end || (taken.length === notes.length && taken.every(press => press.release !== undefined)))) {
        finished.current = true;
        onDone({
          played: notes.map((_, index) => taken[index]?.note ?? '-'),
          errorsMs: notes.map((_, index) => taken[index] ? Math.round((taken[index].at - onsets[index]) * 1000) : 0),
        });
        return;
      }
      frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => { cancelAnimationFrame(frame); ticks.forEach(clearTimeout); };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- one animation loop per take
  }, [start]);

  const begin = async () => {
    await audioEngine.init();
    finished.current = false;
    setPresses([]);
    setNow(0);
    setStart(performance.now());
  };

  const running = start !== null && !finished.current;
  const press = (note: string) => {
    if (!running || presses.length >= notes.length) return;
    setPresses(previous => [...previous, { note, at: (performance.now() - start!) / 1000 }]);
  };
  const release = (pitch: number) => {
    const name = COLUMNS.find(note => ({ C4: 60, D4: 62, E4: 64 } as Record<string, number>)[note] === pitch);
    setPresses(previous => {
      const index = previous.findIndex(item => item.note === name && item.release === undefined);
      if (index < 0 || start === null) return previous;
      return previous.map((item, k) => k === index ? { ...item, release: (performance.now() - start) / 1000 } : item);
    });
  };

  const beatsLeft = Math.ceil(countInBeats - now / beatS);
  return <div>
    <div style={{ position: 'relative', width: COLUMN_PX * COLUMNS.length, height: LANE_PX, margin: '0 auto', overflow: 'hidden',
      borderBottom: '3px solid var(--accent-primary)', background: 'var(--bg-card)' }} aria-hidden="true">
      {running && beatsLeft > 0 && <div style={{ position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', fontSize: '2.5rem' }}>{beatsLeft}</div>}
      {notes.map((note, index) => {
        const height = lengths[index] * PX_PER_S;
        const until = reduced ? 0 : onsets[index] - now;
        const pressed = presses[index];
        const held = pressed ? ((pressed.release ?? now) - pressed.at) / lengths[index] : 0;
        const due = now >= onsets[index] && now <= onsets[index] + lengths[index];
        return <div key={index} style={{
          position: 'absolute', left: COLUMNS.indexOf(note) * COLUMN_PX + 6, width: COLUMN_PX - 12, height,
          top: LANE_PX - height - until * PX_PER_S, borderRadius: 8, overflow: 'hidden',
          background: 'var(--bg-elevated)', outline: due ? '2px solid var(--accent-primary)' : 'none',
          visibility: start === null && !reduced ? 'hidden' : 'visible',
        }}>
          <div style={{ position: 'absolute', bottom: 0, width: '100%', height: `${Math.min(1, held) * 100}%`, background: 'var(--status-success)' }} />
          <span style={{ position: 'absolute', inset: 0, display: 'grid', placeItems: 'center', fontWeight: 700 }}>{letters(note)}</span>
        </div>;
      })}
    </div>
    <FocusKeyboard notes={[]} midiRange={{ start: 60, end: 64 }} playableNotes={COLUMNS} hideNoteLabels
      onPianoNote={note => press(note.name)} onRelease={release} />
    {start !== null && finished.current && <ul aria-live="polite">
      {notes.map((note, index) => {
        const item = presses[index];
        const hold = item?.release !== undefined ? holdResult(lengths[index], item.release - item.at) : null;
        return <li key={index}>{letters(note)}: {item && item.note !== note ? `Wrong key (${letters(item.note)})` : onsetWord(item ? Math.round((item.at - onsets[index]) * 1000) : undefined)}{hold ? ` · ${HOLD_TEXT[hold]}` : ''}</li>;
      })}
    </ul>}
    <Button variant="secondary" disabled={disabled || running} onClick={() => void begin()}>{start === null ? 'Start' : 'Play again'}</Button>
  </div>;
}
