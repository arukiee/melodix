import uuid
from datetime import datetime, timezone
from sqlalchemy import Column, String, Integer, Float, ForeignKey, DateTime
from sqlalchemy.orm import relationship

from app.core.database import Base
from app.models.json_type import ConditionalUUID


class PracticeSession(Base):
    """One completed practice attempt for a user on a song+phase."""
    __tablename__ = "practice_sessions"

    id = Column(ConditionalUUID, primary_key=True, default=uuid.uuid4)
    user_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    song_id = Column(ConditionalUUID, ForeignKey("songs.id", ondelete="CASCADE"), nullable=False, index=True)
    lesson_id = Column(ConditionalUUID, ForeignKey("lessons.id", ondelete="SET NULL"), nullable=True, index=True)

    phase = Column(Integer, nullable=False)  # 1=melody, 2=chords, 3=two-hands
    accuracy = Column(Float, nullable=False)  # 0-100, maps from old "score"
    pitch_score = Column(Float, nullable=True)  # 0-100
    rhythm_score = Column(Float, nullable=True)  # 0-100
    bpm = Column(Integer, nullable=True)  # actual BPM played
    target_bpm = Column(Integer, nullable=True)  # song's target BPM at time of session
    duration_seconds = Column(Integer, nullable=False, default=0)
    xp_earned = Column(Integer, nullable=False, default=0)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), index=True)

    # Relationships
    user = relationship("User", foreign_keys=[user_id])
    song = relationship("Song", foreign_keys=[song_id])
    lesson = relationship("Lesson", foreign_keys=[lesson_id])
