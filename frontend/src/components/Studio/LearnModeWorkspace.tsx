import React, { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import type { PracticeMission, LyricAlignment } from '../../api/practice';
import { FocusKeyboard } from './FocusKeyboard';
import { NoteRunway } from './NoteRunway';
import { noteFromName } from '../../services/pianoNotes';
import { usePracticeClock } from '../../hooks/usePracticeClock';

function notesMatch(expected: string, played: string) {
  const expectedMidi = noteFromName(expected)?.midi ?? null;
  const playedMidi = noteFromName(played)?.midi ?? null;
  return expectedMidi !== null && playedMidi !== null
    ? expectedMidi === playedMidi
    : expected.replace(/\d+$/, '').toUpperCase() === played.replace(/\d+$/, '').toUpperCase();
}

interface LearnModeWorkspaceProps {
  mission: PracticeMission;
  lyricAlignment: LyricAlignment | null | undefined;
  onComplete: (score?: number) => void;
}

export const LearnModeWorkspace: React.FC<LearnModeWorkspaceProps> = ({ mission, onComplete }) => {
  usePracticeClock(true);
  const navigate = useNavigate();
  const events = mission.expectedEvents ?? [];
  const [noteIndex, setNoteIndex] = useState(0);
  const [wrongCount, setWrongCount] = useState(0);
  const [wrongNote, setWrongNote] = useState<string | null>(null);
  const [isPlayingMelody, setIsPlayingMelody] = useState(false);
  const [previewActiveIndex, setPreviewActiveIndex] = useState<number | null>(null);
  const wrongCountRef = useRef(0);
  const playbackTimersRef = useRef<number[]>([]);

  const stopMelody = () => {
    playbackTimersRef.current.forEach(clearTimeout);
    playbackTimersRef.current = [];
    setIsPlayingMelody(false);
    setPreviewActiveIndex(null);
  };

  const playMelody = async () => {
    if (!events.length) return;
    stopMelody();
    setIsPlayingMelody(true);

    const { audioEngine } = await import('../../services/audioEngine');
    if (!audioEngine.isInitialized()) await audioEngine.init();

    // Play the song's own rhythm: each note at its time and for its length.
    const firstTime = events[0].relative_time;
    events.forEach((event, idx) => {
      const delay = (event.relative_time - firstTime) * 1000;
      const tid = window.setTimeout(() => {
        setPreviewActiveIndex(idx);
        audioEngine.playNote(event.note, 1.0, event.duration);
        if (idx === events.length - 1) {
          window.setTimeout(() => {
            setIsPlayingMelody(false);
            setPreviewActiveIndex(null);
          }, event.duration * 1000);
        }
      }, delay);
      playbackTimersRef.current.push(tid);
    });
  };

  React.useEffect(() => () => stopMelody(), []);

  const handleNotePlay = (note: string) => {
    const current = events[noteIndex];
    if (!current) return;
    if (!notesMatch(current.note, note)) {
      wrongCountRef.current += 1;
      setWrongCount(wrongCountRef.current);
      setWrongNote(note);
      setTimeout(() => setWrongNote(null), 260);
      return;
    }

    const nextIndex = noteIndex + 1;
    setWrongNote(null);
    setNoteIndex(nextIndex);
    if (nextIndex >= events.length) {
      onComplete(Math.max(60, 100 - (wrongCountRef.current * 5)));
    }
  };

  const score = Math.max(60, 100 - (wrongCount * 5));

  return (
    <main style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '24px', padding: '24px 28px 36px', background: 'var(--bg-primary, #0f0f23)', color: 'var(--text-primary, #fff)', fontFamily: 'Inter, system-ui, sans-serif' }}>
      <NoteRunway events={events} playedCount={previewActiveIndex !== null ? previewActiveIndex + 1 : noteIndex} onExit={() => navigate('/library')} />
      <header style={{ textAlign: 'center' }}>
        <p style={{ margin: 0, color: 'var(--text-secondary, #9ca3af)', fontSize: '0.75rem', letterSpacing: '0.14em', textTransform: 'uppercase' }}>Learn</p>
        <h1 style={{ margin: '8px 0 0', fontSize: 'clamp(1.5rem, 4vw, 2.4rem)' }}>{mission.title}</h1>
        <div style={{ marginTop: '12px' }}>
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
            {isPlayingMelody ? 'Stop listening' : 'Listen to melody'}
          </button>
        </div>
      </header>
      <FocusKeyboard
        notes={events.map(event => event.note)}
        activeNote={previewActiveIndex !== null ? events[previewActiveIndex]?.note : events[noteIndex]?.note}
        wrongNote={wrongNote}
        onNotePlay={handleNotePlay}
      />
      <div style={{ color: 'var(--text-secondary, #9ca3af)', fontSize: '0.8rem' }}>
        {noteIndex < events.length ? 'Play the highlighted key' : `Lesson complete · ${score}%`}
      </div>
    </main>
  );
};
