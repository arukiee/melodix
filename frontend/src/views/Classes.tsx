import React, { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { Plus, Search, Filter, Layers, Loader2, Copy, Check, X } from 'lucide-react';
import { motion } from 'framer-motion';
import { Button } from '../components/Button';
import { teacherApi, type ClassroomItem } from '../api/classroom';
import styles from './Classes.module.css';

export function Classes() {
  const navigate = useNavigate();
  const [classes, setClasses] = useState<ClassroomItem[]>([]);
  const [search, setSearch] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  // Create Modal state
  const [showModal, setShowModal] = useState(false);
  const [name, setName] = useState('');
  const [description, setDescription] = useState('');
  const [level, setLevel] = useState('All Levels');
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<string | null>(null);

  const fetchClasses = async () => {
    setIsLoading(true);
    try {
      const data = await teacherApi.getClasses();
      setClasses(data);
    } catch (err) {
      console.error('Failed to fetch classes:', err);
      setLoadError('Classrooms could not be loaded. Please try again.');
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchClasses();
  }, []);

  const handleCreateClass = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;

    try {
      setCreating(true);
      setCreateError(null);
      const newClass = await teacherApi.createClass({
        name: name.trim(),
        description: description.trim() || undefined,
        level: level || undefined,
      });
      setClasses(prev => [newClass, ...prev]);
      setShowModal(false);
      setName('');
      setDescription('');
      setLevel('All Levels');
    } catch (err: any) {
      setCreateError(err.response?.data?.detail || 'Failed to create classroom');
    } finally {
      setCreating(false);
    }
  };

  const copyCode = (code?: string, id?: string) => {
    if (!code) return;
    navigator.clipboard.writeText(code);
    if (id) {
      setCopiedId(id);
      setTimeout(() => setCopiedId(null), 2000);
    }
  };

  const filteredClasses = classes.filter(c =>
    c.name.toLowerCase().includes(search.toLowerCase()) ||
    (c.join_code && c.join_code.toLowerCase().includes(search.toLowerCase()))
  );

  return (
    <motion.div 
      className={styles.container}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
    >
      <header className={styles.header}>
        <div>
          <h1 className={styles.title}>Classrooms</h1>
          <p className={styles.subtitle}>Manage student groups, view join codes, and assign repertoire.</p>
        </div>
        <Button variant="primary" style={{ display: 'flex', alignItems: 'center', gap: '8px' }} onClick={() => setShowModal(true)}>
          <Plus size={16} /> Create Classroom
        </Button>
      </header>

      <div className={styles.toolbar}>
        <div className={styles.searchBox}>
          <Search size={18} className={styles.searchIcon} />
          <input 
            type="text" 
            placeholder="Search classes or join code..." 
            className={styles.searchInput}
            value={search}
            onChange={(e) => setSearch(e.target.value)}
          />
        </div>
      </div>

      <div className={styles.tableContainer}>
        {isLoading ? (
          <div style={{ textAlign: 'center', padding: '40px' }}>
            <Loader2 size={28} className="spin" color="var(--accent-primary)" />
          </div>
        ) : loadError ? (
          <div style={{ textAlign: 'center', padding: '40px', color: '#ef4444' }}>{loadError}</div>
        ) : filteredClasses.length === 0 ? (
          <div style={{ textAlign: 'center', padding: '40px', color: 'var(--text-secondary)' }}>
            <p>No classes found. Click "Create Classroom" to set up your first class.</p>
          </div>
        ) : (
          <table className={styles.premiumTable}>
            <thead>
              <tr>
                <th>Class Name</th>
                <th>Join Code</th>
                <th>Level</th>
                <th>Students</th>
                <th>Avg Accuracy</th>
                <th>Avg Practice Time</th>
                <th>Active Assignments</th>
              </tr>
            </thead>
            <tbody>
              {filteredClasses.map(cls => (
                <tr key={cls.id} onClick={() => navigate(`/teacher/classes/${cls.id}`)} style={{ cursor: 'pointer' }}>
                  <td>
                    <div className={styles.classCell}>
                      <div className={styles.classIcon}>
                        <Layers size={18} />
                      </div>
                      <div>
                        <span className={styles.className}>{cls.name}</span>
                        {cls.description && (
                          <div style={{ fontSize: '11px', color: '#888', marginTop: '2px', maxWidth: '240px', overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' }}>
                            {cls.description}
                          </div>
                        )}
                      </div>
                    </div>
                  </td>
                  <td>
                    {cls.join_code ? (
                      <button
                        onClick={(e) => {
                          e.stopPropagation();
                          copyCode(cls.join_code, cls.id);
                        }}
                        style={{
                          background: 'rgba(255,255,255,0.06)',
                          border: '1px solid rgba(255,255,255,0.12)',
                          borderRadius: '6px',
                          padding: '4px 8px',
                          color: cls.join_code_enabled ? '#818cf8' : '#71717a',
                          fontWeight: 'bold',
                          letterSpacing: '1px',
                          display: 'inline-flex',
                          alignItems: 'center',
                          gap: '6px',
                          cursor: 'pointer'
                        }}
                        title={cls.join_code_enabled ? "Click to copy code" : "Join code disabled"}
                      >
                        {cls.join_code}
                        {copiedId === cls.id ? <Check size={12} color="#22c55e" /> : <Copy size={12} />}
                      </button>
                    ) : (
                      <span className={styles.mutedText}>--</span>
                    )}
                  </td>
                  <td>
                    <span style={{ fontSize: '12px', color: '#aaa', textTransform: 'capitalize' }}>
                      {cls.level || 'All'}
                    </span>
                  </td>
                  <td>{cls.students}</td>
                  <td>{cls.avgAccuracy}</td>
                  <td>{cls.avgPractice}</td>
                  <td>
                    {cls.pendingAssignments > 0 ? (
                      <span className={styles.assignmentBadge}>{cls.pendingAssignments} Active</span>
                    ) : (
                      <span className={styles.mutedText}>None</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>

      {/* Create Classroom Modal */}
      {showModal && (
        <div style={{
          position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
          background: 'rgba(0,0,0,0.7)', display: 'flex', alignItems: 'center', justifyContent: 'center',
          zIndex: 1000
        }}>
          <div style={{
            background: '#18181b', borderRadius: '12px', padding: '24px', width: '100%', maxWidth: '440px',
            border: '1px solid #333'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <h2 style={{ fontSize: '18px', fontWeight: 600 }}>Create New Classroom</h2>
              <button
                onClick={() => setShowModal(false)}
                style={{ background: 'none', border: 'none', color: '#888', cursor: 'pointer' }}
              >
                <X size={20} />
              </button>
            </div>

            <form onSubmit={handleCreateClass}>
              <div style={{ marginBottom: '14px' }}>
                <label style={{ display: 'block', fontSize: '13px', color: '#aaa', marginBottom: '6px' }}>
                  Classroom Name *
                </label>
                <input
                  type="text"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="e.g. Intermediate Piano Batch A"
                  required
                  style={{
                    width: '100%', padding: '10px 12px', borderRadius: '8px',
                    background: '#27272a', border: '1px solid #3f3f46', color: '#fff',
                    fontSize: '14px'
                  }}
                  autoFocus
                />
              </div>

              <div style={{ marginBottom: '14px' }}>
                <label style={{ display: 'block', fontSize: '13px', color: '#aaa', marginBottom: '6px' }}>
                  Description (optional)
                </label>
                <textarea
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="Focus areas, goals, or schedule..."
                  rows={3}
                  style={{
                    width: '100%', padding: '10px 12px', borderRadius: '8px',
                    background: '#27272a', border: '1px solid #3f3f46', color: '#fff',
                    fontSize: '14px', resize: 'vertical'
                  }}
                />
              </div>

              <div style={{ marginBottom: '18px' }}>
                <label style={{ display: 'block', fontSize: '13px', color: '#aaa', marginBottom: '6px' }}>
                  Target Level
                </label>
                <select
                  value={level}
                  onChange={(e) => setLevel(e.target.value)}
                  style={{
                    width: '100%', padding: '10px 12px', borderRadius: '8px',
                    background: '#27272a', border: '1px solid #3f3f46', color: '#fff',
                    fontSize: '14px'
                  }}
                >
                  <option value="All Levels">All Levels</option>
                  <option value="Beginner">Beginner</option>
                  <option value="Intermediate">Intermediate</option>
                  <option value="Advanced">Advanced</option>
                </select>
              </div>

              {createError && (
                <div style={{ color: '#ef4444', fontSize: '13px', marginBottom: '16px' }}>
                  {createError}
                </div>
              )}

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
                <button
                  type="button"
                  onClick={() => setShowModal(false)}
                  style={{
                    padding: '8px 16px', borderRadius: '6px', background: '#27272a',
                    border: 'none', color: '#ddd', cursor: 'pointer'
                  }}
                >
                  Cancel
                </button>
                <Button
                  variant="primary"
                  type="submit"
                  disabled={creating || !name.trim()}
                  style={{ opacity: creating || !name.trim() ? 0.6 : 1 }}
                >
                  {creating ? 'Creating...' : 'Create Classroom'}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </motion.div>
  );
}
