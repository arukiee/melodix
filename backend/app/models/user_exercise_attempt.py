import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, ForeignKey, String

from app.core.database import Base
from app.models.json_type import ConditionalUUID


class UserExerciseAttempt(Base):
    __tablename__ = "user_exercise_attempts"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    user_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    exercise_id = Column(ConditionalUUID, ForeignKey("curriculum_exercises.id", ondelete="CASCADE"), nullable=False, index=True)
    skill_key = Column(String(120), nullable=False, index=True)
    correct = Column(Boolean, nullable=False)
    credit = Column(Float)  # 0-1 share for partly right answers (pilot patterns); None means use correct
    attempted_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)
