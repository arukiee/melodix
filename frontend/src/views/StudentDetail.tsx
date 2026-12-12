import { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import { ArrowLeft, Plus, Calendar, Loader2 } from 'lucide-react';
import { motion } from 'framer-motion';
import { Button } from '../components/Button';
import { apiClient } from '../api/client';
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
}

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
              {student.level} • Joined {student.joinDate} • Last active {student.lastActive}
            </p>
          </div>
        </div>
        <div className={styles.headerActions}>
          <Button variant="primary" onClick={() => navigate(`/teacher/assignments/create?student=${encodeURIComponent(student.name)}&studentId=${student.id}`)}>
            <Plus size={16} style={{ marginRight: '8px' }} />
            Assign Lesson
          </Button>
        </div>
      </header>

      <div className={styles.statsGrid}>
        <div className={styles.statCard}>
          <div className={styles.statHeader}>Total Practice Time</div>
          <div className={styles.statValue}>{student.stats.practiceTime}</div>
          <div className={styles.statTrend}>From recorded practice sessions</div>
        </div>
        <div className={styles.statCard}>
          <div className={styles.statHeader}>Average Accuracy</div>
          <div className={styles.statValue}>{student.stats.accuracy}</div>
          <div className={styles.statTrend}>Average of recorded sessions</div>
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
            <h2 className={styles.sectionTitle}>Recent Activity</h2>
            <div className={styles.emptyState}>
              <p>Recent session details are not available from this endpoint yet.</p>
            </div>
          </section>

          <section className={styles.section}>
            <h2 className={styles.sectionTitle}>AI Analytics Breakdown</h2>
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
            <h2 className={styles.sectionTitle}>Upcoming Lessons</h2>
            <div className={styles.card}>
              <div className={styles.emptyState}>
                <Calendar size={32} color="var(--text-muted)" style={{ marginBottom: '12px' }} />
                <p>No upcoming scheduled lessons.</p>
              </div>
            </div>
          </section>
        </div>
      </div>
    </motion.div>
  );
}
