/**
 * Shared types for student progress, practice sessions, and teacher views.
 * Mirrors backend schemas in backend/app/schemas/progress.py
 */

// --- Mastery config (mirrors backend/app/core/mastery_config.py) ---

export const MASTERY_CONFIG = {
  accuracyThreshold: 85,
  tempoThreshold: 90,
  minSessions: 3,
  rollingWindow: 3,
  needReviewAccuracyBelow: 70,
  fallingBehindInactiveDays: 7,
  xpPerAccuracyPoint: 1.5,
  phases: [1, 2, 3] as const,
} as const;

export type Phase = 1 | 2 | 3;

// --- Practice Session ---

export interface PracticeSessionCreate {
  songId: string;
  phase: Phase;
  accuracy: number;       // 0-100
  pitchScore?: number;    // 0-100
  rhythmScore?: number;   // 0-100
  bpm?: number;
  targetBpm?: number;
  durationSeconds: number;
  lessonId?: string;
}

export interface PracticeSession {
  id: string;
  songId: string;
  phase: Phase;
  accuracy: number;
  pitchScore?: number;
  rhythmScore?: number;
  bpm?: number;
  targetBpm?: number;
  durationSeconds: number;
  xpEarned: number;
  lessonId?: string;
  createdAt: string; // ISO datetime
  songTitle?: string;
}

// --- Song Progress (per-phase mastery) ---

export interface PhaseProgress {
  phase: Phase;
  accuracy: number;      // current rolling average
  mastered: boolean;
  masteredAt?: string;   // ISO datetime, sticky
  sessionCount: number;
}

export interface SongProgress {
  songId: string;
  songTitle: string;
  phases: PhaseProgress[];
  mastered: boolean;
  masteredAt?: string;
  lastPlayedAt?: string;
}

// --- Student Stats (dashboard) ---

export interface StudentStats {
  totalXp: number;
  streak: number;
  totalSessions: number;
  totalPracticeMinutes: number;
  songsMastered: number;
  songsInProgress: number;
  level: number;
  levelTitle: string;
  practiceMinutesToday: number;
  dailyGoalMinutes: number;
  achievements: string[]; // achievement ids earned, derived on the backend
}

// --- Assignment ---

export interface AssignmentCreate {
  classId: string;
  songId: string;
  title?: string;
  instructions?: string;
  targetPhase?: Phase;
  targetAccuracy?: number;
  dueDate?: string;
}

export interface Assignment {
  id: string;
  classId: string;
  songId: string;
  songTitle: string;
  title?: string;
  instructions?: string;
  targetPhase?: Phase;
  targetAccuracy?: number;
  dueDate?: string;
  createdAt: string;
  submissionCount: number;
  gradedCount: number;
}

// --- Submission ---

export type SubmissionStatus = 'not_started' | 'submitted' | 'graded';

export interface Submission {
  id: string;
  assignmentId: string;
  studentId: string;
  studentName: string;
  status: SubmissionStatus;
  bestAccuracy?: number;
  bestPhase?: Phase;
  teacherGrade?: string;
  teacherFeedback?: string;
  submittedAt?: string;
  gradedAt?: string;
}

export interface SubmissionGrade {
  teacherGrade?: string;
  teacherFeedback?: string;
}
