import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { UploadCloud } from 'lucide-react';
import { motion } from 'framer-motion';
import { Button } from '../components/Button';
import styles from './Upload.module.css';
import { importSongFile } from '../api/audio';

export function Upload() {
  const navigate = useNavigate();
  const [dragActive, setDragActive] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [error, setError] = useState<string | null>(null);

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
      await handleFileUpload(e.target.files[0]);
    }
  };

  const handleFileUpload = async (file: File) => {
    try {
      setIsUploading(true);
      setError(null);
      const res = await importSongFile(file);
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
            ? 'Turning your song into piano notes. A recording can take a minute or two.'
            : 'Upload a recording (MP3, WAV, M4A) or a MIDI / MusicXML file. We turn it into notes you can play.'}
        </p>
        
        <input 
          type="file" 
          id="file-upload" 
          style={{ display: 'none' }} 
          onChange={handleFileInput}
          accept=".mid,.midi,.xml,.musicxml,.mp3,.wav,.flac,.ogg,.m4a"
        />
        <Button variant="secondary" onClick={() => document.getElementById('file-upload')?.click()} disabled={isUploading}>
          {isUploading ? 'Transcribing…' : 'Browse Files'}
        </Button>
        {error && <p role="alert" className={styles.uploadDesc}>{error}</p>}
      </div>

    </motion.div>
  );
}
