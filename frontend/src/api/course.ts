import { apiClient } from './client';
import type { PianoNote } from '../services/pianoNotes';

export interface CourseExercise {
  id: string;
  title: string;
  exercise_type: string;
  tempo_bpm: number;
  key_signature: string;
  content: {
    concept?: { kind?: string; note?: string; pitch_class?: string };
    [key: string]: unknown;
    stages?: Array<{
      type: 'listen_and_play' | 'listen_and_identify' | 'find_and_play';
      note?: string;
      options?: string[];
      replays_allowed?: number;
    }>;
  };
  display_order: number;
}

export interface CourseLesson {
  id: string;
  title: string;
  slug: string;
  learning_goal?: string;
  estimated_time: number;
  difficulty: string;
  xp_reward: number;
  exercises: CourseExercise[];
  display_order: number;
  status?: 'locked' | 'available' | 'completed';
  stars?: number;
  state: 'locked' | 'available' | 'current' | 'passed' | 'completed';
  review_due: boolean;
  placed: boolean;
  skill_level: string | null;
  locked_by: string | null;
}

export interface CourseUnit {
  id: string;
  title: string;
  slug: string;
  display_order: number;
  lessons: CourseLesson[];
  passed_count: number;
}

export interface CourseModule {
  id: string;
  title: string;
  slug: string;
  description?: string;
  display_order: number;
  is_unlocked_by_default: boolean;
  units: CourseUnit[];
}

export interface ContinueTarget {
  href: string;
  label: string;
}

export interface CoursePath {
  preview?: boolean;
  id: string;
  title: string;
  slug: string;
  description?: string;
  modules: CourseModule[];
  continue_target: ContinueTarget;
  review_list: RecommendedReview[];
  new_learner: boolean;
  placement_available: boolean;
  song_suggestions?: Array<{ song_id: string; title: string; difficulty?: string; notes: string[]; missing_notes: string[]; ready: boolean }>;
}

export interface InteractiveCourseLesson {
  id: string;
  title: string;
  slug: string;
  learning_goal?: string;
  status: 'locked' | 'available' | 'completed';
  lesson_type?: 'drill' | 'song' | 'preview';
  target_note: string;
  teaching_text: string;
  rounds: { hear: number; find: number; name: number };
  options: string[];
  exercises?: Array<{ id: string; order_index: number; type: string; payload: Record<string, unknown> }>;
  song?: { version: string; id: string; title: string; bpm: number; time_signature: { numerator: number; denominator: number }; golden_midi: Array<{ midi: number; start_ms: number; duration_ms: number }> } | null;
  stars?: number;
  scoring?: { pass_score: number; star_scores: number[]; max_score: number };
}

export interface GamificationState {
  xp: number;
  streak_days: number;
  last_practice_date: string | null;
  quests: Array<{ id: string; title: string; kind: string; target: number; progress: number; completed: boolean }>;
}

export interface CourseMistakes {
  weak_items: Array<{ item_key: string; category: string; mastery: number; due_at: string }>;
  confusion_pairs: Array<{ expected: string; answered: string; count: number }>;
  breakdown: Record<string, { count: number; correct: number }>;
  progress: { before: number; after: number };
}

export interface ProgressMistakes {
  weakest_notes: Array<{ note: string; attempts: number; correct: number; accuracy: number; strength: number }>;
  notes: Array<{ note: string; attempts: number; correct: number; accuracy: number }>;
  confusions: Array<{ target: string; played: string; count: number }>;
  recent_sessions: Array<{ session_id: string; attempts: number; accuracy: number }>;
  minimum_attempts: number;
}

export interface AdaptivePractice {
  title: string;
  preview_href?: string;
  rounds: Array<{ step: 'find' | 'name'; target_note: string; lesson_slug: string; options: string[] }>;
}

export interface PlacementCheck {
  token: string;
  rounds: Array<{ unit: number; exercise: { id: string; type: string; payload: Record<string, unknown> } }>;
}

export interface PlacementAnswer {
  correct: boolean;
  start_unit: number | null;
  href: string | null;
}

export interface CourseReview {
  token: string | null;
  rounds: Array<{ target: string; type: 'find' | 'name' | 'rhythm_tap'; label: string; payload?: Record<string, unknown> }>;
}

export interface RecommendedReview {
  skill_key: string;
  label: string;
  level: string;
  answer_count: number;
  accuracy: number;
  lesson_slug: string | null;
  unit_title: string | null;
}

export interface StandardPerformance {
  take_id: string;
  elapsed_ms: number;
  presses: { id: number; pitch: number; down_ms: number; up_ms: number | null }[];
}

export interface LessonCompleteResult {
  note_results?: import('../components/SongPlayer').SongNoteResults;
  pitch_hits?: number;
  timing_hits?: number;
  pitch_misses?: number;
  misses?: number;
  extra_press_ids?: number[];
  status: 'available' | 'completed'; score: number; stars: number; passed: boolean; pass_score: number; xp_awarded: number;
  next_lesson_slug: string | null; next_unlocked: boolean; unlocked_song_label: string | null;
  placement_kept: boolean;
}

/** /complete refuses a partial or expired drill run with 409 and detail {code, message}; other errors send a string. */
export const runRefusal = (error: unknown): { code: string; message: string } | null => {
  const detail = (error as { response?: { status?: number; data?: { detail?: unknown } } })?.response?.data?.detail;
  return detail && typeof detail === 'object' && 'code' in detail ? detail as { code: string; message: string } : null;
};

export const courseApi = {
  getProgressMistakes: async (): Promise<ProgressMistakes> => (await apiClient.get<ProgressMistakes>('/api/v1/progress/mistakes')).data,
  startAdaptivePractice: async (): Promise<AdaptivePractice> => (await apiClient.post<AdaptivePractice>('/api/v1/practice/adaptive')).data,
  getGamification: async (): Promise<GamificationState> => (await apiClient.get<GamificationState>('/api/v1/course/gamification', { params: { tz_offset_minutes: new Date().getTimezoneOffset() } })).data,
  getPath: async (): Promise<CoursePath> => {
    const response = await apiClient.get<CoursePath>('/api/v1/course', { params: { tz_offset_minutes: new Date().getTimezoneOffset() } });
    return response.data;
  },
  getLesson: async (lessonId: string): Promise<InteractiveCourseLesson> => {
    const response = await apiClient.get<InteractiveCourseLesson>(`/api/v1/course/lessons/${lessonId}`);
    return response.data;
  },
  logLessonAttempt: async (lessonId: string, step: 'find' | 'name' | 'locate_note' | 'note_match' | 'rhythm_tap' | 'pitch_order' | 'create_note', playedNote: PianoNote | string, exerciseId?: string, tapErrorsMs: number[] = [], responseTimeMs: number | null = null): Promise<{ correct: boolean; target_note: string }> => {
    const response = await apiClient.post(`/api/v1/course/lessons/${lessonId}/attempts`, {
      step, played_note: typeof playedNote === 'string' ? playedNote : playedNote.name,
      exercise_id: exerciseId, tap_errors_ms: tapErrorsMs, response_time_ms: responseTimeMs,
    });
    return response.data;
  },
  coach: async (lessonSlug: string): Promise<{ message: string; source: 'ollama' | 'rules' }> => {
    const response = await apiClient.post(`/api/v1/course/lessons/${lessonSlug}/coach`);
    return response.data;
  },
  startStandard: async (lessonId: string, version: string, tolerance_ms: number): Promise<string> =>
    (await apiClient.post(`/api/v1/course/lessons/${lessonId}/standard`, { version, tolerance_ms })).data.take_id,
  completeLesson: async (lessonId: string, performance?: StandardPerformance, durationSeconds?: number): Promise<LessonCompleteResult> => {
    const response = await apiClient.post(`/api/v1/course/lessons/${lessonId}/complete`, { performance, duration_seconds: durationSeconds });
    return response.data;
  },
  submitAttempt: async (payload: {
    exercise_id: string;
    input_source: 'on_screen' | 'midi' | 'microphone';
    answer_given?: string;
    notes_played: Array<{ pitch: number; note: string; onset: number; velocity: number; source: string }>;
    response_time_ms: number;
    hints_used: number;
    replays_used: number;
  }): Promise<{ id: string; is_correct: boolean; error_type?: string }> => {
    const response = await apiClient.post('/api/v1/course/attempts', payload);
    return response.data;
  },
  submitExerciseAttempt: async (exerciseId: string, answer: string, tapErrorsMs: number[] = [], responseTimeMs: number | null = null): Promise<{ is_correct: boolean; skill_key: string; credit?: number | null; already_answered?: boolean }> =>
    (await apiClient.post('/api/v1/course/attempts', {
      exercise_id: exerciseId, answer_given: answer, input_source: 'on_screen', notes_played: [],
      response_time_ms: responseTimeMs, hints_used: 0, replays_used: 0, tap_errors_ms: tapErrorsMs,
    })).data,
  startPlacement: async (): Promise<PlacementCheck> => (await apiClient.post('/api/v1/course/placement')).data,
  answerPlacement: async (token: string, index: number, playedNote: string, tapErrorsMs: number[] = []): Promise<PlacementAnswer> =>
    (await apiClient.post('/api/v1/course/placement/answer', { token, index, played_note: playedNote, tap_errors_ms: tapErrorsMs })).data,
  startReview: async (): Promise<CourseReview> => (await apiClient.post('/api/v1/course/review')).data,
  answerReview: async (token: string, index: number, playedNote: string, tapErrorsMs: number[] = []): Promise<{ correct: boolean }> =>
    (await apiClient.post('/api/v1/course/review/answer', { token, index, played_note: playedNote, tap_errors_ms: tapErrorsMs })).data,
  saveAttemptNoteResults: async (attemptId: string, results: Array<{
    expected_pitch: number;
    played_pitch: number | null;
    result_type: 'correct' | 'wrong_pitch' | 'early' | 'late' | 'missed';
    timing_offset_ms: number | null;
  }>): Promise<{ saved: number }> => {
    const response = await apiClient.post(`/api/v1/course/attempts/${attemptId}/note-results`, results);
    return response.data;
  },
  getTargetedPractice: async (): Promise<{ items: Array<{
    exercise_id: string;
    title: string;
    exercise_type: string;
    reason: string;
    count: number;
  }> }> => {
    const response = await apiClient.get('/api/v1/course/targeted-practice');
    return response.data;
  },
  getMistakes: async (): Promise<CourseMistakes> => {
    const response = await apiClient.get<CourseMistakes>('/api/v1/course/mistakes');
    return response.data;
  },
};
