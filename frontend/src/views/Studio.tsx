import { useState, useEffect, useRef } from 'react';
import { useNavigate, useParams, useSearchParams } from 'react-router-dom';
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
import { recordPracticeSession, studentClassroomApi } from '../api/classroom';
import styles from './Studio.module.css';

// ── Mode tab type ──────────────────────────────────────────────────────────
type GlobalMode = 'learn' | 'practice' | 'perform';

const MODE_META: Record<GlobalMode, { label: string; emoji: string; color: string }> = {
  learn:   { label: 'Learn',   emoji: '🟢', color: '#22c55e' },
  practice:{ label: 'Practice',emoji: '🔵', color: '#3b82f6' },
  perform: { label: 'Perform', emoji: '🟣', color: '#a855f7' },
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
  const [songTitle,      setSongTitle]      = useState('AI Curriculum Practice');
  const [isJobMode,      setIsJobMode]      = useState(false);
  const [isLoading,      setIsLoading]      = useState(true);
  const [error,          setError]          = useState<string | null>(null);
  const [progressError,  setProgressError]  = useState<string | null>(null);

  // UI state
  const [globalMode,     setGlobalMode]     = useState<GlobalMode>('learn');
  const [activeMission,  setActiveMission]  = useState<PracticeMission | null>(null);
  const [activeLevel,    setActiveLevel]    = useState<LearningLevel | null>(null);
  const [sidebarOpen,    setSidebarOpen]    = useState(true);
  const completingMissionRef = useRef(false);

  // Derived
  const levels:         LearningLevel[]  = curriculum?.levels  ?? [];
  const lyricAlignment: LyricAlignment | null = curriculum?.lyricAlignment ?? null;
  const phrases:        SongPhrase[]     = curriculum?.phrases  ?? [];
  const legacyPhases:   PracticePhase[]  = curriculum?.phases   ?? [];

  // Filter levels by current global mode
  const visibleLevels = levels.filter(lv => lv.learningMode === globalMode);

  useEffect(() => {
    const fetchCurriculum = async () => {
      if (!routeId) { setError("No song ID found."); setIsLoading(false); return; }
      try {
        setIsLoading(true);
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

        setIsJobMode(isJob);
        setCurriculum(curr);

        // Resume the persisted mission cursor when the learner reopens a song.
        const resumed = (curr.levels ?? []).flatMap(level =>
          level.missions.map(mission => ({ level, mission }))
        ).find(({ mission }) => mission.id === curr.current_mission_id);
        const firstLevel = (curr.levels ?? [])[0];
        if (resumed) {
          setActiveMission(resumed.mission);
          setActiveLevel(resumed.level);
          setGlobalMode(levelToMode(resumed.level.levelNumber));
        } else if (firstLevel?.missions?.[0]) {
          setActiveMission(firstLevel.missions[0]);
          setActiveLevel(firstLevel);
        } else if ((curr.phases ?? [])[0]?.missions?.[0]) {
          // Fallback to legacy phases
          setActiveMission(curr.phases[0].missions[0]);
        }

        // Fetch title
        if (!isJob) {
          try {
            const song = await getSongById(routeId);
            if (song?.title) setSongTitle(song.title);
          } catch { /* non-critical */ }
        } else {
          try {
            const jobStatus = await getPipelineStatus(routeId);
            if (jobStatus?.song_id) {
              const song = await getSongById(jobStatus.song_id);
              if (song?.title) setSongTitle(song.title);
            }
          } catch { /* non-critical */ }
        }
      } catch (err: any) {
        console.error(err);
        setError('Failed to load learning curriculum. ' + err.message);
      } finally {
        setIsLoading(false);
      }
    };
    fetchCurriculum();
  }, [routeId]);

  // Switch global mode → select first mission in that mode
  const handleModeSwitch = (mode: GlobalMode) => {
    setGlobalMode(mode);
    const targetLevels = levels.filter(lv => lv.learningMode === mode);
    const target = targetLevels
      .flatMap(level => level.missions.map(mission => ({ level, mission })))
      .find(({ mission }) => mission.status === 'available' || mission.status === 'in_progress');
    if (target) {
      setActiveMission(target.mission);
      setActiveLevel(target.level);
    }
  };

  const handleMissionSelect = (mission: PracticeMission, level: LearningLevel) => {
    setActiveMission(mission);
    setActiveLevel(level);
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

  const handleMissionComplete = async (score?: number, recording?: Blob) => {
    if (!activeMission || !routeId || completingMissionRef.current) return;
    completingMissionRef.current = true;
    setProgressError(null);

    const assignmentId = searchParams.get('assignmentId');
    if (assignmentId) {
      try {
        const session = await recordPracticeSession({
          song_id: routeId,
          phase: Number(searchParams.get('phase') || 1),
          accuracy: Math.max(0, Math.min(100, score ?? 0)),
        });
        if (activeLevel?.learningMode === 'perform') {
          if (!recording) throw new Error('The performance recording is missing. Retry the performance to submit it.');
          await studentClassroomApi.submitAssignmentWithAudio(assignmentId, {
            practice_session_id: session.id,
            audio: recording,
          });
        } else {
          await studentClassroomApi.submitAssignment(assignmentId, {
            practice_session_id: session.id,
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
      if (curriculum && !selectCurrentMission(curriculum)) {
        alert('🎉 Congratulations! You have completed all levels!');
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
            score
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
          if (alreadyCompleted && !hasNextMission) alert('🎉 Congratulations! You have completed all levels!');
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
    const hasNextMission = selectCurrentMission(updated);
    if (!hasNextMission) {
      alert('🎉 Congratulations! You have completed all levels!');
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
    if (!activeMission || !routeId) return null;
    const mode = activeLevel?.learningMode ?? 'practice';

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
          key={activeMission.id}
          mission={activeMission}
          lyricAlignment={lyricAlignment}
          onComplete={handleMissionComplete}
          scoreTarget={isJobMode ? { jobId: routeId } : { songId: routeId }}
          requiresAudio={Boolean(searchParams.get('assignmentId'))}
        />
      );
    }

    // practice (levels 3–4)
    return (
      <PracticeModeWorkspace
        key={activeMission.id}
        mission={activeMission}
        lyricAlignment={lyricAlignment}
        phrases={phrases}
        scoreTarget={isJobMode ? { jobId: routeId } : { songId: routeId }}
        onComplete={handleMissionComplete}
      />
    );
  };

  const hasNewCurriculum = levels.length > 0;

  return (
    <div style={{ display: 'flex', height: '100vh', background: 'var(--bg-primary, #090b12)', overflow: 'hidden' }}>

      {/* ── Left Sidebar ──────────────────────────────────────────────── */}
      {sidebarOpen && (
        <div style={{
          width: '300px',
          borderRight: '1px solid var(--border-color)',
          background: 'var(--bg-elevated, #111827)',
          overflowY: 'auto',
          display: 'flex',
          flexDirection: 'column',
          flexShrink: 0,
        }}>
          {/* Song title */}
          <div style={{ padding: '20px', borderBottom: '1px solid var(--border-color, rgba(148,163,184,0.16))', background: '#111827' }}>
            <h2 style={{ fontSize: '1rem', fontWeight: 700, margin: 0, whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
              {songTitle}
            </h2>
            <p style={{ fontSize: '0.75rem', color: 'var(--text-secondary)', margin: '4px 0 0 0' }}>
              {hasNewCurriculum ? '5-Step Progressive Curriculum' : 'Structured practice steps'}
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
                    onClick={() => handleModeSwitch(mode)}
                    title={`${m.emoji} ${m.label} Mode`}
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
                    {m.emoji} {m.label}
                  </button>
                );
              })}
            </div>
          )}

          {/* ── Mission List ─────────────────────────────────────────── */}
          <div style={{ flex: 1, padding: '16px', display: 'flex', flexDirection: 'column', gap: '16px' }}>
            {hasNewCurriculum ? (
              visibleLevels.length === 0 ? (
                <div style={{ color: 'var(--text-secondary)', fontSize: '0.8rem', textAlign: 'center', marginTop: '20px' }}>
                  No levels in this mode yet.
                </div>
              ) : (
                visibleLevels.map(level => (
                  <div key={level.id}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: '6px', marginBottom: '8px' }}>
                      <span style={{ fontSize: '0.7rem', color: 'var(--text-secondary)', fontWeight: 700, textTransform: 'uppercase', letterSpacing: '0.05em' }}>
                        {level.title}
                      </span>
                      {level.simplified && (
                        <span style={{ fontSize: '0.65rem', background: 'rgba(234,179,8,0.15)', color: '#eab308', borderRadius: '4px', padding: '1px 5px' }}>
                          simplified
                        </span>
                      )}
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
                              background: isActive ? MODE_META[globalMode].color : '#171d2b',
                              color: isActive ? 'white' : 'var(--text-primary)',
                              border: isActive ? `1px solid ${MODE_META[globalMode].color}` : '1px solid rgba(148,163,184,0.16)',
                              transition: 'all 0.15s ease',
                            }}
                          >
                            <div style={{ fontWeight: 600, fontSize: '0.85rem' }}>{mission.title}</div>
                            {mission.learningGoal && (
                              <div style={{ fontSize: '0.73rem', opacity: isActive ? 0.85 : 0.55, marginTop: '3px', lineHeight: 1.3 }}>
                                {mission.learningGoal.slice(0, 80)}{mission.learningGoal.length > 80 ? '…' : ''}
                              </div>
                            )}
                            <div style={{ display: 'flex', gap: '8px', marginTop: '4px', fontSize: '0.65rem', opacity: 0.6 }}>
                              {mission.progressionMode === 'wait' && <span>⏸ Wait-mode</span>}
                              {mission.bpm && <span>♩ {mission.bpm.toFixed(0)} BPM</span>}
                              {mission.xpReward && <span>⭐ {mission.xpReward} XP</span>}
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                ))
              )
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
                          background: isActive ? '#2563eb' : '#171d2b',
                          color: isActive ? 'white' : 'var(--text-primary)',
                          border: isActive ? '1px solid #60a5fa' : '1px solid rgba(148,163,184,0.16)',
                          marginBottom: '6px',
                        }}
                      >
                        <div style={{ fontWeight: 600, fontSize: '0.85rem' }}>{mission.title}</div>
                        <div style={{ fontSize: '0.73rem', opacity: 0.6, marginTop: '3px' }}>{mission.learningGoal}</div>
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
                background: '#171d2b',
                border: '1px solid rgba(148,163,184,0.16)',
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
      <div style={{ flex: 1, overflowY: 'auto', position: 'relative' }}>
        {/* Toggle sidebar button */}
        <button
          onClick={() => setSidebarOpen(o => !o)}
          style={{
            position: 'absolute',
            top: '12px',
            left: '12px',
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
