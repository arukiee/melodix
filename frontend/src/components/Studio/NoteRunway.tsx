import { cueAt, phraseStarts } from '../../services/phraseWindow';
import { useMemo, useEffect, useRef } from 'react';
import { Volume2, X } from 'lucide-react';
import type { ExpectedEvent } from '../../api/practice';
import { audioEngine } from '../../services/audioEngine';
import styles from './NoteRunway.module.css';

interface NoteRunwayProps {
  events: ExpectedEvent[];
  bpm: number;
  playedCount: number;
  onExit: () => void;
  time?: number;
  showLetters?: boolean;
  showReplay?: boolean;
  noteStates?: Array<'on-time' | 'wrong' | 'early' | 'late' | 'missed' | 'extra'>;
  extraNotes?: string[];
}

export function NoteRunway({
  events,
  bpm,
  playedCount,
  onExit,
  time,
  showLetters = true,
  showReplay = true,
  noteStates,
  extraNotes = [],
}: NoteRunwayProps) {
  const starts = useMemo(() => phraseStarts(events), [events]);
  const page = Math.max(0, starts.findLastIndex(i => i <= playedCount));
  const start = starts[page] ?? 0;
  const visible = events.slice(start, starts[page + 1]);
  const longest = Math.max(2, ...visible.map(e => e.duration * bpm / 60));
  const timersRef = useRef<ReturnType<typeof setTimeout>[]>([]);

  useEffect(() => () => {
    timersRef.current.forEach(timer => clearTimeout(timer));
  }, []);

  const replayPhrase = async () => {
    if (!audioEngine.isInitialized()) await audioEngine.init();
    timersRef.current.forEach(timer => clearTimeout(timer));
    timersRef.current = events.map(event => setTimeout(() => {
      audioEngine.playNote(event.note, 1.0, event.duration);
    }, Math.max(0, event.relative_time * 1000)));
  };

  return (
    <section className={styles.wrapper}>
      <button className={styles.exitButton} onClick={onExit} aria-label="Exit lesson" title="Exit lesson">
        <X size={18} />
      </button>
      <div className={styles.progressTrack} aria-label={`${playedCount} of ${events.length} notes completed`}>
        <div className={styles.progressFill} style={{ width: `${events.length ? (playedCount / events.length) * 100 : 0}%` }} />
      </div>
      <span className={styles.progressLabel}>{playedCount} / {events.length}</span>
      {showReplay && (
        <button className={styles.replayButton} onClick={() => void replayPhrase()} aria-label="Replay phrase" title="Replay phrase">
          <Volume2 size={20} />
        </button>
      )}
      <div className={styles.track}>
        {visible.map((event, offset) => {
          const index = start + offset;
          const cue = time === undefined ? null : cueAt(event, time);
          const active = cue ? cue === 'press' || cue === 'hold'
            : event.relative_time === events[playedCount]?.relative_time;
          const beats = Number((event.duration * bpm / 60).toFixed(2));
          return <div
            className={`${styles.note} ${!active && index < playedCount ? styles.played : ''} ${active ? styles.current : ''} ${noteStates?.[index] ? styles[noteStates[index]] : ''}`}
            key={event.id ?? index}
            aria-current={active ? 'step' : undefined}
          >
            {showLetters ? event.note : ''}
            <small>{cue && cue !== 'next' ? cue : beats + (beats === 1 ? ' beat' : ' beats')}</small>
            <span role="img" aria-label={`Hold for ${beats} ${beats === 1 ? 'beat' : 'beats'}`}
              style={{ position: 'absolute', bottom: 6, height: 4, borderRadius: 3, background: 'currentColor', width: `${beats * 86 / longest}%` }} />
          </div>;
        })}
        {extraNotes.slice(0, 3).map((note, index) => (
          <div className={`${styles.note} ${styles.extra}`} key={`extra-${note}-${index}`}>
            {showLetters ? note : ''}
          </div>
        ))}
        {extraNotes.length > 3 && <span>+{extraNotes.length - 3} extra</span>}
      </div>
    </section>
  );
}
