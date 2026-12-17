import React, { useState, useEffect } from 'react';
import { useNavigate, useSearchParams } from 'react-router-dom';
import { ArrowLeft, Loader2, CheckCircle, Music } from 'lucide-react';
import { motion } from 'framer-motion';
import { Button } from '../components/Button';
import { Input } from '../components/Input';
import { apiClient } from '../api/client';
import { teacherApi, type ClassMember, type ClassroomItem } from '../api/classroom';
import styles from './CreateAssignment.module.css';

type Step = 'form' | 'processing' | 'success';

interface SongOption {
  id: string;
  title: string;
  artist?: string;
  difficulty?: string;
}

export function CreateAssignment() {
  const navigate = useNavigate();
  const [searchParams] = useSearchParams();
  const preselectedClassId = searchParams.get('classId') || '';

  const [step, setStep] = useState<Step>('form');
  const [error, setError] = useState('');

  // Form State
  const [title, setTitle] = useState('');
  const [targetClassId, setTargetClassId] = useState(preselectedClassId);
  const [members, setMembers] = useState<ClassMember[]>([]);
  const [studentId, setStudentId] = useState('');
  useEffect(() => {
    let active = true;
    setMembers([]);
    setStudentId('');
    if (targetClassId) teacherApi.getClassDetail(targetClassId)
      .then(data => { if (active) setMembers(data.members); })
      .catch(() => { if (active) setError('Unable to load the classroom roster.'); });
    return () => { active = false; };
  }, [targetClassId]);
  const [songId, setSongId] = useState('');
  const [targetPhase, setTargetPhase] = useState<number>(1);
  const [targetAccuracy, setTargetAccuracy] = useState<number>(85);
  const [dueDate, setDueDate] = useState('');
  const [instructions, setInstructions] = useState('');

  // Dropdown data
  const [classes, setClasses] = useState<ClassroomItem[]>([]);
  const [songs, setSongs] = useState<SongOption[]>([]);
  const [loadingDropdowns, setLoadingDropdowns] = useState(true);

  useEffect(() => {
    const fetchData = async () => {
      setLoadingDropdowns(true);
      try {
        const [clsData, songsRes] = await Promise.all([
          teacherApi.getClasses(),
          apiClient.get('/songs?limit=50'),
        ]);

        setClasses(clsData);
        if (clsData.length > 0 && !targetClassId) {
          setTargetClassId(clsData[0].id);
        }

        const songList = Array.isArray(songsRes.data) ? songsRes.data : songsRes.data.items || [];
        setSongs(songList);
        if (songList.length > 0) {
          setSongId(songList[0].id);
        }
      } catch (err) {
        console.error('Failed to load classes or songs:', err);
      } finally {
        setLoadingDropdowns(false);
      }
    };
    fetchData();
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!targetClassId || !songId) {
      setError('Please select a target classroom and a song.');
      return;
    }
    setError('');
    setStep('processing');
    
    try {
      await teacherApi.createAssignment({
        target_class_id: targetClassId,
        target_student_id: studentId || undefined,
        song_id: songId,
        title: title.trim() || undefined,
        instructions: instructions.trim() || undefined,
        target_phase: targetPhase,
        target_accuracy: targetAccuracy,
        due_date: dueDate || undefined,
      });
      setStep('success');
    } catch (err: any) {
      setError(err.response?.data?.detail || 'Failed to create assignment');
      setStep('form');
    }
  };

  return (
    <div className={styles.container}>
      <header className={styles.header}>
        <div className={styles.headerLeft}>
          <button className={styles.backBtn} onClick={() => navigate(-1)}>
            <ArrowLeft size={20} />
          </button>
          <div>
            <h1 className={styles.title}>Create Class Assignment</h1>
          </div>
        </div>
      </header>

      <div className={styles.card}>
        {step === 'form' && (
          <motion.form initial={{ opacity: 0 }} animate={{ opacity: 1 }} onSubmit={handleSubmit}>
            {error && <div className={styles.errorBanner}>{error}</div>}

            <div className={styles.formGrid}>
              {/* Classroom Selector */}
              <div className={styles.inputGroup}>
                <label className={styles.label}>Target Classroom *</label>
                {loadingDropdowns ? (
                  <div style={{ fontSize: '13px', color: 'var(--text-secondary)' }}>Loading classrooms...</div>
                ) : classes.length === 0 ? (
                  <select className={styles.select} disabled>
                    <option>No classrooms created yet</option>
                  </select>
                ) : (
                  <select
                    className={styles.select}
                    value={targetClassId}
                    onChange={(e) => setTargetClassId(e.target.value)}
                    required
                  >
                    {classes.map(c => (
                      <option key={c.id} value={c.id}>{c.name} ({c.students} students)</option>
                    ))}
                  </select>
                )}
              </div>

              <label className={styles.inputGroup}>
                <span className={styles.label}>Assign to</span>
                <select className={styles.select} value={studentId} onChange={event => setStudentId(event.target.value)}>
                  <option value="">Whole class</option>
                  {members.map(member => <option value={member.id} key={member.id}>{member.name}</option>)}
                </select>
              </label>
              {/* Song Selector */}
              <div className={styles.inputGroup}>
                <label className={styles.label}>Song from Melodix Library *</label>
                {loadingDropdowns ? (
                  <div style={{ fontSize: '13px', color: 'var(--text-secondary)' }}>Loading catalog...</div>
                ) : songs.length === 0 ? (
                  <select className={styles.select} disabled>
                    <option>No songs available</option>
                  </select>
                ) : (
                  <select
                    className={styles.select}
                    value={songId}
                    onChange={(e) => setSongId(e.target.value)}
                    required
                  >
                    {songs.map(s => (
                      <option key={s.id} value={s.id}>{s.title} {s.artist ? `by ${s.artist}` : ''}</option>
                    ))}
                  </select>
                )}
              </div>
            </div>

            <div className={styles.formGroup} style={{ marginTop: '16px' }}>
              <Input 
                label="Assignment Title (Optional override)" 
                placeholder="Leave blank to use song title..."
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            </div>

            <div className={styles.formGrid} style={{ marginTop: '16px' }}>
              {/* Target Phase */}
              <div className={styles.inputGroup}>
                <label className={styles.label}>Target Phase</label>
                <select
                  className={styles.select}
                  value={targetPhase}
                  onChange={(e) => setTargetPhase(Number(e.target.value))}
                >
                  <option value={1}>Phase 1: One Hand Melody</option>
                  <option value={2}>Phase 2: Chords</option>
                  <option value={3}>Phase 3: Two Hands + Chords</option>
                </select>
              </div>

              {/* Due Date */}
              <Input 
                label="Due Date (Optional)" 
                type="date"
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
              />
            </div>

            <div className={styles.formGroup} style={{ marginTop: '16px' }}>
              <label className={styles.label}>Teacher Instructions / Notes (Optional)</label>
              <textarea 
                className={styles.textarea}
                placeholder="Add practice tips, tempo focus, or dynamics notes..."
                value={instructions}
                onChange={(e) => setInstructions(e.target.value)}
              />
            </div>

            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '12px', marginTop: '24px' }}>
              <Button type="button" variant="ghost" onClick={() => navigate(-1)}>Cancel</Button>
              <Button type="submit" variant="primary" disabled={classes.length === 0 || songs.length === 0}>
                Create & Assign
              </Button>
            </div>
          </motion.form>
        )}

        {step === 'processing' && (
          <div style={{ textAlign: 'center', padding: '48px 0' }}>
            <Loader2 size={48} className="spin" color="var(--accent-primary)" />
            <h2 style={{ marginTop: '16px', fontSize: '18px' }}>Assigning to classroom...</h2>
          </div>
        )}

        {step === 'success' && (
          <div style={{ textAlign: 'center', padding: '48px 0' }}>
            <CheckCircle size={56} color="var(--status-success)" style={{ marginBottom: '16px' }} />
            <h2 style={{ fontSize: '24px', fontWeight: 600 }}>Assignment Created!</h2>
            <p style={{ color: 'var(--text-secondary)', marginTop: '8px', marginBottom: '24px' }}>
              {studentId ? 'Assigned to the selected student.' : 'Assigned to the whole class.'}
            </p>
            <Button variant="primary" onClick={() => navigate('/teacher/assignments')}>
              View Assignments
            </Button>
          </div>
        )}
      </div>
    </div>
  );
}
