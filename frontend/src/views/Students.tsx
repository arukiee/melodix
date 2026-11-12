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
}

export function Students() {
  const navigate = useNavigate();
  const [search, setSearch] = useState('');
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

  const filteredStudents = students.filter(s => s.name.toLowerCase().includes(search.toLowerCase()));

  return (
    <div className={styles.container}>
      <header className={styles.header}>
        <div>
          <h1 className={styles.title}>All Students</h1>
          <p className={styles.subtitle}>Manage your roster and track progress.</p>
        </div>
        <Button variant="primary" onClick={() => navigate('/friends')}>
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
        <Button variant="secondary">
          <Filter size={16} style={{ marginRight: '8px' }} />
          Filter
        </Button>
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
            <h3>No students found</h3>
            <p>Try adjusting your search filters.</p>
          </div>
        ) : (
          <table className={styles.premiumTable}>
            <thead>
              <tr>
                <th>Student</th>
                <th>Current Lesson</th>
                <th>Practice Time (Week)</th>
                <th>Avg Accuracy</th>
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
