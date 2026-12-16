/** Perform the selected lesson with timed playback and live feedback. */
import React, { useEffect, useRef, useState } from 'react';
import { Mic, Square, Play, Pause, RotateCcw, CheckCircle2 } from 'lucide-react';
import type { PracticeMission, ExpectedEvent, SongReview, SongReviewRound } from '../../api/practice';
import { practiceApi } from '../../api/practice';
import { apiClient } from '../../api/client';
import { scoreNotes, type NoteResult } from '../../services/noteScoring';
import { audioEngine } from '../../services/audioEngine';
import { FocusKeyboard } from './FocusKeyboard';
import { NoteRunway } from './NoteRunway';
import { liveNoteDetector } from '../../services/liveNoteDetector';
import { usePlaybackController } from '../../services/usePlaybackController';
import { noteFromName } from '../../services/pianoNotes';
import { usePracticeClock } from '../../hooks/usePracticeClock';

interface PerformModeWorkspaceProps {
  mission: PracticeMission;
  onComplete: (score?: number, recording?: Blob) => void | Promise<void>;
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
  onComplete,
  onExit,
  onRequestAnalysis,
  scoreTarget,
  requiresAudio,
}) => {
  const sourceEvents = mission.expectedEvents ?? [];
  const [drillEvents, setDrillEvents] = useState<ExpectedEvent[] | null>(null);
  const events = drillEvents ?? sourceEvents;

  const [correct, setCorrect] = useState(0);
  const [isComplete, setIsComplete] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [inputMode, setInputMode] = useState<'keyboard' | 'microphone'>('keyboard');
  const [feedback, setFeedback] = useState('Choose your input and start when ready.');
  const [mistakeResults, setMistakeResults] = useState<NoteResult[]>([]);
  const [breakdown, setBreakdown] = useState<{ pitch: number; timing: number; rhythm: number } | null>(null);
  const [analysisError, setAnalysisError] = useState<string | null>(null);
  const [analysisSaving, setAnalysisSaving] = useState(false);
  const [audioBlob, setAudioBlob] = useState<Blob | null>(null);
  const [performanceAudio, setPerformanceAudio] = useState<Blob | null>(null);
  const [performanceScore, setPerformanceScore] = useState<number | null>(null);
  const [audioFinalizing, setAudioFinalizing] = useState(false);
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [audioCaptureError, setAudioCaptureError] = useState<string | null>(null);
  const [isTargetedDrill, setIsTargetedDrill] = useState(false);
  const [startTargetedDrill, setStartTargetedDrill] = useState(false);
  const [drillTempo, setDrillTempo] = useState(1);
  const [songReview, setSongReview] = useState<SongReview | null>(null);
  const reviewSongId = 'songId' in scoreTarget ? scoreTarget.songId : null;

  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);
  const runStartedAtRef = useRef<number | null>(null);
  const playedNotesRef = useRef<Array<{ pitch: number; time: number }>>([]);
  const handledRunRef = useRef(false);
  const hitEventsRef = useRef<Set<number>>(new Set());
  const recordingInputRef = useRef<'keyboard' | 'microphone'>('keyboard');

  // Initialize playback controller
  const controller = usePlaybackController(events, mission.bpm || 100, false);
  usePracticeClock(controller.isPlaying);

  const accuracy = events.length > 0 ? Math.round((correct / events.length) * 100) : 100;

  const recordNote = (note: string, source: 'keyboard' | 'microphone') => {
    if (source !== inputMode) return;
    if (!controller.isPlaying || runStartedAtRef.current === null) return;
    const pitch = noteFromName(note)?.midi ?? null;
    if (pitch !== null) playedNotesRef.current.push({ pitch, time: controller.currentTime });

    const activeTargetIndex = events.findIndex((event, index) =>
      !hitEventsRef.current.has(index) &&
      controller.currentTime >= event.relative_time - 0.15 &&
      controller.currentTime <= event.relative_time + event.duration &&
      notesMatch(event.note, note)
    );
    const activeTarget = events.find((event, index) =>
      !hitEventsRef.current.has(index) &&
      controller.currentTime >= event.relative_time - 0.15 &&
      controller.currentTime <= event.relative_time + event.duration
    );
    if (activeTargetIndex >= 0) {
      hitEventsRef.current.add(activeTargetIndex);
      setFeedback('On target — keep going.');
      setCorrect(hitEventsRef.current.size);
    } else {
      setFeedback(activeTarget ? `Try ${activeTarget.note} next.` : 'Keep going — watch the next note.');
    }
  };
  const recordNoteRef = useRef(recordNote);
  recordNoteRef.current = recordNote;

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
    setBreakdown({ pitch: result.pitchAccuracy, timing: result.timingAccuracy, rhythm: result.rhythmAccuracy });
    setIsComplete(true);
    setFeedback('Performance complete.');
    if (!isTargetedDrill) setPerformanceScore(Math.round(result.accuracy * 100));

    if ('songId' in scoreTarget) {
      setAnalysisSaving(true);
      try {
        const session = await apiClient.post<{ id: string }>('/students/me/sessions', {
          song_id: scoreTarget.songId,
          phase: 1,
          accuracy: result.accuracy * 100,
          bpm: Math.round((mission.bpm || 100) * drillTempo),
          target_bpm: Math.round(mission.bpm || 100),
          duration_seconds: Math.round(controller.duration),
        });
        await practiceApi.saveNoteResults(session.data.id, result.notes.map((note, index) => ({
          expected_pitch: note.expectedPitch,
          played_pitch: note.playedPitch,
          result_type: note.result,
          timing_offset_ms: note.timingOffsetMs === null ? null : Math.round(note.timingOffsetMs),
          transcription_note_id: events[index].note_id ?? null,
        })));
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

  // Live note detection matching during playback
  useEffect(() => {
    if (!controller.isPlaying || inputMode !== 'microphone') return;

    const unsub = liveNoteDetector.subscribe((note: string | null) => {
      if (!note) return;
      recordNoteRef.current(note, 'microphone');
    });

    return unsub;
  }, [controller.isPlaying, inputMode]);

  const handleStart = async () => {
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
    }
    playedNotesRef.current = [];
    hitEventsRef.current.clear();
    handledRunRef.current = false;
    setIsComplete(false);

    const startRecorder = async (mode: 'keyboard' | 'microphone') => {
      await audioEngine.init();
      const stream = mode === 'microphone'
        ? await navigator.mediaDevices.getUserMedia({ audio: true })
        : audioEngine.createRecordingStream();
      try {
        if (typeof MediaRecorder === 'undefined') throw new Error('Audio recording is not supported in this browser.');
        const recorder = new MediaRecorder(stream);
        recorder.ondataavailable = event => { if (event.data.size > 0) chunksRef.current.push(event.data); };
        recorder.start(200);
        mediaRecorderRef.current = recorder;
        recordingInputRef.current = mode;
        setIsRecording(true);
      } catch (error) {
        if (mode === 'microphone') stream.getTracks().forEach(track => track.stop());
        throw error;
      }
    };

    try {
      if (inputMode === 'microphone') await liveNoteDetector.startListening();
      chunksRef.current = [];
      if (requiresAudio) await startRecorder(inputMode);
    } catch (error) {
      liveNoteDetector.stopListening();
      if (inputMode === 'microphone') {
        setFeedback('Microphone unavailable. Switched to Virtual Piano.');
        setInputMode('keyboard');
        try {
          if (requiresAudio) await startRecorder('keyboard');
        } catch (recordingError) {
          setAudioCaptureError(recordingError instanceof Error ? recordingError.message : 'Could not record this performance.');
          return;
        }
      } else {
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
        setAudioBlob(blob);
        if (!isTargetedDrill) setPerformanceAudio(blob);
        setAudioFinalizing(false);
        setAudioCaptureError(null);
        onRequestAnalysis?.(blob);
        if (recordingInputRef.current === 'microphone') recorder.stream.getTracks().forEach(track => track.stop());
        if (mediaRecorderRef.current === recorder) mediaRecorderRef.current = null;
      };
      recorder.stop();
    }
    liveNoteDetector.stopListening();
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
    setDrillTempo(scale);
    setDrillEvents(round.events.map(event => ({ ...event, relative_time: event.relative_time / scale, duration: event.duration / scale })));
    setIsTargetedDrill(true);
    setStartTargetedDrill(true);
  };

  const startMistakePractice = () => {
    controller.stopPlayback();
    setDrillTempo(1);
    setDrillEvents(missedEvents);
    setIsTargetedDrill(true);
    setStartTargetedDrill(true);
  };

  const submitCompletion = async () => {
    if (isSubmitting) return;
    setIsSubmitting(true);
    try {
      await onComplete(performanceScore ?? accuracy, performanceAudio ?? audioBlob ?? undefined);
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
        events={events}
        playedCount={isComplete ? events.length : events.filter(event => event.relative_time < controller.currentTime).length}
        onExit={onExit}
        playheadPosition={controller.currentTime > 0 && controller.duration ? controller.currentTime / controller.duration : undefined}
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
            <div role="group" aria-label="Choose performance input" style={{ display: 'flex', justifyContent: 'center', gap: '8px', margin: '0 0 18px' }}>
              <button type="button" onClick={() => setInputMode('keyboard')} aria-pressed={inputMode === 'keyboard'} style={{ padding: '9px 14px', borderRadius: '8px', border: '1px solid var(--border-color)', background: inputMode === 'keyboard' ? 'var(--accent-primary)' : 'var(--bg-card)', color: inputMode === 'keyboard' ? 'var(--text-on-accent)' : 'var(--text-primary)', cursor: 'pointer' }}>Virtual Piano</button>
              <button type="button" onClick={() => setInputMode('microphone')} aria-pressed={inputMode === 'microphone'} style={{ padding: '9px 14px', borderRadius: '8px', border: '1px solid var(--border-color)', background: inputMode === 'microphone' ? 'var(--accent-primary)' : 'var(--bg-card)', color: inputMode === 'microphone' ? 'var(--text-on-accent)' : 'var(--text-primary)', cursor: 'pointer' }}><Mic size={14} style={{ verticalAlign: 'middle', marginRight: 6 }} />Microphone</button>
            </div>
            {inputMode === 'microphone' && <p style={{ color: 'var(--text-secondary)', margin: '0 0 20px', fontSize: '0.85rem' }}>Allow microphone access when prompted to play an acoustic piano.</p>}
            {audioCaptureError && <p role="alert" style={{ color: '#fca5a5' }}>{audioCaptureError}</p>}
            <button
              disabled={audioFinalizing}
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
                { label: 'Accuracy', value: `${accuracy}%`, color: accuracy >= 85 ? '#22c55e' : '#f59e0b' },
                { label: 'Notes Hit', value: `${correct}/${events.length}`, color: '#60a5fa' },
                ...(breakdown ? [
                  { label: 'Right Keys', value: `${Math.round(breakdown.pitch * 100)}%`, color: '#60a5fa' },
                  { label: 'On Time', value: `${Math.round(breakdown.timing * 100)}%`, color: '#60a5fa' },
                  { label: 'Rhythm', value: `${Math.round(breakdown.rhythm * 100)}%`, color: '#60a5fa' },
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
            {analysisError && <p role="alert" style={{ color: '#fca5a5' }}>{analysisError}</p>}
            {audioCaptureError && <p role="alert" style={{ color: '#fca5a5' }}>{audioCaptureError}</p>}
            {requiresAudio && !performanceAudio && audioCaptureError && <button type="button" onClick={handleStart} style={{ marginBottom: '12px', padding: '9px 16px', borderRadius: '8px', border: '1px solid var(--border-color)', background: 'var(--bg-card)', color: 'var(--text-primary)', cursor: 'pointer' }}>Restart recording</button>}
            <button
              disabled={analysisSaving || audioFinalizing || isSubmitting || (requiresAudio && !performanceAudio)}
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
              {analysisSaving ? 'Saving…' : audioFinalizing ? 'Preparing recording…' : isSubmitting ? requiresAudio ? 'Sending to your teacher…' : 'Continuing…' : requiresAudio && !performanceAudio ? 'Recording unavailable' : 'Continue →'}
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

      <FocusKeyboard
        notes={events.map(event => event.note)}
        activeNote={controller.activeNotes[0]}
        onNotePlay={note => recordNote(note, 'keyboard')}
      />
    </main>
  );
};
