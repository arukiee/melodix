from datetime import datetime, timezone

from sqlalchemy import Column, Date, DateTime, Integer, ForeignKey

from app.core.database import Base
from app.models.json_type import ConditionalUUID, ConditionalJSON


class UserGamification(Base):
    __tablename__ = "user_stats"

    user_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    xp = Column(Integer, nullable=False, default=0)
    streak_days = Column(Integer, nullable=False, default=0)
    hearts_updated_at = Column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
    last_practice_date = Column(Date, nullable=True)
    quest_date = Column(Date, nullable=True)
    quests = Column(ConditionalJSON, nullable=False, default=list)
