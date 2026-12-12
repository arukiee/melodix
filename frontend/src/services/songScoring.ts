export interface SongNoteResult {
  pitch_match: boolean;
  timing_match: boolean;
  missed?: boolean;
}

export interface SongScore {
  score: number;
  pitch_hits: number;
  timing_hits: number;
  pitch_misses: number;
  timing_misses: number;
  misses: number;
  stars: number;
}

export function starsForSongScore(score: number): number {
  return score >= 950 ? 3 : score >= 800 ? 2 : score >= 600 ? 1 : 0;
}

export function scoreSong(results: SongNoteResult[]): SongScore {
  if (!results.length) return { score: 0, pitch_hits: 0, timing_hits: 0, pitch_misses: 0, timing_misses: 0, misses: 0, stars: 0 };
  const pitch_hits = results.filter(note => !note.missed && note.pitch_match).length;
  const timing_hits = results.filter(note => !note.missed && note.timing_match).length;
  const pitch_misses = results.filter(note => !note.missed && !note.pitch_match).length;
  const timing_misses = results.filter(note => !note.missed && !note.timing_match).length;
  const misses = results.filter(note => note.missed).length;
  const pitch_accuracy = pitch_hits / results.length;
  const timing_accuracy = timing_hits / results.length;
  const score = Math.round(1000 * (0.7 * pitch_accuracy + 0.3 * timing_accuracy));
  return { score, pitch_hits, timing_hits, pitch_misses, timing_misses, misses, stars: starsForSongScore(score) };
}
