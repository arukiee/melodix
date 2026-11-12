import { useState, useEffect, useRef } from 'react';
import { ArrowLeft, Clock, Music, Loader2 } from 'lucide-react';
import { useNavigate, useLocation } from 'react-router-dom';
import { Button } from '../components/Button';
import { apiClient } from '../api/client';
import { deleteAudioAsset, getAudioAssetStream, getAudioAssets, type AudioAsset } from '../api/audio';
import { UniversalSearch } from '../components/Library/UniversalSearch';
import styles from './Library.module.css';

interface SongItem {
  id: string;
  title: string;
  composer?: string;
  artist?: string;
  genre?: string;
  difficulty?: string;
  bpm?: number;
  duration?: number; // in seconds
  file_url?: string;
  thumbnail_url?: string;
}

interface LibraryProps {
  title?: string;
  isPracticeView?: boolean;
}

export function Library({ title = 'Library', isPracticeView }: LibraryProps = {}) {
  const navigate = useNavigate();
  const location = useLocation();
  const isPractice = isPracticeView ?? location.pathname.startsWith('/practice');
  const pageTitle = isPractice ? (title === 'Library' ? 'Practice' : title) : title;
  const [filter, setFilter] = useState('All');
  const [searchQuery] = useState('');
  const [songs, setSongs] = useState<SongItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [songError, setSongError] = useState<string | null>(null);
  const [audioAssets, setAudioAssets] = useState<AudioAsset[]>([]);
  const [audioLoading, setAudioLoading] = useState(true);
  const [audioError, setAudioError] = useState<string | null>(null);
  const [audioUrls, setAudioUrls] = useState<Record<string, string>>({});
  const audioUrlsRef = useRef<Record<string, string>>({});

  const fetchSongs = async (query = '', difficultyFilter = 'All') => {
    setIsLoading(true);
    setSongError(null);
    try {
      const params: Record<string, string> = {};
      if (query.trim()) params.q = query.trim();
      if (difficultyFilter !== 'All' && difficultyFilter !== 'My Uploads' && difficultyFilter !== 'Favorites') {
        params.difficulty = difficultyFilter;
      }
      const { data } = await apiClient.get('/songs', { params });
      setSongs(data);
    } catch (err) {
      console.error('Failed to fetch songs:', err);
      setSongError('Songs could not be loaded. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchSongs('', filter);
  }, [filter]);

  useEffect(() => {
    const fetchAudioAssets = async () => {
      setAudioLoading(true);
      setAudioError(null);
      try {
        setAudioAssets(await getAudioAssets());
      } catch (err) {
        setAudioError(err instanceof Error ? err.message : 'Unable to load uploaded audio.');
      } finally {
        setAudioLoading(false);
      }
    };
    void fetchAudioAssets();
    return () => {
      Object.values(audioUrlsRef.current).forEach(url => URL.revokeObjectURL(url));
    };
  }, []);

  const loadAudio = async (assetId: string) => {
    if (audioUrls[assetId]) return;
    try {
      const url = URL.createObjectURL(await getAudioAssetStream(assetId));
      audioUrlsRef.current[assetId] = url;
      setAudioUrls(previous => ({ ...previous, [assetId]: url }));
    } catch (err) {
      setAudioError(err instanceof Error ? err.message : 'Unable to play uploaded audio.');
    }
  };

  const handleDeleteAudio = async (assetId: string) => {
    if (!window.confirm('Delete this uploaded audio?')) return;
    try {
      await deleteAudioAsset(assetId);
      const url = audioUrlsRef.current[assetId];
      if (url) {
        URL.revokeObjectURL(url);
        delete audioUrlsRef.current[assetId];
      }
      setAudioUrls(previous => {
        const next = { ...previous };
        delete next[assetId];
        return next;
      });
      setAudioAssets(previous => previous.filter(asset => asset.id !== assetId));
    } catch (err) {
      setAudioError(err instanceof Error ? err.message : 'Unable to delete uploaded audio.');
    }
  };

  const formatDuration = (seconds?: number) => {
    if (!seconds) return '3 min';
    const mins = Math.floor(seconds / 60);
    return `${mins} min`;
  };

  return (
    <div className={styles.library}>
      <header className={styles.header}>
        <div style={{ display: 'flex', alignItems: 'center', gap: '16px', marginBottom: '24px' }}>
          <button onClick={() => navigate('/dashboard')} style={{ background: 'none', border: 'none', color: 'var(--text-secondary)', cursor: 'pointer', display: 'flex' }}>
            <ArrowLeft size={24} />
          </button>
          <h1 className={styles.title} style={{ marginBottom: 0 }}>{pageTitle}</h1>
        </div>
        <div className={styles.actionBar}>
          <div className={styles.searchWrapper} style={{ width: '100%', maxWidth: '600px', margin: '0 auto' }}>
            <UniversalSearch />
          </div>
          <div className={styles.filters}>
            {['All', 'Beginner', 'Intermediate', 'Advanced'].map((diff) => (
              <Button 
                key={diff}
                variant={filter === diff ? 'secondary' : 'ghost'} 
                onClick={() => setFilter(diff)} 
                style={{ padding: '8px 16px', fontSize: '14px' }}
              >
                {diff}
              </Button>
            ))}
          </div>
        </div>
      </header>

      <section style={{ marginBottom: '32px' }}>
        <h2 className={styles.categoryTitle}>Uploaded audio</h2>
        {audioLoading ? (
          <div style={{ color: 'var(--text-secondary)', padding: '20px 0' }}>Loading uploaded audio...</div>
        ) : audioError ? (
          <div style={{ color: '#ef4444', padding: '20px 0' }}>{audioError}</div>
        ) : audioAssets.length === 0 ? (
          <div style={{ color: 'var(--text-secondary)', padding: '20px 0' }}>No uploaded audio yet.</div>
        ) : (
          <div style={{ display: 'grid', gap: '12px' }}>
            {audioAssets.map(asset => (
              <div key={asset.id} style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', gap: '16px', padding: '14px 16px', background: 'var(--bg-card)', border: '1px solid var(--border-color)', borderRadius: '10px' }}>
                <div style={{ minWidth: 0 }}>
                  <strong style={{ display: 'block', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>{asset.original_filename}</strong>
                  <span style={{ color: 'var(--text-secondary)', fontSize: '0.8rem' }}>{asset.format.toUpperCase()} · {Math.round(asset.file_size_bytes / 1024)} KB</span>
                </div>
                <div style={{ display: 'flex', alignItems: 'center', gap: '10px', flexShrink: 0 }}>
                  {audioUrls[asset.id] ? (
                    <audio controls preload="metadata" src={audioUrls[asset.id]} />
                  ) : (
                    <Button variant="secondary" onClick={() => void loadAudio(asset.id)}>Play</Button>
                  )}
                  <Button variant="ghost" onClick={() => void handleDeleteAudio(asset.id)}>Delete</Button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>

      {isLoading ? (
        <div style={{ textAlign: 'center', padding: '64px 0' }}>
          <Loader2 size={36} className="spin" color="var(--accent-primary)" />
          <p style={{ marginTop: '16px', color: 'var(--text-secondary)' }}>Loading catalog pieces...</p>
        </div>
      ) : songError ? (
        <div style={{ textAlign: 'center', padding: '64px 0', color: '#ef4444' }}>{songError}</div>
      ) : songs.length === 0 ? (
        <div style={{ textAlign: 'center', padding: '64px 0', color: 'var(--text-secondary)' }}>
          <Music size={48} color="var(--text-muted)" style={{ marginBottom: '16px' }} />
          <h3>{searchQuery ? 'No songs found' : 'Your library is empty'}</h3>
          <p>{searchQuery ? `No catalog pieces matched "${searchQuery}".` : 'Import your first song.'}</p>
        </div>
      ) : (
        <div className={styles.categorySection}>
          <h2 className={styles.categoryTitle}>{isPractice ? 'Songs to Practice' : 'Catalog Pieces'} ({songs.length})</h2>
          <div className={styles.grid}>
            {songs.map((song) => (
              <div 
                key={song.id} 
                className={styles.songCard} 
                onClick={() => navigate(isPractice ? `/studio/${song.id}` : `/song/${song.id}`)}
              >
                <div className={styles.cardHeader}>
                  <div>
                    <h3 className={styles.songTitle}>{song.title}</h3>
                    <p className={styles.composer}>{song.composer || song.artist || 'Classical'}</p>
                  </div>
                  <span className={styles.badge}>{song.difficulty || 'Beginner'}</span>
                </div>
                
                <div className={styles.cardMeta}>
                  <div className={styles.metaItem}>
                    <Clock size={14} />
                    <span>{formatDuration(song.duration)}</span>
                  </div>
                  <div className={styles.metaItem}>
                    <span className={styles.badge}>{song.genre || 'Piano'}</span>
                  </div>
                </div>

                <div className={styles.progressContainer}>
                  <div className={styles.progressBar}>
                    <div className={styles.progressFill} style={{ width: '0%' }} />
                  </div>
                  <div className={styles.progressLabel}>
                    <span>Start Practice</span>
                    <span>Ready</span>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
