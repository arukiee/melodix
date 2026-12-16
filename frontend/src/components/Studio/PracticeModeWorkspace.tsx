import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import type {
  PracticeMission,
  LyricAlignment,
  SongPhrase,
  ScoreResponse,
  ScoreSegmentPayload,
} from '../../api/practice';
import { practiceApi } from '../../api/practice';
import { FocusKeyboard } from './FocusKeyboard';
import { NoteRunway } from './NoteRunway';
import { scoreNotes } from '../../services/noteScoring';
import { liveNoteDetector, MicrophonePermissionError } from '../../services/liveNoteDetector';
import { apiClient } from '../../api/client';
import { audioEngine } from '../../services/audioEngine';
import { noteFromName } from '../../services/pianoNotes';
import { usePracticeClock } from '../../hooks/usePracticeClock';

type TempoChoice = 'slower' | 'normal';
type AttemptState = 'ready' | 'counting' | 'playing' | 'review';
type NoteState = 'on-time' | 'wrong' | 'early' | 'late' | 'missed' | 'extra';

interface PracticeModeWorkspaceProps {
  mission: PracticeMission;
  lyricAlignment: LyricAlignment | null | undefined;
  phrases: SongPhrase[] | null | undefined;
  scoreTarget: { songId: string } | { jobId: string };
  onComplete: (score?: number) => void;
}

export const PracticeModeWorkspace: React.FC<PracticeModeWorkspaceProps> = ({
  mission,
  scoreTarget,
  onComplete,
}) => {
  const navigate = useNavigate();
  const events = mission.expectedEvents ?? [];
  const [tempo, setTempo] = useState<TempoChoice>('normal');
  const [state, setState] = useState<AttemptState>('ready');
  usePracticeClock(state === 'playing');
  const [countIn, setCountIn] = useState(0);
  const [playheadPosition, setPlayheadPosition] = useState(0);
  const [scoreResult, setScoreResult] = useState<ScoreResponse | null>(null);
  const [scoreError, setScoreError] = useState<string | null>(null);
  const [noteStates, setNoteStates] = useState<NoteState[]>([]);
  const [extraNotes, setExtraNotes] = useState<string[]>([]);
  const [isListening, setIsListening] = useState(false);
  const [microphoneEnabled, setMicrophoneEnabled] = useState(false);
  const [microphoneError, setMicrophoneError] = useState<string | null>(null);
  const [detectedNote, setDetectedNote] = useState<string | null>(null);
  const [speakerMuted, setSpeakerMuted] = useState(false);
  const attemptStartRef = useRef<number | null>(null);
  const stateRef = useRef<AttemptState>('ready');
  const playedNotesRef = useRef<ScoreSegmentPayload['student_notes']>([]);
  const animationRef = useRef<number | null>(null);
  const countTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const listeningTimersRef = useRef<number[]>([]);
  const microphoneUnsubscribeRef = useRef<(() => void) | null>(null);

  const tempoScale = tempo === 'slower' ? 0.75 : 1;
  const totalDuration = useMemo(() => {
    const lastEvent = events.reduce((latest, event) => Math.max(latest, event.relative_time + event.duration), 0);
    const beatDuration = 60 / (mission.bpm || 60);
    return Math.max(lastEvent, events.length * beatDuration) / tempoScale;
  }, [events, mission.bpm, tempoScale]);
  const activeIndex = Math.min(events.length - 1, Math.floor(playheadPosition * Math.max(1, events.length)));
  const showLetters = !(mission.simplified === false && (mission.levelNumber ?? 0) >= 4);

  const stopListening = () => {
    listeningTimersRef.current.forEach(clearTimeout);
    listeningTimersRef.current = [];
    if (animationRef.current !== null) cancelAnimationFrame(animationRef.current);
    animationRef.current = null;
    setIsListening(false);
    setPlayheadPosition(0);
  };

  const stopMicrophone = () => {
    microphoneUnsubscribeRef.current?.();
    microphoneUnsubscribeRef.current = null;
    liveNoteDetector.stopListening();
    setMicrophoneEnabled(false);
  };

  const startMicrophone = async () => {
    setMicrophoneError(null);
    try {
      await liveNoteDetector.startListening();
      microphoneUnsubscribeRef.current = liveNoteDetector.subscribe((note, pitch) => {
        setDetectedNote(note);
        window.setTimeout(() => setDetectedNote(null), 800);
        if (stateRef.current !== 'playing') return;
        const startedAt = attemptStartRef.current ?? performance.now();
        attemptStartRef.current = startedAt;
        const expected = events[playedNotesRef.current.length];
        playedNotesRef.current = [...playedNotesRef.current, {
          note,
          onset: (performance.now() - startedAt) / 1000,
          velocity: 64,
          duration: expected?.duration ?? 0,
        }];
      });
      setMicrophoneEnabled(true);
    } catch (error) {
      setMicrophoneError(error instanceof MicrophonePermissionError
        ? error.message
        : 'Microphone input is unavailable. Keyboard input remains available.');
    }
  };

  const startListening = async () => {
    if (!events.length) return;
    stopListening();
    setIsListening(true);
    setPlayheadPosition(0);

    const { audioEngine } = await import('../../services/audioEngine');
    if (!audioEngine.isInitialized()) await audioEngine.init();

    const startedAt = performance.now();
    const tick = (now: number) => {
      const elapsed = (now - startedAt) / 1000;
      const position = Math.min(1, elapsed / totalDuration);
      setPlayheadPosition(position);
      if (position >= 1) {
        setIsListening(false);
        setPlayheadPosition(0);
        animationRef.current = null;
      } else {
        animationRef.current = requestAnimationFrame(tick);
      }
    };
    animationRef.current = requestAnimationFrame(tick);

    events.forEach(event => {
      const delayMs = (event.relative_time / tempoScale) * 1000;
      const tid = window.setTimeout(() => {
        audioEngine.playNote(event.note, 1.0, Math.max(0.3, event.duration / tempoScale));
      }, delayMs);
      listeningTimersRef.current.push(tid);
    });
  };

  useEffect(() => () => {
    if (animationRef.current !== null) cancelAnimationFrame(animationRef.current);
    if (countTimerRef.current) clearInterval(countTimerRef.current);
    listeningTimersRef.current.forEach(clearTimeout);
    stopMicrophone();
  }, []);

  const finishAttempt = async (studentNotes: ScoreSegmentPayload['student_notes']) => {
    const liveScore = scoreNotes(
      events.map(event => ({
        pitch: noteFromName(event.note)?.midi ?? -1,
        startTime: event.relative_time / tempoScale,
        duration: event.duration / tempoScale,
      })),
      studentNotes.map(note => ({
        pitch: noteFromName(note.note)?.midi ?? -1,
        time: note.onset,
      })),
    );
    setNoteStates(liveScore.notes.map(note => (
      note.result === 'correct' ? 'on-time'
        : note.result === 'wrong_pitch' ? 'wrong'
          : note.result
    )));
    setExtraNotes(liveScore.extraNotes.map(note => String(note.pitch)));
    const payload: ScoreSegmentPayload = {
      segment_id: mission.id,
      mission_id: mission.id,
      student_notes: studentNotes,
      reference_notes: events.map(event => ({
        note: event.note,
        // Same clock as the student's onsets: the slowed-down playback.
        onset: event.relative_time / tempoScale,
        velocity: 64,
        duration: event.duration / tempoScale,
      })),
      ...( 'songId' in scoreTarget
        ? { song_id: scoreTarget.songId }
        : { processing_job_id: scoreTarget.jobId }),
    };

    setScoreResult(null);
    setScoreError(null);
    try {
      const result = await practiceApi.scoreSegment(payload);
      if ('songId' in scoreTarget) {
        const session = await apiClient.post<{ id: string }>('/students/me/sessions', {
          song_id: scoreTarget.songId,
          phase: 1,
          accuracy: result.segment.accuracy_score * 100,
          bpm: Math.round((mission.bpm || 60) * tempoScale),
          target_bpm: Math.round(mission.bpm || 60),
          duration_seconds: Math.round(totalDuration),
        });
        const alignedResults = result.segment.error_tags.flatMap(error => {
          if (error.classification === 'extra' || error.reference_index == null) return [];
          const reference = events[error.reference_index];
          const played = error.student_index == null ? null : studentNotes[error.student_index];
          const expectedPitch = reference ? noteFromName(reference.note)?.midi : null;
          if (expectedPitch == null) return [];
          return [{
            expected_pitch: expectedPitch,
            played_pitch: played ? noteFromName(played.note)?.midi ?? null : null,
            result_type: error.classification as 'correct' | 'wrong_pitch' | 'early' | 'late' | 'missed',
            timing_offset_ms: played ? Math.round((played.onset - reference.relative_time / tempoScale) * 1000) : null,
            transcription_note_id: reference.note_id ?? null,
          }];
        });
        await practiceApi.saveNoteResults(session.data.id, alignedResults);
      }
      setScoreResult(result);
    } catch (error) {
      setScoreError(error instanceof Error ? error.message : 'Unable to score this attempt.');
    }
    setState('review');
  };

  const startAttempt = () => {
    if (!events.length) return;
    stopListening();
    if (animationRef.current !== null) cancelAnimationFrame(animationRef.current);
    setScoreResult(null);
    setScoreError(null);
    setNoteStates([]);
    setExtraNotes([]);
    setPlayheadPosition(0);
    playedNotesRef.current = [];
    attemptStartRef.current = null;
    setCountIn(4);
    setState('counting');
    stateRef.current = 'counting';
    let remaining = 4;
    countTimerRef.current = setInterval(() => {
      remaining -= 1;
      setCountIn(remaining);
      if (remaining <= 0) {
        if (countTimerRef.current) clearInterval(countTimerRef.current);
        const startedAt = performance.now();
        attemptStartRef.current = startedAt;
        setState('playing');
        stateRef.current = 'playing';
        const tick = (now: number) => {
          const elapsed = (now - startedAt) / 1000;
          const position = Math.min(1, elapsed / totalDuration);
          setPlayheadPosition(position);
          if (position >= 1) {
            animationRef.current = null;
            void finishAttempt(playedNotesRef.current);
            stateRef.current = 'review';
          } else {
            animationRef.current = requestAnimationFrame(tick);
          }
        };
        animationRef.current = requestAnimationFrame(tick);
      }
    }, 500);
  };

  const handleKeyPress = (note: string) => {
    if (state !== 'playing') return;
    const startedAt = attemptStartRef.current ?? performance.now();
    attemptStartRef.current = startedAt;
    const expected = events[playedNotesRef.current.length];
    playedNotesRef.current = [...playedNotesRef.current, {
      note,
      onset: (performance.now() - startedAt) / 1000,
      velocity: 64,
      duration: expected?.duration ?? 0,
    }];
  };

  const feedbackLines = scoreResult?.segment.error_tags
    .filter(error => error.tags.some(tag => tag !== 'correct'))
    .slice(0, 3)
    .map(error => error.stu_note === null
      ? `Note ${error.position + 1} was missed`
      : error.tags.includes('pitch_error')
        ? `You played ${error.stu_note} where ${error.ref_note} was expected`
        : `Note ${error.position + 1} was played early or late`) ?? [];

  return (
    <main style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '24px', padding: '24px 28px 36px', background: 'var(--bg-primary, #0f0f23)', color: 'var(--text-primary, #fff)', fontFamily: 'Inter, system-ui, sans-serif' }}>
      <NoteRunway
        events={events}
        playedCount={state === 'review' ? events.length : Math.floor(playheadPosition * events.length)}
        onExit={() => navigate('/library')}
        playheadPosition={state === 'playing' || state === 'counting' || isListening ? playheadPosition : undefined}
        showLetters={showLetters}
        noteStates={noteStates}
        extraNotes={extraNotes}
      />
      <header style={{ textAlign: 'center' }}>
        <p style={{ margin: 0, color: 'var(--text-secondary, #9ca3af)', fontSize: '0.75rem', letterSpacing: '0.14em', textTransform: 'uppercase' }}>Practice</p>
        <h1 style={{ margin: '8px 0 0', fontSize: 'clamp(1.5rem, 4vw, 2.4rem)' }}>{mission.title}</h1>
      </header>

      <div style={{ display: 'flex', gap: '10px', alignItems: 'center', flexWrap: 'wrap', justifyContent: 'center' }}>
        <button
          type="button"
          onClick={() => (microphoneEnabled ? stopMicrophone() : void startMicrophone())}
          style={{ padding: '8px 12px', borderRadius: '8px', border: '1px solid var(--border-color)', background: microphoneEnabled ? 'rgba(34, 197, 94, 0.18)' : 'var(--bg-card)', color: '#fff' }}
        >
          {microphoneEnabled ? 'Mic on' : 'Use microphone'}
        </button>
        <button
          type="button"
          onClick={() => {
            const muted = !speakerMuted;
            setSpeakerMuted(muted);
            audioEngine.setMuted(muted);
          }}
          style={{ padding: '8px 12px', borderRadius: '8px', border: '1px solid var(--border-color)', background: speakerMuted ? 'rgba(245, 158, 11, 0.18)' : 'var(--bg-card)', color: '#fff' }}
        >
          {speakerMuted ? 'Speaker off' : 'Speaker on'}
        </button>
        {detectedNote && <span style={{ color: '#86efac' }}>Detected {detectedNote}</span>}
        {microphoneError && <span style={{ color: '#fca5a5' }}>{microphoneError}</span>}
      </div>

      {state === 'counting' && <div style={{ fontSize: '2rem', color: 'var(--text-secondary, #9ca3af)' }}>{countIn}</div>}
      {state === 'ready' && (
        <div style={{ display: 'flex', gap: '10px', alignItems: 'center' }}>
          <button onClick={() => setTempo('slower')} style={{ padding: '9px 14px', borderRadius: '8px', border: '1px solid var(--border-color)', background: tempo === 'slower' ? 'var(--accent-primary)' : 'var(--bg-card)', color: tempo === 'slower' ? 'var(--text-on-accent)' : '#fff', cursor: 'pointer' }}>Slower</button>
          <button onClick={() => setTempo('normal')} style={{ padding: '9px 14px', borderRadius: '8px', border: '1px solid var(--border-color)', background: tempo === 'normal' ? 'var(--accent-primary)' : 'var(--bg-card)', color: tempo === 'normal' ? 'var(--text-on-accent)' : '#fff', cursor: 'pointer' }}>Normal</button>
          <button
            onClick={isListening ? stopListening : () => void startListening()}
            style={{
              padding: '9px 16px',
              borderRadius: '8px',
              border: '1px solid var(--accent-primary)',
              background: isListening ? 'var(--accent-primary)' : 'rgba(59, 130, 246, 0.15)',
              color: isListening ? 'var(--text-on-accent)' : '#fff',
              cursor: 'pointer',
              fontWeight: 600,
            }}
          >
            {isListening ? 'Stop' : 'Listen first'}
          </button>
          <button onClick={startAttempt} style={{ padding: '10px 24px', border: 0, borderRadius: '8px', background: '#22c55e', color: '#052e16', fontWeight: 700, cursor: 'pointer' }}>Start</button>
        </div>
      )}

      {state === 'review' && (
        <section style={{ width: 'min(980px, 100%)', color: 'var(--text-secondary, #9ca3af)', fontSize: '0.9rem' }}>
          {scoreResult && <strong style={{ color: '#86efac' }}>Accuracy: {(scoreResult.segment.accuracy_score * 100).toFixed(1)}%</strong>}
          {scoreError && <div style={{ color: '#fca5a5', marginTop: '6px' }}>{scoreError}</div>}
          {feedbackLines?.map(line => <div key={line} style={{ marginTop: '6px' }}>{line}</div>)}
          <div style={{ display: 'flex', gap: '10px', marginTop: '16px' }}>
            <button onClick={startAttempt} style={{ padding: '9px 16px', borderRadius: '8px', border: '1px solid var(--border-color)', background: 'var(--bg-card)', color: '#fff', cursor: 'pointer' }}>Try again</button>
            <button onClick={() => onComplete(scoreResult ? scoreResult.segment.accuracy_score * 100 : undefined)} style={{ padding: '9px 16px', borderRadius: '8px', border: 0, background: '#22c55e', color: '#052e16', fontWeight: 700, cursor: 'pointer' }}>Continue</button>
          </div>
        </section>
      )}

      <FocusKeyboard
        notes={events.map(event => event.note)}
        activeNote={(state === 'playing' || isListening) ? events[activeIndex]?.note : undefined}
        onNotePlay={handleKeyPress}
      />
    </main>
  );
};
