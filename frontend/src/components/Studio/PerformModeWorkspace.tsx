import { laptopRange } from '../../services/pianoNotes';
/** Perform the selected lesson with timed playback and live feedback. */
import React, { useEffect, useRef, useState } from 'react';
import { Square, Play, Pause, RotateCcw, CheckCircle2 } from 'lucide-react';
import type { PracticeMission, ExpectedEvent, SongReview, SongReviewRound } from '../../api/practice';
import { practiceApi } from '../../api/practice';
import { scoreNotes, type NoteResult, type PlayedNote } from '../../services/noteScoring';
import { audioEngine } from '../../services/audioEngine';
import { FocusKeyboard } from './FocusKeyboard';
import { NoteRunway } from './NoteRunway';
import { usePlaybackController } from '../../services/usePlaybackController';
import { noteFromMidi, noteFromName } from '../../services/pianoNotes';
import { coachPress, coachRelease, type CoachHit } from '../../services/liveCoach';
import { usePracticeClock } from '../../hooks/usePracticeClock';

interface PerformModeWorkspaceProps {
  mission: PracticeMission;
  assignmentId?: string;
  reviewedMission?: string;
  onComplete: (score?: number, recording?: Blob, sessionId?: string) => void | Promise<void>;
  onExit: () => void;
  onRequestAnalysis?: (blob: Blob) => void;
  scoreTarget: { songId: string } | { jobId: string };
  requiresAudio: boolean;
}

function roundLabel(round: SongReviewRound): string {
  const tempo = round.tempo_percent?.[0] ?? 100;
  switch (round.type) {
    case 'loop_bar': return `Loop bar ${round.bar} at ${tempo}% speed`;
    case 'slow_tempo': return `Bar ${round.bar} slowly: you tend to be ${round.reason}`;
    case 'one_hand': return `Bar ${round.bar}, ${round.hand?.toLowerCase()} hand only`;
    case 'leap_drill': return `Practise the ${round.interval} jumps from this song`;
    case 'confusion_pair': return `Tell ${round.expected} from ${round.played}`;
    default: return `Bar ${round.bar}: one you already play well`;
  }
}

function notesMatch(a: string, b: string): boolean {
  const ma = noteFromName(a)?.midi ?? null, mb = noteFromName(b)?.midi ?? null;
  if (ma !== null && mb !== null) return ma === mb;
  return a.replace(/\d+$/, '').toUpperCase() === b.replace(/\d+$/, '').toUpperCase();
}

export const PerformModeWorkspace: React.FC<PerformModeWorkspaceProps> = ({
  mission,
  assignmentId,
  reviewedMission,
  onComplete,
  onExit,
  onRequestAnalysis,
  scoreTarget,
  requiresAudio,
}) => {
  const sourceEvents = mission.expectedEvents ?? [];
  const [drillEvents, setDrillEvents] = useState<ExpectedEvent[] | null>(null);
  const events = drillEvents ?? sourceEvents;
  const [confirmedRange, setConfirmedRange] = useState<ExpectedEvent[]>();
  const wide = React.useMemo(() => !laptopRange(events.map(e => e.note)).fits, [events]);
  const blocked = wide && confirmedRange !== events;

  const [correct, setCorrect] = useState(0);
  const [isComplete, setIsComplete] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [feedback, setFeedback] = useState('Choose your input and start when ready.');
  const [mistakeResults, setMistakeResults] = useState<NoteResult[]>([]);
  const [breakdown, setBreakdown] = useState<{ pitch: number; timing: number; rhythm: number; hold: number | null } | null>(null);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [analysisSaving, setAnalysisSaving] = useState(false);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [performanceAudio, setPerformanceAudio] = useState<Blob | null>(null);
  const [performanceScore, setPerformanceScore] = useState<number | null>(null);
  const [audioFinalizing, setAudioFinalizing] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [audioCaptureError, setAudioCaptureError] = useState<string | null>(null);
  const isTargetedDrill = drillEvents !== null;
  const [startTargetedDrill, setStartTargetedDrill] = useState(false);
  const [songReview, setSongReview] = useState<SongReview | null>(null);
  const reviewSongId = 'songId' in scoreTarget ? scoreTarget.songId : null;

  const performanceSession = useRef<string | undefined>(undefined);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const runStartedAtRef = useRef<number | null>(null);
  const playedNotesRef = useRef<PlayedNote[]>([]);
  const heldRef = useRef(new Map<number, PlayedNote>());
  const handledRunRef = useRef(false);
  const hitEventsRef = useRef<Set<number>>(new Set());
  const coachHits = useRef<CoachHit[]>([]);
  const [coachReview, setCoachReview] = useState<string | null>(null);

  // Initialize playback controller
  const controller = usePlaybackController(events, mission.bpm || 100, false);
  usePracticeClock(controller.isPlaying);

  const accuracy = events.length > 0 ? Math.round((correct / events.length) * 100) : 100;

  const recordNote = (note: string, onset: number) => {
    if (!controller.isPlaying || runStartedAtRef.current === null) return;
    const pitch = noteFromName(note)?.midi ?? null;
    const time = controller.timeAt(onset);
    if (pitch !== null) {
      const played = { pitch, time };
      playedNotesRef.current.push(played);
      heldRef.current.set(pitch, played);
    }
    const cue = coachPress(events, coachHits.current, note, time);

    // Judge the press at its own time, not at the last drawn frame.
    const activeTargetIndex = events.findIndex((event, index) =>
      !hitEventsRef.current.has(index) &&
      time >= event.relative_time - 0.15 &&
      time <= event.relative_time + event.duration &&
      notesMatch(event.note, note)
    );
    const activeTarget = events.find((event, index) =>
      !hitEventsRef.current.has(index) &&
      time >= event.relative_time - 0.15 &&
      time <= event.relative_time + event.duration
    );
    if (activeTargetIndex >= 0) {
      hitEventsRef.current.add(activeTargetIndex);
      setFeedback(cue || 'On target — keep going.');
      setCorrect(hitEventsRef.current.size);
    } else {
      setFeedback(cue || (activeTarget ? `Try ${activeTarget.note} next.` : 'Keep going — watch the next note.'));
    }
  };

  const releaseNote = (pitch: number) => {
    const played = heldRef.current.get(pitch);
    heldRef.current.delete(pitch);
    if (!played || !controller.isPlaying) return;
    played.duration = Math.max(0, controller.timeAt(performance.now()) - played.time);
    const hint = coachRelease(events, noteFromMidi(pitch).name, played.time, played.time + played.duration);
    if (hint) setFeedback(hint);
  };

  const handleRunFinish = async () => {
    if (handledRunRef.current) return;
    handledRunRef.current = true;
    handleStop();
    const result = scoreNotes(
      events.map(event => ({ pitch: noteFromName(event.note)?.midi ?? -1, startTime: event.relative_time, duration: event.duration })),
      playedNotesRef.current,
    );
    setCorrect(result.notes.filter(note => note.result === 'correct').length);
    setMistakeResults(result.notes);
    setBreakdown({ pitch: result.pitchAccuracy, timing: result.timingAccuracy, rhythm: result.rhythmAccuracy, hold: result.holdAccuracy });
    setIsComplete(true);
    setFeedback('Performance complete.');
    if (isTargetedDrill) return;


    if ('songId' in scoreTarget) {
      setAnalysisSaving(true);
      try {
        const saved = await practiceApi.scoreSegment({
          attempt_id: crypto.randomUUID(), assignment_id: assignmentId, song_id: scoreTarget.songId,
          segment_id: mission.id, mission_id: mission.id, reviewed_mission_id: reviewedMission,
          student_notes: playedNotesRef.current.map(({ pitch, time, duration }) => ({
            note: noteFromMidi(pitch).name, onset: time, duration, velocity: 100,
          })),
        });
        if (!saved.session_id) throw new Error('No saved performance. Retry this phrase.');
        setPerformanceScore(Math.round(saved.segment.accuracy_score * 100));
        performanceSession.current = saved.session_id;
        practiceApi.coachSession(saved.session_id).then(reply => {
          if (performanceSession.current === saved.session_id && handledRunRef.current) setCoachReview(reply.message);
        }).catch(() => setCoachReview(''));
      } catch (error) {
        setAnalysisError(error instanceof Error ? error.message : 'Could not save your note analysis.');
      } finally {
        setAnalysisSaving(false);
      }
    }
  };

  useEffect(() => {
    if (controller.currentTime > 0 && controller.currentTime >= controller.duration) void handleRunFinish();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [controller.currentTime, controller.duration]);

  useEffect(() => {
    if (!startTargetedDrill || !drillEvents) return;
    setStartTargetedDrill(false);
    handleStart();
  // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [startTargetedDrill, drillEvents]);

  const handleStart = async () => {
    if (blocked) return;
    controller.stopPlayback();
    setCorrect(0);
    setMistakeResults([]);
    setBreakdown(null);
    setAnalysisError(null);
    setFeedback('Listen for the next note and play it in time.');
    setAudioCaptureError(null);
    setAudioBlob(null);
    setAudioFinalizing(false);
    if (!isTargetedDrill) {
      setPerformanceAudio(null);
      setPerformanceScore(null);
      performanceSession.current = undefined;
    }
    playedNotesRef.current = [];
    heldRef.current.clear();
    coachHits.current = [];
    setCoachReview(null);
    hitEventsRef.current.clear();
    handledRunRef.current = false;
    setIsComplete(false);

    if (requiresAudio && !isTargetedDrill) {
      try {
        await audioEngine.init();
        if (typeof MediaRecorder === 'undefined') throw new Error('Audio recording is not supported in this browser.');
        chunksRef.current = [];
        const recorder = new MediaRecorder(audioEngine.createRecordingStream());
        recorder.ondataavailable = event => { if (event.data.size > 0) chunksRef.current.push(event.data); };
        recorder.start(200);
        mediaRecorderRef.current = recorder;
        setIsRecording(true);
      } catch (error) {
        setAudioCaptureError(error instanceof Error ? error.message : 'Could not record this performance.');
        return;
      }
    }

    await controller.startPlayback();
    runStartedAtRef.current = performance.now();
  };

  const handleStop = () => {
    controller.pausePlayback();
    const recorder = mediaRecorderRef.current;
    if (recorder?.state === 'recording') {
      if (requiresAudio) setAudioFinalizing(true);
      recorder.onstop = () => {
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || 'audio/webm' });
        if (mediaRecorderRef.current !== recorder) return;
        mediaRecorderRef.current = null;
        setAudioFinalizing(false);
        if (!blob.size) {
          setAudioCaptureError('No audio was captured. Check your audio output and restart the recording.');
          return;
        }
        setAudioBlob(blob);
        if (!isTargetedDrill) setPerformanceAudio(blob);
        setAudioCaptureError(null);
        onRequestAnalysis?.(blob);
      };
      recorder.stop();
    }
    setIsRecording(false);
    runStartedAtRef.current = null;
  };

  const upcomingNotes = events.filter(event => event.relative_time > controller.currentTime).slice(0, 3);
  const missedEvents = events.filter((_, index) => mistakeResults[index]?.result !== 'correct');

  // Refresh the song review whenever a run ends, so it reflects the notes just saved.
  useEffect(() => {
    if (!reviewSongId || analysisSaving) return;
    practiceApi.getSongReview(reviewSongId).then(setSongReview).catch(() => setSongReview(null));
  }, [reviewSongId, isComplete, analysisSaving]);

  const startReviewRound = (round: SongReviewRound) => {
    const scale = (round.tempo_percent?.[0] ?? 100) / 100;
    controller.stopPlayback();
    setDrillEvents(round.events.map(event => ({ ...event, relative_time: event.relative_time / scale, duration: event.duration / scale })));
    setStartTargetedDrill(true);
  };

  const startMistakePractice = () => {
    controller.stopPlayback();
    setDrillEvents(missedEvents.map(e => ({ ...e, relative_time: e.relative_time - missedEvents[0].relative_time })));
    setStartTargetedDrill(true);
  };

  const submitCompletion = async () => {
    if (isSubmitting || (!isTargetedDrill && !performanceSession.current)) return;
    if (isTargetedDrill) {
      controller.stopPlayback();
      setDrillEvents(null);
      setIsComplete(false);
      setCorrect(0);
      setMistakeResults([]);
      return;
    }
    setIsSubmitting(true);
    try {
      await onComplete(performanceScore ?? accuracy, performanceAudio ?? audioBlob ?? undefined, performanceSession.current);
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <main style={{
      minHeight: '100vh',
      display: 'flex',
      flexDirection: 'column',
      alignItems: 'center',
      gap: '24px',
      padding: '24px 28px 36px',
      background: 'var(--bg-primary)',
      color: 'var(--text-primary)',
      fontFamily: 'Inter, system-ui, sans-serif',
    }}>
      <NoteRunway
        bpm={mission.bpm || 60}
        events={events}
        playedCount={isComplete ? events.length : Math.max(0, events.findLastIndex(event => event.relative_time <= controller.currentTime))}
        onExit={onExit}
        time={controller.isPlaying ? controller.currentTime : undefined}
        showReplay={false}
      />
      <header style={{ textAlign: 'center' }}>
        <p style={{ margin: 0, color: 'var(--text-secondary)', fontSize: '0.75rem', letterSpacing: '0.14em', textTransform: 'uppercase' }}>Perform</p>
        <h1 style={{ margin: '8px 0 0', fontSize: 'clamp(1.5rem, 4vw, 2.4rem)' }}>{mission.title}</h1>
      </header>

      <section style={{
        width: 'min(980px, 100%)',
        display: 'flex',
        flexDirection: 'column',
        gap: '20px',
        alignItems: 'center',
      }}>
        {!controller.isPlaying && !isComplete && controller.currentTime === 0 ? (
          <div style={{ textAlign: 'center' }}>
            <p style={{ color: 'var(--text-secondary)', margin: '0 0 20px' }}>
              Start when you are ready.
            </p>
            {audioCaptureError && <p role="alert" style={{ color: '#fca5a5' }}>{audioCaptureError}</p>}
            <button
              disabled={audioFinalizing || blocked}
              onClick={handleStart}
              style={{
                padding: '10px 24px',
                background: 'var(--accent-primary)',
                color: 'var(--text-on-accent)',
                border: 'none',
                borderRadius: '8px',
                fontSize: '1rem',
                fontWeight: 600,
                cursor: audioFinalizing ? 'wait' : 'pointer',
              }}
            >
              Start
            </button>
          </div>
        ) : isComplete ? (
          <div style={{ textAlign: 'center', animation: 'fadeIn 0.4s ease' }}>
            <CheckCircle2 size={48} color="#22c55e" aria-hidden="true" />
            <h2 style={{ fontWeight: 800, fontSize: '1.6rem', marginBottom: '8px' }}>{isTargetedDrill ? 'Focused Practice Complete' : 'Performance Complete!'}</h2>
            <div style={{
              display: 'flex',
              gap: '24px',
              justifyContent: 'center',
              margin: '16px 0 28px',
              flexWrap: 'wrap',
            }}>
              {[
                { label: 'Accuracy', value: isTargetedDrill ? `${accuracy}%` : performanceScore === null ? '—' : `${performanceScore}%`, color: (isTargetedDrill ? accuracy : performanceScore ?? 0) >= 85 ? '#22c55e' : '#f59e0b' },
                { label: 'Notes Hit', value: `${correct}/${events.length}`, color: '#60a5fa' },
                ...(breakdown ? [
                  { label: 'Right Keys', value: `${Math.round(breakdown.pitch * 100)}%`, color: '#60a5fa' },
                  { label: 'On Time', value: `${Math.round(breakdown.timing * 100)}%`, color: '#60a5fa' },
                  { label: 'Rhythm', value: `${Math.round(breakdown.rhythm * 100)}%`, color: '#60a5fa' },
                  ...(breakdown.hold === null ? [] : [{ label: 'Held Right', value: `${Math.round(breakdown.hold * 100)}%`, color: '#60a5fa' }]),
                ] : []),
              ].map(({ label, value, color }) => (
                <div key={label} style={{
                  background: 'var(--bg-card)',
                  borderRadius: 'var(--radius-card)',
                  padding: '14px 24px',
                  border: '1px solid var(--border-color)',
                  textAlign: 'center',
                }}>
                  <div style={{ fontSize: '1.4rem', fontWeight: 800, color }}>{value}</div>
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary, #9ca3af)', marginTop: '4px' }}>{label}</div>
                </div>
              ))}
            </div>
            {!isTargetedDrill && missedEvents.length > 0 && (
              <div style={{ maxWidth: '620px', margin: '0 auto 22px', color: 'var(--text-secondary)' }}>
                <strong style={{ color: 'var(--text-primary)' }}>Let’s practice these notes next:</strong>
                <div style={{ marginTop: '8px' }}>{missedEvents.map((event, index) => `${event.note} (${mistakeResults[events.indexOf(event)]?.result.replace('_', ' ')})`).join(' · ')}</div>
                <button type="button" disabled={analysisSaving || audioFinalizing || (requiresAudio && !performanceAudio)} onClick={startMistakePractice} style={{ marginTop: '14px', padding: '9px 16px', borderRadius: '8px', border: '1px solid var(--border-color)', background: 'var(--bg-card)', color: 'var(--text-primary)', fontWeight: 600, cursor: analysisSaving || audioFinalizing ? 'wait' : 'pointer' }}>
                  Practice missed notes
                </button>
              </div>
            )}
            {analysisSaving && <p role="status" style={{ color: 'var(--text-secondary)' }}>Saving your practice analysis…</p>}
            {analysisError && <div role="alert">{analysisError} <button onClick={handleStart}>Retry performance</button></div>}
            {audioCaptureError && <p role="alert" style={{ color: '#fca5a5' }}>{audioCaptureError}</p>}
            {requiresAudio && !performanceAudio && audioCaptureError && <button type="button" disabled={blocked} onClick={handleStart} style={{ marginBottom: '12px', padding: '9px 16px', borderRadius: '8px', border: '1px solid var(--border-color)', background: 'var(--bg-card)', color: 'var(--text-primary)', cursor: 'pointer' }}>Restart recording</button>}
            <button
              disabled={analysisSaving || audioFinalizing || isSubmitting || (!isTargetedDrill && !performanceSession.current) || (!isTargetedDrill && requiresAudio && !performanceAudio)}
              onClick={() => void submitCompletion()}
              style={{
                padding: '10px 24px',
                background: 'var(--accent-primary)',
                color: 'var(--text-on-accent)',
                border: 'none',
                borderRadius: '8px',
                fontWeight: 600,
                cursor: analysisSaving || audioFinalizing || isSubmitting ? 'wait' : 'pointer',
              }}
            >
              {isTargetedDrill ? 'Retry full phrase' : analysisSaving ? 'Saving…' : audioFinalizing ? 'Preparing recording…' : isSubmitting ? requiresAudio ? 'Sending to your teacher…' : 'Continuing…' : requiresAudio && !performanceAudio ? 'Recording unavailable' : 'Continue →'}
            </button>
          </div>
        ) : (
          <>
            {/* Playback Controls Row */}
            <div style={{ display: 'flex', justifyContent: 'center', gap: '14px', alignItems: 'center', marginBottom: '8px' }}>
              <button
                onClick={controller.isPlaying ? controller.pausePlayback : controller.startPlayback}
                style={{
                  background: 'var(--accent-primary)',
                  border: 'none',
                  color: 'var(--text-on-accent)',
                  width: '40px',
                  height: '40px',
                  borderRadius: '8px',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  cursor: 'pointer',
                }}
              >
                {controller.isPlaying ? <Pause size={18} /> : <Play size={18} style={{ marginLeft: '2px' }} />}
              </button>
              <button
                onClick={handleStop}
                style={{
                  background: 'var(--bg-card)',
                  border: '1px solid var(--border-color)',
                  color: 'var(--text-secondary)',
                  width: '36px',
                  height: '36px',
                  borderRadius: '8px',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  cursor: 'pointer',
                }}
              >
                <RotateCcw size={16} />
              </button>
              <span style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>
                {controller.currentTime.toFixed(1)}s / {controller.duration.toFixed(1)}s
              </span>
            </div>

            <div aria-live="polite" style={{ textAlign: 'center', marginBottom: '8px' }}>
              <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary)' }}>Now: <strong style={{ color: 'var(--text-primary)', marginLeft: 8 }}>{controller.activeNotes.join(' + ') || 'Listen for the next note'}</strong></div>
              {upcomingNotes.length > 0 && <div style={{ marginTop: 5, fontSize: '0.8rem', color: 'var(--accent-primary)' }}>Next: <strong style={{ marginLeft: 8 }}>{upcomingNotes.map(event => event.note).join(' · ')}</strong></div>}
              <div style={{ marginTop: 7, fontSize: '0.85rem', color: '#d1d5db' }}>{feedback}{isRecording && <span style={{ color: '#fca5a5', marginLeft: 8 }}>· Recording performance</span>}</div>
            </div>

            {/* Stop button / recording log */}
            <div style={{ display: 'flex', justifyContent: 'center', gap: '16px' }}>
              <button
                onClick={handleStop}
                style={{
                  display: 'flex', alignItems: 'center', gap: '8px',
                  padding: '10px 24px',
                  background: 'var(--bg-card)',
                  color: '#fca5a5',
                  border: '1px solid var(--border-color)',
                  borderRadius: '8px',
                  fontWeight: 700,
                  cursor: 'pointer',
                }}
              >
                <Square size={14} />
                Stop Performance
              </button>
              {isRecording && (
                <div style={{ display: 'flex', alignItems: 'center', gap: '6px', color: '#ef4444', fontSize: '0.8rem' }}>
                  <span style={{ width: '8px', height: '8px', borderRadius: '50%', background: '#ef4444', display: 'inline-block', animation: 'pulse 1s infinite' }} />
                  Recording Performance
                </div>
              )}
            </div>
          </>
        )}
      </section>

      {coachReview !== null && !controller.isPlaying && (
        <section aria-label="Coach review" aria-live="polite" style={{ width: 'min(980px, 100%)', padding: '16px 20px', borderRadius: '12px', border: '1px solid var(--border-color)', background: 'var(--bg-card)' }}>
          <h2 style={{ margin: '0 0 8px', fontSize: '1.05rem' }}>Coach</h2>
          <p style={{ margin: 0 }}>{coachReview || 'Feedback is not available right now. Your score is saved.'}</p>
        </section>
      )}

      {songReview && !controller.isPlaying && (
        <section aria-label="Song review" style={{ width: 'min(980px, 100%)', padding: '16px 20px', borderRadius: '12px', border: '1px solid var(--border-color)', background: 'var(--bg-card)' }}>
          <h2 style={{ margin: '0 0 8px', fontSize: '1.05rem' }}>Song review</h2>
          {songReview.rounds.length === 0 ? (
            <p style={{ margin: 0, color: 'var(--text-secondary)' }}>
              {songReview.patterns.enough_data
                ? 'Nothing to review right now.'
                : `Not enough data yet: ${songReview.patterns.sessions} of ${songReview.patterns.minimum.sessions} sessions and ${songReview.patterns.note_results} of ${songReview.patterns.minimum.note_results} notes played.`}
            </p>
          ) : (
            <ul style={{ listStyle: 'none', margin: 0, padding: 0, display: 'flex', flexDirection: 'column', gap: '8px' }}>
              {songReview.rounds.map((round, index) => (
                <li key={index} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '12px' }}>
                  <span>{roundLabel(round)}</span>
                  <button type="button" disabled={!round.events.length} onClick={() => startReviewRound(round)} style={{ padding: '6px 14px', borderRadius: '8px', border: '1px solid var(--border-color)', background: 'var(--bg-primary)', color: 'var(--text-primary)', cursor: 'pointer' }}>Play</button>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {wide && <label><input type="checkbox" checked={!blocked}
        onChange={e => setConfirmedRange(e.target.checked ? events : undefined)} />
        This part exceeds laptop range. I’ll use the on-screen piano or MIDI.</label>}
      <FocusKeyboard
        instruments
        notes={events.map(event => event.note)}
        activeNote={controller.activeNotes[0]}
        onNoteEvent={event => recordNote(event.note, event.onset)}
        onRelease={releaseNote}
      />
    </main>
  );
};
