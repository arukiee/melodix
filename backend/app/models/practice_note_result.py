import uuid
from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, ForeignKey, Integer, String

from app.core.database import Base
from app.models.json_type import ConditionalUUID


class PracticeNoteResult(Base):
    __tablename__ = "practice_note_results"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    practice_session_id = Column(
        ConditionalUUID,
        ForeignKey("practice_sessions.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    course_attempt_id = Column(
        ConditionalUUID,
        ForeignKey("course_attempts.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    user_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    exercise_id = Column(ConditionalUUID, nullable=True, index=True)
    # The song note this result is for: gives bar, beat, hand and neighbours for song mistake patterns.
    transcription_note_id = Column(
        Integer, ForeignKey("transcription_notes.id", ondelete="SET NULL"), nullable=True, index=True,
    )
    expected_pitch = Column(Integer, nullable=False)
    played_pitch = Column(Integer, nullable=True)
    result_type = Column(String(20), nullable=False)
    timing_offset_ms = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
