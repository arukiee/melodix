/**
 * PerformModeWorkspace — Level 7
 *
 * Full original arrangement at original BPM.
 * Both hands, scrolling double-rail note visualizer (Right Hand / Left Hand),
 * unified playhead line, dual-hand key lighting, and live recording/combo stats.
 */
import React, { useEffect, useRef, useState } from 'react';
import { Flame, Mic, Square, Play, Pause, RotateCcw } from 'lucide-react';
import type { PracticeMission, LyricAlignment, ExpectedEvent } from '../../api/practice';
import { practiceApi } from '../../api/practice';
import { apiClient } from '../../api/client';
import { scoreNotes, type NoteResult } from '../../services/noteScoring';
import { audioEngine } from '../../services/audioEngine';
import { FocusKeyboard } from './FocusKeyboard';
import { LyricsHUD } from './LyricsHUD';
import { liveNoteDetector } from '../../services/liveNoteDetector';
import { usePlaybackController } from '../../services/usePlaybackController';
import { noteFromName } from '../../services/pianoNotes';
import { usePracticeClock } from '../../hooks/usePracticeClock';

interface PerformModeWorkspaceProps {
  mission: PracticeMission;
  lyricAlignment: LyricAlignment | null | undefined;
  onComplete: (score?: number, recording?: Blob) => void | Promise<void>;
  onRequestAnalysis?: (blob: Blob) => void;
  scoreTarget: { songId: string } | { jobId: string };
  requiresAudio: boolean;
}

function notesMatch(a: string, b: string): boolean {
  const ma = noteFromName(a)?.midi ?? null, mb = noteFromName(b)?.midi ?? null;
  if (ma !== null && mb !== null) return ma === mb;
  return a.replace(/\d+$/, '').toUpperCase() === b.replace(/\d+$/, '').toUpperCase();
}

export const PerformModeWorkspace: React.FC<PerformModeWorkspaceProps> = ({
  mission,
  lyricAlignment,
  onComplete,
  onRequestAnalysis,
  scoreTarget,
  requiresAudio,
}) => {
  const sourceEvents = mission.expectedEvents ?? [];
  const [drillEvents, setDrillEvents] = useState<ExpectedEvent[] | null>(null);
  const events = drillEvents ?? sourceEvents;

  const [combo, setCombo] = useState(0);
  const [maxCombo, setMaxCombo] = useState(0);
  const [correct, setCorrect] = useState(0);
  const [isComplete, setIsComplete] = useState(false);
  const [isRecording, setIsRecording] = useState(false);
  const [inputMode, setInputMode] = useState<'keyboard' | 'microphone'>('keyboard');
  const [feedback, setFeedback] = useState('Choose your input and start when ready.');
  const [mistakeResults, setMistakeResults] = useState<NoteResult[]>([]);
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
      setCombo(value => {
        const next = value + 1;
        setMaxCombo(max => Math.max(max, next));
        return next;
      });
    } else {
      setFeedback(activeTarget ? `Try ${activeTarget.note} next.` : 'Keep going — watch the next note.');
      setCombo(0);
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
          duration_seconds: Math.round(controller.duration),
        });
        await practiceApi.saveNoteResults(session.data.id, result.notes.map(note => ({
          expected_pitch: note.expectedPitch,
          played_pitch: note.playedPitch,
          result_type: note.result,
          timing_offset_ms: note.timingOffsetMs === null ? null : Math.round(note.timingOffsetMs),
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
    setCombo(0);
    setMaxCombo(0);
    setCorrect(0);
    setMistakeResults([]);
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

  // Pixels per second for note rendering
  const pxPerSec = 110;
  const playheadX = 250; // offset of playhead line in pixels
  const upcomingNotes = events.filter(event => event.relative_time > controller.currentTime).slice(0, 3);
  const missedEvents = events.filter((_, index) => mistakeResults[index]?.result !== 'correct');

  const startMistakePractice = () => {
    controller.stopPlayback();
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
    <div style={{
      display: 'flex',
      flexDirection: 'column',
      minHeight: '100vh',
      background: 'var(--bg-primary, #0f0f23)',
      fontFamily: 'Inter, system-ui, sans-serif',
      color: '#fff',
    }}>
      {/* ── Top bar ──────────────────────────────────────────────────── */}
      <div style={{
        padding: '16px 28px',
        background: 'var(--bg-card, #1a1a3e)',
        borderBottom: '1px solid var(--border-color, rgba(255,255,255,0.08))',
        display: 'flex',
        justifyContent: 'space-between',
        alignItems: 'center',
      }}>
        <div>
          <span style={{ fontSize: '0.7rem', fontWeight: 700, letterSpacing: '0.12em', textTransform: 'uppercase', color: '#a855f7' }}>
            🟣 Level 7 — Perform
          </span>
          <div style={{ fontSize: '1rem', fontWeight: 600, marginTop: '2px' }}>{mission.title}</div>
        </div>

        {/* Stats bar */}
        <div style={{ display: 'flex', gap: '20px', fontSize: '0.85rem' }}>
          <span>
            Accuracy{' '}
            <strong style={{ color: accuracy >= 85 ? '#22c55e' : accuracy >= 65 ? '#f59e0b' : '#ef4444' }}>
              {accuracy}%
            </strong>
          </span>
          <span style={{ display: 'flex', alignItems: 'center', gap: '4px' }}>
            <Flame size={14} style={{ color: combo >= 5 ? '#f97316' : '#6b7280' }} />
            <strong style={{ color: combo >= 5 ? '#f97316' : 'var(--text-primary, #fff)' }}>
              {combo}
            </strong>
          </span>
          <span>
            Tempo <strong>{mission.bpm?.toFixed(0)} BPM</strong>
          </span>
        </div>
      </div>

      {/* ── Lyrics HUD ───────────────────────────────────────────────── */}
      <div style={{ padding: '18px 28px 8px', textAlign: 'center' }}>
        <LyricsHUD lyricAlignment={lyricAlignment} currentSyllableIndex={controller.currentSyllableIndex} />
      </div>

      {/* ── Scrolling double-rail note visualizer ───────────────────── */}
      <div style={{
        flex: 1,
        padding: '12px 28px 20px',
        display: 'flex',
        flexDirection: 'column',
        gap: '20px',
        justifyContent: 'center',
      }}>
        {!controller.isPlaying && !isComplete ? (
          <div style={{ textAlign: 'center' }}>
            <div style={{ fontSize: '3rem', marginBottom: '16px' }}>🟣</div>
            <h2 style={{ fontWeight: 800, fontSize: '1.6rem', margin: '0 0 8px' }}>Ready to Perform?</h2>
            <p style={{ color: 'var(--text-secondary, #9ca3af)', marginBottom: '28px' }}>
              Both hands · Original tempo · {events.length} notes
            </p>
            <div role="group" aria-label="Choose performance input" style={{ display: 'flex', justifyContent: 'center', gap: '8px', margin: '0 0 18px' }}>
              <button type="button" onClick={() => setInputMode('keyboard')} aria-pressed={inputMode === 'keyboard'} style={{ padding: '9px 14px', borderRadius: '999px', border: '1px solid #a855f7', background: inputMode === 'keyboard' ? '#a855f7' : 'transparent', color: '#fff', cursor: 'pointer' }}>Virtual Piano</button>
              <button type="button" onClick={() => setInputMode('microphone')} aria-pressed={inputMode === 'microphone'} style={{ padding: '9px 14px', borderRadius: '999px', border: '1px solid #a855f7', background: inputMode === 'microphone' ? '#a855f7' : 'transparent', color: '#fff', cursor: 'pointer' }}><Mic size={14} style={{ verticalAlign: 'middle', marginRight: 6 }} />Microphone</button>
            </div>
            <p style={{ color: 'var(--text-secondary, #9ca3af)', margin: '0 0 20px', fontSize: '0.85rem' }}>{inputMode === 'keyboard' ? 'Use the on-screen piano or your A–; and W–P keys.' : 'Allow microphone access when prompted to play an acoustic piano.'}</p>
            {audioCaptureError && <p role="alert" style={{ color: '#fca5a5' }}>{audioCaptureError}</p>}
            <button
              disabled={audioFinalizing}
              onClick={handleStart}
              style={{
                padding: '14px 40px',
                background: 'linear-gradient(135deg, #a855f7, #7c3aed)',
                color: '#fff',
                border: 'none',
                borderRadius: '100px',
                fontSize: '1.1rem',
                fontWeight: 700,
                cursor: audioFinalizing ? 'wait' : 'pointer',
                boxShadow: '0 8px 32px #a855f740',
              }}
            >
              🎵 Start Performance
            </button>
          </div>
        ) : isComplete ? (
          <div style={{ textAlign: 'center', animation: 'fadeIn 0.4s ease' }}>
            <div style={{ fontSize: '3rem' }}>🎉</div>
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
                { label: 'Max Combo', value: `🔥 ${maxCombo}`, color: '#f97316' },
                { label: 'Notes Hit', value: `${correct}/${events.length}`, color: '#60a5fa' },
              ].map(({ label, value, color }) => (
                <div key={label} style={{
                  background: 'var(--bg-card, #1a1a3e)',
                  borderRadius: '12px',
                  padding: '14px 24px',
                  border: '1px solid var(--border-color, rgba(255,255,255,0.08))',
                  textAlign: 'center',
                }}>
                  <div style={{ fontSize: '1.4rem', fontWeight: 800, color }}>{value}</div>
                  <div style={{ fontSize: '0.75rem', color: 'var(--text-secondary, #9ca3af)', marginTop: '4px' }}>{label}</div>
                </div>
              ))}
            </div>
            {!isTargetedDrill && missedEvents.length > 0 && (
              <div style={{ maxWidth: '620px', margin: '0 auto 22px', color: 'var(--text-secondary, #9ca3af)' }}>
                <strong style={{ color: '#fff' }}>Let’s practice these notes next:</strong>
                <div style={{ marginTop: '8px' }}>{missedEvents.map((event, index) => `${event.note} (${mistakeResults[events.indexOf(event)]?.result.replace('_', ' ')})`).join(' · ')}</div>
                <button type="button" disabled={analysisSaving || audioFinalizing || (requiresAudio && !performanceAudio)} onClick={startMistakePractice} style={{ marginTop: '14px', padding: '10px 20px', borderRadius: '999px', border: '1px solid #a855f7', background: 'rgba(168,85,247,0.16)', color: '#fff', fontWeight: 700, cursor: analysisSaving || audioFinalizing ? 'wait' : 'pointer' }}>
                  Practice missed notes
                </button>
              </div>
            )}
            {analysisSaving && <p role="status" style={{ color: 'var(--text-secondary, #9ca3af)' }}>Saving your practice analysis…</p>}
            {analysisError && <p role="alert" style={{ color: '#fca5a5' }}>{analysisError}</p>}
            {audioCaptureError && <p role="alert" style={{ color: '#fca5a5' }}>{audioCaptureError}</p>}
            {requiresAudio && !performanceAudio && audioCaptureError && <button type="button" onClick={handleStart} style={{ marginBottom: '12px', padding: '9px 16px', borderRadius: '999px', border: '1px solid #a855f7', background: 'transparent', color: '#fff', cursor: 'pointer' }}>Restart performance recording</button>}
            <button
              disabled={analysisSaving || audioFinalizing || isSubmitting || (requiresAudio && !performanceAudio)}
              onClick={() => void submitCompletion()}
              style={{
                padding: '12px 32px',
                background: 'linear-gradient(135deg, #a855f7, #7c3aed)',
                color: '#fff',
                border: 'none',
                borderRadius: '100px',
                fontWeight: 700,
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
                  background: '#a855f7',
                  border: 'none',
                  color: '#fff',
                  width: '40px',
                  height: '40px',
                  borderRadius: '50%',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  cursor: 'pointer',
                  boxShadow: '0 4px 12px rgba(168,85,247,0.3)',
                }}
              >
                {controller.isPlaying ? <Pause size={18} /> : <Play size={18} style={{ marginLeft: '2px' }} />}
              </button>
              <button
                onClick={handleStop}
                style={{
                  background: 'rgba(255,255,255,0.06)',
                  border: '1px solid var(--border-color)',
                  color: 'var(--text-secondary)',
                  width: '36px',
                  height: '36px',
                  borderRadius: '50%',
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
              <div style={{ fontSize: '0.8rem', color: 'var(--text-secondary, #9ca3af)' }}>PLAY NOW <strong style={{ color: '#fff', marginLeft: 8 }}>{controller.activeNotes.join(' + ') || 'Listen for the next note'}</strong></div>
              {upcomingNotes.length > 0 && <div style={{ marginTop: 5, fontSize: '0.8rem', color: '#c4b5fd' }}>UP NEXT <strong style={{ marginLeft: 8 }}>{upcomingNotes.map(event => event.note).join(' · ')}</strong></div>}
              <div style={{ marginTop: 7, fontSize: '0.85rem', color: '#d1d5db' }}>{feedback}{isRecording && <span style={{ color: '#fca5a5', marginLeft: 8 }}>· Recording performance</span>}</div>
            </div>

            {/* Double-rail Scrolling Visualizer Container */}
            <div style={{
              position: 'relative',
              height: '200px',
              background: 'rgba(0,0,0,0.25)',
              borderRadius: '16px',
              border: '1px solid rgba(255,255,255,0.05)',
              overflow: 'hidden',
              boxShadow: 'inset 0 4px 20px rgba(0,0,0,0.4)',
              display: 'flex',
              flexDirection: 'column',
            }}>
              {/* Static Unified Playhead line in the center */}
              <div style={{
                position: 'absolute',
                left: `${playheadX}px`,
                top: 0,
                bottom: 0,
                width: '2px',
                background: 'linear-gradient(180deg, transparent, #a855f7, transparent)',
                boxShadow: '0 0 10px #a855f7',
                zIndex: 10,
              }} />

              {/* Top Rail: Right Hand */}
              <div style={{
                flex: 1,
                borderBottom: '1px dashed rgba(255,255,255,0.08)',
                position: 'relative',
              }}>
                <span style={{
                  position: 'absolute',
                  top: '6px',
                  left: '12px',
                  fontSize: '0.65rem',
                  fontWeight: 700,
                  color: '#a855f7',
                  opacity: 0.5,
                  textTransform: 'uppercase',
                }}>Right Hand Rail</span>

                {events.filter(e => e.hand !== 'left').map((e, idx) => {
                  const leftPos = playheadX + ((e.relative_time - controller.currentTime) * pxPerSec);
                  const width = Math.max(30, e.duration * pxPerSec);
                  const isCurrent = controller.currentTime >= e.relative_time && controller.currentTime <= e.relative_time + e.duration;
                  const isPast = controller.currentTime > e.relative_time + e.duration;

                  const midiNum = noteFromName(e.note)?.midi || 60;
                  const row = (midiNum % 6) * 8; // distributed height in rail

                  return (
                    <div
                      key={idx}
                      style={{
                        position: 'absolute',
                        left: `${leftPos}px`,
                        top: `${20 + row}px`,
                        width: `${width}px`,
                        height: '18px',
                        background: isCurrent ? 'linear-gradient(135deg, #a855f7, #7c3aed)' : isPast ? 'rgba(255,255,255,0.03)' : 'rgba(168,85,247,0.35)',
                        border: isCurrent ? '1px solid #c084fc' : '1px solid rgba(255,255,255,0.05)',
                        borderRadius: '4px',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        fontSize: '0.6rem',
                        fontWeight: 700,
                        color: isCurrent ? '#fff' : 'var(--text-secondary)',
                        boxShadow: isCurrent ? '0 0 12px rgba(168,85,247,0.6)' : 'none',
                        transition: 'left 0.1s linear',
                      }}
                    >
                      {e.note}
                    </div>
                  );
                })}
              </div>

              {/* Bottom Rail: Left Hand */}
              <div style={{
                flex: 1,
                position: 'relative',
              }}>
                <span style={{
                  position: 'absolute',
                  top: '6px',
                  left: '12px',
                  fontSize: '0.65rem',
                  fontWeight: 700,
                  color: '#60a5fa',
                  opacity: 0.5,
                  textTransform: 'uppercase',
                }}>Left Hand Rail</span>

                {events.filter(e => e.hand === 'left').map((e, idx) => {
                  const leftPos = playheadX + ((e.relative_time - controller.currentTime) * pxPerSec);
                  const width = Math.max(30, e.duration * pxPerSec);
                  const isCurrent = controller.currentTime >= e.relative_time && controller.currentTime <= e.relative_time + e.duration;
                  const isPast = controller.currentTime > e.relative_time + e.duration;

                  const midiNum = noteFromName(e.note)?.midi || 60;
                  const row = (midiNum % 6) * 8;

                  return (
                    <div
                      key={idx}
                      style={{
                        position: 'absolute',
                        left: `${leftPos}px`,
                        top: `${20 + row}px`,
                        width: `${width}px`,
                        height: '18px',
                        background: isCurrent ? 'linear-gradient(135deg, #3b82f6, #1d4ed8)' : isPast ? 'rgba(255,255,255,0.03)' : 'rgba(59,130,246,0.35)',
                        border: isCurrent ? '1px solid #60a5fa' : '1px solid rgba(255,255,255,0.05)',
                        borderRadius: '4px',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        fontSize: '0.6rem',
                        fontWeight: 700,
                        color: isCurrent ? '#fff' : 'var(--text-secondary)',
                        boxShadow: isCurrent ? '0 0 12px rgba(59,130,246,0.6)' : 'none',
                        transition: 'left 0.1s linear',
                      }}
                    >
                      {e.note}
                    </div>
                  );
                })}
              </div>
            </div>

            {/* Stop button / recording log */}
            <div style={{ display: 'flex', justifyContent: 'center', gap: '16px' }}>
              <button
                onClick={handleStop}
                style={{
                  display: 'flex', alignItems: 'center', gap: '8px',
                  padding: '10px 24px',
                  background: '#ef4444',
                  color: '#fff',
                  border: 'none',
                  borderRadius: '100px',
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
      </div>

      <FocusKeyboard
        notes={events.map(event => event.note)}
        activeNote={controller.activeNotes[0]}
        onNotePlay={note => recordNote(note, 'keyboard')}
      />
    </div>
  );
};
