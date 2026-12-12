from sqlalchemy import Column, Date, ForeignKey, Integer, PrimaryKeyConstraint

from app.core.database import Base
from app.models.json_type import ConditionalUUID


class PracticeDay(Base):
    """Seconds a student actively practiced on one local day; the single source of practice time."""
    __tablename__ = "practice_days"

    user_id = Column(ConditionalUUID, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    local_date = Column(Date, nullable=False)
    seconds = Column(Integer, nullable=False, default=0)

    __table_args__ = (PrimaryKeyConstraint("user_id", "local_date"),)
