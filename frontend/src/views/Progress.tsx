import { useState, useEffect, useRef } from 'react';
import { useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import { Play, Trophy, CheckCircle2, Music, Flame, Award, ChevronRight, Loader2, Volume2, VolumeX } from 'lucide-react';
import { Button } from '../components/Button';
import { PracticeAnalytics } from '../components/Learn/PracticeAnalytics';
import { xpService } from '../services/xpService';
import type { StudentStats, SongProgress } from '../types/progress';
import { MASTERY_CONFIG } from '../types/progress';
import { courseApi, type CoursePath, type ProgressMistakes } from '../api/course';
import styles from './Progress.module.css';

const PHASE_LABELS: Record<number, { title: string; color: string }> = {
  1: { title: 'Phase 1', color: '#22c55e' },
  2: { title: 'Phase 2', color: '#3b82f6' },
  3: { title: 'Phase 3', color: '#a855f7' },
};

export function Progress() {
  const navigate = useNavigate();
  const [stats, setStats] = useState<StudentStats | null>(null);
  const [songProgressList, setSongProgressList] = useState<SongProgress[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [playingSongId, setPlayingSongId] = useState<string | null>(null);
  const [mistakes, setMistakes] = useState<ProgressMistakes | null>(null);
  const [course, setCourse] = useState<CoursePath | null>(null);
  const [adaptiveError, setAdaptiveError] = useState('');
  const [startingAdaptive, setStartingAdaptive] = useState(false);
  const [loadAttempt, setLoadAttempt] = useState(0);
  const previewTimersRef = useRef<number[]>([]);

  const stopPreview = () => {
    previewTimersRef.current.forEach(clearTimeout);
    previewTimersRef.current = [];
    setPlayingSongId(null);
  };

  const handleListenSong = async (songId: string) => {
    if (playingSongId === songId) {
      stopPreview();
      return;
    }
    stopPreview();
    setPlayingSongId(songId);

    try {
      const { practiceApi } = await import('../api/practice');
      const { audioEngine } = await import('../services/audioEngine');
      if (!audioEngine.isInitialized()) await audioEngine.init();

      const curr = await practiceApi.getSongPractice(songId);
      const mission = curr.levels?.[0]?.missions?.[0] || curr.phases?.[0]?.missions?.[0];
      const events = mission?.expectedEvents || [];

      if (events.length === 0) {
        stopPreview();
        return;
      }

      events.forEach((ev, i) => {
        const delay = (ev.relative_time || i * 0.5) * 1000;
        const tid = window.setTimeout(() => {
          audioEngine.playNote(ev.note, 1, Math.max(0.3, ev.duration || 0.4));
          if (i === events.length - 1) {
            stopPreview();
          }
        }, delay);
        previewTimersRef.current.push(tid);
      });
    } catch (err) {
      console.error('Failed to preview song:', err);
      stopPreview();
    }
  };

  useEffect(() => () => stopPreview(), []);

  useEffect(() => { courseApi.getProgressMistakes().then(setMistakes).catch(() => undefined); }, []);
  useEffect(() => { courseApi.getPath().then(setCourse).catch(() => undefined); }, []);

  const startAdaptive = async () => {
    setStartingAdaptive(true); setAdaptiveError('');
    try {
      const plan = await courseApi.startAdaptivePractice();
      if (plan.preview_href) return navigate(plan.preview_href);
      navigate('/adaptive-practice', { state: { plan } });
    } catch (error) {
      const detail = (error as { response?: { data?: { detail?: string } } }).response?.data?.detail;
      const status = (error as { response?: { status?: number } }).response?.status;
      setAdaptiveError(status === 422
        ? 'Complete a few more lessons so we can choose notes to review and notes you already know.'
        : detail || 'Adaptive practice could not be started.');
    } finally { setStartingAdaptive(false); }
  };

  useEffect(() => {
    let isMounted = true;
    async function loadData() {
      setIsLoading(true);
      setLoadError(null);
      try {
        const [fetchedStats, fetchedProgress] = await Promise.all([
          xpService.fetchStats(),
          xpService.fetchProgress(),
        ]);
        if (isMounted) {
          setStats(fetchedStats);
          setSongProgressList(fetchedProgress);
        }
      } catch (err) {
        console.error('Failed to load progress data:', err);
        if (isMounted) setLoadError('Progress could not be loaded. Please try again.');
      } finally {
        if (isMounted) setIsLoading(false);
      }
    }
    loadData();
    return () => { isMounted = false; };
  }, [loadAttempt]);

  if (loadError) return <div role="alert" style={{ color: '#ef4444' }}>
    <p>{loadError}</p>
    <Button variant="secondary" onClick={() => setLoadAttempt(attempt => attempt + 1)}>Try again</Button>
  </div>;
  if (!stats) return <p style={{ color: 'var(--text-secondary)' }}>Loading progress...</p>;

  const level = stats.level;
  const levelTitle = stats.levelTitle;
  const totalXP = stats.totalXp;
  const streak = stats.streak;
  const thresholds = [0, 200, 500, 1000, 2000, 3500, 5000, Infinity];
  const levelXP = totalXP - thresholds[level - 1];
  const levelNeeded = thresholds[level] - thresholds[level - 1];

  return (
    <motion.div
      className={styles.container}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
    >
      <header className={styles.header} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-end', flexWrap: 'wrap', gap: '16px', marginBottom: '32px' }}>
        <div>
          <h1 className={styles.title}>Your progress</h1>
        </div>

        {/* Hero Level & Stats Pill */}
        <div style={{
          display: 'flex',
          alignItems: 'center',
          gap: '16px',
          padding: '12px 20px',
          background: 'var(--bg-card)',
          border: '1px solid var(--border-color)',
          borderRadius: '16px',
          flexWrap: 'wrap',
        }}>
          <div>
            <div style={{ fontSize: '0.7rem', fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>Your Level</div>
            <div style={{ fontSize: '1.1rem', fontWeight: 800 }}>Level {level} — {levelTitle}</div>
          </div>
          <div style={{ height: '36px', width: '1px', background: 'var(--border-color)' }} />
          <div>
            <div style={{ fontSize: '0.7rem', fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>Total XP</div>
            <div style={{ fontSize: '1.1rem', fontWeight: 800, color: '#f59e0b' }}>{totalXP.toLocaleString()}</div>
          </div>
          <div style={{ height: '36px', width: '1px', background: 'var(--border-color)' }} />
          <div>
            <div style={{ fontSize: '0.7rem', fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>Streak</div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '1.1rem', fontWeight: 800, color: '#ef4444' }}><Flame size={18} /> {streak} day{streak === 1 ? '' : 's'}</div>
          </div>
          <div style={{ height: '36px', width: '1px', background: 'var(--border-color)' }} />
          <div>
            <div style={{ fontSize: '0.7rem', fontWeight: 700, color: 'var(--text-muted)', textTransform: 'uppercase', letterSpacing: '0.06em' }}>Mastered</div>
            <div style={{ display: 'flex', alignItems: 'center', gap: 6, fontSize: '1.1rem', fontWeight: 800, color: '#10b981' }}><Trophy size={18} /> {stats?.songsMastered ?? 0} songs</div>
          </div>
        </div>
      </header>

      <section aria-label="Course progress" style={{ padding: 20, marginBottom: 28, borderRadius: 14, background: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
        <h2 style={{ margin: '0 0 12px' }}>Course</h2>
        {!course ? <p role="status" style={{ color: 'var(--text-secondary)' }}>Loading your course…</p> : <ul style={{ listStyle: 'none', padding: 0, margin: 0, display: 'grid', gap: 8 }}>
          {course.modules.flatMap(module => module.units).map(unit => {
            const states = unit.lessons.map(lesson => lesson.state);
            const status = states.every(state => state === 'passed' || state === 'completed') ? 'Passed'
              : states.some(state => state === 'passed' || state === 'completed') ? 'In Progress'
              : states.includes('available') || states.includes('current') ? 'Available' : 'Locked';
            const stars = unit.lessons.reduce((sum, lesson) => sum + (lesson.stars ?? 0), 0);
            return <li key={unit.id} style={{ display: 'flex', gap: 12, flexWrap: 'wrap', alignItems: 'center' }}>
              <strong style={{ flex: 1 }}>{unit.title}</strong>
              {course.preview ? <span>Preview</span> : <>
                <span>{status}</span>
                <span>{unit.passed_count}/{unit.lessons.length} lessons passed</span>
              </>}
              {stars > 0 && <span aria-label={`${stars} stars`}>{'★'.repeat(stars)}</span>}
            </li>;
          })}
        </ul>}
        {course && <p style={{ marginTop: 12 }}><Button variant="primary" onClick={() => navigate(course.continue_target.href)}>{course.continue_target.label}</Button></p>}
      </section>

      {/* Level progress bar */}
      <div style={{ marginBottom: '32px', padding: '16px 20px', background: 'var(--bg-card)', border: '1px solid var(--border-color)', borderRadius: '16px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', marginBottom: '10px', fontSize: '0.82rem' }}>
          <span style={{ color: 'var(--text-secondary)' }}>Progress to Level {level + 1}</span>
          <span style={{ color: 'var(--text-muted)' }}>{levelXP} / {levelNeeded} XP</span>
        </div>
        <div style={{ height: '8px', background: 'var(--bg-elevated)', borderRadius: '4px', overflow: 'hidden' }}>
          <div style={{
            height: '100%',
            width: `${Math.min(100, Math.round((levelXP / levelNeeded) * 100))}%`,
            background: 'linear-gradient(90deg, #8b5cf6, #3b82f6)',
            borderRadius: '4px',
            transition: 'width 0.6s ease',
          }} />
        </div>
      </div>

      {/* 3-Phase Mastery Section */}
      <section style={{ marginBottom: '48px' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px' }}>
          <div>
            <h2 style={{ fontSize: '1.3rem', fontWeight: 700, display: 'flex', alignItems: 'center', gap: '8px' }}>
              <Trophy size={22} color="#f59e0b" /> Songs
            </h2>
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.88rem', marginTop: '4px' }}>
              A song stage counts as mastered after {MASTERY_CONFIG.minSessions} practice sessions averaging {MASTERY_CONFIG.accuracyThreshold}% accuracy or better.
            </p>
          </div>
        </div>

        {isLoading ? (
          <div style={{ textAlign: 'center', padding: '40px 0' }}>
            <Loader2 size={32} className="spin" color="var(--accent-primary)" style={{ margin: '0 auto 12px' }} />
            <p style={{ color: 'var(--text-secondary)' }}>Loading song mastery records...</p>
          </div>
        ) : songProgressList.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '48px 24px', background: 'var(--bg-card)', border: '1px solid var(--border-color)', borderRadius: '16px' }}>
            <Music size={40} color="var(--text-muted)" style={{ margin: '0 auto 12px' }} />
            <h3 style={{ fontSize: '1.1rem', marginBottom: '6px' }}>No songs practiced yet</h3>
            <p style={{ color: 'var(--text-secondary)', fontSize: '0.9rem', marginBottom: '20px' }}>
              Choose a song to start Phase 1 (melody), unlock Phase 2 (chords), and master Phase 3 (two hands).
            </p>
            <Button variant="primary" onClick={() => navigate('/library')} style={{ display: 'inline-flex', alignItems: 'center', gap: '8px' }}>
              <Play size={16} /> Browse Song Library
            </Button>
          </div>
        ) : (
          <div style={{ display: 'grid', gap: '20px' }}>
            {songProgressList.map(song => (
              <div
                key={song.songId}
                style={{
                  background: 'var(--bg-card)',
                  border: song.mastered ? '1px solid #10b981' : '1px solid var(--border-color)',
                  borderRadius: '16px',
                  padding: '24px',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '20px',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
                  <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                    <div style={{
                      width: '42px',
                      height: '42px',
                      borderRadius: '12px',
                      background: song.mastered ? 'rgba(16, 185, 129, 0.15)' : 'var(--bg-elevated)',
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                    }}>
                      {song.mastered ? <Trophy size={22} color="#10b981" /> : <Music size={22} color="var(--accent-primary)" />}
                    </div>
                    <div>
                      <h3 style={{ fontSize: '1.15rem', fontWeight: 700, margin: 0 }}>{song.songTitle}</h3>
                      <span style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>
                        {song.lastPlayedAt ? `Last practiced: ${new Date(song.lastPlayedAt).toLocaleDateString()}` : 'In progress'}
                      </span>
                    </div>
                  </div>

                  <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
                    {song.mastered ? (
                      <span style={{
                        padding: '4px 12px',
                        borderRadius: '20px',
                        background: 'rgba(16, 185, 129, 0.12)',
                        color: '#10b981',
                        fontSize: '0.82rem',
                        fontWeight: 700,
                        display: 'inline-flex',
                        alignItems: 'center',
                        gap: '6px',
                      }}>
                        <CheckCircle2 size={16} /> Song Mastered
                      </span>
                    ) : (
                      <span style={{
                        padding: '4px 12px',
                        borderRadius: '20px',
                        background: 'var(--bg-elevated)',
                        color: 'var(--text-secondary)',
                        fontSize: '0.82rem',
                        fontWeight: 600,
                      }}>
                        In Training
                      </span>
                    )}

                    <Button
                      variant="ghost"
                      onClick={() => void handleListenSong(song.songId)}
                      style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', fontSize: '0.85rem' }}
                      title="Listen to the notes before practicing"
                    >
                      {playingSongId === song.songId ? (
                        <>
                          <VolumeX size={16} color="var(--accent-primary)" /> Stop
                        </>
                      ) : (
                        <>
                          <Volume2 size={16} /> Listen
                        </>
                      )}
                    </Button>

                    <Button
                      variant="secondary"
                      onClick={() => navigate(`/studio/${song.songId}`)}
                      style={{ display: 'inline-flex', alignItems: 'center', gap: '6px', fontSize: '0.85rem' }}
                    >
                      Practice <ChevronRight size={16} />
                    </Button>
                  </div>
                </div>

                {/* 3-Phase Cards Grid */}
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: '16px' }}>
                  {[1, 2, 3].map(phaseNum => {
                    const phaseData = song.phases.find(p => p.phase === phaseNum) || {
                      phase: phaseNum as 1 | 2 | 3,
                      accuracy: 0,
                      mastered: false,
                      sessionCount: 0,
                    };
                    const meta = PHASE_LABELS[phaseNum];
                    return (
                      <div
                        key={phaseNum}
                        style={{
                          background: 'var(--bg-elevated)',
                          border: phaseData.mastered ? '1px solid rgba(16, 185, 129, 0.4)' : '1px solid var(--border-color)',
                          borderRadius: '12px',
                          padding: '16px',
                          display: 'flex',
                          flexDirection: 'column',
                          gap: '10px',
                        }}
                      >
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start' }}>
                          <div>
                            <span style={{ fontSize: '0.72rem', fontWeight: 800, color: meta.color, textTransform: 'uppercase', letterSpacing: '0.04em' }}>
                              {meta.title}
                            </span>
                          </div>
                          {phaseData.mastered && (
                            <span title="Phase Mastered" style={{ color: '#10b981', display: 'flex', alignItems: 'center' }}>
                              <CheckCircle2 size={18} />
                            </span>
                          )}
                        </div>

                        <div>
                          <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.8rem', marginBottom: '6px' }}>
                            <span style={{ color: 'var(--text-secondary)' }}>Rolling Accuracy</span>
                            <span style={{ fontWeight: 700, color: phaseData.accuracy >= MASTERY_CONFIG.accuracyThreshold ? '#10b981' : 'var(--text-primary)' }}>
                              {Math.round(phaseData.accuracy)}%
                            </span>
                          </div>
                          <div style={{ height: '6px', background: 'var(--bg-card)', borderRadius: '3px', overflow: 'hidden' }}>
                            <div style={{
                              height: '100%',
                              width: `${Math.min(100, Math.round(phaseData.accuracy))}%`,
                              background: phaseData.mastered ? '#10b981' : meta.color,
                              borderRadius: '3px',
                            }} />
                          </div>
                        </div>

                        <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '0.75rem', color: 'var(--text-muted)', marginTop: 'auto' }}>
                          <span>{phaseData.sessionCount} sessions</span>
                          <span>{phaseData.mastered ? 'Mastered' : phaseData.sessionCount >= MASTERY_CONFIG.minSessions ? 'Improving' : `${MASTERY_CONFIG.minSessions - phaseData.sessionCount} left to qualify`}</span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      <section style={{ padding: 20, marginBottom: 28, borderRadius: 14, background: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 16, flexWrap: 'wrap' }}>
          <h2 style={{ margin: '0 0 8px' }}>Mistakes from lessons and songs</h2>
          <Button variant="primary" disabled={startingAdaptive} onClick={() => void startAdaptive()}>{course?.preview ? 'Review Unit 1 preview' : startingAdaptive ? 'Building practice...' : 'Practice your weak notes'}</Button>
        </div>
        {adaptiveError && <p role="status" style={{ color: 'var(--text-secondary)' }}>{adaptiveError}</p>}
        {!mistakes || (!mistakes.notes.length && !mistakes.recent_sessions.length) ? <p style={{ color: 'var(--text-secondary)' }}>Finish a few lessons to see note patterns and targeted practice here.</p> : <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 18, marginTop: 18 }}>
          <div><strong>Weakest notes</strong>{mistakes.weakest_notes.length ? mistakes.weakest_notes.slice(0, 5).map(item => <p key={item.note} style={{ margin: '8px 0', color: 'var(--text-secondary)' }}>{item.note} · {Math.round(item.strength * 100)}% strength · {Math.round(item.accuracy * 100)}% recent accuracy ({item.attempts} answers)</p>) : <p style={{ color: 'var(--text-secondary)' }}>No notes are due for review.</p>}</div>
          <div><strong>Common confusions</strong>{mistakes.confusions.length ? mistakes.confusions.slice(0, 5).map(item => <p key={`${item.target}-${item.played}`} style={{ margin: '8px 0', color: 'var(--text-secondary)' }}>Target {item.target}, played {item.played} · {item.count}×</p>) : <p style={{ color: 'var(--text-secondary)' }}>Confusions appear as you practice.</p>}</div>
          <div><strong>Recent session trend</strong>{mistakes.recent_sessions.length ? mistakes.recent_sessions.map((item, index) => <p key={item.session_id} style={{ margin: '8px 0', color: 'var(--text-secondary)' }}>Session {index + 1} · {Math.round(item.accuracy * 100)}% ({item.attempts} notes)</p>) : <p style={{ color: 'var(--text-secondary)' }}>Session trends appear after note practice.</p>}</div>
        </div>}
      </section>

      {/* Analytics breakdown */}
      <PracticeAnalytics />

      {stats.totalSessions === 0 && (
        <div style={{ textAlign: 'center', marginTop: '32px' }}>
          <Button variant="primary" onClick={() => navigate('/course')} style={{ display: 'inline-flex', alignItems: 'center', gap: '8px' }}>
            <Play size={16} /> Start Piano Journey
          </Button>
        </div>
      )}
    </motion.div>
  );
}
