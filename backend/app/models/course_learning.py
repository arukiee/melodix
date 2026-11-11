import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint

from app.core.database import Base
from app.models.json_type import ConditionalJSON, ConditionalUUID


class CourseAttempt(Base):
    __tablename__ = "course_attempts"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    user_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_id = Column(ConditionalUUID, ForeignKey("curriculum_lessons.id", ondelete="CASCADE"), nullable=False, index=True)
    exercise_id = Column(ConditionalUUID, ForeignKey("curriculum_exercises.id", ondelete="CASCADE"), nullable=False, index=True)
    item_key = Column(String(120), nullable=False, index=True)
    exercise_type = Column(String(50), nullable=False)
    input_source = Column(String(20), nullable=False)
    expected_answer = Column(String(120), nullable=False)
    given_answer = Column(String(120), nullable=True)
    actual_notes = Column(ConditionalJSON, default=list)
    is_correct = Column(Boolean, nullable=False)
    response_time_ms = Column(Integer, nullable=True)
    hints_used = Column(Integer, nullable=False, default=0)
    replays_used = Column(Integer, nullable=False, default=0)
    error_type = Column(String(40), nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)


class CourseLearnerItem(Base):
    __tablename__ = "course_learner_items"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    user_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    item_key = Column(String(120), nullable=False)
    category = Column(String(50), nullable=False)
    mastery = Column(Float, nullable=False, default=0.0)
    box = Column(Integer, nullable=False, default=1)
    due_at = Column(DateTime(timezone=True), nullable=False, index=True)
    correct_count = Column(Integer, nullable=False, default=0)
    incorrect_count = Column(Integer, nullable=False, default=0)
    slow_count = Column(Integer, nullable=False, default=0)
    hint_count = Column(Integer, nullable=False, default=0)
    last_attempt_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (UniqueConstraint("user_id", "item_key", name="uq_course_learner_item"),)


class CourseConfusionPair(Base):
    __tablename__ = "course_confusion_pairs"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    user_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    expected_item = Column(String(120), nullable=False)
    answered_item = Column(String(120), nullable=False)
    count = Column(Integer, nullable=False, default=0)
    last_seen_at = Column(DateTime(timezone=True), nullable=False)

    __table_args__ = (
        UniqueConstraint("user_id", "expected_item", "answered_item", name="uq_course_confusion_pair"),
    )
