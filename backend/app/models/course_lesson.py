import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint

from app.core.database import Base
from app.models.json_type import ConditionalUUID, ConditionalJSON


class CourseLessonProgress(Base):
    __tablename__ = "course_lesson_progress"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    user_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_id = Column(ConditionalUUID, ForeignKey("curriculum_lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    status = Column(String(20), nullable=False, default="locked")
    best_score = Column(Float, nullable=True)
    stars = Column(Integer, nullable=False, default=0)
    attempts = Column(Integer, nullable=False, default=0)
    completed_at = Column(DateTime(timezone=True), nullable=True)
    placed_at = Column(DateTime(timezone=True), nullable=True)
    __table_args__ = (UniqueConstraint("user_id", "lesson_id", name="uq_course_lesson_progress_user_lesson"),)


class CourseLessonAttempt(Base):
    __tablename__ = "course_lesson_attempts"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    user_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_id = Column(ConditionalUUID, ForeignKey("curriculum_lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    step = Column(String(20), nullable=False)
    target_note = Column(String(8), nullable=False)
    played_note = Column(String(8), nullable=True)
    correct = Column(Boolean, nullable=False)
    # From when the note was played (or the exercise shown) to the answer; NULL when not recorded.
    response_time_ms = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True)


class CourseLessonRun(Base):
    """One finished run through a lesson, so score history survives repeats (best score stays on progress)."""
    __tablename__ = "course_lesson_runs"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    user_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_id = Column(ConditionalUUID, ForeignKey("curriculum_lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    score = Column(Integer, nullable=False)
    stars = Column(Integer, nullable=False)
    duration_seconds = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False, index=True)


class CourseSongTake(Base):
    __tablename__ = "course_song_takes"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    user_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    lesson_id = Column(ConditionalUUID, ForeignKey("curriculum_lessons.id", ondelete="CASCADE"), nullable=False)
    version = Column(String(64), nullable=False)
    tolerance_ms = Column(Integer, nullable=False)
    started_at = Column(DateTime(timezone=True), nullable=False)
    evidence = Column(ConditionalJSON)
    result = Column(ConditionalJSON)
