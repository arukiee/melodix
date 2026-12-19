import { apiClient } from './client';
import type { Hand } from '../services/noteEditor';

export interface SongNotes {
  song_id: string;
  title: string;
  bpm: number;
  source: string;
  checked: boolean;
  notes: { id: number; midi: number; start: number; end: number; hand: Hand; confidence: number | null }[];
}

export const songNotesApi = {
  get: async (songId: string) => (await apiClient.get<SongNotes>(`/api/v1/songs/${songId}/notes`)).data,
  save: async (songId: string, notes: { midi: number; start: number; end: number; hand: Hand }[], checked: boolean) =>
    (await apiClient.put<SongNotes>(`/api/v1/songs/${songId}/notes`, { notes, checked })).data,
  /** Removes a song the learner converted themselves. */
  remove: async (songId: string) => { await apiClient.delete(`/api/v1/songs/${songId}/mine`); },
};
