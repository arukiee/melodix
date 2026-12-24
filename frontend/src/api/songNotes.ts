import { apiClient } from './client';
import type { Hand, EditorNote } from '../services/noteEditor';

export interface SongNotes {
  song_id: string;
  title: string;
  bpm: number;
  source: string;
  checked: boolean;
  phrase_copy: boolean;
  notes: { id: number; midi: number; start: number; end: number; hand: Hand; confidence: number | null }[];
}

export const songNotesApi = {
  get: async (songId: string) => (await apiClient.get<SongNotes>(`/api/v1/songs/${songId}/notes`)).data,
  save: async (songId: string, notes: { midi: number; start: number; end: number; hand: Hand }[], checked: boolean) =>
    (await apiClient.put<SongNotes>(`/api/v1/songs/${songId}/notes`, { notes, checked })).data,
  savePhrase: async (songId: string, phrase: number, notes: EditorNote[], reviewed: boolean) =>
    (await apiClient.post<{song_id: string}>(`/api/v1/songs/${songId}/corrections`, {
      phrase, reviewed, notes: notes.map(({ key, midi, start, end, hand, suggested }) => ({
        source_id: key.startsWith('s') ? Number(key.slice(1)) : null, midi, start, end, hand, suggested,
      })),
    })).data,
  /** Copies a whole recording draft into an editable song that gets learning stages once its notes are checked. */
  makeProgram: async (songId: string) =>
    (await apiClient.post<{song_id: string}>(`/api/v1/songs/${songId}/program`)).data,
  /** Removes a song the learner converted themselves. */
  remove: async (songId: string) => { await apiClient.delete(`/api/v1/songs/${songId}/mine`); },
};
