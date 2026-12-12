import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { Upload as UploadIcon, FileAudio, Library, CheckCircle, ArrowRight, Loader2, ArrowLeft } from 'lucide-react';
import { motion } from 'framer-motion';
import { Button } from '../components/Button';
import { Input } from '../components/Input';
import { lessonsApi } from '../api/lessons';
import type { Lesson } from '../api/lessons';
import styles from './UploadLesson.module.css';

type Step = 'source' | 'details' | 'processing' | 'success';

export function UploadLesson() {
  const navigate = useNavigate();
  const [step, setStep] = useState<Step>('source');
  const [sourceType, setSourceType] = useState<'file' | 'library' | null>(null);
  const [libraryLessons, setLibraryLessons] = useState<Lesson[]>([]);
  const [selectedLessonId, setSelectedLessonId] = useState('');
  const [file, setFile] = useState<File | null>(null);

  useEffect(() => {
    lessonsApi.getTeacherLessons().then(data => setLibraryLessons(data.items)).catch(err => {
      console.error('Failed to load lesson library', err);
    });
  }, []);
  
  // Form State
  const [title, setTitle] = useState('');
  const [composer, setComposer] = useState('');
  const [category, setCategory] = useState('');
  const [duration, setDuration] = useState('5');
  const [level, setLevel] = useState<'BEGINNER'|'INTERMEDIATE'|'ADVANCED'>('BEGINNER');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [error, setError] = useState('');

  const handleNext = () => {
    if (step === 'source' && sourceType) {
      setStep('details');
    }
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (sourceType === 'library') {
      const lesson = libraryLessons.find(item => item.id === selectedLessonId);
      if (!lesson) return;
      setTitle(lesson.title);
      setStep('success');
      return;
    }
    if (!title || !composer) {
      setError('Please fill out all required fields.');
      return;
    }
    setError('');
    setIsSubmitting(true);
    setStep('processing');
    
    try {
      await lessonsApi.createLesson({
        title,
        genre: composer,
        category,
        difficulty: level,
        estimated_duration: parseInt(duration) || 5,
        is_published: true, // Auto publish for now, can be modified later
        visibility: 'PUBLIC'
      });
      
      // Simulate AI Processing time for UX
      setTimeout(() => {
        setStep('success');
        setIsSubmitting(false);
      }, 1500);
      
    } catch (err) {
      console.error(err);
      setError('Failed to create lesson. Please try again.');
      setStep('details');
      setIsSubmitting(false);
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
            <h1 className={styles.title}>Upload Lesson</h1>
          </div>
        </div>
      </header>

      <div className={styles.card}>
        {/* Progress Bar */}
        <div className={styles.progressTracker}>
          <div className={`${styles.stepDot} ${step === 'source' ? styles.activeDot : styles.completedDot}`} />
          <div className={`${styles.stepLine} ${step !== 'source' ? styles.completedLine : ''}`} />
          <div className={`${styles.stepDot} ${step === 'details' ? styles.activeDot : (step === 'processing' || step === 'success') ? styles.completedDot : ''}`} />
          <div className={`${styles.stepLine} ${(step === 'processing' || step === 'success') ? styles.completedLine : ''}`} />
          <div className={`${styles.stepDot} ${step === 'success' ? styles.completedDot : ''}`} />
        </div>

        {/* Step 1: Source */}
        {step === 'source' && (
          <motion.div initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
            <h2 className={styles.stepTitle}>Select Source</h2>
            <div className={styles.sourceOptions}>
              <div 
                className={`${styles.sourceBox} ${sourceType === 'file' ? styles.selectedBox : ''}`}
                onClick={() => setSourceType('file')}
              >
                <FileAudio size={32} />
                <h3>Upload File</h3>
                <p>PDF, MIDI, or MusicXML</p>
              </div>
              <div
                className={`${styles.sourceBox} ${sourceType === 'library' ? styles.selectedBox : ''}`}
                onClick={() => setSourceType('library')}
              >
                <Library size={32} />
                <h3>Choose from Library</h3>
                <p>Use a lesson already in your library</p>
              </div>
            </div>
            <div className={styles.footer}>
              <Button variant="primary" disabled={!sourceType || (sourceType === 'library' && !libraryLessons.length)} onClick={handleNext}>
                Continue <ArrowRight size={16} style={{ marginLeft: '8px' }} />
              </Button>
            </div>
          </motion.div>
        )}

        {/* Step 2: Details */}
        {step === 'details' && (
          <motion.form initial={{ opacity: 0 }} animate={{ opacity: 1 }} onSubmit={handleSubmit}>
            <h2 className={styles.stepTitle}>Lesson Details</h2>
            {error && <div className={styles.errorBanner}>{error}</div>}
            
            {sourceType === 'library' && (
              <div className={styles.inputGroup}>
                <label className={styles.label} htmlFor="library-lesson">Lesson from your library</label>
                <select id="library-lesson" className={styles.select} value={selectedLessonId} onChange={e => setSelectedLessonId(e.target.value)} required>
                  <option value="">Select a lesson</option>
                  {libraryLessons.map(lesson => <option key={lesson.id} value={lesson.id}>{lesson.title}</option>)}
                </select>
                {!libraryLessons.length && <p className={styles.mutedText}>Your lesson library is empty.</p>}
              </div>
            )}
            
            {sourceType === 'file' && (
              <label className={styles.fileDrop}>
                <UploadIcon size={24} color="var(--text-muted)" />
                <p>{file?.name || 'Choose a PDF, MIDI, or MusicXML file'}</p>
                <input type="file" accept=".pdf,.mid,.midi,.musicxml,.xml" onChange={e => setFile(e.target.files?.[0] || null)} required />
              </label>
            )}

            {sourceType === 'file' && <div className={styles.formGrid}>
              <Input 
                label="Lesson Title" 
                value={title} 
                onChange={(e) => setTitle(e.target.value)} 
                required 
              />
              <Input 
                label="Composer / Artist" 
                value={composer} 
                onChange={(e) => setComposer(e.target.value)} 
                required 
              />
            </div>}
            
            {sourceType === 'file' && <div className={styles.formGrid}>
              <Input 
                label="Category" 
                placeholder="e.g. Classical, Theory, Exercises"
                value={category} 
                onChange={(e) => setCategory(e.target.value)} 
              />
              <Input 
                label="Estimated Duration (min)" 
                type="number"
                value={duration} 
                onChange={(e) => setDuration(e.target.value)} 
              />
            </div>}

            {sourceType === 'file' && <div className={styles.inputGroup}>
              <label className={styles.label}>Difficulty Level</label>
              <select className={styles.select} value={level} onChange={(e) => setLevel(e.target.value as any)}>
                <option value="BEGINNER">Beginner</option>
                <option value="INTERMEDIATE">Intermediate</option>
                <option value="ADVANCED">Advanced</option>
              </select>
            </div>}

            <div className={styles.footer}>
              <Button variant="ghost" type="button" onClick={() => setStep('source')} disabled={isSubmitting}>Back</Button>
              <Button variant="primary" type="submit" disabled={isSubmitting || (sourceType === 'library' && !selectedLessonId)}>{sourceType === 'library' ? 'Use Lesson' : 'Upload & Process'}</Button>
            </div>
          </motion.form>
        )}

        {/* Step 3: Processing */}
        {step === 'processing' && (
          <motion.div className={styles.processingState} initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
            <Loader2 size={48} className={styles.spinner} color="var(--accent-primary)" />
            <h2 className={styles.stepTitle}>Melodix AI is Processing...</h2>
            <p className={styles.mutedText}>Analyzing notes, tempo, and generating fingering suggestions.</p>
          </motion.div>
        )}

        {/* Step 4: Success */}
        {step === 'success' && (
          <motion.div className={styles.successState} initial={{ scale: 0.9, opacity: 0 }} animate={{ scale: 1, opacity: 1 }}>
            <CheckCircle size={64} color="var(--status-success)" style={{ marginBottom: '16px' }} />
            <h2 className={styles.stepTitle}>{sourceType === 'library' ? 'Lesson Selected' : 'Lesson Ready!'}</h2>
            <p className={styles.mutedText}>{sourceType === 'library' ? `“${title}” is ready to assign.` : `“${title}” has been added to your library.`}</p>
            <div className={styles.successActions}>
              <Button variant="secondary" onClick={() => navigate('/teacher/assignments/create')}>Assign to Class</Button>
              <Button variant="primary" onClick={() => navigate('/teacher/lessons')}>Back to Library</Button>
            </div>
          </motion.div>
        )}
      </div>
    </div>
  );
}
