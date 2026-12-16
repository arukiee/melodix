import React, { useEffect, useRef } from 'react';
import { Volume2, X } from 'lucide-react';
import type { ExpectedEvent } from '../../api/practice';
import { audioEngine } from '../../services/audioEngine';
import styles from './NoteRunway.module.css';

interface NoteRunwayProps {
  events: ExpectedEvent[];
  playedCount: number;
  onExit: () => void;
  playheadPosition?: number;
  showLetters?: boolean;
  showReplay?: boolean;
  noteStates?: Array<'on-time' | 'wrong' | 'early' | 'late' | 'missed' | 'extra'>;
  extraNotes?: string[];
}

export function NoteRunway({
  events,
  playedCount,
  onExit,
  playheadPosition,
  showLetters = true,
  showReplay = true,
  noteStates,
  extraNotes = [],
}: NoteRunwayProps) {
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
        {events.map((event, index) => (
          <div
            className={`${styles.note} ${index < playedCount ? styles.played : ''} ${index === playedCount ? styles.current : ''} ${noteStates?.[index] ? styles[noteStates[index]] : ''}`}
            key={`${event.note}-${index}`}
          >
            {showLetters ? event.note : ''}
          </div>
        ))}
        {extraNotes.map((note, index) => (
          <div className={`${styles.note} ${styles.extra}`} key={`extra-${note}-${index}`}>
            {showLetters ? note : ''}
          </div>
        ))}
        {playheadPosition !== undefined && (
          <div className={styles.playhead} style={{ left: `${Math.min(1, Math.max(0, playheadPosition)) * 100}%` }} />
        )}
      </div>
    </section>
  );
}
