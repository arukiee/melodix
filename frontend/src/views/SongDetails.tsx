import { useNavigate, useParams, Link } from 'react-router-dom';
import { arrangementLabels, type ArrangementStatus } from '../api/search';
import { ArrowLeft } from 'lucide-react';
import { useEffect, useState } from 'react';
import { motion } from 'framer-motion';
import { Button } from '../components/Button';
import { apiClient } from '../api/client';
import { songNotesApi } from '../api/songNotes';
import styles from './SongDetails.module.css';

interface SongDetailData {
  arrangement_status?: ArrangementStatus;
  id: string;
  title: string;
  composer?: string;
  artist?: string;
  duration?: number;
  bpm?: number;
  thumbnail_url?: string;
  learning_objectives?: string[];
  ai_coaching_focus?: Record<string, any>;
}

export function SongDetails() {
  const navigate = useNavigate();
  const { songId } = useParams();
  const [song, setSong] = useState<SongDetailData | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  // Only the owner of a converted song gets its notes back, which is what lets them edit it.
  const [editable, setEditable] = useState(false);

  useEffect(() => {
    let active = true;
    setEditable(false);
    if (songId) songNotesApi.get(songId).then(() => { if (active) setEditable(true); }).catch(() => undefined);
    return () => { active = false; };
  }, [songId]);

  useEffect(() => {
    const fetchSong = async () => {
      if (!songId) {
        setError('No song selected.');
        setIsLoading(false);
        return;
      }

      try {
        setIsLoading(true);
        const { data } = await apiClient.get(`/songs/${songId}`);
        setSong(data);
        setError(null);
      } catch (err: any) {
        console.error('Failed to load song details', err);
        setError('This song hasn’t been analyzed yet.');
      } finally {
        setIsLoading(false);
      }
    };

    fetchSong();
  }, [songId]);

  if (isLoading) {
    return (
      <motion.div className={styles.container} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4 }}>
        <div style={{ color: 'var(--text-secondary)', padding: '32px 0' }}>Loading song details...</div>
      </motion.div>
    );
  }

  if (error || !song) {
    return (
      <motion.div className={styles.container} initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4 }}>
        <Link to="/library" className={styles.backLink}>
          <ArrowLeft size={20} /> Back to Library
        </Link>
        <div style={{ padding: '24px', color: 'var(--text-secondary)', background: 'var(--bg-card)', borderRadius: '12px', border: '1px solid var(--border-color)' }}>
          {error || 'This song hasn’t been analyzed yet.'}
        </div>
      </motion.div>
    );
  }

  const songTitle = song.title;
  const composer = song.composer || song.artist || 'Unknown composer';
  const durationText = song.duration ? (song.duration < 60 ? `${song.duration} sec` : `${Math.floor(song.duration / 60)} min`) : null;
  const bpmText = song.bpm ? `${song.bpm} BPM` : null;
  const artworkUrl = song.thumbnail_url || 'https://images.unsplash.com/photo-1520523839897-bd0b52f945a0?q=80&w=300&auto=format&fit=crop';
  const skills = song.learning_objectives ?? [];

  const deleteSong = async () => {
    if (!songId || !window.confirm('Delete this song and its notes? Your practice history stays, but the song will be gone.')) return;
    try {
      await songNotesApi.remove(songId);
      navigate('/library');
    } catch {
      setError('Could not delete the song. Try again.');
    }
  };

  const handleStartPractice = () => {
    if (!songId) return;
    navigate(`/studio/${songId}`);
  };

  return (
    <motion.div 
      className={styles.container}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
    >
      <Link to="/library" className={styles.backLink}>
        <ArrowLeft size={20} /> Back to Library
      </Link>

      <div className={styles.hero}>
        <img src={artworkUrl} alt={songTitle} className={styles.artwork} />
        
        <div className={styles.info}>
          <h1 className={styles.title}>{songTitle}</h1>
          <p className={styles.composer}>{composer}</p>
          {song.arrangement_status && <p>{arrangementLabels[song.arrangement_status]}</p>}
          
          <div className={styles.actions}>
            <Button 
              variant="primary" 
              onClick={song.arrangement_status === 'unavailable' ? () => navigate('/upload') : handleStartPractice}
            >
              {song.arrangement_status === 'unavailable' ? 'Upload MIDI' : song.arrangement_status === 'unverified' ? 'Review notes' : 'Start learning'}
            </Button>
            {editable && <Button variant="secondary" onClick={() => navigate(`/song/${songId}/edit`)}>Edit notes</Button>}
            {editable && <Button variant="ghost" onClick={() => void deleteSong()}>Delete song</Button>}
          </div>

          <div className={styles.metadataGrid}>
            {durationText && <div className={styles.metaItem}>
              <span className={styles.metaLabel}>Length</span>
              <span className={styles.metaValue}>{durationText}</span>
            </div>}
            {bpmText && <div className={styles.metaItem}>
              <span className={styles.metaLabel}>Tempo</span>
              <span className={styles.metaValue}>{bpmText}</span>
            </div>}
          </div>
        </div>
      </div>

      {skills.length > 0 && <div className={styles.skillsSection}>
        <h3 className={styles.skillsTitle}>Skills Required</h3>
        <div className={styles.skillsList}>
          {skills.map(skill => (
            <div key={skill} className={styles.skillBadge}>{skill}</div>
          ))}
        </div>
      </div>}
    </motion.div>
  );
}
