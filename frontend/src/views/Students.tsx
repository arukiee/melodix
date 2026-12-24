import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Search, Filter, Plus, ChevronRight, Loader2 } from 'lucide-react';
import { motion } from 'framer-motion';
import { Button } from '../components/Button';
import { Input } from '../components/Input';
import { apiClient } from '../api/client';
import styles from './Students.module.css';

interface StudentItem {
  id: string;
  name: string;
  avatar: string;
  lastActive: string;
  lesson: string;
  time: string;
  accuracy: string;
  status: string;
  statusColor: string;
  struggling: boolean;
  weakNotes: string[];
}

type StudentFilter = 'all' | 'stopped' | 'struggling' | 'not_started';
const FILTERS: Record<StudentFilter, (s: StudentItem) => boolean> = {
  all: () => true,
  stopped: s => s.status === 'Slowing down' || s.status === 'Inactive',
  struggling: s => s.struggling,
  not_started: s => s.status === 'Not started',
};

export function Students() {
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
  const [filter, setFilter] = useState<StudentFilter>('all');
  const [students, setStudents] = useState<StudentItem[]>([]);
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    const fetchStudents = async () => {
      setIsLoading(true);
      try {
        const { data } = await apiClient.get('/teacher/students');
        setStudents(data);
      } catch (err) {
        console.error('Failed to fetch students:', err);
        setLoadError('Students could not be loaded. Please try again.');
      } finally {
        setIsLoading(false);
      }
    };
    fetchStudents();
  }, []);

  // The server already sorts: stopped practising first, then struggling, then not started, then active.
  const filteredStudents = students.filter(s => s.name.toLowerCase().includes(search.toLowerCase()) && FILTERS[filter](s));

  return (
    <div className={styles.container}>
      <header className={styles.header}>
        <div>
          <h1 className={styles.title}>All Students</h1>
        </div>
        <Button variant="primary" onClick={() => navigate('/teacher/classes')}>
          <Plus size={16} style={{ marginRight: '8px' }} />
          Add Student
        </Button>
      </header>

      <div className={styles.toolbar}>
        <div className={styles.searchWrap}>
          <Input 
            label=""
            placeholder="Search students..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
        <label style={{ display: 'flex', alignItems: 'center', gap: '8px', color: 'var(--text-secondary)' }}>
          <Filter size={16} aria-hidden="true" />
          <span>Show</span>
          <select value={filter} onChange={event => setFilter(event.target.value as StudentFilter)}
            style={{ background: 'var(--bg-elevated)', color: 'var(--text-primary)', border: '1px solid var(--border-color)', borderRadius: '8px', padding: '8px 12px' }}>
            <option value="all">All students</option>
            <option value="stopped">Stopped practising</option>
            <option value="struggling">Struggling</option>
            <option value="not_started">Not started</option>
          </select>
        </label>
      </div>

      <div className={styles.tableContainer}>
        {isLoading ? (
          <div style={{ textAlign: 'center', padding: '40px' }}>
            <Loader2 size={28} className="spin" color="var(--accent-primary)" />
          </div>
        ) : loadError ? (
          <div className={styles.emptyState}><p style={{ color: '#ef4444' }}>{loadError}</p></div>
        ) : filteredStudents.length === 0 ? (
          <div className={styles.emptyState}>
            <h3>{students.length === 0 ? 'No students in your classes yet' : 'No students found'}</h3>
            <p>{students.length === 0 ? 'Students appear here once they join one of your classes.' : 'Try adjusting your search or filter.'}</p>
          </div>
        ) : (
          <table className={styles.premiumTable}>
            <thead>
              <tr>
                <th>Student</th>
                <th>Course</th>
                <th>Practice (7 days)</th>
                <th>Accuracy (30 days)</th>
                <th>Status</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {filteredStudents.map(student => (
                <motion.tr 
                  key={student.id} 
                  onClick={() => navigate(`/teacher/students/${student.id}`)}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  whileHover={{ backgroundColor: 'rgba(255,255,255,0.02)' }}
                >
                  <td>
                    <div className={styles.studentCell}>
                      <div className={styles.avatarSm}>{student.avatar}</div>
                      <div>
                        <div className={styles.studentName}>{student.name}</div>
                        <div className={styles.lastActive}>{student.lastActive}</div>
                      </div>
                    </div>
                  </td>
                  <td>{student.lesson}</td>
                  <td>{student.time}</td>
                  <td>{student.accuracy}</td>
                  <td>
                    <span className={styles.statusBadge} style={{ color: student.statusColor, backgroundColor: `color-mix(in srgb, ${student.statusColor} 10%, transparent)` }}>
                      {student.status}
                    </span>
                    {student.struggling && <div style={{ fontSize: '12px', color: 'var(--status-warning)', marginTop: '4px' }}>Low overall accuracy{student.weakNotes.length ? ` · Skills due: ${student.weakNotes.join(', ')}` : ' · No individual skills due for review'}</div>}
                  </td>
                  <td>
                    <ChevronRight size={20} color="var(--text-muted)" />
                  </td>
                </motion.tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
