import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { ArrowLeft, Plus, Calendar, Loader2 } from 'lucide-react';
import { motion } from 'framer-motion';
import { Button } from '../components/Button';
import { apiClient } from '../api/client';
import { parseServerDate } from '../services/serverTime';
import styles from './StudentDetail.module.css';

interface StudentData {
  id: string;
  name: string;
  avatar: string;
  email: string;
  level: string;
  joinDate: string;
  lastActive: string;
  stats: {
    practiceTime: string;
    accuracy: string;
    assignmentsCompleted: number;
  };
  status: string;
  statusColor: string;
  totalXp: number;
  lessonsCompleted: number;
  lessonsPlaced: number;
  streak: number;
  practiceMinutesToday: number;
  practiceMinutes7d: number;
  accuracyPercent: number | null;
  accuracyAnswers: number;
  averageResponseMs: number | null;
  struggling: boolean;
  weakNotes: string[];
  upcomingAssignments: { id: string; title: string; class_name: string; due_date: string | null }[];
  nextLesson: { slug: string; title: string } | null;
  recentAnswers: { created_at: string; target: string; played: string | null; correct: boolean; response_time_ms: number | null }[];
}

const NOT_ENOUGH_DATA = 'Not enough data yet';
// Due dates are calendar dates: show the same day everywhere, with no timezone shift.
const formatDueDate = (value: string) => {
  const [year, month, day] = value.split('-').map(Number);
  return new Date(year, month - 1, day).toLocaleDateString();
};

export function StudentDetail() {
  const { id } = useParams();
  const navigate = useNavigate();
  const [student, setStudent] = useState<StudentData | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const fetchStudent = async () => {
      setIsLoading(true);
      setError(null);
      try {
        const { data } = await apiClient.get(`/teacher/students/${id}`);
        setStudent(data);
      } catch (err) {
        console.error('Failed to fetch student details:', err);
        setError('Could not load this student. They may no longer be in one of your classes.');
      } finally {
        setIsLoading(false);
      }
    };
    if (id) fetchStudent();
  }, [id]);

  if (isLoading) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '60vh' }}>
        <Loader2 size={32} className="spin" color="var(--accent-primary)" />
      </div>
    );
  }

  if (!student || error) {
    return (
      <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-secondary)' }}>
        <h2>{error ? 'Unable to load student' : 'Student not found'}</h2>
        {error && <p>{error}</p>}
        <Button variant="secondary" onClick={() => navigate('/teacher/students')} style={{ marginTop: '16px' }}>
          Back to Students
        </Button>
      </div>
    );
  }

  return (
    <motion.div 
      className={styles.container}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
    >
      <header className={styles.header}>
        <div className={styles.headerLeft}>
          <button className={styles.backBtn} onClick={() => navigate(-1)}>
            <ArrowLeft size={20} />
          </button>
          <div className={styles.avatarLg}>{student.avatar}</div>
          <div>
            <h1 className={styles.name}>{student.name}</h1>
            <p className={styles.meta}>
              {student.level} • {student.lessonsCompleted} {student.lessonsCompleted === 1 ? 'lesson' : 'lessons'} completed{student.lessonsPlaced > 0 && ` • Placed out of ${student.lessonsPlaced} ${student.lessonsPlaced === 1 ? 'lesson' : 'lessons'}`} • Joined {student.joinDate} • Last active {student.lastActive}
            </p>
            <span style={{ color: student.statusColor, fontWeight: 600 }}>{student.status}</span>
          </div>
        </div>
        <div className={styles.headerActions}>
          <Button variant="primary" onClick={() => navigate(`/teacher/assignments/create?student=${encodeURIComponent(student.name)}&studentId=${student.id}`)}>
            <Plus size={16} style={{ marginRight: '8px' }} />
            Assign Lesson
          </Button>
        </div>
      </header>

      {student.struggling && (
        <div className={styles.card} role="status" style={{ marginBottom: '24px', borderColor: 'var(--status-warning)' }}>
          <strong>Low overall accuracy:</strong> {student.accuracyPercent}% correct across {student.accuracyAnswers} answers in the last 30 days.
          <p><strong>Individual skills due for review:</strong> {student.weakNotes.length ? student.weakNotes.join(', ') : 'None right now. Each skill needs at least five answers to qualify.'}</p>
        </div>
      )}

      <div className={styles.statsGrid}>
        <div className={styles.statCard}>
          <div className={styles.statHeader}>Practice Time</div>
          <div className={styles.statValue}>{student.practiceMinutesToday} min today</div>
          <div className={styles.statTrend}>{student.practiceMinutes7d} min in the last 7 days</div>
        </div>
        <div className={styles.statCard}>
          <div className={styles.statHeader}>Streak</div>
          <div className={styles.statValue}>{student.streak} {student.streak === 1 ? 'day' : 'days'}</div>
          <div className={styles.statTrend}>Days with a lesson answer or song session</div>
        </div>
        <div className={styles.statCard}>
          <div className={styles.statHeader}>Accuracy (30 days)</div>
          <div className={styles.statValue}>{student.accuracyPercent === null ? NOT_ENOUGH_DATA : `${student.accuracyPercent}%`}</div>
          <div className={styles.statTrend}>{student.accuracyAnswers} {student.accuracyAnswers === 1 ? 'answer' : 'answers'}{student.accuracyPercent === null ? ' (needs 20)' : ''}</div>
        </div>
        <div className={styles.statCard}>
          <div className={styles.statHeader}>Average Response Time</div>
          <div className={styles.statValue}>{student.averageResponseMs === null ? NOT_ENOUGH_DATA : `${(student.averageResponseMs / 1000).toFixed(1)} s`}</div>
          <div className={styles.statTrend}>Course answers, last 30 days (needs 10)</div>
        </div>
        <div className={styles.statCard}>
          <div className={styles.statHeader}>Lessons Completed</div>
          <div className={styles.statValue}>{student.lessonsCompleted}</div>
          {student.lessonsPlaced > 0 && <div className={styles.statTrend}>Placed out of {student.lessonsPlaced} {student.lessonsPlaced === 1 ? 'lesson' : 'lessons'}</div>}
          <div className={styles.statTrend}>{student.totalXp} XP total</div>
        </div>
        <div className={styles.statCard}>
          <div className={styles.statHeader}>Assignments</div>
          <div className={styles.statValue}>{student.stats.assignmentsCompleted}</div>
          <div className={styles.statTrend}>Submitted or graded assignments</div>
        </div>
      </div>

      <div className={styles.layout}>
        <div className={styles.mainCol}>
          <section className={styles.section}>
            <h2 className={styles.sectionTitle}>Recent Answers</h2>
            {student.recentAnswers.length === 0 ? (
              <div className={styles.emptyState}>
                <p>No course answers recorded yet.</p>
              </div>
            ) : (
              <div className={styles.card}>
                <table style={{ width: '100%', borderCollapse: 'collapse' }}>
                  <thead>
                    <tr style={{ textAlign: 'left', color: 'var(--text-secondary)' }}>
                      <th>When</th><th>Target</th><th>Played</th><th>Result</th><th>Response time</th>
                    </tr>
                  </thead>
                  <tbody>
                    {student.recentAnswers.map((answer, index) => (
                      <tr key={`${answer.created_at}-${index}`}>
                        <td>{parseServerDate(answer.created_at).toLocaleString()}</td>
                        <td>{answer.target}</td>
                        <td>{answer.played || '—'}</td>
                        <td>{answer.correct ? 'Correct' : 'Wrong'}</td>
                        <td>{answer.response_time_ms === null ? 'Not recorded' : `${(answer.response_time_ms / 1000).toFixed(1)} s`}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <section className={styles.section}>
            <h2 className={styles.sectionTitle}>Analytics breakdown</h2>
            <div className={styles.card}>
              <div className={styles.emptyState}>
                <p>No analytics have been recorded for this student yet.</p>
              </div>
            </div>
          </section>
        </div>

        <div className={styles.sideCol}>
          <section className={styles.section}>
            <h2 className={styles.sectionTitle}>Teacher Notes</h2>
            <div className={styles.card}>
              <div className={styles.emptyState}>
                <p>Teacher notes are not available yet.</p>
              </div>
            </div>
          </section>
          
          <section className={styles.section}>
            <h2 className={styles.sectionTitle}>Upcoming</h2>
            <div className={styles.card}>
              {student.upcomingAssignments.length === 0 && !student.nextLesson ? (
                <div className={styles.emptyState}>
                  <Calendar size={32} color="var(--text-muted)" style={{ marginBottom: '12px' }} />
                  <p>Nothing upcoming: no open assignments from you, and the course is finished.</p>
                </div>
              ) : (
                <ul style={{ listStyle: 'none', padding: 0, margin: 0, display: 'grid', gap: '12px' }}>
                  {student.upcomingAssignments.map(item => (
                    <li key={item.id}>
                      <strong>{item.title}</strong>
                      <div className={styles.statTrend}>{item.class_name} · {item.due_date ? `Due ${formatDueDate(item.due_date)}` : 'No due date'}</div>
                    </li>
                  ))}
                  {student.upcomingAssignments.length === 0 && <li className={styles.statTrend}>No open assignments from you.</li>}
                  {student.nextLesson && (
                    <li>
                      <strong>{student.nextLesson.title}</strong>
                      <div className={styles.statTrend}>Next course lesson</div>
                    </li>
                  )}
                </ul>
              )}
            </div>
          </section>
        </div>
      </div>
    </motion.div>
  );
}
