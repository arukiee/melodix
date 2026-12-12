/* XP Service — progress lives on the backend; nothing is cached in the browser. */

import { apiClient } from '../api/client';
import type { StudentStats, SongProgress, PracticeSession } from '../types/progress';

export interface Achievement {
  id: string;
  title: string;
  description: string;
  emoji: string;
  xpReward: number;
  unlockedAt?: string;
}

const PROGRESS_REQUEST_TIMEOUT_MS = 10_000;
// Earlier versions kept progress in this key; it is no longer read.
try { localStorage.removeItem('melodix_xp_state'); } catch { /* storage unavailable */ }

export const ACHIEVEMENTS: Achievement[] = [
  { id: 'first_note', title: 'First Note!', description: 'Completed your very first lesson step', emoji: '🎵', xpReward: 50 },
  { id: 'perfect_rhythm', title: 'Perfect Rhythm', description: 'Scored 100% on rhythm in a session', emoji: '🎯', xpReward: 100 },
  { id: 'no_mistakes', title: 'No Mistakes', description: 'Completed a session with 0 pitch errors', emoji: '⭐', xpReward: 150 },
  { id: 'streak_3', title: '3-Day Streak', description: 'Practiced 3 days in a row', emoji: '🔥', xpReward: 75 },
  { id: 'streak_7', title: '7-Day Streak', description: 'Practiced 7 days in a row', emoji: '🔥🔥', xpReward: 200 },
  { id: 'session_5', title: 'Committed', description: 'Completed 5 practice sessions', emoji: '💪', xpReward: 80 },
  { id: 'session_20', title: 'Dedicated', description: 'Completed 20 practice sessions', emoji: '🏅', xpReward: 200 },
  { id: 'score_90', title: 'High Achiever', description: 'Scored 90%+ in any session', emoji: '🌟', xpReward: 100 },
];

const LEVEL_THRESHOLDS = [0, 200, 500, 1000, 2000, 3500, 5000, Infinity];

/** XP into the current level and XP the level spans; thresholds mirror backend _get_level. */
export function levelProgress(xp: number, level: number): { current: number; needed: number } {
  const start = LEVEL_THRESHOLDS[level - 1] ?? 0;
  const end = LEVEL_THRESHOLDS[level] ?? Infinity;
  return { current: xp - start, needed: Number.isFinite(end) ? end - start : 0 };
}

// SQLite returns naive UTC timestamps; mark them UTC so local dates match the backend.
const toUtcIso = (value: string) => (value && !/(Z|[+-]\d\d:?\d\d)$/.test(value) ? `${value}Z` : value);

/** Minutes behind UTC, as the backend expects for the student's local day. */
const tzOffsetMinutes = () => new Date().getTimezoneOffset();

class XPService {
  addPracticeSeconds(seconds: number) {
    if (!Number.isFinite(seconds) || seconds <= 0) return;
    // shortcut: a failed post (offline) drops those seconds; queue and retry if offline practice matters.
    apiClient.post('/students/me/practice-time', {
      seconds: Math.min(60, Math.floor(seconds)),
      tz_offset_minutes: tzOffsetMinutes(),
    }).catch(err => console.warn('[XP] Failed to record practice time:', err));
  }

  async fetchStats(): Promise<StudentStats> {
    try {
      const { data } = await apiClient.get<any>('/students/me/stats', {
        params: { tz_offset_minutes: tzOffsetMinutes() },
        timeout: PROGRESS_REQUEST_TIMEOUT_MS,
      });
      return {
        totalXp: data.total_xp ?? data.totalXp ?? 0,
        streak: data.streak ?? 0,
        totalSessions: data.total_sessions ?? data.totalSessions ?? 0,
        totalPracticeMinutes: data.total_practice_minutes ?? data.totalPracticeMinutes ?? 0,
        songsMastered: data.songs_mastered ?? data.songsMastered ?? 0,
        songsInProgress: data.songs_in_progress ?? data.songsInProgress ?? 0,
        level: data.level ?? 1,
        levelTitle: data.level_title ?? data.levelTitle ?? 'Beginner',
        practiceMinutesToday: data.practice_minutes_today ?? 0,
        dailyGoalMinutes: data.daily_goal_minutes ?? 30,
        achievements: data.achievements ?? [],
      };
    } catch (error) {
      throw error;
    }
  }

  async fetchProgress(): Promise<SongProgress[]> {
    try {
      const { data } = await apiClient.get<any[]>('/students/me/progress', { timeout: PROGRESS_REQUEST_TIMEOUT_MS });
      return (data || []).map(item => ({
        songId: item.song_id ?? item.songId,
        songTitle: item.song_title ?? item.songTitle ?? 'Unknown Song',
        phases: (item.phases || []).map((p: any) => ({
          phase: p.phase,
          accuracy: p.accuracy,
          mastered: p.mastered,
          masteredAt: toUtcIso(p.mastered_at ?? p.masteredAt),
          sessionCount: p.session_count ?? p.sessionCount ?? 0,
        })),
        mastered: item.mastered,
        masteredAt: toUtcIso(item.mastered_at ?? item.masteredAt),
        lastPlayedAt: toUtcIso(item.last_played_at ?? item.lastPlayedAt),
      }));
    } catch (error) {
      throw error;
    }
  }

  async fetchSessions(limit = 20): Promise<PracticeSession[]> {
    try {
      const { data } = await apiClient.get<any[]>('/students/me/sessions', { params: { limit } });
      return (data || []).map(s => ({
        id: s.id,
        songId: s.song_id ?? s.songId,
        phase: s.phase,
        accuracy: s.accuracy,
        pitchScore: s.pitch_score ?? s.pitchScore,
        rhythmScore: s.rhythm_score ?? s.rhythmScore,
        bpm: s.bpm,
        targetBpm: s.target_bpm ?? s.targetBpm,
        durationSeconds: s.duration_seconds ?? s.durationSeconds,
        xpEarned: s.xp_earned ?? s.xpEarned,
        lessonId: s.lesson_id ?? s.lessonId,
        // SQLite returns naive UTC timestamps; mark them UTC so local-day grouping matches the backend streak.
        createdAt: toUtcIso(s.created_at ?? s.createdAt),
        songTitle: s.song_title ?? undefined,
      }));
    } catch {
      return [];
    }
  }
}

export const xpService = new XPService();
