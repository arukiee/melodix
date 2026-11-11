import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Layers, Plus, Users, BookOpen, ArrowRight, X } from 'lucide-react';
import { studentClassroomApi, type StudentClassroomSummary } from '../api/classroom';
import styles from './Classes.module.css';

export function StudentClassrooms() {
  const navigate = useNavigate();
  const [classes, setClasses] = useState<StudentClassroomSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Join Modal
  const [showJoinModal, setShowJoinModal] = useState(false);
  const [joinCode, setJoinCode] = useState('');
  const [joinError, setJoinError] = useState<string | null>(null);
  const [joining, setJoining] = useState(false);

  useEffect(() => {
    loadClasses();
  }, []);

  const loadClasses = async () => {
    try {
      setLoading(true);
      setError(null);
      const data = await studentClassroomApi.getClasses();
      setClasses(data);
    } catch (err: any) {
      console.error('Failed to load classrooms:', err);
      setError('Failed to load your classrooms.');
    } finally {
      setLoading(false);
    }
  };

  const handleJoinClass = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!joinCode.trim()) return;

    try {
      setJoining(true);
      setJoinError(null);
      const joined = await studentClassroomApi.joinClass(joinCode.trim());
      setShowJoinModal(false);
      setJoinCode('');
      // Navigate directly into classroom or reload
      await loadClasses();
      navigate(`/classes/${joined.id}`);
    } catch (err: any) {
      const msg = err.response?.data?.detail || 'Failed to join classroom. Check the code.';
      setJoinError(msg);
    } finally {
      setJoining(false);
    }
  };

  return (
    <div className={styles.classesContainer}>
      <div className={styles.header}>
        <div>
          <h1 className={styles.title}>My Classrooms</h1>
          <p className={styles.subtitle}>Join classes to receive assignments and learn with peers.</p>
        </div>
        <button
          className={styles.createBtn}
          onClick={() => setShowJoinModal(true)}
          style={{ display: 'flex', alignItems: 'center', gap: '8px' }}
        >
          <Plus size={18} />
          Join Class
        </button>
      </div>

      {loading ? (
        <div style={{ textAlign: 'center', padding: '60px 0', color: '#888' }}>Loading classrooms...</div>
      ) : error ? (
        <div style={{ textAlign: 'center', padding: '40px 0', color: 'var(--status-danger, #ef4444)' }}>{error}</div>
      ) : classes.length === 0 ? (
        <div style={{ textAlign: 'center', padding: '60px 20px', background: 'rgba(255,255,255,0.02)', borderRadius: '12px', border: '1px dashed #333' }}>
          <Layers size={48} style={{ opacity: 0.3, marginBottom: '16px' }} />
          <h3 style={{ fontSize: '18px', marginBottom: '8px' }}>You haven't joined any classes yet</h3>
          <p style={{ color: '#888', marginBottom: '20px', maxWidth: '400px', margin: '0 auto 20px' }}>
            Ask your instructor for a 6-character class code to get started.
          </p>
          <button
            className={styles.createBtn}
            onClick={() => setShowJoinModal(true)}
            style={{ display: 'inline-flex', alignItems: 'center', gap: '8px' }}
          >
            <Plus size={18} />
            Enter Class Code
          </button>
        </div>
      ) : (
        <div className={styles.grid}>
          {classes.map((cls) => (
            <div
              key={cls.id}
              className={styles.card}
              onClick={() => navigate(`/classes/${cls.id}`)}
              style={{ cursor: 'pointer' }}
            >
              <div className={styles.cardHeader}>
                <div>
                  <h3 className={styles.className}>{cls.name}</h3>
                  <div style={{ fontSize: '12px', color: '#888', marginTop: '2px' }}>
                    Teacher: <strong style={{ color: '#ddd' }}>{cls.teacher_name}</strong>
                  </div>
                </div>
                <span className={styles.badge} style={{ textTransform: 'capitalize' }}>
                  {cls.level || 'All Levels'}
                </span>
              </div>

              {cls.description && (
                <p style={{ fontSize: '13px', color: '#aaa', margin: '8px 0', lineHeight: 1.4 }}>
                  {cls.description}
                </p>
              )}

              <div className={styles.stats}>
                <div className={styles.stat}>
                  <div className={styles.statValue}>
                    <Users size={14} style={{ display: 'inline', marginRight: '4px' }} />
                    {cls.student_count}
                  </div>
                  <div className={styles.statLabel}>Classmates</div>
                </div>
                <div className={styles.stat}>
                  <div className={styles.statValue}>
                    <BookOpen size={14} style={{ display: 'inline', marginRight: '4px' }} />
                    {cls.pending_assignments_count}
                  </div>
                  <div className={styles.statLabel}>Pending</div>
                </div>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', marginTop: '12px', color: '#6366f1', fontSize: '13px', fontWeight: 600, alignItems: 'center', gap: '4px' }}>
                Open Class <ArrowRight size={14} />
              </div>
            </div>
          ))}
        </div>
      )}

      {/* Join Class Modal */}
      {showJoinModal && (
        <div style={{
          position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
          background: 'rgba(0,0,0,0.7)', display: 'flex', alignItems: 'center', justifyContent: 'center',
          zIndex: 1000
        }}>
          <div style={{
            background: '#18181b', borderRadius: '12px', padding: '24px', width: '100%', maxWidth: '420px',
            border: '1px solid #333'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <h2 style={{ fontSize: '18px', fontWeight: 600 }}>Join a Classroom</h2>
              <button
                onClick={() => setShowJoinModal(false)}
                style={{ background: 'none', border: 'none', color: '#888', cursor: 'pointer' }}
              >
                <X size={20} />
              </button>
            </div>

            <form onSubmit={handleJoinClass}>
              <div style={{ marginBottom: '16px' }}>
                <label style={{ display: 'block', fontSize: '13px', color: '#aaa', marginBottom: '6px' }}>
                  Enter Class Join Code
                </label>
                <input
                  type="text"
                  value={joinCode}
                  onChange={(e) => setJoinCode(e.target.value.toUpperCase())}
                  placeholder="e.g. ABC123"
                  maxLength={12}
                  style={{
                    width: '100%', padding: '10px 14px', borderRadius: '8px',
                    background: '#27272a', border: '1px solid #3f3f46', color: '#fff',
                    fontSize: '16px', letterSpacing: '2px', textTransform: 'uppercase',
                    textAlign: 'center', fontWeight: 'bold'
                  }}
                  autoFocus
                />
                <p style={{ fontSize: '12px', color: '#71717a', marginTop: '6px' }}>
                  Ask your teacher for the class join code.
                </p>
              </div>

              {joinError && (
                <div style={{ color: '#ef4444', fontSize: '13px', marginBottom: '16px' }}>
                  {joinError}
                </div>
              )}

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
                <button
                  type="button"
                  onClick={() => setShowJoinModal(false)}
                  style={{
                    padding: '8px 16px', borderRadius: '6px', background: '#27272a',
                    border: 'none', color: '#ddd', cursor: 'pointer'
                  }}
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={joining || !joinCode.trim()}
                  className={styles.createBtn}
                  style={{ opacity: joining || !joinCode.trim() ? 0.6 : 1 }}
                >
                  {joining ? 'Joining...' : 'Join Classroom'}
                </button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
