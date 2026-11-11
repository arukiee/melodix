import { apiClient } from './client';

export interface CourseExercise {
  id: string;
  title: string;
  exercise_type: string;
  tempo_bpm: number;
  key_signature: string;
  content: {
    concept?: { kind?: string; note?: string; pitch_class?: string };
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
}

export interface CourseUnit {
  id: string;
  title: string;
  slug: string;
  display_order: number;
  lessons: CourseLesson[];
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

export interface CoursePath {
  id: string;
  title: string;
  slug: string;
  description?: string;
  modules: CourseModule[];
}

export const courseApi = {
  getPath: async (): Promise<CoursePath> => {
    const response = await apiClient.get<CoursePath>('/api/v1/curriculum/paths/ear-first-piano-foundations');
    return response.data;
  },
  submitAttempt: async (payload: {
    lesson_id: string;
    exercise_id: string;
    item_key: string;
    category: string;
    exercise_type: string;
    input_source: 'on_screen' | 'midi' | 'microphone';
    expected_answer: string;
    given_answer?: string;
    actual_notes: Array<{ pitch: number; note: string; onset: number; velocity: number; source: string }>;
    response_time_ms: number;
    hints_used: number;
    replays_used: number;
  }): Promise<{ is_correct: boolean; error_type?: string }> => {
    const response = await apiClient.post('/api/v1/course/attempts', payload);
    return response.data;
  },
};
