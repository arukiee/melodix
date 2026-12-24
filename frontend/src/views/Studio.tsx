import { useState, useEffect, useRef } from 'react';
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom';
import type {
  PracticeMission, PracticePhase,
  LearningLevel, LyricAlignment, SongPhrase,
  PracticeSessionResponse,
} from '../api/practice';
import { getPipelineStatus, getSongById } from '../api/audio';
import { LearnModeWorkspace }    from '../components/Studio/LearnModeWorkspace';
import { PracticeModeWorkspace } from '../components/Studio/PracticeModeWorkspace';
import { PerformModeWorkspace }  from '../components/Studio/PerformModeWorkspace';
import { practiceApi }           from '../api/practice';
import { Button } from '../components/Button';
import { songNotesApi } from '../api/songNotes';
import { studentClassroomApi } from '../api/classroom';
import styles from './Studio.module.css';

// ── Mode tab type ──────────────────────────────────────────────────────────
type GlobalMode = 'learn' | 'practice' | 'perform';

const MODE_META: Record<GlobalMode, { label: string; color: string }> = {
  learn:   { label: 'Learn', color: '#22c55e' },
  practice:{ label: 'Practice', color: '#3b82f6' },
  perform: { label: 'Perform', color: '#a855f7' },
};

// ── Level-to-mode mapping ──────────────────────────────────────────────────
function levelToMode(levelNumber: number): GlobalMode {
  if (levelNumber <= 2) return 'learn';
  if (levelNumber <= 4) return 'practice';
  return 'perform';
}

export function Studio() {
  const navigate  = useNavigate();
  const { songId: routeId } = useParams<{ songId: string }>();
  const [searchParams] = useSearchParams();

  // Raw API data
  const [curriculum,     setCurriculum]     = useState<PracticeSessionResponse | null>(null);
  const [songTitle,      setSongTitle]      = useState('Course Practice');
  const [isJobMode,      setIsJobMode]      = useState(false);
  const [isLoading,      setIsLoading]      = useState(true);
  const [error,          setError]          = useState<string | null>(null);
  const [progressError,  setProgressError]  = useState<string | null>(null);

  // UI state
  const [globalMode,     setGlobalMode]     = useState<GlobalMode>('learn');
  const [activeMission,  setActiveMission]  = useState<PracticeMission | null>(null);
  const [reviewedMission, setReviewedMission] = useState<string>();
  const previewOnly = isJobMode || (curriculum?.arrangement_status !== 'validated' && !curriculum?.review_required);
  const needsReview = previewOnly || (curriculum?.review_required && reviewedMission !== activeMission?.id);
  const [activeLevel,    setActiveLevel]    = useState<LearningLevel | null>(null);
  const [sidebarOpen,    setSidebarOpen]    = useState(() => window.innerWidth >= 760);
  const [makingProgram,  setMakingProgram]  = useState(false);
  const completingMissionRef = useRef(false);

  // Derived
  const levels:         LearningLevel[]  = curriculum?.levels  ?? [];
  const lyricAlignment: LyricAlignment | null = curriculum?.lyricAlignment ?? null;
  const phrases:        SongPhrase[]     = curriculum?.phrases  ?? [];
  const legacyPhases:   PracticePhase[]  = curriculum?.phases   ?? [];

  useEffect(() => {
    let active = true;
    const fetchCurriculum = async () => {
      if (!routeId) { setError("No song ID found."); setIsLoading(false); return; }
      try {
        setIsLoading(true);
        setReviewedMission(undefined);
        setActiveMission(null);
        setError(null);
        let curr: PracticeSessionResponse;
        let isJob = false;

        // 1. Try loading as a catalog song
        try {
          curr = await practiceApi.getSongPractice(routeId);
          isJob = false;
        } catch (err) {
          if ((err as { response?: { status?: number } })?.response?.status !== 404) {
            throw err;
          }
          // 2. Fallback to processing job for uploaded audio files
          curr = await practiceApi.getJobPractice(routeId);
          isJob = true;
        }

        if (!active) return;
        // A preview must include the detected bass and chords, without teaching inferred parts.
        if (curr.arrangement_status === 'unverified' && !curr.review_required) {
          const full = curr.levels?.flatMap(level => level.missions).find(m => m.type === 'performance');
          const first = curr.levels?.[0];
          if (first && full?.expectedEvents?.length) {
            curr = { ...curr, levels: [{ ...first, missions: [{ ...full, title: 'Detected notes' }] }] };
          }
        }
        setIsJobMode(isJob);
        setCurriculum(curr);

        // Resume the persisted mission cursor when the learner reopens a song.
        const assignedHand = searchParams.has('assignmentId')
          ? ['right', 'left', 'both'][Number(searchParams.get('phase') || 1) - 1] : undefined;
        const resumed = (curr.levels ?? []).flatMap(level =>
          level.missions.map(mission => ({ level, mission }))
        ).find(({ mission }) => assignedHand ? mission.handMode === assignedHand : mission.id === curr.current_mission_id);
        const firstLevel = (curr.levels ?? [])[0];
        if (resumed) {
          setActiveMission(resumed.mission);
          setActiveLevel(resumed.level);
          setGlobalMode(assignedHand ? 'practice' : levelToMode(resumed.level.levelNumber));
        } else if (firstLevel?.missions?.[0]) {
          setActiveMission(firstLevel.missions[0]);
          setActiveLevel(firstLevel);
          setGlobalMode(levelToMode(firstLevel.levelNumber));
        } else if ((curr.phases ?? [])[0]?.missions?.[0]) {
          // Fallback to legacy phases
          setActiveMission(curr.phases[0].missions[0]);
        }

        // Fetch title
        if (!isJob) {
          try {
            const song = await getSongById(routeId);
            if (active && song?.title) setSongTitle(song.title);
          } catch { /* non-critical */ }
        } else {
          try {
            const jobStatus = await getPipelineStatus(routeId);
            if (jobStatus?.song_id) {
              const song = await getSongById(jobStatus.song_id);
              if (active && song?.title) setSongTitle(song.title);
            }
          } catch { /* non-critical */ }
        }
      } catch (err: any) {
        if (!active) return;
        console.error(err);
        setError('Failed to load learning curriculum. ' + err.message);
      } finally {
        if (active) setIsLoading(false);
      }
    };
    const start = window.setTimeout(fetchCurriculum, 0);
    return () => { active = false; window.clearTimeout(start); };
  }, [routeId]);

  const makeProgram = async () => {
    if (!routeId) return;
    setMakingProgram(true);
    try {
      navigate(`/song/${(await songNotesApi.makeProgram(routeId)).song_id}/edit`);
    } catch (err: any) {
      setProgressError(err.response?.data?.detail ?? 'Could not make the learning program. Please try again.');
      setMakingProgram(false);
    }
  };

  // Modes change how the selected mission is practiced, not which mission is selected.
  const handleModeSwitch = (mode: GlobalMode) => {
    setGlobalMode(mode);
  };

  const handleMissionSelect = (mission: PracticeMission, level: LearningLevel) => {
    if (window.innerWidth < 760) setSidebarOpen(false);
    setActiveMission(mission);
    setActiveLevel(level);
    setGlobalMode(levelToMode(level.levelNumber));
  };

  const selectCurrentMission = (response: PracticeSessionResponse) => {
    setCurriculum(response);
    const allMissions = (response.levels ?? []).flatMap(level =>
      level.missions.map(mission => ({ level, mission }))
    );
    const current = allMissions.find(({ mission }) =>
      mission.id === response.current_mission_id && mission.status !== 'completed'
    ) ?? allMissions.find(({ mission }) =>
      mission.status === 'available' || mission.status === 'in_progress'
    );

    if (current) {
      setActiveMission(current.mission);
      setActiveLevel(current.level);
      setGlobalMode(levelToMode(current.level.levelNumber));
      return true;
    }

    const legacyMission = (response.phases ?? []).flatMap(phase => phase.missions)
      .find(mission => mission.id === response.current_mission_id && mission.status !== 'completed');
    if (legacyMission) {
      setActiveMission(legacyMission);
      setActiveLevel(null);
      return true;
    }

    setActiveMission(null);
    setActiveLevel(null);
    return false;
  };

  const handleMissionComplete = async (score?: number, recording?: Blob, sessionId?: string) => {
    if (!activeMission || !routeId || completingMissionRef.current) return;
    completingMissionRef.current = true;
    setProgressError(null);

    const assignmentId = searchParams.get('assignmentId');
    if (assignmentId) {
      try {
        if (!sessionId) {
          setGlobalMode('practice');
          completingMissionRef.current = false;
          return;
        }
        if (globalMode === 'perform') {
          if (!recording) throw new Error('The performance recording is missing. Retry the performance to submit it.');
          await studentClassroomApi.submitAssignmentWithAudio(assignmentId, {
            practice_session_id: sessionId,
            audio: recording,
          });
        } else {
          await studentClassroomApi.submitAssignment(assignmentId, {
            practice_session_id: sessionId,
          });
        }
      } catch (err: any) {
        setProgressError(err.response?.data?.detail ?? err.message ?? 'Could not submit this assignment. Please try again.');
        completingMissionRef.current = false;
        return;
      }
    }

    const isReplay = activeMission.status === 'completed' || activeMission.status === 'locked' ||
      Boolean(curriculum?.current_mission_id && activeMission.id !== curriculum.current_mission_id);
    if (isReplay) {
      if (assignmentId) navigate('/classes');
      else if (curriculum && !selectCurrentMission(curriculum)) {
        alert('Congratulations! You have completed all levels!');
      }
      completingMissionRef.current = false;
      return;
    }

    let updated: PracticeSessionResponse;
    try {
      updated = isJobMode
        ? await practiceApi.submitJobMissionProgress(
            routeId,
            activeMission.id,
            'completed',
            score
          )
        : await practiceApi.submitSongMissionProgress(
            routeId,
            activeMission.id,
            'completed',
            score,
            reviewedMission
          );
    } catch (err: any) {
      if (err.response?.status === 409) {
        try {
          const refreshed = isJobMode
            ? await practiceApi.getJobPractice(routeId)
            : await practiceApi.getSongPractice(routeId);
          const alreadyCompleted = refreshed.completed_mission_ids?.includes(activeMission.id) ||
            (refreshed.levels ?? []).some(level => level.missions.some(mission =>
              mission.id === activeMission.id && mission.status === 'completed'
            )) || (refreshed.phases ?? []).some(phase => phase.missions.some(mission =>
              mission.id === activeMission.id && mission.status === 'completed'
            ));
          const hasNextMission = selectCurrentMission(refreshed);
          if (alreadyCompleted && !hasNextMission) alert('Congratulations! You have completed all levels!');
          if (!alreadyCompleted) {
            setProgressError(err.response?.data?.detail ?? 'Mission order changed. Your course position was refreshed.');
          }
        } catch {
          setProgressError(err.response?.data?.detail ?? 'Could not refresh your course progress. Please try again.');
        }
      } else {
        setProgressError(err.response?.data?.detail ?? err.message ?? 'Could not save mission progress.');
      }
      completingMissionRef.current = false;
      return;
    }
    if (assignmentId) navigate('/classes');
    else if (!selectCurrentMission(updated)) {
      alert('Congratulations! You have completed all levels!');
    }
    completingMissionRef.current = false;
  };

  // ── Loading / Error states ─────────────────────────────────────────────
  if (isLoading) {
    return (
      <div className={styles.studioContainer} style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', color: 'white', flexDirection: 'column', gap: '12px' }}>
        <div style={{ width: '40px', height: '40px', border: '3px solid #7c3aed', borderTopColor: 'transparent', borderRadius: '50%', animation: 'spin 0.8s linear infinite' }} />
        Loading Curriculum…
      </div>
    );
  }

  if (error) {
    return (
      <div className={styles.studioContainer} style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', color: '#ef4444' }}>
        {error}
      </div>
    );
  }

  // ── Workspace renderer ─────────────────────────────────────────────────
  const renderWorkspace = () => {
    if (!activeMission || !routeId) return <p>No playable score. <Link to="/upload">Upload MIDI</Link></p>;
    if (!activeMission.expectedEvents?.length) {
      return (
        <div style={{ minHeight: '100%', display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center', gap: '12px', padding: '32px', textAlign: 'center', color: 'var(--text-secondary)' }}>
          <h2 style={{ margin: 0, color: 'var(--text-primary)' }}>This lesson does not have piano notes yet.</h2>
          <p style={{ margin: 0 }}>Melodix couldn't find a free source for this song. <Link to="/upload">Upload a recording or MIDI file</Link> of it and Melodix will turn it into piano notes.</p>
        </div>
      );
    }
    if (needsReview) return <>
      <div style={{ padding: '16px 56px', textAlign: 'center' }}>
        {curriculum?.editable_draft ? <>
          <p>These notes came from your recording and may have mistakes. Check them once and Melodix turns the song into a step-by-step learning program.</p>
          <Button variant="primary" disabled={makingProgram} onClick={() => void makeProgram()}>{makingProgram ? 'Preparing…' : 'Make learning program'}</Button>
        </> : previewOnly ? <p>Unverified notes · Preview only. Check the pitch and timing by ear. Use reviewed MIDI for scoring.</p> : <>
        <p>{curriculum?.reviewed_phrase ? 'Your private arrangement · Check this part before scoring.' : 'Check the notes and timing. Practice scores apply only to your MIDI file.'}</p>
        <button type="button" onClick={() => setReviewedMission(activeMission.id)}>Notes sound right</button></>}
        {curriculum?.editable_draft ? <br /> : !previewOnly && ' · '}<Link to="/upload">{previewOnly ? 'Import corrected MIDI as a separate song' : 'Upload a corrected MIDI file'}</Link>
      </div>
      <LearnModeWorkspace key={activeMission.id} mission={activeMission} lyricAlignment={lyricAlignment}
        draftId={curriculum?.editable_draft ? routeId : undefined} />
    </>;
    const mode = levels.length > 0 ? globalMode : activeLevel?.learningMode ?? 'practice';

    if (mode === 'learn') {
      return (
        <LearnModeWorkspace
          key={activeMission.id}
          mission={activeMission}
          lyricAlignment={lyricAlignment}
          onComplete={handleMissionComplete}
        />
      );
    }

    if (mode === 'perform') {
      return (
        <PerformModeWorkspace
          assignmentId={searchParams.get('assignmentId') ?? undefined}
          key={activeMission.id}
          mission={activeMission}
          onComplete={handleMissionComplete}
          onExit={() => navigate('/library')}
          scoreTarget={isJobMode ? { jobId: routeId } : { songId: routeId }}
          reviewedMission={reviewedMission}
          requiresAudio={Boolean(searchParams.get('assignmentId'))}
        />
      );
    }

    // Practice mode
    return (
      <PracticeModeWorkspace
        key={activeMission.id}
        mission={activeMission}
        reviewedMission={reviewedMission}
        lyricAlignment={lyricAlignment}
        phrases={phrases}
        assignmentId={searchParams.get('assignmentId') ?? undefined}
        scoreTarget={isJobMode ? { jobId: routeId } : { songId: routeId }}
        onComplete={(score, sessionId) => handleMissionComplete(score, undefined, sessionId)}
      />
    );
  };

  const hasNewCurriculum = levels.length > 0;

  return (
    <div style={{ display: 'flex', height: '100vh', background: 'var(--bg-primary, #090b12)', overflow: 'hidden' }}>

      {/* ── Left Sidebar ──────────────────────────────────────────────── */}
      {sidebarOpen && (
        <div style={{
          width: 'min(300px, 80vw)',
          borderRight: '1px solid var(--border-color)',
          background: 'var(--bg-elevated)',
          overflowY: 'auto',
          display: 'flex',
          flexDirection: 'column',
          flexShrink: 0,
        }}>
          {/* Song title */}
          <div style={{ padding: '20px', borderBottom: '1px solid var(--border-color)', background: 'var(--bg-card)' }}>
            <h2 style={{ fontSize: '1rem', fontWeight: 700, margin: 0, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
              {songTitle}
            </h2>
            <p style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', margin: '4px 0 0 0' }}>
              Choose how you want to play this song.
            </p>
          </div>

          {/* ── 3-Mode Tabs ─────────────────────────────────────────── */}
          {hasNewCurriculum && (
            <div style={{
              display: 'flex',
              borderBottom: '1px solid var(--border-color)',
            }}>
              {(['learn', 'practice', 'perform'] as GlobalMode[]).map(mode => {
                const m = MODE_META[mode];
                const active = globalMode === mode;
                return (
                  <button
                    key={mode}
                    disabled={needsReview}
                    onClick={() => handleModeSwitch(mode)}
                    title={`${m.label} Mode`}
                    style={{
                      flex: 1,
                      padding: '10px 4px',
                      background: active ? 'transparent' : 'rgba(0,0,0,0.15)',
                      border: 'none',
                      borderBottom: active ? `2px solid ${m.color}` : '2px solid transparent',
                      color: active ? m.color : 'var(--text-secondary)',
                      fontWeight: active ? 700 : 500,
                      fontSize: '0.78rem',
                      cursor: 'pointer',
                      transition: 'all 0.15s ease',
                    }}
                  >
                    {m.label}
                  </button>
                );
              })}
            </div>
          )}

          {/* ── Mission List ─────────────────────────────────────────── */}
          <div style={{ flex: 1, padding: '16px', display: 'flex', flexDirection: 'column', gap: '16px' }}>
            {hasNewCurriculum ? (
              levels.filter(level => level.missions.length).map(level => (
                  <div key={level.id}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '8px' }}>
                      <span style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                        Level {level.levelNumber} · {MODE_META[levelToMode(level.levelNumber)].label}
                      </span>
                    </div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: '6px' }}>
                      {level.missions.map(mission => {
                        const isActive = activeMission?.id === mission.id;
                        return (
                          <button
                            type="button"
                            key={mission.id}
                            onClick={() => handleMissionSelect(mission, level)}
                            style={{
                              width: '100%',
                              textAlign: 'left',
                              padding: '10px 12px',
                              borderRadius: '8px',
                              cursor: 'pointer',
                              background: isActive ? 'var(--bg-elevated)' : 'var(--bg-card)',
                              color: 'var(--text-primary)',
                              border: isActive ? `1px solid ${MODE_META[globalMode].color}` : '1px solid var(--border-color)',
                              transition: 'all 0.15s ease',
                            }}
                          >
                            <div style={{ fontWeight: 600, fontSize: '0.85rem' }}>{mission.title}</div>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))
            ) : (
              // Fallback: legacy phases
              legacyPhases.map(phase => (
                <div key={phase.id}>
                  <h3 style={{ fontSize: '0.8rem', color: 'var(--accent-primary)', textTransform: 'uppercase', letterSpacing: '0.05em', marginBottom: '8px' }}>
                    {phase.title}
                  </h3>
                  {phase.missions.map(mission => {
                    const isActive = activeMission?.id === mission.id;
                    return (
                      <button
                        type="button"
                        key={mission.id}
                        onClick={() => setActiveMission(mission)}
                        style={{
                          width: '100%',
                          textAlign: 'left',
                          padding: '10px 12px',
                          borderRadius: '8px',
                          cursor: 'pointer',
                          background: isActive ? 'var(--bg-elevated)' : 'var(--bg-card)',
                          color: 'var(--text-primary)',
                          border: isActive ? '1px solid var(--accent-primary)' : '1px solid var(--border-color)',
                          marginBottom: '6px',
                        }}
                      >
                        <div style={{ fontWeight: 600, fontSize: '0.85rem' }}>{mission.title}</div>
                      </button>
                    );
                  })}
                </div>
              ))
            )}
          </div>

          {/* Back button */}
          <div style={{ padding: '16px', borderTop: '1px solid var(--border-color)' }}>
            <button
              onClick={() => navigate('/library')}
              style={{
                width: '100%',
                padding: '10px',
                background: 'var(--bg-card)',
                border: '1px solid var(--border-color)',
                borderRadius: '8px',
                color: 'var(--text-secondary)',
                fontSize: '0.85rem',
                cursor: 'pointer',
              }}
            >
              ← Back to Library
            </button>
          </div>
        </div>
      )}

      {/* ── Main Workspace ───────────────────────────────────────────── */}
      <div style={{ flex: 1, minWidth: 0, overflowY: 'auto', position: 'relative' }}>
        {/* Toggle sidebar button */}
        <button
          aria-label="Toggle lesson menu" aria-expanded={sidebarOpen}
          onClick={() => setSidebarOpen(o => !o)}
          style={{
            position: 'absolute',
            top: '6px',
            left: '6px',
            zIndex: 10,
            width: '32px',
            height: '32px',
            borderRadius: '8px',
            background: 'var(--bg-card)',
            border: '1px solid var(--border-color)',
            color: 'var(--text-secondary)',
            cursor: 'pointer',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'center',
            fontSize: '1rem',
          }}
          title={sidebarOpen ? 'Hide sidebar' : 'Show sidebar'}
        >
          {sidebarOpen ? '◀' : '▶'}
        </button>

        {progressError && (
          <div role="alert" style={{ margin: '56px 20px 0', padding: '12px 16px', borderRadius: '8px', background: 'rgba(239,68,68,0.12)', border: '1px solid rgba(239,68,68,0.35)', color: '#fecaca', display: 'flex', justifyContent: 'space-between', gap: '16px', alignItems: 'center' }}>
            <span>{progressError}</span>
            <button type="button" onClick={() => setProgressError(null)} aria-label="Dismiss message" style={{ border: 0, background: 'transparent', color: 'inherit', fontSize: '1.1rem', cursor: 'pointer' }}>×</button>
          </div>
        )}

        {activeMission ? renderWorkspace() : (
          <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'center', height: '100%', color: 'var(--text-secondary)' }}>
            Select a mission from the sidebar to begin.
          </div>
        )}
      </div>
    </div>
  );
}
