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
};
