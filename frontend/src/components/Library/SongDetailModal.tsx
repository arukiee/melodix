import React, { useState } from 'react';
import { X, Play, Loader, Music, AlertCircle } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { searchApi, type SearchResult } from '../../api/search';

interface Props {
  song: SearchResult;
  onClose: () => void;
}

export const SongDetailModal: React.FC<Props> = ({ song, onClose }) => {
  const [importing, setImporting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const navigate = useNavigate();

  const handleImport = async () => {
    setImporting(true);
    setError(null);
    try {
      const res = await searchApi.selectTrack(song);
      if (!res.success || !res.song_id) {
        throw new Error(res.message || "Failed to select song");
      }
      
      const songId = res.song_id;

      if (res.processing_job_id) {
        navigate(`/processing/${res.processing_job_id}`);
      } else {
        navigate(`/song/${songId}`);
      }
      onClose();
    } catch (err: any) {
      setError(err.response?.data?.detail || err.message || "Failed to process song");
    } finally {
      setImporting(false);
    }
  };

  return (
    <div style={{
      position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
      backgroundColor: 'rgba(0,0,0,0.6)', backdropFilter: 'blur(4px)',
      display: 'flex', alignItems: 'center', justifyContent: 'center',
      zIndex: 1000, padding: '20px'
    }}>
      <div style={{
        background: 'var(--bg-card)',
        borderRadius: '12px',
        width: '100%',
        maxWidth: '460px',
        boxShadow: 'var(--shadow-premium)',
        display: 'flex',
        flexDirection: 'column',
        overflow: 'hidden',
        border: '1px solid var(--border-color)'
      }}>
        {/* Header */}
        <div style={{ padding: '16px 20px', borderBottom: '1px solid var(--border-color)', display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
          <h2 style={{ margin: 0, fontSize: '1.2rem', fontWeight: 600 }}>Choose a song</h2>
          <button onClick={onClose} style={{ background: 'none', border: 'none', cursor: 'pointer', color: 'var(--text-secondary)' }}>
            <X size={20} />
          </button>
        </div>

        <div style={{ padding: '24px' }}>
          {/* Track Info */}
          <div style={{ display: 'flex', alignItems: 'flex-start', gap: '16px', marginBottom: '24px' }}>
            {song.thumbnailUrl ? (
              <img src={song.thumbnailUrl} alt={song.title} style={{ width: '80px', height: '80px', objectFit: 'cover', borderRadius: '8px' }} />
            ) : (
              <div style={{ width: '80px', height: '80px', background: 'var(--bg-elevated)', borderRadius: '8px', display: 'flex', alignItems: 'center', justifyContent: 'center' }}>
                <Music size={32} color="var(--text-secondary)" />
              </div>
            )}
            <div style={{ flex: 1, overflow: 'hidden' }}>
              <h3 style={{ margin: '0 0 4px 0', fontSize: '1.25rem', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }} title={song.title}>
                {song.title}
              </h3>
              <p style={{ margin: '0 0 8px 0', color: 'var(--text-secondary)', fontSize: '1rem', whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                {song.artist}
              </p>
              <div style={{ display: 'flex', gap: '8px', fontSize: '0.85rem', color: 'var(--text-muted)' }}>
                {song.duration ? <span>{`${Math.floor(song.duration / 60)}:${(song.duration % 60).toString().padStart(2, '0')}`}</span> : null}
                {song.album && (
                  <>
                    <span>•</span>
                    <span>{song.album}</span>
                  </>
                )}
              </div>
            </div>
          </div>

          {/* Error Banner */}
          {error && (
            <div role="alert" style={{ padding: '16px', background: 'rgba(239, 68, 68, 0.1)', border: '1px solid rgba(239, 68, 68, 0.3)', color: '#ef4444', borderRadius: '8px', marginBottom: '20px', display: 'flex', alignItems: 'flex-start', gap: '8px', lineHeight: 1.4 }}>
              <AlertCircle size={18} style={{ flexShrink: 0, marginTop: '2px' }} />
              <span style={{ fontSize: '0.9rem' }}>{error}</span>
            </div>
          )}

          <button
            onClick={handleImport}
            disabled={importing}
            style={{
                width: '100%',
                padding: '14px',
                background: 'var(--accent-primary)',
                color: 'var(--text-on-accent)',
                border: 'none',
                borderRadius: '8px',
                fontSize: '1rem',
                fontWeight: '600',
                cursor: importing ? 'not-allowed' : 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '8px',
                transition: 'opacity 0.2s ease',
                opacity: importing ? 0.7 : 1
            }}
          >
            {importing ? <Loader size={20} className="spin" /> : <Play size={20} />}
            {importing ? 'Turning the song into piano notes (can take a minute or two)...' : 'Use this song'}
          </button>
        </div>
      </div>
    </div>
  );
};
