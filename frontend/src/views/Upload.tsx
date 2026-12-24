import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { UploadCloud } from 'lucide-react';
import { motion } from 'framer-motion';
import { Button } from '../components/Button';
import styles from './Upload.module.css';
import { importSongFile } from '../api/audio';
import { importJobsApi } from '../api/importJobs';
import { RecentConversions } from '../components/Upload/RecentConversions';

export function Upload() {
  const navigate = useNavigate();
  const picker = React.useRef<HTMLInputElement>(null);
  const browse = (accept: string) => {
    if (!picker.current) return;
    picker.current.accept = accept;
    picker.current.click();
  };
  const [piano, setPiano] = useState(false);
  const [dragActive, setDragActive] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [startedJob, setStartedJob] = useState<string | null>(null);
  const [jobsVersion, setJobsVersion] = useState(0);

  const handleDrag = (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    if (e.type === 'dragenter' || e.type === 'dragover') {
      setDragActive(true);
    } else if (e.type === 'dragleave') {
      setDragActive(false);
    }
  };

  const handleDrop = async (e: React.DragEvent) => {
    e.preventDefault();
    e.stopPropagation();
    setDragActive(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      await handleFileUpload(e.dataTransfer.files[0]);
    }
  };

  const handleFileInput = async (e: React.ChangeEvent<HTMLInputElement>) => {
    if (e.target.files && e.target.files[0]) {
      const file = e.target.files[0];
      e.target.value = '';
      await handleFileUpload(file);
    }
  };

  const handleFileUpload = async (file: File) => {
    try {
      setIsUploading(true);
      setError(null);
      if (/\.(mp3|wav|flac|ogg|m4a)$/i.test(file.name)) {
        // Recordings convert in the background; the list below follows the job and opens the song.
        const job = await importJobsApi.start(file, piano);
        setStartedJob(job.job_id);
        setJobsVersion(version => version + 1);
        return;
      }
      const res = await importSongFile(file, piano);
      navigate(`/studio/${res.song_id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Upload failed.');
    } finally {
      setIsUploading(false);
    }
  };

  return (
    <motion.div 
      className={styles.upload}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4 }}
    >
      <header className={styles.header}>
        <h1 className={styles.title}>Learn Any Song</h1>
      </header>

      <div 
        className={`${styles.uploadCard} ${dragActive ? styles.dragActive : ''}`}
        onDragEnter={handleDrag}
        onDragLeave={handleDrag}
        onDragOver={handleDrag}
        onDrop={handleDrop}
      >
        <UploadCloud size={48} className={styles.uploadIcon} />
        <h3 className={styles.uploadTitle}>Drag & drop your file here</h3>
        <p className={styles.uploadDesc}>
          {isUploading
            ? 'Uploading…'
            : 'Use audio you have permission to use. Melodix finds the notes, you check them, and the song becomes a step-by-step learning program. A recording can miss notes or rests; MIDI is more exact.'}
        </p>
        
        <label>
          <input type="checkbox" checked={piano} disabled={isUploading}
            onChange={e => setPiano(e.target.checked)} />
          Piano-only recording · Keep chords
        </label>
        <input 
          type="file" 
          ref={picker}
          style={{ display: 'none' }} 
          onChange={handleFileInput}
          accept=".mid,.midi,.xml,.musicxml,.mp3,.wav,.flac,.ogg,.m4a"
        />
        <div className={styles.fileChoices}>
          <Button variant="secondary" onClick={() => browse('.mp3,.wav,.flac,.ogg,.m4a')} disabled={isUploading}>
            Preview recording
          </Button>
          <Button variant="secondary" onClick={() => browse('.mid,.midi,.xml,.musicxml')} disabled={isUploading}>
            Import MIDI or MusicXML
          </Button>
        </div>
        {error && <p role="alert" className={styles.uploadDesc}>{error}</p>}
      </div>

      <RecentConversions openWhenReady={startedJob} refreshKey={jobsVersion} />

    </motion.div>
  );
}
