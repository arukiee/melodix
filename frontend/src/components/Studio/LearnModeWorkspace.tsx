import { endTime, phraseStarts } from '../../services/phraseWindow';
import { audioEngine } from '../../services/audioEngine';
import { melodyOnly } from '../../services/inputSource';
import React, { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import type { PracticeMission, LyricAlignment } from '../../api/practice';
import { FocusKeyboard } from './FocusKeyboard';
import { NoteRunway } from './NoteRunway';
import { noteFromName } from '../../services/pianoNotes';
import { keyHint } from '../../services/liveCoach';
import { usePracticeClock } from '../../hooks/usePracticeClock';

function notesMatch(expected: string, played: string) {
  const expectedMidi = noteFromName(expected)?.midi ?? null;
  const playedMidi = noteFromName(played)?.midi ?? null;
  return expectedMidi !== null && playedMidi !== null
    ? expectedMidi === playedMidi
    : expected.replace(/\d+$/, '').toUpperCase() === played.replace(/\d+$/, '').toUpperCase();
}

export function useChordSelection() {
  const [selected, setSelected] = useState<string[]>([]);
  const [hint, setHint] = useState('');
  const select = (note: string) => {
    setSelected(keys => keys.includes(note) ? keys.filter(key => key !== note) : [...keys, note]);
    setHint('');
  };
  const check = (target: string[], onCorrect: () => void, disabled = false) => {
    const verify = () => {
      const missing = target.filter(key => !selected.some(note => notesMatch(note, key)));
      const extra = selected.filter(note => !target.some(key => notesMatch(note, key)));
      if (missing.length || extra.length) {
        setHint([missing.length && 'Missing ' + missing.join(', '), extra.length && 'Remove ' + extra.join(', ')].filter(Boolean).join(' · '));
        return;
      }
      setSelected([]);
      setHint('');
      onCorrect();
    };
    return <div>
      <p>Select the chord tones. Tap again to remove a key.</p>
      <p role="status">Selected {selected.join(' · ') || '—'} {hint}</p>
      <button type="button" disabled={disabled} onClick={verify}>Check chord</button>
    </div>;
  };
  return { select, check };
}

interface LearnModeWorkspaceProps {
  mission: PracticeMission;
  lyricAlignment: LyricAlignment | null | undefined;
  draftId?: string;
  onComplete?: (score?: number) => void;
}

export const LearnModeWorkspace: React.FC<LearnModeWorkspaceProps> = ({ mission, onComplete, draftId }) => {
  usePracticeClock(true);
  const navigate = useNavigate();
  const events = mission.expectedEvents ?? [];
  const [noteIndex, setNoteIndex] = useState(0);
  const { select, check } = useChordSelection();
  const chord = events.filter(event => event.relative_time === events[noteIndex]?.relative_time);
  const [wrongCount, setWrongCount] = useState(0);
  const [wrongNote, setWrongNote] = useState<string | null>(null);
  const [hint, setHint] = useState('');
  const [isPlayingMelody, setIsPlayingMelody] = useState(false);
  const [previewTime, setPreviewTime] = useState<number>();
  const starts = React.useMemo(() => phraseStarts(events), [events]);
  const page = Math.max(0, starts.findLastIndex(start => start <= noteIndex));
  const [loop, setLoop] = useState(false);
  const [jumped, setJumped] = useState(false);
  const previewActiveIndex = previewTime === undefined ? -1 : events.findLastIndex(e => e.relative_time <= previewTime);
  const preview = events[previewActiveIndex];
  const previewRun = useRef(0);
  const voices = useRef<{stop(): void}[]>([]);
  const wrongCountRef = useRef(0);
  const frame = useRef(0);

  const stopMelody = () => {
    previewRun.current++;
    cancelAnimationFrame(frame.current);
    voices.current.forEach(voice => voice.stop());
    voices.current = [];
    setIsPlayingMelody(false);
    setPreviewTime(undefined);
  };

  const playMelody = async () => {
    if (!events.length) return;
    stopMelody();
    const run = previewRun.current;
    setIsPlayingMelody(true);
    await audioEngine.init();
    if (run !== previewRun.current) return;
    const start = starts[page] ?? 0;
    const part = events.slice(start, starts[page + 1]);
    const origin = start ? part[0].relative_time : 0;
    const end = endTime(part);
    let began = performance.now();
    let next = 0;
    const tick = (now: number) => {
      if (run !== previewRun.current) return;
      const time = origin + Math.max(0, now - began) / 1000;
      setPreviewTime(time);
      while (next < part.length && part[next].relative_time <= time) {
        const event = part[next++];
        const voice = audioEngine.playNote(event.note, 1, event.duration);
        if (voice) voices.current.push(voice);
      }
      if (time >= end) {
        if (!loop) {
          setPreviewTime(undefined);
          setIsPlayingMelody(false);
          voices.current = [];
          return;
        }
        voices.current = [];
        began = now;
        next = 0;
      }
      frame.current = requestAnimationFrame(tick);
    };
    tick(began);
  };

  React.useEffect(() => () => stopMelody(), []);

  const advance = (count: number) => {
    const nextIndex = noteIndex + count;
    setWrongNote(null);
    setHint('');
    if (loop && nextIndex >= (starts[page + 1] ?? events.length)) {
      setNoteIndex(starts[page]);
      return;
    }
    setNoteIndex(nextIndex);
    if (!jumped && nextIndex >= events.length) onComplete?.(Math.max(60, 100 - wrongCountRef.current * 5));
  };

  const handleNotePlay = (note: string) => {
    if (isPlayingMelody) return;
    if (chord.length > 1) {
      select(note);
      return;
    }
    const current = events[noteIndex];
    if (!current) return;
    if (!notesMatch(current.note, note)) {
      wrongCountRef.current += 1;
      setWrongCount(wrongCountRef.current);
      setWrongNote(note);
      setHint(keyHint(current.note, note));
      setTimeout(() => setWrongNote(null), 260);
      return;
    }

    advance(1);
  };

  const score = Math.max(60, 100 - (wrongCount * 5));

  return (
    <main style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '24px', padding: '48px clamp(12px, 3vw, 28px) 36px', background: 'var(--bg-primary, #0f0f23)', color: 'var(--text-primary, #fff)', fontFamily: 'Inter, system-ui, sans-serif' }}>
      <NoteRunway events={events} bpm={mission.bpm || 60} showReplay={false} time={previewTime} playedCount={previewActiveIndex < 0 ? noteIndex : previewActiveIndex} onExit={() => navigate('/library')} />
      {starts.length > 1 && <nav aria-label="Phrase navigation" style={{ display: 'flex', alignItems: 'center', flexWrap: 'wrap', justifyContent: 'center', gap: 12 }}>
        <button disabled={isPlayingMelody || !page} onClick={() => { setNoteIndex(starts[page - 1]); setJumped(page !== 1); }}>Previous</button>
        <span>Phrase {page + 1} / {starts.length}</span>
        <button disabled={isPlayingMelody || page + 1 === starts.length} onClick={() => { setNoteIndex(starts[page + 1]); setJumped(true); }}>Next phrase</button>
        {starts[page + 1] !== undefined && <small>Up next · {events.slice(starts[page + 1], starts[page + 1] + 3).map(e => e.note).join(' ')}</small>}
        <label><input type="checkbox" disabled={isPlayingMelody} checked={loop} onChange={e => setLoop(e.target.checked)} /> Loop phrase</label>
        {jumped && <button disabled={isPlayingMelody} onClick={() => { setNoteIndex(0); setJumped(false); }}>{onComplete ? 'Restart for credit' : 'Restart preview'}</button>}
      </nav>}
      <header style={{ textAlign: 'center' }}>
        <p style={{ margin: 0, color: 'var(--text-secondary, #9ca3af)', fontSize: '0.75rem', letterSpacing: '0.14em', textTransform: 'uppercase' }}>Learn</p>
        <h1 style={{ margin: '8px 0 0', fontSize: 'clamp(1.5rem, 4vw, 2.4rem)' }}>{mission.title}</h1>
        <div style={{ marginTop: '12px' }}>
          {draftId && <button style={{ marginRight: 12 }} onClick={() => navigate(`/song/${draftId}/edit?phrase=${page + 1}`)}>Edit phrase</button>}
          <button
            onClick={isPlayingMelody ? stopMelody : () => void playMelody()}
            style={{
              padding: '8px 16px',
              borderRadius: '8px',
              border: '1px solid var(--accent-primary)',
              background: isPlayingMelody ? 'var(--accent-primary)' : 'rgba(34, 197, 94, 0.15)',
              color: isPlayingMelody ? 'var(--text-on-accent)' : '#fff',
              cursor: 'pointer',
              fontSize: '0.85rem',
              fontWeight: 600,
            }}
          >
            {isPlayingMelody ? 'Stop listening' : 'Listen first'}
          </button>
          <button type="button" onClick={() => { stopMelody(); document.querySelector<HTMLButtonElement>('button[aria-label*="target note"]')?.focus(); }}
            style={{ marginLeft: 10, padding: '8px 16px', borderRadius: 8, background: 'var(--accent-primary)', color: 'var(--text-on-accent)' }}>Play now</button>
        </div>
      </header>
      {chord.length > 1 && check(chord.map(event => event.note), () => advance(chord.length), isPlayingMelody)}
      <FocusKeyboard
        instruments
        melody={melodyOnly(events) && !isPlayingMelody}
        key={page} untimed notes={events.slice(starts[page], starts[page + 1]).map(event => event.note)}
        activeNote={previewTime === undefined ? events[noteIndex]?.note :
          preview && previewTime < preview.relative_time + preview.duration ? preview.note : undefined}
        wrongNote={wrongNote}
        onPianoNote={note => handleNotePlay(note.name)}
      />
      <div role="status" style={{ color: 'var(--text-secondary, #9ca3af)', fontSize: '0.8rem' }}>
        {hint && chord.length <= 1 ? hint : chord.length > 1 ? chord.map(event => event.note).join(' + ') : noteIndex < events.length ? 'Play the highlighted key. Take your time.' : onComplete ? `Lesson complete · ${score}%` : 'Preview complete'}
      </div>
    </main>
  );
};
