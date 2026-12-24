"""Pydantic schemas for PracticeSession and SongProgress APIs."""

from datetime import datetime
from uuid import UUID
from typing import List, Optional
from pydantic import BaseModel, Field


# --- PracticeSession ---

class PracticeSessionCreate(BaseModel):
    song_id: UUID
    phase: int = Field(ge=1, le=3)
    accuracy: float = Field(ge=0, le=100)
    pitch_score: Optional[float] = Field(None, ge=0, le=100)
    rhythm_score: Optional[float] = Field(None, ge=0, le=100)
    bpm: Optional[int] = None
    target_bpm: Optional[int] = None
    duration_seconds: int = 0
    lesson_id: Optional[str] = None


class PracticeSessionOut(BaseModel):
    id: str
    song_id: str
    phase: int
    accuracy: float
    pitch_score: Optional[float] = None
    rhythm_score: Optional[float] = None
    bpm: Optional[int] = None
    target_bpm: Optional[int] = None
    duration_seconds: int
    xp_earned: int
    lesson_id: Optional[str] = None
    created_at: datetime
    song_title: Optional[str] = None

    model_config = {"from_attributes": True}


# --- SongProgress (per-phase mastery) ---

class PhaseProgress(BaseModel):
    phase: int
    accuracy: float  # current rolling average
    mastered: bool
    mastered_at: Optional[datetime] = None
    session_count: int  # how many sessions exist for this phase


class SongProgressOut(BaseModel):
    song_id: str
    song_title: str
    phases: list[PhaseProgress]
    mastered: bool
    mastered_at: Optional[datetime] = None
    last_played_at: Optional[datetime] = None


# --- Student Stats (dashboard summary) ---

class StudentStatsOut(BaseModel):
    total_xp: int
    streak: int
    total_sessions: int
    total_practice_minutes: int
    songs_mastered: int
    songs_in_progress: int
    level: int
    level_title: str
    practice_minutes_today: int = 0
    daily_goal_minutes: int = 30
    achievements: List[str] = []
    last_active: Optional[datetime] = None
    completed_lessons: int = 0
    # None until there are 20 answers in the last 30 days; the UI shows "not enough data yet".
    accuracy_percent: Optional[int] = None
    accuracy_answers: int = 0
    average_response_ms: Optional[int] = None


class PracticeTimeIn(BaseModel):
    # The clock flushes every 10 s; the cap keeps one request from inflating the total.
    seconds: int = Field(ge=1, le=60)
    # Unchecked here on purpose: a bad offset is ignored (stored or UTC is used), and the seconds still count.
    tz_offset_minutes: Optional[int] = None


# --- Assignment / Submission schemas ---

class AssignmentCreate(BaseModel):
    class_id: str
    song_id: str
    title: Optional[str] = None
    instructions: Optional[str] = None
    target_phase: Optional[int] = Field(None, ge=1, le=3)
    target_accuracy: Optional[float] = Field(None, ge=0, le=100)
    due_date: Optional[datetime] = None


class AssignmentOut(BaseModel):
    id: str
    class_id: str
    song_id: str
    song_title: str
    title: Optional[str] = None
    instructions: Optional[str] = None
    target_phase: Optional[int] = None
    target_accuracy: Optional[float] = None
    due_date: Optional[datetime] = None
    created_at: datetime
    submission_count: int = 0
    graded_count: int = 0

    model_config = {"from_attributes": True}


class SubmissionOut(BaseModel):
    student_question: Optional[str] = None
    teacher_reply: Optional[str] = None
    id: str
    assignment_id: str
    student_id: str
    student_name: str
    status: str
    best_accuracy: Optional[float] = None
    best_phase: Optional[int] = None
    teacher_grade: Optional[str] = None
    teacher_feedback: Optional[str] = None
    has_audio: bool = False
    submitted_at: Optional[datetime] = None
    graded_at: Optional[datetime] = None
    coach_review: Optional[str] = None

    model_config = {"from_attributes": True}


class SubmissionGrade(BaseModel):
    teacher_reply: Optional[str] = Field(None, max_length=1000, pattern=r"\S")
    teacher_grade: Optional[str] = Field(None, max_length=10)
    teacher_feedback: Optional[str] = None
