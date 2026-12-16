import React, { useState, useEffect } from 'react';
import { useParams, useNavigate } from 'react-router-dom';
import {
  ArrowLeft, Plus, Users, BookOpen, Trash2, RefreshCw,
  Copy, Check, UserPlus, X, Edit3, Loader2
} from 'lucide-react';
import { motion } from 'framer-motion';
import { Button } from '../components/Button';
import { teacherApi, type ClassDetail as ClassDetailType } from '../api/classroom';
import styles from './ClassDetail.module.css';

export function ClassDetail() {
  const { id } = useParams<{ id: string }>();
  const navigate = useNavigate();
  const [cls, setCls] = useState<ClassDetailType | null>(null);
  const [isLoading, setIsLoading] = useState(true);
  const [copied, setCopied] = useState(false);

  // Add Student Modal
  const [showAddModal, setShowAddModal] = useState(false);
  const [studentInput, setStudentInput] = useState('');
  const [addingStudent, setAddingStudent] = useState(false);
  const [addError, setAddError] = useState<string | null>(null);

  // Edit Class Modal
  const [showEditModal, setShowEditModal] = useState(false);
  const [editName, setEditName] = useState('');
  const [editDesc, setEditDesc] = useState('');
  const [editLevel, setEditLevel] = useState('All Levels');

  const fetchClass = async () => {
    if (!id) return;
    setIsLoading(true);
    try {
      const data = await teacherApi.getClassDetail(id);
      setCls(data);
      setEditName(data.name);
      setEditDesc(data.description);
      setEditLevel(data.level || 'All Levels');
    } catch (err) {
      console.error('Failed to fetch class details:', err);
    } finally {
      setIsLoading(false);
    }
  };

  useEffect(() => {
    fetchClass();
  }, [id]);

  const handleCopyCode = () => {
    if (!cls?.join_code) return;
    navigator.clipboard.writeText(cls.join_code);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const handleRegenerateCode = async () => {
    if (!id || !window.confirm('Regenerate join code? The old code will immediately stop working.')) return;
    try {
      const res = await teacherApi.regenerateJoinCode(id);
      setCls(prev => prev ? { ...prev, join_code: res.join_code } : null);
    } catch (err) {
      alert('Failed to regenerate code');
    }
  };

  const handleToggleCode = async () => {
    if (!id || !cls) return;
    try {
      const res = await teacherApi.toggleJoinCode(id, !cls.join_code_enabled);
      setCls(prev => prev ? { ...prev, join_code_enabled: res.join_code_enabled } : null);
    } catch (err) {
      alert('Failed to toggle code status');
    }
  };

  const handleAddStudent = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !studentInput.trim()) return;

    try {
      setAddingStudent(true);
      setAddError(null);
      await teacherApi.addStudentToClass(id, { email_or_username: studentInput.trim() });
      setShowAddModal(false);
      setStudentInput('');
      await fetchClass();
    } catch (err: any) {
      setAddError(err.response?.data?.detail || 'Failed to add student. User not found.');
    } finally {
      setAddingStudent(false);
    }
  };

  const handleRemoveStudent = async (studentId: string, studentName: string) => {
    if (!id || !window.confirm(`Remove ${studentName} from this classroom?`)) return;
    try {
      await teacherApi.removeStudentFromClass(id, studentId);
      await fetchClass();
    } catch (err) {
      alert('Failed to remove student');
    }
  };

  const handleUpdateClass = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!id || !editName.trim()) return;
    try {
      await teacherApi.updateClass(id, {
        name: editName.trim(),
        description: editDesc.trim(),
        level: editLevel
      });
      setShowEditModal(false);
      await fetchClass();
    } catch (err) {
      alert('Failed to update class');
    }
  };

  const handleDeleteClass = async () => {
    if (!window.confirm('Archive this classroom? Students will lose access, but submission history will be kept.')) {
      return;
    }
    if (!id || !window.confirm(`Are you sure you want to delete "${cls?.name}"? All assignments and rosters will be removed.`)) return;
    try {
      await teacherApi.deleteClass(id);
      navigate('/teacher/classes');
    } catch (err) {
      alert('Failed to delete class');
    }
  };

  if (isLoading) {
    return (
      <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', height: '60vh' }}>
        <Loader2 size={32} className="spin" color="var(--accent-primary)" />
      </div>
    );
  }

  if (!cls) {
    return (
      <div style={{ padding: '40px', textAlign: 'center', color: 'var(--text-secondary)' }}>
        <h2>Classroom not found</h2>
        <Button variant="secondary" onClick={() => navigate('/teacher/classes')} style={{ marginTop: '16px' }}>
          Back to Classes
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
          <button className={styles.backBtn} onClick={() => navigate('/teacher/classes')}>
            <ArrowLeft size={20} />
          </button>
          <div>
            <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
              <h1 className={styles.name}>{cls.name}</h1>
              <button
                onClick={() => setShowEditModal(true)}
                style={{ background: 'none', border: 'none', color: '#888', cursor: 'pointer', padding: '4px' }}
                title="Edit class details"
              >
                <Edit3 size={16} />
              </button>
            </div>
            <p className={styles.meta}>
              {cls.students} Students • Level: <strong style={{ color: '#ddd' }}>{cls.level || 'All Levels'}</strong>
            </p>
          </div>
        </div>
        <div className={styles.headerActions} style={{ display: 'flex', gap: '8px' }}>
          <Button variant="secondary" onClick={() => setShowAddModal(true)} style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <UserPlus size={16} /> Add Student
          </Button>
          <Button variant="primary" onClick={() => navigate(`/teacher/assignments/create?classId=${cls.id}`)} style={{ display: 'flex', alignItems: 'center', gap: '6px' }}>
            <Plus size={16} /> New Assignment
          </Button>
        </div>
      </header>

      {/* Classroom Code Banner */}
      <div style={{
        background: 'rgba(255,255,255,0.02)', border: '1px solid rgba(255,255,255,0.08)',
        borderRadius: '12px', padding: '16px 20px', marginBottom: '24px',
        display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '12px'
      }}>
        <div>
          <div style={{ fontSize: '12px', color: '#888', textTransform: 'uppercase', letterSpacing: '1px' }}>
            Student Join Code
          </div>
          <div style={{ display: 'flex', alignItems: 'center', gap: '12px', marginTop: '4px' }}>
            <span style={{
              fontSize: '22px', fontWeight: 'bold', letterSpacing: '3px',
              color: cls.join_code_enabled ? '#6366f1' : '#71717a'
            }}>
              {cls.join_code || 'NONE'}
            </span>
            {cls.join_code && (
              <button
                onClick={handleCopyCode}
                style={{
                  background: 'rgba(255,255,255,0.08)', border: 'none', borderRadius: '6px',
                  padding: '6px 12px', color: '#ddd', cursor: 'pointer', display: 'flex',
                  alignItems: 'center', gap: '6px', fontSize: '12px'
                }}
              >
                {copied ? <Check size={14} color="#22c55e" /> : <Copy size={14} />}
                {copied ? 'Copied!' : 'Copy Code'}
              </button>
            )}
          </div>
        </div>

        <div style={{ display: 'flex', alignItems: 'center', gap: '10px' }}>
          <button
            onClick={handleRegenerateCode}
            style={{
              background: 'none', border: '1px solid #3f3f46', borderRadius: '6px',
              padding: '6px 12px', color: '#aaa', cursor: 'pointer', display: 'flex',
              alignItems: 'center', gap: '6px', fontSize: '12px'
            }}
          >
            <RefreshCw size={13} /> Regenerate
          </button>
          <button
            onClick={handleToggleCode}
            style={{
              background: cls.join_code_enabled ? 'rgba(239, 68, 68, 0.1)' : 'rgba(34, 197, 94, 0.1)',
              border: `1px solid ${cls.join_code_enabled ? 'rgba(239, 68, 68, 0.3)' : 'rgba(34, 197, 94, 0.3)'}`,
              borderRadius: '6px', padding: '6px 12px',
              color: cls.join_code_enabled ? '#ef4444' : '#22c55e',
              cursor: 'pointer', fontSize: '12px', fontWeight: 500
            }}
          >
            {cls.join_code_enabled ? 'Disable Code' : 'Enable Code'}
          </button>
        </div>
      </div>

      <div className={styles.content}>
        {/* Left Column: Student Roster */}
        <div className={styles.mainCol}>
          <section className={styles.section}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px' }}>
              <h2 className={styles.sectionTitle} style={{ margin: 0 }}>Enrolled Students ({cls.members.length})</h2>
              <button
                onClick={() => setShowAddModal(true)}
                style={{ background: 'none', border: 'none', color: '#6366f1', cursor: 'pointer', fontSize: '13px', display: 'flex', alignItems: 'center', gap: '4px' }}
              >
                <Plus size={14} /> Add by Email
              </button>
            </div>

            <div className={styles.card}>
              {cls.members.length === 0 ? (
                <div className={styles.emptyState}>
                  <Users size={32} color="var(--text-muted)" style={{ marginBottom: '12px' }} />
                  <p>No students enrolled yet.</p>
                  <p style={{ fontSize: '12px', color: '#888' }}>Share code <strong>{cls.join_code}</strong> or invite by email.</p>
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '8px' }}>
                  {cls.members.map(m => (
                    <div 
                      key={m.id}
                      style={{
                        display: 'flex', alignItems: 'center', justifyContent: 'space-between',
                        padding: '12px 16px', borderRadius: '8px',
                        background: 'rgba(255,255,255,0.02)', border: '1px solid var(--border-color)'
                      }}
                    >
                      <div
                        onClick={() => navigate(`/teacher/students/${m.id}`)}
                        style={{ display: 'flex', alignItems: 'center', gap: '12px', cursor: 'pointer', flex: 1 }}
                      >
                        <div style={{
                          width: '32px', height: '32px', borderRadius: '50%',
                          background: 'var(--accent-primary)', color: 'var(--text-on-accent)',
                          display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 700
                        }}>
                          {m.avatar}
                        </div>
                        <div>
                          <div style={{ fontWeight: 600 }}>{m.name}</div>
                          <div style={{ fontSize: '12px', color: 'var(--text-secondary)' }}>{m.email}</div>
                        </div>
                      </div>

                      <div style={{ display: 'flex', alignItems: 'center', gap: '16px' }}>
                        <div style={{ textAlign: 'right', fontSize: '12px', color: '#888' }}>
                          <div><strong style={{ color: m.statusColor }}>{m.status}</strong>{m.struggling && <> · Low overall accuracy{m.weakNotes?.length ? ` · Skills due: ${m.weakNotes.join(', ')}` : ' · No individual skills due for review'}</>}</div>
                          <div>Acc: <strong>{m.accuracy}</strong></div>
                          <div>Last active: {m.lastActive}</div>
                        </div>
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            handleRemoveStudent(m.id, m.name);
                          }}
                          style={{
                            background: 'none', border: 'none', color: '#ef4444',
                            cursor: 'pointer', padding: '6px', opacity: 0.7
                          }}
                          title="Remove student from class"
                        >
                          <Trash2 size={16} />
                        </button>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>
        </div>

        {/* Right Column: Assignments in this Class */}
        <div className={styles.sideCol}>
          <section className={styles.section}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '14px' }}>
              <h2 className={styles.sectionTitle} style={{ margin: 0 }}>Class Assignments ({cls.assignments.length})</h2>
              <button
                onClick={() => navigate(`/teacher/assignments/create?classId=${cls.id}`)}
                style={{ background: 'none', border: 'none', color: '#6366f1', cursor: 'pointer', fontSize: '13px', display: 'flex', alignItems: 'center', gap: '4px' }}
              >
                <Plus size={14} /> New
              </button>
            </div>

            <div className={styles.card}>
              {cls.assignments.length === 0 ? (
                <div className={styles.emptyState}>
                  <BookOpen size={32} color="var(--text-muted)" style={{ marginBottom: '12px' }} />
                  <p>No assignments posted yet.</p>
                  <Button variant="secondary" style={{ marginTop: '16px' }} onClick={() => navigate(`/teacher/assignments/create?classId=${cls.id}`)}>
                    Create Assignment
                  </Button>
                </div>
              ) : (
                <div style={{ display: 'flex', flexDirection: 'column', gap: '10px' }}>
                  {cls.assignments.map(a => (
                    <div
                      key={a.id}
                      style={{
                        padding: '12px 14px', borderRadius: '8px', background: 'rgba(255,255,255,0.02)',
                        border: '1px solid #333'
                      }}
                    >
                      <div style={{ fontWeight: 600, fontSize: '14px', color: '#fff' }}>{a.title}</div>
                      <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: '12px', color: '#888', marginTop: '6px' }}>
                        <span>Phase {a.target_phase || 1}</span>
                        <span>{a.submissions_count || 0} Submissions</span>
                      </div>
                      {a.due_date && (
                        <div style={{ fontSize: '11px', color: '#aaa', marginTop: '4px' }}>Due: {a.due_date}</div>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>
          </section>

          {/* Destructive Zone */}
          <div style={{ marginTop: '24px', padding: '16px', borderRadius: '8px', border: '1px solid rgba(239, 68, 68, 0.2)', background: 'rgba(239, 68, 68, 0.02)' }}>
            <div style={{ fontSize: '13px', fontWeight: 600, color: '#ef4444', marginBottom: '4px' }}>Danger Zone</div>
            <p style={{ fontSize: '12px', color: '#888', margin: '0 0 12px 0' }}>Permanently remove this classroom, assignments, and roster records.</p>
            <button
              onClick={handleDeleteClass}
              style={{
                background: 'rgba(239, 68, 68, 0.1)', border: '1px solid #ef4444',
                color: '#ef4444', borderRadius: '6px', padding: '6px 12px', fontSize: '12px',
                fontWeight: 600, cursor: 'pointer', display: 'flex', alignItems: 'center', gap: '6px'
              }}
            >
              <Trash2 size={13} /> Delete Classroom
            </button>
          </div>
        </div>
      </div>

      {/* Add Student Modal */}
      {showAddModal && (
        <div style={{
          position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
          background: 'rgba(0,0,0,0.7)', display: 'flex', alignItems: 'center', justifyContent: 'center',
          zIndex: 1000
        }}>
          <div style={{
            background: '#18181b', borderRadius: '12px', padding: '24px', width: '100%', maxWidth: '400px',
            border: '1px solid #333'
          }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '16px' }}>
              <h2 style={{ fontSize: '18px', fontWeight: 600 }}>Enroll Student</h2>
              <button onClick={() => setShowAddModal(false)} style={{ background: 'none', border: 'none', color: '#888', cursor: 'pointer' }}>
                <X size={20} />
              </button>
            </div>

            <form onSubmit={handleAddStudent}>
              <div style={{ marginBottom: '16px' }}>
                <label style={{ display: 'block', fontSize: '13px', color: '#aaa', marginBottom: '6px' }}>
                  Student Email or Full Name
                </label>
                <input
                  type="text"
                  value={studentInput}
                  onChange={(e) => setStudentInput(e.target.value)}
                  placeholder="student@example.com"
                  required
                  style={{
                    width: '100%', padding: '10px 12px', borderRadius: '8px',
                    background: '#27272a', border: '1px solid #3f3f46', color: '#fff',
                    fontSize: '14px'
                  }}
                  autoFocus
                />
              </div>

              {addError && (
                <div style={{ color: '#ef4444', fontSize: '13px', marginBottom: '16px' }}>
                  {addError}
                </div>
              )}

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
                <button
                  type="button"
                  onClick={() => setShowAddModal(false)}
                  style={{ padding: '8px 16px', borderRadius: '6px', background: '#27272a', border: 'none', color: '#ddd', cursor: 'pointer' }}
                >
                  Cancel
                </button>
                <Button variant="primary" type="submit" disabled={addingStudent}>
                  {addingStudent ? 'Adding...' : 'Add to Class'}
                </Button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Edit Class Modal */}
      {showEditModal && (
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
              <h2 style={{ fontSize: '18px', fontWeight: 600 }}>Edit Classroom</h2>
              <button onClick={() => setShowEditModal(false)} style={{ background: 'none', border: 'none', color: '#888', cursor: 'pointer' }}>
                <X size={20} />
              </button>
            </div>

            <form onSubmit={handleUpdateClass}>
              <div style={{ marginBottom: '14px' }}>
                <label style={{ display: 'block', fontSize: '13px', color: '#aaa', marginBottom: '6px' }}>Class Name</label>
                <input
                  type="text"
                  value={editName}
                  onChange={(e) => setEditName(e.target.value)}
                  required
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', background: '#27272a', border: '1px solid #3f3f46', color: '#fff' }}
                />
              </div>

              <div style={{ marginBottom: '14px' }}>
                <label style={{ display: 'block', fontSize: '13px', color: '#aaa', marginBottom: '6px' }}>Description</label>
                <textarea
                  value={editDesc}
                  onChange={(e) => setEditDesc(e.target.value)}
                  rows={3}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', background: '#27272a', border: '1px solid #3f3f46', color: '#fff', resize: 'vertical' }}
                />
              </div>

              <div style={{ marginBottom: '18px' }}>
                <label style={{ display: 'block', fontSize: '13px', color: '#aaa', marginBottom: '6px' }}>Level</label>
                <select
                  value={editLevel}
                  onChange={(e) => setEditLevel(e.target.value)}
                  style={{ width: '100%', padding: '8px 12px', borderRadius: '6px', background: '#27272a', border: '1px solid #3f3f46', color: '#fff' }}
                >
                  <option value="All Levels">All Levels</option>
                  <option value="Beginner">Beginner</option>
                  <option value="Intermediate">Intermediate</option>
                  <option value="Advanced">Advanced</option>
                </select>
              </div>

              <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '8px' }}>
                <button
                  type="button"
                  onClick={() => setShowEditModal(false)}
                  style={{ padding: '8px 16px', borderRadius: '6px', background: '#27272a', border: 'none', color: '#ddd', cursor: 'pointer' }}
                >
                  Cancel
                </button>
                <Button variant="primary" type="submit">Save Changes</Button>
              </div>
            </form>
          </div>
        </div>
      )}
    </motion.div>
  );
}
