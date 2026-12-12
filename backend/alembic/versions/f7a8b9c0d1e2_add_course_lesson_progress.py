"""add per-student course lesson progress and attempt log"""

from typing import Sequence, Union

from alembic import op
import app
import sqlalchemy as sa


revision: str = "f7a8b9c0d1e2"
down_revision: Union[str, Sequence[str], None] = "e7f8a9b0c1d2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "course_lesson_progress",
        sa.Column("id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("user_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("lesson_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("best_score", sa.Float(), nullable=True),
        sa.Column("attempts", sa.Integer(), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["lesson_id"], ["curriculum_lessons.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "lesson_id", name="uq_course_lesson_progress_user_lesson"),
    )
    op.create_index("ix_course_lesson_progress_user_id", "course_lesson_progress", ["user_id"])
    op.create_index("ix_course_lesson_progress_lesson_id", "course_lesson_progress", ["lesson_id"])
    op.create_table(
        "course_lesson_attempts",
        sa.Column("id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("user_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("lesson_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("step", sa.String(length=20), nullable=False),
        sa.Column("target_note", sa.String(length=8), nullable=False),
        sa.Column("played_note", sa.String(length=8), nullable=True),
        sa.Column("correct", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["lesson_id"], ["curriculum_lessons.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_course_lesson_attempts_user_id", "course_lesson_attempts", ["user_id"])
    op.create_index("ix_course_lesson_attempts_lesson_id", "course_lesson_attempts", ["lesson_id"])
    op.create_index("ix_course_lesson_attempts_created_at", "course_lesson_attempts", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_course_lesson_attempts_created_at", table_name="course_lesson_attempts")
    op.drop_index("ix_course_lesson_attempts_lesson_id", table_name="course_lesson_attempts")
    op.drop_index("ix_course_lesson_attempts_user_id", table_name="course_lesson_attempts")
    op.drop_table("course_lesson_attempts")
    op.drop_index("ix_course_lesson_progress_lesson_id", table_name="course_lesson_progress")
    op.drop_index("ix_course_lesson_progress_user_id", table_name="course_lesson_progress")
    op.drop_table("course_lesson_progress")
