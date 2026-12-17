import React, { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { ArrowLeft, BookOpen, Users, Clock, Play, Award, Target, CalendarDays, Star } from 'lucide-react';
import { doubtsApi, studentClassroomApi, type Doubt, type StudentClassroomDetail, type StudentAssignment } from '../api/classroom';
import { DoubtList } from '../components/DoubtList';
import { Button } from '../components/Button';
import { Input } from '../components/Input';
import styles from './ClassDetail.module.css';

export function StudentClassDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [classroom, setClassroom] = useState<StudentClassroomDetail | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [doubts, setDoubts] = useState<Doubt[]>([]);

  useEffect(() => {
    if (id) {
      loadClassroom(id);
    }
  }, [id]);

  const loadClassroom = async (classId: string) => {
    try {
      setLoading(true);
      setError(null);
      const data = await studentClassroomApi.getClassDetail(classId);
      setClassroom(data);
      doubtsApi.mine(classId).then(setDoubts).catch(() => setDoubts([]));
    } catch (err: any) {
      console.error('Failed to load class details:', err);
      setError('Could not load classroom. You might not be enrolled.');
    } finally {
      setLoading(false);
    }
  };

  if (loading) {
    return <div style={{ textAlign: 'center', padding: '60px 0', color: '#888' }}>Loading classroom...</div>;
  }

  if (error || !classroom) {
    return (
      <div style={{ padding: '40px 20px', textAlign: 'center' }}>
        <p style={{ color: 'var(--status-danger, #ef4444)', marginBottom: '16px' }}>{error || 'Class not found'}</p>
        <button onClick={() => navigate('/classes')} className={styles.backBtn}>
          <ArrowLeft size={16} /> Back to My Classrooms
        </button>
      </div>
    );
  }

  const phaseNames: Record<number, string> = {
    1: 'Phase 1: Melody Notes',
    2: 'Phase 2: Chords',
    3: 'Phase 3: Two Hands + Chords',
  };
  const initials = (name?: string, fallback = 'S') =>
    name?.trim().split(/\s+/).map(part => part[0]).join('').slice(0, 2).toUpperCase() || fallback;
  const avatar = (url: string | undefined, name: string | undefined, fallback: string) =>
    url ? <img src={url} alt="" className={styles.avatarImage} /> : initials(name, fallback);

  return (
    <div className={styles.container}>
      <div className={styles.header}>
        <button onClick={() => navigate('/classes')} className={styles.backBtn}>
          <ArrowLeft size={16} /> <span>Back to Classrooms</span>
        </button>
        <div className={styles.headingRow}>
          <div>
            <h1 className={styles.title}>{classroom.name}</h1>
            <p className={styles.description}>{classroom.description || 'Welcome to this class!'}</p>
          </div>
          <span className={styles.levelBadge}>
            {classroom.level || 'All Levels'}
          </span>
        </div>
      </div>

      <div className={styles.grid}>
        {/* Left Column: Assignments */}
        <div className={styles.mainContent}>
          <div className={styles.sectionHeader}>
            <h2 className={styles.sectionTitle}>
              <BookOpen size={20} />
              Assignments ({classroom.assignments.length})
            </h2>
          </div>

          {classroom.assignments.length === 0 ? (
            <div style={{
              padding: '40px 20px', textAlign: 'center', background: 'rgba(255,255,255,0.02)',
              borderRadius: '12px', border: '1px dashed #333', color: '#888'
            }}>
              No assignments posted yet. Check back soon!
            </div>
          ) : (
            <div style={{ display: 'flex', flexDirection: 'column', gap: '16px' }}>
              {classroom.assignments.map((assignment: StudentAssignment) => {
                const isSubmitted = assignment.status === 'submitted' || assignment.status === 'graded';
                const isGraded = assignment.status === 'graded';

                return (
                  <div
                    key={assignment.id}
                    style={{
                      background: 'rgba(255,255,255,0.03)', borderRadius: '12px',
                      border: '1px solid rgba(255,255,255,0.08)', padding: '20px'
                    }}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '10px' }}>
                      <div>
                        <h3 style={{ fontSize: '16px', fontWeight: 600, color: '#fff', margin: 0 }}>
                          {assignment.title}
                        </h3>
                        <div style={{ fontSize: '13px', color: '#888', marginTop: '4px' }}>
                          Song: <strong style={{ color: '#bbb' }}>{assignment.song_title}</strong> {assignment.artist && `• ${assignment.artist}`}
                        </div>
                      </div>

                      <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
                        {isGraded ? (
                          <span style={{
                            padding: '4px 10px', borderRadius: '12px', background: 'rgba(34, 197, 94, 0.1)',
                            color: '#22c55e', fontSize: '12px', fontWeight: 600
                          }}>
                            Graded {assignment.teacher_grade ? `• Grade: ${assignment.teacher_grade}` : ''}
                          </span>
                        ) : isSubmitted ? (
                          <span style={{
                            padding: '4px 10px', borderRadius: '12px', background: 'rgba(59, 130, 246, 0.1)',
                            color: '#3b82f6', fontSize: '12px', fontWeight: 600
                          }}>
                            Submitted
                          </span>
                        ) : (
                          <span style={{
                            padding: '4px 10px', borderRadius: '12px', background: 'rgba(234, 179, 8, 0.1)',
                            color: '#eab308', fontSize: '12px', fontWeight: 600
                          }}>
                            Pending
                          </span>
                        )}
                      </div>
                    </div>

                    <form onSubmit={async event => {
                      event.preventDefault();
                      const form = event.currentTarget;
                      const body = String(new FormData(form).get('question')).trim();
                      if (!body || !id) return;
                      try {
                        const doubt = await doubtsApi.ask({ class_id: id, assignment_id: assignment.id, body });
                        setDoubts(items => [doubt, ...items]);
                        form.reset();
                      } catch { alert('Could not send your question. Please try again.'); }
                    }}>
                      <Input label="Ask your teacher about this" id={'question-' + assignment.id} name="question" required maxLength={1000} />
                      <Button type="submit" variant="secondary">Send question</Button>
                    </form>
                    {assignment.instructions && (
                      <p style={{ fontSize: '13px', color: '#aaa', margin: '8px 0 14px', lineHeight: 1.5 }}>
                        {assignment.instructions}
                      </p>
                    )}

                    <div style={{
                      display: 'flex', flexWrap: 'wrap', gap: '16px', fontSize: '12px', color: '#888',
                      marginBottom: '16px', padding: '10px 14px', background: 'rgba(0,0,0,0.2)', borderRadius: '8px'
                    }}>
                      <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}><Target size={14} />Target: <span style={{ color: '#ddd' }}>{phaseNames[assignment.target_phase] || `Phase ${assignment.target_phase}`}</span></div>
                      {assignment.due_date && (
                        <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}><CalendarDays size={14} />Due: <span style={{ color: '#ddd' }}>{new Date(assignment.due_date).toLocaleDateString()}</span></div>
                      )}
                      {assignment.best_accuracy !== null && assignment.best_accuracy !== undefined && (
                        <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}><Star size={14} />Best Accuracy: <span style={{ color: '#22c55e', fontWeight: 'bold' }}>{Math.round(assignment.best_accuracy)}%</span></div>
                      )}
                    </div>

                    {/* Teacher Feedback if available */}
                    {isGraded && assignment.teacher_feedback && (
                      <div style={{
                        padding: '12px 14px', borderRadius: '8px', background: 'rgba(99, 102, 241, 0.08)',
                        border: '1px solid rgba(99, 102, 241, 0.2)', marginBottom: '14px', fontSize: '13px'
                      }}>
                        <div style={{ fontWeight: 600, color: '#818cf8', marginBottom: '4px' }}>Instructor Feedback:</div>
                        <div style={{ color: '#ddd' }}>{assignment.teacher_feedback}</div>
                      </div>
                    )}

                    <div style={{ display: 'flex', gap: '10px', justifyContent: 'flex-end' }}>
                      <button
                        onClick={() => navigate(`/studio/${assignment.song_id}?assignmentId=${assignment.id}&phase=${assignment.target_phase}`)}
                        style={{
                          display: 'inline-flex', alignItems: 'center', gap: '6px',
                          padding: '8px 16px', borderRadius: '8px', background: 'rgba(255,255,255,0.08)',
                          color: '#fff', border: 'none', cursor: 'pointer', fontSize: '13px', fontWeight: 500
                        }}
                      >
                        <Play size={14} /> Practice Song
                      </button>

                      {!isGraded && !isSubmitted && (
                        <span style={{ color: '#888', fontSize: '13px' }}>
                          Submit after a matching practice session
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
          <section aria-label="Questions for your teacher" style={{ marginTop: 24 }}>
            <h2 style={{ fontSize: '1.1rem' }}>Questions for your teacher</h2>
            <form style={{ marginBottom: 12 }} onSubmit={async event => {
              event.preventDefault();
              const form = event.currentTarget;
              const body = String(new FormData(form).get('question')).trim();
              if (!body || !id) return;
              try {
                const doubt = await doubtsApi.ask({ class_id: id, body });
                setDoubts(items => [doubt, ...items]);
                form.reset();
              } catch { alert('Could not send your question. Please try again.'); }
            }}>
              <Input label="Ask anything about piano or this class" id="question-general" name="question" required maxLength={1000} />
              <Button type="submit">Ask</Button>
            </form>
            <DoubtList doubts={doubts} replyLabel="Add a follow-up" onSend={async (doubtId, body) => {
              const updated = await doubtsApi.followUp(doubtId, body);
              setDoubts(items => items.map(item => item.id === doubtId ? updated : item));
            }} />
          </section>
        </div>

        {/* Right Column: Teacher Card + Classmates */}
        <div className={styles.sidebar}>
          {/* Teacher Profile Card */}
          <div style={{
            background: 'rgba(255,255,255,0.03)', borderRadius: '12px',
            border: '1px solid rgba(255,255,255,0.08)', padding: '20px', marginBottom: '20px'
          }}>
            <h3 style={{ fontSize: '14px', textTransform: 'uppercase', letterSpacing: '1px', color: '#888', marginBottom: '16px' }}>
              Instructor
            </h3>
            <div style={{ display: 'flex', alignItems: 'center', gap: '12px' }}>
              <div className={`${styles.avatar} ${styles.teacherAvatar}`}>
                {avatar(classroom.teacher.avatar, classroom.teacher.name, 'T')}
              </div>
              <div>
                <div style={{ fontWeight: 600, color: '#fff', fontSize: '15px' }}>
                  {classroom.teacher.name}
                </div>
                {classroom.teacher.email && (
                  <div style={{ fontSize: '12px', color: '#888' }}>
                    {classroom.teacher.email}
                  </div>
                )}
              </div>
            </div>
          </div>

          {/* Classmates Card (Minimal Privacy Profiles) */}
          <div style={{
            background: 'rgba(255,255,255,0.03)', borderRadius: '12px',
            border: '1px solid rgba(255,255,255,0.08)', padding: '20px'
          }}>
            <h3 style={{ fontSize: '14px', textTransform: 'uppercase', letterSpacing: '1px', color: '#888', marginBottom: '16px', display: 'flex', alignItems: 'center', gap: '6px' }}>
              <Users size={16} />
              Classmates ({classroom.classmates.length})
            </h3>

            {classroom.classmates.length === 0 ? (
              <p style={{ fontSize: '13px', color: '#777', margin: 0 }}>You are the first student in this class!</p>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                {classroom.classmates.map((mate) => (
                  <div key={mate.id} style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
                    <div className={`${styles.avatar} ${styles.classmateAvatar}`}>
                      {avatar(mate.avatar_url, mate.name, 'S')}
                    </div>
                    <span style={{ fontSize: '14px', color: '#ddd' }}>{mate.name}</span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
