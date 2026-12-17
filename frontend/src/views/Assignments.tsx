import React, { useState, useEffect, useRef } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { Plus, CheckCircle2, Clock, Loader2, Music, Users, MessageSquare, Trash2, X, CalendarDays } from 'lucide-react';
import { motion } from 'framer-motion';
import { Button } from '../components/Button';
import { Input } from '../components/Input';
import { teacherApi, type TeacherAssignment, type SubmissionItem } from '../api/classroom';
import styles from './Assignments.module.css';
import { parseServerDate } from '../services/serverTime';

export function Assignments() {
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  const [searchParams] = useSearchParams();
  const [filter, setFilter] = useState<'all' | 'active' | 'completed'>(searchParams.get('filter') === 'active' ? 'active' : 'all');
  const [assignments, setAssignments] = useState<TeacherAssignment[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  // Submissions Modal State
  const [activeAssignment, setActiveAssignment] = useState<TeacherAssignment | null>(null);
  const [submissions, setSubmissions] = useState<SubmissionItem[]>([]);
  const [loadingSubs, setLoadingSubs] = useState(false);
  const [gradingSubId, setGradingSubId] = useState<string | null>(null);
  const [gradeInput, setGradeInput] = useState('');
  const [feedbackInput, setFeedbackInput] = useState('');
  const [audioUrls, setAudioUrls] = useState<Record<string, string>>({});
  const [loadingAudioId, setLoadingAudioId] = useState<string | null>(null);
  const [audioError, setAudioError] = useState<string | null>(null);
  const audioUrlsRef = useRef<Record<string, string>>({});

  useEffect(() => () => {
    Object.values(audioUrlsRef.current).forEach(URL.revokeObjectURL);
  }, []);

  const fetchAssignments = async () => {
    setIsLoading(true);
    try {
      const data = await teacherApi.getAssignments();
      setAssignments(data);
    } catch (err) {
      console.error('Failed to fetch assignments:', err);
      setLoadError('Assignments could not be loaded. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchAssignments();
  }, []);

  const openSubmissions = async (a: TeacherAssignment) => {
    setActiveAssignment(a);
    setLoadingSubs(true);
    try {
      const subs = await teacherApi.getSubmissions(a.id);
      setSubmissions(subs);
    } catch (err) {
      console.error('Failed to load submissions:', err);
    } finally {
      setLoadingSubs(false);
    }
  };

  const closeSubmissions = () => {
    Object.values(audioUrlsRef.current).forEach(URL.revokeObjectURL);
    audioUrlsRef.current = {};
    setAudioUrls({});
    setAudioError(null);
    setActiveAssignment(null);
  };

  const loadSubmissionAudio = async (submissionId: string) => {
    if (audioUrlsRef.current[submissionId]) return;
    setLoadingAudioId(submissionId);
    setAudioError(null);
    try {
      const blob = await teacherApi.getSubmissionAudio(submissionId);
      const url = URL.createObjectURL(blob);
      audioUrlsRef.current[submissionId] = url;
      setAudioUrls({ ...audioUrlsRef.current });
    } catch {
      setAudioError('The performance recording could not be loaded.');
    } finally {
      setLoadingAudioId(null);
    }
  };

  const handleGrade = async (subId: string) => {
    try {
      await teacherApi.gradeSubmission(subId, {
        teacher_grade: gradeInput.trim() || undefined,
        teacher_feedback: feedbackInput.trim() || undefined,
      });
      setGradingSubId(null);
      setGradeInput('');
      setFeedbackInput('');
      if (activeAssignment) {
        const subs = await teacherApi.getSubmissions(activeAssignment.id);
        setSubmissions(subs);
      }
      await fetchAssignments();
    } catch (err) {
      alert('Failed to save grade');
    }
  };

  const handleDeleteAssignment = async (assignmentId: string, e: React.MouseEvent) => {
    e.stopPropagation();
    if (!window.confirm('Delete this assignment and all student submissions?')) return;
    try {
      await teacherApi.deleteAssignment(assignmentId);
      setAssignments(prev => prev.filter(x => x.id !== assignmentId));
    } catch (err) {
      alert('Failed to delete assignment');
    }
  };

  const filteredAssignments = assignments.filter(a =>
    (a.title.toLowerCase().includes(search.toLowerCase()) ||
      (a.description || '').toLowerCase().includes(search.toLowerCase()) ||
      (a.class_name || '').toLowerCase().includes(search.toLowerCase())) &&
    (filter === 'all' || (filter === 'completed'
      ? a.submissions_count > 0 && a.graded_count >= a.submissions_count
      : a.submissions_count === 0 || a.graded_count < a.submissions_count))
  );

  return (
    <div className={styles.container}>
      <header className={styles.header}>
        <div className={styles.headerText}>
          <h1 className={styles.title}>Assignments</h1>
        </div>
        <Button className={styles.createButton} variant="primary" onClick={() => navigate('/teacher/assignments/create')} style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
          <Plus size={16} /> Create Assignment
        </Button>
      </header>

      <div className={styles.toolbar}>
        <div className={styles.searchWrap}>
          <Input 
            label=""
            placeholder="Search assignments by title or class..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <div className={styles.filters}>
          <button className={`${styles.filterBtn} ${filter === 'all' ? styles.active : ''}`} onClick={() => setFilter('all')}>All</button>
          <button className={`${styles.filterBtn} ${filter === 'active' ? styles.active : ''}`} onClick={() => setFilter('active')}>Active</button>
          <button className={`${styles.filterBtn} ${filter === 'completed' ? styles.active : ''}`} onClick={() => setFilter('completed')}>Completed</button>
        </div>
      </div>

      {isLoading ? (
        <div style={{ textAlign: 'center', padding: '64px 0' }}>
          <Loader2 size={36} className="spin" color="var(--accent-primary)" />
          <p style={{ marginTop: '12px', color: 'var(--text-secondary)' }}>Loading assignments...</p>
        </div>
      ) : loadError ? (
        <div className={styles.emptyState}><p style={{ color: '#ef4444' }}>{loadError}</p></div>
      ) : filteredAssignments.length === 0 ? (
        <div className={styles.emptyState}>
          <Clock size={48} color="var(--text-muted)" style={{ marginBottom: '16px' }} />
          <h3>No assignments found</h3>
          <p>Create your first assignment using the button above.</p>
        </div>
      ) : (
        <div className={styles.grid}>
          {filteredAssignments.map((a) => (
            <motion.div 
              key={a.id} 
              className={styles.card}
              initial={{ opacity: 0, y: 10 }}
              animate={{ opacity: 1, y: 0 }}
              onClick={() => openSubmissions(a)}
              style={{ cursor: 'pointer' }}
            >
              <div className={styles.cardHeader}>
                <div>
                  <h3 className={styles.assignmentTitle}>{a.title}</h3>
                  <div className={styles.target}>{a.description || `Assigned to ${a.class_name || 'Class'}`}</div>
                </div>
                <button
                  onClick={(e) => handleDeleteAssignment(a.id, e)}
                  style={{ background: 'none', border: 'none', color: '#ef4444', cursor: 'pointer', padding: '4px' }}
                  title="Delete assignment"
                >
                  <Trash2 size={16} />
                </button>
              </div>

              <div className={styles.assignmentMeta}>
                <span style={{ padding: '2px 8px', borderRadius: '4px', background: 'rgba(255,255,255,0.06)', color: '#ccc' }}>
                  Phase {a.target_phase || 1}
                </span>
                {a.due_date && (
                  <span style={{ display: 'inline-flex', alignItems: 'center', gap: 4 }}><CalendarDays size={14} />Due: {new Date(a.due_date).toLocaleDateString()}</span>
                )}
              </div>

              <div className={styles.metaRow}>
                <div className={styles.metaItem}>
                  <Users size={14} />
                  <span>{a.submissions_count} Students</span>
                </div>
                <div className={styles.metaItem}>
                  <CheckCircle2 size={14} color="#22c55e" />
                  <span>{a.graded_count} Graded</span>
                </div>
              </div>
            </motion.div>
          ))}
        </div>
      )}

      {/* Submissions & Grading Modal */}
      {activeAssignment && (
        <div style={{
          position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
          background: 'rgba(0,0,0,0.75)', display: 'flex', alignItems: 'center', justifyContent: 'center',
          zIndex: 1000
        }}>
          <div style={{
            background: '#18181b', borderRadius: '12px', padding: '24px', width: '100%', maxWidth: '640px',
            maxHeight: '85vh', overflowY: 'auto', border: '1px solid #333'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', marginBottom: '16px' }}>
              <div>
                <h2 style={{ fontSize: '18px', fontWeight: 600, color: '#fff', margin: 0 }}>
                  {activeAssignment.title}
                </h2>
                <div style={{ fontSize: '13px', color: '#888', marginTop: '4px' }}>
                  Class: {activeAssignment.class_name} • Submissions ({submissions.length})
                </div>
              </div>
              <button onClick={closeSubmissions} style={{ background: 'none', border: 'none', color: '#888', cursor: 'pointer' }}>
                <X size={20} />
              </button>
            </div>

            {loadingSubs ? (
              <div style={{ textAlign: 'center', padding: '40px', color: '#888' }}>Loading submissions...</div>
            ) : submissions.length === 0 ? (
              <div style={{ textAlign: 'center', padding: '40px', color: '#777' }}>
                No submissions or enrolled students for this assignment.
              </div>
            ) : (
              <div style={{ display: 'flex', flexDirection: 'column', gap: '12px' }}>
                {submissions.map(sub => (
                  <div key={sub.id} style={{
                    padding: '14px', borderRadius: '8px', background: 'rgba(255,255,255,0.03)',
                    border: '1px solid rgba(255,255,255,0.08)'
                  }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <div>
                        <div style={{ fontWeight: 600, color: '#fff' }}>{sub.student_name}</div>
                        <div style={{ fontSize: '12px', color: '#888', marginTop: '2px' }}>
                          Status: <strong style={{
                            color: sub.status === 'graded' ? '#22c55e' : sub.status === 'submitted' ? '#3b82f6' : '#eab308'
                          }}>{sub.status.toUpperCase()}</strong>
                          {sub.best_accuracy !== null && sub.best_accuracy !== undefined && (
                            <span> • Accuracy: <strong style={{ color: '#22c55e' }}>{Math.round(sub.best_accuracy)}%</strong></span>
                          )}
                          {sub.submitted_at && (
                            <span> • Submitted: {parseServerDate(sub.submitted_at).toLocaleDateString()}</span>
                          )}
                        </div>
                      </div>

                      <div>
                        {sub.status === 'not_started' ? null : sub.teacher_grade ? (
                          <span style={{
                            padding: '4px 10px', borderRadius: '12px', background: 'rgba(34, 197, 94, 0.1)',
                            color: '#22c55e', fontSize: '13px', fontWeight: 'bold'
                          }}>
                            Grade: {sub.teacher_grade}
                          </span>
                        ) : (
                          <button
                            onClick={() => {
                              setGradingSubId(gradingSubId === sub.id ? null : sub.id);
                              setGradeInput(sub.teacher_grade || 'A');
                              setFeedbackInput(sub.teacher_feedback || '');
                            }}
                            style={{
                              padding: '6px 12px', borderRadius: '6px', background: 'var(--accent-primary, #6366f1)',
                              border: 'none', color: '#fff', cursor: 'pointer', fontSize: '12px', fontWeight: 500
                            }}
                          >
                            Grade / Feedback
                          </button>
                        )}
                      </div>
                    </div>

                    {sub.coach_review && <p style={{ fontSize: '13px', color: '#d1d5db', margin: '8px 0 0' }}><strong>Coach review ·</strong> {sub.coach_review}</p>}

                    {sub.student_question && <>
                      <p>Question · {sub.student_question}</p>
                      {sub.teacher_reply ? <p>Your reply · {sub.teacher_reply}</p> :
                        <form onSubmit={async event => {
                          event.preventDefault();
                          const reply = String(new FormData(event.currentTarget).get('reply')).trim();
                          if (!reply) return;
                          try {
                            const updated = await teacherApi.gradeSubmission(sub.id, { teacher_reply: reply });
                            setSubmissions(items => items.map(item => item.id === sub.id ? updated : item));
                          } catch { alert('Could not save your reply. Please try again.'); }
                        }}>
                          <Input label="Reply to student" id={'reply-' + sub.id} name="reply" required maxLength={1000} />
                          <Button type="submit" variant="secondary">Send reply</Button>
                        </form>}
                    </>}
                    {sub.has_audio && (
                      <div style={{ marginTop: '12px' }}>
                        {audioUrls[sub.id] ? (
                          <audio controls preload="none" src={audioUrls[sub.id]} style={{ width: '100%' }} aria-label={`${sub.student_name}'s performance`} />
                        ) : (
                          <button type="button" onClick={() => void loadSubmissionAudio(sub.id)} disabled={loadingAudioId === sub.id} style={{ padding: '7px 12px', borderRadius: '6px', border: '1px solid #555', background: '#27272a', color: '#fff', cursor: 'pointer' }}>
                            {loadingAudioId === sub.id ? 'Loading recording…' : 'Listen to performance'}
                          </button>
                        )}
                        {audioError && <div role="alert" style={{ marginTop: '6px', color: '#fca5a5', fontSize: '12px' }}>{audioError}</div>}
                      </div>
                    )}

                    {sub.teacher_feedback && (
                      <div style={{ marginTop: '8px', fontSize: '12px', color: '#bbb', background: 'rgba(0,0,0,0.2)', padding: '6px 10px', borderRadius: '6px' }}>
                        Feedback: {sub.teacher_feedback}
                      </div>
                    )}

                    {gradingSubId === sub.id && (
                      <div style={{ marginTop: '12px', paddingTop: '12px', borderTop: '1px solid #333' }}>
                        <div style={{ display: 'flex', gap: '8px', marginBottom: '8px' }}>
                          <input
                            type="text"
                            placeholder="Grade (e.g. A, 95)"
                            value={gradeInput}
                            onChange={(e) => setGradeInput(e.target.value)}
                            style={{ width: '120px', padding: '6px 10px', borderRadius: '6px', background: '#27272a', border: '1px solid #444', color: '#fff', fontSize: '13px' }}
                          />
                          <input
                            type="text"
                            placeholder="Instructor feedback notes..."
                            value={feedbackInput}
                            onChange={(e) => setFeedbackInput(e.target.value)}
                            style={{ flex: 1, padding: '6px 10px', borderRadius: '6px', background: '#27272a', border: '1px solid #444', color: '#fff', fontSize: '13px' }}
                          />
                        </div>
                        <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
                          <button
                            onClick={() => setGradingSubId(null)}
                            style={{ padding: '4px 10px', borderRadius: '4px', background: 'none', border: 'none', color: '#888', cursor: 'pointer', fontSize: '12px' }}
                          >
                            Cancel
                          </button>
                          <button
                            onClick={() => handleGrade(sub.id)}
                            style={{ padding: '4px 12px', borderRadius: '4px', background: '#22c55e', border: 'none', color: '#000', fontWeight: 'bold', cursor: 'pointer', fontSize: '12px' }}
                          >
                            Submit Grade
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
}
