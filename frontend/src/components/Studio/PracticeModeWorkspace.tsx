import { endTime, phraseStarts } from '../../services/phraseWindow';
import { melodyOnly, type NoteEvent } from '../../services/inputSource';
import React, { useEffect, useMemo, useRef, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import type {
  PracticeMission,
  ExpectedEvent,
  LyricAlignment,
  SongPhrase,
  ScoreResponse,
  ScoreSegmentPayload,
} from '../../api/practice';
import { practiceApi } from '../../api/practice';
import { FocusKeyboard } from './FocusKeyboard';
import { NoteRunway } from './NoteRunway';
import { scoreNotes, type NoteResultType } from '../../services/noteScoring';
import { buildMistakeDrill } from '../../services/mistakeDrill';
import { coachPress, coachRelease, type CoachHit } from '../../services/liveCoach';

const EARLY_GRACE_MS = 150;
import { apiClient } from '../../api/client';
import { audioEngine } from '../../services/audioEngine';
import { noteFromName } from '../../services/pianoNotes';
import { usePracticeClock } from '../../hooks/usePracticeClock';

type TempoChoice = 'slower' | 'normal';
type AttemptState = 'ready' | 'counting' | 'playing' | 'review';
type NoteState = 'on-time' | 'wrong' | 'early' | 'late' | 'missed' | 'extra';

interface PracticeModeWorkspaceProps {
  mission: PracticeMission;
  reviewedMission?: string;
  lyricAlignment: LyricAlignment | null | undefined;
  phrases: SongPhrase[] | null | undefined;
  scoreTarget: { songId: string } | { jobId: string };
  phase: number;
  onComplete: (score: number, sessionId?: string) => void;
}

export const PracticeModeWorkspace: React.FC<PracticeModeWorkspaceProps> = ({
  mission,
  reviewedMission,
  scoreTarget,
  phase,
  onComplete,
}) => {
  const navigate = useNavigate();
  const sessionId = useRef<string | undefined>(undefined);
  const [drill, setDrill] = useState<{ events: ExpectedEvent[]; reason: string } | null>(null);
  const [suggestedDrill, setSuggestedDrill] = useState<typeof drill>(null);
  const [drillAccuracy, setDrillAccuracy] = useState<number | null>(null);
  const full = mission.expectedEvents ?? [];
  const starts = useMemo(() => phraseStarts(full), [full]);
  const [page, setPage] = useState<number | null>(null);
  const events = drill?.events ?? full;
  const [tempo, setTempo] = useState<TempoChoice>('normal');
  const [state, setState] = useState<AttemptState>('ready');
  usePracticeClock(state === 'playing');
  const [cue, setCue] = useState('');
  const coachHits = useRef<CoachHit[]>([]);
  const [coachReview, setCoachReview] = useState<string | null>(null);
  const held = useRef(new Map<number, ScoreSegmentPayload['student_notes'][number]>());
  const [countIn, setCountIn] = useState(0);
  const [playheadPosition, setPlayheadPosition] = useState(0);
  const [scoreResult, setScoreResult] = useState<ScoreResponse | null>(null);
  const [scoreError, setScoreError] = useState<string | null>(null);
  const [noteStates, setNoteStates] = useState<NoteState[]>([]);
  const [extraNotes, setExtraNotes] = useState<string[]>([]);
  const [isListening, setIsListening] = useState(false);
  const [speakerMuted, setSpeakerMuted] = useState(false);
  const attemptStartRef = useRef<number | null>(null);
  const stateRef = useRef<AttemptState>('ready');
  const playedNotesRef = useRef<ScoreSegmentPayload['student_notes']>([]);
  const animationRef = useRef<number | null>(null);
  const countTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const listeningTimersRef = useRef<number[]>([]);

  const tempoScale = tempo === 'slower' ? 0.75 : 1;
  const totalDuration = useMemo(() => {
    const lastEvent = endTime(events);
    const beatDuration = 60 / (mission.bpm || 60);
    return Math.max(lastEvent, beatDuration) / tempoScale + 0.15;
  }, [events, mission.bpm, tempoScale]);
  const activeIndex = events.findLastIndex(event =>
    event.relative_time / tempoScale <= playheadPosition * totalDuration);
  const showLetters = !(mission.simplified === false && (mission.levelNumber ?? 0) >= 4);

  const stopListening = () => {
    listeningTimersRef.current.forEach(clearTimeout);
    listeningTimersRef.current = [];
    if (animationRef.current !== null) cancelAnimationFrame(animationRef.current);
    animationRef.current = null;
    setIsListening(false);
    setPlayheadPosition(0);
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
        audioEngine.playNote(event.note, 1.0, event.duration / tempoScale);
      }, delayMs);
      listeningTimersRef.current.push(tid);
    });
  };

  useEffect(() => () => {
    if (animationRef.current !== null) cancelAnimationFrame(animationRef.current);
    if (countTimerRef.current) clearInterval(countTimerRef.current);
    listeningTimersRef.current.forEach(clearTimeout);
  }, []);

  const finishAttempt = async (studentNotes: ScoreSegmentPayload['student_notes']) => {
    const showResults = (notes: { result: NoteResultType }[], extras: string[]) => {
      setNoteStates(notes.map(({ result }) => result === 'correct' ? 'on-time' : result === 'wrong_pitch' ? 'wrong' : result));
      setExtraNotes(extras);
    };
    if (drill) {
      const liveScore = scoreNotes(
        events.map(event => ({
          pitch: event.midi ?? noteFromName(event.note)?.midi ?? -1,
          startTime: event.relative_time / tempoScale,
          duration: event.duration / tempoScale,
        })),
        studentNotes.map(note => ({
          pitch: noteFromName(note.note)?.midi ?? -1,
          time: note.onset,
          duration: note.duration,
        })),
      );
      showResults(liveScore.notes, liveScore.extraNotes.map(note => String(note.pitch)));
      setDrillAccuracy(liveScore.accuracy * 100);
      setState('review');
      return;
    }
    const payload: ScoreSegmentPayload = {
      segment_id: mission.id,
      mission_id: mission.id,
      reviewed_mission_id: reviewedMission,
      tempo_scale: tempoScale,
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
          phase,
          accuracy: result.segment.accuracy_score * 100,
          bpm: Math.round((mission.bpm || 60) * tempoScale),
          target_bpm: Math.round(mission.bpm || 60),
          duration_seconds: Math.round(totalDuration),
        });
        const alignedResults = result.segment.error_tags.flatMap(error => {
          if (error.classification === 'extra' || error.reference_index == null) return [];
          const reference = events[error.reference_index];
          const played = error.student_index == null ? null : studentNotes[error.student_index];
          const expectedPitch = reference ? reference.midi ?? noteFromName(reference.note)?.midi : null;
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
        sessionId.current = session.data.id;
        practiceApi.coachSession(session.data.id).then(reply => setCoachReview(reply.message)).catch(() => setCoachReview(''));
      }
      const notes = result.segment.error_tags.flatMap(({ classification }) =>
        classification === 'extra' ? [] : [{ result: classification }]);
      showResults(notes, result.segment.error_tags.flatMap(error =>
        error.classification === 'extra' && error.stu_note ? [error.stu_note] : []));
      setSuggestedDrill(buildMistakeDrill(events, notes));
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
    setSuggestedDrill(null);
    setDrillAccuracy(null);
    setPlayheadPosition(0);
    playedNotesRef.current = [];
    coachHits.current = [];
    setCoachReview(null);
    held.current.clear();
    setCue('');
    attemptStartRef.current = null;
    setCountIn(4);
    setState('counting');
    stateRef.current = 'counting';
    const beatMs = 60000 / ((mission.bpm || 60) * tempoScale);
    const downbeat = performance.now() + 4 * beatMs;
    attemptStartRef.current = downbeat;
    countTimerRef.current = setInterval(() => {
      const remaining = Math.ceil((downbeat - performance.now()) / beatMs);
      setCountIn(remaining);
      if (remaining <= 0) {
        if (countTimerRef.current) clearInterval(countTimerRef.current);
        const startedAt = downbeat;
        attemptStartRef.current = startedAt;
        setState('playing');
        stateRef.current = 'playing';
        const tick = (now: number) => {
          const elapsed = (now - startedAt) / 1000;
          const position = Math.min(1, elapsed / totalDuration);
          setPlayheadPosition(position);
          if (position >= 1) {
            animationRef.current = null;
            stateRef.current = 'review';
            held.current.forEach((_, pitch) => release(pitch));
            void finishAttempt(playedNotesRef.current);
          } else {
            animationRef.current = requestAnimationFrame(tick);
          }
        };
        animationRef.current = requestAnimationFrame(tick);
      }
    }, 16);
  };

  const handleKeyPress = (event: NoteEvent) => {
    const start = attemptStartRef.current;
    // A press just before the downbeat is an early first note, not a stray key: keep it (on time when within 150 ms).
    if (start === null || event.onset < start - EARLY_GRACE_MS || !['playing', 'counting'].includes(stateRef.current)) return;
    const press = { note: event.note, onset: Math.max(0, (event.onset - start) / 1000), velocity: event.velocity, duration: 0 };
    playedNotesRef.current.push(press);
    if (event.source !== 'microphone') held.current.set(event.pitch, press);
    // Song time and the slowed BPM, so the coach compares against the tempo the learner chose.
    const cue = coachPress(events, coachHits.current, event.note, press.onset * tempoScale, (mission.bpm || 60) * tempoScale);
    setCue(cue);
  };

  const release = (pitch: number) => {
    const press = held.current.get(pitch);
    if (press && attemptStartRef.current !== null) {
      press.duration = Math.max(0, (performance.now() - attemptStartRef.current) / 1000 - press.onset);
      held.current.delete(pitch);
      if (stateRef.current === 'playing') {
        const hint = coachRelease(events, press.note, press.onset * tempoScale, (press.onset + press.duration) * tempoScale, mission.bpm || 60);
        if (hint) setCue(hint);
      }
    }
  };

  const chooseDrill = (nextDrill: typeof drill) => {
    setPage(null);
    setDrill(nextDrill);
    setSuggestedDrill(null);
    setDrillAccuracy(null);
    setTempo(nextDrill ? 'slower' : 'normal');
    setNoteStates([]);
    setExtraNotes([]);
    setScoreResult(null);
    setScoreError(null);
    setPlayheadPosition(0);
    stateRef.current = 'ready';
    setState('ready');
  };

  const practisePage = (index: number) => {
    const start = starts[index];
    const origin = full[start].relative_time;
    chooseDrill({
      reason: `Phrase ${index + 1} of ${starts.length} · Practice only`,
      events: full.slice(start, starts[index + 1]).map(e => ({ ...e, relative_time: e.relative_time - origin })),
    });
    setPage(index);
    setTempo(tempo);
  };

  const feedbackLines = scoreResult?.segment.error_tags
    .filter(error => error.tags.some(tag => tag !== 'correct'))
    .slice(0, 3)
    .map(error => error.classification === 'extra' ? `Extra key: ${error.stu_note}` : error.stu_note === null
      ? `Note ${error.position + 1} was missed`
      : error.tags.includes('pitch_error')
        ? `You played ${error.stu_note} where ${error.ref_note} was expected`
        : error.classification !== 'correct'
          ? `${error.ref_note} was ${error.classification}`
          : error.tags.includes('held_short')
            ? `${error.ref_note} was let go too soon: hold it for its full length`
            : `${error.ref_note} was held too long, into the next note`) ?? [];

  return (
    <main style={{ minHeight: '100vh', display: 'flex', flexDirection: 'column', alignItems: 'center', gap: '24px', padding: '48px clamp(12px, 3vw, 28px) 36px', background: 'var(--bg-primary, #0f0f23)', color: 'var(--text-primary, #fff)', fontFamily: 'Inter, system-ui, sans-serif' }}>
      <NoteRunway
        bpm={mission.bpm || 60}
        showReplay={false}
        events={events}
        playedCount={state === 'review' ? events.length : Math.max(0, activeIndex)}
        onExit={() => navigate('/library')}
        time={state === 'playing' || isListening ? playheadPosition * totalDuration * tempoScale : undefined}
        showLetters={showLetters}
        noteStates={noteStates}
        extraNotes={extraNotes}
      />
      {starts.length > 1 && (!drill || page !== null) && !isListening && (state === 'ready' || state === 'review') &&
        <nav aria-label="Practice phrases" style={{ display: 'flex', flexWrap: 'wrap', gap: 12, justifyContent: 'center' }}>
          {page === null ? <button onClick={() => practisePage(0)}>Practice one phrase</button> : <>
            <button disabled={page === 0} onClick={() => practisePage(page - 1)}>Previous</button>
            <button disabled={page + 1 === starts.length} onClick={() => practisePage(page + 1)}>Next phrase</button>
            <button onClick={() => chooseDrill(null)}>Full arrangement</button>
          </>}
        </nav>}
      <header style={{ textAlign: 'center' }}>
        <p style={{ margin: 0, color: 'var(--text-secondary, #9ca3af)', fontSize: '0.75rem', letterSpacing: '0.14em', textTransform: 'uppercase' }}>{drill ? 'Targeted practice' : 'Practice'}</p>
        <h1 style={{ margin: '8px 0 0', fontSize: 'clamp(1.5rem, 4vw, 2.4rem)' }}>{mission.title}</h1>
        {drill && <p>{drill.reason}</p>}
      </header>

      <div style={{ display: 'flex', gap: '10px', alignItems: 'center', flexWrap: 'wrap', justifyContent: 'center' }}>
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
      </div>

      {state === 'playing' && <div role="status">{cue}</div>}
      {state === 'counting' && <div style={{ fontSize: '2rem', color: 'var(--text-secondary, #9ca3af)' }}>{countIn}</div>}
      {state === 'ready' && (
        <div style={{ display: 'flex', gap: '10px', alignItems: 'center', flexWrap: 'wrap', justifyContent: 'center' }}>
          <button disabled={isListening} onClick={() => setTempo('slower')} style={{ padding: '9px 14px', borderRadius: '8px', border: '1px solid var(--border-color)', background: tempo === 'slower' ? 'var(--accent-primary)' : 'var(--bg-card)', color: tempo === 'slower' ? 'var(--text-on-accent)' : '#fff', cursor: 'pointer' }}>Slower · {(mission.bpm || 60) * 0.75} BPM</button>
          <button disabled={isListening} onClick={() => setTempo('normal')} style={{ padding: '9px 14px', borderRadius: '8px', border: '1px solid var(--border-color)', background: tempo === 'normal' ? 'var(--accent-primary)' : 'var(--bg-card)', color: tempo === 'normal' ? 'var(--text-on-accent)' : '#fff', cursor: 'pointer' }}>Normal · {mission.bpm} BPM</button>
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
          <button onClick={startAttempt} style={{ padding: '10px 24px', border: 0, borderRadius: '8px', background: '#22c55e', color: '#052e16', fontWeight: 700, cursor: 'pointer' }}>Play now</button>
        </div>
      )}

      {state === 'review' && (
        <section style={{ width: 'min(980px, 100%)', color: 'var(--text-secondary, #9ca3af)', fontSize: '0.9rem' }}>
          {drillAccuracy !== null && <strong>Drill accuracy: {drillAccuracy.toFixed(1)}%</strong>}
          {scoreResult && <strong style={{ color: '#86efac' }}>Accuracy: {(scoreResult.segment.accuracy_score * 100).toFixed(1)}%</strong>}
          {scoreError && <div style={{ color: '#fca5a5', marginTop: '6px' }}>{scoreError}</div>}
          {feedbackLines?.map((line, index) => <div key={index} style={{ marginTop: '6px' }}>{line}</div>)}
          {coachReview !== null && <p aria-live="polite" style={{ marginTop: '10px', color: 'var(--text-primary, #fff)' }}><strong>Coach:</strong> {coachReview || 'Feedback is not available right now. Your score is saved.'}</p>}
          <div style={{ display: 'flex', gap: '10px', marginTop: '16px' }}>
            <button onClick={startAttempt} style={{ padding: '9px 16px', borderRadius: '8px', border: '1px solid var(--border-color)', background: 'var(--bg-card)', color: '#fff', cursor: 'pointer' }}>Try again</button>
            {suggestedDrill && <button type="button" onClick={() => chooseDrill(suggestedDrill)}>Practise this mistake</button>}
            {drill ? <button type="button" onClick={() => chooseDrill(null)}>Retry full phrase</button> : <button disabled={!scoreResult} onClick={() => scoreResult && onComplete(scoreResult.segment.accuracy_score * 100, sessionId.current)} style={{ padding: '9px 16px', borderRadius: '8px', border: 0, background: '#22c55e', color: '#052e16', fontWeight: 700, cursor: 'pointer' }}>Continue</button>}
          </div>
        </section>
      )}

      <FocusKeyboard
        instruments
        melody={melodyOnly(mission.expectedEvents ?? []) && !isListening && state !== 'review'}
        notes={events.map(event => event.note)}
        activeNote={(state === 'playing' || isListening) && activeIndex >= 0 &&
          playheadPosition * totalDuration * tempoScale < events[activeIndex].relative_time + events[activeIndex].duration
          ? events[activeIndex].note : undefined}
        onNoteEvent={handleKeyPress}
        onRelease={release}
      />
    </main>
  );
};
