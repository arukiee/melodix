import React from 'react';
import { X, Play, Music } from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { arrangementLabels, type SearchResult } from '../../api/search';

interface Props {
  song: SearchResult;
  onClose: () => void;
}

export const SongDetailModal: React.FC<Props> = ({ song, onClose }) => {
  const navigate = useNavigate();

  const unavailable = song.provider !== 'Local Library' || song.arrangement_status === 'unavailable';
  const handleImport = () => {
    if (unavailable) {
      navigate('/upload');
      onClose();
      return;
    }
    navigate(`/song/${encodeURIComponent(song.id)}`);
    onClose();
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

          <p>{song.provider} · {arrangementLabels[song.arrangement_status ?? 'unavailable']}</p>
          {unavailable && <p>This listing has no checked piano score. Upload a recording you have permission to use for a melody preview, or a checked MIDI file for practice.</p>}
          <button
            onClick={handleImport}
            style={{
                width: '100%',
                padding: '14px',
                background: 'var(--accent-primary)',
                color: 'var(--text-on-accent)',
                border: 'none',
                borderRadius: '8px',
                fontSize: '1rem',
                fontWeight: '600',
                cursor: 'pointer',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                gap: '8px',
                transition: 'opacity 0.2s ease',

            }}
          >
            <Play size={20} />
            {unavailable ? 'Upload recording or MIDI' : 'Use this song'}
          </button>
        </div>
      </div>
    </div>
  );
};
