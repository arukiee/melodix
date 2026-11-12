"""add persisted per-note practice results

Revision ID: b2c3d4e5f6a7
Revises: a1b2c3d4e5f7
"""

from typing import Sequence, Union

from alembic import op
import app
import sqlalchemy as sa


revision: str = "b2c3d4e5f6a7"
down_revision: Union[str, Sequence[str], None] = "a1b2c3d4e5f7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "practice_note_results",
        sa.Column("id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("practice_session_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("user_id", app.models.json_type.ConditionalUUID(), nullable=False),
        sa.Column("exercise_id", app.models.json_type.ConditionalUUID(), nullable=True),
        sa.Column("expected_pitch", sa.Integer(), nullable=False),
        sa.Column("played_pitch", sa.Integer(), nullable=True),
        sa.Column("result_type", sa.String(length=20), nullable=False),
        sa.Column("timing_offset_ms", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["practice_session_id"], ["practice_sessions.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_practice_note_results_practice_session_id", "practice_note_results", ["practice_session_id"])
    op.create_index("ix_practice_note_results_user_id", "practice_note_results", ["user_id"])
    op.create_index("ix_practice_note_results_exercise_id", "practice_note_results", ["exercise_id"])


def downgrade() -> None:
    op.drop_index("ix_practice_note_results_exercise_id", table_name="practice_note_results")
    op.drop_index("ix_practice_note_results_user_id", table_name="practice_note_results")
    op.drop_index("ix_practice_note_results_practice_session_id", table_name="practice_note_results")
    op.drop_table("practice_note_results")
