import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { ArrowRight, Music, Target } from 'lucide-react';
import { Button } from '../components/Button';
import { studentClassroomApi, type StudentAssignment } from '../api/classroom';
import { xpService } from '../services/xpService';
import type { SongProgress } from '../types/progress';

const phaseNames: Record<number, string> = {
  1: 'Melody',
  2: 'Chords',
  3: 'Two hands + chords',
};

const cardStyle: React.CSSProperties = {
  background: 'var(--bg-card)',
  border: '1px solid var(--border-color)',
  borderRadius: '12px',
  padding: '20px',
};

export function Practice() {
  const navigate = useNavigate();
  const [assignments, setAssignments] = useState<StudentAssignment[]>([]);
  const [songs, setSongs] = useState<SongProgress[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(false);

  useEffect(() => {
    let active = true;
    Promise.all([studentClassroomApi.getAssignments(), xpService.fetchProgress()])
      .then(([nextAssignments, nextSongs]) => {
        if (active) {
          setAssignments(nextAssignments);
          setSongs(nextSongs);
        }
      })
      .catch(() => { if (active) setError(true); })
      .finally(() => { if (active) setLoading(false); });
    return () => { active = false; };
  }, []);

  const unfinished = songs
    .filter(song => !song.mastered)
    .sort((a, b) => (b.lastPlayedAt || '').localeCompare(a.lastPlayedAt || ''));

  return (
    <main style={{ maxWidth: 1100, margin: '0 auto', padding: '48px 32px' }}>
      <header style={{ marginBottom: 32 }}>
        <h1 style={{ fontSize: 'var(--text-hero)', margin: '0 0 8px' }}>Practice</h1>
      </header>

      {error && <p role="alert" style={{ color: '#ef4444' }}>Practice items could not be loaded. Please refresh and try again.</p>}
      {loading ? <p style={{ color: 'var(--text-secondary)' }}>Loading your practice...</p> : <>
        <section style={{ marginBottom: 36 }}>
          <h2 style={{ fontSize: '1.25rem', marginBottom: 16 }}>Teacher assignments</h2>
          {assignments.length === 0 ? (
            <div style={cardStyle}>
              <Button variant="secondary" onClick={() => navigate('/library')}>Browse library <ArrowRight size={16} /></Button>
            </div>
          ) : <div style={{ display: 'grid', gap: 12 }}>
            {assignments.map(assignment => (
              <article key={assignment.id} style={{ ...cardStyle, display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 16, flexWrap: 'wrap' }}>
                <div>
                  <div style={{ fontWeight: 700 }}>{assignment.title}</div>
                  <div style={{ color: 'var(--text-secondary)', marginTop: 5 }}>
                    {assignment.song_title} · {phaseNames[assignment.target_phase] || `Phase ${assignment.target_phase}`}
                    {assignment.due_date ? ` · Due ${new Date(assignment.due_date).toLocaleDateString()}` : ''}
                  </div>
                  {assignment.instructions && <p style={{ color: 'var(--text-muted)', margin: '8px 0 0' }}>{assignment.instructions}</p>}
                </div>
                <Button variant="primary" onClick={() => navigate(`/studio/${assignment.song_id}?assignmentId=${assignment.id}&phase=${assignment.target_phase}`)}>
                  {assignment.status === 'submitted' || assignment.status === 'graded' ? 'Practice again' : 'Start practice'}
                </Button>
              </article>
            ))}
          </div>}
        </section>

        <section>
          <h2 style={{ fontSize: '1.25rem', marginBottom: 16 }}>Continue practicing</h2>
          {unfinished.length === 0 ? (
            <div style={{ ...cardStyle, textAlign: 'center' }}>
              <Music size={28} color="var(--text-secondary)" />
              <Button variant="secondary" onClick={() => navigate('/library')}>Find a song</Button>
            </div>
          ) : <div style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))', gap: 12 }}>
            {unfinished.map(song => {
              const focus = song.phases.find(phase => !phase.mastered) || song.phases[0];
              return <article key={song.songId} style={cardStyle}>
                <h3 style={{ margin: '0 0 8px' }}>{song.songTitle}</h3>
                <p style={{ color: 'var(--text-secondary)', margin: '0 0 16px', display: 'flex', alignItems: 'center', gap: 6 }}>
                  <Target size={16} /> Suggested focus: {phaseNames[focus?.phase] || 'Start with the melody'}
                </p>
                <Button variant="primary" onClick={() => navigate(`/studio/${song.songId}${focus ? `?phase=${focus.phase}` : ''}`)}>Continue</Button>
              </article>;
            })}
          </div>}
        </section>
      </>}
    </main>
  );
}
