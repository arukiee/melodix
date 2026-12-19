import { apiClient } from './client';

export interface ConversionJob {
  job_id: string;
  filename: string;
  piano: boolean;
  status: 'queued' | 'converting' | 'completed' | 'failed';
  songs_ahead: number;
  seconds: number;
  song_id: string | null;
  error: string | null;
}

const detail = (error: any, fallback: string) => new Error(error?.response?.data?.detail || error?.message || fallback);

export const importJobsApi = {
  /** Uploads a recording; the server converts it in the background. */
  start: async (file: File, piano: boolean): Promise<ConversionJob> => {
    const formData = new FormData();
    formData.append('file', file);
    try {
      return (await apiClient.post<ConversionJob>('/api/v1/import/jobs', formData, {
        headers: { 'Content-Type': 'multipart/form-data' }, params: piano ? { piano: true } : undefined,
      })).data;
    } catch (error) {
      throw detail(error, 'Upload failed.');
    }
  },
  list: async (): Promise<ConversionJob[]> => (await apiClient.get<ConversionJob[]>('/api/v1/import/jobs')).data,
};

export const isRunning = (job: ConversionJob) => job.status === 'queued' || job.status === 'converting';

export function describeJob(job: ConversionJob): string {
  const time = `${Math.floor(job.seconds / 60)}:${String(job.seconds % 60).padStart(2, '0')}`;
  if (job.status === 'queued') return job.songs_ahead ? `Waiting · ${job.songs_ahead} song${job.songs_ahead === 1 ? '' : 's'} ahead` : 'Starting…';
  if (job.status === 'converting') return `Turning it into piano notes · ${time}`;
  if (job.status === 'completed') return `Ready · took ${time}`;
  return job.error || 'Conversion failed.';
}
