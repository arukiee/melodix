import React, { useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import type { PracticeMission, LyricAlignment } from '../../api/practice';
import { FocusKeyboard } from './FocusKeyboard';
import { NoteRunway } from './NoteRunway';

const PITCH_CLASS: Record<string, number> = {
  C: 0, 'C#': 1, Db: 1, D: 2, 'D#': 3, Eb: 3, E: 4, F: 5,
  'F#': 6, Gb: 6, G: 7, 'G#': 8, Ab: 8, A: 9, 'A#': 10, Bb: 10, B: 11,
};

function noteToMidi(note: string) {
  const match = note.trim().match(/^([A-G][#b]?)(\d+)$/);
  return match ? (Number(match[2]) + 1) * 12 + (PITCH_CLASS[match[1]] ?? 0) : null;
}

function notesMatch(expected: string, played: string) {
  const expectedMidi = noteToMidi(expected);
  const playedMidi = noteToMidi(played);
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

    events.forEach((event, idx) => {
      const delay = idx * 600;
      const tid = window.setTimeout(() => {
        setPreviewActiveIndex(idx);
        audioEngine.playNote(event.note, 1.0, 0.5);
        if (idx === events.length - 1) {
          window.setTimeout(() => {
            setIsPlayingMelody(false);
            setPreviewActiveIndex(null);
          }, 600);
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
    <main style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '28px', padding: '24px 28px 36px', background: 'var(--bg-primary, #0f0f23)', color: 'var(--text-primary, #fff)', fontFamily: 'Inter, system-ui, sans-serif' }}>
      <NoteRunway events={events} playedCount={previewActiveIndex !== null ? previewActiveIndex + 1 : noteIndex} onExit={() => navigate('/library')} />
      <header style={{ textAlign: 'center' }}>
        <p style={{ margin: 0, color: 'var(--text-secondary, #9ca3af)', fontSize: '0.75rem', letterSpacing: '0.14em', textTransform: 'uppercase' }}>Guided lesson</p>
        <h1 style={{ margin: '8px 0 0', fontSize: 'clamp(1.5rem, 4vw, 2.4rem)' }}>Play the following notes</h1>
        <div style={{ marginTop: '12px' }}>
          <button
            onClick={isPlayingMelody ? stopMelody : () => void playMelody()}
            style={{
              padding: '8px 16px',
              borderRadius: '8px',
              border: '1px solid var(--accent-primary)',
              background: isPlayingMelody ? 'var(--accent-primary)' : 'rgba(34, 197, 94, 0.15)',
              color: '#fff',
              cursor: 'pointer',
              fontSize: '0.85rem',
              fontWeight: 600,
            }}
          >
            {isPlayingMelody ? '⏹ Stop Listening' : '🎧 Listen to Melody'}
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
