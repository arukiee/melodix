/** Conversions running in the background: polls while any is running and opens the one this page just started. */
import { useEffect, useRef, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { describeJob, importJobsApi, isRunning, type ConversionJob } from '../../api/importJobs';

export function RecentConversions({ openWhenReady, refreshKey }: { openWhenReady: string | null; refreshKey: number }) {
  const navigate = useNavigate();
  const [jobs, setJobs] = useState<ConversionJob[]>([]);
  const opened = useRef<string | null>(null);

  useEffect(() => {
    let active = true;
    let timer: number | undefined;
    const poll = async () => {
      try {
        const latest = await importJobsApi.list();
        if (!active) return;
        setJobs(latest);
        const mine = latest.find(job => job.job_id === openWhenReady);
        if (mine?.status === 'completed' && mine.song_id && opened.current !== mine.job_id) {
          opened.current = mine.job_id;
          navigate(`/studio/${mine.song_id}`);
          return;
        }
        if (latest.some(isRunning)) timer = window.setTimeout(poll, 2000);
      } catch {
        if (active) timer = window.setTimeout(poll, 5000);
      }
    };
    void poll();
    return () => { active = false; window.clearTimeout(timer); };
  }, [navigate, openWhenReady, refreshKey]);

  if (!jobs.length) return null;
  return (
    <section aria-live="polite" style={{ marginTop: 24, textAlign: 'left' }}>
      <h3 style={{ fontSize: '1rem', marginBottom: 8 }}>Your conversions</h3>
      <p style={{ fontSize: '0.85rem', color: 'var(--text-secondary)', margin: '0 0 8px' }}>
        You can leave this page: conversions keep running, and they show here when you come back.
      </p>
      <ul style={{ listStyle: 'none', padding: 0, margin: 0, display: 'grid', gap: 8 }}>
        {jobs.map(job => (
          <li key={job.job_id} style={{ display: 'flex', justifyContent: 'space-between', gap: 12, padding: '10px 14px', borderRadius: 10, background: 'var(--bg-card)', border: '1px solid var(--border-color)' }}>
            <span>{job.filename}{job.piano ? ' · piano' : ''}</span>
            <span style={{ color: job.status === 'failed' ? '#fca5a5' : 'var(--text-secondary)' }}>
              {describeJob(job)}
              {job.status === 'completed' && job.song_id && <> · <Link to={`/studio/${job.song_id}`}>Open</Link> · <Link to={`/song/${job.song_id}/edit`}>Edit notes</Link></>}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
