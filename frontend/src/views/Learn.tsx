import { useState } from 'react';
import { TrendingUp, Compass, Upload, Play, Loader2, AlertCircle } from 'lucide-react';
import { motion } from 'framer-motion';
import { useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { LearnModeWorkspace } from '../components/Studio/LearnModeWorkspace';
import { PracticeAnalytics } from '../components/Learn/PracticeAnalytics';
import ImportSong from '../components/Learn/ImportSong';
import type { PracticeMission } from '../api/practice';
import { getPipelineStatus, getSongById, getUserPipelineJobs, type ProcessingJobStatus } from '../api/audio';
import styles from './Learn.module.css';

export function Learn() {
  const navigate = useNavigate();
  const [activeTab, setActiveTab] = useState<'journey' | 'analytics' | 'import'>('journey');
  const [currentMission, setCurrentMission] = useState<PracticeMission | null>(null);
  const [latestJob, setLatestJob] = useState<ProcessingJobStatus | null>(null);
  const [latestSongTitle, setLatestSongTitle] = useState('Your analyzed song');

  useEffect(() => {
    const loadLatestJob = async () => {
      try {
        const jobs = await getUserPipelineJobs();
        if (!jobs.length) return;
        const status = await getPipelineStatus(jobs[0].id);
        setLatestJob(status);
        if (status.song_id) {
          const song = await getSongById(status.song_id);
          setLatestSongTitle(song.title);
        }
      } catch (error) {
        console.error('Failed to load latest analyzed song:', error);
      }
    };
    loadLatestJob();
  }, []);

  const openLatestJob = () => {
    if (!latestJob) return;
    const status = latestJob.status.toLowerCase();
    navigate(status === 'completed' ? `/studio/${latestJob.id}` : `/processing/${latestJob.id}`);
  };

  const handleCompleteMission = () => {
    setCurrentMission(null);
  };

  const tabBtnStyle = (active: boolean) => ({
    display: 'flex',
    alignItems: 'center',
    gap: '6px',
    padding: '8px 16px',
    fontSize: '0.85rem',
    fontWeight: 600,
    backgroundColor: active ? 'var(--accent-primary)' : 'transparent',
    color: active ? 'var(--bg-primary)' : 'var(--text-secondary)',
    border: 'none',
    borderRadius: '6px',
    cursor: 'pointer',
    transition: 'all 0.2s ease',
  } as React.CSSProperties);

  return (
    <motion.div
      className={styles.learn}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
    >
      {/* Show the modern keyboard workspace when a mission is active */}
      {currentMission ? (
        <LearnModeWorkspace
          mission={currentMission}
          lyricAlignment={null}
          onComplete={handleCompleteMission}
        />
      ) : (
        <>
          <header className={styles.header} style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px' }}>
            <div>
              <h1 className={styles.title}>
                {activeTab === 'journey' ? '🎹 Piano Journey'
                  : activeTab === 'analytics' ? '📊 Progress Analytics'
                  : '📥 Import Song'}
              </h1>
            </div>

            <div style={{ display: 'flex', gap: '8px', backgroundColor: 'var(--bg-card)', padding: '4px', borderRadius: '10px', border: '1px solid var(--border-color)' }}>
              <button onClick={() => setActiveTab('journey')} style={tabBtnStyle(activeTab === 'journey')}>
                <Compass size={16} /> Journey
              </button>
              <button onClick={() => setActiveTab('analytics')} style={tabBtnStyle(activeTab === 'analytics')}>
                <TrendingUp size={16} /> Analytics
              </button>
              <button onClick={() => setActiveTab('import')} style={tabBtnStyle(activeTab === 'import')}>
                <Upload size={16} /> Import
              </button>
            </div>
          </header>

          <div style={{ marginTop: '8px' }}>
            {activeTab === 'journey' && latestJob && (
              <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '16px', marginBottom: '24px', padding: '18px 20px', border: '1px solid var(--border-color)', borderRadius: '10px', background: 'var(--bg-card)' }}>
                <div>
                  <div style={{ fontSize: '0.78rem', color: 'var(--text-secondary)', marginBottom: '4px' }}>Latest song</div>
                  <strong>{latestSongTitle}</strong>
                  <div style={{ color: latestJob.status.toLowerCase() === 'failed' ? '#ef4444' : 'var(--text-secondary)', marginTop: '4px', fontSize: '0.85rem' }}>
                    {latestJob.status.toLowerCase() === 'completed' ? 'Lesson ready to practice' : latestJob.status.toLowerCase() === 'failed' ? 'Analysis failed' : `Analysis in progress: ${latestJob.progress_percent}%`}
                  </div>
                </div>
                {latestJob.status.toLowerCase() !== 'failed' && (
                  <button onClick={openLatestJob} style={{ display: 'flex', alignItems: 'center', gap: '7px', padding: '10px 15px', border: 'none', borderRadius: '7px', background: 'var(--accent-primary)', color: 'white', cursor: 'pointer', fontWeight: 600 }}>
                    {latestJob.status.toLowerCase() === 'completed' ? <Play size={16} /> : <Loader2 size={16} />}
                    {latestJob.status.toLowerCase() === 'completed' ? 'Start Practice' : 'View Progress'}
                  </button>
                )}
                {latestJob.status.toLowerCase() === 'failed' && <AlertCircle size={20} color="#ef4444" />}
              </div>
            )}
            {activeTab === 'journey' && (
              <section style={{ padding: 24, borderRadius: 12, background: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
                <h2>Course</h2>
                <button type="button" onClick={() => navigate('/course')}>Open course</button>
              </section>
            )}
            {activeTab === 'analytics' && (
              <PracticeAnalytics />
            )}
            {activeTab === 'import' && (
              <ImportSong onImportSuccess={(_title) => setActiveTab('journey')} />

            )}
          </div>
        </>
      )}
    </motion.div>
  );
}
