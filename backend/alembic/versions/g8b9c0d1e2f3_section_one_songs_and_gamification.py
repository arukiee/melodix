"""add curriculum song payloads, lesson stars, and user gamification state"""

from typing import Sequence, Union

from alembic import op
import app
import sqlalchemy as sa


revision: str = "g8b9c0d1e2f3"
down_revision: Union[str, Sequence[str], None] = "f7a8b9c0d1e2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("course_lesson_progress", sa.Column("stars", sa.Integer(), nullable=False, server_default="0"))
    op.add_column("curriculum_lessons", sa.Column("lesson_type", sa.String(length=20), nullable=False, server_default="drill"))
    op.create_table(
        "curriculum_songs",
        sa.Column("id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("lesson_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("bpm", sa.Integer(), nullable=False),
        sa.Column("time_signature", app.models.json_type.ConditionalJSON(), nullable=False),
        sa.Column("golden_midi", app.models.json_type.ConditionalJSON(), nullable=False),
        sa.ForeignKeyConstraint(["lesson_id"], ["curriculum_lessons.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("lesson_id"),
    )
    op.create_index("ix_curriculum_songs_lesson_id", "curriculum_songs", ["lesson_id"])
    op.create_table(
        "user_stats",
        sa.Column("user_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("hearts", sa.Integer(), nullable=False, server_default="5"),
        sa.Column("xp", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("streak_days", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_practice_date", sa.Date(), nullable=True),
        sa.Column("hearts_updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("correct_practice_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("quest_date", sa.Date(), nullable=True),
        sa.Column("quests", app.models.json_type.ConditionalJSON(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("user_id"),
    )


def downgrade() -> None:
    op.drop_table("user_stats")
    op.drop_index("ix_curriculum_songs_lesson_id", table_name="curriculum_songs")
    op.drop_table("curriculum_songs")
    op.drop_column("curriculum_lessons", "lesson_type")
    op.drop_column("course_lesson_progress", "stars")
